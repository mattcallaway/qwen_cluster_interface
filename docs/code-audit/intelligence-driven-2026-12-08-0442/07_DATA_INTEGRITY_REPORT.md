# 07 — Database, Schema, Query & Data-Integrity Report

## 1. Schema Strengths Verified (`app/migrations.py`)
- Sequential migrations (`M01..M25`) execute inside `BEGIN IMMEDIATE` transactions with pre-migration backups (`backup_before_migration`) and post-migration `PRAGMA foreign_key_check`.
- Strong append-only SQLite triggers protect `project_decisions`, `metric_observations`, `research_feedback_items`, and `research_retrieval_events`, and enforce single active `project_paths` per project.
- Parameterized `?` placeholders are used consistently across SQLite queries (zero classical string-concatenated SQL value injections found across `1,958` indexed SQL sites).

## 2. Critical & High Data-Integrity Defects Discovered

1. **Stale WAL Replay Corrupts `restore_backup()` (`CIS-AUD-0005` — `CRITICAL`, `L5 Reproduced`)**:
   - `create_backup()` creates a single-file `DELETE`-mode SQLite snapshot, while live `data/qwen_collective.db` operates in `WAL` mode (`-wal` and `-shm` files on disk).
   - `restore_backup()` (`app/services/backup.py:966-988`) overwrites `qwen_collective.db` **without deleting `qwen_collective.db-wal` or `qwen_collective.db-shm`**, then immediately connects to `final_db`. SQLite replays pre-restore WAL frames onto the restored base pages, corrupting the database into `sqlite3.DatabaseError: database disk image is malformed`!
2. **Cross-Table Foreign-Key Namespace Mismatch (`CIS-AUD-0010` — `HIGH`, `L5 Reproduced`)**:
   - `execute_research_checkpoint()` passes `orchestration_runs.id` (`run-...`) as `research_run_id` into `research_queries` (`REFERENCES research_runs(id)`). With `PRAGMA foreign_keys=ON`, 100% of checkpoint query audit rows fail `FOREIGN KEY constraint failed` and are silently swallowed by `SearchManager._record_query_audit()`.
3. **M19 Schema vs. Query Column Mismatch (`CIS-AUD-0026` — `HIGH`, `L5 Reproduced`)**:
   - Migration `M19` (`app/migrations.py:2220-2233`) defines `pipeline_cluster_stages(stage_id, pipeline_name, stage_index, node_id, model_name, layer_start, layer_end, is_active, endpoint_url, ...)`, whereas `topology.py:150-158` selects nonexistent columns `id`, `total_stages`, and `total_layers` inside `except Exception: pass`.
   - Meanwhile, M19 table `kv_cache_pages` (`app/migrations.py:2197-2218`) has **zero** production readers or writers, and `research/feedback.py`'s `install_feedback_schema()` tables are never installed by `app/migrations.py` (`CIS-AUD-0034`).
4. **FTS5 `MATCH` Unsanitized Syntax Crash & Unscoped `LIMIT 100` Crowding (`CIS-AUD-0028`, `CIS-AUD-0016` — `L5 Reproduced`)**:
   - `ArtifactService.list_artifacts` passes raw `f"{sq}*"` to `artifacts_fts MATCH ?`, crashing with `sqlite3.OperationalError` on filenames containing `.`, `-`, `"`, or parentheses (`report.pdf`).
   - `knowledge_store.search_knowledge_records` runs an unscoped `SELECT id FROM knowledge_records_fts WHERE ... LIMIT 100` before filtering by `project_id` in Python, and leaks all private `scope='project'` rows when `project_id=None`.
5. **Incomplete Deletion & Lifecycle Invariants (`CIS-AUD-0036`, `CIS-AUD-0037`, `CIS-AUD-0023`)**:
   - `delete_ingested_file()` leaves CAS files on disk and active `project_epistemic_items` in Working Memory.
   - `planner.edit_plan()` commits `status='superseded'` on prior plan revisions before task graph validation (`store_revision`).
   - `proposals.review_proposal()` runs multi-step promotions outside a single transaction and allows `action='edit'` on terminal proposals.
   - `ArtifactStorageManager.store_bytes()` skips hash verification when an existing CAS file matches byte length (`storage.py:261`).
6. **Observatory SQL & NULL Semantics (`CIS-AUD-0038`)**:
   - `observatory/storage.py` rewrites `'controller-local'` to `NULL` on insert, then attempts auto-resolution with `WHERE node_id = ?` (which never matches `NULL` in SQL), while `analytics.py` queries non-canonical task statuses `'pending'`/`'running'` instead of `'queued'`/`'in_progress'` and compares `'T'` ISO cutoffs against space-formatted SQLite timestamps.
