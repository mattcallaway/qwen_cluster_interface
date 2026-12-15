# 04 — Functional Preservation & Compatibility Matrix

To guarantee zero regressions across HTTP routes, Work Mode (`work_mode.py`), Working Memory (`working_memory.py`), benchmarks (`tests/benchmarks/acceptance_harness.py`), and all `1,545` tests, every public symbol, dictionary key, monkeypatch seam, and source-inspection contract listed below **must remain intact** throughout Phases 2–7.

---

## 1. Public Module Interface (`app.services.orchestration.deliberate_loop`)

All `48` baseline functions plus constants must remain importable from `app.services.orchestration.deliberate_loop` with backward-compatible parameter names and defaults:

| Group | Exported Symbols | External Consumers |
|---|---|---|
| **Constants & Registries** | `SUBSTANTIAL_INDICATORS`, `ESCALATION_LADDER`, `ROLE_MODEL_PREFERENCES`, `FORBIDDEN_PROPOSAL_AUTHORITY_KEYS`, `REGISTERED_CONTROLLER_VERIFIERS` | `work_mode.py:1177` (`REGISTERED_CONTROLLER_VERIFIERS`), `test_increment18_*`, `test_increment19_*` |
| **Mode & Routing** | `classify_request_mode`, `select_model_for_role`, `extract_constraints_from_ledger`, `detect_project_domain` | `app/routes/chat.py:793`, `test_audit_r3_*`, `test_increment18/19_*` |
| **Worker Inference & Direct QA** | `execute_native_worker_inference`, `detect_generation_truncation`, `_try_deterministic_direct_answer`, `execute_direct_response_turn` | `app/routes/chat.py:796`, `test_increment18_*`, monkeypatched in offline tests |
| **Procedure Learning** | `record_procedure_outcome`, `query_verified_procedures`, `revoke_procedure_outcome` | `test_increment18_deliberate_assistant.py`, `test_increment18_repair_regressions.py` |
| **User Progress Snapshot** | `build_coherent_user_status` | `app/routes/chat.py:660,672,691,703,727,770,790,908`, `app/routes/orchestration.py` |
| **Action Validation & Repair** | `strip_private_chain_of_thought`, `summarize_operational_decision`, `validate_proposed_action`, `parse_and_validate_model_action_proposal`, `extract_python_code_from_model_response`, `build_sanitized_repair_feedback`, `build_repository_repair_prompt` | `test_increment18_*`, `test_increment19_*` |
| **24 Verifiers** | `_verify_quote_reconciliation`, `_verify_option_constraint_comparison`, `_verify_grounded_recommendation_memo`, `_verify_repo_inspection_and_reproduction`, `_verify_protected_repo_bugfix`, `_verify_repo_change_summary`, `_verify_financial_reconciliation`, `_verify_structured_data_analysis`, `_verify_research_synthesis`, `_verify_web_app_verification`, plus all 14 `_verify_work_*` functions | `REGISTERED_CONTROLLER_VERIFIERS`, `work_mode.py:1177` |
| **Contracts & Inputs** | `ensure_deliberate_task_contracts`, `_load_project_domain_inputs` (plus new `record_project_domain_inputs`) | `app/routes/chat.py:886`, `resume.py`, `test_increment19_*` |
| **Benchmarks** | `evaluate_next_action_appropriateness`, `run_action_selection_benchmark` | `test_increment19_coordinator_adversarial_limits.py` |
| **Coordinator** | `advance_deliberate_project` | `app/routes/chat.py:712,754,775,898`, `acceptance_harness.py`, all Increment 18/19 & Audit R2–R4 tests |

---

## 2. `REGISTERED_CONTROLLER_VERIFIERS` Identity Contract (`24` Keys)

`work_mode.py:1177` imports `deliberate_loop.REGISTERED_CONTROLLER_VERIFIERS` to resolve all `14` `verifier:work_*_v1` keys alongside the `10` deliberate coordinator keys. When verifiers move into `app/services/orchestration/verifiers.py`:
1. `deliberate_loop.REGISTERED_CONTROLLER_VERIFIERS` **must reference the exact same `dict` object** (`verifiers.REGISTERED_CONTROLLER_VERIFIERS is deliberate_loop.REGISTERED_CONTROLLER_VERIFIERS`), so any test mutating or inspecting the registry sees one authoritative mapping.
2. Every key and callable signature `(pkt, raw, staged) -> Dict[str, Any]` must remain identical.

---

## 3. Monkeypatch & Source-Inspection Contracts in Existing Tests

1. **Monkeypatch Forwarding**:
   - Existing unit tests monkeypatch `deliberate_loop.execute_native_worker_inference`, `deliberate_loop.model_router`, or `settings.data_dir`. Extracted handlers must invoke worker inference via `deliberate_loop.execute_native_worker_inference` (or dynamically resolve through the package seam) so test monkeypatches on `deliberate_loop` continue to intercept calls!
2. **Static Anti-Hardcoding Source Inspections**:
   - `tests/test_increment19_fresh_variants_transfer_e2e.py:678–692` asserts `deliberate_loop.py` contains none of `calculate_sla_credit`, `select_oncall_engineer`, `summarize_account_balances`, `uptime_bps >= 9990`, `credit_rate_pct`, `active_incidents`, `amount_cents`.
   - `tests/test_increment19_review_remediation.py:102–114` asserts `inspect.getsource(deliberate_loop)` contains none of `int(b.get('on_hand', 0)) - int(b.get('reserved', 0))`, `ascending FEFO sort (reverse=False)`, or `keeping the existing sort(reverse=True) line unchanged`.
   - **Enforcement Upgrade**: In Phase 4, we will extend these source-inspection checks across **all** extracted `app/services/orchestration/` deliberation submodules so domain hardcoding cannot hide in an extracted handler either!

---

## 4. Intentional Behavioral Corrections vs Preserved Contracts

| Response / State Surface | Preserved Contract | Intentional Defect Fix (Phase 3) |
|---|---|---|
| `advance_deliberate_project` response keys | `project_id`, `run_id`, `domain`, `requirement_revision`, `final_cycle_phase`, `verification_scope`, `establishes_protected_acceptance`, `steps_executed`, `native_worker_lease_ids`, `repair_events`, `decision_summaries`, `tool_selection_stats`, `integration_check` (plus `status`, `material_gaps`, `conflicts` on `clarify` / `dispatch_stopped`) | When `final_cycle_phase == "execute"`, `verification_scope` changes from false `"verified_for_scope"` to `"partial_progress"` and `establishes_protected_acceptance` changes from `True` to `False` (`DELIB-004`). |
| `_load_project_domain_inputs` | Returns dict with `quotes`, `workspace_path`, `holdout_test_dir`, `financial_ledger`, `dataset_rows`, `group_by`, `value_field`, `research_queries`, `web_app_bundle` (plus `input_revisions` & `effective_as_of_date`) | Supplying updated inputs creates a new immutable revision, supersedes the old snapshot, and marks dependent contracts `stale` (`DELIB-001`). |
| `search_and_retrieve_sources` | Returns `qc.source_retrieval.v1` with `project_id`, `as_of_date`, `queries`, `sources`, `claims`, `contradictions` (plus `excluded_items` & `temporal_coverage`) | `failed`/`blocked`/contradictory/unknown items no longer leak into `sources` or `claims` (`DELIB-002`, `DELIB-008`). |
| `tool_selection_stats` | Preserves `total_proposals`, `valid_proposals`, `valid_selections`, `rejected_proposals`, `proposal_validation_rate`, `model_tool_selection_accuracy`, `tool_selection_accuracy`, `action_origin_counts` | Adds `tool_invocations` and stops double-counting `run_repository_test_suite` inside `t1_inspect_and_reproduce` as a second proposal (`DELIB-010`). |
| Phase 8–10 Additive Exports & Telemetry (`5ba8e55 -> HEAD`) | Preserves all `48` baseline exports, `REGISTERED_CONTROLLER_VERIFIERS` (`24` keys), `reused_procedure_ids`, and `enable_adaptive_planning=False` / `enable_model_action_selection=False` defaults; adds `compute_completion_identity`, `reinstate_procedure_outcome`, `resolve_execution_backed_attribution`, `summarize_verified_model_attribution`, `evaluate_procedural_experience_for_execution`, `validate_iso_as_of_date`, `attempt_adaptive_mid_project_replan`, `validate_and_apply_mid_project_replan`, plus additive coordinator response keys `open_obligations`, `procedure_learning_telemetry`, and `adaptive_replan_events` | Composite/custom-key workflows enforce per-contract protected holdout obligations (`C1`); zero-step replays respect revoked `completion_identity` (`L1`); contradictory/budget-confused memos fail grounding (`M1`); explicit `as_of_date="2026-11-04"` updates active project date (`D1`); deterministic runs record `model_id=None` (`L2`). |
