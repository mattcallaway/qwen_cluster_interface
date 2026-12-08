# 01 — Executive Summary

## 1. Mission & Architectural Verdict

Using the repository's **Codebase Intelligence System (CIS)** (`5,211` indexed symbols, `23,014` cross-reference edges, `285` FastAPI routes, `122` SQLite tables/models, `1,958` SQL query sites), we conducted a full-depth, intelligence-driven code audit of **Qwen Collective** (`audit/cis-deep-2026-12-08`, branched from `feat/codebase-intelligence` @ `33e96f7a144a`).

Where the prior partial-depth audit (`2026-12-08-0229-main-local`) relied primarily on automated static scanners (`ruff`, `bandit`, `radon`, `pytest`) and manually inspected **only `27` files (`10.2%`)** and **`0` complete route authorization chains**, this CIS-driven investigation substantively audited **`221` of `266` non-test repository files** (**`100%`** of active Python modules, Jinja templates, and JS bundles across `app/`, `vps_agent/`, `qc_gpu_worker/`, and `worker/`), **`285/285` (`100%`) HTTP routes**, and **`18/18` (`100%`) end-to-end features**.

**Overall Verdict**: Qwen Collective contains sophisticated domain engineering (append-only SQLite governance triggers, optimistic Working Memory revision fencing, socket-level IP-pinning primitives, and multi-format `defusedxml` ingestion), **but rapid multi-increment feature expansion without cross-boundary contract integration tests introduced `40` previously undetected defects (`5 CRITICAL`, `21 HIGH`, `13 MEDIUM`, `1 LOW`/Reassessment)**—including immediate secret exfiltration, worker-to-controller privilege escalation across 61 routes, unsandboxed Tier-1 host code execution, cross-tenant private artifact hijacking, and destructive SQLite WAL replay corruption during backup restore.

## 2. Severity & Verification Breakdown

| Severity | Net-New Findings | Empirically Reproduced (`L5`) | Execution Traced (`L4`) |
|---|---:|---:|---:|
| **CRITICAL** | **5** | 4 | 1 |
| **HIGH** | **21** | 7 | 14 |
| **MEDIUM** | **13** | 4 | 9 |
| **LOW / Reassessment** | **1** | 0 | 1 |
| **Total** | **40** | **15** *(15/15 harness checks)* | **25** |

## 3. Top 10 Most Urgent Findings

| ID | Severity | Subsystem | Verification | Summary |
|---|---|---|---|---|
| `CIS-AUD-0001` | **CRITICAL** | `machines_infrastructure` | L5 Reproduced | Plaintext Environment Secret Exfiltration (%QC_SECRET_KEY% / %QC_ADMIN_PASSWORD%), Host File Existence Oracle, and SSRF Guard Omission in SSH Hardware Probe |
| `CIS-AUD-0002` | **CRITICAL** | `auth_security` | L5 Reproduced | Worker Bearer Token (node:<id>) Privilege Escalation Across 61 Control-Plane Endpoints Enables Self-Approval of Human Gates, Plan Rewriting, Autonomy Escalation, and Global Private File/Artifact Exfiltration |
| `CIS-AUD-0003` | **CRITICAL** | `work_mode` | L5 Reproduced | Unsandboxed Controller-Host Arbitrary Code Execution at Autonomy Tier 1 via Work Mode workspace_write_file + run_bounded_command |
| `CIS-AUD-0004` | **CRITICAL** | `artifacts_deliverables` | L4 Traced | Cross-Tenant Private and Revoked Artifact Hijack & Foreign-Project Task Injection via Deliverables Form POST Routes |
| `CIS-AUD-0005` | **CRITICAL** | `core_control_server` | L5 Reproduced | SQLite Stale WAL Replay Corruption During restore_backup() Over Existing Data Directories |
| `CIS-AUD-0006` | **HIGH** | `work_mode` | L5 Reproduced | Workspace Root Confinement Bypass Across Work Mode, Software Studio, Standing Watch, and tool_catalogue Permits Overwriting Live Controller app/ Source Code |
| `CIS-AUD-0007` | **HIGH** | `studio_verifier` | L4 Traced | Caller-Controlled sandbox_host in Software Studio Enables Outbound SSH SSRF, Source & 32-Byte HMAC Receipt-Signing Key Exfiltration, and Paramiko Socket Leaks |
| `CIS-AUD-0008` | **HIGH** | `inference_routing` | L5 Reproduced | Port 8091 Self-Block in network_security.py Permanently Breaks Controller-to-qc_gpu_worker Status and <50ms Cancellation APIs |
| `CIS-AUD-0009` | **HIGH** | `inference_routing` | L4 Traced | SSRF Bypass in Inference Routing: Policy-Rejected Backends Are Persisted is_active=1 and Dispatched by send_chat_completion() Without URL Validation or IP Pinning |
| `CIS-AUD-0010` | **HIGH** | `research` | L5 Reproduced | execute_research_checkpoint() Passes orchestration_runs.id Into research_queries.research_run_id (REFERENCES research_runs(id)), Causing 100% Silent Foreign-Key Drops of Search Audits, Sources, and Claims |

## 4. Systemic Root-Cause Themes Uncovered by CIS

1. **Collapsed Trust Boundary Between Untrusted Workers and Human Operators (`CIS-AUD-0002`, `0019`, `0029`)**: Six routers copy-pasted dual-auth helpers treating `verify_worker_token()` (`node:<id>`) as an authenticated human operator, while `deliverables.py` explicitly granted `node:*`, `worker:*`, and `operator*` global superuser access—allowing any compromised worker (or task script reading `worker_token.json`) to self-approve plans/actions, escalate autonomy to Tier 3, and exfiltrate every private file and artifact.
2. **Asymmetric Security Enforcement Across Twin Surfaces (`CIS-AUD-0001`, `0004`, `0006`, `0008`, `0009`, `0015`)**: Security controls added to one entrypoint were repeatedly omitted on its sibling:
   - `machines.py` called `validate_probe_target()` on HTTP probes (`:318`) but omitted it—and ran `os.path.expandvars()`—on SSH probes (`:256`).
   - `deliverables.py` checked `_verify_artifact_access_or_raise()` on JSON `/api/v1/artifacts/*` routes but omitted it on SSR HTML `POST /deliverables/{id}/*` routes.
   - `inference.py` used `safe_execute_http()` in `test_inference_endpoint()` (which self-blocks `qc_gpu_worker` port `8091`!) while `send_chat_completion()` dispatched raw unvalidated `requests.post()` to policy-rejected backends saved with `is_active=1`.
3. **Silent `except Exception` Masking Cross-Module Schema & Signature Drift (`CIS-AUD-0010`, `0022`, `0026`, `0038`)**: Broad exception handlers hid 100%-deterministic failures: `research_checkpoint.py` passing `orchestration_runs.id` into `research_queries.research_run_id` (`FOREIGN KEY constraint failed`), `topology.py` querying `SELECT id... FROM pipeline_cluster_stages` (`no such column: id`), `work_mode.py` calling `create_deliverable(title=...)` (`TypeError`), and `observatory/collector.py` reading `settings.database_path` (`AttributeError`).
4. **Split-Transaction State Machines & Unclosed SQLite Handles (`CIS-AUD-0005`, `0018`, `0020`, `0021`, `0027`)**: `lease_task_for_worker`, `advance_work_session`, and `RadixSlotRouter` inspect state without atomic compare-and-swap reservations; `restore_backup()` overwrites `qwen_collective.db` without removing `-wal`/`-shm` files; and `31` `with get_db_connection() as conn:` sites + `50+` bare connections leak open SQLite handles on Windows.
5. **Prototype vs. Production Drift (`CIS-AUD-0025`, `0026`, `0040`)**: `pipeline_parallel` (`7` files) and `PyTorchPagedKVAdapter` are 100% unwired from live inference, while `PagedKVStore` disk-quota eviction crashes `PagedKVManager` (` and `RadixSlotRouter`) with `ValueError` once disk cache fills.

## 5. Before-vs-After Audit Coverage Transformation

| Audit Dimension | Prior Audit (`2026-12-08-0229`) | After CIS Deep Audit (`2026-12-08-0442`) |
|---|---:|---:|
| Non-test repository files at `L3+` manual logic review | `27 / 266` (`10.2%`) | **`221 / 266` (`83.1%`)** *(100% of app/worker code)* |
| HTTP routes audited for auth, worker scope, CSRF & IDOR (`L3`) | `0 / 285` (`0.0%`) | **`285 / 285` (`100.0%`)** |
| End-to-end features traced across UI -> Route -> Service -> DB (`L4`) | `0 / 18` (`0.0%`) | **`18 / 18` (`100.0%`)** |
| Remaining `L1/L2` non-test files (CIS tools, CSS, `.env.example`, unit xml/bat) | `239` | **`45`** *(0 unreviewed application modules)* |
