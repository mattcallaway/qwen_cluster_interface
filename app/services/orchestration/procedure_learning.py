"""Scoped Procedure & Outcome Learning Registry (DELIB-004, DELIB-011, DELIB-012).

Manages `procedure_outcome_registry` with single-write deduplication per
`(project_id, evidence_run_id, procedure_key, outcome_status, verification_digest)`,
provenance tracking, non-revoked verified procedure retrieval, and revocation.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from app.database import db_transaction, get_db_connection
from app.services.orchestration.common import new_id, now_iso


_VALID_OUTCOME_STATUSES = {"verified_success", "partial", "failed", "revoked"}


def _normalize_outcome_status(raw_status: str) -> str:
    s = str(raw_status or "").strip()
    if s in ("repair_exhausted", "failed_pattern", "error", "blocked"):
        return "failed"
    if s in _VALID_OUTCOME_STATUSES:
        return s
    return "failed"


def record_procedure_outcome(
    *,
    task_category: str,
    procedure_key: str,
    outcome_status: str,
    procedure_summary: str,
    project_id: Optional[str] = None,
    scope_type: str = "task_category",
    model_id: Optional[str] = None,
    failure_pattern: str = "",
    evidence_run_id: Optional[str] = None,
    evidence_task_id: Optional[str] = None,
    verification_digest: str = "",
    latency_seconds: Optional[float] = None,
    tokens_used: Optional[int] = None,
) -> Dict[str, Any]:
    """Record a verified procedure outcome or failure pattern with provenance in `procedure_outcome_registry`."""
    outcome_status = _normalize_outcome_status(outcome_status)
    rec_id = new_id("proc")
    now = now_iso()
    with db_transaction() as conn:
        if project_id:
            existing_proc = conn.execute(
                """SELECT id FROM procedure_outcome_registry
                    WHERE project_id = ?
                      AND COALESCE(evidence_run_id, '') = COALESCE(?, '')
                      AND procedure_key = ?
                      AND outcome_status = ?
                      AND COALESCE(verification_digest, '') = COALESCE(?, '')
                      AND revoked = 0
                    LIMIT 1""",
                (project_id, evidence_run_id, procedure_key, outcome_status, verification_digest),
            ).fetchone()
            if existing_proc:
                return {
                    "id": str(existing_proc["id"]),
                    "task_category": task_category,
                    "procedure_key": procedure_key,
                    "outcome_status": outcome_status,
                    "deduplicated": True,
                }
        conn.execute(
            """INSERT INTO procedure_outcome_registry (
                id, scope_type, project_id, task_category, procedure_key, model_id,
                outcome_status, procedure_summary, failure_pattern, evidence_run_id,
                evidence_task_id, verification_digest, latency_seconds, tokens_used,
                revoked, revoked_reason, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, '', ?, ?)""",
            (
                rec_id,
                scope_type,
                project_id,
                task_category,
                procedure_key,
                model_id,
                outcome_status,
                procedure_summary,
                failure_pattern,
                evidence_run_id,
                evidence_task_id,
                verification_digest,
                latency_seconds,
                tokens_used,
                now,
                now,
            ),
        )
    return {
        "id": rec_id,
        "task_category": task_category,
        "procedure_key": procedure_key,
        "outcome_status": outcome_status,
    }


def query_verified_procedures(task_category: str, include_revoked: bool = False) -> List[Dict[str, Any]]:
    """Retrieve non-revoked verified procedures for a task category."""
    conn = get_db_connection()
    try:
        sql = "SELECT * FROM procedure_outcome_registry WHERE task_category = ?"
        if not include_revoked:
            sql += " AND revoked = 0 AND outcome_status = 'verified_success'"
        sql += " ORDER BY created_at DESC LIMIT 10"
        return [dict(r) for r in conn.execute(sql, (task_category,)).fetchall()]
    finally:
        conn.close()


def query_failure_patterns(task_category: str, limit: int = 5) -> List[Dict[str, Any]]:
    """Retrieve recent non-revoked failure patterns for a task category to guide strategy escalation."""
    conn = get_db_connection()
    try:
        rows = conn.execute(
            """SELECT * FROM procedure_outcome_registry
               WHERE task_category = ?
                 AND revoked = 0
                 AND outcome_status = 'failed'
                 AND failure_pattern != ''
               ORDER BY created_at DESC LIMIT ?""",
            (task_category, max(1, int(limit))),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def revoke_procedure_outcome(procedure_id: str, reason: str) -> bool:
    """Revoke a previously recorded procedure so it is never reused."""
    with db_transaction() as conn:
        cur = conn.execute(
            "UPDATE procedure_outcome_registry SET revoked = 1, outcome_status = 'revoked', revoked_reason = ?, updated_at = ? WHERE id = ?",
            (reason, now_iso(), procedure_id),
        )
        return cur.rowcount > 0
