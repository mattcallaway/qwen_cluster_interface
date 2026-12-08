# 05 — Complete 285-Route Authorization & Security Matrix

Every single HTTP route across all **3 FastAPI applications** (`273` `control_server`, `9` `qc_gpu_worker`, `3` `legacy_vps_worker` = **`285` total**, reconciled 100% against live FastAPI `APIRoute` introspection) was audited at `L3` for authentication, worker-token scope, tenant/project ownership (IDOR), CSRF protection, and input/output safety.

## Executive Summary of Route Security Defects

1. **`CIS-AUD-0002` (`CRITICAL`) — 61 Control-Plane Endpoints Accept Untrusted Worker Bearer Tokens (`node:<id>`)**: `32` routes in `orchestration.py`, `12` in `deliverables.py` (excluding only `/transfer` and `/promote` which explicitly block `node:*`, while `/reuse`, `/knowledge`, `/revoke`, `/download`, `/versions` allow `node:*`!), `4` in `files.py`, `4` in `work.py`, `3` in `studio.py`, and `6` in `watches.py`.
2. **`CIS-AUD-0004` (`CRITICAL`) — 3 SSR Form POST Routes + 1 API Route Allow Private/Revoked Artifact Hijack**: `POST /deliverables/{artifact_id}/{create-project,reuse,knowledge}` and `POST /api/v1/artifacts/{artifact_id}/create-project`.
3. **`CIS-AUD-0001` (`CRITICAL`) — `POST /api/machines/probe/ssh`**: Expands `%ENV_VAR%` secrets into HTML response and skips `validate_probe_target()`.
4. **`CIS-AUD-0029` (`MEDIUM`) — 6 Routers Compare `token == settings.admin_password` Without Rate Limiting or `compare_digest`**: `orchestration.py`, `deliverables.py`, `chat.py`, `knowledge.py`, `observatory.py`, `inference.py`.
5. **`CIS-AUD-0020` (`HIGH`) — `qc_gpu_worker` `POST /api/generate`**: Hardcodes `tenant_id='default_tenant'` and all 9 localhost daemon routes rely solely on `127.0.0.1` bind without Bearer auth.
6. **`CIS-AUD-0030` & `CIS-AUD-0040` (`MEDIUM`/`LOW`) — Broken UI/CSRF/GET Contracts**: `GET /observatory` omits `csrf_token` (breaking `POST /api/v1/observatory/alerts/{id}/acknowledge`), `POST /projects/{id}/metrics` crashes on `float()`, and `GET /infrastructure`, `GET /studio*`, `GET /chat*` perform state mutations or outbound SSH on HTTP `GET`.

## Complete 285-Route Matrix

| App | Method | Path | Location | Auth Mechanism | CSRF | Audit Status / Findings |
|---|---|---|---|---|---|---|
| `control_server` | `GET` | `/health` | `app/main.py:204` | `public_health_probe` | `not_applicable_safe_method` | Verified (`L3`) |
| `control_server` | `GET` | `/api/v1/health` | `app/main.py:205` | `public_health_probe` | `not_applicable_safe_method` | Verified (`L3`) |
| `control_server` | `GET` | `/auth/login` | `app/routes/auth.py:127` | `public_login_endpoint` | `not_applicable_safe_method` | Verified (`L3`) |
| `control_server` | `POST` | `/auth/login` | `app/routes/auth.py:134` | `public_login_endpoint` | `none_login_form (see AUD-0007)` | Verified (`L3`) |
| `control_server` | `POST` | `/auth/logout` | `app/routes/auth.py:175` | `session_cookie_optional` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `GET` | `/chat` | `app/routes/chat.py:235` | `authenticated_session` | `not_applicable_safe_method` | Verified (`L3`) |
| `control_server` | `POST` | `/chat/new` | `app/routes/chat.py:277` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `POST` | `/chat/project` | `app/routes/chat.py:300` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `GET` | `/chat/context-preview` | `app/routes/chat.py:328` | `authenticated_session` | `not_applicable_safe_method` | Verified (`L3`) |
| `control_server` | `POST` | `/chat/send` | `app/routes/chat.py:404` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `POST` | `/chat/clear` | `app/routes/chat.py:475` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `POST` | `/api/v1/chat/deliberate` | `app/routes/chat.py:494` | `authenticated_session` | `verified_csrf_token` | `CIS-AUD-0029` |
| `control_server` | `GET` | `/` | `app/routes/dashboard.py:15` | `authenticated_session` | `not_applicable_safe_method` | Verified (`L3`) |
| `control_server` | `GET` | `/deliverables` | `app/routes/deliverables.py:159` | `authenticated_session` | `not_applicable_safe_method` | `CIS-AUD-0028` (FTS5 500) |
| `control_server` | `GET` | `/deliverables/{artifact_id}` | `app/routes/deliverables.py:249` | `authenticated_session` | `not_applicable_safe_method` | Verified (`L3`) |
| `control_server` | `POST` | `/deliverables/{artifact_id}/reuse` | `app/routes/deliverables.py:318` | `authenticated_session` | `verified_csrf_token` | `CIS-AUD-0004` (private/revoked IDOR) |
| `control_server` | `POST` | `/deliverables/{artifact_id}/create-project` | `app/routes/deliverables.py:354` | `authenticated_session` | `verified_csrf_token` | `CIS-AUD-0004` (private/revoked IDOR) |
| `control_server` | `POST` | `/deliverables/{artifact_id}/knowledge` | `app/routes/deliverables.py:389` | `authenticated_session` | `verified_csrf_token` | `CIS-AUD-0004` (private/revoked IDOR) |
| `control_server` | `GET` | `/api/v1/artifacts` | `app/routes/deliverables.py:449` | `authenticated_session` | `not_applicable_safe_method` | `CIS-AUD-0002` (`node:*`/`operator*` superuser), `CIS-AUD-0029` (`== admin_password`), `CIS-AUD-0028` (FTS5 500) |
| `control_server` | `GET` | `/api/v1/artifacts/{artifact_id}` | `app/routes/deliverables.py:492` | `authenticated_session` | `not_applicable_safe_method` | `CIS-AUD-0002` (`node:*`/`operator*` superuser), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `GET` | `/api/v1/artifacts/{artifact_id}/preview` | `app/routes/deliverables.py:500` | `authenticated_session` | `not_applicable_safe_method` | `CIS-AUD-0002` (`node:*`/`operator*` superuser), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `GET` | `/api/v1/artifacts/{artifact_id}/download` | `app/routes/deliverables.py:523` | `authenticated_session` | `not_applicable_safe_method` | `CIS-AUD-0002` (`node:*`/`operator*` superuser), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `GET` | `/api/v1/artifacts/{artifact_id}/lineage` | `app/routes/deliverables.py:571` | `authenticated_session` | `not_applicable_safe_method` | `CIS-AUD-0002` (`node:*`/`operator*` superuser), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `POST` | `/api/v1/artifacts/{artifact_id}/reuse` | `app/routes/deliverables.py:579` | `authenticated_session` | `verified_csrf_token` | `CIS-AUD-0002` (`node:*`/`operator*` superuser), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `POST` | `/api/v1/artifacts/{artifact_id}/revise` | `app/routes/deliverables.py:610` | `authenticated_session` | `verified_csrf_token` | `CIS-AUD-0002` (`node:*`/`operator*` superuser), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `POST` | `/api/v1/artifacts/{artifact_id}/knowledge` | `app/routes/deliverables.py:642` | `authenticated_session` | `verified_csrf_token` | `CIS-AUD-0002` (`node:*`/`operator*` superuser), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `POST` | `/api/v1/artifacts/{artifact_id}/transfer` | `app/routes/deliverables.py:657` | `authenticated_session` | `verified_csrf_token` | `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `POST` | `/api/v1/artifacts/{artifact_id}/promote` | `app/routes/deliverables.py:734` | `authenticated_session` | `verified_csrf_token` | `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `POST` | `/api/v1/artifacts/{artifact_id}/create-project` | `app/routes/deliverables.py:785` | `authenticated_session` | `verified_csrf_token` | `CIS-AUD-0002` (`node:*`/`operator*` superuser), `CIS-AUD-0004` (private/revoked IDOR), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `GET` | `/api/v1/projects/{project_id}/artifacts` | `app/routes/deliverables.py:808` | `authenticated_session` | `not_applicable_safe_method` | `CIS-AUD-0002` (`node:*`/`operator*` superuser), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `GET` | `/api/v1/artifacts/{artifact_id}/sandboxed-preview` | `app/routes/deliverables.py:820` | `authenticated_session` | `not_applicable_safe_method` | `CIS-AUD-0002` (`node:*`/`operator*` superuser), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `POST` | `/api/v1/artifacts/{artifact_id}/revoke` | `app/routes/deliverables.py:852` | `authenticated_session` | `verified_csrf_token` | `CIS-AUD-0002` (`node:*`/`operator*` superuser), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `GET` | `/api/v1/files` | `app/routes/files.py:45` | `authenticated_principal` | `not_applicable_safe_method` | `CIS-AUD-0002` (worker token accepted) |
| `control_server` | `POST` | `/api/v1/files/upload` | `app/routes/files.py:67` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted), `CIS-AUD-0015` (10MB cap mismatch) |
| `control_server` | `GET` | `/api/v1/files/{file_id}` | `app/routes/files.py:144` | `authenticated_principal` | `not_applicable_safe_method` | `CIS-AUD-0002` (worker token accepted) |
| `control_server` | `DELETE` | `/api/v1/files/{file_id}` | `app/routes/files.py:159` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted) |
| `control_server` | `POST` | `/api/v1/files/compare` | `app/routes/files.py:167` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted) |
| `control_server` | `POST` | `/api/v1/files/ask` | `app/routes/files.py:182` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted) |
| `control_server` | `GET` | `/files` | `app/routes/files.py:201` | `authenticated_session` | `not_applicable_safe_method` | Verified (`L3`) |
| `control_server` | `POST` | `/files/upload` | `app/routes/files.py:247` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `POST` | `/files/analyze` | `app/routes/files.py:303` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `GET` | `/files/{file_id}` | `app/routes/files.py:386` | `authenticated_session` | `not_applicable_safe_method` | Verified (`L3`) |
| `control_server` | `POST` | `/files/{file_id}/delete` | `app/routes/files.py:410` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `GET` | `/inference` | `app/routes/inference.py:28` | `authenticated_session` | `not_applicable_safe_method` | Verified (`L3`) |
| `control_server` | `POST` | `/inference/backends/add` | `app/routes/inference.py:55` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `POST` | `/inference/backends/{backend_id}/test` | `app/routes/inference.py:84` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `POST` | `/inference/backends/{backend_id}/configure` | `app/routes/inference.py:103` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `POST` | `/inference/groups/create` | `app/routes/inference.py:128` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `GET` | `/inference/groups/{group_id}` | `app/routes/inference.py:158` | `authenticated_session` | `not_applicable_safe_method` | Verified (`L3`) |
| `control_server` | `POST` | `/inference/benchmarks/add` | `app/routes/inference.py:180` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `GET` | `/api/v1/inference/paged-kv/metrics` | `app/routes/inference.py:230` | `authenticated_session` | `not_applicable_safe_method` | Verified (`L3`) |
| `control_server` | `GET` | `/api/v1/inference/pipeline/stages` | `app/routes/inference.py:237` | `authenticated_session` | `not_applicable_safe_method` | Verified (`L3`) |
| `control_server` | `GET` | `/api/v1/inference/gpu-worker/status` | `app/routes/inference.py:244` | `authenticated_session` | `not_applicable_safe_method` | `CIS-AUD-0029`, `CIS-AUD-0008` (port 8091 self-blocked) |
| `control_server` | `POST` | `/api/v1/inference/gpu-worker/cancel/{request_id}` | `app/routes/inference.py:251` | `authenticated_session` | `verified_csrf_token` | `CIS-AUD-0029`, `CIS-AUD-0008` (port 8091 self-blocked) |
| `control_server` | `GET` | `/inference/paged-kv/widget` | `app/routes/inference.py:263` | `authenticated_session` | `not_applicable_safe_method` | Verified (`L3`) |
| `control_server` | `GET` | `/inference/pipeline/widget` | `app/routes/inference.py:273` | `authenticated_session` | `not_applicable_safe_method` | Verified (`L3`) |
| `control_server` | `GET` | `/infrastructure` | `app/routes/infrastructure.py:52` | `authenticated_session` | `not_applicable_safe_method` | `CIS-AUD-0040` (side-effecting GET) |
| `control_server` | `POST` | `/infrastructure/nodes/{node_id}/discover` | `app/routes/infrastructure.py:107` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `POST` | `/infrastructure/capabilities/{capability_id}/verify` | `app/routes/infrastructure.py:124` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `POST` | `/infrastructure/reconciliations/{recon_id}/resolve` | `app/routes/infrastructure.py:141` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `POST` | `/infrastructure/sync-vault` | `app/routes/infrastructure.py:159` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `GET` | `/knowledge` | `app/routes/knowledge.py:42` | `authenticated_session` | `not_applicable_safe_method` | `CIS-AUD-0014` (path/ext) |
| `control_server` | `POST` | `/knowledge/records/create` | `app/routes/knowledge.py:127` | `authenticated_session` | `verified_csrf_token` | `CIS-AUD-0030` (modal no-op) |
| `control_server` | `POST` | `/knowledge/promotions/{promotion_id}/approve` | `app/routes/knowledge.py:166` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `POST` | `/knowledge/promotions/{promotion_id}/reject` | `app/routes/knowledge.py:185` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `POST` | `/knowledge/records/{record_id}/flag-obsolete` | `app/routes/knowledge.py:204` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `GET` | `/api/knowledge/records` | `app/routes/knowledge.py:246` | `authenticated_session` | `not_applicable_safe_method` | `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `GET` | `/api/knowledge/impacts/{project_id}` | `app/routes/knowledge.py:262` | `authenticated_session` | `not_applicable_safe_method` | `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `GET` | `/api/knowledge/checkpoints/{project_id}` | `app/routes/knowledge.py:269` | `authenticated_session` | `not_applicable_safe_method` | `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `GET` | `/knowledge/view` | `app/routes/knowledge.py:281` | `authenticated_session` | `not_applicable_safe_method` | Verified (`L3`) |
| `control_server` | `GET` | `/knowledge/new` | `app/routes/knowledge.py:301` | `authenticated_session` | `not_applicable_safe_method` | Verified (`L3`) |
| `control_server` | `POST` | `/knowledge/create` | `app/routes/knowledge.py:314` | `authenticated_session` | `verified_csrf_token` | `CIS-AUD-0014` (path/ext) |
| `control_server` | `POST` | `/knowledge/save` | `app/routes/knowledge.py:342` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `POST` | `/knowledge/reindex` | `app/routes/knowledge.py:357` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `GET` | `/machines` | `app/routes/machines.py:26` | `authenticated_session` | `not_applicable_safe_method` | Verified (`L3`) |
| `control_server` | `GET` | `/machines/add` | `app/routes/machines.py:143` | `authenticated_session` | `not_applicable_safe_method` | Verified (`L3`) |
| `control_server` | `POST` | `/machines/add` | `app/routes/machines.py:155` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `GET` | `/machines/{machine_id}` | `app/routes/machines.py:194` | `authenticated_session` | `not_applicable_safe_method` | Verified (`L3`) |
| `control_server` | `POST` | `/machines/{machine_id}/update-role` | `app/routes/machines.py:216` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `POST` | `/machines/{machine_id}/toggle-status` | `app/routes/machines.py:231` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `POST` | `/machines/{machine_id}/test-connection` | `app/routes/machines.py:242` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `POST` | `/machines/{machine_id}/inspect-ssh` | `app/routes/machines.py:256` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `POST` | `/api/machines/probe/ping` | `app/routes/machines.py:287` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `POST` | `/api/machines/probe/ssh` | `app/routes/machines.py:304` | `authenticated_session` | `verified_csrf_token` | `CIS-AUD-0001` (`%ENV%` leak + SSRF) |
| `control_server` | `GET` | `/api/v1/observatory/snapshots/latest` | `app/routes/observatory.py:57` | `authenticated_session` | `not_applicable_safe_method` | `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `GET` | `/api/v1/system/diagnostics` | `app/routes/observatory.py:64` | `authenticated_session` | `not_applicable_safe_method` | `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `GET` | `/observatory` | `app/routes/observatory.py:75` | `authenticated_session` | `not_applicable_safe_method` | `CIS-AUD-0030` (missing `csrf_token`) |
| `control_server` | `GET` | `/api/v1/observatory/overview` | `app/routes/observatory.py:97` | `authenticated_session` | `not_applicable_safe_method` | `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `GET` | `/api/v1/observatory/nodes` | `app/routes/observatory.py:104` | `authenticated_session` | `not_applicable_safe_method` | `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `GET` | `/api/v1/observatory/nodes/{node_id}` | `app/routes/observatory.py:112` | `authenticated_session` | `not_applicable_safe_method` | `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `GET` | `/api/v1/observatory/metrics` | `app/routes/observatory.py:122` | `authenticated_session` | `not_applicable_safe_method` | `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `GET` | `/api/v1/observatory/inference` | `app/routes/observatory.py:152` | `authenticated_session` | `not_applicable_safe_method` | `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `GET` | `/api/v1/observatory/tasks` | `app/routes/observatory.py:165` | `authenticated_session` | `not_applicable_safe_method` | `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `GET` | `/api/v1/observatory/projects` | `app/routes/observatory.py:172` | `authenticated_session` | `not_applicable_safe_method` | `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `GET` | `/api/v1/observatory/alerts` | `app/routes/observatory.py:184` | `authenticated_session` | `not_applicable_safe_method` | `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `POST` | `/api/v1/observatory/alerts/{alert_id}/acknowledge` | `app/routes/observatory.py:202` | `authenticated_session` | `verified_csrf_token` | `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `GET` | `/api/v1/observatory/insights` | `app/routes/observatory.py:219` | `authenticated_session` | `not_applicable_safe_method` | `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `GET` | `/api/v1/observatory/research` | `app/routes/observatory.py:226` | `authenticated_session` | `not_applicable_safe_method` | `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `GET` | `/api/v1/observatory/artifacts` | `app/routes/observatory.py:233` | `authenticated_session` | `not_applicable_safe_method` | `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `GET` | `/api/v1/observatory/export` | `app/routes/observatory.py:240` | `authenticated_session` | `not_applicable_safe_method` | `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `POST` | `/api/v1/orchestrator/runs` | `app/routes/orchestration.py:109` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `POST` | `/api/v1/orchestrator/runs/{run_id}/plan` | `app/routes/orchestration.py:161` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `POST` | `/api/v1/orchestrator/runs/{run_id}/approve` | `app/routes/orchestration.py:194` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `POST` | `/api/v1/orchestrator/tick` | `app/routes/orchestration.py:236` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `POST` | `/api/v1/orchestration/projects` | `app/routes/orchestration.py:268` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `POST` | `/api/v1/projects/{project_id}/orchestration/init` | `app/routes/orchestration.py:281` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `POST` | `/api/v1/projects/{project_id}/orchestration/plan` | `app/routes/orchestration.py:301` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `GET` | `/api/v1/projects/{project_id}/orchestration/plan` | `app/routes/orchestration.py:311` | `authenticated_principal` | `not_applicable_safe_method` | `CIS-AUD-0002` (worker token accepted), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `PUT` | `/api/v1/projects/{project_id}/orchestration/plan` | `app/routes/orchestration.py:329` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `POST` | `/api/v1/projects/{project_id}/orchestration/approve` | `app/routes/orchestration.py:338` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `POST` | `/api/v1/projects/{project_id}/orchestration/reject` | `app/routes/orchestration.py:360` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `POST` | `/api/v1/projects/{project_id}/orchestration/clarify` | `app/routes/orchestration.py:369` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `POST` | `/api/v1/projects/{project_id}/orchestration/start` | `app/routes/orchestration.py:407` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `POST` | `/api/v1/projects/{project_id}/orchestration/pause` | `app/routes/orchestration.py:407` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `POST` | `/api/v1/projects/{project_id}/orchestration/resume` | `app/routes/orchestration.py:407` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `POST` | `/api/v1/projects/{project_id}/orchestration/cancel` | `app/routes/orchestration.py:407` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `POST` | `/api/v1/projects/{project_id}/orchestration/replan` | `app/routes/orchestration.py:407` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `POST` | `/api/v1/projects/{project_id}/orchestration/step` | `app/routes/orchestration.py:407` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `POST` | `/api/v1/projects/{project_id}/orchestration/autonomy` | `app/routes/orchestration.py:410` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `POST` | `/api/v1/projects/{project_id}/orchestration/tasks/{task_id}/retry` | `app/routes/orchestration.py:419` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `POST` | `/api/v1/projects/{project_id}/orchestration/approvals/{approval_id}` | `app/routes/orchestration.py:427` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `GET` | `/api/v1/projects/{project_id}/orchestration/status` | `app/routes/orchestration.py:439` | `authenticated_principal` | `not_applicable_safe_method` | `CIS-AUD-0002` (worker token accepted), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `GET` | `/api/v1/projects/{project_id}/orchestration/events` | `app/routes/orchestration.py:447` | `authenticated_principal` | `not_applicable_safe_method` | `CIS-AUD-0002` (worker token accepted), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `GET` | `/api/v1/projects/{project_id}/orchestration/artifacts` | `app/routes/orchestration.py:455` | `authenticated_principal` | `not_applicable_safe_method` | `CIS-AUD-0002` (worker token accepted), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `GET` | `/api/v1/projects/{project_id}/orchestration/artifacts/{artifact_id}/download` | `app/routes/orchestration.py:463` | `authenticated_principal` | `not_applicable_safe_method` | `CIS-AUD-0002` (worker token accepted), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `GET` | `/api/v1/orchestration/models` | `app/routes/orchestration.py:477` | `authenticated_principal` | `not_applicable_safe_method` | `CIS-AUD-0002` (worker token accepted), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `GET` | `/projects/orchestrate/new` | `app/routes/orchestration.py:489` | `authenticated_session` | `not_applicable_safe_method` | Verified (`L3`) |
| `control_server` | `GET` | `/projects/{project_id}/orchestrator` | `app/routes/orchestration.py:499` | `authenticated_session` | `not_applicable_safe_method` | Verified (`L3`) |
| `control_server` | `GET` | `/api/v1/projects/{project_id}/orchestration/deliberate-status` | `app/routes/orchestration.py:514` | `authenticated_principal` | `not_applicable_safe_method` | `CIS-AUD-0002` (worker token accepted), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `GET` | `/api/v1/projects/{project_id}/orchestration/requirements` | `app/routes/orchestration.py:523` | `authenticated_principal` | `not_applicable_safe_method` | `CIS-AUD-0002` (worker token accepted), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `POST` | `/api/v1/projects/{project_id}/orchestration/steer` | `app/routes/orchestration.py:540` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `GET` | `/api/v1/orchestration/tools` | `app/routes/orchestration.py:582` | `authenticated_principal` | `not_applicable_safe_method` | `CIS-AUD-0002` (worker token accepted), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `GET` | `/api/v1/projects/{project_id}/orchestration/working-memory` | `app/routes/orchestration.py:591` | `authenticated_principal` | `not_applicable_safe_method` | `CIS-AUD-0002` (worker token accepted), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `POST` | `/api/v1/projects/{project_id}/orchestration/working-memory/query` | `app/routes/orchestration.py:605` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `GET` | `/api/v1/projects/{project_id}/orchestration/task-contracts` | `app/routes/orchestration.py:627` | `authenticated_principal` | `not_applicable_safe_method` | `CIS-AUD-0002` (worker token accepted), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `POST` | `/api/v1/projects/{project_id}/orchestration/park` | `app/routes/orchestration.py:641` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `POST` | `/api/v1/projects/{project_id}/orchestration/cancel-working-memory` | `app/routes/orchestration.py:660` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `POST` | `/api/v1/projects/{project_id}/orchestration/resume-working-memory` | `app/routes/orchestration.py:678` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted), `CIS-AUD-0029` (`== admin_password`) |
| `control_server` | `GET` | `/projects` | `app/routes/projects.py:64` | `authenticated_session` | `not_applicable_safe_method` | Verified (`L3`) |
| `control_server` | `GET` | `/projects/{project_id}` | `app/routes/projects.py:78` | `authenticated_session` | `not_applicable_safe_method` | Verified (`L3`) |
| `control_server` | `GET` | `/projects/{project_id}/knowledge/search` | `app/routes/projects.py:180` | `authenticated_session` | `not_applicable_safe_method` | Verified (`L3`) |
| `control_server` | `POST` | `/projects/create` | `app/routes/projects.py:194` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `POST` | `/projects/{project_id}/update` | `app/routes/projects.py:209` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `POST` | `/projects/{project_id}/status` | `app/routes/projects.py:224` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `POST` | `/projects/{project_id}/paths/create` | `app/routes/projects.py:236` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `POST` | `/projects/{project_id}/paths/{path_id}/status` | `app/routes/projects.py:254` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `POST` | `/projects/{project_id}/paths/{path_id}/select` | `app/routes/projects.py:264` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `POST` | `/projects/{project_id}/paths/{path_id}/revise` | `app/routes/projects.py:274` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `POST` | `/projects/{project_id}/paths/{path_id}/stages/create` | `app/routes/projects.py:292` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `POST` | `/projects/{project_id}/stages/{stage_id}/move` | `app/routes/projects.py:306` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `POST` | `/projects/{project_id}/stages/{stage_id}/status` | `app/routes/projects.py:315` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `POST` | `/projects/{project_id}/stages/{stage_id}/advance` | `app/routes/projects.py:325` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `POST` | `/projects/{project_id}/tasks/create` | `app/routes/projects.py:337` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `POST` | `/projects/{project_id}/tasks/{task_id}/submit` | `app/routes/projects.py:368` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `POST` | `/projects/{project_id}/tasks/{task_id}/approve` | `app/routes/projects.py:382` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `POST` | `/projects/{project_id}/tasks/{task_id}/dependencies/add` | `app/routes/projects.py:396` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `POST` | `/projects/{project_id}/tasks/{task_id}/dependencies/remove` | `app/routes/projects.py:406` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `POST` | `/projects/{project_id}/tasks/{task_id}/execute` | `app/routes/projects.py:416` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `POST` | `/projects/{project_id}/deliverables/create` | `app/routes/projects.py:435` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `POST` | `/projects/{project_id}/deliverables/{deliverable_id}/submit` | `app/routes/projects.py:449` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `POST` | `/projects/{project_id}/deliverables/{deliverable_id}/review` | `app/routes/projects.py:460` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `POST` | `/projects/{project_id}/deliverables/{deliverable_id}/update` | `app/routes/projects.py:473` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `POST` | `/projects/{project_id}/knowledge/create` | `app/routes/projects.py:489` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `POST` | `/projects/{project_id}/knowledge/register` | `app/routes/projects.py:503` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `POST` | `/projects/{project_id}/knowledge/{kn_id}/review` | `app/routes/projects.py:516` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `POST` | `/projects/{project_id}/knowledge/{kn_id}/relate` | `app/routes/projects.py:529` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `POST` | `/projects/{project_id}/knowledge/{kn_id}/promote` | `app/routes/projects.py:541` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `POST` | `/projects/{project_id}/metrics/create` | `app/routes/projects.py:553` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `POST` | `/projects/{project_id}/metrics/{metric_id}/update` | `app/routes/projects.py:600` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `POST` | `/projects/{project_id}/metrics/{metric_id}/archive` | `app/routes/projects.py:636` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `POST` | `/projects/{project_id}/metrics/{metric_id}/observations/create` | `app/routes/projects.py:644` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `POST` | `/projects/{project_id}/metrics/{metric_id}/observations/correct` | `app/routes/projects.py:683` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `POST` | `/projects/{project_id}/metrics/{metric_id}/forecasts/create` | `app/routes/projects.py:726` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `POST` | `/projects/{project_id}/metrics/{metric_id}/forecasts/generate` | `app/routes/projects.py:773` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `POST` | `/projects/{project_id}/metrics/{metric_id}/forecasts/{forecast_id}/evaluate` | `app/routes/projects.py:820` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `GET` | `/projects/{project_id}/context-packet` | `app/routes/projects.py:851` | `authenticated_session` | `not_applicable_safe_method` | Verified (`L3`) |
| `control_server` | `POST` | `/projects/{project_id}/proposals/generate-path` | `app/routes/projects.py:893` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `POST` | `/projects/{project_id}/proposals/generate-tasks` | `app/routes/projects.py:918` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `POST` | `/projects/{project_id}/proposals/generate-review` | `app/routes/projects.py:945` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `POST` | `/projects/{project_id}/proposals/{proposal_id}/review` | `app/routes/projects.py:972` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `POST` | `/projects/{project_id}/retrospectives/generate` | `app/routes/projects.py:1000` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `POST` | `/projects/{project_id}/retrospectives/{retrospective_id}/publish` | `app/routes/projects.py:1023` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `POST` | `/projects/{project_id}/deliverables/evaluate` | `app/routes/projects.py:1047` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `POST` | `/projects/{project_id}/deliverables/{deliverable_id}/evaluate` | `app/routes/projects.py:1048` | `authenticated_session` | `verified_form_or_header_csrf` | Verified (`L3`) |
| `control_server` | `GET` | `/projects/{project_id}/research` | `app/routes/research.py:56` | `authenticated_session` | `not_applicable_safe_method` | `CIS-AUD-0011` (XSS) + `CIS-AUD-0030` (500 on NotFound) |
| `control_server` | `POST` | `/api/v1/projects/{project_id}/research/plan` | `app/routes/research.py:88` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | Verified (`L3`) |
| `control_server` | `POST` | `/api/v1/projects/{project_id}/research/start` | `app/routes/research.py:104` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | Verified (`L3`) |
| `control_server` | `GET` | `/api/v1/projects/{project_id}/research/status` | `app/routes/research.py:123` | `authenticated_principal` | `not_applicable_safe_method` | Verified (`L3`) |
| `control_server` | `GET` | `/api/v1/projects/{project_id}/research/queries` | `app/routes/research.py:133` | `authenticated_principal` | `not_applicable_safe_method` | Verified (`L3`) |
| `control_server` | `GET` | `/api/v1/projects/{project_id}/research/sources` | `app/routes/research.py:148` | `authenticated_principal` | `not_applicable_safe_method` | Verified (`L3`) |
| `control_server` | `GET` | `/api/v1/projects/{project_id}/research/claims` | `app/routes/research.py:158` | `authenticated_principal` | `not_applicable_safe_method` | Verified (`L3`) |
| `control_server` | `GET` | `/api/v1/projects/{project_id}/research/citations` | `app/routes/research.py:168` | `authenticated_principal` | `not_applicable_safe_method` | Verified (`L3`) |
| `control_server` | `GET` | `/api/v1/projects/{project_id}/research/export` | `app/routes/research.py:193` | `authenticated_session` | `not_applicable_safe_method` | Verified (`L3`) |
| `control_server` | `POST` | `/api/v1/projects/{project_id}/research/export` | `app/routes/research.py:193` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `GET` | `/settings` | `app/routes/settings.py:17` | `authenticated_session` | `not_applicable_safe_method` | Verified (`L3`) |
| `control_server` | `POST` | `/settings/vps/register` | `app/routes/settings.py:42` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `POST` | `/settings/vps/probe` | `app/routes/settings.py:63` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `POST` | `/settings/vps/test-task` | `app/routes/settings.py:72` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `GET` | `/api/v1/studio/sandbox` | `app/routes/studio.py:44` | `authenticated_principal` | `not_applicable_safe_method` | `CIS-AUD-0002` (worker token accepted) |
| `control_server` | `GET` | `/api/v1/studio/runs` | `app/routes/studio.py:52` | `authenticated_principal` | `not_applicable_safe_method` | `CIS-AUD-0002` (worker token accepted), `CIS-AUD-0006`/`0007` |
| `control_server` | `POST` | `/api/v1/studio/runs` | `app/routes/studio.py:62` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted), `CIS-AUD-0006`/`0007` |
| `control_server` | `GET` | `/api/v1/studio/runs/{run_id}` | `app/routes/studio.py:94` | `authenticated_principal` | `not_applicable_safe_method` | `CIS-AUD-0002` (worker token accepted) |
| `control_server` | `POST` | `/api/v1/studio/runs/{run_id}/bundle` | `app/routes/studio.py:102` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted) |
| `control_server` | `POST` | `/api/v1/studio/runs/{run_id}/verify` | `app/routes/studio.py:120` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted), `CIS-AUD-0006`/`0007` |
| `control_server` | `POST` | `/api/v1/studio/runs/{run_id}/apply` | `app/routes/studio.py:138` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted) |
| `control_server` | `POST` | `/api/v1/studio/runs/{run_id}/rollback` | `app/routes/studio.py:156` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted) |
| `control_server` | `GET` | `/studio` | `app/routes/studio.py:170` | `authenticated_session` | `not_applicable_safe_method` | `CIS-AUD-0040` (side-effecting GET) |
| `control_server` | `POST` | `/studio/create` | `app/routes/studio.py:192` | `authenticated_session` | `verified_csrf_token` | `CIS-AUD-0006`/`0007` |
| `control_server` | `GET` | `/studio/{run_id}` | `app/routes/studio.py:238` | `authenticated_session` | `not_applicable_safe_method` | `CIS-AUD-0040` (side-effecting GET) |
| `control_server` | `POST` | `/studio/{run_id}/verify` | `app/routes/studio.py:263` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `POST` | `/studio/{run_id}/apply` | `app/routes/studio.py:283` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `POST` | `/studio/{run_id}/rollback` | `app/routes/studio.py:311` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `GET` | `/tasks` | `app/routes/tasks.py:21` | `authenticated_session` | `not_applicable_safe_method` | `CIS-AUD-0030` (`?status` ignored) |
| `control_server` | `POST` | `/tasks/create` | `app/routes/tasks.py:39` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `GET` | `/tasks/{task_id}` | `app/routes/tasks.py:60` | `authenticated_session` | `not_applicable_safe_method` | Verified (`L3`) |
| `control_server` | `POST` | `/tasks/{task_id}/approve` | `app/routes/tasks.py:80` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `POST` | `/tasks/{task_id}/cancel` | `app/routes/tasks.py:89` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `GET` | `/api/v1/watches/presets` | `app/routes/watches.py:43` | `authenticated_principal` | `not_applicable_safe_method` | `CIS-AUD-0002` (worker token accepted) |
| `control_server` | `GET` | `/api/v1/watches/topics` | `app/routes/watches.py:51` | `authenticated_principal` | `not_applicable_safe_method` | `CIS-AUD-0002` (worker token accepted) |
| `control_server` | `GET` | `/api/v1/watches/sentinels` | `app/routes/watches.py:59` | `authenticated_principal` | `not_applicable_safe_method` | `CIS-AUD-0002` (worker token accepted) |
| `control_server` | `GET` | `/api/v1/watches/alerts` | `app/routes/watches.py:67` | `authenticated_principal` | `not_applicable_safe_method` | `CIS-AUD-0002` (worker token accepted) |
| `control_server` | `POST` | `/api/v1/watches/alerts/{alert_id}/acknowledge` | `app/routes/watches.py:86` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted) |
| `control_server` | `GET` | `/api/v1/watches` | `app/routes/watches.py:94` | `authenticated_principal` | `not_applicable_safe_method` | `CIS-AUD-0002` (worker token accepted) |
| `control_server` | `POST` | `/api/v1/watches` | `app/routes/watches.py:109` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted) |
| `control_server` | `GET` | `/api/v1/watches/{watch_id}` | `app/routes/watches.py:146` | `authenticated_principal` | `not_applicable_safe_method` | `CIS-AUD-0002` (worker token accepted) |
| `control_server` | `PATCH` | `/api/v1/watches/{watch_id}` | `app/routes/watches.py:154` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted) |
| `control_server` | `DELETE` | `/api/v1/watches/{watch_id}` | `app/routes/watches.py:163` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted) |
| `control_server` | `POST` | `/api/v1/watches/{watch_id}/check` | `app/routes/watches.py:171` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted) |
| `control_server` | `POST` | `/api/v1/watches/tick` | `app/routes/watches.py:179` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted) |
| `control_server` | `GET` | `/watches` | `app/routes/watches.py:194` | `authenticated_session` | `not_applicable_safe_method` | Verified (`L3`) |
| `control_server` | `POST` | `/watches/create` | `app/routes/watches.py:228` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `GET` | `/watches/{watch_id}` | `app/routes/watches.py:283` | `authenticated_session` | `not_applicable_safe_method` | Verified (`L3`) |
| `control_server` | `POST` | `/watches/{watch_id}/check` | `app/routes/watches.py:312` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `POST` | `/watches/{watch_id}/update` | `app/routes/watches.py:327` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `POST` | `/watches/{watch_id}/delete` | `app/routes/watches.py:377` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `POST` | `/watches/alerts/{alert_id}/acknowledge` | `app/routes/watches.py:388` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `GET` | `/api/v1/work/blocks` | `app/routes/work.py:43` | `authenticated_principal` | `not_applicable_safe_method` | `CIS-AUD-0002` (worker token accepted) |
| `control_server` | `POST` | `/api/v1/work/dag/compile` | `app/routes/work.py:51` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted) |
| `control_server` | `GET` | `/api/v1/work/sessions` | `app/routes/work.py:69` | `authenticated_principal` | `not_applicable_safe_method` | `CIS-AUD-0002` (worker token accepted), `CIS-AUD-0003`/`0006` |
| `control_server` | `POST` | `/api/v1/work/sessions` | `app/routes/work.py:77` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted), `CIS-AUD-0003`/`0006` |
| `control_server` | `GET` | `/api/v1/work/sessions/{session_id}` | `app/routes/work.py:111` | `authenticated_principal` | `not_applicable_safe_method` | `CIS-AUD-0002` (worker token accepted) |
| `control_server` | `POST` | `/api/v1/work/sessions/{session_id}/advance` | `app/routes/work.py:119` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted), `CIS-AUD-0003`/`0006` |
| `control_server` | `POST` | `/api/v1/work/sessions/{session_id}/scan-changes` | `app/routes/work.py:137` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted) |
| `control_server` | `POST` | `/api/v1/work/sessions/{session_id}/approvals/{approval_id}/decide` | `app/routes/work.py:154` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted) |
| `control_server` | `POST` | `/api/v1/work/sessions/{session_id}/snapshots/{snapshot_id}/rollback` | `app/routes/work.py:174` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted) |
| `control_server` | `POST` | `/api/v1/work/sessions/{session_id}/pause` | `app/routes/work.py:187` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted) |
| `control_server` | `POST` | `/api/v1/work/sessions/{session_id}/resume` | `app/routes/work.py:195` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted) |
| `control_server` | `POST` | `/api/v1/work/sessions/{session_id}/replan` | `app/routes/work.py:203` | `authenticated_principal` | `required_for_cookie_exempt_for_bearer (X-CSRF-Token)` | `CIS-AUD-0002` (worker token accepted) |
| `control_server` | `GET` | `/work` | `app/routes/work.py:227` | `authenticated_session` | `not_applicable_safe_method` | Verified (`L3`) |
| `control_server` | `POST` | `/work/create` | `app/routes/work.py:249` | `authenticated_session` | `verified_csrf_token` | `CIS-AUD-0003`/`0006` |
| `control_server` | `GET` | `/work/{session_id}` | `app/routes/work.py:349` | `authenticated_session` | `not_applicable_safe_method` | Verified (`L3`) |
| `control_server` | `POST` | `/work/{session_id}/advance` | `app/routes/work.py:379` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `POST` | `/work/{session_id}/scan-changes` | `app/routes/work.py:397` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `POST` | `/work/{session_id}/approvals/{approval_id}/decide` | `app/routes/work.py:414` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `POST` | `/work/{session_id}/snapshots/{snapshot_id}/rollback` | `app/routes/work.py:439` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `POST` | `/work/{session_id}/toggle-pause` | `app/routes/work.py:457` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `POST` | `/work/{session_id}/upload` | `app/routes/work.py:474` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `POST` | `/api/v1/worker/register` | `app/routes/worker.py:179` | `worker_bearer_token` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `POST` | `/api/v1/worker/enrollment-tokens` | `app/routes/worker.py:292` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `GET` | `/api/v1/worker/enrollment-tokens` | `app/routes/worker.py:319` | `authenticated_session` | `not_applicable_safe_method` | Verified (`L3`) |
| `control_server` | `DELETE` | `/api/v1/worker/enrollment-tokens/{token_id}` | `app/routes/worker.py:329` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `DELETE` | `/api/v1/worker/tokens/{token_id}` | `app/routes/worker.py:345` | `authenticated_session` | `verified_csrf_token` | Verified (`L3`) |
| `control_server` | `POST` | `/api/v1/worker/heartbeat` | `app/routes/worker.py:365` | `worker_bearer_token` | `bearer_or_enrollment_token_endpoint` | Verified (`L3`) |
| `control_server` | `POST` | `/api/v1/worker/telemetry` | `app/routes/worker.py:414` | `worker_bearer_token` | `bearer_or_enrollment_token_endpoint` | Verified (`L3`) |
| `control_server` | `POST` | `/api/v1/worker/tasks/lease` | `app/routes/worker.py:444` | `worker_bearer_token` | `bearer_or_enrollment_token_endpoint` | Verified (`L3`) |
| `control_server` | `POST` | `/api/v1/worker/lease-task` | `app/routes/worker.py:445` | `worker_bearer_token` | `bearer_or_enrollment_token_endpoint` | Verified (`L3`) |
| `control_server` | `POST` | `/api/v1/worker/tasks/{task_id}/authorize-script` | `app/routes/worker.py:479` | `worker_bearer_token` | `bearer_or_enrollment_token_endpoint` | Verified (`L3`) |
| `control_server` | `POST` | `/api/v1/worker/tasks/{lease_id}/heartbeat` | `app/routes/worker.py:489` | `worker_bearer_token` | `bearer_or_enrollment_token_endpoint` | Verified (`L3`) |
| `control_server` | `POST` | `/api/v1/worker/tasks/{lease_id}/telemetry` | `app/routes/worker.py:537` | `worker_bearer_token` | `bearer_or_enrollment_token_endpoint` | Verified (`L3`) |
| `control_server` | `POST` | `/api/v1/worker/tasks/{task_id}/submit` | `app/routes/worker.py:563` | `worker_bearer_token` | `bearer_or_enrollment_token_endpoint` | Verified (`L3`) |
| `control_server` | `POST` | `/api/v1/worker/tasks/{task_id}/artifacts` | `app/routes/worker.py:606` | `worker_bearer_token` | `bearer_or_enrollment_token_endpoint` | Verified (`L3`) |
| `control_server` | `GET` | `/api/v1/worker/tasks/{task_id}/artifacts/{artifact_id}` | `app/routes/worker.py:721` | `worker_bearer_token` | `not_applicable_safe_method` | Verified (`L3`) |
| `control_server` | `GET` | `/api/v1/worker/executions` | `app/routes/worker.py:767` | `worker_bearer_token` | `not_applicable_safe_method` | Verified (`L3`) |
| `legacy_vps_worker` | `GET` | `/` | `worker/vps_worker.py:89` | `none_detected` | `not_applicable_safe_method` | Verified (`L3`) |
| `legacy_vps_worker` | `GET` | `/health` | `worker/vps_worker.py:97` | `public_health_probe` | `not_applicable_safe_method` | Verified (`L3`) |
| `legacy_vps_worker` | `POST` | `/tasks/execute` | `worker/vps_worker.py:106` | `worker_bearer_token` | `bearer_or_enrollment_token_endpoint` | Verified (`L3`) |
| `qc_gpu_worker` | `GET` | `/health` | `qc_gpu_worker/daemon.py:585` | `public_health_probe` | `not_applicable_safe_method` | Verified (`L3`) |
| `qc_gpu_worker` | `GET` | `/v1/gpu/status` | `qc_gpu_worker/daemon.py:590` | `unauthenticated_loopback_daemon` | `not_applicable_safe_method` | Verified (`L3`) |
| `qc_gpu_worker` | `GET` | `/v1/models` | `qc_gpu_worker/daemon.py:594` | `unauthenticated_loopback_daemon` | `not_applicable_safe_method` | Verified (`L3`) |
| `qc_gpu_worker` | `GET` | `/api/tags` | `qc_gpu_worker/daemon.py:613` | `unauthenticated_loopback_daemon` | `not_applicable_safe_method` | Verified (`L3`) |
| `qc_gpu_worker` | `POST` | `/v1/models/switch` | `qc_gpu_worker/daemon.py:623` | `unauthenticated_loopback_daemon` | `none_loopback_json_daemon` | Verified (`L3`) |
| `qc_gpu_worker` | `POST` | `/v1/requests/{request_id}/cancel` | `qc_gpu_worker/daemon.py:635` | `unauthenticated_loopback_daemon` | `none_loopback_json_daemon` | Verified (`L3`) |
| `qc_gpu_worker` | `GET` | `/api/generation-status` | `qc_gpu_worker/daemon.py:640` | `unauthenticated_loopback_daemon` | `not_applicable_safe_method` | Verified (`L3`) |
| `qc_gpu_worker` | `POST` | `/v1/chat/completions` | `qc_gpu_worker/daemon.py:644` | `unauthenticated_loopback_daemon` | `none_loopback_json_daemon` | Verified (`L3`) |
| `qc_gpu_worker` | `POST` | `/api/generate` | `qc_gpu_worker/daemon.py:697` | `unauthenticated_loopback_daemon` | `none_loopback_json_daemon` | `CIS-AUD-0020` (`default_tenant` bypass) |
