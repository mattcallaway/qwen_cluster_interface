# 09 — Dead Code, Redundancy & Architectural Drift Report

## 1. Exhaustive Classification of All `85` CIS `potentially_orphaned` Symbols (`IQ-10`)

Every one of the `85` symbols flagged `potentially_orphaned` in CIS (alongside `test_only` classes and unreferenced SQLite tables) was manually inspected before making any cleanup recommendation:

### Category 1 — Active Production Code (False Positives Due to Static IIFE / `<locals>` Closure Boundaries: `42 / 85`)
- **DO NOT DELETE** — All `42` are live production code:
  - `app/static/js/orchestrator.js` (`24` functions, lines `10–429`) & `app/static/js/orchestrator_new.js` (`3` functions, lines `6–12`): Invoked inside `(function(){ ... })()` IIFEs loaded by `orchestrator.html:57` and `orchestrator_new.html:56`.
  - `7` Python nested `<locals>` closures: `orchestration.py:387` (`go`), `upload_security.py:230,248` (`bounded_receive`, `tracking_send`), `paged_kv/hasher.py:474` (`_prune`), `protected_repo_verifier.py:1280` (`_transport`), `protected_verification.py:48` (`raw`), `vps_agent/linux_sandbox.py:105` (`pairs`).
  - `8` package `__init__.py` module markers (`app/routes/__init__.py`, `app/services/research/__init__.py`, etc.).

### Category 2 — Active Pytest & Operator Audit CLI Entrypoints (`18 / 85`)
- `tools/codebase_intelligence/tests/test_cis_system.py` (`4` symbols: module + 3 `test_cis_*` functions discovered dynamically by `pytest`).
- `audit_evidence/scripts/*.py` (`14` symbols across 7 historical operator CLI evidence scripts outside `app/`).

### Category 3 — Genuinely Unwired / Test-Only Prototypes Living Inside Production Packages (`25 / 85` + `test_only` Classes & Tables)
1. **Unwired Pipeline-Parallel Runtime (`app/services/pipeline_parallel/` — `18` orphaned methods + `test_only` classes)**:
   - `stage1_server.py` (`Stage1SocketServer`), `runner.py` (`PipelineStageRunner`; note `get_tracked_session_count` and `reset_sessions` have **0 callers even in tests**), `pytorch_split_engine.py` (`TransformerStagePartition`, `LocalSplitPipelineEngine`), and `socket_transport.py` have **zero production callers**.
2. **Unwired PyTorch KV Adapter & Unused M19 SQL Table (`app/services/paged_kv/`)**:
   - `pytorch_adapter.py` (`PyTorchPagedKVAdapter` and `release_sequence`, which has **0 callers in prod or tests**) and `model_loader.py` (`TrustedLocalModelLoader`) have **zero production callers**.
   - SQLite table `kv_cache_pages` (`app/migrations.py:2197-2218`) has **zero production readers or writers**.
3. **1,636-Line Synthetic Benchmark Harness in `app/services/orchestration/`**:
   - `app/services/orchestration/acceptance_harness.py:1-1636` has **zero production callers** and belongs under `tests/benchmarks/`.
4. **Unwired Research Modules & Backup Barrier**:
   - `app/services/research/providers/api_provider.py` (`ApiSearchProvider` — never registered in `SearchManager`), `app/services/research/security.py` (`ResearchSecurityScanner` — 0 prod callers, should be wired into extraction!), `app/services/research/telemetry.py` (`ResearchTelemetryService` — 0 prod callers), and `app/services/backup.py:101-129` (`SnapshotCoordination.write_barrier` — 0 callers).
5. **Documented Held-State Sandboxes (Intentional, Not Accidental Dead Code)**:
   - `vps_agent/linux_sandbox.py:87-290` (`SystemdHost`) and `app/services/orchestration/protected_verification.py` (`ProtectedVerification`, gated on explicit `nonproduction=True`).

## 2. Redundant & Conflicting Implementations

1. **Duplicate `record_contradiction` in `app/services/knowledge_store.py` (`lines 807-809` vs `lines 896-910` — `CIS-AUD-0040`)**:
   - **Critical Hazard**: Line `807` is the newer Stage-7 governance-compliant wrapper calling `record_knowledge_conflict()` (which demotes `trust_tier`), while line `896` is an older stub that silently overwrites line `807` at import time and leaves contradicted records `'reusable'`!
2. **Competing Workspace Confinement Helpers (`work_mode.py:71` vs `tool_catalogue.py:593` — `CIS-AUD-0006`)**:
   - Two incompatible validators with different bypass bugs (both permitting `<repo>/app`). Must be consolidated into one canonical helper.
3. **Six Copy-Pasted Route Auth Helpers (`_auth`, `_api_auth_or_401`, `_resolve_actor`, `_require_api_auth` — `CIS-AUD-0002`, `CIS-AUD-0029`)**:
   - Divergent copy-pasted auth functions across `orchestration.py`, `deliverables.py`, `files.py`, `work.py`, `studio.py`, `watches.py`, `chat.py`, `knowledge.py`, `observatory.py`, and `inference.py`. Consolidate into `app/auth.py`.
4. **Dual Artifact Tables (`artifact_metadata` vs M13 `artifacts` — `CIS-AUD-0032`)**:
   - `context_packet.py` still queries pre-M13 `artifact_metadata` while the rest of the application writes M13 `artifacts`.
