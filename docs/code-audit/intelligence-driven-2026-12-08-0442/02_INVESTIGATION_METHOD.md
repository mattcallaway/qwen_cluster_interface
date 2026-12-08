# 02 — Intelligence-Driven Investigation Method

## 1. How CIS Transformed This Audit

Instead of scanning files alphabetically or re-running linter wrappers, every phase of this investigation used `tools/codebase_intelligence/query_index.py` and `docs/codebase-intelligence/data/index.sqlite`:

1. **Gap-Prioritized Work Partitioning (`Phase 1`)**: Queried `audit-gaps --kind file --limit 250` (ranked by cyclomatic complexity, inbound dependents, SQL write count, network/subprocess side effects, concurrency primitives, and test gaps). The #1 unreviewed target in CIS (`app/services/inference.py`, score `125.0`) immediately yielded **`CIS-AUD-0008`**, **`CIS-AUD-0009`**, **`CIS-AUD-0027`**, and **`CIS-AUD-0033`**.
2. **100% Live-Reconciled Route Security Enumeration (`IQ-01`)**: Queried all `285` routes from CIS `routes` (already reconciled 1-to-1 against live FastAPI `APIRoute` objects across `app.main:app`, `qc_gpu_worker.daemon`, and `worker.vps_worker`, including the 6 loop-registered `router.add_api_route` endpoints in `app/routes/orchestration.py:406-407`) and traced every auth dependency, Bearer fallback, CSRF check, and DB ownership query.
3. **Cross-Boundary Call-Graph & SQL Site Tracing (`IQ-02..IQ-09`)**: Used CIS `callers`, `callees`, `table`, and `trace-feature` edges to compare caller keyword arguments and tuple unpacks against callee AST signatures (`CIS-AUD-0022`), SQLite `FOREIGN KEY` constraints (`CIS-AUD-0010`), `CREATE TABLE` column lists (`CIS-AUD-0026`), and FTS5 `MATCH` sites (`CIS-AUD-0016`, `CIS-AUD-0028`).
4. **Reachability & Dead-Code Verification (`IQ-10`)**: Audited all `85` symbols marked `potentially_orphaned` and all `test_only` classes in CIS `symbols` to separate static-analysis artifacts (`JS IIFEs`, Python `<locals>` closures) from genuinely unwired subsystems living inside `app/services/`.
5. **Isolated Empirical Verification (`Phase 12`)**: Built `raw/verify_cis_findings.py` pointing `QC_DATA_DIR` to an isolated `tempfile.TemporaryDirectory()` (cleaned automatically on exit) and using synthetic canary environment variables (`CIS_TEST_CANARY_SECRET`) so zero live secrets, files, or databases were touched.

## 2. Verification Level Taxonomy (`L1 .. L5`)

| Level | Label | Meaning in CIS & This Report |
|---|---|---|
| `L1` | **Source Indexed** | Deterministic AST/route/SQL/config extraction in CIS (`0` parse errors across `400` Python + `40` HTML/JS files). |
| `L2` | **Static Tool Scanned** | Automated static analysis (`ruff`, `bandit`, static route security extractor) without human/agent semantic verification. |
| `L3` | **Logic Reviewed** | Complete human/agent line-by-line reading of control flow, error paths, types, and security boundaries. |
| `L4` | **Execution Traced** | Cross-module end-to-end trace across callers, callees, templates, SQLite schema/triggers, and concurrency locks. |
| `L5` | **Behavior Verified** | Dynamically reproduced and confirmed via isolated execution in `raw/verify_cis_findings.py` (`15/15` checks passed). |
