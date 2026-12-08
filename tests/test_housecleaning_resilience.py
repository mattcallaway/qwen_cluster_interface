"""Regression & Resilience Suite for House-Cleaning Fixes (v1.1.0).

Covers the 5 system failures identified in the 43-day `run-a6f628f88c7e` post-mortem:
  1. Malformed string-list `plan["deliverables"]` cleanly blocks (`MALFORMED_PLAN_DELIVERABLE_SPEC`)
     without throwing `TypeError` or writing duplicate checkpoints.
  2. Unhandled exceptions inside `tick()` trip `ENGINE_TICK_CIRCUIT_BREAKER` after
     `MAX_CONSECUTIVE_TICK_ERRORS` (3), transitioning the run to `BLOCKED` and emitting
     an Observatory critical alert so `tick_all()` stops polling it.
  3. `execute_research_checkpoint` is idempotent per `(project_id, run_id, stage_phase, stage_id)`
     unless `force=True` or a newer approved plan revision exists.
  4. `collect_controller_telemetry()` measures `db_size_mb`, `db_wal_size_mb`, and
     `engine_errors_5m`, and Observatory fires `orchestrator_error_storm` / `controller_db_bloat_warning`.
  5. `vps_agent.__main__.run_daemon` backs off past 60s on sustained auth/registration failures.
  6. `scripts/compact_runaway_bloat.py` safely backs up, compacts duplicate runaway rows while
     preserving all other runs and restoring `trg_orch_events_no_delete`, and shrinks the DB via `VACUUM`.
"""
from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path
from unittest.mock import patch

import pytest

from app.database import db_transaction, get_db_connection
from app.services.observatory import alerting, collector, storage as obs_storage
from app.services.orchestration import engine
from app.services.orchestration.common import jdump, new_id, now_iso
from app.services.orchestration.research_checkpoint import execute_research_checkpoint
from scripts.compact_runaway_bloat import execute_compaction, inspect_runaway_bloat
from vps_agent.__main__ import run_daemon
from vps_agent.config import AgentConfig


def _seed_test_project_and_run(state: str = "EVALUATING", deliverables_spec=None) -> tuple[str, str]:
    out = engine.create_project_with_run(
        "Resilience " + new_id("t")[-8:],
        "tester",
        {"objective": "Verify post-mortem resilience safeguards"},
        2,
    )
    pid = out["project"]["id"]
    rid = out["run"]["id"]
    now = now_iso()
    plan_payload = {
        "plan": "Test Plan Revision",
        "tasks": ["task_1"],
        "deliverables": deliverables_spec if deliverables_spec is not None else ["String Deliverable Entry (v2)"],
    }
    with db_transaction() as c:
        c.execute("UPDATE orchestration_runs SET state=?, updated_at=? WHERE id=?", (state, now, rid))
        cols = {r[1] for r in c.execute("PRAGMA table_info(orchestration_plan_revisions)").fetchall()}
        rev_cols = ["id", "run_id", "revision_number", "status", "plan_json", "created_at"]
        rev_vals = [new_id("rev"), rid, 1, "approved", jdump(plan_payload), now]
        for opt_col, opt_val in [
            ("source", "manual_edit"),
            ("created_by", "tester"),
            ("author", "tester"),
            ("rationale", "test"),
        ]:
            if opt_col in cols:
                rev_cols.append(opt_col)
                rev_vals.append(opt_val)
        c.execute(
            f"INSERT INTO orchestration_plan_revisions ({','.join(rev_cols)}) VALUES ({','.join('?' * len(rev_cols))})",
            rev_vals,
        )
    return pid, rid


def test_malformed_string_deliverable_plan_blocks_cleanly_without_looping():
    """Exact reproduction of run-a6f628f88c7e Revision 2 string deliverables list."""
    pid, rid = _seed_test_project_and_run(
        state="EVALUATING",
        deliverables_spec=["Verified Funding Opportunities Inventory (v2)", "Strategic Funding Priorities Brief (v2)"],
    )

    engine.tick_all()

    run_after = engine.get_run(rid)
    assert run_after["state"] == "BLOCKED"
    assert "MALFORMED_PLAN_DELIVERABLE_SPEC" in jdump(run_after) or "malformed" in (run_after.get("block_reason") or "").lower()

    conn = get_db_connection()
    try:
        err_cnt = conn.execute(
            "SELECT COUNT(*) FROM orchestration_events WHERE run_id=? AND event_type='engine_error'",
            (rid,),
        ).fetchone()[0]
        chk_cnt = conn.execute(
            "SELECT COUNT(*) FROM stage_research_checkpoints WHERE run_id=?",
            (rid,),
        ).fetchone()[0]
    finally:
        conn.close()

    assert err_cnt == 0, "Malformed plan deliverables must transition to BLOCKED cleanly, not throw unhandled TypeError"
    assert chk_cnt == 0, "Malformed plan precheck must fail before creating evaluation research checkpoints"


def test_tick_all_circuit_breaker_halts_crashing_run_after_three_failures():
    """Verify deterministic unhandled exceptions inside tick() halt at MAX_CONSECUTIVE_TICK_ERRORS."""
    _, rid = _seed_test_project_and_run(state="RUNNING", deliverables_spec=[])

    with patch("app.services.orchestration.engine.tick", side_effect=RuntimeError("synthetic_deterministic_bug")):
        for _ in range(6):
            engine.tick_all()

    run_after = engine.get_run(rid)
    assert run_after["state"] == "BLOCKED"
    assert "ENGINE_TICK_CIRCUIT_BREAKER" in (run_after.get("block_reason") or "")

    conn = get_db_connection()
    try:
        err_cnt = conn.execute(
            "SELECT COUNT(*) FROM orchestration_events WHERE run_id=? AND event_type='engine_error'",
            (rid,),
        ).fetchone()[0]
        cb_cnt = conn.execute(
            "SELECT COUNT(*) FROM orchestration_events WHERE run_id=? AND event_type='run_blocked_circuit_breaker'",
            (rid,),
        ).fetchone()[0]
    finally:
        conn.close()

    assert err_cnt == engine.MAX_CONSECUTIVE_TICK_ERRORS
    assert cb_cnt == 1


def test_research_checkpoint_idempotency_across_repeated_ticks():
    """Repeated evaluation checkpoints for the same run/phase must reuse existing record with 0 new DB rows."""
    pid, rid = _seed_test_project_and_run(state="EVALUATING", deliverables_spec=[])

    first = execute_research_checkpoint(
        project_id=pid,
        run_id=rid,
        stage_phase="evaluation",
        stage_name="Deliverables Evaluation Checkpoint",
        objective="Test checkpoint idempotency",
    )
    assert not first.get("reused_existing_checkpoint")

    conn = get_db_connection()
    try:
        ev_after_first = conn.execute("SELECT COUNT(*) FROM orchestration_events WHERE run_id=?", (rid,)).fetchone()[0]
    finally:
        conn.close()

    second = execute_research_checkpoint(
        project_id=pid,
        run_id=rid,
        stage_phase="evaluation",
        stage_name="Deliverables Evaluation Checkpoint",
        objective="Test checkpoint idempotency",
    )
    assert second["id"] == first["id"]
    assert second.get("reused_existing_checkpoint") is True

    conn = get_db_connection()
    try:
        chk_total = conn.execute("SELECT COUNT(*) FROM stage_research_checkpoints WHERE run_id=?", (rid,)).fetchone()[0]
        ev_after_second = conn.execute("SELECT COUNT(*) FROM orchestration_events WHERE run_id=?", (rid,)).fetchone()[0]
    finally:
        conn.close()

    assert chk_total == 1
    assert ev_after_second == ev_after_first, "Idempotent checkpoint reuse must emit zero new orchestration_events"

    forced = execute_research_checkpoint(
        project_id=pid,
        run_id=rid,
        stage_phase="evaluation",
        stage_name="Deliverables Evaluation Checkpoint",
        objective="Test checkpoint idempotency",
        force=True,
    )
    assert forced["id"] != first["id"]


def test_observatory_db_size_and_error_storm_telemetry_alerts():
    """Observatory must collect db_size_mb / engine_errors_5m and fire error-storm alerts."""
    obs_storage.seed_default_alert_rules()
    rules = {r["name"]: r for r in obs_storage.get_all_alert_rules()}
    assert "controller_db_bloat_warning" in rules
    assert "controller_db_bloat_critical" in rules
    assert "orchestrator_error_storm" in rules

    sample = collector.collect_controller_telemetry()
    assert "db_size_mb" in sample
    assert "db_wal_size_mb" in sample
    assert "engine_errors_5m" in sample

    storm_sample = {**sample, "engine_errors_5m": 8}
    fired = alerting.evaluate_telemetry_for_alerts("controller-local", storm_sample)
    assert len(fired) >= 1


def test_worker_daemon_sustained_auth_failure_exponential_backoff(tmp_path: Path, monkeypatch):
    """Sustained 401/403 registration failures must back off past 60s instead of polling 1,440x/day."""
    monkeypatch.setenv("QC_MAX_AUTH_BACKOFF_SECONDS", "480")
    cfg = AgentConfig(
        controller_url="http://127.0.0.1:9",
        worker_id="test-vps-backoff",
        worker_name="Test VPS Backoff",
        data_dir=tmp_path / "data",
        workspace_root=tmp_path / "ws",
        token_file_path=tmp_path / "data" / "worker_token.json",
        worker_token="tok_revoked_dummy_1234567890",
        poll_interval=5,
        heartbeat_interval=15,
    )

    waits: list[float] = []
    stop_ev = threading.Event()

    def fake_wait(seconds: float) -> bool:
        waits.append(seconds)
        if len(waits) >= 7:
            stop_ev.set()
        return stop_ev.is_set()

    stop_ev.wait = fake_wait  # type: ignore[method-assign]

    with patch("vps_agent.__main__.VPSWorkerAgent") as MockAgent:
        inst = MockAgent.return_value
        inst.register.return_value = False
        inst.enrollment_failed = False
        inst.token = "tok_revoked_dummy_1234567890"
        inst.run_cycle.return_value = {"registered": False, "status": "registration_failed"}

        rc = run_daemon(cfg, once=False, stop_event=stop_ev)

    assert rc == 0
    # Retries 1..4 cap at 60s (5, 10, 20, 40), retry 5+ expands past 60s (80/160/320)
    assert max(waits) > 60.0


def test_compaction_script_preserves_other_runs_and_restores_append_only_trigger(tmp_path: Path):
    """End-to-end test of compact_runaway_bloat.py with trg_orch_events_no_delete enforced."""
    db_file = tmp_path / "data" / "bloat_test.db"
    db_file.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_file))
    conn.executescript(
        """
        PRAGMA journal_mode=WAL;
        CREATE TABLE orchestration_runs (
            id TEXT PRIMARY KEY,
            project_id TEXT,
            state TEXT,
            block_reason TEXT
        );
        CREATE TABLE orchestration_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id TEXT,
            project_id TEXT,
            ts TEXT,
            event_type TEXT,
            previous_state TEXT,
            new_state TEXT,
            actor TEXT,
            reason TEXT,
            detail_json TEXT
        );
        CREATE TRIGGER trg_orch_events_no_delete
        BEFORE DELETE ON orchestration_events
        BEGIN
            SELECT RAISE(ABORT, 'orchestration_events is append-only');
        END;
        CREATE TABLE stage_research_checkpoints (
            id TEXT PRIMARY KEY,
            run_id TEXT,
            payload TEXT
        );
        CREATE TABLE research_source_reuses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            orchestration_run_id TEXT,
            source_id TEXT
        );
        INSERT INTO orchestration_runs VALUES ('run-runaway', 'prj-1', 'BLOCKED', 'halted');
        INSERT INTO orchestration_runs VALUES ('run-healthy', 'prj-2', 'COMPLETED', NULL);
        """
    )
    with conn:
        for i in range(120):
            conn.execute(
                "INSERT INTO orchestration_events (run_id, project_id, ts, event_type, actor, reason, detail_json) VALUES (?, 'prj-1', '2026-11-01T00:00:00Z', 'engine_error', 'system', ?, '{}')",
                ("run-runaway", f"err-{i}" + ("x" * 200)),
            )
        for i in range(8):
            conn.execute(
                "INSERT INTO orchestration_events (run_id, project_id, ts, event_type, actor, reason, detail_json) VALUES ('run-healthy', 'prj-2', '2026-11-01T00:00:00Z', 'completed', 'system', 'ok', '{}')"
            )
        for i in range(30):
            conn.execute("INSERT INTO stage_research_checkpoints VALUES (?, 'run-runaway', ?)", (f"chk-{i}", "y" * 300))
        conn.execute("INSERT INTO stage_research_checkpoints VALUES ('chk-other', 'run-healthy', 'ok')")
        for i in range(40):
            conn.execute("INSERT INTO research_source_reuses (orchestration_run_id, source_id) VALUES ('run-runaway', 'src-1')")
        conn.execute("INSERT INTO research_source_reuses (orchestration_run_id, source_id) VALUES ('run-healthy', 'src-2')")
    conn.close()

    dry = inspect_runaway_bloat(db_file, "run-runaway", keep_head_events=5, keep_tail_events=5)
    assert dry["orchestration_events"]["target_run_prune"] == 110
    assert dry["orchestration_events"]["other_runs_preserved"] == 8

    res = execute_compaction(
        db_file,
        "run-runaway",
        backup_dir=tmp_path / "backups",
        keep_head_events=5,
        keep_tail_events=5,
        keep_head_checkpoints=1,
        keep_tail_checkpoints=1,
        keep_source_reuses=3,
    )
    assert res["executed"] is True
    assert res["integrity_check"] == "ok"
    assert Path(res["backup_path"]).exists()
    assert res["db_size_bytes_after"] < res["db_size_bytes_before"]

    verify = sqlite3.connect(str(db_file))
    try:
        # 5 head + 5 tail + 1 operator_compaction_summary = 11 events for run-runaway, plus all 8 for run-healthy
        assert verify.execute("SELECT COUNT(*) FROM orchestration_events WHERE run_id='run-runaway'").fetchone()[0] == 11
        assert verify.execute("SELECT COUNT(*) FROM orchestration_events WHERE run_id='run-healthy'").fetchone()[0] == 8
        assert verify.execute("SELECT COUNT(*) FROM stage_research_checkpoints WHERE run_id='run-healthy'").fetchone()[0] == 1
        assert verify.execute("SELECT COUNT(*) FROM research_source_reuses WHERE orchestration_run_id='run-healthy'").fetchone()[0] == 1

        # Trigger must block direct DELETE again!
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            verify.execute("DELETE FROM orchestration_events WHERE run_id='run-healthy'")
    finally:
        verify.close()
