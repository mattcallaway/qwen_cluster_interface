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
        raw_deps = item.get("depends_on_task_keys")
        if isinstance(raw_deps, str):
            deps = [raw_deps.strip()] if raw_deps.strip() else []
        elif isinstance(raw_deps, list):
            deps = [str(d).strip() for d in raw_deps if str(d).strip()]
        else:
            deps = []
        deps_map[tkey] = deps
        raw_va = item.get("validated_arguments")
        if raw_va is None or raw_va == []:
            val_args = {}
        elif isinstance(raw_va, dict):
            val_args = dict(raw_va)
        else:
            return {
                "valid": False,
                "error_class": "invalid_validated_arguments_type",
                "reason": f"Contract '{tkey}' validated_arguments must be a JSON object.",
            }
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


def validate_and_apply_mid_project_replan(
    project_id: str,
    *,
    raw_plan_json: str,
    run_id: Optional[str] = None,
    ledger: Any = None,
) -> Dict[str, Any]:
    """Validate and atomically apply a bounded mid-project replan while preserving unaffected `verified` work (DELIB-021 / Phase 10).

    Safety & Integrity Invariants:
    1. Already-`verified` contracts (`status == 'verified'`) are IMMUTABLE: any proposal attempting to
       overwrite or modify a verified `task_key` is rejected (`cannot_overwrite_verified_contract`).
    2. Zero authority-escalation keys (`FORBIDDEN_PROPOSAL_AUTHORITY_KEYS`).
    3. Every `selected_tool` must exist in `GLOBAL_TOOL_CATALOGUE` and every `verifier_id` in
       `REGISTERED_CONTROLLER_VERIFIERS`.
    4. Combined active contract DAG (`verified_contracts + replanned_contracts`) must contain `<= 8` active
       contracts, resolve all `depends_on_task_keys`, and be strictly acyclic (`task_graph.detect_cycle`).
    5. Blocked/unverified contracts explicitly superseded by the replan are marked `'cancelled'` with
       `stale_reason='superseded_by_adaptive_replan:<reason>'` (preserving audit history), and unverified
       downstream dependents are marked `'stale'` for clean revision rebinding.
    """
    import json
    import re
    from app.database import db_transaction
    from app.services.orchestration import task_graph, working_memory as wm
    from app.services.orchestration.action_validation import FORBIDDEN_PROPOSAL_AUTHORITY_KEYS
    from app.services.orchestration.common import now_iso
    from app.services.orchestration.repair_policy import strip_private_chain_of_thought
    from app.services.orchestration.verifiers import REGISTERED_CONTROLLER_VERIFIERS

    if wm.is_project_dispatch_stopped(project_id):
        return {"valid": False, "error_class": "dispatch_stopped", "reason": "Project dispatch is stopped."}

    cleaned = strip_private_chain_of_thought(raw_plan_json)
    fence_m = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned, re.I)
    if fence_m:
        cleaned = fence_m.group(1).strip()

    try:
        parsed = json.loads(cleaned)
    except ValueError as exc:
        return {"valid": False, "error_class": "malformed_replan_json", "reason": str(exc)}

    if isinstance(parsed, dict):
        nodes = parsed.get("add_or_replace_contracts") or parsed.get("contracts")
        supersede_keys = [str(k).strip() for k in (parsed.get("supersede_blocked_task_keys") or []) if str(k).strip()]
        replan_rationale = str(parsed.get("rationale") or "Adaptive mid-project replan")[:240]
    elif isinstance(parsed, list):
        nodes = parsed
        supersede_keys = []
        replan_rationale = "Adaptive mid-project replan"
    else:
        nodes = None
        supersede_keys = []
        replan_rationale = ""

    if not isinstance(nodes, list) or not (1 <= len(nodes) <= 4):
        return {
            "valid": False,
            "error_class": "invalid_replan_shape",
            "reason": "Mid-project replan must propose 1 to 4 contract objects.",
        }

    existing_tcs = wm.list_task_contracts(project_id)
    by_key = {str(tc["task_key"]): tc for tc in existing_tcs}
    verified_keys = {str(tc["task_key"]) for tc in existing_tcs if tc.get("status") == "verified"}
    verified_tool_verifier_pairs = {
        (str(tc.get("selected_tool") or ""), str(tc.get("verifier_id") or ""))
        for tc in existing_tcs
        if tc.get("status") == "verified"
    }
    blocked_keys = {str(tc["task_key"]) for tc in existing_tcs if tc.get("status") in ("blocked", "failed")}

    if not supersede_keys:
        supersede_keys = sorted(blocked_keys)
    for sk in supersede_keys:
        if sk in verified_keys:
            return {
                "valid": False,
                "error_class": "cannot_supersede_verified_contract",
                "reason": f"Cannot supersede already-verified contract '{sk}'.",
            }
        if sk not in by_key:
            return {
                "valid": False,
                "error_class": "unknown_superseded_contract",
                "reason": f"Superseded task_key '{sk}' does not exist in project.",
            }

    proposed_specs: List[Dict[str, Any]] = []
    proposed_keys: set[str] = set()
    for idx, item in enumerate(nodes):
        if not isinstance(item, dict):
            return {"valid": False, "error_class": "invalid_contract_item", "reason": f"Entry {idx} is not an object."}
        forbidden = sorted(set(item.keys()) & FORBIDDEN_PROPOSAL_AUTHORITY_KEYS)
        if forbidden:
            return {
                "valid": False,
                "error_class": "authority_escalation_rejected",
                "reason": f"Replan contract contains forbidden authority keys: {forbidden}",
            }
        tkey = str(item.get("task_key") or "").strip()
        if not task_graph.KEY_RE.match(tkey) or tkey in proposed_keys:
            return {"valid": False, "error_class": "invalid_or_duplicate_task_key", "reason": f"Invalid task_key '{tkey}'."}
        if tkey in verified_keys:
            return {
                "valid": False,
                "error_class": "cannot_overwrite_verified_contract",
                "reason": f"Replan attempted to overwrite already-verified contract '{tkey}'.",
            }
        tool_id = str(item.get("selected_tool") or "").strip()
        tool_spec = tool_catalogue.GLOBAL_TOOL_CATALOGUE.get_tool(tool_id)
        if tool_spec is None:
            return {"valid": False, "error_class": "unregistered_tool", "reason": f"Unregistered tool '{tool_id}'."}
        ver_id = str(item.get("verifier_id") or "").strip()
        if ver_id not in REGISTERED_CONTROLLER_VERIFIERS:
            return {"valid": False, "error_class": "unregistered_verifier", "reason": f"Unregistered verifier '{ver_id}'."}
        raw_deps = item.get("depends_on_task_keys")
        if isinstance(raw_deps, str):
            deps = [raw_deps.strip()] if raw_deps.strip() else []
        elif isinstance(raw_deps, list):
            deps = [str(d).strip() for d in raw_deps if str(d).strip()]
        else:
            deps = []
        raw_va = item.get("validated_arguments")
        if raw_va is None or raw_va == []:
            val_args = {}
        elif isinstance(raw_va, dict):
            val_args = dict(raw_va)
        else:
            return {
                "valid": False,
                "error_class": "invalid_validated_arguments_type",
                "reason": f"Replan contract '{tkey}' validated_arguments must be a JSON object.",
            }
        val_args["action_origin"] = "model_proposal"
        if len(val_args) <= 1 and (tool_id, ver_id) in verified_tool_verifier_pairs:
            return {
                "valid": False,
                "error_class": "duplicate_already_verified_capability",
                "reason": f"Replan contract '{tkey}' redundantly repeats already-verified ({tool_id}, {ver_id}).",
            }
        perm_effects = list(dict.fromkeys(["read_only", "write_project_artifact", *list(tool_spec.required_effects)]))
        if ver_id in ("verifier:grounded_recommendation_memo_v1", "verifier:protected_repo_bugfix_v1") and "worker_inference" not in perm_effects:
            perm_effects.append("worker_inference")
        default_out = "supplier_recommendation.md" if ver_id == "verifier:grounded_recommendation_memo_v1" else f"{tkey}.json"
        raw_exp_out = str(item.get("expected_output") or "").strip()
        if ver_id == "verifier:grounded_recommendation_memo_v1" and raw_exp_out in ("", "out.json", f"{tkey}.json"):
            eff_exp_out = "supplier_recommendation.md"
        else:
            eff_exp_out = (raw_exp_out or default_out)[:140]
        proposed_keys.add(tkey)
        proposed_specs.append({
            "task_key": tkey,
            "purpose": str(item.get("purpose") or tkey)[:400],
            "expected_output": eff_exp_out,
            "depends_on_task_keys": deps,
            "selected_tool": tool_id,
            "validated_arguments": val_args,
            "verifier_id": ver_id,
            "permitted_effects": perm_effects,
        })

    # Construct combined active DAG (`existing_non_superseded + proposed_specs`) and verify bounds & acyclicity
    superseded_only = set(supersede_keys) - proposed_keys
    combined_deps: Dict[str, List[str]] = {}
    for tc in existing_tcs:
        tk = str(tc["task_key"])
        if tk in superseded_only or tk in proposed_keys:
            continue
        if tc.get("status") == "cancelled":
            continue
        combined_deps[tk] = [str(d) for d in (tc.get("depends_on_task_keys") or []) if str(d) not in superseded_only]
    for spec in proposed_specs:
        combined_deps[spec["task_key"]] = list(spec["depends_on_task_keys"])

    if len(combined_deps) > 8:
        return {
            "valid": False,
            "error_class": "replan_exceeds_contract_limit",
            "reason": f"Combined active contract count ({len(combined_deps)}) exceeds limit of 8.",
        }
    for tk, deps in combined_deps.items():
        for dep in deps:
            if dep not in combined_deps:
                return {
                    "valid": False,
                    "error_class": "unknown_dependency",
                    "reason": f"Contract '{tk}' depends on unknown or superseded '{dep}'.",
                }
    cycle = task_graph.detect_cycle(combined_deps)
    if cycle:
        return {"valid": False, "error_class": "cyclic_contract_dag", "reason": f"Cycle detected in replan: {cycle}"}

    eff_ledger = ledger or intake_mod.load_durable_requirement_ledger(project_id)
    all_active_req_ids = [r.req_id for r in eff_ledger.items if r.status == "active"]

    # Apply selectively: mark superseded unverified contracts cancelled, mark affected unverified dependents stale,
    # register new/replacement contracts, and leave all verified contracts untouched!
    now = now_iso()
    stale_dependents: List[str] = []
    if superseded_only:
        with db_transaction() as c:
            for sk in sorted(superseded_only):
                c.execute(
                    """UPDATE project_task_contracts
                          SET status = 'cancelled',
                              stale_reason = ?,
                              updated_at = ?
                        WHERE project_id = ? AND task_key = ? AND status != 'verified'""",
                    (f"superseded_by_adaptive_replan:{replan_rationale}", now, project_id, sk),
                )
            # Mark any unverified contract that depended on a superseded/replaced key as stale and rewire if needed
            for tc in existing_tcs:
                tk = str(tc["task_key"])
                if tk in verified_keys or tk in superseded_only or tk in proposed_keys or tc.get("status") == "cancelled":
                    continue
                old_deps = list(tc.get("depends_on_task_keys") or [])
                if any(d in (superseded_only | proposed_keys) for d in old_deps):
                    new_deps = [d for d in old_deps if d not in superseded_only]
                    c.execute(
                        """UPDATE project_task_contracts
                              SET status = 'stale',
                                  depends_on_task_keys_json = ?,
                                  stale_reason = 'Upstream contract replanned',
                                  updated_at = ?
                            WHERE project_id = ? AND task_key = ? AND status != 'verified'""",
                        (json.dumps(new_deps), now, project_id, tk),
                    )
                    stale_dependents.append(tk)
        wm.GLOBAL_WORKING_SET_CACHE.evict_project(project_id)

    for spec in proposed_specs:
        wm.register_task_contract(
            project_id,
            run_id=run_id,
            task_key=spec["task_key"],
            purpose=spec["purpose"],
            expected_output=spec["expected_output"],
            bound_requirement_revision=eff_ledger.revision_number,
            bound_requirement_ids=all_active_req_ids,
            depends_on_task_keys=spec["depends_on_task_keys"],
            acceptance_checks=["verified_by_registered_controller_verifier"],
            selected_tool=spec["selected_tool"],
            validated_arguments=spec["validated_arguments"],
            expected_observation="verified_replan_step",
            verification_method="independent_acceptance_verifier",
            verifier_id=spec["verifier_id"],
            authority_scope="controller_validated",
            permitted_effects=spec["permitted_effects"],
            status="ready",
        )

    wm.record_epistemic_item(
        project_id,
        epistemic_category="model_proposal",
        statement=(
            f"Applied validated mid-project adaptive replan: added/replaced {[s['task_key'] for s in proposed_specs]}, "
            f"superseded {sorted(superseded_only)}, preserved verified {sorted(verified_keys)}."
        ),
        verification_status="observed",
        run_id=run_id,
        qualifiers={
            "replan_rationale": replan_rationale,
            "added_or_replaced_keys": [s["task_key"] for s in proposed_specs],
            "superseded_keys": sorted(superseded_only),
            "preserved_verified_keys": sorted(verified_keys),
            "stale_dependents": stale_dependents,
        },
    )
    wm.create_working_checkpoint(
        project_id,
        boundary_type="task_boundary",
        next_action={"action": "execute_adaptive_replan", "added_tasks": [s["task_key"] for s in proposed_specs]},
        delta_summary={
            "adaptive_replan": True,
            "added_or_replaced_keys": [s["task_key"] for s in proposed_specs],
            "superseded_keys": sorted(superseded_only),
            "preserved_verified_keys": sorted(verified_keys),
        },
        created_by="orchestrator",
    )
    return {
        "valid": True,
        "added_or_replaced_keys": [s["task_key"] for s in proposed_specs],
        "superseded_keys": sorted(superseded_only),
        "preserved_verified_keys": sorted(verified_keys),
        "stale_dependents": stale_dependents,
        "rationale": replan_rationale,
        "contracts": wm.list_task_contracts(project_id),
    }


def find_uncovered_active_requirements(
    ledger: Any,
    existing_tcs: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Return active non-optional ledger requirements/deliverables not covered by any non-cancelled contract (`DELIB-027`).

    Distinguishes a genuine revised deliverable or newly steered user requirement (`uncovered != []`)
    from irrelevant attached project evidence lacking a requirement change (`uncovered == []`).
    """
    covered_ids: set[str] = set()
    for tc in existing_tcs:
        if tc.get("status") == "cancelled":
            continue
        for rid in (tc.get("bound_requirement_ids") or []):
            covered_ids.add(str(rid))

    uncovered: List[Dict[str, Any]] = []
    for item in list(getattr(ledger, "items", None) or []):
        if getattr(item, "status", "") != "active":
            continue
        kind_val = getattr(getattr(item, "kind", None), "value", str(getattr(item, "kind", "")))
        hard_val = getattr(getattr(item, "hardness", None), "value", str(getattr(item, "hardness", "")))
        if kind_val in ("objective", "deliverable", "success_criterion", "acceptance_criterion") or (
            kind_val == "constraint" and hard_val == "must"
        ):
            if str(item.req_id) not in covered_ids:
                uncovered.append({
                    "req_id": str(item.req_id),
                    "category": kind_val,
                    "statement": str(getattr(item, "text", getattr(item, "statement", ""))),
                })
    return uncovered


def attempt_adaptive_mid_project_replan(
    project_id: str,
    *,
    eff_run_id: Optional[str],
    ledger: Any,
    domain_inputs: Dict[str, Any],
    preferred_model: str,
    worker_poll_step: Optional[Any],
    worker_inference_fn: Any,
    native_leases: List[str],
    procedural_guidance: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Propose and validate a bounded mid-project replan when an active workflow hits an unexpected blocker
    or receives a newly steered active requirement/deliverable (`DELIB-021`, `DELIB-027`)."""
    from app.services.orchestration import context_manager, telemetry, working_memory as wm
    from app.services.orchestration.verifiers import REGISTERED_CONTROLLER_VERIFIERS

    if wm.is_project_dispatch_stopped(project_id):
        return {"replanned": False, "reason": "dispatch_stopped"}
    if eff_run_id:
        budget_ok, budget_reason = telemetry.check_budget(eff_run_id, will_add_task=True, will_add_inference=True)
        if not budget_ok:
            return {"replanned": False, "reason": f"budget_exhausted:{budget_reason}"}

    existing_tcs = wm.list_task_contracts(project_id)
    verified_summary = [
        {
            "task_key": tc["task_key"],
            "selected_tool": tc["selected_tool"],
            "verifier_id": tc["verifier_id"],
            "status": "verified_immutable",
        }
        for tc in existing_tcs
        if tc.get("status") == "verified"
    ]
    blocked_summary = [
        {
            "task_key": tc["task_key"],
            "selected_tool": tc["selected_tool"],
            "verifier_id": tc["verifier_id"],
            "status": tc["status"],
            "blockers": tc.get("blocker_conditions") or [],
            "depends_on_task_keys": tc.get("depends_on_task_keys") or [],
        }
        for tc in existing_tcs
        if tc.get("status") in ("blocked", "failed")
    ]
    uncovered_reqs = find_uncovered_active_requirements(ledger, existing_tcs)
    if not blocked_summary and not uncovered_reqs:
        return {"replanned": False, "reason": "no_blocked_contracts_or_uncovered_requirements"}

    replan_trigger = "blocked_contract_recovery" if blocked_summary else "uncovered_revised_requirements"
    available_evidence_summary = {
        "has_quotes": bool(domain_inputs.get("quotes")),
        "has_dataset_rows": bool(domain_inputs.get("dataset_rows")),
        "has_financial_ledger": bool(domain_inputs.get("financial_ledger")),
        "has_workspace_path": bool(domain_inputs.get("workspace_path")),
        "has_web_app_bundle": bool(domain_inputs.get("web_app_bundle")),
        "has_research_queries": bool(domain_inputs.get("research_queries")),
    }
    allowed_tools = [t["tool_id"] for t in tool_catalogue.GLOBAL_TOOL_CATALOGUE.list_tools()]
    allowed_verifiers = sorted(k for k in REGISTERED_CONTROLLER_VERIFIERS.keys() if not k.startswith("verifier:work_"))

    registered_tool_verifier_catalog = [
        {"selected_tool": "resolve_quote_revisions", "verifier_id": "verifier:quote_reconciliation_v1", "requires_input": "has_quotes"},
        {"selected_tool": "compare_options_against_constraints", "verifier_id": "verifier:option_constraint_comparison_v1", "requires_input": "has_quotes", "requires_upstream_verifier": "verifier:quote_reconciliation_v1"},
        {"selected_tool": "create_or_revise_artifact", "verifier_id": "verifier:grounded_recommendation_memo_v1", "requires_input": "has_quotes", "requires_upstream_verifier": "verifier:option_constraint_comparison_v1"},
        {"selected_tool": "analyze_structured_dataset", "verifier_id": "verifier:structured_data_analysis_v1", "requires_input": "has_dataset_rows"},
        {"selected_tool": "decimal_calculate_and_reconcile", "verifier_id": "verifier:financial_reconciliation_v1", "requires_input": "has_financial_ledger"},
        {"selected_tool": "verify_web_application_behavior", "verifier_id": "verifier:web_app_verification_v1", "requires_input": "has_web_app_bundle"},
        {"selected_tool": "search_and_retrieve_sources", "verifier_id": "verifier:research_synthesis_v1", "requires_input": "has_research_queries"},
        {"selected_tool": "inspect_repository_workspace", "verifier_id": "verifier:repo_inspection_and_reproduction_v1", "requires_input": "has_workspace_path"},
        {"selected_tool": "apply_and_verify_repository_patch", "verifier_id": "verifier:protected_repo_bugfix_v1", "requires_input": "has_workspace_path", "requires_upstream_verifier": "verifier:repo_inspection_and_reproduction_v1"},
        {"selected_tool": "create_or_revise_artifact", "verifier_id": "verifier:repo_change_summary_v1", "requires_input": "has_workspace_path", "requires_upstream_verifier": "verifier:protected_repo_bugfix_v1"},
    ]

    verified_pairs_for_prompt = {
        (str(v["selected_tool"]), str(v["verifier_id"]))
        for v in verified_summary
    }
    eligible_unexecuted_catalog = [
        entry
        for entry in registered_tool_verifier_catalog
        if bool(available_evidence_summary.get(str(entry.get("requires_input") or ""), False))
        and (entry["selected_tool"], entry["verifier_id"]) not in verified_pairs_for_prompt
    ]

    replan_inputs: Dict[str, Any] = {
        "replan_trigger": replan_trigger,
        "verified_immutable_contracts": verified_summary,
        "blocked_contracts_requiring_replan": blocked_summary,
        "uncovered_requirements_requiring_new_contracts": uncovered_reqs,
        "available_evidence_summary": available_evidence_summary,
        "eligible_unexecuted_tool_verifier_options": eligible_unexecuted_catalog or registered_tool_verifier_catalog,
    }
    if isinstance(procedural_guidance, dict) and procedural_guidance.get("enabled"):
        if procedural_guidance.get("verified_strategy_examples"):
            replan_inputs["verified_strategy_examples"] = procedural_guidance["verified_strategy_examples"]

    replan_prompt = context_manager.build_inference_prompt(
        instruction=(
            "An active project encountered either a blocked task contract or newly steered uncovered requirements. "
            "Propose a bounded JSON object "
            "`{\"rationale\": \"...\", \"supersede_blocked_task_keys\": [\"...\"], \"add_or_replace_contracts\": ["
            "{\"task_key\": \"t2_replan_step\", \"purpose\": \"...\", \"expected_output\": \"out.json\", "
            "\"depends_on_task_keys\": [\"...\"], \"selected_tool\": \"...\", \"validated_arguments\": {}, \"verifier_id\": \"...\"}]}` "
            "containing 1 to 4 contracts chosen ONLY from `eligible_unexecuted_tool_verifier_options` in `<evidence_data>`. "
            "If `blocked_contracts_requiring_replan` is empty, set `supersede_blocked_task_keys` to `[]`. "
            "If adding supplier recommendation contracts, include the full required upstream chain (`resolve_quote_revisions` -> `compare_options_against_constraints` -> `create_or_revise_artifact` with `verifier:grounded_recommendation_memo_v1`). "
            "Set `validated_arguments` to `{}`. NEVER overwrite any `task_key` in `verified_immutable_contracts`; depend on them via `depends_on_task_keys`."
        ),
        inputs=replan_inputs,
        user_constraints=[it.text for it in ledger.items if it.status == "active"],
    )
    inf_replan = worker_inference_fn(
        project_id=project_id,
        run_id=eff_run_id,
        orch_task_id=None,
        purpose="plan_repair",
        prompt=replan_prompt,
        role="planning",
        preferred_model=preferred_model,
        max_tokens=512,
        worker_poll_step=worker_poll_step,
    )
    if inf_replan.get("lease_id"):
        native_leases.append(inf_replan["lease_id"])
    if inf_replan.get("status") != "completed" or not inf_replan.get("response"):
        return {
            "replanned": False,
            "trigger": replan_trigger,
            "reason": f"worker_unavailable_or_incomplete:{inf_replan.get('status')}",
            "lease_id": inf_replan.get("lease_id"),
        }

    applied = validate_and_apply_mid_project_replan(
        project_id,
        raw_plan_json=str(inf_replan["response"]),
        run_id=eff_run_id,
        ledger=ledger,
    )
    if not applied.get("valid"):
        return {
            "replanned": False,
            "trigger": replan_trigger,
            "reason": f"{applied.get('error_class')}:{applied.get('reason')}",
            "lease_id": inf_replan.get("lease_id"),
        }
    return {
        "replanned": True,
        "trigger": replan_trigger,
        "lease_id": inf_replan.get("lease_id"),
        "model": inf_replan.get("model"),
        "added_or_replaced_keys": applied["added_or_replaced_keys"],
        "superseded_keys": applied["superseded_keys"],
        "preserved_verified_keys": applied["preserved_verified_keys"],
        "stale_dependents": applied["stale_dependents"],
        "rationale": applied["rationale"],
    }


def maybe_apply_mid_project_replan(
    project_id: str,
    *,
    domain: str,
    eff_run_id: Optional[str],
    ledger: Any,
    domain_inputs: Dict[str, Any],
    current_tcs_snapshot: List[Dict[str, Any]],
    enable_adaptive_planning: bool,
    use_live_worker: bool,
    replan_attempts_used: int,
    preferred_model: str,
    worker_poll_step: Optional[Any],
    worker_inference_fn: Any,
    native_leases: List[str],
    procedural_guidance: Optional[Dict[str, Any]],
    adaptive_replan_events: List[Dict[str, Any]],
    steps_executed: List[Dict[str, Any]],
    decision_summaries: List[str],
    last_error_class: str = "",
) -> tuple[bool, int]:
    """Check bounded replan eligibility (blocked contract or uncovered steered requirement) and apply if valid."""
    from app.services.orchestration import working_memory as wm

    if (
        not enable_adaptive_planning
        or not use_live_worker
        or replan_attempts_used >= 1
        or last_error_class in ("budget_exhausted", "dispatch_stopped", "repeated_unproductive_action")
        or wm.is_project_dispatch_stopped(project_id)
    ):
        return False, replan_attempts_used

    has_blocked = any(tc.get("status") in ("blocked", "failed") for tc in current_tcs_snapshot)
    has_uncovered = bool(find_uncovered_active_requirements(ledger, current_tcs_snapshot))
    if not has_blocked and not has_uncovered:
        return False, replan_attempts_used

    new_attempts = replan_attempts_used + 1
    rep_out = attempt_adaptive_mid_project_replan(
        project_id,
        eff_run_id=eff_run_id,
        ledger=ledger,
        domain_inputs=domain_inputs,
        preferred_model=preferred_model,
        worker_poll_step=worker_poll_step,
        worker_inference_fn=worker_inference_fn,
        native_leases=native_leases,
        procedural_guidance=procedural_guidance,
    )
    adaptive_replan_events.append(rep_out)
    if rep_out.get("replanned"):
        sup_set = set(rep_out.get("superseded_keys") or [])
        for s_prev in steps_executed:
            if s_prev.get("task_key") in sup_set and s_prev.get("status") == "blocked":
                s_prev["superseded_by_replan"] = True
        decision_summaries.append(
            f"[adaptive_mid_project_replan | domain={domain} | trigger={rep_out.get('trigger')}] "
            f"Preserved {rep_out['preserved_verified_keys']}, superseded {rep_out['superseded_keys']}, "
            f"added {rep_out['added_or_replaced_keys']}."
        )
        return True, new_attempts
    return False, new_attempts


def rebind_contract_to_ledger_revision(
    project_id: str,
    *,
    eff_run_id: Optional[str],
    next_tc: Dict[str, Any],
    contracts: Dict[str, Dict[str, Any]],
    ledger: Any,
) -> Dict[str, Any]:
    """Re-register a stale or older-revision runnable contract against `ledger.revision_number`."""
    from app.services.orchestration import working_memory as wm
    from app.services.orchestration.domain_resolution import compute_rebound_requirement_ids

    tkey = next_tc["task_key"]
    if int(next_tc["bound_requirement_revision"]) == int(ledger.revision_number) and next_tc["status"] != "stale":
        return next_tc
    rebound_req_ids = compute_rebound_requirement_ids(next_tc, ledger)
    wm.register_task_contract(
        project_id,
        run_id=eff_run_id,
        task_key=tkey,
        purpose=next_tc["purpose"],
        expected_output=next_tc["expected_output"],
        bound_requirement_revision=ledger.revision_number,
        bound_requirement_ids=rebound_req_ids,
        depends_on_task_keys=next_tc["depends_on_task_keys"],
        acceptance_checks=next_tc["acceptance_checks"],
        selected_tool=next_tc["selected_tool"],
        validated_arguments=next_tc["validated_arguments"],
        expected_observation=next_tc["expected_observation"],
        verification_method=next_tc["verification_method"],
        verifier_id=next_tc["verifier_id"],
        authority_scope=next_tc["authority_scope"],
        permitted_effects=next_tc["permitted_effects"],
        checkpoint_refs=next_tc["checkpoint_refs"],
        max_retries=next_tc.get("max_retries", 2),
        status="ready",
    )
    refreshed = wm.get_task_contract(project_id, tkey) or next_tc
    contracts[tkey] = refreshed
    return refreshed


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
