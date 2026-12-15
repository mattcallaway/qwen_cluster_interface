# 01 — Baseline Assessment & Independent Finding Classification

## 1. Repository & Running Cluster Baseline

| Property | Measured Value |
|---|---|
| **Reviewed commit in supplied audits** | `9f3baa4a76f686bbe385f51f97c80196f967475b` |
| **Local `main` & `origin/main` HEAD** | `9f3baa4a76f686bbe385f51f97c80196f967475b` *(exact match — 0 commits divergence)* |
| **Uncommitted modifications on `main`** | None (`git status --short --branch` -> `## main...origin/main`) |
| **Isolated engineering worktree** | `c:\Users\Matt C\.gemini\antigravity-ide\scratch\qwen-collective-deliberation` (`refactor/deliberation-engine-2026-12-14`) |
| **Live local Windows controller** | `GET http://127.0.0.1:8000/api/v1/health` -> `200 OK`, `version: 1.1.0`, `git_revision: 9f3baa4a76f686bbe385f51f97c80196f967475b`, `process_started_at: 2026-12-11T20:51:56.121826+00:00` *(left untouched during refactor via isolated git worktree)* |
| **Active fleet workers & models** | `desktop-worker-01` (`qwen2.5:3b`, `qwen2.5:1.5b` + `qc_gpu_worker` CUDA `qwen2.5:1.5b`), `qwen-laptop` (`qwen2.5:1.5b`, `llama3.2:1b` + Linux systemd root-image sandbox), `qwen-vps` (standing-watch sentinel), `pi-brain` (`qwen2.5:0.5b`) |
| **SQLite schema & migrations** | Baseline schema + 24 applied migrations (`app/migrations.py`, including Migration 23 `project_task_contracts` & `procedure_outcome_registry` and Migration 24 `software_review_items`) |
| **Repository pytest baseline at `9f3baa4`** | `1,545` executable tests passing, `12` hardware/environment skipped (`0` standing failures; note `TEST_ATLAS.md` still displays historical Dec 8 post-Batch-1 JUnit metadata from `72bd6c6` prior to Wave 5 test modernization in `156cae5`) |
| **Codebase Intelligence System (CIS)** | `9 / 9` validation checks passing (`1,077` tracked files, `5,447` symbols, `287` routes, `25,431` edges) |

---

## 2. Recalculated `deliberate_loop.py` Structural Measurements

Independently measured via Python `ast` on `app/services/orchestration/deliberate_loop.py` at `9f3baa4`:

| Metric | Supplied Review Baseline | Independently Measured (`9f3baa4`) | Parity |
|---|---:|---:|---|
| Physical lines | `3,933` | **`3,933`** | Exact match |
| Top-level functions | `48` | **`48`** | Exact match |
| Registered verifier functions | `24` | **`24`** (`10` deliberate + `14` Work Mode) | Exact match |
| Main coordinator (`advance_deliberate_project`) line range | `2392–3931` (`1,540` lines) | **`2392–3931` (`1,540` lines)** | Exact match |
| `ast.If` conditional branches inside coordinator | `63` | **`63`** | Exact match |
| `ast.For` loops inside coordinator | `8` | **`8`** | Exact match |
| `execute_checkpointed_work_boundary` call sites | `11` | **`11`** | Exact match |
| Domain-specific `verifier_id` execution branches | `10` | **`10`** | Exact match |

Full per-function AST measurements are archived in [functions_baseline.csv](functions_baseline.csv).

---

## 3. Independent Reproduction of Supplied Experimental Package

Executed against `9f3baa4` inside `.venv` (Python 3.12.10) using temporary SQLite directories:

- `lab.py` (`18` `advance_deliberate_project` calls across `14` scenarios): **100% identical** to supplied `before.json`.
- `resume.py` (`3`-step quote-replacement sequence `rev1 $55 -> rev2 $77 -> None`): **100% identical** to supplied `resume_before.json`.
- `check_memo.py` (`6` isolated `_check_memo_text` predicate trials): **100% identical** to supplied `predicate.json`.
- `git apply --check cleanup.patch`: **Applies cleanly (`exit 0`)**; removes `61` lines from `advance_deliberate_project` (`44` net file lines) with zero behavioral change (intentionally preserving all existing defects).
- `Qwen_Antigravity_Audit.md` `probe.py` (`A1`, `A2`, `A3`, `A5`): **100% reproduced** all four failure modes.

---

## 4. Independent Classification of All Supplied Findings

| Finding Reference | Summary | Independent Classification | Verification Evidence |
|---|---|---|---|
| **Loop Review #1** (`DELIB-001`) | Changed evidence (`quotes_data` rev 2) used for single step then disappears on resume due to `idempotency_key=f"intake:raw_quotes:{project_id}"` | **Confirmed** *(expanded with sibling discovery in `app/routes/chat.py:862-884`)* | Reproduced via `resume.py`; `working_memory.py:625-635` deduplicates by `(project_id, idempotency_key)` and returns revision 1 unchanged. Same static key pattern also exists in `app/routes/chat.py:870,883`. |
| **Audit A1** (`DELIB-002`) | `tool_catalogue.py` `search_and_retrieve_sources` classifies `failed` `source_observation` into `sources` and `blocked` `supported_claim` into `claims` | **Confirmed** | Reproduced at `tool_catalogue.py:1574-1581`: category `if/elif` runs before `verification_status` eligibility check, `else:` falls back to `sources`, and `limit=20` per query can be crowded out by ineligible rows. |
| **Audit A2 & Loop #4c** (`DELIB-003`) | Empty research (`0` sources, `0` claims) passes `_verify_research_synthesis`, issues signed receipt, and completes project with `establishes_protected_acceptance=True` | **Confirmed** | Reproduced end-to-end in `lab.py` (`research 0 completed verified_for_scope True True ['verified']`) and `deliberate_loop.py:1373-1385, 3701-3737`. |
| **Loop Review #2** (`DELIB-004`) | Partial progress (`final_cycle_phase='execute'`) reports `verification_scope='verified_for_scope'` and `establishes_protected_acceptance=True`; `run_id` kwarg overwritten; duplicate learning rows on repeat completion; `draft -> completed` project mirror warning | **Confirmed** *(all 4 sub-issues verified)* | Reproduced in `lab.py` (`partial 0/1`, `zero 0`, `research 1`): defaults at `deliberate_loop.py:3828-3829` are not cleared on `final_phase='execute'` (`L3877`), `run_id` overwritten at `L2448`, `record_procedure_outcome` unguarded at `L3863`, and `states.sync_project_status` logs `Cannot change project status from draft to completed`. |
| **Loop Review #3** (`DELIB-005`) | `_check_memo_text` accepts `1550.00`, `550.99`, and `SUP-AB` when `SUP-A` and `550.00` are expected; `_verify_grounded_recommendation_memo` trusts precomputed `raw["memo_checks"]` | **Confirmed** | Reproduced via `check_memo.py` (`deliberate_loop.py:2890-2906` strips `.00` to `"550"` and uses raw substring `in`, while `L1285-1294` reads `raw.get("memo_checks")` without inspecting staged bytes). |
| **Loop Review #4a/4b** (`DELIB-006`) | Malformed `financial_ledger={'items': []}` raises unhandled `KeyError('total')`; missing domain inputs return `blocked` step while leaving contract `ready` to repeat on resume | **Confirmed** | Reproduced in `lab.py` (`finance 0` raises `KeyError('total')` at `financial_ledger.py:283`; `no ledger 0` and `no ledger 1` both execute and block without updating `project_task_contracts.status`). |
| **Audit A3** (`DELIB-007`) | Work Mode `synthesize_verified_deliverable` registers `"Verified Work Mode deliverable..."` before checkpoint verification, skips description updates on repeat runs, and `_verify_work_deliverable_synthesis` accepts `provenance_entries_count >= 0` unconditionally | **Confirmed** | Verified at `work_mode.py:1808-1818` and `deliberate_loop.py:1518-1531`. Direct single-stage drafts legitimately have 0 upstream stages, whereas multi-stage DAG sessions must verify upstream provenance entries and use neutral labels prior to verification. |
| **Audit A4** (`DELIB-008`) | `search_and_retrieve_sources` accepts and echoes `as_of_date` without filtering or cutoff disclosure; `deliberate_loop.py:3707` does not pass `as_of_date` | **Confirmed** | Verified at `tool_catalogue.py:1551, 1590` and `deliberate_loop.py:3705-3708`. |
| **Audit A5 & Loop #5a** (`DELIB-009`) | Substring `"patch"` inside `"dispatch"` routes `"Research dispatch logistics and cite sources."` to `repository_bugfix`; stale rebinding relies on `tkey.startswith("t1_")` | **Confirmed** | Reproduced in `lab.py` (`dispatch 0`) and `probe.py` (`deliberate_loop.py:1003, 2596`). |
| **Loop Review #5c** (`DELIB-010`) | Retry limits diverge across 5 locations; `previous_action_signatures` resets per call and ignores input changes; `repo_inspection_and_reproduction` double-counts proposal stats (`L3087-3090`) | **Confirmed** | Verified at `deliberate_loop.py:1079, 2544-2546, 2695-2708, 2926, 3087-3090, 3260`. |
| **Loop Review Structural** (`DELIB-011`) | `deliberate_loop.py` is a 3,933-line monolith with a 1,540-line coordinator mixing scheduling, 10 domain handlers, 24 verifiers, worker polling, learning, and benchmark cases | **Confirmed** | Verified via AST analysis (`functions_baseline.csv`). |
| **Loop Review #5b & Prompt §7/8** (`DELIB-012`) | `query_verified_procedures` has 0 production callers; `parse_and_validate_model_action_proposal` and `evaluate_next_action_appropriateness` are disconnected from live scheduling; decomposition is fixed templates | **Confirmed** | Verified via CIS `callers` query: `query_verified_procedures` is only called in tests; coordinator builds proposals directly from `next_tc` (`L2640-2645`). |
| **Audit A6** (`DELIB-013`) | End-to-end resilience verification needed for unavailable worker, delayed post-expiry worker submission, and crash between artifact staging and checkpoint publication | **Confirmed (Test Gap)** | Primitives exist in `worker.py` and `working_memory.py` (`reconcile_crash_publication_journal`), requiring dedicated combined acceptance tests verifying single deliverable publication and degraded state visibility. |
| **Independent Discovery** (`DELIB-014`) | Per-iteration redundant SQLite opens/queries (`load_durable_requirement_ledger`, `list_task_contracts`, `extract_constraints_from_ledger`) and duplicate `compare_options_against_constraints` re-execution in `t3_synthesize_recommendation` | **Confirmed** | Verified at `deliberate_loop.py:2449, 2483, 2537, 2574-2576, 2629, 2878-2883, 3826-3827`. |
