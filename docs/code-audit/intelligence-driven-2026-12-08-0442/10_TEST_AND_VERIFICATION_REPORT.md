# 10 — Test Suite, Empirical Verification & Validation Gap Report

## 1. Phase 12 Controlled Empirical Verification Results (`15/15` Reproduced at `L5`)

We executed `docs/code-audit/intelligence-driven-2026-12-08-0442/raw/verify_cis_findings.py` against `.venv\Scripts\python.exe` with `QC_DATA_DIR` isolated to a temporary directory (`isolated_temp_dir_cleaned = True`, `0` production files or live databases touched, synthetic canary env vars only). **All `15/15` checks reproduced deterministically in 5 seconds**:

| # | Finding ID | Empirical Check | Outcome |
|---:|---|---|---|
| 1 | `CIS-AUD-0001` | SSH probe %ENV_VAR% secret exfiltration | **PASS (`L5 Reproduced`)** |
| 2 | `CIS-AUD-0002` | Worker Bearer token orchestration & global artifact bypass | **PASS (`L5 Reproduced`)** |
| 3 | `CIS-AUD-0003` | Work Mode Tier-1 unsandboxed write + pytest execution | **PASS (`L5 Reproduced`)** |
| 4 | `CIS-AUD-0005` | Backup restore over WAL DB stale -wal replay corruption | **PASS (`L5 Reproduced`)** |
| 5 | `CIS-AUD-0006` | Workspace confinement allows live controller app/ directory | **PASS (`L5 Reproduced`)** |
| 6 | `CIS-AUD-0008` | Port 8091 self-block in validate_endpoint_url & get_gpu_worker_status | **PASS (`L5 Reproduced`)** |
| 7 | `CIS-AUD-0010` | Research checkpoint orchestration_runs.id FK violation drops search rows | **PASS (`L5 Reproduced`)** |
| 8 | `CIS-AUD-0013` | CitationEngine grouped [1, 2] marker bypasses entailment | **PASS (`L5 Reproduced`)** |
| 9 | `CIS-AUD-0014` | Knowledge vault category=../ directory traversal disclosure | **PASS (`L5 Reproduced`)** |
| 10 | `CIS-AUD-0016` | Unscoped list_knowledge_records leaks private scope='project' records | **PASS (`L5 Reproduced`)** |
| 11 | `CIS-AUD-0022` | Cross-module signature & tuple-unpack crashes (working_memory, deliverables, verifier) | **PASS (`L5 Reproduced`)** |
| 12 | `CIS-AUD-0025` | PagedKVManager disk-quota eviction crashes prefix match with ValueError | **PASS (`L5 Reproduced`)** |
| 13 | `CIS-AUD-0026` | pipeline_cluster_stages SQL 'no such column: id' schema crash | **PASS (`L5 Reproduced`)** |
| 14 | `CIS-AUD-0028` | ArtifactService.list_artifacts('report.pdf') FTS5 OperationalError crash | **PASS (`L5 Reproduced`)** |
| 15 | `CIS-AUD-0036/0038` | RTF UTF-16 surrogate UnicodeEncodeError & Observatory settings.database_path bug | **PASS (`L5 Reproduced`)** |

## 2. Root-Cause Diagnosis of Standing Baseline Pytest Failures

Earlier full-suite execution (`repair/audit-2026-12-08` @ `22e7f8f`) recorded `1,441 passed, 69 failed, 12 skipped`. CIS cross-referencing identified the exact root causes behind the key standing failures:

1. **`tests/test_worker_protocol.py` (`test_offline_buffer_flush_reconciled_conflict_clears_queue` & `test_expired_lease_*`)**:
   - Caused directly by real production bugs **`CIS-AUD-0017`** (`flush_offline_buffer()` breaking without `mark_flushed()` on HTTP 409/404 and `_post()` wiping credentials on 403) and **`CIS-AUD-0018`** (unincremented `attempt_count=1` and `lease_id=None` fallback).
2. **`tests/test_migration_robustness_and_backup.py` (`AUD-0034(c)`)**:
   - Confirmed by **`CIS-AUD-0040`** to be a **stale test assertion**, NOT session-DB pollution: `software_review_items` was promoted into canonical `app/migrations.py:2538`, while line `248` of the test still asserts `'software_review_items' not in tables`, and lines `277-279` hardcode an external scratch directory path.
3. **`tests/test_stage08c4_benchmarking.py::test_queue_depth_scaling_and_wait_time`**:
   - Wall-clock latency benchmark (`< 25.0 ms`) sensitive to 30-minute full-suite disk contention (`1 passed in 1.90s` in isolation).

## 3. Why `1,441` Passing Tests Missed These `40` Findings

1. **Service-Layer Unit Tests Bypassed HTTP Route Wrappers & Templates**: Tests called `ArtifactService`, `observatory/storage.py`, or `tasks.py` directly in Python, completely missing SSR HTML route omissions (`POST /deliverables/{id}/*` missing auth in `CIS-AUD-0004`, `/observatory` missing `csrf_token` in `CIS-AUD-0030`, `orchestration.py` accepting worker tokens in `CIS-AUD-0002`, and `research/index.html` inline `onclick` XSS in `CIS-AUD-0011`).
2. **Mocked Cross-Module Boundaries Hid Signature & Schema Drift**: Mocking `SearchManager` or `load_protected_holdout_suite` hid `FOREIGN KEY constraint failed` (`CIS-AUD-0010`), 3-tuple vs 2-tuple unpack `ValueError` (`CIS-AUD-0022`), `no such column: id` (`CIS-AUD-0026`), and port `8091` self-blocking (`CIS-AUD-0008`).
3. **Clean-Directory Restore Fixtures Missed Live WAL State**: Backup tests restored into fresh empty temp directories (`target_dir` with no pre-existing `qwen_collective.db-wal`), completely missing stale WAL frame replay corruption (`CIS-AUD-0005`).
4. **Happy-Path Punctuation & Single-Thread Inputs**: Artifact search tests queried plain words (`"report"`) rather than realistic filenames (`"report.pdf"`, `CIS-AUD-0028`), citation tests used single `[1]` rather than grouped `[1, 2]` (`CIS-AUD-0013`), and lease/GPU tests ran sequentially rather than racing threads (`CIS-AUD-0018`, `CIS-AUD-0020`, `CIS-AUD-0021`).
