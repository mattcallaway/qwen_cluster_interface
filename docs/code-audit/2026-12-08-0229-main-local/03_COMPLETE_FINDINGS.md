# 03 — Complete Findings

> Run `2026-12-08-0229-main-local` · Repo `qwen_cluster_interface` · Branch audited: **`main` (local checkout)** (no branch named `working-` exists in this repo; user selected the local version) · Commit `05ad9883b4ba3008405515fb2c95a69af6fc15b4`


35 findings. Severity: CRITICAL 0, HIGH 3, MEDIUM 12, LOW 18, INFO 2. Confidence labels are as assigned; `Suspected` items are not confirmed defects.


## HIGH (3)

<a id="aud-0031"></a>
### AUD-0031 — Orchestrator happy-path tests blocked by `native_output_provenance` rejection of simulated worker output

- **Severity:** HIGH · **Category:** Testing · **Confidence:** High confidence
- **Subsystem:** Orchestrator engine / test harness · **Effort:** L · **Priority:** P1
- **Files:** `tests/test_orchestrator_units.py (14 failures)`; `tests/test_orchestrator_core.py`; `tests/test_orchestrator_routes.py`; `tests/test_orchestrator_project_isolation.py`; `tests/test_real_world_acceptance_task4.py`

**What is wrong.** The 11-test `run state BLOCKED != COMPLETED` cluster (plus related IndexError/BLOCKED variants) share one mechanism. Probe of `test_level1_requires_per_task_approval_then_completes`: 3 of 4 tasks accepted; `assemble_report` failed with `native_output_provenance: controller/run/task/lease/execution/artifact binding required`, run -> BLOCKED.

**Evidence.** Custom pytest plugin (raw/probe_plugin.py) dumped orchestration_runs/tasks/events after failure: raw/orch_probe_output.txt.

**Expected.** Either the fixture supplies provenance-bound output, or the provenance rule is the intended behavior and fixtures are updated.

**Actual.** Fixtures simulate worker results without lease/execution/artifact binding, which hardened controller code now correctly rejects.

**Impact.** The orchestrator state machine (enabled in production: QC_ORCHESTRATOR_ENABLED=1) has no passing end-to-end tests. Production use with real, provenance-bound workers is not disproven, but also not covered by these tests. Earlier live project runs reported in docs/ suggest the real path works (not re-verified in this audit).

**Root cause.** Test harness predates provenance hardening (Audit R2/Stage 01-02).

**Recommended remediation.** Update the `pump`/`ready_run` harness to create real lease + execution + artifact bindings via the worker API helpers, rather than weakening the provenance check.

**Implementation steps.**
1. Read tests/test_orchestrator_units.py `pump` and the worker submit helpers.
2. Build a fixture that registers a worker credential, leases the task, and submits the result through `worker.submit_task_result` with matching lease/idempotency key.
3. Re-run the 11+3 related tests; fix any genuine failures found.

**Prerequisites.** None
**Regression risks.** Low if production code is untouched. Do NOT relax native_output_provenance to make tests pass.
**Verification.** All tests in tests/test_orchestrator_*.py pass.

<a id="aud-0002"></a>
### AUD-0002 — Sandbox SSH client trusts any host key (AutoAddPolicy) and never persists/pins it

- **Severity:** HIGH · **Category:** Security · **Confidence:** High confidence
- **Subsystem:** Protected Verifier / Software Studio sandbox transport · **Effort:** M · **Priority:** P1
- **Files:** `app/services/orchestration/protected_repo_verifier.py:1575-1577`; `app/services/hardware_probe.py:167-195`

**What is wrong.** `_ssh_client` uses `paramiko.AutoAddPolicy()`; every new connection accepts whatever host key is presented. hardware_probe.py correctly uses `RejectPolicy` + known_hosts, and the service sets `QC_KNOWN_HOSTS_PATH`, but the verifier ignores both.

**Evidence.** bandit B507 HIGH at protected_repo_verifier.py:1576. Source read: `client.set_missing_host_key_policy(paramiko.AutoAddPolicy())` then `client.connect(host, 22, user, key_filename=...)`. No known_hosts loading in this function.

**Expected.** Same host-key discipline as hardware_probe.py: RejectPolicy plus known_hosts, so a spoofed host cannot receive the code bundle or return forged verification receipts.

**Actual.** A network attacker able to intercept the tailnet/LAN path to the sandbox host can impersonate it. The controller would send code bundles and accept attacker-controlled test results, undermining the mutation-gate receipts.

**Impact.** Integrity of the AST Mutation-Gated TDD receipts (Phase 3) and confidentiality of workspace code sent to the sandbox. Exposure is limited by Tailscale transport but is not enforced by the code.

**Root cause.** Convenience policy chosen for first-contact with qwen-laptop; never replaced when known_hosts support was added elsewhere.

**Recommended remediation.** Reuse the known_hosts loading logic from hardware_probe.py in the verifier and switch to RejectPolicy (fail closed with a clear error telling the operator to add the key).

**Implementation steps.**
1. Extract host-key loading from hardware_probe.probe_remote_ssh into a shared helper (e.g. app/services/ssh_hostkeys.py).
2. Call it in protected_repo_verifier._ssh_client and set RejectPolicy.
3. Document one-time `ssh-keyscan`/manual accept step for qwen-laptop in operations docs.
4. Verify qwen-laptop key is present in QC_KNOWN_HOSTS_PATH before deploying (otherwise Studio verification will fail closed).

**Prerequisites.** Operator must confirm qwen-laptop host key is in the service account known_hosts file.
**Regression risks.** Medium: deployment will hard-fail Studio sandbox runs if the key is missing. Roll out with the key pre-seeded. Product decision not needed.
**Verification.** Unit test with a fake paramiko client asserting RejectPolicy and known_hosts loaded; live `/api/v1/studio/sandbox` probe returns ready.

<a id="aud-0030"></a>
### AUD-0030 — No green test baseline: 68 tests fail deterministically at both `f82f51b` (pre-Increment 24) and HEAD

- **Severity:** HIGH · **Category:** Testing · **Confidence:** Confirmed
- **Subsystem:** Test suite / Orchestrator / Evaluator / Worker auth · **Effort:** XL · **Priority:** P1
- **Files:** `raw/pytest_full.txt`; `raw/failure_clusters.json`; `raw/pytest_failed_rerun_head.txt`; `raw/pytest_failed_rerun_baseline_f82f51b_v2.txt`

**What is wrong.** Full run (excluding the 2 torch modules): 1,503 tests, 1,421 passed, 72 failed, 10 skipped (18m19s). Re-running only the 72 failures: 68 fail again at HEAD and the *identical* 68 fail at a clean `git archive` of `f82f51b`; 4 pass in isolation (see AUD-0035). Increment 24 introduced none of them (its own 5 tests pass).

**Evidence.** Commands: `pytest tests -q --ignore=<2 torch modules>` -> exit 1; `pytest <72 ids>` at HEAD -> `68 failed, 4 passed`; same at extracted f82f51b -> `68 failed, 4 passed`; set difference empty (PowerShell Compare-Object).

**Expected.** A clean baseline so a new failure is an immediate regression signal.

**Actual.** Any regression in orchestration, evaluation, deliverable gating, or worker authorization is invisible among 68 standing failures; the project's repeated 'all tests pass' claims apply only to selected subsets.

**Impact.** The core orchestrator/evaluator subsystems have no trustworthy automated regression coverage.

**Root cause.** Later security hardening stages changed contracts (provenance binding, deliverable gates, worker credentials, evaluator decisions) without updating older tests/fixtures; see AUD-0031..AUD-0036 for the distinct causes.

**Recommended remediation.** Triage each failure cluster (AUD-0031..0036) as either stale test (update) or product regression (fix code), then require a green baseline in CI.

**Implementation steps.**
1. Work cluster by cluster using raw/failure_clusters.json.
2. For each: decide test-stale vs product-regression with the owner (decision items below).
3. Re-run full suite; record new baseline count.

**Prerequisites.** Fix AUD-0003 so the suite collects.
**Regression risks.** Medium: touching evaluator/orchestrator semantics.
**Verification.** `pytest tests -q` exits 0 (or only explicitly-marked live tests are deselected).


## MEDIUM (12)

<a id="aud-0004"></a>
### AUD-0004 — No CI pipeline, no lockfile, no pyproject, and all dependencies unpinned (`>=`)

- **Severity:** MEDIUM · **Category:** Dependency · **Confidence:** Confirmed
- **Subsystem:** Build / Dependency management · **Effort:** M · **Priority:** P2
- **Files:** `requirements.txt:1-17`; `.github (absent)`

**What is wrong.** Repository has no `.github/` workflows, no `pyproject.toml`/lock file, and requirements.txt uses open lower bounds only (fastapi>=0.110.0, etc.).

**Evidence.** `git ls-files` shows no CI or lock files (raw/analyze3 output). `pip-audit -r requirements.txt` (fresh resolution to newest versions) reports none, whereas auditing the *installed* venv reports 58 advisories (AUD-0037): the two results differ precisely because installs are unpinned and drift.

**Expected.** Reproducible installs and an automated test gate on every push.

**Actual.** Production/service venv can drift on every reinstall; breaking upstream releases (starlette/httpx already warn `httpx2`) will land unannounced.

**Impact.** Reproducibility and supply-chain risk; no automated regression gate for a 138k-LOC Python codebase.

**Root cause.** Project grew by incremental stages without packaging/CI setup.

**Recommended remediation.** Generate a pinned lock (pip-compile or `pip freeze` from the known-good venv), add a minimal GitHub Actions workflow running ruff F-rules and the fast test subset.

**Implementation steps.**
1. Freeze the current known-good venv to requirements.lock.
2. Add .github/workflows/ci.yml: setup-python 3.12, install lock, `ruff check --select F,E9`, `pytest -m 'not live_network and not gpu'`.
3. Add Dependabot or monthly manual review.

**Prerequisites.** Fix AUD-0003 and AUD-0030 failures first so CI can go green.
**Regression risks.** Low
**Verification.** CI green on a clean runner.

<a id="aud-0009"></a>
### AUD-0009 — Broad exception swallowing: 183 non-test `except ...: pass/continue` sites (122 bandit B110) hide failures

- **Severity:** MEDIUM · **Category:** Reliability / Data Integrity · **Confidence:** Confirmed
- **Subsystem:** Cross-cutting (vps_agent, qc_gpu_worker, services) · **Effort:** L · **Priority:** P3
- **Files:** `vps_agent/executor.py (15 sites)`; `vps_agent/capabilities.py (12)`; `vps_agent/config.py (11)`; `qc_gpu_worker/daemon.py (8)`; `app/services/hardware_probe.py (7)`; `app/services/observatory/collector.py (7)`; `app/services/research/browser_proxy.py (7)`; `app/services/orchestration/engine.py (6)`

**What is wrong.** AST scan found 183 handlers in non-test code whose entire body is `pass`/`continue`; ruff finds 395 `except Exception` (BLE001).

**Evidence.** raw/scan.json `swallowed_exceptions`; ruff.json BLE001=395, S110=122, S112=3.

**Expected.** Best-effort cleanup (e.g. chmod on Windows) may swallow narrowly typed errors; anything affecting state should log.

**Actual.** Several sites are in executors/collectors where a swallowed failure produces an apparent success (partial operation, silent telemetry gaps).

**Impact.** Hard-to-diagnose partial failures; contradicts the project's own 'never fabricate success' policy.

**Root cause.** Defensive coding during rapid stage-by-stage development.

**Recommended remediation.** Triage the top 8 files: narrow exception types and `logger.debug/warning` with context; keep pure-cleanup swallows but comment them.

**Implementation steps.**
1. Review each site listed; classify cleanup vs state-affecting.
2. Replace with typed except and logging for state-affecting ones.
3. Add ruff per-file config to track BLE001/S110 counts so the number cannot grow.

**Prerequisites.** None
**Regression risks.** Low-Medium: newly surfaced errors may expose latent failures; roll out per file with test runs.
**Verification.** Counts from the AST scan decrease; targeted unit tests assert logging on injected failures.

<a id="aud-0033"></a>
### AUD-0033 — Deliverable acceptance now requires a verified backing artifact; older milestone tests build deliverables without one

- **Severity:** MEDIUM · **Category:** Testing · **Confidence:** High confidence
- **Subsystem:** Deliverables service · **Effort:** M · **Priority:** P2
- **Files:** `app/services/deliverables.py:286-292`; `tests/test_milestone2.py`; `tests/test_milestone2_routes.py`; `tests/test_milestone5.py`; `tests/test_milestone5_routes.py`; `tests/test_milestone_2_acceptance.py`; `tests/test_deliverable_artifact_resolution.py`

**What is wrong.** 6 failures raise `ValidationError: Cannot mark deliverable ... as 'accepted' without a verified backing artifact or completed verification contract` (+ related 'planned == accepted' / 'submitted == accepted' assertions).

**Evidence.** Traceback at deliverables.py:291; failure cluster of 6 plus 4 related.

**Expected.** Fixtures create a verified artifact before accepting (the security rule is sound).

**Actual.** Legacy Milestone-2 fixtures bypass artifact verification.

**Impact.** Milestones 2/5 deliverable lifecycle has no passing test.

**Root cause.** AUD-04 hardening (artifact-backed acceptance) not propagated to fixtures.

**Recommended remediation.** Add a test helper `make_verified_artifact(project_id)` and use it in these tests.

**Implementation steps.**
1. Create helper in tests/helpers.
2. Update the ten tests.

**Prerequisites.** None
**Regression risks.** Low (tests only).
**Verification.** Listed tests pass.

<a id="aud-0037"></a>
### AUD-0037 — Installed environment has 58 known dependency advisories, including 10 in `pypdf` 6.21.1 which parses user-uploaded PDFs

- **Severity:** MEDIUM · **Category:** Dependency · **Confidence:** High confidence
- **Subsystem:** Dependencies / File ingestion / Research extraction · **Effort:** S · **Priority:** P1
- **Files:** `requirements.txt (pypdf>=4.0.0)`; `.venv (pypdf 6.21.1, certifi 2026.7.22, filelock 4.1.1, opentelemetry-api 1.45.1, soupsieve 3.0.3)`; `app/services/orchestration/file_ingestion.py:_parse_pdf`; `app/services/research/extraction.py`

**What is wrong.** `pip-audit --path .venv/Lib/site-packages` (74 installed packages) reported 58 advisories in 5 packages: pypdf 6.21.1 (10; fixed in 6.21.2-6.21.4), filelock 4.1.1 (about 45; fixed in 4.2.1/4.3.0), certifi (1; 2026.10.18), opentelemetry-api (1; 1.45.2), soupsieve 3.0.3 (1; 4.0.0).

**Evidence.** raw/pip_audit_installed.json (advisory IDs from the pip-audit vulnerability source at audit time). Exploitability for this application was NOT assessed; advisory text was not individually reviewed.

**Expected.** Installed versions at or above fixed versions, especially for libraries that parse untrusted input (pypdf in the new upload path and research extraction; bs4/soupsieve for HTML).

**Actual.** User-uploaded PDFs are parsed by a version with 10 open advisories; certifi (TLS trust store) is also behind.

**Impact.** Potential denial-of-service or parser flaws on hostile PDFs (nature depends on each advisory). Increment 24 added a new route to this parser.

**Root cause.** Unpinned `>=` requirements and no update cadence (AUD-0004).

**Recommended remediation.** Upgrade pypdf to >=6.21.4, certifi, filelock (if actually a direct/needed dependency), opentelemetry-api and soupsieve in a test venv, run the full suite, then promote. Add a pip-audit job to CI.

**Implementation steps.**
1. Create a copy of the venv; `pip install -U pypdf certifi opentelemetry-api soupsieve filelock`.
2. Run tests for ingestion, research extraction, and the whole suite (compare against the 68-failure baseline, AUD-0030).
3. Pin the new versions in a lock file.
4. Check which package pulls in filelock/opentelemetry-api (likely transitive via ML libs) and whether they can be dropped.

**Prerequisites.** Test venv.
**Regression risks.** Low-Medium (pypdf text extraction may change; soupsieve major bump).
**Verification.** `pip-audit --path <venv>` reports zero advisories; Increment 24 and research tests pass.

<a id="aud-0032"></a>
### AUD-0032 — Evaluator returns `BLOCKED` where tests (and prior behavior) expect `REJECTED`/`ACCEPTED`/`NEEDS_HUMAN_REVIEW`

- **Severity:** MEDIUM · **Category:** Broken Feature · **Confidence:** Suspected
- **Subsystem:** Evaluator / deliverable acceptance gate · **Effort:** L · **Priority:** P2
- **REQUIRES PRODUCT DECISION: is `BLOCKED` the intended outcome for these scenarios?**
- **Files:** `app/services/orchestration/evaluator.py:112,603,792,907,956`; `tests/test_stage03_execution.py`; `tests/test_stage03_execution_safety.py`; `tests/test_stage04_research_integrity.py`; `tests/test_stage04_review_corrections.py`; `tests/test_strict_contract_evaluator.py`

**What is wrong.** Clusters: `'BLOCKED' == 'REJECTED'` (11), `'BLOCKED' == 'NEEDS_HUMAN_REVIEW'` (2), `'BLOCKED' == 'ACCEPTED'` (1), `assert False is True` (2), `BLOCKED in (FULFILLED, QUALIFIED_FULFILLMENT)` (1). evaluator.py:112 returns BLOCKED when `not has_data` and schema/execution checks pass.

**Evidence.** Failure clusters in raw/failure_clusters.json; code read at evaluator.py:112. Individual tracebacks not each root-caused.

**Expected.** Documented decision matrix for the evaluator; tests aligned with it.

**Actual.** Citation/grounding/contract tests now land on BLOCKED, which changes whether a deliverable can be rejected, reviewed, or accepted.

**Impact.** If BLOCKED is unintended, deliverables that should be rejected or sent to human review are parked instead; if intended, ~17 tests assert obsolete semantics.

**Root cause.** Semantic drift between evaluator hardening and Stage 03/04 tests (suspected: BLOCKED added for missing-data/unavailable-execution cases).

**Recommended remediation.** Product owner confirms the intended decision table; then either update the 17 tests or restore REJECTED/NEEDS_HUMAN_REVIEW paths in evaluator.py.

**Implementation steps.**
1. Write the decision table (inputs -> ACCEPTED/REJECTED/BLOCKED/NEEDS_HUMAN_REVIEW) in docs/.
2. Compare against each failing test's scenario.
3. Fix code or tests accordingly; add table-driven test.

**Prerequisites.** Owner decision.
**Regression risks.** Medium-High: acceptance gating is a core safety control.
**Verification.** Table-driven evaluator tests pass.

<a id="aud-0016"></a>
### AUD-0016 — File ingestion silently truncates large inputs (rows >2,500, sheets >40, sections >250) without any user-visible flag

- **Severity:** MEDIUM · **Category:** Reliability / Data Integrity · **Confidence:** Confirmed
- **Subsystem:** File ingestion (Increment 24) · **Effort:** M · **Priority:** P1
- **Files:** `app/services/orchestration/file_ingestion.py: MAX_TABLE_ROWS_STORED, _build_structured_table_from_grid, _parse_xlsx (`sheets_meta[:40]`), _parse_pdf (`reader.pages[:MAX_SECTIONS_PER_FILE]`)`

**What is wrong.** A 3,000-row CSV is stored as 2,500 rows, and the numeric summary (sum=2500.00 instead of 3000.00) is computed on the truncated data with no warning. The `rows_truncated` key in API output refers only to the display cap, not ingestion truncation.

**Evidence.** Reproduced: raw/repro3_output.txt `uploaded_rows=3000 stored_row_count=2500 sum=2500.00`.

**Expected.** Totals reflect the whole file or the file is flagged as partial.

**Actual.** Downstream analysis, comparison, and deliverables may present incorrect totals as authoritative.

**Impact.** Wrong numbers in a system whose purpose is verified numeric work; violates the project's no-silent-degradation principle.

**Root cause.** Safety caps added without recording `total_rows_in_source`/`truncated` metadata.

**Recommended remediation.** Compute numeric summaries over all rows (streaming) while storing a capped preview, and record `source_row_count`, `rows_stored`, `truncated` per table (and page/sheet caps) in metadata_json; surface a warning badge in UI and Work deliverables.

**Implementation steps.**
1. Count all data rows before slicing; compute numeric_summary over full set.
2. Add `truncated`, `source_row_count` to table record and file metadata.
3. Show warning in /files detail and in read_ingested_file payload; make verifier fail when `truncated` and analysis requires full data (or record explicitly).
4. Add tests with 3,000-row CSV, 45-sheet xlsx, 300-page PDF.

**Prerequisites.** Possible migration for new columns (or store inside metadata_json/numeric_summary_json to avoid schema change).
**Regression risks.** Low-Medium (memory for large sheets; keep streaming).
**Verification.** New tests assert full-file sums and truncation flags.

<a id="aud-0017"></a>
### AUD-0017 — `.xlsx` date cells are returned as raw Excel serial numbers (e.g. 45292 instead of 2024-01-01)

- **Severity:** MEDIUM · **Category:** Broken Feature · **Confidence:** Confirmed
- **Subsystem:** File ingestion (Increment 24) · **Effort:** M · **Priority:** P2
- **Files:** `app/services/orchestration/file_ingestion.py:_parse_xlsx`

**What is wrong.** The OpenXML reader ignores `xl/styles.xml` number formats, so date/time cells appear as integers. Binary `.xls` (xlrd) does convert dates, so behavior differs by format.

**Evidence.** Reproduced: raw/repro_output.txt `xlsx_date_cell_value: {'when': 45292}` for a cell styled yyyy-mm-dd.

**Expected.** Date-formatted cells render as ISO dates like `.xls` does.

**Actual.** Dates are unreadable to the model and could be summed as numbers.

**Impact.** Spreadsheets with dates (the common case) yield misleading data and numeric summaries over date columns.

**Root cause.** styles.xml/cellXfs/numFmts not parsed.

**Recommended remediation.** Parse styles.xml, map cell `s` index to numFmtId/format code, treat built-in date ids (14-22, 45-47) and custom codes containing y/m/d/h as dates, convert via 1899-12-30 epoch (honoring workbook date1904).

**Implementation steps.**
1. Parse xl/styles.xml cellXfs and numFmts.
2. Convert flagged cells to ISO strings.
3. Exclude date columns from numeric_summary.
4. Test with date1904 and fractional times.

**Prerequisites.** None
**Regression risks.** Low
**Verification.** New xlsx fixture test.

<a id="aud-0038"></a>
### AUD-0038 — Unescaped `innerHTML` sinks in chat context preview and observatory tables (DOM XSS if any rendered string is attacker-influenced)

- **Severity:** MEDIUM · **Category:** Security · **Confidence:** High confidence
- **Subsystem:** Frontend templates (chat, observatory) · **Effort:** S · **Priority:** P1
- **Files:** `app/templates/chat.html:93-124`; `app/routes/chat.py:386`; `app/templates/observatory.html:842-863`

**What is wrong.** `openContextPreview()` builds an HTML string containing `${s.preview}`, `${s.name}`, `${data.project_name}` and `${architecture_context.rendered_prompt_preview}` and assigns it to `content.innerHTML`. The server (`chat.py:386`, `s['content'][:300]`) does not HTML-escape. `observatory.html` does the same with `${m.model}`.

**Evidence.** Source read: neither the route nor the client script escapes. Reproduction attempt (raw/repro4_output.txt): a CSV whose header cell is `<img src=x onerror=...>` did NOT reach the first-300-char preview of the uploaded-files section (it appears after the inventory line), so exploitability through uploads was not demonstrated. The sink does receive other untrusted-origin text (knowledge/research titles at priority 7, deliverable text at priority 4, node/model names).

**Expected.** All dynamic strings inserted into HTML are escaped (or set via textContent).

**Actual.** Any `<script>`/event-handler markup in those strings executes in the operator's authenticated browser session when the preview modal / observatory table is opened.

**Impact.** Stored/DOM XSS in the single privileged operator session (which can approve actions, upload, launch Work sessions). Exposure depends on which untrusted strings land in the rendered fields; not proven end-to-end here.

**Root cause.** Template-string DOM building without an escape helper.

**Recommended remediation.** Add a small `escapeHtml()` helper and use it for every interpolated value (or build nodes with textContent); escape server-side previews as defense in depth.

**Implementation steps.**
1. Add `function esc(s){return String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}` to chat.html and observatory.html.
2. Wrap all interpolations in the innerHTML templates.
3. Add a test that renders the context preview for a project whose knowledge title contains `<img onerror>` and asserts the DOM-bound JSON is escaped or the script uses textContent.
4. Grep other templates for `innerHTML` with `${}` interpolation.

**Prerequisites.** None
**Regression risks.** Low
**Verification.** Manual/Playwright check that `<img src=x onerror=...>` renders as text in both modals; new test.

<a id="aud-0001"></a>
### AUD-0001 — Undefined `Path` raises NameError when a metric evidence reference is a filesystem path

- **Severity:** MEDIUM · **Category:** Runtime Error · **Confidence:** Confirmed
- **Subsystem:** Metrics / Project Intelligence · **Effort:** S · **Priority:** P2
- **Files:** `app/services/metrics.py:288`; `app/services/metrics.py:354`; `app/services/metrics.py:437`

**What is wrong.** `_has_verified_metric_evidence` calls `Path(ref)` but `pathlib.Path` is never imported in metrics.py.

**Evidence.** ruff F821 `Undefined name Path` at metrics.py:288. Reproduced: `_has_verified_metric_evidence(conn, 'reports/q4.pdf')` -> `NameError: name 'Path' is not defined` (raw/repro_output.txt).

**Expected.** Path-form evidence refs should be checked with `Path(ref).is_file()` (the code clearly intends this).

**Actual.** Any non-empty evidence ref not starting with `execution:`, `art-`, or `artifact:` crashes with NameError, surfacing as HTTP 500 from record_observation / forecast recording.

**Impact.** Users cannot record metric observations or forecasts that cite a file-path evidence reference; the failure looks like a server fault.

**Root cause.** Missing `from pathlib import Path` import (metrics.py imports math, sqlite3, uuid, datetime, typing only).

**Recommended remediation.** Add the missing import and add a regression test for path-form evidence refs.

**Implementation steps.**
1. Add `from pathlib import Path` to app/services/metrics.py imports.
2. Add test calling record_observation with an existing temp file path and a missing path; expect success and rejection respectively.

**Prerequisites.** None
**Regression risks.** Low. Behavior currently crashes, so any outcome is an improvement; confirm intended semantics for relative paths.
**Verification.** `pytest tests -k metric` plus the new test; `ruff check app/services/metrics.py --select F821` returns clean.

<a id="aud-0013"></a>
### AUD-0013 — Giant functions concentrate risk: `advance_deliberate_project` (1,538 lines), `run_all_20_acceptance_tasks` (884), `_run_single_dag_block` (662), `build_project_context_packet` (CC 103), `chat_deliberate_api` (CC 82)

- **Severity:** MEDIUM · **Category:** Unnecessary Complexity · **Confidence:** Confirmed
- **Subsystem:** Orchestration core, chat, context packets · **Effort:** L · **Priority:** P4
- **Files:** `app/services/orchestration/deliberate_loop.py:advance_deliberate_project`; `app/services/orchestration/acceptance_harness.py:run_all_20_acceptance_tasks`; `app/services/orchestration/work_mode.py:_run_single_dag_block`; `app/services/context_packet.py:build_project_context_packet`; `app/routes/chat.py:495 chat_deliberate_api`

**What is wrong.** Radon cyclomatic complexity grade F on 8+ functions; AST scan finds 40 functions >=120 lines in first-party non-test code.

**Evidence.** raw/radon_cc_D_plus.txt, raw/scan.json `long_functions_ge_120`.

**Expected.** Orchestration state machines decomposed so each branch is unit-testable.

**Actual.** Single functions own dozens of branches, making per-branch regression tests difficult and edits risky (the Increment 24 edits to `_run_single_dag_block` and `build_project_context_packet` added to these).

**Impact.** High change-risk and low testability in the most critical subsystems.

**Root cause.** Block-per-feature accretion.

**Recommended remediation.** Minimal viable improvement: convert `_run_single_dag_block` to a dispatch table of per-block handlers (one function each) and split build_project_context_packet into section builders; do not rewrite deliberate_loop wholesale.

**Implementation steps.**
1. Introduce `BLOCK_HANDLERS: Dict[str, Callable]` in work_mode.py and move each `if block_id == ...` body into its own function (pure move).
2. Split context_packet section builders (priority 1..8) into functions returning section dicts.
3. Run Increment 20/22/24 and milestone4 tests after each move.

**Prerequisites.** Existing tests must be green first (AUD-0030).
**Regression risks.** Medium; pure-move refactors verified by existing tests.
**Verification.** Radon CC for the two functions drops below C; all related tests unchanged.

<a id="aud-0003"></a>
### AUD-0003 — Default `pytest tests` run aborts at collection: two modules require undeclared `torch`

- **Severity:** MEDIUM · **Category:** Testing · **Confidence:** Confirmed
- **Subsystem:** Test infrastructure / Paged-KV · **Effort:** S · **Priority:** P1
- **Files:** `tests/test_increment17_comprehensive_verification.py:32`; `tests/test_paged_kv_real_model_authority.py:28`; `requirements.txt`

**What is wrong.** Both modules `import torch` at top level. torch/transformers are not in requirements.txt or the project venv, so collection errors stop the entire session (`Interrupted: 2 errors during collection`).

**Evidence.** Command `pytest tests -q` -> 2 collection errors, exit code 1, zero tests executed (raw/pytest_full.txt first attempt).

**Expected.** Optional-dependency tests skip (`pytest.importorskip`) or live in a separate marked/optional suite.

**Actual.** A fresh clone cannot run the default suite without manual --ignore flags; a CI job would fail before testing anything.

**Impact.** Silent loss of regression signal: developers must remember workarounds; real failures are hidden behind the collection abort.

**Root cause.** Hard torch imports in test modules plus no extras/optional-requirements file.

**Recommended remediation.** Use `pytest.importorskip('torch')`/`importorskip('transformers')` at module top and register an `optional-ml` requirements file.

**Implementation steps.**
1. Replace `import torch` with `torch = pytest.importorskip('torch')` in both modules.
2. Add requirements-ml.txt (torch, transformers) and document it.
3. Add pytest.ini registering markers `integration`, `live_network`, `gpu`.

**Prerequisites.** None
**Regression risks.** Low
**Verification.** `pytest tests --collect-only -q` exits 0 on the base venv.

<a id="aud-0035"></a>
### AUD-0035 — Test isolation: one session-scoped SQLite DB shared by all 1,500 tests causes order-dependent results

- **Severity:** MEDIUM · **Category:** Testing · **Confidence:** High confidence
- **Subsystem:** tests/conftest.py · **Effort:** M · **Priority:** P2
- **Files:** `tests/conftest.py:12-60`; `tests/test_fleet_reconciliation_e2e.py:18`; `tests/test_ui_states.py:34`; `tests/test_general_purpose_recovery.py (lineage)`; `tests/test_audit_r4_lifecycle_and_recovery.py`

**What is wrong.** conftest creates one temp data dir/DB per session. Four tests fail in the full run but pass when re-run on their own (fleet reconciliation x2: `DELETE FROM infrastructure_nodes` hits the append-only `worker_executions` trigger left by earlier tests; artifact lineage; cancellation-stage label). `test_ui_states::zero_machines` and the backup-schema assertion are likely further victims.

**Evidence.** Failed in full run; absent from the 68 that fail in isolation (raw/pytest_failed_rerun_head.txt).

**Expected.** Tests independent of order.

**Actual.** State accumulates across tests.

**Impact.** Flaky signal; failures depend on test ordering/selection.

**Root cause.** Session-scoped DB fixture without per-test cleanup.

**Recommended remediation.** Provide a per-module (or per-test) DB fixture via `QC_DATA_DIR` subdirs, or transaction rollback for tests needing a clean DB.

**Implementation steps.**
1. Add `fresh_db` fixture creating a new data dir + init_db and monkeypatching settings.
2. Mark state-sensitive tests to use it.

**Prerequisites.** None
**Regression risks.** Low (slower tests).
**Verification.** Run suite with `-p no:randomly` and with random order (pytest-randomly) — same results.


## LOW (18)

<a id="aud-0011"></a>
### AUD-0011 — Annotation-only undefined names (`sqlite3`, `Tuple`, `Union`, `Optional`)

- **Severity:** LOW · **Category:** Syntax / Type · **Confidence:** Confirmed
- **Subsystem:** Artifacts, orchestration, research providers · **Effort:** S · **Priority:** P3
- **Files:** `app/services/artifacts/service.py:124,476`; `app/services/orchestration/context_manager.py:73`; `app/services/orchestration/contract.py:30,254`; `app/services/orchestration/reporting.py:17`; `app/services/research/providers/base.py:94`

**What is wrong.** Names used only in annotations are not imported. All six files have `from __future__ import annotations`, so import-time behavior is unaffected.

**Evidence.** ruff F821 x8; each file confirmed to enable postponed evaluation.

**Expected.** All referenced names imported.

**Actual.** `typing.get_type_hints()` and pydantic/dataclass introspection on these signatures would raise NameError.

**Impact.** Latent; breaks type checkers and runtime annotation introspection.

**Root cause.** Missing imports masked by postponed annotations.

**Recommended remediation.** Add the imports.

**Implementation steps.**
1. Add `import sqlite3` / `from typing import Tuple, Union, Optional` as needed.

**Prerequisites.** None
**Regression risks.** None
**Verification.** `ruff check app --select F821` clean.

<a id="aud-0006"></a>
### AUD-0006 — Session tokens are stateless: logout does not revoke, and cookie lifetime ignores configuration

- **Severity:** LOW · **Category:** Security · **Confidence:** Confirmed
- **Subsystem:** Authentication · **Effort:** M · **Priority:** P3
- **REQUIRES PRODUCT DECISION: confirm whether remote/proxy access is planned.**
- **Files:** `app/auth.py:62-97`; `app/routes/auth.py:155-165`; `app/routes/auth.py:175-181`

**What is wrong.** `create_session_token` is an HMAC of `user:timestamp`; logout only deletes the cookie. A captured token stays valid until `session_expire_hours`. The cookie `max_age` is hard-coded to `72 * 3600` instead of `settings.session_expire_hours`.

**Evidence.** Source read: auth.py has no token store/denylist; routes/auth.py:163 `max_age=72 * 3600`; live service sets QC_SESSION_EXPIRE_HOURS=72 so values match today.

**Expected.** Logout invalidates the session server-side; cookie lifetime follows the one config setting.

**Actual.** Replay of a leaked cookie works after logout for up to 72h; changing QC_SESSION_EXPIRE_HOURS only changes server-side expiry, not the cookie.

**Impact.** Limited: single-admin loopback service (127.0.0.1), but behind any reverse proxy/tunnel this is a replay window.

**Root cause.** Stateless token design chosen for simplicity.

**Recommended remediation.** Add a small `session_revocations` table (token hash + expiry) checked in verify_session_token, and use settings.session_expire_hours for max_age.

**Implementation steps.**
1. Hash token (sha256) and insert on logout.
2. Check denylist in verify_session_token.
3. Replace literal 72*3600 with settings.session_expire_hours*3600.

**Prerequisites.** Schema change (new migration) — treat as high-risk per policy; get approval.
**Regression risks.** Medium (auth change). Test login/logout/CSRF flows.
**Verification.** Test: token rejected after logout; cookie Max-Age equals configured hours.

<a id="aud-0007"></a>
### AUD-0007 — `POST /login` has no CSRF protection (login CSRF) and rate-limits only by IP+username

- **Severity:** LOW · **Category:** Security · **Confidence:** High confidence
- **Subsystem:** Authentication · **Effort:** S · **Priority:** P4
- **Files:** `app/routes/auth.py:134-173`

**What is wrong.** The login form handler does not use a CSRF token; all other form posts use `verify_csrf`.

**Evidence.** Source read of login_submit; no csrf_token parameter.

**Expected.** Pre-session CSRF (double-submit) or SameSite protection is explicitly documented.

**Actual.** Mitigated partly by `samesite=lax` cookie; an attacker could still force a victim to log into the attacker's account (login CSRF).

**Impact.** Low for a single-operator tool.

**Root cause.** No session exists pre-login, so the existing session-derived CSRF scheme cannot apply.

**Recommended remediation.** Optionally add a signed pre-login nonce cookie; otherwise document the accepted risk.

**Implementation steps.**
1. Issue a short-lived signed nonce on GET /login; require it on POST.

**Prerequisites.** None
**Regression risks.** Low
**Verification.** Test POST /login without nonce -> 400.

<a id="aud-0012"></a>
### AUD-0012 — Mechanical lint debt: 180 unused imports, 45 empty f-strings, 19 unused variables, 3 redefinitions, 1 duplicate dict key, stray unreachable `return`

- **Severity:** LOW · **Category:** Dead Code · **Confidence:** Confirmed
- **Subsystem:** Cross-cutting · **Effort:** M · **Priority:** P3
- **Files:** `app/config.py:59 (unreachable `return p`)`; `app/services/orchestration/deliberate_loop.py:544 (duplicate key)`; `app/services/orchestration/tool_catalogue.py:494,854 (re-import of ast)`; `app/services/orchestration/work_mode.py`

**What is wrong.** `ruff --select F,E9`: F401 x180, F541 x45, F841 x19, F811 x3, F601 x1. vulture adds config.py:59 unreachable code and ~16 unused names at 90-100% confidence.

**Evidence.** raw/ruff_F_stats.txt, raw/vulture80.txt.

**Expected.** Clean F-rule baseline.

**Actual.** Noise hides real defects (see AUD-0001, AUD-0011) and several `unused variable` hits are computed-but-ignored results (e.g. worker.py:532 caps_json, machine_registry.py:240-241 ip/name) that may indicate lost logic.

**Impact.** Maintainability; possible lost intent in 19 assigned-but-unused values.

**Root cause.** Iterative development without a lint gate.

**Recommended remediation.** Apply `ruff --fix` for F401/F541 in a dedicated commit; manually review each F841 for lost logic before deleting.

**Implementation steps.**
1. Run ruff --fix --select F401,F541 on app/ and review diff.
2. Review each F841 individually.
3. Remove config.py:59 stray return after confirming workspaces_dir property is intact.

**Prerequisites.** AUD-0004 CI gate to prevent regrowth.
**Regression risks.** Low (F401 can hide re-exports: check `__init__.py` and dynamic imports before removing).
**Verification.** `ruff check app --select F` clean; full test suite unchanged.

<a id="aud-0005"></a>
### AUD-0005 — Direct third-party imports not declared in requirements.txt

- **Severity:** LOW · **Category:** Dependency · **Confidence:** Confirmed
- **Subsystem:** Dependencies · **Effort:** S · **Priority:** P3
- **Files:** `app/services/research/providers/duckduckgo.py`; `app/services/paged_kv/model_loader.py:33-34`; `app/services/paged_kv/pytorch_adapter.py:21-22`; `app/config.py (pydantic)`; `app/routes/*.py (starlette)`

**What is wrong.** App code imports `duckduckgo_search`, `torch`, `transformers` (optional ML path), plus `pydantic`, `starlette`, `httpcore` which are only transitive dependencies of fastapi/httpx.

**Evidence.** AST import scan vs requirements.txt (raw/analyze3.py). `declared but never imported`: only jinja2 (used implicitly by Jinja2Templates, acceptable).

**Expected.** Every directly imported package is declared (or explicitly optional).

**Actual.** torch/transformers are required by paged_kv modules at import time; duckduckgo_search is imported (verify it is inside a try/except). Transitive packages could disappear on upstream refactors.

**Impact.** Import failures on clean installs if paged_kv or the duckduckgo fallback is reached.

**Root cause.** Dependencies added ad hoc during feature work.

**Recommended remediation.** Declare pydantic and starlette; document torch/transformers as optional extras and guard paged_kv imports; confirm duckduckgo_search import is guarded or replace with declared `ddgs`.

**Implementation steps.**
1. Add pydantic, starlette to requirements.txt.
2. Move torch/transformers to requirements-ml.txt (see AUD-0003).
3. Check duckduckgo.py line with `duckduckgo_search` import for a guarded fallback.

**Prerequisites.** None
**Regression risks.** Low
**Verification.** `pip install -r requirements.txt` in a clean venv then `python -c 'import app.main'`.

<a id="aud-0039"></a>
### AUD-0039 — README advertises '470+ Tests Passed' while the current suite is 1,503 tests with 68 standing failures

- **Severity:** LOW · **Category:** Documentation · **Confidence:** Confirmed
- **Subsystem:** Documentation · **Effort:** S · **Priority:** P4
- **Files:** `README.md (tests badge, line 6)`; `docs/verified-work/AUDIT_FINDINGS_REGISTER.json (earlier audit, IDs AUD-01..AUD-12)`

**What is wrong.** The README test badge is a static, stale claim; it also still carries a 'production-readiness claims below are historical' overlay from an earlier audit.

**Evidence.** README.md badge `Tests-470%2B%20Passed`; measured: 1,421 passed / 72 failed / 10 skipped (full run) and 68 deterministic failures (AUD-0030).

**Expected.** Badge/claims reflect the measured state or are removed.

**Actual.** Overstates verification status.

**Impact.** Misleads operators and future agents about confidence.

**Root cause.** Static badge.

**Recommended remediation.** Replace the badge with a CI-generated one (after RT-E1) or remove it; note that this audit's IDs (AUD-0001..) are distinct from the earlier two-digit register.

**Implementation steps.**
1. Edit README badge after RT-F7 establishes a green baseline.
2. Link docs/code-audit/AUDIT_INDEX.md from README.

**Prerequisites.** RT-F7
**Regression risks.** None
**Verification.** README claims match CI.

<a id="aud-0018"></a>
### AUD-0018 — Uploaded-file FTS query applies BM25 `LIMIT 24` before scoping to the requested files, so out-of-scope matches crowd out in-scope passages

- **Severity:** LOW · **Category:** Broken Feature · **Confidence:** High confidence
- **Subsystem:** File ingestion retrieval · **Effort:** S · **Priority:** P3
- **Files:** `app/services/orchestration/file_ingestion.py:query_ingested_files_context (FTS block)`

**What is wrong.** The MATCH query returns the top 24 hits across every file in the database and only afterwards filters `file_id in id_set`. If no in-scope row survives, the code falls back to the first 16 sections of the requested files.

**Evidence.** Logic read. Repro with 60 competing out-of-project files took the leading-sections fallback path (`fell_back_to_leading_sections: true`, raw/repro2_output.txt); small files still contained the answer, so end-to-end loss was not demonstrated.

**Expected.** Ranked search restricted to the project/work/file scope in SQL.

**Actual.** Relevance degrades as the global corpus grows; large documents may lose their relevant passages.

**Impact.** Lower-quality answers in multi-project databases.

**Root cause.** FTS UNINDEXED columns filtered in Python.

**Recommended remediation.** Add `AND file_id IN (...)` (or `project_id = ?`) to the SQL and raise LIMIT only after scoping.

**Implementation steps.**
1. Parameterize file_id IN (...) inside the query.
2. Add test with a large out-of-scope corpus and a deep passage in a long in-scope file.

**Prerequisites.** None
**Regression risks.** Low
**Verification.** New test.

<a id="aud-0010"></a>
### AUD-0010 — `record_contradiction` defined twice in knowledge_store.py; the first definition is shadowed and dead

- **Severity:** LOW · **Category:** Duplicate Implementation · **Confidence:** Confirmed
- **Subsystem:** Knowledge store · **Effort:** S · **Priority:** P3
- **Files:** `app/services/knowledge_store.py:807`; `app/services/knowledge_store.py:896`

**What is wrong.** Two functions with the same name but incompatible signatures: `(record_a_id, record_b_id, details)` and `(knowledge_id, contradicting_knowledge_id, reason)`. Python keeps only the second.

**Evidence.** ruff F811 at 896; grep shows no callers of knowledge_store.record_contradiction in app/.

**Expected.** One function with a clear contract.

**Actual.** Any caller written against the first signature would pass the wrong arguments silently.

**Impact.** Latent trap; currently no caller found.

**Root cause.** Two features added at different stages with the same name.

**Recommended remediation.** Rename the first to `record_direct_contradiction_conflict` (or delete after verifying no external consumers).

**Implementation steps.**
1. Search scripts/ and docs for external callers.
2. Rename or remove line 807 definition.

**Prerequisites.** Check scripts/ and tests for dynamic use.
**Regression risks.** Low
**Verification.** `ruff check --select F811` clean; tests pass.

<a id="aud-0036"></a>
### AUD-0036 — Live-hardware/network tests are not marked or skipped, and the live GPU test failed in this run

- **Severity:** LOW · **Category:** Testing · **Confidence:** High confidence
- **Subsystem:** Live tests (GPU, fleet, research) · **Effort:** S · **Priority:** P2
- **Files:** `tests/test_increment23_qc_gpu_worker.py::test_live_gtx_1650_super_radix_kv_reuse_schema_decoding_and_sub50ms_cancel`; `tests/test_live_multistage_research_integration.py`; `tests/test_increment18_live_native_project_e2e.py`; `tests/test_live_web_research.py:20-21 (unregistered `integration`/`live_network` marks)`

**What is wrong.** Live tests run by default (SSH to laptop/pi, GPU worker, web research). The GPU test failed (`assert N > N`) in the full run and again in both re-runs, although it passed when run alone earlier in this session; two re-runs were executing concurrently and may have contended for the single GPU.

**Evidence.** junit.xml failure; pytest warnings `Unknown pytest.mark.live_network`.

**Expected.** Live tests opt-in via marker; hardware-timing assertions robust to contention.

**Actual.** Default `pytest` depends on fleet state and GPU availability.

**Impact.** Non-deterministic results; possible side effects on live fleet.

**Root cause.** No pytest.ini/marker policy.

**Recommended remediation.** Register markers, add `-m 'not live'` default in pytest.ini, make timing assertions relative/robust.

**Implementation steps.**
1. Add pytest.ini with markers and addopts.
2. Mark live tests; document opt-in command.

**Prerequisites.** None
**Regression risks.** Low
**Verification.** Default run makes no network/SSH/GPU calls (verify with socket-block fixture).

<a id="aud-0014"></a>
### AUD-0014 — Production package ships acceptance/benchmark harnesses (`acceptance_harness.py`, 1,637 lines) and a 2.2 MB committed patch/evidence set

- **Severity:** LOW · **Category:** Architecture · **Confidence:** High confidence
- **Subsystem:** Repository hygiene · **Effort:** M · **Priority:** P4
- **REQUIRES PRODUCT DECISION: evidence retention policy.**
- **Files:** `app/services/orchestration/acceptance_harness.py`; `docs/remediation/evidence/working_tree_patch.diff (2.25 MB)`; `audit_evidence/ (27 files)`; `run_sonoma_recovery_acceptance.py`

**What is wrong.** Test/benchmark scaffolding lives in the importable `app` package; large historical evidence artifacts are tracked.

**Evidence.** `git ls-files` inventory; only tracked file >1 MB is working_tree_patch.diff.

**Expected.** Harness code under tests/ or tools/; evidence archived outside the source tree.

**Actual.** Increases attack surface/import weight and makes first-party metrics misleading.

**Impact.** Maintenance noise; no functional defect.

**Root cause.** Stage-gated certification workflow.

**Recommended remediation.** Move harness to `tools/` or `tests/harness/`; archive evidence to a release tag/branch. Requires confirming no runtime import of acceptance_harness.

**Implementation steps.**
1. grep for imports of acceptance_harness (including scripts/ and tests/).
2. Relocate and fix imports.

**Prerequisites.** Verify indirect consumers.
**Regression risks.** Low-Medium
**Verification.** Test suite and `python -c 'import app.main'` pass.

<a id="aud-0015"></a>
### AUD-0015 — Standing Watch parses untrusted RSS/Atom with stdlib `xml.etree` instead of defusedxml

- **Severity:** LOW · **Category:** Security · **Confidence:** High confidence
- **Subsystem:** Standing Watch · **Effort:** S · **Priority:** P3
- **Files:** `app/services/orchestration/standing_watch.py:188`; `vps_agent/standing_watch_probe.py`

**What is wrong.** bandit B314: `xml.etree.ElementTree.fromstring` on remote feed content.

**Evidence.** bandit.json B314 at standing_watch.py:188. defusedxml is now a declared dependency (Increment 24).

**Expected.** Untrusted XML parsed via defusedxml.

**Actual.** Stdlib expat does not fetch external entities but is not hardened against all entity-expansion variants on older libexpat builds.

**Impact.** Low; requires a hostile feed that a user explicitly watches.

**Root cause.** Predates defusedxml dependency.

**Recommended remediation.** Swap to `defusedxml.ElementTree.fromstring` and catch DefusedXmlException.

**Implementation steps.**
1. Replace import at standing_watch.py (and the probe if it parses XML).
2. Add test with a DOCTYPE entity payload expecting rejection.

**Prerequisites.** None
**Regression risks.** Low
**Verification.** New test + Increment 21 tests.

<a id="aud-0034"></a>
### AUD-0034 — Individual broken tests: missing import (`acceptance_harness`), obsolete fault-injection request, outdated assertions

- **Severity:** LOW · **Category:** Testing · **Confidence:** Confirmed
- **Subsystem:** Test suite · **Effort:** M · **Priority:** P3
- **Files:** `tests/test_increment19_general_coordinator_transfer_e2e.py:461`; `tests/test_increment18_live_native_project_e2e.py`; `tests/test_migration_robustness_and_backup.py:243`; `tests/test_stage08c1_loop_detection.py:499`; `tests/test_general_purpose_recovery.py`; `tests/test_live_multistage_research_integration.py`; `tests/test_worker_reliability.py`; `tests/test_stage01_security.py`

**What is wrong.** (a) increment19 test references `acceptance_harness` without importing it (NameError). (b) increment18 e2e posts fault-injection parameters the API now rejects (`prohibited`). (c) migration-backup test asserts `software_review_items` is absent from a pre-migration backup but it exists. (d) diagnostics test gets 401 instead of 200. (e) prompt-format tests expect markers (`Grounded Factual Claims:`, `<data source="verified_knowledge_base">`) no longer emitted. (f) worker tests expect old error messages ('terminal state cancelled') but get credential errors.

**Evidence.** Tracebacks in raw/junit.xml; tail excerpts in this audit's notes.

**Expected.** Tests track current contracts.

**Actual.** Stale assertions/imports.

**Impact.** Loss of coverage for worker reliability, backup/restore migration, loop-detection diagnostics.

**Root cause.** Test upkeep lag.

**Recommended remediation.** Fix each test individually; for (c) and (d) first confirm whether the product behavior or the assertion is wrong.

**Implementation steps.**
1. Add `from app.services.orchestration import acceptance_harness` to the increment19 test.
2. Investigate (c): backup test may be polluted by a shared session DB (see AUD-0035).
3. Investigate (d): diagnostics endpoint auth — confirm intended auth and update fixture.

**Prerequisites.** None
**Regression risks.** Low
**Verification.** Each test passes individually and in full run.

<a id="aud-0040"></a>
### AUD-0040 — Running the test suite modifies tracked files; the committed research-runtime mirror was stale relative to its generator

- **Severity:** LOW · **Category:** Testing · **Confidence:** Confirmed
- **Subsystem:** Test suite / generated research runtime · **Effort:** S · **Priority:** P2
- **Files:** `tests/test_audit_r4_live_interruption_checks.py:60`; `tests/test_native_worker_stage.py:44`; `scripts/build_retrieval_worker.py:18-39`; `vps_agent/research_runtime/retrieval.py`; `vps_agent/research_runtime/runtime-manifest.json`; `docs/verified-work/evidence/audit-live-interruption-checks-20261105.json`

**What is wrong.** After one full test run, `git status` showed three tracked files modified: the dated live-interruption evidence JSON (rewritten with current timestamps, PIDs and project IDs), `vps_agent/research_runtime/retrieval.py` (+16 comment/docstring lines) and `runtime-manifest.json` (source/packaged SHA-256 values changed).

**Evidence.** `git diff` captured in raw/test_side_effects.patch (then restored to the committed state). The retrieval.py/manifest diff shows the generator output differs from what is committed, i.e. the mirror had not been regenerated after `app/services/research/retrieval.py` last changed.

**Expected.** Tests do not write to tracked files; generated artifacts are rebuilt by an explicit build step and verified (not rewritten) by tests; evidence JSON is written to a temp/untracked path.

**Actual.** Tests regenerate tracked generated files and overwrite a tracked, dated evidence record, so running the suite silently dirties the working tree and can alter historical evidence.

**Impact.** Risk of accidentally committing regenerated artifacts or losing evidence provenance; the stale mirror means the packaged worker runtime may differ from the controller's research runtime until rebuilt (comment-only for retrieval.py in this diff, but manifest hashes show a genuine mismatch).

**Root cause.** Generation and verification combined in tests.

**Recommended remediation.** Make the evidence test write to `tmp_path`; split the mirror test into a read-only verification that fails if regeneration would change files, and rebuild the mirror with `scripts/build_retrieval_worker.py` as an explicit committed step.

**Implementation steps.**
1. Point test_audit_r4_live_interruption_checks output at tmp_path (or an ignored directory).
2. In test_native_worker_stage compare generated output to committed files instead of writing them.
3. Run scripts/build_retrieval_worker.py once and commit the refreshed mirror + manifest (owner review: it is a deployed-worker artifact).
4. Add a CI check that `git diff --exit-code` is clean after the test run.

**Prerequisites.** Owner approval to regenerate the deployed worker runtime.
**Regression risks.** Low-Medium (touches worker packaging).
**Verification.** After a full test run `git status --porcelain` shows no tracked modifications.

<a id="aud-0020"></a>
### AUD-0020 — Failed `/work/create` leaves ingested files unattached (orphaned in the global workbench)

- **Severity:** LOW · **Category:** Reliability / Data Integrity · **Confidence:** Confirmed
- **Subsystem:** Work Mode / File ingestion · **Effort:** S · **Priority:** P4
- **Files:** `app/routes/work.py (go() in work_create_form)`; `app/services/orchestration/work_mode.py:create_work_session`

**What is wrong.** Files are ingested before the session is validated; if session creation fails (bad workspace path, invalid DAG) the ingested rows and CAS blobs remain with no project/session.

**Evidence.** Reproduced: raw/repro_output.txt `WorkModeError` and unattached ingested row remains.

**Expected.** Atomic create-or-nothing, or files marked as workbench items intentionally.

**Actual.** Files appear in `/files` global workbench, which may confuse users; not data loss.

**Impact.** Cosmetic/storage clutter.

**Root cause.** Two-step flow without compensation.

**Recommended remediation.** Validate session inputs first or delete freshly ingested files on failure.

**Implementation steps.**
1. Wrap create in try/except that calls delete_ingested_file for ids ingested in this request.

**Prerequisites.** None
**Regression risks.** Low
**Verification.** Test failure path leaves zero new rows.

<a id="aud-0021"></a>
### AUD-0021 — Orchestration/Work list views issue per-row queries (N+1 pattern)

- **Severity:** LOW · **Category:** Performance · **Confidence:** Suspected
- **Subsystem:** Work Mode / Projects detail · **Effort:** M · **Priority:** P5
- **Files:** `app/services/orchestration/work_mode.py:list_work_sessions`; `app/routes/projects.py:79-175 project_detail`

**What is wrong.** `list_work_sessions` loops up to 50 sessions calling `wm.list_task_contracts` and approval/lease queries per session; `project_detail` performs ~30 service calls per page view.

**Evidence.** Source read; not measured. Radon CC D(28) for project_detail.

**Expected.** Batched queries or lazy tabs.

**Actual.** Latency grows linearly with sessions/projects.

**Impact.** Unmeasured; likely negligible at current data volumes (personal scale).

**Root cause.** Per-entity helper reuse.

**Recommended remediation.** Measure first; if >200 ms, batch with GROUP BY queries and load only the active tab data in project_detail.

**Implementation steps.**
1. Time endpoints with 50+ sessions.
2. Batch if warranted.

**Prerequisites.** None
**Regression risks.** Low
**Verification.** Before/after timing.

<a id="aud-0019"></a>
### AUD-0019 — Work form handlers swallow errors: multipart parse failure in `/work/create` is silently ignored

- **Severity:** LOW · **Category:** Runtime Error · **Confidence:** Confirmed
- **Subsystem:** Work Mode routes · **Effort:** S · **Priority:** P2
- **Files:** `app/routes/work.py:295`

**What is wrong.** `except Exception: pass` around `await request.form()`; a malformed/oversized upload yields a session created without the files and no message.

**Evidence.** Source read.

**Expected.** User is told their upload failed.

**Actual.** Session launches without the attachments; user believes files were analyzed.

**Impact.** Silent data omission from a requested analysis.

**Root cause.** Defensive wrapper added with Increment 24.

**Recommended remediation.** Catch specific parse errors and redirect with `?error=` message.

**Implementation steps.**
1. Narrow the except; redirect to /work?error=....

**Prerequisites.** None
**Regression risks.** Low
**Verification.** Test posting corrupt multipart.

<a id="aud-0022"></a>
### AUD-0022 — Pipeline-parallel stage server binds all interfaces; unauthenticated vps_agent URL opener allows `file:` schemes

- **Severity:** LOW · **Category:** Security · **Confidence:** Suspected
- **Subsystem:** pipeline_parallel, vps_agent capabilities · **Effort:** S · **Priority:** P4
- **REQUIRES PRODUCT DECISION: is pipeline_parallel a supported feature?**
- **Files:** `app/services/pipeline_parallel/stage1_server.py:25`; `vps_agent/capabilities.py:130`

**What is wrong.** bandit B104 (0.0.0.0 bind) and B310 (urlopen without scheme allowlist).

**Evidence.** bandit.json; code not traced for reachability (experimental subsystem).

**Expected.** Loopback/authenticated bind; scheme allowlist.

**Actual.** Needs inspection; may be test-only/experimental.

**Impact.** Unknown pending inspection.

**Root cause.** Experimental code.

**Recommended remediation.** Confirm whether stage1_server is reachable in production; add scheme allowlist (https only) to capabilities.py:130.

**Implementation steps.**
1. Inspect callers and deployment docs.
2. Restrict schemes.

**Prerequisites.** None
**Regression risks.** Low
**Verification.** Unit tests.

<a id="aud-0008"></a>
### AUD-0008 — Local GPU inference daemon exposes unauthenticated mutating endpoints on loopback

- **Severity:** LOW · **Category:** Security · **Confidence:** Confirmed
- **Subsystem:** qc_gpu_worker (Phase 4) · **Effort:** S · **Priority:** P3
- **Files:** `qc_gpu_worker/daemon.py:586-698`; `qc_gpu_worker/__main__.py`

**What is wrong.** `/v1/chat/completions`, `/v1/models/switch`, `/v1/requests/{id}/cancel`, `/api/generate` require no credential. The daemon binds 127.0.0.1:8091 by default.

**Evidence.** Route inventory shows 9 daemon routes with no auth check; default host from QC_GPU_WORKER_HOST=127.0.0.1.

**Expected.** Local daemon requires a shared secret so other local processes/SSRF cannot drive the GPU or swap models.

**Actual.** Any local process (or an SSRF primitive reaching loopback) can run inference, switch the active model, or cancel in-flight requests.

**Impact.** Low on a personal workstation; relevant if the daemon host/port is ever changed to a non-loopback address.

**Root cause.** Designed as a trusted local sidecar (my Increment 23).

**Recommended remediation.** Add optional bearer token (QC_GPU_WORKER_TOKEN) enforced by middleware, sent by app/services/inference.py; refuse non-loopback bind without a token.

**Implementation steps.**
1. Add FastAPI dependency checking Authorization when token configured.
2. Refuse to start with --host != 127.0.0.1 unless token set.
3. Pass token from settings in inference client.

**Prerequisites.** None
**Regression risks.** Low
**Verification.** Test: 401 without token when configured; health stays open.


## INFO (2)

<a id="aud-0023"></a>
### AUD-0023 — Enrollment token IDs and operational identifiers are committed in report documents

- **Severity:** INFO · **Category:** Security · **Confidence:** High confidence
- **Subsystem:** Documentation hygiene · **Effort:** S · **Priority:** P3
- **Files:** `QWEN_LAPTOP_NODE_REPORT.md:134`; `VPS_ENROLLMENT_AND_AUTH_REPORT.md:134`; `docs/remediation/reports/STAGE_09_PHASE3_LIVE_NETWORK_CERTIFICATION.md:183,232,255`

**What is wrong.** Reports contain `enr_...` enrollment token identifiers (values redacted in this audit).

**Evidence.** git grep pattern `enr_[0-9a-f]{12,}` (values not reproduced).

**Expected.** Only revoked/used tokens documented, ideally truncated.

**Actual.** Documents state these tokens were single-use/used or revoked; not confirmed for every instance.

**Impact.** Low if all are consumed; confirm.

**Root cause.** Evidence reports embedded raw IDs.

**Recommended remediation.** Verify each token is used/revoked in the live DB and truncate identifiers in docs.

**Implementation steps.**
1. Query worker_enrollment_tokens for the listed IDs and confirm used_at/revoked.
2. Truncate to prefix in docs.

**Prerequisites.** Read-only DB check.
**Regression risks.** None
**Verification.** git grep returns no full-length IDs.

<a id="aud-0024"></a>
### AUD-0024 — Large unversioned working tree (≈187 untracked/modified entries) including one-off scripts, deliverables and source documents

- **Severity:** INFO · **Category:** Documentation · **Confidence:** Confirmed
- **Subsystem:** Repository hygiene · **Effort:** S · **Priority:** P4
- **REQUIRES PRODUCT DECISION: owner must classify deliverables vs scratch.**
- **Files:** `repository root (git status)`

**What is wrong.** At the audited commit the working tree held ≈187 untracked/modified paths (prior Sonoma/Russian River deliverables, ~60 run_*/verify_* scripts, scratch/, tmp_* staging dirs) plus this audit’s own docs.

**Evidence.** `git status --porcelain` counts at audit start (187) and `git ls-files --others` (778 before gitignore filtering variant).

**Expected.** Deliverables/evidence stored deliberately; temp dirs ignored.

**Actual.** Risk of accidental commit/loss; confusing signal for future agents.

**Impact.** Process risk only.

**Root cause.** Iterative operational work in-repo.

**Recommended remediation.** Decide per group: commit under docs/, move to an archive folder, or add to .gitignore (tmp_*, scratch/). Do not delete without owner approval.

**Implementation steps.**
1. Group paths by purpose.
2. Commit/ignore/archive per group.

**Prerequisites.** Owner approval.
**Regression risks.** None
**Verification.** `git status` is empty or intentional.


## Decisions Required

- **AUD-0006** — REQUIRES PRODUCT DECISION: confirm whether remote/proxy access is planned.
- **AUD-0014** — REQUIRES PRODUCT DECISION: evidence retention policy.
- **AUD-0022** — REQUIRES PRODUCT DECISION: is pipeline_parallel a supported feature?
- **AUD-0024** — REQUIRES PRODUCT DECISION: owner must classify deliverables vs scratch.
- **AUD-0032** — REQUIRES PRODUCT DECISION: is `BLOCKED` the intended outcome for these scenarios?

## Reviewed and NOT reported as findings (false-positive review)

- **CSRF 'gaps' on ~63 mutating routes** (my route heuristic): false positive. Spot-checked `/projects/*` (uses `_guard` = session + `verify_csrf`), `/infrastructure/*` (`_guard`), `/api/v1/artifacts/*` (`_authenticate_request(mutating=True)`). Not every handler was read; this is a sampled conclusion.
- **`_is_safe_tar_member_path` unused (backup.py:185)**: not a security gap. Restore uses `_validate_tar_member_safety` plus a resolved-path `is_relative_to` containment check (backup.py:930-948). The helper is simply redundant (see 04).
- **31 f-string SQL executes / ruff S608 (28)**: sampled sites build placeholder lists (`IN (?,?,..)`) or internal column lists with bound parameters; no injection path found. Not every site was traced.
- **Hard-coded secret-like strings**: ruff/AST hits were identifiers/placeholders; git-grep for key/token formats found only test fixtures (dummy `BEGIN PRIVATE KEY` text) and truncated enrollment IDs (AUD-0023). Live service config is `QC_ENV=production` with non-default secret/admin password (checked by length/default-equality only; values never read into this report).
- **vps_agent/research_runtime/* vs app/services/research/***: intentional generated mirror (tests/test_native_worker_stage.py asserts the packaged copy equals source with a namespace replacement).
- **`route files not included in main: settings`**: false positive (imported as `settings_route`).