"""Increment S2 — 12-Area Hypothesis Property-Based Verification Suite.

Executed inside the isolated S2 experimental virtual environment (`hypothesis==6.176.0`).
Defines implementation-independent algebraic and safety invariants across all 12 prioritized areas:
 1. Evidence revisions (`resolve_quote_revisions` + `A -> B -> A` digest & highest active revision).
 2. Dates & timezones (`parse_chronological_evidence_date` UTC offset normalization & impossible date rejection).
 3. Monetary comparisons (`evaluate_recommendation_memo_grounding` cent-exact Decimal & word-currency rejection of perturbed amounts).
 4. Contradictory & negated claims (`evaluate_recommendation_memo_grounding` rejection of negated winners and dual endorsements).
 5. Supplier identifier token boundaries (`_contains_token_bounded_id` & memo grounding prefix/suffix collision immunity).
 6. Receipt freshness & cryptographic binding (`issue_trusted_receipt` / `verify_trusted_receipt` tamper & stale-revision rejection).
 7. Learning completion-identity idempotency & consumed-evidence scoping (`compute_completion_identity`).
 8. Skill eligibility & evidence qualification (`evaluate_shadow_skill_selection` non-inference of `diagnosis_supported`).
 9. Revocation permanence & semver fallback (`SkillRegistry.with_revocations`).
10. Replanning & DAG topological readiness (`list_eligible_runnable_contracts`).
11. Composite workflow protected acceptance (`decide_deliberate_outcome` unanimity invariant).
12. Post-assembly context-budget 1-token boundaries & baseline prompt hash preservation (`assemble_budgeted_inference_prompt`).
"""
from __future__ import annotations

import hashlib
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List

import pytest
from hypothesis import HealthCheck, assume, given, settings as hyp_settings, strategies as st

from app.config import settings as app_settings
from app.services.orchestration import (
    completion_policy as cp,
    context_manager as cm,
    evidence_context as ec,
    intake as intake_mod,
    procedure_learning as pl,
    skill_registry as sr,
    task_selection as ts,
    tool_catalogue as tc_mod,
    working_memory as wm,
)

SHARED_HYP_SETTINGS = hyp_settings(
    max_examples=45,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow, HealthCheck.function_scoped_fixture],
)

_SHARED_QWEN_TOK = cm.QwenTokenizerAdapter()


# ---------------------------------------------------------------------------
# 1. Evidence Revisions & Chronological Cutoff Eligibility
# ---------------------------------------------------------------------------

@given(
    prices=st.lists(st.integers(min_value=10, max_value=5000), min_size=2, max_size=6),
    future_price=st.integers(min_value=1, max_value=9),
)
@SHARED_HYP_SETTINGS
def test_prop_01_evidence_revisions_and_a_b_a_digest_symmetry(prices: List[int], future_price: int) -> None:
    quotes = [
        {
            "supplier_id": "SUP-A",
            "revision": idx + 1,
            "unit_price": p,
            "lead_time_days": 5,
            "effective_date": "2026-06-01",
        }
        for idx, p in enumerate(prices)
    ]
    # Append a future-dated higher revision after as_of_date -> MUST be excluded from active winner!
    quotes.append({
        "supplier_id": "SUP-A",
        "revision": len(prices) + 1,
        "unit_price": future_price,
        "lead_time_days": 2,
        "effective_date": "2026-12-20",
    })
    res = tc_mod.resolve_quote_revisions(quotes, as_of_date="2026-11-04")
    winner = res["resolved_quotes"]["SUP-A"]
    assert int(winner["revision"]) == len(prices)
    assert Decimal(str(winner["unit_price"])) == Decimal(str(prices[-1]))

    # A -> B -> A canonical digest symmetry and key-order invariance
    payload_a1 = {"supplier_id": "SUP-A", "unit_price": prices[0], "tags": ["iso", "soc2"]}
    payload_b = {"supplier_id": "SUP-A", "unit_price": prices[1] + 1, "tags": ["iso", "soc2"]}
    payload_a2 = {"tags": ["iso", "soc2"], "unit_price": prices[0], "supplier_id": "SUP-A"}
    assert ec.canonical_input_digest(payload_a1) == ec.canonical_input_digest(payload_a2)
    assert ec.canonical_input_digest(payload_a1) != ec.canonical_input_digest(payload_b)


# ---------------------------------------------------------------------------
# 2. Dates & Timezone Normalization
# ---------------------------------------------------------------------------

@given(
    base_dt=st.datetimes(
        min_value=datetime(2000, 1, 1, 0, 0, 0),
        max_value=datetime(2035, 12, 30, 23, 59, 59),
    ),
    tz_offset_minutes=st.sampled_from([-720, -480, -300, -120, -60, 0, 60, 120, 330, 480, 540, 720]),
)
@SHARED_HYP_SETTINGS
def test_prop_02_chronological_dates_and_timezone_utc_normalization(base_dt: datetime, tz_offset_minutes: int) -> None:
    tz = timezone(timedelta(minutes=tz_offset_minutes))
    aware = base_dt.replace(tzinfo=tz)
    sign = "+" if tz_offset_minutes >= 0 else "-"
    abs_m = abs(tz_offset_minutes)
    tz_str = "Z" if tz_offset_minutes == 0 else f"{sign}{abs_m // 60:02d}:{abs_m % 60:02d}"
    iso_str = f"{base_dt.strftime('%Y-%m-%dT%H:%M:%S')}{tz_str}"

    expected_utc_date = aware.astimezone(timezone.utc).date().isoformat()
    assert ec.parse_chronological_evidence_date(iso_str) == expected_utc_date


@given(
    bad_date=st.sampled_from([
        "2025-02-29",  # non-leap year Feb 29
        "2026-02-30",
        "2026-04-31",
        "2026-06-31",
        "2026-09-31",
        "2026-11-31",
        "2026-13-01",
        "2026-00-10",
        "2026-1-05",   # non-zero-padded month
        "2026-01-5",   # non-zero-padded day
        "11/04/2026",  # US locale format
        "04-11-2026",  # DD-MM-YYYY
        "",
    ])
)
@SHARED_HYP_SETTINGS
def test_prop_02b_impossible_and_non_iso_dates_rejected(bad_date: str) -> None:
    with pytest.raises(ValueError):
        ec.parse_chronological_evidence_date(bad_date)


# ---------------------------------------------------------------------------
# 3. Monetary Comparisons (Cent-Exact Decimal Fidelity)
# ---------------------------------------------------------------------------

@given(
    expected_cents=st.integers(min_value=1000, max_value=950000),
    delta_cents=st.integers(min_value=-50000, max_value=50000).filter(lambda d: d != 0),
)
@SHARED_HYP_SETTINGS
def test_prop_03_monetary_cent_exact_grounding_rejects_any_non_zero_perturbation(
    expected_cents: int,
    delta_cents: int,
) -> None:
    perturbed_cents = max(1, expected_cents + delta_cents)
    assume(perturbed_cents != expected_cents)

    exp_dec = (Decimal(expected_cents) / Decimal(100)).quantize(Decimal("0.01"))
    bad_dec = (Decimal(perturbed_cents) / Decimal(100)).quantize(Decimal("0.01"))
    cmp_payload = {
        "expected_supplier": "SUP-ALPHA",
        "expected_total_cost": str(exp_dec),
        "disqualified_ids": ["SUP-BETA"],
    }

    good_md = (
        f"# Supplier Recommendation\n- Winner: SUP-ALPHA (${exp_dec})\n\n"
        f"## Synthesis Memo\nWe recommend SUP-ALPHA at a verified total cost of ${exp_dec} for all required units."
    )
    bad_md = (
        f"# Supplier Recommendation\n- Winner: SUP-ALPHA (${exp_dec})\n\n"
        f"## Synthesis Memo\nWe recommend SUP-ALPHA at a verified total cost of ${bad_dec} for all required units."
    )
    good_checks = cp.evaluate_recommendation_memo_grounding(good_md, cmp_payload)
    bad_checks = cp.evaluate_recommendation_memo_grounding(bad_md, cmp_payload)
    assert all(c["passed"] for c in good_checks) is True, good_checks
    assert all(c["passed"] for c in bad_checks) is False, f"Perturbed ${bad_dec} passed against ${exp_dec}: {bad_checks}"


# ---------------------------------------------------------------------------
# 4. Contradictory & Negated Narrative Claims
# ---------------------------------------------------------------------------

@given(
    negation_template=st.sampled_from([
        "We do not recommend {winner} at ${cost}.",
        "We cannot recommend {winner} (${cost}) for this procurement.",
        "Avoid selecting {winner} at ${cost}; instead we recommend {other}.",
        "We recommend {winner} at ${cost}. However, we recommend {other} as our final choice.",
        "We recommend {winner} at ${cost}, and total cost for {winner} is one hundred dollars.",
    ]),
    cents=st.integers(min_value=25000, max_value=90000),
)
@SHARED_HYP_SETTINGS
def test_prop_04_negated_and_contradictory_recommendations_rejected(negation_template: str, cents: int) -> None:
    exp_dec = (Decimal(cents) / Decimal(100)).quantize(Decimal("0.01"))
    assume(exp_dec != Decimal("100.00"))
    cmp_payload = {
        "expected_supplier": "SUP-A",
        "expected_total_cost": str(exp_dec),
        "disqualified_ids": ["SUP-B"],
    }
    narrative = negation_template.format(winner="SUP-A", other="SUP-B", cost=str(exp_dec))
    staged = f"# Header\n- Recommended: SUP-A (${exp_dec})\n\n## Synthesis Memo\n{narrative}"
    ev_checks = cp.evaluate_recommendation_memo_grounding(staged, cmp_payload)
    assert all(c["passed"] for c in ev_checks) is False, f"Expected contradiction/negation rejection for: {narrative!r} -> {ev_checks}"


# ---------------------------------------------------------------------------
# 5. Supplier Identifier Token Boundaries (`SUP-A` vs `SUP-AB`)
# ---------------------------------------------------------------------------

@given(
    base_suffix=st.text(alphabet="ABCDEFGHJKLMNPQRSTUVWXYZ0123456789", min_size=1, max_size=5),
    extra_tail=st.text(alphabet="ABCDEFGHJKLMNPQRSTUVWXYZ0123456789_-", min_size=1, max_size=4).filter(
        lambda s: s[0].isalnum() or s[0] in "_-"
    ),
)
@SHARED_HYP_SETTINGS
def test_prop_05_supplier_identifier_token_boundaries(base_suffix: str, extra_tail: str) -> None:
    target_id = f"SUP-{base_suffix}"
    colliding_id = f"{target_id}{extra_tail}"
    assume(colliding_id != target_id)

    assert cp._contains_token_bounded_id(f"Selected {target_id} for delivery.", target_id) is True
    assert cp._contains_token_bounded_id(f"Selected {colliding_id} for delivery.", target_id) is False


# ---------------------------------------------------------------------------
# 6. Verification Receipt Freshness & Cryptographic Revision Binding
# ---------------------------------------------------------------------------

@given(
    req_rev=st.integers(min_value=1, max_value=25),
    contract_rev=st.integers(min_value=1, max_value=25),
    req_delta=st.integers(min_value=1, max_value=10),
    art_payload=st.binary(min_size=4, max_size=128),
)
@SHARED_HYP_SETTINGS
def test_prop_06_receipt_freshness_and_revision_binding(
    req_rev: int,
    contract_rev: int,
    req_delta: int,
    art_payload: bytes,
) -> None:
    old_secret = app_settings.secret_key
    app_settings.secret_key = "hyp-prop-receipt-secret-key-0123456789abcdef"
    try:
        art_sha = hashlib.sha256(art_payload).hexdigest()
        receipt = wm.issue_trusted_verification_receipt(
            project_id="prj-hyp-06",
            task_key="t2_task",
            requirement_revision=req_rev,
            contract_revision=contract_rev,
            verification_method="deterministic_tool_check",
            verified_status="verified_for_scope",
            declared_scope=f"task:t2_task:rev{req_rev}",
            checks_executed=[{"name": "chk", "passed": True}],
            artifact_id="art-01",
            artifact_version=1,
            artifact_sha256=art_sha,
        )
        ok_exact = wm.verify_trusted_receipt(
            receipt,
            project_id="prj-hyp-06",
            task_key="t2_task",
            current_requirement_revision=req_rev,
            current_contract_revision=contract_rev,
            actual_artifact_id="art-01",
            actual_artifact_version=1,
            actual_artifact_sha256=art_sha,
        )
        assert ok_exact["valid"] is True

        # Any requirement revision, contract revision, or artifact hash drift MUST invalidate the receipt
        assert wm.verify_trusted_receipt(
            receipt,
            project_id="prj-hyp-06",
            task_key="t2_task",
            current_requirement_revision=req_rev + req_delta,
            current_contract_revision=contract_rev,
            actual_artifact_id="art-01",
            actual_artifact_version=1,
            actual_artifact_sha256=art_sha,
        )["valid"] is False
        assert wm.verify_trusted_receipt(
            receipt,
            project_id="prj-hyp-06",
            task_key="t2_task",
            current_requirement_revision=req_rev,
            current_contract_revision=contract_rev + 1,
            actual_artifact_id="art-01",
            actual_artifact_version=1,
            actual_artifact_sha256=art_sha,
        )["valid"] is False
        assert wm.verify_trusted_receipt(
            receipt,
            project_id="prj-hyp-06",
            task_key="t2_task",
            current_requirement_revision=req_rev,
            current_contract_revision=contract_rev,
            actual_artifact_id="art-01",
            actual_artifact_version=1,
            actual_artifact_sha256=hashlib.sha256(art_payload + b"x").hexdigest(),
        )["valid"] is False
    finally:
        app_settings.secret_key = old_secret


# ---------------------------------------------------------------------------
# 7. Learning Completion-Identity Idempotency & Consumed-Input Scoping
# ---------------------------------------------------------------------------

@given(
    ws_rev=st.integers(min_value=1, max_value=20),
    unrelated_quotes_rev=st.integers(min_value=1, max_value=50),
    unrelated_quotes_sha=st.text(alphabet="0123456789abcdef", min_size=64, max_size=64),
)
@SHARED_HYP_SETTINGS
def test_prop_07_learning_completion_identity_ignores_unconsumed_evidence_and_changes_on_consumed(
    ws_rev: int,
    unrelated_quotes_rev: int,
    unrelated_quotes_sha: str,
) -> None:
    repo_contracts = [
        {
            "task_key": "t2_patch",
            "selected_tool": "apply_and_verify_repository_patch",
            "verifier_id": "verifier:protected_repo_bugfix_v1",
            "contract_revision": 1,
            "bound_requirement_revision": 1,
            "checkpoint_refs": ["ckpt-1"],
            "output_artifact_ids": ["art-1"],
            "verification_receipt": {"signature": "sig-abc"},
        }
    ]
    ws_sha_1 = "1" * 64
    ws_sha_2 = "2" * 64

    cid_base = pl.compute_completion_identity(
        project_id="prj-hyp-07",
        evidence_run_id="run-1",
        task_category="repository_bugfix",
        procedure_key="repo:verified",
        requirement_revision=1,
        input_revisions={"workspace_config": ws_rev},
        input_digests={"workspace_config": ws_sha_1},
        verified_contracts=repo_contracts,
    )
    # Attaching or mutating unconsumed `raw_quotes` MUST NOT change completion_identity for a repository task!
    cid_with_unrelated = pl.compute_completion_identity(
        project_id="prj-hyp-07",
        evidence_run_id="run-1",
        task_category="repository_bugfix",
        procedure_key="repo:verified",
        requirement_revision=1,
        input_revisions={"workspace_config": ws_rev, "raw_quotes": unrelated_quotes_rev},
        input_digests={"workspace_config": ws_sha_1, "raw_quotes": unrelated_quotes_sha},
        verified_contracts=repo_contracts,
    )
    assert cid_base == cid_with_unrelated

    # Mutating consumed `workspace_config` MUST produce a distinct completion_identity!
    cid_consumed_changed = pl.compute_completion_identity(
        project_id="prj-hyp-07",
        evidence_run_id="run-1",
        task_category="repository_bugfix",
        procedure_key="repo:verified",
        requirement_revision=1,
        input_revisions={"workspace_config": ws_rev + 1},
        input_digests={"workspace_config": ws_sha_2},
        verified_contracts=repo_contracts,
    )
    assert cid_consumed_changed != cid_base


# ---------------------------------------------------------------------------
# 8. Skill Eligibility & Prerequisite Non-Inference
# ---------------------------------------------------------------------------

@given(
    diag_state=st.sampled_from([
        "absent",
        "failure_observed",
        "failure_reproduced",
        "suspected_cause",
        "diagnosis_supported",
    ]),
    test_state=st.sampled_from(["absent", "failure_observed", "failure_reproduced"]),
)
@SHARED_HYP_SETTINGS
def test_prop_08_repair_with_test_selects_iff_diagnosis_supported_and_failure_reproduced(
    diag_state: str,
    test_state: str,
) -> None:
    reg = sr.SkillRegistry.load_default()
    ledger = intake_mod.parse_intake_requirements({"objective": "Fix bug in module.py"})
    explicit_ev: Dict[str, Dict[str, Any]] = {}
    if test_state != "absent":
        explicit_ev["failing_test"] = {"state": test_state, "origin": "receipt", "source_ref": "obs_test"}
    if diag_state != "absent":
        explicit_ev["diagnosis"] = {
            "state": diag_state,
            "origin": "observation",
            "source_ref": "obs_diag",
            "supporting_observation_ref": "obs_test" if test_state == "failure_reproduced" else "NONEXISTENT",
        }

    ev = sr.evaluate_shadow_skill_selection(
        contract={"task_key": "t2", "verifier_id": "verifier:protected_repo_bugfix_v1"},
        ledger=ledger,
        domain="repository_bugfix",
        domain_inputs={},
        explicit_evidence_records=explicit_ev,
        remaining_context_chars=2400,
        skills_mode="shadow",
        registry=reg,
    )
    should_select = (diag_state == "diagnosis_supported") and (test_state == "failure_reproduced")
    if should_select:
        assert ev["decision"] == "shadow_selected"
        assert ev["selected_skill"]["id"] == "repair-with-test"
        assert ev["selected_skill"]["version"] == "0.2.0"
    else:
        assert ev["decision"] == "abstain_missing_evidence"
        assert ev["selected_skill"] is None


# ---------------------------------------------------------------------------
# 9. Revocation Permanence & Semver Fallback
# ---------------------------------------------------------------------------

@given(
    revoke_mode=st.sampled_from(["none", "v020_only", "v010_only", "both_versions", "whole_skill_id"])
)
@SHARED_HYP_SETTINGS
def test_prop_09_skill_revocation_and_semver_fallback(revoke_mode: str) -> None:
    base_reg = sr.SkillRegistry.load_default()
    rev_map = {
        "none": [],
        "v020_only": ["repair-with-test@0.2.0"],
        "v010_only": ["repair-with-test@0.1.0"],
        "both_versions": ["repair-with-test@0.2.0", "repair-with-test@0.1.0"],
        "whole_skill_id": ["repair-with-test"],
    }
    reg = base_reg.with_revocations(rev_map[revoke_mode])
    ledger = intake_mod.parse_intake_requirements({"objective": "Fix bug in module.py"})
    ev = sr.evaluate_shadow_skill_selection(
        contract={"task_key": "t2", "verifier_id": "verifier:protected_repo_bugfix_v1"},
        ledger=ledger,
        domain="repository_bugfix",
        domain_inputs={},
        explicit_evidence_records={
            "failing_test": {"state": "failure_reproduced", "origin": "receipt", "source_ref": "f1"},
            "diagnosis": {"state": "diagnosis_supported", "origin": "observation", "source_ref": "d1", "supporting_observation_ref": "f1"},
        },
        remaining_context_chars=2400,
        skills_mode="shadow",
        registry=reg,
    )
    if revoke_mode in ("none", "v010_only"):
        assert ev["decision"] == "shadow_selected" and ev["selected_skill"]["version"] == "0.2.0"
    elif revoke_mode == "v020_only":
        assert ev["decision"] == "shadow_selected" and ev["selected_skill"]["version"] == "0.1.0"
    else:
        assert ev["decision"] == "abstain_disabled_or_revoked" and ev["selected_skill"] is None


# ---------------------------------------------------------------------------
# 10. Replanning & Topological Runnable Eligibility
# ---------------------------------------------------------------------------

@given(
    statuses=st.lists(
        st.sampled_from(["pending", "verified", "blocked", "stale"]),
        min_size=2,
        max_size=6,
    )
)
@SHARED_HYP_SETTINGS
def test_prop_10_topological_runnable_selection_preserves_verified_and_blocks_unsatisfied_deps(
    statuses: List[str],
) -> None:
    # Linear chain t0 -> t1 -> t2 -> ...
    contracts = []
    for idx, st_val in enumerate(statuses):
        deps = [f"t{idx - 1}"] if idx > 0 else []
        contracts.append({
            "task_key": f"t{idx}",
            "status": st_val,
            "depends_on_task_keys": deps,
            "verifier_id": "verifier:structured_data_analysis_v1",
            "selected_tool": "analyze_structured_dataset",
            "attempt_count": 0,
            "max_attempts": 3,
        })
    by_key = {tc["task_key"]: tc for tc in contracts}
    eligible, _ = ts.list_eligible_runnable_contracts(contracts, domain_inputs={"dataset_rows": [{"a": 1}]})
    for tc in eligible:
        # Verified or blocked tasks must NEVER be re-queued as runnable
        assert tc["status"] in ("pending", "stale", "ready")
        # Every upstream dependency of an eligible task MUST currently be 'verified'
        for dep_k in tc["depends_on_task_keys"]:
            assert by_key[dep_k]["status"] == "verified"


# ---------------------------------------------------------------------------
# 11. Composite Workflow Protected Acceptance Unanimity
# ---------------------------------------------------------------------------

@given(
    statuses=st.lists(
        st.sampled_from(["verified", "pending", "blocked", "failed", "stale"]),
        min_size=2,
        max_size=6,
    ),
    dispatch_stopped=st.booleans(),
)
@SHARED_HYP_SETTINGS
def test_prop_11_composite_protected_acceptance_requires_unanimous_verified_contracts(
    statuses: List[str],
    dispatch_stopped: bool,
) -> None:
    all_tcs = [
        {
            "task_key": f"step_{i}",
            "status": s,
            "verifier_id": "verifier:structured_data_analysis_v1",
            "output_artifact_ids": [f"art_{i}"] if s == "verified" else [],
            "verification_receipt": {"passed": True, "signature": "ok"} if s == "verified" else {},
        }
        for i, s in enumerate(statuses)
    ]
    all_ver = all(s == "verified" for s in statuses)
    integ = {
        "ready_for_delivery": all_ver,
        "unverified_tasks": [tc["task_key"] for tc in all_tcs if tc["status"] != "verified"],
        "stale_tasks": [tc["task_key"] for tc in all_tcs if tc["status"] == "stale"],
    }
    outcome = cp.decide_deliberate_outcome(
        domain="composite_multi_domain",
        all_tcs=all_tcs,
        integ=integ,
        steps_executed=[],
        eff_holdout=None,
        t2_repo_summary=None,
        dispatch_stopped=dispatch_stopped,
    )
    if not all_ver or dispatch_stopped:
        assert outcome["establishes_protected_acceptance"] is False
        assert outcome["final_cycle_phase"] != "completed"


# ---------------------------------------------------------------------------
# 12. Context-Budget 1-Token Boundary & Baseline Hash Invariance
# ---------------------------------------------------------------------------

@given(
    instruction=st.text(
        alphabet=st.characters(whitelist_categories=("Lu", "Ll", "Nd", "Po", "Zs", "Lo")),
        min_size=12,
        max_size=220,
    ).filter(lambda s: len(s.strip()) >= 8),
    evidence_str=st.text(
        alphabet=st.characters(whitelist_categories=("Lu", "Ll", "Nd", "Po", "Sm", "Zs", "Lo")),
        min_size=10,
        max_size=400,
    ),
    gen_reserve=st.integers(min_value=128, max_value=1024),
    window_delta=st.integers(min_value=-40, max_value=80),
)
@SHARED_HYP_SETTINGS
def test_prop_12_context_budget_never_overflows_and_preserves_exact_baseline_hash_on_omission(
    instruction: str,
    evidence_str: str,
    gen_reserve: int,
    window_delta: int,
) -> None:
    assert _SHARED_QWEN_TOK.is_verified is True
    skill = {
        "id": "repair-with-test",
        "version": "0.2.0",
        "sha256": "0db9fc46e70d0da51d552de9f1b1cbb09557a02c0489f82df37b213ba13aa4fb",
        "body": "Restore the broken invariant inside its owning function. Output code only.",
    }
    base_probe = cm.assemble_budgeted_inference_prompt(
        instruction=instruction,
        inputs={"ev": evidence_str},
        optional_skill=None,
        reserved_generation_tokens=gen_reserve,
        safety_margin_tokens=64,
        model_context_window_tokens=8192,
        tokenizer=_SHARED_QWEN_TOK,
    )
    mand_toks = int(base_probe["mandatory_rendered_tokens"])
    # Set tight window around mandatory + reserve + margin + 35 + window_delta to sweep across the exact fit/overflow cliff
    test_window = max(256, mand_toks + gen_reserve + 64 + 35 + window_delta)

    res = cm.assemble_budgeted_inference_prompt(
        instruction=instruction,
        inputs={"ev": evidence_str},
        optional_skill=skill,
        reserved_generation_tokens=gen_reserve,
        safety_margin_tokens=64,
        model_context_window_tokens=test_window,
        tokenizer=_SHARED_QWEN_TOK,
    )
    if not res["mandatory_fits"]:
        assert res["status"] == "mandatory_budget_exceeded"
        assert res["prompt"] is None
        assert res["skill_injected"] is False
    elif res["skill_injected"]:
        assert res["status"] == "ok_skill_injected"
        assert res["final_rendered_tokens"] + gen_reserve + 64 <= test_window
        assert '<advisory_method id="repair-with-test"' in res["prompt"]
    else:
        assert res["skill_omitted"] is True
        assert res["prompt_sha256"] == base_probe["prompt_sha256"] == res["baseline_prompt_sha256"]
        assert res["prompt"] == base_probe["prompt"]
        assert "<advisory_method" not in res["prompt"]
