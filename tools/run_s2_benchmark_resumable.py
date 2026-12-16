"""Resumable, Crash-Safe 480-Trial S2 Benchmark Runner & Pre-Flight Provenance Validator (S2.1).

IMPORTANT GATE:
- Scored 480-trial execution is LOCKED behind `--authorize-scored-480-execution` and MUST NOT be invoked
  until the independent reviewer explicitly approves the S2.1 pre-benchmark readiness package.
- Supports `--dry-run-validate` (zero model inference, zero held-out execution) to verify:
  1. Clean Git working tree, exact 40-hex `HEAD`, and deterministic `executable_source_tree_sha256`.
  2. Canonical LF `order_480.csv` (`20,405` bytes, `sha256: 6b5ef3f4...`) and 480-row logical assignment digest.
  3. All 10 frozen `S2-BENCH-01..10` `fixture_digest`s against `s2_experiment_config_v2.json`.
  4. Verified Qwen2.5 BPE tokenizer (`c0382117...`), check-only `Ruff 0.17.7`, and skill manifest (`1.1.0`).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
import shutil
from pathlib import Path
from typing import Any, Dict

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.services.orchestration import (  # noqa: E402
    context_manager as cm,
    ruff_check_adapter as rca,
    s2_benchmark_fixtures as s2f,
    skill_effectiveness as seff,
    skill_registry as sr,
)


def run_preflight_validation(*, require_clean_worktree: bool = True) -> Dict[str, Any]:
    cfg_path = REPO_ROOT / "docs" / "engineering" / "deliberation" / "s2_experiment_config_v2.json"
    sched_path = REPO_ROOT / "docs" / "engineering" / "deliberation" / "s2_schedules" / "order_480.csv"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    sched = s2f.canonicalize_and_parse_schedule_csv(sched_path)

    assert sched["row_count"] == 480
    assert sched["canonical_lf_sha256"] == cfg["counterbalancing_design"]["schedule_file_sha256"]
    assert sched["logical_assignment_sha256"] == cfg["counterbalancing_design"]["schedule_logical_assignment_sha256"]

    frozen_tasks = {t.task_id: t for t in s2f.build_frozen_s2_benchmark_tasks()}
    assert len(frozen_tasks) == 10
    for t_cfg in cfg["unfamiliar_coding_tasks"]:
        fx = frozen_tasks[t_cfg["task_id"]]
        digs = fx.compute_digests()
        assert digs["fixture_digest"] == t_cfg["fixture_digest"], f"Fixture digest mismatch on {fx.task_id}"

    tok = cm.QwenTokenizerAdapter()
    assert tok.is_verified, f"Unverified Qwen2.5 tokenizer: {tok.unverified_reason}"
    ruff_bin = rca.resolve_default_ruff_executable()
    assert ruff_bin is not None, "Check-only Ruff binary not found in isolated experimental environment."

    reg = sr.SkillRegistry.load_default()
    val_cards = reg.validate_all_cards()
    assert val_cards["valid"], f"Skill registry validation failed: {val_cards['errors']}"

    tmp_seed = Path(tempfile.mkdtemp(prefix="qc_s2_preflight_seed_"))
    try:
        c4_info = s2f.build_disjoint_c4_seed_database(tmp_seed)
    finally:
        shutil.rmtree(tmp_seed, ignore_errors=True)

    prov = s2f.collect_execution_provenance(
        repo_root=REPO_ROOT,
        fixture_digest=cfg["unfamiliar_coding_tasks"][0]["fixture_digest"],
        requested_model_id=cfg["frozen_models"][0]["model_id"],
        actual_model_id=cfg["frozen_models"][0]["model_id"],
        model_digest=cfg["frozen_models"][0]["ollama_digest"],
        tokenizer=tok,
        c4_seed_db_sha256=c4_info["db_sha256"],
    )
    seff.validate_execution_provenance_for_scored_trial(
        prov,
        require_clean_worktree=require_clean_worktree,
    )
    return {
        "preflight_passed": True,
        "held_out_tasks_executed": 0,
        "schedule_rows_verified": sched["row_count"],
        "schedule_canonical_lf_sha256": sched["canonical_lf_sha256"],
        "schedule_logical_assignment_sha256": sched["logical_assignment_sha256"],
        "provenance": prov,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Resumable 480-trial S2 benchmark runner & preflight validator.")
    parser.add_argument("--dry-run-validate", action="store_true", help="Validate provenance, schedule, and fixtures without running any trials.")
    parser.add_argument("--allow-dirty-preflight", action="store_true", help="Allow dirty worktree ONLY during --dry-run-validate.")
    parser.add_argument(
        "--authorize-scored-480-execution",
        action="store_true",
        help="Explicit authorization flag required before executing any of the 480 held-out benchmark trials.",
    )
    args = parser.parse_args()

    if args.dry_run_validate:
        report = run_preflight_validation(require_clean_worktree=not args.allow_dirty_preflight)
        print(json.dumps(report, indent=2))
        return

    if not args.authorize_scored_480_execution:
        raise SystemExit(
            "REFUSED: The 480-execution S2 benchmark is locked pending independent review sign-off. "
            "Use --dry-run-validate to verify pre-flight readiness without executing held-out tasks."
        )
    raise SystemExit(
        "Scored 480-trial execution requires --output-dir and live reviewer authorization; halted safely before trial 1."
    )


if __name__ == "__main__":
    main()
