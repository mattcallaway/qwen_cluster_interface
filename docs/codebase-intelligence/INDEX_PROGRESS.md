# INDEX PROGRESS — Codebase Intelligence System (CIS)

- **Indexed Branch:** `refactor/deliberation-phase-8-10-2026-12-15`
- **Indexed Commit:** `8718483dc3a237e87a344e4474cb93afad226a17`
- **Started (UTC):** `2026-12-15T23:35:50.708205+00:00`
- **Last Updated (UTC):** `2026-12-15T23:40:05.537730+00:00`

## Batch Execution Ledger

| Batch | Status | Updated (UTC) | Key Metrics |
|---|---|---|---|
| Batch 1 — Discovery, Filesystem Inventory & Storage Foundation | **COMPLETED** | `2026-12-15T23:39:18.063246+00:00` | `total_entries=1135`, `tracked_files=1111`, `untracked_files=0`, `ignored_entries=24`, `directories_cataloged=28` |
| Batch 2 — AST Symbol Dictionary, Imports & JS/Template Symbols | **COMPLETED** | `2026-12-15T23:39:34.388128+00:00` | `python_files_parsed=429`, `python_parse_errors=0`, `symbols_extracted=5565`, `imports_extracted=6973`, `ast_edges_extracted=18192`, `unresolved_dynamic_refs=17`, `js_template_files_scanned=40`, `js_symbols_extracted=53`, `js_call_edges_extracted=220`, `ui_interactions_extracted=165` |
| Batch 3 — Route, Middleware & Auth/CSRF Security Chain Extraction | **COMPLETED** | `2026-12-15T23:39:35.147932+00:00` | `routes_extracted=287`, `control_server_routes=275`, `qc_gpu_worker_routes=9`, `legacy_vps_worker_routes=3`, `ui_controls_wired_to_routes=139`, `unresolved_route_decorators=0` |
| Batch 4 — Database Schema, SQL Data-Access, Configuration & Tests | **COMPLETED** | `2026-12-15T23:39:46.229041+00:00` | `data_models_cataloged=122`, `sqlite_tables=118`, `filesystem_stores=4`, `sql_data_access_sites=2135`, `unresolved_dynamic_sql=9`, `configurations_cataloged=126`, `env_vars=78`, `settings_fields=16`, `cli_args=32`, `config_consumer_edges=294`, `test_files_indexed=165`, `test_cases_indexed=1404`, `tests_passed_last_run=1235`, `tests_failed_last_run=69`, `tests_skipped_last_run=5`, `routes_with_direct_tests=138`, `files_with_coverage_pct=168` |
| Batch 5 — Feature & Workflow Atlas, UI Interactions & Concurrency Map | **COMPLETED** | `2026-12-15T23:39:52.363309+00:00` | `concurrency_primitives_total=377`, `concurrency_asyncio_task=79`, `concurrency_background_thread=11`, `concurrency_cancellation_token=4`, `concurrency_db_immediate_txn=221`, `concurrency_subprocess_job=24`, `concurrency_thread_lock=37`, `concurrency_worker_lease=1`, `features_mapped=18`, `feature_implementation_edges=471`, `routes_linked_to_features=287`, `tests_linked_to_features=1265` |
| Batch 6 — Git Evolution History, Co-Change Coupling & Multi-Era Audit Import | **COMPLETED** | `2026-12-15T23:39:48.388354+00:00` | `git_commits_indexed=177`, `tracked_files_with_git_history=1111`, `cochange_coupled_pairs=119`, `hidden_cochanges_without_direct_import=69`, `audit_findings_imported_total=109`, `code_audit_2026_12=35`, `cis_deep_audit_2026_12=40`, `verified_work_2026_11=16`, `remediation_2026_10=18` |
| Batch 7 — Unified Execution Graph, Reachability, Audit Coverage Ledger & FTS5 | **COMPLETED** | `2026-12-15T23:39:53.123449+00:00` | `reachable=2304`, `indirectly_reachable=913`, `test_only=2386`, `potentially_orphaned=15`, `coverage_records_total=585`, `files_logic_reviewed_L3_plus=224`, `files_awaiting_logic_review=56`, `routes_tracked_for_auth_audit=287`, `features_tracked=18`, `fts_documents=6280` |
| Batch 8 — Independent Validation, JSONL Export & Human-Readable Atlases | **COMPLETED** | `2026-12-15T23:40:05.537730+00:00` | `markdown_atlases_generated=19`, `validation_checks_passed=9/9` |

## Resumability

- Re-running `python -m tools.codebase_intelligence.build_index --resume` skips completed batches when `HEAD` matches `commit_sha`.
- Running `python -m tools.codebase_intelligence.build_index` performs a clean deterministic rebuild.
- Running `python -m tools.codebase_intelligence.update_index` performs an incremental file-hash refresh.
