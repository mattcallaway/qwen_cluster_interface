"""Topic-Agnostic Standing Watch routes: authenticated + CSRF-protected JSON API (`/api/v1/watches/...`) and Web UI (`/watches`)."""
from __future__ import annotations

from typing import Any, Callable, Dict
from urllib.parse import quote_plus

from fastapi import APIRouter, Form, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from starlette.concurrency import run_in_threadpool

from app.auth import get_csrf_token, get_current_user, verify_csrf
from app.routes.orchestration import Forbidden, _auth, _body, _err
from app.services.orchestration import standing_watch as sw_svc
from app.services.orchestration import work_mode as wm_work
from app.services.orchestration.common import NotFound, OrchestrationError

router = APIRouter(tags=["watches"])
templates = Jinja2Templates(directory="app/templates")


async def _do_watch(fn: Callable[[], Any], status_code: int = 200) -> JSONResponse:
    try:
        result = await run_in_threadpool(fn)
        return JSONResponse({"ok": True, "result": result}, status_code=status_code)
    except Forbidden as e:
        return _err(403, str(e))
    except NotFound as e:
        return _err(404, str(e))
    except (sw_svc.StandingWatchError, wm_work.WorkModeError, OrchestrationError) as e:
        return _err(400, str(e))


def _ensure_human(user: str) -> None:
    if user.startswith("node:") or user.startswith("worker:"):
        raise Forbidden("Worker automation tokens cannot configure or mutate Standing Watches.")


# ---------------------------------------------------------------------------
# 1. JSON REST API (`/api/v1/watches/...`)
# ---------------------------------------------------------------------------

@router.get("/api/v1/watches/presets")
async def api_list_watch_presets(request: Request):
    user, bad = await _auth(request, False)
    if bad:
        return bad
    return await _do_watch(lambda: {"presets": sw_svc.list_watch_presets()})


@router.get("/api/v1/watches/topics")
async def api_list_watch_topics(request: Request):
    user, bad = await _auth(request, False)
    if bad:
        return bad
    return await _do_watch(lambda: {"topics": sw_svc.list_configured_topics()})


@router.get("/api/v1/watches/sentinels")
async def api_list_watch_sentinels(request: Request):
    user, bad = await _auth(request, False)
    if bad:
        return bad
    return await _do_watch(lambda: {"sentinels": sw_svc.list_available_linux_sentinels()})


@router.get("/api/v1/watches/alerts")
async def api_list_watch_alerts(
    request: Request,
    unacknowledged_only: bool = Query(False),
    topic: str = Query(""),
):
    user, bad = await _auth(request, False)
    if bad:
        return bad
    return await _do_watch(
        lambda: {
            "alerts": sw_svc.list_watch_alerts(
                unacknowledged_only=unacknowledged_only,
                topic_category=topic or None,
            )
        }
    )


@router.post("/api/v1/watches/alerts/{alert_id}/acknowledge")
async def api_ack_watch_alert(alert_id: str, request: Request):
    user, bad = await _auth(request, True)
    if bad:
        return bad
    return await _do_watch(lambda: (_ensure_human(user), sw_svc.acknowledge_watch_alert(alert_id, actor=user))[1])


@router.get("/api/v1/watches")
async def api_list_watches(request: Request, topic: str = Query(""), enabled_only: bool = Query(False)):
    user, bad = await _auth(request, False)
    if bad:
        return bad
    return await _do_watch(
        lambda: {
            "watches": sw_svc.list_standing_watches(
                topic_category=topic or None,
                enabled_only=enabled_only,
            )
        }
    )


@router.post("/api/v1/watches", status_code=201)
async def api_create_watch(request: Request):
    user, bad = await _auth(request, True)
    if bad:
        return bad
    b = await _body(request)

    def go():
        _ensure_human(user)
        created = sw_svc.create_standing_watch(
            name=str(b.get("name") or ""),
            target_kind=str(b.get("target_kind") or "https_url"),
            target_ref=str(b.get("target_ref") or ""),
            topic_category=str(b.get("topic_category") or "general"),
            topic_tags=b.get("topic_tags"),
            description=str(b.get("description") or ""),
            diff_strategy=b.get("diff_strategy"),
            selector_expr=str(b.get("selector_expr") or ""),
            cadence_seconds=int(b.get("cadence_seconds") or 3600),
            quiet_hours=b.get("quiet_hours"),
            daily_check_budget=int(b.get("daily_check_budget") or 48),
            execution_route=str(b.get("execution_route") or "prefer_linux_sentinel"),
            on_change_action=str(b.get("on_change_action") or "publish_verified_alert"),
            linked_work_session_id=b.get("linked_work_session_id"),
            work_template=b.get("work_template"),
            max_consecutive_failures=int(b.get("max_consecutive_failures") or 5),
            actor=user,
        )
        if b.get("check_immediately"):
            chk = sw_svc.check_standing_watch(created["id"], force=True)
            created = sw_svc.get_standing_watch(created["id"])
            created["initial_check"] = chk
        return created

    return await _do_watch(go, status_code=201)


@router.get("/api/v1/watches/{watch_id}")
async def api_get_watch(watch_id: str, request: Request):
    user, bad = await _auth(request, False)
    if bad:
        return bad
    return await _do_watch(lambda: sw_svc.get_standing_watch(watch_id))


@router.patch("/api/v1/watches/{watch_id}")
async def api_update_watch(watch_id: str, request: Request):
    user, bad = await _auth(request, True)
    if bad:
        return bad
    b = await _body(request)
    return await _do_watch(lambda: (_ensure_human(user), sw_svc.update_standing_watch(watch_id, b, actor=user))[1])


@router.delete("/api/v1/watches/{watch_id}")
async def api_delete_watch(watch_id: str, request: Request):
    user, bad = await _auth(request, True)
    if bad:
        return bad
    return await _do_watch(lambda: (_ensure_human(user), sw_svc.delete_standing_watch(watch_id))[1])


@router.post("/api/v1/watches/{watch_id}/check")
async def api_check_watch_now(watch_id: str, request: Request):
    user, bad = await _auth(request, True)
    if bad:
        return bad
    return await _do_watch(lambda: (_ensure_human(user), sw_svc.check_standing_watch(watch_id, force=True))[1])


@router.post("/api/v1/watches/tick")
async def api_tick_due_watches(request: Request):
    user, bad = await _auth(request, True)
    if bad:
        return bad
    b = await _body(request)
    return await _do_watch(
        lambda: (_ensure_human(user), {"results": sw_svc.tick_due_standing_watches(max_watches=int(b.get("max_watches", 4)))})[1]
    )


# ---------------------------------------------------------------------------
# 2. Browser UI Pages (`/watches` & `/watches/{watch_id}`)
# ---------------------------------------------------------------------------

@router.get("/watches", response_class=HTMLResponse)
async def watches_index_page(request: Request, topic: str = "", link_work: str = "", msg: str = "", error: str = ""):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=303)

    def _load():
        return {
            "watches": sw_svc.list_standing_watches(topic_category=topic or None),
            "topics": sw_svc.list_configured_topics(),
            "presets": sw_svc.list_watch_presets(),
            "sentinels": sw_svc.list_available_linux_sentinels(),
            "alerts": sw_svc.list_watch_alerts(unacknowledged_only=False, topic_category=topic or None, limit=15),
            "work_sessions": wm_work.list_work_sessions(limit=25),
        }

    data = await run_in_threadpool(_load)
    alert_banner = {"type": "error", "message": error} if error else ({"type": "success", "message": msg} if msg else None)

    return templates.TemplateResponse(
        request,
        "watches/index.html",
        {
            "current_user": user,
            "csrf_token": get_csrf_token(request),
            "active_nav": "watches",
            "selected_topic": topic,
            "preselected_work_id": link_work.strip(),
            "alert": alert_banner,
            **data,
        },
    )


@router.post("/watches/create")
async def watches_create_form(
    request: Request,
    csrf_token: str = Form(""),
    name: str = Form(""),
    topic_category: str = Form("general"),
    topic_tags_csv: str = Form(""),
    description: str = Form(""),
    target_kind: str = Form("https_url"),
    target_ref: str = Form(""),
    diff_strategy: str = Form("extracted_text_sha256"),
    selector_expr: str = Form(""),
    cadence_seconds: int = Form(3600),
    daily_check_budget: int = Form(48),
    execution_route: str = Form("prefer_linux_sentinel"),
    on_change_action: str = Form("publish_verified_alert"),
    linked_work_session_id: str = Form(""),
    check_immediately: str = Form("1"),
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=303)
    if not verify_csrf(request, csrf_token):
        return RedirectResponse(url="/watches?error=Invalid+CSRF+token", status_code=303)

    tags = [t.strip() for t in topic_tags_csv.split(",") if t.strip()]

    def go():
        created = sw_svc.create_standing_watch(
            name=name,
            target_kind=target_kind,
            target_ref=target_ref,
            topic_category=topic_category,
            topic_tags=tags,
            description=description,
            diff_strategy=diff_strategy,
            selector_expr=selector_expr,
            cadence_seconds=int(cadence_seconds),
            daily_check_budget=int(daily_check_budget),
            execution_route=execution_route,
            on_change_action=on_change_action,
            linked_work_session_id=linked_work_session_id.strip() or None,
            actor=user,
        )
        if check_immediately == "1":
            sw_svc.check_standing_watch(created["id"], force=True)
        return created["id"]

    try:
        wid = await run_in_threadpool(go)
        return RedirectResponse(url=f"/watches/{wid}?msg=Standing+Watch+created", status_code=303)
    except Exception as exc:
        return RedirectResponse(url=f"/watches?error={quote_plus(str(exc))}", status_code=303)


@router.get("/watches/{watch_id}", response_class=HTMLResponse)
async def watches_detail_page(watch_id: str, request: Request, msg: str = "", error: str = ""):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=303)
    try:
        data = await run_in_threadpool(
            lambda: {
                "watch": sw_svc.get_standing_watch(watch_id),
                "work_sessions": wm_work.list_work_sessions(limit=25),
            }
        )
    except NotFound:
        return RedirectResponse(url="/watches?error=Standing+Watch+not+found", status_code=303)

    alert_banner = {"type": "error", "message": error} if error else ({"type": "success", "message": msg} if msg else None)
    return templates.TemplateResponse(
        request,
        "watches/detail.html",
        {
            "current_user": user,
            "csrf_token": get_csrf_token(request),
            "active_nav": "watches",
            "alert": alert_banner,
            **data,
        },
    )


@router.post("/watches/{watch_id}/check")
async def watches_check_form(watch_id: str, request: Request, csrf_token: str = Form("")):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=303)
    if not verify_csrf(request, csrf_token):
        return RedirectResponse(url=f"/watches/{watch_id}?error=Invalid+CSRF+token", status_code=303)

    res = await run_in_threadpool(lambda: sw_svc.check_standing_watch(watch_id, force=True))
    if res.get("error"):
        return RedirectResponse(url=f"/watches/{watch_id}?error={quote_plus(res['error'])}", status_code=303)
    note = f"Check complete ({res['outcome']}); GPU woken: {'Yes' if res.get('gpu_woken') else 'No (filtered at hash layer)'}."
    return RedirectResponse(url=f"/watches/{watch_id}?msg={quote_plus(note)}", status_code=303)


@router.post("/watches/{watch_id}/update")
async def watches_update_form(
    watch_id: str,
    request: Request,
    csrf_token: str = Form(""),
    name: str = Form(""),
    topic_category: str = Form("general"),
    target_kind: str = Form("https_url"),
    target_ref: str = Form(""),
    diff_strategy: str = Form("extracted_text_sha256"),
    selector_expr: str = Form(""),
    cadence_seconds: int = Form(3600),
    daily_check_budget: int = Form(48),
    execution_route: str = Form("prefer_linux_sentinel"),
    on_change_action: str = Form("publish_verified_alert"),
    linked_work_session_id: str = Form(""),
    enabled: str = Form("1"),
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=303)
    if not verify_csrf(request, csrf_token):
        return RedirectResponse(url=f"/watches/{watch_id}?error=Invalid+CSRF+token", status_code=303)

    try:
        await run_in_threadpool(
            lambda: sw_svc.update_standing_watch(
                watch_id,
                {
                    "name": name,
                    "topic_category": topic_category,
                    "target_kind": target_kind,
                    "target_ref": target_ref,
                    "diff_strategy": diff_strategy,
                    "selector_expr": selector_expr,
                    "cadence_seconds": int(cadence_seconds),
                    "daily_check_budget": int(daily_check_budget),
                    "execution_route": execution_route,
                    "on_change_action": on_change_action,
                    "linked_work_session_id": linked_work_session_id.strip() or None,
                    "enabled": (enabled == "1"),
                },
                actor=user,
            )
        )
        return RedirectResponse(url=f"/watches/{watch_id}?msg=Configuration+updated", status_code=303)
    except Exception as exc:
        return RedirectResponse(url=f"/watches/{watch_id}?error={quote_plus(str(exc))}", status_code=303)


@router.post("/watches/{watch_id}/delete")
async def watches_delete_form(watch_id: str, request: Request, csrf_token: str = Form("")):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=303)
    if not verify_csrf(request, csrf_token):
        return RedirectResponse(url=f"/watches/{watch_id}?error=Invalid+CSRF+token", status_code=303)
    await run_in_threadpool(lambda: sw_svc.delete_standing_watch(watch_id))
    return RedirectResponse(url="/watches?msg=Standing+Watch+deleted", status_code=303)


@router.post("/watches/alerts/{alert_id}/acknowledge")
async def watches_ack_alert_form(
    alert_id: str,
    request: Request,
    csrf_token: str = Form(""),
    redirect_to: str = Form("/watches"),
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=303)
    if not verify_csrf(request, csrf_token):
        return RedirectResponse(url="/watches?error=Invalid+CSRF+token", status_code=303)
    await run_in_threadpool(lambda: sw_svc.acknowledge_watch_alert(alert_id, actor=user))
    safe_target = redirect_to if redirect_to.startswith("/watches") else "/watches"
    return RedirectResponse(url=safe_target, status_code=303)
