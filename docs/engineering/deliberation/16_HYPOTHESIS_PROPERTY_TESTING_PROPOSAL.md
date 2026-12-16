# 16 — Workstream D: Elevated `Hypothesis` Property-Based Invariant Testing Evaluation Proposal

> Candidate ID: `hypothesis` (`hypothesis==6.176.0`) · Upstream Commit: `e508a0145c41f70edde07c84331c937054ece40a` · Artifact: `hypothesis-6.176.0-cp312-cp312-win_amd64.whl` (`sha256: 69948642177ceb69892ac19d4868219cdbace366e7fba6c6b8229f0612bdf341`) · License: `MPL-2.0` · Live Service Status: **`disabled` (NOT installed in live service)**

---

## 1. Executive Rationale for Priority Elevation

Across Phases `8`–`10.1` and Increments `S1`–`S1.1`, the highest-severity defects uncovered by independent review shared a structural signature: **example-based unit tests passed on 2–4 representative inputs while subtle boundary invariants failed under adversarial combinations** (for example: `550.00` substring-matching `1550.00`, `SUP-A` prefix-matching `SUP-AB`, `"dispatch"` matching `"patch"`, impossible calendar dates like `2026-02-29`, word-currency negations, unrelated domain inputs regenerating revoked `completion_identity` hashes, and dangling/stale `supporting_observation_ref` ordering).

`Hypothesis 6.176.0` directly targets this failure class with **zero GPU/VRAM footprint** (`0 MiB` VRAM on the `4,096 MiB` `GTX 1650 SUPER`), a **single pure-Python transitive dependency** (`sortedcontainers<3.0.0,>=2.1.0`), and **automatic counterexample shrinking** that reduces failing multi-step state transitions to minimal reproducible cases.

Accordingly, we elevate `Hypothesis` from a deferred `S4` candidate to a **Priority Offline CI & Verifier-Harness Evaluation Candidate** (immediately after `S1.1` review, alongside `S2` check-only `Ruff`), subject to strict live-service isolation.

---

## 2. Licensing, Execution Profile & Live-Service Isolation

1. **Unmodified `MPL-2.0` File-Level Compliance**: `Hypothesis` is imported solely as an unmodified wheel inside isolated test/CI virtual environments; zero `Hypothesis` source files are copied, modified, or bundled into first-party modules.
2. **Deterministic, Stateless Execution Profile**:
   ```python
   from hypothesis import settings, HealthCheck

   QC_CI_PROFILE = settings(
       max_examples=50,
       deadline=250,
       database=None,          # Zero .hypothesis/ filesystem persistence
       derandomize=True,       # 100% reproducible SHA-seeded example generation in CI
       suppress_health_check=[HealthCheck.too_slow],
   )
   ```
   At `max_examples=50` with `derandomize=True`, pure-function invariants execute in **`40–280 ms` CPU** (`0 MiB` VRAM) and SQLite state-machine invariants execute in **`0.6–1.8 s`** using `:memory:` or temp-dir fixtures.
3. **Zero Live-Host Installation**: `Hypothesis` MUST NOT be installed into `c:\Users\Matt C\.gemini\antigravity-ide\scratch\qwen-collective\.venv` or imported by `app/` runtime modules. All property suites live under `tests/property/` and execute in an isolated CI/evaluation `.venv` (`pytest -m property`).

---

## 3. Ten Concrete Property-Based Invariant Specifications

| # | Target Subsystem | Module & Symbol(s) | Strategy Generator (`st.*`) | Falsifiable Invariant & Shrinking Target |
|---|---|---|---|---|
| **1** | **Date eligibility** | `evidence_context.parse_chronological_evidence_date`, `tool_catalogue.resolve_quote_revisions` | Valid `st.dates()` formatted with arbitrary ISO prefixes/whitespace + adversarial invalid calendar tuples `(year, month, day in 29..32)`, non-leap `02-29`, timezone suffixes, and `effective_date > as_of_date` | Valid dates round-trip to canonical `YYYY-MM-DD`; impossible calendar dates **always** raise `ValueError`; records with `effective_date > as_of_date` or `as_of_date_explicit=False` are **never** admitted as eligible dated evidence. |
| **2** | **Monetary comparisons** | `verifiers._verify_grounded_recommendation_memo`, `financial_ledger.decimal_calculate_and_reconcile` | `st.decimals(min_value=0, max_value=100000, places=2)` rendered as `$X,XXX.XX`, `XXXX.XX`, digit substrings (`1` + `X`), `.99` perturbations, word-currency (`"five hundred fifty dollars"`), and negated clauses | Exact `Decimal` total `T` passes iff an affirmative non-negated claim equals `T` (`±$0.00`); `T + 1000`, `T + 0.01`, or `"not $" + str(T)` **never** pass; ledger allocations satisfy `sum(allocations) == sum(funded_costs)` with zero float drift. |
| **3** | **Identifier matching** | `verifiers._verify_grounded_recommendation_memo`, `domain_resolution.resolve_project_domains` | Base IDs `SUP-[A-Z0-9]+` paired with superstrings (`SUP-AB`, `SUP-A1`, `PRE-SUP-A`), case permutations, and English words containing domain substrings (`dispatch`/`patch`, `table`/`dataset`) | Affirmative winner check for `ID` **never** matches `ID + suffix` or `prefix + ID`, and **never** matches when `ID` appears solely inside a contrastive/rejected clause (`"whereas ID costs..."`, `"do not select ID"`). |
| **4** | **Receipt freshness** | `working_memory.verify_trusted_receipt`, `completion_policy._evaluate_contract_receipt_obligation` | Random mutations across `(project_id, task_key, requirement_revision, contract_revision, artifact_sha256, hmac_signature)` | Any delta (`+1` revision, swapped `task_key`, `1`-bit flip in on-disk `artifact_bytes`, or synthetic `'hmac_ok'` signature) transitions `_evaluate_contract_receipt_obligation` from `None` to a non-empty obligation error `100%` of the time. |
| **5** | **Evidence replacement** | `evidence_context.record_project_domain_inputs`, `working_memory.invalidate_dependent_work_on_change` | `RuleBasedStateMachine` submitting sequences of identical vs mutated `quotes_data`, `as_of_date`, `financial_ledger`, and `workspace_path` revisions | Byte-identical re-submissions are idempotent (`input_revisions[k]` unchanged); mutated payloads strictly increment `input_revisions[k]`, invalidate dependent contracts/receipts, and **preserve** verified contracts on independent domains. |
| **6** | **Learning idempotency** | `procedure_learning.compute_completion_identity`, `record_procedure_outcome` | Arbitrary permutations of unrelated domain-input kinds, replays of completed projects, `SkillRegistry` manifest version bumps, and `QC_REVOKED_SKILLS` changes | `compute_completion_identity` is invariant under unrelated domain-input mutations and skill-registry changes; replaying a completed project `N >= 2` times yields `COUNT(*) == 1` row in `procedure_outcome_registry`. |
| **7** | **Skill qualification** | `skill_evidence.qualify_skill_prerequisites`, `resolve_supporting_observation` | Permuted lists of `project_epistemic_items` mixing stale, superseded, cross-project, cross-task, `model_proposal`, and valid `deterministic_tool` records | Permuting insertion order of stale/rejected vs current valid evidence **never** masks a current valid record (`_select_best_candidate` order-independence on distinct ranks), and `model_proposal` records **never** achieve `diagnosis_supported` under any `verification_status`. |
| **8** | **Revocation** | `procedure_learning.revoke_procedure_outcome`, `SkillRegistry.with_revocations` | Stateful sequences of `record -> revoke -> replay -> query_verified_procedures` and versioned skill manifests `(0.1.0, 0.2.0)` under version-scoped vs ID-scoped revocations | Once revoked (without explicit `reinstate_procedure_outcome`), `revoked == 1` persists across all subsequent completed-project replays and `query_verified_procedures` returns `0` revoked rows; revoking `id@0.2.0` falls back to `0.1.0` while revoking `id` abstains across all versions. |
| **9** | **Replanning** | `task_selection.propose_validated_dynamic_contracts`, `validate_and_apply_mid_project_replan` | Generated JSON contract graphs (`0..10` nodes, random edges including cycles, unregistered tools/verifiers, `FORBIDDEN_PROPOSAL_AUTHORITY_KEYS`, and pre-verified upstream nodes) | Cyclic graphs, unknown tools/verifiers, `>8` nodes, and forbidden authority keys are rejected `100%` of the time; valid mid-project replans **never** overwrite or delete already-`verified` upstream contracts. |
| **10** | **Composite completion** | `completion_policy.decide_deliberate_outcome`, `working_memory.verify_project_task_integration` | Multi-domain contract subsets `(D_1, ..., D_k)` with arbitrary combinations of `verified`, `pending`, `blocked`, `stale`, missing receipts, and uncovered active requirements | `establishes_protected_acceptance is True` **if and only if** `100%` of active requirement obligations and component-domain verifiers hold valid cryptographic receipts at `current_requirement_revision`; any incomplete or unverified branch forces `establishes_protected_acceptance is False`. |

---

## 4. Phased Evaluation & Acceptance Gate

1. **Stage H1 (Offline CI Harness Trial — Zero Runtime Change)**:
   - Install `hypothesis-6.176.0-cp312-cp312-win_amd64.whl` (`sha256: 69948642...`) + `sortedcontainers` in an isolated test-only `.venv` (never in the live `QwenCollective` service).
   - Implement `tests/property/test_deliberation_invariants_property.py` covering all 10 specifications above under `QC_CI_PROFILE` (`max_examples=50`, `derandomize=True`, `database=None`).
2. **Measurable Acceptance Criteria**:
   - **Seeded-Mutation Detection Rate**: Must detect `10/10` seeded historical regression mutations (one per invariant area) with automatic shrinking to a minimal counterexample in `< 2.0 s` per failing property.
   - **Suite Overhead**: Total 10-property CI runtime `<= 8.0 s` CPU and `0 MiB` VRAM.
   - **Zero Flakiness**: `3` consecutive runs with `derandomize=True` produce identical example counts and `0` nondeterministic failures.
