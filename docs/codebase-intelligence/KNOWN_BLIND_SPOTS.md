# KNOWN BLIND SPOTS & EXTRACTION LIMITATIONS

> Indexed Commit `6198390fdd48` (`repair/cis-wave3-2026-12-08`) · Generated `2026-12-09T01:44:32.746219+00:00` · Authoritative data: `docs/codebase-intelligence/data/*.jsonl` & `index.sqlite`

## 1. Non-Content-Indexed Repository Entries (Explicitly Accounted For)

| Index Status | Count | Reason |
|---|---:|---|
| `skipped_staging_copy` | 509 | Query full list via `query_index list-unindexed` |
| `skipped_binary` | 101 | Query full list via `query_index list-unindexed` |
| `metadata_only` | 72 | Query full list via `query_index list-unindexed` |
| `skipped_sensitive` | 11 | Query full list via `query_index list-unindexed` |

## 2. Unresolved Dynamic References & Dynamic SQL (`28` Sites)

| Kind | Location | Expression | Limitation Reason |
|---|---|---|---|
| `callback_dispatch` | `tests/test_audit_r4_lifecycle_and_recovery.py:235` | `threading.Thread(target=self._server.serve_forever, daemon=True)` | Thread/Process target could not be resolved statically |
| `callback_dispatch` | `tests/test_audit_r4_lifecycle_and_recovery.py:411` | `threading.Thread(target=lambda: (time.sleep(0.06), conn_cancel.set()), daemon=Tr` | Thread/Process target could not be resolved statically |
| `callback_dispatch` | `tests/test_audit_r4_lifecycle_and_recovery.py:528` | `threading.Thread(target=lambda e=ev: (srv.first_chunk_sent.wait(timeout=2.0), ti` | Thread/Process target could not be resolved statically |
| `callback_dispatch` | `tests/test_audit_r4_lifecycle_and_recovery.py:590` | `threading.Thread(target=lambda: (time.sleep(0.05), cancel_ev.set()), daemon=True` | Thread/Process target could not be resolved statically |
| `callback_dispatch` | `tests/test_audit_r4_lifecycle_and_recovery.py:621` | `threading.Thread(target=lambda: (srv.first_chunk_sent.wait(timeout=2.0), time.sl` | Thread/Process target could not be resolved statically |
| `callback_dispatch` | `tests/test_audit_r4_lifecycle_and_recovery.py:647` | `threading.Thread(target=lambda: (srv.first_chunk_sent.wait(timeout=2.0), time.sl` | Thread/Process target could not be resolved statically |
| `callback_dispatch` | `tests/test_audit_r4_live_interruption_checks.py:213` | `threading.Thread(target=self._server.serve_forever, daemon=True)` | Thread/Process target could not be resolved statically |
| `callback_dispatch` | `tests/test_audit_r4_live_interruption_checks.py:469` | `threading.Thread(target=_cancel_after_live_tokens_start, daemon=True)` | Thread/Process target could not be resolved statically |
| `callback_dispatch` | `tests/test_audit_r4_live_interruption_checks.py:532` | `threading.Thread(target=_trigger_c2, daemon=True)` | Thread/Process target could not be resolved statically |
| `callback_dispatch` | `tests/test_audit_r4_live_interruption_checks.py:700` | `threading.Thread(target=_killer, daemon=True)` | Thread/Process target could not be resolved statically |
| `callback_dispatch` | `tests/test_audit_repairs.py:73` | `threading.Thread(target=srv.serve_forever, daemon=True)` | Thread/Process target could not be resolved statically |
| `callback_dispatch` | `tests/test_native_worker_stage.py:120` | `threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)` | Thread/Process target could not be resolved statically |
| `callback_dispatch` | `tests/test_stage08a_backup_recovery.py:1060` | `threading.Thread(target=concurrent_writer)` | Thread/Process target could not be resolved statically |
| `callback_dispatch` | `tests/test_stage08c2_browser_egress.py:145` | `threading.Thread(target=server.serve_forever, daemon=True, name='DeterministicMo` | Thread/Process target could not be resolved statically |
| `callback_dispatch` | `tests/test_stage08c3_upload_security.py:1008` | `threading.Thread(target=server.run, daemon=True)` | Thread/Process target could not be resolved statically |
| `dynamic_import` | `tests/test_orchestrator_units.py:756` | `__import__('pathlib')` | Dynamic module import via `__import__` |
| `dynamic_sql` | `app/services/backup.py:254` | `SELECT COUNT(*) FROM {expr};` | Dynamically constructed SQL query whose target table could not be resolved statically |
| `dynamic_sql` | `app/services/orchestration/code_proposals.py:25` | `CREATE TRIGGER IF NOT EXISTS software_review_no_{expr} BEFORE {expr} ON software` | Dynamically constructed SQL query whose target table could not be resolved statically |
| `dynamic_sql` | `app/services/orchestration/script_authorization.py:19` | `CREATE TRIGGER IF NOT EXISTS script_auth_no_{expr} BEFORE {expr} ON worker_scrip` | Dynamically constructed SQL query whose target table could not be resolved statically |
| `dynamic_sql` | `app/services/research/feedback.py:30` | `CREATE TRIGGER IF NOT EXISTS feedback_no_{expr} BEFORE {expr} ON research_feedba` | Dynamically constructed SQL query whose target table could not be resolved statically |
| `dynamic_sql` | `app/services/research/retrieval_attempts.py:35` | `CREATE TRIGGER IF NOT EXISTS retrieval_event_no_{expr} BEFORE {expr} ON research` | Dynamically constructed SQL query whose target table could not be resolved statically |
| `dynamic_sql` | `app/services/secret_crypto.py:78` | `SELECT {expr}, {expr} FROM {expr} WHERE {expr} IS NOT NULL AND {expr} != ''` | Dynamically constructed SQL query whose target table could not be resolved statically |
| `dynamic_sql` | `app/services/secret_crypto.py:86` | `UPDATE {expr} SET {expr} = ? WHERE {expr} = ?` | Dynamically constructed SQL query whose target table could not be resolved statically |
| `dynamic_sql` | `tests/test_migration_robustness_and_backup.py:45` | `SELECT * FROM {expr}` | Dynamically constructed SQL query whose target table could not be resolved statically |
| `dynamic_sql` | `tests/test_observatory.py:80` | `SELECT count(*) FROM {expr}` | Dynamically constructed SQL query whose target table could not be resolved statically |
| `getattr_reflection` | `tests/test_linux_sandbox.py:171` | `getattr(host, operation)` | Dynamic attribute lookup with non-literal attribute name |
| `getattr_reflection` | `vps_agent/__main__.py:42` | `getattr(logging, lvl_str, logging.INFO)` | Dynamic attribute lookup with non-literal attribute name |
| `getattr_reflection` | `vps_agent/windows_job.py:40` | `getattr(k, name)` | Dynamic attribute lookup with non-literal attribute name |

## 3. Architectural & Runtime Blind Spots Requiring Deep Audit

1. **236 Production Files Still at `L1/L2` (`logic_review_level = 0`):** Especially giant state machines (`deliberate_loop.py`, `compositional_dag.py`, `context_packet.py`, `protected_repo_verifier.py`).
2. **Endpoint-by-Endpoint Authorization Policy Verification:** `ROUTE_REGISTRY.md` statically maps `_auth(request, mutating)` vs `_ensure_human_operator(user)`, revealing `75` `_auth(...)` endpoints where active worker bearer tokens (`node:<id>`) are accepted unless `_ensure_human_operator` is called — each route's intended principal scope should be reviewed.
3. **Optional PyTorch / Transformers Runtime (`requirements-ml.txt`):** `test_increment17_comprehensive_verification.py` and `test_paged_kv_real_model_authority.py` skip when `torch` is absent.
4. **66 Pre-Existing Deterministic Test Failures (`AUD-0030..0035`):** Prevent using the full suite as a zero-failure regression gate until Batch 3 test-harness & `evaluator.py` decision repairs complete.
