"""Single-Step Domain Execution Handlers: Financial, Dataset, Research & Web Verification (DELIB-011)."""
from __future__ import annotations

import json

from app.database import db_transaction
from app.services.orchestration import context_manager, intake as intake_mod, working_memory as wm
from app.services.orchestration.common import jdump, now_iso
from app.services.orchestration.execution_handlers import (
    ExecutionStepContext,
    delivery_step,
    persist_domain_input_blocker,
)


def handle_simple_domain_step(ctx: ExecutionStepContext) -> str:
    vid = ctx.verifier_id

    if vid == "verifier:financial_reconciliation_v1":
        fin_payload = (
            ctx.raw_val_args.get("payload")
            or ctx.raw_val_args.get("ledger")
            or ctx.domain_inputs.get("financial_ledger")
        )
        if not isinstance(fin_payload, dict):
            persist_domain_input_blocker(
                ctx,
                input_kind="financial_ledger",
                error_class="missing_financial_ledger",
                reason="Financial reconciliation requires a structured financial_ledger payload.",
            )
            return "halt"

        tool_obs = ctx.invoke_tool("decimal_calculate_and_reconcile", {"mode": "reconcile", "payload": fin_payload})
        fin_res = tool_obs["result"]
        if fin_res.get("schema_valid") is False:
            schema_reason = "Malformed financial_ledger payload: " + "; ".join(
                str(e) for e in (fin_res.get("errors") or [])
            )
            wm.record_epistemic_item(
                ctx.project_id,
                epistemic_category="verification_failure",
                statement=schema_reason,
                verification_status="blocked",
                run_id=ctx.run_id,
                task_key=ctx.tkey,
                qualifiers={"schema_errors": fin_res.get("errors") or []},
            )
            persist_domain_input_blocker(
                ctx,
                input_kind="financial_ledger",
                error_class="malformed_financial_ledger_schema",
                reason=schema_reason,
                execution_outcome="failed",
            )
            return "halt"

        fin_bytes = json.dumps(fin_res, indent=2, sort_keys=True).encode("utf-8")
        res_fin = wm.execute_checkpointed_work_boundary(
            ctx.project_id,
            ctx.tkey,
            lambda _pkt: {
                "epistemic_category": "derived_result",
                "statement": f"Reconciled financial ledger: valid={fin_res.get('valid')}, errors={len(fin_res.get('errors') or [])}.",
                "observation_payload": fin_res,
                "publish_artifact": {
                    "filename": ctx.next_tc["expected_output"],
                    "content_bytes": fin_bytes,
                },
                "output_summary": {
                    "valid": fin_res.get("valid"),
                    "error_count": len(fin_res.get("errors") or []),
                    "errors": fin_res.get("errors") or [],
                    "funding_gap": fin_res.get("funding_gap"),
                    "decision_summary": ctx.op_summary,
                },
                "next_action": "deliver",
            },
            verifier_fn=ctx.verifier_fn,
        )
        ctx.steps_executed.append(delivery_step(ctx.tkey, res_fin, ctx.val_gate, ctx.action_origin))
        return "continue"

    if vid == "verifier:structured_data_analysis_v1":
        rows_payload = ctx.raw_val_args.get("rows") or ctx.domain_inputs.get("dataset_rows")
        if not isinstance(rows_payload, list):
            persist_domain_input_blocker(
                ctx,
                input_kind="dataset_rows",
                error_class="missing_dataset_rows",
                reason="Structured data analysis requires dataset_rows.",
            )
            return "halt"

        tool_obs = ctx.invoke_tool(
            "analyze_structured_dataset",
            {
                "rows": rows_payload,
                "group_by": ctx.raw_val_args.get("group_by") or ctx.domain_inputs.get("group_by"),
                "value_field": ctx.raw_val_args.get("value_field") or ctx.domain_inputs.get("value_field"),
            },
        )
        data_res = tool_obs["result"]
        data_bytes = json.dumps(data_res, indent=2, sort_keys=True).encode("utf-8")
        res_data = wm.execute_checkpointed_work_boundary(
            ctx.project_id,
            ctx.tkey,
            lambda _pkt: {
                "epistemic_category": "derived_result",
                "statement": f"Analyzed {data_res.get('row_count', 0)} structured rows across {len(data_res.get('groups') or {})} group(s).",
                "observation_payload": data_res,
                "publish_artifact": {
                    "filename": ctx.next_tc["expected_output"],
                    "content_bytes": data_bytes,
                },
                "output_summary": {
                    "row_count": data_res.get("row_count", 0),
                    "group_count": len(data_res.get("groups") or {}),
                    "decision_summary": ctx.op_summary,
                },
                "next_action": "deliver",
            },
            verifier_fn=ctx.verifier_fn,
        )
        ctx.steps_executed.append(delivery_step(ctx.tkey, res_data, ctx.val_gate, ctx.action_origin))
        return "continue"

    if vid == "verifier:research_synthesis_v1":
        eff_as_of_date = ctx.domain_inputs["effective_as_of_date"]
        queries = (
            ctx.raw_val_args.get("queries")
            or ctx.domain_inputs.get("research_queries")
            or [o.text for o in ctx.ledger.get_items_by_category(intake_mod.RequirementKind.OBJECTIVE)]
        )
        allow_empty_inventory = bool(ctx.raw_val_args.get("allow_empty_inventory", False))
        eff_date_for_search = str(ctx.raw_val_args.get("as_of_date") or eff_as_of_date)
        tool_obs = ctx.invoke_tool(
            "search_and_retrieve_sources",
            {
                "project_id": ctx.project_id,
                "queries": queries,
                "as_of_date": eff_date_for_search,
                "allow_empty_inventory": allow_empty_inventory,
            },
        )
        search_res = tool_obs["result"]
        sources = search_res.get("sources") or []
        claims = search_res.get("claims") or []
        contradictions_found = search_res.get("contradictions") or []
        all_hits = sources + claims

        if not all_hits and not allow_empty_inventory:
            blocker_msg = (
                "No eligible verified or observed supporting evidence matched the research objective; "
                "attach verified source observations or request an explicit zero-match inventory check."
            )
            with db_transaction() as c:
                c.execute(
                    "UPDATE project_task_contracts SET status = 'blocked', blocker_conditions_json = ?, updated_at = ? WHERE project_id = ? AND task_key = ?",
                    (jdump(["awaiting_domain_input:research_queries", blocker_msg]), now_iso(), ctx.project_id, ctx.tkey),
                )
            context_manager.save_project_memory_state(
                ctx.project_id,
                run_id=ctx.run_id,
                current_cycle_phase="blocked",
                escalation_step=3,
                unresolved_questions=[blocker_msg],
                contradictions=[c.get("statement", "") for c in contradictions_found],
                next_action={"action": "await_supporting_research_evidence", "task_key": ctx.tkey, "reason": blocker_msg},
            )
            ctx.steps_executed.append({
                "task_key": ctx.tkey,
                "status": "blocked",
                "error_class": "insufficient_supporting_evidence",
                "reason": blocker_msg,
                "contradiction_count": len(contradictions_found),
                "selected_tool": ctx.val_gate["selected_tool"],
                "action_origin": ctx.action_origin,
                "proposal_validity": True,
                "action_appropriateness": "unmeasured" if ctx.action_origin == "template" else True,
                "execution_outcome": "succeeded",
                "task_outcome": "blocked",
            })
            return "halt"

        lines = [f"# Research Synthesis Report (Requirement Revision {ctx.ledger.revision_number})\n"]
        lines.append("## Supporting Findings")
        for h in all_hits:
            lines.append(f"- [{h.get('id')}] ({h.get('verification_status')}): {h.get('statement')}")
        if not all_hits:
            lines.append("- Zero-match epistemic inventory check confirmed: no active eligible items matched the query.")
        if contradictions_found:
            lines.append("\n## Contradictions & Disputed Evidence")
            for c_item in contradictions_found:
                lines.append(
                    f"- [{c_item.get('id')}] ({c_item.get('verification_status')}, {c_item.get('exclusion_reason')}): {c_item.get('statement')}"
                )
        lines.append(
            f"\n## Temporal Coverage Disclosure\n- **As-Of Cutoff**: `{eff_date_for_search}` (`{search_res.get('temporal_coverage')}`, "
            f"dated={search_res.get('dated_source_count', 0)}, undated={search_res.get('undated_source_count', 0)})"
        )
        md_text = "\n".join(lines)
        md_bytes = md_text.encode("utf-8")
        res_res = wm.execute_checkpointed_work_boundary(
            ctx.project_id,
            ctx.tkey,
            lambda _pkt: {
                "epistemic_category": "verified_artifact",
                "statement": f"Retrieved {len(all_hits)} active epistemic items and published research synthesis report.",
                "observation_payload": search_res,
                "allow_empty_inventory": allow_empty_inventory,
                "staged_markdown": md_text,
                "publish_artifact": {
                    "filename": ctx.next_tc["expected_output"],
                    "content_bytes": md_bytes,
                },
                "output_summary": {
                    "hit_count": len(all_hits),
                    "contradiction_count": len(contradictions_found),
                    "allow_empty_inventory": allow_empty_inventory,
                    "verification_scope": "scoped_zero_match_inventory" if (allow_empty_inventory and not all_hits) else "verified_for_scope",
                    "evidence_binding": ctx.domain_inputs["evidence_binding_digest"],
                    "decision_summary": ctx.op_summary,
                },
                "next_action": "deliver",
            },
            verifier_fn=ctx.verifier_fn,
        )
        ctx.steps_executed.append(delivery_step(ctx.tkey, res_res, ctx.val_gate, ctx.action_origin))
        return "continue"

    # `verifier:web_app_verification_v1`
    bundle = (
        ctx.raw_val_args
        if (ctx.raw_val_args.get("html_content") or ctx.raw_val_args.get("files"))
        else (ctx.domain_inputs.get("web_app_bundle") or {})
    )
    html_c = str(bundle.get("html_content") or (bundle.get("files") or {}).get("index.html") or "")
    js_c = str(bundle.get("js_content") or (bundle.get("files") or {}).get("app.js") or "")
    css_c = str(bundle.get("css_content") or (bundle.get("files") or {}).get("styles.css") or "")
    if not html_c:
        persist_domain_input_blocker(
            ctx,
            input_kind="web_app_bundle",
            error_class="missing_web_app_bundle",
            reason="Web application verification requires html_content in web_app_bundle.",
        )
        return "halt"

    tool_obs = ctx.invoke_tool(
        "verify_web_application_behavior",
        {
            "html_content": html_c,
            "js_content": js_c,
            "css_content": css_c,
            "required_elements": bundle.get("required_elements") or bundle.get("required_ids") or [],
            "interaction_cases": bundle.get("interaction_cases") or [],
        },
    )
    web_res = tool_obs["result"]
    web_bytes = json.dumps(web_res, indent=2, sort_keys=True).encode("utf-8")
    res_web = wm.execute_checkpointed_work_boundary(
        ctx.project_id,
        ctx.tkey,
        lambda _pkt: {
            "epistemic_category": "verified_artifact",
            "statement": f"Verified web application bundle: status={web_res.get('status')}.",
            "observation_payload": web_res,
            "publish_artifact": {
                "filename": ctx.next_tc["expected_output"],
                "content_bytes": web_bytes,
            },
            "output_summary": {
                "status": web_res.get("status"),
                "passed": bool(web_res.get("passed") or web_res.get("status") == "verified_for_scope"),
                "decision_summary": ctx.op_summary,
            },
            "next_action": "deliver",
        },
        verifier_fn=ctx.verifier_fn,
    )
    ctx.steps_executed.append(delivery_step(ctx.tkey, res_web, ctx.val_gate, ctx.action_origin))
    return "continue"
