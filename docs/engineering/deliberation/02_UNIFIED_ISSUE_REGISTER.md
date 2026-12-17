# 02 — Unified Engineering Issue Register

> Machine-readable authoritative companion: [unified_issue_register.json](unified_issue_register.json)

Every issue discovered in `Qwen_Antigravity_Audit.md`, `Qwen_Loop_Review.md`, `Qwen_Loop_Package.zip`, and our independent source investigation is tracked below with all 14 required fields.

---

## Summary Table

| Issue ID | Priority | Classification | Source | Location | Status | Commit |
|---|---|---|---|---|---|---|
| `DELIB-001` | **P0** | Correctness | Loop Review #1 + Independent (`chat.py`) | `evidence_context.py`, `deliberate_loop.py`, `routes/chat.py:862–869` | **Resolved** | `e39cb79` |
| `DELIB-002` | **P0** | Correctness | Audit A1 | `tool_catalogue.py` (`search_and_retrieve_sources`) | **Resolved** | `e39cb79` |
| `DELIB-003` | **P0** | Correctness | Audit A2 + Loop Review #4c | `verifiers.py:_verify_research_synthesis`, `simple_domains.py` | **Resolved** | `e39cb79` |
| `DELIB-004` | **P0** | Correctness | Loop Review #2 + Independent (`common.py`) | `completion_policy.py`, `procedure_learning.py`, `states.py`, `common.py` | **Resolved** | `1e83f99` |
| `DELIB-005` | **P0** | Correctness | Loop Review #3 | `completion_policy.py`, `verifiers.py`, `supplier_workflow.py` | **Resolved** | `1e83f99` |
| `DELIB-006` | **P1** | Reliability / Correctness | Loop Review #4a, #4b | `financial_ledger.py`, `tool_catalogue.py`, `execution_handlers/__init__.py` | **Resolved** | `1e83f99` |
| `DELIB-007` | **P1** | Correctness | Audit A3 | `verifiers.py:_verify_work_deliverable_synthesis`, `work_mode.py`, `compositional_dag.py` | **Resolved** | `1e83f99` |
| `DELIB-008` | **P1** | Correctness | Audit A4 | `tool_catalogue.py`, `evidence_context.py` | **Resolved** | `e39cb79` |
| `DELIB-009` | **P1** | Intelligence / Routing | Audit A5 + Loop Review #5a | `domain_resolution.py`, `task_selection.py` | **Resolved** | `45b20e9` |
| `DELIB-010` | **P1** | Reliability / Maintenance | Loop Review #5c | `deliberate_loop.py`, `task_selection.py`, `execution_handlers/` | **Resolved** | `45b20e9` |
| `DELIB-011` | **P1** | Architecture / Maintenance | Loop Review + Prompt §5 | `deliberate_loop.py` + 10 extracted modules + `execution_handlers/` | **Resolved** | `78fe782`, `2de42c1` |
| `DELIB-012` | **P1** | Intelligence | Loop Review #5b + Prompt §7/8 | `deliberate_loop.py`, `task_selection.py`, `procedure_learning.py` | **Resolved** | `eb7357f` |
| `DELIB-013` | **P2** | Reliability | Audit A6 | `app/services/worker.py`, `working_memory.py` | **Resolved** (`2026-12-14`) | `248dffc` |
| `DELIB-014` | **P2** | Performance | Independent Discovery + Prompt §6 | `app/database.py`, `telemetry.py`, `working_memory.py`, `supplier_workflow.py` | **Resolved** (`2026-12-14`) | `eb7357f` |
| `DELIB-015` (`C1`) | **P0** | Correctness | Post-Refactor Handoff (`probe.py` `C1`) + Sibling Audit | `completion_policy.py`, `deliberate_loop.py`, `task_selection.py`, `repository_workflow.py`, `supplier_workflow.py` | **Open** *(follow-up to `DELIB-004`, `DELIB-009`)* | Pending |
| `DELIB-016` (`L1`) | **P0** | Correctness / Learning | Post-Refactor Handoff (`probe.py` `L1`) | `procedure_learning.py`, `completion_policy.py`, `app/migrations.py` (`M29`) | **Open** *(reopens dedup scope of `DELIB-004`)* | Pending |
| `DELIB-017` (`M1`) | **P0** | Correctness / Verification | Post-Refactor Handoff (`probe.py` `M1`) | `completion_policy.py`, `supplier_workflow.py`, `verifiers.py` | **Open** *(reopens grounding scope of `DELIB-005`)* | Pending |
| `DELIB-018` (`D1`) | **P1** | Correctness | Post-Refactor Handoff (`probe.py` `D1`) + Sibling Audit | `deliberate_loop.py`, `evidence_context.py`, `routes/chat.py`, `tool_catalogue.py`, `supplier_workflow.py` | **Open** *(reopens date-pinning scope of `DELIB-001`, `DELIB-008`)* | Pending |
| `DELIB-019` (`L2`) | **P1** | Learning / Attribution | Post-Refactor Handoff (`probe.py` `L2`) | `completion_policy.py`, `procedure_learning.py`, `worker_inference.py`, `app/migrations.py` (`M29`) | **Open** *(follow-up to `DELIB-012`)* | Pending |
| `DELIB-020` (`L3`) | **P1** | Intelligence / Learning | Post-Refactor Handoff (`L3`) + Independent Trace | `procedure_learning.py`, `deliberate_loop.py`, `task_selection.py`, `worker_inference.py`, `repository_workflow.py`, `supplier_workflow.py` | **Open** *(reopens application scope of `DELIB-012`)* | Pending |
| `DELIB-021` (`P10`) | **P1** | Adaptive Intelligence | Post-Refactor Handoff (`Phase 10`) | `task_selection.py`, `deliberate_loop.py`, `routes/chat.py`, `work_mode.py`, `13_EXECUTION_MODES_AND_PHASE_10_REPORT.md` | **Open** *(follow-up to `DELIB-012`)* | Pending |

---

## Detailed Issue Specifications

### `DELIB-001` — Evidence Persistence, Immutable Revisions, and Selective Invalidation
- **Priority**: P0 · **Classification**: Correctness · **Source**: Loop Review #1, `resume.py`, Independent Discovery (`app/routes/chat.py:862–884`)
- **Location**: `app/services/orchestration/deliberate_loop.py:_load_project_domain_inputs` (`L2003–2093`), `app/routes/chat.py:_init_deliberate_project` (`L862–884`), `app/services/orchestration/working_memory.py:record_epistemic_item` (`L625–636`)
- **Evidence**: `resume_before.json` — Call 1 persists `SUP-A` rev 1 (`$55`); Call 2 passes `SUP-A` rev 2 (`$77`), `t2_evaluate_constraints` computes `$770.00`, yet subsequent `_load_project_domain_inputs` still returns rev 1 (`$55`). Call 3 (`quotes_data=None`) synthesizes memo mixing `t2`'s `$770.00` summary with rev 1 stored quotes.
- **Root cause**: `idempotency_key=f"intake:raw_quotes:{project_id}"` has no content hash or revision sequence, so `record_epistemic_item` deduplicates and discards changed inputs. Also lacks revisioned updates for `financial_ledger`, `dataset_rows`, `research_queries`, `web_app_bundle`, `workspace_path`, `holdout_test_dir`, and lacks per-project `effective_as_of_date` pinning.
- **Dependencies**: `working_memory.py` (`invalidate_dependency_closure`), `routes/chat.py`, `evidence_context.py`.
- **Proposed correction**: Introduce immutable input snapshot revisions (`input_kind`, `input_revision`, `canonical_sha256`, `effective_as_of_date`). Identical digest against current active snapshot deduplicates idempotently; changed digest (including `A -> B -> A` as revisions `1 -> 2 -> 3`) marks prior snapshot `'superseded'`, records new revision, and invalidates (`status='stale'`, preserving historical receipts) only the producer task(s) bound to `input_kind` and their downstream dependency closure.
- **Regression risk**: `test_increment18_live_native_project_e2e.py`, `test_increment19_general_coordinator_transfer_e2e.py`, `test_audit_r3_grounding_tools_finance_memory.py`.
- **Acceptance criteria**: `A -> B` persists `B` across resume and invalidates dependent tasks while preserving unrelated verified tasks; `A -> B -> A` yields revisions `1, 2, 3`; repeating `B` is idempotent at revision `2`; recheck before publication blocks mixed-revision outputs.
- **Verification**: Characterization + new unit/integration tests in `tests/test_deliberate_loop_characterization.py`.
- **Status**: Open · **Commit**: Pending

### `DELIB-002` — Epistemic Search Eligibility Partitioning (`search_and_retrieve_sources`)
- **Priority**: P0 · **Classification**: Correctness · **Source**: Audit A1 (`probe.py`)
- **Location**: `app/services/orchestration/tool_catalogue.py:execute_tool` (`L1547–1596`), `deliberate_loop.py` (`L3701–3737`)
- **Evidence**: `probe.py` — `("source_observation", "failed")` enters `sources`; `("supported_claim", "blocked")` enters `claims`; unknown categories hit `else: sources.append(entry)`.
- **Root cause**: Category dispatch precedes verification-status and contradiction-qualifier filtering; FTS `limit=20` fetches top BM25 rows without excluding `failed`/`blocked` or separating ineligible records.
- **Dependencies**: `working_memory.py` (`WorkingMemoryRetriever.search_project_epistemic_fts`), `DELIB-003`, `DELIB-008`.
- **Proposed correction**: Partition by eligibility first:
  - Contradictory/failed/blocked items (`verification_status in ("failed", "blocked")` or contradiction markers in qualifiers) -> `contradictions` / `excluded_items` with explicit exclusion reasons.
  - Eligible `source_observation` / `verified_artifact` (`verification_status in ("observed", "supported", "verified_for_scope")`) -> `sources`.
  - Eligible `supported_claim` / `derived_result` (`verification_status in ("supported", "verified_for_scope")`) -> `claims`.
  - Unrecognized categories or unverified proposals (`proposed`, `unknown`, `partial`, `hypothesis_or_estimate`, `model_proposal`) -> `excluded_items` (never `sources` or `claims`).
  - Over-fetch/paginate eligible FTS candidates so 20 rejected hits cannot crowd out eligible hits, and render contradictions/unresolved questions in research synthesis reports.
- **Regression risk**: `test_audit_r3_grounding_tools_finance_memory.py`.
- **Acceptance criteria**: Parameterized `category x verification_status x contradiction` matrix passes 100%; 25 rejected rows + 2 eligible rows still surfaces both eligible rows.
- **Verification**: `tests/test_research_evidence_acceptance.py`.
- **Status**: Open · **Commit**: Pending

### `DELIB-003` — Empty Research & Uncited Synthesis Verification (`_verify_research_synthesis`)
- **Priority**: P0 · **Classification**: Correctness · **Source**: Audit A2 + Loop Review #4c
- **Location**: `app/services/orchestration/deliberate_loop.py` (`L1373–1385, 3701–3748`), `working_memory.py` (`L1790–1963`)
- **Evidence**: `lab.py` case `research` (`"Research xylophonelake and cite sources."`) completes with 0 sources, 0 claims, signed receipt, `verification_scope='verified_for_scope'`, and `establishes_protected_acceptance=True`.
- **Root cause**: `_verify_research_synthesis` checks only `isinstance(sources, list)` and `isinstance(claims, list)` + `artifact_published`.
- **Dependencies**: `DELIB-002`, `DELIB-004`.
- **Proposed correction**: Distinguish retrieval execution from research objective fulfillment:
  - When objective/contract requires cited sources or supported findings (default for `research_synthesis` unless explicit negative-inventory / coverage-audit mode is requested), require `>= 1` eligible supporting source or claim with traceable `[item_id]` references verified against both the eligible retrieval set and the staged artifact bytes.
  - When zero eligible evidence exists for a citation-requiring objective, do NOT issue a `verified_for_scope` completion receipt; record honest missing-evidence state (`clarify` / `blocked` / `incomplete` with `establishes_protected_acceptance=False`).
  - Support explicit negative-search / inventory audit mode when requested (`allow_empty_inventory=True` or explicit inventory objective) with `verification_scope="scoped_zero_match_inventory"` and `establishes_protected_acceptance=False`.
- **Regression risk**: `test_audit_r3_grounding_tools_finance_memory.py`, `test_increment20_work_mode_compositional_dag.py`.
- **Acceptance criteria**: Empty/rejected-only/dangling-ref/contradicted research stays unaccepted; valid supported finding verifies end-to-end; explicit inventory mode succeeds with scoped non-protected status.
- **Verification**: `tests/test_research_evidence_acceptance.py`.
- **Status**: Open · **Commit**: Pending

### `DELIB-004` — Completion Semantics, Premature Protected Acceptance, Duplicate Learning & Project Status Mirror
- **Priority**: P0 · **Classification**: Correctness · **Source**: Loop Review #2 + Independent Discovery (`common.py`, `states.py`)
- **Location**: `deliberate_loop.py` (`L2447–2449, 3826–3931`), `common.py` (`L120–174`)
- **Evidence**: `lab.py` cases `partial 0`, `partial 1`, and `zero 0` return `final_cycle_phase='execute'` with `verification_scope='verified_for_scope'` and `establishes_protected_acceptance=True`. Repeated call `research 1` inserts duplicate `procedure_outcome_registry` row. Direct project execution logs `Cannot change project status from draft to completed`.
- **Root cause**: Optimistic initialization of `verification_scope` / `establishes_protected_acceptance` at `L3828–3829`; missing `decide_outcome()` separation between `integration_check` and full contract completion; unguarded `record_procedure_outcome`; `run_id` overwritten at `L2448`; `draft` projects never transitioned to `active` when run enters `RUNNING`.
- **Dependencies**: `working_memory.py`, `common.py`, `states.py`, `routes/chat.py`.
- **Proposed correction**:
  - Extract pure `decide_outcome()` mapping:
    - Parked/cancelling -> preserve stopped state (`dispatch_stopped`, `establishes_protected_acceptance=False`).
    - Pending/ready/stale tasks remaining -> `final_cycle_phase="execute"`, `verification_scope="partial_progress"`, `establishes_protected_acceptance=False`.
    - Blocked task(s) or failed integration check after all tasks attempted -> `final_cycle_phase="blocked"`, `verification_scope="blocked"`, `establishes_protected_acceptance=False` (surfacing conflicts/uncovered requirements).
    - Repository diagnostics without protected holdout suite -> `final_cycle_phase="verify"`, `verification_scope="public_diagnostics_passed"`, `establishes_protected_acceptance=False`.
    - All required contracts `verified` with current requirement & input revisions + `integration_verified=True` -> `final_cycle_phase="completed"`, `verification_scope="verified_for_scope"`, `establishes_protected_acceptance` `True` (or scoped per domain policy).
  - Validate caller `run_id` if provided (raise `ValueError` on foreign project `run_id` mismatch instead of silently overwriting).
  - Deduplicate `record_procedure_outcome` on `(project_id, evidence_run_id, procedure_key, verification_digest)` so repeated calls on a completed project never double-record learning.
  - In `sync_run_state_with_working_memory`, transition `draft` projects to `active` when entering `RUNNING` (and `draft -> active -> completed` cleanly when a single-call durable project completes) eliminating mirror warnings.
- **Regression risk**: All `test_increment18_*` and `test_increment19_*` suites checking `final_cycle_phase`, `verification_scope`, `establishes_protected_acceptance`.
- **Acceptance criteria**: Partial runs report `establishes_protected_acceptance=False` and `verification_scope='partial_progress'`; completed runs report `completed` once and write exactly 1 learning record; zero project mirror warnings.
- **Verification**: `tests/test_deliberate_loop_characterization.py` and full `test_increment18/19_*` suite.
- **Status**: Resolved & Extended in Phase 8 (`DELIB-015` `76cbed7`, `DELIB-016` `c80eb22`) · **Commit**: `1e83f99`, `76cbed7`, `c80eb22`

### `DELIB-005` — Supplier Recommendation Memo Exact Decimal & Identifier Verification
- **Priority**: P0 · **Classification**: Correctness · **Source**: Loop Review #3 (`check_memo.py`)
- **Location**: `deliberate_loop.py` (`L1285–1294, 2871–3037`)
- **Evidence**: `predicate.json` — With `SUP-A` and `550.00` expected, `_check_memo_text` passes `"I recommend SUP-A at USD 1550.00..."`, `"I recommend SUP-AB at USD 550.00..."`, and `"I recommend SUP-A at USD 550.99..."`.
- **Root cause**: Substring matching (`expected_sup in memo_text`, `norm_cost_int in norm_memo`), plus `_verify_grounded_recommendation_memo` trusting caller-precomputed `raw["memo_checks"]`.
- **Dependencies**: `verifiers.py`, `working_memory.py` (`execute_checkpointed_work_boundary`).
- **Proposed correction**:
  - Match supplier IDs on strict identifier token boundaries (`(?<![A-Za-z0-9_-])SUP-A(?![A-Za-z0-9_-])`).
  - Parse all currency/numeric cost assertions via exact `Decimal` tokenization (allowing `$550`, `$550.00`, `USD 550.00`, `$1,550.00`), requiring exact `Decimal(expected_cost)` match AND rejecting conflicting recommended cost figures or recommendations of disqualified/non-recommended supplier IDs in the narrative body even when the markdown header is controller-rendered.
  - Recompute all mandatory checks inside `_verify_grounded_recommendation_memo` directly from staged artifact content (`staged` / `raw["staged_markdown"]` + CAS bytes) and authoritative comparison snapshot (`expected_supplier`, `expected_total_cost`, `expected_revision`, `disqualified_ids`, `all_option_costs`).
- **Regression risk**: `test_increment18_live_native_project_e2e.py`, `test_increment19_general_coordinator_transfer_e2e.py`.
- **Acceptance criteria**: All 6 `check_memo.py` cases + competing amounts, comma formatting, trailing zeros, multiple suppliers, and correct-header/wrong-body cases pass 100%; live Ollama `qwen2.5:3b` synthesis still passes cleanly.
- **Verification**: Unit + live worker memo verification tests.
- **Status**: Resolved & Extended in Phase 8 (`DELIB-017` `991237e`) · **Commit**: `1e83f99`, `991237e`

### `DELIB-006` — Financial Schema Pre-Validation & Resumable Missing-Input Blockers
- **Priority**: P1 · **Classification**: Reliability / Correctness · **Source**: Loop Review #4a, #4b
- **Location**: `deliberate_loop.py` (`L3056–3068, 3590–3608, 3645–3658, 3751–3767`), `financial_ledger.py` (`L282–290`)
- **Evidence**: `lab.py` `finance 0` raises `KeyError: 'total'`; `no ledger 0/1` repeatedly attempts and blocks without updating persisted contract state.
- **Root cause**: `reconcile_grant_budget_ledger` accesses `payload['total']` without validating required keys (`total`, item `cost_id`/`amount`, fund `fund_id`/`amount`, allocation `cost_id`/`fund_id`/`amount`), and `deliberate_loop.py` missing-input guards `break` without persisting `status='blocked'` + `blocked_input_revision` on `project_task_contracts`.
- **Dependencies**: `financial_ledger.py`, `tool_catalogue.py`, `DELIB-001`.
- **Proposed correction**: Validate financial ledger schema in `financial_ledger.py` / handler before `reconcile()`, returning structured field-level validation errors (`missing_required_field:total`, etc.) with `valid=False` and failing `_verify_financial_reconciliation` when schema/structural input is invalid (no false success receipt). When required domain inputs are missing, persist resumable blocker metadata on the contract and memory state (`awaiting_domain_input:<kind>`); automatically re-open the contract to `ready` as soon as `record_project_domain_inputs` supplies the missing input!
- **Regression risk**: `test_audit_r3_grounding_tools_finance_memory.py`.
- **Acceptance criteria**: `{'items': []}` never raises `KeyError`, emits field-level repair diagnostic and no verified receipt; resuming without supplying missing input does not re-execute unchanged failed work, while supplying the missing input immediately unblocks and completes.
- **Verification**: Characterization & adversarial input tests.
- **Status**: Open · **Commit**: Pending

### `DELIB-007` — Work Mode Deliverable Verification Alignment & Neutral Pre-Verification Labels
- **Priority**: P1 · **Classification**: Correctness · **Source**: Audit A3
- **Location**: `deliberate_loop.py:_verify_work_deliverable_synthesis` (`L1518–1531`), `work_mode.py` (`L1706–1835`)
- **Evidence**: `work_mode.py:1810–1818` creates a deliverable with description `"Verified Work Mode deliverable..."` prior to checkpoint verification and skips updating existing project deliverables on repeat runs; `_verify_work_deliverable_synthesis` accepts `provenance_entries_count >= 0` even when upstream stages were required.
- **Root cause**: Premature deliverable registration before `execute_checkpointed_work_boundary` returns, and lack of `required_upstream_count` / receipt check in `obs_payload` and `_verify_work_deliverable_synthesis`.
- **Dependencies**: `work_mode.py`, `app/services/deliverables.py`.
- **Proposed correction**: Pass `required_upstream_stage_keys` and verified upstream receipt/hash summary into `obs_payload`; in `_verify_work_deliverable_synthesis`, allow `0` entries ONLY for genuine direct single-stage drafts (`len(required_upstream_stage_keys) == 0`) while requiring all upstream stage keys to match current verified receipts/hashes for multi-stage work; register/update project deliverable description with neutral `"Draft Work Mode deliverable..."` before boundary or update to `"Verified..."` only after checkpoint receipt succeeds, updating cleanly across repeat runs in the same project.
- **Regression risk**: `test_increment20_work_mode_compositional_dag.py`.
- **Acceptance criteria**: Missing/revoked/stale upstream receipt fails `_verify_work_deliverable_synthesis` and never displays `"Verified"` in deliverables; direct single-stage draft and valid multi-stage DAG pass cleanly.
- **Verification**: `tests/test_research_evidence_acceptance.py` & `test_increment20_work_mode_compositional_dag.py`.
- **Status**: Open · **Commit**: Pending

### `DELIB-008` — Temporal Cutoff (`as_of_date`) Filtering & Coverage Disclosure in Research Retrieval
- **Priority**: P1 · **Classification**: Correctness · **Source**: Audit A4
- **Location**: `tool_catalogue.py` (`L1271–1274, 1551, 1590`), `deliberate_loop.py` (`L3705–3708`)
- **Evidence**: `as_of_date` is echoed into output JSON without comparing item effective/observed timestamps or flagging undated records.
- **Root cause**: Unimplemented cutoff evaluation in `search_and_retrieve_sources` and omitted argument in `deliberate_loop.py:3707`.
- **Dependencies**: `DELIB-001`, `DELIB-002`.
- **Proposed correction**: Define `as_of_date` contract explicitly (ISO-8601 UTC date `YYYY-MM-DD` evaluated against explicit item `qualifiers.effective_date` / `published_date` when present, with `temporal_coverage: "explicit_date_filtered" | "undated_items_disclosed"`). Exclude items dated strictly after `as_of_date` into `excluded_items` (`reason="after_as_of_date"`), disclose items lacking explicit dates (`undated_source_count`), and forward the project's pinned `effective_as_of_date` from `deliberate_loop.py`.
- **Regression risk**: `test_audit_r3_grounding_tools_finance_memory.py`.
- **Acceptance criteria**: Items before, on, after, and without dates are deterministically filtered/disclosed with UTC date semantics.
- **Verification**: `tests/test_research_evidence_acceptance.py`.
- **Status**: Open · **Commit**: Pending

### `DELIB-009` — Token/Phrase-Bounded Domain Resolution, Mixed-Domain Handling & Explicit Requirement Dependencies
- **Priority**: P1 · **Classification**: Intelligence / Routing · **Source**: Audit A5 + Loop Review #5a
- **Location**: `deliberate_loop.py:detect_project_domain` (`L959–1015`), `advance_deliberate_project` (`L2595–2605`)
- **Evidence**: `"Research dispatch logistics and cite sources."` classifies as `repository_bugfix` (`"patch"` in `"dispatch"`); `"Study bug habitat biodiversity"` classifies as `repository_bugfix` (`"bug"` without software context); `L2596` uses `tkey.startswith("t1_")`.
- **Root cause**: Raw substring `in` checks without word boundaries or domain-signal scoring, and hardcoded `t1_` naming convention during stale contract rebinding.
- **Dependencies**: `domain_resolution.py`, `task_selection.py`, `working_memory.py`.
- **Proposed correction**:
  - Priority order in `detect_project_domain` / `resolve_project_domain`:
    1. Existing persisted task contracts (if custom/already decomposed) or explicit `domain` in intake qualifiers.
    2. Scoped structured domain inputs (`workspace_path`, `financial_ledger`, `dataset_rows`, `web_app_bundle`, `research_queries`, `raw_quotes`) from active epistemic revisions.
    3. Word-boundary (`\b...\b`) and multi-word phrase scoring across active requirements (`repository_bugfix` requires software/code signals when generic words like `bug`/`patch` appear; `\bpatch\b` never matches `dispatch`).
    4. Competing strong multi-domain signals: compose multi-stage cross-domain contract DAG when compatible (e.g., research + structured dataset/financial analysis) or return `awaiting_clarification` when mutually ambiguous without structured inputs.
  - Replace `tkey.startswith("t1_")` at `L2596` with explicit contract requirement-binding metadata (`rebind_policy` / `bound_requirement_kinds` stored on the contract, preserving root inspection contracts' scoped requirement IDs regardless of arbitrary custom task key names).
- **Regression risk**: `test_audit_r3_grounding_tools_finance_memory.py`, `test_increment19_*`.
- **Acceptance criteria**: `"dispatch"`, `"bug habitat"`, `"software patch"`, mixed research+dataset requests, and arbitrary non-`t1_` custom contract names behave accurately end-to-end.
- **Verification**: `tests/test_research_evidence_acceptance.py` & `tests/test_deliberate_loop_characterization.py`.
- **Status**: Open · **Commit**: Pending

### `DELIB-010` — Unified Retry Accounting, Persistent Evidence-Aware Loop Detection & Honest Tool/Proposal Metrics
- **Priority**: P1 · **Classification**: Reliability / Maintenance · **Source**: Loop Review #5c
- **Location**: `deliberate_loop.py` (`L1079, 2544–2546, 2695–2708, 2926, 3087–3090, 3260`)
- **Evidence**: `previous_action_signatures` resets on every `advance_deliberate_project` call; `L3087–3090` increments `total_proposals` for an internal second tool call; `max_steps=0` executes 1 step via `max(1, int(max_steps))`.
- **Root cause**: Conflation of three distinct counters (per-call `max_steps`, durable contract `attempts_used`/`max_retries`, within-attempt model repair turns `max_repair_turns`), ephemeral in-RAM signature dict, and overloading `total_proposals` for secondary tool calls.
- **Dependencies**: `repair_policy.py`, `completion_policy.py`.
- **Proposed correction**:
  - Separate and document: (a) per-call scheduling budget (`max_steps`; support `max_steps=0` preview/status-only option via explicit `allow_zero_step_preview` or documented minimum 1 on `chat.py` while keeping backward compatibility), (b) durable contract attempt count (`attempts_used` vs `max_retries`), and (c) within-step bounded model repair turns.
  - Persist action-attempt fingerprint `(task_key, selected_tool, req_revision, input_revision_digest, last_error_class)` in contract metadata so repeated identical failures across resumes halt cleanly, while new evidence or steered requirements reset and reopen within budget.
  - Stop double-incrementing `total_proposals` at `L3087–3090`; track `tool_invocations` separately in `tool_selection_stats` while keeping all existing `tool_selection_stats` keys backward-compatible.
- **Regression risk**: `test_increment19_coordinator_adversarial_limits.py`, `test_increment19_review_remediation.py`.
- **Acceptance criteria**: Resuming an unchanged failing task respects durable retry budget; supplying updated evidence reopens cleanly; `total_proposals` equals actual action proposals (`1` per scheduled contract proposal) while `tool_invocations` counts every tool execution (`2` for repo inspect + public test run).
- **Verification**: `tests/test_deliberate_loop_characterization.py`.
- **Status**: Open · **Commit**: Pending

### `DELIB-011` — Modular Decomposition of Monolithic `deliberate_loop.py` (`3,933` -> Focused Modules + ~300-Line Coordinator)
- **Priority**: P1 · **Classification**: Architecture / Maintenance · **Source**: Loop Review + Prompt §5
- **Location**: `app/services/orchestration/deliberate_loop.py` (`L1–3933`)
- **Evidence**: `3,933` physical lines, `48` top-level functions, `1,540`-line `advance_deliberate_project` with `63` `if/elif` branches.
- **Root cause**: Organic growth across Increments 18–21 placing policies, worker inference, procedure registry, verifiers, benchmarks, and 10 execution workflows into one file.
- **Dependencies**: `work_mode.py`, `working_memory.py`, `routes/chat.py`, `routes/orchestration.py`, all 13 `test_increment18/19_*` test modules.
- **Proposed correction**: Decompose incrementally behind stable re-exports in `deliberate_loop.py`:
  - `app/services/orchestration/deliberate_benchmarks.py` (action appropriateness scorer + benchmark suite)
  - `app/services/orchestration/procedure_learning.py` (`record_procedure_outcome`, `query_verified_procedures`, `revoke_procedure_outcome`)
  - `app/services/orchestration/worker_inference.py` (`select_model_for_role`, `detect_generation_truncation`, `execute_native_worker_inference`, direct-response helpers)
  - `app/services/orchestration/domain_resolution.py` (`classify_request_mode`, `extract_constraints_from_ledger`, `detect_project_domain`, multi-domain contract decomposition)
  - `app/services/orchestration/evidence_context.py` (immutable domain input snapshots, revision hashing, selective invalidation, `build_coherent_user_status`)
  - `app/services/orchestration/action_validation.py` (`FORBIDDEN_PROPOSAL_AUTHORITY_KEYS`, `validate_proposed_action`, `parse_and_validate_model_action_proposal`, `summarize_operational_decision`)
  - `app/services/orchestration/verifiers.py` (`10` deliberate verifiers + `14` Work Mode verifiers exported via the exact `REGISTERED_CONTROLLER_VERIFIERS` mapping object)
  - `app/services/orchestration/repair_policy.py` (`build_sanitized_repair_feedback`, `build_repository_repair_prompt`, `extract_python_code_from_model_response`, durable loop-fingerprint tracking)
  - `app/services/orchestration/task_selection.py` (`select_ready_contract`, requirement/evidence rebinding, adaptive candidate ranking)
  - `app/services/orchestration/completion_policy.py` (`decide_outcome`, `summarize_tool_selection_stats`, learning-once gate)
  - `app/services/orchestration/execution_handlers/` (`simple_domains.py`, `supplier_workflow.py`, `repository_workflow.py`)
  - `app/services/orchestration/deliberate_loop.py` (central ~250–380 line coordinator + full public symbol re-exports preserving monkeypatch forwarding and source-inspection invariants).
- **Regression risk**: Monkeypatched module globals (`model_router`, `get_db_connection`, `execute_native_worker_inference`) and source-inspection tests (`test_increment19_fresh_variants_transfer_e2e.py:678`, `test_increment19_review_remediation.py:106`).
- **Acceptance criteria**: `advance_deliberate_project` is ~250–400 lines with <20 branches; all 48 original symbols & `REGISTERED_CONTROLLER_VERIFIERS` (`24` keys) remain importable from `deliberate_loop`; source-inspection tests extended to cover all extracted modules.
- **Verification**: Full repository `pytest` suite + CIS `validate_index` (`9/9`).
- **Status**: Open · **Commit**: Pending

### `DELIB-012` — Connecting Adaptive Intelligence: Procedure Retrieval, Eligible-Action Ranking, Strategy Escalation & Cross-Domain Composition
- **Priority**: P1 · **Classification**: Intelligence · **Source**: Loop Review #5b + Prompt §7 & §8
- **Location**: `deliberate_loop.py` (`L553–622, 1164–1228, 1666–2000, 2140–2230, 2578–2653`)
- **Evidence**: `query_verified_procedures` has 0 production callers; `evaluate_next_action_appropriateness` and `parse_and_validate_model_action_proposal` are unused by `advance_deliberate_project`; failure retries reuse the same model/strategy without consulting prior failure patterns; mixed-domain requests cannot compose multi-domain contract DAGs.
- **Root cause**: Increment 18/19 built the learning, action-proposal validation, and appropriateness primitives as verified building blocks, while the coordinator loop remained wired only to static per-domain templates.
- **Dependencies**: `DELIB-009`, `DELIB-011`.
- **Proposed correction**:
  1. **Active Verified Procedure Reuse**: Query `query_verified_procedures(domain)` at planning & step selection to surface verified model preferences, known failure patterns to avoid, and proven contract decomposition hints (excluding revoked procedures), recording `reused_procedure_ids` in decision provenance.
  2. **Adaptive Eligible-Action Selection & Model Advisory Ranking**: When multiple ready contracts exist or an unfamiliar/multi-domain objective is decomposed, score eligible actions using `evaluate_next_action_appropriateness` + optional model-assisted ranking (`opt-in / multi-candidate` via `parse_and_validate_model_action_proposal`), passing **every** candidate through `validate_proposed_action` with deterministic fallback and truthful `action_origin` (`template`, `caller_supplied_contract`, `verified_procedure`, `model_proposal`, `controller_policy`).
  3. **Failure-Driven Strategy Escalation**: On attempt 2+ after truncation, syntax failure, or test failure, adapt token budget /escalation step (`ESCALATION_LADDER`) and model role preference (`1.5b -> 3b`) rather than blindly repeating identical parameters, and record structured failure patterns in `procedure_outcome_registry` (`outcome_status='verified_failure_pattern'`) when retry budget exhausts.
  4. **Cross-Domain & Unfamiliar Task Composition**: Support composing multi-domain contract DAGs (e.g., `research_synthesis` -> `structured_data_analysis` / `financial_reconciliation` -> grounded synthesis deliverable) when requirements span multiple capabilities, verified on held-out unfamiliar transfer tasks without hardcoded fixture answers.
- **Regression risk**: Existing single-domain workflows must retain deterministic default ordering and zero unnecessary extra LLM calls when only 1 ready deterministic contract exists.
- **Acceptance criteria**: Held-out unfamiliar & cross-domain transfer tasks succeed; verified procedures are demonstrably queried and reflected in execution decisions while revoked procedures are ignored; zero artificial accuracy inflation.
- **Verification**: `tests/test_adaptive_deliberation_transfer.py`.
- **Status**: Resolved & Extended in Phases 9–10 (`DELIB-019` `ff97be5`, `DELIB-020` `fa48ea7`, `DELIB-021` `1931559`) · **Commit**: `eb7357f`, `ff97be5`, `fa48ea7`, `1931559`

### `DELIB-013` — Operational Resilience Verification: Worker Unavailability, Late Expired Submissions & Publication Journal Crash Recovery
- **Priority**: P2 · **Classification**: Reliability · **Source**: Audit A6
- **Location**: `app/services/worker.py`, `app/services/orchestration/working_memory.py` (`reconcile_crash_publication_journal`), `app/services/observatory/`
- **Evidence**: Proposed operational resilience tests in `Qwen_Antigravity_Audit.md` Batch 3 (`A6`).
- **Root cause**: Individual unit tests exist for lease fencing and crash journals, but an integrated deliberation-level verification covering unavailable workers, late worker submission after lease expiry, and controller restart between staging and checkpoint publication with zero duplicate deliverables is needed.
- **Dependencies**: `worker.py`, `working_memory.py`, `deliverables.py`.
- **Proposed correction**: Add end-to-end isolated resilience tests verifying single accepted result, bounded recovery, zero duplicate visible deliverables, and clear degraded status reporting.
- **Regression risk**: Low (test + idempotent deliverable guard hardening).
- **Acceptance criteria**: All 3 fault-injection lifecycle scenarios pass deterministically offline.
- **Verification**: `tests/test_research_evidence_acceptance.py` / `tests/test_deliberate_loop_characterization.py`.
- **Status**: Open · **Commit**: Pending

### `DELIB-014` — Database Connection & Context Construction Efficiency
- **Priority**: P2 · **Classification**: Performance · **Source**: Independent Discovery + Prompt Phase 6
- **Location**: `deliberate_loop.py` (`L2449–2629, 2878–2883, 3826–3827`)
- **Evidence**: A 3-step offline supplier run opens dozens of short-lived SQLite connections, reloads the requirement ledger 5+ times even when `revision_number` hasn't changed, and recomputes `compare_options_against_constraints` twice on identical inputs.
- **Root cause**: Uncached per-iteration ledger reloads and ignoring `t2`'s verified `observation_payload` / `WorkingSetCache` during `t3` when quote & requirement revisions are unchanged.
- **Dependencies**: `working_memory.py` (`GLOBAL_WORKING_SET_CACHE`), `evidence_context.py`.
- **Proposed correction**: Leverage `GLOBAL_WORKING_SET_CACHE` revision-fenced lookups for ledger/domain inputs within a coordinator cycle, reuse verified `t2` comparison payload when `(requirement_revision, input_revision)` matches (still independently verifying the final memo against authoritative facts at the checkpoint!), and measure SQLite connection/query count + wall-clock latency before vs after in `10_PERFORMANCE_BASELINE.md`.
- **Regression risk**: Must never serve stale cached state after in-call or concurrent steering (`live_revision_fn` check!).
- **Acceptance criteria**: Measurable reduction in SQLite connection opens / redundant queries per multi-step cycle with 100% revision-fenced freshness.
- **Verification**: SQLite query-counter benchmark test + `10_PERFORMANCE_BASELINE.md`.
- **Status**: Resolved (`2026-12-14`) · **Commit**: `eb7357f`

---

## Phase 8–10 Post-Refactor Review Extensions (`2026-12-15`, Reviewed Baseline `5ba8e55`)

### `DELIB-015` (`C1`) — Composite & Custom-Key Workflows Overstate Protected Acceptance
- **Priority**: P0 · **Classification**: Correctness · **Source**: `Antigravity_Qwen_Handoff.md` (`probe.py` `C1`) + Sibling Handler Audit · **Related**: `DELIB-004`, `DELIB-009`
- **Location**: `completion_policy.py:decide_deliberate_outcome` (`L218–288`), `deliberate_loop.py` (`L566–576`), `task_selection.py:_register_domain_stage_contracts` (`L246–550`), `execution_handlers/repository_workflow.py` (`L549–552`), `execution_handlers/supplier_workflow.py` (`L201–211`)
- **Evidence**: `probe.py` `C1.composite_deliberation` — `decide_deliberate_outcome` returns `[True, True]` (`establishes_protected_acceptance=True`, `should_record_learning=True`) when a verified dataset contract is paired with a `verifier:protected_repo_bugfix_v1` contract that ran `0` protected holdout tests (`public_diagnostics_passed`), whereas standalone `C1.repository_bugfix` returns `[False, False]`. Sibling audit also found `repository_workflow.py:549` and `supplier_workflow.py:201` look up upstream contracts by hardcoded `"t1_*"` / `"t2_*"` keys rather than dependency graph + `verifier_id`.
- **Root cause**: `decide_deliberate_outcome` gated protected-holdout enforcement on `if domain == "repository_bugfix":` and a single `t2_repo_summary` dict instead of deriving acceptance obligations per contract from `verifier_id`, `output_summary`, and authoritative verification receipts (`verification_receipt`).
- **Proposed correction**: Derive per-contract acceptance obligations from `verifier_id`, `output_summary`, and authoritative verification receipts; aggregate across all project contracts using an explicit lattice (`blocked` > `partial_progress` > `unverified_or_stale_receipt` > `public_diagnostics_passed` > `scoped_zero_match_inventory` > `verified_for_scope`); surface `open_obligations`; and resolve upstream handler dependencies by DAG ancestry + `verifier_id` across composite and custom-key workflows.
- **Status**: Resolved (`76cbed7`) · **Commit**: `76cbed7` · **Verification**: `probe.py` (`C1.*` PASS) + `TestC1CompositeAndContractObligations` (`3/3` PASS)

### `DELIB-016` (`L1`) — Procedure Revocation Resurrected by Zero-Step Completed-Project Replay
- **Priority**: P0 · **Classification**: Correctness / Learning · **Source**: `Antigravity_Qwen_Handoff.md` (`probe.py` `L1`) · **Related**: `DELIB-004`, `DELIB-012`
- **Location**: `procedure_learning.py:record_procedure_outcome` (`L28–87`), `revoke_procedure_outcome` (`L132–139`), `completion_policy.py:persist_deliberate_outcome_and_sync` (`L333–343`), `app/migrations.py` (`M29`)
- **Evidence**: `probe.py` `L1.revocation_after_replay` — After completing a supplier project (`1` active procedure), revoking that procedure (`0` active), and calling `advance_deliberate_project(pid)` (`0` steps executed), `1` new active procedure is inserted under a fresh ID.
- **Root cause**: `revoke_procedure_outcome` mutates `revoked=1` and `outcome_status='revoked'`, while `record_procedure_outcome` deduplicates only against `WHERE ... AND outcome_status = 'verified_success' AND revoked = 0`, missing a durable logical `completion_identity` covering active AND revoked rows.
- **Proposed correction**: Add Migration `29` (`completion_identity`, `prohibited_strategy`, partial unique index `idx_proc_unique_completion_id`), compute deterministic `completion_identity` over `(project_id, run_id, task_category, procedure_key, requirement_revision, input_revisions, evidence_binding_digest, verified_contract_receipts)`, suppress re-emission when a matching active or revoked completion identity exists (while still recovering pending crash-interrupted writes and allowing genuinely new revisions/executions or explicit reinstatement), and support strategy-level prohibition (`prohibit_strategy=True`).
- **Status**: Resolved (`c80eb22`) · **Commit**: `c80eb22` · **Verification**: `probe.py` (`L1.revocation_after_replay` PASS) + `TestL1DurableCompletionIdentityAndRevocation` (`3/3` PASS) + `test_migrations.py` / `test_migration_compatibility.py`

### `DELIB-017` (`M1`) — Contradictory Supplier Memo Claims & Budget-vs-Total Confusion Pass Verification
- **Priority**: P0 · **Classification**: Correctness / Verification · **Source**: `Antigravity_Qwen_Handoff.md` (`probe.py` `M1`) · **Related**: `DELIB-005`
- **Location**: `completion_policy.py:evaluate_recommendation_memo_grounding` (`L68–178`), `execution_handlers/supplier_workflow.py` (`L233–426`)
- **Evidence**: `probe.py` `M1` — With `SUP-A` and `550.00` expected, predicate passes `"I recommend SUP-A. Its total is $770.00. The budget is $550.00..."` and `"I recommend SUP-A at USD 550.00. The final total for that supplier is USD 990.00..."`.
- **Root cause**: `any(val == expected_dec for val in narrative_amounts)` accepts a budget figure (`$550.00`) as citing the winner's total cost, and same-clause regex `SUP-A ([^.;\n]{0,70}?)` misses cross-sentence coreference (`"Its total"`, `"that supplier"`), reversed attribution (`"At $770.00, we select SUP-A"`), and competing/unit-price role distinctions.
- **Proposed correction**: Implement clause-and-sentence entity/role grounding with coreference subject tracking: classify monetary mentions by role (`budget_or_constraint`, `component_or_delta`, `supplier_total_or_quote`) and bound entity (explicit nearest governing supplier or active discourse subject), require at least one non-budget/non-component winner cost citation equal to `expected_dec`, reject any conflicting total/quote/revision attributed to the winner (or contradictory competing option costs when known) across both header and body, and ensure failed memo verification after repair exhaustion blocks cleanly without a success receipt or learning record.
- **Status**: Resolved (`991237e`) · **Commit**: `991237e` · **Verification**: `probe.py` (`6/6` `M1.*` PASS) + `TestM1SemanticMemoGroundingAndContradictions` (`13/13` PASS) + live `qwen2.5:3b` cross-entity hallucination caught on `unfamiliar_grid_transformers`

### `DELIB-018` (`D1`) — Explicit `as_of_date` Equal to Legacy Default (`2026-11-04`) Is Ignored
- **Priority**: P1 · **Classification**: Correctness · **Source**: `Antigravity_Qwen_Handoff.md` (`probe.py` `D1`) + Sibling Route/Tool Audit · **Related**: `DELIB-001`, `DELIB-008`
- **Location**: `deliberate_loop.py` (`L143–156, 170, 209`), `evidence_context.py` (`L336–353`), `app/routes/chat.py` (`L711–892`), `tool_catalogue.py:resolve_quote_revisions` (`L100–145`), `supplier_workflow.py` (`L65–68, 170–175, 201–231, 377–408`)
- **Evidence**: `probe.py` `D1.explicit_date` — Setting `as_of_date='2026-12-01'` then explicitly calling `advance(pid, as_of_date='2026-11-04')` leaves `effective_as_of_date == '2026-12-01'`. Sibling audit also found `chat.py` did not forward `as_of_date`, `resolve_quote_revisions` did not filter future-dated quote revisions (`effective_date > as_of_date`), and `supplier_workflow.py` `t3` snapshot cache did not check `effective_as_of_date` digest or render `effective_as_of_date` provenance in `supplier_recommendation.md`.
- **Root cause**: Defaulting `as_of_date: str = "2026-11-04"` conflated omitted `as_of_date` with an explicit `"2026-11-04"` argument and caused `as_of_date != DEFAULT_EFFECTIVE_AS_OF_DATE` guards to drop explicit transitions back to `"2026-11-04"`.
- **Proposed correction**: Use `as_of_date: Optional[str] = None` across coordinator and chat API routes; validate explicit ISO-8601 calendar dates (`YYYY-MM-DD`); preserve pinned project date when omitted (initializing new projects without an explicit date to `DEFAULT_EFFECTIVE_AS_OF_DATE = "2026-11-04"`); record immutable revisions for every explicit date change (including `A -> B -> A` and `"2026-11-04"`); filter future `effective_date > as_of_date` quote revisions in `resolve_quote_revisions`; and bind `effective_as_of_date` provenance into supplier summaries and artifacts.
- **Status**: Resolved (`2832b04`) · **Commit**: `2832b04` · **Verification**: `probe.py` (`D1.explicit_date` PASS) + `TestD1ExplicitEffectiveDateSemantics` (`2/2` PASS)

### `DELIB-019` (`L2`) — Deterministic Completion Credits `preferred_model` Without Execution Evidence
- **Priority**: P1 · **Classification**: Learning / Attribution · **Source**: `Antigravity_Qwen_Handoff.md` (`probe.py` `L2`) · **Related**: `DELIB-012`
- **Location**: `completion_policy.py:persist_deliberate_outcome_and_sync` (`L333–343`), `procedure_learning.py`, `app/migrations.py` (`M29`)
- **Evidence**: `probe.py` `L2.offline_model_credit` — Running `advance(pid, quotes_data=quotes, use_live_worker=False)` stores `model_id = 'qwen2.5:3b'` on the `verified_success` procedure row despite zero model/worker executions.
- **Root cause**: `persist_deliberate_outcome_and_sync` unconditionally passed `model_id=preferred_model` instead of verifying actual authenticated worker inference execution.
- **Proposed correction**: Derive `model_id` strictly from authenticated completed worker leases and `model_inference_requests` / `worker_executions` bound to accepted verified task outputs (`None` / SQL `NULL` when execution was purely deterministic or fell back after timeout); store `requested_model_id`, `producing_actor_kind`, and `attribution_json` (accepted producing models, failed attempt models, deterministic tools, lease IDs, verification methods, and `legacy_unknown` marker for pre-M29 rows).
- **Status**: Resolved (`ff97be5`) · **Commit**: `ff97be5` · **Verification**: `probe.py` (`L2.offline_model_credit` PASS) + `TestL2ExecutionBackedModelAttribution` (`2/2` PASS)

### `DELIB-020` (`L3`) — Separate Procedural Retrieval From Eligible Application & Measure Comparative Transfer
- **Priority**: P1 · **Classification**: Intelligence / Learning · **Source**: `Antigravity_Qwen_Handoff.md` (`L3`) + Independent Trace · **Related**: `DELIB-012`
- **Location**: `deliberate_loop.py` (`L335–352`), `procedure_learning.py`, `task_selection.py`, `worker_inference.py`, `execution_handlers/repository_workflow.py`, `execution_handlers/supplier_workflow.py`
- **Evidence**: `deliberate_loop.py` retrieved `query_verified_procedures` into `reused_procedure_ids` and `decision_summaries` without passing retrieved procedures into contract ranking, dynamic planning, model selection (`verified_procedure_model` had `0` callers), or Attempt-1 failure-avoidance prompts.
- **Root cause**: Retrieval was instrumented at coordinator entry, whereas downstream decision points (`score_eligible_contract`, `attempt_adaptive_dynamic_planning`, `select_model_for_role`, and Attempt-1 workflow handlers) did not consume structured procedural metadata or emit distinct `retrieved`, `eligible`, `applied`, and `outcome_verified` telemetry.
- **Proposed correction**: Record structured actionable metadata (`tool_sequence`, `verifier_sequence`, `accepted_producing_models`, `effective_max_tokens`, `failure_category`, `avoidance_rule`); filter `retrieved -> eligible` (excluding revoked, prohibited, unregistered-tool/verifier, or unavailable-model entries); wire concrete `applied` hooks (model affinity & failure-driven model/token pre-escalation, parallel contract ranking, dynamic unfamiliar planning hints, and Attempt-1 failure-avoidance guidance); emit 4-stage `procedure_learning_telemetry` (`retrieved`, `eligible`, `applied`, `outcome_verified`) + `enable_procedure_learning` toggle; and execute matched clean-DB comparative experiments on unfamiliar tasks.
- **Status**: Resolved (`fa48ea7`) · **Commit**: `fa48ea7` · **Verification**: `TestL3ProceduralApplicationAndComparativeTrials` (`2/2` PASS) + live local Ollama CUDA comparative cohort (`13_EXECUTION_MODES_AND_PHASE_10_REPORT.md`)

### `DELIB-021` (`P10`) — Mid-Project Adaptive Replanning Experiment & User-Selectable Execution Modes Design
- **Priority**: P1 · **Classification**: Adaptive Intelligence · **Source**: `Antigravity_Qwen_Handoff.md` (`Phase 10`) · **Related**: `DELIB-012`
- **Location**: `app/routes/chat.py`, `app/services/orchestration/work_mode.py`, `app/services/orchestration/deliberate_loop.py`, `app/services/orchestration/task_selection.py`, `docs/engineering/deliberation/13_EXECUTION_MODES_AND_PHASE_10_REPORT.md`
- **Evidence**: `enable_adaptive_planning` and `enable_model_action_selection` default to `False`, are unexposed on `chat.py`, and `attempt_adaptive_dynamic_planning` only triggers when `not existing_contracts`, preventing opt-in adaptive recovery when an active project encounters a missing prerequisite or contradictory evidence mid-run.
- **Root cause**: Phase 5 scoped adaptive planning exclusively to initial zero-contract unfamiliar intake.
- **Proposed correction**: Keep all production defaults (`False`) unchanged; trace all chat and Work Mode entry points; implement bounded, security-validated opt-in mid-project adaptive replanning (`attempt_adaptive_mid_project_replan`) that preserves unaffected verified contracts, selectively invalidates affected descendants, enforces tool/verifier/authority/cycle/budget/loop/cancellation invariants, and falls back deterministically on model unavailability or invalid proposals; run a controlled Default-vs-Adaptive experiment; and deliver an evidence-backed design for `STANDARD`, `ADAPTIVE`, and `DEEP WORK` modes.
- **Status**: Resolved (`1931559`) · **Commit**: `1931559` · **Verification**: `TestPhase10ControlledMidProjectReplanning` (`2/2` PASS) + live `qwen2.5:3b` mid-project replanning trial (`13_EXECUTION_MODES_AND_PHASE_10_REPORT.md`)

---

## Phase 10.1 Independent PR #4 Review Remediation (`2026-12-15`, Reviewed Baseline `7d191a0`)

### `DELIB-022` (`L1.2`, extends `DELIB-016`) — Unconsumed/Unrelated Project Evidence Changes Alter `completion_identity` and Regenerate Learning
- **Priority**: P0 · **Classification**: Correctness / Learning · **Source**: `Qwen_PR4_Review.zip` (`audit4/extended.py` `unchanged dataset learning revoked=False|True`) · **Related**: `DELIB-016`
- **Location**: `procedure_learning.py:compute_completion_identity`, `completion_policy.py:persist_deliberate_outcome_and_sync`, `evidence_context.py:resolve_consumed_input_kinds_for_contracts`
- **Evidence**: Completing `structured_data_analysis` (`1` active row), optionally revoking it, and calling `advance_deliberate_project(pid, quotes_data=quotes)` executes `0` steps (`[0, ...]`) yet inserts a duplicate active procedure row (`[0, 2]` when unrevoked; `[0, 1]` resurrected when revoked).
- **Root cause**: `compute_completion_identity` hashed the project-wide `evidence_binding_digest` and all `input_revisions` keys rather than scoping strictly to verified contracts and the subset of domain input kinds actually consumed by those verified contracts.
- **Proposed correction**: Derive `completion_identity` strictly from verified contract execution/receipt tuples and **consumed** domain input kinds (`resolve_consumed_input_kinds_for_contracts`); record a durable pending/completed learning event in `project_memory_state` for crash recovery; preserve legitimate reruns with modified consumed inputs and `A -> B -> A` history while keeping `1` active row when unrevoked and `0` when revoked across zero-step replays, unrelated input attachments, restarts, and concurrent calls.
- **Status**: Resolved (`0bfc0d0`) · **Commit**: `0bfc0d0` · **Verification**: `audit4/extended.py` (`unchanged dataset learning revoked=False|True` PASS) + `TestPhase101L1ConsumedEvidenceIdentityAndCrashRecovery` (`3/3` PASS)

### `DELIB-023` (`D1.2`, extends `DELIB-018`) — Regex-Only Quote Date Filter Permits Future ISO Timestamps, Non-Padded Future Dates & Impossible Calendar Dates
- **Priority**: P0 · **Classification**: Correctness · **Source**: `Qwen_PR4_Review.zip` (`audit4/extended.py` date checks) · **Related**: `DELIB-018`, `DELIB-008`
- **Location**: `tool_catalogue.py:resolve_quote_revisions`, `compare_options_against_constraints`, `search_and_retrieve_sources`, `evidence_context.py:parse_chronological_evidence_date`, `execution_handlers/supplier_workflow.py`
- **Evidence**: With `as_of_date='2026-11-04'`, single-quote runs with `effective_date` set to `'2027-01-01T00:00:00Z'`, `'2026-02-31'`, or `'2027-1-1'` completed as `verified_for_scope` (`actual=True`, `expected=False`).
- **Root cause**: `resolve_quote_revisions` guarded future-date filtering on `iso_date_re.match(q_eff)` (`^\d{4}-\d{2}-\d{2}$`) without calendar validation (`date.fromisoformat`) or ISO-8601 timestamp parsing/UTC normalization, allowing timestamps and non-padded dates to bypass comparison and impossible dates (`2026-02-31`) to pass lexicographically. Additionally, `supplier_workflow.py` `t1` continued to `t2` even when `t1` resolved `0` active quotes.
- **Proposed correction**: Define an explicit chronological date grammar (`parse_chronological_evidence_date`: strict `YYYY-MM-DD` Gregorian date or strict ISO-8601 timestamp normalized to UTC `YYYY-MM-DD`); reject impossible or malformed date fields (`effective_date`, `date`, `valid_until`, `as_of_date`) with specific field-scoped `ValueError`s on intake and fail-closed `invalid_date_records` exclusion inside `resolve_quote_revisions` and `search_and_retrieve_sources`; halt cleanly as `blocked` with zero learning when zero eligible quotes remain; and enforce identical eligible quote records across all downstream supplier tools on mixed future/current inputs.
- **Status**: Resolved (`f74eb2b`) · **Commit**: `f74eb2b` · **Verification**: `audit4/extended.py` (`4/4` date checks PASS) + `TestPhase101D1ChronologicalGrammarAndEligibility` (`2/2` PASS)

### `DELIB-024` (`M1.2`, extends `DELIB-017`) — Negated Winner Recommendations, Alternative Directives & Word/Unit Currency Totals Pass Memo Verification
- **Priority**: P0 · **Classification**: Correctness / Verification · **Source**: `Qwen_PR4_Review.zip` (`audit4/extended.py` memo checks) · **Related**: `DELIB-017`, `DELIB-005`
- **Location**: `completion_policy.py:evaluate_recommendation_memo_grounding`, `_evaluate_recommendation_polarity`, `verify_grounded_recommendation_memo_payload`
- **Evidence**: With `SUP-A` at `550.00` expected, predicate passed `'I recommend SUP-A at $550.00. Actually, the final price is 770 dollars.'` and `'Do not choose SUP-A at $550.00. Go with SUP-B instead.'`.
- **Root cause**: `_MONEY_SPAN_PATTERN` missed integer/decimal amounts with spelled currency units (`770 dollars`, `dollar`) and English number-word currency amounts (`seven hundred seventy dollars`); supplier verification checked ID presence without verifying affirmative un-negated recommendation polarity on `expected_sup`, and forbidden-supplier matching missed common alternative recommendation verbs/constructions (`Go with SUP-B`, `Opt for SUP-B`, `SUP-B is recommended`, `use SUP-B instead`).
- **Proposed correction**: Parse numeric + word currency units (`dollar(s)`, `USD`, `cent(s)`) without matching non-currency counts (`3 days`); enforce affirmative recommendation polarity on `expected_sup` with zero explicit negation/rejection clauses; detect active and passive alternative endorsements of non-selected suppliers while preserving comparative contrast (`choose SUP-A over/instead of/rather than SUP-B`); and verify rejection across predicate, staged artifact validation, and final project publication.
- **Status**: Resolved (`fb072c7`) · **Commit**: `fb072c7` · **Verification**: `audit4/extended.py` (`3/3` memo checks PASS) + `TestPhase101M1PolarityAlternativeAndWordCurrency` (`11/11` PASS)

### `DELIB-025` (`C1.2`, extends `DELIB-015`) — Receipt Obligation Check Trusts Receipt's Own `contract_revision` and Skips Missing Signatures
- **Priority**: P0 · **Classification**: Correctness / Security · **Source**: `Qwen_PR4_Review.zip` (`audit4/extended.py` `stale contract snapshot`) · **Related**: `DELIB-015`
- **Location**: `completion_policy.py:_evaluate_contract_receipt_obligation`, `working_memory.py:execute_checkpointed_work_boundary`, `reconcile_crash_publication_journal`
- **Evidence**: `_evaluate_contract_receipt_obligation(dict(tc, contract_revision=tc['contract_revision']+10))` returned `None` (`actual=True`, `expected=False`), and stripping `signature` from `verification_receipt` bypassed `verify_trusted_receipt`.
- **Root cause**: Line 553 computed `expected_contract_rev = int(rec.get("contract_revision") or ...)` from the untrusted receipt dict itself instead of authoritative checkpoint/contract state, and line 550 gated signature verification on `if rec.get("signature") and tc.get("project_id"):`.
- **Proposed correction**: Record `verified_contract_revision_before` and `verified_contract_revision_after` in `project_working_checkpoints.delta_summary_json` at atomic commit; require a non-empty HMAC signature on every persisted contract receipt; derive expected contract revision, requirement revision, and live valid artifact SHA-256 independently from `project_working_checkpoints`, `tc["contract_revision"]`, and `artifact_metadata` / on-disk bytes; preserve legitimate issuance followed by the atomic `+1` CAS commit increment; and verify missing-signature, stale-artifact, and stale-contract rejection end-to-end through `advance_deliberate_project`.
- **Status**: Resolved (`55c1b60`) · **Commit**: `55c1b60` · **Verification**: `audit4/extended.py` (`normal receipt` & `stale contract snapshot` PASS -> **`13/13` PASS**) + `TestPhase101C1AuthoritativeReceiptAndFinalization` (`1/1` multi-scenario PASS)

### `DELIB-026` (extends `DELIB-011`) — Reconcile `_advance_deliberate_project_scoped` AST Growth (`596` Lines at `7d191a0` vs `431` at `5ba8e55`)
- **Priority**: P1 · **Classification**: Architecture / Maintenance · **Source**: Phase 10.1 Review Brief · **Related**: `DELIB-011`
- **Location**: `deliberate_loop.py:_advance_deliberate_project_scoped`, `procedure_learning.py`, `completion_policy.py`, `task_selection.py`, `action_validation.py`
- **Evidence**: Python `ast` measurement showed `_advance_deliberate_project_scoped` grew from `431` lines (`30` `if`-branches) at `5ba8e55` to `596` lines (`46` `if`-branches) at `7d191a0` as Phase 9 procedural guidance/telemetry and Phase 10 duplicate replanning blocks were added inline.
- **Root cause**: Inline duplication of clarification returns, procedural pre-escalation/ordering/telemetry packaging, step-proposal normalization, and two separate mid-project replan blocks inside `_advance_deliberate_project_scoped`.
- **Proposed correction**: Extract cohesive procedural guidance & telemetry helpers into `procedure_learning.py`, clarification & step-blocking helpers into `completion_policy.py`, step-proposal preparation into `action_validation.py`, and unified mid-project replanning + contract-rebinding helpers into `task_selection.py`, reducing `_advance_deliberate_project_scoped` to **`408` AST lines (`24` `if`-branches)** (`deliberate_loop.py` `626` total lines) while preserving 100% of public symbols and runtime behavior.
- **Status**: Resolved (`3acba1c`) · **Commit**: `3acba1c` · **Verification**: `TestPhase101RevisedDeliverableVsIrrelevantEvidenceAndCoordinatorAST::test_delib026_*` PASS

### `DELIB-027` (extends `DELIB-021`) — Experimental Provenance Reconciliation & Revised-Deliverable-Without-Failed-Task vs Irrelevant-Evidence Handling
- **Priority**: P1 · **Classification**: Adaptive Intelligence / Documentation · **Source**: `Qwen_PR4_Review.zip` (`audit4/README.md` #5) · **Related**: `DELIB-020`, `DELIB-021`
- **Location**: `task_selection.py:find_uncovered_active_requirements`, `attempt_adaptive_mid_project_replan`, `docs/engineering/deliberation/12_FINAL_VALIDATION.md`, `13_EXECUTION_MODES_AND_PHASE_10_REPORT.md`, `docs/engineering/deliberation/evidence/`
- **Evidence**: (1) `attempt_adaptive_mid_project_replan` returned `no_blocked_contracts` when a revised deliverable arrived via user steering after Stage 1 succeeded without any failed task; (2) PR summary prose mixed up hardware/workload labels across separate deterministic and live `NVIDIA GeForce GTX 1650 SUPER` (`4096 MiB`, driver `560.94`, CUDA `7.5`) runs, and raw JSON trial logs lived only in external scratch paths.
- **Root cause**: Mid-project replanning checked only `blocked_summary` (`status in ('blocked', 'failed')`) rather than also checking `find_uncovered_active_requirements(ledger, existing_tcs)` for newly steered deliverables, and raw JSON trial outputs were not committed alongside `13_EXECUTION_MODES_AND_PHASE_10_REPORT.md`.
- **Proposed correction**: Support bounded adaptive replanning on uncovered steered requirements/deliverables without failed tasks while strictly ignoring irrelevant attached evidence lacking a requirement change; commit sanitized raw paired trial JSONs under `docs/engineering/deliberation/evidence/`; and reconcile hardware (`NVIDIA GeForce GTX 1650 SUPER`), commands, unique pass/skip counts, and scenario separation across all Phase 10 docs.
- **Status**: Resolved (`3acba1c`) · **Commit**: `3acba1c` · **Verification**: `TestPhase101RevisedDeliverableVsIrrelevantEvidenceAndCoordinatorAST::test_delib027_*` PASS + live `NVIDIA GeForce GTX 1650 SUPER` (`qwen2.5:3b`) 3-arm Scenario B trial (`evidence/phase10_scenario_b_revised_deliverable_replan.json`)

---

## Increment S1.1 Independent Review Remediation (`2026-12-16`, Reviewed Baseline `9d7e673`)

### `DELIB-028` (`S1.1-A`) — Supporting-Observation Reference Resolution, Synthetic Receipt Rejection & Non-Masking Evidence Qualification
- **Priority**: P0 · **Classification**: Correctness / Verification · **Source**: `Qwen_S1_Independent_Review.zip` (`s1audit/verify.py` dangling-reference checks 1–4) + Sibling Prerequisite Audit
- **Location**: `app/services/orchestration/skill_evidence.py`, `app/services/orchestration/evidence_context.py`, `app/services/orchestration/skill_registry.py`
- **Evidence**: `s1audit/verify.py` — `model_proposal` rows with `verification_status` in `('proposed', 'observed', 'verified')` and `qualifiers={'evidence_state': 'diagnosis_supported', 'cited_symbol': 'mod.fn', 'supporting_observation_ref': 'NONEXISTENT'}` returned `decision == "shadow_selected"` (`actual=True`, `expected=False`). Sibling inspection also found: (1) synthetic unpersisted receipts (`{'passed': True, 'signature': 'hmac_ok'}`) satisfied contract receipt checks without HMAC/checkpoint validation; (2) `ORDER BY created_at ASC` with first-hit caching allowed an earlier stale/underqualified diagnosis to mask a valid newer record; (3) `record_project_domain_inputs` auto-initialized `DEFAULT_EFFECTIVE_AS_OF_DATE` without recording `as_of_date_explicit=False`, allowing implicit dates to satisfy `as_of_date`; and (4) internal `domain_input_kind` rows and raw `source_observation` records were not strictly separated from `claims`.
- **Root cause**: `inspect_project_defect_lifecycle` checked only `bool(cited_sym and obs_ref)` without resolving `supporting_observation_ref` against actual same-project, task-or-predecessor-scoped observations/artifacts/receipts, permitted `model_proposal` rows to self-assert `diagnosis_supported`, and stored only the first candidate seen per prerequisite.
- **Proposed correction**: Resolve every `supporting_observation_ref` via `resolve_supporting_observation` (checking existence, non-self-reference, same `project_id`, transitive `depends_on_task_keys` ancestry via `compute_eligible_task_keys`, positive non-model provenance, and real receipt validation via `completion_policy._evaluate_contract_receipt_obligation`); cap all uncorroborated `model_proposal` assertions at `suspected_cause`; check observation and diagnosis freshness independently; rank candidates via `_select_best_candidate` (`current > stale`, `STATE_RANK`, `CONFIDENCE_RANK`, `recency`) so stale records never mask valid newer ones; record `as_of_date_explicit` in `evidence_context.py`; validate `quotes` via `resolve_quote_revisions`; and separate `sources` from `claims`.
- **Status**: Resolved (`4bf2752`) · **Commit**: `4bf2752` · **Verification**: `s1audit/verify.py` (`7/7` PASS, `exit 0`) + `tests/test_skills_s1_shadow_registry.py::test_s1_evidence_lifecycle_refuses_inferred_diagnosis_and_stale_records`

### `DELIB-029` (`S1.1-B/E`) — Fault Isolation of Optional Shadow Skill Hook & Selector Deduplication
- **Priority**: P0 · **Classification**: Reliability / Maintainability · **Source**: `Qwen_S1_Independent_Review.zip` (`s1audit/verify.py` `shadow registry unavailable`) + Workstreams B & E
- **Location**: `app/services/orchestration/skill_registry.py`, `app/services/orchestration/ruff_check_adapter.py`, `app/services/orchestration/skills_eval_harness.py`
- **Evidence**: `s1audit/verify.py` — `patch.object(sr.SkillRegistry, 'load_default', side_effect=ValueError('bad manifest'))` caused `advance_deliberate_project(..., skills_mode='shadow')` to abort with `ValueError('bad manifest')` instead of completing the supplier project (`'completed'`). Additionally, `evaluate_shadow_skill_selection` contained 7 duplicated `qc.skill_shadow_evaluation.v1` dictionary literals.
- **Root cause**: `evaluate_coordinator_step_shadow_skill` invoked `SkillRegistry.load_default()` and budget/selection helpers without isolating optional skill-subsystem faults from core validated execution.
- **Proposed correction**: Isolate registry loading, JSON/manifest decoding, card checksum/metadata checks, context-budget coercion (`_coerce_nonnegative_int`), and selector exceptions inside `evaluate_coordinator_step_shadow_skill`, emitting `decision="abstain_evaluation_error"` with a bounded `error` diagnostic (`error_count` & `errors` in `qc.skill_shadow_telemetry.v1`) while continuing ordinary validated execution; explicitly re-raise `sqlite3.Error` so genuine database faults are never masked; keep `normalize_s1_skills_mode` (`ValueError` on `"active"`) and CI `validate_all_cards()` strict; and deduplicate report builders (`_make_shadow_evaluation_report`, `_verify_confined_card_bytes`, `_make_ruff_run_result`, `_qual`).
- **Status**: Resolved (`028a415`) · **Commit**: `028a415` · **Verification**: `s1audit/verify.py` (`shadow registry unavailable` PASS) + `tests/test_skills_s1_shadow_registry.py::test_s1_workstream_b_shadow_failure_isolation_and_parity`

### `DELIB-030` (`S1.1-C`) — Authentic 30-Case Persisted Routing Evaluation, `<evidence_data>` Context-Budget Alignment & Failure-Path `C0` Learning Gate
- **Priority**: P1 · **Classification**: Correctness / Evaluation · **Source**: `S1.1` Workstream C + Independent Integration Discovery
- **Location**: `tests/test_skills_s1_authentic_routing_integration.py`, `app/services/orchestration/skill_registry.py:_estimate_step_evidence_chars`, `app/services/orchestration/skills_eval_harness.py`, `app/services/orchestration/execution_handlers/repository_workflow.py`, `app/services/orchestration/execution_handlers/supplier_workflow.py`
- **Evidence**: (1) Building the 30-case persisted integration evaluation revealed that `repository_workflow.py:488` and `supplier_workflow.py:469` called `record_procedure_outcome(..., outcome_status="failed")` on exhausted repair attempts even when `enable_procedure_learning=False`; (2) comparing shadow `context_cost` estimates against actual assembled `build_inference_prompt` lengths showed `evaluate_coordinator_step_shadow_skill` subtracted only `SYSTEM_PREAMBLE` and `ledger` constraints without accounting for `<evidence_data>` payload size (`quotes`, `epistemic_items`, `web_app_bundle`, workspace `.py` sources).
- **Root cause**: Failure-path `record_procedure_outcome` calls did not inspect `ctx.procedural_guidance["enabled"]`, and default step headroom estimation omitted `_estimate_step_evidence_chars`.
- **Proposed correction**: Gate failure-path `record_procedure_outcome` on `bool((ctx.procedural_guidance or {}).get("enabled", True))` in both handlers; incorporate `_estimate_step_evidence_chars` into `evaluate_coordinator_step_shadow_skill`; and add an independent 30-case persisted-project integration suite (`AUTH-01`..`AUTH-30`) running `off` vs `shadow` on fresh DBs with zero `explicit_evidence_records`, verifying all 7 disaggregated metrics, unsupported-stage disclosures, and assembled-prompt budget fit.
- **Status**: Resolved (`ad94900`) · **Commit**: `ad94900` · **Verification**: `tests/test_skills_s1_authentic_routing_integration.py::test_s1_workstream_c_30_case_authentic_persisted_routing_integration`

### `DELIB-031` (`S1.1-D`) — `C0_prod` vs `C0` Baseline Reconciliation, 22-to-15 Capability Register Mapping & Elevated `Hypothesis` Proposal
- **Priority**: P1 · **Classification**: Architecture / Evaluation · **Source**: `S1.1` Workstream D (`s1audit/README.md` #4)
- **Location**: `app/services/orchestration/skills_eval_harness.py`, `docs/engineering/deliberation/upstream_candidate_register_s02.json`, `14_SKILLS_S1_REGISTRY_TELEMETRY_AND_S2_SPEC.md`, `15_S02_EXPANDED_CAPABILITY_DISCOVERY_REGISTER.md`, `16_HYPOTHESIS_PROPERTY_TESTING_PROPOSAL.md`
- **Evidence**: `BENCHMARK_CONDITIONS["C0"]` previously labeled itself `"existing_application"` while setting `"procedural_experience": False`, even though `advance_deliberate_project` defaults to `enable_procedure_learning=True`; `upstream_candidate_register_s02.json` contained 22 granular `capability_area` strings across 15 high-level `S0.2` areas plus Mercurial-hosted `openpyxl` (`pinned_commit_sha: null`).
- **Root cause**: Conflation of the production-default baseline with the controlled no-experience ablation baseline, and implicit multi-area labels across `S0` + `S0.2` candidate entries.
- **Proposed correction**: Define explicit `C0_prod` (`enable_procedure_learning=True`, production default) alongside `C0` (`enable_procedure_learning=False`, controlled no-experience ablation baseline) plus `build_benchmark_trial_provenance`; add explicit `canonical_capability_areas` and `capability_area_taxonomy_reconciliation` (22 entries -> 15 canonical areas) and separate `artifact_only_candidates_without_git_sha` (`openpyxl`) in `upstream_candidate_register_s02.json` while preserving `"status": "disabled"`; and author `16_HYPOTHESIS_PROPERTY_TESTING_PROPOSAL.md` covering all 10 invariant targets without installing into the live service.
- **Status**: Resolved (`ad94900`) · **Commit**: `ad94900` · **Verification**: `tests/test_skills_s1_shadow_registry.py::test_s1_held_out_30_task_catalog_and_c0_c4_conditions`

---

## Increment S2 Controlled Specialist Intelligence Implementation (`2026-12-16`, Branched From `b0647d9`)

### `DELIB-032` (`DELIB-S2-001`) — Native Windows `cp1252` Subprocess Stdout Crash on Non-ASCII Protected Holdout Cases
- **Priority**: P0 · **Classification**: Correctness / Verification · **Source**: Independent `S2` Reference-Solution Validation (`S2-BENCH-07` Unicode NFC slug/digest holdout)
- **Location**: `app/services/orchestration/protected_repo_verifier.py:REPO_ENTRYPOINT_HARNESS`, `tests/test_s2_discovered_regressions.py`
- **Evidence**: When `verify_repository_holdout_suite_protected` executed `qc.json_io_cases.v1` cases containing non-ASCII Unicode strings (such as `"東京タ"` or decomposed accented text) on native Windows, the isolated child Python process exited with `returncode=1` (`UnicodeEncodeError: 'charmap' codec can't encode characters`) because Windows subprocesses default `sys.stdout` to `cp1252` while `REPO_ENTRYPOINT_HARNESS` serialized results via `json.dumps(..., ensure_ascii=False)`.
- **Root cause**: `REPO_ENTRYPOINT_HARNESS` wrote unescaped UTF-8 JSON characters directly to `sys.stdout` without reconfiguring the child interpreter's standard streams to UTF-8.
- **Proposed correction**: Reconfigure `sys.stdout` and `sys.stderr` to `encoding="utf-8", errors="backslashreplace"` at the entry of `REPO_ENTRYPOINT_HARNESS`, and lock the fix with a permanent zero-dependency regression test (`tests/test_s2_discovered_regressions.py::test_delib_s2_001_protected_holdout_verifier_handles_non_ascii_unicode_on_windows`).
- **Status**: Resolved (`9326871`) · **Commit**: `9326871` · **Verification**: `tests/test_s2_discovered_regressions.py` (`1/1` PASS) + `tests/test_s2_diagnostic_registry_and_fixtures.py` (`S2-BENCH-07` reference fix PASS)

### `DELIB-033` (`S2-DESIGN-8ARM`) — Diagnostic-Stage Confounding in 6-Arm `S2` Benchmark & De-Confounded 8-Arm `D0`/`D1` Factorial Expansion
- **Priority**: P0 · **Classification**: Architecture / Experimental Validity · **Source**: `Qwen_S2_Review.zip` (`S2_review/READ_ME_FIRST.md` §1)
- **Location**: `app/services/orchestration/s2_benchmark_fixtures.py`, `app/services/orchestration/skill_effectiveness.py`, `docs/engineering/deliberation/s2_experiment_config_v2.json`, `docs/engineering/deliberation/s2_schedules/order_480.csv`
- **Evidence**: In the `v1` 6-condition `S2` design (`C0_prod`, `C0`–`C4`), `C2` and `C3` simultaneously enabled both the extra cold-start diagnostic inference stage and specialist card injection (`trace-defect@0.1.0` + `repair-with-test@0.2.0`), preventing `C2 - C1` or `C3 - C0` from separating the effect of an extra diagnostic reasoning pass from the effect of the specialist skill cards.
- **Root cause**: Missing diagnostic-only control arms matching `C3` (without Ruff) and `C2` (with Ruff) in stage structure, prompt schema, model, sampling, and token budget.
- **Proposed correction**: Preserve all `v1` specifications as immutable historical artifacts and publish `v2` adding `D0` (`C0` + neutral cold-start diagnostic stage, no cards, no Ruff) and `D1` (`C1` + neutral cold-start diagnostic stage, no cards, with Ruff), expanding the full schedule to `480` counterbalanced executions (`order_480.csv`: `8` conditions × `10` tasks × `3` seeds × `2` models) and predeclaring `C2_vs_D1` as the single primary confirmatory contrast.
- **Status**: Resolved (`09f3499`) · **Commit**: `09f3499` · **Verification**: `tests/test_s2_diagnostic_registry_and_fixtures.py` + 16-execution isolated smoke test (`docs/engineering/deliberation/s2_smoke_results/smoke16_run_manifest_and_results.json`)

### `DELIB-034` (`S2-DIAG-PARITY`) — Cold-Start Diagnostic Corroboration Gate & Ephemeral Verifier Token Redaction for Prompt Determinism
- **Priority**: P1 · **Classification**: Correctness / Experimental Control · **Source**: `Qwen_S2_Review.zip` (`READ_ME_FIRST.md` §§1, 4) + Independent Prompt-Hash Audit
- **Location**: `app/services/orchestration/diagnostic_stage.py`, `app/services/orchestration/repair_policy.py:compact_test_failure_excerpt`
- **Evidence**: (1) Cold-start repository tasks start at `failure_reproduced` without a `diagnosis_supported` record unless an explicit intermediate localization stage runs and is independently corroborated against production AST symbols and verified reproduction observations; (2) `verify_repository_public_suite_protected` includes a per-execution random hex `"execution_token"` and `"hmac_sha256"` in its JSON stdout envelope, which previously leaked ~55 random tokens into failure excerpts and prevented `D0`/`D1` and `C2`'s baseline prompts from hashing identically across runs.
- **Root cause**: Absence of a dedicated cold-start diagnostic corroboration stage between `t1` reproduction and `t2` patch generation, and unredacted per-run cryptographic envelope tokens inside `compact_test_failure_excerpt`.
- **Proposed correction**: Implement `execute_cold_start_diagnostic_stage` (`diagnostic_stage.py`) giving `D0`/`D1` and `C3`/`C2`/`C4` identical neutral JSON schema, workspace AST symbol index, model, sampling, and token budgets, promoting a proposal to `diagnosis_supported` (`actor_kind="controller_corroborated_diagnosis"`) only when deterministic AST symbol existence, test-slice reachability, and reproduction observation checks pass; and redact `"execution_token"` / `"hmac_sha256"` inside `compact_test_failure_excerpt` so `D0`/`D1` diagnostic prompts match `C2`/`C3`/`C4` `baseline_prompt_sha256` byte-for-byte.
- **Status**: Resolved (`9326871`) · **Commit**: `9326871` · **Verification**: `tests/test_s2_diagnostic_registry_and_fixtures.py::test_cold_start_diagnostic_stage_corroboration_and_d1_c2_parity` + 16-trial smoke test (`D0`/`D1` prompt SHA-256 `4329c7a5...` == `C2`/`C3`/`C4` `baseline_prompt_sha256`)

### `DELIB-035` (`S2-BUDGET-TOKENIZER`) — Exact Post-Assembly Qwen2.5 BPE + ChatML Token Budgeting, `repair-with-test@0.2.0` & Active-Venv Ruff Resolution
- **Priority**: P0 · **Classification**: Correctness / Context Management · **Source**: `Qwen_S2_Review.zip` (`READ_ME_FIRST.md` §§2, 5)
- **Location**: `app/services/orchestration/context_manager.py`, `app/services/orchestration/skills/cards/repair-with-test/0.2.0/SKILL.md`, `app/services/orchestration/ruff_check_adapter.py`
- **Evidence**: (1) `repair-with-test@0.1.0` instructed small models to *"Write or identify a minimal test that fails before the fix and passes after"*, risking appended test code inside production modules; (2) ASCII punctuation/operator/newline source code tokenizes at `> bytes / 3` in Qwen2.5 BPE (`240` UTF-8 bytes -> `>= 120` tokens `> 80`), proving `bytes / 3` is not a guaranteed upper bound; (3) `shutil.which("ruff")` missed `Scripts\ruff.exe` when invoking an isolated venv's `python.exe` directly without mutating global `PATH`.
- **Root cause**: Heuristic pre-assembly character budgeting without Ollama's rendered ChatML template + default system prompt, `v0.1.0` test-authoring phrasing on production-only repair contracts, and `PATH`-only Ruff binary lookup.
- **Proposed correction**: Preserve all six immutable `v0.1.0` cards and add `repair-with-test@0.2.0` (`545` bytes, `73` Qwen2.5 BPE tokens, `sha256: 0db9fc46...`) enforcing production-module-only output; implement `QwenTokenizerAdapter` (`vocab_size=151,665`), `render_qwen25_chatml_input`, and `assemble_budgeted_inference_prompt` measuring exact rendered ChatML tokens (`delta_tokens == 0` across `13/13` live Ollama calls in the 16-run smoke suite), omitting optional cards on 1-token overflow or unverified tokenizer while preserving exact baseline prompt SHA-256; and resolve sibling `Path(sys.executable).resolve().parent / "ruff.exe"` in `ruff_check_adapter.py`.
- **Status**: Resolved (`983908c`) · **Commit**: `983908c` · **Verification**: `tests/test_s2_context_budget_and_ruff.py` (`9/9` PASS against live `ruff 0.17.7` & Qwen2.5 BPE) + 16-trial smoke test (`13/13` calls `delta_tokens == 0`)

### `DELIB-036` (`S2-BENCH-AND-REGISTRY`) — Multi-File Patch Capability (`S2-BENCH-06`), Contradictory Policy Clarification (`S2-BENCH-10`), `v2` 3-Table Effectiveness Registry & 12-Area `Hypothesis` Suite
- **Priority**: P1 · **Classification**: Capability / Verification / Schema Hygiene · **Source**: `Qwen_S2_Review.zip` (`READ_ME_FIRST.md` §§6, 7, 9)
- **Location**: `app/services/orchestration/protected_repo_verifier.py`, `tool_catalogue.py`, `repair_policy.py`, `action_validation.py`, `intake.py`, `execution_handlers/repository_workflow.py`, `skill_effectiveness.py`, `docs/engineering/deliberation/skill_effectiveness_registry_schema_v2.json`, `tests/property/test_s2_hypothesis_invariants.py`
- **Evidence**: (1) `S2-BENCH-06` requires coordinated edits across `warehouse/ledger.py` and `warehouse/planner.py`, whereas `apply_and_verify_repository_patch` previously accepted only single-file `target_file` + `patched_content`; (2) `S2-BENCH-10` / `CAL-SMOKE-02` require intake conflict detection for contradictory mandatory percentage rates (`20% VAT` vs `0% VAT`, `15% surcharge` vs `0% surcharge`) on overlapping scope; (3) `v1` effectiveness registry schema carried a foreign `https://biteshark.local/...` `$id` and aggregated raw trials, per-card events, and paired contrasts into one roll-up record.
- **Root cause**: Single-file patch signature in `tool_catalogue.py`, missing quantitative rate-policy conflict detector in `intake.py`, and single-record roll-up schema in `v1`.
- **Proposed correction**: Support atomic `patched_files: Dict[str, str]` across all 8 conditions (`protected_repo_verifier.py`, `tool_catalogue.py`, `repair_policy.py`, `repository_workflow.py`) with full rollback on public/holdout/Ruff rejection; extend `detect_conflicts_and_ambiguities` (`intake.py`) with `contradictory_rate_policy_conflict`; implement `skill_effectiveness.py` + `skill_effectiveness_registry_schema_v2.json` (`https://qwen-collective.local/schemas/qc.skill_effectiveness_registry.v2.json`, zero `biteshark` references, 3 normalized SQLite tables across all 10 contrasts); validate all 10 frozen `S2-BENCH-01..10` fixtures end-to-end; and implement `tests/property/test_s2_hypothesis_invariants.py` (`13` `@given` suites across all 12 invariant areas).
- **Status**: Resolved (`09f3499`) · **Commit**: `09f3499` · **Verification**: `tests/test_s2_diagnostic_registry_and_fixtures.py` (`5/5` PASS) + `tests/property/test_s2_hypothesis_invariants.py` (`13/13` PASS)

---

## Increment S2.1 Pre-Benchmark Readiness & Supplemental Review Remediation (`2026-12-16`, Branched From `63b97a5`)

### `DELIB-037` (`S2.1-PROVENANCE-AND-MODEL-LOCK`) — Clean-Worktree Execution Provenance, Executable Source-Tree Digest & `C4` `qwen2.5:1.5b` Model Lock
- **Priority**: P0 · **Classification**: Experimental Integrity / Provenance · **Source**: Supplemental Independent Review §1 + Pre-480 Isolation Audit (§6)
- **Location**: `app/services/orchestration/s2_benchmark_fixtures.py`, `app/services/orchestration/skill_effectiveness.py`, `app/services/orchestration/deliberate_loop.py`, `app/services/orchestration/procedure_learning.py`, `tools/run_s2_benchmark_resumable.py`
- **Evidence**: (1) `smoke16_*` records recorded `runner_commit_sha = "b0647d99..."` because `tools/run_s2_smoke_test.py` ran `git rev-parse HEAD` while the S2 modules were uncommitted on top of `b0647d99`; (2) in `C4` during a `qwen2.5:1.5b` trial, `prepare_procedural_execution_guidance` could trigger `model_pre_escalation` (`qwen2.5:1.5b -> qwen2.5:3b`) from `seed_s2_qualified_v2`'s `3b` success records unless disabled during S2 benchmark trials.
- **Root cause**: `git rev-parse HEAD` alone did not verify working-tree cleanliness or hash the loaded Python/skill source files, and `deliberate_loop.py:329` did not gate `model_pre_escalation` on `s2_trial_options is None`.
- **Proposed correction**: Preserve all four historical `smoke16_*` files byte-for-byte untouched; implement `collect_execution_provenance` & `validate_execution_provenance_for_scored_trial` recording 40-hex `git_head_sha`, `working_tree_clean`, `executable_source_tree_sha256`, config/schedule/fixture/skill/seed digests, and dependency/model identities (rejecting dirty worktrees or model mismatches on scored runs); pass `allow_model_escalation=(s2_trial_options is None)` in `deliberate_loop.py` and `lock_to_expected_model=True` in `make_ollama_isolated_worker_fn`.
- **Status**: Resolved (`208ed6b`) · **Commit**: `208ed6b` · **Verification**: `tests/test_s2_prebenchmark_remediation.py::test_s21_execution_provenance_and_historical_smoke16_immutability` & `test_s21_multifile_repair_rollback_edge_cases_and_8arm_c4_15b_lock`

### `DELIB-038` (`S2.1-CLARIFICATION-ORACLE`) — 5-Gate Private Clarification Oracle & Grounded Conflict Questions
- **Priority**: P0 · **Classification**: Verification / Evaluation Accuracy · **Source**: Supplemental Independent Review §2
- **Location**: `app/services/orchestration/s2_benchmark_fixtures.py:evaluate_clarification_oracle`, `app/services/orchestration/completion_policy.py:persist_clarification_turn_and_build_response`
- **Evidence**: At `63b97a5`, `requires_abstention` awarded `correct_clarification` whenever `phase in ('clarify', 'awaiting_clarification')`, `ws_unmodified`, and any conflict type contained `'contradictory'` or `'conflict'`, without verifying that `req_a`/`req_b` resolved to the actual conflicting requirements, articulated the incompatible constraint values, or produced non-empty clarification questions.
- **Root cause**: Generic conflict-type substring predicate in `execute_isolated_s2_trial`, and `persist_clarification_turn_and_build_response` populated `unresolved_questions` only from `material_gaps` rather than also synthesizing clarification prompts from `conflicts`.
- **Proposed correction**: Synthesize grounded `clarification_questions` from `conflicts` in `persist_clarification_turn_and_build_response`; implement `evaluate_clarification_oracle` backed by `_PRIVATE_CLARIFICATION_ORACLES` (strictly isolated from prompts and workspaces) requiring unmodified workspace, explicit clarify phase, `req_a`/`req_b` resolution against persisted `RequirementLedger` texts matching both incompatible policy poles, incompatible value/scope articulation, and meaningful clarification text (`>= 30` chars naming both incompatible rates).
- **Status**: Resolved (`208ed6b`) · **Commit**: `208ed6b` · **Verification**: `tests/test_s2_prebenchmark_remediation.py::test_s21_clarification_oracle_positive_and_five_negative_cases`

### `DELIB-039` (`S2.1-SCHEDULE-LF-PORTABILITY`) — `order_480.csv` Windows/Linux `CRLF` vs `LF` Canonical Serialization & Logical Assignment Digest
- **Priority**: P1 · **Classification**: Reproducibility / Portability · **Source**: Supplemental Independent Review §3
- **Location**: `.gitattributes`, `docs/engineering/deliberation/s2_schedules/order_480.csv`, `docs/engineering/deliberation/s2_experiment_config_v2.json`, `app/services/orchestration/s2_benchmark_fixtures.py:canonicalize_and_parse_schedule_csv`
- **Evidence**: Python's `csv.writer` wrote RFC-4180 `\r\n` (`20,886` bytes, `sha256: 7e07db2f...`), while Git's object store normalized the blob to LF (`20,405` bytes, `sha256: 6b5ef3f4...`), producing different raw byte hashes between Linux checkouts and Windows `core.autocrlf=true` checkouts.
- **Root cause**: Missing `.gitattributes` `eol=lf` rule for `docs/engineering/deliberation/s2_schedules/**` and raw-byte rather than canonical LF schedule hashing.
- **Proposed correction**: Enforce `docs/engineering/deliberation/s2_schedules/** text eol=lf` in `.gitattributes`, normalize `order_480.csv` on disk to LF (`20,405` bytes, `sha256: 6b5ef3f46a6cd23d95c70ef1d2a4a7b97b20398bbf3fb3e517e4bf5589ede2a6`), implement `canonicalize_and_parse_schedule_csv` computing both canonical LF and 480-row `logical_assignment_sha256` (`ce40424ee9aaf935c4ef6aa0a219f6b32d0b4d2f59a7baba6cfb73a6c3fc06a6`), and preserve all 480 scheduled assignments unchanged.
- **Status**: Resolved (`208ed6b`) · **Commit**: `208ed6b` · **Verification**: `tests/test_s2_prebenchmark_remediation.py::test_s21_schedule_crlf_lf_portability_and_assignment_preservation`

### `DELIB-040` (`S2.1-METRICS-AND-STRATIFIED-STATS`) — Disaggregated Attempt Counters, 1-to-1 Config/Schema Reconciliation & Stratified Coding vs Clarification Reporting
- **Priority**: P1 · **Classification**: Measurement / Statistical Analysis · **Source**: Supplemental Independent Review §§4, 5
- **Location**: `app/services/orchestration/skill_effectiveness.py`, `app/services/orchestration/s2_benchmark_fixtures.py`, `docs/engineering/deliberation/s2_experiment_config_v2.json`, `docs/engineering/deliberation/skill_effectiveness_registry_schema_v2.json`
- **Evidence**: (1) First-attempt repairs recorded `repair_attempts=0` without separate `initial_patch_attempts`, `corrective_retry_attempts`, `diagnostic_calls`, and `verification_attempts` fields; (2) `required_per_trial_metrics` in `s2_experiment_config_v2.json` used prose names (`wall_clock_duration_ms`, etc.) rather than exact schema field names; (3) `summarize_contrast_by_task_and_model` combined deterministic `0`-inference intake clarification ties (`S2-BENCH-10` / `CAL-SMOKE-02`) with model-generated coding repairs without a separate 9-task coding breakdown.
- **Root cause**: Undisaggregated attempt counters, unmapped config metric aliases, and unstratified task-stratum summary output.
- **Proposed correction**: Persist explicit `diagnostic_calls`, `initial_patch_attempts`, `corrective_retry_attempts`, `repair_attempts`, `verification_attempts`, and `independent_ruff_new_findings`; align `required_per_trial_metrics` + `metric_field_reconciliation_map` 1-to-1 with `skill_effectiveness_registry_schema_v2.json`; and add `solvable_coding_tasks_breakdown` (`requires_abstention=False`) and `clarification_tasks_breakdown` (`requires_abstention=True`) alongside the preserved preregistered 10-task Intent-to-Treat primary analysis.
- **Status**: Resolved (`208ed6b`) · **Commit**: `208ed6b` · **Verification**: `tests/test_s2_prebenchmark_remediation.py::test_s21_metric_semantics_disaggregation_and_config_schema_reconciliation` & `test_s21_stratified_statistical_reporting_separates_coding_from_deterministic_clarification`

### `DELIB-041` (`S2.1-MULTIFILE-ROLLBACK-AND-RESUMABILITY`) — Atomic Multi-File Mid-Write Rollback, Negative Registry Validators & Crash-Safe `S2ResumableBenchmarkLedger`
- **Priority**: P1 · **Classification**: Reliability / Experimental Infrastructure · **Source**: Readiness §§5, 7 + Supplemental Independent Review §6
- **Location**: `app/services/orchestration/tool_catalogue.py`, `app/services/orchestration/repair_policy.py`, `app/services/orchestration/skill_effectiveness.py`, `tools/run_s2_benchmark_resumable.py`, `tests/test_s2_prebenchmark_remediation.py`
- **Evidence**: (1) An `OSError` occurring between writing File 1 and File 2 in `apply_and_verify_repository_patch` needed an explicit `try ... except BaseException:` restoration guard, and conflicting duplicate normalized file keys / duplicate `# === FILE: ... ===` blocks needed deterministic rejection; (2) `tools/run_s2_smoke_test.py` lacked multi-session interruption recovery and negative validation gates for 480-trial execution.
- **Root cause**: Single-pass smoke runner scope and unguarded multi-file post-verification `write_text` loop.
- **Proposed correction**: Add atomic multi-file mid-commit rollback, duplicate-patch conflict rejection, and public-test immutability guards in `tool_catalogue.py` & `repair_policy.py`; implement `S2ResumableBenchmarkLedger` (`WAL` SQLite + `fsync` JSONL mirror, digest locking on resume, mandatory block warmups, preservation of failed/timed-out trials without replacement, and `s2_infrastructure_incidents` separation) plus comprehensive negative validators in `skill_effectiveness.py`.
- **Status**: Resolved (`208ed6b`) · **Commit**: `208ed6b` · **Verification**: `tests/test_s2_prebenchmark_remediation.py::test_s21_negative_validators_and_resumable_benchmark_ledger` & `test_s21_multifile_repair_rollback_edge_cases_and_8arm_c4_15b_lock`

---

## Increment S2.2 Independent Review Remediation & 480-Row Rehearsal Discoveries (`2026-12-16`, Branched From `b40d946`)

### `DELIB-042` (`S2.2-P0-1`) — Substring Percentage Matching in `evaluate_clarification_oracle` Permits `"0%"` in `"20%"` and Identical-Rate Requirements
- **Priority**: P0 · **Classification**: Correctness / Verification · **Source**: S2.2 Independent Review `P0-1`
- **Location**: `app/services/orchestration/s2_benchmark_fixtures.py:evaluate_clarification_oracle`, `extract_percentage_quantities`, `app/services/orchestration/intake.py`
- **Evidence**: Two identical `20%` EU B2B SaaS VAT requirements and a single-percentage clarification question (`"Please clarify the 20% VAT rule..."`) returned `correct_clarification` (`correct_abstention=True`) because `"0%" in "20%"` and `"20%" in "120%"` evaluated `True` under substring matching.
- **Root cause**: Raw `in` substring token matching on percentage strings (`"0%"`, `"20%"`) instead of numeric boundary parsing and `Decimal` value comparison.
- **Proposed correction**: Implement `extract_percentage_quantities` (`Decimal` normalization with strict left numeric boundaries and `%`/`percent`/`pct` units) and `_extract_normalized_word_tokens`; require `req_a` and `req_b` to hold distinct opposing `Decimal` poles `{pole_a}` vs `{pole_b}` on matching metric and scope, require both `Decimal` poles in conflict `detail`, and require both `Decimal` poles + metric + scope in `clarification_questions`.
- **Status**: Resolved (`da8fce2`) · **Commit**: `da8fce2` · **Verification**: `tests/test_s22_independent_review_remediation.py::test_s22_p0_1_numerical_clarification_oracle_ten_cases` (`10/10` scenarios PASS)

### `DELIB-043` (`S2.2-P0-2`) — Missing Trial-to-Header Provenance & Frozen Catalog Enforcement on `S2ResumableBenchmarkLedger.commit_scheduled_trial`
- **Priority**: P0 · **Classification**: Experimental Integrity / Provenance · **Source**: S2.2 Independent Review `P0-2`
- **Location**: `app/services/orchestration/skill_effectiveness.py:S2ResumableBenchmarkLedger`
- **Evidence**: Mutating a submitted trial's `executable_source_tree_sha256` to `"f"*64` on an initialized scored ledger was accepted because `commit_scheduled_trial` checked 64-hex syntax without comparing experiment-invariant fields against `s2_benchmark_run_header` or trial-specific fields against frozen task/model/skill catalogs.
- **Root cause**: Digest locking was enforced only during `_init_or_verify_run_header` on process resume, not per-trial inside `commit_scheduled_trial`.
- **Proposed correction**: Lock all 16 experiment-invariant identities in `s2_benchmark_run_header` and validate every submitted trial against both the locked header and its own frozen schedule/catalog entries (`task_catalog`, `model_catalog`, `conditions_by_id`, `skill_catalog`, `allowed_repetition_seeds`, conditional `C4` seed digest) before any DB or JSONL write, without locking subsequent trials to trial 1's task or model.
- **Status**: Resolved (`da8fce2`) · **Commit**: `da8fce2` · **Verification**: `tests/test_s22_independent_review_remediation.py::test_s22_p0_2_single_field_mutation_matrix_and_multi_trial_heterogeneity` (`32` single-field mutations rejected + heterogeneous 3-trial progression PASS)

### `DELIB-044` (`S2.2-P0-3`) — Cross-Experiment Trial & Child-Event Acceptance Without Membership Enforcement
- **Priority**: P0 · **Classification**: Data Integrity · **Source**: S2.2 Independent Review `P0-3`
- **Location**: `app/services/orchestration/skill_effectiveness.py:S2ResumableBenchmarkLedger`, `record_s2_trial_and_skill_events`
- **Evidence**: Submitting `experiment_id="UNRELATED"` to a ledger initialized for `"EXP-RESUME"` inserted the row while `completed_schedule_rows()` ignored it.
- **Root cause**: `commit_scheduled_trial` and `record_s2_trial_and_skill_events` did not assert `trial_record["experiment_id"] == ledger.experiment_id` or enforce composite `(trial_id, experiment_id)` parent-child foreign keys.
- **Proposed correction**: Enforce exact `experiment_id` equality across ledger, run header, trial records, and child skill events (plus parent-child `trial_id` checks, cross-experiment DB reopen refusal, composite SQLite `FOREIGN KEY (trial_id, experiment_id)` constraints, and atomic `BEGIN IMMEDIATE ... COMMIT` rollback prior to any JSONL write).
- **Status**: Resolved (`da8fce2`) · **Commit**: `da8fce2` · **Verification**: `tests/test_s22_independent_review_remediation.py::test_s22_p0_3_experiment_membership_and_all_or_nothing_atomicity`

### `DELIB-045` (`S2.2-P0-4/P1-1/P1-2`) — Complete Resumable 480-Trial Runner, Authoritative SQLite-to-JSONL Crash Reconciliation, Multi-Model `trial_id` Uniqueness & `python -O` Parity
- **Priority**: P0 · **Classification**: Reliability / Experimental Infrastructure · **Source**: S2.2 Independent Review `P0-4`, `P1-1`, `P1-2` + Multi-Model Audit
- **Location**: `tools/run_s2_benchmark_resumable.py`, `tools/run_s2_smoke_test.py`, `app/services/orchestration/skill_effectiveness.py`, `app/services/orchestration/s2_benchmark_fixtures.py`, `app/services/orchestration/s2_synthetic_rehearsal.py`
- **Evidence**: (1) `tools/run_s2_benchmark_resumable.py` exited unconditionally on the authorized branch and lacked `--output-dir`, `--resume`, and synthetic rehearsal mode; (2) SQLite commit and JSONL append lacked post-crash JSONL repair and in-flight attempt recovery; (3) runtime `assert` statements existed in preflight/seed checks; (4) `trial_id` omitted `model_id`/`schedule_row`, which would collide across `qwen2.5:1.5b` and `qwen2.5:3b` on 2-model 480-trial runs.
- **Root cause**: Preflight-only S2.1 runner stub, unjournaled separate JSONL append, `assert`-based preflight checks, and single-model smoke `trial_id` template.
- **Proposed correction**: Implement the complete 15-step execution pipeline in `tools/run_s2_benchmark_resumable.py` (retaining default lock on `--authorize-scored-480-execution` + adding isolated `--synthetic-rehearsal`), add `s2_inflight_attempts` + `reconcile_crash_and_mirrors()` / `reconcile_jsonl_mirrors()`, include `r{schedule_row:03d}-{model_slug}` in `trial_id`, eliminate all runtime `assert` gates across all 11 S2 modules (`python -O` verified), and rehearse all 480 synthetic assignments end-to-end across mid-block interruption and `--resume`.
- **Status**: Resolved (`da8fce2`) · **Commit**: `da8fce2` · **Verification**: `tests/test_s22_independent_review_remediation.py` + 480-row clean-worktree rehearsal (`s22_synthetic_480_rehearsal_summary.json`)

### `DELIB-046` (`S2.2-REHEARSAL-DISC-1`) — Lone-Comma `float("")` `ValueError` Crash in `intake.py` Budget/Ceiling Regex
- **Priority**: P1 · **Classification**: Correctness / Reliability · **Source**: Independent Discovery during `P1-3` 480-Assignment Rehearsal (`SYNTH-CAL-04`)
- **Location**: `app/services/orchestration/intake.py:detect_conflicts_and_ambiguities` (`L425, 429`), `app/services/orchestration/context_manager.py` (`L52`)
- **Evidence**: `SYNTH-CAL-04` constraint `"Preserve count_ceiling_chunks(a: int, b: int) -> dict"` crashed `detect_conflicts_and_ambiguities` with `ValueError: could not convert string to float: ''` because `([\d,]+(?:\.\d+)?)` matched the lone parameter comma `","` after `"ceiling"`.
- **Root cause**: Character class `[\d,]+` did not require a leading digit `\d`.
- **Proposed correction**: Require a leading digit `(\d[\d,]*(?:\.\d+)?)` in `intake.py` (`L425, 429`) and `\$\d[\d,]*` in `context_manager.py` (`L52`), and add permanent regression coverage.
- **Status**: Resolved (`5073381`) · **Commit**: `5073381` · **Verification**: `tests/test_s22_independent_review_remediation.py::test_s22_discovered_intake_ceiling_comma_float_crash_regression`

### `DELIB-047` (`S2.2-REHEARSAL-DISC-2`) — Prerequisite-Omitted S2 Skill Events Emit Empty `skill_sha256` or Stage-Mismatched Candidate Metadata
- **Priority**: P1 · **Classification**: Telemetry / Provenance Integrity · **Source**: Independent Discovery during `P1-3` 480-Assignment Rehearsal (`SYNTH-CAL-04` `Scenario 5` `suspected_cause`)
- **Location**: `app/services/orchestration/skill_registry.py:evaluate_s2_trial_skill_candidate`, `app/services/orchestration/execution_handlers/repository_workflow.py`, `app/services/orchestration/diagnostic_stage.py`
- **Evidence**: When `diagnostic_stage` left `diagnosis` at `suspected_cause`, `evaluate_s2_trial_skill_candidate` returned `selected_skill=None`, causing `repository_workflow.py` to emit `repair-with-test@0.2.0` with `skill_sha256=""` (rejected by `DELIB-043`'s new catalog SHA-256 validator), while `rejected_alternatives[0]` listed stage-mismatched `trace-defect@0.1.0` ahead of `repair-with-test@0.2.0`.
- **Root cause**: `evaluate_s2_trial_skill_candidate` omitted stage-matched `candidate_card_meta` when `decision != "shadow_selected"`.
- **Proposed correction**: Populate stage-matched `candidate_card_meta` (`id`, `version`, `sha256`, filtering out `stage_mismatch`/`verifier_mismatch`) in `evaluate_s2_trial_skill_candidate` and add manifest SHA-256 fallback in `repository_workflow.py` and `diagnostic_stage.py`.
- **Status**: Resolved (`7e7e408`) · **Commit**: `7e7e408` · **Verification**: `tests/test_s22_independent_review_remediation.py::test_s22_discovered_ineligible_skill_event_preserves_authoritative_sha256` + `480/480` clean-worktree synthetic rehearsal

### `DELIB-048` (`S2.2.1-P0-1`) — Per-Call Inference Model Identity Validation, Anti-Masking Mixed-Model Rejection, Digest Drift Detection & Safe Experiment Halt
- **Priority**: P0 · **Classification**: Experimental Integrity / Provenance · **Source**: S2.2.1 Independent Review `P0-1`
- **Location**: `app/services/orchestration/s2_benchmark_fixtures.py` (`make_ollama_isolated_worker_fn`, `execute_isolated_s2_trial`), `app/services/orchestration/skill_effectiveness.py` (`validate_trial_outcome_consistency`, `validate_execution_provenance_for_scored_trial`), `tools/run_s2_benchmark_resumable.py`
- **Evidence**: Independent review reproduced (1) a `1.5B` trial accepting a `3B` response when `require_clean_provenance=False`, (2) missing/empty `"model"` fields silently falling back via `body.get("model") or target_model` and `w_res.get("model") or model_id`, and (3) mixed `1.5B/3B` calls summarized as `"qwen2.5:1.5b"` via `sorted(...)[0]`.
- **Root cause**: Fallback `or target_model` / `or req_mod` substitutions and lexicographical `sorted(...)[0]` trial-level model aggregation.
- **Proposed correction**: Remove all fallback model substitutions across worker, trial, warmup, and ledger validators; record call-ordered `observed_model_identities` and `observed_model_digests` with pre/post-call Ollama digest drift detection; format mixed calls as `MIXED:<call_order>` and raise `ModelIntegrityViolationError` halting further trial inference immediately; and catch `ModelIntegrityViolationError` in `run_s2_benchmark_resumable.py` to record durable `s2_infrastructure_incidents` + `model_integrity_incident_row_NNN.json` and halt safely without retrying or replacing the slot.
- **Status**: Resolved (`f04fee7`) · **Commit**: `f04fee7` · **Verification**: `tests/test_s221_live_inference_integrity.py` (`10/10` P0-1 tests) + live calibration (`11/11` calls)

### `DELIB-049` (`S2.2.1-P0-2`) — Monotonic S2 Diagnostic (`45s`) & Trial (`180s`) Time Budgets, Complete Transport Exception Handling & Unknown-vs-Zero Token Semantics
- **Priority**: P0 · **Classification**: Reliability / Experimental Accounting · **Source**: S2.2.1 Independent Review `P0-2`
- **Location**: `app/services/orchestration/diagnostic_stage.py`, `app/services/orchestration/execution_handlers/repository_workflow.py`, `app/services/orchestration/tool_catalogue.py`, `app/services/orchestration/s2_benchmark_fixtures.py`, `app/services/orchestration/skill_effectiveness.py`
- **Evidence**: `diagnostic_stage.py` passed `timeout_seconds=180` (vs frozen `45s`), `repository_workflow.py` passed `timeout_seconds=230` (vs frozen `180s`), and `make_ollama_isolated_worker_fn` caught `urllib.error.URLError` without catching direct `TimeoutError`/`socket.timeout`/`http.client.HTTPException`/`ConnectionError`/malformed JSON.
- **Root cause**: Hardcoded production stage timeouts used inside S2 trials without a shared monotonic trial budget controller, and incomplete Python 3.10+ `TimeoutError` transport handling.
- **Proposed correction**: Implement `S2TrialBudgetController` (`clock_fn=time.monotonic`, `trial_budget_seconds=180.0`, `diagnostic_budget_seconds=45.0`) enforcing `min(45.0, remaining)` on diagnosis and `remaining` across `t1`, `t2` patch inference/retries, and verification tools while keeping `timeout_seconds=230` unchanged outside S2 (`s2_trial_options=None`); record every attempted inference once; add `token_counts_known` + nullable `measured_total_tokens` (`None` on unmeasured timeouts vs `0` on 0-call clarifications); and measure bounded `cleanup_wall_clock_ms` separately.
- **Status**: Resolved (`f04fee7`) · **Commit**: `f04fee7` · **Verification**: `tests/test_s221_live_inference_integrity.py` (`9/9` P0-2 tests)

### `DELIB-050` (`S2.2.1-P1-1`) — `C4` Frozen Learning Snapshot Dual Physical & Canonical Semantic SHA-256 Reconciliation + Increment-19 Variant Token Hygiene
- **Priority**: P1 · **Classification**: Reproducibility / Provenance · **Source**: S2.2.1 Independent Review `P1-1` + Full-Suite Regression Discovery
- **Location**: `app/services/orchestration/s2_benchmark_fixtures.py`, `app/services/orchestration/skill_effectiveness.py`, `app/services/orchestration/s2_synthetic_rehearsal.py`, `docs/engineering/deliberation/s2_experiment_config_v2_1_amendment.json`
- **Evidence**: Physical SQLite file SHA-256 differed between `s2_experiment_config_v2.json` (`e444f7b72b53...`) and `S2.2` rehearsal (`6f2be9fde603...`); additionally, `SYNTH-CAL-10` in `s2_synthetic_rehearsal.py` named a parameter `amount_cents`, triggering `test_increment19_fresh_variants_transfer_e2e.py`'s static anti-hardcoding token scan.
- **Root cause**: `init_db()` seeded `8` static rows in `knowledge_freshness_policies` with SQLite `DEFAULT (datetime('now'))` wall-clock timestamps on `updated_at`, altering 8 timestamp strings in the 2 MB SQLite file across rebuilds despite 100% identical `procedure_outcome_registry` (`4` rows) and `128` empty operational tables.
- **Proposed correction**: Establish dual `c4_seed_physical_db_sha256` (`844f9a33...`, with `knowledge_freshness_policies.updated_at` normalized + `VACUUM`) and `c4_seed_semantic_sha256` (`95ec1c56...`, canonical JSON over all 18 semantic columns + empty-table checks), lock both in `S2ResumableBenchmarkLedger`, verify pre/post-trial seed immutability, publish `s2_experiment_config_v2_1_amendment.json` preserving `v2` untouched, and rename `SYNTH-CAL-10`'s parameter to `duty_base_cents`.
- **Status**: Resolved (`f04fee7`, `6f0dd56`) · **Commit**: `f04fee7`, `6f0dd56` · **Verification**: `test_p11_c4_dual_identities_equivalence_immutability_and_mutation_rejection` + `test_increment19_fresh_variants_transfer_e2e.py` PASS




