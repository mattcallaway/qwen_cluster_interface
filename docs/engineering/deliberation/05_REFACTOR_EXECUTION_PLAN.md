# 05 — Incremental Refactor & Remediation Execution Plan

Each phase lands as a clean, independently reviewable and reversible commit on `refactor/deliberation-engine-2026-12-14` with measured test evidence before advancing.

---

## Commit & Phase Sequence

### Commit 1 — Phase 0 & Phase 1: Architecture Docs, Characterization Harness & Red/Green Regression Suite
- Commit `docs/engineering/deliberation/01..08` + `unified_issue_register.json` + `functions_baseline.csv`.
- Add `tests/test_research_evidence_acceptance.py` (covering `A1`, `A2`, `A3`, `A4`, `A5`, `A6` with real temporary SQLite FTS5 and `execute_checkpointed_work_boundary`).
- Add `tests/test_deliberate_loop_characterization.py` (porting `lab.py`, `resume.py`, and `check_memo.py` into native `pytest` fixtures + SQLite query/connection counter baseline for `10_PERFORMANCE_BASELINE.md`).
- Record red-before-fix evidence for `DELIB-001..010` before applying any functional repair.

### Commit 2 — Phase 2: Behavior-Preserving Simplification
- Apply and verify `cleanup.patch` consolidations (`_delivery_step` helper for the 4 single-tool delivery records + unified clarification gate).
- Extract pure benchmark fixtures (`evaluate_next_action_appropriateness`, `run_action_selection_benchmark`) into `app/services/orchestration/deliberate_benchmarks.py` with re-export wrappers in `deliberate_loop.py`.
- Verify 100% parity against baseline characterization snapshots (zero schema or behavioral changes).

### Commit 3 — Phase 3A: P0/P1 Evidence Persistence, Epistemic Eligibility, Research Verification & Temporal Cutoffs (`DELIB-001`, `DELIB-002`, `DELIB-003`, `DELIB-008`)
- Implement immutable ordered domain-input revisions (`A -> B -> A` as 3 revisions, idempotent retry deduplication within revision, selective producer + downstream closure invalidation, pinned project `effective_as_of_date`) across both `deliberate_loop` and `app/routes/chat.py`.
- Fix `tool_catalogue.py` `search_and_retrieve_sources` eligibility partitioning, FTS pagination against crowding-out, contradiction surfacing, and `as_of_date` filtering/disclosure.
- Fix `_verify_research_synthesis` and `research_synthesis` handler so zero-hit or unsupported research never issues false `verified_for_scope` / `establishes_protected_acceptance=True` completion, while supporting explicit zero-match inventory requests.

### Commit 4 — Phase 3B: P0/P1 Completion Policy, Memo & Deliverable Verification, and Malformed/Missing Input Handling (`DELIB-004`, `DELIB-005`, `DELIB-006`, `DELIB-007`)
- Implement pure `decide_outcome()` separating partial execution (`verification_scope="partial_progress"`, `establishes_protected_acceptance=False`), blocked states, public-only diagnostics, and full verified completion.
- Validate foreign `run_id` mismatches, gate `record_procedure_outcome` to fire once per `(project_id, run_id, req_revision, evidence_revision)`, and fix `draft -> active -> completed` project status mirroring in `common.py`.
- Replace substring `_check_memo_text` with token-bounded supplier IDs + exact `Decimal` cost validation + conflicting-narrative rejection, recomputed inside `_verify_grounded_recommendation_memo` from staged bytes + authoritative comparison facts.
- Validate `financial_ledger` schema before `reconcile()` (eliminating `KeyError: 'total'`), persist resumable `awaiting_domain_input` contract blockers until new inputs arrive, and align Work Mode `_verify_work_deliverable_synthesis` + neutral pre-verification deliverable labels (`work_mode.py`).

### Commit 5 — Phase 3C: P1 Domain Resolution, Requirement Dependency Binding & Retry/Metric Accounting (`DELIB-009`, `DELIB-010`)
- Upgrade `detect_project_domain` to prioritize explicit contracts and scoped inputs, use token/phrase boundaries (`dispatch` != `patch`, `bug habitat` != `repository_bugfix`), and surface competing multi-domain intents cleanly.
- Replace hardcoded `tkey.startswith("t1_")` stale-rebinding heuristic with explicit contract requirement-binding policy.
- Separate per-call `max_steps`, durable contract `attempts_used`/`max_retries`, within-step repair turns, persistent evidence-aware loop fingerprints across resumes, and separate `tool_invocations` from `total_proposals`.

### Commit 6 — Phase 4: Modular Coordinator Decomposition (`DELIB-011`)
- Extract focused modules in dependency order:
  1. `procedure_learning.py` & `worker_inference.py`
  2. `verifiers.py` (preserving single `REGISTERED_CONTROLLER_VERIFIERS` object identity across all 24 keys)
  3. `domain_resolution.py`, `evidence_context.py`, `action_validation.py`, `repair_policy.py`
  4. `task_selection.py` & `completion_policy.py`
  5. `execution_handlers/simple_domains.py` (finance, dataset, research, web)
  6. `execution_handlers/supplier_workflow.py`
  7. `execution_handlers/repository_workflow.py`
- Keep `deliberate_loop.py` as the concise ~250–380 line central lifecycle controller + full public symbol re-export facade, extending anti-hardcoding source-inspection tests across all extracted modules.

### Commit 7 — Phase 5 & Phase 6: Adaptive Intelligence Integration & DB/Context Efficiency (`DELIB-012`, `DELIB-014`)
- Connect `query_verified_procedures()` (with revocation filtering) into model selection, repair feedback, and decomposition provenance.
- Connect candidate appropriateness scoring (`evaluate_next_action_appropriateness`) + optional validated model-assisted ranking (`parse_and_validate_model_action_proposal` -> `validate_proposed_action` -> deterministic fallback), failure-driven escalation/model adaptation (`1.5b -> 3b`, token budget step-up), and cross-domain contract DAG composition.
- Add `tests/test_adaptive_deliberation_transfer.py` proving transfer on unfamiliar & combined tasks.
- Wire revision-fenced `GLOBAL_WORKING_SET_CACHE` lookups and verified upstream comparison snapshot reuse (`t2 -> t3` when revisions match), recording pre/post SQLite query & latency metrics in `10_PERFORMANCE_BASELINE.md`.

### Commit 8 — Phase 7: Full Repository Verification, Live Worker Trials, Final Docs & CIS Refresh (`DELIB-013`)
- Run full repository `pytest` suite + live worker/Ollama verification + operational resilience checks (`DELIB-013`).
- Complete `09_REGRESSION_TEST_MATRIX.md`, `10_PERFORMANCE_BASELINE.md`, `11_IMPLEMENTATION_LOG.md`, and `12_FINAL_VALIDATION.md`.
- Refresh and validate the Codebase Intelligence System (`build_index`, `export_docs`, `validate_index` `9/9`, `test_cis_system.py` `4/4`).
