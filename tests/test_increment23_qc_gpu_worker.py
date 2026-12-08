"""Increment 23 / Phase 4 — First-Party GPU Inference Daemon (`qc_gpu_worker`) Regression & Live CUDA Suite.

Covers:
  1. Adaptive 4 GB GTX 1650 SUPER VRAM layer budgeting (`-ngl 99` full offload vs WDDM/Plex proportional offload vs CPU fallback).
  2. 16-token `RadixSlotRouter` (`AUD-09`): GGUF SHA-256 disk binding via `IdentityIssuanceAuthority`, multi-step CUDA slot affinity, and cross-tenant KV reuse denial (`cache_prompt=False`, `erase_slot_before_use=True`).
  3. JSON-Schema constrained decoding normalizer & post-decode validator (`WORK_DAG_JSON_SCHEMA`, `STUDIO_MULTIFILE_JSON_SCHEMA`).
  4. Fast mock-transport `<50 ms` cancellation & `/api/generation-status` (`AUD-11a`) + `/api/v1/inference/gpu-worker/*` routes.
  5. LIVE NVIDIA GeForce GTX 1650 SUPER (`CUDA0`) verification with `llama-server.exe` + `qwen2.5:1.5b`:
     - Real CUDA `timings.cache_n` 16-token prefix KV reuse across multi-step prompts
     - Real C++ token-level `STUDIO_MULTIFILE_JSON_SCHEMA` constrained JSON generation
     - Real `<50 ms` hardware token-loop cancellation mid-generation on CUDA0
"""
from __future__ import annotations

import asyncio
import json
import socket
import threading
import time
from pathlib import Path
from typing import Any, Dict

import httpx
import pytest
from fastapi.testclient import TestClient

from app.auth import create_session_token
from app.config import settings
from app.database import init_db
from app.main import app as controller_app
from qc_gpu_worker.daemon import LlamaCppEngineSupervisor, create_gpu_worker_app
from qc_gpu_worker.radix_slot_router import RadixSlotRouter
from qc_gpu_worker.schema_constraints import (
    STUDIO_MULTIFILE_JSON_SCHEMA,
    WORK_DAG_JSON_SCHEMA,
    extract_json_schema_from_request,
    parse_and_verify_constrained_json,
)
from qc_gpu_worker.vram_planner import (
    LocalGGUFModel,
    discover_local_gguf_models,
    plan_gtx_vram_allocation,
    resolve_llama_server_binary,
)


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


# ---------------------------------------------------------------------------
# 1. Adaptive 4 GB GTX 1650 SUPER VRAM Layer Budgeting
# ---------------------------------------------------------------------------

def test_adaptive_gtx_1650_super_vram_layer_budgeting():
    # Case A: 3,200 MiB free on 4 GB GTX 1650 SUPER -> full GPU offload (-ngl 99) for qwen2.5:1.5b (940 MB)
    full_plan = plan_gtx_vram_allocation(
        model_tag="qwen2.5:1.5b",
        model_size_mb=940.4,
        vram_probe={
            "available": True,
            "gpu_name": "NVIDIA GeForce GTX 1650 SUPER",
            "driver_version": "560.94",
            "total_vram_mb": 4096,
            "free_vram_mb": 3200,
            "used_vram_mb": 896,
        },
        parallel_slots=4,
        per_slot_ctx=2048,
    )
    assert full_plan.full_gpu_offload is True
    assert full_plan.n_gpu_layers == 99
    assert full_plan.kv_cache_type == "q8_0"

    # Case B: Plex Transcoder + Chrome active (only 1,400 MiB free) + qwen2.5:3b (1,840 MB) -> safe partial layer offload, zero OOM!
    hybrid_plan = plan_gtx_vram_allocation(
        model_tag="qwen2.5:3b",
        model_size_mb=1840.5,
        vram_probe={
            "available": True,
            "gpu_name": "NVIDIA GeForce GTX 1650 SUPER",
            "driver_version": "560.94",
            "total_vram_mb": 4096,
            "free_vram_mb": 1400,
            "used_vram_mb": 2696,
        },
        parallel_slots=4,
        per_slot_ctx=2048,
    )
    assert hybrid_plan.full_gpu_offload is False
    assert 1 <= hybrid_plan.n_gpu_layers < hybrid_plan.total_model_layers

    # Case C: Exhausted VRAM (250 MiB free) -> safe 0 GPU layers instead of crashing CUDA
    cpu_plan = plan_gtx_vram_allocation(
        model_tag="qwen2.5:3b",
        model_size_mb=1840.5,
        vram_probe={"available": True, "total_vram_mb": 4096, "free_vram_mb": 250, "used_vram_mb": 3846},
    )
    assert cpu_plan.n_gpu_layers == 0


# ---------------------------------------------------------------------------
# 2. 16-Token Radix Paged-KV Hardware Slot Router & Cross-Tenant Isolation
# ---------------------------------------------------------------------------

def test_radix_slot_router_authority_binding_prefix_affinity_and_tenant_isolation(tmp_path: Path):
    fake_gguf = tmp_path / "sha256-fakegguf.bin"
    fake_gguf.write_bytes(b"GGUF" + b"\x03\x00\x00\x00" + (b"Qwen2.5-1.5B-Test-Weights" * 2048))

    router = RadixSlotRouter(
        runtime_dir=tmp_path / "gpu_rt",
        gguf_path=fake_gguf,
        model_tag="qwen2.5:1.5b",
        model_instance_id="llama-cuda-test-01",
        parallel_slots=4,
        block_size=16,
    )

    shared_prefix = list(range(100, 148))  # 48 tokens == 3 exact 16-token blocks
    step1_tokens = shared_prefix + [501, 502, 503, 504]
    alloc1 = router.allocate_slot_for_prompt(request_id="req1", tokens=step1_tokens, tenant_id="tenant_local")
    assert alloc1["verified_reuse_authorized"] is True
    assert alloc1["cache_prompt"] is True
    router.commit_completed_generation(
        sequence_id=alloc1["sequence_id"],
        slot_id=alloc1["slot_id"],
        full_tokens=step1_tokens + [601, 602],
        tenant_id="tenant_local",
        hardware_cached_tokens=0,
        hardware_prompt_eval_tokens=len(step1_tokens),
    )

    # Step 2 shares the 48-token prefix -> MUST pin to the exact same CUDA slot_id and match 48 Radix tokens (3 blocks)!
    step2_tokens = shared_prefix + [701, 702, 703]
    alloc2 = router.allocate_slot_for_prompt(request_id="req2", tokens=step2_tokens, tenant_id="tenant_local")
    assert alloc2["verified_reuse_authorized"] is True
    assert alloc2["slot_id"] == alloc1["slot_id"]
    assert alloc2["slot_prefix_matched_tokens"] == 48
    assert alloc2["radix_report"]["matched_tokens"] == 48
    assert alloc2["radix_report"]["reused_blocks_count"] == 3
    router.commit_completed_generation(
        sequence_id=alloc2["sequence_id"],
        slot_id=alloc2["slot_id"],
        full_tokens=step2_tokens + [801],
        tenant_id="tenant_local",
        hardware_cached_tokens=48,
        hardware_prompt_eval_tokens=3,
    )

    # Cross-tenant request with identical prefix MUST be cryptographically denied reuse & force slot erase!
    untrusted_alloc = router.allocate_slot_for_prompt(
        request_id="req_cross_tenant",
        tokens=step2_tokens,
        tenant_id="tenant_external_untrusted",
    )
    assert untrusted_alloc["verified_reuse_authorized"] is False
    assert untrusted_alloc["cache_prompt"] is False
    assert untrusted_alloc["erase_slot_before_use"] is True
    router.release_aborted_generation(untrusted_alloc["sequence_id"])

    st = router.get_status_metrics()
    assert st["hardware_cuda_kv"]["hardware_kv_cached_tokens"] == 48
    assert st["hardware_cuda_kv"]["cross_tenant_denials"] == 1


# ---------------------------------------------------------------------------
# 3. JSON-Schema Constrained Decoding Validator & Controller API Integration
# ---------------------------------------------------------------------------

def test_json_schema_validator_and_controller_gpu_routes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    # Valid multi-file studio bundle passes schema
    good_bundle = '{"files": [{"path": "pkg/mod.py", "content": "x = 1\\n"}]}'
    parsed, errs = parse_and_verify_constrained_json(good_bundle, STUDIO_MULTIFILE_JSON_SCHEMA)
    assert not errs
    assert parsed["files"][0]["path"] == "pkg/mod.py"

    # Extra disallowed property or wrong type is rejected
    bad_bundle = '{"files": [{"path": "pkg/mod.py", "content": 123, "unexpected": true}]}'
    _, bad_errs = parse_and_verify_constrained_json(bad_bundle, STUDIO_MULTIFILE_JSON_SCHEMA)
    assert len(bad_errs) >= 2

    # Valid Work DAG passes WORK_DAG_JSON_SCHEMA
    good_dag = '{"goal": "Test", "nodes": [{"task_key": "step_a", "block_id": "workspace_inspect", "depends_on": [], "inputs": {}}]}'
    _, dag_errs = parse_and_verify_constrained_json(good_dag, WORK_DAG_JSON_SCHEMA)
    assert not dag_errs

    assert extract_json_schema_from_request(
        {"response_format": {"type": "json_schema", "json_schema": {"name": "bundle", "schema": STUDIO_MULTIFILE_JSON_SCHEMA}}}
    ) == STUDIO_MULTIFILE_JSON_SCHEMA

    # Controller `/api/v1/inference/gpu-worker/status` & `/inference` UI card check
    data_dir = tmp_path / "ctrl_data"
    data_dir.mkdir()
    monkeypatch.setattr(settings, "data_dir", data_dir)
    init_db()
    tok = create_session_token("admin")
    client = TestClient(controller_app)
    r_st = client.get("/api/v1/inference/gpu-worker/status", headers={"Authorization": f"Bearer {tok}"})
    assert r_st.status_code == 200
    assert "online" in r_st.json()

    client.cookies.set("qc_session", tok)
    inf_html = client.get("/inference").text
    assert "First-Party Local GPU Accelerator" in inf_html


# ---------------------------------------------------------------------------
# 4. Mock Streaming Engine `<50 ms` Cancellation & `/api/generation-status`
# ---------------------------------------------------------------------------

def test_mock_engine_sub50ms_cancellation_and_generation_status(tmp_path: Path):
    fake_gguf = tmp_path / "mock.gguf"
    fake_gguf.write_bytes(b"GGUF" + (b"W" * 8192))
    mock_model = LocalGGUFModel(tag="qwen2.5:1.5b", blob_path=fake_gguf, sha256_digest="a" * 64, size_bytes=8196)

    first_token_seen = threading.Event()

    class DrippingMockTransport(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
            if request.url.path == "/tokenize":
                body = json.loads(request.content.decode("utf-8"))
                toks = [int(b) for b in body["content"].encode("utf-8")]
                return httpx.Response(200, json={"tokens": toks})

            async def token_stream():
                for i in range(200):
                    yield f'data: {{"content": "tok{i} ", "stop": false}}\n\n'.encode("utf-8")
                    if i == 2:
                        first_token_seen.set()
                    await asyncio.sleep(0.015)
                yield b'data: {"content": "", "stop": true, "timings": {"cache_n": 0, "prompt_n": 16}}\n\n'

            return httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=httpx.AsyncByteStream())

    # Use direct async byte stream subclass for httpx
    class SlowSSEStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            for i in range(200):
                yield f'data: {{"content": "tok{i} ", "stop": false}}\n\n'.encode("utf-8")
                if i == 2:
                    first_token_seen.set()
                await asyncio.sleep(0.015)

    class SlowMockTransport(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
            if request.url.path == "/tokenize":
                body = json.loads(request.content.decode("utf-8"))
                return httpx.Response(200, json={"tokens": list(range(32))})
            return httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=SlowSSEStream())

    sup = LlamaCppEngineSupervisor(
        runtime_dir=tmp_path / "mock_sup",
        upstream_transport=SlowMockTransport(),
        skip_subprocess_for_mock=True,
        mock_gguf_model=mock_model,
    )
    sup.start_or_switch_model("qwen2.5:1.5b")

    async def _run_and_cancel():
        gen_task = asyncio.create_task(
            sup.execute_completion(
                messages=[{"role": "user", "content": "Write a very long story"}],
                request_id="cancel-test-01",
                max_tokens=200,
            )
        )
        while not first_token_seen.is_set():
            await asyncio.sleep(0.005)
        cancel_res = await asyncio.to_thread(sup.cancel_request, "cancel-test-01")
        gen_res = await gen_task
        return cancel_res, gen_res

    c_res, g_res = asyncio.run(_run_and_cancel())
    assert c_res["cancelled"] is True
    assert c_res["cancel_latency_ms"] < 50.0
    assert g_res["cancelled"] is True
    st = sup.get_generation_status("cancel-test-01")
    assert st["generation_stopped"] is True
    assert st["tokens_emitted"] < 25


# ---------------------------------------------------------------------------
# 5. LIVE Hardware Verification on NVIDIA GeForce GTX 1650 SUPER (`CUDA0`)
# ---------------------------------------------------------------------------

def test_live_gtx_1650_super_radix_kv_reuse_schema_decoding_and_sub50ms_cancel(tmp_path: Path):
    bin_path = resolve_llama_server_binary()
    models = discover_local_gguf_models()
    if bin_path is None or "qwen2.5:1.5b" not in models:
        pytest.skip("Local llama-server CUDA binary or qwen2.5:1.5b GGUF blob not present.")

    engine_port = _find_free_port()
    sup = LlamaCppEngineSupervisor(
        runtime_dir=tmp_path / "live_cuda_rt",
        engine_port=engine_port,
        preferred_model="qwen2.5:1.5b",
        parallel_slots=4,
        per_slot_ctx=2048,
    )
    try:
        status = sup.start_or_switch_model("qwen2.5:1.5b")
        assert status["ready"] is True
        assert status["vram_plan"]["n_gpu_layers"] > 0

        # --- A. Real 16-Token Radix CUDA KV-Cache Sharing (`AUD-09`) ---
        shared_spec_context = (
            "You are Qwen Collective's Architecture Reviewer.\n"
            + ("Reference Specification Clause: All multi-stage DAG edges must enforce deterministic port type-safety, "
               "scoped workspace containment, pre-mutation SHA-256 rollback snapshots, and bounded circuit breakers.\n" * 10)
        )
        res_step1 = asyncio.run(
            sup.execute_completion(
                messages=[
                    {"role": "system", "content": shared_spec_context},
                    {"role": "user", "content": "In 1 short sentence, name two safety guarantees in the specification."},
                ],
                temperature=0.1,
                max_tokens=48,
            )
        )
        assert not res_step1["cancelled"]
        assert len(res_step1["content"].strip()) > 10

        res_step2 = asyncio.run(
            sup.execute_completion(
                messages=[
                    {"role": "system", "content": shared_spec_context},
                    {"role": "user", "content": "In 1 short sentence, what prevents cyclic execution graphs?"},
                ],
                temperature=0.1,
                max_tokens=48,
            )
        )
        m1 = res_step1["qc_gpu_metrics"]
        m2 = res_step2["qc_gpu_metrics"]
        assert m2["slot_id"] == m1["slot_id"]
        assert m2["verified_reuse_authorized"] is True
        assert m2["radix_matched_tokens"] >= 160
        assert m2["hardware_kv_cached_tokens"] >= 160, f"Expected CUDA cache_n >= 160, got {m2}"

        # --- B. Real C++ Token-Level JSON-Schema Constrained Decoding ---
        res_schema = asyncio.run(
            sup.execute_completion(
                messages=[
                    {"role": "system", "content": "Emit a minimal Python package JSON bundle."},
                    {
                        "role": "user",
                        "content": "Create a 1-file Python module `math_pkg/add.py` defining `def add(a, b): return a + b`.",
                    },
                ],
                temperature=0.0,
                max_tokens=220,
                json_schema=STUDIO_MULTIFILE_JSON_SCHEMA,
            )
        )
        assert res_schema["schema_verified"] is True
        parsed_bundle, schema_errs = parse_and_verify_constrained_json(res_schema["content"], STUDIO_MULTIFILE_JSON_SCHEMA)
        assert not schema_errs
        assert parsed_bundle["files"][0]["path"]

        # --- C. Real `<50 ms` Hardware Token-Loop Cancellation on GTX 1650 SUPER (`AUD-11a`) ---
        async def _live_cuda_cancel():
            req_id = "live-cuda-cancel-01"
            gen_task = asyncio.create_task(
                sup.execute_completion(
                    messages=[
                        {"role": "user", "content": "Write a detailed 600-word essay on distributed operating systems and virtual memory."}
                    ],
                    request_id=req_id,
                    temperature=0.2,
                    max_tokens=400,
                )
            )
            # Wait until at least 3 tokens have actually been decoded on CUDA0
            deadline = time.monotonic() + 10.0
            while time.monotonic() < deadline:
                gs = sup.get_generation_status(req_id)
                if gs.get("tokens_emitted", 0) >= 3:
                    break
                await asyncio.sleep(0.01)
            c_out = await asyncio.to_thread(sup.cancel_request, req_id)
            g_out = await gen_task
            return c_out, g_out

        live_c, live_g = asyncio.run(_live_cuda_cancel())
        assert live_c["cancelled"] is True
        assert live_c["cancel_latency_ms"] < 50.0, f"Hardware cancel exceeded 50ms: {live_c}"
        assert live_g["cancelled"] is True
        assert live_g["tokens_emitted"] < 90
    finally:
        sup.stop()
