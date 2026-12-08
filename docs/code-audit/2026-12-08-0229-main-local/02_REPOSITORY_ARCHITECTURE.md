# 02 — Repository Architecture

> Run `2026-12-08-0229-main-local` · Repo `qwen_cluster_interface` · Branch audited: **`main` (local checkout)** — no branch named `working-` exists in this repository; the user chose the local version · Commit `05ad9883b4ba3008405515fb2c95a69af6fc15b4`

## Technology stack

- **Language:** Python 3.12 (first-party Python: 360 tracked files, 138,483 lines; 88,317 excluding `tests/`).
- **Backend:** FastAPI + Starlette, Uvicorn; Jinja2 server-rendered templates (36 `.html`) with vendored `htmx.min.js` and small inline JS; no SPA/build step.
- **Data:** SQLite (WAL, FTS5) via `app/database.py`; 28 forward-only migrations in `app/migrations.py` with pre-migration backup.
- **Integrations:** Ollama/OpenAI-compatible inference backends, local `llama.cpp` GPU daemon (`qc_gpu_worker`), SSH (paramiko) to Linux sandbox/nodes, Tailscale network, Playwright/ddgs/HTTP research, pypdf/bs4/defusedxml/xlrd/PyYAML for file ingestion.
- **Auth:** single operator account, HMAC session cookie + derived CSRF token; bearer tokens for workers/API.
- **Testing:** pytest (153 test files); **CI/CD:** none; **Deploy:** Windows service via WinSW (`service/qwen-collective-service.xml`), systemd units for remote workers (`service/qwen-worker.service`), scheduled task for the GPU daemon.

## Directory map (tracked files: 907)

| Path | Files | Purpose |
|---|---|---|
| `app/` | 185 (144 `.py`) | Control server: `routes/` (20 files, ~7.0k lines), `services/` (117 files, ~58k lines), `migrations.py`, `database.py`, `auth.py`, `main.py` |
| `vps_agent/` | 23 | Remote execution agent / worker daemon (`python -m vps_agent`), sandboxing, standalone `research_runtime` mirror |
| `qc_gpu_worker/` | 6 | Local CUDA inference daemon (Phase 4) |
| `worker/`, `service/` | 1 + 5 | Legacy single-file worker; service definitions |
| `tests/` | 153 | pytest suite (1,503+ tests) |
| `docs/` | 378 | Reports, evidence, remediation docs (17 `.py` rehearsal scripts) |
| `audit_evidence/`, `scripts/`, `scratch/` | 27 / 15 / 3 | Historical evidence and one-off scripts |

## Runtime entry points

1. `uvicorn app.main:app` (service, 127.0.0.1:8000). Lifespan: `init_db` → `ensure_default_admin` → knowledge seed/index → `orchestrator.start_background()` (when enabled) → `observatory.start_background()`.
2. `python -m vps_agent` — remote worker daemon (systemd on VPS/Pi/laptop).
3. `python -m qc_gpu_worker` — local GPU daemon :8091 supervising `llama-server.exe` :8092.
4. `worker/vps_worker.py` — legacy; no references found (see 05).

## Component relationships

```mermaid
flowchart LR
  Browser[Operator browser] -->|HTML forms / fetch| Routes[app/routes/*]
  Routes --> Services[app/services/*]
  Services --> DB[(SQLite WAL + FTS5)]
  Services --> Orch[orchestration: DAG, work_mode, deliberate_loop, evaluator]
  Orch --> WM[(working_memory + contracts)]
  Orch -->|leases| WorkerAPI[/api/v1/worker/*/]
  WorkerAPI --> Agent[vps_agent on VPS / Pi / laptop]
  Services -->|chat completions| Inference[inference.py]
  Inference --> GPU[qc_gpu_worker :8091]
  Inference --> Ollama[Ollama backends]
  Orch -->|SSH| Sandbox[qwen-laptop root-image sandbox]
  Routes --> Files[file_ingestion]
  Files --> DB
  Files --> WM
  Services --> Research[research engine / SSRF-pinned fetch]
```

## Data flows worth knowing

- **Upload → reasoning:** `/files/upload` → `file_ingestion.ingest_uploaded_file` → CAS blob + sections/tables/FTS5 → `working_memory.record_epistemic_item(source_origin='untrusted_document')` → `context_packet` priority 4.5 → chat/projects/work DAG blocks.
- **Work Mode:** objective + leases + files → `compositional_dag.propose_compositional_dag` → typed/port-checked DAG → `work_mode.advance_work_session` → controller-signed receipts.
- **Worker results:** lease → execution → artifact → provenance binding → verifier.

## Significant design concerns

- God functions in the orchestration core ([AUD-0013](03_COMPLETE_FINDINGS.md#aud-0013)); acceptance harness shipped inside the app package ([AUD-0014](03_COMPLETE_FINDINGS.md#aud-0014)).
- Session-scoped shared test DB ([AUD-0035](03_COMPLETE_FINDINGS.md#aud-0035)).
- Single privileged operator account; per-project authorization is partial.
- Many security controls are in service code and rely on tests to stay correct — which is why the 68 standing failures ([AUD-0030](03_COMPLETE_FINDINGS.md#aud-0030)) matter.
