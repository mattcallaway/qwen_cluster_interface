# START HERE — Qwen Collective Codebase Intelligence

> Indexed Commit `2f9a21ed982d` (`repair/cis-wave1-2026-12-08`) · Generated `2026-12-08T21:05:25.043087+00:00` · Authoritative data: `docs/codebase-intelligence/data/*.jsonl` & `index.sqlite`

## 1. Measured Repository Snapshot

| Dimension | Measured Count | Details |
|---|---:|---|
| **Repository entries inventoried** | **1,931** | `1073` tracked · `776` untracked · `82` ignored |
| **Content-indexed text files** | **1,239** | `0` active Python parser errors |
| **Indexed symbols** | **5,282** | Python classes, functions, async defs, methods, fixtures, constants + JS functions |
| **HTTP routes registered** | **285** | `273` `control_server` · `9` `qc_gpu_worker` · `3` `legacy_vps_worker` (100% live FastAPI parity) |
| **Typed execution/dependency edges** | **23,419** | `CALLS`, `IMPORTS`, `INHERITS`, `HANDLED_BY`, `READS_TABLE`, `WRITES_TABLE`, `READS_CONFIG`, `TESTS_*`, `UI_CALLS_ROUTE` |
| **Unresolved dynamic references** | **26** | Dynamic imports, `getattr`, dynamic SQL queries explicitly isolated |
| **Data models & persistence stores** | **122** | `118` SQLite tables / FTS5 indexes + `4` filesystem vaults (`1,984` SQL query sites) |
| **Configuration settings** | **124** | Environment variables, Pydantic `Settings` fields, and CLI flags |
| **Product & operational features** | **18** | End-to-end mapped from UI templates → routes → services → SQLite tables → tests |
| **Test functions cataloged** | **1,342** | Across `156` test files, linked to latest JUnit pass/fail outcomes & coverage % |
| **Imported multi-era audit findings** | **109** | `35` Dec 2026 (`AUD-0001..0040`) + `16` Nov 2026 (`AUD-01..12`) + `18` Oct 2026 (`F-01..18`) |

## 2. Where Should You Go First?

1. **Conducting a targeted file, route, or subsystem audit?** Read [AGENT_NAVIGATION_GUIDE.md](AGENT_NAVIGATION_GUIDE.md) and [AUDIT_COVERAGE_LEDGER.md](AUDIT_COVERAGE_LEDGER.md).
2. **Tracing an end-to-end user workflow?** Open [FEATURE_ATLAS.md](FEATURE_ATLAS.md) or run `query_index trace-feature <id>`.
3. **Reviewing authentication, Bearer tokens, or CSRF?** Open [ROUTE_REGISTRY.md](ROUTE_REGISTRY.md).
4. **Modifying SQLite tables or migrations?** Open [DATA_DICTIONARY.md](DATA_DICTIONARY.md) and run `query_index table-consumers <table>`.
5. **Investigating race conditions, worker leases, or background threads?** Open [CONCURRENCY_MAP.md](CONCURRENCY_MAP.md).
6. **After editing files:** Run `.\.venv\Scripts\python.exe -m tools.codebase_intelligence.update_index` + `export_docs` to keep the index fresh.
