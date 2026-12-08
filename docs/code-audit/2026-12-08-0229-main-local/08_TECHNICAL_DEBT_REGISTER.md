# 08 — Technical Debt Register

> Run `2026-12-08-0229-main-local` · Repo `qwen_cluster_interface` · Branch audited: **`main` (local checkout)** (no branch named `working-` exists in this repo; user selected the local version) · Commit `05ad9883b4ba3008405515fb2c95a69af6fc15b4`

Risk = regression risk of the repair.

| ID | Severity | Subsystem | Problem | Effort | Risk | Priority | Status |
|---|---|---|---|---|---|---|---|
| [AUD-0002](03_COMPLETE_FINDINGS.md#aud-0002) | HIGH | Protected Verifier / Software Studio sandbox transport | Sandbox SSH client trusts any host key (AutoAddPolicy) and never persists/pins it | M | Medium | P1 | open |
| [AUD-0030](03_COMPLETE_FINDINGS.md#aud-0030) | HIGH | Test suite / Orchestrator / Evaluator / Worker auth | No green test baseline: 68 tests fail deterministically at both `f82f51b` (pre-Increment 24) and HEAD | XL | Medium | P1 | open |
| [AUD-0031](03_COMPLETE_FINDINGS.md#aud-0031) | HIGH | Orchestrator engine / test harness | Orchestrator happy-path tests blocked by `native_output_provenance` rejection of simulated worker output | L | Low | P1 | open |
| [AUD-0001](03_COMPLETE_FINDINGS.md#aud-0001) | MEDIUM | Metrics / Project Intelligence | Undefined `Path` raises NameError when a metric evidence reference is a filesystem path | S | Low | P2 | open |
| [AUD-0003](03_COMPLETE_FINDINGS.md#aud-0003) | MEDIUM | Test infrastructure / Paged-KV | Default `pytest tests` run aborts at collection: two modules require undeclared `torch` | S | Low | P1 | open |
| [AUD-0004](03_COMPLETE_FINDINGS.md#aud-0004) | MEDIUM | Build / Dependency management | No CI pipeline, no lockfile, no pyproject, and all dependencies unpinned (`>=`) | M | Low | P2 | open |
| [AUD-0009](03_COMPLETE_FINDINGS.md#aud-0009) | MEDIUM | Cross-cutting (vps_agent, qc_gpu_worker, services) | Broad exception swallowing: 183 non-test `except ...: pass/continue` sites (122 bandit B110) hide failures | L | Low | P3 | open |
| [AUD-0013](03_COMPLETE_FINDINGS.md#aud-0013) | MEDIUM | Orchestration core, chat, context packets | Giant functions concentrate risk: `advance_deliberate_project` (1,538 lines), `run_all_20_acceptance_tasks` (884), `_run_single_dag_block` (662), `build_project_context_packet` (CC 103), `chat_deliberate_api` (CC 82) | L | Medium | P4 | open |
| [AUD-0016](03_COMPLETE_FINDINGS.md#aud-0016) | MEDIUM | File ingestion (Increment 24) | File ingestion silently truncates large inputs (rows >2,500, sheets >40, sections >250) without any user-visible flag | M | Low | P1 | open |
| [AUD-0017](03_COMPLETE_FINDINGS.md#aud-0017) | MEDIUM | File ingestion (Increment 24) | `.xlsx` date cells are returned as raw Excel serial numbers (e.g. 45292 instead of 2024-01-01) | M | Low | P2 | open |
| [AUD-0032](03_COMPLETE_FINDINGS.md#aud-0032) | MEDIUM | Evaluator / deliverable acceptance gate | Evaluator returns `BLOCKED` where tests (and prior behavior) expect `REJECTED`/`ACCEPTED`/`NEEDS_HUMAN_REVIEW` | L | High | P2 | open |
| [AUD-0033](03_COMPLETE_FINDINGS.md#aud-0033) | MEDIUM | Deliverables service | Deliverable acceptance now requires a verified backing artifact; older milestone tests build deliverables without one | M | Low | P2 | open |
| [AUD-0035](03_COMPLETE_FINDINGS.md#aud-0035) | MEDIUM | tests/conftest.py | Test isolation: one session-scoped SQLite DB shared by all 1,500 tests causes order-dependent results | M | Low | P2 | open |
| [AUD-0037](03_COMPLETE_FINDINGS.md#aud-0037) | MEDIUM | Dependencies / File ingestion / Research extraction | Installed environment has 58 known dependency advisories, including 10 in `pypdf` 6.21.1 which parses user-uploaded PDFs | S | Low | P1 | open |
| [AUD-0038](03_COMPLETE_FINDINGS.md#aud-0038) | MEDIUM | Frontend templates (chat, observatory) | Unescaped `innerHTML` sinks in chat context preview and observatory tables (DOM XSS if any rendered string is attacker-influenced) | S | Low | P1 | open |
| [AUD-0005](03_COMPLETE_FINDINGS.md#aud-0005) | LOW | Dependencies | Direct third-party imports not declared in requirements.txt | S | Low | P3 | open |
| [AUD-0006](03_COMPLETE_FINDINGS.md#aud-0006) | LOW | Authentication | Session tokens are stateless: logout does not revoke, and cookie lifetime ignores configuration | M | Medium | P3 | open |
| [AUD-0007](03_COMPLETE_FINDINGS.md#aud-0007) | LOW | Authentication | `POST /login` has no CSRF protection (login CSRF) and rate-limits only by IP+username | S | Low | P4 | open |
| [AUD-0008](03_COMPLETE_FINDINGS.md#aud-0008) | LOW | qc_gpu_worker (Phase 4) | Local GPU inference daemon exposes unauthenticated mutating endpoints on loopback | S | Low | P3 | open |
| [AUD-0010](03_COMPLETE_FINDINGS.md#aud-0010) | LOW | Knowledge store | `record_contradiction` defined twice in knowledge_store.py; the first definition is shadowed and dead | S | Low | P3 | open |
| [AUD-0011](03_COMPLETE_FINDINGS.md#aud-0011) | LOW | Artifacts, orchestration, research providers | Annotation-only undefined names (`sqlite3`, `Tuple`, `Union`, `Optional`) | S | Low | P3 | open |
| [AUD-0012](03_COMPLETE_FINDINGS.md#aud-0012) | LOW | Cross-cutting | Mechanical lint debt: 180 unused imports, 45 empty f-strings, 19 unused variables, 3 redefinitions, 1 duplicate dict key, stray unreachable `return` | M | Low | P3 | open |
| [AUD-0014](03_COMPLETE_FINDINGS.md#aud-0014) | LOW | Repository hygiene | Production package ships acceptance/benchmark harnesses (`acceptance_harness.py`, 1,637 lines) and a 2.2 MB committed patch/evidence set | M | Low | P4 | open |
| [AUD-0015](03_COMPLETE_FINDINGS.md#aud-0015) | LOW | Standing Watch | Standing Watch parses untrusted RSS/Atom with stdlib `xml.etree` instead of defusedxml | S | Low | P3 | open |
| [AUD-0018](03_COMPLETE_FINDINGS.md#aud-0018) | LOW | File ingestion retrieval | Uploaded-file FTS query applies BM25 `LIMIT 24` before scoping to the requested files, so out-of-scope matches crowd out in-scope passages | S | Low | P3 | open |
| [AUD-0019](03_COMPLETE_FINDINGS.md#aud-0019) | LOW | Work Mode routes | Work form handlers swallow errors: multipart parse failure in `/work/create` is silently ignored | S | Low | P2 | open |
| [AUD-0020](03_COMPLETE_FINDINGS.md#aud-0020) | LOW | Work Mode / File ingestion | Failed `/work/create` leaves ingested files unattached (orphaned in the global workbench) | S | Low | P4 | open |
| [AUD-0021](03_COMPLETE_FINDINGS.md#aud-0021) | LOW | Work Mode / Projects detail | Orchestration/Work list views issue per-row queries (N+1 pattern) | M | Low | P5 | open |
| [AUD-0022](03_COMPLETE_FINDINGS.md#aud-0022) | LOW | pipeline_parallel, vps_agent capabilities | Pipeline-parallel stage server binds all interfaces; unauthenticated vps_agent URL opener allows `file:` schemes | S | Low | P4 | open |
| [AUD-0034](03_COMPLETE_FINDINGS.md#aud-0034) | LOW | Test suite | Individual broken tests: missing import (`acceptance_harness`), obsolete fault-injection request, outdated assertions | M | Low | P3 | open |
| [AUD-0036](03_COMPLETE_FINDINGS.md#aud-0036) | LOW | Live tests (GPU, fleet, research) | Live-hardware/network tests are not marked or skipped, and the live GPU test failed in this run | S | Low | P2 | open |
| [AUD-0039](03_COMPLETE_FINDINGS.md#aud-0039) | LOW | Documentation | README advertises '470+ Tests Passed' while the current suite is 1,503 tests with 68 standing failures | S | Low | P4 | open |
| [AUD-0040](03_COMPLETE_FINDINGS.md#aud-0040) | LOW | Test suite / generated research runtime | Running the test suite modifies tracked files; the committed research-runtime mirror was stale relative to its generator | S | Low | P2 | open |
| [AUD-0023](03_COMPLETE_FINDINGS.md#aud-0023) | INFO | Documentation hygiene | Enrollment token IDs and operational identifiers are committed in report documents | S | Low | P3 | open |
| [AUD-0024](03_COMPLETE_FINDINGS.md#aud-0024) | INFO | Repository hygiene | Large unversioned working tree (≈187 untracked/modified entries) including one-off scripts, deliverables and source documents | S | Low | P4 | open |
