from findings_data import add

add(id="AUD-0030", title="No green test baseline: 68 tests fail deterministically at both `f82f51b` (pre-Increment 24) and HEAD",
    severity="HIGH", category="Testing", confidence="Confirmed", subsystem="Test suite / Orchestrator / Evaluator / Worker auth",
    files=["raw/pytest_full.txt", "raw/failure_clusters.json", "raw/pytest_failed_rerun_head.txt", "raw/pytest_failed_rerun_baseline_f82f51b_v2.txt"],
    what="Full run (excluding the 2 torch modules): 1,503 tests, 1,421 passed, 72 failed, 10 skipped (18m19s). Re-running only the 72 failures: 68 fail again at HEAD and the *identical* 68 fail at a clean `git archive` of `f82f51b`; 4 pass in isolation (see AUD-0035). Increment 24 introduced none of them (its own 5 tests pass).",
    evidence="Commands: `pytest tests -q --ignore=<2 torch modules>` -> exit 1; `pytest <72 ids>` at HEAD -> `68 failed, 4 passed`; same at extracted f82f51b -> `68 failed, 4 passed`; set difference empty (PowerShell Compare-Object).",
    expected="A clean baseline so a new failure is an immediate regression signal.",
    actual="Any regression in orchestration, evaluation, deliverable gating, or worker authorization is invisible among 68 standing failures; the project's repeated 'all tests pass' claims apply only to selected subsets.",
    impact="The core orchestrator/evaluator subsystems have no trustworthy automated regression coverage.",
    root_cause="Later security hardening stages changed contracts (provenance binding, deliverable gates, worker credentials, evaluator decisions) without updating older tests/fixtures; see AUD-0031..AUD-0036 for the distinct causes.",
    remediation="Triage each failure cluster (AUD-0031..0036) as either stale test (update) or product regression (fix code), then require a green baseline in CI.",
    steps=["Work cluster by cluster using raw/failure_clusters.json.", "For each: decide test-stale vs product-regression with the owner (decision items below).", "Re-run full suite; record new baseline count."],
    prereqs="Fix AUD-0003 so the suite collects.", regression_risk="Medium: touching evaluator/orchestrator semantics.",
    verification="`pytest tests -q` exits 0 (or only explicitly-marked live tests are deselected).", effort="XL", priority="P1")

add(id="AUD-0031", title="Orchestrator happy-path tests blocked by `native_output_provenance` rejection of simulated worker output",
    severity="HIGH", category="Testing", confidence="High confidence", subsystem="Orchestrator engine / test harness",
    files=["tests/test_orchestrator_units.py (14 failures)", "tests/test_orchestrator_core.py", "tests/test_orchestrator_routes.py", "tests/test_orchestrator_project_isolation.py", "tests/test_real_world_acceptance_task4.py"],
    what="The 11-test `run state BLOCKED != COMPLETED` cluster (plus related IndexError/BLOCKED variants) share one mechanism. Probe of `test_level1_requires_per_task_approval_then_completes`: 3 of 4 tasks accepted; `assemble_report` failed with `native_output_provenance: controller/run/task/lease/execution/artifact binding required`, run -> BLOCKED.",
    evidence="Custom pytest plugin (raw/probe_plugin.py) dumped orchestration_runs/tasks/events after failure: raw/orch_probe_output.txt.",
    expected="Either the fixture supplies provenance-bound output, or the provenance rule is the intended behavior and fixtures are updated.",
    actual="Fixtures simulate worker results without lease/execution/artifact binding, which hardened controller code now correctly rejects.",
    impact="The orchestrator state machine (enabled in production: QC_ORCHESTRATOR_ENABLED=1) has no passing end-to-end tests. Production use with real, provenance-bound workers is not disproven, but also not covered by these tests. Earlier live project runs reported in docs/ suggest the real path works (not re-verified in this audit).",
    root_cause="Test harness predates provenance hardening (Audit R2/Stage 01-02).",
    remediation="Update the `pump`/`ready_run` harness to create real lease + execution + artifact bindings via the worker API helpers, rather than weakening the provenance check.",
    steps=["Read tests/test_orchestrator_units.py `pump` and the worker submit helpers.", "Build a fixture that registers a worker credential, leases the task, and submits the result through `worker.submit_task_result` with matching lease/idempotency key.", "Re-run the 11+3 related tests; fix any genuine failures found."],
    prereqs="None", regression_risk="Low if production code is untouched. Do NOT relax native_output_provenance to make tests pass.",
    verification="All tests in tests/test_orchestrator_*.py pass.", effort="L", priority="P1")

add(id="AUD-0032", title="Evaluator returns `BLOCKED` where tests (and prior behavior) expect `REJECTED`/`ACCEPTED`/`NEEDS_HUMAN_REVIEW`",
    severity="MEDIUM", category="Broken Feature", confidence="Suspected", subsystem="Evaluator / deliverable acceptance gate",
    files=["app/services/orchestration/evaluator.py:112,603,792,907,956", "tests/test_stage03_execution.py", "tests/test_stage03_execution_safety.py", "tests/test_stage04_research_integrity.py", "tests/test_stage04_review_corrections.py", "tests/test_strict_contract_evaluator.py"],
    what="Clusters: `'BLOCKED' == 'REJECTED'` (11), `'BLOCKED' == 'NEEDS_HUMAN_REVIEW'` (2), `'BLOCKED' == 'ACCEPTED'` (1), `assert False is True` (2), `BLOCKED in (FULFILLED, QUALIFIED_FULFILLMENT)` (1). evaluator.py:112 returns BLOCKED when `not has_data` and schema/execution checks pass.",
    evidence="Failure clusters in raw/failure_clusters.json; code read at evaluator.py:112. Individual tracebacks not each root-caused.",
    expected="Documented decision matrix for the evaluator; tests aligned with it.",
    actual="Citation/grounding/contract tests now land on BLOCKED, which changes whether a deliverable can be rejected, reviewed, or accepted.",
    impact="If BLOCKED is unintended, deliverables that should be rejected or sent to human review are parked instead; if intended, ~17 tests assert obsolete semantics.",
    root_cause="Semantic drift between evaluator hardening and Stage 03/04 tests (suspected: BLOCKED added for missing-data/unavailable-execution cases).",
    remediation="Product owner confirms the intended decision table; then either update the 17 tests or restore REJECTED/NEEDS_HUMAN_REVIEW paths in evaluator.py.",
    steps=["Write the decision table (inputs -> ACCEPTED/REJECTED/BLOCKED/NEEDS_HUMAN_REVIEW) in docs/.", "Compare against each failing test's scenario.", "Fix code or tests accordingly; add table-driven test."],
    prereqs="Owner decision.", regression_risk="Medium-High: acceptance gating is a core safety control.", verification="Table-driven evaluator tests pass.", effort="L", priority="P2",
    decision="REQUIRES PRODUCT DECISION: is `BLOCKED` the intended outcome for these scenarios?")

add(id="AUD-0033", title="Deliverable acceptance now requires a verified backing artifact; older milestone tests build deliverables without one",
    severity="MEDIUM", category="Testing", confidence="High confidence", subsystem="Deliverables service",
    files=["app/services/deliverables.py:286-292", "tests/test_milestone2.py", "tests/test_milestone2_routes.py", "tests/test_milestone5.py", "tests/test_milestone5_routes.py", "tests/test_milestone_2_acceptance.py", "tests/test_deliverable_artifact_resolution.py"],
    what="6 failures raise `ValidationError: Cannot mark deliverable ... as 'accepted' without a verified backing artifact or completed verification contract` (+ related 'planned == accepted' / 'submitted == accepted' assertions).",
    evidence="Traceback at deliverables.py:291; failure cluster of 6 plus 4 related.", expected="Fixtures create a verified artifact before accepting (the security rule is sound).",
    actual="Legacy Milestone-2 fixtures bypass artifact verification.", impact="Milestones 2/5 deliverable lifecycle has no passing test.", root_cause="AUD-04 hardening (artifact-backed acceptance) not propagated to fixtures.",
    remediation="Add a test helper `make_verified_artifact(project_id)` and use it in these tests.", steps=["Create helper in tests/helpers.", "Update the ten tests."], prereqs="None", regression_risk="Low (tests only).",
    verification="Listed tests pass.", effort="M", priority="P2")

add(id="AUD-0034", title="Individual broken tests: missing import (`acceptance_harness`), obsolete fault-injection request, outdated assertions",
    severity="LOW", category="Testing", confidence="Confirmed", subsystem="Test suite",
    files=["tests/test_increment19_general_coordinator_transfer_e2e.py:461", "tests/test_increment18_live_native_project_e2e.py", "tests/test_migration_robustness_and_backup.py:243", "tests/test_stage08c1_loop_detection.py:499", "tests/test_general_purpose_recovery.py", "tests/test_live_multistage_research_integration.py", "tests/test_worker_reliability.py", "tests/test_stage01_security.py"],
    what="(a) increment19 test references `acceptance_harness` without importing it (NameError). (b) increment18 e2e posts fault-injection parameters the API now rejects (`prohibited`). (c) migration-backup test asserts `software_review_items` is absent from a pre-migration backup but it exists. (d) diagnostics test gets 401 instead of 200. (e) prompt-format tests expect markers (`Grounded Factual Claims:`, `<data source=\"verified_knowledge_base\">`) no longer emitted. (f) worker tests expect old error messages ('terminal state cancelled') but get credential errors.",
    evidence="Tracebacks in raw/junit.xml; tail excerpts in this audit's notes.", expected="Tests track current contracts.", actual="Stale assertions/imports.",
    impact="Loss of coverage for worker reliability, backup/restore migration, loop-detection diagnostics.", root_cause="Test upkeep lag.",
    remediation="Fix each test individually; for (c) and (d) first confirm whether the product behavior or the assertion is wrong.",
    steps=["Add `from app.services.orchestration import acceptance_harness` to the increment19 test.", "Investigate (c): backup test may be polluted by a shared session DB (see AUD-0035).", "Investigate (d): diagnostics endpoint auth — confirm intended auth and update fixture."], prereqs="None", regression_risk="Low", verification="Each test passes individually and in full run.", effort="M", priority="P3")

add(id="AUD-0035", title="Test isolation: one session-scoped SQLite DB shared by all 1,500 tests causes order-dependent results",
    severity="MEDIUM", category="Testing", confidence="High confidence", subsystem="tests/conftest.py",
    files=["tests/conftest.py:12-60", "tests/test_fleet_reconciliation_e2e.py:18", "tests/test_ui_states.py:34", "tests/test_general_purpose_recovery.py (lineage)", "tests/test_audit_r4_lifecycle_and_recovery.py"],
    what="conftest creates one temp data dir/DB per session. Four tests fail in the full run but pass when re-run on their own (fleet reconciliation x2: `DELETE FROM infrastructure_nodes` hits the append-only `worker_executions` trigger left by earlier tests; artifact lineage; cancellation-stage label). `test_ui_states::zero_machines` and the backup-schema assertion are likely further victims.",
    evidence="Failed in full run; absent from the 68 that fail in isolation (raw/pytest_failed_rerun_head.txt).", expected="Tests independent of order.", actual="State accumulates across tests.",
    impact="Flaky signal; failures depend on test ordering/selection.", root_cause="Session-scoped DB fixture without per-test cleanup.",
    remediation="Provide a per-module (or per-test) DB fixture via `QC_DATA_DIR` subdirs, or transaction rollback for tests needing a clean DB.", steps=["Add `fresh_db` fixture creating a new data dir + init_db and monkeypatching settings.", "Mark state-sensitive tests to use it."],
    prereqs="None", regression_risk="Low (slower tests).", verification="Run suite with `-p no:randomly` and with random order (pytest-randomly) — same results.", effort="M", priority="P2")

add(id="AUD-0036", title="Live-hardware/network tests are not marked or skipped, and the live GPU test failed in this run",
    severity="LOW", category="Testing", confidence="High confidence", subsystem="Live tests (GPU, fleet, research)",
    files=["tests/test_increment23_qc_gpu_worker.py::test_live_gtx_1650_super_radix_kv_reuse_schema_decoding_and_sub50ms_cancel", "tests/test_live_multistage_research_integration.py", "tests/test_increment18_live_native_project_e2e.py", "tests/test_live_web_research.py:20-21 (unregistered `integration`/`live_network` marks)"],
    what="Live tests run by default (SSH to laptop/pi, GPU worker, web research). The GPU test failed (`assert N > N`) in the full run and again in both re-runs, although it passed when run alone earlier in this session; two re-runs were executing concurrently and may have contended for the single GPU.",
    evidence="junit.xml failure; pytest warnings `Unknown pytest.mark.live_network`.", expected="Live tests opt-in via marker; hardware-timing assertions robust to contention.",
    actual="Default `pytest` depends on fleet state and GPU availability.", impact="Non-deterministic results; possible side effects on live fleet.", root_cause="No pytest.ini/marker policy.",
    remediation="Register markers, add `-m 'not live'` default in pytest.ini, make timing assertions relative/robust.", steps=["Add pytest.ini with markers and addopts.", "Mark live tests; document opt-in command."], prereqs="None", regression_risk="Low", verification="Default run makes no network/SSH/GPU calls (verify with socket-block fixture).", effort="S", priority="P2")
