# Investigation Report: IQ-05 (Worker Leases, `vps_agent`, OS Sandboxes & `qc_gpu_worker`) & IQ-09 (`paged_kv` & `pipeline_parallel`)

All inspections were performed strictly read-only against `c:\Users\Matt C\.gemini\antigravity-ide\scratch\qwen-collective` on branch `audit/cis-deep-2026-12-08` using `tools.codebase_intelligence.query_index` first, followed by line-by-line `L3`/`L4` source verification. Zero repository files or `data/` artifacts were modified.

---

## Executive Note on Existing Findings (`AUD-0008` & `AUD-0022` Deep Verification)
- **`AUD-0008` (`qc_gpu_worker` unauthenticated loopback endpoints)**: Confirmed exploitable by any local unprivileged user/process or browser SSRF/DNS-rebinding request reaching `127.0.0.1:8091` (`POST /v1/models/switch`, `POST /v1/requests/{id}/cancel`, `POST /v1/chat/completions`, `POST /api/generate` have zero bearer token or Origin/CSRF check). Below we report **5 distinct new concurrency, cross-tenant bypass, and resource-leak defects** in `qc_gpu_worker` not covered by `AUD-0008`.
- **`AUD-0022` (`stage1_server.py` `0.0.0.0` bind & `vps_agent/capabilities.py` `urlopen` `file:` scheme)**:
  1. **`vps_agent/capabilities.py:129-130` `file:` scheme claim is a Bandit `B310` static-analysis FALSE POSITIVE**: `discover_local_models()` passes a hardcoded literal URL `urllib.request.Request("http://127.0.0.1:11434/api/tags", ...)`; no external/config input reaches `urlopen`, so `file:` scheme exploitation is impossible there. (And `vps_agent/executor.py:433-436` validates `host in {"127.0.0.1", "localhost", "::1"}` and builds `http://` URLs with `_TrackableHTTPHandler`.)
  2. **`app/services/pipeline_parallel/stage1_server.py:25` `0.0.0.0` bind IS real** (when instantiated), and our deep audit uncovered **critical compounding flaws** beyond `0.0.0.0`: a hardcoded public default HMAC secret key (`b"qc_wireguard_pipeline_secret_key_32b!"`), unsigned egress responses, and a single-thread accept-loop Slowloris DoS (reported as **IQ09-04** below without duplicating the `0.0.0.0` finding itself).

---

## 1. Newly Discovered Defects

### IQ05-01 — `VPSWorkerAgent.flush_offline_buffer()` Permanent FIFO Queue Head-of-Line Blocking on HTTP 409/404 & Infinite Self-DoS Unregister Livelock on HTTP 403 (Root Cause of `test_offline_buffer_flush_reconciled_conflict_clears_queue`)
- **Severity**: **HIGH** | **Confidence**: **1.00 (Confirmed in Code, Git History & Failing Test)**
- **Locations & Symbols**:
  - `vps_agent/agent.py:237-290` (`VPSWorkerAgent.flush_offline_buffer`)
  - `vps_agent/agent.py:501-510` (`VPSWorkerAgent.run_cycle`)
  - `vps_agent/buffer.py:80-92` (`OfflineBuffer.get_pending_submissions`)
  - `app/services/worker.py:145-162, 243-253` (`verify_worker_task_authorization`)
  - `app/services/worker.py:1793-1856` (`submit_task_result` — unreachable dead reconciliation code)
- **Exact Root Cause of Test Failure & Production Bug**:
  1. In commit `8e15335` (`AUD-04`), `verify_worker_task_authorization(..., operation="submit")` (`app/services/worker.py:243-253`) was changed to unconditionally raise `TaskAuthorizationError(..., status_code=409)` whenever `is_expired` is true (`lease_status == 'expired'` or `lease_expires_at <= now_iso`) or `task_status in ('cancelled', 'failed')`.
  2. This rendered **all 60+ lines of expired-lease reconciliation and `reconciled_conflict` ledger preservation in `submit_task_result()` (`app/services/worker.py:1793-1856`) unreachable dead code**, directly breaking `test_expired_lease_reconciliation_open_task`, `test_expired_lease_conflict_preservation`, and `test_offline_buffer_flush_reconciled_conflict_clears_queue` (misclassified in `AUD-0034` as merely "outdated assertions").
  3. Crucially, while `poll_and_execute_task()` (`vps_agent/agent.py:444-446`) was updated to drop immediate `HTTP 409` responses without buffering, **`flush_offline_buffer()` (`vps_agent/agent.py:258-286`) was never updated to handle `HTTP 409`, `HTTP 404`, or task-level `HTTP 403`!**
- **Exploit / Failure Trace**:
  - **Scenario A (Offline dropout -> Lease expires -> Permanent FIFO Queue Jam on HTTP 409)**:
    1. `worker_A` loses network connectivity while executing `task_1`. `poll_and_execute_task()` catches the connection error (`agent.py:460-469`) and persists `task_1` to SQLite `OfflineBuffer` (`status='pending'`, `id=1`).
    2. While `worker_A` is offline, `task_1`'s lease expires on the controller.
    3. `worker_A` reconnects and runs `flush_offline_buffer()`. Controller `verify_worker_task_authorization` (`worker.py:244`) returns **HTTP 409**.
    4. `flush_offline_buffer()` hits `else: logger.warning("Unexpected status 409..."); break` (`agent.py:284-286`), **neither removing nor quarantining item `id=1`**.
    5. Because `get_pending_submissions()` (`buffer.py:83-91`) queries `WHERE status = 'pending' ORDER BY id ASC LIMIT 10`, item `id=1` **permanently head-of-line blocks every subsequent buffered submission across restarts forever** and retries on every `run_cycle()`. (Identical jam occurs on **HTTP 404** if `task_1` was deleted.)
  - **Scenario B (Task re-leased to `worker_B` while `worker_A` was offline -> Permanent Worker Daemon Self-Brick Livelock on HTTP 403)**:
    1. Same setup, except while `worker_A` was offline, `worker_B` leased `task_1` (setting `tasks.assigned_worker = 'worker_B'`).
    2. When `worker_A` reconnects and flushes `task_1`, `verify_worker_task_authorization` (`worker.py:146-150` and `157-161`) raises `TaskAuthorizationError(..., status_code=403)` because `assigned_worker != 'worker_A'`.
    3. `flush_offline_buffer()` (`agent.py:272-277`) **conflates task-ownership `HTTP 403` with worker bearer-token revocation**, sets `self.is_registered = False`, leaves `task_1` at the head of `pending_submissions`, and `run_cycle()` (`agent.py:503-510`) aborts immediately with `"auth_lost_during_buffer_flush"` **before `send_heartbeat()` or `poll_and_execute_task()` can execute!**
    4. On the next cycle, `self.register()` succeeds with `HTTP 200` (because `worker_A`'s token is valid!), sets `self.is_registered = True`, immediately calls `flush_offline_buffer()`, hits `HTTP 403` on `task_1` again, sets `self.is_registered = False`, and aborts again. **`worker_A` is permanently bricked**: it never sends heartbeats (so the controller marks `worker_A` stale/offline) and never executes tasks again until an operator manually edits `worker_buffer.db`.
- **Impact**: Complete loss of `OfflineBuffer` forward progress after any network outage exceeding `lease_duration`, plus complete remote worker self-DoS if a timed-out task is reassigned to another node.
- **Remediation**:
  1. In `verify_worker_task_authorization` (`worker.py:146-161`), return `status_code=409` (lease/assignment conflict) rather than `403` when an authenticated worker's stale submission collides with a reassigned `assigned_worker` or `other_lease` (reserve `401`/`403` strictly for node credential/enablement failures), OR decide whether `submit_task_result` should preserve stale offline evidence as `reconciled_conflict` (200) without mutating task state.
  2. In `VPSWorkerAgent.flush_offline_buffer()` (`agent.py:278-286`), treat `HTTP 409` and `HTTP 404` as terminal non-retryable outcomes by quarantining (`self.buffer.quarantine_submission(...)`) so FIFO queue delivery is never head-of-line blocked.

---

### IQ05-02 — Split-Transaction Double-Claim Race in `lease_task_for_worker`, Inert `worker_task_leases.attempt_count` Fencing, and Same-Worker Stale Artifact Upload Ride-Along
- **Severity**: **HIGH** | **Confidence**: **0.98**
- **Locations & Symbols**:
  - `app/services/worker.py:1144-1326` (`lease_task_for_worker`)
  - `app/services/worker.py:165-199` (`verify_worker_task_authorization`)
  - `app/routes/worker.py:33-39, 607-705, 721-743` (`ArtifactUploadRequest`, `upload_task_artifact`, `download_task_artifact`)
  - `app/migrations.py:817` (`worker_task_leases` schema)
- **Root Cause**:
  1. **Broken transaction boundary & missing CAS/unique index on lease claim**: `lease_task_for_worker()` opens `BEGIN IMMEDIATE` at line 1144 solely for `_reconcile_expired_leases_conn(conn)` and **commits at line 1150**. It then runs the candidate `SELECT` query (`worker.py:1180-1199`) **outside any transaction**. Only at line 1272 does it open a second `BEGIN IMMEDIATE`, inside which it **never re-verifies `tasks.status` or existing active leases** before executing `INSERT INTO worker_task_leases` (line 1300 — which has **no unique partial index** on `task_id WHERE status IN ('leased','active')`) and `UPDATE tasks SET status = 'in_progress', assigned_worker = ? WHERE id = ?` (line 1311 — **missing `AND status IN ('queued','pending','approved')`**!).
  2. **F-10 fencing generation (`attempt_count`) is completely inert in production**: `worker_task_leases.attempt_count` has `DEFAULT 1`, and `lease_task_for_worker` (`worker.py:1300-1308`) **never passes or increments `attempt_count`** (unlike `tasks.attempt_count`, which increments during `_reconcile_expired_leases_conn` at line 2125). Every production row in `worker_task_leases` has `attempt_count == 1`. Consequently, the F-10 stale-lease fencing query at `worker.py:190-198` (`SELECT ... FROM worker_task_leases WHERE task_id = ? AND attempt_count > ?`) **always returns zero rows**! (Also line 1316 `idempotency_key = COALESCE(idempotency_key, ?)` leaves `tasks.idempotency_key` stuck on attempt 1's key across re-leases.)
  3. **Optional `lease_id` ride-along on same-worker re-lease**: `ArtifactUploadRequest.lease_id` (`app/routes/worker.py:36`) is `Optional[str] = None` (and `download_task_artifact` at `routes/worker.py:736` never passes `lease_id`). When `lease_id` is `None`, `verify_worker_task_authorization` (`worker.py:165-177`) queries `WHERE task_id = ? AND worker_id = ? ORDER BY created_at DESC LIMIT 1`. If `worker_A`'s `lease_1` expired and the **same** `worker_A` re-leased `task_1` under `lease_2`, a slow/delayed artifact upload from `lease_1` omitting `lease_id` resolves `lease_2` (active!) and writes stale artifacts directly into `evidence/task_{task_id}` and `artifact_service`!
- **Interleaving Trace (Double-Claim)**:
  - FastAPI runs synchronous `def lease_task` (`app/routes/worker.py:446`) concurrently in the AnyIO worker threadpool.
  - Thread 1 (`worker_A`) and Thread 2 (`worker_B`) both commit line 1150 and both execute the `SELECT` at line 1198, picking `task_1`.
  - Thread 1 enters `BEGIN IMMEDIATE` (line 1272), inserts `lease_A`, updates `tasks.assigned_worker = 'worker_A'`, and commits.
  - Thread 2 unblocks from `BEGIN IMMEDIATE`, inserts `lease_B` for `task_1`, overwrites `tasks.assigned_worker = 'worker_B'` (or overwrites a concurrent operator `'cancelled'` status back to `'in_progress'`), and commits. Both workers execute `task_1` simultaneously (`worker_A`'s later submission fails with 403).
- **Impact**: Concurrent worker polls can double-lease the same task or resurrect a just-cancelled task; F-10 attempt fencing never triggers; stale attempts on the same node can pollute artifact storage if `lease_id` is omitted.
- **Remediation**: Keep candidate `SELECT` + `INSERT INTO worker_task_leases` + `UPDATE tasks ... WHERE id = ? AND status IN ('queued','pending','approved')` inside a single `BEGIN IMMEDIATE` transaction (checking `cursor.rowcount == 1`) plus a `CREATE UNIQUE INDEX ... ON worker_task_leases(task_id) WHERE status IN ('leased','active')`; populate `worker_task_leases.attempt_count = COALESCE(task_row['attempt_count'], 0) + 1`; require explicit non-null `lease_id` on `upload_task_artifact` and `download_task_artifact`.

---

### IQ05-03 — `record_worker_heartbeat()` Unconditionally Resurrects Expired Leases & Bypasses Task Cancellation / Script-Authorization Revocation
- **Severity**: **HIGH** | **Confidence**: **0.97**
- **Locations & Symbols**:
  - `app/services/worker.py:631-645` (`record_worker_heartbeat`)
  - `app/services/worker.py:1425-1480` (`renew_task_lease`)
  - `app/routes/worker.py:365-387` (`worker_heartbeat`)
- **Root Cause**:
  - Per-lease renewal `renew_task_lease()` (`POST /api/v1/worker/tasks/{lease_id}/heartbeat`, `worker.py:1425-1480`) enforces `AND lease_expires_at > ?`, cancels the lease if `task['status'] in ('cancelled','failed','completed')` or `project_memory_state.dispatch_stopped`, and re-verifies `QC_SCRIPT_AUTHORIZATION_ENABLED` and `orchestration_tasks` state for `python_execution`.
  - However, node-level `record_worker_heartbeat()` (`POST /api/v1/worker/heartbeat`, `worker.py:635-644`) executes:
    ```sql
    UPDATE worker_task_leases
    SET heartbeat_at = ?, lease_expires_at = ?, updated_at = ?
    WHERE worker_id = ? AND status IN ('leased', 'active')
    ```
    with **no `AND lease_expires_at > ?` predicate**, **no task/project cancellation check**, and **no script-authorization re-check**!
- **Exploit / Failure Trace**:
  - Because `_reconcile_expired_leases_conn()` only runs lazily when a worker polls `lease_task_for_worker()`, a lease whose `lease_expires_at` passed 20 minutes ago still has `status = 'active'` in SQLite if no lease poll occurred yet.
  - When the stalled/partitioned worker sends a routine node `POST /api/v1/worker/heartbeat` (which `_run_lease_heartbeats` at `vps_agent/agent.py:57` and `run_cycle` at `agent.py:515` send automatically), `record_worker_heartbeat()` pushes `lease_expires_at` out to `now + 300s`, resurrecting the expired lease and keeping a cancelled task's lease `'active'`.
- **Impact**: Defeats short lease timeouts (e.g., 30–60s leases get silently stretched to 300s), resurrects already-expired leases prior to lazy reconciliation, and bypasses task/project cancellation and Class B script revocation checks during heartbeats.
- **Remediation**: Either remove automatic lease extension from node-level `record_worker_heartbeat()` (relying solely on fenced `renew_task_lease()`) or add `AND lease_expires_at > ?` and filter out leases whose parent task/project is cancelled/terminal.

---

### IQ05-04 — All Class B Script Executions Fail Closed on Linux (`BoundaryUnavailable`) Because `executor.py` Hardcodes Windows-Only `run_bounded_process()`
- **Severity**: **HIGH** | **Confidence**: **1.00**
- **Locations & Symbols**:
  - `vps_agent/executor.py:1088-1090, 1193-1199` (`execute_task`)
  - `vps_agent/bounded_process.py:46, 65-66` (`run_bounded_process`)
  - `vps_agent/windows_job.py:28-29, 44-46` (`api`, `WindowsJob`)
  - `vps_agent/linux_sandbox.py:1-6` (`LinuxSpec`, `run_linux_candidate` — explicitly unwired)
- **Root Cause**:
  - `vps_agent` is designed primarily for Linux VPS worker nodes (`_detect_os_isolation_mechanism()` at `executor.py:650-689` requires `/usr/local/bin/qwen-sandbox-runner` in production and builds `sudo /usr/local/bin/qwen-sandbox-runner ...` at `executor.py:701-716`).
  - However, `execute_task()` (`executor.py:1088`) unconditionally launches `cmd` through `run_bounded_process(cmd, ...)`.
  - `run_bounded_process()` (`bounded_process.py:46`) unconditionally instantiates `WindowsJob()`, whose `api()` (`windows_job.py:29`) immediately raises `BoundaryUnavailable('Verified process-tree backend unavailable on this platform')` whenever `os.name != 'nt'` (and `bounded_process.py:66` also references Windows-only `subprocess.CREATE_NO_WINDOW`).
  - Meanwhile, `vps_agent/linux_sandbox.py:1` is explicitly documented as `"Candidate Linux cgroup service backend; NOT wired to worker dispatch."`
- **Impact**: Every Class B (`python_execution`, `python_script`, `approved_script`) task dispatched to any Linux `vps_agent` node unconditionally aborts at `executor.py:1193` with `exit_code=126`, `error_category='process_control_unavailable'` even when `QC_SCRIPT_AUTHORIZATION_ENABLED=1`, valid controller permits, and `/usr/local/bin/qwen-sandbox-runner` are configured.
- **Remediation**: Wire a verified Linux cgroup v2 / `systemd-run` bounded process supervisor into `run_bounded_process()` when `os.name == 'posix'` (or explicitly document in operator controls that Class B execution is held on Linux until `linux_sandbox.py` is integrated).

---

### IQ05-05 — Host `worker_token.json` & `/etc/qwen-collective/worker.env` Readable by Sandboxed Scripts Under `restricted_subprocess` (Windows) and `bubblewrap` (Linux Dev/Alt Mode)
- **Severity**: **MEDIUM-HIGH** | **Confidence**: **0.96**
- **Locations & Symbols**:
  - `vps_agent/executor.py:631-647` (`_build_sanitized_environment`)
  - `vps_agent/executor.py:682-689, 736-752` (`_detect_os_isolation_mechanism`, `_build_isolation_command`)
  - `vps_agent/config.py:24-25, 60-66, 286-307` (`get_default_data_dir`, `AgentConfig.token_file_path`, `load_config`)
- **Root Cause & Exploit Trace**:
  - While `_build_sanitized_environment()` (`executor.py:631-647`) properly strips `QC_*` / `*TOKEN*` / `*SECRET*` from `os.environ`, it passes the daemon's real **`USERPROFILE` and `HOME`** environment variables into the child script (`executor.py:634, 642`).
  - On **Windows** (where `WindowsJob` provides process-tree lifetime control only and **zero** filesystem/UID isolation, running under `restricted_subprocess` when `QC_ALLOW_SUBPROCESS_FALLBACK=1` or dev/test), the child script runs under the exact same Windows user account as `vps_agent` and can directly read `Path(os.environ["USERPROFILE"]) / ".qwen-collective" / "data" / "worker_token.json"` (where `save_worker_token()` persists the live `qcw_*` bearer token) and `worker_buffer.db`!
  - On **Linux** with `QC_ALLOW_ALT_ISOLATION=1` / `QC_ENV=development` falling back to `bubblewrap` (`executor.py:736-750`): `_build_isolation_command` passes `--ro-bind /etc /etc` while mapping the `vps_agent` service UID into the user namespace, exposing `/etc/qwen-collective/worker.env` (mode `0600` owned by the worker UID, containing `QC_WORKER_TOKEN` if configured via env file) directly inside the sandbox! (Also `--ro-bind /lib64 /lib64` at line 741 fails outright on ARM64 Linux such as `pi-brain` where `/lib64` does not exist.)
- **Impact**: Compromised or malicious script in Windows or `bubblewrap` isolation modes can steal the node's persistent `qcw_*` bearer token and impersonate the worker to the controller.
- **Remediation**: Override `HOME`, `USERPROFILE`, `TEMP`, and `TMP` inside `_build_sanitized_environment()` to point exclusively to `work_dir`; in `bubblewrap`, bind only required `/etc` files (`/etc/resolv.conf`, `/etc/ssl`, `/etc/ld.so.cache`) instead of all of `/etc`, and guard `/lib64` with `os.path.exists("/lib64")`.

---

### IQ05-06 — Thread-Unsafe Concurrent `requests.Session` Sharing in `VPSWorkerAgent`, Unbounded In-Process Blocking in `standing_watch_probe.py`, and Unatomic `submit_task_result` Idempotency Race
- **Severity**: **MEDIUM** | **Confidence**: **0.93**
- **Locations & Symbols**:
  - `vps_agent/agent.py:36-60, 66, 185, 302, 363-389, 417` (`_run_lease_heartbeats`, `VPSWorkerAgent`)
  - `vps_agent/standing_watch_probe.py:75-116` (`execute_standing_watch_probe`)
  - `app/services/worker.py:1739-1878` (`submit_task_result`)
- **Root Cause**:
  1. **`requests.Session` data race (`vps_agent/agent.py`)**: `poll_and_execute_task()` starts background thread `hb_thread` (`_run_lease_heartbeats`, line 368) **before** calling `self._authorize_script(task)` on the main thread (line 372), and only waits `hb_thread.join(timeout=2.0)` (line 388) even though `hb_thread` calls `self.session.post(..., timeout=5)` and `self.send_heartbeat()` (`timeout=10`, line 185). Both threads concurrently use the same non-thread-safe `self.session = requests.Session()` and mutate `self.is_registered` / `self.auth_failed` without a lock. Furthermore, `_run_lease_heartbeats` (`agent.py:50-53`) sets `cancel_execution.set()` on **any single transient network exception** (e.g., one 5s packet drop during a 300s lease), needlessly aborting long-running work.
  2. **Uninterruptible in-process `standing_watch_probe` (`vps_agent/standing_watch_probe.py:77-110`)**: Unlike `research_fetch.py` / `research_job.py` (which isolates network fetch + BeautifulSoup/regex extraction in a killable subprocess), `execute_standing_watch_probe()` executes `SecureFetcher().fetch()` (up to 15s per redirect hop × 6 hops) and `DocumentExtractor().extract()` synchronously on the main worker thread with no socket abort on `cancel_event`.
  3. **Missing `BEGIN IMMEDIATE` in `submit_task_result()` (`app/services/worker.py:1739-1878`)**: `submit_task_result()` checks `SELECT ... FROM worker_executions WHERE idempotency_key = ?` (line 1742) and `verify_worker_task_authorization` (line 1782) outside an immediate write transaction; two concurrent identical retries both pass line 1747, and the second hits `cursor.rowcount == 0` on `UPDATE tasks` (line 1871), returning a spurious `HTTP 409 State transition conflict` instead of `200 already_processed`.
- **Remediation**: Give `_run_lease_heartbeats` its own `requests.Session()` and tolerate transient network failures while remaining well before `lease_expires_at`; run `standing_watch_probe` in a bounded subprocess or wire socket cancellation; open `BEGIN IMMEDIATE` at the start of `submit_task_result()`.

---

### IQ05-07 — `qc_gpu_worker` `RadixSlotRouter` Lacks Active-Slot Reservation: Concurrent Requests Stampede Onto `slot_id=0` and Cross-Tenant `erase` Wipes In-Flight Active Slots
- **Severity**: **HIGH** | **Confidence**: **0.99**
- **Locations & Symbols**:
  - `qc_gpu_worker/radix_slot_router.py:39-47, 191-299` (`HardwareSlotState`, `RadixSlotRouter.allocate_slot_for_prompt`, `commit_completed_generation`)
  - `qc_gpu_worker/daemon.py:425-472, 542-550` (`LlamaCppEngineSupervisor.execute_completion`)
- **Root Cause**:
  - `HardwareSlotState` (`radix_slot_router.py:39-47`) tracks `slot_id`, `tenant_id`, `tokens`, and `last_used_monotonic`, **but has NO `in_use` / `active_sequence_id` / reservation counter**!
  - `s.tokens` remains `()` until `commit_completed_generation()` runs **after** streaming finishes (`radix_slot_router.py:283`).
- **Interleaving / Exploit Trace**:
  1. **Cold-start / shared-prefix slot stampede**: When 4 concurrent requests arrive on a 4-slot server (`parallel_slots=4`), Request 1 sees `empty_slots = [s for s in self.slots if not s.tokens]` (`radix_slot_router.py:246`) and picks `slot 0` (leaving `slot 0.tokens == ()` while streaming). Requests 2, 3, and 4 arrive while Request 1 is still streaming: **all 4 see `slot 0.tokens == ()` (or, once warm, all 4 match the shared system prompt in `slot 0`) and ALL 4 get pinned to `id_slot: 0`**, leaving slots 1–3 completely unused while serializing and thrashing KV state on `slot 0`!
  2. **Cross-tenant mid-stream KV corruption**: Suppose Request A (`tenant_local`) is actively streaming on `slot 0` (currently the oldest `last_used_monotonic`). Request B arrives with `X-QC-Tenant-Id: tenant_b` (`reuse_authorized = False`). `allocate_slot_for_prompt()` (`radix_slot_router.py:217-225`) selects `lru_slot = slot 0` **without checking if `slot 0` is currently mid-generation**, sets `slot 0.tenant_id = 'tenant_b'`, and instructs `execute_completion` (`daemon.py:465-467`) to fire `POST /slots/0?action=erase` at `llama-server.exe` while Request A is running on `slot 0`! Worse, when Request A finishes moments later, `commit_completed_generation()` (`radix_slot_router.py:280-284`) blindly overwrites `self.slots[0].tenant_id = 'tenant_local'` and `tokens = tuple(full_tokens_A)` even though Request B now occupies `slot 0`!
- **Impact**: Severe throughput collapse under concurrent load (4-slot CUDA server degrades to 1-slot serialization + KV thrashing) and live slot/metadata corruption across concurrent tenant requests.
- **Remediation**: Add `busy: bool` / `active_sequence_id: Optional[str]` to `HardwareSlotState`; exclude `busy` slots from `allocate_slot_for_prompt()` (falling back to `id_slot: -1` dynamic `llama-server` assignment only if all `parallel_slots` are busy), and clear `busy` in both `commit_completed_generation()` and `release_aborted_generation()` only if `active_sequence_id == sequence_id`.

---

### IQ05-08 — Unsynchronized Hot Model Switch (`POST /v1/models/switch`) Kills `llama-server.exe` Mid-Stream and Poisons Replaced `RadixSlotRouter` With Previous Model's Tokens
- **Severity**: **HIGH** | **Confidence**: **0.98**
- **Locations & Symbols**:
  - `qc_gpu_worker/daemon.py:163-264, 285-303` (`LlamaCppEngineSupervisor.start_or_switch_model`, `stop`)
  - `qc_gpu_worker/daemon.py:417-576, 623-634` (`execute_completion`, `switch_model`)
- **Root Cause**:
  - `start_or_switch_model()` runs inside `asyncio.to_thread(...)` protected only by `self._proc_lock` (`threading.RLock()`).
  - `execute_completion()` runs on the asyncio event loop **without acquiring any lock or reader/writer fence against model switches**, and repeatedly re-reads mutable instance attributes `self.radix_router` and `self.active_model` across `await` points (lines 417, 425, 435, 507, 514, 529, 542, 554)!
- **Interleaving Trace**:
  1. Request 1 starts on Model M1 (`qwen2.5:1.5b`), tokenizes `prompt_tokens` with M1's tokenizer (line 423), allocates `slot_id=0` on `Router_M1` (line 425), and finishes streaming `final_text` from M1 (line 504).
  2. While Request 1 awaits `gen_tokens_list = await self.tokenize_text(final_text)` (line 534), `POST /v1/models/switch` (`model="qwen2.5:3b"`) executes on a worker thread: `self.stop()` kills M1's `llama-server.exe`, starts M2's `llama-server.exe` on the same port `8092`, and overwrites `self.active_model = M2` and `self.radix_router = Router_M2` (lines 253-262) without revoking `Router_M1.authority`.
  3. Request 1 resumes: `tokenize_text` runs against M2 (or falls back to UTF-8 bytes if M2 is briefly unavailable), line 542 calls **`self.radix_router.commit_completed_generation(...)` on `Router_M2`** (injecting M1's token sequence into `Router_M2`'s `HardwareSlotState[0].tokens` and `PagedKVManager` Radix tree!), and line 554 returns `"model": self.active_model.tag` (**falsely labeling M1's output as generated by M2**)!
  4. Conversely, if the switch kills `llama-server.exe` mid-stream, `except Exception:` (line 507) calls `self.radix_router.release_aborted_generation(seq_id)` on `Router_M2` instead of `Router_M1`.
- **Impact**: In-flight completions fail with 500 errors during model switch, or worse, silently poison the new model's `RadixSlotRouter` slot state and misattribute model provenance in response metadata.
- **Remediation**: Snapshot `(model, router) = (self.active_model, self.radix_router)` at the start of `execute_completion` under an `asyncio` reader-writer lock (or drain active requests / cancel them cleanly before `start_or_switch_model` calls `self.stop()`), revoke the old router's `IssuedReuseAuthority` on switch, and always commit/release against the snapshotted `router` (skipping commit if `router` was superseded).

---

### IQ05-09 — Cross-Tenant KV Cache Isolation Bypass on `POST /api/generate` (`ollama_compat_generate` Drops `tenant_id`)
- **Severity**: **HIGH** | **Confidence**: **1.00**
- **Locations & Symbols**:
  - `qc_gpu_worker/daemon.py:644-662` (`chat_completions` — checks `tenant_id`)
  - `qc_gpu_worker/daemon.py:697-718` (`ollama_compat_generate` — omits `tenant_id`)
  - `qc_gpu_worker/radix_slot_router.py:191-200` (`RadixSlotRouter.allocate_slot_for_prompt`)
- **Root Cause**:
  - `POST /v1/chat/completions` (`daemon.py:648`) extracts `tenant_id = request.headers.get("X-QC-Tenant-Id") or body.get("tenant_id")` and passes it to `sup.execute_completion(..., tenant_id=tenant_id)`.
  - `POST /api/generate` (`daemon.py:698-717`) **completely omits `tenant_id` extraction** and calls `sup.execute_completion(...)` with `tenant_id=None`.
  - In `RadixSlotRouter.allocate_slot_for_prompt()` (`radix_slot_router.py:199`), `tenant_id=None` is coerced to `self.primary_tenant_id` (`"tenant_local"`), which matches `self.authority` (`verified_reuse_authorized = True`, `cache_prompt = True`, `erase_slot_before_use = False`).
- **Exploit Trace**:
  - An untrusted tenant or multi-tenant caller routed to `/api/generate` (even when passing `X-QC-Tenant-Id: external_tenant` or `{"tenant_id": "external_tenant"}`) silently executes as `"tenant_local"`, probing prefix-match cache timing (`hardware_kv_cached_tokens` / `radix_matched_tokens` returned directly in `resp["qc_gpu_metrics"]` at `daemon.py:733`!) against `"tenant_local"`'s live CUDA KV slots!
- **Impact**: Complete bypass of `RadixSlotRouter` cross-tenant KV cache isolation and prefix-timing side-channel protection on `/api/generate`.
- **Remediation**: Extract `tenant_id = request.headers.get("X-QC-Tenant-Id") or body.get("tenant_id")` in `ollama_compat_generate()` and pass it to `sup.execute_completion()`; consider requiring an explicit tenant header rather than defaulting `None` to privileged `primary_tenant_id` when multi-tenant isolation is enabled.

---

### IQ05-10 — `qc_gpu_worker` False-Positive `<50ms` Stop Reporting in `cancel_request()`, `asyncio.CancelledError` Sequence Leak, Closure Memory Retention in `requests_by_id`, Duplicate `request_id` Collision, and `llama_server.log` FD Leak
- **Severity**: **MEDIUM-HIGH** | **Confidence**: **0.97**
- **Locations & Symbols**:
  - `qc_gpu_worker/daemon.py:67-111, 228-237, 321-370, 421, 438-444, 476-515` (`ActiveGPURequest`, `LlamaCppEngineSupervisor`)
- **Root Causes**:
  1. **`cancel_request()` spoofs `generation_stopped=True` after 45ms (`daemon.py:330-346`)**: `cancel_request()` spins for `0.045s` waiting for `rec.active` to become `False`, and if `rec.active` is **still `True`** (e.g., `llama-server.exe` is mid-prefill or `stream_resp.aclose()` hasn't unwound on the event loop), **line 333-334 forcibly executes `if rec.active: rec.mark_stopped()`**! Both `cancel_request()` and `GET /api/generation-status` (`daemon.py:364-366`, used by `vps_agent/executor.py:280` for `AUD-11a` authoritative backend-stop verification!) then falsely report `active=False, generation_stopped=True` and a capped `<=45ms` latency while `execute_completion` and CUDA generation are still running! (Also `ActiveGPURequest` mutates `_abort_callbacks`, `active`, and `cancelled` across the event-loop thread and `to_thread` worker thread without synchronization.)
  2. **`asyncio.CancelledError` leaks `PagedKVManager` sequence references (`daemon.py:505-512`)**: `except Exception:` at line 505 does **not** catch `asyncio.CancelledError` (`BaseException` in Python 3.8+). When Uvicorn/Starlette cancels an in-flight handler coroutine on client disconnect or shutdown, `finally:` calls `active_rec.mark_stopped()` **without calling `self.radix_router.release_aborted_generation(seq_id)`**, leaking `seq_id` in `VirtualBlockTable.seq_tables` and keeping its `PhysicalBlock.ref_count > 0` forever!
  3. **`requests_by_id` retains up to 500 `httpx.Response` stream closures & unbounded active entries (`daemon.py:79-111, 438-444, 476-482`)**: Finished entries are only pruned once `len(self.requests_by_id) > 500` (and only `if not v.active`), while `mark_stopped()` **never clears `self._abort_callbacks`**, retaining 500 `_immediate_stream_abort` closures that hold references to `stream_resp` (`httpx.Response`) and `AsyncClient` internals. Furthermore, if two concurrent callers supply the same `X-QC-Request-Id`, `self.requests_by_id[req_id]` overwrites the live entry and `RadixSlotRouter.allocate_slot_for_prompt` (`seq_id = f"gpu-{request_id}"`) calls `kv_manager.ingest_prompt(seq_id)`, which **releases the first in-flight request's active sequence table mid-generation** (`manager.py:82-84`)!
  4. **File handle leak (`daemon.py:228-237`)**: `log_file = (self.runtime_dir / "llama_server.log").open("ab")` is passed to `subprocess.Popen` and **never closed in the parent process**, leaking an open file descriptor on every model start/switch.
- **Remediation**: Never call `rec.mark_stopped()` inside `cancel_request()` (only `execute_completion`'s `finally:` may mark `active=False`); move `release_aborted_generation(seq_id)` (when uncommitted) and `active_rec._abort_callbacks.clear()` into `finally:` so `CancelledError` cannot leak sequences or `stream_resp` closures; reject duplicate active `request_id`s with HTTP 409; close `log_file` in a `with` block around `subprocess.Popen`.

---

### IQ05-11 — Silent Raw UTF-8 Byte Fallback in `LlamaCppEngineSupervisor.tokenize_text()` Corrupts 16-Token `PrefixRadixTree` & Hardware Slot Matching
- **Severity**: **MEDIUM** | **Confidence**: **0.96**
- **Locations & Symbols**:
  - `qc_gpu_worker/daemon.py:311-319, 423, 534-549` (`LlamaCppEngineSupervisor.tokenize_text`, `execute_completion`)
- **Root Cause**:
  - If `POST /tokenize` on `llama-server.exe` returns any non-200 HTTP status (e.g., `503 Server Busy` when all slots are saturated), `tokenize_text()` (`daemon.py:319`) **silently returns raw UTF-8 byte values `[int(b) for b in text.encode("utf-8")]` (`0..255`)** instead of BPE token IDs (`0..151935`).
  - If `/tokenize` succeeds at prefill (line 423, real BPE IDs) and returns 503 post-completion (line 534, raw UTF-8 bytes), `commit_completed_generation()` permanently writes a **hybrid BPE + UTF-8-byte sequence** into `HardwareSlotState.tokens`, `PrefixRadixTree`, and on-disk `PagedKVStore`.
- **Remediation**: Raise `RuntimeError` on non-200 `/tokenize` responses (or extract token IDs directly from `llama-server.exe` completion response metadata) rather than mixing incompatible UTF-8 byte integers with BPE token IDs.

---

### IQ09-01 — `PagedKVStore` Disk-Quota Eviction Leaves Dangling `PrefixRadixTree` Nodes (`ValueError` Crash on Future Prefix Matches) & Ignores Pre-Existing Disk Cache Files Across Restarts
- **Severity**: **HIGH** | **Confidence**: **1.00**
- **Locations & Symbols**:
  - `app/services/paged_kv/store.py:118-130, 217-235, 279-395` (`PagedKVStore.__init__`, `_enforce_disk_quota`, `read_page`)
  - `app/services/paged_kv/manager.py:111-131` (`PagedKVManager.ingest_prompt`)
  - `app/services/paged_kv/hasher.py:467-491` (`PrefixRadixTree.remove_branch`)
- **Root Cause**:
  1. **Dangling Radix tree entries after disk eviction crash `ingest_prompt`**: When `max_disk_bytes` is configured and exceeded, `PagedKVStore._enforce_disk_quota()` (`store.py:217-234`) unlinks the oldest page files from disk, **does NOT invoke `self.on_page_evicted(candidate_hash)`**, and `PagedKVManager` **never prunes evicted hashes from `self.radix_tree`** (`remove_branch` is never called anywhere in `manager.py`). Once a block `H` has been evicted from both Tier-1 RAM (`_evict_lru_page_to_disk`) and Tier-2 Disk (`_enforce_disk_quota`), `self.radix_tree.match_prefix()` (`manager.py:111`) still reports `H` as a cache hit, `self.store.read_page(H)` (`manager.py:123`) returns `None`, and **line 128 raises `ValueError("Missing stored page for matched radix block ...")` — permanently crashing every future prompt sharing that prefix instead of treating it as a cache miss!**
  2. **Broken `PrefixRadixTree.remove_branch()` ancestor deletion bug (`hasher.py:467-491`)**: Even if `remove_branch([h0, h1, h2])` were called to prune leaf `h2`, `_prune()` at lines 484-488 deletes `h2` from `h1.children` and returns `len(h1.children) == 0` (`True`), causing its caller to **recursively delete still-cached ancestor blocks `h1` and `h0`** whenever they have no other branches!
  3. **Restart amnesia on disk quota (`store.py:125-126, 279-395`)**: `PagedKVStore.__init__` initializes `self._disk_sizes = {}` and `self.current_disk_bytes = 0` without scanning `self.storage_dir` (nor cleaning stale `*.tmp` files), and `read_page()` never registers pre-existing disk files in `_disk_sizes`. Across process restarts, pre-existing disk files are never counted toward `max_disk_bytes` and are never evicted.
- **Impact**: Setting `max_disk_bytes` causes deterministic `ValueError` crashes once old blocks roll off disk; omitting restarts cleanup allows unbounded disk consumption across daemon restarts.
- **Remediation**: In `ingest_prompt()`, if `store.read_page()` returns `None` for a Radix-matched block `k`, truncate `matched_blocks` to `matched_blocks[:k]` (graceful cache-miss fallback) and prune only the missing subtree from `PrefixRadixTree`; fix `remove_branch` to prune the target node and its descendants rather than live ancestors; scan `storage_dir` on `PagedKVStore.__init__` to initialize `_disk_sizes` and `current_disk_bytes`.

---

### IQ09-02 — `PyTorchPagedKVAdapter` Commits Fake `b"TENSOR:..."` Placeholders Before Forward Pass, Uses Fragile `startswith(b"\x80") or len > 1024` Heuristic, Bypasses `max_ram_bytes`, and Retains Unsynchronized GPU Tensors
- **Severity**: **HIGH** | **Confidence**: **0.98**
- **Locations & Symbols**:
  - `app/services/paged_kv/pytorch_adapter.py:54-62, 142-189, 206-278` (`PyTorchPagedKVAdapter`)
  - `app/services/paged_kv/manager.py:137-158` (`PagedKVManager.ingest_prompt`)
- **Root Causes**:
  1. **Premature placeholder pollution & fragile byte-sniffing heuristic**: `prepare_prefill_context()` (`pytorch_adapter.py:206`) calls `self.manager.ingest_prompt(...)` **before** the PyTorch forward pass computes any KV tensors. On a cold miss, `ingest_prompt()` (`manager.py:144-158`) writes fake ASCII bytes `b"TENSOR:<model>:<hash>:<tokens>"` to RAM + Disk and inserts the sequence (including trailing `<16`-token partial blocks!) into `PrefixRadixTree`. If the forward pass fails or is cancelled before `extract_and_cache_sequence_kv()`, those fake pages remain permanently on disk and in `PrefixRadixTree`. To work around its own fake pages, `prepare_prefill_context()` (`pytorch_adapter.py:241`) checks:
     ```python
     if raw_bytes and (raw_bytes.startswith(b"\x80") or len(raw_bytes) > 1024):
     ```
     Modern `torch.save()` outputs a **ZIP archive (`b"PK\x03\x04"`, NOT pickle `b"\x80"`)**, so small real tensor pages `<= 1024` bytes fail `startswith(b"\x80")` (false cache miss), while a fake `b"TENSOR:..."` placeholder with `block_size=128` (`128` 6-digit token IDs > 1,024 ASCII bytes!) **passes `len(raw_bytes) > 1024`** and reaches `torch.load()` at line 276, **crashing with an unpickling/archive error**!
  2. **`max_ram_bytes` & `max_ram_blocks` quota bypass**: `extract_and_cache_sequence_kv()` (`pytorch_adapter.py:186`) overwrites 100-byte placeholders in `PagedKVStore` with multi-MB serialized KV pages via `self.manager.store.write_page(...)` **without calling `self.manager._enforce_ram_quota()`**, and `prepare_prefill_context()` (`pytorch_adapter.py:240, 273`) promotes disk pages into `store._ram_cache` via `store.read_page(...)` **without calling `_enforce_ram_quota()`**.
  3. **Thread-unsafe `_ram_tensor_cache` & duplicate GPU VRAM retention**: `self._ram_tensor_cache` (`pytorch_adapter.py:54, 181, 277`) is mutated without `self.manager._lock` and caches `.clone()`d **GPU tensors (`cuda:0`)** (`pytorch_adapter.py:175-181`) rather than CPU pinned tensors, leaking GPU VRAM until a future `store` eviction happens to fire `_on_evict`.
- **Remediation**: Add a dedicated read-only `match_and_pin_prefix()` method to `PagedKVManager` so `prepare_prefill_context()` never writes fake `b"TENSOR:..."` pages; commit blocks to `PagedKVStore` and `PrefixRadixTree` only inside `extract_and_cache_sequence_kv()` for full 16-token blocks, followed by `_enforce_ram_quota()`; guard `_ram_tensor_cache` with `self.manager._lock`.

---

### IQ09-03 — `PagedKVManager._evict_lru_page_to_disk()` Unmaps Actively Referenced Sequence Blocks (`ref_count > 0`) & `VirtualBlockTable` Self-Remap Leaks `PhysicalBlock.ref_count`
- **Severity**: **MEDIUM** | **Confidence**: **0.97**
- **Locations & Symbols**:
  - `app/services/paged_kv/manager.py:169-170, 192-210` (`PagedKVManager._evict_lru_page_to_disk`, `_enforce_ram_quota`)
  - `app/services/paged_kv/page_table.py:203-263` (`VirtualBlockTable.offload_block`, `remap_block`, `copy_on_write_block`)
- **Root Causes**:
  1. **Active-sequence unmapping during `ingest_prompt`**: `ingest_prompt()` never calls `pool.pin_block(bid)` on blocks of active sequences. When `_enforce_ram_quota()` runs at line 170 (or mid-allocation via `pool.eviction_callback` at `page_table.py:86`), `_evict_lru_page_to_disk()` (`manager.py:198-207`) only checks `if ... pinned: continue` — **ignoring `ref_count > 0`**! It calls `table.offload_block(candidate_hash)`, which sets `seq_tables[active_seq][idx] = None` and decrements `ref_count` to `0` on blocks belonging to **currently active sequences** (even the sequence just ingested if `len(blocks) > max_ram_blocks`!).
  2. **`ref_count` leak on same-block `copy_on_write_block` / `remap_block` (`page_table.py:235-238, 255-259`)**: In `copy_on_write_block(sequence_id, logical_idx, new_block_hash)`, if `new_block_hash` equals the block hash already mapped at `logical_idx`, `self.pool.allocate_block(block_hash=new_block_hash)` increments `ref_count += 1` and returns the same `PhysicalBlock` (`new_block.block_id == old_bid`). Line 257 (`if old_bid is not None and old_bid != new_block.block_id: self.pool.release_block(old_bid)`) **skips releasing the old reference**, permanently leaking `+1` `ref_count` so the block can never be freed even after `release_sequence()`.
- **Remediation**: Prefer evicting `ref_count == 0` blocks first in `_evict_lru_page_to_disk()`; in `copy_on_write_block()` and `remap_block()`, always release the prior reference if `allocate_block()` incremented `ref_count` on `old_bid == new_block.block_id`.

---

### IQ09-04 — `Stage1SocketServer` & `LocalSplitPipelineEngine` Hardcode Public Default HMAC Key, Return Unsigned Egress Responses, and Expose Single-Thread Accept-Loop Slowloris Starvation DoS
- **Severity**: **HIGH** | **Confidence**: **1.00**
- **Locations & Symbols**:
  - `app/services/pipeline_parallel/stage1_server.py:23-39, 131-232` (`Stage1SocketServer.__init__`, `_serve_loop`, `_reject_overloaded_client`, `_handle_client`)
  - `app/services/pipeline_parallel/socket_transport.py:20-58` (`recv_exact`, `recv_framed_bytes`)
  - `app/services/pipeline_parallel/pytorch_split_engine.py:135-142` (`LocalSplitPipelineEngine.__init__`)
- **Root Causes** *(distinct from `AUD-0022`'s `0.0.0.0` bind)*:
  1. **Hardcoded public default HMAC secret key**: Unlike `PagedKVStore.validate_storage_key()` (which fails closed when no key is supplied), `Stage1SocketServer.__init__` (`stage1_server.py:27`) and `LocalSplitPipelineEngine.__init__` (`pytorch_split_engine.py:139`) default to `secret_key: bytes = b"qc_wireguard_pipeline_secret_key_32b!"`. Any caller using defaults shares a public static key committed to source control, completely defeating HMAC authentication.
  2. **Unsigned egress responses**: `_handle_client()` (`stage1_server.py:186-211`) sends raw unauthenticated JSON (`{"status": "ok", "predicted_token_id": ..., "hmac_verified": True}`) over plaintext TCP with no response HMAC, allowing any on-path attacker to forge `predicted_token_id` values.
  3. **Single-thread `accept()` loop & Slowloris session-slot starvation DoS**:
     - `recv_framed_bytes()` properly caps payload length to `DEFAULT_MAX_WIRE_FRAME_BYTES = 266,387` bytes (`socket_transport.py:7, 53-54`), preventing single-frame OOM.
     - **However**, `conn.settimeout(5.0)` (`stage1_server.py:168`) and `conn.settimeout(0.25)` (`stage1_server.py:145`) only bound **individual `sock.recv()` syscalls** inside `recv_exact()` (`socket_transport.py:26-34`)! An attacker opening `max_concurrent_sessions` (16) connections and trickle-sending 1 byte every 4 seconds holds all 16 slots for days. Worse, on the **17th connection**, `_serve_loop()` calls `self._reject_overloaded_client(conn)` **synchronously on the single `accept()` thread** (`stage1_server.py:131-133`), which calls `recv_framed_bytes(conn)` (`stage1_server.py:148`): trickle-sending 1 byte every `0.20s` up to `266,387` bytes freezes the server's `accept()` loop for **14+ hours**!
- **Remediation**: Remove the hardcoded `secret_key` default (require an explicit >=32-byte key from config/env and fail closed); HMAC-sign egress response frames bound to `(session_id, token_index, request_hmac)`; never read from overloaded sockets on the `accept()` thread (immediately close or send rejection non-blocking) and enforce a monotonic per-frame wall-clock deadline in `recv_exact()`.

---

### IQ09-05 — `get_active_pipeline_topologies()` SQL Schema Mismatch Against `M19` `pipeline_cluster_stages` (`OperationalError` Silently Swallowed) & Broken Non-Existent CLI Launch Commands
- **Severity**: **HIGH** | **Confidence**: **1.00**
- **Locations & Symbols**:
  - `app/services/pipeline_parallel/topology.py:133-189` (`get_active_pipeline_topologies`)
  - `app/migrations.py:2219-2235` (`_M19` `pipeline_cluster_stages` & `kv_cache_pages` DDL)
  - `app/services/inference.py:346-365` (`generate_distributed_launch_command`)
- **Root Causes**:
  1. **Guaranteed `sqlite3.OperationalError` swallowed by `except Exception: pass`**: Migration `M19` (`app/migrations.py:2220-2233`) defines `pipeline_cluster_stages` with primary key `stage_id` and columns `(stage_id, pipeline_name, stage_index, node_id, model_name, layer_start, layer_end, is_active, endpoint_url, created_at, updated_at)`. It has **no `id` column, no `total_stages` column, and no `total_layers` column**! Yet `get_active_pipeline_topologies()` (`topology.py:150-158`) executes:
     ```sql
     SELECT id, pipeline_name, stage_index, total_stages, node_id,
            endpoint_url, model_name, layer_start, layer_end, total_layers, is_active
     FROM pipeline_cluster_stages WHERE is_active = 1 ...
     ```
     Every single call raises `sqlite3.OperationalError: no such column: id`, which lines `185-186` (`except Exception: pass`) silently swallow, forcing `/inference`, `/api/v1/inference/pipeline/stages`, and `/inference/pipeline/widget` to **always return the hardcoded synthetic benchmark fallback** at lines `189-239` even if stages are populated in SQLite!
  2. **Non-existent CLI commands generated in UI (`app/services/inference.py:356-361`)**: `generate_distributed_launch_command()` instructs operators to run:
     - `python -m app.services.pipeline_parallel.runner --stage 0 ...` (`app/services/pipeline_parallel/runner.py` has **no `__main__` block or CLI parser** — running it exits immediately doing nothing!)
     - `python stage1_worker.py --port ...` (**`stage1_worker.py` does not exist anywhere in the repository!**)
- **Impact**: Database-backed pipeline topology persistence is 100% non-functional due to schema/query mismatch hidden by `except Exception: pass`, and operator UI launch instructions reference non-existent entrypoints.
- **Remediation**: Fix `get_active_pipeline_topologies()` to select actual `M19` columns (`stage_id`, computing `total_stages = COUNT(*)` and `total_layers = MAX(layer_end)` per `pipeline_name`) and log database errors instead of bare `except Exception: pass`; either implement real CLI entrypoints or remove bogus CLI strings from `generate_distributed_launch_command()`.

---

### IQ09-06 — `pipeline_parallel` Replay/Session-Collision Flaws, `float16` `struct.pack` `OverflowError`, Missing `bfloat16` Wire Support, 2D `attention_mask` Causal Bypass, and Terminal-Only `Stage1SocketServer`
- **Severity**: **MEDIUM** | **Confidence**: **0.96**
- **Locations & Symbols**:
  - `app/services/pipeline_parallel/runner.py:65-80` (`PipelineStageRunner._validate_stage_and_order`)
  - `app/services/pipeline_parallel/stage1_server.py:180, 233-234` (`Stage1SocketServer._handle_client`)
  - `app/services/pipeline_parallel/activation_protocol.py:89-107` (`ActivationProtocol.encode_frame`)
  - `app/services/pipeline_parallel/pytorch_split_engine.py:100-119, 187-190` (`TransformerStagePartition.forward_stage`, `LocalSplitPipelineEngine.forward_split`)
- **Root Causes**:
  1. **Cross-connection 60s replay & cross-client session reset**: `_handle_client()` (`stage1_server.py:233-234`) calls `self.runner.release_session(sid)` on TCP disconnect, erasing `sid` from `_session_next_token`. Any captured `token_index=0..K` stream remains valid for `max_age_seconds=60.0` and can be replayed on a new connection (or a second client sending the same `session_id` can disconnect to reset an active victim session's `expected_tok` back to `0`; likewise flooding 256 dummy sessions evicts active sessions via `popitem(last=False)` at `runner.py:78-79`).
  2. **`float16` `OverflowError` & missing `bfloat16`**: `ActivationProtocol.encode_frame()` (`activation_protocol.py:102-106`) checks `math.isfinite(v)` in float64, then executes `struct.pack(f">{hidden_dim}e", *activations)` for `tensor_dtype="float16"`, which crashes with `OverflowError: float too large to pack with e format` whenever any residual hidden activation exceeds `65504.0` (and `bfloat16` is unsupported, silently promoting `torch.bfloat16` models to `float32` wire frames in `pytorch_split_engine.py:188`).
  3. **2D `attention_mask` disables causal masking in `TransformerStagePartition.forward_stage()` (`pytorch_split_engine.py:100-115`)**: `if causal_mask is None and seq_len > 1:` only builds the 4D upper-triangular causal mask when `attention_mask is None`. Passing a standard HuggingFace 2D `[batch, seq_len]` mask skips causal mask construction and passes a 2D tensor directly into `DecoderLayer.forward()`, either raising a shape error or allowing non-causal attention to future tokens!
  4. **Terminal-only `Stage1SocketServer` (`stage1_server.py:180`)**: Hardcodes `self.runner.process_egress(payload)`, crashing with `RuntimeError` if configured as an intermediate stage in a `>=3`-stage topology.
- **Remediation**: Retain closed-session replay tombstones for `max_age_seconds` (60s) and bind `session_id` ownership to the originating connection; clamp or reject `abs(v) > 65504.0` cleanly / add `bfloat16` packing; combine caller 2D padding masks with the 4D causal mask; dispatch `process_intermediate` vs `process_egress` based on `stage_config.is_last_stage`.

---

## 2. Feature Connectivity Reality Check (`paged_kv` & `pipeline_parallel`)

### A. `paged_kv` (8 files) — Split Reality Across 3 Distinct Paths
1. **Main Control Server (`app/services/inference.py:46-91, 117-134, 467-494, 540-549, 592-601` & `/api/v1/inference/paged-kv/metrics`) -> DISCONNECTED / SIMULATED TELEMETRY SIDECAR**:
   - Disabled by default (`QC_PAGED_KV_ENABLED=false`).
   - Even when enabled, `send_chat_completion()` encodes prompts using `encode_text_to_tokens()`, which is raw UTF-8 bytes (`[int(b) for b in text.encode("utf-8")]`), passes **no `IssuedReuseAuthority`** (`identity_scope="prototype_simulation"`, `verified_reuse_authorized=False`), writes fake ASCII strings `b"TENSOR:<model>:<hash>:<tokens>"` to `data/kv_cache/`, and **never transmits any KV pages, prefix hashes, or slot IDs to Ollama or `llama.cpp`**. (`get_paged_kv_metrics()` explicitly reports `"integration_mode": "telemetry_only_http_sidecar"`.)
   - Furthermore, Migration `M19`'s SQLite table `kv_cache_pages` (`app/migrations.py:2197-2218`) has **zero** production readers or writers anywhere in the codebase (used exclusively in `tests/test_paged_kv_and_pipeline_migration.py`).
2. **Local CUDA `qc_gpu_worker` Daemon (`qc_gpu_worker/radix_slot_router.py` & `qc_gpu_worker/daemon.py`) -> PARTIALLY REAL (Control-Plane Radix Prefix & Authority Router for `llama-server.exe` Hardware Slots)**:
   - `RadixSlotRouter` genuinely instantiates `IdentityIssuanceAuthority` (bound to on-disk GGUF SHA-256) and `PagedKVManager(block_size=16)`, tokenizes via `llama-server.exe /tokenize`, enforces tenant isolation (except on `/api/generate`, see **IQ05-09**), and pins requests to physical `llama-server.exe` CUDA slots (`id_slot` + `cache_prompt=True` + `--cache-reuse 16`).
   - However, actual GPU KV tensor bytes reside strictly inside `llama-server.exe` (`--slot-save-path`), **not** inside `PagedKVStore` (`RadixSlotRouter` still lets `PagedKVManager` write fake `b"TENSOR:..."` placeholder files to `gpu_worker_data/paged_kv_store/`, and physical slot selection actually compares `HardwareSlotState.tokens` tuples directly at `radix_slot_router.py:234-249`).
3. **In-Process PyTorch KV Reuse (`app/services/paged_kv/model_loader.py` & `pytorch_adapter.py`) -> 100% UNWIRED LIBRARY CODE**:
   - `TrustedLocalModelLoader` and `PyTorchPagedKVAdapter` are never imported or invoked by any non-test route, worker, or service in `app/`, `vps_agent/`, or `qc_gpu_worker/`.

### B. `pipeline_parallel` (7 files) — 100% Disconnected From Live Inference Execution
1. **Control Server Routes & UI (`app/routes/inference.py:39, 238, 277`) -> STATIC HARDCODED FALLBACK ONLY**:
   - Routes only call `get_active_pipeline_topologies()`. Because its SQL query references nonexistent columns `id`, `total_stages`, and `total_layers` on `pipeline_cluster_stages` and swallows the `OperationalError` (**IQ09-05**), it **always returns the hardcoded static dictionary** at `topology.py:189-239` (which itself declares `"multi_host_weight_execution_implemented": False`, `"status": "synthetic_transport_benchmark"`). No production code ever inserts into `pipeline_cluster_stages`.
2. **Distributed Group Launch Command Generator (`app/services/inference.py:349-364`) -> BROKEN / NON-EXISTENT ENTRYPOINTS**:
   - Outputs `python -m app.services.pipeline_parallel.runner ...` (module has no `__main__` entrypoint) and `python stage1_worker.py ...` (file does not exist).
3. **Runtime Classes (`PipelineStageRunner`, `Stage1SocketServer`, `LocalSplitPipelineEngine`) -> UNWIRED / SYNTHETIC OR TEST-ONLY**:
   - Neither `Stage1SocketServer` nor `PipelineStageRunner` nor `LocalSplitPipelineEngine` is imported by any runtime service or daemon (`vps_agent`, `qc_gpu_worker`, or `app/services/inference.py`).
   - `PipelineStageRunner` defaults to toy `math.sin` / `math.tanh` synthetic vector math (`runner.py:81-96, 113-116, 199`) with zero model weights.
   - `LocalSplitPipelineEngine` (`pytorch_split_engine.py`) runs real HuggingFace PyTorch layers **in-process on a single local device** (encoding and immediately decoding `QCACT1` frames in a local Python loop without sockets or `use_cache=True` KV caching) and is exercised only by pytest suites.

---

## 3. Substantively Logic-Reviewed Files (`L3`/`L4` — 41 Files Total)

### `app/services/worker.py` & Connected Controller Files (4 files)
1. `app/services/worker.py` (`L4` — all 2,211 lines)
2. `app/routes/worker.py` (`L4` — all 781 lines)
3. `app/services/orchestration/script_authorization.py` (`L4` — all 108 lines)
4. `app/services/orchestration/pipeline_kv_diagnostics.py` (`L3` — all 347 lines, plus `app/services/inference.py` & `app/routes/inference.py` connectivity paths)

### `vps_agent/` (20 files)
5. `vps_agent/__init__.py` (`L4`)
6. `vps_agent/_version.py` (`L4`)
7. `vps_agent/__main__.py` (`L4`)
8. `vps_agent/agent.py` (`L4`)
9. `vps_agent/bounded_process.py` (`L4`)
10. `vps_agent/buffer.py` (`L4`)
11. `vps_agent/capabilities.py` (`L4`)
12. `vps_agent/config.py` (`L4`)
13. `vps_agent/executor.py` (`L4`)
14. `vps_agent/independent_verifier.py` (`L4`)
15. `vps_agent/linux_sandbox.py` (`L4`)
16. `vps_agent/process_job.py` (`L4`)
17. `vps_agent/research_fetch.py` (`L4`)
18. `vps_agent/research_job.py` (`L4`)
19. `vps_agent/script_authorization.py` (`L4`)
20. `vps_agent/standing_watch_probe.py` (`L4`)
21. `vps_agent/windows_job.py` (`L4`)
22. `vps_agent/research_runtime/__init__.py` (`L4`)
23. `vps_agent/research_runtime/cache.py` (`L3`)
24. `vps_agent/research_runtime/extraction.py` (`L3`)
25. `vps_agent/research_runtime/policy.py` (`L4`)
26. `vps_agent/research_runtime/retrieval.py` (`L4`)

### `qc_gpu_worker/` (6 files — 100%)
27. `qc_gpu_worker/__init__.py` (`L4`)
28. `qc_gpu_worker/__main__.py` (`L4`)
29. `qc_gpu_worker/daemon.py` (`L4`)
30. `qc_gpu_worker/radix_slot_router.py` (`L4`)
31. `qc_gpu_worker/schema_constraints.py` (`L4`)
32. `qc_gpu_worker/vram_planner.py` (`L4`)

### `app/services/paged_kv/` (8 files — 100%)
33. `app/services/paged_kv/__init__.py` (`L4`)
34. `app/services/paged_kv/hasher.py` (`L4`)
35. `app/services/paged_kv/identity.py` (`L4`)
36. `app/services/paged_kv/manager.py` (`L4`)
37. `app/services/paged_kv/model_loader.py` (`L4`)
38. `app/services/paged_kv/page_table.py` (`L4`)
39. `app/services/paged_kv/pytorch_adapter.py` (`L4`)
40. `app/services/paged_kv/store.py` (`L4`)

### `app/services/pipeline_parallel/` (7 files — 100%)
41. `app/services/pipeline_parallel/__init__.py` (`L4`)
42. `app/services/pipeline_parallel/activation_protocol.py` (`L4`)
43. `app/services/pipeline_parallel/pytorch_split_engine.py` (`L4`)
44. `app/services/pipeline_parallel/runner.py` (`L4`)
45. `app/services/pipeline_parallel/socket_transport.py` (`L4`)
46. `app/services/pipeline_parallel/stage1_server.py` (`L4`)
47. `app/services/pipeline_parallel/topology.py` (`L4`)