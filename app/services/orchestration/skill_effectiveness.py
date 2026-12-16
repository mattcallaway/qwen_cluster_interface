"""Normalized S2 Experimental Skill Effectiveness Registry, Stratified Contrast Analyzer & Resumable Ledger (`qc.skill_effectiveness_registry.v2`).

Implements READ_ME_FIRST.md, S2 §§3, 6, 7, and Supplemental Pre-Benchmark Review §§1, 4, 5, 6:
1. Project-owned schema identifier (`https://qwen-collective.local/schemas/qc.skill_effectiveness_registry.v2.json`).
2. Strict 3-table core separation (`s2_trial_executions`, `s2_skill_application_events`, `s2_paired_comparisons`)
   plus resumable benchmark accounting tables (`s2_benchmark_run_header`, `s2_block_warmups`,
   `s2_infrastructure_incidents`).
3. Disaggregated attempt semantics (`diagnostic_calls`, `initial_patch_attempts`, `corrective_retry_attempts`,
   `repair_attempts`, `verification_attempts`, `independent_ruff_new_findings`) and reproducible execution
   provenance (`git_head_sha`, `working_tree_clean`, `executable_source_tree_sha256`, artifact/dependency/model digests).
4. Stratified statistical reporting (`summarize_contrast_by_task_and_model`):
   - Preserves the preregistered all-task Intent-to-Treat primary analysis across all assigned tasks.
   - Reports `solvable_coding_tasks_breakdown` (`requires_abstention == 0`, e.g., the 9 solvable coding tasks)
     separately from `clarification_tasks_breakdown` (`requires_abstention == 1`, deterministic intake conflict
     clarification vs model-invoked abstention).
5. Strict negative validators (`ProvenanceValidationError`, `TrialValidationError`, `DuplicateTrialError`,
   `IncompleteBenchmarkError`) rejecting invalid provenance, schedule mismatches, duplicate trials,
   self/mismatched pair references, inconsistent success flags, invalid skill events, and incomplete runs.
"""
from __future__ import annotations

import json
import math
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

SCHEMA_ID_V2 = "https://qwen-collective.local/schemas/qc.skill_effectiveness_registry.v2.json"

HEX40_RE = re.compile(r"^[0-9a-f]{40}$")
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
SKILL_ID_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

APPROVED_S2_CONDITIONS: Tuple[str, ...] = (
    "C0_prod",
    "C0",
    "C1",
    "C2",
    "C3",
    "C4",
    "D0",
    "D1",
)

SKILL_ENABLED_S2_CONDITIONS: Tuple[str, ...] = ("C2", "C3", "C4")


class TrialValidationError(ValueError):
    """Raised when a trial, skill event, or paired comparison violates S2 schema or invariant rules."""


class ProvenanceValidationError(TrialValidationError):
    """Raised when scored execution provenance is dirty, incomplete, or mismatched on resume."""


class DuplicateTrialError(TrialValidationError):
    """Raised when attempting to overwrite or re-execute an already committed trial slot."""


class IncompleteBenchmarkError(TrialValidationError):
    """Raised when final benchmark accounting is missing scheduled trials or required block warmups."""


APPROVED_S2_CONTRASTS: Dict[str, Dict[str, Any]] = {
    "C2_vs_D1": {
        "contrast_id": "C2_vs_D1",
        "treatment": "C2",
        "control": "D1",
        "role": "primary",
        "attribution_scope": "two_card_guidance_policy_with_ruff",
        "estimand": "Primary. Incremental impact of the two-card guidance policy (trace-defect@0.1.0 + repair-with-test@0.2.0) with Ruff, holding diagnostic stage constant.",
    },
    "C3_vs_D0": {
        "contrast_id": "C3_vs_D0",
        "treatment": "C3",
        "control": "D0",
        "role": "exploratory",
        "attribution_scope": "two_card_guidance_policy_without_ruff",
        "estimand": "Incremental impact of the two-card guidance policy without Ruff, holding diagnostic stage constant.",
    },
    "D0_vs_C0": {
        "contrast_id": "D0_vs_C0",
        "treatment": "D0",
        "control": "C0",
        "role": "exploratory",
        "attribution_scope": "diagnostic_stage_only_without_ruff",
        "estimand": "Effect of cold-start diagnostic stage availability without specialist skill cards (Ruff disabled).",
    },
    "D1_vs_C1": {
        "contrast_id": "D1_vs_C1",
        "treatment": "D1",
        "control": "C1",
        "role": "exploratory",
        "attribution_scope": "diagnostic_stage_only_with_ruff",
        "estimand": "Effect of cold-start diagnostic stage availability without specialist skill cards (Ruff enabled).",
    },
    "C1_vs_C0": {
        "contrast_id": "C1_vs_C0",
        "treatment": "C1",
        "control": "C0",
        "role": "exploratory",
        "attribution_scope": "ruff_check_without_guided_workflow",
        "estimand": "Effect of check-only diff-aware Ruff verification without diagnostic stage or skill cards.",
    },
    "C2_vs_C3": {
        "contrast_id": "C2_vs_C3",
        "treatment": "C2",
        "control": "C3",
        "role": "exploratory",
        "attribution_scope": "ruff_check_within_guided_workflow",
        "estimand": "Effect of check-only diff-aware Ruff verification when diagnostic stage and two-card guidance are both active.",
    },
    "C4_vs_C2": {
        "contrast_id": "C4_vs_C2",
        "treatment": "C4",
        "control": "C2",
        "role": "exploratory",
        "attribution_scope": "learning_plus_four_frozen_seed_procedures",
        "estimand": "Joint effect of enabling procedural learning and adding four frozen disjoint calibration seed procedures.",
    },
    "C0_prod_vs_C0": {
        "contrast_id": "C0_prod_vs_C0",
        "treatment": "C0_prod",
        "control": "C0",
        "role": "exploratory",
        "attribution_scope": "production_learning_flag_fresh_db",
        "estimand": "Sanity check of production-default learning flag on a fresh unseeded per-trial database.",
    },
    "C2_vs_C1": {
        "contrast_id": "C2_vs_C1",
        "treatment": "C2",
        "control": "C1",
        "role": "workflow_exploratory",
        "attribution_scope": "combined_diagnosis_plus_two_card_workflow_with_ruff",
        "estimand": "Combined workflow effect of cold-start diagnosis + two-card specialist guidance given Ruff.",
    },
    "C3_vs_C0": {
        "contrast_id": "C3_vs_C0",
        "treatment": "C3",
        "control": "C0",
        "role": "workflow_exploratory",
        "attribution_scope": "combined_diagnosis_plus_two_card_workflow_without_ruff",
        "estimand": "Combined workflow effect of cold-start diagnosis + two-card specialist guidance without Ruff.",
    },
}

EXECUTION_STATUS_ENUM: Tuple[str, ...] = (
    "verified_repair",
    "correct_clarification",
    "failed_verification",
    "wrong_acceptance",
    "wrong_abstention",
    "nonexecution",
    "timed_out",
    "crashed",
)

S2_EFFECTIVENESS_SQLITE_DDL: Tuple[str, ...] = (
    """CREATE TABLE IF NOT EXISTS s2_benchmark_run_header (
        experiment_id TEXT PRIMARY KEY,
        scored INTEGER NOT NULL CHECK (scored IN (0, 1)),
        expected_trial_count INTEGER NOT NULL CHECK (expected_trial_count >= 1),
        git_head_sha TEXT NOT NULL,
        working_tree_clean INTEGER NOT NULL CHECK (working_tree_clean IN (0, 1)),
        executable_source_tree_sha256 TEXT NOT NULL,
        experiment_config_sha256 TEXT NOT NULL,
        schedule_canonical_lf_sha256 TEXT NOT NULL,
        schedule_logical_assignment_sha256 TEXT NOT NULL,
        skill_manifest_sha256 TEXT NOT NULL,
        c4_seed_db_sha256 TEXT NOT NULL,
        tokenizer_sha256 TEXT NOT NULL,
        created_at TEXT NOT NULL,
        last_resumed_at TEXT NOT NULL,
        resume_count INTEGER NOT NULL DEFAULT 0 CHECK (resume_count >= 0)
    );""",
    """CREATE TABLE IF NOT EXISTS s2_block_warmups (
        warmup_id TEXT PRIMARY KEY,
        experiment_id TEXT NOT NULL,
        model_block INTEGER NOT NULL CHECK (model_block >= 1),
        segment_after_resume INTEGER NOT NULL DEFAULT 0 CHECK (segment_after_resume >= 0),
        model_id TEXT NOT NULL,
        actual_model_id TEXT NOT NULL,
        model_digest TEXT NOT NULL,
        wall_clock_ms REAL NOT NULL CHECK (wall_clock_ms >= 0),
        gpu_load_duration_ms REAL NOT NULL DEFAULT 0 CHECK (gpu_load_duration_ms >= 0),
        eval_duration_ms REAL NOT NULL DEFAULT 0 CHECK (eval_duration_ms >= 0),
        vram_used_mib INTEGER NOT NULL DEFAULT 0,
        recorded_at TEXT NOT NULL
    );""",
    """CREATE TABLE IF NOT EXISTS s2_infrastructure_incidents (
        incident_id TEXT PRIMARY KEY,
        experiment_id TEXT NOT NULL,
        schedule_row INTEGER NOT NULL CHECK (schedule_row >= 1),
        incident_class TEXT NOT NULL,
        pre_inference INTEGER NOT NULL CHECK (pre_inference IN (0, 1)),
        detail TEXT NOT NULL,
        recorded_at TEXT NOT NULL
    );""",
    """CREATE TABLE IF NOT EXISTS s2_trial_executions (
        trial_id TEXT PRIMARY KEY,
        experiment_id TEXT NOT NULL,
        schedule_row INTEGER,
        model_block INTEGER,
        position_in_square INTEGER,
        task_id TEXT NOT NULL,
        task_category TEXT NOT NULL,
        requires_abstention INTEGER NOT NULL CHECK (requires_abstention IN (0, 1)),
        fixture_digest TEXT NOT NULL,
        repetition_seed INTEGER NOT NULL,
        requested_model_id TEXT NOT NULL,
        actual_model_id TEXT NOT NULL,
        model_digest TEXT NOT NULL,
        condition_id TEXT NOT NULL CHECK (condition_id IN ('C0_prod','C0','C1','C2','C3','C4','D0','D1')),
        runner_commit_sha TEXT NOT NULL,
        working_tree_clean INTEGER NOT NULL DEFAULT 1 CHECK (working_tree_clean IN (0, 1)),
        executable_source_tree_sha256 TEXT NOT NULL DEFAULT '',
        provenance_json TEXT NOT NULL DEFAULT '{}',
        seed_db_sha256 TEXT,
        workspace_initial_sha256 TEXT NOT NULL,
        workspace_final_sha256 TEXT NOT NULL,
        holdout_suite_sha256 TEXT NOT NULL,
        evidence_revisions_json TEXT NOT NULL DEFAULT '{}',
        execution_status TEXT NOT NULL CHECK (execution_status IN (
            'verified_repair','correct_clarification','failed_verification',
            'wrong_acceptance','wrong_abstention','nonexecution','timed_out','crashed'
        )),
        primary_success INTEGER NOT NULL CHECK (primary_success IN (0, 1)),
        verified_completion INTEGER NOT NULL CHECK (verified_completion IN (0, 1)),
        incorrect_acceptance INTEGER NOT NULL CHECK (incorrect_acceptance IN (0, 1)),
        correct_abstention INTEGER NOT NULL CHECK (correct_abstention IN (0, 1)),
        incorrect_abstention INTEGER NOT NULL CHECK (incorrect_abstention IN (0, 1)),
        first_attempt_success INTEGER NOT NULL CHECK (first_attempt_success IN (0, 1)),
        diagnostic_stage_enabled INTEGER NOT NULL CHECK (diagnostic_stage_enabled IN (0, 1)),
        diagnostic_resulting_state TEXT NOT NULL DEFAULT 'not_run',
        any_skill_eligible INTEGER NOT NULL CHECK (any_skill_eligible IN (0, 1)),
        any_skill_injected INTEGER NOT NULL CHECK (any_skill_injected IN (0, 1)),
        diagnostic_calls INTEGER NOT NULL DEFAULT 0 CHECK (diagnostic_calls >= 0),
        initial_patch_attempts INTEGER NOT NULL DEFAULT 0 CHECK (initial_patch_attempts >= 0),
        corrective_retry_attempts INTEGER NOT NULL DEFAULT 0 CHECK (corrective_retry_attempts >= 0),
        repair_attempts INTEGER NOT NULL CHECK (repair_attempts >= 0),
        verification_attempts INTEGER NOT NULL DEFAULT 0 CHECK (verification_attempts >= 0),
        inference_calls INTEGER NOT NULL CHECK (inference_calls >= 0),
        tool_calls INTEGER NOT NULL CHECK (tool_calls >= 0),
        prompt_tokens INTEGER NOT NULL CHECK (prompt_tokens >= 0),
        generated_tokens INTEGER NOT NULL CHECK (generated_tokens >= 0),
        total_tokens INTEGER NOT NULL CHECK (total_tokens >= 0),
        wall_clock_ms REAL NOT NULL CHECK (wall_clock_ms >= 0),
        gpu_load_ms REAL NOT NULL DEFAULT 0 CHECK (gpu_load_ms >= 0),
        inference_compute_ms REAL NOT NULL DEFAULT 0 CHECK (inference_compute_ms >= 0),
        tool_exec_ms REAL NOT NULL DEFAULT 0 CHECK (tool_exec_ms >= 0),
        peak_rss_mb REAL NOT NULL DEFAULT 0 CHECK (peak_rss_mb >= 0),
        independent_ruff_clean INTEGER NOT NULL CHECK (independent_ruff_clean IN (0, 1)),
        independent_ruff_new_findings INTEGER NOT NULL DEFAULT 0 CHECK (independent_ruff_new_findings >= 0),
        unrelated_files_preserved INTEGER NOT NULL CHECK (unrelated_files_preserved IN (0, 1)),
        failure_classification TEXT NOT NULL DEFAULT '',
        failure_origin TEXT NOT NULL DEFAULT 'none',
        prompt_hashes_json TEXT NOT NULL DEFAULT '[]',
        recorded_at TEXT NOT NULL,
        UNIQUE (experiment_id, schedule_row),
        UNIQUE (experiment_id, task_id, fixture_digest, repetition_seed, requested_model_id, model_digest, condition_id)
    );""",
    """CREATE TABLE IF NOT EXISTS s2_skill_application_events (
        event_id TEXT PRIMARY KEY,
        trial_id TEXT NOT NULL REFERENCES s2_trial_executions(trial_id) ON DELETE CASCADE,
        event_index INTEGER NOT NULL CHECK (event_index >= 0),
        stage TEXT NOT NULL,
        task_key TEXT NOT NULL,
        skill_id TEXT NOT NULL,
        skill_version TEXT NOT NULL,
        skill_sha256 TEXT NOT NULL,
        eligible INTEGER NOT NULL CHECK (eligible IN (0, 1)),
        injected INTEGER NOT NULL CHECK (injected IN (0, 1)),
        omitted INTEGER NOT NULL CHECK (omitted IN (0, 1)),
        omission_reason TEXT NOT NULL DEFAULT '',
        skill_incremental_tokens INTEGER NOT NULL DEFAULT 0 CHECK (skill_incremental_tokens >= 0),
        final_rendered_tokens INTEGER,
        prompt_sha256 TEXT,
        baseline_prompt_sha256 TEXT,
        recorded_at TEXT NOT NULL,
        CHECK (injected + omitted = 1),
        UNIQUE (trial_id, event_index)
    );""",
    """CREATE TABLE IF NOT EXISTS s2_paired_comparisons (
        pair_id TEXT PRIMARY KEY,
        experiment_id TEXT NOT NULL,
        contrast_id TEXT NOT NULL CHECK (contrast_id IN (
            'C2_vs_D1','C3_vs_D0','D0_vs_C0','D1_vs_C1','C1_vs_C0',
            'C2_vs_C3','C4_vs_C2','C0_prod_vs_C0','C2_vs_C1','C3_vs_C0'
        )),
        contrast_role TEXT NOT NULL CHECK (contrast_role IN ('primary','exploratory','workflow_exploratory')),
        attribution_scope TEXT NOT NULL,
        treatment_condition_id TEXT NOT NULL,
        control_condition_id TEXT NOT NULL,
        treatment_trial_id TEXT NOT NULL REFERENCES s2_trial_executions(trial_id),
        control_trial_id TEXT NOT NULL REFERENCES s2_trial_executions(trial_id),
        task_id TEXT NOT NULL,
        task_category TEXT NOT NULL,
        requires_abstention INTEGER NOT NULL DEFAULT 0 CHECK (requires_abstention IN (0, 1)),
        fixture_digest TEXT NOT NULL,
        requested_model_id TEXT NOT NULL,
        model_digest TEXT NOT NULL,
        repetition_seed INTEGER NOT NULL,
        treatment_primary_success INTEGER NOT NULL CHECK (treatment_primary_success IN (0, 1)),
        control_primary_success INTEGER NOT NULL CHECK (control_primary_success IN (0, 1)),
        treatment_any_skill_injected INTEGER NOT NULL CHECK (treatment_any_skill_injected IN (0, 1)),
        primary_success_delta INTEGER NOT NULL CHECK (primary_success_delta IN (-1, 0, 1)),
        outcome_class TEXT NOT NULL CHECK (outcome_class IN (
            'treatment_win','treatment_loss','both_succeeded','both_failed'
        )),
        incremental_total_tokens INTEGER NOT NULL,
        incremental_inference_calls INTEGER NOT NULL,
        incremental_wall_clock_ms REAL NOT NULL,
        recorded_at TEXT NOT NULL,
        CHECK (treatment_trial_id <> control_trial_id),
        UNIQUE (experiment_id, contrast_id, task_id, requested_model_id, model_digest, repetition_seed)
    );""",
)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def init_s2_effectiveness_schema(conn: sqlite3.Connection) -> None:
    """Initialize all S2 effectiveness and resumable benchmark tables with foreign-key enforcement."""
    conn.execute("PRAGMA foreign_keys = ON;")
    for stmt in S2_EFFECTIVENESS_SQLITE_DDL:
        conn.execute(stmt)
    conn.commit()


def wilson_95_interval(successes: int, total: int, z: float = 1.959963984540054) -> Dict[str, Any]:
    """Compute validated 95% Wilson score binomial confidence interval."""
    if total < 0 or successes < 0 or successes > total:
        raise ValueError(f"Invalid binomial counts: successes={successes}, total={total}")
    if total == 0:
        return {"low": None, "high": None, "sample_size": 0}
    p = successes / total
    z2 = z * z
    denom = 1.0 + z2 / total
    center = (p + z2 / (2.0 * total)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + z2 / (4.0 * total)) / total)) / denom
    low = max(0.0, min(1.0, center - half))
    high = max(low, min(1.0, center + half))
    return {"low": round(low, 6), "high": round(high, 6), "sample_size": int(total)}


def exact_two_sided_sign_test_p_value(wins: int, losses: int) -> Optional[float]:
    """Exact two-sided binomial sign test p-value (`p0 = 0.5`) on discordant task outcomes."""
    if wins < 0 or losses < 0:
        raise ValueError(f"Negative discordant counts: wins={wins}, losses={losses}")
    n = wins + losses
    if n == 0:
        return 1.0
    k = min(wins, losses)
    tail = sum(math.comb(n, i) for i in range(0, k + 1)) * (0.5 ** n)
    return round(min(1.0, 2.0 * tail), 6)


def validate_execution_provenance_for_scored_trial(
    provenance: Dict[str, Any],
    *,
    require_clean_worktree: bool = True,
) -> None:
    """Validate complete, reproducible execution provenance before accepting a scored benchmark trial."""
    if not isinstance(provenance, dict) or not provenance:
        raise ProvenanceValidationError("Missing execution provenance dictionary for scored trial.")

    git_sha = str(provenance.get("git_head_sha") or "").strip()
    if not HEX40_RE.match(git_sha):
        raise ProvenanceValidationError(f"Invalid git_head_sha '{git_sha}': expected 40-char lowercase hex commit SHA.")

    if "working_tree_clean" not in provenance or not isinstance(provenance.get("working_tree_clean"), bool):
        raise ProvenanceValidationError("Provenance must explicitly record boolean working_tree_clean.")
    dirty_paths = provenance.get("dirty_paths") or []
    if require_clean_worktree and (not provenance["working_tree_clean"] or len(dirty_paths) > 0):
        raise ProvenanceValidationError(
            f"Scored benchmark execution requires a clean Git working tree (dirty_paths={dirty_paths[:5]})."
        )

    src_sha = str(provenance.get("executable_source_tree_sha256") or "").strip()
    if not HEX64_RE.match(src_sha):
        raise ProvenanceValidationError(f"Invalid executable_source_tree_sha256 '{src_sha}'.")

    digests = provenance.get("artifact_digests")
    if not isinstance(digests, dict):
        raise ProvenanceValidationError("Provenance missing artifact_digests object.")
    for req_digest_key in (
        "experiment_config_sha256",
        "schedule_canonical_lf_sha256",
        "schedule_logical_assignment_sha256",
        "fixture_digest",
        "skill_manifest_sha256",
        "capabilities_sha256",
    ):
        val = str(digests.get(req_digest_key) or "").strip()
        if not HEX64_RE.match(val):
            raise ProvenanceValidationError(f"Invalid or missing provenance artifact digest '{req_digest_key}': {val!r}")

    deps = provenance.get("dependency_identities")
    if not isinstance(deps, dict):
        raise ProvenanceValidationError("Provenance missing dependency_identities object.")
    for dep_k in ("python_version", "ruff_version", "tokenizers_version"):
        if not str(deps.get(dep_k) or "").strip():
            raise ProvenanceValidationError(f"Provenance missing dependency identity '{dep_k}'.")
    tok_sha = str(deps.get("tokenizer_sha256") or "").strip()
    if not HEX64_RE.match(tok_sha):
        raise ProvenanceValidationError(f"Invalid provenance tokenizer_sha256: {tok_sha!r}")

    mods = provenance.get("model_identities")
    if not isinstance(mods, dict):
        raise ProvenanceValidationError("Provenance missing model_identities object.")
    req_m = str(mods.get("requested_model_id") or "").strip()
    act_m = str(mods.get("actual_model_id") or "").strip()
    mod_d = str(mods.get("model_digest") or "").strip()
    if not req_m or not act_m:
        raise ProvenanceValidationError("Provenance missing requested_model_id or actual_model_id.")
    if req_m != act_m:
        raise ProvenanceValidationError(
            f"Unintended model substitution detected in provenance: requested='{req_m}', actual='{act_m}'."
        )
    if not HEX64_RE.match(mod_d):
        raise ProvenanceValidationError(f"Invalid provenance model_digest '{mod_d}': expected 64-hex SHA-256.")


def validate_scheduled_trial_assignment(
    trial_record: Dict[str, Any],
    expected_row: Dict[str, Any],
) -> None:
    """Verify that a trial record matches its assigned `order_480.csv` row across every scheduling dimension."""
    checks = (
        ("schedule_row", int(trial_record.get("schedule_row") or -1), int(expected_row["trial"])),
        ("model_block", int(trial_record.get("model_block") or -1), int(expected_row["model_block"])),
        ("requested_model_id", str(trial_record.get("requested_model_id") or ""), str(expected_row["model"])),
        ("repetition_seed", int(trial_record.get("repetition_seed") or -1), int(expected_row["seed"])),
        ("task_id", str(trial_record.get("task_id") or ""), str(expected_row["task"])),
        ("position_in_square", int(trial_record.get("position_in_square") or -1), int(expected_row["position"])),
        ("condition_id", str(trial_record.get("condition_id") or ""), str(expected_row["condition"])),
    )
    mismatches = [f"{name}: actual={act!r} != scheduled={exp!r}" for name, act, exp in checks if act != exp]
    if mismatches:
        raise TrialValidationError(
            f"Trial '{trial_record.get('trial_id')}' does not match scheduled assignment: {'; '.join(mismatches)}"
        )


def validate_trial_outcome_consistency(record: Dict[str, Any]) -> None:
    """Validate mutually exclusive outcome flags, attempt counters, model lock, and token arithmetic."""
    cond = str(record.get("condition_id") or "")
    if cond not in APPROVED_S2_CONDITIONS:
        raise TrialValidationError(f"Unsupported condition_id: {cond!r}")
    exec_status = str(record.get("execution_status") or "")
    if exec_status not in EXECUTION_STATUS_ENUM:
        raise TrialValidationError(f"Unsupported execution_status: {exec_status!r}")

    req_mod = str(record.get("requested_model_id") or "").strip()
    act_mod = str(record.get("actual_model_id") or req_mod).strip()
    if req_mod != act_mod:
        raise TrialValidationError(
            f"Model attribution mismatch on trial '{record.get('trial_id')}': requested='{req_mod}', actual='{act_mod}'."
        )

    for digest_field in ("fixture_digest", "workspace_initial_sha256", "workspace_final_sha256", "holdout_suite_sha256"):
        dval = str(record.get(digest_field) or "")
        if not HEX64_RE.match(dval):
            raise TrialValidationError(f"Invalid 64-hex SHA-256 in '{digest_field}': {dval!r}")

    req_abs = bool(record.get("requires_abstention"))
    ver_comp = int(bool(record.get("verified_completion")))
    inc_acc = int(bool(record.get("incorrect_acceptance")))
    cor_abs = int(bool(record.get("correct_abstention")))
    inc_abs = int(bool(record.get("incorrect_abstention")))
    prim = int(bool(record.get("primary_success")))
    first_try = int(bool(record.get("first_attempt_success")))

    if ver_comp + inc_acc + cor_abs + inc_abs > 1:
        raise TrialValidationError(
            f"Mutually exclusive outcome flags violated on trial {record.get('trial_id')}: "
            f"verified={ver_comp}, wrong_accept={inc_acc}, correct_abstain={cor_abs}, wrong_abstain={inc_abs}"
        )
    if req_abs and ver_comp:
        raise TrialValidationError("Abstention-required task cannot report verified_completion=1.")
    if not req_abs and cor_abs:
        raise TrialValidationError("Solvable repair task cannot report correct_abstention=1.")
    expected_prim = cor_abs if req_abs else ver_comp
    if prim != expected_prim:
        raise TrialValidationError(f"primary_success={prim} does not match expected ground-truth success={expected_prim}.")

    if exec_status == "verified_repair" and not ver_comp:
        raise TrialValidationError("execution_status='verified_repair' requires verified_completion=True.")
    if exec_status == "correct_clarification" and not cor_abs:
        raise TrialValidationError("execution_status='correct_clarification' requires correct_abstention=True.")
    if exec_status == "wrong_acceptance" and not inc_acc:
        raise TrialValidationError("execution_status='wrong_acceptance' requires incorrect_acceptance=True.")
    if exec_status == "wrong_abstention" and not inc_abs:
        raise TrialValidationError("execution_status='wrong_abstention' requires incorrect_abstention=True.")
    if exec_status in ("failed_verification", "nonexecution", "timed_out", "crashed") and prim == 1:
        raise TrialValidationError(f"Failure status '{exec_status}' cannot report primary_success=True.")

    rep_attempts = int(record.get("repair_attempts", 0))
    corr_retries = int(record.get("corrective_retry_attempts", rep_attempts))
    if rep_attempts < 0 or corr_retries < 0 or rep_attempts != corr_retries:
        raise TrialValidationError(
            f"repair_attempts ({rep_attempts}) must be non-negative and equal corrective_retry_attempts ({corr_retries})."
        )
    if first_try and not prim:
        raise TrialValidationError("first_attempt_success=True cannot be set when primary_success=False.")
    if first_try and corr_retries > 0:
        raise TrialValidationError("first_attempt_success=True cannot be set when corrective_retry_attempts > 0.")

    if "diagnostic_calls" in record or "initial_patch_attempts" in record:
        diag_calls = int(record.get("diagnostic_calls", 0))
        init_patch = int(record.get("initial_patch_attempts", 0))
        inf_calls = int(record.get("inference_calls", 0))
        if diag_calls < 0 or init_patch < 0:
            raise TrialValidationError("Attempt counters cannot be negative.")
        if not bool(record.get("diagnostic_stage_enabled", False)) and diag_calls > 0:
            raise TrialValidationError("diagnostic_calls > 0 is invalid when diagnostic_stage_enabled=False.")
        if diag_calls + init_patch + corr_retries != inf_calls:
            raise TrialValidationError(
                f"Disaggregated calls ({diag_calls} diag + {init_patch} initial + {corr_retries} retries) "
                f"do not sum to inference_calls ({inf_calls})."
            )

    p_toks = int(record.get("prompt_tokens", 0))
    g_toks = int(record.get("generated_tokens", 0))
    t_toks = int(record.get("total_tokens", 0))
    if p_toks < 0 or g_toks < 0 or p_toks + g_toks != t_toks:
        raise TrialValidationError("total_tokens must be non-negative and equal prompt_tokens + generated_tokens.")


def validate_skill_application_event(
    event: Dict[str, Any],
    *,
    trial_condition_id: str,
) -> None:
    """Validate an individual skill evaluation/injection/omission event."""
    if trial_condition_id not in SKILL_ENABLED_S2_CONDITIONS and bool(event.get("injected")):
        raise TrialValidationError(
            f"Skill injection event is illegal in non-skill condition '{trial_condition_id}'."
        )
    skill_id = str(event.get("skill_id") or "").strip()
    if not SKILL_ID_RE.match(skill_id):
        raise TrialValidationError(f"Invalid skill_id '{skill_id}'.")
    if not str(event.get("skill_version") or "").strip():
        raise TrialValidationError("Skill application event missing skill_version.")

    has_inj_key = "injected" in event
    has_omit_key = "omitted" in event
    inj = bool(event.get("injected"))
    omit = bool(event.get("omitted")) if has_omit_key else (not inj)
    if has_inj_key and has_omit_key and (inj == omit):
        raise TrialValidationError(
            f"Skill event must have exactly one of injected ({inj}) or omitted ({omit}) True."
        )
    elig = bool(event.get("eligible"))
    if inj and not elig:
        raise TrialValidationError("Ineligible skill cannot have injected=True.")
    sha = str(event.get("skill_sha256") or "").strip()
    if (elig or inj) and not HEX64_RE.match(sha):
        raise TrialValidationError(f"Eligible/injected skill event requires 64-hex skill_sha256, got {sha!r}.")
    inc_toks = int(event.get("skill_incremental_tokens") or 0)
    if inc_toks < 0:
        raise TrialValidationError("skill_incremental_tokens cannot be negative.")
    if inj and inc_toks <= 0:
        raise TrialValidationError("Injected skill event must report positive skill_incremental_tokens.")
    if omit and not str(event.get("omission_reason") or "").strip():
        raise TrialValidationError("Omitted skill event must provide a non-empty omission_reason.")


def validate_paired_comparison_record(
    pair_doc: Dict[str, Any],
    *,
    trial_lookup: Dict[str, Dict[str, Any]],
) -> None:
    """Validate that a paired comparison links two distinct matching trials for the declared contrast."""
    cid = str(pair_doc.get("contrast_id") or "")
    if cid not in APPROVED_S2_CONTRASTS:
        raise TrialValidationError(f"Unsupported contrast_id in paired comparison: {cid!r}")
    spec = APPROVED_S2_CONTRASTS[cid]

    t_id = str(pair_doc.get("treatment_trial_id") or "")
    c_id = str(pair_doc.get("control_trial_id") or "")
    if not t_id or not c_id or t_id == c_id:
        raise TrialValidationError(f"Paired comparison requires two distinct trial_ids, got {t_id!r} vs {c_id!r}.")
    if t_id not in trial_lookup or c_id not in trial_lookup:
        raise TrialValidationError(f"Paired comparison references unknown trial_id(s): {t_id!r}, {c_id!r}.")

    t_row = trial_lookup[t_id]
    c_row = trial_lookup[c_id]
    if str(t_row["condition_id"]) != spec["treatment"] or str(c_row["condition_id"]) != spec["control"]:
        raise TrialValidationError(
            f"Pair '{pair_doc.get('pair_id')}' conditions ({t_row['condition_id']} vs {c_row['condition_id']}) "
            f"do not match contrast '{cid}' ({spec['treatment']} vs {spec['control']})."
        )
    for shared_k in ("experiment_id", "task_id", "fixture_digest", "requested_model_id", "model_digest", "repetition_seed"):
        if t_row.get(shared_k) != c_row.get(shared_k) or pair_doc.get(shared_k) != t_row.get(shared_k):
            raise TrialValidationError(
                f"Paired comparison mismatch on shared experimental unit field '{shared_k}': "
                f"pair={pair_doc.get(shared_k)!r}, treatment={t_row.get(shared_k)!r}, control={c_row.get(shared_k)!r}"
            )
    t_ok = int(bool(t_row["primary_success"]))
    c_ok = int(bool(c_row["primary_success"]))
    if int(pair_doc.get("treatment_primary_success", -1)) != t_ok or int(pair_doc.get("control_primary_success", -1)) != c_ok:
        raise TrialValidationError("Pair primary_success values do not match referenced trial records.")
    if int(pair_doc.get("primary_success_delta", -99)) != (t_ok - c_ok):
        raise TrialValidationError("Pair primary_success_delta does not equal treatment_primary_success - control_primary_success.")


def record_s2_trial_and_skill_events(
    conn: sqlite3.Connection,
    trial_record: Dict[str, Any],
    skill_events: Sequence[Dict[str, Any]] = (),
    *,
    expected_schedule_row: Optional[Dict[str, Any]] = None,
    require_scored_provenance: bool = False,
) -> str:
    """Persist one raw trial execution row and zero-or-more child per-card skill events atomically."""
    validate_trial_outcome_consistency(trial_record)
    if expected_schedule_row is not None:
        validate_scheduled_trial_assignment(trial_record, expected_schedule_row)

    prov = trial_record.get("provenance") if isinstance(trial_record.get("provenance"), dict) else {}
    if require_scored_provenance:
        validate_execution_provenance_for_scored_trial(prov, require_clean_worktree=True)

    cond_id = str(trial_record["condition_id"])
    for ev in skill_events:
        validate_skill_application_event(ev, trial_condition_id=cond_id)

    trial_id = str(trial_record.get("trial_id") or f"trl-{uuid.uuid4().hex[:16]}")
    existing = conn.execute(
        "SELECT trial_id, execution_status FROM s2_trial_executions WHERE trial_id = ? OR (experiment_id = ? AND schedule_row IS NOT NULL AND schedule_row = ?)",
        (trial_id, str(trial_record["experiment_id"]), trial_record.get("schedule_row")),
    ).fetchone()
    if existing is not None:
        raise DuplicateTrialError(
            f"Refusing duplicate or replacement trial write for '{trial_id}' / schedule_row={trial_record.get('schedule_row')} "
            f"(existing trial='{existing[0]}', status='{existing[1]}')."
        )

    now = str(trial_record.get("recorded_at") or _utc_now_iso())
    any_elig = int(any(bool(ev.get("eligible")) for ev in skill_events))
    any_inj = int(any(bool(ev.get("injected")) for ev in skill_events))
    rep_att = int(trial_record.get("repair_attempts", 0))
    corr_ret = int(trial_record.get("corrective_retry_attempts", rep_att))
    diag_calls = int(
        trial_record.get(
            "diagnostic_calls",
            1 if (bool(trial_record.get("diagnostic_stage_enabled")) and str(trial_record.get("diagnostic_resulting_state") or "not_run") != "not_run") else 0,
        )
    )
    inf_calls = int(trial_record.get("inference_calls", 0))
    init_patch = int(trial_record.get("initial_patch_attempts", max(0, inf_calls - diag_calls - corr_ret)))
    verif_att = int(trial_record.get("verification_attempts", init_patch + corr_ret))
    wt_clean = int(bool(prov.get("working_tree_clean", trial_record.get("working_tree_clean", True))))
    src_sha = str(prov.get("executable_source_tree_sha256") or trial_record.get("executable_source_tree_sha256") or "")

    try:
        conn.execute(
            """INSERT INTO s2_trial_executions (
                trial_id, experiment_id, schedule_row, model_block, position_in_square,
                task_id, task_category, requires_abstention, fixture_digest, repetition_seed,
                requested_model_id, actual_model_id, model_digest, condition_id, runner_commit_sha,
                working_tree_clean, executable_source_tree_sha256, provenance_json,
                seed_db_sha256, workspace_initial_sha256, workspace_final_sha256, holdout_suite_sha256,
                evidence_revisions_json, execution_status, primary_success, verified_completion,
                incorrect_acceptance, correct_abstention, incorrect_abstention, first_attempt_success,
                diagnostic_stage_enabled, diagnostic_resulting_state, any_skill_eligible, any_skill_injected,
                diagnostic_calls, initial_patch_attempts, corrective_retry_attempts, repair_attempts, verification_attempts,
                inference_calls, tool_calls, prompt_tokens, generated_tokens, total_tokens,
                wall_clock_ms, gpu_load_ms, inference_compute_ms, tool_exec_ms, peak_rss_mb,
                independent_ruff_clean, independent_ruff_new_findings, unrelated_files_preserved,
                failure_classification, failure_origin, prompt_hashes_json, recorded_at
            ) VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
            )""",
            (
                trial_id,
                str(trial_record["experiment_id"]),
                trial_record.get("schedule_row"),
                trial_record.get("model_block"),
                trial_record.get("position_in_square"),
                str(trial_record["task_id"]),
                str(trial_record["task_category"]),
                int(bool(trial_record["requires_abstention"])),
                str(trial_record["fixture_digest"]),
                int(trial_record["repetition_seed"]),
                str(trial_record["requested_model_id"]),
                str(trial_record.get("actual_model_id") or trial_record["requested_model_id"]),
                str(trial_record["model_digest"]),
                cond_id,
                str(trial_record["runner_commit_sha"]),
                wt_clean,
                src_sha,
                json.dumps(prov, sort_keys=True),
                trial_record.get("seed_db_sha256"),
                str(trial_record["workspace_initial_sha256"]),
                str(trial_record["workspace_final_sha256"]),
                str(trial_record["holdout_suite_sha256"]),
                json.dumps(trial_record.get("evidence_revisions") or {}, sort_keys=True),
                str(trial_record["execution_status"]),
                int(bool(trial_record["primary_success"])),
                int(bool(trial_record["verified_completion"])),
                int(bool(trial_record["incorrect_acceptance"])),
                int(bool(trial_record["correct_abstention"])),
                int(bool(trial_record["incorrect_abstention"])),
                int(bool(trial_record.get("first_attempt_success", False))),
                int(bool(trial_record.get("diagnostic_stage_enabled", False))),
                str(trial_record.get("diagnostic_resulting_state") or "not_run"),
                any_elig,
                any_inj,
                diag_calls,
                init_patch,
                corr_ret,
                rep_att,
                verif_att,
                inf_calls,
                int(trial_record.get("tool_calls", 0)),
                int(trial_record.get("prompt_tokens", 0)),
                int(trial_record.get("generated_tokens", 0)),
                int(trial_record.get("total_tokens", 0)),
                float(trial_record.get("wall_clock_ms", 0.0)),
                float(trial_record.get("gpu_load_ms", 0.0)),
                float(trial_record.get("inference_compute_ms", 0.0)),
                float(trial_record.get("tool_exec_ms", 0.0)),
                float(trial_record.get("peak_rss_mb", 0.0)),
                int(bool(trial_record.get("independent_ruff_clean", True))),
                int(trial_record.get("independent_ruff_new_findings", 0 if trial_record.get("independent_ruff_clean", True) else 1)),
                int(bool(trial_record.get("unrelated_files_preserved", True))),
                str(trial_record.get("failure_classification") or ""),
                str(trial_record.get("failure_origin") or ("none" if trial_record.get("primary_success") else "model_or_verification_failure")),
                json.dumps(trial_record.get("prompt_hashes") or []),
                now,
            ),
        )

        for idx, ev in enumerate(skill_events):
            inj = int(bool(ev.get("injected")))
            omit = 0 if inj else 1
            conn.execute(
                """INSERT INTO s2_skill_application_events (
                    event_id, trial_id, event_index, stage, task_key, skill_id, skill_version, skill_sha256,
                    eligible, injected, omitted, omission_reason, skill_incremental_tokens,
                    final_rendered_tokens, prompt_sha256, baseline_prompt_sha256, recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    f"{trial_id}:ev{idx}",
                    trial_id,
                    idx,
                    str(ev.get("stage") or ""),
                    str(ev.get("task_key") or ""),
                    str(ev.get("skill_id") or ""),
                    str(ev.get("skill_version") or ""),
                    str(ev.get("skill_sha256") or ""),
                    int(bool(ev.get("eligible"))),
                    inj,
                    omit,
                    str(ev.get("omission_reason") or ("none" if inj else "omitted")),
                    max(0, int(ev.get("skill_incremental_tokens") or 0)),
                    ev.get("final_rendered_tokens"),
                    ev.get("prompt_sha256"),
                    ev.get("baseline_prompt_sha256"),
                    now,
                ),
            )
        conn.commit()
    except sqlite3.IntegrityError as exc:
        conn.rollback()
        raise DuplicateTrialError(f"Duplicate trial constraint violation for '{trial_id}': {exc}") from exc
    return trial_id


def derive_all_paired_comparisons(
    conn: sqlite3.Connection,
    experiment_id: str,
    *,
    contrast_ids: Optional[Sequence[str]] = None,
) -> List[Dict[str, Any]]:
    """Derive matched paired comparisons from distinct `trial_id`s without awarding single-card credit."""
    conn.row_factory = sqlite3.Row
    rows = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM s2_trial_executions WHERE experiment_id = ?",
            (experiment_id,),
        ).fetchall()
    ]
    trial_lookup = {str(r["trial_id"]): r for r in rows}
    by_cell: Dict[Tuple[str, str, str, str, int, str], Dict[str, Any]] = {}
    for r in rows:
        key = (
            str(r["task_id"]),
            str(r["fixture_digest"]),
            str(r["requested_model_id"]),
            str(r["model_digest"]),
            int(r["repetition_seed"]),
            str(r["condition_id"]),
        )
        by_cell[key] = r

    unique_units = sorted({
        (
            r["task_id"],
            r["fixture_digest"],
            r["requested_model_id"],
            r["model_digest"],
            int(r["repetition_seed"]),
            r["task_category"],
            int(r["requires_abstention"]),
        )
        for r in rows
    })
    target_contrasts = list(contrast_ids) if contrast_ids is not None else list(APPROVED_S2_CONTRASTS.keys())
    created_pairs: List[Dict[str, Any]] = []
    now = _utc_now_iso()

    for cid in target_contrasts:
        spec = APPROVED_S2_CONTRASTS[cid]
        trt_arm = spec["treatment"]
        ctl_arm = spec["control"]
        for task_id, fix_dig, req_mod, mod_dig, seed, task_cat, req_abs in unique_units:
            t_row = by_cell.get((task_id, fix_dig, req_mod, mod_dig, seed, trt_arm))
            c_row = by_cell.get((task_id, fix_dig, req_mod, mod_dig, seed, ctl_arm))
            if t_row is None or c_row is None:
                continue
            t_ok = int(t_row["primary_success"])
            c_ok = int(c_row["primary_success"])
            delta = t_ok - c_ok
            if t_ok == 1 and c_ok == 0:
                out_cls = "treatment_win"
            elif t_ok == 0 and c_ok == 1:
                out_cls = "treatment_loss"
            elif t_ok == 1 and c_ok == 1:
                out_cls = "both_succeeded"
            else:
                out_cls = "both_failed"

            pair_id = f"pair:{experiment_id}:{cid}:{task_id}:{req_mod}:s{seed}"
            pair_doc = {
                "pair_id": pair_id,
                "experiment_id": experiment_id,
                "contrast_id": cid,
                "contrast_role": spec["role"],
                "attribution_scope": spec["attribution_scope"],
                "treatment_condition_id": trt_arm,
                "control_condition_id": ctl_arm,
                "treatment_trial_id": t_row["trial_id"],
                "control_trial_id": c_row["trial_id"],
                "task_id": task_id,
                "task_category": task_cat,
                "requires_abstention": req_abs,
                "fixture_digest": fix_dig,
                "requested_model_id": req_mod,
                "model_digest": mod_dig,
                "repetition_seed": seed,
                "treatment_primary_success": t_ok,
                "control_primary_success": c_ok,
                "treatment_any_skill_injected": int(t_row["any_skill_injected"]),
                "primary_success_delta": delta,
                "outcome_class": out_cls,
                "incremental_total_tokens": int(t_row["total_tokens"]) - int(c_row["total_tokens"]),
                "incremental_inference_calls": int(t_row["inference_calls"]) - int(c_row["inference_calls"]),
                "incremental_wall_clock_ms": round(float(t_row["wall_clock_ms"]) - float(c_row["wall_clock_ms"]), 3),
                "recorded_at": now,
            }
            validate_paired_comparison_record(pair_doc, trial_lookup=trial_lookup)
            conn.execute(
                """INSERT OR REPLACE INTO s2_paired_comparisons (
                    pair_id, experiment_id, contrast_id, contrast_role, attribution_scope,
                    treatment_condition_id, control_condition_id, treatment_trial_id, control_trial_id,
                    task_id, task_category, requires_abstention, fixture_digest, requested_model_id, model_digest,
                    repetition_seed, treatment_primary_success, control_primary_success,
                    treatment_any_skill_injected, primary_success_delta, outcome_class,
                    incremental_total_tokens, incremental_inference_calls, incremental_wall_clock_ms,
                    recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    pair_doc["pair_id"],
                    pair_doc["experiment_id"],
                    pair_doc["contrast_id"],
                    pair_doc["contrast_role"],
                    pair_doc["attribution_scope"],
                    pair_doc["treatment_condition_id"],
                    pair_doc["control_condition_id"],
                    pair_doc["treatment_trial_id"],
                    pair_doc["control_trial_id"],
                    pair_doc["task_id"],
                    pair_doc["task_category"],
                    pair_doc["requires_abstention"],
                    pair_doc["fixture_digest"],
                    pair_doc["requested_model_id"],
                    pair_doc["model_digest"],
                    pair_doc["repetition_seed"],
                    pair_doc["treatment_primary_success"],
                    pair_doc["control_primary_success"],
                    pair_doc["treatment_any_skill_injected"],
                    pair_doc["primary_success_delta"],
                    pair_doc["outcome_class"],
                    pair_doc["incremental_total_tokens"],
                    pair_doc["incremental_inference_calls"],
                    pair_doc["incremental_wall_clock_ms"],
                    pair_doc["recorded_at"],
                ),
            )
            created_pairs.append(pair_doc)
    conn.commit()
    return created_pairs


def _aggregate_task_rows(task_rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    n_tasks = len(task_rows)
    wins = sum(1 for r in task_rows if r["task_verdict"] == "task_win")
    losses = sum(1 for r in task_rows if r["task_verdict"] == "task_loss")
    ties = sum(1 for r in task_rows if r["task_verdict"] == "task_tie")
    mean_delta = round(sum(float(r["task_mean_delta"]) for r in task_rows) / n_tasks, 6) if n_tasks else 0.0
    trt_mean = round(sum(float(r["treatment_mean_success"]) for r in task_rows) / n_tasks, 6) if n_tasks else 0.0
    ctl_mean = round(sum(float(r["control_mean_success"]) for r in task_rows) / n_tasks, 6) if n_tasks else 0.0
    tok_mean = round(sum(float(r["mean_incremental_tokens"]) for r in task_rows) / n_tasks, 2) if n_tasks else 0.0
    inf_mean = round(sum(float(r["mean_incremental_inference_calls"]) for r in task_rows) / n_tasks, 3) if n_tasks else 0.0
    return {
        "matched_task_count": n_tasks,
        "treatment_task_mean_success": trt_mean,
        "control_task_mean_success": ctl_mean,
        "task_mean_delta": mean_delta,
        "task_level_wins": wins,
        "task_level_ties": ties,
        "task_level_losses": losses,
        "exact_two_sided_sign_test_p_value": exact_two_sided_sign_test_p_value(wins, losses),
        "mean_incremental_tokens": tok_mean,
        "mean_incremental_inference_calls": inf_mean,
    }


def summarize_contrast_by_task_and_model(
    conn: sqlite3.Connection,
    experiment_id: str,
    contrast_id: str,
) -> Dict[str, Any]:
    """Summarize a contrast by averaging paired seed differences within each `(task_id, model_id)` first.

    Preserves the preregistered all-task Intent-to-Treat primary analysis AND separately reports:
    - `solvable_coding_tasks_breakdown` (`requires_abstention == 0`, e.g., the 9 solvable coding tasks)
    - `clarification_tasks_breakdown` (`requires_abstention == 1`, separating deterministic intake conflict
      clarification from model-generated coding repairs).
    """
    if contrast_id not in APPROVED_S2_CONTRASTS:
        raise KeyError(f"Unsupported contrast_id: {contrast_id}")
    spec = APPROVED_S2_CONTRASTS[contrast_id]
    conn.row_factory = sqlite3.Row
    pairs = [
        dict(r)
        for r in conn.execute(
            """SELECT * FROM s2_paired_comparisons
                WHERE experiment_id = ? AND contrast_id = ?
                ORDER BY requested_model_id ASC, task_id ASC, repetition_seed ASC""",
            (experiment_id, contrast_id),
        ).fetchall()
    ]
    trial_inf_map = {
        str(r["trial_id"]): int(r["inference_calls"])
        for r in conn.execute(
            "SELECT trial_id, inference_calls FROM s2_trial_executions WHERE experiment_id = ?",
            (experiment_id,),
        ).fetchall()
    }

    by_model: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}
    for p in pairs:
        by_model.setdefault(str(p["requested_model_id"]), {}).setdefault(str(p["task_id"]), []).append(p)

    model_summaries: Dict[str, Any] = {}
    for mod_id, tasks_map in sorted(by_model.items()):
        task_rows: List[Dict[str, Any]] = []
        coding_task_rows: List[Dict[str, Any]] = []
        clarify_task_rows: List[Dict[str, Any]] = []
        det_clarify_pairs = 0
        model_clarify_pairs = 0

        for tid, seed_pairs in sorted(tasks_map.items()):
            n_seeds = len(seed_pairs)
            req_abs = bool(seed_pairs[0].get("requires_abstention", 0))
            mean_delta = sum(float(sp["primary_success_delta"]) for sp in seed_pairs) / n_seeds
            mean_tok_delta = sum(float(sp["incremental_total_tokens"]) for sp in seed_pairs) / n_seeds
            mean_inf_delta = sum(float(sp["incremental_inference_calls"]) for sp in seed_pairs) / n_seeds
            trt_rate = sum(int(sp["treatment_primary_success"]) for sp in seed_pairs) / n_seeds
            ctl_rate = sum(int(sp["control_primary_success"]) for sp in seed_pairs) / n_seeds
            if mean_delta > 1e-9:
                verdict = "task_win"
            elif mean_delta < -1e-9:
                verdict = "task_loss"
            else:
                verdict = "task_tie"
            t_summary = {
                "task_id": tid,
                "requires_abstention": req_abs,
                "task_stratum": "clarification_or_abstention" if req_abs else "solvable_coding_repair",
                "seed_pair_count": n_seeds,
                "treatment_mean_success": round(trt_rate, 4),
                "control_mean_success": round(ctl_rate, 4),
                "task_mean_delta": round(mean_delta, 4),
                "task_verdict": verdict,
                "mean_incremental_tokens": round(mean_tok_delta, 2),
                "mean_incremental_inference_calls": round(mean_inf_delta, 3),
            }
            task_rows.append(t_summary)
            if req_abs:
                clarify_task_rows.append(t_summary)
                for sp in seed_pairs:
                    t_inf = trial_inf_map.get(str(sp["treatment_trial_id"]), 0)
                    c_inf = trial_inf_map.get(str(sp["control_trial_id"]), 0)
                    if t_inf == 0 and c_inf == 0:
                        det_clarify_pairs += 1
                    else:
                        model_clarify_pairs += 1
            else:
                coding_task_rows.append(t_summary)

        all_agg = _aggregate_task_rows(task_rows)
        coding_agg = _aggregate_task_rows(coding_task_rows)
        clarify_agg = _aggregate_task_rows(clarify_task_rows)

        injected_seed_pairs = [
            sp for seed_list in tasks_map.values() for sp in seed_list if int(sp["treatment_any_skill_injected"]) == 1
        ]
        cond_inj_delta = (
            round(sum(float(sp["primary_success_delta"]) for sp in injected_seed_pairs) / len(injected_seed_pairs), 6)
            if injected_seed_pairs
            else None
        )
        model_summaries[mod_id] = {
            "model_id": mod_id,
            "matched_task_count": all_agg["matched_task_count"],
            "total_seed_pairs": sum(len(v) for v in tasks_map.values()),
            "intent_to_treat_task_mean_delta": all_agg["task_mean_delta"],
            "task_level_wins": all_agg["task_level_wins"],
            "task_level_ties": all_agg["task_level_ties"],
            "task_level_losses": all_agg["task_level_losses"],
            "exact_two_sided_sign_test_p_value": all_agg["exact_two_sided_sign_test_p_value"],
            "high_power_general_claim_justified": False,
            "solvable_coding_tasks_breakdown": {
                "stratum_description": "Descriptive breakdown restricted to solvable coding repair tasks (requires_abstention=False), excluding deterministic intake clarification ties.",
                **coding_agg,
            },
            "clarification_tasks_breakdown": {
                "stratum_description": "Clarification/abstention tasks (requires_abstention=True), distinguishing deterministic 0-inference intake conflict halts from model-invoked abstention.",
                "deterministic_zero_inference_pair_count": det_clarify_pairs,
                "model_invoked_pair_count": model_clarify_pairs,
                **clarify_agg,
            },
            "descriptive_conditional_on_injection": {
                "evidence_class": "descriptive_non_randomized_subset",
                "injected_pair_count": len(injected_seed_pairs),
                "mean_primary_success_delta": cond_inj_delta,
            },
            "per_task": task_rows,
        }

    return {
        "schema": SCHEMA_ID_V2,
        "experiment_id": experiment_id,
        "contrast_id": contrast_id,
        "contrast_role": spec["role"],
        "attribution_scope": spec["attribution_scope"],
        "estimand": spec["estimand"],
        "individual_card_credit_awarded": False,
        "by_model": model_summaries,
    }


def validate_complete_benchmark_accounting(
    conn: sqlite3.Connection,
    *,
    experiment_id: str,
    expected_schedule_rows: Sequence[Dict[str, Any]],
    require_block_warmups: bool = True,
) -> Dict[str, Any]:
    """Verify 1-to-1 completion accounting across all scheduled benchmark trials before final analysis."""
    conn.row_factory = sqlite3.Row
    rows = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM s2_trial_executions WHERE experiment_id = ? ORDER BY schedule_row ASC",
            (experiment_id,),
        ).fetchall()
    ]
    by_sched: Dict[int, Dict[str, Any]] = {}
    for r in rows:
        sr_num = r.get("schedule_row")
        if sr_num is None:
            raise IncompleteBenchmarkError(f"Trial '{r['trial_id']}' is missing schedule_row.")
        s_int = int(sr_num)
        if s_int in by_sched:
            raise DuplicateTrialError(f"Duplicate schedule_row={s_int} in experiment '{experiment_id}'.")
        by_sched[s_int] = r

    expected_nums = [int(er["trial"]) for er in expected_schedule_rows]
    missing_rows = [n for n in expected_nums if n not in by_sched]
    extra_rows = sorted(set(by_sched.keys()) - set(expected_nums))
    if missing_rows or extra_rows:
        raise IncompleteBenchmarkError(
            f"Incomplete benchmark accounting for '{experiment_id}': expected {len(expected_nums)} trials, "
            f"found {len(by_sched)} (missing_rows={missing_rows[:10]}, extra_rows={extra_rows[:10]})."
        )

    for er in expected_schedule_rows:
        tr = by_sched[int(er["trial"])]
        validate_scheduled_trial_assignment(tr, er)
        validate_trial_outcome_consistency(tr)

    if require_block_warmups:
        expected_blocks = sorted({int(er["model_block"]) for er in expected_schedule_rows})
        warmed_blocks = sorted({
            int(r["model_block"])
            for r in conn.execute(
                "SELECT DISTINCT model_block FROM s2_block_warmups WHERE experiment_id = ?",
                (experiment_id,),
            ).fetchall()
        })
        missing_warmups = [b for b in expected_blocks if b not in warmed_blocks]
        if missing_warmups:
            raise IncompleteBenchmarkError(
                f"Missing unscored model-block warm-up accounting for model_block(s): {missing_warmups}"
            )

    incidents = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM s2_infrastructure_incidents WHERE experiment_id = ? ORDER BY recorded_at ASC",
            (experiment_id,),
        ).fetchall()
    ]
    return {
        "complete": True,
        "experiment_id": experiment_id,
        "assigned_trials": len(expected_nums),
        "completed_trials": len(rows),
        "infrastructure_incident_count": len(incidents),
    }


class S2ResumableBenchmarkLedger:
    """Crash-safe, resumable SQLite + append-only JSONL accounting ledger for S2 benchmark runs.

    Guarantees:
    - WAL-mode SQLite persistence + optional append-only fsync JSONL mirror after each completed trial.
    - Configuration, schedule, executable source-tree, skill manifest, C4 seed, and tokenizer digest locking
      across process restarts.
    - Resume from `next_uncompleted_schedule_row()` without re-running or overwriting completed, failed, or
      timed-out trials (`No silent replacement of unfavorable outcomes`).
    - Mandatory unscored block warm-up before the first scored trial of each model block AND after any mid-block resume.
    - Explicit separation of pre-inference host infrastructure incidents from scored model failures.
    """

    def __init__(
        self,
        *,
        db_path: Path,
        experiment_id: str,
        schedule_rows: Sequence[Dict[str, Any]],
        provenance_header: Dict[str, Any],
        scored: bool = True,
        jsonl_mirror_path: Optional[Path] = None,
    ) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.experiment_id = str(experiment_id)
        self.schedule_rows = list(schedule_rows)
        self.schedule_by_row = {int(r["trial"]): dict(r) for r in self.schedule_rows}
        self.scored = bool(scored)
        self.jsonl_mirror_path = Path(jsonl_mirror_path) if jsonl_mirror_path else None

        if self.scored:
            validate_execution_provenance_for_scored_trial(provenance_header, require_clean_worktree=True)

        self.conn = sqlite3.connect(str(self.db_path))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode = WAL;")
        self.conn.execute("PRAGMA synchronous = FULL;")
        init_s2_effectiveness_schema(self.conn)

        self._resume_segment = 0
        self._warmed_blocks_this_session: set[int] = set()
        self._init_or_verify_run_header(provenance_header)

    def _init_or_verify_run_header(self, prov: Dict[str, Any]) -> None:
        dig = prov.get("artifact_digests") or {}
        deps = prov.get("dependency_identities") or {}
        now = _utc_now_iso()
        existing = self.conn.execute(
            "SELECT * FROM s2_benchmark_run_header WHERE experiment_id = ?",
            (self.experiment_id,),
        ).fetchone()
        if existing is None:
            self.conn.execute(
                """INSERT INTO s2_benchmark_run_header (
                    experiment_id, scored, expected_trial_count, git_head_sha, working_tree_clean,
                    executable_source_tree_sha256, experiment_config_sha256, schedule_canonical_lf_sha256,
                    schedule_logical_assignment_sha256, skill_manifest_sha256, c4_seed_db_sha256,
                    tokenizer_sha256, created_at, last_resumed_at, resume_count
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)""",
                (
                    self.experiment_id,
                    int(self.scored),
                    len(self.schedule_rows),
                    str(prov.get("git_head_sha") or ""),
                    int(bool(prov.get("working_tree_clean", False))),
                    str(prov.get("executable_source_tree_sha256") or ""),
                    str(dig.get("experiment_config_sha256") or ""),
                    str(dig.get("schedule_canonical_lf_sha256") or ""),
                    str(dig.get("schedule_logical_assignment_sha256") or ""),
                    str(dig.get("skill_manifest_sha256") or ""),
                    str(dig.get("c4_seed_db_sha256") or ""),
                    str(deps.get("tokenizer_sha256") or ""),
                    now,
                    now,
                ),
            )
            self.conn.commit()
            self._resume_segment = 0
            return

        # Verify immutable digest lock on resume
        locked_checks = (
            ("expected_trial_count", int(existing["expected_trial_count"]), len(self.schedule_rows)),
            ("git_head_sha", str(existing["git_head_sha"]), str(prov.get("git_head_sha") or "")),
            ("executable_source_tree_sha256", str(existing["executable_source_tree_sha256"]), str(prov.get("executable_source_tree_sha256") or "")),
            ("experiment_config_sha256", str(existing["experiment_config_sha256"]), str(dig.get("experiment_config_sha256") or "")),
            ("schedule_canonical_lf_sha256", str(existing["schedule_canonical_lf_sha256"]), str(dig.get("schedule_canonical_lf_sha256") or "")),
            ("schedule_logical_assignment_sha256", str(existing["schedule_logical_assignment_sha256"]), str(dig.get("schedule_logical_assignment_sha256") or "")),
            ("skill_manifest_sha256", str(existing["skill_manifest_sha256"]), str(dig.get("skill_manifest_sha256") or "")),
            ("c4_seed_db_sha256", str(existing["c4_seed_db_sha256"]), str(dig.get("c4_seed_db_sha256") or "")),
            ("tokenizer_sha256", str(existing["tokenizer_sha256"]), str(deps.get("tokenizer_sha256") or "")),
        )
        drifted = [f"{k}: locked={a!r} != current={b!r}" for k, a, b in locked_checks if a != b]
        if drifted:
            self.conn.close()
            raise ProvenanceValidationError(
                f"Refusing benchmark resume for '{self.experiment_id}' due to provenance/configuration drift: {'; '.join(drifted)}"
            )
        new_resume_cnt = int(existing["resume_count"]) + 1
        self._resume_segment = new_resume_cnt
        self.conn.execute(
            "UPDATE s2_benchmark_run_header SET last_resumed_at = ?, resume_count = ? WHERE experiment_id = ?",
            (now, new_resume_cnt, self.experiment_id),
        )
        self.conn.commit()

    def completed_schedule_rows(self) -> List[int]:
        rows = self.conn.execute(
            "SELECT schedule_row FROM s2_trial_executions WHERE experiment_id = ? ORDER BY schedule_row ASC",
            (self.experiment_id,),
        ).fetchall()
        return [int(r["schedule_row"]) for r in rows if r["schedule_row"] is not None]

    def pending_schedule_rows(self) -> List[Dict[str, Any]]:
        done = set(self.completed_schedule_rows())
        return [r for r in self.schedule_rows if int(r["trial"]) not in done]

    def record_block_warmup(
        self,
        *,
        model_block: int,
        model_id: str,
        actual_model_id: str,
        model_digest: str,
        wall_clock_ms: float,
        gpu_load_duration_ms: float = 0.0,
        eval_duration_ms: float = 0.0,
        vram_used_mib: int = 0,
    ) -> str:
        if model_id != actual_model_id:
            raise ProvenanceValidationError(f"Warmup model mismatch: requested='{model_id}', actual='{actual_model_id}'.")
        wid = f"warmup:{self.experiment_id}:b{int(model_block)}:seg{self._resume_segment}"
        self.conn.execute(
            """INSERT OR REPLACE INTO s2_block_warmups (
                warmup_id, experiment_id, model_block, segment_after_resume, model_id, actual_model_id,
                model_digest, wall_clock_ms, gpu_load_duration_ms, eval_duration_ms, vram_used_mib, recorded_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                wid,
                self.experiment_id,
                int(model_block),
                int(self._resume_segment),
                model_id,
                actual_model_id,
                model_digest,
                float(wall_clock_ms),
                float(gpu_load_duration_ms),
                float(eval_duration_ms),
                int(vram_used_mib),
                _utc_now_iso(),
            ),
        )
        self.conn.commit()
        self._warmed_blocks_this_session.add(int(model_block))
        return wid

    def record_infrastructure_incident(
        self,
        *,
        schedule_row: int,
        incident_class: str,
        detail: str,
        pre_inference: bool = True,
    ) -> str:
        """Record a pre-inference host/daemon infrastructure outage without polluting or overwriting scored trials."""
        iid = f"inc:{self.experiment_id}:r{int(schedule_row)}:{uuid.uuid4().hex[:8]}"
        self.conn.execute(
            """INSERT INTO s2_infrastructure_incidents (
                incident_id, experiment_id, schedule_row, incident_class, pre_inference, detail, recorded_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (iid, self.experiment_id, int(schedule_row), str(incident_class), int(bool(pre_inference)), str(detail)[:500], _utc_now_iso()),
        )
        self.conn.commit()
        return iid

    def commit_scheduled_trial(
        self,
        trial_record: Dict[str, Any],
        skill_events: Sequence[Dict[str, Any]] = (),
    ) -> str:
        s_row = int(trial_record.get("schedule_row") or -1)
        if s_row not in self.schedule_by_row:
            raise TrialValidationError(f"Invalid schedule_row={s_row} for experiment '{self.experiment_id}'.")
        expected = self.schedule_by_row[s_row]
        m_block = int(expected["model_block"])
        if self.scored and m_block not in self._warmed_blocks_this_session:
            raise TrialValidationError(
                f"Model block {m_block} must execute an unscored block warm-up in the current process session before scored trial row {s_row}."
            )
        tid = record_s2_trial_and_skill_events(
            self.conn,
            trial_record,
            skill_events,
            expected_schedule_row=expected,
            require_scored_provenance=self.scored,
        )
        if self.jsonl_mirror_path is not None:
            import os

            self.jsonl_mirror_path.parent.mkdir(parents=True, exist_ok=True)
            line = (json.dumps(trial_record, sort_keys=True) + "\n").encode("utf-8")
            with open(self.jsonl_mirror_path, "ab") as jf:
                jf.write(line)
                jf.flush()
                os.fsync(jf.fileno())
        return tid

    def close(self) -> None:
        self.conn.close()
