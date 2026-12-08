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
