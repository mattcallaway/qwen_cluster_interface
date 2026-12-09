# INDEX PROGRESS — Codebase Intelligence System (CIS)

- **Indexed Branch:** `repair/cis-wave3-2026-12-08`
- **Indexed Commit:** `6198390fdd487be3a6ddbbe8b7bff6d90cfd2987`
- **Started (UTC):** `2026-12-09T01:44:32.726062+00:00`
- **Last Updated (UTC):** `2026-12-09T01:45:15.299140+00:00`

## Batch Execution Ledger

| Batch | Status | Updated (UTC) | Key Metrics |
|---|---|---|---|
| Batch 1 — Discovery, Filesystem Inventory & Storage Foundation | **COMPLETED** | `2026-12-09T01:44:42.842157+00:00` | `total_entries=1936`, `tracked_files=1077`, `untracked_files=776`, `ignored_entries=83`, `directories_cataloged=35` |
| Batch 2 — AST Symbol Dictionary, Imports & JS/Template Symbols | **COMPLETED** | `2026-12-09T01:44:56.527868+00:00` | `python_files_parsed=411`, `python_parse_errors=0`, `symbols_extracted=5342`, `imports_extracted=6560`, `ast_edges_extracted=16460`, `unresolved_dynamic_refs=19`, `js_template_files_scanned=40`, `js_symbols_extracted=53`, `ui_interactions_extracted=162` |
| Batch 3 — Route, Middleware & Auth/CSRF Security Chain Extraction | **COMPLETED** | `2026-12-09T01:44:57.200917+00:00` | `routes_extracted=287`, `control_server_routes=275`, `qc_gpu_worker_routes=9`, `legacy_vps_worker_routes=3`, `ui_controls_wired_to_routes=139`, `unresolved_route_decorators=0` |
| Batch 4 — Database Schema, SQL Data-Access, Configuration & Tests | **COMPLETED** | `2026-12-09T01:45:07.016736+00:00` | `data_models_cataloged=122`, `sqlite_tables=118`, `filesystem_stores=4`, `sql_data_access_sites=2058`, `unresolved_dynamic_sql=9`, `configurations_cataloged=126`, `env_vars=78`, `settings_fields=16`, `cli_args=32`, `config_consumer_edges=293`, `test_files_indexed=161`, `test_cases_indexed=1364`, `tests_passed_last_run=1235`, `tests_failed_last_run=69`, `tests_skipped_last_run=5`, `routes_with_direct_tests=138`, `files_with_coverage_pct=168` |
| Batch 5 — Feature & Workflow Atlas, UI Interactions & Concurrency Map | **COMPLETED** | `2026-12-09T01:45:12.920944+00:00` | `concurrency_primitives_total=365`, `concurrency_asyncio_task=78`, `concurrency_background_thread=11`, `concurrency_cancellation_token=4`, `concurrency_db_immediate_txn=210`, `concurrency_subprocess_job=24`, `concurrency_thread_lock=37`, `concurrency_worker_lease=1`, `features_mapped=18`, `feature_implementation_edges=471`, `routes_linked_to_features=287`, `tests_linked_to_features=1235` |
| Batch 6 — Git Evolution History, Co-Change Coupling & Multi-Era Audit Import | **COMPLETED** | `2026-12-09T01:45:09.191900+00:00` | `git_commits_indexed=150`, `tracked_files_with_git_history=1077`, `cochange_coupled_pairs=99`, `hidden_cochanges_without_direct_import=62`, `audit_findings_imported_total=109`, `code_audit_2026_12=35`, `cis_deep_audit_2026_12=40`, `verified_work_2026_11=16`, `remediation_2026_10=18` |
| Batch 7 — Unified Execution Graph, Reachability, Audit Coverage Ledger & FTS5 | **COMPLETED** | `2026-12-09T01:45:13.585597+00:00` | `test_only=2316`, `reachable=1903`, `indirectly_reachable=1095`, `potentially_orphaned=77`, `dynamically_reachable_or_unresolved=4`, `coverage_records_total=571`, `files_logic_reviewed_L3_plus=221`, `files_awaiting_logic_review=45`, `routes_tracked_for_auth_audit=287`, `features_tracked=18`, `fts_documents=6057` |
| Batch 8 — Independent Validation, JSONL Export & Human-Readable Atlases | **COMPLETED** | `2026-12-09T01:45:15.299140+00:00` | `markdown_atlases_generated=19`, `validation_checks_passed=9/9` |

## Resumability

- Re-running `python -m tools.codebase_intelligence.build_index --resume` skips completed batches when `HEAD` matches `commit_sha`.
- Running `python -m tools.codebase_intelligence.build_index` performs a clean deterministic rebuild.
- Running `python -m tools.codebase_intelligence.update_index` performs an incremental file-hash refresh.
