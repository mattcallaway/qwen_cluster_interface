# Deep Audit Report — Units IQ-01 (285-Route Security & Authorization Audit) & IQ-10 (36 Templates + 2 JS Files Wiring, XSS & CIS Dead-Code Verification)

Repository: `c:\Users\Matt C\.gemini\antigravity-ide\scratch\qwen-collective` (`audit/cis-deep-2026-12-08`)  
Non-destructive compliance: **Verified** (zero repository files created, modified, or deleted; zero writes to `data/` or `index.sqlite`).  
De-duplication against baseline `docs/code-audit/2026-12-08-0229-main-local/findings.json` (`AUD-0001..AUD-0040`): **Verified** — known findings (`AUD-0006` stateless logout, `AUD-0007` login CSRF, `AUD-0008` unauthenticated `qc_gpu_worker`, `AUD-0019/0020` `/work/create` Batch-1 fix, `AUD-0038` `chat.html` & `observatory.html` `innerHTML` Batch-1 fix) are excluded below; only **15 newly discovered defects / unfixed sibling bugs** are reported.

---

## 1. Newly Discovered Defects (IQ-01 & IQ-10)

### NEW-01 — Compromised Worker Node Token (`node:<id>`) Can Self-Approve Human Gates, Escalate Autonomy, Rewrite Plans, and Exfiltrate All Projects Across 32 Unprotected `_auth()` Routes
- **Severity / Confidence**: **CRITICAL** | **Confirmed (1.00)**
- **Locations**:
  - `app/routes/orchestration.py:29-70` (`_auth`)
  - `app/routes/orchestration.py:268-485, 514-684` (32 project/orchestration endpoints)
  - `app/services/orchestration/approval_manager.py:52-133` (`approve_plan`, `decide`)
- **Symbols / Routes**:
  - `_auth`, `api_create_project` (`POST /api/v1/orchestration/projects`), `api_intake` (`POST /api/v1/projects/{project_id}/orchestration/intake`), `api_generate_plan` (`POST .../plan`), `api_edit_plan` (`PUT .../plan`), `api_approve_plan` (`POST .../approve`), `api_replan` (`POST .../replan`), `api_start` (`POST .../start`), `api_step` (`POST .../step`), `api_pause`/`resume`/`cancel`/`retry_task`, `api_autonomy` (`POST .../autonomy`), `api_decide_approval` (`POST .../approvals/{approval_id}`), `api_steer_run` (`POST .../steer`), `api_park_run`/`cancel_run`/`resume_run`, plus 14 `GET /api/v1/projects/{project_id}/orchestration/*` read/artifact download endpoints (`281-311`, `419-424`, `437-474`, `514-537`, `582-638`).
- **Root Cause**: `_auth(request, mutating)` (`orchestration.py:45-62`) authenticates any active `worker_auth_tokens` Bearer credential (`qcw_...`) as `user = f"node:{row['node_id']}"`. Only the 4 canonical ADR-01 endpoints at `orchestration.py:109-263` (`POST /api/v1/orchestrator/runs`, `/runs/{run_id}/plan`, `/runs/{run_id}/approve`, `/tick`) check `if user.startswith("node:") or user.startswith("worker:"): raise Forbidden(...)` (and `/tick` checks `user != "admin"`). All **32** `/api/v1/projects/{project_id}/orchestration/*` and `/api/v1/orchestration/projects` endpoints call `_auth()` with **zero** human-operator check and **zero** project-ownership check, and `approval_manager.approve_plan()` / `approval_manager.decide()` perform no `actor` principal validation.
- **Concrete Exploit Scenario**: An attacker who compromises a remote edge/laptop worker (`Authorization: Bearer qcw_...`) can:
  1. Rewrite any project's execution plan (`PUT /api/v1/projects/{id}/orchestration/plan`, line `329`);
  2. Self-approve the plan (`POST /api/v1/projects/{id}/orchestration/approve`, line `338`), completely bypassing the worker ban on `POST /api/v1/orchestrator/runs/{run_id}/approve`;
  3. Escalate project autonomy to maximum (`POST .../autonomy` with `{"level": 3}`, line `410`);
  4. Self-approve pending high-risk task/budget/deliverable human approval gates (`POST .../approvals/{approval_id}` with `{"decision": "approved"}`, line `427`);
  5. Drive execution (`POST .../start` and `POST .../step`, lines `380-407`, bypassing `/api/v1/orchestrator/tick`'s admin gate); and
  6. Download any artifact in any project (`GET .../artifacts/{artifact_id}/download`, line `463`), bypassing lease-scoped worker artifact access in `worker.py:721-764`.
- **Suggested Fix**: Make `_auth()` reject `node:*` / `worker:*` principals by default (or split `_require_human_operator(request, mutating)` vs `_require_worker_node(request)`), enforce `_ensure_human_operator(user)` + project-ownership check across all 32 `/api/v1/projects/{project_id}/orchestration/*` and `/api/v1/orchestration/projects` routes, and enforce `if actor.startswith(("node:", "worker:")): raise Forbidden(...)` inside `approval_manager.approve_plan()` and `approval_manager.decide()` for defense in depth.

---

### NEW-02 — Blanket Superuser Elevation of Worker Tokens (`node:*` / `worker:*`) in `deliverables.py` Defeats Task-Lease Artifact Isolation and Bypasses `/transfer` & `/promote` Worker Bans
- **Severity / Confidence**: **HIGH** | **Confirmed (1.00)**
- **Locations**: `app/routes/deliverables.py:28-148, 449-655, 785-877` (contrasted with lease-fenced `app/routes/worker.py:721-764`)
- **Symbols / Routes**:
  - `_require_auth`, `_user_can_access_project` (`92`), `_user_can_access_artifact` (`101`)
  - Read routes: `GET /api/v1/artifacts` (`449`), `GET /api/v1/artifacts/{artifact_id}` (`492`), `/preview` (`500`), `/download` (`523`), `/lineage` (`571`), `/sandboxed-preview` (`820`), `GET /api/v1/projects/{project_id}/artifacts` (`808`)
  - Mutating routes: `POST /api/v1/artifacts/{artifact_id}/reuse` (`579`), `/revise` (`610`), `/knowledge` (`642`), `/create-project` (`785`), `/revoke` (`852`)
- **Root Cause**: `_user_can_access_project` (`deliverables.py:92`), `_user_can_access_artifact` (`101`), and `api_list_artifacts` (`485`) explicitly treat `user.startswith("node:") or user.startswith("worker:")` as global superusers alongside `"admin"`, returning `True` for every project and every `visibility='private'` artifact. Although `POST /api/v1/artifacts/{id}/transfer` (`667`) and `/promote` (`744`) added explicit `if user.startswith("node:")` blocks, **12 sibling REST endpoints** did not.
- **Concrete Exploit Scenario**:
  1. Any worker token can enumerate and download **every private artifact across every project** via `GET /api/v1/artifacts` and `GET /api/v1/artifacts/{id}/download`, rendering the strict active-lease check in `GET /api/v1/worker/tasks/{task_id}/artifacts/{artifact_id}` (`worker.py:721-764`) moot.
  2. Calling `POST /api/v1/artifacts/{id}/reuse` (`579-607`) invokes the exact same `artifact_service.reuse_artifact_in_project()` as `/transfer` (`710`) without any `node:*` restriction — a 1-line bypass of `/transfer`.
  3. Calling `POST /api/v1/artifacts/{id}/knowledge` (`642-654`) invokes the exact same `artifact_service.extract_knowledge_from_artifact()` as `/promote` (`771`) without any `node:*` restriction — a 1-line bypass of `/promote`.
  4. Calling `POST /api/v1/artifacts/{id}/revise` (`610`) or `/revoke` (`852`, where `_user_can_access_project` at line `866` returns `True` for `node:*`) allows a compromised worker to overwrite or revoke any operator deliverable across the fleet.
- **Suggested Fix**: Remove `user.startswith("node:") or user.startswith("worker:")` from `_user_can_access_project`, `_user_can_access_artifact`, and `api_list_artifacts`, and reject worker tokens on `/api/v1/artifacts*` (forcing workers to use only the lease-bound `/api/v1/worker/tasks/{task_id}/artifacts*` endpoints).

---

### NEW-03 — Worker Token Data Exfiltration & Controller GPU Inference Abuse Across 16 Unprotected `_auth()` Endpoints in `files.py`, `work.py`, `studio.py`, and `watches.py`
- **Severity / Confidence**: **HIGH** | **Confirmed (1.00)**
- **Locations**:
  - `app/routes/files.py:45-64` (`GET /api/v1/files`), `144-156` (`GET /api/v1/files/{file_id}`), `167-179` (`POST /api/v1/files/compare`), `182-194` (`POST /api/v1/files/ask`)
  - `app/routes/work.py:43-48` (`GET /api/v1/work/blocks`), `51-66` (`POST /api/v1/work/dag/compile`), `69-74` (`GET /api/v1/work/sessions`), `111-116` (`GET /api/v1/work/sessions/{session_id}`)
  - `app/routes/studio.py:44-49` (`GET /api/v1/studio/sandbox`), `52-59` (`GET /api/v1/studio/runs`), `94-99` (`GET /api/v1/studio/runs/{run_id}`)
  - `app/routes/watches.py:43-83` (`GET /api/v1/watches/{presets,topics,sentinels,alerts}`), `94-106` (`GET /api/v1/watches`), `146-151` (`GET /api/v1/watches/{watch_id}`)
- **Root Cause**: All 4 routers import `_auth` from `orchestration.py` and added `_ensure_human_operator(user)` / `_ensure_human(user)` selectively to some write endpoints while leaving all read endpoints and 3 `POST` endpoints open to `node:<id>` worker tokens.
- **Concrete Exploit Scenario**: A compromised remote worker token can exfiltrate full parsed tables/text of all operator-uploaded Excel/PDF/Word files (`GET /api/v1/files/{file_id}`), consume controller Qwen GPU inference over arbitrary ingested documents (`POST /api/v1/files/ask`, `POST /api/v1/files/compare`), read all Software Studio candidate source code/diffs (`GET /api/v1/studio/runs/{run_id}`), trigger live controller-to-laptop SSH probes (`GET /api/v1/studio/sandbox`), and read all human Work Mode sessions and Standing Watch configurations/alerts.
- **Suggested Fix**: Enforce `_ensure_human_operator(user)` across every route in `files.py`, `work.py`, `studio.py`, and `watches.py`.

---

### NEW-04 — Plaintext Environment Secret Disclosure (`QC_SECRET_KEY`, `QC_ADMIN_PASSWORD`), Arbitrary Host Key Read, Filesystem Existence Oracle & SSRF Bypass in `POST /api/machines/probe/ssh`
- **Severity / Confidence**: **HIGH** | **Confirmed (1.00)**
- **Locations**:
  - `app/routes/machines.py:304-346` (`htmx_probe_ssh`), `256-284` (`machine_inspect_ssh`)
  - `app/services/hardware_probe.py:155-224` (`probe_remote_ssh`)
  - `app/config.py:9-15` (`load_dotenv()`)
- **Symbols / Routes**: `htmx_probe_ssh` (`POST /api/machines/probe/ssh`), `probe_remote_ssh`
- **Root Cause**:
  1. `app/config.py:9-15` loads `.env` into `os.environ` (`QC_SECRET_KEY`, `QC_ADMIN_PASSWORD`, `PAGED_KV_STORAGE_KEY`, etc.).
  2. `POST /api/machines/probe/ssh` accepts caller-supplied `ssh_key_path` and passes it to `probe_remote_ssh()`, which executes `expanded_key = Path(os.path.expandvars(os.path.expanduser(key_path.strip()))).resolve()` (`hardware_probe.py:209`).
  3. When `expanded_key` does not exist, line `211` returns `f"SSH private key file not found at path: {expanded_key}"`, and `machines.py:345-346` reflects `html.escape(str(msg))` directly in the HTTP response.
  4. When `expanded_key` exists, Paramiko reads that arbitrary host path as `key_filename` and connects to `ip_address:ssh_port` **without calling `validate_probe_target(host, port)`** (unlike `test_tcp_reachability` at `hardware_probe.py:15`), bypassing SSRF target validation (`127.0.0.1`, link-local metadata `169.254.169.254`, arbitrary ports).
- **Concrete Exploit Scenario**: Any authenticated session (or attacker chaining XSS) submitting `ssh_key_path=%QC_SECRET_KEY%/%QC_ADMIN_PASSWORD%/missing` (or `$QC_SECRET_KEY/...`) receives the expanded `QC_SECRET_KEY` and `QC_ADMIN_PASSWORD` **in plaintext** inside the `"SSH private key file not found at path: ..."` HTML response, allowing offline `itsdangerous` forgery of arbitrary session cookies (`app/auth.py:42-55`), plus arbitrary filesystem existence probing and unrestricted outbound SSH connections from the controller.
- **Suggested Fix**: Remove `os.path.expandvars()` completely, confine SSH private keys strictly to a dedicated controller-owned key directory (e.g., `~/.ssh` allowlisted filenames without path separators) rather than arbitrary user paths, never reflect resolved host filesystem paths in HTTP responses, and call `validate_probe_target(host, port)` at the top of `probe_remote_ssh()`.

---

### NEW-05 — Work Mode & Software Studio Bypass `AUD-03` Workspace Root Confinement (`QC_ALLOWED_WORKSPACE_ROOTS`, Controller Self-Targeting & Reparse-Point Checks), Enabling Controller Code Overwrite
- **Severity / Confidence**: **HIGH** | **Confirmed (1.00)**
- **Locations**:
  - `app/services/orchestration/work_mode.py:71-112` (`validate_and_resolve_workspace_root`, `resolve_scoped_file_within_lease`)
  - `app/services/orchestration/compositional_dag.py:43-55` (`_FORBIDDEN_PATH_SEGMENTS`)
  - `app/services/orchestration/software_studio.py:238, 1540, 1604` (`apply_studio_run_to_workspace`)
  - `app/routes/work.py:78-108, 249-347`, `app/routes/studio.py:62-91, 138-154, 192-236, 283-309`
  - Contrasted with canonical confinement in `app/services/orchestration/tool_catalogue.py:593-670` (`validate_and_confine_workspace_path(..., enforce_allowed_roots=True)` used by `app/routes/chat.py:555`)
- **Root Cause**: While `POST /api/v1/chat/deliberate` confines workspace paths via `tool_catalogue.validate_and_confine_workspace_path(..., enforce_allowed_roots=True)` (enforcing `settings.workspaces_dir` / `QC_ALLOWED_WORKSPACE_ROOTS`, blocking the live Qwen Collective controller repository itself, and rejecting Windows junctions/reparse points), Work Mode and Software Studio implemented a separate `wm_work.validate_and_resolve_workspace_root()` that checks only a 6-word segment denylist (`windows`, `system32`, `.ssh`, `etc`, `proc`, `sys`).
- **Concrete Exploit Scenario**: An authenticated operator/non-admin user (or prompt-injected Studio/Work workflow where the user clicks Apply) can create a Work Mode lease or Studio run pointing `workspace_root` directly at the live Qwen Collective repository (`c:\...\qwen-collective`), `./data`, or the user's Windows Startup directory, read arbitrary controller source/DB files via `POST /api/v1/work/sessions/{id}/workspace/read`, and overwrite `app/main.py` or `app/routes/*.py` via `POST /api/v1/work/sessions/{id}/workspace/write` or `POST /api/v1/studio/runs/{id}/apply` for persistent controller RCE.
- **Suggested Fix**: Delegate `work_mode.validate_and_resolve_workspace_root()` and `resolve_scoped_file_within_lease()` to `tool_catalogue.validate_and_confine_workspace_path(..., enforce_allowed_roots=True)` and enforce `protected_repo_verifier.is_reparse_or_symlink()` across every ancestor/target segment before reading or writing.

---

### NEW-06 — Stored XSS (and Apostrophe JS `SyntaxError` Breakage) via Inline `onclick` Handlers and Unvalidated `original_url` Scheme in `app/templates/research/index.html`
- **Severity / Confidence**: **HIGH** | **Confirmed (1.00)** (`AUD-0038` sibling in untouched template)
- **Locations**:
  - `app/templates/research/index.html:103, 143, 156`
  - `app/services/research/sources.py:52-96` (`add_source`, `record_source`)
  - `app/services/research/cache.py:24-62` (`normalize_canonical_url`)
- **Root Cause**:
  1. Lines `103` and `156` interpolate untrusted external web-scraped titles and LLM-extracted claim strings inside single-quoted JS string literals inside HTML `onclick` attributes using only HTML escaping (`|escape`):
     - Line `103`: `onclick="viewClaimDetails('{{ c.claim_id }}', '{{ c.claim_text|escape }}')"`
     - Line `156`: `onclick="viewSourceContent('{{ s.source_id }}', '{{ s.title|escape }}')"`
     Because browsers HTML-decode `&#39;` back into `'` when parsing the `onclick` attribute **before** passing the string to the JavaScript engine, `|escape` provides zero protection against single-quote breakout (`'`), backslashes (`\`), or raw newlines!
  2. Line `143` renders `<a href="{{ s.original_url }}" target="_blank" rel="noopener">`, while `SourceLibrary.record_source()` (`sources.py:78-96`) stores `original_url` verbatim without enforcing `^https?://` (unlike `knowledge_meta._validate_url` at `knowledge_meta.py:56-61`).
- **Concrete Exploit / Failure Scenario**:
  - **Stored XSS**: Any researched web page whose `<title>` or extracted claim text contains a single-quote breakout payload executes arbitrary JavaScript in the authenticated operator's browser when **Inspect Evidence** or **View Extracted** is clicked (and `javascript:...` in `original_url` executes when the source link is clicked).
  - **Routine Functional Breakage**: Even completely benign titles/claims containing an apostrophe (e.g., `Sonoma's 2027 Grant` or multi-line claim text) throw `Uncaught SyntaxError` on click, breaking both evidence inspection modals.
- **Suggested Fix**: Replace inline `onclick="...('{{ ... }}')"` strings with `data-claim-id` / `data-claim-text` / `data-source-id` / `data-source-title` HTML attributes read via `addEventListener('click', ...)` (`dataset.*`), and validate `s.original_url` to start with `https://` or `http://` both in `SourceLibrary.record_source()` and before rendering `href`.

---

### NEW-07 — Unlimited Unthrottled Brute-Force & Non-Constant-Time Comparison of `settings.admin_password` via Bearer Auth Across 6 API Routers
- **Severity / Confidence**: **MEDIUM** | **Confirmed (1.00)**
- **Locations**:
  - `app/routes/orchestration.py:41`
  - `app/routes/deliverables.py:43`
  - `app/routes/chat.py:504`
  - `app/routes/knowledge.py:236`
  - `app/routes/observatory.py:38`
  - `app/routes/inference.py:220`
- **Root Cause**: While `POST /auth/login` (`app/routes/auth.py:73-102`) enforces `check_login_rate_limit(client_ip)` (5 failed attempts / 300s lockout) and PBKDF2-SHA256 verification, 6 API auth helpers accept `Authorization: Bearer <token>` and evaluate `if settings.admin_password and raw_token == settings.admin_password: return "admin"` using Python's non-constant-time `==` operator with **zero** rate-limiting, lockout, or failed-attempt logging.
- **Concrete Exploit Scenario**: A network-reachable attacker can test thousands of candidate admin passwords per second against `/api/v1/observatory/overview` or `/api/v1/orchestration/*` via `Authorization: Bearer <guess>`, completely bypassing `/auth/login`'s 5-attempt rate limiter and exploiting timing side-channels on `==`.
- **Suggested Fix**: Remove raw `admin_password` acceptance as a Bearer token (require randomly generated high-entropy API tokens or session cookies), or at minimum enforce `check_login_rate_limit(client_ip)` / `record_failed_login(client_ip)` and `hmac.compare_digest(raw_token.encode(), settings.admin_password.encode())`.

---

### NEW-08 — Missing Source-Artifact & Target-Project Ownership Checks (Plus Unencoded Redirect Query Injection) on Web Form POST Routes in `deliverables.py`
- **Severity / Confidence**: **MEDIUM** | **Confirmed (1.00)**
- **Locations**: `app/routes/deliverables.py:318-417`
- **Symbols / Routes**:
  - `deliverable_reuse_form` (`POST /deliverables/{artifact_id}/reuse`, `318-350`)
  - `deliverable_create_project_form` (`POST /deliverables/{artifact_id}/create-project`, `353-385`)
  - `deliverable_extract_knowledge_form` (`POST /deliverables/{artifact_id}/knowledge`, `388-417`)
- **Root Cause**: Unlike `GET /deliverables/{artifact_id}` (`260`) and `POST /api/v1/artifacts/{artifact_id}/reuse` (`587-592`), none of the 3 HTML form POST handlers call `_verify_artifact_access_or_raise(user, artifact_id)` or `_user_can_access_project(user, target_project_id)`. Furthermore, exception handlers at lines `349`, `384`, and `414` interpolate raw `str(ex)` into `RedirectResponse(f"/deliverables/{artifact_id}?error={str(ex)}", status_code=303)` without `urllib.parse.quote_plus`.
- **Concrete Exploit Scenario**: In multi-user deployments, an authenticated non-owner user can reuse/copy private artifacts belonging to another user's project into their own project, spawn a new project seeded with another user's private artifact, or extract knowledge records from private artifacts via the HTML form endpoints.
- **Suggested Fix**: Call `_verify_artifact_access_or_raise(user, artifact_id)` in all 3 handlers, verify `_user_can_access_project(user, target_project_id)` in `deliverable_reuse_form`, and URL-encode `error` query parameters with `urllib.parse.quote_plus(str(ex))`.

---

### NEW-09 — Broken Observatory Alert Acknowledge (`HTTP 403`), Broken Topbar Logout on `/observatory`, Unescaped `active_tab` JS Interpolation & Broken Deep-Link Tab Loading
- **Severity / Confidence**: **MEDIUM** | **Confirmed (1.00)**
- **Locations**:
  - `app/routes/observatory.py:75-90` (`observatory_page`), `202-216` (`api_acknowledge_alert`)
  - `app/templates/observatory.html:629, 1029-1038, 1068-1074`
  - `app/templates/base.html:103-109`
- **Root Cause**:
  1. `observatory_page` (`observatory.py:81-90`) omits `"csrf_token": get_csrf_token(request)` from its template context. As a result:
     - `base.html:106` renders `<input type="hidden" name="csrf_token" value="">` on `/observatory`, so clicking **Sign Out** fails `verify_csrf_token` in `POST /auth/logout` (`auth.py:165`) and redirects to `/` **without logging out**.
     - `acknowledgeAlert(alertId)` (`observatory.html:1031`) calls `fetch('/api/v1/observatory/alerts/${alertId}/acknowledge', { method: 'POST' })` with **no `X-CSRF-Token` header**, while `api_acknowledge_alert` (`observatory.py:209`) enforces `_require_observatory_auth(request, mutating=True)` — **100% of browser alert acknowledgements fail with HTTP 403 Forbidden** (silently swallowed because `acknowledgeAlert` does not check `res.ok`).
  2. `observatory.py:76` accepts arbitrary `?tab=...` without allowlist validation and `observatory.html:629` injects `let currentTab = '{{ active_tab }}';` inside `<script>` without `|tojson` (`?tab=\` causes a JS `SyntaxError` breaking the entire Observatory UI).
  3. `DOMContentLoaded` (`observatory.html:1068-1074`) calls `loadOverview(); if (currentTab === 'machines') loadMachines();` without loading `models`, `tasks`, `alerts`, or `history` when deep-linking to `/observatory?tab=alerts` (leaving the tab permanently stuck on `"Loading..."`), and `observatory_page` (`78`) returns raw JSON `401` instead of redirecting unauthenticated browsers to `/auth/login`.
- **Suggested Fix**: Pass `"csrf_token": get_csrf_token(request)` in `observatory_page` (and redirect unauthenticated HTML requests to `/auth/login`), allowlist `active_tab` to `{"machines", "models", "tasks", "alerts", "history"}` and serialize via `{{ active_tab | tojson }}`, pass `'X-CSRF-Token': CSRF_TOKEN` in `acknowledgeAlert()` while checking `res.ok`, and trigger `switchTab(currentTab)` on `DOMContentLoaded`.

---

### NEW-10 — Broken Form Action `POST /knowledge/promote/{{ k.id }}` (`HTTP 404`) in Project Detail Structured Knowledge Table
- **Severity / Confidence**: **MEDIUM** | **Confirmed (1.00)**
- **Locations**: `app/templates/projects/detail.html:1011-1015` (corroborated by CIS `ui_interactions.jsonl` entry `#102`, `resolved_route_id: null`)
- **Root Cause**: The Structured Knowledge table (`knowledge_records`) renders `<form action="/knowledge/promote/{{ k.id }}" method="post">`, **which does not match any route in any router**. (`app/routes/projects.py:541` only defines `POST /projects/{project_id}/knowledge/{kn_id}/promote` for legacy `knowledge_metadata` rows, and `app/routes/knowledge.py:167-218` only handles `/knowledge/promotions/{proposal_id}/approve|reject`, with no proposal-submission route at `/knowledge/promote/{record_id}`.)
- **Failure Scenario**: Clicking **Promote** on any verified/corroborated/supported structured project knowledge record always fails with **HTTP 404 Not Found**.
- **Suggested Fix**: Add `POST /knowledge/promote/{record_id}` in `app/routes/knowledge.py` (verifying session auth, CSRF, project access, and calling `knowledge_store.propose_collective_promotion(...)`, then redirecting back to `/projects/{project_id}` or `/knowledge?view=promotions`).

---

### NEW-11 — "+ Add Knowledge Record" Modal on `/knowledge` Is a 100% Silent No-Op Due to Missing `project_id` Input & Swallowed Exceptions
- **Severity / Confidence**: **MEDIUM** | **Confirmed (1.00)**
- **Locations**: `app/templates/knowledge/index.html:440-489` and `app/routes/knowledge.py:127-164` (`create_record_submit`)
- **Root Cause**: `create_record_submit` (`POST /knowledge/records/create`, `knowledge.py:149-163`) wraps `knowledge_store.create_knowledge_record(...)` inside `if project_id:` and swallows all errors with `except Exception: pass`. However, the "+ Add Knowledge Record" modal form in `knowledge/index.html:440-489` contains **no `project_id` input/select at all** (and even offers `<option value="collective">Collective (Global)</option>` alongside `<option value="project">Project-Specific</option>`).
- **Failure Scenario**: Every submission from the `/knowledge` "+ Add Knowledge Record" modal arrives with `project_id=None`, skips `if project_id:`, writes nothing to SQLite, and redirects `303` to `/knowledge?view=records` as if creation succeeded.
- **Suggested Fix**: Pass `projects` into `knowledge/index.html` and add a `project_id` selector for `scope="project"`, allow `scope="collective"` creation in `create_record_submit` when `project_id` is empty (subject to operator authority), and surface validation errors instead of `except Exception: pass`.

---

### NEW-12 — Broken Task Status Filter Tabs on `/tasks` (`?status=...` Ignored by Backend `status_filter`)
- **Severity / Confidence**: **MEDIUM** | **Confirmed (1.00)**
- **Locations**: `app/templates/tasks/index.html:25-39` and `app/routes/tasks.py:21-37` (`tasks_index`)
- **Root Cause**: `tasks/index.html:25-39` links all 5 filter tabs to `/tasks?status=awaiting_approval`, `/tasks?status=queued`, `/tasks?status=running`, `/tasks?status=completed`, and `/tasks?status=failed`, whereas `tasks_index` (`tasks.py:22`) declares `status_filter: Optional[str] = None` without `Query(None, alias="status")`.
- **Failure Scenario**: Clicking any status filter tab on `/tasks` leaves `status_filter=None`, always returning the unfiltered task list and keeping the `"All"` tab highlighted.
- **Suggested Fix**: Declare `status_filter: Optional[str] = Query(None, alias="status")` in `app/routes/tasks.py:22` (or accept both `status` and `status_filter`).

---

### NEW-13 — State-Mutating / Outbound-Network `GET` Routes & Unhandled `NotFound` HTTP 500 Crash on `GET /projects/{project_id}/research`
- **Severity / Confidence**: **LOW–MEDIUM** | **Confirmed (1.00)**
- **Locations**:
  - `app/routes/infrastructure.py:53-70` (`GET /infrastructure`)
  - `app/routes/chat.py:235-243` (`GET /chat`), `328-346` (`GET /chat/context-preview`)
  - `app/routes/studio.py:44-49` (`GET /api/v1/studio/sandbox`), `168-189` (`GET /studio`), `239-260` (`GET /studio/{run_id}`)
  - `app/routes/research.py:57-64` (`GET /projects/{project_id}/research`)
- **Root Cause & Impact**:
  1. `GET /infrastructure` executes `infra_svc.ensure_controller_node()` and `infra_svc.sync_from_existing_machines_and_vps()` — mutating/upserting SQLite `infrastructure_nodes` rows on an idempotent HTTP `GET`.
  2. `GET /chat` and `GET /chat/context-preview` call `get_or_create_conversation(username, session_id)` (`chat.py:67-86`), executing `INSERT INTO chat_conversations` + `conn.commit()` on `GET` (arbitrary `?session_id=...` values create persistent empty conversation rows).
  3. `GET /studio`, `GET /studio/{run_id}`, and `GET /api/v1/studio/sandbox` invoke `probe_qwen_laptop_sandbox_ready()`, opening live outbound SSH connections on every page load.
  4. `GET /projects/{project_id}/research` (`research.py:61-63`) raises `app.services.orchestration.common.NotFound("Project not found.")` directly in a route that is not wrapped by `orchestration._do()`. Because `app/main.py` registers no global exception handler for `common.NotFound`, invalid project IDs crash with **HTTP 500 Internal Server Error** instead of `404` (and line `60` returns raw JSON `401` instead of redirecting unauthenticated browsers to `/auth/login`).
- **Suggested Fix**: Keep `GET` handlers side-effect-free (create `chat_conversations` lazily on first `POST /chat/send`, cache laptop sandbox status instead of opening SSH sockets on `GET`, and run initial node sync at startup or `POST /infrastructure/sync`), redirect unauthenticated HTML `GET /projects/{project_id}/research` requests to `/auth/login`, and return `HTTPException(status_code=404)` (or register a FastAPI handler for `common.NotFound`) when the project is missing.

---

### NEW-14 — Missing `current_user` Template Context Hides Topbar User Badge & Logout Form on `/deliverables*` and `/projects/{id}/research`, Plus Swallowed Redirect Alerts on `/deliverables/{id}`
- **Severity / Confidence**: **LOW** | **Confirmed (1.00)**
- **Locations**:
  - `app/routes/deliverables.py:230, 249-311, 349, 384, 408, 414`
  - `app/routes/research.py:75`
  - `app/templates/base.html:103-109`, `app/templates/deliverables/detail.html`
- **Root Cause**: `base.html:103` gates the topbar username tag and Sign Out form on `{% if current_user %}`, but `deliverables_hub` (`deliverables.py:230`), `deliverable_detail` (`302`), and `project_research_hub` (`research.py:75`) pass `"user": user` without `"current_user": user`. Additionally, `POST /deliverables/{id}/{reuse,create-project,knowledge}` redirect to `/deliverables/{id}?msg=...` or `?error=...`, which `deliverable_detail` (`249-311`) never reads into `alert`, silently discarding all form success/failure feedback.
- **Suggested Fix**: Include `"current_user": user` in all 3 template contexts, and read `msg` / `error` query params in `deliverable_detail` to populate `alert` (rendered in `deliverables/detail.html`).

---

### NEW-15 — Hardcoded Default HMAC Secret (`b"qc_wireguard_pipeline_secret_key_32b!"`) & `0.0.0.0:8990` Default Bind in Unwired Pipeline-Parallel Stage-1 Server & Split Engine
- **Severity / Confidence**: **LOW** (currently `test_only` / unwired in production) | **Confirmed (1.00)**
- **Locations**:
  - `app/services/pipeline_parallel/stage1_server.py:25-27` (`Stage1SocketServer.__init__`)
  - `app/services/pipeline_parallel/pytorch_split_engine.py:139` (`LocalSplitPipelineEngine.__init__`)
- **Root Cause**: Both classes default `secret_key` to the hardcoded literal `b"qc_wireguard_pipeline_secret_key_32b!"`, and `Stage1SocketServer` defaults `host="0.0.0.0", port=8990`. While CIS reachability verification confirms neither class is currently instantiated by controller startup or any route, wiring `Stage1SocketServer` with defaults would expose a LAN/WAN-reachable TCP service authenticated with a public static HMAC key.
- **Suggested Fix**: Remove the hardcoded default `secret_key` (require an explicit non-empty secret from environment/config) and default `host` to `"127.0.0.1"`.

---

## 2. Complete 285-Route Authorization Summary (IQ-01)

All **285** routes indexed in CIS (`docs/codebase-intelligence/data/routes.jsonl`) across `app/main.py`, all 19 `app/routes/*.py` routers, `qc_gpu_worker/daemon.py`, and `worker/vps_worker.py` were audited line-by-line:

| Router / App File | Routes | Methods | Auth & CSRF Mechanism | Principal Scope & Security Audit Verdict |
|---|---:|---|---|---|
| `app/main.py` | 2 | `2 GET` | `GET /health`: public (`{"status":"ok","app":...}` only); `GET /static/vendor/{filename}`: public static vendor JS (`htmx.min.js`) with strict `_ALLOWED_VENDOR_ASSETS` allowlist + `.resolve().is_relative_to(...)`. | **Clean** (no secret leak, no path traversal). |
| `app/routes/auth.py` | 3 | `1 GET, 2 POST` | `GET /auth/login`, `POST /auth/login` (5-attempt/300s IP rate limit, PBKDF2-SHA256, `HttpOnly`+`SameSite=Lax` cookie), `POST /auth/logout` (`verify_csrf_token`). | Known baseline `AUD-0006` (stateless logout) & `AUD-0007` (login CSRF); no plaintext secrets exposed. |
| `app/routes/dashboard.py` | 1 | `1 GET` | `GET /`: `get_current_user` -> redirects to `/auth/login` if unauthenticated. (`dashboard.html` renders only `vps_node.name`/`status`, not `auth_token`.) | **Clean**. |
| `app/routes/settings.py` | 4 | `1 GET, 3 POST` | `get_current_user` + `verify_csrf_token` on all 3 POSTs (`/settings/vps/save`, `/settings/vps/test`, `/settings/password`). `settings.html` leaves `auth_token` `<input>` value empty (masked placeholder). | **Clean** (note: any authenticated user in single-operator model can update VPS config; `change_password` updates `current_user`'s own DB hash). |
| `app/routes/tasks.py` | 5 | `2 GET, 3 POST` | `get_current_user` + `verify_csrf_token` on all 3 POSTs (`/tasks/create`, `/tasks/{id}/approve`, `/tasks/{id}/cancel`). | Auth/CSRF intact; UI query param bug **NEW-12** (`?status=` vs `status_filter`). |
| `app/routes/infrastructure.py` | 5 | `1 GET, 4 POST` | `get_current_user` + `verify_csrf_token` on all 4 POSTs (`/infrastructure/sync`, `/probe-all`, `/nodes/{id}/probe`, `/nodes/{id}/toggle`). | Auth/CSRF intact; `GET /infrastructure` mutates/syncs DB rows on GET (**NEW-13**). |
| `app/routes/machines.py` | 10 | `3 GET, 7 POST` | `get_current_user` + `verify_csrf_token` on all 7 POSTs (including HTMX `X-CSRF-Token` fallback on `/api/machines/probe/{tcp,ollama,ssh}`). | **NEW-04 (HIGH)**: `POST /api/machines/probe/ssh` leaks `os.environ` secrets (`QC_SECRET_KEY`, `QC_ADMIN_PASSWORD`) via `os.path.expandvars`, probes arbitrary host key paths, and skips `validate_probe_target` SSRF checks. |
| `app/routes/projects.py` | 46 | `4 GET, 42 POST` | `_require_user` (`get_current_user`) + `_require_csrf` (`verify_csrf_token`) on **all 42 POSTs**; file uploads confined via `artifact_service` & `upload_security.py`; knowledge note paths confined via `knowledge_meta._safe_note_path()`. | **Clean on backend auth/CSRF/path confinement**; template `projects/detail.html:1011` posts to non-existent `/knowledge/promote/{id}` (**NEW-10**). |
| `app/routes/orchestration.py` | 38 | `13 GET, 24 POST, 1 PUT` | `_auth(request, mutating)` (session cookie + CSRF on mutating, OR raw `admin_password` Bearer, OR `worker_auth_tokens` Bearer `node:<id>`). Only 4 canonical `/api/v1/orchestrator/*` routes (`109-263`) block `node:*` (`/tick` requires `admin`), and 2 HTML GET views (`488-511`) use `get_current_user`. | **NEW-01 (CRITICAL)**: **32** `/api/v1/projects/{project_id}/orchestration/*` & `/api/v1/orchestration/projects` routes allow `node:<id>` worker tokens to self-approve plans/gates, escalate autonomy, edit plans, trigger execution, and download any artifact. Also **NEW-07 (MEDIUM)** unthrottled Bearer `admin_password`. |
| `app/routes/deliverables.py` | 19 | `9 GET, 10 POST` | Web views (`2 GET, 3 POST`) use `get_current_user` + `verify_csrf_token`; REST API (`7 GET, 7 POST`) uses `_require_auth(request, mutating)` (cookie+CSRF, raw `admin_password`, or `node:<id>`). | **NEW-02 (HIGH)**: `_user_can_access_project`/`artifact` elevate `node:*` to global admin across 12 REST routes (`/reuse` & `/knowledge` bypass `/transfer` & `/promote` worker bans; `/revise`, `/revoke`, `/download` exposed to all workers). **NEW-08 (MEDIUM)**: 3 web POST routes (`318-417`) skip artifact/project ownership checks. Also **NEW-07** & **NEW-14**. |
| `app/routes/files.py` | 11 | `4 GET, 6 POST, 1 DELETE` | Web routes (`2 GET, 3 POST`) use `_require_web_user` + `_verify_web_csrf`; API routes (`2 GET, 3 POST, 1 DELETE`) use `orchestration._auth`. Upload/delete/attach call `_ensure_human_operator(user)`. | **NEW-03 (HIGH)**: `GET /api/v1/files`, `GET /api/v1/files/{id}`, `POST /api/v1/files/compare`, and `POST /api/v1/files/ask` omit `_ensure_human_operator`, exposing all operator files and controller Qwen inference to `node:*` worker tokens. |
| `app/routes/work.py` | 21 | `5 GET, 16 POST` | Web routes (`2 GET, 7 POST`) use `_web_user` + `_web_csrf` (`AUD-0019/0020` `/work/create` fix verified intact); API routes (`3 GET, 9 POST`) use `orchestration._auth`. | **NEW-03 (HIGH)**: `GET /api/v1/work/blocks`, `POST /api/v1/work/dag/compile`, `GET /api/v1/work/sessions`, `GET /api/v1/work/sessions/{id}` omit `_ensure_human_operator`. **NEW-05 (HIGH)**: `work_mode.validate_and_resolve_workspace_root` bypasses `QC_ALLOWED_WORKSPACE_ROOTS` and controller-repo confinement. |
| `app/routes/studio.py` | 14 | `5 GET, 9 POST` | Web routes (`2 GET, 4 POST`) use `_web_user` + `_web_csrf`; API routes (`3 GET, 5 POST`) use `orchestration._auth` (`POST` API routes check `_ensure_human_operator`). | **NEW-03 (HIGH)**: `GET /api/v1/studio/sandbox`, `/runs`, `/runs/{id}` omit `_ensure_human_operator` (allowing `node:*` to read Studio diffs and trigger controller SSH probes). **NEW-05 (HIGH)**: `apply_studio_run_to_workspace` bypasses `QC_ALLOWED_WORKSPACE_ROOTS` / controller self-target confinement. Also **NEW-13** (SSH on GET). |
| `app/routes/watches.py` | 19 | `8 GET, 9 POST, 1 PATCH, 1 DELETE` | Web routes (`2 GET, 5 POST`) use `_web_user` + `_web_csrf`; API routes (`6 GET, 4 POST, 1 PATCH, 1 DELETE`) use `orchestration._auth` (mutating API routes check `_ensure_human`). | **NEW-03 (HIGH)**: All 6 `GET /api/v1/watches*` routes omit `_ensure_human`, exposing standing watches, sentinels, and alerts to `node:*`. |
| `app/routes/chat.py` | 7 | `2 GET, 5 POST` | Web routes (`2 GET, 3 POST`) use `get_current_user` + `verify_csrf_token` (or `X-CSRF-Token`); API routes (`2 POST`: `/api/v1/chat/deliberate`, `/deliberate/reset`) use `_require_deliberate_auth` (session cookie+CSRF or raw `admin_password`, **does not accept worker tokens**) + `tool_catalogue.validate_and_confine_workspace_path(..., enforce_allowed_roots=True)`. | Workspace confinement & human-only auth intact; **NEW-07** (unthrottled Bearer `admin_password`) & **NEW-13** (`GET /chat` and `GET /chat/context-preview` insert DB rows on GET). |
| `app/routes/knowledge.py` | 13 | `6 GET, 7 POST` | Web routes (`3 GET, 4 POST`) use `get_current_user` + `verify_csrf_token`; API routes (`3 GET, 3 POST`) use `_require_api_auth` (cookie+CSRF or raw `admin_password`; worker tokens rejected) + signed `OperatorAuthority` on review/promotion; vault note paths confined via `.resolve().is_relative_to(base_dir)` in `app/services/knowledge.py:139-147, 179-187`. | Vault path confinement & human-only auth intact; **NEW-07** (Bearer `admin_password`) & **NEW-11** (`POST /knowledge/records/create` modal silent no-op). |
| `app/routes/research.py` | 10 | `7 GET, 3 POST` | `_require_auth` (`get_current_user` session cookie only) + `_require_csrf` (`verify_csrf_token`) on all 3 POSTs (`/api/v1/projects/{id}/research/execute`, `/claims/extract`, `/synthesize`). | Worker tokens rejected; **NEW-06 (HIGH)** stored XSS in `research/index.html`, **NEW-13** (`common.NotFound` 500 crash & JSON 401 on HTML GET), **NEW-14** (missing `current_user` context). |
| `app/routes/observatory.py` | 16 | `15 GET, 1 POST` | `_require_observatory_auth(request, mutating)` (session cookie + `X-CSRF-Token` on mutating, OR raw `admin_password` Bearer; worker tokens rejected). | **NEW-09 (MEDIUM)**: `observatory_page` omits `csrf_token`, breaking `POST /api/v1/observatory/alerts/{id}/acknowledge` (always 403) and topbar logout; raw `active_tab` JS interpolation; **NEW-07** Bearer `admin_password`. |
| `app/routes/inference.py` | 13 | `7 GET, 6 POST` | Web/HTMX routes (`3 GET, 5 POST`) use `get_current_user` + `verify_csrf_token`; JSON diagnostics (`4 GET, 1 POST`) use `_require_api_user` (cookie + CSRF on mutating, OR raw `admin_password` Bearer; worker tokens rejected). `inference/index.html` masks `api_key` (never rendered in HTML/JSON). | Secrets masked & worker tokens rejected; **NEW-07** Bearer `admin_password`. |
| `app/routes/worker.py` | 16 | `3 GET, 11 POST, 2 DELETE` | Enrollment (`POST /api/v1/worker/enroll`): one-time SHA-256 hashed enrollment token; Admin token/revocation routes (`2 GET, 2 POST, 2 DELETE` at `355-510`): `_require_admin_session` (`username == "admin"` + `verify_csrf_token`, enrollment token list masks to `token_prefix`); Worker lifecycle routes (`1 GET, 8 POST`): `_require_worker_token` (`qcw_` SHA-256 lookup + node_id match + active task-lease binding on artifact upload/download + path traversal strip `os.path.basename` + `UploadSizeLimitMiddleware`). | **Strongest router in codebase** — strict separation between admin session and lease-fenced worker tokens, masked token listings, and lease-bound artifact read/write. (Undermined externally by `orchestration.py` **NEW-01** and `deliverables.py` **NEW-02**!) |
| `qc_gpu_worker/daemon.py` | 9 | `5 GET, 4 POST` | **Zero authentication** on all 9 routes (`/health`, `/metrics`, `/api/tags`, `/api/ps`, `/v1/models`, `POST /api/chat`, `POST /v1/chat/completions`, `POST /v1/slots/evict`, `POST /v1/slots/clear`). | Already tracked in baseline **`AUD-0008`** (no new separate issue reported per instructions). |
| `worker/vps_worker.py` | 3 | `2 GET, 1 POST` | `GET /health`: public (`{"status":"online","service":...}`); `GET /status` & `POST /tasks/execute`: `verify_token` Bearer check against `VPS_WORKER_TOKEN` (fails closed with HTTP 500 if unset). (Minor note: `authorization != f"Bearer {WORKER_AUTH_TOKEN}"` at line `58` uses `!=` rather than `hmac.compare_digest`.) | Authenticated; fail-closed when `VPS_WORKER_TOKEN` unset. |
| **TOTAL** | **285** | | | |

---

## 3. UI-to-Backend Contract Mismatches & XSS Audit Summary (IQ-10)

All **36** HTML templates in `app/templates/**/*.html` and both JS modules (`app/static/js/orchestrator.js`, `app/static/js/orchestrator_new.js`) were inspected for DOM/template XSS sinks and route/method/CSRF/payload mismatches:

### A. XSS & Client-Side Injection Audit
1. **Batch-1 `AUD-0038` Verification (`app/templates/chat.html` & `app/templates/observatory.html`)**:
   - Verified `chat.html` uses `textContent` / safe DOM construction for user/assistant message bubbles, and `observatory.html` defines and applies `escHtml()` across dynamic `innerHTML` tables.
   - **NEW Defect in `observatory.html:629` (`NEW-09`)**: `let currentTab = '{{ active_tab }}';` interpolates an unvalidated query parameter into a `<script>` single-quoted literal without `|tojson`.
2. **NEW Stored XSS in `app/templates/research/index.html:103, 143, 156` (`NEW-06` — HIGH)**:
   - Unescaped JS string-literal breakout inside HTML `onclick="viewClaimDetails('{{ c.claim_id }}', '{{ c.claim_text|escape }}')"` (`103`) and `onclick="viewSourceContent('{{ s.source_id }}', '{{ s.title|escape }}')"` (`156`), plus unvalidated URL scheme in `<a href="{{ s.original_url }}">` (`143`).
3. **Jinja `| safe` Audit Across All 36 Templates**:
   - Only **2** `| safe` usages exist across all 36 templates:
     - `app/templates/knowledge/note.html:69` (`{{ html_content | safe }}`)
     - `app/templates/deliverables/detail.html:171` (`{{ preview.rendered_html | safe }}`)
   - Both pass through `render_safe_markdown()` (`app/services/knowledge.py:42-65` / `artifact_service`), which uses `bleach.clean(..., strip=True)` with a strict HTML tag/attribute allowlist and `protocols=["http", "https", "mailto"]` + `bleach.linkify()`. **Verified safe.**
4. **`app/static/js/orchestrator.js` (1-434) & `app/static/js/orchestrator_new.js` (1-35)**:
   - Zero `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `eval`, or `document.write` sinks. `el()` (`orchestrator.js:10-20`) builds DOM nodes via `document.createElement` and `document.createTextNode`, and `clear()` uses `replaceChildren()`. Both scripts attach `'X-CSRF-Token': root.dataset.csrf` on mutating `fetch()` calls, and every `/api/v1/projects/${pid}/orchestration/*` and `/api/v1/orchestration/projects` endpoint they call matches `app/routes/orchestration.py` method, path, and JSON response keys (`run`, `plan`, `tasks`, `approvals`, `artifacts`, `events`, `models`). **Verified clean.**
5. **Other Inline JS / `innerHTML` Templates Checked**:
   - `app/templates/files/index.html` & `files/detail.html`: uses `textContent` and `createElement` for Q&A / comparison answers (`csrfToken` sent in `X-CSRF-Token`).
   - `app/templates/work/detail.html` & `studio/detail.html`: all forms include `csrf_token` and resolve to valid `work.py` / `studio.py` POST routes.
   - `app/templates/projects/context_packet.html:156`: `navigator.clipboard.writeText(document.getElementById('prompt-text').innerText)` — verified `context_packet.py:439` returns `"rendered_prompt"` matching `{{ packet.rendered_prompt }}`.
   - `app/templates/projects/detail.html:989`: `<a href="{{ k.source_url }}">` on legacy `knowledge_metadata` — verified `knowledge_meta._validate_url()` (`56-61`) enforces `^https?://[^\s]+$`.

### B. UI-to-Backend Route, CSRF & Context Contract Mismatches
1. **`app/templates/projects/detail.html:1011-1015` (`NEW-10` — MEDIUM)**: Form posts to `POST /knowledge/promote/{{ k.id }}`, which **does not exist** (`HTTP 404`).
2. **`app/templates/observatory.html:1031` + `app/routes/observatory.py:81-90` (`NEW-09` — MEDIUM)**:
   - `acknowledgeAlert(alertId)` posts to `POST /api/v1/observatory/alerts/${alertId}/acknowledge` **without `X-CSRF-Token`**, always failing with **HTTP 403**.
   - Missing `csrf_token` in `observatory_page` context breaks `base.html:106` `POST /auth/logout` form on `/observatory`.
   - Deep-linking to `/observatory?tab=models|tasks|alerts|history` never triggers the tab's loader function on `DOMContentLoaded`.
3. **`app/templates/knowledge/index.html:440-489` + `app/routes/knowledge.py:127-164` (`NEW-11` — MEDIUM)**: "+ Add Knowledge Record" modal omits `project_id`, causing `POST /knowledge/records/create` (`if project_id:`) to execute a **100% silent no-op**.
4. **`app/templates/tasks/index.html:25-39` + `app/routes/tasks.py:21-37` (`NEW-12` — MEDIUM)**: Status filter tabs pass `?status=...` while `tasks_index` binds `status_filter: Optional[str] = None` (all 5 filter tabs non-functional).
5. **`app/routes/deliverables.py:230, 302, 249-311` + `app/routes/research.py:75` (`NEW-14` — LOW)**: Pass `"user"` instead of `"current_user"`, hiding topbar user badge & Sign Out button in `base.html:103`; `deliverable_detail` ignores `?msg=`/`?error=` redirect query params from `POST /deliverables/{id}/{reuse,create-project,knowledge}`.

---

## 4. Verified CIS Dead / Orphaned & `test_only` Code Classifications (IQ-10)

All **85** symbols with `reachability == "potentially_orphaned"` (plus the `test_only` production modules returned by `query_index unused-candidates --limit 200`) were cross-checked against actual source callers, closures/IIFEs, pytest suites, standalone audit scripts, and package structure:

### Category 1 — False Positives: Active Production Closures, JS IIFE Functions & Package Markers (42 of 85 `potentially_orphaned` symbols)
CIS static call-edge resolution does not resolve calls inside JavaScript IIFEs or Python nested `<locals>` closures / empty package `__init__.py` markers. **All 42 are actively used in production or standard Python package resolution (NOT dead code)**:
- **`app/static/js/orchestrator.js` (24 `js_function` symbols, lines `10–429`)**: `el`, `$`, `clear`, `api`, `flash`, `act`, `badge`, `ago`, `ctl`, `renderControls`, `renderOverview`, `renderDecisions`, `renderGraph`, `lv`, `renderTasks`, `renderLive`, `renderPlanDetails`, `openEditor`, `renderArtifacts`, `pollEvents`, `renderModels`, `refresh`, `showInit`, `schedule` — all invoked inside the `(function () { ... })()` IIFE loaded by `app/templates/projects/orchestrator.html:57`.
- **`app/static/js/orchestrator_new.js` (3 `js_function` symbols, lines `6–12`)**: `post`, `v`, `show` — all invoked inside the IIFE loaded by `app/templates/projects/orchestrator_new.html:56`.
- **Python Nested `<locals>` Closures (7 symbols)**:
  - `app/routes/orchestration.py:387-401` (`_simple.<locals>.handler.<locals>.go`) — passed immediately to `_do(request, True, go)` for `/pause`, `/resume`, `/cancel`, `/retry`.
  - `app/services/upload_security.py:230-246, 248-252` (`bounded_receive`, `tracking_send`) — passed directly to `await self.app(scope, bounded_receive, tracking_send)` on every HTTP request (`app/main.py:163`).
  - `app/services/paged_kv/hasher.py:474-489` (`PrefixRadixTree.remove_branch.<locals>._prune`) — called recursively at line `490` inside active `PrefixRadixTree.remove_branch()`.
  - `app/services/orchestration/protected_repo_verifier.py:1280-1352` (`make_local_blackbox_isolated_transport.<locals>._transport`) — returned as the callable transport object.
  - `app/services/orchestration/protected_verification.py:48-51` (`ProtectedVerification.verify.<locals>.raw`) — called at lines `54` (`raw(fresh['proposal'])`, `raw(fresh['approved_tests'])`).
  - `vps_agent/linux_sandbox.py:105-110` (`SystemdHost._test_host_authorization.<locals>.pairs`) — passed as `json.loads(..., object_pairs_hook=pairs)` at line `112`.
- **Package `__init__.py` Module Symbols (8 symbols)**: `app/routes/__init__.py`, `app/services/observatory/__init__.py`, `app/services/orchestration/__init__.py`, `app/services/research/__init__.py` (re-exports public research classes in `__all__`), `qc_gpu_worker/__init__.py`, `tools/codebase_intelligence/analyzers/__init__.py`, `tools/codebase_intelligence/extractors/__init__.py`, `vps_agent/research_runtime/__init__.py`.

### Category 2 — False Positives: Active Pytest Suite & Standalone Audit Evidence CLI Scripts (18 of 85 `potentially_orphaned` symbols)
- **`tools/codebase_intelligence/tests/test_cis_system.py` (4 symbols: module + 3 `test_cis_*` functions, lines `1–83`)**: Active pytest test functions discovered dynamically by `pytest` (`test_*` naming convention).
- **`audit_evidence/scripts/*.py` (14 symbols across 7 standalone operator CLI scripts)**: `bench_table.py`, `ctl_audit.py`, `deploy_worker.py`, `evidence.py` (+ `age`), `net_audit.py` (+ `lat`), `rsh.py`, `run_recovery_g.py` (+ `ssh`, `node`, `age`, `stamp`) — one-off historical audit/deployment evidence scripts outside `app/`.

### Category 3 — Genuinely Unwired / Test-Only Experimental Subsystems Living Inside Production `app/services/` & `vps_agent/` (25 of 85 `potentially_orphaned` symbols + CIS `test_only` classes)
These modules reside inside production packages (`app/services/*`, `vps_agent/*`) rather than `tests/`, have **zero** runtime callers from `app/main.py`, `app/routes/*`, `qc_gpu_worker/daemon.py`, or `worker/vps_worker.py`, and are exercised **exclusively by `tests/`**:
1. **Pipeline-Parallel Execution Engine (`18 potentially_orphaned` methods/closures + `test_only` classes — Unwired Increment-17 Prototype)**:
   - `app/services/pipeline_parallel/stage1_server.py:16-237` (`Stage1SocketServer` and all 6 methods `__init__`, `start`, `stop`, `_serve_loop`, `_reject_overloaded_client`, `_handle_client`) — **0 production callers** (also has hardcoded default HMAC key, **NEW-15**).
   - `app/services/pipeline_parallel/runner.py:10-206` (`PipelineStageRunner` and `__init__`, `release_session`, `reset_sessions`, `get_tracked_session_count`, `process_ingress`, `process_intermediate`, `process_egress`) — only instantiated by `Stage1SocketServer` and `tests/test_increment17_*.py`; **0 production callers** (`get_tracked_session_count` and `reset_sessions` have **0 callers even in tests** — genuinely dead helper methods).
   - `app/services/pipeline_parallel/pytorch_split_engine.py:28-284` (`TransformerStagePartition`, `_bind`, `LocalSplitPipelineEngine`) — **0 production callers** (only `tests/test_increment17_comprehensive_verification.py`).
   - `app/services/pipeline_parallel/socket_transport.py:10-58` (`send_framed_bytes`, `recv_exact`, `recv_framed_bytes`) — only called by unwired `Stage1SocketServer` and `tests/test_increment17_*`.
   - *(Note: `app/routes/inference.py` only wires `topology.py` and `activation_protocol.py` for diagnostic planning/frame verification, never `runner.py`, `stage1_server.py`, `socket_transport.py`, or `pytorch_split_engine.py`.)*
2. **PyTorch Real-Tensor Paged KV Adapter (`3 potentially_orphaned` symbols + `test_only` class — Unwired Increment-17 Prototype)**:
   - `app/services/paged_kv/pytorch_adapter.py:35-312` (`PyTorchPagedKVAdapter`, `__init__`, `_on_evict`, `release_sequence`) — **0 production callers** (`app/services/inference.py` uses `PagedKVManager` directly for Ollama prompt-prefix bookkeeping, never `PyTorchPagedKVAdapter`; `PyTorchPagedKVAdapter.release_sequence` at lines `309-312` has **0 callers in production or tests**).
3. **Synthetic Acceptance Benchmark Harness Living in `app/services/orchestration/` (`1 potentially_orphaned` closure + test-only module)**:
   - `app/services/orchestration/acceptance_harness.py:1-1636` (including `evaluate_milestone_c_scaling.<locals>._score_resp` at `1593-1600`) — 1,636-line synthetic supplier-selection benchmark & test oracle module placed under `app/services/orchestration/` instead of `tests/`, with **0 production callers**.
4. **Intentionally Held / Non-Production Sandbox Harnesses (`documented held state`, not accidental dead code)**:
   - `vps_agent/linux_sandbox.py:87-290` (`SystemdHost`) — module docstring explicitly states *"Candidate Linux cgroup service backend; NOT wired to worker dispatch"*.
   - `app/services/orchestration/protected_verification.py:15-94` (`ProtectedVerification`) — wired into `engine.py` only when an operator explicitly supplies a non-production verifier transport (`nonproduction=True`).
5. **Genuinely Unused Search Provider Module (`CIS test_only`)**:
   - `app/services/research/providers/api_provider.py:21-104` (`ApiSearchProvider`) — **never imported or registered** in `app/services/research/search.py` (which only wires `DuckDuckGoProvider` and `SearxngProvider`); exercised solely by `tests/`.

---

## 5. Exact List of Files Substantively Reviewed (`L3`/`L4`) for CIS `audit_coverage` Ledger

Total substantively reviewed repository files (`L3`/`L4` line-by-line logic, security, contract, and XSS review): **77 files**

### A. Core App, Auth, Config, Routers & Worker Daemons (24 files — 100% full-file `L4` review)
1. `app/main.py`
2. `app/auth.py`
3. `app/config.py`
4. `app/routes/auth.py`
5. `app/routes/chat.py`
6. `app/routes/dashboard.py`
7. `app/routes/deliverables.py`
8. `app/routes/files.py`
9. `app/routes/inference.py`
10. `app/routes/infrastructure.py`
11. `app/routes/knowledge.py`
12. `app/routes/machines.py`
13. `app/routes/observatory.py`
14. `app/routes/orchestration.py`
15. `app/routes/projects.py`
16. `app/routes/research.py`
17. `app/routes/settings.py`
18. `app/routes/studio.py`
19. `app/routes/tasks.py`
20. `app/routes/watches.py`
21. `app/routes/work.py`
22. `app/routes/worker.py`
23. `qc_gpu_worker/daemon.py`
24. `worker/vps_worker.py`

### B. Security, Storage, Confinement, Research & Prototype Service Modules (15 files — `L3`/`L4` review)
25. `app/services/upload_security.py` (`L4` full)
26. `app/services/orchestration/approval_manager.py` (`L4` full)
27. `app/services/orchestration/artifact_manager.py` (`L4` full)
28. `app/services/orchestration/protected_verification.py` (`L4` full)
29. `app/services/vps.py` (`L4` full)
30. `app/services/knowledge.py` (`L4` full)
31. `app/services/hardware_probe.py` (`L4` full)
32. `app/services/research/__init__.py` (`L4` full)
33. `app/services/research/cache.py` (`L4` full)
34. `app/services/research/providers/api_provider.py` (`L4` full)
35. `app/services/pipeline_parallel/stage1_server.py` (`L4` full)
36. `app/services/pipeline_parallel/runner.py` (`L4` full)
37. `app/services/pipeline_parallel/pytorch_split_engine.py` (`L4` full)
38. `app/services/pipeline_parallel/socket_transport.py` (`L4` full)
39. `vps_agent/linux_sandbox.py` (`L3` lines 1–200, sandbox policy & host preflight)
*(Additional targeted `L3` security-boundary reviews completed on `app/services/knowledge_meta.py`, `app/services/knowledge_store.py`, `app/services/context_packet.py`, `app/services/observatory/analytics.py`, `app/services/research/sources.py`, `app/services/paged_kv/pytorch_adapter.py`, `app/services/paged_kv/hasher.py`, `app/services/orchestration/work_mode.py`, `app/services/orchestration/software_studio.py`, `app/services/orchestration/compositional_dag.py`, `app/services/orchestration/tool_catalogue.py`, `app/services/orchestration/protected_repo_verifier.py`, `app/services/orchestration/acceptance_harness.py`, `app/services/artifacts/service.py`, `app/services/worker.py`, `app/services/inference.py`.)*

### C. Frontend Templates & JavaScript Modules (38 files — 100% full-file `L4` review)
40. `app/static/js/orchestrator.js`
41. `app/static/js/orchestrator_new.js`
42. `app/templates/base.html`
43. `app/templates/chat.html`
44. `app/templates/dashboard.html`
45. `app/templates/login.html`
46. `app/templates/observatory.html`
47. `app/templates/settings.html`
48. `app/templates/deliverables/detail.html`
49. `app/templates/deliverables/index.html`
50. `app/templates/files/detail.html`
51. `app/templates/files/index.html`
52. `app/templates/inference/group_detail.html`
53. `app/templates/inference/index.html`
54. `app/templates/inference/paged_kv_widget.html`
55. `app/templates/inference/pipeline_widget.html`
56. `app/templates/infrastructure/index.html`
57. `app/templates/knowledge/index.html`
58. `app/templates/knowledge/new.html`
59. `app/templates/knowledge/note.html`
60. `app/templates/machines/add_wizard.html`
61. `app/templates/machines/detail.html`
62. `app/templates/machines/list.html`
63. `app/templates/projects/_knowledge_results.html`
64. `app/templates/projects/context_packet.html`
65. `app/templates/projects/detail.html`
66. `app/templates/projects/index.html`
67. `app/templates/projects/orchestrator.html`
68. `app/templates/projects/orchestrator_new.html`
69. `app/templates/research/index.html`
70. `app/templates/studio/detail.html`
71. `app/templates/studio/index.html`
72. `app/templates/tasks/detail.html`
73. `app/templates/tasks/index.html`
74. `app/templates/watches/detail.html`
75. `app/templates/watches/index.html`
76. `app/templates/work/detail.html`
77. `app/templates/work/index.html`