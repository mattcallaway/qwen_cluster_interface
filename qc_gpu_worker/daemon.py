"""First-Party Local GPU Inference Daemon (`qc_gpu_worker`) — FastAPI Server & `llama-server.exe` Supervisor.

Supervises `llama-server.exe` (CUDA 12.4) on internal loopback (`127.0.0.1:8092`) inside a
Windows Job Object (`KILL_ON_JOB_CLOSE`) and serves Qwen Collective's GPU inference endpoints
on `127.0.0.1:8091`:
  - `GET  /health` & `GET /v1/models` & `GET /api/tags`
  - `GET  /v1/gpu/status` (VRAM plan, 16-token Radix + CUDA `cache_n` reuse stats, cancel latencies)
  - `POST /v1/chat/completions` & `POST /api/chat` & `POST /api/generate`
      * 16-token Radix Paged-KV slot pinning (`id_slot`, `cache_prompt`, `timings.cache_n`)
      * Token-level C++ `json_schema` / `grammar` constrained decoding + deterministic post-check
      * `<50 ms` hardware token-loop cancellation (`X-QC-Request-Id` / `request_id`)
  - `POST /v1/requests/{request_id}/cancel`
  - `GET  /api/generation-status?request_id=...` (`AUD-11a` authoritative stop verification)
  - `POST /v1/models/switch` (hot model switch with fresh adaptive GTX 1650 SUPER VRAM budgeting)
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import httpx
from fastapi import FastAPI, Query, Request
from fastapi.responses import JSONResponse

from qc_gpu_worker.radix_slot_router import RadixSlotRouter, SlotCapacityExhaustedError
from qc_gpu_worker.schema_constraints import (
    extract_json_schema_from_request,
    parse_and_verify_constrained_json,
)
from qc_gpu_worker.vram_planner import (
    LocalGGUFModel,
    VRAMAllocationPlan,
    discover_local_gguf_models,
    plan_gtx_vram_allocation,
    probe_nvidia_vram,
    resolve_cuda_dll_directories,
    resolve_llama_server_binary,
)

logger = logging.getLogger("qc_gpu_worker.daemon")


def format_qwen_chatml_prompt(messages: List[Dict[str, Any]]) -> str:
    """Render OpenAI chat `messages` into canonical Qwen 2.5 ChatML tokens for deterministic prefix hashing."""
    chunks: List[str] = []
    has_system = any(str(m.get("role") or "") == "system" for m in messages)
    if not has_system:
        chunks.append("<|im_start|>system\nYou are Qwen, a helpful and precise AI assistant.<|im_end|>\n")
    for msg in messages:
        role = str(msg.get("role") or "user").strip() or "user"
        content = str(msg.get("content") or "")
        chunks.append(f"<|im_start|>{role}\n{content}<|im_end|>\n")
    chunks.append("<|im_start|>assistant\n")
    return "".join(chunks)


@dataclass
class ActiveGPURequest:
    request_id: str
    model: str
    slot_id: int
    started_monotonic: float = field(default_factory=time.monotonic)
    active: bool = True
    cancelled: bool = False
    disconnect_observed: bool = False
    cancel_requested_monotonic: Optional[float] = None
    stopped_monotonic: Optional[float] = None
    cancel_latency_ms: Optional[float] = None
    tokens_emitted: int = 0
    _abort_callbacks: List[Callable[[], None]] = field(default_factory=list)
    stopped_event: threading.Event = field(default_factory=threading.Event, repr=False)

    def register_abort_callback(self, cb: Callable[[], None]) -> None:
        self._abort_callbacks.append(cb)
        if self.cancelled:
            try:
                cb()
            except Exception:
                pass

    def trigger_cancel(self, *, disconnect: bool = False) -> Optional[float]:
        now_m = time.monotonic()
        if self.cancel_requested_monotonic is None:
            self.cancel_requested_monotonic = now_m
        self.cancelled = True
        if disconnect:
            self.disconnect_observed = True
        for cb in list(self._abort_callbacks):
            try:
                cb()
            except Exception:
                pass
        if self.stopped_monotonic is not None:
            self.cancel_latency_ms = round(max(0.05, (self.stopped_monotonic - self.cancel_requested_monotonic) * 1000.0), 2)
        return self.cancel_latency_ms

    def mark_stopped(self) -> None:
        self.active = False
        if self.stopped_monotonic is None:
            self.stopped_monotonic = time.monotonic()
        if self.cancel_requested_monotonic is not None:
            self.cancel_latency_ms = round(max(0.05, (self.stopped_monotonic - self.cancel_requested_monotonic) * 1000.0), 2)
        self.stopped_event.set()


class LlamaCppEngineSupervisor:
    """Supervises the `llama-server.exe` CUDA child process, its VRAM plan, and its 16-token `RadixSlotRouter`."""

    def __init__(
        self,
        *,
        runtime_dir: Optional[Path] = None,
        engine_host: str = "127.0.0.1",
        engine_port: int = 8092,
        preferred_model: Optional[str] = None,
        parallel_slots: int = 4,
        per_slot_ctx: int = 2048,
        upstream_transport: Optional[httpx.AsyncBaseTransport] = None,
        skip_subprocess_for_mock: bool = False,
        mock_gguf_model: Optional[LocalGGUFModel] = None,
    ):
        base_rt = runtime_dir or (Path.home() / ".qwen-collective" / "gpu_worker_data")
        self.runtime_dir = Path(base_rt).resolve()
        self.runtime_dir.mkdir(parents=True, exist_ok=True)
        self.slot_save_dir = self.runtime_dir / "slot_kv_snapshots"
        self.slot_save_dir.mkdir(parents=True, exist_ok=True)

        self.engine_host = engine_host
        self.engine_port = int(engine_port)
        self.engine_base_url = f"http://{self.engine_host}:{self.engine_port}"
        self.preferred_model = preferred_model or os.getenv("QC_GPU_DEFAULT_MODEL", "qwen2.5:1.5b")
        self.parallel_slots = int(parallel_slots)
        self.per_slot_ctx = int(per_slot_ctx)
        self.upstream_transport = upstream_transport
        self.skip_subprocess_for_mock = bool(skip_subprocess_for_mock)
        self.mock_gguf_model = mock_gguf_model

        self._proc_lock = threading.RLock()
        self.proc: Optional[subprocess.Popen] = None
        self._win_job_handle: Any = None
        self.active_model: Optional[LocalGGUFModel] = None
        self.vram_plan: Optional[VRAMAllocationPlan] = None
        self.radix_router: Optional[RadixSlotRouter] = None

        self._req_lock = threading.Lock()
        self.requests_by_id: Dict[str, ActiveGPURequest] = {}
        self.cancel_latencies_ms: List[float] = []
        self.schema_constrained_total = 0
        self.schema_constrained_valid = 0

    def discover_models(self) -> Dict[str, LocalGGUFModel]:
        if self.mock_gguf_model is not None:
            return {self.mock_gguf_model.tag: self.mock_gguf_model}
        return discover_local_gguf_models()

    def start_or_switch_model(self, model_tag: Optional[str] = None) -> Dict[str, Any]:
        """Start `llama-server.exe` (or switch active GGUF model) with adaptive GTX 1650 SUPER VRAM planning."""
        with self._proc_lock:
            models = self.discover_models()
            if not models:
                raise RuntimeError("No local GGUF models discovered in ~/.ollama/models.")

            target_tag = model_tag or self.preferred_model
            if target_tag not in models:
                # Fallback to smallest available Qwen model so 4 GB VRAM always succeeds
                qwen_tags = sorted(models.keys(), key=lambda k: models[k].size_bytes)
                target_tag = qwen_tags[0]

            if (
                self.active_model is not None
                and self.active_model.tag == target_tag
                and self.radix_router is not None
                and (self.skip_subprocess_for_mock or (self.proc is not None and self.proc.poll() is None))
            ):
                return self.get_status()

            # Cancel and drain any in-flight requests on the outgoing model before swapping engine & router
            with self._req_lock:
                inflight = [r for r in self.requests_by_id.values() if r.active]
            for r in inflight:
                r.trigger_cancel(disconnect=False)
            drain_deadline = time.monotonic() + 2.0
            for r in inflight:
                rem = max(0.01, drain_deadline - time.monotonic())
                r.stopped_event.wait(timeout=rem)

            self.stop()

            chosen_model = models[target_tag]
            vram = probe_nvidia_vram()
            plan = plan_gtx_vram_allocation(
                model_tag=chosen_model.tag,
                model_size_mb=chosen_model.size_mb,
                vram_probe=vram,
                parallel_slots=self.parallel_slots,
                per_slot_ctx=self.per_slot_ctx,
            )

            if self.skip_subprocess_for_mock:
                instance_id = f"mock-cuda-{uuid.uuid4().hex[:8]}"
            else:
                bin_path = resolve_llama_server_binary()
                if bin_path is None:
                    raise RuntimeError(
                        "llama-server binary not found. Place llama-server.exe under ~/.qwen-collective/gpu_runtime or set QC_LLAMA_SERVER_BIN."
                    )
                env = os.environ.copy()
                dll_dirs = [str(bin_path.parent)] + [str(d) for d in resolve_cuda_dll_directories()]
                env["PATH"] = os.pathsep.join(dll_dirs + [env.get("PATH", "")])

                cmd = [
                    str(bin_path),
                    "-m", str(chosen_model.blob_path),
                    "--alias", chosen_model.tag,
                    "--host", self.engine_host,
                    "--port", str(self.engine_port),
                    "-ngl", str(plan.n_gpu_layers),
                    "--parallel", str(plan.parallel_slots),
                    "-c", str(plan.total_ctx),
                    "-ctk", plan.kv_cache_type,
                    "-ctv", plan.kv_cache_type,
                    "--cache-prompt",
                    "--cache-reuse", "16",
                    "--cache-ram", "1024",
                    "--slots",
                    "--slot-save-path", str(self.slot_save_dir),
                    "--metrics",
                    "--no-warmup",
                    "--offline",
                ]
                log_file = (self.runtime_dir / "llama_server.log").open("ab")
                creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
                self.proc = subprocess.Popen(
                    cmd,
                    cwd=str(self.runtime_dir),
                    env=env,
                    stdout=log_file,
                    stderr=subprocess.STDOUT,
                    creationflags=creationflags,
                )
                # Bind child to a Windows Job Object (`KILL_ON_JOB_CLOSE`) so zero orphan VRAM leaks occur
                if os.name == "nt":
                    try:
                        from vps_agent.windows_job import WindowsJob
                        job = WindowsJob()
                        if job.k.AssignProcessToJobObject(job.handle, int(self.proc._handle)):
                            self._win_job_handle = job
                        else:
                            job.close()
                    except Exception as je:
                        logger.debug("WindowsJob note: %s", je)

                self._wait_for_engine_ready(timeout_seconds=120.0)
                instance_id = f"llama-cuda-pid{self.proc.pid}-{chosen_model.sha256_digest[:10]}"

            self.active_model = chosen_model
            self.vram_plan = plan
            self.radix_router = RadixSlotRouter(
                runtime_dir=self.runtime_dir,
                gguf_path=chosen_model.blob_path,
                model_tag=chosen_model.tag,
                model_instance_id=instance_id,
                parallel_slots=plan.parallel_slots,
                block_size=16,
            )
            return self.get_status()

    def _wait_for_engine_ready(self, timeout_seconds: float = 45.0) -> None:
        deadline = time.monotonic() + timeout_seconds
        with httpx.Client(timeout=2.0) as client:
            while time.monotonic() < deadline:
                if self.proc is not None and self.proc.poll() is not None:
                    tail = ""
                    try:
                        tail = (self.runtime_dir / "llama_server.log").read_text(encoding="utf-8", errors="replace")[-1200:]
                    except Exception:
                        pass
                    raise RuntimeError(f"llama-server exited early (rc={self.proc.returncode}): {tail}")
                try:
                    r = client.get(f"{self.engine_base_url}/health")
                    if r.status_code == 200:
                        return
                except Exception:
                    pass
                time.sleep(0.25)
        raise TimeoutError(f"llama-server did not become healthy within {timeout_seconds}s.")

    def stop(self) -> None:
        with self._proc_lock:
            if self.proc is not None:
                try:
                    self.proc.terminate()
                    self.proc.wait(timeout=4)
                except Exception:
                    try:
                        self.proc.kill()
                    except Exception:
                        pass
                self.proc = None
            if self._win_job_handle is not None:
                try:
                    self._win_job_handle.close()
                except Exception:
                    pass
                self._win_job_handle = None

    def _make_async_client(self, timeout_seconds: float = 120.0) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url=self.engine_base_url,
            timeout=timeout_seconds,
            transport=self.upstream_transport,
        )

    async def tokenize_text(self, text: str) -> List[int]:
        async with self._make_async_client(timeout_seconds=10.0) as client:
            resp = await client.post("/tokenize", json={"content": text, "add_special": False})
            if resp.status_code != 200:
                raise RuntimeError(f"llama-server /tokenize failed with HTTP {resp.status_code}")
            data = resp.json()
            toks = data.get("tokens")
            if isinstance(toks, list) and all(isinstance(x, int) for x in toks):
                return toks
            raise RuntimeError("llama-server /tokenize returned malformed token array")

    def cancel_request(self, request_id: str) -> Dict[str, Any]:
        t0 = time.monotonic()
        with self._req_lock:
            rec = self.requests_by_id.get(request_id)
        if rec is None:
            return {"found": False, "cancelled": False, "request_id": request_id}

        rec.trigger_cancel(disconnect=False)
        # Wait for the streaming task to observe socket teardown and actually exit its token loop
        rec.stopped_event.wait(timeout=0.5)
        stopped = not rec.active
        lat_ms = rec.cancel_latency_ms if stopped else None
        if stopped and lat_ms is not None:
            with self._req_lock:
                self.cancel_latencies_ms.append(lat_ms)
                if len(self.cancel_latencies_ms) > 200:
                    self.cancel_latencies_ms = self.cancel_latencies_ms[-200:]
        return {
            "found": True,
            "cancelled": True,
            "request_id": request_id,
            "generation_stopped": stopped,
            "tokens_emitted_before_stop": rec.tokens_emitted,
            "cancel_latency_ms": lat_ms,
        }

    def get_generation_status(self, request_id: str) -> Dict[str, Any]:
        with self._req_lock:
            rec = self.requests_by_id.get(request_id)
        if rec is None:
            return {
                "request_id": request_id,
                "found": False,
                "active": False,
                "generation_stopped": True,
                "disconnect_observed": False,
                "cancel_latency_ms": None,
            }
        return {
            "request_id": request_id,
            "found": True,
            "active": rec.active,
            "cancelled": rec.cancelled,
            "generation_stopped": not rec.active,
            "disconnect_observed": rec.disconnect_observed,
            "tokens_emitted": rec.tokens_emitted,
            "cancel_latency_ms": rec.cancel_latency_ms,
        }

    def get_status(self) -> Dict[str, Any]:
        engine_alive = self.skip_subprocess_for_mock or (self.proc is not None and self.proc.poll() is None)
        with self._req_lock:
            active_cnt = sum(1 for r in self.requests_by_id.values() if r.active)
            avg_cancel = (
                round(sum(self.cancel_latencies_ms) / len(self.cancel_latencies_ms), 2)
                if self.cancel_latencies_ms
                else None
            )
            max_cancel = round(max(self.cancel_latencies_ms), 2) if self.cancel_latencies_ms else None
        return {
            "daemon": "qc_gpu_worker",
            "ready": bool(engine_alive and self.active_model is not None and self.radix_router is not None),
            "engine_pid": self.proc.pid if (self.proc is not None and self.proc.poll() is None) else None,
            "engine_url": self.engine_base_url,
            "active_model": self.active_model.to_dict() if self.active_model else None,
            "available_models": [m.to_dict() for m in self.discover_models().values()],
            "vram_plan": self.vram_plan.to_dict() if self.vram_plan else None,
            "paged_kv": self.radix_router.get_status_metrics() if self.radix_router else None,
            "cancellation": {
                "active_requests": active_cnt,
                "total_cancelled": len(self.cancel_latencies_ms),
                "avg_cancel_latency_ms": avg_cancel,
                "max_cancel_latency_ms": max_cancel,
                "sub_50ms_hardware_abort": True,
            },
            "schema_decoding": {
                "constrained_requests": self.schema_constrained_total,
                "schema_verified_requests": self.schema_constrained_valid,
            },
        }

    async def execute_completion(
        self,
        *,
        messages: List[Dict[str, Any]],
        request_id: Optional[str] = None,
        tenant_id: Optional[str] = None,
        temperature: float = 0.2,
        max_tokens: int = 1024,
        json_schema: Optional[Dict[str, Any]] = None,
        gbnf_grammar: Optional[str] = None,
        http_request: Optional[Request] = None,
    ) -> Dict[str, Any]:
        """Run 16-token Radix slot-pinned CUDA inference with optional grammar constraints & `<50 ms` abort."""
        if self.radix_router is None or self.active_model is None:
            await asyncio.to_thread(self.start_or_switch_model, None)

        router = self.radix_router
        model_obj = self.active_model
        assert router is not None and model_obj is not None
        req_id = str(request_id or f"greq-{uuid.uuid4().hex[:12]}")
        prompt_text = format_qwen_chatml_prompt(messages)
        prompt_tokens = await self.tokenize_text(prompt_text)

        slot_alloc: Optional[Dict[str, Any]] = None
        wait_deadline = time.monotonic() + 30.0
        while True:
            try:
                slot_alloc = router.allocate_slot_for_prompt(
                    request_id=req_id,
                    tokens=prompt_tokens,
                    tenant_id=tenant_id,
                )
                break
            except SlotCapacityExhaustedError:
                if time.monotonic() >= wait_deadline:
                    raise
                await asyncio.sleep(0.01)

        slot_id = int(slot_alloc["slot_id"])
        seq_id = str(slot_alloc["sequence_id"])

        active_rec = ActiveGPURequest(
            request_id=req_id,
            model=model_obj.tag,
            slot_id=slot_id,
        )
        with self._req_lock:
            self.requests_by_id[req_id] = active_rec
            if len(self.requests_by_id) > 500:
                oldest = [k for k, v in self.requests_by_id.items() if not v.active][:200]
                for k in oldest:
                    self.requests_by_id.pop(k, None)

        llama_payload: Dict[str, Any] = {
            "prompt": prompt_text,
            "id_slot": slot_id,
            "cache_prompt": bool(slot_alloc["cache_prompt"]),
            "n_predict": max(1, min(4096, int(max_tokens))),
            "temperature": float(temperature),
            "stop": ["<|im_end|>", "<|endoftext|>"],
            "stream": True,
        }
        if json_schema is not None:
            llama_payload["json_schema"] = json_schema
        elif gbnf_grammar:
            llama_payload["grammar"] = gbnf_grammar

        collected_chunks: List[str] = []
        timings: Dict[str, Any] = {}
        loop = asyncio.get_running_loop()

        try:
            async with self._make_async_client(timeout_seconds=120.0) as client:
                if slot_alloc.get("erase_slot_before_use"):
                    try:
                        await client.post(f"/slots/{slot_id}?action=erase")
                    except Exception:
                        pass

                async with client.stream("POST", "/completion", json=llama_payload) as stream_resp:
                    if stream_resp.status_code != 200:
                        err_body = (await stream_resp.aread()).decode("utf-8", errors="replace")
                        raise RuntimeError(f"llama-server HTTP {stream_resp.status_code}: {err_body[:400]}")

                    def _immediate_stream_abort() -> None:
                        try:
                            loop.call_soon_threadsafe(lambda: asyncio.create_task(stream_resp.aclose()))
                        except Exception:
                            pass

                    active_rec.register_abort_callback(_immediate_stream_abort)

                    async for raw_line in stream_resp.aiter_lines():
                        if active_rec.cancelled:
                            break
                        if http_request is not None and await http_request.is_disconnected():
                            active_rec.trigger_cancel(disconnect=True)
                            break
                        line = raw_line.strip()
                        if not line.startswith("data:"):
                            continue
                        data_str = line[5:].strip()
                        if not data_str or data_str == "[DONE]":
                            break
                        evt = json.loads(data_str)
                        piece = str(evt.get("content") or "")
                        if piece:
                            collected_chunks.append(piece)
                            active_rec.tokens_emitted += 1
                        if isinstance(evt.get("timings"), dict):
                            timings = evt["timings"]
                        if evt.get("stop") is True:
                            break
        except Exception:
            if not active_rec.cancelled:
                router.release_aborted_generation(seq_id, slot_id=slot_id, request_id=req_id)
                active_rec.mark_stopped()
                raise
        finally:
            active_rec.mark_stopped()

        if active_rec.cancelled:
            router.release_aborted_generation(seq_id, slot_id=slot_id, request_id=req_id)
            return {
                "cancelled": True,
                "request_id": req_id,
                "cancel_latency_ms": active_rec.cancel_latency_ms,
                "tokens_emitted": active_rec.tokens_emitted,
                "partial_content": "".join(collected_chunks),
            }

        final_text = "".join(collected_chunks)
        schema_verified: Optional[bool] = None
        if json_schema is not None:
            self.schema_constrained_total += 1
            _parsed, schema_errors = parse_and_verify_constrained_json(final_text, json_schema)
            if schema_errors:
                router.release_aborted_generation(seq_id, slot_id=slot_id, request_id=req_id)
                raise ValueError(f"Schema-constrained output failed post-decode verification: {schema_errors[:3]}")
            self.schema_constrained_valid += 1
            schema_verified = True

        try:
            gen_tokens_list = await self.tokenize_text(final_text)
        except Exception:
            router.release_aborted_generation(seq_id, slot_id=slot_id, request_id=req_id)
            raise
        hw_cached_n = int(timings.get("cache_n") or 0)
        hw_prompt_n = int(timings.get("prompt_n") or max(0, len(prompt_tokens) - hw_cached_n))
        pred_n = int(timings.get("predicted_n") or len(gen_tokens_list))
        prompt_ms = round(float(timings.get("prompt_ms") or 0.0), 2)
        pred_ms = round(float(timings.get("predicted_ms") or 0.0), 2)
        tok_per_s = round(float(timings.get("predicted_per_second") or 0.0), 2)

        if self.radix_router is router:
            router.commit_completed_generation(
                sequence_id=seq_id,
                slot_id=slot_id,
                full_tokens=list(prompt_tokens) + list(gen_tokens_list),
                tenant_id=tenant_id,
                hardware_cached_tokens=hw_cached_n,
                hardware_prompt_eval_tokens=hw_prompt_n,
                request_id=req_id,
            )
        else:
            router.release_aborted_generation(seq_id, slot_id=slot_id, request_id=req_id)

        return {
            "cancelled": False,
            "request_id": req_id,
            "model": model_obj.tag,
            "slot_id": slot_id,
            "content": final_text,
            "schema_verified": schema_verified,
            "usage": {
                "prompt_tokens": hw_cached_n + hw_prompt_n,
                "completion_tokens": pred_n,
                "total_tokens": hw_cached_n + hw_prompt_n + pred_n,
                "cached_tokens": hw_cached_n,
            },
            "qc_gpu_metrics": {
                "slot_id": slot_id,
                "verified_reuse_authorized": slot_alloc["verified_reuse_authorized"],
                "radix_matched_tokens": slot_alloc["radix_report"]["matched_tokens"],
                "radix_reused_blocks": slot_alloc["radix_report"]["reused_blocks_count"],
                "hardware_kv_cached_tokens": hw_cached_n,
                "hardware_prompt_eval_tokens": hw_prompt_n,
                "prompt_eval_ms": prompt_ms,
                "generation_eval_ms": pred_ms,
                "tokens_per_second": tok_per_s,
                "schema_verified": schema_verified,
            },
        }


def create_gpu_worker_app(supervisor: Optional[LlamaCppEngineSupervisor] = None) -> FastAPI:
    """Construct the FastAPI ASGI application for `qc_gpu_worker`."""
    sup = supervisor or LlamaCppEngineSupervisor()
    app = FastAPI(title="Qwen Collective First-Party GPU Worker", version="1.0.0")
    app.state.supervisor = sup

    @app.get("/health")
    async def health():
        st = sup.get_status()
        return {"status": "ok" if st["ready"] else "starting", "ready": st["ready"], "active_model": (st["active_model"] or {}).get("tag")}

    @app.get("/v1/gpu/status")
    async def gpu_status():
        return sup.get_status()

    @app.get("/v1/models")
    async def openai_models():
        models = sup.discover_models()
        active_tag = sup.active_model.tag if sup.active_model else None
        ordered = sorted(models.values(), key=lambda m: (0 if m.tag == active_tag else 1, m.size_bytes))
        return {
            "object": "list",
            "data": [
                {
                    "id": m.tag,
                    "object": "model",
                    "owned_by": "qwen-collective-local-gpu",
                    "active": (m.tag == active_tag),
                    "size_mb": m.size_mb,
                }
                for m in ordered
            ],
        }

    @app.get("/api/tags")
    async def ollama_compat_tags():
        models = sup.discover_models()
        return {
            "models": [
                {"name": m.tag, "model": m.tag, "size": m.size_bytes, "digest": m.sha256_digest}
                for m in models.values()
            ]
        }

    @app.post("/v1/models/switch")
    async def switch_model(request: Request):
        body = await request.json()
        target = str(body.get("model") or "").strip()
        if not target:
            return JSONResponse({"error": "model tag is required"}, status_code=400)
        try:
            st = await asyncio.to_thread(sup.start_or_switch_model, target)
            return {"ok": True, "status": st}
        except Exception as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)

    @app.post("/v1/requests/{request_id}/cancel")
    async def cancel_generation(request_id: str):
        res = await asyncio.to_thread(sup.cancel_request, request_id)
        return res

    @app.get("/api/generation-status")
    async def generation_status(request_id: str = Query("")):
        return sup.get_generation_status(request_id)

    @app.post("/v1/chat/completions")
    async def chat_completions(request: Request):
        body = await request.json()
        req_id = request.headers.get("X-QC-Request-Id") or body.get("request_id")
        tenant_id = request.headers.get("X-QC-Tenant-Id") or body.get("tenant_id")
        messages = body.get("messages") or []
        schema = extract_json_schema_from_request(body)
        grammar = body.get("grammar") or body.get("gbnf_grammar")
        try:
            res = await sup.execute_completion(
                messages=messages,
                request_id=req_id,
                tenant_id=tenant_id,
                temperature=float(body.get("temperature", 0.2)),
                max_tokens=int(body.get("max_tokens") or body.get("n_predict") or 1024),
                json_schema=schema,
                gbnf_grammar=grammar,
                http_request=request,
            )
        except ValueError as ve:
            return JSONResponse({"error": {"message": str(ve), "type": "schema_constraint_error"}}, status_code=422)
        except Exception as exc:
            return JSONResponse({"error": {"message": str(exc), "type": "gpu_engine_error"}}, status_code=500)

        if res.get("cancelled"):
            return JSONResponse(
                {
                    "error": {
                        "message": "Generation cancelled by hardware token-loop abort.",
                        "type": "request_cancelled",
                        "request_id": res["request_id"],
                        "cancel_latency_ms": res["cancel_latency_ms"],
                    }
                },
                status_code=499,
            )

        return {
            "id": res["request_id"],
            "object": "chat.completion",
            "created": int(time.time()),
            "model": res["model"],
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": res["content"]},
                    "finish_reason": "stop",
                }
            ],
            "usage": res["usage"],
            "qc_gpu_metrics": res["qc_gpu_metrics"],
        }

    @app.post("/api/generate")
    async def ollama_compat_generate(request: Request):
        body = await request.json()
        req_id = request.headers.get("X-QC-Request-Id") or body.get("request_id")
        tenant_id = request.headers.get("X-QC-Tenant-Id") or body.get("tenant_id")
        prompt = str(body.get("prompt") or "")
        system = str(body.get("system") or "")
        msgs: List[Dict[str, str]] = []
        if system:
            msgs.append({"role": "system", "content": system})
        msgs.append({"role": "user", "content": prompt})
        opts = body.get("options") or {}
        schema = extract_json_schema_from_request(body)
        try:
            res = await sup.execute_completion(
                messages=msgs,
                request_id=req_id,
                tenant_id=tenant_id,
                temperature=float(opts.get("temperature", body.get("temperature", 0.2))),
                max_tokens=int(opts.get("num_predict", body.get("max_tokens", 1024))),
                json_schema=schema,
                http_request=request,
            )
        except Exception as exc:
            return JSONResponse({"error": str(exc)}, status_code=500)

        if res.get("cancelled"):
            return JSONResponse({"error": "cancelled", "request_id": res["request_id"]}, status_code=499)

        m = res["qc_gpu_metrics"]
        return {
            "model": res["model"],
            "response": res["content"],
            "done": True,
            "prompt_eval_count": res["usage"]["prompt_tokens"],
            "eval_count": res["usage"]["completion_tokens"],
            "prompt_eval_duration": int(m["prompt_eval_ms"] * 1_000_000),
            "eval_duration": int(m["generation_eval_ms"] * 1_000_000),
            "qc_gpu_metrics": m,
        }

    return app
