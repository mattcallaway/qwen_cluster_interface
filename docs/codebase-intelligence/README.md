# Qwen Collective — Codebase Intelligence System (CIS)

> Indexed Commit `156cae5ac9ca` (`repair/cis-wave5-post-remediation-2026-12-08`) · Generated `2026-12-09T06:47:03.779772+00:00` · Authoritative data: `docs/codebase-intelligence/data/*.jsonl` & `index.sqlite`

This directory contains the generated **human-readable reference atlases** and **portable JSONL machine-readable index** (`data/*.jsonl`) for **Qwen Collective** (`qwen_cluster_interface`).

> [!IMPORTANT]
> **Indexes accelerate navigation — they never replace reading actual source code or running behavioral tests.**
> Always treat `index.sqlite` / `data/*.jsonl` as structural navigation evidence, then inspect the exact `file:start_line-end_line` ranges before making audit claims or code edits.

## Quick CLI Usage

```powershell
# Natural-language / keyword search across symbols, routes, features, tables, configs & findings
.\.venv\Scripts\python.exe -m tools.codebase_intelligence.query_index search "radix kv slot cancellation"

# Inspect a symbol, its callers, callees, and blast-radius impact
.\.venv\Scripts\python.exe -m tools.codebase_intelligence.query_index symbol ingest_uploaded_file
.\.venv\Scripts\python.exe -m tools.codebase_intelligence.query_index callers get_db_connection
.\.venv\Scripts\python.exe -m tools.codebase_intelligence.query_index impact app/services/orchestration/file_ingestion.py

# Query HTTP routes, feature traces, SQLite tables, and top unreviewed audit gaps
.\.venv\Scripts\python.exe -m tools.codebase_intelligence.query_index route /work/create
.\.venv\Scripts\python.exe -m tools.codebase_intelligence.query_index trace-feature multiformat-file-ingestion-and-comparison
.\.venv\Scripts\python.exe -m tools.codebase_intelligence.query_index audit-gaps --kind file --limit 15
```

*(Note: `data/index.sqlite` is gitignored; if absent on a fresh clone, `query_index.py` automatically hydrates it from `data/*.jsonl` in ~1 second.)*

## Reference Library

| Document | Scope |
|---|---|
| [START_HERE.md](START_HERE.md) | Quick orientation, measured repository snapshot, and essential CLI queries |
| [AGENT_NAVIGATION_GUIDE.md](AGENT_NAVIGATION_GUIDE.md) | Mandatory workflow playbooks for AI coding & auditing agents |
| [SYSTEM_OVERVIEW.md](SYSTEM_OVERVIEW.md) | Product purpose, execution topology, and multi-node runtime model |
| [ARCHITECTURE_ATLAS.md](ARCHITECTURE_ATLAS.md) | Component diagrams, request/worker data flows, and package boundaries |
| [TECHNOLOGY_CATALOG.md](TECHNOLOGY_CATALOG.md) | Languages, frameworks, storage engines, external integrations, and optional ML deps |
| [DIRECTORY_ATLAS.md](DIRECTORY_ATLAS.md) | Every tracked, untracked, and ignored directory with ownership & purpose |
| [SYMBOL_DICTIONARY.md](SYMBOL_DICTIONARY.md) | 5,447 AST-indexed Python & JS symbols, complexity hotspots, and reachability |
| [ROUTE_REGISTRY.md](ROUTE_REGISTRY.md) | Complete 287-endpoint HTTP registry & auth/CSRF security matrix across all 3 FastAPI apps |
| [FEATURE_ATLAS.md](FEATURE_ATLAS.md) | 18 end-to-end product features & operational workflows with execution traces |
| [DATA_DICTIONARY.md](DATA_DICTIONARY.md) | 122 SQLite tables, FTS5 indexes & filesystem vaults + 2,078 SQL access sites |
| [DEPENDENCY_ATLAS.md](DEPENDENCY_ATLAS.md) | Subsystem import graph, fan-in hubs, and third-party dependency mappings |
| [CONFIGURATION_REGISTRY.md](CONFIGURATION_REGISTRY.md) | 126 environment variables, `Settings` fields, and CLI flags (secrets redacted) |
| [TEST_ATLAS.md](TEST_ATLAS.md) | 1,364 test functions, latest pass/fail outcomes, fixtures, and coverage map |
| [GIT_HISTORY_ATLAS.md](GIT_HISTORY_ATLAS.md) | 156 commits, architectural milestones, churn hotspots, and co-change coupling |
| [CONCURRENCY_MAP.md](CONCURRENCY_MAP.md) | 366 background threads, async tasks, locks, Job Objects, leases, and SQLite transactions |
| [AUDIT_COVERAGE_LEDGER.md](AUDIT_COVERAGE_LEDGER.md) | L0–L5 coverage tracking, prioritized unreviewed audit gaps, and 109 multi-era audit findings |
| [KNOWN_BLIND_SPOTS.md](KNOWN_BLIND_SPOTS.md) | Explicit accounting of exclusions, 24 dynamic unresolved refs, and unverified areas |
| [INDEX_VALIDATION_REPORT.md](INDEX_VALIDATION_REPORT.md) | 9 independent reconciliation & round-trip validation checks |
| [INDEX_PROGRESS.md](INDEX_PROGRESS.md) | Resumable batch execution ledger |
