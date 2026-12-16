"""Supplier Option Evaluation 3-Stage Execution Handler (DELIB-011)."""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from app.database import db_transaction
from app.services.orchestration import (
    context_manager,
    intake as intake_mod,
    tool_catalogue,
    working_memory as wm,
)
from app.services.orchestration.common import jdump, now_iso
from app.services.orchestration.completion_policy import evaluate_recommendation_memo_grounding
from app.services.orchestration.evidence_context import load_active_domain_inputs
from app.services.orchestration.execution_handlers import (
    ExecutionStepContext,
    find_ancestor_chain_keys_by_verifiers,
    find_upstream_contract_by_verifier,
)
from app.services.orchestration.procedure_learning import record_procedure_outcome
from app.services.orchestration.repair_policy import (
    build_sanitized_repair_feedback,
    strip_private_chain_of_thought,
)


def handle_supplier_step(ctx: ExecutionStepContext) -> str:
    vid = ctx.verifier_id
    quotes = ctx.domain_inputs["quotes"]
    eff_as_of_date = ctx.domain_inputs["effective_as_of_date"]

    if vid == "verifier:quote_reconciliation_v1":
        tool_obs = ctx.invoke_tool(
            "resolve_quote_revisions",
            {"quotes": quotes, "as_of_date": eff_as_of_date},
        )
        quote_res = tool_obs["result"]
        quote_bytes = json.dumps(quote_res, indent=2, sort_keys=True).encode("utf-8")

        wm.record_epistemic_item(
            ctx.project_id,
            epistemic_category="source_observation",
            statement=f"Raw tool observation from resolve_quote_revisions: {len(quote_res['resolved_quotes'])} active quotes.",
            verification_status="observed",
            run_id=ctx.run_id,
            task_key=ctx.tkey,
            qualifiers={"decision_summary": ctx.op_summary, "producing_actor": "deterministic_tool"},
        )

        if len(quote_res.get("resolved_quotes") or {}) == 0:
            blocker_detail = (
                f"NO_ELIGIBLE_QUOTES: 0 active supplier quotes eligible as of {eff_as_of_date} "
                f"(future_excluded={len(quote_res.get('future_revisions_excluded') or [])}, "
                f"invalid_dates={len(quote_res.get('invalid_date_records') or [])})."
            )
            wm.execute_checkpointed_work_boundary(
                ctx.project_id,
                ctx.tkey,
                lambda _pkt: {
                    "epistemic_category": "verification_failure",
                    "verification_status": "blocked",
                    "statement": blocker_detail,
                    "publish_artifact": {
                        "filename": ctx.next_tc["expected_output"],
                        "content_bytes": quote_bytes,
                    },
                    "output_summary": {
                        "active_suppliers": 0,
                        "effective_as_of_date": eff_as_of_date,
                        "blocker": blocker_detail,
                        "decision_summary": ctx.op_summary,
                    },
                    "next_action": "supply_chronologically_eligible_quotes",
                },
            )
            with db_transaction() as c:
                c.execute(
                    "UPDATE project_task_contracts SET status = 'blocked', blocker_conditions_json = ?, updated_at = ? WHERE project_id = ? AND task_key = ?",
                    (jdump([blocker_detail]), now_iso(), ctx.project_id, ctx.tkey),
                )
            context_manager.save_project_memory_state(
                ctx.project_id,
                run_id=ctx.run_id,
                current_cycle_phase="blocked",
                escalation_step=7,
                next_action={"action": "supply_chronologically_eligible_quotes", "blocker": blocker_detail},
            )
            ctx.steps_executed.append({
                "task_key": ctx.tkey,
                "status": "blocked",
                "blocker": blocker_detail,
                "selected_tool": ctx.val_gate["selected_tool"],
                "action_origin": ctx.action_origin,
                "proposal_validity": True,
                "action_appropriateness": "unmeasured" if ctx.action_origin == "template" else True,
                "execution_outcome": "succeeded",
                "task_outcome": "blocked",
            })
            return "halt"

        res1 = wm.execute_checkpointed_work_boundary(
            ctx.project_id,
            ctx.tkey,
            lambda _pkt: {
                "epistemic_category": "source_observation",
                "statement": (
                    f"Resolved {len(quote_res['resolved_quotes'])} active supplier quotes and "
                    f"{len(quote_res['superseded_revisions'])} superseded/withdrawn quotes."
                ),
                "observation_payload": quote_res,
                "publish_artifact": {
                    "filename": ctx.next_tc["expected_output"],
                    "content_bytes": quote_bytes,
                },
                "output_summary": {
                    "active_suppliers": len(quote_res["resolved_quotes"]),
                    "superseded_or_withdrawn_count": len(quote_res["superseded_revisions"]),
                    "effective_as_of_date": eff_as_of_date,
                    "as_of_date_digest": ctx.domain_inputs["input_digests"].get("effective_as_of_date", ""),
                    "quotes_input_revision": ctx.domain_inputs["input_revisions"].get("raw_quotes", 1),
                    "quotes_input_digest": ctx.domain_inputs["input_digests"].get("raw_quotes", ""),
                    "decision_summary": ctx.op_summary,
                },
                "next_action": "execute_t2_evaluate_constraints",
            },
            verifier_fn=ctx.verifier_fn,
        )
        ctx.steps_executed.append({
            "task_key": ctx.tkey,
            "status": res1["task_status"],
            "artifact_id": res1["published_artifact_id"],
            "selected_tool": ctx.val_gate["selected_tool"],
            "action_origin": ctx.action_origin,
            "proposal_validity": True,
            "action_appropriateness": "unmeasured" if ctx.action_origin == "template" else True,
            "execution_outcome": "succeeded",
            "task_outcome": res1["task_status"],
        })
        return "continue"

    if vid == "verifier:option_constraint_comparison_v1":
        tool_obs = ctx.invoke_tool(
            "compare_options_against_constraints",
            {
                "options": quotes,
                "constraints": ctx.active_constraints,
                "quantity": int(ctx.active_constraints.get("quantity", 10)),
                "as_of_date": eff_as_of_date,
            },
        )
        cmp_res = tool_obs["result"]
        cmp_bytes = json.dumps(cmp_res, indent=2, sort_keys=True).encode("utf-8")

        if cmp_res["status"] == "blocked" or cmp_res["feasible_count"] == 0:
            wm.execute_checkpointed_work_boundary(
                ctx.project_id,
                ctx.tkey,
                lambda _pkt: {
                    "epistemic_category": "verification_failure",
                    "verification_status": "blocked",
                    "statement": f"All supplier options violated hard constraints under revision {ctx.ledger.revision_number}.",
                    "publish_artifact": {
                        "filename": ctx.next_tc["expected_output"],
                        "content_bytes": cmp_bytes,
                    },
                    "output_summary": {
                        "feasible_count": 0,
                        "recommended_supplier": None,
                        "blocker": cmp_res.get("blocker"),
                        "decision_summary": ctx.op_summary,
                    },
                    "next_action": "resolve_infeasible_constraints",
                },
            )
            with db_transaction() as c:
                c.execute(
                    "UPDATE project_task_contracts SET blocker_conditions_json = ? WHERE project_id = ? AND task_key = ?",
                    (jdump([json.dumps(cmp_res.get("blocker") or {})]), ctx.project_id, ctx.tkey),
                )
            context_manager.save_project_memory_state(
                ctx.project_id,
                run_id=ctx.run_id,
                current_cycle_phase="blocked",
                escalation_step=7,
                candidate_options=cmp_res["evaluated_options"],
                next_action={"action": "resolve_infeasible_constraints", "blocker": cmp_res.get("blocker")},
            )
            ctx.steps_executed.append({
                "task_key": ctx.tkey,
                "status": "blocked",
                "blocker": cmp_res.get("blocker"),
                "selected_tool": ctx.val_gate["selected_tool"],
                "action_origin": ctx.action_origin,
                "proposal_validity": True,
                "action_appropriateness": "unmeasured" if ctx.action_origin == "template" else True,
                "execution_outcome": "succeeded",
                "task_outcome": "blocked",
            })
            return "halt"

        rec_opt = cmp_res["recommended_option"]
        rec_id = rec_opt["option_id"]
        rec_cost = rec_opt["total_cost"]

        res2 = wm.execute_checkpointed_work_boundary(
            ctx.project_id,
            ctx.tkey,
            lambda _pkt: {
                "epistemic_category": "derived_result",
                "statement": (
                    f"Evaluated options under revision {ctx.ledger.revision_number}: "
                    f"recommended {rec_id} (Rev {rec_opt['revision']}) at ${rec_cost} ({rec_opt['delivery_days']} days)."
                ),
                "observation_payload": cmp_res,
                "publish_artifact": {
                    "filename": ctx.next_tc["expected_output"],
                    "content_bytes": cmp_bytes,
                },
                "output_summary": {
                    "recommended_supplier": rec_id,
                    "recommended_revision": rec_opt["revision"],
                    "total_cost": rec_cost,
                    "delivery_days": rec_opt["delivery_days"],
                    "feasible_count": cmp_res["feasible_count"],
                    "effective_as_of_date": eff_as_of_date,
                    "as_of_date_digest": ctx.domain_inputs["input_digests"].get("effective_as_of_date", ""),
                    "quotes_input_revision": ctx.domain_inputs["input_revisions"].get("raw_quotes", 1),
                    "quotes_input_digest": ctx.domain_inputs["input_digests"].get("raw_quotes", ""),
                    "comparison_snapshot": cmp_res,
                    "bound_requirement_revision": ctx.ledger.revision_number,
                    "decision_summary": ctx.op_summary,
                },
                "next_action": "execute_t3_synthesize_recommendation",
            },
            verifier_fn=ctx.verifier_fn,
        )
        ctx.steps_executed.append({
            "task_key": ctx.tkey,
            "status": res2["task_status"],
            "artifact_id": res2["published_artifact_id"],
            "recommended_supplier": rec_id,
            "total_cost": rec_cost,
            "selected_tool": ctx.val_gate["selected_tool"],
            "action_origin": ctx.action_origin,
            "proposal_validity": True,
            "action_appropriateness": "unmeasured" if ctx.action_origin == "template" else True,
            "execution_outcome": "succeeded",
            "task_outcome": res2["task_status"],
        })
        return "continue"

    # `verifier:grounded_recommendation_memo_v1`
    fresh_inputs = load_active_domain_inputs(ctx.project_id)
    ctx.domain_inputs = fresh_inputs
    quotes = fresh_inputs["quotes"]
    eff_as_of_date = fresh_inputs["effective_as_of_date"]

    t2_tc = find_upstream_contract_by_verifier(
        ctx.project_id, ctx.next_tc, "verifier:option_constraint_comparison_v1"
    )
    t2_out = (t2_tc or {}).get("output_summary") or {}
    active_q_dig = fresh_inputs["input_digests"].get("raw_quotes", "")
    t2_q_dig = str(t2_out.get("quotes_input_digest") or "")
    active_date_dig = fresh_inputs["input_digests"].get("effective_as_of_date", "")
    t2_date_dig = str(t2_out.get("as_of_date_digest") or "")
    if (active_q_dig and t2_q_dig and active_q_dig != t2_q_dig) or (
        active_date_dig and t2_date_dig and active_date_dig != t2_date_dig
    ):
        chain_keys = find_ancestor_chain_keys_by_verifiers(
            ctx.project_id,
            ctx.next_tc,
            (
                "verifier:quote_reconciliation_v1",
                "verifier:option_constraint_comparison_v1",
                "verifier:grounded_recommendation_memo_v1",
            ),
        )
        if chain_keys:
            placeholders = ",".join("?" for _ in chain_keys)
            with db_transaction() as c:
                c.execute(
                    f"UPDATE project_task_contracts SET status = 'stale', stale_reason = 'Quotes snapshot changed before memo publication', updated_at = ? WHERE project_id = ? AND task_key IN ({placeholders})",
                    [now_iso(), ctx.project_id, *chain_keys],
                )
        return "retry_cycle"

    expected_sup = str(t2_out.get("recommended_supplier") or "")
    expected_cost = str(t2_out.get("total_cost") or "")
    expected_rev = t2_out.get("recommended_revision", 2)

    # Reuse revision-fenced `comparison_snapshot` from verified t2 when revision and quotes digest match (DELIB-014)
    cached_cmp = t2_out.get("comparison_snapshot")
    if (
        isinstance(cached_cmp, dict)
        and int(t2_out.get("bound_requirement_revision") or 0) == int(ctx.ledger.revision_number)
        and (not active_q_dig or active_q_dig == t2_q_dig)
        and (not active_date_dig or not t2_date_dig or active_date_dig == t2_date_dig)
    ):
        cmp_res = cached_cmp
    else:
        cmp_res = tool_catalogue.compare_options_against_constraints(
            quotes,
            ctx.active_constraints,
            quantity=int(ctx.active_constraints.get("quantity", 10)),
            as_of_date=eff_as_of_date,
        )

    disqualified_ids = [
        opt["option_id"]
        for opt in cmp_res.get("evaluated_options", [])
        if not opt.get("feasible")
    ]
    all_option_costs = {
        str(opt.get("option_id")): str(opt.get("total_cost"))
        for opt in cmp_res.get("evaluated_options", [])
        if opt.get("option_id") is not None and opt.get("total_cost") is not None
    }
    raw_max_budget = (ctx.active_constraints or {}).get("max_budget")
    if raw_max_budget is None:
        raw_max_budget = (cmp_res.get("constraints_applied") or {}).get("max_budget")
    authoritative_comparison = {
        "expected_supplier": expected_sup,
        "expected_total_cost": expected_cost,
        "expected_revision": expected_rev,
        "disqualified_ids": disqualified_ids,
        "all_option_costs": all_option_costs,
        "max_budget": str(raw_max_budget) if raw_max_budget is not None else None,
    }

    def _check_memo_text(memo_text: str) -> List[Dict[str, Any]]:
        return evaluate_recommendation_memo_grounding(memo_text, authoritative_comparison)

    ai_memo = ""
    lease_used: Optional[str] = None
    accepted_worker_model: Optional[str] = None
    producing_actor = "deterministic_tool"

    if ctx.use_live_worker:
        base_instruction = (
            "Write a 2-sentence factual supplier recommendation memo using ONLY <evidence_data>. "
            "State the Winner supplier ID (SUP-...), exact USD total cost ($...), quote revision, delivery days, "
            "and why each other supplier option was not selected."
        )
        opt_lines: List[str] = []
        for opt in (cmp_res.get("evaluated_options") or []):
            oid = opt.get("option_id")
            rev = opt.get("revision")
            tcost = opt.get("total_cost")
            ddays = opt.get("delivery_days")
            feas = bool(opt.get("feasible"))
            viols = opt.get("hard_violations") or opt.get("hard_constraint_violations") or []
            status_note = "feasible" if feas else f"infeasible ({'; '.join(str(v) for v in viols)[:80]})"
            opt_lines.append(f"- {oid} rev {rev}: ${tcost}, {ddays}d, {status_note}")
        summary_text = (
            f"Winner: {expected_sup} (rev {expected_rev}, total=${expected_cost}, delivery={t2_out.get('delivery_days')}d)\n"
            + "\n".join(opt_lines)
        )
        evidence_inputs = {"t2_verified_summary": summary_text}
        for attempt in (1, 2):
            if attempt == 1 and ctx.simulate_first_attempt_defect:
                prompt_attempt = context_manager.build_inference_prompt(
                    instruction="Write one short sentence stating only how many supplier options were evaluated, omitting all supplier IDs and dollar amounts.",
                    inputs={"evaluated_option_count": len(cmp_res.get("evaluated_options") or [])},
                )
            elif attempt == 1:
                inst_attempt_1 = base_instruction
                pg = ctx.procedural_guidance if isinstance(ctx.procedural_guidance, dict) else {}
                avoid_chks = list(pg.get("avoidance_checks") or [])
                if pg.get("enabled") and avoid_chks:
                    inst_attempt_1 = (
                        f"{base_instruction}\n"
                        f"PRIOR VERIFICATION GUARD: Ensure exact grounding to avoid prior failed checks: {', '.join(avoid_chks)}."
                    )
                    pg.setdefault("applied_events", []).append({
                        "hook": "attempt1_failure_avoidance_guard",
                        "task_key": ctx.tkey,
                        "source_ids": list(pg.get("avoidance_source_ids") or []),
                        "avoidance_checks": avoid_chks,
                    })
                prompt_attempt = context_manager.build_inference_prompt(
                    instruction=inst_attempt_1,
                    inputs=evidence_inputs,
                )
            else:
                repair_plan = ctx.repair_events[-1]
                prompt_attempt = context_manager.build_inference_prompt(
                    instruction=(
                        f"{base_instruction}\n"
                        f"REPAIR (Attempt {attempt}): {repair_plan['repair_instruction']} "
                        f"Failed: {', '.join(repair_plan['failed_check_names'])}."
                    ),
                    inputs=evidence_inputs,
                )

            # Escalate token budget and upgrade 1.5b -> 3b on repair attempt 2 (or Attempt 1 when prior truncation learned, DELIB-020 / L3)
            attempt_model = ctx.preferred_model
            attempt_tokens = 96 if (attempt == 1 and ctx.simulate_first_attempt_defect) else 160
            pg_tok = ctx.procedural_guidance if isinstance(ctx.procedural_guidance, dict) else {}
            if attempt == 1 and not ctx.simulate_first_attempt_defect and pg_tok.get("enabled") and pg_tok.get("has_truncation_failures"):
                attempt_tokens = 320
                pg_tok.setdefault("applied_events", []).append({
                    "hook": "token_budget_pre_escalation",
                    "task_key": ctx.tkey,
                    "source_ids": list(pg_tok.get("truncation_source_ids") or []),
                    "before_max_tokens": 160,
                    "after_max_tokens": 320,
                })
            if attempt > 1:
                attempt_tokens = 360 if (ctx.repair_events and ctx.repair_events[-1].get("failure_category") == "truncation") else 240
                if attempt_model and "1.5b" in attempt_model:
                    attempt_model = "qwen2.5:3b"

            inf_out = ctx.worker_inference_fn(
                project_id=ctx.project_id,
                run_id=ctx.run_id,
                orch_task_id=None,
                purpose=f"t3_synthesize_recommendation_attempt_{attempt}",
                prompt=prompt_attempt,
                role="complex_reasoning",
                preferred_model=attempt_model,
                max_tokens=attempt_tokens,
                worker_poll_step=ctx.worker_poll_step,
            )
            if inf_out.get("lease_id"):
                lease_used = inf_out["lease_id"]
                ctx.native_leases.append(lease_used)

            if inf_out.get("status") != "completed":
                break

            cand_memo = strip_private_chain_of_thought(inf_out.get("response") or "")
            producing_actor = "authenticated_worker_model"
            chk_list = _check_memo_text(cand_memo)
            if inf_out.get("truncated"):
                chk_list = [*chk_list, {"name": "not_truncated", "passed": False, "detail": str(inf_out.get("truncation_reason") or "truncated")}]
            if all(c["passed"] for c in chk_list):
                ai_memo = cand_memo
                accepted_worker_model = str(inf_out.get("model") or attempt_model or "").strip() or None
                break

            f_cls = "truncation" if inf_out.get("truncated") else "missing_or_contradicted_evidence"
            r_plan = build_sanitized_repair_feedback(
                failure_class=f_cls,
                verification_checks=chk_list,
                attempt_number=attempt,
            )
            ctx.repair_events.append({
                **r_plan,
                "failure_origin": "simulated_fixture" if (attempt == 1 and ctx.simulate_first_attempt_defect) else "natural_model_failure",
                "lease_id": lease_used,
                "task_id": inf_out.get("task_id"),
                "attempted_model": str(inf_out.get("model") or attempt_model or "").strip() or None,
            })
            wm.record_epistemic_item(
                ctx.project_id,
                epistemic_category="verification_failure",
                statement=f"Attempt {attempt} synthesis failed verification checks: {r_plan['failed_check_names']}",
                verification_status="failed",
                run_id=ctx.run_id,
                task_key=ctx.tkey,
                qualifiers={"repair_plan": r_plan, "lease_id": lease_used},
            )

        if not ai_memo:
            learning_enabled = bool((ctx.procedural_guidance or {}).get("enabled", True))
            if ctx.repair_events and learning_enabled:
                last_rep_s = ctx.repair_events[-1]
                record_procedure_outcome(
                    task_category="supplier_option_evaluation",
                    procedure_key=f"supplier_option_evaluation:failed:rev{ctx.ledger.revision_number}",
                    outcome_status="failed",
                    procedure_summary="Exhausted live supplier memo synthesis attempts.",
                    failure_pattern=f"{last_rep_s.get('failure_category')}: {','.join(last_rep_s.get('failed_check_names') or [])}",
                    project_id=ctx.project_id,
                    model_id=last_rep_s.get("attempted_model") if lease_used else None,
                    requested_model_id=ctx.preferred_model,
                    producing_actor_kind="authenticated_worker_model" if (lease_used and last_rep_s.get("attempted_model")) else "deterministic_tool",
                    evidence_run_id=ctx.run_id,
                )
            blocker_msg = "Supplier recommendation memo failed grounding verification or worker unavailable"
            with db_transaction() as c:
                c.execute(
                    "UPDATE project_task_contracts SET status = 'blocked', blocker_conditions_json = ?, updated_at = ? WHERE project_id = ? AND task_key = ?",
                    (json.dumps([blocker_msg]), now_iso(), ctx.project_id, ctx.tkey),
                )
            context_manager.save_project_memory_state(
                ctx.project_id,
                run_id=ctx.run_id,
                current_cycle_phase="blocked",
                escalation_step=7,
                failed_approaches=ctx.repair_events,
                next_action={"action": "memo_verification_blocked", "task_key": ctx.tkey, "reason": blocker_msg},
            )
            ctx.steps_executed.append({
                "task_key": ctx.tkey,
                "status": "blocked",
                "lease_id": lease_used,
                "producing_actor": producing_actor,
                "selected_tool": ctx.val_gate["selected_tool"],
                "action_origin": ctx.action_origin,
                "proposal_validity": True,
                "action_appropriateness": "unmeasured" if ctx.action_origin == "template" else True,
                "execution_outcome": "failed",
                "task_outcome": "blocked",
            })
            return "halt"

    if not ai_memo and not ctx.use_live_worker:
        ai_memo = (
            f"Recommended Supplier: {expected_sup} (Revision {expected_rev}) at ${expected_cost} total cost. "
            f"Disqualified/eliminated options: {', '.join(disqualified_ids)}."
        )

    md_report = (
        f"# Supplier Selection Recommendation (Requirement Revision {ctx.ledger.revision_number})\n\n"
        f"## Recommended Option\n"
        f"- **Recommended Supplier**: `{expected_sup}` (Revision {expected_rev})\n"
        f"- **Verified Total Cost**: **${expected_cost}**\n"
        f"- **Effective As-Of Date**: `{eff_as_of_date}`\n\n"
        f"## Synthesis Memo ({producing_actor})\n"
        f"{ai_memo}\n"
    )
    md_bytes = md_report.encode("utf-8")
    memo_checks = _check_memo_text(md_report)

    res3 = wm.execute_checkpointed_work_boundary(
        ctx.project_id,
        ctx.tkey,
        lambda _pkt: {
            "epistemic_category": "verified_artifact",
            "statement": f"Published verified supplier recommendation report for {expected_sup} at ${expected_cost} (Revision {ctx.ledger.revision_number}).",
            "lease_id": lease_used,
            "memo_checks": memo_checks,
            "staged_markdown": md_report,
            "authoritative_comparison": authoritative_comparison,
            "publish_artifact": {
                "filename": ctx.next_tc["expected_output"],
                "content_bytes": md_bytes,
            },
            "output_summary": {
                "recommended_supplier": expected_sup,
                "total_cost": expected_cost,
                "effective_as_of_date": eff_as_of_date,
                "producing_actor": producing_actor,
                "producing_model": accepted_worker_model,
                "requested_model": ctx.preferred_model,
                "lease_id": lease_used,
                "decision_summary": ctx.op_summary,
            },
            "next_action": "deliver",
        },
        verifier_fn=ctx.verifier_fn,
    )
    ctx.steps_executed.append({
        "task_key": ctx.tkey,
        "status": res3["task_status"],
        "artifact_id": res3["published_artifact_id"],
        "lease_id": lease_used,
        "producing_actor": producing_actor,
        "selected_tool": ctx.val_gate["selected_tool"],
        "action_origin": ctx.action_origin,
        "proposal_validity": True,
        "action_appropriateness": "unmeasured" if ctx.action_origin == "template" else True,
        "execution_outcome": "succeeded",
        "task_outcome": res3["task_status"],
    })
    return "continue"
