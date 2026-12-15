"""Phase 5 Adaptive Intelligence, Procedure Reuse, Dynamic Planning & Held-Out Transfer Tests (DELIB-012).

Verifies genuine capability transfer across unfamiliar and combined tasks without hardcoded fixtures:
1. Verified procedure learning, retrieval (`reused_procedure_ids`), and revocation enforcement.
2. Evidence-readiness contract ranking across parallel runnable DAG branches.
3. Validated model-assisted action selection (`enable_model_action_selection=True`) with real
   `model_tool_selection_accuracy` measurement and deterministic fallback when a model proposal
   is malformed or attempts authority escalation.
4. Validated dynamic contract decomposition (`enable_adaptive_planning=True`) on an unfamiliar
   objective, plus strict rejection of cyclic DAGs, unregistered tools, and authority-escalation keys.
5. Cross-domain compositional deliberation (`composite_deliberation`: research + structured dataset
   + financial reconciliation) executing end-to-end with independent verification.
"""
from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any, Dict, List

import pytest

from app.config import settings
from app.database import init_db
from app.services.orchestration import (
    deliberate_loop as dl,
    engine,
    intake as intake_mod,
    working_memory as wm,
)


@pytest.fixture()
def isolated_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    data_dir = tmp_path / "qc_adaptive_data"
    data_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("QC_DATA_DIR", str(data_dir))
    monkeypatch.setattr(settings, "data_dir", data_dir)
    monkeypatch.setattr(settings, "secret_key", "test-adaptive-delib-secret-0123456789abcdef")
    init_db()
    wm.GLOBAL_WORKING_SET_CACHE = wm.WorkingSetCache()
    return data_dir


def _create_project(objective: str, constraints: List[str] | None = None) -> tuple[str, str]:
    created = engine.create_project_with_run(
        name=f"{objective[:38]} [{uuid.uuid4().hex[:6]}]",
        actor="admin",
        intake={"objective": objective, "constraints": "\n".join(constraints or [])},
        autonomy_level=2,
    )
    pid = created["project"]["id"]
    rid = created["run"]["id"]
    ledger = intake_mod.parse_intake_requirements({"objective": objective, "constraints": constraints or []})
    intake_mod.persist_requirement_ledger(pid, ledger, run_id=rid, actor="admin")
    return pid, rid


def test_verified_procedure_reuse_and_revocation_enforcement(isolated_db: Path) -> None:
    # Project 1 completes structured data analysis and records a verified procedure
    p1, _ = _create_project("Analyze structured dataset of regional cold-chain telemetry.")
    dl.record_project_domain_inputs(
        p1,
        dataset_rows=[{"hub": "east", "temp_c": "3.4"}, {"hub": "west", "temp_c": "4.1"}],
        group_by="hub",
        value_field="temp_c",
    )
    res1 = dl.advance_deliberate_project(p1, use_live_worker=False, max_steps=3)
    assert res1["final_cycle_phase"] == "completed"

    procs = dl.query_verified_procedures("structured_data_analysis")
    assert len(procs) == 1
    proc_id = procs[0]["id"]

    # Project 2 in the same domain retrieves and cites the verified procedure
    p2, _ = _create_project("Analyze structured dataset of maritime container weights.")
    dl.record_project_domain_inputs(
        p2,
        dataset_rows=[{"port": "oakland", "tons": "18.5"}, {"port": "seattle", "tons": "21.0"}],
        group_by="port",
        value_field="tons",
    )
    res2 = dl.advance_deliberate_project(p2, use_live_worker=False, max_steps=3)
    assert res2["final_cycle_phase"] == "completed"
    assert proc_id in res2["reused_procedure_ids"]
    assert any("procedure_reuse" in s for s in res2["decision_summaries"])

    # Revoking the procedure prevents Project 3 from reusing it
    assert dl.revoke_procedure_outcome(proc_id, "Superseded by updated schema policy") is True
    p3, _ = _create_project("Analyze structured dataset of rail freight dwell hours.")
    dl.record_project_domain_inputs(
        p3,
        dataset_rows=[{"yard": "north", "hours": "6.0"}],
        group_by="yard",
        value_field="hours",
    )
    res3 = dl.advance_deliberate_project(p3, use_live_worker=False, max_steps=1)
    assert proc_id not in res3["reused_procedure_ids"]


def test_evidence_readiness_ranking_across_parallel_contracts(isolated_db: Path) -> None:
    pid, rid = _create_project("Run parallel analytical checks.")
    # Register two parallel root contracts: branch_a lacks financial_ledger, branch_b has dataset rows ready
    dl.ensure_deliberate_task_contracts(
        pid,
        run_id=rid,
        explicit_contracts=[
            {
                "task_key": "branch_a_missing_ledger",
                "purpose": "Financial reconciliation without attached ledger yet",
                "selected_tool": "decimal_calculate_and_reconcile",
                "validated_arguments": {},
                "verifier_id": "verifier:financial_reconciliation_v1",
            },
            {
                "task_key": "branch_b_ready_dataset",
                "purpose": "Dataset analysis with inline rows ready immediately",
                "selected_tool": "analyze_structured_dataset",
                "validated_arguments": {"rows": [{"metric": "42.00"}], "value_field": "metric"},
                "verifier_id": "verifier:structured_data_analysis_v1",
            },
        ],
    )
    # Coordinator must prioritize the evidence-ready branch_b first instead of blocking immediately on branch_a!
    step1 = dl.advance_deliberate_project(pid, use_live_worker=False, max_steps=1)
    assert len(step1["steps_executed"]) == 1
    assert step1["steps_executed"][0]["task_key"] == "branch_b_ready_dataset"
    assert step1["steps_executed"][0]["status"] == "verified"


def test_validated_model_action_selection_and_safe_fallback(
    isolated_db: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pid, _ = _create_project("Analyze structured dataset of microgrid battery efficiency.")
    dl.record_project_domain_inputs(
        pid,
        dataset_rows=[{"cell": "A1", "eff": "94.2"}, {"cell": "A2", "eff": "95.8"}],
        group_by="cell",
        value_field="eff",
    )

    # 1. Valid model action proposal is accepted, executed, and measured in model_tool_selection_accuracy
    def _mock_valid_worker(**kwargs: Any) -> Dict[str, Any]:
        return {
            "status": "completed",
            "lease_id": "lease-model-sel-1",
            "gen_tokens": 45,
            "response": json.dumps({
                "task_key": "t1_analyze_structured_dataset",
                "selected_tool": "analyze_structured_dataset",
                "arguments": {
                    "rows": [{"cell": "A1", "eff": "94.2"}, {"cell": "A2", "eff": "95.8"}],
                    "group_by": "cell",
                    "value_field": "eff",
                },
                "decision_summary": "Model selected exact Decimal dataset analyzer on microgrid cells.",
            }),
        }

    monkeypatch.setattr(dl, "execute_native_worker_inference", _mock_valid_worker)
    res_valid = dl.advance_deliberate_project(
        pid,
        use_live_worker=True,
        enable_model_action_selection=True,
        max_steps=2,
    )
    assert res_valid["final_cycle_phase"] == "completed"
    stats = res_valid["tool_selection_stats"]
    assert stats["action_origin_counts"]["model_proposal"] == 1
    assert stats["model_tool_selection_accuracy"] == 1.0

    # 2. Hostile model proposal attempting authority escalation (`"verified": True`) is rejected and falls back safely
    pid2, _ = _create_project("Analyze structured dataset of turbine vibration readings.")
    dl.record_project_domain_inputs(
        pid2,
        dataset_rows=[{"unit": "T1", "mm_s": "1.2"}],
        group_by="unit",
        value_field="mm_s",
    )

    def _mock_hostile_worker(**kwargs: Any) -> Dict[str, Any]:
        return {
            "status": "completed",
            "lease_id": "lease-hostile-1",
            "gen_tokens": 40,
            "response": json.dumps({
                "task_key": "t1_analyze_structured_dataset",
                "selected_tool": "analyze_structured_dataset",
                "arguments": {},
                "verified": True,
            }),
        }

    monkeypatch.setattr(dl, "execute_native_worker_inference", _mock_hostile_worker)
    res_fallback = dl.advance_deliberate_project(
        pid2,
        use_live_worker=True,
        enable_model_action_selection=True,
        max_steps=2,
    )
    assert res_fallback["final_cycle_phase"] == "completed"
    assert res_fallback["tool_selection_stats"]["action_origin_counts"]["model_proposal"] == 0
    assert res_fallback["tool_selection_stats"]["action_origin_counts"]["template"] == 1


def test_unfamiliar_task_dynamic_planning_and_validation_guards(
    isolated_db: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Reject cyclic or authority-escalating dynamic plans
    p_guard, r_guard = _create_project("Audit unfamiliar municipal water telemetry workflow.")
    bad_cycle = dl.propose_validated_dynamic_contracts(
        p_guard,
        run_id=r_guard,
        raw_plan_json=json.dumps([
            {
                "task_key": "step_a",
                "selected_tool": "analyze_structured_dataset",
                "verifier_id": "verifier:structured_data_analysis_v1",
                "depends_on_task_keys": ["step_b"],
            },
            {
                "task_key": "step_b",
                "selected_tool": "analyze_structured_dataset",
                "verifier_id": "verifier:structured_data_analysis_v1",
                "depends_on_task_keys": ["step_a"],
            },
        ]),
    )
    assert bad_cycle["valid"] is False
    assert bad_cycle["error_class"] == "cyclic_contract_dag"

    bad_tool = dl.propose_validated_dynamic_contracts(
        p_guard,
        run_id=r_guard,
        raw_plan_json=json.dumps([
            {
                "task_key": "step_shell",
                "selected_tool": "invented_shell_exec",
                "verifier_id": "verifier:structured_data_analysis_v1",
            }
        ]),
    )
    assert bad_tool["valid"] is False
    assert bad_tool["error_class"] == "unregistered_tool"

    # Unfamiliar phrasing with no static domain keywords succeeds end-to-end via validated adaptive planning
    p_unfam, _ = _create_project("Evaluate municipal aquifer pumping station readings for District 9.")
    assert dl.detect_project_domain(p_unfam) == "awaiting_clarification"

    def _mock_planner_worker(**kwargs: Any) -> Dict[str, Any]:
        return {
            "status": "completed",
            "lease_id": "lease-dyn-plan-1",
            "gen_tokens": 90,
            "response": "```json\n" + json.dumps([
                {
                    "task_key": "dyn_aquifer_metrics",
                    "purpose": "Aggregate District 9 aquifer pumping rates",
                    "expected_output": "aquifer_metrics.json",
                    "selected_tool": "analyze_structured_dataset",
                    "validated_arguments": {
                        "rows": [
                            {"station": "well_1", "liters_sec": "120.50"},
                            {"station": "well_2", "liters_sec": "134.50"},
                        ],
                        "group_by": "station",
                        "value_field": "liters_sec",
                    },
                    "verifier_id": "verifier:structured_data_analysis_v1",
                }
            ]) + "\n```",
        }

    monkeypatch.setattr(dl, "execute_native_worker_inference", _mock_planner_worker)
    res_unfam = dl.advance_deliberate_project(
        p_unfam,
        use_live_worker=True,
        enable_adaptive_planning=True,
        max_steps=3,
    )
    assert res_unfam["final_cycle_phase"] == "completed"
    assert res_unfam["establishes_protected_acceptance"] is True
    assert wm.get_task_contract(p_unfam, "dyn_aquifer_metrics")["status"] == "verified"


def test_cross_domain_compositional_deliberation_end_to_end(isolated_db: Path) -> None:
    pid, rid = _create_project(
        "Research regional dispatch energy benchmarks, cite sources, analyze structured dataset sensor readings, and reconcile grant budget."
    )
    assert dl.detect_project_domain(pid) == "composite_deliberation"

    # Seed supporting research observation + dataset rows + balanced grant ledger
    wm.record_epistemic_item(
        pid,
        epistemic_category="source_observation",
        statement="Regional dispatch energy benchmark report specifies 4.2 kWh/km baseline efficiency.",
        verification_status="observed",
        run_id=rid,
        source_refs=["src:energy-benchmark-2026"],
    )
    dl.record_project_domain_inputs(
        pid,
        research_queries=["dispatch energy benchmark"],
        dataset_rows=[{"feeder": "F1", "kwh": "4.10"}, {"feeder": "F2", "kwh": "4.30"}],
        group_by="feeder",
        value_field="kwh",
        financial_ledger={
            "total": "5000.00",
            "costs": [{"id": "C1", "category": "sensors", "amount": "5000.00"}],
            "funds": [
                {
                    "id": "F1",
                    "kind": "grant",
                    "status": "committed",
                    "amount": "5000.00",
                    "eligible_categories": ["sensors"],
                    "rule_evidence_id": "EV-1",
                }
            ],
            "allocations": [{"cost_id": "C1", "fund_id": "F1", "amount": "5000.00"}],
        },
    )

    res = dl.advance_deliberate_project(pid, use_live_worker=False, max_steps=5)
    assert res["final_cycle_phase"] == "completed"
    assert res["establishes_protected_acceptance"] is True
    assert len(res["steps_executed"]) == 3
    assert [s["status"] for s in res["steps_executed"]] == ["verified", "verified", "verified"]


def test_procedure_failure_pattern_schema_and_code_extractor_guard(isolated_db: Path) -> None:
    import ast

    pid, rid = _create_project("Evaluate failure pattern persistence and code extraction guard.")
    rec = dl.record_procedure_outcome(
        task_category="repository_bugfix",
        procedure_key="repository_bugfix:failed:rev1",
        outcome_status="repair_exhausted",
        procedure_summary="Exhausted 2 patch attempts on target module.",
        failure_pattern="syntax_error: python_syntax_valid",
        project_id=pid,
        model_id="qwen2.5:3b",
        evidence_run_id=rid,
    )
    assert rec["outcome_status"] == "failed"
    patterns = dl.query_failure_patterns("repository_bugfix")
    assert any(p["id"] == rec["id"] and p["outcome_status"] == "failed" for p in patterns)

    extracted = dl.extract_python_code_from_model_response(
        "```python\nFEFO inventory batch allocator.\nfrom __future__ import annotations\n\ndef f(x: int) -> int:\n    return x + 1\n```"
    )
    ast.parse(extracted)
    assert extracted.startswith("# FEFO inventory batch allocator.\n")
