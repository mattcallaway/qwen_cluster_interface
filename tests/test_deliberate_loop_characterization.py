"""Phase 1 Behavioral Characterization & P0/P1 Defect Regression Suite for `deliberate_loop`.

Structured into two explicit classes so behavior-preserving structural commits (Phase 2)
and defect-remediation commits (Phase 3) are verified independently:
  1. `TestBehaviorPreservingCharacterization`: Verifies public symbol exports, the 24-key
     `REGISTERED_CONTROLLER_VERIFIERS` identity contract, direct-response arithmetic,
     clarification gates, dataset/web/balanced-finance workflows, and artifact determinism.
  2. `TestDeliberateLoopDefectRegressions`: Regression tests for `DELIB-001` (evidence
     revision persistence & selective invalidation), `DELIB-004` (partial-progress completion
     flags, single-shot procedure learning, `run_id` validation, project status mirror),
     `DELIB-005` (exact supplier ID & Decimal memo verification), `DELIB-006` (malformed
     financial ledger validation & resumable missing-input blockers), and `DELIB-010`
     (persistent loop detection across resumes & exact proposal vs tool-invocation counts).
"""
from __future__ import annotations

import hashlib
import json
import logging
import uuid
from pathlib import Path
from typing import Any, Dict, List

import pytest

from app.config import settings
from app.database import get_db_connection, init_db
from app.services.orchestration import (
    artifact_manager as am,
    deliberate_loop as dl,
    engine,
    intake as intake_mod,
    working_memory as wm,
)


@pytest.fixture()
def isolated_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    data_dir = tmp_path / "qc_char_data"
    data_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(settings, "data_dir", data_dir)
    monkeypatch.setattr(settings, "secret_key", "test-deliberate-char-secret-key-0123456789abcdef")
    init_db()
    wm.GLOBAL_WORKING_SET_CACHE = wm.WorkingSetCache()
    return data_dir


def _new_project(objective: str, constraints: List[str] | None = None) -> tuple[str, str]:
    intake_payload: Dict[str, Any] = {"objective": objective}
    if constraints:
        intake_payload["constraints"] = constraints
    created = engine.create_project_with_run(
        name=f"{objective[:40]} [{uuid.uuid4().hex[:6]}]",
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


# ============================================================================
# 1. Behavior-Preserving Characterization Suite (Green at Baseline & All Phases)
# ============================================================================


class TestBehaviorPreservingCharacterization:
    def test_public_symbol_and_24_verifier_registry_contract(self) -> None:
        required_functions = [
            "classify_request_mode",
            "select_model_for_role",
            "detect_generation_truncation",
            "build_sanitized_repair_feedback",
            "execute_native_worker_inference",
            "record_procedure_outcome",
            "query_verified_procedures",
            "revoke_procedure_outcome",
            "build_coherent_user_status",
            "_try_deterministic_direct_answer",
            "execute_direct_response_turn",
            "extract_constraints_from_ledger",
            "strip_private_chain_of_thought",
            "summarize_operational_decision",
            "detect_project_domain",
            "validate_proposed_action",
            "parse_and_validate_model_action_proposal",
            "extract_python_code_from_model_response",
            "ensure_deliberate_task_contracts",
            "_load_project_domain_inputs",
            "build_repository_repair_prompt",
            "evaluate_next_action_appropriateness",
            "run_action_selection_benchmark",
            "advance_deliberate_project",
        ]
        for fn_name in required_functions:
            assert callable(getattr(dl, fn_name, None)), f"Missing public function on deliberate_loop: {fn_name}"

        assert len(dl.REGISTERED_CONTROLLER_VERIFIERS) == 24
        expected_deliberate_keys = {
            "verifier:quote_reconciliation_v1",
            "verifier:option_constraint_comparison_v1",
            "verifier:grounded_recommendation_memo_v1",
            "verifier:repo_inspection_and_reproduction_v1",
            "verifier:protected_repo_bugfix_v1",
            "verifier:repo_change_summary_v1",
            "verifier:financial_reconciliation_v1",
            "verifier:structured_data_analysis_v1",
            "verifier:research_synthesis_v1",
            "verifier:web_app_verification_v1",
        }
        assert expected_deliberate_keys.issubset(set(dl.REGISTERED_CONTROLLER_VERIFIERS.keys()))
        work_keys = [k for k in dl.REGISTERED_CONTROLLER_VERIFIERS if k.startswith("verifier:work_")]
        assert len(work_keys) == 14

    def test_clarification_and_deterministic_single_step_workflows(self, isolated_db: Path) -> None:
        # 1. Unknown domain enters clarify
        p_unk, _ = _new_project("Design a birthday invitation")
        r_unk = dl.advance_deliberate_project(p_unk, use_live_worker=False, max_steps=5)
        assert r_unk["domain"] == "awaiting_clarification"
        assert r_unk["status"] == "clarify"
        assert r_unk["final_cycle_phase"] == "clarify"
        assert len(r_unk["material_gaps"]) == 1

        # 2. Supplier without quotes enters clarify
        p_nq, _ = _new_project("Compare supplier quotes")
        r_nq = dl.advance_deliberate_project(p_nq, use_live_worker=False, max_steps=5)
        assert r_nq["domain"] == "supplier_option_evaluation"
        assert r_nq["status"] == "clarify"
        assert r_nq["final_cycle_phase"] == "clarify"

        # 3. Structured data analysis completes deterministically
        p_data, _ = _new_project("Analyze structured dataset")
        wm.record_epistemic_item(
            p_data,
            epistemic_category="source_observation",
            statement="Seed dataset",
            verification_status="observed",
            qualifiers={"dataset_rows": [{"x": i} for i in range(5)], "value_field": "x"},
        )
        r_data = dl.advance_deliberate_project(p_data, use_live_worker=False, max_steps=1)
        assert r_data["domain"] == "structured_data_analysis"
        assert r_data["final_cycle_phase"] == "completed"
        assert r_data["verification_scope"] == "verified_for_scope"

        # 4. Web app bundle verification completes deterministically
        p_web, _ = _new_project("Verify web application")
        wm.record_epistemic_item(
            p_web,
            epistemic_category="source_observation",
            statement="Seed web bundle",
            verification_status="observed",
            qualifiers={"web_app_bundle": {"html_content": '<div id="test">hello</div>', "required_elements": ["test"]}},
        )
        r_web = dl.advance_deliberate_project(p_web, use_live_worker=False, max_steps=1)
        assert r_web["domain"] == "web_app_verification"
        assert r_web["final_cycle_phase"] == "completed"

        # 5. Balanced financial ledger completes deterministically
        p_fin, _ = _new_project("Reconcile grant budget")
        wm.record_epistemic_item(
            p_fin,
            epistemic_category="source_observation",
            statement="Seed balanced ledger",
            verification_status="observed",
            qualifiers={"financial_ledger": {"total": "0.00"}},
        )
        r_fin = dl.advance_deliberate_project(p_fin, use_live_worker=False, max_steps=1)
        assert r_fin["domain"] == "financial_reconciliation"
        assert r_fin["final_cycle_phase"] == "completed"

    def test_direct_response_deterministic_decimal_arithmetic(self, isolated_db: Path) -> None:
        out = dl.execute_direct_response_turn("What is 125.50 * 4 + 19.75?")
        assert out["status"] == "completed"
        assert out["producing_actor"] == "deterministic_tool"
        assert "521.75" in out["response"]


# ============================================================================
# 2. P0 / P1 Defect Regression Suite (Red on 9f3baa4 -> Green in Phase 3)
# ============================================================================


class TestDeliberateLoopDefectRegressions:
    def test_delib001_evidence_revision_replacement_a_b_a_and_selective_invalidation(
        self, isolated_db: Path
    ) -> None:
        pid, rid = _new_project("Compare supplier quotes", constraints=["Quantity: 10 units"])
        q_a = [{"supplier_id": "SUP-A", "revision": 1, "unit_price": 55, "lead_time_days": 3, "effective_date": "2026-01-01"}]
        q_b = [{"supplier_id": "SUP-A", "revision": 2, "unit_price": 77, "lead_time_days": 3, "effective_date": "2026-01-01"}]

        # Add an unrelated independent verified contract in the same project that must survive quote updates
        dl.ensure_deliberate_task_contracts(pid, run_id=rid)
        wm.register_task_contract(
            pid,
            run_id=rid,
            task_key="t_unrelated_dataset_audit",
            purpose="Independent dataset audit unrelated to supplier quotes",
            expected_output="independent_audit.json",
            bound_requirement_ids=[],
            depends_on_task_keys=[],
            selected_tool="analyze_structured_dataset",
            validated_arguments={"rows": [{"v": 1}], "value_field": "v"},
            verifier_id="verifier:structured_data_analysis_v1",
            permitted_effects=["read_only", "deterministic_compute", "write_project_artifact"],
        )

        # Call 1: Supply quotes A ($55), advance 2 steps (t1_reconcile_quotes + t2_evaluate_constraints)
        dl.advance_deliberate_project(pid, use_live_worker=False, quotes_data=q_a, max_steps=2)
        loaded_1 = dl._load_project_domain_inputs(pid)
        assert loaded_1["quotes"][0]["unit_price"] == 55
        assert loaded_1["input_revisions"]["raw_quotes"] == 1

        # Verify the unrelated contract so we can prove selective invalidation preserves it
        dl.advance_deliberate_project(pid, use_live_worker=False, max_steps=2)
        assert wm.get_task_contract(pid, "t_unrelated_dataset_audit")["status"] == "verified"

        # Idempotent retry of identical quotes A must NOT bump revision
        dl._load_project_domain_inputs(pid, quotes_data=q_a)
        assert dl._load_project_domain_inputs(pid)["input_revisions"]["raw_quotes"] == 1

        # Call 2: Supply updated quotes B ($77) with max_steps=1 -> persists rev 2 & invalidates quote tasks
        dl.advance_deliberate_project(pid, use_live_worker=False, quotes_data=q_b, max_steps=1)
        loaded_2 = dl._load_project_domain_inputs(pid)
        assert loaded_2["quotes"][0]["unit_price"] == 77
        assert loaded_2["quotes"][0]["revision"] == 2
        assert loaded_2["input_revisions"]["raw_quotes"] == 2
        # Unrelated verified contract MUST still be verified!
        assert wm.get_task_contract(pid, "t_unrelated_dataset_audit")["status"] == "verified"

        # Call 3: Resume with quotes_data=None -> completes consistently under rev 2 ($770.00)
        res_resume = dl.advance_deliberate_project(pid, use_live_worker=False, quotes_data=None, max_steps=5)
        assert res_resume["final_cycle_phase"] == "completed"
        t2_sum = wm.get_task_contract(pid, "t2_evaluate_constraints")["output_summary"]
        t3_sum = wm.get_task_contract(pid, "t3_synthesize_recommendation")["output_summary"]
        assert t2_sum["total_cost"] == "770.00"
        assert t3_sum["total_cost"] == "770.00"

        # Call 4: Intentional A -> B -> A revert creates revision 3 (never collides with rev 1 idempotency key!)
        dl.advance_deliberate_project(pid, use_live_worker=False, quotes_data=q_a, max_steps=5)
        loaded_3 = dl._load_project_domain_inputs(pid)
        assert loaded_3["quotes"][0]["unit_price"] == 55
        assert loaded_3["input_revisions"]["raw_quotes"] == 3
        assert wm.get_task_contract(pid, "t3_synthesize_recommendation")["output_summary"]["total_cost"] == "550.00"

    def test_delib004_partial_progress_flags_single_learning_run_id_validation_and_project_mirror(
        self, isolated_db: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        pid, rid = _new_project("Compare supplier quotes", constraints=["Quantity: 10 units"])
        quotes = [{"supplier_id": "SUP-A", "revision": 1, "unit_price": 55, "lead_time_days": 3, "effective_date": "2026-01-01"}]

        # Foreign run_id mismatch must raise ValueError instead of being silently overwritten
        with pytest.raises(ValueError, match="run_id"):
            dl.advance_deliberate_project(pid, run_id="run-foreign-mismatch", quotes_data=quotes, use_live_worker=False, max_steps=1)

        with caplog.at_level(logging.WARNING):
            step1 = dl.advance_deliberate_project(pid, quotes_data=quotes, use_live_worker=False, max_steps=1)
            assert step1["final_cycle_phase"] == "execute"
            assert step1["verification_scope"] == "partial_progress"
            assert step1["establishes_protected_acceptance"] is False

            step2 = dl.advance_deliberate_project(pid, use_live_worker=False, max_steps=1)
            assert step2["final_cycle_phase"] == "execute"
            assert step2["verification_scope"] == "partial_progress"
            assert step2["establishes_protected_acceptance"] is False

            step3 = dl.advance_deliberate_project(pid, use_live_worker=False, max_steps=1)
            assert step3["final_cycle_phase"] == "completed"
            assert step3["verification_scope"] == "verified_for_scope"
            assert step3["establishes_protected_acceptance"] is True

            # Calling advance again on an already-completed project must NOT write a duplicate procedure learning row
            step4 = dl.advance_deliberate_project(pid, use_live_worker=False, max_steps=1)
            assert step4["final_cycle_phase"] == "completed"

        mirror_warnings = [rec.message for rec in caplog.records if "Cannot change project status from draft to completed" in rec.message]
        assert mirror_warnings == [], f"Unexpected draft->completed project mirror warnings: {mirror_warnings}"

        conn = get_db_connection()
        try:
            proc_rows = conn.execute(
                "SELECT * FROM procedure_outcome_registry WHERE project_id = ?",
                (pid,),
            ).fetchall()
            proj_row = conn.execute("SELECT status FROM projects WHERE id = ?", (pid,)).fetchone()
        finally:
            conn.close()
        assert len(proc_rows) == 1, f"Expected exactly 1 procedure learning row, found {len(proc_rows)}"
        assert proj_row["status"] == "completed"

    def test_delib005_exact_supplier_id_and_decimal_cost_memo_verification(self, isolated_db: Path) -> None:
        auth_facts = {
            "expected_supplier": "SUP-A",
            "expected_total_cost": "550.00",
            "expected_revision": 1,
            "disqualified_ids": ["SUP-B"],
            "all_option_costs": {"SUP-A": "550.00", "SUP-B": "420.00", "SUP-AB": "1550.00"},
        }

        cases = [
            ("I recommend SUP-A (Revision 1) at USD 550.00 based on verified delivery terms.", True),
            ("I recommend SUP-A (Revision 1) at $550 total cost within lead time.", True),
            ("I recommend SUP-A at USD 1,550.00 based on the quoted delivery terms.", False),
            ("I recommend SUP-A at USD 1550.00 based on the quoted delivery terms.", False),
            ("I recommend SUP-AB at USD 550.00 based on the quoted delivery terms.", False),
            ("I recommend SUP-A at USD 550.99 based on the quoted delivery terms.", False),
            ("I recommend SUP-B at USD 550.00 over SUP-A for faster delivery.", False),
            ("I recommend SUP-A at USD 420.00 based on the quoted delivery terms.", False),
            # Correct header, contradictory body narrative
            (
                "# Supplier Selection Recommendation\n"
                "- **Recommended Supplier**: `SUP-A` (Revision 1)\n"
                "- **Verified Total Cost**: **$550.00**\n\n"
                "## Synthesis Memo (authenticated_worker_model)\n"
                "We recommend SUP-A at a total cost of $1,550.00 for 10 units.\n",
                False,
            ),
        ]

        for idx, (text, should_pass) in enumerate(cases):
            md_bytes = text.encode("utf-8")
            sha = hashlib.sha256(md_bytes).hexdigest()
            v_res = dl._verify_grounded_recommendation_memo(
                {"task_key": "t3_synthesize_recommendation", "requirement_revision": 1},
                {
                    # Even if a caller forged precomputed memo_checks=True, the verifier must recompute!
                    "memo_checks": [{"name": "forged_precheck", "passed": True}],
                    "staged_markdown": text,
                    "authoritative_comparison": auth_facts,
                },
                {"artifact_id": f"art-{idx}", "artifact_sha256": sha},
            )
            assert v_res["passed"] is should_pass, f"Case {idx} ({text!r}) expected {should_pass}, got {v_res}"

    def test_delib006_malformed_financial_ledger_and_resumable_missing_input_blocker(
        self, isolated_db: Path
    ) -> None:
        # 1. Malformed financial ledger (`{'items': []}` missing `'total'`) must not raise KeyError or verify
        p_bad_fin, _ = _new_project("Reconcile grant budget")
        wm.record_epistemic_item(
            p_bad_fin,
            epistemic_category="source_observation",
            statement="Malformed financial payload",
            verification_status="observed",
            qualifiers={"financial_ledger": {"items": []}},
        )
        res_bad = dl.advance_deliberate_project(p_bad_fin, use_live_worker=False, max_steps=2)
        assert res_bad["final_cycle_phase"] == "blocked"
        assert res_bad["establishes_protected_acceptance"] is False
        tc_bad = wm.get_task_contract(p_bad_fin, "t1_reconcile_financial_ledger")
        assert tc_bad is not None and tc_bad["status"] != "verified"

        # 2. Missing financial ledger persists blocker across unchanged resume, then unblocks when ledger is supplied
        p_miss, _ = _new_project("Reconcile grant budget")
        r_miss_1 = dl.advance_deliberate_project(p_miss, use_live_worker=False, max_steps=1)
        assert r_miss_1["final_cycle_phase"] == "blocked"
        tc_miss = wm.get_task_contract(p_miss, "t1_reconcile_financial_ledger")
        assert tc_miss is not None and tc_miss["status"] == "blocked"

        # Second call without new input does not re-dispatch a futile step
        r_miss_2 = dl.advance_deliberate_project(p_miss, use_live_worker=False, max_steps=1)
        assert r_miss_2["final_cycle_phase"] == "blocked"
        assert r_miss_2["steps_executed"] == []

        # Supplying valid ledger reopens and completes cleanly!
        dl.record_project_domain_inputs(p_miss, financial_ledger={"total": "0.00"})
        r_unblocked = dl.advance_deliberate_project(p_miss, use_live_worker=False, max_steps=2)
        assert r_unblocked["final_cycle_phase"] == "completed"
        assert wm.get_task_contract(p_miss, "t1_reconcile_financial_ledger")["status"] == "verified"

    def test_delib010_proposal_vs_tool_invocation_accounting_in_repo_inspection(
        self, isolated_db: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        ws = tmp_path / "mini_repo"
        (ws / "pkg").mkdir(parents=True)
        (ws / "tests").mkdir(parents=True)
        (ws / "pkg" / "__init__.py").write_text("", encoding="utf-8")
        (ws / "pkg" / "calc.py").write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")
        (ws / "tests" / "test_calc.py").write_text(
            "from pkg.calc import add\ndef test_add():\n    assert add(2, 3) == 5\n",
            encoding="utf-8",
        )
        monkeypatch.setenv("QC_ALLOWED_WORKSPACE_ROOTS", str(tmp_path))

        pid, _ = _new_project("Fix Python bug in repository module calc.py and run pytest.")
        res = dl.advance_deliberate_project(
            pid,
            workspace_path=str(ws),
            use_live_worker=False,
            max_steps=1,
        )
        stats = res["tool_selection_stats"]
        # Exactly 1 contract action proposal was scheduled & validated, while 2 tools ran (inspect + test suite)
        assert stats["total_proposals"] == 1
        assert stats["valid_proposals"] == 1
        assert stats["tool_invocations"] == 2
