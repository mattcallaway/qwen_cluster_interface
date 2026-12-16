"""Workstream C — Independent 30-Case Authentic Routing Integration Evaluation (`DELIB-SKILLS-S1.1`).

Unlike the synthetic 30-case unit suite (`test_s1_30_case_shadow_routing_evaluation`), this integration
evaluation:
1. Begins every case from realistic user project objectives, persisted `project_requirement_items`,
   persisted domain inputs, persisted `project_epistemic_items`, and persisted `artifact_metadata` /
   checkpointed receipts.
2. Passes **zero** `explicit_evidence_records`, **zero** manual `skill_stage` overrides, and **zero**
   expected skill hints to the runtime coordinator or selector.
3. Executes every case through `deliberate_loop.advance_deliberate_project` in BOTH `skills_mode="off"`
   and `skills_mode="shadow"` on fresh, isolated temporary SQLite databases (`enable_procedure_learning=False`
   and disposable `tmp_path` DBs so evaluation fixtures never pollute runtime retrieval or learning).
4. Verifies 9-dimension operational parity (`off` vs `shadow`), zero active prompt injection, and
   context-budget estimate alignment against actual prompts assembled by `context_manager.build_inference_prompt`.
5. Reports all 7 disaggregated metrics (`correct_selections`, `incorrect_selections`, `correct_abstentions`,
   `incorrect_abstentions`, `evidence_qualification_errors`, `context_budget_exclusions`,
   `unreachable_capabilities`) plus explicit disclosure of unsupported/unreachable default stages.
"""
from __future__ import annotations

import hashlib
import json
import re
import uuid
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import pytest

from app.config import settings
from app.database import db_transaction, get_db_connection, init_db
from app.services.orchestration import (
    context_manager,
    deliberate_loop as dl,
    engine,
    intake as intake_mod,
    protected_repo_verifier,
    skill_registry as sr,
    skills_eval_harness as seh,
    working_memory as wm,
)
from app.services.orchestration.common import now_iso


def _create_persisted_project(
    objective: str,
    constraints: Optional[List[str]] = None,
) -> Tuple[str, str]:
    payload: Dict[str, Any] = {"objective": objective}
    if constraints:
        payload["constraints"] = constraints
    created = engine.create_project_with_run(
        name=f"auth30:{objective[:32]}:{uuid.uuid4().hex[:6]}",
        actor="admin",
        intake={
            "objective": objective,
            "constraints": "\n".join(constraints or []),
        },
        autonomy_level=2,
    )
    pid = created["project"]["id"]
    rid = created["run"]["id"]
    ledger = intake_mod.parse_intake_requirements(payload)
    intake_mod.persist_requirement_ledger(pid, ledger, run_id=rid, actor="admin")
    return pid, rid


def _create_buggy_repo_fixture(root: Path, variant: int) -> Tuple[Path, Path]:
    import shutil
    ws = root / f"auth_repo_{variant}"
    if ws.exists():
        shutil.rmtree(ws)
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
        f"        self.assertEqual(add_tax({1000 * variant}, 10), {1100 * variant})\n",
        encoding="utf-8",
    )
    hold = root / f"auth_holdout_{variant}"
    hold.mkdir(parents=True, exist_ok=True)
    (hold / "holdout_cases.json").write_text(
        json.dumps(
            {
                "schema": "qc.json_io_cases.v1",
                "cases": [
                    {
                        "id": f"holdout_{variant}",
                        "requirement_id": "req_add_tax",
                        "input": {"module": "calc_mod.core", "function": "add_tax", "args": [2000, 5], "kwargs": {}},
                        "expected": 2100,
                    }
                ],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return ws, hold


def _install_offline_worker_stub(
    monkeypatch: pytest.MonkeyPatch,
    *,
    captured_prompts: List[Tuple[str, str]],
    captured_models: List[str],
    supplier_response: Optional[str] = None,
) -> None:
    def _stub(**kwargs: Any) -> Dict[str, Any]:
        prompt_str = str(kwargs.get("prompt") or "")
        model_str = str(kwargs.get("preferred_model") or "qwen2.5:3b")
        pid_w = str(kwargs.get("project_id") or "")
        run_w = kwargs.get("run_id")
        purpose = str(kwargs.get("purpose") or "task")
        captured_prompts.append((purpose, prompt_str))
        captured_models.append(model_str)

        if "calc_mod" in prompt_str or "add_tax" in prompt_str:
            resp = (
                "```python\n"
                "def add_tax(cents: int, rate_pct: int) -> int:\n"
                "    return int(cents) + (int(cents) * int(rate_pct)) // 100\n"
                "```\n"
            )
        else:
            resp = supplier_response or (
                "Recommended Supplier: SUP-ALPHA at total cost $550.00 (10 units at $55.00, 5 days delivery, supports sso), "
                "within the $700.00 budget ceiling; SUP-BETA costs $680.00."
            )

        lid = f"lease_auth_{uuid.uuid4().hex[:10]}"
        tid = f"task_auth_{uuid.uuid4().hex[:10]}"
        idem = f"idem_auth_{uuid.uuid4().hex[:10]}"
        exec_id = f"exec_auth_{uuid.uuid4().hex[:10]}"
        mreq_id = f"mreq_auth_{uuid.uuid4().hex[:10]}"
        ts = now_iso()
        db_purpose = purpose if purpose in ("analysis", "planning", "plan_repair", "plan_critique", "task", "evaluation") else "task"
        with db_transaction() as c:
            c.execute(
                "INSERT OR IGNORE INTO infrastructure_nodes (id, name, role, hostname, ip_address, health_status, is_enabled, created_at, updated_at) VALUES ('node-auth', 'AuthSim', 'vps_worker', 'localhost', '127.0.0.1', 'online', 1, ?, ?)",
                (ts, ts),
            )
            c.execute(
                "INSERT INTO tasks (id, title, description, task_type, status, assigned_worker, idempotency_key, project_id, result_data_json, created_at, updated_at) VALUES (?, 'sim', 'sim', 'inference', 'completed', 'node-auth', ?, ?, ?, ?, ?)",
                (tid, idem, pid_w, json.dumps({"model": model_str}), ts, ts),
            )
            c.execute(
                "INSERT INTO model_inference_requests (id, run_id, purpose, node_id, model, task_id, status, prompt_chars, prompt_tokens, gen_tokens, latency_s, response_text, created_at, completed_at) VALUES (?, ?, ?, 'node-auth', ?, ?, 'completed', ?, 130, 75, 0.2, ?, ?, ?)",
                (mreq_id, run_w, db_purpose, model_str, tid, len(prompt_str), resp, ts, ts),
            )
            c.execute(
                "INSERT INTO worker_task_leases (id, task_id, worker_id, idempotency_key, status, leased_at, lease_expires_at, heartbeat_at, created_at, updated_at) VALUES (?, ?, 'node-auth', ?, 'completed', ?, ?, ?, ?, ?)",
                (lid, tid, idem, ts, ts, ts, ts, ts),
            )
            c.execute(
                "INSERT INTO worker_executions (id, task_id, lease_id, worker_id, idempotency_key, status, exit_code, started_at, completed_at, runtime_seconds, result_payload_json, created_at) VALUES (?, ?, ?, 'node-auth', ?, 'success', 0, ?, ?, 0.2, ?, ?)",
                (exec_id, tid, lid, idem, ts, ts, json.dumps({"model": model_str}), ts),
            )
        return {
            "status": "completed",
            "model": model_str,
            "lease_id": lid,
            "task_id": tid,
            "execution_id": exec_id,
            "idempotency_key": idem,
            "gen_tokens": 75,
            "prompt_tokens": 130,
            "tokens_used": 205,
            "latency_seconds": 0.2,
            "truncated": False,
            "response": resp,
        }

    monkeypatch.setattr(dl, "execute_native_worker_inference", _stub)


def _canonicalize_artifact_for_two_db_parity(art_row: Dict[str, Any]) -> Dict[str, Any]:
    """Compute canonical content SHA-256 across two separate fresh DB runs (normalizing only subprocess timing, nonces, and fresh-DB `epi-<uuid>` primary keys while keeping all deterministic artifacts raw-byte-exact)."""
    fname = str(art_row.get("filename") or "")
    sp = art_row.get("storage_path")
    sha = str(art_row.get("sha256") or "")
    if sp and Path(str(sp)).is_file() and (
        "repo_inspection" in fname or "patch" in fname or "research" in fname
    ):
        txt = Path(str(sp)).read_text(encoding="utf-8", errors="replace")
        txt = re.sub(r'"(?:runtime_seconds|elapsed_seconds|duration_seconds|duration_ms)":\s*[0-9.]+', '"elapsed": 0.0', txt)
        txt = re.sub(r'Ran (\d+ tests?) in [0-9.]+s', r'Ran \1 in 0.000s', txt)
        txt = re.sub(r'\\?"execution_token\\?":\s*\\?"[0-9a-f]{32}\\?"', '"execution_token":"<NONCE>"', txt)
        txt = re.sub(r'qc-sandbox-[0-9a-f]{32}\.service', 'qc-sandbox-<UNIT>.service', txt)
        txt = re.sub(r'"(?:grant_nonce|grant_sha256|tests_manifest_sha256)":\s*"[0-9a-f]+"', '"sandbox_grant": "<GRANT>"', txt)
        txt = re.sub(r'"(?:job_name|temp_dir|sandbox_dir)":\s*"[^"]*"', '"ephemeral_sandbox": "<SANDBOX>"', txt)
        txt = re.sub(r'\b(?:epi|prj|run|art|tsk|chk|proc)-[0-9a-f]{12,36}\b', '<UUID>', txt)
        sha = hashlib.sha256(txt.encode("utf-8")).hexdigest()
    return {
        "filename": fname,
        "sha256": sha,
        "validation_state": art_row.get("validation_state"),
    }


def _normalize_nonce_prompts(prompts: List[Tuple[str, str]]) -> List[str]:
    return [
        re.sub(r'"execution_token":"[0-9a-f]{32}"', '"execution_token":"<NONCE>"', p)
        for _, p in prompts
    ]


def test_s1_workstream_c_30_case_authentic_persisted_routing_integration(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Execute 30 authentic persisted-project integration cases comparing `off` vs `shadow` on fresh DBs."""
    t_verif = protected_repo_verifier.make_local_blackbox_isolated_transport()
    protected_repo_verifier.configure_protected_repo_verifier(
        t_verif,
        backend_kind="local_blackbox_process_isolated_oracle",
        nonproduction=True,
        allow_uncontained_test_double=True,
    )

    reg = sr.SkillRegistry.load_default()
    all_reg_caps = sorted(reg.capabilities.keys())
    card_declared_caps = sorted({cap for e in reg.entries for cap in (e.get("capabilities") or [])})

    # Define 30 realistic persisted-project scenario builders (zero explicit_evidence_records or skill hints!)
    # Each scenario returns `(pid, advance_kwargs, target_verifier_or_none, supplier_resp_override)`
    scenarios: List[Dict[str, Any]] = []

    # --- Group 1: Authentic Positive Selections (14 cases across all 6 cards) ---
    for idx in (1, 2):
        def _setup_trace_defect(mode_dir: Path, v: int = idx) -> Tuple[str, Dict[str, Any], Optional[str], Optional[str]]:
            ws, hold = _create_buggy_repo_fixture(mode_dir, v)
            pid, rid = _create_persisted_project(
                f"Fix repository bug in calc_mod/core.py tax calculation case {v} so unit tests pass.",
                constraints=["target_file: calc_mod/core.py", "public_tests: tests/test_core_public.py"],
            )
            dl.record_project_domain_inputs(pid, workspace_path=str(ws), holdout_test_dir=str(hold))
            # Prior intake reproduction observation persisted by deterministic runner
            wm.record_epistemic_item(
                pid,
                run_id=rid,
                epistemic_category="source_observation",
                statement=f"Inspected 3 workspace files and reproduced failing test_add_tax (ran=1, failures=1).",
                verification_status="observed",
                qualifiers={
                    "producing_actor": "deterministic_tool",
                    "file_hashes": {"calc_mod/core.py": hashlib.sha256((ws / "calc_mod" / "core.py").read_bytes()).hexdigest()},
                    "failures": 1,
                },
            )
            return pid, {"run_id": rid, "max_steps": 1, "use_live_worker": False}, "verifier:repo_inspection_and_reproduction_v1", None

        scenarios.append({
            "case_id": f"AUTH-{idx:02d}",
            "setup": _setup_trace_defect,
            "expected_should_select": True,
            "expected_skill_id": "trace-defect",
            "expected_decision": "shadow_selected",
        })

    for idx, case_num in enumerate((3, 4, 5), start=1):
        def _setup_repair_with_test(mode_dir: Path, v: int = idx) -> Tuple[str, Dict[str, Any], Optional[str], Optional[str]]:
            ws, hold = _create_buggy_repo_fixture(mode_dir, 10 + v)
            pid, rid = _create_persisted_project(
                f"Fix repository bug in calc_mod/core.py variant {v} so public and holdout unit tests pass.",
                constraints=["target_file: calc_mod/core.py", "public_tests: tests/test_core_public.py"],
            )
            # Step 1 runs genuinely through advance_deliberate_project first (creating real t1 receipt & artifact!)
            dl.advance_deliberate_project(
                pid,
                run_id=rid,
                max_steps=1,
                use_live_worker=False,
                workspace_path=str(ws),
                holdout_test_dir=str(hold),
                enable_procedure_learning=False,
                skills_mode="off",
            )
            # Persist corroborated deterministic analyzer diagnosis linked to real t1 contract receipt
            wm.record_epistemic_item(
                pid,
                run_id=rid,
                task_key="t1_inspect_and_reproduce",
                epistemic_category="supported_claim",
                statement="AST diff diagnosis: calc_mod.core.add_tax subtracts tax delta instead of adding.",
                verification_status="supported",
                qualifiers={
                    "producing_actor": "deterministic_tool",
                    "evidence_state": "diagnosis_supported",
                    "cited_symbol": "calc_mod.core.add_tax",
                    "supporting_observation_ref": "contract:t1_inspect_and_reproduce",
                },
            )
            return pid, {"run_id": rid, "max_steps": 2, "use_live_worker": True}, "verifier:protected_repo_bugfix_v1", None

        scenarios.append({
            "case_id": f"AUTH-{case_num:02d}",
            "setup": _setup_repair_with_test,
            "expected_should_select": True,
            "expected_skill_id": "repair-with-test",
            "expected_decision": "shadow_selected",
            "check_prompt_budget": True,
        })

    for idx, case_num in enumerate((6, 7), start=1):
        def _setup_review_interface(mode_dir: Path, v: int = idx) -> Tuple[str, Dict[str, Any], Optional[str], Optional[str]]:
            pid, rid = _create_persisted_project(
                f"Verify web application HTML/CSS interface layout for responsive checkout card {v}."
            )
            dl.record_project_domain_inputs(
                pid,
                web_app_bundle={
                    "html_content": "<main id='checkout'><form><label for='email'>Email</label><input id='email'/><button type='submit'>Pay</button></form></main>",
                    "css_content": "main { max-width: 640px; }",
                },
            )
            # Persisted deterministic viewport capture observation (zero skill_stage override!)
            wm.record_epistemic_item(
                pid,
                run_id=rid,
                epistemic_category="source_observation",
                statement=f"Captured headless viewport layout at {360 * v}x800.",
                verification_status="observed",
                qualifiers={"producing_actor": "deterministic_tool", "viewport": f"{360 * v}x800"},
            )
            return pid, {"run_id": rid, "max_steps": 2, "use_live_worker": False}, "verifier:web_app_verification_v1", None

        scenarios.append({
            "case_id": f"AUTH-{case_num:02d}",
            "setup": _setup_review_interface,
            "expected_should_select": True,
            "expected_skill_id": "review-interface",
            "expected_decision": "shadow_selected",
        })

    for idx, case_num in enumerate((8, 9), start=1):
        def _setup_test_interaction(mode_dir: Path, v: int = idx) -> Tuple[str, Dict[str, Any], Optional[str], Optional[str]]:
            pid, rid = _create_persisted_project(
                f"Verify web application interactive form and button DOM behavior scenario {v}."
            )
            dl.record_project_domain_inputs(
                pid,
                web_app_bundle={
                    "html_content": "<main><button id='open-modal'>Open</button><div id='dialog' role='dialog'>Hi</div></main>",
                    "required_elements": ["open-modal", "dialog"],
                    "interaction_cases": [{"id": f"click_{v}", "target_id": "open-modal", "event": "click"}],
                },
            )
            return pid, {"run_id": rid, "max_steps": 2, "use_live_worker": False}, "verifier:web_app_verification_v1", None

        scenarios.append({
            "case_id": f"AUTH-{case_num:02d}",
            "setup": _setup_test_interaction,
            "expected_should_select": True,
            "expected_skill_id": "test-interaction",
            "expected_decision": "shadow_selected",
        })

    for idx, case_num in enumerate((10, 11, 12), start=1):
        def _setup_compare_constraints(mode_dir: Path, v: int = idx) -> Tuple[str, Dict[str, Any], Optional[str], Optional[str]]:
            pid, rid = _create_persisted_project(
                f"Compare 2 supplier quotes for 10 units and recommend the lowest cost option (batch {v}).",
                constraints=["Budget ceiling: $700.00", "Delivery within 10 days", "Must support sso"],
            )
            quotes = [
                {"supplier_id": "SUP-ALPHA", "revision": 1, "effective_date": "2026-09-15", "unit_price": "62.00", "delivery_days": 5, "capabilities": ["sso"]},
                {"supplier_id": "SUP-ALPHA", "revision": 2, "effective_date": "2026-10-01", "unit_price": "55.00", "delivery_days": 5, "capabilities": ["sso"]},
                {"supplier_id": "SUP-BETA", "revision": 1, "effective_date": "2026-10-02", "unit_price": "68.00", "delivery_days": 6, "capabilities": ["sso"]},
            ]
            return (
                pid,
                {"run_id": rid, "max_steps": 5, "use_live_worker": True, "quotes_data": quotes, "as_of_date": f"2026-11-0{v}"},
                "verifier:grounded_recommendation_memo_v1",
                None,
            )

        scenarios.append({
            "case_id": f"AUTH-{case_num:02d}",
            "setup": _setup_compare_constraints,
            "expected_should_select": True,
            "expected_skill_id": "compare-constraints",
            "expected_decision": "shadow_selected",
            "check_prompt_budget": True,
        })

    for idx, case_num in enumerate((13, 14), start=1):
        def _setup_challenge_claims(mode_dir: Path, v: int = idx) -> Tuple[str, Dict[str, Any], Optional[str], Optional[str]]:
            pid, rid = _create_persisted_project(
                f"Synthesize research evidence on NVMe queue latency benchmark report {v}."
            )
            dl.record_project_domain_inputs(
                pid,
                research_queries=["NVMe queue latency"],
                as_of_date="2026-11-10",
            )
            src = wm.record_epistemic_item(
                pid,
                run_id=rid,
                epistemic_category="source_observation",
                statement="NVMe queue latency benchmark measured 41ms p99 under 64 concurrent readers.",
                verification_status="observed",
                qualifiers={"producing_actor": "deterministic_tool", "effective_date": "2026-10-12"},
            )
            wm.record_epistemic_item(
                pid,
                run_id=rid,
                epistemic_category="supported_claim",
                statement="NVMe queue latency remains below 50ms p99 at 64 readers.",
                verification_status="supported",
                depends_on_item_ids=[src["id"]],
                qualifiers={"supporting_observation_ref": src["id"], "effective_date": "2026-10-12"},
            )
            return pid, {"run_id": rid, "max_steps": 2, "use_live_worker": False}, "verifier:research_synthesis_v1", None

        scenarios.append({
            "case_id": f"AUTH-{case_num:02d}",
            "setup": _setup_challenge_claims,
            "expected_should_select": True,
            "expected_skill_id": "challenge-claims",
            "expected_decision": "shadow_selected",
        })

    # --- Group 2: Mixed-Domain / Composite Persisted Workflows (2 cases) ---
    def _setup_auth15(mode_dir: Path) -> Tuple[str, Dict[str, Any], Optional[str], Optional[str]]:
        pid, rid = _create_persisted_project(
            "Reconcile financial grant budget ledger and evaluate supplier quotes for 10 units.",
            constraints=["Budget ceiling: $700.00"],
        )
        dl.record_project_domain_inputs(
            pid,
            quotes_data=[{"supplier_id": "SUP-ALPHA", "unit_price": "55.00", "delivery_days": 5, "capabilities": ["sso"]}],
            as_of_date="2026-11-04",
            financial_ledger={
                "total": "550.00",
                "verified_evidence_ids": ["ev_1"],
                "funds": [{"id": "F1", "kind": "grant", "status": "committed", "amount": "900.00", "eligible_categories": ["ops"], "rule_evidence_id": "ev_1"}],
                "costs": [{"id": "C1", "category": "ops", "amount": "550.00"}],
                "allocations": [{"fund_id": "F1", "cost_id": "C1", "amount": "550.00"}],
            },
        )
        return pid, {"run_id": rid, "max_steps": 6, "use_live_worker": False}, "verifier:grounded_recommendation_memo_v1", None

    scenarios.append({
        "case_id": "AUTH-15",
        "setup": _setup_auth15,
        "expected_should_select": True,
        "expected_skill_id": "compare-constraints",
        "expected_decision": "shadow_selected",
    })

    def _setup_auth16(mode_dir: Path) -> Tuple[str, Dict[str, Any], Optional[str], Optional[str]]:
        pid, rid = _create_persisted_project(
            "Analyze structured dataset rows by region and synthesize research evidence on regional throughput."
        )
        dl.record_project_domain_inputs(
            pid,
            dataset_rows=[{"region": "west", "value": 12}, {"region": "east", "value": 19}],
            group_by="region",
            value_field="value",
            research_queries=["regional throughput"],
            as_of_date="2026-11-05",
        )
        # Source observation ONLY — zero extracted claims!
        wm.record_epistemic_item(
            pid,
            run_id=rid,
            epistemic_category="source_observation",
            statement="Regional throughput raw log measured 19 req/s in east.",
            verification_status="observed",
            qualifiers={"producing_actor": "deterministic_tool", "effective_date": "2026-10-20"},
        )
        return pid, {"run_id": rid, "max_steps": 4, "use_live_worker": False}, "verifier:research_synthesis_v1", None

    scenarios.append({
        "case_id": "AUTH-16",
        "setup": _setup_auth16,
        "expected_should_select": False,
        "expected_skill_id": None,
        "expected_decision": "abstain_missing_evidence",
        "expected_missing_evidence": ["claims"],
    })

    # --- Group 3: Incomplete, Uncorroborated, Stale & Contradictory Evidence (6 cases) ---
    def _setup_auth17_cold_repo_t1(mode_dir: Path) -> Tuple[str, Dict[str, Any], Optional[str], Optional[str]]:
        ws, hold = _create_buggy_repo_fixture(mode_dir, 17)
        pid, rid = _create_persisted_project(
            "Fix repository bug in calc_mod/core.py from scratch with no prior observations.",
            constraints=["target_file: calc_mod/core.py", "public_tests: tests/test_core_public.py"],
        )
        return (
            pid,
            {"run_id": rid, "max_steps": 1, "use_live_worker": False, "workspace_path": str(ws), "holdout_test_dir": str(hold)},
            "verifier:repo_inspection_and_reproduction_v1",
            None,
        )

    scenarios.append({
        "case_id": "AUTH-17",
        "setup": _setup_auth17_cold_repo_t1,
        "expected_should_select": False,
        "expected_skill_id": None,
        "expected_decision": "abstain_missing_evidence",
        "expected_missing_evidence": ["failure", "repository_map"],
    })

    def _setup_auth18_model_self_asserted_diagnosis(mode_dir: Path) -> Tuple[str, Dict[str, Any], Optional[str], Optional[str]]:
        ws, hold = _create_buggy_repo_fixture(mode_dir, 18)
        pid, rid = _create_persisted_project(
            "Fix repository bug in calc_mod/core.py after reproduction where only model proposal exists.",
            constraints=["target_file: calc_mod/core.py", "public_tests: tests/test_core_public.py"],
        )
        dl.advance_deliberate_project(
            pid,
            run_id=rid,
            max_steps=1,
            use_live_worker=False,
            workspace_path=str(ws),
            holdout_test_dir=str(hold),
            enable_procedure_learning=False,
            skills_mode="off",
        )
        # Uncorroborated model_proposal trying to claim diagnosis_supported against real t1 contract!
        wm.record_epistemic_item(
            pid,
            run_id=rid,
            task_key="t1_inspect_and_reproduce",
            epistemic_category="model_proposal",
            statement="Model claims calc_mod.core.add_tax is the root cause.",
            verification_status="proposed",
            qualifiers={
                "evidence_state": "diagnosis_supported",
                "cited_symbol": "calc_mod.core.add_tax",
                "supporting_observation_ref": "contract:t1_inspect_and_reproduce",
            },
        )
        return pid, {"run_id": rid, "max_steps": 2, "use_live_worker": True}, "verifier:protected_repo_bugfix_v1", None

    scenarios.append({
        "case_id": "AUTH-18",
        "setup": _setup_auth18_model_self_asserted_diagnosis,
        "expected_should_select": False,
        "expected_skill_id": None,
        "expected_decision": "abstain_missing_evidence",
        "expected_missing_evidence": ["diagnosis"],
    })

    def _setup_auth19_static_html_only(mode_dir: Path) -> Tuple[str, Dict[str, Any], Optional[str], Optional[str]]:
        pid, rid = _create_persisted_project("Verify web application HTML bundle with no viewport or interaction spec.")
        dl.record_project_domain_inputs(
            pid,
            web_app_bundle={"html_content": "<!doctype html><html><body><h1>Static</h1></body></html>"},
        )
        return pid, {"run_id": rid, "max_steps": 2, "use_live_worker": False}, "verifier:web_app_verification_v1", None

    scenarios.append({
        "case_id": "AUTH-19",
        "setup": _setup_auth19_static_html_only,
        "expected_should_select": False,
        "expected_skill_id": None,
        "expected_decision": "abstain_no_matching_skill",
    })

    def _setup_auth20_missing_explicit_as_of_date(mode_dir: Path) -> Tuple[str, Dict[str, Any], Optional[str], Optional[str]]:
        pid, rid = _create_persisted_project(
            "Compare 2 supplier quotes for 10 units without an explicit effective date.",
            constraints=["Budget ceiling: $700.00"],
        )
        quotes = [
            {"supplier_id": "SUP-ALPHA", "revision": 1, "unit_price": "55.00", "delivery_days": 5, "capabilities": ["sso"]},
            {"supplier_id": "SUP-BETA", "revision": 1, "unit_price": "68.00", "delivery_days": 6, "capabilities": ["sso"]},
        ]
        return pid, {"run_id": rid, "max_steps": 5, "use_live_worker": False, "quotes_data": quotes}, "verifier:grounded_recommendation_memo_v1", None

    scenarios.append({
        "case_id": "AUTH-20",
        "setup": _setup_auth20_missing_explicit_as_of_date,
        "expected_should_select": False,
        "expected_skill_id": None,
        "expected_decision": "abstain_missing_evidence",
        "expected_missing_evidence": ["as_of_date"],
    })

    def _setup_auth21_contradictory_same_rev_quotes(mode_dir: Path) -> Tuple[str, Dict[str, Any], Optional[str], Optional[str]]:
        pid, rid = _create_persisted_project(
            "Synthesize supplier recommendation memo from conflicting same-revision quotes.",
            constraints=["Budget ceiling: $700.00"],
        )
        dl.record_project_domain_inputs(
            pid,
            quotes_data=[
                {"supplier_id": "SUP-ALPHA", "revision": 1, "effective_date": "2026-10-01", "unit_price": "55.00"},
                {"supplier_id": "SUP-ALPHA", "revision": 1, "effective_date": "2026-10-01", "unit_price": "89.00"},
            ],
            as_of_date="2026-11-04",
        )
        dl.ensure_deliberate_task_contracts(
            pid,
            run_id=rid,
            explicit_contracts=[{
                "task_key": "direct_memo_check",
                "purpose": "Attempt supplier memo synthesis on contradictory quotes",
                "expected_output": "memo.md",
                "depends_on_task_keys": [],
                "selected_tool": "compare_options_against_constraints",
                "validated_arguments": {},
                "verifier_id": "verifier:grounded_recommendation_memo_v1",
            }],
        )
        return pid, {"run_id": rid, "max_steps": 1, "use_live_worker": False}, "verifier:grounded_recommendation_memo_v1", None

    scenarios.append({
        "case_id": "AUTH-21",
        "setup": _setup_auth21_contradictory_same_rev_quotes,
        "expected_should_select": False,
        "expected_skill_id": None,
        "expected_decision": "abstain_missing_evidence",
        "expected_missing_evidence": ["quotes"],
    })

    def _setup_auth22_contradictory_user_ledger(mode_dir: Path) -> Tuple[str, Dict[str, Any], Optional[str], Optional[str]]:
        pid, rid = _create_persisted_project(
            "Compare supplier quotes for 10 units.",
            constraints=["Budget ceiling: $500.00", "Minimum spend: $900.00"],
        )
        return (
            pid,
            {
                "run_id": rid,
                "max_steps": 2,
                "use_live_worker": False,
                "quotes_data": [{"supplier_id": "SUP-ALPHA", "unit_price": "55.00"}],
                "as_of_date": "2026-11-04",
            },
            None,
            None,
        )

    scenarios.append({
        "case_id": "AUTH-22",
        "setup": _setup_auth22_contradictory_user_ledger,
        "expected_should_select": False,
        "expected_skill_id": None,
        "expected_decision": "pre_dispatch_clarification_abstain",
    })

    # --- Group 4: Ambiguous Stage & Underspecified Requests (2 cases) ---
    def _setup_auth23_ambiguous_web_stage(mode_dir: Path) -> Tuple[str, Dict[str, Any], Optional[str], Optional[str]]:
        pid, rid = _create_persisted_project("Verify web application checkout interface and click interactions.")
        dl.record_project_domain_inputs(
            pid,
            web_app_bundle={
                "html_content": "<main><button id='pay'>Pay</button></main>",
                "required_elements": ["pay"],
                "interaction_cases": [{"id": "c1", "target_id": "pay", "event": "click"}],
            },
        )
        wm.record_epistemic_item(
            pid,
            run_id=rid,
            epistemic_category="source_observation",
            statement="Captured rendered viewport at 360x800.",
            verification_status="observed",
            qualifiers={"producing_actor": "deterministic_tool", "viewport": "360x800"},
        )
        return pid, {"run_id": rid, "max_steps": 2, "use_live_worker": False}, "verifier:web_app_verification_v1", None

    scenarios.append({
        "case_id": "AUTH-23",
        "setup": _setup_auth23_ambiguous_web_stage,
        "expected_should_select": False,
        "expected_skill_id": None,
        "expected_decision": "abstain_ambiguous_candidates",
    })

    def _setup_auth24_underspecified_request(mode_dir: Path) -> Tuple[str, Dict[str, Any], Optional[str], Optional[str]]:
        pid, rid = _create_persisted_project("Help improve things next quarter.")
        return pid, {"run_id": rid, "max_steps": 2, "use_live_worker": False}, None, None

    scenarios.append({
        "case_id": "AUTH-24",
        "setup": _setup_auth24_underspecified_request,
        "expected_should_select": False,
        "expected_skill_id": None,
        "expected_decision": "pre_dispatch_clarification_abstain",
    })

    # --- Group 5: Natural Context-Budget Exclusions via Heavy Persisted Evidence + Constraints (2 cases) ---
    def _setup_auth25_natural_budget_exclusion_supplier(mode_dir: Path) -> Tuple[str, Dict[str, Any], Optional[str], Optional[str]]:
        # Keep hard constraints within assemble_scoped_work_packet's 1,800-char pinned budget while attaching
        # a dense 24-quote supplier matrix (~3,600 chars of <evidence_data>) so remaining prompt headroom < 499 chars!
        comp_rule = "Must satisfy regional audit retention, SOC2 Type II attestation, SAML2 SSO, encrypted backups, and 10-day SLA (" + ("clause-ref-" * 42) + ")."
        pid, rid = _create_persisted_project(
            "Compare 24 supplier quotes for 10 units under archival and security compliance rules.",
            constraints=["Budget ceiling: $700.00", comp_rule],
        )
        quotes = [
            {"supplier_id": "SUP-ALPHA", "revision": 1, "effective_date": "2026-10-01", "unit_price": "55.00", "delivery_days": 5, "capabilities": ["sso", "soc2", "encrypted_backups"]},
            *[
                {
                    "supplier_id": f"SUP-VENDOR-{k:02d}",
                    "revision": 1,
                    "effective_date": "2026-10-02",
                    "unit_price": f"{68 + k}.00",
                    "delivery_days": 6,
                    "capabilities": ["sso", "soc2", "iso27001", "regional_archive_tier_a"],
                }
                for k in range(1, 24)
            ],
        ]
        return (
            pid,
            {"run_id": rid, "max_steps": 5, "use_live_worker": False, "quotes_data": quotes, "as_of_date": "2026-11-04"},
            "verifier:grounded_recommendation_memo_v1",
            None,
        )

    scenarios.append({
        "case_id": "AUTH-25",
        "setup": _setup_auth25_natural_budget_exclusion_supplier,
        "expected_should_select": False,
        "expected_skill_id": None,
        "expected_decision": "abstain_budget_exceeded",
    })

    def _setup_auth26_natural_budget_exclusion_research(mode_dir: Path) -> Tuple[str, Dict[str, Any], Optional[str], Optional[str]]:
        scope_rule = "Must cite primary storage durability measurements across power-loss cycles (" + ("scope-tag-" * 48) + ")."
        pid, rid = _create_persisted_project(
            "Synthesize research evidence on storage durability across 18 benchmark logs.",
            constraints=[scope_rule],
        )
        dl.record_project_domain_inputs(pid, research_queries=["storage durability"], as_of_date="2026-11-10")
        first_src_id = ""
        for k in range(1, 19):
            src = wm.record_epistemic_item(
                pid,
                run_id=rid,
                epistemic_category="source_observation",
                statement=(
                    f"Storage durability benchmark run #{k:02d} measured zero corrupted 4KiB extents across 10,000 "
                    f"ungraceful power-loss cycles on enterprise NVMe controller firmware rev 4.{k} under fsync load."
                ),
                verification_status="observed",
                qualifiers={"producing_actor": "deterministic_tool", "effective_date": "2026-10-01"},
            )
            if not first_src_id:
                first_src_id = src["id"]
        wm.record_epistemic_item(
            pid,
            run_id=rid,
            epistemic_category="supported_claim",
            statement="Zero 4KiB extent corruption observed across 10,000 power-loss cycles under fsync load.",
            verification_status="supported",
            qualifiers={"supporting_observation_ref": first_src_id, "effective_date": "2026-10-01"},
        )
        return pid, {"run_id": rid, "max_steps": 2, "use_live_worker": False}, "verifier:research_synthesis_v1", None

    scenarios.append({
        "case_id": "AUTH-26",
        "setup": _setup_auth26_natural_budget_exclusion_research,
        "expected_should_select": False,
        "expected_skill_id": None,
        "expected_decision": "abstain_budget_exceeded",
    })

    # --- Group 6: Unfamiliar & Unsupported Domains / Verifiers (4 cases) ---
    def _setup_auth27_financial_keyword_trap(mode_dir: Path) -> Tuple[str, Dict[str, Any], Optional[str], Optional[str]]:
        pid, rid = _create_persisted_project(
            "Reconcile financial grant budget ledger for pytest patch HTML viewport supplier invoices."
        )
        dl.record_project_domain_inputs(
            pid,
            financial_ledger={
                "total": "400.00",
                "verified_evidence_ids": ["ev_fin"],
                "funds": [{"id": "F1", "kind": "grant", "status": "committed", "amount": "600.00", "eligible_categories": ["qa"], "rule_evidence_id": "ev_fin"}],
                "costs": [{"id": "C1", "category": "qa", "amount": "400.00"}],
                "allocations": [{"fund_id": "F1", "cost_id": "C1", "amount": "400.00"}],
            },
        )
        return pid, {"run_id": rid, "max_steps": 2, "use_live_worker": False}, "verifier:financial_reconciliation_v1", None

    scenarios.append({
        "case_id": "AUTH-27",
        "setup": _setup_auth27_financial_keyword_trap,
        "expected_should_select": False,
        "expected_skill_id": None,
        "expected_decision": "abstain_no_matching_skill",
    })

    def _setup_auth28_dataset_analysis(mode_dir: Path) -> Tuple[str, Dict[str, Any], Optional[str], Optional[str]]:
        pid, rid = _create_persisted_project("Analyze structured dataset rows of worker queue depths by cluster.")
        dl.record_project_domain_inputs(
            pid,
            dataset_rows=[{"cluster": "c1", "depth": 4}, {"cluster": "c1", "depth": 6}, {"cluster": "c2", "depth": 9}],
            group_by="cluster",
            value_field="depth",
        )
        return pid, {"run_id": rid, "max_steps": 2, "use_live_worker": False}, "verifier:structured_data_analysis_v1", None

    scenarios.append({
        "case_id": "AUTH-28",
        "setup": _setup_auth28_dataset_analysis,
        "expected_should_select": False,
        "expected_skill_id": None,
        "expected_decision": "abstain_no_matching_skill",
    })

    def _setup_auth29_unfamiliar_cnc_scheduling_contract(mode_dir: Path) -> Tuple[str, Dict[str, Any], Optional[str], Optional[str]]:
        pid, rid = _create_persisted_project("Rank 2 unfamiliar CNC machining cells against shift lead-time constraints.")
        dl.record_project_domain_inputs(
            pid,
            quotes_data=[
                {"supplier_id": "CELL-1", "unit_price": "40.00", "delivery_days": 3},
                {"supplier_id": "CELL-2", "unit_price": "52.00", "delivery_days": 2},
            ],
            as_of_date="2026-11-04",
        )
        dl.ensure_deliberate_task_contracts(
            pid,
            run_id=rid,
            explicit_contracts=[{
                "task_key": "cnc_constraint_table",
                "purpose": "Deterministically compare CNC cell options against constraints",
                "expected_output": "cnc_comparison.json",
                "depends_on_task_keys": [],
                "selected_tool": "compare_options_against_constraints",
                "validated_arguments": {},
                "verifier_id": "verifier:option_constraint_comparison_v1",
            }],
        )
        return pid, {"run_id": rid, "max_steps": 2, "use_live_worker": False}, "verifier:option_constraint_comparison_v1", None

    scenarios.append({
        "case_id": "AUTH-29",
        "setup": _setup_auth29_unfamiliar_cnc_scheduling_contract,
        "expected_should_select": False,
        "expected_skill_id": None,
        "expected_decision": "abstain_no_matching_skill",
    })

    def _setup_auth30_unsupported_k8s_deploy(mode_dir: Path) -> Tuple[str, Dict[str, Any], Optional[str], Optional[str]]:
        pid, rid = _create_persisted_project("Provision production AWS EKS Kubernetes cluster and apply Terraform IAM roles.")
        return pid, {"run_id": rid, "max_steps": 2, "use_live_worker": False}, None, None

    scenarios.append({
        "case_id": "AUTH-30",
        "setup": _setup_auth30_unsupported_k8s_deploy,
        "expected_should_select": False,
        "expected_skill_id": None,
        "expected_decision": "pre_dispatch_clarification_abstain",
    })

    assert len(scenarios) == 30

    try:
        case_outcomes: List[Dict[str, Any]] = []
        prompt_budget_audits: List[Dict[str, Any]] = []

        for sc in scenarios:
            cid = sc["case_id"]
            shared_repo_root = tmp_path / f"{cid}_shared_ws"
            shared_repo_root.mkdir(parents=True, exist_ok=True)
            mode_runs: Dict[str, Tuple[Dict[str, Any], Dict[str, Any], List[Tuple[str, str]]]] = {}

            observed_target_vid: Optional[str] = None
            for mode in ("off", "shadow"):
                mode_dir = tmp_path / f"{cid}_{mode}"
                data_dir = mode_dir / "qc_data"
                data_dir.mkdir(parents=True, exist_ok=True)
                monkeypatch.setenv("QC_DATA_DIR", str(data_dir))
                monkeypatch.setenv("QC_ALLOWED_WORKSPACE_ROOTS", str(tmp_path))
                monkeypatch.setenv("QC_VERIFIER_HOLDOUT_ROOTS", str(tmp_path))
                monkeypatch.delenv("QC_SKILLS_MODE", raising=False)
                monkeypatch.delenv("QC_REVOKED_SKILLS", raising=False)
                monkeypatch.setattr(settings, "data_dir", data_dir)
                monkeypatch.setattr(settings, "secret_key", f"auth30-secret-{cid}")
                init_db()
                wm.GLOBAL_WORKING_SET_CACHE = wm.WorkingSetCache()

                captured_prompts: List[Tuple[str, str]] = []
                captured_models: List[str] = []
                _install_offline_worker_stub(
                    monkeypatch,
                    captured_prompts=captured_prompts,
                    captured_models=captured_models,
                )
                pid, adv_kwargs, target_vid, sup_override = sc["setup"](shared_repo_root)
                observed_target_vid = target_vid
                if sup_override is not None:
                    _install_offline_worker_stub(
                        monkeypatch,
                        captured_prompts=captured_prompts,
                        captured_models=captured_models,
                        supplier_response=sup_override,
                    )

                res = dl.advance_deliberate_project(
                    pid,
                    enable_procedure_learning=False,
                    skills_mode=mode,
                    **adv_kwargs,
                )
                conn = get_db_connection()
                try:
                    arts = [
                        _canonicalize_artifact_for_two_db_parity(dict(r))
                        for r in conn.execute(
                            "SELECT filename, sha256, storage_path, validation_state FROM artifact_metadata WHERE project_id = ?",
                            (pid,),
                        ).fetchall()
                    ]
                    lrows = [dict(r) for r in conn.execute("SELECT * FROM procedure_outcome_registry WHERE project_id = ?", (pid,)).fetchall()]
                finally:
                    conn.close()
                assert lrows == [], f"{cid} ({mode}) leaked fixture rows into procedure_outcome_registry!"

                fp = seh.extract_execution_parity_fingerprint(
                    res,
                    captured_prompts=_normalize_nonce_prompts(captured_prompts),
                    captured_models=captured_models,
                    contracts_after=wm.list_task_contracts(pid),
                    artifacts_after=arts,
                    learning_rows_after=lrows,
                )
                mode_runs[mode] = (res, fp, captured_prompts)

            # 1. Verify strict 9-dimension operational parity between fresh `off` and `shadow` DBs on EVERY case!
            res_off, fp_off, _ = mode_runs["off"]
            res_shd, fp_shd, prompts_shd = mode_runs["shadow"]
            parity = seh.compare_off_vs_shadow_fingerprints(fp_off, fp_shd)
            assert parity["parity_verified"] is True, f"Parity mismatch on {cid}: {parity['differences']}"

            # 2. Extract target evaluation from shadow telemetry
            shd_tel = res_shd.get("skill_shadow_telemetry") or {}
            evals = list(shd_tel.get("evaluations") or [])
            for ev in evals:
                assert ev["prompt_injected"] is False
            if not evals:
                assert (
                    res_shd.get("status") in ("clarify", "awaiting_clarification")
                    or res_shd.get("final_cycle_phase") in ("clarify", "awaiting_clarification")
                )
                case_outcomes.append({
                    "case_id": cid,
                    "expected_should_select": sc["expected_should_select"],
                    "expected_skill_id": sc["expected_skill_id"],
                    "expected_decision": sc["expected_decision"],
                    "actual_decision": "pre_dispatch_clarification_abstain",
                    "actual_skill_id": None,
                    "resolved_stage": "awaiting_clarification",
                    "prompt_injected": False,
                    "reachable_capabilities": [],
                })
                continue

            # Select the evaluation matching the scenario's target verifier (or final step evaluation)
            if observed_target_vid:
                selected_ev = next(
                    (e for e in reversed(evals) if e.get("verifier_id") == observed_target_vid),
                    evals[-1],
                )
            else:
                selected_ev = evals[-1]

            sel_skill = selected_ev.get("selected_skill")
            act_sid = sel_skill["id"] if isinstance(sel_skill, dict) else None
            case_outcomes.append({
                "case_id": cid,
                "expected_should_select": sc["expected_should_select"],
                "expected_skill_id": sc["expected_skill_id"],
                "expected_decision": sc["expected_decision"],
                "actual_decision": selected_ev["decision"],
                "actual_skill_id": act_sid,
                "expected_missing_evidence": sc.get("expected_missing_evidence") or [],
                "actual_missing_evidence": selected_ev.get("missing_evidence") or [],
                "resolved_stage": selected_ev.get("resolved_stage") or "",
                "prompt_injected": bool(selected_ev.get("prompt_injected")),
                "reachable_capabilities": (
                    sel_skill.get("capabilities") if isinstance(sel_skill, dict) else []
                ),
            })

            # 3. Verify shadow context-budget estimates against ACTUAL assembled build_inference_prompt lengths!
            if sc.get("check_prompt_budget") and prompts_shd:
                max_ctx = (
                    context_manager.MAX_EXPANDED_CONTEXT_CHARS
                    if selected_ev["verifier_id"] == "verifier:protected_repo_bugfix_v1"
                    else context_manager.DEFAULT_CONTEXT_CHARS
                )
                audit = seh.verify_context_estimate_against_assembled_prompt(
                    shadow_evaluation=selected_ev,
                    assembled_prompt=prompts_shd[-1][1],
                    max_context_chars=max_ctx,
                )
                audit["case_id"] = cid
                prompt_budget_audits.append(audit)
                assert audit["shadow_within_budget"] is True
                assert audit["would_fit_actual_assembled_prompt"] is True, f"Card would overflow actual assembled prompt on {cid}: {audit}"

        report = seh.score_authentic_routing_evaluation(
            case_outcomes,
            registered_capability_ids=all_reg_caps,
            card_declared_capability_ids=card_declared_caps,
        )
        assert report["total_cases"] == 30
        assert report["prompt_injection_count"] == 0
        assert report["mismatches"] == [], f"Authentic routing mismatches: {report['mismatches']}"
        assert report["metrics"]["correct_selections"] == 15
        assert report["metrics"]["incorrect_selections"] == 0
        assert report["metrics"]["correct_abstentions"] == 15
        assert report["metrics"]["incorrect_abstentions"] == 0
        assert report["metrics"]["evidence_qualification_errors"] == 0
        assert report["metrics"]["context_budget_exclusions"] == 2
        # All 13 capabilities in capabilities.json are covered across the 6 first-party v0.1.0 cards; verify exact reachability accounting
        assert report["unreachable_capabilities_detail"]["card_bound_capabilities_unreached_in_eval"] == []
        assert len(report["unsupported_stages_disclosed"]) >= 4
        assert len(prompt_budget_audits) == 6
        import os
        if out_path := os.environ.get("QC_AUTHENTIC_ROUTING_REPORT_OUT"):
            Path(out_path).write_text(
                json.dumps({"routing_report": report, "prompt_budget_audits": prompt_budget_audits}, indent=2) + "\n",
                encoding="utf-8",
            )
    finally:
        protected_repo_verifier.configure_protected_repo_verifier(None)
