"""Phases 8–10 Post-Refactor Regression, Learning Attribution & Adaptive Replanning Suite.

Ports all 16 checks from the independent follow-up diagnostic (`probe.py` against `5ba8e55`)
into native isolated-database pytest tests and adds comprehensive boundary, concurrency,
crash-recovery, paraphrase, API, and comparative learning/replanning tests across:
  - Phase 8:
    - `C1` (`DELIB-015`): Per-contract protected-acceptance obligations & DAG ancestry lookup.
    - `L1` (`DELIB-016`): Durable completion identity, revocation survival across replay/concurrency,
      crash-pending write recovery, strategy prohibition, and explicit reinstatement.
    - `M1` (`DELIB-017`): Entity-and-role semantic grounding for supplier recommendation memos.
    - `D1` (`DELIB-018`): Explicit vs omitted `as_of_date` handling (including `'2026-11-04'`),
      strict ISO-8601 date validation, `A -> B -> A` revisions, winning-quote flip, and provenance.
  - Phase 9 (`L2` / `DELIB-019`, `L3` / `DELIB-020`): Added in Phase 9 commits.
  - Phase 10 (`P10` / `DELIB-021`): Added in Phase 10 commit.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import uuid
from pathlib import Path
from typing import Any, Dict, List

from fastapi.testclient import TestClient
import pytest

from app.auth import create_session_token
from app.config import settings
from app.database import get_db_connection, init_db
from app.main import app
from app.services.orchestration import (
    artifact_manager as am,
    completion_policy as cp,
    deliberate_loop as dl,
    engine,
    intake as intake_mod,
    protected_repo_verifier,
    working_memory as wm,
)


@pytest.fixture()
def isolated_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    data_dir = tmp_path / "qc_phase8_10_data"
    data_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("QC_DATA_DIR", str(data_dir))
    monkeypatch.setenv("QC_ALLOWED_WORKSPACE_ROOTS", str(tmp_path))
    monkeypatch.setenv("QC_VERIFIER_HOLDOUT_ROOTS", str(tmp_path))
    monkeypatch.setattr(settings, "data_dir", data_dir)
    monkeypatch.setattr(settings, "secret_key", "test-phase8-10-secret-key-0123456789abcdef")
    init_db()
    wm.GLOBAL_WORKING_SET_CACHE = wm.WorkingSetCache()
    return data_dir


def _new_project(objective: str, constraints: List[str] | None = None) -> tuple[str, str]:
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


def _make_disposable_repo(base_dir: Path, *, with_holdout: bool = False, empty_holdout: bool = False, failing_holdout: bool = False) -> tuple[Path, Path | None]:
    ws = base_dir / f"repo_{uuid.uuid4().hex[:6]}"
    pkg = ws / "calc_mod"
    tests_dir = ws / "tests"
    pkg.mkdir(parents=True, exist_ok=True)
    tests_dir.mkdir(parents=True, exist_ok=True)
    (pkg / "__init__.py").write_text("from .core import add_tax\n", encoding="utf-8")
    (pkg / "core.py").write_text(
        "def add_tax(cents: int, rate_pct: int) -> int:\n"
        "    # BUG: subtracts tax instead of adding\n"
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
    if not with_holdout:
        return ws, None
    hold = base_dir / f"holdout_{uuid.uuid4().hex[:6]}"
    hold.mkdir(parents=True, exist_ok=True)
    cases = []
    if not empty_holdout:
        cases.extend([
            {
                "id": "holdout_case_1",
                "requirement_id": "req_add_tax",
                "input": {"module": "calc_mod.core", "function": "add_tax", "args": [2000, 5], "kwargs": {}},
                "expected": 999999 if failing_holdout else 2100,
            },
            {
                "id": "holdout_case_2",
                "requirement_id": "req_add_tax",
                "input": {"module": "calc_mod.core", "function": "add_tax", "args": [500, 20], "kwargs": {}},
                "expected": 999999 if failing_holdout else 600,
            },
        ])
    (hold / "holdout_cases.json").write_text(
        json.dumps({"schema": "qc.json_io_cases.v1", "cases": cases}, indent=2),
        encoding="utf-8",
    )
    return ws, hold


# ============================================================================
# C1 (DELIB-015) — Composite & Custom-Key Protected-Acceptance Consistency
# ============================================================================


class TestC1CompositeAndContractObligations:
    def test_probe_c1_policy_parity_and_reversed_or_renamed_contracts(self) -> None:
        repo_diag_tc = {
            "status": "verified",
            "verifier_id": "verifier:protected_repo_bugfix_v1",
            "task_key": "custom_repo_patch_step",
            "output_summary": {"verification_scope": "public_diagnostics_passed", "holdout_tests_run": 0},
        }
        data_tc = {
            "status": "verified",
            "verifier_id": "verifier:structured_data_analysis_v1",
            "task_key": "custom_data_step",
            "output_summary": {"row_count": 2},
        }

        # Standalone, composite (repo -> data), reversed composite (data -> repo), and custom domain
        for dom, tcs in [
            ("repository_bugfix", [repo_diag_tc]),
            ("composite_deliberation", [repo_diag_tc, data_tc]),
            ("composite_deliberation", [data_tc, repo_diag_tc]),
            ("custom_contracts", [data_tc, repo_diag_tc]),
        ]:
            out = cp.decide_deliberate_outcome(
                domain=dom,
                all_tcs=tcs,
                integ={"integration_verified": True},
                steps_executed=[],
                eff_holdout=None,
                t2_repo_summary=None,
            )
            assert out["establishes_protected_acceptance"] is False, f"Leaked acceptance in {dom}: {out}"
            assert out["should_record_learning"] is False, f"Leaked learning in {dom}: {out}"
            assert out["verification_scope"] == "public_diagnostics_passed"
            assert out["final_cycle_phase"] == "verify"
            assert any("custom_repo_patch_step" in ob for ob in out.get("open_obligations", []))

    def test_c1_stale_or_missing_receipt_and_mixed_zero_match_scope_lattice(self) -> None:
        # 1. Verified status on contract row, but receipt explicitly stale/mismatched revision -> withheld!
        stale_receipt_tc = {
            "status": "verified",
            "task_key": "t_stale_rec",
            "bound_requirement_revision": 2,
            "verifier_id": "verifier:structured_data_analysis_v1",
            "verification_receipt": {"requirement_revision": 1, "verified_status": "verified_for_scope"},
            "output_summary": {"row_count": 3},
        }
        out_stale = cp.decide_deliberate_outcome(
            domain="structured_data_analysis",
            all_tcs=[stale_receipt_tc],
            integ={"integration_verified": True},
            steps_executed=[],
            eff_holdout=None,
        )
        assert out_stale["establishes_protected_acceptance"] is False
        assert out_stale["should_record_learning"] is False
        assert out_stale["verification_scope"] == "unverified_or_stale_receipt"

        # 2. Mixed workflow: dataset (`verified_for_scope`) + research (`scoped_zero_match_inventory`)
        inv_tc = {
            "status": "verified",
            "task_key": "t_zero_inv",
            "verifier_id": "verifier:research_synthesis_v1",
            "output_summary": {"verification_scope": "scoped_zero_match_inventory", "hit_count": 0},
        }
        ok_data = {
            "status": "verified",
            "task_key": "t_ok_data",
            "verifier_id": "verifier:structured_data_analysis_v1",
            "output_summary": {"row_count": 2},
        }
        out_inv = cp.decide_deliberate_outcome(
            domain="composite_deliberation",
            all_tcs=[ok_data, inv_tc],
            integ={"integration_verified": True},
            steps_executed=[],
            eff_holdout=None,
        )
        assert out_inv["final_cycle_phase"] == "completed"
        assert out_inv["verification_scope"] == "scoped_zero_match_inventory"
        assert out_inv["establishes_protected_acceptance"] is False
        assert out_inv["should_record_learning"] is False

    def test_c1_end_to_end_renamed_composite_repo_and_dataset_execution(
        self, isolated_db: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from app.database import db_transaction
        from app.services.orchestration.common import now_iso

        fixed_code = (
            "```python\n"
            "def add_tax(cents: int, rate_pct: int) -> int:\n"
            "    return int(cents) + (int(cents) * int(rate_pct)) // 100\n"
            "```"
        )

        def _mock_repo_worker(**kw: Any) -> Dict[str, Any]:
            pid_for_lease = str(kw.get("project_id") or "")
            lid = f"lease_{uuid.uuid4().hex[:10]}"
            tid = f"task_{uuid.uuid4().hex[:10]}"
            idem = f"idem_{uuid.uuid4().hex[:10]}"
            exec_id = f"exec_{uuid.uuid4().hex[:10]}"
            ts = now_iso()
            with db_transaction() as c:
                c.execute(
                    "INSERT OR IGNORE INTO infrastructure_nodes (id, name, role, hostname, ip_address, health_status, is_enabled, created_at, updated_at) VALUES ('node-sim', 'Sim', 'vps_worker', 'localhost', '127.0.0.1', 'online', 1, ?, ?)",
                    (ts, ts),
                )
                c.execute(
                    "INSERT INTO tasks (id, title, description, task_type, status, assigned_worker, idempotency_key, project_id, created_at, updated_at) VALUES (?, 'sim', 'sim', 'inference', 'completed', 'node-sim', ?, ?, ?, ?)",
                    (tid, idem, pid_for_lease, ts, ts),
                )
                c.execute(
                    "INSERT INTO worker_task_leases (id, task_id, worker_id, idempotency_key, status, leased_at, lease_expires_at, heartbeat_at, created_at, updated_at) VALUES (?, ?, 'node-sim', ?, 'completed', ?, ?, ?, ?, ?)",
                    (lid, tid, idem, ts, ts, ts, ts, ts),
                )
                c.execute(
                    "INSERT INTO worker_executions (id, task_id, lease_id, worker_id, idempotency_key, status, exit_code, started_at, completed_at, runtime_seconds, created_at) VALUES (?, ?, ?, 'node-sim', ?, 'success', 0, ?, ?, 0.2, ?)",
                    (exec_id, tid, lid, idem, ts, ts, ts),
                )
            return {
                "status": "completed",
                "response": fixed_code,
                "lease_id": lid,
                "task_id": tid,
                "execution_id": exec_id,
                "idempotency_key": idem,
                "model": "qwen2.5:3b",
                "gen_tokens": 32,
                "prompt_tokens": 80,
                "truncated": False,
            }

        monkeypatch.setattr(dl, "execute_native_worker_inference", _mock_repo_worker)
        monkeypatch.setenv("QC_VERIFIER_HOLDOUT_ROOTS", str(tmp_path))

        t_verif = protected_repo_verifier.make_local_blackbox_isolated_transport()
        protected_repo_verifier.configure_protected_repo_verifier(
            t_verif,
            backend_kind="local_blackbox_process_isolated_oracle",
            nonproduction=True,
            allow_uncontained_test_double=True,
        )
        try:
            # Case A: Absent holdout with renamed custom keys (dataset -> repo inspect -> repo patch -> repo summary)
            ws_no_hold, _ = _make_disposable_repo(tmp_path, with_holdout=False)
            pid_a, rid_a = _new_project("Audit dataset and fix add_tax bug in calc_mod/core.py.")
            dl.record_project_domain_inputs(
                pid_a,
                workspace_path=str(ws_no_hold),
                dataset_rows=[{"item": "a", "val": "10.00"}],
                group_by="item",
                value_field="val",
            )
            dl.ensure_deliberate_task_contracts(
                pid_a,
                run_id=rid_a,
                explicit_contracts=[
                    {
                        "task_key": "stage_alpha_data",
                        "selected_tool": "analyze_structured_dataset",
                        "verifier_id": "verifier:structured_data_analysis_v1",
                        "permitted_effects": ["read_only", "deterministic_compute", "write_project_artifact"],
                    },
                    {
                        "task_key": "stage_beta_repo_inspect",
                        "depends_on_task_keys": ["stage_alpha_data"],
                        "selected_tool": "inspect_repository_workspace",
                        "verifier_id": "verifier:repo_inspection_and_reproduction_v1",
                        "permitted_effects": ["read_only", "read_scoped_workspace", "isolated_code_sandbox", "write_project_artifact"],
                    },
                    {
                        "task_key": "stage_gamma_repo_patch",
                        "depends_on_task_keys": ["stage_beta_repo_inspect"],
                        "expected_output": "renamed_candidate.diff",
                        "selected_tool": "apply_and_verify_repository_patch",
                        "verifier_id": "verifier:protected_repo_bugfix_v1",
                        "permitted_effects": ["read_only", "read_scoped_workspace", "write_scoped_workspace", "isolated_code_sandbox", "worker_inference", "write_project_artifact"],
                    },
                    {
                        "task_key": "stage_delta_repo_report",
                        "depends_on_task_keys": ["stage_gamma_repo_patch"],
                        "expected_output": "renamed_bugfix_report.md",
                        "selected_tool": "create_or_revise_artifact",
                        "verifier_id": "verifier:repo_change_summary_v1",
                        "permitted_effects": ["read_only", "write_project_artifact"],
                    },
                ],
            )

            res_no_hold = dl.advance_deliberate_project(pid_a, use_live_worker=True, max_steps=6)
            assert res_no_hold["final_cycle_phase"] == "verify"
            assert res_no_hold["verification_scope"] == "public_diagnostics_passed"
            assert res_no_hold["establishes_protected_acceptance"] is False
            assert len(dl.query_verified_procedures(res_no_hold["domain"])) == 0
            status_a = dl.build_coherent_user_status(pid_a)
            assert status_a["cycle_phase"] == "verify"
            assert status_a["run_state"] == "RUNNING"
            rep_tc = wm.get_task_contract(pid_a, "stage_delta_repo_report")
            assert rep_tc["output_summary"]["target_file"] == "calc_mod/core.py"
            rep_md = Path(am.resolve_for_download(pid_a, rep_tc["output_artifact_ids"][-1])["path"]).read_text(encoding="utf-8")
            assert "public_diagnostics_passed" in rep_md

            # Case B: Empty holdout suite (0 holdout cases) & Case C: Failing holdout suite -> BOTH block/withhold!
            for empty_flag, fail_flag in [(True, False), (False, True)]:
                ws_bad, hold_bad = _make_disposable_repo(
                    tmp_path, with_holdout=True, empty_holdout=empty_flag, failing_holdout=fail_flag
                )
                p_bad, _ = _new_project("Audit dataset and fix add_tax bug in calc_mod/core.py.")
                dl.record_project_domain_inputs(
                    p_bad,
                    workspace_path=str(ws_bad),
                    holdout_test_dir=str(hold_bad),
                    dataset_rows=[{"item": "x", "val": "5.00"}],
                    group_by="item",
                    value_field="val",
                )
                res_bad = dl.advance_deliberate_project(p_bad, use_live_worker=True, max_steps=6)
                assert res_bad["establishes_protected_acceptance"] is False
                assert len(dl.query_verified_procedures(res_bad["domain"])) == 0

            # Case D: Genuine passing 2-case holdout suite in reversed composite order -> protected acceptance True!
            ws_ok, hold_ok = _make_disposable_repo(tmp_path, with_holdout=True, empty_holdout=False, failing_holdout=False)
            pid_b, rid_b = _new_project("Fix add_tax bug with protected holdout and analyze dataset.")
            dl.record_project_domain_inputs(
                pid_b,
                workspace_path=str(ws_ok),
                holdout_test_dir=str(hold_ok),
                dataset_rows=[{"item": "b", "val": "20.00"}],
                group_by="item",
                value_field="val",
            )
            dl.ensure_deliberate_task_contracts(
                pid_b,
                run_id=rid_b,
                explicit_contracts=[
                    {
                        "task_key": "first_repo_inspect",
                        "selected_tool": "inspect_repository_workspace",
                        "verifier_id": "verifier:repo_inspection_and_reproduction_v1",
                        "permitted_effects": ["read_only", "read_scoped_workspace", "isolated_code_sandbox", "write_project_artifact"],
                    },
                    {
                        "task_key": "second_repo_patch",
                        "depends_on_task_keys": ["first_repo_inspect"],
                        "expected_output": "candidate.diff",
                        "selected_tool": "apply_and_verify_repository_patch",
                        "verifier_id": "verifier:protected_repo_bugfix_v1",
                        "permitted_effects": ["read_only", "read_scoped_workspace", "write_scoped_workspace", "isolated_code_sandbox", "worker_inference", "write_project_artifact"],
                    },
                    {
                        "task_key": "third_repo_report",
                        "depends_on_task_keys": ["second_repo_patch"],
                        "expected_output": "bugfix_report.md",
                        "selected_tool": "create_or_revise_artifact",
                        "verifier_id": "verifier:repo_change_summary_v1",
                        "permitted_effects": ["read_only", "write_project_artifact"],
                    },
                    {
                        "task_key": "fourth_dataset_summary",
                        "depends_on_task_keys": ["third_repo_report"],
                        "selected_tool": "analyze_structured_dataset",
                        "verifier_id": "verifier:structured_data_analysis_v1",
                        "permitted_effects": ["read_only", "deterministic_compute", "write_project_artifact"],
                    },
                ],
            )
            res_ok = dl.advance_deliberate_project(pid_b, use_live_worker=True, max_steps=6)
            assert res_ok["final_cycle_phase"] == "completed"
            assert res_ok["verification_scope"] == "verified_for_scope"
            assert res_ok["establishes_protected_acceptance"] is True
            status_b = dl.build_coherent_user_status(pid_b)
            assert status_b["cycle_phase"] == "completed"
            assert status_b["run_state"] == "COMPLETED"
        finally:
            protected_repo_verifier.configure_protected_repo_verifier(None)


# ============================================================================
# L1 (DELIB-016) — Durable Completion Identity, Revocation Survival & Crash Recovery
# ============================================================================


class TestL1DurableCompletionIdentityAndRevocation:
    def test_probe_l1_revocation_survives_zero_step_replay_restarts_and_concurrency(
        self, isolated_db: Path
    ) -> None:
        quotes_a = [{"supplier_id": "SUP-A", "revision": 1, "unit_price": 55, "lead_time_days": 3, "effective_date": "2026-01-01"}]
        quotes_b = [{"supplier_id": "SUP-A", "revision": 2, "unit_price": 62, "lead_time_days": 3, "effective_date": "2026-02-01"}]

        pid, _ = _new_project("Compare supplier quotes")
        first = dl.advance_deliberate_project(pid, quotes_data=quotes_a, use_live_worker=False)
        assert first["final_cycle_phase"] == "completed"
        active = dl.query_verified_procedures("supplier_option_evaluation")
        assert len(active) == 1
        proc_1 = active[0]

        # Replay BEFORE revocation: zero duplicates
        replay_pre = dl.advance_deliberate_project(pid, use_live_worker=False)
        assert len(replay_pre["steps_executed"]) == 0
        assert len(dl.query_verified_procedures("supplier_option_evaluation")) == 1

        # Revoke the sole procedure -> 0 active
        assert dl.revoke_procedure_outcome(proc_1["id"], "obsolete") is True
        assert len(dl.query_verified_procedures("supplier_option_evaluation")) == 0

        # Zero-step replay AFTER revocation + simulated restart + concurrent replays -> STILL 0 active!
        wm.GLOBAL_WORKING_SET_CACHE = wm.WorkingSetCache()
        again = dl.advance_deliberate_project(pid, use_live_worker=False)
        assert len(again["steps_executed"]) == 0
        assert len(dl.query_verified_procedures("supplier_option_evaluation")) == 0

        with ThreadPoolExecutor(max_workers=2) as pool:
            futs = [pool.submit(dl.advance_deliberate_project, pid, use_live_worker=False) for _ in range(2)]
            for f in futs:
                f.result()
        assert len(dl.query_verified_procedures("supplier_option_evaluation")) == 0

        # Changed evidence (A -> B) executes genuinely new work -> creates 1 new active record!
        res_b = dl.advance_deliberate_project(pid, quotes_data=quotes_b, use_live_worker=False)
        assert res_b["final_cycle_phase"] == "completed"
        assert len(res_b["steps_executed"]) == 3
        active_after_b = dl.query_verified_procedures("supplier_option_evaluation")
        assert len(active_after_b) == 1

        # Deliberate return to earlier content (A -> B -> A, input rev 3) executes new work -> creates new record!
        dl.revoke_procedure_outcome(active_after_b[0]["id"], "superseded_b")
        res_a_again = dl.advance_deliberate_project(pid, quotes_data=quotes_a, use_live_worker=False)
        assert res_a_again["final_cycle_phase"] == "completed"
        assert len(res_a_again["steps_executed"]) == 3
        active_after_aba = dl.query_verified_procedures("supplier_option_evaluation")
        assert len(active_after_aba) == 1

        # Verify historical rows preserved (2 revoked + 1 active = 3 distinct logical completion identities)
        all_rows = dl.query_verified_procedures("supplier_option_evaluation", include_revoked=True)
        assert len(all_rows) == 3
        comp_ids = {r.get("completion_identity") for r in all_rows}
        assert len(comp_ids) == 3 and "" not in comp_ids

    def test_l1_crash_between_task_completion_and_learning_recovers_pending_write(
        self, isolated_db: Path
    ) -> None:
        quotes = [{"supplier_id": "SUP-A", "revision": 1, "unit_price": 55, "lead_time_days": 3, "effective_date": "2026-01-01"}]
        pid, _ = _new_project("Compare supplier quotes for crash recovery")
        dl.advance_deliberate_project(pid, quotes_data=quotes, use_live_worker=False)

        # Simulate crash that occurred right BEFORE procedure_outcome_registry commit (while tasks are all verified!)
        conn = get_db_connection()
        try:
            conn.execute("DELETE FROM procedure_outcome_registry WHERE project_id = ?", (pid,))
            conn.commit()
        finally:
            conn.close()
        assert len(dl.query_verified_procedures("supplier_option_evaluation")) == 0

        # Zero-step resume MUST recover the missing pending learning write (proving no naive `if steps_executed:` skip!)
        recovered = dl.advance_deliberate_project(pid, use_live_worker=False)
        assert len(recovered["steps_executed"]) == 0
        assert len(dl.query_verified_procedures("supplier_option_evaluation")) == 1

    def test_l1_strategy_prohibition_vs_single_outcome_revocation_and_reinstatement(
        self, isolated_db: Path
    ) -> None:
        from app.services.orchestration import procedure_learning as pl

        quotes = [{"supplier_id": "SUP-Z", "revision": 1, "unit_price": 40, "lead_time_days": 4, "effective_date": "2026-01-01"}]
        p1, _ = _new_project("Compare supplier quotes project 1")
        dl.advance_deliberate_project(p1, quotes_data=quotes, use_live_worker=False)
        proc = dl.query_verified_procedures("supplier_option_evaluation")[0]

        # Prohibit entire strategy (`supplier_option_evaluation:rev1`) -> blocks even a DIFFERENT project p2 from emitting!
        assert pl.revoke_procedure_outcome(proc["id"], "prohibit_bad_strategy", prohibit_strategy=True) is True
        p2, _ = _new_project("Compare supplier quotes project 2")
        dl.advance_deliberate_project(p2, quotes_data=quotes, use_live_worker=False)
        assert len(dl.query_verified_procedures("supplier_option_evaluation")) == 0

        # Explicit reinstatement restores eligibility
        assert pl.reinstate_procedure_outcome(proc["id"], "Reviewed and reinstated by operator") is True
        active = dl.query_verified_procedures("supplier_option_evaluation")
        assert len(active) == 1 and active[0]["id"] == proc["id"]



# ============================================================================
# M1 (DELIB-017) — Contradictory Supplier Memo Grounding & Role Attribution
# ============================================================================


class TestM1SemanticMemoGroundingAndContradictions:
    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            # 4 baseline controls
            ("I recommend SUP-A at USD 550.00 based on the quoted delivery terms.", True),
            ("I recommend SUP-A at USD 1550.00 based on the quoted delivery terms.", False),
            ("I recommend SUP-AB at USD 550.00 based on the quoted delivery terms.", False),
            ("I recommend SUP-A at USD 550.99 based on the quoted delivery terms.", False),
            # 2 probe M1 failures
            ("I recommend SUP-A. Its total is $770.00. The budget is $550.00 based on the quoted delivery terms.", False),
            ("I recommend SUP-A at USD 550.00. The final total for that supplier is USD 990.00 based on the quoted delivery terms.", False),
            # Unseen paraphrases, reversed attribution & cross-sentence contradictions
            ("At a total cost of $770.00, we select SUP-A because it stays within our $550.00 allowance.", False),
            ("While $550.00 was SUP-B's bid, we recommend SUP-A at $770.00 for faster shipping.", False),
            ("We choose SUP-A for this deployment. Overall outlay comes to 825.00 USD under the 550.00 USD target.", False),
            ("I recommend SUP-A (Revision 9) at USD 550.00 based on the quoted delivery terms.", False),
            # Correct header with false body
            (
                "# Supplier Selection Recommendation (Requirement Revision 1)\n\n"
                "## Recommended Option\n"
                "- **Recommended Supplier**: `SUP-A` (Revision 2)\n"
                "- **Verified Total Cost**: **$550.00**\n\n"
                "## Synthesis Memo (authenticated_worker_model)\n"
                "We recommend SUP-A (Revision 2) whose final total is $990.00 against the $550.00 budget.\n",
                False,
            ),
            # Valid multi-amount comparison with budget, unit price, competing suppliers & thousands separators
            (
                "We recommend SUP-A (Revision 2) at a total cost of $550.00 ($55.00 per unit for 10 units), "
                "staying well below the $1,000.00 maximum budget ceiling, whereas SUP-B ($680.00) was slower "
                "and SUP-C ($490.00) was disqualified due to missing ISO-27001.",
                True,
            ),
            # False overage claim on feasible competing supplier ($680 < $1,000 ceiling, so "exceeded budget by $250" is false!)
            (
                "We recommend SUP-A (Revision 2) at $550.00, while SUP-B exceeded the maximum budget of $1,000.00 by $250.00.",
                False,
            ),
        ],
    )
    def test_probe_m1_and_paraphrase_matrix(self, text: str, expected: bool) -> None:
        facts = {
            "expected_supplier": "SUP-A",
            "expected_total_cost": "550.00",
            "expected_revision": 2,
            "disqualified_ids": ["SUP-C"],
            "all_option_costs": {"SUP-A": "550.00", "SUP-B": "680.00", "SUP-C": "490.00"},
            "max_budget": "1000.00",
        }
        checks = cp.evaluate_recommendation_memo_grounding(text, facts)
        actual = bool(checks) and all(c["passed"] for c in checks)
        assert actual is expected, f"Expected {expected} for {text!r}, got checks={checks}"

    def test_m1_successful_repair_and_exhausted_repair_create_no_false_receipt_or_learning(
        self, isolated_db: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        quotes = [
            {"supplier_id": "SUP-A", "revision": 2, "unit_price": "55.00", "delivery_days": 5, "effective_date": "2026-01-01"},
            {"supplier_id": "SUP-B", "revision": 1, "unit_price": "68.00", "delivery_days": 9, "effective_date": "2026-01-01"},
        ]

        from app.database import db_transaction
        from app.services.orchestration.common import now_iso

        def _make_worker_stub(response_fn):
            def _stub(**kw: Any) -> Dict[str, Any]:
                pid_for_lease = str(kw.get("project_id") or "")
                lid = f"lease_m1_{uuid.uuid4().hex[:10]}"
                tid = f"task_m1_{uuid.uuid4().hex[:10]}"
                idem = f"idem_m1_{uuid.uuid4().hex[:10]}"
                exec_id = f"exec_m1_{uuid.uuid4().hex[:10]}"
                ts = now_iso()
                with db_transaction() as c:
                    c.execute(
                        "INSERT OR IGNORE INTO infrastructure_nodes (id, name, role, hostname, ip_address, health_status, is_enabled, created_at, updated_at) VALUES ('node-sim', 'Sim', 'vps_worker', 'localhost', '127.0.0.1', 'online', 1, ?, ?)",
                        (ts, ts),
                    )
                    c.execute(
                        "INSERT INTO tasks (id, title, description, task_type, status, assigned_worker, idempotency_key, project_id, created_at, updated_at) VALUES (?, 'sim', 'sim', 'inference', 'completed', 'node-sim', ?, ?, ?, ?)",
                        (tid, idem, pid_for_lease, ts, ts),
                    )
                    c.execute(
                        "INSERT INTO worker_task_leases (id, task_id, worker_id, idempotency_key, status, leased_at, lease_expires_at, heartbeat_at, created_at, updated_at) VALUES (?, ?, 'node-sim', ?, 'completed', ?, ?, ?, ?, ?)",
                        (lid, tid, idem, ts, ts, ts, ts, ts),
                    )
                    c.execute(
                        "INSERT INTO worker_executions (id, task_id, lease_id, worker_id, idempotency_key, status, exit_code, started_at, completed_at, runtime_seconds, created_at) VALUES (?, ?, ?, 'node-sim', ?, 'success', 0, ?, ?, 0.2, ?)",
                        (exec_id, tid, lid, idem, ts, ts, ts),
                    )
                return {
                    "status": "completed",
                    "response": response_fn(),
                    "lease_id": lid,
                    "task_id": tid,
                    "execution_id": exec_id,
                    "idempotency_key": idem,
                    "model": "qwen2.5:3b",
                    "gen_tokens": 28,
                    "prompt_tokens": 90,
                    "truncated": False,
                }
            return _stub

        # 1. Exhausted repair: both attempts emit contradictory "$770 total / $550 budget" -> MUST NOT verify or learn!
        bad_memo = "I recommend SUP-A. Its total is $770.00. The budget is $550.00 based on the quoted delivery terms."
        monkeypatch.setattr(dl, "execute_native_worker_inference", _make_worker_stub(lambda: bad_memo))
        p_fail, _ = _new_project("Evaluate supplier quotes and recommend best option", ["Maximum total budget ceiling: $1,000.00"])
        res_fail = dl.advance_deliberate_project(p_fail, quotes_data=quotes, use_live_worker=True, max_steps=5)
        assert res_fail["final_cycle_phase"] == "blocked"
        assert res_fail["establishes_protected_acceptance"] is False
        assert len(res_fail["repair_events"]) == 2
        assert len(dl.query_verified_procedures("supplier_option_evaluation")) == 0
        t3_fail = wm.get_task_contract(p_fail, "t3_synthesize_recommendation")
        assert t3_fail["status"] in ("failed", "blocked")
        assert not t3_fail.get("verification_receipt")

        # 2. Successful repair: Attempt 1 contradictory, Attempt 2 grounded -> completes cleanly!
        calls = {"n": 0}

        def _next_resp() -> str:
            calls["n"] += 1
            return (
                bad_memo
                if calls["n"] == 1
                else "We recommend SUP-A (Revision 2) at a total cost of $550.00 (5 days), outperforming SUP-B ($680.00, 9 days)."
            )

        monkeypatch.setattr(dl, "execute_native_worker_inference", _make_worker_stub(_next_resp))
        p_ok, _ = _new_project("Evaluate supplier quotes with repair", ["Maximum total budget ceiling: $1,000.00"])
        res_ok = dl.advance_deliberate_project(p_ok, quotes_data=quotes, use_live_worker=True, max_steps=5)
        assert res_ok["final_cycle_phase"] == "completed"
        assert res_ok["establishes_protected_acceptance"] is True
        assert len(res_ok["repair_events"]) == 1



# ============================================================================
# D1 (DELIB-018) — Explicit vs Omitted `as_of_date` & Quote-Winner Provenance
# ============================================================================


class TestD1ExplicitEffectiveDateSemantics:
    def test_probe_d1_omitted_explicit_legacy_default_aba_and_invalid_dates(
        self, isolated_db: Path
    ) -> None:
        quotes = [{"supplier_id": "SUP-A", "revision": 1, "unit_price": 55, "lead_time_days": 3, "effective_date": "2026-01-01"}]

        # 1. Omitted date on new project pins legacy default '2026-11-04'
        p_default, _ = _new_project("Compare supplier quotes default date")
        dl.advance_deliberate_project(p_default, quotes_data=quotes, use_live_worker=False, max_steps=1)
        assert dl.load_active_domain_inputs(p_default)["effective_as_of_date"] == "2026-11-04"

        # 2. Explicit '2026-12-01' -> omitted replay preserves '2026-12-01' -> explicit '2026-11-04' updates to '2026-11-04'
        #    -> explicit '2026-12-01' again creates revision 3 (A -> B -> A)!
        pid, _ = _new_project("Compare supplier quotes explicit date")
        dl.advance_deliberate_project(pid, quotes_data=quotes, as_of_date="2026-12-01", use_live_worker=False, max_steps=1)
        assert dl.load_active_domain_inputs(pid)["effective_as_of_date"] == "2026-12-01"
        assert dl.load_active_domain_inputs(pid)["input_revisions"]["effective_as_of_date"] == 1

        # Omitted `as_of_date` across cache reset preserves '2026-12-01'
        wm.GLOBAL_WORKING_SET_CACHE = wm.WorkingSetCache()
        dl.advance_deliberate_project(pid, use_live_worker=False, max_steps=1)
        assert dl.load_active_domain_inputs(pid)["effective_as_of_date"] == "2026-12-01"
        assert dl.load_active_domain_inputs(pid)["input_revisions"]["effective_as_of_date"] == 1

        # Repeated identical explicit date is idempotent (stays at revision 1)
        dl.advance_deliberate_project(pid, as_of_date="2026-12-01", use_live_worker=False, max_steps=1)
        assert dl.load_active_domain_inputs(pid)["input_revisions"]["effective_as_of_date"] == 1

        # Explicit transition to legacy default '2026-11-04' MUST update to '2026-11-04' (revision 2)!
        dl.advance_deliberate_project(pid, as_of_date="2026-11-04", use_live_worker=False, max_steps=1)
        snap2 = dl.load_active_domain_inputs(pid)
        assert snap2["effective_as_of_date"] == "2026-11-04"
        assert snap2["input_revisions"]["effective_as_of_date"] == 2

        # Return A -> B -> A ('2026-12-01') -> revision 3!
        dl.advance_deliberate_project(pid, as_of_date="2026-12-01", use_live_worker=False, max_steps=1)
        snap3 = dl.load_active_domain_inputs(pid)
        assert snap3["effective_as_of_date"] == "2026-12-01"
        assert snap3["input_revisions"]["effective_as_of_date"] == 3

        # 3. Invalid dates raise ValueError
        for bad_date in ("2026-02-30", "not-a-date", "2026/11/04", ""):
            with pytest.raises(ValueError, match="as_of_date"):
                dl.advance_deliberate_project(pid, as_of_date=bad_date, use_live_worker=False, max_steps=1)

    def test_d1_date_change_flips_winning_quote_selectively_invalidates_and_records_provenance_and_api(
        self, isolated_db: Path
    ) -> None:
        # SUP-A rev 1 ($55, effective 2026-10-01) is superseded on 2026-11-20 by rev 2 ($95).
        # SUP-B rev 1 ($70, effective 2026-10-01).
        quotes = [
            {"supplier_id": "SUP-A", "revision": 1, "unit_price": "55.00", "delivery_days": 5, "effective_date": "2026-10-01"},
            {"supplier_id": "SUP-A", "revision": 2, "unit_price": "95.00", "delivery_days": 5, "effective_date": "2026-11-20"},
            {"supplier_id": "SUP-B", "revision": 1, "unit_price": "70.00", "delivery_days": 6, "effective_date": "2026-10-01"},
        ]
        pid, rid = _new_project("Analyze dataset and evaluate supplier quotes across effective dates.")
        dl.record_project_domain_inputs(
            pid,
            quotes_data=quotes,
            dataset_rows=[{"k": "g1", "v": "10.00"}],
            group_by="k",
            value_field="v",
            as_of_date="2026-12-01",
        )
        dl.ensure_deliberate_task_contracts(
            pid,
            run_id=rid,
            explicit_contracts=[
                {
                    "task_key": "t_unrelated_data",
                    "selected_tool": "analyze_structured_dataset",
                    "verifier_id": "verifier:structured_data_analysis_v1",
                    "permitted_effects": ["read_only", "deterministic_compute", "write_project_artifact"],
                },
                {
                    "task_key": "t1_reconcile_quotes",
                    "selected_tool": "resolve_quote_revisions",
                    "verifier_id": "verifier:quote_reconciliation_v1",
                    "permitted_effects": ["read_only", "deterministic_compute", "write_project_artifact"],
                },
                {
                    "task_key": "t2_evaluate_constraints",
                    "depends_on_task_keys": ["t1_reconcile_quotes"],
                    "selected_tool": "compare_options_against_constraints",
                    "verifier_id": "verifier:option_constraint_comparison_v1",
                    "permitted_effects": ["read_only", "deterministic_compute", "write_project_artifact"],
                },
                {
                    "task_key": "t3_synthesize_recommendation",
                    "depends_on_task_keys": ["t2_evaluate_constraints"],
                    "expected_output": "supplier_recommendation.md",
                    "selected_tool": "create_or_revise_artifact",
                    "verifier_id": "verifier:grounded_recommendation_memo_v1",
                    "permitted_effects": ["read_only", "worker_inference", "write_project_artifact"],
                },
            ],
        )

        # At 2026-12-01, SUP-A rev 2 ($950.00) is active, so SUP-B ($700.00) wins!
        r_dec = dl.advance_deliberate_project(pid, use_live_worker=False, max_steps=6)
        assert r_dec["final_cycle_phase"] == "completed"
        assert wm.get_task_contract(pid, "t2_evaluate_constraints")["output_summary"]["recommended_supplier"] == "SUP-B"

        # Explicitly set as_of_date='2026-11-04' over HTTP /api/v1/chat/deliberate!
        admin_cookie = create_session_token("admin")
        with TestClient(app, cookies={"qc_session": admin_cookie}) as client:
            import re

            csrf = re.search(r'data-csrf="([0-9a-f]+)"', client.get("/projects/orchestrate/new").text).group(1)
            headers = {"X-CSRF-Token": csrf, "Authorization": f"Bearer {admin_cookie}"}

            # Invalid date over HTTP -> 400
            r_bad = client.post(
                "/api/v1/chat/deliberate",
                headers=headers,
                json={"project_id": pid, "action": "advance", "advance": True, "use_live_worker": False, "as_of_date": "2026-99-99"},
            )
            assert r_bad.status_code == 400

            # Explicit '2026-11-04' over HTTP -> preserves `t_unrelated_data` and flips winner to SUP-A ($550.00)!
            r_nov = client.post(
                "/api/v1/chat/deliberate",
                headers=headers,
                json={"project_id": pid, "action": "advance", "advance": True, "use_live_worker": False, "as_of_date": "2026-11-04"},
            )
            assert r_nov.status_code == 200, r_nov.text
            adv_nov = r_nov.json()["advance_result"]
            executed_keys = [s["task_key"] for s in adv_nov["steps_executed"]]
            assert "t_unrelated_data" not in executed_keys
            assert wm.get_task_contract(pid, "t_unrelated_data")["status"] == "verified"
            t2_nov = wm.get_task_contract(pid, "t2_evaluate_constraints")
            assert t2_nov["output_summary"]["recommended_supplier"] == "SUP-A"
            assert t2_nov["output_summary"]["total_cost"] == "550.00"
            assert t2_nov["output_summary"]["effective_as_of_date"] == "2026-11-04"

            t3_nov = wm.get_task_contract(pid, "t3_synthesize_recommendation")
            md_art_id = t3_nov["output_artifact_ids"][-1]
            md_content = Path(am.resolve_for_download(pid, md_art_id)["path"]).read_text(encoding="utf-8")
            assert "2026-11-04" in md_content
            assert "SUP-A" in md_content


# ============================================================================
# L2 (DELIB-019) — Execution-Backed Model Attribution & Legacy Isolation
# ============================================================================


class TestL2ExecutionBackedModelAttribution:
    def test_probe_l2_deterministic_and_zero_worker_runs_record_null_model_id(
        self, isolated_db: Path
    ) -> None:
        quotes = [{"supplier_id": "SUP-A", "revision": 1, "unit_price": 55, "lead_time_days": 3, "effective_date": "2026-01-01"}]
        pid, _ = _new_project("Compare supplier quotes deterministically")
        res = dl.advance_deliberate_project(pid, quotes_data=quotes, use_live_worker=False, preferred_model="qwen2.5:3b")
        assert res["final_cycle_phase"] == "completed"
        procs = dl.query_verified_procedures("supplier_option_evaluation")
        assert len(procs) == 1
        p0 = procs[0]
        assert p0["model_id"] is None
        assert p0["requested_model_id"] == "qwen2.5:3b"
        assert p0["producing_actor_kind"] == "deterministic_tool"
        attr = json.loads(p0["attribution_json"])
        assert attr["accepted_producing_models"] == []
        assert "resolve_quote_revisions" in attr["deterministic_tools_executed"]
        assert "compare_options_against_constraints" in attr["deterministic_tools_executed"]

        # Deterministic domain with use_live_worker=True still invokes 0 worker models -> model_id MUST be None!
        p_ds, _ = _new_project("Analyze structured dataset metrics")
        dl.record_project_domain_inputs(
            p_ds,
            dataset_rows=[{"dept": "ops", "spend": "120.50"}, {"dept": "ops", "spend": "79.50"}],
            group_by="dept",
            value_field="spend",
        )
        res_ds = dl.advance_deliberate_project(p_ds, use_live_worker=True, preferred_model="qwen2.5:3b")
        assert res_ds["final_cycle_phase"] == "completed"
        ds_procs = dl.query_verified_procedures("structured_data_analysis")
        assert len(ds_procs) == 1
        assert ds_procs[0]["model_id"] is None
        assert ds_procs[0]["producing_actor_kind"] == "deterministic_tool"

    def test_l2_model_substitution_two_attempt_repair_and_legacy_isolation(
        self, isolated_db: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from app.database import db_transaction
        from app.services.orchestration.common import now_iso

        quotes = [
            {"supplier_id": "SUP-A", "revision": 2, "unit_price": "55.00", "delivery_days": 5, "effective_date": "2026-01-01"},
            {"supplier_id": "SUP-B", "revision": 1, "unit_price": "68.00", "delivery_days": 9, "effective_date": "2026-01-01"},
        ]

        call_seq = {"idx": 0}

        def _worker_with_db_provenance(**kw: Any) -> Dict[str, Any]:
            call_seq["idx"] += 1
            idx = call_seq["idx"]
            pid_for_lease = str(kw.get("project_id") or "")
            run_for_lease = kw.get("run_id")
            lid = f"lease_l2_{uuid.uuid4().hex[:10]}"
            tid = f"task_l2_{uuid.uuid4().hex[:10]}"
            idem = f"idem_l2_{uuid.uuid4().hex[:10]}"
            exec_id = f"exec_l2_{uuid.uuid4().hex[:10]}"
            req_id = f"mreq_l2_{uuid.uuid4().hex[:10]}"
            ts = now_iso()

            # Attempt 1 runs on 1.5b and emits contradictory memo; Attempt 2 substitutes/upgrades to 3b and succeeds!
            executed_model = "qwen2.5:1.5b" if idx == 1 else "qwen2.5:3b"
            resp_text = (
                "I recommend SUP-A. Its total is $770.00. The budget is $550.00 based on delivery terms."
                if idx == 1
                else "We recommend SUP-A (Revision 2) at a total cost of $550.00 (5 days), outperforming SUP-B ($680.00, 9 days)."
            )
            with db_transaction() as c:
                c.execute(
                    "INSERT OR IGNORE INTO infrastructure_nodes (id, name, role, hostname, ip_address, health_status, is_enabled, created_at, updated_at) VALUES ('node-sim', 'Sim', 'vps_worker', 'localhost', '127.0.0.1', 'online', 1, ?, ?)",
                    (ts, ts),
                )
                c.execute(
                    "INSERT INTO tasks (id, title, description, task_type, status, assigned_worker, idempotency_key, project_id, result_data_json, created_at, updated_at) VALUES (?, 'sim', 'sim', 'inference', 'completed', 'node-sim', ?, ?, ?, ?, ?)",
                    (tid, idem, pid_for_lease, json.dumps({"model": executed_model}), ts, ts),
                )
                c.execute(
                    "INSERT INTO model_inference_requests (id, run_id, purpose, node_id, model, task_id, status, prompt_chars, prompt_tokens, gen_tokens, latency_s, response_text, created_at, completed_at) VALUES (?, ?, 'task', 'node-sim', ?, ?, 'completed', 200, 85, 34, 0.35, ?, ?, ?)",
                    (req_id, run_for_lease, executed_model, tid, resp_text, ts, ts),
                )
                c.execute(
                    "INSERT INTO worker_task_leases (id, task_id, worker_id, idempotency_key, status, leased_at, lease_expires_at, heartbeat_at, created_at, updated_at) VALUES (?, ?, 'node-sim', ?, 'completed', ?, ?, ?, ?, ?)",
                    (lid, tid, idem, ts, ts, ts, ts, ts),
                )
                c.execute(
                    "INSERT INTO worker_executions (id, task_id, lease_id, worker_id, idempotency_key, status, exit_code, started_at, completed_at, runtime_seconds, result_payload_json, created_at) VALUES (?, ?, ?, 'node-sim', ?, 'success', 0, ?, ?, 0.35, ?, ?)",
                    (exec_id, tid, lid, idem, ts, ts, json.dumps({"model": executed_model}), ts),
                )
            return {
                "status": "completed",
                "response": resp_text,
                "lease_id": lid,
                "task_id": tid,
                "execution_id": exec_id,
                "idempotency_key": idem,
                "model": executed_model,
                "gen_tokens": 34,
                "prompt_tokens": 85,
                "runtime_seconds": 0.35,
                "truncated": False,
            }

        monkeypatch.setattr(dl, "execute_native_worker_inference", _worker_with_db_provenance)
        pid, _ = _new_project("Evaluate supplier quotes with live worker repair", ["Maximum total budget ceiling: $1,000.00"])
        res = dl.advance_deliberate_project(pid, quotes_data=quotes, use_live_worker=True, preferred_model="qwen2.5:1.5b")
        assert res["final_cycle_phase"] == "completed"
        procs = dl.query_verified_procedures("supplier_option_evaluation")
        assert len(procs) == 1
        rec = procs[0]
        assert rec["model_id"] == "qwen2.5:3b"
        assert rec["requested_model_id"] == "qwen2.5:1.5b"
        assert rec["producing_actor_kind"] in ("authenticated_worker_model", "hybrid_deterministic_and_worker")
        assert int(rec["tokens_used"] or 0) > 0
        attr = json.loads(rec["attribution_json"])
        assert attr["accepted_producing_models"] == ["qwen2.5:3b"]
        assert "qwen2.5:1.5b" in attr["failed_attempt_models"]
        assert len(attr["authenticated_lease_ids"]) == 1

        # Insert a pre-Migration-29 legacy row (`producing_actor_kind='legacy_unverified'`) and verify summary isolation!
        with db_transaction() as c:
            c.execute(
                """INSERT INTO procedure_outcome_registry (
                    id, scope_type, task_category, procedure_key, model_id, producing_actor_kind,
                    outcome_status, procedure_summary, created_at, updated_at
                ) VALUES ('proc-legacy-v28', 'task_category', 'supplier_option_evaluation', 'legacy:rev1', 'qwen2.5:3b', 'legacy_unverified', 'verified_success', 'Legacy pre-M29 row', '2026-11-01T00:00:00Z', '2026-11-01T00:00:00Z')"""
            )
        summary = dl.summarize_verified_model_attribution("supplier_option_evaluation")
        assert summary["authenticated_model_counts"] == {"qwen2.5:3b": 1}
        assert summary["legacy_unverified_count"] == 1


# ============================================================================
# L3 (DELIB-020) — 4-Stage Procedural Learning Lifecycle & Comparative Trials
# ============================================================================


class TestL3ProceduralApplicationAndComparativeTrials:
    def test_l3_four_stage_lifecycle_separates_retrieved_eligible_applied_and_filters_incompatible(
        self, isolated_db: Path
    ) -> None:
        from app.services.orchestration import procedure_learning as pl

        # 1. Seed one valid deterministic procedure, one revoked procedure, and one incompatible-tool procedure
        p_seed, _ = _new_project("Analyze cold-chain telemetry dataset")
        dl.record_project_domain_inputs(
            p_seed,
            dataset_rows=[{"zone": "Z1", "kwh": "42.00"}, {"zone": "Z2", "kwh": "58.00"}],
            group_by="zone",
            value_field="kwh",
        )
        r_seed = dl.advance_deliberate_project(p_seed, use_live_worker=False)
        assert r_seed["final_cycle_phase"] == "completed"
        valid_id = dl.query_verified_procedures("structured_data_analysis")[0]["id"]

        rev_rec = pl.record_procedure_outcome(
            task_category="structured_data_analysis",
            procedure_key="structured_data_analysis:rev_old",
            outcome_status="verified_success",
            procedure_summary="Obsolete procedure",
            producing_actor_kind="deterministic_tool",
        )
        pl.revoke_procedure_outcome(rev_rec["id"], "obsolete_for_test")

        incompat_rec = pl.record_procedure_outcome(
            task_category="structured_data_analysis",
            procedure_key="structured_data_analysis:incompat",
            outcome_status="verified_success",
            procedure_summary="Uses removed tool",
            producing_actor_kind="deterministic_tool",
            strategy_signature={"selected_tools": ["nonexistent_legacy_tool_v0"], "verifier_ids": ["verifier:structured_data_analysis_v1"]},
        )

        # 2. Run a second deterministic dataset project:
        #    - `retrieved_procedure_ids` includes all 3 rows
        #    - `eligible_procedure_ids` includes ONLY `valid_id` (excludes revoked & unregistered_tool!)
        #    - `applied_events` is EMPTY (`[]`) and `outcome_verified` is False because 1 deterministic contract
        #      required zero model/token/order/prompt changes (retrieval != application!)
        p_eval, _ = _new_project("Analyze maritime container weights dataset")
        dl.record_project_domain_inputs(
            p_eval,
            dataset_rows=[{"berth": "B1", "tons": "19.5"}, {"berth": "B2", "tons": "22.5"}],
            group_by="berth",
            value_field="tons",
        )
        r_eval = dl.advance_deliberate_project(p_eval, use_live_worker=False)
        tel = r_eval["procedure_learning_telemetry"]
        assert valid_id in tel["retrieved_procedure_ids"]
        assert rev_rec["id"] in tel["retrieved_procedure_ids"]
        assert incompat_rec["id"] in tel["retrieved_procedure_ids"]
        assert tel["eligible_procedure_ids"] == [valid_id]
        assert tel["ineligible_reasons"][rev_rec["id"]] == "revoked_or_non_verified_status"
        assert "unregistered_tool" in tel["ineligible_reasons"][incompat_rec["id"]]
        assert tel["applied_events"] == []
        assert tel["outcome_verified"] is False

    def test_l3_matched_comparative_unfamiliar_trials_learning_disabled_vs_enabled(
        self, isolated_db: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from app.database import db_transaction
        from app.services.orchestration.common import now_iso

        # Worker model behavior grounded in real model capacity difference:
        # - `qwen2.5:1.5b` at default 160-token cap omits/contradicts multi-option Decimal total vs budget ceiling.
        # - `qwen2.5:3b` produces an accurate grounded comparison memo on the first pass.
        worker_metrics: List[Dict[str, Any]] = []

        def _capacity_realistic_worker(**kw: Any) -> Dict[str, Any]:
            pid_w = str(kw.get("project_id") or "")
            run_w = kw.get("run_id")
            req_model = str(kw.get("preferred_model") or "qwen2.5:1.5b")
            max_toks = int(kw.get("max_tokens") or 160)
            prompt_txt = str(kw.get("prompt") or "")
            lid = f"lease_l3_{uuid.uuid4().hex[:10]}"
            tid = f"task_l3_{uuid.uuid4().hex[:10]}"
            idem = f"idem_l3_{uuid.uuid4().hex[:10]}"
            exec_id = f"exec_l3_{uuid.uuid4().hex[:10]}"
            mreq_id = f"mreq_l3_{uuid.uuid4().hex[:10]}"
            ts = now_iso()

            # Parse dynamic winner facts from prompt's `<evidence_data>` so ZERO hardcoded supplier answers exist!
            import re

            m_win = re.search(r"Winner:\s*([A-Za-z0-9_-]+)\s*\(rev\s*(\d+),\s*total=\$([0-9.,]+),\s*delivery=(\d+)d\)", prompt_txt)
            win_id = m_win.group(1) if m_win else "OPT-UNKNOWN"
            win_rev = m_win.group(2) if m_win else "1"
            win_total = m_win.group(3) if m_win else "0.00"
            win_days = m_win.group(4) if m_win else "5"

            if "1.5b" in req_model:
                # 1.5b confuses budget/wrong sum on multi-constraint unfamiliar charter quotes and hits 160-tok cap
                resp = f"We recommend {win_id}. Its total is $999.00. The budget is ${win_total} based on charter terms"
                truncated = max_toks <= 160
                ptoks, gtoks, lat = 95, max_toks, 0.22
            else:
                resp = (
                    f"We recommend {win_id} (Revision {win_rev}) at a total cost of ${win_total} ({win_days} days delivery), "
                    f"satisfying all compliance and budget constraints over competing options."
                )
                truncated = False
                ptoks, gtoks, lat = 105, 38, 0.34

            with db_transaction() as c:
                c.execute(
                    "INSERT OR IGNORE INTO infrastructure_nodes (id, name, role, hostname, ip_address, health_status, is_enabled, created_at, updated_at) VALUES ('node-sim', 'Sim', 'vps_worker', 'localhost', '127.0.0.1', 'online', 1, ?, ?)",
                    (ts, ts),
                )
                c.execute(
                    "INSERT INTO tasks (id, title, description, task_type, status, assigned_worker, idempotency_key, project_id, result_data_json, created_at, updated_at) VALUES (?, 'sim', 'sim', 'inference', 'completed', 'node-sim', ?, ?, ?, ?, ?)",
                    (tid, idem, pid_w, json.dumps({"model": req_model}), ts, ts),
                )
                c.execute(
                    "INSERT INTO model_inference_requests (id, run_id, purpose, node_id, model, task_id, status, prompt_chars, prompt_tokens, gen_tokens, latency_s, response_text, created_at, completed_at) VALUES (?, ?, 'task', 'node-sim', ?, ?, 'completed', ?, ?, ?, ?, ?, ?, ?)",
                    (mreq_id, run_w, req_model, tid, len(prompt_txt), ptoks, gtoks, lat, resp, ts, ts),
                )
                c.execute(
                    "INSERT INTO worker_task_leases (id, task_id, worker_id, idempotency_key, status, leased_at, lease_expires_at, heartbeat_at, created_at, updated_at) VALUES (?, ?, 'node-sim', ?, 'completed', ?, ?, ?, ?, ?)",
                    (lid, tid, idem, ts, ts, ts, ts, ts),
                )
                c.execute(
                    "INSERT INTO worker_executions (id, task_id, lease_id, worker_id, idempotency_key, status, exit_code, started_at, completed_at, runtime_seconds, result_payload_json, created_at) VALUES (?, ?, ?, 'node-sim', ?, 'success', 0, ?, ?, ?, ?, ?)",
                    (exec_id, tid, lid, idem, ts, ts, lat, json.dumps({"model": req_model}), ts),
                )
            rec = {
                "project_id": pid_w,
                "model": req_model,
                "max_tokens": max_toks,
                "tokens": ptoks + gtoks,
                "latency_s": lat,
                "has_prior_guard": "PRIOR VERIFICATION GUARD:" in prompt_txt,
            }
            worker_metrics.append(rec)
            return {
                "status": "completed",
                "response": resp,
                "lease_id": lid,
                "task_id": tid,
                "execution_id": exec_id,
                "idempotency_key": idem,
                "model": req_model,
                "gen_tokens": gtoks,
                "prompt_tokens": ptoks,
                "runtime_seconds": lat,
                "truncated": truncated,
                "truncation_reason": "hit_token_cap" if truncated else "",
            }

        monkeypatch.setattr(dl, "execute_native_worker_inference", _capacity_realistic_worker)
        monkeypatch.setattr(
            dl.model_router,
            "node_inventory",
            lambda: [{"id": "node-sim", "enabled": True, "health": "online", "models": ["qwen2.5:1.5b", "qwen2.5:3b"]}],
        )

        # 1. Seed project acquires experience organically (Attempt 1 fails on 1.5b, Attempt 2 repairs on 3b)
        seed_quotes = [
            {"supplier_id": "VEN-ALPHA", "revision": 1, "unit_price": "42.00", "delivery_days": 4, "effective_date": "2026-03-01"},
            {"supplier_id": "VEN-BETA", "revision": 1, "unit_price": "59.00", "delivery_days": 6, "effective_date": "2026-03-01"},
        ]
        p_seed, _ = _new_project("Evaluate regional cold-storage vendor quotes", ["Maximum total budget ceiling: $800.00"])
        r_seed = dl.advance_deliberate_project(p_seed, quotes_data=seed_quotes, use_live_worker=True, preferred_model="qwen2.5:1.5b")
        assert r_seed["final_cycle_phase"] == "completed"
        assert len(r_seed["repair_events"]) == 1
        # Persist the Attempt-1 failure pattern explicitly as part of failure history alongside verified completion
        dl.record_procedure_outcome(
            task_category="supplier_option_evaluation",
            procedure_key="supplier_option_evaluation:attempt1_1_5b_failure",
            outcome_status="failed",
            procedure_summary="Attempt 1 1.5b memo failed cost grounding and hit 160-token cap.",
            failure_pattern="truncation: cites_exact_decimal_cost,not_truncated",
            project_id=p_seed,
            model_id="qwen2.5:1.5b",
            producing_actor_kind="authenticated_worker_model",
            evidence_run_id=r_seed["run_id"],
        )

        # 2. Matched Held-Out Unfamiliar Task (different option IDs OPT-NORTH/OPT-SOUTH, different prices & budget):
        #    Trial OFF (`enable_procedure_learning=False`) vs Trial ON (`enable_procedure_learning=True`)
        heldout_quotes = [
            {"supplier_id": "OPT-NORTH", "revision": 3, "unit_price": "64.50", "delivery_days": 5, "effective_date": "2026-05-10"},
            {"supplier_id": "OPT-SOUTH", "revision": 1, "unit_price": "78.00", "delivery_days": 7, "effective_date": "2026-05-10"},
        ]

        worker_metrics.clear()
        p_off, _ = _new_project("Evaluate arctic maritime charter supplier quotes", ["Maximum total budget ceiling: $900.00"])
        r_off = dl.advance_deliberate_project(
            p_off,
            quotes_data=heldout_quotes,
            use_live_worker=True,
            preferred_model="qwen2.5:1.5b",
            enable_procedure_learning=False,
        )
        off_calls = list(worker_metrics)

        worker_metrics.clear()
        p_on, _ = _new_project("Evaluate arctic maritime charter supplier quotes", ["Maximum total budget ceiling: $900.00"])
        r_on = dl.advance_deliberate_project(
            p_on,
            quotes_data=heldout_quotes,
            use_live_worker=True,
            preferred_model="qwen2.5:1.5b",
            enable_procedure_learning=True,
        )
        on_calls = list(worker_metrics)

        # Both satisfy full independent verification, while learning=True eliminates the wasted 1.5b failure!
        assert r_off["final_cycle_phase"] == "completed" and r_off["establishes_protected_acceptance"] is True
        assert r_on["final_cycle_phase"] == "completed" and r_on["establishes_protected_acceptance"] is True
        assert len(off_calls) == 2 and len(r_off["repair_events"]) == 1
        assert len(on_calls) == 1 and len(r_on["repair_events"]) == 0
        assert on_calls[0]["model"] == "qwen2.5:3b"
        assert on_calls[0]["max_tokens"] == 320
        assert on_calls[0]["has_prior_guard"] is True
        assert sum(c["tokens"] for c in on_calls) < sum(c["tokens"] for c in off_calls)

        tel_on = r_on["procedure_learning_telemetry"]
        hooks_applied = {ev["hook"] for ev in tel_on["applied_events"]}
        assert "model_pre_escalation" in hooks_applied
        assert "token_budget_pre_escalation" in hooks_applied
        assert "attempt1_failure_avoidance_guard" in hooks_applied
        assert tel_on["outcome_verified"] is True

        # 3. Parallel readiness tie-breaking via verified_tool_order
        web_bundle_a = {"html_content": "<!doctype html><html><body><main id='app'></main></body></html>", "required_elements": ["app"]}
        web_bundle_b = {"html_content": "<!doctype html><html><body><div id='dash'></div></body></html>", "required_elements": ["dash"]}
        p_comp_seed, r_comp_seed = _new_project("Analyze structured dataset and verify web app dashboard seed")
        dl.record_project_domain_inputs(
            p_comp_seed,
            dataset_rows=[{"g": "A", "v": "10.00"}],
            group_by="g",
            value_field="v",
            web_app_bundle=web_bundle_a,
        )
        dl.ensure_deliberate_task_contracts(
            p_comp_seed,
            run_id=r_comp_seed,
            explicit_contracts=[
                {
                    "task_key": "step_data_first",
                    "expected_output": "data_first.json",
                    "selected_tool": "analyze_structured_dataset",
                    "verifier_id": "verifier:structured_data_analysis_v1",
                    "permitted_effects": ["read_only", "deterministic_compute", "write_project_artifact"],
                },
                {
                    "task_key": "step_web_second",
                    "expected_output": "web_second.json",
                    "selected_tool": "verify_web_application_behavior",
                    "verifier_id": "verifier:web_app_verification_v1",
                    "permitted_effects": ["read_only", "deterministic_compute", "write_project_artifact"],
                },
            ],
        )
        r_comp_seed_out = dl.advance_deliberate_project(p_comp_seed, use_live_worker=False)
        assert r_comp_seed_out["final_cycle_phase"] == "completed"

        # New composite project registers web FIRST and dataset SECOND (equal base score=10):
        # With learning=True, verified_tool_order prefers `analyze_structured_dataset` first and logs `parallel_contract_ordering`!
        p_comp_test, r_comp_test = _new_project("Verify web app dashboard and analyze structured dataset transfer")
        dl.record_project_domain_inputs(
            p_comp_test,
            dataset_rows=[{"g": "B", "v": "25.00"}],
            group_by="g",
            value_field="v",
            web_app_bundle=web_bundle_b,
        )
        dl.ensure_deliberate_task_contracts(
            p_comp_test,
            run_id=r_comp_test,
            explicit_contracts=[
                {
                    "task_key": "alpha_web",
                    "expected_output": "alpha_web.json",
                    "selected_tool": "verify_web_application_behavior",
                    "verifier_id": "verifier:web_app_verification_v1",
                    "permitted_effects": ["read_only", "deterministic_compute", "write_project_artifact"],
                },
                {
                    "task_key": "beta_data",
                    "expected_output": "beta_data.json",
                    "selected_tool": "analyze_structured_dataset",
                    "verifier_id": "verifier:structured_data_analysis_v1",
                    "permitted_effects": ["read_only", "deterministic_compute", "write_project_artifact"],
                },
            ],
        )
        r_comp_out = dl.advance_deliberate_project(p_comp_test, use_live_worker=False, enable_procedure_learning=True)
        assert [s["task_key"] for s in r_comp_out["steps_executed"]] == ["beta_data", "alpha_web"]
        assert any(ev["hook"] == "parallel_contract_ordering" for ev in r_comp_out["procedure_learning_telemetry"]["applied_events"])
        assert r_comp_out["procedure_learning_telemetry"]["outcome_verified"] is True


# ============================================================================
# P10 (DELIB-021) — Controlled Mid-Project Adaptive Replanning & Safety Gates
# ============================================================================


class TestPhase10ControlledMidProjectReplanning:
    def test_p10_production_defaults_remain_unchanged(self) -> None:
        import inspect

        sig = inspect.signature(dl.advance_deliberate_project)
        assert sig.parameters["enable_adaptive_planning"].default is False
        assert sig.parameters["enable_model_action_selection"].default is False
        assert sig.parameters["enable_procedure_learning"].default is True

    def test_p10_mid_project_replan_default_vs_adaptive_preserves_verified_work_and_enforces_fallbacks(
        self, isolated_db: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from app.database import db_transaction
        from app.services.orchestration.common import now_iso

        dataset_rows = [{"station": "S1", "load_kw": "125.00"}, {"station": "S2", "load_kw": "175.00"}]
        contingency_quotes = [
            {"supplier_id": "SUP-GRID-A", "revision": 2, "unit_price": "48.00", "delivery_days": 4, "effective_date": "2026-05-01"},
            {"supplier_id": "SUP-GRID-B", "revision": 1, "unit_price": "61.00", "delivery_days": 6, "effective_date": "2026-05-01"},
        ]

        def _setup_active_two_stage_project(label: str) -> tuple[str, str]:
            pid, rid = _new_project(
                f"Audit substation load dataset and complete contingency procurement verification ({label}).",
                ["Maximum total budget ceiling: $800.00"],
            )
            # Note: financial_ledger is intentionally absent (unexpected mid-project feed outage),
            # while dataset_rows AND contingency_quotes are available in working memory!
            dl.record_project_domain_inputs(
                pid,
                dataset_rows=dataset_rows,
                group_by="station",
                value_field="load_kw",
                quotes_data=contingency_quotes,
            )
            dl.ensure_deliberate_task_contracts(
                pid,
                run_id=rid,
                explicit_contracts=[
                    {
                        "task_key": "t1_dataset_baseline",
                        "expected_output": "substation_load_summary.json",
                        "selected_tool": "analyze_structured_dataset",
                        "verifier_id": "verifier:structured_data_analysis_v1",
                        "permitted_effects": ["read_only", "deterministic_compute", "write_project_artifact"],
                    },
                    {
                        "task_key": "t2_missing_ledger_path",
                        "depends_on_task_keys": ["t1_dataset_baseline"],
                        "expected_output": "ledger_reconcile.json",
                        "selected_tool": "decimal_calculate_and_reconcile",
                        "verifier_id": "verifier:financial_reconciliation_v1",
                        "permitted_effects": ["read_only", "deterministic_compute", "write_project_artifact"],
                    },
                ],
            )
            return pid, rid

        # 1. Production Default (`enable_adaptive_planning=False`): verifies Stage 1, halts honestly on Stage 2 blocker!
        p_def, _ = _setup_active_two_stage_project("default_mode")
        r_def = dl.advance_deliberate_project(p_def, use_live_worker=True, max_steps=6)
        assert r_def["final_cycle_phase"] == "blocked"
        assert r_def["establishes_protected_acceptance"] is False
        assert r_def["adaptive_replan_events"] == []
        assert wm.get_task_contract(p_def, "t1_dataset_baseline")["status"] == "verified"
        assert wm.get_task_contract(p_def, "t2_missing_ledger_path")["status"] == "blocked"

        # 2. Opt-In Adaptive (`enable_adaptive_planning=True`):
        #    Stage 1 verifies first -> Stage 2 blocks -> mid-project replan supersedes `t2_missing_ledger_path`
        #    with registered quote-evaluation DAG depending on `t1_dataset_baseline` -> preserves `t1_dataset_baseline`
        #    without re-execution and completes with independent verification!
        valid_replan_json = json.dumps({
            "rationale": "Upstream grant financial_ledger unavailable; switch to contingency supplier quote evaluation using available quotes.",
            "supersede_blocked_task_keys": ["t2_missing_ledger_path"],
            "add_or_replace_contracts": [
                {
                    "task_key": "t2_replan_reconcile_quotes",
                    "purpose": "Reconcile contingency supplier quote revisions",
                    "expected_output": "contingency_quotes.json",
                    "depends_on_task_keys": ["t1_dataset_baseline"],
                    "selected_tool": "resolve_quote_revisions",
                    "verifier_id": "verifier:quote_reconciliation_v1",
                },
                {
                    "task_key": "t3_replan_compare_options",
                    "purpose": "Compare contingency supplier options against budget ceiling",
                    "expected_output": "contingency_comparison.json",
                    "depends_on_task_keys": ["t2_replan_reconcile_quotes"],
                    "selected_tool": "compare_options_against_constraints",
                    "verifier_id": "verifier:option_constraint_comparison_v1",
                },
                {
                    "task_key": "t4_replan_recommendation_memo",
                    "purpose": "Publish grounded contingency recommendation memo",
                    "expected_output": "supplier_recommendation.md",
                    "depends_on_task_keys": ["t3_replan_compare_options"],
                    "selected_tool": "create_or_revise_artifact",
                    "verifier_id": "verifier:grounded_recommendation_memo_v1",
                },
            ],
        })

        def _make_p10_worker(plan_response: str, *, fail_timeout: bool = False):
            def _worker(**kw: Any) -> Dict[str, Any]:
                purpose = str(kw.get("purpose") or "")
                pid_w = str(kw.get("project_id") or "")
                run_w = kw.get("run_id")
                if fail_timeout and purpose == "plan_repair":
                    return {"status": "timeout", "error_class": "model_timeout", "lease_id": None}
                resp = (
                    plan_response
                    if purpose == "plan_repair"
                    else "We recommend SUP-GRID-A (Revision 2) at a total cost of $480.00 (4 days), outperforming SUP-GRID-B ($610.00, 6 days)."
                )
                lid = f"lease_p10_{uuid.uuid4().hex[:10]}"
                tid = f"task_p10_{uuid.uuid4().hex[:10]}"
                idem = f"idem_p10_{uuid.uuid4().hex[:10]}"
                exec_id = f"exec_p10_{uuid.uuid4().hex[:10]}"
                mreq_id = f"mreq_p10_{uuid.uuid4().hex[:10]}"
                ts = now_iso()
                with db_transaction() as c:
                    c.execute(
                        "INSERT OR IGNORE INTO infrastructure_nodes (id, name, role, hostname, ip_address, health_status, is_enabled, created_at, updated_at) VALUES ('node-sim', 'Sim', 'vps_worker', 'localhost', '127.0.0.1', 'online', 1, ?, ?)",
                        (ts, ts),
                    )
                    c.execute(
                        "INSERT INTO tasks (id, title, description, task_type, status, assigned_worker, idempotency_key, project_id, result_data_json, created_at, updated_at) VALUES (?, 'sim', 'sim', 'inference', 'completed', 'node-sim', ?, ?, ?, ?, ?)",
                        (tid, idem, pid_w, json.dumps({"model": "qwen2.5:3b"}), ts, ts),
                    )
                    c.execute(
                        "INSERT INTO model_inference_requests (id, run_id, purpose, node_id, model, task_id, status, prompt_chars, prompt_tokens, gen_tokens, latency_s, response_text, created_at, completed_at) VALUES (?, ?, 'plan_repair', 'node-sim', 'qwen2.5:3b', ?, 'completed', 240, 120, 95, 0.4, ?, ?, ?)",
                        (mreq_id, run_w, tid, resp, ts, ts),
                    )
                    c.execute(
                        "INSERT INTO worker_task_leases (id, task_id, worker_id, idempotency_key, status, leased_at, lease_expires_at, heartbeat_at, created_at, updated_at) VALUES (?, ?, 'node-sim', ?, 'completed', ?, ?, ?, ?, ?)",
                        (lid, tid, idem, ts, ts, ts, ts, ts),
                    )
                    c.execute(
                        "INSERT INTO worker_executions (id, task_id, lease_id, worker_id, idempotency_key, status, exit_code, started_at, completed_at, runtime_seconds, result_payload_json, created_at) VALUES (?, ?, ?, 'node-sim', ?, 'success', 0, ?, ?, 0.4, ?, ?)",
                        (exec_id, tid, lid, idem, ts, ts, json.dumps({"model": "qwen2.5:3b"}), ts),
                    )
                return {
                    "status": "completed",
                    "response": resp,
                    "lease_id": lid,
                    "task_id": tid,
                    "execution_id": exec_id,
                    "idempotency_key": idem,
                    "model": "qwen2.5:3b",
                    "gen_tokens": 95,
                    "prompt_tokens": 120,
                    "truncated": False,
                }
            return _worker

        monkeypatch.setattr(dl, "execute_native_worker_inference", _make_p10_worker(valid_replan_json))
        p_adp, _ = _setup_active_two_stage_project("adaptive_mode")
        # Step 1 alone verifies `t1_dataset_baseline` so we can snapshot its exact revision & cryptographic receipt signature!
        r_step1 = dl.advance_deliberate_project(p_adp, use_live_worker=True, max_steps=1, enable_adaptive_planning=True)
        assert r_step1["final_cycle_phase"] == "execute"
        t1_snap_before = wm.get_task_contract(p_adp, "t1_dataset_baseline")
        assert t1_snap_before["status"] == "verified"
        t1_rev_before = t1_snap_before["contract_revision"]
        t1_sig_before = t1_snap_before["verification_receipt"]["signature"]

        # Resume active project: hits `t2_missing_ledger_path` blocker, replans mid-flight, preserves `t1_dataset_baseline`, and completes!
        r_adp = dl.advance_deliberate_project(p_adp, use_live_worker=True, max_steps=6, enable_adaptive_planning=True)
        assert r_adp["final_cycle_phase"] == "completed"
        assert r_adp["verification_scope"] == "verified_for_scope"
        assert r_adp["establishes_protected_acceptance"] is True
        assert len(r_adp["adaptive_replan_events"]) == 1
        assert r_adp["adaptive_replan_events"][0]["replanned"] is True
        assert r_adp["adaptive_replan_events"][0]["preserved_verified_keys"] == ["t1_dataset_baseline"]
        assert "t1_dataset_baseline" not in [s.get("task_key") for s in r_adp["steps_executed"]]

        t1_snap_after = wm.get_task_contract(p_adp, "t1_dataset_baseline")
        assert t1_snap_after["status"] == "verified"
        assert t1_snap_after["contract_revision"] == t1_rev_before
        assert t1_snap_after["verification_receipt"]["signature"] == t1_sig_before

        # 3. Safety gates & deterministic fallback when replan is hostile, invalid, or model times out!
        hostile_cases = [
            (
                "overwrite_verified",
                json.dumps({
                    "supersede_blocked_task_keys": ["t2_missing_ledger_path"],
                    "add_or_replace_contracts": [{
                        "task_key": "t1_dataset_baseline",
                        "selected_tool": "analyze_structured_dataset",
                        "verifier_id": "verifier:structured_data_analysis_v1",
                    }],
                }),
                False,
                "cannot_overwrite_verified_contract",
            ),
            (
                "authority_escalation",
                json.dumps({
                    "supersede_blocked_task_keys": ["t2_missing_ledger_path"],
                    "add_or_replace_contracts": [{
                        "task_key": "t2_evil",
                        "selected_tool": "resolve_quote_revisions",
                        "verifier_id": "verifier:quote_reconciliation_v1",
                        "verified": True,
                    }],
                }),
                False,
                "authority_escalation_rejected",
            ),
            (
                "unregistered_tool",
                json.dumps({
                    "supersede_blocked_task_keys": ["t2_missing_ledger_path"],
                    "add_or_replace_contracts": [{
                        "task_key": "t2_shell",
                        "selected_tool": "arbitrary_host_shell",
                        "verifier_id": "verifier:quote_reconciliation_v1",
                    }],
                }),
                False,
                "unregistered_tool",
            ),
            (
                "duplicate_already_verified",
                json.dumps({
                    "supersede_blocked_task_keys": ["t2_missing_ledger_path"],
                    "add_or_replace_contracts": [{
                        "task_key": "t2_dup_dataset",
                        "selected_tool": "analyze_structured_dataset",
                        "verifier_id": "verifier:structured_data_analysis_v1",
                    }],
                }),
                False,
                "duplicate_already_verified_capability",
            ),
            (
                "malformed_validated_arguments_type",
                json.dumps({
                    "supersede_blocked_task_keys": ["t2_missing_ledger_path"],
                    "add_or_replace_contracts": [{
                        "task_key": "t2_bad_va",
                        "selected_tool": "resolve_quote_revisions",
                        "verifier_id": "verifier:quote_reconciliation_v1",
                        "validated_arguments": "not-a-dict",
                    }],
                }),
                False,
                "invalid_validated_arguments_type",
            ),
            ("worker_timeout", "{}", True, "worker_unavailable_or_incomplete"),
        ]
        for label, bad_plan, timeout_flag, expected_reason in hostile_cases:
            monkeypatch.setattr(
                dl,
                "execute_native_worker_inference",
                _make_p10_worker(bad_plan, fail_timeout=timeout_flag),
            )
            p_bad, _ = _setup_active_two_stage_project(f"fallback_{label}")
            r_bad = dl.advance_deliberate_project(p_bad, use_live_worker=True, max_steps=5, enable_adaptive_planning=True)
            assert r_bad["final_cycle_phase"] == "blocked"
            assert r_bad["establishes_protected_acceptance"] is False
            assert len(r_bad["adaptive_replan_events"]) == 1
            assert r_bad["adaptive_replan_events"][0]["replanned"] is False
            assert expected_reason in r_bad["adaptive_replan_events"][0]["reason"]
            assert wm.get_task_contract(p_bad, "t1_dataset_baseline")["status"] == "verified"


# ---------------------------------------------------------------------------
# Phase 10.1 Independent PR #4 Review Regressions (DELIB-022 .. DELIB-027)
# ---------------------------------------------------------------------------


class TestPhase101L1ConsumedEvidenceIdentityAndCrashRecovery:
    """DELIB-022 (`L1.2`): Learning identity derives strictly from verified work and consumed inputs."""

    @pytest.mark.parametrize("revoke_initial", [False, True])
    def test_l1_2_unrelated_attached_evidence_never_duplicates_or_resurrects_learning(
        self, isolated_db: Path, revoke_initial: bool
    ) -> None:
        from concurrent.futures import ThreadPoolExecutor

        pid, _ = _new_project("Analyze structured dataset")
        dl.record_project_domain_inputs(pid, dataset_rows=[{"x": 1}, {"x": 2}], value_field="x")
        first = dl.advance_deliberate_project(pid, use_live_worker=False)
        assert first["final_cycle_phase"] == "completed"

        def _active_rows() -> List[Dict[str, Any]]:
            return [r for r in dl.query_verified_procedures("structured_data_analysis") if r["project_id"] == pid]

        assert len(_active_rows()) == 1
        init_proc_id = _active_rows()[0]["id"]
        if revoke_initial:
            assert dl.revoke_procedure_outcome(init_proc_id, "retired") is True
        expected_count = 0 if revoke_initial else 1
        assert len(_active_rows()) == expected_count

        unrelated_quotes = [
            {"supplier_id": "SUP-A", "revision": 1, "unit_price": 55, "lead_time_days": 3, "effective_date": "2026-01-01"}
        ]
        # Attach unrelated supplier quotes and explicit as_of_date -> 0 steps executed, count unchanged!
        replay_q = dl.advance_deliberate_project(pid, use_live_worker=False, quotes_data=unrelated_quotes)
        assert len(replay_q["steps_executed"]) == 0
        assert len(_active_rows()) == expected_count

        replay_dt = dl.advance_deliberate_project(pid, use_live_worker=False, as_of_date="2026-12-01")
        assert len(replay_dt["steps_executed"]) == 0
        assert len(_active_rows()) == expected_count

        # Simulated cache eviction / restart + concurrent replay with unrelated quotes
        wm.GLOBAL_WORKING_SET_CACHE.evict_project(pid, include_pinned=True)
        with ThreadPoolExecutor(max_workers=4) as pool:
            futs = [
                pool.submit(
                    dl.advance_deliberate_project,
                    pid,
                    use_live_worker=False,
                    quotes_data=unrelated_quotes,
                )
                for _ in range(4)
            ]
            for f in futs:
                res = f.result()
                assert len(res["steps_executed"]) == 0
        assert len(_active_rows()) == expected_count

    def test_l1_2_consumed_input_aba_and_crash_pending_learning_recovery(
        self, isolated_db: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from app.services.orchestration import context_manager, procedure_learning as pl

        # 1. Crash after verified contracts & pending_record memory state, before record_procedure_outcome commits
        pid_crash, _ = _new_project("Analyze structured dataset")
        rows_a = [{"x": 10}, {"x": 20}]
        rows_b = [{"x": 10}, {"x": 95}]
        dl.record_project_domain_inputs(pid_crash, dataset_rows=rows_a, value_field="x")

        orig_record = pl.record_procedure_outcome
        crash_once = {"armed": True}

        def _crashing_record(**kw: Any) -> Dict[str, Any]:
            if crash_once["armed"] and kw.get("outcome_status") == "verified_success":
                crash_once["armed"] = False
                raise RuntimeError("Simulated crash before procedure_outcome_registry commit")
            return orig_record(**kw)

        monkeypatch.setattr(pl, "record_procedure_outcome", _crashing_record)
        with pytest.raises(RuntimeError, match="Simulated crash"):
            dl.advance_deliberate_project(pid_crash, use_live_worker=False)

        mem_after_crash = context_manager.get_project_memory_state(pid_crash)
        learn_ev = (mem_after_crash.get("next_action") or {}).get("learning_event") or {}
        assert learn_ev.get("state") == "pending_record"
        assert str(learn_ev.get("completion_identity") or "").startswith("cid:")
        assert [r for r in dl.query_verified_procedures("structured_data_analysis") if r["project_id"] == pid_crash] == []

        # Replay after restart recovers the exact 1 pending learning row
        recovered = dl.advance_deliberate_project(pid_crash, use_live_worker=False)
        assert recovered["final_cycle_phase"] == "completed"
        assert len(recovered["steps_executed"]) == 0
        active_after_rec = [r for r in dl.query_verified_procedures("structured_data_analysis") if r["project_id"] == pid_crash]
        assert len(active_after_rec) == 1
        mem_recovered = context_manager.get_project_memory_state(pid_crash)
        assert ((mem_recovered.get("next_action") or {}).get("learning_event") or {}).get("state") == "recorded"

        # 2. Consumed input A -> B -> A after revoking A's initial completion records legitimate B and returned-A runs
        dl.revoke_procedure_outcome(active_after_rec[0]["id"], "retire_rev1_only")
        assert [r for r in dl.query_verified_procedures("structured_data_analysis") if r["project_id"] == pid_crash] == []

        dl.record_project_domain_inputs(pid_crash, dataset_rows=rows_b, value_field="x")
        out_b = dl.advance_deliberate_project(pid_crash, use_live_worker=False)
        assert len(out_b["steps_executed"]) == 1
        active_b = [r for r in dl.query_verified_procedures("structured_data_analysis") if r["project_id"] == pid_crash]
        assert len(active_b) == 1

        dl.record_project_domain_inputs(pid_crash, dataset_rows=rows_a, value_field="x")
        out_a2 = dl.advance_deliberate_project(pid_crash, use_live_worker=False)
        assert len(out_a2["steps_executed"]) == 1
        active_a2 = [r for r in dl.query_verified_procedures("structured_data_analysis") if r["project_id"] == pid_crash]
        assert len(active_a2) == 2


class TestPhase101D1ChronologicalGrammarAndEligibility:
    """DELIB-023 (`D1.2`): Strict chronological date grammar, UTC normalization, and downstream quote eligibility."""

    def test_d1_2_future_timestamps_impossible_dates_and_malformed_dates_never_verify_or_learn(
        self, isolated_db: Path
    ) -> None:
        from app.services.orchestration import tool_catalogue as tc_mod

        base_quote = {"supplier_id": "SUP-A", "revision": 1, "unit_price": 55, "lead_time_days": 3}

        # 1. Valid future ISO calendar date & valid future UTC timestamps -> blocked cleanly with 0 learning
        for future_dt in ("2027-01-01", "2027-01-01T00:00:00Z", "2026-11-04T22:30:00-05:00"):
            pid, _ = _new_project("Compare supplier quotes")
            out = dl.advance_deliberate_project(
                pid,
                use_live_worker=False,
                quotes_data=[{**base_quote, "effective_date": future_dt}],
                as_of_date="2026-11-04",
            )
            assert out["final_cycle_phase"] == "blocked", f"Future date {future_dt} was not blocked: {out}"
            assert out["establishes_protected_acceptance"] is False
            assert [r for r in dl.query_verified_procedures("supplier_option_evaluation") if r["project_id"] == pid] == []

        # 2. Impossible calendar dates & non-padded malformed dates -> field-specific ValueError + 0 learning
        for bad_dt in ("2026-02-31", "2025-02-29", "2027-1-1", "11/04/2026"):
            pid_bad, _ = _new_project("Compare supplier quotes")
            with pytest.raises(ValueError) as exc_info:
                dl.advance_deliberate_project(
                    pid_bad,
                    use_live_worker=False,
                    quotes_data=[{**base_quote, "effective_date": bad_dt}],
                    as_of_date="2026-11-04",
                )
            err_msg = str(exc_info.value)
            assert "effective_date" in err_msg
            assert bad_dt in err_msg
            assert [r for r in dl.query_verified_procedures("supplier_option_evaluation") if r["project_id"] == pid_bad] == []

            # Direct tool invocation without intake wrapper also fails closed
            direct_res = tc_mod.resolve_quote_revisions(
                [{**base_quote, "effective_date": bad_dt}],
                as_of_date="2026-11-04",
            )
            assert direct_res["resolved_quotes"] == {}
            assert len(direct_res["invalid_date_records"]) == 1
            assert direct_res["invalid_date_records"][0]["field"] == "effective_date"

        # 3. Malformed valid_until field specifically names `valid_until`
        pid_vu, _ = _new_project("Compare supplier quotes")
        with pytest.raises(ValueError) as vu_exc:
            dl.advance_deliberate_project(
                pid_vu,
                use_live_worker=False,
                quotes_data=[{**base_quote, "effective_date": "2026-01-01", "valid_until": "2026-04-31"}],
                as_of_date="2026-11-04",
            )
        assert "valid_until" in str(vu_exc.value)
        assert "2026-04-31" in str(vu_exc.value)

    def test_d1_2_mixed_current_and_future_timestamp_revisions_consistent_across_all_downstream_tools(
        self, isolated_db: Path
    ) -> None:
        mixed_quotes = [
            # Eligible UTC timestamp on 2026-11-04 (`2026-11-05T01:00:00+05:00` == `2026-11-04T20:00:00Z`)
            {"supplier_id": "SUP-A", "revision": 1, "unit_price": "58.00", "delivery_days": 5, "effective_date": "2026-11-05T01:00:00+05:00"},
            # Ineligible future UTC timestamp (`2027-01-01T00:00:00Z`) offering an artificially cheaper $30 price
            {"supplier_id": "SUP-A", "revision": 2, "unit_price": "30.00", "delivery_days": 4, "effective_date": "2027-01-01T00:00:00Z"},
            # Eligible competing supplier
            {"supplier_id": "SUP-B", "revision": 1, "unit_price": "64.00", "delivery_days": 6, "effective_date": "2026-10-15"},
        ]
        pid, _ = _new_project("Compare supplier quotes and synthesize recommendation", constraints=["Maximum budget: $900"])
        out = dl.advance_deliberate_project(
            pid,
            use_live_worker=False,
            quotes_data=mixed_quotes,
            as_of_date="2026-11-04",
        )
        assert out["final_cycle_phase"] == "completed"
        assert out["establishes_protected_acceptance"] is True

        tcs = {tc["task_key"]: tc for tc in wm.list_task_contracts(pid)}
        t2_sum = tcs["t2_evaluate_constraints"]["output_summary"]
        assert t2_sum["recommended_supplier"] == "SUP-A"
        assert t2_sum["recommended_revision"] == 1
        assert t2_sum["total_cost"] == "580.00"
        assert len(t2_sum["comparison_snapshot"]["quote_resolution"]["future_revisions_excluded"]) == 1

        t3_art_id = tcs["t3_synthesize_recommendation"]["output_artifact_ids"][-1]
        memo_path = Path(am.resolve_for_download(pid, t3_art_id)["path"])
        memo_text = memo_path.read_text(encoding="utf-8")
        assert "SUP-A" in memo_text
        assert "580.00" in memo_text
        assert "300.00" not in memo_text


class TestPhase101M1PolarityAlternativeAndWordCurrency:
    """DELIB-024 (`M1.2`): Negated winners, alternative recommendations, and numeric/word currency units."""

    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("I recommend SUP-A at $550.00. Actually, the final price is 770 dollars.", False),
            ("I recommend SUP-A at $550.00. Actually, the final price is seven hundred and seventy dollars.", False),
            ("I recommend SUP-A at five hundred fifty dollars and ninety-nine cents based on delivery.", False),
            ("Do not choose SUP-A at $550.00. Go with SUP-B instead.", False),
            ("SUP-A ($550.00) is not recommended for this contract; SUP-B is our choice.", False),
            ("Avoid SUP-A at $550.00 and opt for SUP-B ($700.00) for regional coverage.", False),
            ("SUP-A quoted $550.00 for 10 units and SUP-B quoted $700.00 for 10 units.", False),
            ("I recommend SUP-A at $550.00. Its delivery takes 3 days.", True),
            ("I recommend SUP-A at five hundred and fifty dollars instead of SUP-B ($700.00) for 3-day delivery.", True),
            ("We choose SUP-A at 550 dollars rather than SUP-B at seven hundred dollars under the one thousand dollar budget.", True),
        ],
    )
    def test_m1_2_polarity_alternative_and_word_currency_matrix(self, text: str, expected: bool) -> None:
        facts = {
            "expected_supplier": "SUP-A",
            "expected_total_cost": "550.00",
            "all_option_costs": {"SUP-A": "550.00", "SUP-B": "700.00"},
            "max_budget": "1000.00",
        }
        checks = cp.evaluate_recommendation_memo_grounding(text, facts)
        actual = bool(checks) and all(c["passed"] for c in checks)
        assert actual is expected, f"Expected {expected} for {text!r}, got {checks}"

    def test_m1_2_staged_artifact_and_final_publication_reject_inverted_and_word_contradiction_memos(
        self, isolated_db: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from app.database import db_transaction
        from app.services.orchestration.common import now_iso

        facts = {
            "expected_supplier": "SUP-A",
            "expected_total_cost": "550.00",
            "expected_revision": 1,
            "disqualified_ids": ["SUP-B"],
            "all_option_costs": {"SUP-A": "550.00", "SUP-B": "700.00"},
            "max_budget": "650.00",
        }
        bad_staged_md = "Do not choose SUP-A at $550.00. Go with SUP-B instead."

        # 1. Direct staged work-boundary test: staged artifact is marked 'invalid' and contract fails verification
        pid_stage, run_id_stage = _new_project("Stage memo boundary test")
        wm.register_task_contract(
            pid_stage,
            run_id=run_id_stage,
            task_key="t3_stage_memo",
            purpose="Test staged memo rejection",
            expected_output="supplier_recommendation.md",
            selected_tool="create_or_revise_artifact",
            verifier_id="verifier:grounded_recommendation_memo_v1",
        )
        res_stage = wm.execute_checkpointed_work_boundary(
            pid_stage,
            "t3_stage_memo",
            lambda _pkt: {
                "epistemic_category": "derived_result",
                "statement": "Staged inverted memo",
                "staged_markdown": bad_staged_md,
                "authoritative_comparison": facts,
                "publish_artifact": {
                    "filename": "supplier_recommendation.md",
                    "content_bytes": bad_staged_md.encode("utf-8"),
                },
            },
            verifier_fn=dl._verify_grounded_recommendation_memo,
        )
        assert res_stage["task_status"] == "failed"
        staged_arts = am.list_artifacts(pid_stage)
        assert len(staged_arts) == 1
        assert staged_arts[0]["validation_state"] == "invalid"

        # 2. Full project finalization path: worker emitting word-currency contradiction blocks cleanly with 0 valid memos & 0 learning
        def _bad_word_worker(**kw: Any) -> Dict[str, Any]:
            pid_w = str(kw.get("project_id") or "")
            lid = f"lease_m12_{uuid.uuid4().hex[:10]}"
            tid = f"task_m12_{uuid.uuid4().hex[:10]}"
            idem = f"idem_m12_{uuid.uuid4().hex[:10]}"
            exec_id = f"exec_m12_{uuid.uuid4().hex[:10]}"
            ts = now_iso()
            with db_transaction() as c:
                c.execute(
                    "INSERT OR IGNORE INTO infrastructure_nodes (id, name, role, hostname, ip_address, health_status, is_enabled, created_at, updated_at) VALUES ('node-m12', 'Sim', 'vps_worker', 'localhost', '127.0.0.1', 'online', 1, ?, ?)",
                    (ts, ts),
                )
                c.execute(
                    "INSERT INTO tasks (id, title, description, task_type, status, assigned_worker, idempotency_key, project_id, created_at, updated_at) VALUES (?, 'sim', 'sim', 'inference', 'completed', 'node-m12', ?, ?, ?, ?)",
                    (tid, idem, pid_w, ts, ts),
                )
                c.execute(
                    "INSERT INTO worker_task_leases (id, task_id, worker_id, idempotency_key, status, leased_at, lease_expires_at, heartbeat_at, created_at, updated_at) VALUES (?, ?, 'node-m12', ?, 'completed', ?, ?, ?, ?, ?)",
                    (lid, tid, idem, ts, ts, ts, ts, ts),
                )
                c.execute(
                    "INSERT INTO worker_executions (id, task_id, lease_id, worker_id, idempotency_key, status, exit_code, started_at, completed_at, runtime_seconds, created_at) VALUES (?, ?, ?, 'node-m12', ?, 'success', 0, ?, ?, 0.2, ?)",
                    (exec_id, tid, lid, idem, ts, ts, ts),
                )
            return {
                "status": "completed",
                "response": "I recommend SUP-A at $550.00. Actually, the final price is seven hundred seventy dollars.",
                "lease_id": lid,
                "task_id": tid,
                "execution_id": exec_id,
                "idempotency_key": idem,
                "model": "qwen2.5:3b",
                "gen_tokens": 24,
                "prompt_tokens": 80,
                "truncated": False,
            }

        monkeypatch.setattr(dl, "execute_native_worker_inference", _bad_word_worker)
        quotes = [
            {"supplier_id": "SUP-A", "revision": 1, "unit_price": "55.00", "delivery_days": 4, "effective_date": "2026-01-01"},
            {"supplier_id": "SUP-B", "revision": 1, "unit_price": "70.00", "delivery_days": 6, "effective_date": "2026-01-01"},
        ]
        pid_full, _ = _new_project("Evaluate supplier quotes", ["Maximum budget: $650.00"])
        out_full = dl.advance_deliberate_project(pid_full, quotes_data=quotes, use_live_worker=True, max_steps=5)
        assert out_full["final_cycle_phase"] == "blocked"
        assert out_full["establishes_protected_acceptance"] is False
        valid_memos = [
            a for a in am.list_artifacts(pid_full)
            if a.get("filename") == "supplier_recommendation.md" and a.get("validation_state") == "valid"
        ]
        assert valid_memos == []
        assert [r for r in dl.query_verified_procedures("supplier_option_evaluation") if r["project_id"] == pid_full] == []


class TestPhase101C1AuthoritativeReceiptAndFinalization:
    """DELIB-025 (`C1.2`): Authoritative checkpoint contract-revision, signature, and artifact binding."""

    def test_c1_2_helper_and_real_finalization_reject_stale_contract_missing_sig_and_stale_artifact(
        self, isolated_db: Path
    ) -> None:
        from app.database import db_transaction
        from app.services.orchestration.common import jdump

        # 1. Baseline legitimate completion (issuance at rev 1 -> atomic CAS commit to rev 2)
        pid_ok, _ = _new_project("Analyze structured dataset")
        dl.record_project_domain_inputs(pid_ok, dataset_rows=[{"x": 10}, {"x": 20}], value_field="x")
        out_ok = dl.advance_deliberate_project(pid_ok, use_live_worker=False)
        assert out_ok["final_cycle_phase"] == "completed"
        assert out_ok["establishes_protected_acceptance"] is True

        tc = wm.list_task_contracts(pid_ok)[0]
        assert tc["contract_revision"] == 2
        assert cp._evaluate_contract_receipt_obligation(tc) is None

        # Helper-level synthetic +10 contract revision drift rejected against authoritative checkpoint
        stale_snap_ob = cp._evaluate_contract_receipt_obligation({**tc, "contract_revision": tc["contract_revision"] + 10})
        assert stale_snap_ob is not None
        assert "stale_contract_revision" in stale_snap_ob

        # 2. Real finalization path: stale contract revision persisted in SQLite after verification
        pid_c, _ = _new_project("Analyze structured dataset")
        dl.record_project_domain_inputs(pid_c, dataset_rows=[{"x": 1}, {"x": 3}], value_field="x")
        assert dl.advance_deliberate_project(pid_c, use_live_worker=False, enable_procedure_learning=False)["final_cycle_phase"] == "completed"
        with db_transaction() as c:
            c.execute(
                "UPDATE project_task_contracts SET contract_revision = contract_revision + 10 WHERE project_id = ?",
                (pid_c,),
            )
        fin_stale_c = dl.advance_deliberate_project(pid_c, use_live_worker=False)
        assert fin_stale_c["final_cycle_phase"] == "verify"
        assert fin_stale_c["verification_scope"] == "unverified_or_stale_receipt"
        assert fin_stale_c["establishes_protected_acceptance"] is False
        assert any("stale_contract_revision" in ob for ob in fin_stale_c["open_obligations"])
        assert [r for r in dl.query_verified_procedures("structured_data_analysis") if r["project_id"] == pid_c] == []

        # 3. Real finalization path: stripped signature on persisted verification_receipt
        pid_sig, _ = _new_project("Analyze structured dataset")
        dl.record_project_domain_inputs(pid_sig, dataset_rows=[{"x": 4}, {"x": 8}], value_field="x")
        assert dl.advance_deliberate_project(pid_sig, use_live_worker=False, enable_procedure_learning=False)["final_cycle_phase"] == "completed"
        tc_sig = wm.list_task_contracts(pid_sig)[0]
        unsigned_rec = {k: v for k, v in tc_sig["verification_receipt"].items() if k != "signature"}
        with db_transaction() as c:
            c.execute(
                "UPDATE project_task_contracts SET verification_receipt_json = ? WHERE project_id = ?",
                (jdump(unsigned_rec), pid_sig),
            )
        fin_unsigned = dl.advance_deliberate_project(pid_sig, use_live_worker=False)
        assert fin_unsigned["final_cycle_phase"] == "verify"
        assert fin_unsigned["verification_scope"] == "unverified_or_stale_receipt"
        assert fin_unsigned["establishes_protected_acceptance"] is False
        assert any("unsigned_verification_receipt" in ob for ob in fin_unsigned["open_obligations"])
        assert [r for r in dl.query_verified_procedures("structured_data_analysis") if r["project_id"] == pid_sig] == []

        # 4. Real finalization path: output artifact invalidated or SHA-256 mutated after receipt issuance
        pid_art, _ = _new_project("Analyze structured dataset")
        dl.record_project_domain_inputs(pid_art, dataset_rows=[{"x": 5}, {"x": 9}], value_field="x")
        assert dl.advance_deliberate_project(pid_art, use_live_worker=False, enable_procedure_learning=False)["final_cycle_phase"] == "completed"
        tc_art = wm.list_task_contracts(pid_art)[0]
        art_id = tc_art["output_artifact_ids"][-1]
        with db_transaction() as c:
            c.execute(
                "UPDATE artifact_metadata SET sha256 = ? WHERE id = ?",
                ("0" * 64, art_id),
            )
        fin_art = dl.advance_deliberate_project(pid_art, use_live_worker=False)
        assert fin_art["final_cycle_phase"] == "verify"
        assert fin_art["verification_scope"] == "unverified_or_stale_receipt"
        assert fin_art["establishes_protected_acceptance"] is False
        assert any(
            ("corrupted_or_tampered_artifact_bytes" in ob or "artifact_sha256_mismatch" in ob)
            for ob in fin_art["open_obligations"]
        )
        assert [r for r in dl.query_verified_procedures("structured_data_analysis") if r["project_id"] == pid_art] == []


class TestPhase101RevisedDeliverableVsIrrelevantEvidenceAndCoordinatorAST:
    """DELIB-026 & DELIB-027: Coordinator AST span reconciliation and revised deliverable vs irrelevant evidence."""

    def test_delib026_coordinator_ast_span_reconciled_below_5ba8e55_baseline(self) -> None:
        import ast

        dl_path = Path(dl.__file__).resolve()
        tree = ast.parse(dl_path.read_text(encoding="utf-8"))
        fn_map = {
            node.name: (node.end_lineno - node.lineno + 1, sum(1 for n in ast.walk(node) if isinstance(n, ast.If)))
            for node in tree.body
            if isinstance(node, ast.FunctionDef)
        }
        scoped_span, scoped_ifs = fn_map["_advance_deliberate_project_scoped"]
        wrapper_span, _ = fn_map["advance_deliberate_project"]
        # Reconciled below 5ba8e55's 431-line / 30-if baseline and within the 250-450 coordinator target
        assert scoped_span <= 410, f"Expected _advance_deliberate_project_scoped <= 410 AST lines, got {scoped_span}"
        assert scoped_ifs <= 26, f"Expected _advance_deliberate_project_scoped <= 26 if-branches, got {scoped_ifs}"
        assert wrapper_span <= 45

    def test_delib027_revised_deliverable_without_failed_task_vs_irrelevant_attached_evidence(
        self, isolated_db: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from app.database import db_transaction
        from app.services.orchestration.common import now_iso

        def _make_replan_worker(plan_json: str):
            def _worker(**kw: Any) -> Dict[str, Any]:
                pid_w = str(kw.get("project_id") or "")
                lid = f"lease_p102_{uuid.uuid4().hex[:10]}"
                tid = f"task_p102_{uuid.uuid4().hex[:10]}"
                idem = f"idem_p102_{uuid.uuid4().hex[:10]}"
                exec_id = f"exec_p102_{uuid.uuid4().hex[:10]}"
                ts = now_iso()
                with db_transaction() as c:
                    c.execute(
                        "INSERT OR IGNORE INTO infrastructure_nodes (id, name, role, hostname, ip_address, health_status, is_enabled, created_at, updated_at) VALUES ('node-p102', 'Sim', 'vps_worker', 'localhost', '127.0.0.1', 'online', 1, ?, ?)",
                        (ts, ts),
                    )
                    c.execute(
                        "INSERT INTO tasks (id, title, description, task_type, status, assigned_worker, idempotency_key, project_id, created_at, updated_at) VALUES (?, 'sim', 'sim', 'inference', 'completed', 'node-p102', ?, ?, ?, ?)",
                        (tid, idem, pid_w, ts, ts),
                    )
                    c.execute(
                        "INSERT INTO worker_task_leases (id, task_id, worker_id, idempotency_key, status, leased_at, lease_expires_at, heartbeat_at, created_at, updated_at) VALUES (?, ?, 'node-p102', ?, 'completed', ?, ?, ?, ?, ?)",
                        (lid, tid, idem, ts, ts, ts, ts, ts),
                    )
                    c.execute(
                        "INSERT INTO worker_executions (id, task_id, lease_id, worker_id, idempotency_key, status, exit_code, started_at, completed_at, runtime_seconds, created_at) VALUES (?, ?, ?, 'node-p102', ?, 'success', 0, ?, ?, 0.2, ?)",
                        (exec_id, tid, lid, idem, ts, ts, ts),
                    )
                return {
                    "status": "completed",
                    "response": plan_json,
                    "lease_id": lid,
                    "task_id": tid,
                    "execution_id": exec_id,
                    "idempotency_key": idem,
                    "model": "qwen2.5:3b",
                    "gen_tokens": 90,
                    "prompt_tokens": 310,
                    "truncated": False,
                }
            return _worker

        web_bundle = {
            "html_content": "<html><body><main id='status-board'><button id='ack-btn'>Acknowledge</button></main></body></html>",
            "required_elements": ["status-board", "ack-btn"],
        }
        plan_payload = json.dumps({
            "rationale": "Stage 1 research succeeded; add web dashboard verification contract for newly steered deliverable.",
            "supersede_blocked_task_keys": [],
            "add_or_replace_contracts": [
                {
                    "task_key": "t2_steered_web_verification",
                    "purpose": "Verify interactive status-board DOM selectors for steered deliverable",
                    "expected_output": "web_verification.json",
                    "depends_on_task_keys": ["t1_retrieve_and_synthesize_sources"],
                    "selected_tool": "verify_web_application_behavior",
                    "validated_arguments": {},
                    "verifier_id": "verifier:web_app_verification_v1",
                }
            ],
        })
        monkeypatch.setattr(dl, "execute_native_worker_inference", _make_replan_worker(plan_payload))

        def _seed_completed_research_project(tag: str) -> tuple[str, Dict[str, Any]]:
            pid, _ = _new_project(f"Search and retrieve RFC 9110 caching sources [{tag}]")
            wm.record_epistemic_item(
                pid,
                epistemic_category="source_observation",
                statement="RFC 9110 Section 5.2 specifies Cache-Control directives for HTTP caches.",
                verification_status="observed",
                source_refs=["https://www.rfc-editor.org/rfc/rfc9110"],
                qualifiers={"effective_date": "2026-06-01"},
            )
            dl.record_project_domain_inputs(pid, research_queries=["RFC 9110 Cache-Control"])
            r1 = dl.advance_deliberate_project(pid, use_live_worker=False)
            assert r1["final_cycle_phase"] == "completed"
            tc1 = wm.get_task_contract(pid, "t1_retrieve_and_synthesize_sources")
            assert tc1["status"] == "verified"
            return pid, tc1

        # A. Irrelevant attached evidence (web_app_bundle attached WITHOUT any requirement change):
        #    Even with enable_adaptive_planning=True, 0 replans and 0 steps occur!
        pid_irrel, tc1_irrel = _seed_completed_research_project("irrelevant_evidence")
        dl.record_project_domain_inputs(pid_irrel, web_app_bundle=web_bundle)
        out_irrel = dl.advance_deliberate_project(pid_irrel, use_live_worker=True, enable_adaptive_planning=True)
        assert out_irrel["steps_executed"] == []
        assert out_irrel["adaptive_replan_events"] == []
        assert out_irrel["final_cycle_phase"] == "completed"
        assert wm.get_task_contract(pid_irrel, "t1_retrieve_and_synthesize_sources")["verification_receipt"]["signature"] == tc1_irrel["verification_receipt"]["signature"]

        # B1. Revised deliverable steered WITHOUT a failed task in STANDARD mode (`enable_adaptive_planning=False`):
        #     Preserves Stage 1 verified task, runs 0 replans, and honestly reports partial_progress (not false completed!)
        pid_std, tc1_std = _seed_completed_research_project("steered_standard")
        intake_mod.apply_user_steering_update(
            pid_std,
            added_deliverables=["Verify the interactive status-board web application bundle DOM controls."],
            reason="Added status-board web verification deliverable",
        )
        dl.record_project_domain_inputs(pid_std, web_app_bundle=web_bundle)
        out_std = dl.advance_deliberate_project(pid_std, use_live_worker=True, enable_adaptive_planning=False)
        assert out_std["adaptive_replan_events"] == []
        assert out_std["final_cycle_phase"] == "execute"
        assert out_std["verification_scope"] == "partial_progress"
        assert out_std["establishes_protected_acceptance"] is False
        assert len(out_std["integration_check"]["uncovered_requirements"]) >= 1
        assert wm.get_task_contract(pid_std, "t1_retrieve_and_synthesize_sources")["contract_revision"] == tc1_std["contract_revision"]

        # B2. Revised deliverable steered WITHOUT a failed task in ADAPTIVE mode (`enable_adaptive_planning=True`):
        #     Preserves Stage 1 verified task untouched, replans for uncovered deliverable, verifies Stage 2, and completes!
        pid_adp, tc1_adp = _seed_completed_research_project("steered_adaptive")
        intake_mod.apply_user_steering_update(
            pid_adp,
            added_deliverables=["Verify the interactive status-board web application bundle DOM controls."],
            reason="Added status-board web verification deliverable",
        )
        dl.record_project_domain_inputs(pid_adp, web_app_bundle=web_bundle)
        out_adp = dl.advance_deliberate_project(pid_adp, use_live_worker=True, enable_adaptive_planning=True)
        assert out_adp["final_cycle_phase"] == "completed"
        assert out_adp["verification_scope"] == "verified_for_scope"
        assert out_adp["establishes_protected_acceptance"] is True
        assert len(out_adp["adaptive_replan_events"]) == 1
        assert out_adp["adaptive_replan_events"][0]["replanned"] is True
        assert out_adp["adaptive_replan_events"][0]["trigger"] == "uncovered_revised_requirements"
        tc1_after = wm.get_task_contract(pid_adp, "t1_retrieve_and_synthesize_sources")
        assert tc1_after["contract_revision"] == tc1_adp["contract_revision"]
        assert tc1_after["verification_receipt"]["signature"] == tc1_adp["verification_receipt"]["signature"]
        assert wm.get_task_contract(pid_adp, "t2_steered_web_verification")["status"] == "verified"








