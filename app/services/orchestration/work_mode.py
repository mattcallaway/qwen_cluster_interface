"""Autonomous "Work" Mode Execution Harness, Workspace Leases, Reversible Snapshots & Change Sensing (Increment 20 / Phase 1).

Unifies:
  1. Compositional Cross-Domain DAG compilation & execution (`compositional_dag.py`)
  2. Scoped local workspace leases with canonical path containment & pre-mutation rollback snapshots (`work_file_snapshots`)
  3. Tiered Autonomy (`0` Read/Observe, `1` Scoped Workspace Write + Sandboxed Run, `2` Explicit Human Approval Gate)
  4. SSRF-pinned internet retrieval & web/epistemic search discovery
  5. Local filesystem + watched HTTPS URL SHA-256 change monitoring (`work_change_events`)
  6. Revision-fenced publication & controller-signed `TrustedVerificationReceipt`s via `working_memory.py`
"""
from __future__ import annotations

import csv
import fnmatch
import hashlib
import io
import json
import logging
import os
import re
import subprocess
import threading
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from app.config import settings
from app.database import db_transaction, get_db_connection
from app.services import deliverables as deliv_svc
from app.services import projects as proj_svc
from app.services.orchestration import (
    approval_manager,
    artifact_manager,
    compositional_dag as cdag,
    context_manager,
    deliberate_loop,
    engine,
    intake as intake_mod,
    telemetry,
    tool_catalogue,
    working_memory as wm,
)
from app.services.orchestration.common import (
    NotFound,
    OrchestrationError,
    get_run,
    get_run_for_project,
    jdump,
    jload,
    log_event,
    new_id,
    now_iso,
    sync_run_state_with_working_memory,
)

logger = logging.getLogger("qc.orchestrator.work_mode")

MAX_MANIFEST_FILES = 500
MAX_MANIFEST_FILE_BYTES = 2_000_000
MAX_SNAPSHOT_FILE_BYTES = 2_000_000
MAX_WATCH_URL_CONSECUTIVE_FAILURES = 5

DEFAULT_EXCLUDE_GLOBS = [".git/**", "__pycache__/**", "node_modules/**", ".venv/**", "*.pyc"]


class WorkModeError(OrchestrationError):
    """Domain error raised for invalid Work session configuration, lease violations, or replan circuit breakers."""


# ---------------------------------------------------------------------------
# 1. Workspace Lease Validation & SHA-256 Tree Manifests
# ---------------------------------------------------------------------------

def validate_and_resolve_workspace_root(raw_path: str) -> Path:
    """Resolve a workspace root path canonically and block sensitive OS/credential/controller locations."""
    from app.services.orchestration.protected_repo_verifier import is_reparse_or_symlink

    if not raw_path or not str(raw_path).strip() or "\x00" in str(raw_path):
        raise WorkModeError("Workspace root_path cannot be empty or contain null bytes.")
    p = Path(str(raw_path).strip()).expanduser()
    if is_reparse_or_symlink(p):
        raise WorkModeError(f"Refusing to lease symlink or Windows reparse point/junction: '{p}'")
    cur_anc = p if p.is_absolute() else (Path.cwd() / p)
    for anc in [cur_anc] + list(cur_anc.parents):
        if anc.exists() and is_reparse_or_symlink(anc):
            raise WorkModeError(f"Refusing to lease workspace traversing symlink or junction ancestor: '{anc}'")

    try:
        resolved = p.resolve(strict=True)
    except FileNotFoundError:
        raise WorkModeError(f"Workspace directory does not exist: '{raw_path}'")
    except OSError as exc:
        raise WorkModeError(f"Cannot resolve workspace directory '{raw_path}': {exc}")

    if not resolved.is_dir():
        raise WorkModeError(f"Workspace path must be a directory: '{resolved}'")
    if resolved.parent == resolved:
        raise WorkModeError(f"Refusing to lease filesystem drive root '{resolved}'; specify a scoped project folder.")

    controller_repo_root = Path(__file__).resolve().parents[3]
    if (
        resolved == controller_repo_root
        or controller_repo_root in resolved.parents
        or resolved in controller_repo_root.parents
    ):
        raise WorkModeError(
            f"Refusing to lease controller repository or subdirectory '{resolved}' as a workspace."
        )

    data_root = settings.data_dir.resolve()
    ws_root = settings.workspaces_dir.resolve()
    protected_data_subdirs = [
        data_root / sub
        for sub in ("knowledge", "artifacts", "evidence", "backups", "ssh_keys", "logs", "uploads", "cas", "db")
    ]
    if (
        resolved == data_root
        or resolved in data_root.parents
        or any(resolved == p_sub or p_sub in resolved.parents for p_sub in protected_data_subdirs)
    ):
        raise WorkModeError(
            f"Refusing to lease controller state/data directory '{resolved}' as a workspace."
        )

    sens, reason = cdag.is_sensitive_path(resolved)
    if sens:
        raise WorkModeError(f"Refusing to lease protected directory '{resolved}': {reason}")

    # Reject symlinks or Windows NTFS junctions nested inside the leased workspace
    for entry in resolved.rglob("*"):
        if is_reparse_or_symlink(entry):
            raise WorkModeError(
                f"Refusing to lease workspace containing symlink or reparse point/junction: '{entry}'"
            )

    extra_raw = getattr(settings, "allowed_workspace_roots", "") or os.environ.get("QC_ALLOWED_WORKSPACE_ROOTS", "")
    if str(extra_raw).strip():
        allowed_roots: List[Path] = [ws_root]
        for part in re.split(r"[;,]", str(extra_raw)):
            part = part.strip()
            if not part:
                continue
            try:
                allowed_roots.append(Path(part).resolve(strict=True))
            except OSError:
                continue
        if not any(resolved == a_root or a_root in resolved.parents for a_root in allowed_roots):
            raise WorkModeError(
                f"Workspace path '{resolved}' is outside configured QC_ALLOWED_WORKSPACE_ROOTS."
            )

    return resolved


def resolve_scoped_file_within_lease(lease_root: Path, rel_path: str, *, must_exist: bool = False) -> Path:
    """Resolve a relative file path strictly inside `lease_root`, preventing traversal and symlink/junction escape."""
    from app.services.orchestration.protected_repo_verifier import is_reparse_or_symlink

    raw_rel = str(rel_path or "").strip()
    if not raw_rel or "\x00" in raw_rel:
        raise WorkModeError("Relative file path cannot be empty.")
    cand = Path(raw_rel)
    if cand.is_absolute() or ".." in cand.parts:
        raise WorkModeError(f"Path '{raw_rel}' must be relative and must not contain '..' traversal.")

    root_resolved = lease_root.resolve(strict=True)
    unres = root_resolved / cand
    cur = unres
    while True:
        if cur.exists() and is_reparse_or_symlink(cur):
            raise WorkModeError(f"Path '{raw_rel}' traverses a forbidden symlink or junction: '{cur}'.")
        if cur == root_resolved or cur.parent == cur:
            break
        cur = cur.parent

    joined = unres.resolve(strict=must_exist)
    if not joined.is_relative_to(root_resolved) or joined == root_resolved:
        raise WorkModeError(f"Path '{raw_rel}' escapes leased workspace root '{root_resolved}'.")

    sens, reason = cdag.is_sensitive_path(joined.relative_to(root_resolved))
    if sens:
        raise WorkModeError(f"Path '{raw_rel}' touches protected file pattern: {reason}")
    return joined


def _matches_any_glob(rel_posix: str, globs: Sequence[str]) -> bool:
    for g in globs:
        pat = g.replace("\\", "/")
        if fnmatch.fnmatch(rel_posix, pat):
            return True
        if pat.endswith("/**") and (rel_posix == pat[:-3] or rel_posix.startswith(pat[:-2])):
            return True
    return False


def compute_workspace_manifest(
    root_path: Path,
    *,
    include_globs: Optional[Sequence[str]] = None,
    exclude_globs: Optional[Sequence[str]] = None,
    max_files: int = MAX_MANIFEST_FILES,
) -> Dict[str, Dict[str, Any]]:
    """Compute a bounded SHA-256 manifest `{rel_posix_path: {sha256, size_bytes}}` over a leased workspace."""
    root_res = root_path.resolve(strict=True)
    inc = list(include_globs or ["**/*"])
    exc = list(exclude_globs or DEFAULT_EXCLUDE_GLOBS)
    manifest: Dict[str, Dict[str, Any]] = {}

    from app.services.orchestration.protected_repo_verifier import is_reparse_or_symlink

    all_paths = sorted(root_res.rglob("*"))
    for p in all_paths:
        if len(manifest) >= max_files:
            break
        if is_reparse_or_symlink(p) or not p.is_file():
            continue
        try:
            rel_posix = p.relative_to(root_res).as_posix()
        except ValueError:
            continue
        if _matches_any_glob(rel_posix, exc):
            continue
        if inc and "**/*" not in inc and "*" not in inc and not _matches_any_glob(rel_posix, inc):
            continue
        sens, _ = cdag.is_sensitive_path(Path(rel_posix))
        if sens:
            continue
        try:
            st = p.stat()
            if st.st_size > MAX_MANIFEST_FILE_BYTES:
                continue
            digest = hashlib.sha256(p.read_bytes()).hexdigest()
            manifest[rel_posix] = {
                "sha256": digest,
                "size_bytes": int(st.st_size),
            }
        except OSError:
            continue
    return manifest


def diff_manifests(
    previous: Dict[str, Dict[str, Any]],
    current: Dict[str, Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Return structured file change records (`added`, `modified`, `deleted`) between two workspace manifests."""
    deltas: List[Dict[str, Any]] = []
    prev_keys = set(previous.keys())
    curr_keys = set(current.keys())

    for added_k in sorted(curr_keys - prev_keys):
        deltas.append({
            "rel_path": added_k,
            "change_type": "added",
            "previous_sha256": None,
            "current_sha256": current[added_k]["sha256"],
            "size_bytes": current[added_k]["size_bytes"],
        })
    for common_k in sorted(prev_keys & curr_keys):
        p_sha = previous[common_k].get("sha256")
        c_sha = current[common_k].get("sha256")
        if p_sha != c_sha:
            deltas.append({
                "rel_path": common_k,
                "change_type": "modified",
                "previous_sha256": p_sha,
                "current_sha256": c_sha,
                "size_bytes": current[common_k]["size_bytes"],
            })
    for deleted_k in sorted(prev_keys - curr_keys):
        deltas.append({
            "rel_path": deleted_k,
            "change_type": "deleted",
            "previous_sha256": previous[deleted_k].get("sha256"),
            "current_sha256": None,
            "size_bytes": 0,
        })
    return deltas


# ---------------------------------------------------------------------------
# 2. Deterministic Structured Table Extraction (CSV / JSON / Markdown Table)
# ---------------------------------------------------------------------------

def _coerce_scalar(val: Any) -> Any:
    if not isinstance(val, str):
        return val
    s = val.strip()
    if not s:
        return ""
    cleaned_num = s.lstrip("$").replace(",", "")
    if re.fullmatch(r"-?\d+", cleaned_num):
        try:
            return int(cleaned_num)
        except ValueError:
            return s
    if re.fullmatch(r"-?\d+\.\d+", cleaned_num):
        return cleaned_num  # Preserve exact Decimal string representation for downstream Decimal tools!
    return s


def extract_structured_table_records(
    source_text: str,
    *,
    format_hint: Optional[str] = None,
    required_columns: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    """Deterministically parse JSON array, Markdown table, or CSV text into structured row dicts."""
    txt = str(source_text or "").strip()
    if not txt:
        return {"rows": [], "columns": [], "detected_format": "empty", "error": "Empty source_text"}

    hint = str(format_hint or "").strip().lower()
    rows: List[Dict[str, Any]] = []
    detected_format = "unknown"

    # 1. JSON array or {"rows": [...]}
    if hint == "json" or txt.startswith("[") or txt.startswith("{"):
        try:
            parsed = json.loads(txt)
            cand_rows = parsed if isinstance(parsed, list) else (parsed.get("rows") if isinstance(parsed, dict) else None)
            if isinstance(cand_rows, list) and all(isinstance(r, dict) for r in cand_rows):
                rows = [{str(k).strip(): _coerce_scalar(v) for k, v in r.items()} for r in cand_rows]
                detected_format = "json"
        except Exception:
            pass

    # 2. GitHub-Flavored Markdown table
    if not rows and (hint == "markdown" or ("|" in txt and re.search(r"(?m)^\s*\|?\s*:?-{2,}:?\s*\|", txt))):
        md_lines = [ln.strip() for ln in txt.splitlines() if "|" in ln]
        for idx in range(len(md_lines) - 1):
            sep_line = md_lines[idx + 1]
            if re.match(r"^\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)+\|?$", sep_line):
                headers = [c.strip() for c in md_lines[idx].strip("|").split("|")]
                for data_ln in md_lines[idx + 2:]:
                    if not data_ln.strip() or re.match(r"^\|?\s*:?-{2,}", data_ln):
                        continue
                    cells = [c.strip() for c in data_ln.strip("|").split("|")]
                    if len(cells) == len(headers):
                        rows.append({headers[i]: _coerce_scalar(cells[i]) for i in range(len(headers))})
                if rows:
                    detected_format = "markdown_table"
                break

    # 3. CSV
    if not rows:
        try:
            reader = csv.DictReader(io.StringIO(txt))
            if reader.fieldnames and len(reader.fieldnames) >= 1:
                cand = []
                for r in reader:
                    if any(v is not None and str(v).strip() != "" for v in r.values()):
                        cand.append({str(k).strip(): _coerce_scalar(v) for k, v in r.items() if k is not None})
                if cand:
                    rows = cand
                    detected_format = "csv"
        except Exception:
            pass

    cols = list(rows[0].keys()) if rows else []
    missing_cols = [c for c in (required_columns or []) if c not in cols]
    return {
        "schema": "qc.extracted_table.v1",
        "detected_format": detected_format,
        "row_count": len(rows),
        "columns": cols,
        "missing_required_columns": missing_cols,
        "rows": rows,
    }


# ---------------------------------------------------------------------------
# 3. Work Session Lifecycle & Persistence
# ---------------------------------------------------------------------------

def _register_compiled_dag_contracts(
    project_id: str,
    run_id: Optional[str],
    compiled_dag: Dict[str, Any],
    *,
    preserve_verified_keys: Optional[set[str]] = None,
) -> List[str]:
    """Materialize compiled compositional DAG nodes into `project_task_contracts`."""
    ledger = intake_mod.load_durable_requirement_ledger(project_id)
    active_req_ids = [
        r.req_id for r in ledger.items
        if r.status == "active" and r.kind != intake_mod.RequirementKind.MISSING_INFO
    ]
    keep_keys = preserve_verified_keys or set()
    registered: List[str] = []

    for node in compiled_dag.get("compiled_nodes", []):
        tkey = node["task_key"]
        registered.append(tkey)
        if tkey in keep_keys:
            continue
        val_args = {
            "action_origin": str(compiled_dag.get("proposal_origin") or "compositional_dag"),
            "block_id": node["block_id"],
            "node_inputs": node["inputs"],
            "effective_autonomy_tier": node["effective_autonomy_tier"],
            "requires_human_approval": node["requires_human_approval"],
            "autonomy_reason": node["autonomy_reason"],
            "output_port_type": node["output_port_type"],
        }
        wm.register_task_contract(
            project_id,
            run_id=run_id,
            task_key=tkey,
            purpose=node["purpose"],
            expected_output=node["expected_output"],
            bound_requirement_revision=ledger.revision_number,
            bound_requirement_ids=active_req_ids,
            depends_on_task_keys=node["depends_on"],
            interfaces={
                "block_id": node["block_id"],
                "accepted_input_ports": node["accepted_input_ports"],
                "output_port_type": node["output_port_type"],
            },
            acceptance_checks=["controller_verified_receipt"],
            selected_tool=node["selected_tool"],
            validated_arguments=val_args,
            expected_observation=f"qc.work.{node['output_port_type']}.v1",
            verification_method=node["verification_method"],
            verifier_id=node["verifier_id"],
            authority_scope=node["authority_scope"],
            permitted_effects=node["permitted_effects"],
            status="ready",
        )
    return registered


def create_work_session(
    *,
    title: str,
    objective: str,
    actor: str = "admin",
    autonomy_tier: int = 1,
    allow_web_access: bool = True,
    allowed_domains: Optional[Sequence[str]] = None,
    workspace_leases: Optional[Sequence[Dict[str, Any]]] = None,
    watched_urls: Optional[Sequence[str]] = None,
    structured_inputs: Optional[Dict[str, Any]] = None,
    attached_file_ids: Optional[Sequence[str]] = None,
    explicit_dag: Optional[Dict[str, Any]] = None,
    use_model_planner: bool = False,
    max_dag_nodes: int = 16,
    max_replans: int = 3,
) -> Dict[str, Any]:
    """Create a persistent Work Mode session backed by a durable project, scoped leases, and a type-checked DAG."""
    clean_title = str(title or "").strip()[:160]
    clean_obj = str(objective or "").strip()
    if not clean_obj:
        raise WorkModeError("Work session objective is required.")
    if not clean_title:
        clean_title = clean_obj[:80]
    if int(autonomy_tier) not in (0, 1, 2):
        raise WorkModeError("autonomy_tier must be 0 (Read-Only), 1 (Scoped Workspace Write), or 2 (Elevated/Approval-Gated).")

    # 1. Validate all requested workspace leases before creating any DB records
    prepared_leases: List[Dict[str, Any]] = []
    for raw_l in (workspace_leases or []):
        if isinstance(raw_l, str):
            raw_l = {"root_path": raw_l, "access_mode": "read_write"}
        if not isinstance(raw_l, dict):
            continue
        root_res = validate_and_resolve_workspace_root(str(raw_l.get("root_path") or ""))
        mode = str(raw_l.get("access_mode") or "read_write").strip().lower()
        if mode not in ("read_only", "read_write"):
            raise WorkModeError(f"Invalid workspace lease access_mode '{mode}'.")
        inc_globs = raw_l.get("include_globs") if isinstance(raw_l.get("include_globs"), list) else ["**/*"]
        exc_globs = raw_l.get("exclude_globs") if isinstance(raw_l.get("exclude_globs"), list) else list(DEFAULT_EXCLUDE_GLOBS)
        manifest = compute_workspace_manifest(root_res, include_globs=inc_globs, exclude_globs=exc_globs)
        prepared_leases.append({
            "id": new_id("wsl"),
            "root_path": str(root_res),
            "access_mode": mode,
            "include_globs": inc_globs,
            "exclude_globs": exc_globs,
            "manifest": manifest,
            "active": 1,
        })

    # 2. Validate watched HTTPS URLs
    clean_urls: List[str] = []
    for u in (watched_urls or []):
        u_str = str(u or "").strip()
        if not u_str:
            continue
        if not u_str.startswith("https://"):
            raise WorkModeError(f"Watched URL '{u_str}' must use https://.")
        if u_str not in clean_urls:
            clean_urls.append(u_str)

    # 2b. Resolve any pre-ingested uploaded files before compiling the Compositional DAG
    from app.services.orchestration import file_ingestion as file_ing_svc

    clean_file_ids = [str(fid).strip() for fid in (attached_file_ids or []) if str(fid).strip()]
    attached_files_meta: List[Dict[str, Any]] = [
        file_ing_svc.get_ingested_file(fid, include_sections=False, include_tables=True, max_table_rows=5)
        for fid in clean_file_ids
    ]

    # 3. Compile Compositional DAG BEFORE creating project rows so invalid explicit graphs fail cleanly
    compiled = cdag.propose_compositional_dag(
        clean_obj,
        explicit_dag=explicit_dag,
        workspace_leases=prepared_leases,
        watched_urls=clean_urls,
        structured_inputs=structured_inputs,
        attached_files=attached_files_meta,
        session_autonomy_tier=int(autonomy_tier),
        allow_web_access=bool(allow_web_access),
        allowed_domains=allowed_domains,
        max_dag_nodes=int(max_dag_nodes),
        use_model_planner=bool(use_model_planner),
    )
    if not compiled["valid"]:
        err_msgs = "; ".join(f"[{e.get('code')}] {e.get('message')}" for e in compiled["errors"])
        raise WorkModeError(f"Compositional DAG failed type/policy compilation: {err_msgs}")

    # 4. Create backing project, paused orchestration run (driven by Work engine, never legacy background planner),
    #    and durable requirement ledger
    proj = proj_svc.create_project(
        name=f"[Work] {clean_title}",
        owner=actor,
        objective=clean_obj,
        description=f"Autonomous Work Session (Tier {autonomy_tier}, {compiled['node_count']} DAG steps)",
    )
    project_id = proj["id"]
    run = engine.create_run(
        project_id,
        actor,
        {"objective": clean_obj, "deliverables": "work_session_deliverable.md"},
        int(autonomy_tier),
    )
    run_id = run["id"]
    # Keep orchestration_runs in PAUSED/RUNNING sync with working memory so background tick loop doesn't auto-plan it
    sync_run_state_with_working_memory(project_id, "PAUSED", actor=actor, reason="Managed by Work Mode compositional DAG harness")

    ledger = intake_mod.RequirementLedger(
        project_id=project_id,
        run_id=run_id,
        items=[
            intake_mod.RequirementItem(
                req_id="REQ-OBJ-01",
                kind=intake_mod.RequirementKind.OBJECTIVE,
                text=clean_obj,
                hardness=intake_mod.RequirementHardness.MUST,
                verification_method="compositional_dag_receipts",
            ),
            intake_mod.RequirementItem(
                req_id="REQ-DEL-01",
                kind=intake_mod.RequirementKind.DELIVERABLE,
                text="Verified Work Session Deliverable & Provenance Ledger",
                hardness=intake_mod.RequirementHardness.MUST,
                verification_method="trusted_verification_receipt",
            ),
        ],
    )
    intake_mod.persist_requirement_ledger(
        project_id,
        ledger,
        run_id=run_id,
        actor=actor,
        change_type="initial_intake",
        summary="Initialized Work Mode requirement ledger.",
    )

    session_id = new_id("wrk")
    now = now_iso()
    with db_transaction() as c:
        c.execute(
            """INSERT INTO work_sessions (
                id, project_id, run_id, title, objective, status,
                autonomy_tier, allow_web_access, allowed_domains_json,
                max_dag_nodes, max_replans, replan_count, compiled_dag_json,
                last_change_scan_at, created_by, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, 'active', ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?)""",
            (
                session_id,
                project_id,
                run_id,
                clean_title,
                clean_obj,
                int(autonomy_tier),
                1 if allow_web_access else 0,
                jdump(list(allowed_domains or [])),
                int(max_dag_nodes),
                int(max_replans),
                jdump(compiled),
                now if prepared_leases else None,
                actor,
                now,
                now,
            ),
        )
        for pl in prepared_leases:
            c.execute(
                """INSERT INTO work_workspace_leases (
                    id, session_id, root_path, access_mode,
                    include_globs_json, exclude_globs_json,
                    baseline_manifest_json, latest_manifest_json,
                    active, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)""",
                (
                    pl["id"],
                    session_id,
                    pl["root_path"],
                    pl["access_mode"],
                    jdump(pl["include_globs"]),
                    jdump(pl["exclude_globs"]),
                    jdump(pl["manifest"]),
                    jdump(pl["manifest"]),
                    now,
                    now,
                ),
            )
            c.execute(
                """INSERT INTO work_change_events (
                    id, session_id, source_kind, target_ref, change_type,
                    previous_sha256, current_sha256, summary, detail_json, detected_at
                ) VALUES (?, ?, 'local_workspace', ?, 'unchanged_baseline', NULL, NULL, ?, ?, ?)""",
                (
                    new_id("wchg"),
                    session_id,
                    pl["root_path"],
                    f"Captured baseline manifest ({len(pl['manifest'])} file(s)) for {pl['root_path']}",
                    jdump({"file_count": len(pl["manifest"]), "access_mode": pl["access_mode"]}),
                    now,
                ),
            )
        for u in clean_urls:
            c.execute(
                """INSERT INTO work_watched_urls (
                    id, session_id, url, label, last_status, active, created_at, updated_at
                ) VALUES (?, ?, ?, ?, 'pending', 1, ?, ?)""",
                (new_id("wurl"), session_id, u, u[:120], now, now),
            )

    if clean_file_ids:
        file_ing_svc.attach_files_to_target(
            clean_file_ids,
            project_id=project_id,
            work_session_id=session_id,
        )

    registered_keys = _register_compiled_dag_contracts(project_id, run_id, compiled)
    wm.create_working_checkpoint(
        project_id,
        boundary_type="task_boundary",
        next_action={"action": f"execute_{registered_keys[0]}" if registered_keys else "idle"},
        delta_summary={
            "work_session_id": session_id,
            "compiled_dag_nodes": registered_keys,
            "proposal_origin": compiled.get("proposal_origin"),
        },
        created_by=actor,
    )
    return get_work_session(session_id)


def list_work_sessions(limit: int = 50) -> List[Dict[str, Any]]:
    """List Work Mode sessions ordered by most recent activity."""
    c = get_db_connection()
    try:
        rows = c.execute(
            "SELECT * FROM work_sessions ORDER BY updated_at DESC LIMIT ?",
            (int(limit),),
        ).fetchall()
        out: List[Dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            compiled = jload(d.get("compiled_dag_json"), {})
            tcs = wm.list_task_contracts(d["project_id"])
            verified_count = sum(1 for tc in tcs if tc["status"] == "verified")
            lease_count = c.execute(
                "SELECT COUNT(*) FROM work_workspace_leases WHERE session_id = ? AND active = 1",
                (d["id"],),
            ).fetchone()[0]
            pending_apr = len(approval_manager.list_pending(d["run_id"])) if d.get("run_id") else 0
            out.append({
                "id": d["id"],
                "project_id": d["project_id"],
                "run_id": d.get("run_id"),
                "title": d["title"],
                "objective": d["objective"],
                "status": d["status"],
                "autonomy_tier": int(d["autonomy_tier"]),
                "allow_web_access": bool(d["allow_web_access"]),
                "node_count": int(compiled.get("node_count") or len(tcs)),
                "verified_node_count": verified_count,
                "lease_count": int(lease_count),
                "pending_approvals_count": pending_apr,
                "replan_count": int(d.get("replan_count") or 0),
                "max_replans": int(d.get("max_replans") or 3),
                "last_change_scan_at": d.get("last_change_scan_at"),
                "created_by": d["created_by"],
                "created_at": d["created_at"],
                "updated_at": d["updated_at"],
            })
        return out
    finally:
        c.close()


def get_work_session(session_id: str) -> Dict[str, Any]:
    """Return full Work session state, compiled DAG + contract statuses, leases, snapshots, changes, and approvals."""
    c = get_db_connection()
    try:
        row = c.execute("SELECT * FROM work_sessions WHERE id = ?", (session_id,)).fetchone()
        if not row:
            raise NotFound(f"Work session '{session_id}' not found.")
        d = dict(row)
        lease_rows = [
            dict(r) for r in c.execute(
                "SELECT * FROM work_workspace_leases WHERE session_id = ? ORDER BY created_at ASC",
                (session_id,),
            ).fetchall()
        ]
        url_rows = [
            dict(r) for r in c.execute(
                "SELECT * FROM work_watched_urls WHERE session_id = ? ORDER BY created_at ASC",
                (session_id,),
            ).fetchall()
        ]
        snap_rows = [
            {k: v for k, v in dict(r).items() if k != "before_content"}
            for r in c.execute(
                "SELECT * FROM work_file_snapshots WHERE session_id = ? ORDER BY created_at DESC LIMIT 50",
                (session_id,),
            ).fetchall()
        ]
        chg_rows = [
            dict(r) for r in c.execute(
                "SELECT * FROM work_change_events WHERE session_id = ? ORDER BY detected_at DESC LIMIT 50",
                (session_id,),
            ).fetchall()
        ]
        linked_watches = []
        if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='standing_watches'").fetchone():
            linked_watches = [
                dict(r) for r in c.execute(
                    """SELECT id, name, topic_category, target_kind, target_ref, status, enabled, last_checked_at
                         FROM standing_watches
                        WHERE linked_work_session_id = ?
                        ORDER BY updated_at DESC""",
                    (session_id,),
                ).fetchall()
            ]
        linked_studio_runs = []
        if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='software_studio_runs'").fetchone():
            linked_studio_runs = [
                dict(r) for r in c.execute(
                    """SELECT id, title, status, current_iteration, baseline_tests_run, baseline_tests_passed,
                              mutants_total, mutants_killed, mutation_score, sandbox_backend, updated_at
                         FROM software_studio_runs
                        WHERE work_session_id = ?
                        ORDER BY updated_at DESC""",
                    (session_id,),
                ).fetchall()
            ]
    finally:
        c.close()

    from app.services.orchestration import file_ingestion as file_ing_svc
    ingested_files = file_ing_svc.list_ingested_files(work_session_id=session_id)

    compiled = jload(d.get("compiled_dag_json"), {})
    contracts = wm.list_task_contracts(d["project_id"])
    contracts_by_key = {tc["task_key"]: tc for tc in contracts}

    enriched_nodes: List[Dict[str, Any]] = []
    for n in compiled.get("compiled_nodes", []):
        tc = contracts_by_key.get(n["task_key"], {})
        receipt = tc.get("verification_receipt") or {}
        enriched_nodes.append({
            **n,
            "contract_status": tc.get("status", "pending"),
            "output_artifact_ids": tc.get("output_artifact_ids", []),
            "output_summary": tc.get("output_summary", {}),
            "blocker_conditions": tc.get("blocker_conditions", []),
            "receipt_verified": bool(receipt.get("overall_passed") is True and receipt.get("signature")),
            "receipt_signature_prefix": str(receipt.get("signature") or "")[:16],
        })

    leases_out = []
    for lr in lease_rows:
        latest_m = jload(lr.get("latest_manifest_json"), {})
        leases_out.append({
            "id": lr["id"],
            "root_path": lr["root_path"],
            "access_mode": lr["access_mode"],
            "include_globs": jload(lr.get("include_globs_json"), ["**/*"]),
            "exclude_globs": jload(lr.get("exclude_globs_json"), DEFAULT_EXCLUDE_GLOBS),
            "tracked_file_count": len(latest_m),
            "active": bool(lr["active"]),
            "created_at": lr["created_at"],
            "updated_at": lr["updated_at"],
        })

    changes_out = [
        {
            **cr,
            "detail": jload(cr.get("detail_json"), {}),
        }
        for cr in chg_rows
    ]

    pending_approvals = approval_manager.list_pending(d["run_id"]) if d.get("run_id") else []
    artifacts = artifact_manager.list_artifacts(d["project_id"])
    auth_state = wm.derive_authoritative_project_state(d["project_id"])

    return {
        "id": d["id"],
        "project_id": d["project_id"],
        "run_id": d.get("run_id"),
        "title": d["title"],
        "objective": d["objective"],
        "status": d["status"],
        "autonomy_tier": int(d["autonomy_tier"]),
        "allow_web_access": bool(d["allow_web_access"]),
        "allowed_domains": jload(d.get("allowed_domains_json"), []),
        "max_dag_nodes": int(d["max_dag_nodes"]),
        "max_replans": int(d["max_replans"]),
        "replan_count": int(d["replan_count"]),
        "last_change_scan_at": d.get("last_change_scan_at"),
        "created_by": d["created_by"],
        "created_at": d["created_at"],
        "updated_at": d["updated_at"],
        "compiled_dag": {
            **compiled,
            "compiled_nodes": enriched_nodes,
        },
        "workspace_leases": leases_out,
        "watched_urls": url_rows,
        "linked_standing_watches": linked_watches,
        "linked_studio_runs": linked_studio_runs,
        "ingested_files": ingested_files,
        "file_snapshots": snap_rows,
        "change_events": changes_out,
        "pending_approvals": pending_approvals,
        "artifacts": artifacts,
        "working_memory_summary": {
            "cycle_phase": auth_state["cycle_phase"],
            "requirement_revision": auth_state["current_requirement_revision"]["revision_number"],
            "state_revision": auth_state["state_revision"],
            "verified_tasks_count": len(auth_state["completed_and_independently_checked"]["verified_tasks"]),
            "verified_artifacts_count": len(auth_state["completed_and_independently_checked"]["verified_artifacts"]),
            "next_action": auth_state["next_action"],
        },
    }


# ---------------------------------------------------------------------------
# 4. Dataflow Reference Resolution & Block Execution Helpers
# ---------------------------------------------------------------------------

def _lookup_dotted_field(payload: Any, field_path: Optional[str]) -> Any:
    if not field_path:
        return payload
    cur = payload
    for part in field_path.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        elif isinstance(cur, list) and part.isdigit() and 0 <= int(part) < len(cur):
            cur = cur[int(part)]
        else:
            raise WorkModeError(f"Cannot resolve field '{field_path}' (missing segment '{part}') in upstream output.")
    return cur


def resolve_node_inputs(
    raw_inputs: Any,
    upstream_outputs_by_key: Dict[str, Dict[str, Any]],
) -> Any:
    """Resolve `$ref:<upstream_task_key>[.<dotted.field>]` tokens against verified upstream outputs."""
    if isinstance(raw_inputs, str):
        m = cdag.REF_TOKEN_RE.match(raw_inputs.strip())
        if m:
            up_key, field_path = m.group(1), m.group(2)
            if up_key not in upstream_outputs_by_key:
                raise WorkModeError(f"Upstream task '{up_key}' output is not available for '$ref:{up_key}'.")
            return _lookup_dotted_field(upstream_outputs_by_key[up_key], field_path)
        return raw_inputs
    if isinstance(raw_inputs, dict):
        return {k: resolve_node_inputs(v, upstream_outputs_by_key) for k, v in raw_inputs.items()}
    if isinstance(raw_inputs, list):
        return [resolve_node_inputs(x, upstream_outputs_by_key) for x in raw_inputs]
    return raw_inputs


def _load_verified_upstream_outputs(project_id: str) -> Dict[str, Dict[str, Any]]:
    """Load verified upstream step payloads from CAS artifacts or task contract output summaries."""
    tcs = wm.list_task_contracts(project_id)
    outputs: Dict[str, Dict[str, Any]] = {}
    for tc in tcs:
        if tc["status"] != "verified":
            continue
        tkey = tc["task_key"]
        payload: Dict[str, Any] = {}
        art_ids = tc.get("output_artifact_ids") or []
        if art_ids:
            try:
                resolved_meta = artifact_manager.resolve_for_download(project_id, art_ids[-1])
                raw_bytes = resolved_meta["path"].read_bytes()
                if raw_bytes:
                    txt = raw_bytes.decode("utf-8", errors="replace")
                    try:
                        parsed = json.loads(txt)
                        if isinstance(parsed, dict):
                            payload = parsed
                        else:
                            payload = {"data": parsed, "text": txt}
                    except ValueError:
                        payload = {"text": txt, "sanitized_text": txt}
            except Exception:
                pass
        if not payload:
            out_sum = tc.get("output_summary") or {}
            payload = out_sum.get(f"{tkey}_metrics") or out_sum
        outputs[tkey] = payload
    return outputs


def _select_active_lease(
    session_id: str,
    requested_workspace_path: Optional[str],
    *,
    require_write: bool = False,
) -> Dict[str, Any]:
    c = get_db_connection()
    try:
        rows = [
            dict(r) for r in c.execute(
                "SELECT * FROM work_workspace_leases WHERE session_id = ? AND active = 1 ORDER BY created_at ASC",
                (session_id,),
            ).fetchall()
        ]
    finally:
        c.close()

    if not rows:
        raise WorkModeError("No active workspace lease is attached to this Work session.")

    selected = None
    if requested_workspace_path and str(requested_workspace_path).strip():
        req_res = Path(str(requested_workspace_path).strip()).resolve()
        for r in rows:
            root_res = Path(r["root_path"]).resolve()
            if req_res == root_res or req_res.is_relative_to(root_res):
                selected = r
                break
        if selected is None:
            raise WorkModeError(f"Requested workspace path '{requested_workspace_path}' is outside leased roots.")
    else:
        selected = rows[0]

    if require_write and selected["access_mode"] != "read_write":
        raise WorkModeError(f"Workspace lease '{selected['root_path']}' is read_only; write rejected.")
    return selected


def _default_web_fetch(url: str, timeout_seconds: float = 8.0, max_chars: int = 12000) -> Dict[str, Any]:
    """Fetch a public HTTPS URL via socket-pinned `SecureFetcher` + `DocumentExtractor` + directive stripping."""
    from urllib.parse import urlparse
    from app.services.research.extraction import DocumentExtractor, detect_challenge_page
    from app.services.research.policy import ResearchSecurityPolicy
    from app.services.research.retrieval import SecureFetcher

    parsed_req = urlparse(str(url or "").strip())
    if parsed_req.scheme.lower() != "https" or not parsed_req.hostname:
        raise WorkModeError(f"Work Mode web fetch requires an explicit https:// URL (got '{url}').")

    https_policy = ResearchSecurityPolicy(allowed_schemes={"https"}, allowed_ports={443})
    fetcher = SecureFetcher(policy=https_policy)
    res = fetcher.fetch(url, timeout_seconds=min(15.0, max(1.0, float(timeout_seconds))), max_bytes=2_000_000)
    if not res.is_success or res.status_code != 200:
        raise WorkModeError(f"Web fetch failed for '{url}' (HTTP {res.status_code}): {res.error_message}")
    if not str(res.final_url or "").lower().startswith("https://"):
        raise WorkModeError(f"Rejected HTTPS-to-HTTP redirect downgrade on '{url}' -> '{res.final_url}'.")
    doc = DocumentExtractor().extract(res.content_bytes, res.content_type, res.final_url)
    raw_html = res.content_bytes.decode("utf-8", errors="replace") if "html" in (res.content_type or "").lower() else ""
    challenge = detect_challenge_page(doc.title, doc.clean_text, raw_html)
    if challenge:
        raise WorkModeError(f"Target URL '{url}' gated by anti-bot challenge ({challenge}); halting per policy.")

    guard = intake_mod.inspect_untrusted_source_for_directive_injection(doc.clean_text, source_id=res.final_url)
    sanitized = guard["sanitized_text"][:int(max_chars)]
    raw_sha = hashlib.sha256(res.content_bytes).hexdigest()
    ext_sha = hashlib.sha256(doc.clean_text.encode("utf-8")).hexdigest()
    return {
        "schema": "qc.work_web_snapshot.v1",
        "requested_url": url,
        "final_url": res.final_url,
        "status_code": res.status_code,
        "content_type": res.content_type,
        "title": doc.title,
        "raw_sha256": raw_sha,
        "extracted_sha256": ext_sha,
        "contains_injection_attempt": guard["contains_injection_attempt"],
        "flagged_directives": guard["flagged_directives"],
        "sanitized_text": sanitized,
    }


def _sanitized_child_env() -> Dict[str, str]:
    """Strip secrets, tokens, and controller keys before spawning any bounded child command."""
    blocked_substrings = ("SECRET", "TOKEN", "PASSWORD", "API_KEY", "PRIVATE_KEY", "CREDENTIAL")
    clean: Dict[str, str] = {}
    for k, v in os.environ.items():
        ku = k.upper()
        if ku.startswith("QC_") or any(b in ku for b in blocked_substrings):
            continue
        clean[k] = v
    return clean


def _execute_bounded_command_step(
    argv: List[str],
    cwd: Path,
    timeout_seconds: float = 20.0,
    expected_exit_code: int = 0,
) -> Dict[str, Any]:
    """Execute an argv command inside Windows Kernel Job Object (`run_bounded_process`) or POSIX timeout boundary."""
    bounded_timeout = min(30.0, max(1.0, float(timeout_seconds)))
    clean_argv = [str(a) for a in argv]
    env = _sanitized_child_env()

    if os.name == "nt":
        from vps_agent.bounded_process import run_bounded_process
        proc_res = run_bounded_process(
            clean_argv,
            cwd=str(cwd),
            env=env,
            timeout_seconds=bounded_timeout,
        )
        return {
            "schema": "qc.work_command_execution.v1",
            "argv": clean_argv,
            "cwd": str(cwd),
            "returncode": proc_res.returncode,
            "expected_exit_code": int(expected_exit_code),
            "reason": proc_res.reason,
            "cleanup_confirmed": proc_res.cleanup_confirmed,
            "containment_boundary": proc_res.boundary,
            "elapsed_seconds": round(proc_res.elapsed_seconds, 4),
            "stdout": proc_res.stdout[:16000],
            "stderr": proc_res.stderr[:16000],
        }

    # POSIX fallback
    import time as _t
    t0 = _t.monotonic()
    try:
        cp = subprocess.run(
            clean_argv,
            cwd=str(cwd),
            env=env,
            capture_output=True,
            text=True,
            timeout=bounded_timeout,
            check=False,
        )
        return {
            "schema": "qc.work_command_execution.v1",
            "argv": clean_argv,
            "cwd": str(cwd),
            "returncode": cp.returncode,
            "expected_exit_code": int(expected_exit_code),
            "reason": "completed",
            "cleanup_confirmed": True,
            "containment_boundary": "posix_subprocess_timeout",
            "elapsed_seconds": round(_t.monotonic() - t0, 4),
            "stdout": (cp.stdout or "")[:16000],
            "stderr": (cp.stderr or "")[:16000],
        }
    except subprocess.TimeoutExpired as te:
        return {
            "schema": "qc.work_command_execution.v1",
            "argv": clean_argv,
            "cwd": str(cwd),
            "returncode": 124,
            "expected_exit_code": int(expected_exit_code),
            "reason": "timeout",
            "cleanup_confirmed": True,
            "containment_boundary": "posix_subprocess_timeout",
            "elapsed_seconds": round(_t.monotonic() - t0, 4),
            "stdout": str(te.stdout or "")[:8000],
            "stderr": str(te.stderr or "")[:8000],
        }


# ---------------------------------------------------------------------------
# 5. Autonomous Step Execution, Approval Parking & Snapshot Rollback
# ---------------------------------------------------------------------------

def _work_action_approval_subject(task_key: str, block_id: str, resolved_inputs: Any) -> str:
    """Bind Work Mode human approval to exact SHA-256 digest of (block_id, resolved_inputs)."""
    canonical = json.dumps({"block_id": block_id, "inputs": resolved_inputs}, sort_keys=True, default=str)
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:24]
    return f"{task_key}:{digest}"

_WORK_SESSION_LOCKS_GUARD = threading.Lock()
_WORK_SESSION_LOCKS: Dict[str, threading.RLock] = {}


def _get_work_session_lock(session_id: str) -> threading.RLock:
    with _WORK_SESSION_LOCKS_GUARD:
        lk = _WORK_SESSION_LOCKS.get(session_id)
        if lk is None:
            lk = threading.RLock()
            _WORK_SESSION_LOCKS[session_id] = lk
        return lk


def advance_work_session(
    session_id: str,
    *,
    max_steps: int = 8,
    actor: str = "orchestrator",
    web_fetch_fn: Optional[Callable[[str, float, int], Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Advance a Work Mode session across ready Compositional DAG steps with Tier 0/1/2 enforcement."""
    with _get_work_session_lock(session_id):
        return _advance_work_session_locked(
            session_id,
            max_steps=max_steps,
            actor=actor,
            web_fetch_fn=web_fetch_fn,
        )


def _advance_work_session_locked(
    session_id: str,
    *,
    max_steps: int = 8,
    actor: str = "orchestrator",
    web_fetch_fn: Optional[Callable[[str, float, int], Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    sess = get_work_session(session_id)
    project_id = sess["project_id"]
    run_id = sess["run_id"]

    if sess["status"] in ("paused", "cancelled"):
        return {
            "session_id": session_id,
            "status": sess["status"],
            "steps_executed": [],
            "detail": f"Work session is currently {sess['status']}.",
        }

    wm.reconcile_crash_publication_journal(project_id)
    fetch_helper = web_fetch_fn or _default_web_fetch
    compiled_nodes_by_key = {n["task_key"]: n for n in sess["compiled_dag"].get("compiled_nodes", [])}
    topo_order = sess["compiled_dag"].get("topological_order") or list(compiled_nodes_by_key.keys())

    steps_executed: List[Dict[str, Any]] = []

    for _ in range(max(1, int(max_steps))):
        tcs = {tc["task_key"]: tc for tc in wm.list_task_contracts(project_id)}
        next_key: Optional[str] = None
        for k in topo_order:
            tc = tcs.get(k)
            if not tc:
                continue
            if tc["status"] in ("pending", "ready", "stale"):
                if all(tcs.get(dep, {}).get("status") == "verified" for dep in tc["depends_on_task_keys"]):
                    next_key = k
                    break

        if not next_key:
            break

        node = compiled_nodes_by_key[next_key]
        tc = tcs[next_key]
        block_id = node["block_id"]
        verifier_fn = deliberate_loop.REGISTERED_CONTROLLER_VERIFIERS.get(node["verifier_id"])

        # Refresh stale contract revision binding if invalidated by change scan / steering
        ledger = intake_mod.load_durable_requirement_ledger(project_id)
        if tc["status"] == "stale" or int(tc["bound_requirement_revision"]) != int(ledger.revision_number):
            wm.register_task_contract(
                project_id,
                run_id=run_id,
                task_key=next_key,
                purpose=tc["purpose"],
                expected_output=tc["expected_output"],
                bound_requirement_revision=ledger.revision_number,
                bound_requirement_ids=tc["bound_requirement_ids"],
                depends_on_task_keys=tc["depends_on_task_keys"],
                interfaces=tc["interfaces"],
                acceptance_checks=tc["acceptance_checks"],
                selected_tool=tc["selected_tool"],
                validated_arguments=tc["validated_arguments"],
                expected_observation=tc["expected_observation"],
                verification_method=tc["verification_method"],
                verifier_id=tc["verifier_id"],
                authority_scope=tc["authority_scope"],
                permitted_effects=tc["permitted_effects"],
                status="ready",
            )
            tc = wm.get_task_contract(project_id, next_key) or tc

        # Resolve `$ref:` dataflow bindings from verified upstream outputs
        upstream_outputs = _load_verified_upstream_outputs(project_id)
        try:
            resolved_inputs = resolve_node_inputs(node["inputs"], upstream_outputs)
        except WorkModeError as ref_err:
            with db_transaction() as c:
                c.execute(
                    "UPDATE project_task_contracts SET status='blocked', blocker_conditions_json=?, updated_at=? WHERE project_id=? AND task_key=?",
                    (jdump([str(ref_err)]), now_iso(), project_id, next_key),
                )
                c.execute("UPDATE work_sessions SET status='blocked', updated_at=? WHERE id=?", (now_iso(), session_id))
            steps_executed.append({"task_key": next_key, "block_id": block_id, "status": "blocked", "reason": str(ref_err)})
            break

        # Tiered Autonomy & Human Approval Gate Check (bound to SHA-256 of resolved inputs)
        if node.get("requires_human_approval") and run_id:
            approval_subject = _work_action_approval_subject(next_key, block_id, resolved_inputs)
            with db_transaction() as c:
                run_obj = get_run(run_id, c)
                approved = approval_manager.has_approval(c, run_id, "action", approval_subject)
                if not approved:
                    # Supersede any stale pending approval for this task_key whose resolved inputs changed
                    c.execute(
                        "UPDATE orchestration_approvals SET status='superseded' WHERE run_id=? AND kind='action' AND status='pending' AND (subject_id=? OR subject_id LIKE ?)",
                        (run_id, next_key, f"{next_key}:%"),
                    )
                    preview = json.dumps(resolved_inputs, default=str)[:260]
                    apr_id = approval_manager.request_approval(
                        c,
                        run_obj,
                        kind="action",
                        subject_id=approval_subject,
                        requested_action=f"[Work {session_id}] {next_key} ({block_id}): {node.get('autonomy_reason')} | inputs={preview}",
                        risk="high" if int(node.get("effective_autonomy_tier", 2)) >= 2 else "medium",
                    )
                    c.execute(
                        "UPDATE work_sessions SET status='awaiting_approval', updated_at=? WHERE id=?",
                        (now_iso(), session_id),
                    )
                    steps_executed.append({
                        "task_key": next_key,
                        "block_id": block_id,
                        "status": "awaiting_approval",
                        "approval_id": apr_id,
                        "reason": node.get("autonomy_reason"),
                    })
                    return {
                        "session_id": session_id,
                        "status": "awaiting_approval",
                        "pending_approval_id": apr_id,
                        "parked_on_task_key": next_key,
                        "steps_executed": steps_executed,
                    }

        # Claim task contract execution atomically via DB CAS before executing side effects
        with db_transaction() as c:
            claim_cur = c.execute(
                """UPDATE project_task_contracts
                      SET status = 'running',
                          updated_at = ?
                    WHERE project_id = ? AND task_key = ? AND status IN ('pending', 'ready', 'stale')""",
                (now_iso(), project_id, next_key),
            )
            if claim_cur.rowcount != 1:
                continue

        # Execute the typed building block and commit via revision-fenced `execute_checkpointed_work_boundary`
        try:
            obs_payload, statement, epi_category, out_bytes = _run_single_dag_block(
                session=sess,
                task_key=next_key,
                block_id=block_id,
                inputs=resolved_inputs,
                upstream_outputs=upstream_outputs,
                web_fetch_fn=fetch_helper,
            )
            boundary_res = wm.execute_checkpointed_work_boundary(
                project_id,
                next_key,
                lambda _pkt: {
                    "epistemic_category": epi_category,
                    "statement": statement,
                    "observation_payload": obs_payload,
                    "publish_artifact": {
                        "filename": node["expected_output"],
                        "content_bytes": out_bytes,
                    },
                    "output_summary": {
                        f"{next_key}_metrics": {
                            "block_id": block_id,
                            "output_port_type": node["output_port_type"],
                            "verified": True,
                        },
                        "decision_summary": f"Completed '{next_key}' ({block_id}) -> {node['output_port_type']}",
                    },
                    "next_action": "continue_work_dag",
                },
                verifier_fn=verifier_fn,
            )
            step_status = boundary_res["task_status"]
            if step_status == "verified" and block_id == "synthesize_verified_deliverable":
                try:
                    rep_title_v = str(obs_payload.get("title") or f"Work Session Deliverable — {sess['title']}")
                    md_preview_v = str(obs_payload.get("markdown_preview") or "")
                    verified_desc = f"Verified Work Mode deliverable for session {session_id}\n\n{md_preview_v[:900]}"
                    art_ref_id = str(boundary_res.get("published_artifact_id") or "")
                    existing_delivs_v = deliv_svc.list_deliverables(project_id)
                    if existing_delivs_v:
                        deliv_svc.update_deliverable(
                            existing_delivs_v[0]["id"],
                            user="work_mode",
                            name=rep_title_v[:140],
                            description=verified_desc,
                            artifact_references=art_ref_id or None,
                        )
                    else:
                        deliv_svc.create_deliverable(
                            project_id=project_id,
                            name=rep_title_v[:140],
                            deliverable_type="document",
                            created_by="work_mode",
                            description=verified_desc,
                        )
                except Exception as de:
                    logger.warning("Post-verification deliverable promotion failed for session %s: %s", session_id, de)
            steps_executed.append({
                "task_key": next_key,
                "block_id": block_id,
                "status": step_status,
                "artifact_id": boundary_res.get("published_artifact_id"),
            })
            if step_status != "verified":
                with db_transaction() as c:
                    c.execute("UPDATE work_sessions SET status='blocked', updated_at=? WHERE id=?", (now_iso(), session_id))
                break
        except Exception as exc:
            err_text = f"{type(exc).__name__}: {exc}"
            wm.record_epistemic_item(
                project_id,
                epistemic_category="verification_failure",
                statement=f"Work step '{next_key}' ({block_id}) failed: {err_text}",
                verification_status="blocked",
                run_id=run_id,
                task_key=next_key,
            )
            with db_transaction() as c:
                c.execute(
                    "UPDATE project_task_contracts SET status='blocked', blocker_conditions_json=?, updated_at=? WHERE project_id=? AND task_key=?",
                    (jdump([err_text]), now_iso(), project_id, next_key),
                )
                c.execute("UPDATE work_sessions SET status='blocked', updated_at=? WHERE id=?", (now_iso(), session_id))
            steps_executed.append({
                "task_key": next_key,
                "block_id": block_id,
                "status": "blocked",
                "reason": err_text,
            })
            break

    # Final session status evaluation
    final_tcs = wm.list_task_contracts(project_id)
    integ = wm.verify_project_task_integration(project_id)
    if final_tcs and all(tc["status"] == "verified" for tc in final_tcs) and integ["integration_verified"]:
        new_status = "completed"
        context_manager.save_project_memory_state(
            project_id,
            run_id=run_id,
            current_cycle_phase="completed",
            next_action={"action": "delivered", "status": "verified_for_scope"},
        )
        sync_run_state_with_working_memory(project_id, "COMPLETED", actor=actor, reason="Work session compositional DAG completed")
    elif any(tc["status"] in ("blocked", "failed") for tc in final_tcs):
        new_status = "blocked"
        sync_run_state_with_working_memory(project_id, "BLOCKED", actor=actor, reason="Work session encountered a blocker")
    else:
        new_status = "active"

    with db_transaction() as c:
        c.execute("UPDATE work_sessions SET status=?, updated_at=? WHERE id=?", (new_status, now_iso(), session_id))

    return {
        "session_id": session_id,
        "project_id": project_id,
        "status": new_status,
        "steps_executed": steps_executed,
        "integration_check": integ,
    }


def _run_single_dag_block(
    *,
    session: Dict[str, Any],
    task_key: str,
    block_id: str,
    inputs: Dict[str, Any],
    upstream_outputs: Dict[str, Dict[str, Any]],
    web_fetch_fn: Callable[[str, float, int], Dict[str, Any]],
) -> Tuple[Dict[str, Any], str, str, bytes]:
    """Execute one validated compositional DAG building block and return (payload, statement, category, artifact_bytes)."""
    session_id = session["id"]
    project_id = session["project_id"]

    if block_id == "workspace_inspect":
        lease = _select_active_lease(session_id, inputs.get("workspace_path"), require_write=False)
        default_globs = ["*.py", "*.md", "*.json", "*.txt", "*.toml", "*.csv", "*.yaml", "*.yml", "*.html", "*.js", "*.css"]
        obs = tool_catalogue.GLOBAL_TOOL_CATALOGUE.execute_tool(
            "inspect_repository_workspace",
            {
                "workspace_path": lease["root_path"],
                "include_globs": inputs.get("include_globs") or default_globs,
                "max_file_chars": int(inputs.get("max_file_chars") or 8000),
            },
        )["result"]
        b = json.dumps(obs, indent=2, sort_keys=True).encode("utf-8")
        return (
            obs,
            f"Inspected leased workspace '{lease['root_path']}' ({obs.get('file_count', 0)} file(s)).",
            "source_observation",
            b,
        )

    if block_id == "workspace_read_file":
        lease = _select_active_lease(session_id, inputs.get("workspace_path"), require_write=False)
        target = resolve_scoped_file_within_lease(Path(lease["root_path"]), str(inputs["rel_path"]), must_exist=True)
        if target.stat().st_size > MAX_SNAPSHOT_FILE_BYTES:
            raise WorkModeError(f"File '{inputs['rel_path']}' exceeds {MAX_SNAPSHOT_FILE_BYTES} byte read budget.")
        raw_text = target.read_text(encoding="utf-8", errors="replace")
        obs = tool_catalogue.GLOBAL_TOOL_CATALOGUE.execute_tool(
            "inspect_document_or_repo",
            {
                "content_or_path": raw_text,
                "source_id": str(inputs["rel_path"]),
                "max_chars": int(inputs.get("max_chars") or 20000),
            },
        )
        payload = {
            "schema": "qc.work_document_read.v1",
            "rel_path": str(inputs["rel_path"]),
            "sha256": obs["sha256"],
            "contains_injection_attempt": obs["contains_injection_attempt"],
            "flagged_directives": obs["flagged_directives"],
            "sanitized_text": obs["sanitized_text"],
        }
        return (
            payload,
            f"Read and sanitized workspace file '{inputs['rel_path']}' (sha256={obs['sha256'][:12]}).",
            "source_observation",
            json.dumps(payload, indent=2, sort_keys=True).encode("utf-8"),
        )

    if block_id == "web_retrieve_snapshot":
        if not session["allow_web_access"]:
            raise WorkModeError("Web access is disabled for this Work session.")
        from urllib.parse import urlparse

        url = str(inputs["url"]).strip()
        parsed_u = urlparse(url)
        if parsed_u.scheme.lower() != "https" or not parsed_u.hostname:
            raise WorkModeError(f"Runtime web_retrieve_snapshot URL '{url}' must use https://.")
        domain_allowlist = [str(d).strip().lower() for d in (session.get("allowed_domains") or []) if str(d).strip()]
        req_host = (parsed_u.hostname or "").lower()
        if domain_allowlist and not any(req_host == d or req_host.endswith("." + d) for d in domain_allowlist):
            raise WorkModeError(f"Host '{req_host}' is not in session allowed_domains {domain_allowlist}.")

        snap = web_fetch_fn(
            url,
            float(inputs.get("timeout_seconds") or 8.0),
            int(inputs.get("max_chars") or 12000),
        )
        final_u = str(snap.get("final_url") or url).strip()
        parsed_final = urlparse(final_u)
        if parsed_final.scheme.lower() != "https":
            raise WorkModeError(f"Rejected non-HTTPS final URL '{final_u}' for '{url}'.")
        final_host = (parsed_final.hostname or "").lower()
        if domain_allowlist and not any(final_host == d or final_host.endswith("." + d) for d in domain_allowlist):
            raise WorkModeError(f"Redirected host '{final_host}' is not in session allowed_domains {domain_allowlist}.")
        # Update watched URL hash if this URL is tracked on the session
        with db_transaction() as c:
            c.execute(
                """UPDATE work_watched_urls
                   SET baseline_sha256 = COALESCE(baseline_sha256, ?),
                       latest_sha256 = ?,
                       last_checked_at = ?,
                       last_status = 'ok',
                       consecutive_failures = 0,
                       updated_at = ?
                 WHERE session_id = ? AND url = ?""",
                (snap["extracted_sha256"], snap["extracted_sha256"], now_iso(), now_iso(), session_id, url),
            )
        return (
            snap,
            f"Retrieved SSRF-pinned HTTPS snapshot from '{snap['final_url']}' (sha256={snap['extracted_sha256'][:12]}).",
            "source_observation",
            json.dumps(snap, indent=2, sort_keys=True).encode("utf-8"),
        )

    if block_id == "web_search_discovery":
        if not session["allow_web_access"]:
            raise WorkModeError("Web access is disabled for this Work session.")
        queries = [str(q).strip() for q in (inputs.get("queries") or []) if str(q).strip()]
        fts_obs = tool_catalogue.GLOBAL_TOOL_CATALOGUE.execute_tool(
            "search_and_retrieve_sources",
            {"project_id": project_id, "queries": queries},
        )["result"]
        results_list: List[Dict[str, Any]] = [
            {"origin": "epistemic_memory", "title": s.get("id"), "snippet": s.get("statement")}
            for s in (fts_obs.get("sources") or []) + (fts_obs.get("claims") or [])
        ]
        if inputs.get("include_web", False):
            try:
                from app.services.research.providers.duckduckgo import DuckDuckGoProvider
                ddg = DuckDuckGoProvider()
                for q in queries[:3]:
                    for hit in ddg.search(q, max_results=int(inputs.get("max_results") or 5)):
                        guard = intake_mod.inspect_untrusted_source_for_directive_injection(hit.snippet or "", source_id=hit.url)
                        results_list.append({
                            "origin": "web_search",
                            "url": hit.url,
                            "title": hit.title,
                            "snippet": guard["sanitized_text"][:400],
                        })
            except Exception as exc:
                logger.info("External web search provider skipped/offline (%s); using epistemic results.", exc)
        payload = {
            "schema": "qc.work_search_discovery.v1",
            "queries": queries,
            "result_count": len(results_list),
            "results": results_list,
        }
        return (
            payload,
            f"Executed {len(queries)} discovery query(ies) returning {len(results_list)} result(s).",
            "source_observation",
            json.dumps(payload, indent=2, sort_keys=True).encode("utf-8"),
        )

    if block_id == "extract_structured_table":
        src_val = inputs.get("source_text")
        if isinstance(src_val, (list, dict)):
            src_str = json.dumps(src_val)
        else:
            src_str = str(src_val or "")
        extracted = extract_structured_table_records(
            src_str,
            format_hint=inputs.get("format_hint"),
            required_columns=inputs.get("required_columns"),
        )
        if extracted["missing_required_columns"]:
            raise WorkModeError(f"Extracted table is missing required columns: {extracted['missing_required_columns']}")
        return (
            extracted,
            f"Extracted {extracted['row_count']} structured record(s) ({extracted['detected_format']}, columns={extracted['columns']}).",
            "derived_result",
            json.dumps(extracted, indent=2, sort_keys=True).encode("utf-8"),
        )

    if block_id == "analyze_tabular_dataset":
        obs = tool_catalogue.GLOBAL_TOOL_CATALOGUE.execute_tool(
            "analyze_structured_dataset",
            {
                "rows": inputs.get("rows") or [],
                "group_by": inputs.get("group_by"),
                "value_field": str(inputs.get("value_field") or "amount"),
                "anomaly_z_threshold": float(inputs.get("anomaly_z_threshold") or 2.0),
            },
        )["result"]
        if obs.get("error"):
            raise WorkModeError(f"Dataset analysis error: {obs['error']}")
        grand_tot = (obs.get("summary") or {}).get("total")
        return (
            obs,
            f"Analyzed {obs.get('row_count', 0)} tabular rows across {len(obs.get('groups') or {})} group(s) (total={grand_tot}).",
            "derived_result",
            json.dumps(obs, indent=2, sort_keys=True).encode("utf-8"),
        )

    if block_id == "reconcile_financial_ledger":
        obs = tool_catalogue.GLOBAL_TOOL_CATALOGUE.execute_tool(
            "decimal_calculate_and_reconcile",
            {"mode": "reconcile", "payload": inputs.get("payload") or {}},
        )["result"]
        return (
            obs,
            f"Reconciled financial ledger with 64-digit Decimal precision (valid={obs.get('valid')}, errors={len(obs.get('errors') or [])}).",
            "derived_result",
            json.dumps(obs, indent=2, sort_keys=True).encode("utf-8"),
        )

    if block_id == "evaluate_options_constraints":
        obs = tool_catalogue.GLOBAL_TOOL_CATALOGUE.execute_tool(
            "compare_options_against_constraints",
            {
                "options": inputs.get("options") or [],
                "constraints": inputs.get("constraints") or {},
                "quantity": int(inputs.get("quantity") or 1),
                "as_of_date": inputs.get("as_of_date"),
            },
        )["result"]
        rec = obs.get("recommended_option") or {}
        return (
            obs,
            f"Evaluated {len(obs.get('evaluated_options') or [])} option(s): {obs.get('feasible_count', 0)} feasible (recommended={rec.get('option_id')}).",
            "derived_result",
            json.dumps(obs, indent=2, sort_keys=True).encode("utf-8"),
        )

    if block_id == "workspace_write_file":
        lease = _select_active_lease(session_id, inputs.get("workspace_path"), require_write=True)
        lease_root = Path(lease["root_path"])
        rel_path_str = str(inputs["rel_path"]).strip()
        target = resolve_scoped_file_within_lease(lease_root, rel_path_str, must_exist=False)

        content_val = inputs.get("content")
        if isinstance(content_val, (dict, list)):
            new_bytes = json.dumps(content_val, indent=2, sort_keys=True).encode("utf-8")
        else:
            new_bytes = str(content_val if content_val is not None else "").encode("utf-8")

        if len(new_bytes) > MAX_SNAPSHOT_FILE_BYTES:
            raise WorkModeError(f"Refusing to write {len(new_bytes)} bytes (exceeds {MAX_SNAPSHOT_FILE_BYTES} byte safety cap).")

        existed_before = target.exists()
        before_bytes: Optional[bytes] = None
        before_sha: Optional[str] = None
        if existed_before:
            if target.stat().st_size > MAX_SNAPSHOT_FILE_BYTES:
                raise WorkModeError(f"Existing file '{rel_path_str}' exceeds snapshot budget; refusing overwrite.")
            before_bytes = target.read_bytes()
            before_sha = hashlib.sha256(before_bytes).hexdigest()

        after_sha = hashlib.sha256(new_bytes).hexdigest()
        snap_id = new_id("wsnap")
        now = now_iso()

        # Persist pre-mutation rollback snapshot BEFORE touching disk!
        with db_transaction() as c:
            c.execute(
                """INSERT INTO work_file_snapshots (
                    id, session_id, lease_id, task_key, rel_path,
                    existed_before, before_sha256, before_content, after_sha256, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    snap_id,
                    session_id,
                    lease["id"],
                    task_key,
                    Path(rel_path_str).as_posix(),
                    1 if existed_before else 0,
                    before_sha,
                    before_bytes,
                    after_sha,
                    now,
                ),
            )

        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(new_bytes)
        disk_sha = hashlib.sha256(target.read_bytes()).hexdigest()
        disk_verified = (disk_sha == after_sha)

        # Refresh lease latest manifest so our own verified write isn't misreported as an unexpected external edit
        updated_manifest = compute_workspace_manifest(
            lease_root,
            include_globs=lease.get("include_globs") or jload(lease.get("include_globs_json"), ["**/*"]),
            exclude_globs=lease.get("exclude_globs") or jload(lease.get("exclude_globs_json"), DEFAULT_EXCLUDE_GLOBS),
        )
        with db_transaction() as c:
            c.execute(
                "UPDATE work_workspace_leases SET latest_manifest_json = ?, updated_at = ? WHERE id = ?",
                (jdump(updated_manifest), now_iso(), lease["id"]),
            )

        payload = {
            "schema": "qc.work_workspace_write.v1",
            "lease_id": lease["id"],
            "workspace_root": str(lease_root),
            "rel_path": Path(rel_path_str).as_posix(),
            "snapshot_id": snap_id,
            "existed_before": existed_before,
            "before_sha256": before_sha,
            "after_sha256": after_sha,
            "bytes_written": len(new_bytes),
            "disk_verified": disk_verified,
        }
        return (
            payload,
            f"Wrote '{rel_path_str}' ({len(new_bytes)} bytes, sha256={after_sha[:12]}, rollback_snapshot={snap_id}).",
            "verified_artifact",
            json.dumps(payload, indent=2, sort_keys=True).encode("utf-8"),
        )

    if block_id == "run_bounded_command":
        lease = _select_active_lease(session_id, inputs.get("workspace_path"), require_write=False)
        argv = inputs.get("argv")
        if not isinstance(argv, list) or not argv:
            raise WorkModeError("run_bounded_command requires a non-empty list 'argv'.")
        cmd_res = _execute_bounded_command_step(
            argv=[str(x) for x in argv],
            cwd=Path(lease["root_path"]),
            timeout_seconds=float(inputs.get("timeout_seconds") or 20.0),
            expected_exit_code=int(inputs.get("expected_exit_code", 0)),
        )
        return (
            cmd_res,
            f"Executed bounded command {cmd_res['argv']} in '{lease['root_path']}' (rc={cmd_res['returncode']}, cleanup={cmd_res['cleanup_confirmed']}).",
            "source_observation",
            json.dumps(cmd_res, indent=2, sort_keys=True).encode("utf-8"),
        )

    if block_id == "verify_web_bundle":
        obs = tool_catalogue.GLOBAL_TOOL_CATALOGUE.execute_tool(
            "verify_web_application_behavior",
            {
                "html_content": str(inputs.get("html_content") or ""),
                "js_content": str(inputs.get("js_content") or ""),
                "css_content": str(inputs.get("css_content") or ""),
                "required_elements": inputs.get("required_elements") or [],
                "interaction_cases": inputs.get("interaction_cases") or [],
            },
        )["result"]
        return (
            obs,
            f"Verified web application bundle (status={obs.get('status')}).",
            "verified_artifact",
            json.dumps(obs, indent=2, sort_keys=True).encode("utf-8"),
        )

    if block_id == "synthesize_verified_deliverable":
        rep_title = str(inputs.get("title") or f"Work Session Deliverable — {session['title']}")
        lines: List[str] = [
            f"# {rep_title}",
            "",
            f"- **Work Session ID**: `{session_id}`",
            f"- **Project ID**: `{project_id}`",
            f"- **Objective**: {session['objective']}",
            f"- **Autonomy Tier**: `Tier {session['autonomy_tier']}`",
            "",
            "## Verified Stage Findings",
        ]
        provenance_entries: List[str] = []
        for up_key, up_payload in upstream_outputs.items():
            summary_json = json.dumps(up_payload, indent=2, sort_keys=True, default=str)
            digest = hashlib.sha256(summary_json.encode("utf-8")).hexdigest()[:16]
            provenance_entries.append(f"- `{up_key}` (payload_sha256_prefix=`{digest}`)")
            lines.append(f"### Stage `{up_key}`")
            if isinstance(up_payload, dict):
                if ("summary" in up_payload or "grand_total" in up_payload) and "groups" in up_payload:
                    gt = (up_payload.get("summary") or {}).get("total") or up_payload.get("grand_total")
                    lines.append(f"- **Rows Analyzed**: `{up_payload.get('row_count')}` | **Grand Total**: `{gt}`")
                    lines.append(f"- **Group Breakdown**: `{json.dumps(up_payload.get('groups'), sort_keys=True)}`")
                elif "valid" in up_payload and "funding_gap" in up_payload:
                    lines.append(f"- **Ledger Valid**: `{up_payload.get('valid')}` | **Funding Gap**: `{up_payload.get('funding_gap')}`")
                    if up_payload.get("errors"):
                        lines.append(f"- **Reconciliation Errors**: `{json.dumps(up_payload.get('errors'))}`")
                elif "recommended_option" in up_payload:
                    rec = up_payload.get("recommended_option") or {}
                    lines.append(f"- **Feasible Options**: `{up_payload.get('feasible_count')}` | **Recommended**: `{rec.get('option_id')}` (`${rec.get('total_cost')}`)")
                elif "final_url" in up_payload and "extracted_sha256" in up_payload:
                    lines.append(f"- **Source URL**: {up_payload.get('final_url')} (`sha256:{up_payload['extracted_sha256'][:16]}`)")
                    lines.append(f"- **Excerpt**: {str(up_payload.get('sanitized_text') or '')[:360]}")
                elif "returncode" in up_payload and "argv" in up_payload:
                    lines.append(f"- **Command**: `{up_payload.get('argv')}` -> `rc={up_payload.get('returncode')}` (`cleanup_confirmed={up_payload.get('cleanup_confirmed')}`)")
                elif "snapshot_id" in up_payload and "rel_path" in up_payload:
                    lines.append(f"- **Workspace File Written**: `{up_payload.get('rel_path')}` (`sha256:{str(up_payload.get('after_sha256'))[:16]}`, snapshot `{up_payload.get('snapshot_id')}`)")
                elif up_payload.get("schema") == "qc.work_ingested_file.v1":
                    lines.append(
                        f"- **Uploaded File Read**: `{up_payload.get('original_filename')}` (`{up_payload.get('detected_format')}`, "
                        f"`sha256:{str(up_payload.get('sha256') or '')[:16]}`, `{up_payload.get('section_count')}` section(s), "
                        f"`{up_payload.get('table_count')}` table(s), `{up_payload.get('row_count')}` row(s))"
                    )
                    if up_payload.get("numeric_summary"):
                        lines.append(f"- **Numeric Column Summary**: `{json.dumps(up_payload.get('numeric_summary'), sort_keys=True)}`")
                    if up_payload.get("sanitized_text"):
                        lines.append(f"- **Extracted Preview**: {str(up_payload.get('sanitized_text'))[:420]}")
                elif up_payload.get("schema") == "qc.ingested_files_comparison.v1":
                    fnames = [str(x.get("original_filename")) for x in (up_payload.get("files_compared") or [])]
                    lines.append(f"- **Compared Files**: `{', '.join(fnames)}`")
                    tcmp = up_payload.get("tabular_comparison")
                    if isinstance(tcmp, dict):
                        lines.append(
                            f"- **Row Delta**: `{tcmp.get('row_count_delta')}` | **Common Columns**: `{tcmp.get('common_columns')}` | "
                            f"**Numeric Deltas**: `{json.dumps(tcmp.get('numeric_column_deltas'), sort_keys=True)}`"
                        )
                        if tcmp.get("keyed_row_diff"):
                            kd = tcmp["keyed_row_diff"]
                            lines.append(
                                f"- **Keyed Row Diff (`{kd.get('join_key_column')}`)**: "
                                f"`+{kd.get('added_count')}` added, `-{kd.get('removed_count')}` removed, `{kd.get('modified_count')}` modified"
                            )
                    pcmp = up_payload.get("prose_comparison") or {}
                    lines.append(f"- **Vocabulary Similarity**: `{pcmp.get('vocabulary_jaccard_similarity')}` | **Char Delta**: `{pcmp.get('char_count_delta')}`")
                elif "file_count" in up_payload:
                    lines.append(f"- **Workspace Files Inspected**: `{up_payload.get('file_count')}`")
                else:
                    lines.append(f"```json\n{summary_json[:900]}\n```")
            lines.append("")

        if inputs.get("use_model_synthesis"):
            try:
                from app.services.inference import send_chat_completion_sync
                resp = send_chat_completion_sync(
                    [
                        {
                            "role": "system",
                            "content": "Summarize ONLY the verified stage findings below concisely. Never invent numbers or uncited claims.",
                        },
                        {"role": "user", "content": "\n".join(lines)[:6000]},
                    ],
                    temperature=0.1,
                    max_tokens=700,
                )
                if resp.get("success") and resp.get("content"):
                    lines.append("## Executive Synthesis (Grounded)")
                    lines.append(str(resp["content"]).strip())
                    lines.append("")
            except Exception:
                pass

        lines.append("## Verification & Provenance Ledger")
        if provenance_entries:
            lines.extend(provenance_entries)
        else:
            lines.append("- Direct single-stage deliverable synthesis.")

        md_text = "\n".join(lines) + "\n"
        md_bytes = md_text.encode("utf-8")

        # Compute required upstream dependency verification before claiming stage provenance
        cur_tc = wm.get_task_contract(project_id, task_key) or {}
        required_up_keys = list(cur_tc.get("depends_on_task_keys") or [])
        all_upstream_verified = all(
            dep_k in upstream_outputs
            and (wm.get_task_contract(project_id, dep_k) or {}).get("status") == "verified"
            for dep_k in required_up_keys
        )

        # Register or refresh neutral pre-verification draft deliverable (promoted to Verified only after verifier passes)
        try:
            draft_desc = (
                f"Draft Work Mode deliverable (pending verification) for session {session_id}\n\n{md_text[:900]}"
            )
            existing_delivs = deliv_svc.list_deliverables(project_id)
            if not existing_delivs:
                deliv_svc.create_deliverable(
                    project_id=project_id,
                    name=rep_title[:140],
                    deliverable_type="document",
                    created_by="work_mode",
                    description=draft_desc,
                )
            else:
                deliv_svc.update_deliverable(
                    existing_delivs[0]["id"],
                    user="work_mode",
                    name=rep_title[:140],
                    description=draft_desc,
                )
        except Exception as de:
            logger.warning("Deliverable registration failed for session %s: %s", session_id, de)

        obs_payload = {
            "schema": "qc.work_deliverable_synthesis.v1",
            "title": rep_title,
            "char_length": len(md_text),
            "provenance_entries_count": len(provenance_entries),
            "required_upstream_count": len(required_up_keys),
            "all_upstream_verified": all_upstream_verified,
            "has_provenance_section": "## Verification & Provenance Ledger" in md_text,
            "markdown_preview": md_text[:1200],
        }
        return (
            obs_payload,
            f"Synthesized candidate Work deliverable '{rep_title}' ({len(md_bytes)} bytes, {len(provenance_entries)} upstream provenance entries).",
            "verified_artifact",
            md_bytes,
        )

    if block_id == "configure_standing_watch":
        from app.services.orchestration import standing_watch as sw_svc
        created_sw = sw_svc.create_standing_watch(
            name=str(inputs["name"]),
            target_kind=str(inputs["target_kind"]),
            target_ref=str(inputs["target_ref"]),
            topic_category=str(inputs.get("topic_category") or "general"),
            diff_strategy=inputs.get("diff_strategy"),
            selector_expr=str(inputs.get("selector_expr") or ""),
            cadence_seconds=int(inputs.get("cadence_seconds") or 3600),
            on_change_action=str(inputs.get("on_change_action") or "publish_verified_alert"),
            linked_work_session_id=session_id if inputs.get("link_current_work_session") else None,
            actor=f"work_session:{session_id}",
        )
        return (
            created_sw,
            f"Registered Standing Watch '{created_sw['name']}' ({created_sw['id']}) on topic '{created_sw['topic_category']}'.",
            "verified_artifact",
            json.dumps(created_sw, indent=2, sort_keys=True).encode("utf-8"),
        )

    if block_id == "propose_multifile_software_bundle":
        from app.services.orchestration import software_studio as studio_svc
        ws_root: Optional[str] = None
        if inputs.get("workspace_path"):
            lease = _select_active_lease(session_id, inputs.get("workspace_path"), require_write=False)
            ws_root = lease["root_path"]
        else:
            active_leases = [l for l in session.get("workspace_leases", []) if l.get("active")]
            if active_leases:
                ws_root = active_leases[0]["root_path"]
        created_run = studio_svc.create_studio_run(
            title=str(inputs["title"]),
            specification=str(inputs.get("specification") or session["objective"]),
            workspace_root=ws_root,
            proposed_files=inputs.get("proposed_files"),
            unified_diff=inputs.get("unified_diff"),
            project_id=project_id,
            work_session_id=session_id,
            min_mutation_score=float(inputs.get("min_mutation_score", 0.80)),
            max_tdd_iterations=int(inputs.get("max_tdd_iterations", 3)),
            actor=f"work_session:{session_id}",
        )
        payload = {
            "schema": "qc.work_software_bundle.v1",
            "studio_run_id": created_run["id"],
            "title": created_run["title"],
            "iteration": created_run["current_iteration"],
            "file_count": len(created_run["files"]),
            "files": [
                {
                    "rel_path": f["rel_path"],
                    "file_role": f["file_role"],
                    "operation": f["operation"],
                    "proposed_sha256": f["proposed_sha256"],
                    "size_bytes": f["size_bytes"],
                }
                for f in created_run["files"]
            ],
        }
        return (
            payload,
            f"Created Multi-File Software Studio bundle '{created_run['title']}' ({created_run['id']}, {len(created_run['files'])} files).",
            "derived_result",
            json.dumps(payload, indent=2, sort_keys=True).encode("utf-8"),
        )

    if block_id == "verify_multifile_mutation_tdd":
        from app.services.orchestration import software_studio as studio_svc
        s_run_id = str(inputs["studio_run_id"]).strip()
        verified_run = studio_svc.verify_studio_run(
            s_run_id,
            auto_repair=bool(inputs.get("auto_repair", False)),
            max_mutants=int(inputs.get("max_mutants") or studio_svc.MAX_MUTANTS_PER_BATCH),
        )
        if verified_run["status"] != "passed_mutation_gate":
            raise WorkModeError(
                f"Studio run '{s_run_id}' did not pass AST Mutation-Gated TDD (status={verified_run['status']}, "
                f"baseline={verified_run['baseline_tests_passed']}/{verified_run['baseline_tests_run']}, "
                f"mutation_score={verified_run['mutation_score']:.2f} < {verified_run['min_mutation_score']:.2f})."
            )
        payload = {
            "schema": "qc.work_mutation_tdd_report.v1",
            "studio_run_id": verified_run["id"],
            "status": verified_run["status"],
            "sandbox_backend": verified_run["sandbox_backend"],
            "pinned_image_sha256": verified_run["pinned_image_sha256"],
            "baseline_tests_run": verified_run["baseline_tests_run"],
            "baseline_tests_passed": verified_run["baseline_tests_passed"],
            "mutants_total": verified_run["mutants_total"],
            "mutants_killed": verified_run["mutants_killed"],
            "mutants_survived": verified_run["mutants_survived"],
            "mutation_score": verified_run["mutation_score"],
            "min_mutation_score": verified_run["min_mutation_score"],
            "latest_bundle_sha256": verified_run["latest_bundle_sha256"],
            "latest_receipt_sha256": verified_run["latest_receipt_sha256"],
        }
        return (
            payload,
            (
                f"Verified Multi-File Software Studio run '{s_run_id}' inside '{verified_run['sandbox_backend']}' "
                f"(tests={verified_run['baseline_tests_passed']}/{verified_run['baseline_tests_run']}, "
                f"mutants_killed={verified_run['mutants_killed']}/{verified_run['mutants_total']}, "
                f"score={verified_run['mutation_score']:.2f})."
            ),
            "verified_artifact",
            json.dumps(payload, indent=2, sort_keys=True).encode("utf-8"),
        )

    if block_id == "apply_verified_multifile_bundle":
        from app.services.orchestration import software_studio as studio_svc
        lease = _select_active_lease(session_id, inputs.get("workspace_path"), require_write=True)
        lease_root = Path(lease["root_path"])
        s_run_id = str(inputs["studio_run_id"]).strip()
        applied = studio_svc.apply_studio_run_to_workspace(
            s_run_id,
            workspace_root=str(lease_root),
            actor=f"work_session:{session_id}",
        )
        updated_manifest = compute_workspace_manifest(
            lease_root,
            include_globs=lease.get("include_globs") or jload(lease.get("include_globs_json"), ["**/*"]),
            exclude_globs=lease.get("exclude_globs") or jload(lease.get("exclude_globs_json"), DEFAULT_EXCLUDE_GLOBS),
        )
        with db_transaction() as c:
            c.execute(
                "UPDATE work_workspace_leases SET latest_manifest_json = ?, updated_at = ? WHERE id = ?",
                (jdump(updated_manifest), now_iso(), lease["id"]),
            )
        return (
            applied,
            f"Atomically applied {applied['applied_count']} mutation-verified file(s) from Studio run '{s_run_id}' to '{lease_root}'.",
            "verified_artifact",
            json.dumps(applied, indent=2, sort_keys=True).encode("utf-8"),
        )

    if block_id == "read_ingested_file":
        from app.services.orchestration import file_ingestion as file_ing_svc

        fid = str(inputs["file_id"]).strip()
        max_t_rows = int(inputs.get("max_table_rows") or 1000)
        max_chars = int(inputs.get("max_chars") or 24000)
        f_rec = file_ing_svc.get_ingested_file(
            fid,
            include_sections=True,
            include_tables=True,
            max_table_rows=max_t_rows,
        )
        t_idx = int(inputs.get("table_index") or 0)
        tables_all = f_rec.get("tables") or []
        primary_tbl = tables_all[t_idx] if 0 <= t_idx < len(tables_all) else (tables_all[0] if tables_all else None)
        joined_txt = "\n\n".join(
            f"[{s['locator']}] {s['heading']}\n{s['content_text']}"
            for s in (f_rec.get("sections") or [])
        )[:max_chars]

        payload = {
            "schema": "qc.work_ingested_file.v1",
            "file_id": f_rec["id"],
            "original_filename": f_rec["original_filename"],
            "detected_format": f_rec["detected_format"],
            "sha256": f_rec["sha256"],
            "size_bytes": f_rec["size_bytes"],
            "section_count": f_rec["section_count"],
            "table_count": f_rec["table_count"],
            "contains_injection_attempt": f_rec["contains_injection_attempt"],
            "sanitized_text": joined_txt,
            "columns": primary_tbl["columns"] if primary_tbl else [],
            "rows": primary_tbl["rows"] if primary_tbl else [],
            "row_count": primary_tbl["row_count"] if primary_tbl else 0,
            "numeric_summary": primary_tbl["numeric_summary"] if primary_tbl else {},
            "tables": [
                {
                    "table_name": t["table_name"],
                    "columns": t["columns"],
                    "row_count": t["row_count"],
                    "numeric_summary": t["numeric_summary"],
                }
                for t in tables_all
            ],
        }
        return (
            payload,
            (
                f"Read uploaded {f_rec['detected_format']} file '{f_rec['original_filename']}' "
                f"({f_rec['section_count']} section(s), {f_rec['table_count']} table(s), sha256={f_rec['sha256'][:12]})."
            ),
            "source_observation",
            json.dumps(payload, indent=2, sort_keys=True, default=str).encode("utf-8"),
        )

    if block_id == "compare_ingested_files":
        from app.services.orchestration import file_ingestion as file_ing_svc

        raw_fids = inputs.get("file_ids")
        if not isinstance(raw_fids, list) or len(raw_fids) < 2:
            raise WorkModeError("compare_ingested_files requires 'file_ids' list with at least 2 uploaded file IDs.")
        cmp_res = file_ing_svc.compare_ingested_files(
            [str(x) for x in raw_fids],
            focus_prompt=str(inputs.get("focus_prompt") or session["objective"]),
            use_gpu_reasoning=bool(inputs.get("use_gpu_reasoning", False)),
        )
        fnames = ", ".join(str(x["original_filename"]) for x in cmp_res["files_compared"])
        return (
            cmp_res,
            f"Compared {len(cmp_res['files_compared'])} uploaded files ({fnames}).",
            "derived_result",
            json.dumps(cmp_res, indent=2, sort_keys=True, default=str).encode("utf-8"),
        )

    raise WorkModeError(f"Unsupported compositional DAG block_id '{block_id}'.")


def decide_work_approval(
    session_id: str,
    approval_id: str,
    *,
    approve: bool,
    actor: str,
    rationale: str = "",
) -> Dict[str, Any]:
    """Approve or deny a pending Tier-2 / Tier-1 approval gate on a Work session."""
    sess = get_work_session(session_id)
    run_id = sess["run_id"]
    if not run_id:
        raise WorkModeError("Work session has no associated orchestration run.")

    c = get_db_connection()
    try:
        apr_row = c.execute(
            "SELECT * FROM orchestration_approvals WHERE id = ? AND run_id = ?",
            (approval_id, run_id),
        ).fetchone()
    finally:
        c.close()
    if not apr_row:
        raise NotFound(f"Approval '{approval_id}' not found for Work session '{session_id}'.")

    subject_task_key = str(apr_row["subject_id"] or "").split(":", 1)[0]
    res = approval_manager.decide(run_id, approval_id, approve=bool(approve), actor=actor, rationale=rationale)

    now = now_iso()
    with db_transaction() as c:
        if approve:
            remaining = c.execute(
                "SELECT COUNT(*) FROM orchestration_approvals WHERE run_id = ? AND status = 'pending'",
                (run_id,),
            ).fetchone()[0]
            next_status = "awaiting_approval" if remaining > 0 else "active"
            c.execute("UPDATE work_sessions SET status = ?, updated_at = ? WHERE id = ?", (next_status, now, session_id))
        else:
            c.execute(
                "UPDATE project_task_contracts SET status = 'blocked', blocker_conditions_json = ?, updated_at = ? WHERE project_id = ? AND task_key = ?",
                (jdump([f"Human approval denied by {actor}: {rationale or 'denied'}"]), now, sess["project_id"], subject_task_key),
            )
            c.execute("UPDATE work_sessions SET status = 'blocked', updated_at = ? WHERE id = ?", (now, session_id))

    return {
        "session_id": session_id,
        "approval_id": approval_id,
        "decision": res["status"],
        "subject_task_key": subject_task_key,
        "session_status": get_work_session(session_id)["status"],
    }


def rollback_file_snapshot(
    session_id: str,
    snapshot_id: str,
    *,
    actor: str = "admin",
) -> Dict[str, Any]:
    """Deterministically revert a workspace file mutation back to its exact pre-write snapshot."""
    c = get_db_connection()
    try:
        sess_row = c.execute("SELECT * FROM work_sessions WHERE id = ?", (session_id,)).fetchone()
        if not sess_row:
            raise NotFound(f"Work session '{session_id}' not found.")
        snap_row = c.execute(
            "SELECT * FROM work_file_snapshots WHERE id = ? AND session_id = ?",
            (snapshot_id, session_id),
        ).fetchone()
        if not snap_row:
            raise NotFound(f"Snapshot '{snapshot_id}' not found in Work session '{session_id}'.")
        lease_row = c.execute(
            "SELECT * FROM work_workspace_leases WHERE id = ?",
            (snap_row["lease_id"],),
        ).fetchone()
    finally:
        c.close()

    if snap_row["restored_at"]:
        return {
            "snapshot_id": snapshot_id,
            "restored": True,
            "idempotent": True,
            "restored_at": snap_row["restored_at"],
            "rel_path": snap_row["rel_path"],
        }

    lease_root = Path(lease_row["root_path"])
    target = resolve_scoped_file_within_lease(lease_root, snap_row["rel_path"], must_exist=False)

    if int(snap_row["existed_before"]) == 1:
        before_bytes = bytes(snap_row["before_content"] or b"")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(before_bytes)
        disk_sha = hashlib.sha256(target.read_bytes()).hexdigest()
        if snap_row["before_sha256"] and disk_sha != snap_row["before_sha256"]:
            raise WorkModeError("Rollback SHA-256 verification failed on disk.")
        action_taken = "restored_previous_bytes"
    else:
        if target.exists():
            target.unlink()
        disk_sha = None
        action_taken = "removed_newly_created_file"

    now = now_iso()
    updated_manifest = compute_workspace_manifest(
        lease_root,
        include_globs=jload(lease_row["include_globs_json"], ["**/*"]),
        exclude_globs=jload(lease_row["exclude_globs_json"], DEFAULT_EXCLUDE_GLOBS),
    )
    with db_transaction() as c:
        c.execute("UPDATE work_file_snapshots SET restored_at = ? WHERE id = ?", (now, snapshot_id))
        c.execute(
            "UPDATE work_workspace_leases SET latest_manifest_json = ?, updated_at = ? WHERE id = ?",
            (jdump(updated_manifest), now, lease_row["id"]),
        )
        if sess_row["run_id"]:
            run_obj = get_run(sess_row["run_id"], c)
            log_event(
                c,
                run_obj,
                "work_snapshot_rolled_back",
                actor,
                f"Rolled back '{snap_row['rel_path']}' ({action_taken})",
                detail={"snapshot_id": snapshot_id, "rel_path": snap_row["rel_path"]},
            )

    return {
        "snapshot_id": snapshot_id,
        "restored": True,
        "action_taken": action_taken,
        "rel_path": snap_row["rel_path"],
        "verified_sha256": disk_sha,
        "restored_at": now,
    }


# ---------------------------------------------------------------------------
# 6. Unified Local Workspace + Web URL Change Monitoring
# ---------------------------------------------------------------------------

def scan_work_session_changes(
    session_id: str,
    *,
    auto_invalidate_downstream: bool = False,
    web_fetch_fn: Optional[Callable[[str, float, int], Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Scan all active workspace leases and watched HTTPS URLs for SHA-256 content changes."""
    c = get_db_connection()
    try:
        sess_row = c.execute("SELECT * FROM work_sessions WHERE id = ?", (session_id,)).fetchone()
        if not sess_row:
            raise NotFound(f"Work session '{session_id}' not found.")
        lease_rows = [
            dict(r) for r in c.execute(
                "SELECT * FROM work_workspace_leases WHERE session_id = ? AND active = 1",
                (session_id,),
            ).fetchall()
        ]
        url_rows = [
            dict(r) for r in c.execute(
                "SELECT * FROM work_watched_urls WHERE session_id = ? AND active = 1",
                (session_id,),
            ).fetchall()
        ]
    finally:
        c.close()

    fetch_helper = web_fetch_fn or _default_web_fetch
    detected_events: List[Dict[str, Any]] = []
    now = now_iso()

    # 1. Local Workspace Lease Manifests
    for lr in lease_rows:
        root_p = Path(lr["root_path"])
        if not root_p.exists():
            continue
        prev_m = jload(lr.get("latest_manifest_json"), {})
        curr_m = compute_workspace_manifest(
            root_p,
            include_globs=jload(lr.get("include_globs_json"), ["**/*"]),
            exclude_globs=jload(lr.get("exclude_globs_json"), DEFAULT_EXCLUDE_GLOBS),
        )
        deltas = diff_manifests(prev_m, curr_m)
        with db_transaction() as c:
            c.execute(
                "UPDATE work_workspace_leases SET latest_manifest_json = ?, updated_at = ? WHERE id = ?",
                (jdump(curr_m), now, lr["id"]),
            )
            for dlt in deltas:
                ev_id = new_id("wchg")
                summary = f"Local file {dlt['change_type']}: {dlt['rel_path']}"
                c.execute(
                    """INSERT INTO work_change_events (
                        id, session_id, source_kind, target_ref, change_type,
                        previous_sha256, current_sha256, summary, detail_json, detected_at
                    ) VALUES (?, ?, 'local_workspace', ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        ev_id,
                        session_id,
                        dlt["rel_path"],
                        dlt["change_type"],
                        dlt["previous_sha256"],
                        dlt["current_sha256"],
                        summary,
                        jdump({"lease_id": lr["id"], "root_path": lr["root_path"], **dlt}),
                        now,
                    ),
                )
                detected_events.append({
                    "id": ev_id,
                    "source_kind": "local_workspace",
                    "target_ref": dlt["rel_path"],
                    "change_type": dlt["change_type"],
                    "previous_sha256": dlt["previous_sha256"],
                    "current_sha256": dlt["current_sha256"],
                    "summary": summary,
                })

    # 2. Watched HTTPS URLs (with consecutive-failure circuit breaker)
    if bool(sess_row["allow_web_access"]):
        for ur in url_rows:
            url = ur["url"]
            prev_sha = ur.get("latest_sha256")
            try:
                snap = fetch_helper(url, 8.0, 12000)
                curr_sha = snap["extracted_sha256"]
                with db_transaction() as c:
                    c.execute(
                        """UPDATE work_watched_urls
                           SET baseline_sha256 = COALESCE(baseline_sha256, ?),
                               latest_sha256 = ?,
                               last_checked_at = ?,
                               last_status = 'ok',
                               consecutive_failures = 0,
                               updated_at = ?
                         WHERE id = ?""",
                        (curr_sha, curr_sha, now, now, ur["id"]),
                    )
                    if prev_sha is not None and prev_sha != curr_sha:
                        ev_id = new_id("wchg")
                        summary = f"Watched URL content changed: {url}"
                        c.execute(
                            """INSERT INTO work_change_events (
                                id, session_id, source_kind, target_ref, change_type,
                                previous_sha256, current_sha256, summary, detail_json, detected_at
                            ) VALUES (?, ?, 'web_url', ?, 'modified', ?, ?, ?, ?, ?)""",
                            (
                                ev_id,
                                session_id,
                                url,
                                prev_sha,
                                curr_sha,
                                summary,
                                jdump({"title": snap.get("title"), "final_url": snap.get("final_url")}),
                                now,
                            ),
                        )
                        detected_events.append({
                            "id": ev_id,
                            "source_kind": "web_url",
                            "target_ref": url,
                            "change_type": "modified",
                            "previous_sha256": prev_sha,
                            "current_sha256": curr_sha,
                            "summary": summary,
                        })
            except Exception as exc:
                fails = int(ur.get("consecutive_failures") or 0) + 1
                still_active = 0 if fails >= MAX_WATCH_URL_CONSECUTIVE_FAILURES else 1
                status_str = "circuit_open_paused" if still_active == 0 else f"error:{type(exc).__name__}"
                with db_transaction() as c:
                    c.execute(
                        """UPDATE work_watched_urls
                           SET last_checked_at = ?,
                               last_status = ?,
                               consecutive_failures = ?,
                               active = ?,
                               updated_at = ?
                         WHERE id = ?""",
                        (now, status_str, fails, still_active, now, ur["id"]),
                    )

    invalidated_tasks: List[str] = []
    if detected_events and auto_invalidate_downstream:
        project_id = sess_row["project_id"]
        tcs = wm.list_task_contracts(project_id)
        changed_files = {e["target_ref"] for e in detected_events if e["source_kind"] == "local_workspace"}
        changed_urls = {e["target_ref"] for e in detected_events if e["source_kind"] == "web_url"}

        stale_roots: set[str] = set()
        for tc in tcs:
            vargs = tc.get("validated_arguments") or {}
            b_id = vargs.get("block_id")
            n_in = vargs.get("node_inputs") or {}
            if b_id == "workspace_inspect" and changed_files:
                stale_roots.add(tc["task_key"])
            elif b_id == "workspace_read_file" and str(n_in.get("rel_path") or "") in changed_files:
                stale_roots.add(tc["task_key"])
            elif b_id == "web_retrieve_snapshot" and str(n_in.get("url") or "") in changed_urls:
                stale_roots.add(tc["task_key"])

        # Propagate staleness downstream along DAG edges
        changed = True
        while changed:
            changed = False
            for tc in tcs:
                if tc["task_key"] not in stale_roots and any(d in stale_roots for d in tc["depends_on_task_keys"]):
                    stale_roots.add(tc["task_key"])
                    changed = True

        if stale_roots:
            with db_transaction() as c:
                for sk in sorted(stale_roots):
                    c.execute(
                        "UPDATE project_task_contracts SET status = 'stale', stale_reason = ?, updated_at = ? WHERE project_id = ? AND task_key = ?",
                        ("Invalidated by detected workspace/web source delta", now, project_id, sk),
                    )
                    invalidated_tasks.append(sk)
                if sess_row["status"] == "completed":
                    c.execute("UPDATE work_sessions SET status = 'active', updated_at = ? WHERE id = ?", (now, session_id))

    with db_transaction() as c:
        c.execute("UPDATE work_sessions SET last_change_scan_at = ?, updated_at = ? WHERE id = ?", (now, now, session_id))

    return {
        "session_id": session_id,
        "scanned_at": now,
        "change_count": len(detected_events),
        "changes": detected_events,
        "invalidated_task_keys": invalidated_tasks,
    }


# ---------------------------------------------------------------------------
# 7. Pause / Resume & Bounded Dynamic Subgraph Replanning
# ---------------------------------------------------------------------------

def set_work_session_pause(session_id: str, *, paused: bool, actor: str = "admin") -> Dict[str, Any]:
    sess = get_work_session(session_id)
    target = "paused" if paused else "active"
    with db_transaction() as c:
        c.execute("UPDATE work_sessions SET status = ?, updated_at = ? WHERE id = ?", (target, now_iso(), session_id))
    wm.create_working_checkpoint(
        sess["project_id"],
        boundary_type="park" if paused else "resume",
        next_action={"action": "parked" if paused else "resumed", "status": "parked" if paused else "active"},
        delta_summary={"work_session_id": session_id, "status": target},
        created_by=actor,
    )
    return get_work_session(session_id)


def replan_work_session(
    session_id: str,
    *,
    updated_dag: Dict[str, Any],
    actor: str = "admin",
    reason: str = "Dynamic compositional DAG update",
) -> Dict[str, Any]:
    """Recompile and splice an updated compositional DAG while preserving verified unchanged upstream work.

    Enforces `replan_count < max_replans` circuit breaker so autonomous replanning can never runaway-loop.
    """
    sess = get_work_session(session_id)
    if int(sess["replan_count"]) >= int(sess["max_replans"]):
        raise WorkModeError(
            f"MAX_REPLANS_EXCEEDED: Work session '{session_id}' has reached max_replans={sess['max_replans']}."
        )

    compiled = cdag.compile_compositional_dag(
        updated_dag,
        session_autonomy_tier=sess["autonomy_tier"],
        allow_web_access=sess["allow_web_access"],
        allowed_domains=sess["allowed_domains"],
        workspace_leases=sess["workspace_leases"],
        max_dag_nodes=sess["max_dag_nodes"],
    )
    if not compiled["valid"]:
        err_msgs = "; ".join(f"[{e.get('code')}] {e.get('message')}" for e in compiled["errors"])
        raise WorkModeError(f"Updated DAG failed compilation: {err_msgs}")
    compiled["proposal_origin"] = "dynamic_replan"

    old_nodes = {n["task_key"]: n for n in sess["compiled_dag"].get("compiled_nodes", [])}
    tcs = {tc["task_key"]: tc for tc in wm.list_task_contracts(sess["project_id"])}

    preserved_verified: set[str] = set()
    for new_n in compiled["compiled_nodes"]:
        k = new_n["task_key"]
        old_n = old_nodes.get(k)
        old_tc = tcs.get(k)
        if (
            old_n
            and old_tc
            and old_tc["status"] == "verified"
            and old_n["block_id"] == new_n["block_id"]
            and old_n["inputs"] == new_n["inputs"]
            and old_n["depends_on"] == new_n["depends_on"]
            and all(d in preserved_verified for d in new_n["depends_on"])
        ):
            preserved_verified.add(k)

    new_keys = {n["task_key"] for n in compiled["compiled_nodes"]}
    removed_keys = sorted(set(tcs.keys()) - new_keys)
    with db_transaction() as c:
        for rk in removed_keys:
            c.execute(
                "DELETE FROM project_task_contracts WHERE project_id = ? AND task_key = ?",
                (sess["project_id"], rk),
            )
        c.execute(
            """UPDATE work_sessions
               SET compiled_dag_json = ?,
                   replan_count = replan_count + 1,
                   status = 'active',
                   updated_at = ?
             WHERE id = ?""",
            (jdump(compiled), now_iso(), session_id),
        )

    _register_compiled_dag_contracts(
        sess["project_id"],
        sess["run_id"],
        compiled,
        preserve_verified_keys=preserved_verified,
    )
    wm.create_working_checkpoint(
        sess["project_id"],
        boundary_type="task_boundary",
        next_action={"action": "execute_replanned_dag"},
        delta_summary={
            "reason": reason,
            "replan_number": int(sess["replan_count"]) + 1,
            "preserved_verified_nodes": sorted(preserved_verified),
            "removed_nodes": removed_keys,
        },
        created_by=actor,
    )
    return get_work_session(session_id)
