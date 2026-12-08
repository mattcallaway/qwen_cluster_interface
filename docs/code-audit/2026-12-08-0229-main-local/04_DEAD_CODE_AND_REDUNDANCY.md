# 04 — Dead Code and Redundancy

> Run `2026-12-08-0229-main-local` · Repo `qwen_cluster_interface` · Branch audited: **`main` (local checkout)** — no branch named `working-` exists in this repository; the user chose the local version · Commit `05ad9883b4ba3008405515fb2c95a69af6fc15b4`

Method: ruff F-rules, vulture (min-confidence 80), and a repo-wide identifier-count scan across all tracked text (`raw/scan.json`). **A zero-reference count is a lead, not proof**: ~187 untracked scripts, dynamic dispatch, CLI use and external consumers were not all checked.

## Safe-to-remove candidates (mechanical; verify with tests)

These are lint-level and cannot be reached by dynamic dispatch. Remove with `ruff --fix` or by hand, then run the suite (see [AUD-0012](03_COMPLETE_FINDINGS.md#aud-0012), [AUD-0011](03_COMPLETE_FINDINGS.md#aud-0011)).

- 180 unused imports (F401) — **caveat:** check `__init__.py` re-exports first.
- 45 f-strings without placeholders (F541).
- 19 assigned-but-unused locals (F841) — review each; several discard computed values and may signal lost logic (e.g. `worker.py:532 caps_json`, `machine_registry.py:240-241 ip/name`, `research/coverage.py:113 corroboration_rate`).
- `app/config.py:59` stray unreachable `return p` (vulture 100%).
- Duplicate dict key `error_class` at `deliberate_loop.py:544`.
- Re-imports of `ast` at `tool_catalogue.py:494,854`.

## Requires verification before removal (41 definitions with no references other than their own definition)

- `app/services/artifacts/service.py:915` func `revoke_project_access`
- `app/services/backup.py:146` func `_sha256_bytes`
- `app/services/backup.py:185` func `_is_safe_tar_member_path`
- `app/services/infrastructure.py:393` func `delete_node`
- `app/services/machine_registry.py:205` func `update_machine_capability_policy`
- `app/services/metrics.py:539` func `get_latest_observation`
- `app/services/metrics.py:684` func `get_latest_forecast`
- `app/services/observatory/models.py:60` class `InferenceTelemetryPayload`
- `app/services/observatory/models.py:87` class `AlertRulePayload`
- `app/services/orchestration/acceptance_harness.py:1556` func `evaluate_milestone_c_scaling`
- `app/services/orchestration/action_registry.py:187` func `list_capability_gaps`
- `app/services/orchestration/action_registry.py:190` func `record_probe_result`
- `app/services/orchestration/engine.py:1423` func `_run_controller_step`
- `app/services/orchestration/intake.py:775` func `update_requirement_verification`
- `app/services/orchestration/protected_repo_verifier.py:85` func `register_verifier_holdout_suite`
- `app/services/orchestration/protected_repo_verifier.py:96` func `clear_verifier_holdout_registry`
- `app/services/orchestration/reporting.py:72` func `assemble_health_report`
- `app/services/orchestration/task_graph.py:115` func `ready_keys`
- `app/services/orchestration/working_memory.py:203` func `register_active_process`
- `app/services/orchestration/working_memory.py:227` func `confirm_process_terminated`
- `app/services/orchestration/working_memory.py:238` func `clear_process_registry`
- `app/services/paged_kv/hasher.py:467` func `remove_branch`
- `app/services/paged_kv/identity.py:450` func `reset_default_issuance_authority`
- `app/services/paged_kv/identity.py:219` func `get_approved_manifest`
- `app/services/paged_kv/store.py:439` func `get_disk_page_count`
- `app/services/pipeline_parallel/runner.py:41` func `reset_sessions`
- `app/services/pipeline_parallel/runner.py:46` func `get_tracked_session_count`
- `app/services/research/manager.py:550` func `execute_critic_audit_step`
- `app/services/research/native_retrieval.py:27` class `_HttpsRetrievalPolicy`
- `app/services/research/planner.py:176` func `identify_evidence_gaps`
- `app/services/research/policy.py:280` func `record_access`
- `app/services/research/search.py:51` func `register_provider`
- `app/services/research/search.py:147` func `execute_multi_queries`
- `app/services/research/security.py:117` func `scrub_query`
- `app/services/research/telemetry.py:170` func `get_cluster_research_summary`
- `app/services/research/verification.py:540` func `find_supporting_excerpts_in_text`
- `docs/remediation/evidence/run_baseline.py:10` func `pytest_collection_modifyitems`
- `docs/remediation/evidence/run_baseline.py:17` func `pytest_runtest_logreport`
- `qc_gpu_worker/schema_constraints.py:62` class `SchemaConstraintError`
- `vps_agent/executor.py:246` func `http_open`
- `vps_agent/research_runtime/policy.py:280` func `record_access`

Also requires verification:
- `knowledge_store.record_contradiction` first definition at line 807 (shadowed by line 896) — [AUD-0010](03_COMPLETE_FINDINGS.md#aud-0010).
- `backup._is_safe_tar_member_path` (backup.py:185) — redundant with `_validate_tar_member_safety`; check untracked scripts before removing.
- `create_backup` / `restore_backup` have no callers in `app/` (only `verify_backup`/`list_backups` via operational_health) — likely used by scripts/CLI; do **not** remove.
- vulture 90–100% hits: unused params `auto_promote` (artifacts/service.py:1027), `allow_untrusted_subprocess`/`internal_harness_test_only` (code_sandbox.py:200-201), `css_content` (tool_catalogue.py:415), `unannounced_flag` (verification.py:255), `critic_report` (research/repair.py:67), `search_provider` (research/sources.py:63) — unused *parameters* may be part of a public signature; changing them is an interface change.
- `worker/vps_worker.py` — see 05.

## Probably intentional / preserve (7)

- `app/services/knowledge.py:35` func `extendMarkdown`
- `app/services/orchestration/verification.py:39` func `visit_BinOp`
- `app/services/orchestration/verification.py:47` func `visit_UnaryOp`
- `app/services/orchestration/verification.py:54` func `visit_Constant`
- `app/services/orchestration/verification.py:59` func `visit_Num`
- `app/services/orchestration/verification.py:62` func `visit_Name`
- `app/services/orchestration/verification.py:67` func `generic_visit`

- `vps_agent/research_runtime/{cache,policy,extraction,retrieval}.py` mirror `app/services/research/*` by design (generated; `tests/test_native_worker_stage.py` asserts equivalence after namespace rewrite). Do not hand-edit; consider documenting the generator.
- `app/services/orchestration/verification.py` `visit_*` methods are `ast.NodeVisitor` dispatch.
- `app/services/knowledge.py:extendMarkdown` is the Markdown extension hook.

## Duplicate / redundant implementations

- Mirrored research runtime (above) — intentional.
- Two `record_contradiction` functions — [AUD-0010](03_COMPLETE_FINDINGS.md#aud-0010).
- Acceptance/benchmark harness inside the app package — [AUD-0014](03_COMPLETE_FINDINGS.md#aud-0014).
- Large `docs/remediation/evidence/working_tree_patch.diff` (2.25 MB) and `audit_evidence/` scripts duplicate history already in git.

## Estimated cleanup impact

Lint cleanup touches roughly 250 lines across many files with low risk. Relocating the harness and removing unreferenced helpers is a larger (M) change that should wait for a green baseline (RT-F7).
