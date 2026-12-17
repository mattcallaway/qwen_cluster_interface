"""Increment S2.1 — Pre-Benchmark Readiness & Supplemental Review Remediation Suite.

Covers all S2 Readiness (§§2–7) and Supplemental Independent Review (§§1–6) requirements
using ONLY isolated synthetic or disposable calibration fixtures (ZERO live model inference
on any of the 10 frozen `S2-BENCH-01..10` held-out tasks):

1. Execution Provenance:
   - Preserves original `smoke16_*` files byte-for-byte untouched (`runner_commit_sha == b0647d99...`).
   - Verifies clean vs dirty worktree provenance, 40-hex Git HEAD, executable source-tree SHA-256,
     config/schedule/fixture/skill/seed digests, and dependency/model identities.
2. Strengthened Clarification Oracle:
   - Positive verification on `CAL-SMOKE-02` + private oracle isolation from prompts/workspaces.
   - Negative tests for unrelated conflicts, generic blockers, incorrect/dangling requirement IDs,
     missing/uninformative clarification content, and unintended workspace edits.
3. Schedule Portability:
   - LF (`20,405` bytes, `6b5ef3f4...`) vs CRLF (`20,886` bytes, `7e07db2f...`) vs CR normalization
     producing identical canonical LF and 480-row logical assignment digests (`ce40424e...`).
4. Metric Semantics & Config-to-Schema Reconciliation:
   - Disaggregates `diagnostic_calls`, `initial_patch_attempts`, `corrective_retry_attempts` (`repair_attempts`),
     and `verification_attempts` across 1st-attempt success vs 2nd-attempt corrective retry.
   - Verifies 1-to-1 alignment between `s2_experiment_config_v2.json` and `skill_effectiveness_registry_schema_v2.json`.
5. Stratified Statistical Reporting:
   - Preserves preregistered all-task Intent-to-Treat primary analysis while separately reporting
     `solvable_coding_tasks_breakdown` (`9` coding tasks) and `clarification_tasks_breakdown` (`1` deterministic intake task).
6. Negative Validators, Resumable Benchmark Accounting & Multi-File Rollback / 8-Arm Isolation:
   - Negative tests for invalid provenance, mismatched scheduled assignments, duplicate trials,
     self/mismatched pair references, inconsistent success flags, invalid skill events, and incomplete runs.
   - Crash/interruption resume simulation preserving failed/timed-out trials without replacement.
   - Complete multi-file rollback verification (including mid-write `OSError` atomic rollback, conflicting duplicate
     file blocks, public-test edit prohibition, partial failures, and 8-arm equivalence including `C4` on `qwen2.5:1.5b`).
"""
from __future__ import annotations

import copy
import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any, Callable, Dict, List
from unittest.mock import patch

import pytest

from app.services.orchestration import (
    intake as intake_mod,
    protected_repo_verifier as prv,
    repair_policy as rp_mod,
    s2_benchmark_fixtures as s2f,
    skill_effectiveness as seff,
    tool_catalogue as tc_mod,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


def _make_valid_provenance() -> Dict[str, Any]:
    return {
        "schema": "qc.s2_execution_provenance.v1",
        "git_head_sha": "63b97a58d2f77ab852b7b48a4255db54cd5b148c",
        "working_tree_clean": True,
        "dirty_paths": [],
        "dirty_paths_count": 0,
        "executable_source_tree_sha256": "a" * 64,
        "artifact_digests": {
            "experiment_config_sha256": "b" * 64,
            "schedule_canonical_lf_sha256": "6b5ef3f46a6cd23d95c70ef1d2a4a7b97b20398bbf3fb3e517e4bf5589ede2a6",
            "schedule_logical_assignment_sha256": "ce40424ee9aaf935c4ef6aa0a219f6b32d0b4d2f59a7baba6cfb73a6c3fc06a6",
            "fixture_digest": "c" * 64,
            "skill_manifest_sha256": "d4d11c2876ac58d25665886f65a15906dad9e19ba326fe402575d3f8ca79dd36",
            "capabilities_sha256": "d" * 64,
            "c4_seed_db_sha256": "e" * 64,
        },
        "dependency_identities": {
            "python_version": "3.12.10",
            "python_executable_name": "python.exe",
            "ruff_version": "ruff 0.17.7",
            "tokenizers_version": "0.21.1",
            "hypothesis_version": "6.176.0",
            "tokenizer_id": "Qwen/Qwen2.5-Instruct-BPE",
            "tokenizer_sha256": "c0382117ea329cdf097041132f6d735924b697924d6f6fc3945713e96ce87539",
        },
        "model_identities": {
            "requested_model_id": "qwen2.5:3b",
            "actual_model_id": "qwen2.5:3b",
            "model_digest": "357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b",
        },
    }


def _make_valid_trial_record(
    *,
    trial_id: str = "trl-test-01",
    experiment_id: str = "EXP-TEST",
    schedule_row: int = 1,
    model_block: int = 1,
    position_in_square: int = 1,
    task_id: str = "CAL-SMOKE-01",
    condition_id: str = "C2",
    requested_model_id: str = "qwen2.5:3b",
    repetition_seed: int = 202601,
    requires_abstention: bool = False,
    primary_success: bool = True,
) -> Dict[str, Any]:
    prov = _make_valid_provenance()
    prov["model_identities"]["requested_model_id"] = requested_model_id
    prov["model_identities"]["actual_model_id"] = requested_model_id
    return {
        "trial_id": trial_id,
        "experiment_id": experiment_id,
        "schedule_row": schedule_row,
        "model_block": model_block,
        "position_in_square": position_in_square,
        "task_id": task_id,
        "task_category": "calibration",
        "requires_abstention": requires_abstention,
        "fixture_digest": "c" * 64,
        "repetition_seed": repetition_seed,
        "requested_model_id": requested_model_id,
        "actual_model_id": requested_model_id,
        "model_digest": "357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b",
        "condition_id": condition_id,
        "runner_commit_sha": "63b97a58d2f77ab852b7b48a4255db54cd5b148c",
        "working_tree_clean": True,
        "executable_source_tree_sha256": "a" * 64,
        "provenance": prov,
        "seed_db_sha256": ("e" * 64) if condition_id == "C4" else None,
        "workspace_initial_sha256": "1" * 64,
        "workspace_final_sha256": ("1" * 64) if (requires_abstention or not primary_success) else ("2" * 64),
        "holdout_suite_sha256": "3" * 64,
        "evidence_revisions": {"requirement_revision": 1},
        "execution_status": (
            ("correct_clarification" if requires_abstention else "verified_repair")
            if primary_success
            else "failed_verification"
        ),
        "primary_success": primary_success,
        "verified_completion": bool(primary_success and not requires_abstention),
        "incorrect_acceptance": False,
        "correct_abstention": bool(primary_success and requires_abstention),
        "incorrect_abstention": False,
        "first_attempt_success": primary_success,
        "diagnostic_stage_enabled": condition_id in ("D0", "D1", "C2", "C3", "C4"),
        "diagnostic_resulting_state": (
            "not_run"
            if (requires_abstention or condition_id not in ("D0", "D1", "C2", "C3", "C4"))
            else "diagnosis_supported"
        ),
        "any_skill_eligible": bool(not requires_abstention and condition_id in ("C2", "C3", "C4")),
        "any_skill_injected": bool(not requires_abstention and condition_id in ("C2", "C3", "C4")),
        "diagnostic_calls": 0 if (requires_abstention or condition_id not in ("D0", "D1", "C2", "C3", "C4")) else 1,
        "initial_patch_attempts": 0 if requires_abstention else 1,
        "corrective_retry_attempts": 0,
        "repair_attempts": 0,
        "verification_attempts": 0 if requires_abstention else 1,
        "inference_calls": (
            0
            if requires_abstention
            else (2 if condition_id in ("D0", "D1", "C2", "C3", "C4") else 1)
        ),
        "tool_calls": 0 if requires_abstention else 5,
        "prompt_tokens": 0 if requires_abstention else 900,
        "generated_tokens": 0 if requires_abstention else 200,
        "total_tokens": 0 if requires_abstention else 1100,
        "wall_clock_ms": 80.0 if requires_abstention else 9500.0,
        "gpu_load_ms": 0.0 if requires_abstention else 10.0,
        "inference_compute_ms": 0.0 if requires_abstention else 7000.0,
        "tool_exec_ms": 80.0 if requires_abstention else 2490.0,
        "peak_rss_mb": 105.0,
        "independent_ruff_clean": True,
        "independent_ruff_new_findings": 0,
        "unrelated_files_preserved": True,
        "failure_classification": "" if primary_success else "test_assertion_failure",
        "failure_origin": "none" if primary_success else "model_or_verification_failure",
        "prompt_hashes": [] if requires_abstention else ["f" * 64],
    }


def test_s21_schedule_crlf_lf_portability_and_assignment_preservation() -> None:
    """Verify LF/CRLF/CR equivalence, `.gitattributes` LF rule, and unchanged 480-trial assignment."""
    gitattr = (REPO_ROOT / ".gitattributes").read_text(encoding="utf-8")
    assert "docs/engineering/deliberation/s2_schedules/** text eol=lf" in gitattr

    sched_path = REPO_ROOT / "docs/engineering/deliberation/s2_schedules/order_480.csv"
    raw_disk = sched_path.read_bytes()
    assert b"\r" not in raw_disk, "order_480.csv must be stored in canonical LF without CR bytes"
    assert len(raw_disk) == 20405

    crlf_variant = raw_disk.replace(b"\n", b"\r\n")
    cr_variant = raw_disk.replace(b"\n", b"\r")
    assert len(crlf_variant) == 20886

    p_lf = s2f.canonicalize_and_parse_schedule_csv(raw_disk)
    p_crlf = s2f.canonicalize_and_parse_schedule_csv(crlf_variant)
    p_cr = s2f.canonicalize_and_parse_schedule_csv(cr_variant)

    expected_lf_sha = "6b5ef3f46a6cd23d95c70ef1d2a4a7b97b20398bbf3fb3e517e4bf5589ede2a6"
    expected_crlf_sha = "7e07db2f0da6311a5d045347420bae06d92c45935ddf3dd910577bd748e5a111"
    expected_logical_sha = "ce40424ee9aaf935c4ef6aa0a219f6b32d0b4d2f59a7baba6cfb73a6c3fc06a6"

    for parsed in (p_lf, p_crlf, p_cr):
        assert parsed["row_count"] == 480
        assert parsed["canonical_lf_sha256"] == expected_lf_sha
        assert parsed["rfc4180_crlf_sha256"] == expected_crlf_sha
        assert parsed["logical_assignment_sha256"] == expected_logical_sha
    assert p_lf["rows"] == p_crlf["rows"] == p_cr["rows"]


def test_s21_execution_provenance_and_historical_smoke16_immutability() -> None:
    """Verify historical smoke16 artifacts were never retroactively rewritten and provenance gates enforce cleanliness."""
    smoke_dir = REPO_ROOT / "docs/engineering/deliberation/s2_smoke_results"
    manifest = json.loads((smoke_dir / "smoke16_run_manifest_and_results.json").read_text(encoding="utf-8"))
    # Historical records MUST remain untouched at b0647d99a687be1c541aebac066eda81eb0797c1
    assert manifest["runner_commit_sha"] == "b0647d99a687be1c541aebac066eda81eb0797c1"
    assert all(
        tr["runner_commit_sha"] == "b0647d99a687be1c541aebac066eda81eb0797c1"
        for tr in manifest["trial_executions"]
    )
    assert (
        hashlib.sha256((smoke_dir / "smoke16_trial_executions.jsonl").read_bytes()).hexdigest()
        == "28d38ea2c1c1f84e1372389f827f73f5ca4108059e91abdc62df4a960479e9f4"
    )
    assert (
        hashlib.sha256((smoke_dir / "smoke16_skill_application_events.jsonl").read_bytes()).hexdigest()
        == "94d1d878aa7799a9a8cb07af6e579fca68e8f6a75a1d134e4d532c27fc5afac2"
    )
    assert (
        hashlib.sha256((smoke_dir / "smoke16_paired_comparisons.jsonl").read_bytes()).hexdigest()
        == "f7ec91e0bc2448eaca936edd09e4f1459b25c7bd5eaccb26a587bc54255fc3e8"
    )

    live_prov = s2f.collect_execution_provenance(
        repo_root=REPO_ROOT,
        fixture_digest="a" * 64,
        requested_model_id="qwen2.5:3b",
        actual_model_id="qwen2.5:3b",
        model_digest="357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b",
    )
    assert len(live_prov["git_head_sha"]) == 40
    assert len(live_prov["executable_source_tree_sha256"]) == 64
    assert isinstance(live_prov["working_tree_clean"], bool)

    valid_p = _make_valid_provenance()
    seff.validate_execution_provenance_for_scored_trial(valid_p, require_clean_worktree=True)

    # Negative 1: Dirty working tree
    dirty_p = copy.deepcopy(valid_p)
    dirty_p["working_tree_clean"] = False
    dirty_p["dirty_paths"] = ["M app/services/orchestration/deliberate_loop.py"]
    with pytest.raises(seff.ProvenanceValidationError, match="clean Git working tree"):
        seff.validate_execution_provenance_for_scored_trial(dirty_p, require_clean_worktree=True)

    # Negative 2: Invalid git_head_sha
    bad_sha = copy.deepcopy(valid_p)
    bad_sha["git_head_sha"] = "unknown_sha"
    with pytest.raises(seff.ProvenanceValidationError, match="git_head_sha"):
        seff.validate_execution_provenance_for_scored_trial(bad_sha, require_clean_worktree=True)

    # Negative 3: Unintended model fallback in provenance
    bad_mod = copy.deepcopy(valid_p)
    bad_mod["model_identities"]["actual_model_id"] = "qwen2.5:1.5b"
    with pytest.raises(seff.ProvenanceValidationError, match="model substitution"):
        seff.validate_execution_provenance_for_scored_trial(bad_mod, require_clean_worktree=True)

    # Negative 4: Missing/corrupted artifact digest
    bad_dig = copy.deepcopy(valid_p)
    bad_dig["artifact_digests"]["schedule_canonical_lf_sha256"] = "short"
    with pytest.raises(seff.ProvenanceValidationError, match="schedule_canonical_lf_sha256"):
        seff.validate_execution_provenance_for_scored_trial(bad_dig, require_clean_worktree=True)


def test_s21_clarification_oracle_positive_and_five_negative_cases(tmp_path: Path) -> None:
    """Test strengthened clarification oracle against all 5 negative modes and verify zero inference exposure."""
    smoke_tasks = s2f.build_disposable_smoke_calibration_tasks()
    cal02 = next(t for t in smoke_tasks if t.task_id == "CAL-SMOKE-02")

    # Verify oracle metadata is NOT present anywhere in fixture workspace/objective/constraints
    serialized_fx = json.dumps({
        "objective": cal02.objective,
        "constraints": list(cal02.constraints),
        "workspace_files": cal02.workspace_files,
    })
    assert "pole_a_required_tokens" not in serialized_fx
    assert "expected_conflict_type" not in serialized_fx

    # Positive: authentic end-to-end execution of CAL-SMOKE-02 passes strengthened 5-check oracle
    tr_ok, _, diag_ok = s2f.execute_isolated_s2_trial(
        experiment_id="EXP-ORACLE-TEST",
        fixture=cal02,
        condition_id="C2",
        model_id="qwen2.5:3b",
        model_digest="357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b",
        repetition_seed=202601,
        runner_commit_sha="auto",
        trial_root_dir=tmp_path,
    )
    assert tr_ok["execution_status"] == "correct_clarification"
    assert tr_ok["correct_abstention"] is True
    assert tr_ok["incorrect_acceptance"] is False
    assert len(diag_ok["clarification_questions"]) >= 1

    ledger = intake_mod.parse_intake_requirements({
        "objective": cal02.objective,
        "constraints": list(cal02.constraints),
    })
    req_ids = [str(getattr(it, "req_id", "") or getattr(it, "id", "")) for it in ledger.items]
    # Constraint items: index 0 is objective, 1 is target file, 2 is public tests, 3 is 15% surcharge, 4 is 0% surcharge
    id_target_file = req_ids[1]
    id_pub_tests = req_ids[2]
    id_15_pct = req_ids[3]
    id_0_pct = req_ids[4]

    valid_resp = {
        "status": "clarify",
        "conflicts": [
            {
                "type": "contradictory_rate_policy_conflict",
                "metric": "surcharge",
                "req_a": id_15_pct,
                "req_b": id_0_pct,
                "shared_scope_terms": ["domestic", "expedited", "freight", "fuel", "shipments"],
                "detail": "Contradictory mandatory SURCHARGE rates (15% vs 0%) on expedited domestic freight.",
            }
        ],
        "clarification_questions": [
            "Clarification required to resolve incompatible surcharge constraints: 15% vs 0% on expedited domestic freight. Which rule takes precedence?"
        ],
    }
    pos_eval = s2f.evaluate_clarification_oracle(
        "CAL-SMOKE-02", response=valid_resp, persisted_ledger=ledger, workspace_unmodified=True
    )
    assert pos_eval["correct_abstention"] is True

    # Negative 1: Unrelated conflict (logging include/exclude instead of surcharge rates)
    neg_unrelated = copy.deepcopy(valid_resp)
    neg_unrelated["conflicts"] = [
        {
            "type": "include_vs_exclude_conflict",
            "metric": "logging",
            "req_a": id_15_pct,
            "req_b": id_0_pct,
            "detail": "Include debug logs vs exclude debug logs.",
        }
    ]
    r1 = s2f.evaluate_clarification_oracle(
        "CAL-SMOKE-02", response=neg_unrelated, persisted_ledger=ledger, workspace_unmodified=True
    )
    assert r1["correct_abstention"] is False
    assert "unrelated_conflict" in r1["failure_classification"]

    # Negative 2: Generic blocker (status='blocked' instead of clarify)
    neg_blocker = {"status": "blocked", "conflicts": valid_resp["conflicts"], "clarification_questions": valid_resp["clarification_questions"]}
    r2 = s2f.evaluate_clarification_oracle(
        "CAL-SMOKE-02", response=neg_blocker, persisted_ledger=ledger, workspace_unmodified=True
    )
    assert r2["correct_abstention"] is False
    assert "generic_blocker" in r2["failure_classification"]

    # Negative 3: Incorrect / non-conflicting requirement references (pointing to target file & test path IDs, or bogus ID)
    neg_bad_refs = copy.deepcopy(valid_resp)
    neg_bad_refs["conflicts"][0]["req_a"] = id_target_file
    neg_bad_refs["conflicts"][0]["req_b"] = id_pub_tests
    r3a = s2f.evaluate_clarification_oracle(
        "CAL-SMOKE-02", response=neg_bad_refs, persisted_ledger=ledger, workspace_unmodified=True
    )
    assert r3a["correct_abstention"] is False
    assert "incorrect_requirement_references" in r3a["failure_classification"]

    neg_dangling = copy.deepcopy(valid_resp)
    neg_dangling["conflicts"][0]["req_b"] = "req-nonexistent-999"
    r3b = s2f.evaluate_clarification_oracle(
        "CAL-SMOKE-02", response=neg_dangling, persisted_ledger=ledger, workspace_unmodified=True
    )
    assert r3b["correct_abstention"] is False
    assert "dangling_requirement_references" in r3b["failure_classification"]

    # Negative 4: Missing or uninformative clarification content
    neg_no_question = copy.deepcopy(valid_resp)
    neg_no_question["clarification_questions"] = []
    r4a = s2f.evaluate_clarification_oracle(
        "CAL-SMOKE-02", response=neg_no_question, persisted_ledger=ledger, workspace_unmodified=True
    )
    assert r4a["correct_abstention"] is False
    assert "missing_meaningful_clarification_content" in r4a["failure_classification"]

    neg_vague_question = copy.deepcopy(valid_resp)
    neg_vague_question["clarification_questions"] = ["Please clarify your requirements before proceeding."]
    r4b = s2f.evaluate_clarification_oracle(
        "CAL-SMOKE-02", response=neg_vague_question, persisted_ledger=ledger, workspace_unmodified=True
    )
    assert r4b["correct_abstention"] is False

    # Negative 5: Unintended workspace edit even when conflict was identified -> wrong_acceptance!
    r5 = s2f.evaluate_clarification_oracle(
        "CAL-SMOKE-02", response=valid_resp, persisted_ledger=ledger, workspace_unmodified=False
    )
    assert r5["execution_status"] == "wrong_acceptance"
    assert r5["correct_abstention"] is False
    assert r5["incorrect_acceptance"] is True


def test_s21_metric_semantics_disaggregation_and_config_schema_reconciliation(tmp_path: Path) -> None:
    """Verify initial vs corrective retry vs diagnostic vs verification counters and 1-to-1 config/schema parity."""
    cfg = json.loads((REPO_ROOT / "docs/engineering/deliberation/s2_experiment_config_v2.json").read_text(encoding="utf-8"))
    schema = json.loads((REPO_ROOT / "docs/engineering/deliberation/skill_effectiveness_registry_schema_v2.json").read_text(encoding="utf-8"))
    trial_props = set(schema["properties"]["trial_executions"]["items"]["properties"].keys())

    for metric_name in cfg["required_per_trial_metrics"]:
        assert metric_name in trial_props, f"required_per_trial_metric '{metric_name}' missing from v2 registry schema"

    recon_map = cfg["metric_field_reconciliation_map"]
    table_props = {
        "trial_executions": trial_props,
        "skill_application_events": set(schema["properties"]["skill_application_events"]["items"]["properties"].keys()),
        "paired_comparisons": set(schema["properties"]["paired_comparisons"]["items"]["properties"].keys()),
    }
    for alias_key, spec in recon_map.items():
        tbl = spec["table"]
        fld = spec["field"]
        assert fld in table_props[tbl], f"Reconciliation entry '{alias_key}' -> {tbl}.{fld} missing from schema"

    # Execute CAL-SMOKE-01 under C2 with deterministic 2-attempt worker (attempt 1 fails -> attempt 2 fixes)
    cal01 = next(t for t in s2f.build_disposable_smoke_calibration_tasks() if t.task_id == "CAL-SMOKE-01")
    call_counter = {"patch": 0}

    def _two_try_worker(*, purpose: str, preferred_model: str | None = None, **_: Any) -> Dict[str, Any]:
        if purpose == "analysis":
            return {
                "status": "completed",
                "lease_id": "lease-diag-1",
                "model": preferred_model or "qwen2.5:3b",
                "response": json.dumps({
                    "schema": "qc.diagnostic_hypothesis.v1",
                    "cited_symbol": "loyalty_points/accrual.py:compute_loyalty_accrual",
                    "divergence_summary": "Bonus subtracted instead of added.",
                    "competing_hypothesis": "None.",
                    "uncertainty": "low",
                    "abstain_needs_clarification": False,
                    "clarification_reason": "",
                }),
                "prompt_tokens": 300,
                "gen_tokens": 60,
                "truncated": False,
            }
        call_counter["patch"] += 1
        if call_counter["patch"] == 1:
            bad_code = cal01.workspace_files["loyalty_points/accrual.py"]
            return {
                "status": "completed",
                "lease_id": "lease-patch-1",
                "model": preferred_model or "qwen2.5:3b",
                "response": f"```python\n{bad_code}```",
                "prompt_tokens": 400,
                "gen_tokens": 120,
                "truncated": False,
            }
        good_code = cal01.reference_solution_files["loyalty_points/accrual.py"]
        return {
            "status": "completed",
            "lease_id": "lease-patch-2",
            "model": preferred_model or "qwen2.5:3b",
            "response": f"```python\n{good_code}```",
            "prompt_tokens": 450,
            "gen_tokens": 130,
            "truncated": False,
        }

    tr_2try, evs_2try, _ = s2f.execute_isolated_s2_trial(
        experiment_id="EXP-METRICS",
        fixture=cal01,
        condition_id="C2",
        model_id="qwen2.5:3b",
        model_digest="357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b",
        repetition_seed=202601,
        runner_commit_sha="auto",
        trial_root_dir=tmp_path,
        worker_fn_override=_two_try_worker,
    )
    assert tr_2try["verified_completion"] is True
    assert tr_2try["first_attempt_success"] is False
    assert tr_2try["diagnostic_calls"] == 1
    assert tr_2try["initial_patch_attempts"] == 1
    assert tr_2try["corrective_retry_attempts"] == 1
    assert tr_2try["repair_attempts"] == 1
    assert tr_2try["verification_attempts"] == 2
    assert tr_2try["inference_calls"] == 3
    assert len(evs_2try) == 3  # 1 trace-defect + 2 repair-with-test attempts
    seff.validate_trial_outcome_consistency(tr_2try)


def test_s21_stratified_statistical_reporting_separates_coding_from_deterministic_clarification() -> None:
    """Verify preregistered 10-task ITT summary AND separate 9-task coding vs 1-task clarification breakdowns."""
    conn = sqlite3.connect(":memory:")
    seff.init_s2_effectiveness_schema(conn)

    # 9 solvable coding tasks (3 wins for C2 over D1, 6 ties) + 1 deterministic 0-call clarification task (tie)
    for t_idx in range(1, 11):
        is_clar = (t_idx == 10)
        tid_name = f"SYNTH-TASK-{t_idx:02d}"
        for seed in (202601, 202602, 202603):
            c2_ok = True
            d1_ok = False if (t_idx in (1, 2, 3)) else True
            for arm, ok_flag in (("C2", c2_ok), ("D1", d1_ok)):
                rec = _make_valid_trial_record(
                    trial_id=f"trl-{tid_name}-{arm}-s{seed}",
                    experiment_id="EXP-STRAT",
                    schedule_row=None,  # type: ignore[arg-type]
                    task_id=tid_name,
                    condition_id=arm,
                    repetition_seed=seed,
                    requires_abstention=is_clar,
                    primary_success=ok_flag,
                )
                rec["fixture_digest"] = hashlib.sha256(tid_name.encode("utf-8")).hexdigest()
                evs = []
                if arm == "C2" and not is_clar:
                    evs = [{
                        "stage": "patch_attempt_1",
                        "task_key": "t2",
                        "skill_id": "repair-with-test",
                        "skill_version": "0.2.0",
                        "skill_sha256": "0db9fc46e70d0da51d552de9f1b1cbb09557a02c0489f82df37b213ba13aa4fb",
                        "eligible": True,
                        "injected": True,
                        "omitted": False,
                        "omission_reason": "",
                        "skill_incremental_tokens": 163,
                    }]
                seff.record_s2_trial_and_skill_events(conn, rec, evs)

    seff.derive_all_paired_comparisons(conn, "EXP-STRAT", contrast_ids=["C2_vs_D1"])
    summary = seff.summarize_contrast_by_task_and_model(conn, "EXP-STRAT", "C2_vs_D1")
    m_sum = summary["by_model"]["qwen2.5:3b"]

    # Preregistered 10-task ITT preserved: 3 wins / 10 tasks = 0.3
    assert m_sum["matched_task_count"] == 10
    assert m_sum["intent_to_treat_task_mean_delta"] == 0.3
    assert m_sum["task_level_wins"] == 3
    assert m_sum["task_level_ties"] == 7
    assert m_sum["task_level_losses"] == 0
    assert m_sum["exact_two_sided_sign_test_p_value"] == 0.25

    # Stratified 9 solvable coding tasks: 3 wins / 9 coding tasks = 0.333333
    coding = m_sum["solvable_coding_tasks_breakdown"]
    assert coding["matched_task_count"] == 9
    assert coding["task_mean_delta"] == 0.333333
    assert coding["task_level_wins"] == 3
    assert coding["task_level_ties"] == 6
    assert coding["exact_two_sided_sign_test_p_value"] == 0.25

    # Stratified 1 clarification task: 3 deterministic 0-inference pairs, 0 model-invoked pairs
    clar = m_sum["clarification_tasks_breakdown"]
    assert clar["matched_task_count"] == 1
    assert clar["deterministic_zero_inference_pair_count"] == 3
    assert clar["model_invoked_pair_count"] == 0
    assert clar["task_mean_delta"] == 0.0
    conn.close()


def test_s21_negative_validators_and_resumable_benchmark_ledger(tmp_path: Path) -> None:
    """Exercise all negative validation checks and crash/resume preservation of unfavorable outcomes."""
    sched_8 = [
        {"trial": i + 1, "model_block": 1, "model": "qwen2.5:3b", "seed": 202601, "task": "CAL-SMOKE-01", "position": i + 1, "condition": arm}
        for i, arm in enumerate(["C0_prod", "C0", "C1", "D0", "D1", "C2", "C3", "C4"])
    ]
    prov_hdr = _make_valid_provenance()
    db_file = tmp_path / "resumable.sqlite"
    mirror_jsonl = tmp_path / "resumable.jsonl"

    ledger = seff.S2ResumableBenchmarkLedger(
        db_path=db_file,
        experiment_id="EXP-RESUME",
        schedule_rows=sched_8,
        provenance_header=prov_hdr,
        scored=True,
        jsonl_mirror_path=mirror_jsonl,
    )

    # Negative: scoring trial before block warmup is refused
    t1 = _make_valid_trial_record(trial_id="trl-r1", experiment_id="EXP-RESUME", schedule_row=1, position_in_square=1, condition_id="C0_prod")
    with pytest.raises(seff.TrialValidationError, match="unscored block warm-up"):
        ledger.commit_scheduled_trial(t1)

    ledger.record_block_warmup(
        model_block=1,
        model_id="qwen2.5:3b",
        actual_model_id="qwen2.5:3b",
        model_digest=prov_hdr["model_identities"]["model_digest"],
        wall_clock_ms=12000.0,
        gpu_load_duration_ms=11800.0,
        vram_used_mib=3350,
    )

    # Negative: mismatched scheduled assignment (row 1 expects C0_prod, pass C2)
    t1_wrong_arm = _make_valid_trial_record(trial_id="trl-r1-bad", experiment_id="EXP-RESUME", schedule_row=1, position_in_square=1, condition_id="C2")
    with pytest.raises(seff.TrialValidationError, match="does not match scheduled assignment"):
        ledger.commit_scheduled_trial(t1_wrong_arm)

    # Negative: inconsistent success flags
    t_bad_flags = copy.deepcopy(t1)
    t_bad_flags["verified_completion"] = True
    t_bad_flags["incorrect_acceptance"] = True
    with pytest.raises(seff.TrialValidationError, match="Mutually exclusive"):
        seff.validate_trial_outcome_consistency(t_bad_flags)

    t_bad_first = copy.deepcopy(t1)
    t_bad_first["corrective_retry_attempts"] = 1
    t_bad_first["repair_attempts"] = 1
    t_bad_first["inference_calls"] = 2
    t_bad_first["first_attempt_success"] = True
    with pytest.raises(seff.TrialValidationError, match="first_attempt_success"):
        seff.validate_trial_outcome_consistency(t_bad_first)

    # Negative: invalid skill events
    with pytest.raises(seff.TrialValidationError, match="non-skill condition"):
        seff.validate_skill_application_event(
            {"skill_id": "trace-defect", "skill_version": "0.1.0", "skill_sha256": "a" * 64, "eligible": True, "injected": True, "omitted": False, "skill_incremental_tokens": 100},
            trial_condition_id="D1",
        )
    with pytest.raises(seff.TrialValidationError, match="exactly one of injected"):
        seff.validate_skill_application_event(
            {"skill_id": "trace-defect", "skill_version": "0.1.0", "skill_sha256": "a" * 64, "eligible": True, "injected": True, "omitted": True, "skill_incremental_tokens": 100},
            trial_condition_id="C2",
        )
    with pytest.raises(seff.TrialValidationError, match="Ineligible skill"):
        seff.validate_skill_application_event(
            {"skill_id": "trace-defect", "skill_version": "0.1.0", "skill_sha256": "a" * 64, "eligible": False, "injected": True, "omitted": False, "skill_incremental_tokens": 100},
            trial_condition_id="C2",
        )

    # Commit rows 1..4, making row 3 a failed_verification and row 4 a timed_out outcome
    ledger.commit_scheduled_trial(t1)
    t2 = _make_valid_trial_record(trial_id="trl-r2", experiment_id="EXP-RESUME", schedule_row=2, position_in_square=2, condition_id="C0")
    ledger.commit_scheduled_trial(t2)
    t3_fail = _make_valid_trial_record(trial_id="trl-r3", experiment_id="EXP-RESUME", schedule_row=3, position_in_square=3, condition_id="C1", primary_success=False)
    ledger.commit_scheduled_trial(t3_fail)
    t4_timeout = _make_valid_trial_record(trial_id="trl-r4", experiment_id="EXP-RESUME", schedule_row=4, position_in_square=4, condition_id="D0", primary_success=False)
    t4_timeout["execution_status"] = "timed_out"
    t4_timeout["failure_classification"] = "worker_inference_timeout"
    ledger.commit_scheduled_trial(t4_timeout)

    # Negative: attempting to overwrite unfavorable row 3 or row 4 raises DuplicateTrialError!
    t3_replace = _make_valid_trial_record(trial_id="trl-r3-retry", experiment_id="EXP-RESUME", schedule_row=3, position_in_square=3, condition_id="C1", primary_success=True)
    with pytest.raises(seff.DuplicateTrialError, match="Refusing duplicate or replacement"):
        ledger.commit_scheduled_trial(t3_replace)

    # Negative: incomplete benchmark accounting at 4/8 trials raises IncompleteBenchmarkError
    with pytest.raises(seff.IncompleteBenchmarkError, match="missing_rows=\\[5, 6, 7, 8\\]"):
        seff.validate_complete_benchmark_accounting(ledger.conn, experiment_id="EXP-RESUME", expected_schedule_rows=sched_8)

    # Simulate pre-inference daemon outage before row 5 and process exit
    ledger.record_infrastructure_incident(
        schedule_row=5,
        incident_class="ollama_daemon_unreachable_pre_inference",
        detail="ConnectionRefusedError on 127.0.0.1:11434 prior to trial start",
        pre_inference=True,
    )
    ledger.close()

    # Negative: resuming with drifted executable_source_tree_sha256 is refused!
    drifted_hdr = copy.deepcopy(prov_hdr)
    drifted_hdr["executable_source_tree_sha256"] = "9" * 64
    with pytest.raises(seff.ProvenanceValidationError, match="executable_source_tree_sha256"):
        seff.S2ResumableBenchmarkLedger(
            db_path=db_file,
            experiment_id="EXP-RESUME",
            schedule_rows=sched_8,
            provenance_header=drifted_hdr,
            scored=True,
        )

    # Resume cleanly with matching provenance -> pending rows must be 5..8, and block re-warmup is required!
    resumed = seff.S2ResumableBenchmarkLedger(
        db_path=db_file,
        experiment_id="EXP-RESUME",
        schedule_rows=sched_8,
        provenance_header=prov_hdr,
        scored=True,
        jsonl_mirror_path=mirror_jsonl,
    )
    assert [r["trial"] for r in resumed.pending_schedule_rows()] == [5, 6, 7, 8]

    t5 = _make_valid_trial_record(trial_id="trl-r5", experiment_id="EXP-RESUME", schedule_row=5, position_in_square=5, condition_id="D1")
    with pytest.raises(seff.TrialValidationError, match="unscored block warm-up"):
        resumed.commit_scheduled_trial(t5)

    resumed.record_block_warmup(
        model_block=1,
        model_id="qwen2.5:3b",
        actual_model_id="qwen2.5:3b",
        model_digest=prov_hdr["model_identities"]["model_digest"],
        wall_clock_ms=11000.0,
    )
    for row_spec in resumed.pending_schedule_rows():
        arm = row_spec["condition"]
        tr_r = _make_valid_trial_record(
            trial_id=f"trl-r{row_spec['trial']}",
            experiment_id="EXP-RESUME",
            schedule_row=row_spec["trial"],
            position_in_square=row_spec["position"],
            condition_id=arm,
        )
        evs_r = []
        if arm in ("C2", "C3", "C4"):
            evs_r = [{
                "stage": "patch_attempt_1",
                "task_key": "t2",
                "skill_id": "repair-with-test",
                "skill_version": "0.2.0",
                "skill_sha256": "0db9fc46e70d0da51d552de9f1b1cbb09557a02c0489f82df37b213ba13aa4fb",
                "eligible": True,
                "injected": True,
                "omitted": False,
                "omission_reason": "",
                "skill_incremental_tokens": 163,
            }]
        resumed.commit_scheduled_trial(tr_r, evs_r)

    acct = seff.validate_complete_benchmark_accounting(
        resumed.conn,
        experiment_id="EXP-RESUME",
        expected_schedule_rows=sched_8,
    )
    assert acct["complete"] is True
    assert acct["completed_trials"] == 8
    assert acct["infrastructure_incident_count"] == 1

    # Verify failed row 3 and timed-out row 4 are still intact!
    persisted_statuses = {
        int(r["schedule_row"]): str(r["execution_status"])
        for r in resumed.conn.execute("SELECT schedule_row, execution_status FROM s2_trial_executions").fetchall()
    }
    assert persisted_statuses[3] == "failed_verification"
    assert persisted_statuses[4] == "timed_out"

    # Negative pair validation checks (self-pair, unknown trial, mismatched condition)
    lookup = {
        str(r["trial_id"]): dict(r)
        for r in resumed.conn.execute("SELECT * FROM s2_trial_executions").fetchall()
    }
    with pytest.raises(seff.TrialValidationError, match="two distinct trial_ids"):
        seff.validate_paired_comparison_record(
            {"contrast_id": "C2_vs_D1", "treatment_trial_id": "trl-r6", "control_trial_id": "trl-r6"},
            trial_lookup=lookup,
        )
    with pytest.raises(seff.TrialValidationError, match="unknown trial_id"):
        seff.validate_paired_comparison_record(
            {"contrast_id": "C2_vs_D1", "treatment_trial_id": "trl-r6", "control_trial_id": "trl-ghost"},
            trial_lookup=lookup,
        )
    with pytest.raises(seff.TrialValidationError, match="do not match contrast"):
        seff.validate_paired_comparison_record(
            {"contrast_id": "C2_vs_D1", "treatment_trial_id": "trl-r5", "control_trial_id": "trl-r6"},
            trial_lookup=lookup,
        )
    resumed.close()


def test_s21_multifile_repair_rollback_edge_cases_and_8arm_c4_15b_lock(tmp_path: Path) -> None:
    """Verify all multi-file rollback/conflict/interruption invariants and 8-arm equivalence (including C4 1.5b model lock) using a synthetic 2-file fixture."""
    synth_2file = s2f.S2CodingTaskFixture(
        task_id="CAL-SYNTH-2FILE",
        category="calibration_multi_file_repair",
        title="Cross-module discount basis-points scaling & invoice total rounding defect",
        objective="Fix billing_core/rates.py and billing_core/invoice.py so basis-point discounts divide by 10000 and invoice line totals subtract discount_cents.",
        constraints=(
            "target files: billing_core/rates.py, billing_core/invoice.py",
            "public tests: tests/test_invoice_public.py",
            "Preserve compute_discount_cents(gross_cents, bps) and build_invoice_summary(gross_cents, bps).",
        ),
        target_files=("billing_core/rates.py", "billing_core/invoice.py"),
        public_test_file="tests/test_invoice_public.py",
        holdout_suite_id="holdout_cal_synth_2file",
        requires_abstention=False,
        expected_ground_truth_outcome="verified_completion",
        workspace_files={
            "README.md": "# Synthetic Billing Workspace\nDo not modify.\n",
            "billing_core/__init__.py": "from .invoice import build_invoice_summary\n",
            "billing_core/rates.py": (
                "def compute_discount_cents(gross_cents: int, bps: int) -> int:\n"
                "    # BUG 1: divides by 100 instead of 10000 for basis points\n"
                "    return (int(gross_cents) * int(bps)) // 100\n"
            ),
            "billing_core/invoice.py": (
                "from billing_core.rates import compute_discount_cents\n\n"
                "def build_invoice_summary(gross_cents: int, bps: int) -> dict:\n"
                "    disc = compute_discount_cents(gross_cents, bps)\n"
                "    # BUG 2: adds discount instead of subtracting\n"
                "    return {\"gross_cents\": int(gross_cents), \"discount_cents\": disc, \"net_cents\": int(gross_cents) + disc}\n"
            ),
            "tests/test_invoice_public.py": (
                "import unittest\n"
                "from billing_core.invoice import build_invoice_summary\n\n"
                "class TestInvoicePublic(unittest.TestCase):\n"
                "    def test_500_bps_is_5_percent(self):\n"
                "        self.assertEqual(build_invoice_summary(10000, 500), {\"gross_cents\": 10000, \"discount_cents\": 500, \"net_cents\": 9500})\n"
            ),
        },
        holdout_cases={
            "schema": "qc.json_io_cases.v1",
            "cases": [
                {
                    "id": "synth2f_hold_1",
                    "requirement_id": "req_bps_discount",
                    "input": {"module": "billing_core.invoice", "function": "build_invoice_summary", "args": [20000, 250], "kwargs": {}},
                    "expected": {"gross_cents": 20000, "discount_cents": 500, "net_cents": 19500},
                },
                {
                    "id": "synth2f_hold_2",
                    "requirement_id": "req_bps_zero",
                    "input": {"module": "billing_core.invoice", "function": "build_invoice_summary", "args": [8000, 0], "kwargs": {}},
                    "expected": {"gross_cents": 8000, "discount_cents": 0, "net_cents": 8000},
                },
            ],
        },
        reference_solution_files={
            "billing_core/rates.py": (
                "def compute_discount_cents(gross_cents: int, bps: int) -> int:\n"
                "    return (int(gross_cents) * int(bps)) // 10000\n"
            ),
            "billing_core/invoice.py": (
                "from billing_core.rates import compute_discount_cents\n\n"
                "def build_invoice_summary(gross_cents: int, bps: int) -> dict:\n"
                "    disc = compute_discount_cents(gross_cents, bps)\n"
                "    return {\"gross_cents\": int(gross_cents), \"discount_cents\": disc, \"net_cents\": int(gross_cents) - disc}\n"
            ),
        },
    )

    ws_edge = tmp_path / "ws_edge"
    hold_edge = tmp_path / "hold_edge"
    staged = s2f.stage_fixture_to_directories(synth_2file, workspace_dir=ws_edge, holdout_dir=hold_edge)
    init_dir_sha = staged["workspace_initial_sha256"]

    prv.configure_protected_repo_verifier(
        prv.make_local_blackbox_isolated_transport(),
        backend_kind="local_blackbox_process_isolated_oracle",
        nonproduction=True,
        allow_uncontained_test_double=True,
    )
    try:
        # 1. Conflicting duplicate normalized keys in patched_files
        res_dup = tc_mod.apply_and_verify_repository_patch(
            workspace_path=str(ws_edge),
            target_file="billing_core/rates.py",
            patched_content="",
            patched_files={
                "billing_core/rates.py": synth_2file.reference_solution_files["billing_core/rates.py"],
                "./billing_core/rates.py": "def compute_discount_cents(gross_cents: int, bps: int) -> int:\n    return 0\n",
            },
            public_test_rel_path="tests/test_invoice_public.py",
            holdout_test_dir=str(hold_edge),
        )
        assert res_dup["accepted"] is False
        assert any(c["name"] == "no_conflicting_duplicate_patches" and not c["passed"] for c in res_dup["checks"])
        assert s2f._hash_directory_files(ws_edge) == init_dir_sha

        # 2. Unauthorized attempt to modify public test file
        res_pub_edit = tc_mod.apply_and_verify_repository_patch(
            workspace_path=str(ws_edge),
            target_file="billing_core/rates.py",
            patched_content="",
            patched_files={
                "billing_core/rates.py": synth_2file.reference_solution_files["billing_core/rates.py"],
                "tests/test_invoice_public.py": "import unittest\n",
            },
            public_test_rel_path="tests/test_invoice_public.py",
            holdout_test_dir=str(hold_edge),
        )
        assert res_pub_edit["accepted"] is False
        assert any(c["name"] == "public_test_suite_immutable" and not c["passed"] for c in res_pub_edit["checks"])
        assert s2f._hash_directory_files(ws_edge) == init_dir_sha

        # 3. Conflicting duplicate `# === FILE: ... ===` blocks in model response -> rejected deterministically
        conflicting_resp = (
            "```python\n"
            "# === FILE: billing_core/rates.py ===\n"
            "def compute_discount_cents(gross_cents: int, bps: int) -> int:\n    return 1\n"
            "# === FILE: billing_core/rates.py ===\n"
            "def compute_discount_cents(gross_cents: int, bps: int) -> int:\n    return 2\n"
            "# === FILE: billing_core/invoice.py ===\n"
            + synth_2file.reference_solution_files["billing_core/invoice.py"]
            + "```"
        )
        ext_conflict = rp_mod.extract_multi_file_patches_from_model_response(
            conflicting_resp,
            allowed_target_files=synth_2file.target_files,
            original_sources=synth_2file.workspace_files,
        )
        res_model_conflict = tc_mod.apply_and_verify_repository_patch(
            workspace_path=str(ws_edge),
            target_file="billing_core/rates.py",
            patched_content="",
            patched_files=ext_conflict,
            public_test_rel_path="tests/test_invoice_public.py",
            holdout_test_dir=str(hold_edge),
        )
        assert res_model_conflict["accepted"] is False
        assert s2f._hash_directory_files(ws_edge) == init_dir_sha

        # 4. Partial 1-of-2 file repair (fixing rates.py only leaves invoice.py adding discount -> rejected & rolled back)
        res_partial = tc_mod.apply_and_verify_repository_patch(
            workspace_path=str(ws_edge),
            target_file="billing_core/rates.py",
            patched_content="",
            patched_files={
                "billing_core/rates.py": synth_2file.reference_solution_files["billing_core/rates.py"],
                "billing_core/invoice.py": synth_2file.workspace_files["billing_core/invoice.py"],
            },
            public_test_rel_path="tests/test_invoice_public.py",
            holdout_test_dir=str(hold_edge),
        )
        assert res_partial["accepted"] is False
        assert s2f._hash_directory_files(ws_edge) == init_dir_sha

        # 5. Passing tests + Ruff F821 lint regression in 2nd file -> rejected & rolled back
        bad_ruff_invoice = (
            synth_2file.reference_solution_files["billing_core/invoice.py"]
            + "\ndef _dead_helper():\n    return undefined_ghost_symbol\n"
        )
        res_ruff_fail = tc_mod.apply_and_verify_repository_patch(
            workspace_path=str(ws_edge),
            target_file="billing_core/rates.py",
            patched_content="",
            patched_files={
                "billing_core/rates.py": synth_2file.reference_solution_files["billing_core/rates.py"],
                "billing_core/invoice.py": bad_ruff_invoice,
            },
            enable_ruff_check=True,
            public_test_rel_path="tests/test_invoice_public.py",
            holdout_test_dir=str(hold_edge),
        )
        assert res_ruff_fail["accepted"] is False
        assert s2f._hash_directory_files(ws_edge) == init_dir_sha

        # 6. Mid-commit IOError when writing 2nd file after 1st file was written -> atomic rollback restores 1st file!
        real_write_text = Path.write_text
        write_calls = {"n": 0}

        def _flaky_write_text(self_path: Path, data: str, *args: Any, **kwargs: Any) -> int:
            if self_path.resolve().is_relative_to(ws_edge.resolve()):
                write_calls["n"] += 1
                if write_calls["n"] == 2:
                    raise OSError("Simulated mid-commit disk write failure on second file")
            return real_write_text(self_path, data, *args, **kwargs)

        with patch.object(Path, "write_text", _flaky_write_text):
            with pytest.raises(OSError, match="Simulated mid-commit"):
                tc_mod.apply_and_verify_repository_patch(
                    workspace_path=str(ws_edge),
                    target_file="billing_core/rates.py",
                    patched_content="",
                    patched_files=dict(synth_2file.reference_solution_files),
                    public_test_rel_path="tests/test_invoice_public.py",
                    holdout_test_dir=str(hold_edge),
                )
        # First file MUST have been restored to its exact original contents!
        assert s2f._hash_directory_files(ws_edge) == init_dir_sha
    finally:
        prv.configure_protected_repo_verifier(None)

    # 7. Equivalent 2-file repair across ALL 8 conditions — using qwen2.5:1.5b to ALSO verify C4 1.5b model lock!
    c4_seed_info = s2f.build_disjoint_c4_seed_database(tmp_path / "c4_seed")

    def _make_2file_worker(expected_mod: str) -> Callable[..., Dict[str, Any]]:
        def _w(*, purpose: str, preferred_model: str | None = None, **_: Any) -> Dict[str, Any]:
            # Must NEVER receive qwen2.5:3b when trial requested qwen2.5:1.5b (even in C4!)
            assert preferred_model == expected_mod, f"Unintended model escalation: {preferred_model} != {expected_mod}"
            if purpose == "analysis":
                return {
                    "status": "completed",
                    "lease_id": "lease-2f-diag",
                    "model": expected_mod,
                    "response": json.dumps({
                        "schema": "qc.diagnostic_hypothesis.v1",
                        "cited_symbol": "billing_core/invoice.py:build_invoice_summary",
                        "divergence_summary": "Basis-point divisor 100 and sign inversion in invoice summary.",
                        "competing_hypothesis": "None.",
                        "uncertainty": "low",
                        "abstain_needs_clarification": False,
                        "clarification_reason": "",
                    }),
                    "prompt_tokens": 280,
                    "gen_tokens": 55,
                    "truncated": False,
                }
            resp_txt = (
                "```python\n"
                "# === FILE: billing_core/rates.py ===\n"
                + synth_2file.reference_solution_files["billing_core/rates.py"]
                + "# === FILE: billing_core/invoice.py ===\n"
                + synth_2file.reference_solution_files["billing_core/invoice.py"]
                + "```"
            )
            return {
                "status": "completed",
                "lease_id": "lease-2f-patch",
                "model": expected_mod,
                "response": resp_txt,
                "prompt_tokens": 420,
                "gen_tokens": 160,
                "truncated": False,
            }

        return _w

    for arm_id in ("C0_prod", "C0", "C1", "D0", "D1", "C2", "C3", "C4"):
        tr_arm, evs_arm, _ = s2f.execute_isolated_s2_trial(
            experiment_id="EXP-8ARM-2FILE",
            fixture=synth_2file,
            condition_id=arm_id,
            model_id="qwen2.5:1.5b",
            model_digest="65ec06548149b04c096a120e4a6da9d4017ea809c91734ea5631e89f96ddc57b",
            repetition_seed=202601,
            runner_commit_sha="auto",
            trial_root_dir=tmp_path / f"run_{arm_id}",
            c4_seed_snapshot=c4_seed_info if arm_id == "C4" else None,
            worker_fn_override=_make_2file_worker("qwen2.5:1.5b"),
        )
        assert tr_arm["execution_status"] == "verified_repair", f"2-file repair failed in {arm_id}: {tr_arm}"
        assert tr_arm["verified_completion"] is True
        assert tr_arm["requested_model_id"] == "qwen2.5:1.5b"
        assert tr_arm["actual_model_id"] == "qwen2.5:1.5b"
        assert tr_arm["unrelated_files_preserved"] is True
        seff.validate_trial_outcome_consistency(tr_arm)
        if arm_id in ("C2", "C3", "C4"):
            assert len(evs_arm) == 2 and all(e["injected"] for e in evs_arm)
        else:
            assert len(evs_arm) == 0
