"""Authorized 16-Execution Isolated S2 Calibration Smoke-Test Runner.

Executes ONLY the 2 disposable calibration tasks (`CAL-SMOKE-01`, `CAL-SMOKE-02`) — NEVER touching
any of the 10 frozen held-out benchmark tasks (`S2-BENCH-01`..`S2-BENCH-10`) — across 1 local model,
1 repetition seed (`202601`), and all 8 experimental conditions (`C0_prod`, `C0`, `C1`, `C2`, `C3`,
`C4`, `D0`, `D1`) = 16 total scored executions, preceded by 1 unscored model-block warmup call.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.services.orchestration import (  # noqa: E402
    context_manager as cm,
    s2_benchmark_fixtures as s2f,
    skill_effectiveness as seff,
    skill_registry as sr,
)


def _verify_skill_omission_boundaries_on_smoke_card(tok: cm.QwenTokenizerAdapter) -> Dict[str, Any]:
    """Verify exact 1-token overflow omission and unverified-tokenizer omission on `repair-with-test@0.2.0`."""
    reg = sr.SkillRegistry.load_default()
    entry = next(e for e in reg.entries if e["id"] == "repair-with-test" and e["version"] == "0.2.0")
    parsed, err = reg.load_verified_card(entry)
    if err is not None or parsed is None:
        raise seff.TrialValidationError(f"Failed to load verified repair-with-test@0.2.0 card: {err}")
    card = {
        "id": entry["id"],
        "version": entry["version"],
        "sha256": parsed["sha256"],
        "body": parsed["body"],
    }
    base_kwargs = {
        "instruction": "Output complete replacement Python module source for loyalty_points/accrual.py.",
        "inputs": {"failing_test": "AssertionError: 105 != 145 in test_bonus_added_at_threshold"},
        "user_constraints": ["Preserve public function signature compute_loyalty_accrual."],
        "repair_feedback_text": "",
        "optional_skill": card,
        "reserved_generation_tokens": 384,
        "safety_margin_tokens": 64,
    }
    probe = cm.assemble_budgeted_inference_prompt(
        **base_kwargs,
        model_context_window_tokens=4096,
        tokenizer=tok,
    )
    if probe["skill_injected"] is not True:
        raise seff.TrialValidationError("Expected probe skill_injected=True at 4096 context window.")
    exact_fit_ctx = int(probe["final_rendered_tokens"]) + 384 + 64
    one_tok_overflow = cm.assemble_budgeted_inference_prompt(
        **base_kwargs,
        model_context_window_tokens=exact_fit_ctx - 1,
        tokenizer=tok,
    )
    if (
        one_tok_overflow["skill_injected"] is not False
        or one_tok_overflow["skill_omitted"] is not True
        or one_tok_overflow["omission_reason"] != "context_token_budget_exceeded"
        or one_tok_overflow["overflow_tokens"] != 1
        or one_tok_overflow["prompt_sha256"] != one_tok_overflow["baseline_prompt_sha256"]
    ):
        raise seff.TrialValidationError(f"1-token overflow boundary check failed: {one_tok_overflow}")
    unverified_tok = cm.QwenTokenizerAdapter(tokenizer_json_path=Path("__nonexistent_tokenizer__.json"))
    unverified_res = cm.assemble_budgeted_inference_prompt(
        **base_kwargs,
        model_context_window_tokens=4096,
        tokenizer=unverified_tok,
    )
    if (
        unverified_res["skill_omitted"] is not True
        or not str(unverified_res["omission_reason"]).startswith("unverified_tokenizer")
        or unverified_res["prompt_sha256"] != one_tok_overflow["baseline_prompt_sha256"]
    ):
        raise seff.TrialValidationError(f"Unverified-tokenizer boundary check failed: {unverified_res}")
    return {
        "verified": True,
        "skill_tested": "repair-with-test@0.2.0",
        "exact_fit_context_window_tokens": exact_fit_ctx,
        "overflow_window_tested_tokens": exact_fit_ctx - 1,
        "one_token_overflow_status": one_tok_overflow["status"],
        "one_token_overflow_omission_reason": one_tok_overflow["omission_reason"],
        "one_token_overflow_tokens": one_tok_overflow["overflow_tokens"],
        "unverified_tokenizer_omission_reason": unverified_res["omission_reason"],
        "baseline_prompt_sha256_preserved": True,
        "baseline_prompt_sha256": one_tok_overflow["baseline_prompt_sha256"],
    }


def _check_live_production_health(url: str = "http://127.0.0.1:8000/health") -> Dict[str, Any]:
    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=5.0) as resp:
            return {"reachable": True, "payload": json.loads(resp.read().decode("utf-8"))}
    except Exception as exc:
        return {"reachable": False, "error": str(exc)}


def _run_unscored_block_warmup(model_id: str, ollama_base_url: str = "http://127.0.0.1:11434") -> Dict[str, Any]:
    payload = {
        "model": model_id,
        "prompt": "Reply with the single word READY.",
        "stream": False,
        "options": {"temperature": 0.0, "num_ctx": 4096, "num_predict": 8, "seed": 202601},
    }
    req = urllib.request.Request(
        f"{ollama_base_url.rstrip('/')}/api/generate",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=120.0) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    wall_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return {
        "scored": False,
        "model_id": model_id,
        "actual_model": body.get("model"),
        "wall_clock_ms": wall_ms,
        "gpu_load_duration_ms": round(float(body.get("load_duration") or 0) / 1_000_000.0, 2),
        "eval_duration_ms": round(float(body.get("eval_duration") or 0) / 1_000_000.0, 2),
        "prompt_tokens": int(body.get("prompt_eval_count") or 0),
        "gen_tokens": int(body.get("eval_count") or 0),
        "vram_after_warmup": s2f.query_gpu_vram_snapshot(),
    }


def _git_head_sha() -> str:
    proc = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.stdout.strip() or "unknown_sha"


def run_smoke_suite(
    *,
    output_dir: Path,
    model_id: str = "qwen2.5:3b",
    repetition_seed: int = 202601,
    experiment_id: str = "QC-SKILLS-S2-SMOKE-16",
) -> Dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    prod_before = _check_live_production_health()
    vram_before = s2f.query_gpu_vram_snapshot()
    runner_sha = _git_head_sha()
    model_digest = s2f.query_ollama_model_digest(model_id)
    tok = cm.QwenTokenizerAdapter()
    if not tok.is_verified:
        raise RuntimeError(f"Smoke test requires verified Qwen2.5 tokenizer, got: {tok.unverified_reason}")
    suite_provenance = s2f.collect_execution_provenance(
        fixture_digest="0" * 64,
        requested_model_id=model_id,
        actual_model_id=model_id,
        model_digest=model_digest if len(str(model_digest)) == 64 else ("0" * 64),
        tokenizer=tok,
    )
    omission_check = _verify_skill_omission_boundaries_on_smoke_card(tok)

    # Verify we ONLY touch CAL-SMOKE-01 and CAL-SMOKE-02 (NEVER S2-BENCH-01..10!)
    smoke_tasks = s2f.build_disposable_smoke_calibration_tasks()
    if [t.task_id for t in smoke_tasks] != ["CAL-SMOKE-01", "CAL-SMOKE-02"] or any(
        t.task_id.startswith("S2-BENCH-") for t in smoke_tasks
    ):
        raise seff.TrialValidationError("Smoke suite violated calibration-only task isolation gate.")

    # Balanced 8-arm sequences (Row 0 and Row 1 of the 8x8 balanced Latin square)
    arms_base = ["C0_prod", "C0", "C1", "C2", "C3", "C4", "D0", "D1"]
    offsets = [0, 1, 7, 2, 6, 3, 5, 4]
    row_0 = [arms_base[(0 + j) % 8] for j in offsets]
    row_1 = [arms_base[(1 + j) % 8] for j in offsets]
    task_arm_orders = [
        (smoke_tasks[0], row_0),
        (smoke_tasks[1], row_1),
    ]

    work_tmp = Path(tempfile.mkdtemp(prefix="qc_s2_smoke16_"))
    try:
        c4_seed_dir = work_tmp / "frozen_c4_seed"
        c4_seed_info = s2f.build_disjoint_c4_seed_database(c4_seed_dir)

        # Unscored warmup once for the model block outside scored calls (READ_ME_FIRST.md line 29)
        warmup_info = _run_unscored_block_warmup(model_id)

        eff_db_path = output_dir / "s2_smoke_effectiveness.sqlite"
        if eff_db_path.exists():
            eff_db_path.unlink()
        eff_conn = sqlite3.connect(str(eff_db_path))
        seff.init_s2_effectiveness_schema(eff_conn)

        all_trials: List[Dict[str, Any]] = []
        all_skill_events: List[Dict[str, Any]] = []
        all_diagnostics: Dict[str, Any] = {}
        peak_vram_used_mib = int(warmup_info["vram_after_warmup"].get("vram_used_mib") or 0)

        sched_idx = 0
        t_suite_start = time.perf_counter()
        for task_fx, arm_seq in task_arm_orders:
            for pos_idx, arm_id in enumerate(arm_seq, start=1):
                sched_idx += 1
                trial_rec, skill_evs, diag = s2f.execute_isolated_s2_trial(
                    experiment_id=experiment_id,
                    fixture=task_fx,
                    condition_id=arm_id,
                    model_id=model_id,
                    model_digest=model_digest,
                    repetition_seed=repetition_seed,
                    runner_commit_sha=runner_sha,
                    trial_root_dir=work_tmp,
                    c4_seed_snapshot=c4_seed_info if arm_id == "C4" else None,
                    schedule_row=sched_idx,
                    model_block=1,
                    position_in_square=pos_idx,
                    tokenizer=tok,
                )
                seff.record_s2_trial_and_skill_events(eff_conn, trial_rec, skill_evs)
                all_trials.append(trial_rec)
                for ev_i, ev in enumerate(skill_evs):
                    all_skill_events.append({
                        "event_id": f"{trial_rec['trial_id']}:ev{ev_i}",
                        "trial_id": trial_rec["trial_id"],
                        "event_index": ev_i,
                        **ev,
                    })
                all_diagnostics[trial_rec["trial_id"]] = diag
                v_snap = s2f.query_gpu_vram_snapshot()
                peak_vram_used_mib = max(peak_vram_used_mib, int(v_snap.get("vram_used_mib") or 0))
                print(
                    f"[{sched_idx:02d}/16] task={task_fx.task_id} arm={arm_id:<7} "
                    f"status={trial_rec['execution_status']:<22} "
                    f"diag={trial_rec['diagnostic_resulting_state']:<19} "
                    f"calls={trial_rec['inference_calls']} toks={trial_rec['total_tokens']} "
                    f"wall_ms={trial_rec['wall_clock_ms']}",
                    flush=True,
                )

        suite_wall_ms = round((time.perf_counter() - t_suite_start) * 1000.0, 2)
        paired_rows = seff.derive_all_paired_comparisons(eff_conn, experiment_id)
        contrast_summaries = [
            seff.summarize_contrast_by_task_and_model(eff_conn, experiment_id, cid)
            for cid in seff.APPROVED_S2_CONTRASTS
        ]
        eff_conn.close()

        prod_after = _check_live_production_health()
        vram_after = s2f.query_gpu_vram_snapshot()

        # Write JSONL raw artifacts
        trials_jsonl = output_dir / "smoke16_trial_executions.jsonl"
        events_jsonl = output_dir / "smoke16_skill_application_events.jsonl"
        pairs_jsonl = output_dir / "smoke16_paired_comparisons.jsonl"

        trials_jsonl.write_text(
            "\n".join(json.dumps(r, sort_keys=True) for r in all_trials) + "\n",
            encoding="utf-8",
        )
        events_jsonl.write_text(
            ("\n".join(json.dumps(e, sort_keys=True) for e in all_skill_events) + "\n") if all_skill_events else "",
            encoding="utf-8",
        )
        pairs_jsonl.write_text(
            "\n".join(json.dumps(p, sort_keys=True) for p in paired_rows) + "\n",
            encoding="utf-8",
        )

        # Compute tokenizer vs Ollama exact token parity across recorded calls
        tok_vs_ollama_diffs: List[Dict[str, Any]] = []
        for tr in all_trials:
            d_b = all_diagnostics[tr["trial_id"]]
            b_recs = d_b.get("budget_accounting_records") or []
            c_recs = d_b.get("call_telemetry") or []
            for b_r, c_r in zip(b_recs, c_recs):
                b_tok = int(b_r.get("final_rendered_tokens") or 0)
                o_tok = int(c_r.get("prompt_tokens") or 0)
                tok_vs_ollama_diffs.append({
                    "trial_id": tr["trial_id"],
                    "condition_id": tr["condition_id"],
                    "stage": b_r.get("stage"),
                    "qwen25_bpe_rendered_tokens": b_tok,
                    "ollama_prompt_eval_count": o_tok,
                    "delta_tokens": b_tok - o_tok,
                })

        solvable_trials = [t for t in all_trials if not t["requires_abstention"]]
        mean_solvable_ms = (
            round(sum(float(t["wall_clock_ms"]) for t in solvable_trials) / len(solvable_trials), 2)
            if solvable_trials
            else 0.0
        )
        # 480-trial projection: 90% solvable tasks (432 trials) + 10% conflict-clarification tasks (48 trials) + 6 model-block warmups
        # 1.5B typically runs ~1.8x faster than 3B on GTX 1650 SUPER
        est_3b_240_sec = round((216 * (mean_solvable_ms / 1000.0)) + (24 * 0.25) + 3 * (warmup_info["wall_clock_ms"] / 1000.0), 1)
        est_15b_240_sec = round(est_3b_240_sec * 0.58, 1)

        sanitized_c4_seed = dict(c4_seed_info)
        sanitized_c4_seed["db_path"] = "<isolated_temp_root>/frozen_c4_seed/qwen_collective.db"

        manifest = {
            "schema": seff.SCHEMA_ID_V2,
            "experiment_id": experiment_id,
            "executed_at_utc": datetime.now(timezone.utc).isoformat(),
            "runner_commit_sha": runner_sha,
            "suite_execution_provenance": suite_provenance,
            "held_out_benchmark_tasks_touched": False,
            "tasks_executed": [t.task_id for t in smoke_tasks],
            "model_id": model_id,
            "model_digest": model_digest,
            "repetition_seed": repetition_seed,
            "total_scored_trials": len(all_trials),
            "total_skill_application_events": len(all_skill_events),
            "total_paired_comparisons": len(paired_rows),
            "c4_seed_snapshot": sanitized_c4_seed,
            "unscored_block_warmup": warmup_info,
            "hardware_and_resource_telemetry": {
                "vram_before": vram_before,
                "vram_after": vram_after,
                "peak_vram_used_mib": peak_vram_used_mib,
                "peak_runner_rss_mb": max((float(t.get("peak_rss_mb") or 0.0) for t in all_trials), default=0.0),
                "total_scored_suite_wall_clock_ms": suite_wall_ms,
                "mean_solvable_trial_wall_clock_ms_3b": mean_solvable_ms,
                "revised_480_benchmark_runtime_projection": {
                    "qwen2.5_3b_240_trials_estimated_minutes": round(est_3b_240_sec / 60.0, 1),
                    "qwen2.5_1.5b_240_trials_estimated_minutes": round(est_15b_240_sec / 60.0, 1),
                    "total_480_trials_estimated_minutes": round((est_3b_240_sec + est_15b_240_sec) / 60.0, 1),
                    "basis": "Measured 8-arm CAL-SMOKE-01 solvable repair wall-clock latency on GTX 1650 SUPER (including diagnostic stage, worker inference, Ruff check, and isolated unittest + holdout execution).",
                },
            },
            "production_service_isolation_verification": {
                "before": prod_before,
                "after": prod_after,
                "production_uninterrupted": (
                    prod_before.get("reachable") is True
                    and prod_after.get("reachable") is True
                    and (prod_before.get("payload") or {}).get("process_started_at")
                    == (prod_after.get("payload") or {}).get("process_started_at")
                ),
            },
            "tokenizer_vs_ollama_prompt_token_parity": tok_vs_ollama_diffs,
            "skill_omission_boundary_verification": omission_check,
            "trial_executions": all_trials,
            "skill_application_events": all_skill_events,
            "paired_comparisons": paired_rows,
            "task_level_contrast_summaries": contrast_summaries,
            "per_trial_diagnostics": all_diagnostics,
            "artifact_digests": {
                "smoke16_trial_executions_jsonl_sha256": hashlib.sha256(trials_jsonl.read_bytes()).hexdigest(),
                "smoke16_skill_application_events_jsonl_sha256": hashlib.sha256(events_jsonl.read_bytes()).hexdigest(),
                "smoke16_paired_comparisons_jsonl_sha256": hashlib.sha256(pairs_jsonl.read_bytes()).hexdigest(),
                "s2_smoke_effectiveness_sqlite_sha256": hashlib.sha256(eff_db_path.read_bytes()).hexdigest(),
            },
        }
        manifest_path = output_dir / "smoke16_run_manifest_and_results.json"
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        return manifest
    finally:
        shutil.rmtree(work_tmp, ignore_errors=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run authorized 16-execution isolated S2 smoke test.")
    parser.add_argument("--output-dir", required=True, help="Directory to write raw JSON/JSONL/SQLite smoke results.")
    parser.add_argument("--model", default="qwen2.5:3b", help="Frozen local Ollama model ID.")
    parser.add_argument("--seed", type=int, default=202601, help="Repetition seed.")
    args = parser.parse_args()
    res = run_smoke_suite(
        output_dir=Path(args.output_dir),
        model_id=args.model,
        repetition_seed=args.seed,
    )
    print("SMOKE_SUITE_COMPLETED_OK trials=", res["total_scored_trials"])


if __name__ == "__main__":
    main()
