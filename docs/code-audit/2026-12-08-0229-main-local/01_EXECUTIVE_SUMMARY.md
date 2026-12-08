# 01 — Executive Summary

> Run `2026-12-08-0229-main-local` · Repo `qwen_cluster_interface` · Branch audited: **`main` (local checkout)** — no branch named `working-` exists in this repository; the user chose the local version · Commit `05ad9883b4ba3008405515fb2c95a69af6fc15b4`

## What was audited

The Qwen Collective repository (local `main`, 907 tracked files; ~88k lines of first-party Python plus a 153-file test suite). Automated analysis covered all Python files; manual review concentrated on authentication, upload/ingestion, the orchestration core, the sandbox transport, and the test infrastructure. **This is a partial audit** (see 11).

## Overall health

The application **compiles cleanly, has strong security-oriented design and a large test suite (1,503 tests, 77% statement coverage), and its live configuration is production-hardened.** The main weaknesses are not in what the code attempts but in what verifies it: **68 tests fail deterministically (before and after the latest feature), leaving the orchestrator and evaluator without a trustworthy regression signal**, there is **no CI, no lock file**, and the installed dependency set carries **58 known advisories** (including `pypdf`, which now parses user uploads). A handful of concrete defects were confirmed and reproduced.

## Severity summary

| Severity | Count |
|---|---|
| CRITICAL | 0 |
| HIGH | 3 |
| MEDIUM | 12 |
| LOW | 18 |
| INFO | 2 |
| **Total** | **35** |

No CRITICAL findings were confirmed. Counts are of registered findings; three of the HIGH items concern test/verification health or a security configuration gap rather than crashes.

## Major risks

- **Verification gap (AUD-0030/0031/0032):** 68 standing failures hide regressions in orchestration, evaluation and deliverable gating. The orchestrator loop is enabled in production.
- **SSH host-key trust (AUD-0002):** the sandbox that signs mutation-gate receipts accepts any host key.
- **Dependencies (AUD-0037/0004):** 58 advisories across 5 installed packages; unpinned requirements; no CI.
- **Silent data degradation in the new file reader (AUD-0016/0017):** >2,500 rows are dropped without a flag (totals wrong), and `.xlsx` dates appear as serial numbers.
- **Unescaped HTML sinks (AUD-0038)** in the privileged operator UI.

## Broken or disabled features

- **Broken (confirmed):** metric observations/forecasts citing a file-path evidence reference raise `NameError` (AUD-0001).
- **Unverified/failing tests:** orchestrator happy path, evaluator decision matrix, Milestone 2/5 deliverable lifecycle, worker reliability reconciliation (AUD-0031–0034).
- **No accidentally disabled feature found.** Candidates for abandonment (REQUIRES PRODUCT DECISION): `worker/vps_worker.py`, pipeline-parallel/PyTorch paths.

## Most significant technical debt

God functions in the core (`advance_deliberate_project` 1,538 lines; `build_project_context_packet` CC 103), 183 swallowed-exception sites, an app package that ships its own acceptance harness, and a shared session-scoped test database that makes results order-dependent.

## Top 10 recommended actions

1. **RT-F1** — importorskip for torch tests; pytest.ini markers; opt-in live tests (AUD-0003, AUD-0036; effort S)
2. **RT-A1** — Fail-closed SSH host key verification for the sandbox transport (AUD-0002; effort M)
3. **RT-A2** — Upgrade pypdf, certifi, soupsieve, opentelemetry-api, filelock in a test venv, then promote (AUD-0037; effort S)
4. **RT-A4** — Escape all dynamic strings inserted via innerHTML (chat context preview, observatory) (AUD-0038; effort S)
5. **RT-A3** — Record and surface ingestion truncation; compute totals over full data (AUD-0016; effort M)
6. **RT-B1** — Import `pathlib.Path` in metrics.py and add a regression test (AUD-0001; effort S)
7. **RT-B2** — Convert .xlsx date cells via styles.xml number formats (AUD-0017; effort M)
8. **RT-F5** — Per-module fresh DB fixture to remove order dependence (AUD-0035; effort M)
9. **RT-F2** — Rebuild orchestrator test harness with provenance-bound worker results (AUD-0031; effort L)
10. **RT-B4** — Decide and document the evaluator decision table; align code or tests (AUD-0032; effort L)

## Important limitations

Requested branch `working-` does not exist; audited local `main` with a dirty working tree. Static-tool heuristics were spot-checked, not exhaustively. Live fleet behavior was not re-verified. Full details in `11_AUDIT_COVERAGE_AND_LIMITATIONS.md`.

## Audit completion status

**PARTIAL** — all phases executed at the depth described in 11; deliverables complete; deep manual review of ~8% of files.
