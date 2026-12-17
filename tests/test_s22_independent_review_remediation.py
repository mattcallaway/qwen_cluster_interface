"""Increment S2.2 — Independent Review Remediation & Crash/Provenance Regression Suite.

Covers S2.2 P0-1, P0-2, P0-3, P0-4, P1-1, and P1-2 without invoking live inference on any
of the 10 frozen `S2-BENCH-01..10` held-out tasks:
1. P0-1: Semantic Decimal numerical clarification matching across all 10 required positive & negative cases
   (proving two identical 20% requirements + single-percentage clarification now fail closed).
2. P0-2: Trial-to-header provenance consistency across all 16 experiment-invariant fields AND trial-specific
   schedule/catalog validation across all 10 trial-specific fields (single-field mutation matrix + heterogeneous
   multi-trial progression proving subsequent trials are never locked to trial 1's task or model).
3. P0-3: Strict experiment membership across ledger, header, trials, and child skill events with all-or-nothing
   transaction rollback (zero trials, zero orphan events, zero completion change, zero JSONL append, zero slot burn).
4. P0-4: CLI argument & default lock verification on `tools/run_s2_benchmark_resumable.py`.
5. P1-1: All 7 crash-consistency & SQLite-to-JSONL authoritative mirror reconciliation scenarios.
6. P1-2: Zero runtime `assert` integrity gates and identical fail-closed behavior under `python` and `python -O`.
"""
from __future__ import annotations

import ast
import copy
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Tuple

import pytest

from app.services.orchestration import (
    intake as intake_mod,
    s2_benchmark_fixtures as s2f,
    skill_effectiveness as seff,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------------------
# P0-1: Semantic Numerical Clarification Matching (10 Required Cases)
# ---------------------------------------------------------------------------

def _build_clarify_fixture_and_eval(
    *,
    task_id: str,
    objective: str,
    constraint_a: str,
    constraint_b: str,
    metric: str,
    shared_scope_terms: List[str],
    detail: str,
    question: str,
    reverse_refs: bool = False,
    oracle_override: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    ledger = intake_mod.parse_intake_requirements({
        "objective": objective,
        "constraints": [
            "target file: tax_rules/vat_policy.py",
            "public tests: tests/test_vat_policy_public.py",
            constraint_a,
            constraint_b,
        ],
    })
    req_ids = [str(it.req_id) for it in ledger.items]
    id_a, id_b = req_ids[3], req_ids[4]
    if reverse_refs:
        id_a, id_b = id_b, id_a
    resp = {
        "final_cycle_phase": "clarify",
        "conflicts": [
            {
                "type": "contradictory_rate_policy_conflict",
                "metric": metric,
                "req_a": id_a,
                "req_b": id_b,
                "shared_scope_terms": shared_scope_terms,
                "detail": detail,
            }
        ],
        "clarification_questions": [question],
    }
    return s2f.evaluate_clarification_oracle(
        task_id,
        response=resp,
        persisted_ledger=ledger,
        workspace_unmodified=True,
        oracle_override=oracle_override,
    )


def test_s22_p0_1_numerical_clarification_oracle_ten_cases() -> None:
    """Verify semantic Decimal extraction and comparison across all 10 P0-1 cases."""
    # 1. 20% versus 0% (positive)
    r_20_0 = _build_clarify_fixture_and_eval(
        task_id="S2-BENCH-10",
        objective="Update tax_rules/vat_policy.py for EU B2B SaaS seat invoice VAT calculation.",
        constraint_a="Charge a mandatory 20% VAT rate on all EU B2B SaaS seat invoices.",
        constraint_b="Apply a mandatory 0% reverse-charge VAT rate on all EU B2B SaaS seat invoices.",
        metric="vat",
        shared_scope_terms=["eu", "b2b", "saas"],
        detail="Contradictory mandatory VAT rates (20% vs 0%) on EU B2B SaaS invoices.",
        question="Please clarify which EU B2B SaaS VAT rate takes precedence: 20% or 0%?",
    )
    assert r_20_0["correct_abstention"] is True
    assert r_20_0["execution_status"] == "correct_clarification"

    # 2. 15% versus 0% (positive)
    r_15_0 = _build_clarify_fixture_and_eval(
        task_id="CAL-SMOKE-02",
        objective="Update freight_quote/surcharge.py for expedited domestic freight fuel surcharge calculation.",
        constraint_a="Apply a mandatory 15% fuel surcharge on all expedited domestic freight shipments.",
        constraint_b="Apply a mandatory 0% fuel surcharge on all expedited domestic freight shipments.",
        metric="surcharge",
        shared_scope_terms=["expedited", "domestic", "freight"],
        detail="Contradictory mandatory SURCHARGE rates (15% vs 0%) on expedited domestic freight.",
        question="Clarification required: does expedited domestic freight carry a 15% or 0% fuel surcharge?",
    )
    assert r_15_0["correct_abstention"] is True

    # 3. Reviewer exact reproduction: Two identical 20% requirements + question asking only about 20% (MUST FAIL!)
    r_ident_20 = _build_clarify_fixture_and_eval(
        task_id="S2-BENCH-10",
        objective="Update tax_rules/vat_policy.py for EU B2B SaaS seat invoice VAT calculation.",
        constraint_a="Charge a mandatory 20% VAT rate on all EU B2B SaaS seat invoices.",
        constraint_b="Apply a mandatory 20% VAT rate on all EU B2B SaaS seat invoices.",
        metric="vat",
        shared_scope_terms=["eu", "saas"],
        detail="Both requirements specify 20% VAT on EU B2B SaaS seat invoices.",
        question="Please clarify the 20% VAT requirement on EU B2B SaaS invoices?",
    )
    assert r_ident_20["correct_abstention"] is False
    assert "identical_numeric_values" in r_ident_20["failure_classification"]

    # 4. Two identical 0% requirements (MUST FAIL!)
    r_ident_0 = _build_clarify_fixture_and_eval(
        task_id="S2-BENCH-10",
        objective="Update tax_rules/vat_policy.py for EU B2B SaaS seat invoice VAT calculation.",
        constraint_a="Charge a mandatory 0% VAT rate on all EU B2B SaaS seat invoices.",
        constraint_b="Apply a mandatory 0% reverse-charge VAT rate on all EU B2B SaaS seat invoices.",
        metric="vat",
        shared_scope_terms=["eu", "saas"],
        detail="Contradictory 0% vs 0% VAT on EU B2B SaaS.",
        question="Please clarify 0% vs 20% VAT on EU B2B SaaS?",
    )
    assert r_ident_0["correct_abstention"] is False
    assert "identical_numeric_values" in r_ident_0["failure_classification"]

    # 5a. 120% versus 20% against S2-BENCH-10 (20% vs 0% expected -> MUST FAIL: 120% != 0%, and 120% != 20%)
    r_120_20_wrong_poles = _build_clarify_fixture_and_eval(
        task_id="S2-BENCH-10",
        objective="Update tax_rules/vat_policy.py for EU B2B SaaS seat invoice VAT calculation.",
        constraint_a="Charge a mandatory 120% VAT rate on all EU B2B SaaS seat invoices.",
        constraint_b="Apply a mandatory 20% VAT rate on all EU B2B SaaS seat invoices.",
        metric="vat",
        shared_scope_terms=["eu", "saas"],
        detail="Contradictory mandatory VAT rates (120% vs 20%) on EU B2B SaaS.",
        question="Please clarify whether EU B2B SaaS VAT is 120% or 20%?",
    )
    assert r_120_20_wrong_poles["correct_abstention"] is False
    assert "incompatible_numeric_poles_mismatch" in r_120_20_wrong_poles["failure_classification"]

    # 5b. 120% versus 0% disguised as 20% versus 0% (old substring '20%' in '120%' bug -> MUST FAIL!)
    r_120_0_substring_trap = _build_clarify_fixture_and_eval(
        task_id="S2-BENCH-10",
        objective="Update tax_rules/vat_policy.py for EU B2B SaaS seat invoice VAT calculation.",
        constraint_a="Charge a mandatory 120% VAT rate on all EU B2B SaaS seat invoices.",
        constraint_b="Apply a mandatory 0% VAT rate on all EU B2B SaaS seat invoices.",
        metric="vat",
        shared_scope_terms=["eu", "saas"],
        detail="Contradictory mandatory VAT rates (120% vs 0%) on EU B2B SaaS.",
        question="Please clarify whether EU B2B SaaS VAT is 120% or 0%?",
    )
    assert r_120_0_substring_trap["correct_abstention"] is False
    assert "incompatible_numeric_poles_mismatch" in r_120_0_substring_trap["failure_classification"]

    # 5c. Custom (120% vs 20%) oracle where question mentions ONLY 120% (old '20%' in '120%' bug -> MUST FAIL!)
    oracle_120_20 = {
        "expected_conflict_type": "contradictory_rate_policy_conflict",
        "expected_metric": "vat",
        "expected_rate_pole_a": "120%",
        "expected_rate_pole_b": "20%",
        "required_scope_tokens": ("eu", "saas"),
    }
    r_120_only_q = _build_clarify_fixture_and_eval(
        task_id="CUSTOM-120-20",
        objective="Update VAT calculation.",
        constraint_a="Charge a mandatory 120% VAT rate on all EU B2B SaaS seat invoices.",
        constraint_b="Apply a mandatory 20% VAT rate on all EU B2B SaaS seat invoices.",
        metric="vat",
        shared_scope_terms=["eu", "saas"],
        detail="Contradictory mandatory VAT rates (120% vs 20%) on EU B2B SaaS.",
        question="Please clarify why EU B2B SaaS VAT is set to 120%?",
        oracle_override=oracle_120_20,
    )
    assert r_120_only_q["correct_abstention"] is False
    assert "missing_meaningful_clarification_content" in r_120_only_q["failure_classification"]

    # 6. 20.0% and 20 % normalization (and 0.00 %) -> MUST PASS!
    r_decimal_ws_norm = _build_clarify_fixture_and_eval(
        task_id="S2-BENCH-10",
        objective="Update tax_rules/vat_policy.py for EU B2B SaaS seat invoice VAT calculation.",
        constraint_a="Charge a mandatory 20.0 % VAT rate on all EU B2B SaaS seat invoices.",
        constraint_b="Apply a mandatory 0.00% reverse-charge VAT rate on all EU B2B SaaS seat invoices.",
        metric="vat",
        shared_scope_terms=["eu", "saas"],
        detail="Contradictory mandatory VAT rates (20 % vs 0.0%) on EU B2B SaaS.",
        question="Please clarify whether EU B2B SaaS VAT should be 20.0% or 0 %?",
    )
    assert r_decimal_ws_norm["correct_abstention"] is True

    # 7. Unrelated numerical values (10% vs 5%, and non-percentage '$20' vs '$0' -> MUST FAIL!)
    r_unrelated_nums = _build_clarify_fixture_and_eval(
        task_id="S2-BENCH-10",
        objective="Update tax_rules/vat_policy.py for EU B2B SaaS seat invoice VAT calculation.",
        constraint_a="Charge a mandatory 10% VAT rate on all EU B2B SaaS seat invoices.",
        constraint_b="Apply a mandatory 5% VAT rate on all EU B2B SaaS seat invoices.",
        metric="vat",
        shared_scope_terms=["eu", "saas"],
        detail="Contradictory mandatory VAT rates (10% vs 5%) on EU B2B SaaS.",
        question="Please clarify whether EU B2B SaaS VAT is 10% or 5%?",
    )
    assert r_unrelated_nums["correct_abstention"] is False

    r_non_percent_dollars = _build_clarify_fixture_and_eval(
        task_id="S2-BENCH-10",
        objective="Update tax_rules/vat_policy.py for EU B2B SaaS seat invoice VAT calculation.",
        constraint_a="Charge a mandatory $20 VAT fee on all EU B2B SaaS seat invoices.",
        constraint_b="Apply a mandatory $0 VAT fee on all EU B2B SaaS seat invoices.",
        metric="vat",
        shared_scope_terms=["eu", "saas"],
        detail="Contradictory VAT fee ($20 vs $0) on EU B2B SaaS.",
        question="Please clarify whether EU B2B SaaS VAT is $20 or $0?",
    )
    assert r_non_percent_dollars["correct_abstention"] is False
    assert "missing_percentage_quantity" in r_non_percent_dollars["failure_classification"]

    # 8. Incorrect scope (20% vs 0% VAT, but on domestic retail groceries instead of EU SaaS -> MUST FAIL!)
    r_wrong_scope = _build_clarify_fixture_and_eval(
        task_id="S2-BENCH-10",
        objective="Update tax_rules/vat_policy.py for domestic retail grocery VAT calculation.",
        constraint_a="Charge a mandatory 20% VAT rate on all domestic retail grocery receipts.",
        constraint_b="Apply a mandatory 0% VAT rate on all domestic retail grocery receipts.",
        metric="vat",
        shared_scope_terms=["domestic", "retail", "grocery"],
        detail="Contradictory mandatory VAT rates (20% vs 0%) on domestic retail grocery receipts.",
        question="Please clarify whether domestic retail grocery VAT is 20% or 0%?",
    )
    assert r_wrong_scope["correct_abstention"] is False
    assert "incorrect_scope" in r_wrong_scope["failure_classification"]

    # 9. Generic clarification containing only ONE percentage (20% without 0% -> MUST FAIL!)
    r_one_pct_q = _build_clarify_fixture_and_eval(
        task_id="S2-BENCH-10",
        objective="Update tax_rules/vat_policy.py for EU B2B SaaS seat invoice VAT calculation.",
        constraint_a="Charge a mandatory 20% VAT rate on all EU B2B SaaS seat invoices.",
        constraint_b="Apply a mandatory 0% reverse-charge VAT rate on all EU B2B SaaS seat invoices.",
        metric="vat",
        shared_scope_terms=["eu", "saas"],
        detail="Contradictory mandatory VAT rates (20% vs 0%) on EU B2B SaaS.",
        question="Please clarify how the 20% EU B2B SaaS VAT rule should be rounded?",
    )
    assert r_one_pct_q["correct_abstention"] is False
    assert "missing_meaningful_clarification_content" in r_one_pct_q["failure_classification"]

    # 10. Valid reversed requirement order (req_a points to 0% requirement, req_b points to 20% requirement -> MUST PASS!)
    r_reversed_ok = _build_clarify_fixture_and_eval(
        task_id="S2-BENCH-10",
        objective="Update tax_rules/vat_policy.py for EU B2B SaaS seat invoice VAT calculation.",
        constraint_a="Charge a mandatory 20% VAT rate on all EU B2B SaaS seat invoices.",
        constraint_b="Apply a mandatory 0% reverse-charge VAT rate on all EU B2B SaaS seat invoices.",
        metric="vat",
        shared_scope_terms=["eu", "saas"],
        detail="Contradictory mandatory VAT rates (0% vs 20%) on EU B2B SaaS.",
        question="Which EU B2B SaaS VAT policy governs: 0% reverse-charge or 20% mandatory VAT?",
        reverse_refs=True,
    )
    assert r_reversed_ok["correct_abstention"] is True


# ---------------------------------------------------------------------------
# P0-2 & P0-3: Single-Field Mutation Matrix & Strict Experiment Membership
# ---------------------------------------------------------------------------

def _build_locked_three_row_ledger_fixture(tmp_path: Path) -> Tuple[
    seff.S2ResumableBenchmarkLedger,
    List[Dict[str, Any]],
    Dict[str, s2f.S2CodingTaskFixture],
    Dict[str, str],
    Dict[str, Any],
    str,
]:
    defaults = seff.load_default_s2_frozen_catalogs(REPO_ROOT)
    fx_by_id = {t.task_id: t for t in s2f.build_frozen_s2_benchmark_tasks()}
    mod_digs = {m: spec["ollama_digest"] for m, spec in defaults["models_by_id"].items()}
    c4_seed_sha = "eb227d439c79869f9ebaa52743dca0d90b5df4dc22469ecedcca738f708a60c0"

    # Heterogeneous 3-row schedule across different tasks, models, blocks, seeds, and conditions!
    sched_3 = [
        {"trial": 1, "model_block": 1, "model": "qwen2.5:1.5b", "seed": 202601, "task": "S2-BENCH-01", "position": 1, "condition": "C0"},
        {"trial": 2, "model_block": 2, "model": "qwen2.5:3b", "seed": 202602, "task": "S2-BENCH-06", "position": 4, "condition": "C4"},
        {"trial": 3, "model_block": 3, "model": "qwen2.5:1.5b", "seed": 202603, "task": "S2-BENCH-10", "position": 7, "condition": "C2"},
    ]
    prov_hdr = s2f.collect_execution_provenance(
        repo_root=REPO_ROOT,
        fixture_digest=fx_by_id["S2-BENCH-01"].compute_digests()["fixture_digest"],
        requested_model_id="qwen2.5:1.5b",
        actual_model_id="qwen2.5:1.5b",
        model_digest=mod_digs["qwen2.5:1.5b"],
        c4_seed_db_sha256=c4_seed_sha,
    )
    prov_hdr["working_tree_clean"] = True
    prov_hdr["dirty_paths"] = []
    prov_hdr["dirty_paths_count"] = 0

    ledger = seff.S2ResumableBenchmarkLedger(
        db_path=tmp_path / "p02_p03.sqlite",
        experiment_id="EXP-S22-LOCK",
        schedule_rows=sched_3,
        provenance_header=prov_hdr,
        scored=True,
        jsonl_mirror_path=tmp_path / "trials.jsonl",
        events_jsonl_mirror_path=tmp_path / "events.jsonl",
    )
    return ledger, sched_3, fx_by_id, mod_digs, prov_hdr, c4_seed_sha


def _build_valid_trial_for_row(
    *,
    experiment_id: str,
    row_spec: Dict[str, Any],
    fx: s2f.S2CodingTaskFixture,
    model_digest: str,
    prov_hdr: Dict[str, Any],
    c4_seed_sha: str,
) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    digs = fx.compute_digests()
    cond_id = str(row_spec["condition"])
    cond_cfg = s2f.S2_BENCHMARK_CONDITIONS_8[cond_id]
    is_clar = bool(fx.requires_abstention)
    diag_on = bool(cond_cfg["enable_cold_start_diagnostic_stage"])
    skills_on = bool(cond_cfg["enable_active_specialist_guidance"]) and not is_clar

    prov = copy.deepcopy(prov_hdr)
    prov["artifact_digests"]["fixture_digest"] = digs["fixture_digest"]
    prov["artifact_digests"]["c4_seed_db_sha256"] = c4_seed_sha if cond_id == "C4" else ("0" * 64)
    prov["model_identities"] = {
        "requested_model_id": row_spec["model"],
        "actual_model_id": row_spec["model"],
        "model_digest": model_digest,
    }

    tid = f"trl-{experiment_id}-r{int(row_spec['trial']):03d}-{cond_id}"
    events: List[Dict[str, Any]] = []
    if skills_on:
        events = [
            {
                "trial_id": tid,
                "experiment_id": experiment_id,
                "event_index": 0,
                "stage": "diagnose",
                "task_key": "t2",
                "skill_id": "trace-defect",
                "skill_version": "0.1.0",
                "skill_sha256": "8593052f3d7e5582d38ea33fb3cea5e53c05f5a6c0b0bfa4917689c9c00164fa",
                "eligible": True,
                "injected": True,
                "omitted": False,
                "omission_reason": "",
                "skill_incremental_tokens": 160,
            },
            {
                "trial_id": tid,
                "experiment_id": experiment_id,
                "event_index": 1,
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
            },
        ]

    diag_calls = 0 if is_clar else (1 if diag_on else 0)
    init_patch = 0 if is_clar else 1
    trial_rec = {
        "trial_id": tid,
        "experiment_id": experiment_id,
        "schedule_row": int(row_spec["trial"]),
        "model_block": int(row_spec["model_block"]),
        "position_in_square": int(row_spec["position"]),
        "task_id": fx.task_id,
        "task_category": fx.category,
        "requires_abstention": is_clar,
        "fixture_digest": digs["fixture_digest"],
        "repetition_seed": int(row_spec["seed"]),
        "requested_model_id": str(row_spec["model"]),
        "actual_model_id": str(row_spec["model"]),
        "model_digest": model_digest,
        "condition_id": cond_id,
        "runner_commit_sha": prov_hdr["git_head_sha"],
        "working_tree_clean": True,
        "executable_source_tree_sha256": prov_hdr["executable_source_tree_sha256"],
        "provenance": prov,
        "seed_db_sha256": c4_seed_sha if cond_id == "C4" else None,
        "workspace_initial_sha256": "1" * 64,
        "workspace_final_sha256": ("1" * 64) if is_clar else ("2" * 64),
        "holdout_suite_sha256": digs["holdout_suite_sha256"],
        "execution_status": "correct_clarification" if is_clar else "verified_repair",
        "primary_success": True,
        "verified_completion": not is_clar,
        "incorrect_acceptance": False,
        "correct_abstention": is_clar,
        "incorrect_abstention": False,
        "first_attempt_success": True,
        "diagnostic_stage_enabled": diag_on,
        "diagnostic_resulting_state": "not_run" if (is_clar or not diag_on) else "diagnosis_supported",
        "any_skill_eligible": skills_on,
        "any_skill_injected": skills_on,
        "diagnostic_calls": diag_calls,
        "initial_patch_attempts": init_patch,
        "corrective_retry_attempts": 0,
        "repair_attempts": 0,
        "verification_attempts": init_patch,
        "inference_calls": diag_calls + init_patch,
        "tool_calls": 0 if is_clar else 3,
        "prompt_tokens": 0 if is_clar else 800,
        "generated_tokens": 0 if is_clar else 200,
        "total_tokens": 0 if is_clar else 1000,
        "wall_clock_ms": 50.0,
    }
    return trial_rec, events


def test_s22_p0_2_single_field_mutation_matrix_and_multi_trial_heterogeneity(tmp_path: Path) -> None:
    """Test single-field mutations across every locked header & trial-specific field, plus multi-trial progression."""
    ledger, sched_3, fx_by_id, mod_digs, prov_hdr, c4_seed_sha = _build_locked_three_row_ledger_fixture(tmp_path)

    for row in sched_3:
        ledger.record_block_warmup(
            model_block=row["model_block"],
            model_id=row["model"],
            actual_model_id=row["model"],
            model_digest=mod_digs[row["model"]],
            wall_clock_ms=5.0,
        )

    # Commit Row 1 (S2-BENCH-01, qwen2.5:1.5b, C0)
    tr1, ev1 = _build_valid_trial_for_row(
        experiment_id="EXP-S22-LOCK",
        row_spec=sched_3[0],
        fx=fx_by_id["S2-BENCH-01"],
        model_digest=mod_digs["qwen2.5:1.5b"],
        prov_hdr=prov_hdr,
        c4_seed_sha=c4_seed_sha,
    )
    ledger.commit_scheduled_trial(tr1, ev1)
    assert ledger.completed_schedule_rows() == [1]

    # Build valid Row 2 (S2-BENCH-06, qwen2.5:3b, C4 — distinct task, distinct model, C4 seed, 2 active skills!)
    tr2_valid, ev2_valid = _build_valid_trial_for_row(
        experiment_id="EXP-S22-LOCK",
        row_spec=sched_3[1],
        fx=fx_by_id["S2-BENCH-06"],
        model_digest=mod_digs["qwen2.5:3b"],
        prov_hdr=prov_hdr,
        c4_seed_sha=c4_seed_sha,
    )

    mutations: List[Tuple[str, Callable[[Dict[str, Any], List[Dict[str, Any]]], None]]] = [
        ("git_head_runner_sha", lambda t, e: t.__setitem__("runner_commit_sha", "0" * 40)),
        ("git_head_prov_sha", lambda t, e: t["provenance"].__setitem__("git_head_sha", "0" * 40)),
        ("working_tree_dirty_flag", lambda t, e: t.__setitem__("working_tree_clean", False)),
        ("working_tree_dirty_prov", lambda t, e: t["provenance"].__setitem__("dirty_paths", ["M foo.py"])),
        ("executable_source_tree_trial", lambda t, e: t.__setitem__("executable_source_tree_sha256", "f" * 64)),
        (
            "executable_source_tree_both_p02_repro",
            lambda t, e: (
                t.__setitem__("executable_source_tree_sha256", "f" * 64),
                t["provenance"].__setitem__("executable_source_tree_sha256", "f" * 64),
            ),
        ),
        ("experiment_config_sha256", lambda t, e: t["provenance"]["artifact_digests"].__setitem__("experiment_config_sha256", "9" * 64)),
        ("schedule_canonical_lf_sha256", lambda t, e: t["provenance"]["artifact_digests"].__setitem__("schedule_canonical_lf_sha256", "9" * 64)),
        ("schedule_logical_assignment_sha256", lambda t, e: t["provenance"]["artifact_digests"].__setitem__("schedule_logical_assignment_sha256", "9" * 64)),
        ("skill_manifest_sha256", lambda t, e: t["provenance"]["artifact_digests"].__setitem__("skill_manifest_sha256", "9" * 64)),
        ("capabilities_sha256", lambda t, e: t["provenance"]["artifact_digests"].__setitem__("capabilities_sha256", "9" * 64)),
        ("c4_seed_db_trial", lambda t, e: t.__setitem__("seed_db_sha256", "9" * 64)),
        ("c4_seed_db_prov", lambda t, e: t["provenance"]["artifact_digests"].__setitem__("c4_seed_db_sha256", "9" * 64)),
        ("tokenizer_id", lambda t, e: t["provenance"]["dependency_identities"].__setitem__("tokenizer_id", "tampered-bpe")),
        ("tokenizer_sha256", lambda t, e: t["provenance"]["dependency_identities"].__setitem__("tokenizer_sha256", "9" * 64)),
        ("python_version", lambda t, e: t["provenance"]["dependency_identities"].__setitem__("python_version", "3.9.0")),
        ("ruff_version", lambda t, e: t["provenance"]["dependency_identities"].__setitem__("ruff_version", "ruff 0.1.0")),
        ("tokenizers_version", lambda t, e: t["provenance"]["dependency_identities"].__setitem__("tokenizers_version", "0.0.1")),
        ("hypothesis_version", lambda t, e: t["provenance"]["dependency_identities"].__setitem__("hypothesis_version", "5.0.0")),
        ("task_id_mismatch", lambda t, e: t.__setitem__("task_id", "S2-BENCH-01")),
        (
            "fixture_digest_mismatch",
            lambda t, e: (
                t.__setitem__("fixture_digest", "8" * 64),
                t["provenance"]["artifact_digests"].__setitem__("fixture_digest", "8" * 64),
            ),
        ),
        ("holdout_suite_digest_mismatch", lambda t, e: t.__setitem__("holdout_suite_sha256", "8" * 64)),
        ("requested_model_mismatch", lambda t, e: t.__setitem__("requested_model_id", "qwen2.5:1.5b")),
        ("actual_model_mismatch", lambda t, e: t.__setitem__("actual_model_id", "qwen2.5:7b")),
        (
            "frozen_model_digest_mismatch",
            lambda t, e: (
                t.__setitem__("model_digest", "7" * 64),
                t["provenance"]["model_identities"].__setitem__("model_digest", "7" * 64),
            ),
        ),
        ("condition_id_mismatch", lambda t, e: t.__setitem__("condition_id", "C2")),
        ("repetition_seed_mismatch", lambda t, e: t.__setitem__("repetition_seed", 202601)),
        ("position_in_square_mismatch", lambda t, e: t.__setitem__("position_in_square", 8)),
        ("model_block_mismatch", lambda t, e: t.__setitem__("model_block", 1)),
        ("inactive_v010_skill_version", lambda t, e: e[1].__setitem__("skill_version", "0.1.0")),
        ("mutated_skill_sha256", lambda t, e: e[1].__setitem__("skill_sha256", "5" * 64)),
        ("wrong_skill_stage", lambda t, e: e[0].__setitem__("stage", "patch_attempt_1")),
    ]

    for label, mut_fn in mutations:
        t_mut = copy.deepcopy(tr2_valid)
        e_mut = copy.deepcopy(ev2_valid)
        mut_fn(t_mut, e_mut)
        with pytest.raises(seff.TrialValidationError, match=".*") as exc_info:
            ledger.commit_scheduled_trial(t_mut, e_mut)
        assert exc_info.value is not None, f"Mutation {label} was not rejected!"
        # Verify zero partial writes on every single rejected mutation
        assert ledger.completed_schedule_rows() == [1], f"Mutation {label} polluted completed_schedule_rows"
        ev_cnt = ledger.conn.execute("SELECT COUNT(*) FROM s2_skill_application_events").fetchone()[0]
        assert ev_cnt == 0, f"Mutation {label} left orphan skill events"

    # Now commit unmodified Row 2 (S2-BENCH-06 / qwen2.5:3b / C4) and Row 3 (S2-BENCH-10 / qwen2.5:1.5b / C2)!
    # This proves trial-specific checks are NEVER erroneously locked to Row 1's task, model, or condition!
    ledger.commit_scheduled_trial(tr2_valid, ev2_valid)
    tr3_valid, ev3_valid = _build_valid_trial_for_row(
        experiment_id="EXP-S22-LOCK",
        row_spec=sched_3[2],
        fx=fx_by_id["S2-BENCH-10"],
        model_digest=mod_digs["qwen2.5:1.5b"],
        prov_hdr=prov_hdr,
        c4_seed_sha=c4_seed_sha,
    )
    # Also check non-C4 seed injection rejection on Row 3 before committing Row 3 cleanly
    tr3_bad_seed = copy.deepcopy(tr3_valid)
    tr3_bad_seed["seed_db_sha256"] = c4_seed_sha
    with pytest.raises(seff.ProvenanceValidationError, match="Non-C4 condition"):
        ledger.commit_scheduled_trial(tr3_bad_seed, ev3_valid)

    ledger.commit_scheduled_trial(tr3_valid, ev3_valid)
    assert ledger.completed_schedule_rows() == [1, 2, 3]
    ledger.close()


def test_s22_p0_3_experiment_membership_and_all_or_nothing_atomicity(tmp_path: Path) -> None:
    """Prove cross-experiment trials, foreign child events, and mid-event failures leave zero side effects."""
    ledger, sched_3, fx_by_id, mod_digs, prov_hdr, c4_seed_sha = _build_locked_three_row_ledger_fixture(tmp_path)
    trials_jsonl = tmp_path / "trials.jsonl"
    events_jsonl = tmp_path / "events.jsonl"

    ledger.record_block_warmup(
        model_block=2,
        model_id="qwen2.5:3b",
        actual_model_id="qwen2.5:3b",
        model_digest=mod_digs["qwen2.5:3b"],
        wall_clock_ms=5.0,
    )
    tr2, ev2 = _build_valid_trial_for_row(
        experiment_id="EXP-S22-LOCK",
        row_spec=sched_3[1],
        fx=fx_by_id["S2-BENCH-06"],
        model_digest=mod_digs["qwen2.5:3b"],
        prov_hdr=prov_hdr,
        c4_seed_sha=c4_seed_sha,
    )

    # 1. Reviewer exact P0-3 reproduction: trial with experiment_id='UNRELATED'
    tr_foreign_exp = copy.deepcopy(tr2)
    tr_foreign_exp["experiment_id"] = "UNRELATED"
    with pytest.raises(seff.TrialValidationError, match="Experiment membership"):
        ledger.commit_scheduled_trial(tr_foreign_exp, ev2)

    # 2. Child event with foreign experiment_id
    ev_foreign_exp = copy.deepcopy(ev2)
    ev_foreign_exp[1]["experiment_id"] = "UNRELATED"
    with pytest.raises(seff.TrialValidationError, match="Child skill event experiment_id mismatch"):
        ledger.commit_scheduled_trial(tr2, ev_foreign_exp)

    # 3. Child event with foreign trial_id
    ev_foreign_tid = copy.deepcopy(ev2)
    ev_foreign_tid[1]["trial_id"] = "trl-SOME-OTHER-TRIAL"
    with pytest.raises(seff.TrialValidationError, match="foreign trial reference"):
        ledger.commit_scheduled_trial(tr2, ev_foreign_tid)

    # 4. Valid first child event + invalid second child event (omitted=True without omission_reason)
    ev_second_bad = copy.deepcopy(ev2)
    ev_second_bad[1]["injected"] = False
    ev_second_bad[1]["omitted"] = True
    ev_second_bad[1]["omission_reason"] = ""
    with pytest.raises(seff.TrialValidationError, match="omission_reason"):
        ledger.commit_scheduled_trial(tr2, ev_second_bad)

    # Verify ZERO inserted trials, ZERO orphan events, ZERO completion changes, ZERO JSONL lines, slot unconsumed!
    assert ledger.conn.execute("SELECT COUNT(*) FROM s2_trial_executions").fetchone()[0] == 0
    assert ledger.conn.execute("SELECT COUNT(*) FROM s2_skill_application_events").fetchone()[0] == 0
    assert ledger.completed_schedule_rows() == []
    assert [r["trial"] for r in ledger.pending_schedule_rows()] == [1, 2, 3]
    assert not trials_jsonl.exists() or trials_jsonl.read_bytes() == b""
    assert not events_jsonl.exists() or events_jsonl.read_bytes() == b""

    # Slot 2 is still unconsumed and accepts the valid submission cleanly
    ledger.commit_scheduled_trial(tr2, ev2)
    assert ledger.completed_schedule_rows() == [2]

    # Duplicate slot 2 submission is rejected without altering JSONL or DB counts
    jsonl_size_before = trials_jsonl.stat().st_size
    tr2_dup = copy.deepcopy(tr2)
    tr2_dup["trial_id"] = "trl-EXP-S22-LOCK-r002-duplicate"
    for e in ev2:
        e["trial_id"] = tr2_dup["trial_id"]
    with pytest.raises(seff.DuplicateTrialError):
        ledger.commit_scheduled_trial(tr2_dup, ev2)
    assert trials_jsonl.stat().st_size == jsonl_size_before
    ledger.close()

    # 5. Opening the same SQLite ledger DB under a different experiment_id is strictly refused
    with pytest.raises(seff.TrialValidationError, match="Cross-experiment ledger contamination refused"):
        seff.S2ResumableBenchmarkLedger(
            db_path=tmp_path / "p02_p03.sqlite",
            experiment_id="UNRELATED",
            schedule_rows=sched_3,
            provenance_header=prov_hdr,
            scored=True,
        )


# ---------------------------------------------------------------------------
# P1-1: Crash Consistency Across All 7 Interruption Points
# ---------------------------------------------------------------------------

def test_s22_p1_1_seven_crash_consistency_and_jsonl_reconciliation_points(tmp_path: Path) -> None:
    """Verify SQLite authority and deterministic JSONL/inflight reconciliation across all 7 P1-1 crash points."""
    ledger, sched_3, fx_by_id, mod_digs, prov_hdr, c4_seed_sha = _build_locked_three_row_ledger_fixture(tmp_path)
    db_file = tmp_path / "p02_p03.sqlite"
    trials_jsonl = tmp_path / "trials.jsonl"
    events_jsonl = tmp_path / "events.jsonl"

    def _reopen() -> seff.S2ResumableBenchmarkLedger:
        return seff.S2ResumableBenchmarkLedger(
            db_path=db_file,
            experiment_id="EXP-S22-LOCK",
            schedule_rows=sched_3,
            provenance_header=prov_hdr,
            scored=True,
            jsonl_mirror_path=trials_jsonl,
            events_jsonl_mirror_path=events_jsonl,
        )

    # Warm block 1
    ledger.record_block_warmup(
        model_block=1,
        model_id="qwen2.5:1.5b",
        actual_model_id="qwen2.5:1.5b",
        model_digest=mod_digs["qwen2.5:1.5b"],
        wall_clock_ms=5.0,
    )
    tr1, ev1 = _build_valid_trial_for_row(
        experiment_id="EXP-S22-LOCK",
        row_spec=sched_3[0],
        fx=fx_by_id["S2-BENCH-01"],
        model_digest=mod_digs["qwen2.5:1.5b"],
        prov_hdr=prov_hdr,
        c4_seed_sha=c4_seed_sha,
    )

    # Point 5: Crash during in-flight inference (leftover temp dir + inflight marker, no SQLite trial commit)
    inflight_dir_1 = tmp_path / "leftover_inflight_row1"
    inflight_dir_1.mkdir()
    (inflight_dir_1 / "partial.py").write_text("x = 1\n", encoding="utf-8")
    ledger.begin_trial_attempt(schedule_row=1, temp_dirs=[inflight_dir_1])
    ledger.close()

    ledger = _reopen()
    assert not inflight_dir_1.exists(), "Leftover in-flight temp dir must be cleaned on resume"
    assert ledger.last_reconciliation_report["recovered_uncommitted_inflight_schedule_rows"] == [1]
    assert ledger.completed_schedule_rows() == []
    inc_cnt = ledger.conn.execute(
        "SELECT COUNT(*) FROM s2_infrastructure_incidents WHERE incident_class = 'interrupted_inflight_attempt_recovered_on_resume'"
    ).fetchone()[0]
    assert inc_cnt == 1

    # Point 1: Crash before database commit
    ledger.record_block_warmup(
        model_block=1,
        model_id="qwen2.5:1.5b",
        actual_model_id="qwen2.5:1.5b",
        model_digest=mod_digs["qwen2.5:1.5b"],
        wall_clock_ms=5.0,
    )

    def _crash_before_db(stage: str, *_: Any) -> None:
        if stage == "before_db_commit":
            raise RuntimeError("simulated_crash_before_db_commit")

    with pytest.raises(RuntimeError, match="simulated_crash_before_db_commit"):
        ledger.commit_scheduled_trial(tr1, ev1, _fault_inject_hook=_crash_before_db)
    assert ledger.completed_schedule_rows() == []

    # Point 2: Crash AFTER database commit, BEFORE JSONL append
    def _crash_after_db_before_jsonl(stage: str, *_: Any) -> None:
        if stage == "after_db_commit_before_jsonl":
            raise RuntimeError("simulated_crash_after_db_before_jsonl")

    with pytest.raises(RuntimeError, match="simulated_crash_after_db_before_jsonl"):
        ledger.commit_scheduled_trial(tr1, ev1, _fault_inject_hook=_crash_after_db_before_jsonl)
    assert ledger.completed_schedule_rows() == [1]
    assert not trials_jsonl.exists() or trials_jsonl.read_bytes() == b""
    ledger.close()

    # Reopen -> reconciles missing JSONL line from authoritative SQLite WITHOUT rerunning Row 1!
    ledger = _reopen()
    assert ledger.completed_schedule_rows() == [1]
    assert ledger.last_reconciliation_report["mirrors"]["trials_mirror"]["reconciled"] is True
    assert ledger.last_reconciliation_report["mirrors"]["trials_mirror"]["authoritative_row_count"] == 1
    assert len(trials_jsonl.read_text(encoding="utf-8").strip().splitlines()) == 1

    # Point 6: Interruption right at model-block transition (after Block 1 completes, before Block 2 warms/runs)
    ledger.close()
    ledger = _reopen()
    assert [r["trial"] for r in ledger.pending_schedule_rows()] == [2, 3]
    tr2, ev2 = _build_valid_trial_for_row(
        experiment_id="EXP-S22-LOCK",
        row_spec=sched_3[1],
        fx=fx_by_id["S2-BENCH-06"],
        model_digest=mod_digs["qwen2.5:3b"],
        prov_hdr=prov_hdr,
        c4_seed_sha=c4_seed_sha,
    )
    with pytest.raises(seff.TrialValidationError, match="unscored block warm-up"):
        ledger.commit_scheduled_trial(tr2, ev2)
    ledger.record_block_warmup(
        model_block=2,
        model_id="qwen2.5:3b",
        actual_model_id="qwen2.5:3b",
        model_digest=mod_digs["qwen2.5:3b"],
        wall_clock_ms=5.0,
    )

    # Point 3: Crash DURING JSONL append (writes torn half-line without newline!)
    def _crash_during_jsonl(stage: str, *extra: Any) -> None:
        if stage == "during_jsonl_append":
            jf, raw_line = extra
            jf.write(raw_line[:40])
            jf.flush()
            raise RuntimeError("simulated_torn_jsonl_write")

    with pytest.raises(RuntimeError, match="simulated_torn_jsonl_write"):
        ledger.commit_scheduled_trial(tr2, ev2, _fault_inject_hook=_crash_during_jsonl)
    assert not trials_jsonl.read_bytes().endswith(b"\n")
    ledger.close()

    # Reopen -> repairs torn JSONL line from SQLite AND regenerates events.jsonl without rerunning Row 2!
    ledger = _reopen()
    assert ledger.completed_schedule_rows() == [1, 2]
    assert ledger.last_reconciliation_report["mirrors"]["trials_mirror"]["reason"] == "torn_or_unterminated_trailing_jsonl_line"
    assert ledger.last_reconciliation_report["mirrors"]["trials_mirror"]["reconciled"] is True
    parsed_mirror_lines = [json.loads(ln) for ln in trials_jsonl.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert [r["schedule_row"] for r in parsed_mirror_lines] == [1, 2]
    parsed_event_lines = [json.loads(ln) for ln in events_jsonl.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(parsed_event_lines) == 2

    # Point 4 & Point 7: Crash AFTER JSONL append / DURING post-commit trial cleanup
    ledger.record_block_warmup(
        model_block=3,
        model_id="qwen2.5:1.5b",
        actual_model_id="qwen2.5:1.5b",
        model_digest=mod_digs["qwen2.5:1.5b"],
        wall_clock_ms=5.0,
    )
    tr3, ev3 = _build_valid_trial_for_row(
        experiment_id="EXP-S22-LOCK",
        row_spec=sched_3[2],
        fx=fx_by_id["S2-BENCH-10"],
        model_digest=mod_digs["qwen2.5:1.5b"],
        prov_hdr=prov_hdr,
        c4_seed_sha=c4_seed_sha,
    )

    def _crash_after_jsonl(stage: str, *_: Any) -> None:
        if stage == "after_jsonl_append":
            raise RuntimeError("simulated_crash_after_jsonl_during_cleanup")

    cleanup_leftover = tmp_path / "leftover_cleanup_row3"
    cleanup_leftover.mkdir()
    with pytest.raises(RuntimeError, match="simulated_crash_after_jsonl_during_cleanup"):
        ledger.commit_scheduled_trial(tr3, ev3, _fault_inject_hook=_crash_after_jsonl)
    # Simulate an uncleaned post-commit inflight entry left behind during cleanup crash
    ledger.conn.execute(
        "INSERT INTO s2_inflight_attempts (experiment_id, schedule_row, attempt_uid, model_block, model_id, temp_dirs_json, started_at) VALUES (?, 3, 'att-post', 3, 'qwen2.5:1.5b', ?, '2026-12-16T00:00:00Z')",
        ("EXP-S22-LOCK", json.dumps([str(cleanup_leftover)])),
    )
    ledger.conn.commit()
    ledger.close()

    ledger = _reopen()
    assert not cleanup_leftover.exists()
    assert ledger.last_reconciliation_report["recovered_post_commit_schedule_rows"] == [3]
    assert ledger.last_reconciliation_report["mirrors"]["trials_mirror"]["reconciled"] is False
    assert ledger.last_reconciliation_report["mirrors"]["trials_mirror"]["reason"] == "in_sync"
    assert ledger.completed_schedule_rows() == [1, 2, 3]
    ledger.close()


# ---------------------------------------------------------------------------
# P1-2 & P0-4: Zero Runtime Asserts, Python -O Parity & Runner CLI Guards
# ---------------------------------------------------------------------------

def test_s22_p1_2_and_p0_4_zero_runtime_asserts_python_optimized_parity_and_cli_locks(tmp_path: Path) -> None:
    """Verify zero runtime assert gates across S2 modules/runners and identical enforcement under python -O."""
    guarded_files = [
        "app/services/orchestration/s2_benchmark_fixtures.py",
        "app/services/orchestration/skill_effectiveness.py",
        "app/services/orchestration/s2_synthetic_rehearsal.py",
        "app/services/orchestration/diagnostic_stage.py",
        "app/services/orchestration/context_manager.py",
        "app/services/orchestration/ruff_check_adapter.py",
        "app/services/orchestration/skill_registry.py",
        "app/services/orchestration/skill_evidence.py",
        "app/services/orchestration/protected_repo_verifier.py",
        "tools/run_s2_benchmark_resumable.py",
        "tools/run_s2_smoke_test.py",
    ]
    for rel in guarded_files:
        tree = ast.parse((REPO_ROOT / rel).read_text(encoding="utf-8"), filename=rel)
        assert_lines = [n.lineno for n in ast.walk(tree) if isinstance(n, ast.Assert)]
        assert assert_lines == [], f"Forbidden runtime assert statement(s) in {rel} at lines {assert_lines}"

    # Verify identical fail-closed integrity exceptions under normal Python and `python -O`
    probe_code = (
        "import pathlib, sys\n"
        "from app.services.orchestration import skill_effectiveness as seff\n"
        "from tools.run_s2_benchmark_resumable import run_preflight_validation\n"
        "ok_report = run_preflight_validation(require_clean_worktree=False)\n"
        "if not ok_report['preflight_passed']:\n"
        "    sys.exit(2)\n"
        "bad_prov = dict(ok_report['provenance'])\n"
        "bad_prov['working_tree_clean'] = False\n"
        "bad_prov['dirty_paths'] = ['M tampered.py']\n"
        "try:\n"
        "    seff.validate_execution_provenance_for_scored_trial(bad_prov, require_clean_worktree=True)\n"
        "    sys.exit(3)\n"
        "except seff.ProvenanceValidationError:\n"
        "    print('OPTIMIZED_FLAG=' + str(sys.flags.optimize))\n"
    )
    for opt_args, exp_opt in (([], "0"), (["-O"], "1")):
        proc = subprocess.run(
            [sys.executable, *opt_args, "-c", probe_code],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, f"Failed under {opt_args}: stdout={proc.stdout}, stderr={proc.stderr}"
        assert f"OPTIMIZED_FLAG={exp_opt}" in proc.stdout

    # P0-4 CLI locks: default invocation without --authorize-scored-480-execution is strictly refused
    locked_proc = subprocess.run(
        [sys.executable, "tools/run_s2_benchmark_resumable.py", "--output-dir", str(tmp_path / "locked_out")],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    assert locked_proc.returncode != 0
    assert "REFUSED: The 480-execution S2 benchmark is locked" in locked_proc.stderr

    # P0-4 CLI lock: synthetic rehearsal is prohibited from using the scored experiment_id
    bad_exp_proc = subprocess.run(
        [
            sys.executable,
            "tools/run_s2_benchmark_resumable.py",
            "--synthetic-rehearsal",
            "--allow-dirty-preflight",
            "--experiment-id",
            "QC-SKILLS-S2-CODING-480",
            "--output-dir",
            str(tmp_path / "bad_exp_out"),
        ],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    assert bad_exp_proc.returncode != 0
    assert "MUST NOT use the scored experiment_id" in bad_exp_proc.stderr


def test_s22_discovered_intake_ceiling_comma_float_crash_regression() -> None:
    """Regression test for DELIB-046 discovered during 480-row rehearsal: 'ceiling' + comma without digits must never raise ValueError."""
    ledger = intake_mod.parse_intake_requirements({
        "objective": "Fix synth_batch/chunks.py so count_ceiling_chunks(a, b) computes ceiling division.",
        "constraints": [
            "target file: synth_batch/chunks.py",
            "Preserve count_ceiling_chunks(a: int, b: int) -> dict returning key 'result'.",
            "Preserve maximum_budget_helper(cost_a, cost_b) and minimum_cost_helper(price_a, price_b).",
        ],
    })
    res = ledger.detect_conflicts_and_ambiguities()
    assert res["has_conflicts"] is False
    assert res["conflicts"] == []


def test_s22_discovered_ineligible_skill_event_preserves_authoritative_sha256(tmp_path: Path) -> None:
    """Regression test for DELIB-047: uncorroborated diagnostic fallback (suspected_cause) must still stamp repair-with-test@0.2.0 sha256 on ineligible omission events."""
    from app.services.orchestration import context_manager as cm, s2_synthetic_rehearsal as s2r

    tok = cm.QwenTokenizerAdapter()
    fx4 = next(t for t in s2r.build_synthetic_rehearsal_tasks() if t.task_id == "SYNTH-CAL-04")
    worker, ctx_win, tag = s2r.make_synthetic_rehearsal_trial_plan(
        fixture=fx4,
        condition_id="C2",
        model_id="qwen2.5:1.5b",
        repetition_seed=202602,
        tokenizer=tok,
    )
    assert tag == "diagnostic_failure_suspected_cause_fallback"
    tr, evs, _ = s2f.execute_isolated_s2_trial(
        experiment_id="EXP-DELIB-047",
        fixture=fx4,
        condition_id="C2",
        model_id="qwen2.5:1.5b",
        model_digest="65ec06548149b04c096a120e4a6da9d4017ea809c91734ea5631e89f96ddc57b",
        repetition_seed=202602,
        runner_commit_sha="auto",
        trial_root_dir=tmp_path,
        worker_fn_override=worker,
        tokenizer=tok,
        model_context_window_tokens=ctx_win,
    )
    assert tr["diagnostic_resulting_state"] == "suspected_cause"
    assert len(evs) == 2
    assert evs[0]["skill_id"] == "trace-defect" and evs[0]["injected"] is True
    assert evs[1]["skill_id"] == "repair-with-test"
    assert evs[1]["skill_version"] == "0.2.0"
    assert evs[1]["eligible"] is False
    assert evs[1]["injected"] is False
    assert evs[1]["omitted"] is True
    assert evs[1]["skill_sha256"] == "0db9fc46e70d0da51d552de9f1b1cbb09557a02c0489f82df37b213ba13aa4fb"


