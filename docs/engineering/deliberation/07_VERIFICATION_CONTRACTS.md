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

## 3. Grounded Supplier Recommendation Memo Verifier (`verifier:grounded_recommendation_memo_v1`)

Recomputed inside `_verify_grounded_recommendation_memo` from the staged markdown (`raw["staged_markdown"]` verified against `staged["artifact_sha256"]`) and authoritative `comparison_snapshot`:

1. **Exact Token-Bounded Supplier ID (`cites_recommended_supplier`)**:
   - Narrative synthesis section must match `(?<![A-Za-z0-9_-])<re.escape(expected_supplier)>(?![A-Za-z0-9_-])` (`SUP-AB` does **not** match `SUP-A`).
2. **Exact Decimal Total Cost (`cites_exact_decimal_cost`)**:
   - Extract currency/cost numbers from the narrative synthesis section, normalize commas, and compare via `Decimal(token) == Decimal(expected_total_cost)` (`$550` and `$550.00` match `Decimal("550.00")`; `$1,550.00`, `$550.99`, and `$55.00` do **not** match).
3. **No Conflicting Narrative Recommendation or Cost (`no_conflicting_recommendation_claims`)**:
   - Reject if any sentence recommending `expected_supplier` asserts a `Decimal` total cost unequal to `Decimal(expected_total_cost)`, or if header values contradict the narrative body.
4. **No Disqualified or Non-Recommended Supplier Recommended (`no_disqualified_supplier_recommended`)**:
   - Reject if any disqualified or non-recommended supplier ID appears as the target of a positive recommendation phrase (`recommend <ID>`, `<ID> is the best/selected/recommended option`).
5. **Non-Empty Grounded Rationale (`non_empty_synthesis`)**: `>= 40` non-whitespace narrative characters.

---

## 4. Financial Ledger & Work Mode Deliverable Verifiers

- **`verifier:financial_reconciliation_v1`**: Requires `schema_valid == True` (all mandatory ledger keys present and Decimal-parseable; malformed inputs like `{"items": []}` return `schema_valid=False` without raising `KeyError` and fail verification cleanly) + `decimal_reconciled` + `artifact_published`.
- **`verifier:work_deliverable_synthesis_v1`**: Requires `char_length >= 60`, `has_provenance_section == True`, `artifact_published == True`, AND `upstream_provenance_complete`: when `required_upstream_count > 0`, `provenance_entries_count == required_upstream_count` and `all_upstream_verified == True` (allowing `provenance_entries_count == 0` **only** when `required_upstream_count == 0` for direct single-stage drafts).
