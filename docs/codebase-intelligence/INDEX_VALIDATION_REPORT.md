# INDEX VALIDATION & COMPLETENESS REPORT

> Indexed Commit `b24d77d7c582` (`feature/collective-skills-s1`) · Generated `2026-12-16T01:41:37.828560+00:00` · Authoritative data: `docs/codebase-intelligence/data/*.jsonl` & `index.sqlite`

- **Overall Validation Status:** **PASS** (`10/10` checks passed)

## 1. Independent Validation Check Results

| Check | Result | Key Evidence |
|---|---|---|
| `inventory_reconciliation` | **PASS** | `{"git_tracked_count": 1161, "indexed_tracked_count": 1161, "missing_tracked": [], "extra_tracked": []}` |
| `zero_active_parser_errors` | **PASS** | `{"parse_error_count": 0, "errors": []}` |
| `independent_ast_symbol_reconciliation` | **PASS** | `{"sampled_files": 30, "verified_top_level_defs": 596, "missing_defs": []}` |
| `fastapi_live_route_reconciliation` | **PASS** | `{"apps": {"control_server": {"live_count": 275, "static_count": 275, "missing_in_static": [], "extra_in_static": []}, "qc_gpu_worker": {"live_count": ` |
| `graph_and_line_range_integrity` | **PASS** | `{"invalid_line_ranges": 0, "dangling_symbol_edges": 0, "dangling_route_edges": 0}` |
| `audit_coverage_no_false_promotion` | **PASS** | `{"falsely_promoted_count": 0}` |
| `query_engine_smoke_suite` | **PASS** | `{"queries_tested": 10, "failed_queries": []}` |
| `jsonl_sqlite_roundtrip_parity` | **PASS** | `{"tables_verified": 18, "hydrated_fts_rows": 6641, "mismatches": {}}` |
| `incremental_add_modify_rename_delete_and_stale_review` | **PASS** | `{"details": {"added": ["app/beta.py", "cis_data/audit_coverage.jsonl", "cis_data/audit_findings.jsonl", "cis_data/call_edges.jsonl", "cis_data/cochang` |
| `skills_registry_integrity_and_zero_authority` | **PASS** | `{"details": {"valid": true, "manifest_version": "1.1.0", "manifest_sha256": "d4d11c2876ac58d25665886f65a15906dad9e19ba326fe402575d3f8ca79dd36", "capab` |

## 2. Reproducibility Commands

```powershell
# Full clean deterministic rebuild (~32s)
.\.venv\Scripts\python.exe -m tools.codebase_intelligence.build_index

# Incremental hash-diff update (<2s when few files changed)
.\.venv\Scripts\python.exe -m tools.codebase_intelligence.update_index

# Independent 9-check validation suite (~9s)
.\.venv\Scripts\python.exe -m tools.codebase_intelligence.validate_index

# Regenerate all 19 Markdown atlases from SQLite (<1s)
.\.venv\Scripts\python.exe -m tools.codebase_intelligence.export_docs
```
