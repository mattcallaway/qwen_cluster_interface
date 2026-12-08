"""Regression test suite for CIS Wave 2 (P1) Repairs (CIS-RT-A6, B3, B4, B5, C1, C3, C4, D2, D3, G1)."""
from __future__ import annotations

import hashlib
import io
import json
import struct
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import pytest


# ===========================================================================
# 1. SUB-BATCH 2A — CIS-RT-A6, CIS-RT-B3, CIS-RT-B5
# ===========================================================================

def test_cis_aud_0007_0009_0012_outbound_ssrf_studio_inference_and_research_port_pinning(monkeypatch):
    from app.config import settings
    from app.database import get_db_connection
    from app.services import inference as inf_svc
    from app.services.orchestration import protected_repo_verifier as prv
    from app.services.orchestration import software_studio as studio_svc
    from app.services.research.policy import ResearchSecurityPolicy
    from app.services.research.retrieval import DestinationBlockedError, PinningSyncBackend

    # 1. CIS-AUD-0007: Studio sandbox_host rejects loopback, metadata, and unregistered external IPs
    for bad_host in ("127.0.0.1", "169.254.169.254", "198.51.100.77", "user@100.101.187.115"):
        with pytest.raises(studio_svc.SoftwareStudioError):
            studio_svc.validate_allowed_sandbox_host(bad_host)

    with pytest.raises(PermissionError):
        prv.make_laptop_ssh_verifier_transport(host="127.0.0.1")
    with pytest.raises(PermissionError):
        prv.make_laptop_ssh_verifier_transport(host="169.254.169.254")

    # Master secret_key refused if mistakenly passed as remote verifier grant key
    from datetime import timedelta
    transport = prv.make_laptop_ssh_verifier_transport(host=studio_svc.DEFAULT_QWEN_LAPTOP_HOST)
    dummy_sha = hashlib.sha256(b"{}").hexdigest()
    dummy_grant = {
        "schema": "qc.protected_verifier_grant.v1",
        "nonce": "0123456789abcdef0123456789abcdef",
        "expires_at": (datetime.now(timezone.utc) + timedelta(seconds=120)).isoformat(),
        "binding": {
            "review_id": dummy_sha,
            "project_id": "p1",
            "run_id": "r1",
            "native_execution_id": "e1",
            "native_lease_id": "l1",
            "native_idempotency_key": "i1",
            "proposal": {"artifact_id": "a1", "version": 1, "sha256": dummy_sha},
            "approved_tests": {"artifact_id": "a2", "version": 1, "sha256": dummy_sha},
            "plan_revision_id": "rev1",
            "plan_sha256": dummy_sha,
            "contract_sha256": dummy_sha,
            "image_sha256": prv.PINNED_LINUX_ROOT_IMAGE_SHA256,
            "requirement_ids": ["req1"],
        },
        "source_json": "{}",
        "tests_json": "{}",
        "seconds": 5,
    }
    with pytest.raises(PermissionError, match="master secret_key"):
        transport(dummy_grant, settings.secret_key.encode("utf-8"))

    # 2. CIS-AUD-0009: register_inference_backend rejects metadata / forbidden localhost port BEFORE DB insert
    conn = get_db_connection()
    try:
        before_cnt = conn.execute("SELECT COUNT(*) FROM inference_backends").fetchone()[0]
    finally:
        conn.close()

    for bad_url in ("http://169.254.169.254/latest/meta-data/", "http://127.0.0.1:22", "ftp://127.0.0.1:11434"):
        with pytest.raises(ValueError):
            inf_svc.register_inference_backend(name="BadSSRF", backend_type="ollama", endpoint_url=bad_url)

    conn = get_db_connection()
    try:
        after_cnt = conn.execute("SELECT COUNT(*) FROM inference_backends").fetchone()[0]
    finally:
        conn.close()
    assert after_cnt == before_cnt

    # 3. CIS-AUD-0012: PinningSyncBackend blocks non-web ports (e.g. Redis 6379, SSH 22, Ollama 11434)
    backend = PinningSyncBackend(policy=ResearchSecurityPolicy())
    for blocked_port in (22, 6379, 8091, 11434):
        with pytest.raises(DestinationBlockedError, match="port"):
            backend.connect_tcp("93.184.216.34", blocked_port, timeout=1.0)


def test_cis_aud_0036_rtf_surrogate_emoji_streaming_zip_bomb_and_epistemic_delete_cleanup():
    from app.config import settings
    from app.database import get_db_connection
    from app.services import projects as proj_svc
    from app.services.orchestration import file_ingestion as fi

    proj = proj_svc.create_project(name="CIS-0036 Ingestion Proj", owner="admin")

    # 1. RTF with UTF-16 surrogate pair emoji (🚀 = \u-10179?\u-8576?) + lone surrogate does not raise UnicodeEncodeError
    rtf_bytes = (
        b"{\\rtf1\\ansi\\uc1 Launch Ready \\u-10179?\\u-8576? and trailing lone \\u-10240? end.\\par}"
    )
    ing = fi.ingest_uploaded_file(
        "launch_notes.rtf",
        rtf_bytes,
        mime_type="application/rtf",
        project_id=proj["id"],
        actor="admin",
    )
    assert ing["detected_format"] == "rtf"
    assert "\U0001f680" in ing["summary_preview"]

    cas_abs = (Path(settings.data_dir) / ing["storage_rel_path"]).resolve()
    assert cas_abs.is_file()

    # Verify epistemic item was bound, then superseded + CAS unlinked upon delete_ingested_file
    conn = get_db_connection()
    try:
        ep_before = conn.execute(
            "SELECT id, verification_status FROM project_epistemic_items WHERE project_id = ? AND source_refs_json LIKE ?",
            (proj["id"], f"%ingested_file:{ing['id']}%"),
        ).fetchall()
    finally:
        conn.close()
    assert len(ep_before) >= 1

    del_res = fi.delete_ingested_file(ing["id"])
    assert del_res["deleted"] is True
    assert del_res["cas_unlinked"] is True
    assert not cas_abs.exists()

    conn = get_db_connection()
    try:
        ep_after = conn.execute(
            "SELECT verification_status, stale_reason FROM project_epistemic_items WHERE project_id = ? AND source_refs_json LIKE ?",
            (proj["id"], f"%ingested_file:{ing['id']}%"),
        ).fetchall()
    finally:
        conn.close()
    assert all(r["verification_status"] == "superseded" and r["stale_reason"] == "ingested_file_deleted" for r in ep_after)

    # 2. Streaming byte-limit & spoofed-header ZIP bomb rejected by _BoundedZipArchive.read()
    small_buf = io.BytesIO()
    with zipfile.ZipFile(small_buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("content.xml", "<p>" + ("B" * 120_000) + "</p>")
    bounded = fi._open_verified_zip(small_buf.getvalue(), label=".odt")
    try:
        with pytest.raises(fi.FileIngestionError, match="streamed >"):
            bounded.read("content.xml", max_entry_bytes=4096)
    finally:
        bounded.close()

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("content.xml", "<p>" + ("A" * 620_000) + "</p>")
    raw_zip = buf.getvalue()
    cd_idx = raw_zip.rfind(b"PK\x01\x02")
    lf_idx = raw_zip.find(b"PK\x03\x04")
    assert cd_idx >= 0 and lf_idx >= 0
    patched = bytearray(raw_zip)
    struct.pack_into("<I", patched, lf_idx + 22, 128)
    struct.pack_into("<I", patched, cd_idx + 24, 128)

    with pytest.raises(fi.FileIngestionError, match="Archive rejected"):
        fi.parse_file_bytes("spoofed.odt", bytes(patched))


def test_cis_aud_0025_0026_paged_kv_disk_eviction_radix_sync_and_pipeline_topology_sql(tmp_path):
    from app.database import get_db_connection
    from app.services.inference import generate_distributed_launch_command
    from app.services.paged_kv.hasher import PrefixRadixTree
    from app.services.paged_kv.manager import PagedKVManager
    from app.services.pipeline_parallel.topology import get_active_pipeline_topologies

    # 1. CIS-AUD-0025: Disk quota eviction synchronizes PrefixRadixTree without crashing subsequent prefix matches
    mgr = PagedKVManager(
        storage_dir=tmp_path / "kv_store",
        max_ram_blocks=1,
        max_disk_bytes=700,  # Tight disk quota forcing disk page eviction after ~2 pages
        block_size=4,
        compress=False,
        auth_key=b"K" * 32,
    )
    seq1 = list(range(1, 9))   # 2 blocks: [1..4], [5..8]
    seq2 = list(range(20, 28)) # 2 blocks: [20..23], [24..27] -> evicts seq1's disk pages!

    mgr.ingest_prompt("s1", seq1, model_name="qwen2.5:1.5b")
    mgr.release_sequence("s1")

    mgr.ingest_prompt("s2", seq2, model_name="qwen2.5:1.5b")
    mgr.release_sequence("s2")
    assert mgr.store.disk_evictions >= 1

    # Re-ingesting seq1 prefix MUST NOT raise ValueError("Missing stored page for matched radix block ...")
    rep = mgr.ingest_prompt("s1_retry", seq1 + [9, 10, 11, 12], model_name="qwen2.5:1.5b")
    assert rep["total_tokens"] == 12
    mgr.release_sequence("s1_retry")

    # Shared ancestor with terminal payload preserved when longer child branch is removed
    tree = PrefixRadixTree()
    b_short = tree.insert([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16], payload={"seq": "short"}, namespace="qwen2.5:1.5b")
    b_long = tree.insert(list(range(1, 33)), payload={"seq": "long"}, namespace="qwen2.5:1.5b")
    assert tree.remove_branch([b.block_hash for b in b_long]) is True
    matched, m_toks, _ = tree.match_prefix(list(range(1, 17)), namespace="qwen2.5:1.5b")
    assert len(matched) == 1 and m_toks == 16 and matched[0].block_hash == b_short[0].block_hash

    # 2. CIS-AUD-0026: pipeline_cluster_stages queries M19 stage_id schema and returns live DB rows
    now = datetime.now(timezone.utc).isoformat()
    conn = get_db_connection()
    try:
        conn.execute(
            """INSERT OR REPLACE INTO machines (
                id, display_name, hostname, ip_address, connection_type, role, connection_status, is_enabled, created_at, updated_at
            ) VALUES ('pipe-node-a', 'Pipe A', 'pipe-a', '10.0.0.11', 'ssh', 'distributed_worker', 'online', 1, ?, ?),
                     ('pipe-node-b', 'Pipe B', 'pipe-b', '10.0.0.12', 'ssh', 'distributed_worker', 'online', 1, ?, ?)""",
            (now, now, now, now),
        )
        conn.execute("DELETE FROM pipeline_cluster_stages WHERE pipeline_name = 'wave2-test-pipe'")
        conn.execute(
            """INSERT INTO pipeline_cluster_stages (
                stage_id, pipeline_name, stage_index, node_id, model_name,
                layer_start, layer_end, is_active, endpoint_url, created_at, updated_at
            ) VALUES
                ('stg-w2-0', 'wave2-test-pipe', 0, 'pipe-node-a', 'Qwen/Qwen2.5-14B', 0, 20, 1, 'http://10.0.0.11:8080', ?, ?),
                ('stg-w2-1', 'wave2-test-pipe', 1, 'pipe-node-b', 'Qwen/Qwen2.5-14B', 20, 40, 1, 'http://10.0.0.12:8080', ?, ?)""",
            (now, now, now, now),
        )
        conn.commit()
    finally:
        conn.close()

    topos = get_active_pipeline_topologies()
    w2_topo = next((t for t in topos if t["pipeline_name"] == "wave2-test-pipe"), None)
    assert w2_topo is not None
    assert w2_topo["total_stages"] == 2
    assert w2_topo["total_layers"] == 40
    assert w2_topo["stages"][0]["is_first_stage"] is True
    assert w2_topo["stages"][1]["is_last_stage"] is True

    launch_cmd = generate_distributed_launch_command({"backend_type": "pipeline_parallel", "rpc_endpoints": ["10.0.0.12:8990"]})
    assert "stage1_worker.py" not in launch_cmd
    assert "app.services.pipeline_parallel.stage1_server" in launch_cmd
