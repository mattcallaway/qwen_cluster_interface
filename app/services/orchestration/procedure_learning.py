"""Scoped Procedure & Outcome Learning Registry (DELIB-004, DELIB-011, DELIB-012, DELIB-016 / L1).

Manages `procedure_outcome_registry` with durable logical `completion_identity` deduplication
that survives single-outcome revocation, zero-step replays, restarts, and concurrent replay calls,
while supporting crash-pending write recovery, strategy-level prohibition, explicit reinstatement,
and execution-backed attribution metadata.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from typing import Any, Dict, Iterable, List, Optional

from app.database import db_transaction, get_db_connection
from app.services.orchestration.common import jdump, jload, new_id, now_iso


_VALID_OUTCOME_STATUSES = {"verified_success", "partial", "failed", "revoked"}


def _normalize_outcome_status(raw_status: str) -> str:
    s = str(raw_status or "").strip()
    if s in ("repair_exhausted", "failed_pattern", "error", "blocked"):
        return "failed"
    if s in _VALID_OUTCOME_STATUSES:
        return s
    return "failed"


def compute_completion_identity(
    *,
    project_id: Optional[str],
    evidence_run_id: Optional[str],
    task_category: str,
    procedure_key: str,
    requirement_revision: int,
    evidence_binding_digest: str = "",
    input_revisions: Optional[Dict[str, Any]] = None,
    input_digests: Optional[Dict[str, str]] = None,
    verified_contracts: Optional[Iterable[Dict[str, Any]]] = None,
) -> str:
    """Compute a deterministic logical completion identity (`cid:<sha256>`) from verified work and consumed evidence.

    Binds (`DELIB-016` / `DELIB-022` / `L1.2`):
      - `project_id`, `evidence_run_id`, `task_category`, `procedure_key`
      - verified contract execution tuples (`task_key`, `selected_tool`, `verifier_id`, `contract_revision`,
        `bound_requirement_revision`, `last_checkpoint_ref`, `last_artifact_id`, `receipt_signature`)
      - ONLY the `input_revisions` and `input_digests` for domain-input kinds actually consumed by
        `verified_contracts` (so attaching unrelated/unconsumed project evidence never alters the completion
        identity of already-verified work, while modifying consumed inputs or `A -> B -> A` re-executions
        produces a distinct identity).
    """
    if not project_id:
        return ""
    from app.services.orchestration.evidence_context import resolve_consumed_input_kinds_for_contracts

    vc_list = list(verified_contracts or [])
    consumed_kinds = resolve_consumed_input_kinds_for_contracts(vc_list) if vc_list else None

    norm_input_revs = {
        str(k): int(v)
        for k, v in sorted((input_revisions or {}).items(), key=lambda kv: str(kv[0]))
        if v is not None and (consumed_kinds is None or str(k) in consumed_kinds)
    }
    if vc_list:
        consumed_digests = {
            str(k): str(v)
            for k, v in sorted((input_digests or {}).items(), key=lambda kv: str(kv[0]))
            if v and (consumed_kinds is not None and str(k) in consumed_kinds)
        }
        scoped_evidence_digest = (
            hashlib.sha256(
                json.dumps(consumed_digests, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
            ).hexdigest()
            if consumed_digests
            else ""
        )
        eff_req_rev = max(
            (int(tc.get("bound_requirement_revision") or requirement_revision) for tc in vc_list),
            default=int(requirement_revision),
        )
    else:
        scoped_evidence_digest = str(evidence_binding_digest or "")
        eff_req_rev = int(requirement_revision)

    contract_tuples: List[Dict[str, Any]] = []
    for tc in sorted(vc_list, key=lambda item: str(item.get("task_key") or "")):
        rec = tc.get("verification_receipt") if isinstance(tc.get("verification_receipt"), dict) else {}
        ckpts = list(tc.get("checkpoint_refs") or [])
        arts = list(tc.get("output_artifact_ids") or [])
        contract_tuples.append({
            "task_key": str(tc.get("task_key") or ""),
            "selected_tool": str(tc.get("selected_tool") or ""),
            "verifier_id": str(tc.get("verifier_id") or ""),
            "contract_revision": int(tc.get("contract_revision") or 1),
            "bound_requirement_revision": int(tc.get("bound_requirement_revision") or eff_req_rev),
            "last_checkpoint_ref": str(ckpts[-1]) if ckpts else "",
            "last_artifact_id": str(arts[-1]) if arts else "",
            "receipt_signature": str(rec.get("signature") or ""),
        })
    payload = {
        "schema": "qc.procedure_completion_identity.v2",
        "project_id": str(project_id),
        "evidence_run_id": str(evidence_run_id or ""),
        "task_category": str(task_category),
        "procedure_key": str(procedure_key),
        "requirement_revision": eff_req_rev,
        "consumed_evidence_digest": scoped_evidence_digest,
        "consumed_input_revisions": norm_input_revs,
        "verified_contracts": contract_tuples,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return "cid:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def record_procedure_outcome(
    *,
    task_category: str,
    procedure_key: str,
    outcome_status: str,
    procedure_summary: str,
    project_id: Optional[str] = None,
    scope_type: str = "task_category",
    model_id: Optional[str] = None,
    requested_model_id: Optional[str] = None,
    producing_actor_kind: str = "unspecified",
    attribution: Optional[Dict[str, Any]] = None,
    strategy_signature: Optional[Dict[str, Any]] = None,
    completion_identity: str = "",
    failure_pattern: str = "",
    evidence_run_id: Optional[str] = None,
    evidence_task_id: Optional[str] = None,
    verification_digest: str = "",
    latency_seconds: Optional[float] = None,
    tokens_used: Optional[int] = None,
) -> Dict[str, Any]:
    """Record a verified procedure outcome or failure pattern with provenance in `procedure_outcome_registry`.

    Enforces:
    1. Strategy-level prohibition (`prohibited_strategy = 1 AND revoked = 1`) blocks future `verified_success`
       emissions for `(task_category, procedure_key)` across all projects until reinstated.
    2. Durable `completion_identity` deduplication checks across BOTH active (`revoked = 0`) and revoked
       (`revoked = 1`) rows so zero-step replays never resurrect a revoked completion outcome.
    3. `failed` outcomes preserve failure history without colliding with `verified_success` completion identities.
    """
    outcome_status = _normalize_outcome_status(outcome_status)
    eff_completion_id = str(completion_identity or "").strip() if outcome_status == "verified_success" else ""
    rec_id = new_id("proc")
    now = now_iso()
    attr_json = jdump(attribution or {})
    strat_json = jdump(strategy_signature or {})

    with db_transaction() as conn:
        if outcome_status == "verified_success":
            prohibited_row = conn.execute(
                """SELECT id, revoked_reason FROM procedure_outcome_registry
                    WHERE task_category = ?
                      AND procedure_key = ?
                      AND revoked = 1
                      AND prohibited_strategy = 1
                    LIMIT 1""",
                (task_category, procedure_key),
            ).fetchone()
            if prohibited_row:
                return {
                    "id": str(prohibited_row["id"]),
                    "task_category": task_category,
                    "procedure_key": procedure_key,
                    "outcome_status": "revoked",
                    "deduplicated": True,
                    "suppressed_by_prohibition": True,
                }

        if eff_completion_id:
            existing_by_cid = conn.execute(
                """SELECT id, outcome_status, revoked FROM procedure_outcome_registry
                    WHERE completion_identity = ?
                    LIMIT 1""",
                (eff_completion_id,),
            ).fetchone()
            if existing_by_cid:
                return {
                    "id": str(existing_by_cid["id"]),
                    "task_category": task_category,
                    "procedure_key": procedure_key,
                    "outcome_status": str(existing_by_cid["outcome_status"]),
                    "revoked": bool(existing_by_cid["revoked"]),
                    "completion_identity": eff_completion_id,
                    "deduplicated": True,
                    "suppressed_by_revocation": bool(existing_by_cid["revoked"]),
                }
        elif project_id:
            if outcome_status == "verified_success":
                existing_proc = conn.execute(
                    """SELECT id, outcome_status, revoked FROM procedure_outcome_registry
                        WHERE project_id = ?
                          AND COALESCE(evidence_run_id, '') = COALESCE(?, '')
                          AND procedure_key = ?
                          AND outcome_status IN ('verified_success', 'revoked')
                          AND COALESCE(verification_digest, '') = COALESCE(?, '')
                        LIMIT 1""",
                    (project_id, evidence_run_id, procedure_key, verification_digest),
                ).fetchone()
            else:
                existing_proc = conn.execute(
                    """SELECT id, outcome_status, revoked FROM procedure_outcome_registry
                        WHERE project_id = ?
                          AND COALESCE(evidence_run_id, '') = COALESCE(?, '')
                          AND procedure_key = ?
                          AND outcome_status = ?
                          AND COALESCE(failure_pattern, '') = COALESCE(?, '')
                          AND COALESCE(verification_digest, '') = COALESCE(?, '')
                          AND revoked = 0
                        LIMIT 1""",
                    (project_id, evidence_run_id, procedure_key, outcome_status, failure_pattern, verification_digest),
                ).fetchone()
            if existing_proc:
                return {
                    "id": str(existing_proc["id"]),
                    "task_category": task_category,
                    "procedure_key": procedure_key,
                    "outcome_status": str(existing_proc["outcome_status"]),
                    "revoked": bool(existing_proc["revoked"]),
                    "deduplicated": True,
                    "suppressed_by_revocation": bool(existing_proc["revoked"]),
                }

        try:
            conn.execute(
                """INSERT INTO procedure_outcome_registry (
                    id, scope_type, project_id, task_category, procedure_key, model_id,
                    requested_model_id, producing_actor_kind, attribution_json, strategy_signature_json,
                    completion_identity, prohibited_strategy,
                    outcome_status, procedure_summary, failure_pattern, evidence_run_id,
                    evidence_task_id, verification_digest, latency_seconds, tokens_used,
                    revoked, revoked_reason, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?, ?, ?, ?, 0, '', ?, ?)""",
                (
                    rec_id,
                    scope_type,
                    project_id,
                    task_category,
                    procedure_key,
                    model_id,
                    requested_model_id,
                    str(producing_actor_kind or "unspecified"),
                    attr_json,
                    strat_json,
                    eff_completion_id,
                    outcome_status,
                    procedure_summary,
                    failure_pattern,
                    evidence_run_id,
                    evidence_task_id,
                    verification_digest,
                    latency_seconds,
                    tokens_used,
                    now,
                    now,
                ),
            )
        except sqlite3.IntegrityError:
            if eff_completion_id:
                winner = conn.execute(
                    "SELECT id, outcome_status, revoked FROM procedure_outcome_registry WHERE completion_identity = ? LIMIT 1",
                    (eff_completion_id,),
                ).fetchone()
                if winner:
                    return {
                        "id": str(winner["id"]),
                        "task_category": task_category,
                        "procedure_key": procedure_key,
                        "outcome_status": str(winner["outcome_status"]),
                        "revoked": bool(winner["revoked"]),
                        "completion_identity": eff_completion_id,
                        "deduplicated": True,
                        "suppressed_by_revocation": bool(winner["revoked"]),
                    }
            raise

    return {
        "id": rec_id,
        "task_category": task_category,
        "procedure_key": procedure_key,
        "outcome_status": outcome_status,
        "completion_identity": eff_completion_id,
    }


def query_verified_procedures(task_category: str, include_revoked: bool = False) -> List[Dict[str, Any]]:
    """Retrieve non-revoked verified procedures for a task category (excluding prohibited strategies)."""
    conn = get_db_connection()
    try:
        if include_revoked:
            sql = "SELECT * FROM procedure_outcome_registry WHERE task_category = ? ORDER BY created_at DESC LIMIT 20"
            rows = conn.execute(sql, (task_category,)).fetchall()
        else:
            sql = """
                SELECT p.*
                  FROM procedure_outcome_registry p
                 WHERE p.task_category = ?
                   AND p.revoked = 0
                   AND p.outcome_status = 'verified_success'
                   AND NOT EXISTS (
                       SELECT 1
                         FROM procedure_outcome_registry b
                        WHERE b.task_category = p.task_category
                          AND b.procedure_key = p.procedure_key
                          AND b.revoked = 1
                          AND b.prohibited_strategy = 1
                   )
                 ORDER BY p.created_at DESC
                 LIMIT 10
            """
            rows = conn.execute(sql, (task_category,)).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def query_failure_patterns(task_category: str, limit: int = 5) -> List[Dict[str, Any]]:
    """Retrieve recent non-revoked failure patterns for a task category to guide strategy escalation."""
    conn = get_db_connection()
    try:
        rows = conn.execute(
            """SELECT * FROM procedure_outcome_registry
               WHERE task_category = ?
                 AND revoked = 0
                 AND outcome_status = 'failed'
                 AND failure_pattern != ''
               ORDER BY created_at DESC LIMIT ?""",
            (task_category, max(1, int(limit))),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def revoke_procedure_outcome(
    procedure_id: str,
    reason: str,
    *,
    prohibit_strategy: bool = False,
) -> bool:
    """Revoke a previously recorded procedure so it is never reused (or resurrected on replay).

    When `prohibit_strategy=True`, marks `(task_category, procedure_key)` as a prohibited strategy
    so even separate projects cannot emit or retrieve active verified procedures for that strategy
    until explicitly reinstated via `reinstate_procedure_outcome`.
    """
    with db_transaction() as conn:
        cur = conn.execute(
            """UPDATE procedure_outcome_registry
                  SET revoked = 1,
                      prohibited_strategy = ?,
                      outcome_status = 'revoked',
                      revoked_reason = ?,
                      updated_at = ?
                WHERE id = ?""",
            (1 if prohibit_strategy else 0, str(reason or "revoked"), now_iso(), procedure_id),
        )
        return cur.rowcount > 0


def resolve_execution_backed_attribution(
    *,
    project_id: Optional[str],
    eff_run_id: Optional[str],
    all_tcs: Iterable[Dict[str, Any]],
    repair_events: Optional[Iterable[Dict[str, Any]]] = None,
    preferred_model: Optional[str] = None,
) -> Dict[str, Any]:
    """Derive truthful model attribution strictly from authenticated completed worker executions (DELIB-019 / L2).

    Never substitutes `preferred_model` when execution was deterministic or fell back without an
    authenticated completed worker execution producing an accepted verified contract output.
    """
    tc_list = list(all_tcs or [])
    rep_list = list(repair_events or [])

    accepted_models: List[str] = []
    failed_models: List[str] = []
    deterministic_tools: List[str] = []
    authenticated_leases: List[str] = []
    verification_methods: List[str] = []
    contract_producers: Dict[str, Dict[str, Any]] = {}
    total_tokens = 0
    total_latency = 0.0
    counted_leases: set[str] = set()

    for rep in rep_list:
        m_att = str(rep.get("attempted_model") or "").strip()
        if m_att and m_att not in failed_models:
            failed_models.append(m_att)

    conn = get_db_connection()
    try:
        for tc in tc_list:
            tkey = str(tc.get("task_key") or "")
            tool_id = str(tc.get("selected_tool") or "")
            out_sum = tc.get("output_summary") if isinstance(tc.get("output_summary"), dict) else {}
            rec = tc.get("verification_receipt") if isinstance(tc.get("verification_receipt"), dict) else {}
            v_method = str(rec.get("verification_method") or tc.get("verification_method") or "")
            if v_method and v_method not in verification_methods:
                verification_methods.append(v_method)

            lease_id = str(out_sum.get("lease_id") or "").strip()
            actor = str(out_sum.get("producing_actor") or "")

            verified_model: Optional[str] = None
            if lease_id:
                lease_row = conn.execute(
                    """SELECT l.id AS lease_id,
                              l.task_id AS task_id,
                              l.status AS lease_status,
                              e.id AS exec_id,
                              e.status AS exec_status,
                              e.runtime_seconds AS exec_runtime,
                              e.result_payload_json AS exec_payload,
                              t.input_data_json AS task_input_json,
                              t.result_data_json AS task_result_json
                         FROM worker_task_leases l
                         JOIN worker_executions e ON e.lease_id = l.id
                         LEFT JOIN tasks t ON t.id = l.task_id
                        WHERE l.id = ?
                          AND l.status = 'completed'
                          AND e.status = 'success'
                        ORDER BY e.created_at DESC
                        LIMIT 1""",
                    (lease_id,),
                ).fetchone()
                if lease_row:
                    if lease_id not in authenticated_leases:
                        authenticated_leases.append(lease_id)
                    mreq_row = conn.execute(
                        """SELECT model, prompt_tokens, gen_tokens, latency_s
                             FROM model_inference_requests
                            WHERE task_id = ?
                              AND status = 'completed'
                            ORDER BY created_at DESC
                            LIMIT 1""",
                        (lease_row["task_id"],),
                    ).fetchone()
                    exec_payload = jload(lease_row["exec_payload"], {})
                    task_res = jload(lease_row["task_result_json"], {})
                    task_inp = jload(lease_row["task_input_json"], {})

                    cand_model = (
                        (exec_payload.get("model") if isinstance(exec_payload, dict) else None)
                        or (mreq_row["model"] if mreq_row and mreq_row["model"] else None)
                        or (task_res.get("model") if isinstance(task_res, dict) else None)
                        or (task_inp.get("model") if isinstance(task_inp, dict) else None)
                        or out_sum.get("producing_model")
                    )
                    if cand_model and str(cand_model).strip():
                        verified_model = str(cand_model).strip()
                        if verified_model not in accepted_models:
                            accepted_models.append(verified_model)

                    if lease_id not in counted_leases:
                        counted_leases.add(lease_id)
                        if mreq_row:
                            total_tokens += int(mreq_row["prompt_tokens"] or 0) + int(mreq_row["gen_tokens"] or 0)
                            total_latency += float(mreq_row["latency_s"] or lease_row["exec_runtime"] or 0.0)
                        else:
                            total_latency += float(lease_row["exec_runtime"] or 0.0)

            if verified_model:
                contract_producers[tkey] = {
                    "producer_kind": "authenticated_worker_model",
                    "model_id": verified_model,
                    "lease_id": lease_id,
                    "selected_tool": tool_id,
                }
            else:
                if tool_id and tool_id not in deterministic_tools:
                    deterministic_tools.append(tool_id)
                contract_producers[tkey] = {
                    "producer_kind": "deterministic_tool" if actor != "authenticated_worker_model" else "unverified_or_fallback",
                    "model_id": None,
                    "lease_id": None,
                    "selected_tool": tool_id,
                }

        # Also capture failed model_inference_requests for this run if any timed out / failed
        if eff_run_id:
            fail_reqs = conn.execute(
                """SELECT DISTINCT model FROM model_inference_requests
                    WHERE run_id = ? AND status IN ('failed', 'timeout', 'cancelled') AND model != ''""",
                (eff_run_id,),
            ).fetchall()
            for fr in fail_reqs:
                fm = str(fr["model"]).strip()
                if fm and fm not in failed_models:
                    failed_models.append(fm)
    finally:
        conn.close()

    if not accepted_models:
        actor_kind = "deterministic_fallback" if failed_models else "deterministic_tool"
        primary_model: Optional[str] = None
    elif len(accepted_models) > 1:
        actor_kind = "multi_model_authenticated_workers"
        primary_model = accepted_models[-1]
    elif deterministic_tools:
        actor_kind = "hybrid_deterministic_and_worker"
        primary_model = accepted_models[-1]
    else:
        actor_kind = "authenticated_worker_model"
        primary_model = accepted_models[-1]

    attribution = {
        "schema": "qc.procedure_attribution.v1",
        "requested_model_id": preferred_model,
        "producing_actor_kind": actor_kind,
        "accepted_producing_models": accepted_models,
        "failed_attempt_models": failed_models,
        "deterministic_tools_executed": deterministic_tools,
        "authenticated_lease_ids": authenticated_leases,
        "verification_methods": verification_methods,
        "contract_producers": contract_producers,
        "attribution_confidence": "confirmed_db_lease_and_execution" if accepted_models else "confirmed_deterministic_no_worker_model",
    }
    return {
        "model_id": primary_model,
        "requested_model_id": preferred_model,
        "producing_actor_kind": actor_kind,
        "tokens_used": total_tokens if accepted_models else None,
        "latency_seconds": round(total_latency, 4) if accepted_models else None,
        "attribution": attribution,
    }


def summarize_verified_model_attribution(task_category: Optional[str] = None) -> Dict[str, Any]:
    """Summarize active verified procedures while isolating `legacy_unverified` and `deterministic_tool` rows."""
    conn = get_db_connection()
    try:
        params: List[Any] = []
        where_cat = ""
        if task_category:
            where_cat = " AND task_category = ?"
            params.append(task_category)
        rows = conn.execute(
            f"""SELECT model_id, producing_actor_kind, attribution_json
                  FROM procedure_outcome_registry
                 WHERE revoked = 0
                   AND outcome_status = 'verified_success'{where_cat}""",
            params,
        ).fetchall()
    finally:
        conn.close()

    auth_counts: Dict[str, int] = {}
    det_count = 0
    legacy_count = 0
    for r in rows:
        kind = str(r["producing_actor_kind"] or "legacy_unverified")
        mid = r["model_id"]
        if kind in ("legacy_unverified", "unspecified"):
            legacy_count += 1
        elif kind in ("deterministic_tool", "deterministic_fallback") or not mid:
            det_count += 1
        else:
            s_mid = str(mid)
            auth_counts[s_mid] = auth_counts.get(s_mid, 0) + 1

    return {
        "task_category": task_category,
        "authenticated_model_counts": auth_counts,
        "deterministic_only_count": det_count,
        "legacy_unverified_count": legacy_count,
        "total_active_verified": len(rows),
    }


def evaluate_procedural_experience_for_execution(
    *,
    candidate_categories: Iterable[str],
    enable_procedure_learning: bool = True,
    available_models: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Evaluate 4-stage procedural learning state (`retrieved -> eligible -> applied -> outcome_verified`) (DELIB-020 / L3).

    Separates:
    - `retrieved_procedure_ids` / `retrieved_failure_ids`: raw candidate rows in target categories.
    - `eligible_procedure_ids` / `eligible_failure_ids`: non-revoked, non-prohibited rows whose recorded
      tools and verifiers remain registered in the current runtime.
    - `applied_events` / `applied_source_ids`: populated ONLY when an eligible record concretely alters a
      coordinator or execution-handler decision (model pre-escalation, token pre-escalation, parallel
      contract ordering, dynamic planning hints, or Attempt-1 failure-avoidance guard).
    """
    from app.services.orchestration import tool_catalogue
    from app.services.orchestration.verifiers import REGISTERED_CONTROLLER_VERIFIERS

    cats = [str(c).strip() for c in dict.fromkeys(candidate_categories) if str(c).strip()]
    if not enable_procedure_learning or not cats:
        return {
            "enabled": bool(enable_procedure_learning),
            "categories_queried": cats,
            "retrieved_procedure_ids": [],
            "retrieved_failure_ids": [],
            "eligible_procedures": [],
            "eligible_procedure_ids": [],
            "eligible_failures": [],
            "eligible_failure_ids": [],
            "ineligible_reasons": {},
            "eligible_verified_model": None,
            "eligible_verified_model_source_id": None,
            "verified_tool_order": [],
            "verified_tool_order_source_id": None,
            "verified_strategy_examples": [],
            "failed_models": [],
            "failed_model_source_ids": {},
            "has_truncation_failures": False,
            "truncation_source_ids": [],
            "avoidance_checks": [],
            "avoidance_source_ids": [],
            "applied_events": [],
        }

    retrieved_procs: List[Dict[str, Any]] = []
    seen_proc_ids: set[str] = set()
    retrieved_fails: List[Dict[str, Any]] = []
    seen_fail_ids: set[str] = set()

    for cat in cats:
        # Include revoked rows in raw scan so `ineligible_reasons` accounts honestly for filtered candidates
        for row in query_verified_procedures(cat, include_revoked=True):
            rid = str(row["id"])
            if str(row.get("failure_pattern") or "").strip() and str(row.get("outcome_status") or "") == "failed":
                continue
            if rid not in seen_proc_ids:
                seen_proc_ids.add(rid)
                retrieved_procs.append(row)
        for frow in query_failure_patterns(cat, limit=8):
            fid = str(frow["id"])
            if fid not in seen_fail_ids:
                seen_fail_ids.add(fid)
                retrieved_fails.append(frow)

    # Active strategy prohibitions across queried categories
    active_active_ids_by_cat: Dict[str, set[str]] = {
        cat: {str(r["id"]) for r in query_verified_procedures(cat, include_revoked=False)}
        for cat in cats
    }

    eligible_procs: List[Dict[str, Any]] = []
    ineligible_reasons: Dict[str, str] = {}
    eligible_verified_model: Optional[str] = None
    eligible_verified_model_source_id: Optional[str] = None
    verified_tool_order: List[str] = []
    verified_tool_order_source_id: Optional[str] = None
    verified_strategy_examples: List[Dict[str, Any]] = []

    for proc in retrieved_procs:
        pid = str(proc["id"])
        pcat = str(proc.get("task_category") or "")
        if int(proc.get("revoked") or 0) == 1 or str(proc.get("outcome_status") or "") != "verified_success":
            ineligible_reasons[pid] = "revoked_or_non_verified_status"
            continue
        if pid not in active_active_ids_by_cat.get(pcat, set()):
            ineligible_reasons[pid] = "prohibited_strategy"
            continue

        strat = jload(proc.get("strategy_signature_json"), {})
        if not isinstance(strat, dict):
            strat = {}
        tools = [str(t) for t in (strat.get("selected_tools") or []) if str(t).strip()]
        verifs = [str(v) for v in (strat.get("verifier_ids") or []) if str(v).strip()]
        bad_tools = [t for t in tools if tool_catalogue.GLOBAL_TOOL_CATALOGUE.get_tool(t) is None]
        if bad_tools:
            ineligible_reasons[pid] = f"unregistered_tool:{','.join(bad_tools)}"
            continue
        bad_verifs = [v for v in verifs if v not in REGISTERED_CONTROLLER_VERIFIERS]
        if bad_verifs:
            ineligible_reasons[pid] = f"unregistered_verifier:{','.join(bad_verifs)}"
            continue

        actor_kind = str(proc.get("producing_actor_kind") or "legacy_unverified")
        mid = str(proc.get("model_id") or "").strip() or None
        if mid and actor_kind not in ("legacy_unverified", "unspecified", "deterministic_tool", "deterministic_fallback"):
            if available_models is not None and mid not in available_models:
                # Procedure remains eligible for tool/strategy structure, while its model is noted unavailable
                pass
            elif eligible_verified_model is None:
                eligible_verified_model = mid
                eligible_verified_model_source_id = pid

        if tools and not verified_tool_order:
            verified_tool_order = tools
            verified_tool_order_source_id = pid
        if tools and verifs and len(verified_strategy_examples) < 3:
            verified_strategy_examples.append({
                "source_procedure_id": pid,
                "task_category": pcat,
                "selected_tools": tools,
                "verifier_ids": verifs,
            })

        eligible_procs.append(proc)

    failed_models: List[str] = []
    failed_model_source_ids: Dict[str, str] = {}
    has_truncation_failures = False
    truncation_source_ids: List[str] = []
    avoidance_checks: List[str] = []
    avoidance_source_ids: List[str] = []

    for frow in retrieved_fails:
        fid = str(frow["id"])
        f_mid = str(frow.get("model_id") or "").strip()
        f_kind = str(frow.get("producing_actor_kind") or "")
        if f_mid and f_kind not in ("legacy_unverified", "deterministic_tool"):
            if f_mid not in failed_models:
                failed_models.append(f_mid)
                failed_model_source_ids[f_mid] = fid
        fpat = str(frow.get("failure_pattern") or "")
        if "truncat" in fpat.lower():
            has_truncation_failures = True
            if fid not in truncation_source_ids:
                truncation_source_ids.append(fid)
        if ":" in fpat:
            _, raw_checks = fpat.split(":", 1)
            for chk in raw_checks.split(","):
                c_clean = chk.strip()
                if c_clean and c_clean not in avoidance_checks:
                    avoidance_checks.append(c_clean)
                    if fid not in avoidance_source_ids:
                        avoidance_source_ids.append(fid)

    return {
        "enabled": True,
        "categories_queried": cats,
        "retrieved_procedure_ids": [str(r["id"]) for r in retrieved_procs],
        "retrieved_failure_ids": [str(r["id"]) for r in retrieved_fails],
        "eligible_procedures": eligible_procs,
        "eligible_procedure_ids": [str(r["id"]) for r in eligible_procs],
        "eligible_failures": retrieved_fails,
        "eligible_failure_ids": [str(r["id"]) for r in retrieved_fails],
        "ineligible_reasons": ineligible_reasons,
        "eligible_verified_model": eligible_verified_model,
        "eligible_verified_model_source_id": eligible_verified_model_source_id,
        "verified_tool_order": verified_tool_order,
        "verified_tool_order_source_id": verified_tool_order_source_id,
        "verified_strategy_examples": verified_strategy_examples,
        "failed_models": failed_models,
        "failed_model_source_ids": failed_model_source_ids,
        "has_truncation_failures": has_truncation_failures,
        "truncation_source_ids": truncation_source_ids,
        "avoidance_checks": avoidance_checks[:6],
        "avoidance_source_ids": avoidance_source_ids,
        "applied_events": [],
    }


def reinstate_procedure_outcome(
    procedure_id: str,
    reason: str,
    *,
    actor: str = "operator",
) -> bool:
    """Explicitly reinstate a previously revoked verified procedure outcome and clear any strategy prohibition."""
    with db_transaction() as conn:
        row = conn.execute(
            "SELECT id, failure_pattern, attribution_json, revoked FROM procedure_outcome_registry WHERE id = ? LIMIT 1",
            (procedure_id,),
        ).fetchone()
        if not row or not int(row["revoked"] or 0):
            return False
        restored_status = "failed" if str(row["failure_pattern"] or "").strip() else "verified_success"
        attr = jload(row["attribution_json"], {})
        if not isinstance(attr, dict):
            attr = {}
        history = list(attr.get("governance_events") or [])
        history.append({
            "event": "reinstated",
            "actor": str(actor or "operator"),
            "reason": str(reason or "reinstated"),
            "at": now_iso(),
        })
        attr["governance_events"] = history
        cur = conn.execute(
            """UPDATE procedure_outcome_registry
                  SET revoked = 0,
                      prohibited_strategy = 0,
                      outcome_status = ?,
                      revoked_reason = '',
                      attribution_json = ?,
                      updated_at = ?
                WHERE id = ?""",
            (restored_status, jdump(attr), now_iso(), procedure_id),
        )
        return cur.rowcount > 0


def resolve_initial_procedural_categories(
    domain: str,
    component_domains: Optional[List[str]],
    *,
    enable_adaptive_planning: bool,
) -> List[str]:
    """Resolve candidate procedural learning categories prior to or following contract decomposition."""
    cats = [
        c
        for c in dict.fromkeys([domain, *(component_domains or [])])
        if c and c != "awaiting_clarification"
    ]
    if domain == "awaiting_clarification" and enable_adaptive_planning:
        return [
            "composite_deliberation",
            "supplier_option_evaluation",
            "financial_reconciliation",
            "structured_data_analysis",
            "repository_bugfix",
            "evidence_grounded_research",
        ]
    return cats


def prepare_procedural_execution_guidance(
    *,
    domain: str,
    component_domains: Optional[List[str]],
    enable_procedure_learning: bool,
    use_live_worker: bool,
    preferred_model: str,
    select_model_fn: Any,
    prior_applied_events: Optional[List[Dict[str, Any]]] = None,
    allow_model_escalation: bool = True,
) -> tuple[Dict[str, Any], str, List[str], List[str]]:
    """Evaluate 4-stage procedural guidance for active domains and apply verified `model_pre_escalation` (`DELIB-020`, `DELIB-026`)."""
    active_categories = [c for c in dict.fromkeys([domain, *(component_domains or [])]) if c]
    proc_guidance = evaluate_procedural_experience_for_execution(
        candidate_categories=active_categories,
        enable_procedure_learning=enable_procedure_learning,
    )
    if prior_applied_events:
        proc_guidance["applied_events"] = list(prior_applied_events) + list(proc_guidance.get("applied_events") or [])
    reused_procedure_ids = list(proc_guidance.get("eligible_procedure_ids") or [])
    decision_summaries: List[str] = []
    if reused_procedure_ids:
        decision_summaries.append(
            f"[procedure_reuse | domain={domain}] Reused verified procedure(s): {', '.join(reused_procedure_ids[:3])}"
        )

    effective_preferred_model = preferred_model
    if allow_model_escalation and enable_procedure_learning and use_live_worker and preferred_model and "1.5b" in preferred_model:
        failed_mids = list(proc_guidance.get("failed_models") or [])
        verif_mid = proc_guidance.get("eligible_verified_model")
        if preferred_model in failed_mids or (verif_mid and "3b" in str(verif_mid)):
            role_sel = select_model_fn(
                "complex_reasoning",
                verified_procedure_model=str(verif_mid or "qwen2.5:3b"),
            )
            chosen_up = str(role_sel.get("selected_model") or "")
            if chosen_up and chosen_up != preferred_model:
                src_ids: List[str] = []
                if preferred_model in (proc_guidance.get("failed_model_source_ids") or {}):
                    src_ids.append(str(proc_guidance["failed_model_source_ids"][preferred_model]))
                if proc_guidance.get("eligible_verified_model_source_id"):
                    src_ids.append(str(proc_guidance["eligible_verified_model_source_id"]))
                proc_guidance.setdefault("applied_events", []).append({
                    "hook": "model_pre_escalation",
                    "source_ids": list(dict.fromkeys(src_ids)),
                    "before_model": preferred_model,
                    "after_model": chosen_up,
                    "rationale": role_sel.get("rationale", ""),
                })
                effective_preferred_model = chosen_up

    return proc_guidance, effective_preferred_model, reused_procedure_ids, decision_summaries


def select_runnable_contracts_with_procedural_ordering(
    current_tcs_snapshot: List[Dict[str, Any]],
    *,
    domain_inputs: Dict[str, Any],
    proc_guidance: Dict[str, Any],
    enable_procedure_learning: bool,
    list_eligible_fn: Any,
) -> tuple[List[Dict[str, Any]], Dict[str, Dict[str, Any]]]:
    """Select eligible runnable contracts while recording `parallel_contract_ordering` applications."""
    verified_tool_ord = list(proc_guidance.get("verified_tool_order") or []) if enable_procedure_learning else None
    eligible_tcs, contracts = list_eligible_fn(
        current_tcs_snapshot,
        domain_inputs=domain_inputs,
        verified_tool_order=verified_tool_ord,
    )
    if verified_tool_ord and len(eligible_tcs) >= 2:
        baseline_tcs, _ = list_eligible_fn(
            current_tcs_snapshot,
            domain_inputs=domain_inputs,
            verified_tool_order=None,
        )
        if baseline_tcs and eligible_tcs[0]["task_key"] != baseline_tcs[0]["task_key"]:
            src_ord_id = proc_guidance.get("verified_tool_order_source_id")
            proc_guidance.setdefault("applied_events", []).append({
                "hook": "parallel_contract_ordering",
                "source_ids": [str(src_ord_id)] if src_ord_id else [],
                "before_task_key": baseline_tcs[0]["task_key"],
                "after_task_key": eligible_tcs[0]["task_key"],
            })
    return eligible_tcs, contracts


def build_procedure_learning_telemetry(
    proc_guidance: Dict[str, Any],
    *,
    enable_procedure_learning: bool,
    establishes_protected_acceptance: bool,
) -> Dict[str, Any]:
    """Package 4-stage `procedure_learning_telemetry` (`retrieved -> eligible -> applied -> outcome_verified`)."""
    applied_events = list(proc_guidance.get("applied_events") or [])
    applied_source_ids: List[str] = []
    for ev in applied_events:
        for sid in (ev.get("source_ids") or []):
            if sid and sid not in applied_source_ids:
                applied_source_ids.append(str(sid))
    return {
        "enabled": bool(enable_procedure_learning),
        "retrieved_procedure_ids": list(proc_guidance.get("retrieved_procedure_ids") or []),
        "retrieved_failure_ids": list(proc_guidance.get("retrieved_failure_ids") or []),
        "eligible_procedure_ids": list(proc_guidance.get("eligible_procedure_ids") or []),
        "eligible_failure_ids": list(proc_guidance.get("eligible_failure_ids") or []),
        "ineligible_reasons": dict(proc_guidance.get("ineligible_reasons") or {}),
        "applied_source_ids": applied_source_ids,
        "applied_events": applied_events,
        "outcome_verified": bool(establishes_protected_acceptance and len(applied_events) > 0),
    }
