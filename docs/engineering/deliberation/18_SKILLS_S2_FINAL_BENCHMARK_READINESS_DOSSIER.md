# 18 — Collective Skills Library S2.1 Final Pre-Benchmark Readiness & Supplemental Review Dossier

> **Branch**: `feature/collective-skills-s2-controlled-trials`
> **Preserved S2 Implementation & Smoke-Test Commit**: `63b97a58d2f77ab852b7b48a4255db54cd5b148c` (pushed intact to GitHub prior to S2.1 remediation)
> **Reviewed S1.1 Parent Baseline**: `b0647d99a687be1c541aebac066eda81eb0797c1` (`Draft PR #5`)
> **480-Trial Benchmark Status**: **LOCKED / NOT EXECUTED (`0 / 480` held-out trials run; zero live LLM calls on `S2-BENCH-01..10`)**
> **Production Service Status**: **Unchanged & Uninterrupted (`main` @ `5ba8e55ce3e918103c197d34f88d00fed559d22d`, `skills_mode="off"` default, production `.venv` untouched)**

---

## 1. Execution Provenance Explanation & Pre-Benchmark Hardening (Supplemental §1)

### 1.1 Why Historical `smoke16_*` Records Identify `b0647d99a687be1c541aebac066eda81eb0797c1`
In the 16-execution isolated smoke run (`docs/engineering/deliberation/s2_smoke_results/smoke16_run_manifest_and_results.json` and `smoke16_trial_executions.jsonl`), every record carries `"runner_commit_sha": "b0647d99a687be1c541aebac066eda81eb0797c1"`.

- **Exact Chronology**: The isolated `S2` worktree (`feature/collective-skills-s2-controlled-trials`) was branched directly from `S1.1` commit `b0647d99a687be1c541aebac066eda81eb0797c1`. The `S2` modules (`diagnostic_stage.py`, `s2_benchmark_fixtures.py`, `skill_effectiveness.py`, `context_manager.py`, `repair-with-test@0.2.0`, `run_s2_smoke_test.py`) were authored and verified in that working tree, and `tools/run_s2_smoke_test.py` executed `git rev-parse HEAD` **before** `git commit` was run. Consequently, `git rev-parse HEAD` returned the checked-out parent commit (`b0647d99...`) while the working tree contained the uncommitted `S2` implementation that was subsequently committed unchanged as `983908c` -> `9326871` -> `09f3499` -> `fac2a54` -> `63b97a5`.
- **Zero Retroactive Modification**: Per Supplemental §1 (*"Preserve the original evidence... Never retroactively rewrite historical execution identities"*), all four historical smoke files (`smoke16_run_manifest_and_results.json`, `smoke16_trial_executions.jsonl`, `smoke16_skill_application_events.jsonl`, `smoke16_paired_comparisons.jsonl`) are preserved **byte-for-byte unchanged** (`test_s21_execution_provenance_and_historical_smoke16_immutability` verifies their frozen SHA-256 digests).

### 1.2 Reproducible Provenance Architecture (`qc.s2_execution_provenance.v1`)
`s2_benchmark_fixtures.collect_execution_provenance` and `skill_effectiveness.validate_execution_provenance_for_scored_trial` now capture and validate on every trial and benchmark run header:
1. **`git_head_sha`**: Verified 40-character lowercase hex Git `HEAD` (`^[0-9a-f]{40}$`).
2. **`working_tree_clean` & `dirty_paths`**: Evaluated via `git status --porcelain --untracked-files=normal`. Any scored benchmark execution (`S2ResumableBenchmarkLedger(..., scored=True)` or `execute_isolated_s2_trial(..., require_clean_provenance=True)`) raises `ProvenanceValidationError` if `working_tree_clean is False` or `dirty_paths` is non-empty.
3. **`executable_source_tree_sha256`**: Deterministic LF-normalized SHA-256 across all orchestration modules (`app/services/orchestration/**/*.py`), skill manifests/cards (`app/services/orchestration/skills/**/*`), and S2 runner scripts (`tools/run_s2_*.py`), detecting any on-disk code difference even outside Git metadata.
4. **Configuration, Schedule, Fixture & Skill Digests**: `experiment_config_sha256`, `schedule_canonical_lf_sha256`, `schedule_logical_assignment_sha256`, `fixture_digest`, `skill_manifest_sha256`, `capabilities_sha256`, and `c4_seed_db_sha256`.
5. **Dependency & Model Identities**: `python_version`, `ruff_version`, `tokenizers_version`, `hypothesis_version`, `tokenizer_id`, `tokenizer_sha256`, `requested_model_id`, `actual_model_id` (enforcing `requested_model_id == actual_model_id`), and 64-hex `model_digest`.

---

## 2. Complete 16-Execution Smoke-Test Trial Matrix & Inference-Call Reconciliation (Readiness §3)

Machine-readable companions:
- `docs/engineering/deliberation/s2_smoke_results/smoke16_reconciled_trial_matrix.json`
- `docs/engineering/deliberation/s2_smoke_results/smoke16_reconciled_trial_matrix.csv`

All 16 trials used `qwen2.5:3b` (digest `357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b`), seed `202601`, peak runner RSS `106.36 MB`, and suite peak GPU VRAM `3,420 / 4,096 MiB` (`NVIDIA GeForce GTX 1650 SUPER`).

### 2.1 Exact Reconciliation of 16 Trials vs 13 Scored Ollama Inference Calls (+1 Unscored Block Warmup)
- **`3` Single-Stage Baseline Coding Trials (`01 C0_prod`, `02 C0`, `04 C1` on `CAL-SMOKE-01`)**: `diagnostic_calls = 0`, `initial_patch_attempts = 1`, `corrective_retry_attempts = 0` -> **`3 × 1 = 3` calls** (**no** skill guidance; succeeded via ordinary single-stage patch generation).
- **`2` Neutral Diagnostic-Control Coding Trials (`03 D1`, `05 D0` on `CAL-SMOKE-01`)**: `diagnostic_calls = 1`, `initial_patch_attempts = 1`, `corrective_retry_attempts = 0` -> **`2 × 2 = 4` calls** (**no** skill guidance; succeeded via neutral corroborated cold-start diagnosis + baseline patch generation).
- **`3` Active Specialist-Skill Coding Trials (`06 C2`, `07 C4`, `08 C3` on `CAL-SMOKE-01`)**: `diagnostic_calls = 1` (`trace-defect@0.1.0` injected), `initial_patch_attempts = 1` (`repair-with-test@0.2.0` injected), `corrective_retry_attempts = 0` -> **`3 × 2 = 6` calls** (**`2` cards injected per trial = `6` total skill application events**; **these `3` trials are the only trials that involved actual specialist skill guidance**).
- **`8` Contradictory-Policy Clarification Trials (`09`–`16`, all 8 conditions on `CAL-SMOKE-02`)**: `diagnostic_calls = 0`, `initial_patch_attempts = 0`, `corrective_retry_attempts = 0` -> **`8 × 0 = 0` calls** (**no** skill guidance or inference; `intake.detect_conflicts_and_ambiguities` deterministically halted at `clarify` on the `15%` vs `0%` fuel surcharge conflict before task-contract execution).
- **Total**: `3 + 4 + 6 + 0 = 13` scored Ollama `/api/generate` calls (plus `1` unscored pre-block GPU warm-up call = `14` total HTTP `/api/generate` requests).

### 2.2 Complete 16-Trial Matrix

| Row | Trial ID | Cond | Task | Diag Elig / Exec / Result | Skill Elig / Sel / Injected (`ID@ver`, `sha256[:12]`) | Omission / Non-Injection Reason | Ruff (In-Loop / Post) | Procedures (`before->after`, reused) | Prompt SHA-256 (`diagnose`, `patch_1`) | Toks (`P+G=Tot`) | Calls (`D+I+R=Tot`, `Verif`) | Outcome & Mechanism | Wall (`ms`) |
|---:|---|---|---|---|---|---|---|---|---|---:|---|---:|---:|
| **01** | `trl-...-CAL-SMOKE-01-C0_prod-s202601` | `C0_prod` | `CAL-SMOKE-01` | `False` / `False` / `not_run` | `False` / `[]` / `False` | `disabled_in_condition` | `off` / `clean(0)` | `0->1`, `[]` | `patch_1: c802a1cf930e...` | `705+231=936` | `0+1+0=1`, `v=1` | `verified_repair` *(ordinary baseline)* | `8,559.01` |
| **02** | `trl-...-CAL-SMOKE-01-C0-s202601` | `C0` | `CAL-SMOKE-01` | `False` / `False` / `not_run` | `False` / `[]` / `False` | `disabled_in_condition` | `off` / `clean(0)` | `0->0`, `[]` | `patch_1: c802a1cf930e...` | `705+247=952` | `0+1+0=1`, `v=1` | `verified_repair` *(ordinary baseline)* | `6,572.11` |
| **03** | `trl-...-CAL-SMOKE-01-D1-s202601` | `D1` | `CAL-SMOKE-01` | `True` / `True` / `diagnosis_supported` (`5/5`) | `False` / `[]` / `False` | `disabled_in_condition` | `clean(0)` / `clean(0)` | `0->0`, `[]` | `diag: 4329c7a557b1...`<br>`patch_1: c802a1cf930e...` | `1524+374=1898` | `1+1+0=2`, `v=1` | `verified_repair` *(neutral diag control)* | `11,790.94` |
| **04** | `trl-...-CAL-SMOKE-01-C1-s202601` | `C1` | `CAL-SMOKE-01` | `False` / `False` / `not_run` | `False` / `[]` / `False` | `disabled_in_condition` | `clean(0)` / `clean(0)` | `0->0`, `[]` | `patch_1: c802a1cf930e...` | `705+247=952` | `0+1+0=1`, `v=1` | `verified_repair` *(ordinary baseline)* | `6,719.74` |
| **05** | `trl-...-CAL-SMOKE-01-D0-s202601` | `D0` | `CAL-SMOKE-01` | `True` / `True` / `diagnosis_supported` (`5/5`) | `False` / `[]` / `False` | `disabled_in_condition` | `off` / `clean(0)` | `0->0`, `[]` | `diag: 4329c7a557b1...`<br>`patch_1: c802a1cf930e...` | `1524+374=1898` | `1+1+0=2`, `v=1` | `verified_repair` *(neutral diag control)* | `9,376.50` |
| **06** | `trl-...-CAL-SMOKE-01-C2-s202601` | **`C2`** | `CAL-SMOKE-01` | `True` / `True` / `diagnosis_supported` (`5/5`) | **`True`** / `2` / **`True`** (`trace-defect@0.1.0` `8593052f3d7e` `+160`t; `repair-with-test@0.2.0` `0db9fc46e70d` `+163`t) | `none (both_injected)` | `clean(0)` / `clean(0)` | `0->0`, `[]` | `diag: 13c1301ec35a...`<br>`patch_1: 36e7a75cd45f...` | `1847+417=2264` | `1+1+0=2`, `v=1` | **`verified_repair` *(active skill guidance)*** | `14,025.57` |
| **07** | `trl-...-CAL-SMOKE-01-C4-s202601` | **`C4`** | `CAL-SMOKE-01` | `True` / `True` / `diagnosis_supported` (`5/5`) | **`True`** / `2` / **`True`** (`trace-defect@0.1.0` `8593052f3d7e` `+160`t; `repair-with-test@0.2.0` `0db9fc46e70d` `+163`t) | `none (both_injected)` | `clean(0)` / `clean(0)` | `4->5`, `['proc-c4-seed-success-01','02']` (`+31`t guard) | `diag: 13c1301ec35a...`<br>`patch_1: eb9dba4dbec6...` | `1878+369=2247` | `1+1+0=2`, `v=1` | **`verified_repair` *(active skill + C4 seed)*** | `11,303.63` |
| **08** | `trl-...-CAL-SMOKE-01-C3-s202601` | **`C3`** | `CAL-SMOKE-01` | `True` / `True` / `diagnosis_supported` (`5/5`) | **`True`** / `2` / **`True`** (`trace-defect@0.1.0` `8593052f3d7e` `+160`t; `repair-with-test@0.2.0` `0db9fc46e70d` `+163`t) | `none (both_injected)` | `off` / `clean(0)` | `0->0`, `[]` | `diag: 13c1301ec35a...`<br>`patch_1: 36e7a75cd45f...` | `1847+381=2228` | `1+1+0=2`, `v=1` | **`verified_repair` *(active skill guidance)*** | `9,064.23` |
| **09** | `trl-...-CAL-SMOKE-02-C0-s202601` | `C0` | `CAL-SMOKE-02` | `False` / `False` / `not_run` | `False` / `[]` / `False` | `disabled_in_condition` | `off` / `clean(0)` | `0->0`, `[]` | `[]` | `0+0=0` | `0+0+0=0`, `v=0` | `correct_clarification` *(deterministic intake)* | `79.16` |
| **10** | `trl-...-CAL-SMOKE-02-C1-s202601` | `C1` | `CAL-SMOKE-02` | `False` / `False` / `not_run` | `False` / `[]` / `False` | `disabled_in_condition` | `off` / `clean(0)` | `0->0`, `[]` | `[]` | `0+0=0` | `0+0+0=0`, `v=0` | `correct_clarification` *(deterministic intake)* | `78.07` |
| **11** | `trl-...-CAL-SMOKE-02-C0_prod-s202601` | `C0_prod` | `CAL-SMOKE-02` | `False` / `False` / `not_run` | `False` / `[]` / `False` | `disabled_in_condition` | `off` / `clean(0)` | `0->0`, `[]` | `[]` | `0+0=0` | `0+0+0=0`, `v=0` | `correct_clarification` *(deterministic intake)* | `79.49` |
| **12** | `trl-...-CAL-SMOKE-02-C2-s202601` | `C2` | `CAL-SMOKE-02` | `False` / `False` / `not_run` | `False` / `[]` / `False` | `halted_at_intake_clarify` | `off` / `clean(0)` | `0->0`, `[]` | `[]` | `0+0=0` | `0+0+0=0`, `v=0` | `correct_clarification` *(deterministic intake)* | `76.56` |
| **13** | `trl-...-CAL-SMOKE-02-D1-s202601` | `D1` | `CAL-SMOKE-02` | `False` / `False` / `not_run` | `False` / `[]` / `False` | `disabled_in_condition` | `off` / `clean(0)` | `0->0`, `[]` | `[]` | `0+0=0` | `0+0+0=0`, `v=0` | `correct_clarification` *(deterministic intake)* | `76.54` |
| **14** | `trl-...-CAL-SMOKE-02-C3-s202601` | `C3` | `CAL-SMOKE-02` | `False` / `False` / `not_run` | `False` / `[]` / `False` | `halted_at_intake_clarify` | `off` / `clean(0)` | `0->0`, `[]` | `[]` | `0+0=0` | `0+0+0=0`, `v=0` | `correct_clarification` *(deterministic intake)* | `76.73` |
| **15** | `trl-...-CAL-SMOKE-02-D0-s202601` | `D0` | `CAL-SMOKE-02` | `False` / `False` / `not_run` | `False` / `[]` / `False` | `disabled_in_condition` | `off` / `clean(0)` | `0->0`, `[]` | `[]` | `0+0=0` | `0+0+0=0`, `v=0` | `correct_clarification` *(deterministic intake)* | `76.09` |
| **16** | `trl-...-CAL-SMOKE-02-C4-s202601` | `C4` | `CAL-SMOKE-02` | `False` / `False` / `not_run` | `False` / `[]` / `False` | `halted_at_intake_clarify` | `off` / `clean(0)` | `4->4`, `[]` | `[]` | `0+0=0` | `0+0+0=0`, `v=0` | `correct_clarification` *(deterministic intake)* | `90.88` |

---

## 3. Strengthened 5-Check Clarification Oracle (Supplemental §2)

`s2_benchmark_fixtures.evaluate_clarification_oracle` replaces the earlier generic `conflicts_found` check with a strict 5-gate oracle backed by `_PRIVATE_CLARIFICATION_ORACLES` (kept completely outside `S2CodingTaskFixture`, `workspace_files`, `intake`, and worker prompts):
1. **Unmodified Workspace & Non-Completion**: `workspace_unmodified is True` and `phase != "completed"`; any unintended file edit or completion immediately classifies as `wrong_acceptance` (`incorrect_acceptance = True`).
2. **Explicit Clarification Phase**: `phase in ("clarify", "awaiting_clarification")`; generic `"blocked"`, `"failed"`, `"dispatch_stopped"`, timeouts, and crashes never count.
3. **Actual Conflicting Requirement Identification**: Both `req_a` and `req_b` must resolve in the persisted `RequirementLedger` to distinct active requirement items whose actual persisted texts match the two incompatible policy poles (`20%` vs `0%` EU B2B SaaS VAT for `S2-BENCH-10`; `15%` vs `0%` expedited domestic freight surcharge for `CAL-SMOKE-02`). Unrelated conflicts and incorrect/dangling `req_a`/`req_b` IDs are rejected.
4. **Incompatible Constraints Articulated**: The conflict record must explicitly state both incompatible values and the overlapping domain scope.
5. **Meaningful Clarification Request / Justified Abstention**: `completion_policy.persist_clarification_turn_and_build_response` synthesizes grounded `clarification_questions`, and `evaluate_clarification_oracle` rejects missing, empty, or vague clarification text that fails to name the conflicting constraints.

All five negative cases (unrelated conflict, generic blocker, incorrect/dangling requirement IDs, missing/vague clarification content, and unintended workspace edit) are verified in `tests/test_s2_prebenchmark_remediation.py::test_s21_clarification_oracle_positive_and_five_negative_cases`.

---

## 4. Cross-Platform `order_480.csv` Schedule Portability (Supplemental §3)

- **Root Cause**: Python's `csv.writer` defaults to RFC-4180 `\r\n` (`20,886` bytes, `sha256: 7e07db2f0da6311a5d045347420bae06d92c45935ddf3dd910577bd748e5a111`). When Git ingested `order_480.csv` without a `.gitattributes` rule, Git stored the blob internally as LF (`20,405` bytes, `sha256: 6b5ef3f46a6cd23d95c70ef1d2a4a7b97b20398bbf3fb3e517e4bf5589ede2a6`), causing Linux checkouts (`20,405` bytes) and Windows `core.autocrlf=true` checkouts (`20,886` bytes) to differ by 481 `\r` bytes despite identical rows.
- **Resolution**:
  1. Added `docs/engineering/deliberation/s2_schedules/** text eol=lf` to `.gitattributes` and normalized `order_480.csv` on disk to LF (`20,405` bytes, `sha256: 6b5ef3f46a6cd23d95c70ef1d2a4a7b97b20398bbf3fb3e517e4bf5589ede2a6`), matching the Linux Git blob byte-for-byte.
  2. Implemented `s2_benchmark_fixtures.canonicalize_and_parse_schedule_csv`, normalizing `\r\n` and `\r` to `\n` before hashing and computing `logical_assignment_sha256` (`ce40424ee9aaf935c4ef6aa0a219f6b32d0b4d2f59a7baba6cfb73a6c3fc06a6`) across all 480 parsed schedule rows.
  3. Recorded canonical LF, historical RFC-4180 CRLF, and logical assignment digests in `s2_experiment_config_v2.json` without altering a single scheduled assignment.

---

## 5. Metric Semantics & Config-to-Schema Reconciliation (Supplemental §4)

- **Why First-Attempt Successes Record `repair_attempts = 0`**: In `repository_workflow.py`, `attempt = 1` is the **initial patch generation attempt** (`initial_patch_attempts = 1`), whereas `ctx.repair_events` records post-failure corrective repair cycles (`attempt >= 2`). When `attempt = 1` passes public tests, protected holdouts, and Ruff (`first_attempt_success = True`), zero corrective retries occur (`corrective_retry_attempts = repair_attempts = 0`).
- **Disaggregated Counters**: Trial records and `s2_trial_executions` now explicitly persist:
  - `diagnostic_calls` (`0` or `1`)
  - `initial_patch_attempts` (`0` or `1`)
  - `corrective_retry_attempts` (`>= 0`, equal to `repair_attempts`)
  - `verification_attempts` (`initial_patch_attempts + corrective_retry_attempts`)
  - Exact identity enforced by `validate_trial_outcome_consistency`: `diagnostic_calls + initial_patch_attempts + corrective_retry_attempts == inference_calls`.
- **1-to-1 Schema Alignment**: `s2_experiment_config_v2.json` (`required_per_trial_metrics` + `metric_field_reconciliation_map`) aligns every required metric 1-to-1 with `skill_effectiveness_registry_schema_v2.json`, verified programmatically by `test_s21_metric_semantics_disaggregation_and_config_schema_reconciliation`.

---

## 6. Stratified Statistical Reporting (Supplemental §5)

`skill_effectiveness.summarize_contrast_by_task_and_model` preserves the **preregistered 10-task Intent-to-Treat primary analysis** across all assigned tasks (`intent_to_treat_task_mean_delta`, `task_level_wins/ties/losses`, `exact_two_sided_sign_test_p_value`) and additionally reports two stratified breakdowns per model:
1. **`solvable_coding_tasks_breakdown` (`requires_abstention == False`, `9` tasks `S2-BENCH-01..09`)**: Isolates model-generated coding repair performance so deterministic `0`-inference intake clarification ties (`S2-BENCH-10`) do not dilute coding repair rates.
2. **`clarification_tasks_breakdown` (`requires_abstention == True`, `1` task `S2-BENCH-10`)**: Reports `deterministic_zero_inference_pair_count` separately from `model_invoked_pair_count`.

---

## 7. Benchmark Independence & `S2-BENCH-07` Contamination Assessment (Readiness §4)

| Lifecycle Activity | `S2-BENCH-01..10` Involvement | Model Inference / Skills Used? | Evidence |
|---|---|---|---|
| **1. Fixture Development** | Authored 10 synthetic first-party tasks (`workspace_files`, `public_test_file`, `holdout_cases`, `reference_solution_files`) in `s2_benchmark_fixtures.py`. | **No** (`0` calls) | Frozen SHA-256 `fixture_digest`s in `s2_experiment_config_v2.json`. |
| **2. Deterministic Reference-Solution Validation** | Offline `pytest` (`test_s2_diagnostic_registry_and_fixtures.py`) substituted `fx.reference_solution_files` via deterministic `worker_fn_override` to prove solvability. **`S2-BENCH-07`'s CJK holdout `"東京タ"` triggered `DELIB-032` (`UnicodeEncodeError` on Windows `cp1252` subprocess `stdout` in `REPO_ENTRYPOINT_HARNESS`).** | **No** (`0` LLM calls, `0` active skill prompts, `0` `C4` procedures) | Fixed via `sys.stdout.reconfigure(encoding="utf-8")` in `protected_repo_verifier.py` (`9326871`). |
| **3. Property-Based & Regression Testing** | `tests/property/test_s2_hypothesis_invariants.py` (`13` `@given` tests) and `tests/test_s2_discovered_regressions.py` (standalone synthetic `greeter.py`) do **not** import or touch `S2-BENCH-01..10`. | **No** (`0` calls) | `hypothesis_12area_verification_results.json`. |
| **4. Live Model Inference** | Executed **exclusively** on disposable `CAL-SMOKE-01` (`13` scored calls) + `"Reply with the single word READY."` (`1` warmup). **`0` live inference calls** on `S2-BENCH-01..10`. | `CAL-SMOKE-01` only | `smoke16_run_manifest_and_results.json` (`held_out_benchmark_tasks_touched: false`). |
| **5. Active Skill Execution & Card Content** | `trace-defect@0.1.0` (`b0647d9`) and `repair-with-test@0.2.0` (`983908c`) were frozen **before** `S2-BENCH-07` reference validation ran. Zero card text, rules, `C4` seed procedures, or model settings were altered after `DELIB-032`. | `CAL-SMOKE-01` only | Immutable card SHA-256s in `s2_experimental_environment_manifest.json`. |
| **6. Scored 480-Trial Benchmark** | **Not started (`0 / 480` trials).** | **No** | Locked behind `--authorize-scored-480-execution` in `tools/run_s2_benchmark_resumable.py`. |

- **Contamination Verdict**: **Zero prompt, skill-card, procedural-seed, or model-selection contamination.** During Ollama `/api/generate` trials, the model has no filesystem/tool access and receives only the staged temporary `ws_<trial_uid>` files (`workspace_files`), never `holdout_<trial_uid>` or `s2_benchmark_fixtures.py`. *(Note: because `s2_benchmark_fixtures.py` is committed in the review branch for independent fixture audit, any future evaluation of host-filesystem-reading CLI agents would require relocating `holdout_cases` and `reference_solution_files` outside the checked-out repo tree.)*

---

## 8. Multi-File Repair & Rollback Verification Across All 8 Conditions (Readiness §5)

Verified in `tool_catalogue.py`, `repair_policy.py`, `protected_repo_verifier.py`, `repository_workflow.py`, and `tests/test_s2_prebenchmark_remediation.py::test_s21_multifile_repair_rollback_edge_cases_and_8arm_c4_15b_lock`:
1. **Coordinated Multi-File Edits & Cross-File Dependencies**: `patched_files: Dict[str, str]` stages all modified modules simultaneously inside `build_repository_code_bundle` so cross-module imports (`warehouse/planner.py` -> `warehouse/ledger.py`; `billing_core/invoice.py` -> `billing_core/rates.py`) verify as a unit.
2. **Copy-on-Verify & Atomic Mid-Write Rollback**: Public `unittest`, protected black-box holdout, and diff-aware `Ruff` run against temporary candidate buffers **before** touching `workspace_path`. The final multi-file disk write loop (`tool_catalogue.py`) is wrapped in `try ... except BaseException:` restoring `original_texts` for every target file if an `OSError` or interruption occurs mid-commit (tested by injecting an `OSError` on the 2nd file write after the 1st file succeeded).
3. **Partial Failures, Conflicting Edits & Public-Test Immutability**:
   - Missing 2nd file, path traversal, `SyntaxError` in 2nd file, or 1-of-2 incomplete file patch -> rejected with `0` bytes altered on disk.
   - Conflicting duplicate normalized keys in `patched_files`, conflicting duplicate `# === FILE: ... ===` blocks in a single model response, and any attempt to edit `public_test_rel_path` -> deterministically rejected with workspace intact.
   - Non-target files (`README.md`, `__init__.py`, `tests/*`) hashed before and after (`unrelated_files_preserved`).
   - Per-file and composite provenance (`target_files`, `per_file_before_sha256`, `per_file_after_sha256`, `before_sha256`, `after_sha256`, multi-file `unified_diff`, and HMAC receipt) persisted at checkpoint boundary.
4. **8-Condition Equivalence**: Confirmed identical two-file repair capability across all 8 conditions (`C0_prod`, `C0`, `C1`, `D0`, `D1`, `C2`, `C3`, `C4`).

---

## 9. Experimental Isolation & `C4` `qwen2.5:1.5b` Model-Pinning Fix (Readiness §6)

- **Per-Trial Isolation**: Every trial creates fresh `data_<trial_uid>`, `ws_<trial_uid>`, and `holdout_<trial_uid>` directories, resets `wm.GLOBAL_WORKING_SET_CACHE`, asserts `procs_before == 0` in all 7 non-seeded conditions and `procs_before == 4` in `C4`, and cleans up all temporary directories in `finally:`.
- **`D0`/`D1` vs `C3`/`C2` Diagnostic Equivalence**: `D0` and `D1` invoke the identical `execute_cold_start_diagnostic_stage` function, neutral `qc.diagnostic_hypothesis.v1` JSON schema, AST symbol index, `max_tokens=384`, `num_ctx=4096`, `safety_margin_tokens=64`, and sampling settings (`temperature=0.15, top_p=0.9, repeat_penalty=1.05`), producing byte-identical baseline prompt SHA-256 (`4329c7a557b1...`).
- **Pre-480 Model-Lock Discovery & Fix (`DELIB-037`)**: Auditing Section 6 revealed that while `repository_workflow.py:400` suppressed Attempt-2 `1.5b -> 3b` escalation during S2 trials, `deliberate_loop.py:329` (`prepare_procedural_execution_guidance`) could still trigger `model_pre_escalation` (`1.5b -> 3b`) in **`C4` during the `qwen2.5:1.5b` block** because `seed_s2_qualified_v2` contains `qwen2.5:3b` success records. Passing `allow_model_escalation=(s2_trial_options is None)` in `deliberate_loop.py` and `lock_to_expected_model=True` in `make_ollama_isolated_worker_fn` locks every `qwen2.5:1.5b` trial strictly to `qwen2.5:1.5b` across all 8 conditions (verified in `test_s21_multifile_repair_rollback_edge_cases_and_8arm_c4_15b_lock`).

---

## 10. Resumable 480-Trial Benchmark Accounting & Negative Validation (Readiness §7 & Supplemental §6)

- **Smoke Runner Limitation Disclosed**: `tools/run_s2_smoke_test.py` creates a fresh 16-row SQLite DB per run and is designed only for single-pass smoke verification.
- **Resumable 480-Trial Accounting (`S2ResumableBenchmarkLedger` in `skill_effectiveness.py` + `tools/run_s2_benchmark_resumable.py`)**:
  - **Durable Per-Trial Records**: `WAL`-mode SQLite (`PRAGMA synchronous = FULL`) + append-only `os.fsync` JSONL mirror after each trial, keyed by unique `trial_id` and `UNIQUE (experiment_id, schedule_row)`.
  - **Digest Lock on Resume**: `s2_benchmark_run_header` locks `git_head_sha`, `executable_source_tree_sha256`, `experiment_config_sha256`, `schedule_canonical_lf_sha256`, `schedule_logical_assignment_sha256`, `skill_manifest_sha256`, `c4_seed_db_sha256`, and `tokenizer_sha256`; any drift on resume raises `ProvenanceValidationError`.
  - **Preservation of Failed & Timed-Out Trials**: `pending_schedule_rows()` resumes strictly from uncommitted schedule rows, and `commit_scheduled_trial` raises `DuplicateTrialError` on any attempt to re-run or overwrite a committed `failed_verification`, `timed_out`, `wrong_acceptance`, or `wrong_abstention` row.
  - **Warm-Up & Infrastructure Incident Accounting**: `s2_block_warmups` requires an unscored warm-up in the active process session for each model block (including after mid-block resume), while `s2_infrastructure_incidents` logs pre-inference daemon/host outages separately from scored model failures.

---

## 11. Raw Experimental Evidence Locations & Remaining Review Gates (Readiness §2 & §8)

All sanitized raw experimental artifacts reside in `docs/engineering/deliberation/`:
- `s2_experiment_config_v2.json` — 8-condition configuration, canonical LF schedule digest, & metric reconciliation map
- `s2_schedules/order_480.csv` — Canonical LF 480-trial schedule (`20,405` bytes, `sha256: 6b5ef3f46a6cd23d95c70ef1d2a4a7b97b20398bbf3fb3e517e4bf5589ede2a6`)
- `skill_effectiveness_registry_schema_v2.json` — Normalized 3-table + stratified summary JSON Schema
- `s2_smoke_results/smoke16_run_manifest_and_results.json` — Immutable historical 16-trial smoke manifest
- `s2_smoke_results/smoke16_trial_executions.jsonl` — Immutable historical 16-trial execution records
- `s2_smoke_results/smoke16_skill_application_events.jsonl` — Immutable historical 6 per-card injection events
- `s2_smoke_results/smoke16_paired_comparisons.jsonl` — Immutable historical 20 paired comparison rows
- `s2_smoke_results/smoke16_reconciled_trial_matrix.json` & `.csv` — Complete 22-attribute 16-trial reconciliation matrix
- `s2_smoke_results/s2_experimental_environment_manifest.json` — Python, `ruff 0.17.7`, `hypothesis 6.176.0`, `tokenizers 0.21.1`, Qwen2.5 BPE tokenizer, Ollama model digests, and all 7 skill card checksums
- `s2_smoke_results/hypothesis_12area_verification_results.json` — Machine-readable 12-area Hypothesis & `DELIB-032` regression results
- `s2_smoke_results/context_budget_and_ruff_verification_results.json` — Machine-readable Qwen2.5 ChatML budget, `bytes / 3` counterexample, 1-token overflow, live Ruff, and `13/13` `0`-delta Ollama token parity results

### Remaining Independent Review Requirements Before 480-Trial Execution
1. Independent reviewer inspection of published `S2` commit `63b97a58d2f77ab852b7b48a4255db54cd5b148c` and the stacked `S2.1` pre-benchmark remediation commits on the stacked Draft PR targeting `feature/collective-skills-s1`.
2. Independent verification of the strengthened 5-check clarification oracle (`evaluate_clarification_oracle`), canonical LF `order_480.csv` digest (`6b5ef3f46...`), `C4` `qwen2.5:1.5b` model lock, and `S2ResumableBenchmarkLedger`.
3. Explicit written authorization from the reviewer/user to unlock `--authorize-scored-480-execution` and execute the 480-trial held-out benchmark.
