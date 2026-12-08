# 05 — Feature Integrity Report

> Run `2026-12-08-0229-main-local` · Repo `qwen_cluster_interface` · Branch audited: **`main` (local checkout)** — no branch named `working-` exists in this repository; the user chose the local version · Commit `05ad9883b4ba3008405515fb2c95a69af6fc15b4`

Status uses the audit's categories. **Functional (verified)** here means *automated tests mapped to that feature passed in this run*; it does not mean live end-to-end operation was exercised during this audit. Test-to-feature mapping is by test-file name and is approximate. The 2 torch-dependent modules were not collected.

| Feature | Status | Entry Point | Evidence (tests in full run: pass/fail/skip) | Issue IDs | Recommended Action |
|---|---|---|---|---|---|
| Authentication, sessions, CSRF, login rate-limit | Functional (verified by automated tests in this run) | `app/routes/auth.py` (`/login`, `/logout`) | 26/0/0 | [AUD-0006](03_COMPLETE_FINDINGS.md#aud-0006), [AUD-0007](03_COMPLETE_FINDINGS.md#aud-0007) | Add session revocation (decision), login nonce |
| Projects / paths / stages / tasks (Milestones 1,4) | Functional (verified by automated tests in this run) | `/projects` (`app/routes/projects.py`) | 62/0/0 | — | None |
| Deliverables & stage gates (Milestone 2) | Partially verified — 6 failing test(s) | `/projects/{id}/deliverables/*`, `app/services/deliverables.py` | 11/6/0 | [AUD-0033](03_COMPLETE_FINDINGS.md#aud-0033) | Update fixtures to supply verified artifacts |
| Metrics, observations, forecasts (Milestone 3) | **Broken** (confirmed defect, AUD-0001) | `app/services/metrics.py`, `/projects/{id}` metrics tab | 24/2/0 | [AUD-0001](03_COMPLETE_FINDINGS.md#aud-0001) | Import Path (BROKEN: NameError on path-form evidence refs) |
| Retrospectives & learning (Milestone 5) | Partially verified — 3 failing test(s) | `app/services/learning.py` | 7/3/0 | [AUD-0033](03_COMPLETE_FINDINGS.md#aud-0033) | Update fixtures |
| Knowledge base & governance | Functional (verified by automated tests in this run) | `/knowledge`, `app/services/knowledge*.py` | 57/0/0 | [AUD-0010](03_COMPLETE_FINDINGS.md#aud-0010) | Resolve duplicate function |
| Chat with project context packets | Functional (verified by automated tests in this run) | `/chat`, `app/services/context_packet.py` | 20/0/0 | [AUD-0038](03_COMPLETE_FINDINGS.md#aud-0038), [AUD-0013](03_COMPLETE_FINDINGS.md#aud-0013) | Escape innerHTML sinks |
| Inference routing & model discovery | Functional (verified by automated tests in this run) | `/inference`, `app/services/inference.py` | 18/0/0 | — | None |
| Local GPU daemon `qc_gpu_worker` (Phase 4) | Partially verified — 1 failing test(s) | `python -m qc_gpu_worker` :8091 | 4/1/0 | [AUD-0008](03_COMPLETE_FINDINGS.md#aud-0008), [AUD-0036](03_COMPLETE_FINDINGS.md#aud-0036) | Optional bearer token; stabilize live HW test |
| Worker API, enrollment, leases, authorization | Partially verified — 6 failing test(s) | `/api/v1/worker/*` | 64/6/0 | [AUD-0034](03_COMPLETE_FINDINGS.md#aud-0034) | Fix 6 stale tests |
| Orchestrator (plan → approve → run → evaluate) | Partially verified — 16 failing test(s) | `/projects/{id}/orchestrator`, background `engine.start_background()` (enabled in live env) | 67/16/0 | [AUD-0031](03_COMPLETE_FINDINGS.md#aud-0031) | Rebuild harness with provenance-bound results |
| Evaluator / acceptance gates / strict contracts | Partially verified — 19 failing test(s) | `app/services/orchestration/evaluator.py` | 128/19/0 | [AUD-0032](03_COMPLETE_FINDINGS.md#aud-0032) | Decide BLOCKED semantics (REQUIRES PRODUCT DECISION) |
| Autonomous web research engine | Functional (verified by automated tests in this run) | `/projects/{id}/research`, `app/services/research/*` | 90/0/0 | [AUD-0036](03_COMPLETE_FINDINGS.md#aud-0036) | Mark live-network tests |
| Work Mode compositional DAG (Phase 1) | Functional (verified by automated tests in this run) | `/work` | 7/0/0 | [AUD-0013](03_COMPLETE_FINDINGS.md#aud-0013) | Decompose block dispatcher |
| Standing Watch (Phase 2) | Functional (verified by automated tests in this run) | `/watches` | 7/0/0 | [AUD-0015](03_COMPLETE_FINDINGS.md#aud-0015) | Use defusedxml |
| Software Studio / mutation-gated TDD (Phase 3) | Functional (verified by automated tests in this run) | `/studio` | 7/0/0 | [AUD-0002](03_COMPLETE_FINDINGS.md#aud-0002) | Pin SSH host key |
| File upload, reader & comparison (Increment 24) | Functional (verified by automated tests in this run) | `/files`, `/api/v1/files/*`, `/work/{id}/upload` | 5/0/0 | [AUD-0016](03_COMPLETE_FINDINGS.md#aud-0016), [AUD-0017](03_COMPLETE_FINDINGS.md#aud-0017), [AUD-0018](03_COMPLETE_FINDINGS.md#aud-0018), [AUD-0019](03_COMPLETE_FINDINGS.md#aud-0019), [AUD-0020](03_COMPLETE_FINDINGS.md#aud-0020), [AUD-0037](03_COMPLETE_FINDINGS.md#aud-0037) | Truncation flags, xlsx dates, FTS scope, pypdf upgrade |
| Artifacts subsystem & reuse | Functional (verified by automated tests in this run) | `/api/v1/artifacts/*` | 37/0/0 | [AUD-0011](03_COMPLETE_FINDINGS.md#aud-0011) | Add missing annotation imports |
| Backup, restore & migrations | Partially verified — 1 failing test(s) | `app/services/backup.py`, `app/migrations.py` | 40/1/0 | [AUD-0034](03_COMPLETE_FINDINGS.md#aud-0034), [AUD-0035](03_COMPLETE_FINDINGS.md#aud-0035) | Investigate one failing test (likely pollution) |
| System Observatory / telemetry | Functional (verified by automated tests in this run) | `/observatory` | 15/0/0 | [AUD-0038](03_COMPLETE_FINDINGS.md#aud-0038) | Escape model names |
| Machines & infrastructure registry | Partially verified — 3 failing test(s) | `/machines`, `/infrastructure` | 23/3/0 | [AUD-0035](03_COMPLETE_FINDINGS.md#aud-0035) | Per-module DB fixture |
| VPS/remote agent (`vps_agent`) | Functional (verified by automated tests in this run) | `python -m vps_agent` | 154/0/0 | [AUD-0009](03_COMPLETE_FINDINGS.md#aud-0009) | Triage swallowed exceptions |
| Protected verification & Linux sandbox | Functional offline (verified); live-sandbox tests skipped | `app/services/orchestration/protected_repo_verifier.py`, `vps_agent/linux_sandbox.py` | 117/2/6 | [AUD-0002](03_COMPLETE_FINDINGS.md#aud-0002) | Host-key policy; live tests are skipped by default |
| Paged-KV & pipeline-parallel (experimental) | Partially verified — torch-dependent tests not collected/skipped; experimental status unclear | `app/services/paged_kv/*`, `pipeline_parallel/*` | 100/0/2 | [AUD-0003](03_COMPLETE_FINDINGS.md#aud-0003), [AUD-0005](03_COMPLETE_FINDINGS.md#aud-0005), [AUD-0022](03_COMPLETE_FINDINGS.md#aud-0022) | REQUIRES PRODUCT DECISION: supported or experimental? |
| Loop detection & diagnostics | Partially verified — 1 failing test(s) | `app/services/loop_detection.py`, `/api/v1/system/diagnostics` | 13/1/0 | [AUD-0034](03_COMPLETE_FINDINGS.md#aud-0034) | Fix diagnostics test auth |
| Upload size/transport security | Functional (verified by automated tests in this run) | `app/services/upload_security.py` | 26/0/0 | — | None |
| Dashboard / settings / VPS config pages | Functional (verified by automated tests in this run) | `/`, `/settings` | 14/0/0 | — | Settings routes have no dedicated tests found |

## Disabled / disconnected / abandoned candidates

- **Orchestrator background loop** — `settings.orchestrator_enabled` defaults to `0` (config.py:35); the live service env file sets `QC_ORCHESTRATOR_ENABLED=1`, so it is **enabled in production**, but its happy-path tests fail (AUD-0031).
- **`worker/vps_worker.py`** (171 lines, FastAPI with 3 routes) — no tracked code imports or launches it; the systemd unit runs `python -m vps_agent`. *Possibly abandoned*; verify no operational scripts use it. REQUIRES PRODUCT DECISION before removal.
- **`app/services/pipeline_parallel/*` and `paged_kv/pytorch_adapter.py`** — lowest coverage in the repo (13–22%), torch not installed in the service venv. *Possibly experimental/abandoned* — REQUIRES PRODUCT DECISION (AUD-0022).
- **No feature flags found that are permanently false**; no commented-out router registrations (all route files except `settings` alias are included in `main.py`; `settings` is included via alias).
- **Not traced end-to-end in this audit:** UI click → handler for every button; only route-level inventory (277 static route decorators + 9 daemon routes) and test evidence were used.
