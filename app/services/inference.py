import json
import logging
import uuid
import httpx
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional, Tuple
from app.database import db_connection, get_db_connection

logger = logging.getLogger("qwen_collective.inference")

import os
from app.config import settings
from app.services.network_security import safe_execute_http, safe_execute_http_sync, validate_endpoint_url
from app.services.secret_crypto import decrypt_secret_at_rest, encrypt_secret_at_rest

import threading

class PagedKVCacheConfigurationError(RuntimeError):
    """Raised when paged KV cache is enabled but configuration is invalid or missing."""
    pass


_paged_kv_init_lock = threading.Lock()
_paged_kv_manager: Optional[Any] = None
_paged_kv_init_error: Optional[str] = None


def is_paged_kv_enabled() -> bool:
    """Returns True if paged KV cache subsystem is explicitly enabled."""
    val = os.environ.get("QC_PAGED_KV_ENABLED", "false").strip().lower()
    return val in ("1", "true", "yes", "enabled")


def get_paged_kv_on_error_policy() -> str:
    """Returns 'fail_closed' (default) or 'bypass'."""
    return os.environ.get("QC_PAGED_KV_ON_ERROR", "fail_closed").strip().lower()


def reset_paged_kv_state() -> None:
    """Resets cached manager singleton and error state (for configuration changes or tests)."""
    global _paged_kv_manager, _paged_kv_init_error
    with _paged_kv_init_lock:
        _paged_kv_manager = None
        _paged_kv_init_error = None


def encode_text_to_tokens(text: str) -> List[int]:
    """
    Deterministic integer token encoding for prompt text.
    Encodes UTF-8 byte stream into integer token sequences.
    """
    return [int(b) for b in text.encode("utf-8")]


def get_paged_kv_manager() -> Optional[Any]:
    global _paged_kv_manager, _paged_kv_init_error
    if not is_paged_kv_enabled():
        return None

    with _paged_kv_init_lock:
        if _paged_kv_manager is not None:
            return _paged_kv_manager

        from app.services.paged_kv import PagedKVManager
        from app.services.paged_kv.identity import get_default_issuance_authority

        kv_dir = settings.data_dir / "kv_cache"
        auth_key = os.environ.get("PAGED_KV_STORAGE_KEY") or os.environ.get("QC_PAGED_KV_STORAGE_KEY")

        try:
            _paged_kv_manager = PagedKVManager(
                storage_dir=kv_dir,
                max_ram_blocks=int(os.getenv("QC_PAGED_KV_MAX_RAM_BLOCKS", "128")),
                block_size=int(os.getenv("QC_PAGED_KV_BLOCK_SIZE", "16")),
                compress=True,
                auth_key=auth_key,
                trusted_issuer=get_default_issuance_authority(),
            )
            _paged_kv_init_error = None
            return _paged_kv_manager
        except Exception as e:
            _paged_kv_manager = None
            _paged_kv_init_error = f"Storage key configuration error: {type(e).__name__}"
            policy = get_paged_kv_on_error_policy()
            if policy == "bypass":
                logger.warning("Paged KV cache initialization failed (%s); bypassing cache per policy.", type(e).__name__)
                return None
            else:
                raise PagedKVCacheConfigurationError(
                    "Paged KV cache is enabled but storage key configuration is invalid or missing. "
                    "Configure 'PAGED_KV_STORAGE_KEY' (256-bit key) or set 'QC_PAGED_KV_ENABLED=false'."
                ) from None


def _get_default_paged_kv_metrics(enabled: bool, status: str, error: Optional[str] = None) -> Dict[str, Any]:
    return {
        "enabled": enabled,
        "status": status,
        "error": error,
        "total_queries": 0,
        "total_evaluated_tokens": 0,
        "total_matched_tokens": 0,
        "prefix_hit_rate_percent": 0.0,
        "total_evictions": 0,
        "current_ram_pages": 0,
        "max_ram_blocks": 0,
        "current_ram_bytes": 0,
        "max_ram_bytes": 0,
        "free_physical_blocks": 0,
        "active_sequences": 0,
        "verified_reuse_authorized": False,
        "integration_mode": "telemetry_only_http_sidecar",
        "external_http_runtime_kv_reuse_supported": False,
        "in_process_pytorch_kv_reuse_supported": True,
    }


def get_paged_kv_metrics() -> Dict[str, Any]:
    if not is_paged_kv_enabled():
        return _get_default_paged_kv_metrics(False, "disabled")
    try:
        mgr = get_paged_kv_manager()
        if mgr is None:
            return _get_default_paged_kv_metrics(True, "bypassed_unavailable", _paged_kv_init_error)
        metrics = mgr.get_metrics()
        metrics["enabled"] = True
        metrics["status"] = "active"
        metrics["verified_reuse_authorized"] = False
        metrics["integration_mode"] = "telemetry_only_http_sidecar"
        metrics["external_http_runtime_kv_reuse_supported"] = False
        metrics["in_process_pytorch_kv_reuse_supported"] = True
        return metrics
    except PagedKVCacheConfigurationError as e:
        return _get_default_paged_kv_metrics(True, "unavailable", str(e))


async def test_inference_endpoint(backend_type: str, endpoint_url: str, api_key: Optional[str] = None) -> Tuple[bool, Optional[str], Optional[str]]:
    """
    Test reachability of an inference backend.
    Returns: (is_ready, model_name, error_details)
    """
    is_safe, reason = validate_endpoint_url(endpoint_url, allow_localhost=True)
    if not is_safe:
        return False, None, f"Endpoint rejected by security policy: {reason}"

    url = endpoint_url.rstrip("/")
    headers = {}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
        
    try:
        async with httpx.AsyncClient(timeout=4.0, follow_redirects=False) as client:
            if backend_type == "ollama":
                # Ollama endpoint: /api/tags
                resp = await safe_execute_http(client, "GET", f"{url}/api/tags", headers=headers)
                if resp.status_code == 200:
                    data = resp.json()
                    models = data.get("models", [])
                    model_names = [m.get("name") for m in models if m.get("name")]
                    first_model = model_names[0] if model_names else "Ollama (No models loaded)"
                    return True, first_model, None
                else:
                    return False, None, f"Ollama returned HTTP status {resp.status_code}"
            else:
                # llama.cpp server: /v1/models or /health
                try:
                    resp = await safe_execute_http(client, "GET", f"{url}/v1/models", headers=headers)
                    if resp.status_code == 200:
                        data = resp.json()
                        models = data.get("data", [])
                        model_name = models[0].get("id") if models else "llama.cpp model"
                        return True, model_name, None
                except Exception:
                    pass
                    
                resp = await safe_execute_http(client, "GET", f"{url}/health", headers=headers)
                if resp.status_code == 200:
                    return True, "llama-server (ready)", None
                return False, None, f"llama.cpp endpoint returned HTTP {resp.status_code}"
    except httpx.ConnectError:
        return False, None, f"Could not connect to {url}. Connection refused."
    except httpx.TimeoutException:
        return False, None, f"Connection to {url} timed out."
    except Exception as e:
        return False, None, f"Endpoint probe failed: {str(e)}"

def _hydrate_backend_row(row: Any) -> Dict[str, Any]:
    d = dict(row)
    raw_key = d.get("api_key")
    if raw_key:
        d["api_key"] = decrypt_secret_at_rest(raw_key)
        d["has_api_key"] = True
    else:
        d["has_api_key"] = False
    return d


def get_all_backends() -> List[Dict[str, Any]]:
    with db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM inference_backends ORDER BY priority ASC, created_at ASC")
        rows = cursor.fetchall()
        return [_hydrate_backend_row(r) for r in rows]

def get_active_backend() -> Optional[Dict[str, Any]]:
    with db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM inference_backends WHERE is_active = 1 AND status = 'ready' ORDER BY priority ASC, created_at ASC LIMIT 1")
        row = cursor.fetchone()
        return _hydrate_backend_row(row) if row else None

def get_ordered_backends(target_tier: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    Return active backends ordered by priority.
    If target_tier is specified, backends in that tier are placed first,
    followed by fallback backends in other tiers.
    """
    with db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM inference_backends WHERE is_active = 1 ORDER BY priority ASC, created_at ASC")
        rows = cursor.fetchall()
        all_backends = [_hydrate_backend_row(r) for r in rows]

    if not target_tier:
        return all_backends

    tier_matches = [b for b in all_backends if b.get("tier") == target_tier]
    other_tiers = [b for b in all_backends if b.get("tier") != target_tier]
    return tier_matches + other_tiers

def register_inference_backend(
    name: str,
    backend_type: str,
    endpoint_url: str,
    api_key: Optional[str] = None,
    context_window: int = 4096,
    tier: str = "tier_1_primary",
    priority: int = 10,
    timeout_seconds: float = 30.0,
    description: str = ""
) -> Dict[str, Any]:
    clean_url = (endpoint_url or "").strip()
    is_safe, reason = validate_endpoint_url(clean_url, allow_localhost=True)
    if not is_safe:
        raise ValueError(f"Inference endpoint URL rejected by security policy: {reason}")
    backend_id = f"inf-{uuid.uuid4().hex[:8]}"
    now = datetime.now(timezone.utc).isoformat()
    encrypted_key = encrypt_secret_at_rest(api_key.strip()) if api_key and api_key.strip() else None
    with db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
        INSERT INTO inference_backends (
            id, name, backend_type, endpoint_url, api_key,
            status, context_window, is_active, tier, priority,
            timeout_seconds, description, created_at
        ) VALUES (?, ?, ?, ?, ?, 'untested', ?, 1, ?, ?, ?, ?, ?)
        """, (
            backend_id, name.strip(), backend_type, clean_url, encrypted_key,
            context_window, tier, priority, timeout_seconds, description.strip(), now
        ))
        conn.commit()
    return {"id": backend_id, "name": name}

def update_backend_tier_priority(
    backend_id: str,
    tier: str,
    priority: int,
    is_active: int = 1,
    timeout_seconds: float = 30.0,
    description: Optional[str] = None
) -> None:
    with db_connection() as conn:
        conn.execute("""
        UPDATE inference_backends
        SET tier = ?,
            priority = ?,
            is_active = ?,
            timeout_seconds = ?,
            description = COALESCE(?, description)
        WHERE id = ?
        """, (tier, priority, is_active, timeout_seconds, description, backend_id))
        conn.commit()

def update_backend_status(backend_id: str, status: str, model_name: Optional[str] = None, error_details: Optional[str] = None):
    now = datetime.now(timezone.utc).isoformat()
    with db_connection() as conn:
        conn.execute("""
        UPDATE inference_backends SET
            status = ?,
            model_name = COALESCE(?, model_name),
            error_details = ?,
            last_checked_at = ?
        WHERE id = ?
        """, (status, model_name, error_details, now, backend_id))
        conn.commit()

def get_all_distributed_groups() -> List[Dict[str, Any]]:
    with db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM distributed_groups ORDER BY created_at DESC")
        rows = cursor.fetchall()
    results = []
    for r in rows:
        d = dict(r)
        try:
            d["rpc_endpoints"] = json.loads(d.get("rpc_endpoints_json", "[]"))
        except Exception:
            d["rpc_endpoints"] = []
        results.append(d)
    return results

def get_distributed_group_by_id(group_id: str) -> Optional[Dict[str, Any]]:
    with db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM distributed_groups WHERE id = ?", (group_id,))
        row = cursor.fetchone()
    if not row:
        return None
    d = dict(row)
    try:
        d["rpc_endpoints"] = json.loads(d.get("rpc_endpoints_json", "[]"))
    except Exception:
        d["rpc_endpoints"] = []
    return d

def create_distributed_group(
    name: str,
    coordinator_machine_id: str,
    model_file: str,
    rpc_endpoints: List[str],
    context_window: int = 4096,
    runtime_parameters: str = "",
    notes: str = "",
    backend_type: str = "llama_cpp_rpc"
) -> str:
    group_id = f"dist-{uuid.uuid4().hex[:8]}"
    now = datetime.now(timezone.utc).isoformat()
    with db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
        INSERT INTO distributed_groups (
            id, name, coordinator_machine_id, backend_type,
            model_file, context_window, runtime_parameters,
            rpc_endpoints_json, status, notes, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'ready_for_testing', ?, ?, ?)
        """, (
            group_id, name.strip(), coordinator_machine_id, backend_type.strip(), model_file.strip(),
            context_window, runtime_parameters.strip(), json.dumps(rpc_endpoints),
            notes.strip(), now, now
        ))
        conn.commit()
    return group_id

def generate_distributed_launch_command(group: Dict[str, Any]) -> str:
    """Generate launch commands for manual execution on the coordinator and workers."""
    backend_type = group.get("backend_type", "llama_cpp_rpc")
    if backend_type == "pipeline_parallel":
        model_path = group.get("model_file", "Qwen/Qwen2.5-0.5B-Instruct")
        rpc_list = group.get("rpc_endpoints", [])
        downstream = rpc_list[0] if rpc_list else "100.101.187.115:8990"
        extra_params = group.get("runtime_parameters", "").strip()

        cmd_parts = [
            "# --- Coordinator (Stage 0: Desktop GPU Layers 0-11) ---",
            f"python -m app.services.pipeline_parallel.runner --stage 0 --model {model_path} --downstream tcp://{downstream}",
            "",
            "# --- Worker (Stage 1: Remote Node Layers 12-24) ---",
            f"python -m app.services.pipeline_parallel.stage1_server --port {downstream.split(':')[-1]} --hidden-dim 896"
        ]
        if extra_params:
            cmd_parts.append(f"# Runtime flags: {extra_params}")
        return "\n".join(cmd_parts)

    model_path = group.get("model_file", "models/qwen2.5-7b-instruct-q4_k_m.gguf")
    ctx = group.get("context_window", 4096)
    rpc_list = group.get("rpc_endpoints", [])
    extra_params = group.get("runtime_parameters", "").strip()
    
    rpc_arg = f"--rpc {','.join(rpc_list)}" if rpc_list else ""
    
    cmd_parts = [
        "./build/bin/llama-server",
        f"-m {model_path}",
        f"-c {ctx}",
        "--host 127.0.0.1",
        "--port 8080"
    ]
    if rpc_arg:
        cmd_parts.append(rpc_arg)
    if extra_params:
        cmd_parts.append(extra_params)
        
    return " \\\n  ".join(cmd_parts)

def add_benchmark_result(
    group_or_backend_name: str,
    model_name: str,
    quantization: str,
    context_length: int,
    machines_involved: str,
    prompt_tokens_sec: float,
    gen_tokens_sec: float,
    memory_usage_mb: Optional[float] = None,
    notes: str = ""
):
    """Store genuine benchmark results."""
    now = datetime.now(timezone.utc).isoformat()
    with db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
        INSERT INTO benchmarks (
            group_or_backend_name, model_name, quantization,
            context_length, machines_involved, prompt_tokens_sec,
            gen_tokens_sec, memory_usage_mb, notes, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            group_or_backend_name, model_name, quantization,
            context_length, machines_involved, prompt_tokens_sec,
            gen_tokens_sec, memory_usage_mb, notes, now
        ))
        conn.commit()

def get_benchmarks() -> List[Dict[str, Any]]:
    with db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM benchmarks ORDER BY created_at DESC LIMIT 50")
        rows = cursor.fetchall()
        return [dict(r) for r in rows]

async def send_chat_completion(
    messages: List[Dict[str, str]],
    target_tier: Optional[str] = None,
    enable_fallback: bool = True,
    *,
    temperature: float = 0.7,
    max_tokens: int = 1024,
    json_schema: Optional[Dict[str, Any]] = None,
    request_id: Optional[str] = None,
    tenant_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Execute a chat query against ordered inference backends with automatic multi-tier fallback.
    Cascades through candidate backends in priority order until one succeeds.
    """
    candidates = get_ordered_backends(target_tier=target_tier)
    if not candidates:
        return {
            "success": False,
            "error": "No active inference backends are configured in the collective. Configure a backend in Machines -> Inference."
        }

    if not enable_fallback and target_tier:
        candidates = [b for b in candidates if b.get("tier") == target_tier]
        if not candidates:
            return {
                "success": False,
                "error": f"No active backends available in target tier '{target_tier}'."
            }

    attempts_log = []

    # Sidecar Paged KV Prefix Search Hook
    paged_kv = None
    paged_kv_report = {
        "enabled": False,
        "status": "disabled",
        "reused_blocks_count": 0,
        "prefill_saved_percent": 0.0,
    }
    seq_id = f"inf-seq-{uuid.uuid4().hex[:8]}"
    tokens: List[int] = []

    if is_paged_kv_enabled():
        try:
            paged_kv = get_paged_kv_manager()
        except PagedKVCacheConfigurationError as err:
            logger.error("Paged KV cache configuration error: %s", err)
            return {
                "success": False,
                "error": f"Paged KV cache error: {str(err)}",
                "error_code": "paged_kv_configuration_error",
            }

        if paged_kv is not None:
            prompt_str = "\n".join(f"{m.get('role', '')}:{m.get('content', '')}" for m in messages)
            tokens = encode_text_to_tokens(prompt_str)
            default_model_name = candidates[0].get("model_name") or "qwen2.5"
            paged_kv_report = paged_kv.ingest_prompt(
                sequence_id=seq_id,
                tokens=tokens,
                model_name=default_model_name,
            )
        else:
            paged_kv_report = {
                "enabled": True,
                "status": "bypassed_unavailable",
                "reused_blocks_count": 0,
                "prefill_saved_percent": 0.0,
            }

    try:
        for idx, backend in enumerate(candidates):
            backend_id = backend["id"]
            backend_name = backend["name"]
            tier = backend.get("tier", "tier_1_primary")
            url = backend["endpoint_url"].rstrip("/")
            timeout_sec = float(backend.get("timeout_seconds") or 45.0)
            headers = {}
            if backend.get("api_key"):
                headers["Authorization"] = f"Bearer {backend['api_key']}"
            if request_id:
                headers["X-QC-Request-Id"] = str(request_id)
                headers["X-Request-ID"] = str(request_id)
            if tenant_id:
                headers["X-QC-Tenant-Id"] = str(tenant_id)
                headers["X-Tenant-ID"] = str(tenant_id)

            logger.info(
                "Attempting inference on backend %s [%s] (priority %s, tier %s, timeout %.1fs)...",
                backend_name, url, backend.get("priority"), tier, timeout_sec
            )

            try:
                async with httpx.AsyncClient(timeout=timeout_sec, follow_redirects=False) as client:
                    if backend["backend_type"] == "ollama":
                        payload = {
                            "model": backend.get("model_name") or "qwen2.5:3b",
                            "messages": messages,
                            "options": {
                                "num_ctx": min(backend.get("context_window") or 8192, 8192),
                                "temperature": float(temperature),
                                "num_predict": int(max_tokens),
                            },
                            "stream": False
                        }
                        if json_schema is not None:
                            payload["format"] = json_schema
                        resp = await safe_execute_http(client, "POST", f"{url}/api/chat", json=payload, headers=headers)
                        if resp.status_code == 200:
                            data = resp.json()
                            content = data.get("message", {}).get("content", "")
                            if not content:
                                raise ValueError("Ollama returned empty response content.")

                            update_backend_status(backend_id, "ready", error_details=None)

                            # Cache completion continuation in paged KV store if active
                            if paged_kv is not None and tokens:
                                full_tokens = tokens + encode_text_to_tokens(content)
                                reply_seq = f"{seq_id}-reply"
                                paged_kv.ingest_prompt(
                                    sequence_id=reply_seq,
                                    tokens=full_tokens,
                                    model_name=backend.get("model_name") or default_model_name,
                                )
                                paged_kv.release_sequence(reply_seq)

                            return {
                                "success": True,
                                "content": content,
                                "model": backend.get("model_name"),
                                "backend": backend_name,
                                "backend_id": backend_id,
                                "tier": tier,
                                "fallback_occurred": (idx > 0),
                                "attempts": attempts_log,
                                "paged_kv": paged_kv_report,
                            }
                        else:
                            err_msg = f"HTTP {resp.status_code} from {backend_name}: {resp.text[:200]}"
                            logger.warning("Backend %s failed with status %d: %s", backend_name, resp.status_code, err_msg)
                            update_backend_status(backend_id, "error", error_details=err_msg)
                            attempts_log.append({"backend": backend_name, "error": err_msg, "tier": tier})

                    else:
                        # Standard OpenAI / vLLM / llama.cpp / qc_gpu_worker `/v1/chat/completions` contract
                        btype = str(backend.get("backend_type") or "").lower()
                        is_local_gpu_or_llama = btype in ("local_gpu_worker", "llama_cpp") or url.endswith(":8091")
                        payload = {
                            "model": backend.get("model_name") or "qwen2.5:1.5b",
                            "messages": messages,
                            "temperature": float(temperature),
                            "max_tokens": int(max_tokens),
                            "stream": False,
                        }
                        if json_schema is not None:
                            if is_local_gpu_or_llama:
                                payload["json_schema"] = json_schema
                            else:
                                payload["response_format"] = {
                                    "type": "json_schema",
                                    "json_schema": {"name": "structured_output", "schema": json_schema},
                                }
                        if btype == "local_gpu_worker" or url.endswith(":8091"):
                            if request_id:
                                payload["request_id"] = str(request_id)
                            if tenant_id:
                                payload["tenant_id"] = str(tenant_id)
                        resp = await safe_execute_http(client, "POST", f"{url}/v1/chat/completions", json=payload, headers=headers)
                        if resp.status_code == 200:
                            data = resp.json()
                            choices = data.get("choices", [])
                            content = choices[0].get("message", {}).get("content", "") if choices else ""
                            if not content:
                                raise ValueError("llama-server returned empty choices.")

                            update_backend_status(backend_id, "ready", model_name=data.get("model") or backend.get("model_name"), error_details=None)

                            # Cache completion continuation in paged KV store if active
                            if paged_kv is not None and tokens:
                                full_tokens = tokens + encode_text_to_tokens(content)
                                reply_seq = f"{seq_id}-reply"
                                paged_kv.ingest_prompt(
                                    sequence_id=reply_seq,
                                    tokens=full_tokens,
                                    model_name=backend.get("model_name") or default_model_name,
                                )
                                paged_kv.release_sequence(reply_seq)

                            return {
                                "success": True,
                                "content": content,
                                "model": data.get("model") or backend.get("model_name"),
                                "backend": backend_name,
                                "backend_id": backend_id,
                                "tier": tier,
                                "fallback_occurred": (idx > 0),
                                "attempts": attempts_log,
                                "paged_kv": paged_kv_report,
                                "qc_gpu_metrics": data.get("qc_gpu_metrics"),
                            }
                        else:
                            err_msg = f"HTTP {resp.status_code} from {backend_name}: {resp.text[:200]}"
                            logger.warning("Backend %s failed: %s", backend_name, err_msg)
                            update_backend_status(backend_id, "error", error_details=err_msg)
                            attempts_log.append({"backend": backend_name, "error": err_msg, "tier": tier})

            except (httpx.ConnectError, httpx.ConnectTimeout) as e:
                err_msg = f"Unreachable: {str(e)}"
                logger.warning("Backend %s unreachable, cascading to fallback: %s", backend_name, err_msg)
                update_backend_status(backend_id, "offline", error_details=err_msg)
                attempts_log.append({"backend": backend_name, "error": err_msg, "tier": tier})
            except httpx.TimeoutException as e:
                err_msg = f"Timed out after {timeout_sec}s: {str(e)}"
                logger.warning("Backend %s timed out, cascading to fallback: %s", backend_name, err_msg)
                update_backend_status(backend_id, "error", error_details=err_msg)
                attempts_log.append({"backend": backend_name, "error": err_msg, "tier": tier})
            except Exception as e:
                err_msg = f"Execution error: {str(e)}"
                logger.warning("Backend %s encountered exception, cascading to fallback: %s", backend_name, err_msg)
                update_backend_status(backend_id, "error", error_details=err_msg)
                attempts_log.append({"backend": backend_name, "error": err_msg, "tier": tier})

        # All candidates exhausted
        return {
            "success": False,
            "error": f"All {len(candidates)} candidate inference backend(s) failed. Failover summary: {json.dumps(attempts_log)}",
            "attempts": attempts_log
        }
    finally:
        # Deterministically clean up the transient prompt sequence table entry
        if paged_kv is not None:
            paged_kv.release_sequence(seq_id)


def send_chat_completion_sync(
    messages: List[Dict[str, str]],
    target_tier: Optional[str] = None,
    enable_fallback: bool = True,
    *,
    temperature: float = 0.2,
    max_tokens: int = 1024,
    json_schema: Optional[Dict[str, Any]] = None,
    request_id: Optional[str] = None,
    tenant_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Direct synchronous `httpx.Client` completion with failover — zero nested event-loop thread spawning."""
    candidates = get_ordered_backends(target_tier=target_tier)
    if not candidates:
        return {
            "success": False,
            "error": "No active inference backends are configured in the collective. Configure a backend in Machines -> Inference.",
        }
    if target_tier and not enable_fallback:
        candidates = [b for b in candidates if b.get("tier") == target_tier]
        if not candidates:
            return {
                "success": False,
                "error": f"No active backends available in target tier '{target_tier}'.",
            }

    attempts_log: List[Dict[str, Any]] = []
    for idx, backend in enumerate(candidates):
        backend_id = backend["id"]
        backend_name = backend["name"]
        tier = backend.get("tier", "tier_1_primary")
        url = backend["endpoint_url"].rstrip("/")
        timeout_sec = float(backend.get("timeout_seconds") or 45.0)
        headers: Dict[str, str] = {}
        if backend.get("api_key"):
            headers["Authorization"] = f"Bearer {backend['api_key']}"
        if request_id:
            headers["X-QC-Request-Id"] = str(request_id)
            headers["X-Request-ID"] = str(request_id)
        if tenant_id:
            headers["X-QC-Tenant-Id"] = str(tenant_id)
            headers["X-Tenant-ID"] = str(tenant_id)

        try:
            with httpx.Client(timeout=timeout_sec, follow_redirects=False) as client:
                if backend["backend_type"] == "ollama":
                    payload: Dict[str, Any] = {
                        "model": backend.get("model_name") or "qwen2.5:3b",
                        "messages": messages,
                        "options": {
                            "num_ctx": min(backend.get("context_window") or 8192, 8192),
                            "temperature": float(temperature),
                            "num_predict": int(max_tokens),
                        },
                        "stream": False,
                    }
                    if json_schema is not None:
                        payload["format"] = json_schema
                    resp = safe_execute_http_sync(client, "POST", f"{url}/api/chat", json=payload, headers=headers)
                    if resp.status_code == 200:
                        data = resp.json()
                        content = data.get("message", {}).get("content", "")
                        if not content:
                            raise ValueError("Ollama returned empty response content.")
                        update_backend_status(backend_id, "ready", error_details=None)
                        return {
                            "success": True,
                            "content": content,
                            "model": backend.get("model_name"),
                            "backend": backend_name,
                            "backend_id": backend_id,
                            "tier": tier,
                            "fallback_occurred": (idx > 0),
                            "attempts": attempts_log,
                        }
                    err_msg = f"HTTP {resp.status_code} from {backend_name}: {resp.text[:200]}"
                    update_backend_status(backend_id, "error", error_details=err_msg)
                    attempts_log.append({"backend": backend_name, "error": err_msg, "tier": tier})
                else:
                    btype = str(backend.get("backend_type") or "").lower()
                    is_local_gpu_or_llama = btype in ("local_gpu_worker", "llama_cpp") or url.endswith(":8091")
                    payload = {
                        "model": backend.get("model_name") or "qwen2.5:1.5b",
                        "messages": messages,
                        "temperature": float(temperature),
                        "max_tokens": int(max_tokens),
                        "stream": False,
                    }
                    if json_schema is not None:
                        if is_local_gpu_or_llama:
                            payload["json_schema"] = json_schema
                        else:
                            payload["response_format"] = {
                                "type": "json_schema",
                                "json_schema": {"name": "structured_output", "schema": json_schema},
                            }
                    if btype == "local_gpu_worker" or url.endswith(":8091"):
                        if request_id:
                            payload["request_id"] = str(request_id)
                        if tenant_id:
                            payload["tenant_id"] = str(tenant_id)
                    resp = safe_execute_http_sync(client, "POST", f"{url}/v1/chat/completions", json=payload, headers=headers)
                    if resp.status_code == 200:
                        data = resp.json()
                        choices = data.get("choices", [])
                        content = choices[0].get("message", {}).get("content", "") if choices else ""
                        if not content:
                            raise ValueError("llama-server returned empty choices.")
                        update_backend_status(backend_id, "ready", model_name=data.get("model") or backend.get("model_name"), error_details=None)
                        return {
                            "success": True,
                            "content": content,
                            "model": data.get("model") or backend.get("model_name"),
                            "backend": backend_name,
                            "backend_id": backend_id,
                            "tier": tier,
                            "fallback_occurred": (idx > 0),
                            "attempts": attempts_log,
                            "qc_gpu_metrics": data.get("qc_gpu_metrics"),
                        }
                    err_msg = f"HTTP {resp.status_code} from {backend_name}: {resp.text[:200]}"
                    update_backend_status(backend_id, "error", error_details=err_msg)
                    attempts_log.append({"backend": backend_name, "error": err_msg, "tier": tier})
        except (httpx.ConnectError, httpx.ConnectTimeout) as e:
            err_msg = f"Unreachable: {str(e)}"
            update_backend_status(backend_id, "offline", error_details=err_msg)
            attempts_log.append({"backend": backend_name, "error": err_msg, "tier": tier})
        except httpx.TimeoutException as e:
            err_msg = f"Timed out after {timeout_sec}s: {str(e)}"
            update_backend_status(backend_id, "error", error_details=err_msg)
            attempts_log.append({"backend": backend_name, "error": err_msg, "tier": tier})
        except Exception as e:
            err_msg = f"Execution error: {str(e)}"
            update_backend_status(backend_id, "error", error_details=err_msg)
            attempts_log.append({"backend": backend_name, "error": err_msg, "tier": tier})

    return {
        "success": False,
        "error": f"All {len(candidates)} candidate inference backend(s) failed. Failover summary: {json.dumps(attempts_log)}",
        "attempts": attempts_log,
    }


def get_gpu_worker_status(endpoint_url: Optional[str] = None) -> Dict[str, Any]:
    """Probe the local First-Party GPU Worker (`qc_gpu_worker`, default `http://127.0.0.1:8091`)."""
    url = (endpoint_url or os.getenv("QC_GPU_WORKER_URL", "http://127.0.0.1:8091")).rstrip("/")
    is_safe, reason = validate_endpoint_url(url, allow_localhost=True)
    if not is_safe:
        return {"online": False, "endpoint_url": url, "error": reason}
    try:
        with httpx.Client(timeout=2.5) as client:
            resp = client.get(f"{url}/v1/gpu/status")
            if resp.status_code == 200:
                data = resp.json()
                data["online"] = True
                data["endpoint_url"] = url
                return data
            return {"online": False, "endpoint_url": url, "error": f"HTTP {resp.status_code}"}
    except Exception as exc:
        return {"online": False, "endpoint_url": url, "error": str(exc)}


def cancel_gpu_worker_request(request_id: str, endpoint_url: Optional[str] = None) -> Dict[str, Any]:
    """Trigger `<50 ms` hardware token-loop cancellation on `qc_gpu_worker`."""
    import re as _re
    cleaned_id = (request_id or "").strip()
    if not _re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", cleaned_id):
        return {"cancelled": False, "request_id": request_id, "error": "Invalid request_id format."}
    url = (endpoint_url or os.getenv("QC_GPU_WORKER_URL", "http://127.0.0.1:8091")).rstrip("/")
    is_safe, reason = validate_endpoint_url(url, allow_localhost=True)
    if not is_safe:
        return {"cancelled": False, "request_id": cleaned_id, "error": reason}
    try:
        with httpx.Client(timeout=3.0) as client:
            resp = client.post(f"{url}/v1/requests/{cleaned_id}/cancel")
            if resp.status_code == 200:
                return resp.json()
            return {"cancelled": False, "request_id": cleaned_id, "error": f"HTTP {resp.status_code}"}
    except Exception as exc:
        return {"cancelled": False, "request_id": cleaned_id, "error": str(exc)}
