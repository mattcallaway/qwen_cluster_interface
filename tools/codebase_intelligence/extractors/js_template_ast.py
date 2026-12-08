"""Batch 2 & 5 — JavaScript Symbol & Jinja2 HTML Template UI Interaction Extractor."""
from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

JS_FUNC_RE = re.compile(
    r"(?:^|[\s;])(?:export\s+)?(?P<async>async\s+)?function\s+(?P<name>[A-Za-z_$][A-Za-z0-9_$]*)\s*\((?P<args>[^)]*)\)",
    re.MULTILINE,
)
JS_ARROW_RE = re.compile(
    r"(?:^|[\s;])(?:const|let|var)\s+(?P<name>[A-Za-z_$][A-Za-z0-9_$]*)\s*=\s*(?P<async>async\s+)?\((?P<args>[^)]*)\)\s*=>",
    re.MULTILINE,
)
SCRIPT_BLOCK_RE = re.compile(r"<script\b[^>]*>(?P<body>.*?)</script>", re.DOTALL | re.IGNORECASE)
FORM_TAG_RE = re.compile(r"<form\b(?P<attrs>[^>]*)>", re.IGNORECASE | re.DOTALL)
HX_ATTR_RE = re.compile(r"\bhx-(?P<verb>get|post|put|delete|patch)\s*=\s*[\"'](?P<url>[^\"']+)[\"']", re.IGNORECASE)
ONCLICK_RE = re.compile(r"\bonclick\s*=\s*[\"'](?P<expr>[^\"']+)[\"']", re.IGNORECASE)
NAV_LINK_RE = re.compile(r"<a\b[^>]*\bhref\s*=\s*[\"'](?P<url>/[^\"'#?]*)[\"'][^>]*>", re.IGNORECASE)
FETCH_RE = re.compile(
    r"\bfetch\s*\(\s*(?P<quote>[`\"'])(?P<url>[^`\"']+)(?P=quote)(?:\s*,\s*\{(?P<opts>[^}]{0,350})\})?",
    re.DOTALL,
)
EVENTSOURCE_RE = re.compile(r"\bnew\s+EventSource\s*\(\s*[`\"'](?P<url>[^`\"']+)[`\"']\s*\)")
ATTR_PAIR_RE = re.compile(r"\b(?P<k>[A-Za-z0-9_:-]+)\s*=\s*[\"'](?P<v>[^\"']*)[\"']")


def _line_of_offset(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def _normalize_dynamic_url(raw_url: str) -> Tuple[str, bool]:
    """Normalize Jinja2 `{{ ... }}` and JS `${...}` placeholders to `{param}` for route matching."""
    u = raw_url.strip()
    is_dyn = ("{{" in u) or ("${" in u)
    u = re.sub(r"\{\{[^}]+\}\}", "{param}", u)
    u = re.sub(r"\$\{[^}]+\}", "{param}", u)
    u = u.split("?", 1)[0]
    return u, is_dyn


def run_js_and_template_extraction(
    conn: sqlite3.Connection,
    repo_root: Path,
    target_paths: Optional[List[str]] = None,
) -> Dict[str, int]:
    js_tpl_rows = conn.execute(
        """
        SELECT path, language, subsystem, file_type
        FROM files
        WHERE is_first_party_active = 1
          AND language IN ('javascript', 'html_jinja2')
          AND file_type != 'vendored_frontend'
        ORDER BY path
        """
    ).fetchall()

    if target_paths is None:
        targets = js_tpl_rows
        conn.execute("DELETE FROM symbols WHERE extraction_method = 'js_regex'")
        conn.execute("DELETE FROM ui_interactions")
    else:
        tset = set(target_paths)
        targets = [r for r in js_tpl_rows if r["path"] in tset]
        for r in targets:
            conn.execute("DELETE FROM symbols WHERE file = ? AND extraction_method = 'js_regex'", (r["path"],))
            conn.execute("DELETE FROM ui_interactions WHERE template_file = ?", (r["path"],))

    sym_rows: List[Tuple[Any, ...]] = []
    ui_rows: List[Tuple[Any, ...]] = []
    seen_ids: Dict[str, int] = {}

    def _alloc(base: str) -> str:
        c = seen_ids.get(base, 0) + 1
        seen_ids[base] = c
        return base if c == 1 else f"{base}#{c}"

    def _extract_js_segment(rel_path: str, subsys: str, js_text: str, base_line_offset: int) -> int:
        cnt = 0
        for rx in (JS_FUNC_RE, JS_ARROW_RE):
            for m in rx.finditer(js_text):
                name = m.group("name")
                args = " ".join((m.group("args") or "").split())
                is_async = bool(m.group("async"))
                ln = base_line_offset + _line_of_offset(js_text, m.start()) - 1
                qname = f"{rel_path}::{name}"
                sid = _alloc(f"symbol:{rel_path}:{name}")
                sig = f"{'async ' if is_async else ''}function {name}({args})"
                sym_rows.append((
                    sid, qname, name, "js_function", rel_path, subsys,
                    ln, ln, sig[:240], None, "[]", "[]", "",
                    f"[js_function] `{sig[:180]}` in `{rel_path}`", "",
                    1, 0, None, 1, "[]", "[]", "unknown", None, "high", "js_regex",
                ))
                cnt += 1

        for fm in FETCH_RE.finditer(js_text):
            ln = base_line_offset + _line_of_offset(js_text, fm.start()) - 1
            raw_url = fm.group("url")
            opts = fm.group("opts") or ""
            mm = re.search(r"method\s*:\s*[\"']([A-Za-z]+)[\"']", opts, re.IGNORECASE)
            method = (mm.group(1).upper() if mm else "GET")
            norm_url, is_dyn = _normalize_dynamic_url(raw_url)
            ui_rows.append((
                rel_path, ln, "js_fetch", f"fetch({raw_url[:80]})", method,
                raw_url[:200], None, "", "dynamic_url" if is_dyn else "unwired_or_unresolved", None,
            ))

        for em in EVENTSOURCE_RE.finditer(js_text):
            ln = base_line_offset + _line_of_offset(js_text, em.start()) - 1
            raw_url = em.group("url")
            _, is_dyn = _normalize_dynamic_url(raw_url)
            ui_rows.append((
                rel_path, ln, "sse_stream", f"EventSource({raw_url[:80]})", "GET",
                raw_url[:200], None, "", "dynamic_url" if is_dyn else "unwired_or_unresolved", None,
            ))
        return cnt

    for row in targets:
        rel_path = row["path"]
        lang = row["language"]
        subsys = row["subsystem"]
        abs_p = repo_root / rel_path
        if not abs_p.is_file():
            continue
        text = abs_p.read_text(encoding="utf-8", errors="replace")
        sym_cnt = 0

        if lang == "javascript":
            sym_cnt += _extract_js_segment(rel_path, subsys, text, 1)
        elif lang == "html_jinja2":
            for sb in SCRIPT_BLOCK_RE.finditer(text):
                sb_line = _line_of_offset(text, sb.start("body"))
                sym_cnt += _extract_js_segment(rel_path, subsys, sb.group("body"), sb_line)

            for fm in FORM_TAG_RE.finditer(text):
                ln = _line_of_offset(text, fm.start())
                attrs = {m.group("k").lower(): m.group("v") for m in ATTR_PAIR_RE.finditer(fm.group("attrs"))}
                action = attrs.get("action", "")
                method = (attrs.get("method", "GET") or "GET").upper()
                ident = attrs.get("id") or attrs.get("name") or f"form@L{ln}"
                _, is_dyn = _normalize_dynamic_url(action)
                ui_rows.append((
                    rel_path, ln, "form", ident, method, action[:200], None, "",
                    "dynamic_url" if is_dyn else ("unwired_or_unresolved" if action else "wired"), None,
                ))

            for hm in HX_ATTR_RE.finditer(text):
                ln = _line_of_offset(text, hm.start())
                verb = hm.group("verb").upper()
                url = hm.group("url")
                _, is_dyn = _normalize_dynamic_url(url)
                ui_rows.append((
                    rel_path, ln, "hx_control", f"hx-{verb.lower()}@L{ln}", verb, url[:200], None, "",
                    "dynamic_url" if is_dyn else "unwired_or_unresolved", None,
                ))

            for om in ONCLICK_RE.finditer(text):
                ln = _line_of_offset(text, om.start())
                expr = om.group("expr").strip()
                fn_m = re.match(r"([A-Za-z_$][A-Za-z0-9_$]*)\s*\(", expr)
                fn_name = fn_m.group(1) if fn_m else ""
                ui_rows.append((
                    rel_path, ln, "button_onclick", f"onclick@L{ln}", "CLICK", "", None, fn_name or expr[:80],
                    "wired" if fn_name else "dynamic_url", None,
                ))

            if rel_path == "app/templates/base.html":
                for nm in NAV_LINK_RE.finditer(text):
                    ln = _line_of_offset(text, nm.start())
                    url = nm.group("url")
                    ui_rows.append((
                        rel_path, ln, "nav_link", f"nav:{url}", "GET", url, None, "", "unwired_or_unresolved", None,
                    ))

        conn.execute(
            "UPDATE files SET symbols_count = ?, extraction_method = ? WHERE path = ?",
            (sym_cnt, "js_and_template_scanner", rel_path),
        )

    conn.executemany(
        """
        INSERT INTO symbols (
            id, qualified_name, name, kind, file, subsystem, start_line, end_line,
            signature, containing_symbol, decorators_json, bases_json, docstring,
            summary, return_annotation, is_exported, is_entrypoint, entrypoint_kind,
            complexity, side_effects_json, framework_registrations_json,
            reachability, reachability_root, confidence, extraction_method
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        sym_rows,
    )
    conn.executemany(
        """
        INSERT INTO ui_interactions (
            template_file, line, element_kind, identifier, event_or_method,
            target_url, resolved_route_id, js_handler, wiring_status, feature_id
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        ui_rows,
    )
    conn.commit()
    return {
        "js_template_files_scanned": len(targets),
        "js_symbols_extracted": len(sym_rows),
        "ui_interactions_extracted": len(ui_rows),
    }
