"""Task Contract Decomposition, Topological Runnable Selection & Tool-Selection Statistics (DELIB-011).

Centralizes:
1. `ensure_deliberate_task_contracts` across explicit caller contracts, single-domain contracts,
   and multi-domain compositional deliberation DAGs (`composite_deliberation`).
2. `select_next_runnable_contract` (dependency-verified topological selection).
3. `make_empty_tool_selection_stats` and `finalize_tool_selection_stats`.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from app.services.orchestration import intake as intake_mod, tool_catalogue
from app.services.orchestration.common import get_run, get_run_for_project
from app.services.orchestration.domain_resolution import resolve_project_domains


def make_empty_tool_selection_stats() -> Dict[str, Any]:
    return {
        "total_proposals": 0,
        "valid_proposals": 0,
        "valid_selections": 0,
        "rejected_proposals": 0,
        "tool_invocations": 0,
        "proposal_validation_rate": "not_evaluated",
        "model_tool_selection_accuracy": "not_evaluated",
        "tool_selection_accuracy": "not_evaluated",
        "action_origin_counts": {
            "template": 0,
            "caller_supplied_contract": 0,
            "model_proposal": 0,
            "controller_policy": 0,
        },
    }


def finalize_tool_selection_stats(
    tool_selection_stats: Dict[str, Any],
    steps_executed: List[Dict[str, Any]],
) -> Dict[str, Any]:
    total_p = int(tool_selection_stats.get("total_proposals") or 0)
    tool_selection_stats["proposal_validation_rate"] = (
        round(int(tool_selection_stats.get("valid_proposals") or 0) / total_p, 4)
        if total_p > 0
        else "not_evaluated"
    )
    model_prop_count = int((tool_selection_stats.get("action_origin_counts") or {}).get("model_proposal") or 0)
    if model_prop_count > 0:
        appropriate_model_steps = [
            s
            for s in steps_executed
            if s.get("action_origin") == "model_proposal" and isinstance(s.get("action_appropriateness"), bool)
        ]
        if appropriate_model_steps:
            tool_selection_stats["model_tool_selection_accuracy"] = round(
                sum(1 for s in appropriate_model_steps if s["action_appropriateness"] is True)
                / len(appropriate_model_steps),
                4,
            )
        else:
            tool_selection_stats["model_tool_selection_accuracy"] = "not_evaluated"
    else:
        tool_selection_stats["model_tool_selection_accuracy"] = "not_evaluated"

    tool_selection_stats["tool_selection_accuracy"] = tool_selection_stats["model_tool_selection_accuracy"]
    return tool_selection_stats


def score_eligible_contract(
    tc: Dict[str, Any],
    all_contracts: List[Dict[str, Any]],
    domain_inputs: Optional[Dict[str, Any]] = None,
    verified_tool_order: Optional[List[str]] = None,
) -> int:
    """Deterministic evidence-readiness & DAG fan-out score for choosing among multiple runnable contracts."""
    score = 0
    inputs = domain_inputs or {}
    raw_args = tc.get("validated_arguments") if isinstance(tc.get("validated_arguments"), dict) else {}
    tool_id = str(tc.get("selected_tool") or "")

    # 1. Evidence readiness bonus/penalty
    if tool_id in ("resolve_quote_revisions", "compare_options_against_constraints"):
        score += 10 if (raw_args.get("quotes") or raw_args.get("options") or inputs.get("quotes")) else -10
    elif tool_id == "decimal_calculate_and_reconcile":
        score += 10 if isinstance(raw_args.get("payload") or raw_args.get("ledger") or inputs.get("financial_ledger"), dict) else -10
    elif tool_id == "analyze_structured_dataset":
        score += 10 if isinstance(raw_args.get("rows") or inputs.get("dataset_rows"), list) else -10
    elif tool_id == "verify_web_application_behavior":
        has_html = bool(raw_args.get("html_content") or (inputs.get("web_app_bundle") or {}).get("html_content"))
        score += 10 if has_html else -10
    elif tool_id in ("inspect_repository_workspace", "apply_and_verify_repository_patch"):
        score += 10 if (raw_args.get("workspace_path") or inputs.get("workspace_path")) else -10

    # 2. Downstream fan-out bonus (unblock dependent contracts first)
    tkey = tc.get("task_key")
    dependents = sum(1 for other in all_contracts if tkey in (other.get("depends_on_task_keys") or []))
    score += 2 * dependents

    # 3. Prior failed attempts penalty when parallel runnable branches exist
    attempts = int(tc.get("attempts_used") or tc.get("attempt_count") or 0)
    score -= 3 * attempts

    # 4. Optional tie-break preference from eligible verified procedure tool sequence (DELIB-020 / L3)
    if verified_tool_order and tool_id in verified_tool_order:
        idx_bonus = max(1, len(verified_tool_order) - verified_tool_order.index(tool_id))
        score += idx_bonus
    return score


def list_eligible_runnable_contracts(
    all_list: List[Dict[str, Any]],
    domain_inputs: Optional[Dict[str, Any]] = None,
    verified_tool_order: Optional[List[str]] = None,
) -> Tuple[List[Dict[str, Any]], Dict[str, Dict[str, Any]]]:
    """Return all runnable (`pending`, `ready`, `stale`) contracts with verified dependencies, ordered by readiness score."""
    contracts = {tc["task_key"]: tc for tc in all_list}
    eligible: List[Tuple[int, int, Dict[str, Any]]] = []
    for idx, tc in enumerate(all_list):
        if tc["status"] in ("pending", "ready", "stale"):
            deps_ok = all(
                contracts.get(dep, {}).get("status") == "verified"
                for dep in (tc.get("depends_on_task_keys") or [])
            )
            if deps_ok:
                sc = score_eligible_contract(
                    tc,
                    all_list,
                    domain_inputs=domain_inputs,
                    verified_tool_order=verified_tool_order,
                )
                eligible.append((sc, -idx, tc))
    eligible.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [item[2] for item in eligible], contracts


def select_next_runnable_contract(
    all_list: List[Dict[str, Any]],
    *,
    domain_inputs: Optional[Dict[str, Any]] = None,
) -> Tuple[Optional[Dict[str, Any]], Dict[str, Dict[str, Any]]]:
    """Select the highest-readiness runnable task contract whose upstream dependencies are `verified`."""
    eligible, contracts = list_eligible_runnable_contracts(all_list, domain_inputs=domain_inputs)
    if eligible:
        return eligible[0], contracts
    return None, contracts


def propose_validated_dynamic_contracts(
    project_id: str,
    *,
    raw_plan_json: str,
    run_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Validate and register a model-proposed dynamic contract DAG for unfamiliar or combined tasks (DELIB-012).

    Enforces:
    1. Valid JSON object/array with 1..8 bounded task contracts.
    2. Every `selected_tool` exists in `GLOBAL_TOOL_CATALOGUE`.
    3. Every `verifier_id` exists in `REGISTERED_CONTROLLER_VERIFIERS`.
    4. Acyclic `depends_on_task_keys` graph (`task_graph.detect_cycle`).
    5. Zero authority-escalation keys (`FORBIDDEN_PROPOSAL_AUTHORITY_KEYS`).
    """
    import json
    import re
    from app.services.orchestration import task_graph
    from app.services.orchestration.action_validation import FORBIDDEN_PROPOSAL_AUTHORITY_KEYS
    from app.services.orchestration.repair_policy import strip_private_chain_of_thought
    from app.services.orchestration.verifiers import REGISTERED_CONTROLLER_VERIFIERS

    cleaned = strip_private_chain_of_thought(raw_plan_json)
    fence_m = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned, re.I)
    if fence_m:
        cleaned = fence_m.group(1).strip()

    try:
        parsed = json.loads(cleaned)
    except ValueError as exc:
        return {"valid": False, "error_class": "malformed_dynamic_plan_json", "reason": str(exc)}

    nodes = parsed.get("contracts") if isinstance(parsed, dict) else parsed
    if not isinstance(nodes, list) or not (1 <= len(nodes) <= 8):
        return {
            "valid": False,
            "error_class": "invalid_dynamic_plan_shape",
            "reason": "Dynamic contract plan must contain 1 to 8 contract objects.",
        }

    sanitized_specs: List[Dict[str, Any]] = []
    deps_map: Dict[str, List[str]] = {}
    for idx, item in enumerate(nodes):
        if not isinstance(item, dict):
            return {"valid": False, "error_class": "invalid_contract_item", "reason": f"Entry {idx} is not an object."}
        forbidden = sorted(set(item.keys()) & FORBIDDEN_PROPOSAL_AUTHORITY_KEYS)
        if forbidden:
            return {
                "valid": False,
                "error_class": "authority_escalation_rejected",
                "reason": f"Dynamic contract contains forbidden authority keys: {forbidden}",
            }
        tkey = str(item.get("task_key") or "").strip()
        if not task_graph.KEY_RE.match(tkey) or tkey in deps_map:
            return {"valid": False, "error_class": "invalid_or_duplicate_task_key", "reason": f"Invalid task_key '{tkey}'."}
        tool_id = str(item.get("selected_tool") or "").strip()
        if tool_catalogue.GLOBAL_TOOL_CATALOGUE.get_tool(tool_id) is None:
            return {"valid": False, "error_class": "unregistered_tool", "reason": f"Unregistered tool '{tool_id}'."}
        ver_id = str(item.get("verifier_id") or "").strip()
        if ver_id not in REGISTERED_CONTROLLER_VERIFIERS:
            return {"valid": False, "error_class": "unregistered_verifier", "reason": f"Unregistered verifier '{ver_id}'."}
        deps = [str(d).strip() for d in (item.get("depends_on_task_keys") or []) if str(d).strip()]
        deps_map[tkey] = deps
        val_args = dict(item.get("validated_arguments") or {})
        val_args["action_origin"] = "model_proposal"
        sanitized_specs.append({
            "task_key": tkey,
            "purpose": str(item.get("purpose") or tkey)[:400],
            "expected_output": str(item.get("expected_output") or f"{tkey}.json")[:140],
            "depends_on_task_keys": deps,
            "selected_tool": tool_id,
            "validated_arguments": val_args,
            "verifier_id": ver_id,
            "action_origin": "model_proposal",
        })

    for tkey, deps in deps_map.items():
        for dep in deps:
            if dep not in deps_map:
                return {"valid": False, "error_class": "unknown_dependency", "reason": f"'{tkey}' depends on unknown '{dep}'."}
    cycle = task_graph.detect_cycle(deps_map)
    if cycle:
        return {"valid": False, "error_class": "cyclic_contract_dag", "reason": f"Cycle detected: {cycle}"}

    registered = ensure_deliberate_task_contracts(
        project_id,
        run_id=run_id,
        explicit_contracts=sanitized_specs,
    )
    return {"valid": True, "contracts": registered}


def attempt_adaptive_dynamic_planning(
    project_id: str,
    *,
    eff_run_id: Optional[str],
    ledger: Any,
    preferred_model: str,
    worker_poll_step: Optional[Any],
    worker_inference_fn: Any,
    procedural_guidance: Optional[Dict[str, Any]] = None,
) -> Optional[List[Dict[str, Any]]]:
    """Propose and validate a bounded dynamic contract DAG via worker inference when domain is unfamiliar."""
    from app.services.orchestration import context_manager
    from app.services.orchestration.verifiers import REGISTERED_CONTROLLER_VERIFIERS

    allowed_tools = [t["tool_id"] for t in tool_catalogue.GLOBAL_TOOL_CATALOGUE.list_tools()]
    allowed_verifiers = sorted(k for k in REGISTERED_CONTROLLER_VERIFIERS.keys() if not k.startswith("verifier:work_"))
    plan_inputs: Dict[str, Any] = {
        "registered_tools": allowed_tools,
        "registered_verifiers": allowed_verifiers,
    }
    if isinstance(procedural_guidance, dict) and procedural_guidance.get("enabled"):
        strat_ex = procedural_guidance.get("verified_strategy_examples") or []
        avoid_chks = procedural_guidance.get("avoidance_checks") or []
        if strat_ex or avoid_chks:
            plan_inputs["verified_strategy_examples"] = strat_ex
            plan_inputs["prior_failure_checks_to_avoid"] = avoid_chks
            src_ids = [
                str(ex["source_procedure_id"])
                for ex in strat_ex
                if ex.get("source_procedure_id")
            ] + list(procedural_guidance.get("avoidance_source_ids") or [])
            procedural_guidance.setdefault("applied_events", []).append({
                "hook": "dynamic_planning_guidance",
                "source_ids": list(dict.fromkeys(src_ids)),
                "detail": f"Injected {len(strat_ex)} verified strategy examples and {len(avoid_chks)} avoidance checks into dynamic planner.",
            })
    plan_prompt = context_manager.build_inference_prompt(
        instruction=(
            "Propose a bounded JSON array of 1 to 4 task contracts (`task_key`, `purpose`, `expected_output`, "
            "`depends_on_task_keys`, `selected_tool`, `validated_arguments`, `verifier_id`) to satisfy the user's objective "
            "using ONLY the registered tools and verifiers in `<evidence_data>`."
        ),
        inputs=plan_inputs,
        user_constraints=[it.statement for it in ledger.items if it.status == "active"],
    )
    inf_plan = worker_inference_fn(
        project_id=project_id,
        run_id=eff_run_id,
        orch_task_id=None,
        purpose="planning",
        prompt=plan_prompt,
        role="planning",
        preferred_model=preferred_model,
        max_tokens=512,
        worker_poll_step=worker_poll_step,
    )
    if inf_plan.get("status") == "completed" and inf_plan.get("response"):
        dyn_res = propose_validated_dynamic_contracts(
            project_id,
            raw_plan_json=str(inf_plan["response"]),
            run_id=eff_run_id,
        )
        if dyn_res.get("valid"):
            return dyn_res["contracts"]
    return None


def select_contract_with_optional_model_override(
    project_id: str,
    *,
    eff_run_id: Optional[str],
    eligible_tcs: List[Dict[str, Any]],
    contracts: Dict[str, Dict[str, Any]],
    ledger: Any,
    preferred_model: str,
    worker_poll_step: Optional[Any],
    worker_inference_fn: Any,
    native_leases: List[str],
) -> Tuple[Dict[str, Any], Optional[Dict[str, Any]]]:
    """Use worker inference to select among eligible runnable contracts and validate via `parse_and_validate_model_action_proposal`."""
    from app.services.orchestration import context_manager
    from app.services.orchestration.action_validation import parse_and_validate_model_action_proposal
    from app.services.orchestration.repair_policy import strip_private_chain_of_thought

    next_tc = eligible_tcs[0]
    cand_summaries = [
        {"task_key": c["task_key"], "selected_tool": c["selected_tool"], "purpose": c["purpose"]}
        for c in eligible_tcs
    ]
    sel_prompt = context_manager.build_inference_prompt(
        instruction=(
            "Select the best next runnable task contract from `eligible_contracts` in `<evidence_data>` and "
            "emit ONLY a JSON object `{\"task_key\": ..., \"selected_tool\": ..., \"arguments\": {}, \"decision_summary\": ...}`."
        ),
        inputs={"eligible_contracts": cand_summaries},
        user_constraints=[it.statement for it in ledger.items if it.status == "active"],
    )
    inf_sel = worker_inference_fn(
        project_id=project_id,
        run_id=eff_run_id,
        orch_task_id=None,
        purpose="planning",
        prompt=sel_prompt,
        role="planning",
        preferred_model=preferred_model,
        max_tokens=256,
        worker_poll_step=worker_poll_step,
    )
    if inf_sel.get("lease_id"):
        native_leases.append(inf_sel["lease_id"])
    if inf_sel.get("status") == "completed" and inf_sel.get("response"):
        cand_tc = next_tc
        try:
            raw_clean = strip_private_chain_of_thought(str(inf_sel["response"]))
            for ec in eligible_tcs:
                if f'"{ec["task_key"]}"' in raw_clean:
                    cand_tc = ec
                    break
        except Exception:
            pass
        parsed_prop = parse_and_validate_model_action_proposal(
            str(inf_sel["response"]),
            project_id=project_id,
            contract=cand_tc,
            gen_tokens=inf_sel.get("gen_tokens"),
            num_predict=256,
            current_requirement_revision=ledger.revision_number,
            all_contracts_by_key=contracts,
        )
        if parsed_prop.get("valid"):
            return cand_tc, parsed_prop
    return next_tc, None


def _register_domain_stage_contracts(
    project_id: str,
    *,
    eff_run_id: Optional[str],
    sub_dom: str,
    stage_prefix: str,
    deps: List[str],
    all_active_req_ids: List[str],
    obj_ids: List[str],
    con_ids: List[str],
    del_ids: List[str],
    t1_reqs: List[str],
    t2_reqs: List[str],
    t3_reqs: List[str],
) -> List[str]:
    """Register contracts for a single domain stage (or multi-stage workflow) and return registered `task_key`s."""
    from app.services.orchestration import working_memory as wm

    if sub_dom == "repository_bugfix":
        wm.register_task_contract(
            project_id,
            run_id=eff_run_id,
            task_key="t1_inspect_and_reproduce",
            purpose="Inspect scoped repository workspace files with directive stripping and reproduce the failing public unit test suite.",
            expected_output="repo_inspection_and_reproduction.json",
            bound_requirement_ids=t1_reqs or obj_ids,
            depends_on_task_keys=deps,
            acceptance_checks=["workspace_files_inspected", "directive_injection_scan_completed", "initial_defect_reproduced_in_bounded_runner"],
            selected_tool="inspect_repository_workspace",
            validated_arguments={"action_origin": "template", "rebind_scope": "preserve_bound_ids"},
            expected_observation="qc.repo_inspection_and_reproduction.v1",
            verification_method="deterministic_tool_check",
            verifier_id="verifier:repo_inspection_and_reproduction_v1",
            authority_scope="scoped_workspace_read_and_test",
            permitted_effects=["read_only", "read_scoped_workspace", "isolated_code_sandbox", "write_project_artifact"],
        )
        wm.register_task_contract(
            project_id,
            run_id=eff_run_id,
            task_key="t2_propose_and_verify_patch",
            purpose="Synthesize a minimal code repair via authenticated worker model inference, apply patch to target module, and verify against public and protected holdout test suites.",
            expected_output="verified_bugfix_patch.diff",
            bound_requirement_ids=t2_reqs or con_ids or obj_ids,
            depends_on_task_keys=["t1_inspect_and_reproduce"],
            acceptance_checks=["python_syntax_valid", "public_test_suite_passed", "protected_holdout_suite_passed", "unrelated_files_preserved"],
            selected_tool="apply_and_verify_repository_patch",
            validated_arguments={"action_origin": "template", "rebind_scope": "append_active_requirements"},
            expected_observation="qc.repo_patch_verification.v1",
            verification_method="protected_test_suite_verifier",
            verifier_id="verifier:protected_repo_bugfix_v1",
            authority_scope="scoped_workspace_patch_and_test",
            permitted_effects=["read_only", "read_scoped_workspace", "write_scoped_workspace", "isolated_code_sandbox", "worker_inference", "write_project_artifact"],
        )
        wm.register_task_contract(
            project_id,
            run_id=eff_run_id,
            task_key="t3_publish_change_report",
            purpose="Synthesize and publish verified repository bug-fix report with root cause, unified diff, test verification receipt, and untouched-file SHA-256 audit.",
            expected_output="bugfix_verification_report.md",
            bound_requirement_ids=t3_reqs or del_ids or obj_ids,
            depends_on_task_keys=["t2_propose_and_verify_patch"],
            acceptance_checks=["cites_target_file", "cites_public_and_holdout_pass", "cites_unrelated_files_preserved"],
            selected_tool="create_or_revise_artifact",
            validated_arguments={"action_origin": "template", "rebind_scope": "append_active_requirements"},
            expected_observation="qc.repo_change_summary.v1",
            verification_method="independent_acceptance_verifier",
            verifier_id="verifier:repo_change_summary_v1",
            authority_scope="artifact_publication",
            permitted_effects=["read_only", "write_project_artifact"],
        )
        return ["t1_inspect_and_reproduce", "t2_propose_and_verify_patch", "t3_publish_change_report"]

    if sub_dom == "financial_reconciliation":
        tk = f"{stage_prefix}_reconcile_financial_ledger"
        wm.register_task_contract(
            project_id,
            run_id=eff_run_id,
            task_key=tk,
            purpose="Reconcile grant budget allocations, cost categories, match share caps, and currency rules using exact Decimal arithmetic.",
            expected_output="financial_reconciliation_ledger.json",
            bound_requirement_ids=all_active_req_ids or obj_ids,
            depends_on_task_keys=deps,
            acceptance_checks=["decimal_reconciled", "artifact_published"],
            selected_tool="decimal_calculate_and_reconcile",
            validated_arguments={"action_origin": "template", "rebind_scope": "append_active_requirements"},
            expected_observation="qc.financial_reconciliation.v1",
            verification_method="deterministic_tool_check",
            verifier_id="verifier:financial_reconciliation_v1",
            authority_scope="deterministic_compute",
            permitted_effects=["read_only", "deterministic_compute", "write_project_artifact"],
        )
        return [tk]

    if sub_dom == "structured_data_analysis":
        tk = f"{stage_prefix}_analyze_structured_dataset"
        wm.register_task_contract(
            project_id,
            run_id=eff_run_id,
            task_key=tk,
            purpose="Analyze structured dataset rows with exact Decimal aggregation, schema inspection, and group statistics.",
            expected_output="structured_data_analysis.json",
            bound_requirement_ids=all_active_req_ids or obj_ids,
            depends_on_task_keys=deps,
            acceptance_checks=["row_count_non_negative", "artifact_published"],
            selected_tool="analyze_structured_dataset",
            validated_arguments={"action_origin": "template", "rebind_scope": "append_active_requirements"},
            expected_observation="qc.structured_data_analysis.v1",
            verification_method="deterministic_tool_check",
            verifier_id="verifier:structured_data_analysis_v1",
            authority_scope="deterministic_compute",
            permitted_effects=["read_only", "deterministic_compute", "write_project_artifact"],
        )
        return [tk]

    if sub_dom == "research_synthesis":
        tk = f"{stage_prefix}_retrieve_and_synthesize_sources"
        wm.register_task_contract(
            project_id,
            run_id=eff_run_id,
            task_key=tk,
            purpose="Retrieve active verified epistemic evidence and synthesize a citation-backed research report.",
            expected_output="research_synthesis_report.md",
            bound_requirement_ids=all_active_req_ids or obj_ids,
            depends_on_task_keys=deps,
            acceptance_checks=["epistemic_search_executed", "artifact_published"],
            selected_tool="search_and_retrieve_sources",
            validated_arguments={"action_origin": "template", "rebind_scope": "append_active_requirements"},
            expected_observation="qc.research_synthesis.v1",
            verification_method="independent_acceptance_verifier",
            verifier_id="verifier:research_synthesis_v1",
            authority_scope="artifact_publication",
            permitted_effects=["read_only", "external_retrieval", "write_project_artifact"],
        )
        return [tk]

    if sub_dom == "web_app_verification":
        tk = f"{stage_prefix}_verify_web_app_bundle"
        wm.register_task_contract(
            project_id,
            run_id=eff_run_id,
            task_key=tk,
            purpose="Verify web application bundle structure, required DOM selectors, and JavaScript syntax.",
            expected_output="web_app_verification_report.json",
            bound_requirement_ids=all_active_req_ids or obj_ids,
            depends_on_task_keys=deps,
            acceptance_checks=["web_bundle_verified", "artifact_published"],
            selected_tool="verify_web_application_behavior",
            validated_arguments={"action_origin": "template", "rebind_scope": "append_active_requirements"},
            expected_observation="qc.web_app_verification.v1",
            verification_method="independent_acceptance_verifier",
            verifier_id="verifier:web_app_verification_v1",
            authority_scope="artifact_publication",
            permitted_effects=["read_only", "deterministic_compute", "write_project_artifact"],
        )
        return [tk]

    if sub_dom == "supplier_option_evaluation":
        wm.register_task_contract(
            project_id,
            run_id=eff_run_id,
            task_key="t1_reconcile_quotes",
            purpose="Resolve latest valid supplier quote revisions and superseded/withdrawn quotes.",
            expected_output="quote_reconciliation_ledger.json",
            bound_requirement_ids=t1_reqs or obj_ids,
            depends_on_task_keys=deps,
            acceptance_checks=["valid_json", "latest_revisions_selected", "withdrawn_excluded"],
            selected_tool="resolve_quote_revisions",
            validated_arguments={"action_origin": "template", "rebind_scope": "preserve_bound_ids"},
            expected_observation="qc.quote_resolution.v1",
            verification_method="deterministic_tool_check",
            verifier_id="verifier:quote_reconciliation_v1",
            authority_scope="deterministic_compute",
            permitted_effects=["read_only", "deterministic_compute", "write_project_artifact"],
        )
        wm.register_task_contract(
            project_id,
            run_id=eff_run_id,
            task_key="t2_evaluate_constraints",
            purpose="Calculate exact Decimal costs and compare options against hard/soft constraints.",
            expected_output="supplier_recommendation.json",
            bound_requirement_ids=t2_reqs or con_ids or obj_ids,
            depends_on_task_keys=["t1_reconcile_quotes"],
            acceptance_checks=["decimal_exactness", "hard_constraints_satisfied"],
            selected_tool="compare_options_against_constraints",
            validated_arguments={"action_origin": "template", "rebind_scope": "append_active_requirements"},
            expected_observation="qc.option_comparison.v1",
            verification_method="deterministic_tool_check",
            verifier_id="verifier:option_constraint_comparison_v1",
            authority_scope="deterministic_compute",
            permitted_effects=["read_only", "deterministic_compute", "write_project_artifact"],
        )
        wm.register_task_contract(
            project_id,
            run_id=eff_run_id,
            task_key="t3_synthesize_recommendation",
            purpose="Synthesize evidence-backed supplier recommendation report.",
            expected_output="supplier_recommendation.md",
            bound_requirement_ids=t3_reqs or del_ids or obj_ids,
            depends_on_task_keys=["t2_evaluate_constraints"],
            acceptance_checks=["cites_recommended_supplier", "cites_exact_decimal_cost", "no_disqualified_supplier_recommended"],
            selected_tool="create_or_revise_artifact",
            validated_arguments={"action_origin": "template", "rebind_scope": "append_active_requirements"},
            expected_observation="qc.grounded_recommendation_memo.v1",
            verification_method="independent_acceptance_verifier",
            verifier_id="verifier:grounded_recommendation_memo_v1",
            authority_scope="artifact_publication",
            permitted_effects=["read_only", "worker_inference", "write_project_artifact"],
        )
        return ["t1_reconcile_quotes", "t2_evaluate_constraints", "t3_synthesize_recommendation"]

    return []


def ensure_deliberate_task_contracts(
    project_id: str,
    *,
    run_id: Optional[str] = None,
    explicit_contracts: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    """Decompose the project's durable requirement ledger into persisted action contracts (`project_task_contracts`)."""
    from app.services.orchestration import working_memory as wm

    existing = wm.list_task_contracts(project_id)
    if existing:
        return existing

    ledger = intake_mod.load_durable_requirement_ledger(project_id)
    run = get_run(run_id) if run_id else get_run_for_project(project_id)
    eff_run_id = run["id"] if run else run_id

    obj_ids = [r.req_id for r in ledger.items if r.status == "active" and r.kind == intake_mod.RequirementKind.OBJECTIVE]
    con_ids = [
        r.req_id
        for r in ledger.items
        if r.status == "active"
        and r.kind in (intake_mod.RequirementKind.CONSTRAINT, intake_mod.RequirementKind.EXCLUSION, intake_mod.RequirementKind.DEPENDENCY)
    ]
    del_ids = [r.req_id for r in ledger.items if r.status == "active" and r.kind == intake_mod.RequirementKind.DELIVERABLE]
    crit_ids = [r.req_id for r in ledger.items if r.status == "active" and r.kind == intake_mod.RequirementKind.SUCCESS_CRITERION]
    all_active_req_ids = [
        r.req_id for r in ledger.items
        if r.status == "active" and r.kind != intake_mod.RequirementKind.MISSING_INFO
    ]

    t1_reqs = obj_ids + (del_ids[:1] if del_ids else []) + (crit_ids[:1] if crit_ids else [])
    t2_reqs = con_ids + (del_ids[1:2] if len(del_ids) > 1 else del_ids) + (crit_ids[1:2] if len(crit_ids) > 1 else [])
    t3_reqs = (del_ids[2:] if len(del_ids) > 2 else del_ids[-1:]) + (crit_ids[2:] if len(crit_ids) > 2 else crit_ids[-1:])

    if explicit_contracts:
        registered_keys: List[str] = []
        for spec in explicit_contracts:
            tkey = str(spec["task_key"])
            sel_tool = str(spec.get("selected_tool") or "inspect_document_or_repo")
            val_args = dict(spec.get("validated_arguments") or {})
            val_args.setdefault("action_origin", str(spec.get("action_origin") or "caller_supplied_contract"))
            val_args.setdefault("rebind_scope", str(spec.get("rebind_scope") or "preserve_bound_ids"))
            explicit_perms = spec.get("permitted_effects")
            if explicit_perms is None:
                t_spec = tool_catalogue.GLOBAL_TOOL_CATALOGUE.get_tool(sel_tool)
                if t_spec is not None and not t_spec.side_effects:
                    eff_perms = sorted({"read_only", "write_project_artifact", *t_spec.required_effects})
                else:
                    eff_perms = ["read_only", "write_project_artifact"]
            else:
                eff_perms = list(explicit_perms)
            wm.register_task_contract(
                project_id,
                run_id=eff_run_id,
                task_key=tkey,
                purpose=str(spec.get("purpose") or tkey),
                expected_output=str(spec.get("expected_output") or f"{tkey}.json"),
                bound_requirement_ids=spec.get("bound_requirement_ids") or obj_ids,
                depends_on_task_keys=spec.get("depends_on_task_keys") or [],
                acceptance_checks=spec.get("acceptance_checks") or ["verified"],
                selected_tool=sel_tool,
                validated_arguments=val_args,
                expected_observation=str(spec.get("expected_observation") or "structured_observation"),
                verification_method=str(spec.get("verification_method") or "deterministic_tool_check"),
                verifier_id=str(spec.get("verifier_id") or "verifier:quote_reconciliation_v1"),
                authority_scope=str(spec.get("authority_scope") or "controller_validated"),
                permitted_effects=eff_perms,
                max_retries=int(spec.get("max_retries") or spec.get("max_attempts") or 2),
            )
            registered_keys.append(tkey)
        wm.create_working_checkpoint(
            project_id,
            boundary_type="task_boundary",
            next_action={"action": f"execute_{registered_keys[0]}" if registered_keys else "idle"},
            delta_summary={"domain": "custom_contracts", "decomposed_contracts": registered_keys},
            created_by="orchestrator",
        )
        return wm.list_task_contracts(project_id)

    domain, component_domains = resolve_project_domains(project_id, ledger=ledger)

    if domain == "composite_deliberation" and len(component_domains) >= 2:
        priority_order = [
            "research_synthesis",
            "structured_data_analysis",
            "financial_reconciliation",
            "supplier_option_evaluation",
            "web_app_verification",
            "repository_bugfix",
        ]
        ordered_components = sorted(
            component_domains,
            key=lambda d: priority_order.index(d) if d in priority_order else 99,
        )
        composed_keys: List[str] = []
        prev_terminal_key: Optional[str] = None
        for idx, sub_dom in enumerate(ordered_components, start=1):
            stage_keys = _register_domain_stage_contracts(
                project_id,
                eff_run_id=eff_run_id,
                sub_dom=sub_dom,
                stage_prefix=f"t{idx}",
                deps=[prev_terminal_key] if prev_terminal_key else [],
                all_active_req_ids=all_active_req_ids,
                obj_ids=obj_ids,
                con_ids=con_ids,
                del_ids=del_ids,
                t1_reqs=t1_reqs,
                t2_reqs=t2_reqs,
                t3_reqs=t3_reqs,
            )
            if stage_keys:
                composed_keys.extend(stage_keys)
                prev_terminal_key = stage_keys[-1]
        if composed_keys:
            wm.create_working_checkpoint(
                project_id,
                boundary_type="task_boundary",
                next_action={"action": f"execute_{composed_keys[0]}"},
                delta_summary={
                    "domain": "composite_deliberation",
                    "component_domains": ordered_components,
                    "decomposed_contracts": composed_keys,
                },
                created_by="orchestrator",
            )
            return wm.list_task_contracts(project_id)
        return []

    stage_keys = _register_domain_stage_contracts(
        project_id,
        eff_run_id=eff_run_id,
        sub_dom=domain,
        stage_prefix="t1",
        deps=[],
        all_active_req_ids=all_active_req_ids,
        obj_ids=obj_ids,
        con_ids=con_ids,
        del_ids=del_ids,
        t1_reqs=t1_reqs,
        t2_reqs=t2_reqs,
        t3_reqs=t3_reqs,
    )
    if not stage_keys:
        return []

    wm.create_working_checkpoint(
        project_id,
        boundary_type="task_boundary",
        next_action={"action": f"execute_{stage_keys[0]}"},
        delta_summary={"domain": domain, "decomposed_contracts": stage_keys},
        created_by="orchestrator",
    )
    return wm.list_task_contracts(project_id)
