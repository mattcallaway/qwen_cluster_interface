"""Regression tests for repairs from the 2026-12-08 code audit (docs/code-audit/2026-12-08-0229-main-local)."""
from __future__ import annotations

import uuid

import pytest

from app.database import get_db_connection
from app.services import metrics as met_svc
from app.services import projects as proj_svc


@pytest.fixture
def metric():
    proj = proj_svc.create_project(name=f"Audit repair {uuid.uuid4().hex[:6]}", owner="admin", objective="x")
    return met_svc.define_metric(
        project_id=proj["id"], name="Latency", unit="ms", metric_type="duration", target_value=250.0, owner="admin"
    )


def test_aud0001_path_form_evidence_reference_does_not_crash(metric, tmp_path):
    """Previously raised NameError (`Path` not imported) for any non-artifact/non-execution evidence ref."""
    existing = tmp_path / "bench.log"
    existing.write_text("ok", encoding="utf-8")

    conn = get_db_connection()
    try:
        # No exception for relative, absolute-existing, and missing path-form refs.
        assert met_svc._has_verified_metric_evidence(conn, "reports/q4.pdf") is False
        assert met_svc._has_verified_metric_evidence(conn, str(existing)) is False
        assert met_svc._has_verified_metric_evidence(conn, "") is False
    finally:
        conn.close()


@pytest.mark.parametrize("ref", ["reports/q4.pdf", "task_run_123", "C:/Windows/win.ini"])
def test_aud0001_record_observation_downgrades_unresolvable_evidence(metric, ref):
    obs = met_svc.record_observation(
        metric_id=metric["id"],
        value=100.0,
        verification_status="verified",
        evidence_reference=ref,
        created_by="admin",
    )
    # A bare path or free text is never treated as verified evidence (an existing local file must not
    # be able to launder a 'verified' status).
    assert obs["verification_status"] == "unverified"


# ---------------------------------------------------------------------------
# RT-B3 / AUD-0019 + AUD-0020: /work/create upload failures are visible and atomic
# ---------------------------------------------------------------------------
import hashlib
import hmac

from fastapi.testclient import TestClient
from starlette.requests import Request

from app.auth import create_session_token
from app.config import settings
from app.main import app


def _csrf_for(token: str) -> str:
    return hmac.new(settings.secret_key.encode(), f"csrf:{token}".encode(), hashlib.sha256).hexdigest()[:32]


def _work_client():
    token = create_session_token("admin")
    c = TestClient(app)
    c.cookies.set("qc_session", token)
    return c, _csrf_for(token)


def _form(csrf, **over):
    d = {"csrf_token": csrf, "title": "atomic upload", "objective": "analyze the uploaded files",
         "autonomy_tier": "1", "allow_web_access": "0", "use_model_planner": "0", "auto_advance": "0"}
    d.update(over)
    return d


def _count_files(name):
    conn = get_db_connection()
    try:
        return conn.execute("SELECT COUNT(*) FROM ingested_files WHERE original_filename = ?", (name,)).fetchone()[0]
    finally:
        conn.close()


def test_aud0020_failed_work_create_leaves_no_orphaned_ingested_files():
    client, csrf = _work_client()
    name = f"orphan_{uuid.uuid4().hex[:8]}.csv"
    resp = client.post(
        "/work/create",
        data=_form(csrf, workspace_path="C:/definitely/not/a/real/dir"),
        files=[("uploaded_files", (name, b"a,b\n1,2\n", "text/csv"))],
        follow_redirects=False,
    )
    assert resp.status_code == 303
    assert resp.headers["location"].startswith("/work?error=")
    assert _count_files(name) == 0  # rolled back


def test_aud0020_later_unsupported_file_rolls_back_earlier_good_file():
    client, csrf = _work_client()
    good = f"good_{uuid.uuid4().hex[:8]}.csv"
    resp = client.post(
        "/work/create",
        data=_form(csrf),
        files=[
            ("uploaded_files", (good, b"a,b\n1,2\n", "text/csv")),
            ("uploaded_files", ("blob.bin", b"\x00\x01\x02\x03binary", "application/octet-stream")),
        ],
        follow_redirects=False,
    )
    assert resp.status_code == 303
    assert resp.headers["location"].startswith("/work?error=")
    assert _count_files(good) == 0


def test_aud0019_unreadable_multipart_is_reported_not_swallowed(monkeypatch):
    original = Request.form
    calls = {}

    async def flaky_form(self, *a, **k):
        n = calls.get(id(self), 0)
        calls[id(self)] = n + 1
        if n >= 1:  # first call is FastAPI's own Form() parsing; the handler's re-read fails
            raise ValueError("simulated multipart failure")
        return await original(self, *a, **k)

    monkeypatch.setattr(Request, "form", flaky_form)
    client, csrf = _work_client()
    name = f"nofile_{uuid.uuid4().hex[:8]}.csv"
    resp = client.post(
        "/work/create",
        data=_form(csrf),
        files=[("uploaded_files", (name, b"a,b\n1,2\n", "text/csv"))],
        follow_redirects=False,
    )
    assert resp.status_code == 303
    assert "Could+not+read+the+uploaded+files" in resp.headers["location"]
    assert not resp.headers["location"].startswith("/work/wrk-")


# ---------------------------------------------------------------------------
# RT-E3 / AUD-0018: FTS ranking is scoped to the requested files inside SQL
# ---------------------------------------------------------------------------
def test_aud0018_fts_ranking_not_crowded_out_by_other_projects_files():
    from app.services.orchestration import file_ingestion as fi

    pa = proj_svc.create_project(name=f"Scope A {uuid.uuid4().hex[:5]}", owner="admin", objective="x")
    pb = proj_svc.create_project(name=f"Scope B {uuid.uuid4().hex[:5]}", owner="admin", objective="x")
    for i in range(60):  # strong out-of-scope matches that previously consumed the LIMIT 24
        fi.ingest_uploaded_file(
            f"noise_{uuid.uuid4().hex[:6]}_{i}.txt",
            ("vermilion tolerance vermilion tolerance vermilion tolerance " * 20).encode(),
            project_id=pb["id"], bind_working_memory=False,
        )
    # A long in-scope document whose only relevant passage sits deep in the file (beyond the leading 16 sections)
    body = "\n\n".join(f"Section filler paragraph number {i} about unrelated logistics." * 30 for i in range(40))
    body += "\n\nThe vermilion tolerance for the bracket is 0.5 mm."
    fi.ingest_uploaded_file("deep_spec.txt", body.encode(), project_id=pa["id"], bind_working_memory=False)

    ctx = fi.query_ingested_files_context(project_id=pa["id"], query="vermilion tolerance", char_budget=6000)
    assert "vermilion tolerance for the bracket is 0.5 mm" in ctx["rendered_context"]
    assert "noise_" not in ctx["rendered_context"]
