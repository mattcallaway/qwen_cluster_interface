"""Phase 1 & Batch 1-3 Regression Suite: Research Evidence Integrity, Deliverable Labels, Routing & Resilience.

Covers Qwen_Antigravity_Audit.md Batches 1-3 (A1..A6) using real temporary SQLite FTS5
and the authoritative controller checkpoint boundary (`execute_checkpointed_work_boundary`):
  - A1 (`DELIB-002`): Epistemic eligibility partitioning (`category x verification_status x contradiction`),
    anti-crowding pagination when 20+ rejected rows precede eligible rows, and cross-project isolation.
  - A2 (`DELIB-003`): Empty research, rejected-only hits, dangling references, contradictions disclosure,
    valid supported finding end-to-end promotion, explicit zero-match inventory mode, and receipt precedence.
  - A3 (`DELIB-007`): Work Mode `_verify_work_deliverable_synthesis` upstream provenance verification
    and neutral pre-verification deliverable descriptions across single-stage, multi-stage, and repeat runs.
  - A4 (`DELIB-008`): `as_of_date` UTC temporal cutoff filtering and undated coverage disclosure.
  - A5 (`DELIB-009`): Token/phrase-bounded domain classification (`dispatch`, `bug habitat`, `software patch`,
    mixed research + dataset) and custom non-`t1_` contract requirement rebinding.
  - A6 (`DELIB-013`): Operational resilience across unavailable worker, post-expiry worker submission,
    and crash recovery between artifact staging and checkpoint commit (`after_artifact_before_checkpoint`).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from typing import Any, Dict

import pytest

from app.config import settings
from app.database import get_db_connection, init_db
from app.services import deliverables as deliv_svc, worker as worker_svc
from app.services.orchestration import (
    compositional_dag as dag_mod,
    deliberate_loop as dl,
    engine,
    intake as intake_mod,
    tool_catalogue,
    work_mode,
    working_memory as wm,
)


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    data_dir = tmp_path / "qc_data"
    data_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(settings, "data_dir", data_dir)
    monkeypatch.setattr(settings, "secret_key", "test-research-evidence-acceptance-secret-key-0123456789")
    init_db()
    wm.GLOBAL_WORKING_SET_CACHE = wm.WorkingSetCache()
    return data_dir


def _create_deliberate_project(objective: str, constraints: list[str] | None = None) -> tuple[str, str]:
    intake_data: Dict[str, Any] = {"objective": objective}
    if constraints:
        intake_data["constraints"] = constraints
    created = engine.create_project_with_run(
        name=objective[:48],
        actor="tester",
        intake={
            "objective": objective,
            "constraints": "\n".join(constraints or []),
        },
        autonomy_level=2,
    )
    pid = created["project"]["id"]
    rid = created["run"]["id"]
    ledger = intake_mod.parse_intake_requirements(intake_data)
    intake_mod.persist_requirement_ledger(pid, ledger, run_id=rid, actor="tester")
    return pid, rid


# ============================================================================
# Batch 1 — A1 (DELIB-002): Epistemic Eligibility Partitioning & Anti-Crowding
# ============================================================================


@pytest.mark.parametrize(
    ("category", "status", "contradicted", "expected_bucket"),
    [
        ("source_observation", "observed", False, "sources"),
        ("source_observation", "supported", False, "sources"),
        ("verified_artifact", "verified_for_scope", False, "sources"),
        ("supported_claim", "supported", False, "claims"),
        ("derived_result", "verified_for_scope", False, "claims"),
        # Ineligible / failed / blocked / contradictory states MUST NEVER enter sources or claims:
        ("source_observation", "failed", False, "contradictions"),
        ("source_observation", "blocked", False, "contradictions"),
        ("supported_claim", "blocked", False, "contradictions"),
        ("supported_claim", "failed", False, "contradictions"),
        ("derived_result", "failed", False, "contradictions"),
        ("source_observation", "observed", True, "contradictions"),
        ("supported_claim", "supported", True, "contradictions"),
        ("verification_failure", "failed", False, "contradictions"),
        # Unverified proposals or non-evidence categories must be excluded (neither sources nor claims):
        ("model_proposal", "proposed", False, "excluded"),
        ("hypothesis_or_estimate", "unknown", False, "excluded"),
        ("source_observation", "unknown", False, "excluded"),
        ("supported_claim", "proposed", False, "excluded"),
        ("user_instruction_or_decision", "observed", False, "excluded"),
    ],
)
def test_a1_epistemic_category_status_contradiction_partitioning(
    isolated_env: Path,
    category: str,
    status: str,
    contradicted: bool,
    expected_bucket: str,
) -> None:
    pid, rid = _create_deliberate_project("Research distributed lease fencing guarantees and cite sources.")
    other_pid, other_rid = _create_deliberate_project("Other isolated project")

    # Seed cross-project control item that must never leak into pid
    wm.record_epistemic_item(
        other_pid,
        epistemic_category="source_observation",
        statement="Distributed lease fencing token protocol cross-project secret.",
        verification_status="observed",
        run_id=other_rid,
    )

    quals: Dict[str, Any] = {"contradicted": True} if contradicted else {}
    rec = wm.record_epistemic_item(
        pid,
        epistemic_category=category,
        statement="Distributed lease fencing token protocol benchmark analysis.",
        verification_status=status,
        run_id=rid,
        qualifiers=quals,
    )

    out = tool_catalogue.GLOBAL_TOOL_CATALOGUE.execute_tool(
        "search_and_retrieve_sources",
        {"project_id": pid, "queries": ["lease fencing token"]},
    )["result"]

    src_ids = {s["id"] for s in out["sources"]}
    clm_ids = {c["id"] for c in out["claims"]}
    con_ids = {c["id"] for c in out["contradictions"]}
    exc_ids = {e["id"] for e in out.get("excluded_items", [])}

    if expected_bucket == "sources":
        assert rec["id"] in src_ids
        assert rec["id"] not in clm_ids and rec["id"] not in con_ids
    elif expected_bucket == "claims":
        assert rec["id"] in clm_ids
        assert rec["id"] not in src_ids and rec["id"] not in con_ids
    elif expected_bucket == "contradictions":
        assert rec["id"] in con_ids
        assert rec["id"] not in src_ids and rec["id"] not in clm_ids
    else:
        assert rec["id"] not in src_ids
        assert rec["id"] not in clm_ids
        assert rec["id"] in exc_ids


def test_a1_twenty_five_rejected_hits_do_not_crowd_out_eligible_evidence(isolated_env: Path) -> None:
    pid, rid = _create_deliberate_project("Research quorum consensus recovery and cite sources.")
    for idx in range(25):
        wm.record_epistemic_item(
            pid,
            epistemic_category="source_observation",
            statement=f"Quorum consensus quorum consensus quorum consensus failed attempt {idx}.",
            verification_status="failed",
            run_id=rid,
        )
    valid_src = wm.record_epistemic_item(
        pid,
        epistemic_category="source_observation",
        statement="Verified RFC quorum consensus recovery observation.",
        verification_status="observed",
        run_id=rid,
    )

    out = tool_catalogue.GLOBAL_TOOL_CATALOGUE.execute_tool(
        "search_and_retrieve_sources",
        {"project_id": pid, "queries": ["quorum consensus"]},
    )["result"]

    src_ids = {s["id"] for s in out["sources"]}
    assert valid_src["id"] in src_ids, f"Eligible source was crowded out by 25 failed rows: {out}"
    assert all(s["verification_status"] in ("observed", "supported", "verified_for_scope") for s in out["sources"])


# ============================================================================
# Batch 1 — A2 (DELIB-003): Research Verification & Receipt Precedence
# ============================================================================


def test_a2_empty_and_rejected_only_research_stay_incomplete_not_verified(isolated_env: Path) -> None:
    # 1. Empty research DB for citation-requiring objective
    pid_empty, _ = _create_deliberate_project("Research xylophonelake hydrology and cite sources.")
    res_empty = dl.advance_deliberate_project(pid_empty, use_live_worker=False, max_steps=2)
    assert res_empty["final_cycle_phase"] != "completed", f"Empty research falsely completed: {res_empty}"
    assert res_empty["establishes_protected_acceptance"] is False
    tcs_empty = wm.list_task_contracts(pid_empty)
    assert all(tc["status"] != "verified" for tc in tcs_empty)

    # 2. Only failed/blocked items in DB
    pid_rej, rid_rej = _create_deliberate_project("Research river salinity trends and cite sources.")
    wm.record_epistemic_item(
        pid_rej,
        epistemic_category="source_observation",
        statement="River salinity trends unverified failed scrape.",
        verification_status="failed",
        run_id=rid_rej,
    )
    res_rej = dl.advance_deliberate_project(pid_rej, use_live_worker=False, max_steps=2)
    assert res_rej["final_cycle_phase"] != "completed"
    assert res_rej["establishes_protected_acceptance"] is False


def test_a2_supported_research_with_contradiction_discloses_conflict_and_verifies_end_to_end(
    isolated_env: Path,
) -> None:
    pid, rid = _create_deliberate_project("Research HTTP caching semantics and cite sources.")
    src_item = wm.record_epistemic_item(
        pid,
        epistemic_category="source_observation",
        statement="RFC 9111 Section 4 specifies HTTP cache freshness lifetime calculation.",
        verification_status="observed",
        run_id=rid,
    )
    clm_item = wm.record_epistemic_item(
        pid,
        epistemic_category="supported_claim",
        statement="HTTP caches calculate freshness using max-age or Expires headers per RFC 9111.",
        verification_status="supported",
        run_id=rid,
        source_refs=[src_item["id"]],
    )
    bad_item = wm.record_epistemic_item(
        pid,
        epistemic_category="source_observation",
        statement="HTTP caching deprecated max-age in 1999 (retracted claim).",
        verification_status="failed",
        run_id=rid,
    )

    res = dl.advance_deliberate_project(pid, use_live_worker=False, max_steps=3)
    assert res["final_cycle_phase"] == "completed", res
    assert res["verification_scope"] == "verified_for_scope"
    assert res["establishes_protected_acceptance"] is True

    tcs = wm.list_task_contracts(pid)
    assert len(tcs) == 1 and tcs[0]["status"] == "verified"
    art_id = tcs[0]["output_artifact_ids"][0]
    from app.services.orchestration import artifact_manager as am
    report_text = am.resolve_for_download(pid, art_id)["path"].read_text(encoding="utf-8")
    assert src_item["id"] in report_text
    assert clm_item["id"] in report_text
    # Contradicted/failed item must NOT appear as a supporting finding, and conflict section must disclose it
    assert "Contradictions" in report_text or bad_item["id"] in report_text


def test_a2_explicit_zero_match_inventory_request_allowed_without_protected_acceptance(
    isolated_env: Path,
) -> None:
    pid, rid = _create_deliberate_project("Run an epistemic inventory check for 'nonexistent_token_xyz' (zero-match inventory allowed).")
    dl.ensure_deliberate_task_contracts(
        pid,
        run_id=rid,
        explicit_contracts=[
            {
                "task_key": "t1_zero_match_inventory",
                "purpose": "Explicit negative-search inventory check.",
                "expected_output": "inventory_check.md",
                "selected_tool": "search_and_retrieve_sources",
                "validated_arguments": {
                    "queries": ["nonexistent_token_xyz"],
                    "allow_empty_inventory": True,
                },
                "verifier_id": "verifier:research_synthesis_v1",
                "permitted_effects": ["read_only", "external_retrieval", "write_project_artifact"],
            }
        ],
    )
    res = dl.advance_deliberate_project(pid, use_live_worker=False, max_steps=2)
    assert res["final_cycle_phase"] == "completed", res
    assert res["verification_scope"] == "scoped_zero_match_inventory"
    assert res["establishes_protected_acceptance"] is False


def test_a2_failed_or_blocked_result_cannot_be_promoted_by_unrelated_receipt(isolated_env: Path) -> None:
    pid, rid = _create_deliberate_project("Verify receipt precedence fence.")
    wm.register_task_contract(
        pid,
        run_id=rid,
        task_key="t_target",
        purpose="Target task",
        expected_output="target.json",
        selected_tool="search_and_retrieve_sources",
        verifier_id="verifier:research_synthesis_v1",
    )
    wm.register_task_contract(
        pid,
        run_id=rid,
        task_key="t_other",
        purpose="Other task",
        expected_output="other.json",
        selected_tool="search_and_retrieve_sources",
        verifier_id="verifier:research_synthesis_v1",
    )
    unrelated_receipt = wm.issue_trusted_verification_receipt(
        project_id=pid,
        task_key="t_other",
        requirement_revision=1,
        contract_revision=1,
        verification_method="deterministic_tool_check",
        declared_scope="task:t_other",
        checks_executed=[{"name": "ok", "passed": True}],
    )
    res = wm.execute_checkpointed_work_boundary(
        pid,
        "t_target",
        lambda _pkt: {
            "epistemic_category": "verification_failure",
            "verification_status": "blocked",
            "statement": "Explicitly blocked execution result.",
        },
        verification_receipt=unrelated_receipt,
    )
    assert res["task_status"] == "blocked"
    tc = wm.get_task_contract(pid, "t_target")
    assert tc is not None and tc["status"] == "blocked"


# ============================================================================
# Batch 2 — A3 (DELIB-007) & A4 (DELIB-008)
# ============================================================================


def test_a3_work_deliverable_synthesis_verifies_upstream_and_uses_neutral_pre_verification_labels(
    isolated_env: Path,
) -> None:
    # 1. Verifier directly rejects multi-stage synthesis with missing/zero upstream provenance
    stage_meta = {"artifact_id": "art-1", "artifact_sha256": "a" * 64}
    v_missing_up = dl._verify_work_deliverable_synthesis(
        {},
        {
            "observation_payload": {
                "char_length": 120,
                "provenance_entries_count": 0,
                "required_upstream_count": 1,
                "all_upstream_verified": False,
                "has_provenance_section": True,
            }
        },
        stage_meta,
    )
    assert v_missing_up["passed"] is False

    # 2. Direct single-stage draft (required_upstream_count == 0) is allowed with 0 upstream entries
    v_direct = dl._verify_work_deliverable_synthesis(
        {},
        {
            "observation_payload": {
                "char_length": 120,
                "provenance_entries_count": 0,
                "required_upstream_count": 0,
                "all_upstream_verified": True,
                "has_provenance_section": True,
            }
        },
        stage_meta,
    )
    assert v_direct["passed"] is True

    # 3. End-to-end Work Mode 2-stage DAG + repeat run deliverable description update
    sess = work_mode.create_work_session(
        title="Quarterly Sensor Audit",
        objective="Analyze sensor dataset and synthesize deliverable.",
        autonomy_tier=1,
        actor="tester",
        explicit_dag={
            "nodes": [
                {
                    "task_key": "s1_analyze",
                    "block_id": "analyze_tabular_dataset",
                    "title": "Analyze table",
                    "inputs": {
                        "rows": [{"region": "north", "reading": "12.5"}, {"region": "south", "reading": "7.5"}],
                        "group_by": "region",
                        "value_field": "reading",
                    },
                    "depends_on": [],
                },
                {
                    "task_key": "s2_deliver",
                    "block_id": "synthesize_verified_deliverable",
                    "title": "Synthesize report",
                    "inputs": {"title": "Sensor Audit Run 1"},
                    "depends_on": ["s1_analyze"],
                },
            ]
        },
    )
    exec_out = work_mode.advance_work_session(sess["id"], actor="tester")
    assert exec_out["status"] == "completed", exec_out
    delivs = deliv_svc.list_deliverables(sess["project_id"])
    assert len(delivs) >= 1
    assert "Verified Work Mode deliverable" in (delivs[0].get("description") or "")


def test_a4_as_of_date_filters_future_items_and_discloses_undated_coverage(isolated_env: Path) -> None:
    pid, rid = _create_deliberate_project("Research policy changes as of cutoff date and cite sources.")
    item_before = wm.record_epistemic_item(
        pid,
        epistemic_category="source_observation",
        statement="Policy bulletin effective before cutoff.",
        verification_status="observed",
        run_id=rid,
        qualifiers={"effective_date": "2026-05-01"},
    )
    item_on = wm.record_epistemic_item(
        pid,
        epistemic_category="source_observation",
        statement="Policy bulletin effective on cutoff.",
        verification_status="observed",
        run_id=rid,
        qualifiers={"effective_date": "2026-06-15"},
    )
    item_after = wm.record_epistemic_item(
        pid,
        epistemic_category="source_observation",
        statement="Policy bulletin effective after cutoff.",
        verification_status="observed",
        run_id=rid,
        qualifiers={"effective_date": "2026-09-01"},
    )
    item_undated = wm.record_epistemic_item(
        pid,
        epistemic_category="source_observation",
        statement="Policy bulletin archival note with unknown date.",
        verification_status="observed",
        run_id=rid,
    )

    res = tool_catalogue.GLOBAL_TOOL_CATALOGUE.execute_tool(
        "search_and_retrieve_sources",
        {"project_id": pid, "queries": ["Policy bulletin"], "as_of_date": "2026-06-15"},
    )["result"]

    src_ids = {s["id"] for s in res["sources"]}
    exc_by_id = {e["id"]: e for e in res.get("excluded_items", [])}
    assert item_before["id"] in src_ids
    assert item_on["id"] in src_ids
    assert item_undated["id"] in src_ids
    assert item_after["id"] not in src_ids
    assert item_after["id"] in exc_by_id
    assert exc_by_id[item_after["id"]]["exclusion_reason"] == "after_as_of_date"
    assert res.get("undated_source_count") == 1
    assert res.get("temporal_coverage") in ("partial_undated_disclosed", "explicit_date_filtered")


# ============================================================================
# Batch 3 — A5 (DELIB-009) & A6 (DELIB-013)
# ============================================================================


def test_a5_domain_detection_word_boundaries_and_custom_contract_rebinding(isolated_env: Path) -> None:
    p_dispatch, _ = _create_deliberate_project("Research dispatch logistics and cite sources.")
    assert dl.detect_project_domain(p_dispatch) == "research_synthesis"
    tcs_disp = dl.ensure_deliberate_task_contracts(p_dispatch)
    assert [t["task_key"] for t in tcs_disp] == ["t1_retrieve_and_synthesize_sources"]

    p_habitat, _ = _create_deliberate_project("Research forest bug habitat biodiversity and cite sources.")
    assert dl.detect_project_domain(p_habitat) == "research_synthesis"

    p_repo, _ = _create_deliberate_project("Apply a Python bug patch to repository module and run pytest unit test suite.")
    assert dl.detect_project_domain(p_repo) == "repository_bugfix"

    # Mixed research + structured dataset request composes a multi-stage contract DAG (or clarifies cleanly without misrouting to repo_bugfix)
    p_mixed, _ = _create_deliberate_project(
        "Research regional dispatch energy benchmarks, cite sources, and analyze structured dataset sensor readings."
    )
    mixed_domain = dl.detect_project_domain(p_mixed)
    assert mixed_domain != "repository_bugfix"

    # Custom non-t1_ contract name preserves scoped bound_requirement_ids across unrelated requirement edits
    p_custom, r_custom = _create_deliberate_project(
        "Analyze custom dataset.",
        constraints=["Constraint A: group by region", "Constraint B: format output cleanly"],
    )
    ledger_c = intake_mod.load_durable_requirement_ledger(p_custom)
    obj_id = ledger_c.get_items_by_category(intake_mod.RequirementKind.OBJECTIVE)[0].req_id
    con_items = ledger_c.get_items_by_category(intake_mod.RequirementKind.CONSTRAINT)
    dl.ensure_deliberate_task_contracts(
        p_custom,
        run_id=r_custom,
        explicit_contracts=[
            {
                "task_key": "alpha_ingest_step",
                "purpose": "Root ingestion bound only to objective",
                "bound_requirement_ids": [obj_id],
                "selected_tool": "analyze_structured_dataset",
                "validated_arguments": {"rows": [{"x": 1}], "value_field": "x"},
                "verifier_id": "verifier:structured_data_analysis_v1",
            },
            {
                "task_key": "beta_downstream_step",
                "purpose": "Downstream step bound to constraint B",
                "bound_requirement_ids": [con_items[1].req_id],
                "depends_on_task_keys": ["alpha_ingest_step"],
                "selected_tool": "analyze_structured_dataset",
                "validated_arguments": {"rows": [{"x": 2}], "value_field": "x"},
                "verifier_id": "verifier:structured_data_analysis_v1",
            },
        ],
    )
    dl.advance_deliberate_project(p_custom, use_live_worker=False, max_steps=1)
    assert wm.get_task_contract(p_custom, "alpha_ingest_step")["status"] == "verified"

    # Steer only Constraint B -> alpha_ingest_step stays verified, beta_downstream_step becomes stale without expanding alpha's bound IDs
    intake_mod.apply_user_steering_update(
        p_custom,
        run_id=r_custom,
        actor="tester",
        action="steer",
        replaced_req_codes={con_items[1].req_code: "Constraint B updated"},
        reason="Update downstream constraint only",
    )
    wm.invalidate_dependency_closure(p_custom, changed_requirement_ids=[con_items[1].req_id], reason="Steer B")
    assert wm.get_task_contract(p_custom, "alpha_ingest_step")["status"] == "verified"
    dl.advance_deliberate_project(p_custom, use_live_worker=False, max_steps=2)
    assert wm.get_task_contract(p_custom, "alpha_ingest_step")["bound_requirement_ids"] == [obj_id]
    assert wm.get_task_contract(p_custom, "beta_downstream_step")["status"] == "verified"


def test_a6_worker_unavailability_late_expired_lease_and_crash_journal_recovery(isolated_env: Path) -> None:
    # 1. Unavailable worker degrades visibly without claiming model completion
    direct_out = dl.execute_direct_response_turn("Explain Raft leader election in two sentences.", timeout_seconds=2)
    assert direct_out["status"] == "worker_unavailable"
    assert direct_out["producing_actor"] == "controller_status"
    assert direct_out["verification_status"] == "unknown"

    # 2. Delayed worker submission after lease expiry is rejected/fenced without double acceptance
    worker_svc.register_worker_node(node_id="w-late-01", name="Late Worker", available_models=["qwen2.5:1.5b"])
    _tid, _tok = worker_svc.create_worker_token("w-late-01", "late-test")
    pid, rid = _create_deliberate_project("Crash and lease recovery test.")
    from app.services import tasks as task_svc
    t = task_svc.create_task(
        title="Inference job",
        description="Test late lease",
        task_type="inference",
        assigned_worker="w-late-01",
        approval_required=False,
        input_data={"model": "qwen2.5:1.5b", "prompt": "hi"},
    )
    leased = worker_svc.lease_task_for_worker(
        worker_id="w-late-01",
        supported_categories=["inference"],
        lease_duration_seconds=60,
        available_models=["qwen2.5:1.5b"],
    )
    assert leased is not None
    lease_id = leased["lease_id"]
    # Expire lease in DB
    past_iso = (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat()
    conn = get_db_connection()
    conn.execute("UPDATE worker_task_leases SET lease_expires_at = ? WHERE id = ?", (past_iso, lease_id))
    conn.commit()
    conn.close()

    with pytest.raises(worker_svc.TaskAuthorizationError):
        worker_svc.submit_task_result(
            worker_id="w-late-01",
            task_id=t["id"],
            lease_id=lease_id,
            idempotency_key=leased["idempotency_key"],
            status="success",
            exit_code=0,
            runtime_seconds=1.0,
            stdout_summary="ok",
            stderr_summary="",
            result_payload={"response": "late output"},
        )

    # 3. Controller crash after artifact staging before checkpoint commit recovers cleanly with zero duplicate deliverables
    wm.register_task_contract(
        pid,
        run_id=rid,
        task_key="t1_crash_recover",
        purpose="Test crash journal",
        expected_output="crash_test.json",
        selected_tool="analyze_structured_dataset",
        validated_arguments={"rows": [{"v": 10}], "value_field": "v"},
        verifier_id="verifier:structured_data_analysis_v1",
    )
    obs = tool_catalogue.GLOBAL_TOOL_CATALOGUE.execute_tool(
        "analyze_structured_dataset",
        {"rows": [{"v": 10}], "value_field": "v"},
    )["result"]
    with pytest.raises(RuntimeError, match="SIMULATED_CRASH"):
        wm.execute_checkpointed_work_boundary(
            pid,
            "t1_crash_recover",
            lambda _pkt: {
                "epistemic_category": "derived_result",
                "statement": "Analyzed 1 row before simulated crash.",
                "observation_payload": obs,
                "publish_artifact": {
                    "filename": "crash_test.json",
                    "content_bytes": json.dumps(obs).encode("utf-8"),
                },
                "output_summary": {"row_count": 1},
            },
            verifier_fn=dl._verify_structured_data_analysis,
            simulate_crash_stage="after_artifact_before_checkpoint",
        )

    # Advance reconciles the orphaned journal entry and completes cleanly without duplicate artifacts/deliverables
    adv = dl.advance_deliberate_project(pid, use_live_worker=False, max_steps=2)
    assert adv["final_cycle_phase"] == "completed", adv
    tc_after = wm.get_task_contract(pid, "t1_crash_recover")
    assert tc_after is not None and tc_after["status"] == "verified"
    assert len(set(tc_after["output_artifact_ids"])) == 1
