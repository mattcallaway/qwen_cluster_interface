# Deliberation Engine Architecture, Audit & Refactor Initiative

> Baseline Commit: `9f3baa4a76f686bbe385f51f97c80196f967475b` (`main`) · Active Engineering Branch: `refactor/deliberation-engine-2026-12-14`

This directory contains the authoritative engineering specification, baseline measurements, unified issue register, lifecycle architecture map, verification contracts, adaptive-intelligence audit, characterization/regression matrix, performance telemetry, and implementation log for the Qwen Collective deliberation and orchestration refactor.

## Document Index

1. [01_BASELINE_ASSESSMENT.md](01_BASELINE_ASSESSMENT.md) — Reconciled repository/live-cluster baseline, AST complexity measurements of `deliberate_loop.py`, and independent classification of all supplied findings (`Qwen_Antigravity_Audit.md`, `Qwen_Loop_Review.md`, `Qwen_Loop_Package.zip`).
2. [02_UNIFIED_ISSUE_REGISTER.md](02_UNIFIED_ISSUE_REGISTER.md) & [unified_issue_register.json](unified_issue_register.json) — Consolidated P0–P2 issue register (`DELIB-001` through `DELIB-014`) with exact source locations, reproduction evidence, root causes, acceptance criteria, and commit tracking.
3. [03_ARCHITECTURE_MAP.md](03_ARCHITECTURE_MAP.md) — End-to-end 27-stage deliberation lifecycle trace from HTTP/service intake through working-memory persistence, execution, checkpointing, procedure learning, steering, and crash recovery.
4. [04_FUNCTIONAL_PRESERVATION_MATRIX.md](04_FUNCTIONAL_PRESERVATION_MATRIX.md) — Public symbol inventory (`48` functions + `REGISTERED_CONTROLLER_VERIFIERS` `24`-key identity contract), HTTP/Work Mode/test consumers, and source-inspection invariants.
5. [05_REFACTOR_EXECUTION_PLAN.md](05_REFACTOR_EXECUTION_PLAN.md) — Phased, reversible implementation plan separating characterization tests, behavior-preserving cleanup, correctness repairs, modular decomposition, adaptive intelligence integration, and performance optimization.
6. [06_EVIDENCE_AND_STATE_MODEL.md](06_EVIDENCE_AND_STATE_MODEL.md) — Immutable input snapshot revisioning (`A -> B -> A`), selective dependency-closure invalidation, and unified project/run/task completion state machine.
7. [07_VERIFICATION_CONTRACTS.md](07_VERIFICATION_CONTRACTS.md) — Exact typed verification contracts for epistemic eligibility, research synthesis citations, supplier recommendation memos, financial ledgers, Work Mode deliverables, and protected repository suites.
8. [08_ADAPTIVE_INTELLIGENCE_ASSESSMENT.md](08_ADAPTIVE_INTELLIGENCE_ASSESSMENT.md) — Capability audit (7-tier operational classification), anti-overfitting audit, and design for verified procedure retrieval, model-assisted eligible-action ranking, and cross-domain composition.
9. [09_REGRESSION_TEST_MATRIX.md](09_REGRESSION_TEST_MATRIX.md) — Characterization & defect-regression test coverage matrix and pre/post behavioral diff accounting.
10. [10_PERFORMANCE_BASELINE.md](10_PERFORMANCE_BASELINE.md) — Measured SQLite connection/query frequency, context construction overhead, and post-refactor efficiency gains.
11. [11_IMPLEMENTATION_LOG.md](11_IMPLEMENTATION_LOG.md) — Chronological commit-by-commit record of changes, lines deduplicated vs relocated vs added, and red-to-green test results.
12. [12_FINAL_VALIDATION.md](12_FINAL_VALIDATION.md) — Full test suite, live worker/Ollama verification, CIS index validation, and remaining limitations.
