"""Permanent Zero-Dependency Regression Suite for Defects Discovered During Increment S2 (`DELIB-S2-001`).

Runnable in any Python environment without requiring `hypothesis` or `ruff`:
- `DELIB-S2-001`: On native Windows, child Python processes spawned by `protected_repo_verifier` inherit
  a `cp1252` (`charmap`) stdout encoding unless `REPO_ENTRYPOINT_HARNESS` explicitly reconfigures
  `sys.stdout` / `sys.stderr` to UTF-8, causing any verified candidate returning non-cp1252 Unicode
  (e.g. CJK `"東京タ"`) with `ensure_ascii=False` to crash with `exit_code=1` (`UnicodeEncodeError`).
"""
from __future__ import annotations

from pathlib import Path

from app.config import settings
from app.services.orchestration import (
    protected_repo_verifier as prv,
    s2_benchmark_fixtures as s2f,
)


def test_delib_s2_001_windows_utf8_stdout_holdout_regression(tmp_path: Path, monkeypatch) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("QC_DATA_DIR", str(data_dir))
    monkeypatch.setenv("QC_VERIFIER_HOLDOUT_ROOTS", str(tmp_path))
    monkeypatch.setattr(settings, "data_dir", data_dir)

    fx7 = next(f for f in s2f.build_frozen_s2_benchmark_tasks() if f.task_id == "S2-BENCH-07")
    ws_dir = tmp_path / "ws_b07"
    hold_dir = tmp_path / "hold_b07"
    s2f.stage_fixture_to_directories(fx7, workspace_dir=ws_dir, holdout_dir=hold_dir)

    prv.configure_protected_repo_verifier(
        prv.make_local_blackbox_isolated_transport(),
        backend_kind="local_blackbox_process_isolated_oracle",
        nonproduction=True,
        allow_uncontained_test_double=True,
    )
    try:
        prv.register_verifier_holdout_suite(fx7.holdout_suite_id, hold_dir)
        res = prv.verify_repository_candidate_protected(
            workspace_path=str(ws_dir),
            target_file="catalog/slug_hash.py",
            patched_content=fx7.reference_solution_files["catalog/slug_hash.py"],
            holdout_test_dir=str(hold_dir),
        )
        assert res["passed"] is True, res
        assert res["tests_run"] == 2
        assert all(c["passed"] is True for c in res["cases"])
    finally:
        prv.configure_protected_repo_verifier(None)
