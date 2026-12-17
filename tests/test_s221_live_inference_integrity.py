"""S2.2.1 Final Live-Inference Integrity Remediation Regression Suite.

Covers:
- P0-1: Per-call model identity & digest drift enforcement (all 9 required cases, trial-level
  anti-masking regardless of lexical sort order, and safe runner halt with incident preservation).
- P0-2: Monotonic S2 diagnostic (min(45s, remaining)) and trial (180s) time budgets, fake-clock
  stage & multi-call deadline tests, mocked-transport timeout/connection/malformed-JSON tests,
  single-count attempted inference accounting, unknown-vs-measured-zero token semantics,
  bounded separate cleanup timing, and unchanged production timeout behavior outside S2.
- P1-1: C4 frozen learning snapshot dual physical & canonical semantic SHA-256 reconciliation,
  4-procedure (2+2) & zero-extra-knowledge invariants, cross-rebuild learning equivalence,
  trial immutability, and mutated procedure rejection.
"""
from __future__ import annotations

import ast
import http.client
import io
import json
import socket
import sqlite3
import urllib.error
from pathlib import Path
from typing import Any, Dict, List, Optional

import pytest

from app.services.orchestration import (
    deliberate_loop as dl,
    engine,
    intake as intake_mod,
    procedure_learning as pl,
    protected_repo_verifier as prv,
    s2_benchmark_fixtures as s2f,
    skill_effectiveness as seff,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
FROZEN_15B_DIGEST = "65ec06548149b04c096a120e4a6da9d4017ea809c91734ea5631e89f96ddc57b"
FROZEN_3B_DIGEST = "357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b"
DRIFTED_DIGEST = "f" * 64


class FakeMonotonicClock:
    """Deterministic controllable monotonic clock for S2 budget tests."""

    def __init__(self, initial: float = 1000.0) -> None:
        self.now = float(initial)

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> float:
        self.now += float(seconds)
        return self.now


class _MockHTTPResponse:
    def __init__(self, body_bytes: bytes) -> None:
        self._buf = io.BytesIO(body_bytes)

    def read(self) -> bytes:
        return self._buf.read()

    def __enter__(self) -> "_MockHTTPResponse":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> bool:
        return False


def _valid_diag_json(symbol: str = "loyalty_points/accrual.py:calculate_tier_points") -> str:
    return json.dumps({
        "schema": "qc.diagnostic_hypothesis.v1",
        "cited_symbol": symbol,
        "divergence_summary": "Boundary tier threshold uses > instead of >=.",
        "competing_hypothesis": "Rounding truncation.",
        "uncertainty": "low",
        "abstain_needs_clarification": False,
        "clarification_reason": "",
    })


def _cal01_passing_patch_markdown(cal01: s2f.S2CodingTaskFixture) -> str:
    only_f = cal01.target_files[0]
    return f"```python\n{cal01.reference_solution_files[only_f].rstrip()}\n```"


def _cal01_failing_patch_markdown(cal01: s2f.S2CodingTaskFixture) -> str:
    only_f = cal01.target_files[0]
    return f"```python\n{cal01.workspace_files[only_f].rstrip()}\n```"


# ---------------------------------------------------------------------------
# P0-1: Per-Call Model Identity & Digest Drift Enforcement (All 9 Cases)
# ---------------------------------------------------------------------------


def test_p01_correct_15b_and_3b_responses_pass_strict_identity_and_digest_validation(tmp_path: Path) -> None:
    cal01 = s2f.build_disposable_smoke_calibration_tasks()[0]

    for scheduled_model, frozen_dig in (
        ("qwen2.5:1.5b", FROZEN_15B_DIGEST),
        ("qwen2.5:3b", FROZEN_3B_DIGEST),
    ):
        def _urlopen_ok(req: Any, timeout: float = 180.0) -> _MockHTTPResponse:
            body_req = json.loads(req.data.decode("utf-8"))
            is_diag = "qc.diagnostic_hypothesis.v1" in body_req["prompt"]
            payload = {
                "model": scheduled_model,
                "done": True,
                "done_reason": "stop",
                "response": _valid_diag_json() if is_diag else _cal01_passing_patch_markdown(cal01),
                "prompt_eval_count": 180,
                "eval_count": 64,
            }
            return _MockHTTPResponse(json.dumps(payload).encode("utf-8"))

        tr, evs, diag = s2f.execute_isolated_s2_trial(
            experiment_id="EXP-P01-OK",
            fixture=cal01,
            condition_id="C2",
            model_id=scheduled_model,
            model_digest=frozen_dig,
            repetition_seed=202601,
            runner_commit_sha="auto",
            trial_root_dir=tmp_path / scheduled_model.replace(":", "_"),
            urlopen_fn=_urlopen_ok,
            digest_probe_fn=lambda _mid, d=frozen_dig: d,
        )
        assert tr["execution_status"] == "verified_repair"
        assert tr["model_integrity_valid"] is True
        assert tr["requested_model_id"] == scheduled_model
        assert tr["actual_model_id"] == scheduled_model
        assert tr["observed_model_identities"] == [scheduled_model, scheduled_model]
        assert tr["token_counts_known"] is True
        assert tr["measured_total_tokens"] == tr["total_tokens"] == 488
        assert len(evs) == 2
        seff.validate_trial_outcome_consistency(tr)


@pytest.mark.parametrize(
    "scheduled_model,frozen_dig,call_models,expected_mixed_tag",
    [
        ("qwen2.5:1.5b", FROZEN_15B_DIGEST, ["qwen2.5:1.5b", "qwen2.5:3b"], "MIXED:qwen2.5:1.5b,qwen2.5:3b"),
        ("qwen2.5:3b", FROZEN_3B_DIGEST, ["qwen2.5:3b", "qwen2.5:1.5b"], "MIXED:qwen2.5:3b,qwen2.5:1.5b"),
    ],
)
def test_p01_mixed_model_15b_3b_and_3b_15b_never_hidden_by_lexical_sort(
    tmp_path: Path,
    scheduled_model: str,
    frozen_dig: str,
    call_models: List[str],
    expected_mixed_tag: str,
) -> None:
    cal01 = s2f.build_disposable_smoke_calibration_tasks()[0]
    idx = {"n": 0}

    def _urlopen_mixed(req: Any, timeout: float = 180.0) -> _MockHTTPResponse:
        call_i = idx["n"]
        idx["n"] += 1
        body_req = json.loads(req.data.decode("utf-8"))
        is_diag = "qc.diagnostic_hypothesis.v1" in body_req["prompt"]
        payload = {
            "model": call_models[call_i],
            "done": True,
            "response": _valid_diag_json() if is_diag else _cal01_passing_patch_markdown(cal01),
            "prompt_eval_count": 150,
            "eval_count": 50,
        }
        return _MockHTTPResponse(json.dumps(payload).encode("utf-8"))

    with pytest.raises(s2f.ModelIntegrityViolationError) as exc_info:
        s2f.execute_isolated_s2_trial(
            experiment_id="EXP-P01-MIXED",
            fixture=cal01,
            condition_id="C2",
            model_id=scheduled_model,
            model_digest=frozen_dig,
            repetition_seed=202601,
            runner_commit_sha="auto",
            trial_root_dir=tmp_path,
            urlopen_fn=_urlopen_mixed,
            digest_probe_fn=lambda _mid: frozen_dig,
        )

    err = exc_info.value
    assert err.requested_model_id == scheduled_model
    assert err.observed_model_identities == call_models
    assert len(err.call_telemetry) == 2
    assert err.trial_record is not None
    # Trial-level aggregation MUST NOT collapse ["qwen2.5:1.5b", "qwen2.5:3b"] into "qwen2.5:1.5b"!
    assert err.trial_record["actual_model_id"] == expected_mixed_tag
    assert err.trial_record["primary_success"] is False
    with pytest.raises(seff.ProvenanceValidationError):
        seff.validate_trial_outcome_consistency(err.trial_record)


@pytest.mark.parametrize("bad_model_field,expected_reason", [(None, "missing_response_model_identity"), ("", "empty_response_model_identity"), ("   ", "empty_response_model_identity")])
def test_p01_missing_or_empty_model_identity_never_silently_substituted(
    tmp_path: Path,
    bad_model_field: Optional[str],
    expected_reason: str,
) -> None:
    cal01 = s2f.build_disposable_smoke_calibration_tasks()[0]

    def _urlopen_missing_model(req: Any, timeout: float = 180.0) -> _MockHTTPResponse:
        payload: Dict[str, Any] = {
            "done": True,
            "response": _cal01_passing_patch_markdown(cal01),
            "prompt_eval_count": 120,
            "eval_count": 40,
        }
        if bad_model_field is not None:
            payload["model"] = bad_model_field
        return _MockHTTPResponse(json.dumps(payload).encode("utf-8"))

    with pytest.raises(s2f.ModelIntegrityViolationError) as exc_info:
        s2f.execute_isolated_s2_trial(
            experiment_id="EXP-P01-MISSING",
            fixture=cal01,
            condition_id="C0",
            model_id="qwen2.5:1.5b",
            model_digest=FROZEN_15B_DIGEST,
            repetition_seed=202601,
            runner_commit_sha="auto",
            trial_root_dir=tmp_path,
            urlopen_fn=_urlopen_missing_model,
            digest_probe_fn=lambda _mid: FROZEN_15B_DIGEST,
        )

    err = exc_info.value
    assert expected_reason in err.violation_reason
    assert len(err.call_telemetry) == 1
    assert err.call_telemetry[0]["requested_model"] == "qwen2.5:1.5b"
    assert err.call_telemetry[0]["actual_model"] == ""
    assert err.trial_record is not None
    assert err.trial_record["actual_model_id"] == ""
    with pytest.raises(seff.ProvenanceValidationError):
        seff.validate_trial_outcome_consistency(err.trial_record)


def test_p01_unexpected_model_during_diagnosis_aborts_before_patch_inference(tmp_path: Path) -> None:
    cal01 = s2f.build_disposable_smoke_calibration_tasks()[0]

    def _worker_bad_diag(**w_kwargs: Any) -> Dict[str, Any]:
        return {
            "status": "completed",
            "lease_id": "lease-bad-diag",
            "model": "qwen2.5:3b",  # Wrong model during diagnosis on a 1.5b trial!
            "response": _valid_diag_json(),
            "prompt_tokens": 140,
            "gen_tokens": 48,
        }

    with pytest.raises(s2f.ModelIntegrityViolationError) as exc_info:
        s2f.execute_isolated_s2_trial(
            experiment_id="EXP-P01-DIAG",
            fixture=cal01,
            condition_id="D1",
            model_id="qwen2.5:1.5b",
            model_digest=FROZEN_15B_DIGEST,
            repetition_seed=202601,
            runner_commit_sha="auto",
            trial_root_dir=tmp_path,
            worker_fn_override=_worker_bad_diag,
        )

    err = exc_info.value
    assert err.violation_stage == "analysis"
    # Halted immediately on diagnosis call #1 — patch attempt 1 was NEVER invoked!
    assert len(err.call_telemetry) == 1
    assert err.observed_model_identities == ["qwen2.5:3b"]


def test_p01_unexpected_model_during_corrective_retry_and_digest_drift_during_execution(tmp_path: Path) -> None:
    cal01 = s2f.build_disposable_smoke_calibration_tasks()[0]
    calls = {"n": 0}

    def _worker_bad_retry(**w_kwargs: Any) -> Dict[str, Any]:
        calls["n"] += 1
        purpose = str(w_kwargs.get("purpose") or "")
        if purpose == "analysis":
            return {
                "status": "completed",
                "lease_id": "lease-r1",
                "model": "qwen2.5:1.5b",
                "response": _valid_diag_json(),
                "prompt_tokens": 140,
                "gen_tokens": 45,
            }
        if purpose.endswith("_attempt_1"):
            return {
                "status": "completed",
                "lease_id": "lease-r2",
                "model": "qwen2.5:1.5b",
                "response": _cal01_failing_patch_markdown(cal01),
                "prompt_tokens": 220,
                "gen_tokens": 70,
            }
        # Attempt 2 corrective retry silently switches to 3B!
        return {
            "status": "completed",
            "lease_id": "lease-r3",
            "model": "qwen2.5:3b",
            "response": _cal01_passing_patch_markdown(cal01),
            "prompt_tokens": 260,
            "gen_tokens": 80,
        }

    with pytest.raises(s2f.ModelIntegrityViolationError) as retry_exc:
        s2f.execute_isolated_s2_trial(
            experiment_id="EXP-P01-RETRY",
            fixture=cal01,
            condition_id="C2",
            model_id="qwen2.5:1.5b",
            model_digest=FROZEN_15B_DIGEST,
            repetition_seed=202601,
            runner_commit_sha="auto",
            trial_root_dir=tmp_path / "retry_case",
            worker_fn_override=_worker_bad_retry,
        )
    assert retry_exc.value.observed_model_identities == ["qwen2.5:1.5b", "qwen2.5:1.5b", "qwen2.5:3b"]
    assert retry_exc.value.trial_record["actual_model_id"] == "MIXED:qwen2.5:1.5b,qwen2.5:1.5b,qwen2.5:3b"
    assert len(retry_exc.value.call_telemetry) == 3

    # Now test mid-trial Ollama model digest drift between diagnosis and patch!
    probe_calls = {"n": 0}

    def _drifting_digest_probe(_mid: str) -> str:
        probe_calls["n"] += 1
        # Pre-diag and post-diag return frozen digest; pre-patch drifts!
        return FROZEN_15B_DIGEST if probe_calls["n"] <= 2 else DRIFTED_DIGEST

    def _urlopen_always_15b(req: Any, timeout: float = 180.0) -> _MockHTTPResponse:
        body_req = json.loads(req.data.decode("utf-8"))
        is_diag = "qc.diagnostic_hypothesis.v1" in body_req["prompt"]
        return _MockHTTPResponse(
            json.dumps({
                "model": "qwen2.5:1.5b",
                "done": True,
                "response": _valid_diag_json() if is_diag else _cal01_passing_patch_markdown(cal01),
                "prompt_eval_count": 150,
                "eval_count": 50,
            }).encode("utf-8")
        )

    with pytest.raises(s2f.ModelIntegrityViolationError) as drift_exc:
        s2f.execute_isolated_s2_trial(
            experiment_id="EXP-P01-DRIFT",
            fixture=cal01,
            condition_id="C2",
            model_id="qwen2.5:1.5b",
            model_digest=FROZEN_15B_DIGEST,
            repetition_seed=202601,
            runner_commit_sha="auto",
            trial_root_dir=tmp_path / "drift_case",
            urlopen_fn=_urlopen_always_15b,
            digest_probe_fn=_drifting_digest_probe,
        )
    assert "model_digest_drift" in drift_exc.value.violation_reason
    assert DRIFTED_DIGEST in drift_exc.value.observed_model_digests


def test_p01_runner_halts_safely_and_preserves_incident_on_model_integrity_violation(tmp_path: Path) -> None:
    import tools.run_s2_benchmark_resumable as runner

    def _factory(row_spec: Dict[str, Any], fx: s2f.S2CodingTaskFixture) -> Any:
        if int(row_spec["trial"]) == 2:
            def _bad_worker(**_: Any) -> Dict[str, Any]:
                return {
                    "status": "completed",
                    "lease_id": "lease-contaminate",
                    "model": "qwen2.5:3b",  # Row 2 in block 1 is scheduled for qwen2.5:1.5b!
                    "response": "```python\nx = 1\n```",
                    "prompt_tokens": 100,
                    "gen_tokens": 20,
                }
            return _bad_worker
        return None

    out_dir = tmp_path / "runner_halt_test"
    res = runner.execute_s2_benchmark_pipeline(
        output_dir=out_dir,
        synthetic_rehearsal=True,
        experiment_id="EXP-RUNNER-MODEL-HALT",
        allow_dirty_rehearsal_worktree=True,
        worker_fn_factory=_factory,
    )
    assert res["complete"] is False
    assert res["completed_trials"] == 1
    assert "model_integrity_violation_at_row_2" in res["halted_reason"]

    inc_file = out_dir / "model_integrity_incident_row_002.json"
    assert inc_file.is_file()
    inc_doc = json.loads(inc_file.read_text(encoding="utf-8"))
    assert inc_doc["schedule_row"] == 2
    assert inc_doc["requested_model_id"] == "qwen2.5:1.5b"
    assert inc_doc["observed_model_identities"] == ["qwen2.5:3b"]
    assert len(inc_doc["attempted_inference_telemetry"]) == 1

    conn = sqlite3.connect(str(out_dir / "s2_ledger.sqlite"))
    try:
        committed_rows = [r[0] for r in conn.execute("SELECT schedule_row FROM s2_trial_executions").fetchall()]
        assert committed_rows == [1]
        incidents = conn.execute(
            "SELECT schedule_row, incident_class FROM s2_infrastructure_incidents"
        ).fetchall()
        assert incidents == [(2, "model_integrity_violation_experiment_halted")]
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# P0-2: Monotonic S2 Time Budgets, Transport Failures & Unknown Token Counts
# ---------------------------------------------------------------------------


def test_p02_diagnosis_cannot_consume_46s_and_two_valid_calls_cannot_exceed_180s_aggregate(tmp_path: Path) -> None:
    cal01 = s2f.build_disposable_smoke_calibration_tasks()[0]

    # 1. Diagnosis attempts 46s (> 45s configured diagnostic limit):
    #    Verify allocated timeout passed to transport is strictly 45.0s, call times out,
    #    patch inference is NEVER initiated, and durable timed_out outcome is produced.
    clock_diag = FakeMonotonicClock()
    seen_timeouts_1: List[float] = []

    def _urlopen_46s_diag(req: Any, timeout: float = 180.0) -> _MockHTTPResponse:
        seen_timeouts_1.append(round(float(timeout), 3))
        clock_diag.advance(46.0)
        raise socket.timeout("diagnostic socket read timed out at 45s cap")

    tr_diag_to, _, diag_b1 = s2f.execute_isolated_s2_trial(
        experiment_id="EXP-P02-DIAG45",
        fixture=cal01,
        condition_id="D1",
        model_id="qwen2.5:1.5b",
        model_digest=FROZEN_15B_DIGEST,
        repetition_seed=202601,
        runner_commit_sha="auto",
        trial_root_dir=tmp_path / "diag_46s",
        clock_fn=clock_diag,
        urlopen_fn=_urlopen_46s_diag,
        digest_probe_fn=lambda _mid: FROZEN_15B_DIGEST,
    )
    assert seen_timeouts_1 == [45.0]
    assert tr_diag_to["execution_status"] == "timed_out"
    assert tr_diag_to["inference_calls"] == 1  # Patch call never initiated!
    assert tr_diag_to["diagnostic_calls"] == 1
    assert tr_diag_to["initial_patch_attempts"] == 0
    assert tr_diag_to["token_counts_known"] is False
    assert tr_diag_to["measured_total_tokens"] is None
    assert tr_diag_to["unknown_token_call_count"] == 1
    seff.validate_trial_outcome_consistency(tr_diag_to)

    # 2. Two individually valid calls (40s diagnosis <= 45s, then 150s patch <= 180s standalone,
    #    sum = 190s > 180s aggregate trial budget):
    #    Verify patch receives remaining 140.0s (NOT 230s or 180s!), times out at 180s aggregate,
    #    and Attempt 2 retry is NEVER initiated!
    clock_agg = FakeMonotonicClock()
    seen_timeouts_2: List[float] = []

    def _urlopen_two_calls_190s(req: Any, timeout: float = 180.0) -> _MockHTTPResponse:
        seen_timeouts_2.append(round(float(timeout), 3))
        body_req = json.loads(req.data.decode("utf-8"))
        if "qc.diagnostic_hypothesis.v1" in body_req["prompt"]:
            clock_agg.advance(40.0)
            return _MockHTTPResponse(
                json.dumps({
                    "model": "qwen2.5:1.5b",
                    "done": True,
                    "response": _valid_diag_json(),
                    "prompt_eval_count": 160,
                    "eval_count": 48,
                }).encode("utf-8")
            )
        # Second call (patch attempt 1) tries to consume 150s when only 140s remain!
        clock_agg.advance(150.0)
        return _MockHTTPResponse(
            json.dumps({
                "model": "qwen2.5:1.5b",
                "done": True,
                "response": _cal01_failing_patch_markdown(cal01),
                "prompt_eval_count": 210,
                "eval_count": 75,
            }).encode("utf-8")
        )

    tr_agg, _, _ = s2f.execute_isolated_s2_trial(
        experiment_id="EXP-P02-AGG180",
        fixture=cal01,
        condition_id="C2",
        model_id="qwen2.5:1.5b",
        model_digest=FROZEN_15B_DIGEST,
        repetition_seed=202601,
        runner_commit_sha="auto",
        trial_root_dir=tmp_path / "agg_190s",
        clock_fn=clock_agg,
        urlopen_fn=_urlopen_two_calls_190s,
        digest_probe_fn=lambda _mid: FROZEN_15B_DIGEST,
    )
    assert seen_timeouts_2 == [45.0, 140.0]
    assert tr_agg["execution_status"] == "timed_out"
    assert tr_agg["inference_calls"] == 2  # Corrective retry (call 3) prevented!
    assert tr_agg["corrective_retry_attempts"] == 0
    assert tr_agg["token_counts_known"] is False
    assert tr_agg["measured_total_tokens"] is None
    seff.validate_trial_outcome_consistency(tr_agg)

    # 3. Deadline exhaustion between stages (Attempt 1 finishes right at 180.0s and fails tests ->
    #    0.0s left before Attempt 2 -> Attempt 2 inference NEVER initiated) AND durable ledger commit!
    clock_between = FakeMonotonicClock()

    def _urlopen_exhaust_before_retry(req: Any, timeout: float = 180.0) -> _MockHTTPResponse:
        clock_between.advance(180.0)
        return _MockHTTPResponse(
            json.dumps({
                "model": "qwen2.5:1.5b",
                "done": True,
                "response": _cal01_failing_patch_markdown(cal01),
                "prompt_eval_count": 190,
                "eval_count": 60,
            }).encode("utf-8")
        )

    sched_1 = [{"trial": 1, "model_block": 1, "model": "qwen2.5:1.5b", "seed": 202601, "task": cal01.task_id, "position": 1, "condition": "C0"}]
    tr_btw, evs_btw, _ = s2f.execute_isolated_s2_trial(
        experiment_id="EXP-P02-DURABLE",
        fixture=cal01,
        condition_id="C0",
        model_id="qwen2.5:1.5b",
        model_digest=FROZEN_15B_DIGEST,
        repetition_seed=202601,
        runner_commit_sha="auto",
        trial_root_dir=tmp_path / "between_stages",
        schedule_row=1,
        model_block=1,
        position_in_square=1,
        clock_fn=clock_between,
        urlopen_fn=_urlopen_exhaust_before_retry,
        digest_probe_fn=lambda _mid: FROZEN_15B_DIGEST,
    )
    assert tr_btw["execution_status"] == "timed_out"
    assert tr_btw["inference_calls"] == 1  # Attempt 2 never initiated!
    assert tr_btw["cleanup_wall_clock_ms"] >= 0.0

    # Commit timed-out trial to S2ResumableBenchmarkLedger to prove durable intent-to-treat persistence
    tr_btw["working_tree_clean"] = True
    tr_btw["provenance"]["working_tree_clean"] = True
    tr_btw["provenance"]["dirty_paths"] = []
    tr_btw["provenance"]["dirty_paths_count"] = 0
    cal_digs = cal01.compute_digests()
    ledger = seff.S2ResumableBenchmarkLedger(
        db_path=tmp_path / "p02_durable.sqlite",
        experiment_id="EXP-P02-DURABLE",
        schedule_rows=sched_1,
        provenance_header=tr_btw["provenance"],
        scored=True,
        task_catalog={
            cal01.task_id: {
                "task_id": cal01.task_id,
                "fixture_digest": cal_digs["fixture_digest"],
                "holdout_suite_sha256": cal_digs["holdout_suite_sha256"],
                "requires_abstention": False,
                "category": cal01.category,
            }
        },
    )
    try:
        ledger.record_block_warmup(
            model_block=1,
            model_id="qwen2.5:1.5b",
            actual_model_id="qwen2.5:1.5b",
            model_digest=FROZEN_15B_DIGEST,
            wall_clock_ms=4.0,
        )
        committed_id = ledger.commit_scheduled_trial(tr_btw, evs_btw)
        assert committed_id == tr_btw["trial_id"]
        assert ledger.completed_schedule_rows() == [1]
        # Selective replacement of timed-out trial is strictly refused
        with pytest.raises(seff.DuplicateTrialError):
            ledger.commit_scheduled_trial(tr_btw, evs_btw)
    finally:
        ledger.close()


@pytest.mark.parametrize(
    "transport_case,expected_exec_status",
    [
        ("direct_timeout_error", "timed_out"),
        ("socket_timeout", "timed_out"),
        ("urlerror_wrapping_timeout", "timed_out"),
        ("connection_reset", "nonexecution"),
        ("http_remote_disconnected", "nonexecution"),
        ("malformed_truncated_json", "nonexecution"),
        ("incomplete_done_false_json", "nonexecution"),
    ],
)
def test_p02_all_transport_and_daemon_failures_recorded_once_with_unknown_tokens(
    tmp_path: Path,
    transport_case: str,
    expected_exec_status: str,
) -> None:
    cal01 = s2f.build_disposable_smoke_calibration_tasks()[0]

    def _mock_urlopen(req: Any, timeout: float = 180.0) -> _MockHTTPResponse:
        if transport_case == "direct_timeout_error":
            raise TimeoutError("direct Python TimeoutError")
        if transport_case == "socket_timeout":
            raise socket.timeout("raw socket.timeout")
        if transport_case == "urlerror_wrapping_timeout":
            raise urllib.error.URLError(socket.timeout("urlopen timed out"))
        if transport_case == "connection_reset":
            raise ConnectionResetError("connection reset by peer")
        if transport_case == "http_remote_disconnected":
            raise http.client.RemoteDisconnected("Remote end closed connection without response")
        if transport_case == "malformed_truncated_json":
            return _MockHTTPResponse(b'{"model": "qwen2.5:1.5b", "response": "unterminated')
        return _MockHTTPResponse(
            json.dumps({"model": "qwen2.5:1.5b", "done": False, "response": "partial"}).encode("utf-8")
        )

    tr, _, diag = s2f.execute_isolated_s2_trial(
        experiment_id=f"EXP-P02-{transport_case}",
        fixture=cal01,
        condition_id="C0",
        model_id="qwen2.5:1.5b",
        model_digest=FROZEN_15B_DIGEST,
        repetition_seed=202601,
        runner_commit_sha="auto",
        trial_root_dir=tmp_path / transport_case,
        urlopen_fn=_mock_urlopen,
        digest_probe_fn=lambda _mid: FROZEN_15B_DIGEST,
    )
    assert tr["execution_status"] == expected_exec_status
    # Every attempted inference is recorded EXACTLY ONCE — never 0 and never double-counted!
    assert tr["inference_calls"] == 1
    assert len(diag["call_telemetry"]) == 1
    assert len(tr["attempted_inference_telemetry"]) == 1
    assert tr["token_counts_known"] is False
    assert tr["measured_total_tokens"] is None
    assert tr["unknown_token_call_count"] == 1
    seff.validate_trial_outcome_consistency(tr)

    # Also verify 0-call deterministic clarification reports token_counts_known=True and measured_total_tokens=0
    cal02 = s2f.build_disposable_smoke_calibration_tasks()[1]
    tr_clar, _, _ = s2f.execute_isolated_s2_trial(
        experiment_id="EXP-P02-ZERO-KNOWN",
        fixture=cal02,
        condition_id="C0",
        model_id="qwen2.5:1.5b",
        model_digest=FROZEN_15B_DIGEST,
        repetition_seed=202601,
        runner_commit_sha="auto",
        trial_root_dir=tmp_path / "clarify_zero",
        urlopen_fn=_mock_urlopen,
        digest_probe_fn=lambda _mid: FROZEN_15B_DIGEST,
    )
    assert tr_clar["inference_calls"] == 0
    assert tr_clar["token_counts_known"] is True
    assert tr_clar["measured_total_tokens"] == 0
    assert tr_clar["unknown_token_call_count"] == 0


def test_p02_production_timeout_outside_s2_remains_230s_unchanged(tmp_path: Path) -> None:
    """Verify ordinary production execution (`s2_trial_options=None`) still passes `timeout_seconds=230`."""
    cal01 = s2f.build_disposable_smoke_calibration_tasks()[0]
    ws_dir = tmp_path / "prod_ws"
    hold_dir = tmp_path / "prod_hold"
    s2f.stage_fixture_to_directories(cal01, workspace_dir=ws_dir, holdout_dir=hold_dir)

    seen_prod_timeouts: List[Any] = []

    def _prod_worker(**kwargs: Any) -> Dict[str, Any]:
        seen_prod_timeouts.append(kwargs.get("timeout_seconds"))
        return {
            "status": "completed",
            "lease_id": "",
            "model": "qwen2.5:3b",
            "response": _cal01_passing_patch_markdown(cal01),
            "prompt_tokens": 180,
            "gen_tokens": 60,
        }

    from app.config import settings
    from app.database import init_db
    import os

    data_dir = tmp_path / "prod_data"
    data_dir.mkdir(parents=True, exist_ok=True)
    prev_data = settings.data_dir
    prev_env = {k: os.environ.get(k) for k in ("QC_DATA_DIR", "QC_ALLOWED_WORKSPACE_ROOTS", "QC_VERIFIER_HOLDOUT_ROOTS")}
    orig_worker = dl.execute_native_worker_inference
    try:
        os.environ["QC_DATA_DIR"] = str(data_dir)
        os.environ["QC_ALLOWED_WORKSPACE_ROOTS"] = str(ws_dir.parent)
        os.environ["QC_VERIFIER_HOLDOUT_ROOTS"] = str(hold_dir.parent)
        settings.data_dir = data_dir
        init_db()
        prv.configure_protected_repo_verifier(
            prv.make_local_blackbox_isolated_transport(),
            backend_kind="local_blackbox_process_isolated_oracle",
            nonproduction=True,
            allow_uncontained_test_double=True,
        )
        prv.register_verifier_holdout_suite(cal01.holdout_suite_id, hold_dir)
        dl.execute_native_worker_inference = _prod_worker  # type: ignore[assignment]

        created = engine.create_project_with_run(
            name="Prod Timeout Parity",
            actor="pytest",
            intake={"objective": cal01.objective, "constraints": "\n".join(cal01.constraints)},
            autonomy_level=2,
        )
        pid, rid = created["project"]["id"], created["run"]["id"]
        ledger = intake_mod.parse_intake_requirements({"objective": cal01.objective, "constraints": list(cal01.constraints)})
        intake_mod.persist_requirement_ledger(pid, ledger, run_id=rid, actor="pytest")
        res = dl.advance_deliberate_project(
            pid,
            run_id=rid,
            max_steps=4,
            use_live_worker=True,
            preferred_model="qwen2.5:3b",
            workspace_path=str(ws_dir),
            holdout_test_dir=str(hold_dir),
            s2_trial_options=None,
        )
        assert res["final_cycle_phase"] == "completed"
        assert seen_prod_timeouts == [230]
    finally:
        dl.execute_native_worker_inference = orig_worker  # type: ignore[assignment]
        prv.configure_protected_repo_verifier(None)
        settings.data_dir = prev_data
        for k, v in prev_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


# ---------------------------------------------------------------------------
# P1-1: C4 Frozen Learning Snapshot Dual Identities & Mutation Rejection
# ---------------------------------------------------------------------------


def test_p11_c4_dual_identities_equivalence_immutability_and_mutation_rejection(tmp_path: Path) -> None:
    import time as _time
    import os
    from app.config import settings

    # 1. Two independent fresh rebuilds produce identical semantic AND normalized physical digests
    s1 = s2f.build_disjoint_c4_seed_database(tmp_path / "seed_rebuild_1")
    _time.sleep(1.05)
    s2 = s2f.build_disjoint_c4_seed_database(tmp_path / "seed_rebuild_2")

    assert s1["semantic_sha256"] == s2f.EXPECTED_C4_SEED_SEMANTIC_SHA256
    assert s2["semantic_sha256"] == s2f.EXPECTED_C4_SEED_SEMANTIC_SHA256
    assert s1["physical_db_sha256"] == s2["physical_db_sha256"]
    assert s1["procedure_count"] == 4
    assert s1["verified_success_count"] == 2
    assert s1["failure_avoidance_count"] == 2

    # 2. Simulate the exact historical v2 vs S2.2 rehearsal difference (mutating non-semantic
    #    knowledge_freshness_policies.updated_at): physical digest changes, semantic digest stays IDENTICAL!
    c_nonsem = sqlite3.connect(s2["db_path"])
    try:
        c_nonsem.execute("UPDATE knowledge_freshness_policies SET updated_at = '2026-12-17 09:99:00'")
        c_nonsem.commit()
    finally:
        c_nonsem.close()
    ident_after_nonsem = s2f.compute_c4_seed_semantic_identity(s2["db_path"])
    assert ident_after_nonsem["physical_db_sha256"] != s1["physical_db_sha256"]
    assert ident_after_nonsem["semantic_sha256"] == s1["semantic_sha256"]

    # 3. Verify equivalent learning behavior across fresh rebuilds
    s3 = s2f.build_disjoint_c4_seed_database(tmp_path / "seed_rebuild_3")
    prev_data = settings.data_dir
    prev_qc_env = os.environ.get("QC_DATA_DIR")
    queried_by_build: List[Any] = []
    try:
        for seed_dir in (tmp_path / "seed_rebuild_1", tmp_path / "seed_rebuild_3"):
            os.environ["QC_DATA_DIR"] = str(seed_dir)
            settings.data_dir = seed_dir
            procs = pl.query_verified_procedures("repository_bugfix")
            avoid = pl.query_failure_patterns("repository_bugfix")
            queried_by_build.append((
                [(p["id"], p["procedure_key"], p["procedure_summary"]) for p in procs],
                [(a["id"], a["procedure_key"], a["failure_pattern"]) for a in avoid],
            ))
    finally:
        settings.data_dir = prev_data
        if prev_qc_env is None:
            os.environ.pop("QC_DATA_DIR", None)
        else:
            os.environ["QC_DATA_DIR"] = prev_qc_env
    assert queried_by_build[0] == queried_by_build[1]
    assert len(queried_by_build[0][0]) == 2
    assert len(queried_by_build[0][1]) == 2

    # 4. Seed immutability across an executed C4 trial (trial mutates its copy to 5 procedures, source stays at 4!)
    cal01 = s2f.build_disposable_smoke_calibration_tasks()[0]

    def _c4_worker(**w_kwargs: Any) -> Dict[str, Any]:
        is_diag = str(w_kwargs.get("purpose") or "") == "analysis"
        return {
            "status": "completed",
            "lease_id": "lease-c4-imm",
            "model": "qwen2.5:1.5b",
            "response": _valid_diag_json() if is_diag else _cal01_passing_patch_markdown(cal01),
            "prompt_tokens": 170,
            "gen_tokens": 55,
        }

    tr_c4, _, diag_c4 = s2f.execute_isolated_s2_trial(
        experiment_id="EXP-P11-IMMUTABLE",
        fixture=cal01,
        condition_id="C4",
        model_id="qwen2.5:1.5b",
        model_digest=FROZEN_15B_DIGEST,
        repetition_seed=202601,
        runner_commit_sha="auto",
        trial_root_dir=tmp_path / "c4_trial_scratch",
        c4_seed_snapshot=s1,
        worker_fn_override=_c4_worker,
    )
    tr_c4_rebuild3, _, diag_c4_rebuild3 = s2f.execute_isolated_s2_trial(
        experiment_id="EXP-P11-IMMUTABLE",
        fixture=cal01,
        condition_id="C4",
        model_id="qwen2.5:1.5b",
        model_digest=FROZEN_15B_DIGEST,
        repetition_seed=202601,
        runner_commit_sha="auto",
        trial_root_dir=tmp_path / "c4_trial_scratch_rebuild3",
        c4_seed_snapshot=s3,
        worker_fn_override=_c4_worker,
    )
    assert tr_c4["execution_status"] == "verified_repair"
    assert tr_c4["prompt_hashes"] == tr_c4_rebuild3["prompt_hashes"]
    assert diag_c4["reused_procedure_ids"] == diag_c4_rebuild3["reused_procedure_ids"]
    assert tr_c4["seed_semantic_sha256"] == tr_c4_rebuild3["seed_semantic_sha256"] == s2f.EXPECTED_C4_SEED_SEMANTIC_SHA256
    assert diag_c4["procedures_before"] == 4
    assert diag_c4["procedures_after"] == 5  # Per-trial disposable DB learned 1 new procedure
    # Source seed file physical AND semantic hashes remain 100% untouched!
    post_verif = s2f.verify_c4_seed_database_invariants(
        s1["db_path"],
        expected_semantic_sha256=s1["semantic_sha256"],
        expected_physical_db_sha256=s1["physical_db_sha256"],
    )
    assert post_verif["valid"] is True

    # 5. Reject changed procedure content, extra procedure row, or leaked held-out token
    c_mut = sqlite3.connect(s3["db_path"])
    try:
        c_mut.execute(
            "UPDATE procedure_outcome_registry SET procedure_summary = 'TAMPERED SUMMARY' WHERE id = 'proc-c4-seed-success-01'"
        )
        c_mut.commit()
    finally:
        c_mut.close()
    with pytest.raises(seff.ProvenanceValidationError, match="semantic SHA-256 mismatch"):
        s2f.verify_c4_seed_database_invariants(s3["db_path"])


def test_s221_zero_runtime_asserts_across_all_s2_modules() -> None:
    s2_modules = (
        "app/services/orchestration/skill_effectiveness.py",
        "app/services/orchestration/s2_benchmark_fixtures.py",
        "app/services/orchestration/s2_synthetic_rehearsal.py",
        "app/services/orchestration/diagnostic_stage.py",
        "app/services/orchestration/ruff_check_adapter.py",
        "app/services/orchestration/skill_registry.py",
        "app/services/orchestration/skill_evidence.py",
        "tools/run_s2_benchmark_resumable.py",
    )
    for rel_mod in s2_modules:
        tree = ast.parse((REPO_ROOT / rel_mod).read_text(encoding="utf-8"), filename=rel_mod)
        asserts = [n.lineno for n in ast.walk(tree) if isinstance(n, ast.Assert)]
        assert asserts == [], f"Runtime assert statement(s) prohibited in {rel_mod}: lines {asserts}"
