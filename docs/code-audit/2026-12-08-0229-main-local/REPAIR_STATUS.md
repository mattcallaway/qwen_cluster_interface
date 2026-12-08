# REPAIR STATUS — Qwen Collective (`repair/audit-2026-12-08`)

> Audit Run: `2026-12-08-0229-main-local` · Base Commit (`main` & rollback tag `pre-repair-2026-12-08`): `05ad9883b4ba3008405515fb2c95a69af6fc15b4` · Active Repair Branch: `repair/audit-2026-12-08`

## 1. Rollback & Branch Topology

- **Production / Mainline (`main`):** Untouched at `05ad9883b4ba3008405515fb2c95a69af6fc15b4` (matches `origin/main`).
- **Rollback Anchor Tag (`pre-repair-2026-12-08`):** Pinned to `05ad9883b4ba3008405515fb2c95a69af6fc15b4`.
- **Active Repair Branch (`repair/audit-2026-12-08`):** Local branch containing the committed audit package (`da432b9`), Batch 1 repairs (`eb918b2`..`72bd6c6`), and post-Batch-1 full-suite verification evidence.
- **Pre-existing Stashes & Untracked Workspace Files:** `stash@{0}`, `stash@{1}`, and ~192 untracked historical deliverables/scripts in the repo root remain untouched.
- **Live Windows Service (`QwenCollective` on `127.0.0.1:8000`):** Not restarted yet; merge `repair/audit-2026-12-08` -> `main` and run elevated `Restart-Service QwenCollective` only when ready to deploy.

---

## 2. Progress Summary

| Metric | Total | Done | Partial | Remaining |
|---|---:|---:|---:|---:|
| **Audit Findings (`AUD-*`)** | 35 | **7** | 0 | **28** |
| **Repair Tasks (`RT-*`)** | 29 | **5** | **1** (`RT-F1`) | **23** (+ `RT-F1` live-marker opt-in) |
| **Deterministic Standing Test Failures** | 68 (at `05ad988`) | **2 fixed** (`AUD-0001`) | — | **66** |
| **New Regression Tests Added** | — | **17 passing** (+ 2 clean module skips) | — | — |

---

## 3. What Has Been Done (Batch 1 — Completed & Full-Suite Verified)

| Commit | Task(s) | Finding(s) Resolved | Files Changed | Verification |
|---|---|---|---|---|
| `da432b9` | Audit baseline | Documented `AUD-0001..AUD-0040` | `docs/code-audit/2026-12-08-0229-main-local/**` | Automated QA: `0` broken links, `0` invalid line refs, `0` secrets |
| `eb918b2` | **RT-F1** *(partial)* | **AUD-0003** *(collection crash)*; marker registration for `AUD-0036` | `pytest.ini` (new), `requirements-ml.txt` (new), `tests/test_increment17_comprehensive_verification.py`, `tests/test_paged_kv_real_model_authority.py` | `pytest tests --collect-only -q` collects all modules in `3.97s` with `0` errors (no `--ignore` flags required) |
| `a58fa40` | **RT-B1** *(done)* | **AUD-0001** | `app/services/metrics.py`, `tests/test_milestone3.py`, `tests/test_audit_repairs_2026_12.py` (new) | Removed crashing `Path(ref)` call; path/free-text evidence refs safely downgrade to `"unverified"` instead of raising `NameError` or laundering local files as `"verified"`. Fixed `2` standing baseline suite crashes (`34 passed` in targeted metric suites) |
| `92796b6` | **RT-B3** *(done)*, **RT-E3** *(done)* | **AUD-0019**, **AUD-0020**, **AUD-0018** | `app/routes/work.py`, `app/services/orchestration/file_ingestion.py`, `tests/test_audit_repairs_2026_12.py` | `/work/create` surfaces multipart/upload errors via `/work?error=...` and deletes newly ingested files if a later upload or `create_work_session` fails; `ingested_files_fts` `MATCH` is scoped by `AND file_id IN (...)` in SQL and windows excerpts around query-term clusters (`_excerpt_for_query`) |
| `d499e31` | **RT-D5** *(done)* | **AUD-0015** | `app/services/orchestration/standing_watch.py`, `tests/test_audit_rt_d5_feed_xml.py` (new) | Replaced stdlib `xml.etree` + 4 KiB prefix scan with `defusedxml.ElementTree.fromstring`, rejecting `DOCTYPE`/`ENTITY` anywhere in RSS/Atom payloads (`10 passed`) |
| `72bd6c6` | **RT-A4** *(done)* | **AUD-0038** | `app/templates/chat.html`, `app/templates/observatory.html`, `tests/test_audit_rt_a4_template_escaping.py` (new) | Added `esc()` HTML-escaping helper for all dynamic `innerHTML` interpolations and replaced inline JS `onclick="acknowledgeAlert('${a.id}')"` with `data-alert-id` + `this.dataset.alertId` (`6 passed` + `node --check` exit `0` + `37 passed` route tests) |

### Post-Batch-1 Full Test Suite Verification

Command executed cleanly with **zero `--ignore` workarounds**:

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q -p no:cacheprovider --junitxml="docs\code-audit\2026-12-08-0229-main-local\raw\junit_after_batch1.xml"
```

| Metric | Pre-Repair Baseline (`raw/junit.xml`) | Post-Batch-1 (`raw/junit_after_batch1.xml`) | Delta |
|---|---:|---:|---|
| Collection workarounds needed | `2` `--ignore` flags required (`AUD-0003`) | **`0`** | Fixed (`eb918b2`) |
| JUnit test records | `1,503` | **`1,522`** | `+17` new regression tests, `+2` cleanly skipped `torch` modules |
| **Passed** | `1,421` | **`1,441`** | **`+20` passing** |
| **Failed** | `72` (`68` deterministic + `4` order/live flakes) | **`69`** (`66` deterministic + `3` order/contention flakes) | **`-3` total failures (`-2` deterministic)** |
| **Skipped** | `10` | **`12`** | `+2` (`torch`-gated modules) |
| New regressions from Batch 1 | — | **`0`** | Verified |

- **Baseline tests newly passing (`4`):**
  1. `tests/test_milestone3.py::test_metric_observations_immutability` *(deterministic fix via `RT-B1` / `AUD-0001`)*
  2. `tests/test_milestone3_routes.py::test_observation_create_and_correction_flow` *(deterministic fix via `RT-B1` / `AUD-0001`)*
  3. `tests/test_increment23_qc_gpu_worker.py::test_live_gtx_1650_super_radix_kv_reuse_schema_decoding_and_sub50ms_cancel` *(live hardware test that flaked under baseline contention, passed here)*
  4. `tests/test_audit_r4_lifecycle_and_recovery.py::test_aud11a_cancellation_stages_1_to_6_and_8_against_controllable_http_server` *(timing test that flaked in baseline, passed here)*
- **Contention flake check (`1`):**
  - `tests/test_stage08c4_benchmarking.py::test_queue_depth_scaling_and_wait_time` asserted SQLite lease latency `< 25.0 ms` and recorded `48.09 ms` under full-suite disk contention; immediately rerun in isolation -> **`1 passed in 1.90s`**.
- **Tracked-file side-effect cleanup (`AUD-0040`):**
  - Restored `vps_agent/research_runtime/retrieval.py`, `vps_agent/research_runtime/runtime-manifest.json`, and `docs/verified-work/evidence/audit-live-interruption-checks-20261105.json` via `git checkout --` after the suite finished. *(Must repeat after every full suite run until `RT-F9` is completed.)*

---

## 4. What Still Needs To Be Repaired (`28` Open Findings / `23.5` Remaining Tasks)

### Batch 2 — High-Priority Application, Security & Dependency Repairs (Recommended Next)

| Task | Priority / Effort | Finding(s) | Summary of Required Repair | Notes / Prereqs |
|---|---|---|---|---|
| **RT-A3** | P1 / M | `AUD-0016` | Compute numeric column summaries over full tabular data *before* applying the `2,500`-row cap; record and surface `truncated` / `source_row_count` / `source_sheet_count` / `source_section_count` in `file_ingestion.py`, `/files/{id}` UI, and Work Mode deliverables. | Pure first-party fix in Increment 24 ingestion pipeline. |
| **RT-B2** | P2 / M | `AUD-0017` | Parse `xl/styles.xml` (`cellXfs` + `numFmts`) in `_parse_xlsx` and convert Excel date/datetime serial numbers (including `1900` leap-year bug & `1904` workbook epoch) into ISO-8601 strings instead of raw integers like `45292`. | Pure first-party fix in `file_ingestion.py`. |
| **RT-A1** | P1 / M | `AUD-0002` *(HIGH)* | Extract `known_hosts` host-key verification from `hardware_probe.py` into a shared helper (`app/services/ssh_hostkeys.py`) and switch `protected_repo_verifier._ssh_client` from `paramiko.AutoAddPolicy()` to `RejectPolicy()`. | **Operational prerequisite:** confirm `qwen-laptop` host key is present in `QC_KNOWN_HOSTS_PATH` / `~/.ssh/known_hosts` first so Studio sandbox verification does not fail closed. |
| **RT-A2** | P1 / S | `AUD-0037` | Test-upgrade `pypdf` (6.21.1 -> patched), `certifi`, `soupsieve`, `opentelemetry-api`, and `filelock` in a cloned venv first, verify `pip-audit` reports `0` advisories and Increment 24 + research extraction tests pass, then promote. | Resolves 58 installed-package advisories (including 10 in `pypdf`). |

### Batch 3 — Test Suite Isolation & Reaching a `0`-Failure Green Baseline (`AUD-0030`)

| Task | Priority / Effort | Finding(s) | Summary of Required Repair | Decision / Constraint |
|---|---|---|---|---|
| **RT-F1** *(remainder)* | P1 / S | `AUD-0036` | Apply `@pytest.mark.live` / `gpu` / `live_network` to live hardware/SSH/internet tests and default-exclude or serialize them so full runs don't flake on GPU/disk contention. | Markers already registered in `pytest.ini` (`eb918b2`). |
| **RT-F5** | P2 / M | `AUD-0035` | Replace the single session-wide shared SQLite DB in `tests/conftest.py` with a fast per-module (or template-copied) fresh DB fixture to eliminate cross-test state pollution (~4 order-dependent failures). | Measure runtime overhead; template-file copy keeps migration cost one-time. |
| **RT-F3** | P2 / M | `AUD-0033` | Add a `make_verified_artifact` test helper and update ~10 legacy Milestone 2/5 deliverable tests so deliverables satisfy `deliverables.py:291` backing-artifact verification. | Do **not** weaken production deliverable provenance checks. |
| **RT-F4** | P3 / M | `AUD-0034` | Fix ~15 individually stale tests: missing `import acceptance_harness` in `test_increment19_general_coordinator_transfer_e2e.py:461`, obsolete prohibited fault-injection args in `test_increment18_live_native_project_e2e.py`, `/api/v1/system/diagnostics` auth header, prompt marker assertions, worker credential assertions, backup table assertion. | Verify each test against current intended route/contract behavior. |
| **RT-F2** | P1 / L | `AUD-0031` *(HIGH)* | Update the simulated worker `pump` test harness in `test_orchestrator_*` (~18 tests) to mint real controller/run/task/lease/execution/artifact bindings satisfying `native_output_provenance`. | **Never weaken `native_output_provenance` in production code.** |
| **RT-B4** | P2 / L | `AUD-0032` | Align `app/services/orchestration/evaluator.py` (`BLOCKED`) vs ~17 Stage 03/04/contract tests expecting `REJECTED` / `NEEDS_HUMAN_REVIEW` / `ACCEPTED`. | **Owner Decision Required:** confirm authoritative evaluator status matrix before editing code or tests. |
| **RT-F9** | P2 / S | `AUD-0040` | Redirect `test_audit_r4_live_interruption_checks.py:60` and `test_native_worker_stage.py` outputs to `tmp_path` so running `pytest` never dirties tracked files; deliberately refresh `vps_agent/research_runtime/` in its own reviewed commit. | **Owner Approval Required** before refreshing `vps_agent/research_runtime/` mirror. |
| **RT-F7** | P1 / XL | `AUD-0030` *(HIGH)* | Confirm `0` failures across the full deterministic test suite after `RT-F1..F5`, `RT-B4`, and `RT-F9` land. | Gate for safe structural refactors in Batch 4. |

### Batch 4 — CI, Dependencies, Lint, Hardening & Structural Cleanup (After Green Baseline)

| Task | Priority / Effort | Finding(s) | Summary of Required Repair | Decision / Constraint |
|---|---|---|---|---|
| **RT-E1** | P2 / M | `AUD-0004` | Generate pinned lockfile (`requirements.lock` / `pip-compile`) and add minimal GitHub Actions CI workflow running `ruff` + `pytest -m "not live"`. | Best enabled immediately once `RT-F7` reaches green. |
| **RT-E2** | P3 / S | `AUD-0005` | Explicitly declare direct runtime dependencies (`pydantic`, `starlette`) in `requirements.txt` and ensure optional/dev packages are cleanly split into `requirements-ml.txt` / guarded imports. | Low risk; pair with `RT-A2` / `RT-E1`. |
| **RT-D4** | P3 / S | `AUD-0008` | Add optional `QC_GPU_WORKER_TOKEN` bearer authentication to `qc_gpu_worker` mutating endpoints and refuse non-loopback bind addresses unless a token is configured. | Must update controller client + `QwenGpuWorker` env together before restarting daemon. |
| **RT-C2** | P3 / S | `AUD-0010` | Remove or merge the shadowed duplicate definition of `record_contradiction` in `app/services/knowledge_store.py`. | Verify all callers match the active second signature first. |
| **RT-C1** | P3 / M | `AUD-0011`, `AUD-0012` | Clean up 256 Ruff `F`-series issues: add missing annotation imports (`sqlite3`, `Tuple`, `Union`, `Optional`), fix unreachable code after `return` in `config.py:59` and duplicate dict key, remove confirmed unused imports (`F401`) and empty f-strings (`F541`), review `F841` unused locals. | Mechanical, separate commits per category. |
| **RT-D2** | P3 / L | `AUD-0009` | Triage the 183 non-test `except ...: pass/continue` blocks (starting with `executor`, `capabilities`, `config`, and worker daemons): narrow exception types and log unexpected failures at `debug`/`warning`. | Preserve intentional cleanup/teardown guards. |
| **RT-D1** | P4 / L | `AUD-0013` | Pure-move decomposition of highest-complexity functions (`_run_single_dag_block`, `build_project_context_packet`, and later `advance_deliberate_project` / `chat_deliberate_api`) into focused helper modules. | **Do not start until `RT-F7` green baseline is active.** |
| **RT-D3** | P3 / M | `AUD-0006`, `AUD-0007` | Server-side session revocation table on `/logout`, wiring `session_ttl_seconds` config to cookie `max_age`, and pre-login CSRF nonce on `POST /login`. | **Owner Decision Required:** confirm desired session lifetime & revocation behavior. |
| **RT-D6** | P4 / S | `AUD-0022` | Restrict `pipeline_parallel` stage server default bind to loopback/tailnet IP and restrict `vps_agent` URL opener schemes to `http`/`https`. | **Owner Decision Required:** confirm multi-host bind expectations for `pipeline_parallel`. |
| **RT-C3** | P4 / M | `AUD-0014` | Move `app/services/orchestration/acceptance_harness.py` (1,637 lines) out of production `app/` into `tests/` or `benchmarks/`, and decide whether to archive the 2.2 MB committed patch/evidence bundle. | **Owner Decision Required:** confirm external callers / CLI scripts before moving. |
| **RT-E4** | P5 / M | `AUD-0021` | Profile orchestration/Work list queries with realistic row counts; batch per-row lookups into `IN (...)` / `JOIN` queries only where measured latency warrants. | Lowest priority; measure before changing SQL. |
| **RT-F8** | P3 / S | `AUD-0023`, `AUD-0024`, `AUD-0039` | Redact/truncate historical enrollment token IDs in committed docs, update stale README test-count badge once suite is green, and classify/archive or `.gitignore` root untracked artifacts as directed. | **Owner Decision Required** before moving or ignoring any untracked root files. |
