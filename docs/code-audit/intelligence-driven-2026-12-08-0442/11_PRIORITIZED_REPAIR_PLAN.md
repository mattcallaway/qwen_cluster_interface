# 11 — Prioritized Actionable Repair Plan (`Categories A .. H`)

This plan organizes all **`40` `CIS-AUD-*` findings** into **`24` dependency-ordered repair tasks (`CIS-RT-A1` .. `CIS-RT-H1`)** across Phase 16 Categories `A..H`. *(Do not execute automatically without user approval on a dedicated repair branch.)*

## Quick-Win & Decision Matrix

| Task ID | Cat | Priority | Effort | Risk | Quick Win? | Design Decision? | Findings Covered | Title |
|---|---|---|---|---|---|---|---|---|
| `CIS-RT-A1` | `A` | **P0** | `S` | `Low` | Yes | No | `CIS-AUD-0001` | Eliminate SSH Probe %ENV_VAR% Secret Exfiltration, File Oracle & SSRF Bypass |
| `CIS-RT-A2` | `A` | **P0** | `M` | `Medium` | No | No | `CIS-AUD-0002`, `CIS-AUD-0029` | Revoke Worker Bearer Token (node:*) Access to Human Governance, Approval, Work Mode, Studio, Watch, Files & Global Artifact Endpoints + Centralize Constant-Time Throttled API Auth |
| `CIS-RT-A3` | `A` | **P0** | `M` | `Medium` | No | Yes | `CIS-AUD-0003`, `CIS-AUD-0006` | Gate Unsandboxed Host Execution in Work Mode Compositional DAG & Unify Canonical Workspace Confinement |
| `CIS-RT-A4` | `A` | **P0** | `M` | `Low` | Yes | No | `CIS-AUD-0004`, `CIS-AUD-0011`, `CIS-AUD-0014`, `CIS-AUD-0016` | Close Cross-Tenant Private/Revoked Artifact IDOR, Knowledge Vault Traversal, Private Knowledge Leak & Stored XSS in research/index.html |
| `CIS-RT-A5` | `A` | **P0** | `S` | `Low` | Yes | No | `CIS-AUD-0005`, `CIS-AUD-0024` | Fix Backup Restore Stale WAL Replay Corruption, Enforce Admin Role on Restore, and Restore Functional Offline Production CLI |
| `CIS-RT-A6` | `A` | **P1** | `M` | `Medium` | No | Yes | `CIS-AUD-0007`, `CIS-AUD-0009`, `CIS-AUD-0012`, `CIS-AUD-0015` | Lock Down Outbound SSRF Across Software Studio (sandbox_host), Inference Routing (send_chat_completion), Research Browser Proxy (<-loopback>), and Chunked Upload Middleware |
| `CIS-RT-B1` | `B` | **P0** | `S` | `Low` | Yes | No | `CIS-AUD-0008` | Unblock Port 8091 in network_security.py & Sanitize GPU Worker Cancel Path |
| `CIS-RT-B2` | `B` | **P0** | `S` | `Low` | Yes | No | `CIS-AUD-0022` | Fix Deterministic Cross-Module Contract Crashes in Working Memory, Protected Verifier, and Work Mode Deliverable Synthesis |
| `CIS-RT-B3` | `B` | **P1** | `S` | `Low` | Yes | No | `CIS-AUD-0028`, `CIS-AUD-0036` | Sanitize Artifacts FTS5 MATCH Queries, Fix RTF UTF-16 Surrogate Crash & Enforce Streaming ZIP Decompression Caps |
| `CIS-RT-B4` | `B` | **P1** | `M` | `Medium` | No | No | `CIS-AUD-0019` | Enable Cross-Platform Linux Process Supervision in vps_agent/bounded_process.py & Mask Worker Credentials Inside Sandboxes |
| `CIS-RT-B5` | `B` | **P1** | `M` | `Low` | No | No | `CIS-AUD-0025`, `CIS-AUD-0026` | Synchronize PagedKVStore Disk Eviction With PrefixRadixTree & Fix pipeline_cluster_stages SQL Column Mismatch |
| `CIS-RT-C1` | `C` | **P1** | `M` | `Medium` | No | No | `CIS-AUD-0010`, `CIS-AUD-0013`, `CIS-AUD-0034` | Unify Research Checkpoint Run Creation (Fix FK Drops), Fix Citation Entailment Grouping/Provenance, and Align Coverage/Currency Contracts |
| `CIS-RT-C2` | `C` | **P0** | `M` | `Medium` | No | No | `CIS-AUD-0017` | Fix VPSWorkerAgent Offline Buffer 409/404 Deadlock & HTTP 403 Credential Self-Brick Livelock |
| `CIS-RT-C3` | `C` | **P1** | `M` | `Low` | No | No | `CIS-AUD-0023`, `CIS-AUD-0035` | Terminate Infinite EVALUATING Orchestrator Loops, Bind Work Mode Approvals to Input Digests, Fix Post-Write Lease Globs & Planner Coverage Check |
| `CIS-RT-C4` | `C` | **P1** | `S` | `Low` | Yes | No | `CIS-AUD-0030` | Repair Broken UI-to-Backend Contracts (/observatory CSRF, /projects Promote URL, /knowledge Modal, /tasks Filter, Topbar Context) |
| `CIS-RT-C5` | `C` | **P2** | `M` | `Low` | No | No | `CIS-AUD-0031`, `CIS-AUD-0032`, `CIS-AUD-0033` | Isolate Standalone Chat Sessions, Migrate Context Packet to M13 Artifacts With Token-Budget Compliance, and Fix OpenAI Payload & Model-Specific Probe Routing |
| `CIS-RT-C6` | `C` | **P2** | `M` | `Low` | No | No | `CIS-AUD-0038`, `CIS-AUD-0039` | Repair Observatory DB-Bloat Telemetry, Win32 Handle Closure, Alert Auto-Resolution/Dedup, Analytics Queries, and Truthful Fleet Sync/Scripts |
| `CIS-RT-D1` | `D` | **P0** | `M` | `Medium` | No | No | `CIS-AUD-0018`, `CIS-AUD-0037` | Make Worker Lease Claim Atomic (CAS), Increment attempt_count Fencing, Require Active Non-Expired lease_id Before Artifact Writes, and Gate Paused/Cancelled Projects |
| `CIS-RT-D2` | `D` | **P1** | `M` | `Medium` | No | No | `CIS-AUD-0020`, `CIS-AUD-0021` | Serialize Orchestrator Ticks & Work Mode Advances via Atomic 'running' Claims, Preserve Studio Rollback Snapshots, and Add Busy-Slot Reservation to qc_gpu_worker |
| `CIS-RT-D3` | `D` | **P1** | `M` | `Low` | No | No | `CIS-AUD-0027` | Eliminate All 80+ SQLite Connection Leak Sites Across app/ & Offload Blocking I/O From async def Route Handlers |
| `CIS-RT-E1` | `E` | **P2** | `M` | `Low` | Yes | Yes | `CIS-AUD-0040`, `CIS-AUD-0026` | Safely Resolve AUD-0010 Preserving Stage-7 record_knowledge_conflict Governance, Relocate Test-Only Harnesses Out of app/services/, and Make HTTP GET Routes Side-Effect-Free |
| `CIS-RT-F1` | `F` | **P2** | `S` | `Low` | No | Yes | `CIS-AUD-0026`, `CIS-AUD-0034`, `CIS-AUD-0039` | Harden At-Rest Secret Storage in SQLite/Backups, Fail Closed on Missing Stage-1 HMAC Secret, and Sync VPS Retrieval Worker Manifest |
| `CIS-RT-G1` | `G` | **P1** | `M` | `Low` | Yes | No | `CIS-AUD-0001`, `CIS-AUD-0002`, `CIS-AUD-0003`, `CIS-AUD-0004`, `CIS-AUD-0005`, `CIS-AUD-0006`, `CIS-AUD-0008`, `CIS-AUD-0010`, `CIS-AUD-0011`, `CIS-AUD-0013`, `CIS-AUD-0014`, `CIS-AUD-0016`, `CIS-AUD-0022`, `CIS-AUD-0025`, `CIS-AUD-0026`, `CIS-AUD-0027`, `CIS-AUD-0028`, `CIS-AUD-0030`, `CIS-AUD-0036`, `CIS-AUD-0038`, `CIS-AUD-0040` | Promote Phase 12 CIS Reproduction Harness Into Permanent Regression Tests & Fix Stale Migration Test Assertion |
| `CIS-RT-H1` | `H` | **P3** | `S` | `Low` | Yes | No | `CIS-AUD-0040` | Enhance CIS JS IIFE / Python Closure Call Resolution & Re-Verify Incremental Index After Remediation |

---

## Category A — Immediate Security & Data-Safety Fixes

### `CIS-RT-A1` — Eliminate SSH Probe %ENV_VAR% Secret Exfiltration, File Oracle & SSRF Bypass
- **Findings**: `CIS-AUD-0001`
- **Priority**: `P0` | **Effort**: `S` | **Risk**: `Low` | **Quick Win**: `Yes` | **Depends On**: *(none — ready immediately)*
- **Target Files**: `app/services/hardware_probe.py`, `app/routes/machines.py`
- **Scope & Approach**: Remove os.path.expandvars() on user-supplied ssh_key_path, confine SSH keys to an explicit allowlisted directory (or pre-registered key IDs) rejecting traversal/symlinks, strip host paths from error responses, and enforce validate_probe_target(host, port) on POST /api/machines/probe/ssh.
- **Verification Plan**: pytest test asserting '%QC_SECRET_KEY%' and '$QC_SECRET_KEY' in ssh_key_path are rejected without expansion or path echoing, and loopback/link-local SSH probe targets are blocked.
- **Acceptance Criteria**:
  - Zero environment variable expansion on caller-supplied SSH key paths.
  - validate_probe_target(host, port) enforced before SSH socket connect.

### `CIS-RT-A2` — Revoke Worker Bearer Token (node:*) Access to Human Governance, Approval, Work Mode, Studio, Watch, Files & Global Artifact Endpoints + Centralize Constant-Time Throttled API Auth
- **Findings**: `CIS-AUD-0002`, `CIS-AUD-0029`
- **Priority**: `P0` | **Effort**: `M` | **Risk**: `Medium` | **Quick Win**: `No` | **Depends On**: *(none — ready immediately)*
- **Target Files**: `app/auth.py`, `app/routes/orchestration.py`, `app/routes/deliverables.py`, `app/routes/files.py`, `app/routes/work.py`, `app/routes/studio.py`, `app/routes/watches.py`, `app/routes/chat.py`, `app/routes/knowledge.py`, `app/routes/observatory.py`, `app/routes/inference.py`
- **Scope & Approach**: Restrict verify_worker_token() strictly to /api/v1/workers/* (plus a lease-bound worker artifact upload route if needed); delete 'node:*', 'worker:*', and 'operator*' superuser bypasses in deliverables.py; and replace all 6 raw 'token == settings.admin_password' checks with a centralized app/auth.py helper using secrets.compare_digest() and shared failed-auth rate limiting.
- **Verification Plan**: Security matrix test sending a valid worker Bearer token across all 61 orchestration/deliverables/files/work/studio/watches endpoints and asserting HTTP 403, plus brute-force rate-limit test on invalid Bearer tokens.
- **Acceptance Criteria**:
  - Worker tokens cannot access any human governance, plan, approval, Work Mode, Studio, Watch, Files, or non-leased Artifact routes.
  - Zero prefix-based ('operator*') or non-constant-time password comparisons remain.

### `CIS-RT-A3` — Gate Unsandboxed Host Execution in Work Mode Compositional DAG & Unify Canonical Workspace Confinement
- **Findings**: `CIS-AUD-0003`, `CIS-AUD-0006`
- **Priority**: `P0` | **Effort**: `M` | **Risk**: `Medium` | **Quick Win**: `No` | **Depends On**: *(none — ready immediately)*
- **Target Files**: `app/services/orchestration/compositional_dag.py`, `app/services/orchestration/work_mode.py`, `app/services/orchestration/tool_catalogue.py`, `app/services/orchestration/software_studio.py`, `app/services/orchestration/standing_watch.py`
- **Architectural Decision Required**: Decide whether Work Mode Tier-1 test runs should pause for Tier-2 human approval on the controller host OR dispatch automatically to an isolated remote sandbox runner.
- **Scope & Approach**: Elevate local pytest/unittest/doctest execution to Tier 2+ (requires_human_approval=True unless routed to an isolated sandbox worker) and restrict Tier-1 git flags (banning --ext-diff, --output, -c, --exec); unify all 4 workspace validators on a single helper enforcing QC_ALLOWED_WORKSPACE_ROOTS, bidirectional exclusion of controller_repo_root and settings.data_dir, and Windows NTFS junction/reparse-point detection.
- **Verification Plan**: Verify compile_compositional_dag marks pytest/unittest Tier 2+ and unified confinement rejects <repo>, <repo>/app, <data_dir>, symlinks, and NTFS junctions.
- **Acceptance Criteria**:
  - Zero Tier-1 unapproved host code execution paths.
  - Live controller app/ directory rejected across Work Mode, Studio, Watch, and tool_catalogue.

### `CIS-RT-A4` — Close Cross-Tenant Private/Revoked Artifact IDOR, Knowledge Vault Traversal, Private Knowledge Leak & Stored XSS in research/index.html
- **Findings**: `CIS-AUD-0004`, `CIS-AUD-0011`, `CIS-AUD-0014`, `CIS-AUD-0016`
- **Priority**: `P0` | **Effort**: `M` | **Risk**: `Low` | **Quick Win**: `Yes` | **Depends On**: `CIS-RT-A2`
- **Target Files**: `app/routes/deliverables.py`, `app/services/artifacts/service.py`, `app/templates/research/index.html`, `app/services/knowledge.py`, `app/services/knowledge_store.py`
- **Scope & Approach**: Enforce _verify_artifact_access_or_raise, _user_can_access_project, and non-revoked checks across all deliverables SSR POST routes and create_project_from_artifact; replace inline onclick JS string interpolations in research/index.html with data-* attributes + http/https href filtering + correct list_claims field bindings; enforce Path.is_relative_to + .md extension + symlink skipping in knowledge.py; and default unscoped list/search_knowledge_records(project_id=None) to scope='collective' with SQL-joined FTS scoping.
- **Verification Plan**: Cross-user IDOR tests on /deliverables/{id}/*, XSS rendering tests on research/index.html with apostrophe/script titles, traversal tests on list_all_notes(category='../..'), and unscoped private knowledge isolation tests.
- **Acceptance Criteria**:
  - Private/revoked artifacts and private project knowledge cannot be read or linked across users/projects.
  - Zero inline onclick untrusted JS interpolations in research/index.html; zero path traversal in knowledge.py.

### `CIS-RT-A5` — Fix Backup Restore Stale WAL Replay Corruption, Enforce Admin Role on Restore, and Restore Functional Offline Production CLI
- **Findings**: `CIS-AUD-0005`, `CIS-AUD-0024`
- **Priority**: `P0` | **Effort**: `S` | **Risk**: `Low` | **Quick Win**: `Yes` | **Depends On**: *(none — ready immediately)*
- **Target Files**: `app/services/backup.py`
- **Scope & Approach**: Check exclusive lock/offline DB state before restore, stage pre-restore DB + -wal + -shm into rollback backup, explicitly delete qwen_collective.db-wal and qwen_collective.db-shm before copying restored DB and opening verification connection, fix double-counted DB file stats, verify users.role == 'admin' on session_token restore, and add offline admin password / OperatorAuthority authorization to 'python -m app.services.backup restore --allow-production-overwrite'.
- **Verification Plan**: Re-run verify_0005_backup_restore_stale_wal_replay scenario asserting clean PRAGMA integrity_check and exact pre-backup rows, plus CLI subprocess test for --allow-production-overwrite.
- **Acceptance Criteria**:
  - Restoring over a WAL-mode data directory never replays stale -wal frames or corrupts SQLite.
  - Non-admin session tokens rejected; offline CLI production restore works cleanly.

### `CIS-RT-A6` — Lock Down Outbound SSRF Across Software Studio (sandbox_host), Inference Routing (send_chat_completion), Research Browser Proxy (<-loopback>), and Chunked Upload Middleware
- **Findings**: `CIS-AUD-0007`, `CIS-AUD-0009`, `CIS-AUD-0012`, `CIS-AUD-0015`
- **Priority**: `P1` | **Effort**: `M` | **Risk**: `Medium` | **Quick Win**: `No` | **Depends On**: `CIS-RT-B1`
- **Target Files**: `app/routes/studio.py`, `app/services/orchestration/software_studio.py`, `app/services/orchestration/protected_repo_verifier.py`, `app/services/inference.py`, `app/services/research/browser.py`, `app/services/research/retrieval.py`, `app/services/research/providers/api_provider.py`, `app/services/research/providers/searxng.py`, `app/services/upload_security.py`, `app/routes/orchestration.py`, `app/routes/research.py`
- **Architectural Decision Required**: Confirm how trusted Studio verifier nodes should be registered/pinned (e.g. infrastructure_nodes allowlist + RejectPolicy known_hosts rather than caller-supplied sandbox_host).
- **Scope & Approach**: Ban arbitrary caller sandbox_host in Studio, enforce RejectPolicy + SSHClient.close() in finally, and avoid sending receipt HMAC secrets to untrusted peers; validate endpoint_url before DB insert in create_backend/update_backend and use safe_execute_http in send_chat_completion; set proxy bypass='<-loopback>' in Playwright and enforce allowed_ports in PinningSyncBackend; re-raise PayloadTooLargeError in _body() helpers, add Connection: close on chunked 413s, and add /api/v1/files/upload to MULTIPART_UPLOAD_PATHS.
- **Verification Plan**: Unit + ASGI tests covering Studio host allowlisting, rejected inference backend non-persistence, Chromium '<-loopback>' config, port-checked redirects, and chunked >10MB 413 responses.
- **Acceptance Criteria**:
  - Zero unvalidated/unpinned outbound HTTP or SSH connections; oversized chunked requests deterministically return HTTP 413.

---

## Category B — Runtime Crash & Broken Execution Fixes

### `CIS-RT-B1` — Unblock Port 8091 in network_security.py & Sanitize GPU Worker Cancel Path
- **Findings**: `CIS-AUD-0008`
- **Priority**: `P0` | **Effort**: `S` | **Risk**: `Low` | **Quick Win**: `Yes` | **Depends On**: *(none — ready immediately)*
- **Target Files**: `app/services/network_security.py`, `app/services/inference.py`
- **Scope & Approach**: Add port 8091 to ALLOWED_LOCALHOST_PORTS (and ALLOWED_INFERENCE_PORTS if LAN GPU workers are used), validate request_id against ^[A-Za-z0-9._-]{1,128}$, and catch RequestException cleanly in cancel_gpu_worker_request.
- **Verification Plan**: Re-run verify_0008_port_8091_self_block asserting validate_endpoint_url('http://127.0.0.1:8091', allow_localhost=True) returns True and offline daemon returns clean dict without HTTP 500.
- **Acceptance Criteria**:
  - Controller status and <50ms cancel endpoints communicate cleanly with qc_gpu_worker on port 8091.

### `CIS-RT-B2` — Fix Deterministic Cross-Module Contract Crashes in Working Memory, Protected Verifier, and Work Mode Deliverable Synthesis
- **Findings**: `CIS-AUD-0022`
- **Priority**: `P0` | **Effort**: `S` | **Risk**: `Low` | **Quick Win**: `Yes` | **Depends On**: *(none — ready immediately)*
- **Target Files**: `app/services/orchestration/working_memory.py`, `app/services/orchestration/protected_repo_verifier.py`, `app/services/orchestration/work_mode.py`
- **Scope & Approach**: Pass expected_format and read trunc_check['reason'] in working_memory.py:1676-1683; fix 2-tuple unpack of load_protected_holdout_suite at protected_repo_verifier.py:839 and sum multi-file unittest counts across all observations; and pass name=..., description=... to deliverables.create_deliverable in work_mode.py:1658.
- **Verification Plan**: Unit tests directly executing all 4 call sites without TypeError, KeyError, or ValueError.
- **Acceptance Criteria**:
  - All 4 cross-module boundaries pass runtime contract tests.

### `CIS-RT-B3` — Sanitize Artifacts FTS5 MATCH Queries, Fix RTF UTF-16 Surrogate Crash & Enforce Streaming ZIP Decompression Caps
- **Findings**: `CIS-AUD-0028`, `CIS-AUD-0036`
- **Priority**: `P1` | **Effort**: `S` | **Risk**: `Low` | **Quick Win**: `Yes` | **Depends On**: *(none — ready immediately)*
- **Target Files**: `app/services/artifacts/service.py`, `app/services/orchestration/file_ingestion.py`
- **Scope & Approach**: Tokenize/quote search_query safely before artifacts_fts MATCH (with LIKE fallback); decode UTF-16 surrogate pairs safely in _strip_rtf_to_text; stream ZIP entries with hard 32 MiB entry / 80 MiB total byte counters instead of trusting ZIP headers + zf.read(); and retract working-memory epistemic items + unlink unreferenced CAS blobs in delete_ingested_file.
- **Verification Plan**: Tests searching 'report.pdf' and 'a-b' in list_artifacts, ingesting emoji RTFs, rejecting spoofed-header ZIP bombs, and verifying epistemic retraction on delete.
- **Acceptance Criteria**:
  - Zero FTS5 syntax 500s on /deliverables; zero RTF surrogate crashes; bounded RAM on spoofed OOXML/ODF archives.

### `CIS-RT-B4` — Enable Cross-Platform Linux Process Supervision in vps_agent/bounded_process.py & Mask Worker Credentials Inside Sandboxes
- **Findings**: `CIS-AUD-0019`
- **Priority**: `P1` | **Effort**: `M` | **Risk**: `Medium` | **Quick Win**: `No` | **Depends On**: *(none — ready immediately)*
- **Target Files**: `vps_agent/bounded_process.py`, `vps_agent/executor.py`, `scripts/qwen-sandbox-runner.py`
- **Scope & Approach**: Dispatch WindowsJob only when os.name == 'nt' and use POSIX process-group / cgroup / bubblewrap supervision on Linux so Class B script tasks succeed instead of failing with exit_code=126; mask /etc/qwen-collective (--tmpfs) and isolate worker_token.json permissions from task subprocesses.
- **Verification Plan**: Linux/POSIX and Windows subprocess tree-kill and credential-isolation tests.
- **Acceptance Criteria**:
  - Class B bounded subprocesses execute and enforce timeouts on both Linux and Windows without exposing worker tokens.

### `CIS-RT-B5` — Synchronize PagedKVStore Disk Eviction With PrefixRadixTree & Fix pipeline_cluster_stages SQL Column Mismatch
- **Findings**: `CIS-AUD-0025`, `CIS-AUD-0026`
- **Priority**: `P1` | **Effort**: `M` | **Risk**: `Low` | **Quick Win**: `No` | **Depends On**: *(none — ready immediately)*
- **Target Files**: `app/services/paged_kv/store.py`, `app/services/paged_kv/manager.py`, `app/services/paged_kv/hasher.py`, `app/services/pipeline_parallel/topology.py`, `app/services/inference.py`
- **Scope & Approach**: Skip ref_count > 0 pages, evict by LRU, and prune PrefixRadixTree (plus gracefully truncate matched_blocks on missing disk pages) in paged_kv; preserve shared ancestors in remove_branch; and query actual M19 columns (stage_id, COUNT(*), MAX(layer_end)) in topology.py while fixing/removing non-existent stage1_worker.py launch instructions.
- **Verification Plan**: Re-run verify_0025 and verify_0026 checks asserting zero ValueError after disk quota eviction and real DB rows returned from pipeline_cluster_stages.
- **Acceptance Criteria**:
  - Disk-quota eviction never crashes subsequent prefix matches; pipeline_cluster_stages queries succeed without OperationalError.

---

## Category C — Functional & Business-Logic Repairs

### `CIS-RT-C1` — Unify Research Checkpoint Run Creation (Fix FK Drops), Fix Citation Entailment Grouping/Provenance, and Align Coverage/Currency Contracts
- **Findings**: `CIS-AUD-0010`, `CIS-AUD-0013`, `CIS-AUD-0034`
- **Priority**: `P1` | **Effort**: `M` | **Risk**: `Medium` | **Quick Win**: `No` | **Depends On**: *(none — ready immediately)*
- **Target Files**: `app/services/orchestration/research_checkpoint.py`, `app/services/research/search.py`, `app/services/research/citations.py`, `app/services/research/synthesis.py`, `app/services/research/repair.py`, `app/services/research/coverage.py`, `app/services/research/entailment.py`, `app/services/research/sources.py`, `app/migrations.py`
- **Scope & Approach**: Create a real research_runs parent record in execute_research_checkpoint, inspect subject/statement/summary in evaluate_research_need, and stop auto-promoting single-sentence scrapes to 'supported'; entailment-check every occurrence of single and comma-grouped [1, 2] markers, eliminate modulo fallback citation fabrication, fix record_citations & repair.py bibliography formatting; fix '(?<!\w)\$' currency regex, reliability_score/CORROBORATED mapping, project-scoped get_source_versions, and wire ResearchSecurityScanner.
- **Verification Plan**: End-to-end research checkpoint + report synthesis test verifying persisted research_queries/sources/citations, rejected '[1, 2]' unsupported claims, and caught '$500' vs '$900' contradictions.
- **Acceptance Criteria**:
  - Zero FK drops in research checkpoints; 100% of citation markers entailment-checked; currency contradictions detected.

### `CIS-RT-C2` — Fix VPSWorkerAgent Offline Buffer 409/404 Deadlock & HTTP 403 Credential Self-Brick Livelock
- **Findings**: `CIS-AUD-0017`
- **Priority**: `P0` | **Effort**: `M` | **Risk**: `Medium` | **Quick Win**: `No` | **Depends On**: `CIS-RT-D1`
- **Target Files**: `vps_agent/agent.py`, `app/services/worker.py`, `app/routes/worker.py`
- **Scope & Approach**: Pop/mark terminal 404/409/410 and lease-mismatch 403 items as reconciled in flush_offline_buffer so FIFO replay advances; stop deleting worker_token.json on task-level HTTP 403; and verify enrollment token validity in register_worker_node BEFORE revoking existing worker_auth_tokens.
- **Verification Plan**: Run tests/test_worker_protocol.py::test_offline_buffer_flush_reconciled_conflict_clears_queue and test 403 lease mismatch preserves worker credentials.
- **Acceptance Criteria**:
  - Offline buffer never deadlocks on expired leases; workers never self-brick credentials on reassigned-task 403s.

### `CIS-RT-C3` — Terminate Infinite EVALUATING Orchestrator Loops, Bind Work Mode Approvals to Input Digests, Fix Post-Write Lease Globs & Planner Coverage Check
- **Findings**: `CIS-AUD-0023`, `CIS-AUD-0035`
- **Priority**: `P1` | **Effort**: `M` | **Risk**: `Low` | **Quick Win**: `No` | **Depends On**: *(none — ready immediately)*
- **Target Files**: `app/services/orchestration/engine.py`, `app/services/orchestration/planner.py`, `app/services/orchestration/work_mode.py`, `app/services/orchestration/compositional_dag.py`, `app/services/orchestration/standing_watch.py`
- **Scope & Approach**: Transition EVALUATING runs to AWAITING_APPROVAL or FAILED/BLOCKED when replans are exhausted/gated; make edit_plan revision replacement atomic; bind Work Mode action approvals to SHA-256(resolved_inputs) and enforce runtime HTTPS + allowed_domains on $ref: URLs; parse include_globs_json/exclude_globs_json after writes; make trigger_work_session re-queue/create an actionable run; and fix planner.py's 'and not deliverables' bug + 't3' template dependency.
- **Verification Plan**: Tests asserting single-tick exit from exhausted EVALUATING state, invalidated approval on replanned argv, preserved custom globs after write, and active deliverable coverage validation.
- **Acceptance Criteria**:
  - Zero infinite EVALUATING loops; approvals bound to resolved inputs; custom workspace globs and deliverable checks functional.

### `CIS-RT-C4` — Repair Broken UI-to-Backend Contracts (/observatory CSRF, /projects Promote URL, /knowledge Modal, /tasks Filter, Topbar Context)
- **Findings**: `CIS-AUD-0030`
- **Priority**: `P1` | **Effort**: `S` | **Risk**: `Low` | **Quick Win**: `Yes` | **Depends On**: *(none — ready immediately)*
- **Target Files**: `app/routes/observatory.py`, `app/templates/observatory.html`, `app/templates/projects/detail.html`, `app/templates/knowledge/index.html`, `app/routes/knowledge.py`, `app/routes/tasks.py`, `app/routes/deliverables.py`, `app/routes/research.py`
- **Scope & Approach**: Inject current_user and csrf_token across all SSR TemplateResponses; fix observatory.html active_tab escaping and deep-link tab loading; fix projects/detail.html promote action URL; add project/scope handling to knowledge/index.html modal; support ?status= on GET /tasks; and return HTTP 404 on NotFound in routes/research.py.
- **Verification Plan**: TestClient suite verifying CSRF meta tags, topbar user rendering, alert acknowledgement POST 200, knowledge promote/create forms, and /tasks?status= filtering.
- **Acceptance Criteria**:
  - All 5 broken UI workflows operate end-to-end without 403, 404, 500, or silent no-ops.

### `CIS-RT-C5` — Isolate Standalone Chat Sessions, Migrate Context Packet to M13 Artifacts With Token-Budget Compliance, and Fix OpenAI Payload & Model-Specific Probe Routing
- **Findings**: `CIS-AUD-0031`, `CIS-AUD-0032`, `CIS-AUD-0033`
- **Priority**: `P2` | **Effort**: `M` | **Risk**: `Low` | **Quick Win**: `No` | **Depends On**: *(none — ready immediately)*
- **Target Files**: `app/routes/chat.py`, `app/services/context_packet.py`, `app/services/inference.py`, `app/services/orchestration/model_router.py`
- **Scope & Approach**: Scope standalone chat retrieval strictly to collective knowledge and session-bound files, bind chat_sessions per user with unique UUIDs, and validate dict/bounds in chat_deliberate_api; read validated M13 artifacts via ArtifactService in context_packet.py while trimming artifact previews before dropping core decisions; send standard OpenAI /v1/chat/completions payloads (moving custom IDs to headers); and key worker model verification by (node_id, model) in one batched query.
- **Verification Plan**: Tests verifying standalone chat excludes foreign project files, context_packet honors token_budget with M13 artifacts, OpenAI strict schema validation passes, and per-model node probes do not bleed across tags.
- **Acceptance Criteria**:
  - Clean tenant/project isolation in chat; accurate M13 context packets within token budget; standard OpenAI payload compliance.

### `CIS-RT-C6` — Repair Observatory DB-Bloat Telemetry, Win32 Handle Closure, Alert Auto-Resolution/Dedup, Analytics Queries, and Truthful Fleet Sync/Scripts
- **Findings**: `CIS-AUD-0038`, `CIS-AUD-0039`
- **Priority**: `P2` | **Effort**: `M` | **Risk**: `Low` | **Quick Win**: `No` | **Depends On**: *(none — ready immediately)*
- **Target Files**: `app/services/observatory/collector.py`, `app/services/observatory/storage.py`, `app/services/observatory/analytics.py`, `app/services/infrastructure.py`, `scripts/backup-windows.ps1`, `scripts/rotate-credentials.ps1`
- **Scope & Approach**: Replace settings.database_path with settings.db_path and fix Win32 HANDLE argtypes/restype + finally CloseHandle; fix NULL node_id matching and acknowledged-alert dedup in observatory/storage.py; align task status enums, dict keys, ISO timestamps, and incremental rollup watermarks in analytics.py; remove hardcoded 4-node allowlist and fake local verification in infrastructure.py; and update backup-windows.ps1 & rotate-credentials.ps1.
- **Verification Plan**: Unit tests verifying positive db_size_mb, zero duplicate alerts after acknowledgement, auto-resolution of controller-local alerts, and syncing of newly added 'node-*' machines.
- **Acceptance Criteria**:
  - Observatory DB bloat, task counts, alert resolution, and fleet machine syncing operate truthfully without handle leaks.

---

## Category D — Concurrency, Locking & State-Consistency Repairs

### `CIS-RT-D1` — Make Worker Lease Claim Atomic (CAS), Increment attempt_count Fencing, Require Active Non-Expired lease_id Before Artifact Writes, and Gate Paused/Cancelled Projects
- **Findings**: `CIS-AUD-0018`, `CIS-AUD-0037`
- **Priority**: `P0` | **Effort**: `M` | **Risk**: `Medium` | **Quick Win**: `No` | **Depends On**: *(none — ready immediately)*
- **Target Files**: `app/services/worker.py`, `app/services/projects.py`, `app/services/deliverables.py`, `app/services/proposals.py`, `app/routes/projects.py`, `app/services/artifacts/storage.py`
- **Scope & Approach**: Execute atomic BEGIN IMMEDIATE 'UPDATE tasks SET status="in_progress", attempt_count=COALESCE(attempt_count,0)+1 WHERE id=? AND status="queued"' checking rowcount==1 while joining projects/project_paths to exclude paused/cancelled projects and superseded paths; require valid active non-expired lease_id before storing completion artifacts and in record_worker_heartbeat; fix project-wide review_deliverable fallback, make review_proposal atomic and immutable once terminal, and validate float() + child project_id in routes/projects.py.
- **Verification Plan**: 8-thread concurrent lease race test, paused-project lease exclusion test, and tests/test_worker_protocol.py expired-lease suite.
- **Acceptance Criteria**:
  - Zero double-claims under concurrent worker polling; paused/cancelled projects never lease tasks; expired leases cannot extend or complete.

### `CIS-RT-D2` — Serialize Orchestrator Ticks & Work Mode Advances via Atomic 'running' Claims, Preserve Studio Rollback Snapshots, and Add Busy-Slot Reservation to qc_gpu_worker
- **Findings**: `CIS-AUD-0020`, `CIS-AUD-0021`
- **Priority**: `P1` | **Effort**: `M` | **Risk**: `Medium` | **Quick Win**: `No` | **Depends On**: *(none — ready immediately)*
- **Target Files**: `app/services/orchestration/engine.py`, `app/routes/orchestration.py`, `app/services/orchestration/work_mode.py`, `app/services/orchestration/software_studio.py`, `qc_gpu_worker/radix_slot_router.py`, `qc_gpu_worker/daemon.py`
- **Scope & Approach**: Acquire per-project scheduler lock on /tick and /step and add atomic pending->running CAS in engine._dispatch_one and work_mode.advance_work_session; preserve pre-apply software_studio_snapshots and auto-rollback partial writes on error; and add acquire_slot/release_slot busy tracking, drained model switching, /api/generate tenant_id binding, and truthful stream-stop cancellation timing in qc_gpu_worker.
- **Verification Plan**: Parallel /advance and parallel GPU streaming slot tests asserting zero double-execution, zero mid-stream slot erases, and intact Studio rollback snapshots on mid-apply I/O faults.
- **Acceptance Criteria**:
  - Concurrent ticks/advances/GPU streams are race-free; Studio multi-file apply is atomic.

### `CIS-RT-D3` — Eliminate All 80+ SQLite Connection Leak Sites Across app/ & Offload Blocking I/O From async def Route Handlers
- **Findings**: `CIS-AUD-0027`
- **Priority**: `P1` | **Effort**: `M` | **Risk**: `Low` | **Quick Win**: `No` | **Depends On**: *(none — ready immediately)*
- **Target Files**: `app/database.py`, `app/services/context_packet.py`, `app/services/infrastructure.py`, `app/services/learning.py`, `app/services/metrics.py`, `app/services/proposals.py`, `app/services/inference.py`, `app/routes/chat.py`, `app/routes/research.py`, `app/services/observatory/analytics.py`, `app/services/tasks.py`, `app/services/machine_registry.py`, `app/services/vps.py`
- **Scope & Approach**: Add a @contextmanager db_connection() helper that deterministically calls conn.close() in finally, replace all 31 'with get_db_connection() as conn:' blocks and 50+ unguarded bare connections, and wrap blocking synchronous calls inside async def handlers with starlette.concurrency.run_in_threadpool.
- **Verification Plan**: AST lint test asserting zero unclosed get_db_connection() patterns + concurrent /health responsiveness check while /projects/{id}/research/run executes.
- **Acceptance Criteria**:
  - Zero leaked SQLite connections on normal or exception paths; responsive asyncio event loop during research/chat operations.

---

## Category E — Architectural Consolidation & Dead-Code Cleanup

### `CIS-RT-E1` — Safely Resolve AUD-0010 Preserving Stage-7 record_knowledge_conflict Governance, Relocate Test-Only Harnesses Out of app/services/, and Make HTTP GET Routes Side-Effect-Free
- **Findings**: `CIS-AUD-0040`, `CIS-AUD-0026`
- **Priority**: `P2` | **Effort**: `M` | **Risk**: `Low` | **Quick Win**: `Yes` | **Depends On**: *(none — ready immediately)*
- **Target Files**: `app/services/knowledge_store.py`, `app/services/orchestration/acceptance_harness.py`, `app/routes/infrastructure.py`, `app/routes/studio.py`, `app/routes/chat.py`, `vps_agent/agent.py`
- **Architectural Decision Required**: Decide whether unwired Increment-17 prototypes (PyTorchPagedKVAdapter, Stage1SocketServer, PipelineStageRunner, LocalSplitPipelineEngine, ApiSearchProvider) should move to an explicit experimental/ package or remain clearly gated behind prototype flags.
- **Scope & Approach**: Delete the second (obsolete) record_contradiction stub at knowledge_store.py:896-910 while preserving the Stage-7 governance-compliant first implementation (lines 807-809 delegating to record_knowledge_conflict); relocate 1,636-line synthetic acceptance_harness.py under tests/benchmarks/; remove DB writes and outbound SSH probes from GET /infrastructure, GET /studio*, and GET /chat*; and use thread-local requests.Session in VPSWorkerAgent.
- **Verification Plan**: Verify record_contradiction demotes trust_tier and writes knowledge_conflicts; verify GET routes perform zero DB writes or SSH handshakes.
- **Acceptance Criteria**:
  - Stage-7 conflict demotion preserved; GET handlers idempotent; test harnesses separated from production services.

---

## Category F — Configuration, Packaging & Environment Hardening

### `CIS-RT-F1` — Harden At-Rest Secret Storage in SQLite/Backups, Fail Closed on Missing Stage-1 HMAC Secret, and Sync VPS Retrieval Worker Manifest
- **Findings**: `CIS-AUD-0026`, `CIS-AUD-0034`, `CIS-AUD-0039`
- **Priority**: `P2` | **Effort**: `S` | **Risk**: `Low` | **Quick Win**: `No` | **Depends On**: *(none — ready immediately)*
- **Target Files**: `app/database.py`, `app/services/backup.py`, `app/services/pipeline_parallel/stage1_server.py`, `vps_agent/research_runtime/runtime-manifest.json`
- **Architectural Decision Required**: Choose between encrypting inference_backends.api_key and vps_nodes.auth_token at rest using a key derived from QC_SECRET_KEY vs excluding secret columns from non-encrypted backup exports.
- **Scope & Approach**: Encrypt or redact plaintext inference_backends.api_key and vps_nodes.auth_token at rest / in backup archives (and align backup.py security documentation + archive file ACLs); remove the hardcoded default HMAC key in Stage1SocketServer; and regenerate vps_agent/research_runtime/runtime-manifest.json via scripts/build_retrieval_worker.py.
- **Verification Plan**: Verify Stage1SocketServer raises ValueError without explicit auth_secret and runtime-manifest.json SHA-256 digests match current vps_agent/research_runtime/*.py files.
- **Acceptance Criteria**:
  - Zero hardcoded transport secrets; at-rest API keys protected; worker runtime manifest hashes verified.

---

## Category G — Automated Test & Verification Expansion

### `CIS-RT-G1` — Promote Phase 12 CIS Reproduction Harness Into Permanent Regression Tests & Fix Stale Migration Test Assertion
- **Findings**: `CIS-AUD-0001`, `CIS-AUD-0002`, `CIS-AUD-0003`, `CIS-AUD-0004`, `CIS-AUD-0005`, `CIS-AUD-0006`, `CIS-AUD-0008`, `CIS-AUD-0010`, `CIS-AUD-0011`, `CIS-AUD-0013`, `CIS-AUD-0014`, `CIS-AUD-0016`, `CIS-AUD-0022`, `CIS-AUD-0025`, `CIS-AUD-0026`, `CIS-AUD-0027`, `CIS-AUD-0028`, `CIS-AUD-0030`, `CIS-AUD-0036`, `CIS-AUD-0038`, `CIS-AUD-0040`
- **Priority**: `P1` | **Effort**: `M` | **Risk**: `Low` | **Quick Win**: `Yes` | **Depends On**: `CIS-RT-A1`, `CIS-RT-A2`, `CIS-RT-A3`, `CIS-RT-A4`, `CIS-RT-A5`, `CIS-RT-B1`, `CIS-RT-B2`, `CIS-RT-B3`, `CIS-RT-C4`
- **Target Files**: `tests/test_migration_robustness_and_backup.py`, `tests/test_cis_audit_regressions.py`, `tests/test_ui_route_contracts.py`
- **Scope & Approach**: Convert raw/verify_cis_findings.py's 15 isolated reproductions into permanent pytest regression suites (tests/test_cis_audit_regressions.py), add an automated template-form/CSRF/AST-connection-hygiene contract test (tests/test_ui_route_contracts.py) using CIS route metadata, and update the stale software_review_items absence assertion + hardcoded developer path in tests/test_migration_robustness_and_backup.py.
- **Verification Plan**: pytest tests/test_cis_audit_regressions.py tests/test_ui_route_contracts.py tests/test_migration_robustness_and_backup.py passes 100% with 0 tracked-file side effects.
- **Acceptance Criteria**:
  - All 15 reproduced defects + UI route/CSRF contracts + SQLite connection hygiene guarded by fast deterministic CI tests.

---

## Category H — CIS Maintenance & Audit Ledger Refresh

### `CIS-RT-H1` — Enhance CIS JS IIFE / Python Closure Call Resolution & Re-Verify Incremental Index After Remediation
- **Findings**: `CIS-AUD-0040`
- **Priority**: `P3` | **Effort**: `S` | **Risk**: `Low` | **Quick Win**: `Yes` | **Depends On**: *(none — ready immediately)*
- **Target Files**: `tools/codebase_intelligence/extractors/js_template_ast.py`, `tools/codebase_intelligence/extractors/python_ast.py`
- **Scope & Approach**: Teach CIS extractors to link intra-IIFE JS function calls (app/static/js/orchestrator*.js) and Python <locals> closure arguments passed to local callees so the 42 closure/IIFE false positives in potentially_orphaned drop to 0, and run update_index.py + validate_index.py after each repair batch.
- **Verification Plan**: python -m tools.codebase_intelligence.validate_index passes 9/9 checks and unused-candidates reports only genuinely unwired symbols.
- **Acceptance Criteria**:
  - Zero JS IIFE / Python local-closure false positives in CIS unused-candidates; CIS index stays synchronized with HEAD.
