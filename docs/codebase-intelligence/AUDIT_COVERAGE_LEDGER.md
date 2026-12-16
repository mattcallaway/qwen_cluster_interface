# PERSISTENT AUDIT COVERAGE LEDGER

> Indexed Commit `7fbdee16ff04` (`refactor/deliberation-phase-8-10-2026-12-15`) · Generated `2026-12-16T00:53:08.807059+00:00` · Authoritative data: `docs/codebase-intelligence/data/*.jsonl` & `index.sqlite`

## Coverage Depth Scale (Strictly Separated from Structural Indexing)

- **Level 0 — Discovered:** Inventoried in `files` / `routes`.
- **Level 1 — Structurally Indexed:** AST symbols, imports, call edges, SQL, and configs extracted by CIS.
- **Level 2 — Static Diagnostics Completed:** Automated linters/scanners (`ruff`, `bandit`, `radon`) executed.
- **Level 3 — Logic Reviewed:** Human or AI auditor manually read the implementation and evaluated business/security invariants.
- **Level 4 — Execution Path Traced:** Full end-to-end callers → service → DB → UI workflow manually verified.
- **Level 5 — Behavior Verified:** Controlled reproduction or passing targeted regression tests confirm examined behavior.

## 1. Current Coverage Summary

| Target Kind | Total Targets | Logic Reviewed (`>= L3`) | Awaiting Logic Review (`< L3`) | Stale (`is_stale=1`) |
|---|---:|---:|---:|---:|
| `feature` | 18 | **18** | **0** | 0 |
| `file` | 280 | **232** | **48** | 0 |
| `route` | 287 | **287** | **0** | 0 |

## 2. Top 35 Highest-Priority Unreviewed Production Files (Explainable Gap Ranking)

| Rank | File | Subsystem | Current Level | Gap Score | Explainable Priority Drivers |
|---:|---|---|---:|---:|---|
| 1 | `run_sonoma_recovery_acceptance.py` | `root_misc` | `L1` | **91.0** | +25: No manual logic review recorded (only structural/static indexing); +15: Runtime I/O or network boundary (routes=0, side_effects=['db_query', 'db_transaction', 'filesystem_io', 'http_client']); +6: Performs 2 SQL write query site(s); +8: Moderate-high max symbol cyclomatic complexity (CC=20); +12: Contains 2 unreviewed concurrency/lock/process primitive(s); +15: Has open audit finding(s): AUD-0014; +10: Low or unmeasured statement test coverage (unmeasured) |
| 2 | `tools/codebase_intelligence/extractors/inventory.py` | `codebase_intelligence` | `L1` | **71.0** | +25: No manual logic review recorded (only structural/static indexing); +15: Runtime I/O or network boundary (routes=0, side_effects=['db_query', 'subprocess']); +6: Imported by 3 dependent module(s); +15: High max symbol cyclomatic complexity (CC=57); +10: Low or unmeasured statement test coverage (unmeasured) |
| 3 | `tools/codebase_intelligence/update_index.py` | `codebase_intelligence` | `L1` | **69.0** | +25: No manual logic review recorded (only structural/static indexing); +15: Runtime I/O or network boundary (routes=0, side_effects=['db_query', 'subprocess']); +4: Imported by 2 dependent module(s); +15: High max symbol cyclomatic complexity (CC=61); +10: Low or unmeasured statement test coverage (unmeasured) |
| 4 | `app/services/orchestration/execution_handlers/simple_domains.py` | `orchestration` | `L2` | **67.0** | +25: No manual logic review recorded (only structural/static indexing); +2: Imported by 1 dependent module(s); +3: Performs 1 SQL write query site(s); +15: High max symbol cyclomatic complexity (CC=55); +12: Contains 1 unreviewed concurrency/lock/process primitive(s); +10: Low or unmeasured statement test coverage (unmeasured) |
| 5 | `tools/codebase_intelligence/extractors/git_history.py` | `codebase_intelligence` | `L1` | **67.0** | +25: No manual logic review recorded (only structural/static indexing); +15: Runtime I/O or network boundary (routes=0, side_effects=['db_query', 'subprocess']); +2: Imported by 1 dependent module(s); +15: High max symbol cyclomatic complexity (CC=38); +10: Low or unmeasured statement test coverage (unmeasured) |
| 6 | `tools/codebase_intelligence/validate_index.py` | `codebase_intelligence` | `L1` | **67.0** | +25: No manual logic review recorded (only structural/static indexing); +15: Runtime I/O or network boundary (routes=0, side_effects=['db_query', 'filesystem_io', 'subprocess']); +2: Imported by 1 dependent module(s); +15: High max symbol cyclomatic complexity (CC=35); +10: Low or unmeasured statement test coverage (unmeasured) |
| 7 | `tools/codebase_intelligence/schema.py` | `codebase_intelligence` | `L1` | **59.0** | +25: No manual logic review recorded (only structural/static indexing); +16: Imported by 8 dependent module(s); +8: Moderate-high max symbol cyclomatic complexity (CC=17); +10: Low or unmeasured statement test coverage (unmeasured) |
| 8 | `app/services/orchestration/verifiers.py` | `orchestration` | `L2` | **56.0** | +25: No manual logic review recorded (only structural/static indexing); +6: Imported by 3 dependent module(s); +15: High max symbol cyclomatic complexity (CC=30); +10: Low or unmeasured statement test coverage (unmeasured) |
| 9 | `app/services/orchestration/repair_policy.py` | `orchestration` | `L2` | **55.0** | +25: No manual logic review recorded (only structural/static indexing); +12: Imported by 6 dependent module(s); +8: Moderate-high max symbol cyclomatic complexity (CC=21); +10: Low or unmeasured statement test coverage (unmeasured) |
| 10 | `app/services/orchestration/domain_resolution.py` | `orchestration` | `L2` | **54.0** | +25: No manual logic review recorded (only structural/static indexing); +4: Imported by 2 dependent module(s); +15: High max symbol cyclomatic complexity (CC=25); +10: Low or unmeasured statement test coverage (unmeasured) |
| 11 | `app/services/orchestration/worker_inference.py` | `orchestration` | `L2` | **54.0** | +25: No manual logic review recorded (only structural/static indexing); +4: Imported by 2 dependent module(s); +15: High max symbol cyclomatic complexity (CC=33); +10: Low or unmeasured statement test coverage (unmeasured) |
| 12 | `tools/codebase_intelligence/analyzers/audit_coverage.py` | `codebase_intelligence` | `L1` | **54.0** | +25: No manual logic review recorded (only structural/static indexing); +4: Imported by 2 dependent module(s); +15: High max symbol cyclomatic complexity (CC=134); +10: Low or unmeasured statement test coverage (unmeasured) |
| 13 | `tools/codebase_intelligence/analyzers/features.py` | `codebase_intelligence` | `L1` | **54.0** | +25: No manual logic review recorded (only structural/static indexing); +4: Imported by 2 dependent module(s); +15: High max symbol cyclomatic complexity (CC=68); +10: Low or unmeasured statement test coverage (unmeasured) |
| 14 | `tools/codebase_intelligence/extractors/audit_importer.py` | `codebase_intelligence` | `L1` | **54.0** | +25: No manual logic review recorded (only structural/static indexing); +4: Imported by 2 dependent module(s); +15: High max symbol cyclomatic complexity (CC=68); +10: Low or unmeasured statement test coverage (unmeasured) |
| 15 | `tools/codebase_intelligence/extractors/concurrency.py` | `codebase_intelligence` | `L1` | **54.0** | +25: No manual logic review recorded (only structural/static indexing); +4: Imported by 2 dependent module(s); +15: High max symbol cyclomatic complexity (CC=27); +10: Low or unmeasured statement test coverage (unmeasured) |
| 16 | `tools/codebase_intelligence/extractors/config_env.py` | `codebase_intelligence` | `L1` | **54.0** | +25: No manual logic review recorded (only structural/static indexing); +4: Imported by 2 dependent module(s); +15: High max symbol cyclomatic complexity (CC=81); +10: Low or unmeasured statement test coverage (unmeasured) |
| 17 | `tools/codebase_intelligence/extractors/database_schema.py` | `codebase_intelligence` | `L1` | **54.0** | +25: No manual logic review recorded (only structural/static indexing); +4: Imported by 2 dependent module(s); +15: High max symbol cyclomatic complexity (CC=95); +10: Low or unmeasured statement test coverage (unmeasured) |
| 18 | `tools/codebase_intelligence/extractors/routes.py` | `codebase_intelligence` | `L1` | **54.0** | +25: No manual logic review recorded (only structural/static indexing); +4: Imported by 2 dependent module(s); +15: High max symbol cyclomatic complexity (CC=118); +10: Low or unmeasured statement test coverage (unmeasured) |
| 19 | `tools/codebase_intelligence/extractors/tests_index.py` | `codebase_intelligence` | `L1` | **54.0** | +25: No manual logic review recorded (only structural/static indexing); +4: Imported by 2 dependent module(s); +15: High max symbol cyclomatic complexity (CC=81); +10: Low or unmeasured statement test coverage (unmeasured) |
| 20 | `tools/codebase_intelligence/query_index.py` | `codebase_intelligence` | `L1` | **54.0** | +25: No manual logic review recorded (only structural/static indexing); +4: Imported by 2 dependent module(s); +15: High max symbol cyclomatic complexity (CC=121); +10: Low or unmeasured statement test coverage (unmeasured) |
| 21 | `app/services/orchestration/deliberate_benchmarks.py` | `orchestration` | `L2` | **52.0** | +25: No manual logic review recorded (only structural/static indexing); +2: Imported by 1 dependent module(s); +15: High max symbol cyclomatic complexity (CC=44); +10: Low or unmeasured statement test coverage (unmeasured) |
| 22 | `tools/codebase_intelligence/build_index.py` | `codebase_intelligence` | `L1` | **52.0** | +25: No manual logic review recorded (only structural/static indexing); +15: Runtime I/O or network boundary (routes=0, side_effects=['db_query', 'filesystem_io', 'subprocess']); +2: Imported by 1 dependent module(s); +10: Low or unmeasured statement test coverage (unmeasured) |
| 23 | `tools/codebase_intelligence/export_docs.py` | `codebase_intelligence` | `L1` | **52.0** | +25: No manual logic review recorded (only structural/static indexing); +2: Imported by 1 dependent module(s); +15: High max symbol cyclomatic complexity (CC=73); +10: Low or unmeasured statement test coverage (unmeasured) |
| 24 | `requirements.txt` | `core_control_server` | `L1` | **50.0** | +25: No manual logic review recorded (only structural/static indexing); +15: Has open audit finding(s): AUD-0004; +10: Low or unmeasured statement test coverage (unmeasured) |
| 25 | `tools/codebase_intelligence/progress.py` | `codebase_intelligence` | `L1` | **39.0** | +25: No manual logic review recorded (only structural/static indexing); +4: Imported by 2 dependent module(s); +10: Low or unmeasured statement test coverage (unmeasured) |
| 26 | `tools/codebase_intelligence/__init__.py` | `codebase_intelligence` | `L1` | **37.0** | +25: No manual logic review recorded (only structural/static indexing); +2: Imported by 1 dependent module(s); +10: Low or unmeasured statement test coverage (unmeasured) |
| 27 | `.env.example` | `core_control_server` | `L1` | **35.0** | +25: No manual logic review recorded (only structural/static indexing); +10: Low or unmeasured statement test coverage (unmeasured) |
| 28 | `.gitignore` | `core_control_server` | `L1` | **35.0** | +25: No manual logic review recorded (only structural/static indexing); +10: Low or unmeasured statement test coverage (unmeasured) |
| 29 | `app/static/css/orchestrator.css` | `web_ui` | `L1` | **35.0** | +25: No manual logic review recorded (only structural/static indexing); +10: Low or unmeasured statement test coverage (unmeasured) |
| 30 | `app/static/css/style.css` | `web_ui` | `L1` | **35.0** | +25: No manual logic review recorded (only structural/static indexing); +10: Low or unmeasured statement test coverage (unmeasured) |
| 31 | `pytest.ini` | `core_control_server` | `L1` | **35.0** | +25: No manual logic review recorded (only structural/static indexing); +10: Low or unmeasured statement test coverage (unmeasured) |
| 32 | `requirements-lock.txt` | `core_control_server` | `L1` | **35.0** | +25: No manual logic review recorded (only structural/static indexing); +10: Low or unmeasured statement test coverage (unmeasured) |
| 33 | `requirements-ml.txt` | `core_control_server` | `L1` | **35.0** | +25: No manual logic review recorded (only structural/static indexing); +10: Low or unmeasured statement test coverage (unmeasured) |
| 34 | `scripts/restart-service-as-admin.bat` | `scripts_ops` | `L1` | **35.0** | +25: No manual logic review recorded (only structural/static indexing); +10: Low or unmeasured statement test coverage (unmeasured) |
| 35 | `scripts/start-desktop-worker-hidden.vbs` | `scripts_ops` | `L1` | **35.0** | +25: No manual logic review recorded (only structural/static indexing); +10: Low or unmeasured statement test coverage (unmeasured) |

## 3. Imported Multi-Era Audit Findings (`109` Total)

| Audit Corpus | Reported Status | Count |
|---|---|---:|
| `cis_deep_audit_2026_12` | `resolved` | 40 |
| `code_audit_2026_12` | `open` | 28 |
| `code_audit_2026_12` | `resolved` | 7 |
| `remediation_2026_10` | `fixed` | 9 |
| `remediation_2026_10` | `resolved` | 4 |
| `remediation_2026_10` | `confirmed_statically` | 3 |
| `remediation_2026_10` | `partially_fixed` | 2 |
| `verified_work_2026_11` | `verified_historical` | 14 |
| `verified_work_2026_11` | `partial_open` | 2 |
