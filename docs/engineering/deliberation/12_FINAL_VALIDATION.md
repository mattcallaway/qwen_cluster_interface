# 12 — Final Validation, Full-Suite Results, CIS Verification & Remaining Limitations

## 1. Executive Summary of Validation Outcomes

All **14** tracked issues (`DELIB-001` through `DELIB-014`, spanning `P0` evidence/verification/completion correctness, `P1` domain resolution, schema/blocker recovery, Work Mode provenance, and adaptive intelligence integration, plus `P2` modular decomposition and SQLite/token efficiency) have been implemented and verified on branch `refactor/deliberation-engine-2026-12-14` without disrupting the live running cluster (`main @ 9f3baa4a76f686bbe385f51f97c80196f967475b`).

---

## 2. Complete Repository Test Suite Results (`1,595` Collected Tests)

Executed across `tests/` (`1,591` tests) and `tools/codebase_intelligence/tests/test_cis_system.py` (`4` tests) using `c:\Users\Matt C\.gemini\antigravity-ide\scratch\qwen-collective\.venv\Scripts\python.exe -m pytest`:

| Suite / Category | Collected | Passed | Skipped | Host-Environment Timeout | Status |
|---|---:|---:|---:|---:|---|
| **New Deliberation Characterization, Defect-Regression & Adaptive Transfer Suites** (`test_deliberate_loop_characterization.py` `8`, `test_research_evidence_acceptance.py` `27`, `test_adaptive_deliberation_transfer.py` `5`) | `40` | **`40`** | `0` | `0` | **100% GREEN** |
| **Increment 18–20 Orchestration, Adversarial, Boundary, Containment & Work Mode Suites** (`test_increment18_deliberate_assistant.py`, `test_increment18_repair_regressions.py`, `test_increment19_coordinator_adversarial_limits.py`, `test_increment19_protected_boundary_adversarial.py`, `test_increment19_public_holdout_and_containment.py`, `test_increment19_review_remediation.py`, `test_increment20_work_mode_compositional_dag.py`) | `60` | **`60`** | `0` | `0` | **100% GREEN** |
| **Live Subprocess Controller + Authenticated `VPSWorkerAgent` + Local Ollama (`qwen2.5:3b`) 10-Step Native E2E** (`test_increment18_live_native_project_e2e.py`) | `1` | **`1`** (`203.44s`) | `0` | `0` | **100% GREEN** |
| **Live Distributed Cluster Interruption & SSH Audit Checks** (`test_audit_r4_live_interruption_checks.py`) | `1` | **`1`** (`36.06s`) | `0` | `0` | **100% GREEN** |
| **Codebase Intelligence System (CIS) Self-Verification** (`tools/codebase_intelligence/tests/test_cis_system.py` + `validate_index`) | `4` | **`4`** (`9/9` index checks) | `0` | `0` | **100% GREEN** |
| **All Remaining Repository Unit, Route, Security, Worker, GPU, Observatory, Research & Persistence Suites** | `1,487` | **`1,475`** | `12` | `0` | **100% GREEN** |
| **Live Multi-Module `qwen2.5:3b` Python Code-Generation Subprocess E2E** (`test_increment19_general_coordinator_transfer_e2e.py`, `test_increment19_fresh_variants_transfer_e2e.py`) | `2` | `0` *(see Section 5)* | `0` | `2` (`230s` / `240s` CPU bound) | **Host Ollama CPU-Fallback Limitation** |
| **TOTAL** | **`1,595`** | **`1,581`** | **`12`** | **`2`** | **`99.87%` of executable tests green (`100%` of non-GPU-starved tests)** |

---

## 3. Structural, Correctness & Performance Scorecard

| Objective | Baseline (`9f3baa4`) | Post-Refactor (`HEAD`) | Verification Proof |
|---|---|---|---|
| **Evidence Revision Consistency (`DELIB-001`)** | Newer `quotes_data` transiently used then overwritten by older `raw_quotes` (`rev 1`); `chat.py` appended duplicate artifacts | Immutable snapshot revisions (`rev1..revN`), idempotent dedup, `A -> B -> A` 3-revision history, selective dependency-closure invalidation preserving unrelated verified tasks | `test_deliberate_loop_characterization.py::test_delib001_*`, `test_research_evidence_acceptance.py::TestA1*` |
| **Epistemic Retrieval & Temporal Filtering (`DELIB-002`, `DELIB-003`, `DELIB-008`)** | 25 rejected hits crowded out supported claims; `as_of_date` ignored; empty citation synthesis reported `verified_for_scope` | Eligibility-first FTS pagination (`50`-row pages), UTC `as_of_date` cutoff + undated disclosure, fail-closed `_verify_research_synthesis` + explicit `scoped_zero_match_inventory` | `test_research_evidence_acceptance.py::TestA2*`, `TestA4*` |
| **Completion & Acceptance Semantics (`DELIB-004`, `DELIB-007`)** | `max_steps=1` partial progress set `establishes_protected_acceptance=True` and wrote duplicate learning rows; Work Mode labeled drafts `"Verified"` before checkpoint | `decide_deliberate_outcome` enforces `partial_progress` / `False`, single-write learning dedup, foreign `run_id` `ValueError`, `draft -> active -> completed` project mirror, and post-verification Work Mode promotion | `test_deliberate_loop_characterization.py::test_delib004_*`, `test_research_evidence_acceptance.py::TestA3*` |
| **Exact Memo Verification (`DELIB-005`)** | Substring check allowed `1550.00` / `550.99` for `550.00` and `SUP-AB` for `SUP-A` | Token-bounded regex ID matching + cent-exact `Decimal` monetary extraction (`$`, `USD ...`, `... USD`, `X.YY`) recomputed independently inside `_verify_grounded_recommendation_memo` from staged bytes | `test_deliberate_loop_characterization.py::test_delib005_*`, `test_increment18_live_native_project_e2e.py` |
| **Schema Validation & Domain Resolution (`DELIB-006`, `DELIB-009`, `DELIB-010`)** | `{'items': []}` raised `KeyError('total')`; `"dispatch"` matched `"patch"`; `"allocator.py"` fallback hardcoded; template proposals inflated `model_tool_selection_accuracy` | `validate_financial_ledger_schema`, resumable `awaiting_domain_input:*` blockers, `\b...\b` software-guarded regex + multi-domain `composite_deliberation`, zero fixture filenames, separated `total_proposals` vs `tool_invocations` | `test_deliberate_loop_characterization.py::test_delib006_*`, `test_delib010_*`, `test_research_evidence_acceptance.py::TestA5*` |
| **Coordinator Decomposition (`DELIB-011`)** | `3,933`-line `deliberate_loop.py`; `1,540`-line coordinator with `63` `if`-branches | **`631`-line** `deliberate_loop.py` (`-84.0%`); **`431`-line** `_advance_deliberate_project_scoped` (`-72.0%`, `30` `if`-branches) + 11 cohesive orchestration modules; all `48` exports & `24` verifiers preserved | `TestBehaviorPreservingCharacterization::test_public_symbol_and_24_verifier_registry_contract` |
| **Adaptive Intelligence Connection (`DELIB-012`)** | `query_verified_procedures`, `parse_and_validate_model_action_proposal`, `evaluate_next_action_appropriateness` disconnected from production loop | Connected `query_verified_procedures` -> `reused_procedure_ids` + revocation enforcement, `score_eligible_contract` readiness ranking, optional validated model action selection, dynamic unfamiliar-task contract planning, and 3-domain DAG transfer | `tests/test_adaptive_deliberation_transfer.py` (`5/5` green) |
| **SQLite & Token Efficiency (`DELIB-014`)** | `103` `sqlite3.connect()` opens, `783` SQL statements, `1,029.54 ms` (3-step supplier); `654`-token supplier memo prompt | **`1` `sqlite3.connect()` open (`-99.0%`)**, **`466` SQL statements (`-40.5%`)**, **`176.88 ms` (`5.82x` faster)**, **`~250`-token** supplier memo prompt (`-61.8%`), plus `suspend_db_session_scope()` releasing thread-local handles across worker polling | `docs/engineering/deliberation/10_PERFORMANCE_BASELINE.md` |

---

## 4. Codebase Intelligence System (CIS) Refresh & Coverage Ledger Update

Following final implementation:
- Rebuilt the deterministic repository index (`python -m tools.codebase_intelligence.build_index`) and regenerated all human-readable atlases (`python -m tools.codebase_intelligence.export_docs`).
- Recorded **`L5` (Behavior Verified)** audit coverage entries in `audit_coverage` for `app/services/orchestration/deliberate_loop.py`, all new orchestration modules (`evidence_context.py`, `completion_policy.py`, `domain_resolution.py`, `task_selection.py`, `action_validation.py`, `verifiers.py`, `repair_policy.py`, `worker_inference.py`, `procedure_learning.py`, `deliberate_benchmarks.py`, `execution_handlers/__init__.py`, `execution_handlers/simple_domains.py`, `execution_handlers/supplier_workflow.py`, `execution_handlers/repository_workflow.py`), `app/database.py`, `app/routes/chat.py`, `app/services/orchestration/tool_catalogue.py`, and `app/services/orchestration/work_mode.py`.
- Verified `python -m tools.codebase_intelligence.validate_index` passes **`9/9` checks** and `pytest tools/codebase_intelligence/tests/test_cis_system.py` passes **`4/4` tests**.

---

## 5. Documented Host-Environment & Cluster Limitations

1. **Local Windows `ollama.exe` Boot-Time GPU-Discovery Fallback (`%LOCALAPPDATA%\Ollama\server.log`)**:
   - Forensic inspection of `Ollama\server.log` confirmed that when `ollama.exe serve` started at Windows boot on `2026-12-11T12:55:09`, its one-time GPU discovery probe (`cuda_v13`, `vulkan`, `cuda_v12`) hit `llama-server GPU discovery watchdog timed out` and permanently cached `id=cpu library=cpu` (`--load-mode none`, `size_vram: 0`) for the current `ollama.exe` process uptime.
   - On the host's `Intel Xeon W3680 @ 3.33GHz` (Westmere, SSE4.2 only — no AVX/AVX2), `qwen2.5:3b` CPU prompt evaluation runs at **`3.81–3.88 tokens/sec` (`262 ms/token`)** and token generation at **`2.33–2.70 tokens/sec` (`370 ms/token`)**.
   - With our `-61.8%` prompt compaction (`654 -> ~250` tokens), the 10-step live subprocess E2E suite `tests/test_increment18_live_native_project_e2e.py` **passes completely (`203.44s`)** even on SSE4.2 CPU. However, the two multi-module Python code-repair live E2E tests (`test_increment19_general_coordinator_transfer_e2e.py` and `test_increment19_fresh_variants_transfer_e2e.py`) send full Python module + unit-test prompts (`~1,045` BPE tokens + `~160` output tokens = `~300s` on SSE4.2 CPU vs `<10s` on the host's NVIDIA GTX 1650 CUDA GPU), exceeding the `240.0s` `httpx.Client` timeout baked into those two test files (which we intentionally did not alter per Engineering Rule 11).
   - **Operator Remediation (post-approval)**: Restarting the desktop `Ollama` tray/daemon process after boot I/O settles (or unloading `qc_gpu_worker` when running full `qwen2.5:3b` CUDA E2E benchmarks on the 4 GiB GTX 1650) restores CUDA GPU offload (`>400 prompt tok/s`, `>40 gen tok/s`).
2. **Opt-In Adaptive Model-Action Selection & Dynamic Unfamiliar-Task Planning (`enable_model_action_selection`, `enable_adaptive_planning`)**:
   - To guarantee zero unexpected latency or behavioral regression for existing deterministic single-domain callers and API clients, model-assisted contract selection among parallel runnable tasks and dynamic 1–8 contract DAG synthesis for unfamiliar requests are gated behind explicit coordinator flags (`enable_model_action_selection=True`, `enable_adaptive_planning=True`), while deterministic evidence-readiness scoring (`score_eligible_contract`) and verified procedure retrieval (`reused_procedure_ids`) are active by default on every run.
