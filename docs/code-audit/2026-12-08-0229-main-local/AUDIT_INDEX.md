# AUDIT INDEX — Qwen Collective (local `main`)

> Run `2026-12-08-0229-main-local` · Repo `qwen_cluster_interface` · Branch audited: **`main` (local checkout)** — no branch named `working-` exists in this repository; the user chose the local version · Commit `05ad9883b4ba3008405515fb2c95a69af6fc15b4`

**Status:** PARTIAL audit complete · **Batch 1 Repairs Complete & Verified on `repair/audit-2026-12-08`** (`7/35` findings resolved, `28` open; `5/29` tasks completed + `1` partial) · See [REPAIR_STATUS.md](REPAIR_STATUS.md)

> Prior audit material exists in `docs/verified-work/` (IDs `AUD-01..AUD-12`). This audit uses four-digit IDs (`AUD-0001..`) and does not replace it.

## Start here

- **Live repair checkpoint:** [REPAIR_STATUS.md](REPAIR_STATUS.md) (Batch 1 completed & verified across the full 1,522-record suite; next up: Batch 2 `RT-A3`, `RT-B2`, `RT-A1`, `RT-A2`).
- Original recommended first repair batch: **RT-F1** (make the suite collect — *collection fixed*) → **RT-A2, RT-A4, RT-B1, RT-B3, RT-D5, RT-E3** (quick wins — *RT-A4, RT-B1, RT-B3, RT-D5, RT-E3 done; RT-A2 pending*) → **RT-A1** (SSH host keys — *pending*). Then see `09_PRIORITIZED_REPAIR_PLAN.md`.

## Documents

| File | Contents |
|---|---|
| [01_EXECUTIVE_SUMMARY.md](01_EXECUTIVE_SUMMARY.md) | Plain-language overview, Top 10 actions |
| [02_REPOSITORY_ARCHITECTURE.md](02_REPOSITORY_ARCHITECTURE.md) | Stack, directories, entry points, diagrams |
| [03_COMPLETE_FINDINGS.md](03_COMPLETE_FINDINGS.md) | All findings with evidence; reviewed false positives; decisions |
| [04_DEAD_CODE_AND_REDUNDANCY.md](04_DEAD_CODE_AND_REDUNDANCY.md) | Removal candidates in three confidence buckets |
| [05_FEATURE_INTEGRITY_REPORT.md](05_FEATURE_INTEGRITY_REPORT.md) | Feature × status table |
| [06_SECURITY_AND_RELIABILITY.md](06_SECURITY_AND_RELIABILITY.md) | Security/reliability review |
| [07_BUILD_TEST_AND_DEPENDENCY_REPORT.md](07_BUILD_TEST_AND_DEPENDENCY_REPORT.md) | Commands run, results, coverage, deps |
| [08_TECHNICAL_DEBT_REGISTER.md](08_TECHNICAL_DEBT_REGISTER.md) | Sortable debt table |
| [09_PRIORITIZED_REPAIR_PLAN.md](09_PRIORITIZED_REPAIR_PLAN.md) | Phased, agent-ready repair tasks |
| [10_AGENT_HANDOFF.md](10_AGENT_HANDOFF.md) | Instructions for the implementing agent |
| [11_AUDIT_COVERAGE_AND_LIMITATIONS.md](11_AUDIT_COVERAGE_AND_LIMITATIONS.md) | What was and wasn't covered |
| [AUDIT_PROGRESS.md](AUDIT_PROGRESS.md) | Resumable ledger |
| [REPAIR_STATUS.md](REPAIR_STATUS.md) | **Completed repairs, full-suite before/after verification, and remaining repair roadmap** |
| [findings.json](findings.json) / [repair_tasks.json](repair_tasks.json) | Machine-readable (live status updated after Batch 1) |
| `raw/` | Tool outputs, scanners, repro scripts and their outputs |

## Highest-priority issues

- [AUD-0002](03_COMPLETE_FINDINGS.md#aud-0002) **HIGH** — Sandbox SSH client trusts any host key (AutoAddPolicy) and never persists/pins it
- [AUD-0030](03_COMPLETE_FINDINGS.md#aud-0030) **HIGH** — No green test baseline: 68 tests fail deterministically at both `f82f51b` (pre-Increment 24) and HEAD
- [AUD-0031](03_COMPLETE_FINDINGS.md#aud-0031) **HIGH** — Orchestrator happy-path tests blocked by `native_output_provenance` rejection of simulated worker output
- [AUD-0003](03_COMPLETE_FINDINGS.md#aud-0003) **MEDIUM** — Default `pytest tests` run aborts at collection: two modules require undeclared `torch`
- [AUD-0016](03_COMPLETE_FINDINGS.md#aud-0016) **MEDIUM** — File ingestion silently truncates large inputs (rows >2,500, sheets >40, sections >250) without any user-visible flag
- [AUD-0037](03_COMPLETE_FINDINGS.md#aud-0037) **MEDIUM** — Installed environment has 58 known dependency advisories, including 10 in `pypdf` 6.21.1 which parses user-uploaded PDFs
- [AUD-0038](03_COMPLETE_FINDINGS.md#aud-0038) **MEDIUM** — Unescaped `innerHTML` sinks in chat context preview and observatory tables (DOM XSS if any rendered string is attacker-influenced)
- [AUD-0001](03_COMPLETE_FINDINGS.md#aud-0001) **MEDIUM** — Undefined `Path` raises NameError when a metric evidence reference is a filesystem path
- [AUD-0004](03_COMPLETE_FINDINGS.md#aud-0004) **MEDIUM** — No CI pipeline, no lockfile, no pyproject, and all dependencies unpinned (`>=`)
- [AUD-0017](03_COMPLETE_FINDINGS.md#aud-0017) **MEDIUM** — `.xlsx` date cells are returned as raw Excel serial numbers (e.g. 45292 instead of 2024-01-01)

## Summary statistics

- Tests: 1,503 run → 1,421 passed / 72 failed / 10 skipped (68 deterministic, pre-existing at `f82f51b`); statement coverage 77%.
- Ruff F/E9: 256 (0 syntax errors); bandit HIGH 3 / MED 41 / LOW 190; installed-package advisories: 58 in 5 packages.
