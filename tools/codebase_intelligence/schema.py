"""Normalized SQLite schema, FTS5 search index, JSONL export, and JSONL auto-hydration for CIS."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, Iterable, List, Sequence, Tuple

from tools.codebase_intelligence import CIS_VERSION, SCHEMA_VERSION

REPO_ROOT = Path(__file__).resolve().parents[2]
DOCS_CIS_DIR = REPO_ROOT / "docs" / "codebase-intelligence"
DATA_DIR = DOCS_CIS_DIR / "data"
DEFAULT_DB_PATH = DATA_DIR / "index.sqlite"

SCHEMA_DDL: Sequence[str] = [
    "PRAGMA journal_mode = WAL;",
    "PRAGMA synchronous = NORMAL;",
    "PRAGMA foreign_keys = ON;",
    """
    CREATE TABLE IF NOT EXISTS meta (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS files (
        path TEXT PRIMARY KEY,
        language TEXT NOT NULL,
        subsystem TEXT NOT NULL,
        file_type TEXT NOT NULL,
        git_state TEXT NOT NULL,          -- tracked | untracked | ignored
        tracked INTEGER NOT NULL,         -- 1 or 0
        untracked_category TEXT,          -- null for tracked; classification for untracked/ignored
        is_first_party_active INTEGER NOT NULL DEFAULT 0,
        is_sensitive INTEGER NOT NULL DEFAULT 0,
        content_hash TEXT,
        size_bytes INTEGER NOT NULL DEFAULT 0,
        line_count INTEGER NOT NULL DEFAULT 0,
        created_commit TEXT,
        last_modified_commit TEXT,
        last_modified_date TEXT,
        commit_touch_count INTEGER NOT NULL DEFAULT 0,
        symbols_count INTEGER NOT NULL DEFAULT 0,
        imports_count INTEGER NOT NULL DEFAULT 0,
        coverage_pct REAL,
        index_status TEXT NOT NULL,       -- complete | metadata_only | skipped_sensitive | skipped_binary | skipped_staging_copy | parse_error
        extraction_method TEXT NOT NULL,
        extraction_errors_json TEXT NOT NULL DEFAULT '[]'
    );
    """,
    "CREATE INDEX IF NOT EXISTS idx_files_subsystem ON files(subsystem);",
    "CREATE INDEX IF NOT EXISTS idx_files_type ON files(file_type, git_state);",
    """
    CREATE TABLE IF NOT EXISTS directories (
        path TEXT PRIMARY KEY,
        subsystem TEXT NOT NULL,
        category TEXT NOT NULL,
        tracked_files INTEGER NOT NULL DEFAULT 0,
        untracked_files INTEGER NOT NULL DEFAULT 0,
        ignored_entries INTEGER NOT NULL DEFAULT 0,
        languages_json TEXT NOT NULL DEFAULT '{}',
        purpose TEXT NOT NULL,
        ownership_notes TEXT NOT NULL DEFAULT ''
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS symbols (
        id TEXT PRIMARY KEY,
        qualified_name TEXT NOT NULL,
        name TEXT NOT NULL,
        kind TEXT NOT NULL,               -- module | class | function | async_function | method | async_method | constant | variable | js_function | fixture
        file TEXT NOT NULL REFERENCES files(path) ON DELETE CASCADE,
        subsystem TEXT NOT NULL,
        start_line INTEGER NOT NULL,
        end_line INTEGER NOT NULL,
        signature TEXT NOT NULL DEFAULT '',
        containing_symbol TEXT,
        decorators_json TEXT NOT NULL DEFAULT '[]',
        bases_json TEXT NOT NULL DEFAULT '[]',
        docstring TEXT NOT NULL DEFAULT '',
        summary TEXT NOT NULL DEFAULT '',
        return_annotation TEXT NOT NULL DEFAULT '',
        is_exported INTEGER NOT NULL DEFAULT 1,
        is_entrypoint INTEGER NOT NULL DEFAULT 0,
        entrypoint_kind TEXT,
        complexity INTEGER NOT NULL DEFAULT 1,
        side_effects_json TEXT NOT NULL DEFAULT '[]',
        framework_registrations_json TEXT NOT NULL DEFAULT '[]',
        reachability TEXT NOT NULL DEFAULT 'unknown',
        reachability_root TEXT,
        confidence TEXT NOT NULL DEFAULT 'confirmed',
        extraction_method TEXT NOT NULL DEFAULT 'python_ast'
    );
    """,
    "CREATE INDEX IF NOT EXISTS idx_symbols_name ON symbols(name);",
    "CREATE INDEX IF NOT EXISTS idx_symbols_qname ON symbols(qualified_name);",
    "CREATE INDEX IF NOT EXISTS idx_symbols_file ON symbols(file);",
    "CREATE INDEX IF NOT EXISTS idx_symbols_subsystem_kind ON symbols(subsystem, kind);",
    """
    CREATE TABLE IF NOT EXISTS imports (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        source_file TEXT NOT NULL REFERENCES files(path) ON DELETE CASCADE,
        source_module TEXT NOT NULL,
        imported_module TEXT NOT NULL,
        imported_name TEXT,
        alias TEXT,
        resolved_file TEXT,
        resolved_symbol_id TEXT,
        line INTEGER NOT NULL,
        is_relative INTEGER NOT NULL DEFAULT 0,
        is_dynamic INTEGER NOT NULL DEFAULT 0,
        is_optional_try INTEGER NOT NULL DEFAULT 0,
        category TEXT NOT NULL            -- first_party | stdlib | third_party | unresolved
    );
    """,
    "CREATE INDEX IF NOT EXISTS idx_imports_source ON imports(source_file);",
    "CREATE INDEX IF NOT EXISTS idx_imports_resolved ON imports(resolved_file);",
    """
    CREATE TABLE IF NOT EXISTS routes (
        id TEXT PRIMARY KEY,              -- route:<app_id>:<METHOD>:<path>
        app_id TEXT NOT NULL,             -- control_server | qc_gpu_worker | legacy_vps_worker
        method TEXT NOT NULL,
        path TEXT NOT NULL,
        router_prefix TEXT NOT NULL DEFAULT '',
        router_tags_json TEXT NOT NULL DEFAULT '[]',
        handler_symbol_id TEXT,
        handler_qualified_name TEXT NOT NULL,
        file TEXT NOT NULL REFERENCES files(path) ON DELETE CASCADE,
        line INTEGER NOT NULL,
        response_class TEXT NOT NULL DEFAULT '',
        request_schema TEXT NOT NULL DEFAULT '',
        response_schema TEXT NOT NULL DEFAULT '',
        middleware_json TEXT NOT NULL DEFAULT '[]',
        authentication TEXT NOT NULL,
        auth_mechanism TEXT NOT NULL,
        auth_control_kind TEXT NOT NULL,  -- explicit | inherited | conditional | none_detected | unknown
        authorization TEXT NOT NULL,
        csrf TEXT NOT NULL,
        csrf_control_kind TEXT NOT NULL,  -- explicit | conditional | not_applicable_safe_method | bearer_exempt_or_conditional | none_detected | unknown
        rate_limiting TEXT NOT NULL DEFAULT 'none_detected',
        security_chain_complete INTEGER NOT NULL DEFAULT 1,
        security_notes TEXT NOT NULL DEFAULT '',
        service_dependencies_json TEXT NOT NULL DEFAULT '[]',
        data_dependencies_json TEXT NOT NULL DEFAULT '[]',
        external_calls_json TEXT NOT NULL DEFAULT '[]',
        ui_consumers_json TEXT NOT NULL DEFAULT '[]',
        tests_json TEXT NOT NULL DEFAULT '[]',
        evidence_json TEXT NOT NULL DEFAULT '[]',
        confidence TEXT NOT NULL DEFAULT 'confirmed'
    );
    """,
    "CREATE INDEX IF NOT EXISTS idx_routes_path ON routes(path, method);",
    "CREATE INDEX IF NOT EXISTS idx_routes_handler ON routes(handler_symbol_id);",
    """
    CREATE TABLE IF NOT EXISTS edges (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        source TEXT NOT NULL,
        target TEXT NOT NULL,
        source_kind TEXT NOT NULL,        -- symbol | file | route | feature | config | test | ui | job
        target_kind TEXT NOT NULL,        -- symbol | file | route | table | config | external
        relationship TEXT NOT NULL,       -- CALLS | IMPORTS | INHERITS | HANDLED_BY | READS_TABLE | WRITES_TABLE | READS_CONFIG | TESTS_SYMBOL | TESTS_ROUTE | UI_CALLS_ROUTE | IMPLEMENTS_FEATURE | SPAWNS_BACKGROUND
        confidence TEXT NOT NULL,         -- confirmed | high | inferred | dynamic_unresolved
        evidence_file TEXT NOT NULL,
        evidence_line INTEGER NOT NULL DEFAULT 0,
        detail TEXT NOT NULL DEFAULT ''
    );
    """,
    "CREATE INDEX IF NOT EXISTS idx_edges_source ON edges(source, relationship);",
    "CREATE INDEX IF NOT EXISTS idx_edges_target ON edges(target, relationship);",
    "CREATE INDEX IF NOT EXISTS idx_edges_file ON edges(evidence_file);",
    """
    CREATE TABLE IF NOT EXISTS unresolved_references (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        source_file TEXT NOT NULL,
        source_symbol_id TEXT,
        line INTEGER NOT NULL,
        expression TEXT NOT NULL,
        ref_kind TEXT NOT NULL,           -- dynamic_import | getattr_reflection | callback_dispatch | unresolved_call | dynamic_sql | template_dynamic_url
        reason TEXT NOT NULL,
        candidate_targets_json TEXT NOT NULL DEFAULT '[]'
    );
    """,
    "CREATE INDEX IF NOT EXISTS idx_unresolved_file ON unresolved_references(source_file);",
    """
    CREATE TABLE IF NOT EXISTS data_models (
        id TEXT PRIMARY KEY,              -- table:<store>:<name>
        store TEXT NOT NULL,              -- qwen_collective_sqlite | vps_offline_buffer_sqlite | research_cache_sqlite | filesystem_store
        name TEXT NOT NULL,
        model_kind TEXT NOT NULL,         -- table | fts5_virtual_table | filesystem_collection
        defined_in_file TEXT NOT NULL,
        defined_at_line INTEGER NOT NULL,
        introduced_in_migration TEXT NOT NULL,
        columns_json TEXT NOT NULL DEFAULT '[]',
        primary_keys_json TEXT NOT NULL DEFAULT '[]',
        foreign_keys_json TEXT NOT NULL DEFAULT '[]',
        indexes_json TEXT NOT NULL DEFAULT '[]',
        triggers_json TEXT NOT NULL DEFAULT '[]',
        constraints_json TEXT NOT NULL DEFAULT '[]',
        migration_history_json TEXT NOT NULL DEFAULT '[]',
        notes TEXT NOT NULL DEFAULT ''
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS data_access (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        symbol_id TEXT,
        file TEXT NOT NULL,
        line INTEGER NOT NULL,
        table_name TEXT NOT NULL,
        store TEXT NOT NULL,
        operation TEXT NOT NULL,          -- SELECT | INSERT | UPDATE | DELETE | DDL | FTS_MATCH | TRANSACTION
        columns_hint_json TEXT NOT NULL DEFAULT '[]',
        in_transaction INTEGER NOT NULL DEFAULT 0,
        is_dynamic_sql INTEGER NOT NULL DEFAULT 0,
        query_excerpt TEXT NOT NULL DEFAULT '',
        confidence TEXT NOT NULL DEFAULT 'confirmed'
    );
    """,
    "CREATE INDEX IF NOT EXISTS idx_data_access_table ON data_access(table_name, operation);",
    "CREATE INDEX IF NOT EXISTS idx_data_access_symbol ON data_access(symbol_id);",
    """
    CREATE TABLE IF NOT EXISTS configurations (
        id TEXT PRIMARY KEY,              -- config:<source_kind>:<name>
        name TEXT NOT NULL,
        source_kind TEXT NOT NULL,        -- env_var | settings_field | cli_arg | service_manifest
        defined_in_file TEXT NOT NULL,
        defined_at_line INTEGER NOT NULL,
        value_type TEXT NOT NULL DEFAULT 'string',
        default_value TEXT,               -- null/redacted if sensitive
        is_sensitive INTEGER NOT NULL DEFAULT 0,
        required_status TEXT NOT NULL DEFAULT 'optional',
        validation_note TEXT NOT NULL DEFAULT '',
        alters_behavior TEXT NOT NULL DEFAULT '',
        consumers_json TEXT NOT NULL DEFAULT '[]',
        affected_routes_json TEXT NOT NULL DEFAULT '[]',
        affected_features_json TEXT NOT NULL DEFAULT '[]'
    );
    """,
    "CREATE INDEX IF NOT EXISTS idx_config_name ON configurations(name);",
    """
    CREATE TABLE IF NOT EXISTS tests_catalog (
        id TEXT PRIMARY KEY,              -- test:<file>::<qualname>
        file TEXT NOT NULL REFERENCES files(path) ON DELETE CASCADE,
        name TEXT NOT NULL,
        class_name TEXT,
        start_line INTEGER NOT NULL,
        end_line INTEGER NOT NULL,
        is_async INTEGER NOT NULL DEFAULT 0,
        fixtures_json TEXT NOT NULL DEFAULT '[]',
        markers_json TEXT NOT NULL DEFAULT '[]',
        target_symbols_json TEXT NOT NULL DEFAULT '[]',
        target_routes_json TEXT NOT NULL DEFAULT '[]',
        target_features_json TEXT NOT NULL DEFAULT '[]',
        mocked_dependencies_json TEXT NOT NULL DEFAULT '[]',
        execution_requirements_json TEXT NOT NULL DEFAULT '[]',
        last_result TEXT NOT NULL DEFAULT 'unverified_static',
        last_failure_message TEXT NOT NULL DEFAULT '',
        verified_commit TEXT,
        confidence TEXT NOT NULL DEFAULT 'high'
    );
    """,
    "CREATE INDEX IF NOT EXISTS idx_tests_file ON tests_catalog(file);",
    "CREATE INDEX IF NOT EXISTS idx_tests_result ON tests_catalog(last_result);",
    """
    CREATE TABLE IF NOT EXISTS ui_interactions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        template_file TEXT NOT NULL,
        line INTEGER NOT NULL,
        element_kind TEXT NOT NULL,       -- form | hx_control | js_fetch | button_onclick | nav_link | sse_stream
        identifier TEXT NOT NULL DEFAULT '',
        event_or_method TEXT NOT NULL DEFAULT '',
        target_url TEXT NOT NULL DEFAULT '',
        resolved_route_id TEXT,
        js_handler TEXT NOT NULL DEFAULT '',
        wiring_status TEXT NOT NULL,      -- wired | dynamic_url | external_or_anchor | unwired_or_unresolved
        feature_id TEXT
    );
    """,
    "CREATE INDEX IF NOT EXISTS idx_ui_template ON ui_interactions(template_file);",
    """
    CREATE TABLE IF NOT EXISTS concurrency_primitives (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        file TEXT NOT NULL,
        line INTEGER NOT NULL,
        symbol_id TEXT,
        subsystem TEXT NOT NULL,
        primitive_kind TEXT NOT NULL,     -- background_thread | asyncio_task | thread_lock | asyncio_lock | subprocess_job | db_immediate_txn | worker_lease | cancellation_token | retry_loop
        detail TEXT NOT NULL,
        shared_resource TEXT NOT NULL DEFAULT '',
        risk_note TEXT NOT NULL DEFAULT ''
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS features (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        subsystem TEXT NOT NULL,
        purpose TEXT NOT NULL,
        entrypoints_json TEXT NOT NULL DEFAULT '[]',
        ui_templates_json TEXT NOT NULL DEFAULT '[]',
        routes_json TEXT NOT NULL DEFAULT '[]',
        services_json TEXT NOT NULL DEFAULT '[]',
        tables_json TEXT NOT NULL DEFAULT '[]',
        background_jobs_json TEXT NOT NULL DEFAULT '[]',
        config_flags_json TEXT NOT NULL DEFAULT '[]',
        external_services_json TEXT NOT NULL DEFAULT '[]',
        tests_json TEXT NOT NULL DEFAULT '[]',
        audit_findings_json TEXT NOT NULL DEFAULT '[]',
        execution_trace_json TEXT NOT NULL DEFAULT '[]',
        implementation_confidence TEXT NOT NULL,
        verification_status TEXT NOT NULL,
        unresolved_questions_json TEXT NOT NULL DEFAULT '[]'
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS git_commits (
        sha TEXT PRIMARY KEY,
        short_sha TEXT NOT NULL,
        author_name TEXT NOT NULL,
        committed_at TEXT NOT NULL,
        subject TEXT NOT NULL,
        significance_tags_json TEXT NOT NULL DEFAULT '[]',
        files_changed_count INTEGER NOT NULL DEFAULT 0,
        insertions INTEGER NOT NULL DEFAULT 0,
        deletions INTEGER NOT NULL DEFAULT 0,
        files_json TEXT NOT NULL DEFAULT '[]'
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS git_cochanges (
        file_a TEXT NOT NULL,
        file_b TEXT NOT NULL,
        cochange_commits INTEGER NOT NULL,
        jaccard REAL NOT NULL,
        has_import_edge INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (file_a, file_b)
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS audit_findings (
        id TEXT PRIMARY KEY,
        audit_source TEXT NOT NULL,       -- code_audit_2026_12 | verified_work_2026_11 | remediation_2026_10
        title TEXT NOT NULL,
        severity TEXT NOT NULL,
        category TEXT NOT NULL,
        subsystem TEXT NOT NULL,
        reported_status TEXT NOT NULL,
        verification_state TEXT NOT NULL,
        affected_files_json TEXT NOT NULL DEFAULT '[]',
        affected_symbols_json TEXT NOT NULL DEFAULT '[]',
        affected_routes_json TEXT NOT NULL DEFAULT '[]',
        affected_features_json TEXT NOT NULL DEFAULT '[]',
        repair_tasks_json TEXT NOT NULL DEFAULT '[]',
        repair_commits_json TEXT NOT NULL DEFAULT '[]',
        source_doc TEXT NOT NULL,
        summary TEXT NOT NULL DEFAULT ''
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS audit_coverage (
        target_id TEXT PRIMARY KEY,       -- file:<path> | route:<id> | feature:<id>
        target_kind TEXT NOT NULL,        -- file | route | feature
        target_path TEXT NOT NULL,
        subsystem TEXT NOT NULL,
        overall_level INTEGER NOT NULL,   -- 0..5
        structural_level INTEGER NOT NULL DEFAULT 0,
        static_diag_level INTEGER NOT NULL DEFAULT 0,
        logic_review_level INTEGER NOT NULL DEFAULT 0,
        route_auth_level INTEGER NOT NULL DEFAULT 0,
        feature_trace_level INTEGER NOT NULL DEFAULT 0,
        test_level INTEGER NOT NULL DEFAULT 0,
        config_level INTEGER NOT NULL DEFAULT 0,
        data_flow_level INTEGER NOT NULL DEFAULT 0,
        concurrency_level INTEGER NOT NULL DEFAULT 0,
        security_level INTEGER NOT NULL DEFAULT 0,
        review_method TEXT NOT NULL,
        reviewer TEXT NOT NULL,
        reviewed_at TEXT NOT NULL,
        reviewed_commit TEXT NOT NULL,
        is_stale INTEGER NOT NULL DEFAULT 0,
        gap_priority_score REAL NOT NULL DEFAULT 0.0,
        gap_reasons_json TEXT NOT NULL DEFAULT '[]',
        evidence TEXT NOT NULL DEFAULT '',
        related_findings_json TEXT NOT NULL DEFAULT '[]',
        unresolved_questions_json TEXT NOT NULL DEFAULT '[]'
    );
    """,
    "CREATE INDEX IF NOT EXISTS idx_audit_cov_gap ON audit_coverage(target_kind, gap_priority_score DESC);",
]

FTS_DDL: Sequence[str] = [
    "DROP TABLE IF EXISTS search_fts;",
    """
    CREATE VIRTUAL TABLE search_fts USING fts5(
        entity_id UNINDEXED,
        entity_kind,
        subsystem,
        title,
        body
    );
    """,
]

# Authoritative mapping between SQLite tables and portable JSONL files under docs/codebase-intelligence/data/
JSONL_EXPORT_SPEC: Sequence[Tuple[str, str, str]] = [
    ("files", "files.jsonl", "path"),
    ("directories", "directories.jsonl", "path"),
    ("symbols", "symbols.jsonl", "id"),
    ("imports", "dependencies.jsonl", "source_file, line, imported_module, imported_name"),
    ("routes", "routes.jsonl", "app_id, path, method"),
    ("edges", "call_edges.jsonl", "source, relationship, target, evidence_file, evidence_line"),
    ("unresolved_references", "unresolved_references.jsonl", "source_file, line, expression"),
    ("data_models", "data_models.jsonl", "id"),
    ("data_access", "data_access.jsonl", "file, line, table_name, operation"),
    ("configurations", "configurations.jsonl", "id"),
    ("tests_catalog", "tests.jsonl", "id"),
    ("ui_interactions", "ui_interactions.jsonl", "template_file, line, element_kind"),
    ("concurrency_primitives", "concurrency.jsonl", "file, line, primitive_kind"),
    ("features", "features.jsonl", "id"),
    ("git_commits", "history.jsonl", "committed_at DESC, sha"),
    ("git_cochanges", "cochanges.jsonl", "cochange_commits DESC, file_a, file_b"),
    ("audit_findings", "audit_findings.jsonl", "audit_source, id"),
    ("audit_coverage", "audit_coverage.jsonl", "target_kind, target_id"),
]


def connect_db(db_path: Path = DEFAULT_DB_PATH) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    for stmt in SCHEMA_DDL:
        conn.execute(stmt)
    conn.executemany(
        "INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)",
        [
            ("cis_version", CIS_VERSION),
            ("schema_version", str(SCHEMA_VERSION)),
        ],
    )
    conn.commit()


def rebuild_fts(conn: sqlite3.Connection) -> int:
    for stmt in FTS_DDL:
        conn.execute(stmt)

    rows: List[Tuple[str, str, str, str, str]] = []
    for r in conn.execute("SELECT id, kind, subsystem, qualified_name, signature, summary, docstring FROM symbols"):
        body = " ".join(x for x in (r["signature"], r["summary"], r["docstring"]) if x)
        rows.append((r["id"], f"symbol:{r['kind']}", r["subsystem"], r["qualified_name"], body))

    for r in conn.execute("SELECT id, app_id, method, path, handler_qualified_name, authentication, security_notes FROM routes"):
        title = f"{r['method']} {r['path']} ({r['app_id']})"
        body = f"{r['handler_qualified_name']} auth={r['authentication']} {r['security_notes']}"
        rows.append((r["id"], "route", r["app_id"], title, body))

    for r in conn.execute("SELECT id, subsystem, name, purpose, routes_json, services_json, tables_json FROM features"):
        body = f"{r['purpose']} routes={r['routes_json']} services={r['services_json']} tables={r['tables_json']}"
        rows.append((f"feature:{r['id']}", "feature", r["subsystem"], r["name"], body))

    for r in conn.execute("SELECT id, store, name, model_kind, columns_json, notes FROM data_models"):
        rows.append((r["id"], f"data:{r['model_kind']}", r["store"], r["name"], f"{r['columns_json']} {r['notes']}"))

    for r in conn.execute("SELECT id, source_kind, name, alters_behavior, validation_note FROM configurations"):
        rows.append((r["id"], f"config:{r['source_kind']}", "configuration", r["name"], f"{r['alters_behavior']} {r['validation_note']}"))

    for r in conn.execute("SELECT id, audit_source, subsystem, title, severity, summary FROM audit_findings"):
        rows.append((f"finding:{r['id']}", "audit_finding", r["subsystem"], f"{r['id']} [{r['severity']}] {r['title']}", r["summary"]))

    conn.executemany(
        "INSERT INTO search_fts(entity_id, entity_kind, subsystem, title, body) VALUES (?, ?, ?, ?, ?)",
        rows,
    )
    conn.commit()
    return len(rows)


def export_all_jsonl(conn: sqlite3.Connection, data_dir: Path = DATA_DIR) -> Dict[str, int]:
    """Deterministically export all normalized SQLite tables to portable JSONL files + manifest.json."""
    data_dir.mkdir(parents=True, exist_ok=True)
    counts: Dict[str, int] = {}
    for table, filename, order_by in JSONL_EXPORT_SPEC:
        out_path = data_dir / filename
        cur = conn.execute(f"SELECT * FROM {table} ORDER BY {order_by}")
        col_names = [d[0] for d in cur.description]
        n = 0
        with out_path.open("w", encoding="utf-8", newline="\n") as fh:
            for row in cur:
                obj: Dict[str, Any] = {}
                for col in col_names:
                    val = row[col]
                    if col.endswith("_json") and isinstance(val, str):
                        try:
                            obj[col[:-5]] = json.loads(val)
                        except Exception:
                            obj[col] = val
                    else:
                        obj[col] = val
                fh.write(json.dumps(obj, ensure_ascii=False, sort_keys=False) + "\n")
                n += 1
        counts[table] = n

    meta = {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM meta")}
    manifest = {
        "cis_version": CIS_VERSION,
        "schema_version": SCHEMA_VERSION,
        "meta": meta,
        "table_counts": counts,
        "exports": {table: fname for table, fname, _ in JSONL_EXPORT_SPEC},
    }
    (data_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return counts


def hydrate_sqlite_from_jsonl(db_path: Path = DEFAULT_DB_PATH, data_dir: Path = DATA_DIR) -> sqlite3.Connection:
    """Rebuild index.sqlite deterministically from committed JSONL exports when index.sqlite is absent."""
    manifest_path = data_dir / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(
            f"Neither {db_path} nor {manifest_path} exists. Run `python -m tools.codebase_intelligence.build_index` first."
        )
    conn = connect_db(db_path)
    init_schema(conn)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    for k, v in (manifest.get("meta") or {}).items():
        conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)", (str(k), str(v)))

    conn.execute("PRAGMA foreign_keys = OFF;")
    for table, filename, _ in JSONL_EXPORT_SPEC:
        conn.execute(f"DELETE FROM {table}")
        jl_path = data_dir / filename
        if not jl_path.is_file():
            continue
        table_cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]
        insert_cols = [c for c in table_cols if c != "id" or table in ("symbols", "routes", "data_models", "configurations", "tests_catalog", "features", "audit_findings")]
        placeholders = ", ".join("?" for _ in insert_cols)
        col_sql = ", ".join(insert_cols)
        batch: List[Tuple[Any, ...]] = []
        for line in jl_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            obj = json.loads(line)
            vals: List[Any] = []
            for c in insert_cols:
                if c.endswith("_json") and c[:-5] in obj:
                    vals.append(json.dumps(obj[c[:-5]], ensure_ascii=False))
                else:
                    vals.append(obj.get(c))
            batch.append(tuple(vals))
        if batch:
            conn.executemany(f"INSERT INTO {table} ({col_sql}) VALUES ({placeholders})", batch)
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.commit()
    rebuild_fts(conn)
    return conn


def ensure_query_db(db_path: Path = DEFAULT_DB_PATH, data_dir: Path = DATA_DIR) -> sqlite3.Connection:
    """Open index.sqlite, automatically hydrating from data/*.jsonl if index.sqlite has not been materialized yet."""
    if db_path.is_file() and db_path.stat().st_size > 4096:
        return connect_db(db_path)
    return hydrate_sqlite_from_jsonl(db_path=db_path, data_dir=data_dir)
