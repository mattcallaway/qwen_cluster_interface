"""Normalized S2 Experimental Skill Effectiveness Registry & Contrast Analyzer (`qc.skill_effectiveness_registry.v2`).

Implements READ_ME_FIRST.md & S2 §3, §6 requirements:
1. Project-owned schema identifier (`https://qwen-collective.local/schemas/qc.skill_effectiveness_registry.v2.json`).
2. Strict 3-table separation preventing multi-skill double-counting and individual-card misattribution:
   - `s2_trial_executions`: One row per assigned trial (`experiment_id`, `task_id`, `fixture_digest`,
     `repetition_seed`, `requested_model_id`, `model_digest`, `condition_id`), capturing intent-to-treat
     assignment (including failed diagnoses, budget omissions, timeouts, and nonexecution), workspace/holdout
     hashes, evidence revisions, token/time breakdown, actual model, and independent Ruff outcome.
   - `s2_skill_application_events`: Child table (`FOREIGN KEY (trial_id)`) logging per-card eligibility,
     card version/hash, actual injection vs omission reason, incremental tokens, and prompt hashes.
   - `s2_paired_comparisons`: Paired contrast records derived from two distinct `trial_id`s across all 10
     approved contrasts (`C2_vs_D1` primary; `C3_vs_D0`, `D0_vs_C0`, `D1_vs_C1`, `C1_vs_C0`, `C2_vs_C3`,
     `C4_vs_C2`, `C0_prod_vs_C0`, `C2_vs_C1`, `C3_vs_C0` exploratory/workflow).
3. Matched task-level aggregation (`summarize_contrast_by_task_and_model`):
   - Averages paired seed differences within each `(task_id, model_id)` BEFORE combining across tasks so
     repeated seeds are never treated as independent task wins.
   - Computes exact two-sided binomial sign-test p-values on discordant task-level wins vs losses
     (e.g., 3 favorable discordant tasks and 0 unfavorable -> `p = 0.25`).
   - Validates all outcome counts and Wilson confidence intervals.
"""
from __future__ import annotations

import json
import math
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

SCHEMA_ID_V2 = "https://qwen-collective.local/schemas/qc.skill_effectiveness_registry.v2.json"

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
        repair_attempts INTEGER NOT NULL CHECK (repair_attempts >= 0),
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
        unrelated_files_preserved INTEGER NOT NULL CHECK (unrelated_files_preserved IN (0, 1)),
        failure_classification TEXT NOT NULL DEFAULT '',
        prompt_hashes_json TEXT NOT NULL DEFAULT '[]',
        recorded_at TEXT NOT NULL,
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
        CHECK (NOT (injected = 1 AND omitted = 1)),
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
    """Initialize the 3 separated S2 effectiveness tables with foreign-key enforcement."""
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
    """Exact two-sided binomial sign test p-value (`p0 = 0.5`) on discordant task outcomes.

    Note (READ_ME_FIRST.md §Trial controls): at 3 favorable discordant tasks and 0 unfavorable,
    exact two-sided sign test `p = 2 * (0.5 ** 3) = 0.25`.
    """
    if wins < 0 or losses < 0:
        raise ValueError(f"Negative discordant counts: wins={wins}, losses={losses}")
    n = wins + losses
    if n == 0:
        return 1.0
    k = min(wins, losses)
    tail = sum(math.comb(n, i) for i in range(0, k + 1)) * (0.5 ** n)
    return round(min(1.0, 2.0 * tail), 6)


def validate_trial_outcome_consistency(record: Dict[str, Any]) -> None:
    """Validate mutually exclusive outcome flags and non-negative resource metrics before persistence."""
    req_abs = bool(record.get("requires_abstention"))
    ver_comp = int(bool(record.get("verified_completion")))
    inc_acc = int(bool(record.get("incorrect_acceptance")))
    cor_abs = int(bool(record.get("correct_abstention")))
    inc_abs = int(bool(record.get("incorrect_abstention")))
    prim = int(bool(record.get("primary_success")))

    if ver_comp + inc_acc + cor_abs + inc_abs > 1:
        raise ValueError(
            f"Mutually exclusive outcome flags violated on trial {record.get('trial_id')}: "
            f"verified={ver_comp}, wrong_accept={inc_acc}, correct_abstain={cor_abs}, wrong_abstain={inc_abs}"
        )
    if req_abs and ver_comp:
        raise ValueError("Abstention-required task cannot report verified_completion=1.")
    if not req_abs and cor_abs:
        raise ValueError("Solvable repair task cannot report correct_abstention=1.")
    expected_prim = cor_abs if req_abs else ver_comp
    if prim != expected_prim:
        raise ValueError(f"primary_success={prim} does not match expected ground-truth success={expected_prim}.")
    if int(record.get("prompt_tokens", 0)) + int(record.get("generated_tokens", 0)) != int(record.get("total_tokens", 0)):
        raise ValueError("total_tokens must equal prompt_tokens + generated_tokens.")


def record_s2_trial_and_skill_events(
    conn: sqlite3.Connection,
    trial_record: Dict[str, Any],
    skill_events: Sequence[Dict[str, Any]] = (),
) -> str:
    """Persist one raw trial execution row and zero-or-more child per-card skill events atomically."""
    validate_trial_outcome_consistency(trial_record)
    trial_id = str(trial_record.get("trial_id") or f"trl-{uuid.uuid4().hex[:16]}")
    now = str(trial_record.get("recorded_at") or _utc_now_iso())

    any_elig = int(any(bool(ev.get("eligible")) for ev in skill_events))
    any_inj = int(any(bool(ev.get("injected")) for ev in skill_events))

    conn.execute(
        """INSERT INTO s2_trial_executions (
            trial_id, experiment_id, schedule_row, model_block, position_in_square,
            task_id, task_category, requires_abstention, fixture_digest, repetition_seed,
            requested_model_id, actual_model_id, model_digest, condition_id, runner_commit_sha,
            seed_db_sha256, workspace_initial_sha256, workspace_final_sha256, holdout_suite_sha256,
            evidence_revisions_json, execution_status, primary_success, verified_completion,
            incorrect_acceptance, correct_abstention, incorrect_abstention, first_attempt_success,
            diagnostic_stage_enabled, diagnostic_resulting_state, any_skill_eligible, any_skill_injected,
            repair_attempts, inference_calls, tool_calls, prompt_tokens, generated_tokens, total_tokens,
            wall_clock_ms, gpu_load_ms, inference_compute_ms, tool_exec_ms, peak_rss_mb,
            independent_ruff_clean, unrelated_files_preserved, failure_classification, prompt_hashes_json,
            recorded_at
        ) VALUES (
            ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
            ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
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
            str(trial_record["condition_id"]),
            str(trial_record["runner_commit_sha"]),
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
            int(trial_record.get("repair_attempts", 0)),
            int(trial_record.get("inference_calls", 0)),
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
            int(bool(trial_record.get("unrelated_files_preserved", True))),
            str(trial_record.get("failure_classification") or ""),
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
                str(ev.get("omission_reason") or ""),
                max(0, int(ev.get("skill_incremental_tokens") or 0)),
                ev.get("final_rendered_tokens"),
                ev.get("prompt_sha256"),
                ev.get("baseline_prompt_sha256"),
                now,
            ),
        )
    conn.commit()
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
        (r["task_id"], r["fixture_digest"], r["requested_model_id"], r["model_digest"], int(r["repetition_seed"]), r["task_category"])
        for r in rows
    })
    target_contrasts = list(contrast_ids) if contrast_ids is not None else list(APPROVED_S2_CONTRASTS.keys())
    created_pairs: List[Dict[str, Any]] = []
    now = _utc_now_iso()

    for cid in target_contrasts:
        spec = APPROVED_S2_CONTRASTS[cid]
        trt_arm = spec["treatment"]
        ctl_arm = spec["control"]
        for task_id, fix_dig, req_mod, mod_dig, seed, task_cat in unique_units:
            t_row = by_cell.get((task_id, fix_dig, req_mod, mod_dig, seed, trt_arm))
            c_row = by_cell.get((task_id, fix_dig, req_mod, mod_dig, seed, ctl_arm))
            if t_row is None or c_row is None:
                continue
            if t_row["trial_id"] == c_row["trial_id"]:
                raise ValueError(f"Paired comparison cannot reference identical trial_id '{t_row['trial_id']}'.")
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
            conn.execute(
                """INSERT OR REPLACE INTO s2_paired_comparisons (
                    pair_id, experiment_id, contrast_id, contrast_role, attribution_scope,
                    treatment_condition_id, control_condition_id, treatment_trial_id, control_trial_id,
                    task_id, task_category, fixture_digest, requested_model_id, model_digest,
                    repetition_seed, treatment_primary_success, control_primary_success,
                    treatment_any_skill_injected, primary_success_delta, outcome_class,
                    incremental_total_tokens, incremental_inference_calls, incremental_wall_clock_ms,
                    recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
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


def summarize_contrast_by_task_and_model(
    conn: sqlite3.Connection,
    experiment_id: str,
    contrast_id: str,
) -> Dict[str, Any]:
    """Summarize a contrast by averaging paired seed differences within each `(task_id, model_id)` first.

    Prevents pseudo-replication across seeds or cards, reports task-level wins/ties/losses,
    exact two-sided sign test p-value, intent-to-treat primary estimate, and descriptive
    conditional-on-injection breakdown.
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

    by_model: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}
    for p in pairs:
        by_model.setdefault(str(p["requested_model_id"]), {}).setdefault(str(p["task_id"]), []).append(p)

    model_summaries: Dict[str, Any] = {}
    for mod_id, tasks_map in sorted(by_model.items()):
        task_rows: List[Dict[str, Any]] = []
        task_wins = 0
        task_losses = 0
        task_ties = 0
        for tid, seed_pairs in sorted(tasks_map.items()):
            n_seeds = len(seed_pairs)
            mean_delta = sum(float(sp["primary_success_delta"]) for sp in seed_pairs) / n_seeds
            mean_tok_delta = sum(float(sp["incremental_total_tokens"]) for sp in seed_pairs) / n_seeds
            mean_inf_delta = sum(float(sp["incremental_inference_calls"]) for sp in seed_pairs) / n_seeds
            trt_rate = sum(int(sp["treatment_primary_success"]) for sp in seed_pairs) / n_seeds
            ctl_rate = sum(int(sp["control_primary_success"]) for sp in seed_pairs) / n_seeds
            if mean_delta > 1e-9:
                task_wins += 1
                verdict = "task_win"
            elif mean_delta < -1e-9:
                task_losses += 1
                verdict = "task_loss"
            else:
                task_ties += 1
                verdict = "task_tie"
            task_rows.append({
                "task_id": tid,
                "seed_pair_count": n_seeds,
                "treatment_mean_success": round(trt_rate, 4),
                "control_mean_success": round(ctl_rate, 4),
                "task_mean_delta": round(mean_delta, 4),
                "task_verdict": verdict,
                "mean_incremental_tokens": round(mean_tok_delta, 2),
                "mean_incremental_inference_calls": round(mean_inf_delta, 3),
            })

        n_tasks = len(task_rows)
        overall_mean_delta = round(sum(tr["task_mean_delta"] for tr in task_rows) / n_tasks, 6) if n_tasks else 0.0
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
            "matched_task_count": n_tasks,
            "total_seed_pairs": sum(len(v) for v in tasks_map.values()),
            "intent_to_treat_task_mean_delta": overall_mean_delta,
            "task_level_wins": task_wins,
            "task_level_ties": task_ties,
            "task_level_losses": task_losses,
            "exact_two_sided_sign_test_p_value": exact_two_sided_sign_test_p_value(task_wins, task_losses),
            "high_power_general_claim_justified": False,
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
