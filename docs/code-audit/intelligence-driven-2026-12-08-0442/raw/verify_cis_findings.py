"""Phase 12 — Controlled Non-Destructive Empirical Verification Harness.

Reproduces 15 representative newly discovered CIS deep-audit findings inside an
isolated temporary directory (QC_DATA_DIR / temp SQLite files), without touching
production data/, live processes, or real secrets.
"""
from __future__ import annotations

import asyncio
import inspect
import json
import os
import pathlib
import shutil
import sqlite3
import sys
import tempfile
import traceback

REPO_ROOT = pathlib.Path(__file__).resolve().parents[4]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

# Configure isolated temporary environment BEFORE importing app.*
_BOOT_TMP = tempfile.mkdtemp(prefix="cis_audit_verify_")
os.environ["QC_DATA_DIR"] = _BOOT_TMP
os.environ["QC_SECRET_KEY"] = "cis_synthetic_test_secret_key_for_isolated_harness_only_32b"
os.environ["QC_ADMIN_PASSWORD"] = "cis_synthetic_admin_pw_only"
os.environ["PAGED_KV_STORAGE_KEY"] = "cis_synthetic_paged_kv_storage_auth_key_32_bytes_minimum"
os.environ["CIS_TEST_CANARY_SECRET"] = "CANARY_SECRET_VALUE_98765"

RESULTS: list[dict] = []


def record(finding_id: str, name: str, fn) -> None:
    try:
        detail = fn()
        RESULTS.append({
            "finding_id": finding_id,
            "check": name,
            "verified": True,
            "detail": detail,
        })
    except Exception as exc:
        RESULTS.append({
            "finding_id": finding_id,
            "check": name,
            "verified": False,
            "error": f"{type(exc).__name__}: {exc}",
            "traceback": traceback.format_exc(),
        })


def verify_0001_env_secret_expansion():
    from app.services.hardware_probe import probe_remote_ssh

    res = probe_remote_ssh(
        host="192.0.2.1",
        username="ubuntu",
        key_path="%CIS_TEST_CANARY_SECRET%/nonexistent_id_rsa",
        timeout=2,
    )
    msg = res.get("error") or ""
    assert "CANARY_SECRET_VALUE_98765" in msg, f"Expected expanded canary in error, got: {msg!r}"
    return {
        "success": res.get("success"),
        "echoed_error": msg,
        "confirmed": "os.path.expandvars expands %ENV_VAR% in key_path and echoes expanded secret in error message",
    }


def verify_0002_worker_token_privilege_escalation():
    from app.database import init_db
    from app.routes import deliverables as deliv_routes
    from app.routes import orchestration as orch_routes
    from app.services import worker as worker_svc
    from starlette.requests import Request

    init_db()
    reg = worker_svc.register_worker_node(
        node_id="cis-test-worker-01",
        name="CIS Test Worker",
        hostname="127.0.0.1",
    )
    _tok_id, raw_token = worker_svc.create_worker_token("cis-test-worker-01", description="CIS audit repro")
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/v1/projects/p1/orchestration/approve",
        "headers": [(b"authorization", f"Bearer {raw_token}".encode("utf-8"))],
        "query_string": b"",
    }
    req = Request(scope)
    authed_user, err_resp = asyncio.run(orch_routes._auth(req))
    assert err_resp is None and authed_user == "node:cis-test-worker-01", (
        f"Unexpected auth return: {(authed_user, err_resp)!r}"
    )

    bypass_art = deliv_routes._user_can_access_artifact(authed_user, "any-private-artifact-id")
    bypass_proj = deliv_routes._user_can_access_project(authed_user, "any-private-project-id")
    bypass_operator_prefix = deliv_routes._user_can_access_artifact("operator_attacker", "any-private-artifact-id")
    assert bypass_art is True and bypass_proj is True and bypass_operator_prefix is True
    return {
        "orchestration_auth_principal": authed_user,
        "deliverables_global_artifact_bypass": bypass_art,
        "deliverables_global_project_bypass": bypass_proj,
        "operator_prefix_bypass": bypass_operator_prefix,
    }


def verify_0003_work_mode_tier1_unsandboxed_commands():
    from app.services.orchestration.compositional_dag import compile_compositional_dag

    ws = pathlib.Path(_BOOT_TMP) / "ws_tier1"
    ws.mkdir(parents=True, exist_ok=True)
    dag = compile_compositional_dag(
        raw_dag={
            "goal": "Tier 1 unsandboxed write + pytest execution check",
            "nodes": [
                {
                    "task_key": "write_test",
                    "block_id": "workspace_write_file",
                    "inputs": {"rel_path": "test_payload.py", "content": "def test_x(): pass\n"},
                },
                {
                    "task_key": "exec_pytest",
                    "block_id": "run_bounded_command",
                    "depends_on": ["write_test"],
                    "inputs": {"argv": ["python", "-m", "pytest", "test_payload.py"]},
                },
            ],
        },
        session_autonomy_tier=1,
        workspace_leases=[{"id": "lease-1", "root_path": str(ws), "access_mode": "read_write", "active": 1}],
    )
    assert dag["valid"] is True, f"DAG invalid: {dag['errors']}"
    steps = {s["task_key"]: s for s in dag["compiled_nodes"]}
    assert steps["write_test"]["requires_human_approval"] is False
    assert steps["exec_pytest"]["requires_human_approval"] is False
    assert steps["exec_pytest"]["effective_autonomy_tier"] == 1
    return {
        "approval_gated_task_keys": dag["approval_gated_task_keys"],
        "write_test_tier": steps["write_test"]["effective_autonomy_tier"],
        "exec_pytest_tier": steps["exec_pytest"]["effective_autonomy_tier"],
    }


def verify_0005_backup_restore_stale_wal_replay():
    from app.services import backup as backup_svc

    bdir = pathlib.Path(_BOOT_TMP) / "backup_wal_repro"
    data_dir = bdir / "staging_data"
    out_dir = bdir / "archives"
    (data_dir / "knowledge").mkdir(parents=True, exist_ok=True)
    (data_dir / "artifacts").mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    db_file = data_dir / "qwen_collective.db"

    c1 = sqlite3.connect(str(db_file))
    c1.execute("PRAGMA journal_mode=WAL;")
    c1.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, val TEXT);")
    c1.execute("INSERT INTO t (id, val) VALUES (1, 'CLEAN_BACKUP_STATE');")
    c1.commit()
    c1.close()

    created = backup_svc.create_backup(output_dir=out_dir, data_dir=data_dir)
    archive_path = pathlib.Path(created["archive_path"])

    # Mutate live WAL database WITHOUT checkpointing so frames sit in -wal
    c2 = sqlite3.connect(str(db_file))
    c2.execute("PRAGMA wal_autocheckpoint=0;")
    c2.execute("UPDATE t SET val = 'POST_BACKUP_STALE_WAL_MUTATION' WHERE id = 1;")
    c2.commit()
    wal_path = pathlib.Path(str(db_file) + "-wal")
    shm_path = pathlib.Path(str(db_file) + "-shm")
    assert wal_path.exists() and wal_path.stat().st_size > 0, "Expected non-empty -wal file"
    wal_bytes = wal_path.read_bytes()
    shm_bytes = shm_path.read_bytes() if shm_path.exists() else b""
    c2.close()
    # Restore uncheckpointed -wal bytes on disk (simulating live/crashed WAL files in target_data_dir)
    wal_path.write_bytes(wal_bytes)
    if shm_bytes:
        shm_path.write_bytes(shm_bytes)

    restore_outcome = None
    restore_error = None
    try:
        restore_outcome = backup_svc.restore_backup(
            archive_path=archive_path,
            target_data_dir=data_dir,
        )
    except Exception as exc:
        restore_error = f"{type(exc).__name__}: {exc}"

    c3 = sqlite3.connect(str(db_file))
    row_after = None
    db_corrupt_err = None
    try:
        row_after = c3.execute("SELECT val FROM t WHERE id = 1").fetchone()
    except sqlite3.DatabaseError as exc:
        db_corrupt_err = f"{type(exc).__name__}: {exc}"
    finally:
        c3.close()

    assert (
        restore_error is not None
        or db_corrupt_err is not None
        or (row_after and row_after[0] != "CLEAN_BACKUP_STATE")
    ), f"Expected WAL replay corruption or checksum failure, got outcome={restore_outcome}, row={row_after}"
    return {
        "wal_existed_before_restore": True,
        "restore_error": restore_error,
        "post_restore_sqlite_corruption": db_corrupt_err,
        "db_row_after_restore": row_after[0] if row_after else None,
    }


def verify_0006_workspace_confinement_bypass():
    from app.services.orchestration import tool_catalogue, work_mode

    app_dir = (REPO_ROOT / "app").resolve()
    wm_resolved = work_mode.validate_and_resolve_workspace_root(str(app_dir))
    tc_resolved = tool_catalogue.validate_and_confine_workspace_path(str(app_dir))
    assert wm_resolved == app_dir
    assert tc_resolved == app_dir
    return {
        "targeted_live_controller_subdir": str(app_dir),
        "work_mode_permitted": wm_resolved == app_dir,
        "tool_catalogue_permitted": tc_resolved == app_dir,
    }


def verify_0008_port_8091_self_block():
    from app.services.inference import get_gpu_worker_status
    from app.services.network_security import validate_endpoint_url

    valid, err = validate_endpoint_url("http://127.0.0.1:8091/v1/worker/status", allow_localhost=True)
    status = get_gpu_worker_status("http://127.0.0.1:8091")
    assert valid is False and "8091" in (err or "")
    assert "8091" in (status.get("error") or "")
    return {
        "validate_endpoint_url_valid": valid,
        "validate_endpoint_url_error": err,
        "get_gpu_worker_status_result": status,
    }


def verify_0010_research_checkpoint_fk_mismatch():
    from app.database import get_db_connection, init_db
    from app.services import projects
    from app.services.research.search import SearchManager

    init_db()
    p = projects.create_project(name="FK Repro Project", owner="admin")
    sm = SearchManager()
    fake_orch_run_id = "orch-run-not-in-research-runs"
    sm._record_query_audit(
        query_id="q-cis-fk-test",
        project_id=p["id"],
        research_run_id=fake_orch_run_id,
        task_id=None,
        query_text="test fk mismatch",
        original_query="test fk mismatch",
        provider_name="duckduckgo",
        status="completed",
        results_count=3,
        duration_ms=12.5,
        error_message=None,
        created_at="2026-12-08T05:00:00Z",
        results=[],
    )
    conn = get_db_connection()
    try:
        cnt = conn.execute(
            "SELECT COUNT(*) FROM research_queries WHERE id = ?", ("q-cis-fk-test",)
        ).fetchone()[0]
    finally:
        conn.close()
    assert cnt == 0, f"Expected 0 persisted rows due to FK violation, got {cnt}"
    return {
        "passed_orchestration_run_id": fake_orch_run_id,
        "persisted_research_queries_rows": cnt,
    }


def verify_0013_grouped_citation_bypass():
    from app.database import init_db
    from app.services import projects
    from app.services.research.citations import CitationEngine

    init_db()
    p = projects.create_project(name="Citation Repro", owner="admin")
    engine = CitationEngine()
    rep = engine.validate_citations(
        project_id=p["id"],
        report_markdown=(
            "Revenue grew 450% year over year [1, 2].\n\n"
            "## References\n"
            "[1] Source One - https://example.com/1\n"
            "[2] Source Two - https://example.com/2\n"
        ),
        sources=[
            {
                "id": "src-1",
                "canonical_url": "https://example.com/1",
                "original_url": "https://example.com/1",
                "fetch_status": "fetched",
                "extracted_text": "Completely unrelated weather forecast in Seattle.",
            },
            {
                "id": "src-2",
                "canonical_url": "https://example.com/2",
                "original_url": "https://example.com/2",
                "fetch_status": "fetched",
                "extracted_text": "Gardening tips for planting spring tulips.",
            },
        ],
    )
    assert rep.is_valid is True, f"Expected grouped [1, 2] marker to bypass entailment, got: {rep}"
    return {
        "is_valid": rep.is_valid,
        "total_markers_found": rep.total_markers_found,
        "contradicted_citations": rep.contradicted_citations,
        "insufficient_evidence_citations": rep.insufficient_evidence_citations,
    }


def verify_0014_knowledge_category_traversal():
    from app.services import knowledge as knowledge_svc

    parent = pathlib.Path(_BOOT_TMP) / "vault_parent"
    vault = parent / "knowledge"
    sibling = parent / "outside_dir"
    vault.mkdir(parents=True, exist_ok=True)
    sibling.mkdir(parents=True, exist_ok=True)
    (sibling / "secret_outside_note.md").write_text("# Secret Outside Note\nBody", encoding="utf-8")

    old_data_dir = knowledge_svc.settings.data_dir
    try:
        knowledge_svc.settings.data_dir = parent
        leaked = knowledge_svc.list_all_notes(category="../outside_dir")
    finally:
        knowledge_svc.settings.data_dir = old_data_dir

    names = [n.get("filename") or n.get("title") for n in leaked]
    assert len(leaked) == 1, f"Expected outside note to be listed via traversal, got: {leaked}"
    return {"traversed_category": "../outside_dir", "leaked_count": len(leaked), "leaked_items": names}


def verify_0016_private_project_knowledge_leak():
    from app.database import init_db
    from app.services import knowledge_store, projects

    init_db()
    p = projects.create_project(name="CIS Private Project", owner="alice")
    pid = p["id"]
    rec = knowledge_store.create_knowledge_record(
        project_id=pid,
        knowledge_type="fact",
        subject="Confidential Merger Target",
        statement="Project Falcon targets Acme Corp at $42M.",
        scope="project",
    )
    rec_id = rec["id"] if isinstance(rec, dict) else rec
    unscoped = knowledge_store.list_knowledge_records(project_id=None, scope=None, limit=200)
    leaked_ids = [r["id"] for r in unscoped if r["id"] == rec_id]
    assert rec_id in leaked_ids, "Expected private scope='project' record to leak when project_id=None"
    return {"created_project_scoped_id": rec_id, "returned_in_unscoped_global_list": True}


def verify_0022_cross_module_signature_crashes():
    from app.services import deliverables
    from app.services.orchestration import deliberate_loop, protected_repo_verifier, working_memory

    # 1. working_memory -> detect_generation_truncation(expect_json=...) mismatch
    dl_sig = list(inspect.signature(deliberate_loop.detect_generation_truncation).parameters.keys())
    wm_src = inspect.getsource(working_memory.execute_checkpointed_work_boundary)
    type_err = None
    try:
        deliberate_loop.detect_generation_truncation("hello", expect_json=True)  # type: ignore[call-arg]
    except TypeError as exc:
        type_err = str(exc)
    assert type_err is not None and "expect_json" in wm_src

    # 2. work_mode -> deliverables.create_deliverable(title=..., content_summary=...) mismatch
    deliv_err = None
    try:
        deliverables.create_deliverable(project_id="p1", title="x", content_summary="y")  # type: ignore[call-arg]
    except TypeError as exc:
        deliv_err = str(exc)
    assert deliv_err is not None

    # 3. protected_repo_verifier line 839 3-tuple unpack on 2-tuple return
    suite_file = pathlib.Path(_BOOT_TMP) / "json_cases.json"
    suite_file.write_text(
        json.dumps({
            "schema": "qc.json_io_cases.v1",
            "entrypoint": "sol.py",
            "cases": [{"id": "c1", "requirement_id": "R1", "input": {"x": 1}, "expected": {"y": 2}}],
        }),
        encoding="utf-8",
    )
    ret_tuple = protected_repo_verifier.load_protected_holdout_suite(str(suite_file))
    assert isinstance(ret_tuple, tuple) and len(ret_tuple) == 2
    unpack_err = None
    try:
        _a, _b, _c = ret_tuple  # exact 3-tuple unpack performed at protected_repo_verifier.py:839
    except ValueError as exc:
        unpack_err = str(exc)
    assert unpack_err is not None

    return {
        "detect_generation_truncation_params": dl_sig,
        "truncation_call_type_error": type_err,
        "create_deliverable_call_type_error": deliv_err,
        "load_protected_holdout_suite_tuple_len": len(ret_tuple),
        "three_tuple_unpack_value_error": unpack_err,
    }


def verify_0025_paged_kv_disk_eviction_crash():
    from app.services.paged_kv.manager import PagedKVManager

    kv_dir = pathlib.Path(_BOOT_TMP) / "paged_kv_evict_repro"
    kv_dir.mkdir(parents=True, exist_ok=True)
    mgr = PagedKVManager(
        storage_dir=str(kv_dir),
        block_size=4,
        max_ram_blocks=1,
        max_ram_bytes=1,
        max_disk_bytes=120,
        compress=False,
    )
    tokens_1 = [10, 20, 30, 40]
    tokens_2 = [50, 60, 70, 80, 90, 100, 110, 120]
    mgr.ingest_prompt("seq-1", tokens_1, model_name="qwen2.5:7b")
    mgr.release_sequence("seq-1")
    # Writing tokens_2 exceeds max_disk_bytes and evicts tokens_1's disk file without pruning radix_tree
    mgr.ingest_prompt("seq-2", tokens_2, model_name="qwen2.5:7b")
    mgr.release_sequence("seq-2")
    err = None
    try:
        mgr.ingest_prompt("seq-3", tokens_1, model_name="qwen2.5:7b")
    except ValueError as exc:
        err = str(exc)
    assert err is not None and "missing stored page" in err.lower(), f"Expected ValueError, got: {err!r}"
    return {"raised_value_error": err}


def verify_0026_pipeline_parallel_schema_mismatch():
    from app.database import get_db_connection, init_db

    init_db()
    conn = get_db_connection()
    sql_err = None
    try:
        try:
            conn.execute(
                "SELECT id, pipeline_name, stage_index, total_stages, node_id, "
                "endpoint_url, model_name, layer_start, layer_end, total_layers, is_active "
                "FROM pipeline_cluster_stages WHERE is_active = 1"
            ).fetchall()
        except sqlite3.OperationalError as exc:
            sql_err = str(exc)
    finally:
        conn.close()
    assert sql_err is not None and "no such column: id" in sql_err
    return {"operational_error": sql_err}


def verify_0028_artifacts_fts_syntax_500():
    from app.database import init_db
    from app.services.artifacts.service import ArtifactService

    init_db()
    svc = ArtifactService()
    fts_err = None
    try:
        svc.list_artifacts(search_query="report.pdf")
    except sqlite3.OperationalError as exc:
        fts_err = str(exc)
    assert fts_err is not None and "fts5: syntax error" in fts_err.lower()
    return {"query": "report.pdf", "operational_error": fts_err}


def verify_0036_rtf_surrogate_and_observatory_0038():
    from app.database import init_db
    from app.services.observatory import collector as obs_collector
    from app.services.orchestration import file_ingestion

    init_db()
    rtf_err = None
    try:
        file_ingestion.ingest_uploaded_file(
            filename="emoji.rtf",
            content_bytes=b"{\\rtf1\\ansi Hello \\u-10240? world}",
            bind_working_memory=False,
        )
    except UnicodeEncodeError as exc:
        rtf_err = f"{type(exc).__name__}: {exc}"
    assert rtf_err is not None

    has_database_path = hasattr(obs_collector.settings, "database_path")
    has_db_path = hasattr(obs_collector.settings, "db_path")
    host_metrics = obs_collector.collect_controller_telemetry()
    db_size_val = (
        host_metrics.get("db_size_mb")
        if isinstance(host_metrics, dict)
        else getattr(host_metrics, "db_size_mb", "MISSING")
    )
    assert has_database_path is False and has_db_path is True
    assert db_size_val in (None, 0, 0.0)

    return {
        "rtf_surrogate_crash": rtf_err,
        "settings_has_database_path": has_database_path,
        "settings_has_db_path": has_db_path,
        "collected_db_size_mb": db_size_val,
    }


def main() -> int:
    checks = [
        ("CIS-AUD-0001", "SSH probe %ENV_VAR% secret exfiltration", verify_0001_env_secret_expansion),
        ("CIS-AUD-0002", "Worker Bearer token orchestration & global artifact bypass", verify_0002_worker_token_privilege_escalation),
        ("CIS-AUD-0003", "Work Mode Tier-1 unsandboxed write + pytest execution", verify_0003_work_mode_tier1_unsandboxed_commands),
        ("CIS-AUD-0005", "Backup restore over WAL DB stale -wal replay corruption", verify_0005_backup_restore_stale_wal_replay),
        ("CIS-AUD-0006", "Workspace confinement allows live controller app/ directory", verify_0006_workspace_confinement_bypass),
        ("CIS-AUD-0008", "Port 8091 self-block in validate_endpoint_url & get_gpu_worker_status", verify_0008_port_8091_self_block),
        ("CIS-AUD-0010", "Research checkpoint orchestration_runs.id FK violation drops search rows", verify_0010_research_checkpoint_fk_mismatch),
        ("CIS-AUD-0013", "CitationEngine grouped [1, 2] marker bypasses entailment", verify_0013_grouped_citation_bypass),
        ("CIS-AUD-0014", "Knowledge vault category=../ directory traversal disclosure", verify_0014_knowledge_category_traversal),
        ("CIS-AUD-0016", "Unscoped list_knowledge_records leaks private scope='project' records", verify_0016_private_project_knowledge_leak),
        ("CIS-AUD-0022", "Cross-module signature & tuple-unpack crashes (working_memory, deliverables, verifier)", verify_0022_cross_module_signature_crashes),
        ("CIS-AUD-0025", "PagedKVManager disk-quota eviction crashes prefix match with ValueError", verify_0025_paged_kv_disk_eviction_crash),
        ("CIS-AUD-0026", "pipeline_cluster_stages SQL 'no such column: id' schema crash", verify_0026_pipeline_parallel_schema_mismatch),
        ("CIS-AUD-0028", "ArtifactService.list_artifacts('report.pdf') FTS5 OperationalError crash", verify_0028_artifacts_fts_syntax_500),
        ("CIS-AUD-0036/0038", "RTF UTF-16 surrogate UnicodeEncodeError & Observatory settings.database_path bug", verify_0036_rtf_surrogate_and_observatory_0038),
    ]

    try:
        for fid, label, fn in checks:
            record(fid, label, fn)
    finally:
        shutil.rmtree(_BOOT_TMP, ignore_errors=True)

    verified_count = sum(1 for r in RESULTS if r["verified"])
    payload = {
        "harness": "docs/code-audit/intelligence-driven-2026-12-08-0442/raw/verify_cis_findings.py",
        "isolated_temp_dir_cleaned": not pathlib.Path(_BOOT_TMP).exists(),
        "total_checks": len(RESULTS),
        "verified_count": verified_count,
        "results": RESULTS,
    }
    out_path = pathlib.Path(__file__).with_name("verify_cis_findings_output.json")
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"Verified {verified_count}/{len(RESULTS)} checks.")
    for r in RESULTS:
        status = "PASS (REPRODUCED)" if r["verified"] else f"FAIL ({r.get('error')})"
        print(f"  [{r['finding_id']}] {r['check']}: {status}")
    return 0 if verified_count == len(RESULTS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
