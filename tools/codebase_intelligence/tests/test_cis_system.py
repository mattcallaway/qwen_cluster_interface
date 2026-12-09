"""Automated pytest verification suite for the Codebase Intelligence System (CIS)."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

from tools.codebase_intelligence.query_index import build_arg_parser, execute_query
from tools.codebase_intelligence.schema import DATA_DIR, DOCS_CIS_DIR, ensure_query_db, hydrate_sqlite_from_jsonl
from tools.codebase_intelligence.validate_index import _test_incremental_lifecycle


def test_cis_artifacts_and_atlases_exist() -> None:
    assert (DATA_DIR / "manifest.json").is_file()
    manifest = json.loads((DATA_DIR / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["table_counts"]["routes"] >= 285
    assert manifest["table_counts"]["symbols"] >= 5000
    assert manifest["table_counts"]["files"] >= 1100

    required_docs = [
        "README.md",
        "START_HERE.md",
        "SYSTEM_OVERVIEW.md",
        "ARCHITECTURE_ATLAS.md",
        "TECHNOLOGY_CATALOG.md",
        "DIRECTORY_ATLAS.md",
        "SYMBOL_DICTIONARY.md",
        "ROUTE_REGISTRY.md",
        "FEATURE_ATLAS.md",
        "DATA_DICTIONARY.md",
        "DEPENDENCY_ATLAS.md",
        "CONFIGURATION_REGISTRY.md",
        "TEST_ATLAS.md",
        "GIT_HISTORY_ATLAS.md",
        "CONCURRENCY_MAP.md",
        "AUDIT_COVERAGE_LEDGER.md",
        "KNOWN_BLIND_SPOTS.md",
        "AGENT_NAVIGATION_GUIDE.md",
        "INDEX_VALIDATION_REPORT.md",
    ]
    for doc in required_docs:
        p = DOCS_CIS_DIR / doc
        assert p.is_file(), f"Missing CIS atlas: {doc}"
        assert p.stat().st_size > 200, f"Empty CIS atlas: {doc}"


def test_cis_auto_hydration_and_queries() -> None:
    """Verify a fresh clone without index.sqlite auto-hydrates from data/*.jsonl and answers all query types."""
    with tempfile.TemporaryDirectory(prefix="cis_pytest_hyd_") as tmp:
        temp_db = Path(tmp) / "fresh_clone.sqlite"
        assert not temp_db.exists()
        conn = ensure_query_db(db_path=temp_db, data_dir=DATA_DIR)
        try:
            assert temp_db.is_file()
            parser = build_arg_parser()

            routes = execute_query(conn, parser.parse_args(["route", "/work/create"]))
            assert any(r["method"] == "POST" and r["path"] == "/work/create" for r in routes)

            orch_start = execute_query(conn, parser.parse_args(["route", "/api/v1/projects/{project_id}/orchestration/start"]))
            assert len(orch_start) == 1 and orch_start[0]["method"] == "POST"

            trace = execute_query(conn, parser.parse_args(["trace-feature", "multiformat-file-ingestion-and-comparison"]))
            assert trace["feature_id"] == "multiformat-file-ingestion-and-comparison"
            assert len(trace["routes"]) >= 4

            impact = execute_query(conn, parser.parse_args(["impact", "app/services/metrics.py"]))
            assert "AUD-0001" in " ".join(impact["prior_audit_findings"])

            gaps = execute_query(conn, parser.parse_args(["audit-gaps", "--kind", "file", "--limit", "5"]))
            assert len(gaps) == 5
            assert all(g["logic_review_level"] < 3 for g in gaps)

            fts = execute_query(conn, parser.parse_args(["search", "defusedxml feed standing watch"]))
            assert len(fts) >= 1
        finally:
            conn.close()


def test_cis_incremental_add_modify_rename_delete_and_stale_review() -> None:
    res = _test_incremental_lifecycle()
    assert res["passed"] is True


def test_cis_js_iife_and_python_closure_reachability() -> None:
    """CIS-RT-H1: Intra-IIFE JS functions and referenced Python <locals> closures resolve CALLS edges with zero false-positive orphans."""
    conn = ensure_query_db(db_path=DATA_DIR / "index.sqlite", data_dir=DATA_DIR)
    try:
        orphans = [
            dict(r)
            for r in conn.execute(
                "SELECT id, qualified_name, kind, file FROM symbols WHERE reachability = 'potentially_orphaned'"
            ).fetchall()
        ]
        js_iife_orphans = [o for o in orphans if o["file"].startswith("app/static/js/orchestrator")]
        py_closure_orphans = [o for o in orphans if "<locals>" in o["qualified_name"]]
        assert js_iife_orphans == [], f"Unexpected JS IIFE false-positive orphans: {js_iife_orphans}"
        assert py_closure_orphans == [], f"Unexpected Python <locals> closure false-positive orphans: {py_closure_orphans}"

        # Verify explicit intra-IIFE JS CALLS edges and Python closure CALLS edges exist
        js_edge = conn.execute(
            """SELECT COUNT(*) AS c FROM edges
               WHERE source = 'symbol:app/static/js/orchestrator.js:refresh'
                 AND target = 'symbol:app/static/js/orchestrator.js:renderOverview'
                 AND relationship = 'CALLS'"""
        ).fetchone()["c"]
        assert js_edge >= 1

        py_closure_edge = conn.execute(
            """SELECT COUNT(*) AS c FROM edges
               WHERE source = 'symbol:app.services.upload_security:UploadSizeLimitMiddleware.__call__'
                 AND target = 'symbol:app.services.upload_security:UploadSizeLimitMiddleware.__call__.<locals>.bounded_receive'
                 AND relationship = 'CALLS'"""
        ).fetchone()["c"]
        assert py_closure_edge >= 1
    finally:
        conn.close()

