# 06 — Evidence Revisioning & Unified State Model

## 1. Immutable Domain-Input Revisions (`evidence_context.py`)

Every domain input supplied at intake or during `advance` / `resume` / `steer` is persisted as an immutable `source_observation` snapshot in `project_epistemic_items` with structured `qualifiers_json`:

```json
{
  "domain_input_kind": "raw_quotes",
  "input_revision": 2,
  "canonical_sha256": "e3b0c442...",
  "effective_as_of_date": "2026-11-04",
  "raw_quotes": [...]
}
```

### Revision Rules
1. **Canonical Digest**: Computed via `SHA-256(json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str))`.
2. **Idempotent Retry Dedup**: If the incoming payload's `canonical_sha256` matches the **current active** (`verification_status NOT IN ('stale', 'superseded')`) snapshot for `(project_id, domain_input_kind)`, no new row is written and no contracts are invalidated.
3. **Ordered Revision Transition (`A -> B -> A` = Revisions `1 -> 2 -> 3`)**: If `canonical_sha256` differs from the current active snapshot:
   - Previous active snapshot(s) for `(project_id, domain_input_kind)` are updated to `verification_status = 'superseded'` with `stale_reason = "Superseded by <kind> revision <N>"` (and FTS synced).
   - A new row is inserted with `input_revision = max_prior_revision + 1` and `idempotency_key = f"domain_input:{project_id}:{kind}:rev{new_rev}:{digest[:16]}"`.
4. **Selective Producer & Dependency-Closure Invalidation**:
   - Each `domain_input_kind` maps to the contracts whose tools consume that input (e.g., `raw_quotes` -> `resolve_quote_revisions`, `compare_options_against_constraints`; `workspace_path`/`holdout_test_dir` -> `inspect_repository_workspace`, `apply_and_verify_repository_patch`; `financial_ledger` -> `decimal_calculate_and_reconcile`; `dataset_rows` -> `analyze_structured_dataset`; `research_queries` -> `search_and_retrieve_sources`; `web_app_bundle` -> `verify_web_application_behavior`).
   - Affected producer contracts and their transitive downstream `depends_on_task_keys` are marked `status = 'stale'` (or `'ready'` if previously `'blocked'` awaiting that missing input!), resetting `attempts_used = 0` and recording `bound_input_revisions` while **preserving** unrelated verified contracts and retaining prior receipts in checkpoint history.
5. **Pre-Publication Consistency Recheck**:
   - Each executed step records the `(requirement_revision, input_revisions_digest)` it consumed in `output_summary["evidence_binding"]`. Downstream synthesis steps (`t3_synthesize_recommendation`, `t3_publish_change_report`) verify upstream `output_summary["evidence_binding"]` matches the currently active `input_revisions_digest`; any mismatch forces upstream re-execution rather than mixing revision 2 totals with revision 1 quotes.
6. **Pinned Project Effective Date**:
   - `effective_as_of_date` is captured once per project on first input/execution (preserving caller-supplied dates and the `"2026-11-04"` default for deterministic replay) unless explicitly overridden by a new caller-supplied non-default `as_of_date` (which increments an `effective_as_of_date` revision and re-evaluates date-sensitive contracts).

---

## 2. Unified Completion & Acceptance State Machine (`completion_policy.py`)

| Condition | `final_cycle_phase` | `verification_scope` | `establishes_protected_acceptance` | `orchestration_runs.state` | `projects.status` |
|---|---|---|---|---|---|
| `dispatch_stopped == True` (parked / cancelling) | `"parked"` or `"cancelled"` (`status="dispatch_stopped"`) | `"stopped"` | `False` | Preserved (`PAUSED` / `CANCELLED`) | Preserved |
| Material requirement gaps or domain clarification needed | `"clarify"` | `"awaiting_clarification"` | `False` | `AWAITING_CLARIFICATION` | `draft` / `active` |
| Missing required domain input or failed validation/tool/verifier gate | `"blocked"` | `"blocked"` | `False` | `BLOCKED` | `active` |
| `>= 1` contract still `pending` / `ready` / `stale` (`max_steps` reached mid-DAG) | `"execute"` | `"partial_progress"` | **`False`** | `RUNNING` | `active` |
| All contracts `verified`, but `integration_check.integration_verified == False` | `"blocked"` | `"integration_failed"` | `False` | `BLOCKED` | `active` |
| All contracts `verified` + integrated, `repository_bugfix` without protected holdout | `"verify"` | `"public_diagnostics_passed"` | `False` | `RUNNING` | `active` |
| Explicit zero-match research inventory request (`allow_empty_inventory=True`) | `"completed"` | `"scoped_zero_match_inventory"` | `False` | `COMPLETED` | `completed` |
| All contracts `verified` under current requirement & input revisions + `integration_verified == True` | `"completed"` | `"verified_for_scope"` | `True` | `COMPLETED` | `completed` |
