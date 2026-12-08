"""Safe, Auditable SQLite Runaway-Loop Compaction & Backup Utility.

Default mode is strictly read-only (`--dry-run`). When `--execute` is passed:
  1. Creates a consistent transaction-safe backup via `sqlite3.Connection.backup` and verifies
     `PRAGMA integrity_check == 'ok'` on the backup before mutating anything.
  2. Preserves all rows belonging to every other run, plus the head and tail checkpoints,
     source-reuse rows, and orchestration events of the target runaway run.
  3. Within a single `BEGIN IMMEDIATE` transaction, temporarily drops and immediately restores
     the exact `trg_orch_events_no_delete` trigger DDL from `sqlite_master` so `orchestration_events`
     remains append-only immediately upon commit, and records an immutable
     `operator_compaction_summary` audit event.
  4. Executes `PRAGMA wal_checkpoint(TRUNCATE)` and `VACUUM` (or reports if another process holds
     a shared read lock preventing in-place shrink) and verifies `PRAGMA integrity_check == 'ok'`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def inspect_runaway_bloat(
    db_path: Path,
    run_id: str,
    keep_head_events: int = 25,
    keep_tail_events: int = 25,
    keep_head_checkpoints: int = 2,
    keep_tail_checkpoints: int = 2,
    keep_source_reuses: int = 10,
) -> Dict[str, Any]:
    conn = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        run_row = conn.execute(
            "SELECT id, project_id, state, block_reason FROM orchestration_runs WHERE id = ?",
            (run_id,),
        ).fetchone()
        if not run_row:
            raise ValueError(f"Run '{run_id}' not found in {db_path}")

        ev_total = conn.execute("SELECT COUNT(*) FROM orchestration_events WHERE run_id = ?", (run_id,)).fetchone()[0]
        ev_other = conn.execute("SELECT COUNT(*) FROM orchestration_events WHERE COALESCE(run_id, '') <> ?", (run_id,)).fetchone()[0]

        chk_total = conn.execute("SELECT COUNT(*) FROM stage_research_checkpoints WHERE run_id = ?", (run_id,)).fetchone()[0]
        chk_other = conn.execute("SELECT COUNT(*) FROM stage_research_checkpoints WHERE COALESCE(run_id, '') <> ?", (run_id,)).fetchone()[0]

        reuse_total = conn.execute("SELECT COUNT(*) FROM research_source_reuses WHERE orchestration_run_id = ?", (run_id,)).fetchone()[0]
        reuse_other = conn.execute("SELECT COUNT(*) FROM research_source_reuses WHERE COALESCE(orchestration_run_id, '') <> ?", (run_id,)).fetchone()[0]

        ev_keep = min(ev_total, keep_head_events + keep_tail_events)
        chk_keep = min(chk_total, keep_head_checkpoints + keep_tail_checkpoints)
        reuse_keep = min(reuse_total, keep_source_reuses)

        return {
            "db_path": str(db_path),
            "db_size_bytes_before": db_path.stat().st_size,
            "db_size_mb_before": round(db_path.stat().st_size / (1024 * 1024), 2),
            "run_id": run_id,
            "project_id": run_row["project_id"],
            "run_state": run_row["state"],
            "orchestration_events": {
                "target_run_total": ev_total,
                "target_run_keep": ev_keep,
                "target_run_prune": max(0, ev_total - ev_keep),
                "other_runs_preserved": ev_other,
            },
            "stage_research_checkpoints": {
                "target_run_total": chk_total,
                "target_run_keep": chk_keep,
                "target_run_prune": max(0, chk_total - chk_keep),
                "other_runs_preserved": chk_other,
            },
            "research_source_reuses": {
                "target_run_total": reuse_total,
                "target_run_keep": reuse_keep,
                "target_run_prune": max(0, reuse_total - reuse_keep),
                "other_runs_preserved": reuse_other,
            },
        }
    finally:
        conn.close()


def execute_compaction(
    db_path: Path,
    run_id: str,
    backup_dir: Optional[Path] = None,
    keep_head_events: int = 25,
    keep_tail_events: int = 25,
    keep_head_checkpoints: int = 2,
    keep_tail_checkpoints: int = 2,
    keep_source_reuses: int = 10,
    skip_backup: bool = False,
) -> Dict[str, Any]:
    plan = inspect_runaway_bloat(
        db_path,
        run_id,
        keep_head_events=keep_head_events,
        keep_tail_events=keep_tail_events,
        keep_head_checkpoints=keep_head_checkpoints,
        keep_tail_checkpoints=keep_tail_checkpoints,
        keep_source_reuses=keep_source_reuses,
    )
    if plan["run_state"] in ("ANALYZING", "PLANNING", "READY", "RUNNING", "EVALUATING", "REPLANNING"):
        raise RuntimeError(
            f"Refusing to compact active run '{run_id}' while in state '{plan['run_state']}'. "
            f"Transition run to BLOCKED/PAUSED/CANCELLED first."
        )

    backup_path_str: Optional[str] = None
    if not skip_backup:
        bdir = backup_dir or (db_path.parent.parent / "backups")
        bdir.mkdir(parents=True, exist_ok=True)
        ts = time.strftime("%Y%m%d_%H%M%S")
        bpath = bdir / f"qwen_collective_pre_compaction_{ts}.db"
        if bpath.exists():
            bpath.unlink()
        # Use single-shot sqlite3.backup(pages=-1) (matching app/services/backup.py) so external
        # writers cannot reset the backup cursor mid-copy, with VACUUM INTO fallback.
        src = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True, timeout=60.0)
        try:
            try:
                dst = sqlite3.connect(str(bpath))
                try:
                    src.backup(dst)
                finally:
                    dst.close()
            except Exception:
                if bpath.exists():
                    bpath.unlink()
                escaped_bpath = str(bpath).replace("'", "''")
                src.execute(f"VACUUM INTO '{escaped_bpath}'")
        finally:
            src.close()
        chk = sqlite3.connect(str(bpath))
        try:
            res = chk.execute("PRAGMA integrity_check").fetchone()[0]
            if res != "ok":
                raise RuntimeError(f"Pre-compaction backup failed integrity_check: {res}")
        finally:
            chk.close()
        backup_path_str = str(bpath)

    conn = sqlite3.connect(str(db_path), timeout=60.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("BEGIN IMMEDIATE")
        try:
            trig_row = conn.execute(
                "SELECT sql FROM sqlite_master WHERE type='trigger' AND tbl_name='orchestration_events' AND name='trg_orch_events_no_delete'"
            ).fetchone()
            trig_sql = trig_row["sql"] if trig_row else None

            # 1. Determine keep sets for checkpoints, source reuses, and events
            chk_keep_ids = [
                r[0]
                for r in conn.execute(
                    """SELECT id FROM (
                         SELECT id FROM stage_research_checkpoints WHERE run_id = ? ORDER BY rowid ASC LIMIT ?
                       ) UNION SELECT id FROM (
                         SELECT id FROM stage_research_checkpoints WHERE run_id = ? ORDER BY rowid DESC LIMIT ?
                       )""",
                    (run_id, keep_head_checkpoints, run_id, keep_tail_checkpoints),
                ).fetchall()
            ]
            reuse_keep_rowids = [
                r[0]
                for r in conn.execute(
                    "SELECT rowid FROM research_source_reuses WHERE orchestration_run_id = ? ORDER BY rowid ASC LIMIT ?",
                    (run_id, keep_source_reuses),
                ).fetchall()
            ]
            ev_keep_ids = [
                r[0]
                for r in conn.execute(
                    """SELECT id FROM (
                         SELECT id FROM orchestration_events WHERE run_id = ? ORDER BY id ASC LIMIT ?
                       ) UNION SELECT id FROM (
                         SELECT id FROM orchestration_events WHERE run_id = ? ORDER BY id DESC LIMIT ?
                       )""",
                    (run_id, keep_head_events, run_id, keep_tail_events),
                ).fetchall()
            ]

            # 2. Prune duplicate research_source_reuses for run_id
            if reuse_keep_rowids:
                ph = ",".join("?" * len(reuse_keep_rowids))
                cur_r = conn.execute(
                    f"DELETE FROM research_source_reuses WHERE orchestration_run_id = ? AND rowid NOT IN ({ph})",
                    [run_id, *reuse_keep_rowids],
                )
            else:
                cur_r = conn.execute("DELETE FROM research_source_reuses WHERE orchestration_run_id = ?", (run_id,))
            deleted_reuses = cur_r.rowcount

            # 3. Prune duplicate stage_research_checkpoints for run_id
            if chk_keep_ids:
                ph = ",".join("?" * len(chk_keep_ids))
                cur_c = conn.execute(
                    f"DELETE FROM stage_research_checkpoints WHERE run_id = ? AND id NOT IN ({ph})",
                    [run_id, *chk_keep_ids],
                )
            else:
                cur_c = conn.execute("DELETE FROM stage_research_checkpoints WHERE run_id = ?", (run_id,))
            deleted_checkpoints = cur_c.rowcount

            # 4. Compact duplicate orchestration_events under scoped trigger suspension + immediate restore
            if trig_sql:
                conn.execute("DROP TRIGGER trg_orch_events_no_delete")

            if ev_keep_ids:
                ph = ",".join("?" * len(ev_keep_ids))
                cur_e = conn.execute(
                    f"DELETE FROM orchestration_events WHERE run_id = ? AND id NOT IN ({ph})",
                    [run_id, *ev_keep_ids],
                )
            else:
                cur_e = conn.execute("DELETE FROM orchestration_events WHERE run_id = ?", (run_id,))
            deleted_events = cur_e.rowcount

            if trig_sql:
                conn.execute(trig_sql)

            # Verify append-only delete protection is immediately back in force
            if trig_sql:
                still_there = conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='trigger' AND name='trg_orch_events_no_delete'"
                ).fetchone()
                if not still_there:
                    raise RuntimeError("CRITICAL: Failed to restore trg_orch_events_no_delete; rolling back!")

            summary_detail = {
                "compacted_run_id": run_id,
                "deleted_orchestration_events": deleted_events,
                "deleted_stage_research_checkpoints": deleted_checkpoints,
                "deleted_research_source_reuses": deleted_reuses,
                "preserved_head_tail_events": len(ev_keep_ids),
                "preserved_checkpoints": len(chk_keep_ids),
                "preserved_source_reuses": len(reuse_keep_rowids),
                "backup_path": backup_path_str,
            }
            digest = hashlib.sha256(json.dumps(summary_detail, sort_keys=True).encode("utf-8")).hexdigest()[:16]
            conn.execute(
                """INSERT INTO orchestration_events (
                       run_id, project_id, ts, event_type, previous_state, new_state, actor, reason, detail_json
                   ) VALUES (?, ?, ?, 'operator_compaction_summary', ?, ?, 'operator-compaction', ?, ?)""",
                (
                    run_id,
                    plan["project_id"],
                    _now_iso(),
                    plan["run_state"],
                    plan["run_state"],
                    f"Compacted runaway loop rows (events={deleted_events}, checkpoints={deleted_checkpoints}, reuses={deleted_reuses}; digest={digest})",
                    json.dumps(summary_detail, sort_keys=True),
                ),
            )
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise

        vacuum_status = "completed"
        try:
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            conn.execute("VACUUM")
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        except Exception as vac_err:
            vacuum_status = f"deferred_open_readers ({vac_err})"

        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            raise RuntimeError(f"Post-compaction integrity_check failed: {integrity}")
    finally:
        conn.close()

    size_after = db_path.stat().st_size
    return {
        **plan,
        "executed": True,
        "backup_path": backup_path_str,
        "deleted_counts": {
            "orchestration_events": deleted_events,
            "stage_research_checkpoints": deleted_checkpoints,
            "research_source_reuses": deleted_reuses,
        },
        "vacuum_status": vacuum_status,
        "integrity_check": integrity,
        "db_size_bytes_after": size_after,
        "db_size_mb_after": round(size_after / (1024 * 1024), 2),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Inspect or compact runaway orchestration loop bloat in SQLite.")
    ap.add_argument("--db", type=Path, required=True, help="Path to qwen_collective.db")
    ap.add_argument("--run-id", type=str, default="run-a6f628f88c7e", help="Target runaway run_id")
    ap.add_argument("--backup-dir", type=Path, default=None, help="Directory for pre-compaction backup")
    ap.add_argument("--skip-backup", action="store_true", help="Skip backup only if caller already verified one")
    ap.add_argument("--execute", action="store_true", help="Execute compaction (default is read-only dry-run)")
    args = ap.parse_args()

    if not args.execute:
        report = inspect_runaway_bloat(args.db, args.run_id)
        report["executed"] = False
        print(json.dumps(report, indent=2))
        return 0

    report = execute_compaction(
        args.db,
        args.run_id,
        backup_dir=args.backup_dir,
        skip_backup=args.skip_backup,
    )
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
