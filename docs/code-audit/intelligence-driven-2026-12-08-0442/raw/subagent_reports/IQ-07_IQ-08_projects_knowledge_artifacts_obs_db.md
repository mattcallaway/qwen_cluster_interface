# Investigation Report — IQ-07 & IQ-08 Deep Audit (`audit/cis-deep-2026-12-08`)

Repository state verified read-only (`0` files created, modified, or deleted; `data/` untouched). All cross-references were queried against the CIS index first, followed by full `L3`/`L4` line-by-line source inspection.

---

## Part 1 — Newly Discovered Defects (IQ-07 & IQ-08)

### IQ-07 Defects (Projects, Tasks, Metrics, Proposals, Learning, Knowledge Vault, CAS Artifacts/Deliverables & Upload Security)

#### `IQ07-01` — Unauthenticated-to-Project IDOR & Revocation Bypass in `create_project_from_artifact` and Deliverables Form Routes
- **Severity:** `CRITICAL` | **Confidence:** `Confirmed`
- **Locations:**
  - `app/services/artifacts/service.py:1342-1404` (`ArtifactService.create_project_from_artifact`)
  - `app/routes/deliverables.py:318-417` (`handle_artifact_reuse_form`, `handle_create_project_from_artifact`, `handle_extract_knowledge_form`)
- **Routes & Tables:** `POST /deliverables/{artifact_id}/create-project`, `POST /deliverables/{artifact_id}/reuse`, `POST /deliverables/{artifact_id}/knowledge` | Tables: `artifacts`, `artifact_access_grants`, `artifact_project_links`, `artifact_reuses`, `projects`, `tasks`, `knowledge_records`
- **Root Cause:** Unlike the `/api/v1/artifacts/*` JSON handlers (`lines 580-655, 785-805`), none of the three HTML form POST handlers call `_verify_artifact_access_or_raise(user, artifact_id)` (and `handle_artifact_reuse_form` never checks `_user_can_access_project(user, target_project_id)`). Inside `ArtifactService.create_project_from_artifact` (`service.py:1355-1398`), there is **zero** check on caller ownership/access or artifact revocation status (`status == 'revoked'` / `validation_detail == 'revoked'`); it creates a new project owned by `created_by` and inserts `active` rows into `artifact_access_grants` and `artifact_project_links` linking `artifact_id` to the attacker's new project.
- **Reproduction Steps:**
  1. User A creates a private project and registers a private artifact `art-<victim>` (or revokes an artifact via `POST /api/v1/artifacts/{id}/revoke`).
  2. Non-admin User B submits `POST /deliverables/art-<victim>/create-project` with valid session + CSRF token.
  3. User B now owns a project linked in `artifact_project_links`, so `_user_can_access_artifact` (`routes/deliverables.py:112-122`) returns `True`, granting User B full `/deliverables/art-<victim>` preview and `/api/v1/artifacts/art-<victim>/download` access.
  4. Separately, User B can POST `/deliverables/{user_b_art}/reuse` with `target_project_id=<user_a_project_id>`; because `actor == owner` of the source artifact (`service.py:1223`), `reuse_artifact_in_project` injects an unapproved `'queued'` task directly into User A's project.
- **Impact:** Complete cross-tenant confidentiality breach of private/revoked CAS artifacts and unauthorized task injection into foreign projects.
- **Remediation:** Call `_verify_artifact_access_or_raise(user, artifact_id)` in all three form handlers; additionally verify `_user_can_access_project(user, target_project_id)` in `handle_artifact_reuse_form` and `reuse_artifact_in_project`; enforce revocation and source-project authorization inside `create_project_from_artifact`.

---

#### `IQ07-02` — Global Privilege Escalation for Any Worker Bearer Token (`node:*`) and `operator*` Prefix Usernames on Artifact APIs
- **Severity:** `HIGH` | **Confidence:** `Confirmed`
- **Locations:** `app/routes/deliverables.py:89-103, 485` (`_user_can_access_project`, `_user_can_access_artifact`, `api_list_artifacts`)
- **Routes & Tables:** `GET /api/v1/artifacts`, `GET /api/v1/artifacts/{artifact_id}`, `GET /api/v1/artifacts/{artifact_id}/preview`, `GET /api/v1/artifacts/{artifact_id}/download`, `POST /api/v1/artifacts/{artifact_id}/revise`, `POST /api/v1/artifacts/{artifact_id}/reuse`, `POST /api/v1/artifacts/{artifact_id}/create-project`, `GET /api/v1/projects/{project_id}/artifacts` | Tables: `worker_auth_tokens`, `artifacts`, `artifact_versions`
- **Root Cause:** Lines 92, 101, and 485 grant unconditional global bypass if `user in ("admin", "operator") or user.startswith("operator") or user.startswith("node:") or user.startswith("worker:")`. Any enrolled worker authenticating with its `worker_auth_tokens` Bearer token becomes `user = f"node:{node_id}"` (`line 61`), receiving full global read/download/revise/reuse access to every private artifact in every project rather than only input artifacts bound to an active lease for that worker. Moreover, `user.startswith("operator")` grants global admin privileges to any non-admin user account whose username starts with `"operator"` (e.g. `operator_alice`).
- **Reproduction Steps:** Call `GET /api/v1/artifacts` and `GET /api/v1/artifacts/{private_art_id}/download` using `Authorization: Bearer <any_worker_token>`. All private artifacts across all projects are listed and downloadable, and `POST /api/v1/artifacts/{private_art_id}/revise` overwrites their current version pointer.
- **Impact:** Compromise of any single worker node (e.g. untrusted/DMZ VPS worker) exposes every private project deliverable and allows artifact tampering across the entire controller.
- **Remediation:** Scope `node:<worker_id>` access strictly to artifacts linked in `artifact_task_links` for tasks currently leased (`status IN ('leased', 'active')`) to `worker_id` (and forbid workers from `revise`/`reuse`/`create-project`); replace string-prefix admin checks with authoritative `users.role == 'admin'` lookups.

---

#### `IQ07-03` — Knowledge Vault `category` Path Traversal Disclosure/DoS, Symlink FTS Indexing & Unvalidated File Writes
- **Severity:** `HIGH` | **Confidence:** `Confirmed`
- **Locations:**
  - `app/services/knowledge.py:50-54, 74-102, 137-215` (`_iter_vault_markdown`, `list_all_notes`, `write_note_atomic`, `index_single_note`, `rebuild_knowledge_index`)
  - `app/routes/knowledge.py:42-51, 101, 314-355` (`knowledge_index`, `create_note_submit`, `save_note_submit`)
- **Routes & Tables:** `GET /knowledge?view=vault&category=...`, `POST /knowledge/create`, `POST /knowledge/save`, `POST /knowledge/reindex` | Table: `knowledge_fts`
- **Root Cause:**
  1. `GET /knowledge?view=vault&category=../..` passes `category` unvalidated to `list_all_notes(category)`, which computes `cat_dir = base_dir / cat` **without** `.resolve()`, `is_relative_to`, or `category in get_knowledge_categories()`. In Python 3.12 `pathlib`, `Path(base_dir / "../.." / "secret.md").relative_to(base_dir)` **succeeds lexically** (returning `"../../secret.md"`), so `list_all_notes` recursively `rglob("*.md")`s arbitrary ancestor directories, reads the first 500 bytes of every `.md` file on disk, extracts frontmatter titles, and renders their paths, titles, byte sizes, and mtimes into HTML (and `category=../../../../..` triggers a full-drive filesystem crawl DoS).
  2. `_iter_vault_markdown` and `rebuild_knowledge_index` do not verify `file.resolve().is_relative_to(settings.knowledge_dir.resolve())` or reject symlinks; a symlinked `.md` file inside `knowledge_dir` pointing outside the vault is indexed in full into `knowledge_fts` and leaked via search snippets.
  3. `save_note_submit` (`POST /knowledge/save`) and `write_note_atomic` do not enforce `.endswith(".md")` (unlike `knowledge_meta._safe_note_path`), allowing arbitrary file types to be written anywhere inside `knowledge_dir`; if `path="."`, `full_path` equals `settings.knowledge_dir` (`is_relative_to` is `True`), creating a temporary file in `settings.data_dir` (`full_path.parent`) before crashing with unhandled `PermissionError`/`IsADirectoryError` (HTTP 500); if `path` traverses outside `knowledge_dir`, `ValueError` is uncaught (HTTP 500). `create_note_submit` also interpolates raw `title` and `category` into YAML frontmatter (`lines 331-334`), enabling frontmatter injection.
- **Reproduction Steps:** Request `GET /knowledge?view=vault&category=../..` as an authenticated user; observe all repository/parent `.md` files listed in the vault table.
- **Impact:** Out-of-vault Markdown metadata/title disclosure, full-disk `rglob` DoS, symlink escape into `knowledge_fts`, and arbitrary-extension file creation inside `data/knowledge/`.
- **Remediation:** Enforce `category in get_knowledge_categories()` in `list_all_notes` and `create_note_submit`; route all note reads/writes through `_safe_note_path` (requiring `.md`, non-directory target, and `resolve().is_relative_to(settings.knowledge_dir.resolve())`); skip symlinks (`file.is_symlink()`) in `_iter_vault_markdown`; sanitize single-line frontmatter in `create_note_submit`.

---

#### `IQ07-04` — Unhandled `sqlite3.OperationalError` (HTTP 500) on `artifacts_fts MATCH ?` Search Queries
- **Severity:** `MEDIUM` | **Confidence:** `Confirmed`
- **Locations:** `app/services/artifacts/service.py:605-637` (`ArtifactService.list_artifacts`), called from `app/routes/deliverables.py:180-190, 472-483`
- **Routes & Tables:** `GET /deliverables?q=...`, `GET /api/v1/artifacts?q=...` | Tables: `artifacts_fts`, `artifacts`
- **Repo-Wide `_fts MATCH` Audit Summary (all 5 sites checked):**
  - `app/services/knowledge.py:229-258` (`knowledge_fts`): Safe (`re.findall(r'\w+', query)` + quoted `"term"*` + `except sqlite3.OperationalError` fallback).
  - `app/services/knowledge_store.py:560-580` (`knowledge_records_fts`): Safe (`re.findall(r"\w+", q)` + quoted `"t"*` + `except Exception` fallback).
  - `app/services/orchestration/file_ingestion.py:2088-2107` (`ingested_files_fts`): Safe (`_fts_safe_query` + `except Exception`).
  - `app/services/orchestration/working_memory.py:2710-2745` (`project_epistemic_fts`): Safe (filters characters to `isalnum() or ('_', '-')` and wraps every token in double quotes `f'"{t}"'`).
  - **`app/services/artifacts/service.py:607-613` (`artifacts_fts`): VULNERABLE.** Splits raw input on whitespace (`search_query.strip().split()`) and builds unquoted `fts_clause = " OR ".join(f"{t}*" for t in clean_terms)` with no `try/except sqlite3.OperationalError`.
- **Reproduction Steps:** Navigate to `GET /deliverables?q=qwen-collective`, `GET /deliverables?q=report.pdf`, `GET /deliverables?q=foo:bar`, `GET /deliverables?q="unclosed`, `GET /deliverables?q=test*`, or `GET /deliverables?q=OR`. SQLite raises `sqlite3.OperationalError: fts5: syntax error` (or `no such column`), crashing the endpoint with HTTP 500.
- **Impact:** Routine user searches for filenames (`report.pdf`), hyphenated slugs (`qwen-collective`), colons, quotes, wildcards, or FTS keywords (`AND`/`OR`/`NOT`) trigger unhandled HTTP 500 errors across the Deliverables UI and REST API.
- **Remediation:** Extract alphanumeric tokens via `re.findall(r"\w+", search_query)` and double-quote each prefix term (`f'"{t}"*'`), with a `LIKE` fallback on `sqlite3.OperationalError`.

---

#### `IQ07-05` — `UploadSizeLimitMiddleware` Bypass / Silent Swallowing on Chunked Transfer-Encoded JSON Uploads via `_body()`
- **Severity:** `HIGH` | **Confidence:** `Confirmed`
- **Locations:**
  - `app/services/upload_security.py:55-61, 214-267` (`PayloadTooLargeError`, `UploadSizeLimitMiddleware.__call__`)
  - `app/routes/orchestration.py:73-78` (`_body`) and `app/routes/research.py:36-41` (`_body`)
  - `app/routes/files.py:14, 98, 172, 187` (`api_upload_files`, `api_compare_files`, `api_ask_over_files`)
- **Routes:** `POST /api/v1/files/upload` (JSON mode), `POST /api/v1/files/compare`, `POST /api/v1/files/ask`, and all JSON POST routes in `app/routes/orchestration.py` and `app/routes/research.py`
- **Root Cause:** When a client sends `Transfer-Encoding: chunked` without `Content-Length`, `declared_content_length` is `None` (`upload_security.py:130`), so enforcement relies solely on `bounded_receive()` raising `PayloadTooLargeError` once `bytes_received > limit` (`line 241`). Because `PayloadTooLargeError` inherits from `Exception` (`line 55`), `_body(request)`'s broad `try: data = await request.json() except Exception: return {}` **catches and swallows `PayloadTooLargeError`**! `UploadSizeLimitMiddleware`'s `except PayloadTooLargeError:` (`line 256`) and `app.main`'s exception handler (`main.py:85`) never see the exception.
- **Reproduction Steps:** Send a `POST /api/v1/files/upload` (or any orchestration JSON POST) with `Content-Type: application/json` and `Transfer-Encoding: chunked` streaming >36 MiB (or >10 MiB on standard routes). Instead of aborting with HTTP `413 Payload Too Large` and `Connection: close`, `_body()` swallows `PayloadTooLargeError`, returns `{}`, and the handler emits HTTP `400` ("No non-empty files supplied") or HTTP `200` on an unclosed keep-alive stream with unread body chunks remaining.
- **Impact:** Violates Task 8C.3 transport-layer fail-closed `413` + socket-close contract for chunked requests and masks oversized payload attacks as empty JSON `{}` bodies.
- **Remediation:** Re-raise `PayloadTooLargeError` (or inherit `PayloadTooLargeError` from `BaseException` / explicitly `except PayloadTooLargeError: raise` in `_body()` and any route-level `request.form()`/`request.json()` wrappers) AND record a boolean `limit_exceeded` flag inside `UploadSizeLimitMiddleware` so that even if inner code catches the exception, `tracking_send` overrides any response with `413` + `Connection: close`.

---

#### `IQ07-06` — Widespread SQLite Connection & WAL File-Handle Leaks (`with get_db_connection() as conn:` + Bare Connections Without `finally`)
- **Severity:** `MEDIUM` | **Confidence:** `Confirmed`
- **Locations:**
  - `with get_db_connection() as conn:` (31 sites — **never closes `conn`**):
    - `app/services/learning.py:53, 176, 217, 226, 268, 357, 407, 421, 556, 590` (10 sites)
    - `app/services/metrics.py:163, 176, 465, 521, 661, 673, 980, 992` (8 sites)
    - `app/services/infrastructure.py:357, 373, 491, 538, 701, 885, 891, 1145` (8 sites)
    - `app/services/proposals.py:95, 113, 160` (3 sites)
    - `app/services/context_packet.py:152, 337` (2 sites)
  - Bare `conn = get_db_connection()` without `try/finally: conn.close()` (leaks on exception):
    - `app/services/knowledge.py:174-185, 188-215`
    - `app/services/tasks.py:151-155, 168-175, 199-204, 218-223, 237-241, 245-258, 262-266`
    - `app/services/observatory/alerting.py:106-110`
    - `app/services/observatory/analytics.py:38-196, 245-274, 286-346, 356-416, 433-492, 577-639, 675-727`
    - `app/services/machine_registry.py:14-21, 54-61, 65-69, 75-79, 96-121, 136-156, 160-173`
    - `app/services/vps.py:13-21, 41-45, 69-79, 95-139`
- **Root Cause:** `get_db_connection()` (`app/database.py:12-19`) returns a raw `sqlite3.Connection`. In Python's `sqlite3` stdlib, `Connection.__exit__` commits or rolls back an active transaction and **does not close the connection**.
- **Reproduction Steps:** Call `met_svc.get_metric_summary(metric_id)` or `GET /projects/{project_id}` (`routes/projects.py:79-177`); a single project detail view leaks dozens of open `sqlite3.Connection` handles holding shared WAL locks and Windows file handles on `qwen_collective.db`, `-wal`, and `-shm`.
- **Impact:** Prevents WAL `TRUNCATE` checkpoints / `VACUUM`, blocks file replacement during Windows backup/restore (`WinError 32`), and risks file-descriptor exhaustion under sustained load.
- **Remediation:** Provide a `@contextmanager def db_connection()` in `app/database.py` that guarantees `conn.close()` in `finally:`, and replace all `with get_db_connection() as conn:` and unguarded `conn = get_db_connection()` sites.

---

#### `IQ07-07` — Deliverable Submission FK Crash / Cross-Project Artifact Hijack & Project-Wide Acceptance Gate Bypass
- **Severity:** `MEDIUM` | **Confidence:** `Confirmed`
- **Locations:** `app/services/deliverables.py:189-220, 262-314` (`submit_deliverable`, `review_deliverable`)
- **Routes & Tables:** `POST /projects/{project_id}/deliverables/{deliverable_id}/submit`, `POST /projects/{project_id}/deliverables/{deliverable_id}/review` | Tables: `deliverables`, `artifacts`, `artifact_project_links`, `orchestration_artifacts`, `project_task_contracts`
- **Root Cause:**
  1. In `submit_deliverable` (`lines 191-219`), any `art-[a-f0-9]{8,32}` substring in free-text `artifact_references` is auto-extracted as `target_art_id` without checking that it exists in `artifacts` or is accessible to `cur["project_id"]`. If the ID does not exist, `INSERT OR IGNORE INTO artifact_project_links` (`line 213`) raises an unhandled `sqlite3.IntegrityError: FOREIGN KEY constraint failed` (`OR IGNORE` in SQLite does **not** ignore `FOREIGN KEY` failures, though `routes/projects.py:48` catches `IntegrityError`, direct API/service callers crash). If the ID belongs to another user's private project, `submit_deliverable` silently links that private artifact into `cur["project_id"]` (`artifact_project_links`) and mutates its global `artifacts.status` to `'needs_review'`.
  2. In `review_deliverable` (`lines 273-290, 307-313`), when `primary_artifact_id` is missing or invalid (`has_valid_art == False`), it falls back to checking whether **any** `orchestration_artifacts` row (`validation_state = 'valid'`) or **any** `project_task_contracts` row (`status = 'verified'`) exists anywhere in `cur["project_id"]`. Once a project has *one* verified task contract or valid orchestration artifact, **every** deliverable in that project — even one whose `primary_artifact_id` has `validation_status = 'invalid'` — passes the `AUD-04` gate and lines 309-313 overwrite that invalid artifact's `artifacts.status` to `'accepted'`.
- **Reproduction Steps:** In a project with 1 verified `project_task_contracts` row, attach an artifact with `validation_status = 'invalid'` to a deliverable and accept it via `review_deliverable(..., "accepted")`; acceptance succeeds and marks the invalid artifact `'accepted'`.
- **Impact:** Weakens `AUD-04` deliverable provenance enforcement and allows cross-project artifact linking via `submit_deliverable`.
- **Remediation:** Verify `artifact_service.check_project_access(target_art_id, cur["project_id"])` in `submit_deliverable`; in `review_deliverable`, if `target_art_id` is set and its `validation_status` is not in `('valid', 'verified')`, fail closed without falling back to unrelated project-wide rows.

---

#### `IQ07-08` — Paused/Cancelled/Archived Projects & Superseded Paths Keep Dispatching Queued Tasks, Plus Dependency & Approval Gate Bypasses
- **Severity:** `MEDIUM` | **Confidence:** `Confirmed`
- **Locations:**
  - `app/services/projects.py:244-306, 442-466` (`change_project_status`, `select_path`)
  - `app/services/worker.py:1180-1201` (`lease_next_task`)
  - `app/services/artifacts/service.py:1298-1307` (`ArtifactService.reuse_artifact_in_project`)
- **Tables:** `projects`, `project_paths`, `tasks`, `task_dependencies`, `worker_task_leases`
- **Root Cause:**
  1. `change_project_status` (`paused`, `cancelled`, `archived`) and `select_path` (superseding the prior active Path) only mutate `projects` / `project_paths` and never demote/cancel `'queued'` tasks or revoke active `worker_task_leases`. Meanwhile, `worker.lease_next_task` (`worker.py:1180-1190`) selects `FROM tasks t WHERE t.status IN ('queued', 'pending', 'approved')` without joining `projects` (`status = 'active'` and `selected_path_id = t.path_id`) and without checking `task_dependencies` (so dependencies added after queuing, or on global/reuse tasks, are ignored at dispatch time).
  2. `ArtifactService.reuse_artifact_in_project` (`artifacts/service.py:1299-1306`) directly `INSERT`s into `tasks` with `status = 'queued'`, `approval_required = 0`, `path_id = NULL`, `stage_id = NULL`, completely bypassing `tasks.create_task`'s project task invariant ("Project work is never queued directly", `tasks.py:105-111`).
- **Reproduction Steps:** Approve a project task (`status='queued'`), then pause or cancel the project via `POST /projects/{id}/status`. Have a worker poll `/api/v1/worker/tasks/lease`; the worker leases and executes the cancelled project's task.
- **Impact:** Workers execute tasks belonging to paused/cancelled/archived projects or superseded strategic Paths, and tasks with unmet `task_dependencies` or unapproved artifact-reuse tasks execute prematurely.
- **Remediation:** In `change_project_status` (to `paused`/`cancelled`/`archived`) and `select_path`, demote/cancel affected `'queued'` tasks and cancel active `worker_task_leases`; enforce `projects.status = 'active'` and unmet `task_dependencies` `NOT EXISTS` in `worker.lease_next_task`; route `reuse_artifact_in_project` task creation through `tasks.create_task`.

---

#### `IQ07-09` — Non-Atomic Multi-Transaction Proposal Acceptance & Retroactive Mutation of Accepted/Rejected Proposals
- **Severity:** `MEDIUM` | **Confidence:** `Confirmed`
- **Locations:** `app/services/proposals.py:160-285` (`review_proposal`)
- **Routes & Tables:** `POST /projects/{project_id}/proposals/{proposal_id}/review` | Tables: `project_proposals`, `project_paths`, `path_stages`, `tasks`, `project_metrics`, `project_decisions`
- **Root Cause:**
  1. `review_proposal(..., action="accept")` reads `project_proposals` outside a transaction (`line 160`) and then commits `create_path`, N `create_stage`s or N `create_task`s in separate individual transactions before opening a final transaction (`line 265`) to mark the proposal `'accepted'`. If stage/task `k` fails validation (or two concurrent requests accept the same proposal), items `1..k-1` remain permanently committed while `project_proposals.status` stays `'proposed'` (and retrying a `path_proposal` fails on duplicate Path name).
  2. Line 166 checks `if prop["status"] in ("accepted", "rejected", "cancelled") and action != "edit":`, explicitly allowing `action="edit"` (`lines 192-201`) to overwrite `proposed_data_json`, `review_notes`, and `reviewed_by` on **already accepted or rejected** proposals.
- **Reproduction Steps:** Call `review_proposal(accepted_prop_id, action="edit", reviewed_by="mallory", edited_data={"tampered": True})`; the historical accepted proposal payload is silently rewritten in place.
- **Impact:** Partial orphaned project entities on validation failure/race, and mutable audit history on terminal proposals.
- **Remediation:** Block `action == "edit"` on terminal (`accepted`/`rejected`/`cancelled`) proposals, and execute proposal acceptance atomically inside a single `db_transaction()` passing `conn` to domain helpers.

---

#### `IQ07-10` — Unhandled `float()` HTTP 500s, Cross-Project Route Parameter Mismatches & Missing Multi-User Ownership Checks in `routes/projects.py` + Unverified CAS Dedup Hits in `artifacts/storage.py`
- **Severity:** `MEDIUM` | **Confidence:** `Confirmed`
- **Locations:**
  - `app/routes/projects.py:449-485, 575, 600-846, 972-1044`
  - `app/services/artifacts/storage.py:114-116, 258-263, 288-298`
- **Routes & Tables:** `POST /projects/{project_id}/metrics/*`, `/deliverables/*`, `/proposals/{proposal_id}/review`, `/retrospectives/{retrospective_id}/publish` | Tables: `projects`, `deliverables`, `project_metrics`, `metric_observations`, `path_forecasts`, `project_proposals`, `project_retrospectives`
- **Root Cause:**
  1. `routes/projects.py` lines `575, 616, 662, 703, 747, 749` call `float(...)` on user form strings *before* entering `_run(...)`, so non-numeric form submissions raise unhandled `ValueError` (HTTP 500). Furthermore, `routes/projects.py` never checks `project["owner"] == user` (unlike `routes/deliverables.py`) and never verifies that `{deliverable_id}`, `{metric_id}`, `{forecast_id}`, `{proposal_id}`, or `{retrospective_id}` actually belong to `{project_id}` in the URL path.
  2. In `app/services/artifacts/storage.py`, `store_cas_blob` (`line 288`) short-circuits deduplication via `if target_path.is_file() and target_path.stat().st_size == len(data):` without hashing the existing file (so a same-size corrupted CAS blob on disk is never repaired and poisons new registrations), `has_cas_blob` (`line 261`) checks `st_size >= 0` (always true) instead of hash integrity, and `__init__` (`line 116`) adds the entire `settings.data_dir` (including `data/knowledge` and `data/backups`) to `self.allowed_roots`.
- **Impact:** Unhandled 500s on invalid numeric input, cross-project entity mutation across mismatched URL parameters, and silent reuse of bit-rotted CAS blobs.
- **Remediation:** Move numeric parsing inside service validators (`_number`/try-float raising `ValidationError`), enforce project ownership and parent `project_id` scoping on child IDs in `routes/projects.py`, verify SHA-256 on CAS dedup hits, and restrict `allowed_roots` to `artifacts_dir` and `evidence_dir`.

---

#### Explicit `AUD-0010` Behavioral & Caller Impact Verification (`app/services/knowledge_store.py:807-809` vs `896-910`)
- **Callers Checked Across Repo & Tests:** `app/` has **0** runtime callers of `knowledge_store.record_contradiction`; `tests/test_continuous_research_knowledge.py:20` and `tests/test_stage07_knowledge_governance.py:33` import `record_contradiction` but never invoke it (`tests/test_stage04_research_integrity.py:420` calls `EvidenceLedger.record_contradiction`, a distinct method).
- **Latent Behavioral & Security Regression Found:** The shadowed first definition (`lines 807-809`, `def record_contradiction(record_a_id: str, record_b_id: str, details: str = "")`) delegates to `record_knowledge_conflict(...)`, which enforces Stage 7 governance (`I-11`): inserts an unresolved conflict row in `knowledge_conflicts`, marks **both** records `contradicted`, **demotes `trust_tier` from `'reusable'`/`'reviewed'` to `'candidate'`, clears `reviewed_by`/`reviewed_at`/`review_notes`**, and flags impacts on both records. The active second definition (`lines 896-910`, `def record_contradiction(knowledge_id: str, contradicting_knowledge_id: str, reason: str = ...)`) has incompatible keyword parameter names (raising `TypeError` for `record_a_id`/`details` callers), creates **no** `knowledge_conflicts` ledger entry, updates only one record, and **leaves `trust_tier='reusable'` and `reviewed_by` intact on a contradicted record**. Remediation for `RT-C2` MUST keep the first (`record_knowledge_conflict`-backed) implementation (accepting legacy alias kwargs if needed) and delete the second!

---

### IQ-08 Defects (System Observatory, Machines/Infrastructure, SSH Hardware Probes, Backups, Database/Migrations & Operational Scripts)

#### `IQ08-01` — Plaintext Server Secret Exfiltration (`%QC_SECRET_KEY%` / `%QC_ADMIN_PASSWORD%`), SSRF Bypass & Arbitrary Key Read in SSH Hardware Probe
- **Severity:** `CRITICAL` | **Confidence:** `Confirmed`
- **Locations:**
  - `app/services/hardware_probe.py:155-275` (`probe_remote_ssh`)
  - `app/routes/machines.py:155-184, 256-284, 304-346` (`add_machine_submit`, `machine_inspect_ssh`, `htmx_probe_ssh`)
  - `app/services/machine_registry.py:82-124` (`register_machine`)
- **Routes:** `POST /api/machines/probe/ssh`, `POST /machines/{machine_id}/inspect-ssh`, `POST /machines/add`
- **Root Cause:**
  1. **Environment Secret Exfiltration & File Oracle:** `htmx_probe_ssh` passes user-controlled form field `ssh_key_path` directly to `probe_remote_ssh(..., key_path=ssh_key_path)`. Line 209 executes `expanded_key = Path(os.path.expandvars(os.path.expanduser(key_path.strip()))).resolve()` and line 211 returns `{"success": False, "error": f"SSH private key file not found at path: {expanded_key}"}`, which `htmx_probe_ssh` (`line 345-346`) renders directly back into the HTTP response! Submitting `ssh_key_path=%QC_SECRET_KEY%` (or `$QC_SECRET_KEY`) expands and returns the server's plaintext `QC_SECRET_KEY` and `QC_ADMIN_PASSWORD` to any authenticated user (allowing immediate forgery of `admin` session tokens and HMAC-signed `OperatorAuthority` objects). Submitting real file paths probes filesystem existence as `LocalSystem` and feeds arbitrary local files into Paramiko's `key_filename`.
  2. **Missing SSRF / Network Policy Validation:** While `test_tcp_reachability` (`line 15`) calls `validate_probe_target(host, port)`, `probe_remote_ssh` **never calls `validate_probe_target(host, port)`** (nor does `register_machine` validate `ip_address`), allowing SSH connection attempts to `127.0.0.1`, `169.254.169.254`, or arbitrary internal ports.
  3. **Socket/Thread Leak:** `client = paramiko.SSHClient()` is closed only on the happy path (`line 238`), not in a `finally:` block.
  *(Note on `AUD-0002`: `app/services/hardware_probe.py:167` actually uses `paramiko.RejectPolicy()`, not `AutoAddPolicy` — `AUD-0002`'s `affected_files` entry for `hardware_probe.py` is outdated, whereas the four vulnerabilities above in `hardware_probe.py` are newly discovered and active.)*
- **Reproduction Steps:** As any logged-in user, send `POST /api/machines/probe/ssh` with `ip_address=192.168.1.10`, `ssh_user=ubuntu`, `ssh_key_path=%QC_SECRET_KEY%`, and valid `csrf_token`. The HTML alert echoes `SSH private key file not found at path: C:\...\<actual_QC_SECRET_KEY>`.
- **Impact:** Full administrative takeover via `QC_SECRET_KEY` / `QC_ADMIN_PASSWORD` disclosure, SSRF to blocked metadata/internal endpoints, and `LocalSystem` file probing.
- **Remediation:** Remove user-supplied `ssh_key_path` (or restrict strictly to filenames without path separators/`%`/`$` inside a dedicated `~/.ssh` directory with no `expandvars` and generic error messages); call `validate_probe_target(host, port)` at the top of `probe_remote_ssh` and `register_machine`; wrap `SSHClient` in `try/finally: client.close()`.

---

#### `IQ08-02` — SQLite WAL Replay Corruption on `restore_backup` Over Existing Data Directories
- **Severity:** `CRITICAL` | **Confidence:** `Confirmed`
- **Locations:** `app/services/backup.py:962-1054` (`restore_backup`)
- **Entrypoints & Tables:** `restore_backup()`, `python -m app.services.backup restore` | All SQLite tables in `qwen_collective.db`
- **Root Cause:** Live Qwen Collective databases run in `WAL` mode (`PRAGMA journal_mode = WAL;` in `app/database.py:16`), creating `qwen_collective.db-wal` and `qwen_collective.db-shm` alongside `qwen_collective.db`. During `create_backup` (`backup.py:340`), the staged snapshot is converted to `PRAGMA journal_mode = DELETE;` and archived without `-wal`/`-shm`. However, during `restore_backup` (`line 968-969`), `shutil.copy2(stage_db, final_db)` overwrites `target_dir / "qwen_collective.db"` **without unlinking `qwen_collective.db-wal` or `qwen_collective.db-shm`** (and without checking for active open connections), and then immediately opens `sqlite3.connect(str(final_db))` (`line 1016`) to run `PRAGMA integrity_check`. SQLite sees the leftover `-wal` file on disk and replays/checkpoints stale WAL frames from the pre-restore database onto pages of the newly restored database — either corrupting B-tree structures immediately or mutating `final_db` on disk so that line 1047 (`calc_sha != comp["sha256"]`) raises `Post-restore checksum mismatch` **after** `final_db` has already been corrupted!
  - **Secondary Restore Integrity Bugs in `restore_backup`:**
    1. Additive-only directory overwrite (`lines 971-1009`): existing post-snapshot files in `target_dir/knowledge/`, `artifacts/`, and `evidence/` are never removed, so post-backup vault notes survive restore and get re-indexed into `knowledge_fts` on next startup.
    2. Double-counting (`lines 1028-1054`): `restored_files_count` starts at `1` and `total_restored_bytes` starts at `final_db.stat().st_size` (`lines 1028-1029`), and then the loop over `manifest_components` visits `"database/qwen_collective.db"` (`line 1032`) and adds `1` and `calc_size` a second time.
- **Reproduction Steps:**
  1. Open a WAL-mode database in `target_dir/qwen_collective.db`, create a backup with `create_backup()`, then perform additional writes so `qwen_collective.db-wal` is non-empty on disk without truncating the WAL.
  2. Call `restore_backup(archive_path, target_data_dir=target_dir)`.
  3. Observe `qwen_collective.db-wal` left intact during `shutil.copy2`, followed by either SQLite corruption or `RestoreError: Post-restore checksum mismatch` after `sqlite3.connect(final_db)` checkpoints stale WAL frames into `final_db`.
- **Impact:** Disaster-recovery restoration over an existing `data/` directory can corrupt the restored SQLite database or fail mid-restore leaving a corrupted `qwen_collective.db` on disk.
- **Remediation:** Refuse live overwrite if any connection holds locks on `final_db`; atomically stage the full restore directory (or unlink `qwen_collective.db-wal`, `qwen_collective.db-shm`, and `qwen_collective.db-journal` before atomically replacing `qwen_collective.db`, and clean/replace `knowledge/`, `artifacts/`, `evidence/` via backup-swap directories); initialize `restored_files_count = 0` and `total_restored_bytes = 0` before the `manifest_components` loop.

---

#### `IQ08-03` — Non-Admin Session Token Accepted for Production Restore, Broken CLI `restore --allow-production-overwrite`, Dead `SnapshotCoordination.write_barrier`, and `AUD-0034` Backup Test RCA
- **Severity:** `HIGH` | **Confidence:** `Confirmed`
- **Locations:**
  - `app/services/backup.py:78-130, 320, 855-886, 1124-1130, 1159-1167`
  - `tests/test_migration_robustness_and_backup.py:61-62, 159, 240-243, 277-279`
- **Root Cause:**
  1. **Privilege Escalation on `session_token` Restore (`backup.py:866-878`):** When `restore_backup(..., allow_production_overwrite=True, session_token=...)` is called, it validates `verify_session_token(session_token)` without checking `users.role == 'admin'` (unlike `create_operator_authority_from_session` in `knowledge_store.py:154-164`). Any ordinary non-admin user's session cookie passes production overwrite authorization.
  2. **Broken CLI Production Restore (`backup.py:1124-1130, 1159-1167`):** `main()` defines `--allow-production-overwrite` and `--operator-id`, but provides **no** `--session-token` flag and passes `session_token=None, operator_authority=None` to `restore_backup()`, which unconditionally raises `PermissionError("Plain string operator identities are strictly rejected")` at line 880. CLI production recovery is 100% non-functional.
  3. **Dead Write Barrier (`backup.py:101-129`):** `SnapshotCoordination.write_barrier()` has **zero callers** anywhere in `app/`, so `with SnapshotCoordination.snapshot_barrier():` (`line 320`) does not pause concurrent artifact/knowledge/DB mutations between the SQLite backup step (`line 331`) and the CAS/Vault file verification and copy steps (`lines 367-488`).
  4. **Exact RCA for Baseline Failure `AUD-0034` (`tests/test_migration_robustness_and_backup.py`):** Contrary to the hypothesis in `AUD-0034` step 2 ("may be polluted by a shared session DB"), this test creates an isolated `tempfile.mkdtemp()` DB (`line 51`), runs `apply_migrations(conn)` (`line 62`), takes a backup (`line 83`), runs `install_proposal_schema(mig_conn)` (`line 159`), and asserts at `line 243` that `software_review_items` does **not** exist in the pre-`install_proposal_schema` backup. Because `software_review_items` was later added to canonical `app/migrations.py:2538`, `apply_migrations(conn)` already creates `software_review_items` at line 62! Thus `AUD-0034(c)` is a **stale test assertion** (plus lines `277-279` write output to a hardcoded external directory `C:\Users\Matt C\.gemini\antigravity-ide\scratch\qwen-collective-integration\...`).
- **Remediation:** Route `session_token` validation in `restore_backup` through `create_operator_authority_from_session` + `validate_operator_authority(..., operation="restore")` (requiring admin role); add an authenticated CLI/admin-secret proof mechanism for offline CLI recovery; wire `write_barrier()` into `ArtifactService` and `write_note_atomic` (or document SQLite-first vs CAS-immutable ordering); update `test_migration_robustness_and_backup.py` to test migrating from version `N-1` to `N` and use `tmp_path`.

---

#### `IQ08-04` — Dead Controller DB Bloat Telemetry & Alerts (`settings.database_path` `AttributeError` Swallowed Every 5s) + Windows Process Handle Leak
- **Severity:** `MEDIUM` | **Confidence:** `Confirmed`
- **Locations:** `app/services/observatory/collector.py:139-145, 273-284` (`collect_process_memory_mb`, `collect_controller_telemetry`)
- **Tables:** `telemetry_samples`, `observatory_alert_rules`, `observatory_alerts`
- **Root Cause:**
  1. Line 277 reads `db_file = Path(settings.database_path)`, but `Settings` (`app/config.py:40`) defines `settings.db_path` (there is no `database_path` attribute). The `AttributeError` is caught by `except Exception: pass` (`line 282`) every 5 seconds, leaving `db_size_mb` and `db_wal_size_mb` permanently `None` (and furthermore `telemetry_samples` doesn't even persist `db_size_mb`). Consequently, the seeded alert rules `controller_db_bloat_warning` (`>= 500 MB`) and `controller_db_bloat_critical` (`>= 1500 MB`) (`storage.py:500-501`) can **never** fire!
  2. In `collect_process_memory_mb(pid)` (`lines 139-144`), when `pid is not None`, `k32.OpenProcess(...)` opens a Win32 process `HANDLE` `h`, but `k32.CloseHandle(h)` is only called inside `if h and k32.K32GetProcessMemoryInfo(...):`, leaking `h` whenever `K32GetProcessMemoryInfo` fails.
- **Reproduction Steps:** Run `collector.collect_controller_telemetry()`; observe `sample["db_size_mb"] is None` and `sample["db_wal_size_mb"] is None` even when `data/qwen_collective.db` exists.
- **Impact:** Silent blindness to SQLite/WAL runaway bloat (a known operational hazard given `scripts/compact_runaway_bloat.py`).
- **Remediation:** Replace `settings.database_path` with `settings.db_path` (and include WAL size or add a `db_wal_size_mb` rule), and close `h` in a `try/finally` block whenever `pid is not None and h`.

---

#### `IQ08-05` — Observatory Alerts for Unregistered `"controller-local"` Never Auto-Resolve, Acknowledged Alerts Spawn Infinite Duplicates & Unsynchronized Global State
- **Severity:** `MEDIUM` | **Confidence:** `Confirmed`
- **Locations:**
  - `app/services/observatory/storage.py:527-650` (`create_alert`, `resolve_alert`, `acknowledge_alert`)
  - `app/services/observatory/alerting.py:18-101` (`_HYSTERESIS_TRACKER`, `evaluate_telemetry_for_alerts`)
  - `app/services/observatory/collector.py:27-36` (`_PREV_STATE`)
- **Routes & Tables:** `GET /api/v1/observatory/alerts`, `POST /api/v1/observatory/alerts/{alert_id}/acknowledge` | Table: `observatory_alerts`
- **Root Cause:**
  1. **Unresolvable `NULL`-rewritten `node_id`:** On fresh startups before `/infrastructure` is visited, `'controller-local'` is not yet in `infrastructure_nodes`. `create_alert` (`lines 544-552`) detects this and rewrites `node_id = None` when inserting into `observatory_alerts`. When the alert condition clears, `resolve_alert(rule_name, "controller-local")` (`lines 610-628`) does **not** normalize missing `node_id`s to `None`, querying `WHERE node_id = 'controller-local'` and matching 0 rows — leaving the alert stuck in `'firing'` forever!
  2. **Broken `'acknowledged'` Lifecycle & Cooldown Calculation:** `create_alert` checks only `WHERE ... AND state = 'firing'` (`line 558`, ignoring `'acknowledged'`) and sets `cooldown_until = fired_at + 300s` (`line 583`) instead of `resolved_at + 300s`. When an operator acknowledges an ongoing incident (`state = 'acknowledged'`), 5 minutes after `fired_at` `create_alert` fires a brand-new duplicate `'firing'` alert row; and when the incident finally clears, `resolve_alert` (`WHERE ... AND state = 'firing'`, `line 620`) never transitions `'acknowledged'` alerts to `'resolved'`.
  3. **Thread-Safety:** `_HYSTERESIS_TRACKER` (`alerting.py:18`) and `_PREV_STATE` (`collector.py:27`) are module-level dicts mutated without locks across the background `SystemObservatoryEngine` thread and HTTP threads.
- **Impact:** Stuck phantom `'firing'` alerts, alert storms after operator acknowledgement, and race conditions on hysteresis state.
- **Remediation:** Call `ensure_controller_node()` at startup (or apply identical `node_id` normalization in `resolve_alert`), treat `state IN ('firing', 'acknowledged')` as active in both `create_alert` and `resolve_alert`, compute `cooldown_until` inside `resolve_alert` at resolution time, and guard `_HYSTERESIS_TRACKER` / `_PREV_STATE` with `threading.Lock()`.

---

#### `IQ08-06` — Wrong SQL Status Constants, Wrong Dict Key & ISO-8601 `'T'` vs Space Timestamp Bug in Observatory Analytics
- **Severity:** `MEDIUM` | **Confidence:** `Confirmed`
- **Locations:**
  - `app/services/observatory/analytics.py:150-161, 167-180, 360-380, 476-491`
  - `app/services/operational_health.py:98, 102-109, 228-234, 251-259`
- **Routes & Tables:** `GET /observatory`, `GET /api/v1/observatory/overview`, `GET /api/v1/observatory/tasks`, `GET /api/v1/observatory/inference`, `GET /api/v1/observatory/snapshots/latest`, `GET /api/v1/system/diagnostics` | Tables: `tasks`, `orchestration_tasks`, `inference_telemetry`
- **Root Cause:**
  1. `analytics.get_cluster_overview` (`line 154`) computes `queued_tasks` with `SUM(CASE WHEN status IN ('pending', 'approved') THEN 1 ELSE 0 END)`, but `tasks.status` (`app/services/tasks.py:12`) only ever uses `('draft', 'queued', 'running', 'awaiting_approval', 'completed', 'failed', 'cancelled')`. Thus `overview["tasks"]["queued"]` is **always `0`**.
  2. `analytics.get_task_and_worker_efficiency` (`line 483`) selects `SUM(CASE WHEN attempts > 1 THEN 1 ELSE 0 END) as retried_tasks`, then line 489 reads `orch_tasks.get("retried_orch_tasks")` (wrong key!), so `task_retry_overhead_percent` is **always `0.0`**.
  3. `analytics.py` (`lines 177, 361-376`) and `operational_health.py` (`lines 106, 257`) compare ISO-8601 `'T'`-formatted columns (`created_at`, `updated_at`, e.g. `2026-12-07T01:00:00+00:00`) against SQLite `datetime('now', '-24 hours')` (`2026-12-07 12:50:00`, space separator). Because ASCII `'T'` (`0x54`) > `' '` (`0x20`), every timestamp from `00:00` on the cutoff date compares `>=` the cutoff regardless of hour, overcounting windows by up to 24 extra hours.
- **Impact:** Observatory dashboard and `/api/v1/observatory/*` report `0` queued tasks, `0.0%` orchestrator retry overhead, and inflated 1h/24h/today/7d/30d token & velocity totals.
- **Remediation:** Use `status IN ('queued', 'awaiting_approval')`, fix `orch_tasks.get("retried_tasks")`, and pass parameterized Python UTC ISO-8601 cutoff timestamps (`(now - timedelta(...)).isoformat()`) to SQLite `WHERE created_at >= ?`.

---

#### `IQ08-07` — Unbounded `inference_telemetry` Growth & Repeated Full-Table Scans in Observatory Rollups
- **Severity:** `MEDIUM` | **Confidence:** `Confirmed`
- **Locations:** `app/services/observatory/storage.py:206-322` (`generate_minute_rollups`, `generate_hourly_rollups`, `enforce_retention_policy`)
- **Tables:** `inference_telemetry`, `telemetry_samples`, `telemetry_rollups_minute`, `telemetry_rollups_hour`
- **Root Cause:**
  1. `enforce_retention_policy` prunes `telemetry_samples`, `telemetry_rollups_minute`, `telemetry_rollups_hour`, and `resolved` `observatory_alerts`, but **never prunes `inference_telemetry`**.
  2. `generate_minute_rollups` (executed every 60 seconds by `engine.py:68-71`) queries `FROM telemetry_samples WHERE timestamp < replace(datetime('now', '-2 minutes'), ' ', 'T') GROUP BY node_id, bucket_time` with **no lower-bound `timestamp >= ...`** — re-scanning and grouping all 7 days of raw samples (~120,000+ rows/node) every 60 seconds just to `INSERT OR IGNORE` 1 new minute bucket! Similarly, `generate_hourly_rollups` re-scans all 30 days of `telemetry_rollups_minute` every hour.
- **Impact:** Progressive CPU/IO amplification every 60 seconds and unbounded `inference_telemetry` growth in `qwen_collective.db`.
- **Remediation:** Bound `generate_minute_rollups` with `WHERE timestamp >= ? AND timestamp < ?` (e.g. from `MAX(bucket_time)` in `telemetry_rollups_minute` or last 2 hours) and `generate_hourly_rollups` similarly; add configurable retention/archival for `inference_telemetry`.

---

#### `IQ08-08` — Fake Remote Node Capability Discovery/Verification & Hardcoded 4-Node Sync Allowlist in `infrastructure.py`
- **Severity:** `MEDIUM` | **Confidence:** `Confirmed`
- **Locations:** `app/services/infrastructure.py:174-233, 673-845` (`sync_from_existing_machines_and_vps`, `discover_node_capabilities`, `verify_capability`)
- **Routes & Tables:** `GET /infrastructure`, `POST /infrastructure/nodes/{node_id}/discover`, `POST /infrastructure/capabilities/{capability_id}/verify` | Tables: `infrastructure_nodes`, `infrastructure_capabilities`, `infrastructure_verifications`, `machines`, `vps_nodes`
- **Root Cause:**
  1. `discover_node_capabilities` (`lines 704-721`) reads `endpoint = vps_row["endpoint_url"].rstrip("/")`, **never sends any network request**, and unconditionally marks every capability on `node_id` as `discovery_status = 'discovered'`. For non-VPS worker nodes (`machines` table), `vps_row` is `None`, so discovery silently does nothing while returning a success banner.
  2. `verify_capability` (`lines 749-826`) executes probes **locally on the Windows controller** (`compile(...)`, `socket.socket(...)`, `os.access(settings.knowledge_dir, os.W_OK)`) even when `cap["node_id"]` is a remote Linux/VPS worker, and stamps `verification_status = 'verified'` in `infrastructure_capabilities` and `infrastructure_verifications`.
  3. `sync_from_existing_machines_and_vps` (`lines 179, 200`) hardcodes `WHERE id IN ('qwen-vps')` and `WHERE id IN ('desktop-worker-01', 'qwen-laptop', 'pi-brain', 'qwen-vps')`, so any new machine registered via `/machines/add` (`node-<hex>`) is never synced into `infrastructure_nodes` and can never become `is_scheduler_eligible` (`routes/machines.py:90-104`).
- **Impact:** Falsifies capability verification provenance (`AUD-04` / truthfulness invariant) for remote workers and prevents newly registered machines from entering the authoritative `infrastructure_nodes` registry.
- **Remediation:** Probe the actual target node (or worker heartbeat capability attestation) in `discover_node_capabilities` and `verify_capability` (refusing to mark remote capabilities `'verified'` from local controller checks), and remove the hardcoded ID allowlists in `sync_from_existing_machines_and_vps` (filtering instead on non-retired status).

---

#### `IQ08-09` — Operational Script Defects in `scripts/backup-windows.ps1` and `scripts/rotate-credentials.ps1` (+ Plaintext Node Tokens at Rest)
- **Severity:** `MEDIUM` | **Confidence:** `Confirmed`
- **Locations:**
  - `scripts/backup-windows.ps1:11-83`
  - `scripts/rotate-credentials.ps1:70-82`
  - `app/database.py:118, 197` (`inference_backends.api_key`, `vps_nodes.auth_token`)
- **Root Cause:**
  1. `scripts/backup-windows.ps1` creates a legacy `.zip` containing only `qwen_collective.db` and `knowledge/`, **omitting `artifacts/` (CAS blobs) and `evidence/`** and emitting no `manifest.json` — making archives created by the scheduled Windows backup script incomplete (re-introducing `F-17`) and unreadable by `app/services/backup.py` (`list_backups` / `verify_backup` / `restore_backup`).
  2. `scripts/rotate-credentials.ps1` (`lines 70-81`) calls `load_dotenv(Path(r'$EnvFile'))` **without `override=True`** and invokes `& $VenvPython -c "$SyncScript"` without `Set-Location $ProjectRoot`. If `QC_ADMIN_PASSWORD` is already in the environment, `ensure_default_admin()` hashes the *old* password instead of `$NewAdminPassword`; if run from `scripts\`, importing `app.config` fails with `ModuleNotFoundError` (or resolves relative `./data` to `scripts/data`).
  3. **Secret Leakage Check Across Exports/Snapshots/Backups:** Verified that `GET /api/v1/observatory/export` (`routes/observatory.py:240-289`), `GET /api/v1/observatory/snapshots/latest`, and `GET /api/v1/system/diagnostics` (`operational_health.py`) do **not** leak `vps_nodes.auth_token`, `worker_auth_tokens`, or `inference_backends.api_key`. However, `vps_nodes.auth_token` and `inference_backends.api_key` are stored in **plaintext** in `qwen_collective.db` (`database.py:118, 197`), so every backup archive (`database/qwen_collective.db`) contains plaintext external API keys and VPS bearer tokens alongside `users.password_hash` (contradicting `backup.py:16`'s docstring claim *"Zero secrets or credentials embedded in archives"*).
- **Remediation:** Delegate `scripts/backup-windows.ps1` directly to `& $VenvPython -m app.services.backup create ...`; add `Set-Location $ProjectRoot` and `load_dotenv(..., override=True)` to `scripts/rotate-credentials.ps1`; encrypt or exclude `vps_nodes.auth_token` / `inference_backends.api_key` (or restrict backup archive ACLs and update `backup.py` security documentation).

---

## Part 2 — Subsystem Assessments

1. **`projects_tasks_metrics` (`projects.py`, `tasks.py`, `metrics.py`, `proposals.py`, `routes/projects.py`, `routes/tasks.py`):**
   - Strong SQLite schema constraints (`app/migrations.py` triggers enforcing append-only `project_decisions`, immutable `metric_observations`, single active Path per project, and consistent task `project_id`/`path_id`/`stage_id` hierarchy).
   - Main weaknesses are cross-layer lifecycle gaps: pausing/cancelling/archiving a project or switching Paths leaves `'queued'` tasks dispatchable by workers (`IQ07-08`); `proposals.review_proposal` lacks single-transaction atomicity and permits editing terminal proposals (`IQ07-09`); `metrics.py` and `proposals.py` leak SQLite connections via `with get_db_connection() as conn:` (`IQ07-06`); and `routes/projects.py` lacks per-user ownership checks, child-to-project ID binding, and safe float parsing (`IQ07-10`).

2. **`knowledge_memory` (`knowledge.py`, `knowledge_meta.py`, `knowledge_store.py`, `learning.py`, `context_packet.py`, `routes/knowledge.py`):**
   - `knowledge_store.py` has well-designed HMAC-signed `OperatorAuthority`, human-review content-digest binding, and sensitive-data scanning for collective promotions, and both `knowledge.py` and `knowledge_store.py` sanitize FTS5 `MATCH` queries with `LIKE` fallbacks.
   - However, the legacy Markdown vault surface (`knowledge.py` + `routes/knowledge.py`) has a serious `category` path-traversal directory listing leak/DoS, symlink FTS indexing gap, and unrestricted file extension writes (`IQ07-03`); `learning.py` and `context_packet.py` leak connections via `with get_db_connection()` (`IQ07-06`); and `AUD-0010`'s active second `record_contradiction` definition dangerously bypasses Stage 7 `trust_tier` demotion and conflict-ledger logging if ever called.

3. **`artifacts_deliverables` (`deliverables.py`, `artifacts/service.py`, `artifacts/storage.py`, `upload_security.py`, `routes/deliverables.py`):**
   - Physical storage (`storage.py`) uses atomic temp-file writes and CSP/nosniff download headers, and `UploadSizeLimitMiddleware` handles `Content-Length` pre-rejection and RFC 7230 desync checks cleanly.
   - Critical gaps exist in authorization and query sanitization: `create_project_from_artifact` and the 3 web form POST endpoints in `routes/deliverables.py` allow cross-project IDOR access to private/revoked artifacts (`IQ07-01`); worker Bearer tokens (`node:*`) have global admin-equivalent access to all private artifacts (`IQ07-02`); `artifacts_fts MATCH ?` crashes with HTTP 500 on hyphens/dots/quotes/operators (`IQ07-04`); `_body()` swallows `PayloadTooLargeError` on chunked uploads (`IQ07-05`); `deliverables.py` has a project-wide acceptance fallback and unvalidated `art-*` linking (`IQ07-07`); and CAS dedup hits skip hash verification (`IQ07-10`).

4. **`observatory` (`observatory/engine.py`, `collector.py`, `storage.py`, `alerting.py`, `analytics.py`, `models.py`, `routes/observatory.py`, `operational_health.py`, `loop_detection.py`):**
   - Clean isolated daemon thread loop (`engine.py`) with per-step exception isolation so single probe errors do not kill background sampling, and zero secret leakage in CSV exports or JSON snapshots.
   - Multiple silent telemetry/analytics defects degrade operational truthfulness: `settings.database_path` typo disables controller DB/WAL bloat metrics and alerts (`IQ08-04`); `'controller-local'` `NULL`-node alerts never auto-resolve and `'acknowledged'` alerts duplicate every 5 minutes (`IQ08-05`); `tasks.queued` and `task_retry_overhead_percent` always report `0` due to wrong SQL status names and dict key typo, while `'T'` vs space timestamps overcount 24h windows (`IQ08-06`); and `inference_telemetry` has no retention pruning while minute/hour rollups re-scan full tables (`IQ08-07`).

5. **`machines_infrastructure` (`hardware_probe.py`, `machine_registry.py`, `infrastructure.py`, `vps.py`, `node_health.py`, `network_security.py`, `routes/machines.py`, `routes/infrastructure.py`):**
   - `network_security.py` and `node_health.py` are solid, and `hardware_probe.py` uses `paramiko.RejectPolicy()` (correcting `AUD-0002`).
   - However, `probe_remote_ssh` + `POST /api/machines/probe/ssh` has a **critical** `%ENV_VAR%` expansion secret-exfiltration vulnerability (`%QC_SECRET_KEY%` / `%QC_ADMIN_PASSWORD%`), arbitrary file existence oracle, and missing `validate_probe_target()` SSRF guard (`IQ08-01`); and `infrastructure.py` fakes remote capability discovery/verification locally on the controller while hardcoding 4 node IDs during machine sync (`IQ08-08`).

6. **`backup/database` (`backup.py`, `database.py`, `migrations.py`, `scripts/*`):**
   - `migrations.py` (`BEGIN IMMEDIATE` + `PRAGMA foreign_key_check` + `backup_before_migration`) and `scripts/compact_runaway_bloat.py` + `scripts/qwen-sandbox-runner.py` are well-engineered, and `backup.py` has strong tar-member traversal/symlink/bomb validation.
   - **Critical recovery defect:** `restore_backup` overwrites `qwen_collective.db` without removing leftover `qwen_collective.db-wal` / `-shm` files, causing stale WAL replay corruption on restore (`IQ08-02`). Furthermore, `session_token` production restore lacks an admin-role check while CLI `restore --allow-production-overwrite` is completely broken and `SnapshotCoordination.write_barrier` is uncalled (`IQ08-03`), and `scripts/backup-windows.ps1` + `scripts/rotate-credentials.ps1` have archival/CWD/`load_dotenv` defects (`IQ08-09`). Baseline failure `AUD-0034(c)` in `tests/test_migration_robustness_and_backup.py` is confirmed to be a stale assertion after `software_review_items` moved into canonical `app/migrations.py:2538`.

---

## Part 3 — Substantively Reviewed Files (`L3`/`L4`) for CIS `audit_coverage` Ledger

The following **43** repository files had their implementation logic substantively reviewed (`L3`/`L4`):

### IQ-07 Files (20 files)
1. `app/services/projects.py`
2. `app/services/tasks.py`
3. `app/services/metrics.py`
4. `app/services/proposals.py`
5. `app/services/learning.py`
6. `app/services/context_packet.py`
7. `app/services/knowledge.py`
8. `app/services/knowledge_meta.py`
9. `app/services/knowledge_store.py`
10. `app/services/deliverables.py`
11. `app/services/artifacts/__init__.py`
12. `app/services/artifacts/service.py`
13. `app/services/artifacts/storage.py`
14. `app/services/upload_security.py`
15. `app/routes/projects.py`
16. `app/routes/tasks.py`
17. `app/routes/knowledge.py`
18. `app/routes/deliverables.py`
19. `app/routes/files.py` (upload & `_body` chunked-limit interaction, lines 1-260)
20. `app/config.py`

### IQ-08 Files (23 files)
21. `app/main.py`
22. `app/database.py`
23. `app/migrations.py`
24. `app/services/backup.py`
25. `app/services/observatory/__init__.py`
26. `app/services/observatory/engine.py`
27. `app/services/observatory/collector.py`
28. `app/services/observatory/storage.py`
29. `app/services/observatory/alerting.py`
30. `app/services/observatory/analytics.py`
31. `app/services/observatory/models.py`
32. `app/routes/observatory.py`
33. `app/services/operational_health.py`
34. `app/services/loop_detection.py`
35. `app/services/node_health.py`
36. `app/services/network_security.py`
37. `app/services/hardware_probe.py`
38. `app/services/machine_registry.py`
39. `app/services/infrastructure.py`
40. `app/services/vps.py`
41. `app/routes/machines.py`
42. `app/routes/infrastructure.py`
43. Operational scripts & baseline test audited in full:
    - `scripts/compact_runaway_bloat.py`
    - `scripts/qwen-sandbox-runner.py`
    - `scripts/verify_vps_sandbox.py`
    - `scripts/build_retrieval_worker.py`
    - `scripts/probe_linux_sandbox.py`
    - `scripts/backup-windows.ps1`
    - `scripts/rotate-credentials.ps1`
    - `scripts/install-windows.ps1`
    - `scripts/start-windows.ps1`
    - `scripts/create-deliverables-zip.ps1`
    - `tests/test_migration_robustness_and_backup.py`