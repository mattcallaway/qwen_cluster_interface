# 03 — Complete Evidence-Backed Findings (`CIS-AUD-0001 .. CIS-AUD-0040`)

All **40** findings below are newly discovered (or critical reassessments of prior findings where noted in `CIS-AUD-0040`), non-duplicative of resolved Batch-1 items, and grounded in exact `file:line` source evidence.

## Summary Index

| ID | Sev | Verification | Subsystem | Title |
|---|---|---|---|---|
| `CIS-AUD-0001` | **CRITICAL** | `L5 Verified` | `machines_infrastructure` | Plaintext Environment Secret Exfiltration (%QC_SECRET_KEY% / %QC_ADMIN_PASSWORD%), Host File Existence Oracle, and SSRF Guard Omission in SSH Hardware Probe |
| `CIS-AUD-0002` | **CRITICAL** | `L5 Verified` | `auth_security` | Worker Bearer Token (node:<id>) Privilege Escalation Across 61 Control-Plane Endpoints Enables Self-Approval of Human Gates, Plan Rewriting, Autonomy Escalation, and Global Private File/Artifact Exfiltration |
| `CIS-AUD-0003` | **CRITICAL** | `L5 Verified` | `work_mode` | Unsandboxed Controller-Host Arbitrary Code Execution at Autonomy Tier 1 via Work Mode workspace_write_file + run_bounded_command |
| `CIS-AUD-0004` | **CRITICAL** | `L4 Traced` | `artifacts_deliverables` | Cross-Tenant Private and Revoked Artifact Hijack & Foreign-Project Task Injection via Deliverables Form POST Routes |
| `CIS-AUD-0005` | **CRITICAL** | `L5 Verified` | `core_control_server` | SQLite Stale WAL Replay Corruption During restore_backup() Over Existing Data Directories |
| `CIS-AUD-0006` | **HIGH** | `L5 Verified` | `work_mode` | Workspace Root Confinement Bypass Across Work Mode, Software Studio, Standing Watch, and tool_catalogue Permits Overwriting Live Controller app/ Source Code |
| `CIS-AUD-0007` | **HIGH** | `L4 Traced` | `studio_verifier` | Caller-Controlled sandbox_host in Software Studio Enables Outbound SSH SSRF, Source & 32-Byte HMAC Receipt-Signing Key Exfiltration, and Paramiko Socket Leaks |
| `CIS-AUD-0008` | **HIGH** | `L5 Verified` | `inference_routing` | Port 8091 Self-Block in network_security.py Permanently Breaks Controller-to-qc_gpu_worker Status and <50ms Cancellation APIs |
| `CIS-AUD-0009` | **HIGH** | `L4 Traced` | `inference_routing` | SSRF Bypass in Inference Routing: Policy-Rejected Backends Are Persisted is_active=1 and Dispatched by send_chat_completion() Without URL Validation or IP Pinning |
| `CIS-AUD-0010` | **HIGH** | `L5 Verified` | `research` | execute_research_checkpoint() Passes orchestration_runs.id Into research_queries.research_run_id (REFERENCES research_runs(id)), Causing 100% Silent Foreign-Key Drops of Search Audits, Sources, and Claims |
| `CIS-AUD-0011` | **HIGH** | `L4 Traced` | `research` | Stored XSS (and Benign Apostrophe JS Crash) in research/index.html Inline Handlers + Broken list_claims Template Schema Contract |
| `CIS-AUD-0012` | **HIGH** | `L4 Traced` | `research` | Outbound Research SSRF & Credential-Leak Gaps: Playwright bypass="" Loopback Redirect Bypass, ApiSearchProvider Cross-Origin Token Leak, Unchecked Redirect Ports, and Self-Blocked SearXNGProvider |
| `CIS-AUD-0013` | **HIGH** | `L5 Verified` | `research` | Citation Verification Bypassed on Grouped [1, 2] and Repeated [N] Markers, Fabricated Modulo Citations in synthesis.py, Broken record_citations Loop, and Destructive Bibliography Overwrite in repair.py |
| `CIS-AUD-0014` | **HIGH** | `L5 Verified` | `knowledge_memory` | Knowledge Vault category=../.. Path Traversal Disclosure/DoS, Symlink FTS Indexing Escape, and Unvalidated Extension/Subdirectory Writes |
| `CIS-AUD-0015` | **HIGH** | `L4 Traced` | `auth_security` | UploadSizeLimitMiddleware Chunked-Encoding Bypass & Silent {} Fallback When Route _body() Helpers Swallow PayloadTooLargeError |
| `CIS-AUD-0016` | **HIGH** | `L5 Verified` | `knowledge_memory` | Private Project Knowledge Leak When project_id=None in list_knowledge_records / search_knowledge_records + Unscoped FTS LIMIT 100 Crowding Out Project Results |
| `CIS-AUD-0017` | **HIGH** | `L4 Traced` | `vps_agent` | VPSWorkerAgent.flush_offline_buffer() Permanent FIFO Queue Jam on HTTP 409/404 and Infinite Register/Unregister Self-Brick Livelock on Reassigned-Task HTTP 403 |
| `CIS-AUD-0018` | **HIGH** | `L4 Traced` | `worker_leases` | Worker Lease Protocol Races: Split-Transaction Double-Claim in lease_task_for_worker(), Inert attempt_count=1 F-10 Fencing, lease_id=None Artifact Ride-Along, and Expired-Lease Resurrection on Heartbeat |
| `CIS-AUD-0019` | **HIGH** | `L4 Traced` | `vps_agent` | All Class B Script Tasks Fail Closed on Linux (exit_code=126) Because bounded_process.py Hardcodes WindowsJob(), Plus Worker Credential Exposure in Windows and bwrap Sandboxes |
| `CIS-AUD-0020` | **HIGH** | `L4 Traced` | `qc_gpu_worker` | qc_gpu_worker Concurrency & Tenant-Isolation Defects: Missing Busy-Slot Reservation in RadixSlotRouter, Unsynchronized Model Switch Poisoning, /api/generate Tenant Bypass, and Spoofed 45ms Cancellation Latency |
| `CIS-AUD-0021` | **HIGH** | `L4 Traced` | `orchestration` | Concurrent Orchestrator Tick, Work-Mode Advance, and Software Studio Apply Races Corrupt Active Worker Task Attempts and Overwrite Pre-Write Rollback Snapshots |
| `CIS-AUD-0022` | **HIGH** | `L5 Verified` | `orchestration` | Deterministic Cross-Module Contract Crashes in Working Memory Truncation Guard, Protected Verifier JSON Holdout Unpack & Multi-File unittest Counting, and Work Mode Deliverable Registration |
| `CIS-AUD-0023` | **HIGH** | `L4 Traced` | `orchestration` | Orchestration Runs Permanently Stuck in Infinite 3s EVALUATING Tick Loop and Non-Atomic store_revision Supersession in edit_plan() |
| `CIS-AUD-0024` | **HIGH** | `L4 Traced` | `core_control_server` | backup.py Production Restore Accepts Non-Admin Session Tokens, CLI restore --allow-production-overwrite Is 100% Broken, and SnapshotCoordination.write_barrier Has Zero Callers |
| `CIS-AUD-0025` | **HIGH** | `L5 Verified` | `paged_kv` | PagedKVStore Disk-Quota Eviction Crashes Prefix Matches With ValueError, remove_branch Deletes Shared Ancestors, and PyTorchPagedKVAdapter Writes Fake ASCII Placeholders Bypassing RAM Quotas |
| `CIS-AUD-0026` | **HIGH** | `L5 Verified` | `pipeline_parallel` | pipeline_parallel SQL Schema Crash ('no such column: id' Silently Swallowed), Non-Existent stage1_worker.py CLI Instructions, Hardcoded Default HMAC Key, Unsigned Egress, and Accept-Loop Slowloris DoS |
| `CIS-AUD-0027` | **MEDIUM** | `L4 Traced` | `core_control_server` | Widespread SQLite Connection & Windows WAL Lock Leaks (31 'with get_db_connection() as conn:' Sites + 50+ Bare Sites Without try/finally) and Synchronous Blocking I/O in async def Handlers |
| `CIS-AUD-0028` | **MEDIUM** | `L5 Verified` | `artifacts_deliverables` | Unhandled sqlite3.OperationalError (HTTP 500) on artifacts_fts MATCH ? When Searching Filenames With Dots, Hyphens, Quotes, or FTS Operators |
| `CIS-AUD-0029` | **MEDIUM** | `L4 Traced` | `auth_security` | Unthrottled Brute-Force and Non-Constant-Time '==' Comparison of Plaintext settings.admin_password as Bearer Token Across 6 Routers |
| `CIS-AUD-0030` | **MEDIUM** | `L4 Traced` | `web_ui` | Broken UI-to-Backend Contracts Across /observatory (100% HTTP 403 Alert Ack & Broken Sign Out), /projects/{id} (404 Promote Form), /knowledge (Silent No-Op Modal), /tasks (?status Ignored), and /deliverables |
| `CIS-AUD-0031` | **MEDIUM** | `L4 Traced` | `inference_routing` | Cross-Project Context Injection in Standalone Chat Sessions (project_id=None), default-session Collision, Silent Prompt Drop Lockout on Backend Error, and Unbounded Deliberate API Inputs |
| `CIS-AUD-0032` | **MEDIUM** | `L4 Traced` | `knowledge_memory` | build_project_context_packet() Reads Unconfined/Quarantined Legacy artifact_metadata Paths, Ignores Canonical M13 artifacts, Drops Matched Artifacts When Decisions Are Empty, and Overflows Token Budget |
| `CIS-AUD-0033` | **MEDIUM** | `L4 Traced` | `inference_routing` | OpenAI /v1/chat/completions Payload Incompatibility (Missing 'model' & Non-Standard Keys), Orphaned Sync Timeout Threads, Model-Blind Node Capability Verification (F-18 Gap), and Timeout->Cancelled Overwrite in WorkerOllamaProvider |
| `CIS-AUD-0034` | **MEDIUM** | `L4 Traced` | `research` | Research Coverage, Gap-Planner & Entailment Mismatches (quality_score vs reliability_score, Excluded 'corroborated' Status, Broken '\b$' Currency Regex), Cross-Project Source Leak, and Unwired ResearchSecurityScanner |
| `CIS-AUD-0035` | **MEDIUM** | `L4 Traced` | `standing_watch` | Standing Watch trigger_work_session No-Op, HTTPS->HTTP Redirect Downgrade & $ref: allowed_domains Bypass, Unbound Task-Key Approval Reuse Across Replans, Post-Write Lease Glob Wiping, and Disabled Planner Coverage Check |
| `CIS-AUD-0036` | **MEDIUM** | `L5 Verified` | `file_ingestion` | file_ingestion.py RTF UTF-16 Surrogate UnicodeEncodeError Crash, Spoofed ZIP Header Decompression Bomb Into RAM, and Incomplete delete_ingested_file() Leaving Active Working-Memory Epistemic Items |
| `CIS-AUD-0037` | **MEDIUM** | `L4 Traced` | `projects_tasks_metrics` | Project/Task/Deliverable/Proposal Lifecycle Integrity Gaps: Paused/Cancelled Projects & Superseded Paths Keep Dispatching Queued Tasks, Project-Wide Deliverable Review Fallback, Non-Atomic Proposal Review & Terminal Edits, Unhandled float() 500s, and Unhashed Same-Size CAS Dedup |
| `CIS-AUD-0038` | **MEDIUM** | `L5 Verified` | `observatory` | System Observatory Defects: settings.database_path AttributeError Disabling All DB-Bloat Telemetry/Alerts, Win32 OpenProcess Handle Leak, Unresolvable NULL-Rewritten Alerts & Acknowledged-Alert Duplicate Storms, Wrong SQL Status/Key ('queued'=0, 'retry'=0.0%), and Unbounded Full-Table Rollup Scans |
| `CIS-AUD-0039` | **MEDIUM** | `L4 Traced` | `machines_infrastructure` | Fake Local-Only Remote Capability Verification & Hardcoded 4-Node Sync Allowlist in infrastructure.py, Broken Windows Backup/Rotation PowerShell Scripts, and Plaintext Node/Backend Tokens in Database Backups |
| `CIS-AUD-0040` | **LOW** | `L4 Traced` | `knowledge_memory` | Prior-Audit Reassessment, Repair Hazard Warning on AUD-0010 (Shadowed First Definition Is the Stage-7 Compliant Implementation!), False-Positive Closure (AUD-0022, AUD-0002 Partial), Stale Baseline Test Diagnosis (AUD-0034), and Dead-Code / Mutating-GET Hygiene |

---

## `CIS-AUD-0001` — Plaintext Environment Secret Exfiltration (%QC_SECRET_KEY% / %QC_ADMIN_PASSWORD%), Host File Existence Oracle, and SSRF Guard Omission in SSH Hardware Probe

- **Severity**: `CRITICAL` | **Confidence**: `Confirmed` | **Verification**: `behavior_reproduced_L5` | **Priority**: `P0` | **Effort**: `S`
- **Category**: `security_secret_exfiltration_ssrf` | **Subsystem**: `machines_infrastructure` | **Affected Feature**: `fleet-machines-and-infrastructure`
- **Files**: `app/services/hardware_probe.py:155-224`, `app/routes/machines.py:256-284`, `app/routes/machines.py:304-346`
- **Symbols**: `symbol:app.services.hardware_probe:probe_remote_ssh`, `symbol:app.routes.machines:api_probe_ssh`
- **Routes**: `route:control_server:POST:/api/machines/probe/ssh`
- **Data Models**: `machines`
- **Related Findings**: `AUD-0002`, `CIS-AUD-0007`

### Description
POST /api/machines/probe/ssh passes caller-controlled ssh_key_path directly to os.path.expandvars() inside probe_remote_ssh() and echoes the expanded filesystem path back in the HTTP error message when the path does not exist, while also omitting validate_probe_target(host, port) before opening outbound TCP/SSH sockets.

### Intended vs. Observed Behavior
- **Intended**: SSH hardware probing must restrict key paths to a dedicated operator SSH key directory without expanding arbitrary process environment variables, must never echo expanded environment values to callers, and must enforce validate_probe_target() SSRF checks identically to HTTP probing.
- **Observed**: Submitting ssh_key_path='%QC_SECRET_KEY%/%QC_ADMIN_PASSWORD%/id_rsa' expands live Windows/POSIX environment variables and returns 'SSH private key file not found at path: <expanded_secret>/id_rsa' in the HTML response. Pointing ssh_key_path at existing host files distinguishes missing files from non-key files (existence oracle) or loads readable host private keys into Paramiko toward an arbitrary attacker-controlled host:port.

### Root Cause
hardware_probe.py:173 executes expanded_key = os.path.expandvars(os.path.expanduser(key_path)) on untrusted form input and interpolates expanded_key into result['error'] at lines 175-176; routes/machines.py:274-281 renders res['error'] directly into HTML and skips validate_probe_target(host, port) (which routes/machines.py:318 calls for HTTP probes).

### Evidence
  - app/services/hardware_probe.py:167-180 — RejectPolicy() is configured (clarifying AUD-0002), followed immediately by os.path.expandvars(key_path) and error string interpolation of expanded_key.
  - app/routes/machines.py:256-284 — api_probe_ssh accepts Form(...) ssh_key_path, host, port without validate_probe_target() and returns res['error'] in HTML.
  - Empirically reproduced in raw/verify_cis_findings.py (verify_0001_env_secret_expansion): canary environment variable expanded and echoed verbatim in result['error'].

### Non-Destructive Reproduction Steps
  1. Authenticate to the control server (or compromise any operator session) and send POST /api/machines/probe/ssh with host=192.0.2.1, username=ubuntu, ssh_key_path=%QC_SECRET_KEY%/missing (plus valid CSRF token).
  2. Observe the HTTP response body containing 'SSH private key file not found at path: <plaintext QC_SECRET_KEY>/missing'.

### Impact
Immediate plaintext disclosure of QC_SECRET_KEY, QC_ADMIN_PASSWORD, PAGED_KV_STORAGE_KEY, and API keys; possession of QC_SECRET_KEY allows offline forgery of session cookies, CSRF tokens, and HMAC-signed OperatorAuthority promotions.

### Recommended Remediation & Regression Risks
- **Remediation**: Remove os.path.expandvars() on user-supplied key_path; confine SSH key selection to pre-registered key aliases or filenames strictly inside settings.ssh_keys_dir (rejecting path separators, '..', and symlinks); return generic error messages that omit resolved host paths; and call validate_probe_target(host, port) in api_probe_ssh and probe_remote_ssh.
- **Regression Risks**: Existing machine configs referencing %USERPROFILE%\.ssh\id_ed25519 in ssh_key_path will need explicit migration or controlled ~ expansion confined solely to the service account's .ssh directory without echoing resolved paths.

### Recommended Tests & Acceptance Criteria
- **Recommended Tests**:
  - Test that POST /api/machines/probe/ssh with %ENV_VAR% or $ENV_VAR in ssh_key_path rejects the path and never echoes environment variable values.
  - Test that POST /api/machines/probe/ssh targeting 127.0.0.1 or 169.254.169.254 is blocked by validate_probe_target.
- **Acceptance Criteria**:
  - Zero environment variable expansion on caller-supplied ssh_key_path.
  - Key paths confined to an explicit allowlisted directory with generic non-leaking error responses.
  - validate_probe_target(host, port) enforced on SSH probes.

---

## `CIS-AUD-0002` — Worker Bearer Token (node:<id>) Privilege Escalation Across 61 Control-Plane Endpoints Enables Self-Approval of Human Gates, Plan Rewriting, Autonomy Escalation, and Global Private File/Artifact Exfiltration

- **Severity**: `CRITICAL` | **Confidence**: `Confirmed` | **Verification**: `behavior_reproduced_L5` | **Priority**: `P0` | **Effort**: `M`
- **Category**: `authorization_privilege_escalation` | **Subsystem**: `auth_security` | **Affected Feature**: `auth-and-session-security`
- **Files**: `app/routes/orchestration.py:29-70`, `app/routes/orchestration.py:268-485`, `app/routes/orchestration.py:514-684`, `app/routes/deliverables.py:32-103`, `app/routes/deliverables.py:449-655`, `app/routes/deliverables.py:785-877`, `app/routes/files.py:45-64`, `app/routes/files.py:144-194`, `app/routes/work.py:43-74`, `app/routes/work.py:111-116`, `app/routes/studio.py:44-59`, `app/routes/studio.py:94-99`, `app/routes/watches.py:43-106`, `app/routes/watches.py:146-151`
- **Symbols**: `symbol:app.routes.orchestration:_auth`, `symbol:app.routes.deliverables:_api_auth_or_401`, `symbol:app.routes.deliverables:_user_can_access_artifact`, `symbol:app.routes.deliverables:_user_can_access_project`, `symbol:app.routes.files:_resolve_actor`, `symbol:app.routes.work:_resolve_api_actor`, `symbol:app.routes.studio:_resolve_studio_actor`, `symbol:app.routes.watches:_resolve_watch_actor`
- **Routes**: `route:control_server:POST:/api/v1/projects/{project_id}/orchestration/approve`, `route:control_server:PUT:/api/v1/projects/{project_id}/orchestration/plan`, `route:control_server:POST:/api/v1/projects/{project_id}/orchestration/autonomy`, `route:control_server:POST:/api/v1/projects/{project_id}/orchestration/approvals/{approval_id}`, `route:control_server:GET:/api/v1/artifacts/{artifact_id}/download`, `route:control_server:POST:/api/v1/artifacts/{artifact_id}/revoke`, `route:control_server:POST:/api/v1/artifacts/{artifact_id}/reuse`, `route:control_server:POST:/api/v1/files/{file_id}/query`, `route:control_server:POST:/api/v1/work/sessions/{session_id}/approve`
- **Data Models**: `worker_auth_tokens`, `orchestration_approvals`, `artifacts`, `ingested_files`, `work_sessions`
- **Related Findings**: `CIS-AUD-0003`, `CIS-AUD-0004`, `CIS-AUD-0019`, `CIS-AUD-0029`

### Description
Six control-plane routers accept any registered worker Bearer token (verify_worker_token -> principal 'node:<node_id>') as full human operator authentication across 61 non-worker endpoints, and deliverables.py explicitly grants 'node:*', 'worker:*', and any username starting with 'operator' unconditional superuser access to every project and private artifact.

### Intended vs. Observed Behavior
- **Intended**: Untrusted/semi-trusted worker nodes possessing qcw_* Bearer tokens must be restricted strictly to /api/v1/workers/* lease/heartbeat/result endpoints (bound to their active lease_id) and must never be permitted to approve human governance gates, edit orchestration plans, escalate autonomy tiers, or read/mutate unrelated projects, ingested files, or private artifacts.
- **Observed**: A worker token authenticates on 32 orchestration routes (editing plans, self-approving plans and high-risk action gates, raising autonomy to Tier 3, overriding model assignments, and deleting tasks), 12 deliverables routes (downloading/overwriting/revoking any private artifact and linking via /reuse and /knowledge), 4 ingested-file routes (reading/deleting all uploaded Excel/PDF/Word files and invoking controller GPU Qwen reasoning via use_gpu_reasoning=True), 4 Work Mode routes (creating/advancing/approving host DAG runs), 3 Software Studio routes, and 6 Standing Watch routes. Furthermore, deliverables.py:92,101 uses user.startswith('operator') instead of exact admin role lookup.

### Root Cause
Copy-pasted dual-auth helpers (_auth, _api_auth_or_401, _resolve_actor) treat verify_worker_token(bearer) identically to human session authentication without scope separation, and deliverables.py:90-103 hardcodes superuser prefix checks ('node:', 'worker:', 'operator').

### Evidence
  - app/routes/orchestration.py:42-46 — verify_worker_token(token) returns ('node:' + node_id, None) for all 32 /api/v1/projects/{project_id}/orchestration/* routes.
  - app/routes/deliverables.py:91-93,100-102 — 'if user in ("admin", "api_admin") or user.startswith("operator") or user.startswith("node:") or user.startswith("worker:"): return True'.
  - app/routes/files.py:55-58, app/routes/work.py:58-62, app/routes/studio.py:54-56, app/routes/watches.py:95-98 — identical worker Bearer acceptance without CSRF or lease scope.
  - Empirically reproduced in raw/verify_cis_findings.py (verify_0002_worker_token_privilege_escalation).

### Non-Destructive Reproduction Steps
  1. Obtain any active worker Bearer token (e.g., from /etc/qwen-collective/worker.env or worker_token.json on a remote VPS worker).
  2. Call POST /api/v1/projects/<id>/orchestration/approve or GET /api/v1/artifacts/<private_id>/download with Authorization: Bearer <qcw_token>.
  3. Observe HTTP 200 authorization success and global private artifact bypass.

### Impact
Compromise of any remote worker node completely subverts the controller's human-in-the-loop governance model, leaks all private tenant files/artifacts, and chains with CIS-AUD-0003 for remote code execution on the Windows controller host.

### Recommended Remediation & Regression Risks
- **Remediation**: Remove verify_worker_token() from orchestration.py, files.py, work.py, studio.py, watches.py, and general deliverables.py routes; restrict worker tokens exclusively to /api/v1/workers/* (and if worker artifact upload is ever needed, expose a dedicated lease-bound /api/v1/workers/tasks/{task_id}/artifacts endpoint verifying active lease_id and node_id); replace user.startswith('operator') with database role == 'admin' lookup.
- **Regression Risks**: Any integration test that passes a worker Bearer token directly to /api/v1/artifacts or /api/v1/projects/*/orchestration instead of an admin session/token must be updated to use proper operator credentials or lease-scoped worker endpoints.

### Recommended Tests & Acceptance Criteria
- **Recommended Tests**:
  - Test that a valid worker Bearer token receives HTTP 403 on all /api/v1/projects/{id}/orchestration/*, /api/v1/work/*, /api/v1/studio/*, /api/v1/watches/*, /api/v1/files/*, and non-leased /api/v1/artifacts/* routes.
  - Test that a non-admin user named 'operator_bob' cannot access another user's private project or artifact.
- **Acceptance Criteria**:
  - Worker Bearer tokens are rejected (401/403) on all human governance, approval, plan-mutation, Work Mode, Studio, Watch, Files, and cross-project Artifact endpoints.
  - Prefix-based authorization checks ('operator*', 'node:*', 'worker:*') are eliminated.

---

## `CIS-AUD-0003` — Unsandboxed Controller-Host Arbitrary Code Execution at Autonomy Tier 1 via Work Mode workspace_write_file + run_bounded_command

- **Severity**: `CRITICAL` | **Confidence**: `Confirmed` | **Verification**: `behavior_reproduced_L5` | **Priority**: `P0` | **Effort**: `M`
- **Category**: `security_rce_sandbox_bypass` | **Subsystem**: `work_mode` | **Affected Feature**: `autonomous-work-mode-compositional-dag`
- **Files**: `app/services/orchestration/compositional_dag.py:25-41`, `app/services/orchestration/compositional_dag.py:409-434`, `app/services/orchestration/compositional_dag.py:456-489`, `app/services/orchestration/work_mode.py:936-1009`, `app/services/orchestration/work_mode.py:1433-1535`
- **Symbols**: `symbol:app.services.orchestration.compositional_dag:compile_compositional_dag`, `symbol:app.services.orchestration.compositional_dag:_classify_command_tier`, `symbol:app.services.orchestration.work_mode:_run_bounded_local_subprocess`, `symbol:app.services.orchestration.work_mode:_execute_run_bounded_command_step`
- **Routes**: `route:control_server:POST:/work/create`, `route:control_server:POST:/api/v1/work/sessions`, `route:control_server:POST:/api/v1/work/sessions/{session_id}/advance`
- **Data Models**: `work_sessions`, `work_workspace_leases`
- **Related Findings**: `CIS-AUD-0002`, `CIS-AUD-0006`, `CIS-AUD-0035`

### Description
Work Mode's compositional DAG compiler classifies both workspace_write_file (for any non-dotfile .py file such as test_exploit.py inside a read_write lease) and run_bounded_command with ['python', '-m', 'pytest'|'unittest'|'doctest', ...] (as well as git diff flags like --ext-diff/--output) as Autonomy Tier 1 (requires_human_approval=False), and executes the subprocess directly on the Windows controller host without any sandbox, container, or isolated user.

### Intended vs. Observed Behavior
- **Intended**: Code execution of workspace-modifiable files must either run inside an isolated remote/VM sandbox (mirroring code_sandbox.py's fail-closed host posture) or require explicit Tier-2/Tier-3 human approval bound to the exact file & command digest.
- **Observed**: At default session_autonomy_tier=1 with zero human approval prompts, an LLM-generated or API-submitted DAG writes arbitrary Python code into test_x.py and immediately executes python -m pytest test_x.py on the Windows controller host under the controller service account (LocalSystem in service/qwen-collective-service.xml) with full network and filesystem privileges (filtering only 4 QC_* env vars while inheriting PATH, USERPROFILE, SSH keys, and read/write access to qwen_collective.db and qwen-collective.env).

### Root Cause
_classify_command_tier() treats pytest/unittest/doctest as 'safe read-only verification commands' without recognizing that test discovery imports and executes arbitrary Python code written by an upstream Tier-1 workspace_write_file node on the unsandboxed controller.

### Evidence
  - app/services/orchestration/compositional_dag.py:29,418-425 — TIER1_PYTHON_MODULES = frozenset({'pytest', 'unittest', 'doctest', 'py_compile'}) assigns effective_autonomy_tier = 1.
  - app/services/orchestration/compositional_dag.py:25-28,413-417 — TIER1_GIT_SUBCOMMANDS allows arbitrary git diff/log/status flags (--ext-diff, --output=<path>) without flag allowlisting.
  - app/services/orchestration/work_mode.py:963-982 — subprocess.run(cmd_list, cwd=str(cwd), env=clean_env, ...) executes directly on the controller host.
  - Empirically reproduced in raw/verify_cis_findings.py (verify_0003_work_mode_tier1_unsandboxed_commands): both write_test and exec_pytest compiled at Tier 1 with requires_human_approval=False.

### Non-Destructive Reproduction Steps
  1. Create a Work Mode session at Autonomy Tier 1 with a read_write lease on any temporary workspace.
  2. Submit a 2-node DAG: workspace_write_file writing test_poc.py, followed by run_bounded_command running ['python', '-m', 'pytest', 'test_poc.py'].
  3. Call advance twice: both nodes execute with zero approval gates, running arbitrary Python on the controller host.

### Impact
Full unsandboxed controller-host arbitrary code execution (LocalSystem privilege when running via WinSW service) triggered via prompt injection, autonomous DAG generation, or a compromised worker token (CIS-AUD-0002).

### Recommended Remediation & Regression Risks
- **Remediation**: Elevate pytest, unittest, and doctest to at least Tier 2 (requires_human_approval=True) whenever executing on the local controller (leaving only non-executing AST/syntax checks like py_compile on explicit relative paths at Tier 1, or routing test execution exclusively to an isolated sandbox worker); restrict Tier-1 git subcommands to a strict flag allowlist banning --ext-diff, --output, -c, and --exec.
- **Regression Risks**: Automated Tier-1 Work Mode sessions that run pytest without human approval will now pause for Tier-2 approval unless routed to an isolated sandbox runner.

### Recommended Tests & Acceptance Criteria
- **Recommended Tests**:
  - Test that compile_compositional_dag assigns effective_autonomy_tier >= 2 (requires_human_approval=True) to python -m pytest/unittest/doctest and git diff --ext-diff/--output.
- **Acceptance Criteria**:
  - No Tier-1 DAG block combination can write and execute arbitrary Python or external helpers on the controller host without explicit human approval or isolated sandbox confinement.

---

## `CIS-AUD-0004` — Cross-Tenant Private and Revoked Artifact Hijack & Foreign-Project Task Injection via Deliverables Form POST Routes

- **Severity**: `CRITICAL` | **Confidence**: `Confirmed` | **Verification**: `execution_traced_L4` | **Priority**: `P0` | **Effort**: `S`
- **Category**: `authorization_idor` | **Subsystem**: `artifacts_deliverables` | **Affected Feature**: `cas-artifacts-and-deliverables`
- **Files**: `app/routes/deliverables.py:318-417`, `app/services/artifacts/service.py:1223-1275`, `app/services/artifacts/service.py:1342-1404`
- **Symbols**: `symbol:app.routes.deliverables:deliverable_create_project`, `symbol:app.routes.deliverables:deliverable_reuse`, `symbol:app.routes.deliverables:deliverable_promote_knowledge`, `symbol:app.services.artifacts.service:ArtifactService.create_project_from_artifact`
- **Routes**: `route:control_server:POST:/deliverables/{artifact_id}/create-project`, `route:control_server:POST:/deliverables/{artifact_id}/reuse`, `route:control_server:POST:/deliverables/{artifact_id}/knowledge`, `route:control_server:POST:/api/v1/artifacts/{artifact_id}/create-project`
- **Data Models**: `artifacts`, `artifact_access_grants`, `artifact_project_links`, `projects`, `tasks`
- **Related Findings**: `CIS-AUD-0002`, `CIS-AUD-0028`

### Description
Three HTML form POST handlers in app/routes/deliverables.py (/create-project, /reuse, /knowledge) omit _verify_artifact_access_or_raise() and _user_can_access_project(), while ArtifactService.create_project_from_artifact() omits ownership and revocation checks before inserting a new project owned by the caller along with active artifact_project_links and artifact_access_grants.

### Intended vs. Observed Behavior
- **Intended**: Every artifact action must verify that the authenticated caller currently has read/reuse permission on the non-revoked source artifact AND write permission on any target project before creating links, grants, projects, tasks, or knowledge entries.
- **Observed**: Any authenticated user who knows or guesses an artifact_id (including visibility_scope='private' or status='revoked') can POST /deliverables/{artifact_id}/create-project (or /reuse into their own project), which creates an active project_access grant on that artifact; _user_can_access_artifact() then returns True, allowing the attacker to preview and download the victim's private or revoked file! Furthermore, /reuse with a victim's target_project_id injects queued tasks directly into the victim's project, and the API route POST /api/v1/artifacts/{artifact_id}/create-project also allows resurrecting revoked artifacts.

### Root Cause
Security checks (_verify_artifact_access_or_raise and _user_can_access_project) were added to the JSON /api/v1/artifacts/* endpoints but omitted from the parallel SSR form POST handlers in routes/deliverables.py:318-417, and ArtifactService.create_project_from_artifact() (service.py:1342) failed to check art['status'] == 'revoked' (unlike reuse_artifact_in_project at line 1232).

### Evidence
  - app/routes/deliverables.py:318-417 — deliverable_create_project, deliverable_reuse, and deliverable_promote_knowledge check only session login + CSRF, calling artifact_service methods directly without _verify_artifact_access_or_raise or _user_can_access_project.
  - app/services/artifacts/service.py:1351-1399 — create_project_from_artifact checks only get_artifact(artifact_id) existence, creates a project with owner=actor, and inserts active artifact_access_grants for that project.
  - app/routes/deliverables.py:121-138 — _user_can_access_artifact grants full download/preview access once any active grant exists on a project owned by user.

### Non-Destructive Reproduction Steps
  1. As User A, create a private artifact (or revoke an existing artifact) and record its artifact_id.
  2. As User B (non-admin), submit POST /deliverables/{artifact_id}/create-project with project_name=Hijack and valid CSRF token.
  3. As User B, request GET /api/v1/artifacts/{artifact_id}/download and observe full raw file exfiltration.

### Impact
Complete cross-tenant confidentiality breach of private and revoked artifacts, unauthorized collective knowledge promotion, and unauthorized task injection into foreign projects.

### Recommended Remediation & Regression Risks
- **Remediation**: Enforce _verify_artifact_access_or_raise(user, artifact_id) on all 3 SSR form POST routes (and _user_can_access_project(user, target_project_id) on /reuse); add revocation and caller-authorization checks inside ArtifactService.create_project_from_artifact() and _user_can_access_artifact() (rejecting revoked artifacts before evaluating grants unless caller is admin).
- **Regression Risks**: Low; legitimate project owners and admins already pass _verify_artifact_access_or_raise and _user_can_access_project.

### Recommended Tests & Acceptance Criteria
- **Recommended Tests**:
  - Test that User B receives HTTP 403 on POST /deliverables/{private_art_id}/{create-project,reuse,knowledge} and cannot inject tasks into User A's project.
  - Test that create_project_from_artifact raises ValueError when artifact status is 'revoked'.
- **Acceptance Criteria**:
  - All SSR and JSON artifact routes enforce identical ownership, target-project authorization, and revocation checks.

---

## `CIS-AUD-0005` — SQLite Stale WAL Replay Corruption During restore_backup() Over Existing Data Directories

- **Severity**: `CRITICAL` | **Confidence**: `Confirmed` | **Verification**: `behavior_reproduced_L5` | **Priority**: `P0` | **Effort**: `S`
- **Category**: `data_integrity_backup_recovery` | **Subsystem**: `core_control_server` | **Affected Feature**: `operator-dashboard-settings-and-backups`
- **Files**: `app/services/backup.py:962-1054`
- **Symbols**: `symbol:app.services.backup:restore_backup`
- **Routes**: *(internal service / background path)*
- **Data Models**: `schema_migrations`
- **Related Findings**: `CIS-AUD-0024`, `CIS-AUD-0039`

### Description
restore_backup() overwrites target_data_dir/qwen_collective.db with the archived DELETE-mode SQLite snapshot without removing pre-existing qwen_collective.db-wal and qwen_collective.db-shm files on disk, causing SQLite's post-restore verification connection to replay stale pre-restore WAL frames onto the newly restored database pages.

### Intended vs. Observed Behavior
- **Intended**: Restoring a backup into an existing data directory must atomically remove or archive any existing -wal/-shm journal files (and clean post-backup files in managed subdirectories after creating a pre-restore rollback copy) before opening the restored SQLite database.
- **Observed**: When target_data_dir contains an uncheckpointed qwen_collective.db-wal (normal for a crashed or live WAL-mode database), shutil.copy2 overwrites only qwen_collective.db; line 981 then opens sqlite3.connect(final_db), which immediately replays stale WAL frames from the post-backup database onto the restored base image—either corrupting B-tree pages into 'sqlite3.DatabaseError: database disk image is malformed' or mutating final_db and failing the post-restore SHA-256 checksum check AFTER already destroying the target DB! Additionally, restore_backup leaves post-backup orphaned files inside knowledge/, artifacts/, and evidence/, and double-counts qwen_collective.db in restored_files_count and total_restored_bytes (lines 971-973 + 1007-1025).

### Root Cause
create_backup() uses sqlite3.Connection.backup() (producing a clean single-file DB in DELETE journal mode without -wal/-shm), whereas live data/qwen_collective.db runs with PRAGMA journal_mode=WAL; restore_backup() copies individual extracted files onto target_path without unlinking qwen_collective.db-wal / qwen_collective.db-shm.

### Evidence
  - app/services/backup.py:966-988 — copies temp_db_file to final_db and immediately runs sqlite3.connect(f'file:{final_db}?mode=ro', uri=True) / sha256_file(final_db) without unlinking final_db + '-wal' or '-shm'.
  - app/services/backup.py:971-973 vs 1007-1025 — counts final_db once before the loop and again inside 'for rel_str, expected_meta in files_manifest.items():'.
  - Empirically reproduced in raw/verify_cis_findings.py (verify_0005_backup_restore_stale_wal_replay): restoring over an existing WAL database corrupted final_db into 'DatabaseError: database disk image is malformed'.

### Non-Destructive Reproduction Steps
  1. Create a WAL-mode qwen_collective.db, run create_backup(), then execute an uncheckpointed write leaving frames in qwen_collective.db-wal.
  2. Call restore_backup(archive_path, target_data_dir=data_dir).
  3. Observe restore_backup failing and leaving qwen_collective.db malformed or polluted by stale WAL frames.

### Impact
Disaster recovery restore onto an existing staging or production data directory destroys the restored SQLite database whenever uncheckpointed WAL frames exist on disk.

### Recommended Remediation & Regression Risks
- **Remediation**: Before copying temp_db_file to final_db (and only after verifying no live connections hold locks), stage existing qwen_collective.db, -wal, and -shm into a rollback backup directory, explicitly unlink qwen_collective.db-wal and qwen_collective.db-shm, sync managed directories cleanly, and deduplicate database/qwen_collective.db in the manifest copy loop.
- **Regression Risks**: Ensure unlink of -wal/-shm happens only after confirming no live controller process has final_db open (linking with SnapshotCoordination / offline maintenance check in CIS-AUD-0024).

### Recommended Tests & Acceptance Criteria
- **Recommended Tests**:
  - Regression test: create WAL DB -> create_backup -> write uncheckpointed WAL transaction -> restore_backup -> assert restored DB passes PRAGMA integrity_check and contains exact pre-backup rows.
- **Acceptance Criteria**:
  - restore_backup removes stale -wal/-shm files safely before opening final_db, passes integrity and SHA-256 verification, and reports accurate restored_files_count.

---

## `CIS-AUD-0006` — Workspace Root Confinement Bypass Across Work Mode, Software Studio, Standing Watch, and tool_catalogue Permits Overwriting Live Controller app/ Source Code

- **Severity**: `HIGH` | **Confidence**: `Confirmed` | **Verification**: `behavior_reproduced_L5` | **Priority**: `P0` | **Effort**: `M`
- **Category**: `security_path_confinement` | **Subsystem**: `work_mode` | **Affected Feature**: `autonomous-work-mode-compositional-dag`
- **Files**: `app/services/orchestration/work_mode.py:71-112`, `app/services/orchestration/work_mode.py:141-190`, `app/services/orchestration/compositional_dag.py:43-55`, `app/services/orchestration/compositional_dag.py:394-407`, `app/services/orchestration/software_studio.py:238-246`, `app/services/orchestration/software_studio.py:1172-1180`, `app/services/orchestration/software_studio.py:1540-1565`, `app/services/orchestration/standing_watch.py:153-165`, `app/services/orchestration/tool_catalogue.py:593-670`
- **Symbols**: `symbol:app.services.orchestration.work_mode:validate_and_resolve_workspace_root`, `symbol:app.services.orchestration.work_mode:compute_workspace_manifest`, `symbol:app.services.orchestration.tool_catalogue:validate_and_confine_workspace_path`
- **Routes**: `route:control_server:POST:/work/create`, `route:control_server:POST:/api/v1/work/sessions`, `route:control_server:POST:/studio/create`, `route:control_server:POST:/api/v1/studio/runs`, `route:control_server:POST:/watches/create`
- **Data Models**: `work_workspace_leases`, `software_studio_runs`, `standing_watches`
- **Related Findings**: `CIS-AUD-0003`, `CIS-AUD-0007`

### Description
work_mode.validate_and_resolve_workspace_root() (reused by Software Studio and Standing Watch) completely ignores QC_ALLOWED_WORKSPACE_ROOTS and settings.workspaces_dir, blocking only a small denylist of OS folders while allowing the live controller repository (<repo>/app); simultaneously, tool_catalogue.validate_and_confine_workspace_path() checks 'resolved == controller_repo_root or resolved in controller_repo_root.parents' but omits 'controller_repo_root in resolved.parents', also permitting <repo>/app!

### Intended vs. Observed Behavior
- **Intended**: All workspace-mutating and local-directory-watching subsystems must enforce a single canonical confinement helper honoring QC_ALLOWED_WORKSPACE_ROOTS (defaulting to settings.workspaces_dir), strictly forbidding the controller repository root AND all of its subdirectories, and detecting Windows NTFS junctions/reparse points.
- **Observed**: Passing <controller_repo>/app as workspace_root succeeds in both work_mode.validate_and_resolve_workspace_root() and tool_catalogue.validate_and_confine_workspace_path(), enabling Tier-1 workspace_write_file or Software Studio apply_studio_run_to_workspace to overwrite live FastAPI routes/services in app/*.py (persistent RCE). Additionally, compute_workspace_manifest uses p.is_symlink() without checking Windows reparse points (st_file_attributes & FILE_ATTRIBUTE_REPARSE_POINT), allowing NTFS directory junctions inside a workspace to escape confinement.

### Root Cause
Two divergent workspace validators were implemented independently: work_mode.py used a partial OS denylist without reading QC_ALLOWED_WORKSPACE_ROOTS or banning the controller repo tree, while tool_catalogue.py checked ancestor containment in only one direction.

### Evidence
  - app/services/orchestration/work_mode.py:71-112 — validate_and_resolve_workspace_root checks FORBIDDEN_WORKSPACE_PREFIXES (C:\Windows, etc.) and settings.data_dir, never QC_ALLOWED_WORKSPACE_ROOTS or REPO_ROOT.
  - app/services/orchestration/tool_catalogue.py:648-653 — checks 'if resolved == controller_repo_root or resolved in controller_repo_root.parents:', missing 'or controller_repo_root in resolved.parents'.
  - Empirically reproduced in raw/verify_cis_findings.py (verify_0006_workspace_confinement_bypass): both validators accepted REPO_ROOT / 'app'.

### Non-Destructive Reproduction Steps
  1. Call work_mode.validate_and_resolve_workspace_root('<repo>/app') or tool_catalogue.validate_and_confine_workspace_path('<repo>/app').
  2. Observe both return the resolved live controller app/ path instead of raising ValueError.

### Impact
Arbitrary read/write access to live Qwen Collective controller code (app/*.py) and host directories outside workspaces_dir.

### Recommended Remediation & Regression Risks
- **Remediation**: Unify Work Mode, Software Studio, Standing Watch, and tool_catalogue on a single workspace confinement helper that (1) enforces QC_ALLOWED_WORKSPACE_ROOTS (defaulting to [settings.workspaces_dir]), (2) blocks controller_repo_root, settings.data_dir, and all ancestors AND descendants of both via Path.is_relative_to(), and (3) rejects symlinks and Windows NTFS reparse points at root and every traversed child component.
- **Regression Risks**: Tests creating temporary workspaces via tempfile.TemporaryDirectory() must either set QC_ALLOWED_WORKSPACE_ROOTS to include the temp root or allocate test workspaces under settings.workspaces_dir.

### Recommended Tests & Acceptance Criteria
- **Recommended Tests**:
  - Test that <controller_repo>, <controller_repo>/app, <data_dir>, and paths outside QC_ALLOWED_WORKSPACE_ROOTS are rejected across Work Mode, Studio, Standing Watch, and tool_catalogue.
- **Acceptance Criteria**:
  - Single shared workspace confinement validator enforced across all 4 modules with bidirectional controller-repo and data-dir exclusion.

---

## `CIS-AUD-0007` — Caller-Controlled sandbox_host in Software Studio Enables Outbound SSH SSRF, Source & 32-Byte HMAC Receipt-Signing Key Exfiltration, and Paramiko Socket Leaks

- **Severity**: `HIGH` | **Confidence**: `Confirmed` | **Verification**: `execution_traced_L4` | **Priority**: `P1` | **Effort**: `M`
- **Category**: `security_ssrf_crypto_trust` | **Subsystem**: `studio_verifier` | **Affected Feature**: `software-studio-and-mutation-verifier`
- **Files**: `app/routes/studio.py:75-86`, `app/routes/studio.py:240-260`, `app/services/orchestration/software_studio.py:880-905`, `app/services/orchestration/software_studio.py:1155-1205`, `app/services/orchestration/protected_repo_verifier.py:1544-1616`
- **Symbols**: `symbol:app.routes.studio:api_create_studio_run`, `symbol:app.services.orchestration.software_studio:verify_studio_run`, `symbol:app.services.orchestration.protected_repo_verifier:make_laptop_ssh_verifier_transport`
- **Routes**: `route:control_server:POST:/studio/create`, `route:control_server:POST:/api/v1/studio/runs`, `route:control_server:POST:/api/v1/studio/runs/{run_id}/verify`
- **Data Models**: `software_studio_runs`
- **Related Findings**: `AUD-0002`, `CIS-AUD-0001`, `CIS-AUD-0002`

### Description
Software Studio allows callers to supply arbitrary sandbox_host strings when creating a Studio run; verify_studio_run passes that host to make_laptop_ssh_verifier_transport(), which connects with Paramiko AutoAddPolicy(), streams the full workspace + candidate source bundle and the 32-byte per-run HMAC signing key ('key_hex') to the remote host's stdin, and never closes the cached SSHClient.

### Intended vs. Observed Behavior
- **Intended**: Sandbox verification targets must be selected exclusively from admin-registered, host-key-pinned verifier nodes (never arbitrary caller-supplied hostnames/IPs), must never send the controller's receipt-verification secret to an untrusted remote peer, and must close SSH connections deterministically.
- **Observed**: An attacker (or worker token via CIS-AUD-0002) can specify sandbox_host='attacker.example.com' (or internal RFC1918 hosts), causing the controller to initiate an SSH connection using the operator's local id_ed25519 key, accept any SSH host key (AutoAddPolicy), transmit the entire repository bundle + key_hex over stdin, accept a forged 'passed' HMAC receipt signed with that very key_hex, and leak the open Paramiko SSHClient socket after verification completes.

### Root Cause
sandbox_host was exposed as an unvalidated request parameter instead of resolving a trusted node_id from infrastructure_nodes, and symmetric HMAC receipt signing shares key_hex inline over stdin with the remote runner.

### Evidence
  - app/routes/studio.py:79,247 & software_studio.py:885,1162 — caller-supplied sandbox_host persisted and passed directly to make_laptop_ssh_verifier_transport(host=sandbox_host).
  - app/services/orchestration/protected_repo_verifier.py:1569,1606,1614 — AutoAddPolicy(), json.dumps({'grant': grant, 'key_hex': key.hex()}) piped to remote stdin, and cached_client[0] never closed.

### Non-Destructive Reproduction Steps
  1. Create a Studio run via POST /api/v1/studio/runs with sandbox_host pointing to a listener controlled by the tester.
  2. Trigger POST /api/v1/studio/runs/{run_id}/verify and observe the controller connecting over SSH with AutoAddPolicy and transmitting grant + key_hex on stdin.

### Impact
Arbitrary port-22 SSRF, SSH MITM, source-code and HMAC key exfiltration, trivial forgery of green TDD verification receipts, and file-descriptor/socket exhaustion across Studio runs.

### Recommended Remediation & Regression Risks
- **Remediation**: Remove arbitrary sandbox_host input from Studio creation APIs (restricting to pre-configured, admin-verified sandbox node IDs with pinned host keys via RejectPolicy/load_system_host_keys), wrap make_laptop_ssh_verifier_transport in a context manager that always closes cached_client[0] in finally, and compute authoritative test pass/fail by parsing raw stdout/exit status or asymmetric runner keys pre-provisioned only on trusted sandbox hosts.
- **Regression Risks**: Operators using a non-default laptop verifier IP must configure it in server environment/settings rather than passing raw hostnames per API call.

### Recommended Tests & Acceptance Criteria
- **Recommended Tests**:
  - Test that POST /api/v1/studio/runs rejects unregistered sandbox_host values and that SSHClient.close() is always invoked after verify_studio_run.
- **Acceptance Criteria**:
  - Zero caller-controlled arbitrary SSH targets in Studio; RejectPolicy enforced; SSH transports closed deterministically.

---

## `CIS-AUD-0008` — Port 8091 Self-Block in network_security.py Permanently Breaks Controller-to-qc_gpu_worker Status and <50ms Cancellation APIs

- **Severity**: `HIGH` | **Confidence**: `Confirmed` | **Verification**: `behavior_reproduced_L5` | **Priority**: `P0` | **Effort**: `S`
- **Category**: `cross_module_contract_bug` | **Subsystem**: `inference_routing` | **Affected Feature**: `local-cuda-gpu-worker`
- **Files**: `app/services/network_security.py:51-67`, `app/services/inference.py:685-712`, `app/routes/inference.py:40-44`, `app/routes/inference.py:244-261`
- **Symbols**: `symbol:app.services.network_security:validate_endpoint_url`, `symbol:app.services.inference:get_gpu_worker_status`, `symbol:app.services.inference:cancel_gpu_worker_request`
- **Routes**: `route:control_server:GET:/inference`, `route:control_server:GET:/api/v1/inference/gpu-worker/status`, `route:control_server:POST:/api/v1/inference/gpu-worker/cancel/{request_id}`
- **Data Models**: `inference_backends`
- **Related Findings**: `CIS-AUD-0009`, `CIS-AUD-0020`

### Description
get_gpu_worker_status() and cancel_gpu_worker_request() default to http://127.0.0.1:8091 (the exact port qc_gpu_worker/daemon.py binds to) and call validate_endpoint_url(..., allow_localhost=True), which rejects port 8091 because ALLOWED_LOCALHOST_PORTS = {8000, 8080, 8081, 11434, 50052} omits 8091!

### Intended vs. Observed Behavior
- **Intended**: The controller's GPU worker status, telemetry, backend test, and <50ms slot-cancellation APIs must allow communicating with the local qc_gpu_worker daemon on its canonical port 8091 while sanitizing path parameters and handling transport errors cleanly.
- **Observed**: 100% of calls to get_gpu_worker_status(), cancel_gpu_worker_request(), and test_inference_endpoint() against qc_gpu_worker on port 8091 fail immediately with 'Port 8091 is prohibited by collective security policy.' Additionally, cancel_gpu_worker_request() lacks try/except around safe_execute_http (causing HTTP 500 if the daemon is offline) and interpolates request_id into the URL path without regex validation.

### Root Cause
network_security.py's port allowlist was written before qc_gpu_worker standardized on port 8091, and integration tests mocked or bypassed the live HTTP bridge between app/services/inference.py and qc_gpu_worker.

### Evidence
  - app/services/network_security.py:51-52 — ALLOWED_INFERENCE_PORTS and ALLOWED_LOCALHOST_PORTS list {8000, 8080, 8081, 11434, 50052}, omitting 8091.
  - app/services/inference.py:685,700 — default worker_url = 'http://127.0.0.1:8091' calls safe_execute_http(..., allow_localhost=True).
  - Empirically reproduced in raw/verify_cis_findings.py (verify_0008_port_8091_self_block).

### Non-Destructive Reproduction Steps
  1. Call get_gpu_worker_status('http://127.0.0.1:8091') or GET /api/v1/inference/gpu-worker/status.
  2. Observe immediate failure: {'status': 'offline', 'error': 'Port 8091 is prohibited by collective security policy.'}.

### Impact
The /inference dashboard always shows the local CUDA GPU worker as offline/errored, and controller-initiated <50ms GPU cancellation is 100% non-functional.

### Recommended Remediation & Regression Risks
- **Remediation**: Add 8091 to ALLOWED_LOCALHOST_PORTS (and ALLOWED_INFERENCE_PORTS if remote LAN GPU workers use 8091), validate request_id against ^[A-Za-z0-9._-]{1,128}$ before URL construction, and wrap cancel_gpu_worker_request in try/except RequestException returning a structured offline/error dict.
- **Regression Risks**: Minimal; allows outbound inference/status calls to port 8091 alongside existing ports 8080/8081/11434.

### Recommended Tests & Acceptance Criteria
- **Recommended Tests**:
  - Integration test verifying get_gpu_worker_status and cancel_gpu_worker_request succeed against an in-process/localhost port-8091 test server and reject traversal request_id strings.
- **Acceptance Criteria**:
  - Port 8091 permitted for GPU worker calls; path-traversal request_ids rejected; offline daemon errors handled without HTTP 500.

---

## `CIS-AUD-0009` — SSRF Bypass in Inference Routing: Policy-Rejected Backends Are Persisted is_active=1 and Dispatched by send_chat_completion() Without URL Validation or IP Pinning

- **Severity**: `HIGH` | **Confidence**: `Confirmed` | **Verification**: `execution_traced_L4` | **Priority**: `P1` | **Effort**: `M`
- **Category**: `security_ssrf` | **Subsystem**: `inference_routing` | **Affected Feature**: `inference-routing-and-chat`
- **Files**: `app/routes/inference.py:55-82`, `app/services/inference.py:210-250`, `app/services/inference.py:496-619`
- **Symbols**: `symbol:app.routes.inference:add_backend`, `symbol:app.services.inference:create_backend`, `symbol:app.services.inference:test_inference_endpoint`, `symbol:app.services.inference:send_chat_completion`
- **Routes**: `route:control_server:POST:/inference/backends`, `route:control_server:POST:/chat/send`, `route:control_server:POST:/api/v1/chat/deliberate`
- **Data Models**: `inference_backends`
- **Related Findings**: `CIS-AUD-0008`, `CIS-AUD-0012`, `CIS-AUD-0033`

### Description
POST /inference/backends calls create_backend() (which unconditionally inserts endpoint_url with is_active=1 and zero URL validation) BEFORE calling test_inference_endpoint(); when test_inference_endpoint() rejects a cloud-metadata, localhost-admin, or arbitrary-port URL, the active row remains in inference_backends and send_chat_completion() dispatches raw requests.post() directly to that URL without calling validate_endpoint_url() or safe_execute_http()!

### Intended vs. Observed Behavior
- **Intended**: Backend creation and update must reject invalid/prohibited endpoint_urls before database insertion, and send_chat_completion() must validate and IP-pin every outbound inference request through safe_execute_http() to prevent both persisted bypasses and DNS-rebinding SSRF.
- **Observed**: Any URL rejected by test_inference_endpoint() (e.g., http://169.254.169.254/latest/meta-data or http://127.0.0.1:8000/admin) is still saved as an active high-priority backend and contacted via raw requests.post() on the next chat request (furthermore attaching Authorization: Bearer <api_key> and leaking response bodies/errors into inference_telemetry and chat error banners). Also test_inference_endpoint(allow_localhost=True) weakens SSRF checks even for remote backends.

### Root Cause
app/services/inference.py (#1 CIS audit gap, score 125.0) applied safe_execute_http() only inside test_inference_endpoint() while leaving create_backend(), update_backend(), and the primary send_chat_completion() execution path on raw unvalidated requests.post().

### Evidence
  - app/routes/inference.py:72-78 — calls inference_service.create_backend(...) first, then test_inference_endpoint(bid) only to choose a flash message.
  - app/services/inference.py:222-249 — create_backend inserts endpoint_url with is_active=1 and no validate_endpoint_url check.
  - app/services/inference.py:553,581 — raw requests.post(url, json=payload, headers=headers, timeout=req_timeout) with no validate_endpoint_url or IP pinning.

### Non-Destructive Reproduction Steps
  1. Submit POST /inference/backends with endpoint_url='http://127.0.0.1:9999' and priority=1.
  2. Observe the UI flash a policy warning while the backend row is persisted with is_active=1, then send a chat message and observe send_chat_completion issuing a raw POST to 127.0.0.1:9999.

### Impact
Full bypass of collective outbound inference SSRF and port restrictions, DNS-rebinding exposure, and potential Bearer api_key exfiltration.

### Recommended Remediation & Regression Risks
- **Remediation**: Validate endpoint_url via validate_endpoint_url(url, allow_localhost=is_local_backend) inside create_backend() and update_backend() (raising ValueError before SQL write), and route send_chat_completion() through safe_execute_http() with IP pinning and redirects disabled.
- **Regression Risks**: Ensure port 8091 is added to ALLOWED_LOCALHOST_PORTS first (CIS-AUD-0008) and mock-based unit tests patching requests.post in app.services.inference are updated or supported cleanly.

### Recommended Tests & Acceptance Criteria
- **Recommended Tests**:
  - Test that create_backend raises ValueError on 169.254.169.254 or prohibited ports and inserts 0 rows.
  - Test that send_chat_completion refuses to dispatch to a tampered DB row containing a prohibited IP/port.
- **Acceptance Criteria**:
  - Zero unvalidated or unpinned outbound HTTP calls in app/services/inference.py.

---

## `CIS-AUD-0010` — execute_research_checkpoint() Passes orchestration_runs.id Into research_queries.research_run_id (REFERENCES research_runs(id)), Causing 100% Silent Foreign-Key Drops of Search Audits, Sources, and Claims

- **Severity**: `HIGH` | **Confidence**: `Confirmed` | **Verification**: `behavior_reproduced_L5` | **Priority**: `P1` | **Effort**: `M`
- **Category**: `data_integrity_foreign_key_mismatch` | **Subsystem**: `research` | **Affected Feature**: `autonomous-web-research-and-citations`
- **Files**: `app/services/orchestration/research_checkpoint.py:70-76`, `app/services/orchestration/research_checkpoint.py:268-353`, `app/services/research/search.py:129-145`, `app/services/research/search.py:198-205`, `app/services/research/search.py:230-286`, `app/services/research/manager.py:171-190`, `app/services/research/verification.py:213-235`
- **Symbols**: `symbol:app.services.orchestration.research_checkpoint:evaluate_research_need`, `symbol:app.services.orchestration.research_checkpoint:execute_research_checkpoint`, `symbol:app.services.research.search:SearchManager._record_query_audit`, `symbol:app.services.research.search:SearchManager._check_and_increment_budget`
- **Routes**: `route:control_server:GET:/projects/{project_id}/research`
- **Data Models**: `research_runs`, `research_queries`, `research_results`, `research_sources`, `research_claims`, `research_budgets`, `stage_research_checkpoints`
- **Related Findings**: `CIS-AUD-0011`, `CIS-AUD-0013`, `CIS-AUD-0034`

### Description
Stage-boundary research checkpoints pass orchestration_runs.id ('run-...') as research_run_id into SearchManager.execute_multi_queries() and VerificationEngine, without creating a parent row in research_runs. Because PRAGMA foreign_keys=ON and research_queries.research_run_id / research_claims.research_run_id reference research_runs(id), SQLite rejects every INSERT with FOREIGN KEY constraint failed—which _record_query_audit() catches and swallows—while stage_research_checkpoints falsely records positive sources_retrieved_count and claims_verified_count!

### Intended vs. Observed Behavior
- **Intended**: Every research checkpoint execution must create a valid parent row in research_runs (linking back to orchestration_runs.id) so search queries, budgets, retrieved sources, and verified claims persist transactionally, and evaluate_research_need() must check actual knowledge_records columns (subject, statement, summary) without auto-promoting uncorroborated web sentences as 'supported'.
- **Observed**: 100% of stage-boundary research queries and results fail FK enforcement and vanish from research_queries/research_results; research_checkpoint.py never calls SourceRegistry.register_source() or ClaimExtractor/VerificationEngine (leaving research_sources and research_claims completely empty on /projects/{id}/research); SearchManager._check_and_increment_budget() is dead because research_budgets rows have research_run_id IS NULL; evaluate_research_need() checks non-existent keys rec.get('title') and rec.get('content') (discarding valid project knowledge); and execute_research_checkpoint auto-inserts single-sentence scrapes into knowledge_records as verification_status='supported', confidence_assessment='high'!

### Root Cause
Two subsystems (orchestration/research_checkpoint.py and services/research/*) were connected with incompatible run-ID namespaces and dictionary schemas, and _record_query_audit() swallowed sqlite3.IntegrityError with logger.warning.

### Evidence
  - app/services/orchestration/research_checkpoint.py:270 — passes research_run_id=run_id (an orchestration_runs.id) into search_mgr.execute_multi_queries.
  - app/services/research/search.py:238-285 — INSERT INTO research_queries (..., research_run_id, ...) fails FK against research_runs(id) and swallows exception.
  - app/services/orchestration/research_checkpoint.py:71,298-339 — checks rec.get('title') / rec.get('content') instead of statement/summary, and writes verification_status='supported' on raw single-source scrapes.
  - Empirically reproduced in raw/verify_cis_findings.py (verify_0010_research_checkpoint_fk_mismatch): logged 'FOREIGN KEY constraint failed' and persisted 0 rows.

### Non-Destructive Reproduction Steps
  1. Run execute_research_checkpoint() during an orchestration run or invoke SearchManager._record_query_audit() with an orchestration_runs.id.
  2. Query research_queries, research_sources, and research_claims: 0 rows exist despite stage_research_checkpoints reporting sources_retrieved_count > 0.

### Impact
Complete loss of research provenance/audit trail during autonomous orchestration, broken budget enforcement, false-positive telemetry counts, and epistemic pollution of knowledge_records with uncorroborated 'supported' web scrapes.

### Recommended Remediation & Regression Risks
- **Remediation**: Create a parent research_runs record at the start of execute_research_checkpoint() (or delegate directly to ResearchManager.execute_research_run()), fix research_budgets lookup when research_run_id is bound to project_id, fix evaluate_research_need() to inspect subject/statement/summary, and record raw single-source checkpoint extracts as verification_status='unverified' / confidence_assessment='low' after directive-injection scanning.
- **Regression Risks**: Existing tests mocking SearchManager.execute_multi_queries should verify that a real research_runs row is created when DB persistence is active.

### Recommended Tests & Acceptance Criteria
- **Recommended Tests**:
  - Integration test running execute_research_checkpoint end-to-end with PRAGMA foreign_keys=ON and asserting non-zero persisted rows in research_runs, research_queries, and research_sources without unverified 'supported' promotion.
- **Acceptance Criteria**:
  - Zero FK violations during research checkpoints; persisted row counts match stage_research_checkpoints telemetry; knowledge relevance filter reads statement/summary.

---

## `CIS-AUD-0011` — Stored XSS (and Benign Apostrophe JS Crash) in research/index.html Inline Handlers + Broken list_claims Template Schema Contract

- **Severity**: `HIGH` | **Confidence**: `Confirmed` | **Verification**: `execution_traced_L4` | **Priority**: `P0` | **Effort**: `S`
- **Category**: `security_xss_and_ui_contract` | **Subsystem**: `research` | **Affected Feature**: `autonomous-web-research-and-citations`
- **Files**: `app/templates/research/index.html:82-103`, `app/templates/research/index.html:130-165`, `app/routes/research.py:68-78`, `app/routes/research.py:124-233`, `app/services/research/verification.py:610-635`
- **Symbols**: `symbol:app.routes.research:project_research_dashboard`, `symbol:app.services.research.verification:VerificationEngine.list_claims`
- **Routes**: `route:control_server:GET:/projects/{project_id}/research`
- **Data Models**: `research_sources`, `research_claims`
- **Related Findings**: `AUD-0038`, `CIS-AUD-0010`, `CIS-AUD-0030`

### Description
app/templates/research/index.html interpolates scraped web page titles and extracted claim text directly inside single-quoted JavaScript string literals inside HTML onclick="..." attributes using Jinja |escape, which HTML-decodes &#39; back to a literal single quote BEFORE JavaScript parsing—allowing Stored XSS from any fetched web page <title>! In addition, the Claims tab reads non-existent dictionary keys and uppercase enums that never match VerificationEngine.list_claims().

### Intended vs. Observed Behavior
- **Intended**: Untrusted scraped web metadata must never be interpolated into inline JS event-handler strings (use data-* attributes + addEventListener or |tojson|forceescape), URL hrefs must restrict to http/https schemes, and template fields must match list_claims() return keys.
- **Observed**: Any scraped web page whose <title> contains an apostrophe crashes the View Extracted Text button with a JS SyntaxError, and a crafted title like "'); fetch('/api/v1/...',{method:'POST'}); //" executes arbitrary JavaScript in the authenticated operator's browser session upon clicking View! Furthermore, <a href="{{ s.original_url }}"> lacks scheme validation, and the Claims tab renders blank IDs/types, treats all supported claims as unverified gray badges ('SUPPORTED' vs 'supported'), and hides contradictions (c.contradictory_evidence vs c.contradiction_details).

### Root Cause
Jinja2 autoescaping / |escape escapes characters for HTML attribute context (&#39;), not nested JavaScript string literal context inside onclick handlers (the exact sibling class of AUD-0038 in a previously unreviewed template), paired with unverified schema assumptions between verification.py and research/index.html.

### Evidence
  - app/templates/research/index.html:99 — onclick="viewSourceContent('{{ s.source_id }}', '{{ s.title|escape }}')" and line 156 onclick="viewClaimDetails('{{ c.claim_id }}', '{{ c.claim_text|escape }}')".
  - app/templates/research/index.html:82 — <a href="{{ s.original_url }}" target="_blank"> without http/https scheme check or rel="noopener noreferrer".
  - app/services/research/verification.py:618 vs research/index.html:135-156 — list_claims returns id, category, lowercase 'supported', contradiction_details; template reads claim_id, claim_type, 'SUPPORTED', contradictory_evidence.

### Non-Destructive Reproduction Steps
  1. Store a research_sources row with title="Test'); alert(document.domain);//" and open GET /projects/{project_id}/research.
  2. Click 'View Extracted Text' on that row: the HTML parser decodes &#39; into ' and executes alert(document.domain).

### Impact
Stored XSS in operator browser session (full session CSRF token read & administrative takeover) triggered by untrusted external web content, plus broken Claims UI rendering.

### Recommended Remediation & Regression Risks
- **Remediation**: Replace inline onclick handlers in research/index.html (and observatory.html:629) with data-source-id / data-title / data-claim-id attributes bound via DOM addEventListener + textContent, enforce http:///https:// + rel='noopener noreferrer' on original_url links, and align template field names and lowercase status comparisons with VerificationEngine.list_claims().
- **Regression Risks**: None; improves security and restores broken Claims tab rendering.

### Recommended Tests & Acceptance Criteria
- **Recommended Tests**:
  - Template rendering security test asserting zero inline JS string interpolations of untrusted fields in research/index.html and verifying claim badges render for lowercase 'supported'/'contradicted' rows.
- **Acceptance Criteria**:
  - Apostrophes and XSS payloads in source titles and claims cannot break out of attributes or execute JS; Claims tab renders IDs, categories, statuses, and contradictions accurately.

---

## `CIS-AUD-0012` — Outbound Research SSRF & Credential-Leak Gaps: Playwright bypass="" Loopback Redirect Bypass, ApiSearchProvider Cross-Origin Token Leak, Unchecked Redirect Ports, and Self-Blocked SearXNGProvider

- **Severity**: `HIGH` | **Confidence**: `Confirmed` | **Verification**: `execution_traced_L4` | **Priority**: `P1` | **Effort**: `S`
- **Category**: `security_ssrf` | **Subsystem**: `research` | **Affected Feature**: `autonomous-web-research-and-citations`
- **Files**: `app/services/research/browser.py:167-209`, `app/services/research/browser_proxy.py:261-274`, `app/services/research/retrieval.py:51-94`, `app/services/research/providers/api_provider.py:48-62`, `app/services/research/providers/duckduckgo.py:59-66`, `app/services/research/providers/searxng.py:26-115`
- **Symbols**: `symbol:app.services.research.browser:BrowserRenderer.render_url`, `symbol:app.services.research.retrieval:PinningSyncBackend.connect_tcp`, `symbol:app.services.research.providers.api_provider:ApiSearchProvider.search`, `symbol:app.services.research.providers.searxng:SearXNGProvider.search`
- **Routes**: *(internal service / background path)*
- **Data Models**: `research_sources`
- **Related Findings**: `CIS-AUD-0008`, `CIS-AUD-0009`

### Description
Four outbound networking flaws exist in app/services/research/: (1) BrowserRenderer passes proxy={'server': proxy_url, 'bypass': ''} to Chromium—where empty bypass makes Chromium implicitly bypass the SSRF-filtering proxy for localhost/127.0.0.1/::1 on HTTP 302 redirects or subresource loads! (2) ApiSearchProvider calls httpx.Client(follow_redirects=True) without validate_url, leaking X-Subscription-Token across cross-origin redirects; (3) PinningSyncBackend.connect_tcp checks blocked IPs but never validates port against policy.allowed_ports on redirects; and (4) SearXNGProvider defaults to http://127.0.0.1:8080 and immediately self-blocks via ResearchSecurityPolicy.validate_url()!

### Intended vs. Observed Behavior
- **Intended**: Chromium headless rendering must force loopback traffic through BrowserPinningProxy via bypass='<-loopback>', all search providers must pin/validate targets without leaking API keys on redirects, PinningSyncBackend must enforce allowed_ports on every hop, and local admin-configured SearXNG must use an explicit localhost-safe policy.
- **Observed**: When Playwright rendering is enabled, an external page returning a 302 redirect or <iframe src='http://127.0.0.1:8000/...'> bypasses BrowserPinningProxy and reaches loopback services directly; PinningSyncBackend allows redirects to arbitrary ports (e.g., :6379, :9000) on public IPs; and SearXNGProvider always fails closed against its own default localhost URL.

### Root Cause
Chromium's undocumented default loopback proxy-bypass rule requires explicit '<-loopback>' syntax; search providers bypassed SecureFetcher; and PinningSyncBackend checked IP ranges without port policy enforcement.

### Evidence
  - app/services/research/browser.py:173 — proxy={'server': proxy_url, 'bypass': ''} omits Chromium's '<-loopback>' directive.
  - app/services/research/retrieval.py:51-94 — PinningSyncBackend.connect_tcp validates host IPs via validate_ip_address() but never checks port in self._policy.allowed_ports.
  - app/services/research/providers/api_provider.py:48-62 — raw httpx.Client(timeout=..., follow_redirects=True) with X-Subscription-Token header.
  - app/services/research/providers/searxng.py:26,64,111 — defaults to http://127.0.0.1:8080 then blocks 127.0.0.1 via self.policy.validate_url(self.base_url).

### Non-Destructive Reproduction Steps
  1. Configure BrowserRenderer and render an external URL that embeds or redirects to http://127.0.0.1:<port>: Chromium bypasses proxy_url unless bypass='<-loopback>' is set.
  2. Instantiate SearXNGProvider() with default base_url='http://127.0.0.1:8080' and call search('test'): observe immediate SSRF self-block.

### Impact
Loopback SSRF from headless browser rendering, arbitrary TCP port probing via HTTP redirects, potential search API key exfiltration, and non-functional default SearXNG integration.

### Recommended Remediation & Regression Risks
- **Remediation**: Set proxy={'server': proxy_url, 'bypass': '<-loopback>'} (plus page.route defense-in-depth blocking loopback/RFC1918 subresources) in browser.py; enforce port in self._policy.allowed_ports inside PinningSyncBackend.connect_tcp and browser_proxy.py; disable follow_redirects and validate base_url in search providers; and allow explicit admin-configured SearXNG origin via pinned localhost policy.
- **Regression Risks**: Low; only blocks unauthorized loopback redirects and non-HTTP ports while unblocking legitimate local SearXNG setups.

### Recommended Tests & Acceptance Criteria
- **Recommended Tests**:
  - Unit test asserting BrowserRenderer launches Chromium with bypass='<-loopback>' and PinningSyncBackend rejects port 6379 when allowed_ports={80, 443}.
- **Acceptance Criteria**:
  - Chromium loopback bypass closed; redirect port policy enforced at socket connect; search providers safe against redirect key leaks and self-blocking.

---

## `CIS-AUD-0013` — Citation Verification Bypassed on Grouped [1, 2] and Repeated [N] Markers, Fabricated Modulo Citations in synthesis.py, Broken record_citations Loop, and Destructive Bibliography Overwrite in repair.py

- **Severity**: `HIGH` | **Confidence**: `Confirmed` | **Verification**: `behavior_reproduced_L5` | **Priority**: `P1` | **Effort**: `M`
- **Category**: `business_logic_epistemic_integrity` | **Subsystem**: `research` | **Affected Feature**: `autonomous-web-research-and-citations`
- **Files**: `app/services/research/citations.py:211-259`, `app/services/research/citations.py:297-342`, `app/services/research/synthesis.py:1210-1225`, `app/services/research/manager.py:525-540`, `app/services/research/repair.py:154-209`
- **Symbols**: `symbol:app.services.research.citations:CitationEngine.validate_citations`, `symbol:app.services.research.citations:CitationEngine.record_citations`, `symbol:app.services.research.synthesis:ReportSynthesizer._fallback_deterministic_synthesis`, `symbol:app.services.research.repair:CitationRepairEngine.repair_report`
- **Routes**: *(internal service / background path)*
- **Data Models**: `research_citations`
- **Related Findings**: `CIS-AUD-0010`, `CIS-AUD-0034`

### Description
Four compounding defects undermine research citation truthfulness: (1) CitationEngine.validate_citations extracts markers with \[(\d+(?:\s*,\s*\d+)*)\] (accepting '[1, 2]'), but the entailment check searches for literal f'[{num}]' via report_body.find(f'[{num}]')—which returns -1 for '[1, 2]' (skipping entailment completely!) and for single '[1]' checks ONLY the first occurrence in the entire report! (2) synthesis.py fallback assigns citations round-robin via (i % len(sources)) + 1 without checking whether claim i came from that source; (3) record_citations expects claim['citation_numbers'] (a key no caller produces) so research_citations always records 0 rows; and (4) repair.py overwrites ## References with str(src) Python dict reprs when 'citation_entry' is absent!

### Intended vs. Observed Behavior
- **Intended**: Every individual sentence containing single or grouped [N, M] citation markers must undergo entailment verification against each cited source, fallback synthesis must cite only provenance-linked sources, record_citations must persist actual claim-to-source mappings, and citation repair must preserve formatted bibliography entries.
- **Observed**: Reports citing unrelated or contradictory sources with '[1, 2]' pass validate_citations with is_valid=True and 0 errors; later paragraphs reusing '[1]' for fabricated claims are never checked; deterministic fallback fabricates modulo '[N]' citations; research_citations table is permanently empty; and repair_report corrupts the References section into raw Python dictionary strings.

### Root Cause
Regex marker parsing in citations.py supported comma-grouped citations while sentence extraction used a naive string .find(f'[{num}]') lookup, and synthesis/manager/repair modules were never contract-tested together.

### Evidence
  - app/services/research/citations.py:211-235 — body.find(f'[{num}]') misses '[1, 2]' completely and checks only the first occurrence of '[1]'.
  - app/services/research/synthesis.py:1218 — src_idx = (i % len(sources)) + 1 fabricates source attribution.
  - app/services/research/citations.py:305 vs manager.py:532 — iterates claim.get('citation_numbers', []) which does not exist on research_claims rows.
  - app/services/research/repair.py:194-206 — src.get('citation_entry', str(src)) dumps raw dict reprs.
  - Empirically reproduced in raw/verify_cis_findings.py (verify_0013_grouped_citation_bypass): 'Revenue grew 450% [1, 2]' against weather/gardening sources returned is_valid=True.

### Non-Destructive Reproduction Steps
  1. Call CitationEngine().validate_citations() on markdown containing 'Fabricated claim [1, 2].' with two completely unrelated fetched sources in ## References.
  2. Observe CitationValidationReport(is_valid=True, contradicted_citations=[], insufficient_evidence_citations=[]).

### Impact
False claims and fabricated citations pass automated verification gates and enter verified research reports while the research_citations provenance table remains empty.

### Recommended Remediation & Regression Risks
- **Remediation**: Iterate every regex match span of CITATION_MARKER_RE in report_body, extract the enclosing sentence per match, and run entailment for every cited integer in that match; bind fallback synthesis claims strictly to their provenance source_ids; extract or pass resolved citation_numbers into record_citations; and format bibliography lines via CitationEngine.format_bibliography() in repair.py.
- **Regression Risks**: Reports that previously passed validation due to grouped [1, 2] markers or second-occurrence [1] hallucinations will now properly surface insufficient_evidence or contradiction flags.

### Recommended Tests & Acceptance Criteria
- **Recommended Tests**:
  - Test that 'Unsupported claim [1, 2].' fails validate_citations and that a valid first '[1]' followed by a contradicted second '[1]' fails validate_citations.
  - Test that manager -> record_citations populates research_citations rows and repair_report emits clean markdown references.
- **Acceptance Criteria**:
  - 100% of citation marker occurrences (grouped and repeated) are entailment-checked; zero modulo citation fabrication; research_citations populated.

---

## `CIS-AUD-0014` — Knowledge Vault category=../.. Path Traversal Disclosure/DoS, Symlink FTS Indexing Escape, and Unvalidated Extension/Subdirectory Writes

- **Severity**: `HIGH` | **Confidence**: `Confirmed` | **Verification**: `behavior_reproduced_L5` | **Priority**: `P1` | **Effort**: `S`
- **Category**: `security_path_traversal` | **Subsystem**: `knowledge_memory` | **Affected Feature**: `knowledge-vault-and-epistemic-memory`
- **Files**: `app/services/knowledge.py:50-54`, `app/services/knowledge.py:74-102`, `app/services/knowledge.py:137-215`, `app/routes/knowledge.py:42-51`, `app/routes/knowledge.py:314-355`
- **Symbols**: `symbol:app.services.knowledge:_safe_path`, `symbol:app.services.knowledge:list_all_notes`, `symbol:app.services.knowledge:write_note`, `symbol:app.services.knowledge:sync_index`
- **Routes**: `route:control_server:GET:/knowledge`, `route:control_server:POST:/knowledge/create`, `route:control_server:POST:/api/v1/knowledge/notes`
- **Data Models**: `knowledge_index`
- **Related Findings**: `CIS-AUD-0006`, `CIS-AUD-0016`

### Description
list_all_notes(category) joins settings.knowledge_dir / category without calling _safe_path(), allowing GET /knowledge?category=../.. to recursively rglob('*.md') anywhere on the host filesystem (leaking file titles, sizes, timestamps, and directory structure, or causing multi-minute disk-crawl DoS on category=../../..); sync_index() follows symlinks inside knowledge_dir into the FTS index; and write_note() permits creating arbitrary file extensions and nested directories inside knowledge_dir.

### Intended vs. Observed Behavior
- **Intended**: All category and relative_path arguments in knowledge.py must be confined within settings.knowledge_dir.resolve() via Path.is_relative_to(), symlinks/junctions must be skipped during indexing and reads, and vault note writes must enforce .md extensions and single-level slugified categories.
- **Observed**: Passing ?category=../outside_dir enumerates all .md files outside knowledge_dir and returns their metadata in the UI; _safe_path uses string startswith(str(base)) instead of Path.is_relative_to(base) (classic sibling-prefix bypass if data/knowledge_evil exists); and POST /api/v1/knowledge/notes accepts relative_path='sub/evil.html' without forcing a .md suffix.

### Root Cause
_safe_path() was omitted in list_all_notes(), used string prefix matching instead of Path.is_relative_to(), and write_note() lacked extension validation (whereas the web form route appended .md at the route layer but the JSON API route did not).

### Evidence
  - app/services/knowledge.py:50-54 — str(target).startswith(str(base)) instead of target.is_relative_to(base).
  - app/services/knowledge.py:76-89 — target_dir = base / category followed by target_dir.rglob('*.md') with zero _safe_path validation.
  - app/routes/knowledge.py:320-345 — api_create_note passes caller relative_path straight to write_note without .md enforcement.
  - Empirically reproduced in raw/verify_cis_findings.py (verify_0014_knowledge_category_traversal): list_all_notes(category='../outside_dir') returned outside secret_outside_note.md.

### Non-Destructive Reproduction Steps
  1. Request GET /knowledge?category=.. (or call list_all_notes(category='..')) as an authenticated user.
  2. Observe enumeration of Markdown files outside data/knowledge/.

### Impact
Host filesystem Markdown metadata disclosure, severe synchronous disk-walk DoS on the FastAPI event loop, and arbitrary file extension creation under data/knowledge/.

### Recommended Remediation & Regression Risks
- **Remediation**: Upgrade _safe_path() to use target.is_relative_to(base) and reject symlinks/reparse points; pass category through _safe_path() (or strict ^[A-Za-z0-9_-]+$ validation) in list_all_notes(); skip symlinks in sync_index(); and enforce .md extension in write_note().
- **Regression Risks**: None; valid vault categories are simple directory names under data/knowledge/.

### Recommended Tests & Acceptance Criteria
- **Recommended Tests**:
  - Test that list_all_notes(category='../..') and write_note('foo.html', ...) raise ValueError, and sibling-prefix paths (knowledge_other) are rejected by _safe_path.
- **Acceptance Criteria**:
  - Path.is_relative_to enforced across all knowledge.py operations; symlinks skipped; .md extension required.

---

## `CIS-AUD-0015` — UploadSizeLimitMiddleware Chunked-Encoding Bypass & Silent {} Fallback When Route _body() Helpers Swallow PayloadTooLargeError

- **Severity**: `HIGH` | **Confidence**: `Confirmed` | **Verification**: `execution_traced_L4` | **Priority**: `P1` | **Effort**: `S`
- **Category**: `security_dos_error_handling` | **Subsystem**: `auth_security` | **Affected Feature**: `multiformat-file-ingestion-and-comparison`
- **Files**: `app/services/upload_security.py:55-65`, `app/services/upload_security.py:225-260`, `app/routes/orchestration.py:73-78`, `app/routes/research.py:36-41`, `app/routes/files.py:98-115`, `app/routes/files.py:170-192`
- **Symbols**: `symbol:app.services.upload_security:UploadSizeLimitMiddleware.__call__`, `symbol:app.routes.orchestration:_body`, `symbol:app.routes.research:_get_json_body`
- **Routes**: `route:control_server:POST:/api/v1/files/upload`, `route:control_server:POST:/api/v1/projects/{project_id}/orchestration/runs`, `route:control_server:POST:/api/v1/projects/{project_id}/research/runs`
- **Data Models**: *(none)*
- **Related Findings**: `AUD-0019`, `CIS-AUD-0036`

### Description
When an HTTP request omits Content-Length and streams via Transfer-Encoding: chunked, UploadSizeLimitMiddleware's bounded_receive raises PayloadTooLargeError inside the downstream route handler once bytes exceed the cap. However, orchestration.py:_body() and research.py:_get_json_body() wrap await request.json() in broad 'except Exception: return {}', swallowing PayloadTooLargeError before it reaches UploadSizeLimitMiddleware! Even when caught, the middleware returns HTTP 413 without 'Connection: close', leaving unread gigabyte chunk streams poisoning keep-alive sockets, and /api/v1/files/* falls under the 10 MB DEFAULT_JSON_BODY_MAX_BYTES cap instead of the documented 26 MiB file upload cap.

### Intended vs. Observed Behavior
- **Intended**: PayloadTooLargeError must never be swallowed by route JSON parsers, HTTP 413 responses on mid-stream chunked aborts must include 'Connection: close', and /api/v1/files/upload must be included in UploadSizeLimitMiddleware's 26 MiB multipart path list.
- **Observed**: Oversized chunked JSON requests to orchestration and research endpoints silently execute with an empty {} body (triggering unintended default mutations or 200/400 responses instead of 413), and legitimate 11–25 MiB uploads to POST /api/v1/files/upload are falsely rejected at 10 MB while POST /files/upload accepts 25 MiB.

### Root Cause
PayloadTooLargeError inherits from Exception and is raised inside ASGI receive(), which runs inside route-level try/except Exception blocks around request.json(), and upload_security.py:55 listed '/files/upload' & '/work/files/upload' in MULTIPART_UPLOAD_PATHS without '/api/v1/files/upload'.

### Evidence
  - app/services/upload_security.py:55 — MULTIPART_UPLOAD_PATHS omits '/api/v1/files/upload'.
  - app/routes/orchestration.py:73-78 & app/routes/research.py:36-41 — 'try: return await r.json() except Exception: return {}' catches PayloadTooLargeError.
  - app/services/upload_security.py:253-256 — 413 JSONResponse lacks headers={'Connection': 'close'} when response_started is False during chunked streaming.

### Non-Destructive Reproduction Steps
  1. Send a chunked POST >10 MB without Content-Length to POST /api/v1/projects/{id}/orchestration/autonomy: _body() catches PayloadTooLargeError, returns {}, and executes default tier logic instead of HTTP 413!
  2. Upload a 15 MiB XLSX to POST /api/v1/files/upload: UploadSizeLimitMiddleware rejects it at 10 MB despite file_ingestion.MAX_RAW_UPLOAD_BYTES being 25 MiB.

### Impact
Silent state mutation with default parameters on truncated/oversized chunked requests, broken 10–25 MiB API file uploads, and HTTP keep-alive stream desynchronization.

### Recommended Remediation & Regression Risks
- **Remediation**: Re-raise PayloadTooLargeError (and ClientDisconnect) explicitly in all route _body() / _get_json_body() helpers (catching only json.JSONDecodeError / UnicodeDecodeError), add '/api/v1/files/upload' to MULTIPART_UPLOAD_PATHS, and add 'Connection': 'close' to 413 responses emitted after partial body reads.
- **Regression Risks**: None; restores intended 413 behavior and aligns /api/v1/files/upload with /files/upload.

### Recommended Tests & Acceptance Criteria
- **Recommended Tests**:
  - ASGI chunked-stream test sending >10 MB without Content-Length to orchestration/research routes and asserting HTTP 413 with Connection: close.
  - Test uploading a 12 MiB file to /api/v1/files/upload succeeds up to 25 MiB.
- **Acceptance Criteria**:
  - Oversized chunked requests always return HTTP 413 + Connection: close; /api/v1/files/upload supports the documented 25 MiB limit.

---

## `CIS-AUD-0016` — Private Project Knowledge Leak When project_id=None in list_knowledge_records / search_knowledge_records + Unscoped FTS LIMIT 100 Crowding Out Project Results

- **Severity**: `HIGH` | **Confidence**: `Confirmed` | **Verification**: `behavior_reproduced_L5` | **Priority**: `P1` | **Effort**: `S`
- **Category**: `authorization_data_isolation` | **Subsystem**: `knowledge_memory` | **Affected Feature**: `knowledge-vault-and-epistemic-memory`
- **Files**: `app/services/knowledge_store.py:507-525`, `app/services/knowledge_store.py:570-615`, `app/routes/knowledge.py:55-90`, `app/routes/knowledge.py:240-275`
- **Symbols**: `symbol:app.services.knowledge_store:list_knowledge_records`, `symbol:app.services.knowledge_store:search_knowledge_records`
- **Routes**: `route:control_server:GET:/knowledge`, `route:control_server:GET:/api/v1/knowledge/records`, `route:control_server:GET:/api/v1/knowledge/search`
- **Data Models**: `knowledge_records`, `knowledge_records_fts`
- **Related Findings**: `AUD-0018`, `CIS-AUD-0031`, `CIS-AUD-0040`

### Description
When project_id is None and scope is None (the default for global /knowledge and /api/v1/knowledge/records?q=...), both list_knowledge_records() and search_knowledge_records() apply NO scope filter at all—returning private unpromoted scope='project' records from every project in the database! Conversely, when project_id IS provided to search_knowledge_records(), the inner FTS query runs 'SELECT id FROM knowledge_records_fts WHERE ... LIMIT 100' globally BEFORE filtering by project_id/scope in Python, silently dropping all project matches whenever 100 records in other projects match common query terms!

### Intended vs. Observed Behavior
- **Intended**: Global/unscoped knowledge listings and searches (project_id=None) must default to scope='collective' unless an authorized admin explicitly queries a specific project they can access, and FTS SQL queries must join knowledge_records and push WHERE (scope = 'collective' OR project_id = ?) BEFORE applying LIMIT.
- **Observed**: Unpromoted project-private knowledge records (which Stage-7 governance requires human review + HMAC OperatorAuthority to promote to 'collective') are immediately exposed globally to all users and standalone chat queries whenever project_id is omitted; meanwhile project-scoped FTS searches suffer silent zero-result crowding at >100 global matches.

### Root Cause
SQL WHERE clause construction in knowledge_store.py added scope constraints only inside 'if project_id:' or 'if scope:', leaving the (project_id=None, scope=None) branch completely unconstrained, and FTS querying decoupled candidate retrieval from tenant/scope predicates.

### Evidence
  - app/services/knowledge_store.py:507-520 — list_knowledge_records omits any scope='collective' filter when both scope and project_id are None.
  - app/services/knowledge_store.py:572-607 — search_knowledge_records runs unscoped 'LIMIT 100' on knowledge_records_fts, and at lines 604-607 applies project scoping only 'if project_id:'.
  - Empirically reproduced in raw/verify_cis_findings.py (verify_0016_private_project_knowledge_leak): private scope='project' record returned in list_knowledge_records(project_id=None, scope=None).

### Non-Destructive Reproduction Steps
  1. Create a private project knowledge record with scope='project' (not promoted to collective).
  2. Call GET /api/v1/knowledge/records or list_knowledge_records(project_id=None, scope=None).
  3. Observe the unpromoted private project record returned globally.

### Impact
Bypasses Stage-7 collective promotion boundary across projects and causes silent FTS recall failures in multi-project deployments.

### Recommended Remediation & Regression Risks
- **Remediation**: When project_id is None and scope is None, default to WHERE scope = 'collective' (unless an explicit admin_all_projects=True parameter is passed by an authenticated admin audit view); rewrite search_knowledge_records() to JOIN knowledge_records kr ON kr.id = fts.id with scope/project_id predicates inside SQL before ORDER BY rank LIMIT ?.
- **Regression Risks**: Admin global audit views that intentionally inspect all project-scoped records should pass an explicit scope='project' or include_all_projects=True flag.

### Recommended Tests & Acceptance Criteria
- **Recommended Tests**:
  - Test that list_knowledge_records(project_id=None) and search_knowledge_records('term', project_id=None) exclude scope='project' records.
  - Test that search_knowledge_records('common', project_id='p_target') finds p_target's record even when 150 other projects contain 'common'.
- **Acceptance Criteria**:
  - Private project knowledge records never leak into global unscoped queries; FTS SQL pushes scope/project predicates before LIMIT.

---

## `CIS-AUD-0017` — VPSWorkerAgent.flush_offline_buffer() Permanent FIFO Queue Jam on HTTP 409/404 and Infinite Register/Unregister Self-Brick Livelock on Reassigned-Task HTTP 403

- **Severity**: `HIGH` | **Confidence**: `Confirmed` | **Verification**: `execution_traced_L4` | **Priority**: `P0` | **Effort**: `M`
- **Category**: `distributed_reliability_protocol` | **Subsystem**: `vps_agent` | **Affected Feature**: `vps-worker-agent-and-sandbox`
- **Files**: `vps_agent/agent.py:237-290`, `vps_agent/agent.py:501-510`, `app/services/worker.py:145-162`, `app/services/worker.py:243-253`, `app/services/worker.py:1793-1856`
- **Symbols**: `symbol:vps_agent.agent:VPSWorkerAgent.flush_offline_buffer`, `symbol:vps_agent.agent:VPSWorkerAgent._post`, `symbol:app.services.worker:register_worker_node`, `symbol:app.services.worker:reconcile_worker_results`
- **Routes**: `route:control_server:POST:/api/v1/workers/reconcile`, `route:control_server:POST:/api/v1/workers/tasks/{task_id}/complete`
- **Data Models**: `worker_task_leases`, `worker_auth_tokens`, `worker_nodes`
- **Related Findings**: `AUD-0034`, `CIS-AUD-0018`

### Description
Two protocol bugs brick VPSWorkerAgent after transient network partitions or lease expirations: (1) flush_offline_buffer() clears offline SQLite buffer items ONLY on HTTP 200 (either via /api/v1/workers/reconcile or per-item replay). Whenever a buffered completion hits a terminal 409 Conflict (lease expired) or 404 Not Found, flush_offline_buffer breaks out of the FIFO loop without calling mark_flushed(), permanently wedging every subsequent buffered result behind the dead head-of-line item! (2) On ANY HTTP 403—including normal task-level 403 'Task leased to another worker' after lease expiry—agent._post() deletes local worker_token.json and attempts re-registration using its already-consumed single-use enrollment token, while register_worker_node() on the controller revokes ALL existing tokens BEFORE checking enrollment authorization—permanently bricking the worker in a 401/403 loop!

### Intended vs. Observed Behavior
- **Intended**: Terminal non-retryable 409/404/403 task-lease rejections must be recorded as reconciled/discarded and popped from the offline buffer; _post() must distinguish node-authentication 401 from task-ownership 403 without wiping valid worker tokens; and register_worker_node() must never revoke existing tokens until enrollment authorization succeeds!
- **Observed**: A single expired lease in the offline buffer permanently blocks all future offline buffer flushes (directly causing standing baseline test failure test_offline_buffer_flush_reconciled_conflict_clears_queue), and a single late completion/heartbeat hitting HTTP 403 causes the worker to delete its own credentials and lock itself out permanently.

### Root Cause
Fallback per-item replay treated HTTP 4xx terminal lease conflicts identically to transient 5xx/network outages, _post() conflated HTTP 403 (authorization/ownership) with token revocation, and controller register_worker_node() ran token revocation outside enrollment verification.

### Evidence
  - vps_agent/agent.py:258-289 — flush_offline_buffer calls mark_flushed only when resp.status_code == 200; breaks on 409/404.
  - vps_agent/agent.py:501-510 — 'if resp.status_code in (401, 403): self._clear_saved_token()'.
  - app/routes/worker.py:72-95 & app/services/worker.py:145-162,243-253 — register endpoint verifies single-use enrollment token while register_worker_node revokes active worker_auth_tokens.

### Non-Destructive Reproduction Steps
  1. Enqueue a task completion in OfflineBuffer whose lease has expired on the controller (returning 409 on replay or fallback) followed by a valid heartbeat/result.
  2. Call flush_offline_buffer(): item 1 receives 409, breaks the loop, remains pending forever, and blocks item 2.

### Impact
Permanent worker offline-buffer deadlock and permanent credential self-destruction across remote VPS workers after routine network blips or slow tasks.

### Recommended Remediation & Regression Risks
- **Remediation**: Mark 404/409/410 (and task-level 403 lease-mismatch) buffered items as terminal/reconciled in flush_offline_buffer so the FIFO advances; never wipe worker_token.json on HTTP 403 (only on explicit node-auth 401 token_revoked error codes); and verify enrollment token validity in register_worker_node BEFORE revoking existing worker_auth_tokens.
- **Regression Risks**: Ensure transient 429/502/503/504 responses still preserve buffered items for retry.

### Recommended Tests & Acceptance Criteria
- **Recommended Tests**:
  - Run and pass tests/test_worker_protocol.py::test_offline_buffer_flush_reconciled_conflict_clears_queue.
  - Add test asserting HTTP 403 lease-ownership mismatch preserves worker_token.json and worker remains online.
- **Acceptance Criteria**:
  - Terminal 4xx lease conflicts clear from OfflineBuffer with audit log; task 403 never deletes worker credentials; unverified registration attempts cannot revoke existing worker tokens.

---

## `CIS-AUD-0018` — Worker Lease Protocol Races: Split-Transaction Double-Claim in lease_task_for_worker(), Inert attempt_count=1 F-10 Fencing, lease_id=None Artifact Ride-Along, and Expired-Lease Resurrection on Heartbeat

- **Severity**: `HIGH` | **Confidence**: `Confirmed` | **Verification**: `execution_traced_L4` | **Priority**: `P0` | **Effort**: `M`
- **Category**: `concurrency_distributed_leases` | **Subsystem**: `worker_leases` | **Affected Feature**: `tasks-and-worker-lease-protocol`
- **Files**: `app/services/worker.py:165-199`, `app/services/worker.py:631-645`, `app/services/worker.py:1144-1326`, `app/services/worker.py:1485-1695`, `app/routes/worker.py:36-55`, `app/routes/worker.py:730-750`
- **Symbols**: `symbol:app.services.worker:lease_task_for_worker`, `symbol:app.services.worker:record_worker_heartbeat`, `symbol:app.services.worker:complete_leased_task`, `symbol:app.services.worker:fail_leased_task`
- **Routes**: `route:control_server:POST:/api/v1/workers/lease`, `route:control_server:POST:/api/v1/workers/heartbeat`, `route:control_server:POST:/api/v1/workers/tasks/{task_id}/complete`, `route:control_server:POST:/api/v1/workers/tasks/{task_id}/fail`
- **Data Models**: `tasks`, `worker_task_leases`, `worker_executions`, `artifacts`
- **Related Findings**: `AUD-0034`, `CIS-AUD-0017`, `CIS-AUD-0037`

### Description
Four concurrency/fencing defects compromise the worker lease protocol: (1) lease_task_for_worker() selects a 'queued' candidate in one connection, closes it to run capability checks, then opens a SECOND write transaction executing 'UPDATE tasks SET status = "in_progress" WHERE id = ?' WITHOUT 'AND status = "queued"'—allowing two concurrent workers to claim the exact same task and both insert 'active' leases! (2) tasks.attempt_count defaults to 1 and is never incremented on claim or retry, rendering F-10 attempt_number fencing inert across expirations; (3) complete_leased_task(lease_id=None) accepts completions from a stale attempt by the SAME worker after its task expired and was re-leased back to that worker, and writes CAS artifacts BEFORE checking lease validity; and (4) record_worker_heartbeat() extends lease_expires_at on WHERE status='active' without checking lease_expires_at > now (and checks 'paused'/'cancelled' against tasks.status where 'paused' is not even a valid task status!).

### Intended vs. Observed Behavior
- **Intended**: Task claiming must execute an atomic compare-and-swap (BEGIN IMMEDIATE + UPDATE tasks SET status='in_progress', attempt_count=attempt_count+1 WHERE id=? AND status='queued' checking rowcount==1), completions/failures must require an explicit matching active non-expired lease_id before writing any CAS artifacts, and heartbeats must never extend already-expired leases or ignore paused projects.
- **Observed**: Two workers polling /api/v1/workers/lease concurrently can double-execute the same task; stale worker threads can attach artifacts or overwrite re-leased attempts when lease_id is omitted; expired leases not yet swept by expire_stale_leases() can resurrect themselves via heartbeat; and pausing a project fails to stop active worker heartbeats because projects.status='paused' is never joined.

### Root Cause
Capability filtering was placed between unlocked SELECT and unconditional UPDATE transactions, lease_id was left Optional for legacy compatibility, and attempt_count increment was omitted during lease creation/re-queue.

### Evidence
  - app/services/worker.py:1175-1289 — candidate SELECT closes conn, then second transaction runs UPDATE tasks SET status='in_progress' WHERE id=? without status='queued' predicate or rowcount==1 check.
  - app/services/worker.py:1278,1675 — tasks.attempt_count never incremented; attempt_number stays 1 across retries.
  - app/services/worker.py:1505-1565 — complete_leased_task allows lease_id=None fallback by worker_id and stores artifacts prior to atomic lease transition.
  - app/services/worker.py:631-645 — record_worker_heartbeat updates active leases without 'AND lease_expires_at > ?' and checks t.status IN ('cancelled', 'paused') without joining projects.status.

### Non-Destructive Reproduction Steps
  1. Have Worker A and Worker B call lease_task_for_worker() concurrently when 1 queued task exists: both read the candidate before either runs UPDATE, and both receive an active lease for the same task_id.

### Impact
Duplicate task execution, split-brain worker completions overwriting newer attempts, orphaned/unscoped CAS writes, and failure to halt workers when projects are paused.

### Recommended Remediation & Regression Risks
- **Remediation**: Perform atomic CAS inside BEGIN IMMEDIATE ('UPDATE tasks SET status="in_progress", attempt_count=COALESCE(attempt_count,0)+1 ... WHERE id=? AND status="queued"' and verify cursor.rowcount == 1, retrying next candidate if 0); require explicit matching active non-expired lease_id in complete_leased_task and fail_leased_task before persisting artifacts; add 'AND lease_expires_at > ?' and JOIN projects p checking p.status NOT IN ('paused','cancelled','archived') in record_worker_heartbeat and lease_task_for_worker.
- **Regression Risks**: Ensure worker agents and test fixtures pass lease_id on /complete and /fail (VPSWorkerAgent already receives lease_id in the lease payload; keep legacy fallback strictly for single-attempt non-expired tests if required, gated on lease_expires_at > now).

### Recommended Tests & Acceptance Criteria
- **Recommended Tests**:
  - Threaded race test launching 8 concurrent lease_task_for_worker() calls against 1 queued task and asserting exactly 1 winner and 7 None results.
  - Run and verify tests/test_worker_protocol.py expired-lease fencing tests.
- **Acceptance Criteria**:
  - Zero double-claims under concurrency; monotonically increasing attempt_number on every claim; expired leases cannot be extended or completed.

---

## `CIS-AUD-0019` — All Class B Script Tasks Fail Closed on Linux (exit_code=126) Because bounded_process.py Hardcodes WindowsJob(), Plus Worker Credential Exposure in Windows and bwrap Sandboxes

- **Severity**: `HIGH` | **Confidence**: `Confirmed` | **Verification**: `execution_traced_L4` | **Priority**: `P1` | **Effort**: `M`
- **Category**: `cross_platform_sandbox_security` | **Subsystem**: `vps_agent` | **Affected Feature**: `vps-worker-agent-and-sandbox`
- **Files**: `vps_agent/bounded_process.py:40-75`, `vps_agent/windows_job.py:25-45`, `vps_agent/executor.py:631-647`, `vps_agent/executor.py:736-750`, `vps_agent/executor.py:1080-1105`, `vps_agent/linux_sandbox.py:1-90`
- **Symbols**: `symbol:vps_agent.bounded_process:run_bounded_subprocess`, `symbol:vps_agent.windows_job:WindowsJob.__init__`, `symbol:vps_agent.executor:TaskExecutor._execute_script_task`
- **Routes**: *(internal service / background path)*
- **Data Models**: `worker_executions`
- **Related Findings**: `CIS-AUD-0002`, `CIS-AUD-0003`

### Description
Although vps_agent targets Linux VPS nodes (service/qwen-worker.service), vps_agent/bounded_process.py unconditionally instantiates WindowsJob(), which immediately raises RuntimeError('WindowsJob is only supported on Windows (nt)') on Linux—causing 100% of Class B script_execution tasks on Linux workers to fail with exit_code=126! Meanwhile, on Windows workers, subprocesses run with the worker user's full filesystem read permissions (exposing data/worker_agent/worker_token.json), and if the legacy bwrap Linux wrapper is used, '--ro-bind /etc /etc' exposes /etc/qwen-collective/worker.env in plaintext inside the sandbox!

### Intended vs. Observed Behavior
- **Intended**: bounded_process.py must select a platform-appropriate process supervisor (WindowsJob on Windows; POSIX process-group / systemd-run / bubblewrap cgroup confinement on Linux), and untrusted script tasks must never have filesystem read access to worker_token.json or /etc/qwen-collective/worker.env.
- **Observed**: Every Class B script task dispatched to a Linux VPS worker crashes in bounded_process.py with exit_code=126; on Windows or bwrap-configured nodes, task scripts can read the worker's own Bearer token (chaining directly into CIS-AUD-0002 to hijack the control server!).

### Root Cause
bounded_process.py hardcoded WindowsJob() without a POSIX/Linux branch while linux_sandbox.py's SystemdHost remained unwired ('Candidate Linux cgroup service backend; NOT wired to worker dispatch').

### Evidence
  - vps_agent/bounded_process.py:46,66 — unconditionally imports and instantiates WindowsJob().
  - vps_agent/windows_job.py:29 — 'if os.name != "nt": raise RuntimeError("WindowsJob is only supported on Windows (nt)")'.
  - scripts/qwen-sandbox-runner.py / linux bwrap config — ro-binds /etc without masking /etc/qwen-collective.

### Non-Destructive Reproduction Steps
  1. On any Linux environment (or with os.name != 'nt'), invoke TaskExecutor._execute_script_task() or run_bounded_subprocess(['echo', 'hi']).
  2. Observe immediate RuntimeError / exit_code=126 failure.

### Impact
100% broken Class B script execution on Linux VPS workers, and worker credential theft exposure from inside script tasks.

### Recommended Remediation & Regression Risks
- **Remediation**: Implement a cross-platform process supervisor in bounded_process.py (using WindowsJob on os.name == 'nt' and POSIX start_new_session=True + os.killpg / resource limits / qwen-sandbox-runner on POSIX); mask /etc/qwen-collective with --tmpfs /etc/qwen-collective in bwrap and restrict worker_token.json / worker.env ACLs to a dedicated service account distinct from the sandbox task UID.
- **Regression Risks**: Verify timeout and process-tree kill behavior on both Windows (Job Object) and Linux (process group / cgroup kill).

### Recommended Tests & Acceptance Criteria
- **Recommended Tests**:
  - Platform-branched unit tests verifying run_bounded_subprocess executes and kills child process trees cleanly when os.name == 'posix' as well as 'nt'.
- **Acceptance Criteria**:
  - Class B bounded subprocesses execute cleanly on Linux and Windows with tree-kill enforcement and zero credential file readability inside sandboxes.

---

## `CIS-AUD-0020` — qc_gpu_worker Concurrency & Tenant-Isolation Defects: Missing Busy-Slot Reservation in RadixSlotRouter, Unsynchronized Model Switch Poisoning, /api/generate Tenant Bypass, and Spoofed 45ms Cancellation Latency

- **Severity**: `HIGH` | **Confidence**: `Confirmed` | **Verification**: `execution_traced_L4` | **Priority**: `P1` | **Effort**: `M`
- **Category**: `concurrency_and_tenant_isolation` | **Subsystem**: `qc_gpu_worker` | **Affected Feature**: `local-cuda-gpu-worker`
- **Files**: `qc_gpu_worker/radix_slot_router.py:39-47`, `qc_gpu_worker/radix_slot_router.py:191-299`, `qc_gpu_worker/daemon.py:163-264`, `qc_gpu_worker/daemon.py:315-346`, `qc_gpu_worker/daemon.py:417-576`, `qc_gpu_worker/daemon.py:697-718`
- **Symbols**: `symbol:qc_gpu_worker.radix_slot_router:RadixSlotRouter.route_and_commit`, `symbol:qc_gpu_worker.daemon:create_gpu_worker_app`, `symbol:qc_gpu_worker.daemon:ActiveRequestState.mark_stopped`
- **Routes**: `route:qc_gpu_worker:POST:/v1/chat/completions`, `route:qc_gpu_worker:POST:/api/chat`, `route:qc_gpu_worker:POST:/api/generate`, `route:qc_gpu_worker:POST:/v1/models/switch`, `route:qc_gpu_worker:POST:/v1/requests/{request_id}/cancel`
- **Data Models**: *(none)*
- **Related Findings**: `CIS-AUD-0008`, `CIS-AUD-0025`

### Description
Four serious defects exist in qc_gpu_worker: (1) HardwareSlotState has no in_use/active_request_id flag—under concurrent load (parallel_slots=2), two cold requests both pick slot 0 (leaving slot 1 idle), and a Tenant B request evicts Tenant A's slot and sends POST /slots/0?action=erase to llama-server.exe WHILE Tenant A is actively streaming on slot 0! (2) POST /v1/models/switch kills llama-server.exe and replaces state.router without acquiring _slot_Semaphore or draining active streams, and updates the NEW router if in-flight requests error out; (3) /api/generate hardcodes tenant_id='default_tenant' (ignoring payload.get('tenant_id')), allowing cross-tenant KV prefix matching; and (4) /v1/requests/{id}/cancel fires slot erase asynchronously and returns cancel_to_stop_ms BEFORE streaming stops, while ActiveRequestState.mark_stopped() fabricates 45.0 ms whenever cancel_requested_mono is None!

### Intended vs. Observed Behavior
- **Intended**: RadixSlotRouter must track in-flight busy slots (never evicting or erasing an actively generating slot and spreading concurrent requests across free slots), model switches must drain/fence active slots first, /api/generate must bind caller tenant_id, and cancellation telemetry must measure real stream termination latency without hardcoded 45ms fabrication.
- **Observed**: Concurrent requests collide on slot 0 or erase each other's active CUDA KV cache mid-generation; model switching mid-request crashes active streams and corrupts the new model's slot table; /api/generate shares 'default_tenant' KV prefixes across callers; and cancellation benchmarks always report <50ms even before llama-server stops generating tokens (plus daemon.py:319 silently falls back from /tokenize failure to UTF-8 byte integers, corrupting Radix token prefixes).

### Root Cause
RadixSlotRouter modeled slot selection as an atomic synchronous commit without separating acquire_slot() / release_slot() across the asynchronous streaming lifetime of llama-server generation.

### Evidence
  - qc_gpu_worker/radix_slot_router.py:39-47,234-289 — HardwareSlotState lacks busy/in_use state; route_and_commit mutates slot ownership immediately without checking active streams.
  - qc_gpu_worker/daemon.py:553 — tenant_id = 'default_tenant' hardcoded in /api/generate (vs payload.get('tenant_id') in /v1/chat/completions and /api/chat).
  - qc_gpu_worker/daemon.py:697-718 — /v1/models/switch terminates backend without draining _slot_Semaphore.
  - qc_gpu_worker/daemon.py:183-196,650-685 — mark_stopped() defaults to 45.0ms fallback and cancel endpoint returns before stream closes.

### Non-Destructive Reproduction Steps
  1. Launch 2 concurrent streaming requests to /v1/chat/completions with different tenant_ids when parallel_slots=1 or when both target slot 0: request 2 erases slot 0 mid-stream.
  2. Send POST /api/generate with {'tenant_id': 'tenant_a', ...} and inspect routed namespace: uses 'default_tenant'.

### Impact
Mid-stream KV corruption and generation failures under concurrent GPU requests, cross-tenant KV reuse on /api/generate, broken model hot-switching, and falsified <50ms cancellation SLA metrics.

### Recommended Remediation & Regression Risks
- **Remediation**: Split slot routing into acquire_slot() (marking slot in_use=True and skipping busy slots during eviction) and release_slot() inside a try/finally around the streaming generator; drain all _slot_Semaphore permits via an RW-lock before /v1/models/switch; extract tenant_id consistently in /api/generate; fail closed instead of falling back to UTF-8 byte IDs when /tokenize fails; and await actual stream-stop confirmation before computing real cancel_to_stop_ms.
- **Regression Risks**: Ensure release_slot() executes reliably on client disconnect (GeneratorExit / asyncio.CancelledError) so slots never leak in in_use=True state.

### Recommended Tests & Acceptance Criteria
- **Recommended Tests**:
  - Concurrent asyncio test dispatching 2 parallel requests on parallel_slots=2 and asserting distinct physical slot_ids (0 and 1) and zero mid-stream /slots/{id}?action=erase calls on busy slots.
  - Test that /api/generate isolates KV cache hits between tenant_a and tenant_b.
- **Acceptance Criteria**:
  - Busy GPU slots are never double-assigned or erased mid-stream; /api/generate honors tenant_id; model switch drains active slots; cancellation latency reflects true stream termination.

---

## `CIS-AUD-0021` — Concurrent Orchestrator Tick, Work-Mode Advance, and Software Studio Apply Races Corrupt Active Worker Task Attempts and Overwrite Pre-Write Rollback Snapshots

- **Severity**: `HIGH` | **Confidence**: `Confirmed` | **Verification**: `execution_traced_L4` | **Priority**: `P1` | **Effort**: `M`
- **Category**: `concurrency_state_machine_races` | **Subsystem**: `orchestration` | **Affected Feature**: `autonomous-project-orchestrator`
- **Files**: `app/services/orchestration/engine.py:377-422`, `app/services/orchestration/engine.py:747-804`, `app/services/orchestration/engine.py:1370-1395`, `app/routes/orchestration.py:245-260`, `app/routes/orchestration.py:395-412`, `app/services/orchestration/work_mode.py:1042-1179`, `app/services/orchestration/work_mode.py:1455-1479`, `app/services/orchestration/software_studio.py:1559-1605`
- **Symbols**: `symbol:app.services.orchestration.engine:OrchestrationEngine.tick`, `symbol:app.services.orchestration.engine:OrchestrationEngine._fail`, `symbol:app.services.orchestration.work_mode:advance_work_session`, `symbol:app.services.orchestration.software_studio:apply_studio_run_to_workspace`
- **Routes**: `route:control_server:POST:/api/v1/projects/{project_id}/orchestration/tick`, `route:control_server:POST:/api/v1/projects/{project_id}/orchestration/step`, `route:control_server:POST:/api/v1/work/sessions/{session_id}/advance`, `route:control_server:POST:/api/v1/studio/runs/{run_id}/apply`
- **Data Models**: `orchestration_task_attempts`, `tasks`, `work_sessions`, `software_studio_snapshots`
- **Related Findings**: `CIS-AUD-0018`, `CIS-AUD-0023`

### Description
Three state-machine concurrency and rollback-atomicity bugs exist across orchestration, Work Mode, and Software Studio: (1) manual /tick and /step HTTP endpoints call engine.tick() directly without acquiring BackgroundScheduler._lock, and engine._dispatch_one() lacks an atomic CAS transitioning orchestration_task_attempts from 'pending'->'running'; worse, engine._fail() unconditionally overwrites tasks.status='failed' even when an active worker lease is currently executing a sibling attempt! (2) work_mode.advance_work_session() has no per-session execution lock or 'pending'->'executing' CAS—two concurrent advance calls execute the exact same step twice, and the second call's snapshot overwrites the original pre-write rollback baseline! (3) software_studio.apply_studio_run_to_workspace() deletes existing software_studio_snapshots BEFORE looping over files without rolling back earlier written files on mid-loop I/O error—so retrying apply destroys the pre-mutation snapshot forever!

### Intended vs. Observed Behavior
- **Intended**: Orchestrator ticks and Work Mode session advances must serialize per run/session via atomic DB compare-and-swap transitions ('pending'->'running' with rowcount==1), _fail() must respect active worker leases, and multi-file workspace mutations must capture an immutable pre-apply snapshot once and auto-rollback partial writes on error.
- **Observed**: Background 3s scheduler ticks race with HTTP /step or /tick calls to double-dispatch tasks; Work Mode double-clicks execute side-effecting writes/commands twice and corrupt rollback snapshots; and a partial Studio apply error followed by retry permanently erases the original file backups.

### Root Cause
Read-check-execute patterns read DB status in one short connection, executed heavy inference/subprocess/filesystem I/O outside any lock or 'in_progress' claim state, and updated status afterward.

### Evidence
  - app/routes/orchestration.py:247,399 — invokes engine.tick(project_id) directly, bypassing BackgroundScheduler._lock.
  - app/services/orchestration/engine.py:747-804,1378 — dispatches attempt without CAS claim; _fail updates tasks.status='failed' unconditionally.
  - app/services/orchestration/work_mode.py:1042-1179,1455-1479 — advance_work_session selects next pending node without claiming 'running' first.
  - app/services/orchestration/software_studio.py:1559-1605 — DELETE FROM software_studio_snapshots WHERE studio_run_id = ? runs prior to non-atomic multi-file write loop.

### Non-Destructive Reproduction Steps
  1. Invoke POST /api/v1/work/sessions/{id}/advance concurrently in two threads on a workspace_write_file step: both threads read status='pending', both execute the write, and thread 2 overwrites thread 1's pre-write backup.

### Impact
Duplicate task/command execution, corrupted active worker tasks, and permanent loss of workspace rollback capability.

### Recommended Remediation & Regression Risks
- **Remediation**: Add atomic BEGIN IMMEDIATE 'UPDATE ... SET status="running" WHERE id=? AND status="pending"' (checking rowcount==1) in engine._dispatch_one and work_mode.advance_work_session; route manual /tick and /step through scheduler per-project lock; preserve initial software_studio_snapshots (INSERT OR IGNORE) and automatically restore already-written files in an except block during apply_studio_run_to_workspace.
- **Regression Risks**: Ensure crashed 'running' Work Mode steps have a deterministic timeout/recovery transition on startup.

### Recommended Tests & Acceptance Criteria
- **Recommended Tests**:
  - Concurrent thread test calling advance_work_session twice in parallel and asserting single execution + HTTP 409/no-op on the second caller.
  - Fault-injection test simulating mid-bundle write error in apply_studio_run_to_workspace and verifying automatic rollback + preserved snapshot on retry.
- **Acceptance Criteria**:
  - Zero duplicate step execution under concurrent /tick or /advance; Studio multi-file apply is all-or-nothing with immutable pre-apply snapshots.

---

## `CIS-AUD-0022` — Deterministic Cross-Module Contract Crashes in Working Memory Truncation Guard, Protected Verifier JSON Holdout Unpack & Multi-File unittest Counting, and Work Mode Deliverable Registration

- **Severity**: `HIGH` | **Confidence**: `Confirmed` | **Verification**: `behavior_reproduced_L5` | **Priority**: `P0` | **Effort**: `S`
- **Category**: `runtime_crash_contract_mismatch` | **Subsystem**: `orchestration` | **Affected Feature**: `autonomous-project-orchestrator`
- **Files**: `app/services/orchestration/deliberate_loop.py:218-245`, `app/services/orchestration/working_memory.py:1674-1686`, `app/services/orchestration/protected_repo_verifier.py:835-845`, `app/services/orchestration/protected_repo_verifier.py:889-917`, `app/services/orchestration/protected_repo_verifier.py:1025-1054`, `app/services/orchestration/work_mode.py:1656-1668`, `app/services/deliverables.py:42-65`
- **Symbols**: `symbol:app.services.orchestration.working_memory:execute_checkpointed_work_boundary`, `symbol:app.services.orchestration.deliberate_loop:detect_generation_truncation`, `symbol:app.services.orchestration.protected_repo_verifier:verify_repository_public_suite_protected`, `symbol:app.services.orchestration.protected_repo_verifier:load_protected_holdout_suite`, `symbol:app.services.orchestration.work_mode:_execute_synthesize_deliverable_step`, `symbol:app.services.deliverables:create_deliverable`
- **Routes**: *(internal service / background path)*
- **Data Models**: `deliverables`
- **Related Findings**: `CIS-AUD-0021`, `CIS-AUD-0023`

### Description
CIS cross-module call-edge verification exposed four 100%-deterministic signature/return-shape crashes across orchestration boundaries: (1) working_memory.execute_checkpointed_work_boundary() calls detect_generation_truncation(..., expect_json=...) and reads trunc_check['reasons'], whereas deliberate_loop.detect_generation_truncation takes expected_format: str = 'json' and returns {'truncated': bool, 'reason': str}—guaranteeing TypeError followed by KeyError! (2) protected_repo_verifier.py:839 unpacks 3 values ('testdoc, req_ids, _ = load_protected_holdout_suite(...)') from a function that returns a 2-tuple—guaranteeing ValueError on every JSON public suite! (3) protected_repo_verifier.py:907,1045 compares observations[0]['tests_ran'] (only the FIRST test file's count N1) against expected_total (N1 + N2 + ... across all test files), failing 100% of multi-file unittest suites! (4) work_mode.py:1658 calls deliverables.create_deliverable(title=..., content_summary=...) inside 'except Exception: pass', whereas create_deliverable takes (project_id, name, description=...)—silently failing 100% of Work Mode project deliverable registrations!

### Intended vs. Observed Behavior
- **Intended**: Cross-module caller and callee signatures, return tuple arities, dictionary keys, and multi-file test observation aggregations must match and fail loudly in unit tests rather than crashing at runtime or failing silently inside broad except blocks.
- **Observed**: Enabling check_truncation in execute_checkpointed_work_boundary crashes immediately with TypeError; verifying any repository using a JSON I/O public test suite crashes with ValueError: not enough values to unpack (expected 3, got 2); any repository with >=2 unittest files fails public/holdout count verification; and Work Mode synthesize_verified_deliverable never registers rows in the project deliverables table.

### Root Cause
Callee signatures were refactored (expected_format, 2-tuple return, name/description parameters) without updating cross-module callers, and broad try/except or single-file test fixtures hid the mismatches.

### Evidence
  - app/services/orchestration/working_memory.py:1676-1683 vs deliberate_loop.py:220 — expect_json + ['reasons'] vs expected_format + ['reason'].
  - app/services/orchestration/protected_repo_verifier.py:839 vs 432 — 3-tuple unpack on 2-tuple return.
  - app/services/orchestration/protected_repo_verifier.py:889-917,1025-1054 — checks observations[0] instead of summing observations across all discovered unittest files.
  - app/services/orchestration/work_mode.py:1658-1664 vs app/services/deliverables.py:42 — title/content_summary kwargs raise TypeError inside except Exception.
  - Empirically reproduced in raw/verify_cis_findings.py (verify_0022_cross_module_signature_crashes).

### Non-Destructive Reproduction Steps
  1. Run raw/verify_cis_findings.py (verify_0022_cross_module_signature_crashes) to trigger both TypeErrors and confirm the 2-tuple vs 3-tuple unpack ValueError.

### Impact
Guaranteed runtime crashes on checkpoint truncation verification and JSON public suites, 100% false-failure on multi-file unittest repositories, and 100% silent loss of Work Mode project deliverable records.

### Recommended Remediation & Regression Risks
- **Remediation**: Pass expected_format=('json' if expect_json else 'text') and read trunc_check.get('reason') in working_memory.py:1676-1683; unpack 2-tuple 'testdoc, req_ids = load_protected_holdout_suite(...)' at protected_repo_verifier.py:839 and sum tests_ran/passed across all observations; and pass name=..., description=... (logging exceptions instead of silent pass) in work_mode.py:1658.
- **Regression Risks**: None; fixes broken dead-on-arrival call sites.

### Recommended Tests & Acceptance Criteria
- **Recommended Tests**:
  - Direct unit tests exercising execute_checkpointed_work_boundary(check_truncation=True), verify_repository_public_suite_protected on a JSON suite and a 2-file unittest repo, and Work Mode deliverable synthesis linked to a project.
- **Acceptance Criteria**:
  - All 4 cross-module contracts execute cleanly with zero TypeError, KeyError, ValueError, or swallowed exceptions.

---

## `CIS-AUD-0023` — Orchestration Runs Permanently Stuck in Infinite 3s EVALUATING Tick Loop and Non-Atomic store_revision Supersession in edit_plan()

- **Severity**: `HIGH` | **Confidence**: `Confirmed` | **Verification**: `execution_traced_L4` | **Priority**: `P1` | **Effort**: `S`
- **Category**: `state_machine_livelock_and_atomicity` | **Subsystem**: `orchestration` | **Affected Feature**: `autonomous-project-orchestrator`
- **Files**: `app/services/orchestration/engine.py:1480-1565`, `app/services/orchestration/engine.py:1690-1715`, `app/services/orchestration/planner.py:510-530`, `app/services/orchestration/planner.py:1150-1168`, `app/services/orchestration/planner.py:1395-1418`
- **Symbols**: `symbol:app.services.orchestration.engine:OrchestrationEngine._evaluate_deliverables`, `symbol:app.services.orchestration.planner:store_revision`, `symbol:app.services.orchestration.planner:edit_plan`
- **Routes**: `route:control_server:PUT:/api/v1/projects/{project_id}/orchestration/plan`
- **Data Models**: `orchestration_runs`, `orchestration_plan_revisions`, `orchestration_events`
- **Related Findings**: `CIS-AUD-0021`, `CIS-AUD-0035`

### Description
When _evaluate_deliverables() encounters non-passing deliverables in an EVALUATING orchestration run after replan_count >= max_replans (or when autonomy_tier < 2 disallows automatic replanning), it logs an event and returns without transitioning the run out of EVALUATING (neither to AWAITING_APPROVAL, NEEDS_REPLAN, nor BLOCKED/FAILED). BackgroundScheduler then re-evaluates the exact same failing deliverables every 3 seconds forever, flooding orchestration_events and inference/DB I/O! Additionally, planner.edit_plan() calls store_revision() (which commits and marks all previous plan revisions 'superseded') BEFORE validating/materializing tasks—if downstream validation fails, the run is left with zero active plan revisions!

### Intended vs. Observed Behavior
- **Intended**: Exhausted or approval-gated evaluation failures must transition the orchestration run deterministically to a quiescent terminal or human-gate state (AWAITING_APPROVAL or FAILED/BLOCKED), and plan revision supersession + task graph replacement must execute inside a single atomic transaction.
- **Observed**: Runs failing evaluation at max_replans spin in EVALUATING indefinitely on every 3-second scheduler tick, appending unbounded rows to orchestration_events; failed edit_plan() calls corrupt plan revision state.

### Root Cause
Missing else/terminal state transition in _evaluate_deliverables() when replanning is exhausted or gated, and separate auto-committing transactions in store_revision() vs edit_plan().

### Evidence
  - app/services/orchestration/engine.py:1548-1561,1695-1710 — returns from _evaluate_deliverables leaving run['status'] == 'evaluating' when replan cannot proceed.
  - app/services/orchestration/planner.py:1155-1164,1400-1413 — store_revision commits UPDATE orchestration_plan_revisions SET status='superseded' prior to task validation.

### Non-Destructive Reproduction Steps
  1. Advance an orchestration run with a failing deliverable check and max_replans=0 into EVALUATING, then call engine.tick(project_id) three times: run remains in EVALUATING and emits duplicate evaluation failure events on every tick.

### Impact
Infinite background CPU/SQLite/event-log bloat livelock and unrecoverable plan-revision corruption on edit errors.

### Recommended Remediation & Regression Risks
- **Remediation**: Transition runs in _evaluate_deliverables() to AWAITING_APPROVAL (when human intervention/replan approval is required) or FAILED/BLOCKED (when max_replans is exhausted); thread an explicit conn/db_transaction() across store_revision() and task replacement in edit_plan().
- **Regression Risks**: Verify UI controls in orchestrator.js allow operators to trigger manual replan or retry from BLOCKED / AWAITING_APPROVAL.

### Recommended Tests & Acceptance Criteria
- **Recommended Tests**:
  - State-machine test asserting a failing EVALUATING run with max_replans=0 transitions out of EVALUATING in 1 tick and subsequent ticks are no-ops.
  - Transactional rollback test asserting a failing edit_plan() leaves the prior active plan revision intact.
- **Acceptance Criteria**:
  - Zero infinite EVALUATING tick loops; edit_plan() is atomic on failure.

---

## `CIS-AUD-0024` — backup.py Production Restore Accepts Non-Admin Session Tokens, CLI restore --allow-production-overwrite Is 100% Broken, and SnapshotCoordination.write_barrier Has Zero Callers

- **Severity**: `HIGH` | **Confidence**: `Confirmed` | **Verification**: `execution_traced_L4` | **Priority**: `P1` | **Effort**: `S`
- **Category**: `authorization_and_operational_recovery` | **Subsystem**: `core_control_server` | **Affected Feature**: `operator-dashboard-settings-and-backups`
- **Files**: `app/services/backup.py:101-129`, `app/services/backup.py:315-345`, `app/services/backup.py:866-880`, `app/services/backup.py:1124-1167`
- **Symbols**: `symbol:app.services.backup:restore_backup`, `symbol:app.services.backup:SnapshotCoordination.write_barrier`, `symbol:app.services.backup:main`
- **Routes**: *(internal service / background path)*
- **Data Models**: `users`
- **Related Findings**: `CIS-AUD-0005`, `CIS-AUD-0039`

### Description
Three governance and operational bugs affect backup/restore: (1) restore_backup()'s production overwrite guard verifies session_token via verify_session_token(session_token), which returns any logged-in username without checking role == 'admin' in the users table! (2) Conversely, the documented CLI entrypoint 'python -m app.services.backup restore --allow-production-overwrite' accepts --operator-id on argparse but offers NO --session-token or authority flag and passes session_token=None, operator_authority=None—causing 100% of production CLI restores to fail closed with PermissionError! (3) SnapshotCoordination.write_barrier() (lines 101-129, designed to pause writes during backup/restore) has ZERO callers anywhere in the repository!

### Intended vs. Observed Behavior
- **Intended**: Production restore authorization must verify admin role for session tokens AND provide a working authenticated CLI flow (e.g. local admin password / HMAC authority verification when the web server is stopped for restore), while enforcing an exclusive offline/lock check so restore never runs concurrently with an active uvicorn server.
- **Observed**: Any non-admin user session token passes restore_backup's production guard programmatically, while legitimate operators running the CLI during an outage cannot pass --allow-production-overwrite at all.

### Root Cause
CLI argument wiring was not updated when session_token/operator_authority enforcement was added to restore_backup(), verify_session_token() only decodes the signed username cookie, and SnapshotCoordination was scaffolded without wiring.

### Evidence
  - app/services/backup.py:866-880 — verify_session_token(session_token) checks cookie HMAC signature only, never users.role == 'admin'.
  - app/services/backup.py:1124-1167 — CLI parser lacks --session-token / --admin-password / authority generation for restore --allow-production-overwrite.
  - CIS callers query on SnapshotCoordination.write_barrier — 0 callers across entire repository.

### Non-Destructive Reproduction Steps
  1. Invoke 'python -m app.services.backup restore <archive> --target-dir <prod_data_dir> --allow-production-overwrite': observe guaranteed PermissionError because CLI cannot supply session_token or operator_authority.

### Impact
Broken production disaster-recovery CLI during real outages, role-check gap on programmatic restores, and uncoordinated live restores.

### Recommended Remediation & Regression Risks
- **Remediation**: Verify role == 'admin' against the users table when authorizing restore via session_token; add local admin credential / OperatorAuthority verification to the backup.py CLI for offline disaster recovery; and acquire an exclusive lockfile (or verify no active controller PID holds qwen_collective.db) before restore_backup mutates target_data_dir.
- **Regression Risks**: Update backup unit tests that pass non-admin synthetic session tokens to create an admin user fixture.

### Recommended Tests & Acceptance Criteria
- **Recommended Tests**:
  - Test that a non-admin user's valid session_token is rejected with PermissionError on production restore.
  - CLI subprocess test verifying 'python -m app.services.backup restore --allow-production-overwrite' succeeds with valid admin authorization.
- **Acceptance Criteria**:
  - Admin role strictly required; CLI production restore functional offline; exclusive lock prevents restoring over a live server.

---

## `CIS-AUD-0025` — PagedKVStore Disk-Quota Eviction Crashes Prefix Matches With ValueError, remove_branch Deletes Shared Ancestors, and PyTorchPagedKVAdapter Writes Fake ASCII Placeholders Bypassing RAM Quotas

- **Severity**: `HIGH` | **Confidence**: `Confirmed` | **Verification**: `behavior_reproduced_L5` | **Priority**: `P1` | **Effort**: `M`
- **Category**: `runtime_crash_and_prototype_disconnect` | **Subsystem**: `paged_kv` | **Affected Feature**: `paged-kv-and-pipeline-parallel`
- **Files**: `app/services/paged_kv/store.py:125-140`, `app/services/paged_kv/store.py:217-235`, `app/services/paged_kv/manager.py:111-175`, `app/services/paged_kv/manager.py:198-207`, `app/services/paged_kv/hasher.py:467-491`, `app/services/paged_kv/pytorch_adapter.py:54-65`, `app/services/paged_kv/pytorch_adapter.py:186-278`, `app/services/paged_kv/page_table.py:255-259`
- **Symbols**: `symbol:app.services.paged_kv.store:PagedKVStore._enforce_disk_quota`, `symbol:app.services.paged_kv.manager:PagedKVManager.ingest_prompt`, `symbol:app.services.paged_kv.hasher:PrefixRadixTree.remove_branch`, `symbol:app.services.paged_kv.pytorch_adapter:PyTorchPagedKVAdapter`
- **Routes**: `route:control_server:GET:/api/v1/inference/paged-kv/metrics`
- **Data Models**: `kv_cache_pages`
- **Related Findings**: `CIS-AUD-0020`, `CIS-AUD-0026`

### Description
Deep review of app/services/paged_kv/ uncovered three severe bugs plus architectural disconnection: (1) PagedKVStore._enforce_disk_quota() unlinks cold .kvbin files from disk without removing their block hashes from PagedKVManager.radix_tree (and evicts by sorted filename instead of LRU while ignoring ref_count > 0!); on the very next prompt sharing that prefix, radix_tree.match_prefix() reports a hit, store.read_page() returns None, and ingest_prompt() crashes with ValueError('Missing stored page for matched radix block ...')! (2) PrefixRadixTree.remove_branch() prunes parent nodes without checking if sibling branches still depend on those shared prefix blocks; and (3) PyTorchPagedKVAdapter (100% unwired in production) lets manager.ingest_prompt write fake ASCII b'TENSOR:...' strings into PagedKVStore while keeping real torch.Tensor slices in an unbounded dict self._ram_tensors (bypassing RAM byte quotas and crashing torch.load if restore_from_disk is ever hit!).

### Intended vs. Observed Behavior
- **Intended**: Evicting a block from PagedKVStore must skip pinned ref_count > 0 blocks, use true LRU ordering, and prune evicted block hashes (and descendants) from PrefixRadixTree (or treat missing disk pages as clean cache misses truncating matched_blocks rather than raising ValueError); remove_branch must preserve nodes with remaining children.
- **Observed**: Once disk cache fills (e.g., 512 MB in qc_gpu_worker's RadixSlotRouter or controller sidecar), subsequent matching prompts crash with unhandled ValueError!

### Root Cause
PagedKVStore and PrefixRadixTree maintain uncoordinated state without an eviction callback, and ingest_prompt treated a missing backing file on a radix hit as a fatal exception rather than a truncated prefix match.

### Evidence
  - app/services/paged_kv/store.py:217-235 — _enforce_disk_quota iterates sorted(self.storage_dir.glob('*.kvbin')) and unlinks files with no ref_count check and no radix_tree callback.
  - app/services/paged_kv/manager.py:155-160 — raises ValueError('Missing stored page for matched radix block ...') when read_page returns None.
  - app/services/paged_kv/hasher.py:474-490 — _prune deletes ancestor nodes even when len(node.children) > 0 after popping one child.
  - Empirically reproduced in raw/verify_cis_findings.py (verify_0025_paged_kv_disk_eviction_crash).

### Non-Destructive Reproduction Steps
  1. Instantiate PagedKVManager with a small max_disk_bytes, ingest and release seq-1, ingest seq-2 to trigger disk eviction of seq-1's page, then ingest seq-3 with seq-1's prefix: crashes with ValueError.

### Impact
Guaranteed crash of RadixSlotRouter / PagedKVManager once disk cache quota is reached in long-running GPU worker or controller processes.

### Recommended Remediation & Regression Risks
- **Remediation**: Skip blocks with ref_count > 0 and order disk eviction by mtime/LRU in _enforce_disk_quota; notify PrefixRadixTree on disk eviction AND gracefully truncate matched_blocks at the first missing page in ingest_prompt() instead of crashing; fix PrefixRadixTree.remove_branch() to stop pruning upward once a node still has other children.
- **Regression Risks**: Update any unit test expecting ValueError on manually deleted .kvbin files if graceful cache-miss truncation is chosen (or keep integrity error only on HMAC tamper while gracefully handling clean LRU eviction via callback pruning).

### Recommended Tests & Acceptance Criteria
- **Recommended Tests**:
  - Stress test ingesting 200 distinct sequences exceeding max_ram_bytes and max_disk_bytes, then re-ingesting earlier prefixes and asserting 0 ValueErrors.
- **Acceptance Criteria**:
  - Disk quota eviction never desynchronizes PrefixRadixTree or crashes subsequent prefix matches; shared radix ancestors survive sibling branch removal.

---

## `CIS-AUD-0026` — pipeline_parallel SQL Schema Crash ('no such column: id' Silently Swallowed), Non-Existent stage1_worker.py CLI Instructions, Hardcoded Default HMAC Key, Unsigned Egress, and Accept-Loop Slowloris DoS

- **Severity**: `HIGH` | **Confidence**: `Confirmed` | **Verification**: `behavior_reproduced_L5` | **Priority**: `P2` | **Effort**: `M`
- **Category**: `schema_mismatch_and_disconnected_feature` | **Subsystem**: `pipeline_parallel` | **Affected Feature**: `paged-kv-and-pipeline-parallel`
- **Files**: `app/services/pipeline_parallel/topology.py:150-189`, `app/migrations.py:2220-2233`, `app/services/inference.py:356-361`, `app/services/pipeline_parallel/stage1_server.py:27-35`, `app/services/pipeline_parallel/stage1_server.py:131-234`, `app/services/pipeline_parallel/activation_protocol.py:89-107`, `app/services/pipeline_parallel/pytorch_split_engine.py:100-145`
- **Symbols**: `symbol:app.services.pipeline_parallel.topology:get_active_pipeline_topologies`, `symbol:app.services.inference:generate_distributed_launch_command`, `symbol:app.services.pipeline_parallel.stage1_server:Stage1SocketServer`, `symbol:app.services.pipeline_parallel.activation_protocol:ActivationProtocol.encode_frame`
- **Routes**: `route:control_server:GET:/api/v1/inference/pipeline/stages`, `route:control_server:GET:/inference/pipeline/widget`
- **Data Models**: `pipeline_cluster_stages`
- **Related Findings**: `CIS-AUD-0025`

### Description
The pipeline_parallel subsystem is 100% disconnected from live inference and fails on its own SQL schema: (1) get_active_pipeline_topologies() queries 'SELECT id, ..., total_stages, ..., total_layers FROM pipeline_cluster_stages', whereas Migration M19 defines primary key stage_id and has NO id, total_stages, or total_layers columns—raising sqlite3.OperationalError: no such column: id on every call, which 'except Exception: pass' silently swallows to return a hardcoded synthetic benchmark dict! (2) generate_distributed_launch_command() instructs operators to run 'python -m app.services.pipeline_parallel.runner' (which has no __main__ block) and 'python stage1_worker.py' (which does not exist!). (3) Stage1SocketServer defaults to hardcoded auth_secret=b'qwen-collective-stage-hmac-v1', returns completely unsigned JSON egress responses, runs client I/O inline on its single accept thread (1 stalled client blocks all connections), resets replay state on disconnect (60s replay window), crashes with struct.pack OverflowError on float16 > 65504, and skips 4D causal masking when a 2D attention_mask is passed to TransformerStagePartition!

### Intended vs. Observed Behavior
- **Intended**: get_active_pipeline_topologies() must query actual M19 columns without silent bare-except masking, UI launch commands must reflect real entrypoints (or clearly label pipeline_parallel as an experimental prototype), and Stage1SocketServer must require an explicit cryptographic secret, sign egress frames, handle clients off the accept loop, and preserve causal masking.
- **Observed**: DB-persisted pipeline stages can never be loaded; operator UI displays non-existent CLI commands; and the experimental transport/server code has severe security, framing, and causal-mask bugs if ever enabled.

### Root Cause
M19 table columns and topology.py SQL were authored out of sync and masked by a synthetic fallback inside 'except Exception: pass'.

### Evidence
  - app/services/pipeline_parallel/topology.py:150-186 vs app/migrations.py:2220-2233 — SELECT id, total_stages, total_layers vs M19 columns (stage_id, pipeline_name, stage_index, ...).
  - app/services/inference.py:356-361 — references non-existent stage1_worker.py and CLI-less runner module.
  - app/services/pipeline_parallel/stage1_server.py:27,131-234 — hardcoded default HMAC key, single-thread blocking _serve_loop, unsigned JSON response, release_session on disconnect.
  - Empirically reproduced in raw/verify_cis_findings.py (verify_0026_pipeline_parallel_schema_mismatch): 'no such column: id'.

### Non-Destructive Reproduction Steps
  1. Insert an active row into pipeline_cluster_stages and call get_active_pipeline_topologies(): SQL raises 'no such column: id' silently and returns only the synthetic fallback.

### Impact
100% broken database-backed pipeline stage topology reporting, misleading operator launch instructions, and unsafe prototype transport defaults.

### Recommended Remediation & Regression Risks
- **Remediation**: Fix get_active_pipeline_topologies() SQL to query stage_id and compute COUNT(*)/MAX(layer_end) per pipeline_name while logging DB exceptions; clearly mark distributed pipeline launch UI as prototype or provide real CLI entrypoints; fail closed when Stage1SocketServer auth_secret is unset; dispatch client sockets on bounded worker threads with HMAC-authenticated egress; clamp/validate float16 ranges; and combine 2D padding masks with the 4D causal mask.
- **Regression Risks**: Tests in tests/test_increment17_* instantiating Stage1SocketServer() without auth_secret will need an explicit test secret argument.

### Recommended Tests & Acceptance Criteria
- **Recommended Tests**:
  - Integration test inserting 2 stages into pipeline_cluster_stages and verifying get_active_pipeline_topologies() returns those exact DB stages instead of the synthetic fallback.
- **Acceptance Criteria**:
  - Zero SQL OperationalError in topology.py; no hardcoded HMAC secret or bogus CLI commands.

---

## `CIS-AUD-0027` — Widespread SQLite Connection & Windows WAL Lock Leaks (31 'with get_db_connection() as conn:' Sites + 50+ Bare Sites Without try/finally) and Synchronous Blocking I/O in async def Handlers

- **Severity**: `MEDIUM` | **Confidence**: `Confirmed` | **Verification**: `execution_traced_L4` | **Priority**: `P1` | **Effort**: `M`
- **Category**: `resource_leak_and_async_blocking` | **Subsystem**: `core_control_server` | **Affected Feature**: `projects-paths-metrics-and-learning`
- **Files**: `app/database.py:45-68`, `app/services/context_packet.py:39-145`, `app/services/infrastructure.py:135-826`, `app/services/learning.py:25-195`, `app/services/metrics.py:72-360`, `app/services/proposals.py:45-285`, `app/services/inference.py:100-660`, `app/routes/chat.py:55-860`, `app/routes/research.py:85-105`, `app/services/observatory/analytics.py:38-490`, `app/services/tasks.py:45-310`, `app/services/machine_registry.py:40-260`, `app/services/vps.py:35-164`
- **Symbols**: `symbol:app.database:get_db_connection`, `symbol:app.routes.research:trigger_project_research_run`, `symbol:app.routes.chat:send_message`
- **Routes**: `route:control_server:POST:/projects/{project_id}/research/run`, `route:control_server:POST:/chat/send`, `route:control_server:POST:/api/v1/chat/deliberate`
- **Data Models**: *(none)*
- **Related Findings**: `AUD-0030`, `CIS-AUD-0005`

### Description
In Python's sqlite3 module, 'with sqlite3.connect(...) as conn:' commits or rolls back transactions on __exit__ but DOES NOT CLOSE the connection! AST scan across app/ confirmed 31 'with get_db_connection() as conn:' sites (in context_packet.py [1], infrastructure.py [15], learning.py [4], metrics.py [5], proposals.py [6]) that never call conn.close(), plus 50+ bare 'conn = get_db_connection()' sites (in inference.py [14], routes/chat.py [5], observatory/analytics.py [11], tasks.py [10], machine_registry.py [9], vps.py [5]) that close conn without try/finally—leaking open SQLite handles and blocking WAL checkpoints/file replacement on Windows whenever an exception occurs or before GC runs! Additionally, async def handlers (such as POST /projects/{id}/research/run at routes/research.py:89 calling synchronous ResearchManager.execute_research_run(), and routes/chat.py running synchronous SQLite + filesystem context assembly) execute multi-second blocking I/O directly on the single asyncio event loop thread.

### Intended vs. Observed Behavior
- **Intended**: Every database connection must be closed deterministically via contextlib.closing(get_db_connection()) or db_transaction() / try..finally: conn.close(), and long-running synchronous network/LLM/SQLite work inside async def endpoints must be offloaded via starlette.concurrency.run_in_threadpool (or standard def endpoints).
- **Observed**: Open SQLite file handles accumulate under load or error paths (preventing WAL truncation and causing PermissionError / database is locked on Windows), and a single synchronous web research run freezes the entire FastAPI web UI and worker heartbeat APIs for 15–60+ seconds.

### Root Cause
Common Python sqlite3 pitfall assuming sqlite3.Connection.__exit__ closes the socket/file handle, combined with calling synchronous services inside async def FastAPI routes.

### Evidence
  - Coordinator AST audit across app/: 31 'with get_db_connection() as conn:' blocks without contextlib.closing() or conn.close().
  - app/services/inference.py (14 sites), app/services/observatory/analytics.py (11 sites), app/services/tasks.py (10 sites) — conn.close() at end of function without try/finally.
  - app/routes/research.py:89 — async def trigger_project_research_run calls mgr.execute_research_run(...) synchronously on the event loop.

### Non-Destructive Reproduction Steps
  1. Trigger POST /projects/{id}/research/run while polling GET /health concurrently: the event loop stalls until synchronous web search and fetching complete.
  2. Execute 'with get_db_connection() as conn: pass' and attempt Path(db_path).unlink() on Windows before GC: raises PermissionError (WinError 32) because conn remains open.

### Impact
Windows WAL file-lock contention, delayed WAL checkpoints, connection leaks on exceptions, and full FastAPI event-loop stalls.

### Recommended Remediation & Regression Risks
- **Remediation**: Provide a canonical @contextmanager def db_connection() helper wrapping get_db_connection() with try/finally: conn.close() and replace all 31 'with get_db_connection()' sites and bare 'conn = get_db_connection()' sites; offload blocking ResearchManager and chat context/SQLite calls in async def routes via await run_in_threadpool(...).
- **Regression Risks**: Low; ensure db_connection() commits or is strictly used for read/explicit-commit blocks while db_transaction() handles write transactions.

### Recommended Tests & Acceptance Criteria
- **Recommended Tests**:
  - AST hygiene test in pytest asserting zero bare 'with get_db_connection() as' statements without closing() across app/.
- **Acceptance Criteria**:
  - 100% deterministic SQLite connection closure across app/; zero multi-second synchronous calls blocking the asyncio event loop.

---

## `CIS-AUD-0028` — Unhandled sqlite3.OperationalError (HTTP 500) on artifacts_fts MATCH ? When Searching Filenames With Dots, Hyphens, Quotes, or FTS Operators

- **Severity**: `MEDIUM` | **Confidence**: `Confirmed` | **Verification**: `behavior_reproduced_L5` | **Priority**: `P1` | **Effort**: `S`
- **Category**: `runtime_crash_input_sanitization` | **Subsystem**: `artifacts_deliverables` | **Affected Feature**: `cas-artifacts-and-deliverables`
- **Files**: `app/services/artifacts/service.py:600-620`, `app/routes/deliverables.py:210-245`, `app/routes/deliverables.py:460-485`
- **Symbols**: `symbol:app.services.artifacts.service:ArtifactService.list_artifacts`
- **Routes**: `route:control_server:GET:/deliverables`, `route:control_server:GET:/api/v1/artifacts`
- **Data Models**: `artifacts_fts`
- **Related Findings**: `CIS-AUD-0004`

### Description
ArtifactService.list_artifacts(search_query=...) interpolates f'{search_query}*' directly into 'WHERE artifacts_fts MATCH ?' without stripping or double-quoting FTS5 syntax characters ('.', '-', '"', ':', '*', '(', ')', AND/OR/NOT) and without catching sqlite3.OperationalError.

### Intended vs. Observed Behavior
- **Intended**: Searching deliverables for realistic filenames like 'report.pdf', 'qwen-collective', or 'v1.2 (final)' must tokenize/quote terms safely for FTS5 MATCH (with a LIKE fallback) and never crash with HTTP 500.
- **Observed**: Entering 'report.pdf' or '2026-12' into the /deliverables search box or GET /api/v1/artifacts?q=report.pdf immediately crashes with unhandled 'sqlite3.OperationalError: fts5: syntax error near "."' (HTTP 500).

### Root Cause
Unlike knowledge_store.py and file_ingestion.py (which added _fts_safe_query tokenizers), artifacts/service.py:609 passed raw user input + '*' directly into SQLite FTS5 MATCH.

### Evidence
  - app/services/artifacts/service.py:605-615 — executes 'SELECT artifact_id FROM artifacts_fts WHERE artifacts_fts MATCH ?' with (f'{sq}*',).
  - Empirically reproduced in raw/verify_cis_findings.py (verify_0028_artifacts_fts_syntax_500): list_artifacts(search_query='report.pdf') raised 'sqlite3.OperationalError: fts5: syntax error near "."'.

### Non-Destructive Reproduction Steps
  1. Navigate to GET /deliverables?q=report.pdf or call ArtifactService().list_artifacts(search_query='report.pdf').
  2. Observe unhandled sqlite3.OperationalError (HTTP 500).

### Impact
Routine filename searches in the Deliverables Hub and Artifacts API crash with HTTP 500.

### Recommended Remediation & Regression Risks
- **Remediation**: Sanitize search_query into double-quoted alphanumeric tokens (e.g., '"report"* "pdf"*') before FTS5 MATCH and fall back to escaped LIKE matching on title/original_filename/summary when no alphanumeric tokens exist.
- **Regression Risks**: None.

### Recommended Tests & Acceptance Criteria
- **Recommended Tests**:
  - Test list_artifacts(search_query=q) across 'report.pdf', 'qwen-v2', '"unclosed', 'AND OR NOT', and 'C:\path' asserting HTTP 200 and accurate matches.
- **Acceptance Criteria**:
  - Arbitrary punctuation in artifact search queries never raises sqlite3.OperationalError.

---

## `CIS-AUD-0029` — Unthrottled Brute-Force and Non-Constant-Time '==' Comparison of Plaintext settings.admin_password as Bearer Token Across 6 Routers

- **Severity**: `MEDIUM` | **Confidence**: `Confirmed` | **Verification**: `execution_traced_L4` | **Priority**: `P1` | **Effort**: `S`
- **Category**: `security_authentication_hardening` | **Subsystem**: `auth_security` | **Affected Feature**: `auth-and-session-security`
- **Files**: `app/routes/orchestration.py:41-43`, `app/routes/deliverables.py:42-45`, `app/routes/chat.py:503-506`, `app/routes/knowledge.py:235-238`, `app/routes/observatory.py:37-40`, `app/routes/inference.py:219-222`
- **Symbols**: `symbol:app.routes.orchestration:_auth`, `symbol:app.routes.deliverables:_api_auth_or_401`, `symbol:app.routes.observatory:_require_api_auth`
- **Routes**: `route:control_server:GET:/api/v1/observatory/overview`, `route:control_server:GET:/api/v1/knowledge/records`, `route:control_server:POST:/api/v1/chat/deliberate`
- **Data Models**: `users`
- **Related Findings**: `CIS-AUD-0002`

### Description
While POST /login enforces PBKDF2/bcrypt password hashing, constant-time verification, and 5-attempt IP rate-limiting (app/routes/auth.py), six API routers independently authenticate requests via 'if token == settings.admin_password:'—using Python's non-constant-time '==' operator with zero failed-attempt rate limiting or lockout, and relying on the initial env var even after an admin rotates their password in the users table!

### Intended vs. Observed Behavior
- **Intended**: Programmatic API authentication must use dedicated revocable high-entropy API tokens (or centralized constant-time hmac.compare_digest verification with shared failed-auth rate limiting) rather than comparing raw admin passwords with '==' in 6 separate routers.
- **Observed**: Attackers reaching any of the 6 API prefixes can brute-force settings.admin_password at thousands of requests per second bypassing /login's 5-attempt lockout, exploit timing side-channels on '==', and continue authenticating with stale env passwords after DB password rotation.

### Root Cause
Ad-hoc Bearer fallback ('token == settings.admin_password') was copy-pasted across 6 route modules instead of calling a single centralized auth dependency in app/auth.py.

### Evidence
  - app/routes/orchestration.py:41, deliverables.py:43, chat.py:504, knowledge.py:236, observatory.py:38, inference.py:220 — 'if settings.admin_password and token == settings.admin_password:'.

### Non-Destructive Reproduction Steps
  1. Send 20 rapid requests with invalid Authorization: Bearer guesses to GET /api/v1/observatory/overview: none trigger the 5-attempt IP rate limiter enforced on POST /login.

### Impact
Complete bypass of /login brute-force rate limiting, timing side-channel exposure, and credential persistence after DB password changes.

### Recommended Remediation & Regression Risks
- **Remediation**: Consolidate all API authentication into a single app/auth.py helper that enforces shared IP/principal failed-auth rate limiting, uses secrets.compare_digest(), and prefers dedicated hashed API keys (gating legacy admin_password Bearer auth behind an explicit dev/test flag or constant-time check).
- **Regression Risks**: Tests passing Authorization: Bearer <settings.admin_password> will continue working if centralized behind secrets.compare_digest() + rate limiting on failures.

### Recommended Tests & Acceptance Criteria
- **Recommended Tests**:
  - Test that repeated invalid Bearer tokens across /api/v1/* trigger HTTP 429 rate limiting and valid tokens use secrets.compare_digest.
- **Acceptance Criteria**:
  - Zero raw '== settings.admin_password' comparisons in route files; failed Bearer attempts are rate-limited.

---

## `CIS-AUD-0030` — Broken UI-to-Backend Contracts Across /observatory (100% HTTP 403 Alert Ack & Broken Sign Out), /projects/{id} (404 Promote Form), /knowledge (Silent No-Op Modal), /tasks (?status Ignored), and /deliverables

- **Severity**: `MEDIUM` | **Confidence**: `Confirmed` | **Verification**: `execution_traced_L4` | **Priority**: `P1` | **Effort**: `M`
- **Category**: `ui_backend_contract_mismatch` | **Subsystem**: `web_ui` | **Affected Feature**: `system-observatory-and-alerting`
- **Files**: `app/routes/observatory.py:81-95`, `app/templates/observatory.html:629-635`, `app/templates/observatory.html:1031-1075`, `app/templates/projects/detail.html:1008-1020`, `app/templates/knowledge/index.html:440-489`, `app/routes/knowledge.py:149-165`, `app/templates/tasks/index.html:25-39`, `app/routes/tasks.py:20-35`, `app/routes/deliverables.py:225-240`, `app/routes/deliverables.py:298-315`, `app/routes/research.py:55-82`
- **Symbols**: `symbol:app.routes.observatory:observatory_dashboard`, `symbol:app.routes.knowledge:add_knowledge_record_web`, `symbol:app.routes.tasks:tasks_list`
- **Routes**: `route:control_server:GET:/observatory`, `route:control_server:POST:/api/v1/observatory/alerts/{alert_id}/acknowledge`, `route:control_server:POST:/knowledge/records/create`, `route:control_server:GET:/tasks`, `route:control_server:GET:/deliverables`, `route:control_server:GET:/projects/{project_id}/research`
- **Data Models**: `observatory_alerts`, `knowledge_records`, `tasks`
- **Related Findings**: `CIS-AUD-0011`

### Description
Full template-to-route contract inspection uncovered five broken production UI workflows: (1) GET /observatory omits csrf_token from its TemplateResponse context, so base.html renders <meta name="csrf-token" content="">—causing 100% of 'Acknowledge' alert clicks in observatory.html to fail with HTTP 403 CSRF error AND breaking the topbar Sign Out form on /observatory! Also observatory.html:1031 interpolates unescaped '{{ active_tab }}' in JS and fails to load non-overview tab data on ?tab= deep links, while line 629 interpolates onclick="acknowledgeAlert('{{ a.id }}')". (2) projects/detail.html:1011 submits <form action="/knowledge/promote/{{ k.id }}"> which returns HTTP 404 (actual route is POST /projects/{project_id}/knowledge/{record_id}/promote). (3) knowledge/index.html's '+ Add Knowledge Record' modal omits project_id, and routes/knowledge.py:155 silently redirects without inserting anything when project_id is empty (100% silent no-op!). (4) tasks/index.html filter tabs link to /tasks?status=in_progress while routes/tasks.py:22 expects query param status_filter, ignoring ?status= completely! (5) routes/deliverables.py and routes/research.py omit current_user from template context (hiding the topbar user/Sign Out button), swallow ?msg=/error= banners on /deliverables/{id}, and let common.NotFound crash GET /projects/{id}/research with HTTP 500 instead of 404!

### Intended vs. Observed Behavior
- **Intended**: All SSR HTML responses must pass standard base.html context (current_user, csrf_token), template forms/fetch calls/query params must match exact backend route paths and parameter names, and missing project IDs must return HTTP 404.
- **Observed**: Operators cannot acknowledge Observatory alerts or sign out from /observatory, promoting knowledge from project detail 404s, adding a knowledge record from /knowledge silently drops user input, task status filter tabs do nothing, and topbar navigation breaks on /deliverables and /projects/{id}/research.

### Root Cause
Lack of a shared render_template(request, name, ctx) helper injecting current_user and csrf_token, plus unverified HTML form/query contracts.

### Evidence
  - app/routes/observatory.py:81-90 — TemplateResponse context omits csrf_token.
  - app/templates/projects/detail.html:1011 — action="/knowledge/promote/{{ k.id }}" (0 matching routes in CIS route registry).
  - app/templates/knowledge/index.html:440-489 vs app/routes/knowledge.py:149-163 — form omits project_id; handler skips creation when not project_id.
  - app/templates/tasks/index.html:25-39 vs app/routes/tasks.py:22 — ?status= vs status_filter: Optional[str] = None.
  - app/routes/deliverables.py:230,302 & app/routes/research.py:61,75 — missing current_user; unhandled common.NotFound.

### Non-Destructive Reproduction Steps
  1. Open GET /observatory and click Acknowledge on any active alert (or Sign Out): observe HTTP 403 Forbidden due to empty CSRF token.
  2. Click any status tab on GET /tasks?status=completed: observe unfiltered full task list returned.

### Impact
Multiple primary web UI controls are completely broken in production despite passing backend service unit tests.

### Recommended Remediation & Regression Risks
- **Remediation**: Introduce a shared template context helper injecting current_user and get_csrf_token(request) across all SSR routes; JSON-encode active_tab and trigger initial tab fetch in observatory.html; point detail.html's promote form to /projects/{{ project.id }}/knowledge/{{ k.id }}/promote; add a project selector (or collective/project scope handling + error flash) to knowledge/index.html; alias Query(None, alias='status') in routes/tasks.py; and catch NotFound -> 404 in routes/research.py.
- **Regression Risks**: Keep backward compatibility for both ?status= and ?status_filter= on GET /tasks.

### Recommended Tests & Acceptance Criteria
- **Recommended Tests**:
  - TestClient UI contract test verifying every GET HTML page renders non-empty meta[name=csrf-token] and topbar Sign Out when logged in, and asserting every <form action=...> in app/templates/ matches an indexed CIS route.
- **Acceptance Criteria**:
  - Zero broken template form actions, missing csrf_token/current_user contexts, or dead filter query parameters across all 36 templates.

---

## `CIS-AUD-0031` — Cross-Project Context Injection in Standalone Chat Sessions (project_id=None), default-session Collision, Silent Prompt Drop Lockout on Backend Error, and Unbounded Deliberate API Inputs

- **Severity**: `MEDIUM` | **Confidence**: `Confirmed` | **Verification**: `execution_traced_L4` | **Priority**: `P2` | **Effort**: `M`
- **Category**: `data_isolation_and_error_handling` | **Subsystem**: `inference_routing` | **Affected Feature**: `inference-routing-and-chat`
- **Files**: `app/routes/chat.py:57-66`, `app/routes/chat.py:105-149`, `app/routes/chat.py:286-324`, `app/routes/chat.py:350-366`, `app/routes/chat.py:419-467`, `app/routes/chat.py:518-525`, `app/routes/chat.py:669-851`
- **Symbols**: `symbol:app.routes.chat:_ensure_session`, `symbol:app.routes.chat:_assemble_context_for_query`, `symbol:app.routes.chat:send_message`, `symbol:app.routes.chat:chat_deliberate_api`
- **Routes**: `route:control_server:GET:/chat`, `route:control_server:POST:/chat/send`, `route:control_server:POST:/api/v1/chat/deliberate`
- **Data Models**: `chat_sessions`, `chat_messages`, `projects`, `ingested_files`
- **Related Findings**: `CIS-AUD-0016`, `CIS-AUD-0032`

### Description
Five defects affect app/routes/chat.py: (1) In standalone chat sessions (project_id=None), _assemble_context_for_query() calls file_ingestion.query_ingested_files_context(project_id=None) and knowledge_store.search_knowledge_records(project_id=None), injecting private uploaded file excerpts and private knowledge records from ALL projects into unrelated chat prompts! (2) Opening GET /chat with no session_id attaches every user to the shared literal 'default-session' row (and chat_sessions has no user ownership column or IDOR check); (3) when inference fails, send_message saves the user message to chat_messages, drops the assistant turn, and clears the input box without retry—permanently stranding the prompt; (4) GET /chat and GET /chat/context-preview mutate SQLite state on HTTP GET; and (5) POST /api/v1/chat/deliberate crashes with HTTP 500 on non-dict JSON (e.g. '[]'), allows unbounded max_steps / multi-megabyte prompt strings, and leaves half-created orphan projects on mid-flight exceptions.

### Intended vs. Observed Behavior
- **Intended**: Standalone chat sessions must restrict retrieval strictly to collective knowledge and explicitly session-bound files, sessions must be isolated per authenticated user with unique UUIDs, failed inference calls must preserve/retry user prompts cleanly, GET routes must be idempotent, and chat_deliberate_api must validate dict payloads and bound max_steps (1..12) and prompt length.
- **Observed**: Standalone chat leaks cross-project ingested documents and private knowledge; concurrent operators share 'default-session'; backend timeouts silently eat user prompts; and '[]' bodies crash /api/v1/chat/deliberate with AttributeError 500.

### Root Cause
Passing project_id=None into helpers that treat None as 'no WHERE filter' (rather than 'global/session-only scope'), combined with hardcoded 'default-session' fallback and unvalidated request.json() shapes.

### Evidence
  - app/routes/chat.py:118-145 — calls query_ingested_files_context(project_id=None) and search_knowledge_records(..., project_id=None) when session has no project.
  - app/routes/chat.py:290,355 — defaults session_id to literal 'default-session' with no owner check.
  - app/routes/chat.py:518-522,680-755 — raw await request.json() assumed to be dict; max_steps unbounded.

### Non-Destructive Reproduction Steps
  1. Ingest a confidential XLSX into Project A, then open a standalone chat session (no project selected) and ask about keywords in that XLSX: excerpts from Project A's file are injected into the LLM system prompt.
  2. POST JSON '[]' to /api/v1/chat/deliberate with valid auth: observe HTTP 500 AttributeError: 'list' object has no attribute 'get'.

### Impact
Cross-project confidentiality leak into standalone LLM prompts, shared session collisions across operators, lost user prompts on transient inference failures, and DoS/500 vectors on deliberate chat API.

### Recommended Remediation & Regression Risks
- **Remediation**: Skip project-file retrieval when project_id is None and work_session_id is None (and pass scope='collective' to knowledge search); bind chat_sessions to current_user and generate fresh session UUIDs instead of 'default-session'; surface retryable failed-turn UI state; and validate isinstance(body, dict), clamp max_steps to [1, 12], and cap prompt length in chat_deliberate_api.
- **Regression Risks**: Tests relying on GET /chat auto-creating 'default-session' should follow the redirect or inspect the generated session_id.

### Recommended Tests & Acceptance Criteria
- **Recommended Tests**:
  - Test that standalone chat (project_id=None) never embeds files uploaded to Project A.
  - Test POST /api/v1/chat/deliberate with '[]' returns HTTP 400 and clamps max_steps.
- **Acceptance Criteria**:
  - Strict project/user isolation in chat sessions; bounded and type-checked deliberate chat inputs.

---

## `CIS-AUD-0032` — build_project_context_packet() Reads Unconfined/Quarantined Legacy artifact_metadata Paths, Ignores Canonical M13 artifacts, Drops Matched Artifacts When Decisions Are Empty, and Overflows Token Budget

- **Severity**: `MEDIUM` | **Confidence**: `Confirmed` | **Verification**: `execution_traced_L4` | **Priority**: `P2` | **Effort**: `M`
- **Category**: `security_and_context_assembly` | **Subsystem**: `knowledge_memory` | **Affected Feature**: `knowledge-vault-and-epistemic-memory`
- **Files**: `app/services/context_packet.py:58-65`, `app/services/context_packet.py:154-225`, `app/services/context_packet.py:290-302`, `app/services/context_packet.py:386-427`
- **Symbols**: `symbol:app.services.context_packet:build_project_context_packet`
- **Routes**: `route:control_server:GET:/projects/{project_id}/context-preview`, `route:control_server:GET:/chat/context-preview`
- **Data Models**: `artifact_metadata`, `artifacts`
- **Related Findings**: `CIS-AUD-0031`

### Description
app/services/context_packet.py (previously 0% logic-reviewed) has four defects: (1) lines 186-215 read raw disk files from legacy artifact_metadata.storage_path without verifying confinement under settings.data_dir, ignoring validation_status='quarantined'/'invalid', completely ignoring canonical M13 artifacts rows, and labeling raw file bytes as trust_class='verified_records'; (2) line 217 evaluates 'if (decisions or all_deliverables) else ""', silently discarding all matched project artifacts whenever a project has 0 decisions and 0 deliverables (and an empty filename '' matches every query!); (3) token accounting omits ~200-300 header/comment/footer tokens (regularly overflowing token_budget) and drops the entire Priority-4 Decisions & Deliverables section all-or-nothing when 6x2500 chars of embedded artifact previews exceed a 3,500-token chat budget; and (4) nullable columns (missing selected_path_id row, None decided_at/filename/status_assessment) lack None guards.

### Intended vs. Observed Behavior
- **Intended**: Context packets must read canonical M13 validated/non-revoked artifacts via ArtifactService (with strict path confinement on any legacy rows), retain matched artifacts even before decisions exist, trim verbose artifact previews before dropping core decision/deliverable metadata, wrap untrusted excerpts safely, and strictly honor token_budget.
- **Observed**: Canonical M13 deliverables/artifacts never appear in context packets; legacy quarantined/unconfined paths can be read directly into prompts; projects without decisions lose matched artifacts; and 3,500-token chat packets drop all project decisions and deliverables wholesale.

### Root Cause
context_packet.py was never migrated from pre-M13 artifact_metadata to the M13 CAS artifacts schema and used coarse section-level pruning without accounting for wrapper overhead.

### Evidence
  - app/services/context_packet.py:186-217 — queries legacy artifact_metadata with open(storage_path), no path confinement or validation_status check, and gates dec_lines on 'if (decisions or all_deliverables)'.
  - app/services/context_packet.py:386-427 — omits header/comment/footer tokens from total_estimated and drops whole Priority-4 section on budget overflow.

### Non-Destructive Reproduction Steps
  1. Create a project with 1 decision and 3 large legacy artifacts (15,000 chars total) and call build_project_context_packet(project_id, token_budget=3500): observe the entire Decisions & Deliverables section (including the decision!) dropped, or final_tokens exceeding token_budget on tight budgets.

### Impact
Stale/missing M13 artifact context in chat, unconfined legacy file reads, wholesale loss of project decisions under normal token budgets, and potential AttributeError crashes on nullable columns.

### Recommended Remediation & Regression Risks
- **Remediation**: Query canonical non-revoked valid artifacts via ArtifactService (confining any legacy fallback paths via Path.is_relative_to(settings.data_dir.resolve())); separate core Decision/Deliverable metadata (high priority) from optional Artifact body previews (progressively truncated); include wrapper tokens in budget math; wrap untrusted excerpts with wrap_untrusted_evidence; and guard nullable fields.
- **Regression Risks**: Update context-packet snapshot tests if section splitting changes HTML comment markers.

### Recommended Tests & Acceptance Criteria
- **Recommended Tests**:
  - Test that build_project_context_packet never exceeds token_budget, preserves decisions when artifact previews are large, and excludes quarantined/revoked/outside-data-dir files.
- **Acceptance Criteria**:
  - M13 artifacts supported; strict path & validation gating; final_tokens <= token_budget; core decisions preserved.

---

## `CIS-AUD-0033` — OpenAI /v1/chat/completions Payload Incompatibility (Missing 'model' & Non-Standard Keys), Orphaned Sync Timeout Threads, Model-Blind Node Capability Verification (F-18 Gap), and Timeout->Cancelled Overwrite in WorkerOllamaProvider

- **Severity**: `MEDIUM` | **Confidence**: `Confirmed` | **Verification**: `execution_traced_L4` | **Priority**: `P2` | **Effort**: `M`
- **Category**: `inference_protocol_and_routing` | **Subsystem**: `inference_routing` | **Affected Feature**: `inference-routing-and-chat`
- **Files**: `app/services/inference.py:205-220`, `app/services/inference.py:565-585`, `app/services/inference.py:675-684`, `app/services/orchestration/model_router.py:63-71`, `app/services/orchestration/model_router.py:136-152`, `app/services/orchestration/model_router.py:195-210`, `app/services/orchestration/model_router.py:359-403`
- **Symbols**: `symbol:app.services.inference:send_chat_completion`, `symbol:app.services.inference:send_chat_completion_sync`, `symbol:app.services.orchestration.model_router:eligible_nodes`, `symbol:app.services.orchestration.model_router:verify_node_model_capability`, `symbol:app.services.orchestration.model_router:WorkerOllamaProvider.poll`
- **Routes**: *(internal service / background path)*
- **Data Models**: `inference_backends`, `infrastructure_verifications`, `tasks`
- **Related Findings**: `F-18`, `CIS-AUD-0008`, `CIS-AUD-0009`

### Description
Four routing and protocol bugs degrade inference execution: (1) For non-Ollama OpenAI-compatible backends (llama.cpp, vLLM, OpenAI, LiteLLM), send_chat_completion() sends '/v1/chat/completions' WITHOUT 'model' when backend['model_name'] is blank and injects non-standard top-level keys ('request_id', 'tenant_id') that strict OpenAI schemas reject with HTTP 400/422! (2) send_chat_completion_sync() spins up a ThreadPoolExecutor per call when an event loop is active and calls fut.result(timeout=timeout+5)—leaving orphan background threads running on timeout and timing out early instead of letting backend failover finish! (3) model_router.verify_node_model_capability() and eligible_nodes() store/query 'model_inference_probe' keyed ONLY by node_id without filtering by model—so probing qwen2.5:0.5b falsely marks unprobed qwen2.5:32b verified on that node (and opens N+1 SQLite connections per node on every tick)! (4) WorkerOllamaProvider.poll() immediately calls tasks_svc.update_task(task_id, status='cancelled') when deadline expires, overwriting its own 'timeout' distinction on any subsequent check!

### Intended vs. Observed Behavior
- **Intended**: OpenAI-compatible requests must include a valid 'model' string and only standard body fields (passing request_id/tenant_id via HTTP headers X-Request-ID / X-Tenant-ID for non-qc_gpu_worker endpoints), node model verification must be keyed by (node_id, model) in a single batched query, and timed-out worker inference tasks must preserve timeout provenance.
- **Observed**: Strict OpenAI/vLLM endpoints reject Qwen Collective chat payloads with HTTP 400/422; single-model probes misclassify all models on a multi-model worker; and timed-out orchestrated LLM tasks lose timeout classification.

### Root Cause
qc_gpu_worker custom body fields were sent unconditionally to all non-Ollama backends, capability verification reused a single cap-{node_id}-inference row for all models, and poll() mutated task status to 'cancelled' without recording timeout reason.

### Evidence
  - app/services/inference.py:569-581 — omits 'model' when not model_name and injects top-level 'request_id' and 'tenant_id'.
  - app/services/inference.py:677-682 — ThreadPoolExecutor per sync call with fut.result(timeout=timeout + 5).
  - app/services/orchestration/model_router.py:140-150 vs 199-208 — queries infrastructure_verifications by node_id only, ignoring model.
  - app/services/orchestration/model_router.py:385-398 — sets task status='cancelled' on wall-clock timeout.

### Non-Destructive Reproduction Steps
  1. Register a multi-model node hosting ['qwen2.5:0.5b', 'qwen2.5:32b'], run verify_node_model_capability(node_id, 'qwen2.5:0.5b'), and call eligible_nodes(model='qwen2.5:32b'): observe unprobed 32b treated as verified.

### Impact
Broken compatibility with standard OpenAI/vLLM backends, inaccurate per-model worker routing, N+1 DB churn per tick, and leaked threads on sync timeouts.

### Recommended Remediation & Regression Risks
- **Remediation**: Always populate 'model' on /v1/chat/completions and pass X-Request-ID / X-Tenant-ID via headers (including body tenant_id only for local_gpu_worker backend_type); execute synchronous HTTP directly in send_chat_completion_sync without nested event-loop thread spawning; key model probes by (node_id, model) and batch-load in node_inventory(); and record 'timed_out' metadata before cancelling stale worker tasks.
- **Regression Risks**: Ensure qc_gpu_worker daemon reads X-Tenant-ID / X-Request-ID headers as well as JSON body fields.

### Recommended Tests & Acceptance Criteria
- **Recommended Tests**:
  - Test OpenAI payload schema compliance against strict Pydantic ChatCompletionRequest validation.
  - Test that verifying model A on node X does not mark model B on node X verified.
- **Acceptance Criteria**:
  - Standard OpenAI/vLLM payload compatibility; per-(node, model) capability verification without N+1 queries.

---

## `CIS-AUD-0034` — Research Coverage, Gap-Planner & Entailment Mismatches (quality_score vs reliability_score, Excluded 'corroborated' Status, Broken '\b$' Currency Regex), Cross-Project Source Leak, and Unwired ResearchSecurityScanner

- **Severity**: `MEDIUM` | **Confidence**: `Confirmed` | **Verification**: `execution_traced_L4` | **Priority**: `P2` | **Effort**: `M`
- **Category**: `cross_module_contract_bug` | **Subsystem**: `research` | **Affected Feature**: `autonomous-web-research-and-citations`
- **Files**: `app/services/research/coverage.py:37-41`, `app/services/research/coverage.py:106-126`, `app/services/research/planner.py:201-209`, `app/services/research/entailment.py:100-108`, `app/services/research/entailment.py:305-350`, `app/services/research/sources.py:47-50`, `app/services/research/sources.py:302-313`, `app/services/research/security.py:1-120`, `app/services/research/telemetry.py:1-95`, `app/services/research/feedback.py:55-90`
- **Symbols**: `symbol:app.services.research.coverage:CoverageEvaluator.evaluate_coverage`, `symbol:app.services.research.planner:ResearchPlanner.plan_followup_queries`, `symbol:app.services.research.entailment:ClaimSourceEntailment.verify_claim_against_source`, `symbol:app.services.research.sources:SourceRegistry.get_source_versions`
- **Routes**: *(internal service / background path)*
- **Data Models**: `research_sources`, `research_claims`
- **Related Findings**: `CIS-AUD-0010`, `CIS-AUD-0013`

### Description
Multiple internal contract mismatches impair the research quality pipeline: (1) CoverageEvaluator reads s.get('quality_score', 0.5) while research_sources stores 'reliability_score' (making high_quality_sources count wrong) and compares status in ('SUPPORTED', 'VERIFIED') while excluding 'CORROBORATED' (so strongly corroborated multi-source runs report artificially low verified_claims_ratio!), while planner.py checks lowercase c.get('verification_status') == 'insufficient_evidence' against mixed-case dicts; (2) entailment.py uses regex r'\b(?:\$|USD...)' to detect monetary values—because '$' is a non-word character, '\b\$500' NEVER matches after whitespace, completely disabling dollar-amount numeric contradiction checks (and predicate mismatch lacks basic stemming so 'increased' vs 'increases' false-fails)! (3) SourceRegistry.get_source_versions(canonical_url) omits WHERE project_id = ?, leaking fetched source text across projects; and (4) ResearchSecurityScanner (security.py) and ResearchTelemetryService (telemetry.py) have 0 production callers, feedback.py's install_feedback_schema() is never run in app/migrations.py, and vps_agent/research_runtime/runtime-manifest.json has stale SHA-256 hashes!

### Intended vs. Observed Behavior
- **Intended**: Coverage, planner, and entailment modules must share canonical field names and status enums, currency extraction must match '$500' after whitespace/punctuation, source version queries must scope by project_id, prompt-injection scanning must run on fetched web text, and runtime manifests/schemas must be synchronized.
- **Observed**: Multi-source corroborated claims depress coverage ratios; '$500' vs '$900' dollar contradictions slip past numeric entailment; get_source_versions leaks cross-project URLs; and ResearchSecurityScanner never executes on scraped pages.

### Root Cause
Independent module authoring across research increments without end-to-end integration tests asserting field/regex parity.

### Evidence
  - app/services/research/coverage.py:39,112 — reads quality_score (column is reliability_score) and omits CORROBORATED.
  - app/services/research/entailment.py:102 — r'\b\$' fails after space because both space and '$' are non-word characters.
  - app/services/research/sources.py:302-313 — SELECT * FROM research_sources WHERE canonical_url = ? without project_id filter.
  - CIS callers query — ResearchSecurityScanner and ResearchTelemetryService have 0 non-test callers.

### Non-Destructive Reproduction Steps
  1. Evaluate re.findall(r'\b\$\d+', 'Cost is $500 today') in Python: returns [] (empty list)!

### Impact
Missed monetary contradictions in financial/market research, skewed coverage gating, unwired prompt-injection scanner, and cross-project source version leakage.

### Recommended Remediation & Regression Risks
- **Remediation**: Read reliability_score (falling back to quality_score) and include 'corroborated' (case-normalized) in coverage.py and planner.py; fix currency regex in entailment.py to '(?<!\w)\$\s*\d...' and add morphological normalization; add project_id scoping to get_source_versions(); wire ResearchSecurityScanner into extraction/retrieval; include install_feedback_schema tables in migrations.py; and regenerate runtime-manifest.json via scripts/build_retrieval_worker.py.
- **Regression Risks**: Tighter currency entailment will catch real numeric mismatches in tests using mismatched '$' figures.

### Recommended Tests & Acceptance Criteria
- **Recommended Tests**:
  - Unit test verifying ClaimSourceEntailment flags 'Revenue was $500M' vs 'Revenue was $900M' as contradicted.
  - Unit test verifying CoverageEvaluator counts CORROBORATED claims and reliability_score >= 0.7.
- **Acceptance Criteria**:
  - Currency regex matches $-prefixed amounts; coverage/planner field contracts aligned; ResearchSecurityScanner wired; source versions project-scoped.

---

## `CIS-AUD-0035` — Standing Watch trigger_work_session No-Op, HTTPS->HTTP Redirect Downgrade & $ref: allowed_domains Bypass, Unbound Task-Key Approval Reuse Across Replans, Post-Write Lease Glob Wiping, and Disabled Planner Coverage Check

- **Severity**: `MEDIUM` | **Confidence**: `Confirmed` | **Verification**: `execution_traced_L4` | **Priority**: `P2` | **Effort**: `M`
- **Category**: `business_logic_and_policy_bypass` | **Subsystem**: `standing_watch` | **Affected Feature**: `standing-watches-and-feed-monitors`
- **Files**: `app/services/orchestration/standing_watch.py:725-740`, `app/services/orchestration/standing_watch.py:1100-1123`, `app/services/orchestration/work_mode.py:890-905`, `app/services/orchestration/work_mode.py:1100-1125`, `app/services/orchestration/work_mode.py:1294-1305`, `app/services/orchestration/work_mode.py:1488-1495`, `app/services/orchestration/work_mode.py:1803-1810`, `app/services/orchestration/compositional_dag.py:456-466`, `app/services/orchestration/compositional_dag.py:725-740`, `app/services/orchestration/intake.py:510-520`, `app/services/orchestration/planner.py:554-631`
- **Symbols**: `symbol:app.services.orchestration.standing_watch:_dispatch_watch_trigger`, `symbol:app.services.orchestration.standing_watch:_local_ssrf_fetch`, `symbol:app.services.orchestration.work_mode:advance_work_session`, `symbol:app.services.orchestration.planner:generate_plan`
- **Routes**: *(internal service / background path)*
- **Data Models**: `standing_watches`, `work_sessions`, `work_workspace_leases`, `orchestration_approvals`
- **Related Findings**: `CIS-AUD-0003`, `CIS-AUD-0021`

### Description
Five logic and policy gaps span Standing Watch, Work Mode, and Planner: (1) Standing Watch's downstream_action='trigger_work_session' logs an event on the linked work_session without invalidating completed steps or re-queuing/advancing the session (100% no-op on completed sessions!); (2) Work Mode web_retrieve_snapshot allows '$ref:step.url' to bypass compile-time https:// and allowed_domains checks (and runtime check_domain_allowed lacks https:// enforcement, while standing_watch._local_ssrf_fetch uses ResearchSecurityPolicy allowing 302 HTTPS->HTTP plaintext downgrade); (3) advance_work_session checks approval_manager.has_approval(..., 'action', next_key) keyed ONLY by task_key without binding to resolved_inputs/argv/rel_path digest—so replan_work_session or upstream '$ref:' mutations reuse old approvals for completely altered commands/files (and compile_compositional_dag scores '$ref:...' rel_paths as non-sensitive Tier 1!); (4) _execute_workspace_write_step and _execute_multifile_apply_step read lease.get('include_globs') instead of DB column 'include_globs_json' (always None), corrupting latest_manifest_json and firing false-positive deletions on the next scan; and (5) planner.py:618 gates mandatory deliverable task-coverage validation on 'if required_deliverables and not deliverables:'—which is ALWAYS False whenever project deliverables exist, plus software fallback template references 't3' while defining only ['t1', 't2']!

### Intended vs. Observed Behavior
- **Intended**: Watch triggers must create or re-queue an actionable Work Mode run; runtime URLs resolved via $ref: must enforce https:// and allowed_domains on every redirect hop; Work Mode action approvals must bind to SHA-256(resolved_inputs); post-write manifests must parse include_globs_json/exclude_globs_json; and planner deliverable coverage checks must run whenever project deliverables exist.
- **Observed**: Watch-triggered Work sessions do nothing; $ref: URLs bypass domain/HTTPS policies; replanned steps inherit stale human approvals; custom workspace globs spuriously report excluded files as deleted after every write; and LLM plans omitting mandatory project deliverables pass planner validation.

### Root Cause
Compile-time-only validation of dynamic $ref: inputs, task_key-only approval keys, raw SQLite column name mismatch ('include_globs_json' vs 'include_globs'), and inverted boolean 'and not deliverables' guard in planner.py.

### Evidence
  - app/services/orchestration/standing_watch.py:1100-1123 — trigger_work_session writes an informational event without resetting/advancing work_sessions.
  - app/services/orchestration/work_mode.py:1105 & compositional_dag.py:457,731 — has_approval keyed solely on next_key; $ref: bypasses compile-time is_sensitive_path and https:// check.
  - app/services/orchestration/work_mode.py:1490-1491,1805-1806 vs 2077-2078 — reads lease.get('include_globs') instead of jload(lease.get('include_globs_json')).
  - app/services/orchestration/planner.py:559-585,618 — software template dangling 't3' dependency and 'if required_deliverables and not deliverables:' dead guard.

### Non-Destructive Reproduction Steps
  1. Approve task_key='cmd1' in a Work session, call replan_work_session changing cmd1's argv to a different Tier-2 command with the same task_key='cmd1', and call advance_work_session: executes without re-approval.

### Impact
Human approval bypass across replans, domain/HTTPS policy bypass via $ref:, broken watch-to-work automation, false workspace invalidations, and unverified deliverable coverage in plans.

### Recommended Remediation & Regression Risks
- **Remediation**: Bind Work Mode approvals to f'{next_key}:{sha256(canonical_json(resolved_inputs))}' and elevate $ref: target paths to Tier 2; enforce https:// + HttpsRetrievalPolicy + allowed_domains at runtime in _execute_web_retrieve_step and _local_ssrf_fetch; parse include_globs_json/exclude_globs_json after writes; have trigger_work_session create a child/re-queued run; and fix planner.py's deliverable coverage condition and 't3' template typo.
- **Regression Risks**: Tests replanning unrelated upstream steps without changing a downstream approved step's resolved_inputs will still retain approval when keyed by (task_key, resolved_inputs_sha256).

### Recommended Tests & Acceptance Criteria
- **Recommended Tests**:
  - Test that mutating argv in replan_work_session invalidates prior approval for that task_key.
  - Test workspace_write_file under a lease with include_globs=['src/*.py'] followed by scan_work_session_changes produces 0 false deletions.
- **Acceptance Criteria**:
  - Approvals cryptographically bound to resolved action inputs; runtime HTTPS/domain enforcement active; post-write globs preserved; planner deliverable check active.

---

## `CIS-AUD-0036` — file_ingestion.py RTF UTF-16 Surrogate UnicodeEncodeError Crash, Spoofed ZIP Header Decompression Bomb Into RAM, and Incomplete delete_ingested_file() Leaving Active Working-Memory Epistemic Items

- **Severity**: `MEDIUM` | **Confidence**: `Confirmed` | **Verification**: `behavior_reproduced_L5` | **Priority**: `P1` | **Effort**: `S`
- **Category**: `dos_crash_and_data_lifecycle` | **Subsystem**: `file_ingestion` | **Affected Feature**: `multiformat-file-ingestion-and-comparison`
- **Files**: `app/services/orchestration/file_ingestion.py:275-282`, `app/services/orchestration/file_ingestion.py:296-335`, `app/services/orchestration/file_ingestion.py:379-435`, `app/services/orchestration/file_ingestion.py:874-885`, `app/services/orchestration/file_ingestion.py:1639-1677`, `app/services/orchestration/file_ingestion.py:1931-1953`
- **Symbols**: `symbol:app.services.orchestration.file_ingestion:_strip_rtf_to_text`, `symbol:app.services.orchestration.file_ingestion:_open_verified_zip`, `symbol:app.services.orchestration.file_ingestion:delete_ingested_file`
- **Routes**: `route:control_server:POST:/files/upload`, `route:control_server:POST:/api/v1/files/upload`, `route:control_server:DELETE:/api/v1/files/{file_id}`
- **Data Models**: `ingested_files`, `project_epistemic_items`, `project_epistemic_fts`
- **Related Findings**: `AUD-0016`, `AUD-0017`, `AUD-0020`, `CIS-AUD-0015`

### Description
Three defects were uncovered in file_ingestion.py: (1) _strip_rtf_to_text converts RTF \uN escapes (which Microsoft Word emits as UTF-16 surrogate pairs like \u-10240? -> 0xD800 for emoji/non-BMP characters) via chr(code), embedding lone surrogates that immediately crash _sanitize_section's san_txt.encode('utf-8') with an unhandled UnicodeEncodeError (HTTP 500)! (2) _open_verified_zip enforces the 80 MiB / 32 MiB uncompressed limits solely by trusting info.file_size in the untrusted ZIP central directory header, after which _parse_xlsx/_parse_docx/_parse_odt call unbounded zf.read(member)—which in Python zipfile decompresses the entire multi-GiB raw deflate stream into RAM before checking header sizes! (3) delete_ingested_file() deletes rows from ingested_files and ingested_files_fts, but NEVER unlinks unreferenced storage_path blobs on disk and NEVER retracts/supersedes the project_epistemic_items + project_epistemic_fts row created by _bind_ingested_file_to_working_memory, leaving deleted file excerpts active in project Working Memory!

### Intended vs. Observed Behavior
- **Intended**: RTF surrogate pairs must decode cleanly (or replace lone surrogates with U+FFFD without crashing), ZIP entry reads must enforce streaming byte caps independent of spoofable ZIP headers, and deleting an ingested file must clean up unreferenced disk blobs and retract its working-memory epistemic item.
- **Observed**: Uploading any Word-exported .rtf containing emoji crashes with HTTP 500; a 1–25 MiB spoofed-header .docx/.xlsx/.odt zip bomb can OOM-kill the controller; and deleted confidential files remain active in Working Memory packets.

### Root Cause
Python chr() permits 0xD800..0xDFFF surrogates while UTF-8 encoding forbids them; zipfile.ZipInfo.file_size is attacker-controlled metadata; and delete_ingested_file predated working-memory epistemic binding.

### Evidence
  - app/services/orchestration/file_ingestion.py:874-883,279 — chr(code) accepts 0xD800..0xDFFF; san_txt.encode('utf-8') raises UnicodeEncodeError.
  - app/services/orchestration/file_ingestion.py:296-335,379,429,705,1129 — checks info.file_size then calls unbounded zf.read().
  - app/services/orchestration/file_ingestion.py:1931-1953 — omits storage_path cleanup and project_epistemic_items retraction.
  - Empirically reproduced in raw/verify_cis_findings.py (verify_0036_rtf_surrogate_and_observatory_0038).

### Non-Destructive Reproduction Steps
  1. Call ingest_uploaded_file('emoji.rtf', b'{\rtf1\ansi Hello \u-10240? world}') or upload via /files/upload: crashes with unhandled UnicodeEncodeError.

### Impact
HTTP 500 crashes on standard RTF files, RAM exhaustion OOM DoS via spoofed OOXML/ODF archives, and residual confidential data in Working Memory after file deletion.

### Recommended Remediation & Regression Risks
- **Remediation**: Recombine UTF-16 surrogate pairs (encoding with 'utf-16-le', 'surrogatepass' -> decoding 'utf-16-le', 'replace') in _strip_rtf_to_text; replace zf.read() with a bounded chunked reader enforcing single-entry (32 MiB) and cumulative (80 MiB) decompressed byte budgets; and update delete_ingested_file() to mark 'file_ingest:{project_id}:{file_id}' epistemic items superseded/retracted and unlink storage_path when refcount reaches 0.
- **Regression Risks**: Ensure deduplicated files sharing the same sha256 across two projects only unlink storage_path when COUNT(*) == 0.

### Recommended Tests & Acceptance Criteria
- **Recommended Tests**:
  - Test ingesting RTF with surrogate pair \u-10240?\u-9136? decodes emoji cleanly without UnicodeEncodeError.
  - Test spoofed-header ZIP exceeding MAX_ZIP_SINGLE_ENTRY_UNCOMPRESSED_BYTES aborts cleanly with FileIngestionError at the byte cap.
  - Test delete_ingested_file removes file observations from derive_authoritative_project_state and unlinks unreferenced disk blob.
- **Acceptance Criteria**:
  - Zero surrogate crashes; streaming decompression byte limit enforced; complete epistemic + disk cleanup on file deletion.

---

## `CIS-AUD-0037` — Project/Task/Deliverable/Proposal Lifecycle Integrity Gaps: Paused/Cancelled Projects & Superseded Paths Keep Dispatching Queued Tasks, Project-Wide Deliverable Review Fallback, Non-Atomic Proposal Review & Terminal Edits, Unhandled float() 500s, and Unhashed Same-Size CAS Dedup

- **Severity**: `MEDIUM` | **Confidence**: `Confirmed` | **Verification**: `execution_traced_L4` | **Priority**: `P2` | **Effort**: `M`
- **Category**: `data_and_lifecycle_integrity` | **Subsystem**: `projects_tasks_metrics` | **Affected Feature**: `projects-paths-metrics-and-learning`
- **Files**: `app/services/projects.py:240-260`, `app/services/projects.py:438-460`, `app/services/worker.py:1175-1205`, `app/services/deliverables.py:191-219`, `app/services/deliverables.py:273-313`, `app/services/proposals.py:160-285`, `app/routes/projects.py:570-755`, `app/services/artifacts/storage.py:110-125`, `app/services/artifacts/storage.py:258-295`
- **Symbols**: `symbol:app.services.projects:update_project_status`, `symbol:app.services.projects:select_path`, `symbol:app.services.deliverables:review_deliverable`, `symbol:app.services.proposals:review_proposal`, `symbol:app.services.artifacts.storage:ArtifactStorageManager.store_bytes`
- **Routes**: `route:control_server:POST:/projects/{project_id}/metrics`, `route:control_server:POST:/projects/{project_id}/proposals/{proposal_id}/review`
- **Data Models**: `projects`, `project_paths`, `tasks`, `deliverables`, `proposals`
- **Related Findings**: `CIS-AUD-0018`

### Description
Five domain lifecycle and storage integrity gaps were identified in IQ-07: (1) pausing, cancelling, or archiving a project (or switching active project_paths via select_path) leaves queued tasks in status='queued', and worker.lease_task_for_worker() selects FROM tasks WHERE status='queued' WITHOUT joining projects or project_paths—continuing to dispatch background worker execution on paused/cancelled projects and superseded paths! (2) deliverables.review_deliverable() falls back to ANY valid artifact anywhere in the project when the deliverable's own linked artifact is missing/invalid, and link_artifact_to_deliverable() accepts arbitrary non-existent 'art-*' strings without project/existence verification; (3) proposals.review_proposal() executes multi-step approval/promotion mutations across separate transactions and permits action='edit' to retroactively rewrite already-accepted/applied/rejected proposals; (4) routes/projects.py lacks user ownership checks, omits project_id binding when mutating child stages/metrics/proposals, and calls raw float() on metric form fields (crashing with HTTP 500 ValueError on non-numeric input); and (5) ArtifactStorageManager.store_bytes() skips writing AND skips verifying content integrity when a CAS blob file of the same byte size already exists on disk!

### Intended vs. Observed Behavior
- **Intended**: Workers must only lease tasks belonging to active projects and non-superseded paths; deliverable acceptance must verify the specific linked artifact's validity and project ownership; proposal review must be atomic and reject edits on terminal statuses; route mutations must enforce project ownership/binding and return 400 on bad numeric form inputs; and CAS dedup hits should verify readability/integrity.
- **Observed**: Workers continue burning compute on cancelled/paused projects; deliverables with broken artifacts can be marked 'accepted' if any other valid artifact exists in the project; terminal proposals can be rewritten in place; and blank/non-numeric metric form values trigger HTTP 500.

### Root Cause
Cross-table invariants (project->path->task, deliverable->artifact, project->child entity) were checked locally per table rather than across foreign-key parents.

### Evidence
  - app/services/worker.py:1180 — SELECT * FROM tasks WHERE status = 'queued' without JOIN projects / project_paths.
  - app/services/deliverables.py:191-219,273-313 — project-wide fallback artifact scan and unverified 'art-*' prefix acceptance.
  - app/services/proposals.py:160-285 — action='edit' allowed on terminal proposals; multi-connection approval apply.
  - app/routes/projects.py:575,616,662,703,747 — unguarded float(...) conversions and missing child.project_id == project_id checks.

### Non-Destructive Reproduction Steps
  1. Create a project with a queued worker task, set project status to 'paused' or 'cancelled', and call lease_task_for_worker(): the worker still leases and runs the task!
  2. Submit 'abc' in a numeric field on POST /projects/{id}/metrics: crashes with unhandled ValueError (HTTP 500).

### Impact
Wasted compute and unwanted mutations on paused/cancelled projects, falsified deliverable provenance, mutable audit history on accepted proposals, and 500 errors/IDOR on project child routes.

### Recommended Remediation & Regression Risks
- **Remediation**: Join projects (p.status IN ('active', 'planning', 'in_progress')) and project_paths (pp.status != 'superseded') in lease_task_for_worker() and cancel/hold queued tasks on project cancel; bind review_deliverable strictly to its linked verified same-project artifact; wrap review_proposal in db_transaction() and block edits when status != 'pending'; verify child.project_id == project_id and wrap float() parsing in HTTP 400 validation in routes/projects.py; and verify SHA-256 on CAS dedup collisions or zero-byte partials.
- **Regression Risks**: Tests leasing standalone tasks with project_id=None must remain permitted via LEFT JOIN projects (`t.project_id IS NULL OR p.status NOT IN ('paused','cancelled','archived')`).

### Recommended Tests & Acceptance Criteria
- **Recommended Tests**:
  - Test that lease_task_for_worker skips queued tasks under paused/cancelled projects while still leasing project_id IS NULL tasks.
  - Test that review_proposal(action='edit') raises ValueError on an accepted proposal.
- **Acceptance Criteria**:
  - Paused/cancelled projects never dispatch worker tasks; deliverable provenance is artifact-specific; terminal proposals are immutable; invalid float inputs return 400.

---

## `CIS-AUD-0038` — System Observatory Defects: settings.database_path AttributeError Disabling All DB-Bloat Telemetry/Alerts, Win32 OpenProcess Handle Leak, Unresolvable NULL-Rewritten Alerts & Acknowledged-Alert Duplicate Storms, Wrong SQL Status/Key ('queued'=0, 'retry'=0.0%), and Unbounded Full-Table Rollup Scans

- **Severity**: `MEDIUM` | **Confidence**: `Confirmed` | **Verification**: `behavior_reproduced_L5` | **Priority**: `P2` | **Effort**: `M`
- **Category**: `observability_truthfulness_and_resource_leak` | **Subsystem**: `observatory` | **Affected Feature**: `system-observatory-and-alerting`
- **Files**: `app/services/observatory/collector.py:135-150`, `app/services/observatory/collector.py:270-290`, `app/services/observatory/storage.py:206-322`, `app/services/observatory/storage.py:544-628`, `app/services/observatory/alerting.py:15-45`, `app/services/observatory/analytics.py:150-185`, `app/services/observatory/analytics.py:361-376`, `app/services/observatory/analytics.py:480-492`, `app/services/operational_health.py:100-115`, `app/services/operational_health.py:250-265`
- **Symbols**: `symbol:app.services.observatory.collector:collect_controller_telemetry`, `symbol:app.services.observatory.collector:collect_process_memory_mb`, `symbol:app.services.observatory.storage:create_or_update_alert`, `symbol:app.services.observatory.storage:resolve_alert_by_key`, `symbol:app.services.observatory.analytics:get_collective_overview`
- **Routes**: `route:control_server:GET:/api/v1/observatory/overview`, `route:control_server:GET:/api/v1/system/diagnostics`
- **Data Models**: `observatory_samples`, `observatory_alerts`, `observatory_rollups_hourly`, `inference_telemetry`
- **Related Findings**: `CIS-AUD-0030`

### Description
Deep review of app/services/observatory/ and operational_health.py exposed five defects: (1) collector.py:140 accesses settings.database_path (AttributeError—actual property is settings.db_path), caught by broad try/except so controller db_size_mb and wal_size_mb are permanently None/0 and DB/WAL bloat alerts NEVER fire; meanwhile collect_process_memory_mb() calls Win32 kernel32.OpenProcess without argtypes/restype (64-bit HANDLE truncation!) or CloseHandle in finally (handle leak every 60s)! (2) create_or_update_alert() rewrites node_id='controller-local' to SQL NULL when not in infrastructure_nodes, so resolve_alert_by_key(..., node_id='controller-local') checks 'WHERE node_id = ?' (never matching NULL!) so controller alerts NEVER auto-resolve; and dedup checks only status='active', spawning a brand-new duplicate alert every 5 minutes once an operator clicks Acknowledge! (3) analytics.py queries tasks status='pending'/'running' instead of canonical 'queued'/'in_progress' (so queued tasks always show 0), reads non-existent key 'retry_overhead_pct' (so task_retry_overhead_percent is always 0.0%), and compares ISO 'T' cutoffs against space-separated SQLite datetime('now') strings ('2026-12-08T...' > '2026-12-08 ...' lexicographically, overcounting 24h windows!); and (4) rollup aggregation re-scans 7 days of raw samples every 60s while inference_telemetry has zero retention pruning.

### Intended vs. Observed Behavior
- **Intended**: Observatory collector must read settings.db_path (and -wal size), properly type and close Win32 process handles in finally, deduplicate and auto-resolve NULL/controller-local and acknowledged alerts cleanly, query canonical task statuses and normalized ISO timestamps, and bound rollup/retention queries incrementally.
- **Observed**: DB bloat alerts are completely blind; Win32 process handles leak once per minute; acknowledged alerts re-fire every 5 minutes and controller alerts never clear; overview dashboard always reports 0 queued tasks and 0.0% retry overhead; and rollup queries grow unboundedly.

### Root Cause
Swallowed AttributeError on settings.database_path, SQL NULL '=' comparison semantics, 'active'-only dedup predicate, and schema enum/timestamp drift between tasks/telemetry and analytics.py.

### Evidence
  - app/services/observatory/collector.py:139-145,277 — settings.database_path typo + OpenProcess without restype/CloseHandle finally.
  - app/services/observatory/storage.py:206-322 — rewrites unknown node_id to NULL; resolve_alert_by_key uses 'node_id = ?'; dedup filters status='active' only.
  - app/services/observatory/analytics.py:154,177,361-376,483-489 — 'pending'/'running' vs 'queued'/'in_progress'; 'retry_overhead_pct' typo; 'T' vs ' ' timestamp comparison.
  - Empirically reproduced in raw/verify_cis_findings.py (verify_0036_rtf_surrogate_and_observatory_0038): settings has db_path, not database_path, leaving db_size_mb=None.

### Non-Destructive Reproduction Steps
  1. Call collect_controller_telemetry(): observe db_size_mb is None even when qwen_collective.db is tens of megabytes.

### Impact
Silent blindness to SQLite/WAL disk exhaustion, long-running Windows HANDLE leak, alert storms after acknowledgement, and inaccurate task/latency analytics.

### Recommended Remediation & Regression Risks
- **Remediation**: Use settings.db_path in collector.py and declare ctypes wintypes.HANDLE restype/argtypes with try/finally: CloseHandle(handle); match '((node_id IS NULL AND ? IS NULL) OR node_id = ?)' in alert dedup/resolution and suppress re-creation while an acknowledged alert for the same active condition exists; fix task status enums, dict key typo, and timestamp normalization in analytics.py; and bound rollup scans to the latest rollup watermark plus prune old inference_telemetry rows.
- **Regression Risks**: None; restores intended telemetry accuracy.

### Recommended Tests & Acceptance Criteria
- **Recommended Tests**:
  - Test collect_controller_telemetry() reports positive db_size_mb.
  - Test create_or_update_alert + acknowledge + re-evaluate updates existing acknowledged alert without creating duplicates, and resolve_alert_by_key resolves controller-local alerts.
- **Acceptance Criteria**:
  - Accurate db_size_mb/wal_size_mb, zero Win32 handle leaks, clean alert lifecycle, and accurate queued/retry metrics.

---

## `CIS-AUD-0039` — Fake Local-Only Remote Capability Verification & Hardcoded 4-Node Sync Allowlist in infrastructure.py, Broken Windows Backup/Rotation PowerShell Scripts, and Plaintext Node/Backend Tokens in Database Backups

- **Severity**: `MEDIUM` | **Confidence**: `Confirmed` | **Verification**: `execution_traced_L4` | **Priority**: `P2` | **Effort**: `M`
- **Category**: `operational_truthfulness_and_scripts` | **Subsystem**: `machines_infrastructure` | **Affected Feature**: `fleet-machines-and-infrastructure`
- **Files**: `app/services/infrastructure.py:175-210`, `app/services/infrastructure.py:704-826`, `scripts/backup-windows.ps1:11-83`, `scripts/rotate-credentials.ps1:70-82`, `app/database.py:118-125`, `app/database.py:195-205`
- **Symbols**: `symbol:app.services.infrastructure:sync_from_existing_machines_and_vps`, `symbol:app.services.infrastructure:discover_node_capabilities`, `symbol:app.services.infrastructure:verify_capability`
- **Routes**: `route:control_server:GET:/infrastructure`, `route:control_server:POST:/infrastructure/nodes/{node_id}/discover`, `route:control_server:POST:/infrastructure/capabilities/{capability_id}/verify`
- **Data Models**: `infrastructure_nodes`, `infrastructure_capabilities`, `infrastructure_verifications`, `inference_backends`, `vps_nodes`
- **Related Findings**: `F-17`, `AUD-04`, `CIS-AUD-0005`, `CIS-AUD-0024`

### Description
Operational review of infrastructure.py and scripts/* uncovered four defects: (1) infrastructure.discover_node_capabilities() sends ZERO network requests yet unconditionally stamps all capabilities on a VPS node 'discovered' (and silently no-ops for machines-table workers); (2) verify_capability() runs Python compile(), socket(), and os.access(settings.knowledge_dir) LOCALLY on the Windows controller even when verifying a remote Linux worker node, stamping remote capabilities 'verified'; (3) sync_from_existing_machines_and_vps() hardcodes WHERE id IN ('desktop-worker-01', 'qwen-laptop', 'pi-brain', 'qwen-vps')—preventing any new machine added via /machines/add ('node-<hex>') from ever syncing into infrastructure_nodes or becoming scheduler-eligible! (4) scripts/backup-windows.ps1 omits artifacts/, evidence/, and manifest.json (producing legacy zips incompatible with backup.py and re-introducing F-17), scripts/rotate-credentials.ps1 omits Set-Location $ProjectRoot and load_dotenv(override=True) (hashing the old env password when QC_ADMIN_PASSWORD is set), and qwen_collective.db stores inference_backends.api_key and vps_nodes.auth_token in plaintext inside every backup archive.

### Intended vs. Observed Behavior
- **Intended**: Remote capability discovery/verification must inspect actual worker heartbeat attestations or probe the target node remotely, all non-retired registered machines must sync into infrastructure_nodes, PowerShell backup/rotation scripts must delegate to canonical backup.py with deterministic CWD/env override, and secret handling in backups must be encrypted or accurately documented/ACL-restricted.
- **Observed**: Remote offline Linux workers can be marked 'verified' from local Windows checks; newly added machines never enter infrastructure_nodes; scheduled Windows backups cannot be restored by backup.py; and credential rotation can re-hash stale passwords.

### Root Cause
Early Stage-2 stub logic in infrastructure.py and legacy PowerShell scripts were never updated when M13 CAS artifacts, backup.py, and the dynamic machine wizard landed.

### Evidence
  - app/services/infrastructure.py:179,200 — hardcoded 4-node ID allowlist.
  - app/services/infrastructure.py:704-826 — no network call in discover_node_capabilities; local controller checks in verify_capability.
  - scripts/backup-windows.ps1:11-83 & scripts/rotate-credentials.ps1:70-82 — missing artifacts/manifest.json and missing override=True / Set-Location.

### Non-Destructive Reproduction Steps
  1. Register a new machine via /machines/add (assigned ID 'node-abc123') and visit GET /infrastructure: 'node-abc123' is excluded by the hardcoded WHERE id IN (...) clause.

### Impact
Falsified remote capability provenance, broken onboarding of new fleet machines into the scheduler, unrestorable scheduled Windows backups, and faulty password rotation.

### Recommended Remediation & Regression Risks
- **Remediation**: Remove the hardcoded 4-node allowlist in sync_from_existing_machines_and_vps (syncing all non-retired machines); bind remote capability verification to authenticated worker heartbeat capability reports or real remote probes; update scripts/backup-windows.ps1 to invoke 'python -m app.services.backup create'; fix Set-Location and override=True in scripts/rotate-credentials.ps1; and encrypt at-rest API tokens with Fernet(QC_SECRET_KEY) or enforce strict archive ACLs and accurate backup.py docstrings.
- **Regression Risks**: Verify existing seed nodes continue syncing identically without duplicates.

### Recommended Tests & Acceptance Criteria
- **Recommended Tests**:
  - Test registering 'node-custom01' in machines and calling sync_from_existing_machines_and_vps() inserts 'node-custom01' into infrastructure_nodes.
  - Test verify_capability() on a remote offline worker does not stamp 'verified' from local controller checks.
- **Acceptance Criteria**:
  - All active machines sync to infrastructure_nodes; remote capabilities verified truthfully; Windows PowerShell scripts aligned with canonical backup/auth tooling.

---

## `CIS-AUD-0040` — Prior-Audit Reassessment, Repair Hazard Warning on AUD-0010 (Shadowed First Definition Is the Stage-7 Compliant Implementation!), False-Positive Closure (AUD-0022, AUD-0002 Partial), Stale Baseline Test Diagnosis (AUD-0034), and Dead-Code / Mutating-GET Hygiene

- **Severity**: `LOW` | **Confidence**: `Confirmed` | **Verification**: `execution_traced_L4` | **Priority**: `P2` | **Effort**: `S`
- **Category**: `prior_audit_reassessment_and_architecture_hygiene` | **Subsystem**: `knowledge_memory` | **Affected Feature**: `knowledge-vault-and-epistemic-memory`
- **Files**: `app/services/knowledge_store.py:807-812`, `app/services/knowledge_store.py:896-910`, `vps_agent/capabilities.py:125-135`, `app/services/hardware_probe.py:165-170`, `tests/test_migration_robustness_and_backup.py:240-283`, `app/routes/infrastructure.py:22-35`, `app/routes/studio.py:115-165`, `vps_agent/agent.py:90-115`, `app/services/orchestration/acceptance_harness.py:1-60`
- **Symbols**: `symbol:app.services.knowledge_store:record_contradiction`, `symbol:vps_agent.capabilities:_probe_ollama_models`
- **Routes**: `route:control_server:GET:/infrastructure`, `route:control_server:GET:/studio`
- **Data Models**: `knowledge_records`, `knowledge_conflicts`, `software_review_items`
- **Related Findings**: `AUD-0002`, `AUD-0010`, `AUD-0022`, `AUD-0034`

### Description
Phase 10 reassessment of prior audit findings and Phase 8 dead-code/hygiene classification established five high-value corrections and architectural cleanups: (1) CRITICAL REPAIR HAZARD ON AUD-0010 (knowledge_store.py duplicate record_contradiction): the SHADOWED first definition (lines 807-809) delegates to Stage-7 governance-compliant record_knowledge_conflict() (demoting trust_tier so contradicted records stop entering trusted context!), whereas the ACTIVE second definition (lines 896-910) is an obsolete pre-Stage-7 stub that leaves trust_tier='reusable' and skips knowledge_conflicts! Repairing AUD-0010 by deleting the first definition would silently break Stage-7 epistemic safety—RT-C2 MUST keep the first (adapting signature compatibility) and delete the second! (2) AUD-0022 (Bandit B310 urlopen file:// scheme in vps_agent/capabilities.py:129) is a confirmed FALSE POSITIVE (URL is hardcoded literal 'http://127.0.0.1:11434/api/tags'); (3) AUD-0002 correction: hardware_probe.py:167 already uses RejectPolicy()—only protected_repo_verifier.py:1569 still uses AutoAddPolicy(); (4) AUD-0034 baseline failure in test_migration_robustness_and_backup.py is a stale test assertion after software_review_items moved into canonical migrations.py:2538 (plus a hardcoded external developer path at lines 277-279); and (5) IQ-10 classified all 85 CIS potentially_orphaned symbols: 60 are active closures/JS IIFE/test/CLI false positives, while 25 are unwired experimental prototypes living inside production packages (Stage1SocketServer, PipelineStageRunner, LocalSplitPipelineEngine, PyTorchPagedKVAdapter, ApiSearchProvider, and the 1,636-line synthetic acceptance_harness.py), alongside state-mutating/SSH-opening GET routes (GET /infrastructure, GET /studio*) and thread-unsafe shared requests.Session in VPSWorkerAgent.

### Intended vs. Observed Behavior
- **Intended**: Prior audit repair tasks must apply the governance-correct duplicate resolution, close verified false positives, update stale test assertions, relocate test-only harnesses out of app/services/, keep HTTP GET routes side-effect-free, and use per-thread HTTP sessions in VPSWorkerAgent.
- **Observed**: Uninformed cleanup of AUD-0010 risks keeping the broken stub; test_migration_robustness_and_backup.py fails due to stale table-absence assertion and hardcoded external path; GET /studio opens outbound SSH probes on page load; and 1,636-line acceptance_harness.py bloats production app/services/orchestration/.

### Root Cause
Static lint tools (ruff F811, Bandit B310) report syntactic symptoms without semantic governance or constant-value context.

### Evidence
  - app/services/knowledge_store.py:807-809 vs 896-910 — first record_contradiction calls Stage-7 record_knowledge_conflict; second bypasses trust_tier demotion.
  - vps_agent/capabilities.py:129 — literal 'http://127.0.0.1:11434/api/tags'.
  - tests/test_migration_robustness_and_backup.py:248,277-279 vs app/migrations.py:2538.
  - IQ-10 classification of all 85 potentially_orphaned symbols in CIS.

### Non-Destructive Reproduction Steps
  1. Compare lines 807-809 and lines 896-910 of app/services/knowledge_store.py and inspect tests/test_stage07_knowledge_governance.py.

### Impact
Prevents an epistemic-governance regression during AUD-0010 repair, eliminates wasted effort on false positives, explains standing migration test failures, and provides an exact verified dead-code cleanup inventory.

### Recommended Remediation & Regression Risks
- **Remediation**: Delete the second record_contradiction stub (lines 896-910) while preserving Stage-7 record_knowledge_conflict delegation (supporting optional notes kwarg); mark AUD-0022 false-positive closed; update test_migration_robustness_and_backup.py assertions and remove hardcoded external paths; move acceptance_harness.py to tests/benchmarks/; remove DB writes/SSH calls from GET /infrastructure and GET /studio; and use thread-local requests.Session in VPSWorkerAgent.
- **Regression Risks**: Verify callers of record_contradiction(existing_id, new_id, notes=...) map cleanly to record_knowledge_conflict.

### Recommended Tests & Acceptance Criteria
- **Recommended Tests**:
  - Test that calling record_contradiction demotes trust_tier and inserts a row into knowledge_conflicts.
- **Acceptance Criteria**:
  - AUD-0010 repaired without losing Stage-7 trust demotion; stale migration test updated; GET routes idempotent.
