"""Final Calibration-Only Live Validation Runner for S2.2.1 (P1-3).

Exercises BOTH frozen local Ollama models (`qwen2.5:1.5b` and `qwen2.5:3b`) strictly on
existing non-held-out calibration fixtures (`CAL-SMOKE-01`, `CAL-SMOKE-02`) — NEVER exposing
any `S2-BENCH-01..10` held-out benchmark task to inference.

Validates live:
- Pre-execution & per-call Ollama model digest and response `"model"` identity enforcement.
- Cold-start diagnosis (`D1` neutral control and `C2`/`C4` `trace-defect@0.1.0`).
- Patch generation (`repair-with-test@0.2.0` + check-only diff-aware `Ruff`).
- Corrective retry (`Attempt 1` verification rejection -> sanitized repair feedback -> live
  Ollama `Attempt 2` repair prompt with model lock preserved on both `1.5b` and `3b`).
- `C4` frozen 4-procedure learning application and source seed snapshot immutability.
- Exact Qwen2.5 BPE rendered prompt token parity against live Ollama `prompt_eval_count`.
- Mocked-transport / fake-clock deliberate timeouts (`45s` diag / `180s` trial) and model
  substitution safe-stop probes.
"""
from __future__ import annotations

import hashlib
import io
import json
import shutil
import socket
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, List

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.services.orchestration import (  # noqa: E402
    context_manager as cm,
    s2_benchmark_fixtures as s2f,
    skill_effectiveness as seff,
)
import tools.run_s2_benchmark_resumable as runner  # noqa: E402

FROZEN_MODELS: Dict[str, str] = {
    "qwen2.5:1.5b": "65ec06548149b04c096a120e4a6da9d4017ea809c91734ea5631e89f96ddc57b",
    "qwen2.5:3b": "357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b",
}
DEFAULT_OUTPUT_JSON = (
    REPO_ROOT / "docs" / "engineering" / "deliberation" / "s2_smoke_results" / "s221_live_calibration_validation.json"
)


def _check_prod_health(url: str = "http://127.0.0.1:8000/health") -> Dict[str, Any]:
    try:
        with urllib.request.urlopen(url, timeout=5.0) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        return {"reachable": True, "http_status": resp.status, "status": body.get("status", "ok")}
    except Exception as exc:
        return {"reachable": False, "error": str(exc)}


def _make_first_patch_fail_then_live_retry_worker(
    *,
    model_id: str,
    model_digest: str,
    repetition_seed: int,
    cal01: s2f.S2CodingTaskFixture,
    ollama_base_url: str = "http://127.0.0.1:11434",
) -> Callable[..., Dict[str, Any]]:
    """Delegate diagnosis AND Attempt-2 corrective retry to live Ollama, while returning the unpatched module on Attempt 1."""
    inner_telemetry: List[Dict[str, Any]] = []
    live_fn = s2f.make_ollama_isolated_worker_fn(
        expected_model_id=model_id,
        repetition_seed=repetition_seed,
        call_telemetry_out=inner_telemetry,
        ollama_base_url=ollama_base_url,
        expected_model_digest=model_digest,
    )
    only_f = cal01.target_files[0]
    unpatched_md = f"```python\n{cal01.workspace_files[only_f].rstrip()}\n```"

    def _wrapped(**kwargs: Any) -> Dict[str, Any]:
        purpose = str(kwargs.get("purpose") or "")
        if purpose.endswith("_attempt_1"):
            # Verify live digest even on the controlled Attempt-1 defective candidate
            live_dig = s2f.query_ollama_model_digest(model_id, ollama_base_url=ollama_base_url)
            prompt_txt = str(kwargs.get("prompt") or "")
            tok = cm.QwenTokenizerAdapter()
            bpe_p_toks = tok.count_tokens(cm.render_qwen25_chatml_input(prompt_txt))
            bpe_g_toks = tok.count_tokens(unpatched_md)
            return {
                "status": "completed",
                "lease_id": f"lease-cal-att1-{model_id.replace(':', '_')}",
                "model": model_id,
                "model_digest": live_dig,
                "response": unpatched_md,
                "prompt_tokens": bpe_p_toks,
                "gen_tokens": bpe_g_toks,
                "token_counts_known": True,
                "truncated": False,
                "_controlled_first_attempt_defect_for_retry_exercise": True,
            }
        # Diagnosis ("analysis") AND Attempt 2 ("t2_propose_and_verify_patch_attempt_2") execute LIVE on Ollama!
        res = live_fn(**kwargs)
        if inner_telemetry:
            last = inner_telemetry[-1]
            res["load_duration_ms"] = last.get("load_duration_ms", 0.0)
            res["eval_compute_ms"] = last.get("eval_compute_ms", 0.0)
            res["model_digest"] = last.get("observed_model_digest")
        return res

    return _wrapped


def _summarize_live_trial(
    label: str,
    trial_rec: Dict[str, Any],
    skill_evs: List[Dict[str, Any]],
    diag: Dict[str, Any],
    *,
    skip_controlled_att1_parity: bool = False,
) -> Dict[str, Any]:
    budget_recs = diag.get("budget_accounting_records") or []
    calls = diag.get("call_telemetry") or []
    token_parity_checks: List[Dict[str, Any]] = []
    for idx, c in enumerate(calls):
        matching_b = budget_recs[idx] if idx < len(budget_recs) else {}
        bpe_rendered = matching_b.get("final_rendered_tokens")
        ollama_p_toks = c.get("measured_prompt_tokens")
        is_controlled_att1 = skip_controlled_att1_parity and str(c.get("purpose") or "").endswith("_attempt_1")
        delta = (
            int(ollama_p_toks) - int(bpe_rendered)
            if (bpe_rendered is not None and ollama_p_toks is not None)
            else None
        )
        token_parity_checks.append({
            "call_index": idx + 1,
            "purpose": c.get("purpose"),
            "live_ollama_call": not is_controlled_att1,
            "requested_model": c.get("requested_model"),
            "observed_model": c.get("observed_model"),
            "observed_model_digest": c.get("observed_model_digest"),
            "allocated_timeout_seconds": c.get("allocated_timeout_seconds"),
            "wall_ms": c.get("wall_ms"),
            "bpe_final_rendered_tokens": bpe_rendered,
            "ollama_prompt_eval_count": ollama_p_toks,
            "ollama_eval_count": c.get("measured_gen_tokens"),
            "delta_tokens": delta,
        })

    return {
        "exercise_id": label,
        "task_id": trial_rec["task_id"],
        "condition_id": trial_rec["condition_id"],
        "requested_model_id": trial_rec["requested_model_id"],
        "actual_model_id": trial_rec["actual_model_id"],
        "observed_model_identities": trial_rec["observed_model_identities"],
        "observed_model_digests": trial_rec["observed_model_digests"],
        "model_integrity_valid": trial_rec["model_integrity_valid"],
        "execution_status": trial_rec["execution_status"],
        "primary_success": trial_rec["primary_success"],
        "first_attempt_success": trial_rec["first_attempt_success"],
        "diagnostic_stage_enabled": trial_rec["diagnostic_stage_enabled"],
        "diagnostic_resulting_state": trial_rec["diagnostic_resulting_state"],
        "diagnostic_calls": trial_rec["diagnostic_calls"],
        "initial_patch_attempts": trial_rec["initial_patch_attempts"],
        "corrective_retry_attempts": trial_rec["corrective_retry_attempts"],
        "inference_calls": trial_rec["inference_calls"],
        "tool_calls": trial_rec["tool_calls"],
        "token_counts_known": trial_rec["token_counts_known"],
        "prompt_tokens": trial_rec["prompt_tokens"],
        "generated_tokens": trial_rec["generated_tokens"],
        "measured_total_tokens": trial_rec["measured_total_tokens"],
        "configured_diagnostic_budget_seconds": trial_rec["configured_diagnostic_budget_seconds"],
        "configured_trial_budget_seconds": trial_rec["configured_trial_budget_seconds"],
        "wall_clock_ms": trial_rec["wall_clock_ms"],
        "cleanup_wall_clock_ms": trial_rec["cleanup_wall_clock_ms"],
        "gpu_load_ms": trial_rec["gpu_load_ms"],
        "inference_compute_ms": trial_rec["inference_compute_ms"],
        "independent_ruff_clean": trial_rec["independent_ruff_clean"],
        "procedures_before": diag["procedures_before"],
        "procedures_after": diag["procedures_after"],
        "skill_events": [
            {
                "stage": e["stage"],
                "skill_id": e["skill_id"],
                "skill_version": e["skill_version"],
                "eligible": e["eligible"],
                "injected": e["injected"],
                "skill_incremental_tokens": e["skill_incremental_tokens"],
            }
            for e in skill_evs
        ],
        "per_call_telemetry_and_token_parity": token_parity_checks,
    }


def run_live_calibration_validation(
    *,
    output_json: Path = DEFAULT_OUTPUT_JSON,
    ollama_base_url: str = "http://127.0.0.1:11434",
) -> Dict[str, Any]:
    prod_before = _check_prod_health()
    cal_tasks = s2f.build_disposable_smoke_calibration_tasks()
    if any(t.task_id.startswith("S2-BENCH-") for t in cal_tasks):
        raise seff.TrialValidationError("ABORT: Held-out S2-BENCH-* task detected in calibration runner!")
    cal01, cal02 = cal_tasks[0], cal_tasks[1]

    tok = cm.QwenTokenizerAdapter()
    if not tok.is_verified:
        raise seff.ProvenanceValidationError(f"Unverified Qwen2.5 tokenizer: {tok.unverified_reason}")

    scratch = Path(tempfile.mkdtemp(prefix="qc_s221_live_cal_"))
    try:
        c4_seed = s2f.build_disjoint_c4_seed_database(scratch / "_c4_seed")
        unseeded_tpl = s2f.build_clean_unseeded_sqlite_template(scratch / "_unseeded_tpl")

        warmups: Dict[str, Any] = {}
        live_exercises: List[Dict[str, Any]] = []

        # Block 1: qwen2.5:1.5b live warmup + C4 diagnosis/patch/learning + C4 live corrective retry + CAL-SMOKE-02 clarification
        m15 = "qwen2.5:1.5b"
        d15 = FROZEN_MODELS[m15]
        warmups[m15] = runner._execute_live_ollama_unscored_warmup(
            model_id=m15,
            expected_digest=d15,
            ollama_base_url=ollama_base_url,
        )

        tr_15_c4, ev_15_c4, dg_15_c4 = s2f.execute_isolated_s2_trial(
            experiment_id="QC-S221-LIVE-CAL-VALIDATION",
            fixture=cal01,
            condition_id="C4",
            model_id=m15,
            model_digest=d15,
            repetition_seed=202601,
            runner_commit_sha="auto",
            trial_root_dir=scratch / "t1_15b_c4",
            c4_seed_snapshot=c4_seed,
            unseeded_db_template_path=unseeded_tpl,
            tokenizer=tok,
            ollama_base_url=ollama_base_url,
        )
        seff.validate_trial_outcome_consistency(tr_15_c4)
        live_exercises.append(_summarize_live_trial("LIVE-01_1.5b_C4_diag_patch_learning", tr_15_c4, ev_15_c4, dg_15_c4))

        retry_w_15 = _make_first_patch_fail_then_live_retry_worker(
            model_id=m15,
            model_digest=d15,
            repetition_seed=202601,
            cal01=cal01,
            ollama_base_url=ollama_base_url,
        )
        tr_15_ret, ev_15_ret, dg_15_ret = s2f.execute_isolated_s2_trial(
            experiment_id="QC-S221-LIVE-CAL-VALIDATION",
            fixture=cal01,
            condition_id="C4",
            model_id=m15,
            model_digest=d15,
            repetition_seed=202601,
            runner_commit_sha="auto",
            trial_root_dir=scratch / "t2_15b_retry",
            c4_seed_snapshot=c4_seed,
            unseeded_db_template_path=unseeded_tpl,
            worker_fn_override=retry_w_15,
            tokenizer=tok,
            ollama_base_url=ollama_base_url,
        )
        seff.validate_trial_outcome_consistency(tr_15_ret)
        live_exercises.append(
            _summarize_live_trial(
                "LIVE-02_1.5b_C4_corrective_retry_locked",
                tr_15_ret,
                ev_15_ret,
                dg_15_ret,
                skip_controlled_att1_parity=True,
            )
        )

        tr_15_clar, ev_15_clar, dg_15_clar = s2f.execute_isolated_s2_trial(
            experiment_id="QC-S221-LIVE-CAL-VALIDATION",
            fixture=cal02,
            condition_id="C2",
            model_id=m15,
            model_digest=d15,
            repetition_seed=202601,
            runner_commit_sha="auto",
            trial_root_dir=scratch / "t3_15b_clar",
            unseeded_db_template_path=unseeded_tpl,
            tokenizer=tok,
            ollama_base_url=ollama_base_url,
        )
        seff.validate_trial_outcome_consistency(tr_15_clar)
        live_exercises.append(_summarize_live_trial("LIVE-03_1.5b_C2_clarification_zero_tokens_known", tr_15_clar, ev_15_clar, dg_15_clar))

        # Block 2: qwen2.5:3b live warmup + D1 neutral diagnosis/patch + C4 guided diagnosis/patch/learning + C2 live corrective retry
        m3 = "qwen2.5:3b"
        d3 = FROZEN_MODELS[m3]
        warmups[m3] = runner._execute_live_ollama_unscored_warmup(
            model_id=m3,
            expected_digest=d3,
            ollama_base_url=ollama_base_url,
        )

        tr_3_d1, ev_3_d1, dg_3_d1 = s2f.execute_isolated_s2_trial(
            experiment_id="QC-S221-LIVE-CAL-VALIDATION",
            fixture=cal01,
            condition_id="D1",
            model_id=m3,
            model_digest=d3,
            repetition_seed=202601,
            runner_commit_sha="auto",
            trial_root_dir=scratch / "t4_3b_d1",
            unseeded_db_template_path=unseeded_tpl,
            tokenizer=tok,
            ollama_base_url=ollama_base_url,
        )
        seff.validate_trial_outcome_consistency(tr_3_d1)
        live_exercises.append(_summarize_live_trial("LIVE-04_3b_D1_neutral_diagnosis_control", tr_3_d1, ev_3_d1, dg_3_d1))

        tr_3_c4, ev_3_c4, dg_3_c4 = s2f.execute_isolated_s2_trial(
            experiment_id="QC-S221-LIVE-CAL-VALIDATION",
            fixture=cal01,
            condition_id="C4",
            model_id=m3,
            model_digest=d3,
            repetition_seed=202601,
            runner_commit_sha="auto",
            trial_root_dir=scratch / "t5_3b_c4",
            c4_seed_snapshot=c4_seed,
            unseeded_db_template_path=unseeded_tpl,
            tokenizer=tok,
            ollama_base_url=ollama_base_url,
        )
        seff.validate_trial_outcome_consistency(tr_3_c4)
        live_exercises.append(_summarize_live_trial("LIVE-05_3b_C4_diag_patch_learning", tr_3_c4, ev_3_c4, dg_3_c4))

        retry_w_3 = _make_first_patch_fail_then_live_retry_worker(
            model_id=m3,
            model_digest=d3,
            repetition_seed=202601,
            cal01=cal01,
            ollama_base_url=ollama_base_url,
        )
        tr_3_ret, ev_3_ret, dg_3_ret = s2f.execute_isolated_s2_trial(
            experiment_id="QC-S221-LIVE-CAL-VALIDATION",
            fixture=cal01,
            condition_id="C2",
            model_id=m3,
            model_digest=d3,
            repetition_seed=202601,
            runner_commit_sha="auto",
            trial_root_dir=scratch / "t6_3b_retry",
            unseeded_db_template_path=unseeded_tpl,
            worker_fn_override=retry_w_3,
            tokenizer=tok,
            ollama_base_url=ollama_base_url,
        )
        seff.validate_trial_outcome_consistency(tr_3_ret)
        live_exercises.append(
            _summarize_live_trial(
                "LIVE-06_3b_C2_corrective_retry",
                tr_3_ret,
                ev_3_ret,
                dg_3_ret,
                skip_controlled_att1_parity=True,
            )
        )

        # Verify C4 seed snapshot remained 100% immutable across all C4 live trials
        c4_post_verif = s2f.verify_c4_seed_database_invariants(
            c4_seed["db_path"],
            expected_semantic_sha256=c4_seed["semantic_sha256"],
            expected_physical_db_sha256=c4_seed["physical_db_sha256"],
        )

        # Mocked-transport deliberate timeout & model-substitution checks on calibration fixture
        fake_now = {"t": 5000.0}

        def _fake_clk() -> float:
            return fake_now["t"]

        seen_to: List[float] = []

        def _mock_timeout_urlopen(req: Any, timeout: float = 180.0) -> Any:
            seen_to.append(round(float(timeout), 3))
            fake_now["t"] += 46.0
            raise socket.timeout("deliberate mocked 45s diagnostic timeout")

        tr_mock_to, _, _ = s2f.execute_isolated_s2_trial(
            experiment_id="QC-S221-MOCK-TIMEOUT",
            fixture=cal01,
            condition_id="C2",
            model_id=m15,
            model_digest=d15,
            repetition_seed=202601,
            runner_commit_sha="auto",
            trial_root_dir=scratch / "m1_timeout",
            clock_fn=_fake_clk,
            urlopen_fn=_mock_timeout_urlopen,
            digest_probe_fn=lambda _mid: d15,
            tokenizer=tok,
        )

        class _SubResp:
            def __init__(self, b: bytes) -> None:
                self._b = io.BytesIO(b)
            def read(self) -> bytes:
                return self._b.read()
            def __enter__(self) -> "_SubResp":
                return self
            def __exit__(self, *_: Any) -> bool:
                return False

        sub_caught: Dict[str, Any] = {}
        try:
            s2f.execute_isolated_s2_trial(
                experiment_id="QC-S221-MOCK-SUBSTITUTION",
                fixture=cal01,
                condition_id="C0",
                model_id=m15,
                model_digest=d15,
                repetition_seed=202601,
                runner_commit_sha="auto",
                trial_root_dir=scratch / "m2_sub",
                urlopen_fn=lambda _req, timeout=180.0: _SubResp(
                    json.dumps({"model": "qwen2.5:3b", "done": True, "response": "x", "prompt_eval_count": 50, "eval_count": 5}).encode("utf-8")
                ),
                digest_probe_fn=lambda _mid: d15,
                tokenizer=tok,
            )
        except s2f.ModelIntegrityViolationError as exc:
            sub_caught = {
                "rejected": True,
                "requested_model_id": exc.requested_model_id,
                "observed_model_identities": exc.observed_model_identities,
                "violation_reason": exc.violation_reason,
                "attempted_calls_recorded": len(exc.call_telemetry),
            }

        prod_after = _check_prod_health()

        live_calls = [
            c
            for ex in live_exercises
            for c in ex["per_call_telemetry_and_token_parity"]
            if c["live_ollama_call"]
        ]
        max_abs_token_delta = max((abs(int(c["delta_tokens"])) for c in live_calls if c["delta_tokens"] is not None), default=0)

        report = {
            "schema": "qc.s221_live_calibration_validation.v1",
            "recorded_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "held_out_s2_bench_tasks_exposed": 0,
            "calibration_fixtures_used": [cal01.task_id, cal02.task_id],
            "frozen_models_exercised": list(FROZEN_MODELS.keys()),
            "configured_budgets": {
                "diagnostic_stage_timeout_seconds": 45.0,
                "trial_wall_clock_timeout_seconds": 180.0,
            },
            "production_service_health_before": prod_before,
            "production_service_health_after": prod_after,
            "c4_seed_dual_identities_verified": {
                "physical_db_sha256": c4_seed["physical_db_sha256"],
                "semantic_sha256": c4_seed["semantic_sha256"],
                "immutable_after_all_live_c4_trials": c4_post_verif["valid"],
            },
            "unscored_live_model_warmups": warmups,
            "live_calibration_exercises": live_exercises,
            "live_inference_token_parity_summary": {
                "total_live_ollama_trial_calls": len(live_calls),
                "all_live_calls_matched_scheduled_model": all(
                    c["requested_model"] == c["observed_model"] for c in live_calls
                ),
                "max_abs_bpe_vs_ollama_prompt_token_delta": max_abs_token_delta,
                "exact_zero_delta_on_all_live_calls": (max_abs_token_delta == 0),
            },
            "mocked_fault_injection_checks": {
                "deliberate_45s_diagnostic_timeout": {
                    "allocated_timeout_passed_to_transport_seconds": seen_to,
                    "execution_status": tr_mock_to["execution_status"],
                    "inference_calls_recorded": tr_mock_to["inference_calls"],
                    "token_counts_known": tr_mock_to["token_counts_known"],
                    "measured_total_tokens": tr_mock_to["measured_total_tokens"],
                },
                "deliberate_15b_to_3b_model_substitution": sub_caught,
            },
        }
        output_json.parent.mkdir(parents=True, exist_ok=True)
        raw = (json.dumps(report, indent=2, sort_keys=True) + "\n").encode("utf-8")
        output_json.write_bytes(raw)
        report["output_sha256"] = hashlib.sha256(raw).hexdigest()
        return report
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


if __name__ == "__main__":
    res = run_live_calibration_validation()
    print(json.dumps({
        "held_out_s2_bench_tasks_exposed": res["held_out_s2_bench_tasks_exposed"],
        "live_exercises_count": len(res["live_calibration_exercises"]),
        "all_exercises_succeeded": all(e["primary_success"] for e in res["live_calibration_exercises"]),
        "token_parity_summary": res["live_inference_token_parity_summary"],
        "mocked_fault_injection_checks": res["mocked_fault_injection_checks"],
        "output_sha256": res["output_sha256"],
    }, indent=2))
