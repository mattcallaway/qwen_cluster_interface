from typing import Optional, List
from fastapi import APIRouter, Request, Form, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from app.auth import get_current_user, get_csrf_token, verify_csrf
from app.services.inference import (
    get_all_backends,
    register_inference_backend,
    test_inference_endpoint,
    update_backend_status,
    update_backend_tier_priority,
    get_all_distributed_groups,
    get_distributed_group_by_id,
    create_distributed_group,
    generate_distributed_launch_command,
    get_benchmarks,
    add_benchmark_result,
    get_paged_kv_metrics,
    get_gpu_worker_status,
    cancel_gpu_worker_request,
)
from app.services.pipeline_parallel.topology import get_active_pipeline_topologies
from app.services.machine_registry import get_all_machines, get_machine_by_id

router = APIRouter(tags=["inference"])
templates = Jinja2Templates(directory="app/templates")

@router.get("/inference", response_class=HTMLResponse)
def inference_index(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=status.HTTP_302_FOUND)

    backends = get_all_backends()
    groups = get_all_distributed_groups()
    benchmarks = get_benchmarks()
    machines = get_all_machines()
    paged_kv_metrics = get_paged_kv_metrics()
    pipeline_topologies = get_active_pipeline_topologies()
    gpu_worker_status = get_gpu_worker_status()

    return templates.TemplateResponse(request=request, name="inference/index.html", context={
        "active_nav": "inference",
        "current_user": user,
        "csrf_token": get_csrf_token(request),
        "backends": backends,
        "distributed_groups": groups,
        "benchmarks": benchmarks,
        "machines": machines,
        "paged_kv_metrics": paged_kv_metrics,
        "pipeline_topologies": pipeline_topologies,
        "gpu_worker_status": gpu_worker_status,
    })

@router.post("/inference/backends/add")
async def add_backend(
    request: Request,
    csrf_token: str = Form(...),
    name: str = Form(...),
    backend_type: str = Form(...),
    endpoint_url: str = Form(...),
    api_key: Optional[str] = Form(None)
):
    user = get_current_user(request)
    if not user or not verify_csrf(request, csrf_token):
        return RedirectResponse(url="/inference", status_code=status.HTTP_302_FOUND)

    try:
        backend = register_inference_backend(
            name=name,
            backend_type=backend_type,
            endpoint_url=endpoint_url,
            api_key=api_key
        )
    except ValueError:
        from fastapi import HTTPException
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Inference endpoint URL rejected by security policy.")

    # Immediately verify endpoint
    is_ready, model_name, err = await test_inference_endpoint(backend_type, endpoint_url, api_key)
    if is_ready:
        update_backend_status(backend["id"], "ready", model_name=model_name)
    else:
        update_backend_status(backend["id"], "error", error_details=err)

    return RedirectResponse(url="/inference", status_code=status.HTTP_302_FOUND)

@router.post("/inference/backends/{backend_id}/test")
async def test_backend(request: Request, backend_id: str, csrf_token: str = Form(...)):
    user = get_current_user(request)
    if not user or not verify_csrf(request, csrf_token):
        return RedirectResponse(url="/inference", status_code=status.HTTP_302_FOUND)

    backends = get_all_backends()
    target = next((b for b in backends if b["id"] == backend_id), None)
    if target:
        is_ready, model_name, err = await test_inference_endpoint(
            target["backend_type"], target["endpoint_url"], target.get("api_key")
        )
        if is_ready:
            update_backend_status(backend_id, "ready", model_name=model_name)
        else:
            update_backend_status(backend_id, "error", error_details=err)

    return RedirectResponse(url="/inference", status_code=status.HTTP_302_FOUND)

@router.post("/inference/backends/{backend_id}/configure")
def configure_backend(
    request: Request,
    backend_id: str,
    csrf_token: str = Form(...),
    tier: str = Form(...),
    priority: int = Form(...),
    is_active: int = Form(1),
    timeout_seconds: float = Form(30.0),
    description: Optional[str] = Form("")
):
    user = get_current_user(request)
    if not user or not verify_csrf(request, csrf_token):
        return RedirectResponse(url="/inference", status_code=status.HTTP_302_FOUND)

    update_backend_tier_priority(
        backend_id=backend_id,
        tier=tier,
        priority=priority,
        is_active=is_active,
        timeout_seconds=timeout_seconds,
        description=description or ""
    )
    return RedirectResponse(url="/inference", status_code=status.HTTP_302_FOUND)

@router.post("/inference/groups/create")
def create_group(
    request: Request,
    csrf_token: str = Form(...),
    name: str = Form(...),
    coordinator_machine_id: str = Form(...),
    model_file: str = Form(...),
    rpc_endpoints_raw: str = Form(...),
    backend_type: str = Form("llama_cpp_rpc"),
    context_window: int = Form(4096),
    runtime_parameters: Optional[str] = Form(""),
    notes: Optional[str] = Form("")
):
    user = get_current_user(request)
    if not user or not verify_csrf(request, csrf_token):
        return RedirectResponse(url="/inference", status_code=status.HTTP_302_FOUND)

    rpc_list = [ep.strip() for ep in rpc_endpoints_raw.split(",") if ep.strip()]
    group_id = create_distributed_group(
        name=name,
        coordinator_machine_id=coordinator_machine_id,
        model_file=model_file,
        rpc_endpoints=rpc_list,
        context_window=context_window,
        runtime_parameters=runtime_parameters or "",
        notes=notes or "",
        backend_type=backend_type,
    )
    return RedirectResponse(url=f"/inference/groups/{group_id}", status_code=status.HTTP_302_FOUND)

@router.get("/inference/groups/{group_id}", response_class=HTMLResponse)
def view_group(request: Request, group_id: str):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=status.HTTP_302_FOUND)

    group = get_distributed_group_by_id(group_id)
    if not group:
        return RedirectResponse(url="/inference", status_code=status.HTTP_302_FOUND)

    coordinator = get_machine_by_id(group["coordinator_machine_id"])
    launch_command = generate_distributed_launch_command(group)

    return templates.TemplateResponse(request=request, name="inference/group_detail.html", context={
        "active_nav": "inference",
        "current_user": user,
        "csrf_token": get_csrf_token(request),
        "group": group,
        "coordinator": coordinator,
        "launch_command": launch_command
    })

@router.post("/inference/benchmarks/add")
def record_benchmark(
    request: Request,
    csrf_token: str = Form(...),
    model_name: str = Form(...),
    quantization: str = Form(...),
    machines_involved: str = Form(...),
    gen_tokens_sec: float = Form(...),
    prompt_tokens_sec: float = Form(...),
    memory_usage_mb: Optional[float] = Form(None),
    notes: Optional[str] = Form("")
):
    user = get_current_user(request)
    if not user or not verify_csrf(request, csrf_token):
        return RedirectResponse(url="/inference", status_code=status.HTTP_302_FOUND)

    add_benchmark_result(
        group_or_backend_name="Manual Entry",
        model_name=model_name,
        quantization=quantization,
        context_length=4096,
        machines_involved=machines_involved,
        prompt_tokens_sec=prompt_tokens_sec,
        gen_tokens_sec=gen_tokens_sec,
        memory_usage_mb=memory_usage_mb,
        notes=notes or ""
    )
    return RedirectResponse(url="/inference", status_code=status.HTTP_302_FOUND)


# ---------------------------------------------------------------------------
# Increment 17: Paged KV & Pipeline Parallelism API & Widget Endpoints
# ---------------------------------------------------------------------------

def _require_inference_api_auth(request: Request) -> str:
    from fastapi import HTTPException
    auth_hdr = request.headers.get("Authorization", "")
    if auth_hdr.startswith("Bearer "):
        from app.auth import verify_bearer_token
        tok = auth_hdr[7:].strip()
        user, rate_limited = verify_bearer_token(request, tok, recognize_worker_tokens=True)
        if rate_limited:
            raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Too many failed Bearer authentication attempts.")
        if user and (user.startswith("node:") or user.startswith("worker:")):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Worker automation tokens cannot access inference management APIs.")
        if user:
            return user if isinstance(user, str) else user.get("username", "user")
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")
    return user if isinstance(user, str) else user.get("username", "user")


@router.get("/api/v1/inference/paged-kv/metrics")
def api_paged_kv_metrics(request: Request):
    """Returns real-time Paged KV virtual memory statistics and prefix hit rates."""
    _require_inference_api_auth(request)
    return get_paged_kv_metrics()


@router.get("/api/v1/inference/pipeline/stages")
def api_pipeline_stages(request: Request):
    """Returns active cluster pipeline topologies, stage slices, and latency baselines."""
    _require_inference_api_auth(request)
    return get_active_pipeline_topologies()


@router.get("/api/v1/inference/gpu-worker/status")
def api_gpu_worker_status(request: Request):
    """Returns live First-Party GPU Worker (`qc_gpu_worker`) VRAM plan, 16-token Radix CUDA reuse, and cancel metrics."""
    _require_inference_api_auth(request)
    return get_gpu_worker_status()


@router.post("/api/v1/inference/gpu-worker/cancel/{request_id}")
def api_gpu_worker_cancel(request_id: str, request: Request):
    """Triggers `<50 ms` hardware token-loop cancellation on `qc_gpu_worker`."""
    _require_inference_api_auth(request)
    if "qc_session" in request.cookies and not request.headers.get("Authorization"):
        csrf = request.headers.get("X-CSRF-Token", "")
        if not verify_csrf(request, csrf):
            from fastapi import HTTPException
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="CSRF token verification failed.")
    return cancel_gpu_worker_request(request_id)


@router.get("/inference/paged-kv/widget", response_class=HTMLResponse)
def paged_kv_widget(request: Request):
    """HTML partial for live-updating Paged KV metrics widget via HTMX."""
    _require_inference_api_auth(request)
    metrics = get_paged_kv_metrics()
    return templates.TemplateResponse(request=request, name="inference/paged_kv_widget.html", context={
        "paged_kv_metrics": metrics
    })


@router.get("/inference/pipeline/widget", response_class=HTMLResponse)
def pipeline_widget(request: Request):
    """HTML partial for live-updating Pipeline Parallelism Topology widget via HTMX."""
    _require_inference_api_auth(request)
    topologies = get_active_pipeline_topologies()
    return templates.TemplateResponse(request=request, name="inference/pipeline_widget.html", context={
        "pipeline_topologies": topologies
    })

