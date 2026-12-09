# INDEX PROGRESS — Codebase Intelligence System (CIS)

- **Indexed Branch:** `repair/cis-wave5-post-remediation-2026-12-08`
- **Indexed Commit:** `156cae5ac9cac36bb42f506c19ec963ecf46b494`
- **Started (UTC):** `2026-12-09T06:47:03.772639+00:00`
- **Last Updated (UTC):** `2026-12-09T06:47:44.492245+00:00`

## Batch Execution Ledger

| Batch | Status | Updated (UTC) | Key Metrics |
|---|---|---|---|
| Batch 1 — Discovery, Filesystem Inventory & Storage Foundation | **COMPLETED** | `2026-12-09T06:47:11.668554+00:00` | `total_entries=1153`, `tracked_files=1077`, `untracked_files=0`, `ignored_entries=76`, `directories_cataloged=33` |
| Batch 2 — AST Symbol Dictionary, Imports & JS/Template Symbols | **COMPLETED** | `2026-12-09T06:47:26.824355+00:00` | `python_files_parsed=411`, `python_parse_errors=0`, `symbols_extracted=5394`, `imports_extracted=6582`, `ast_edges_extracted=17378`, `unresolved_dynamic_refs=15`, `js_template_files_scanned=40`, `js_symbols_extracted=53`, `js_call_edges_extracted=220`, `ui_interactions_extracted=165` |
| Batch 3 — Route, Middleware & Auth/CSRF Security Chain Extraction | **COMPLETED** | `2026-12-09T06:47:27.508293+00:00` | `routes_extracted=287`, `control_server_routes=275`, `qc_gpu_worker_routes=9`, `legacy_vps_worker_routes=3`, `ui_controls_wired_to_routes=139`, `unresolved_route_decorators=0` |
| Batch 4 — Database Schema, SQL Data-Access, Configuration & Tests | **COMPLETED** | `2026-12-09T06:47:37.135076+00:00` | `data_models_cataloged=122`, `sqlite_tables=118`, `filesystem_stores=4`, `sql_data_access_sites=2078`, `unresolved_dynamic_sql=9`, `configurations_cataloged=126`, `env_vars=78`, `settings_fields=16`, `cli_args=32`, `config_consumer_edges=293`, `test_files_indexed=161`, `test_cases_indexed=1364`, `tests_passed_last_run=1235`, `tests_failed_last_run=69`, `tests_skipped_last_run=5`, `routes_with_direct_tests=138`, `files_with_coverage_pct=168` |
| Batch 5 — Feature & Workflow Atlas, UI Interactions & Concurrency Map | **COMPLETED** | `2026-12-09T06:47:42.170499+00:00` | `concurrency_primitives_total=366`, `concurrency_asyncio_task=79`, `concurrency_background_thread=11`, `concurrency_cancellation_token=4`, `concurrency_db_immediate_txn=210`, `concurrency_subprocess_job=24`, `concurrency_thread_lock=37`, `concurrency_worker_lease=1`, `features_mapped=18`, `feature_implementation_edges=471`, `routes_linked_to_features=287`, `tests_linked_to_features=1235` |
| Batch 6 — Git Evolution History, Co-Change Coupling & Multi-Era Audit Import | **COMPLETED** | `2026-12-09T06:47:38.617205+00:00` | `git_commits_indexed=156`, `tracked_files_with_git_history=1077`, `cochange_coupled_pairs=98`, `hidden_cochanges_without_direct_import=62`, `audit_findings_imported_total=109`, `code_audit_2026_12=35`, `cis_deep_audit_2026_12=40`, `verified_work_2026_11=16`, `remediation_2026_10=18` |
| Batch 7 — Unified Execution Graph, Reachability, Audit Coverage Ledger & FTS5 | **COMPLETED** | `2026-12-09T06:47:42.822745+00:00` | `reachable=2190`, `indirectly_reachable=930`, `test_only=2312`, `potentially_orphaned=15`, `coverage_records_total=571`, `files_logic_reviewed_L3_plus=224`, `files_awaiting_logic_review=42`, `routes_tracked_for_auth_audit=287`, `features_tracked=18`, `fts_documents=6109` |
| Batch 8 — Independent Validation, JSONL Export & Human-Readable Atlases | **COMPLETED** | `2026-12-09T06:47:44.492245+00:00` | `markdown_atlases_generated=19`, `validation_checks_passed=9/9` |

## Resumability

- Re-running `python -m tools.codebase_intelligence.build_index --resume` skips completed batches when `HEAD` matches `commit_sha`.
- Running `python -m tools.codebase_intelligence.build_index` performs a clean deterministic rebuild.
- Running `python -m tools.codebase_intelligence.update_index` performs an incremental file-hash refresh.
