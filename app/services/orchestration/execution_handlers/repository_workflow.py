"""Scoped Repository Bug-Fix & Protected Holdout Test-Verification Workflow Handler (DELIB-011)."""
from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, List, Optional

from app.database import db_transaction
from app.services.orchestration import (
    context_manager,
    intake as intake_mod,
    tool_catalogue,
    working_memory as wm,
)
from app.services.orchestration.common import jdump, now_iso
from app.services.orchestration.execution_handlers import (
    ExecutionStepContext,
    find_upstream_contract_by_verifier,
    persist_domain_input_blocker,
)
from app.services.orchestration.procedure_learning import (
    query_verified_procedures,
    record_procedure_outcome,
)
from app.services.orchestration.repair_policy import (
    build_repository_repair_prompt,
    build_sanitized_repair_feedback,
    compact_test_failure_excerpt,
    extract_multi_file_patches_from_model_response,
    extract_python_code_from_model_response,
)


def _discover_target_python_modules(
    files_map: Dict[str, Dict[str, Any]],
    active_constraints: Dict[str, Any],
) -> List[str]:
    """Resolve explicit `target_files` / `target_file` or discover non-test production Python modules."""
    explicit_list = [
        str(f).replace("\\", "/").lstrip("/")
        for f in (active_constraints.get("target_files") or [])
        if str(f).strip() in files_map
    ]
    if explicit_list:
        return explicit_list
    single_tf = str(active_constraints.get("target_file") or "").replace("\\", "/").lstrip("/")
    if single_tf and single_tf in files_map:
        return [single_tf]

    discovered: List[str] = []
    for cand_f in sorted(files_map.keys()):
        base_f = cand_f.rsplit("/", 1)[-1]
        if (
            cand_f.endswith(".py")
            and not cand_f.startswith("tests/")
            and not base_f.startswith("test_")
            and not cand_f.endswith("__init__.py")
            and not any(aux in cand_f for aux in ("reporting", "formatting", "escalation_policy", "audit_log"))
        ):
            discovered.append(cand_f)
    return discovered


def handle_repository_step(ctx: ExecutionStepContext) -> str:
    vid = ctx.verifier_id
    eff_ws = ctx.domain_inputs["workspace_path"]
    eff_holdout = ctx.domain_inputs["holdout_test_dir"]

    if vid == "verifier:repo_inspection_and_reproduction_v1":
        if not eff_ws:
            persist_domain_input_blocker(
                ctx,
                input_kind="workspace_config",
                error_class="missing_workspace_path",
                reason="Repository bugfix inspection requires a scoped workspace_path.",
            )
            return "halt"

        insp_obs = ctx.invoke_tool("inspect_repository_workspace", {"workspace_path": eff_ws})
        insp_res = insp_obs["result"]

        pub_test_rel = ctx.active_constraints.get("public_test_rel_path")
        if not pub_test_rel:
            for cand_t in sorted((insp_res.get("files") or {}).keys()):
                base_t = cand_t.rsplit("/", 1)[-1]
                if (cand_t.startswith("tests/") or base_t.startswith("test_")) and base_t.startswith("test_") and cand_t.endswith(".py"):
                    pub_test_rel = cand_t
                    break
        if not pub_test_rel:
            blocker_msg = "No public pytest file (`test_*.py`) found in scoped repository workspace."
            with db_transaction() as c:
                c.execute(
                    "UPDATE project_task_contracts SET status = 'blocked', blocker_conditions_json = ?, updated_at = ? WHERE project_id = ? AND task_key = ?",
                    (jdump([blocker_msg]), now_iso(), ctx.project_id, ctx.tkey),
                )
            context_manager.save_project_memory_state(
                ctx.project_id,
                run_id=ctx.run_id,
                current_cycle_phase="blocked",
                escalation_step=3,
                unresolved_questions=[blocker_msg],
                next_action={"action": "await_public_test_suite", "task_key": ctx.tkey},
            )
            ctx.steps_executed.append({
                "task_key": ctx.tkey,
                "status": "blocked",
                "error_class": "missing_public_test_suite",
                "reason": blocker_msg,
                "action_origin": ctx.action_origin,
                "proposal_validity": True,
                "action_appropriateness": "unmeasured" if ctx.action_origin == "template" else True,
                "execution_outcome": "failed",
                "task_outcome": "blocked",
            })
            return "halt"

        s2_t1_opts = ctx.s2_trial_options
        t1_test_args: Dict[str, Any] = {"workspace_path": eff_ws, "test_rel_path": pub_test_rel}
        if s2_t1_opts is not None and getattr(s2_t1_opts, "budget_controller", None) is not None:
            t1_test_args["timeout_seconds"] = s2_t1_opts.budget_controller.require_remaining_budget(
                "t1_reproduce_public_tests",
                cap_seconds=15.0,
            )
        test_obs = ctx.invoke_tool("run_repository_test_suite", t1_test_args)
        test_res = test_obs["result"]
        if s2_t1_opts is not None and getattr(s2_t1_opts, "budget_controller", None) is not None:
            from app.services.orchestration.diagnostic_stage import S2TrialDeadlineExceededError

            if test_res.get("status") == "timed_out" or s2_t1_opts.budget_controller.remaining_seconds() <= 0.0:
                s2_t1_opts.budget_controller.mark_exhausted(
                    stage_name="t1_reproduce_public_tests",
                    reason="t1_reproduce_public_tests_timeout" if test_res.get("status") == "timed_out" else "trial_wall_clock_deadline_exhausted",
                )
                raise S2TrialDeadlineExceededError(
                    stage="t1_reproduce_public_tests",
                    elapsed_seconds=s2_t1_opts.budget_controller.elapsed_seconds(),
                    budget_seconds=s2_t1_opts.budget_controller.trial_budget_seconds,
                    reason=s2_t1_opts.budget_controller.exhausted_reason,
                )

        if test_res.get("status") in ("held_containment_backend_required", "held_protected_backend_required", "backend_error", "not_evaluated"):
            blocker_msg = f"Repository test suite execution blocked ({test_res.get('status')}): {test_res.get('reason') or test_res.get('error')}"
            with db_transaction() as c:
                c.execute(
                    "UPDATE project_task_contracts SET status = 'blocked', blocker_conditions_json = ?, updated_at = ? WHERE project_id = ? AND task_key = ?",
                    (jdump([blocker_msg]), now_iso(), ctx.project_id, ctx.tkey),
                )
            context_manager.save_project_memory_state(
                ctx.project_id,
                run_id=ctx.run_id,
                current_cycle_phase="blocked",
                escalation_step=7,
                next_action={"action": "repo_test_execution_blocked", "task_key": ctx.tkey, "reason": blocker_msg},
            )
            ctx.steps_executed.append({
                "task_key": ctx.tkey,
                "status": "blocked",
                "error_class": test_res.get("status"),
                "reason": blocker_msg,
                "action_origin": ctx.action_origin,
                "proposal_validity": True,
                "action_appropriateness": "unmeasured" if ctx.action_origin == "template" else True,
                "execution_outcome": "held" if "held" in str(test_res.get("status")) else "failed",
                "task_outcome": "blocked",
            })
            return "halt"

        combined_obs = {
            "schema": "qc.repo_inspection_and_reproduction.v1",
            "inspection": insp_res,
            "initial_test_run": test_res,
        }
        obs_bytes = json.dumps(combined_obs, indent=2, sort_keys=True).encode("utf-8")

        wm.record_epistemic_item(
            ctx.project_id,
            epistemic_category="source_observation",
            statement=(
                f"Inspected {insp_res.get('file_count', 0)} workspace files (injection_flagged={insp_res.get('contains_injection_attempt')}) "
                f"and reproduced public test failure (ran={test_res.get('tests_run')}, failures={test_res.get('failures')})."
            ),
            verification_status="observed",
            run_id=ctx.run_id,
            task_key=ctx.tkey,
            qualifiers={
                "producing_actor": "deterministic_tool",
                "file_hashes": {k: v["sha256"] for k, v in (insp_res.get("files") or {}).items()},
                "contains_injection_attempt": insp_res.get("contains_injection_attempt", False),
                "flagged_injections": insp_res.get("flagged_injections", []),
            },
        )

        res_repo_t1 = wm.execute_checkpointed_work_boundary(
            ctx.project_id,
            ctx.tkey,
            lambda _pkt: {
                "epistemic_category": "source_observation",
                "statement": (
                    f"Verified repository workspace inspection ({insp_res.get('file_count', 0)} files) and reproduced "
                    f"{test_res.get('failures', 0)} failing public unit test(s) in WindowsJob-bounded runner."
                ),
                "observation_payload": combined_obs,
                "publish_artifact": {
                    "filename": ctx.next_tc["expected_output"],
                    "content_bytes": obs_bytes,
                },
                "output_summary": {
                    "file_count": insp_res.get("file_count", 0),
                    "file_hashes": {k: v["sha256"] for k, v in (insp_res.get("files") or {}).items()},
                    "contains_injection_attempt": insp_res.get("contains_injection_attempt", False),
                    "initial_tests_run": test_res.get("tests_run", 0),
                    "initial_failures": test_res.get("failures", 0),
                    "public_test_rel_path": pub_test_rel,
                    "decision_summary": ctx.op_summary,
                },
                "next_action": "execute_t2_propose_and_verify_patch",
            },
            verifier_fn=ctx.verifier_fn,
        )
        ctx.steps_executed.append({
            "task_key": ctx.tkey,
            "status": res_repo_t1["task_status"],
            "artifact_id": res_repo_t1["published_artifact_id"],
            "selected_tool": ctx.val_gate["selected_tool"],
            "action_origin": ctx.action_origin,
            "proposal_validity": True,
            "action_appropriateness": "unmeasured" if ctx.action_origin == "template" else True,
            "execution_outcome": "succeeded",
            "task_outcome": res_repo_t1["task_status"],
        })
        return "continue"

    if vid == "verifier:protected_repo_bugfix_v1":
        if not eff_ws:
            persist_domain_input_blocker(
                ctx,
                input_kind="workspace_config",
                error_class="missing_workspace_path",
                reason="Repository bugfix patching requires a scoped workspace_path.",
            )
            return "halt"

        insp_now = tool_catalogue.inspect_repository_workspace(eff_ws)
        ctx.tool_selection_stats["tool_invocations"] = int(ctx.tool_selection_stats.get("tool_invocations") or 0) + 1
        files_map = insp_now.get("files") or {}
        target_files = _discover_target_python_modules(files_map, ctx.active_constraints)
        target_file = target_files[0] if target_files else None
        is_multi_file = len(target_files) > 1
        pub_test_rel = ctx.active_constraints.get("public_test_rel_path")
        if not pub_test_rel:
            for cand_t in sorted(files_map.keys()):
                base_t = cand_t.rsplit("/", 1)[-1]
                if (cand_t.startswith("tests/") or base_t.startswith("test_")) and base_t.startswith("test_") and cand_t.endswith(".py"):
                    pub_test_rel = cand_t
                    break
        if not target_file or not pub_test_rel:
            blocker_msg = "Scoped workspace is missing an unambiguous target Python module or public test file."
            with db_transaction() as c:
                c.execute(
                    "UPDATE project_task_contracts SET status = 'blocked', blocker_conditions_json = ?, updated_at = ? WHERE project_id = ? AND task_key = ?",
                    (jdump([blocker_msg]), now_iso(), ctx.project_id, ctx.tkey),
                )
            context_manager.save_project_memory_state(
                ctx.project_id,
                run_id=ctx.run_id,
                current_cycle_phase="blocked",
                escalation_step=3,
                unresolved_questions=[blocker_msg],
                next_action={"action": "clarify_target_module_or_tests", "task_key": ctx.tkey},
            )
            ctx.steps_executed.append({
                "task_key": ctx.tkey,
                "status": "blocked",
                "error_class": "missing_target_or_public_tests",
                "reason": blocker_msg,
                "action_origin": ctx.action_origin,
                "proposal_validity": True,
                "action_appropriateness": "unmeasured" if ctx.action_origin == "template" else True,
                "execution_outcome": "failed",
                "task_outcome": "blocked",
            })
            return "halt"

        target_sources_by_file: Dict[str, str] = {
            tf: str((files_map.get(tf) or {}).get("sanitized_content") or "")
            for tf in target_files
        }
        target_source = target_sources_by_file[target_file]
        pub_test_source = (files_map.get(pub_test_rel) or {}).get("sanitized_content") or ""

        s2_opts = ctx.s2_trial_options
        s2_budget = getattr(s2_opts, "budget_controller", None) if s2_opts is not None else None
        if s2_budget is not None:
            t2_pre_timeout = s2_budget.require_remaining_budget("t2_precheck_public_tests", cap_seconds=15.0)
            pub_run_before = tool_catalogue.run_repository_test_suite(
                eff_ws,
                test_rel_path=pub_test_rel,
                timeout_seconds=t2_pre_timeout,
            )
        else:
            pub_run_before = tool_catalogue.run_repository_test_suite(eff_ws, test_rel_path=pub_test_rel)
        ctx.tool_selection_stats["tool_invocations"] = int(ctx.tool_selection_stats.get("tool_invocations") or 0) + 1
        if s2_budget is not None and (pub_run_before.get("status") == "timed_out" or s2_budget.remaining_seconds() <= 0.0):
            from app.services.orchestration.diagnostic_stage import S2TrialDeadlineExceededError

            s2_budget.mark_exhausted(
                stage_name="t2_precheck_public_tests",
                reason="t2_precheck_public_tests_timeout" if pub_run_before.get("status") == "timed_out" else "trial_wall_clock_deadline_exhausted",
            )
            raise S2TrialDeadlineExceededError(
                stage="t2_precheck_public_tests",
                elapsed_seconds=s2_budget.elapsed_seconds(),
                budget_seconds=s2_budget.trial_budget_seconds,
                reason=s2_budget.exhausted_reason,
            )
        if pub_run_before.get("status") in ("held_containment_backend_required", "held_protected_backend_required", "backend_error", "not_evaluated"):
            blocker_msg = f"Containment backend required before running repository tests ({pub_run_before.get('status')})"
            with db_transaction() as c:
                c.execute(
                    "UPDATE project_task_contracts SET status = 'blocked', blocker_conditions_json = ?, updated_at = ? WHERE project_id = ? AND task_key = ?",
                    (jdump([blocker_msg]), now_iso(), ctx.project_id, ctx.tkey),
                )
            context_manager.save_project_memory_state(
                ctx.project_id,
                run_id=ctx.run_id,
                current_cycle_phase="blocked",
                escalation_step=7,
                next_action={"action": "patch_verification_blocked", "task_key": ctx.tkey, "reason": blocker_msg},
            )
            ctx.steps_executed.append({
                "task_key": ctx.tkey,
                "status": "blocked",
                "error_class": pub_run_before.get("status"),
                "reason": blocker_msg,
                "action_origin": ctx.action_origin,
                "proposal_validity": True,
                "action_appropriateness": "unmeasured" if ctx.action_origin == "template" else True,
                "execution_outcome": "held",
                "task_outcome": "blocked",
            })
            return "halt"

        pub_failure_excerpt = pub_run_before.get("output_excerpt") or ""
        constraint_texts = [c.text for c in ctx.ledger.get_items_by_category(intake_mod.RequirementKind.CONSTRAINT)]
        obj_texts = [o.text for o in ctx.ledger.get_items_by_category(intake_mod.RequirementKind.OBJECTIVE)]
        pg_repo = ctx.procedural_guidance if isinstance(ctx.procedural_guidance, dict) else {}
        prior_procs = (
            list(pg_repo.get("eligible_procedures") or [])
            if pg_repo.get("enabled") is not None
            else query_verified_procedures("repository_bugfix")
        )

        s2_opts = ctx.s2_trial_options
        if s2_opts is not None and bool(getattr(s2_opts, "enable_cold_start_diagnostic_stage", False)):
            from app.services.orchestration.diagnostic_stage import execute_cold_start_diagnostic_stage

            execute_cold_start_diagnostic_stage(
                project_id=ctx.project_id,
                run_id=ctx.run_id,
                t2_task_key=ctx.tkey,
                ledger=ctx.ledger,
                domain=ctx.domain,
                domain_inputs=ctx.domain_inputs,
                files_map=files_map,
                target_files=target_files,
                public_test_rel_path=pub_test_rel,
                public_test_source=pub_test_source,
                public_failure_excerpt=pub_failure_excerpt,
                use_live_worker=ctx.use_live_worker,
                preferred_model=ctx.preferred_model,
                worker_poll_step=ctx.worker_poll_step,
                worker_inference_fn=ctx.worker_inference_fn,
                native_leases=ctx.native_leases,
                repair_events=ctx.repair_events,
                trial_options=s2_opts,
            )

        patch_res: Optional[Dict[str, Any]] = None
        lease_used: Optional[str] = None
        accepted_patch_model: Optional[str] = None
        producing_actor = "authenticated_worker_model"
        prompts_sent: List[Dict[str, Any]] = []

        total_source_chars = sum(len(s) for s in target_sources_by_file.values())
        max_patch_attempts = 2
        for attempt in range(1, max_patch_attempts + 1):
            if s2_budget is not None:
                s2_budget.require_remaining_budget(f"t2_patch_attempt_{attempt}_entry")
            failure_origin_label = "natural_model_failure"
            inf_patch: Dict[str, Any] = {}
            candidate_patched_files: Optional[Dict[str, str]] = None
            if ctx.use_live_worker:
                if attempt == 1 and (ctx.injected_first_attempt_candidate is not None or ctx.simulate_first_attempt_defect):
                    failure_origin_label = "injected_test_fixture"
                    candidate_code = (
                        ctx.injected_first_attempt_candidate
                        if ctx.injected_first_attempt_candidate is not None
                        else target_source
                    )
                    if is_multi_file and ctx.injected_first_attempt_candidate is not None:
                        candidate_patched_files = extract_multi_file_patches_from_model_response(
                            ctx.injected_first_attempt_candidate,
                            allowed_target_files=target_files,
                            original_sources=target_sources_by_file,
                        )
                    wm.record_epistemic_item(
                        ctx.project_id,
                        epistemic_category="model_proposal",
                        statement=f"Injected test-fixture candidate for '{target_file}' (Attempt {attempt}, origin=injected_test_fixture).",
                        verification_status="proposed",
                        run_id=ctx.run_id,
                        task_key=ctx.tkey,
                        qualifiers={
                            "producing_actor": "injected_test_fixture",
                            "failure_origin": "injected_test_fixture",
                            "attempt": attempt,
                            "code_sha256": hashlib.sha256(candidate_code.encode("utf-8")).hexdigest(),
                        },
                    )
                else:
                    attempt_model = ctx.preferred_model
                    adaptive_base_tokens = min(
                        1200 if is_multi_file else 900,
                        max(360, int(total_source_chars // 3) + (240 if is_multi_file else 180)),
                    )
                    if attempt == 1 and pg_repo.get("enabled") and pg_repo.get("has_truncation_failures"):
                        boosted_toks = min(1400 if is_multi_file else 1200, adaptive_base_tokens + 180)
                        if boosted_toks > adaptive_base_tokens:
                            pg_repo.setdefault("applied_events", []).append({
                                "hook": "token_budget_pre_escalation",
                                "task_key": ctx.tkey,
                                "source_ids": list(pg_repo.get("truncation_source_ids") or []),
                                "before_max_tokens": adaptive_base_tokens,
                                "after_max_tokens": boosted_toks,
                            })
                            adaptive_base_tokens = boosted_toks
                    attempt_tokens = adaptive_base_tokens
                    if attempt > 1:
                        if ctx.repair_events and ctx.repair_events[-1].get("failure_category") == "truncation":
                            attempt_tokens = min(1800, adaptive_base_tokens * 2)
                        else:
                            attempt_tokens = min(1400 if is_multi_file else 1152, adaptive_base_tokens + 180)
                        if attempt_model and "1.5b" in attempt_model and s2_opts is None:
                            attempt_model = "qwen2.5:3b"

                    compact_fail = compact_test_failure_excerpt(pub_failure_excerpt)
                    if is_multi_file:
                        patch_inputs: Dict[str, Any] = {
                            f"target_module:{tf}": target_sources_by_file[tf] for tf in target_files
                        }
                        patch_inputs["public_tests_and_failure"] = f"{pub_test_source}\n\nFAILURE:\n{compact_fail}"
                        targets_label = ", ".join(f"`{tf}`" for tf in target_files)
                        format_directive = (
                            "Output ONLY a single ```python ... ``` block containing each modified module preceded by an exact header line "
                            "`# === FILE: <relative/path.py> ===` (for example `# === FILE: "
                            + target_files[0]
                            + " ===`), including the complete corrected module source under each header."
                        )
                    else:
                        patch_inputs = {
                            "target_file_source": target_source,
                            "public_tests_and_failure": f"{pub_test_source}\n\nFAILURE:\n{compact_fail}",
                        }
                        targets_label = f"`{target_file}`"
                        format_directive = "Output ONLY the complete, corrected Python module inside one ```python ... ``` block."

                    if attempt == 1:
                        inst_patch = (
                            f"Fix the Python bug(s) in {targets_label} ({'; '.join(obj_texts)}).\n"
                            f"{format_directive} "
                            "Preserve all public function signatures and return dict keys, and fix all defects in the specification, tests, and constraints."
                        )
                        avoid_repo = list(pg_repo.get("avoidance_checks") or [])
                        if pg_repo.get("enabled") and avoid_repo:
                            inst_patch += f"\nPRIOR VERIFICATION GUARD: Avoid repeating prior failed checks: {', '.join(avoid_repo)}."
                            pg_repo.setdefault("applied_events", []).append({
                                "hook": "attempt1_failure_avoidance_guard",
                                "task_key": ctx.tkey,
                                "source_ids": list(pg_repo.get("avoidance_source_ids") or []),
                                "avoidance_checks": avoid_repo,
                            })
                    else:
                        last_repair = ctx.repair_events[-1]
                        proc_hint = ""
                        if prior_procs:
                            summaries = [
                                str(p.get("procedure_summary") or "").strip()[:120]
                                for p in prior_procs[:1]
                                if p.get("procedure_summary")
                            ]
                            if summaries:
                                proc_hint = f"Prior verified context: {'; '.join(summaries)}\n"
                        inst_patch = (
                            f"REPAIR ATTEMPT {attempt} for {targets_label} ({'; '.join(obj_texts)}).\n"
                            f"Repair focus: {last_repair.get('repair_instruction', '')}\n"
                            f"Failed checks: {', '.join(last_repair.get('failed_check_names', []))}; "
                            f"Diagnostics: {'; '.join(last_repair.get('sanitized_diagnostics', []))}\n"
                            f"{proc_hint}"
                            f"{format_directive} "
                            "Preserve all public function signatures and return dict keys, and fix every failing assertion and active user constraint."
                        )

                    if s2_opts is not None:
                        from app.services.orchestration import skill_registry as sr
                        from app.services.orchestration.diagnostic_stage import _load_project_epistemic_items

                        optional_patch_card: Optional[Dict[str, Any]] = None
                        patch_skill_eval: Optional[Dict[str, Any]] = None
                        if bool(getattr(s2_opts, "enable_active_specialist_guidance", False)):
                            all_tcs_now = wm.list_task_contracts(ctx.project_id)
                            epi_now = _load_project_epistemic_items(ctx.project_id)
                            patch_skill_eval = sr.evaluate_s2_trial_skill_candidate(
                                contract=ctx.next_tc,
                                ledger=ctx.ledger,
                                domain=ctx.domain,
                                domain_inputs=ctx.domain_inputs,
                                all_contracts=all_tcs_now,
                                epistemic_items=epi_now,
                                repair_events=ctx.repair_events,
                                preferred_model=attempt_model,
                                registry=s2_opts.skill_registry,
                                active_project_id=ctx.project_id,
                            )
                            if patch_skill_eval["eligible"] and isinstance(patch_skill_eval["card"], dict):
                                optional_patch_card = patch_skill_eval["card"]

                        budget_patch = context_manager.assemble_budgeted_inference_prompt(
                            instruction=inst_patch,
                            inputs=patch_inputs,
                            user_constraints=constraint_texts,
                            repair_feedback_text=None,
                            optional_skill=optional_patch_card,
                            reserved_generation_tokens=attempt_tokens,
                            model_context_window_tokens=s2_opts.model_context_window_tokens,
                            safety_margin_tokens=s2_opts.safety_margin_tokens,
                            max_prompt_chars=s2_opts.max_prompt_chars,
                            tokenizer=s2_opts.tokenizer,
                        )
                        s2_opts.budget_accounting_records.append({
                            "stage": f"patch_attempt_{attempt}",
                            "task_key": ctx.tkey,
                            **{k: v for k, v in budget_patch.items() if k != "prompt"},
                        })
                        if bool(getattr(s2_opts, "enable_active_specialist_guidance", False)):
                            ev_c = (
                                optional_patch_card
                                or ((patch_skill_eval or {}).get("evaluation", {}).get("selected_skill") or {})
                                or ((patch_skill_eval or {}).get("candidate_card_meta") or {})
                            )
                            if not ev_c.get("sha256"):
                                reg_fallback = s2_opts.skill_registry or sr.SkillRegistry.load_default()
                                ent_fb = next(
                                    (e for e in reg_fallback.entries if e.get("id") == "repair-with-test" and e.get("version") == "0.2.0"),
                                    None,
                                )
                                if ent_fb is not None:
                                    ev_c = {"id": "repair-with-test", "version": "0.2.0", "sha256": str(ent_fb.get("sha256") or "")}
                            s2_opts.skill_application_events.append({
                                "stage": f"patch_attempt_{attempt}",
                                "task_key": ctx.tkey,
                                "skill_id": str(ev_c.get("id") or "repair-with-test"),
                                "skill_version": str(ev_c.get("version") or "0.2.0"),
                                "skill_sha256": str(ev_c.get("sha256") or ""),
                                "eligible": bool(optional_patch_card is not None),
                                "injected": bool(budget_patch.get("skill_injected")),
                                "omitted": bool(not budget_patch.get("skill_injected")),
                                "omission_reason": (
                                    str(budget_patch.get("omission_reason") or "")
                                    if optional_patch_card is not None
                                    else str((patch_skill_eval or {}).get("omission_reason") or "not_eligible")
                                ),
                                "skill_incremental_tokens": int(budget_patch.get("skill_incremental_tokens") or 0),
                                "final_rendered_tokens": budget_patch.get("final_rendered_tokens"),
                                "prompt_sha256": budget_patch.get("prompt_sha256"),
                                "baseline_prompt_sha256": budget_patch.get("baseline_prompt_sha256"),
                            })
                        if not budget_patch.get("mandatory_fits") or not budget_patch.get("prompt"):
                            break
                        prompt_patch = str(budget_patch["prompt"])
                    elif attempt == 1 or is_multi_file:
                        prompt_patch = context_manager.build_inference_prompt(
                            instruction=inst_patch,
                            inputs=patch_inputs,
                            budget_chars=context_manager.MAX_EXPANDED_CONTEXT_CHARS,
                            user_constraints=constraint_texts,
                        )
                    else:
                        prompt_patch = build_repository_repair_prompt(
                            target_file=target_file,
                            attempt=attempt,
                            obj_texts=obj_texts,
                            constraint_texts=constraint_texts,
                            target_source=target_source,
                            pub_test_source=pub_test_source,
                            pub_failure_excerpt=pub_failure_excerpt,
                            last_repair=ctx.repair_events[-1],
                            prior_verified_procedures=prior_procs,
                        )

                    prompts_sent.append({
                        "attempt": attempt,
                        "prompt_sha256": hashlib.sha256(prompt_patch.encode("utf-8")).hexdigest(),
                        "prompt_chars": len(prompt_patch),
                        "public_diagnostics_excerpt": pub_failure_excerpt[:400],
                    })
                    if s2_budget is not None:
                        patch_timeout_s: float = s2_budget.require_remaining_budget(
                            f"t2_patch_inference_attempt_{attempt}"
                        )
                    else:
                        patch_timeout_s = 230.0
                    inf_patch = ctx.worker_inference_fn(
                        project_id=ctx.project_id,
                        run_id=ctx.run_id,
                        orch_task_id=None,
                        purpose=f"t2_propose_and_verify_patch_attempt_{attempt}",
                        prompt=prompt_patch,
                        role="code_generation",
                        preferred_model=attempt_model,
                        max_tokens=attempt_tokens,
                        timeout_seconds=patch_timeout_s if s2_budget is not None else 230,
                        worker_poll_step=ctx.worker_poll_step,
                    )
                    if inf_patch.get("lease_id"):
                        lease_used = inf_patch["lease_id"]
                        ctx.native_leases.append(lease_used)

                    if inf_patch.get("status") != "completed":
                        wm.record_epistemic_item(
                            ctx.project_id,
                            epistemic_category="verification_failure",
                            statement=f"Worker inference for patch attempt {attempt} did not complete: {inf_patch.get('status')}",
                            verification_status="blocked",
                            run_id=ctx.run_id,
                            task_key=ctx.tkey,
                            qualifiers={"worker_result": inf_patch},
                        )
                        if s2_budget is not None and (
                            inf_patch.get("status") == "timed_out" or s2_budget.remaining_seconds() <= 0.0
                        ):
                            from app.services.orchestration.diagnostic_stage import S2TrialDeadlineExceededError

                            s2_budget.mark_exhausted(
                                stage_name=f"t2_patch_inference_attempt_{attempt}",
                                reason=(
                                    f"patch_inference_attempt_{attempt}_timeout"
                                    if inf_patch.get("status") == "timed_out"
                                    else "trial_wall_clock_deadline_exhausted"
                                ),
                            )
                            raise S2TrialDeadlineExceededError(
                                stage=f"t2_patch_inference_attempt_{attempt}",
                                elapsed_seconds=s2_budget.elapsed_seconds(),
                                budget_seconds=s2_budget.trial_budget_seconds,
                                reason=s2_budget.exhausted_reason,
                            )
                        break

                    raw_patch_resp = inf_patch.get("response") or ""
                    if is_multi_file:
                        candidate_patched_files = extract_multi_file_patches_from_model_response(
                            raw_patch_resp,
                            allowed_target_files=target_files,
                            original_sources=target_sources_by_file,
                        )
                        candidate_code = candidate_patched_files[target_file]
                        cand_sha_str = hashlib.sha256(
                            json.dumps(candidate_patched_files, sort_keys=True).encode("utf-8")
                        ).hexdigest()
                    else:
                        candidate_code = extract_python_code_from_model_response(raw_patch_resp)
                        cand_sha_str = hashlib.sha256(candidate_code.encode("utf-8")).hexdigest()
                    wm.record_epistemic_item(
                        ctx.project_id,
                        epistemic_category="model_proposal",
                        statement=f"Worker model proposed candidate patch for '{', '.join(target_files)}' (Attempt {attempt}, lease={lease_used}).",
                        verification_status="proposed",
                        run_id=ctx.run_id,
                        task_key=ctx.tkey,
                        qualifiers={
                            "producing_actor": "authenticated_worker_model",
                            "lease_id": lease_used,
                            "attempt": attempt,
                            "code_sha256": cand_sha_str,
                        },
                    )
            else:
                producing_actor = "deterministic_fallback_disabled_without_live_worker"
                break

            use_ruff_gate = bool(s2_opts is not None and getattr(s2_opts, "enable_ruff_check", False))
            patch_tool_args: Dict[str, Any] = {
                "workspace_path": eff_ws,
                "target_file": target_file,
                "patched_content": candidate_code,
                "patched_files": candidate_patched_files,
                "enable_ruff_check": use_ruff_gate,
                "public_test_rel_path": pub_test_rel,
                "holdout_test_dir": eff_holdout,
                "revert_on_failure": True,
                "project_id": ctx.project_id,
                "run_id": ctx.run_id or "run_repo_verif",
                "native_execution_id": str(inf_patch.get("execution_id") or inf_patch.get("task_id") or "exec_bound"),
                "native_lease_id": str(lease_used or "lease_bound"),
                "native_idempotency_key": str(inf_patch.get("idempotency_key") or lease_used or "idem_bound"),
            }
            if s2_budget is not None:
                patch_tool_args["timeout_seconds"] = s2_budget.require_remaining_budget(
                    f"t2_patch_verification_attempt_{attempt}"
                )
            tool_patch_obs = ctx.invoke_tool("apply_and_verify_repository_patch", patch_tool_args)
            patch_res = tool_patch_obs["result"]
            if s2_opts is not None and patch_res.get("ruff_comparisons"):
                s2_opts.ruff_verification_records.append({
                    "attempt": attempt,
                    "ruff_comparisons": patch_res.get("ruff_comparisons"),
                })
            if s2_budget is not None:
                from app.services.orchestration.diagnostic_stage import S2TrialDeadlineExceededError

                pub_timed_out = str((patch_res.get("public_tests") or {}).get("status") or "") == "timed_out"
                hold_timed_out = str((patch_res.get("holdout_tests") or {}).get("status") or "") == "timed_out"
                ruff_timed_out = any(
                    str((cmp_v or {}).get("status") or "") == "tool_timeout"
                    for cmp_v in (patch_res.get("ruff_comparisons") or {}).values()
                )
                if pub_timed_out or hold_timed_out or ruff_timed_out or s2_budget.remaining_seconds() <= 0.0:
                    s2_budget.mark_exhausted(
                        stage_name=f"t2_patch_verification_attempt_{attempt}",
                        reason=(
                            "patch_verification_tool_timeout"
                            if (pub_timed_out or hold_timed_out or ruff_timed_out)
                            else "trial_wall_clock_deadline_exhausted"
                        ),
                    )
                    raise S2TrialDeadlineExceededError(
                        stage=f"t2_patch_verification_attempt_{attempt}",
                        elapsed_seconds=s2_budget.elapsed_seconds(),
                        budget_seconds=s2_budget.trial_budget_seconds,
                        reason=s2_budget.exhausted_reason,
                    )
            if patch_res.get("status") in ("held_protected_backend_required", "held_containment_backend_required", "not_evaluated"):
                break
            if patch_res.get("accepted"):
                if producing_actor == "authenticated_worker_model" and lease_used:
                    accepted_patch_model = str(inf_patch.get("model") or attempt_model or "").strip() or None
                break

            f_cls = "truncation" if inf_patch.get("truncated") else "test_assertion_failure"
            r_plan = build_sanitized_repair_feedback(
                failure_class=f_cls,
                verification_checks=patch_res.get("checks") or [],
                raw_error=str((patch_res.get("public_tests") or {}).get("output_excerpt") or ""),
                attempt_number=attempt,
            )
            ctx.repair_events.append({
                **r_plan,
                "failure_origin": failure_origin_label,
                "lease_id": lease_used,
                "task_id": inf_patch.get("task_id"),
                "attempted_model": (
                    str(inf_patch.get("model") or "").strip() or None
                    if failure_origin_label != "injected_test_fixture"
                    else None
                ),
            })
            wm.record_epistemic_item(
                ctx.project_id,
                epistemic_category="verification_failure",
                statement=f"Patch attempt {attempt} rejected by independent test verifier (origin={failure_origin_label}): {r_plan['failed_check_names']}",
                verification_status="failed",
                run_id=ctx.run_id,
                task_key=ctx.tkey,
                qualifiers={"repair_plan": r_plan, "failure_origin": failure_origin_label, "lease_id": lease_used},
            )

        if not patch_res or not patch_res.get("accepted"):
            learning_enabled = bool((ctx.procedural_guidance or {}).get("enabled", True))
            if ctx.repair_events and learning_enabled:
                last_rep = ctx.repair_events[-1]
                record_procedure_outcome(
                    task_category="repository_bugfix",
                    procedure_key=f"repository_bugfix:failed:rev{ctx.ledger.revision_number}",
                    outcome_status="failed",
                    procedure_summary=f"Exhausted {max_patch_attempts} patch attempts on '{target_file}'.",
                    failure_pattern=f"{last_rep.get('failure_category')}: {','.join(last_rep.get('failed_check_names') or [])}",
                    project_id=ctx.project_id,
                    model_id=last_rep.get("attempted_model") if lease_used else None,
                    requested_model_id=ctx.preferred_model,
                    producing_actor_kind="authenticated_worker_model" if (lease_used and last_rep.get("attempted_model")) else "deterministic_tool",
                    evidence_run_id=ctx.run_id,
                )
            blocker_msg = (
                "Protected repository verifier backend is held; candidate code execution refused on host"
                if (patch_res and patch_res.get("status") in ("held_protected_backend_required", "held_containment_backend_required"))
                else "Patch verification failed or worker unavailable"
            )
            with db_transaction() as c:
                c.execute(
                    "UPDATE project_task_contracts SET status = 'blocked', blocker_conditions_json = ?, updated_at = ? WHERE project_id = ? AND task_key = ?",
                    (jdump([blocker_msg]), now_iso(), ctx.project_id, ctx.tkey),
                )
            context_manager.save_project_memory_state(
                ctx.project_id,
                run_id=ctx.run_id,
                current_cycle_phase="blocked",
                escalation_step=7,
                failed_approaches=ctx.repair_events,
                next_action={"action": "patch_verification_blocked", "task_key": ctx.tkey, "reason": blocker_msg},
            )
            ctx.steps_executed.append({
                "task_key": ctx.tkey,
                "status": "blocked",
                "lease_id": lease_used,
                "action_origin": ctx.action_origin,
                "proposal_validity": True,
                "action_appropriateness": "unmeasured" if ctx.action_origin == "template" else True,
                "execution_outcome": "held" if (patch_res and patch_res.get("status") == "held_protected_backend_required") else "failed",
                "task_outcome": "blocked",
            })
            return "halt"

        diff_bytes = str(patch_res.get("unified_diff") or "").encode("utf-8")
        res_repo_t2 = wm.execute_checkpointed_work_boundary(
            ctx.project_id,
            ctx.tkey,
            lambda _pkt: {
                "epistemic_category": "verified_artifact",
                "statement": (
                    f"Applied and verified bug-fix patch on '{target_file}' under revision {ctx.ledger.revision_number} "
                    f"(publicran={patch_res['public_tests']['tests_run']}, "
                    f"holdoutran={(patch_res.get('holdout_tests') or {}).get('tests_run', 0)}, "
                    f"backend={patch_res.get('containment_backend')}, "
                    f"unrelated_preserved={patch_res['unrelated_files_preserved']})."
                ),
                "lease_id": lease_used,
                "observation_payload": patch_res,
                "publish_artifact": {
                    "filename": ctx.next_tc["expected_output"],
                    "content_bytes": diff_bytes,
                },
                "output_summary": {
                    "target_file": target_file,
                    "target_files": target_files,
                    "before_sha256": patch_res.get("before_sha256"),
                    "after_sha256": patch_res.get("after_sha256"),
                    "public_tests_run": patch_res["public_tests"]["tests_run"],
                    "holdout_tests_run": (patch_res.get("holdout_tests") or {}).get("tests_run", 0),
                    "verification_scope": patch_res.get("status", "public_diagnostics_passed"),
                    "protected_verification": bool(patch_res.get("protected_verification", False)),
                    "containment_backend": patch_res.get("containment_backend"),
                    "filesystem_and_network_containment": patch_res.get("filesystem_and_network_containment", False),
                    "unrelated_files_preserved": patch_res["unrelated_files_preserved"],
                    "unrelated_file_hashes": patch_res.get("unrelated_file_hashes") or {},
                    "prompts_sent": prompts_sent,
                    "producing_actor": producing_actor,
                    "producing_model": accepted_patch_model,
                    "requested_model": ctx.preferred_model,
                    "lease_id": lease_used,
                    "decision_summary": ctx.op_summary,
                },
                "next_action": "execute_t3_publish_change_report",
            },
            verifier_fn=ctx.verifier_fn,
        )
        ctx.steps_executed.append({
            "task_key": ctx.tkey,
            "status": res_repo_t2["task_status"],
            "artifact_id": res_repo_t2["published_artifact_id"],
            "lease_id": lease_used,
            "producing_actor": producing_actor,
            "selected_tool": ctx.val_gate["selected_tool"],
            "action_origin": ctx.action_origin,
            "proposal_validity": True,
            "action_appropriateness": "unmeasured" if ctx.action_origin == "template" else True,
            "execution_outcome": "succeeded",
            "task_outcome": res_repo_t2["task_status"],
        })
        return "continue"

    # `verifier:repo_change_summary_v1` — resolve upstream contracts by DAG ancestry + verifier_id (DELIB-015 / C1)
    if ctx.s2_trial_options is not None and getattr(ctx.s2_trial_options, "budget_controller", None) is not None:
        ctx.s2_trial_options.budget_controller.require_remaining_budget("t3_publish_change_report")
    t1_tc = find_upstream_contract_by_verifier(
        ctx.project_id, ctx.next_tc, "verifier:repo_inspection_and_reproduction_v1"
    )
    t2_tc = find_upstream_contract_by_verifier(
        ctx.project_id, ctx.next_tc, "verifier:protected_repo_bugfix_v1"
    )
    t1_out = (t1_tc or {}).get("output_summary") or {}
    t2_out = (t2_tc or {}).get("output_summary") or {}
    target_file = str(t2_out.get("target_file") or ctx.active_constraints.get("target_file") or "unknown_target.py")
    lease_from_t2 = t2_out.get("lease_id")
    holdout_tests_run = int(t2_out.get("holdout_tests_run") or 0)
    public_tests_run = int(t2_out.get("public_tests_run") or 0)
    t2_scope = str(t2_out.get("verification_scope") or ("verified_for_scope" if holdout_tests_run > 0 else "public_diagnostics_passed"))

    report_md = (
        f"# Repository Bug-Fix Verification Report (Requirement Revision {ctx.ledger.revision_number})\n\n"
        f"## Summary of Repair\n"
        f"- **Target Module**: `{target_file}`\n"
        f"- **Before SHA-256**: `{t2_out.get('before_sha256')}`\n"
        f"- **After SHA-256**: `{t2_out.get('after_sha256')}`\n"
        f"- **Report Producing Actor**: `deterministic_controller` (Referenced Patch Lease `{lease_from_t2}`)\n"
        f"- **Patch Producing Actor**: `{t2_out.get('producing_actor', 'authenticated_worker_model')}`\n\n"
        f"## Independent Test Suite Verification\n"
        f"- **Verification Scope**: `{t2_scope}`\n"
        f"- **Initial Failing Public Tests Reproduced**: `{t1_out.get('initial_failures', 1)}` failure(s) across `{t1_out.get('initial_tests_run', 0)}` test(s)\n"
        f"- **Post-Patch Public Tests Passed**: `{public_tests_run}` passed, `0` failed\n"
        f"- **Protected Holdout Tests Passed**: `{holdout_tests_run}` passed, `0` failed\n"
        f"- **Containment Backend**: `{t2_out.get('containment_backend', 'held')}`\n"
        f"- **Unrelated Files Preserved**: `{t2_out.get('unrelated_files_preserved', True)}`\n"
        f"- **Untouched File SHA-256 Digests**: `{json.dumps(t2_out.get('unrelated_file_hashes') or {}, sort_keys=True)}`\n"
    )
    report_bytes = report_md.encode("utf-8")
    holdout_required = bool(eff_holdout)
    suite_check_ok = (
        (public_tests_run > 0 and holdout_tests_run > 0)
        if holdout_required
        else (public_tests_run > 0 and t2_scope == "public_diagnostics_passed")
    )
    report_checks = [
        {"name": "cites_target_file", "passed": bool(target_file and target_file in report_md)},
        {"name": "cites_public_and_holdout_pass", "passed": suite_check_ok},
        {"name": "cites_unrelated_files_preserved", "passed": bool(t2_out.get("unrelated_files_preserved") is True)},
    ]

    res_repo_t3 = wm.execute_checkpointed_work_boundary(
        ctx.project_id,
        ctx.tkey,
        lambda _pkt: {
            "epistemic_category": "verified_artifact",
            "statement": f"Published repository bug-fix report for '{target_file}' (Revision {ctx.ledger.revision_number}, scope={t2_scope}).",
            "lease_id": None,
            "report_checks": report_checks,
            "publish_artifact": {
                "filename": ctx.next_tc["expected_output"],
                "content_bytes": report_bytes,
            },
            "output_summary": {
                "target_file": target_file,
                "public_tests_run": public_tests_run,
                "holdout_tests_run": holdout_tests_run,
                "verification_scope": t2_scope,
                "unrelated_files_preserved": t2_out.get("unrelated_files_preserved", True),
                "producing_actor": "deterministic_controller",
                "lease_id": None,
                "referenced_patch_lease_id": lease_from_t2,
                "decision_summary": ctx.op_summary,
            },
            "next_action": "deliver",
        },
        verifier_fn=ctx.verifier_fn,
    )
    ctx.steps_executed.append({
        "task_key": ctx.tkey,
        "status": res_repo_t3["task_status"],
        "artifact_id": res_repo_t3["published_artifact_id"],
        "lease_id": None,
        "producing_actor": "deterministic_controller",
        "referenced_patch_lease_id": lease_from_t2,
        "selected_tool": ctx.val_gate["selected_tool"],
        "action_origin": ctx.action_origin,
        "proposal_validity": True,
        "action_appropriateness": "unmeasured" if ctx.action_origin == "template" else True,
        "execution_outcome": "succeeded",
        "task_outcome": res_repo_t3["task_status"],
    })
    return "continue"
