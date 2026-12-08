# Qwen Collective — Codebase Intelligence System (`tools/codebase_intelligence`)

Deterministic static-analysis indexing pipeline, normalized SQLite + FTS5 query engine, incremental hash-diff updater, independent live-route validator, and Markdown atlas generator for **Qwen Collective** (`qwen_cluster_interface`).

---

## 1. Installation & Dependencies

No external SaaS, embedding API, or additional pip install is required. CIS uses Python 3.11+ standard library modules (`ast`, `sqlite3`, `hashlib`, `xml.etree`, `subprocess`, `argparse`) inside the repository's existing `.venv` (only `validate_index.py`'s optional live FastAPI `APIRoute` reconciliation imports `fastapi` from `.venv`).

---

## 2. Core CLI Commands

Run all commands from the repository root (`c:\Users\Matt C\.gemini\antigravity-ide\scratch\qwen-collective`):

```powershell
# 1. Full deterministic rebuild (~32s) -> populates index.sqlite + exports data/*.jsonl
.\.venv\Scripts\python.exe -m tools.codebase_intelligence.build_index

# 2. Resume an interrupted build for the current HEAD commit
.\.venv\Scripts\python.exe -m tools.codebase_intelligence.build_index --resume

# 3. Incremental refresh (<2s for small edits; detects add/modify/rename/delete & marks L3+ reviews stale)
.\.venv\Scripts\python.exe -m tools.codebase_intelligence.update_index

# 4. Run the 9-check independent validation suite (~9s)
.\.venv\Scripts\python.exe -m tools.codebase_intelligence.validate_index

# 5. Regenerate all 19 Markdown atlases under docs/codebase-intelligence/ (<1s)
.\.venv\Scripts\python.exe -m tools.codebase_intelligence.export_docs

# 6. Run the CIS unit/integration pytest suite
.\.venv\Scripts\python.exe -m pytest tools/codebase_intelligence/tests/test_cis_system.py -q -p no:cacheprovider
```

---

## 3. Query Engine Examples (`query_index.py`)

Add `--json` before any subcommand for structured agent consumption:

```powershell
$PY = ".\.venv\Scripts\python.exe"

# Repository discovery
& $PY -m tools.codebase_intelligence.query_index list-subsystems
& $PY -m tools.codebase_intelligence.query_index list-files --subsystem orchestration
& $PY -m tools.codebase_intelligence.query_index list-entrypoints
& $PY -m tools.codebase_intelligence.query_index list-unindexed

# Symbol dictionary & call graph
& $PY -m tools.codebase_intelligence.query_index symbol ingest_uploaded_file
& $PY -m tools.codebase_intelligence.query_index callers get_db_connection
& $PY -m tools.codebase_intelligence.query_index callees create_work_session
& $PY -m tools.codebase_intelligence.query_index references verify_csrf
& $PY -m tools.codebase_intelligence.query_index unused-candidates --subsystem research

# Route & security registry (all 285 FastAPI endpoints across 3 apps)
& $PY -m tools.codebase_intelligence.query_index routes --method POST --app control_server
& $PY -m tools.codebase_intelligence.query_index route /work/create
& $PY -m tools.codebase_intelligence.query_index routes --authorization unknown

# Feature & user workflow traces
& $PY -m tools.codebase_intelligence.query_index features
& $PY -m tools.codebase_intelligence.query_index trace-feature multiformat-file-ingestion-and-comparison

# Database schemas & SQL consumers
& $PY -m tools.codebase_intelligence.query_index tables
& $PY -m tools.codebase_intelligence.query_index table projects
& $PY -m tools.codebase_intelligence.query_index table-consumers ingested_files

# Dependencies & blast-radius change impact
& $PY -m tools.codebase_intelligence.query_index dependencies app/services/orchestration/file_ingestion.py
& $PY -m tools.codebase_intelligence.query_index dependents app/auth.py
& $PY -m tools.codebase_intelligence.query_index impact app/services/metrics.py

# Git evolution & hidden co-change coupling
& $PY -m tools.codebase_intelligence.query_index history app/migrations.py
& $PY -m tools.codebase_intelligence.query_index recent-changes auth_or_security
& $PY -m tools.codebase_intelligence.query_index cochanges work.py

# Concurrency & audit coverage navigation
& $PY -m tools.codebase_intelligence.query_index concurrency --kind background_thread
& $PY -m tools.codebase_intelligence.query_index audit-coverage
& $PY -m tools.codebase_intelligence.query_index audit-gaps --kind file --limit 20
& $PY -m tools.codebase_intelligence.query_index findings --subsystem file_ingestion

# Local SQLite FTS5 keyword / natural-language search
& $PY -m tools.codebase_intelligence.query_index search "radix kv slot hardware cancel"
```

---

## 4. Storage & Git Versioning Conventions

- **Authoritative Runtime Store:** `docs/codebase-intelligence/data/index.sqlite` (gitignored via `docs/codebase-intelligence/data/.gitignore` so binary SQLite pages never bloat Git history).
- **Committed Portable Data:** `docs/codebase-intelligence/data/manifest.json` + 18 deterministic sorted `*.jsonl` tables.
- **Zero-Friction Fresh-Clone Auto-Hydration:** Whenever `query_index.py`, `update_index.py`, `validate_index.py`, or `export_docs.py` runs and `index.sqlite` is absent, `ensure_query_db()` automatically materializes `index.sqlite` + `search_fts` from `data/*.jsonl` in ~1 second.
- **Single Source of Truth:** Never hand-edit `docs/codebase-intelligence/*.md` or `data/*.jsonl`; always update extractors/analyzers (or record reviews via `query_index record-review`) and re-run `update_index` + `export_docs`.

---

## 5. Exclusions & Secret Protection

- **Sensitive Files (`is_sensitive = 1`, `index_status = 'skipped_sensitive'`):** `.env`, `*.env`, `*.pem`, `*.key`, `*.pfx`, `*.db`, `*.sqlite*`, and live `data/` directories are inventoried by path metadata only — **their contents are never opened, hashed, or copied**. Configuration defaults for keys matching `SECRET`, `PASSWORD`, `TOKEN`, `API_KEY`, `PRIVATE_KEY`, or `CREDENTIAL` are replaced with `<REDACTED_SENSITIVE_DEFAULT>`.
- **Untracked RC Staging Snapshots (`index_status = 'skipped_staging_copy'`):** `tmp_rehearsal_staging/**` and `tmp_rc1_staging/**` (~509 files) are inventoried and classified under `temporary_artifacts` in `files.jsonl` and `DIRECTORY_ATLAS.md`, while excluded from active symbol/route resolution so historical staging clones cannot shadow live `app/` definitions.

---

## 6. Known Limitations & How Future Agents Extend CIS

- **Dynamic Python & SQL Dispatch:** Calls via `importlib.import_module(...)`, variable-attribute `getattr(...)`, and dynamically interpolated table names in SQL f-strings are isolated in `unresolved_references.jsonl` and `KNOWN_BLIND_SPOTS.md` rather than guessed.
- **Recording Deep Audit Coverage (`L3..L5`):** Structural indexing (`cis_indexer_v1`) never sets `logic_review_level >= 3`. When an auditing agent manually inspects a module or verifies behavior, persist that review with:
  ```powershell
  .\.venv\Scripts\python.exe -m tools.codebase_intelligence.query_index record-review "file:app/services/worker.py" --level 3 --reviewer "audit-agent" --commit "$(git rev-parse --short HEAD)" --evidence "Reviewed lease fencing, token hashing, and idempotency checks."
  .\.venv\Scripts\python.exe -m tools.codebase_intelligence.update_index
  .\.venv\Scripts\python.exe -m tools.codebase_intelligence.export_docs
  ```
  If `app/services/worker.py` is subsequently modified, `update_index.py` preserves the historical review and sets `is_stale = 1` automatically.
