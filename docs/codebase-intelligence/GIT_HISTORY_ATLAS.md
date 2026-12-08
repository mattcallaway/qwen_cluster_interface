# GIT HISTORY & CODE EVOLUTION ATLAS

> Indexed Commit `2f9a21ed982d` (`repair/cis-wave1-2026-12-08`) · Generated `2026-12-08T21:05:25.043087+00:00` · Authoritative data: `docs/codebase-intelligence/data/*.jsonl` & `index.sqlite`

Indexes `142` Git commits across all `1073` tracked files.

## 1. Recent 30 Commits & Architectural Transitions

| Commit | Timestamp | Files | Tags | Subject |
|---|---|---:|---|---|
| `2f9a21e` | `2026-12-08T13:04:38` | 8 | `audit_or_remediation`, `orchestration`, `route_surface`, `tests`, `vps_worker_agent` | fix(wave1-1d): atomic CAS worker leasing, FIFO offline buffer drain, and scoped deliverable/proposal integrity |
| `41d4f06` | `2026-12-08T12:56:02` | 4 | `audit_or_remediation`, `orchestration`, `tests` | fix(wave1-1c): escalate unsandboxed host test runners to Tier 2 and unify bidirectional workspace confinement  |
| `2235a1c` | `2026-12-08T12:53:09` | 13 | `audit_or_remediation`, `auth_or_security`, `route_surface`, `tests` | fix(wave1-1b): enforce worker-token RBAC, SSR artifact authz, XSS/path/scope guards (CIS-RT-A2, CIS-RT-A4) |
| `a89f8b1` | `2026-12-08T12:37:15` | 8 | `audit_or_remediation`, `orchestration`, `tests` | fix(wave1-a): resolve CIS-AUD-0001 SSH secret leak, CIS-AUD-0005/0024 WAL restore corruption, CIS-AUD-0008 por |
| `ce111ac` | `2026-12-08T06:08:32` | 72 | `audit_or_remediation` | docs(audit): complete CIS-driven deep code audit (CIS-AUD-0001..0040) and update CIS coverage ledger |
| `33e96f7` | `2026-12-08T04:39:43` | 67 | `feature_addition` | feat(cis): build persistent Codebase Intelligence System, SQLite/JSONL query engine, incremental indexer, and  |
| `22e7f8f` | `2026-12-08T04:10:22` | 7 | `audit_or_remediation` | docs(audit): record Batch 1 repair verification results and remaining repair roadmap |
| `72bd6c6` | `2026-12-08T03:34:57` | 3 | `audit_or_remediation`, `tests` | fix(ui): HTML-escape values interpolated into innerHTML in chat context preview and observatory; no inline JS  |
| `d499e31` | `2026-12-08T03:33:27` | 2 | `audit_or_remediation`, `orchestration`, `tests` | fix(watch): parse feeds with defusedxml; DOCTYPE/entities rejected anywhere in the document (RT-D5 / AUD-0015) |
| `92796b6` | `2026-12-08T03:32:25` | 3 | `audit_or_remediation`, `orchestration`, `route_surface`, `tests` | fix(files): /work/create reports upload failures and rolls back ingested files; scope FTS ranking to requested |
| `a58fa40` | `2026-12-08T03:28:25` | 3 | `audit_or_remediation`, `tests` | fix(metrics): path-form evidence refs no longer raise NameError and are never treated as verified (RT-B1 / AUD |
| `eb918b2` | `2026-12-08T03:28:24` | 4 | `audit_or_remediation`, `dependency_change`, `tests` | test: skip torch-dependent modules when ML stack is absent; register pytest markers (RT-F1 / AUD-0003) |
| `da432b9` | `2026-12-08T03:24:24` | 57 | `audit_or_remediation` | docs(audit): add 2026-12-08 codebase health audit (35 findings, 29 repair tasks) |
| `05ad988` | `2026-12-08T02:25:08` | 19 | `auth_or_security`, `dependency_change`, `feature_addition`, `orchestration`, `route_surface`, `schema_migration`, `tests` | feat(files): add multi-format file upload, structured reader, comparison & working-memory integration (Increme |
| `f82f51b` | `2026-12-08T02:00:42` | 14 | `feature_addition`, `gpu_or_distributed_inference`, `orchestration`, `route_surface`, `tests` | feat(gpu-worker): add Phase 4 first-party CUDA qc_gpu_worker with 16-token Radix KV reuse, JSON-schema decodin |
| `80fda93` | `2026-12-08T01:37:45` | 4 | `orchestration`, `tests` | fix(software-studio): resolve operator SSH key under LocalSystem and serialize concurrent qwen-laptop sandbox  |
| `f563ebe` | `2026-12-08T01:10:33` | 14 | `feature_addition`, `orchestration`, `route_surface`, `schema_migration`, `tests` | feat(software-studio): add Phase 3 multi-file Software Studio and AST mutation-gated TDD on qwen-laptop |
| `801aaf8` | `2026-12-08T00:39:24` | 4 | `orchestration`, `tests`, `vps_worker_agent` | fix(standing-watch): preserve full structured JSON/XML probe payloads and filter retired sentinel fixtures |
| `c5547a2` | `2026-12-08T00:09:01` | 2 | `vps_worker_agent` | fix(fleet-health): guard vps_agent PID lock against recycled/exited OS PIDs and overlay live heartbeat status  |
| `5d02df9` | `2026-12-07T23:59:07` | 4 | `feature_addition`, `orchestration`, `route_surface` | feat(work-watch-ux): cross-link Work Mode sessions with 1-click Standing Watch attachment |
| `78daae5` | `2026-12-07T23:55:39` | 19 | `feature_addition`, `orchestration`, `route_surface`, `schema_migration`, `tests`, `vps_worker_agent` | feat(standing-watch): add topic-agnostic configurable Standing Watch, Linux sentinel probe, and Work Mode trig |
| `69e88a3` | `2026-12-07T23:39:47` | 1 | `auth_or_security`, `route_surface` | fix(work-mode): redirect unauthenticated /work browser requests to /auth/login |
| `a444192` | `2026-12-07T23:31:44` | 10 | `feature_addition`, `orchestration`, `route_surface`, `schema_migration`, `tests` | feat(work-mode): add compositional cross-domain DAG compiler and autonomous Work Mode workspace (Phase 1 / M25 |
| `b6777b3` | `2026-12-07T22:53:27` | 1 | — | fix(compaction): use single-shot sqlite3.backup(pages=-1) to prevent WAL writer livelock |
| `0b5a181` | `2026-12-07T22:27:16` | 11 | `auth_or_security`, `orchestration`, `route_surface`, `tests`, `vps_worker_agent` | fix(resilience): add tick circuit breaker, checkpoint idempotency, DB bloat alerts, auth backoff, and v1.1.0 c |
| `85358c8` | `2026-11-05T14:45:17` | 12 | `audit_or_remediation` | docs(audit): record R1-R4 independent verification, live interruption evidence, and finding statuses |
| `7cd9a91` | `2026-11-05T14:21:00` | 16 | `orchestration`, `tests`, `vps_worker_agent` | Harden cancellation termination, remote disconnect cleanup, and R1-R4 verification suites |
| `1d8a07f` | `2026-11-05T02:06:10` | 8 | `audit_or_remediation` | Publish Audit Remediation R1-R4 verification evidence and updated register/matrices |
| `3c5af4a` | `2026-11-05T01:58:36` | 13 | `audit_or_remediation`, `feature_addition`, `gpu_or_distributed_inference`, `orchestration`, `schema_migration`, `tests`, `vps_worker_agent` | Implement Audit Increment R4: lifecycle consistency, lease cancellation, remote cleanup, and capability truth  |
| `acec0e3` | `2026-11-05T01:47:18` | 7 | `audit_or_remediation`, `orchestration`, `tests` | fix(audit-r3): remediate AUD-01, AUD-02, AUD-08, AUD-10a, and AUD-12 grounding, tool contracts, grant rules, a |

## 2. Top 25 Highest-Churn Tracked Files

| File | Subsystem | Commits Touching File | Last Modified Commit |
|---|---|---:|---|
| `docs/verified-work/README.md` | `audit_and_docs` | **27** | `85358c8` |
| `app/migrations.py` | `core_control_server` | **24** | `05ad988` |
| `docs/verified-work/ACCEPTANCE_MATRIX.md` | `audit_and_docs` | **23** | `1d8a07f` |
| `docs/verified-work/TECHMAP.md` | `audit_and_docs` | **22** | `85358c8` |
| `app/services/worker.py` | `worker_leases` | **17** | `2f9a21e` |
| `app/main.py` | `core_control_server` | **16** | `05ad988` |
| `vps_agent/executor.py` | `vps_agent` | **15** | `78daae5` |
| `README.md` | `audit_and_docs` | **14** | `a74a35a` |
| `app/services/orchestration/engine.py` | `orchestration` | **14** | `0b5a181` |
| `vps_agent/agent.py` | `vps_agent` | **14** | `2f9a21e` |
| `app/services/inference.py` | `inference_routing` | **13** | `a89f8b1` |
| `TECHMAP.md` | `audit_and_docs` | **12** | `a74a35a` |
| `app/services/orchestration/deliberate_loop.py` | `orchestration` | **12** | `05ad988` |
| `app/routes/chat.py` | `inference_routing` | **11** | `2235a1c` |
| `app/routes/worker.py` | `worker_leases` | **11** | `8e15335` |
| `app/templates/projects/detail.html` | `projects_tasks_metrics` | **11** | `05ad988` |
| `docs/verified-work/INCREMENT_17_REPAIR_AND_EVALUATION_REPORT.md` | `audit_and_docs` | **11** | `0706804` |
| `app/services/paged_kv/manager.py` | `paged_kv` | **10** | `53576c1` |
| `app/templates/base.html` | `web_ui` | **10** | `05ad988` |
| `docs/verified-work/RELEASE_PR_INCREMENT17.md` | `audit_and_docs` | **10** | `0706804` |
| `tests/test_migrations.py` | `tests` | **10** | `a593e59` |
| `app/routes/projects.py` | `projects_tasks_metrics` | **9** | `2f9a21e` |
| `app/services/orchestration/planner.py` | `orchestration` | **9** | `ea09142` |
| `app/services/orchestration/work_mode.py` | `work_mode` | **9** | `2f9a21e` |
| `tests/test_vps_agent.py` | `tests` | **9** | `ea09142` |

## 3. Historical Co-Change Coupled File Pairs (Top 30)

> Pairs with `Direct Import = No` frequently change together across commits despite having no direct `import` edge — inspect both whenever modifying either file.

| File A | File B | Co-Change Commits | Jaccard | Direct Import? |
|---|---|---:|---:|---|
| `app/services/worker.py` | `vps_agent/agent.py` | **9** | 0.529 | **No (Hidden Coupling)** |
| `app/migrations.py` | `tests/test_migrations.py` | **9** | 0.409 | Yes |
| `app/routes/projects.py` | `app/templates/projects/detail.html` | **8** | 0.800 | **No (Hidden Coupling)** |
| `app/main.py` | `app/templates/base.html` | **8** | 0.615 | **No (Hidden Coupling)** |
| `tests/test_vps_agent.py` | `vps_agent/executor.py` | **8** | 0.571 | Yes |
| `app/routes/worker.py` | `app/services/worker.py` | **8** | 0.533 | Yes |
| `app/main.py` | `app/migrations.py` | **8** | 0.308 | **No (Hidden Coupling)** |
| `app/migrations.py` | `app/services/orchestration/deliberate_loop.py` | **8** | 0.308 | **No (Hidden Coupling)** |
| `app/routes/worker.py` | `vps_agent/agent.py` | **7** | 0.500 | **No (Hidden Coupling)** |
| `vps_agent/agent.py` | `vps_agent/executor.py` | **7** | 0.368 | Yes |
| `app/services/worker.py` | `vps_agent/executor.py` | **7** | 0.333 | **No (Hidden Coupling)** |
| `app/migrations.py` | `app/routes/projects.py` | **7** | 0.292 | **No (Hidden Coupling)** |
| `app/migrations.py` | `app/templates/base.html` | **7** | 0.292 | **No (Hidden Coupling)** |
| `app/migrations.py` | `app/templates/projects/detail.html` | **7** | 0.292 | **No (Hidden Coupling)** |
| `app/services/orchestration/compositional_dag.py` | `app/services/orchestration/work_mode.py` | **6** | 0.667 | Yes |
| `app/services/paged_kv/manager.py` | `app/services/paged_kv/store.py` | **6** | 0.600 | Yes |
| `app/migrations.py` | `vps_agent/executor.py` | **6** | 0.200 | **No (Hidden Coupling)** |
| `app/services/paged_kv/hasher.py` | `app/services/paged_kv/manager.py` | **5** | 0.500 | Yes |
| `app/services/orchestration/deliberate_loop.py` | `app/services/orchestration/tool_catalogue.py` | **5** | 0.357 | Yes |
| `vps_agent/agent.py` | `vps_agent/config.py` | **5** | 0.333 | Yes |
| `app/services/orchestration/deliberate_loop.py` | `app/services/orchestration/working_memory.py` | **5** | 0.333 | Yes |
| `app/migrations.py` | `app/services/orchestration/context_manager.py` | **5** | 0.227 | **No (Hidden Coupling)** |
| `app/migrations.py` | `vps_agent/agent.py` | **5** | 0.172 | **No (Hidden Coupling)** |
| `app/migrations.py` | `app/services/worker.py` | **5** | 0.161 | **No (Hidden Coupling)** |
| `app/services/paged_kv/page_table.py` | `app/services/paged_kv/store.py` | **4** | 0.667 | **No (Hidden Coupling)** |
| `app/services/orchestration/planner.py` | `app/services/orchestration/task_graph.py` | **4** | 0.667 | Yes |
| `app/services/paged_kv/hasher.py` | `app/services/paged_kv/store.py` | **4** | 0.571 | **No (Hidden Coupling)** |
| `tests/test_worker_api.py` | `vps_agent/config.py` | **4** | 0.500 | Yes |
| `app/services/orchestration/work_mode.py` | `app/templates/work/detail.html` | **4** | 0.444 | **No (Hidden Coupling)** |
| `app/services/orchestration/protected_repo_verifier.py` | `app/services/orchestration/working_memory.py` | **4** | 0.400 | **No (Hidden Coupling)** |
