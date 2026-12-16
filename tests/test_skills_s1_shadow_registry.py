"""Increment S1 — Shadow Skills Registry, Evidence Qualification, Parity & S2 Ruff Prep Suite.

Covers all Workstream B requirements:
1. Exact 28-check standalone prototype parity against packaged immutable `v0.1.0` `SKILL.md` cards.
2. Bounded registry validation, 13-capability dictionary, `off`/`shadow`-only mode guard, zero authority.
3. 30-case S0 shadow-routing evaluation (`18` positive + `12` abstention traps, including keyword-collision immunity).
4. Strict 6-state defect evidence lifecycle (`failure_observed`, `failure_reproduced`, `suspected_cause`,
   `diagnosis_supported`, `repair_proposed`, `repair_independently_verified`) — refusing to infer
   `diagnosis_supported` from `failure_reproduced`.
5. All 13 edge & interaction cases: multiple applicable skills, ambiguous capability/stage matches,
   renamed task keys, composite workflows, evidence replacement, stale evidence, missing diagnosis,
   incorrectly inferred evidence, revocation during active execution, registry version changes,
   context exhaustion, procedure-learning isolation, and interrupted/resumed projects.
6. Strict 9-dimension `off` vs `shadow` execution parity (prompt SHA-256s, model selection, tool calls,
   task ordering, contract decisions, verification results, artifact SHA-256s, completion status,
   learning records).
7. S2 preparation: production-inactive check-only diff-aware `Ruff` diagnostic comparison across shifted lines,
   enclosing AST scopes, normalized messages, source expressions, unsupported file types, missing executables,
   timeouts, and partial JSON output.
8. Expanded `C0`–`C4` benchmark harness and 30-task held-out catalog isolated from ordinary procedural learning.
"""
from __future__ import annotations

import copy
import hashlib
import json
import subprocess
import uuid
from pathlib import Path
from typing import Any, Dict, List, Tuple

import pytest

from app.config import settings
from app.database import db_transaction, get_db_connection, init_db
from app.services.orchestration import (
    deliberate_loop as dl,
    engine,
    intake as intake_mod,
    procedure_learning as pl,
    ruff_check_adapter as rca,
    skill_evidence as se,
    skill_registry as sr,
    skills_eval_harness as seh,
    working_memory as wm,
)
from app.services.orchestration.common import jdump, now_iso


@pytest.fixture()
def isolated_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    data_dir = tmp_path / "qc_skills_s1_data"
    data_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("QC_DATA_DIR", str(data_dir))
    monkeypatch.setenv("QC_ALLOWED_WORKSPACE_ROOTS", str(tmp_path))
    monkeypatch.setenv("QC_VERIFIER_HOLDOUT_ROOTS", str(tmp_path))
    monkeypatch.delenv("QC_SKILLS_MODE", raising=False)
    monkeypatch.delenv("QC_REVOKED_SKILLS", raising=False)
    monkeypatch.setattr(settings, "data_dir", data_dir)
    monkeypatch.setattr(settings, "secret_key", "test-skills-s1-secret-key-0123456789abcdef")
    init_db()
    wm.GLOBAL_WORKING_SET_CACHE = wm.WorkingSetCache()
    return data_dir


def _new_project(objective: str, constraints: List[str] | None = None) -> Tuple[str, str]:
    intake_payload: Dict[str, Any] = {"objective": objective}
    if constraints:
        intake_payload["constraints"] = constraints
    created = engine.create_project_with_run(
        name=f"{objective[:38]} [{uuid.uuid4().hex[:6]}]",
        actor="admin",
        intake={
            "objective": objective,
            "constraints": "\n".join(constraints or []),
        },
        autonomy_level=2,
    )
    pid = created["project"]["id"]
    rid = created["run"]["id"]
    ledger = intake_mod.parse_intake_requirements(intake_payload)
    intake_mod.persist_requirement_ledger(pid, ledger, run_id=rid, actor="admin")
    return pid, rid


def _make_disposable_repo(base_dir: Path) -> Tuple[Path, Path]:
    ws = base_dir / f"repo_{uuid.uuid4().hex[:6]}"
    pkg = ws / "calc_mod"
    tests_dir = ws / "tests"
    pkg.mkdir(parents=True, exist_ok=True)
    tests_dir.mkdir(parents=True, exist_ok=True)
    (pkg / "__init__.py").write_text("from .core import add_tax\n", encoding="utf-8")
    (pkg / "core.py").write_text(
        "def add_tax(cents: int, rate_pct: int) -> int:\n"
        "    return int(cents) - (int(cents) * int(rate_pct)) // 100\n",
        encoding="utf-8",
    )
    (tests_dir / "test_core_public.py").write_text(
        "import unittest\n"
        "from calc_mod.core import add_tax\n\n"
        "class TestCore(unittest.TestCase):\n"
        "    def test_add_tax(self):\n"
        "        self.assertEqual(add_tax(1000, 10), 1100)\n",
        encoding="utf-8",
    )
    hold = base_dir / f"holdout_{uuid.uuid4().hex[:6]}"
    hold.mkdir(parents=True, exist_ok=True)
    cases = [
        {
            "id": "holdout_case_1",
            "requirement_id": "req_add_tax",
            "input": {"module": "calc_mod.core", "function": "add_tax", "args": [2000, 5], "kwargs": {}},
            "expected": 2100,
        },
    ]
    (hold / "holdout_cases.json").write_text(
        json.dumps({"schema": "qc.json_io_cases.v1", "cases": cases}, indent=2),
        encoding="utf-8",
    )
    return ws, hold


# ---------------------------------------------------------------------------
# 1. Immutable v0.1.0 Cards, 28 Prototype Checks & Capability Registry
# ---------------------------------------------------------------------------

EXPECTED_V010_CARD_SPECS: Dict[str, Tuple[int, int, str]] = {
    "trace-defect": (468, 358, "8593052f3d7e5582d38ea33fb3cea5e53c05f5a6c0b0bfa4917689c9c00164fa"),
    "repair-with-test": (439, 334, "891c094807c619f3ea4bafd0dfad3434eca540e2ef589215aa528078ba9b5842"),
    "review-interface": (493, 384, "f658b3cfee9c58a79f95bf911e1a19600c587058d67848befe4f4c8c4bc3a80d"),
    "test-interaction": (420, 320, "945890e0bf7ca24afe6f0c95116627e0b0611ca1f8e05829d4b542585b41138d"),
    "compare-constraints": (486, 379, "9a99100933d407fb9f3af75e9580bacafc86b30ec568bb038c388ce7b387e302"),
    "challenge-claims": (510, 401, "465b1427fa79908c0da27ec5e7293a86842bb69e3362db63ee69819f64d2efc7"),
}


def test_s1_immutable_v010_cards_and_13_capabilities() -> None:
    reg = sr.SkillRegistry.load_default()
    val = reg.validate_all_cards()
    assert val["valid"] is True, val["errors"]
    assert val["verified_card_count"] == 7

    expected_caps = {
        "systematic_debugging",
        "failure_reproduction",
        "root_cause_analysis",
        "patch_generation",
        "design_critique",
        "accessibility_review",
        "interaction_testing",
        "constraint_evaluation",
        "evidence_evaluation",
        "contradiction_detection",
        "source_grounding",
        "mathematical_verification",
        "alternative_strategy_generation",
    }
    assert expected_caps.issubset(set(reg.capabilities.keys()))

    v010_by_id = {e["id"]: e for e in reg.entries if e["version"] == "0.1.0"}
    assert set(v010_by_id.keys()) == set(EXPECTED_V010_CARD_SPECS.keys())
    for sid, (exp_bytes, exp_body, exp_sha) in EXPECTED_V010_CARD_SPECS.items():
        entry = v010_by_id[sid]
        assert entry["version"] == "0.1.0"
        assert entry["immutable_baseline"] is True
        assert entry["authority"] == []
        assert entry["license"] == "LicenseRef-QwenCollective-FirstParty"
        parsed, err = reg.load_verified_card(entry)
        assert err is None and parsed is not None
        assert parsed["total_bytes"] == exp_bytes
        assert parsed["body_chars"] == exp_body
        assert parsed["sha256"] == exp_sha

    v020_repair = next(e for e in reg.entries if e["id"] == "repair-with-test" and e["version"] == "0.2.0")
    assert v020_repair["immutable_baseline"] is False
    assert v020_repair["authority"] == []
    parsed_020, err_020 = reg.load_verified_card(v020_repair)
    assert err_020 is None and parsed_020 is not None
    assert parsed_020["total_bytes"] == 545
    assert parsed_020["body_chars"] == 422
    assert parsed_020["sha256"] == "0db9fc46e70d0da51d552de9f1b1cbb09557a02c0489f82df37b213ba13aa4fb"


def test_s1_reproduce_all_28_standalone_prototype_checks() -> None:
    reg = sr.SkillRegistry.load_default()
    prototype_cases: List[Dict[str, Any]] = []
    specs = [
        ("repository_bugfix", "diagnose", ["failure", "repository_map"], "trace-defect"),
        ("repository_bugfix", "patch", ["diagnosis", "failing_test"], "repair-with-test"),
        ("web_app_verification", "design_review", ["task", "rendered_view"], "review-interface"),
        ("web_app_verification", "test_plan", ["task", "interaction_spec"], "test-interaction"),
        ("supplier_option_evaluation", "compare", ["quotes", "requirements", "as_of_date"], "compare-constraints"),
        ("research_synthesis", "review", ["claims", "sources"], "challenge-claims"),
    ]
    for contract, stage, ev_list, sid in specs:
        prototype_cases.extend([
            {"contract": contract, "stage": stage, "evidence": ev_list, "remaining_chars": 900, "expect": sid},
            {"contract": contract, "stage": stage, "evidence": ev_list[:-1], "remaining_chars": 900, "expect": "missing_evidence"},
            {"contract": contract, "stage": stage, "evidence": ev_list, "remaining_chars": 120, "expect": "budget"},
            {"contract": contract, "stage": stage, "evidence": ev_list, "remaining_chars": 900, "revoked": [sid], "expect": "disabled"},
        ])
    prototype_cases.append({"contract": "unknown", "stage": "diagnose", "evidence": ["failure"], "remaining_chars": 900, "expect": "abstain"})
    prototype_cases.append({"contract": "repository_bugfix", "stage": "deploy", "evidence": ["failure", "repository_map"], "remaining_chars": 900, "expect": "abstain"})

    assert len(prototype_cases) == 26
    for c in prototype_cases:
        card, status = sr.select_prototype_card(c, reg)
        actual = card["id"] if card else status
        assert actual == c["expect"], f"Failed case {c}: got {actual}"
        if card:
            assert card["authority"] == []

    # Check #27: duplicate entry triggers abstain
    entries_list = list(reg.entries)
    assert sr.select_prototype_card(prototype_cases[0], entries_list + [entries_list[0]]) == (None, "abstain")

    # Check #28: tampered digest triggers digest_mismatch
    tampered = [{**entries_list[0], "sha256": "0" * 64}, *entries_list[1:]]
    assert sr.select_prototype_card(prototype_cases[0], tampered) == (None, "digest_mismatch")


def test_s1_mode_guard_and_security_rejections(tmp_path: Path) -> None:
    assert sr.normalize_s1_skills_mode(None) == "off"
    assert sr.normalize_s1_skills_mode("off") == "off"
    assert sr.normalize_s1_skills_mode("SHADOW") == "shadow"
    for forbidden_mode in ("active", "inject", "live", "auto", "unknown"):
        with pytest.raises(ValueError, match="Increment S1 supports only"):
            sr.normalize_s1_skills_mode(forbidden_mode)

    # Non-empty authority in manifest is rejected at load time
    base_manifest = json.loads(sr.DEFAULT_MANIFEST_PATH.read_text(encoding="utf-8"))
    bad_auth = copy.deepcopy(base_manifest)
    bad_auth["skills"][0]["authority"] = ["write_workspace"]
    with pytest.raises(ValueError, match="non-empty execution authority"):
        sr.SkillRegistry.from_dicts(manifest_obj=bad_auth)

    # Path traversal outside cards/ is rejected
    bad_path_manifest = copy.deepcopy(base_manifest)
    bad_path_manifest["skills"][0]["relative_path"] = "../manifest.json"
    reg_bad_path = sr.SkillRegistry.from_dicts(manifest_obj=bad_path_manifest)
    parsed, err = reg_bad_path.load_verified_card(reg_bad_path.entries[0])
    assert parsed is None and err == "invalid_path"

    # >1,200-char body or CRLF card is rejected
    cards_dir = tmp_path / "cards" / "oversized-skill"
    cards_dir.mkdir(parents=True)
    oversized_bytes = (
        "---\nname: oversized-skill\ndescription: Oversized card test.\n---\n\n" + ("A" * 1250) + "\n"
    ).encode("utf-8")
    (cards_dir / "SKILL.md").write_bytes(oversized_bytes)
    over_manifest = {
        "schema": "qc.skills_manifest.v1",
        "manifest_version": "1.0.0",
        "skills": [{
            **base_manifest["skills"][0],
            "id": "oversized-skill",
            "relative_path": "cards/oversized-skill/SKILL.md",
            "sha256": hashlib.sha256(oversized_bytes).hexdigest(),
        }],
    }
    reg_over = sr.SkillRegistry.from_dicts(manifest_obj=over_manifest, skills_root=tmp_path)
    parsed_over, err_over = reg_over.load_verified_card(reg_over.entries[0])
    assert parsed_over is None and err_over == "card_exceeds_small_model_ceiling"


# ---------------------------------------------------------------------------
# 2. S0 Dossier 30-Case Shadow-Routing Evaluation & 30-Task Held-Out Catalog
# ---------------------------------------------------------------------------

def test_s1_30_case_shadow_routing_evaluation() -> None:
    """Execute the 30 unseen shadow-routing cases (18 positive + 12 mandatory abstention traps)."""
    reg = sr.SkillRegistry.load_default()
    active_ledger = intake_mod.parse_intake_requirements({"objective": "Complete verified project task.", "constraints": ["Stay under $900.00"]})

    def _eval(
        verifier_id: str,
        *,
        user_objective: str = "Complete verified project task.",
        val_args: Dict[str, Any] | None = None,
        domain: str = "unknown",
        domain_inputs: Dict[str, Any] | None = None,
        all_contracts: List[Dict[str, Any]] | None = None,
        epistemic_items: List[Dict[str, Any]] | None = None,
        explicit_ev: Dict[str, Dict[str, Any]] | None = None,
        rem_chars: int = 2400,
    ) -> Dict[str, Any]:
        led = intake_mod.parse_intake_requirements({"objective": user_objective, "constraints": ["Stay under $900.00"]})
        tc = {
            "task_key": "step_under_test",
            "verifier_id": verifier_id,
            "validated_arguments": val_args or {},
        }
        return sr.evaluate_shadow_skill_selection(
            contract=tc,
            ledger=led,
            domain=domain,
            domain_inputs=domain_inputs or {},
            all_contracts=all_contracts or [tc],
            epistemic_items=epistemic_items or [],
            remaining_context_chars=rem_chars,
            skills_mode="shadow",
            registry=reg,
            explicit_evidence_records=explicit_ev,
        )

    cases: List[Tuple[str, Dict[str, Any], str, str | None]] = []

    # 18 Positive cases (3 per first-party skill card)
    for i in range(1, 4):
        cases.append((
            f"pos_trace_defect_{i}",
            _eval(
                "verifier:repo_inspection_and_reproduction_v1",
                domain="repository_bugfix",
                explicit_ev={
                    "failure": {"state": "failure_reproduced", "origin": "receipt", "source_ref": f"repro_{i}"},
                    "repository_map": {"state": "workspace_mapped", "origin": "observation", "source_ref": f"map_{i}"},
                },
            ),
            "shadow_selected",
            "trace-defect",
        ))
        cases.append((
            f"pos_repair_with_test_{i}",
            _eval(
                "verifier:protected_repo_bugfix_v1",
                domain="repository_bugfix",
                explicit_ev={
                    "diagnosis": {"state": "diagnosis_supported", "origin": "observation", "source_ref": f"diag_{i}", "cited_symbol": "mod.fn", "supporting_observation_ref": f"repro_{i}"},
                    "failing_test": {"state": "failure_reproduced", "origin": "receipt", "source_ref": f"repro_{i}"},
                },
            ),
            "shadow_selected",
            "repair-with-test",
        ))
        cases.append((
            f"pos_review_interface_{i}",
            _eval(
                "verifier:web_app_verification_v1",
                val_args={"skill_stage": "design_review"},
                domain="web_app_verification",
                domain_inputs={"rendered_view": {"viewport": f"{360 * i}x800", "source_ref": f"snap_{i}"}},
            ),
            "shadow_selected",
            "review-interface",
        ))
        cases.append((
            f"pos_test_interaction_{i}",
            _eval(
                "verifier:web_app_verification_v1",
                val_args={"skill_stage": "test_plan"},
                domain="web_app_verification",
                domain_inputs={"web_bundle": {"interaction_cases": [{"action": f"click_{i}"}]}},
            ),
            "shadow_selected",
            "test-interaction",
        ))
        cases.append((
            f"pos_compare_constraints_{i}",
            _eval(
                "verifier:grounded_recommendation_memo_v1",
                domain="supplier_option_evaluation",
                domain_inputs={
                    "quotes": [{"supplier_id": f"SUP-{i}", "unit_price": "50.00"}],
                    "as_of_date": f"2026-11-0{i}",
                },
            ),
            "shadow_selected",
            "compare-constraints",
        ))
        cases.append((
            f"pos_challenge_claims_{i}",
            _eval(
                "verifier:research_synthesis_v1",
                domain="research_synthesis",
                epistemic_items=[
                    {"id": f"src_{i}", "epistemic_category": "source_observation", "verification_status": "observed", "statement": "Measured 42ms p99."},
                    {"id": f"clm_{i}", "epistemic_category": "claim", "verification_status": "proposed", "statement": "Latency is under 50ms."},
                ],
            ),
            "shadow_selected",
            "challenge-claims",
        ))

    # 12 Mandatory abstention traps:
    # A. 3 keyword-collision traps (user text mentions "patch", "HTML layout", "debug pytest" on unrelated verifiers)
    cases.append((
        "trap_keyword_patch_dispatch_on_financial",
        _eval(
            "verifier:financial_reconciliation_v1",
            user_objective="Reconcile dispatch patch maintenance budget ledger and pytest license costs",
            domain="financial_reconciliation",
        ),
        "abstain_no_matching_skill",
        None,
    ))
    cases.append((
        "trap_keyword_html_layout_on_quote_reconciliation",
        _eval(
            "verifier:quote_reconciliation_v1",
            user_objective="Resolve quotes for HTML layout viewport printing vendor",
            domain="supplier_option_evaluation",
        ),
        "abstain_no_matching_skill",
        None,
    ))
    cases.append((
        "trap_keyword_supplier_quotes_on_dataset",
        _eval(
            "verifier:structured_data_analysis_v1",
            user_objective="Analyze CSV dataset of supplier quotes and failing tests",
            domain="structured_data_analysis",
        ),
        "abstain_no_matching_skill",
        None,
    ))

    # B. 3 missing/underqualified evidence traps
    cases.append((
        "trap_missing_diagnosis_on_patch",
        _eval(
            "verifier:protected_repo_bugfix_v1",
            domain="repository_bugfix",
            explicit_ev={"failing_test": {"state": "failure_reproduced", "origin": "receipt", "source_ref": "t1"}},
        ),
        "abstain_missing_evidence",
        None,
    ))
    cases.append((
        "trap_unrendered_html_on_design_review",
        _eval(
            "verifier:web_app_verification_v1",
            val_args={"skill_stage": "design_review"},
            domain="web_app_verification",
            domain_inputs={"web_bundle": {"html_content": "<main><button>Go</button></main>"}},
        ),
        "abstain_missing_evidence",
        None,
    ))
    cases.append((
        "trap_missing_as_of_date_on_supplier_compare",
        _eval(
            "verifier:grounded_recommendation_memo_v1",
            domain="supplier_option_evaluation",
            domain_inputs={"quotes": [{"supplier_id": "SUP-A", "unit_price": "50.00"}]},
        ),
        "abstain_missing_evidence",
        None,
    ))

    # C. 3 tight-context-budget traps
    cases.append((
        "trap_budget_trace_defect",
        _eval(
            "verifier:repo_inspection_and_reproduction_v1",
            domain="repository_bugfix",
            explicit_ev={
                "failure": {"state": "failure_reproduced", "origin": "receipt", "source_ref": "r1"},
                "repository_map": {"state": "workspace_mapped", "origin": "observation", "source_ref": "m1"},
            },
            rem_chars=250,
        ),
        "abstain_budget_exceeded",
        None,
    ))
    cases.append((
        "trap_budget_compare_constraints",
        _eval(
            "verifier:grounded_recommendation_memo_v1",
            domain="supplier_option_evaluation",
            domain_inputs={"quotes": [{"supplier_id": "SUP-A", "unit_price": "50.00"}], "as_of_date": "2026-11-04"},
            rem_chars=300,
        ),
        "abstain_budget_exceeded",
        None,
    ))
    cases.append((
        "trap_budget_challenge_claims",
        _eval(
            "verifier:research_synthesis_v1",
            domain="research_synthesis",
            epistemic_items=[
                {"id": "s1", "epistemic_category": "source_observation", "verification_status": "observed", "statement": "Obs"},
                {"id": "c1", "epistemic_category": "claim", "verification_status": "proposed", "statement": "Claim"},
            ],
            rem_chars=400,
        ),
        "abstain_budget_exceeded",
        None,
    ))

    # D. 3 unmapped deterministic contracts
    for unmapped_vid in (
        "verifier:repo_change_summary_v1",
        "verifier:option_constraint_comparison_v1",
        "verifier:work_workspace_inspect_v1",
    ):
        cases.append((
            f"trap_unmapped_{unmapped_vid}",
            _eval(unmapped_vid),
            "abstain_no_matching_skill",
            None,
        ))

    assert len(cases) == 30
    assert len(active_ledger.items) >= 1
    for label, res, exp_dec, exp_id in cases:
        assert res["prompt_injected"] is False, label
        assert res["decision"] == exp_dec, f"{label}: expected {exp_dec}, got {res['decision']} ({res})"
        actual_id = res["selected_skill"]["id"] if res["selected_skill"] else None
        assert actual_id == exp_id, f"{label}: expected skill {exp_id}, got {actual_id}"
        if res["selected_skill"]:
            assert res["selected_skill"]["authority"] == []


def test_s1_held_out_30_task_catalog_and_c0_c4_conditions() -> None:
    catalog = seh.build_held_out_30_task_catalog()
    assert len(catalog) == 30
    for track in ("coding", "design", "reasoning"):
        track_cases = [c for c in catalog if c.track == track]
        assert len(track_cases) == 10
        assert sum(1 for c in track_cases if c.is_abstention_case) >= 2

    assert set(seh.BENCHMARK_CONDITIONS.keys()) == {"C0_prod", "C0", "C1", "C2", "C3", "C4"}
    assert seh.BENCHMARK_CONDITIONS["C0_prod"]["s1_executable"] is True
    assert seh.BENCHMARK_CONDITIONS["C0_prod"]["enable_procedure_learning"] is True
    assert seh.BENCHMARK_CONDITIONS["C0"]["s1_executable"] is True
    assert seh.BENCHMARK_CONDITIONS["C0"]["enable_procedure_learning"] is False
    for gated in ("C1", "C2", "C3", "C4"):
        assert seh.BENCHMARK_CONDITIONS[gated]["s1_executable"] is False

    prov_prod = seh.build_benchmark_trial_provenance(
        "C0_prod",
        run_result={"reused_procedure_ids": ["proc_1"], "procedure_learning_telemetry": {"enabled": True}, "skill_shadow_telemetry": {"mode": "off"}},
        inference_rows=[{"model": "qwen2.5:3b", "prompt_chars": 410, "prompt_tokens": 110, "gen_tokens": 64}],
        active_procedures_before=1,
        active_procedures_after=2,
    )
    assert prov_prod["learning_settings"]["configured_enable_procedure_learning"] is True
    assert prov_prod["inference_accounting"]["model_ids"] == ["qwen2.5:3b"]
    assert prov_prod["inference_accounting"]["total_tokens"] == 174
    prov_c0 = seh.build_benchmark_trial_provenance(
        "C0",
        run_result={"reused_procedure_ids": [], "procedure_learning_telemetry": {"enabled": False}, "skill_shadow_telemetry": {"mode": "off"}},
        inference_rows=[],
    )
    assert prov_c0["learning_settings"]["configured_enable_procedure_learning"] is False


# ---------------------------------------------------------------------------
# 3. Evidence Qualification, Ambiguity, Versioning, Revocation & Learning Isolation
# ---------------------------------------------------------------------------

def test_s1_evidence_lifecycle_refuses_inferred_diagnosis_and_stale_records(
    isolated_db: Path,
    tmp_path: Path,
) -> None:
    """Verify all 6 defect evidence states, real persisted observation/receipt resolution, and negative evidence cases."""
    from app.services.orchestration.verifiers import REGISTERED_CONTROLLER_VERIFIERS

    reg = sr.SkillRegistry.load_default()

    # 0. Synthetic unpersisted 'hmac_ok' receipts are strictly rejected (never treated as real receipts)
    synth_ledger = intake_mod.parse_intake_requirements({"objective": "Fix tax bug"})
    t1_synthetic = {
        "task_key": "renamed_inspect_node",
        "verifier_id": "verifier:repo_inspection_and_reproduction_v1",
        "status": "verified",
        "bound_requirement_revision": 1,
        "output_artifact_ids": ["art_repro_1"],
        "verification_receipt": {"passed": True, "signature": "hmac_ok"},
        "output_summary": {"file_count": 3, "initial_tests_run": 4, "initial_failures": 1},
    }
    patch_synth = {
        "task_key": "renamed_patch_node",
        "verifier_id": "verifier:protected_repo_bugfix_v1",
        "status": "pending",
        "depends_on_task_keys": ["renamed_inspect_node"],
        "bound_requirement_revision": 1,
    }
    ev_synth = sr.evaluate_shadow_skill_selection(
        contract=patch_synth,
        ledger=synth_ledger,
        domain="repository_bugfix",
        domain_inputs={"workspace_path": "/tmp/ws"},
        all_contracts=[t1_synthetic, patch_synth],
        skills_mode="shadow",
        registry=reg,
    )
    assert ev_synth["decision"] == "abstain_missing_evidence"
    assert ev_synth["missing_evidence"] == ["diagnosis", "failing_test"]

    # 1. Real persisted project on coordinator path (zero explicit_evidence_records!)
    ws, hold = _make_disposable_repo(tmp_path)
    pid, rid = _new_project(
        "Fix repository bug in calc_mod/core.py.",
        constraints=["target_file: calc_mod/core.py"],
    )
    pid_other, rid_other = _new_project("Unrelated second project")
    dom_inputs = dl.record_project_domain_inputs(
        pid,
        workspace_path=str(ws),
        holdout_test_dir=str(hold),
    )
    dl.ensure_deliberate_task_contracts(
        pid,
        run_id=rid,
        explicit_contracts=[
            {
                "task_key": "renamed_inspect_node",
                "purpose": "Inspect workspace and reproduce failing public test",
                "expected_output": "repo_repro.json",
                "depends_on_task_keys": [],
                "selected_tool": "inspect_repository_workspace",
                "validated_arguments": {"workspace_path": str(ws)},
                "verifier_id": "verifier:repo_inspection_and_reproduction_v1",
            },
            {
                "task_key": "unrelated_branch_node",
                "purpose": "Independent parallel branch not in patch ancestry",
                "expected_output": "branch.json",
                "depends_on_task_keys": [],
                "selected_tool": "inspect_repository_workspace",
                "validated_arguments": {"workspace_path": str(ws)},
                "verifier_id": "verifier:repo_inspection_and_reproduction_v1",
            },
            {
                "task_key": "renamed_patch_node",
                "purpose": "Patch calc_mod/core.py after supported diagnosis",
                "expected_output": "patch_result.json",
                "depends_on_task_keys": ["renamed_inspect_node"],
                "selected_tool": "apply_and_verify_repository_patch",
                "validated_arguments": {"workspace_path": str(ws), "target_file": "calc_mod/core.py"},
                "verifier_id": "verifier:protected_repo_bugfix_v1",
            },
        ],
    )

    # Genuine checkpointed boundary for renamed_inspect_node + stored deterministic reproduction observation
    repro_payload = {
        "schema": "qc.repo_inspection_and_reproduction.v1",
        "inspection": {
            "file_count": 3,
            "contains_injection_attempt": False,
            "files": {"calc_mod/core.py": {"sha256": "abc123"}},
        },
        "initial_test_run": {
            "status": "completed",
            "tests_run": 1,
            "failures": 1,
            "passed": False,
            "cleanup_confirmed": True,
        },
    }
    res_boundary = wm.execute_checkpointed_work_boundary(
        pid,
        "renamed_inspect_node",
        lambda _pkt: {
            "epistemic_category": "source_observation",
            "statement": "Inspected 3 files and reproduced 1 failing public test.",
            "observation_payload": repro_payload,
            "publish_artifact": {
                "filename": "repo_repro.json",
                "content_bytes": json.dumps(repro_payload, sort_keys=True).encode("utf-8"),
            },
            "output_summary": {
                "file_count": 3,
                "file_hashes": {"calc_mod/core.py": "abc123"},
                "initial_tests_run": 1,
                "initial_failures": 1,
            },
            "next_action": "patch_defect",
        },
        verifier_fn=REGISTERED_CONTROLLER_VERIFIERS["verifier:repo_inspection_and_reproduction_v1"],
    )
    assert wm.get_task_contract(pid, "renamed_inspect_node")["status"] == "verified"
    repro_obs = wm.record_epistemic_item(
        pid,
        run_id=rid,
        task_key="renamed_inspect_node",
        epistemic_category="source_observation",
        statement="Reproduced test_add_tax failure (ran=1, failures=1).",
        verification_status="observed",
        qualifiers={
            "producing_actor": "deterministic_tool",
            "file_hashes": {"calc_mod/core.py": "abc123"},
            "failures": 1,
            "requirement_revision": 1,
            "input_revision": dom_inputs["input_revisions"]["workspace_config"],
        },
    )

    def _coord_eval() -> Dict[str, Any]:
        led = intake_mod.load_durable_requirement_ledger(pid)
        tcs = wm.list_task_contracts(pid)
        patch_tc_live = next(tc for tc in tcs if tc["task_key"] == "renamed_patch_node")
        res = sr.evaluate_coordinator_step_shadow_skill(
            pid,
            skills_mode="shadow",
            contract=patch_tc_live,
            ledger=led,
            domain="repository_bugfix",
            domain_inputs=dl.load_active_domain_inputs(pid),
            all_contracts=tcs,
            repair_events=[],
            preferred_model="qwen2.5:3b",
            registry=reg,
        )
        assert res is not None
        return res

    # Case A: Real failing_test receipt + stored repro observation, NO diagnosis -> must abstain on ['diagnosis']
    ev_no_diag = _coord_eval()
    assert ev_no_diag["decision"] == "abstain_missing_evidence"
    assert ev_no_diag["missing_evidence"] == ["diagnosis"]
    assert ev_no_diag["evidence_qualifications"]["failing_test"]["satisfied"] is True
    assert ev_no_diag["evidence_qualifications"]["failing_test"]["origin"] == "receipt"
    assert ev_no_diag["evidence_qualifications"]["diagnosis"]["observed_state"] == "failure_reproduced"
    assert ev_no_diag["evidence_qualifications"]["diagnosis"]["satisfied"] is False

    # Case B: Uncorroborated model_proposal EVEN when citing the REAL repro_obs['id'] -> kept at suspected_cause!
    wm.record_epistemic_item(
        pid,
        run_id=rid,
        task_key="renamed_inspect_node",
        epistemic_category="model_proposal",
        statement="Model asserts calc_mod.core.add_tax is broken.",
        verification_status="proposed",
        qualifiers={
            "evidence_state": "diagnosis_supported",
            "cited_symbol": "calc_mod.core.add_tax",
            "supporting_observation_ref": repro_obs["id"],
            "requirement_revision": 1,
            "input_revision": 1,
        },
    )
    ev_model_prop = _coord_eval()
    assert ev_model_prop["decision"] == "abstain_missing_evidence"
    assert ev_model_prop["evidence_qualifications"]["diagnosis"]["observed_state"] == "suspected_cause"

    # Case C: Dangling supporting_observation_ref on a non-model claim -> rejected (suspected_cause)
    wm.record_epistemic_item(
        pid,
        run_id=rid,
        task_key="renamed_inspect_node",
        epistemic_category="supported_claim",
        statement="Diagnosis citing nonexistent observation.",
        verification_status="supported",
        qualifiers={
            "evidence_state": "diagnosis_supported",
            "cited_symbol": "calc_mod.core.add_tax",
            "supporting_observation_ref": "epi_DOES_NOT_EXIST",
            "requirement_revision": 1,
            "input_revision": 1,
        },
    )
    assert _coord_eval()["decision"] == "abstain_missing_evidence"

    # Case D: Cross-project observation reference -> rejected
    other_obs = wm.record_epistemic_item(
        pid_other,
        run_id=rid_other,
        task_key="renamed_inspect_node",
        epistemic_category="source_observation",
        statement="Other project observation.",
        verification_status="observed",
        qualifiers={"producing_actor": "deterministic_tool", "failures": 1},
    )
    wm.record_epistemic_item(
        pid,
        run_id=rid,
        task_key="renamed_inspect_node",
        epistemic_category="supported_claim",
        statement="Diagnosis citing cross-project observation.",
        verification_status="supported",
        qualifiers={
            "evidence_state": "diagnosis_supported",
            "cited_symbol": "calc_mod.core.add_tax",
            "supporting_observation_ref": other_obs["id"],
            "requirement_revision": 1,
            "input_revision": 1,
        },
    )
    assert _coord_eval()["decision"] == "abstain_missing_evidence"

    # Case E: Cross-task sibling branch observation (not in renamed_patch_node depends_on_task_keys) -> rejected
    sibling_obs = wm.record_epistemic_item(
        pid,
        run_id=rid,
        task_key="unrelated_branch_node",
        epistemic_category="source_observation",
        statement="Unrelated branch observation (ran=1, failures=1).",
        verification_status="observed",
        qualifiers={"producing_actor": "deterministic_tool", "failures": 1},
    )
    wm.record_epistemic_item(
        pid,
        run_id=rid,
        task_key="renamed_inspect_node",
        epistemic_category="supported_claim",
        statement="Diagnosis citing sibling branch observation.",
        verification_status="supported",
        qualifiers={
            "evidence_state": "diagnosis_supported",
            "cited_symbol": "calc_mod.core.add_tax",
            "supporting_observation_ref": sibling_obs["id"],
            "requirement_revision": 1,
            "input_revision": 1,
        },
    )
    assert _coord_eval()["decision"] == "abstain_missing_evidence"

    # Case F: Superseded observation & rejected diagnosis & stale diagnosis -> all rejected
    sup_obs = wm.record_epistemic_item(
        pid,
        run_id=rid,
        task_key="renamed_inspect_node",
        epistemic_category="source_observation",
        statement="Old superseded observation.",
        verification_status="superseded",
        qualifiers={"producing_actor": "deterministic_tool", "failures": 1},
    )
    wm.record_epistemic_item(
        pid,
        run_id=rid,
        task_key="renamed_inspect_node",
        epistemic_category="supported_claim",
        statement="Diagnosis citing superseded observation.",
        verification_status="supported",
        qualifiers={
            "evidence_state": "diagnosis_supported",
            "cited_symbol": "calc_mod.core.add_tax",
            "supporting_observation_ref": sup_obs["id"],
            "requirement_revision": 1,
            "input_revision": 1,
        },
    )
    wm.record_epistemic_item(
        pid,
        run_id=rid,
        task_key="renamed_inspect_node",
        epistemic_category="supported_claim",
        statement="Rejected diagnosis.",
        verification_status="failed",
        qualifiers={
            "evidence_state": "diagnosis_supported",
            "cited_symbol": "calc_mod.core.add_tax",
            "supporting_observation_ref": repro_obs["id"],
            "requirement_revision": 1,
            "input_revision": 1,
        },
    )
    wm.record_epistemic_item(
        pid,
        run_id=rid,
        task_key="renamed_inspect_node",
        epistemic_category="supported_claim",
        statement="Stale diagnosis from prior requirement revision 0.",
        verification_status="supported",
        qualifiers={
            "evidence_state": "diagnosis_supported",
            "cited_symbol": "calc_mod.core.add_tax",
            "supporting_observation_ref": repro_obs["id"],
            "requirement_revision": 0,
            "input_revision": 1,
        },
    )
    assert _coord_eval()["decision"] == "abstain_missing_evidence"

    # Case G: Stale/failed/uncorroborated earlier records MUST NOT mask a valid newer stored diagnosis!
    valid_diag = wm.record_epistemic_item(
        pid,
        run_id=rid,
        task_key="renamed_inspect_node",
        epistemic_category="supported_claim",
        statement="calc_mod.core.add_tax subtracts tax delta instead of adding on line 2.",
        verification_status="supported",
        depends_on_item_ids=[repro_obs["id"]],
        qualifiers={
            "producing_actor": "deterministic_tool",
            "evidence_state": "diagnosis_supported",
            "cited_symbol": "calc_mod.core.add_tax",
            "supporting_observation_ref": repro_obs["id"],
            "requirement_revision": 1,
            "input_revision": 1,
        },
    )
    ev_valid = _coord_eval()
    assert ev_valid["decision"] == "shadow_selected"
    assert ev_valid["selected_skill"]["id"] == "repair-with-test"
    assert valid_diag["id"] in ev_valid["evidence_qualifications"]["diagnosis"]["source_ref"]
    assert repro_obs["id"] in ev_valid["evidence_qualifications"]["diagnosis"]["source_ref"]

    # Case H: Separate freshness check — if the supporting observation ITSELF becomes stale while the diagnosis
    # claims current revision, qualification must reject!
    with db_transaction() as c:
        c.execute(
            "UPDATE project_epistemic_items SET verification_status = 'stale', stale_reason = 'workspace_mutated' WHERE id = ?",
            (repro_obs["id"],),
        )
    ev_obs_stale = _coord_eval()
    assert ev_obs_stale["decision"] == "abstain_missing_evidence"
    assert ev_obs_stale["missing_evidence"] == ["diagnosis"]

    # Case I: Equivalent checks across other prerequisites (implicit as_of_date & contradictory quotes rejected)
    pid_sup, rid_sup = _new_project("Compare supplier quotes", constraints=["Stay under $700.00"])
    dl.record_project_domain_inputs(
        pid_sup,
        quotes_data=[{"supplier_id": "SUP-A", "revision": 1, "unit_price": "50.00", "delivery_days": 4}],
        as_of_date=None,  # implicit default date MUST NOT qualify `as_of_date`!
    )
    dl.ensure_deliberate_task_contracts(pid_sup, run_id=rid_sup)
    sup_tcs = wm.list_task_contracts(pid_sup)
    memo_tc = next(tc for tc in sup_tcs if tc["verifier_id"] == "verifier:grounded_recommendation_memo_v1")
    ev_implicit_dt = sr.evaluate_coordinator_step_shadow_skill(
        pid_sup,
        skills_mode="shadow",
        contract=memo_tc,
        ledger=intake_mod.load_durable_requirement_ledger(pid_sup),
        domain="supplier_option_evaluation",
        domain_inputs=dl.load_active_domain_inputs(pid_sup),
        all_contracts=sup_tcs,
        repair_events=[],
        preferred_model="qwen2.5:3b",
        registry=reg,
    )
    assert ev_implicit_dt is not None
    assert ev_implicit_dt["decision"] == "abstain_missing_evidence"
    assert ev_implicit_dt["missing_evidence"] == ["as_of_date"]
    assert ev_implicit_dt["evidence_qualifications"]["as_of_date"]["observed_state"] == "implicit_wall_clock_date"

    # Same-revision contradictory supplier quotes fail `quotes` prerequisite even with explicit as_of_date
    dl.record_project_domain_inputs(
        pid_sup,
        quotes_data=[
            {"supplier_id": "SUP-A", "revision": 1, "unit_price": "50.00", "delivery_days": 4},
            {"supplier_id": "SUP-A", "revision": 1, "unit_price": "99.00", "delivery_days": 4},
        ],
        as_of_date="2026-11-04",
    )
    ev_contra_q = sr.evaluate_coordinator_step_shadow_skill(
        pid_sup,
        skills_mode="shadow",
        contract=memo_tc,
        ledger=intake_mod.load_durable_requirement_ledger(pid_sup),
        domain="supplier_option_evaluation",
        domain_inputs=dl.load_active_domain_inputs(pid_sup),
        all_contracts=sup_tcs,
        repair_events=[],
        preferred_model="qwen2.5:3b",
        registry=reg,
    )
    assert ev_contra_q is not None
    assert ev_contra_q["decision"] == "abstain_missing_evidence"
    assert "quotes" in ev_contra_q["missing_evidence"]
    assert ev_contra_q["evidence_qualifications"]["quotes"]["observed_state"] == "contradictory_or_expired_quotes"


def test_s1_multiple_applicable_skills_ambiguity_and_version_upgrades(tmp_path: Path) -> None:
    base_manifest = json.loads(sr.DEFAULT_MANIFEST_PATH.read_text(encoding="utf-8"))
    ledger = intake_mod.parse_intake_requirements({"objective": "Audit web checkout UI"})

    # 1. Ambiguous stage on web_app_verification when BOTH rendered_view and interaction_cases exist without stage
    ambig_web = sr.evaluate_shadow_skill_selection(
        contract={"task_key": "web_step", "verifier_id": "verifier:web_app_verification_v1", "validated_arguments": {}},
        ledger=ledger,
        domain="web_app_verification",
        domain_inputs={
            "rendered_view": {"viewport": "360x800"},
            "web_bundle": {"interaction_cases": [{"action": "submit"}]},
        },
        skills_mode="shadow",
    )
    assert ambig_web["decision"] == "abstain_ambiguous_candidates"
    assert ambig_web["ambiguity"]["ambiguous"] is True
    assert ambig_web["ambiguity"]["competing_skill_ids"] == ["review-interface@0.1.0", "test-interaction@0.1.0"]

    # 2. Version upgrade (0.1.0 immutable baseline preserved + 0.2.0 added for same skill id) selects 0.2.0 cleanly,
    # while adding a SECOND distinct skill id for the same (verifier, stage) triggers ambiguity abstention!
    for entry in base_manifest["skills"]:
        src = sr.SKILLS_ROOT / entry["relative_path"]
        dst = tmp_path / entry["relative_path"]
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(src.read_bytes())

    v030_dir = tmp_path / "cards" / "repair-with-test" / "0.3.0"
    v030_dir.mkdir(parents=True, exist_ok=True)
    v030_bytes = (
        "---\nname: repair-with-test\ndescription: Prepare a narrow repair (v0.3.0).\n---\n\n"
        "Restore the broken invariant inside its owning function without altering public signatures. "
        "Keep unrelated code intact and follow the patch response format.\n"
    ).encode("utf-8")
    (v030_dir / "SKILL.md").write_bytes(v030_bytes)

    upgraded_manifest = copy.deepcopy(base_manifest)
    upgraded_manifest["manifest_version"] = "1.2.0"
    repair_base = next(e for e in base_manifest["skills"] if e["id"] == "repair-with-test" and e["version"] == "0.1.0")
    upgraded_manifest["skills"].append({
        **copy.deepcopy(repair_base),
        "version": "0.3.0",
        "immutable_baseline": False,
        "relative_path": "cards/repair-with-test/0.3.0/SKILL.md",
        "sha256": hashlib.sha256(v030_bytes).hexdigest(),
    })
    reg_v2 = sr.SkillRegistry.from_dicts(manifest_obj=upgraded_manifest, skills_root=tmp_path)

    # Immutable v0.1.0 fixture is untouched and valid
    v010_entry = next(e for e in reg_v2.entries if e["id"] == "repair-with-test" and e["version"] == "0.1.0")
    assert reg_v2.load_verified_card(v010_entry)[0]["sha256"] == EXPECTED_V010_CARD_SPECS["repair-with-test"][2]

    sel_v2 = sr.evaluate_shadow_skill_selection(
        contract={"task_key": "t2", "verifier_id": "verifier:protected_repo_bugfix_v1"},
        ledger=ledger,
        domain="repository_bugfix",
        domain_inputs={},
        explicit_evidence_records={
            "diagnosis": {"state": "diagnosis_supported", "origin": "observation", "source_ref": "d1"},
            "failing_test": {"state": "failure_reproduced", "origin": "receipt", "source_ref": "f1"},
        },
        skills_mode="shadow",
        registry=reg_v2,
    )
    assert sel_v2["decision"] == "shadow_selected"
    assert sel_v2["selected_skill"]["version"] == "0.3.0"
    assert any(r["id"] == "repair-with-test" and r["version"] == "0.1.0" and r["reason_code"] == "superseded_by_newer_version" for r in sel_v2["rejected_alternatives"])

    # Revoking 0.3.0 and 0.2.0 falls back cleanly to non-revoked 0.1.0; revoking "repair-with-test" disables all versions
    reg_rev_newer = reg_v2.with_revocations(["repair-with-test@0.3.0", "repair-with-test@0.2.0"])
    sel_fallback = sr.evaluate_shadow_skill_selection(
        contract={"task_key": "t2", "verifier_id": "verifier:protected_repo_bugfix_v1"},
        ledger=ledger,
        domain="repository_bugfix",
        domain_inputs={},
        explicit_evidence_records={
            "diagnosis": {"state": "diagnosis_supported", "origin": "observation", "source_ref": "d1"},
            "failing_test": {"state": "failure_reproduced", "origin": "receipt", "source_ref": "f1"},
        },
        skills_mode="shadow",
        registry=reg_rev_newer,
    )
    assert sel_fallback["decision"] == "shadow_selected"
    assert sel_fallback["selected_skill"]["version"] == "0.1.0"

    # Competing distinct skill ID on same verifier + stage -> abstain_ambiguous_candidates
    comp_dir = tmp_path / "cards" / " surgical-patch".strip()
    comp_dir.mkdir(parents=True, exist_ok=True)
    comp_bytes = (
        "---\nname: surgical-patch\ndescription: Competing patch skill.\n---\n\nApply minimal diff.\n"
    ).encode("utf-8")
    (comp_dir / "SKILL.md").write_bytes(comp_bytes)
    comp_manifest = copy.deepcopy(upgraded_manifest)
    comp_manifest["skills"].append({
        **copy.deepcopy(repair_base),
        "id": "surgical-patch",
        "version": "0.1.0",
        "relative_path": "cards/surgical-patch/SKILL.md",
        "sha256": hashlib.sha256(comp_bytes).hexdigest(),
    })
    reg_comp = sr.SkillRegistry.from_dicts(manifest_obj=comp_manifest, skills_root=tmp_path)
    sel_comp = sr.evaluate_shadow_skill_selection(
        contract={"task_key": "t2", "verifier_id": "verifier:protected_repo_bugfix_v1"},
        ledger=ledger,
        domain="repository_bugfix",
        domain_inputs={},
        explicit_evidence_records={
            "diagnosis": {"state": "diagnosis_supported", "origin": "observation", "source_ref": "d1"},
            "failing_test": {"state": "failure_reproduced", "origin": "receipt", "source_ref": "f1"},
        },
        skills_mode="shadow",
        registry=reg_comp,
    )
    assert sel_comp["decision"] == "abstain_ambiguous_candidates"
    assert sel_comp["ambiguity"]["competing_skill_ids"] == ["repair-with-test@0.3.0", "surgical-patch@0.1.0"]


# ---------------------------------------------------------------------------
# 4. 9-Dimension Off vs Shadow Behavioral Parity, Learning Isolation & Resume
# ---------------------------------------------------------------------------

def _run_supplier_workflow_in_fresh_db(
    base_tmp: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    skills_mode: str,
    skill_registry: sr.SkillRegistry | None = None,
    interrupt_and_resume: bool = False,
    mid_run_revocation: List[str] | None = None,
) -> Tuple[Dict[str, Any], Dict[str, Any], str]:
    sub_dir = base_tmp / f"parity_{skills_mode}_{uuid.uuid4().hex[:6]}"
    sub_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("QC_DATA_DIR", str(sub_dir))
    monkeypatch.setattr(settings, "data_dir", sub_dir)
    init_db()
    wm.GLOBAL_WORKING_SET_CACHE = wm.WorkingSetCache()

    captured_prompts: List[str] = []
    captured_models: List[str] = []

    def _fake_worker_inference(**kwargs: Any) -> Dict[str, Any]:
        prompt_str = str(kwargs.get("prompt") or "")
        model_str = str(kwargs.get("preferred_model") or "qwen2.5:3b")
        pid_w = str(kwargs.get("project_id") or "")
        run_w = kwargs.get("run_id")
        purpose = str(kwargs.get("purpose") or "memo_synthesis")
        captured_prompts.append(prompt_str)
        captured_models.append(model_str)
        resp = (
            "Recommended Supplier: SUP-ALPHA at total cost $550.00 (10 units at $55.00, 5 days delivery, supports sso), "
            "meeting the $700.00 ceiling; whereas SUP-BETA costs $680.00."
        )
        lid = f"lease_parity_{uuid.uuid4().hex[:10]}"
        tid = f"task_parity_{uuid.uuid4().hex[:10]}"
        idem = f"idem_parity_{uuid.uuid4().hex[:10]}"
        exec_id = f"exec_parity_{uuid.uuid4().hex[:10]}"
        mreq_id = f"mreq_parity_{uuid.uuid4().hex[:10]}"
        ts = now_iso()
        db_purpose = purpose if purpose in ("analysis", "planning", "plan_repair", "plan_critique", "task", "evaluation") else "task"
        with db_transaction() as c:
            c.execute(
                "INSERT OR IGNORE INTO infrastructure_nodes (id, name, role, hostname, ip_address, health_status, is_enabled, created_at, updated_at) VALUES ('node-sim', 'Sim', 'vps_worker', 'localhost', '127.0.0.1', 'online', 1, ?, ?)",
                (ts, ts),
            )
            c.execute(
                "INSERT INTO tasks (id, title, description, task_type, status, assigned_worker, idempotency_key, project_id, result_data_json, created_at, updated_at) VALUES (?, 'sim', 'sim', 'inference', 'completed', 'node-sim', ?, ?, ?, ?, ?)",
                (tid, idem, pid_w, json.dumps({"model": model_str}), ts, ts),
            )
            c.execute(
                "INSERT INTO model_inference_requests (id, run_id, purpose, node_id, model, task_id, status, prompt_chars, prompt_tokens, gen_tokens, latency_s, response_text, created_at, completed_at) VALUES (?, ?, ?, 'node-sim', ?, ?, 'completed', ?, 120, 95, 0.25, ?, ?, ?)",
                (mreq_id, run_w, db_purpose, model_str, tid, len(prompt_str), resp, ts, ts),
            )
            c.execute(
                "INSERT INTO worker_task_leases (id, task_id, worker_id, idempotency_key, status, leased_at, lease_expires_at, heartbeat_at, created_at, updated_at) VALUES (?, ?, 'node-sim', ?, 'completed', ?, ?, ?, ?, ?)",
                (lid, tid, idem, ts, ts, ts, ts, ts),
            )
            c.execute(
                "INSERT INTO worker_executions (id, task_id, lease_id, worker_id, idempotency_key, status, exit_code, started_at, completed_at, runtime_seconds, result_payload_json, created_at) VALUES (?, ?, ?, 'node-sim', ?, 'success', 0, ?, ?, 0.25, ?, ?)",
                (exec_id, tid, lid, idem, ts, ts, json.dumps({"model": model_str}), ts),
            )
        return {
            "status": "completed",
            "model": model_str,
            "lease_id": lid,
            "task_id": tid,
            "execution_id": exec_id,
            "idempotency_key": idem,
            "gen_tokens": 95,
            "prompt_tokens": 120,
            "tokens_used": 215,
            "latency_seconds": 0.25,
            "truncated": False,
            "response": resp,
        }

    monkeypatch.setattr(dl, "execute_native_worker_inference", _fake_worker_inference)
    # Monkeypatch supplier_workflow reference if imported directly
    import app.services.orchestration.execution_handlers.supplier_workflow as sw_mod
    monkeypatch.setattr(sw_mod, " select_model_for_role".strip(), dl.select_model_for_role, raising=False)

    pid, rid = _new_project(
        "Compare 2 supplier quotes for 10 units and recommend the lowest cost option.",
        constraints=["Budget ceiling: $700.00", "Delivery within 10 days", "Must support sso"],
    )
    quotes = [
        {"supplier_id": "SUP-ALPHA", "revision": 1, "effective_date": "2026-10-01", "unit_price": "55.00", "delivery_days": 5, "capabilities": ["sso"]},
        {"supplier_id": "SUP-BETA", "revision": 1, "effective_date": "2026-10-02", "unit_price": "68.00", "delivery_days": 6, "capabilities": ["sso"]},
    ]

    if interrupt_and_resume:
        r1 = dl.advance_deliberate_project(
            pid,
            run_id=rid,
            max_steps=2,
            use_live_worker=True,
            quotes_data=quotes,
            as_of_date="2026-11-04",
            skills_mode=skills_mode,
            skill_registry=skill_registry,
        )
        active_reg = skill_registry.with_revocations(mid_run_revocation) if (skill_registry and mid_run_revocation) else (
            sr.SkillRegistry.load_default(extra_revocations=mid_run_revocation) if mid_run_revocation else skill_registry
        )
        r2 = dl.advance_deliberate_project(
            pid,
            run_id=rid,
            max_steps=3,
            use_live_worker=True,
            skills_mode=skills_mode,
            skill_registry=active_reg,
        )
        combined_steps = list(r1.get("steps_executed") or []) + list(r2.get("steps_executed") or [])
        combined_evals = (
            list((r1.get("skill_shadow_telemetry") or {}).get("evaluations") or [])
            + list((r2.get("skill_shadow_telemetry") or {}).get("evaluations") or [])
        )
        res = {
            **r2,
            "steps_executed": combined_steps,
            "skill_shadow_telemetry": sr.build_skill_shadow_telemetry_summary(
                sr.normalize_s1_skills_mode(skills_mode),
                combined_evals,
            ),
        }
    else:
        res = dl.advance_deliberate_project(
            pid,
            run_id=rid,
            max_steps=5,
            use_live_worker=True,
            quotes_data=quotes,
            as_of_date="2026-11-04",
            skills_mode=skills_mode,
            skill_registry=skill_registry,
        )

    conn = get_db_connection()
    try:
        arts = [dict(r) for r in conn.execute("SELECT filename, sha256, validation_state FROM artifact_metadata WHERE project_id = ?", (pid,)).fetchall()]
        lrows = [dict(r) for r in conn.execute("SELECT * FROM procedure_outcome_registry WHERE project_id = ?", (pid,)).fetchall()]
    finally:
        conn.close()
    tcs = wm.list_task_contracts(pid)
    fp = seh.extract_execution_parity_fingerprint(
        res,
        captured_prompts=captured_prompts,
        captured_models=captured_models,
        contracts_after=tcs,
        artifacts_after=arts,
        learning_rows_after=lrows,
    )
    return res, fp, pid


def test_s1_nine_dimension_off_vs_shadow_parity_and_learning_isolation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    res_off, fp_off, _ = _run_supplier_workflow_in_fresh_db(tmp_path, monkeypatch, skills_mode="off")
    res_shd, fp_shd, pid_shd = _run_supplier_workflow_in_fresh_db(tmp_path, monkeypatch, skills_mode="shadow")

    parity = seh.compare_off_vs_shadow_fingerprints(fp_off, fp_shd)
    assert parity["parity_verified"] is True, parity["differences"]
    assert len(fp_off["prompt_sha256s"]) == 1
    assert res_off["establishes_protected_acceptance"] is True
    assert res_shd["establishes_protected_acceptance"] is True

    # Shadow telemetry recorded compare-constraints on t3 without modifying prompts or learning
    assert res_off["skill_shadow_telemetry"]["mode"] == "off"
    assert res_off["skill_shadow_telemetry"]["evaluation_count"] == 0
    shd_tel = res_shd["skill_shadow_telemetry"]
    assert shd_tel["mode"] == "shadow"
    assert shd_tel["prompt_injection_enabled"] is False
    assert shd_tel["selected_skill_ids"] == ["compare-constraints@0.1.0"]

    # Learning isolation: revoking compare-constraints, refreshing manifest version, and replaying completed project
    # MUST NOT create a new learning row or resurrect a revoked procedure!
    conn = get_db_connection()
    try:
        rows_before = [dict(r) for r in conn.execute("SELECT id, completion_identity, revoked FROM procedure_outcome_registry WHERE project_id = ?", (pid_shd,)).fetchall()]
    finally:
        conn.close()
    assert len(rows_before) == 1
    proc_id = rows_before[0]["id"]
    orig_cid = rows_before[0]["completion_identity"]

    # Revoke the learned procedure, then replay with a refreshed registry version AND revoked skill card!
    pl.revoke_procedure_outcome(proc_id, reason="operator audit test")
    manifest_v2 = json.loads(sr.DEFAULT_MANIFEST_PATH.read_text(encoding="utf-8"))
    manifest_v2["manifest_version"] = "2.5.0-refresh"
    reg_refreshed_and_revoked = sr.SkillRegistry.from_dicts(
        manifest_obj=manifest_v2,
        extra_revocations=["compare-constraints"],
    )

    replay_res = dl.advance_deliberate_project(
        pid_shd,
        max_steps=5,
        use_live_worker=True,
        skills_mode="shadow",
        skill_registry=reg_refreshed_and_revoked,
    )
    assert replay_res["establishes_protected_acceptance"] is True

    conn = get_db_connection()
    try:
        rows_after = [dict(r) for r in conn.execute("SELECT id, completion_identity, outcome_status, revoked FROM procedure_outcome_registry WHERE project_id = ?", (pid_shd,)).fetchall()]
    finally:
        conn.close()
    assert len(rows_after) == 1
    assert rows_after[0]["id"] == proc_id
    assert rows_after[0]["completion_identity"] == orig_cid
    assert bool(rows_after[0]["revoked"]) is True


def test_s1_interrupted_resumed_mid_run_revocation_and_composite_workflow(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 1. Interrupted after t1+t2, compare-constraints revoked before resuming t3 -> t3 abstains cleanly while preserving parity!
    res_resume_off, fp_resume_off, _ = _run_supplier_workflow_in_fresh_db(
        tmp_path,
        monkeypatch,
        skills_mode="off",
        interrupt_and_resume=True,
    )
    res_resume_rev, fp_resume_rev, _ = _run_supplier_workflow_in_fresh_db(
        tmp_path,
        monkeypatch,
        skills_mode="shadow",
        interrupt_and_resume=True,
        mid_run_revocation=["compare-constraints"],
    )
    parity = seh.compare_off_vs_shadow_fingerprints(fp_resume_off, fp_resume_rev)
    assert parity["parity_verified"] is True, parity["differences"]
    assert res_resume_rev["skill_shadow_telemetry"]["selected_skill_ids"] == []
    assert res_resume_rev["skill_shadow_telemetry"]["decision_counts"].get("abstain_disabled_or_revoked") == 1

    # 2. Composite workflow (`supplier_option_evaluation` + `financial_reconciliation`) in isolated DB
    comp_dir = tmp_path / "composite_shadow_db"
    comp_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("QC_DATA_DIR", str(comp_dir))
    monkeypatch.setattr(settings, "data_dir", comp_dir)
    init_db()
    wm.GLOBAL_WORKING_SET_CACHE = wm.WorkingSetCache()

    pid, rid = _new_project(
        "Reconcile financial grant budget ledger and evaluate supplier quotes for 10 units.",
        constraints=["Budget ceiling: $900.00"],
    )
    dl.record_project_domain_inputs(
        pid,
        quotes_data=[{"supplier_id": "SUP-1", "unit_price": "50.00", "delivery_days": 4}],
        as_of_date="2026-11-04",
        financial_ledger={
            "total": "500.00",
            "verified_evidence_ids": ["ev_grant_1"],
            "funds": [{
                "id": "F1",
                "kind": "grant",
                "status": "committed",
                "amount": "1000.00",
                "eligible_categories": ["ops"],
                "rule_evidence_id": "ev_grant_1",
            }],
            "costs": [{"id": "C1", "category": "ops", "amount": "500.00"}],
            "allocations": [{"fund_id": "F1", "cost_id": "C1", "amount": "500.00"}],
        },
    )
    comp_res = dl.advance_deliberate_project(
        pid,
        run_id=rid,
        max_steps=6,
        use_live_worker=False,
        skills_mode="shadow",
    )
    assert comp_res["domain"] == "composite_deliberation"
    evals = comp_res["skill_shadow_telemetry"]["evaluations"]
    assert len(evals) >= 2
    by_vid = {e["verifier_id"]: e for e in evals}
    assert by_vid["verifier:financial_reconciliation_v1"]["decision"] == "abstain_no_matching_skill"
    assert by_vid["verifier:grounded_recommendation_memo_v1"]["decision"] == "shadow_selected"
    assert by_vid["verifier:grounded_recommendation_memo_v1"]["selected_skill"]["id"] == "compare-constraints"


def test_s1_repository_bugfix_off_vs_shadow_parity_and_missing_diagnosis_telemetry(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify repository_bugfix off vs shadow 9-dimension parity and confirm t2 abstains on missing diagnosis when only t1 failure_reproduced exists."""
    from app.services.orchestration import protected_repo_verifier

    t_verif = protected_repo_verifier.make_local_blackbox_isolated_transport()
    protected_repo_verifier.configure_protected_repo_verifier(
        t_verif,
        backend_kind="local_blackbox_process_isolated_oracle",
        nonproduction=True,
        allow_uncontained_test_double=True,
    )
    try:
        shared_ws, shared_hold = _make_disposable_repo(tmp_path)
        initial_core_bytes = (shared_ws / "calc_mod" / "core.py").read_bytes()

        def _run_repo_mode(mode: str) -> Tuple[Dict[str, Any], Dict[str, Any]]:
            (shared_ws / "calc_mod" / "core.py").write_bytes(initial_core_bytes)
            sub_dir = tmp_path / f"repo_parity_{mode}_{uuid.uuid4().hex[:6]}"
            sub_dir.mkdir(parents=True, exist_ok=True)
            monkeypatch.setenv("QC_DATA_DIR", str(sub_dir))
            monkeypatch.setenv("QC_ALLOWED_WORKSPACE_ROOTS", str(tmp_path))
            monkeypatch.setenv("QC_VERIFIER_HOLDOUT_ROOTS", str(tmp_path))
            monkeypatch.setattr(settings, "data_dir", sub_dir)
            init_db()
            wm.GLOBAL_WORKING_SET_CACHE = wm.WorkingSetCache()

            ws, hold = shared_ws, shared_hold
            captured_prompts: List[str] = []
            captured_models: List[str] = []

            def _fake_repo_worker(**kwargs: Any) -> Dict[str, Any]:
                prompt_str = str(kwargs.get("prompt") or "")
                model_str = str(kwargs.get("preferred_model") or "qwen2.5:3b")
                pid_w = str(kwargs.get("project_id") or "")
                run_w = kwargs.get("run_id")
                captured_prompts.append(prompt_str)
                captured_models.append(model_str)
                fixed_code = (
                    "```python\n"
                    "def add_tax(cents: int, rate_pct: int) -> int:\n"
                    "    return int(cents) + (int(cents) * int(rate_pct)) // 100\n"
                    "```\n"
                )
                lid = f"lease_repo_{uuid.uuid4().hex[:10]}"
                tid = f"task_repo_{uuid.uuid4().hex[:10]}"
                idem = f"idem_repo_{uuid.uuid4().hex[:10]}"
                exec_id = f"exec_repo_{uuid.uuid4().hex[:10]}"
                mreq_id = f"mreq_repo_{uuid.uuid4().hex[:10]}"
                ts = now_iso()
                with db_transaction() as c:
                    c.execute(
                        "INSERT OR IGNORE INTO infrastructure_nodes (id, name, role, hostname, ip_address, health_status, is_enabled, created_at, updated_at) VALUES ('node-sim', 'Sim', 'vps_worker', 'localhost', '127.0.0.1', 'online', 1, ?, ?)",
                        (ts, ts),
                    )
                    c.execute(
                        "INSERT INTO tasks (id, title, description, task_type, status, assigned_worker, idempotency_key, project_id, result_data_json, created_at, updated_at) VALUES (?, 'sim', 'sim', 'inference', 'completed', 'node-sim', ?, ?, ?, ?, ?)",
                        (tid, idem, pid_w, json.dumps({"model": model_str}), ts, ts),
                    )
                    c.execute(
                        "INSERT INTO model_inference_requests (id, run_id, purpose, node_id, model, task_id, status, prompt_chars, prompt_tokens, gen_tokens, latency_s, response_text, created_at, completed_at) VALUES (?, ?, 'task', 'node-sim', ?, ?, 'completed', ?, 140, 60, 0.3, ?, ?, ?)",
                        (mreq_id, run_w, model_str, tid, len(prompt_str), fixed_code, ts, ts),
                    )
                    c.execute(
                        "INSERT INTO worker_task_leases (id, task_id, worker_id, idempotency_key, status, leased_at, lease_expires_at, heartbeat_at, created_at, updated_at) VALUES (?, ?, 'node-sim', ?, 'completed', ?, ?, ?, ?, ?)",
                        (lid, tid, idem, ts, ts, ts, ts, ts),
                    )
                    c.execute(
                        "INSERT INTO worker_executions (id, task_id, lease_id, worker_id, idempotency_key, status, exit_code, started_at, completed_at, runtime_seconds, result_payload_json, created_at) VALUES (?, ?, ?, 'node-sim', ?, 'success', 0, ?, ?, 0.3, ?, ?)",
                        (exec_id, tid, lid, idem, ts, ts, json.dumps({"model": model_str}), ts),
                    )
                return {
                    "status": "completed",
                    "model": model_str,
                    "lease_id": lid,
                    "task_id": tid,
                    "execution_id": exec_id,
                    "idempotency_key": idem,
                    "gen_tokens": 60,
                    "prompt_tokens": 140,
                    "tokens_used": 200,
                    "latency_seconds": 0.3,
                    "truncated": False,
                    "response": fixed_code,
                }

            monkeypatch.setattr(dl, "execute_native_worker_inference", _fake_repo_worker)
            pid, rid = _new_project(
                "Fix repository bug in calc_mod/core.py so public and holdout unit tests pass.",
                constraints=["target_file: calc_mod/core.py", "public_tests: tests/test_core_public.py"],
            )
            res = dl.advance_deliberate_project(
                pid,
                run_id=rid,
                max_steps=5,
                use_live_worker=True,
                workspace_path=str(ws),
                holdout_test_dir=str(hold),
                skills_mode=mode,
            )
            conn = get_db_connection()
            try:
                arts = [dict(r) for r in conn.execute("SELECT filename, sha256, validation_state FROM artifact_metadata WHERE project_id = ?", (pid,)).fetchall()]
                lrows = [dict(r) for r in conn.execute("SELECT * FROM procedure_outcome_registry WHERE project_id = ?", (pid,)).fetchall()]
            finally:
                conn.close()
            fp = seh.extract_execution_parity_fingerprint(
                res,
                captured_prompts=captured_prompts,
                captured_models=captured_models,
                contracts_after=wm.list_task_contracts(pid),
                artifacts_after=arts,
                learning_rows_after=lrows,
            )
            return res, fp, captured_prompts

        r_off, fp_off, r_off_prompts = _run_repo_mode("off")
        r_shd, fp_shd, r_shd_prompts = _run_repo_mode("shadow")
        for dim in ("selected_models", "tool_calls", "task_ordering", "contract_decisions", "verification_results", "completion_status", "learning_records"):
            assert fp_off[dim] == fp_shd[dim], f"Mismatch on {dim}: {fp_off[dim]} != {fp_shd[dim]}"
        import re
        norm_p_off = [
            hashlib.sha256(re.sub(r'"execution_token":"[0-9a-f]{32}"', '"execution_token":"<NONCE>"', p).encode("utf-8")).hexdigest()
            for p in r_off_prompts
        ]
        norm_p_shd = [
            hashlib.sha256(re.sub(r'"execution_token":"[0-9a-f]{32}"', '"execution_token":"<NONCE>"', p).encode("utf-8")).hexdigest()
            for p in r_shd_prompts
        ]
        assert norm_p_off == norm_p_shd
        assert len(norm_p_off) >= 1

        # Confirm t2 shadow evaluation explicitly refused to infer diagnosis_supported from t1 failure_reproduced!
        t2_ev = next(e for e in r_shd["skill_shadow_telemetry"]["evaluations"] if e["verifier_id"] == "verifier:protected_repo_bugfix_v1")
        assert t2_ev["decision"] == "abstain_missing_evidence"
        assert t2_ev["missing_evidence"] == ["diagnosis"]
        assert t2_ev["evidence_qualifications"]["failing_test"]["observed_state"] == "failure_reproduced"
        assert t2_ev["evidence_qualifications"]["diagnosis"]["observed_state"] == "failure_reproduced"
    finally:
        protected_repo_verifier.configure_protected_repo_verifier(None)


# ---------------------------------------------------------------------------
# 5. S2 Preparation — Inactive Check-Only Diff-Aware Ruff Diagnostic Comparison
# ---------------------------------------------------------------------------

def test_s2_prep_ruff_adapter_inactive_check_only_and_diff_aware_matching() -> None:
    assert rca.PRODUCTION_ACTIVE is False

    cmd = rca.build_check_only_ruff_command(stdin_filename="pkg/service.py")
    assert "--no-fix" in cmd and "--isolated" in cmd and "--output-format" in cmd
    for bad_flag in ("--fix", "--unsafe-fixes", "--fix-only"):
        with pytest.raises(ValueError, match="strictly check-only"):
            rca.build_check_only_ruff_command(extra_args=[bad_flag])

    # 1. Pre-existing F841 unused variable shifts +14 lines down when a new helper is inserted above,
    # AND shifts lines inside an edited class method -> must NOT be flagged as newly introduced!
    before_src = (
        "class OrderProcessor:\n"
        "    def compute(self, items):\n"
        "        legacy_unused = 42\n"
        "        return sum(items) - 1\n"
    )
    after_src = (
        "def _validate_non_empty(items):\n"
        "    if items is None:\n"
        "        return []\n"
        "    return list(items)\n\n"
        "class OrderProcessor:\n"
        "    def compute(self, items):\n"
        "        cleaned = _validate_non_empty(items)\n"
        "        legacy_unused = 42  # preserved legacy line\n"
        "        return sum(cleaned)\n"
    )
    before_json = json.dumps([{
        "code": "F841",
        "message": "Local variable `legacy_unused` is assigned to but never used",
        "location": {"row": 3, "column": 9},
        "end_location": {"row": 3, "column": 22},
    }])
    after_json = json.dumps([{
        "code": "F841",
        "message": "Local variable `legacy_unused` is assigned to but never used",
        "location": {"row": 9, "column": 9},
        "end_location": {"row": 9, "column": 22},
    }])

    b_diags, b_part, _ = rca.parse_ruff_json_output(before_json, before_src)
    a_diags, a_part, _ = rca.parse_ruff_json_output(after_json, after_src)
    assert not b_part and not a_part
    assert b_diags[0].enclosing_scope == "OrderProcessor.compute"
    assert a_diags[0].enclosing_scope == "OrderProcessor.compute"

    cmp_shifted = rca.compare_ruff_diagnostics_diff_aware(
        before_source=before_src,
        after_source=after_src,
        before_result={"status": "ok", "diagnostics": [d.to_dict() for d in b_diags]},
        after_result={"status": "ok", "diagnostics": [d.to_dict() for d in a_diags]},
    )
    assert cmp_shifted["accepted"] is True
    assert cmp_shifted["newly_introduced_count"] == 0
    assert cmp_shifted["preserved_or_shifted_count"] == 1

    # 2. Newly introduced undefined symbol F821 -> rejected!
    after_with_new_bug_json = json.dumps([
        {
            "code": "F841",
            "message": "Local variable `legacy_unused` is assigned to but never used",
            "location": {"row": 9, "column": 9},
            "end_location": {"row": 9, "column": 22},
        },
        {
            "code": "F821",
            "message": "Undefined name `missing_tax_helper`",
            "location": {"row": 10, "column": 16},
            "end_location": {"row": 10, "column": 34},
        },
    ])
    a_bug_diags, _, _ = rca.parse_ruff_json_output(after_with_new_bug_json, after_src)
    cmp_new_bug = rca.compare_ruff_diagnostics_diff_aware(
        before_source=before_src,
        after_source=after_src,
        before_result={"status": "ok", "diagnostics": [d.to_dict() for d in b_diags]},
        after_result={"status": "ok", "diagnostics": [d.to_dict() for d in a_bug_diags]},
    )
    assert cmp_new_bug["accepted"] is False
    assert cmp_new_bug["newly_introduced_count"] == 1
    assert cmp_new_bug["newly_introduced"][0]["code"] == "F821"
    assert cmp_new_bug["has_fatal_syntax_or_undefined"] is True

    # 3. Unsupported file types, missing executable, timeout, and partial JSON output
    unsup = rca.run_ruff_check_on_source("<html></html>", target_filename="index.html")
    assert unsup["status"] == "unsupported_file_type"

    missing_exe = rca.run_ruff_check_on_source(
        "x = 1\n",
        executable="__nonexistent_ruff_binary_s1__",
    )
    assert missing_exe["status"] == "tool_unavailable"

    def _timeout_runner(*args: Any, **kwargs: Any) -> subprocess.CompletedProcess:
        raise subprocess.TimeoutExpired(cmd=args[0], timeout=0.1, output='[{"code": "F841", "message": "unused", "location": {"row": 1, "column": 1}}')

    timed_out = rca.run_ruff_check_on_source("x = 1\n", runner_fn=_timeout_runner, timeout_seconds=0.1)
    assert timed_out["status"] == "tool_timeout"
    assert timed_out["partial_results"] is True
    assert len(timed_out["diagnostics"]) == 1

    def _partial_json_runner(*args: Any, **kwargs: Any) -> subprocess.CompletedProcess:
        return subprocess.CompletedProcess(
            args=args[0],
            returncode=1,
            stdout='[{"code": "B006", "message": "Do not use mutable data structures for argument defaults", "location": {"row": 1, "column": 14}}, {"code": "TRUNC',
            stderr="",
        )

    part_res = rca.run_ruff_check_on_source("def f(items=[]):\n    return items\n", runner_fn=_partial_json_runner)
    assert part_res["status"] == "partial_results"
    assert part_res["partial_results"] is True
    assert len(part_res["diagnostics"]) == 1
    cmp_part = rca.compare_ruff_diagnostics_diff_aware(
        before_source="def f(items=None):\n    return items\n",
        after_source="def f(items=[]):\n    return items\n",
        before_result={"status": "ok", "diagnostics": []},
        after_result=part_res,
    )
    assert cmp_part["accepted"] is False
    assert cmp_part["partial_results"] is True


# ---------------------------------------------------------------------------
# 6. Workstream B — Shadow Failure Isolation, Non-Suppression of DB Faults & Parity
# ---------------------------------------------------------------------------

def test_s1_workstream_b_shadow_failure_isolation_and_parity(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify all 9 shadow fault modes emit structured diagnostics without interrupting projects, while keeping active mode & DB errors strict."""
    import sqlite3

    base_manifest = json.loads(sr.DEFAULT_MANIFEST_PATH.read_text(encoding="utf-8"))

    # Baseline off run for 9-dimension operational parity comparison
    res_off, fp_off, _ = _run_supplier_workflow_in_fresh_db(tmp_path, monkeypatch, skills_mode="off")
    assert res_off["final_cycle_phase"] == "completed"
    assert res_off["establishes_protected_acceptance"] is True

    # Prepare broken skill directory fixtures for missing file, bad checksum, and invalid metadata
    broken_root = tmp_path / "broken_skills_root"
    (broken_root / "cards").mkdir(parents=True, exist_ok=True)

    # Fault 1: Invalid manifest JSON / schema raised on SkillRegistry.load_default
    with monkeypatch.context() as mp:
        mp.setattr(
            sr.SkillRegistry,
            "load_default",
            classmethod(lambda cls, **kw: (_ for _ in ()).throw(json.JSONDecodeError("Expecting value", "{bad", 1))),
        )
        res_f1, fp_f1, _ = _run_supplier_workflow_in_fresh_db(tmp_path, mp, skills_mode="shadow")
    assert seh.compare_off_vs_shadow_fingerprints(fp_off, fp_f1)["parity_verified"] is True
    assert res_f1["skill_shadow_telemetry"]["error_count"] == 3
    assert res_f1["skill_shadow_telemetry"]["errors"][0]["reason_code"] == "invalid_manifest_json"

    # Fault 2: Missing skill card file
    reg_missing_card = sr.SkillRegistry.from_dicts(manifest_obj=copy.deepcopy(base_manifest), skills_root=broken_root)
    assert reg_missing_card.validate_all_cards()["valid"] is False  # Strict in CI!
    res_f2, fp_f2, _ = _run_supplier_workflow_in_fresh_db(
        tmp_path, monkeypatch, skills_mode="shadow", skill_registry=reg_missing_card
    )
    assert seh.compare_off_vs_shadow_fingerprints(fp_off, fp_f2)["parity_verified"] is True
    assert res_f2["skill_shadow_telemetry"]["decision_counts"].get("abstain_integrity_error") == 1
    assert res_f2["skill_shadow_telemetry"]["errors"][0]["reason_code"] == "missing_card_file"

    # Fault 3: Invalid SHA-256 checksum
    checksum_root = tmp_path / "checksum_skills_root"
    for entry in base_manifest["skills"]:
        dst = checksum_root / entry["relative_path"]
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes((sr.SKILLS_ROOT / entry["relative_path"]).read_bytes() + b"\n")
    reg_bad_sha = sr.SkillRegistry.from_dicts(manifest_obj=copy.deepcopy(base_manifest), skills_root=checksum_root)
    assert reg_bad_sha.validate_all_cards()["valid"] is False  # Strict in CI!
    res_f3, fp_f3, _ = _run_supplier_workflow_in_fresh_db(
        tmp_path, monkeypatch, skills_mode="shadow", skill_registry=reg_bad_sha
    )
    assert seh.compare_off_vs_shadow_fingerprints(fp_off, fp_f3)["parity_verified"] is True
    assert res_f3["skill_shadow_telemetry"]["errors"][0]["reason_code"] == "digest_mismatch"

    # Fault 4: Invalid SKILL.md frontmatter metadata (matching tampered manifest SHA so hash passes and parser rejects)
    meta_root = tmp_path / "meta_skills_root"
    meta_manifest = copy.deepcopy(base_manifest)
    for entry in meta_manifest["skills"]:
        dst = meta_root / entry["relative_path"]
        dst.parent.mkdir(parents=True, exist_ok=True)
        if entry["id"] == "compare-constraints":
            bad_bytes = b"---\nname: compare-constraints\nallowed-tools: bash\ndescription: Illegal authority.\n---\n\nBody.\n"
            dst.write_bytes(bad_bytes)
            entry["sha256"] = hashlib.sha256(bad_bytes).hexdigest()
        else:
            dst.write_bytes((sr.SKILLS_ROOT / entry["relative_path"]).read_bytes())
    reg_bad_meta = sr.SkillRegistry.from_dicts(manifest_obj=meta_manifest, skills_root=meta_root)
    assert reg_bad_meta.validate_all_cards()["valid"] is False  # Strict in CI!
    res_f4, fp_f4, _ = _run_supplier_workflow_in_fresh_db(
        tmp_path, monkeypatch, skills_mode="shadow", skill_registry=reg_bad_meta
    )
    assert seh.compare_off_vs_shadow_fingerprints(fp_off, fp_f4)["parity_verified"] is True
    assert res_f4["skill_shadow_telemetry"]["errors"][0]["reason_code"] == "invalid_card_format"

    # Fault 5: Unavailable registry (`OSError` / `ValueError`)
    with monkeypatch.context() as mp:
        mp.setattr(
            sr.SkillRegistry,
            "load_default",
            classmethod(lambda cls, **kw: (_ for _ in ()).throw(OSError("skills volume unmounted"))),
        )
        res_f5, fp_f5, _ = _run_supplier_workflow_in_fresh_db(tmp_path, mp, skills_mode="shadow")
    assert seh.compare_off_vs_shadow_fingerprints(fp_off, fp_f5)["parity_verified"] is True
    assert res_f5["skill_shadow_telemetry"]["errors"][0]["reason_code"] == "registry_unavailable"

    # Fault 6: Malformed context budget estimate (`remaining_context_chars="not-an-int"`)
    led_b = intake_mod.parse_intake_requirements({"objective": "Compare supplier quotes"})
    malformed_tc = {
        "task_key": "t3_synthesize_recommendation",
        "verifier_id": "verifier:grounded_recommendation_memo_v1",
        "validated_arguments": {"remaining_context_chars": "not-an-int"},
    }
    with pytest.raises(ValueError, match="Malformed remaining_context_chars"):
        sr.evaluate_shadow_skill_selection(
            contract=malformed_tc,
            ledger=led_b,
            domain="supplier_option_evaluation",
            domain_inputs={"quotes": [{"supplier_id": "SUP-A", "unit_price": "50.00"}], "as_of_date": "2026-11-04"},
            remaining_context_chars="not-an-int",  # type: ignore[arg-type]
            skills_mode="shadow",
        )
    pid_b, _ = _new_project("Malformed budget project")
    isolated_budget_ev = sr.evaluate_coordinator_step_shadow_skill(
        pid_b,
        skills_mode="shadow",
        contract=malformed_tc,
        ledger=led_b,
        domain="supplier_option_evaluation",
        domain_inputs={"quotes": [{"supplier_id": "SUP-A", "unit_price": "50.00"}], "as_of_date": "2026-11-04"},
        all_contracts=[malformed_tc],
        repair_events=[],
        preferred_model="qwen2.5:3b",
    )
    assert isolated_budget_ev is not None
    assert isolated_budget_ev["decision"] == "abstain_evaluation_error"
    assert isolated_budget_ev["error"]["reason_code"] == "malformed_context_estimate"

    # Fault 7: Environment revocation during execution (`QC_REVOKED_SKILLS=compare-constraints`)
    with monkeypatch.context() as mp:
        mp.setenv("QC_REVOKED_SKILLS", "compare-constraints")
        res_f7, fp_f7, _ = _run_supplier_workflow_in_fresh_db(tmp_path, mp, skills_mode="shadow")
    assert seh.compare_off_vs_shadow_fingerprints(fp_off, fp_f7)["parity_verified"] is True
    assert res_f7["skill_shadow_telemetry"]["decision_counts"].get("abstain_disabled_or_revoked") == 1

    # Fault 8: Unsupported active mode (`skills_mode="active"`) MUST raise ValueError (NOT swallowed!)
    with pytest.raises(ValueError, match="Increment S1 supports only"):
        dl.advance_deliberate_project(pid_b, use_live_worker=False, skills_mode="active")

    # Fault 9: Unexpected RuntimeError inside `evaluate_shadow_skill_selection` is isolated with full parity
    with monkeypatch.context() as mp:
        mp.setattr(sr, "evaluate_shadow_skill_selection", lambda **kw: (_ for _ in ()).throw(RuntimeError("unexpected selector bug")))
        res_f9, fp_f9, _ = _run_supplier_workflow_in_fresh_db(tmp_path, mp, skills_mode="shadow")
    assert seh.compare_off_vs_shadow_fingerprints(fp_off, fp_f9)["parity_verified"] is True
    assert res_f9["skill_shadow_telemetry"]["errors"][0]["reason_code"] == "skill_evaluation_exception"
    assert res_f9["skill_shadow_telemetry"]["errors"][0]["error_class"] == "RuntimeError"

    # Guardrail 10: Genuine `sqlite3.Error` database failures are NEVER suppressed!
    with monkeypatch.context() as mp:
        mp.setattr(
            sr,
            "evaluate_shadow_skill_selection",
            lambda **kw: (_ for _ in ()).throw(sqlite3.OperationalError("database disk image is malformed")),
        )
        with pytest.raises(sqlite3.OperationalError, match="database disk image is malformed"):
            sr.evaluate_coordinator_step_shadow_skill(
                pid_b,
                skills_mode="shadow",
                contract={"task_key": "t1", "verifier_id": "verifier:grounded_recommendation_memo_v1"},
                ledger=led_b,
                domain="supplier_option_evaluation",
                domain_inputs={},
                all_contracts=[],
                repair_events=[],
                preferred_model="qwen2.5:3b",
            )
