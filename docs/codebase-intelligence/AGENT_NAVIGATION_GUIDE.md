# AGENT NAVIGATION GUIDE

> Indexed Commit `156cae5ac9ca` (`repair/cis-wave5-post-remediation-2026-12-08`) · Generated `2026-12-09T06:47:03.779772+00:00` · Authoritative data: `docs/codebase-intelligence/data/*.jsonl` & `index.sqlite`

> [!IMPORTANT]
> **Golden Rule:** CIS indexes tell you *where* code lives, *how* components connect, and *what* has or hasn't been reviewed. **Never claim code is correct or broken from index metadata alone — always read the target `file:start_line-end_line` source and verify behavior.**

## Playbook 1 — Before Reviewing or Modifying Any File

Run these 5 fast queries (<1s total) instead of grepping blindly:
```powershell
$Q = ".\.venv\Scripts\python.exe -m tools.codebase_intelligence.query_index"
# 1. Blast-radius: dependents, callers, routes, features, tests, co-changes, and prior findings
& .\.venv\Scripts\python.exe -m tools.codebase_intelligence.query_index impact app/services/orchestration/evaluator.py
# 2. Symbols & complexity inside the file
& .\.venv\Scripts\python.exe -m tools.codebase_intelligence.query_index symbol app.services.orchestration.evaluator
# 3. Historical commits & hidden co-change partners
& .\.venv\Scripts\python.exe -m tools.codebase_intelligence.query_index history app/services/orchestration/evaluator.py
& .\.venv\Scripts\python.exe -m tools.codebase_intelligence.query_index cochanges evaluator.py
```
Then read the actual source file with full context of its callers, routes, SQL tables, co-change partners, and open audit findings.

## Playbook 2 — Conducting a Route Authorization & CSRF Audit

1. List routes by auth mechanism or filter for incomplete/unauthenticated chains:
   ```powershell
   .\.venv\Scripts\python.exe -m tools.codebase_intelligence.query_index routes --authorization authenticated_principal
   .\.venv\Scripts\python.exe -m tools.codebase_intelligence.query_index routes --authorization unknown
   ```
2. Inspect a specific route's full service, SQL table, UI consumer, and test chain:
   ```powershell
   .\.venv\Scripts\python.exe -m tools.codebase_intelligence.query_index route /api/v1/work/sessions
   ```
3. Read the handler implementation (`file:line`), verify principal authorization (e.g., whether `node:<id>` worker tokens should be allowed or blocked by `_ensure_human_operator`), and record your L3 review.

## Playbook 3 — Conservative Dead-Code Analysis

1. Query candidates: `python -m tools.codebase_intelligence.query_index unused-candidates --subsystem research`
2. Check `references <symbol>`, `KNOWN_BLIND_SPOTS.md` (`unresolved_references`), `history <file>`, and framework conventions (`ActionRegistry`, Pydantic models, CLI scripts).
3. **Never delete code solely because static `callers` is empty** — verify `REGISTERED` dynamic dispatch tables and tests first.

## Playbook 4 — Recording Completed Deep-Audit Reviews & Refreshing CIS

After manually reviewing a file's logic at commit `<sha>`:
```powershell
.\.venv\Scripts\python.exe -m tools.codebase_intelligence.query_index record-review "file:app/services/backup.py" --level 3 --reviewer "deep-audit-agent" --commit "$(git rev-parse --short HEAD)" --evidence "Verified online sqlite3.backup locking, checksum validation, and restore atomicity."
```
After modifying any code or recording reviews, refresh JSONL + Markdown atlases:
```powershell
.\.venv\Scripts\python.exe -m tools.codebase_intelligence.update_index
.\.venv\Scripts\python.exe -m tools.codebase_intelligence.export_docs
```
