# 20 — Collective Skills S2.2.1 Final Live-Inference Integrity Remediation & Calibration Validation Dossier

- **Reviewed Baseline Commit (`S2.2`)**: `136fc5532b63326d8b2d320b43b9053923d25a4b`
- **Target Branch**: `feature/collective-skills-s2-controlled-trials` (Stacked Draft PR #6 -> `feature/collective-skills-s1`)
- **Executable Source Commit (`S2.2.1`)**: `6f0dd56ac1e86dd2b767fc0420f8ac276a0babef` (`executable_source_tree_sha256: 640953b4f89a7ecf2956e1eb736af57462b9c4b5839cf08d36d2e53f98b4d45d`)
- **480-Trial Held-Out Benchmark Status**: **LOCKED** (`0` `S2-BENCH-01..10` held-out trials exposed to live inference; awaiting final independent review sign-off)

---

## 1. Executive Summary of `S2.2.1` Remediation (`DELIB-048`..`DELIB-050`)

Independent review of `136fc5532b63326d8b2d320b43b9053923d25a4b` confirmed that all `S2.1` and `S2.2` numerical clarification, experiment provenance, experiment membership, and crash-consistency fixes passed independent regression checks. Three final live-inference integrity gaps and two evidence/validation items were identified and resolved without expanding scope or touching production state:

| Work Item | Issue ID | Root Cause at `136fc55` | Generalized Correction Implemented | Verification Proof |
|---|---|---|---|---|
| **`P0-1` — Per-Call Model Identity & Digest Enforcement** | `DELIB-048` | `make_ollama_isolated_worker_fn` (`body.get("model") or target_model`), `_lease_recording_worker` (`w_res.get("model") or model_id`), and `skill_effectiveness.py` (`record.get("actual_model_id") or req_mod`) silently substituted `requested_model_id` when `"model"` was missing/empty; trial aggregation (`sorted(...)[0]`) masked mixed `1.5B/3B` calls as `"qwen2.5:1.5b"`. | Removed all fallback model substitutions across worker, trial, warmup, and ledger validators; added `_evaluate_response_model_integrity`, call-ordered `observed_model_identities` / `observed_model_digests`, pre/post-call Ollama digest drift detection, `MIXED:<call_order>` anti-masking aggregation, immediate `_ModelIntegrityTrialAbort` + `ModelIntegrityViolationError`, and safe runner halt writing durable `s2_infrastructure_incidents` + `model_integrity_incident_row_NNN.json` without retrying or replacing the slot. | `tests/test_s221_live_inference_integrity.py` (`10/10` P0-1 parametrized tests covering all 9 required cases + runner safe halt) + live calibration (`11/11` live calls). |
| **`P0-2` — Monotonic S2 Time Budgets & Unknown Token Semantics** | `DELIB-049` | `diagnostic_stage.py` passed `timeout_seconds=180` (vs frozen `45s`), `repository_workflow.py` passed `timeout_seconds=230` (vs frozen `180s`), and `make_ollama_isolated_worker_fn` caught `urllib.error.URLError` without catching direct `TimeoutError` / `socket.timeout` / `http.client.HTTPException` / `ConnectionError` / malformed JSON. | Added `S2TrialBudgetController` (`clock_fn=time.monotonic`, `trial_budget_seconds=180.0`, `diagnostic_budget_seconds=45.0`) enforcing `min(45.0, remaining)` on diagnosis and `remaining` across `t1`, `t2` Attempt 1 & Attempt 2, and verification tools (`Ruff`, public, holdout); blocked post-exhaustion inference/retries; handled all socket/HTTP/JSON failures with single-count attempted inference telemetry; added `token_counts_known` + nullable `measured_total_tokens` (`None` on unmeasured timeouts vs `0` on 0-call clarifications) and separate `cleanup_wall_clock_ms`; preserved `timeout_seconds=230` outside S2 (`s2_trial_options=None`). | `tests/test_s221_live_inference_integrity.py` (`9/9` fake-clock, mocked-transport, durable-ledger, and production-parity tests). |
| **`P1-1` — `C4` Frozen Learning Snapshot Reconciliation** | `DELIB-050` | Physical SQLite SHA-256 varied across fresh rebuilds (`e444f7b72b53...` in `v2` config vs `6f2be9fde603...` in `S2.2` rehearsal). Forensic comparison across all `140` SQLite tables proved `procedure_outcome_registry` (`4` rows) and `128` other tables (`0` rows) were identical; the sole difference was `knowledge_freshness_policies.updated_at` (`8` static system rows seeded by `init_db()` via SQLite `DEFAULT (datetime('now'))`). | Established dual independent identities: (1) `c4_seed_physical_db_sha256` (`844f9a336c24d948decf487bbfb14d16772a2e70fb42ae5692b7a4168236fcd1` after normalizing `knowledge_freshness_policies.updated_at` + `VACUUM`), and (2) `c4_seed_semantic_sha256` (`95ec1c56fa9d4fd12a0ab56ef41a2face4de4fcf95a752817b7f7fb5316b5516`) over canonical JSON of all 18 semantic `procedure_outcome_registry` columns + empty-table checks; locked both in `S2ResumableBenchmarkLedger`, verified pre/post-trial seed immutability, preserved `s2_experiment_config_v2.json` untouched, and published `s2_experiment_config_v2_1_amendment.json`. | `test_p11_c4_dual_identities_equivalence_immutability_and_mutation_rejection` + live `C4` trials on `1.5B` and `3B`. |

---

## 2. `P1-1` Forensic Reconciliation of `C4` Seed Snapshot Digests

Inspection of two freshly built `build_disjoint_c4_seed_database()` SQLite files (`2,019,328` bytes, `140` tables):
- **`procedure_outcome_registry` (`4` rows)**: `proc-c4-seed-success-01`, `proc-c4-seed-success-02` (`verified_success`), `proc-c4-seed-avoid-03`, `proc-c4-seed-avoid-04` (`failed`) — **100% identical** across every historical and current build (`fixed_ts = "2026-12-16T00:00:00+00:00"`).
- **All `128` other project, epistemic, working-memory, task, lease, artifact, and knowledge tables**: **`0` rows** across every build (`no_additional_experimental_knowledge = True`, `no_held_out_exposure = True`).
- **Sole table differing between `e444f7b72b53...` and `6f2be9fde603...`**: `knowledge_freshness_policies` (`8` default freshness policy rows inserted by `init_db()` with SQLite `DEFAULT (datetime('now'))` on `updated_at`).

| Identity Kind | Digest (SHA-256) | Scope & Excluded Non-Semantic Fields |
|---|---|---|
| **Canonical Semantic Identity (`c4_seed_semantic_sha256`)** | `95ec1c56fa9d4fd12a0ab56ef41a2face4de4fcf95a752817b7f7fb5316b5516` | Canonical sorted JSON (`qc.c4_seed_semantic_identity.v1`) over all 18 semantic columns of `procedure_outcome_registry` + verification that all 128 other operational/epistemic tables have `0` rows. Excludes `created_at`/`updated_at`, `latency_seconds`/`tokens_used`, `knowledge_freshness_policies.updated_at`, and physical SQLite B-tree/FTS5 layout metadata. Invariant across fresh rebuilds and platforms. |
| **Normalized Physical SQLite Identity (`c4_seed_physical_db_sha256`)** | `844f9a336c24d948decf487bbfb14d16772a2e70fb42ae5692b7a4168236fcd1` | Raw byte SHA-256 of `_frozen_c4_seed/qwen_collective.db` (`2,019,328` bytes) with `knowledge_freshness_policies.updated_at` normalized to `'2026-12-16 00:00:00'` + `VACUUM` + `wal_checkpoint(TRUNCATE)`. Locked in `s2_benchmark_run_header` across `--resume` and verified unchanged before and after every `C4` trial copy. |
| **Historical `v2` Config Physical Digest** | `e444f7b72b53edae28addaf98676f03c1716725881eda015862a729420507aa1` | Preserved untouched in `docs/engineering/deliberation/s2_experiment_config_v2.json`; reconciled via `docs/engineering/deliberation/s2_experiment_config_v2_1_amendment.json`. |
| **Historical `S2.2` Rehearsal Physical Digest** | `6f2be9fde60361daef0d182f1bfaa1e70ace09950080b2f43e56380b9270fa30` | Preserved untouched in `docs/engineering/deliberation/s2_rehearsal_results/s22_synthetic_480_rehearsal_summary.json`. |

---

## 3. `P1-2` Independently Inspectable 480-Row Synthetic Rehearsal Dataset

Generated on a clean working tree at `6f0dd56ac1e86dd2b767fc0420f8ac276a0babef` (`working_tree_clean == True`, `0` held-out `S2-BENCH-*` tasks, `0` live LLM calls) and verified by re-deriving all 600 paired comparisons and 10 contrast summaries strictly from the published JSONL files:

- **Generation command**:
  ```powershell
  python tools/export_s221_rehearsal_evidence.py
  ```
- **Independent JSONL-only verification & summary re-derivation command**:
  ```powershell
  python tools/export_s221_rehearsal_evidence.py --verify-from-published-jsonl
  ```

| Published Artifact (`docs/engineering/deliberation/s2_rehearsal_results/`) | Rows / Bytes | SHA-256 Checksum |
|---|---:|---|
| `rehearsal480_trial_executions.jsonl` | `480` rows (`2,353,008` B) | `a259c6f6612afc29cdce0b844e153a1cc051f94ef96d9490cd9a4b5a5e1e1d00` |
| `rehearsal480_skill_application_events.jsonl` | `328` rows (`252,422` B) | `f274217e2257bb483f92203f3080c6b7599c1b5b678f19edb0679ffb58dff318` |
| `rehearsal480_paired_comparisons.jsonl` | `600` rows (`693,597` B) | `ac36423a2a5987cd7dc10762b4e6295c37f999003e334253a516bba1d40ee246` |
| `rehearsal480_assignment_and_incident_manifest.json` | `190,369` B | `0832b329f0a42e313e3518e7108d10a51b025470ef66dc5c3b4f5afbd2358626` |
| `s221_synthetic_480_rehearsal_summary.json` | `159,861` B | `49d278bbd469e31f80b61a24f40d32a56f9ad9a15975dc5076b934a559310d35` |

All 480 unique assignments (`240` per model, `60` per condition across `8` arms), `7` block warmups (including mid-block `--resume` after row `200` and pre-inference outage incident at row `201`), `22/22` preserved Segment-0 unfavorable outcomes (`4` `timed_out` with `token_counts_known=False` & `measured_total_tokens=None`, `42` `failed_verification`, `4` `wrong_abstention`, `48` `correct_clarification`, `382` `verified_repair`), and reproducible contrast statistics (`derived_statistics_sha256: 84181ede29b25f09c389c550bda7deb130d10f3e4592d6490897af36da081284`) are independently reproducible from the JSONL files above.

---

## 4. `P1-3` Final Calibration-Only Live Validation Report (`qwen2.5:1.5b` & `qwen2.5:3b`)

Executed via `python tools/run_s221_live_calibration_validation.py` against local CUDA Ollama (`NVIDIA GeForce GTX 1650 SUPER`, `4,096 MiB`) using **ONLY** existing non-held-out calibration fixtures (`CAL-SMOKE-01`, `CAL-SMOKE-02`; **`held_out_s2_bench_tasks_exposed = 0`**). Raw sanitized evidence: `docs/engineering/deliberation/s2_smoke_results/s221_live_calibration_validation.json` (`sha256: 5cefefba25d6c18c957a90e2117846f2b02a5ccc7e7fe0d6f78428aa66b0a13f`).

### 4.1 Unscored Live Model Warmups
- `qwen2.5:1.5b` (`65ec06548149b04c096a120e4a6da9d4017ea809c91734ea5631e89f96ddc57b`): `actual_model_id == "qwen2.5:1.5b"`, `gpu_load_ms = 9,552.25`, `vram_used_mib = 3,781`.
- `qwen2.5:3b` (`357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b`): `actual_model_id == "qwen2.5:3b"`, `gpu_load_ms = 14,400.09`, `vram_used_mib = 3,560`.
- Production Windows Service `QwenCollective` (`http://127.0.0.1:8000/health`): `200 healthy` both before and after live validation.

### 4.2 Observed Live Calibration Trials & Exact Token Parity (`11/11` Live Calls `delta_tokens == 0`)

| Exercise ID | Task / Arm | Scheduled & Observed Model(s) | Configured Budgets (`diag` / `trial`) | Stage Allocated Timeouts (`s`) | Inference Calls (`diag`+`p1`+`retry`) | BPE vs Ollama Prompt Tokens (`delta`) | Procs (`before`->`after`) | Wall `ms` (`cleanup ms`) | Outcome |
|---|---|---|---|---|---:|---|---|---:|---|
| `LIVE-01_1.5b_C4_diag_patch_learning` | `CAL-SMOKE-01` / `C4` | `qwen2.5:1.5b` -> `['qwen2.5:1.5b'] * 3` | `45.0s` / `180.0s` | `45.0`, `174.7`, `170.7` | `3` (`1+1+1` natural retry, locked to `1.5b`) | `979/979 (0)`, `899/899 (0)`, `1096/1096 (0)` | `4 -> 5` (seed immutable) | `13,766` (`0`) | `failed_verification` (honest `1.5b` 2-try miss; `diagnosis_supported` corroborated) |
| `LIVE-02_1.5b_C4_corrective_retry_locked` | `CAL-SMOKE-01` / `C4` | `qwen2.5:1.5b` -> `['qwen2.5:1.5b'] * 3` | `45.0s` / `180.0s` | `45.0`, `176.6`, `175.0` | `3` (`1` live diag + `1` controlled fail + `1` live retry) | `979/979 (0)`, `1096/1096 (0)` | `4 -> 5` (seed immutable) | `7,860` (`15`) | `failed_verification` (model lock `1.5b -> 1.5b` enforced on retry) |
| `LIVE-03_1.5b_C2_clarification_zero_tokens_known` | `CAL-SMOKE-02` / `C2` | `qwen2.5:1.5b` -> `[]` (`0` LLM calls) | `45.0s` / `180.0s` | — | `0` (`0+0+0`) | `measured_total_tokens = 0` (`token_counts_known = True`) | `0 -> 0` | `109` (`0`) | `correct_clarification` (`15%` vs `0%` oracle passed) |
| `LIVE-04_3b_D1_neutral_diagnosis_control` | `CAL-SMOKE-01` / `D1` | `qwen2.5:3b` -> `['qwen2.5:3b'] * 2` | `45.0s` / `180.0s` | `45.0`, `173.8` | `2` (`1+1+0`) | `819/819 (0)`, `705/705 (0)` | `0 -> 0` | `13,625` (`16`) | `verified_repair` (`diagnosis_supported`, `0` skills) |
| `LIVE-05_3b_C4_diag_patch_learning` | `CAL-SMOKE-01` / `C4` | `qwen2.5:3b` -> `['qwen2.5:3b'] * 2` | `45.0s` / `180.0s` | `45.0`, `173.7` | `2` (`1+1+0`) | `979/979 (0)`, `899/899 (0)` | `4 -> 5` (seed immutable) | `14,000` (`16`) | `verified_repair` (`trace-defect` + `repair-with-test` + `C4` learning) |
| `LIVE-06_3b_C2_corrective_retry` | `CAL-SMOKE-01` / `C2` | `qwen2.5:3b` -> `['qwen2.5:3b'] * 3` | `45.0s` / `180.0s` | `45.0`, `176.1`, `174.4` | `3` (`1` live diag + `1` controlled fail + `1` live retry) | `979/979 (0)`, `1068/1068 (0)` | `0 -> 0` | `14,422` (`0`) | **`verified_repair`** (live `3b` Attempt-2 corrective retry fixed defect!) |

### 4.3 Mocked-Transport Fault-Injection Checks in Calibration Runner
- **Deliberate `46s` diagnostic hang**: transport received `allocated_timeout = 45.0s`, call cut off as `timed_out`, patch stage never initiated (`inference_calls = 1`), `token_counts_known = False`, `measured_total_tokens = None`.
- **Deliberate `1.5B -> 3B` substitution**: rejected immediately with `ModelIntegrityViolationError` (`unexpected_response_model_identity:expected=qwen2.5:1.5b,observed=qwen2.5:3b`), `attempted_calls_recorded = 1`.

---

## 5. Complete Available Test-Suite Results

| Suite / Command | Collected | Passed | Skipped | Failed |
|---|---:|---:|---:|---:|
| `pytest tests/test_s221_live_inference_integrity.py` (new `S2.2.1` suite) | `20` | **`20`** | `0` | `0` |
| Existing `S2` & `Hypothesis` suites (`test_s2_*.py`, `test_s22_*.py`, `tests/property/test_s2_hypothesis_invariants.py`) | `42` | **`42`** | `0` | `0` |
| Full repository `pytest tests tools/codebase_intelligence/tests` + `test_increment23_qc_gpu_worker.py` (after unloading Ollama keep-alive VRAM on 4 GB GTX 1650 SUPER) | `1,720` | **`1,708`** | `12` | **`0`** |
| Independent Reviewer Diagnostic Suites (`audit4/probe.py` `16/16`, `audit4/extended.py` `13/13`, `s1audit/verify.py` `7/7`) | `36` | **`36`** | `0` | **`0`** |
| Clean-worktree preflight (`python` and `python -O` `tools/run_s2_benchmark_resumable.py --dry-run-validate`) | `2` | **`2`** | `0` | **`0`** |

---

## 6. Remaining Limitations & Proposed Future Scored 480-Trial Benchmark Command

### 6.1 Remaining Technical Limitations
1. **Shared Single-GPU VRAM Contention (`4,096 MiB` GTX 1650 SUPER)**: Only one local model (`qwen2.5:1.5b` or `qwen2.5:3b`) or `llama-server` worker should occupy GPU VRAM at a time; `order_480.csv` groups trials into 6 contiguous 80-trial model blocks with unscored block warmups, and production `QwenCollective` inference traffic must remain idle during the scored benchmark window.
2. **Statistical Power (`10` Held-Out Tasks)**: With 10 matched tasks per model (`9` solvable coding repairs + `1` contradictory clarification), the exact two-sided binomial sign test has minimum attainable `p = 2 / 2^9 = 0.003906` on the 9 coding tasks (`p = 0.001953` if all 10 differ); results support bounded claims over the evaluated repository repair workflow rather than unrestricted general intelligence claims.
3. **Python Cooperative Thread/Subprocess Timeouts**: Monotonic budget enforcement bounds socket `urlopen(timeout=...)`, subprocess `timeout=...`, and all inter-stage boundaries; cleanup duration is bounded and accounted separately (`cleanup_wall_clock_ms`).

### 6.2 Proposed Exact Command for Future Authorized Scored 480-Trial Execution
*(Remains **LOCKED** until explicit independent reviewer authorization; do **NOT** execute prior to sign-off)*:

```powershell
# 1. Pre-flight verification (0 trials, clean worktree required)
& "c:\Users\Matt C\.gemini\antigravity-ide\scratch\qwen-collective-s2-venv\Scripts\python.exe" `
  tools/run_s2_benchmark_resumable.py --dry-run-validate

# 2. Authorized 480-trial scored execution (outside Git worktree so worktree stays clean throughout)
& "c:\Users\Matt C\.gemini\antigravity-ide\scratch\qwen-collective-s2-venv\Scripts\python.exe" `
  tools/run_s2_benchmark_resumable.py `
  --authorize-scored-480-execution `
  --output-dir "c:\Users\Matt C\.gemini\antigravity-ide\scratch\qwen-s2-scored-480-run"

# 3. Safe interruption recovery (if daemon/host outage halts mid-run)
& "c:\Users\Matt C\.gemini\antigravity-ide\scratch\qwen-collective-s2-venv\Scripts\python.exe" `
  tools/run_s2_benchmark_resumable.py `
  --authorize-scored-480-execution `
  --resume `
  --output-dir "c:\Users\Matt C\.gemini\antigravity-ide\scratch\qwen-s2-scored-480-run"
```
