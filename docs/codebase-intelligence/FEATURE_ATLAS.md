# FEATURE & USER WORKFLOW ATLAS

> Indexed Commit `6198390fdd48` (`repair/cis-wave3-2026-12-08`) · Generated `2026-12-09T01:44:32.746219+00:00` · Authoritative data: `docs/codebase-intelligence/data/*.jsonl` & `index.sqlite`

Query full trace + UI controls for any feature via `.\.venv\Scripts\python.exe -m tools.codebase_intelligence.query_index trace-feature <feature_id>`.

## Summary Table

| Feature ID | Subsystem | Routes | Services | Table Ops | Linked Tests | Verification Status |
|---|---|---:|---:|---:|---:|---|
| `auth-and-session-security` | `auth_security` | 3 | 2 | 8 | 73 | `partially_verified_mixed_tests (57 passing, 5 failing)` |
| `autonomous-project-orchestrator` | `orchestration` | 38 | 7 | 75 | 261 | `partially_verified_mixed_tests (216 passing, 37 failing)` |
| `autonomous-web-research-and-citations` | `research` | 10 | 33 | 42 | 212 | `partially_verified_mixed_tests (196 passing, 10 failing)` |
| `autonomous-work-mode-compositional-dag` | `work_mode` | 21 | 3 | 33 | 14 | `verified_by_tests (12 passing, 0 failing)` |
| `cas-artifacts-and-deliverables` | `artifacts_deliverables` | 19 | 5 | 44 | 76 | `partially_verified_mixed_tests (54 passing, 14 failing)` |
| `fleet-machines-and-infrastructure` | `machines_infrastructure` | 15 | 4 | 22 | 45 | `partially_verified_mixed_tests (39 passing, 3 failing)` |
| `inference-routing-and-chat` | `inference_routing` | 20 | 4 | 64 | 68 | `partially_verified_mixed_tests (54 passing, 5 failing)` |
| `knowledge-vault-and-epistemic-memory` | `knowledge_memory` | 15 | 5 | 35 | 73 | `partially_verified_mixed_tests (65 passing, 2 failing)` |
| `local-cuda-gpu-worker` | `qc_gpu_worker` | 9 | 6 | 3 | 6 | `verified_by_tests (5 passing, 0 failing)` |
| `multiformat-file-ingestion-and-comparison` | `file_ingestion` | 11 | 3 | 38 | 22 | `verified_by_tests (21 passing, 0 failing)` |
| `operator-dashboard-settings-and-backups` | `core_control_server` | 10 | 4 | 25 | 86 | `partially_verified_mixed_tests (82 passing, 1 failing)` |
| `paged-kv-and-pipeline-parallel` | `pipeline_parallel` | 0 | 15 | 1 | 114 | `verified_by_tests (92 passing, 0 failing)` |
| `projects-paths-metrics-and-learning` | `projects_tasks_metrics` | 89 | 5 | 122 | 213 | `partially_verified_mixed_tests (181 passing, 16 failing)` |
| `software-studio-and-mutation-verifier` | `studio_verifier` | 14 | 3 | 23 | 40 | `partially_verified_mixed_tests (35 passing, 1 failing)` |
| `standing-watches-and-feed-monitors` | `standing_watch` | 19 | 3 | 32 | 11 | `verified_by_tests (10 passing, 0 failing)` |
| `system-observatory-and-alerting` | `observatory` | 16 | 8 | 38 | 19 | `partially_verified_mixed_tests (15 passing, 1 failing)` |
| `tasks-and-worker-lease-protocol` | `worker_leases` | 22 | 4 | 53 | 168 | `partially_verified_mixed_tests (147 passing, 16 failing)` |
| `vps-worker-agent-and-sandbox` | `vps_agent` | 3 | 23 | 4 | 194 | `partially_verified_mixed_tests (181 passing, 7 failing)` |

## Detailed Feature Implementation Maps

### `auth-and-session-security` — Authentication, Session Cookies, CSRF & Login Rate Limiting
- **Subsystem:** `auth_security` · **Verification Status:** `partially_verified_mixed_tests (57 passing, 5 failing)`
- **Purpose:** Admin PBKDF2 login, HMAC-signed `qc_session` cookie issuance, deterministic session-bound CSRF verification, and SQLite-persisted IP/account brute-force lockout.
- **Routes (3):** `control_server GET:/auth/login`, `control_server POST:/auth/login`, `control_server POST:/auth/logout`
- **Primary Services (2):** `app/auth.py`, `app/routes/auth.py`
- **UI Templates (1):** `app/templates/login.html`
- **Database Operations (8):** `DELETE:login_attempts`, `INSERT:login_attempts`, `INSERT:users`, `SELECT:infrastructure_nodes`, `SELECT:login_attempts`, `SELECT:users`, `SELECT:worker_auth_tokens`, `UPDATE:users`
- **Config Flags:** `config:env_var:QC_ADMIN_PASSWORD`, `config:env_var:QC_ENV`, `config:env_var:QC_SECRET_KEY`, `config:env_var:QC_SESSION_EXPIRE_HOURS`
- **Linked Tests:** `73` test cases · **Historical Audit Findings:** `AUD-0006 (open)`, `AUD-0007 (open)`, `F-15 (fixed)`
- **Execution Trace:**
  1. UI Template: app/templates/login.html
  2. HTTP Route: GET /auth/login -> app/routes/auth.py
  3. Auth Guard: public_login_endpoint
  4. Core Service(s): app/auth.py, app/routes/auth.py
  5. SQLite Data Access: DELETE:login_attempts, INSERT:login_attempts, INSERT:users, SELECT:infrastructure_nodes, SELECT:login_attempts, SELECT:users
- **Open Questions / Known Findings:**
  - Session tokens are stateless HMAC strings; `/auth/logout` clears the browser cookie without server-side revocation (`AUD-0006`).

### `autonomous-project-orchestrator` — Autonomous Project Orchestrator, Task Graph Planner, Evaluator & Deliberate Loop
- **Subsystem:** `orchestration` · **Verification Status:** `partially_verified_mixed_tests (216 passing, 37 failing)`
- **Purpose:** Plans, validates, schedules, dispatches, and evaluates multi-step project DAG runs with token-budgeted Qwen planning, `ActionRegistry` validation, human approval gates, provenance-bound native execution, and the Increment 18/19 Deliberate Task-Solving Loop.
- **Routes (38):** `control_server POST:/api/v1/orchestrator/runs`, `control_server POST:/api/v1/orchestrator/runs/{run_id}/plan`, `control_server POST:/api/v1/orchestrator/runs/{run_id}/approve`, `control_server POST:/api/v1/orchestrator/tick`, `control_server POST:/api/v1/orchestration/projects`, `control_server POST:/api/v1/projects/{project_id}/orchestration/init`, `control_server POST:/api/v1/projects/{project_id}/orchestration/plan`, `control_server GET:/api/v1/projects/{project_id}/orchestration/plan`, `control_server PUT:/api/v1/projects/{project_id}/orchestration/plan`, `control_server POST:/api/v1/projects/{project_id}/orchestration/approve` *(+28 more)*
- **Primary Services (7):** `app/routes/orchestration.py`, `app/services/orchestration/deliberate_loop.py`, `app/services/orchestration/engine.py`, `app/services/orchestration/evaluator.py`, `app/services/orchestration/planner.py`, `app/services/orchestration/task_graph.py`, `app/services/orchestration/working_memory.py`
- **UI Templates (2):** `app/static/js/orchestrator.js`, `app/static/js/orchestrator_new.js`
- **Database Operations (75):** `DELETE:orchestration_scheduler_lock`, `DELETE:project_epistemic_fts`, `FTS_MATCH:knowledge_records_fts`, `FTS_MATCH:project_epistemic_fts`, `INSERT:knowledge_impacts`, `INSERT:orchestration_approvals`, `INSERT:orchestration_attempts`, `INSERT:orchestration_checkpoints`, `INSERT:orchestration_events`, `INSERT:orchestration_plan_revisions` *(+65 more)*
- **Config Flags:** `config:env_var:QC_ORCHESTRATOR_ENABLED`
- **Linked Tests:** `261` test cases · **Historical Audit Findings:** `AUD-01 (verified_historical)`, `AUD-02 (verified_historical)`, `AUD-04 (verified_historical)`, `AUD-05 (verified_historical)`, `AUD-06 (verified_historical)`, `AUD-07 (verified_historical)`, `AUD-10a (verified_historical)`, `AUD-12 (verified_historical)`, `CIS-AUD-0002 (resolved)`, `CIS-AUD-0015 (resolved)`
- **Execution Trace:**
  1. UI Template: app/static/js/orchestrator.js
  2. HTTP Route: POST /api/v1/orchestrator/runs -> app/routes/orchestration.py
  3. Auth Guard: authenticated_session
  4. Core Service(s): app/routes/orchestration.py, app/services/orchestration/deliberate_loop.py, app/services/orchestration/engine.py, app/services/orchestration/evaluator.py
  5. Async/Background Primitive: app/routes/orchestration.py:90 [asyncio_task] run_in_threadpool(fn)
  6. SQLite Data Access: DELETE:orchestration_scheduler_lock, DELETE:project_epistemic_fts, FTS_MATCH:knowledge_records_fts, FTS_MATCH:project_epistemic_fts, INSERT:knowledge_impacts, INSERT:orchestration_approvals
- **Open Questions / Known Findings:**
  - 18 simulated-worker orchestrator tests fail `native_output_provenance` checks because the test `pump` harness does not mint lease/execution/artifact bindings (`AUD-0031`).
  - 17 evaluator tests expect `REJECTED`/`NEEDS_HUMAN_REVIEW`/`ACCEPTED` where `evaluator.py` returns `BLOCKED` (`AUD-0032` — owner decision pending).

### `autonomous-web-research-and-citations` — Autonomous Web Research, Multi-Provider Search, Crawling & Citation Verification
- **Subsystem:** `research` · **Verification Status:** `partially_verified_mixed_tests (196 passing, 10 failing)`
- **Purpose:** Executes SSRF-guarded web search (DuckDuckGo, Brave, SearXNG, Serper, Tavily), HTML content extraction, source reliability scoring, research checkpoints, and citation-verified synthesis.
- **Routes (10):** `control_server GET:/projects/{project_id}/research`, `control_server POST:/api/v1/projects/{project_id}/research/plan`, `control_server POST:/api/v1/projects/{project_id}/research/start`, `control_server GET:/api/v1/projects/{project_id}/research/status`, `control_server GET:/api/v1/projects/{project_id}/research/queries`, `control_server GET:/api/v1/projects/{project_id}/research/sources`, `control_server GET:/api/v1/projects/{project_id}/research/claims`, `control_server GET:/api/v1/projects/{project_id}/research/citations`, `control_server GET:/api/v1/projects/{project_id}/research/export`, `control_server POST:/api/v1/projects/{project_id}/research/export`
- **Primary Services (33):** `app/routes/research.py`, `app/services/orchestration/research_checkpoint.py`, `app/services/research/__init__.py`, `app/services/research/browser.py`, `app/services/research/browser_proxy.py`, `app/services/research/cache.py`, `app/services/research/citations.py`, `app/services/research/claim_contracts.py` *(+25 more)*
- **UI Templates (1):** `app/templates/research/index.html`
- **Database Operations (42):** `INSERT:research_budgets`, `INSERT:research_citations`, `INSERT:research_claims`, `INSERT:research_evidence`, `INSERT:research_extractions`, `INSERT:research_provider_status`, `INSERT:research_queries`, `INSERT:research_runs`, `INSERT:research_search_results`, `INSERT:research_source_reuses` *(+32 more)*
- **Config Flags:** *(none specific)*
- **Linked Tests:** `212` test cases · **Historical Audit Findings:** `AUD-0005 (open)`, `AUD-0011 (open)`, `AUD-0037 (open)`, `CIS-AUD-0010 (resolved)`, `CIS-AUD-0011 (resolved)`, `CIS-AUD-0012 (resolved)`, `CIS-AUD-0013 (resolved)`, `CIS-AUD-0015 (resolved)`, `CIS-AUD-0027 (resolved)`, `CIS-AUD-0030 (resolved)`
- **Execution Trace:**
  1. UI Template: app/templates/research/index.html
  2. HTTP Route: GET /projects/{project_id}/research -> app/routes/research.py
  3. Auth Guard: authenticated_session
  4. Core Service(s): app/routes/research.py, app/services/orchestration/research_checkpoint.py, app/services/research/__init__.py, app/services/research/browser.py
  5. Async/Background Primitive: app/routes/research.py:79 [asyncio_task] run_in_threadpool(_load_research_page_data)
  6. SQLite Data Access: INSERT:research_budgets, INSERT:research_citations, INSERT:research_claims, INSERT:research_evidence, INSERT:research_extractions, INSERT:research_provider_status

### `autonomous-work-mode-compositional-dag` — Autonomous Work Mode & Compositional Step-Block DAGs (Increment 20)
- **Subsystem:** `work_mode` · **Verification Status:** `verified_by_tests (12 passing, 0 failing)`
- **Purpose:** Goal-driven Work sessions (`/work`, `/api/v1/work/*`) compiling composable step blocks (web research, file ingestion/comparison, synthesis, verification) under tiered autonomy policies and workspace leases.
- **Routes (21):** `control_server GET:/api/v1/work/blocks`, `control_server POST:/api/v1/work/dag/compile`, `control_server GET:/api/v1/work/sessions`, `control_server POST:/api/v1/work/sessions`, `control_server GET:/api/v1/work/sessions/{session_id}`, `control_server POST:/api/v1/work/sessions/{session_id}/advance`, `control_server POST:/api/v1/work/sessions/{session_id}/scan-changes`, `control_server POST:/api/v1/work/sessions/{session_id}/approvals/{approval_id}/decide`, `control_server POST:/api/v1/work/sessions/{session_id}/snapshots/{snapshot_id}/rollback`, `control_server POST:/api/v1/work/sessions/{session_id}/pause` *(+11 more)*
- **Primary Services (3):** `app/routes/work.py`, `app/services/orchestration/compositional_dag.py`, `app/services/orchestration/work_mode.py`
- **UI Templates (2):** `app/templates/work/detail.html`, `app/templates/work/index.html`
- **Database Operations (33):** `DELETE:project_task_contracts`, `INSERT:orchestration_events`, `INSERT:project_working_checkpoints`, `INSERT:work_change_events`, `INSERT:work_file_snapshots`, `INSERT:work_sessions`, `INSERT:work_watched_urls`, `INSERT:work_workspace_leases`, `SELECT:artifact_metadata`, `SELECT:infrastructure_nodes` *(+23 more)*
- **Config Flags:** `config:env_var:QC_ALLOWED_WORKSPACE_ROOTS`
- **Linked Tests:** `14` test cases · **Historical Audit Findings:** `AUD-0012 (open)`, `AUD-0019 (resolved)`, `CIS-AUD-0002 (resolved)`, `CIS-AUD-0003 (resolved)`, `CIS-AUD-0006 (resolved)`, `CIS-AUD-0021 (resolved)`, `CIS-AUD-0022 (resolved)`, `CIS-AUD-0035 (resolved)`
- **Execution Trace:**
  1. UI Template: app/templates/work/detail.html
  2. HTTP Route: GET /api/v1/work/blocks -> app/routes/work.py
  3. Auth Guard: authenticated_principal
  4. Core Service(s): app/routes/work.py, app/services/orchestration/compositional_dag.py, app/services/orchestration/work_mode.py
  5. Async/Background Primitive: app/routes/work.py:232 [asyncio_task] run_in_threadpool(wm_work.list_work_sessions)
  6. SQLite Data Access: DELETE:project_task_contracts, INSERT:orchestration_events, INSERT:project_working_checkpoints, INSERT:work_change_events, INSERT:work_file_snapshots, INSERT:work_sessions

### `cas-artifacts-and-deliverables` — Unified CAS Artifact Vault, Lineage & Verified Project Deliverables
- **Subsystem:** `artifacts_deliverables` · **Verification Status:** `partially_verified_mixed_tests (54 passing, 14 failing)`
- **Purpose:** Stores immutable SHA-256 content-addressable blobs, versions, cross-project access grants, artifact lineage edges, and provenance-verified project deliverables.
- **Routes (19):** `control_server GET:/deliverables`, `control_server GET:/deliverables/{artifact_id}`, `control_server POST:/deliverables/{artifact_id}/reuse`, `control_server POST:/deliverables/{artifact_id}/create-project`, `control_server POST:/deliverables/{artifact_id}/knowledge`, `control_server GET:/api/v1/artifacts`, `control_server GET:/api/v1/artifacts/{artifact_id}`, `control_server GET:/api/v1/artifacts/{artifact_id}/preview`, `control_server GET:/api/v1/artifacts/{artifact_id}/download`, `control_server GET:/api/v1/artifacts/{artifact_id}/lineage` *(+9 more)*
- **Primary Services (5):** `app/routes/deliverables.py`, `app/services/artifacts/__init__.py`, `app/services/artifacts/service.py`, `app/services/artifacts/storage.py`, `app/services/deliverables.py`
- **UI Templates (2):** `app/templates/deliverables/detail.html`, `app/templates/deliverables/index.html`
- **Database Operations (44):** `DELETE:artifact_project_links`, `INSERT:artifact_access_grants`, `INSERT:artifact_knowledge_links`, `INSERT:artifact_lineage`, `INSERT:artifact_metadata`, `INSERT:artifact_package_components`, `INSERT:artifact_packages`, `INSERT:artifact_project_links`, `INSERT:artifact_reuses`, `INSERT:artifact_task_links` *(+34 more)*
- **Config Flags:** `config:env_var:QC_DATA_DIR`
- **Linked Tests:** `76` test cases · **Historical Audit Findings:** `AUD-0033 (open)`, `AUD-04 (verified_historical)`, `AUD-05 (verified_historical)`, `AUD-10c (verified_historical)`, `CIS-AUD-0002 (resolved)`, `CIS-AUD-0004 (resolved)`, `CIS-AUD-0022 (resolved)`, `CIS-AUD-0028 (resolved)`, `CIS-AUD-0029 (resolved)`, `CIS-AUD-0030 (resolved)`
- **Execution Trace:**
  1. UI Template: app/templates/deliverables/detail.html
  2. HTTP Route: GET /deliverables -> app/routes/deliverables.py
  3. Auth Guard: authenticated_session
  4. Core Service(s): app/routes/deliverables.py, app/services/artifacts/__init__.py, app/services/artifacts/service.py, app/services/artifacts/storage.py
  5. SQLite Data Access: DELETE:artifact_project_links, INSERT:artifact_access_grants, INSERT:artifact_knowledge_links, INSERT:artifact_lineage, INSERT:artifact_metadata, INSERT:artifact_package_components

### `fleet-machines-and-infrastructure` — Machine Fleet Registry, SSH Hardware Probes & Infrastructure Topology
- **Subsystem:** `machines_infrastructure` · **Verification Status:** `partially_verified_mixed_tests (39 passing, 3 failing)`
- **Purpose:** Registers cluster machines (Windows coordinator, Linux VPS, qwen-laptop), runs SSH/local hardware & runtime probes with `known_hosts` verification, and tracks node roles and audit logs.
- **Routes (15):** `control_server GET:/infrastructure`, `control_server POST:/infrastructure/nodes/{node_id}/discover`, `control_server POST:/infrastructure/capabilities/{capability_id}/verify`, `control_server POST:/infrastructure/reconciliations/{recon_id}/resolve`, `control_server POST:/infrastructure/sync-vault`, `control_server GET:/machines`, `control_server GET:/machines/add`, `control_server POST:/machines/add`, `control_server GET:/machines/{machine_id}`, `control_server POST:/machines/{machine_id}/update-role` *(+5 more)*
- **Primary Services (4):** `app/routes/infrastructure.py`, `app/routes/machines.py`, `app/services/hardware_probe.py`, `app/services/infrastructure.py`
- **UI Templates (4):** `app/templates/infrastructure/index.html`, `app/templates/machines/add_wizard.html`, `app/templates/machines/detail.html`, `app/templates/machines/list.html`
- **Database Operations (22):** `DELETE:infrastructure_nodes`, `INSERT:infrastructure_capabilities`, `INSERT:infrastructure_nodes`, `INSERT:infrastructure_reconciliations`, `INSERT:infrastructure_verifications`, `INSERT:machine_audits`, `INSERT:machines`, `SELECT:infrastructure_capabilities`, `SELECT:infrastructure_nodes`, `SELECT:infrastructure_reconciliations` *(+12 more)*
- **Config Flags:** `config:env_var:QC_KNOWN_HOSTS_PATH`
- **Linked Tests:** `45` test cases · **Historical Audit Findings:** `AUD-0002 (open)`, `AUD-04 (verified_historical)`, `CIS-AUD-0001 (resolved)`, `CIS-AUD-0027 (resolved)`, `CIS-AUD-0039 (resolved)`, `CIS-AUD-0040 (in_progress)`
- **Execution Trace:**
  1. UI Template: app/templates/infrastructure/index.html
  2. HTTP Route: GET /infrastructure -> app/routes/infrastructure.py
  3. Auth Guard: authenticated_session
  4. Core Service(s): app/routes/infrastructure.py, app/routes/machines.py, app/services/hardware_probe.py, app/services/infrastructure.py
  5. SQLite Data Access: DELETE:infrastructure_nodes, INSERT:infrastructure_capabilities, INSERT:infrastructure_nodes, INSERT:infrastructure_reconciliations, INSERT:infrastructure_verifications, INSERT:machine_audits

### `inference-routing-and-chat` — Tiered Inference Backend Routing, Distributed RPC Groups & Deliberate Chat
- **Subsystem:** `inference_routing` · **Verification Status:** `partially_verified_mixed_tests (54 passing, 5 failing)`
- **Purpose:** Manages `llama.cpp` / Ollama inference endpoints, distributed RPC groups, benchmark capture, and multi-session operator chat with project context packet injection.
- **Routes (20):** `control_server GET:/chat`, `control_server POST:/chat/new`, `control_server POST:/chat/project`, `control_server GET:/chat/context-preview`, `control_server POST:/chat/send`, `control_server POST:/chat/clear`, `control_server POST:/api/v1/chat/deliberate`, `control_server GET:/inference`, `control_server POST:/inference/backends/add`, `control_server POST:/inference/backends/{backend_id}/test` *(+10 more)*
- **Primary Services (4):** `app/routes/chat.py`, `app/routes/inference.py`, `app/services/inference.py`, `app/services/orchestration/model_router.py`
- **UI Templates (5):** `app/templates/chat.html`, `app/templates/inference/group_detail.html`, `app/templates/inference/index.html`, `app/templates/inference/paged_kv_widget.html`, `app/templates/inference/pipeline_widget.html`
- **Database Operations (64):** `DELETE:chat_messages`, `FTS_MATCH:ingested_files_fts`, `INSERT:benchmarks`, `INSERT:chat_conversations`, `INSERT:chat_messages`, `INSERT:distributed_groups`, `INSERT:inference_backends`, `INSERT:infrastructure_capabilities`, `INSERT:infrastructure_verifications`, `INSERT:model_inference_requests` *(+54 more)*
- **Config Flags:** *(none specific)*
- **Linked Tests:** `68` test cases · **Historical Audit Findings:** `AUD-0038 (resolved)`, `AUD-03 (verified_historical)`, `AUD-04 (verified_historical)`, `AUD-05 (verified_historical)`, `AUD-06 (verified_historical)`, `AUD-09 (partial_open)`, `CIS-AUD-0008 (resolved)`, `CIS-AUD-0009 (resolved)`, `CIS-AUD-0026 (resolved)`, `CIS-AUD-0027 (resolved)`
- **Execution Trace:**
  1. UI Template: app/templates/chat.html
  2. HTTP Route: GET /chat -> app/routes/chat.py
  3. Auth Guard: authenticated_session
  4. Core Service(s): app/routes/chat.py, app/routes/inference.py, app/services/inference.py, app/services/orchestration/model_router.py
  5. Async/Background Primitive: app/routes/chat.py:476 [asyncio_task] run_in_threadpool(_prepare_chat_turn)
  6. SQLite Data Access: DELETE:chat_messages, FTS_MATCH:ingested_files_fts, INSERT:benchmarks, INSERT:chat_conversations, INSERT:chat_messages, INSERT:distributed_groups

### `knowledge-vault-and-epistemic-memory` — Markdown Knowledge Vault, FTS5 Search, Promotions & Epistemic Memory
- **Subsystem:** `knowledge_memory` · **Verification Status:** `partially_verified_mixed_tests (65 passing, 2 failing)`
- **Purpose:** Dual-layer knowledge architecture combining a git-friendly Markdown vault (`knowledge_fts`), structured SQLite knowledge records, contradiction tracking, project-to-collective promotions, and token-budgeted project context packets.
- **Routes (15):** `control_server GET:/knowledge`, `control_server POST:/knowledge/records/create`, `control_server POST:/knowledge/promote/{record_id}`, `control_server POST:/projects/{project_id}/knowledge-records/{record_id}/promote`, `control_server POST:/knowledge/promotions/{promotion_id}/approve`, `control_server POST:/knowledge/promotions/{promotion_id}/reject`, `control_server POST:/knowledge/records/{record_id}/flag-obsolete`, `control_server GET:/api/knowledge/records`, `control_server GET:/api/knowledge/impacts/{project_id}`, `control_server GET:/api/knowledge/checkpoints/{project_id}` *(+5 more)*
- **Primary Services (5):** `app/routes/knowledge.py`, `app/services/context_packet.py`, `app/services/knowledge.py`, `app/services/knowledge_meta.py`, `app/services/knowledge_store.py`
- **UI Templates (3):** `app/templates/knowledge/index.html`, `app/templates/knowledge/new.html`, `app/templates/knowledge/note.html`
- **Database Operations (35):** `DELETE:knowledge_fts`, `FTS_MATCH:knowledge_fts`, `FTS_MATCH:knowledge_records_fts`, `INSERT:knowledge_conflicts`, `INSERT:knowledge_fts`, `INSERT:knowledge_impacts`, `INSERT:knowledge_metadata`, `INSERT:knowledge_promotions`, `INSERT:knowledge_records`, `INSERT:knowledge_relations` *(+25 more)*
- **Config Flags:** `config:env_var:QC_DATA_DIR`
- **Linked Tests:** `73` test cases · **Historical Audit Findings:** `AUD-0010 (open)`, `AUD-04 (verified_historical)`, `AUD-05 (verified_historical)`, `CIS-AUD-0014 (resolved)`, `CIS-AUD-0016 (resolved)`, `CIS-AUD-0027 (resolved)`, `CIS-AUD-0029 (resolved)`, `CIS-AUD-0030 (resolved)`, `CIS-AUD-0032 (resolved)`, `CIS-AUD-0040 (in_progress)`
- **Execution Trace:**
  1. UI Template: app/templates/knowledge/index.html
  2. HTTP Route: GET /knowledge -> app/routes/knowledge.py
  3. Auth Guard: authenticated_session
  4. Core Service(s): app/routes/knowledge.py, app/services/context_packet.py, app/services/knowledge.py, app/services/knowledge_meta.py
  5. SQLite Data Access: DELETE:knowledge_fts, FTS_MATCH:knowledge_fts, FTS_MATCH:knowledge_records_fts, INSERT:knowledge_conflicts, INSERT:knowledge_fts, INSERT:knowledge_impacts
- **Open Questions / Known Findings:**
  - `record_contradiction` is defined twice in `app/services/knowledge_store.py` (`AUD-0010`).

### `local-cuda-gpu-worker` — Phase 4 Local CUDA GPU Worker (`qc_gpu_worker`) & 16-Token Radix KV Reuse
- **Subsystem:** `qc_gpu_worker` · **Verification Status:** `verified_by_tests (5 passing, 0 failing)`
- **Purpose:** First-party loopback FastAPI daemon (`127.0.0.1:8091`) supervising `llama-server.exe` (`8092`) in a Windows Job Object with adaptive GTX 1650 SUPER VRAM planning, 16-token Radix slot pinning, C++ JSON-schema grammar decoding, and sub-50ms hardware stream cancellation.
- **Routes (9):** `qc_gpu_worker GET:/health`, `qc_gpu_worker GET:/v1/gpu/status`, `qc_gpu_worker GET:/v1/models`, `qc_gpu_worker GET:/api/tags`, `qc_gpu_worker POST:/v1/models/switch`, `qc_gpu_worker POST:/v1/requests/{request_id}/cancel`, `qc_gpu_worker GET:/api/generation-status`, `qc_gpu_worker POST:/v1/chat/completions`, `qc_gpu_worker POST:/api/generate`
- **Primary Services (6):** `qc_gpu_worker/__init__.py`, `qc_gpu_worker/__main__.py`, `qc_gpu_worker/daemon.py`, `qc_gpu_worker/radix_slot_router.py`, `qc_gpu_worker/schema_constraints.py`, `qc_gpu_worker/vram_planner.py`
- **UI Templates (0):** *(none)*
- **Database Operations (3):** `INSERT:tasks`, `SELECT:path_stages`, `SELECT:tasks`
- **Config Flags:** `config:env_var:QC_GPU_WORKER_HOST`, `config:env_var:QC_GPU_WORKER_PORT`
- **Linked Tests:** `6` test cases · **Historical Audit Findings:** `AUD-0008 (open)`, `CIS-AUD-0020 (resolved)`
- **Execution Trace:**
  1. HTTP Route: GET /health -> qc_gpu_worker/daemon.py
  2. Auth Guard: public_health_probe
  3. Core Service(s): qc_gpu_worker/__init__.py, qc_gpu_worker/__main__.py, qc_gpu_worker/daemon.py, qc_gpu_worker/radix_slot_router.py
  4. Async/Background Primitive: qc_gpu_worker/daemon.py:668 [asyncio_task] asyncio.to_thread(sup.cancel_request, request_id)
  5. SQLite Data Access: INSERT:tasks, SELECT:path_stages, SELECT:tasks
- **Open Questions / Known Findings:**
  - Mutating loopback endpoints `/v1/models/switch` and `/v1/requests/{id}/cancel` currently rely on `127.0.0.1` loopback binding without bearer auth (`AUD-0008`).

### `multiformat-file-ingestion-and-comparison` — Multi-Format File Upload, Structured Reader, FTS5 Search & Comparison (Increment 24)
- **Subsystem:** `file_ingestion` · **Verification Status:** `verified_by_tests (21 passing, 0 failing)`
- **Purpose:** Ingests `.csv`, `.tsv`, `.xlsx`, `.xls`, `.docx`, `.doc`, `.rtf`, `.odt`, `.pdf`, `.json`, `.jsonl`, `.yaml`, `.xml`, `.html`, `.md`, `.txt`, and source files with ASGI upload size limits, FTS5 passage indexing (`ingested_files_fts`), multi-file tabular/text comparison, working-memory epistemic binding, and Work Mode DAG blocks.
- **Routes (11):** `control_server GET:/api/v1/files`, `control_server POST:/api/v1/files/upload`, `control_server GET:/api/v1/files/{file_id}`, `control_server DELETE:/api/v1/files/{file_id}`, `control_server POST:/api/v1/files/compare`, `control_server POST:/api/v1/files/ask`, `control_server GET:/files`, `control_server POST:/files/upload`, `control_server POST:/files/analyze`, `control_server GET:/files/{file_id}` *(+1 more)*
- **Primary Services (3):** `app/routes/files.py`, `app/services/orchestration/file_ingestion.py`, `app/services/upload_security.py`
- **UI Templates (2):** `app/templates/files/detail.html`, `app/templates/files/index.html`
- **Database Operations (38):** `DELETE:ingested_files`, `DELETE:ingested_files_fts`, `FTS_MATCH:ingested_files_fts`, `INSERT:ingested_file_sections`, `INSERT:ingested_file_tables`, `INSERT:ingested_files`, `INSERT:ingested_files_fts`, `INSERT:orchestration_runs`, `INSERT:project_requirement_items`, `INSERT:project_requirement_revisions` *(+28 more)*
- **Config Flags:** *(none specific)*
- **Linked Tests:** `22` test cases · **Historical Audit Findings:** `CIS-AUD-0002 (resolved)`, `CIS-AUD-0015 (resolved)`, `CIS-AUD-0036 (resolved)`
- **Execution Trace:**
  1. UI Template: app/templates/files/detail.html
  2. HTTP Route: GET /api/v1/files -> app/routes/files.py
  3. Auth Guard: authenticated_principal
  4. Core Service(s): app/routes/files.py, app/services/orchestration/file_ingestion.py, app/services/upload_security.py
  5. Async/Background Primitive: app/routes/files.py:224 [asyncio_task] run_in_threadpool(load_data)
  6. SQLite Data Access: DELETE:ingested_files, DELETE:ingested_files_fts, FTS_MATCH:ingested_files_fts, INSERT:ingested_file_sections, INSERT:ingested_file_tables, INSERT:ingested_files
- **Open Questions / Known Findings:**
  - Large tabular/document uploads (>2,500 rows, >40 sheets, >250 sections) truncate without an explicit user-visible truncation flag (`AUD-0016` / `RT-A3`).
  - `.xlsx` date cells currently emit raw Excel serial numbers rather than ISO-8601 dates (`AUD-0017` / `RT-B2`).
  - `pypdf` 6.21.1 in `.venv` has known upstream advisories (`AUD-0037` / `RT-A2`).

### `operator-dashboard-settings-and-backups` — Operator Dashboard, Runtime Health, Settings & Transactional SQLite Backups
- **Subsystem:** `core_control_server` · **Verification Status:** `partially_verified_mixed_tests (82 passing, 1 failing)`
- **Purpose:** Serves `/`, `/health`, `/api/v1/health`, `/settings`, pure-Python Git HEAD revision reporting for `LocalSystem` Windows Services, and online SQLite backup/restore verification (`app/services/backup.py`).
- **Routes (10):** `control_server GET:/health`, `control_server GET:/api/v1/health`, `control_server GET:/`, `control_server GET:/settings`, `control_server POST:/settings/vps/register`, `control_server POST:/settings/vps/probe`, `control_server POST:/settings/vps/test-task`, `qc_gpu_worker GET:/health`, `legacy_vps_worker GET:/`, `legacy_vps_worker GET:/health`
- **Primary Services (4):** `app/main.py`, `app/routes/dashboard.py`, `app/routes/settings.py`, `app/services/backup.py`
- **UI Templates (3):** `app/templates/base.html`, `app/templates/dashboard.html`, `app/templates/settings.html`
- **Database Operations (25):** `INSERT:tasks`, `INSERT:vps_nodes`, `SELECT:artifact_lineage`, `SELECT:artifact_versions`, `SELECT:artifacts`, `SELECT:deliverables`, `SELECT:inference_backends`, `SELECT:infrastructure_nodes`, `SELECT:knowledge_records`, `SELECT:machine_audits` *(+15 more)*
- **Config Flags:** `config:env_var:QC_CONFIG_FILE`, `config:env_var:QC_GIT_REVISION`, `config:env_var:QC_HOST`, `config:env_var:QC_PORT`
- **Linked Tests:** `86` test cases · **Historical Audit Findings:** `AUD-05 (verified_historical)`, `CIS-AUD-0005 (resolved)`, `CIS-AUD-0024 (resolved)`
- **Execution Trace:**
  1. UI Template: app/templates/base.html
  2. HTTP Route: GET /health -> app/main.py
  3. Auth Guard: public_health_probe
  4. Core Service(s): app/main.py, app/routes/dashboard.py, app/routes/settings.py, app/services/backup.py
  5. Async/Background Primitive: app/routes/settings.py:79 [asyncio_task] create_task(title='Probe VPS Health & Echo Task', description='Harmless connectivity and c
  6. SQLite Data Access: INSERT:tasks, INSERT:vps_nodes, SELECT:artifact_lineage, SELECT:artifact_versions, SELECT:artifacts, SELECT:deliverables

### `paged-kv-and-pipeline-parallel` — Paged KV Cache Allocator & Distributed Pipeline-Parallel Inference
- **Subsystem:** `pipeline_parallel` · **Verification Status:** `verified_by_tests (92 passing, 0 failing)`
- **Purpose:** Block-level Paged KV cache manager with Radix prefix sharing/eviction and multi-stage distributed pipeline-parallel layer scheduling across heterogeneous cluster nodes (Increment 17).
- **Routes (0):** *(non-HTTP daemon/library)*
- **Primary Services (15):** `app/services/paged_kv/__init__.py`, `app/services/paged_kv/hasher.py`, `app/services/paged_kv/identity.py`, `app/services/paged_kv/manager.py`, `app/services/paged_kv/model_loader.py`, `app/services/paged_kv/page_table.py`, `app/services/paged_kv/pytorch_adapter.py`, `app/services/paged_kv/store.py` *(+7 more)*
- **UI Templates (2):** `app/templates/inference/paged_kv_widget.html`, `app/templates/inference/pipeline_widget.html`
- **Database Operations (1):** `SELECT:pipeline_cluster_stages`
- **Config Flags:** *(none specific)*
- **Linked Tests:** `114` test cases · **Historical Audit Findings:** `AUD-0005 (open)`, `AUD-0022 (open)`, `AUD-05 (verified_historical)`, `AUD-09 (partial_open)`, `CIS-AUD-0025 (resolved)`, `CIS-AUD-0026 (resolved)`
- **Execution Trace:**
  1. Daemon Entry: app/services/paged_kv/__init__.py
  2. Core Service(s): app/services/paged_kv/__init__.py, app/services/paged_kv/hasher.py, app/services/paged_kv/identity.py, app/services/paged_kv/manager.py
  3. Async/Background Primitive: app/services/pipeline_parallel/stage1_server.py:102 [background_thread] threading.Thread(target=self._serve_loop, daemon=True)
  4. SQLite Data Access: SELECT:pipeline_cluster_stages
- **Open Questions / Known Findings:**
  - Real-model PyTorch authority tests skip when optional `torch`/`transformers` ML stack is not installed (`requirements-ml.txt`); stage server bind policy flagged for review in `AUD-0022`.

### `projects-paths-metrics-and-learning` — Project Intelligence: Projects, Paths, Stage Gates, Metrics, Proposals & Learning
- **Subsystem:** `projects_tasks_metrics` · **Verification Status:** `partially_verified_mixed_tests (181 passing, 16 failing)`
- **Purpose:** Manages structured projects, competing execution paths (`ux_one_active_path_per_project`), stage-gate evaluations, immutable metric observations/forecasts with provenance verification, proposals, and post-execution learning.
- **Routes (89):** `control_server GET:/api/v1/projects/{project_id}/artifacts`, `control_server POST:/projects/{project_id}/knowledge-records/{record_id}/promote`, `control_server POST:/api/v1/projects/{project_id}/orchestration/init`, `control_server POST:/api/v1/projects/{project_id}/orchestration/plan`, `control_server GET:/api/v1/projects/{project_id}/orchestration/plan`, `control_server PUT:/api/v1/projects/{project_id}/orchestration/plan`, `control_server POST:/api/v1/projects/{project_id}/orchestration/approve`, `control_server POST:/api/v1/projects/{project_id}/orchestration/reject`, `control_server POST:/api/v1/projects/{project_id}/orchestration/clarify`, `control_server POST:/api/v1/projects/{project_id}/orchestration/start` *(+79 more)*
- **Primary Services (5):** `app/routes/projects.py`, `app/services/learning.py`, `app/services/metrics.py`, `app/services/projects.py`, `app/services/proposals.py`
- **UI Templates (6):** `app/templates/projects/_knowledge_results.html`, `app/templates/projects/context_packet.html`, `app/templates/projects/detail.html`, `app/templates/projects/index.html`, `app/templates/projects/orchestrator.html`, `app/templates/projects/orchestrator_new.html`
- **Database Operations (122):** `DELETE:project_epistemic_fts`, `DELETE:task_dependencies`, `FTS_MATCH:ingested_files_fts`, `FTS_MATCH:knowledge_fts`, `FTS_MATCH:knowledge_records_fts`, `FTS_MATCH:project_epistemic_fts`, `INSERT:artifact_knowledge_links`, `INSERT:artifact_project_links`, `INSERT:deliverable_evaluations`, `INSERT:deliverable_revisions` *(+112 more)*
- **Config Flags:** *(none specific)*
- **Linked Tests:** `213` test cases · **Historical Audit Findings:** `AUD-0001 (resolved)`, `AUD-04 (verified_historical)`, `AUD-05 (verified_historical)`, `AUD-06 (verified_historical)`, `CIS-AUD-0002 (resolved)`, `CIS-AUD-0011 (resolved)`, `CIS-AUD-0015 (resolved)`, `CIS-AUD-0021 (resolved)`, `CIS-AUD-0027 (resolved)`, `CIS-AUD-0030 (resolved)`
- **Execution Trace:**
  1. UI Template: app/templates/projects/_knowledge_results.html
  2. HTTP Route: GET /api/v1/projects/{project_id}/artifacts -> app/routes/deliverables.py
  3. Auth Guard: authenticated_session
  4. Core Service(s): app/routes/projects.py, app/services/learning.py, app/services/metrics.py, app/services/projects.py
  5. Async/Background Primitive: app/routes/projects.py:358 [asyncio_task] ts.create_task(title=title, description=description, task_type=task_type, project_id=proje
  6. SQLite Data Access: DELETE:project_epistemic_fts, DELETE:task_dependencies, FTS_MATCH:ingested_files_fts, FTS_MATCH:knowledge_fts, FTS_MATCH:knowledge_records_fts, FTS_MATCH:project_epistemic_fts
- **Open Questions / Known Findings:**
  - Some legacy Milestone 2/5 deliverable tests fail because deliverable acceptance now strictly requires a verified backing artifact (`AUD-0033`).

### `software-studio-and-mutation-verifier` — Software Studio, Code Proposals & AST Mutation-Gated Protected Repo Verifier
- **Subsystem:** `studio_verifier` · **Verification Status:** `partially_verified_mixed_tests (35 passing, 1 failing)`
- **Purpose:** Sandboxed code-change proposals (`/studio`, `/api/v1/studio/*`) verified against an isolated remote/local sandbox repository with AST mutation testing receipts before operator promotion.
- **Routes (14):** `control_server GET:/api/v1/studio/sandbox`, `control_server GET:/api/v1/studio/runs`, `control_server POST:/api/v1/studio/runs`, `control_server GET:/api/v1/studio/runs/{run_id}`, `control_server POST:/api/v1/studio/runs/{run_id}/bundle`, `control_server POST:/api/v1/studio/runs/{run_id}/verify`, `control_server POST:/api/v1/studio/runs/{run_id}/apply`, `control_server POST:/api/v1/studio/runs/{run_id}/rollback`, `control_server GET:/studio`, `control_server POST:/studio/create` *(+4 more)*
- **Primary Services (3):** `app/routes/studio.py`, `app/services/orchestration/code_proposals.py`, `app/services/orchestration/protected_repo_verifier.py`
- **UI Templates (2):** `app/templates/studio/detail.html`, `app/templates/studio/index.html`
- **Database Operations (23):** `DELETE:software_studio_mutants`, `DELETE:software_studio_snapshots`, `INSERT:software_review_items`, `INSERT:software_studio_mutants`, `INSERT:software_studio_snapshots`, `SELECT:artifact_versions`, `SELECT:artifacts`, `SELECT:infrastructure_nodes`, `SELECT:machines`, `SELECT:orchestration_plan_revisions` *(+13 more)*
- **Config Flags:** `config:env_var:QC_ALLOWED_WORKSPACE_ROOTS`, `config:env_var:QC_KNOWN_HOSTS_PATH`
- **Linked Tests:** `40` test cases · **Historical Audit Findings:** `AUD-0002 (open)`, `AUD-06 (verified_historical)`, `CIS-AUD-0002 (resolved)`, `CIS-AUD-0007 (resolved)`, `CIS-AUD-0022 (resolved)`, `CIS-AUD-0040 (in_progress)`
- **Execution Trace:**
  1. UI Template: app/templates/studio/detail.html
  2. HTTP Route: GET /api/v1/studio/sandbox -> app/routes/studio.py
  3. Auth Guard: authenticated_principal
  4. Core Service(s): app/routes/studio.py, app/services/orchestration/code_proposals.py, app/services/orchestration/protected_repo_verifier.py
  5. Async/Background Primitive: app/routes/studio.py:175 [asyncio_task] run_in_threadpool(studio_svc.get_qwen_laptop_sandbox_passive_status)
  6. SQLite Data Access: DELETE:software_studio_mutants, DELETE:software_studio_snapshots, INSERT:software_review_items, INSERT:software_studio_mutants, INSERT:software_studio_snapshots, SELECT:artifact_versions
- **Open Questions / Known Findings:**
  - `protected_repo_verifier._ssh_client` currently uses `paramiko.AutoAddPolicy()` instead of `RejectPolicy` + `known_hosts` (`AUD-0002` HIGH — scheduled for `RT-A1`).

### `standing-watches-and-feed-monitors` — Configurable Standing Watches & Defused RSS/Atom/Web Change Monitors (Increment 21)
- **Subsystem:** `standing_watch` · **Verification Status:** `verified_by_tests (10 passing, 0 failing)`
- **Purpose:** Recurring watch definitions (`/watches`, `/api/v1/watches/*`) that poll HTTP pages and `defusedxml`-parsed RSS/Atom feeds under SSRF/DNS policy guards, computing semantic diffs and emitting alerts/artifacts.
- **Routes (19):** `control_server GET:/api/v1/watches/presets`, `control_server GET:/api/v1/watches/topics`, `control_server GET:/api/v1/watches/sentinels`, `control_server GET:/api/v1/watches/alerts`, `control_server POST:/api/v1/watches/alerts/{alert_id}/acknowledge`, `control_server GET:/api/v1/watches`, `control_server POST:/api/v1/watches`, `control_server GET:/api/v1/watches/{watch_id}`, `control_server PATCH:/api/v1/watches/{watch_id}`, `control_server DELETE:/api/v1/watches/{watch_id}` *(+9 more)*
- **Primary Services (3):** `app/routes/watches.py`, `app/services/orchestration/standing_watch.py`, `vps_agent/standing_watch_probe.py`
- **UI Templates (2):** `app/templates/watches/detail.html`, `app/templates/watches/index.html`
- **Database Operations (32):** `DELETE:standing_watch_snapshots`, `DELETE:standing_watches`, `INSERT:standing_watch_alerts`, `INSERT:standing_watch_snapshots`, `INSERT:standing_watches`, `INSERT:work_change_events`, `INSERT:work_sessions`, `INSERT:work_watched_urls`, `INSERT:work_workspace_leases`, `SELECT:infrastructure_nodes` *(+22 more)*
- **Config Flags:** *(none specific)*
- **Linked Tests:** `11` test cases · **Historical Audit Findings:** `AUD-0015 (resolved)`, `CIS-AUD-0002 (resolved)`, `CIS-AUD-0006 (resolved)`, `CIS-AUD-0035 (resolved)`
- **Execution Trace:**
  1. UI Template: app/templates/watches/detail.html
  2. HTTP Route: GET /api/v1/watches/presets -> app/routes/watches.py
  3. Auth Guard: authenticated_principal
  4. Core Service(s): app/routes/watches.py, app/services/orchestration/standing_watch.py, vps_agent/standing_watch_probe.py
  5. Async/Background Primitive: app/routes/watches.py:210 [asyncio_task] run_in_threadpool(_load)
  6. SQLite Data Access: DELETE:standing_watch_snapshots, DELETE:standing_watches, INSERT:standing_watch_alerts, INSERT:standing_watch_snapshots, INSERT:standing_watches, INSERT:work_change_events

### `system-observatory-and-alerting` — System Observatory Background Telemetry Collector, Rollups & Alerting
- **Subsystem:** `observatory` · **Verification Status:** `partially_verified_mixed_tests (15 passing, 1 failing)`
- **Purpose:** Samples local and worker CPU/RAM/swap/disk/GPU/thermal/queue metrics in a background daemon thread, computes hourly/daily SQLite rollups, evaluates alert thresholds, and serves the `/observatory` dashboard.
- **Routes (16):** `control_server GET:/api/v1/observatory/snapshots/latest`, `control_server GET:/api/v1/system/diagnostics`, `control_server GET:/observatory`, `control_server GET:/api/v1/observatory/overview`, `control_server GET:/api/v1/observatory/nodes`, `control_server GET:/api/v1/observatory/nodes/{node_id}`, `control_server GET:/api/v1/observatory/metrics`, `control_server GET:/api/v1/observatory/inference`, `control_server GET:/api/v1/observatory/tasks`, `control_server GET:/api/v1/observatory/projects` *(+6 more)*
- **Primary Services (8):** `app/routes/observatory.py`, `app/services/observatory/__init__.py`, `app/services/observatory/alerting.py`, `app/services/observatory/analytics.py`, `app/services/observatory/collector.py`, `app/services/observatory/engine.py`, `app/services/observatory/models.py`, `app/services/observatory/storage.py`
- **UI Templates (1):** `app/templates/observatory.html`
- **Database Operations (38):** `DELETE:inference_telemetry`, `DELETE:observatory_alerts`, `DELETE:telemetry_rollups_hour`, `DELETE:telemetry_rollups_minute`, `DELETE:telemetry_samples`, `INSERT:inference_telemetry`, `INSERT:observatory_alert_rules`, `INSERT:observatory_alerts`, `INSERT:telemetry_rollups_hour`, `INSERT:telemetry_rollups_minute` *(+28 more)*
- **Config Flags:** *(none specific)*
- **Linked Tests:** `19` test cases · **Historical Audit Findings:** `AUD-0038 (resolved)`, `AUD-05 (verified_historical)`, `CIS-AUD-0027 (resolved)`, `CIS-AUD-0029 (resolved)`, `CIS-AUD-0030 (resolved)`, `CIS-AUD-0038 (resolved)`
- **Execution Trace:**
  1. UI Template: app/templates/observatory.html
  2. HTTP Route: GET /api/v1/observatory/snapshots/latest -> app/routes/observatory.py
  3. Auth Guard: authenticated_session
  4. Core Service(s): app/routes/observatory.py, app/services/observatory/__init__.py, app/services/observatory/alerting.py, app/services/observatory/analytics.py
  5. Async/Background Primitive: app/services/observatory/collector.py:55 [subprocess_job] subprocess.run(cmd, capture_output=True, text=True, timeout=2.0)
  6. SQLite Data Access: DELETE:inference_telemetry, DELETE:observatory_alerts, DELETE:telemetry_rollups_hour, DELETE:telemetry_rollups_minute, DELETE:telemetry_samples, INSERT:inference_telemetry

### `tasks-and-worker-lease-protocol` — Pull-Based Worker Lease Protocol, Enrollment, Heartbeats & Execution Ledger
- **Subsystem:** `worker_leases` · **Verification Status:** `partially_verified_mixed_tests (147 passing, 16 failing)`
- **Purpose:** Pull-based worker API (`/api/v1/worker/*`) enforcing single-use enrollment tokens, SHA-256 node bearer tokens, atomic SQLite task leasing, lease extension heartbeats, script-start authorization nonces, and idempotent result submission.
- **Routes (22):** `control_server GET:/tasks`, `control_server POST:/tasks/create`, `control_server GET:/tasks/{task_id}`, `control_server POST:/tasks/{task_id}/approve`, `control_server POST:/tasks/{task_id}/cancel`, `control_server POST:/api/v1/worker/register`, `control_server POST:/api/v1/worker/enrollment-tokens`, `control_server GET:/api/v1/worker/enrollment-tokens`, `control_server DELETE:/api/v1/worker/enrollment-tokens/{token_id}`, `control_server DELETE:/api/v1/worker/tokens/{token_id}` *(+12 more)*
- **Primary Services (4):** `app/routes/tasks.py`, `app/routes/worker.py`, `app/services/tasks.py`, `app/services/worker.py`
- **UI Templates (2):** `app/templates/tasks/detail.html`, `app/templates/tasks/index.html`
- **Database Operations (53):** `DELETE:task_dependencies`, `INSERT:deliverable_revisions`, `INSERT:inference_telemetry`, `INSERT:infrastructure_nodes`, `INSERT:infrastructure_reconciliations`, `INSERT:metric_observations`, `INSERT:observatory_alerts`, `INSERT:task_dependencies`, `INSERT:task_execution_events`, `INSERT:tasks` *(+43 more)*
- **Config Flags:** *(none specific)*
- **Linked Tests:** `168` test cases · **Historical Audit Findings:** `AUD-04 (verified_historical)`, `CIS-AUD-0017 (resolved)`, `CIS-AUD-0018 (resolved)`, `CIS-AUD-0027 (resolved)`, `CIS-AUD-0030 (resolved)`, `CIS-AUD-0037 (resolved)`
- **Execution Trace:**
  1. UI Template: app/templates/tasks/detail.html
  2. HTTP Route: GET /tasks -> app/routes/tasks.py
  3. Auth Guard: authenticated_session
  4. Core Service(s): app/routes/tasks.py, app/routes/worker.py, app/services/tasks.py, app/services/worker.py
  5. Async/Background Primitive: app/routes/tasks.py:57 [asyncio_task] create_task(title=title, description=description or '', task_type=task_type, approval_requ
  6. SQLite Data Access: DELETE:task_dependencies, INSERT:deliverable_revisions, INSERT:inference_telemetry, INSERT:infrastructure_nodes, INSERT:infrastructure_reconciliations, INSERT:metric_observations

### `vps-worker-agent-and-sandbox` — Remote Pull Worker Daemon (`vps_agent`), Sandboxed Execution & Offline SQLite Buffer
- **Subsystem:** `vps_agent` · **Verification Status:** `partially_verified_mixed_tests (181 passing, 7 failing)`
- **Purpose:** Standalone daemon (`python -m vps_agent`) running on remote Linux VPS and laptop nodes with `bwrap`/Linux & Windows Job Object process containment, signed script authorization, capability reporting, and SQLite offline submission buffering (`vps_agent/buffer.py`).
- **Routes (3):** `legacy_vps_worker GET:/`, `legacy_vps_worker GET:/health`, `legacy_vps_worker POST:/tasks/execute`
- **Primary Services (23):** `vps_agent/__init__.py`, `vps_agent/__main__.py`, `vps_agent/_version.py`, `vps_agent/agent.py`, `vps_agent/bounded_process.py`, `vps_agent/buffer.py`, `vps_agent/capabilities.py`, `vps_agent/config.py` *(+15 more)*
- **UI Templates (0):** *(none)*
- **Database Operations (4):** `DELETE:pending_submissions`, `INSERT:pending_submissions`, `SELECT:pending_submissions`, `UPDATE:pending_submissions`
- **Config Flags:** `config:env_var:QC_ALLOW_PUBLIC_BIND`, `config:env_var:QC_AUTH_TOKEN`, `config:env_var:QC_CONTROLLER_URL`, `config:env_var:QC_WORKER_TOKEN`
- **Linked Tests:** `194` test cases · **Historical Audit Findings:** `AUD-0015 (resolved)`, `AUD-0022 (open)`, `AUD-0040 (open)`, `AUD-11a (partial_open)`, `AUD-11b (verified_historical)`, `AUD-11c (verified_historical)`, `CIS-AUD-0017 (resolved)`, `CIS-AUD-0019 (resolved)`, `CIS-AUD-0040 (in_progress)`
- **Execution Trace:**
  1. HTTP Route: GET / -> worker/vps_worker.py
  2. Auth Guard: none_detected
  3. Core Service(s): vps_agent/__init__.py, vps_agent/__main__.py, vps_agent/_version.py, vps_agent/agent.py
  4. Async/Background Primitive: vps_agent/agent.py:413 [background_thread] threading.Thread(target=_run_lease_heartbeats, args=(self, lease_id, stop_heartbeat, cance
  5. SQLite Data Access: DELETE:pending_submissions, INSERT:pending_submissions, SELECT:pending_submissions, UPDATE:pending_submissions
- **Open Questions / Known Findings:**
  - `vps_agent/research_runtime/retrieval.py` is a generated mirror that was mutated as a side effect during full pytest runs (`AUD-0040`).
