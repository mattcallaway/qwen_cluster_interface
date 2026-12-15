"""Central Deliberate Task-Solving Lifecycle Coordinator & Backward-Compatible Facade (DELIB-011).

Coordinates the bounded persisted deliberation cycle:
Understand -> clarify material gaps -> plan/decompose -> select next runnable contract ->
validate action -> dispatch domain execution & independent verification -> checkpoint & deliver.

Focused responsibilities are factored into dedicated modules:
- `evidence_context.py`: Immutable domain-input revisions, dependency-closure invalidation, status snapshots
- `domain_resolution.py`: Token-bounded domain classification, multi-domain resolution, contract rebinding
- `task_selection.py`: Contract DAG decomposition, topological selection, tool-selection statistics
- `action_validation.py`: Constraint extraction, trusted action validation gate, model proposal parser
- `verifiers.py`: Authoritative 24-entry `REGISTERED_CONTROLLER_VERIFIERS` independent verifier registry
- `repair_policy.py`: 7-step `ESCALATION_LADDER`, oracle-safe repair feedback, CoT stripping, decision summaries
- `worker_inference.py`: Mode classification, role-based model routing, direct QA, authenticated worker leases
- `completion_policy.py`: Strict partial-progress vs protected-acceptance outcome policy & Decimal memo verifier
- `procedure_learning.py`: Deduplicated procedure outcome learning, retrieval, failure patterns, revocation
- `execution_handlers/`: Domain execution handlers (simple domains, supplier workflow, repository workflow)
- `deliberate_benchmarks.py`: Offline action-selection appropriateness benchmark harness
"""
from __future__ import annotations

import copy
import json
import logging
from typing import Any, Callable, Dict, List, Optional

from app.database import db_session_scope, db_transaction, get_db_connection
from app.services.orchestration import (
    context_manager,
    intake as intake_mod,
    model_router,
    telemetry,
    tool_catalogue,
)
from app.services.orchestration.action_validation import (
    FORBIDDEN_PROPOSAL_AUTHORITY_KEYS,
    extract_constraints_from_ledger,
    parse_and_validate_model_action_proposal,
    validate_proposed_action,
)
from app.services.orchestration.common import (
    get_run_for_project,
    jdump,
    now_iso,
    sync_run_state_with_working_memory,
)
from app.services.orchestration.completion_policy import (
    decide_deliberate_outcome,
    evaluate_recommendation_memo_grounding,
    verify_grounded_recommendation_memo_payload,
)
from app.services.orchestration.deliberate_benchmarks import (
    evaluate_next_action_appropriateness,
    run_action_selection_benchmark,
)
from app.services.orchestration.domain_resolution import (
    compute_rebound_requirement_ids,
    detect_project_domain,
    resolve_project_domains,
)
from app.services.orchestration.evidence_context import (
    DEFAULT_EFFECTIVE_AS_OF_DATE,
    build_coherent_user_status,
    canonical_input_digest,
    load_active_domain_inputs,
    record_project_domain_inputs,
)
from app.services.orchestration.execution_handlers import (
    ExecutionStepContext,
    delivery_step as _delivery_step,
    dispatch_verified_contract_step,
)
from app.services.orchestration.procedure_learning import (
    query_failure_patterns,
    query_verified_procedures,
    record_procedure_outcome,
    revoke_procedure_outcome,
)
from app.services.orchestration.repair_policy import (
    ESCALATION_LADDER,
    build_repository_repair_prompt,
    build_sanitized_repair_feedback,
    extract_python_code_from_model_response,
    strip_private_chain_of_thought,
    summarize_operational_decision,
)
from app.services.orchestration.task_selection import (
    ensure_deliberate_task_contracts,
    finalize_tool_selection_stats,
    list_eligible_runnable_contracts,
    make_empty_tool_selection_stats,
    propose_validated_dynamic_contracts,
    score_eligible_contract,
    select_next_runnable_contract,
)
from app.services.orchestration.verifiers import (
    REGISTERED_CONTROLLER_VERIFIERS,
    _verify_financial_reconciliation,
    _verify_grounded_recommendation_memo,
    _verify_option_constraint_comparison,
    _verify_protected_repo_bugfix,
    _verify_quote_reconciliation,
    _verify_repo_change_summary,
    _verify_repo_inspection_and_reproduction,
    _verify_research_synthesis,
    _verify_structured_data_analysis,
    _verify_web_app_verification,
    _verify_work_bounded_command,
    _verify_work_deliverable_synthesis,
    _verify_work_document_read,
    _verify_work_ingested_file_read,
    _verify_work_ingested_files_compare,
    _verify_work_multifile_apply,
    _verify_work_mutation_tdd,
    _verify_work_software_bundle,
    _verify_work_standing_watch,
    _verify_work_structured_table,
    _verify_work_web_search,
    _verify_work_web_snapshot,
    _verify_work_workspace_inspect,
    _verify_work_workspace_write,
)
from app.services.orchestration.worker_inference import (
    ROLE_MODEL_PREFERENCES,
    SUBSTANTIAL_INDICATORS,
    _try_deterministic_direct_answer,
    classify_request_mode,
    detect_generation_truncation,
    execute_direct_response_turn,
    execute_native_worker_inference,
    select_model_for_role,
)

logger = logging.getLogger("qc.orchestrator.deliberate_loop")


def _load_project_domain_inputs(
    project_id: str,
    *,
    quotes_data: Optional[List[Dict[str, Any]]] = None,
    workspace_path: Optional[str] = None,
    holdout_test_dir: Optional[str] = None,
    as_of_date: Optional[str] = None,
) -> Dict[str, Any]:
    """Load (and if supplied, immutably revision-record) persisted domain inputs for `project_id`."""
    if any(x is not None for x in (quotes_data, workspace_path, holdout_test_dir)) or (
        as_of_date is not None and as_of_date != DEFAULT_EFFECTIVE_AS_OF_DATE
    ):
        return record_project_domain_inputs(
            project_id,
            quotes_data=quotes_data,
            workspace_path=workspace_path,
            holdout_test_dir=holdout_test_dir,
            as_of_date=as_of_date,
        )
    return load_active_domain_inputs(project_id)


def advance_deliberate_project(
    project_id: str,
    *,
    run_id: Optional[str] = None,
    actor: str = "operator",
    max_steps: int = 5,
    use_live_worker: bool = True,
    preferred_model: str = "qwen2.5:3b",
    quotes_data: Optional[List[Dict[str, Any]]] = None,
    workspace_path: Optional[str] = None,
    holdout_test_dir: Optional[str] = None,
    as_of_date: str = "2026-11-04",
    worker_poll_step: Optional[Callable[[str, str], None]] = None,
    simulate_first_attempt_defect: bool = False,
    injected_first_attempt_candidate: Optional[str] = None,
    enable_adaptive_planning: bool = False,
    enable_model_action_selection: bool = False,
) -> Dict[str, Any]:
    """Central coordinator for durable project deliberation across any persisted `project_task_contracts` DAG."""
    with db_session_scope():
        return _advance_deliberate_project_scoped(
            project_id,
            run_id=run_id,
            actor=actor,
            max_steps=max_steps,
            use_live_worker=use_live_worker,
            preferred_model=preferred_model,
            quotes_data=quotes_data,
            workspace_path=workspace_path,
            holdout_test_dir=holdout_test_dir,
            as_of_date=as_of_date,
            worker_poll_step=worker_poll_step,
            simulate_first_attempt_defect=simulate_first_attempt_defect,
            injected_first_attempt_candidate=injected_first_attempt_candidate,
            enable_adaptive_planning=enable_adaptive_planning,
            enable_model_action_selection=enable_model_action_selection,
        )


def _advance_deliberate_project_scoped(
    project_id: str,
    *,
    run_id: Optional[str] = None,
    actor: str = "operator",
    max_steps: int = 5,
    use_live_worker: bool = True,
    preferred_model: str = "qwen2.5:3b",
    quotes_data: Optional[List[Dict[str, Any]]] = None,
    workspace_path: Optional[str] = None,
    holdout_test_dir: Optional[str] = None,
    as_of_date: str = "2026-11-04",
    worker_poll_step: Optional[Callable[[str, str], None]] = None,
    simulate_first_attempt_defect: bool = False,
    injected_first_attempt_candidate: Optional[str] = None,
    enable_adaptive_planning: bool = False,
    enable_model_action_selection: bool = False,
) -> Dict[str, Any]:
    from app.services.orchestration import working_memory as wm

    empty_stats = make_empty_tool_selection_stats()
    wm.reconcile_crash_publication_journal(project_id)
    if wm.is_project_dispatch_stopped(project_id):
        return {
            "project_id": project_id,
            "status": "dispatch_stopped",
            "detail": "Project is parked or cancelling; dispatch is stopped.",
            "tool_selection_stats": empty_stats,
        }

    project_run = get_run_for_project(project_id)
    if run_id is not None and (project_run is None or str(run_id) != str(project_run["id"])):
        raise ValueError(
            f"Supplied run_id '{run_id}' does not match project '{project_id}' run "
            f"(expected '{project_run['id'] if project_run else None}')."
        )
    eff_run_id = project_run["id"] if project_run else None
    ledger = intake_mod.load_durable_requirement_ledger(project_id)

    conflict_info = ledger.detect_conflicts_and_ambiguities()
    if conflict_info["has_material_gaps"] or conflict_info["has_conflicts"]:
        context_manager.save_project_memory_state(
            project_id,
            run_id=eff_run_id,
            current_cycle_phase="clarify",
            unresolved_questions=conflict_info["material_gaps"],
            contradictions=conflict_info["conflicts"],
            next_action={"action": "clarify_material_gaps", "gaps": conflict_info["material_gaps"]},
        )
        sync_run_state_with_working_memory(project_id, "AWAITING_CLARIFICATION", actor="orchestrator", reason="Clarification required")
        clarify_stats = copy.deepcopy(empty_stats)
        clarify_stats["action_origin_counts"]["controller_policy"] = 1
        return {
            "project_id": project_id,
            "status": "clarify",
            "material_gaps": conflict_info["material_gaps"],
            "conflicts": conflict_info["conflicts"],
            "tool_selection_stats": clarify_stats,
        }

    domain_inputs = _load_project_domain_inputs(
        project_id,
        quotes_data=quotes_data,
        workspace_path=workspace_path,
        holdout_test_dir=holdout_test_dir,
        as_of_date=as_of_date,
    )
    domain, component_domains = resolve_project_domains(project_id, ledger=ledger)
    existing_contracts = wm.list_task_contracts(project_id)

    if domain == "awaiting_clarification" and not existing_contracts and enable_adaptive_planning and use_live_worker:
        allowed_tools = [t["tool_id"] for t in tool_catalogue.GLOBAL_TOOL_CATALOGUE.list_tools()]
        allowed_verifiers = sorted(k for k in REGISTERED_CONTROLLER_VERIFIERS.keys() if not k.startswith("verifier:work_"))
        plan_prompt = context_manager.build_inference_prompt(
            instruction=(
                "Propose a bounded JSON array of 1 to 4 task contracts (`task_key`, `purpose`, `expected_output`, "
                "`depends_on_task_keys`, `selected_tool`, `validated_arguments`, `verifier_id`) to satisfy the user's objective "
                "using ONLY the registered tools and verifiers in `<evidence_data>`."
            ),
            inputs={"registered_tools": allowed_tools, "registered_verifiers": allowed_verifiers},
            user_constraints=[it.statement for it in ledger.items if it.status == "active"],
        )
        inf_plan = execute_native_worker_inference(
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
                existing_contracts = dyn_res["contracts"]
                domain, component_domains = resolve_project_domains(project_id, ledger=ledger)

    if domain == "awaiting_clarification" and not existing_contracts:
        gap_msg: Optional[str] = "Request domain or concrete task deliverables are underspecified; please clarify your target workflow or attach structured source inputs."
    elif ("supplier_option_evaluation" in (component_domains or [domain])) and not domain_inputs["quotes"]:
        gap_msg = "Supplier option evaluation requires user-supplied supplier quote records (`quotes`) or source artifacts."
    else:
        gap_msg = None

    if gap_msg is not None:
        context_manager.save_project_memory_state(
            project_id,
            run_id=eff_run_id,
            current_cycle_phase="clarify",
            unresolved_questions=[gap_msg],
            contradictions=[],
            next_action={"action": "clarify_material_gaps", "gaps": [gap_msg]},
        )
        sync_run_state_with_working_memory(project_id, "AWAITING_CLARIFICATION", actor="orchestrator", reason="Clarification required")
        clarify_stats = copy.deepcopy(empty_stats)
        clarify_stats["action_origin_counts"]["controller_policy"] = 1
        return {
            "project_id": project_id,
            "run_id": eff_run_id,
            "domain": domain,
            "status": "clarify",
            "final_cycle_phase": "clarify",
            "material_gaps": [gap_msg],
            "conflicts": [],
            "steps_executed": [],
            "native_worker_lease_ids": [],
            "tool_selection_stats": clarify_stats,
        }

    ensure_deliberate_task_contracts(project_id, run_id=eff_run_id)

    # Retrieve non-revoked verified procedures for provenance & model-preference guidance (DELIB-012)
    reused_procedures: List[Dict[str, Any]] = []
    seen_proc_ids: set[str] = set()
    for p_dom in dict.fromkeys([domain, *(component_domains or [])]):
        for proc in query_verified_procedures(p_dom):
            pid_str = str(proc["id"])
            if pid_str not in seen_proc_ids:
                seen_proc_ids.add(pid_str)
                reused_procedures.append(proc)
    reused_procedure_ids = [str(p["id"]) for p in reused_procedures]

    steps_executed: List[Dict[str, Any]] = []
    native_leases: List[str] = []
    repair_events: List[Dict[str, Any]] = []
    decision_summaries: List[str] = []
    if reused_procedure_ids:
        decision_summaries.append(f"[procedure_reuse | domain={domain}] Reused verified procedure(s): {', '.join(reused_procedure_ids[:3])}")
    tool_selection_stats: Dict[str, Any] = copy.deepcopy(empty_stats)
    previous_action_signatures: Dict[str, int] = {}
    prior_mem_state = context_manager.get_project_memory_state(project_id) or {}
    for fa in (prior_mem_state.get("failed_approaches") or []):
        if isinstance(fa, dict) and fa.get("action_signature"):
            sig_k = str(fa["action_signature"])
            previous_action_signatures[sig_k] = max(previous_action_signatures.get(sig_k, 0), int(fa.get("attempt_count") or 1))

    for step_idx in range(max(1, int(max_steps))):
        if wm.is_project_dispatch_stopped(project_id):
            break

        if eff_run_id:
            budget_ok, budget_reason = telemetry.check_budget(eff_run_id, will_add_task=True, will_add_inference=False)
            if not budget_ok:
                context_manager.save_project_memory_state(
                    project_id,
                    run_id=eff_run_id,
                    current_cycle_phase="blocked",
                    escalation_step=7,
                    next_action={"action": "halt_budget_exhausted", "reason": budget_reason},
                )
                tool_selection_stats["action_origin_counts"]["controller_policy"] += 1
                steps_executed.append({
                    "status": "blocked",
                    "error_class": "budget_exhausted",
                    "reason": budget_reason,
                    "action_origin": "controller_policy",
                    "proposal_validity": True,
                    "action_appropriateness": True,
                    "execution_outcome": "not_executed",
                    "task_outcome": "blocked",
                })
                break

        if step_idx > 0:
            c_rev = get_db_connection()
            try:
                live_rev_row = c_rev.execute(
                    "SELECT COALESCE(MAX(revision_number), 1) AS rev FROM project_requirement_revisions WHERE project_id = ?",
                    (project_id,),
                ).fetchone()
                live_rev = int(live_rev_row["rev"] or 1)
            finally:
                c_rev.close()
            if live_rev != int(ledger.revision_number):
                ledger = intake_mod.load_durable_requirement_ledger(project_id)

        eligible_tcs, contracts = list_eligible_runnable_contracts(
            wm.list_task_contracts(project_id),
            domain_inputs=domain_inputs,
        )
        next_tc = eligible_tcs[0] if eligible_tcs else None
        if not next_tc:
            break

        model_selected_override: Optional[Dict[str, Any]] = None
        if enable_model_action_selection and use_live_worker and eligible_tcs:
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
            inf_sel = execute_native_worker_inference(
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
                # Identify target contract if model named one of the eligible task_keys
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
                    next_tc = cand_tc
                    model_selected_override = parsed_prop

        tkey = next_tc["task_key"]
        if int(next_tc["bound_requirement_revision"]) != int(ledger.revision_number) or next_tc["status"] == "stale":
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
            next_tc = wm.get_task_contract(project_id, tkey) or next_tc
            contracts[tkey] = next_tc

        raw_val_args = dict(next_tc.get("validated_arguments") or {})
        action_origin = str(raw_val_args.pop("action_origin", "template") or "template")
        raw_val_args.pop("rebind_scope", None)
        if model_selected_override is not None:
            action_origin = "model_proposal"
            if model_selected_override.get("validated_arguments"):
                raw_val_args.update(model_selected_override["validated_arguments"])
        if action_origin not in tool_selection_stats["action_origin_counts"]:
            action_origin = "template"
        tool_selection_stats["action_origin_counts"][action_origin] += 1
        if next_tc.get("selected_tool") == "search_and_retrieve_sources" and raw_val_args and "project_id" not in raw_val_args:
            raw_val_args["project_id"] = project_id

        proposed_action = {
            "selected_tool": (model_selected_override or {}).get("selected_tool") or next_tc.get("selected_tool"),
            "arguments": raw_val_args,
            "action_origin": action_origin,
            "decision_summary": (
                (model_selected_override or {}).get("decision_summary")
                or f"Execute contract '{tkey}' via tool '{next_tc.get('selected_tool')}' (origin={action_origin}) under revision {ledger.revision_number}."
            ),
        }
        tool_selection_stats["total_proposals"] += 1
        val_gate = validate_proposed_action(
            project_id,
            next_tc,
            proposed_action,
            current_requirement_revision=ledger.revision_number,
            all_contracts_by_key=contracts,
            dispatch_already_checked=True,
        )
        if not val_gate["valid"]:
            tool_selection_stats["rejected_proposals"] += 1
            wm.record_epistemic_item(
                project_id,
                epistemic_category="verification_failure",
                statement=f"Controller rejected invalid action proposal for '{tkey}': {val_gate['reason']}",
                verification_status="blocked",
                run_id=eff_run_id,
                task_key=tkey,
                qualifiers=val_gate,
            )
            with db_transaction() as c:
                c.execute(
                    "UPDATE project_task_contracts SET status = 'blocked', blocker_conditions_json = ?, updated_at = ? WHERE project_id = ? AND task_key = ?",
                    (jdump([val_gate["reason"]]), now_iso(), project_id, tkey),
                )
            steps_executed.append({
                "task_key": tkey,
                "status": "blocked",
                "error_class": val_gate["error_class"],
                "reason": val_gate["reason"],
                "action_origin": action_origin,
                "proposal_validity": False,
                "action_appropriateness": False,
                "execution_outcome": "not_executed",
                "task_outcome": "blocked",
            })
            break

        tool_selection_stats["valid_proposals"] += 1
        tool_selection_stats["valid_selections"] += 1
        op_summary = summarize_operational_decision(
            task_key=tkey,
            selected_tool=val_gate["selected_tool"],
            verification_method=val_gate["verification_method"],
            rationale=proposed_action["decision_summary"],
            escalation_step=int(next_tc.get("escalation_step") or 1),
        )
        decision_summaries.append(op_summary)

        ev_bind = str(domain_inputs.get("evidence_binding_digest") or "")[:16]
        sig = f"{tkey}:{val_gate['selected_tool']}:rev{ledger.revision_number}:ev{ev_bind}"
        previous_action_signatures[sig] = previous_action_signatures.get(sig, 0) + 1
        max_sig_attempts = int(next_tc.get("max_attempts") or next_tc.get("max_retries") or 3)
        if previous_action_signatures[sig] > max_sig_attempts:
            with db_transaction() as c:
                c.execute(
                    "UPDATE project_task_contracts SET status = 'blocked', blocker_conditions_json = ?, updated_at = ? WHERE project_id = ? AND task_key = ?",
                    (jdump([f"Repeated unproductive action signature '{sig}' exceeded {max_sig_attempts} attempts"]), now_iso(), project_id, tkey),
                )
            repair_events.append({"action_signature": sig, "attempt_count": previous_action_signatures[sig], "error_class": "repeated_unproductive_action"})
            context_manager.save_project_memory_state(
                project_id,
                run_id=eff_run_id,
                current_cycle_phase="blocked",
                escalation_step=7,
                failed_approaches=repair_events,
                next_action={"action": "halt_repeated_unproductive_action", "signature": sig},
            )
            steps_executed.append({
                "task_key": tkey,
                "status": "blocked",
                "error_class": "repeated_unproductive_action",
                "action_origin": "controller_policy",
                "proposal_validity": True,
                "action_appropriateness": False,
                "execution_outcome": "not_executed",
                "task_outcome": "blocked",
            })
            break

        verifier_id = str(next_tc.get("verifier_id") or "")
        step_ctx = ExecutionStepContext(
            project_id=project_id,
            run_id=eff_run_id,
            domain=domain,
            ledger=ledger,
            next_tc=next_tc,
            tkey=tkey,
            verifier_id=verifier_id,
            verifier_fn=REGISTERED_CONTROLLER_VERIFIERS.get(verifier_id),
            val_gate=val_gate,
            raw_val_args=raw_val_args,
            action_origin=action_origin,
            op_summary=op_summary,
            active_constraints=extract_constraints_from_ledger(ledger),
            domain_inputs=domain_inputs,
            use_live_worker=use_live_worker,
            preferred_model=preferred_model,
            worker_poll_step=worker_poll_step,
            simulate_first_attempt_defect=simulate_first_attempt_defect,
            injected_first_attempt_candidate=injected_first_attempt_candidate,
            steps_executed=steps_executed,
            native_leases=native_leases,
            repair_events=repair_events,
            tool_selection_stats=tool_selection_stats,
            worker_inference_fn=execute_native_worker_inference,
        )
        directive = dispatch_verified_contract_step(step_ctx)
        if action_origin == "model_proposal" and steps_executed:
            last_step = steps_executed[-1]
            if last_step.get("task_key") == tkey:
                app_eval = evaluate_next_action_appropriateness(
                    {
                        "domain": domain,
                        "expected_contract_tools": [str(ec.get("selected_tool")) for ec in eligible_tcs],
                    },
                    {
                        "selected_tool": val_gate["selected_tool"],
                        "arguments": raw_val_args,
                        "action_origin": "model_proposal",
                        "execution_outcome": last_step.get("execution_outcome", "succeeded"),
                        "task_outcome": last_step.get("task_outcome", last_step.get("status", "verified")),
                    },
                )
                if isinstance(app_eval.get("action_appropriateness"), bool):
                    last_step["action_appropriateness"] = app_eval["action_appropriateness"]
        domain_inputs = step_ctx.domain_inputs
        if directive == "retry_cycle":
            continue
        if directive == "halt":
            break

    integ = wm.verify_project_task_integration(project_id)
    all_tcs = wm.list_task_contracts(project_id)
    t2_summary_final = ((wm.get_task_contract(project_id, "t2_propose_and_verify_patch") or {}).get("output_summary") or {}) if domain == "repository_bugfix" else None

    outcome = decide_deliberate_outcome(
        domain=domain,
        all_tcs=all_tcs,
        integ=integ,
        steps_executed=steps_executed,
        eff_holdout=domain_inputs["holdout_test_dir"],
        t2_repo_summary=t2_summary_final,
        dispatch_stopped=wm.is_project_dispatch_stopped(project_id),
    )
    final_phase = outcome["final_cycle_phase"]
    verification_scope = outcome["verification_scope"]
    establishes_protected_acceptance = outcome["establishes_protected_acceptance"]

    if final_phase == "verify" and verification_scope == "public_diagnostics_passed":
        context_manager.save_project_memory_state(
            project_id,
            run_id=eff_run_id,
            current_cycle_phase="verify",
            escalation_step=4 if not repair_events else 5,
            failed_approaches=repair_events,
            next_action={
                "action": "diagnostic_report_published",
                "status": "public_diagnostics_passed",
                "establishes_protected_acceptance": False,
            },
        )
    elif final_phase == "completed":
        context_manager.save_project_memory_state(
            project_id,
            run_id=eff_run_id,
            current_cycle_phase="completed",
            escalation_step=4 if not repair_events else 5,
            failed_approaches=repair_events,
            next_action={"action": "delivered", "status": verification_scope},
        )
        if outcome["should_record_learning"]:
            record_procedure_outcome(
                task_category=domain,
                procedure_key=f"{domain}:rev{ledger.revision_number}",
                outcome_status="verified_success",
                procedure_summary=f"Completed {len(all_tcs)} verified contracts in domain '{domain}'.",
                project_id=project_id,
                model_id=preferred_model,
                evidence_run_id=eff_run_id,
                verification_digest=domain_inputs.get("evidence_binding_digest", ""),
            )
    elif final_phase == "execute":
        pending_keys = [tc["task_key"] for tc in all_tcs if tc["status"] in ("pending", "ready", "stale")]
        context_manager.save_project_memory_state(
            project_id,
            run_id=eff_run_id,
            current_cycle_phase="execute",
            failed_approaches=repair_events,
            next_action={"action": "continue_execution", "remaining_tasks": pending_keys},
        )

    finalize_tool_selection_stats(tool_selection_stats, steps_executed)

    target_run_state = {
        "completed": "COMPLETED",
        "blocked": "BLOCKED",
        "clarify": "AWAITING_CLARIFICATION",
        "execute": "RUNNING",
        "verify": "RUNNING",
    }.get(final_phase)
    if target_run_state:
        sync_run_state_with_working_memory(
            project_id,
            target_run_state,
            actor="orchestrator",
            reason=f"Deliberate coordinator cycle reached phase '{final_phase}'",
        )

    return {
        "project_id": project_id,
        "run_id": eff_run_id,
        "domain": domain,
        "requirement_revision": ledger.revision_number,
        "final_cycle_phase": final_phase,
        "verification_scope": verification_scope,
        "establishes_protected_acceptance": establishes_protected_acceptance,
        "steps_executed": steps_executed,
        "native_worker_lease_ids": native_leases,
        "repair_events": repair_events,
        "reused_procedure_ids": reused_procedure_ids,
        "decision_summaries": decision_summaries,
        "tool_selection_stats": tool_selection_stats,
        "integration_check": integ,
    }
