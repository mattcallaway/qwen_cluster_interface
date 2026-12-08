# 08 — Concurrency, Async Execution, Locking & Resource Lifecycle Report

CIS indexed **`330` concurrency primitives** across threads, `asyncio`, `subprocess`, locks, and semaphores. Deep review uncovered six major concurrency and resource-management failure modes:

## 1. Distributed Worker Lease & Offline Buffer Races (`CIS-AUD-0017`, `CIS-AUD-0018`)
- **Split-Transaction Double Claim (`app/services/worker.py:1175-1289`)**: `lease_task_for_worker()` reads a `'queued'` task, closes the DB connection to evaluate node capabilities, and opens a second transaction running `UPDATE tasks SET status = 'in_progress' WHERE id = ?` **without `AND status = 'queued'` or `rowcount == 1`**. Two concurrent worker polls claim the same task and create two active leases.
- **Inert `attempt_count=1` & `lease_id=None` Ride-Along**: `tasks.attempt_count` is never incremented across lease expirations, `complete_leased_task(lease_id=None)` writes CAS artifacts before checking lease validity, and `record_worker_heartbeat()` extends `lease_expires_at` without `AND lease_expires_at > ?`.
- **FIFO Deadlock & Credential Self-Brick (`vps_agent/agent.py:237-290, 501-510`)**: `flush_offline_buffer()` stalls permanently behind any HTTP 409/404 response, and `_post()` wipes `worker_token.json` on any HTTP 403 while `register_worker_node()` revokes active worker tokens before checking single-use enrollment validity.
- **Thread-Unsafe `requests.Session` (`CIS-AUD-0040`)**: `VPSWorkerAgent` shares a single `self.session = requests.Session()` between its main execution thread and background heartbeat thread.

## 2. CUDA GPU Worker Slot Stampedes & Mid-Stream Eviction (`CIS-AUD-0020`)
- `RadixSlotRouter` (`qc_gpu_worker/radix_slot_router.py:39-47, 234-289`) has no `in_use` / busy-slot reservation flag. Under `parallel_slots >= 2`, concurrent cold requests stampede onto `slot 0`, and cross-tenant requests evict and `POST /slots/0?action=erase` on `llama-server.exe` **while another request is actively streaming tokens on slot 0**!
- `POST /v1/models/switch` kills `llama-server.exe` and swaps `state.router` without draining `_slot_Semaphore`.

## 3. Orchestrator, Work Mode & Studio State-Machine Races (`CIS-AUD-0021`, `CIS-AUD-0023`)
- Manual HTTP `/tick` and `/step` bypass `BackgroundScheduler._lock`, and `engine._dispatch_one()` / `work_mode.advance_work_session()` execute side effects before atomically claiming `'running'` state—allowing duplicate command/write execution and overwriting pre-write rollback baselines.
- `engine._fail()` overwrites `tasks.status = 'failed'` even when an active worker lease is running a sibling attempt.
- Exhausted `EVALUATING` runs spin in an infinite 3-second scheduler livelock (`CIS-AUD-0023`).

## 4. `80+` SQLite Connection Leaks & Windows WAL Lock Contention (`CIS-AUD-0027`)
- **`31` `with get_db_connection() as conn:` sites** (`infrastructure.py` [15], `proposals.py` [6], `metrics.py` [5], `learning.py` [4], `context_packet.py` [1]): `sqlite3.Connection.__exit__` commits/rolls back transactions **without closing `conn`**, holding open file descriptors and WAL read/write locks on Windows until garbage collection.
- **`50+` bare `conn = get_db_connection()` sites** (`inference.py` [14], `observatory/analytics.py` [11], `tasks.py` [10], `machine_registry.py` [9], `routes/chat.py` [5], `vps.py` [5]) lack `try/finally: conn.close()`, leaking handles on any exception.
- **Verified Clean Counter-Example**: All `35` modules in `app/services/orchestration/` properly close connections in `finally` and perform **zero** network/LLM/SSH/subprocess I/O inside open `db_transaction()` blocks.

## 5. OS Handle, Socket & Thread Leaks (`CIS-AUD-0007`, `CIS-AUD-0026`, `CIS-AUD-0027`, `CIS-AUD-0033`, `CIS-AUD-0038`)
- **Win32 Process `HANDLE` Leak**: `observatory/collector.py:277` calls `kernel32.OpenProcess` every 60s without 64-bit `restype = wintypes.HANDLE` or `try/finally: CloseHandle`.
- **Paramiko SSH Socket Leak**: `protected_repo_verifier.py:1572` caches `SSHClient` in `cached_client[0]` per Studio verification call and never closes it.
- **FastAPI Event-Loop Blocking**: `async def trigger_project_research_run` (`routes/research.py:89`) and `async def send_message` (`routes/chat.py`) run synchronous web crawling, disk walks (`list_all_notes`), and SQLite queries directly on the single event loop thread.
- **Accept-Loop Slowloris DoS**: `Stage1SocketServer._serve_loop` (`stage1_server.py:143-155`) processes socket framing inline on the single accept thread.
