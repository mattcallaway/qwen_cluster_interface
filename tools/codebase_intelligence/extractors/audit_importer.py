"""Batch 6B — Multi-Era Audit Findings & Repair History Importer (2026-10, 2026-11, 2026-12)."""
from __future__ import annotations

import json
import re
import sqlite3
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

from tools.codebase_intelligence.extractors.inventory import infer_subsystem

F_HEADER_RE = re.compile(r"^###\s+(?P<id>F-\d+):\s+(?P<title>.+)$", re.MULTILINE)
MD_TABLE_ROW_RE = re.compile(
    r"^\|\s*\*\*(?P<id>F-\d+)\*\*\s*\|\s*(?P<title>[^|]+)\|\s*(?P<sev>[^|]+)\|\s*`?(?P<status>[A-Z_]+)`?\s*\|\s*(?P<stage>[^|]+)\|",
    re.MULTILINE,
)
CODE_LOC_PATH_RE = re.compile(r"`((?:app|vps_agent|qc_gpu_worker|worker|tests)/[A-Za-z0-9_./-]+\.py)`")


def run_audit_import(conn: sqlite3.Connection, repo_root: Path) -> Dict[str, int]:
    conn.execute("DELETE FROM audit_findings")

    # Symbol range lookup for file:line -> symbol_id mapping
    sym_ranges: Dict[str, List[Tuple[int, int, str]]] = defaultdict(list)
    file_to_mod_sym: Dict[str, str] = {}
    for r in conn.execute("SELECT id, file, start_line, end_line, kind FROM symbols"):
        if r["kind"] == "module":
            file_to_mod_sym[r["file"]] = r["id"]
        else:
            sym_ranges[r["file"]].append((r["start_line"], r["end_line"], r["id"]))
    for f in sym_ranges:
        sym_ranges[f].sort(key=lambda t: (t[1] - t[0], t[0]))

    routes_by_file: Dict[str, List[Tuple[int, str]]] = defaultdict(list)
    for rt in conn.execute("SELECT id, file, line FROM routes"):
        routes_by_file[rt["file"]].append((rt["line"], rt["id"]))

    known_files = {r["path"] for r in conn.execute("SELECT path FROM files")}

    def _resolve_refs(raw_refs: List[str]) -> Tuple[List[str], List[str], List[str]]:
        afiles: Set[str] = set()
        asyms: Set[str] = set()
        aroutes: Set[str] = set()
        for ref in raw_refs:
            clean = ref.strip().replace("\\", "/")
            m = re.match(r"^([^:]+?)(?::(\d+)(?:-(\d+))?)?$", clean)
            if not m:
                continue
            fp = m.group(1).strip()
            if fp not in known_files:
                continue
            afiles.add(fp)
            ln_s = m.group(2)
            if ln_s and ln_s.isdigit():
                ln = int(ln_s)
                end_ln = int(m.group(3)) if (m.group(3) and m.group(3).isdigit()) else ln
                matched_sym = False
                for s_l, e_l, sid in sym_ranges.get(fp, []):
                    if s_l <= end_ln and ln <= e_l:
                        asyms.add(sid)
                        matched_sym = True
                        break
                if not matched_sym and fp in file_to_mod_sym:
                    asyms.add(file_to_mod_sym[fp])
                for r_ln, rid in routes_by_file.get(fp, []):
                    if abs(r_ln - ln) <= 25:
                        aroutes.add(rid)
            else:
                if fp in file_to_mod_sym:
                    asyms.add(file_to_mod_sym[fp])
                for _r_ln, rid in routes_by_file.get(fp, [])[:8]:
                    aroutes.add(rid)
        return sorted(afiles), sorted(asyms), sorted(aroutes)

    finding_rows: List[Tuple[Any, ...]] = []

    # 1. Import 2026-12 Codebase Health Audit (`docs/code-audit/2026-12-08-0229-main-local/`)
    dec_dir = repo_root / "docs" / "code-audit" / "2026-12-08-0229-main-local"
    dec_findings_p = dec_dir / "findings.json"
    dec_tasks_p = dec_dir / "repair_tasks.json"
    tasks_by_finding: Dict[str, List[str]] = defaultdict(list)
    commits_by_finding: Dict[str, List[str]] = defaultdict(list)

    if dec_tasks_p.is_file():
        tdoc = json.loads(dec_tasks_p.read_text(encoding="utf-8-sig"))
        for t in tdoc.get("tasks", []):
            t_label = f"{t['id']} ({t.get('status', 'not_started')})"
            for fid in t.get("findings", []):
                tasks_by_finding[fid].append(t_label)
                if t.get("commit"):
                    commits_by_finding[fid].append(t["commit"])

    if dec_findings_p.is_file():
        fdoc = json.loads(dec_findings_p.read_text(encoding="utf-8-sig"))
        for item in fdoc.get("findings", []):
            fid = item["id"]
            afiles, asyms, aroutes = _resolve_refs(item.get("files", []))
            subsys = infer_subsystem(afiles[0]) if afiles else "core_control_server"
            rep_status = item.get("status", "open")
            commits = sorted(set(commits_by_finding.get(fid, []) + ([item["resolved_in_commit"]] if item.get("resolved_in_commit") else [])))
            ver_state = (
                f"batch1_verified_in_suite:{','.join(commits)}"
                if rep_status == "resolved" and commits
                else ("reproduced_or_confirmed_in_audit" if item.get("confidence") == "Confirmed" else "static_audit_reported")
            )
            finding_rows.append((
                fid,
                "code_audit_2026_12",
                item["title"],
                item["severity"],
                item.get("category", ""),
                subsys,
                rep_status,
                ver_state,
                json.dumps(afiles),
                json.dumps(asyms),
                json.dumps(aroutes),
                "[]",
                json.dumps(tasks_by_finding.get(fid, [])),
                json.dumps(commits),
                f"docs/code-audit/2026-12-08-0229-main-local/{item.get('doc', '03_COMPLETE_FINDINGS.md')}",
                (item.get("what", "") + " " + item.get("resolution_note", "")).strip()[:500],
            ))

    # 1b. Import 2026-12 CIS Intelligence-Driven Deep Audit (`docs/code-audit/intelligence-driven-2026-12-08-0442/`)
    cis_dir = repo_root / "docs" / "code-audit" / "intelligence-driven-2026-12-08-0442"
    cis_findings_p = cis_dir / "findings.json"
    cis_tasks_p = cis_dir / "repair_tasks.json"
    cis_tasks_by_finding: Dict[str, List[str]] = defaultdict(list)
    if cis_tasks_p.is_file():
        ctdoc = json.loads(cis_tasks_p.read_text(encoding="utf-8-sig"))
        for t in ctdoc.get("tasks", []):
            t_label = f"{t['id']} ({t.get('status', 'not_started')})"
            for fid in t.get("findings", []):
                cis_tasks_by_finding[fid].append(t_label)

    if cis_findings_p.is_file():
        cfdoc = json.loads(cis_findings_p.read_text(encoding="utf-8-sig"))
        for item in cfdoc.get("findings", []):
            fid = item["id"]
            afiles, asyms, aroutes = _resolve_refs(item.get("files", []))
            subsys = item.get("subsystem") or (infer_subsystem(afiles[0]) if afiles else "core_control_server")
            rep_status = item.get("status", "open")
            ver_state = item.get("verification_level") or (
                "behavior_reproduced_L5"
                if item.get("empirically_reproduced")
                else "execution_traced_L4"
            )
            aff_feats = [item["affected_feature"]] if item.get("affected_feature") else []
            finding_rows.append((
                fid,
                "cis_deep_audit_2026_12",
                item["title"],
                item["severity"],
                item.get("category", ""),
                subsys,
                rep_status,
                ver_state,
                json.dumps(afiles),
                json.dumps(asyms),
                json.dumps(aroutes),
                json.dumps(aff_feats),
                json.dumps(cis_tasks_by_finding.get(fid, [])),
                "[]",
                "docs/code-audit/intelligence-driven-2026-12-08-0442/03_COMPLETE_FINDINGS.md",
                (item.get("description") or item.get("observed_behavior") or "")[:500],
            ))

    # 2. Import 2026-11 Verified-Work Audit (`docs/verified-work/AUDIT_FINDINGS_REGISTER.json`)
    vw_p = repo_root / "docs" / "verified-work" / "AUDIT_FINDINGS_REGISTER.json"
    if vw_p.is_file():
        vwdoc = json.loads(vw_p.read_text(encoding="utf-8-sig"))
        summ = vwdoc.get("summary", {})
        verified_set = set(summ.get("verified_findings", []))
        partial_set = set(summ.get("partial_findings", []))
        rem_commits = summ.get("remediation_commits", {})
        inc_map: Dict[str, str] = {}
        for inc_name, fids in (summ.get("authoritative_repair_increments") or {}).items():
            for x in fids:
                inc_map[x] = inc_name

        for item in vwdoc.get("findings", []):
            fid = item["id"]
            afiles, asyms, aroutes = _resolve_refs(item.get("file_paths", []))
            subsys = infer_subsystem(afiles[0]) if afiles else "orchestration"
            inc = inc_map.get(fid, "")
            r_commit = rem_commits.get(inc, "")
            rep_status = "verified_historical" if fid in verified_set else ("partial_open" if fid in partial_set else item.get("status", "reported"))
            ver_state = "historical_verified_2026_11" if fid in verified_set else "historical_partial_retained_open"
            finding_rows.append((
                fid,
                "verified_work_2026_11",
                item.get("title") or f"{fid} ({item.get('category', '')})",
                item.get("severity", "MEDIUM"),
                item.get("category", ""),
                subsys,
                rep_status,
                ver_state,
                json.dumps(afiles),
                json.dumps(asyms),
                json.dumps(aroutes),
                "[]",
                json.dumps([f"Increment-{inc}"] if inc else []),
                json.dumps([r_commit[:12]] if r_commit else []),
                "docs/verified-work/AUDIT_FINDINGS_REGISTER.json",
                (item.get("description") or item.get("summary") or "")[:500],
            ))

    # 3. Import 2026-10 Remediation Traceability (`docs/remediation/FINDING_TRACEABILITY.md`, F-01..F-18)
    ft_p = repo_root / "docs" / "remediation" / "FINDING_TRACEABILITY.md"
    if ft_p.is_file():
        ft_txt = ft_p.read_text(encoding="utf-8-sig", errors="replace")
        table_meta: Dict[str, Tuple[str, str, str, str]] = {}
        for m in MD_TABLE_ROW_RE.finditer(ft_txt):
            table_meta[m.group("id")] = (
                m.group("title").strip(),
                m.group("sev").strip().upper(),
                m.group("status").strip(),
                m.group("stage").strip(),
            )
        headers = list(F_HEADER_RE.finditer(ft_txt))
        for idx, hm in enumerate(headers):
            fid = hm.group("id")
            sec_end = headers[idx + 1].start() if idx + 1 < len(headers) else len(ft_txt)
            sec_body = ft_txt[hm.start() : sec_end]
            raw_paths = CODE_LOC_PATH_RE.findall(sec_body)
            prod_paths = [p for p in raw_paths if not p.startswith("tests/")]
            afiles, asyms, aroutes = _resolve_refs(prod_paths)
            t_title, t_sev, t_status, t_stage = table_meta.get(fid, (hm.group("title").strip(), "HIGH", "REPORTED", ""))
            subsys = infer_subsystem(afiles[0]) if afiles else "orchestration"
            finding_rows.append((
                fid,
                "remediation_2026_10",
                t_title,
                t_sev,
                "architecture_remediation",
                subsys,
                t_status.lower(),
                "historical_stage_remediation_c98510b",
                json.dumps(afiles),
                json.dumps(asyms),
                json.dumps(aroutes),
                "[]",
                json.dumps([t_stage] if t_stage else []),
                json.dumps(["c98510b"]),
                "docs/remediation/FINDING_TRACEABILITY.md",
                f"9-Stage Remediation ({t_stage}): {t_title}",
            ))

    conn.executemany(
        """
        INSERT INTO audit_findings (
            id, audit_source, title, severity, category, subsystem,
            reported_status, verification_state, affected_files_json,
            affected_symbols_json, affected_routes_json, affected_features_json,
            repair_tasks_json, repair_commits_json, source_doc, summary
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        finding_rows,
    )
    conn.commit()
    by_src: Dict[str, int] = defaultdict(int)
    for r in finding_rows:
        by_src[r[1]] += 1
    return {
        "audit_findings_imported_total": len(finding_rows),
        **by_src,
    }
