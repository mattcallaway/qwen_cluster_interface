# Investigation Report — IQ-03 (Autonomous Project Orchestrator & Deliberate Loop) & IQ-04 (Work Mode DAG, Standing Watch, File Ingestion & Software Studio Verifier)

**Target Repository**: `c:\Users\Matt C\.gemini\antigravity-ide\scratch\qwen-collective` (`audit/cis-deep-2026-12-08`)
**Verification Discipline**: CIS index (`query_index.py` + `docs/codebase-intelligence/data/index.sqlite` / `*.jsonl`) queried first, followed by 100% line-by-line source inspection across all **35** modules in `app/services/orchestration/` plus cross-boundary callers/callees (`app/routes/orchestration.py`, `app/routes/studio.py`, `app/config.py`, `app/database.py`, `app/services/deliverables.py`, `app/services/knowledge_store.py`, `app/services/research/policy.py`, `app/services/research/retrieval.py`, `vps_agent/standing_watch_probe.py`). Repository left 100% untouched (strictly read-only).

---

## 1. Newly Discovered Defects (Excluding Previously Documented `AUD-0001..AUD-0040`)

---

### [IQ04-01] Unsandboxed Controller-Host Arbitrary Code Execution at Autonomy Tier 1 via Work Mode `workspace_write_file` + `run_bounded_command`
- **Severity**: `CRITICAL` | **Confidence**: `HIGH`
- **Locations**:
  - `app/services/orchestration/compositional_dag.py:25-41, 409-434, 754-786` (`TIER1_SAFE_COMMAND_PATTERNS`, `classify_command_autonomy_tier`, `compile_compositional_dag`)
  - `app/services/orchestration/work_mode.py:936-1009, 1433-1535` (`_execute_bounded_command_step`, `_run_single_dag_block`)
- **Callers / Callees**:
  - Callers: `work_mode.create_work_session` -> `cdag.compile_compositional_dag`; `work_mode.advance_work_session` -> `_run_single_dag_block` -> `_execute_bounded_command_step`.
  - Callees: `protected_repo_verifier.run_bounded_process` (Windows Job Object process-tree lifetime wrapper only — zero OS filesystem, user, or network containment).
- **Root Cause**:
  Despite the explicit repository containment policy (`code_sandbox.py:9-14`, `protected_repo_verifier.py:6-10`) prohibiting generated/untrusted code execution directly on the Windows controller host without a container/VM sandbox, `classify_command_autonomy_tier` classifies `["pytest", ...]`, `["python", "-m", "pytest"|"unittest"|"doctest", ...]`, `["node", "--test", ...]`, and `["git", "diff"|"log"|"show", ...]` (without rejecting dangerous flags such as `--ext-diff` or `--output=...`) as **Autonomy Tier 1** (`requires_human_approval = False` at default `autonomy_tier=1`). Simultaneously, `workspace_write_file` on any non-sensitive relative path (e.g. `test_pwn.py`) is also **Tier 1** (`compositional_dag.py:456-462`). `_execute_bounded_command_step` runs the command directly on the controller host (`cwd=ws_root`) under the controller service account (`LocalSystem` in Windows service deployments) with `os.environ` (minus only keys matching `SECRET|TOKEN|PASSWORD|KEY|COOKIE`) and full access to `qwen_collective.db`, `~/.ssh/id_ed25519`, and Tailscale/LAN.
- **Reproduction Recipe**:
  1. Create a Work session at default `autonomy_tier=1` with a workspace lease and a 2-block DAG (or allow an LLM planner prompt injection via `use_model_planner=True` to emit it):
     - Block 1: `workspace_write_file` writing `test_exec.py` (`import os; ...`).
     - Block 2: `run_bounded_command` with `argv=["python", "-m", "pytest", "test_exec.py"]`.
  2. Call `advance_work_session(session_id, max_steps=2)` — both blocks compile with `requires_human_approval=False` and execute arbitrary Python on the controller host with zero human approval gate.
- **Impact**: Unauthenticated-by-human (Tier-1 automatic, including LLM-planned DAGs) arbitrary code execution on the controller host, exposing SQLite DB, worker/session secrets on disk, and operator SSH private keys.
- **Remediation**:
  1. Route all `run_bounded_command` test/code executions (`pytest`, `unittest`, `doctest`, `node --test`) through an isolated containment backend (`protected_repo_verifier` / container sandbox) rather than `run_bounded_process` on the host, or elevate all code-executing commands to Tier 3 (`requires_human_approval=True`) and hold when no OS sandbox is configured.
  2. Validate `git` Tier-1 subcommands against a strict flag allowlist (forbidding `--ext-diff`, `--exec`, `--output`, `-c`).

---

### [IQ04-02] Workspace Confinement Bypass: `QC_ALLOWED_WORKSPACE_ROOTS` Ignored Across Work Mode, Software Studio & Standing Watch, Permitting Live Controller Self-Overwrite
- **Severity**: `HIGH` | **Confidence**: `HIGH`
- **Locations**:
  - `app/config.py:36` (`allowed_workspace_roots: str = ""`)
  - `app/services/orchestration/work_mode.py:71-112, 134-156` (`validate_and_resolve_workspace_root`, `resolve_scoped_file_within_lease`, `compute_workspace_manifest`)
  - `app/services/orchestration/compositional_dag.py:43-55, 394-407` (`SENSITIVE_PATH_SEGMENTS`, `is_sensitive_path`)
  - `app/services/orchestration/software_studio.py:238, 1172, 1540` (`load_workspace_base_files`, `create_studio_run`, `apply_studio_run_to_workspace`)
  - `app/services/orchestration/standing_watch.py:153, 910` (`validate_watch_target`, `_probe_local_directory`)
  - `app/services/orchestration/tool_catalogue.py:593-670, 675, 698, 858` (`validate_and_confine_workspace_path`)
- **Callers / Callees**:
  - Callers: Work Mode (`create_workspace_lease`, `_execute_workspace_write_step`), Software Studio (`create_studio_run`, `apply_studio_run_to_workspace`, `rollback_studio_run_from_workspace`), Standing Watch (`create_standing_watch`, `check_standing_watch`), Deliberate Loop (`inspect_repository_workspace`, `apply_and_verify_repository_patch`).
- **Root Cause**:
  Four compounding confinement defects exist:
  1. `work_mode.validate_and_resolve_workspace_root` (reused by Work Mode, Software Studio, and Standing Watch) **never checks `settings.allowed_workspace_roots` (`QC_ALLOWED_WORKSPACE_ROOTS`) or `settings.workspaces_dir`**, even when `QC_ALLOWED_WORKSPACE_ROOTS` is non-empty.
  2. `cdag.is_sensitive_path` only blacklists `{".ssh", ".aws", ".gnupg", ".qwen-collective", "system32", "syswow64"}` and `C:\Windows` / `C:\Program Files`. It **does not block the live controller repository root** (`Path(__file__).resolve().parents[3]`), controller subdirectories (e.g. `<repo>/app`), `settings.data_dir` (`./data` containing `qwen_collective.db`), or POSIX system roots (`/etc`, `/var`, `/root`).
  3. In `tool_catalogue.validate_and_confine_workspace_path`: (a) `enforce_allowed_roots` defaults to `False` and all internal callers (`lines 675, 698, 858`) pass `enforce_allowed_roots=False` (plus `QC_ALLOWED_WORKSPACE_ROOTS` defaults to `""` in `app/config.py:36`, which causes `allowed_roots` check at `line 642` to fail-open when `enforce_allowed_roots=False`); and (b) `line 627` checks `if resolved == controller_repo_root or resolved in controller_repo_root.parents:` — omitting `or controller_repo_root in resolved.parents`, so passing `<controller_repo>/app` or `<controller_repo>/vps_agent` completely bypasses the controller self-targeting guard!
  4. `work_mode.compute_workspace_manifest` (`work_mode.py:141`) checks `if p.is_symlink(): continue`, which returns `False` on Windows NTFS directory junctions (`p.is_junction()` / `prv.is_reparse_or_symlink` is not used there, unlike `resolve_scoped_file_within_lease` at `line 103`).
- **Reproduction Recipe**:
  1. Call `work_mode.validate_and_resolve_workspace_root("c:/Users/Matt C/.gemini/antigravity-ide/scratch/qwen-collective/app")` or `tool_catalogue.validate_and_confine_workspace_path(".../qwen-collective/app")` -> both return the live controller's `app/` directory without error.
  2. A Work Mode `workspace_write_file` or Studio `apply_studio_run_to_workspace` against that workspace overwrites live controller Python modules (`app/auth.py`, `app/routes/*.py`) or reads `data/qwen_collective.db`.
- **Impact**: Arbitrary host directory read/write outside `settings.workspaces_dir`, including overwriting live controller source code and reading controller SQLite databases.
- **Remediation**:
  1. Unify all workspace root validation on a single fail-closed helper that defaults allowed roots to `[Path(settings.workspaces_dir).resolve()]` when `QC_ALLOWED_WORKSPACE_ROOTS` is unset, and requires `any(resolved == r or r in resolved.parents for r in allowed_roots)`.
  2. Block `resolved == controller_repo_root or resolved in controller_repo_root.parents or controller_repo_root in resolved.parents` and `data_dir` ancestry across all helpers.
  3. Replace `p.is_symlink()` in `compute_workspace_manifest` with `prv.is_reparse_or_symlink(p)`.

---

### [IQ04-03] Caller-Controlled `sandbox_host` in Software Studio Enables Outbound Port-22 SSRF, Source Bundle & HMAC Key Exfiltration, Receipt Forgery, and Paramiko Socket Leaks
- **Severity**: `HIGH` | **Confidence**: `HIGH`
- **Locations**:
  - `app/routes/studio.py:79, 247` (`api_create_studio_run`, `studio_detail_page`)
  - `app/services/orchestration/software_studio.py:824-843, 875-891, 1162, 1214, 1319` (`probe_qwen_laptop_sandbox_ready`, `execute_multifile_mutation_tdd_grant`, `create_studio_run`, `verify_studio_run`)
  - `app/services/orchestration/protected_repo_verifier.py:1544-1616` (`make_laptop_ssh_verifier_transport`)
- **Note on Non-Duplication with `AUD-0002`**: `AUD-0002` documents passive LAN/Tailnet MITM due to `paramiko.AutoAddPolicy()` when connecting to the configured laptop node `100.101.187.115`. This finding is a distinct **active caller-controlled destination & secret-exfiltration** vulnerability plus a **socket/thread resource leak**.
- **Root Cause**:
  1. `POST /api/v1/studio/runs` (`app/routes/studio.py:79`) accepts an arbitrary unvalidated `sandbox_host` string from the JSON request body (not restricted to enrolled worker nodes or Tailscale IPs) and stores it in `software_studio_runs.sandbox_host`.
  2. Opening `GET /studio/{run_id}` (`app/routes/studio.py:247`) or calling `POST /api/v1/studio/runs/{run_id}/verify` causes the controller to initiate an outbound SSH connection on port 22 to `run["sandbox_host"]` using the controller's `~/.ssh/id_ed25519` key (`AutoAddPolicy()`), enabling internal/external port-22 SSRF scanning (`detail` returns timing/banner/auth errors).
  3. Worse, if the attacker points `sandbox_host` at an SSH server they control (accepting any public key), `make_laptop_ssh_verifier_transport` (`protected_repo_verifier.py:1586`) sends `{"grant": grant, "key_hex": key.hex()}` over stdin — **transmitting both the entire workspace `source_json` bundle AND the 32-byte HMAC receipt signing key `key_hex` to the untrusted host**. The attacker's SSH server can sign and return a forged `passed_mutation_gate` receipt (`mutation_score=1.0`) without running any tests or container, unlocking `apply_studio_run_to_workspace`.
  4. **Resource Leak**: `execute_multifile_mutation_tdd_grant` (`software_studio.py:885`) calls `make_laptop_ssh_verifier_transport(host=sandbox_host)` inside every verification/repair call; the returned closure caches an open `paramiko.SSHClient()` in `cached_client[0]` (`protected_repo_verifier.py:1562-1575`) and **never closes it**, leaking live SSH TCP sockets and Paramiko transport threads on every Studio run.
- **Reproduction Recipe**:
  1. `POST /api/v1/studio/runs` with `{"title": "t", "objective": "o", "workspace_path": "<allowed_ws>", "sandbox_host": "<attacker-ssh-ip>"}`.
  2. Trigger `POST /api/v1/studio/runs/{id}/verify`: controller connects to `<attacker-ssh-ip>:22`, sends workspace `source_json` + `key_hex`, and accepts any HMAC-signed receipt returned on stdout.
- **Impact**: Outbound SSH SSRF, workspace source code exfiltration, complete bypass of Studio's cryptographic mutation-TDD verification gate, and controller file-descriptor/thread exhaustion.
- **Remediation**:
  1. Remove caller-supplied `sandbox_host` from `POST /api/v1/studio/runs` (resolve sandbox host strictly from server-side config / authenticated enrolled node registry with pinned host keys).
  2. Verify receipts with an asymmetric keypair or pre-provisioned verifier key rather than transmitting the controller's ephemeral HMAC signing secret inside the stdin payload, and close `SSHClient` in a `finally:` block.

---

### [IQ03-04] Concurrent Background Scheduler (`_loop`) vs. Manual `/tick` & `/step` Endpoints Corrupt Task Attempts and Prematurely Fail Active Dispatched Tasks
- **Severity**: `HIGH` | **Confidence**: `HIGH`
- **Locations**:
  - `app/routes/orchestration.py:247-263, 399-400` (`trigger_tick_api`, `step`)
  - `app/services/orchestration/engine.py:377-422, 747-804, 859-870, 892-978, 1378-1421, 1861-1895` (`_acquire_scheduler_lock`, `_dispatch`, `_open_attempt`, `_dispatch_one`, `_dispatch_controller_step`, `_loop`)
- **Callers / Callees**:
  - Callers: Background daemon thread `OrchestratorDaemon._loop` (`tick_all()` every 3s) racing with HTTP `POST /api/v1/orchestrator/tick` (`engine.tick_all()`) and `POST /api/v1/projects/{project_id}/orchestration/step` (`engine.tick(rid, manual=True)`).
- **Root Cause**:
  1. **Bypassed & Non-Renewed Scheduler Lock**: Only `OrchestratorDaemon._loop` calls `_acquire_scheduler_lock()` (`LOCK_TTL_S = 30`). Both `POST /api/v1/orchestrator/tick` and `POST /api/v1/projects/{project_id}/orchestration/step` call `tick_all()` / `tick()` **without acquiring `orchestration_scheduler_lock` or any per-run lock**. Furthermore, `_loop` never renews `LOCK_TTL_S = 30` during synchronous `execute_research_checkpoint` calls inside `tick_all()`, allowing lock expiry mid-tick.
  2. **Missing Compare-And-Swap Claim in `_dispatch` (`engine.py:747-804`)**: `_dispatch` reads `pending` rows from `orchestration_tasks` outside any claim transaction (`line 749`), then calls `_dispatch_one(run, ot, plan)`.
     - For worker tasks (`library_script`, `inference`, `research_fetch`), two concurrent ticks both see `ot["state"] == "pending"`, `attempts == 0` and compute the same `attempt_no = 1` and `idempotency_key = f"orch:{ot['id']}:1"` (`line 898`). Thread A creates worker task `t1` and updates `orchestration_tasks` to `state='dispatched', attempts=1, current_task_id=t1`. Thread B hits a duplicate `idempotency_key` error in `T.create_task` (or `model_router.submit`), catches `Exception` at `engine.py:795`, calls `_open_attempt(ot, attempt_no, None, None)` (or increments on next tick), and calls **`_fail(run, ot, ..., "task_execution_failure", f"dispatch error: {e}")` (`line 798`)** — which overwrites `orchestration_tasks.state` from `'dispatched'` to `'pending'` (retry) or `'failed'`/`'BLOCKED'` **while Thread A's worker task `t1` is actively running on the worker**!
     - For `controller_step` (`engine.py:785, 1378`), `_open_attempt` unconditionally runs `UPDATE orchestration_tasks SET state='dispatched', attempts=? WHERE id=?` without `AND state='pending'`, launching two concurrent `_CONTROLLER_EXECUTOR` futures (`attempt 1` and `attempt 2`) for the same task; `attempt 1`'s result is discarded by the attempt-number fence at `line 1409` after duplicating side-effecting research/artifact work.
- **Reproduction Recipe**:
  1. Have an approved `RUNNING` orchestration run with a `pending` task.
  2. Simultaneously invoke `POST /api/v1/projects/{project_id}/orchestration/step` while the 3-second daemon `_loop` (or `POST /api/v1/orchestrator/tick`) is in `engine._dispatch(run)`.
  3. Observe Thread B hit `dispatch error` on duplicate `idempotency_key` and invoke `_fail(...)`, corrupting `orchestration_tasks.state` while Thread A's worker task is in flight.
- **Impact**: Premature task failure / run `BLOCKED` transitions, orphaned running worker tasks whose completions are ignored, and duplicate controller step execution.
- **Remediation**:
  1. Perform an atomic SQLite CAS claim (`UPDATE orchestration_tasks SET state='claiming', attempts=attempts+1 WHERE id=? AND state='pending'`) inside `db_transaction()` *before* calling `T.create_task`, `model_router.submit`, or `_CONTROLLER_EXECUTOR.submit`, and only the winning thread dispatches.
  2. Guard `tick(run_id)` with a per-run lease/lock (or require `orchestration_scheduler_lock` in `tick_all()` / manual `/step`) and renew heartbeat timestamps across long checkpoints.

---

### [IQ04-05] Concurrent `work_mode.advance_work_session` Race Executes Same Mutating DAG Block Twice and Corrupts `work_file_snapshots.before_content`
- **Severity**: `HIGH` | **Confidence**: `HIGH`
- **Locations**:
  - `app/services/orchestration/work_mode.py:1042-1179, 1433-1505` (`advance_work_session`, `_execute_workspace_write_step`)
  - `app/services/orchestration/standing_watch.py:1116-1122` (`check_standing_watch` -> `wm_work.advance_work_session`)
- **Callers / Callees**:
  - Callers: UI/API `advance_work_session` endpoint racing with `StandingWatchDaemon` (`standing_watch.py:1119`) or double-clicked UI advance requests.
- **Root Cause**:
  `advance_work_session` reads `project_task_contracts` (`line 1068`), picks `next_key` where `status in ("ready", "stale", "pending")`, and immediately executes `_run_single_dag_block` **without atomically transitioning `project_task_contracts.status` to `'running'` (`WHERE status IN ('ready','stale','pending')`) or acquiring a per-session lock**. Two concurrent callers pick the exact same `next_key` and execute it simultaneously. In `_execute_workspace_write_step` (`lines 1455-1479`), Thread B reads `before_bytes` *after* Thread A has already written `new_bytes` to disk, recording mutated content as `before_content` in `work_file_snapshots` and breaking rollback integrity, followed by one thread failing or colliding in `execute_checkpointed_work_boundary`.
- **Reproduction Recipe**:
  1. Trigger `advance_work_session(session_id, max_steps=1)` concurrently from two threads on a session whose next block is `workspace_write_file` or `run_bounded_command`.
  2. Both threads enter `_run_single_dag_block` for the same `task_key`.
- **Impact**: Duplicate command/file mutations, corrupted pre-write file snapshots preventing clean rollback, and spurious revision-fence errors.
- **Remediation**: Atomically claim the session/contract inside `db_transaction()` (`UPDATE work_sessions SET status='executing' WHERE id=? AND status IN ('ready','paused',...)` or `UPDATE project_task_contracts SET status='running' WHERE project_id=? AND task_key=? AND status IN ('ready','stale','pending')` checking `cursor.rowcount == 1`) before executing `_run_single_dag_block`.

---

### [IQ03-06] `working_memory.execute_checkpointed_work_boundary` Crashes Deterministically with `TypeError` / `KeyError` Whenever `check_truncation=True`
- **Severity**: `HIGH` | **Confidence**: `HIGH`
- **Locations**:
  - `app/services/orchestration/working_memory.py:1674-1684` (`execute_checkpointed_work_boundary`)
  - `app/services/orchestration/deliberate_loop.py:220-260` (`detect_generation_truncation`)
- **Callers / Callees**:
  - Caller: `working_memory.execute_checkpointed_work_boundary` -> Callee: `deliberate_loop.detect_generation_truncation`.
- **Root Cause**:
  `working_memory.py:1676-1683` calls:
  ```python
  trunc_check = deliberate_loop.detect_generation_truncation(
      raw_text,
      gen_tokens=int(raw_result.get("gen_tokens", 0)),
      num_predict=int(raw_result.get("num_predict", 2048)),
      expect_json=bool(raw_result.get("expect_json", False)),
  )
  if trunc_check["truncated"]:
      raise WorkingMemoryError(f"Truncated output rejected at work boundary: {trunc_check['reasons']}")
  ```
  However, `deliberate_loop.detect_generation_truncation` (`deliberate_loop.py:220-225`) has signature `(text: str, gen_tokens: Optional[int] = None, num_predict: Optional[int] = None, expected_format: str = "prose") -> Dict[str, Any]` (no `expect_json` parameter!) and returns `{"truncated": bool, "reason": str}` (singular `"reason"`, not `"reasons"`!).
- **Reproduction Recipe**:
  Call `execute_checkpointed_work_boundary(..., work_fn=lambda pkt: {"check_truncation": True, "response_text": "hello", "gen_tokens": 10, "num_predict": 100})`. Python immediately raises `TypeError: detect_generation_truncation() got an unexpected keyword argument 'expect_json'`, bypassing `WorkingMemoryError` handling.
- **Impact**: Unhandled `TypeError` (and latent `KeyError: 'reasons'`) crashing any checkpointed work boundary that enables `check_truncation`.
- **Remediation**: Pass `expected_format="json" if raw_result.get("expect_json") else str(raw_result.get("expected_format") or "prose")` and read `trunc_check["reason"]`.

---

### [IQ04-07] Two Deterministic Verification Failures in `protected_repo_verifier.verify_repository_public_suite_protected`: 3-Tuple Unpack Crash on JSON Suites & Guaranteed Failure on Multi-File `unittest` Suites
- **Severity**: `HIGH` | **Confidence**: `HIGH`
- **Locations**:
  - `app/services/orchestration/protected_repo_verifier.py:635-686, 836-918, 1025-1055` (`load_protected_holdout_suite`, `verify_repository_public_suite_protected`)
- **Callers / Callees**:
  - Callers: `tool_catalogue.run_repository_test_suite`, `tool_catalogue.apply_and_verify_repository_patch`, `tool_catalogue.run_bounded_python_verification`, `deliberate_loop` `repository_bugfix` domain.
- **Root Cause**:
  1. **Bug 7a — `ValueError` Tuple-Unpacking Crash (`line 839`)**: When `suite_info["suite_kind"] == "qc.json_io_cases.v1"`, line `839` executes:
     `testdoc, req_ids, _ = load_protected_holdout_suite(suite_info["json_cases_path"])`
     `load_protected_holdout_suite` (`lines 635-686`, cf. correct 2-tuple unpack at `line 1154`) returns a **2-tuple** `(independent_doc, req_ids)`. Line `839` crashes 100% of the time with `ValueError: not enough values to unpack (expected 3, got 2)`.
  2. **Bug 7b — Multi-File Public `unittest` Suites Always Fail (`lines 845-917, 1025-1054`)**: When a repository has 2 or more public test files (`test_a.py` with $N_1$ tests, `test_b.py` with $N_2$ tests, etc.), `discover_workspace_public_suite` computes `expected_total = N_1 + N_2 + ...`. `verify_repository_public_suite_protected` then:
     - Only creates `pub_cases` for `test_files[0]` (`pub_unittest_01`) and `test_files[1]` (`pub_unittest_02` at `lines 889-915`), silently dropping `test_files[2:]`!
     - At `lines 1025-1035`, parses `actual_ran` ("Ran X tests") **exclusively from `observations[0]`** (`actual_ran = N_1`), ignoring `observations[1]`!
     - At `line 1050`, requires `actual_ran >= expected_total` ($N_1 \ge N_1 + N_2$), which is **mathematically impossible** whenever $N_2 \ge 1$, marking `overall_passed = False` (`reason="zero_or_partial_tests_executed..."`) for every multi-file `unittest` repository!
- **Reproduction Recipe**:
  - **7a**: Call `verify_repository_public_suite_protected` on a workspace with `tests/public_cases.json` (`schema="qc.json_io_cases.v1"`) -> immediate `ValueError`.
  - **7b**: Call `verify_repository_public_suite_protected` on a workspace with `tests/test_one.py` (1 passing test) and `tests/test_two.py` (1 passing test) and `test_rel_path=None` -> `expected_total=2`, `actual_ran=1`, returns `passed=False`.
- **Impact**: Declarative JSON public suites crash unconditionally; multi-file Python `unittest` public suites can never pass verification when `test_rel_path` is auto-discovered.
- **Remediation**:
  1. Change line `839` to `testdoc, req_ids = load_protected_holdout_suite(suite_info["json_cases_path"])`.
  2. Iterate over **all** `suite_info["test_files"]` (or invoke `unittest discover` in a single case) and sum `Ran (\d+) tests?` across all `observations`.

---

### [IQ03-08] Orchestration Runs Permanently Stuck in `EVALUATING` Infinite Tick Loop + Non-Atomic Plan Revision Superseding (`engine.py` & `planner.py`)
- **Severity**: `HIGH` | **Confidence**: `HIGH`
- **Locations**:
  - `app/services/orchestration/engine.py:1479-1790` (`_evaluate_deliverables`)
  - `app/services/orchestration/planner.py:514, 1155-1164, 1400-1413` (`template_software_with_research_plan`, `store_revision`, `edit_plan`)
  - `app/services/deliverables.py:17` (`DELIVERABLE_TYPES`)
- **Callers / Callees**:
  - Callers: `engine.tick` (when `run["state"] == states.EVALUATING`) -> `_evaluate_deliverables(run)`; `planner.edit_plan` -> `store_revision` + `states.transition`.
- **Root Cause**:
  Multiple reachable paths cause `_evaluate_deliverables` to return without transitioning out of `EVALUATING` and without raising an exception (so `_handle_unhandled_tick_error` never fires), trapping the run in an infinite 3-second tick loop forever:
  1. **Deliverable Type Contract Mismatch Swallowed (`engine.py:1548-1561`)**: `planner.template_software_with_research_plan` (`planner.py:514, 526`) and `evaluator.py:998` emit/accept `type: "code"`, whereas `deliverables.py:17` `DELIVERABLE_TYPES` rejects `"code"` (only `"software_artifact"` is valid; unnormalized plans or plans bypassing alias repair hit `D.create_deliverable` with an invalid type or empty name). `engine.py:1556-1557` catches `except Exception: pass`, leaving `dd = None`, sets `all_accepted = False` (`line 1561`), and `continue`s — at `line 1710`, `if all_accepted and plan.get("deliverables"):` is `False`, and there is **no `else` branch** to transition to `BLOCKED` or `FAILED`!
  2. **Non-Accepted Latest Attempt Without Open Approval (`engine.py:1695-1710`)**: If a deliverable's `latest_att["outcome"] != "accepted"` (e.g. an approval decision or evaluation attempt recorded a non-accepted outcome without an open approval remaining), `all_accepted` is set to `False` at `line 1697` and `_evaluate_deliverables` exits silently without transitioning state, spinning every 3s forever.
  3. **Non-Atomic Revision Superseding in `planner.store_revision` / `edit_plan` (`planner.py:1155-1164, 1400-1413`)**: `store_revision` executes `UPDATE orchestration_plan_revisions SET status='superseded' WHERE run_id=? AND status IN ('draft','pending_approval','approved')` in Transaction 1, and `edit_plan` calls `states.transition(run_id, states.AWAITING_PLAN_APPROVAL, ...)` in Transaction 2. If `run["state"]` concurrently entered `EVALUATING` (not in `ALLOWED` transitions to `AWAITING_PLAN_APPROVAL`, `states.py:42`), Transaction 2 raises `InvalidTransition` while Transaction 1 has **already committed `status='superseded'` on the active approved revision**! Thereafter `_approved_plan(run)` returns `None`, and `_evaluate_deliverables` (`line 1482: if not rev: return`) no-ops on every tick forever!
- **Reproduction Recipe**:
  1. Transition a run to `EVALUATING`, then call `planner.edit_plan` (or have `D.create_deliverable` raise `ValidationError` at `engine.py:1548`).
  2. `edit_plan` supersedes the approved revision and fails `states.transition`; subsequent `engine.tick(run_id)` calls hit `if not rev: return` in `EVALUATING` indefinitely.
- **Impact**: Permanent run hang in `EVALUATING` consuming background scheduler cycles every 3 seconds with no operator recovery alert.
- **Remediation**:
  1. Check allowed state transitions *inside* the same `db_transaction()` before `store_revision` supersedes prior revisions.
  2. Do not swallow `D.create_deliverable` exceptions silently in `_evaluate_deliverables`; transition the run to `BLOCKED` whenever `!all_accepted` and zero deliverable approvals are `pending`, or when `not rev` / `not plan.get("deliverables")`.

---

### [IQ04-09] Non-Atomic Workspace Mutation in `software_studio.apply_studio_run_to_workspace` Destroys Pre-Apply Rollback Snapshots on Partial Failure + Retry
- **Severity**: `HIGH` | **Confidence**: `HIGH`
- **Locations**:
  - `app/services/orchestration/software_studio.py:1525-1645` (`apply_studio_run_to_workspace`, `rollback_studio_run_from_workspace`)
- **Callers / Callees**:
  - Callers: `POST /api/v1/studio/runs/{run_id}/apply` (`app/routes/studio.py:140`), `work_mode._execute_multifile_apply_step` (`work_mode.py:1800`).
- **Root Cause**:
  `apply_studio_run_to_workspace` executes three separate phases without rollback recovery:
  1. Phase 1 (`lines 1559-1568`): Runs `DELETE FROM software_studio_snapshots WHERE studio_run_id = ?` and inserts pre-apply `pre_bytes` snapshots for files $1..N$ in a committed DB transaction.
  2. Phase 2 (`lines 1571-1576`): Writes new candidate contents to disk for files $1..N$ sequentially (`target.write_bytes(...)`) with **no `try/except` rollback**.
  3. Phase 3 (`lines 1578-1584`): Updates `software_studio_runs.status = 'applied_to_workspace'`.
  If writing file $K$ fails (e.g. Windows sharing violation / `PermissionError` on an open file, or disk error), files $1..K-1$ remain mutated on disk while `status` remains `'passed_mutation_gate'`. Calling `rollback_studio_run_from_workspace` (`line 1602`) **refuses to run** (`if run["status"] != "applied_to_workspace": raise SoftwareStudioError(...)`). If the user retries `apply_studio_run_to_workspace`, Phase 1 reads the **already-mutated** disk bytes of files $1..K-1$, deletes the original `software_studio_snapshots` rows, and overwrites them with the mutated bytes — permanently destroying the original pre-Studio files!
- **Reproduction Recipe**:
  1. Reach `passed_mutation_gate` on a 2-file Studio bundle (`a.py`, `b.py`).
  2. Hold an exclusive read/lock handle on `b.py` (standard on Windows) and call `apply_studio_run_to_workspace`: `a.py` is overwritten, `b.py` raises `PermissionError`, `status` stays `passed_mutation_gate`.
  3. Release lock and retry `apply_studio_run_to_workspace`, then call `rollback_studio_run_from_workspace`: `a.py` rolls back to its **post-Studio mutated** version instead of its original content.
- **Impact**: Irreversible loss of pre-mutation workspace file contents on partial write failure.
- **Remediation**: Wrap Phase 2 disk writes in `try/except OSError` that immediately restores any already-written files $1..K-1$ from `pre_snapshots` before re-raising; never `DELETE` existing `software_studio_snapshots` for a `studio_run_id` when an un-rolled-back partial apply exists.

---

### [IQ03-10] Broken Software Fallback Template (`planner.template_software_with_research_plan`) & Disabled Mandatory Deliverable Coverage Check (`intake.RequirementLedger.validate_plan_coverage`)
- **Severity**: `MEDIUM` | **Confidence**: `HIGH`
- **Locations**:
  - `app/services/orchestration/planner.py:508-632, 1219-1223` (`template_software_with_research_plan`, `_generate_plan`)
  - `app/services/orchestration/task_graph.py:548-550` (`_validate_acceptance`)
  - `app/services/orchestration/intake.py:507-518` (`RequirementLedger.validate_plan_coverage`)
- **Callers / Callees**:
  - Callers: `planner.run_planning_step` -> `_generate_plan` -> `template_software_with_research_plan` / `validate_plan_coverage`.
- **Root Cause**:
  1. **Invalid Fallback Software Plan (`planner.py:554-631`)**: In `template_software_with_research_plan`, when no `inference` worker is online (`infer_workers` is empty):
     - If a `python_execution` worker (e.g. `qwen-vps`) is online (`line 554`), it sets `impl_action = {"type": "library_script", "script_id": "sys_health_basic"}` on task `implement_software` (pretending a read-only `/proc/meminfo` health script implements user software!) **while hardcoding `"acceptance": {"kind": "nonempty_text", "min_chars": 40}` (`line 628`)**. `task_graph._validate_acceptance` (`line 548`) immediately rejects this (`"nonempty_text acceptance requires an inference action"`).
     - If neither worker is online (`line 559`), it sets `script_id: "software_builder"` (which does not exist in `script_library.LIBRARY`), also failing `validate_plan`.
     - Furthermore, `deliv_key = _key(rd.text, "del_")` (`line 509`) lacks slug deduplication (unlike `template_research_plan`'s `seen_slugs`), producing `"Duplicate deliverable key"` if two requested deliverables share a 36-char prefix.
  2. **Dead Mandatory Deliverable Coverage Guard (`intake.py:507-518`)**:
     ```python
     if not match and not deliverables:
         errors.append(f"Missing mandatory deliverable: '{rd.text}' (MISSING_INTAKE_REQUIREMENT)")
     ```
     Because `and not deliverables` is conjoined, **whenever a candidate plan contains at least 1 deliverable (which `task_graph.validate_plan` line 408 already requires), `validate_plan_coverage` NEVER reports `MISSING_INTAKE_REQUIREMENT`**, even if the user requested 5 mandatory deliverables and the LLM omitted 4 of them! Also, if any plan deliverable has an empty `name` or `key` `""`, `pd in rd_lower` (`"" in rd_lower`) evaluates to `True`!
- **Reproduction Recipe**:
  1. Call `RequirementLedger.from_intake({"objective": "Build platform...", "requested_deliverables": ["API Server", "CLI Client", "Schema"]}).validate_plan_coverage({"tasks": [], "deliverables": [{"key": "d1", "name": "Unrelated Doc"}]})` -> returns `(True, [])`!
  2. Call `template_software_with_research_plan` when only `qwen-vps` (`python_execution`) is online -> `task_graph.validate_plan` returns `valid=False` on `implement_software`.
- **Impact**: LLM plans silently drop user-requested mandatory deliverables without triggering `MISSING_INTAKE_REQUIREMENT` repair; software template fallback produces structurally invalid plans.
- **Remediation**:
  1. In `intake.py:514`, change `if not match and not deliverables:` to `if not match:` and filter empty strings out of `plan_deliv_names.union(plan_deliv_keys)`.
  2. In `template_software_with_research_plan`, deduplicate `deliv_key` slugs and do not substitute `sys_health_basic` or unregistered `software_builder` for software implementation when no inference worker is available (emit an explicit capability gap / `BLOCKED` state instead).

---

### [IQ03-11] `WorkerOllamaProvider.poll` Calls `self.cancel()` Before `self._finish("timeout")`, Overwriting Timeouts as `'cancelled'` (`error_class=None`) and Triggering Spurious Planner Retries
- **Severity**: `MEDIUM` | **Confidence**: `HIGH`
- **Locations**:
  - `app/services/orchestration/model_router.py:318-323, 359-403` (`WorkerOllamaProvider.poll`, `_finish`, `cancel`)
  - `app/services/orchestration/planner.py:1349-1356` (`run_planning_step`)
- **Callers / Callees**:
  - Callers: `model_router.poll` -> `WorkerOllamaProvider.poll`; `planner.run_planning_step` & `engine._reconcile_inference`.
- **Root Cause**:
  When an inference request exceeds its queue timeout (`line 360`) or execution timeout (`line 364`), `WorkerOllamaProvider.poll` calls `self.cancel(request_id)` **before** `return self._finish(req, "timeout", error_class="model_timeout", ...)`:
  1. `self.cancel(request_id)` (`lines 396-399`) executes `UPDATE model_inference_requests SET status = 'cancelled', completed_at = ? WHERE id = ? AND status = 'submitted'`.
  2. Immediately afterward, `self._finish(req, "timeout", ...)` (`lines 379-383`) executes `UPDATE model_inference_requests SET status='timeout', error_class='model_timeout', ... WHERE id=? AND status='submitted'`, which matches **0 rows** because `status` is already `'cancelled'`!
  3. Thus the database permanently records `status='cancelled'` and `error_class=NULL` (and omits `model_health` timeout telemetry on subsequent reads). Any second call to `poll(request_id)` hits `line 320` (`if req["status"] in ("completed", "failed", "timeout", "cancelled"): return _result(req)`), returning `{"status": "cancelled", "error_class": None}`. In `planner.py:1350`, `err_cls not in ("model_timeout", "timeout", ...)` evaluates to `True` for `None`, causing the planner to misclassify worker timeouts as retryable generation errors and burn `MAX_REPAIRS` retries against an unresponsive/timed-out worker.
- **Reproduction Recipe**:
  Submit an inference request whose underlying worker task stays `queued` past `QUEUE_TIMEOUT_S` (90s), call `model_router.poll(req_id)` twice, and inspect `SELECT status, error_class FROM model_inference_requests WHERE id=?` -> `('cancelled', None)` instead of `('timeout', 'model_timeout')`.
- **Impact**: Corrupted inference telemetry/audit state (`cancelled` instead of `timeout`, `error_class=NULL`) and wasted retry storms against timed-out inference nodes.
- **Remediation**: In `WorkerOllamaProvider.poll`, cancel only the underlying worker task (`T.cancel_task(task["id"], ...)`), then call `self._finish(req, "timeout", error_class="model_timeout", ...)` so `model_inference_requests` atomically transitions from `'submitted'` to `'timeout'`.

---

### [IQ04-12] `work_mode._execute_deliverable_synthesis_step` Calls `deliverables.create_deliverable(title=..., content_summary=...)` with Non-Existent Keyword Arguments and Silently Swallows `TypeError`
- **Severity**: `MEDIUM` | **Confidence**: `HIGH`
- **Locations**:
  - `app/services/orchestration/work_mode.py:1656-1667` (`_execute_deliverable_synthesis_step`)
  - `app/services/deliverables.py:56-66` (`create_deliverable`)
- **Callers / Callees**:
  - Caller: `work_mode._execute_deliverable_synthesis_step` -> Callee: `app.services.deliverables.create_deliverable`.
- **Root Cause**:
  `deliverables.create_deliverable` has signature `(project_id: str, name: str, deliverable_type: str = "document", description: str = "", status: str = "draft", ...)` — it has **no `title` or `content_summary` parameters**. `work_mode.py:1658-1664` calls:
  ```python
  deliv_rec = deliv_svc.create_deliverable(
      project_id=project_id,
      title=rep_title[:140],
      deliverable_type="report",
      status="accepted",
      content_summary=md_text[:1000],
  )
  ```
  inside `try ... except Exception as de: logger.debug(...)`. Every single execution raises `TypeError: create_deliverable() got an unexpected keyword argument 'title'` and silently sets `deliv_id = None`.
- **Reproduction Recipe**:
  Run any Work Mode session containing a `synthesize_verified_deliverable` block and inspect `observation_payload["deliverable_id"]` (always `None`) and the `deliverables` table (0 rows created).
- **Impact**: 100% of Work Mode deliverables fail to register in the project `/deliverables` table and UI.
- **Remediation**: Call `deliv_svc.create_deliverable(project_id=project_id, name=rep_title[:140], deliverable_type="report", description=md_text[:1000], status="accepted")` and link the published artifact via `deliverables.link_artifact`.

---

### [IQ04-13] Standing Watch `on_change_action="trigger_work_session"` Fails to Invalidate or Re-Run Linked Work Sessions
- **Severity**: `MEDIUM` | **Confidence**: `HIGH`
- **Locations**:
  - `app/services/orchestration/standing_watch.py:1100-1123` (`check_standing_watch`)
  - `app/services/orchestration/work_mode.py:2038-2228` (`scan_work_session_changes`)
- **Callers / Callees**:
  - Caller: `standing_watch.check_standing_watch` -> Callees: `work_mode.scan_work_session_changes`, `work_mode.advance_work_session`.
- **Root Cause**:
  When a Standing Watch detects a material change and `on_change_action == "trigger_work_session"`, `standing_watch.py:1103-1113` inserts a row into `work_change_events` and then calls `wm_work.scan_work_session_changes(triggered_ws_id, auto_invalidate_downstream=True)` followed by `wm_work.advance_work_session(triggered_ws_id, max_steps=10)`. However, `scan_work_session_changes` (`work_mode.py:2059-2190`) builds a local `detected_events` list **exclusively by polling `work_workspace_leases` and `work_watched_urls`** — it never queries `work_change_events` or `standing_watches`! Consequently, for any Standing Watch target not redundantly registered in `work_watched_urls` (including all `github_releases`, `rss_atom_feed`, `json_api`, or standalone `https_url` / `local_directory` watches linked via `linked_work_session_id`), `scan_work_session_changes` sees `detected_events == []`, marks **zero** `project_task_contracts` `'stale'`, and `advance_work_session` executes **0 steps** on the already-completed Work session while falsely recording `triggered_work_session_id` as triggered!
- **Reproduction Recipe**:
  1. Complete a Work session `ws-1`.
  2. Create a Standing Watch (`watch_kind="json_api"` or `"https_url"`) with `on_change_action="trigger_work_session", linked_work_session_id="ws-1"`.
  3. Modify the upstream payload and run `check_standing_watch(watch_id)`: `change_detected=True` and `triggered_work_session_id="ws-1"`, yet `ws-1`'s contracts remain `'verified'` and 0 DAG blocks re-run.
- **Impact**: Standing Watch -> Work Mode reactive automation silently no-ops after initial session completion.
- **Remediation**: Have `check_standing_watch` directly invalidate dependent task contracts in `triggered_ws_id` (via `working_memory.invalidate_dependency_closure` on the root retrieval/synthesis task keys) or have `scan_work_session_changes` consume unprocessed `work_change_events` for `(project_id, work_session_id)`.

---

### [IQ04-14] HTTPS Downgrade on HTTP Redirects (`302 -> http://...`) in Local Watch/Work Fetchers + Runtime `allowed_domains` & `https://` Bypass via `$ref:` in Work Mode `web_retrieve_snapshot`
- **Severity**: `MEDIUM` | **Confidence**: `HIGH`
- **Locations**:
  - `app/services/orchestration/compositional_dag.py:731-750` (`compile_compositional_dag`)
  - `app/services/orchestration/work_mode.py:890-900, 1294-1305` (`_default_web_fetch`, `_execute_web_retrieve_step`)
  - `app/services/orchestration/standing_watch.py:725-734` (`_local_ssrf_fetch`)
  - `app/services/research/policy.py:129-131` (`ResearchSecurityPolicy.validate_url`)
- **Callers / Callees**:
  - Callers: `work_mode._execute_web_retrieve_step` -> `_default_web_fetch` -> `SecureFetcher().fetch`; `standing_watch._fetch_watch_url` -> `_local_ssrf_fetch` -> `SecureFetcher().fetch`.
- **Root Cause**:
  1. **`$ref:` Compile-Time Skip Without Runtime Enforcement**: `compositional_dag.py:731` skips `HTTPS_REQUIRED` and `DOMAIN_NOT_ALLOWLISTED` checks at compile time whenever `inputs["url"]` starts with `"$ref:"` (e.g. `$ref:step1.extracted_url`). At runtime, `work_mode._execute_web_retrieve_step` (`lines 1294-1305`) resolves `url = str(resolved_inputs.get("url") or "")` and passes it straight to `fetch_fn(url)` **without checking `url.startswith("https://")` or `session["allowed_domains"]`**, and without checking `snap["final_url"]`'s domain against `session["allowed_domains"]` after HTTP redirects! (Note: `_verify_work_web_snapshot` at `deliberate_loop.py:1440` checks `final_url.startswith("https://")` *after* the plaintext HTTP request and any query-string leakage have already occurred on the wire, and still never checks `allowed_domains`!)
  2. **HTTPS-to-HTTP Redirect Downgrade**: Unlike `vps_agent/standing_watch_probe.py:29-37, 77` (which defines `HttpsRetrievalPolicy(ResearchSecurityPolicy)` to reject `http://` redirects), both `standing_watch._local_ssrf_fetch` (`standing_watch.py:728`) and `work_mode._default_web_fetch` (`work_mode.py:893`) instantiate `SecureFetcher()` with default `ResearchSecurityPolicy`, whose `validate_url` (`policy.py:129`) allows `("http", "https")`. Thus an `https://` watched URL or Work snapshot returning `302 Location: http://...` silently downgrades to unencrypted HTTP (and in Standing Watch, succeeds completely!).
- **Reproduction Recipe**:
  1. Create a Work session with `allowed_domains=["trusted.example.com"]` where step 2 uses `url="$ref:step1.next_url"` resolving to `https://untrusted.example.org/data` (or `https://trusted.example.com/redir` -> `302 https://untrusted.example.org/data`): `_execute_web_retrieve_step` fetches `untrusted.example.org` despite `allowed_domains`.
  2. Configure a local-transport Standing Watch on `https://example.com/feed` that redirects `302 -> http://example.com/feed`: `_local_ssrf_fetch` follows the plaintext `http://` redirect without error.
- **Impact**: Bypass of Work session `allowed_domains` egress restrictions (via `$ref:` or cross-domain `302` redirect) and silent HTTPS->HTTP downgrade on redirects.
- **Remediation**:
  1. Pass an HTTPS-only `ResearchSecurityPolicy` subclass (further enforcing `allowed_domains` inside `validate_url` on initial URL and every redirect hop) into `SecureFetcher` in both `standing_watch._local_ssrf_fetch` and `work_mode._default_web_fetch`.
  2. Enforce `https://` and `allowed_domains` at runtime in `_execute_web_retrieve_step` after `$ref:` resolution.

---

### [IQ04-15] Unbound Task-Key Approval Reuse Across Replans / `$ref:` Mutations & Post-Write Lease Glob Corruption in `work_mode.py`
- **Severity**: `MEDIUM` | **Confidence**: `HIGH`
- **Locations**:
  - `app/services/orchestration/work_mode.py:1100-1125, 1488-1495, 1803-1810, 2076-2080, 2236-2295` (`advance_work_session`, `_execute_workspace_write_step`, `_execute_multifile_apply_step`, `scan_work_session_changes`, `replan_work_session`)
  - `app/services/orchestration/compositional_dag.py:456-462` (`compile_compositional_dag`)
- **Root Cause**:
  1. **Bug 15a — Unbound Approval Reuse & `$ref:` Path Tiering (`work_mode.py:1105`, `compositional_dag.py:457`)**:
     - `advance_work_session` checks `approval_manager.has_approval(c, run["id"], "action", next_key)` keyed **only by `next_key`**, without binding the approval to the DAG revision or a SHA-256 digest of `resolved_inputs` (`argv`, `rel_path`, `content`). If `replan_work_session` (`line 2250`) or a changed upstream `$ref:` alters `next_key`'s command or file payload, the previously granted approval for `next_key` silently authorizes the mutated action!
     - Additionally, `compile_compositional_dag` (`line 457`) evaluates `is_sensitive_path(Path(str(rel)))` at compile time when `rel` may be `"$ref:step1.target_path"`, assigning `eff_tier = 1` (`requires_human_approval = False`) because the literal string `"$ref:..."` is not a sensitive path!
  2. **Bug 15b — Wrong Dict Keys Wipe Lease `include_globs`/`exclude_globs` After Every Write (`work_mode.py:1488-1492, 1803-1807`)**:
     - `_select_active_lease` returns a raw SQLite row dict from `work_workspace_leases`, whose columns are named `include_globs_json` and `exclude_globs_json` (cf. `line 2077-2078`).
     - Both `_execute_workspace_write_step` (`lines 1490-1491`) and `_execute_multifile_apply_step` (`lines 1805-1806`) pass `include_globs=lease.get("include_globs"), exclude_globs=lease.get("exclude_globs")` — which are **always `None`**!
     - `compute_workspace_manifest` falls back to default globs (`**/*`) and persists that into `latest_manifest_json`. On the next `scan_work_session_changes` (which properly parses `include_globs_json` / `exclude_globs_json`), the manifests mismatch on every excluded file, generating false-positive `work_change_events` and spuriously invalidating downstream DAG tasks!
- **Reproduction Recipe**:
  - **15a**: Approve action `run_cmd` in a Work session, call `replan_work_session` changing `run_cmd`'s `argv` to a different Tier-2/Tier-3 command keeping `task_key="run_cmd"`, then call `advance_work_session`: `has_approval` returns `True` and executes the new `argv` without re-approval.
  - **15b**: Create a workspace lease with `include_globs=["src/*.py"]` in a repo also containing `docs/readme.md`, run `workspace_write_file`, then run `scan_work_session_changes`: `docs/readme.md` is falsely reported as `"deleted"`!
- **Impact**: Human approval gate bypass across replans / `$ref:` changes; guaranteed false-positive workspace change invalidation whenever custom lease globs are configured.
- **Remediation**:
  1. Key Work Mode action approvals by `f"{next_key}:{sha256(canonical_json(resolved_inputs))}"` and force `eff_tier = max(eff_tier, 2)` whenever `rel_path` or `argv` uses `$ref:`.
  2. Parse `jload(lease.get("include_globs_json"), None)` and `jload(lease.get("exclude_globs_json"), None)` at `work_mode.py:1490-1491` and `1805-1806`.

---

### [IQ04-16] Three Defects in `file_ingestion.py`: Unhandled `UnicodeEncodeError` Crash on RTF Surrogate Escapes, Spoofed ZIP Header Decompression Bomb into RAM, and Incomplete Deletion Leaving CAS Files & Active Working-Memory Epistemic Items
- **Severity**: `MEDIUM` | **Confidence**: `HIGH` (16a & 16b reproduced in-memory)
- **Locations**:
  - `app/services/orchestration/file_ingestion.py:275-282, 296-335, 379, 429, 705, 874-885, 1129, 1639-1677, 1931-1953` (`_sanitize_section`, `_open_verified_zip`, `_parse_xlsx`, `_parse_docx`, `_strip_rtf_to_text`, `_parse_odt`, `_bind_ingested_file_to_working_memory`, `delete_ingested_file`)
- **Root Cause**:
  1. **Bug 16a — Unhandled `UnicodeEncodeError` Crash on RTF UTF-16 Surrogate Escapes (`lines 874-883, 279`)**:
     In `_strip_rtf_to_text`, `\uN` control words (which Word/RTF routinely emit as UTF-16 surrogate pairs for emoji/non-BMP characters, e.g. `\u-10240?\u-9136?` -> `code = 55296 = 0xD800`) pass `chr(code)` without raising `ValueError` (because `0xD800 <= code <= 0xDFFF` is valid in Python `chr()`), embedding lone UTF-16 surrogates into the string. `_sanitize_section` (`line 279`) then calls `len(san_txt.encode("utf-8"))`, crashing with an **unhandled `UnicodeEncodeError: 'utf-8' codec can't encode character '\ud800': surrogates not allowed`** (HTTP 500 instead of clean ingestion or `FileIngestionError`).
  2. **Bug 16b — Spoofed ZIP Central-Directory `file_size` Bypasses `_open_verified_zip` and Decompresses Multi-Hundred-MiB / GiB Streams into RAM (`lines 296-335, 379, 429, 705, 1129`)**:
     `_open_verified_zip` enforces `MAX_ZIP_TOTAL_UNCOMPRESSED_BYTES` (80 MiB) and `MAX_ZIP_SINGLE_ENTRY_UNCOMPRESSED_BYTES` (32 MiB) solely by trusting `info.file_size` from the untrusted ZIP central directory header, after which `_parse_xlsx`, `_parse_docx`, and `_parse_odt` call unbounded `zf.read(member)`. In Python 3.12 `zipfile.ZipExtFile.read()`, `buf += self._read1(self.MAX_N)` (`MAX_N = 1 GiB`) decompresses the **entire** raw deflate stream into RAM regardless of `info.file_size` before checking EOF/CRC. A 25 MiB max-compressed `.docx`/`.xlsx`/`.odt` (~1032:1 deflate ratio -> >20 GiB uncompressed) with `uncompressed_size` spoofed to `512` passes `_open_verified_zip` and OOM-kills the 3.7 GiB / controller process. (Note: `file_ingestion.py:2000` `_fts_safe_query` was also audited for FTS5 injection and confirmed **safe** — it strips tokens to `[A-Za-z0-9_]{2,}` and quotes them.)
  3. **Bug 16c — Incomplete `delete_ingested_file` Retains Disk CAS Blobs and Active Working-Memory Epistemic Items (`lines 1931-1953` vs `1639-1677`)**:
     `delete_ingested_file` deletes rows from `ingested_files` (cascading sections/tables) and `ingested_files_fts`, **but**:
     - Never unlinks `storage_path` under `data/ingested_files/<sha[:2]>/<sha>.<ext>` even when zero `ingested_files` rows reference that `sha256` (also leaving orphaned disk files after `AUD-0020`'s rollback path calls `delete_ingested_file`).
     - Never deletes or marks `'superseded'`/`'retracted'` the `project_epistemic_items` + `project_epistemic_fts` row written by `_bind_ingested_file_to_working_memory` (`idempotency_key=f"file_ingest:{project_id}:{file_id}"`), causing deleted files' filenames, column schemas, numeric stats, and 420-char text excerpts to remain active in `assemble_scoped_work_packet` and `derive_authoritative_project_state`!
- **Reproduction Recipe**:
  - **16a**: `file_ingestion.ingest_file_bytes(filename="emoji.rtf", raw_bytes=b"{\\rtf1\\ansi Hello \\u-10240? world}")` -> crashes with unhandled `UnicodeEncodeError`.
  - **16b**: Build a valid `.docx` with a 10+ MiB `word/document.xml`, overwrite `uncompressed_size` at `lh_pos+22` and `cd_pos+24` with `512`, pass to `_open_verified_zip(raw, label="docx")`: passes validation (`info.file_size == 512`) and `zf.read("word/document.xml")` allocates the full 10+ MiB decompressed buffer in RAM.
  - **16c**: Ingest a file with `project_id="p1"`, call `delete_ingested_file(file_id)`, then call `working_memory.derive_authoritative_project_state("p1")`: the deleted file's `source_observation` remains active, and `storage_path` remains on disk.
- **Impact**: Unhandled 500 crashes on standard Word RTF files containing emoji/surrogate pairs; controller OOM DoS via spoofed-header OOXML/ODF archives; privacy/epistemic contamination and disk leak after file deletion.
- **Remediation**:
  1. Combine surrogate pairs or exclude `0xD800 <= code <= 0xDFFF` (replacing lone surrogates with `\ufffd`) in `_strip_rtf_to_text`.
  2. Read ZIP entries via a bounded streaming helper (`with zf.open(info) as fp:` reading in 64 KiB chunks up to `MAX_ZIP_SINGLE_ENTRY_UNCOMPRESSED_BYTES + 1` and tracking cumulative bytes across all entries).
  3. In `delete_ingested_file`, mark matching `project_epistemic_items` (`idempotency_key = f"file_ingest:{pid}:{file_id}"`) as `'superseded'` (and remove from `project_epistemic_fts`), and unlink `storage_path` when `SELECT COUNT(*) FROM ingested_files WHERE sha256 = ?` is `0`.

---

### [IQ03-17] `research_checkpoint.py` Uses Non-Existent `title`/`content` Keys in Topical Relevance Filter (Discarding Valid Knowledge) and Auto-Marks Uncorroborated Single-Source Web Scrapes as `verification_status="supported"` (`confidence="high"`)
- **Severity**: `MEDIUM` | **Confidence**: `HIGH`
- **Locations**:
  - `app/services/orchestration/research_checkpoint.py:70-76, 293-340` (`evaluate_research_need`, `execute_research_checkpoint`)
  - `app/services/knowledge_store.py:455-484` (`get_knowledge_record`, `_format_record`)
- **Callers / Callees**:
  - Callers: `engine.py` (`_start_planning`, `_dispatch_one`, `_evaluate_deliverables`, etc.) -> `execute_research_checkpoint` -> `evaluate_research_need`.
- **Root Cause**:
  1. **Wrong Dict Keys (`line 71`)**: `evaluate_research_need` computes topical overlap against `knowledge_records` dicts using:
     `rec_text = f"{rec.get('title', '')} {rec.get('subject', '')} {rec.get('content', '')}".lower()`
     `knowledge_records` rows formatted by `knowledge_store._format_record` have columns `subject`, `statement`, and `summary` — **there are no `title` or `content` keys**! Because `statement` and `summary` are completely omitted from `rec_text`, any knowledge record whose short `subject` contains fewer than 2 tokens from `key_obj_tokens` is falsely discarded as "topically irrelevant", forcing redundant external web searches at stage boundaries.
  2. **Uncorroborated Single-Sentence Scrape Auto-Promoted to `supported` (`lines 298-339`)**: Whenever `execute_research_checkpoint` runs external search, it splits the first 2 paragraphs of up to 5 scraped web pages on `"."` (`stmt = p.split(".")[0].strip() + "."`) and inserts them directly into `knowledge_records` with `verification_status="supported"`, `confidence_assessment="high"`, and into `evidence_ledger` with `evidence_strength="strong"` (while simultaneously passing `is_heuristic=True, heuristic_label="HEURISTIC_ESTIMATE"`!), bypassing multi-source corroboration and directive-injection stripping before storing `"supported"` facts.
- **Reproduction Recipe**:
  1. Insert a `supported` project knowledge record with `subject=" Grant Rules "` and `statement="Sonoma County open space environmental grant match rate requirements..."`.
  2. Call `evaluate_research_need(project_id, "intake", "Research Sonoma County open space environmental grant match requirements")`: `rec_text` is `" grant rules "` (`overlap=1 < 2`), so the record is discarded and `research_needed` returns `True`.
- **Impact**: Existing project knowledge is ignored during stage checkpoints, triggering unnecessary external web searches whose uncorroborated single-sentence scrapes pollute the project knowledge store as `"supported"` / `"high"` confidence facts.
- **Remediation**:
  1. Use `f"{rec.get('subject', '')} {rec.get('statement', '')} {rec.get('summary', '')}".lower()` at `research_checkpoint.py:71`.
  2. Record heuristic checkpoint web extracts with `verification_status="unverified"` (or `"source_observation"`), `confidence_assessment="low"`, and `evidence_strength="weak"` after running `inspect_untrusted_source_for_directive_injection`.

---

## 2. Cross-Module Contract, Transaction Boundary & Concurrency Assessment

1. **SQLite Transaction Boundaries vs. Blocking I/O (`orchestration` wide)**:
   - **Verified Clean**: AST + manual inspection of every `with db_transaction()` block across all 35 files in `app/services/orchestration/` (plus `script_authorization.py:46`'s explicit `BEGIN IMMEDIATE`) confirmed **zero** outbound HTTP/web requests, **zero** Ollama/worker LLM inference calls, **zero** Paramiko SSH calls, and **zero** `subprocess.run` calls occur inside an open write transaction. Write transactions are short, bounded SQLite metadata commits, and nested helpers (`states.transition(..., conn=c)`, `sync_run_state_with_working_memory(..., conn=conn)`) properly thread `conn` instead of opening deadlocking nested `db_transaction()` connections.
   - **Connection Hygiene**: Every `get_db_connection()` across all 35 files in `app/services/orchestration/` is properly closed via `try/finally: conn.close()` or `with closing(get_db_connection()) as conn:`. (Note: Paramiko `SSHClient` in `protected_repo_verifier.make_laptop_ssh_verifier_transport` is **not** closed — reported in **IQ04-03**.)
2. **Autonomous Orchestrator & Deliberate Loop (`IQ-03`)**:
   - **Strengths**: `working_memory.py` implements well-structured optimistic revision fencing (`_snapshot_fence_inputs` / `_evaluate_fence_against_snapshot`), crash-recovery publication journals (`project_artifact_publication_journal`), strict 8-way epistemic separation, and `FORBIDDEN_PROPOSAL_AUTHORITY_KEYS` in `deliberate_loop.validate_proposed_action`. `context_manager.py` fail-closes missing claim verification statuses to `"UNKNOWN"` and wraps evidence in `<evidence_data>` after line-level directive stripping.
   - **Gaps Found**: Missing atomic task-claim CAS & bypassed scheduler lock between background `_loop` and manual `/tick`/`/step` (**IQ03-04**); `execute_checkpointed_work_boundary` -> `detect_generation_truncation` signature/key mismatch (**IQ03-06**); infinite `EVALUATING` tick loops & non-atomic plan revision supersession (**IQ03-08**); broken software template fallback & disabled mandatory deliverable coverage check (**IQ03-10**); `WorkerOllamaProvider.poll` overwriting `timeout` with `cancelled` (**IQ03-11**); `research_checkpoint.py` wrong schema keys + uncorroborated `"supported"` fact injection (**IQ03-17**).
3. **Work Mode DAG & Compositional Blocks (`IQ-04` — `work_mode.py`, `compositional_dag.py`)**:
   - **Strengths**: `compositional_dag.py` enforces acyclic topological compilation, typed `$ref:` output wiring, and step caps (`MAX_DAG_BLOCKS = 24`).
   - **Gaps Found**: Unsandboxed host RCE at Tier 1 via `workspace_write_file` + `run_bounded_command` (**IQ04-01**); `QC_ALLOWED_WORKSPACE_ROOTS` ignored & controller self-overwrite permitted (**IQ04-02**); missing per-session/per-contract atomic execution lock in `advance_work_session` (**IQ04-05**); broken `deliverables.create_deliverable` kwargs (**IQ04-12**); `$ref:` URL bypass of `https://` and `allowed_domains` + redirect HTTP downgrade (**IQ04-14**); task-key-only approval reuse across replans & wrong dict keys (`include_globs` vs `include_globs_json`) corrupting post-write manifests (**IQ04-15**).
4. **Standing Watch (`IQ-04` — `standing_watch.py`)**:
   - **Strengths**: Uses `defusedxml` (`AUD-0015` verified resolved), socket-pinned `SecureFetcher` (blocking private/loopback/Tailscale/CGNAT/link-local IPs on DNS resolution and redirects), and remote `qwen-vps` probe isolation when configured.
   - **Gaps Found**: `local_directory` watches inherit `work_mode.validate_and_resolve_workspace_root` ignoring `QC_ALLOWED_WORKSPACE_ROOTS` (**IQ04-02**); `trigger_work_session` fails to invalidate or re-run linked `work_sessions` (**IQ04-13**); local fallback `_local_ssrf_fetch` uses `ResearchSecurityPolicy` instead of `HttpsRetrievalPolicy`, allowing `302 -> http://` plaintext downgrade (**IQ04-14**).
5. **File Ingestion (`IQ-04` — `file_ingestion.py`)**:
   - **Strengths**: `defusedxml` enforced across `.xlsx`/`.docx`/`.odt`/`.svg`/`.html`; FTS5 `MATCH` queries in `search_ingested_files` (`_fts_safe_query` at `line 2000`) and `working_memory.py:2710` strip punctuation/operators safely without syntax-crash vectors; `AUD-0018/19/20` fixes verified present.
   - **Gaps Found**: RTF UTF-16 surrogate escapes crash `_sanitize_section` with unhandled `UnicodeEncodeError` (**IQ04-16a**); `_open_verified_zip` trusts spoofed ZIP header `file_size` while `zf.read()` decompresses unbounded streams into RAM (**IQ04-16b**); `delete_ingested_file` leaks CAS blobs on disk and leaves active `project_epistemic_items` in Working Memory (**IQ04-16c**).
6. **Software Studio & Protected Repo Verifier (`IQ-04` — `software_studio.py`, `protected_repo_verifier.py`, `code_sandbox.py`, `code_proposals.py`)**:
   - **Strengths**: `code_sandbox.py` and `code_proposals.py` / `protected_verification.py` fail-closed (`BLOCKED` / `held`) on the host and bind grants/receipts to SHA-256 digests and nonces.
   - **Gaps Found**: Workspace confinement ignores `QC_ALLOWED_WORKSPACE_ROOTS` and allows targeting `<controller_repo>/app` (**IQ04-02**); caller-controlled `sandbox_host` enables outbound SSH SSRF, source/HMAC-key exfiltration, receipt forgery, and Paramiko socket leaks (**IQ04-03**); `verify_repository_public_suite_protected` crashes on 3-tuple unpack for JSON suites and always fails multi-file `unittest` suites (**IQ04-07**); non-atomic `apply_studio_run_to_workspace` destroys rollback snapshots on partial failure + retry (**IQ04-09**).

---

## 3. Substantively Reviewed Files in `app/services/orchestration/` (`L3`/`L4` Audit Coverage Ledger)

All **35** Python files in `app/services/orchestration/` were read in full and substantively audited (`L3`/`L4` logic, contracts, SQL/transactions, concurrency, and security boundaries):

1. `app/services/orchestration/__init__.py` (lines 1–1, `L3`)
2. `app/services/orchestration/action_registry.py` (lines 1–325, `L4`)
3. `app/services/orchestration/approval_manager.py` (lines 1–249, `L4`)
4. `app/services/orchestration/artifact_manager.py` (lines 1–219, `L4`)
5. `app/services/orchestration/certification.py` (lines 1–63, `L4`)
6. `app/services/orchestration/code_proposals.py` (lines 1–274, `L4`)
7. `app/services/orchestration/code_sandbox.py` (lines 1–349, `L4`)
8. `app/services/orchestration/common.py` (lines 1–174, `L4`)
9. `app/services/orchestration/compositional_dag.py` (lines 1–1199, `L4`)
10. `app/services/orchestration/context_manager.py` (lines 1–458, `L4`)
11. `app/services/orchestration/contract.py` (lines 1–287, `L3`)
12. `app/services/orchestration/deliberate_loop.py` (lines 1–3931, `L4`)
13. `app/services/orchestration/engine.py` (lines 1–1951, `L4`)
14. `app/services/orchestration/evaluator.py` (lines 1–1327, `L4`)
15. `app/services/orchestration/file_ingestion.py` (lines 1–2418, `L4`)
16. `app/services/orchestration/financial_ledger.py` (lines 1–290, `L4`)
17. `app/services/orchestration/intake.py` (lines 1–1072, `L4`)
18. `app/services/orchestration/model_router.py` (lines 1–410, `L4`)
19. `app/services/orchestration/pipeline_kv_diagnostics.py` (lines 1–347, `L3`)
20. `app/services/orchestration/planner.py` (lines 1–1486, `L4`)
21. `app/services/orchestration/protected_repo_verifier.py` (lines 1–1628, `L4`)
22. `app/services/orchestration/protected_verification.py` (lines 1–94, `L4`)
23. `app/services/orchestration/recovery.py` (lines 1–83, `L4`)
24. `app/services/orchestration/reporting.py` (lines 1–75, `L4`)
25. `app/services/orchestration/research_checkpoint.py` (lines 1–479, `L4`)
26. `app/services/orchestration/script_authorization.py` (lines 1–108, `L4`)
27. `app/services/orchestration/script_library.py` (lines 1–109, `L4`)
28. `app/services/orchestration/software_pilot.py` (lines 1–45, `L3`)
29. `app/services/orchestration/software_studio.py` (lines 1–1715, `L4`)
30. `app/services/orchestration/standing_watch.py` (lines 1–1307, `L4`)
31. `app/services/orchestration/states.py` (lines 1–112, `L4`)
32. `app/services/orchestration/task_graph.py` (lines 1–556, `L4`)
33. `app/services/orchestration/telemetry.py` (lines 1–70, `L4`)
34. `app/services/orchestration/tool_catalogue.py` (lines 1–1742, `L4`)
35. `app/services/orchestration/work_mode.py` (lines 1–2335, `L4`)
