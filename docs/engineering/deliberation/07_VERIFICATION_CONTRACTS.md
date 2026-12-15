# 07 — Independent Verification Contracts

Every verifier in `REGISTERED_CONTROLLER_VERIFIERS` (`24` total) must derive its pass/fail verdict from **authoritative inputs and actual staged artifact bytes** at the checkpoint boundary, never from unverified caller assertions.

---

## 1. Epistemic Search Eligibility Contract (`tool_catalogue.py:search_and_retrieve_sources`)

1. **Disqualification / Contradiction First**:
   - Any item with `verification_status in ("failed", "blocked", "stale", "superseded")` or explicit contradiction metadata (`qualifiers.contradicted == True`, `qualifiers.contradiction_of`, or `epistemic_category == "verification_failure"`) is **never** placed in `sources` or `claims`. Failed/blocked/contradictory items are placed in `contradictions` (and `excluded_items` with `exclusion_reason`).
2. **Temporal Cutoff (`as_of_date`)**:
   - When `as_of_date` (`YYYY-MM-DD`, UTC) is supplied and an item carries an explicit `effective_date` / `published_date` in `qualifiers` strictly greater than `as_of_date`, the item is routed to `excluded_items` (`exclusion_reason="after_as_of_date"`). Items without explicit date qualifiers remain eligible with `undated_source_count` and `temporal_coverage` disclosed in the result payload.
3. **Positive Category & Status Whitelist**:
   - `sources`: `epistemic_category in ("source_observation", "verified_artifact")` AND `verification_status in ("observed", "supported", "verified_for_scope")`.
   - `claims`: `epistemic_category in ("supported_claim", "derived_result")` AND `verification_status in ("supported", "verified_for_scope")`.
   - All other categories (`model_proposal`, `hypothesis_or_estimate`, `user_instruction_or_decision`, or unknown categories) or unverified statuses (`proposed`, `unknown`, `partial`) are routed to `excluded_items` (`exclusion_reason="unverified_or_non_evidence_category"`).
4. **Anti-Crowding Pagination**:
   - Queries paginate `search_project_epistemic_fts` across pages until up to `20` *eligible* items are collected or FTS matches are exhausted, preventing `20` high-BM25 failed attempts from hiding valid evidence.

---

## 2. Research Synthesis Verifier (`verifier:research_synthesis_v1`)

1. `epistemic_search_executed`: `sources` and `claims` are lists produced by `qc.source_retrieval.v1`.
2. `artifact_published`: `staged["artifact_id"]` and `staged["artifact_sha256"]` exist and match the staged report bytes.
3. `objective_evidence_grounded`:
   - Default (`require_supporting_evidence=True`): Requires `len(eligible_sources) + len(eligible_claims) >= 1`, every `[epi-...]` citation ID in the staged markdown resolves to an eligible record in `sources ∪ claims` (zero dangling or excluded/failed references), and any `contradictions` found are disclosed in a `## Contradictions & Disputed Evidence` section rather than silently omitted.
   - Explicit negative-search / inventory mode (`allow_empty_inventory=True`): Passes with `verified_status="scoped_zero_match_inventory"` only when the report explicitly discloses zero matching items and makes zero unsupported factual claims.

---

## 3. Grounded Supplier Recommendation Memo Verifier (`verifier:grounded_recommendation_memo_v1`, `DELIB-005` + `DELIB-017` / `M1`)

Recomputed inside `_verify_grounded_recommendation_memo` (`verify_grounded_recommendation_memo_payload`) directly from the staged markdown (`raw["staged_markdown"]` verified against `staged["artifact_sha256"]`) and authoritative `comparison_snapshot`:

1. **Exact Token-Bounded Supplier ID & Revision Consistency (`cites_recommended_supplier`)**:
   - Both narrative body and structured header (when present) must match `(?<![A-Za-z0-9_-])<re.escape(expected_supplier)>(?![A-Za-z0-9_-])` (`SUP-AB` does **not** match `SUP-A`).
   - Any explicit revision citation bound to `expected_supplier` (`SUP-A (Revision N)` / `Revision N of SUP-A`) must match `int(expected_revision)`.
2. **Entity-and-Role Semantic Monetary Grounding (`cites_exact_decimal_cost`, `DELIB-017` / `M1`)**:
   - Segments both narrative and header into sentences and contrasting discourse clauses (`;`, `while`, `whereas`, `compared to`, `versus`, `vs.`, `outperforming`, plus multi-supplier coordinate `and` conjuncts) while tracking the active coreference supplier subject across sentences (`"Its total"`, `"that supplier"`, `"Overall outlay"`).
   - Classifies every monetary mention (`$X`, `USD X`, `X USD`, `X.YY`) into three semantic roles:
     - `budget_or_constraint` (`budget`, `ceiling`, `cap`, `limit`, `allowance`, `target`, `threshold`, `under/within/below/against <amount>`): **never** satisfies winner total cost, and if `max_budget` is supplied, any contradicting budget claim fails grounding.
     - `component_or_delta` (`per unit`, `/unit`, `unit price`, `shipping`, `fee`, `tax`, `discount`, `savings`, `cheaper by`, `difference of`): allowed as supplementary detail without satisfying or contradicting total cost.
     - `overage_delta` (`exceeded ... budget by $D`, `over by $D`, `overage of $D`): bound to the governing supplier and verified against `all_option_costs[sup] - max_budget` whenever both are provided (accepting true overage explanations such as `SUP-HELIOS` `$14,200.00 - $12,600.00 = $1,600.00` while rejecting false overage hallucinations such as `SUP-FARADAY` `$3,490.00 < $4,000.00` claiming `$400.00` overage).
     - `supplier_total_or_quote`: bound to the nearest governing supplier token in the clause (supporting both forward `"SUP-A at $550"` and reversed `"At $770, we select SUP-A"`), or to the active coreference subject.
   - Requires **`>= 1` non-budget, non-component `supplier_total_or_quote` bound to `expected_supplier` equal to `Decimal(expected_total_cost)` AND `0` `supplier_total_or_quote` mentions bound to `expected_supplier` unequal to `Decimal(expected_total_cost)`** (and `0` competing supplier total mentions contradicting `all_option_costs`), independently across both header and body.
   - When live-worker synthesis exhausts repair attempts without passing grounding, `supplier_workflow.py` transitions cleanly to `'blocked'` without publishing an unverified artifact, receipt, or `verified_success` learning row.
3. **No Disqualified or Non-Recommended Supplier Recommended (`no_disqualified_supplier_recommended`)**:
   - Rejects if any disqualified or non-recommended supplier token appears as the target of a positive recommendation/selection verb (`recommend`, `select`, `choose`, `winner is`, `award to`) in header or body.
4. **Non-Empty Grounded Rationale (`non_empty_synthesis`)**: `>= 40` non-whitespace narrative characters.

---

## 4. Per-Contract Protected-Acceptance Obligation Lattice (`decide_deliberate_outcome`, `DELIB-015` / `C1`)

Project-level protected acceptance (`establishes_protected_acceptance=True`, `should_record_learning=True`) is derived **per contract** from `verifier_id`, `output_summary`, and signed `TrustedVerificationReceipt`s (never from top-level `domain == "repository_bugfix"` or `t1_/t2_` task-key conventions), aggregated via a strict dominance lattice (`open_obligations` surfaced on coordinator output and memory state):

`dispatch_stopped` > `blocked` > `partial_progress` > `unverified_or_stale_receipt` > `public_diagnostics_passed` > `scoped_zero_match_inventory` > `verified_for_scope` (`establishes_protected_acceptance=True`).

Any contract carrying `verifier:protected_repo_bugfix_v1` or `verifier:repo_change_summary_v1` in a standalone, composite, reversed-order, or custom-key DAG requires an active `holdout_test_dir` with `holdout_tests_run >= 1` passing inside the configured verifier backend before `establishes_protected_acceptance` or procedural learning can become `True`.

---

## 5. Financial Ledger & Work Mode Deliverable Verifiers

- **`verifier:financial_reconciliation_v1`**: Requires `schema_valid == True` (all mandatory ledger keys present and Decimal-parseable; malformed inputs like `{"items": []}` return `schema_valid=False` without raising `KeyError` and fail verification cleanly) + `decimal_reconciled` + `artifact_published`.
- **`verifier:work_deliverable_synthesis_v1`**: Requires `char_length >= 60`, `has_provenance_section == True`, `artifact_published == True`, AND `upstream_provenance_complete`: when `required_upstream_count > 0`, `provenance_entries_count == required_upstream_count` and `all_upstream_verified == True` (allowing `provenance_entries_count == 0` **only** when `required_upstream_count == 0` for direct single-stage drafts).
