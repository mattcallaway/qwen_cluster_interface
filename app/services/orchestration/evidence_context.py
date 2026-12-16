"""Immutable Domain-Input Snapshots, Revision Consistency & Selective Invalidation (`DELIB-001`).

Guarantees:
1. Every accepted domain input snapshot (`raw_quotes`, `workspace_config`, `financial_ledger`,
   `dataset_rows`, `research_queries`, `web_app_bundle`, `effective_as_of_date`) is persisted
   immutably with an ordered `input_revision` (`1, 2, 3, ...`) and `canonical_sha256`.
2. Identical retries against the currently active revision deduplicate idempotently without
   creating new revisions or invalidating verified work.
3. Intentional edits (including `A -> B -> A` as revisions `1 -> 2 -> 3`) mark prior active
   snapshots `'superseded'`, record the new immutable revision, and selectively invalidate only
   the producer contracts bound to that input kind plus their downstream dependency closure,
   while preserving unrelated verified contracts and historical verification receipts.
4. Captures `effective_as_of_date` once per project (default `'2026-11-04'` for deterministic
   legacy replay unless explicitly supplied/updated by the caller).
"""
from __future__ import annotations

from datetime import date as _iso_date, datetime as _iso_datetime, timezone as _iso_tz
import hashlib
import json
import re
from typing import Any, Dict, List, Optional, Set

from app.database import db_transaction, get_db_connection
from app.services.orchestration import artifact_manager, context_manager, intake as intake_mod, telemetry
from app.services.orchestration.common import get_run_for_project, jdump, jload, now_iso

DEFAULT_EFFECTIVE_AS_OF_DATE = "2026-11-04"
_STRICT_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_STRICT_ISO_TIMESTAMP_RE = re.compile(
    r"^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2}:\d{2})(?:\.(\d{1,9}))?(Z|z|[+-]\d{2}:\d{2})?$"
)


def validate_iso_as_of_date(raw_date: Any) -> str:
    """Validate and return a strict ISO-8601 calendar date (`YYYY-MM-DD`), raising `ValueError` otherwise."""
    if not isinstance(raw_date, str):
        raise ValueError(f"Invalid as_of_date {raw_date!r}: expected YYYY-MM-DD string.")
    s = raw_date.strip()
    if not _STRICT_ISO_DATE_RE.match(s):
        raise ValueError(f"Invalid as_of_date {raw_date!r}: expected strict YYYY-MM-DD format.")
    try:
        _iso_date.fromisoformat(s)
    except ValueError as exc:
        raise ValueError(f"Invalid calendar as_of_date {raw_date!r}: {exc}") from exc
    return s


def parse_chronological_evidence_date(
    raw_value: Any,
    *,
    field_name: str = "effective_date",
    context_label: str = "",
) -> str:
    """Parse an evidence chronological field into a canonical UTC ISO-8601 calendar date (`YYYY-MM-DD`).

    Accepted grammar (`DELIB-023` / `D1.2`):
      1. Strict zero-padded ISO-8601 Gregorian calendar date: `YYYY-MM-DD`.
      2. Strict zero-padded ISO-8601 timestamp: `YYYY-MM-DD[T ]HH:MM:SS[.f{1..9}][Z|±HH:MM]`
         (converted to UTC when offset-aware, or interpreted as UTC when naive, and normalized to `YYYY-MM-DD`).

    Rejects non-strings, non-zero-padded dates (e.g. `'2027-1-1'`), locale dates, and impossible Gregorian
    dates (e.g. `'2026-02-31'`, `'2025-02-29'`) with a specific field-identifying `ValueError`.
    """
    ctx_suffix = f" ({context_label})" if context_label else ""
    if not isinstance(raw_value, str):
        raise ValueError(
            f"Invalid {field_name} {raw_value!r}{ctx_suffix}: expected ISO-8601 YYYY-MM-DD or timestamp string."
        )
    s = raw_value.strip()
    if _STRICT_ISO_DATE_RE.match(s):
        try:
            _iso_date.fromisoformat(s)
        except ValueError as exc:
            raise ValueError(f"Invalid calendar {field_name} {raw_value!r}{ctx_suffix}: {exc}") from exc
        return s

    ts_m = _STRICT_ISO_TIMESTAMP_RE.match(s)
    if ts_m:
        date_part, time_part, frac_part, tz_part = ts_m.groups()
        try:
            _iso_date.fromisoformat(date_part)
        except ValueError as exc:
            raise ValueError(f"Invalid calendar {field_name} {raw_value!r}{ctx_suffix}: {exc}") from exc
        frac_norm = f".{frac_part[:6].ljust(6, '0')}" if frac_part else ""
        tz_norm = "+00:00" if (tz_part in (None, "", "Z", "z")) else tz_part
        iso_norm = f"{date_part}T{time_part}{frac_norm}{tz_norm}"
        try:
            dt = _iso_datetime.fromisoformat(iso_norm)
        except ValueError as exc:
            raise ValueError(f"Invalid timestamp {field_name} {raw_value!r}{ctx_suffix}: {exc}") from exc
        return dt.astimezone(_iso_tz.utc).date().isoformat()

    raise ValueError(
        f"Invalid {field_name} {raw_value!r}{ctx_suffix}: expected strict ISO-8601 YYYY-MM-DD or YYYY-MM-DDTHH:MM:SS[Z|±HH:MM]."
    )


def validate_quote_chronology_records(quotes: Any) -> None:
    """Validate explicit chronological fields (`effective_date`, `date`, `valid_until`) on quote payloads."""
    if not isinstance(quotes, list):
        return
    for idx, q in enumerate(quotes):
        if not isinstance(q, dict):
            continue
        sup_label = str(q.get("supplier_id") or q.get("option_id") or q.get("name") or f"index_{idx}")
        rev_label = q.get("revision", 1)
        ctx = f"supplier='{sup_label}' revision={rev_label}"
        for fname in ("effective_date", "date", "valid_until"):
            if fname in q and q[fname] is not None and str(q[fname]).strip() != "":
                parse_chronological_evidence_date(q[fname], field_name=fname, context_label=ctx)

INPUT_KIND_TO_TOOLS: Dict[str, Set[str]] = {
    "raw_quotes": {"resolve_quote_revisions", "compare_options_against_constraints"},
    "workspace_config": {
        "inspect_repository_workspace",
        "run_repository_test_suite",
        "apply_and_verify_repository_patch",
    },
    "financial_ledger": {"decimal_calculate_and_reconcile"},
    "dataset_rows": {"analyze_structured_dataset"},
    "research_queries": {"search_and_retrieve_sources"},
    "web_app_bundle": {"verify_web_application_behavior"},
    "effective_as_of_date": {
        "resolve_quote_revisions",
        "compare_options_against_constraints",
        "search_and_retrieve_sources",
    },
}

VERIFIER_TO_INPUT_KINDS: Dict[str, Set[str]] = {
    "verifier:quote_reconciliation_v1": {"raw_quotes", "effective_as_of_date"},
    "verifier:option_constraint_comparison_v1": {"raw_quotes", "effective_as_of_date"},
    "verifier:grounded_recommendation_memo_v1": {"raw_quotes", "effective_as_of_date"},
    "verifier:repo_inspection_and_reproduction_v1": {"workspace_config"},
    "verifier:protected_repo_bugfix_v1": {"workspace_config"},
    "verifier:repo_change_summary_v1": {"workspace_config"},
    "verifier:financial_reconciliation_v1": {"financial_ledger"},
    "verifier:structured_data_analysis_v1": {"dataset_rows"},
    "verifier:research_synthesis_v1": {"research_queries", "effective_as_of_date"},
    "verifier:web_app_verification_v1": {"web_app_bundle"},
}


def resolve_consumed_input_kinds_for_contracts(contracts: Any) -> Set[str]:
    """Return the exact subset of domain-input kinds actually consumed by `contracts` (DELIB-022 / L1.2)."""
    consumed: Set[str] = set()
    for tc in list(contracts or []):
        if not isinstance(tc, dict):
            continue
        tool_id = str(tc.get("selected_tool") or "").strip()
        ver_id = str(tc.get("verifier_id") or "").strip()
        if tool_id:
            for kind, tools in INPUT_KIND_TO_TOOLS.items():
                if tool_id in tools:
                    consumed.add(kind)
        if ver_id and ver_id in VERIFIER_TO_INPUT_KINDS:
            consumed.update(VERIFIER_TO_INPUT_KINDS[ver_id])
    return consumed


def canonical_input_digest(payload: Any) -> str:
    """Compute a deterministic SHA-256 digest over any JSON-serializable input payload."""
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _infer_legacy_kind_and_payload(qd: Dict[str, Any]) -> Optional[tuple[str, Any]]:
    kind = qd.get("domain_input_kind")
    if kind == "raw_quotes" or (kind is None and isinstance(qd.get("raw_quotes"), list)):
        return "raw_quotes", qd.get("raw_quotes")
    if kind == "workspace_config" or (kind is None and (qd.get("workspace_path") or qd.get("holdout_test_dir"))):
        return "workspace_config", {
            "workspace_path": qd.get("workspace_path"),
            "holdout_test_dir": qd.get("holdout_test_dir"),
        }
    if kind == "financial_ledger" or (kind is None and isinstance(qd.get("financial_ledger"), dict)):
        return "financial_ledger", qd.get("financial_ledger")
    if kind == "dataset_rows" or (kind is None and isinstance(qd.get("dataset_rows"), list)):
        return "dataset_rows", {
            "dataset_rows": qd.get("dataset_rows"),
            "group_by": qd.get("group_by"),
            "value_field": qd.get("value_field"),
        }
    if kind == "research_queries" or (kind is None and isinstance(qd.get("research_queries"), list)):
        return "research_queries", qd.get("research_queries")
    if kind == "web_app_bundle" or (kind is None and isinstance(qd.get("web_app_bundle"), dict)):
        return "web_app_bundle", qd.get("web_app_bundle")
    if kind == "effective_as_of_date" and qd.get("effective_as_of_date"):
        return "effective_as_of_date", str(qd.get("effective_as_of_date"))
    return None


def _scan_persisted_domain_inputs(project_id: str) -> Dict[str, Dict[str, Any]]:
    """Scan `project_epistemic_items` returning active snapshot, max revision, and active item IDs per kind."""
    state: Dict[str, Dict[str, Any]] = {}
    conn = get_db_connection()
    try:
        rows = conn.execute(
            """SELECT id, verification_status, qualifiers_json
               FROM project_epistemic_items
               WHERE project_id = ?
               ORDER BY created_at DESC, rowid DESC""",
            (project_id,),
        ).fetchall()
    finally:
        conn.close()

    for r in rows:
        qd = jload(r["qualifiers_json"], {})
        if not isinstance(qd, dict):
            continue
        inferred = _infer_legacy_kind_and_payload(qd)
        if inferred is None:
            continue
        kind, payload = inferred
        rev = int(qd.get("input_revision") or 1)
        dig = str(qd.get("canonical_sha256") or canonical_input_digest(payload))
        v_status = str(r["verification_status"] or "observed").lower()

        slot = state.setdefault(
            kind,
            {
                "max_revision": 0,
                "active_payload": None,
                "active_revision": 0,
                "active_digest": None,
                "active_item_ids": [],
                "active_qualifiers": {},
            },
        )
        if rev > slot["max_revision"]:
            slot["max_revision"] = rev
        if v_status not in ("stale", "superseded"):
            slot["active_item_ids"].append(str(r["id"]))
            if slot["active_payload"] is None:
                slot["active_payload"] = payload
                slot["active_revision"] = rev
                slot["active_digest"] = dig
                slot["active_qualifiers"] = qd
    return state


def _invalidate_contracts_for_input_change(
    project_id: str,
    input_kind: str,
    new_revision: int,
    *,
    reopen_blocked_only: bool = False,
) -> List[str]:
    """Selectively mark producer contracts for `input_kind` + their downstream closure stale (or ready if awaiting input)."""
    from app.services.orchestration import working_memory as wm

    all_tcs = wm.list_task_contracts(project_id)
    if not all_tcs:
        return []

    affected_tools = INPUT_KIND_TO_TOOLS.get(input_kind, set())
    root_keys: Set[str] = set()
    awaiting_tag = f"awaiting_domain_input:{input_kind}"

    for tc in all_tcs:
        tool_id = str(tc.get("selected_tool") or "")
        blockers_str = json.dumps(tc.get("blocker_conditions") or [])
        if awaiting_tag in blockers_str:
            root_keys.add(tc["task_key"])
        elif not reopen_blocked_only and tool_id in affected_tools:
            root_keys.add(tc["task_key"])

    if not root_keys:
        return []

    # Compute transitive downstream closure via depends_on_task_keys
    closure: Set[str] = set(root_keys)
    changed = True
    while changed:
        changed = False
        for tc in all_tcs:
            tkey = tc["task_key"]
            if tkey in closure:
                continue
            deps = set(tc.get("depends_on_task_keys") or [])
            if deps & closure:
                closure.add(tkey)
                changed = True

    invalidated: List[str] = []
    now = now_iso()
    with db_transaction() as c:
        for tc in all_tcs:
            tkey = tc["task_key"]
            if tkey not in closure:
                continue
            cur_status = str(tc.get("status") or "ready")
            blockers_str = json.dumps(tc.get("blocker_conditions") or [])
            if cur_status == "blocked" and awaiting_tag in blockers_str:
                new_status = "ready"
                reason = f"Required input '{input_kind}' supplied (revision {new_revision})"
            elif reopen_blocked_only:
                continue
            elif cur_status in ("verified", "completed", "failed", "blocked"):
                new_status = "stale"
                reason = f"Domain input '{input_kind}' updated to revision {new_revision}"
            else:
                # Already pending/ready/stale: reset retry counters for the fresh evidence revision
                new_status = cur_status
                reason = f"Domain input '{input_kind}' updated to revision {new_revision}"

            c.execute(
                """UPDATE project_task_contracts
                   SET status = ?,
                       attempts_used = 0,
                       blocker_conditions_json = '[]',
                       stale_reason = ?,
                       updated_at = ?
                 WHERE project_id = ? AND task_key = ?""",
                (new_status, reason, now, project_id, tkey),
            )
            invalidated.append(tkey)

    wm.GLOBAL_WORKING_SET_CACHE.evict_project(project_id)
    return invalidated


def record_project_domain_inputs(
    project_id: str,
    *,
    run_id: Optional[str] = None,
    quotes_data: Optional[List[Dict[str, Any]]] = None,
    workspace_path: Optional[str] = None,
    holdout_test_dir: Optional[str] = None,
    financial_ledger: Optional[Dict[str, Any]] = None,
    dataset_rows: Optional[List[Dict[str, Any]]] = None,
    group_by: Optional[str] = None,
    value_field: Optional[str] = None,
    research_queries: Optional[List[str]] = None,
    web_app_bundle: Optional[Dict[str, Any]] = None,
    as_of_date: Optional[str] = None,
) -> Dict[str, Any]:
    """Persist any newly supplied domain inputs as immutable revisions and return the active input snapshot."""
    from app.services.orchestration import working_memory as wm

    if run_id is None:
        run = get_run_for_project(project_id)
        run_id = run["id"] if run else None

    persisted = _scan_persisted_domain_inputs(project_id)

    def _upsert_kind(kind: str, canonical_payload: Any, qualifiers_extra: Dict[str, Any], statement: str) -> None:
        nonlocal persisted
        new_digest = canonical_input_digest(canonical_payload)
        slot = persisted.get(kind)
        if slot and slot["active_digest"] == new_digest:
            # Exact idempotent retry of the currently active revision!
            return

        prior_max = int(slot["max_revision"]) if slot else 0
        new_rev = prior_max + 1
        active_ids = list(slot["active_item_ids"]) if slot else []

        if active_ids:
            now = now_iso()
            with db_transaction() as c:
                placeholders = ",".join("?" for _ in active_ids)
                c.execute(
                    f"""UPDATE project_epistemic_items
                        SET verification_status = 'superseded',
                            stale_reason = ?,
                            updated_at = ?
                        WHERE project_id = ? AND id IN ({placeholders})""",
                    [f"Superseded by {kind} revision {new_rev}", now, project_id, *active_ids],
                )

        wm.record_epistemic_item(
            project_id,
            epistemic_category="source_observation",
            statement=statement,
            verification_status="observed",
            run_id=run_id,
            qualifiers={
                **qualifiers_extra,
                "domain_input_kind": kind,
                "input_revision": new_rev,
                "canonical_sha256": new_digest,
            },
            idempotency_key=f"domain_input:{project_id}:{kind}:rev{new_rev}:{new_digest[:16]}",
        )

        # Invalidate dependent contracts if replacing a prior revision, or reopen contracts blocked on missing input
        _invalidate_contracts_for_input_change(
            project_id,
            kind,
            new_rev,
            reopen_blocked_only=(prior_max == 0),
        )
        persisted = _scan_persisted_domain_inputs(project_id)

    if quotes_data is not None:
        validate_quote_chronology_records(quotes_data)
        _upsert_kind(
            "raw_quotes",
            quotes_data,
            {"raw_quotes": quotes_data},
            f"Attached {len(quotes_data)} supplier quote records (immutable snapshot).",
        )

    if workspace_path is not None or holdout_test_dir is not None:
        prev_ws_q = (persisted.get("workspace_config") or {}).get("active_qualifiers") or {}
        eff_ws = workspace_path if workspace_path is not None else prev_ws_q.get("workspace_path")
        eff_hold = holdout_test_dir if holdout_test_dir is not None else prev_ws_q.get("holdout_test_dir")
        ws_payload = {"workspace_path": eff_ws, "holdout_test_dir": eff_hold}
        _upsert_kind(
            "workspace_config",
            ws_payload,
            ws_payload,
            f"Bound scoped repository workspace '{eff_ws}' for bug-fix verification.",
        )

    if financial_ledger is not None:
        _upsert_kind(
            "financial_ledger",
            financial_ledger,
            {"financial_ledger": financial_ledger},
            "Attached financial reconciliation ledger snapshot.",
        )

    if dataset_rows is not None:
        ds_payload = {"dataset_rows": dataset_rows, "group_by": group_by, "value_field": value_field}
        _upsert_kind(
            "dataset_rows",
            ds_payload,
            ds_payload,
            f"Attached structured dataset ({len(dataset_rows)} rows).",
        )

    if research_queries is not None:
        _upsert_kind(
            "research_queries",
            research_queries,
            {"research_queries": research_queries},
            f"Attached {len(research_queries)} explicit research query specification(s).",
        )

    if web_app_bundle is not None:
        _upsert_kind(
            "web_app_bundle",
            web_app_bundle,
            {"web_app_bundle": web_app_bundle},
            "Attached web application verification bundle.",
        )

    # Effective as_of_date policy (DELIB-018 / D1):
    # - Explicit `as_of_date` (`as_of_date is not None`) is ALWAYS validated and revision-recorded
    #   (even when equal to `DEFAULT_EFFECTIVE_AS_OF_DATE`), deduplicating idempotently if unchanged.
    # - Omitted `as_of_date` (`as_of_date is None`) preserves the project's pinned `effective_as_of_date`,
    #   or initializes a brand-new project to `DEFAULT_EFFECTIVE_AS_OF_DATE`.
    existing_date_slot = persisted.get("effective_as_of_date")
    if as_of_date is not None:
        validated_date = validate_iso_as_of_date(as_of_date)
        stmt = (
            f"Pinned project effective as-of date to {validated_date}."
            if (existing_date_slot is None or not existing_date_slot.get("active_payload"))
            else f"Updated project effective as-of date to {validated_date}."
        )
        _upsert_kind(
            "effective_as_of_date",
            validated_date,
            {"effective_as_of_date": validated_date, "as_of_date_explicit": True},
            stmt,
        )
    elif existing_date_slot is None or not existing_date_slot.get("active_payload"):
        pinned_date = DEFAULT_EFFECTIVE_AS_OF_DATE
        _upsert_kind(
            "effective_as_of_date",
            pinned_date,
            {"effective_as_of_date": pinned_date, "as_of_date_explicit": False},
            f"Pinned project effective as-of date to {pinned_date}.",
        )

    return load_active_domain_inputs(project_id)


def load_active_domain_inputs(project_id: str) -> Dict[str, Any]:
    """Read-only loader returning the latest active immutable revision of every domain input for `project_id`."""
    persisted = _scan_persisted_domain_inputs(project_id)

    quotes = (persisted.get("raw_quotes") or {}).get("active_payload")
    ws_cfg = (persisted.get("workspace_config") or {}).get("active_qualifiers") or {}
    fin_ledger = (persisted.get("financial_ledger") or {}).get("active_payload")
    ds_qual = (persisted.get("dataset_rows") or {}).get("active_qualifiers") or {}
    res_queries = (persisted.get("research_queries") or {}).get("active_payload")
    web_bundle = (persisted.get("web_app_bundle") or {}).get("active_payload")
    eff_date_slot = persisted.get("effective_as_of_date") or {}
    eff_date = eff_date_slot.get("active_payload") or DEFAULT_EFFECTIVE_AS_OF_DATE
    eff_date_quals = eff_date_slot.get("active_qualifiers") or {}
    as_of_date_explicit = bool(eff_date_quals.get("as_of_date_explicit", False))

    input_revisions: Dict[str, int] = {}
    input_digests: Dict[str, str] = {}
    for kind, slot in persisted.items():
        if slot.get("active_revision"):
            input_revisions[kind] = int(slot["active_revision"])
        if slot.get("active_digest"):
            input_digests[kind] = str(slot["active_digest"])

    evidence_digest = canonical_input_digest(input_digests)

    return {
        "quotes": quotes,
        "workspace_path": str(ws_cfg["workspace_path"]) if ws_cfg.get("workspace_path") else None,
        "holdout_test_dir": str(ws_cfg["holdout_test_dir"]) if ws_cfg.get("holdout_test_dir") else None,
        "financial_ledger": fin_ledger,
        "dataset_rows": ds_qual.get("dataset_rows"),
        "group_by": ds_qual.get("group_by"),
        "value_field": ds_qual.get("value_field"),
        "research_queries": res_queries,
        "web_app_bundle": web_bundle,
        "effective_as_of_date": str(eff_date),
        "as_of_date_explicit": as_of_date_explicit,
        "input_revisions": input_revisions,
        "input_digests": input_digests,
        "evidence_binding_digest": evidence_digest,
    }


def build_coherent_user_status(project_id: str) -> Dict[str, Any]:
    """Assemble the user-facing structured progress report for a durable project."""
    ledger = intake_mod.load_durable_requirement_ledger(project_id)
    mem = context_manager.get_project_memory_state(project_id)
    run = get_run_for_project(project_id)
    arts = artifact_manager.list_artifacts(project_id)
    valid_arts = [a for a in arts if a.get("validation_state") == "valid"]
    budget = telemetry.get_budget(run["id"]) if run else {}

    objs = ledger.get_items_by_category(intake_mod.RequirementKind.OBJECTIVE)
    constraints = ledger.get_items_by_category(intake_mod.RequirementKind.CONSTRAINT)
    deliverables = ledger.get_items_by_category(intake_mod.RequirementKind.DELIVERABLE)
    missing = ledger.get_items_by_category(intake_mod.RequirementKind.MISSING_INFO)
    assumptions = ledger.get_items_by_category(intake_mod.RequirementKind.ASSUMPTION)

    return {
        "project_id": project_id,
        "run_id": run["id"] if run else None,
        "run_state": run["state"] if run else "DRAFT",
        "cycle_phase": mem.get("current_cycle_phase", "understand"),
        "escalation_step": mem.get("escalation_step", 1),
        "understanding": {
            "objective": objs[0].text if objs else "",
            "active_constraints": [c.text for c in constraints],
            "requested_deliverables": [d.text for d in deliverables],
            "requirement_revision": ledger.revision_number,
        },
        "current_action": mem.get("next_action") or {"description": "Ready for next step"},
        "completed_work": {
            "artifacts_count": len(valid_arts),
            "artifacts": [
                {
                    "id": a["id"],
                    "filename": a["filename"],
                    "sha256": a["sha256"],
                    "validation_state": a["validation_state"],
                    "provenance": a["provenance"],
                }
                for a in valid_arts
            ],
            "completed_steps": mem.get("completed_work", []),
        },
        "uncertainty_and_blockers": {
            "material_missing_info": [m.text for m in missing],
            "disclosed_assumptions": [a.text for a in assumptions] + mem.get("assumptions", []),
            "unresolved_questions": mem.get("unresolved_questions", []),
            "contradictions": mem.get("contradictions", []),
        },
        "remaining_budget": {
            "tasks_remaining": max(0, int(budget.get("max_tasks", 20)) - int(budget.get("used_tasks", 0))) if budget else 20,
            "inference_remaining": max(0, int(budget.get("max_inference_requests", 25)) - int(budget.get("used_inference_requests", 0))) if budget else 25,
            "tokens_remaining": max(0, int(budget.get("max_tokens", 50000)) - int(budget.get("used_tokens", 0))) if budget else 50000,
        },
    }
