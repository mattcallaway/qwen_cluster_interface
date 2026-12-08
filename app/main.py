import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.config import settings, ensure_directories, validate_production_settings
from app.database import init_db
from app.auth import ensure_default_admin
from app.services.knowledge import seed_initial_knowledge, rebuild_knowledge_index
from app.routes import (
    auth,
    dashboard,
    machines,
    inference,
    chat,
    knowledge,
    tasks,
    projects,
    infrastructure,
    worker,
    orchestration,
    observatory,
    research,
    deliverables,
    work,
    watches,
    studio,
    files,
    settings as settings_route
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("qwen_collective")

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup sequence
    logger.info("Initializing Qwen Collective Control Server...")
    validate_production_settings()
    ensure_directories()
    init_db()
    ensure_default_admin()
    seed_initial_knowledge()
    rebuild_knowledge_index()
    logger.info(f"Control Server ready at http://{settings.host}:{settings.port}")
    if settings.orchestrator_enabled:
        from app.services.orchestration import engine as orch_engine
        orch_engine.start_background()
        logger.info("Project Orchestrator engine loop started.")
    else:
        logger.info("Project Orchestrator engine loop disabled (set QC_ORCHESTRATOR_ENABLED=1 to enable).")

    # Start System Observatory background engine (local sampling, rollups, alerts)
    from app.services.observatory import engine as obs_engine
    obs_engine.start_background()
    logger.info("System Observatory background telemetry engine started.")

    yield
    # Shutdown sequence
    obs_engine.stop_background()
    if settings.orchestrator_enabled:
        from app.services.orchestration import engine as orch_engine
        orch_engine.stop_background()
    logger.info("Shutting down Qwen Collective Control Server.")

from fastapi.responses import JSONResponse
from app.services.upload_security import (
    UploadSizeLimitMiddleware,
    PayloadTooLargeError,
    MalformedTransferMetadataError,
)

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    lifespan=lifespan
)

# ASGI Transport-Layer Upload Size Enforcement (Task 8C.3)
app.add_middleware(UploadSizeLimitMiddleware)

@app.exception_handler(PayloadTooLargeError)
async def payload_too_large_handler(request, exc: PayloadTooLargeError):
    return JSONResponse(
        status_code=413,
        content={"detail": exc.message},
        headers={"Connection": "close"},
    )

@app.exception_handler(MalformedTransferMetadataError)
async def malformed_transfer_metadata_handler(request, exc: MalformedTransferMetadataError):
    return JSONResponse(
        status_code=400,
        content={"detail": f"Malformed transfer metadata: {exc.message}"},
        headers={"Connection": "close"},
    )

# Mount static assets
app.mount("/static", StaticFiles(directory="app/static"), name="static")

# Register route modules
app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(machines.router)
app.include_router(inference.router)
app.include_router(chat.router)
app.include_router(knowledge.router)
app.include_router(tasks.router)
app.include_router(projects.router)
app.include_router(orchestration.router)
app.include_router(infrastructure.router)
app.include_router(worker.router)
app.include_router(observatory.router)
app.include_router(research.router)
app.include_router(deliverables.router)
app.include_router(work.router)
app.include_router(watches.router)
app.include_router(studio.router)
app.include_router(files.router)
app.include_router(settings_route.router)

import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path

_PROCESS_STARTED_AT = datetime.now(timezone.utc).isoformat()


def _resolve_git_head_pure_python(repo_root: Path) -> str:
    """Resolve `.git/HEAD` (including git worktree pointer files and `packed-refs`) without spawning `git`.

    Prevents `git rev-parse HEAD` returning `unknown` when the Windows service runs as `LocalSystem`
    against a repository directory owned by an interactive operator account (`safe.directory` guard).
    """
    dot_git = repo_root / ".git"
    git_dir = dot_git
    commondir = dot_git
    if dot_git.is_file():
        txt = dot_git.read_text(encoding="utf-8", errors="replace").strip()
        if txt.lower().startswith("gitdir:"):
            raw_gd = txt.split(":", 1)[1].strip()
            git_dir = (repo_root / raw_gd).resolve()
            cd_file = git_dir / "commondir"
            if cd_file.is_file():
                commondir = (git_dir / cd_file.read_text(encoding="utf-8", errors="replace").strip()).resolve()
            else:
                commondir = git_dir
    if not git_dir.is_dir():
        return ""
    head_file = git_dir / "HEAD"
    if not head_file.is_file():
        return ""
    head_val = head_file.read_text(encoding="utf-8", errors="replace").strip()
    if not head_val.startswith("ref:"):
        return head_val if len(head_val) >= 7 else ""
    ref_rel = head_val.split(":", 1)[1].strip()
    for base in (git_dir, commondir):
        ref_file = base / ref_rel
        if ref_file.is_file():
            sha = ref_file.read_text(encoding="utf-8", errors="replace").strip()
            if sha:
                return sha
        packed = base / "packed-refs"
        if packed.is_file():
            for ln in packed.read_text(encoding="utf-8", errors="replace").splitlines():
                ln_s = ln.strip()
                if not ln_s or ln_s.startswith("#") or ln_s.startswith("^"):
                    continue
                parts = ln_s.split()
                if len(parts) >= 2 and parts[1] == ref_rel:
                    return parts[0]
    return ""


def get_runtime_revision() -> str:
    env_rev = os.getenv("QC_GIT_REVISION")
    if env_rev:
        return env_rev.strip()
    repo_root = Path(__file__).resolve().parent.parent
    try:
        pure_rev = _resolve_git_head_pure_python(repo_root)
        if pure_rev:
            return pure_rev
    except Exception:
        pass
    try:
        rev = subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=str(repo_root),
            stderr=subprocess.DEVNULL,
            text=True
        ).strip()
        if rev:
            return rev
    except Exception:
        pass
    return "unknown"


@app.get("/health")
@app.get("/api/v1/health")
def health_check():
    return {
        "status": "healthy",
        "app": settings.app_name,
        "app_name": settings.app_name,
        "version": settings.app_version,
        "git_revision": get_runtime_revision(),
        "process_started_at": _PROCESS_STARTED_AT,
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    }


if __name__ == "__main__":
    import os
    import uvicorn
    # Reload is strictly forbidden in production mode; requires explicit QC_DEV_RELOAD in development
    should_reload = False
    if settings.environment == "development" and os.getenv("QC_DEV_RELOAD", "0").lower() in ("1", "true"):
        should_reload = True
    uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=should_reload)
