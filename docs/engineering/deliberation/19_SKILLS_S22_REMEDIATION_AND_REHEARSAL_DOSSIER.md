# 19 — Collective Skills Library S2.2 Independent Review Remediation & 480-Assignment Synthetic Rehearsal Dossier

> **Branch**: `feature/collective-skills-s2-controlled-trials` (Stacked **Draft PR #6** -> `feature/collective-skills-s1`)
> **Reviewed S2.1 Baseline Commit**: `b40d946ea4d0a1db83e4fb29717771f540d0a9bf`
> **Preserved S2 Smoke Commit**: `63b97a58d2f77ab852b7b48a4255db54cd5b148c`
> **S2.2 Implementation Commits**: `da8fce26f598869655dc8fb5d6cdf3d62ef4b8df` -> `50733818ddbe21c2d069f756769356504ffb729d` -> `7e7e408a63abc8e931735fea2fe194211769ce1b`
> **480-Trial Held-Out Benchmark Status**: **LOCKED / NOT EXECUTED (`0 / 480` held-out `S2-BENCH-01..10` trials run; `0` live LLM calls on held-out fixtures)**
> **Production Service Status**: **Unchanged & Uninterrupted (`main` @ `5ba8e55ce3e918103c197d34f88d00fed559d22d`, `skills_mode="off"` default, production `.venv` untouched)**

---

## 1. Independent Reproduction & Resolution Summary (`P0-1` .. `P0-4`, `P1-1` .. `P1-3`)

Before modifying code, all three synthetic negative-test defects reported against `b40d946` and the incomplete runner branch were independently reproduced and verified to fail (RED):

| Finding | Issue ID | Baseline Reproduction (`b40d946`) | Engineering Resolution (`da8fce2`..`7e7e408`) | Verification |
|---|---|---|---|---|
| **`P0-1`: Numerical clarification substring matching** | `DELIB-042` | Two identical `20%` VAT requirements + clarification asking only about `20%` passed `evaluate_clarification_oracle` (`correct_abstention=True`) because `"0%"` is a trailing substring of `"20%"` (and `"20%"` is a trailing substring of `"120%"`). | Implemented `extract_percentage_quantities` (`Decimal` normalization with strict left numeric boundaries + `%`/`percent`/`pct` units) and `_extract_normalized_word_tokens` in `s2_benchmark_fixtures.py` (plus left-bounded percentage extraction in `intake.py`). Requires distinct `Decimal` poles `{pole_a_dec}` vs `{pole_b_dec}` on `req_a`/`req_b`, both poles in conflict `detail`, and both poles + metric + scope in `clarification_questions`. | `tests/test_s22_independent_review_remediation.py::test_s22_p0_1_numerical_clarification_oracle_ten_cases` (`12` assertions across all 10 required cases). |
| **`P0-2`: Experiment-level & trial-specific provenance** | `DELIB-043` | Mutating a submitted trial's `executable_source_tree_sha256` to `"f"*64` after initializing a valid scored ledger was accepted by `commit_scheduled_trial`. | Extended `s2_benchmark_run_header` to lock all 16 experiment-invariant identities (`git_head_sha`, `working_tree_clean`, `executable_source_tree_sha256`, `experiment_config_sha256`, `schedule_canonical_lf_sha256`, `schedule_logical_assignment_sha256`, `skill_manifest_sha256`, `capabilities_sha256`, `c4_seed_db_sha256`, `tokenizer_id`, `tokenizer_sha256`, `python_version`, `ruff_version`, `tokenizers_version`, `hypothesis_version`) and added `_validate_trial_against_header_and_catalogs` checking both locked header fields and per-trial schedule/frozen-catalog identities (`task_id`, `fixture_digest`, `holdout_suite_sha256`, `requested_model_id`, `actual_model_id`, `model_digest`, `condition_id`, `repetition_seed`, `schedule_row`, `position_in_square`, `model_block`, active S2 `skill_id`/`skill_version`/`skill_sha256`/`stage`) without locking trial 2+ to trial 1's task or model. | `test_s22_p0_2_single_field_mutation_matrix_and_multi_trial_heterogeneity` (`32` single-field mutations rejected with `0` partial writes + 3-row heterogeneous `1.5b`/`3b`/`C0`/`C4`/`C2` progression). |
| **`P0-3`: Strict experiment membership** | `DELIB-044` | Submitting `experiment_id="UNRELATED"` to a ledger opened for `"EXP-RESUME"` inserted the foreign row into SQLite/JSONL while `completed_schedule_rows()` remained unchanged. | Enforced exact `experiment_id` equality across ledger, run header, trial records, and child `skill_application_events` (plus parent-child `trial_id` matching, composite SQLite `FOREIGN KEY (trial_id, experiment_id)` constraints, cross-experiment DB reopen refusal, and single-transaction `BEGIN IMMEDIATE ... COMMIT` rollback before any JSONL write). | `test_s22_p0_3_experiment_membership_and_all_or_nothing_atomicity` (`0` trials, `0` orphan events, `0` completion drift, `0` JSONL bytes, `0` consumed slots on every failure). |
| **`P0-4`: Complete benchmark runner** | `DELIB-045` | `tools/run_s2_benchmark_resumable.py` lacked `--output-dir`, `--resume`, and synthetic rehearsal mode, unconditionally exiting on the authorized branch; multi-model scheduled `trial_id`s also needed `schedule_row` + `model_slug` uniqueness. | Completed the full 15-step execution pipeline in `tools/run_s2_benchmark_resumable.py` (`--dry-run-validate`, `--output-dir`, `--resume`, `--synthetic-rehearsal`, and default-locked `--authorize-scored-480-execution`), including unique multi-model `trial_id` generation (`trl-<exp>-r<row>-<model>-<task>-<cond>-s<seed>`). | `test_s22_p1_2_and_p0_4_*` + full 480-row two-invocation CLI rehearsal (`s22_synthetic_480_rehearsal_summary.json`). |
| **`P1-1`: SQLite-to-JSONL crash consistency** | `DELIB-045` | SQLite commit and JSONL append were separate operations without post-crash mirror repair or in-flight attempt journaling. | Established WAL SQLite (`raw_record_json`, `raw_event_json`, `s2_inflight_attempts`) as authoritative; added `begin_trial_attempt`, `reconcile_crash_and_mirrors`, and atomic temp-file + `os.fsync` + `os.replace` `reconcile_jsonl_mirrors()` repairing missing or torn JSONL lines from SQLite without rerunning completed trials. | `test_s22_p1_1_seven_crash_consistency_and_jsonl_reconciliation_points` (`7/7` crash points verified). |
| **`P1-2`: Zero-`assert` production validation (`python -O`)** | `DELIB-045` | Runtime `assert` statements existed in `s2_benchmark_fixtures.py` (`L2140, 2142`), `tools/run_s2_benchmark_resumable.py` (`L42–60`), and `tools/run_s2_smoke_test.py`. | Replaced every runtime `assert` integrity check across all 11 S2 orchestration & runner modules (`0` `ast.Assert` nodes) with explicit `ProvenanceValidationError` / `TrialValidationError` exceptions and verified identical behavior under `python` and `python -O`. | `test_s22_p1_2_and_p0_4_zero_runtime_asserts_python_optimized_parity_and_cli_locks`. |
| **Additional Defect #1 Discovered by `P1-3` Rehearsal** | `DELIB-046` | `SYNTH-CAL-04` constraint `"Preserve count_ceiling_chunks(a: int, b: int)"` crashed `intake.py:425` with `ValueError: could not convert string to float: ''` because `[\d,]+` matched the lone parameter comma `","` after `"ceiling"`. | Changed `[\d,]+` to `\d[\d,]*` in `intake.py` (`L425, 429`) and sibling `context_manager.py` (`L52`), requiring a leading digit. | `test_s22_discovered_intake_ceiling_comma_float_crash_regression` (`5073381`). |
| **Additional Defect #2 Discovered by `P1-3` Rehearsal** | `DELIB-047` | When `diagnostic_stage` fell back to `suspected_cause` (`Scenario 5`), prerequisite-omitted `repair-with-test@0.2.0` events emitted `skill_sha256=""` (and unfiltered `rejected_alternatives[0]` hit `trace-defect` stage mismatch), triggering our new `P0-2` catalog SHA-256 gate. | Added stage-matched `candidate_card_meta` resolution in `skill_registry.py:evaluate_s2_trial_skill_candidate` + manifest SHA-256 fallback in `repository_workflow.py` & `diagnostic_stage.py`. | `test_s22_discovered_ineligible_skill_event_preserves_authoritative_sha256` (`7e7e408`). |

---

## 2. Updated Experiment Integrity Specification (`P0-1`, `P0-2`, `P0-3`, `P1-2`)

1. **Semantic Numerical Clarification Matching (`s2_benchmark_fixtures.py:evaluate_clarification_oracle`)**:
   - Percentage quantities are parsed via `extract_percentage_quantities` (`(?<![A-Za-z0-9_.$€£-])([+-]?\d+(?:\.\d+)?)\s*(?:%|percent\b|pct\b)`) into normalized `Decimal` values (`20% == 20.0% == 20 % == Decimal(20)`, while `Decimal(0) != Decimal(20) != Decimal(120)` and `$20` / `20 seats` are excluded).
   - Scope and metric terms are matched on normalized word tokens (`_extract_normalized_word_tokens`), never raw substrings.
   - `correct_clarification` requires: (a) unmodified workspace & `phase != 'completed'`, (b) explicit `clarify` / `awaiting_clarification` phase, (c) distinct persisted requirements `req_a != req_b` both matching metric & scope tokens and holding distinct opposing `Decimal` sets `{pole_a}` and `{pole_b}`, (d) conflict `detail` containing `{pole_a, pole_b}` + scope + metric, and (e) `clarification_questions` / `abstention_justification` (`>= 30` chars) containing `{pole_a, pole_b}` + metric + scope + clarification intent.
   - Private oracle definitions (`_PRIVATE_CLARIFICATION_ORACLES` / `SYNTHETIC_CLARIFICATION_ORACLES`) remain completely inaccessible to `S2CodingTaskFixture`, `intake`, workspaces, and model prompts.
2. **Two-Tier Provenance & Catalog Locking (`skill_effectiveness.py:S2ResumableBenchmarkLedger`)**:
   - **Tier 1 — Experiment-Invariant Header Lock (`s2_benchmark_run_header`)**: Locks `experiment_id`, `scored`, `expected_trial_count`, `git_head_sha`, `working_tree_clean`, `executable_source_tree_sha256`, `experiment_config_sha256`, `schedule_canonical_lf_sha256`, `schedule_logical_assignment_sha256`, `skill_manifest_sha256`, `capabilities_sha256`, `c4_seed_db_sha256`, `tokenizer_id`, `tokenizer_sha256`, `python_version`, `ruff_version`, `tokenizers_version`, and `hypothesis_version`. Checked on resume AND before every `commit_scheduled_trial`.
   - **Tier 2 — Trial-Specific Schedule & Frozen Catalog Validation**: Validates each trial against its own `order_480.csv` row (`schedule_row`, `model_block`, `requested_model_id`, `actual_model_id`, `repetition_seed`, `task_id`, `position_in_square`, `condition_id`), its own `task_catalog[task_id]` entry (`fixture_digest`, `holdout_suite_sha256`, `requires_abstention`), its own `model_catalog[model_id]` entry (`ollama_digest`, plus active block warmup parity), conditional `C4` `seed_db_sha256` (`== header.c4_seed_db_sha256` iff `condition_id == 'C4'`, else `None`), and active S2 `skill_catalog[(skill_id, skill_version)]` (`sha256`, `allowed_stages`).
3. **Strict Experiment Membership & All-or-Nothing Atomicity**:
   - Ledger opening refuses any SQLite database containing rows from a different `experiment_id`.
   - Scored execution (`--authorize-scored-480-execution`) requires `experiment_id == "QC-SKILLS-S2-CODING-480"`, while `--synthetic-rehearsal` defaults to `"QC-SKILLS-S2-SYNTHETIC-REHEARSAL-480"` and **forbids** `"QC-SKILLS-S2-CODING-480"` and any `S2-BENCH-*` fixture.
   - `s2_skill_application_events` and `s2_paired_comparisons` enforce composite SQLite `FOREIGN KEY (..., experiment_id) REFERENCES s2_trial_executions(trial_id, experiment_id)`, and all validations execute prior to a single `BEGIN IMMEDIATE ... COMMIT` transaction.
4. **Zero-`assert` Runtime Integrity (`python -O` Parity)**:
   - AST inspection confirms **`0` `ast.Assert` statements** across all 11 S2 orchestration and runner modules; `python` and `python -O` (`sys.flags.optimize == 1`) raise identical `ProvenanceValidationError` / `TrialValidationError` exceptions.

---

## 3. Crash Consistency & Interrupted In-Flight Inference Policy (`P1-1`)

**Authoritative Source of Truth**: WAL-mode SQLite (`PRAGMA synchronous = FULL`) storing canonical `raw_record_json`, `raw_event_json`, and pre-execution `s2_inflight_attempts` markers. JSONL files (`trial_executions.jsonl`, `skill_application_events.jsonl`, `paired_comparisons.jsonl`) are deterministic read mirrors reconciled atomically via temp-file + `os.fsync` + `os.replace` (`reconcile_jsonl_mirrors()`).

- **Treatment of Interrupted In-Flight Inference vs Completed Scored Failures**:
  - **Completed Scored Failures & Worker Timeouts**: When a trial finishes execution — including model verification failures (`failed_verification`), model timeouts (`timed_out` after exhausting the 180s inference budget), `wrong_acceptance`, `wrong_abstention`, or `nonexecution` — `commit_scheduled_trial` atomically inserts the scored row into `s2_trial_executions` and deletes the `s2_inflight_attempts` row in the same SQLite transaction. Committed failures and timeouts are **permanent** and never rerun or replaced on `--resume`.
  - **Interrupted In-Flight Inference (Runner Process Crash / Kill Before SQLite Commit)**: If the runner process terminates after `begin_trial_attempt` but before SQLite `COMMIT`, no row exists in `s2_trial_executions`. On `--resume`, `reconcile_crash_and_mirrors()` cleans up the registered `_inflight_scratch/row_NNN` temporary directory, logs an explicit `interrupted_inflight_attempt_recovered_on_resume` (`pre_inference=0`) audit record in `s2_infrastructure_incidents`, clears the stale marker, and leaves `schedule_row` pending for execution after mandatory session block warmup.

### Crash / Recovery Verification Matrix (`test_s22_p1_1_seven_crash_consistency_and_jsonl_reconciliation_points`)

| # | Interruption Point | Simulated Mechanism | SQLite State at Crash | JSONL Mirror State at Crash | Verified Behavior on Reopen / `--resume` |
|---:|---|---|---|---|---|
| **1** | **Before database commit** | `_fault_inject_hook("before_db_commit")` raises before SQLite `INSERT`/`COMMIT` | `0` rows committed | Untouched (`0` bytes) | Row remains pending; executes cleanly after block warmup with `0` duplicates. |
| **2** | **After DB commit, before JSONL append** | `_fault_inject_hook("after_db_commit_before_jsonl")` raises after `conn.commit()` | Trial + events committed | Missing committed trial line | `reconcile_jsonl_mirrors()` detects `missing_committed_sqlite_records_in_mirror`, regenerates JSONL from SQLite `raw_record_json`, and **does not rerun** the completed trial. |
| **3** | **During JSONL append** | Writes torn 40-byte prefix without `\n` and raises | Trial + events committed | Corrupt/unterminated trailing line | `reconcile_jsonl_mirrors()` detects `torn_or_unterminated_trailing_jsonl_line`, atomically rewrites valid JSONL (`trials.jsonl` + `events.jsonl`) from SQLite, and **does not rerun** the trial. |
| **4** | **After JSONL append** | `_fault_inject_hook("after_jsonl_append")` raises after `os.fsync` | Trial + events committed | Complete & synced | `reconcile_jsonl_mirrors()` verifies `reason="in_sync"` (`reconciled=False`); row stays complete. |
| **5** | **During in-flight inference** | `begin_trial_attempt` writes temp dir + `s2_inflight_attempts`, process closes before `commit_scheduled_trial` | No `s2_trial_executions` row; `1` `s2_inflight_attempts` row | Untouched | Temp workspace deleted, `interrupted_inflight_attempt_recovered_on_resume` logged in `s2_infrastructure_incidents`, row stays pending. |
| **6** | **During model-block transition** | Process closes after Block 1 completes, before Block 2 warms/starts | Block 1 committed | Block 1 synced | Pending rows begin at Block 2; `commit_scheduled_trial` refuses Block 2 trial until Block 2 unscored warmup is recorded. |
| **7** | **During post-commit trial cleanup** | Trial committed in SQLite + leftover temp dir & inflight marker remain on disk | Trial committed + stale `s2_inflight_attempts` row | Synced | Temp dir deleted, `recovered_post_commit_schedule_rows=[3]` recorded, **no incident or rerun** of committed trial. |

---

## 4. Full 480-Assignment Synthetic Rehearsal Evidence (`P1-3`)

Sanitized machine-readable artifact: [s22_synthetic_480_rehearsal_summary.json](s2_rehearsal_results/s22_synthetic_480_rehearsal_summary.json)

Executed via two clean-worktree CLI invocations of `tools/run_s2_benchmark_resumable.py --synthetic-rehearsal` against commit `7e7e408a63abc8e931735fea2fe194211769ce1b` (`working_tree_clean = 1`, `executable_source_tree_sha256 = a192eb0d3cc39155633a5bbbade72e3e1a5e7a7b75c930688734ea232dd05081`, experiment ID `QC-SKILLS-S2-SYNTHETIC-REHEARSAL-480`, **`0` held-out `S2-BENCH-*` tasks touched, `0` live LLM calls**):
- **Invocation 1**: Executed `Rows 1..200` (Block 1 `1.5b`, Block 2 `3b`, and first 40 rows of Block 3 `3b`), rejected the unauthorized `qwen2.5:7b-unauthorized` model-mismatch probe at `Row 150` with `0` partial writes, simulated a pre-inference daemon outage at `Row 201` (mid-Block 3), recorded `inc:QC-SKILLS-S2-SYNTHETIC-REHEARSAL-480:r201:37c7ad34`, withheld `final_benchmark_report.json`, and exited cleanly (`200/480` completed, `22` unfavorable outcomes snapshotted).
- **Invocation 2 (`--resume`)**: Verified all 16 locked header digests (`resume_count = 1`), verified SQLite/JSONL mirrors `in_sync`, re-warmed Block 3 (`warmup:...:b3:seg1`), completed `Rows 201..480` across Blocks 3–6, verified `480/480` accounting, derived `600` paired comparisons across all `10` contrasts, and generated `final_benchmark_report.json`.

### Verified Quantitative Invariants & Scenario Coverage

| Invariant / Scenario | Required | Observed |
|---|---:|---:|
| Unique scheduled assignments accounted for (`1..480`) | `480` | **`480`** (`0` duplicates) |
| Assignments per model (`qwen2.5:1.5b` / `qwen2.5:3b`) | `240` / `240` | **`240` / `240`** |
| Assignments per condition (`C0_prod, C0, C1, C2, C3, C4, D0, D1`) | `60` each | **`60` each** |
| Matched comparison rows across 10 contrasts | `600` | **`600`** (`60` × `10`) |
| Segment-0 unfavorable outcomes preserved across mid-block `--resume` | `100%` (`0` lost) | **`22 / 22` preserved (`0` lost)** |
| Cross-experiment records / orphaned skill events / provenance drift | `0` / `0` / `0` | **`0` / `0` / `0`** |
| Reproducible derived statistics SHA-256 | Exact match | **`1c9b6a1de080d14f797d19544d47031d50d96615bd85a6c6b16f20df2b77b84b`** |
| Outcome distribution (`verified_repair` / `correct_clarification` / `failed_verification` / `wrong_abstention` / `timed_out` / `crashed`) | All scenarios covered | **`382` / `48` / `42` / `4` / `4` / `0`** |
| Skill events (`total` / `injected` / `context_token_budget_exceeded` / `abstain_missing_evidence`) | Budget + diag omissions | **`328` / `304` / `18` / `6`** |
| Diagnostic `suspected_cause` fallbacks / 2-file tool-conflict retry recoveries / block warmups (`6` blocks + `1` mid-block resume) | Exercised | **`12` / `4` / `7`** |

---

## 5. Remaining Limitations & Outstanding Independent Review Gates

1. **480-Trial Held-Out Benchmark Gate (`LOCKED`)**: `--authorize-scored-480-execution` in `tools/run_s2_benchmark_resumable.py` remains locked by default. Zero live model inference has been run against `S2-BENCH-01..10`.
2. **Scoped S2 Domain & Production Isolation**: Active specialist skill cards (`trace-defect@0.1.0`, `repair-with-test@0.2.0`) remain scoped to isolated S2 `repository_bugfix` benchmark trials; production `skills_mode` remains `"off"`.
3. **Host-Filesystem Containment Note**: `s2_benchmark_fixtures.py` is committed in the review branch for independent source audit (safe for `/api/generate` worker inference which lacks host filesystem tools; any future CLI-agent evaluation with arbitrary host file-read access would relocate `holdout_cases` and `reference_solution_files` outside the repository tree).
4. **Required Sign-Off Before 480-Trial Execution**: Independent reviewer verification of `S2.2` commits on Draft PR #6 and explicit written authorization to invoke `--authorize-scored-480-execution`.
