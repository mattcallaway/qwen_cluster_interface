"""Batch 8A — Independent Validation Suite for the Codebase Intelligence System (Section 19)."""
from __future__ import annotations

import argparse
import ast
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

from tools.codebase_intelligence.build_index import build_full_index
from tools.codebase_intelligence.query_index import build_arg_parser, execute_query
from tools.codebase_intelligence.schema import (
    DATA_DIR,
    DEFAULT_DB_PATH,
    JSONL_EXPORT_SPEC,
    REPO_ROOT,
    ensure_query_db,
    hydrate_sqlite_from_jsonl,
)
from tools.codebase_intelligence.update_index import incremental_update


def _probe_live_fastapi_routes(repo_root: Path) -> Dict[str, List[Tuple[str, str]]]:
    """Safely introspect FastAPI APIRoute objects in an isolated subprocess with QC_DATA_DIR=tempdir."""
    probe_code = r"""
import json, os, sys
from fastapi.routing import APIRoute

def collect_api_routes(fapp):
    out = []
    def walk(routes, prefix=""):
        for r in routes:
            if isinstance(r, APIRoute):
                for m in sorted(r.methods or []):
                    if m not in ("HEAD", "OPTIONS"):
                        out.append([m, prefix + r.path])
            elif hasattr(r, "original_router"):
                inc_pref = getattr(getattr(r, "include_context", None), "prefix", "") or ""
                walk(r.original_router.routes, prefix + inc_pref)
    walk(fapp.routes)
    return out

out = {}
from app.main import app as ctl_app
out["control_server"] = collect_api_routes(ctl_app)

from qc_gpu_worker.daemon import create_gpu_worker_app
out["qc_gpu_worker"] = collect_api_routes(create_gpu_worker_app())

os.environ.setdefault("QC_AUTH_TOKEN", "x" * 40)
from worker.vps_worker import app as vps_app
out["legacy_vps_worker"] = collect_api_routes(vps_app)

print("__ROUTES_JSON__" + json.dumps(out))
"""
    with tempfile.TemporaryDirectory(prefix="cis_route_validate_") as tmp_data:
        env = dict(os.environ)
        env["QC_DATA_DIR"] = tmp_data
        env["PYTHONPATH"] = str(repo_root)
        proc = subprocess.run(
            [sys.executable, "-c", probe_code],
            cwd=str(repo_root),
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"FastAPI route probe failed: {proc.stderr[-500:]}")
        for ln in proc.stdout.splitlines():
            if ln.startswith("__ROUTES_JSON__"):
                raw = json.loads(ln[len("__ROUTES_JSON__") :])
                return {k: [(m, p) for m, p in v] for k, v in raw.items()}
    raise RuntimeError("FastAPI route probe emitted no JSON payload")


def _test_incremental_lifecycle() -> Dict[str, Any]:
    """Exercise add, modify (with L3 audit staleness marking), rename, and delete in an isolated temp git repo."""
    with tempfile.TemporaryDirectory(prefix="cis_inc_test_") as tmp_dir:
        root = Path(tmp_dir)
        subprocess.run(["git", "init", "-q"], cwd=str(root), check=True)
        subprocess.run(["git", "config", "user.email", "cis-test@example.local"], cwd=str(root), check=True)
        subprocess.run(["git", "config", "user.name", "CIS Validator"], cwd=str(root), check=True)

        (root / "app").mkdir()
        (root / "app" / "__init__.py").write_text("", encoding="utf-8")
        (root / "app" / "alpha.py").write_text(
            "def compute_alpha(x: int) -> int:\n    return x + 1\n",
            encoding="utf-8",
        )
        subprocess.run(["git", "add", "."], cwd=str(root), check=True)
        subprocess.run(["git", "commit", "-q", "-m", "initial fixture"], cwd=str(root), check=True)

        db_p = root / "cis_data" / "index.sqlite"
        data_d = root / "cis_data"
        build_full_index(repo_root=root, db_path=db_p, data_dir=data_d, resume=False, export_jsonl=True)

        # Record a manual Level 3 review on app/alpha.py
        conn = ensure_query_db(db_path=db_p, data_dir=data_d)
        conn.execute(
            """
            UPDATE audit_coverage
            SET overall_level = 3, logic_review_level = 3, reviewer = 'human_auditor', reviewed_commit = 'init123', is_stale = 0
            WHERE target_id = 'file:app/alpha.py'
            """
        )
        conn.commit()
        conn.close()

        # 1. Modify app/alpha.py and add app/beta.py
        (root / "app" / "alpha.py").write_text(
            "def compute_alpha(x: int) -> int:\n    return x + 2\n\ndef extra_fn() -> str:\n    return 'ok'\n",
            encoding="utf-8",
        )
        (root / "app" / "beta.py").write_text(
            "from app.alpha import extra_fn\n\ndef call_extra() -> str:\n    return extra_fn()\n",
            encoding="utf-8",
        )
        r_mod_add = incremental_update(repo_root=root, db_path=db_p, data_dir=data_d, export_jsonl=True)
        conn = ensure_query_db(db_path=db_p, data_dir=data_d)
        stale_flag = conn.execute("SELECT is_stale, logic_review_level FROM audit_coverage WHERE target_id = 'file:app/alpha.py'").fetchone()
        has_extra = conn.execute("SELECT COUNT(*) AS c FROM symbols WHERE name = 'extra_fn'").fetchone()["c"]
        has_beta_edge = conn.execute("SELECT COUNT(*) AS c FROM edges WHERE source = 'symbol:app.beta:call_extra' AND target = 'symbol:app.alpha:extra_fn'").fetchone()["c"]
        conn.close()
        assert "app/beta.py" in r_mod_add["added_files"], "Expected app/beta.py in added_files"
        assert "app/alpha.py" in r_mod_add["modified_files"], "Expected app/alpha.py in modified_files"
        assert stale_flag["is_stale"] == 1 and stale_flag["logic_review_level"] == 3, "Expected L3 review preserved & marked stale"
        assert has_extra == 1 and has_beta_edge == 1, "Expected new symbol and cross-module CALLS edge"

        # 2. Rename app/beta.py -> app/gamma.py (identical content hash)
        (root / "app" / "gamma.py").write_bytes((root / "app" / "beta.py").read_bytes())
        (root / "app" / "beta.py").unlink()
        r_ren = incremental_update(repo_root=root, db_path=db_p, data_dir=data_d, export_jsonl=True)
        assert any(x["from"] == "app/beta.py" and x["to"] == "app/gamma.py" for x in r_ren["renamed_files"]), f"Expected rename detection, got {r_ren}"

        # 3. Delete app/gamma.py
        (root / "app" / "gamma.py").unlink()
        r_del = incremental_update(repo_root=root, db_path=db_p, data_dir=data_d, export_jsonl=True)
        conn = ensure_query_db(db_path=db_p, data_dir=data_d)
        gamma_syms = conn.execute("SELECT COUNT(*) AS c FROM symbols WHERE file = 'app/gamma.py'").fetchone()["c"]
        conn.close()
        assert "app/gamma.py" in r_del["deleted_files"] and gamma_syms == 0, "Expected deleted file symbols cascaded"

        return {
            "passed": True,
            "modify_and_add": r_mod_add,
            "rename": r_ren,
            "delete": r_del,
        }


def run_validation(
    repo_root: Path = REPO_ROOT,
    db_path: Path = DEFAULT_DB_PATH,
    data_dir: Path = DATA_DIR,
) -> Dict[str, Any]:
    conn = ensure_query_db(db_path=db_path, data_dir=data_dir)
    checks: List[Dict[str, Any]] = []

    # 1. Inventory Reconciliation
    git_tracked = {
        p.replace("\\", "/").strip()
        for p in subprocess.check_output(["git", "ls-files"], cwd=str(repo_root), text=True, encoding="utf-8").splitlines()
        if p.strip() and (repo_root / p).is_file()
    }
    db_tracked = {r["path"] for r in conn.execute("SELECT path FROM files WHERE git_state = 'tracked'")}
    missing_tracked = sorted(git_tracked - db_tracked)
    extra_tracked = sorted(db_tracked - git_tracked)
    checks.append({
        "check": "inventory_reconciliation",
        "passed": len(missing_tracked) == 0 and len(extra_tracked) == 0,
        "git_tracked_count": len(git_tracked),
        "indexed_tracked_count": len(db_tracked),
        "missing_tracked": missing_tracked[:10],
        "extra_tracked": extra_tracked[:10],
    })

    # 2. Parser Error Check
    parse_errs = conn.execute(
        "SELECT path, extraction_errors_json FROM files WHERE is_first_party_active = 1 AND index_status = 'parse_error'"
    ).fetchall()
    checks.append({
        "check": "zero_active_parser_errors",
        "passed": len(parse_errs) == 0,
        "parse_error_count": len(parse_errs),
        "errors": [dict(r) for r in parse_errs[:10]],
    })

    # 3. Independent AST Symbol & Line-Range Sampling (30 active Python files across packages)
    sample_files = [
        r["path"]
        for r in conn.execute(
            """
            SELECT path FROM files
            WHERE is_first_party_active = 1 AND language = 'python'
              AND (path LIKE 'app/%' OR path LIKE 'vps_agent/%' OR path LIKE 'qc_gpu_worker/%' OR path LIKE 'worker/%' OR path LIKE 'tests/%')
            ORDER BY size_bytes DESC
            LIMIT 30
            """
        )
    ]
    missing_syms: List[str] = []
    checked_defs = 0
    for sf in sample_files:
        tree = ast.parse((repo_root / sf).read_text(encoding="utf-8-sig", errors="replace"), filename=sf)
        db_defs = {
            (r["name"], r["start_line"])
            for r in conn.execute("SELECT name, start_line FROM symbols WHERE file = ?", (sf,))
        }
        for stmt in tree.body:
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                checked_defs += 1
                if (stmt.name, stmt.lineno) not in db_defs:
                    missing_syms.append(f"{sf}:{stmt.lineno}:{stmt.name}")
    checks.append({
        "check": "independent_ast_symbol_reconciliation",
        "passed": len(missing_syms) == 0 and checked_defs > 0,
        "sampled_files": len(sample_files),
        "verified_top_level_defs": checked_defs,
        "missing_defs": missing_syms[:10],
    })

    # 4. Independent Live FastAPI Route Table Reconciliation
    live_routes = _probe_live_fastapi_routes(repo_root)
    route_diffs: Dict[str, Any] = {}
    route_ok = True
    for app_id, live_list in live_routes.items():
        live_set: Set[Tuple[str, str]] = {(m, p) for m, p in live_list}
        static_set: Set[Tuple[str, str]] = {
            (r["method"], r["path"])
            for r in conn.execute("SELECT method, path FROM routes WHERE app_id = ?", (app_id,))
        }
        missing_in_static = sorted(live_set - static_set)
        extra_in_static = sorted(static_set - live_set)
        if missing_in_static or extra_in_static:
            route_ok = False
        route_diffs[app_id] = {
            "live_count": len(live_set),
            "static_count": len(static_set),
            "missing_in_static": missing_in_static,
            "extra_in_static": extra_in_static,
        }
    checks.append({
        "check": "fastapi_live_route_reconciliation",
        "passed": route_ok,
        "apps": route_diffs,
    })

    # 5. Referential & Line-Range Integrity
    bad_lines = conn.execute(
        """
        SELECT s.id, s.file, s.start_line, s.end_line, f.line_count
        FROM symbols s
        JOIN files f ON f.path = s.file
        WHERE s.start_line < 1 OR s.end_line < s.start_line OR (f.line_count > 0 AND s.end_line > f.line_count + 1)
        """
    ).fetchall()
    dangling_symbol_edges = conn.execute(
        """
        SELECT COUNT(*) AS c FROM edges e
        WHERE (e.source_kind = 'symbol' AND NOT EXISTS (SELECT 1 FROM symbols s WHERE s.id = e.source))
           OR (e.target_kind = 'symbol' AND NOT EXISTS (SELECT 1 FROM symbols s WHERE s.id = e.target))
        """
    ).fetchone()["c"]
    dangling_route_edges = conn.execute(
        """
        SELECT COUNT(*) AS c FROM edges e
        WHERE (e.source_kind = 'route' AND NOT EXISTS (SELECT 1 FROM routes r WHERE r.id = e.source))
           OR (e.target_kind = 'route' AND NOT EXISTS (SELECT 1 FROM routes r WHERE r.id = e.target))
        """
    ).fetchone()["c"]
    checks.append({
        "check": "graph_and_line_range_integrity",
        "passed": len(bad_lines) == 0 and dangling_symbol_edges == 0 and dangling_route_edges == 0,
        "invalid_line_ranges": len(bad_lines),
        "dangling_symbol_edges": dangling_symbol_edges,
        "dangling_route_edges": dangling_route_edges,
    })

    # 6. Coverage Ledger Integrity (indexing NEVER auto-promotes to L3+ logic review!)
    inflated_cov = conn.execute(
        "SELECT target_id, overall_level, logic_review_level, reviewer FROM audit_coverage WHERE reviewer LIKE 'cis_indexer%' AND (logic_review_level >= 3 OR overall_level >= 3)"
    ).fetchall()
    checks.append({
        "check": "audit_coverage_no_false_promotion",
        "passed": len(inflated_cov) == 0,
        "falsely_promoted_count": len(inflated_cov),
    })

    # 7. Representative Query Engine Smoke Suite
    qp = build_arg_parser()
    query_tests = [
        (["list-subsystems"], lambda res: len(res) >= 15),
        (["symbol", "ingest_uploaded_file"], lambda res: len(res) >= 1),
        (["callers", "get_db_connection"], lambda res: len(res) >= 20),
        (["route", "/work/create"], lambda res: len(res) >= 1 and res[0]["method"] == "POST"),
        (["trace-feature", "multiformat-file-ingestion-and-comparison"], lambda res: len(res.get("routes", [])) >= 3),
        (["table", "projects"], lambda res: res.get("name") == "projects" and len(res.get("columns", [])) >= 10),
        (["impact", "app/services/metrics.py"], lambda res: len(res.get("direct_dependent_files", [])) >= 1),
        (["history", "app/migrations.py"], lambda res: len(res) >= 5),
        (["audit-gaps", "--limit", "10"], lambda res: len(res) >= 1 and res[0]["gap_priority_score"] >= res[-1]["gap_priority_score"]),
        (["search", "radix kv slot cancellation"], lambda res: len(res) >= 1),
    ]
    q_failures: List[str] = []
    for argv, pred in query_tests:
        ns = qp.parse_args(argv)
        res = execute_query(conn, ns)
        if not pred(res):
            q_failures.append(" ".join(argv))
    checks.append({
        "check": "query_engine_smoke_suite",
        "passed": len(q_failures) == 0,
        "queries_tested": len(query_tests),
        "failed_queries": q_failures,
    })

    # 8. JSONL Export & Hydration Round-Trip Parity
    orig_counts = {table: conn.execute(f"SELECT COUNT(*) AS c FROM {table}").fetchone()["c"] for table, _, _ in JSONL_EXPORT_SPEC}
    with tempfile.TemporaryDirectory(prefix="cis_hydrate_test_") as tmp_h:
        hyd_db = Path(tmp_h) / "hydrated.sqlite"
        hyd_conn = hydrate_sqlite_from_jsonl(db_path=hyd_db, data_dir=data_dir)
        hyd_counts = {table: hyd_conn.execute(f"SELECT COUNT(*) AS c FROM {table}").fetchone()["c"] for table, _, _ in JSONL_EXPORT_SPEC}
        hyd_fts = hyd_conn.execute("SELECT COUNT(*) AS c FROM search_fts").fetchone()["c"]
        hyd_conn.close()
    mismatched_tables = {k: (orig_counts[k], hyd_counts[k]) for k in orig_counts if orig_counts[k] != hyd_counts[k]}
    checks.append({
        "check": "jsonl_sqlite_roundtrip_parity",
        "passed": len(mismatched_tables) == 0 and hyd_fts > 0,
        "tables_verified": len(orig_counts),
        "hydrated_fts_rows": hyd_fts,
        "mismatches": mismatched_tables,
    })

    conn.close()

    # 9. Incremental Refresh Lifecycle Verification
    inc_res = _test_incremental_lifecycle()
    checks.append({
        "check": "incremental_add_modify_rename_delete_and_stale_review",
        "passed": bool(inc_res["passed"]),
        "details": {
            "added": inc_res["modify_and_add"]["added_files"],
            "modified": inc_res["modify_and_add"]["modified_files"],
            "renamed": inc_res["rename"]["renamed_files"],
            "deleted": inc_res["delete"]["deleted_files"],
        },
    })

    # 10. Bounded Read-Only Skills & Capability Registry Integrity (Increment S1)
    skills_manifest = repo_root / "app" / "services" / "orchestration" / "skills" / "manifest.json"
    if skills_manifest.is_file():
        from app.services.orchestration.skill_registry import SkillRegistry

        reg_val = SkillRegistry.from_files(
            manifest_path=skills_manifest,
            capabilities_path=skills_manifest.parent / "capabilities.json",
            skills_root=skills_manifest.parent,
        ).validate_all_cards()
        checks.append({
            "check": "skills_registry_integrity_and_zero_authority",
            "passed": bool(reg_val["valid"]) and reg_val["verified_card_count"] >= 6,
            "details": reg_val,
        })

    all_passed = all(c["passed"] for c in checks)
    report = {
        "all_passed": all_passed,
        "checks_total": len(checks),
        "checks_passed": sum(1 for c in checks if c["passed"]),
        "checks": checks,
    }
    (data_dir / "validation_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate the Qwen Collective CIS index against live source and FastAPI routes.")
    args = parser.parse_args()
    rep = run_validation()
    print(json.dumps(rep, indent=2))
    if not rep["all_passed"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
