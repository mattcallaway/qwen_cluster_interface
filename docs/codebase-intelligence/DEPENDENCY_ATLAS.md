# DEPENDENCY & COUPLING ATLAS

> Indexed Commit `8718483dc3a2` (`refactor/deliberation-phase-8-10-2026-12-15`) · Generated `2026-12-15T23:39:16.725697+00:00` · Authoritative data: `docs/codebase-intelligence/data/*.jsonl` & `index.sqlite`

## 1. Highest Fan-In Production Modules (Blast-Radius Hubs)

| Module File | Production Importer Files |
|---|---:|
| `app/database.py` | **78** |
| `app/config.py` | **40** |
| `app/services/orchestration/common.py` | **37** |
| `app/services/projects.py` | **29** |
| `app/auth.py` | **24** |
| `app/services/orchestration/working_memory.py` | **19** |
| `app/services/orchestration/intake.py` | **18** |
| `app/services/orchestration/context_manager.py` | **14** |
| `app/services/artifacts/__init__.py` | **13** |
| `app/services/deliverables.py` | **12** |
| `app/services/orchestration/telemetry.py` | **12** |
| `app/services/orchestration/tool_catalogue.py` | **12** |
| `app/services/tasks.py` | **11** |
| `app/services/inference.py` | **10** |
| `app/services/orchestration/file_ingestion.py` | **10** |
| `app/services/orchestration/model_router.py` | **10** |
| `app/services/knowledge.py` | **9** |
| `app/services/knowledge_store.py` | **9** |
| `app/services/observatory/storage.py` | **9** |
| `app/services/orchestration/engine.py` | **9** |
| `app/services/orchestration/work_mode.py` | **9** |
| `app/services/research/retrieval.py` | **9** |
| `app/services/orchestration/task_graph.py` | **8** |
| `app/services/research/extraction.py` | **8** |
| `app/services/research/policy.py` | **8** |

## 2. Cross-Subsystem Import Matrix (Top 35 Directed Edges)

| Source Subsystem | Target Subsystem | Import Statements |
|---|---|---:|
| `orchestration` | `core_control_server` | 49 |
| `audit_and_docs` | `core_control_server` | 34 |
| `work_mode` | `orchestration` | 26 |
| `knowledge_memory` | `core_control_server` | 17 |
| `research` | `core_control_server` | 15 |
| `file_ingestion` | `orchestration` | 14 |
| `orchestration` | `artifacts_deliverables` | 14 |
| `audit_and_docs` | `projects_tasks_metrics` | 13 |
| `machines_infrastructure` | `core_control_server` | 13 |
| `orchestration` | `knowledge_memory` | 13 |
| `orchestration` | `research` | 13 |
| `standing_watch` | `orchestration` | 13 |
| `studio_verifier` | `orchestration` | 13 |
| `studio_verifier` | `core_control_server` | 12 |
| `audit_and_docs` | `codebase_intelligence` | 11 |
| `studio_verifier` | `vps_agent` | 11 |
| `inference_routing` | `core_control_server` | 10 |
| `knowledge_memory` | `projects_tasks_metrics` | 10 |
| `orchestration` | `projects_tasks_metrics` | 10 |
| `audit_and_docs` | `orchestration` | 9 |
| `orchestration` | `studio_verifier` | 9 |
| `projects_tasks_metrics` | `core_control_server` | 9 |
| `artifacts_deliverables` | `core_control_server` | 8 |
| `inference_routing` | `auth_security` | 8 |
| `projects_tasks_metrics` | `knowledge_memory` | 8 |
| `root_misc` | `orchestration` | 8 |
| `web_ui` | `core_control_server` | 8 |
| `artifacts_deliverables` | `projects_tasks_metrics` | 7 |
| `observatory` | `core_control_server` | 7 |
| `qc_gpu_worker` | `paged_kv` | 7 |
| `audit_and_docs` | `vps_agent` | 6 |
| `inference_routing` | `orchestration` | 6 |
| `machines_infrastructure` | `auth_security` | 6 |
| `machines_infrastructure` | `projects_tasks_metrics` | 6 |
| `projects_tasks_metrics` | `auth_security` | 6 |

## 3. Third-Party Package Imports in Non-Test Code

| Imported Module | Importing Files | Guarded by `try/except ImportError`? |
|---|---:|---|
| `fastapi` | 23 | No |
| `fastapi.responses` | 21 | No |
| `fastapi.templating` | 18 | No |
| `httpx` | 10 | No |
| `paramiko` | 8 | Yes |
| `starlette.concurrency` | 7 | No |
| `pydantic` | 6 | No |
| `bs4` | 4 | Yes |
| `uvicorn` | 3 | No |
| `torch` | 3 | Yes |
| `starlette.testclient` | 3 | No |
| `pytest` | 3 | No |
| `pypdf` | 3 | Yes |
| `findings_data` | 3 | No |
| `transformers` | 2 | Yes |
| `requests` | 2 | Yes |
| `httpx._config` | 2 | No |
| `httpcore._exceptions` | 2 | No |
| `httpcore._backends.sync` | 2 | No |
| `httpcore` | 2 | No |
| `findings_tests` | 2 | No |
| `dotenv` | 2 | Yes |
| `defusedxml.common` | 2 | No |
| `defusedxml` | 2 | No |
| `accept` | 2 | No |
| `yaml` | 1 | No |
| `xlrd` | 1 | No |
| `torch.nn` | 1 | Yes |
| `test_orchestrator_units` | 1 | No |
| `starlette.types` | 1 | No |
| `starlette.requests` | 1 | No |
| `repair_tasks_data` | 1 | No |
| `playwright.sync_api` | 1 | Yes |
| `markdown.treeprocessors` | 1 | No |
| `markdown.extensions` | 1 | No |
| `markdown` | 1 | No |
| `findings_data_part2` | 1 | No |
| `findings_data_part1` | 1 | No |
| `fastapi.staticfiles` | 1 | No |
| `duckduckgo_search` | 1 | Yes |
