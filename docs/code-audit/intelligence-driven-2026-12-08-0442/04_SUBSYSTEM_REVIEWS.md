# 04 — Subsystem-by-Subsystem Deep Reviews

| Subsystem | Non-Test Files | `L3+` Logic Reviewed | `L5` Reproduced Files | New `CIS-AUD-*` Findings |
|---|---:|---:|---:|---|
| `orchestration` | 34 | 34 | 5 | `CIS-AUD-0021`, `CIS-AUD-0022`, `CIS-AUD-0023` |
| `research` | 33 | 33 | 6 | `CIS-AUD-0010`, `CIS-AUD-0011`, `CIS-AUD-0012`, `CIS-AUD-0013`, `CIS-AUD-0034` |
| `codebase_intelligence` | 25 | 0 | 0 | *(none)* |
| `vps_agent` | 23 | 23 | 0 | `CIS-AUD-0017`, `CIS-AUD-0019` |
| `core_control_server` | 21 | 14 | 4 | `CIS-AUD-0005`, `CIS-AUD-0024`, `CIS-AUD-0027` |
| `scripts_ops` | 15 | 10 | 0 | *(none)* |
| `knowledge_memory` | 11 | 11 | 3 | `CIS-AUD-0014`, `CIS-AUD-0016`, `CIS-AUD-0032`, `CIS-AUD-0040` |
| `projects_tasks_metrics` | 11 | 11 | 0 | `CIS-AUD-0037` |
| `machines_infrastructure` | 9 | 9 | 2 | `CIS-AUD-0001`, `CIS-AUD-0039` |
| `observatory` | 9 | 9 | 4 | `CIS-AUD-0038` |
| `artifacts_deliverables` | 8 | 8 | 3 | `CIS-AUD-0004`, `CIS-AUD-0028` |
| `inference_routing` | 8 | 8 | 2 | `CIS-AUD-0008`, `CIS-AUD-0009`, `CIS-AUD-0031`, `CIS-AUD-0033` |
| `paged_kv` | 8 | 8 | 5 | `CIS-AUD-0025` |
| `pipeline_parallel` | 7 | 7 | 4 | `CIS-AUD-0026` |
| `web_ui` | 7 | 5 | 0 | `CIS-AUD-0030` |
| `qc_gpu_worker` | 6 | 6 | 0 | `CIS-AUD-0020` |
| `studio_verifier` | 6 | 6 | 3 | `CIS-AUD-0007` |
| `service_deployment` | 5 | 0 | 0 | *(none)* |
| `work_mode` | 5 | 5 | 3 | `CIS-AUD-0003`, `CIS-AUD-0006` |
| `file_ingestion` | 4 | 4 | 2 | `CIS-AUD-0036` |
| `standing_watch` | 4 | 4 | 2 | `CIS-AUD-0035` |
| `auth_security` | 3 | 3 | 0 | `CIS-AUD-0002`, `CIS-AUD-0015`, `CIS-AUD-0029` |
| `worker_leases` | 2 | 2 | 0 | `CIS-AUD-0018` |
| `legacy_vps_worker` | 1 | 1 | 0 | *(none)* |
| `root_misc` | 1 | 0 | 0 | *(none)* |

---

## `orchestration` (`34/34` files reviewed at `L3+`)
- **Linked Findings**: `CIS-AUD-0021`, `CIS-AUD-0022`, `CIS-AUD-0023`
- **Assessment**: Strong optimistic revision fencing in `working_memory.py`, fail-closed `context_manager.py`, and short bounded SQLite write transactions with zero network I/O inside `db_transaction()`. Key defects: `CIS-AUD-0002` (32 worker-accessible routes), `CIS-AUD-0021` (scheduler vs manual `/tick` race & `_fail` overwriting active worker tasks), `CIS-AUD-0022` (`working_memory` -> `detect_generation_truncation` crash), `CIS-AUD-0023` (infinite 3s `EVALUATING` loop & non-atomic `edit_plan`), `CIS-AUD-0035` (`planner.py` disabled deliverable coverage check), and `CIS-AUD-0040` (1,636-line synthetic `acceptance_harness.py` in production package).

## `research` (`33/33` files reviewed at `L3+`)
- **Linked Findings**: `CIS-AUD-0010`, `CIS-AUD-0011`, `CIS-AUD-0012`, `CIS-AUD-0013`, `CIS-AUD-0034`
- **Assessment**: Two divergent code generations: newer append-only native attestation modules (`feedback.py`, `native_retrieval.py`, `claim_contracts.py`, `financial_reasoning.py`) are well-designed but `install_feedback_schema` is omitted from `migrations.py`; meanwhile active production research has critical FK drops (`CIS-AUD-0010`), stored XSS & broken Claims UI (`CIS-AUD-0011`), Playwright loopback & search-provider SSRF gaps (`CIS-AUD-0012`), `[1, 2]` entailment bypass & modulo citation fabrication (`CIS-AUD-0013`), and broken `'\b$'` currency regex (`CIS-AUD-0034`).

## `codebase_intelligence` (`0/25` files reviewed at `L3+`)
- **Linked Findings**: None (verified clean or tooling/config)
- **Assessment**: Newly built CIS infrastructure (`25` files, `9/9` validation checks passing, `3/3` pytest suite passing). Identified future enhancement `CIS-RT-H1` to resolve intra-IIFE JS calls and Python `<locals>` closures statically.

## `vps_agent` (`23/23` files reviewed at `L3+`)
- **Linked Findings**: `CIS-AUD-0017`, `CIS-AUD-0019`
- **Assessment**: Clean separation of `OfflineBuffer`, `TaskExecutor`, and HMAC script authorization, and `AUD-0022` is confirmed a false positive. Key defects: permanent FIFO deadlock on HTTP 409/404 & self-bricking credential wipe on HTTP 403 (`CIS-AUD-0017`), `WindowsJob()` hardcoded in `bounded_process.py` breaking 100% of Linux Class B script tasks + sandbox token readability (`CIS-AUD-0019`), stale `runtime-manifest.json` hashes (`CIS-AUD-0034`), and shared cross-thread `requests.Session` (`CIS-AUD-0040`).

## `core_control_server` (`14/21` files reviewed at `L3+`)
- **Linked Findings**: `CIS-AUD-0005`, `CIS-AUD-0024`, `CIS-AUD-0027`
- **Assessment**: Solid `migrations.py` (`BEGIN IMMEDIATE` + `PRAGMA foreign_key_check`) and tar-bomb validation in `backup.py`. Key defects: `CRITICAL` stale WAL replay corrupting `restore_backup()` (`CIS-AUD-0005`), non-admin `session_token` restore & broken offline `--allow-production-overwrite` CLI (`CIS-AUD-0024`), and `80+` unclosed `get_db_connection()` sites (`CIS-AUD-0027`).

## `scripts_ops` (`10/15` files reviewed at `L3+`)
- **Linked Findings**: None (verified clean or tooling/config)
- **Assessment**: `compact_runaway_bloat.py` and `qwen-sandbox-runner.py` are solid (`--tmpfs /etc/qwen-collective` needed for bwrap, `CIS-AUD-0019`); `backup-windows.ps1` omits `artifacts/` and `manifest.json`, and `rotate-credentials.ps1` lacks `Set-Location` and `override=True` (`CIS-AUD-0039`).

## `knowledge_memory` (`11/11` files reviewed at `L3+`)
- **Linked Findings**: `CIS-AUD-0014`, `CIS-AUD-0016`, `CIS-AUD-0032`, `CIS-AUD-0040`
- **Assessment**: Strong HMAC `OperatorAuthority` and Stage-7 sensitive-data gating in `knowledge_store.py`. Key defects: `category=../..` filesystem traversal in `knowledge.py` (`CIS-AUD-0014`), private `scope='project'` leak when `project_id=None` + unscoped FTS `LIMIT 100` (`CIS-AUD-0016`), unmigrated/unconfined legacy `artifact_metadata` reads in `context_packet.py` (`CIS-AUD-0032`), and **critical `AUD-0010` repair hazard** where active 2nd `record_contradiction` shadows Stage-7 trust demotion (`CIS-AUD-0040`).

## `projects_tasks_metrics` (`11/11` files reviewed at `L3+`)
- **Linked Findings**: `CIS-AUD-0037`
- **Assessment**: Strong SQLite append-only decision/metric triggers and Batch-1 provenance fixes (`AUD-0001`). Key defects: paused/cancelled projects & superseded paths keep dispatching queued tasks to workers, non-atomic `review_proposal` & retroactive edits on terminal proposals, unguarded `float()` 500s & missing child-to-project binding (`CIS-AUD-0037`), and `with get_db_connection()` leaks in `metrics.py`/`proposals.py` (`CIS-AUD-0027`).

## `machines_infrastructure` (`9/9` files reviewed at `L3+`)
- **Linked Findings**: `CIS-AUD-0001`, `CIS-AUD-0039`
- **Assessment**: `network_security.py` IPv4-mapped IPv6 pinning and `RejectPolicy()` in `hardware_probe.py` are solid. Key defects: **`CRITICAL`** `%ENV_VAR%` expansion in `probe_remote_ssh` leaking `QC_SECRET_KEY`/`QC_ADMIN_PASSWORD` + missing `validate_probe_target` (`CIS-AUD-0001`), and fake local-only remote capability verification + hardcoded 4-node sync allowlist in `infrastructure.py` (`CIS-AUD-0039`).

## `observatory` (`9/9` files reviewed at `L3+`)
- **Linked Findings**: `CIS-AUD-0038`
- **Assessment**: Isolated daemon loop with zero secret leaks in exports. Key defects: `settings.database_path` `AttributeError` disabling all DB/WAL bloat telemetry + Win32 `OpenProcess` handle leak, unresolvable `NULL`-rewritten `controller-local` alerts & duplicate alert storms after acknowledgement, wrong SQL task statuses (`queued=0`) & `'T'` timestamp skew (`CIS-AUD-0038`), and missing `csrf_token` breaking UI alert acknowledgement (`CIS-AUD-0030`).

## `artifacts_deliverables` (`8/8` files reviewed at `L3+`)
- **Linked Findings**: `CIS-AUD-0004`, `CIS-AUD-0028`
- **Assessment**: Atomic temp-file CAS writes and strict download CSP headers. Key defects: **`CRITICAL`** worker `node:*` / `operator*` global bypass (`CIS-AUD-0002`), **`CRITICAL`** cross-tenant private/revoked artifact hijack & foreign task injection on SSR POST routes (`CIS-AUD-0004`), `artifacts_fts MATCH` HTTP 500 on `'report.pdf'` (`CIS-AUD-0028`), and project-wide `review_deliverable` fallback (`CIS-AUD-0037`).

## `inference_routing` (`8/8` files reviewed at `L3+`)
- **Linked Findings**: `CIS-AUD-0008`, `CIS-AUD-0009`, `CIS-AUD-0031`, `CIS-AUD-0033`
- **Assessment**: `WorkerOllamaProvider` properly enforces worker provenance (`AUD-04`). Key defects: port `8091` self-block breaking `qc_gpu_worker` status/cancel (`CIS-AUD-0008`), policy-rejected backends saved `is_active=1` & called via raw unpinned `requests.post` (`CIS-AUD-0009`), cross-project context leak in standalone chat (`CIS-AUD-0031`), and missing `'model'` / non-standard OpenAI keys + model-blind `verify_node_model_capability` (`CIS-AUD-0033`).

## `paged_kv` (`8/8` files reviewed at `L3+`)
- **Linked Findings**: `CIS-AUD-0025`
- **Assessment**: Split reality: disconnected ASCII simulation sidecar on controller (`QC_PAGED_KV_ENABLED=false`, `kv_cache_pages` table has 0 prod callers), partially real prefix router in `qc_gpu_worker`, and 100% unwired `PyTorchPagedKVAdapter`. Disk-quota eviction crashes subsequent prefix matches with `ValueError`, and `remove_branch` deletes shared ancestors (`CIS-AUD-0025`).

## `pipeline_parallel` (`7/7` files reviewed at `L3+`)
- **Linked Findings**: `CIS-AUD-0026`
- **Assessment**: 100% disconnected from live inference. `get_active_pipeline_topologies()` crashes on `SELECT id... FROM pipeline_cluster_stages` (`no such column: id`) and silently returns hardcoded synthetic JSON; UI outputs non-existent `stage1_worker.py` CLI commands; `Stage1SocketServer` has hardcoded HMAC key, unsigned egress, single-thread accept DoS, 60s replay reset, `float16` `OverflowError`, and 2D mask causal bypass (`CIS-AUD-0026`).

## `web_ui` (`5/7` files reviewed at `L3+`)
- **Linked Findings**: `CIS-AUD-0030`
- **Assessment**: Batch-1 `AUD-0038` escaping fixes in `chat.html` & `observatory.html` verified intact. Newly uncovered UI contract breaks across `/observatory` (missing `csrf_token`), `/projects/{id}` (404 promote URL), `/knowledge` (no-op create modal), `/tasks` (ignored `?status=`), and missing `current_user` topbars (`CIS-AUD-0030`), plus stored XSS in `research/index.html` (`CIS-AUD-0011`).

## `qc_gpu_worker` (`6/6` files reviewed at `L3+`)
- **Linked Findings**: `CIS-AUD-0020`
- **Assessment**: Clean GGUF SHA-256 identity binding and schema grammar compiler (`schema_constraints.py`, `vram_planner.py`). Key defects: `RadixSlotRouter` lacks busy-slot tracking (slot-0 stampede & mid-stream cross-tenant `/slots/0?action=erase`), unsynchronized `/v1/models/switch`, hardcoded `default_tenant` on `/api/generate`, and fabricated `45.0 ms` `mark_stopped()` fallback (`CIS-AUD-0020`).

## `studio_verifier` (`6/6` files reviewed at `L3+`)
- **Linked Findings**: `CIS-AUD-0007`
- **Assessment**: Strong SHA-256 grant/bundle digests, undermined by caller-controlled `sandbox_host` SSH SSRF + `AutoAddPolicy` + `key_hex` receipt-secret exfiltration + Paramiko socket leak (`CIS-AUD-0007`), workspace confinement bypass (`CIS-AUD-0006`), JSON holdout 3-tuple unpack crash & multi-file `unittest` count failure (`CIS-AUD-0022`), non-atomic apply wiping rollback snapshots (`CIS-AUD-0021`), and outbound SSH on `GET /studio` (`CIS-AUD-0040`).

## `service_deployment` (`0/5` files reviewed at `L3+`)
- **Linked Findings**: None (verified clean or tooling/config)
- **Assessment**: Deployment manifests (`qwen-collective-service.xml` runs controller as Windows `LocalSystem`, amplifying `CIS-AUD-0003` impact; `qwen-worker.service` targets Linux where `CIS-AUD-0019` breaks Class B tasks).

## `work_mode` (`5/5` files reviewed at `L3+`)
- **Linked Findings**: `CIS-AUD-0003`, `CIS-AUD-0006`
- **Assessment**: Clean DAG topological compiler, critically undermined by **`CRITICAL`** Tier-1 unsandboxed controller-host RCE via `workspace_write_file` + `python -m pytest` (`CIS-AUD-0003`), `<repo>/app` confinement bypass (`CIS-AUD-0006`), worker token access (`CIS-AUD-0002`), concurrent `/advance` double-execution (`CIS-AUD-0021`), broken `create_deliverable(title=...)` kwargs (`CIS-AUD-0022`), and task-key-only approval reuse + wiped post-write lease globs (`CIS-AUD-0035`).

## `file_ingestion` (`4/4` files reviewed at `L3+`)
- **Linked Findings**: `CIS-AUD-0036`
- **Assessment**: `defusedxml` XXE defenses and `_fts_safe_query` verified solid. Uncovered RTF UTF-16 surrogate `UnicodeEncodeError` 500 crash, spoofed ZIP central-directory header decompression bomb via `zf.read()`, and `delete_ingested_file` leaving CAS blobs & active Working Memory epistemic items (`CIS-AUD-0036`), plus `/api/v1/files/upload` capped at 10 MB instead of 26 MiB (`CIS-AUD-0015`).

## `standing_watch` (`4/4` files reviewed at `L3+`)
- **Linked Findings**: `CIS-AUD-0035`
- **Assessment**: `defusedxml` (`AUD-0015`) and `SecureFetcher` IP pinning verified intact. Uncovered `local_directory` confinement bypass (`CIS-AUD-0006`), worker token access (`CIS-AUD-0002`), no-op `trigger_work_session`, and `_local_ssrf_fetch` HTTPS->HTTP redirect downgrade (`CIS-AUD-0035`).

## `auth_security` (`3/3` files reviewed at `L3+`)
- **Linked Findings**: `CIS-AUD-0002`, `CIS-AUD-0015`, `CIS-AUD-0029`
- **Assessment**: Strong session HMAC, PBKDF2/bcrypt password hashing, and `/login` rate limiter in `app/auth.py` / `routes/auth.py`, bypassed by 61-route worker Bearer acceptance (`CIS-AUD-0002`), unthrottled `== settings.admin_password` checks (`CIS-AUD-0029`), and swallowed `PayloadTooLargeError` on chunked streams (`CIS-AUD-0015`).

## `worker_leases` (`2/2` files reviewed at `L3+`)
- **Linked Findings**: `CIS-AUD-0018`
- **Assessment**: Split-transaction task double-claim in `lease_task_for_worker`, unincremented `attempt_count=1` disabling F-10 retry fencing, `lease_id=None` completion/artifact ride-along, expired-lease resurrection in `record_worker_heartbeat` (`CIS-AUD-0018`), and leasing of paused/cancelled project tasks (`CIS-AUD-0037`).

## `legacy_vps_worker` (`1/1` files reviewed at `L3+`)
- **Linked Findings**: None (verified clean or tooling/config)
- **Assessment**: Standalone 3-route worker (`worker/vps_worker.py`) enforces constant-time 32+ char Bearer auth (`hmac.compare_digest`) and loopback Ollama forwarding; superseded by `vps_agent/`.

## `root_misc` (`0/1` files reviewed at `L3+`)
- **Linked Findings**: None (verified clean or tooling/config)
- **Assessment**:  Packaging/configuration metadata (`requirements*.txt`, etc.) indexed at `L1`.
