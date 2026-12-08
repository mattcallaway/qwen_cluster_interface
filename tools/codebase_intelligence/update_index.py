"""Incremental Refresh Engine for the Codebase Intelligence System (Section 18.1)."""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from tools.codebase_intelligence.analyzers.features import run_feature_atlas_builder
from tools.codebase_intelligence.analyzers.graph_and_reachability import run_reachability_analysis
from tools.codebase_intelligence.extractors.concurrency import run_concurrency_extraction
from tools.codebase_intelligence.extractors.config_env import run_config_extraction
from tools.codebase_intelligence.extractors.database_schema import run_database_extraction
from tools.codebase_intelligence.extractors.inventory import (
    BINARY_LANGUAGES,
    LANGUAGE_BY_EXT,
    STAGING_PREFIXES,
    classify_file_type,
    infer_subsystem,
    is_sensitive_path,
)
from tools.codebase_intelligence.extractors.js_template_ast import run_js_and_template_extraction
from tools.codebase_intelligence.extractors.python_ast import run_python_ast_extraction
from tools.codebase_intelligence.extractors.routes import run_route_extraction
from tools.codebase_intelligence.extractors.tests_index import run_tests_extraction
from tools.codebase_intelligence.schema import (
    DATA_DIR,
    DEFAULT_DB_PATH,
    REPO_ROOT,
    ensure_query_db,
    export_all_jsonl,
    rebuild_fts,
)


def _scan_active_disk_files(repo_root: Path) -> Dict[str, Tuple[Optional[str], int, int, str]]:
    """Return {rel_path: (sha256_or_none, size_bytes, line_count, git_state)} for all tracked + untracked non-ignored files."""
    tracked = set(
        subprocess.check_output(["git", "ls-files"], cwd=str(repo_root), text=True, encoding="utf-8").splitlines()
    )
    untracked = set(
        subprocess.check_output(["git", "ls-files", "--others", "--exclude-standard"], cwd=str(repo_root), text=True, encoding="utf-8").splitlines()
    )
    disk: Dict[str, Tuple[Optional[str], int, int, str]] = {}
    for gstate, pset in (("tracked", tracked), ("untracked", untracked)):
        for raw_p in pset:
            rel = raw_p.replace("\\", "/").strip()
            if not rel or "/__pycache__/" in rel or rel.endswith(".pyc"):
                continue
            abs_p = repo_root / rel
            if not abs_p.is_file():
                continue
            ext = abs_p.suffix.lower()
            lang = LANGUAGE_BY_EXT.get(ext, "unknown")
            size_b = abs_p.stat().st_size
            if is_sensitive_path(rel) or rel.startswith(STAGING_PREFIXES):
                disk[rel] = (None, size_b, 0, gstate)
            elif lang in BINARY_LANGUAGES:
                h = hashlib.sha256(abs_p.read_bytes()).hexdigest() if size_b <= 25 * 1024 * 1024 else None
                disk[rel] = (h, size_b, 0, gstate)
            else:
                raw = abs_p.read_bytes()
                h = hashlib.sha256(raw).hexdigest()
                txt = raw.decode("utf-8", errors="replace")
                lc = txt.count("\n") + (1 if txt and not txt.endswith("\n") else 0)
                disk[rel] = (h, size_b, lc, gstate)
    return disk


def incremental_update(
    repo_root: Path = REPO_ROOT,
    db_path: Path = DEFAULT_DB_PATH,
    data_dir: Path = DATA_DIR,
    export_jsonl: bool = True,
) -> Dict[str, Any]:
    """Incrementally re-index added, modified, renamed, and deleted files while preserving & stale-marking audit reviews."""
    t0 = time.perf_counter()
    conn = ensure_query_db(db_path=db_path, data_dir=data_dir)
    disk = _scan_active_disk_files(repo_root)

    indexed_rows = conn.execute(
        "SELECT path, content_hash, git_state FROM files WHERE git_state IN ('tracked', 'untracked')"
    ).fetchall()
    old_hashes: Dict[str, Optional[str]] = {r["path"]: r["content_hash"] for r in indexed_rows}
    old_states: Dict[str, str] = {r["path"]: r["git_state"] for r in indexed_rows}

    old_paths = set(old_hashes.keys())
    new_paths = set(disk.keys())

    raw_deleted = sorted(old_paths - new_paths)
    raw_added = sorted(new_paths - old_paths)
    common = sorted(old_paths & new_paths)
    modified = [p for p in common if disk[p][0] != old_hashes[p]]
    state_changed = [p for p in common if p not in modified and disk[p][3] != old_states[p]]

    # Detect file renames by matching deleted content_hash -> added content_hash
    deleted_by_hash: Dict[str, List[str]] = {}
    for dp in raw_deleted:
        dh = old_hashes.get(dp)
        if dh:
            deleted_by_hash.setdefault(dh, []).append(dp)

    renames: List[Tuple[str, str]] = []
    added: List[str] = []
    matched_deleted: Set[str] = set()
    for ap in raw_added:
        ah = disk[ap][0]
        if ah and ah in deleted_by_hash and deleted_by_hash[ah]:
            old_p = deleted_by_hash[ah].pop(0)
            matched_deleted.add(old_p)
            renames.append((old_p, ap))
        else:
            added.append(ap)
    deleted = [dp for dp in raw_deleted if dp not in matched_deleted]

    # 1. Remove deleted & old-renamed file records (ON DELETE CASCADE removes their symbols/imports/routes/tests)
    for dp in deleted + [old_p for old_p, _ in renames]:
        conn.execute("DELETE FROM files WHERE path = ?", (dp,))
        conn.execute("DELETE FROM edges WHERE evidence_file = ? OR source = ? OR target = ?", (dp, f"file:{dp}", f"file:{dp}"))
        conn.execute("DELETE FROM unresolved_references WHERE source_file = ?", (dp,))
        conn.execute("DELETE FROM data_access WHERE file = ?", (dp,))
        conn.execute("DELETE FROM ui_interactions WHERE template_file = ?", (dp,))
        conn.execute("DELETE FROM concurrency_primitives WHERE file = ?", (dp,))

    # Handle audit_coverage records on deleted/renamed/modified files!
    for dp in deleted:
        conn.execute("DELETE FROM audit_coverage WHERE target_id = ?", (f"file:{dp}",))
    for old_p, new_p in renames:
        conn.execute(
            "UPDATE audit_coverage SET target_id = ?, target_path = ?, subsystem = ? WHERE target_id = ?",
            (f"file:{new_p}", new_p, infer_subsystem(new_p), f"file:{old_p}"),
        )
    for mp in modified:
        # Preserve original reviewed_commit & logic_review_level, but mark stale (`is_stale = 1`) rather than pretending current!
        conn.execute(
            "UPDATE audit_coverage SET is_stale = 1 WHERE target_id = ? AND logic_review_level >= 3",
            (f"file:{mp}",),
        )

    # 2. Insert or update `files` rows for added, renamed, modified, and git-state-transitioned files
    changed_all = added + [new_p for _, new_p in renames] + modified + state_changed
    for rel in changed_all:
        chash, size_b, line_cnt, gstate = disk[rel]
        ext = Path(rel).suffix.lower()
        lang = LANGUAGE_BY_EXT.get(ext, "unknown")
        subsys = infer_subsystem(rel)
        ftype = classify_file_type(rel, lang)
        sens = is_sensitive_path(rel)
        tracked_int = 1 if gstate == "tracked" else 0
        is_active = 1 if (
            (tracked_int == 1 and subsys not in ("staging_snapshots", "scratch_historical"))
            or rel.startswith(("app/", "vps_agent/", "qc_gpu_worker/", "worker/", "tests/", "tools/codebase_intelligence/"))
        ) else 0
        idx_st = "skipped_sensitive" if sens else ("skipped_staging_copy" if rel.startswith(STAGING_PREFIXES) else ("skipped_binary" if lang in BINARY_LANGUAGES else "complete"))
        conn.execute(
            """
            INSERT INTO files (
                path, language, subsystem, file_type, git_state, tracked,
                untracked_category, is_first_party_active, is_sensitive,
                content_hash, size_bytes, line_count, index_status, extraction_method
            ) VALUES (?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, ?, ?, 'incremental_refresh')
            ON CONFLICT(path) DO UPDATE SET
                language = excluded.language,
                subsystem = excluded.subsystem,
                file_type = excluded.file_type,
                git_state = excluded.git_state,
                tracked = excluded.tracked,
                is_first_party_active = excluded.is_first_party_active,
                content_hash = excluded.content_hash,
                size_bytes = excluded.size_bytes,
                line_count = excluded.line_count,
                index_status = excluded.index_status
            """,
            (rel, lang, subsys, ftype, gstate, tracked_int, is_active, 1 if sens else 0, chash, size_b, line_cnt, idx_st),
        )
        # Ensure new active non-test files have at least an L1 structural coverage row
        if is_active and not rel.startswith(("tests/", "docs/")):
            conn.execute(
                """
                INSERT OR IGNORE INTO audit_coverage (
                    target_id, target_kind, target_path, subsystem,
                    overall_level, structural_level, static_diag_level, logic_review_level,
                    review_method, reviewer, reviewed_at, reviewed_commit, is_stale, gap_priority_score, gap_reasons_json
                ) VALUES (?, 'file', ?, ?, 1, 1, 0, 0, 'incremental_ast_index', 'cis_indexer_v1', ?, 'working_tree', 0, 25.0, '["+25: Newly added/renamed file awaiting logic review"]')
                """,
                (f"file:{rel}", rel, subsys, datetime.now(timezone.utc).isoformat()),
            )
    conn.commit()

    # 3. Selective re-extraction only when source/template/route/schema/test files actually changed
    changed_py = [p for p in changed_all if p.endswith(".py")]
    changed_js_tpl = [p for p in changed_all if p.endswith((".js", ".cjs", ".mjs", ".html"))]
    any_deleted_code = any(p.endswith((".py", ".js", ".html")) for p in deleted + [o for o, _ in renames])

    if changed_py:
        run_python_ast_extraction(conn, repo_root, target_paths=changed_py)
    if changed_js_tpl:
        run_js_and_template_extraction(conn, repo_root, target_paths=changed_js_tpl)

    if changed_py or changed_js_tpl or any_deleted_code:
        if any(p.startswith("app/routes/") or p in ("app/main.py", "qc_gpu_worker/daemon.py", "worker/vps_worker.py") or p.endswith((".html", ".js")) for p in changed_all + deleted + [o for o, _ in renames]):
            run_route_extraction(conn, repo_root)
        if any(p.endswith(".py") and not p.startswith("tests/") for p in changed_all + deleted):
            run_database_extraction(conn, repo_root)
            run_config_extraction(conn, repo_root)
            run_concurrency_extraction(conn, repo_root)
        if any(p.startswith("tests/") for p in changed_all + deleted + [o for o, _ in renames]):
            run_tests_extraction(conn, repo_root)
        run_feature_atlas_builder(conn)
        run_reachability_analysis(conn)
        rebuild_fts(conn)

    try:
        sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=str(repo_root), text=True).strip()
    except Exception:
        sha = "unknown"
    conn.executemany(
        "INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)",
        [
            ("indexed_commit", sha),
            ("last_incremental_refresh_at", datetime.now(timezone.utc).isoformat()),
        ],
    )
    conn.commit()

    if export_jsonl and (changed_all or deleted or renames):
        export_all_jsonl(conn, data_dir=data_dir)

    stale_reviews = conn.execute("SELECT COUNT(*) AS c FROM audit_coverage WHERE is_stale = 1").fetchone()["c"]
    conn.close()
    return {
        "added_files": added,
        "modified_files": modified,
        "renamed_files": [{"from": o, "to": n} for o, n in renames],
        "deleted_files": deleted,
        "stale_audit_reviews_flagged": stale_reviews,
        "elapsed_seconds": round(time.perf_counter() - t0, 2),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Incrementally update the Qwen Collective CIS index.")
    parser.add_argument("--no-export", action="store_true", help="Skip JSONL re-export.")
    args = parser.parse_args()
    res = incremental_update(export_jsonl=not args.no_export)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
