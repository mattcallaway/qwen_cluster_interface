"""Domain Execution Handlers Package for `deliberate_loop` (DELIB-011).

Separates domain-specific tool invocation, evidence packaging, repair loops, and checkpoint
publication from the central `advance_deliberate_project` coordinator while preserving
identical step records, receipts, and monkeypatch seams.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, List, Optional, Set

from app.database import db_transaction
from app.services.orchestration import context_manager, intake as intake_mod, tool_catalogue
from app.services.orchestration.common import jdump, now_iso


@dataclass
class ExecutionStepContext:
    project_id: str
    run_id: Optional[str]
    domain: str
    ledger: intake_mod.DurableRequirementLedger
    next_tc: Dict[str, Any]
    tkey: str
    verifier_id: str
    verifier_fn: Optional[Callable[[Dict[str, Any], Dict[str, Any], Dict[str, Any]], Dict[str, Any]]]
    val_gate: Dict[str, Any]
    raw_val_args: Dict[str, Any]
    action_origin: str
    op_summary: str
    active_constraints: Dict[str, Any]
    domain_inputs: Dict[str, Any]
    use_live_worker: bool
    preferred_model: str
    worker_poll_step: Optional[Callable[[str, str], None]]
    simulate_first_attempt_defect: bool
    injected_first_attempt_candidate: Optional[str]
    steps_executed: List[Dict[str, Any]]
    native_leases: List[str]
    repair_events: List[Dict[str, Any]]
    tool_selection_stats: Dict[str, Any]
    worker_inference_fn: Callable[..., Dict[str, Any]]
    procedural_guidance: Optional[Dict[str, Any]] = None
    s2_trial_options: Optional[Any] = None

    def invoke_tool(self, tool_id: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        self.tool_selection_stats["tool_invocations"] = int(self.tool_selection_stats.get("tool_invocations") or 0) + 1
        return tool_catalogue.GLOBAL_TOOL_CATALOGUE.execute_tool(tool_id, arguments)


def find_upstream_contract_by_verifier(
    project_id: str,
    current_tc: Dict[str, Any],
    target_verifier_id: str,
) -> Optional[Dict[str, Any]]:
    """Resolve an upstream contract by DAG ancestry (`depends_on_task_keys`) and `verifier_id` (DELIB-015 / C1)."""
    from app.services.orchestration import working_memory as wm

    all_tcs = wm.list_task_contracts(project_id)
    by_key = {str(tc["task_key"]): tc for tc in all_tcs}

    queue: List[str] = list(current_tc.get("depends_on_task_keys") or [])
    visited: Set[str] = set()
    while queue:
        dep_key = str(queue.pop(0))
        if dep_key in visited:
            continue
        visited.add(dep_key)
        cand = by_key.get(dep_key)
        if cand is None:
            continue
        if str(cand.get("verifier_id") or "") == target_verifier_id:
            return cand
        for parent_k in (cand.get("depends_on_task_keys") or []):
            if str(parent_k) not in visited:
                queue.append(str(parent_k))

    # Legacy fallback when contracts were registered without explicit dependency edges
    for tc in reversed(all_tcs):
        if tc.get("task_key") != current_tc.get("task_key") and str(tc.get("verifier_id") or "") == target_verifier_id:
            return tc
    return None


def find_ancestor_chain_keys_by_verifiers(
    project_id: str,
    current_tc: Dict[str, Any],
    verifier_ids: Iterable[str],
) -> List[str]:
    """Return task keys of `current_tc` and any upstream contracts matching `verifier_ids`."""
    target_set = {str(v) for v in verifier_ids}
    keys: List[str] = []
    cur_key = str(current_tc.get("task_key") or "")
    if cur_key and str(current_tc.get("verifier_id") or "") in target_set:
        keys.append(cur_key)
    for vid in target_set:
        anc = find_upstream_contract_by_verifier(project_id, current_tc, vid)
        if anc and str(anc["task_key"]) not in keys:
            keys.append(str(anc["task_key"]))
    return keys


def delivery_step(
    tkey: str,
    result: Dict[str, Any],
    val_gate: Dict[str, Any],
    action_origin: str,
) -> Dict[str, Any]:
    """Keep tool execution and the checkpoint verdict separate."""
    return {
        "task_key": tkey,
        "status": result["task_status"],
        "artifact_id": result["published_artifact_id"],
        "selected_tool": val_gate["selected_tool"],
        "action_origin": action_origin,
        "proposal_validity": True,
        "action_appropriateness": "unmeasured" if action_origin == "template" else True,
        "execution_outcome": "succeeded",
        "task_outcome": result["task_status"],
    }


def persist_domain_input_blocker(
    ctx: ExecutionStepContext,
    *,
    input_kind: str,
    error_class: str,
    reason: str,
    execution_outcome: str = "not_executed",
) -> None:
    """Persist a resumable missing/malformed domain-input blocker on the contract and working-memory state."""
    with db_transaction() as c:
        c.execute(
            "UPDATE project_task_contracts SET status = 'blocked', blocker_conditions_json = ?, updated_at = ? WHERE project_id = ? AND task_key = ?",
            (jdump([f"awaiting_domain_input:{input_kind}", reason]), now_iso(), ctx.project_id, ctx.tkey),
        )
    context_manager.save_project_memory_state(
        ctx.project_id,
        run_id=ctx.run_id,
        current_cycle_phase="blocked",
        escalation_step=3,
        unresolved_questions=[reason],
        next_action={"action": "await_domain_input", "input_kind": input_kind, "task_key": ctx.tkey},
    )
    is_policy = execution_outcome == "not_executed"
    step_rec: Dict[str, Any] = {
        "task_key": ctx.tkey,
        "status": "blocked",
        "error_class": error_class,
        "reason": reason,
        "action_origin": "controller_policy" if is_policy else ctx.action_origin,
        "proposal_validity": True,
        "action_appropriateness": True if is_policy else ("unmeasured" if ctx.action_origin == "template" else True),
        "execution_outcome": execution_outcome,
        "task_outcome": "blocked",
    }
    if not is_policy:
        step_rec["selected_tool"] = ctx.val_gate["selected_tool"]
    ctx.steps_executed.append(step_rec)


def dispatch_verified_contract_step(ctx: ExecutionStepContext) -> str:
    """Dispatch `ctx` to the domain handler matching `ctx.verifier_id`.

    Returns:
      - `"continue"` when step executed normally (verified or transitioned to next runnable contract)
      - `"retry_cycle"` when pre-publication consistency invalidated stale upstream contracts
      - `"halt"` when execution encountered a blocker requiring coordinator loop break
    """
    from app.services.orchestration.execution_handlers.repository_workflow import handle_repository_step
    from app.services.orchestration.execution_handlers.simple_domains import handle_simple_domain_step
    from app.services.orchestration.execution_handlers.supplier_workflow import handle_supplier_step

    vid = ctx.verifier_id
    if vid in (
        "verifier:quote_reconciliation_v1",
        "verifier:option_constraint_comparison_v1",
        "verifier:grounded_recommendation_memo_v1",
    ):
        return handle_supplier_step(ctx)

    if vid in (
        "verifier:repo_inspection_and_reproduction_v1",
        "verifier:protected_repo_bugfix_v1",
        "verifier:repo_change_summary_v1",
    ):
        return handle_repository_step(ctx)

    if vid in (
        "verifier:financial_reconciliation_v1",
        "verifier:structured_data_analysis_v1",
        "verifier:research_synthesis_v1",
        "verifier:web_app_verification_v1",
    ):
        return handle_simple_domain_step(ctx)

    ctx.steps_executed.append({
        "task_key": ctx.tkey,
        "status": "blocked",
        "error_class": "unregistered_verifier",
        "reason": f"Verifier '{vid}' is not registered in REGISTERED_CONTROLLER_VERIFIERS.",
        "action_origin": ctx.action_origin,
        "proposal_validity": False,
        "action_appropriateness": False,
        "execution_outcome": "not_executed",
        "task_outcome": "blocked",
    })
    return "halt"
