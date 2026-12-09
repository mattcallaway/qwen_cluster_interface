"""Batch 2 & 5 — JavaScript Symbol, Intra-IIFE Call Graph & Jinja2 HTML Template UI Interaction Extractor."""
from __future__ import annotations

import re
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

JS_FUNC_RE = re.compile(
    r"(?:^|[\s;(\{])(?:export\s+)?(?P<async>async\s+)?function\s+(?P<name>[A-Za-z_$][A-Za-z0-9_$]*)\s*\((?P<args>[^)]*)\)\s*\{",
    re.MULTILINE,
)
JS_ARROW_RE = re.compile(
    r"(?:^|[\s;(\{])(?:const|let|var)\s+(?P<name>[A-Za-z_$][A-Za-z0-9_$]*)\s*=\s*(?P<async>async\s+)?\((?P<args>[^)]*)\)\s*=>",
    re.MULTILINE,
)
JS_IDENT_TOKEN_RE = re.compile(
    r"(?<![A-Za-z0-9_$.])(?P<ident>\$|[A-Za-z_$][A-Za-z0-9_$]*)(?![A-Za-z0-9_$])"
)
SCRIPT_SRC_RE = re.compile(
    r"<script\b[^>]*\bsrc\s*=\s*[\"'](?P<src>[^\"']+)[\"'][^>]*>",
    re.IGNORECASE,
)
SCRIPT_BLOCK_RE = re.compile(r"<script\b(?P<attrs>[^>]*)>(?P<body>.*?)</script>", re.DOTALL | re.IGNORECASE)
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


def _mask_js_comments_and_strings(js_text: str) -> str:
    """Replace JS comments and string literal contents with spaces (preserving newlines and character offsets)."""
    out = list(js_text)
    i = 0
    n = len(js_text)
    while i < n:
        ch = js_text[i]
        nxt = js_text[i + 1] if i + 1 < n else ""
        if ch == "/" and nxt == "/":
            out[i] = " "
            out[i + 1] = " "
            i += 2
            while i < n and js_text[i] != "\n":
                out[i] = " "
                i += 1
        elif ch == "/" and nxt == "*":
            out[i] = " "
            out[i + 1] = " "
            i += 2
            while i < n:
                if js_text[i] == "*" and i + 1 < n and js_text[i + 1] == "/":
                    out[i] = " "
                    out[i + 1] = " "
                    i += 2
                    break
                if js_text[i] != "\n":
                    out[i] = " "
                i += 1
        elif ch in ("'", '"', "`"):
            quote = ch
            out[i] = " "
            i += 1
            while i < n:
                c = js_text[i]
                if c == "\\" and i + 1 < n:
                    if js_text[i] != "\n":
                        out[i] = " "
                    if js_text[i + 1] != "\n":
                        out[i + 1] = " "
                    i += 2
                    continue
                if c == quote:
                    out[i] = " "
                    i += 1
                    break
                if c != "\n":
                    out[i] = " "
                i += 1
        else:
            i += 1
    return "".join(out)


def _find_matching_brace(masked_js: str, open_idx: int) -> int:
    """Return index of matching `}` in masked JS text, or end of string if unbalanced."""
    depth = 0
    for idx in range(open_idx, len(masked_js)):
        c = masked_js[idx]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return idx
    return max(open_idx, len(masked_js) - 1)


def _find_arrow_expr_end(masked_js: str, start_idx: int) -> int:
    """Find the end of a concise arrow function expression `(...) => expr`."""
    p_depth = 0
    b_depth = 0
    k_depth = 0
    for idx in range(start_idx, len(masked_js)):
        c = masked_js[idx]
        if c == "(":
            p_depth += 1
        elif c == ")":
            if p_depth == 0 and b_depth == 0 and k_depth == 0:
                return idx
            p_depth = max(0, p_depth - 1)
        elif c == "{":
            b_depth += 1
        elif c == "}":
            if b_depth == 0 and p_depth == 0 and k_depth == 0:
                return idx
            b_depth = max(0, b_depth - 1)
        elif c == "[":
            k_depth += 1
        elif c == "]":
            k_depth = max(0, k_depth - 1)
        elif c in (";", "\n") and p_depth == 0 and b_depth == 0 and k_depth == 0:
            return idx
    return max(start_idx, len(masked_js) - 1)


def _resolve_static_js_path(src_attr: str) -> Optional[str]:
    clean = src_attr.strip().split("?", 1)[0].split("#", 1)[0]
    if clean.startswith("/static/"):
        return "app/static/" + clean[len("/static/") :]
    return None


def run_js_and_template_extraction(
    conn: sqlite3.Connection,
    repo_root: Path,
    target_paths: Optional[List[str]] = None,
) -> Dict[str, int]:
    js_tpl_rows = conn.execute(
        """
        SELECT path, language, subsystem, file_type, line_count
        FROM files
        WHERE is_first_party_active = 1
          AND language IN ('javascript', 'html_jinja2')
          AND file_type != 'vendored_frontend'
        ORDER BY path
        """
    ).fetchall()

    # Discover external `/static/js/*.js` bundles referenced by active Jinja2 HTML templates
    template_loaded_js: Set[str] = set()
    for r in js_tpl_rows:
        if r["language"] != "html_jinja2":
            continue
        tp = repo_root / r["path"]
        if not tp.is_file():
            continue
        t_txt = tp.read_text(encoding="utf-8", errors="replace")
        for sm in SCRIPT_SRC_RE.finditer(t_txt):
            mapped = _resolve_static_js_path(sm.group("src"))
            if mapped:
                template_loaded_js.add(mapped)

    if target_paths is None:
        targets = js_tpl_rows
        conn.execute("DELETE FROM symbols WHERE extraction_method = 'js_regex'")
        conn.execute("DELETE FROM ui_interactions")
        conn.execute(
            "DELETE FROM edges WHERE relationship = 'CALLS' AND (evidence_file LIKE '%.js' OR evidence_file LIKE '%.mjs' OR evidence_file LIKE '%.cjs' OR evidence_file LIKE '%.html')"
        )
    else:
        tset = set(target_paths)
        targets = [r for r in js_tpl_rows if r["path"] in tset]
        for r in targets:
            conn.execute("DELETE FROM symbols WHERE file = ? AND extraction_method = 'js_regex'", (r["path"],))
            conn.execute("DELETE FROM ui_interactions WHERE template_file = ?", (r["path"],))
            conn.execute("DELETE FROM edges WHERE evidence_file = ? AND relationship = 'CALLS'", (r["path"],))

    sym_rows: List[Tuple[Any, ...]] = []
    ui_rows: List[Tuple[Any, ...]] = []
    js_edge_rows: List[Tuple[Any, ...]] = []
    seen_ids: Dict[str, int] = {}

    def _alloc(base: str) -> str:
        c = seen_ids.get(base, 0) + 1
        seen_ids[base] = c
        return base if c == 1 else f"{base}#{c}"

    def _extract_js_segment(
        rel_path: str,
        subsys: str,
        js_text: str,
        base_line_offset: int,
        file_line_limit: int,
        is_template_executed: bool,
    ) -> int:
        masked = _mask_js_comments_and_strings(js_text)
        func_defs: List[Dict[str, Any]] = []

        for m in JS_FUNC_RE.finditer(js_text):
            name = m.group("name")
            name_off = m.start("name")
            open_brace = m.end() - 1
            close_brace = _find_matching_brace(masked, open_brace)
            start_ln = base_line_offset + _line_of_offset(js_text, name_off) - 1
            end_ln = min(max(start_ln, file_line_limit), max(start_ln, base_line_offset + _line_of_offset(js_text, close_brace) - 1))
            func_defs.append({
                "name": name,
                "args": " ".join((m.group("args") or "").split()),
                "is_async": bool(m.group("async")),
                "decl_start": m.start(),
                "body_start": open_brace + 1,
                "body_end": close_brace,
                "decl_end": close_brace + 1,
                "start_line": start_ln,
                "end_line": end_ln,
            })

        for m in JS_ARROW_RE.finditer(js_text):
            name = m.group("name")
            name_off = m.start("name")
            after_arrow = m.end()
            ws_pos = after_arrow
            while ws_pos < len(masked) and masked[ws_pos].isspace():
                ws_pos += 1
            if ws_pos < len(masked) and masked[ws_pos] == "{":
                body_start = ws_pos + 1
                body_end = _find_matching_brace(masked, ws_pos)
                decl_end = body_end + 1
            else:
                body_start = ws_pos
                body_end = _find_arrow_expr_end(masked, ws_pos)
                decl_end = body_end
            start_ln = base_line_offset + _line_of_offset(js_text, name_off) - 1
            end_ln = min(max(start_ln, file_line_limit), max(start_ln, base_line_offset + _line_of_offset(js_text, body_end) - 1))
            func_defs.append({
                "name": name,
                "args": " ".join((m.group("args") or "").split()),
                "is_async": bool(m.group("async")),
                "decl_start": m.start(),
                "body_start": body_start,
                "body_end": body_end,
                "decl_end": decl_end,
                "start_line": start_ln,
                "end_line": end_ln,
            })

        func_defs.sort(key=lambda d: d["decl_start"])
        by_name: Dict[str, Dict[str, Any]] = {}
        for fd in func_defs:
            name = fd["name"]
            qname = f"{rel_path}::{name}"
            sid = _alloc(f"symbol:{rel_path}:{name}")
            sig = f"{'async ' if fd['is_async'] else ''}function {name}({fd['args']})"
            fd["sid"] = sid
            fd["qname"] = qname
            fd["sig"] = sig
            fd["is_iife_root_called"] = False
            by_name.setdefault(name, fd)

        # Build a character mask of named function bodies so we can distinguish top-level IIFE init calls from intra-function calls
        in_named_fn = bytearray(len(masked))
        for fd in func_defs:
            s_i = max(0, fd["decl_start"])
            e_i = min(len(masked), fd["decl_end"])
            for k in range(s_i, e_i):
                in_named_fn[k] = 1

        # 1. Intra-function JS CALLS & callback references (including IIFE closures like `el`, `$`, `api`, `lv`)
        seen_js_edges: Set[Tuple[str, str, int]] = set()
        for fd in func_defs:
            caller_sid = fd["sid"]
            b_start = fd["body_start"]
            b_end = fd["body_end"]
            if b_end <= b_start:
                continue
            # Mask out any nested named function definitions inside fd so nested bodies aren't double-counted on outer fn
            sub_slice = list(masked[b_start:b_end])
            for inner in func_defs:
                if inner is not fd and inner["decl_start"] >= b_start and inner["decl_end"] <= b_end:
                    for k in range(inner["decl_start"] - b_start, inner["decl_end"] - b_start):
                        if sub_slice[k] != "\n":
                            sub_slice[k] = " "
            body_masked = "".join(sub_slice)
            for im in JS_IDENT_TOKEN_RE.finditer(body_masked):
                ident = im.group("ident")
                target_fd = by_name.get(ident)
                if target_fd is None or target_fd["sid"] == caller_sid:
                    continue
                abs_off = b_start + im.start()
                after_tok = b_start + im.end()
                while after_tok < len(masked) and masked[after_tok] in (" ", "\t"):
                    after_tok += 1
                # Exclude object literal property keys `ident:` unless ternary `? ident :`
                if after_tok < len(masked) and masked[after_tok] == ":":
                    continue
                call_ln = base_line_offset + _line_of_offset(js_text, abs_off) - 1
                ekey = (caller_sid, target_fd["sid"], call_ln)
                if ekey not in seen_js_edges:
                    seen_js_edges.add(ekey)
                    js_edge_rows.append((
                        caller_sid, target_fd["sid"], "symbol", "symbol", "CALLS",
                        "confirmed", rel_path, call_ln, ident,
                    ))

        # 2. Top-level `<script>` / IIFE initialization execution scope (outside named function declarations)
        if is_template_executed and by_name:
            for im in JS_IDENT_TOKEN_RE.finditer(masked):
                off = im.start()
                if in_named_fn[off]:
                    continue
                ident = im.group("ident")
                target_fd = by_name.get(ident)
                if target_fd is None:
                    continue
                after_tok = im.end()
                while after_tok < len(masked) and masked[after_tok] in (" ", "\t"):
                    after_tok += 1
                if after_tok < len(masked) and masked[after_tok] == ":":
                    continue
                target_fd["is_iife_root_called"] = True

        for fd in func_defs:
            is_ep = 1 if fd["is_iife_root_called"] else 0
            ep_kind = "js_iife_init" if is_ep else None
            sym_rows.append((
                fd["sid"], fd["qname"], fd["name"], "js_function", rel_path, subsys,
                fd["start_line"], fd["end_line"], fd["sig"][:240], None, "[]", "[]", "",
                f"[js_function] `{fd['sig'][:180]}` in `{rel_path}`", "",
                1, is_ep, ep_kind, 1, "[]", "[]", "unknown", None, "high", "js_regex",
            ))

        for fm in FETCH_RE.finditer(js_text):
            ln = base_line_offset + _line_of_offset(js_text, fm.start()) - 1
            raw_url = fm.group("url")
            opts = fm.group("opts") or ""
            mm = re.search(r"method\s*:\s*[\"']([A-Za-z]+)[\"']", opts, re.IGNORECASE)
            method = mm.group(1).upper() if mm else "GET"
            _, is_dyn = _normalize_dynamic_url(raw_url)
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
        return len(func_defs)

    for row in targets:
        rel_path = row["path"]
        lang = row["language"]
        subsys = row["subsystem"]
        abs_p = repo_root / rel_path
        if not abs_p.is_file():
            continue
        text = abs_p.read_text(encoding="utf-8", errors="replace")
        file_lc = max(1, int(row["line_count"] or (text.count("\n") + 1)))
        sym_cnt = 0

        if lang == "javascript":
            is_tpl_loaded = rel_path in template_loaded_js
            sym_cnt += _extract_js_segment(rel_path, subsys, text, 1, file_lc, is_tpl_loaded)
        elif lang == "html_jinja2":
            for sm in SCRIPT_SRC_RE.finditer(text):
                ln = _line_of_offset(text, sm.start())
                src_u = sm.group("src").strip()
                mapped_js = _resolve_static_js_path(src_u)
                ui_rows.append((
                    rel_path, ln, "script_include", f"script:{src_u[:80]}", "LOAD",
                    src_u[:200], None, mapped_js or "", "wired" if mapped_js else "external_or_vendored", None,
                ))

            for sb in SCRIPT_BLOCK_RE.finditer(text):
                if "src=" in (sb.group("attrs") or "").lower() and not (sb.group("body") or "").strip():
                    continue
                sb_line = _line_of_offset(text, sb.start("body"))
                sym_cnt += _extract_js_segment(rel_path, subsys, sb.group("body"), sb_line, file_lc, True)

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
    conn.executemany(
        """
        INSERT INTO edges (
            source, target, source_kind, target_kind, relationship,
            confidence, evidence_file, evidence_line, detail
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        js_edge_rows,
    )
    conn.commit()
    return {
        "js_template_files_scanned": len(targets),
        "js_symbols_extracted": len(sym_rows),
        "js_call_edges_extracted": len(js_edge_rows),
        "ui_interactions_extracted": len(ui_rows),
    }
