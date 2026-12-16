# CONCURRENCY & BACKGROUND EXECUTION MAP

> Indexed Commit `7fbdee16ff04` (`refactor/deliberation-phase-8-10-2026-12-15`) · Generated `2026-12-16T00:53:08.807059+00:00` · Authoritative data: `docs/codebase-intelligence/data/*.jsonl` & `index.sqlite`

> [!WARNING]
> This is a **structural concurrency map**, not a proof of race-condition absence. No deep multi-thread/multi-node race audit was performed in the prior partial audit.

## 1. Concurrency Primitives Inventory

| Primitive Category | Count | Primary Contention / Lifecycle Risk |
|---|---:|---|
| `db_immediate_txn` | **222** | Query details via `query_index concurrency --kind db_immediate_txn` |
| `asyncio_task` | **79** | Query details via `query_index concurrency --kind asyncio_task` |
| `thread_lock` | **37** | Query details via `query_index concurrency --kind thread_lock` |
| `subprocess_job` | **24** | Query details via `query_index concurrency --kind subprocess_job` |
| `background_thread` | **11** | Query details via `query_index concurrency --kind background_thread` |
| `cancellation_token` | **4** | Query details via `query_index concurrency --kind cancellation_token` |
| `worker_lease` | **1** | Query details via `query_index concurrency --kind worker_lease` |

## 2. Top 25 Concurrency-Dense Modules

| File | Subsystem | Primitive Sites | Categories Present |
|---|---|---:|---|
| `app/services/orchestration/engine.py` | `orchestration` | **30** | `thread_lock,background_thread,db_immediate_txn,asyncio_task` |
| `app/services/orchestration/work_mode.py` | `work_mode` | **23** | `thread_lock,db_immediate_txn,subprocess_job` |
| `app/services/orchestration/working_memory.py` | `orchestration` | **22** | `thread_lock,db_immediate_txn` |
| `app/routes/chat.py` | `inference_routing` | **15** | `asyncio_task` |
| `app/services/knowledge_store.py` | `knowledge_memory` | **13** | `db_immediate_txn` |
| `app/services/infrastructure.py` | `machines_infrastructure` | **13** | `db_immediate_txn` |
| `qc_gpu_worker/daemon.py` | `qc_gpu_worker` | **12** | `thread_lock,cancellation_token,asyncio_task,subprocess_job` |
| `app/services/projects.py` | `projects_tasks_metrics` | **12** | `db_immediate_txn` |
| `app/services/orchestration/standing_watch.py` | `standing_watch` | **12** | `asyncio_task,db_immediate_txn` |
| `app/routes/work.py` | `work_mode` | **11** | `asyncio_task` |
| `app/services/orchestration/software_studio.py` | `studio_verifier` | **10** | `db_immediate_txn` |
| `app/services/artifacts/service.py` | `artifacts_deliverables` | **10** | `db_immediate_txn` |
| `app/routes/research.py` | `research` | **10** | `asyncio_task` |
| `app/services/orchestration/model_router.py` | `orchestration` | **9** | `db_immediate_txn,asyncio_task` |
| `app/routes/studio.py` | `studio_verifier` | **9** | `asyncio_task` |
| `vps_agent/bounded_process.py` | `vps_agent` | **8** | `thread_lock,subprocess_job,background_thread` |
| `app/services/proposals.py` | `core_control_server` | **8** | `db_immediate_txn,asyncio_task` |
| `app/routes/watches.py` | `standing_watch` | **8** | `asyncio_task` |
| `app/routes/files.py` | `file_ingestion` | **7** | `asyncio_task` |
| `vps_agent/executor.py` | `vps_agent` | **6** | `thread_lock,background_thread` |
| `app/services/orchestration/planner.py` | `orchestration` | **6** | `db_immediate_txn` |
| `app/services/metrics.py` | `projects_tasks_metrics` | **6** | `db_immediate_txn` |
| `vps_agent/linux_sandbox.py` | `vps_agent` | **5** | `thread_lock,subprocess_job,background_thread` |
| `app/services/orchestration/research_checkpoint.py` | `orchestration` | **5** | `db_immediate_txn` |
| `app/services/orchestration/execution_handlers/repository_workflow.py` | `orchestration` | **5** | `db_immediate_txn` |

## 3. Background Threads, Worker Leases & Hardware Cancellation Sites

| Location | Enclosing Symbol | Expression |
|---|---|---|
| `app/services/observatory/engine.py:100` | `symbol:app.services.observatory.engine:start_background` | `threading.Thread(target=_background_loop, args=(_STOP_EVENT,), daemon=True, name='SystemObservatoryEngine')` |
| `app/services/orchestration/engine.py:2014` | `symbol:app.services.orchestration.engine:start_background` | `threading.Thread(target=_loop, name='orchestrator', daemon=True)` |
| `app/services/pipeline_parallel/stage1_server.py:102` | `symbol:app.services.pipeline_parallel.stage1_server:Stage1SocketServer.start` | `threading.Thread(target=self._serve_loop, daemon=True)` |
| `app/services/pipeline_parallel/stage1_server.py:151` | `symbol:app.services.pipeline_parallel.stage1_server:Stage1SocketServer._serve_loop` | `threading.Thread(target=self._handle_client, args=(conn, addr), daemon=True)` |
| `app/services/research/browser_proxy.py:80` | `symbol:app.services.research.browser_proxy:OutboundFilteringProxy.start` | `threading.Thread(target=self._serve_loop, daemon=True, name='BrowserFilteringProxy')` |
| `app/services/research/browser_proxy.py:119` | `symbol:app.services.research.browser_proxy:OutboundFilteringProxy._serve_loop` | `threading.Thread(target=self._handle_client, args=(client_sock, client_addr), daemon=True)` |
| `vps_agent/agent.py:427` | `symbol:vps_agent.agent:VPSWorkerAgent.poll_and_execute_task` | `threading.Thread(target=_run_lease_heartbeats, args=(self, lease_id, stop_heartbeat, cancel_execution), daemon` |
| `vps_agent/bounded_process.py:89` | `symbol:vps_agent.bounded_process:_run_bounded_process_posix` | `threading.Thread(target=drain, args=(stream, index), daemon=True)` |
| `vps_agent/bounded_process.py:186` | `symbol:vps_agent.bounded_process:run_bounded_process` | `threading.Thread(target=drain, args=(stream, index), daemon=True)` |
| `vps_agent/executor.py:378` | `symbol:vps_agent.executor:_execute_cancellable_http_json` | `threading.Thread(target=_do_request, daemon=True)` |
| `vps_agent/linux_sandbox.py:242` | `symbol:vps_agent.linux_sandbox:run_linux_candidate` | `threading.Thread(target=read, args=(stream, index), daemon=True)` |
| `qc_gpu_worker/daemon.py:190` | `symbol:qc_gpu_worker.daemon:LlamaCppEngineSupervisor.start_or_switch_model` | `r.trigger_cancel(disconnect=False)` |
| `qc_gpu_worker/daemon.py:341` | `symbol:qc_gpu_worker.daemon:LlamaCppEngineSupervisor.cancel_request` | `rec.trigger_cancel(disconnect=False)` |
| `qc_gpu_worker/daemon.py:510` | `symbol:qc_gpu_worker.daemon:LlamaCppEngineSupervisor.execute_completion` | `http_request.is_disconnected()` |
| `qc_gpu_worker/daemon.py:511` | `symbol:qc_gpu_worker.daemon:LlamaCppEngineSupervisor.execute_completion` | `active_rec.trigger_cancel(disconnect=True)` |
| `app/routes/worker.py:460` | `symbol:app.routes.worker:lease_task` | `worker_svc.lease_task_for_worker(worker_id=req.worker_id, supported_categories=req.supported_categories, lease` |

## 4. Workflows Requiring Deep Future Concurrency Audit

1. **SQLite `BEGIN IMMEDIATE` Contention Under Dual Background Loops (`app/services/orchestration/engine.py` + `app/services/observatory/engine.py` + Worker Heartbeats):** Verify no LLM HTTP calls or SSH probes execute while holding an open `db_transaction()`.
2. **Worker Lease Expiry vs Late Submission Fencing (`app/services/worker.py` & `vps_agent/buffer.py`):** Verify stale lease submissions after network partition cannot overwrite re-leased task outputs.
3. **Local GPU `RadixSlotRouter` Pinning vs `<50 ms` Hardware Abort (`qc_gpu_worker/daemon.py` & `radix_slot_router.py`):** Verify concurrent cancellation + slot release under overlapping requests cannot corrupt pinned KV prefix accounting.
4. **Work Mode Workspace Leases & Parallel DAG Blocks (`app/services/orchestration/working_memory.py` & `compositional_dag.py`):** Verify parallel block execution and `ParkOrCancelCleanupError` rollback invariants.
