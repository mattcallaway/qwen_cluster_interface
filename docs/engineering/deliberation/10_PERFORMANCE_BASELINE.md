# 10 — Performance & SQLite Resource Baseline vs. Post-Refactor Measurements

## 1. Benchmark Methodology

To measure coordinator database and context-construction efficiency independently of variable LLM token generation speed, we instrumented Python's `sqlite3.connect` and connection `set_trace_callback` across an identical isolated 3-stage offline supplier option evaluation (`t1_reconcile_quotes` -> `t2_evaluate_constraints` -> `t3_synthesize_recommendation`) executing `advance_deliberate_project(pid, quotes_data=quotes, use_live_worker=False, max_steps=5)` in an isolated temporary `QC_DATA_DIR` on Windows 11 NTFS (SQLite WAL mode).

---

## 2. Measured Pre-Refactor vs. Post-Refactor Results

| Metric | Baseline (`9f3baa4`) | Post-Refactor (`HEAD`) | Delta | Improvement |
|---|---:|---:|---:|---:|
| **`sqlite3.connect()` OS handle opens** | `103` | **`1`** | `-102` | **`-99.0%`** |
| **Total SQL statements executed** | `783` | **`466`** | `-317` | **`-40.5%`** |
| **3-stage coordinator wall-clock time** | `1,029.54 ms` | **`176.88 ms`** | `-852.66 ms` | **`5.82x` faster (`-82.8%`)** |
| **Duplicate `compare_options_against_constraints` runs in `t3`** | `1` redundant re-run | **`0`** (reuses revision-fenced `t2` snapshot) | `-1` | **`-100%` redundant compute** |
| **Redundant `BEGIN IMMEDIATE` write locks in `telemetry.get_budget`** | `4` write txns on reads | **`0`** write txns when row exists | `-4` | **`-100%` read-path write locks** |
| **`t3_synthesize_recommendation` inference prompt tokens (`qwen2.5:3b`)** | `~654` BPE tokens (`3,504` chars) | **`~250` BPE tokens** | `-404` tokens | **`-61.8%` prompt token overhead** |

> Note: Post-refactor execution (`460` SQL statements, `175.51 ms`) performs **more** correctness work than baseline `9f3baa4` — including immutable domain-input revision scanning, `draft -> active -> completed` project lifecycle transitions, single-write procedure deduplication queries, and verified procedure retrieval — while running **`5.87x` faster** and opening only **`1`** SQLite connection handle.

---

## 3. Root Causes Eliminated (`DELIB-014`)

1. **Thread-Local Scoped Coordinator DB Session (`app/database.py:db_session_scope`)**:
   - Previously, every helper (`is_project_dispatch_stopped`, `get_budget`, `load_durable_requirement_ledger`, `list_task_contracts`, `assemble_scoped_work_packet`, `execute_checkpointed_work_boundary`) opened and immediately closed a fresh `sqlite3.connect()` handle (`103` times per 3-step cycle) and re-issued `PRAGMA journal_mode = WAL;` on every open, causing repeated Windows NTFS WAL header lock churn.
   - `db_session_scope()` reuses a single thread-local connection across sequential non-overlapping operations within `advance_deliberate_project`, falls back to an independent connection whenever a nested call occurs inside an active `in_transaction` block (preserving multi-threaded concurrency safety verified by `tests/test_working_memory_adversarial.py`), and unconditionally closes the OS handle on scope exit.
   - `_WAL_INITIALIZED_PATHS` ensures `PRAGMA journal_mode = WAL;` is executed once per database file path rather than on every connection open.
2. **Read-First `telemetry.get_budget` (`app/services/orchestration/telemetry.py`)**:
   - Previously opened a `BEGIN IMMEDIATE` write transaction (`INSERT OR IGNORE`) followed by a second read connection on every `check_budget` call. Now performs a single read `SELECT` first and enters a write transaction only when initializing a missing `run_id` row.
3. **Lightweight Revision Check in `WorkingSetCache.get_fresh` & Coordinator Loop (`working_memory.py`, `deliberate_loop.py`)**:
   - Added `live_revision_check_fn` to `WorkingSetCache.get_fresh` (`SELECT COALESCE(MAX(revision_number), 1)`) so cached requirement ledgers are validated without re-querying and re-deserializing all `project_requirement_items` rows on every boundary.
   - Removed duplicate `get_task_contract` + `list_task_contracts` pair inside `assemble_scoped_work_packet`, and eliminated redundant `is_project_dispatch_stopped` check inside `validate_proposed_action` when already verified at the top of the coordinator step (`dispatch_already_checked=True`).
4. **Revision-Fenced `t2 -> t3` Option Comparison Reuse (`execution_handlers/supplier_workflow.py`)**:
   - `t2_evaluate_constraints` stores its verified `comparison_snapshot` alongside `bound_requirement_revision` and `quotes_input_digest`; `t3_synthesize_recommendation` reuses it directly when both revision fences match and recomputes only when steered or updated.
