# 13 — Phase 9–10 Empirical Learning & Adaptive Replanning Report and 3-Mode Execution Architecture

> Reviewed Baseline: `5ba8e55ce3e918103c197d34f88d00fed559d22d` · Engineering Branch: `refactor/deliberation-phase-8-10-2026-12-15`

---

## 1. End-to-End Production Operational Trace (Phase 10 Audit)

We traced all six target adaptive symbols from browser UI templates and HTTP routes through `deliberate_loop.py`, `work_mode.py`, worker inference, independent verifiers, and SQLite persistence:

| Symbol | UI / HTTP Route Exposure (`app/templates/`, `app/routes/chat.py`, `work_mode.py`) | Coordinator & Handler Integration | Worker & Verifier Path | Operational Status (`HEAD`) |
|---|---|---|---|---|
| `enable_adaptive_planning` | **Not exposed in UI or `/api/v1/chat/deliberate`** (`chat.py:711, 753, 774, 882` calls `advance_deliberate_project` without passing flag -> defaults to `False`). | Parameter on `advance_deliberate_project` (`default=False`). Gates both initial unfamiliar dynamic planning (`deliberate_loop.py:293`) and mid-project adaptive replanning (`deliberate_loop.py:447, 689`). | Dispatches `purpose="planning"` / `"plan_repair"` via authenticated worker lease; proposals gated by `propose_validated_dynamic_contracts` / `validate_and_apply_mid_project_replan` + `REGISTERED_CONTROLLER_VERIFIERS`. | **Implemented, verified & opt-in (`default=False` preserved)**. |
| `enable_model_action_selection` | **Not exposed in UI or `/api/v1/chat/deliberate`** (`default=False`). | Parameter on `advance_deliberate_project` (`default=False`). Gates `select_contract_with_optional_model_override` (`deliberate_loop.py:478`). | Dispatches `purpose="planning"` (256 tokens), validated by `parse_and_validate_model_action_proposal` and `validate_proposed_action`. | **Implemented, verified & opt-in (`default=False` preserved)**. |
| `attempt_adaptive_dynamic_planning` | Unreachable from ordinary chat UI while `enable_adaptive_planning=False`. | Invoked in `_advance_deliberate_project_scoped` when `domain == "awaiting_clarification" and not existing_contracts and enable_adaptive_planning and use_live_worker`. Now enriched with `procedural_guidance` (`dynamic_planning_guidance` hook). | Worker lease -> `propose_validated_dynamic_contracts` (1–8 contracts, registered tools/verifiers, `task_graph.detect_cycle`, zero authority keys). | **Operational when `enable_adaptive_planning=True`**. |
| `select_contract_with_optional_model_override` | Unreachable from ordinary chat UI while `enable_model_action_selection=False`. | Invoked in `_advance_deliberate_project_scoped` when `enable_model_action_selection and use_live_worker and eligible_tcs`. Deterministic fallback to `score_eligible_contract` when disabled or rejected. | Worker lease -> `parse_and_validate_model_action_proposal` -> `validate_proposed_action`. | **Operational when `enable_model_action_selection=True`**. |
| `query_verified_procedures` | Active on **every** ordinary `/api/v1/chat/deliberate` durable project run (`enable_procedure_learning=True` default). *(Note: `work_mode.py` uses `compositional_dag.py` and does not yet query `procedure_outcome_registry`.)* | Called inside `evaluate_procedural_experience_for_execution` (`procedure_learning.py`) across active domain(s) and `repository_workflow.py`. Excludes revoked, prohibited-strategy, and unregistered-tool/verifier rows. | Feeds 4 concrete decision hooks (`model_pre_escalation`, `token_budget_pre_escalation`, `parallel_contract_ordering`, `attempt1_failure_avoidance_guard`) + `dynamic_planning_guidance`. | **Fully operational in normal production `deliberate_loop` path**. |
| `evaluate_next_action_appropriateness` | Active whenever `action_origin == "model_proposal"` (`deliberate_loop.py:663`) and in offline `run_action_selection_benchmark`. | Evaluates post-step appropriateness of model-proposed actions and populates `tool_selection_stats["model_tool_selection_accuracy"]` (honestly reporting `"not_evaluated"` on template runs). | Pure controller evaluator over tool & outcome contract. | **Operational for all `model_proposal` steps & benchmarks**. |

---

## 2. Phase 9 Empirical Procedural Learning Results (`DELIB-019` / `L2`, `DELIB-020` / `L3`)

### 2.1 Four-Stage Telemetry Separation (`retrieved -> eligible -> applied -> outcome_verified`)
- **Single-contract deterministic runs** (e.g., `structured_data_analysis` with `use_live_worker=False`): `retrieved >= 1`, `eligible = 1`, **`applied_events = []` (`0` applied)**, **`outcome_verified = False`**. Retrieval alone is never counted as application or learning gain.
- **Incompatible / governance-filtered candidates**: Revoked rows (`revoked_or_non_verified_status`), strategy prohibitions (`prohibited_strategy`), and rows referencing removed tools/verifiers (`unregistered_tool:*`) appear in `retrieved_procedure_ids` + `ineligible_reasons` and are strictly excluded from `eligible_procedure_ids` and `applied_source_ids`.

### 2.2 Controlled Matched Unfamiliar-Task Cohort (`TestL3ProceduralApplicationAndComparativeTrials`)
Held-out task: *Arctic maritime charter supplier evaluation* (`OPT-NORTH` rev 3 `$645.00`, `OPT-SOUTH` rev 1 `$780.00`, budget ceiling `$900.00`, `preferred_model="qwen2.5:1.5b"`), following organic seed failure/repair on an unrelated cold-storage quote project (`VEN-ALPHA` / `VEN-BETA`):

| Metric | Learning Disabled (`enable_procedure_learning=False`) | Learning Enabled (`enable_procedure_learning=True`) | Measured Delta |
|---|---:|---:|---|
| Final completion & protected acceptance | `completed` (`True`) | `completed` (`True`) | Equal verified accuracy (`100%`) |
| Worker inference calls | `2` (`1.5b` fail -> `3b` repair) | **`1`** (`3b` pre-escalated on Attempt 1) | **`-50.0%` inference calls** |
| Deterministic tool calls | `2` | `2` | `0` (unchanged) |
| Recovery / repair attempts | `1` | **`0`** | **`-100.0%` repair retries** |
| Total tokens consumed | `398` (`255` Attempt 1 + `143` Attempt 2) | **`143`** | **`-64.1%` tokens** |
| Simulated worker runtime | `0.56 s` | **`0.34 s`** | **`-39.3%` worker latency** |
| Concrete hooks applied | `[]` | `model_pre_escalation`, `token_budget_pre_escalation`, `attempt1_failure_avoidance_guard` | `outcome_verified = True` |

### 2.3 Live Local Ollama CUDA Comparative Experiment (GTX 1650 SUPER — Preserving Honest Negative/Neutral Findings)
- **Committed Raw Paired Evidence**: [evidence/phase9_live_comparative_trials.json](evidence/phase9_live_comparative_trials.json) (`recorded_at_utc: 2026-12-15T22:57:53.406124+00:00`)
- **Verified Hardware & Models**: `0, NVIDIA GeForce GTX 1650 SUPER, 4096 MiB, driver 560.94, compute_cap 7.5` · Local `ollama.exe` (`http://127.0.0.1:11434`) serving `qwen2.5:1.5b` and `qwen2.5:3b` on isolated temporary SQLite databases across three held-out unfamiliar multi-supplier tasks (`unfamiliar_subsea_transponders`, `unfamiliar_grid_transformers`, `unfamiliar_cleanroom_filters`) after an organic seed failure/repair (`duration_s: 9.7605`, `calls: 2`, `repair_events: 1`):

| Held-Out Unfamiliar Task | Cohort | Final Phase (`Protected Acceptance`) | Inference Calls (`Models`) | Tool Calls | Recovery Attempts | Total Tokens (`Prompt + Gen`) | Wall Duration (`s`) | Applied Hooks & Scientific Interpretation |
|---|---|---|---:|---:|---:|---:|---:|---|
| `unfamiliar_subsea_transponders` (`SUP-PELAGIC` `$1,125.00`) | Learning `OFF` | `completed` (`True`) | `1` (`1.5b`) | `2` | `0` | `442` (`320+122`) | `6.31 s` | `1.5b` succeeded on Attempt 1 without needing escalation. |
| `unfamiliar_subsea_transponders` (`SUP-PELAGIC` `$1,125.00`) | Learning `ON` | `completed` (`True`) | `1` (`3b`) | `2` | `0` | `510` (`351+159`) | `3.59 s` | Pre-escalated to warm `3b` (`+68` tokens from avoidance guard & fuller rationale; faster warm CUDA generation). |
| `unfamiliar_cleanroom_filters` (`SUP-LAMINAR` `$682.50`) | Learning `OFF` | `completed` (`True`) | `1` (`1.5b`) | `2` | `0` | `361` (`274+87`) | `5.68 s` | `1.5b` succeeded on Attempt 1. |
| `unfamiliar_cleanroom_filters` (`SUP-LAMINAR` `$682.50`) | Learning `ON` | `completed` (`True`) | `1` (`3b`) | `2` | `0` | `408` (`305+103`) | `2.56 s` | Pre-escalated to `3b` (`+47` tokens, `outcome_verified=True`). |
| **`unfamiliar_grid_transformers`** (`SUP-VOLTA` `$3,150`, `SUP-FARADAY` `$3,490` feasible, `SUP-TESLA` `$4,400` over `$4,000` budget) | Learning `OFF` | **`blocked` (`False`)** | `2` (`1.5b -> 3b`) | `2` | `2` | `933` (`705+228`) | `9.10 s` | **Genuine negative finding preserved**: `3b` wrote *"SUP-FARADAY rev 1 exceeded the budget by $400.00"* (misattributing `SUP-TESLA`'s `$400` overage to feasible `SUP-FARADAY`). Caught by `M1` verifier! |
| **`unfamiliar_grid_transformers`** (`SUP-VOLTA` `$3,150`, `SUP-FARADAY` `$3,490` feasible, `SUP-TESLA` `$4,400` over `$4,000` budget) | Learning `ON` | **`blocked` (`False`)** | `2` (`3b -> 3b`) | `2` | `2` | `1,014` (`729+285`) | `6.29 s` | **Honest boundary of procedural learning**: Pre-escalating `1.5b -> 3b` saved `2.81 s` wall time but consumed `+81` tokens and could **not** overcome a cross-entity prose hallucination present in `qwen2.5:3b` itself; `M1` blocked false acceptance and recorded `outcome_verified=False`. |

---

## 3. Phase 10 Controlled Mid-Project Adaptive Replanning Experiment (`DELIB-021` / `P10`)

### 3.1 Additional Cross-Component Defects Discovered & Fixed During Phase 10
1. **Domain-Input-Bound Empty Arguments Rejected on `model_proposal` Contracts (`action_validation.py:232`)**:
   - `validate_proposed_action` previously set `allow_template_empty=True` only for `action_origin in ("template", "caller_supplied_contract")`, causing dynamic/replanned `model_proposal` contracts with `validated_arguments={}` (bound to working-memory `domain_inputs`) to fail with `invalid_arguments_schema`. Fixed by allowing empty-dict domain-input binding on the 10 registered domain-input-bound tools while preserving strict schema validation whenever `len(raw_args) > 0` or on direct-argument tools.
2. **Non-Dict `validated_arguments` Crash & Redundant Already-Verified Tool Re-Proposal (`task_selection.py`)**:
   - Live `qwen2.5:3b` testing exposed `ValueError: dictionary update sequence element #0 has length 1` when a model emitted `"validated_arguments": []` or a string, and revealed that without pre-filtering already-verified `(selected_tool, verifier_id)` pairs, a 3B model could re-propose an already-verified Stage-1 tool. Both were hardened via explicit type validation (`invalid_validated_arguments_type`), `duplicate_already_verified_capability` rejection, and deterministic pre-filtering of `eligible_unexecuted_tool_verifier_options`.
3. **Composite Cross-Task Interface False Conflict on `producing_model` (`working_memory.py:1012`)**:
   - Excluded per-task provenance metadata keys (`producing_model`, `requested_model`) from cross-task interface conflict comparison so hybrid deterministic + live-worker workflows integrate cleanly.

### 3.2 Separated Mid-Project Adaptive Replanning Experiments & Committed Raw Provenance (`DELIB-021`, `DELIB-027`)

To maintain strict experimental provenance, the three distinct mid-project adaptive replanning runs are separated below with links to their committed raw paired JSON logs (executed on `0, NVIDIA GeForce GTX 1650 SUPER, 4096 MiB, driver 560.94, compute_cap 7.5` with `qwen2.5:3b` for live runs):

#### A. Scenario A — Blocked Financial Input Recovery (`trigger = "blocked_contract_recovery"`, Live `qwen2.5:3b`)
- **Committed Raw Paired Evidence**: [evidence/phase10_scenario_a_blocked_input_replan.json](evidence/phase10_scenario_a_blocked_input_replan.json) (`recorded_at_utc: 2026-12-15T23:07:08.536897+00:00`)
- **Setup**: Active 2-stage project (*substation load dataset + contingency web dashboard verification*). Stage 1 (`t1_substation_dataset`) completes and verifies with a signed receipt; Stage 2 (`t2_unavailable_grant_ledger`) blocks on a missing `financial_ledger` while `web_app_bundle` evidence is available in working memory.
- **Note on Separate Deterministic Pytest Suite (`TestPhase10ControlledMidProjectReplanning`)**: The native regression test `test_phase8_10_post_refactor_regressions.py::TestPhase10ControlledMidProjectReplanning` tests an analogous **4-contract** variant (`t1_dataset_baseline` + 3-stage contingency supplier procurement DAG `t2..t4` + `6`-case hostile/timeout fallback matrix) using deterministic mocked worker proposals so CI runs offline without GPU dependencies.

| Execution Mode (Scenario A Live GPU) | Stage 1 (`t1_substation_dataset`) Preserved Without Re-Execution | Mid-Project Replan Outcome | Total Verified Contracts | Final Phase (`Scope`) | Protected Acceptance | Inference Calls / Tokens / Duration |
|---|---|---|---:|---|---|---|
| **Production Default (`enable_adaptive_planning=False`)** | **Yes** (`status='verified'`, `0` re-executions) | Not invoked (`0` replans) | `1` | `blocked` (`blocked`) | `False` | `0` calls / `0` tokens / `0.1308 s` |
| **Opt-In Adaptive (`enable_adaptive_planning=True`, Live `qwen2.5:3b`)** | **Yes** (`contract_revision` and HMAC receipt signature byte-identical; `0` re-executions) | `qwen2.5:3b` superseded `t2_unavailable_grant_ledger` with `t2_replan_step` (`verify_web_application_behavior` / `verifier:web_app_verification_v1`) | **`2`** | **`completed` (`verified_for_scope`)** | **`True`** | `1` call / `848` tokens (`636p + 212g`) / `5.5619 s` |

#### B. Scenario B — Revised Deliverable Arriving Without a Failed Task vs Irrelevant Attached Evidence (`trigger = "uncovered_revised_requirements"`, Live `qwen2.5:3b`)
- **Committed Raw Paired Evidence**: [evidence/phase10_scenario_b_revised_deliverable_replan.json](evidence/phase10_scenario_b_revised_deliverable_replan.json)
- **Setup**: Stage 1 (`t1_retrieve_and_synthesize_sources` on RFC 9110 `Cache-Control` sources) completes and verifies (`final_cycle_phase == 'completed'`, **zero failed or blocked tasks**). Before Turn 2, `web_app_bundle` (`#cache-inspector`, `#purge-btn`) is attached to working memory under three controlled arms distinguishing **irrelevant attached evidence** (no requirement change) from a **newly steered user deliverable** (`intake.apply_user_steering_update(..., added_deliverables=[...])`):

| Controlled Arm (Scenario B Live GPU) | Steered New Deliverable? | `enable_adaptive_planning` | Stage 1 Preserved Untouched? | Turn-2 Replan & Steps Executed | Uncovered Reqs | Final Phase (`Scope`, `Protected Acceptance`) | Inference / Tokens / Wall Time |
|---|---:|---:|---|---|---:|---|---|
| **1. Irrelevant Attached Evidence Control** | `False` *(no ledger change)* | `True` | **Yes** (`0` re-executions) | **`0` replans, `0` steps** (`no_blocked_contracts_or_uncovered_requirements`) | `0` | **`completed`** (`verified_for_scope`, **`True`**) | `0` calls / `0` tok / `0.03 s` |
| **2. Revised Deliverable — `STANDARD` Default** | `True` *(rev `1 -> 2`)* | `False` | **Yes** (`0` re-executions) | `0` replans, `0` steps (honest integration check reports uncovered deliverable) | **`1`** | **`execute`** (`partial_progress`, **`False`**) | `0` calls / `0` tok / `0.02 s` |
| **3. Revised Deliverable — `ADAPTIVE` Opt-In** | `True` *(rev `1 -> 2`)* | `True` | **Yes** (byte-identical HMAC receipt) | **`1` replan** (`uncovered_revised_requirements`) -> added & verified `t2_replan_step` (`verify_web_application_behavior`, `2` total verified contracts) | **`0`** | **`completed`** (`verified_for_scope`, **`True`**) | **`1` call / `1,089` tok (`878p + 211g`) / `23.06 s`** |

---

## 4. Evidence-Backed Design for Three User-Selectable Execution Modes

Based on our empirical findings across Phases 8–10, exposing raw boolean flags (`enable_adaptive_planning`, `enable_model_action_selection`, `max_steps`) directly to end users would be error-prone, whereas **three explicit execution modes** map cleanly to observed local-cluster trade-offs (`NVIDIA GeForce GTX 1650 SUPER` 4 GB VRAM + `qwen2.5:1.5b` / `qwen2.5:3b`):

| Dimension | `STANDARD` *(Current Production Default)* | `ADAPTIVE` *(Recommended Opt-In for Mixed/Evolving Tasks)* | `DEEP WORK` *(Extended Autonomous Investigation & Studio Mode)* |
|---|---|---|---|
| **Target Workloads** | Familiar single- or multi-domain workflows with structured inputs (quotes, ledgers, datasets, known repo bugfixes, direct QA). | Unfamiliar objectives, mid-project input outages, multi-branch readiness trade-offs, or evolving user steering. | Complex multi-file repository engineering, multi-source research with contradictions, and multi-stage `work_mode.py` workspace leases. |
| **Coordinator Configuration** | `enable_adaptive_planning=False`, `enable_model_action_selection=False`, `enable_procedure_learning=True`, `max_steps=5`, `max_replan_attempts=0`. | `enable_adaptive_planning=True`, `enable_model_action_selection=True` (only when `len(eligible_tcs) >= 2`), `enable_procedure_learning=True`, `max_steps=8`, `max_replan_attempts=1`. | `enable_adaptive_planning=True`, `enable_model_action_selection=True`, `enable_procedure_learning=True`, `max_steps=12`, `max_replan_attempts=2`, plus `work_mode.py` reversible file snapshots & mutation/holdout gates. |
| **Model & Budget Policy** | Role-based routing (`1.5b` fast QA / `3b` synthesis & code) + Phase 9 `L3` verified pre-escalation; `max_repair_attempts=2`. | Prefers `qwen2.5:3b` for `planning` / `plan_repair` (`512` tok cap) + deterministic `eligible_unexecuted_tool_verifier_options` pre-filtering; run budget cap `<= 6` inference calls. | Dedicated `qwen2.5:3b` (or cluster-routed larger node via `model_router`) with explicit run token/wall-time budget reservation, mandatory Step-6 selective subgraph replanning, and Step-7 human checkpointing on unresolved contradictions. |
| **Safety & Verification Invariants** | Identical across **all three modes**: `validate_proposed_action`, immutable `verified` contract protection, controller-signed `TrustedVerificationReceipt`s, `C1` per-contract protected-acceptance obligations, `M1` semantic entity-and-role grounding, and `L2` execution-backed attribution. | Identical — models can propose DAG structure and action ordering, **never** self-certification, unregistered tools, or workspace escape. | Identical + mandatory `linux_systemd_root_image_sandbox` containment (`protected_repo_verifier`) or explicit `Tier 2` operator approval gate before workspace mutation. |
| **Measured Cost / Benefit Justification** | Zero planning-inference overhead (`0.13–0.18 s` deterministic coordination; `1` worker call only when prose/code synthesis is required). | Adds `~1` planning call (`~600–850` tokens, `~5.5 s` on GTX 1650 SUPER) **only** when domain is unfamiliar or an active contract blocks, recovering workflows that `STANDARD` leaves `blocked`. | Amortizes `2–6` inference calls (`15–90 s`) across multi-artifact deliverables where independent sandbox/holdout verification prevents subtle 3B hallucinations (such as the `SUP-FARADAY` cross-entity misattribution caught in Phase 9). |

### Recommended Incremental Rollout Path (Next Engineering Phase)
1. Keep `execution_mode: Literal["standard", "adaptive", "deep_work"] = "standard"` defaulting to `"standard"` on `POST /api/v1/chat/deliberate` so 100% of existing API consumers and tests retain current behavior.
2. Map `"standard"` and `"adaptive"` directly to the verified coordinator parameters above via a single pure `resolve_execution_mode_policy(mode)` helper in `completion_policy.py`, and surface a 3-pill mode selector (`Standard` / `Adaptive` / `Deep Work`) in the deliberate chat UI alongside `procedure_learning_telemetry` and `open_obligations` badges.
