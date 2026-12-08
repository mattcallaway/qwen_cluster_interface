# 00 — Intelligence-Driven Deep Code Audit Index

- **Audit ID**: `intelligence-driven-2026-12-08-0442`
- **Repository**: `https://github.com/mattcallaway/qwen_cluster_interface.git` (`qwen-collective`)
- **Audit Branch**: `audit/cis-deep-2026-12-08` (branched from `feat/codebase-intelligence` @ `33e96f7a144a96edf5b4a5173935f16454c724d9`)
- **Primary Navigation Engine**: Codebase Intelligence System (`tools/codebase_intelligence/` & `docs/codebase-intelligence/`)
- **Total Net-New Findings**: **`40`** (`5` `CRITICAL`, `21` `HIGH`, `13` `MEDIUM`, `1` `LOW`/Reassessment)
- **Empirically Reproduced (`Behavior Verified — L5`)**: **`15/15` checks passed** in isolated harness (`raw/verify_cis_findings.py`)
- **Production Application Files Modified**: **`0`**

## Audit Report Suite

| Document | Purpose |
|---|---|
| [01_EXECUTIVE_SUMMARY.md](01_EXECUTIVE_SUMMARY.md) | High-level health assessment, top critical risks, root-cause themes, and before/after CIS coverage leap. |
| [02_INVESTIGATION_METHOD.md](02_INVESTIGATION_METHOD.md) | How CIS call graphs, route tables, FTS/SQL sites, and gap rankings drove Phases 0–17, plus verification level taxonomy (`L1..L5`). |
| [03_COMPLETE_FINDINGS.md](03_COMPLETE_FINDINGS.md) | Complete evidence-backed catalog of all `40` net-new findings (`CIS-AUD-0001` .. `CIS-AUD-0040`). |
| [04_SUBSYSTEM_REVIEWS.md](04_SUBSYSTEM_REVIEWS.md) | Deep architectural, logic, and contract assessment across all production subsystems. |
| [05_ROUTE_AUTHORIZATION_MATRIX.md](05_ROUTE_AUTHORIZATION_MATRIX.md) | Complete `285`-route authentication, authorization, worker-token scope, CSRF, and IDOR matrix across all 3 FastAPI apps. |
| [06_FEATURE_INTEGRITY_MATRIX.md](06_FEATURE_INTEGRITY_MATRIX.md) | End-to-end execution trace and truthfulness status across all `18` repository features (including `paged_kv` and `pipeline_parallel`). |
| [07_DATA_INTEGRITY_REPORT.md](07_DATA_INTEGRITY_REPORT.md) | Foreign-key mismatches, WAL backup/restore corruption, FTS5 injection/crash vectors, epistemic lifecycle, and CAS storage audit. |
| [08_CONCURRENCY_REPORT.md](08_CONCURRENCY_REPORT.md) | Worker lease races, GPU `RadixSlotRouter` slot stampedes, orchestrator/Work-Mode state races, `80+` SQLite handle leaks, and event-loop stalls. |
| [09_DEAD_CODE_AND_ARCHITECTURE.md](09_DEAD_CODE_AND_ARCHITECTURE.md) | Full classification of all `85` CIS `potentially_orphaned` symbols (`60` false positives vs `25` unwired prototypes), duplicate logic, and structural debt. |
| [10_TEST_AND_VERIFICATION_REPORT.md](10_TEST_AND_VERIFICATION_REPORT.md) | Phase 12 isolated reproduction results (`15/15`), root causes of baseline pytest failures, and why existing tests missed critical defects. |
| [11_PRIORITIZED_REPAIR_PLAN.md](11_PRIORITIZED_REPAIR_PLAN.md) | Actionable `24`-task remediation roadmap (`CIS-RT-A1` .. `CIS-RT-H1`) across Categories `A..H` with dependencies, quick wins, and design decisions. |
| [12_AUDIT_COVERAGE_AND_BLIND_SPOTS.md](12_AUDIT_COVERAGE_AND_BLIND_SPOTS.md) | Quantified before-vs-after CIS `audit_coverage` ledger (`27 -> 221` files, `0 -> 285` routes, `0 -> 18` features) and remaining runtime blind spots. |
| [13_AGENT_HANDOFF.md](13_AGENT_HANDOFF.md) | Exact step-by-step execution guide, CIS query commands, and safety invariants for the remediation engineering agent. |

## Machine-Readable Artifacts

- [findings.json](findings.json) — Structured schema for `CIS-AUD-0001` .. `CIS-AUD-0040`.
- [repair_tasks.json](repair_tasks.json) — Dependency-ordered repair tasks (`CIS-RT-A1` .. `CIS-RT-H1`).
- [investigation_queue.json](investigation_queue.json) & [INVESTIGATION_QUEUE.md](INVESTIGATION_QUEUE.md) — Completed `IQ-01..IQ-10` queue.
- [investigation_log.jsonl](investigation_log.jsonl) — Chronological Phase 0–16 forensic log.
- [AUDIT_PROGRESS.md](AUDIT_PROGRESS.md) — Phase completion tracker.
- [raw/verify_cis_findings.py](raw/verify_cis_findings.py) & [raw/verify_cis_findings_output.json](raw/verify_cis_findings_output.json) — Disposable isolated empirical reproduction harness and `15/15` pass transcript.
