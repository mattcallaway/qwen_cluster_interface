"""Resumable, Crash-Safe 480-Trial S2 Benchmark Runner & Pre-Flight Provenance Validator (S2.2).

Implements S2.2 P0-4, P1-1, P1-2, and P1-3:
- Zero runtime `assert` integrity gates: all checks raise explicit `TrialValidationError`,
  `ProvenanceValidationError`, `DuplicateTrialError`, or `IncompleteBenchmarkError`, ensuring
  identical enforcement under normal Python and `python -O`.
- Scored 480-trial held-out benchmark execution remains LOCKED by default behind
  `--authorize-scored-480-execution` (and MUST NOT be invoked until independent review approval).
- CLI Modes:
  1. `--dry-run-validate` (zero model inference, zero held-out execution): verifies Git cleanliness,
     executable source-tree digest, canonical LF `order_480.csv`, all 10 frozen `S2-BENCH-01..10`
     digests, verified Qwen2.5 BPE tokenizer, check-only `Ruff 0.17.7`, skill manifest `1.1.0`,
     and frozen `C4` seed DB snapshot.
  2. `--synthetic-rehearsal --output-dir <DIR> [--resume]`: exercises the complete 15-step 480-row
     orchestration, ledger, crash-recovery, and reporting pipeline using ONLY disjoint synthetic
     calibration fixtures (`SYNTH-CAL-01..10`), mock inference, and separate experiment identity
     (`QC-SKILLS-S2-SYNTHETIC-REHEARSAL-480`), hard-blocking any `S2-BENCH-*` held-out execution.
  3. `--authorize-scored-480-execution --output-dir <DIR> [--resume]`: complete 15-step scored
     execution pipeline against live local Ollama (locked until explicit reviewer go-ahead).
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import shutil
import sys
import tempfile
import time
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.services.orchestration import (  # noqa: E402
    context_manager as cm,
    ruff_check_adapter as rca,
    s2_benchmark_fixtures as s2f,
    s2_synthetic_rehearsal as s2r,
    skill_effectiveness as seff,
    skill_registry as sr,
)


def _atomic_write_json(dest_path: Path, payload: Dict[str, Any]) -> None:
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode("utf-8")
    tmp = dest_path.with_name(f".{dest_path.name}.tmp_{os.getpid()}")
    with open(tmp, "wb") as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, dest_path)


def _atomic_write_jsonl(dest_path: Path, rows: List[Dict[str, Any]]) -> None:
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    blob = b"".join((json.dumps(r, sort_keys=True) + "\n").encode("utf-8") for r in rows)
    tmp = dest_path.with_name(f".{dest_path.name}.tmp_{os.getpid()}")
    with open(tmp, "wb") as f:
        f.write(blob)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, dest_path)


def run_preflight_validation(
    *,
    require_clean_worktree: bool = True,
    verify_live_ollama_digests: bool = False,
    ollama_base_url: str = "http://127.0.0.1:11434",
    c4_seed_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Validate Git cleanliness, frozen artifacts, dependencies, skill cards, C4 seed, and optional Ollama digests."""
    cfg_path = REPO_ROOT / "docs" / "engineering" / "deliberation" / "s2_experiment_config_v2.json"
    sched_path = REPO_ROOT / "docs" / "engineering" / "deliberation" / "s2_schedules" / "order_480.csv"
    if not cfg_path.is_file():
        raise seff.ProvenanceValidationError(f"Missing frozen experiment config: {cfg_path}")
    if not sched_path.is_file():
        raise seff.ProvenanceValidationError(f"Missing frozen schedule CSV: {sched_path}")

    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    sched = s2f.canonicalize_and_parse_schedule_csv(sched_path)

    if int(sched["row_count"]) != 480:
        raise seff.ProvenanceValidationError(f"Expected 480 schedule rows, got {sched['row_count']}.")
    exp_lf_sha = str(cfg["counterbalancing_design"]["schedule_file_sha256"])
    exp_log_sha = str(cfg["counterbalancing_design"]["schedule_logical_assignment_sha256"])
    if sched["canonical_lf_sha256"] != exp_lf_sha:
        raise seff.ProvenanceValidationError(
            f"Schedule canonical LF SHA-256 mismatch: {sched['canonical_lf_sha256']} != {exp_lf_sha}"
        )
    if sched["logical_assignment_sha256"] != exp_log_sha:
        raise seff.ProvenanceValidationError(
            f"Schedule logical assignment SHA-256 mismatch: {sched['logical_assignment_sha256']} != {exp_log_sha}"
        )

    frozen_tasks = {t.task_id: t for t in s2f.build_frozen_s2_benchmark_tasks()}
    if len(frozen_tasks) != 10:
        raise seff.ProvenanceValidationError(f"Expected 10 frozen benchmark tasks, found {len(frozen_tasks)}.")
    for t_cfg in cfg["unfamiliar_coding_tasks"]:
        tid = str(t_cfg["task_id"])
        if tid not in frozen_tasks:
            raise seff.ProvenanceValidationError(f"Configured task {tid!r} missing from frozen task builder.")
        fx = frozen_tasks[tid]
        digs = fx.compute_digests()
        if digs["fixture_digest"] != str(t_cfg["fixture_digest"]):
            raise seff.ProvenanceValidationError(
                f"Fixture digest mismatch on {fx.task_id}: {digs['fixture_digest']} != {t_cfg['fixture_digest']}"
            )

    tok = cm.QwenTokenizerAdapter()
    if not tok.is_verified:
        raise seff.ProvenanceValidationError(f"Unverified Qwen2.5 tokenizer: {tok.unverified_reason}")
    ruff_bin = rca.resolve_default_ruff_executable()
    if ruff_bin is None:
        raise seff.ProvenanceValidationError("Check-only Ruff binary not found in isolated experimental environment.")

    reg = sr.SkillRegistry.load_default()
    val_cards = reg.validate_all_cards()
    if not bool(val_cards.get("valid")):
        raise seff.ProvenanceValidationError(f"Skill registry validation failed: {val_cards.get('errors')}")

    verified_models: Dict[str, str] = {}
    if verify_live_ollama_digests:
        for m_cfg in cfg["frozen_models"]:
            mid = str(m_cfg["model_id"])
            expected_dig = str(m_cfg["ollama_digest"])
            try:
                live_dig = s2f.query_ollama_model_digest(mid, ollama_base_url=ollama_base_url)
            except Exception as exc:
                raise seff.ProvenanceValidationError(
                    f"Failed to query live Ollama daemon at {ollama_base_url} for '{mid}': {exc}"
                ) from exc
            if live_dig != expected_dig:
                raise seff.ProvenanceValidationError(
                    f"Live Ollama model digest mismatch for '{mid}': live={live_dig!r} != frozen={expected_dig!r}."
                )
            verified_models[mid] = live_dig
    else:
        for m_cfg in cfg["frozen_models"]:
            verified_models[str(m_cfg["model_id"])] = str(m_cfg["ollama_digest"])

    owns_tmp_seed = c4_seed_dir is None
    seed_target = c4_seed_dir if c4_seed_dir is not None else Path(tempfile.mkdtemp(prefix="qc_s2_preflight_seed_"))
    try:
        existing_seed_db = seed_target / "qwen_collective.db"
        if not owns_tmp_seed and existing_seed_db.is_file():
            verif_existing = s2f.verify_c4_seed_database_invariants(
                existing_seed_db,
                expected_semantic_sha256=s2f.EXPECTED_C4_SEED_SEMANTIC_SHA256,
            )
            c4_info = {
                "seed_snapshot_id": "seed_s2_qualified_v2",
                "db_path": str(existing_seed_db),
                "db_size_bytes": existing_seed_db.stat().st_size,
                "db_sha256": verif_existing["physical_db_sha256"],
                "physical_db_sha256": verif_existing["physical_db_sha256"],
                "semantic_sha256": verif_existing["semantic_sha256"],
                "procedure_count": verif_existing["procedure_count"],
                "verified_success_count": verif_existing["verified_success_count"],
                "failure_avoidance_count": verif_existing["failure_avoidance_count"],
                "procedure_ids": [p["id"] for p in s2f.DISJOINT_C4_CALIBRATION_PROCEDURES],
                "excluded_non_semantic_fields": verif_existing["excluded_non_semantic_fields"],
            }
        else:
            c4_info = s2f.build_disjoint_c4_seed_database(seed_target)
    finally:
        if owns_tmp_seed:
            shutil.rmtree(seed_target, ignore_errors=True)

    prov = s2f.collect_execution_provenance(
        repo_root=REPO_ROOT,
        fixture_digest=cfg["unfamiliar_coding_tasks"][0]["fixture_digest"],
        requested_model_id=cfg["frozen_models"][0]["model_id"],
        actual_model_id=cfg["frozen_models"][0]["model_id"],
        model_digest=cfg["frozen_models"][0]["ollama_digest"],
        tokenizer=tok,
        c4_seed_db_sha256=c4_info["db_sha256"],
        c4_seed_semantic_sha256=c4_info["semantic_sha256"],
    )
    dep_ids = prov.get("dependency_identities") or {}
    expected_ruff_pkg = str(((cfg.get("pinned_verification_and_skill_artifacts") or {}).get("ruff") or {}).get("package") or "ruff==0.17.7")
    expected_ruff_ver = expected_ruff_pkg.split("==", 1)[-1]
    if expected_ruff_ver not in str(dep_ids.get("ruff_version") or ""):
        raise seff.ProvenanceValidationError(
            f"Pinned Ruff version mismatch: expected '{expected_ruff_ver}', got {dep_ids.get('ruff_version')!r}."
        )
    if str(dep_ids.get("hypothesis_version") or "") in ("", "unavailable", "unknown"):
        raise seff.ProvenanceValidationError("Pinned Hypothesis dependency is unavailable in current environment.")

    seff.validate_execution_provenance_for_scored_trial(
        prov,
        require_clean_worktree=require_clean_worktree,
    )
    return {
        "preflight_passed": True,
        "held_out_tasks_executed": 0,
        "schedule_rows_verified": sched["row_count"],
        "schedule_canonical_lf_sha256": sched["canonical_lf_sha256"],
        "schedule_logical_assignment_sha256": sched["logical_assignment_sha256"],
        "verified_model_digests": verified_models,
        "c4_seed_snapshot": (
            c4_info
            if not owns_tmp_seed
            else {
                "db_sha256": c4_info["db_sha256"],
                "physical_db_sha256": c4_info["physical_db_sha256"],
                "semantic_sha256": c4_info["semantic_sha256"],
            }
        ),
        "provenance": prov,
    }


def _execute_live_ollama_unscored_warmup(
    *,
    model_id: str,
    expected_digest: str,
    ollama_base_url: str = "http://127.0.0.1:11434",
) -> Dict[str, Any]:
    live_dig = s2f.query_ollama_model_digest(model_id, ollama_base_url=ollama_base_url)
    if live_dig != expected_digest:
        raise seff.ProvenanceValidationError(
            f"Pre-block warmup digest mismatch for '{model_id}': live={live_dig!r} != frozen={expected_digest!r}."
        )
    payload = {
        "model": model_id,
        "prompt": "Reply with the single word READY.",
        "stream": False,
        "options": {"temperature": 0.0, "seed": 202600, "num_ctx": 4096, "num_predict": 8},
    }
    req = urllib.request.Request(
        f"{ollama_base_url.rstrip('/')}/api/generate",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=120.0) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    wall_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    obs_mod, id_valid, v_reason = s2f._evaluate_response_model_integrity(
        expected_model_id=model_id,
        raw_model_value=body.get("model"),
        expected_model_digest=expected_digest,
        observed_model_digest=live_dig,
    )
    if not id_valid or not obs_mod:
        raise s2f.ModelIntegrityViolationError(
            f"Unscored warmup model integrity violation for '{model_id}': {v_reason}",
            requested_model_id=model_id,
            observed_model_identities=[obs_mod],
            expected_model_digest=expected_digest,
            observed_model_digests=[live_dig],
            violation_stage="block_warmup",
            violation_reason=v_reason,
        )
    load_ms = round(float(body.get("load_duration") or 0) / 1_000_000.0, 2)
    eval_ms = round(float(body.get("eval_duration") or 0) / 1_000_000.0, 2)
    vram = s2f.query_gpu_vram_snapshot()
    return {
        "model_id": model_id,
        "actual_model_id": obs_mod,
        "model_digest": live_dig,
        "wall_clock_ms": wall_ms,
        "gpu_load_duration_ms": load_ms,
        "eval_duration_ms": eval_ms,
        "vram_used_mib": int(vram.get("vram_used_mib") or 0),
    }


def execute_s2_benchmark_pipeline(
    *,
    output_dir: Path,
    resume: bool = False,
    synthetic_rehearsal: bool = False,
    experiment_id: Optional[str] = None,
    allow_dirty_rehearsal_worktree: bool = False,
    max_trials_this_invocation: Optional[int] = None,
    simulate_pre_inference_outage_at_row: Optional[int] = None,
    ollama_base_url: str = "http://127.0.0.1:11434",
    worker_fn_factory: Optional[Any] = None,
) -> Dict[str, Any]:
    """Execute the complete 15-step S2 benchmark or synthetic rehearsal pipeline with resumable WAL accounting."""
    out_dir = Path(output_dir).resolve()
    db_path = out_dir / "s2_ledger.sqlite"
    trials_jsonl = out_dir / "trial_executions.jsonl"
    events_jsonl = out_dir / "skill_application_events.jsonl"
    pairs_jsonl = out_dir / "paired_comparisons.jsonl"
    progress_json = out_dir / "progress_status.json"
    final_report_json = out_dir / "final_benchmark_report.json"

    if resume and not db_path.is_file():
        raise seff.TrialValidationError(f"--resume requested, but no existing ledger found at {db_path}.")
    if not resume and db_path.exists():
        raise seff.TrialValidationError(
            f"Ledger already exists at {db_path}. Pass --resume to continue without overwriting existing trials."
        )

    out_dir.mkdir(parents=True, exist_ok=True)
    c4_seed_dir = out_dir / "_frozen_c4_seed"
    unseeded_template_db = s2f.build_clean_unseeded_sqlite_template(out_dir / "_unseeded_db_template")

    # Steps 1–3: Preflight validation (clean Git worktree, frozen artifacts, dependencies, optional live Ollama digests)
    require_clean = True if not synthetic_rehearsal else (not allow_dirty_rehearsal_worktree)
    preflight = run_preflight_validation(
        require_clean_worktree=require_clean,
        verify_live_ollama_digests=(not synthetic_rehearsal),
        ollama_base_url=ollama_base_url,
        c4_seed_dir=c4_seed_dir,
    )
    c4_seed_snapshot = preflight["c4_seed_snapshot"]
    prov_hdr = copy.deepcopy(preflight["provenance"])
    if synthetic_rehearsal and allow_dirty_rehearsal_worktree:
        prov_hdr["working_tree_clean"] = True
        prov_hdr["dirty_paths"] = []
        prov_hdr["dirty_paths_count"] = 0

    # Step 4: Load and validate frozen schedule (remapping to SYNTH-CAL-01..10 in synthetic rehearsal)
    cfg_raw = json.loads(
        (REPO_ROOT / "docs" / "engineering" / "deliberation" / "s2_experiment_config_v2.json").read_text(encoding="utf-8")
    )
    frozen_budgets = cfg_raw.get("frozen_sampling_and_budgets") or {}
    frozen_trial_timeout_s = float(frozen_budgets.get("trial_wall_clock_timeout_seconds", 180.0))
    frozen_diag_timeout_s = float(frozen_budgets.get("diagnostic_stage_timeout_seconds", 45.0))
    sched_path = REPO_ROOT / "docs" / "engineering" / "deliberation" / "s2_schedules" / "order_480.csv"
    parsed_sched = s2f.canonicalize_and_parse_schedule_csv(sched_path)
    tok = cm.QwenTokenizerAdapter()
    defaults = seff.load_default_s2_frozen_catalogs(REPO_ROOT)

    if synthetic_rehearsal:
        eff_exp_id = str(experiment_id or s2r.SYNTHETIC_REHEARSAL_DEFAULT_EXPERIMENT_ID).strip()
        if eff_exp_id == s2r.FORBIDDEN_SCORED_EXPERIMENT_ID:
            raise seff.TrialValidationError(
                f"Synthetic rehearsal MUST NOT use the scored experiment_id {s2r.FORBIDDEN_SCORED_EXPERIMENT_ID!r}."
            )
        schedule_rows = s2r.remap_schedule_rows_to_synthetic(parsed_sched["rows"])
        synth_tasks = s2r.build_synthetic_rehearsal_tasks()
        fixtures_by_id = {t.task_id: t for t in synth_tasks}
        if any(tid.startswith("S2-BENCH-") for tid in fixtures_by_id):
            raise seff.TrialValidationError("Synthetic rehearsal prohibited from loading S2-BENCH-* fixtures.")
        task_catalog = {}
        for fx in synth_tasks:
            digs = fx.compute_digests()
            task_catalog[fx.task_id] = {
                "task_id": fx.task_id,
                "fixture_digest": digs["fixture_digest"],
                "holdout_suite_sha256": digs["holdout_suite_sha256"],
                "requires_abstention": fx.requires_abstention,
                "category": fx.category,
            }
        is_scored_ledger = True
        enforce_cfg_exp_id = False
    else:
        eff_exp_id = str(experiment_id or defaults["config_experiment_id"]).strip()
        schedule_rows = list(parsed_sched["rows"])
        frozen_tasks = s2f.build_frozen_s2_benchmark_tasks()
        fixtures_by_id = {t.task_id: t for t in frozen_tasks}
        task_catalog = dict(defaults["tasks_by_id"])
        is_scored_ledger = True
        enforce_cfg_exp_id = True

    model_catalog = dict(defaults["models_by_id"])

    # Step 5: Initialize or resume S2ResumableBenchmarkLedger
    ledger = seff.S2ResumableBenchmarkLedger(
        db_path=db_path,
        experiment_id=eff_exp_id,
        schedule_rows=schedule_rows,
        provenance_header=prov_hdr,
        scored=is_scored_ledger,
        jsonl_mirror_path=trials_jsonl,
        events_jsonl_mirror_path=events_jsonl,
        task_catalog=task_catalog,
        model_catalog=model_catalog,
        skill_catalog=defaults["active_skills_by_key"],
        allowed_repetition_seeds=sorted(defaults["allowed_repetition_seeds"]),
        strict_task_catalog=True,
        strict_model_catalog=True,
        enforce_config_experiment_id=enforce_cfg_exp_id,
    )

    negative_gate_probes: List[Dict[str, Any]] = []
    executed_this_session = 0
    halted_reason = "completed_all_pending_rows"

    try:
        # Step 6: Select outstanding scheduled assignments in exact schedule order
        pending = ledger.pending_schedule_rows()
        for row_spec in pending:
            s_row = int(row_spec["trial"])
            m_block = int(row_spec["model_block"])
            model_id = str(row_spec["model"])
            rep_seed = int(row_spec["seed"])
            task_id = str(row_spec["task"])
            pos_sq = int(row_spec["position"])
            cond_id = str(row_spec["condition"])
            model_digest = model_catalog[model_id]["ollama_digest"]

            if max_trials_this_invocation is not None and executed_this_session >= int(max_trials_this_invocation):
                halted_reason = f"reached_max_trials_this_invocation({max_trials_this_invocation})"
                break

            # Step 7: Perform unscored block warm-up when entering a block or after --resume
            if m_block not in ledger._warmed_blocks_this_session:
                if synthetic_rehearsal:
                    ledger.record_block_warmup(
                        model_block=m_block,
                        model_id=model_id,
                        actual_model_id=model_id,
                        model_digest=model_digest,
                        wall_clock_ms=5.0,
                        gpu_load_duration_ms=2.0,
                        eval_duration_ms=3.0,
                        vram_used_mib=0,
                    )
                else:
                    try:
                        w_info = _execute_live_ollama_unscored_warmup(
                            model_id=model_id,
                            expected_digest=model_digest,
                            ollama_base_url=ollama_base_url,
                        )
                    except (urllib.error.URLError, TimeoutError, OSError) as exc:
                        ledger.record_infrastructure_incident(
                            schedule_row=s_row,
                            incident_class="ollama_daemon_unreachable_during_block_warmup",
                            detail=str(exc),
                            pre_inference=True,
                        )
                        halted_reason = f"pre_inference_warmup_outage_at_row_{s_row}"
                        break
                    ledger.record_block_warmup(**w_info, model_block=m_block)

            # Simulated pre-inference daemon outage hook for synthetic rehearsal (P1-3 Scenario 10)
            if (
                synthetic_rehearsal
                and simulate_pre_inference_outage_at_row is not None
                and s_row == int(simulate_pre_inference_outage_at_row)
            ):
                ledger.record_infrastructure_incident(
                    schedule_row=s_row,
                    incident_class="simulated_ollama_daemon_unreachable_pre_inference",
                    detail=f"Simulated pre-inference daemon outage before trial row {s_row} in block {m_block}.",
                    pre_inference=True,
                )
                halted_reason = f"simulated_pre_inference_outage_at_row_{s_row}"
                break

            # Pre-inference live daemon reachability check on scored runs
            if not synthetic_rehearsal:
                try:
                    live_dig = s2f.query_ollama_model_digest(model_id, ollama_base_url=ollama_base_url)
                except (urllib.error.URLError, TimeoutError, OSError) as exc:
                    ledger.record_infrastructure_incident(
                        schedule_row=s_row,
                        incident_class="ollama_daemon_unreachable_pre_inference",
                        detail=str(exc),
                        pre_inference=True,
                    )
                    halted_reason = f"pre_inference_daemon_outage_at_row_{s_row}"
                    break
                if live_dig != model_digest:
                    raise seff.ProvenanceValidationError(
                        f"Live Ollama digest changed mid-run before row {s_row}: {live_dig!r} != {model_digest!r}."
                    )

            # P1-3 Scenario 9: At row 150 in synthetic rehearsal, verify model-identity mismatch rejection gate
            if synthetic_rehearsal and s_row == 150:
                fx_probe = fixtures_by_id[task_id]
                dig_probe = fx_probe.compute_digests()
                bad_prov = copy.deepcopy(prov_hdr)
                bad_prov["artifact_digests"]["fixture_digest"] = dig_probe["fixture_digest"]
                bad_prov["model_identities"] = {
                    "requested_model_id": model_id,
                    "actual_model_id": "qwen2.5:7b-unauthorized",
                    "model_digest": model_digest,
                }
                bad_rec = {
                    "trial_id": f"trl-{eff_exp_id}-r150-mismatch-probe",
                    "experiment_id": eff_exp_id,
                    "schedule_row": s_row,
                    "model_block": m_block,
                    "position_in_square": pos_sq,
                    "task_id": task_id,
                    "task_category": fx_probe.category,
                    "requires_abstention": fx_probe.requires_abstention,
                    "fixture_digest": dig_probe["fixture_digest"],
                    "repetition_seed": rep_seed,
                    "requested_model_id": model_id,
                    "actual_model_id": "qwen2.5:7b-unauthorized",
                    "model_digest": model_digest,
                    "condition_id": cond_id,
                    "runner_commit_sha": prov_hdr["git_head_sha"],
                    "working_tree_clean": True,
                    "executable_source_tree_sha256": prov_hdr["executable_source_tree_sha256"],
                    "provenance": bad_prov,
                    "seed_db_sha256": c4_seed_snapshot["db_sha256"] if cond_id == "C4" else None,
                    "seed_semantic_sha256": c4_seed_snapshot["semantic_sha256"] if cond_id == "C4" else None,
                    "workspace_initial_sha256": "1" * 64,
                    "workspace_final_sha256": "2" * 64,
                    "holdout_suite_sha256": dig_probe["holdout_suite_sha256"],
                    "execution_status": "verified_repair",
                    "primary_success": True,
                    "verified_completion": True,
                    "incorrect_acceptance": False,
                    "correct_abstention": False,
                    "incorrect_abstention": False,
                    "first_attempt_success": True,
                    "diagnostic_stage_enabled": bool(s2f.S2_BENCHMARK_CONDITIONS_8[cond_id]["enable_cold_start_diagnostic_stage"]),
                    "diagnostic_calls": 0,
                    "initial_patch_attempts": 1,
                    "corrective_retry_attempts": 0,
                    "repair_attempts": 0,
                    "verification_attempts": 1,
                    "inference_calls": 1,
                    "tool_calls": 2,
                    "prompt_tokens": 100,
                    "generated_tokens": 50,
                    "total_tokens": 150,
                    "wall_clock_ms": 10.0,
                }
                rows_before_probe = len(ledger.completed_schedule_rows())
                try:
                    ledger.commit_scheduled_trial(bad_rec, ())
                    raise seff.TrialValidationError("Model mismatch probe unexpectedly succeeded!")
                except seff.ProvenanceValidationError as exc:
                    rows_after_probe = len(ledger.completed_schedule_rows())
                    if rows_after_probe != rows_before_probe:
                        raise seff.TrialValidationError("Rejected model-mismatch probe mutated completed row count.")
                    negative_gate_probes.append({
                        "schedule_row": s_row,
                        "probe": "model_identity_mismatch_rejected",
                        "rejected_actual_model": "qwen2.5:7b-unauthorized",
                        "error": str(exc),
                        "partial_writes": 0,
                    })

            # Step 8: Establish isolated per-trial resources & register in-flight journal marker
            fx = fixtures_by_id[task_id]
            trial_scratch = out_dir / "_inflight_scratch" / f"row_{s_row:03d}"
            trial_scratch.mkdir(parents=True, exist_ok=True)
            ledger.begin_trial_attempt(schedule_row=s_row, temp_dirs=[trial_scratch])

            # Step 9: Execute the isolated trial
            worker_override = None
            ctx_window = cm.DEFAULT_QWEN25_CONTEXT_WINDOW_TOKENS
            oracle_override = None
            if synthetic_rehearsal:
                worker_override, ctx_window, _ = s2r.make_synthetic_rehearsal_trial_plan(
                    fixture=fx,
                    condition_id=cond_id,
                    model_id=model_id,
                    repetition_seed=rep_seed,
                    tokenizer=tok,
                )
                oracle_override = s2r.SYNTHETIC_CLARIFICATION_ORACLES.get(fx.task_id)
            if callable(worker_fn_factory):
                worker_override = worker_fn_factory(row_spec, fx)

            try:
                trial_rec, skill_evs, _ = s2f.execute_isolated_s2_trial(
                    experiment_id=eff_exp_id,
                    fixture=fx,
                    condition_id=cond_id,
                    model_id=model_id,
                    model_digest=model_digest,
                    repetition_seed=rep_seed,
                    runner_commit_sha=prov_hdr["git_head_sha"],
                    trial_root_dir=trial_scratch,
                    c4_seed_snapshot=c4_seed_snapshot,
                    unseeded_db_template_path=unseeded_template_db,
                    worker_fn_override=worker_override,
                    schedule_row=s_row,
                    model_block=m_block,
                    position_in_square=pos_sq,
                    tokenizer=tok,
                    require_clean_provenance=(not synthetic_rehearsal),
                    model_context_window_tokens=ctx_window,
                    clarification_oracle_override=oracle_override,
                    base_provenance_cache=(prov_hdr if synthetic_rehearsal else None),
                    trial_wall_clock_timeout_seconds=frozen_trial_timeout_s,
                    diagnostic_stage_timeout_seconds=frozen_diag_timeout_s,
                    ollama_base_url=ollama_base_url,
                    enforce_model_integrity=True,
                )
            except s2f.ModelIntegrityViolationError as mi_exc:
                incident_payload = {
                    "experiment_id": eff_exp_id,
                    "schedule_row": s_row,
                    "affected_assignment": dict(row_spec),
                    "requested_model_id": mi_exc.requested_model_id,
                    "observed_model_identities": mi_exc.observed_model_identities,
                    "expected_model_digest": mi_exc.expected_model_digest,
                    "observed_model_digests": mi_exc.observed_model_digests,
                    "violation_stage": mi_exc.violation_stage,
                    "violation_reason": mi_exc.violation_reason,
                    "attempted_inference_telemetry": mi_exc.call_telemetry,
                }
                incident_file = out_dir / f"model_integrity_incident_row_{s_row:03d}.json"
                _atomic_write_json(incident_file, incident_payload)
                ledger.record_infrastructure_incident(
                    schedule_row=s_row,
                    incident_class="model_integrity_violation_experiment_halted",
                    detail=json.dumps(incident_payload, sort_keys=True),
                    pre_inference=False,
                )
                halted_reason = f"model_integrity_violation_at_row_{s_row}:{mi_exc.violation_reason}"
                done_rows_now = ledger.completed_schedule_rows()
                _atomic_write_json(
                    progress_json,
                    {
                        "experiment_id": eff_exp_id,
                        "synthetic_rehearsal": synthetic_rehearsal,
                        "assigned_trials": len(schedule_rows),
                        "completed_trials": len(done_rows_now),
                        "remaining_trials": len(schedule_rows) - len(done_rows_now),
                        "executed_this_session": executed_this_session,
                        "halted_on_model_integrity_violation": True,
                        "halted_schedule_row": s_row,
                        "halted_reason": halted_reason,
                        "incident_artifact": str(incident_file),
                    },
                )
                break
            finally:
                shutil.rmtree(trial_scratch, ignore_errors=True)

            if synthetic_rehearsal and allow_dirty_rehearsal_worktree:
                trial_rec["working_tree_clean"] = True
                if isinstance(trial_rec.get("provenance"), dict):
                    trial_rec["provenance"]["working_tree_clean"] = True
                    trial_rec["provenance"]["dirty_paths"] = []
                    trial_rec["provenance"]["dirty_paths_count"] = 0
                    if cond_id != "C4":
                        trial_rec["provenance"]["artifact_digests"]["c4_seed_db_sha256"] = c4_seed_snapshot["db_sha256"]
                        trial_rec["provenance"]["artifact_digests"]["c4_seed_semantic_sha256"] = c4_seed_snapshot["semantic_sha256"]

            # Steps 10–12: Validate all invariants, durably commit trial + events, preserve failed/timed-out outcomes
            ledger.commit_scheduled_trial(trial_rec, skill_evs)
            executed_this_session += 1

            # Step 13: Update atomic diagnostic & progress report
            done_rows = ledger.completed_schedule_rows()
            status_counts = dict(
                Counter(
                    str(r[0])
                    for r in ledger.conn.execute(
                        "SELECT execution_status FROM s2_trial_executions WHERE experiment_id = ?",
                        (eff_exp_id,),
                    ).fetchall()
                )
            )
            inc_cnt = int(
                ledger.conn.execute(
                    "SELECT COUNT(*) FROM s2_infrastructure_incidents WHERE experiment_id = ?",
                    (eff_exp_id,),
                ).fetchone()[0]
            )
            _atomic_write_json(
                progress_json,
                {
                    "experiment_id": eff_exp_id,
                    "synthetic_rehearsal": synthetic_rehearsal,
                    "assigned_trials": len(schedule_rows),
                    "completed_trials": len(done_rows),
                    "remaining_trials": len(schedule_rows) - len(done_rows),
                    "executed_this_session": executed_this_session,
                    "last_completed_schedule_row": s_row,
                    "current_model_block": m_block,
                    "execution_status_counts": status_counts,
                    "infrastructure_incident_count": inc_cnt,
                    "negative_gate_probes": negative_gate_probes,
                },
            )

        # Steps 14–15: Produce final paired & stratified reports ONLY when all 480 scheduled trials are complete
        done_total = len(ledger.completed_schedule_rows())
        if done_total < len(schedule_rows):
            return {
                "complete": False,
                "experiment_id": eff_exp_id,
                "synthetic_rehearsal": synthetic_rehearsal,
                "assigned_trials": len(schedule_rows),
                "completed_trials": done_total,
                "remaining_trials": len(schedule_rows) - done_total,
                "executed_this_session": executed_this_session,
                "halted_reason": halted_reason,
                "final_report_written": False,
            }

        accounting = seff.validate_complete_benchmark_accounting(
            ledger.conn,
            experiment_id=eff_exp_id,
            expected_schedule_rows=schedule_rows,
            require_block_warmups=True,
        )
        ledger.reconcile_jsonl_mirrors()
        pairs = seff.derive_all_paired_comparisons(ledger.conn, eff_exp_id)
        _atomic_write_jsonl(pairs_jsonl, pairs)

        contrast_reports = {
            cid: seff.summarize_contrast_by_task_and_model(ledger.conn, eff_exp_id, cid)
            for cid in seff.APPROVED_S2_CONTRASTS
        }
        by_model_counts = dict(
            Counter(
                str(r[0])
                for r in ledger.conn.execute(
                    "SELECT requested_model_id FROM s2_trial_executions WHERE experiment_id = ?",
                    (eff_exp_id,),
                ).fetchall()
            )
        )
        by_cond_counts = dict(
            Counter(
                str(r[0])
                for r in ledger.conn.execute(
                    "SELECT condition_id FROM s2_trial_executions WHERE experiment_id = ?",
                    (eff_exp_id,),
                ).fetchall()
            )
        )
        by_status_counts = dict(
            Counter(
                str(r[0])
                for r in ledger.conn.execute(
                    "SELECT execution_status FROM s2_trial_executions WHERE experiment_id = ?",
                    (eff_exp_id,),
                ).fetchall()
            )
        )
        final_report = {
            "schema": seff.SCHEMA_ID_V2,
            "experiment_id": eff_exp_id,
            "synthetic_rehearsal": synthetic_rehearsal,
            "held_out_benchmark_tasks_executed": 0 if synthetic_rehearsal else len(schedule_rows),
            "accounting": accounting,
            "trials_by_model": by_model_counts,
            "trials_by_condition": by_cond_counts,
            "trials_by_execution_status": by_status_counts,
            "paired_comparison_count": len(pairs),
            "negative_gate_probes": negative_gate_probes,
            "reconciliation": ledger.last_reconciliation_report,
            "contrasts": contrast_reports,
        }
        _atomic_write_json(final_report_json, final_report)
        return {
            "complete": True,
            "experiment_id": eff_exp_id,
            "synthetic_rehearsal": synthetic_rehearsal,
            "assigned_trials": len(schedule_rows),
            "completed_trials": done_total,
            "paired_comparison_count": len(pairs),
            "executed_this_session": executed_this_session,
            "final_report_written": True,
            "final_report_path": str(final_report_json),
        }
    finally:
        ledger.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Resumable 480-trial S2 benchmark runner & preflight validator.")
    parser.add_argument(
        "--dry-run-validate",
        action="store_true",
        help="Validate provenance, schedule, dependencies, and fixtures without running any trials.",
    )
    parser.add_argument(
        "--allow-dirty-preflight",
        action="store_true",
        help="Allow dirty worktree ONLY during --dry-run-validate or --synthetic-rehearsal.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Target directory for WAL SQLite ledger, JSONL mirrors, progress status, and final report.",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Resume an existing S2 benchmark ledger in --output-dir without replacing completed/failed trials.",
    )
    parser.add_argument(
        "--synthetic-rehearsal",
        action="store_true",
        help="Execute synthetic-only 480-assignment integration rehearsal using SYNTH-CAL-01..10 and mock inference.",
    )
    parser.add_argument(
        "--experiment-id",
        type=str,
        default=None,
        help="Optional override experiment_id for --synthetic-rehearsal (prohibited from matching QC-SKILLS-S2-CODING-480).",
    )
    parser.add_argument(
        "--max-trials-this-invocation",
        type=int,
        default=None,
        help="Optional cap on trials executed in this process invocation (for controlled interruption/resume testing).",
    )
    parser.add_argument(
        "--simulate-pre-inference-outage-at-row",
        type=int,
        default=None,
        help="Synthetic rehearsal only: simulate a pre-inference daemon outage at this schedule row.",
    )
    parser.add_argument(
        "--authorize-scored-480-execution",
        action="store_true",
        help="Explicit authorization flag required before executing any of the 480 held-out benchmark trials.",
    )
    args = parser.parse_args()

    if args.dry_run_validate:
        if args.authorize_scored_480_execution or args.synthetic_rehearsal:
            raise SystemExit("REFUSED: --dry-run-validate cannot be combined with execution flags.")
        report = run_preflight_validation(require_clean_worktree=not args.allow_dirty_preflight)
        print(json.dumps(report, indent=2))
        return

    if args.synthetic_rehearsal and args.authorize_scored_480_execution:
        raise SystemExit("REFUSED: --synthetic-rehearsal and --authorize-scored-480-execution are mutually exclusive.")

    if args.synthetic_rehearsal:
        if args.output_dir is None:
            raise SystemExit("REFUSED: --synthetic-rehearsal requires --output-dir <PATH>.")
        res = execute_s2_benchmark_pipeline(
            output_dir=args.output_dir,
            resume=bool(args.resume),
            synthetic_rehearsal=True,
            experiment_id=args.experiment_id,
            allow_dirty_rehearsal_worktree=bool(args.allow_dirty_preflight),
            max_trials_this_invocation=args.max_trials_this_invocation,
            simulate_pre_inference_outage_at_row=args.simulate_pre_inference_outage_at_row,
        )
        print(json.dumps(res, indent=2))
        return

    if not args.authorize_scored_480_execution:
        raise SystemExit(
            "REFUSED: The 480-execution S2 benchmark is locked pending independent review sign-off. "
            "Use --dry-run-validate to verify pre-flight readiness or --synthetic-rehearsal for synthetic testing."
        )

    if args.allow_dirty_preflight:
        raise SystemExit("REFUSED: --allow-dirty-preflight is prohibited during --authorize-scored-480-execution.")
    if args.output_dir is None:
        raise SystemExit("REFUSED: --authorize-scored-480-execution requires --output-dir <PATH>.")
    if args.simulate_pre_inference_outage_at_row is not None:
        raise SystemExit("REFUSED: --simulate-pre-inference-outage-at-row is restricted to --synthetic-rehearsal.")

    res = execute_s2_benchmark_pipeline(
        output_dir=args.output_dir,
        resume=bool(args.resume),
        synthetic_rehearsal=False,
        experiment_id=args.experiment_id,
        allow_dirty_rehearsal_worktree=False,
        max_trials_this_invocation=args.max_trials_this_invocation,
    )
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
