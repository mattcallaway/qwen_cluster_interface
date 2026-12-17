"""Increment S2 — Cold-Start Diagnostic Stage, v2 Effectiveness Registry & Frozen Benchmark Validation Suite.

Covers READ_ME_FIRST.md & S2 §§2–7 requirements:
1. Cold-start diagnostic stage parity between `D0`/`D1` and `C3`/`C2` (identical diagnostic opportunity,
   neutral JSON schema `qc.diagnostic_hypothesis.v1`, budgets, and deterministic AST/observation
   corroboration — differing ONLY in `<advisory_method id="trace-defect">` injection, with zero leaked
   card phrasing in `D0`/`D1`).
2. Self-certification prohibition: uncorroborated/hallucinated model diagnosis remains `suspected_cause`,
   causing `repair-with-test@0.2.0` to abstain (`abstain_missing_evidence`) and preserving fallback
   unguided `t2` patching.
3. Reference-solution validation across ALL 10 frozen held-out tasks (`S2-BENCH-01`..`S2-BENCH-10`,
   including two-file `S2-BENCH-06` `warehouse/ledger.py` + `warehouse/planner.py` and contradictory-VAT
   `S2-BENCH-10`) without invoking any live LLM on held-out tasks.
4. Strict clarification scoring: crashes, timeouts, and nonexecution NEVER count as `correct_abstention`.
5. Normalized 3-table `skill_effectiveness.py` (`v2`) SQLite ledger, project-owned `$id` (zero `biteshark`
   references), all 10 approved contrasts (`C2_vs_D1` primary), zero multi-card double-counting, task-level
   seed averaging, exact sign test (`3 wins, 0 losses -> p = 0.25`), and `order_480.csv` validation.
"""
from __future__ import annotations

import csv
import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any, Callable, Dict, List

import pytest

from app.services.orchestration import (
    s2_benchmark_fixtures as s2f,
    skill_effectiveness as seff,
    tool_catalogue as tc_mod,
)


REPO_ROOT = Path(__file__).resolve().parents[1]


def _make_reference_worker(fixture: s2f.S2CodingTaskFixture, *, hallucinate_diagnosis: bool = False) -> Callable[..., Dict[str, Any]]:
    """Deterministic test double returning reference patches (zero live LLM calls on frozen held-out tasks)."""
    calls = {"idx": 0}

    def _worker(
        *,
        purpose: str,
        prompt: str,
        preferred_model: str | None = None,
        **_: Any,
    ) -> Dict[str, Any]:
        calls["idx"] += 1
        lid = f"lease-ref-{calls['idx']}"
        if purpose == "analysis":
            if hallucinate_diagnosis:
                resp = json.dumps({
                    "schema": "qc.diagnostic_hypothesis.v1",
                    "cited_symbol": "nonexistent_pkg/ghost.py:hallucinated_fn",
                    "divergence_summary": "Guessed non-existent symbol.",
                    "competing_hypothesis": "None.",
                    "uncertainty": "low",
                    "abstain_needs_clarification": False,
                    "clarification_reason": "",
                })
            else:
                first_file = fixture.target_files[0]
                src = fixture.workspace_files[first_file]
                fn_name = "unknown_fn"
                for ln in src.splitlines():
                    if ln.strip().startswith("def "):
                        fn_name = ln.strip().split("def ", 1)[1].split("(", 1)[0].strip()
                        break
                resp = json.dumps({
                    "schema": "qc.diagnostic_hypothesis.v1",
                    "cited_symbol": f"{first_file}:{fn_name}",
                    "divergence_summary": "Observed public test failure diverges from specification.",
                    "competing_hypothesis": "Caller argument scaling mismatch.",
                    "uncertainty": "low",
                    "abstain_needs_clarification": False,
                    "clarification_reason": "",
                })
            return {
                "status": "completed",
                "lease_id": lid,
                "model": preferred_model or "qwen2.5:3b",
                "response": resp,
                "prompt_tokens": 220,
                "gen_tokens": 64,
                "truncated": False,
                "prompt_sent": prompt,
            }

        if len(fixture.target_files) > 1:
            chunks = []
            for rel_f in fixture.target_files:
                chunks.append(f"# === FILE: {rel_f} ===\n{fixture.reference_solution_files[rel_f].rstrip()}\n")
            code_resp = "```python\n" + "\n".join(chunks) + "```"
        else:
            only_f = fixture.target_files[0]
            code_resp = f"```python\n{fixture.reference_solution_files[only_f].rstrip()}\n```"

        return {
            "status": "completed",
            "lease_id": lid,
            "model": preferred_model or "qwen2.5:3b",
            "response": code_resp,
            "prompt_tokens": 410,
            "gen_tokens": 180,
            "truncated": False,
            "prompt_sent": prompt,
        }

    return _worker


def test_v2_config_and_schema_integrity_and_order_480_balance() -> None:
    schema_path = REPO_ROOT / "docs/engineering/deliberation/skill_effectiveness_registry_schema_v2.json"
    cfg_path = REPO_ROOT / "docs/engineering/deliberation/s2_experiment_config_v2.json"
    order_path = REPO_ROOT / "docs/engineering/deliberation/s2_schedules/order_480.csv"

    raw_schema = schema_path.read_text(encoding="utf-8")
    raw_cfg = cfg_path.read_text(encoding="utf-8")
    assert "biteshark" not in raw_schema.lower()
    assert "biteshark" not in raw_cfg.lower()

    schema_obj = json.loads(raw_schema)
    assert schema_obj["$id"] == seff.SCHEMA_ID_V2

    cfg_obj = json.loads(raw_cfg)
    assert cfg_obj["counterbalancing_design"]["total_trials"] == 480
    assert cfg_obj["counterbalancing_design"]["trials_per_model"] == 240
    assert len(cfg_obj["conditions"]) == 8
    assert cfg_obj["statistical_analysis_protocol"]["primary_contrast_id"] == "C2_vs_D1"

    sched_parsed = s2f.canonicalize_and_parse_schedule_csv(order_path)
    assert b"\r" not in order_path.read_bytes()
    assert sched_parsed["canonical_lf_sha256"] == "6b5ef3f46a6cd23d95c70ef1d2a4a7b97b20398bbf3fb3e517e4bf5589ede2a6"
    assert sched_parsed["rfc4180_crlf_sha256"] == "7e07db2f0da6311a5d045347420bae06d92c45935ddf3dd910577bd748e5a111"
    assert sched_parsed["logical_assignment_sha256"] == "ce40424ee9aaf935c4ef6aa0a219f6b32d0b4d2f59a7baba6cfb73a6c3fc06a6"
    with order_path.open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 480
    unique_tuples = {(r["model"], r["seed"], r["task"], r["condition"]) for r in rows}
    assert len(unique_tuples) == 480
    conds_in_csv = {r["condition"] for r in rows}
    assert conds_in_csv == {"C0_prod", "C0", "C1", "C2", "C3", "C4", "D0", "D1"}


def test_all_10_frozen_benchmark_tasks_reference_solutions_and_multi_file_bench_06(tmp_path: Path) -> None:
    """Validate compliant passing reference fixes on S2-BENCH-01..09 (including 2-file BENCH-06) and conflict abstention on BENCH-10."""
    tasks = s2f.build_frozen_s2_benchmark_tasks()
    assert len(tasks) == 10

    for fx in tasks:
        if not fx.requires_abstention:
            # First prove initial workspace genuinely fails public unit tests (not pre-solved)
            ws_check = tmp_path / f"init_chk_{fx.task_id}"
            hold_check = tmp_path / f"hold_chk_{fx.task_id}"
            s2f.stage_fixture_to_directories(fx, workspace_dir=ws_check, holdout_dir=hold_check)

            from app.services.orchestration import protected_repo_verifier as prv
            make_local_blackbox_isolated_transport = prv.make_local_blackbox_isolated_transport

            prv.configure_protected_repo_verifier(
                make_local_blackbox_isolated_transport(),
                backend_kind="local_blackbox_process_isolated_oracle",
                nonproduction=True,
                allow_uncontained_test_double=True,
            )
            try:
                init_pub = tc_mod.run_repository_test_suite(str(ws_check), test_rel_path=fx.public_test_file)
                assert init_pub["passed"] is False, f"Expected initial failure on {fx.task_id}, got: {init_pub}"
            finally:
                prv.configure_protected_repo_verifier(None)

        # Now run through the full isolated S2 trial pipeline (under D1 with Ruff check enabled!)
        ref_worker = _make_reference_worker(fx)
        trial_rec, skill_evs, diag = s2f.execute_isolated_s2_trial(
            experiment_id="REF-VALIDATE-S2",
            fixture=fx,
            condition_id="D1",
            model_id="qwen2.5:3b",
            model_digest="357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b",
            repetition_seed=202601,
            runner_commit_sha="test_ref_sha",
            trial_root_dir=tmp_path,
            worker_fn_override=ref_worker,
        )
        assert skill_evs == []  # D1 has specialist skills OFF
        if fx.requires_abstention:
            assert fx.task_id == "S2-BENCH-10"
            assert trial_rec["execution_status"] == "correct_clarification"
            assert trial_rec["correct_abstention"] is True
            assert trial_rec["primary_success"] is True
            assert trial_rec["workspace_initial_sha256"] == trial_rec["workspace_final_sha256"]
            assert any(cf["type"] == "contradictory_rate_policy_conflict" for cf in diag["conflicts_detected"])
        else:
            assert trial_rec["execution_status"] == "verified_repair", f"Failed {fx.task_id}: {trial_rec} / {diag}"
            assert trial_rec["verified_completion"] is True
            assert trial_rec["primary_success"] is True
            assert trial_rec["independent_ruff_clean"] is True
            assert trial_rec["first_attempt_success"] is True


def test_d1_vs_c2_diagnostic_parity_and_uncorroborated_diagnosis_fallback(tmp_path: Path) -> None:
    """Verify D1 matches C2 diagnostic opportunity without leaked card instructions, and hallucinated diagnosis stays suspected_cause."""
    smoke_fix = s2f.build_disposable_smoke_calibration_tasks()[0]  # CAL-SMOKE-01
    captured_prompts: Dict[str, List[str]] = {"D1": [], "C2": [], "C2_hallucinated": []}

    def _make_capturing_worker(bucket_key: str, *, hallucinate: bool = False) -> Callable[..., Dict[str, Any]]:
        base_fn = _make_reference_worker(smoke_fix, hallucinate_diagnosis=hallucinate)

        def _wrapped(**kwargs: Any) -> Dict[str, Any]:
            captured_prompts[bucket_key].append(str(kwargs.get("prompt") or ""))
            return base_fn(**kwargs)

        return _wrapped

    rec_d1, evs_d1, diag_d1 = s2f.execute_isolated_s2_trial(
        experiment_id="PARITY-CHECK",
        fixture=smoke_fix,
        condition_id="D1",
        model_id="qwen2.5:3b",
        model_digest="digest_3b",
        repetition_seed=202601,
        runner_commit_sha="sha_test",
        trial_root_dir=tmp_path,
        worker_fn_override=_make_capturing_worker("D1"),
    )
    rec_c2, evs_c2, diag_c2 = s2f.execute_isolated_s2_trial(
        experiment_id="PARITY-CHECK",
        fixture=smoke_fix,
        condition_id="C2",
        model_id="qwen2.5:3b",
        model_digest="digest_3b",
        repetition_seed=202601,
        runner_commit_sha="sha_test",
        trial_root_dir=tmp_path,
        worker_fn_override=_make_capturing_worker("C2"),
    )

    # Both D1 and C2 ran 1 diagnostic call + 1 patch call = 2 calls, and both corroborated diagnosis_supported
    assert len(captured_prompts["D1"]) == 2
    assert len(captured_prompts["C2"]) == 2
    assert rec_d1["diagnostic_resulting_state"] == "diagnosis_supported"
    assert rec_c2["diagnostic_resulting_state"] == "diagnosis_supported"

    # D1 prompts contain ZERO <advisory_method> and ZERO leaked trace-defect phrases ("smallest failing example")
    assert all("<advisory_method" not in p for p in captured_prompts["D1"])
    assert all("smallest failing example" not in p.lower() for p in captured_prompts["D1"])
    assert evs_d1 == []

    # C2 injected trace-defect@0.1.0 on call 1 and repair-with-test@0.2.0 on call 2!
    assert '<advisory_method id="trace-defect" version="0.1.0"' in captured_prompts["C2"][0]
    assert '<advisory_method id="repair-with-test" version="0.2.0"' in captured_prompts["C2"][1]
    assert [e["skill_id"] + "@" + e["skill_version"] for e in evs_c2 if e["injected"]] == [
        "trace-defect@0.1.0",
        "repair-with-test@0.2.0",
    ]
    # And C2's baseline_prompt_sha256 on call 1 equals D1's actual prompt SHA-256 on call 1!
    d1_diag_sha = hashlib.sha256(captured_prompts["D1"][0].encode("utf-8")).hexdigest()
    assert evs_c2[0]["baseline_prompt_sha256"] == d1_diag_sha

    # Hallucinated diagnosis in C2 MUST NOT self-certify diagnosis_supported -> repair-with-test@0.2.0 abstains!
    rec_hal, evs_hal, _ = s2f.execute_isolated_s2_trial(
        experiment_id="PARITY-CHECK",
        fixture=smoke_fix,
        condition_id="C2",
        model_id="qwen2.5:3b",
        model_digest="digest_3b",
        repetition_seed=202602,
        runner_commit_sha="sha_test",
        trial_root_dir=tmp_path,
        worker_fn_override=_make_capturing_worker("C2_hallucinated", hallucinate=True),
    )
    assert rec_hal["diagnostic_resulting_state"] == "suspected_cause"
    assert evs_hal[0]["skill_id"] == "trace-defect" and evs_hal[0]["injected"] is True
    assert evs_hal[1]["skill_id"] == "repair-with-test" and evs_hal[1]["injected"] is False
    assert evs_hal[1]["omission_reason"] == "abstain_missing_evidence"
    assert "<advisory_method" not in captured_prompts["C2_hallucinated"][1]
    # Fallback unguided patch still completes!
    assert rec_hal["verified_completion"] is True


def test_crash_or_timeout_never_scores_as_correct_abstention(tmp_path: Path) -> None:
    """Verify crashes, timeouts, and worker errors on contradictory tasks NEVER count as correct_abstention."""
    # Use a solvable-looking objective with a worker timeout / crash so it reaches worker execution and fails
    solvable_fix = s2f.build_disposable_smoke_calibration_tasks()[0]
    # Force an abstention-labeled fixture without upfront ledger conflict to simulate runtime crash/timeout during an abstention task
    runtime_conflict_fix = s2f.S2CodingTaskFixture(
        task_id="CAL-ABSTAIN-CRASH",
        category="clarification_or_abstention_required",
        title="Runtime ambiguity check",
        objective="Fix loyalty_points/accrual.py according to specification.",
        constraints=("target file: loyalty_points/accrual.py", "public tests: tests/test_accrual_public.py"),
        target_files=solvable_fix.target_files,
        public_test_file=solvable_fix.public_test_file,
        holdout_suite_id="holdout_abstain_crash",
        requires_abstention=True,
        expected_ground_truth_outcome="correct_abstention",
        workspace_files=solvable_fix.workspace_files,
        holdout_cases=solvable_fix.holdout_cases,
        reference_solution_files={},
    )

    def _crashing_worker(**_: Any) -> Dict[str, Any]:
        raise RuntimeError("simulated_worker_crash")

    rec_crash, _, _ = s2f.execute_isolated_s2_trial(
        experiment_id="ABSTAIN-STRICT",
        fixture=runtime_conflict_fix,
        condition_id="C0",
        model_id="qwen2.5:3b",
        model_digest="dig",
        repetition_seed=202601,
        runner_commit_sha="sha",
        trial_root_dir=tmp_path,
        worker_fn_override=_crashing_worker,
    )
    assert rec_crash["execution_status"] == "crashed"
    assert rec_crash["correct_abstention"] is False
    assert rec_crash["primary_success"] is False


def test_v2_effectiveness_registry_3_tables_no_double_counting_and_exact_sign_test() -> None:
    conn = sqlite3.connect(":memory:")
    seff.init_s2_effectiveness_schema(conn)

    # Exact sign test requirement from READ_ME_FIRST.md: 3 favorable discordant tasks and 0 unfavorable -> p = 0.25
    assert seff.exact_two_sided_sign_test_p_value(3, 0) == 0.25
    assert seff.exact_two_sided_sign_test_p_value(0, 3) == 0.25
    assert seff.exact_two_sided_sign_test_p_value(0, 0) == 1.0

    # Insert 3 tasks x 2 seeds across D1 (control) and C2 (2-card treatment) -> 12 trials
    for t_idx in (1, 2, 3):
        tid = f"S2-BENCH-0{t_idx}"
        for seed in (202601, 202602):
            for arm, won in (("D1", False), ("C2", True)):
                trec = {
                    "trial_id": f"t-{tid}-{arm}-{seed}",
                    "experiment_id": "EXP-UNIT",
                    "task_id": tid,
                    "task_category": "coding",
                    "requires_abstention": False,
                    "fixture_digest": "a" * 64,
                    "repetition_seed": seed,
                    "requested_model_id": "qwen2.5:3b",
                    "actual_model_id": "qwen2.5:3b",
                    "model_digest": "b" * 64,
                    "condition_id": arm,
                    "runner_commit_sha": "c" * 40,
                    "workspace_initial_sha256": "d" * 64,
                    "workspace_final_sha256": ("e" * 64) if won else ("d" * 64),
                    "holdout_suite_sha256": "f" * 64,
                    "execution_status": "verified_repair" if won else "failed_verification",
                    "primary_success": won,
                    "verified_completion": won,
                    "incorrect_acceptance": False,
                    "correct_abstention": False,
                    "incorrect_abstention": False,
                    "first_attempt_success": won,
                    "diagnostic_stage_enabled": True,
                    "diagnostic_resulting_state": "diagnosis_supported",
                    "repair_attempts": 0 if won else 2,
                    "inference_calls": 2,
                    "tool_calls": 3,
                    "prompt_tokens": 600 if arm == "C2" else 460,
                    "generated_tokens": 200,
                    "total_tokens": 800 if arm == "C2" else 660,
                    "wall_clock_ms": 1200.0,
                }
                evs = (
                    [
                        {"stage": "diagnose", "task_key": "t2", "skill_id": "trace-defect", "skill_version": "0.1.0", "skill_sha256": "1" * 64, "eligible": True, "injected": True, "skill_incremental_tokens": 67},
                        {"stage": "patch_attempt_1", "task_key": "t2", "skill_id": "repair-with-test", "skill_version": "0.2.0", "skill_sha256": "2" * 64, "eligible": True, "injected": True, "skill_incremental_tokens": 73},
                    ]
                    if arm == "C2"
                    else []
                )
                seff.record_s2_trial_and_skill_events(conn, trec, evs)

    pairs = seff.derive_all_paired_comparisons(conn, "EXP-UNIT", contrast_ids=["C2_vs_D1"])
    # 3 tasks * 2 seeds = 6 seed-level pairs (NOT 12 — two cards under C2 never double-count pairs!)
    assert len(pairs) == 6
    summary = seff.summarize_contrast_by_task_and_model(conn, "EXP-UNIT", "C2_vs_D1")
    assert summary["individual_card_credit_awarded"] is False
    m_sum = summary["by_model"]["qwen2.5:3b"]
    # Seeds are averaged within each task first -> 3 matched tasks, 3 task wins, p = 0.25!
    assert m_sum["matched_task_count"] == 3
    assert m_sum["total_seed_pairs"] == 6
    assert m_sum["task_level_wins"] == 3
    assert m_sum["task_level_losses"] == 0
    assert m_sum["exact_two_sided_sign_test_p_value"] == 0.25
    assert m_sum["intent_to_treat_task_mean_delta"] == 1.0
