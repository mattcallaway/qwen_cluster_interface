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
