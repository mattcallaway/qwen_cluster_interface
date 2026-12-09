"""Project Context Packet builder and token-budgeted retrieval (Milestone 4).

Integration point between project intelligence, persistent knowledge, and language models.

Guiding Principles:
- Compact, deterministic, prioritized, configurable by token budget.
- Explicit about omitted information, source IDs, and trust labels.
- Clear separation of trusted project bounds from untrusted external evidence.
- Priority hierarchy:
  1) User instruction / intent (never omitted)
  2) Project definition (objective, scope, constraints, success criteria)
  3) Approved/Selected Path and active Stage
  4) Decisions and verified deliverables
  5) Current work state (active tasks, dependencies, blockers)
  6) Metrics, targets, latest actuals, and forecasts
  7) Supporting project knowledge (via relations & FTS5 search)
  8) Cross-project reusable lessons and collective memory
"""
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from app.config import settings
from app.database import db_connection, get_db_connection
from app.services import deliverables as deliv_svc
from app.services import knowledge_meta as km_svc
from app.services import metrics as met_svc
from app.services import projects as proj_svc
from app.services import tasks as task_svc


def estimate_tokens(text: str) -> int:
    """Deterministic token estimation (approx 4 characters per token)."""
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)


def _wrap_untrusted_artifact_excerpt(source_label: str, text: str) -> str:
    """Isolate external/generated artifact excerpts inside explicit untrusted delimiters."""
    safe_body = text.replace("[/UNTRUSTED_ARTIFACT_EXCERPT]", "[/UNTRUSTED_ARTIFACT_EXCERPT_ESCAPED]")
    return f"[UNTRUSTED_ARTIFACT_EXCERPT source=\"{source_label}\"]\n{safe_body}\n[/UNTRUSTED_ARTIFACT_EXCERPT]"


def build_project_context_packet(
    project_id: str,
    user_instruction: str = "",
    path_id: Optional[str] = None,
    stage_id: Optional[str] = None,
    token_budget: int = 4000,
    search_query: str = "",
) -> Dict[str, Any]:
    """Assemble a compact, deterministic, prioritized Project Context Packet within a token budget.
    
    If the context exceeds token_budget, lower-priority sections are truncated or omitted
    with explicit audit records.
    """
    project = proj_svc.get_project(project_id)
    if not project:
        raise proj_svc.NotFound("Project not found.")

    # 1. Determine Path and Stage
    paths = proj_svc.list_paths(project_id)
    target_path = None
    if path_id:
        target_path = proj_svc.get_path(path_id)
    elif project.get("selected_path_id"):
        target_path = proj_svc.get_path(project["selected_path_id"])
    else:
        # Pick active or first proposed path
        active_paths = [p for p in paths if p["status"] == "active"]
        target_path = active_paths[0] if active_paths else (paths[0] if paths else None)

    stages = proj_svc.list_stages(target_path["id"]) if target_path else []
    target_stage = None
    if stage_id:
        target_stage = next((s for s in stages if s["id"] == stage_id), None)
    elif stages:
        # Pick current active stage or first planned
        active_stages = [s for s in stages if s["status"] == "active"]
        target_stage = active_stages[0] if active_stages else stages[0]

    # Gather data components
    decisions = proj_svc.list_decisions(project_id, limit=8)
    all_deliverables = deliv_svc.list_deliverables(project_id)
    all_tasks = task_svc.get_project_tasks(project_id)
    metrics = met_svc.list_project_metrics(project_id)

    # 2. Section Builders (in priority order)
    sections: List[Dict[str, Any]] = []
    omitted_info: List[Dict[str, Any]] = []

    # Priority 1: User Instruction / Intent
    user_content = ""
    if user_instruction.strip():
        user_content = f"### Current User Request / Directive\n{user_instruction.strip()}\n"
    sections.append({
        "name": "User Instruction",
        "priority": 1,
        "trust_level": "trusted_directive",
        "content": user_content,
        "tokens": estimate_tokens(user_content),
        "required": True,
    })

    # Priority 2: Project Definition & Bounds
    proj_lines = [
        f"### Project: {project['name']} (ID: {project['id']})",
        f"- **Status**: {project['status'].upper()} | **Priority**: {project['priority'].upper()} | **Owner**: {project['owner']}",
        f"- **Objective**: {project['objective'] or 'Not specified'}",
        f"- **Scope**: {project['scope'] or 'Not specified'}",
        f"- **Constraints**: {project['constraints_text'] or 'None specified'}",
        f"- **Success Criteria**: {project['success_criteria'] or 'Not specified'}",
    ]
    if project.get("description"):
        proj_lines.append(f"- **Description**: {project['description']}")
    proj_content = "\n".join(proj_lines) + "\n"
    sections.append({
        "name": "Project Definition",
        "priority": 2,
        "trust_level": "trusted_bounds",
        "content": proj_content,
        "tokens": estimate_tokens(proj_content),
        "required": True,
    })

    # Priority 3: Strategy & Active Stage
    strategy_lines = ["### Strategic Path & Stage Context"]
    if target_path:
        strategy_lines.extend([
            f"- **Selected Path**: {target_path['name']} (Status: {target_path['status']})",
            f"  - **Rationale**: {target_path['rationale']}",
            f"  - **Assumptions**: {target_path['assumptions'] or 'None recorded'}",
            f"  - **Risks**: {target_path['risks'] or 'None recorded'}",
        ])
        if target_stage:
            strategy_lines.extend([
                f"- **Active Stage**: Stage {target_stage['position']}: {target_stage['name']} (Status: {target_stage['status']})",
                f"  - **Objective**: {target_stage['objective'] or 'None'}",
                f"  - **Prerequisites**: {target_stage['prerequisites'] or 'None'}",
                f"  - **Expected Outputs**: {target_stage['expected_outputs'] or 'None'}",
                f"  - **Completion Criteria**: {target_stage['completion_criteria'] or 'None'}",
            ])
    else:
        strategy_lines.append("- *No strategic path currently selected.*")
    strategy_content = "\n".join(strategy_lines) + "\n"
    sections.append({
        "name": "Strategy and Stage",
        "priority": 3,
        "trust_level": "trusted_strategy",
        "content": strategy_content,
        "tokens": estimate_tokens(strategy_content),
        "required": True,
    })

    # Priority 4: Verified Deliverables and Decisions (trusted metadata separated from optional artifact previews)
    data_root_resolved = Path(settings.data_dir).resolve()
    canonical_artifacts: List[Dict[str, Any]] = []
    art_svc_inst = None
    try:
        from app.services.artifacts.service import ArtifactService
        art_svc_inst = ArtifactService(storage_dir=data_root_resolved / "artifacts")
        for a in art_svc_inst.list_artifacts(project_id=project_id, validation_status="valid", limit=40):
            if a.get("status") in ("revoked", "quarantined", "failed") or a.get("visibility") == "revoked":
                continue
            if a.get("status") == "archived" and a.get("validation_detail") == "revoked":
                continue
            canonical_artifacts.append(a)
    except Exception:
        canonical_artifacts = []

    legacy_artifacts: List[Dict[str, Any]] = []
    with db_connection() as conn:
        try:
            art_rows = conn.execute(
                """SELECT am.id, am.filename, am.mime_type, am.size_bytes, am.storage_path, am.provenance, am.validation_state
                   FROM artifact_metadata am
                   LEFT JOIN artifacts a ON a.id = am.id
                   WHERE am.project_id = ?
                     AND am.validation_state = 'valid'
                     AND (
                         a.id IS NULL
                         OR (
                             a.validation_status = 'valid'
                             AND COALESCE(a.validation_detail, '') != 'revoked'
                             AND a.status NOT IN ('revoked', 'quarantined', 'failed')
                             AND COALESCE(a.visibility, '') != 'revoked'
                         )
                     )""",
                (project_id,)
            ).fetchall()
            legacy_artifacts = [dict(r) for r in art_rows]
        except Exception:
            legacy_artifacts = []

    def _read_confined_legacy_text(storage_path: Optional[str], max_chars: int = 2000) -> Optional[str]:
        if not storage_path:
            return None
        try:
            p = Path(storage_path).resolve()
            if not p.is_relative_to(data_root_resolved) or p.is_symlink():
                return None
            if p.is_file() and p.stat().st_size <= 50000:
                text = p.read_text(encoding="utf-8", errors="replace").strip()
                if len(text) > max_chars:
                    return text[:max_chars] + "\n... [truncated for token budget]"
                return text
        except Exception:
            return None
        return None

    def _read_canonical_artifact_text(art: Dict[str, Any], max_chars: int = 2000) -> Optional[str]:
        try:
            svc = art_svc_inst
            if svc is None:
                from app.services.artifacts.service import ArtifactService
                svc = ArtifactService(storage_dir=data_root_resolved / "artifacts")
            dl = svc.resolve_download(art["id"], project_id=project_id)
            fp = Path(dl["file_path"]).resolve()
            if not fp.is_relative_to(data_root_resolved) or fp.is_symlink():
                return None
            if fp.is_file() and fp.stat().st_size <= 100_000:
                text = fp.read_text(encoding="utf-8", errors="replace").strip()
                if len(text) > max_chars:
                    return text[:max_chars] + "\n... [truncated for token budget]"
                return text
        except Exception:
            return None
        return None

    # Build unified valid/confined artifact index (preferring canonical M13 artifacts over legacy metadata)
    unified_artifacts: List[Dict[str, Any]] = []
    seen_names_or_ids = set()
    for ca in canonical_artifacts:
        fname = str(ca.get("display_name") or ca.get("original_filename") or ca["id"])
        unified_artifacts.append({"id": ca["id"], "filename": fname, "kind": "m13", "record": ca})
        seen_names_or_ids.add(ca["id"].lower())
        seen_names_or_ids.add(fname.lower())
    for la in legacy_artifacts:
        fname = str(la.get("filename") or la["id"])
        if la["id"].lower() in seen_names_or_ids or fname.lower() in seen_names_or_ids:
            continue
        unified_artifacts.append({"id": la["id"], "filename": fname, "kind": "legacy", "record": la})

    def _read_unified_text(entry: Dict[str, Any], max_chars: int = 1800) -> Optional[str]:
        if entry["kind"] == "m13":
            return _read_canonical_artifact_text(entry["record"], max_chars=max_chars)
        return _read_confined_legacy_text(entry["record"].get("storage_path"), max_chars=max_chars)

    dec_lines = ["### Key Decisions & Deliverables"]
    if decisions:
        dec_lines.append("**Recorded Decisions:**")
        for d in decisions[:5]:
            dtype = d.get("decision_type") or "decision"
            drat = d.get("rationale") or ""
            dby = d.get("decided_by") or "system"
            dat = str(d.get("decided_at") or "")[:10]
            dec_lines.append(f"- [{dtype}] {drat} (by {dby} at {dat})")

    artifact_excerpt_blocks: List[str] = []
    embedded_artifact_keys = set()
    if all_deliverables:
        dec_lines.append("**Deliverables & Outputs:**")
        for deliv in all_deliverables[:6]:
            d_status = str(deliv.get("status") or "planned").upper()
            d_type = deliv.get("deliverable_type") or "document"
            dec_lines.append(f"- **{deliv.get('name') or 'Deliverable'}** ({d_type}): Status = {d_status}")
            if deliv.get("description"):
                dec_lines.append(f"  - Description: {deliv['description']}")
            if deliv.get("acceptance_criteria"):
                dec_lines.append(f"  - Acceptance Criteria: {deliv['acceptance_criteria']}")
            if deliv.get("acceptance_decision"):
                dec_lines.append(f"  - Decision: {deliv['acceptance_decision']}")
            if deliv.get("verification_results"):
                dec_lines.append(f"  - Verification: {deliv['verification_results']}")
            if deliv.get("artifact_references"):
                dec_lines.append(f"  - Artifact References: {deliv['artifact_references']}")

            art_refs = str(deliv.get("artifact_references") or "").lower()
            primary_aid = str(deliv.get("primary_artifact_id") or "").lower()
            for entry in unified_artifacts:
                fn_low = entry["filename"].lower()
                id_low = entry["id"].lower()
                if (
                    (fn_low and fn_low in art_refs)
                    or (id_low and id_low in art_refs)
                    or (primary_aid and id_low == primary_aid)
                ) and id_low not in embedded_artifact_keys:
                    text_content = _read_unified_text(entry)
                    if text_content:
                        wrapped = _wrap_untrusted_artifact_excerpt(f"{entry['filename']} ({entry['id']})", text_content)
                        artifact_excerpt_blocks.append(f"**Deliverable Artifact (`{entry['filename']}`):**\n{wrapped}")
                        embedded_artifact_keys.add(id_low)
                        embedded_artifact_keys.add(fn_low)

    # Embed explicitly queried project artifacts even when decisions and deliverables are empty
    query_lower = f"{search_query or ''} {user_instruction or ''}".lower()
    for entry in unified_artifacts:
        fn_low = entry["filename"].lower()
        id_low = entry["id"].lower()
        if ((fn_low and fn_low in query_lower) or (id_low and id_low in query_lower)) and id_low not in embedded_artifact_keys and fn_low not in embedded_artifact_keys:
            text_content = _read_unified_text(entry)
            if text_content:
                wrapped = _wrap_untrusted_artifact_excerpt(f"{entry['filename']} ({entry['id']})", text_content)
                artifact_excerpt_blocks.append(f"**Referenced Project Artifact (`{entry['filename']}`):**\n{wrapped}")
                embedded_artifact_keys.add(id_low)
                embedded_artifact_keys.add(fn_low)

    dec_content = "\n".join(dec_lines) + "\n" if (decisions or all_deliverables) else ""
    sections.append({
        "name": "Decisions & Deliverables",
        "priority": 4,
        "trust_level": "verified_records",
        "content": dec_content,
        "tokens": estimate_tokens(dec_content),
        "required": False,
    })

    if artifact_excerpt_blocks:
        art_preview_content = "### Referenced Project Artifact Excerpts\n" + "\n\n".join(artifact_excerpt_blocks) + "\n"
        sections.append({
            "name": "Referenced Artifact Excerpts",
            "priority": 4.2,
            "trust_level": "untrusted_artifact_evidence",
            "content": art_preview_content,
            "tokens": estimate_tokens(art_preview_content),
            "required": False,
        })

    # Priority 4.5: Uploaded Files & Extracted Datasets (when attached to this project)
    try:
        from app.services.orchestration import file_ingestion as file_ing_svc

        ing_char_budget = max(1200, min(10_000, int(token_budget) * 2))
        ing_ctx = file_ing_svc.query_ingested_files_context(
            project_id=project_id,
            query=(search_query or user_instruction or "").strip(),
            char_budget=ing_char_budget,
        )
        if ing_ctx.get("file_count", 0) > 0 and ing_ctx.get("rendered_context"):
            ing_content = ing_ctx["rendered_context"]
            sections.append({
                "name": "Uploaded Files & Datasets",
                "priority": 4.5,
                "trust_level": "untrusted_document_evidence",
                "content": ing_content,
                "tokens": estimate_tokens(ing_content),
                "required": False,
            })
    except Exception:
        pass

    # Priority 5: Active Work State (Tasks & Dependencies)
    stage_tasks = [t for t in all_tasks if (target_stage and t.get("stage_id") == target_stage["id"])]
    if not stage_tasks:
        stage_tasks = [t for t in all_tasks if t["status"] in ("draft", "queued", "running", "awaiting_approval")][:8]
    task_lines = ["### Current Tasks & Work State"]
    if stage_tasks:
        for t in stage_tasks[:8]:
            deps = task_svc.get_task_dependencies(t["id"])
            if deps:
                dep_names = [f"{d.get('title') or d.get('depends_on_task_id') or d.get('id')} ({d.get('status', 'unknown')})" for d in deps]
                dep_str = f" (Depends on: {', '.join(dep_names)})"
            else:
                dep_str = ""
            task_lines.append(f"- **{t['title']}** [{t['status']}] - Type: {t['task_type']}{dep_str}")
            if t.get("purpose"):
                task_lines.append(f"  - Purpose: {t['purpose']}")
    else:
        task_lines.append("- *No tasks currently active in this stage.*")
    task_content = "\n".join(task_lines) + "\n"
    sections.append({
        "name": "Active Work State",
        "priority": 5,
        "trust_level": "verified_work_state",
        "content": task_content,
        "tokens": estimate_tokens(task_content),
        "required": False,
    })

    # Priority 6: Metrics, Targets, Actuals, and Forecasts
    met_lines = ["### Metrics & Forecast Reality"]
    if metrics:
        for m in metrics[:6]:
            summary = met_svc.get_metric_summary(m["id"])
            target_str = f"Target: {summary.get('target_value', '—')} {summary.get('unit', '')}"
            latest = summary.get("latest_observation")
            if latest:
                v_stat = latest.get("verification_status", "unverified")
                val = latest.get("value")
                if v_stat == "verified":
                    act_str = f"Actual: {val} (verified)"
                else:
                    act_str = f"Reported: {val} ({v_stat})"
            else:
                act_str = "Actual: —"
            fct_str = f"Forecast: {summary['latest_forecast']['predicted_value'] if summary.get('latest_forecast') else '—'}"
            stat_str = f"Assessment: {summary['status_assessment'].upper()}"
            met_lines.append(f"- **{m['name']}** ({m['unit']}) [{stat_str}]: {target_str} | {act_str} | {fct_str}")
    else:
        met_lines.append("- *No project metrics currently tracked.*")
    met_content = "\n".join(met_lines) + "\n"
    sections.append({
        "name": "Metrics & Forecasts",
        "priority": 6,
        "trust_level": "verified_measurements",
        "content": met_content,
        "tokens": estimate_tokens(met_content),
        "required": False,
    })

    # Priority 7: Project Knowledge & Evidence (FTS5 + relations)
    query = search_query.strip() or project["name"]
    knowledge_results = km_svc.search_project_knowledge(project_id, query)
    if not knowledge_results:
        knowledge_results = km_svc.list_project_knowledge(project_id)[:6]
    know_lines = ["### Supporting Project Knowledge & Evidence"]
    if knowledge_results:
        for k in knowledge_results[:5]:
            know_lines.append(f"- **[{k['knowledge_type'].upper()}] {k['title']}** (Trust: {k['trust_status']}, Origin: {k['origin']})")
            if k.get("snippet"):
                clean_snip = k["snippet"].replace("<mark>", "").replace("</mark>", "").strip()
                know_lines.append(f"  > {clean_snip[:200]}")
    else:
        know_lines.append("- *No project-specific knowledge entries found.*")
    know_content = "\n".join(know_lines) + "\n"
    sections.append({
        "name": "Supporting Knowledge",
        "priority": 7,
        "trust_level": "project_evidence",
        "content": know_content,
        "tokens": estimate_tokens(know_content),
        "required": False,
    })

    # Priority 8: Cross-Project Reusable Lessons & Collective Memory
    cross_lines = ["### Cross-Project Reusable Lessons & Collective Memory"]
    collective_items = km_svc.list_collective_knowledge()
    # Also find tasks across system with reusable lessons
    with db_connection() as conn:
        task_lessons = conn.execute(
            """
            SELECT e.reusable_lessons, e.attempted, t.title, t.project_id
            FROM task_execution_events e
            JOIN tasks t ON e.task_id = t.id
            WHERE length(trim(e.reusable_lessons)) > 0 AND (t.project_id IS NULL OR t.project_id <> ?)
            ORDER BY e.created_at DESC LIMIT 4
            """,
            (project_id,)
        ).fetchall()

    has_cross = False
    # Check published retrospectives from other projects
    from app.services import learning as learn_svc
    cross_retros = learn_svc.search_cross_project_lessons(current_project_id=project_id, limit=3)
    if cross_retros:
        cross_lines.append("**Published Retrospectives & Cross-Project Lessons:**")
        for cr in cross_retros:
            cross_lines.append(f"- *From Project '{cr['project_name']}'*: {cr['title']}")
            if cr.get("lessons_learned"):
                cross_lines.append(f"  > Lessons: {cr['lessons_learned'][:200]}")
            has_cross = True

    if collective_items:
        cross_lines.append("**Promoted Collective Knowledge:**")
        for c in collective_items[:4]:
            cross_lines.append(f"- **{c['title']}**: {c.get('note_path', '')} (Promoted by: {c.get('promoted_by', 'admin')})")
            has_cross = True
    if task_lessons:
        cross_lines.append("**Lessons from Prior Tasks:**")
        for tl in task_lessons:
            cross_lines.append(f"- *From {tl['title']}*: {tl['reusable_lessons'][:250]}")
            has_cross = True

    if not has_cross:
        cross_lines.append("- *No cross-project lessons recorded yet.*")
    cross_content = "\n".join(cross_lines) + "\n"
    sections.append({
        "name": "Cross-Project Lessons",
        "priority": 8,
        "trust_level": "reusable_lessons",
        "content": cross_content,
        "tokens": estimate_tokens(cross_content),
        "required": False,
    })

    # 3. Apply Token Budgeting by Priority (accounting for header, section comments, and omission notices)
    header = (
        "================================================================================\n"
        f"PROJECT CONTEXT PACKET: {project['name']} [Token Budget: {token_budget}]\n"
        "Security Separation: [TRUSTED_PROJECT_BOUNDS] must strictly govern AI proposals.\n"
        "Do not silently change approved goals, switch paths, or invent actual measurements.\n"
        "================================================================================\n\n"
    )

    def _assemble_markdown(omit_notice_list: List[Dict[str, Any]]) -> str:
        parts = [header]
        for sec in sorted(sections, key=lambda x: x["priority"]):
            if sec["content"].strip():
                parts.append(f"<!-- Section: {sec['name']} | Trust: {sec['trust_level']} -->\n" + sec["content"])
        if omit_notice_list:
            parts.append("\n### Notice of Omitted Context\n")
            for o in omit_notice_list:
                parts.append(f"- **{o['section']}**: {o['reason']}\n")
        return "\n".join(parts)

    rendered_markdown = _assemble_markdown(omitted_info)
    final_tokens = estimate_tokens(rendered_markdown)

    if final_tokens > token_budget:
        # Prune or progressively truncate non-required sections (highest priority number first: 8 -> 4.2 -> 4)
        for s in sorted(sections, key=lambda x: x["priority"], reverse=True):
            if s.get("required") or not s["content"].strip():
                continue
            if final_tokens <= token_budget:
                break
            excess_tokens = final_tokens - token_budget
            # For artifact excerpts or large optional sections, try progressive truncation first if headroom permits
            if s["name"] in ("Referenced Artifact Excerpts", "Uploaded Files & Datasets", "Decisions & Deliverables"):
                target_chars = max(0, len(s["content"]) - (excess_tokens + 40) * 4)
                if target_chars >= 240:
                    s["content"] = s["content"][:target_chars].rstrip() + "\n... [truncated to fit token budget]\n"
                    s["tokens"] = estimate_tokens(s["content"])
                    omitted_info.append({
                        "section": s["name"],
                        "reason": f"Truncated to fit token budget of {token_budget}",
                        "priority": s["priority"],
                    })
                    rendered_markdown = _assemble_markdown(omitted_info)
                    final_tokens = estimate_tokens(rendered_markdown)
                    if final_tokens <= token_budget:
                        break

            tokens_saved = s["tokens"]
            s["content"] = ""
            s["tokens"] = 0
            if not any(o["section"] == s["name"] for o in omitted_info):
                omitted_info.append({
                    "section": s["name"],
                    "reason": f"Omitted to meet token budget of {token_budget} (saved ~{tokens_saved} tokens)",
                    "priority": s["priority"],
                })
            rendered_markdown = _assemble_markdown(omitted_info)
            final_tokens = estimate_tokens(rendered_markdown)

    # Compact omission notice block if the notice block itself pushed rendered_markdown over budget
    compact_notice = (
        f"\n### Notice of Omitted Context\n- Omitted {len(omitted_info)} lower-priority section(s) to fit {token_budget}-token budget.\n"
        if omitted_info
        else ""
    )
    if final_tokens > token_budget and omitted_info:
        rendered_without_notices = _assemble_markdown([])
        candidate_md = rendered_without_notices + "\n" + compact_notice
        if estimate_tokens(candidate_md) <= token_budget:
            rendered_markdown = candidate_md
            final_tokens = estimate_tokens(rendered_markdown)

    # Final hard budget clamp if even required sections exceed an unusually tight token_budget (preserving compact omission notice when space allows)
    if final_tokens > token_budget and token_budget > 0:
        max_chars = max(4, int(token_budget) * 4 - 4)
        if compact_notice and max_chars > len(compact_notice) + 48:
            base_text = _assemble_markdown([])
            head_budget = max_chars - len(compact_notice) - 1
            rendered_markdown = base_text[:head_budget].rstrip() + "\n" + compact_notice
        else:
            rendered_markdown = rendered_markdown[:max_chars]
        final_tokens = estimate_tokens(rendered_markdown)

    return {
        "project_id": project_id,
        "project_name": project["name"],
        "path_id": target_path["id"] if target_path else None,
        "path_name": target_path["name"] if target_path else None,
        "stage_id": target_stage["id"] if target_stage else None,
        "stage_name": target_stage["name"] if target_stage else None,
        "token_budget": token_budget,
        "estimated_tokens": final_tokens,
        "sections": sections,
        "omitted_info": omitted_info,
        "rendered_prompt": rendered_markdown,
        "rendered_markdown": rendered_markdown,
    }
