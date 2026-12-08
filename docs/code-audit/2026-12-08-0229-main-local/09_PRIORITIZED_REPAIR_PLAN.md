# 09 — Prioritized Repair Plan

> Run `2026-12-08-0229-main-local` · Repo `qwen_cluster_interface` · Branch audited: **`main` (local checkout)** (no branch named `working-` exists in this repo; user selected the local version) · Commit `05ad9883b4ba3008405515fb2c95a69af6fc15b4`


No CRITICAL findings were confirmed. Phase A therefore contains the highest-severity confirmed items (HIGH security, vulnerable parser dependency, silent numeric truncation). **Do not start Phase C or D before Phase F's green-baseline task (RT-F7) is complete**, because refactors and deletions need a trustworthy test signal.

## Quick wins (small, low-risk)

- **RT-A2** — Upgrade pypdf, certifi, soupsieve, opentelemetry-api, filelock in a test venv, then promote (AUD-0037, effort S)
- **RT-A4** — Escape all dynamic strings inserted via innerHTML (chat context preview, observatory) (AUD-0038, effort S)
- **RT-B1** — Import `pathlib.Path` in metrics.py and add a regression test (AUD-0001, effort S)
- **RT-B3** — Make /work/create upload failures visible and atomic (AUD-0019, AUD-0020, effort S)
- **RT-D5** — Parse Standing Watch XML with defusedxml (AUD-0015, effort S)
- **RT-E3** — Scope FTS query to requested files in SQL (AUD-0018, effort S)
- **RT-F1** — importorskip for torch tests; pytest.ini markers; opt-in live tests (AUD-0003, AUD-0036, effort S)

## Recommended execution order

1. RT-F1 (suite collects, markers) → RT-A2, RT-B1, RT-B3, RT-D5, RT-E3 (quick wins)
2. RT-A1, RT-A3, RT-B2
3. RT-F5 → RT-F3, RT-F4, RT-F2; decision on RT-B4 → RT-F7 (green baseline)
4. RT-E1/E2 (CI + lock), then Phases C and D


## Phase A — Critical Stabilization (security, data-integrity, vulnerable dependencies)

### RT-A1 — Fail-closed SSH host key verification for the sandbox transport

- **Related findings:** [AUD-0002](03_COMPLETE_FINDINGS.md#aud-0002)
- **Target files:** `app/services/orchestration/protected_repo_verifier.py`; `app/services/hardware_probe.py`; `app/services/ssh_hostkeys.py (new)`
- **Objective:** Fail-closed SSH host key verification for the sandbox transport
- **Dependencies:** none
- **Effort / Priority:** M / P1
- **Steps:**
  1. Extract host-key loading from hardware_probe.probe_remote_ssh into a shared helper (e.g. app/services/ssh_hostkeys.py).
  2. Call it in protected_repo_verifier._ssh_client and set RejectPolicy.
  3. Document one-time `ssh-keyscan`/manual accept step for qwen-laptop in operations docs.
  4. Verify qwen-laptop key is present in QC_KNOWN_HOSTS_PATH before deploying (otherwise Studio verification will fail closed).
- **Potential side effects:** Studio verification fails closed until qwen-laptop key is in known_hosts; pre-seed key first.
- **Acceptance criteria / tests:**
  - Unit test with a fake paramiko client asserting RejectPolicy and known_hosts loaded; live `/api/v1/studio/sandbox` probe returns ready.

### RT-A2 — Upgrade pypdf, certifi, soupsieve, opentelemetry-api, filelock in a test venv, then promote

- **Related findings:** [AUD-0037](03_COMPLETE_FINDINGS.md#aud-0037)
- **Target files:** `requirements.txt`; `.venv (test copy)`
- **Objective:** Upgrade pypdf, certifi, soupsieve, opentelemetry-api, filelock in a test venv, then promote
- **Dependencies:** none
- **Effort / Priority:** S / P1
- **Steps:**
  1. Create a copy of the venv; `pip install -U pypdf certifi opentelemetry-api soupsieve filelock`.
  2. Run tests for ingestion, research extraction, and the whole suite (compare against the 68-failure baseline, AUD-0030).
  3. Pin the new versions in a lock file.
  4. Check which package pulls in filelock/opentelemetry-api (likely transitive via ML libs) and whether they can be dropped.
- **Potential side effects:** Low-Medium (pypdf text extraction may change; soupsieve major bump).
- **Acceptance criteria / tests:**
  - `pip-audit --path <venv>` reports zero advisories; Increment 24 and research tests pass.

### RT-A3 — Record and surface ingestion truncation; compute totals over full data

- **Related findings:** [AUD-0016](03_COMPLETE_FINDINGS.md#aud-0016)
- **Target files:** `app/services/orchestration/file_ingestion.py`; `app/templates/files/detail.html`; `app/services/orchestration/work_mode.py`; `tests/test_increment24_multiformat_file_ingestion.py`
- **Objective:** Record and surface ingestion truncation; compute totals over full data
- **Dependencies:** none
- **Effort / Priority:** M / P1
- **Steps:**
  1. Count all data rows before slicing; compute numeric_summary over full set.
  2. Add `truncated`, `source_row_count` to table record and file metadata.
  3. Show warning in /files detail and in read_ingested_file payload; make verifier fail when `truncated` and analysis requires full data (or record explicitly).
  4. Add tests with 3,000-row CSV, 45-sheet xlsx, 300-page PDF.
- **Potential side effects:** Low-Medium (memory for large sheets; keep streaming).
- **Acceptance criteria / tests:**
  - New tests assert full-file sums and truncation flags.

### RT-A4 — Escape all dynamic strings inserted via innerHTML (chat context preview, observatory)

- **Related findings:** [AUD-0038](03_COMPLETE_FINDINGS.md#aud-0038)
- **Target files:** `app/templates/chat.html`; `app/templates/observatory.html`; `app/routes/chat.py`
- **Objective:** Escape all dynamic strings inserted via innerHTML (chat context preview, observatory)
- **Dependencies:** none
- **Effort / Priority:** S / P1
- **Steps:**
  1. Add `function esc(s){return String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}` to chat.html and observatory.html.
  2. Wrap all interpolations in the innerHTML templates.
  3. Add a test that renders the context preview for a project whose knowledge title contains `<img onerror>` and asserts the DOM-bound JSON is escaped or the script uses textContent.
  4. Grep other templates for `innerHTML` with `${}` interpolation.
- **Potential side effects:** Low
- **Acceptance criteria / tests:**
  - Manual/Playwright check that `<img src=x onerror=...>` renders as text in both modals; new test.


## Phase B — Broken Functionality

### RT-B1 — Import `pathlib.Path` in metrics.py and add a regression test

- **Related findings:** [AUD-0001](03_COMPLETE_FINDINGS.md#aud-0001)
- **Target files:** `app/services/metrics.py`; `tests/test_milestone3.py`
- **Objective:** Import `pathlib.Path` in metrics.py and add a regression test
- **Dependencies:** none
- **Effort / Priority:** S / P2
- **Steps:**
  1. Add `from pathlib import Path` to app/services/metrics.py imports.
  2. Add test calling record_observation with an existing temp file path and a missing path; expect success and rejection respectively.
- **Potential side effects:** Low. Behavior currently crashes, so any outcome is an improvement; confirm intended semantics for relative paths.
- **Acceptance criteria / tests:**
  - `pytest tests -k metric` plus the new test; `ruff check app/services/metrics.py --select F821` returns clean.

### RT-B2 — Convert .xlsx date cells via styles.xml number formats

- **Related findings:** [AUD-0017](03_COMPLETE_FINDINGS.md#aud-0017)
- **Target files:** `app/services/orchestration/file_ingestion.py`; `tests/test_increment24_multiformat_file_ingestion.py`
- **Objective:** Convert .xlsx date cells via styles.xml number formats
- **Dependencies:** none
- **Effort / Priority:** M / P2
- **Steps:**
  1. Parse xl/styles.xml cellXfs and numFmts.
  2. Convert flagged cells to ISO strings.
  3. Exclude date columns from numeric_summary.
  4. Test with date1904 and fractional times.
- **Potential side effects:** Low
- **Acceptance criteria / tests:**
  - New xlsx fixture test.

### RT-B3 — Make /work/create upload failures visible and atomic

- **Related findings:** [AUD-0019](03_COMPLETE_FINDINGS.md#aud-0019), [AUD-0020](03_COMPLETE_FINDINGS.md#aud-0020)
- **Target files:** `app/routes/work.py`; `app/services/orchestration/file_ingestion.py`
- **Objective:** Make /work/create upload failures visible and atomic
- **Dependencies:** none
- **Effort / Priority:** S / P2
- **Steps:**
  1. Narrow the except; redirect to /work?error=....
  2. Wrap create in try/except that calls delete_ingested_file for ids ingested in this request.
- **Potential side effects:** Low; Low
- **Acceptance criteria / tests:**
  - Test posting corrupt multipart.
  - Test failure path leaves zero new rows.

### RT-B4 — Decide and document the evaluator decision table; align code or tests

- **Related findings:** [AUD-0032](03_COMPLETE_FINDINGS.md#aud-0032)
- **Target files:** `app/services/orchestration/evaluator.py`; `tests/test_stage03_execution.py`; `tests/test_stage04_review_corrections.py`; `tests/test_strict_contract_evaluator.py`
- **Objective:** Decide and document the evaluator decision table; align code or tests
- **Dependencies:** none
- **Effort / Priority:** L / P2 · **Decision required:** Owner must confirm intended BLOCKED vs REJECTED semantics.
- **Steps:**
  1. Write the decision table (inputs -> ACCEPTED/REJECTED/BLOCKED/NEEDS_HUMAN_REVIEW) in docs/.
  2. Compare against each failing test's scenario.
  3. Fix code or tests accordingly; add table-driven test.
- **Potential side effects:** Medium-High: acceptance gating is a core safety control.
- **Acceptance criteria / tests:**
  - Table-driven evaluator tests pass.


## Phase C — Dead Code and Redundancy

### RT-C1 — Mechanical lint cleanup (F401/F541 auto-fix, add missing annotation imports, review F841)

- **Related findings:** [AUD-0012](03_COMPLETE_FINDINGS.md#aud-0012), [AUD-0011](03_COMPLETE_FINDINGS.md#aud-0011)
- **Target files:** `app/**/*.py (see raw/ruff.json)`; `app/config.py:59`
- **Objective:** Mechanical lint cleanup (F401/F541 auto-fix, add missing annotation imports, review F841)
- **Dependencies:** RT-F7
- **Effort / Priority:** M / P3
- **Steps:**
  1. Run ruff --fix --select F401,F541 on app/ and review diff.
  2. Review each F841 individually.
  3. Remove config.py:59 stray return after confirming workspaces_dir property is intact.
  4. Add `import sqlite3` / `from typing import Tuple, Union, Optional` as needed.
- **Potential side effects:** Low (F401 can hide re-exports: check `__init__.py` and dynamic imports before removing).; None
- **Acceptance criteria / tests:**
  - `ruff check app --select F` clean; full test suite unchanged.
  - `ruff check app --select F821` clean.

### RT-C2 — Resolve duplicate `record_contradiction` in knowledge_store

- **Related findings:** [AUD-0010](03_COMPLETE_FINDINGS.md#aud-0010)
- **Target files:** `app/services/knowledge_store.py`
- **Objective:** Resolve duplicate `record_contradiction` in knowledge_store
- **Dependencies:** RT-F7
- **Effort / Priority:** S / P3
- **Steps:**
  1. Search scripts/ and docs for external callers.
  2. Rename or remove line 807 definition.
- **Potential side effects:** Low
- **Acceptance criteria / tests:**
  - `ruff check --select F811` clean; tests pass.

### RT-C3 — Relocate acceptance/benchmark harness out of the app package; archive evidence

- **Related findings:** [AUD-0014](03_COMPLETE_FINDINGS.md#aud-0014)
- **Target files:** `app/services/orchestration/acceptance_harness.py`; `docs/remediation/evidence/working_tree_patch.diff`
- **Objective:** Relocate acceptance/benchmark harness out of the app package; archive evidence
- **Dependencies:** RT-F7
- **Effort / Priority:** M / P4 · **Decision required:** Owner decides evidence retention policy.
- **Steps:**
  1. grep for imports of acceptance_harness (including scripts/ and tests/).
  2. Relocate and fix imports.
- **Potential side effects:** Low-Medium
- **Acceptance criteria / tests:**
  - Test suite and `python -c 'import app.main'` pass.


## Phase D — Architecture and Maintainability

### RT-D2 — Triage swallowed exceptions in executor/capabilities/config/daemon files

- **Related findings:** [AUD-0009](03_COMPLETE_FINDINGS.md#aud-0009)
- **Target files:** `vps_agent/executor.py`; `vps_agent/capabilities.py`; `vps_agent/config.py`; `qc_gpu_worker/daemon.py`; `app/services/hardware_probe.py`
- **Objective:** Triage swallowed exceptions in executor/capabilities/config/daemon files
- **Dependencies:** RT-F7
- **Effort / Priority:** L / P3
- **Steps:**
  1. Review each site listed; classify cleanup vs state-affecting.
  2. Replace with typed except and logging for state-affecting ones.
  3. Add ruff per-file config to track BLE001/S110 counts so the number cannot grow.
- **Potential side effects:** Low-Medium: newly surfaced errors may expose latent failures; roll out per file with test runs.
- **Acceptance criteria / tests:**
  - Counts from the AST scan decrease; targeted unit tests assert logging on injected failures.

### RT-D3 — Server-side session revocation, configurable cookie lifetime, login nonce

- **Related findings:** [AUD-0006](03_COMPLETE_FINDINGS.md#aud-0006), [AUD-0007](03_COMPLETE_FINDINGS.md#aud-0007)
- **Target files:** `app/auth.py`; `app/routes/auth.py`; `app/migrations.py (new migration)`
- **Objective:** Server-side session revocation, configurable cookie lifetime, login nonce
- **Dependencies:** RT-F7
- **Effort / Priority:** M / P3 · **Decision required:** Confirm whether remote/proxy access is planned; schema change requires approval.
- **Steps:**
  1. Hash token (sha256) and insert on logout.
  2. Check denylist in verify_session_token.
  3. Replace literal 72*3600 with settings.session_expire_hours*3600.
  4. Issue a short-lived signed nonce on GET /login; require it on POST.
- **Potential side effects:** Medium (auth change). Test login/logout/CSRF flows.; Low
- **Acceptance criteria / tests:**
  - Test: token rejected after logout; cookie Max-Age equals configured hours.
  - Test POST /login without nonce -> 400.

### RT-D4 — Optional bearer token for the GPU daemon; refuse non-loopback bind without it

- **Related findings:** [AUD-0008](03_COMPLETE_FINDINGS.md#aud-0008)
- **Target files:** `qc_gpu_worker/daemon.py`; `qc_gpu_worker/__main__.py`; `app/services/inference.py`
- **Objective:** Optional bearer token for the GPU daemon; refuse non-loopback bind without it
- **Dependencies:** none
- **Effort / Priority:** S / P3
- **Steps:**
  1. Add FastAPI dependency checking Authorization when token configured.
  2. Refuse to start with --host != 127.0.0.1 unless token set.
  3. Pass token from settings in inference client.
- **Potential side effects:** Low
- **Acceptance criteria / tests:**
  - Test: 401 without token when configured; health stays open.

### RT-D5 — Parse Standing Watch XML with defusedxml

- **Related findings:** [AUD-0015](03_COMPLETE_FINDINGS.md#aud-0015)
- **Target files:** `app/services/orchestration/standing_watch.py`; `vps_agent/standing_watch_probe.py`
- **Objective:** Parse Standing Watch XML with defusedxml
- **Dependencies:** none
- **Effort / Priority:** S / P3
- **Steps:**
  1. Replace import at standing_watch.py (and the probe if it parses XML).
  2. Add test with a DOCTYPE entity payload expecting rejection.
- **Potential side effects:** Low
- **Acceptance criteria / tests:**
  - New test + Increment 21 tests.

### RT-D1 — Decompose `_run_single_dag_block` and `build_project_context_packet` (pure moves)

- **Related findings:** [AUD-0013](03_COMPLETE_FINDINGS.md#aud-0013)
- **Target files:** `app/services/orchestration/work_mode.py`; `app/services/context_packet.py`
- **Objective:** Decompose `_run_single_dag_block` and `build_project_context_packet` (pure moves)
- **Dependencies:** RT-F7
- **Effort / Priority:** L / P4
- **Steps:**
  1. Introduce `BLOCK_HANDLERS: Dict[str, Callable]` in work_mode.py and move each `if block_id == ...` body into its own function (pure move).
  2. Split context_packet section builders (priority 1..8) into functions returning section dicts.
  3. Run Increment 20/22/24 and milestone4 tests after each move.
- **Potential side effects:** Medium; pure-move refactors verified by existing tests.
- **Acceptance criteria / tests:**
  - Radon CC for the two functions drops below C; all related tests unchanged.

### RT-D6 — Inspect pipeline_parallel bind address and capabilities URL scheme allowlist

- **Related findings:** [AUD-0022](03_COMPLETE_FINDINGS.md#aud-0022)
- **Target files:** `app/services/pipeline_parallel/stage1_server.py`; `vps_agent/capabilities.py`
- **Objective:** Inspect pipeline_parallel bind address and capabilities URL scheme allowlist
- **Dependencies:** none
- **Effort / Priority:** S / P4 · **Decision required:** Is pipeline_parallel a supported production feature?
- **Steps:**
  1. Inspect callers and deployment docs.
  2. Restrict schemes.
- **Potential side effects:** Low
- **Acceptance criteria / tests:**
  - Unit tests.


## Phase E — Performance and Dependency Health

### RT-E1 — Lock file and minimal CI workflow

- **Related findings:** [AUD-0004](03_COMPLETE_FINDINGS.md#aud-0004)
- **Target files:** `.github/workflows/ci.yml (new)`; `requirements.lock (new)`; `requirements.txt`
- **Objective:** Lock file and minimal CI workflow
- **Dependencies:** RT-F1
- **Effort / Priority:** M / P2
- **Steps:**
  1. Freeze the current known-good venv to requirements.lock.
  2. Add .github/workflows/ci.yml: setup-python 3.12, install lock, `ruff check --select F,E9`, `pytest -m 'not live_network and not gpu'`.
  3. Add Dependabot or monthly manual review.
- **Potential side effects:** Low
- **Acceptance criteria / tests:**
  - CI green on a clean runner.

### RT-E2 — Declare/guard direct dependencies; split optional ML requirements

- **Related findings:** [AUD-0005](03_COMPLETE_FINDINGS.md#aud-0005)
- **Target files:** `requirements.txt`; `requirements-ml.txt (new)`; `app/services/paged_kv/model_loader.py`
- **Objective:** Declare/guard direct dependencies; split optional ML requirements
- **Dependencies:** RT-F1
- **Effort / Priority:** S / P3
- **Steps:**
  1. Add pydantic, starlette to requirements.txt.
  2. Move torch/transformers to requirements-ml.txt (see AUD-0003).
  3. Check duckduckgo.py line with `duckduckgo_search` import for a guarded fallback.
- **Potential side effects:** Low
- **Acceptance criteria / tests:**
  - `pip install -r requirements.txt` in a clean venv then `python -c 'import app.main'`.

### RT-E3 — Scope FTS query to requested files in SQL

- **Related findings:** [AUD-0018](03_COMPLETE_FINDINGS.md#aud-0018)
- **Target files:** `app/services/orchestration/file_ingestion.py`
- **Objective:** Scope FTS query to requested files in SQL
- **Dependencies:** none
- **Effort / Priority:** S / P3
- **Steps:**
  1. Parameterize file_id IN (...) inside the query.
  2. Add test with a large out-of-scope corpus and a deep passage in a long in-scope file.
- **Potential side effects:** Low
- **Acceptance criteria / tests:**
  - New test.

### RT-E4 — Measure N+1 candidates; batch only if slow

- **Related findings:** [AUD-0021](03_COMPLETE_FINDINGS.md#aud-0021)
- **Target files:** `app/services/orchestration/work_mode.py`; `app/routes/projects.py`
- **Objective:** Measure N+1 candidates; batch only if slow
- **Dependencies:** none
- **Effort / Priority:** M / P5
- **Steps:**
  1. Time endpoints with 50+ sessions.
  2. Batch if warranted.
- **Potential side effects:** Low
- **Acceptance criteria / tests:**
  - Before/after timing.


## Phase F — Testing and Long-Term Prevention

### RT-F1 — importorskip for torch tests; pytest.ini markers; opt-in live tests

- **Related findings:** [AUD-0003](03_COMPLETE_FINDINGS.md#aud-0003), [AUD-0036](03_COMPLETE_FINDINGS.md#aud-0036)
- **Target files:** `tests/test_increment17_comprehensive_verification.py`; `tests/test_paged_kv_real_model_authority.py`; `pytest.ini (new)`; `tests/test_live_web_research.py`; `tests/test_increment23_qc_gpu_worker.py`
- **Objective:** importorskip for torch tests; pytest.ini markers; opt-in live tests
- **Dependencies:** none
- **Effort / Priority:** S / P1
- **Steps:**
  1. Replace `import torch` with `torch = pytest.importorskip('torch')` in both modules.
  2. Add requirements-ml.txt (torch, transformers) and document it.
  3. Add pytest.ini registering markers `integration`, `live_network`, `gpu`.
  4. Add pytest.ini with markers and addopts.
  5. Mark live tests; document opt-in command.
- **Potential side effects:** Low; Low
- **Acceptance criteria / tests:**
  - `pytest tests --collect-only -q` exits 0 on the base venv.
  - Default run makes no network/SSH/GPU calls (verify with socket-block fixture).

### RT-F2 — Rebuild orchestrator test harness with provenance-bound worker results

- **Related findings:** [AUD-0031](03_COMPLETE_FINDINGS.md#aud-0031)
- **Target files:** `tests/test_orchestrator_units.py`; `tests/test_orchestrator_core.py`; `tests/test_orchestrator_routes.py`; `tests/test_orchestrator_project_isolation.py`; `tests/test_real_world_acceptance_task4.py`
- **Objective:** Rebuild orchestrator test harness with provenance-bound worker results
- **Dependencies:** RT-F5
- **Effort / Priority:** L / P1
- **Steps:**
  1. Read tests/test_orchestrator_units.py `pump` and the worker submit helpers.
  2. Build a fixture that registers a worker credential, leases the task, and submits the result through `worker.submit_task_result` with matching lease/idempotency key.
  3. Re-run the 11+3 related tests; fix any genuine failures found.
- **Potential side effects:** Low if production code is untouched. Do NOT relax native_output_provenance to make tests pass.
- **Acceptance criteria / tests:**
  - All tests in tests/test_orchestrator_*.py pass.

### RT-F7 — Reach a green baseline and gate it in CI

- **Related findings:** [AUD-0030](03_COMPLETE_FINDINGS.md#aud-0030)
- **Target files:** `tests/`; `(CI workflow)`
- **Objective:** Reach a green baseline and gate it in CI
- **Dependencies:** RT-F1, RT-F2, RT-F3, RT-F4, RT-F5, RT-B4
- **Effort / Priority:** XL / P1
- **Steps:**
  1. Work cluster by cluster using raw/failure_clusters.json.
  2. For each: decide test-stale vs product-regression with the owner (decision items below).
  3. Re-run full suite; record new baseline count.
- **Potential side effects:** Medium: touching evaluator/orchestrator semantics.
- **Acceptance criteria / tests:**
  - `pytest tests -q` exits 0 (or only explicitly-marked live tests are deselected).

### RT-F3 — Verified-artifact helper for Milestone 2/5 tests

- **Related findings:** [AUD-0033](03_COMPLETE_FINDINGS.md#aud-0033)
- **Target files:** `tests/test_milestone2.py`; `tests/test_milestone2_routes.py`; `tests/test_milestone5.py`; `tests/test_milestone5_routes.py`; `tests/test_milestone_2_acceptance.py`; `tests/test_deliverable_artifact_resolution.py`
- **Objective:** Verified-artifact helper for Milestone 2/5 tests
- **Dependencies:** none
- **Effort / Priority:** M / P2
- **Steps:**
  1. Create helper in tests/helpers.
  2. Update the ten tests.
- **Potential side effects:** Low (tests only).
- **Acceptance criteria / tests:**
  - Listed tests pass.

### RT-F5 — Per-module fresh DB fixture to remove order dependence

- **Related findings:** [AUD-0035](03_COMPLETE_FINDINGS.md#aud-0035)
- **Target files:** `tests/conftest.py`
- **Objective:** Per-module fresh DB fixture to remove order dependence
- **Dependencies:** none
- **Effort / Priority:** M / P2
- **Steps:**
  1. Add `fresh_db` fixture creating a new data dir + init_db and monkeypatching settings.
  2. Mark state-sensitive tests to use it.
- **Potential side effects:** Low (slower tests).
- **Acceptance criteria / tests:**
  - Run suite with `-p no:randomly` and with random order (pytest-randomly) — same results.

### RT-F9 — Stop tests from rewriting tracked files; refresh the research-runtime mirror deliberately

- **Related findings:** [AUD-0040](03_COMPLETE_FINDINGS.md#aud-0040)
- **Target files:** `tests/test_audit_r4_live_interruption_checks.py`; `tests/test_native_worker_stage.py`; `scripts/build_retrieval_worker.py`; `vps_agent/research_runtime/`
- **Objective:** Stop tests from rewriting tracked files; refresh the research-runtime mirror deliberately
- **Dependencies:** none
- **Effort / Priority:** S / P2 · **Decision required:** Owner approves regenerating the deployed worker runtime.
- **Steps:**
  1. Point test_audit_r4_live_interruption_checks output at tmp_path (or an ignored directory).
  2. In test_native_worker_stage compare generated output to committed files instead of writing them.
  3. Run scripts/build_retrieval_worker.py once and commit the refreshed mirror + manifest (owner review: it is a deployed-worker artifact).
  4. Add a CI check that `git diff --exit-code` is clean after the test run.
- **Potential side effects:** Low-Medium (touches worker packaging).
- **Acceptance criteria / tests:**
  - After a full test run `git status --porcelain` shows no tracked modifications.

### RT-F4 — Fix individually broken tests

- **Related findings:** [AUD-0034](03_COMPLETE_FINDINGS.md#aud-0034)
- **Target files:** `tests/test_increment19_general_coordinator_transfer_e2e.py`; `tests/test_increment18_live_native_project_e2e.py`; `tests/test_migration_robustness_and_backup.py`; `tests/test_stage08c1_loop_detection.py`; `tests/test_worker_reliability.py`; `tests/test_stage01_security.py`
- **Objective:** Fix individually broken tests
- **Dependencies:** RT-F5
- **Effort / Priority:** M / P3
- **Steps:**
  1. Add `from app.services.orchestration import acceptance_harness` to the increment19 test.
  2. Investigate (c): backup test may be polluted by a shared session DB (see AUD-0035).
  3. Investigate (d): diagnostics endpoint auth — confirm intended auth and update fixture.
- **Potential side effects:** Low
- **Acceptance criteria / tests:**
  - Each test passes individually and in full run.

### RT-F8 — Repository hygiene: token ID truncation, untracked-file classification, README claims

- **Related findings:** [AUD-0023](03_COMPLETE_FINDINGS.md#aud-0023), [AUD-0024](03_COMPLETE_FINDINGS.md#aud-0024), [AUD-0039](03_COMPLETE_FINDINGS.md#aud-0039)
- **Target files:** `QWEN_LAPTOP_NODE_REPORT.md`; `VPS_ENROLLMENT_AND_AUTH_REPORT.md`; `docs/remediation/reports/STAGE_09_PHASE3_LIVE_NETWORK_CERTIFICATION.md`; `README.md`; `repository root`
- **Objective:** Repository hygiene: token ID truncation, untracked-file classification, README claims
- **Dependencies:** none
- **Effort / Priority:** S / P3 · **Decision required:** Owner classifies deliverables vs scratch; do not delete.
- **Steps:**
  1. Query worker_enrollment_tokens for the listed IDs and confirm used_at/revoked.
  2. Truncate to prefix in docs.
  3. Group paths by purpose.
  4. Commit/ignore/archive per group.
  5. Edit README badge after RT-F7 establishes a green baseline.
  6. Link docs/code-audit/AUDIT_INDEX.md from README.
- **Potential side effects:** None; None; None
- **Acceptance criteria / tests:**
  - git grep returns no full-length IDs.
  - `git status` is empty or intentional.
  - README claims match CI.
