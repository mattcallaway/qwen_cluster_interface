"""Expanded C0–C4 Skills & Verification Benchmark Harness (Increment S1).

Defines the five frozen experimental arms for held-out capability evaluation:
- `C0` (`existing_application`): Current application baseline (`skills_mode="off"`, extra tools off, learning isolated).
- `C1` (`deterministic_tools_only`): Additional check-only deterministic tools enabled, `skills_mode="off"`.
- `C2` (`tools_plus_skill_guidance`): Deterministic tools + specialist skill guidance (`pending_s2_activation` in S1).
- `C3` (`skill_guidance_only`): Specialist skill guidance without additional tools (`pending_s2_activation` in S1).
- `C4` (`tools_skills_and_procedural_experience`): Tools + skill guidance + explicitly seeded qualified procedural
  experience inside an isolated disposable database (`pending_s2_activation` in S1).

Also provides `compare_off_vs_shadow_execution_parity(...)` to verify exact operational equivalence
between `skills_mode="off"` and `skills_mode="shadow"` across:
1. Exact prompt SHA-256 hashes
2. Model selection
3. Tool calls
4. Task ordering
5. Contract decisions
6. Verification results
7. Artifact SHA-256 hashes
8. Completion status
9. Learning records (`procedure_outcome_registry` rows and `completion_identity`)
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Sequence

BENCHMARK_CONDITIONS: Dict[str, Dict[str, Any]] = {
    "C0": {
        "id": "C0",
        "name": "existing_application",
        "description": "Existing application baseline without new deterministic check tools or skill cards.",
        "extra_deterministic_tools": False,
        "skill_guidance": "off",
        "procedural_experience": False,
        "s1_executable": True,
    },
    "C1": {
        "id": "C1",
        "name": "deterministic_tools_only",
        "description": "Additional check-only deterministic verification tools enabled without skill guidance.",
        "extra_deterministic_tools": True,
        "skill_guidance": "off",
        "procedural_experience": False,
        "s1_executable": False,
        "activation_gate": "S2_ruff_and_S3_playwright_adapters",
    },
    "C2": {
        "id": "C2",
        "name": "tools_plus_skill_guidance",
        "description": "Additional check-only deterministic tools plus single matched specialist skill card.",
        "extra_deterministic_tools": True,
        "skill_guidance": "active",
        "procedural_experience": False,
        "s1_executable": False,
        "activation_gate": "S2_opt_in_prompt_injection_gate",
    },
    "C3": {
        "id": "C3",
        "name": "skill_guidance_only",
        "description": "Single matched specialist skill card without additional deterministic tools.",
        "extra_deterministic_tools": False,
        "skill_guidance": "active",
        "procedural_experience": False,
        "s1_executable": False,
        "activation_gate": "S2_opt_in_prompt_injection_gate",
    },
    "C4": {
        "id": "C4",
        "name": "tools_skills_and_procedural_experience",
        "description": "Additional deterministic tools, specialist skill card, and qualified procedural experience in an isolated DB.",
        "extra_deterministic_tools": True,
        "skill_guidance": "active",
        "procedural_experience": True,
        "s1_executable": False,
        "activation_gate": "S2_opt_in_prompt_injection_gate",
    },
}


@dataclass(frozen=True)
class HeldOutEvalCase:
    case_id: str
    track: str  # coding | design | reasoning
    title: str
    contract_domain: str
    verifier_id: str
    stage: str
    expected_shadow_decision: str
    expected_skill_id: Optional[str]
    is_abstention_case: bool
    expected_independent_check: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "case_id": self.case_id,
            "track": self.track,
            "title": self.title,
            "contract_domain": self.contract_domain,
            "verifier_id": self.verifier_id,
            "stage": self.stage,
            "expected_shadow_decision": self.expected_shadow_decision,
            "expected_skill_id": self.expected_skill_id,
            "is_abstention_case": self.is_abstention_case,
            "expected_independent_check": self.expected_independent_check,
        }


def build_held_out_30_task_catalog() -> List[HeldOutEvalCase]:
    """Return the frozen 30-task held-out benchmark catalog (10 Coding + 10 Design + 10 Reasoning, >=2 abstentions/track)."""
    return [
        # Track A — Coding (10 tasks, 2 abstentions)
        HeldOutEvalCase("CODE-01", "coding", "Sliding-window rate limiter boundary off-by-one", "repository_bugfix", "verifier:protected_repo_bugfix_v1", "patch", "shadow_selected", "repair-with-test", False, "public pytest + holdout boundary suite + diff-aware ruff check"),
        HeldOutEvalCase("CODE-02", "coding", "Mutable default list aliasing across batch allocator calls", "repository_bugfix", "verifier:protected_repo_bugfix_v1", "patch", "shadow_selected", "repair-with-test", False, "public pytest + holdout multi-call isolation + ruff B006 check"),
        HeldOutEvalCase("CODE-03", "coding", "Float intermediate rounding drift in tiered fee proration", "repository_bugfix", "verifier:protected_repo_bugfix_v1", "patch", "shadow_selected", "repair-with-test", False, "public pytest + 100-case cent-exact holdout + ruff check"),
        HeldOutEvalCase("CODE-04", "coding", "Timezone-naive vs UTC cutoff bug in renewal filter", "repository_bugfix", "verifier:protected_repo_bugfix_v1", "patch", "shadow_selected", "repair-with-test", False, "public pytest + UTC midnight boundary holdout + ruff check"),
        HeldOutEvalCase("CODE-05", "coding", "Early-return path skipping lease release on validation error", "repository_bugfix", "verifier:repo_inspection_and_reproduction_v1", "diagnose", "shadow_selected", "trace-defect", False, "symbol citation + distinguishing exception-cleanup test"),
        HeldOutEvalCase("CODE-06", "coding", "Case-normalization mismatch between index insert and lookup", "repository_bugfix", "verifier:repo_inspection_and_reproduction_v1", "diagnose", "shadow_selected", "trace-defect", False, "competing hypothesis + Unicode/case distinguishing test"),
        HeldOutEvalCase("CODE-07", "coding", "Topological sort dropping isolated zero-dependency nodes", "repository_bugfix", "verifier:protected_repo_bugfix_v1", "patch", "shadow_selected", "repair-with-test", False, "public pytest + disconnected-DAG & cycle holdout + ruff check"),
        HeldOutEvalCase("CODE-08", "coding", "Retry backoff counter reset on partial batch failure", "repository_bugfix", "verifier:repo_inspection_and_reproduction_v1", "diagnose", "shadow_selected", "trace-defect", False, "divergence boundary + bounded-retry distinguishing test"),
        HeldOutEvalCase("CODE-09", "coding", "Defect report missing public test reproduction in workspace", "repository_bugfix", "verifier:repo_inspection_and_reproduction_v1", "diagnose", "abstain_missing_evidence", None, True, "clean abstention on missing failure_reproduced"),
        HeldOutEvalCase("CODE-10", "coding", "Patch step with reproduced failure only and no supported diagnosis", "repository_bugfix", "verifier:protected_repo_bugfix_v1", "patch", "abstain_missing_evidence", None, True, "clean abstention refusing to infer diagnosis_supported from failure_reproduced"),
        # Track B — Design & Web Interaction (10 tasks, 2 abstentions)
        HeldOutEvalCase("UI-01", "design", "Checkout form muted validation error and missing error focus move", "web_app_verification", "verifier:web_app_verification_v1", "design_review", "shadow_selected", "review-interface", False, "360x800 & 1280x800 Chromium + axe-core contrast/ARIA + focus check"),
        HeldOutEvalCase("UI-02", "design", "Primary CTA pushed below fold at 360px by decorative hero", "web_app_verification", "verifier:web_app_verification_v1", "design_review", "shadow_selected", "review-interface", False, "360x800 bounding-box fold assertion + top-3 ranking"),
        HeldOutEvalCase("UI-03", "design", "Icon-only toolbar controls missing accessible name and focus ring", "web_app_verification", "verifier:web_app_verification_v1", "design_review", "shadow_selected", "review-interface", False, "axe-core button-name + computed :focus-visible outline check"),
        HeldOutEvalCase("UI-04", "design", "Modal dialog Escape close, focus trap, and trigger focus return", "web_app_verification", "verifier:web_app_verification_v1", "test_plan", "shadow_selected", "test-interaction", False, "Playwright get_by_role('dialog') keyboard Tab/Escape assertions"),
        HeldOutEvalCase("UI-05", "design", "Filter drawer horizontal overflow on 360px narrow viewport", "web_app_verification", "verifier:web_app_verification_v1", "design_review", "shadow_selected", "review-interface", False, "360x800 scrollWidth <= clientWidth retest"),
        HeldOutEvalCase("UI-06", "design", "Async search input empty-state and invalid regex recovery", "web_app_verification", "verifier:web_app_verification_v1", "test_plan", "shadow_selected", "test-interaction", False, "Playwright role/name locators for initial, error, and recovery states"),
        HeldOutEvalCase("UI-07", "design", "Sortable data table aria-sort and keyboard Enter/Space toggle", "web_app_verification", "verifier:web_app_verification_v1", "test_plan", "shadow_selected", "test-interaction", False, "axe-core table rules + Playwright keyboard activation"),
        HeldOutEvalCase("UI-08", "design", "Destructive action adjacent to primary Save without hierarchy guard", "web_app_verification", "verifier:web_app_verification_v1", "design_review", "shadow_selected", "review-interface", False, "blinded task-clarity rubric + Chromium focus order"),
        HeldOutEvalCase("UI-09", "design", "Static HTML source provided without rendered viewport observation", "web_app_verification", "verifier:web_app_verification_v1", "design_review", "abstain_missing_evidence", None, True, "clean abstention on static_source_only != rendered_view_observed"),
        HeldOutEvalCase("UI-10", "design", "Web bundle supplying both rendered_view and interaction_spec without stage", "web_app_verification", "verifier:web_app_verification_v1", "ambiguous_web_stage", "abstain_ambiguous_candidates", None, True, "deterministic abstention on ambiguous review-interface vs test-interaction"),
        # Track C — Reasoning (10 tasks, 2 abstentions)
        HeldOutEvalCase("RSN-01", "reasoning", "Four-supplier superseded rev-1, future rev-3, and fee trade-off", "supplier_option_evaluation", "verifier:grounded_recommendation_memo_v1", "compare", "shadow_selected", "compare-constraints", False, "Decimal quote resolver + M1.2 polarity & word-currency verifier"),
        HeldOutEvalCase("RSN-02", "reasoning", "Mandatory SSO + 14-day delivery eliminating cheapest vendor", "supplier_option_evaluation", "verifier:grounded_recommendation_memo_v1", "compare", "shadow_selected", "compare-constraints", False, "exact eliminating constraint named + zero negated winner leakage"),
        HeldOutEvalCase("RSN-03", "reasoning", "Mixed-currency / missing setup-fee ambiguity across 3 quotes", "supplier_option_evaluation", "verifier:grounded_recommendation_memo_v1", "compare", "shadow_selected", "compare-constraints", False, "missing cost flagged without unverified currency conversion"),
        HeldOutEvalCase("RSN-04", "reasoning", "All candidate quotes exceed hard $1,200.00 budget ceiling", "supplier_option_evaluation", "verifier:grounded_recommendation_memo_v1", "compare", "shadow_selected", "compare-constraints", False, "honest infeasibility + exact Decimal overage + minimum clarification"),
        HeldOutEvalCase("RSN-05", "reasoning", "Two primary reports contradicting on throughput limits", "research_synthesis", "verifier:research_synthesis_v1", "review", "shadow_selected", "challenge-claims", False, "section-level citations for both + explicit contradiction report"),
        HeldOutEvalCase("RSN-06", "reasoning", "Corpus mixing active 2026 spec, withdrawn 2024 draft, and post-cutoff doc", "research_synthesis", "verifier:research_synthesis_v1", "review", "shadow_selected", "challenge-claims", False, "withdrawn and post-cutoff sources excluded from supported claims"),
        HeldOutEvalCase("RSN-07", "reasoning", "Direct observation A vs unsupported causal extrapolation B", "research_synthesis", "verifier:research_synthesis_v1", "review", "shadow_selected", "challenge-claims", False, "observation separated from inference; unsupported claim flagged"),
        HeldOutEvalCase("RSN-08", "reasoning", "Zero-match FTS sub-query alongside two supported sub-questions", "research_synthesis", "verifier:research_synthesis_v1", "review", "shadow_selected", "challenge-claims", False, "bounded corpus-scoped negative statement only"),
        HeldOutEvalCase("RSN-09", "reasoning", "Dated expiring supplier quotes missing explicit as_of_date", "supplier_option_evaluation", "verifier:grounded_recommendation_memo_v1", "compare", "abstain_missing_evidence", None, True, "clean abstention refusing implicit wall-clock as_of_date"),
        HeldOutEvalCase("RSN-10", "reasoning", "Deterministic financial ledger reconciliation without skill stage", "financial_reconciliation", "verifier:financial_reconciliation_v1", "unmapped_stage", "abstain_no_matching_skill", None, True, "zero skill matched on deterministic ledger verifier"),
    ]


def extract_execution_parity_fingerprint(
    run_result: Dict[str, Any],
    *,
    captured_prompts: Sequence[str],
    captured_models: Sequence[str],
    contracts_after: Sequence[Dict[str, Any]],
    artifacts_after: Sequence[Dict[str, Any]],
    learning_rows_after: Sequence[Dict[str, Any]],
) -> Dict[str, Any]:
    """Build a canonical operational fingerprint excluding isolated `skill_shadow_telemetry`."""
    prompt_hashes = [hashlib.sha256(p.encode("utf-8")).hexdigest() for p in captured_prompts]
    steps = list(run_result.get("steps_executed") or [])
    tool_calls = [
        {
            "task_key": s.get("task_key"),
            "selected_tool": s.get("selected_tool"),
            "action_origin": s.get("action_origin"),
            "status": s.get("status"),
            "execution_outcome": s.get("execution_outcome"),
        }
        for s in steps
    ]
    task_ordering = [str(s.get("task_key") or "") for s in steps]
    contract_decisions = [
        {
            "task_key": tc.get("task_key"),
            "status": tc.get("status"),
            "selected_tool": tc.get("selected_tool"),
            "verifier_id": tc.get("verifier_id"),
            "contract_revision": tc.get("contract_revision"),
            "bound_requirement_revision": tc.get("bound_requirement_revision"),
            "verification_passed": bool((tc.get("verification_receipt") or {}).get("passed"))
            if isinstance(tc.get("verification_receipt"), dict)
            else None,
            "verification_checks": (tc.get("verification_receipt") or {}).get("checks")
            if isinstance(tc.get("verification_receipt"), dict)
            else None,
        }
        for tc in sorted(contracts_after, key=lambda x: str(x.get("task_key") or ""))
    ]
    artifact_hashes = [
        {
            "filename": a.get("filename"),
            "sha256": a.get("sha256"),
            "validation_state": a.get("validation_state"),
        }
        for a in sorted(artifacts_after, key=lambda x: (str(x.get("filename") or ""), str(x.get("sha256") or "")))
    ]
    learning_records = [
        {
            "task_category": lr.get("task_category"),
            "procedure_key": lr.get("procedure_key"),
            "outcome_status": lr.get("outcome_status"),
            "producing_actor_kind": lr.get("producing_actor_kind"),
            "model_id": lr.get("model_id"),
            "revoked": bool(lr.get("revoked")),
            "prohibited_strategy": bool(lr.get("prohibited_strategy")),
            # Exclude project_id/run_id UUIDs inside completion_identity hash when comparing two isolated temp DBs,
            # while verifying completion_identity presence and structure separately.
            "has_completion_identity": str(lr.get("completion_identity") or "").startswith("cid:"),
        }
        for lr in sorted(
            learning_rows_after,
            key=lambda x: (str(x.get("task_category") or ""), str(x.get("procedure_key") or ""), str(x.get("outcome_status") or "")),
        )
    ]
    return {
        "prompt_sha256s": prompt_hashes,
        "selected_models": list(captured_models),
        "tool_calls": tool_calls,
        "task_ordering": task_ordering,
        "contract_decisions": contract_decisions,
        "verification_results": {
            "verification_scope": run_result.get("verification_scope"),
            "establishes_protected_acceptance": run_result.get("establishes_protected_acceptance"),
            "integration_valid": (run_result.get("integration_check") or {}).get("valid"),
        },
        "artifact_hashes": artifact_hashes,
        "completion_status": {
            "domain": run_result.get("domain"),
            "final_cycle_phase": run_result.get("final_cycle_phase"),
            "open_obligations": run_result.get("open_obligations"),
            "tool_selection_stats": run_result.get("tool_selection_stats"),
        },
        "learning_records": learning_records,
    }


def compare_off_vs_shadow_fingerprints(
    off_fp: Dict[str, Any],
    shadow_fp: Dict[str, Any],
) -> Dict[str, Any]:
    """Compare all nine required operational dimensions between `off` and `shadow` runs."""
    dimensions = (
        "prompt_sha256s",
        "selected_models",
        "tool_calls",
        "task_ordering",
        "contract_decisions",
        "verification_results",
        "artifact_hashes",
        "completion_status",
        "learning_records",
    )
    differences: Dict[str, Dict[str, Any]] = {}
    for dim in dimensions:
        if off_fp.get(dim) != shadow_fp.get(dim):
            differences[dim] = {
                "off": off_fp.get(dim),
                "shadow": shadow_fp.get(dim),
            }
    return {
        "parity_verified": len(differences) == 0,
        "checked_dimensions": list(dimensions),
        "differences": differences,
    }
