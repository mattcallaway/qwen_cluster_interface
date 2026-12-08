"""Multi-Format File Upload, Structured Reader, Comparison & Working-Memory Reasoning Routes (Increment 24)."""
from __future__ import annotations

import base64
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import quote_plus

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from starlette.concurrency import run_in_threadpool

from app.auth import get_csrf_token, get_current_user, verify_csrf
from app.routes.orchestration import Forbidden, _auth, _body, _err
from app.services import projects as proj_svc
from app.services.orchestration import file_ingestion as file_svc
from app.services.orchestration import work_mode as wm_work
from app.services.orchestration.common import NotFound, OrchestrationError

router = APIRouter(tags=["files"])
templates = Jinja2Templates(directory="app/templates")


async def _do_files(fn: Callable[[], Any], status_code: int = 200) -> JSONResponse:
    try:
        result = await run_in_threadpool(fn)
        return JSONResponse({"ok": True, "result": result}, status_code=status_code)
    except Forbidden as e:
        return _err(403, str(e))
    except NotFound as e:
        return _err(404, str(e))
    except (file_svc.FileIngestionError, OrchestrationError) as e:
        return _err(400, str(e))


def _ensure_human_operator(user: str) -> None:
    if user.startswith("node:") or user.startswith("worker:"):
        raise Forbidden("Worker automation tokens cannot upload or delete operator files.")


# ---------------------------------------------------------------------------
# 1. JSON REST API (`/api/v1/files/*`)
# ---------------------------------------------------------------------------

@router.get("/api/v1/files")
async def api_list_files(
    request: Request,
    project_id: Optional[str] = None,
    work_session_id: Optional[str] = None,
    limit: int = 100,
):
    user, bad = await _auth(request, False)
    if bad:
        return bad
    return await _do_files(
        lambda: {
            "files": file_svc.list_ingested_files(
                project_id=project_id,
                work_session_id=work_session_id,
                limit=int(limit),
            ),
            "supported_extensions": list(file_svc.SUPPORTED_EXTENSIONS),
        }
    )


@router.post("/api/v1/files/upload", status_code=201)
async def api_upload_files(request: Request):
    """Accept either `multipart/form-data` (`files` field) or JSON (`filename` + `content_base64`)."""
    user, bad = await _auth(request, True)
    if bad:
        return bad
    try:
        _ensure_human_operator(user)
    except Forbidden as fe:
        return _err(403, str(fe))

    ct = (request.headers.get("content-type") or "").lower()
    uploaded_payloads: List[Dict[str, Any]] = []
    project_id: Optional[str] = None
    work_session_id: Optional[str] = None

    if "multipart/form-data" in ct:
        form = await request.form()
        project_id = str(form.get("project_id") or "").strip() or None
        work_session_id = str(form.get("work_session_id") or "").strip() or None
        raw_items = list(form.getlist("files")) + list(form.getlist("file"))
        for item in raw_items:
            if hasattr(item, "read") and getattr(item, "filename", None):
                data = await item.read()
                if data:
                    uploaded_payloads.append({
                        "filename": str(item.filename),
                        "content_bytes": data,
                        "mime_type": str(getattr(item, "content_type", "") or "application/octet-stream"),
                    })
    else:
        b = await _body(request)
        project_id = str(b.get("project_id") or "").strip() or None
        work_session_id = str(b.get("work_session_id") or "").strip() or None
        items = b.get("files") if isinstance(b.get("files"), list) else [b]
        for it in items:
            if not isinstance(it, dict):
                continue
            fname = str(it.get("filename") or "").strip()
            if not fname:
                continue
            if "content_base64" in it:
                try:
                    raw = base64.b64decode(str(it["content_base64"]), validate=True)
                except Exception as exc:
                    return _err(400, f"Invalid base64 content for '{fname}': {exc}")
            elif "content_text" in it:
                raw = str(it["content_text"]).encode("utf-8")
            else:
                return _err(400, f"File entry '{fname}' must include 'content_base64' or 'content_text'.")
            uploaded_payloads.append({
                "filename": fname,
                "content_bytes": raw,
                "mime_type": str(it.get("mime_type") or "application/octet-stream"),
            })

    if not uploaded_payloads:
        return _err(400, "No non-empty files supplied for upload.")

    def go():
        results = []
        for p in uploaded_payloads:
            rec = file_svc.ingest_uploaded_file(
                p["filename"],
                p["content_bytes"],
                mime_type=p["mime_type"],
                project_id=project_id,
                work_session_id=work_session_id,
                actor=user,
                bind_working_memory=True,
            )
            results.append(rec)
        return {"uploaded_count": len(results), "files": results}

    return await _do_files(go, status_code=201)


@router.get("/api/v1/files/{file_id}")
async def api_get_file(file_id: str, request: Request, max_table_rows: int = 500):
    user, bad = await _auth(request, False)
    if bad:
        return bad
    return await _do_files(
        lambda: file_svc.get_ingested_file(
            file_id,
            include_sections=True,
            include_tables=True,
            max_table_rows=int(max_table_rows),
        )
    )


@router.delete("/api/v1/files/{file_id}")
async def api_delete_file(file_id: str, request: Request):
    user, bad = await _auth(request, True)
    if bad:
        return bad
    return await _do_files(lambda: (_ensure_human_operator(user), file_svc.delete_ingested_file(file_id))[1])


@router.post("/api/v1/files/compare")
async def api_compare_files(request: Request):
    user, bad = await _auth(request, True)
    if bad:
        return bad
    b = await _body(request)
    return await _do_files(
        lambda: file_svc.compare_ingested_files(
            b.get("file_ids") if isinstance(b.get("file_ids"), list) else [],
            focus_prompt=str(b.get("focus_prompt") or ""),
            use_gpu_reasoning=bool(b.get("use_gpu_reasoning", False)),
        )
    )


@router.post("/api/v1/files/ask")
async def api_ask_over_files(request: Request):
    user, bad = await _auth(request, True)
    if bad:
        return bad
    b = await _body(request)
    return await _do_files(
        lambda: file_svc.ask_qwen_over_files(
            b.get("file_ids") if isinstance(b.get("file_ids"), list) else [],
            question=str(b.get("question") or ""),
            max_tokens=int(b.get("max_tokens") or 750),
        )
    )


# ---------------------------------------------------------------------------
# 2. Browser Workbench (`/files` & `/files/{file_id}`)
# ---------------------------------------------------------------------------

@router.get("/files", response_class=HTMLResponse)
async def files_index_page(
    request: Request,
    project_id: str = "",
    work_session_id: str = "",
    msg: str = "",
    error: str = "",
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=303)

    def load_data():
        return {
            "files": file_svc.list_ingested_files(
                project_id=project_id or None,
                work_session_id=work_session_id or None,
                limit=100,
            ),
            "projects": proj_svc.list_projects(),
            "work_sessions": wm_work.list_work_sessions(limit=40),
        }

    data = await run_in_threadpool(load_data)
    alert = {"type": "error", "message": error} if error else ({"type": "success", "message": msg} if msg else None)
    return templates.TemplateResponse(
        request,
        "files/index.html",
        {
            "current_user": user,
            "csrf_token": get_csrf_token(request),
            "active_nav": "files",
            "files": data["files"],
            "projects": data["projects"],
            "work_sessions": data["work_sessions"],
            "filter_project_id": project_id,
            "filter_work_session_id": work_session_id,
            "supported_extensions": file_svc.SUPPORTED_EXTENSIONS,
            "analysis_result": None,
            "comparison_result": None,
            "selected_ids": [],
            "alert": alert,
        },
    )


@router.post("/files/upload")
async def files_upload_form(
    request: Request,
    csrf_token: str = Form(""),
    project_id: str = Form(""),
    work_session_id: str = Form(""),
    files: List[UploadFile] = File(default=[]),
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=303)
    if not verify_csrf(request, csrf_token):
        return RedirectResponse(url="/files?error=Invalid+CSRF+token", status_code=303)

    payloads: List[Dict[str, Any]] = []
    for uf in files:
        if uf and uf.filename:
            raw = await uf.read()
            if raw:
                payloads.append({
                    "filename": uf.filename,
                    "content_bytes": raw,
                    "mime_type": uf.content_type or "application/octet-stream",
                })

    if not payloads:
        return RedirectResponse(url="/files?error=Please+select+at+least+one+non-empty+file", status_code=303)

    def go():
        ingested = []
        for p in payloads:
            rec = file_svc.ingest_uploaded_file(
                p["filename"],
                p["content_bytes"],
                mime_type=p["mime_type"],
                project_id=project_id.strip() or None,
                work_session_id=work_session_id.strip() or None,
                actor=user,
                bind_working_memory=True,
            )
            ingested.append(rec)
        return ingested

    try:
        ingested = await run_in_threadpool(go)
        if len(ingested) == 1:
            return RedirectResponse(
                url=f"/files/{ingested[0]['id']}?msg={quote_plus('Uploaded and parsed ' + ingested[0]['original_filename'])}",
                status_code=303,
            )
        note = f"Uploaded and indexed {len(ingested)} files into Working Memory."
        return RedirectResponse(url=f"/files?msg={quote_plus(note)}", status_code=303)
    except Exception as exc:
        return RedirectResponse(url=f"/files?error={quote_plus(str(exc))}", status_code=303)


@router.post("/files/analyze", response_class=HTMLResponse)
async def files_analyze_or_compare_form(
    request: Request,
    csrf_token: str = Form(""),
    action_mode: str = Form("ask"),
    prompt: str = Form(""),
    file_ids: List[str] = Form(default=[]),
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=303)
    if not verify_csrf(request, csrf_token):
        return RedirectResponse(url="/files?error=Invalid+CSRF+token", status_code=303)

    clean_ids = [fid.strip() for fid in file_ids if fid.strip()]
    if not clean_ids:
        return RedirectResponse(url="/files?error=Select+at+least+one+file+from+the+table+below", status_code=303)

    if action_mode == "launch_work":
        obj = prompt.strip() or "Read, analyze, and synthesize a verified deliverable from the uploaded files."

        def launch_go():
            sess = wm_work.create_work_session(
                title=f"File Analysis ({len(clean_ids)} file(s))",
                objective=obj,
                actor=user,
                autonomy_tier=1,
                allow_web_access=False,
                attached_file_ids=clean_ids,
            )
            wm_work.advance_work_session(sess["id"], max_steps=8, actor=user)
            return sess["id"]

        try:
            sid = await run_in_threadpool(launch_go)
            return RedirectResponse(url=f"/work/{sid}", status_code=303)
        except Exception as exc:
            return RedirectResponse(url=f"/files?error={quote_plus(str(exc))}", status_code=303)

    def run_go():
        base = {
            "files": file_svc.list_ingested_files(limit=100),
            "projects": proj_svc.list_projects(),
            "work_sessions": wm_work.list_work_sessions(limit=40),
            "analysis_result": None,
            "comparison_result": None,
        }
        if action_mode == "compare":
            base["comparison_result"] = file_svc.compare_ingested_files(
                clean_ids,
                focus_prompt=prompt.strip(),
                use_gpu_reasoning=True,
            )
        else:
            q = prompt.strip() or "Summarize the key findings, numbers, tables, and structure of these files."
            base["analysis_result"] = file_svc.ask_qwen_over_files(clean_ids, q)
        return base

    try:
        data = await run_in_threadpool(run_go)
        return templates.TemplateResponse(
            request,
            "files/index.html",
            {
                "current_user": user,
                "csrf_token": get_csrf_token(request),
                "active_nav": "files",
                "files": data["files"],
                "projects": data["projects"],
                "work_sessions": data["work_sessions"],
                "filter_project_id": "",
                "filter_work_session_id": "",
                "supported_extensions": file_svc.SUPPORTED_EXTENSIONS,
                "analysis_result": data["analysis_result"],
                "comparison_result": data["comparison_result"],
                "selected_ids": clean_ids,
                "alert": None,
            },
        )
    except Exception as exc:
        return RedirectResponse(url=f"/files?error={quote_plus(str(exc))}", status_code=303)


@router.get("/files/{file_id}", response_class=HTMLResponse)
async def files_detail_page(file_id: str, request: Request, msg: str = "", error: str = ""):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=303)
    try:
        rec = await run_in_threadpool(lambda: file_svc.get_ingested_file(file_id, max_table_rows=150))
    except NotFound:
        return RedirectResponse(url="/files?error=Uploaded+file+not+found", status_code=303)

    alert = {"type": "error", "message": error} if error else ({"type": "success", "message": msg} if msg else None)
    return templates.TemplateResponse(
        request,
        "files/detail.html",
        {
            "current_user": user,
            "csrf_token": get_csrf_token(request),
            "active_nav": "files",
            "file": rec,
            "alert": alert,
        },
    )


@router.post("/files/{file_id}/delete")
async def files_delete_form(file_id: str, request: Request, csrf_token: str = Form("")):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=303)
    if not verify_csrf(request, csrf_token):
        return RedirectResponse(url=f"/files/{file_id}?error=Invalid+CSRF+token", status_code=303)
    res = await run_in_threadpool(lambda: file_svc.delete_ingested_file(file_id))
    return RedirectResponse(
        url=f"/files?msg={quote_plus('Removed ' + res['original_filename'])}",
        status_code=303,
    )
