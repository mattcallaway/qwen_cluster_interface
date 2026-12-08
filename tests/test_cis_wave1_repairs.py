"""Regression test suite for CIS Wave 1 P0 Security, Backup Corruption & Crash Repairs."""
from __future__ import annotations

import json
import os
import pathlib
import sqlite3
import subprocess
import sys

import pytest


def test_cis_aud_0001_ssh_probe_blocks_env_var_expansion_and_ssrf(monkeypatch, tmp_path):
    from app.services.hardware_probe import probe_remote_ssh

    monkeypatch.setenv("CIS_WAVE1_CANARY", "TOP_SECRET_CANARY_4242")

    # 1. %ENV_VAR% and $ENV_VAR syntax rejected without expansion or echoing secret
    for payload in ("%CIS_WAVE1_CANARY%/id_rsa", "$CIS_WAVE1_CANARY/id_rsa"):
        res = probe_remote_ssh("192.168.1.50", username="ubuntu", key_path=payload, timeout=1)
        assert res["success"] is False
        assert "TOP_SECRET_CANARY_4242" not in res["error"]
        assert "environment variable" in res["error"].lower()

    # 2. Arbitrary host file outside .ssh is rejected without existence oracle
    outside_file = tmp_path / "outside_secret.txt"
    outside_file.write_text("secret", encoding="utf-8")
    res_existing = probe_remote_ssh("192.168.1.50", username="ubuntu", key_path=str(outside_file), timeout=1)
    res_missing = probe_remote_ssh("192.168.1.50", username="ubuntu", key_path=str(tmp_path / "missing.txt"), timeout=1)
    assert res_existing["success"] is False and res_missing["success"] is False
    assert res_existing["error"] == res_missing["error"]
    assert str(tmp_path) not in res_existing["error"]

    # 3. Cloud metadata SSRF blocked on SSH probe
    res_meta = probe_remote_ssh("169.254.169.254", username="ubuntu", port=22, timeout=1)
    assert res_meta["success"] is False
    assert "cloud metadata" in res_meta["error"].lower()


def test_cis_aud_0005_and_0024_backup_restore_unlinks_stale_wal_and_enforces_admin_role(tmp_path):
    from app.auth import create_session_token
    from app.config import settings
    from app.services import backup as backup_svc

    data_dir = tmp_path / "wal_data"
    out_dir = tmp_path / "archives"
    (data_dir / "knowledge").mkdir(parents=True)
    (data_dir / "artifacts").mkdir(parents=True)
    out_dir.mkdir(parents=True)
    db_file = data_dir / "qwen_collective.db"

    c1 = sqlite3.connect(str(db_file))
    c1.execute("PRAGMA journal_mode=WAL;")
    c1.execute("CREATE TABLE items (id INTEGER PRIMARY KEY, label TEXT);")
    c1.execute("INSERT INTO items (id, label) VALUES (1, 'CLEAN_PRE_BACKUP');")
    c1.commit()
    c1.close()

    created = backup_svc.create_backup(
        output_dir=out_dir,
        data_dir=data_dir,
        db_path=db_file,
        artifacts_dir=data_dir / "artifacts",
        knowledge_dir=data_dir / "knowledge",
    )
    archive_path = pathlib.Path(created["archive_path"])

    # Leave uncheckpointed WAL frames on disk simulating active/crashed post-backup writes
    c2 = sqlite3.connect(str(db_file))
    c2.execute("PRAGMA wal_autocheckpoint=0;")
    c2.execute("UPDATE items SET label = 'STALE_WAL_MUTATION' WHERE id = 1;")
    c2.commit()
    wal_path = pathlib.Path(f"{db_file}-wal")
    shm_path = pathlib.Path(f"{db_file}-shm")
    assert wal_path.exists() and wal_path.stat().st_size > 0
    wal_bytes = wal_path.read_bytes()
    shm_bytes = shm_path.read_bytes() if shm_path.exists() else b""
    c2.close()
    wal_path.write_bytes(wal_bytes)
    if shm_bytes:
        shm_path.write_bytes(shm_bytes)

    res = backup_svc.restore_backup(archive_path=archive_path, target_data_dir=data_dir)
    assert res["status"] == "restored" and res["database_integrity"] == "ok"
    assert not pathlib.Path(f"{db_file}-wal").exists()
    # Exact file count (no off-by-one double counting of qwen_collective.db)
    inspected = backup_svc.inspect_backup(archive_path)
    assert res["restored_files_count"] == len(inspected["components"])

    c3 = sqlite3.connect(str(db_file))
    try:
        ic = c3.execute("PRAGMA integrity_check;").fetchone()[0]
        val = c3.execute("SELECT label FROM items WHERE id = 1;").fetchone()[0]
    finally:
        c3.close()
    assert ic.lower() == "ok"
    assert val == "CLEAN_PRE_BACKUP"

    # CIS-AUD-0024: Non-admin valid session token rejected for production overwrite
    alice_token = create_session_token("alice")
    with pytest.raises(PermissionError, match="admin"):
        backup_svc.restore_backup(
            archive_path=archive_path,
            target_data_dir=settings.data_dir,
            allow_production_overwrite=True,
            operator_id="alice",
            session_token=alice_token,
            dry_run=True,
        )

    # CIS-AUD-0024: Offline CLI --allow-production-overwrite --dry-run succeeds with --admin-password
    env = dict(os.environ)
    env["QC_DATA_DIR"] = str(data_dir)
    env["QC_ADMIN_PASSWORD"] = "cli_test_admin_secret_pw"
    env["QC_SECRET_KEY"] = "cli_test_secret_key_minimum_32_bytes_long_ok"
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "app.services.backup",
            "restore",
            str(archive_path),
            "--target-dir",
            str(data_dir),
            "--dry-run",
            "--allow-production-overwrite",
            "--admin-password",
            "cli_test_admin_secret_pw",
        ],
        cwd=str(pathlib.Path(__file__).resolve().parents[1]),
        env=env,
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert proc.returncode == 0, f"CLI failed: {proc.stderr}"
    cli_out = json.loads(proc.stdout)
    assert cli_out["status"] == "dry_run_success"


def test_cis_aud_0008_port_8091_allowed_and_cancel_request_id_sanitized():
    from app.services.inference import cancel_gpu_worker_request
    from app.services.network_security import validate_endpoint_url

    ok, reason = validate_endpoint_url("http://127.0.0.1:8091/v1/gpu/status", allow_localhost=True)
    assert ok is True, f"Port 8091 should be allowed for qc_gpu_worker, got: {reason}"

    bad = cancel_gpu_worker_request("../../v1/models/switch?x=1", endpoint_url="http://127.0.0.1:8091")
    assert bad["cancelled"] is False
    assert "invalid request_id" in bad["error"].lower()

    # Unreachable port returns structured dict instead of raising unhandled ConnectError
    offline = cancel_gpu_worker_request("req-12345", endpoint_url="http://127.0.0.1:8091")
    assert isinstance(offline, dict) and "cancelled" in offline


def test_cis_aud_0022_cross_module_contracts_execute_without_signature_or_unpack_errors(tmp_path):
    from app.services import deliverables, projects
    from app.services.orchestration import deliberate_loop, protected_repo_verifier

    # 1. JSON holdout 2-tuple unpack & public suite verification
    ws = tmp_path / "json_repo"
    (ws / "tests").mkdir(parents=True)
    (ws / "sol.py").write_text(
        "def double_x(x):\n    return {'y': x * 2}\n",
        encoding="utf-8",
    )
    cases_p = ws / "tests" / "cases.json"
    cases_p.write_text(
        json.dumps({
            "schema": "qc.json_io_cases.v1",
            "cases": [
                {"id": "c1", "requirement_id": "R1", "input": {"module": "sol", "function": "double_x", "args": [2]}, "expected": {"y": 4}},
                {"id": "c2", "requirement_id": "R1", "input": {"module": "sol", "function": "double_x", "args": [5]}, "expected": {"y": 10}},
            ],
        }),
        encoding="utf-8",
    )
    transport = protected_repo_verifier.make_local_blackbox_isolated_transport()
    protected_repo_verifier.configure_protected_repo_verifier(
        transport,
        backend_kind="local_blackbox_process_isolated_oracle",
        nonproduction=True,
        allow_uncontained_test_double=True,
    )
    try:
        pub_res = protected_repo_verifier.verify_repository_public_suite_protected(
            workspace_path=str(ws),
            test_rel_path="tests/cases.json",
        )
        assert pub_res["passed"] is True, f"JSON public suite failed: {pub_res}"

        # 2. Multi-file unittest suite sums tests_run across all test files
        ws_ut = tmp_path / "ut_repo"
        (ws_ut / "tests").mkdir(parents=True)
        (ws_ut / "app_mod.py").write_text("def add(a, b): return a + b\n", encoding="utf-8")
        (ws_ut / "tests" / "test_one.py").write_text(
            "import unittest\nfrom app_mod import add\n"
            "class T1(unittest.TestCase):\n"
            "    def test_a(self): self.assertEqual(add(1, 2), 3)\n"
            "    def test_b(self): self.assertEqual(add(2, 3), 5)\n",
            encoding="utf-8",
        )
        (ws_ut / "tests" / "test_two.py").write_text(
            "import unittest\nfrom app_mod import add\n"
            "class T2(unittest.TestCase):\n"
            "    def test_c(self): self.assertEqual(add(10, 5), 15)\n",
            encoding="utf-8",
        )
        ut_res = protected_repo_verifier.verify_repository_public_suite_protected(
            workspace_path=str(ws_ut),
        )
        assert ut_res["passed"] is True, f"Multi-file unittest public suite failed: {ut_res}"
        assert ut_res["tests_run"] == 3
    finally:
        protected_repo_verifier.configure_protected_repo_verifier(None)

    # 3. Truncation check expected_format + reason contract
    tc = deliberate_loop.detect_generation_truncation('{"a": 1', gen_tokens=100, num_predict=100, expected_format="json")
    assert tc["truncated"] is True and isinstance(tc["reason"], str) and tc["reason"]

    # 4. Deliverable registration with canonical name/description signature
    proj = projects.create_project(name="CIS Wave1 Deliv Contract", owner="admin")
    d_row = deliverables.create_deliverable(
        project_id=proj["id"],
        name="Wave 1 Report",
        deliverable_type="document",
        created_by="work_mode",
        description="Verified deliverable description",
    )
    assert d_row["name"] == "Wave 1 Report"


def test_cis_aud_0002_and_0029_worker_tokens_blocked_across_control_routes_and_bearer_rate_limited():
    from starlette.testclient import TestClient
    from app.auth import BEARER_RATE_LIMIT_MAX_FAILURES, reset_bearer_rate_limits
    from app.main import app
    from app.services import projects, worker as worker_svc

    reset_bearer_rate_limits()
    proj = projects.create_project(name="Worker Esc Guard Proj", owner="admin")
    worker_svc.register_worker_node(node_id="cis-wave1-worker", name="Wave1 Worker", hostname="127.0.0.1")
    _tid, raw_worker_token = worker_svc.create_worker_token("cis-wave1-worker")

    client = TestClient(app)
    headers = {"Authorization": f"Bearer {raw_worker_token}"}

    # Verify worker token is rejected (403) across orchestration, deliverables, files, work, studio, watches, chat, knowledge, observatory
    blocked_endpoints = [
        ("POST", f"/api/v1/projects/{proj['id']}/orchestration/approve", {}),
        ("PUT", f"/api/v1/projects/{proj['id']}/orchestration/plan", {}),
        ("POST", f"/api/v1/projects/{proj['id']}/orchestration/autonomy", {"level": 3}),
        ("GET", "/api/v1/artifacts", None),
        ("GET", "/api/v1/files", None),
        ("GET", "/api/v1/work/sessions", None),
        ("GET", "/api/v1/studio/runs", None),
        ("GET", "/api/v1/watches", None),
        ("POST", "/api/v1/chat/deliberate", {"message": "hi"}),
        ("GET", "/api/knowledge/records", None),
        ("GET", "/api/v1/observatory/overview", None),
    ]
    for method, path, body in blocked_endpoints:
        resp = client.request(method, path, json=body, headers=headers) if body is not None else client.request(method, path, headers=headers)
        assert resp.status_code == 403, f"Expected 403 for worker token on {method} {path}, got {resp.status_code}: {resp.text}"

    # Verify prefix-spoofed username 'operator_evil' does NOT receive superuser bypass
    from app.routes import deliverables as deliv_routes
    assert deliv_routes._user_can_access_project("operator_evil", proj["id"]) is False

    # Verify brute-force Bearer attempts trigger 429 rate limiting
    reset_bearer_rate_limits()
    try:
        for _ in range(BEARER_RATE_LIMIT_MAX_FAILURES):
            r = client.get("/api/v1/observatory/overview", headers={"Authorization": "Bearer wrong-password-guess"})
            assert r.status_code == 401
        r_limited = client.get("/api/v1/observatory/overview", headers={"Authorization": "Bearer wrong-password-guess"})
        assert r_limited.status_code == 429
    finally:
        reset_bearer_rate_limits()


def test_cis_aud_0004_and_0028_private_revoked_artifact_idor_closed_and_fts_punctuation_safe():
    from starlette.testclient import TestClient
    from app.auth import create_session_token
    from app.main import app
    from app.services import projects
    from app.services.artifacts.service import ArtifactService

    svc = ArtifactService()
    alice_proj = projects.create_project(name="Alice Private Proj", owner="alice")
    bob_proj = projects.create_project(name="Bob Proj", owner="bob")

    art = svc.register_artifact(
        name="confidential-report.pdf",
        data=b"Alice confidential M&A model",
        project_id=alice_proj["id"],
        artifact_type="document",
        visibility="private",
        created_by="alice",
    )
    art_id = art["id"]

    # CIS-AUD-0028: Punctuation / filename extension / operator FTS queries do not raise OperationalError
    for sq in ("report.pdf", "confidential-report.pdf", '"unclosed', "AND OR NOT", "..."):
        listed = svc.list_artifacts(search_query=sq)
        assert isinstance(listed, list)

    # CIS-AUD-0004: Bob cannot hijack Alice's private artifact via SSR form POSTs or service create_project_from_artifact
    with pytest.raises(PermissionError):
        svc.create_project_from_artifact(
            artifact_id=art_id,
            user_objective="Hijack private artifact",
            created_by="bob",
            enforce_access=True,
        )

    bob_cookie = create_session_token("bob")
    client = TestClient(app)
    client.cookies.set("qc_session", bob_cookie)
    import hashlib, hmac
    from app.config import settings
    bob_csrf = hmac.new(settings.secret_key.encode("utf-8"), f"csrf:{bob_cookie}".encode("utf-8"), hashlib.sha256).hexdigest()[:32]

    for form_url, form_data in [
        (f"/deliverables/{art_id}/create-project", {"user_objective": "Hijack", "csrf_token": bob_csrf}),
        (f"/deliverables/{art_id}/reuse", {"target_project_id": bob_proj["id"], "csrf_token": bob_csrf}),
        (f"/deliverables/{art_id}/knowledge", {"csrf_token": bob_csrf}),
    ]:
        r = client.post(form_url, data=form_data, follow_redirects=False)
        assert r.status_code == 403, f"Expected 403 for Bob on {form_url}, got {r.status_code}"

    # Revoking artifact also blocks create_project_from_artifact even for owner
    svc.revoke_artifact(art_id, revoked_by="alice", reason="Compromised draft")
    with pytest.raises(PermissionError):
        svc.create_project_from_artifact(
            artifact_id=art_id,
            user_objective="Resurrect revoked artifact",
            created_by="alice",
        )


def test_cis_aud_0011_0014_0016_research_xss_knowledge_traversal_and_private_scope_isolation(tmp_path, monkeypatch):
    from starlette.testclient import TestClient
    from app.auth import create_session_token
    from app.main import app
    from app.services import knowledge as knowledge_svc, knowledge_store, projects

    # 1. CIS-AUD-0011: research/index.html renders apostrophes/XSS titles & javascript: URLs safely via data-* attributes
    p = projects.create_project(name="Research XSS Guard", owner="admin")
    from app.database import get_db_connection
    conn = get_db_connection()
    try:
        conn.execute(
            """INSERT INTO research_sources (
                id, project_id, canonical_url, original_url, title,
                retrieved_at, content_hash, status, quality_score, created_at, updated_at
            ) VALUES (?, ?, 'https://ex.test/1', 'javascript:alert(1)', ?, datetime('now'), 'sha-1', 'fetched', 0.91, datetime('now'), datetime('now'))""",
            (f"src-xss-{p['id'][:8]}", p["id"], "Title'); alert('XSS');//"),
        )
        conn.execute(
            """INSERT INTO research_claims (
                id, project_id, claim_text, category, verification_status, contradiction_details, created_at, updated_at
            ) VALUES (?, ?, ?, 'fact', 'supported', 'Minor variance noted', datetime('now'), datetime('now'))""",
            (f"clm-xss-{p['id'][:8]}", p["id"], "Claim'); alert('XSS2');//"),
        )
        conn.commit()
    finally:
        conn.close()

    client = TestClient(app)
    client.cookies.set("qc_session", create_session_token("admin"))
    html_resp = client.get(f"/projects/{p['id']}/research")
    assert html_resp.status_code == 200
    body = html_resp.text
    assert "onclick=\"viewSourceContent(" not in body
    assert "onclick=\"viewClaimDetails(" not in body
    assert 'href="javascript:alert(1)"' not in body
    assert "SUPPORTED" in body
    assert "Minor variance noted" in body

    # 2. CIS-AUD-0014: knowledge.py blocks category traversal & non-.md writes
    parent_dir = tmp_path / "vault_wrap"
    (parent_dir / "knowledge" / "system").mkdir(parents=True)
    (parent_dir / "outside").mkdir(parents=True)
    (parent_dir / "outside" / "secret.md").write_text("# Secret\n", encoding="utf-8")
    with monkeypatch.context() as m:
        m.setattr(knowledge_svc.settings, "data_dir", parent_dir)
        with pytest.raises(ValueError):
            knowledge_svc.list_all_notes(category="../outside")
        with pytest.raises(ValueError):
            knowledge_svc.write_note_atomic("system/payload.html", "<h1>bad</h1>")

    # 3. CIS-AUD-0016: Unscoped list/search_knowledge_records excludes unpromoted scope='project' records
    priv_rec = knowledge_store.create_knowledge_record(
        project_id=p["id"],
        subject="UltraSecretCodewordZebra99",
        statement="Private project-only fact about UltraSecretCodewordZebra99.",
        scope="project",
    )
    unscoped_list = knowledge_store.list_knowledge_records(project_id=None, scope=None, limit=200)
    assert all(r["id"] != priv_rec["id"] for r in unscoped_list)

    unscoped_search = knowledge_store.search_knowledge_records("UltraSecretCodewordZebra99", project_id=None, scope=None)
    assert all(r["id"] != priv_rec["id"] for r in unscoped_search)

    scoped_search = knowledge_store.search_knowledge_records("UltraSecretCodewordZebra99", project_id=p["id"])
    assert any(r["id"] == priv_rec["id"] for r in scoped_search)


# ===========================================================================
# 3. SUB-BATCH 1C — CIS-RT-A3 (CIS-AUD-0003, CIS-AUD-0006)
# ===========================================================================

def test_cis_aud_0003_and_0006_tier2_host_command_escalation_and_bidirectional_workspace_confinement(tmp_path, monkeypatch):
    import os
    import subprocess
    from pathlib import Path
    from app.config import settings
    from app.services.orchestration import compositional_dag as cdag
    from app.services.orchestration import tool_catalogue
    from app.services.orchestration import work_mode as wm_work

    # 1. CIS-AUD-0003: Unsandboxed local code-executing test runners & dangerous git/node flags escalate to Tier 2
    for tier2_cmd in [
        ["pytest", "tests/"],
        ["python", "-m", "pytest", "tests/"],
        ["python", "-m", "unittest", "discover"],
        ["python", "-m", "doctest", "mod.py"],
        ["node", "--test", "suite.js"],
        ["node", "--check", "-e", "process.exit(1)"],
        ["git", "diff", "--ext-diff"],
        ["git", "log", "--output=/tmp/leak.txt"],
        ["git", "status", "-c", "core.fsmonitor=evil"],
    ]:
        tier, reason = cdag.classify_command_autonomy_tier(tier2_cmd)
        assert tier == 2, f"Expected Tier 2 for {tier2_cmd}, got Tier {tier} ({reason})"

    # Non-executing syntax/read checks remain Tier 1
    for tier1_cmd in [
        ["python", "-m", "py_compile", "mod.py"],
        ["python", "-m", "json.tool", "data.json"],
        ["node", "--check", "app.js"],
        ["git", "status"],
        ["git", "diff", "--stat"],
    ]:
        tier, reason = cdag.classify_command_autonomy_tier(tier1_cmd)
        assert tier == 1, f"Expected Tier 1 for {tier1_cmd}, got Tier {tier} ({reason})"

    # 2. CIS-AUD-0006: Controller repo subdirectories (<repo>/app) and data_dir subdirectories (<data>/knowledge) are blocked
    repo_root = Path(wm_work.__file__).resolve().parents[3]
    repo_app_subdir = repo_root / "app"

    with pytest.raises(wm_work.WorkModeError):
        wm_work.validate_and_resolve_workspace_root(str(repo_root))
    with pytest.raises(wm_work.WorkModeError):
        wm_work.validate_and_resolve_workspace_root(str(repo_app_subdir))
    with pytest.raises(PermissionError):
        tool_catalogue.validate_and_confine_workspace_path(str(repo_app_subdir))

    data_knowledge_dir = settings.data_dir / "knowledge"
    data_knowledge_dir.mkdir(parents=True, exist_ok=True)
    with pytest.raises(wm_work.WorkModeError):
        wm_work.validate_and_resolve_workspace_root(str(settings.data_dir))
    with pytest.raises(wm_work.WorkModeError):
        wm_work.validate_and_resolve_workspace_root(str(data_knowledge_dir))
    with pytest.raises(PermissionError):
        tool_catalogue.validate_and_confine_workspace_path(str(data_knowledge_dir))

    # Managed workspaces subdir inside settings.workspaces_dir IS allowed
    managed_ws = settings.workspaces_dir / "safe_proj_ws"
    managed_ws.mkdir(parents=True, exist_ok=True)
    assert wm_work.validate_and_resolve_workspace_root(str(managed_ws)) == managed_ws.resolve()
    assert tool_catalogue.validate_and_confine_workspace_path(str(managed_ws), enforce_allowed_roots=True) == managed_ws.resolve()

    # QC_ALLOWED_WORKSPACE_ROOTS enforced by work_mode when configured
    allowed_parent = tmp_path / "allowed_root"
    outside_dir = tmp_path / "outside_unapproved"
    allowed_ws = allowed_parent / "proj1"
    allowed_ws.mkdir(parents=True)
    outside_dir.mkdir(parents=True)
    with monkeypatch.context() as m:
        m.setenv("QC_ALLOWED_WORKSPACE_ROOTS", str(allowed_parent))
        m.setattr(settings, "allowed_workspace_roots", str(allowed_parent))
        assert wm_work.validate_and_resolve_workspace_root(str(allowed_ws)) == allowed_ws.resolve()
        with pytest.raises(wm_work.WorkModeError):
            wm_work.validate_and_resolve_workspace_root(str(outside_dir))

    # Windows junction / symlink inside workspace rejected by work_mode
    junc_ws = tmp_path / "junc_ws"
    junc_ws.mkdir(parents=True)
    link_target = junc_ws / "escape_link"
    if os.name == "nt":
        subprocess.run(["cmd", "/c", "mklink", "/J", str(link_target), str(outside_dir)], check=True, capture_output=True)
    else:
        link_target.symlink_to(outside_dir, target_is_directory=True)
    with pytest.raises(wm_work.WorkModeError):
        wm_work.validate_and_resolve_workspace_root(str(junc_ws))
