"""Permanent regression tests for CIS Wave 3 P2 repairs (CIS-RT-C5, CIS-RT-C6, CIS-RT-E1, CIS-RT-F1)."""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import socket
import sqlite3
import tarfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from starlette.testclient import TestClient

from app.auth import create_session_token
from app.config import settings
from app.database import db_connection, init_db
from app.main import app
from app.routes import chat as chat_routes
from app.services import backup as backup_svc
from app.services import deliverables as deliv_svc
from app.services import inference as inf_svc
from app.services import infrastructure as infra_svc
from app.services import knowledge_store as ks_svc
from app.services import machine_registry as mr_svc
from app.services import projects as proj_svc
from app.services import tasks as task_svc
from app.services import vps as vps_svc
from app.services.artifacts.service import ArtifactService
from app.services.context_packet import build_project_context_packet
from app.services.observatory import analytics as obs_analytics
from app.services.observatory import collector as obs_collector
from app.services.observatory import storage as obs_storage
from app.services.orchestration import model_router
from app.services.pipeline_parallel.activation_protocol import ActivationProtocol
from app.services.pipeline_parallel.socket_transport import recv_framed_bytes, send_framed_bytes
from app.services.pipeline_parallel.stage1_server import Stage1SocketServer
from app.services.secret_crypto import ENC_PREFIX, decrypt_secret_at_rest, encrypt_secret_at_rest
from vps_agent.agent import VPSWorkerAgent
from vps_agent.config import AgentConfig

CSRF_RE = re.compile(r'name="csrf_token" value="([0-9a-f]+)"')


@pytest.fixture
def isolated_wave3_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    for sub in ("artifacts", "knowledge", "evidence", "backups"):
        (data_dir / sub).mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(settings, "data_dir", data_dir)
    monkeypatch.setattr(settings, "secret_key", "wave3-test-secret-key-0123456789abcdef")
    init_db()
    from app.auth import ensure_default_admin
    ensure_default_admin()
    return data_dir


# ===========================================================================
# 1. CIS-RT-C5: Standalone Chat Isolation, M13 Context Packet, OpenAI/Probe/Timeout
# ===========================================================================


def test_rt_c5_standalone_chat_isolation_and_default_session_user_scoping(isolated_wave3_env: Path) -> None:
    """Standalone chat sessions must never leak private project objectives/deliverables, and default-session is isolated per user."""
    proj = proj_svc.create_project(
        name="Confidential Merger Project",
        owner="alice",
        objective="TOP_SECRET_ACQUISITION_TARGET_OMEGA_99",
    )
    deliv_svc.create_deliverable(
        proj["id"],
        "SUPER_PRIVATE_VALUATION_MODEL_X1",
        "report",
        "alice",
        description="Confidential EBITDA schedule",
    )

    standalone_ctx = chat_routes.build_system_context(project_id=None, search_query="acquisition")
    assert standalone_ctx is not None
    assert "TOP_SECRET_ACQUISITION_TARGET_OMEGA_99" not in standalone_ctx
    assert "SUPER_PRIVATE_VALUATION_MODEL_X1" not in standalone_ctx
    assert "Confidential Merger Project" not in standalone_ctx

    # First claimant of 'default-session' owns it; a second distinct user receives an isolated conv-* session
    s_alice, _ = chat_routes.get_or_create_conversation("alice", session_id="default-session")
    assert s_alice == "default-session"
    s_bob, _ = chat_routes.get_or_create_conversation("bob", session_id="default-session")
    assert s_bob != "default-session"
    assert s_bob.startswith("conv-")


def test_rt_c5_missing_backend_persists_user_prompt_and_deliberate_bounds(isolated_wave3_env: Path) -> None:
    """POST /chat/send with no active backend preserves user prompt + retryable error, and /api/v1/chat/deliberate validates body bounds."""
    client = TestClient(app)
    tok = create_session_token("admin")
    client.cookies.set("qc_session", tok)

    page = client.get("/chat")
    m = CSRF_RE.search(page.text)
    assert m, "Expected csrf_token form input"
    csrf = m.group(1)

    send_res = client.post(
        "/chat/send",
        data={"csrf_token": csrf, "message": "Important operator instruction while backend offline"},
        follow_redirects=False,
    )
    assert send_res.status_code == 302

    with db_connection() as conn:
        msgs = [dict(r) for r in conn.execute("SELECT role, content FROM chat_messages ORDER BY id ASC").fetchall()]
    assert len(msgs) == 2
    assert msgs[0]["role"] == "user"
    assert "Important operator instruction while backend offline" in msgs[0]["content"]
    assert msgs[1]["role"] == "assistant"
    assert "Retryable Turn Error" in msgs[1]["content"]

    # Non-dict JSON body on /api/v1/chat/deliberate returns HTTP 400 (never TypeError 500)
    bad_json = client.post(
        "/api/v1/chat/deliberate",
        headers={"X-CSRF-Token": csrf, "Content-Type": "application/json"},
        content=json.dumps(["not", "a", "dict"]),
    )
    assert bad_json.status_code == 400

    # Oversized message >16,000 chars rejected with HTTP 400
    huge_msg = client.post(
        "/api/v1/chat/deliberate",
        headers={"X-CSRF-Token": csrf},
        json={"message": "x" * 16005},
    )
    assert huge_msg.status_code == 400


def test_rt_c5_context_packet_m13_artifacts_revocation_confinement_and_budget(isolated_wave3_env: Path) -> None:
    """build_project_context_packet embeds valid M13 CAS artifacts (even without decisions), blocks revoked/outside files, and honors token_budget."""
    proj = proj_svc.create_project(
        name="M13 Context Packet Project",
        owner="admin",
        objective="Verify M13 artifact inclusion and strict token budgeting",
    )
    pid = proj["id"]

    art_svc = ArtifactService(storage_dir=isolated_wave3_env / "artifacts")
    valid_art = art_svc.register_artifact(
        name="findings.md",
        data=b"VERIFIED_M13_CAS_EXCERPT_CONTENT_ALPHA_777",
        project_id=pid,
        description="Verified Engineering Findings",
        created_by="admin",
    )
    revoked_art = art_svc.register_artifact(
        name="poison.md",
        data=b"REVOKED_POISON_SHOULD_NEVER_ENTER_CONTEXT",
        project_id=pid,
        description="Revoked Poisoned Draft",
        created_by="admin",
    )
    art_svc.revoke_artifact(revoked_art["id"], revoked_by="admin", reason="Corrupted draft")

    # Also test legacy artifact_metadata row pointing outside settings.data_dir (must be blocked)
    outside_secret = isolated_wave3_env.parent / "outside_secret.txt"
    outside_secret.write_text("HOST_OUTSIDE_DATA_DIR_SECRET_999", encoding="utf-8")
    with db_connection() as conn:
        conn.execute(
            """INSERT INTO artifact_metadata (
                   id, project_id, filename, mime_type, size_bytes, sha256, storage_path,
                   provenance, validation_state, created_at
               ) VALUES ('legacy-out-escape-1', ?, 'outside_secret.txt', 'text/plain', 32, '00', ?, 'user_supplied', 'valid', ?)""",
            (pid, str(outside_secret), datetime.now(timezone.utc).isoformat()),
        )
        conn.commit()

    packet = build_project_context_packet(pid, token_budget=1800, search_query="findings.md poison.md outside_secret.txt")
    rendered = packet["rendered_markdown"]
    assert "VERIFIED_M13_CAS_EXCERPT_CONTENT_ALPHA_777" in rendered
    assert "[UNTRUSTED_ARTIFACT_EXCERPT source=" in rendered
    assert "[/UNTRUSTED_ARTIFACT_EXCERPT]" in rendered
    assert "REVOKED_POISON_SHOULD_NEVER_ENTER_CONTEXT" not in rendered
    assert "HOST_OUTSIDE_DATA_DIR_SECRET_999" not in rendered
    assert packet["estimated_tokens"] <= 1800
    assert valid_art["id"] != revoked_art["id"]


def test_rt_c5_openai_model_payload_probe_per_model_and_worker_timeout_status(isolated_wave3_env: Path) -> None:
    """OpenAI /v1/chat/completions sends model + X-Request-ID without non-standard body keys; node_inventory isolates per-model probes; WorkerOllamaProvider preserves timeout."""
    reg = inf_svc.register_inference_backend(
        name="Standard vLLM Endpoint",
        backend_type="vllm_openai",
        endpoint_url="http://127.0.0.1:8080",
        api_key="sk-test-vllm-secret",
    )
    inf_svc.update_backend_status(reg["id"], "ready", model_name="Qwen/Qwen2.5-7B-Instruct")

    captured = {}

    def fake_sync_http(client, method, url, **kwargs):
        captured["url"] = url
        captured["json"] = kwargs.get("json", {})
        captured["headers"] = kwargs.get("headers", {})
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "{\"answer\": \"ok\"}"}}], "model": "Qwen/Qwen2.5-7B-Instruct"},
            request=httpx.Request(method, url),
        )

    with patch("app.services.inference.safe_execute_http_sync", side_effect=fake_sync_http):
        res = inf_svc.send_chat_completion_sync(
            [{"role": "user", "content": "Hello"}],
            request_id="req-sync-123",
            tenant_id="proj-42",
            json_schema={"type": "object", "properties": {"answer": {"type": "string"}}},
        )
    assert res.get("error") is None
    assert captured["json"]["model"] == "Qwen/Qwen2.5-7B-Instruct"
    assert "request_id" not in captured["json"]
    assert "tenant_id" not in captured["json"]
    assert captured["json"]["response_format"]["type"] == "json_schema"
    assert captured["headers"]["X-Request-ID"] == "req-sync-123"
    assert captured["headers"]["X-Tenant-ID"] == "proj-42"

    # Per-(node_id, model) probe isolation in node_inventory()
    now = datetime.now(timezone.utc).isoformat()
    with db_connection() as conn:
        conn.execute(
            """INSERT INTO infrastructure_nodes (
                   id, name, role, hostname, ip_address, tailscale_status, os_name, os_version,
                   architecture, cpu_info, installed_ram_mb, available_ram_mb, storage_total_gb, storage_free_gb,
                   installed_runtimes_json, registered_services_json, available_models_json,
                   health_status, last_contact_at, last_inventory_at, capability_restrictions_json,
                   notes, is_enabled, created_at, updated_at
               ) VALUES (
                   'node-multi-model', 'Multi Model Worker', 'inference_node', 'mm-host', '100.64.1.25', 'connected',
                   'Linux', '6.8', 'x86_64', 'Ryzen', 32768, 24000, 500.0, 300.0,
                   '["ollama"]', '["qwen-worker"]', '["qwen2.5:3b", "qwen2.5:14b"]',
                   'online', ?, ?, '{}', '', 1, ?, ?
               )""",
            (now, now, now, now),
        )
        conn.commit()

    model_router.verify_node_model_capability("node-multi-model", "qwen2.5:3b", verified_by="admin", passed=True)

    inv = {n["id"]: n for n in model_router.node_inventory()}
    mm = inv["node-multi-model"]
    assert "qwen2.5:3b" in mm["verified_models"]
    assert "qwen2.5:14b" not in mm["verified_models"]
    assert mm["model_probe_status"].get("qwen2.5:3b") == "passed"
    assert mm["model_probe_status"].get("qwen2.5:14b") is None

    # WorkerOllamaProvider.poll() must record status='timeout' (never overwritten to 'cancelled')
    prov = model_router.WorkerOllamaProvider()
    t_work = task_svc.create_task(title="Timed Out Inference Task", task_type="inference")
    with db_connection() as conn:
        conn.execute(
            "UPDATE tasks SET status = 'in_progress', updated_at = '2020-01-01T00:00:00+00:00' WHERE id = ?",
            (t_work["id"],),
        )
        conn.execute(
            """INSERT INTO model_inference_requests (
                   id, run_id, orch_task_id, purpose, node_id, model, task_id, status, prompt_chars, created_at
               ) VALUES ('ireq-timeout-01', NULL, NULL, 'task', 'node-multi-model', 'qwen2.5:3b', ?, 'submitted', 20, '2020-01-01T00:00:00+00:00')""",
            (t_work["id"],),
        )
        conn.commit()

    polled = prov.poll("ireq-timeout-01", timeout_seconds=1, queue_timeout_seconds=1)
    assert polled["status"] == "timeout"
    assert polled["error_class"] == "model_timeout"
    polled_again = prov.poll("ireq-timeout-01", timeout_seconds=1, queue_timeout_seconds=1)
    assert polled_again["status"] == "timeout"


# ===========================================================================
# 2. CIS-RT-C6: System Observatory DB Size, Alert Lifecycle, Analytics, Infra Sync
# ===========================================================================


def test_rt_c6_observatory_db_size_alert_resolution_and_analytics(isolated_wave3_env: Path) -> None:
    """Collector measures positive db_size_mb via settings.db_path; acknowledged/controller alerts deduplicate and resolve; analytics counts queued & retries."""
    sample = obs_collector.collect_controller_telemetry()
    assert sample["db_size_mb"] is not None
    assert sample["db_size_mb"] > 0.0

    # Controller-local (unregistered node_id -> NULL node_id with reported_node_id='controller-ephemeral')
    a1 = obs_storage.create_alert(
        rule_name="wal_growth_threshold",
        category="storage",
        node_id="controller-ephemeral",
        severity="warning",
        title="WAL Growth Threshold",
        description="WAL exceeded 64 MB",
        metrics={"wal_mb": 72.5},
    )
    assert a1 is not None
    # Acknowledge alert, then re-fire same condition -> must suppress/deduplicate, NOT spawn a duplicate!
    obs_storage.acknowledge_alert(a1, "admin")
    a2 = obs_storage.create_alert(
        rule_name="wal_growth_threshold",
        category="storage",
        node_id="controller-ephemeral",
        severity="warning",
        title="WAL Growth Threshold",
        description="WAL exceeded 80 MB",
        metrics={"wal_mb": 80.0},
    )
    assert a2 == a1
    active_before = [a for a in obs_storage.get_alerts() if a["state"] in ("firing", "acknowledged")]
    assert sum(1 for a in active_before if a["rule_name"] == "wal_growth_threshold") == 1

    # Auto-resolve using original node_id='controller-ephemeral' must resolve cleanly!
    resolved_ok = obs_storage.resolve_alert(rule_name="wal_growth_threshold", node_id="controller-ephemeral")
    assert resolved_ok is True
    firing = [a for a in obs_storage.get_alerts() if a["state"] in ("firing", "acknowledged")]
    assert not any(a["id"] == a1 for a in firing)

    # Analytics queued task count + retry overhead percentage
    from app.services.orchestration import engine as orch_engine
    t1 = task_svc.create_task(title="Queued Analytics Task", task_type="python_execution")
    created_pr = orch_engine.create_project_with_run(
        "Orch Analytics Proj",
        "admin",
        {"objective": "Verify Observatory retry overhead analytics."},
        1,
    )
    run_id = created_pr["run"]["id"]
    now = datetime.now(timezone.utc).isoformat()
    with db_connection() as conn:
        conn.execute("UPDATE tasks SET status = 'queued' WHERE id = ?", (t1["id"],))
        conn.execute(
            """INSERT INTO orchestration_plan_revisions (
                   id, run_id, revision_number, status, source, plan_json,
                   validation_json, model_info_json, created_by, created_at
               ) VALUES ('rev-an-1', ?, 1, 'approved', 'template', '{}', '{}', '{}', 'admin', ?)""",
            (run_id, now),
        )
        conn.execute(
            """INSERT INTO orchestration_tasks (
                   id, run_id, revision_id, plan_key, stage_id, title, agent_role,
                   action_json, acceptance_json, required_capabilities_json, preferred_models_json, allowed_nodes_json,
                   priority, max_attempts, timeout_seconds, approval_mode, risk, state, attempts, created_at, updated_at
               ) VALUES ('ot-an-1', ?, 'rev-an-1', 'step_1', NULL, 'Retried Orch Task', 'execution',
                         '{}', '{}', '[]', '[]', '[]', 2, 3, 60, 'auto', 'low', 'accepted', 2, ?, ?)""",
            (run_id, now, now),
        )
        conn.commit()

    overview = obs_analytics.get_cluster_overview()
    assert overview["tasks"]["queued"] >= 1

    eff = obs_analytics.get_task_and_worker_efficiency()
    assert eff["orchestrator"]["tasks"]["retried_tasks"] >= 1
    assert eff["orchestrator"]["task_retry_overhead_percent"] > 0.0


def test_rt_c6_dynamic_machine_sync_and_remote_capability_verification_truthfulness(isolated_wave3_env: Path) -> None:
    """Newly registered dynamic node-* machines sync into infrastructure_nodes, and offline remote workers cannot pass verify_capability via local controller probes."""
    dyn_rec = mr_svc.register_machine(
        display_name="Dynamic GPU Rig 09",
        ip_address="100.64.99.9",
        role="distributed_worker",
        connection_type="api",
        os_info="Ubuntu 24.04",
    )
    dyn_id = dyn_rec["id"]
    assert dyn_id.startswith("node-")

    infra_svc.sync_from_existing_machines_and_vps()
    synced = infra_svc.get_node(dyn_id)
    assert synced is not None
    assert synced["name"] == "Dynamic GPU Rig 09"

    cap = infra_svc.register_capability(
        capability_id=f"cap_{dyn_id}_python",
        node_id=dyn_id,
        category="python_execution",
        name="Remote Python Sandbox",
        description="Remote worker Python 3.12 runtime",
    )
    verif = infra_svc.verify_capability(cap["id"], verified_by="admin")
    assert verif["passed"] is False
    assert verif["verification_status"] == "failed"


# ===========================================================================
# 3. CIS-RT-E1: Stage-7 record_contradiction, Relocated Harness, Idempotent GETs, Thread-Local Session
# ===========================================================================


def test_rt_e1_record_contradiction_preserves_stage7_trust_demotion_and_conflict_ledger(isolated_wave3_env: Path) -> None:
    """record_contradiction must delegate to Stage-7 record_knowledge_conflict (demoting trust_tier and inserting knowledge_conflicts)."""
    proj = proj_svc.create_project(name="Stage 7 Governance Test", owner="admin", objective="Epistemic safety")
    rec_a = ks_svc.create_knowledge_record(
        subject="Max Cluster Batch Size",
        statement="Batch size limit is 64.",
        project_id=proj["id"],
        source_ids=["src-a1", "src-a2"],
        verification_status="supported",
        access_policy="collective_shareable",
    )
    admin_tok = create_session_token("admin")
    ks_svc.transition_trust_tier(rec_a["id"], "candidate")
    ks_svc.transition_trust_tier(rec_a["id"], "corroborated")
    ks_svc.transition_trust_tier(rec_a["id"], "reviewed", session_token=admin_tok, notes="Reviewed")
    ks_svc.transition_trust_tier(rec_a["id"], "reusable", session_token=admin_tok)
    assert ks_svc.get_knowledge_record(rec_a["id"])["trust_tier"] == "reusable"

    rec_b = ks_svc.create_knowledge_record(
        subject="Max Cluster Batch Size v2",
        statement="Batch size limit was lowered to 32.",
        project_id=proj["id"],
        source_ids=["src-b1"],
    )

    conflict_id = ks_svc.record_contradiction(rec_a["id"], rec_b["id"], reason="Benchmark OOM above 32")
    assert conflict_id.startswith("cnf-")

    after_a = ks_svc.get_knowledge_record(rec_a["id"])
    assert after_a["verification_status"] == "contradicted"
    assert after_a["trust_tier"] == "candidate"
    conflicts = ks_svc.list_knowledge_conflicts()
    assert any(c["id"] == conflict_id for c in conflicts)

    # Confirm acceptance_harness is no longer inside production app/services/orchestration/
    repo_root = Path(__file__).resolve().parent.parent
    assert not (repo_root / "app" / "services" / "orchestration" / "acceptance_harness.py").exists()
    assert (repo_root / "tests" / "benchmarks" / "acceptance_harness.py").is_file()


def test_rt_e1_http_get_routes_perform_zero_db_writes_and_zero_outbound_sockets(isolated_wave3_env: Path) -> None:
    """GET /infrastructure, GET /studio, GET /chat, and GET /chat/context-preview must perform zero DB writes and zero outbound TCP probes."""
    client = TestClient(app)
    client.cookies.set("qc_session", create_session_token("admin"))

    with db_connection() as conn:
        before_convs = conn.execute("SELECT COUNT(*) FROM chat_conversations").fetchone()[0]
        before_nodes = conn.execute("SELECT COUNT(*) FROM infrastructure_nodes").fetchone()[0]

    with patch("socket.create_connection", side_effect=AssertionError("Outbound TCP socket forbidden on HTTP GET!")):
        r_infra = client.get("/infrastructure")
        assert r_infra.status_code == 200
        assert "Windows Controller" in r_infra.text

        r_studio = client.get("/studio")
        assert r_studio.status_code == 200
        assert "Multi-File Software Studio" in r_studio.text

        r_chat = client.get("/chat")
        assert r_chat.status_code == 200
        assert "Local Model Conversation" in r_chat.text

        r_prev = client.get("/chat/context-preview?session_id=nonexistent-preview-id")
        assert r_prev.status_code == 200
        assert r_prev.json()["mode"] == "standalone"

    with db_connection() as conn:
        after_convs = conn.execute("SELECT COUNT(*) FROM chat_conversations").fetchone()[0]
        after_nodes = conn.execute("SELECT COUNT(*) FROM infrastructure_nodes").fetchone()[0]

    assert after_convs == before_convs == 0
    assert after_nodes == before_nodes == 0


def test_rt_e1_vps_worker_agent_uses_thread_local_http_sessions(tmp_path: Path) -> None:
    """VPSWorkerAgent.session must return distinct requests.Session instances across worker threads while honoring test overrides."""
    cfg = AgentConfig(
        controller_url="http://127.0.0.1:8000",
        worker_id="vps-tls-test",
        worker_name="TLS Session Worker",
        buffer_db_path=str(tmp_path / "buf.db"),
        token_file_path=str(tmp_path / "tok.json"),
    )
    agent = VPSWorkerAgent(config=cfg)
    main_sess = agent.session
    other_sessions = []

    def grab_session():
        other_sessions.append(agent.session)

    t = threading.Thread(target=grab_session)
    t.start()
    t.join(timeout=5.0)
    assert len(other_sessions) == 1
    assert other_sessions[0] is not main_sess


# ===========================================================================
# 4. CIS-RT-F1: At-Rest Secret Encryption, Stage1 HMAC Fail-Closed & Signed Egress, Worker Manifest Parity
# ===========================================================================


def test_rt_f1_at_rest_secret_encryption_in_sqlite_and_backups(isolated_wave3_env: Path, tmp_path: Path) -> None:
    """inference_backends.api_key and vps_nodes.auth_token must be stored encrypted (enc:v1:...) in SQLite and inside backup archives."""
    raw_api_key = "sk-live-super-sensitive-backend-secret-12345"
    raw_vps_tok = "wk-live-super-sensitive-vps-bearer-67890"

    be = inf_svc.register_inference_backend(
        name="Encrypted Cloud Fallback",
        backend_type="openai_compatible",
        endpoint_url="http://127.0.0.1:8081",
        api_key=raw_api_key,
    )
    vps_id = vps_svc.register_vps_node(
        name="Encrypted VPS Companion",
        endpoint_url="http://127.0.0.1:8000",
        auth_token=raw_vps_tok,
    )

    # Raw SQLite bytes must store enc:v1:... ciphertext, NEVER plaintext!
    with db_connection() as conn:
        db_api_key = conn.execute("SELECT api_key FROM inference_backends WHERE id = ?", (be["id"],)).fetchone()[0]
        db_vps_tok = conn.execute("SELECT auth_token FROM vps_nodes WHERE id = ?", (vps_id,)).fetchone()[0]

    assert db_api_key.startswith(ENC_PREFIX)
    assert raw_api_key not in db_api_key
    assert db_vps_tok.startswith(ENC_PREFIX)
    assert raw_vps_tok not in db_vps_tok

    # Service getters decrypt transparently for authorized runtime callers
    loaded_be = next(b for b in inf_svc.get_all_backends() if b["id"] == be["id"])
    assert loaded_be["api_key"] == raw_api_key
    loaded_vps = vps_svc.get_vps_node_by_id(vps_id)
    assert loaded_vps is not None and loaded_vps["auth_token"] == raw_vps_tok

    # Create a backup archive and verify the archived SQLite file contains zero plaintext tokens
    out_dir = tmp_path / "backups_out"
    res = backup_svc.create_backup(output_dir=out_dir, data_dir=isolated_wave3_env, operator_id="admin")
    arc_path = Path(res["archive_path"])
    assert arc_path.is_file()

    extract_db = tmp_path / "extracted_qwen.db"
    with tarfile.open(arc_path, "r:gz") as tar:
        member = tar.extractfile("database/qwen_collective.db")
        assert member is not None
        extract_db.write_bytes(member.read())

    raw_db_bytes = extract_db.read_bytes()
    assert raw_api_key.encode("utf-8") not in raw_db_bytes
    assert raw_vps_tok.encode("utf-8") not in raw_db_bytes
    assert encrypt_secret_at_rest("roundtrip") != "roundtrip"
    assert decrypt_secret_at_rest(encrypt_secret_at_rest("roundtrip")) == "roundtrip"


def test_rt_f1_stage1_server_fails_closed_without_secret_and_signs_egress(monkeypatch: pytest.MonkeyPatch) -> None:
    """Stage1SocketServer must fail closed without explicit secret_key / QC_PIPELINE_STAGE_SECRET, validate float16 overflow, and HMAC-sign egress."""
    monkeypatch.delenv("QC_PIPELINE_STAGE_SECRET", raising=False)
    with pytest.raises(ValueError, match="requires an explicit secret_key"):
        Stage1SocketServer(host="127.0.0.1", port=0)

    test_key = b"wave3_pipeline_hmac_secret_key_32b!"
    proto = ActivationProtocol(test_key)
    with pytest.raises(ValueError, match="exceeds IEEE-754 float16 finite range"):
        proto.encode_frame("sess-ovf", 0, 0, [70000.0, 1.0], tensor_dtype="float16")

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe_sock:
        probe_sock.bind(("127.0.0.1", 0))
        port = probe_sock.getsockname()[1]

    srv = Stage1SocketServer(host="127.0.0.1", port=port, secret_key=test_key, hidden_dim=8)
    srv.start(background=True)
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=3.0) as client_sock:
            frame = proto.encode_frame("sess-signed", 0, 0, [0.25] * 8, tensor_dtype="float16")
            send_framed_bytes(client_sock, frame)
            raw_resp = recv_framed_bytes(client_sock)
            assert raw_resp is not None
            resp = json.loads(raw_resp.decode("utf-8"))

        assert resp["status"] == "ok"
        sig = resp.pop("hmac_signature", None)
        assert sig is not None
        expected_sig = hmac.new(
            test_key,
            json.dumps(resp, sort_keys=True, separators=(",", ":")).encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        assert hmac.compare_digest(sig, expected_sig)
    finally:
        srv.stop()


def test_rt_f1_vps_research_runtime_manifest_sha256_parity() -> None:
    """vps_agent/research_runtime/runtime-manifest.json digests must match both app/services/research/*.py and packaged files."""
    repo_root = Path(__file__).resolve().parent.parent
    manifest_path = repo_root / "vps_agent" / "research_runtime" / "runtime-manifest.json"
    entries = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert len(entries) == 4

    for item in entries:
        mod = item["module"]
        src_bytes = (repo_root / "app" / "services" / "research" / f"{mod}.py").read_bytes()
        pkg_bytes = (repo_root / "vps_agent" / "research_runtime" / f"{mod}.py").read_bytes()
        assert hashlib.sha256(src_bytes).hexdigest() == item["source_sha256"], f"Stale source_sha256 for {mod}"
        assert hashlib.sha256(pkg_bytes).hexdigest() == item["packaged_sha256"], f"Stale packaged_sha256 for {mod}"
