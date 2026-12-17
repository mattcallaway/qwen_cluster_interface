"""Export Sanitized, Independently Reproducible 480-Row Synthetic Rehearsal Evidence (S2.2.1 P1-2).

Generates or deterministically re-derives the complete machine-readable rehearsal dataset under
`docs/engineering/deliberation/s2_rehearsal_results/`:
1. `rehearsal480_trial_executions.jsonl` (all 480 synthetic trial execution records, sanitized of local paths/prompts)
2. `rehearsal480_skill_application_events.jsonl` (all child per-card skill evaluation/injection/omission events)
3. `rehearsal480_paired_comparisons.jsonl` (all 600 matched paired comparison rows across all 10 approved contrasts)
4. `rehearsal480_assignment_and_incident_manifest.json` (480-assignment coverage proof, incident & resume accounting,
   C4 physical & semantic digests, file SHA-256 checksums, and reproducible summary verification)
5. `s221_synthetic_480_rehearsal_summary.json` (derived strictly from the published SQLite/JSONL records; also
   supports `--verify-from-published-jsonl` to prove independent reproduction without re-executing any trials!)

Strictly uses `SYNTH-CAL-01..10` with mock inference — NEVER touches `S2-BENCH-01..10` or live Ollama.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.services.orchestration import (  # noqa: E402
    s2_benchmark_fixtures as s2f,
    skill_effectiveness as seff,
)
import tools.run_s2_benchmark_resumable as runner  # noqa: E402

DEFAULT_EXPORT_DIR = REPO_ROOT / "docs" / "engineering" / "deliberation" / "s2_rehearsal_results"


def _sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _write_lf_jsonl(dest: Path, rows: List[Dict[str, Any]]) -> str:
    dest.parent.mkdir(parents=True, exist_ok=True)
    blob = b"".join((json.dumps(r, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8") for r in rows)
    dest.write_bytes(blob)
    return hashlib.sha256(blob).hexdigest()


def _write_lf_json(dest: Path, obj: Dict[str, Any]) -> str:
    dest.parent.mkdir(parents=True, exist_ok=True)
    blob = (json.dumps(obj, indent=2, sort_keys=True) + "\n").encode("utf-8")
    dest.write_bytes(blob)
    return hashlib.sha256(blob).hexdigest()


def _sanitize_trial_row(row: Dict[str, Any]) -> Dict[str, Any]:
    """Strip any prompt text, user/host local filesystem paths, or verbose nested telemetry while preserving all audit fields."""
    out = dict(row)
    out.pop("raw_record_json", None)
    # Sanitize attempted_inference_telemetry to compact metadata without prompt text
    if isinstance(out.get("attempted_inference_telemetry"), list):
        clean_calls: List[Dict[str, Any]] = []
        for c in out["attempted_inference_telemetry"]:
            if not isinstance(c, dict):
                continue
            clean_calls.append({
                "purpose": c.get("purpose"),
                "requested_model": c.get("requested_model"),
                "observed_model": c.get("observed_model"),
                "status": c.get("status"),
                "model_identity_valid": c.get("model_identity_valid", True),
                "allocated_timeout_seconds": c.get("allocated_timeout_seconds"),
                "token_counts_known": c.get("token_counts_known", True),
                "prompt_tokens": c.get("prompt_tokens", 0),
                "gen_tokens": c.get("gen_tokens", 0),
                "prompt_sha256": c.get("prompt_sha256"),
            })
        out["attempted_inference_telemetry"] = clean_calls
    prov = out.get("provenance")
    if isinstance(prov, dict):
        p_copy = json.loads(json.dumps(prov))
        # Ensure dirty_paths never leaks host paths (must be [] on clean runs)
        p_copy["dirty_paths"] = [str(x) for x in (p_copy.get("dirty_paths") or []) if ":" not in str(x) and "\\" not in str(x)]
        out["provenance"] = p_copy
    return out


def _sanitize_skill_event_row(row: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(row)
    out.pop("raw_event_json", None)
    return out


def derive_summary_from_published_jsonl(export_dir: Path) -> Dict[str, Any]:
    """Re-derive all 480-trial accounting and 600-pair contrast summaries strictly from the published JSONL files."""
    trials_path = export_dir / "rehearsal480_trial_executions.jsonl"
    events_path = export_dir / "rehearsal480_skill_application_events.jsonl"
    pairs_path = export_dir / "rehearsal480_paired_comparisons.jsonl"
    manifest_path = export_dir / "rehearsal480_assignment_and_incident_manifest.json"

    trials = [json.loads(ln) for ln in trials_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    events = [json.loads(ln) for ln in events_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    published_pairs = [json.loads(ln) for ln in pairs_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    if len(trials) != 480:
        raise seff.IncompleteBenchmarkError(f"Expected 480 published synthetic trials, found {len(trials)}.")
    if any(str(t.get("task_id") or "").startswith("S2-BENCH-") for t in trials):
        raise seff.TrialValidationError("Contamination error: published rehearsal trials contain S2-BENCH-* IDs.")

    events_by_trial: Dict[str, List[Dict[str, Any]]] = {}
    for ev in events:
        events_by_trial.setdefault(str(ev["trial_id"]), []).append(ev)

    conn = sqlite3.connect(":memory:")
    try:
        seff.init_s2_effectiveness_schema(conn)
        exp_id = str(trials[0]["experiment_id"])
        for tr in trials:
            t_evs = sorted(events_by_trial.get(str(tr["trial_id"]), []), key=lambda e: int(e.get("event_index", 0)))
            seff.record_s2_trial_and_skill_events(
                conn,
                tr,
                t_evs,
                expected_experiment_id=exp_id,
                require_scored_provenance=True,
            )
        derived_pairs = seff.derive_all_paired_comparisons(conn, exp_id)
        if len(derived_pairs) != 600 or len(published_pairs) != 600:
            raise seff.TrialValidationError(
                f"Expected 600 derived & published pairs, got derived={len(derived_pairs)}, published={len(published_pairs)}."
            )
        contrasts = {
            cid: seff.summarize_contrast_by_task_and_model(conn, exp_id, cid)
            for cid in seff.APPROVED_S2_CONTRASTS
        }
    finally:
        conn.close()

    by_model = dict(Counter(str(t["requested_model_id"]) for t in trials))
    by_cond = dict(Counter(str(t["condition_id"]) for t in trials))
    by_status = dict(Counter(str(t["execution_status"]) for t in trials))
    stats_hash = hashlib.sha256(json.dumps(contrasts, sort_keys=True).encode("utf-8")).hexdigest()

    return {
        "schema": "qc.s221_synthetic_480_rehearsal_evidence.v1",
        "experiment_id": exp_id,
        "synthetic_rehearsal_only": True,
        "held_out_s2_bench_tasks_executed": 0,
        "live_llm_calls_executed": 0,
        "artifact_checksums": {
            "rehearsal480_trial_executions_jsonl_sha256": _sha256_file(trials_path),
            "rehearsal480_skill_application_events_jsonl_sha256": _sha256_file(events_path),
            "rehearsal480_paired_comparisons_jsonl_sha256": _sha256_file(pairs_path),
            "rehearsal480_assignment_and_incident_manifest_json_sha256": _sha256_file(manifest_path),
        },
        "invariants_verified": {
            "unique_assignments_accounted_for": len({int(t["schedule_row"]) for t in trials}),
            "assignments_per_model": by_model,
            "assignments_per_condition": by_cond,
            "execution_status_counts": by_status,
            "skill_application_events_total": len(events),
            "matched_paired_comparisons": len(derived_pairs),
            "contrasts_evaluated": len(contrasts),
            "duplicate_assignments": 480 - len({int(t["schedule_row"]) for t in trials}),
            "cross_experiment_records": sum(1 for t in trials if t["experiment_id"] != exp_id),
            "orphaned_skill_events": sum(1 for e in events if e["trial_id"] not in {t["trial_id"] for t in trials}),
            "derived_statistics_reproducible_sha256": stats_hash,
        },
        "locked_run_header": manifest["locked_run_header"],
        "primary_contrast_C2_vs_D1_summary": contrasts["C2_vs_D1"],
        "all_contrasts_summary": contrasts,
    }


def execute_and_export_rehearsal(
    export_dir: Path,
    *,
    allow_dirty_worktree: bool = False,
) -> Dict[str, Any]:
    scratch = Path(tempfile.mkdtemp(prefix="qc_s221_rehearsal_export_"))
    try:
        # Segment 0: Run rows 1..200 (mid-block interruption inside model_block 3, exercising row 150 mismatch probe)
        seg0 = runner.execute_s2_benchmark_pipeline(
            output_dir=scratch,
            resume=False,
            synthetic_rehearsal=True,
            allow_dirty_rehearsal_worktree=allow_dirty_worktree,
            max_trials_this_invocation=200,
        )
        if seg0["completed_trials"] != 200:
            raise seff.TrialValidationError(f"Expected 200 completed trials after segment 0, got {seg0}.")

        conn_chk = sqlite3.connect(str(scratch / "s2_ledger.sqlite"))
        try:
            seg0_unfav = {
                int(r[0]): str(r[1])
                for r in conn_chk.execute(
                    "SELECT schedule_row, execution_status FROM s2_trial_executions WHERE primary_success = 0"
                ).fetchall()
            }
        finally:
            conn_chk.close()

        # Segment 1: Simulate pre-inference daemon outage at row 201 on --resume
        seg1_outage = runner.execute_s2_benchmark_pipeline(
            output_dir=scratch,
            resume=True,
            synthetic_rehearsal=True,
            allow_dirty_rehearsal_worktree=allow_dirty_worktree,
            simulate_pre_inference_outage_at_row=201,
        )
        if seg1_outage["completed_trials"] != 200:
            raise seff.TrialValidationError(f"Pre-inference outage mutated completed count: {seg1_outage}")

        # Segment 2: Resume and complete rows 201..480 + derive all 600 paired comparisons
        seg2 = runner.execute_s2_benchmark_pipeline(
            output_dir=scratch,
            resume=True,
            synthetic_rehearsal=True,
            allow_dirty_rehearsal_worktree=allow_dirty_worktree,
        )
        if not seg2["complete"] or seg2["completed_trials"] != 480 or seg2["paired_comparison_count"] != 600:
            raise seff.TrialValidationError(f"Final rehearsal segment incomplete: {seg2}")

        raw_trials = [
            _sanitize_trial_row(json.loads(ln))
            for ln in (scratch / "trial_executions.jsonl").read_text(encoding="utf-8").splitlines()
            if ln.strip()
        ]
        raw_events = [
            _sanitize_skill_event_row(json.loads(ln))
            for ln in (scratch / "skill_application_events.jsonl").read_text(encoding="utf-8").splitlines()
            if ln.strip()
        ]
        raw_pairs = [
            json.loads(ln)
            for ln in (scratch / "paired_comparisons.jsonl").read_text(encoding="utf-8").splitlines()
            if ln.strip()
        ]

        conn = sqlite3.connect(str(scratch / "s2_ledger.sqlite"))
        conn.row_factory = sqlite3.Row
        try:
            hdr_row = dict(conn.execute("SELECT * FROM s2_benchmark_run_header").fetchone())
            warmups = [
                {
                    "warmup_id": r["warmup_id"],
                    "model_block": r["model_block"],
                    "segment_after_resume": r["segment_after_resume"],
                    "model_id": r["model_id"],
                    "actual_model_id": r["actual_model_id"],
                    "model_digest": r["model_digest"],
                }
                for r in conn.execute("SELECT * FROM s2_block_warmups ORDER BY recorded_at ASC").fetchall()
            ]
            incidents = [
                dict(r)
                for r in conn.execute("SELECT * FROM s2_infrastructure_incidents ORDER BY recorded_at ASC").fetchall()
            ]
            post_unfav = {
                int(r["schedule_row"]): str(r["execution_status"])
                for r in conn.execute(
                    "SELECT schedule_row, execution_status FROM s2_trial_executions WHERE primary_success = 0"
                ).fetchall()
            }
        finally:
            conn.close()

        lost_unfav = [r for r, st in seg0_unfav.items() if post_unfav.get(r) != st]
        if lost_unfav:
            raise seff.TrialValidationError(f"Lost unfavorable outcomes across resume: {lost_unfav}")

        final_rep = json.loads((scratch / "final_benchmark_report.json").read_text(encoding="utf-8"))
        c4_verif = s2f.verify_c4_seed_database_invariants(scratch / "_frozen_c4_seed" / "qwen_collective.db")

        trials_dest = export_dir / "rehearsal480_trial_executions.jsonl"
        events_dest = export_dir / "rehearsal480_skill_application_events.jsonl"
        pairs_dest = export_dir / "rehearsal480_paired_comparisons.jsonl"
        manifest_dest = export_dir / "rehearsal480_assignment_and_incident_manifest.json"
        summary_dest = export_dir / "s221_synthetic_480_rehearsal_summary.json"

        trials_sha = _write_lf_jsonl(trials_dest, raw_trials)
        events_sha = _write_lf_jsonl(events_dest, raw_events)
        pairs_sha = _write_lf_jsonl(pairs_dest, raw_pairs)

        assignment_coverage = [
            {
                "schedule_row": int(t["schedule_row"]),
                "model_block": int(t["model_block"]),
                "position_in_square": int(t["position_in_square"]),
                "requested_model_id": t["requested_model_id"],
                "actual_model_id": t["actual_model_id"],
                "task_id": t["task_id"],
                "condition_id": t["condition_id"],
                "repetition_seed": int(t["repetition_seed"]),
                "execution_status": t["execution_status"],
                "primary_success": bool(t["primary_success"]),
                "token_counts_known": bool(t.get("token_counts_known", True)),
            }
            for t in raw_trials
        ]

        raw_reconcile = json.loads(json.dumps(final_rep.get("reconciliation") or {}))
        if isinstance(raw_reconcile.get("mirrors"), dict):
            for m_obj in raw_reconcile["mirrors"].values():
                if isinstance(m_obj, dict) and m_obj.get("path"):
                    m_obj["path"] = Path(str(m_obj["path"])).name
        if isinstance(raw_reconcile.get("cleaned_temp_dirs"), list):
            raw_reconcile["cleaned_temp_dirs"] = [Path(str(p)).name for p in raw_reconcile["cleaned_temp_dirs"]]

        manifest_doc = {
            "schema": "qc.s221_rehearsal_manifest.v1",
            "experiment_id": hdr_row["experiment_id"],
            "reproducible_commands": {
                "generate_all_rehearsal_artifacts": "python tools/export_s221_rehearsal_evidence.py",
                "verify_and_rederive_summary_from_jsonl_only": "python tools/export_s221_rehearsal_evidence.py --verify-from-published-jsonl",
            },
            "locked_run_header": hdr_row,
            "c4_seed_dual_identities": {
                "physical_db_sha256": c4_verif["physical_db_sha256"],
                "semantic_sha256": c4_verif["semantic_sha256"],
                "procedure_count": c4_verif["procedure_count"],
                "verified_success_count": c4_verif["verified_success_count"],
                "failure_avoidance_count": c4_verif["failure_avoidance_count"],
            },
            "artifact_checksums": {
                "rehearsal480_trial_executions.jsonl": {
                    "row_count": len(raw_trials),
                    "sha256": trials_sha,
                },
                "rehearsal480_skill_application_events.jsonl": {
                    "row_count": len(raw_events),
                    "sha256": events_sha,
                },
                "rehearsal480_paired_comparisons.jsonl": {
                    "row_count": len(raw_pairs),
                    "sha256": pairs_sha,
                },
            },
            "resume_and_incident_accounting": {
                "segment_0_completed_rows": 200,
                "segment_0_unfavorable_outcomes_count": len(seg0_unfav),
                "lost_unfavorable_outcomes_after_resume": len(lost_unfav),
                "resume_count": int(hdr_row["resume_count"]),
                "block_warmups_recorded": warmups,
                "infrastructure_incidents_recorded": incidents,
                "row_150_negative_model_mismatch_probes": seg0.get("negative_gate_probes") or final_rep.get("negative_gate_probes") or [],
                "reconciliation_report": raw_reconcile,
            },
            "assignment_coverage_480": assignment_coverage,
        }
        _write_lf_json(manifest_dest, manifest_doc)

        summary_doc = derive_summary_from_published_jsonl(export_dir)
        summary_sha = _write_lf_json(summary_dest, summary_doc)
        return {
            "exported": True,
            "export_dir": export_dir.relative_to(REPO_ROOT).as_posix(),
            "trials_rows": len(raw_trials),
            "skill_event_rows": len(raw_events),
            "paired_comparison_rows": len(raw_pairs),
            "trials_sha256": trials_sha,
            "events_sha256": events_sha,
            "pairs_sha256": pairs_sha,
            "summary_sha256": summary_sha,
            "c4_physical_db_sha256": c4_verif["physical_db_sha256"],
            "c4_semantic_sha256": c4_verif["semantic_sha256"],
        }
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Export or independently verify S2.2.1 480-row synthetic rehearsal evidence.")
    parser.add_argument("--export-dir", type=Path, default=DEFAULT_EXPORT_DIR)
    parser.add_argument("--verify-from-published-jsonl", action="store_true")
    parser.add_argument("--allow-dirty-worktree", action="store_true")
    args = parser.parse_args()

    if args.verify_from_published_jsonl:
        rederived = derive_summary_from_published_jsonl(args.export_dir)
        published_summary_path = args.export_dir / "s221_synthetic_480_rehearsal_summary.json"
        if published_summary_path.is_file():
            published = json.loads(published_summary_path.read_text(encoding="utf-8"))
            if (
                rederived["invariants_verified"]["derived_statistics_reproducible_sha256"]
                != published["invariants_verified"]["derived_statistics_reproducible_sha256"]
            ):
                raise SystemExit("MISMATCH: Rederived contrast statistics differ from published summary!")
        print(json.dumps({
            "verified_from_published_jsonl": True,
            "unique_assignments": rederived["invariants_verified"]["unique_assignments_accounted_for"],
            "skill_events": rederived["invariants_verified"]["skill_application_events_total"],
            "paired_comparisons": rederived["invariants_verified"]["matched_paired_comparisons"],
            "derived_statistics_sha256": rederived["invariants_verified"]["derived_statistics_reproducible_sha256"],
        }, indent=2))
        return

    res = execute_and_export_rehearsal(
        args.export_dir,
        allow_dirty_worktree=bool(args.allow_dirty_worktree),
    )
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
