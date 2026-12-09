"""Multi-File Software Studio & AST Mutation-Gated TDD routes (`/api/v1/studio/*` and `/studio`)."""
from __future__ import annotations

import json
from typing import Any, Callable
from urllib.parse import quote_plus

from fastapi import APIRouter, Form, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from starlette.concurrency import run_in_threadpool

from app.auth import get_csrf_token, get_current_user, verify_csrf
from app.routes.orchestration import Forbidden, _auth, _body, _err
from app.services.orchestration import software_studio as studio_svc
from app.services.orchestration import work_mode as wm_work
from app.services.orchestration.common import NotFound, OrchestrationError

router = APIRouter(tags=["studio"])
templates = Jinja2Templates(directory="app/templates")


async def _do_studio(fn: Callable[[], Any], status_code: int = 200) -> JSONResponse:
    try:
        result = await run_in_threadpool(fn)
        return JSONResponse({"ok": True, "result": result}, status_code=status_code)
    except Forbidden as e:
        return _err(403, str(e))
    except NotFound as e:
        return _err(404, str(e))
    except (studio_svc.SoftwareStudioError, wm_work.WorkModeError, OrchestrationError) as e:
        return _err(400, str(e))


def _ensure_human(user: str) -> None:
    if user.startswith("node:") or user.startswith("worker:"):
        raise Forbidden("Worker automation tokens cannot configure or apply Software Studio bundles.")


# ---------------------------------------------------------------------------
# 1. JSON REST API (`/api/v1/studio/...`)
# ---------------------------------------------------------------------------

@router.get("/api/v1/studio/sandbox")
async def api_studio_sandbox_status(request: Request):
    user, bad = await _auth(request, False)
    if bad:
        return bad
    return await _do_studio(lambda: studio_svc.probe_qwen_laptop_sandbox_ready())


@router.get("/api/v1/studio/runs")
async def api_list_studio_runs(request: Request, work_session_id: str = Query("")):
    user, bad = await _auth(request, False)
    if bad:
        return bad
    return await _do_studio(
        lambda: {"runs": studio_svc.list_studio_runs(work_session_id=work_session_id or None)}
    )


@router.post("/api/v1/studio/runs")
async def api_create_studio_run(request: Request):
    user, bad = await _auth(request, True)
    if bad:
        return bad
    b = await _body(request)

    def go():
        _ensure_human(user)
        created = studio_svc.create_studio_run(
            title=str(b.get("title") or ""),
            specification=str(b.get("specification") or ""),
            workspace_root=b.get("workspace_root") or None,
            proposed_files=b.get("proposed_files"),
            unified_diff=b.get("unified_diff") or None,
            project_id=b.get("project_id") or None,
            work_session_id=b.get("work_session_id") or None,
            sandbox_host=str(b.get("sandbox_host") or studio_svc.DEFAULT_QWEN_LAPTOP_HOST),
            min_mutation_score=float(b.get("min_mutation_score", 0.80)),
            max_tdd_iterations=int(b.get("max_tdd_iterations", 3)),
            actor=user,
        )
        if b.get("verify_immediately"):
            return studio_svc.verify_studio_run(
                created["id"],
                auto_repair=bool(b.get("auto_repair", False)),
            )
        return created

    return await _do_studio(go, status_code=201)


@router.get("/api/v1/studio/runs/{run_id}")
async def api_get_studio_run(run_id: str, request: Request):
    user, bad = await _auth(request, False)
    if bad:
        return bad
    return await _do_studio(lambda: studio_svc.get_studio_run(run_id))


@router.post("/api/v1/studio/runs/{run_id}/bundle")
async def api_update_studio_bundle(run_id: str, request: Request):
    user, bad = await _auth(request, True)
    if bad:
        return bad
    b = await _body(request)

    def go():
        _ensure_human(user)
        return studio_svc.update_studio_run_bundle(
            run_id,
            proposed_files=b.get("proposed_files"),
            unified_diff=b.get("unified_diff"),
        )

    return await _do_studio(go)


@router.post("/api/v1/studio/runs/{run_id}/verify")
async def api_verify_studio_run(run_id: str, request: Request):
    user, bad = await _auth(request, True)
    if bad:
        return bad
    b = await _body(request)

    def go():
        _ensure_human(user)
        return studio_svc.verify_studio_run(
            run_id,
            auto_repair=bool(b.get("auto_repair", False)),
            max_mutants=int(b.get("max_mutants") or studio_svc.MAX_MUTANTS_PER_BATCH),
        )

    return await _do_studio(go)


@router.post("/api/v1/studio/runs/{run_id}/apply")
async def api_apply_studio_run(run_id: str, request: Request):
    user, bad = await _auth(request, True)
    if bad:
        return bad
    b = await _body(request)

    def go():
        _ensure_human(user)
        return studio_svc.apply_studio_run_to_workspace(
            run_id,
            workspace_root=b.get("workspace_root") or None,
            actor=user,
        )

    return await _do_studio(go)


@router.post("/api/v1/studio/runs/{run_id}/rollback")
async def api_rollback_studio_run(run_id: str, request: Request):
    user, bad = await _auth(request, True)
    if bad:
        return bad
    return await _do_studio(
        lambda: (_ensure_human(user), studio_svc.rollback_studio_run_from_workspace(run_id, actor=user))[1]
    )


# ---------------------------------------------------------------------------
# 2. Browser UI Pages (`/studio` & `/studio/{run_id}`)
# ---------------------------------------------------------------------------

@router.get("/studio", response_class=HTMLResponse)
async def studio_index_page(request: Request, error: str = "", notice: str = ""):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=303)
    sandbox_probe = await run_in_threadpool(studio_svc.get_qwen_laptop_sandbox_passive_status)
    runs = await run_in_threadpool(studio_svc.list_studio_runs)
    return templates.TemplateResponse(
        request=request,
        name="studio/index.html",
        context={
            "active_nav": "studio",
            "current_user": user,
            "csrf_token": get_csrf_token(request),
            "sandbox_probe": sandbox_probe,
            "runs": runs,
            "error": error,
            "notice": notice,
        },
    )


@router.post("/studio/create")
async def studio_create_form(
    request: Request,
    csrf_token: str = Form(""),
    title: str = Form(...),
    specification: str = Form(""),
    workspace_root: str = Form(""),
    bundle_json: str = Form(""),
    unified_diff: str = Form(""),
    min_mutation_score: float = Form(0.80),
    max_tdd_iterations: int = Form(3),
    verify_immediately: str = Form(""),
    auto_repair: str = Form(""),
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=303)
    if not verify_csrf(request, csrf_token):
        return RedirectResponse(url="/studio?error=" + quote_plus("CSRF token verification failed."), status_code=303)

    def go():
        prop_files = None
        if bundle_json.strip():
            parsed = json.loads(bundle_json.strip())
            prop_files = parsed.get("files") if isinstance(parsed, dict) else parsed
        created = studio_svc.create_studio_run(
            title=title,
            specification=specification,
            workspace_root=workspace_root.strip() or None,
            proposed_files=prop_files,
            unified_diff=unified_diff.strip() or None,
            min_mutation_score=float(min_mutation_score),
            max_tdd_iterations=int(max_tdd_iterations),
            actor=user,
        )
        if verify_immediately:
            return studio_svc.verify_studio_run(created["id"], auto_repair=bool(auto_repair))
        return created

    try:
        res = await run_in_threadpool(go)
        return RedirectResponse(url=f"/studio/{res['id']}", status_code=303)
    except Exception as exc:
        return RedirectResponse(url="/studio?error=" + quote_plus(str(exc)), status_code=303)


@router.get("/studio/{run_id}", response_class=HTMLResponse)
async def studio_detail_page(request: Request, run_id: str, error: str = "", notice: str = ""):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=303)
    try:
        run = await run_in_threadpool(studio_svc.get_studio_run, run_id)
    except NotFound:
        return RedirectResponse(url="/studio?error=" + quote_plus(f"Studio run '{run_id}' not found."), status_code=303)
    sandbox_probe = await run_in_threadpool(studio_svc.get_qwen_laptop_sandbox_passive_status, run["sandbox_host"])
    return templates.TemplateResponse(
        request=request,
        name="studio/detail.html",
        context={
            "active_nav": "studio",
            "current_user": user,
            "csrf_token": get_csrf_token(request),
            "run": run,
            "sandbox_probe": sandbox_probe,
            "error": error,
            "notice": notice,
        },
    )


@router.post("/studio/{run_id}/verify")
async def studio_verify_form(
    request: Request,
    run_id: str,
    csrf_token: str = Form(""),
    auto_repair: str = Form(""),
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=303)
    if not verify_csrf(request, csrf_token):
        return RedirectResponse(url=f"/studio/{run_id}?error=" + quote_plus("CSRF verification failed."), status_code=303)
    try:
        res = await run_in_threadpool(lambda: studio_svc.verify_studio_run(run_id, auto_repair=bool(auto_repair)))
        msg = f"Sandbox verification finished: {res['status']} (tests {res['baseline_tests_passed']}/{res['baseline_tests_run']}, mutation score {res['mutation_score']:.2f})."
        return RedirectResponse(url=f"/studio/{run_id}?notice=" + quote_plus(msg), status_code=303)
    except Exception as exc:
        return RedirectResponse(url=f"/studio/{run_id}?error=" + quote_plus(str(exc)), status_code=303)


@router.post("/studio/{run_id}/apply")
async def studio_apply_form(
    request: Request,
    run_id: str,
    csrf_token: str = Form(""),
    workspace_root: str = Form(""),
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=303)
    if not verify_csrf(request, csrf_token):
        return RedirectResponse(url=f"/studio/{run_id}?error=" + quote_plus("CSRF verification failed."), status_code=303)
    try:
        res = await run_in_threadpool(
            lambda: studio_svc.apply_studio_run_to_workspace(
                run_id,
                workspace_root=workspace_root.strip() or None,
                actor=user,
            )
        )
        return RedirectResponse(
            url=f"/studio/{run_id}?notice=" + quote_plus(f"Applied {res['applied_count']} verified file(s) to {res['workspace_root']}."),
            status_code=303,
        )
    except Exception as exc:
        return RedirectResponse(url=f"/studio/{run_id}?error=" + quote_plus(str(exc)), status_code=303)


@router.post("/studio/{run_id}/rollback")
async def studio_rollback_form(
    request: Request,
    run_id: str,
    csrf_token: str = Form(""),
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=303)
    if not verify_csrf(request, csrf_token):
        return RedirectResponse(url=f"/studio/{run_id}?error=" + quote_plus("CSRF verification failed."), status_code=303)
    try:
        res = await run_in_threadpool(lambda: studio_svc.rollback_studio_run_from_workspace(run_id, actor=user))
        return RedirectResponse(
            url=f"/studio/{run_id}?notice=" + quote_plus(f"Rolled back workspace changes (restored={len(res['restored_files'])}, removed={len(res['removed_files'])})."),
            status_code=303,
        )
    except Exception as exc:
        return RedirectResponse(url=f"/studio/{run_id}?error=" + quote_plus(str(exc)), status_code=303)
