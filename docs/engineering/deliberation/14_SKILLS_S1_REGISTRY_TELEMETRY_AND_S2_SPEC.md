# 14 — Increment `S1` Shadow Skills Registry, Evidence Qualification, Telemetry & `S2` Implementation Specification

> Branch: `feature/collective-skills-s1` (branched from Phase 10.1 `a1b50b447a407fcc4c2c4608bdc73c9c0dd4d0a9`, isolated from Draft PR #4) · Default Runtime Mode: `skills_mode="off"` (`ALLOWED_S1_SKILL_MODES = ("off", "shadow")`) · Active Prompt Injection: **Disabled**

---

## 1. Bounded Read-Only Skills & Capability Architecture

### 1.1 Module & Data Layout
- `app/services/orchestration/skills/manifest.json` (`qc.skills_manifest.v1`, `manifest_version: "1.0.0"`): Authoritative versioned registry of first-party skill cards. All six original `v0.1.0` cards (`trace-defect`, `repair-with-test`, `review-interface`, `test-interaction`, `compare-constraints`, `challenge-claims`) are marked `"immutable_baseline": true` with `.gitattributes` `eol=lf` byte-hash enforcement. Subsequent card edits MUST register as new semantic versions (`0.2.0`, etc.) under versioned paths (`cards/<id>/<version>/SKILL.md`) without mutating `0.1.0`.
- `app/services/orchestration/skills/capabilities.json` (`qc.skill_capabilities.v1`): Reusable 13-capability dictionary (`systematic_debugging`, `failure_reproduction`, `root_cause_analysis`, `patch_generation`, `design_critique`, `accessibility_review`, `interaction_testing`, `constraint_evaluation`, `evidence_evaluation`, `contradiction_detection`, `source_grounding`, `mathematical_verification`, `alternative_strategy_generation`) decoupling general reasoning capabilities from single-domain verifiers while retaining deterministic verifier+stage bindings in `S1`.
- `app/services/orchestration/skill_evidence.py`: Strict prerequisite qualification engine (`EvidenceQualification`).
- `app/services/orchestration/skill_registry.py`: Read-only `SkillRegistry`, prototype-compatible `select_prototype_card`, deterministic `resolve_step_skill_target`, and `evaluate_shadow_skill_selection`.
- `app/services/orchestration/ruff_check_adapter.py`: Production-inactive (`PRODUCTION_ACTIVE = False`) check-only AST & diff-aware `Ruff` diagnostic comparator prepared for `S2`.
- `app/services/orchestration/skills_eval_harness.py`: `C0`–`C4` benchmark definitions, 30-task held-out catalog, and 9-dimension `off` vs `shadow` execution parity verifier.

### 1.2 Zero-Authority Enforcement
1. Every entry in `manifest.json` must declare `"authority": []`; non-empty authority lists raise `ValueError` at registry load.
2. `SKILL.md` frontmatter declaring `allowed-tools` or triggering `inspect_untrusted_source_for_directive_injection` is rejected.
3. `action_validation.FORBIDDEN_PROPOSAL_AUTHORITY_KEYS` explicitly blocks `"override_skill_id"`, `"grant_skill_authority"`, and `"skill_authority"` on model/caller action proposals.
4. `tools/codebase_intelligence/validate_index.py` Check #10 (`skills_registry_integrity_and_zero_authority`) continuously verifies all cards during CIS validation.

---

## 2. Evidence Prerequisite Qualification Specification (`skill_evidence.py`)

Every prerequisite declared in `manifest.json` (`requires` + `evidence_prerequisites`) is qualified into an `EvidenceQualification` record with `satisfied`, `observed_state`, `required_state`, `origin` (`observation` | `artifact` | `receipt` | `proposal` | `ledger` | `domain_input` | `none`), `source_ref`, `confidence`, and `freshness` (`current` | `stale` | `missing`).

### 2.1 Defect-Repair 6-State Lifecycle
| Lifecycle State | Required Backing Evidence | Satisfies | Explicitly Does **NOT** Satisfy |
|---|---|---|---|
| `failure_observed` | Symptom report or unverified error note | — | `failure`, `failing_test`, `diagnosis` |
| `failure_reproduced` | Bounded test-runner observation/artifact/receipt with `tests_run > 0` and `failures > 0` at current workspace revision | `failure`, `failing_test` | **`diagnosis`** (*reproduced failure never implies supported root cause*) |
| `suspected_cause` | Unverified hypothesis lacking `cited_symbol` + `supporting_observation_ref` | — | **`diagnosis`** |
| `diagnosis_supported` | Epistemic record / diagnostic artifact / receipt citing concrete `cited_symbol` + `supporting_observation_ref` at current `requirement_revision` & `workspace_config` revision | `diagnosis` | `repair_independently_verified` |
| `repair_proposed` | Candidate patch (`model_proposal` with `code_sha256`), unverified | — | Acceptance / completion |
| `repair_independently_verified` | Valid HMAC controller receipt (`verifier:protected_repo_bugfix_v1`) | Task verification | — |

### 2.2 Domain-General Freshness & Anti-Inference Rules
- **Staleness Rejection**: Any evidence record whose `bound_requirement_revision` or `input_revision` / `input_digest` lags active project revisions (or whose status is `superseded`, `withdrawn`, or `invalidated`) is rejected with `freshness="stale"`.
- **`rendered_view`**: Raw `html_content` string is classified as `static_source_only` (`satisfied=False`); `rendered_view_observed` requires an actual viewport observation (`viewport` metadata).
- **`as_of_date`**: Requires an explicit ISO-8601 date passing `parse_chronological_evidence_date`; implicit wall-clock dates are rejected.
- **`claims`**: Raw `research_queries` strings are classified as `queries_only` (`satisfied=False`); `claims_extracted` requires actual extracted/candidate claim records.

---

## 3. Shadow-Routing Telemetry Schema & Learning Isolation

### 3.1 Per-Step Evaluation Schema (`qc.skill_shadow_evaluation.v1`)
```json
{
  "schema": "qc.skill_shadow_evaluation.v1",
  "mode": "shadow",
  "task_key": "t3_synthesize_recommendation",
  "verifier_id": "verifier:grounded_recommendation_memo_v1",
  "resolved_domain": "supplier_option_evaluation",
  "resolved_stage": "compare",
  "applicable_capabilities": [
    "constraint_evaluation",
    "mathematical_verification",
    "evidence_evaluation",
    "alternative_strategy_generation"
  ],
  "decision": "shadow_selected",
  "prompt_injected": false,
  "selected_skill": {
    "id": "compare-constraints",
    "version": "0.1.0",
    "sha256": "9a99100933d407fb9f3af75e9580bacafc86b30ec568bb038c388ce7b387e302",
    "primary_capability": "constraint_evaluation",
    "capabilities": ["constraint_evaluation", "mathematical_verification", "evidence_evaluation", "alternative_strategy_generation"],
    "license": "LicenseRef-QwenCollective-FirstParty",
    "source_attribution": {"origin": "first_party_original", "authors": ["Qwen Collective Engineering"], "upstream_copied_bytes": 0},
    "expected_check": "independent decimal totals and eligibility check",
    "authority": []
  },
  "selection_rationale": "Hypothetically selected 'compare-constraints@0.1.0'...",
  "rejected_alternatives": [
    {"id": "trace-defect", "version": "0.1.0", "reason_code": "verifier_mismatch", "detail": "..."}
  ],
  "evidence_qualifications": {
    "quotes": {"satisfied": true, "observed_state": "quotes_observed", "required_state": "quotes_observed", "origin": "domain_input", "source_ref": "domain_input:raw_quotes:rev1", "confidence": "confirmed", "freshness": "current", "detail": "..."}
  },
  "missing_evidence": [],
  "context_cost": {
    "estimated_body_chars": 379,
    "estimated_wrapper_chars": 120,
    "estimated_total_chars": 499,
    "estimated_tokens": 95,
    "remaining_context_chars": 2650,
    "max_card_body_chars": 1200,
    "within_budget": true
  },
  "ambiguity": {"ambiguous": false, "competing_skill_ids": [], "reason": ""},
  "registry_snapshot": {"manifest_version": "1.0.0", "manifest_sha256": "...", "active_revocations": []}
}
```

### 3.2 Strict Learning Isolation Contract
`procedure_learning.compute_completion_identity` (`qc.procedure_completion_identity.v2`) remains **100% independent** of `SkillRegistry` versions, manifest SHA-256 digests, shadow evaluations, and skill revocations. Consequently:
- Toggling `skills_mode` between `"off"` and `"shadow"`, bumping a card from `0.1.0` to `0.2.0`, revoking a card via `QC_REVOKED_SKILLS`, or refreshing `manifest.json` on completed work **never** alters `cid:<sha256>`, never emits duplicate `procedure_outcome_registry` rows, and never resurrects revoked procedures.
- In `S2+`, when active skill guidance is opted in, `applied_skill_id` and `applied_skill_sha256` will be recorded purely inside `attribution_json` (observational metadata), never inside `compute_completion_identity`.

---

## 4. Expanded `C0`–`C4` Benchmark Architecture

Defined in `app/services/orchestration/skills_eval_harness.py` (`BENCHMARK_CONDITIONS` + `build_held_out_30_task_catalog()`):

| Arm | Deterministic Check Tools | Specialist Skill Card | Qualified Procedural Experience | Isolation Rule |
|---|---|---|---|---|
| **`C0`** | Off (baseline app) | Off | Off | Fresh temp SQLite DB per run; `enable_procedure_learning=False` |
| **`C1`** | **On** (`Ruff` in `S2`; Playwright+`axe` in `S3`) | Off | Off | Measures tool-only contribution independently of prompt cards |
| **`C2`** | **On** | **On** (single matched card) | Off | Measures additive gain of card + tool (`C2 - C1`) |
| **`C3`** | Off | **On** (single matched card) | Off | Measures standalone prompt-method effect (`C3 - C0`) without new tools |
| **`C4`** | **On** | **On** | **On** (seeded verified procedures in isolated temp DB) | Tests interaction between static method cards and learned procedural memory without polluting live DB |

---

## 5. `S2` Implementation Specification (Prepared, Inactive in `S1`)

1. **Pinned `Ruff 0.17.7` Activation Gate**:
   - Install verified wheel `ruff-0.17.7-py3-none-win_amd64.whl` (`sha256: ce9915aa189ff1155a9c63b3fd65127735e7b1c7029cea164fed28e26088df3a`) in an isolated `S2` branch `.venv` (never on the running service without promotion sign-off).
   - Flip `QC_ENABLE_RUFF_CHECK=1` opt-in gate in `apply_and_verify_repository_patch`, delegating baseline-vs-candidate comparison to `ruff_check_adapter.compare_ruff_diagnostics_diff_aware`:
     - Uses `build_diff_line_mapping` (`difflib.SequenceMatcher`), `build_ast_line_scope_index` (`Class.method` AST scopes), `normalize_diagnostic_message`, and `extract_normalized_source_expression` across a 3-pass matcher (`exact/diff-mapped line` -> `same-scope expression/statement` -> `cross-scope relocated statement`) so pre-existing warnings shifted by edits are **never** misclassified as new defects.
     - Fails closed on newly introduced diagnostics (`newly_introduced_count > 0`), fatal syntax/undefined-name errors (`E9*`, `F821`, `invalid-syntax`), or `partial_results=True`, while degrading gracefully (`accepted=True`, non-blocking telemetry) on `unsupported_file_type` or `tool_unavailable` when `ruff` is disabled.
2. **Opt-In Coding Skill Trial (`repair-with-test` + Pre-Patch `trace-defect`)**:
   - Add `"active_coding_opt_in"` mode behind explicit caller/env opt-in (`default="off"` preserved).
   - Add an optional bounded pre-patch diagnostic inference sub-step on `t2` (`trace-defect` `v0.1.0` -> produces structured `diagnosis_supported` epistemic item citing `symbol` + `observation_ref`), which then qualifies `repair-with-test` (`v0.1.1` refined so boundary-case thinking does not append `def test_*` functions inside production `target_file` modules).
   - Enforce `context_manager.build_inference_prompt` budget-first assembly: `Mandatory Constraints` and `<evidence_data>` are formatted first; if `<advisory_method>` exceeds remaining `budget_chars`, drop the card (`decision="dropped_budget"`) and log `prompt_sha256`.
   - Execute `3` counterbalanced repeats (`C0`, `C1`, `C2`, `C3`, `C4`) across `CODE-01..10` on `qwen2.5:3b` (`GTX 1650 SUPER`) before recommending any default change.
