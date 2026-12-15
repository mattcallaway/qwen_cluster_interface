# GIT HISTORY & CODE EVOLUTION ATLAS

> Indexed Commit `607018cca13b` (`refactor/deliberation-engine-2026-12-14`) · Generated `2026-12-15T09:30:32.957585+00:00` · Authoritative data: `docs/codebase-intelligence/data/*.jsonl` & `index.sqlite`

Indexes `165` Git commits across all `1109` tracked files.

## 1. Recent 30 Commits & Architectural Transitions

| Commit | Timestamp | Files | Tags | Subject |
|---|---|---:|---|---|
| `607018c` | `2026-12-15T01:30:15` | 14 | `orchestration` | Phase 7: finalize coordinator decomposition, worker prompt compaction, and validation docs |
| `eb7357f` | `2026-12-15T00:15:03` | 9 | `feature_addition`, `orchestration`, `tests` | feat,perf(deliberation): integrate verified procedure reuse, validated model action selection, dynamic unfamil |
| `2de42c1` | `2026-12-15T00:07:16` | 13 | `orchestration`, `refactor`, `tests` | refactor(deliberation): decompose deliberate_loop into focused modules with 394-line coordinator and full faca |
| `45b20e9` | `2026-12-14T23:57:15` | 3 | `orchestration`, `tests` | fix(deliberation): token-bounded domain resolution, scoped contract rebinding, and proposal vs tool-invocation |
| `1e83f99` | `2026-12-14T23:49:46` | 10 | `orchestration`, `tests` | fix(deliberation): strict partial-progress completion policy, exact Decimal memo verification, financial schem |
| `e39cb79` | `2026-12-14T23:40:02` | 5 | `orchestration`, `route_surface`, `tests` | fix(deliberation): immutable domain-input revisions, epistemic eligibility partitioning, and research verifica |
| `78fe782` | `2026-12-14T23:30:59` | 2 | `orchestration`, `refactor` | refactor(deliberation): apply behavior-preserving cleanup.patch and extract deliberate_benchmarks |
| `248dffc` | `2026-12-14T23:29:00` | 13 | `tests` | docs,test(deliberation): establish Phase 0/1 baseline docs, unified issue register, and red/green characteriza |
| `9f3baa4` | `2026-12-08T22:48:11` | 40 | — | chore(workspace,cis): archive 776 historical untracked files locally and refresh CIS index |
| `156cae5` | `2026-12-08T22:40:45` | 35 | `orchestration`, `route_surface`, `tests`, `vps_worker_agent` | test(baseline): modernize 66 legacy pre-CIS tests and fix uncovered orchestration/research edges |
| `0e4de8f` | `2026-12-08T20:58:03` | 33 | — | chore(cis): refresh codebase intelligence index after post-Wave-4 full-suite regression verification |
| `7602cbc` | `2026-12-08T20:55:44` | 7 | `orchestration`, `tests` | fix(tests): eliminate all 11 post-Wave-4 full-suite regressions and ui_states DB lock leak |
| `4dc22e9` | `2026-12-08T18:22:06` | 40 | `audit_or_remediation` | docs(cis): mark CIS-RT-H1 and CIS-AUD-0040 completed (24/24 tasks, 40/40 findings) and finalize CIS index |
| `f3516e1` | `2026-12-08T18:20:02` | 4 | `audit_or_remediation` | fix(wave4): resolve intra-IIFE JS calls and Python <locals> closures in CIS call graph (CIS-RT-H1) |
| `0444eb9` | `2026-12-08T17:45:56` | 43 | — | docs(cis): record Wave 3 P2 repair completions (23/24 tasks, 39/40 findings) and refresh CIS index & atlases |
| `6198390` | `2026-12-08T17:43:48` | 30 | `audit_or_remediation`, `gpu_or_distributed_inference`, `orchestration`, `route_surface`, `tests`, `vps_worker_agent` | fix(wave3-3b): preserve Stage-7 contradiction governance, relocate test harness, make GET routes idempotent, e |
| `319b6dc` | `2026-12-08T17:18:07` | 12 | `audit_or_remediation`, `orchestration`, `route_surface` | fix(wave3-3a): isolate standalone chat, migrate context packets to M13 artifacts, fix OpenAI/probe routing, an |
| `4d6bce2` | `2026-12-08T15:05:33` | 43 | — | docs(cis): record Wave 2 P1 repair completions and refresh CIS index & atlases |
| `d68d7ba` | `2026-12-08T15:03:14` | 27 | `audit_or_remediation`, `auth_or_security`, `gpu_or_distributed_inference`, `orchestration`, `route_surface`, `tests` | fix(wave2-2d): serialize ticks/work sessions, reserve GPU KV slots, preserve Studio snapshots, and close all S |
| `37034f9` | `2026-12-08T14:46:49` | 19 | `audit_or_remediation`, `orchestration`, `route_surface`, `tests` | fix(wave2-2c): harden orchestration evaluation, work mode approvals, watch SSRF, and UI route contracts (CIS-R |
| `314cfae` | `2026-12-08T14:29:23` | 12 | `audit_or_remediation`, `orchestration`, `tests`, `vps_worker_agent` | fix(wave2-2b): add POSIX bounded process supervision, mask /etc/qwen-collective, and harden research FK/citati |
| `f0f51b5` | `2026-12-08T14:15:12` | 13 | `audit_or_remediation`, `gpu_or_distributed_inference`, `orchestration`, `route_surface`, `tests` | fix(wave2-2a): lock down outbound SSRF, enforce streaming ZIP/RTF guards, and sync PagedKV disk eviction + pip |
| `ce5421f` | `2026-12-08T13:06:43` | 43 | `audit_or_remediation` | chore(cis-wave1): update audit ledger statuses and refresh CIS index after Wave 1 P0 repairs |
| `2f9a21e` | `2026-12-08T13:04:38` | 8 | `audit_or_remediation`, `orchestration`, `route_surface`, `tests`, `vps_worker_agent` | fix(wave1-1d): atomic CAS worker leasing, FIFO offline buffer drain, and scoped deliverable/proposal integrity |
| `41d4f06` | `2026-12-08T12:56:02` | 4 | `audit_or_remediation`, `orchestration`, `tests` | fix(wave1-1c): escalate unsandboxed host test runners to Tier 2 and unify bidirectional workspace confinement  |
| `2235a1c` | `2026-12-08T12:53:09` | 13 | `audit_or_remediation`, `auth_or_security`, `route_surface`, `tests` | fix(wave1-1b): enforce worker-token RBAC, SSR artifact authz, XSS/path/scope guards (CIS-RT-A2, CIS-RT-A4) |
| `a89f8b1` | `2026-12-08T12:37:15` | 8 | `audit_or_remediation`, `orchestration`, `tests` | fix(wave1-a): resolve CIS-AUD-0001 SSH secret leak, CIS-AUD-0005/0024 WAL restore corruption, CIS-AUD-0008 por |
| `ce111ac` | `2026-12-08T06:08:32` | 72 | `audit_or_remediation` | docs(audit): complete CIS-driven deep code audit (CIS-AUD-0001..0040) and update CIS coverage ledger |
| `33e96f7` | `2026-12-08T04:39:43` | 67 | `feature_addition` | feat(cis): build persistent Codebase Intelligence System, SQLite/JSONL query engine, incremental indexer, and  |
| `22e7f8f` | `2026-12-08T04:10:22` | 7 | `audit_or_remediation` | docs(audit): record Batch 1 repair verification results and remaining repair roadmap |

## 2. Top 25 Highest-Churn Tracked Files

| File | Subsystem | Commits Touching File | Last Modified Commit |
|---|---|---:|---|
| `docs/verified-work/README.md` | `audit_and_docs` | **27** | `85358c8` |
| `app/migrations.py` | `core_control_server` | **24** | `05ad988` |
| `docs/verified-work/ACCEPTANCE_MATRIX.md` | `audit_and_docs` | **23** | `1d8a07f` |
| `docs/verified-work/TECHMAP.md` | `audit_and_docs` | **22** | `85358c8` |
| `app/services/orchestration/deliberate_loop.py` | `orchestration` | **20** | `607018c` |
| `app/services/worker.py` | `worker_leases` | **18** | `7602cbc` |
| `app/services/inference.py` | `inference_routing` | **17** | `6198390` |
| `app/services/orchestration/engine.py` | `orchestration` | **17** | `156cae5` |
| `app/main.py` | `core_control_server` | **16** | `05ad988` |
| `app/routes/chat.py` | `inference_routing` | **16** | `e39cb79` |
| `vps_agent/agent.py` | `vps_agent` | **16** | `156cae5` |
| `vps_agent/executor.py` | `vps_agent` | **16** | `314cfae` |
| `README.md` | `audit_and_docs` | **14** | `a74a35a` |
| `TECHMAP.md` | `audit_and_docs` | **12** | `a74a35a` |
| `app/services/orchestration/work_mode.py` | `work_mode` | **12** | `1e83f99` |
| `app/templates/projects/detail.html` | `projects_tasks_metrics` | **12** | `37034f9` |
| `app/routes/worker.py` | `worker_leases` | **11** | `8e15335` |
| `app/services/paged_kv/manager.py` | `paged_kv` | **11** | `f0f51b5` |
| `app/templates/base.html` | `web_ui` | **11** | `37034f9` |
| `docs/verified-work/INCREMENT_17_REPAIR_AND_EVALUATION_REPORT.md` | `audit_and_docs` | **11** | `0706804` |
| `app/services/context_packet.py` | `knowledge_memory` | **10** | `7602cbc` |
| `app/services/orchestration/planner.py` | `orchestration` | **10** | `37034f9` |
| `app/services/orchestration/tool_catalogue.py` | `orchestration` | **10** | `1e83f99` |
| `app/services/orchestration/working_memory.py` | `orchestration` | **10** | `eb7357f` |
| `docs/verified-work/RELEASE_PR_INCREMENT17.md` | `audit_and_docs` | **10** | `0706804` |

## 3. Historical Co-Change Coupled File Pairs (Top 30)

> Pairs with `Direct Import = No` frequently change together across commits despite having no direct `import` edge — inspect both whenever modifying either file.

| File A | File B | Co-Change Commits | Jaccard | Direct Import? |
|---|---|---:|---:|---|
| `app/services/worker.py` | `vps_agent/agent.py` | **9** | 0.500 | **No (Hidden Coupling)** |
| `app/migrations.py` | `tests/test_migrations.py` | **9** | 0.409 | Yes |
| `app/services/orchestration/compositional_dag.py` | `app/services/orchestration/work_mode.py` | **8** | 0.727 | Yes |
| `app/routes/projects.py` | `app/templates/projects/detail.html` | **8** | 0.727 | **No (Hidden Coupling)** |
| `app/main.py` | `app/templates/base.html` | **8** | 0.571 | **No (Hidden Coupling)** |
| `tests/test_vps_agent.py` | `vps_agent/executor.py` | **8** | 0.533 | Yes |
| `app/routes/worker.py` | `app/services/worker.py` | **8** | 0.500 | Yes |
| `app/main.py` | `app/migrations.py` | **8** | 0.308 | **No (Hidden Coupling)** |
| `app/migrations.py` | `app/services/orchestration/deliberate_loop.py` | **8** | 0.242 | **No (Hidden Coupling)** |
| `app/services/paged_kv/manager.py` | `app/services/paged_kv/store.py` | **7** | 0.636 | Yes |
| `app/routes/worker.py` | `vps_agent/agent.py` | **7** | 0.500 | **No (Hidden Coupling)** |
| `vps_agent/agent.py` | `vps_agent/executor.py` | **7** | 0.350 | Yes |
| `app/services/orchestration/deliberate_loop.py` | `app/services/orchestration/tool_catalogue.py` | **7** | 0.333 | Yes |
| `app/services/worker.py` | `vps_agent/executor.py` | **7** | 0.304 | **No (Hidden Coupling)** |
| `app/migrations.py` | `app/routes/projects.py` | **7** | 0.292 | **No (Hidden Coupling)** |
| `app/migrations.py` | `app/templates/base.html` | **7** | 0.280 | **No (Hidden Coupling)** |
| `app/migrations.py` | `app/templates/projects/detail.html` | **7** | 0.280 | **No (Hidden Coupling)** |
| `app/services/paged_kv/hasher.py` | `app/services/paged_kv/manager.py` | **6** | 0.545 | Yes |
| `app/services/orchestration/deliberate_loop.py` | `app/services/orchestration/working_memory.py` | **6** | 0.273 | Yes |
| `app/migrations.py` | `vps_agent/executor.py` | **6** | 0.194 | **No (Hidden Coupling)** |
| `app/services/orchestration/planner.py` | `app/services/orchestration/task_graph.py` | **5** | 0.714 | Yes |
| `app/services/paged_kv/hasher.py` | `app/services/paged_kv/store.py` | **5** | 0.625 | **No (Hidden Coupling)** |
| `app/services/orchestration/compositional_dag.py` | `app/templates/base.html` | **5** | 0.385 | **No (Hidden Coupling)** |
| `app/services/orchestration/engine.py` | `app/services/orchestration/planner.py` | **5** | 0.385 | Yes |
| `app/services/orchestration/engine.py` | `app/services/orchestration/task_graph.py` | **5** | 0.385 | Yes |
| `vps_agent/agent.py` | `vps_agent/config.py` | **5** | 0.333 | Yes |
| `app/services/orchestration/work_mode.py` | `app/templates/base.html` | **5** | 0.312 | **No (Hidden Coupling)** |
| `app/services/inference.py` | `app/services/paged_kv/manager.py` | **5** | 0.263 | **No (Hidden Coupling)** |
| `app/services/orchestration/compositional_dag.py` | `app/services/orchestration/deliberate_loop.py` | **5** | 0.227 | **No (Hidden Coupling)** |
| `app/migrations.py` | `app/services/orchestration/context_manager.py` | **5** | 0.227 | **No (Hidden Coupling)** |
