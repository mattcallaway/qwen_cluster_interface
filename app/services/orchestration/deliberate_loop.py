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
    prepare_step_action_proposal,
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
    persist_clarification_turn_and_build_response,
    persist_deliberate_outcome_and_sync,
    record_coordinator_step_block,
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
    validate_iso_as_of_date,
)
from app.services.orchestration.execution_handlers import (
    ExecutionStepContext,
    delivery_step as _delivery_step,
    dispatch_verified_contract_step,
)
from app.services.orchestration.procedure_learning import (
    build_procedure_learning_telemetry,
    compute_completion_identity,
    evaluate_procedural_experience_for_execution,
    prepare_procedural_execution_guidance,
    query_failure_patterns,
    query_verified_procedures,
    record_procedure_outcome,
    reinstate_procedure_outcome,
    resolve_execution_backed_attribution,
    resolve_initial_procedural_categories,
    revoke_procedure_outcome,
    select_runnable_contracts_with_procedural_ordering,
    summarize_verified_model_attribution,
)
from app.services.orchestration.repair_policy import (
    ESCALATION_LADDER,
    build_repository_repair_prompt,
    build_sanitized_repair_feedback,
    extract_python_code_from_model_response,
    strip_private_chain_of_thought,
    summarize_operational_decision,
)
from app.services.orchestration.skill_registry import (
    SkillRegistry,
    build_skill_shadow_telemetry_summary,
    evaluate_coordinator_step_shadow_skill,
    normalize_s1_skills_mode,
)
from app.services.orchestration.task_selection import (
    attempt_adaptive_dynamic_planning,
    attempt_adaptive_mid_project_replan,
    ensure_deliberate_task_contracts,
    finalize_tool_selection_stats,
    find_uncovered_active_requirements,
    list_eligible_runnable_contracts,
    make_empty_tool_selection_stats,
    maybe_apply_mid_project_replan,
    propose_validated_dynamic_contracts,
    rebind_contract_to_ledger_revision,
    score_eligible_contract,
    select_contract_with_optional_model_override,
    select_next_runnable_contract,
    validate_and_apply_mid_project_replan,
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
    if any(x is not None for x in (quotes_data, workspace_path, holdout_test_dir, as_of_date)):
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
    as_of_date: Optional[str] = None,
    worker_poll_step: Optional[Callable[[str, str], None]] = None,
    simulate_first_attempt_defect: bool = False,
    injected_first_attempt_candidate: Optional[str] = None,
    enable_adaptive_planning: bool = False,
    enable_model_action_selection: bool = False,
    enable_procedure_learning: bool = True,
    skills_mode: Optional[str] = None,
    skill_registry: Optional[SkillRegistry] = None,
    s2_trial_options: Optional[Any] = None,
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
            enable_procedure_learning=enable_procedure_learning,
            skills_mode=skills_mode,
            skill_registry=skill_registry,
            s2_trial_options=s2_trial_options,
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
    as_of_date: Optional[str] = None,
    worker_poll_step: Optional[Callable[[str, str], None]] = None,
    simulate_first_attempt_defect: bool = False,
    injected_first_attempt_candidate: Optional[str] = None,
    enable_adaptive_planning: bool = False,
    enable_model_action_selection: bool = False,
    enable_procedure_learning: bool = True,
    skills_mode: Optional[str] = None,
    skill_registry: Optional[SkillRegistry] = None,
    s2_trial_options: Optional[Any] = None,
) -> Dict[str, Any]:
    from app.services.orchestration import working_memory as wm

    effective_skills_mode = normalize_s1_skills_mode(skills_mode)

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
        return persist_clarification_turn_and_build_response(
            project_id,
            eff_run_id=eff_run_id,
            empty_stats=empty_stats,
            material_gaps=conflict_info["material_gaps"],
            conflicts=conflict_info["conflicts"],
        )

    domain_inputs = _load_project_domain_inputs(
        project_id, quotes_data=quotes_data, workspace_path=workspace_path,
        holdout_test_dir=holdout_test_dir, as_of_date=as_of_date,
    )
    domain, component_domains = resolve_project_domains(project_id, ledger=ledger)
    existing_contracts = wm.list_task_contracts(project_id)

    proc_guidance = evaluate_procedural_experience_for_execution(
        candidate_categories=resolve_initial_procedural_categories(
            domain, component_domains, enable_adaptive_planning=enable_adaptive_planning
        ),
        enable_procedure_learning=enable_procedure_learning,
    )
    if domain == "awaiting_clarification" and not existing_contracts and enable_adaptive_planning and use_live_worker:
        dyn_contracts = attempt_adaptive_dynamic_planning(
            project_id, eff_run_id=eff_run_id, ledger=ledger, preferred_model=preferred_model,
            worker_poll_step=worker_poll_step, worker_inference_fn=execute_native_worker_inference,
            procedural_guidance=proc_guidance,
        )
        if dyn_contracts:
            existing_contracts = dyn_contracts
            domain, component_domains = resolve_project_domains(project_id, ledger=ledger)

    if domain == "awaiting_clarification" and not existing_contracts:
        gap_msg: Optional[str] = "Request domain or concrete task deliverables are underspecified; please clarify your target workflow or attach structured source inputs."
    elif ("supplier_option_evaluation" in (component_domains or [domain])) and not domain_inputs["quotes"]:
        gap_msg = "Supplier option evaluation requires user-supplied supplier quote records (`quotes`) or source artifacts."
    else:
        gap_msg = None

    if gap_msg is not None:
        return persist_clarification_turn_and_build_response(
            project_id,
            eff_run_id=eff_run_id,
            empty_stats=empty_stats,
            material_gaps=[gap_msg],
            conflicts=[],
            domain=domain,
            include_extended_keys=True,
        )

    ensure_deliberate_task_contracts(project_id, run_id=eff_run_id)
    proc_guidance, effective_preferred_model, reused_procedure_ids, decision_summaries = (
        prepare_procedural_execution_guidance(
            domain=domain, component_domains=component_domains,
            enable_procedure_learning=enable_procedure_learning, use_live_worker=use_live_worker,
            preferred_model=preferred_model, select_model_fn=select_model_for_role,
            prior_applied_events=list(proc_guidance.get("applied_events") or []),
            allow_model_escalation=(s2_trial_options is None),
        )
    )

    steps_executed: List[Dict[str, Any]] = []
    native_leases: List[str] = []
    repair_events: List[Dict[str, Any]] = []
    adaptive_replan_events: List[Dict[str, Any]] = []
    skill_shadow_evaluations: List[Dict[str, Any]] = []
    replan_attempts_used = 0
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
                tool_selection_stats["action_origin_counts"]["controller_policy"] += 1
                record_coordinator_step_block(
                    project_id,
                    eff_run_id=eff_run_id,
                    error_class="budget_exhausted",
                    reason=budget_reason,
                    action_origin="controller_policy",
                    proposal_validity=True,
                    action_appropriateness=True,
                    steps_executed=steps_executed,
                    next_action={"action": "halt_budget_exhausted", "reason": budget_reason},
                )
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

        current_tcs_snapshot = wm.list_task_contracts(project_id)
        eligible_tcs, contracts = select_runnable_contracts_with_procedural_ordering(
            current_tcs_snapshot,
            domain_inputs=domain_inputs,
            proc_guidance=proc_guidance,
            enable_procedure_learning=enable_procedure_learning,
            list_eligible_fn=list_eligible_runnable_contracts,
        )
        next_tc = eligible_tcs[0] if eligible_tcs else None
        if not next_tc:
            replanned_ok, replan_attempts_used = maybe_apply_mid_project_replan(
                project_id,
                domain=domain,
                eff_run_id=eff_run_id,
                ledger=ledger,
                domain_inputs=domain_inputs,
                current_tcs_snapshot=current_tcs_snapshot,
                enable_adaptive_planning=enable_adaptive_planning,
                use_live_worker=use_live_worker,
                replan_attempts_used=replan_attempts_used,
                preferred_model=effective_preferred_model,
                worker_poll_step=worker_poll_step,
                worker_inference_fn=execute_native_worker_inference,
                native_leases=native_leases,
                procedural_guidance=proc_guidance,
                adaptive_replan_events=adaptive_replan_events,
                steps_executed=steps_executed,
                decision_summaries=decision_summaries,
            )
            if replanned_ok:
                domain, component_domains = resolve_project_domains(project_id, ledger=ledger)
                continue
            break

        model_selected_override: Optional[Dict[str, Any]] = None
        if enable_model_action_selection and use_live_worker and eligible_tcs:
            next_tc, model_selected_override = select_contract_with_optional_model_override(
                project_id,
                eff_run_id=eff_run_id,
                eligible_tcs=eligible_tcs,
                contracts=contracts,
                ledger=ledger,
                preferred_model=effective_preferred_model,
                worker_poll_step=worker_poll_step,
                worker_inference_fn=execute_native_worker_inference,
                native_leases=native_leases,
            )

        next_tc = rebind_contract_to_ledger_revision(
            project_id, eff_run_id=eff_run_id, next_tc=next_tc, contracts=contracts, ledger=ledger,
        )
        tkey = next_tc["task_key"]

        action_origin, raw_val_args, proposed_action = prepare_step_action_proposal(
            project_id, next_tc, revision_number=ledger.revision_number,
            model_selected_override=model_selected_override, tool_selection_stats=tool_selection_stats,
        )
        val_gate = validate_proposed_action(
            project_id, next_tc, proposed_action, current_requirement_revision=ledger.revision_number,
            all_contracts_by_key=contracts, dispatch_already_checked=True,
        )
        if not val_gate["valid"]:
            tool_selection_stats["rejected_proposals"] += 1
            record_coordinator_step_block(
                project_id,
                eff_run_id=eff_run_id,
                tkey=tkey,
                error_class=val_gate["error_class"],
                reason=val_gate["reason"],
                action_origin=action_origin,
                proposal_validity=False,
                action_appropriateness=False,
                steps_executed=steps_executed,
                update_contract=True,
                epistemic_qualifiers=val_gate,
            )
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
            loop_reason = f"Repeated unproductive action signature '{sig}' exceeded {max_sig_attempts} attempts"
            repair_events.append({"action_signature": sig, "attempt_count": previous_action_signatures[sig], "error_class": "repeated_unproductive_action"})
            record_coordinator_step_block(
                project_id,
                eff_run_id=eff_run_id,
                tkey=tkey,
                error_class="repeated_unproductive_action",
                reason=loop_reason,
                action_origin="controller_policy",
                proposal_validity=True,
                action_appropriateness=False,
                steps_executed=steps_executed,
                update_contract=True,
                failed_approaches=repair_events,
                next_action={"action": "halt_repeated_unproductive_action", "signature": sig},
            )
            break

        evaluate_coordinator_step_shadow_skill(
            project_id, skills_mode=effective_skills_mode, contract=next_tc, ledger=ledger,
            domain=domain, domain_inputs=domain_inputs, all_contracts=current_tcs_snapshot,
            repair_events=repair_events, preferred_model=effective_preferred_model,
            registry=skill_registry, evaluations_out=skill_shadow_evaluations,
        )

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
            preferred_model=effective_preferred_model,
            worker_poll_step=worker_poll_step,
            simulate_first_attempt_defect=simulate_first_attempt_defect,
            injected_first_attempt_candidate=injected_first_attempt_candidate,
            steps_executed=steps_executed,
            native_leases=native_leases,
            repair_events=repair_events,
            tool_selection_stats=tool_selection_stats,
            worker_inference_fn=execute_native_worker_inference,
            procedural_guidance=proc_guidance,
            s2_trial_options=s2_trial_options,
        )
        directive = dispatch_verified_contract_step(step_ctx)
        if action_origin == "model_proposal" and steps_executed and steps_executed[-1].get("task_key") == tkey:
            last_step = steps_executed[-1]
            app_eval = evaluate_next_action_appropriateness(
                {"domain": domain, "expected_contract_tools": [str(ec.get("selected_tool")) for ec in eligible_tcs]},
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
            last_err_cls = str((steps_executed[-1].get("error_class") if steps_executed else "") or "")
            replanned_ok, replan_attempts_used = maybe_apply_mid_project_replan(
                project_id,
                domain=domain,
                eff_run_id=eff_run_id,
                ledger=ledger,
                domain_inputs=domain_inputs,
                current_tcs_snapshot=wm.list_task_contracts(project_id),
                enable_adaptive_planning=enable_adaptive_planning,
                use_live_worker=use_live_worker,
                replan_attempts_used=replan_attempts_used,
                preferred_model=effective_preferred_model,
                worker_poll_step=worker_poll_step,
                worker_inference_fn=execute_native_worker_inference,
                native_leases=native_leases,
                procedural_guidance=proc_guidance,
                adaptive_replan_events=adaptive_replan_events,
                steps_executed=steps_executed,
                decision_summaries=decision_summaries,
                last_error_class=last_err_cls,
            )
            if replanned_ok:
                domain, component_domains = resolve_project_domains(project_id, ledger=ledger)
                continue
            break

    integ = wm.verify_project_task_integration(project_id)
    all_tcs = wm.list_task_contracts(project_id)
    repo_patch_tcs = [tc for tc in all_tcs if str(tc.get("verifier_id") or "") == "verifier:protected_repo_bugfix_v1"]
    t2_summary_final = ((repo_patch_tcs[-1].get("output_summary") or {}) if repo_patch_tcs else None)

    outcome = decide_deliberate_outcome(
        domain=domain,
        all_tcs=all_tcs,
        integ=integ,
        steps_executed=steps_executed,
        eff_holdout=domain_inputs["holdout_test_dir"],
        t2_repo_summary=t2_summary_final,
        dispatch_stopped=wm.is_project_dispatch_stopped(project_id),
    )
    eff_outcome = outcome if enable_procedure_learning else {**outcome, "should_record_learning": False}
    persist_deliberate_outcome_and_sync(
        project_id,
        eff_run_id=eff_run_id,
        domain=domain,
        revision_number=ledger.revision_number,
        outcome=eff_outcome,
        all_tcs=all_tcs,
        repair_events=repair_events,
        preferred_model=preferred_model,
        evidence_binding_digest=domain_inputs.get("evidence_binding_digest", ""),
        input_revisions=domain_inputs.get("input_revisions") or {},
        input_digests=domain_inputs.get("input_digests") or {},
    )
    finalize_tool_selection_stats(tool_selection_stats, steps_executed)
    procedure_learning_telemetry = build_procedure_learning_telemetry(
        proc_guidance,
        enable_procedure_learning=enable_procedure_learning,
        establishes_protected_acceptance=outcome["establishes_protected_acceptance"],
    )

    return {
        "project_id": project_id,
        "run_id": eff_run_id,
        "domain": domain,
        "requirement_revision": ledger.revision_number,
        "final_cycle_phase": outcome["final_cycle_phase"],
        "verification_scope": outcome["verification_scope"],
        "establishes_protected_acceptance": outcome["establishes_protected_acceptance"],
        "open_obligations": outcome.get("open_obligations", []),
        "steps_executed": steps_executed,
        "native_worker_lease_ids": native_leases,
        "repair_events": repair_events,
        "adaptive_replan_events": adaptive_replan_events,
        "reused_procedure_ids": reused_procedure_ids,
        "procedure_learning_telemetry": procedure_learning_telemetry,
        "skill_shadow_telemetry": build_skill_shadow_telemetry_summary(effective_skills_mode, skill_shadow_evaluations),
        "decision_summaries": decision_summaries,
        "tool_selection_stats": tool_selection_stats,
        "integration_check": integ,
    }
