# 13 — Remediation Agent Handoff Guide

## 1. Branch & Git State Orientation

- **Repository Root**: `c:\Users\Matt C\.gemini\antigravity-ide\scratch\qwen-collective`
- **Branches**:
  - `main` / tag `pre-repair-2026-12-08` (`05ad988`): Pre-repair baseline.
  - `repair/audit-2026-12-08` (`22e7f8f`): Prior audit Batch-1 repairs (`7` findings resolved, verified by full pytest suite).
  - `feat/codebase-intelligence` (`33e96f7`): Persistent Codebase Intelligence System (CIS) branched from `22e7f8f`.
  - **`audit/cis-deep-2026-12-08`** *(current branch)*: Contains the full CIS-driven deep code audit (`docs/code-audit/intelligence-driven-2026-12-08-0442/`) and updated CIS `audit_coverage` + `audit_findings` ledgers, with **zero production code modifications**.

## 2. Recommended Execution Order for Remediation

When the user authorizes code repairs, create a new repair branch from `audit/cis-deep-2026-12-08` (e.g., `repair/cis-audit-2026-12-08`) and execute in small, test-verified batches:

1. **Wave 1 — P0 Security, Data-Corruption & Crash Blockers (Fastest Risk Reduction)**:
   - `CIS-RT-A1` (`CIS-AUD-0001`): Strip `os.path.expandvars` & add `validate_probe_target` in `hardware_probe.py` / `routes/machines.py`.
   - `CIS-RT-A5` (`CIS-AUD-0005`, `0024`): Unlink stale `-wal`/`-shm` before copying restored DB in `backup.py`, enforce `role == 'admin'`, and fix offline CLI restore.
   - `CIS-RT-B1` (`CIS-AUD-0008`): Add port `8091` to `ALLOWED_LOCALHOST_PORTS` and harden `cancel_gpu_worker_request`.
   - `CIS-RT-B2` (`CIS-AUD-0022`): Fix the 4 deterministic cross-module signature/tuple-unpack crashes (`working_memory.py`, `protected_repo_verifier.py`, `work_mode.py`).
   - `CIS-RT-A2` + `CIS-RT-A4` (`CIS-AUD-0002`, `0004`, `0011`, `0014`, `0016`, `0029`): Centralize API auth in `app/auth.py`, strip worker Bearer tokens from all 61 human/control routes, enforce SSR deliverables auth/revocation checks, fix `research/index.html` stored XSS, confine `knowledge.py` `category`, and default unscoped `knowledge_store` queries to `scope='collective'`.
   - `CIS-RT-A3` (`CIS-AUD-0003`, `0006`): Gate local `pytest`/`unittest`/`doctest` at Tier 2+ in `compositional_dag.py` and unify workspace confinement blocking `<repo>` and `<repo>/app`.
2. **Wave 2 — P0/P1 Worker Protocol, Leases, FTS/Ingestion & UI Contracts**:
   - `CIS-RT-D1` + `CIS-RT-C2` (`CIS-AUD-0017`, `0018`, `0037`): Atomic CAS task leasing, `attempt_count` increment, paused-project exclusion, and `VPSWorkerAgent` 409 buffer advance + 403 token preservation.
   - `CIS-RT-B3` + `CIS-RT-C4` (`CIS-AUD-0028`, `0030`, `0036`): Sanitize `artifacts_fts` queries, fix RTF surrogates & streaming ZIP limits, and fix all 5 broken UI template/route contracts.
3. **Wave 3 — P1/P2 SSRF, Research Pipeline, Concurrency, Connection Hygiene & Regression Suite**:
   - `CIS-RT-A6`, `CIS-RT-B4`, `CIS-RT-B5`, `CIS-RT-C1`, `CIS-RT-C3`, `CIS-RT-D2`, `CIS-RT-D3`, `CIS-RT-E1` (**watch the `AUD-0010` `record_contradiction` warning: keep line 807, delete line 896!**), `CIS-RT-C5`, `CIS-RT-C6`, `CIS-RT-F1`, and `CIS-RT-G1`.

## 3. Essential CIS Commands During Repair

Before editing any symbol, route, or table, query CIS rather than grepping blindly:
```powershell
.\.venv\Scripts\python.exe -m tools.codebase_intelligence.query_index impact <file_or_symbol>
.\.venv\Scripts\python.exe -m tools.codebase_intelligence.query_index callers <symbol_name>
.\.venv\Scripts\python.exe -m tools.codebase_intelligence.query_index route <path_substring>
```
After each repair commit, incrementally refresh and validate CIS (changed files will automatically flip `is_stale = 1` until re-verified):
```powershell
.\.venv\Scripts\python.exe -m tools.codebase_intelligence.update_index
.\.venv\Scripts\python.exe -m tools.codebase_intelligence.export_docs
.\.venv\Scripts\python.exe -m tools.codebase_intelligence.validate_index
```
