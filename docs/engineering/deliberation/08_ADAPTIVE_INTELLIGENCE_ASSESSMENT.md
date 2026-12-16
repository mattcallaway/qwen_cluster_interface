# 08 — Adaptive Intelligence & Anti-Overfitting Assessment

## 1. Baseline Capability Classification (`9f3baa4`)

Evaluated against the 7-tier classification scale required by Section 7 of the mission specification:

| Capability | Baseline Tier (`9f3baa4`) | Baseline Evidence | Phase 5 Target Tier |
|---|---|---|---|
| **Dynamic task decomposition** | **4 — Primarily template-driven** *(2 for caller-supplied `explicit_contracts`)* | `ensure_deliberate_task_contracts` (`L1666–2000`) accepts `explicit_contracts` or emits fixed 1-task / 3-task templates for 6 domains. | **2 → 1**: Add multi-domain compositional DAG builder + procedure-informed contract decomposition for compound/unfamiliar tasks. |
| **Adaptive selection of next action** | **3 — Implemented but disconnected** *(Benchmark-only)* | Live coordinator picks first topological ready contract (`L2580–2588`); `evaluate_next_action_appropriateness` (`L2140`) & `parse_and_validate_model_action_proposal` (`L1164`) are unused in live scheduling. | **1 — Fully operational**: Rank multiple ready candidates using appropriateness + procedure history + optional validated model ranking, gated by `validate_proposed_action`. |
| **Evidence-dependent decision making** | **2 — Operational under limited conditions** | `t2_evaluate_constraints` blocks when `feasible_count == 0`; `intake` blocks on material gaps. Weakened by `DELIB-001..003`. | **1 — Fully operational**: Immutable evidence revisions, empty-evidence detection, and evidence-bound loop keys. |
| **Alternative strategy generation** | **2 — Operational under limited conditions** | `build_sanitized_repair_feedback` (`L266–329`) generates 5-step failure feedback on `t3` memo and `t2` repo patch, but repeats identical model & token cap. | **1 — Fully operational**: Failure-specific strategy escalation (step up `max_tokens` on truncation, promote `1.5b -> 3b` on reasoning/code failure, avoid recorded failure patterns). |
| **Intelligent model selection** | **1 — Fully operational** *(improvable via procedure feedback)* | `select_model_for_role` (`L184–217`) + `model_router.select_node(..., enforce_verified=True)` routes by role, live health, RAM floor, and verified capability probe. | **1 — Fully operational** (enhanced with verified procedure model affinity). |
| **Recognition of insufficient information** | **2 — Operational under limited conditions** | Works for `awaiting_clarification` and missing supplier quotes (`AUD-01`), but fails on empty research (`DELIB-003`) and loops on missing ledger (`DELIB-006`). | **1 — Fully operational** across all domains. |
| **Failure-driven replanning** | **6 — Planned but unimplemented** *(in `deliberate_loop`; legacy `planner.py` has replan)* | Coordinator blocks after 2 attempts without reopening/adapting upstream evidence retrieval or escalating strategy. | **2 — Operational**: Reopen/request missing evidence on data-gap failures and escalate repair strategy within budget. |
| **Learning from previous experience** | **2 — Operational (Write-side only)** | `record_procedure_outcome` (`L553`) writes `procedure_outcome_registry` on completion (missing dedup & failure-pattern writes). | **1 — Fully operational**: Deduplicated success + structured failure-pattern recording. |
| **Reuse of verified procedures** | **3 — Implemented but disconnected** | `query_verified_procedures` (`L602`) and `revoke_procedure_outcome` (`L615`) have **0 production callers**. | **1 — Fully operational**: Queried during decomposition, model routing, and repair prompt construction (strictly excluding revoked entries). |
| **User-directed changes during execution** | **2 — Operational under limited conditions** | Requirement steering + `invalidate_dependency_closure` works (`test_increment19_general_coordinator_transfer_e2e.py`), but input replacement (`quotes_data`) was broken (`DELIB-001`) and `t1_` prefix was hardcoded (`DELIB-009`). | **1 — Fully operational**. |
| **Cross-domain task composition** | **4 / 6 — Work Mode supports compositional DAGs; `deliberate_loop` single-domain only** | `compositional_dag.py` / `work_mode.py` runs multi-block DAGs, whereas `detect_project_domain` picks a single domain string. | **1 — Fully operational**: Compose multi-stage cross-domain `project_task_contracts` DAGs when requirements span multiple domains (e.g., research + data/financial analysis). |
| **Independent evaluation of progress** | **2 — Operational under limited conditions** | Signed receipts + CAS revision fences in `working_memory.py` are strong, but weakened by `DELIB-003`, `DELIB-004`, `DELIB-005`, `DELIB-007`. | **1 — Fully operational**. |

---

## 2. Anti-Overfitting & Metric Honesty Audit (Section 8 Findings)

We audited `app/services/orchestration/` for hardcoded benchmark answers, fixture-specific routing, and inflated metrics:

1. **Domain-Specific Fallbacks in `deliberate_loop.py` Found & Scheduled for Generalization**:
   - `L1003`: `"allocator.py"` in `detect_project_domain` keyword list — fixture-specific filename from Increment 19 benchmark! Will generalize to generic `.py` module / test-suite patterns while preserving general Python bug-fix detection.
   - `L2403`: Hardcoded default `as_of_date: str = "2026-11-04"` — will preserve optional parameter compatibility while recording explicit per-project effective date policy (`DELIB-001`, `DELIB-008`).
   - `L3081, 3210, 3217, 3511`: Fallback strings `"batch_allocator/allocator.py"` and `"tests/test_allocator_public.py"` when workspace discovery finds no `.py` file — will replace with explicit missing-target blocker diagnostic when a workspace truly contains no Python source/test files rather than guessing a benchmark filename!
   - `L2596`: `if tkey.startswith("t1_"):` — convention shortcut replaced by explicit contract requirement-binding metadata (`DELIB-009`).
2. **Honest Metric Accounting Preserved & Strengthened**:
   - `model_tool_selection_accuracy` already honestly reports `"not_evaluated"` when `action_origin != "model_proposal"` (`test_increment19_review_remediation.py:116`). We will preserve this strict separation and fix `L3087–3090` where `t1_inspect_and_reproduce` double-counted `total_proposals` for an internal second tool call (`DELIB-010`).
   - Benchmark execution (`run_action_selection_benchmark` in `deliberate_benchmarks.py`) never writes to live project tables or credits production `tool_selection_stats`.

---

## 3. Phase 8–10 Post-Refactor Capability Reassessment (`HEAD`)

Following independent post-refactor review against `5ba8e55ce3e918103c197d34f88d00fed559d22d` (`Antigravity_Qwen_Handoff.md`), we resolved three remaining intelligence-integrity gaps and verified mid-project replanning on live local hardware:

1. **Execution-Backed Model Attribution (`DELIB-019` / `L2`, Tier 1)**:
   - Eliminated false `preferred_model` (`qwen2.5:3b`) credit on deterministic and fallback runs (`model_id` is now `NULL` unless an authenticated `worker_task_leases` + `worker_executions` record produced an accepted verified contract output), and isolated pre-Migration-29 rows as `producing_actor_kind = 'legacy_unverified'`.
2. **Four-Stage Procedural Learning Lifecycle (`DELIB-020` / `L3`, Tier 1)**:
   - Separated `retrieved`, `eligible`, `applied`, and `outcome_verified` in `procedure_learning_telemetry`. Connected eligible verified procedures and failure patterns to `model_pre_escalation` (`select_model_for_role`), `token_budget_pre_escalation`, `parallel_contract_ordering` (`score_eligible_contract`), `dynamic_planning_guidance`, and `attempt1_failure_avoidance_guard`.
3. **Bounded Mid-Project Adaptive Replanning (`DELIB-021` / `P10` + `DELIB-027` / `P10.2`, Tier 2 Opt-In by Design)**:
   - Added `attempt_adaptive_mid_project_replan` + `validate_and_apply_mid_project_replan` + `find_uncovered_active_requirements` (active when `enable_adaptive_planning=True`, keeping production defaults `False`), preserving already-`verified` contracts immutably without re-execution while handling **both** (a) mid-project blocked/failed task recovery and (b) newly steered active deliverables arriving without any failed task (while strictly ignoring irrelevant attached project evidence lacking a requirement change). Full empirical tables, committed raw paired trial JSONs (`evidence/`), and the `STANDARD` / `ADAPTIVE` / `DEEP WORK` mode architecture are recorded in [13_EXECUTION_MODES_AND_PHASE_10_REPORT.md](13_EXECUTION_MODES_AND_PHASE_10_REPORT.md).
