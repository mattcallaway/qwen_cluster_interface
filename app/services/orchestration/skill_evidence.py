"""Evidence Prerequisite Qualification Engine for Qwen Collective Skills Registry (Increment S1.1).

Enforces strict epistemic qualification and supporting-evidence resolution across all skill prerequisites:
- Distinguishes the six defect-repair evidence lifecycle states (`failure_observed`, `failure_reproduced`,
  `suspected_cause`, `diagnosis_supported`, `repair_proposed`, `repair_independently_verified`).
- Never infers `diagnosis_supported` from `failure_reproduced` or uncorroborated `model_proposal` records.
- Resolves every `supporting_observation_ref` against actual existing, same-project, task-or-ancestor-scoped,
  positively provenanced observations, valid on-disk artifacts, or cryptographically verified contract receipts.
- Checks freshness of supporting observations and dependent diagnoses independently, and ranks candidates with
  non-masking priority so earlier stale/underqualified records never mask valid newer records.
"""
from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from app.services.orchestration.completion_policy import _evaluate_contract_receipt_obligation
from app.services.orchestration.evidence_context import parse_chronological_evidence_date

DEFECT_EVIDENCE_LIFECYCLE_STATES = (
    "failure_observed",
    "failure_reproduced",
    "suspected_cause",
    "diagnosis_supported",
    "repair_proposed",
    "repair_independently_verified",
)

INTERNAL_DOMAIN_INPUT_KINDS = frozenset({
    "raw_quotes", "workspace_config", "financial_ledger", "dataset_rows",
    "web_app_bundle", "research_queries", "effective_as_of_date",
})

INVALID_VERIFICATION_STATUSES = frozenset({
    "rejected", "superseded", "invalidated", "revoked", "withdrawn", "failed", "blocked", "stale",
})

POSITIVE_OBSERVATION_STATUSES = frozenset({
    "observed", "verified", "confirmed", "supported", "verified_for_scope",
})

UNTRUSTED_MODEL_ACTORS = frozenset({
    "authenticated_worker_model", "model_proposal", "untrusted_model", "injected_test_fixture",
})

STATE_RANK: Dict[str, int] = {
    "absent": 0, "queries_only": 1, "static_source_only": 1, "invalid_chronological_date": 1,
    "implicit_wall_clock_date": 1, "failure_observed": 2, "suspected_cause": 3, "repair_proposed": 3,
    "failure_reproduced": 4, "workspace_mapped": 4, "task_specified": 4, "requirements_active": 4,
    "rendered_view_observed": 4, "interaction_spec_present": 4, "quotes_observed": 4,
    "as_of_date_explicit": 4, "claims_extracted": 4, "sources_retrieved": 4,
    "diagnosis_supported": 5, "repair_independently_verified": 6,
}

CONFIDENCE_RANK: Dict[str, int] = {
    "confirmed": 3, "high": 2, "medium": 1, "proposed": 0, "low": 0, "none": 0,
}


@dataclass(frozen=True)
class EvidenceQualification:
    prerequisite: str
    satisfied: bool
    observed_state: str
    required_state: str
    origin: str
    source_ref: str
    confidence: str
    freshness: str
    detail: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class _EvalScope:
    active_project_id: Optional[str]
    eligible_task_keys: Optional[Set[str]]
    req_rev: int
    input_revs: Dict[str, int]
    input_digests: Dict[str, str]
    valid_artifacts: Dict[str, Dict[str, Any]]
    explicit: Dict[str, Dict[str, Any]]


def _qual(
    prerequisite: str,
    *,
    satisfied: bool,
    observed_state: str,
    required_state: str,
    origin: str = "none",
    source_ref: str = "",
    confidence: str = "none",
    freshness: str = "missing",
    detail: str = "",
) -> EvidenceQualification:
    return EvidenceQualification(
        prerequisite=prerequisite, satisfied=satisfied, observed_state=observed_state,
        required_state=required_state, origin=origin, source_ref=source_ref,
        confidence=confidence, freshness=freshness, detail=detail,
    )


def compute_eligible_task_keys(
    target_contract: Optional[Dict[str, Any]],
    all_contracts: Sequence[Dict[str, Any]],
) -> Optional[Set[str]]:
    """Return `{target_task_key} | transitive_upstream_depends_on_keys`, or `None` if unscoped."""
    if not isinstance(target_contract, dict):
        return None
    target_key = str(target_contract.get("task_key") or "").strip()
    if not target_key:
        return None
    by_key = {
        str(tc.get("task_key") or "").strip(): tc
        for tc in all_contracts
        if isinstance(tc, dict) and str(tc.get("task_key") or "").strip()
    }
    eligible: Set[str] = {target_key}
    raw_deps = target_contract.get("depends_on_task_keys")
    if raw_deps is None and target_key in by_key:
        raw_deps = by_key[target_key].get("depends_on_task_keys")

    if isinstance(raw_deps, list):
        queue = [str(d).strip() for d in raw_deps if str(d).strip()]
        while queue:
            cur = queue.pop(0)
            if cur in eligible:
                continue
            eligible.add(cur)
            for nxt in ((by_key.get(cur) or {}).get("depends_on_task_keys") or []):
                ns = str(nxt).strip()
                if ns and ns not in eligible:
                    queue.append(ns)
        return eligible

    for tc in all_contracts:
        if isinstance(tc, dict) and str(tc.get("status") or "") == "verified":
            if tk := str(tc.get("task_key") or "").strip():
                eligible.add(tk)
    return eligible


def _is_internal_domain_input_item(quals: Dict[str, Any]) -> bool:
    return bool(
        quals.get("domain_input_kind") in INTERNAL_DOMAIN_INPUT_KINDS
        or any(k in quals for k in ("raw_quotes", "workspace_path", "financial_ledger", "dataset_rows", "web_app_bundle"))
    )


def _has_contradiction_marker(rec: Dict[str, Any], quals: Dict[str, Any]) -> bool:
    return bool(
        rec.get("contradicted") is True
        or quals.get("contradicted") is True
        or quals.get("contradiction_of")
        or str(rec.get("epistemic_category") or "").lower() == "verification_failure"
    )


def _check_record_scope_and_freshness(
    rec: Dict[str, Any],
    scope: _EvalScope,
    *,
    relevant_input_kind: Optional[str] = None,
) -> Tuple[bool, str, str]:
    """Validate project identity, task/ancestor relationship, revocation/supersession, and revision freshness."""
    quals = rec.get("qualifiers") if isinstance(rec.get("qualifiers"), dict) else {}
    rec_pid = str(rec.get("project_id") or quals.get("project_id") or "").strip()
    if scope.active_project_id and rec_pid and rec_pid != scope.active_project_id:
        return False, "missing", f"cross_project_mismatch({rec_pid}!={scope.active_project_id})"

    rec_tkey = str(rec.get("task_key") or quals.get("task_key") or "").strip()
    if scope.eligible_task_keys is not None and rec_tkey and rec_tkey not in scope.eligible_task_keys:
        return False, "missing", f"cross_task_reference_not_in_ancestry({rec_tkey})"

    vstat = str(rec.get("verification_status") or rec.get("validation_state") or "").strip().lower()
    if bool(rec.get("superseded")) or bool(rec.get("superseded_by_id")) or bool(rec.get("revoked")) or vstat in INVALID_VERIFICATION_STATUSES:
        return False, "stale", f"record_status_ineligible({vstat or 'superseded'})"
    if str(rec.get("stale_reason") or "").strip():
        return False, "stale", f"record_marked_stale({rec.get('stale_reason')})"
    if _has_contradiction_marker(rec, quals):
        return False, "missing", "record_flagged_contradicted"

    is_epi_row = "epistemic_category" in rec and "bound_requirement_revision" not in rec and "requirement_revision" not in rec
    rec_req_rev = (
        rec.get("bound_requirement_revision") if rec.get("bound_requirement_revision") is not None
        else rec.get("requirement_revision") if rec.get("requirement_revision") is not None
        else quals.get("requirement_revision") if quals.get("requirement_revision") is not None
        else (rec.get("revision_number") if not is_epi_row or int(rec.get("revision_number") or 1) > 1 else None)
    )
    if rec_req_rev is not None:
        try:
            if int(rec_req_rev) != int(scope.req_rev):
                return False, "stale", f"stale_requirement_revision(record={int(rec_req_rev)},current={int(scope.req_rev)})"
        except (TypeError, ValueError):
            return False, "stale", "malformed_requirement_revision"

    if relevant_input_kind and relevant_input_kind in scope.input_revs:
        cur_in_rev = int(scope.input_revs[relevant_input_kind])
        rec_in_rev = rec.get("input_revision") if "input_revision" in rec else quals.get("input_revision")
        if rec_in_rev is not None:
            try:
                if int(rec_in_rev) != cur_in_rev:
                    return False, "stale", f"stale_input_revision:{relevant_input_kind}(record={int(rec_in_rev)},current={cur_in_rev})"
            except (TypeError, ValueError):
                return False, "stale", f"malformed_input_revision:{relevant_input_kind}"
        if relevant_input_kind in scope.input_digests:
            rec_digest = rec.get("input_digest") or quals.get("input_digest") or quals.get("canonical_sha256")
            if rec_digest and str(rec_digest) != str(scope.input_digests[relevant_input_kind]):
                return False, "stale", f"stale_input_digest:{relevant_input_kind}"

    return True, "current", ""


def _validate_contract_receipt(tc: Dict[str, Any], *, active_project_id: Optional[str]) -> Tuple[bool, str]:
    """Validate a contract's `verification_receipt` via authoritative checkpoint + HMAC verification."""
    eff_pid = str(tc.get("project_id") or active_project_id or "").strip()
    rec = tc.get("verification_receipt")
    if not isinstance(rec, dict) or not rec:
        return False, "missing_verification_receipt"
    probe_tc = {**tc, "project_id": eff_pid} if eff_pid else dict(tc)
    if (obligation_err := _evaluate_contract_receipt_obligation(probe_tc)) is not None:
        return False, obligation_err
    if not eff_pid:
        return False, "unpersisted_synthetic_contract_receipt"
    return True, ""


def _load_valid_project_artifacts(
    active_project_id: Optional[str],
    all_contracts: Sequence[Dict[str, Any]],
) -> Dict[str, Dict[str, Any]]:
    if not active_project_id:
        return {}
    from app.database import get_db_connection

    contract_by_artifact = {
        str(aid): tc
        for tc in all_contracts if isinstance(tc, dict)
        for aid in (tc.get("output_artifact_ids") or []) if aid
    }
    out: Dict[str, Dict[str, Any]] = {}
    conn = get_db_connection()
    try:
        rows = conn.execute(
            "SELECT id, project_id, filename, sha256, storage_path, validation_state FROM artifact_metadata WHERE project_id = ?",
            (active_project_id,),
        ).fetchall()
        for r in rows:
            if str(r["validation_state"] or "").lower() != "valid":
                continue
            aid, expected_sha, sp_raw = str(r["id"]), str(r["sha256"] or ""), r["storage_path"]
            if sp_raw:
                sp = Path(str(sp_raw))
                if not sp.is_file() or hashlib.sha256(sp.read_bytes()).hexdigest() != expected_sha:
                    continue
            owning_tc = contract_by_artifact.get(aid)
            out[aid] = {
                "artifact_id": aid,
                "project_id": str(r["project_id"] or active_project_id),
                "filename": str(r["filename"] or ""),
                "sha256": expected_sha,
                "task_key": str(owning_tc.get("task_key") or "") if owning_tc else "",
                "owning_contract": owning_tc,
            }
    finally:
        conn.close()
    return out


def _build_eval_scope(
    *,
    active_project_id: Optional[str],
    target_contract: Optional[Dict[str, Any]],
    all_contracts: Sequence[Dict[str, Any]],
    domain_inputs: Dict[str, Any],
    req_rev: int,
    explicit_evidence_records: Optional[Dict[str, Dict[str, Any]]],
) -> _EvalScope:
    eff_pid = str(
        active_project_id
        or (target_contract.get("project_id") if isinstance(target_contract, dict) else "")
        or next((tc.get("project_id") for tc in all_contracts if isinstance(tc, dict) and tc.get("project_id")), "")
        or ""
    ).strip() or None
    return _EvalScope(
        active_project_id=eff_pid,
        eligible_task_keys=compute_eligible_task_keys(target_contract, all_contracts),
        req_rev=int(req_rev),
        input_revs={str(k): int(v) for k, v in (domain_inputs.get("input_revisions") or {}).items() if v is not None},
        input_digests={str(k): str(v) for k, v in (domain_inputs.get("input_digests") or {}).items() if v},
        valid_artifacts=_load_valid_project_artifacts(eff_pid, all_contracts),
        explicit=dict(explicit_evidence_records or {}),
    )


def _normalize_ref_tokens(raw_ref: str) -> Tuple[str, str, str]:
    ref = str(raw_ref or "").strip()
    if not ref:
        return ("empty", "", "")
    for pfx in ("epistemic:", "artifact:"):
        if ref.startswith(pfx):
            return (pfx[:-1], ref.split(":", 1)[1].strip(), "")
    if ref.startswith("contract:"):
        rest = ref[len("contract:") :]
        if ":artifact:" in rest:
            tkey, aid = rest.split(":artifact:", 1)
            return ("contract_artifact", tkey.strip(), aid.strip())
        return ("contract", rest.strip(), "")
    return ("any", ref, "")


def resolve_supporting_observation(
    raw_ref: str,
    scope: _EvalScope,
    *,
    exclude_item_id: str = "",
    relevant_input_kind: Optional[str] = None,
    epistemic_items: Sequence[Dict[str, Any]] = (),
    all_contracts: Sequence[Dict[str, Any]] = (),
) -> Dict[str, Any]:
    """Resolve `raw_ref` to an actual existing, fresh, positively provenanced observation, artifact, or receipt."""
    kind_hint, primary_id, secondary_id = _normalize_ref_tokens(raw_ref)
    if kind_hint == "empty" or not primary_id:
        return {"resolved": False, "freshness": "missing", "reason": "empty_supporting_observation_ref"}

    if kind_hint in ("any", "epistemic"):
        for item in epistemic_items:
            if not isinstance(item, dict) or str(item.get("id") or "").strip() != primary_id:
                continue
            iid = primary_id
            if exclude_item_id and iid == exclude_item_id:
                return {"resolved": False, "freshness": "missing", "reason": "self_referential_observation_ref"}
            quals = item.get("qualifiers") if isinstance(item.get("qualifiers"), dict) else {}
            if _is_internal_domain_input_item(quals):
                return {"resolved": False, "freshness": "missing", "reason": "internal_domain_input_not_observation"}
            ok_s, fresh_l, err_s = _check_record_scope_and_freshness(item, scope, relevant_input_kind=relevant_input_kind)
            if not ok_s:
                return {"resolved": False, "freshness": fresh_l, "reason": f"supporting_observation_{err_s}"}
            ecat = str(item.get("epistemic_category") or "").strip().lower()
            vstat = str(item.get("verification_status") or "").strip().lower()
            actor = str(quals.get("producing_actor") or "").strip().lower()
            if ecat in ("model_proposal", "hypothesis", "suspected_cause", "verification_failure") or actor in UNTRUSTED_MODEL_ACTORS or vstat not in POSITIVE_OBSERVATION_STATUSES:
                return {"resolved": False, "freshness": "current", "reason": f"supporting_observation_lacks_independent_provenance(category={ecat},status={vstat})"}
            return {
                "resolved": True, "origin": "observation", "source_ref": f"epistemic:{iid}",
                "confidence": "confirmed" if vstat in ("verified", "confirmed") else "high", "freshness": "current",
            }

    if kind_hint in ("any", "contract", "contract_artifact"):
        for tc in all_contracts:
            if not isinstance(tc, dict):
                continue
            tkey = str(tc.get("task_key") or "").strip()
            art_ids = [str(a) for a in (tc.get("output_artifact_ids") or []) if a]
            matched = (
                (kind_hint == "contract" and tkey == primary_id)
                or (kind_hint == "contract_artifact" and tkey == primary_id and secondary_id in art_ids)
                or (kind_hint == "any" and (tkey == primary_id or primary_id in art_ids))
            )
            if not matched:
                continue
            if str(tc.get("status") or "") != "verified":
                return {"resolved": False, "freshness": "missing", "reason": f"referenced_contract_not_verified({tkey})"}
            ok_s, fresh_l, err_s = _check_record_scope_and_freshness(tc, scope, relevant_input_kind=relevant_input_kind)
            if not ok_s:
                return {"resolved": False, "freshness": fresh_l, "reason": f"supporting_contract_{err_s}"}
            receipt_ok, receipt_err = _validate_contract_receipt(tc, active_project_id=scope.active_project_id)
            if not receipt_ok:
                return {"resolved": False, "freshness": "missing", "reason": f"supporting_contract_receipt_unverified({receipt_err})"}
            target_art = secondary_id if secondary_id else (art_ids[-1] if art_ids else "")
            if target_art and scope.active_project_id and target_art not in scope.valid_artifacts:
                return {"resolved": False, "freshness": "missing", "reason": f"supporting_contract_artifact_missing_or_invalid({target_art})"}
            return {
                "resolved": True, "origin": "receipt",
                "source_ref": f"contract:{tkey}:artifact:{target_art}" if target_art else f"contract:{tkey}",
                "confidence": "confirmed", "freshness": "current",
            }

    if kind_hint in ("any", "artifact") and primary_id in scope.valid_artifacts:
        art = scope.valid_artifacts[primary_id]
        art_tkey = art.get("task_key") or ""
        if scope.eligible_task_keys is not None and art_tkey and art_tkey not in scope.eligible_task_keys:
            return {"resolved": False, "freshness": "missing", "reason": f"supporting_artifact_cross_task({art_tkey})"}
        if isinstance(owning_tc := art.get("owning_contract"), dict):
            ok_s, fresh_l, err_s = _check_record_scope_and_freshness(owning_tc, scope, relevant_input_kind=relevant_input_kind)
            if not ok_s:
                return {"resolved": False, "freshness": fresh_l, "reason": f"supporting_artifact_contract_{err_s}"}
        return {"resolved": True, "origin": "artifact", "source_ref": f"artifact:{primary_id}", "confidence": "confirmed", "freshness": "current"}

    for ek, erec in scope.explicit.items():
        if not isinstance(erec, dict):
            continue
        eref = str(erec.get("source_ref") or f"explicit:{ek}").strip()
        if primary_id in (ek, eref) and str(erec.get("state") or "") in ("failure_reproduced", "workspace_mapped"):
            ok_s, fresh_l, err_s = _check_record_scope_and_freshness(erec, scope, relevant_input_kind=erec.get("input_kind") or relevant_input_kind)
            if not ok_s:
                return {"resolved": False, "freshness": fresh_l, "reason": f"explicit_supporting_{err_s}"}
            return {"resolved": True, "origin": str(erec.get("origin") or "observation"), "source_ref": eref, "confidence": "high", "freshness": "current"}

    return {"resolved": False, "freshness": "missing", "reason": f"dangling_supporting_observation_ref({raw_ref})"}


def _add_candidate(
    bucket: Dict[str, List[Dict[str, Any]]],
    key: str,
    state: str,
    *,
    origin: str = "observation",
    source_ref: str = "",
    confidence: str = "high",
    freshness: str = "current",
    stale_reason: str = "",
) -> None:
    bucket.setdefault(key, []).append({
        "state": state, "origin": origin, "source_ref": source_ref,
        "confidence": confidence, "freshness": freshness, "stale_reason": stale_reason,
    })


def _select_best_candidate(candidates: Sequence[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not candidates:
        return None
    return max(
        enumerate(candidates),
        key=lambda pair: (
            1 if pair[1].get("freshness") == "current" else 0,
            STATE_RANK.get(str(pair[1].get("state") or "absent"), 0),
            CONFIDENCE_RANK.get(str(pair[1].get("confidence") or "none"), 0),
            pair[0],
        ),
    )[1]


def inspect_project_defect_lifecycle(
    *,
    all_contracts: Sequence[Dict[str, Any]],
    domain_inputs: Dict[str, Any],
    epistemic_items: Sequence[Dict[str, Any]],
    repair_events: Sequence[Dict[str, Any]],
    current_requirement_revision: int,
    active_project_id: Optional[str] = None,
    target_contract: Optional[Dict[str, Any]] = None,
    explicit_evidence_records: Optional[Dict[str, Dict[str, Any]]] = None,
    _scope: Optional[_EvalScope] = None,
) -> Dict[str, Dict[str, Any]]:
    """Classify repository defect/repair evidence states with strict reference, receipt, and freshness checks."""
    del repair_events  # retained in signature for public caller compatibility
    scope = _scope or _build_eval_scope(
        active_project_id=active_project_id, target_contract=target_contract, all_contracts=all_contracts,
        domain_inputs=domain_inputs, req_rev=current_requirement_revision,
        explicit_evidence_records=explicit_evidence_records,
    )
    candidates: Dict[str, List[Dict[str, Any]]] = {}
    contradicted_diagnosis_seen = False

    for key, rec in scope.explicit.items():
        if not isinstance(rec, dict):
            continue
        ok_s, fresh_l, err_s = _check_record_scope_and_freshness(rec, scope, relevant_input_kind=rec.get("input_kind") or "workspace_config")
        req_state = str(rec.get("state") or "absent")
        if key == "diagnosis" and req_state == "diagnosis_supported" and (obs_ref := str(rec.get("supporting_observation_ref") or "").strip()):
            res_obs = resolve_supporting_observation(obs_ref, scope, relevant_input_kind="workspace_config", epistemic_items=epistemic_items, all_contracts=all_contracts)
            if not res_obs["resolved"]:
                req_state, err_s = "suspected_cause", str(res_obs["reason"])
        _add_candidate(
            candidates, key, req_state, origin=str(rec.get("origin") or "observation"),
            source_ref=str(rec.get("source_ref") or f"explicit:{key}"), confidence=str(rec.get("confidence") or "high"),
            freshness=fresh_l if ok_s else ("stale" if fresh_l == "stale" else "current"), stale_reason=err_s,
        )

    for tc in all_contracts:
        if not isinstance(tc, dict) or str(tc.get("status") or "") != "verified":
            continue
        vid, tkey = str(tc.get("verifier_id") or ""), str(tc.get("task_key") or "")
        ok_s, fresh_l, err_s = _check_record_scope_and_freshness(tc, scope, relevant_input_kind="workspace_config")
        receipt_ok, _ = _validate_contract_receipt(tc, active_project_id=scope.active_project_id)
        if not receipt_ok:
            continue
        out_sum = tc.get("output_summary") if isinstance(tc.get("output_summary"), dict) else {}
        art_ids = [str(a) for a in (tc.get("output_artifact_ids") or []) if a]
        ref_id = f"contract:{tkey}:artifact:{art_ids[-1]}" if art_ids else f"contract:{tkey}"
        eff_fresh = "current" if ok_s else fresh_l

        if vid == "verifier:repo_inspection_and_reproduction_v1":
            if int(out_sum.get("file_count") or 0) >= 1:
                _add_candidate(candidates, "repository_map", "workspace_mapped", origin="receipt", source_ref=ref_id, confidence="confirmed", freshness=eff_fresh, stale_reason=err_s)
            if int(out_sum.get("initial_tests_run") or 0) > 0 and int(out_sum.get("initial_failures") or 0) > 0:
                for pkey in ("failure", "failing_test"):
                    _add_candidate(candidates, pkey, "failure_reproduced", origin="receipt", source_ref=ref_id, confidence="confirmed", freshness=eff_fresh, stale_reason=err_s)
        elif vid == "verifier:protected_repo_bugfix_v1" and ok_s:
            _add_candidate(candidates, "verified_repair", "repair_independently_verified", origin="receipt", source_ref=ref_id, confidence="confirmed")

    for item in epistemic_items:
        if not isinstance(item, dict):
            continue
        quals = item.get("qualifiers") if isinstance(item.get("qualifiers"), dict) else {}
        if _is_internal_domain_input_item(quals):
            continue
        iid = str(item.get("id") or "epistemic_item").strip()
        ecat = str(item.get("epistemic_category") or "").strip().lower()
        vstat = str(item.get("verification_status") or "").strip().lower()
        actor = str(quals.get("producing_actor") or "").strip().lower()
        explicit_state = str(quals.get("evidence_state") or "").strip()
        ok_s, fresh_l, err_s = _check_record_scope_and_freshness(item, scope, relevant_input_kind="workspace_config")
        eref = f"epistemic:{iid}"

        if ecat in ("source_observation", "tool_observation") and actor == "deterministic_tool" and vstat in POSITIVE_OBSERVATION_STATUSES:
            if isinstance(quals.get("file_hashes"), dict) and quals["file_hashes"]:
                _add_candidate(candidates, "repository_map", "workspace_mapped", source_ref=eref, freshness="current" if ok_s else fresh_l, stale_reason=err_s)
            stmt_low = str(item.get("statement") or "").lower()
            fcnt = quals.get("failures")
            if (isinstance(fcnt, int) and fcnt > 0) or ("reproduced" in stmt_low and "failures=" in stmt_low and "failures=0" not in stmt_low):
                for pkey in ("failure", "failing_test"):
                    _add_candidate(candidates, pkey, "failure_reproduced", source_ref=eref, freshness="current" if ok_s else fresh_l, stale_reason=err_s)

        if explicit_state in ("diagnosis_supported", "suspected_cause") or ecat in ("diagnosis", "root_cause_diagnosis", "hypothesis", "suspected_cause"):
            if ok_s and _has_contradiction_marker(item, quals):
                contradicted_diagnosis_seen = True
                continue
            if not ok_s:
                if fresh_l == "stale":
                    _add_candidate(candidates, "diagnosis", "suspected_cause", source_ref=eref, confidence="none", freshness="stale", stale_reason=err_s)
                continue
            if explicit_state == "suspected_cause" or ecat in ("hypothesis", "suspected_cause") or ecat == "model_proposal" or actor in UNTRUSTED_MODEL_ACTORS or vstat not in POSITIVE_OBSERVATION_STATUSES:
                _add_candidate(candidates, "diagnosis", "suspected_cause", origin="proposal", source_ref=eref, confidence="low", stale_reason=f"uncorroborated_or_unverified({ecat}:{vstat})")
                continue
            cited_sym = str(quals.get("cited_symbol") or quals.get("symbol") or "").strip()
            fallback_refs = [*(item.get("depends_on_item_ids") or []), *(item.get("artifact_refs") or []), *(item.get("source_refs") or [])]
            obs_ref = str(quals.get("supporting_observation_ref") or quals.get("observation_ref") or next((str(x).strip() for x in fallback_refs if str(x).strip()), "")).strip()
            if not cited_sym or not obs_ref:
                _add_candidate(candidates, "diagnosis", "suspected_cause", origin="proposal", source_ref=eref, confidence="low", stale_reason="missing_cited_symbol_or_observation_ref")
                continue
            res_obs = resolve_supporting_observation(obs_ref, scope, exclude_item_id=iid, relevant_input_kind="workspace_config", epistemic_items=epistemic_items, all_contracts=all_contracts)
            if not res_obs["resolved"]:
                _add_candidate(
                    candidates, "diagnosis", "suspected_cause", origin="proposal", source_ref=eref, confidence="low",
                    freshness="stale" if res_obs["freshness"] == "stale" else "current", stale_reason=str(res_obs["reason"]),
                )
                continue
            if bool(quals.get("contradicts_active_diagnosis")):
                contradicted_diagnosis_seen = True
                continue
            _add_candidate(
                candidates, "diagnosis", "diagnosis_supported",
                origin="receipt" if res_obs["origin"] == "receipt" and vstat in ("verified", "confirmed") else "observation",
                source_ref=f"{eref}->({res_obs['source_ref']})",
                confidence="confirmed" if vstat in ("verified", "confirmed") else "high",
            )
        elif explicit_state == "failure_observed" and ok_s:
            _add_candidate(candidates, "failure", "failure_observed", source_ref=eref, confidence="medium")
        elif ecat == "model_proposal" and quals.get("code_sha256") and ok_s:
            _add_candidate(candidates, "repair_proposal", "repair_proposed", origin="proposal", source_ref=eref, confidence="proposed")

    if contradicted_diagnosis_seen:
        candidates["diagnosis"] = [{
            "state": "suspected_cause", "origin": "observation", "source_ref": "contradictory_diagnoses",
            "confidence": "none", "freshness": "current", "stale_reason": "unresolved_contradictory_active_diagnoses",
        }]

    return {k: w for k, clist in candidates.items() if (w := _select_best_candidate(clist)) is not None}


def _qualify_rendered_view(
    min_state: str,
    domain_inputs: Dict[str, Any],
    epistemic_items: Sequence[Dict[str, Any]],
    scope: _EvalScope,
) -> EvidenceQualification:
    raw_wb = domain_inputs.get("web_app_bundle") or domain_inputs.get("web_bundle")
    web_bundle = raw_wb if isinstance(raw_wb, dict) else {}
    stale_hit: Optional[Tuple[str, str]] = None
    for item in epistemic_items:
        if not isinstance(item, dict):
            continue
        quals = item.get("qualifiers") if isinstance(item.get("qualifiers"), dict) else {}
        if _is_internal_domain_input_item(quals) or (not quals.get("viewport") and quals.get("evidence_state") != "rendered_view_observed"):
            continue
        ok_s, fresh_l, err_s = _check_record_scope_and_freshness(item, scope, relevant_input_kind="web_app_bundle")
        if not ok_s:
            if fresh_l == "stale" and stale_hit is None:
                stale_hit = (f"epistemic:{item.get('id')}", err_s)
            continue
        ecat, vstat, actor = str(item.get("epistemic_category") or "").lower(), str(item.get("verification_status") or "").lower(), str(quals.get("producing_actor") or "").lower()
        if ecat not in ("model_proposal", "hypothesis") and actor not in UNTRUSTED_MODEL_ACTORS and vstat in POSITIVE_OBSERVATION_STATUSES:
            return _qual("rendered_view", satisfied=True, observed_state="rendered_view_observed", required_state=min_state, origin="observation", source_ref=f"epistemic:{item.get('id')}", confidence="confirmed", freshness="current", detail=f"Verified rendered viewport observation ({quals.get('viewport') or 'observed'}).")

    if not scope.active_project_id:
        rv = domain_inputs.get("rendered_view") or web_bundle.get("rendered_view") or scope.explicit.get("rendered_view")
        if isinstance(rv, dict) and rv.get("viewport") and str(rv.get("origin") or "") not in UNTRUSTED_MODEL_ACTORS:
            return _qual("rendered_view", satisfied=True, observed_state="rendered_view_observed", required_state=min_state, origin="observation", source_ref=str(rv.get("source_ref") or "domain_input:rendered_view"), confidence="confirmed", freshness="current", detail=f"Rendered viewport observation present ({rv.get('viewport')}).")
    else:
        rv_cfg = web_bundle.get("rendered_view") if isinstance(web_bundle.get("rendered_view"), dict) else {}
        art_ref = str(rv_cfg.get("artifact_id") or "").strip()
        if art_ref and art_ref in scope.valid_artifacts:
            return _qual("rendered_view", satisfied=True, observed_state="rendered_view_observed", required_state=min_state, origin="artifact", source_ref=f"artifact:{art_ref}", confidence="confirmed", freshness="current", detail=f"Validated rendered viewport artifact '{art_ref}'.")
        if stale_hit is not None:
            return _qual("rendered_view", satisfied=False, observed_state="rendered_view_observed", required_state=min_state, origin="observation", source_ref=stale_hit[0], freshness="stale", detail=f"Stale rendered_view rejected: {stale_hit[1]}")

    has_html = bool(web_bundle.get("html_content"))
    return _qual(
        "rendered_view", satisfied=False, observed_state="static_source_only" if has_html else "absent",
        required_state=min_state, origin="domain_input" if has_html else "none",
        source_ref="domain_input:web_bundle.html_content" if has_html else "",
        confidence="low" if has_html else "none", detail="Static HTML source alone does not satisfy `rendered_view_observed`.",
    )


def _qualify_quotes(min_state: str, domain_inputs: Dict[str, Any], scope: _EvalScope) -> EvidenceQualification:
    from app.services.orchestration import tool_catalogue

    quotes = domain_inputs.get("quotes") or []
    if not isinstance(quotes, list) or not quotes:
        return _qual("quotes", satisfied=False, observed_state="absent", required_state=min_state, detail="No active supplier quote records attached.")
    raw_dt = domain_inputs.get("as_of_date") if "as_of_date" in domain_inputs else (domain_inputs.get("effective_as_of_date") if domain_inputs.get("as_of_date_explicit") else None)
    norm_dt: Optional[str] = None
    if raw_dt is not None and str(raw_dt).strip():
        try:
            norm_dt = parse_chronological_evidence_date(raw_dt, field_name="as_of_date")
        except ValueError:
            norm_dt = None
    q_res = tool_catalogue.resolve_quote_revisions(quotes, as_of_date=norm_dt)
    q_rev = scope.input_revs.get("raw_quotes", 1)
    if contradictions := (q_res.get("contradictions") or []):
        return _qual("quotes", satisfied=False, observed_state="contradictory_or_expired_quotes", required_state=min_state, origin="domain_input", source_ref=f"domain_input:raw_quotes:rev{q_rev}", detail=f"Quote contradictions or expirations detected: {contradictions[0].get('reason')}")
    if not (resolved_map := (q_res.get("resolved_quotes") or {})):
        return _qual("quotes", satisfied=False, observed_state="no_eligible_quotes", required_state=min_state, origin="domain_input", source_ref=f"domain_input:raw_quotes:rev{q_rev}", detail="Zero eligible active quotes remain after withdrawal/future-date filtering.")
    return _qual("quotes", satisfied=True, observed_state="quotes_observed", required_state=min_state, origin="domain_input", source_ref=f"domain_input:raw_quotes:rev{q_rev}", confidence="confirmed", freshness="current", detail=f"{len(resolved_map)} eligible supplier quote(s) verified at raw_quotes rev {q_rev}.")


def _qualify_as_of_date(min_state: str, domain_inputs: Dict[str, Any], scope: _EvalScope) -> EvidenceQualification:
    if "as_of_date" in domain_inputs:
        raw_date = domain_inputs.get("as_of_date")
    elif domain_inputs.get("as_of_date_explicit") is True or (not scope.active_project_id and "effective_as_of_date" in scope.input_revs and domain_inputs.get("as_of_date_explicit") is not False):
        raw_date = domain_inputs.get("effective_as_of_date")
    else:
        raw_date = None
    if raw_date is not None and str(raw_date).strip():
        try:
            norm_dt = parse_chronological_evidence_date(raw_date, field_name="as_of_date")
            dt_rev = scope.input_revs.get("effective_as_of_date", 1)
            return _qual("as_of_date", satisfied=True, observed_state="as_of_date_explicit", required_state=min_state, origin="domain_input", source_ref=f"domain_input:effective_as_of_date:rev{dt_rev}({norm_dt})", confidence="confirmed", freshness="current", detail=f"Explicit chronological as_of_date validated as '{norm_dt}'.")
        except ValueError as exc:
            return _qual("as_of_date", satisfied=False, observed_state="invalid_chronological_date", required_state=min_state, origin="domain_input", source_ref="domain_input:effective_as_of_date", detail=f"Invalid chronological as_of_date rejected: {exc}")
    return _qual("as_of_date", satisfied=False, observed_state="implicit_wall_clock_date" if domain_inputs.get("effective_as_of_date") else "absent", required_state=min_state, detail="Explicit effective as_of_date is missing (default/implicit wall-clock date is rejected).")


def _qualify_sources_or_claims(
    key: str,
    min_state: str,
    domain_inputs: Dict[str, Any],
    epistemic_items: Sequence[Dict[str, Any]],
    all_contracts: Sequence[Dict[str, Any]],
    scope: _EvalScope,
) -> EvidenceQualification:
    cutoff_raw = domain_inputs.get("as_of_date") or (domain_inputs.get("effective_as_of_date") if domain_inputs.get("as_of_date_explicit") else "")
    cutoff_dt = ""
    if cutoff_raw and str(cutoff_raw).strip():
        try:
            cutoff_dt = parse_chronological_evidence_date(cutoff_raw, field_name="as_of_date")
        except ValueError:
            cutoff_dt = ""

    valid_sources: List[str] = []
    valid_claims: List[str] = []
    for item in epistemic_items:
        if not isinstance(item, dict):
            continue
        quals = item.get("qualifiers") if isinstance(item.get("qualifiers"), dict) else {}
        if _is_internal_domain_input_item(quals) or not _check_record_scope_and_freshness(item, scope)[0]:
            continue
        if raw_idate := str(quals.get("effective_date") or quals.get("published_date") or quals.get("as_of_date") or "").strip():
            try:
                norm_idate = parse_chronological_evidence_date(raw_idate, field_name="effective_date")
                if cutoff_dt and norm_idate > cutoff_dt:
                    continue
            except ValueError:
                continue
        ecat, vstat, actor, iid = str(item.get("epistemic_category") or "").strip().lower(), str(item.get("verification_status") or "").strip().lower(), str(quals.get("producing_actor") or "").strip().lower(), str(item.get("id") or "item")
        if ecat in ("source_observation", "external_source", "retrieved_source", "verified_artifact", "verified_fact") and vstat in POSITIVE_OBSERVATION_STATUSES and actor not in UNTRUSTED_MODEL_ACTORS:
            valid_sources.append(iid)
        elif ecat in ("supported_claim", "derived_result", "claim", "extracted_claim"):
            if src_ref := str(quals.get("supporting_observation_ref") or "").strip():
                if not resolve_supporting_observation(src_ref, scope, exclude_item_id=iid, epistemic_items=epistemic_items, all_contracts=all_contracts)["resolved"]:
                    continue
            valid_claims.append(iid)

    if key == "sources":
        if valid_sources:
            return _qual("sources", satisfied=True, observed_state="sources_retrieved", required_state=min_state, origin="observation", source_ref=f"epistemic_sources:{len(valid_sources)}", confidence="confirmed", freshness="current", detail=f"{len(valid_sources)} active non-withdrawn source record(s) verified.")
        return _qual("sources", satisfied=False, observed_state="absent", required_state=min_state, detail="No eligible non-withdrawn source observations available.")
    if valid_claims:
        return _qual("claims", satisfied=True, observed_state="claims_extracted", required_state=min_state, origin="observation", source_ref=f"epistemic_claims:{len(valid_claims)}", confidence="high", freshness="current", detail=f"{len(valid_claims)} distinct claim record(s) available for review.")
    has_queries = bool(domain_inputs.get("research_queries"))
    return _qual(
        "claims", satisfied=False, observed_state="queries_only" if has_queries else "absent",
        required_state=min_state, origin="domain_input" if has_queries else "none",
        source_ref="domain_input:research_queries" if has_queries else "",
        detail="Raw search queries or source observations alone do not establish extracted claims (`claims_extracted`)." if (has_queries or valid_sources) else "No extracted claims available for contradiction review.",
    )


def qualify_skill_prerequisites(
    skill_entry: Dict[str, Any],
    *,
    ledger: Any,
    all_contracts: Sequence[Dict[str, Any]],
    domain_inputs: Dict[str, Any],
    epistemic_items: Sequence[Dict[str, Any]] = (),
    repair_events: Sequence[Dict[str, Any]] = (),
    active_project_id: Optional[str] = None,
    target_contract: Optional[Dict[str, Any]] = None,
    explicit_evidence_records: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Dict[str, EvidenceQualification]:
    """Qualify every prerequisite declared by `skill_entry` with provenance, freshness, and contradiction checks."""
    req_rev = int(getattr(ledger, "revision_number", 1) or 1)
    active_items = [it for it in (getattr(ledger, "items", None) or []) if getattr(it, "status", "active") == "active"]
    conflict_info = ledger.detect_conflicts_and_ambiguities() if hasattr(ledger, "detect_conflicts_and_ambiguities") else {"has_conflicts": False, "conflicts": []}
    scope = _build_eval_scope(
        active_project_id=active_project_id, target_contract=target_contract, all_contracts=all_contracts,
        domain_inputs=domain_inputs, req_rev=req_rev, explicit_evidence_records=explicit_evidence_records,
    )
    defect_states = inspect_project_defect_lifecycle(
        all_contracts=all_contracts, domain_inputs=domain_inputs, epistemic_items=epistemic_items,
        repair_events=repair_events, current_requirement_revision=req_rev, _scope=scope,
    )
    prereq_specs = skill_entry.get("evidence_prerequisites") or {}
    results: Dict[str, EvidenceQualification] = {}

    for key in list(skill_entry.get("requires") or []):
        spec = prereq_specs.get(key) if isinstance(prereq_specs.get(key), dict) else {}
        min_state = str(spec.get("minimum_state") or key)
        accepted = set(spec.get("accepted_states") or [min_state])

        if key in defect_states:
            ds = defect_states[key]
            obs_state, fresh = str(ds.get("state") or "absent"), str(ds.get("freshness") or "current")
            if fresh == "stale":
                results[key] = _qual(key, satisfied=False, observed_state=obs_state, required_state=min_state, origin=str(ds.get("origin") or "observation"), source_ref=str(ds.get("source_ref") or ""), freshness="stale", detail=f"Rejected stale evidence for '{key}': {ds.get('stale_reason')}")
            else:
                ok = obs_state in accepted
                suffix = f" ({ds.get('stale_reason')})" if (not ok and ds.get("stale_reason")) else ""
                results[key] = _qual(key, satisfied=ok, observed_state=obs_state, required_state=min_state, origin=str(ds.get("origin") or "observation"), source_ref=str(ds.get("source_ref") or ""), confidence=str(ds.get("confidence") or ("high" if ok else "low")), freshness="current", detail=f"Qualified '{key}' as '{obs_state}' via {ds.get('source_ref')}." if ok else f"Insufficient qualification for '{key}': observed '{obs_state}', requires '{min_state}'{suffix}.")
        elif key == "diagnosis":
            repro = defect_states.get("failing_test") or defect_states.get("failure")
            obs_st = str(repro["state"]) if repro else "absent"
            results[key] = _qual(key, satisfied=False, observed_state=obs_st, required_state=min_state, origin=str(repro["origin"]) if repro else "none", source_ref=str(repro["source_ref"]) if repro else "", detail="Reproduced test failure alone does not establish a supported diagnosis (`diagnosis_supported`)." if obs_st == "failure_reproduced" else "No corroborated root-cause diagnosis observation, artifact, or receipt found.")
        elif key in ("failure", "failing_test", "repository_map"):
            results[key] = _qual(key, satisfied=False, observed_state="absent", required_state=min_state, detail=f"Missing verified observation or receipt for '{key}'.")
        elif key in ("task", "requirements"):
            if conflict_info.get("has_conflicts"):
                results[key] = _qual(key, satisfied=False, observed_state="contradictory_requirements", required_state=min_state, origin="ledger", source_ref=f"requirement_ledger:rev{req_rev}", detail=f"Requirement ledger contains unresolved conflicts: {conflict_info.get('conflicts')}")
            elif active_items:
                results[key] = _qual(key, satisfied=True, observed_state=min_state, required_state=min_state, origin="ledger", source_ref=f"requirement_ledger:rev{req_rev}", confidence="confirmed", freshness="current", detail=f"Active requirement ledger contains {len(active_items)} item(s) at rev {req_rev}.")
            else:
                results[key] = _qual(key, satisfied=False, observed_state="absent", required_state=min_state, detail="Requirement ledger has no active items.")
        elif key == "rendered_view":
            results[key] = _qualify_rendered_view(min_state, domain_inputs, epistemic_items, scope)
        elif key == "interaction_spec":
            wb = (domain_inputs.get("web_app_bundle") or domain_inputs.get("web_bundle"))
            wb_d = wb if isinstance(wb, dict) else {}
            has_spec = bool((isinstance(wb_d.get("interaction_cases"), list) and wb_d["interaction_cases"]) or (isinstance(wb_d.get("required_elements"), list) and wb_d["required_elements"]))
            results[key] = _qual(key, satisfied=True, observed_state="interaction_spec_present", required_state=min_state, origin="domain_input", source_ref=f"domain_input:web_app_bundle:rev{scope.input_revs.get('web_app_bundle', 1)}", confidence="confirmed", freshness="current", detail="Structured UI interaction specification present in active web_app_bundle.") if has_spec else _qual(key, satisfied=False, observed_state="absent", required_state=min_state, detail="No structured UI interaction_cases or required_elements present.")
        elif key == "quotes":
            results[key] = _qualify_quotes(min_state, domain_inputs, scope)
        elif key == "as_of_date":
            results[key] = _qualify_as_of_date(min_state, domain_inputs, scope)
        elif key in ("sources", "claims"):
            results[key] = _qualify_sources_or_claims(key, min_state, domain_inputs, epistemic_items, all_contracts, scope)
        else:
            results[key] = _qual(key, satisfied=False, observed_state="absent", required_state=min_state, detail=f"Unrecognized evidence prerequisite '{key}' failed closed.")
    return results
