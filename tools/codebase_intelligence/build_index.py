"""Master deterministic builder for the Qwen Collective Codebase Intelligence System (CIS)."""
from __future__ import annotations

import argparse
import json
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

from tools.codebase_intelligence.analyzers.audit_coverage import run_audit_coverage_builder
from tools.codebase_intelligence.analyzers.features import run_feature_atlas_builder
from tools.codebase_intelligence.analyzers.graph_and_reachability import run_reachability_analysis
from tools.codebase_intelligence.extractors.audit_importer import run_audit_import
from tools.codebase_intelligence.extractors.concurrency import run_concurrency_extraction
from tools.codebase_intelligence.extractors.config_env import run_config_extraction
from tools.codebase_intelligence.extractors.database_schema import run_database_extraction
from tools.codebase_intelligence.extractors.git_history import run_git_history_extraction
from tools.codebase_intelligence.extractors.inventory import run_inventory_extraction
from tools.codebase_intelligence.extractors.js_template_ast import run_js_and_template_extraction
from tools.codebase_intelligence.extractors.python_ast import run_python_ast_extraction
from tools.codebase_intelligence.extractors.routes import run_route_extraction
from tools.codebase_intelligence.extractors.tests_index import run_tests_extraction
from tools.codebase_intelligence.progress import ProgressLedger
from tools.codebase_intelligence.schema import (
    DATA_DIR,
    DEFAULT_DB_PATH,
    REPO_ROOT,
    connect_db,
    export_all_jsonl,
    init_schema,
    rebuild_fts,
)


def _git_info(repo_root: Path) -> Tuple[str, str]:
    try:
        sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=str(repo_root), text=True).strip()
    except Exception:
        sha = "unknown"
    try:
        branch = subprocess.check_output(["git", "branch", "--show-current"], cwd=str(repo_root), text=True).strip() or "detached"
    except Exception:
        branch = "unknown"
    return sha, branch


from typing import Tuple


def build_full_index(
    repo_root: Path = REPO_ROOT,
    db_path: Path = DEFAULT_DB_PATH,
    data_dir: Path = DATA_DIR,
    resume: bool = False,
    export_jsonl: bool = True,
) -> Dict[str, Any]:
    t0 = time.perf_counter()
    sha, branch = _git_info(repo_root)
    use_global_ledger = (repo_root.resolve() == REPO_ROOT.resolve())
    ledger = ProgressLedger(sha, branch) if use_global_ledger else None

    if not resume and db_path.is_file():
        db_path.unlink()
        for suf in ("-wal", "-shm"):
            wp = Path(str(db_path) + suf)
            if wp.exists():
                wp.unlink()

    conn = connect_db(db_path)
    init_schema(conn)
    now_iso = datetime.now(timezone.utc).isoformat()
    conn.executemany(
        "INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)",
        [
            ("indexed_commit", sha),
            ("indexed_branch", branch),
            ("indexed_at", now_iso),
            ("repo_root_name", repo_root.name),
        ],
    )
    conn.commit()

    summary: Dict[str, Any] = {"commit": sha, "branch": branch, "batches": {}}

    def _run_batch(bid: str, fn) -> Dict[str, Any]:
        if resume and ledger and ledger.is_completed(bid):
            return ledger.state["batches"][bid]["metrics"]
        m = fn()
        if ledger:
            ledger.mark(bid, "completed", m)
        summary["batches"][bid] = m
        return m

    _run_batch("batch_1", lambda: run_inventory_extraction(conn, repo_root))
    _run_batch(
        "batch_2",
        lambda: {
            **run_python_ast_extraction(conn, repo_root),
            **run_js_and_template_extraction(conn, repo_root),
        },
    )
    _run_batch("batch_3", lambda: run_route_extraction(conn, repo_root))
    _run_batch(
        "batch_4",
        lambda: {
            **run_database_extraction(conn, repo_root),
            **run_config_extraction(conn, repo_root),
            **run_tests_extraction(conn, repo_root),
        },
    )
    # Run Batch 6 history + audit import before Batch 5 feature linker & Batch 7 coverage ledger so both link full history & prior findings!
    _run_batch(
        "batch_6",
        lambda: {
            **run_git_history_extraction(conn, repo_root),
            **run_audit_import(conn, repo_root),
        },
    )
    _run_batch(
        "batch_5",
        lambda: {
            **run_concurrency_extraction(conn, repo_root),
            **run_feature_atlas_builder(conn),
        },
    )
    _run_batch(
        "batch_7",
        lambda: {
            **run_reachability_analysis(conn),
            **run_audit_coverage_builder(conn, repo_root, sha),
            "fts_documents": rebuild_fts(conn),
        },
    )

    if export_jsonl:
        export_counts = export_all_jsonl(conn, data_dir=data_dir)
        summary["exported_tables"] = export_counts

    elapsed = round(time.perf_counter() - t0, 2)
    conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('last_build_seconds', ?)", (str(elapsed),))
    conn.commit()
    conn.close()
    summary["elapsed_seconds"] = elapsed
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the Qwen Collective Codebase Intelligence System (CIS) index.")
    parser.add_argument("--resume", action="store_true", help="Resume from completed batch checkpoints for the current HEAD.")
    parser.add_argument("--no-export", action="store_true", help="Skip JSONL export.")
    args = parser.parse_args()
    res = build_full_index(resume=args.resume, export_jsonl=not args.no_export)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
