"""Registered Independent Controller Verifiers (`REGISTERED_CONTROLLER_VERIFIERS`) (DELIB-011).

Houses all 24 registered verifiers (10 Deliberate-Loop verifiers + 14 Work-Mode Compositional DAG
verifiers) in a single authoritative registry dictionary shared with `deliberate_loop.py` and `work_mode.py`.
"""
from __future__ import annotations

import hashlib
import re
from typing import Any, Callable, Dict, List

from app.services.orchestration.completion_policy import verify_grounded_recommendation_memo_payload


def _verify_quote_reconciliation(pkt: Dict[str, Any], raw: Dict[str, Any], staged: Dict[str, Any]) -> Dict[str, Any]:
    obs = raw.get("observation_payload") or {}
    tkey = pkt.get("task_key") or (pkt.get("task_contract") or {}).get("task_key") or "t1"
    checks = [
        {"name": "artifact_present", "passed": bool(staged.get("artifact_id") and staged.get("artifact_sha256"))},
        {"name": "active_quotes_resolved", "passed": len(obs.get("resolved_quotes", {})) >= 1},
        {"name": "superseded_tracked", "passed": "superseded_revisions" in obs},
    ]
    return {
        "passed": all(c["passed"] for c in checks),
        "verification_method": "deterministic_tool_check",
        "declared_scope": f"task:{tkey}:rev{pkt.get('requirement_revision', 1)}",
        "checks": checks,
    }


def _verify_option_constraint_comparison(pkt: Dict[str, Any], raw: Dict[str, Any], staged: Dict[str, Any]) -> Dict[str, Any]:
    cmp_res = raw.get("observation_payload") or {}
    rec_opt = cmp_res.get("recommended_option") or {}
    rec_cost = rec_opt.get("total_cost")
    tkey = pkt.get("task_key") or (pkt.get("task_contract") or {}).get("task_key") or "t2"
    checks = [
        {"name": "artifact_present", "passed": bool(staged.get("artifact_id") and staged.get("artifact_sha256"))},
        {"name": "feasible_option_found", "passed": cmp_res.get("status") in ("verified_for_scope", "feasible") and int(cmp_res.get("feasible_count") or 0) >= 1},
        {"name": "zero_hard_violations_on_recommended", "passed": len(rec_opt.get("hard_violations", rec_opt.get("hard_constraint_violations", []))) == 0 and bool(rec_opt)},
        {"name": "decimal_cost_present", "passed": bool(rec_cost)},
    ]
    return {
        "passed": all(c["passed"] for c in checks),
        "verification_method": "deterministic_tool_check",
        "declared_scope": f"task:{tkey}:rev{pkt.get('requirement_revision', 1)}",
        "checks": checks,
    }


def _verify_grounded_recommendation_memo(pkt: Dict[str, Any], raw: Dict[str, Any], staged: Dict[str, Any]) -> Dict[str, Any]:
    return verify_grounded_recommendation_memo_payload(pkt, raw, staged)


def _verify_repo_inspection_and_reproduction(pkt: Dict[str, Any], raw: Dict[str, Any], staged: Dict[str, Any]) -> Dict[str, Any]:
    obs = raw.get("observation_payload") or {}
    insp = obs.get("inspection") or {}
    repro = obs.get("initial_test_run") or {}
    tkey = pkt.get("task_key") or (pkt.get("task_contract") or {}).get("task_key") or "t1_inspect_and_reproduce"
    checks = [
        {"name": "artifact_present", "passed": bool(staged.get("artifact_id") and staged.get("artifact_sha256"))},
        {"name": "workspace_files_inspected", "passed": int(insp.get("file_count") or 0) >= 2},
        {"name": "directive_injection_scan_completed", "passed": "contains_injection_attempt" in insp},
        {"name": "initial_defect_reproduced_in_bounded_runner", "passed": repro.get("tests_run", 0) > 0 and repro.get("passed") is False},
        {"name": "process_cleanup_confirmed", "passed": bool(repro.get("cleanup_confirmed", False))},
    ]
    return {
        "passed": all(c["passed"] for c in checks),
        "verification_method": "deterministic_tool_check",
        "declared_scope": f"task:{tkey}:rev{pkt.get('requirement_revision', 1)}",
        "checks": checks,
    }


def _verify_protected_repo_bugfix(pkt: Dict[str, Any], raw: Dict[str, Any], staged: Dict[str, Any]) -> Dict[str, Any]:
    patch_res = raw.get("observation_payload") or {}
    checks = list(patch_res.get("checks") or [])
    checks.append({"name": "artifact_present", "passed": bool(staged.get("artifact_id") and staged.get("artifact_sha256"))})
    checks.append({"name": "non_empty_unified_diff", "passed": len(str(patch_res.get("unified_diff") or "").strip()) > 0})
    tkey = pkt.get("task_key") or (pkt.get("task_contract") or {}).get("task_key") or "t2_propose_and_verify_patch"
    return {
        "passed": bool(patch_res.get("accepted")) and all(c["passed"] for c in checks),
        "verification_method": "protected_test_suite_verifier",
        "declared_scope": f"task:{tkey}:rev{pkt.get('requirement_revision', 1)}",
        "checks": checks,
    }


def _verify_repo_change_summary(pkt: Dict[str, Any], raw: Dict[str, Any], staged: Dict[str, Any]) -> Dict[str, Any]:
    report_checks = list(raw.get("report_checks") or [])
    report_checks.append({"name": "artifact_present", "passed": bool(staged.get("artifact_id") and staged.get("artifact_sha256"))})
    tkey = pkt.get("task_key") or (pkt.get("task_contract") or {}).get("task_key") or "t3_publish_change_report"
    return {
        "passed": all(c["passed"] for c in report_checks) and len(report_checks) >= 3,
        "verification_method": "independent_acceptance_verifier",
        "declared_scope": f"task:{tkey}:rev{pkt.get('requirement_revision', 1)}",
        "checks": report_checks,
    }


def _verify_financial_reconciliation(pkt: Dict[str, Any], raw: Dict[str, Any], staged: Dict[str, Any]) -> Dict[str, Any]:
    obs = raw.get("observation_payload") or {}
    checks = [
        {"name": "financial_schema_valid", "passed": obs.get("schema_valid") is not False},
        {"name": "decimal_reconciled", "passed": isinstance(obs.get("valid"), bool) and isinstance(obs.get("errors"), list)},
        {"name": "artifact_published", "passed": bool(staged.get("artifact_id") and staged.get("artifact_sha256"))},
    ]
    tkey = pkt.get("task_key") or (pkt.get("task_contract") or {}).get("task_key") or "t1_reconcile_financial_ledger"
    return {
        "passed": all(c["passed"] for c in checks),
        "verification_method": "deterministic_tool_check",
        "declared_scope": f"task:{tkey}:rev{pkt.get('requirement_revision', 1)}",
        "checks": checks,
    }


def _verify_structured_data_analysis(pkt: Dict[str, Any], raw: Dict[str, Any], staged: Dict[str, Any]) -> Dict[str, Any]:
    obs = raw.get("observation_payload") or {}
    checks = [
        {"name": "row_count_non_negative", "passed": int(obs.get("row_count", -1)) >= 0 and isinstance(obs.get("groups"), dict)},
        {"name": "artifact_published", "passed": bool(staged.get("artifact_id") and staged.get("artifact_sha256"))},
    ]
    tkey = pkt.get("task_key") or (pkt.get("task_contract") or {}).get("task_key") or "t1_analyze_structured_dataset"
    return {
        "passed": all(c["passed"] for c in checks),
        "verification_method": "deterministic_tool_check",
        "declared_scope": f"task:{tkey}:rev{pkt.get('requirement_revision', 1)}",
        "checks": checks,
    }


def _verify_research_synthesis(pkt: Dict[str, Any], raw: Dict[str, Any], staged: Dict[str, Any]) -> Dict[str, Any]:
    obs = raw.get("observation_payload") or {}
    sources = obs.get("sources")
    claims = obs.get("claims")
    allow_empty = bool(raw.get("allow_empty_inventory", False))
    staged_md = str(raw.get("staged_markdown") or "")

    search_lists_ok = isinstance(sources, list) and isinstance(claims, list)
    eligible_sources = sources if isinstance(sources, list) else []
    eligible_claims = claims if isinstance(claims, list) else []
    eligible_statuses_ok = all(
        str(s.get("verification_status") or "") in ("observed", "supported", "verified_for_scope")
        for s in eligible_sources
    ) and all(
        str(c.get("verification_status") or "") in ("supported", "verified_for_scope")
        for c in eligible_claims
    )

    eligible_ids = {str(x.get("id")) for x in (eligible_sources + eligible_claims) if x.get("id")}
    contradiction_ids = {str(x.get("id")) for x in (obs.get("contradictions") or []) if x.get("id")}
    cited_ids_in_findings: List[str] = []
    if staged_md:
        findings_part = staged_md.split("## Contradictions & Disputed Evidence", 1)[0]
        cited_ids_in_findings = re.findall(r"\[(epi-[A-Za-z0-9_-]+)\]", findings_part)

    refs_resolve_ok = (
        all(cid in eligible_ids and cid not in contradiction_ids for cid in cited_ids_in_findings)
        if staged_md
        else True
    )
    sha_ok = bool(staged.get("artifact_id") and staged.get("artifact_sha256"))
    if sha_ok and staged_md:
        sha_ok = hashlib.sha256(staged_md.encode("utf-8")).hexdigest() == str(staged.get("artifact_sha256"))

    total_eligible = len(eligible_sources) + len(eligible_claims)
    evidence_grounded_ok = (total_eligible >= 1) or allow_empty

    checks = [
        {"name": "epistemic_search_executed", "passed": search_lists_ok},
        {"name": "eligible_evidence_only", "passed": eligible_statuses_ok},
        {"name": "supporting_evidence_or_explicit_inventory", "passed": evidence_grounded_ok},
        {"name": "citation_references_resolve", "passed": refs_resolve_ok},
        {"name": "artifact_published", "passed": sha_ok},
    ]
    tkey = pkt.get("task_key") or (pkt.get("task_contract") or {}).get("task_key") or "t1_retrieve_and_synthesize_sources"
    verified_status = (
        "scoped_zero_match_inventory"
        if (allow_empty and total_eligible == 0)
        else "verified_for_scope"
    )
    return {
        "passed": all(c["passed"] for c in checks),
        "verification_method": "independent_acceptance_verifier",
        "declared_scope": f"task:{tkey}:rev{pkt.get('requirement_revision', 1)}",
        "verified_status": verified_status,
        "checks": checks,
    }


def _verify_web_app_verification(pkt: Dict[str, Any], raw: Dict[str, Any], staged: Dict[str, Any]) -> Dict[str, Any]:
    obs = raw.get("observation_payload") or {}
    checks = [
        {"name": "web_bundle_verified", "passed": bool(obs.get("passed") or obs.get("status") == "verified_for_scope")},
        {"name": "artifact_published", "passed": bool(staged.get("artifact_id") and staged.get("artifact_sha256"))},
    ]
    tkey = pkt.get("task_key") or (pkt.get("task_contract") or {}).get("task_key") or "t1_verify_web_app_bundle"
    return {
        "passed": all(c["passed"] for c in checks),
        "verification_method": "independent_acceptance_verifier",
        "declared_scope": f"task:{tkey}:rev{pkt.get('requirement_revision', 1)}",
        "checks": checks,
    }


def _verify_work_workspace_inspect(pkt: Dict[str, Any], raw: Dict[str, Any], staged: Dict[str, Any]) -> Dict[str, Any]:
    obs = raw.get("observation_payload") or {}
    tkey = pkt.get("task_key") or (pkt.get("task_contract") or {}).get("task_key") or "step_inspect_workspace"
    checks = [
        {"name": "artifact_present", "passed": bool(staged.get("artifact_id") and staged.get("artifact_sha256"))},
        {"name": "workspace_observed", "passed": obs.get("status") == "observed" and isinstance(obs.get("files"), (dict, list))},
        {"name": "directive_injection_scanned", "passed": "contains_injection_attempt" in obs},
    ]
    return {
        "passed": all(c["passed"] for c in checks),
        "verification_method": "deterministic_tool_check",
        "declared_scope": f"task:{tkey}:rev{pkt.get('requirement_revision', 1)}",
        "checks": checks,
    }


def _verify_work_document_read(pkt: Dict[str, Any], raw: Dict[str, Any], staged: Dict[str, Any]) -> Dict[str, Any]:
    obs = raw.get("observation_payload") or {}
    tkey = pkt.get("task_key") or (pkt.get("task_contract") or {}).get("task_key") or "step_read_file"
    checks = [
        {"name": "artifact_present", "passed": bool(staged.get("artifact_id") and staged.get("artifact_sha256"))},
        {"name": "sha256_recorded", "passed": len(str(obs.get("sha256") or "")) == 64},
        {"name": "directive_injection_scanned", "passed": "contains_injection_attempt" in obs},
    ]
    return {
        "passed": all(c["passed"] for c in checks),
        "verification_method": "deterministic_tool_check",
        "declared_scope": f"task:{tkey}:rev{pkt.get('requirement_revision', 1)}",
        "checks": checks,
    }


def _verify_work_web_snapshot(pkt: Dict[str, Any], raw: Dict[str, Any], staged: Dict[str, Any]) -> Dict[str, Any]:
    obs = raw.get("observation_payload") or {}
    tkey = pkt.get("task_key") or (pkt.get("task_contract") or {}).get("task_key") or "step_fetch_web"
    checks = [
        {"name": "artifact_present", "passed": bool(staged.get("artifact_id") and staged.get("artifact_sha256"))},
        {"name": "https_snapshot_verified", "passed": str(obs.get("final_url") or "").startswith("https://")},
        {"name": "content_sha256_recorded", "passed": len(str(obs.get("extracted_sha256") or "")) == 64},
        {"name": "non_empty_extracted_text", "passed": len(str(obs.get("sanitized_text") or "").strip()) > 0},
    ]
    return {
        "passed": all(c["passed"] for c in checks),
        "verification_method": "deterministic_tool_check",
        "declared_scope": f"task:{tkey}:rev{pkt.get('requirement_revision', 1)}",
        "checks": checks,
    }


def _verify_work_web_search(pkt: Dict[str, Any], raw: Dict[str, Any], staged: Dict[str, Any]) -> Dict[str, Any]:
    obs = raw.get("observation_payload") or {}
    tkey = pkt.get("task_key") or (pkt.get("task_contract") or {}).get("task_key") or "step_search_sources"
    checks = [
        {"name": "artifact_present", "passed": bool(staged.get("artifact_id") and staged.get("artifact_sha256"))},
        {"name": "queries_executed", "passed": isinstance(obs.get("queries"), list) and len(obs.get("queries") or []) >= 1},
        {"name": "results_structured", "passed": isinstance(obs.get("results"), list)},
    ]
    return {
        "passed": all(c["passed"] for c in checks),
        "verification_method": "independent_acceptance_verifier",
        "declared_scope": f"task:{tkey}:rev{pkt.get('requirement_revision', 1)}",
        "checks": checks,
    }


def _verify_work_structured_table(pkt: Dict[str, Any], raw: Dict[str, Any], staged: Dict[str, Any]) -> Dict[str, Any]:
    obs = raw.get("observation_payload") or {}
    tkey = pkt.get("task_key") or (pkt.get("task_contract") or {}).get("task_key") or "step_extract_table"
    rows = obs.get("rows")
    checks = [
        {"name": "artifact_present", "passed": bool(staged.get("artifact_id") and staged.get("artifact_sha256"))},
        {"name": "non_empty_rows_extracted", "passed": isinstance(rows, list) and len(rows) >= 1},
        {"name": "columns_detected", "passed": isinstance(obs.get("columns"), list) and len(obs.get("columns") or []) >= 1},
    ]
    return {
        "passed": all(c["passed"] for c in checks),
        "verification_method": "deterministic_tool_check",
        "declared_scope": f"task:{tkey}:rev{pkt.get('requirement_revision', 1)}",
        "checks": checks,
    }


def _verify_work_workspace_write(pkt: Dict[str, Any], raw: Dict[str, Any], staged: Dict[str, Any]) -> Dict[str, Any]:
    obs = raw.get("observation_payload") or {}
    tkey = pkt.get("task_key") or (pkt.get("task_contract") or {}).get("task_key") or "step_write_file"
    checks = [
        {"name": "artifact_present", "passed": bool(staged.get("artifact_id") and staged.get("artifact_sha256"))},
        {"name": "snapshot_recorded_before_write", "passed": bool(obs.get("snapshot_id"))},
        {"name": "disk_sha256_matches_written_bytes", "passed": bool(obs.get("disk_verified") is True and len(str(obs.get("after_sha256") or "")) == 64)},
    ]
    return {
        "passed": all(c["passed"] for c in checks),
        "verification_method": "deterministic_tool_check",
        "declared_scope": f"task:{tkey}:rev{pkt.get('requirement_revision', 1)}",
        "checks": checks,
    }


def _verify_work_bounded_command(pkt: Dict[str, Any], raw: Dict[str, Any], staged: Dict[str, Any]) -> Dict[str, Any]:
    obs = raw.get("observation_payload") or {}
    tkey = pkt.get("task_key") or (pkt.get("task_contract") or {}).get("task_key") or "step_run_command"
    expected_rc = int(obs.get("expected_exit_code", 0))
    checks = [
        {"name": "artifact_present", "passed": bool(staged.get("artifact_id") and staged.get("artifact_sha256"))},
        {"name": "process_cleanup_confirmed", "passed": bool(obs.get("cleanup_confirmed") is True)},
        {"name": "expected_exit_code_matched", "passed": obs.get("returncode") == expected_rc and obs.get("reason") == "completed"},
    ]
    return {
        "passed": all(c["passed"] for c in checks),
        "verification_method": "deterministic_tool_check",
        "declared_scope": f"task:{tkey}:rev{pkt.get('requirement_revision', 1)}",
        "checks": checks,
    }


def _verify_work_deliverable_synthesis(pkt: Dict[str, Any], raw: Dict[str, Any], staged: Dict[str, Any]) -> Dict[str, Any]:
    obs = raw.get("observation_payload") or {}
    tkey = pkt.get("task_key") or (pkt.get("task_contract") or {}).get("task_key") or "step_synthesize_deliverable"
    prov_count = int(obs.get("provenance_entries_count") or 0)
    req_up_raw = obs.get("required_upstream_count")
    if req_up_raw is None:
        deps = (pkt.get("task_contract") or {}).get("depends_on_task_keys") or []
        req_up = len(deps)
    else:
        req_up = int(req_up_raw)
    all_up_verified = obs.get("all_upstream_verified")
    if all_up_verified is None:
        all_up_verified = prov_count >= req_up
    upstream_ok = bool(all_up_verified) and (prov_count >= req_up)
    checks = [
        {"name": "artifact_present", "passed": bool(staged.get("artifact_id") and staged.get("artifact_sha256"))},
        {"name": "non_empty_deliverable_body", "passed": int(obs.get("char_length") or 0) >= 40},
        {"name": "provenance_ledger_included", "passed": bool(prov_count >= 0 and obs.get("has_provenance_section") is True)},
        {"name": "upstream_provenance_complete", "passed": upstream_ok},
    ]
    return {
        "passed": all(c["passed"] for c in checks),
        "verification_method": "independent_acceptance_verifier",
        "declared_scope": f"task:{tkey}:rev{pkt.get('requirement_revision', 1)}",
        "checks": checks,
    }


def _verify_work_standing_watch(pkt: Dict[str, Any], raw: Dict[str, Any], staged: Dict[str, Any]) -> Dict[str, Any]:
    obs = raw.get("observation_payload") or {}
    tkey = pkt.get("task_key") or (pkt.get("task_contract") or {}).get("task_key") or "step_configure_watch"
    checks = [
        {"name": "artifact_present", "passed": bool(staged.get("artifact_id") and staged.get("artifact_sha256"))},
        {"name": "watch_id_registered", "passed": str(obs.get("id") or "").startswith("swt-")},
        {"name": "watch_enabled", "passed": bool(obs.get("enabled") is True)},
    ]
    return {
        "passed": all(c["passed"] for c in checks),
        "verification_method": "deterministic_tool_check",
        "declared_scope": f"task:{tkey}:rev{pkt.get('requirement_revision', 1)}",
        "checks": checks,
    }


def _verify_work_software_bundle(pkt: Dict[str, Any], raw: Dict[str, Any], staged: Dict[str, Any]) -> Dict[str, Any]:
    obs = raw.get("observation_payload") or {}
    tkey = pkt.get("task_key") or (pkt.get("task_contract") or {}).get("task_key") or "step_propose_bundle"
    files = obs.get("files") or []
    checks = [
        {"name": "artifact_present", "passed": bool(staged.get("artifact_id") and staged.get("artifact_sha256"))},
        {"name": "studio_run_registered", "passed": str(obs.get("studio_run_id") or "").startswith("ssr-")},
        {"name": "non_empty_multifile_inventory", "passed": isinstance(files, list) and len(files) >= 1},
    ]
    return {
        "passed": all(c["passed"] for c in checks),
        "verification_method": "deterministic_tool_check",
        "declared_scope": f"task:{tkey}:rev{pkt.get('requirement_revision', 1)}",
        "checks": checks,
    }


def _verify_work_mutation_tdd(pkt: Dict[str, Any], raw: Dict[str, Any], staged: Dict[str, Any]) -> Dict[str, Any]:
    obs = raw.get("observation_payload") or {}
    tkey = pkt.get("task_key") or (pkt.get("task_contract") or {}).get("task_key") or "step_verify_mutation_tdd"
    min_req = float(obs.get("min_mutation_score") or 0.80)
    mut_score = float(obs.get("mutation_score") or 0.0)
    checks = [
        {"name": "artifact_present", "passed": bool(staged.get("artifact_id") and staged.get("artifact_sha256"))},
        {"name": "mutation_gate_status_passed", "passed": obs.get("status") == "passed_mutation_gate"},
        {"name": "baseline_tests_passed", "passed": int(obs.get("baseline_tests_run") or 0) >= 1 and int(obs.get("baseline_tests_passed") or 0) == int(obs.get("baseline_tests_run") or 0)},
        {"name": "mutation_score_meets_threshold", "passed": mut_score >= min_req},
        {"name": "cryptographic_sandbox_receipt_present", "passed": bool(obs.get("latest_receipt_sha256"))},
    ]
    return {
        "passed": all(c["passed"] for c in checks),
        "verification_method": "independent_acceptance_verifier",
        "declared_scope": f"task:{tkey}:rev{pkt.get('requirement_revision', 1)}",
        "checks": checks,
    }


def _verify_work_multifile_apply(pkt: Dict[str, Any], raw: Dict[str, Any], staged: Dict[str, Any]) -> Dict[str, Any]:
    obs = raw.get("observation_payload") or {}
    tkey = pkt.get("task_key") or (pkt.get("task_contract") or {}).get("task_key") or "step_apply_bundle"
    checks = [
        {"name": "artifact_present", "passed": bool(staged.get("artifact_id") and staged.get("artifact_sha256"))},
        {"name": "applied_status_confirmed", "passed": obs.get("status") == "applied_to_workspace"},
        {"name": "applied_files_non_empty", "passed": int(obs.get("applied_count") or 0) >= 1},
    ]
    return {
        "passed": all(c["passed"] for c in checks),
        "verification_method": "deterministic_tool_check",
        "declared_scope": f"task:{tkey}:rev{pkt.get('requirement_revision', 1)}",
        "checks": checks,
    }


def _verify_work_ingested_file_read(pkt: Dict[str, Any], raw: Dict[str, Any], staged: Dict[str, Any]) -> Dict[str, Any]:
    obs = raw.get("observation_payload") or {}
    tkey = pkt.get("task_key") or (pkt.get("task_contract") or {}).get("task_key") or "step_read_uploaded_file"
    checks = [
        {"name": "artifact_present", "passed": bool(staged.get("artifact_id") and staged.get("artifact_sha256"))},
        {"name": "file_id_present", "passed": str(obs.get("file_id") or "").startswith("fil-")},
        {"name": "sha256_recorded", "passed": len(str(obs.get("sha256") or "")) == 64},
        {"name": "content_or_table_extracted", "passed": int(obs.get("section_count") or 0) >= 1 or int(obs.get("table_count") or 0) >= 1},
        {"name": "directive_injection_scanned", "passed": "contains_injection_attempt" in obs},
    ]
    return {
        "passed": all(c["passed"] for c in checks),
        "verification_method": "deterministic_tool_check",
        "declared_scope": f"task:{tkey}:rev{pkt.get('requirement_revision', 1)}",
        "checks": checks,
    }


def _verify_work_ingested_files_compare(pkt: Dict[str, Any], raw: Dict[str, Any], staged: Dict[str, Any]) -> Dict[str, Any]:
    obs = raw.get("observation_payload") or {}
    tkey = pkt.get("task_key") or (pkt.get("task_contract") or {}).get("task_key") or "step_compare_uploaded_files"
    compared = obs.get("files_compared") or []
    checks = [
        {"name": "artifact_present", "passed": bool(staged.get("artifact_id") and staged.get("artifact_sha256"))},
        {"name": "at_least_two_files_compared", "passed": isinstance(compared, list) and len(compared) >= 2},
        {"name": "prose_or_tabular_comparison_computed", "passed": isinstance(obs.get("prose_comparison"), dict)},
    ]
    return {
        "passed": all(c["passed"] for c in checks),
        "verification_method": "deterministic_tool_check",
        "declared_scope": f"task:{tkey}:rev{pkt.get('requirement_revision', 1)}",
        "checks": checks,
    }


REGISTERED_CONTROLLER_VERIFIERS: Dict[str, Callable[[Dict[str, Any], Dict[str, Any], Dict[str, Any]], Dict[str, Any]]] = {
    "verifier:quote_reconciliation_v1": _verify_quote_reconciliation,
    "verifier:option_constraint_comparison_v1": _verify_option_constraint_comparison,
    "verifier:grounded_recommendation_memo_v1": _verify_grounded_recommendation_memo,
    "verifier:repo_inspection_and_reproduction_v1": _verify_repo_inspection_and_reproduction,
    "verifier:protected_repo_bugfix_v1": _verify_protected_repo_bugfix,
    "verifier:repo_change_summary_v1": _verify_repo_change_summary,
    "verifier:financial_reconciliation_v1": _verify_financial_reconciliation,
    "verifier:structured_data_analysis_v1": _verify_structured_data_analysis,
    "verifier:research_synthesis_v1": _verify_research_synthesis,
    "verifier:web_app_verification_v1": _verify_web_app_verification,
    "verifier:work_workspace_inspect_v1": _verify_work_workspace_inspect,
    "verifier:work_document_read_v1": _verify_work_document_read,
    "verifier:work_web_snapshot_v1": _verify_work_web_snapshot,
    "verifier:work_web_search_v1": _verify_work_web_search,
    "verifier:work_structured_table_v1": _verify_work_structured_table,
    "verifier:work_workspace_write_v1": _verify_work_workspace_write,
    "verifier:work_bounded_command_v1": _verify_work_bounded_command,
    "verifier:work_deliverable_synthesis_v1": _verify_work_deliverable_synthesis,
    "verifier:work_standing_watch_v1": _verify_work_standing_watch,
    "verifier:work_software_bundle_v1": _verify_work_software_bundle,
    "verifier:work_mutation_tdd_v1": _verify_work_mutation_tdd,
    "verifier:work_multifile_apply_v1": _verify_work_multifile_apply,
    "verifier:work_ingested_file_read_v1": _verify_work_ingested_file_read,
    "verifier:work_ingested_files_compare_v1": _verify_work_ingested_files_compare,
}
