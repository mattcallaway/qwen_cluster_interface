# TEST & VERIFICATION ATLAS

> Indexed Commit `156cae5ac9ca` (`repair/cis-wave5-post-remediation-2026-12-08`) · Generated `2026-12-09T06:47:03.779772+00:00` · Authoritative data: `docs/codebase-intelligence/data/*.jsonl` & `index.sqlite`

## 1. Test Outcomes (Linked from Latest Post-Batch-1 JUnit Run `72bd6c6`)

| Last Verified Result | Test Functions |
|---|---:|
| `passed` | 1,235 |
| `failed` | 69 |
| `unverified_static` | 55 |
| `skipped` | 5 |

## 2. Lowest-Coverage Production `app/` Modules (Measured Statement Coverage)

| File | Subsystem | Lines | Statement Coverage |
|---|---|---:|---:|
| `app/services/pipeline_parallel/pytorch_split_engine.py` | `pipeline_parallel` | 304 | **13%** |
| `app/services/paged_kv/pytorch_adapter.py` | `paged_kv` | 313 | **16%** |
| `app/services/paged_kv/model_loader.py` | `paged_kv` | 404 | **22%** |
| `app/routes/research.py` | `research` | 256 | **23%** |
| `app/services/research/providers/searxng.py` | `research` | 121 | **31%** |
| `app/services/research/providers/api_provider.py` | `research` | 104 | **39%** |
| `app/routes/studio.py` | `studio_verifier` | 329 | **40%** |
| `app/services/observatory/engine.py` | `observatory` | 115 | **41%** |
| `app/services/vps.py` | `core_control_server` | 171 | **42%** |
| `app/routes/work.py` | `work_mode` | 544 | **43%** |
| `app/routes/watches.py` | `standing_watch` | 402 | **45%** |
| `app/services/research/telemetry.py` | `research` | 209 | **45%** |
| `app/routes/knowledge.py` | `knowledge_memory` | 425 | **47%** |
| `app/routes/tasks.py` | `projects_tasks_metrics` | 101 | **50%** |
| `app/routes/deliverables.py` | `artifacts_deliverables` | 913 | **51%** |
| `app/routes/settings.py` | `web_ui` | 95 | **52%** |
| `app/services/orchestration/code_sandbox.py` | `orchestration` | 349 | **53%** |
| `app/routes/files.py` | `file_ingestion` | 421 | **55%** |
| `app/services/observatory/alerting.py` | `observatory` | 150 | **56%** |
| `app/services/hardware_probe.py` | `machines_infrastructure` | 340 | **58%** |
| `app/routes/inference.py` | `inference_routing` | 288 | **58%** |
| `app/services/research/providers/duckduckgo.py` | `research` | 225 | **58%** |
| `app/services/artifacts/storage.py` | `artifacts_deliverables` | 363 | **63%** |
| `app/routes/machines.py` | `machines_infrastructure` | 346 | **66%** |
| `app/routes/observatory.py` | `observatory` | 300 | **69%** |

## 3. Standing Failing Test Functions (`69` Functions — Pre-Existing `AUD-0030..0035`)

| Test ID | Location | Failure Excerpt |
|---|---|---|
| `test:tests/test_adversarial_critic.py::test_evidence_repair_engine_cleans_prohibited_claims` | `tests/test_adversarial_critic.py:132` | `AssertionError: assert False is True  +  where False = DeliverableRepairResult(is_valid=False, repaired=False,` |
| `test:tests/test_deliverable_artifact_resolution.py::test_evaluate_deliverables_matches_explicit_artifacts_and_revisions` | `tests/test_deliverable_artifact_resolution.py:65` | `AssertionError: assert 'planned' == 'accepted'      - accepted   + planned` |
| `test:tests/test_end_to_end_repair.py::test_complete_intelligence_to_execution_to_knowledge_loop` | `tests/test_end_to_end_repair.py:45` | `AssertionError: assert 'error' == 'success'      - success   + error` |
| `test:tests/test_final_recovery_integrations.py::test_worker_submit_result_reconciles_conflict_for_terminal_task` | `tests/test_final_recovery_integrations.py:86` | `assert "terminal state 'cancelled'" in "Worker 'desktop-worker-01' has no active unrevoked credentials. Task e` |
| `test:tests/test_fleet_reconciliation_e2e.py::test_fleet_reconciliation_and_scheduling_invariants` | `tests/test_fleet_reconciliation_e2e.py:14` | `sqlite3.IntegrityError: worker_executions is append-only` |
| `test:tests/test_fleet_reconciliation_e2e.py::test_ui_views_fleet_reconciliation` | `tests/test_fleet_reconciliation_e2e.py:121` | `assert 'worker-A' in '<!DOCTYPE html>\n<html lang="en">\n<head>\n  <meta charset="UTF-8">\n  <meta name="viewp` |
| `test:tests/test_general_purpose_recovery.py::test_inference_prompt_evidence_formatting` | `tests/test_general_purpose_recovery.py:243` | `AssertionError: assert 'Grounded Factual Claims:' in 'You are a careful analytical assistant working for an au` |
| `test:tests/test_general_purpose_recovery.py::test_evidence_repair_engine_fixes_ungrounded_statement` | `tests/test_general_purpose_recovery.py:333` | `AssertionError: assert 'completely ...reat forever' not in '# Executive...] CISA Guide'      'completely elimi` |
| `test:tests/test_general_purpose_recovery.py::test_artifact_reuse_no_self_referential_lineage` | `tests/test_general_purpose_recovery.py:354` | `AssertionError: Found 2 self-referential rows in artifact_lineage! assert 2 == 0` |
| `test:tests/test_increment18_live_native_project_e2e.py::test_section8_complete_live_native_project_e2e` | `tests/test_increment18_live_native_project_e2e.py:217` | `AssertionError: Internal Server Error assert 500 == 200  +  where 500 = <Response [500 Internal Server Error]>` |
| `test:tests/test_increment19_fresh_variants_transfer_e2e.py::test_fresh_variants_repair_transfer_live_e2e` | `tests/test_increment19_fresh_variants_transfer_e2e.py:662` | `AssertionError: Variant variant_b_ordering_selection did not complete: {     "project_id": "prj-52db6ed4502e46` |
| `test:tests/test_increment19_general_coordinator_transfer_e2e.py::test_live_general_coordinator_cross_domain_transfer_e2e` | `tests/test_increment19_general_coordinator_transfer_e2e.py:356` | `NameError: name 'acceptance_harness' is not defined` |
| `test:tests/test_live_multistage_research_integration.py::test_live_multistage_research_lifecycle` | `tests/test_live_multistage_research_integration.py:32` | `assert '<data source="verified_knowledge_base">' in 'You are a careful analytical assistant working for an aut` |
| `test:tests/test_migration_robustness_and_backup.py::test_migration_and_backup_robustness` | `tests/test_migration_robustness_and_backup.py:50` | `AssertionError: Pre-migration backup correctly lacks software_review_items assert ('software_review_items',) i` |
| `test:tests/test_milestone2.py::test_deliverable_lifecycle_full` | `tests/test_milestone2.py:41` | `app.services.projects.ValidationError: Cannot mark deliverable 'del-f7445ca98f234ec8afadfa3561baa048' as 'acce` |
| `test:tests/test_milestone2.py::test_stage_completion_gate_and_advancement` | `tests/test_milestone2.py:275` | `app.services.projects.ValidationError: Cannot mark deliverable 'del-65b2bffb6f664bdb8e76f1f81fdf2672' as 'acce` |
| `test:tests/test_milestone2_routes.py::test_deliverable_routes_full_flow` | `tests/test_milestone2_routes.py:57` | `AssertionError: assert 'submitted' == 'accepted'      - accepted   + submitted` |
| `test:tests/test_milestone2_routes.py::test_stage_advance_route` | `tests/test_milestone2_routes.py:236` | `app.services.projects.ValidationError: Cannot mark deliverable 'del-f2abf9bac51f4494b4dcf46bbe8bf2de' as 'acce` |
| `test:tests/test_milestone5.py::test_deliverable_outcome_evaluation` | `tests/test_milestone5.py:104` | `app.services.projects.ValidationError: Cannot mark deliverable 'del-68d676d92e234eb08a1a2d8c73c75ac1' as 'acce` |
| `test:tests/test_milestone5.py::test_generate_and_publish_project_retrospective` | `tests/test_milestone5.py:151` | `app.services.projects.ValidationError: Cannot mark deliverable 'del-af3c37c611a54696b8a9e95d2c103339' as 'acce` |
| `test:tests/test_milestone5_routes.py::test_deliverable_evaluate_route` | `tests/test_milestone5_routes.py:103` | `app.services.projects.ValidationError: Cannot mark deliverable 'del-0cd1f3bd66ff4131880217c86ee91b10' as 'acce` |
| `test:tests/test_milestone_2_acceptance.py::test_milestone_2_full_acceptance_flow` | `tests/test_milestone_2_acceptance.py:37` | `assert 0 == 1` |
| `test:tests/test_orchestrator_core.py::test_full_vertical_slice_autonomy2` | `tests/test_orchestrator_core.py:37` | `AssertionError: assert 'BLOCKED' == 'COMPLETED'      - COMPLETED   + BLOCKED` |
| `test:tests/test_orchestrator_project_isolation.py::test_non_telemetry_project_report_assembly_and_evaluation` | `tests/test_orchestrator_project_isolation.py:295` | `AssertionError: Report evaluation failed: [{'name': 'document_non_empty', 'passed': True, 'detail': 'document ` |
| `test:tests/test_orchestrator_routes.py::test_api_flow_plan_approve_start_complete` | `tests/test_orchestrator_routes.py:72` | `AssertionError: BLOCKED assert 'BLOCKED' == 'COMPLETED'      - COMPLETED   + BLOCKED` |
| `test:tests/test_orchestrator_units.py::test_level1_requires_per_task_approval_then_completes` | `tests/test_orchestrator_units.py:339` | `AssertionError: assert 'BLOCKED' == 'COMPLETED'      - COMPLETED   + BLOCKED` |
| `test:tests/test_orchestrator_units.py::test_pause_stops_dispatch_and_resume_continues` | `tests/test_orchestrator_units.py:399` | `AssertionError: assert 'BLOCKED' == 'COMPLETED'      - COMPLETED   + BLOCKED` |
| `test:tests/test_orchestrator_units.py::test_failure_retries_with_backoff_then_blocks_and_manual_retry` | `tests/test_orchestrator_units.py:428` | `AssertionError: assert 'BLOCKED' == 'COMPLETED'      - COMPLETED   + BLOCKED` |
| `test:tests/test_orchestrator_units.py::test_completion_requires_validated_deliverable_not_just_exit_codes` | `tests/test_orchestrator_units.py:582` | `AssertionError: assert 'BLOCKED' == 'COMPLETED'      - COMPLETED   + BLOCKED` |
| `test:tests/test_orchestrator_units.py::test_lease_expiry_then_redelivery` | `tests/test_orchestrator_units.py:609` | `AssertionError: assert 'BLOCKED' == 'COMPLETED'      - COMPLETED   + BLOCKED` |
| `test:tests/test_orchestrator_units.py::test_controller_restart_recovery_resumes_from_database` | `tests/test_orchestrator_units.py:622` | `AssertionError: assert 'BLOCKED' == 'COMPLETED'      - COMPLETED   + BLOCKED` |
| `test:tests/test_orchestrator_units.py::test_task_budget_blocks_and_expansion_requires_approval` | `tests/test_orchestrator_units.py:656` | `AssertionError: assert 'BLOCKED' == 'COMPLETED'      - COMPLETED   + BLOCKED` |
| `test:tests/test_orchestrator_units.py::test_replan_creates_new_revision_and_preserves_accepted_work` | `tests/test_orchestrator_units.py:680` | `AssertionError: assert 'BLOCKED' == 'COMPLETED'      - COMPLETED   + BLOCKED` |
| `test:tests/test_orchestrator_units.py::test_artifact_download_blocks_traversal_and_tampering` | `tests/test_orchestrator_units.py:747` | `IndexError: list index out of range` |
| `test:tests/test_orchestrator_units.py::test_artifact_checksum_mismatch_detected` | `tests/test_orchestrator_units.py:761` | `IndexError: list index out of range` |
| `test:tests/test_orchestrator_units.py::test_report_labels_ai_content_as_unverified_not_telemetry` | `tests/test_orchestrator_units.py:771` | `IndexError: list index out of range` |
| `test:tests/test_orchestrator_units.py::test_deliverable_acceptance_at_level2_is_audited` | `tests/test_orchestrator_units.py:789` | `AssertionError: assert ('planned' == 'accepted'      - accepted   + planned)` |
| `test:tests/test_orchestrator_units.py::test_level1_requires_human_deliverable_acceptance` | `tests/test_orchestrator_units.py:797` | `AssertionError: assert 'BLOCKED' == 'EVALUATING'      - EVALUATING   + BLOCKED` |
| `test:tests/test_phase7_phase8_acceptance.py::test_phase7_nonprofit_cybersecurity_acceptance` | `tests/test_phase7_phase8_acceptance.py:344` | `app.services.worker.TaskAuthorizationError: Physical worker 'desktop-worker-01' missing required machine regis` |
| `test:tests/test_phase7_phase8_acceptance.py::test_phase8_food_bank_strategy_regression` | `tests/test_phase7_phase8_acceptance.py:487` | `AssertionError: Expected 4 food bank deliverables, found 2 assert 2 == 4  +  where 2 = len([{'id': 'art-c441e9` |
| `test:tests/test_phase7_phase8_acceptance.py::test_phase8_community_solar_feasibility_regression` | `tests/test_phase7_phase8_acceptance.py:549` | `AssertionError: Expected 4 solar deliverables, found 3 assert 3 == 4  +  where 3 = len([{'id': 'art-98e07335d3` |
| `test:tests/test_real_world_acceptance_task4.py::test_real_world_task4_autonomous_self_healing` | `tests/test_real_world_acceptance_task4.py:52` | `AssertionError: assert 'BLOCKED' == 'REJECTED'      - REJECTED   + BLOCKED` |
| `test:tests/test_stage01_security.py::test_worker_cannot_obtain_execution_authority_solely_without_lease` | `tests/test_stage01_security.py:227` | `assert 403 == 409  +  where 403 = <Response [403 Forbidden]>.status_code` |
| `test:tests/test_stage01_security.py::test_legacy_direct_assignment_rules` | `tests/test_stage01_security.py:259` | `assert 403 == 200  +  where 403 = <Response [403 Forbidden]>.status_code` |
| `test:tests/test_stage03_execution.py::test_research_report_missing_citations_fails_grounding_acceptance` | `tests/test_stage03_execution.py:343` | `AssertionError: assert 'BLOCKED' == 'REJECTED'      - REJECTED   + BLOCKED` |
| `test:tests/test_stage03_execution.py::test_grounded_research_report_with_citations_passes_acceptance` | `tests/test_stage03_execution.py:366` | `assert False is True` |
| `test:tests/test_stage03_execution.py::test_end_to_end_deliverable_gate_allows_completion_only_on_acceptance` | `tests/test_stage03_execution.py:431` | `AssertionError: assert 'BLOCKED' == 'COMPLETED'      - COMPLETED   + BLOCKED` |
| `test:tests/test_stage03_execution_safety.py::test_cannot_bypass_execution_restriction_via_deliverable_acceptance` | `tests/test_stage03_execution_safety.py:142` | `AssertionError: assert 'SOFTWARE_ACC...CE_UNVERIFIED' == 'SECURE_EXECUTION_UNAVAILABLE'      - SECURE_EXECUTIO` |
| `test:tests/test_stage03_execution_safety.py::test_research_report_invented_citation_rejected` | `tests/test_stage03_execution_safety.py:472` | `AssertionError: assert 'BLOCKED' == 'REJECTED'      - REJECTED   + BLOCKED` |
| `test:tests/test_stage03_execution_safety.py::test_research_report_cross_run_contamination_rejected` | `tests/test_stage03_execution_safety.py:498` | `AssertionError: assert 'BLOCKED' == 'REJECTED'      - REJECTED   + BLOCKED` |
| `test:tests/test_stage03_execution_safety.py::test_completion_records_tested_criteria_and_evidence` | `tests/test_stage03_execution_safety.py:597` | `AssertionError: assert 'BLOCKED' == 'COMPLETED'      - COMPLETED   + BLOCKED` |
| `test:tests/test_stage04_research_integrity.py::TestCitationValidationAndZeroCitationRejection.test_evaluate_report_zero_citations_rejected` | `tests/test_stage04_research_integrity.py:254` | `AssertionError: assert 'BLOCKED' == 'REJECTED'      - REJECTED   + BLOCKED` |
| `test:tests/test_stage04_research_integrity.py::TestResearchRunIsolation.test_evaluate_report_rejects_cross_run_source_contamination` | `tests/test_stage04_research_integrity.py:518` | `AssertionError: assert 'BLOCKED' == 'REJECTED'      - REJECTED   + BLOCKED` |
| `test:tests/test_stage04_review_corrections.py::TestCitationGroundingInDeliverables.test_deliverable_evaluator_rejects_report_with_contradicted_citations` | `tests/test_stage04_review_corrections.py:238` | `AssertionError: assert 'BLOCKED' == 'REJECTED'      - REJECTED   + BLOCKED` |
| `test:tests/test_stage04_review_corrections.py::TestCitationGroundingInDeliverables.test_deliverable_evaluator_routes_unverified_claims_to_human_review` | `tests/test_stage04_review_corrections.py:264` | `AssertionError: assert 'BLOCKED' == 'NEEDS_HUMAN_REVIEW'      - NEEDS_HUMAN_REVIEW   + BLOCKED` |
| `test:tests/test_stage04_review_corrections.py::TestDeliverableCompletionGateFourEntailmentStates.test_entailment_supported_passes_completion_gate` | `tests/test_stage04_review_corrections.py:699` | `AssertionError: assert 'BLOCKED' == 'ACCEPTED'      - ACCEPTED   + BLOCKED` |
| `test:tests/test_stage04_review_corrections.py::TestDeliverableCompletionGateFourEntailmentStates.test_entailment_contradicted_blocks_and_rejects_completion_gate` | `tests/test_stage04_review_corrections.py:741` | `AssertionError: assert 'BLOCKED' == 'REJECTED'      - REJECTED   + BLOCKED` |
| `test:tests/test_stage04_review_corrections.py::TestDeliverableCompletionGateFourEntailmentStates.test_entailment_insufficient_evidence_blocks_and_rejects_completion_gate` | `tests/test_stage04_review_corrections.py:775` | `AssertionError: assert 'BLOCKED' == 'REJECTED'      - REJECTED   + BLOCKED` |
| `test:tests/test_stage04_review_corrections.py::TestDeliverableCompletionGateFourEntailmentStates.test_entailment_unverified_requires_human_review` | `tests/test_stage04_review_corrections.py:811` | `AssertionError: assert 'BLOCKED' == 'NEEDS_HUMAN_REVIEW'      - NEEDS_HUMAN_REVIEW   + BLOCKED` |
| `test:tests/test_stage08c1_loop_detection.py::test_diagnostics_api_surfaces_loop_details` | `tests/test_stage08c1_loop_detection.py:469` | `assert 401 == 200  +  where 401 = <Response [401 Unauthorized]>.status_code` |
| `test:tests/test_stage08c4_benchmarking.py::test_queue_depth_scaling_and_wait_time` | `tests/test_stage08c4_benchmarking.py:150` | `AssertionError: Lease query too slow: 48.09 ms assert 48.09170006774366 < 25.0` |
| `test:tests/test_strict_contract_evaluator.py::test_evaluate_contract_perfect_fulfillment` | `tests/test_strict_contract_evaluator.py:74` | `assert False is True` |
| `test:tests/test_strict_contract_evaluator.py::test_evaluate_contract_catches_negative_constraint_violation` | `tests/test_strict_contract_evaluator.py:95` | `AssertionError: assert 'BLOCKED' == 'REJECTED'      - REJECTED   + BLOCKED` |
| `test:tests/test_strict_contract_evaluator.py::test_evaluate_contract_catches_arithmetic_discrepancy` | `tests/test_strict_contract_evaluator.py:118` | `AssertionError: assert 'BLOCKED' == 'REJECTED'      - REJECTED   + BLOCKED` |
| `test:tests/test_strict_contract_evaluator.py::test_evaluate_deliverable_acceptance_integration` | `tests/test_strict_contract_evaluator.py:151` | `AssertionError: assert 'BLOCKED' in ('FULFILLED', 'QUALIFIED_FULFILLMENT')` |
| `test:tests/test_ui_states.py::test_ui_state_zero_machines` | `tests/test_ui_states.py:16` | `assert 'No Machines Registered Yet' in '<!DOCTYPE html>\n<html lang="en">\n<head>\n  <meta charset="UTF-8">\n ` |
| `test:tests/test_worker_reliability.py::test_expired_lease_reconciliation_open_task` | `tests/test_worker_reliability.py:76` | `assert 409 == 200  +  where 409 = <Response [409 Conflict]>.status_code` |
| `test:tests/test_worker_reliability.py::test_expired_lease_conflict_preservation` | `tests/test_worker_reliability.py:137` | `assert 409 == 200  +  where 409 = <Response [409 Conflict]>.status_code` |
| `test:tests/test_worker_reliability.py::test_offline_buffer_flush_reconciled_conflict_clears_queue` | `tests/test_worker_reliability.py:216` | `assert 0 == 1` |
