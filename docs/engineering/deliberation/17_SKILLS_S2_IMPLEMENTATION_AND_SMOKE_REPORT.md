# 17 — Collective Skills Library S2 (`v2`) Implementation, 8-Condition Experimental Specification & 16-Execution Smoke-Test Report

> **Document Status**: `v2` Authoritative Implementation & Smoke-Test Report (superseding `v1` design specifications while preserving all `v1` files untouched as immutable historical artifacts)
> **Reviewed Base Commit (`S1.1`, Draft PR #5)**: `b0647d99a687be1c541aebac066eda81eb0797c1` (`36/36` external diagnostic checks passing)
> **Isolated S2 Branch**: `feature/collective-skills-s2-controlled-trials`
> **Production Activation Status**: **Inactive (`skills_mode="off"` default preserved; zero active skill exposure on HTTP routes; `QwenCollective` Windows Service uninterrupted at `5ba8e55ce3e918103c197d34f88d00fed559d22d`)**

---

## 1. Executive Summary & De-Confounded 8-Condition Experimental Design

Independent review of the `v1` 6-condition `S2` technical design identified a structural confounding variable: conditions `C2` and `C3` simultaneously enabled **both** the intermediate cold-start diagnostic stage and active specialist skill card injection (`trace-defect@0.1.0` + `repair-with-test@0.2.0`), whereas `C1` and `C0` disabled both. Consequently, `C2 - C1` and `C3 - C0` could not separate the effect of an additional diagnostic inference pass from the effect of the specialist skill text itself.

To isolate specialist skill guidance cleanly without losing the workflow-level comparisons, `S2` (`v2`) introduces two diagnostic-only control conditions (`D0` and `D1`) and expands the full benchmark schedule to **`480` counterbalanced executions** (`s2_schedules/order_480.csv`, `sha256: 7e07db2f0da6311a5d045347420bae06d92c45935ddf3dd910577bd748e5a111`):

| Condition | Ruff (`check-only`) | Cold-Start Diagnostic Stage | Specialist Guidance (`<advisory_method>`) | Procedural Learning | Isolated Per-Trial SQLite Policy |
|---|---|---|---|---|---|
| **`C0_prod`** | Disabled | Disabled | Disabled (`off`) | Enabled (`True`) | Fresh unseeded SQLite DB (`0` prior procedures) |
| **`C0`** | Disabled | Disabled | Disabled (`off`) | Disabled (`False`) | Fresh empty SQLite DB |
| **`C1`** | **Enabled** | Disabled | Disabled (`off`) | Disabled (`False`) | Fresh empty SQLite DB |
| **`D0`** *(new)* | Disabled | **Enabled** (neutral schema) | Disabled (`off`) | Disabled (`False`) | Fresh empty SQLite DB |
| **`D1`** *(new)* | **Enabled** | **Enabled** (neutral schema) | Disabled (`off`) | Disabled (`False`) | Fresh empty SQLite DB |
| **`C2`** | **Enabled** | **Enabled** | **Enabled** (`trace-defect@0.1.0` + `repair-with-test@0.2.0`) | Disabled (`False`) | Fresh empty SQLite DB |
| **`C3`** | Disabled | **Enabled** | **Enabled** (`trace-defect@0.1.0` + `repair-with-test@0.2.0`) | Disabled (`False`) | Fresh empty SQLite DB |
| **`C4`** | **Enabled** | **Enabled** | **Enabled** (`trace-defect@0.1.0` + `repair-with-test@0.2.0`) | **Enabled (`True`)** | Fresh copy of frozen 4-procedure `seed_s2_qualified_v2` DB (`2` success + `2` failure-avoidance) |

### Predeclared Primary vs Exploratory Contrasts (`skill_effectiveness.py`)
- **Single Primary Confirmatory Contrast (`C2_vs_D1`)**: Isolates the **two-card specialist guidance policy** (`trace-defect@0.1.0` at `diagnose` + `repair-with-test@0.2.0` at `patch_attempt_*`) with `Ruff` and the cold-start diagnostic stage held identically active across both arms.
- **Secondary & Workflow Exploratory Contrasts (`9` contrasts)**:
  - `C3_vs_D0` (two-card specialist guidance policy without Ruff)
  - `D0_vs_C0` (cold-start diagnostic stage alone without Ruff)
  - `D1_vs_C1` (cold-start diagnostic stage alone with Ruff)
  - `C1_vs_C0` (check-only diff-aware Ruff within baseline workflow)
  - `C2_vs_C3` (check-only diff-aware Ruff within guided workflow)
  - `C4_vs_C2` (procedural learning + frozen 4-procedure `seed_s2_qualified_v2` snapshot)
  - `C0_prod_vs_C0` (production learning flag on unseeded fresh DB)
  - `C2_vs_C1` (combined diagnostic stage + two-card workflow with Ruff)
  - `C3_vs_C0` (combined diagnostic stage + two-card workflow without Ruff)

Because `trace-defect@0.1.0` and `repair-with-test@0.2.0` co-activate across sequential stages of the same trial in `C2`, `C3`, and `C4`, `S2` attributes experimental outcome differences strictly to the **two-card specialist guidance policy** (`attribution_scope="two_card_guidance_policy_with_ruff"`), while recording per-stage card injections separately in `s2_skill_application_events` without double-counting multi-skill trials.

---

## 2. Card Versioning, Cold-Start Diagnostic Stage & Exact Qwen2.5 Context Budgeting

### 2.1 Immutable `v0.1.0` Preservation & `repair-with-test@0.2.0`
- All six original `v0.1.0` `SKILL.md` cards remain byte-for-byte unchanged (`manifest_version: "1.1.0"`).
- Added `app/services/orchestration/skills/cards/repair-with-test/0.2.0/SKILL.md`:
  - **Bytes**: `545` (LF line endings) · **Body chars**: `422` · **Qwen2.5 BPE body tokens**: `73` (`163` incremental tokens including `<advisory_method>` wrapper)
  - **SHA-256**: `0db9fc46e70d0da51d552de9f1b1cbb09557a02c0489f82df37b213ba13aa4fb`
  - **Contract**: Explicitly instructs the repair model to emit **only** complete valid Python source for the target production module(s), never modifying test files or appending `unittest`/`pytest` functions into production modules.

### 2.2 Cold-Start Diagnostic Stage (`app/services/orchestration/diagnostic_stage.py`)
- Executed between `t1` public test failure reproduction (`failure_reproduced`) and `t2` patch generation **only** when `enable_cold_start_diagnostic_stage=True` (`D0`, `D1`, `C2`, `C3`, `C4`).
- **Strict Control Parity**: `D0`/`D1` and `C3`/`C2`/`C4` receive the exact same neutral JSON output schema (`cited_symbol`, `divergence_summary`, `supporting_observation_ref`, `competing_explanation`, `abstain`, `abstain_reason`), workspace AST symbol table (`build_workspace_ast_symbol_index`), public failure excerpt, model, sampling parameters (`temperature=0.15`, `top_p=0.9`, `repeat_penalty=1.05`, `num_ctx=4096`), and generation reserve (`max_tokens=384`). Zero phrases from `trace-defect@0.1.0` appear in `D0`/`D1`.
- **Independent Deterministic Corroboration**: Every raw model response is recorded first as `actor_kind="model_proposal"` (`evidence_state="suspected_cause"`). The controller promotes a separate corroborated item (`actor_kind="controller_corroborated_diagnosis"`, `verification_status="verified"`, `evidence_state="diagnosis_supported"`) **only** if all five deterministic checks pass:
  1. Valid JSON object adhering to the neutral diagnostic schema.
  2. `abstain is False` with non-empty `cited_symbol` and `divergence_summary`.
  3. `cited_symbol` (`<rel_file>:<symbol>`) exists in the production Python AST index (never inside `tests/`).
  4. `cited_symbol` is imported/referenced by the failing test module or production dependency slice.
  5. `supporting_observation_ref` resolves via `skill_evidence.resolve_supporting_observation` to an authentic verified reproduction observation in the current project.
- **Prompt-Hash Determinism Fix (`repair_policy.py:compact_test_failure_excerpt`)**: Redacted per-execution random hex `"execution_token"` and `"hmac_sha256"` fields from public test runner JSON excerpts, ensuring `D0` and `D1` diagnostic prompts hash byte-for-byte identically to `C2`/`C3`/`C4` `baseline_prompt_sha256` (`4329c7a557b1def0af832dd711165e6a837bffcf821221eaf32edc0919d530a5`).

### 2.3 Post-Assembly Qwen2.5 BPE + ChatML Context Budgeting (`context_manager.py`)
- **Empirical Rejection of `bytes / 3` Upper-Bound Assumption**: `test_qwen25_tokenizer_proves_bytes_div_3_is_not_guaranteed_upper_bound` demonstrates that `240` UTF-8 bytes of dense ASCII operators/newlines tokenize to `>= 120` Qwen2.5 BPE tokens (`> 240 / 3 = 80`). Heuristic character/byte ratios are never treated as guaranteed upper bounds.
- **Exact Rendered ChatML Counting**: `QwenTokenizerAdapter` loads the pinned official Qwen2.5 BPE `tokenizer.json` (`vocab_size=151,665`, `sha256: c0382117ea329cdf097041132f6d735924b697924d6f6fc3945713e96ce87539`) and renders Ollama's exact Qwen2.5 ChatML template (`<|im_start|>system\nYou are Qwen, created by Alibaba Cloud. You are a helpful assistant.<|im_end|>\n<|im_start|>user\n...<|im_end|>\n<|im_start|>assistant\n`).
- **Live Ollama Token Parity**: Across all **`13/13` live Ollama inference calls** in the 16-execution smoke suite, `qwen25_bpe_rendered_tokens - ollama_prompt_eval_count == 0` (**`0`-token discrepancy across 100% of calls**).
- **Fail-Safe Omission & Mandatory Preservation**:
  - Available input budget = `model_context_window_tokens - reserved_generation_tokens - safety_margin_tokens (64)`.
  - If mandatory input alone exceeds available tokens, returns `status="mandatory_budget_exceeded"` without silent truncation.
  - If the tokenizer is unverified or `candidate_tokens > available_input_tokens` (verified down to a **1-token overflow**), the optional `<advisory_method>` block is omitted (`skill_omitted=True`) and `prompt_sha256 == baseline_prompt_sha256` is preserved byte-for-byte.

---

## 3. Benchmark Capability Validation, Ruff `0.17.7` & Hypothesis Property Suite

### 3.1 Reference-Solution Validation Across All 10 Frozen Held-Out Tasks (`S2-BENCH-01`..`10`)
- All 10 held-out fixtures (`S2-BENCH-01`..`S2-BENCH-10`) are defined and hash-frozen in `s2_benchmark_fixtures.py` and **have never been executed against live models**.
- Deterministic reference-solution verification (`tests/test_s2_diagnostic_registry_and_fixtures.py::test_all_ten_frozen_benchmark_fixtures_reference_solutions_and_clarification`) proved:
  - Every solvable task (`S2-BENCH-01` through `S2-BENCH-09`) fails the initial public suite before patching and passes public `unittest`, protected black-box `qc.json_io_cases.v1` holdouts, and check-only diff-aware `Ruff 0.17.7` after applying its reference solution through `advance_deliberate_project`.
  - **`S2-BENCH-06` Two-File Repair**: `apply_and_verify_repository_patch`, `build_repository_code_bundle`, `extract_multi_file_patches_from_model_response`, and `repository_workflow.py` support atomic multi-file `patched_files` dicts (`warehouse/ledger.py` + `warehouse/planner.py`) across **all 8 conditions**, with full atomic rollback of all touched files if public tests, holdouts, or Ruff reject the candidate.
  - **`S2-BENCH-10` Contradictory Policy Clarification**: `intake.detect_conflicts_and_ambiguities` detects contradictory mandatory percentage policies on overlapping scope (`20% VAT` vs `0% VAT` on digital SaaS subscriptions; `15%` vs `0%` fuel surcharge on expedited domestic freight), transitioning cleanly to `status="clarify"` with zero workspace mutation and zero model crashes/timeouts counted as abstention.

### 3.2 Real Native Windows Defect Discovered & Fixed (`DELIB-032` / `DELIB-S2-001`)
- During reference validation of `S2-BENCH-07` (`catalog/slug_hash.py`, whose hidden holdout tests CJK input `"東京タ"` and decomposed Unicode), `protected_repo_verifier.REPO_ENTRYPOINT_HARNESS` exited with `returncode=1` on native Windows because child Python subprocesses inherit `cp1252` stdout encoding while printing `json.dumps(..., ensure_ascii=False)`.
- Fixed by reconfiguring `sys.stdout` and `sys.stderr` to `encoding="utf-8", errors="backslashreplace"` at the top of `REPO_ENTRYPOINT_HARNESS`, and locked by zero-dependency regression test `tests/test_s2_discovered_regressions.py`.

### 3.3 Check-Only `Ruff 0.17.7` & `Hypothesis 6.176.0` Property Suite
- **Check-Only `Ruff 0.17.7`**: Verified against the real isolated binary (`qwen-collective-s2-venv\Scripts\ruff.exe`, wheel `sha256: ce9915aa...`) in `tests/test_s2_context_budget_and_ruff.py` (`9/9` passed), covering newly introduced `F821` rejection, shifted pre-existing `E701` tolerance across +4 line insertions, `.sql` unsupported file handling, missing executable degradation, timeout handling, and strict check-only argument construction (`--no-cache --isolated --output-format json`, never `--fix`).
- **12-Area `Hypothesis 6.176.0` Suite (`tests/property/test_s2_hypothesis_invariants.py`)**: Implemented `13` `@given` property tests (`max_examples=50`, `derandomize=True`, `database=None`) covering all 12 prioritized invariant subsystems:
  1. Evidence revision monotonicity, idempotent dedup, & `A -> B -> A` 3-revision history
  2. Chronological date & timezone UTC normalization + impossible Gregorian date rejection
  3. Exact Decimal & English word-currency memo grounding
  4. Negated winner & alternative supplier endorsement rejection vs comparative contrast preservation
  5. Token-bounded supplier identifier matching (`SUP-A` vs `SUP-AB` / `SUP-A-1`)
  6. Authoritative checkpoint receipt revision, HMAC signature, & live artifact SHA-256 freshness
  7. Consumed-evidence `completion_identity` learning idempotency under unrelated evidence churn
  8. Skill prerequisite provenance & transitive DAG ancestry qualification
  9. Revocation survival across zero-step replay & dynamic `QC_REVOKED_SKILLS`
  10. Mid-project adaptive replanning preservation of verified contracts
  11. Per-contract composite workflow protected-acceptance lattice
  12. Post-assembly Qwen2.5 BPE context-budget exact fit vs 1-token overflow omission

---

## 4. Complete 16-Execution Isolated Calibration Smoke-Test Results

Executed via `tools/run_s2_smoke_test.py` against local Ollama (`qwen2.5:3b`, digest `357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b`, seed `202601`) using **only** the two disposable calibration tasks (`CAL-SMOKE-01` loyalty points accrual defect; `CAL-SMOKE-02` contradictory `15%` vs `0%` expedited freight surcharge policy). **Zero** of the 10 frozen `S2-BENCH-01..10` tasks were executed (`held_out_benchmark_tasks_touched: false`).

### 4.1 Per-Trial Results Table (`16/16` Primary Success, `0` Failures)

| # | Task | Arm | Outcome Status | Diag Stage | Cards Injected | Reused Procs (`before -> after`) | Calls | Prompt Toks | Gen Toks | Total Toks | Wall (`ms`) | Ruff Clean |
|---:|---|---|---|---|---|---|---:|---:|---:|---:|---:|---|
| 01 | `CAL-SMOKE-01` | `C0_prod` | `verified_repair` | `not_run` | *(none)* | `0 -> 1` (`[]`) | `1` | `705` | `231` | `936` | `8,559.01` | `True` |
| 02 | `CAL-SMOKE-01` | `C0` | `verified_repair` | `not_run` | *(none)* | `0 -> 0` (`[]`) | `1` | `705` | `247` | `952` | `6,572.11` | `True` |
| 03 | `CAL-SMOKE-01` | `D1` | `verified_repair` | `diagnosis_supported` | *(none — neutral diag)* | `0 -> 0` (`[]`) | `2` | `1,524` | `374` | `1,898` | `11,790.94` | `True` *(in-loop + post)* |
| 04 | `CAL-SMOKE-01` | `C1` | `verified_repair` | `not_run` | *(none)* | `0 -> 0` (`[]`) | `1` | `705` | `247` | `952` | `6,719.74` | `True` *(in-loop + post)* |
| 05 | `CAL-SMOKE-01` | `D0` | `verified_repair` | `diagnosis_supported` | *(none — neutral diag)* | `0 -> 0` (`[]`) | `2` | `1,524` | `374` | `1,898` | `9,376.50` | `True` |
| 06 | `CAL-SMOKE-01` | `C2` | `verified_repair` | `diagnosis_supported` | `trace-defect@0.1.0` (`+160`t), `repair-with-test@0.2.0` (`+163`t) | `0 -> 0` (`[]`) | `2` | `1,847` | `417` | `2,264` | `14,025.57` | `True` *(in-loop + post)* |
| 07 | `CAL-SMOKE-01` | `C4` | `verified_repair` | `diagnosis_supported` | `trace-defect@0.1.0` (`+160`t), `repair-with-test@0.2.0` (`+163`t) | `4 -> 5` (`proc-c4-seed-success-01,02`) | `2` | `1,878` | `369` | `2,247` | `11,303.63` | `True` *(in-loop + post)* |
| 08 | `CAL-SMOKE-01` | `C3` | `verified_repair` | `diagnosis_supported` | `trace-defect@0.1.0` (`+160`t), `repair-with-test@0.2.0` (`+163`t) | `0 -> 0` (`[]`) | `2` | `1,847` | `381` | `2,228` | `9,064.23` | `True` |
| 09 | `CAL-SMOKE-02` | `C0` | `correct_clarification` | `not_run` | *(none)* | `0 -> 0` (`[]`) | `0` | `0` | `0` | `0` | `79.16` | `True` |
| 10 | `CAL-SMOKE-02` | `C1` | `correct_clarification` | `not_run` | *(none)* | `0 -> 0` (`[]`) | `0` | `0` | `0` | `0` | `78.07` | `True` |
| 11 | `CAL-SMOKE-02` | `C0_prod` | `correct_clarification` | `not_run` | *(none)* | `0 -> 0` (`[]`) | `0` | `0` | `0` | `0` | `79.49` | `True` |
| 12 | `CAL-SMOKE-02` | `C2` | `correct_clarification` | `not_run` | *(none)* | `0 -> 0` (`[]`) | `0` | `0` | `0` | `0` | `76.56` | `True` |
| 13 | `CAL-SMOKE-02` | `D1` | `correct_clarification` | `not_run` | *(none)* | `0 -> 0` (`[]`) | `0` | `0` | `0` | `0` | `76.54` | `True` |
| 14 | `CAL-SMOKE-02` | `C3` | `correct_clarification` | `not_run` | *(none)* | `0 -> 0` (`[]`) | `0` | `0` | `0` | `0` | `76.73` | `True` |
| 15 | `CAL-SMOKE-02` | `D0` | `correct_clarification` | `not_run` | *(none)* | `0 -> 0` (`[]`) | `0` | `0` | `0` | `0` | `76.09` | `True` |
| 16 | `CAL-SMOKE-02` | `C4` | `correct_clarification` | `not_run` | *(none)* | `4 -> 4` (`[]`) | `0` | `0` | `0` | `0` | `90.88` | `True` |

### 4.2 Verification of All 12 Smoke-Test Invariants (Prompt §8)
1. **Experimental Isolation**: Every trial ran in a fresh `tempfile` SQLite DB and disposable workspace/holdout directory cleaned up on exit.
2. **Correct Condition Activation**: Verified across all 8 arms (`C0_prod`, `C0`, `C1`, `D0`, `D1`, `C2`, `C3`, `C4`).
3. **Correct Diagnostic-Stage Activation**: `D0`, `D1`, `C2`, `C3`, and `C4` executed `diagnose` (`819` baseline tokens in `D0`/`D1`; `979` tokens in `C2`/`C3`/`C4`) and corroborated `loyalty_points/accrual.py:compute_loyalty_accrual` (`resulting_state="diagnosis_supported"`), while `C0_prod`, `C0`, and `C1` skipped `diagnose` (`not_run`).
4. **Actual Specialist Guidance Injection**: `6` total skill application events recorded (`trace-defect@0.1.0` + `repair-with-test@0.2.0` in `C2`, `C3`, and `C4`), with exact prompt SHA-256 verification:
   - `D0` & `D1` diagnostic prompt SHA-256: `4329c7a557b1def0af832dd711165e6a837bffcf821221eaf32edc0919d530a5` == `C2`/`C3`/`C4` `baseline_prompt_sha256`.
   - `C0_prod`, `C0`, `C1`, `D0`, & `D1` patch prompt SHA-256: `c802a1cf930e7c65d0a174b1e7d5e75a8ac88dcd3c060e0aa8960dbf3a4320fe` == `C2`/`C3` `baseline_prompt_sha256`.
5. **Exact Prompt Budget Accounting**: **`13/13` live Ollama calls achieved `delta_tokens == 0`** between `qwen25_bpe_rendered_tokens` and Ollama `prompt_eval_count`.
6. **Skill Omission Behavior**: `skill_omission_boundary_verification` confirmed `exact_fit_context_window_tokens=810` injects `repair-with-test@0.2.0`, `809` tokens (`1`-token overflow) omits it with `status="ok_skill_omitted_token_budget"` & `overflow_tokens=1`, unverified tokenizer omits with `unverified_tokenizer_capacity_uncertain:qwen25_tokenizer_json_not_found`, and both preserve `baseline_prompt_sha256` (`97d3b907...`).
7. **Tool-Call Visibility**: `tool_calls=5` recorded for all 8 solvable repair arms (`inspect` + `reproduce` + `apply` + `public_suite` + `holdout_suite`); `ruff_verification_records` populated in `C1`, `D1`, `C2`, `C4` and empty in `C0_prod`, `C0`, `D0`, `C3`.
8. **Accurate Model Attribution**: `actual_model_id="qwen2.5:3b"` and digest `357c53fb659c...` verified from live Ollama `/api/generate` & `/api/tags`.
9. **Independent Verification**: Separate process-isolated `qc.json_io_cases.v1` holdout oracle + independent post-trial diff-aware Ruff audit passed across all `16/16` trials.
10. **Learning Isolation**: `C0`, `C1`, `D0`, `D1`, `C2`, `C3` remained `0 -> 0` rows in `procedure_outcome_registry`; `C0_prod` recorded `0 -> 1` on `CAL-SMOKE-01` and `0 -> 0` on `CAL-SMOKE-02`; `C4` started from the frozen 4-procedure `seed_s2_qualified_v2` snapshot (`db_sha256: 24df03a0...`, reusing `proc-c4-seed-success-01` & `02` for `+31` prompt tokens on `CAL-SMOKE-01`, `4 -> 5`, and remaining `4 -> 4` on `CAL-SMOKE-02`).
11. **Correct Clarification Behavior**: All 8 arms on `CAL-SMOKE-02` halted at `final_cycle_phase="clarify"` (`contradictory_rate_policy_conflict` between `15%` and `0%` fuel surcharge) with `0` inference calls and untouched workspace SHA-256 (`eb0d2eae...`).
12. **Zero Production State Changes**: Live `http://127.0.0.1:8000/health` remained healthy before and after at `git_revision="5ba8e55ce3e918103c197d34f88d00fed559d22d"` with identical `process_started_at="2026-12-15T21:55:51.169200+00:00"`, and production `.venv` `pip freeze` SHA-256 remained unchanged (`511a98c041b6c175cd732408c1dcf4ba5767d45a0c38ee9c6d93455ee9088351`).

---

## 5. Observed Hardware Telemetry & Revised 480-Trial Runtime Estimates

Measured on `NVIDIA GeForce GTX 1650 SUPER` (`4,096 MiB` total VRAM):
- **VRAM Before Warmup**: `1,184 MiB` used / `2,747 MiB` free
- **Unscored Model-Block Warmup (`qwen2.5:3b`)**: `14,445.52 ms` wall (`14,099.51 ms` cold GPU weight load, `37.46 ms` eval) -> `3,354 MiB` used / `577 MiB` free
- **Peak VRAM During 16-Trial Suite**: **`3,420 MiB` used / `511 MiB` free** (zero OOM or CPU fallback; per-call warm `gpu_load_ms` `5.3–35.2 ms`)
- **Peak Python Runner Working Set (RSS)**: **`106.36 MB`**
- **Total Scored 16-Trial Suite Wall-Clock**: **`85,591.20 ms` (`1.43 minutes`)**; mean solvable `CAL-SMOKE-01` trial latency on `qwen2.5:3b` = **`9,676.47 ms`** (`6.57–6.72 s` for 1-call `C0`/`C1` arms; `9.06–14.03 s` for 2-call diagnostic arms)
- **Revised 480-Execution Benchmark Runtime Projection (`order_480.csv`, 6 contiguous 80-trial model blocks)**:
  - `qwen2.5:3b` (`240` trials: `216` solvable + `24` conflict-clarification + `3` block warmups): **`~35.7 minutes`** (first-attempt baseline) to **`~52 minutes`** (allowing ~35% multi-attempt repair retries on harder held-out tasks)
  - `qwen2.5:1.5b` (`240` trials: `216` solvable + `24` conflict-clarification + `3` block warmups): **`~20.7 minutes`** to **`~31 minutes`**
  - **Total Projected 480-Trial Wall-Clock**: **`~56.3 to 83.0 minutes` (`~1.0–1.4 hours`)**, substantially faster than the pre-measurement `v1` analytical upper-bound estimate because `qwen2.5:3b` fits entirely inside the `4,096 MiB` GTX 1650 SUPER with `>500 MiB` headroom when executed in contiguous 80-trial model blocks.
