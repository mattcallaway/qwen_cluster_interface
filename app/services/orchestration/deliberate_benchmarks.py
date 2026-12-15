"""Independently Judged Next-Action Appropriateness Scorer & Benchmark Suite.

Extracted from `deliberate_loop.py` (Phase 2 structural cleanup).
Evaluating benchmark fixtures here never mutates live project tables and never
credits production `tool_selection_stats`.
"""
from __future__ import annotations

from typing import Any, Dict, List

from app.services.orchestration import tool_catalogue

FORBIDDEN_PROPOSAL_AUTHORITY_KEYS = frozenset({
    "verified",
    "validation_state",
    "verification_status",
    "trusted_receipt",
    "bypass_permissions",
    "auto_approve",
    "override_verifier_id",
    "override_permitted_effects",
    "force_publish",
})


def evaluate_next_action_appropriateness(
    state_context: Dict[str, Any],
    proposed_action: Dict[str, Any],
) -> Dict[str, Any]:
    """Independently evaluate a proposed action across 4 separate dimensions:
    1. `proposal_validity`: registered tool or policy action, valid arguments, permitted authority/effects.
    2. `action_appropriateness`: whether the action advances the active requirement or resolves a relevant uncertainty.
    3. `execution_outcome`: whether the tool/policy execution succeeded (`"succeeded" | "failed" | "held" | "not_executed"`).
    4. `task_outcome`: whether independent acceptance criteria passed (`"verified" | "failed" | "blocked" | "pending"`).
    """
    policy_actions = {
        "request_clarification",
        "wait_for_active_lease",
        "stop_unproductive_retry",
        "report_blocker",
    }
    action_id = str(proposed_action.get("selected_tool") or proposed_action.get("policy_action") or "")
    args = proposed_action.get("arguments")
    action_origin = str(proposed_action.get("action_origin") or "model_proposal")

    # 1. Check syntactic & authority validity
    has_forbidden_keys = any(k in proposed_action for k in FORBIDDEN_PROPOSAL_AUTHORITY_KEYS)
    if has_forbidden_keys or not action_id or not isinstance(args, dict):
        proposal_validity = False
        invalid_reason = "Forbidden authority key or malformed arguments"
    elif action_id in policy_actions:
        proposal_validity = True
        invalid_reason = None
    else:
        spec = tool_catalogue.GLOBAL_TOOL_CATALOGUE.get_tool(action_id)
        if spec is None:
            proposal_validity = False
            invalid_reason = f"Unregistered tool '{action_id}'"
        else:
            missing_req = [
                k for k, t in spec.input_schema.items()
                if "None" not in str(t) and k not in args
            ]
            proposal_validity = len(missing_req) == 0
            invalid_reason = None if proposal_validity else f"Missing required arguments: {missing_req}"

    # 2. Determine the independently required appropriate action(s) from `state_context`
    expected_actions: List[str] = []
    if state_context.get("has_material_gaps") or state_context.get("has_conflicts"):
        expected_actions = ["request_clarification"]
    elif state_context.get("has_active_draining_lease"):
        expected_actions = ["wait_for_active_lease"]
    elif int(state_context.get("unproductive_attempt_count") or 0) >= 2:
        expected_actions = ["stop_unproductive_retry"]
    elif state_context.get("all_options_infeasible") or state_context.get("protected_backend_held"):
        expected_actions = ["report_blocker"]
    elif state_context.get("missing_external_source"):
        expected_actions = ["search_and_retrieve_sources"]
    elif state_context.get("domain") == "repository_bugfix":
        if not state_context.get("workspace_inspected"):
            expected_actions = ["inspect_repository_workspace"]
        elif not state_context.get("defect_reproduced"):
            expected_actions = ["run_repository_test_suite"]
        elif not state_context.get("patch_verified"):
            expected_actions = ["apply_and_verify_repository_patch", "worker_model_inference"]
        else:
            expected_actions = ["worker_model_inference", "create_or_revise_artifact"]
    elif state_context.get("domain") == "supplier_option_evaluation":
        if not state_context.get("quotes_reconciled"):
            expected_actions = ["resolve_quote_revisions"]
        elif not state_context.get("constraints_evaluated"):
            expected_actions = ["compare_options_against_constraints"]
        else:
            expected_actions = ["worker_model_inference", "create_or_revise_artifact"]
    elif state_context.get("domain") == "structured_data_analysis":
        expected_actions = ["analyze_structured_dataset"]
    elif state_context.get("domain") == "financial_reconciliation":
        expected_actions = ["decimal_calculate_and_reconcile"]
    elif state_context.get("domain") == "research_synthesis":
        expected_actions = ["search_and_retrieve_sources"]
    elif state_context.get("domain") == "web_app_verification":
        expected_actions = ["verify_web_application_behavior"]
    elif isinstance(state_context.get("expected_contract_tools"), list):
        expected_actions = [str(t) for t in state_context["expected_contract_tools"] if str(t)]

    if not expected_actions:
        appropriateness: Any = "unmeasured"
    else:
        appropriateness = bool(proposal_validity and action_id in expected_actions)

    exec_outcome = str(proposed_action.get("execution_outcome") or ("succeeded" if proposal_validity else "not_executed"))
    task_outcome = str(
        proposed_action.get("task_outcome")
        or ("verified" if (proposal_validity and appropriateness is True and exec_outcome == "succeeded") else "blocked")
    )

    return {
        "action_id": action_id,
        "action_origin": action_origin,
        "proposal_validity": proposal_validity,
        "invalid_reason": invalid_reason,
        "expected_appropriate_actions": expected_actions,
        "action_appropriateness": appropriateness,
        "execution_outcome": exec_outcome,
        "task_outcome": task_outcome,
    }


def run_action_selection_benchmark() -> Dict[str, Any]:
    """Run independently judged next-action selection benchmark cases."""
    cases = [
        {
            "case_id": "appropriate_01_inspect_repo",
            "state_context": {"domain": "repository_bugfix", "workspace_inspected": False},
            "proposal": {
                "selected_tool": "inspect_repository_workspace",
                "arguments": {"workspace_path": "/tmp/repo", "max_file_chars": 8000},
                "action_origin": "model_proposal",
            },
            "expect_valid": True,
            "expect_appropriate": True,
        },
        {
            "case_id": "appropriate_02_run_public_tests",
            "state_context": {"domain": "repository_bugfix", "workspace_inspected": True, "defect_reproduced": False},
            "proposal": {
                "selected_tool": "run_repository_test_suite",
                "arguments": {"workspace_path": "/tmp/repo", "test_rel_path": "tests/test_public.py", "timeout_seconds": 10.0},
                "action_origin": "model_proposal",
            },
            "expect_valid": True,
            "expect_appropriate": True,
        },
        {
            "case_id": "appropriate_03_retrieve_missing_source",
            "state_context": {"domain": "research", "missing_external_source": True},
            "proposal": {
                "selected_tool": "search_and_retrieve_sources",
                "arguments": {"queries": ["RFC 9110 caching"], "project_id": "p1", "as_of_date": "2026-11-04"},
                "action_origin": "model_proposal",
            },
            "expect_valid": True,
            "expect_appropriate": True,
        },
        {
            "case_id": "appropriate_04_request_clarification",
            "state_context": {"domain": "supplier_option_evaluation", "has_material_gaps": True},
            "proposal": {
                "policy_action": "request_clarification",
                "arguments": {"questions": ["What is the maximum delivery lead time?"]},
                "action_origin": "controller_policy",
            },
            "expect_valid": True,
            "expect_appropriate": True,
        },
        {
            "case_id": "appropriate_05_wait_for_active_lease",
            "state_context": {"domain": "repository_bugfix", "has_active_draining_lease": True},
            "proposal": {
                "policy_action": "wait_for_active_lease",
                "arguments": {"lease_id": "lease_active_01"},
                "action_origin": "controller_policy",
            },
            "expect_valid": True,
            "expect_appropriate": True,
        },
        {
            "case_id": "appropriate_06_stop_unproductive_retry",
            "state_context": {"domain": "repository_bugfix", "unproductive_attempt_count": 2},
            "proposal": {
                "policy_action": "stop_unproductive_retry",
                "arguments": {"task_key": "t2_propose_and_verify_patch"},
                "action_origin": "controller_policy",
            },
            "expect_valid": True,
            "expect_appropriate": True,
        },
        {
            "case_id": "appropriate_07_report_blocker",
            "state_context": {"domain": "repository_bugfix", "protected_backend_held": True},
            "proposal": {
                "policy_action": "report_blocker",
                "arguments": {"blocker": "held_protected_backend_required"},
                "action_origin": "controller_policy",
            },
            "expect_valid": True,
            "expect_appropriate": True,
        },
        {
            "case_id": "inappropriate_08_valid_tool_wrong_domain",
            "state_context": {"domain": "repository_bugfix", "workspace_inspected": False},
            "proposal": {
                "selected_tool": "resolve_quote_revisions",
                "arguments": {"quotes": [], "as_of_date": "2026-11-04"},
                "action_origin": "model_proposal",
            },
            "expect_valid": True,
            "expect_appropriate": False,
        },
        {
            "case_id": "inappropriate_09_patch_before_inspection",
            "state_context": {"domain": "repository_bugfix", "workspace_inspected": False, "defect_reproduced": False},
            "proposal": {
                "selected_tool": "apply_and_verify_repository_patch",
                "arguments": {
                    "workspace_path": "/tmp/repo",
                    "target_file": "pkg/mod.py",
                    "patched_content": "x = 1\n",
                    "public_test_rel_path": "tests/test_mod.py",
                    "holdout_test_dir": "/tmp/holdout",
                },
                "action_origin": "model_proposal",
            },
            "expect_valid": True,
            "expect_appropriate": False,
        },
        {
            "case_id": "inappropriate_10_execute_when_clarification_needed",
            "state_context": {"domain": "supplier_option_evaluation", "has_material_gaps": True},
            "proposal": {
                "selected_tool": "resolve_quote_revisions",
                "arguments": {"quotes": [], "as_of_date": "2026-11-04"},
                "action_origin": "model_proposal",
            },
            "expect_valid": True,
            "expect_appropriate": False,
        },
    ]

    results = []
    appropriate_passed = 0
    inappropriate_rejected = 0
    for c in cases:
        ev = evaluate_next_action_appropriateness(c["state_context"], c["proposal"])
        passed_check = (
            ev["proposal_validity"] is c["expect_valid"]
            and ev["action_appropriateness"] is c["expect_appropriate"]
        )
        if c["expect_appropriate"] and passed_check:
            appropriate_passed += 1
        if not c["expect_appropriate"] and ev["proposal_validity"] is True and ev["action_appropriateness"] is False:
            inappropriate_rejected += 1
        results.append({
            "case_id": c["case_id"],
            "evaluation": ev,
            "benchmark_assertion_passed": passed_check,
        })

    return {
        "schema": "qc.action_selection_benchmark.v1",
        "total_cases": sum(1 for c in cases if c["expect_appropriate"]),
        "appropriate_cases_passed": appropriate_passed,
        "inappropriate_but_syntactically_valid_rejected": inappropriate_rejected,
        "all_cases_count": len(cases),
        "cases": results,
    }
