# CONFIGURATION, FEATURE FLAG & ENVIRONMENT REGISTRY

> Indexed Commit `baf7c0f3d06a` (`feature/collective-skills-s1`) · Generated `2026-12-16T01:41:37.828560+00:00` · Authoritative data: `docs/codebase-intelligence/data/*.jsonl` & `index.sqlite`

> [!CAUTION]
> Zero live secrets or `.env` values are read or stored by CIS. Sensitive keys automatically display `<REDACTED_SENSITIVE_DEFAULT>`.

| Kind | Name | Defined At | Default (Sanitized) | Required | Consumers | Routes | Behavioral Impact |
|---|---|---|---|---|---:|---:|---|
| `cli_arg` | `app/services/backup.py:--admin-password` | `app/services/backup.py:1171` | `<REDACTED_SENSITIVE_DEFAULT>` | `optional` | 1 | 0 | — |
| `cli_arg` | `app/services/backup.py:--allow-production-overwrite` | `app/services/backup.py:1168` | `—` | `optional` | 1 | 0 | — |
| `cli_arg` | `app/services/backup.py:--backup-dir` | `app/services/backup.py:1153` | `None` | `optional` | 1 | 0 | — |
| `cli_arg` | `app/services/backup.py:--comment` | `app/services/backup.py:1149` | `` | `optional` | 1 | 0 | — |
| `cli_arg` | `app/services/backup.py:--data-dir` | `app/services/backup.py:1147` | `None` | `optional` | 1 | 0 | — |
| `cli_arg` | `app/services/backup.py:--dry-run` | `app/services/backup.py:1167` | `—` | `optional` | 1 | 0 | — |
| `cli_arg` | `app/services/backup.py:--operator-id` | `app/services/backup.py:1148` | `operator` | `optional` | 2 | 0 | — |
| `cli_arg` | `app/services/backup.py:--output-dir` | `app/services/backup.py:1146` | `None` | `optional` | 1 | 0 | — |
| `cli_arg` | `app/services/backup.py:--session-token` | `app/services/backup.py:1170` | `<REDACTED_SENSITIVE_DEFAULT>` | `optional` | 1 | 0 | — |
| `cli_arg` | `app/services/backup.py:--target-dir` | `app/services/backup.py:1166` | `—` | `required` | 1 | 0 | — |
| `cli_arg` | `qc_gpu_worker/__main__.py:--engine-port` | `qc_gpu_worker/__main__.py:55` | `int(os.getenv('QC_GPU_ENGINE_PORT', '8092'))` | `optional` | 1 | 0 | — |
| `cli_arg` | `qc_gpu_worker/__main__.py:--host` | `qc_gpu_worker/__main__.py:53` | `os.getenv('QC_GPU_WORKER_HOST', '127.0.0.1')` | `optional` | 1 | 0 | — |
| `cli_arg` | `qc_gpu_worker/__main__.py:--model` | `qc_gpu_worker/__main__.py:56` | `os.getenv('QC_GPU_DEFAULT_MODEL', 'qwen2.5:1.5b')` | `optional` | 1 | 0 | — |
| `cli_arg` | `qc_gpu_worker/__main__.py:--port` | `qc_gpu_worker/__main__.py:54` | `int(os.getenv('QC_GPU_WORKER_PORT', '8091'))` | `optional` | 1 | 0 | — |
| `cli_arg` | `qc_gpu_worker/__main__.py:--runtime-dir` | `qc_gpu_worker/__main__.py:59` | `os.getenv('QC_GPU_RUNTIME_DIR', str(Path.home() / '.qwen-collective' / 'gpu_worker_data'))` | `optional` | 1 | 0 | — |
| `cli_arg` | `qc_gpu_worker/__main__.py:--slot-ctx` | `qc_gpu_worker/__main__.py:58` | `int(os.getenv('QC_GPU_PER_SLOT_CTX', '2048'))` | `optional` | 1 | 0 | — |
| `cli_arg` | `qc_gpu_worker/__main__.py:--slots` | `qc_gpu_worker/__main__.py:57` | `int(os.getenv('QC_GPU_PARALLEL_SLOTS', '4'))` | `optional` | 1 | 0 | — |
| `cli_arg` | `scripts/build_retrieval_worker.py:--output` | `scripts/build_retrieval_worker.py:54` | `—` | `required` | 1 | 0 | — |
| `cli_arg` | `scripts/compact_runaway_bloat.py:--backup-dir` | `scripts/compact_runaway_bloat.py:306` | `None` | `optional` | 1 | 0 | — |
| `cli_arg` | `scripts/compact_runaway_bloat.py:--db` | `scripts/compact_runaway_bloat.py:304` | `—` | `required` | 1 | 0 | — |
| `cli_arg` | `scripts/compact_runaway_bloat.py:--execute` | `scripts/compact_runaway_bloat.py:308` | `—` | `optional` | 1 | 0 | — |
| `cli_arg` | `scripts/compact_runaway_bloat.py:--run-id` | `scripts/compact_runaway_bloat.py:305` | `run-a6f628f88c7e` | `optional` | 1 | 0 | — |
| `cli_arg` | `scripts/compact_runaway_bloat.py:--skip-backup` | `scripts/compact_runaway_bloat.py:307` | `—` | `optional` | 1 | 0 | — |
| `cli_arg` | `scripts/qwen-sandbox-runner.py:--entrypoint` | `scripts/qwen-sandbox-runner.py:118` | `—` | `required` | 1 | 0 | — |
| `cli_arg` | `scripts/qwen-sandbox-runner.py:--memory-mb` | `scripts/qwen-sandbox-runner.py:119` | `256` | `optional` | 1 | 0 | — |
| `cli_arg` | `scripts/qwen-sandbox-runner.py:--tasks-max` | `scripts/qwen-sandbox-runner.py:120` | `32` | `optional` | 1 | 0 | — |
| `cli_arg` | `scripts/qwen-sandbox-runner.py:--timeout` | `scripts/qwen-sandbox-runner.py:121` | `300` | `optional` | 1 | 0 | — |
| `cli_arg` | `scripts/qwen-sandbox-runner.py:--workspace` | `scripts/qwen-sandbox-runner.py:117` | `—` | `required` | 1 | 0 | — |
| `cli_arg` | `tools/export_s221_rehearsal_evidence.py:--allow-dirty-worktree` | `tools/export_s221_rehearsal_evidence.py:382` | `—` | `optional` | 1 | 0 | — |
| `cli_arg` | `tools/export_s221_rehearsal_evidence.py:--export-dir` | `tools/export_s221_rehearsal_evidence.py:380` | `DEFAULT_EXPORT_DIR` | `optional` | 1 | 0 | — |
| `cli_arg` | `tools/export_s221_rehearsal_evidence.py:--verify-from-published-jsonl` | `tools/export_s221_rehearsal_evidence.py:381` | `—` | `optional` | 1 | 0 | — |
| `cli_arg` | `tools/run_s2_benchmark_resumable.py:--allow-dirty-preflight` | `tools/run_s2_benchmark_resumable.py:778` | `—` | `optional` | 1 | 0 | — |
| `cli_arg` | `tools/run_s2_benchmark_resumable.py:--authorize-scored-480-execution` | `tools/run_s2_benchmark_resumable.py:817` | `—` | `optional` | 1 | 0 | — |
| `cli_arg` | `tools/run_s2_benchmark_resumable.py:--dry-run-validate` | `tools/run_s2_benchmark_resumable.py:773` | `—` | `optional` | 1 | 0 | — |
| `cli_arg` | `tools/run_s2_benchmark_resumable.py:--experiment-id` | `tools/run_s2_benchmark_resumable.py:799` | `None` | `optional` | 1 | 0 | — |
| `cli_arg` | `tools/run_s2_benchmark_resumable.py:--max-trials-this-invocation` | `tools/run_s2_benchmark_resumable.py:805` | `None` | `optional` | 1 | 0 | — |
| `cli_arg` | `tools/run_s2_benchmark_resumable.py:--output-dir` | `tools/run_s2_benchmark_resumable.py:783` | `None` | `optional` | 1 | 0 | — |
| `cli_arg` | `tools/run_s2_benchmark_resumable.py:--resume` | `tools/run_s2_benchmark_resumable.py:789` | `—` | `optional` | 1 | 0 | — |
| `cli_arg` | `tools/run_s2_benchmark_resumable.py:--simulate-pre-inference-outage-at-row` | `tools/run_s2_benchmark_resumable.py:811` | `None` | `optional` | 1 | 0 | — |
| `cli_arg` | `tools/run_s2_benchmark_resumable.py:--synthetic-rehearsal` | `tools/run_s2_benchmark_resumable.py:794` | `—` | `optional` | 1 | 0 | — |
| `cli_arg` | `tools/run_s2_smoke_test.py:--model` | `tools/run_s2_smoke_test.py:381` | `qwen2.5:3b` | `optional` | 1 | 0 | — |
| `cli_arg` | `tools/run_s2_smoke_test.py:--output-dir` | `tools/run_s2_smoke_test.py:380` | `—` | `required` | 1 | 0 | — |
| `cli_arg` | `tools/run_s2_smoke_test.py:--seed` | `tools/run_s2_smoke_test.py:382` | `202601` | `optional` | 1 | 0 | — |
| `cli_arg` | `vps_agent/__main__.py:--once` | `vps_agent/__main__.py:65` | `—` | `optional` | 1 | 0 | — |
| `cli_arg` | `vps_agent/__main__.py:--validate` | `vps_agent/__main__.py:70` | `—` | `optional` | 1 | 0 | — |
| `cli_arg` | `vps_agent/__main__.py:--version` | `vps_agent/__main__.py:75` | `—` | `optional` | 1 | 0 | — |
| `cli_arg` | `vps_agent/__main__.py:-c` | `vps_agent/__main__.py:58` | `None` | `optional` | 1 | 0 | — |
| `env_var` | `ARTIFACTS_DIR` | `docs/remediation/evidence/verify_worker_upload.py:29` | `—` | `optional` | 1 | 0 | — |
| `env_var` | `CIS_TEST_CANARY_SECRET` | `docs/code-audit/intelligence-driven-2026-12-08-0442/raw/verify_cis_findings.py:30` | `—` | `optional` | 1 | 0 | — |
| `env_var` | `DATABASE_PATH` | `docs/remediation/evidence/verify_worker_upload.py:27` | `—` | `optional` | 1 | 0 | — |
| `env_var` | `EVIDENCE_DIR` | `docs/remediation/evidence/verify_worker_upload.py:28` | `—` | `optional` | 1 | 0 | — |
| `env_var` | `LANG` | `scripts/qwen-sandbox-runner.py:140` | `C.UTF-8` | `optional` | 1 | 0 | — |
| `env_var` | `PAGED_KV_STORAGE_KEY` | `app/services/inference.py:68` | `` | `optional` | 3 | 4 | — |
| `env_var` | `PYTEST_CURRENT_TEST` | `vps_agent/executor.py:687` | `—` | `optional` | 2 | 0 | — |
| `env_var` | `QC_ADMIN_PASSWORD` | `app/config.py:29` | `<REDACTED_SENSITIVE_DEFAULT>` | `required_in_production` | 3 | 0 | Bootstraps/rotates default `admin` PBKDF2 password hash on startup and authorizes `Bearer <admin_password>` API calls. |
| `env_var` | `QC_ALLOWED_TEST_WORKSPACE` | `scripts/qwen-sandbox-runner.py:66` | `—` | `optional` | 1 | 0 | — |
| `env_var` | `QC_ALLOWED_WORKSPACE_ROOTS` | `app/config.py:36` | `` | `optional` | 4 | 6 | Restricts host filesystem directories eligible for Software Studio & workspace coding leases. |
| `env_var` | `QC_ALLOW_ALT_ISOLATION` | `vps_agent/executor.py:671` | `—` | `optional` | 1 | 0 | — |
| `env_var` | `QC_ALLOW_PUBLIC_BIND` | `worker/vps_worker.py:58` | `0` | `optional` | 1 | 0 | Safety override required before `vps_worker` binds `0.0.0.0` / `::`. |
| `env_var` | `QC_ALLOW_SUBPROCESS_FALLBACK` | `vps_agent/executor.py:687` | `—` | `optional` | 2 | 0 | — |
| `env_var` | `QC_ALLOW_UNCONTAINED_TEST_DOUBLE` | `app/services/orchestration/protected_repo_verifier.py:201` | `—` | `optional` | 1 | 0 | — |
| `env_var` | `QC_ALLOW_WEB_FETCH` | `vps_agent/config.py:333` | `0` | `optional` | 2 | 0 | — |
| `env_var` | `QC_APP_NAME` | `.env.example:2` | `Qwen Collective` | `optional` | 0 | 0 | — |
| `env_var` | `QC_APP_VERSION` | `app/config.py:20` | `__version__` | `optional` | 2 | 0 | — |
| `env_var` | `QC_AUTH_TOKEN` | `worker/vps_worker.py:55` | `—` | `required_in_production` | 3 | 0 | — |
| `env_var` | `QC_CONFIG_FILE` | `app/config.py:9` | `C:\Users\Matt C\.qwen-collective\qwen-collective.env` | `optional` | 5 | 0 | — |
| `env_var` | `QC_CONTROLLER_URL` | `vps_agent/config.py:30` | `https://desktop-44h6qvp.tailb5d90b.ts.net` | `optional` | 2 | 0 | — |
| `env_var` | `QC_CUDA_DLL_DIR` | `qc_gpu_worker/vram_planner.py:140` | `` | `optional` | 1 | 1 | — |
| `env_var` | `QC_DATA_DIR` | `app/config.py:25` | `./data` | `optional` | 20 | 0 | Redirects all SQLite (`qwen_collective.db`), CAS artifacts, Markdown knowledge vault, evidence, and workspaces to a custom directory. |
| `env_var` | `QC_DEV_RELOAD` | `app/main.py:223` | `0` | `optional` | 1 | 0 | Development-only toggle enabling `uvicorn` auto-reload when `QC_ENV=development`. |
| `env_var` | `QC_ENROLLMENT_TOKEN` | `vps_agent/config.py:35` | `<REDACTED_SENSITIVE_DEFAULT>` | `optional` | 2 | 0 | — |
| `env_var` | `QC_ENV` | `app/config.py:32` | `production` | `optional` | 6 | 0 | Deployment mode (`development` vs `production`): enables fail-closed startup secret/password length enforcement and forbids `uvicorn --reload`. |
| `env_var` | `QC_GIT_REVISION` | `app/main.py:180` | `—` | `optional` | 1 | 2 | Overrides runtime Git SHA reported by `/health` and `/api/v1/health`. |
| `env_var` | `QC_GPU_DEFAULT_MODEL` | `qc_gpu_worker/__main__.py:56` | `qwen2.5:1.5b` | `optional` | 2 | 0 | — |
| `env_var` | `QC_GPU_ENGINE_PORT` | `qc_gpu_worker/__main__.py:55` | `8092` | `optional` | 1 | 0 | — |
| `env_var` | `QC_GPU_PARALLEL_SLOTS` | `qc_gpu_worker/__main__.py:57` | `4` | `optional` | 1 | 0 | — |
| `env_var` | `QC_GPU_PER_SLOT_CTX` | `qc_gpu_worker/__main__.py:58` | `2048` | `optional` | 1 | 0 | — |
| `env_var` | `QC_GPU_RUNTIME_DIR` | `qc_gpu_worker/__main__.py:61` | `str(Path.home() / '.qwen-collective' / 'gpu_worker_data')` | `optional` | 1 | 0 | — |
| `env_var` | `QC_GPU_WORKER_HOST` | `qc_gpu_worker/__main__.py:53` | `127.0.0.1` | `optional` | 1 | 0 | — |
| `env_var` | `QC_GPU_WORKER_PORT` | `qc_gpu_worker/__main__.py:54` | `8091` | `optional` | 1 | 0 | — |
| `env_var` | `QC_GPU_WORKER_URL` | `app/services/inference.py:811` | `http://127.0.0.1:8091` | `optional` | 2 | 3 | — |
| `env_var` | `QC_HEARTBEAT_INTERVAL` | `vps_agent/config.py:39` | `15` | `optional` | 2 | 0 | — |
| `env_var` | `QC_HOST` | `app/config.py:21` | `127.0.0.1` | `optional` | 1 | 0 | — |
| `env_var` | `QC_KNOWN_HOSTS_PATH` | `service/qwen-collective-service.xml:21` | `C:\Users\Matt C\.ssh\known_hosts` | `optional` | 1 | 2 | Custom `known_hosts` file path used by SSH hardware probes (`app/services/hardware_probe.py`). |
| `env_var` | `QC_LAPTOP_VERIFIER_REHEARSAL` | `docs/verified-work/rehearsal/run_laptop_verifier_tests.py:6` | `—` | `optional` | 2 | 0 | — |
| `env_var` | `QC_LEASE_DURATION` | `vps_agent/config.py:40` | `300` | `optional` | 2 | 0 | — |
| `env_var` | `QC_LLAMA_SERVER_BIN` | `qc_gpu_worker/vram_planner.py:121` | `` | `optional` | 1 | 1 | — |
| `env_var` | `QC_LOG_LEVEL` | `.env.example:9` | `INFO` | `optional` | 1 | 0 | — |
| `env_var` | `QC_MAX_AUTH_BACKOFF_SECONDS` | `vps_agent/__main__.py:195` | `900.0` | `optional` | 1 | 0 | — |
| `env_var` | `QC_MAX_CONCURRENT_JOBS` | `vps_agent/config.py:44` | `1` | `optional` | 2 | 0 | — |
| `env_var` | `QC_OLLAMA_MODELS_DIR` | `qc_gpu_worker/vram_planner.py:162` | `` | `optional` | 1 | 2 | — |
| `env_var` | `QC_OLLAMA_URL` | `vps_agent/executor.py:433` | `http://127.0.0.1:11434` | `optional` | 1 | 0 | — |
| `env_var` | `QC_OPERATOR_HOME` | `qc_gpu_worker/vram_planner.py:92` | `` | `optional` | 1 | 0 | — |
| `env_var` | `QC_ORCHESTRATOR_ENABLED` | `app/config.py:35` | `0` | `optional` | 2 | 0 | Feature gate: controls whether the Project Orchestrator background engine loop starts during FastAPI lifespan (`app/main.py:49`). |
| `env_var` | `QC_PAGED_KV_BLOCK_SIZE` | `app/services/inference.py:74` | `16` | `optional` | 1 | 4 | — |
| `env_var` | `QC_PAGED_KV_ENABLED` | `app/services/inference.py:30` | `false` | `optional` | 1 | 4 | — |
| `env_var` | `QC_PAGED_KV_MAX_RAM_BLOCKS` | `app/services/inference.py:73` | `128` | `optional` | 1 | 4 | — |
| `env_var` | `QC_PAGED_KV_ON_ERROR` | `app/services/inference.py:36` | `fail_closed` | `optional` | 1 | 0 | — |
| `env_var` | `QC_PAGED_KV_STORAGE_KEY` | `app/services/inference.py:68` | `` | `optional` | 2 | 4 | — |
| `env_var` | `QC_PIPELINE_STAGE_SECRET` | `app/services/pipeline_parallel/pytorch_split_engine.py:159` | `—` | `optional` | 2 | 0 | — |
| `env_var` | `QC_POLL_INTERVAL` | `vps_agent/config.py:38` | `5` | `optional` | 2 | 0 | — |
| `env_var` | `QC_PORT` | `app/config.py:22` | `8000` | `optional` | 1 | 0 | — |
| `env_var` | `QC_QWEN25_TOKENIZER_JSON` | `app/services/orchestration/context_manager.py:252` | `<REDACTED_SENSITIVE_DEFAULT>` | `optional` | 1 | 0 | — |
| `env_var` | `QC_REVOKED_SKILLS` | `app/services/orchestration/skill_registry.py:67` | `` | `optional` | 1 | 0 | — |
| `env_var` | `QC_SANDBOX_RUNNER` | `vps_agent/executor.py:662` | `—` | `optional` | 2 | 0 | — |
| `env_var` | `QC_SANDBOX_SSH_KEY_PATH` | `app/services/orchestration/software_studio.py:855` | `` | `optional` | 1 | 3 | — |
| `env_var` | `QC_SCRIPT_AUTHORIZATION_ENABLED` | `app/services/orchestration/script_authorization.py:35` | `—` | `optional` | 2 | 2 | — |
| `env_var` | `QC_SECRET_KEY` | `app/config.py:28` | `<REDACTED_SENSITIVE_DEFAULT>` | `required_in_production` | 4 | 0 | HMAC-SHA256 signing key for `qc_session` cookies and deterministic CSRF tokens (>=32 chars required in production). |
| `env_var` | `QC_SESSION_EXPIRE_HOURS` | `app/config.py:30` | `72` | `optional` | 1 | 0 | Controls `verify_session_token` server-side token max-age (default 72h). |
| `env_var` | `QC_SKILLS_MODE` | `app/services/orchestration/skill_registry.py:55` | `off` | `optional` | 1 | 0 | — |
| `env_var` | `QC_STUDIO_ALLOWED_SANDBOX_HOSTS` | `app/services/orchestration/software_studio.py:817` | `` | `optional` | 1 | 3 | — |
| `env_var` | `QC_TASK_TIMEOUT` | `vps_agent/config.py:43` | `600` | `optional` | 2 | 0 | — |
| `env_var` | `QC_TEST_CONNECT_DELAY_MS` | `vps_agent/executor.py:203` | `0` | `optional` | 1 | 2 | — |
| `env_var` | `QC_VERIFIER_HOLDOUT_ROOTS` | `app/services/orchestration/protected_repo_verifier.py:129` | `` | `optional` | 2 | 1 | — |
| `env_var` | `QC_VERIFIER_OUTPUT_DIR` | `docs/verified-work/rehearsal/run_native_canary_json_io.py:41` | `—` | `optional` | 2 | 0 | — |
| `env_var` | `QC_VERIFIER_REHEARSAL_BATCH` | `docs/verified-work/rehearsal/run_laptop_verifier_tests.py:7` | `—` | `optional` | 3 | 0 | — |
| `env_var` | `QC_VERIFIER_TRANSPORT_SCRIPT` | `docs/verified-work/rehearsal/run_laptop_verifier_tests.py:9` | `—` | `optional` | 2 | 0 | — |
| `env_var` | `QC_WORKER_ALLOW_SCRIPT_EXECUTION` | `vps_agent/config.py:51` | `0` | `optional` | 2 | 0 | — |
| `env_var` | `QC_WORKER_ALLOW_WEB_FETCH` | `vps_agent/config.py:332` | `—` | `optional` | 2 | 0 | — |
| `env_var` | `QC_WORKER_DATA_DIR` | `vps_agent/config.py:20` | `/opt/qwen-collective/data` | `optional` | 2 | 0 | — |
| `env_var` | `QC_WORKER_HOST` | `worker/vps_worker.py:59` | `127.0.0.1` | `optional` | 1 | 0 | — |
| `env_var` | `QC_WORKER_ID` | `vps_agent/config.py:31` | `qwen-vps` | `optional` | 2 | 0 | — |
| `env_var` | `QC_WORKER_NAME` | `vps_agent/config.py:32` | `Qwen VPS Execution Worker` | `optional` | 2 | 0 | — |
| `env_var` | `QC_WORKER_PORT` | `worker/vps_worker.py:57` | `8081` | `optional` | 1 | 0 | — |
| `env_var` | `QC_WORKER_ROLE` | `vps_agent/config.py:33` | `vps_worker` | `optional` | 2 | 0 | — |
| `env_var` | `QC_WORKER_TOKEN` | `vps_agent/config.py:34` | `<REDACTED_SENSITIVE_DEFAULT>` | `optional` | 2 | 0 | — |
| `env_var` | `QC_WORKER_TOKEN_FILE` | `vps_agent/config.py:62` | `<REDACTED_SENSITIVE_DEFAULT>` | `optional` | 1 | 0 | — |
| `env_var` | `QC_WORKER_WORKSPACE_DIR` | `vps_agent/executor.py:1046` | `—` | `optional` | 1 | 0 | — |
| `settings_field` | `settings.admin_password` | `app/config.py:29` | `<REDACTED_SENSITIVE_DEFAULT>` | `optional` | 6 | 108 | Enforced in validate_production_settings() |
| `settings_field` | `settings.allowed_workspace_roots` | `app/config.py:36` | `Field(default_factory=lambda: os.getenv('QC_ALLOWED_WORKSPACE_ROOTS', ''))` | `optional` | 0 | 0 | — |
| `settings_field` | `settings.app_name` | `app/config.py:19` | `Qwen Collective` | `optional` | 4 | 2 | — |
| `settings_field` | `settings.app_version` | `app/config.py:20` | `Field(default_factory=lambda: os.getenv('QC_APP_VERSION', __version__))` | `optional` | 3 | 2 | — |
| `settings_field` | `settings.artifacts_dir` | `app/config.py:54` | `derived_from_data_dir:artifacts_dir` | `optional` | 4 | 1 | — |
| `settings_field` | `settings.data_dir` | `app/config.py:25` | `Path(os.getenv('QC_DATA_DIR', './data')).resolve()` | `optional` | 38 | 25 | — |
| `settings_field` | `settings.db_path` | `app/config.py:40` | `derived_from_data_dir:db_path` | `optional` | 17 | 125 | — |
| `settings_field` | `settings.environment` | `app/config.py:32` | `os.getenv('QC_ENV', 'development').lower()` | `optional` | 4 | 5 | — |
| `settings_field` | `settings.evidence_dir` | `app/config.py:48` | `derived_from_data_dir:evidence_dir` | `optional` | 11 | 3 | — |
| `settings_field` | `settings.host` | `app/config.py:21` | `os.getenv('QC_HOST', '127.0.0.1')` | `optional` | 4 | 2 | — |
| `settings_field` | `settings.knowledge_dir` | `app/config.py:44` | `derived_from_data_dir:knowledge_dir` | `optional` | 19 | 13 | — |
| `settings_field` | `settings.orchestrator_enabled` | `app/config.py:35` | `os.getenv('QC_ORCHESTRATOR_ENABLED', '0').lower() in ('1', 'true', 'yes')` | `optional` | 2 | 0 | — |
| `settings_field` | `settings.port` | `app/config.py:22` | `int(os.getenv('QC_PORT', '8000'))` | `optional` | 4 | 2 | — |
| `settings_field` | `settings.secret_key` | `app/config.py:28` | `<REDACTED_SENSITIVE_DEFAULT>` | `optional` | 15 | 101 | Enforced in validate_production_settings() |
| `settings_field` | `settings.session_expire_hours` | `app/config.py:30` | `int(os.getenv('QC_SESSION_EXPIRE_HOURS', '72'))` | `optional` | 1 | 94 | — |
| `settings_field` | `settings.workspaces_dir` | `app/config.py:62` | `derived_from_data_dir:workspaces_dir` | `optional` | 2 | 6 | — |
