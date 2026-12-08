"""Autonomous Work Mode routes: authenticated + CSRF-protected JSON API (`/api/v1/work/...`) and Web UI (`/work`)."""
from __future__ import annotations

import json
from typing import Any, Callable, Dict, List

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from starlette.concurrency import run_in_threadpool

from app.auth import get_csrf_token, get_current_user, verify_csrf
from app.routes.orchestration import Forbidden, _auth, _body, _err
from app.services.orchestration import compositional_dag as cdag
from app.services.orchestration import work_mode as wm_work
from app.services.orchestration.common import NotFound, OrchestrationError

router = APIRouter(tags=["work"])
templates = Jinja2Templates(directory="app/templates")


async def _do_work(fn: Callable[[], Any], status_code: int = 200) -> JSONResponse:
    try:
        result = await run_in_threadpool(fn)
        return JSONResponse({"ok": True, "result": result}, status_code=status_code)
    except Forbidden as e:
        return _err(403, str(e))
    except NotFound as e:
        return _err(404, str(e))
    except (wm_work.WorkModeError, OrchestrationError) as e:
        return _err(400, str(e))


def _ensure_human_operator(user: str) -> None:
    if user.startswith("node:") or user.startswith("worker:"):
        raise Forbidden("Worker automation tokens cannot create or mutate Work Mode sessions.")


# ---------------------------------------------------------------------------
# 1. JSON REST API (`/api/v1/work/...`)
# ---------------------------------------------------------------------------

@router.get("/api/v1/work/blocks")
async def api_list_work_blocks(request: Request):
    user, bad = await _auth(request, False)
    if bad:
        return bad
    return await _do_work(lambda: {"blocks": cdag.list_step_blocks()})


@router.post("/api/v1/work/dag/compile")
async def api_compile_work_dag(request: Request):
    user, bad = await _auth(request, True)
    if bad:
        return bad
    b = await _body(request)
    return await _do_work(
        lambda: cdag.compile_compositional_dag(
            b.get("dag") if isinstance(b.get("dag"), dict) else b,
            session_autonomy_tier=int(b.get("autonomy_tier", 1)),
            allow_web_access=bool(b.get("allow_web_access", True)),
            allowed_domains=b.get("allowed_domains"),
            workspace_leases=b.get("workspace_leases"),
            max_dag_nodes=int(b.get("max_dag_nodes", 16)),
        )
    )


@router.get("/api/v1/work/sessions")
async def api_list_work_sessions(request: Request):
    user, bad = await _auth(request, False)
    if bad:
        return bad
    return await _do_work(lambda: {"sessions": wm_work.list_work_sessions()})


@router.post("/api/v1/work/sessions", status_code=201)
async def api_create_work_session(request: Request):
    user, bad = await _auth(request, True)
    if bad:
        return bad
    b = await _body(request)

    def go():
        _ensure_human_operator(user)
        sess = wm_work.create_work_session(
            title=str(b.get("title") or ""),
            objective=str(b.get("objective") or ""),
            actor=user,
            autonomy_tier=int(b.get("autonomy_tier", 1)),
            allow_web_access=bool(b.get("allow_web_access", True)),
            allowed_domains=b.get("allowed_domains"),
            workspace_leases=b.get("workspace_leases"),
            watched_urls=b.get("watched_urls"),
            structured_inputs=b.get("structured_inputs"),
            attached_file_ids=b.get("attached_file_ids"),
            explicit_dag=b.get("explicit_dag"),
            use_model_planner=bool(b.get("use_model_planner", False)),
            max_dag_nodes=int(b.get("max_dag_nodes", 16)),
            max_replans=int(b.get("max_replans", 3)),
        )
        if b.get("auto_advance"):
            adv = wm_work.advance_work_session(sess["id"], max_steps=int(b.get("max_steps", 8)), actor=user)
            sess = wm_work.get_work_session(sess["id"])
            sess["initial_advance"] = adv
        return sess

    return await _do_work(go, status_code=201)


@router.get("/api/v1/work/sessions/{session_id}")
async def api_get_work_session(session_id: str, request: Request):
    user, bad = await _auth(request, False)
    if bad:
        return bad
    return await _do_work(lambda: wm_work.get_work_session(session_id))


@router.post("/api/v1/work/sessions/{session_id}/advance")
async def api_advance_work_session(session_id: str, request: Request):
    user, bad = await _auth(request, True)
    if bad:
        return bad
    b = await _body(request)

    def go():
        _ensure_human_operator(user)
        return wm_work.advance_work_session(
            session_id,
            max_steps=int(b.get("max_steps", 8)),
            actor=user,
        )

    return await _do_work(go)


@router.post("/api/v1/work/sessions/{session_id}/scan-changes")
async def api_scan_work_changes(session_id: str, request: Request):
    user, bad = await _auth(request, True)
    if bad:
        return bad
    b = await _body(request)

    def go():
        _ensure_human_operator(user)
        return wm_work.scan_work_session_changes(
            session_id,
            auto_invalidate_downstream=bool(b.get("auto_invalidate_downstream", True)),
        )

    return await _do_work(go)


@router.post("/api/v1/work/sessions/{session_id}/approvals/{approval_id}/decide")
async def api_decide_work_approval(session_id: str, approval_id: str, request: Request):
    user, bad = await _auth(request, True)
    if bad:
        return bad
    b = await _body(request)

    def go():
        _ensure_human_operator(user)
        return wm_work.decide_work_approval(
            session_id,
            approval_id,
            approve=bool(b.get("approve", False)),
            actor=user,
            rationale=str(b.get("rationale") or ""),
        )

    return await _do_work(go)


@router.post("/api/v1/work/sessions/{session_id}/snapshots/{snapshot_id}/rollback")
async def api_rollback_work_snapshot(session_id: str, snapshot_id: str, request: Request):
    user, bad = await _auth(request, True)
    if bad:
        return bad

    def go():
        _ensure_human_operator(user)
        return wm_work.rollback_file_snapshot(session_id, snapshot_id, actor=user)

    return await _do_work(go)


@router.post("/api/v1/work/sessions/{session_id}/pause")
async def api_pause_work_session(session_id: str, request: Request):
    user, bad = await _auth(request, True)
    if bad:
        return bad
    return await _do_work(lambda: (_ensure_human_operator(user), wm_work.set_work_session_pause(session_id, paused=True, actor=user))[1])


@router.post("/api/v1/work/sessions/{session_id}/resume")
async def api_resume_work_session(session_id: str, request: Request):
    user, bad = await _auth(request, True)
    if bad:
        return bad
    return await _do_work(lambda: (_ensure_human_operator(user), wm_work.set_work_session_pause(session_id, paused=False, actor=user))[1])


@router.post("/api/v1/work/sessions/{session_id}/replan")
async def api_replan_work_session(session_id: str, request: Request):
    user, bad = await _auth(request, True)
    if bad:
        return bad
    b = await _body(request)

    def go():
        _ensure_human_operator(user)
        dag_in = b.get("updated_dag") if isinstance(b.get("updated_dag"), dict) else b
        return wm_work.replan_work_session(
            session_id,
            updated_dag=dag_in,
            actor=user,
            reason=str(b.get("reason") or "Operator compositional DAG replan"),
        )

    return await _do_work(go)


# ---------------------------------------------------------------------------
# 2. Browser UI Pages (`/work` & `/work/{session_id}`)
# ---------------------------------------------------------------------------

@router.get("/work", response_class=HTMLResponse)
async def work_index_page(request: Request, error: str = ""):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=303)
    sessions = await run_in_threadpool(wm_work.list_work_sessions)
    blocks = cdag.list_step_blocks()
    alert = {"type": "error", "message": error} if error else None
    return templates.TemplateResponse(
        request,
        "work/index.html",
        {
            "current_user": user,
            "csrf_token": get_csrf_token(request),
            "active_nav": "work",
            "sessions": sessions,
            "blocks": blocks,
            "alert": alert,
        },
    )


@router.post("/work/create")
async def work_create_form(
    request: Request,
    csrf_token: str = Form(""),
    title: str = Form(""),
    objective: str = Form(""),
    workspace_path: str = Form(""),
    workspace_access_mode: str = Form("read_write"),
    watched_urls_text: str = Form(""),
    autonomy_tier: int = Form(1),
    allow_web_access: str = Form("1"),
    use_model_planner: str = Form("0"),
    auto_advance: str = Form("1"),
    explicit_dag_json: str = Form(""),
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=303)
    if not verify_csrf(request, csrf_token):
        return RedirectResponse(url="/work?error=Invalid+CSRF+token", status_code=303)

    leases: List[Dict[str, Any]] = []
    if workspace_path.strip():
        leases.append({"root_path": workspace_path.strip(), "access_mode": workspace_access_mode})

    urls = [ln.strip() for ln in watched_urls_text.splitlines() if ln.strip()]
    explicit_dag = None
    if explicit_dag_json.strip():
        try:
            explicit_dag = json.loads(explicit_dag_json.strip())
        except ValueError as ve:
            from urllib.parse import quote_plus
            return RedirectResponse(url=f"/work?error={quote_plus('Invalid explicit DAG JSON: ' + str(ve))}", status_code=303)

    uploaded_payloads: List[Dict[str, Any]] = []
    try:
        form = await request.form()
        for item in form.getlist("uploaded_files"):
            if hasattr(item, "read") and getattr(item, "filename", None):
                raw_b = await item.read()
                if raw_b:
                    uploaded_payloads.append({
                        "filename": str(item.filename),
                        "content_bytes": raw_b,
                        "mime_type": str(getattr(item, "content_type", "") or "application/octet-stream"),
                    })
    except Exception as exc:  # surface instead of silently launching a session without the attachments (AUD-0019)
        from urllib.parse import quote_plus
        return RedirectResponse(
            url=f"/work?error={quote_plus('Could not read the uploaded files: ' + str(exc))}",
            status_code=303,
        )

    def go():
        from app.services.orchestration import file_ingestion as file_svc

        ingested_ids: List[str] = []
        try:
            for p in uploaded_payloads:
                rec = file_svc.ingest_uploaded_file(
                    p["filename"],
                    p["content_bytes"],
                    mime_type=p["mime_type"],
                    actor=user,
                    bind_working_memory=False,
                )
                ingested_ids.append(rec["id"])

            sess = wm_work.create_work_session(
                title=title,
                objective=objective,
                actor=user,
                autonomy_tier=int(autonomy_tier),
                allow_web_access=(allow_web_access == "1"),
                workspace_leases=leases,
                watched_urls=urls,
                attached_file_ids=ingested_ids,
                explicit_dag=explicit_dag,
                use_model_planner=(use_model_planner == "1"),
            )
        except Exception:
            # Create-or-nothing: do not leave freshly ingested files orphaned in the global workbench (AUD-0020).
            for fid in ingested_ids:
                try:
                    file_svc.delete_ingested_file(fid)
                except Exception:
                    pass
            raise
        if auto_advance == "1":
            wm_work.advance_work_session(sess["id"], max_steps=8, actor=user)
        return sess["id"]

    try:
        sid = await run_in_threadpool(go)
        return RedirectResponse(url=f"/work/{sid}", status_code=303)
    except Exception as exc:
        from urllib.parse import quote_plus
        return RedirectResponse(url=f"/work?error={quote_plus(str(exc))}", status_code=303)


@router.get("/work/{session_id}", response_class=HTMLResponse)
async def work_detail_page(session_id: str, request: Request, msg: str = "", error: str = ""):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=303)
    try:
        sess = await run_in_threadpool(lambda: wm_work.get_work_session(session_id))
    except NotFound:
        return RedirectResponse(url="/work?error=Work+session+not+found", status_code=303)

    alert = None
    if error:
        alert = {"type": "error", "message": error}
    elif msg:
        alert = {"type": "success", "message": msg}

    return templates.TemplateResponse(
        request,
        "work/detail.html",
        {
            "current_user": user,
            "csrf_token": get_csrf_token(request),
            "active_nav": "work",
            "sess": sess,
            "blocks": cdag.list_step_blocks(),
            "alert": alert,
        },
    )


@router.post("/work/{session_id}/advance")
async def work_advance_form(
    session_id: str,
    request: Request,
    csrf_token: str = Form(""),
    max_steps: int = Form(8),
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=303)
    if not verify_csrf(request, csrf_token):
        return RedirectResponse(url=f"/work/{session_id}?error=Invalid+CSRF+token", status_code=303)
    res = await run_in_threadpool(lambda: wm_work.advance_work_session(session_id, max_steps=int(max_steps), actor=user))
    from urllib.parse import quote_plus
    note = f"Executed {len(res['steps_executed'])} step(s); session status: {res['status']}"
    return RedirectResponse(url=f"/work/{session_id}?msg={quote_plus(note)}", status_code=303)


@router.post("/work/{session_id}/scan-changes")
async def work_scan_changes_form(
    session_id: str,
    request: Request,
    csrf_token: str = Form(""),
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=303)
    if not verify_csrf(request, csrf_token):
        return RedirectResponse(url=f"/work/{session_id}?error=Invalid+CSRF+token", status_code=303)
    res = await run_in_threadpool(lambda: wm_work.scan_work_session_changes(session_id, auto_invalidate_downstream=True))
    from urllib.parse import quote_plus
    note = f"Change scan complete: {res['change_count']} delta(s) detected."
    return RedirectResponse(url=f"/work/{session_id}?msg={quote_plus(note)}", status_code=303)


@router.post("/work/{session_id}/approvals/{approval_id}/decide")
async def work_decide_approval_form(
    session_id: str,
    approval_id: str,
    request: Request,
    csrf_token: str = Form(""),
    decision: str = Form("approve"),
    rationale: str = Form(""),
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=303)
    if not verify_csrf(request, csrf_token):
        return RedirectResponse(url=f"/work/{session_id}?error=Invalid+CSRF+token", status_code=303)
    approve = (decision == "approve")
    await run_in_threadpool(
        lambda: wm_work.decide_work_approval(session_id, approval_id, approve=approve, actor=user, rationale=rationale)
    )
    if approve:
        await run_in_threadpool(lambda: wm_work.advance_work_session(session_id, max_steps=8, actor=user))
    from urllib.parse import quote_plus
    note = "Approval granted and execution resumed." if approve else "Approval denied; step blocked."
    return RedirectResponse(url=f"/work/{session_id}?msg={quote_plus(note)}", status_code=303)


@router.post("/work/{session_id}/snapshots/{snapshot_id}/rollback")
async def work_rollback_snapshot_form(
    session_id: str,
    snapshot_id: str,
    request: Request,
    csrf_token: str = Form(""),
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=303)
    if not verify_csrf(request, csrf_token):
        return RedirectResponse(url=f"/work/{session_id}?error=Invalid+CSRF+token", status_code=303)
    res = await run_in_threadpool(lambda: wm_work.rollback_file_snapshot(session_id, snapshot_id, actor=user))
    from urllib.parse import quote_plus
    note = f"Reverted '{res['rel_path']}' ({res.get('action_taken', 'restored')})."
    return RedirectResponse(url=f"/work/{session_id}?msg={quote_plus(note)}", status_code=303)


@router.post("/work/{session_id}/toggle-pause")
async def work_toggle_pause_form(
    session_id: str,
    request: Request,
    csrf_token: str = Form(""),
    pause: str = Form("1"),
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=303)
    if not verify_csrf(request, csrf_token):
        return RedirectResponse(url=f"/work/{session_id}?error=Invalid+CSRF+token", status_code=303)
    is_pause = (pause == "1")
    await run_in_threadpool(lambda: wm_work.set_work_session_pause(session_id, paused=is_pause, actor=user))
    return RedirectResponse(url=f"/work/{session_id}", status_code=303)


@router.post("/work/{session_id}/upload")
async def work_upload_files_form(
    session_id: str,
    request: Request,
    csrf_token: str = Form(""),
    replan_with_files: str = Form("1"),
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=303)
    if not verify_csrf(request, csrf_token):
        return RedirectResponse(url=f"/work/{session_id}?error=Invalid+CSRF+token", status_code=303)

    form = await request.form()
    payloads: List[Dict[str, Any]] = []
    for item in form.getlist("uploaded_files"):
        if hasattr(item, "read") and getattr(item, "filename", None):
            raw_b = await item.read()
            if raw_b:
                payloads.append({
                    "filename": str(item.filename),
                    "content_bytes": raw_b,
                    "mime_type": str(getattr(item, "content_type", "") or "application/octet-stream"),
                })

    from urllib.parse import quote_plus
    if not payloads:
        return RedirectResponse(url=f"/work/{session_id}?error=Please+select+at+least+one+file+to+upload", status_code=303)

    def go():
        from app.services.orchestration import file_ingestion as file_svc

        sess = wm_work.get_work_session(session_id)
        for p in payloads:
            file_svc.ingest_uploaded_file(
                p["filename"],
                p["content_bytes"],
                mime_type=p["mime_type"],
                project_id=sess["project_id"],
                work_session_id=session_id,
                actor=user,
                bind_working_memory=True,
            )
        if replan_with_files == "1" and int(sess["replan_count"]) < int(sess["max_replans"]):
            all_files = [
                file_svc.get_ingested_file(f["id"], include_sections=False, include_tables=True, max_table_rows=5)
                for f in file_svc.list_ingested_files(work_session_id=session_id)
            ]
            new_dag = cdag.synthesize_heuristic_compositional_dag(
                sess["objective"],
                workspace_leases=sess["workspace_leases"],
                watched_urls=[u["url"] for u in sess["watched_urls"]],
                attached_files=all_files,
                allow_web_access=sess["allow_web_access"],
            )
            wm_work.replan_work_session(
                session_id,
                updated_dag=new_dag,
                actor=user,
                reason=f"Attached {len(payloads)} uploaded file(s) to Work session",
            )
        return len(payloads)

    try:
        cnt = await run_in_threadpool(go)
        return RedirectResponse(
            url=f"/work/{session_id}?msg={quote_plus(f'Uploaded and indexed {cnt} file(s) into Working Memory.')}",
            status_code=303,
        )
    except Exception as exc:
        return RedirectResponse(url=f"/work/{session_id}?error={quote_plus(str(exc))}", status_code=303)
