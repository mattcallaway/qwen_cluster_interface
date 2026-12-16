"""Expanded C0_prod / C0–C4 Skills Benchmark & Authentic Routing Evaluation Harness (Increment S1.1).

Reconciles production-default vs controlled no-experience baselines:
- `C0_prod` (`production_default_application`): Actual production default (`enable_procedure_learning=True`,
  `skills_mode="off"`, extra tools off, unseeded fresh DB unless prior runs are explicitly disclosed).
- `C0` (`controlled_no_experience_baseline`): Controlled ablation baseline (`enable_procedure_learning=False`,
  `skills_mode="off"`, extra tools off, zero seeded procedural records) so `C1`..`C3` isolate tools and
  skill guidance without procedural-experience confounding.
- `C1` (`deterministic_tools_only`): Additional check-only deterministic tools enabled, `skills_mode="off"`,
  `enable_procedure_learning=False`.
- `C2` (`tools_plus_skill_guidance`): Deterministic tools + specialist skill guidance, `enable_procedure_learning=False`
  (`pending_s2_activation` in S1).
- `C3` (`skill_guidance_only`): Specialist skill guidance without additional tools, `enable_procedure_learning=False`
  (`pending_s2_activation` in S1).
- `C4` (`tools_skills_and_procedural_experience`): Tools + skill guidance + `enable_procedure_learning=True`
  with explicitly seeded qualified procedural experience in an isolated disposable database (`pending_s2_activation` in S1).

Also provides:
- `build_benchmark_trial_provenance(...)`: Standardized trial reporting for learning settings, DB seeding,
  prompt/generated token counts, and model IDs.
- `score_authentic_routing_evaluation(...)`: Disaggregates the 7 required Workstream C integration metrics
  plus explicit disclosure of unsupported/unreachable stages.
- `verify_context_estimate_against_assembled_prompt(...)`: Compares S1 shadow context-budget estimates
  against real `context_manager.build_inference_prompt` lengths.
- `compare_off_vs_shadow_fingerprints(...)`: 9-dimension operational parity comparator.
"""
from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional, Sequence, Set

BENCHMARK_CONDITIONS: Dict[str, Dict[str, Any]] = {
    "C0_prod": {
        "id": "C0_prod",
        "name": "production_default_application",
        "description": (
            "Production-default application baseline (`enable_procedure_learning=True`, `skills_mode='off'`, "
            "no additional deterministic check tools, unseeded isolated database)."
        ),
        "extra_deterministic_tools": False,
        "skill_guidance": "off",
        "enable_procedure_learning": True,
        "procedural_experience": True,
        "database_seeding_policy": "fresh_unseeded_db_natural_accumulation_disclosed",
        "s1_executable": True,
    },
    "C0": {
        "id": "C0",
        "name": "controlled_no_experience_baseline",
        "description": (
            "Controlled no-experience ablation baseline (`enable_procedure_learning=False`, `skills_mode='off'`, "
            "no additional deterministic check tools, zero procedural experience rows)."
        ),
        "extra_deterministic_tools": False,
        "skill_guidance": "off",
        "enable_procedure_learning": False,
        "procedural_experience": False,
        "database_seeding_policy": "fresh_empty_db_learning_disabled",
        "s1_executable": True,
    },
    "C1": {
        "id": "C1",
        "name": "deterministic_tools_only",
        "description": "Additional check-only deterministic verification tools enabled (`enable_procedure_learning=False`, `skills_mode='off'`).",
        "extra_deterministic_tools": True,
        "skill_guidance": "off",
        "enable_procedure_learning": False,
        "procedural_experience": False,
        "database_seeding_policy": "fresh_empty_db_learning_disabled",
        "s1_executable": False,
        "activation_gate": "S2_ruff_and_S3_playwright_adapters",
    },
    "C2": {
        "id": "C2",
        "name": "tools_plus_skill_guidance",
        "description": "Additional check-only deterministic tools plus single matched specialist skill card (`enable_procedure_learning=False`).",
        "extra_deterministic_tools": True,
        "skill_guidance": "active",
        "enable_procedure_learning": False,
        "procedural_experience": False,
        "database_seeding_policy": "fresh_empty_db_learning_disabled",
        "s1_executable": False,
        "activation_gate": "S2_opt_in_prompt_injection_gate",
    },
    "C3": {
        "id": "C3",
        "name": "skill_guidance_only",
        "description": "Single matched specialist skill card without additional deterministic tools (`enable_procedure_learning=False`).",
        "extra_deterministic_tools": False,
        "skill_guidance": "active",
        "enable_procedure_learning": False,
        "procedural_experience": False,
        "database_seeding_policy": "fresh_empty_db_learning_disabled",
        "s1_executable": False,
        "activation_gate": "S2_opt_in_prompt_injection_gate",
    },
    "C4": {
        "id": "C4",
        "name": "tools_skills_and_procedural_experience",
        "description": "Additional deterministic tools, specialist skill card, and explicitly seeded qualified procedural experience (`enable_procedure_learning=True`).",
        "extra_deterministic_tools": True,
        "skill_guidance": "active",
        "enable_procedure_learning": True,
        "procedural_experience": True,
        "database_seeding_policy": "isolated_db_with_explicit_qualified_seed_manifest",
        "s1_executable": False,
        "activation_gate": "S2_opt_in_prompt_injection_gate",
    },
}


def build_benchmark_trial_provenance(
    condition_id: str,
    *,
    run_result: Dict[str, Any],
    inference_rows: Sequence[Dict[str, Any]],
    seeded_procedure_ids: Sequence[str] = (),
    active_procedures_before: int = 0,
    active_procedures_after: int = 0,
) -> Dict[str, Any]:
    """Record explicit learning configuration, DB seeding, token counts, and model IDs for any benchmark trial."""
    if condition_id not in BENCHMARK_CONDITIONS:
        raise KeyError(f"Unknown benchmark condition_id '{condition_id}'.")
    cond = BENCHMARK_CONDITIONS[condition_id]
    proc_tel = run_result.get("procedure_learning_telemetry") if isinstance(run_result.get("procedure_learning_telemetry"), dict) else {}
    shd_tel = run_result.get("skill_shadow_telemetry") if isinstance(run_result.get("skill_shadow_telemetry"), dict) else {}

    prompt_tokens = sum(int(r.get("prompt_tokens") or 0) for r in inference_rows)
    gen_tokens = sum(int(r.get("gen_tokens") or 0) for r in inference_rows)
    prompt_chars = sum(int(r.get("prompt_chars") or 0) for r in inference_rows)
    models_used = sorted({str(r.get("model") or "").strip() for r in inference_rows if str(r.get("model") or "").strip()})

    return {
        "schema": "qc.skills_benchmark_trial_provenance.v1",
        "condition_id": condition_id,
        "condition_name": cond["name"],
        "learning_settings": {
            "configured_enable_procedure_learning": bool(cond["enable_procedure_learning"]),
            "telemetry_learning_enabled": bool(proc_tel.get("enabled", cond["enable_procedure_learning"])),
            "reused_procedure_ids": list(run_result.get("reused_procedure_ids") or []),
        },
        "database_seeding": {
            "policy": cond["database_seeding_policy"],
            "seeded_procedure_ids": list(seeded_procedure_ids),
            "seeded_procedure_count": len(seeded_procedure_ids),
            "active_procedures_before": int(active_procedures_before),
            "active_procedures_after": int(active_procedures_after),
        },
        "skill_settings": {
            "configured_skill_guidance": cond["skill_guidance"],
            "effective_skills_mode": str(shd_tel.get("mode") or "off"),
            "prompt_injection_enabled": bool(shd_tel.get("prompt_injection_enabled", False)),
        },
        "inference_accounting": {
            "inference_call_count": len(inference_rows),
            "model_ids": models_used,
            "prompt_chars": prompt_chars,
            "prompt_tokens": prompt_tokens,
            "gen_tokens": gen_tokens,
            "total_tokens": prompt_tokens + gen_tokens,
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
        return asdict(self)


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


def score_authentic_routing_evaluation(
    case_outcomes: Sequence[Dict[str, Any]],
    *,
    registered_capability_ids: Sequence[str],
    card_declared_capability_ids: Sequence[str],
) -> Dict[str, Any]:
    """Compute all 7 disaggregated Workstream C routing metrics plus explicit unsupported-stage disclosures.

    Each `case_outcome` dict contains:
      - `case_id`: str
      - `expected_should_select`: bool
      - `expected_skill_id`: Optional[str]
      - `expected_decision`: str
      - `actual_decision`: str
      - `actual_skill_id`: Optional[str]
      - `expected_missing_evidence`: Sequence[str] (optional)
      - `actual_missing_evidence`: Sequence[str] (optional)
      - `resolved_stage`: str (optional)
      - `prompt_injected`: bool
      - `reachable_capabilities`: Sequence[str] (optional)
    """
    correct_selections = 0
    incorrect_selections = 0
    correct_abstentions = 0
    incorrect_abstentions = 0
    evidence_qualification_errors = 0
    context_budget_exclusions = 0
    observed_selected_capabilities: Set[str] = set()
    unsupported_stages: List[Dict[str, Any]] = []
    mismatches: List[Dict[str, Any]] = []

    for item in case_outcomes:
        cid = str(item.get("case_id") or "")
        exp_sel = bool(item.get("expected_should_select"))
        exp_sid = item.get("expected_skill_id")
        exp_dec = str(item.get("expected_decision") or "")
        act_dec = str(item.get("actual_decision") or "")
        act_sid = item.get("actual_skill_id")
        act_selected = act_dec == "shadow_selected" and bool(act_sid)

        if act_dec == "abstain_budget_exceeded":
            context_budget_exclusions += 1

        stg = str(item.get("resolved_stage") or "")
        if stg in ("unmapped_stage", "deterministic_tool_compare", "unspecified_web_stage", "awaiting_clarification"):
            unsupported_stages.append({
                "case_id": cid,
                "resolved_stage": stg,
                "actual_decision": act_dec,
            })

        if act_selected:
            for cap in (item.get("reachable_capabilities") or ()):
                observed_selected_capabilities.add(str(cap))

        if exp_sel:
            if act_selected and act_sid == exp_sid and act_dec == exp_dec:
                correct_selections += 1
            elif act_selected:
                incorrect_selections += 1
                mismatches.append({"case_id": cid, "kind": "wrong_skill_selected", "expected": exp_sid, "actual": act_sid})
            else:
                incorrect_abstentions += 1
                if act_dec == "abstain_missing_evidence":
                    evidence_qualification_errors += 1
                mismatches.append({"case_id": cid, "kind": "incorrect_abstention", "expected_decision": exp_dec, "actual_decision": act_dec})
        else:
            if not act_selected and act_dec == exp_dec:
                exp_miss = sorted(str(x) for x in (item.get("expected_missing_evidence") or []))
                act_miss = sorted(str(x) for x in (item.get("actual_missing_evidence") or []))
                if exp_miss and exp_miss != act_miss:
                    evidence_qualification_errors += 1
                    mismatches.append({"case_id": cid, "kind": "missing_evidence_mismatch", "expected": exp_miss, "actual": act_miss})
                else:
                    correct_abstentions += 1
            elif act_selected:
                incorrect_selections += 1
                if exp_dec == "abstain_missing_evidence":
                    evidence_qualification_errors += 1
                mismatches.append({"case_id": cid, "kind": "false_positive_selection", "expected_decision": exp_dec, "actual": act_sid})
            else:
                # Abstained, but with a different abstention reason than expected
                incorrect_abstentions += 1
                if "missing_evidence" in (exp_dec, act_dec):
                    evidence_qualification_errors += 1
                mismatches.append({"case_id": cid, "kind": "abstention_reason_mismatch", "expected_decision": exp_dec, "actual_decision": act_dec})

    all_reg_caps = set(str(c) for c in registered_capability_ids)
    card_caps = set(str(c) for c in card_declared_capability_ids)
    unmapped_in_s1_cards = sorted(all_reg_caps - card_caps)
    unreached_among_card_caps = sorted(card_caps - observed_selected_capabilities)
    unreachable_capabilities = sorted(all_reg_caps - observed_selected_capabilities)

    return {
        "schema": "qc.authentic_routing_evaluation_report.v1",
        "total_cases": len(case_outcomes),
        "prompt_injection_count": sum(1 for x in case_outcomes if bool(x.get("prompt_injected"))),
        "metrics": {
            "correct_selections": correct_selections,
            "incorrect_selections": incorrect_selections,
            "correct_abstentions": correct_abstentions,
            "incorrect_abstentions": incorrect_abstentions,
            "evidence_qualification_errors": evidence_qualification_errors,
            "context_budget_exclusions": context_budget_exclusions,
            "unreachable_capabilities_count": len(unreachable_capabilities),
        },
        "unreachable_capabilities_detail": {
            "unreachable_capability_ids": unreachable_capabilities,
            "capabilities_without_s1_card_binding": unmapped_in_s1_cards,
            "card_bound_capabilities_unreached_in_eval": unreached_among_card_caps,
            "reached_capability_ids": sorted(observed_selected_capabilities),
        },
        "unsupported_stages_disclosed": unsupported_stages,
        "mismatches": mismatches,
    }


def verify_context_estimate_against_assembled_prompt(
    *,
    shadow_evaluation: Dict[str, Any],
    assembled_prompt: str,
    max_context_chars: int,
) -> Dict[str, Any]:
    """Compare shadow `context_cost` headroom estimates against real `build_inference_prompt` lengths prior to S2."""
    cost = shadow_evaluation.get("context_cost") if isinstance(shadow_evaluation.get("context_cost"), dict) else {}
    est_rem = int(cost.get("remaining_context_chars") or 0)
    est_total_card = int(cost.get("estimated_total_chars") or 0)
    actual_prompt_chars = len(assembled_prompt or "")
    actual_remaining = max(0, int(max_context_chars) - actual_prompt_chars)
    would_fit_actual_prompt = est_total_card <= actual_remaining
    return {
        "actual_prompt_chars": actual_prompt_chars,
        "max_context_chars": int(max_context_chars),
        "actual_remaining_chars": actual_remaining,
        "estimated_remaining_chars": est_rem,
        "remaining_chars_delta": est_rem - actual_remaining,
        "estimated_card_total_chars": est_total_card,
        "shadow_within_budget": bool(cost.get("within_budget")),
        "would_fit_actual_assembled_prompt": would_fit_actual_prompt,
    }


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
