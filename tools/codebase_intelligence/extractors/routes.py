"""Batch 3 — Route, Middleware & Security Control Chain Extractor + UI-to-Route Linker."""
from __future__ import annotations

import ast
import json
import re
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from tools.codebase_intelligence.extractors.python_ast import file_to_module_name

HTTP_METHODS = {"get", "post", "put", "delete", "patch", "options", "head"}
MUTATING_METHODS = {"POST", "PUT", "DELETE", "PATCH"}


def _eval_str_expr(expr: ast.AST, consts: Dict[str, str]) -> Tuple[str, bool]:
    """Evaluate string literals, f-strings, and simple `+` concatenations using module string constants."""
    if isinstance(expr, ast.Constant) and isinstance(expr.value, str):
        return expr.value, True
    if isinstance(expr, ast.Name) and expr.id in consts:
        return consts[expr.id], True
    if isinstance(expr, ast.BinOp) and isinstance(expr.op, ast.Add):
        l_val, l_ok = _eval_str_expr(expr.left, consts)
        r_val, r_ok = _eval_str_expr(expr.right, consts)
        return l_val + r_val, (l_ok and r_ok)
    if isinstance(expr, ast.JoinedStr):
        parts: List[str] = []
        all_ok = True
        for v in expr.values:
            if isinstance(v, ast.Constant) and isinstance(v.value, str):
                parts.append(v.value)
            elif isinstance(v, ast.FormattedValue):
                sub_val, sub_ok = _eval_str_expr(v.value, consts)
                if sub_ok:
                    parts.append(sub_val)
                else:
                    parts.append("{" + ast.unparse(v.value) + "}")
                    all_ok = False
        return "".join(parts), all_ok
    return ast.unparse(expr), False


def _join_paths(prefix: str, path: str) -> str:
    p1 = prefix.rstrip("/")
    p2 = path if path.startswith("/") or not path else "/" + path
    full = (p1 + p2) if p1 else (p2 or "/")
    return full if full.startswith("/") else "/" + full


def _path_to_regex(route_path: str) -> re.Pattern[str]:
    escaped = re.escape(route_path)
    # Replace `{param}` or `{param:path}` placeholders
    pattern = re.sub(r"\\\{[^}]+\\\}", r"[^/]+", escaped)
    pattern = pattern.replace(r"[^/]+", r"(?:[^/]+|\{param\})")
    return re.compile("^" + pattern + "$")


def _analyze_handler_security(
    fn_node: ast.FunctionDef | ast.AsyncFunctionDef,
    app_id: str,
    method: str,
    full_path: str,
    router_deps: List[str],
    local_helpers: Dict[str, ast.FunctionDef | ast.AsyncFunctionDef],
) -> Dict[str, Any]:
    """Inspect route decorator dependencies, parameter `Depends(...)`, and handler body guards."""
    src_text = ast.unparse(fn_node)
    param_defaults = [ast.unparse(d) for d in list(fn_node.args.defaults) + [x for x in fn_node.args.kw_defaults if x is not None]]
    depends_list = list(router_deps) + [d for d in param_defaults if "Depends(" in d]

    # Expand one level of local helper calls (e.g. `_guard`, `_require_user`, `_verify_worker`)
    helper_texts: List[str] = []
    for sub in ast.walk(fn_node):
        if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Name) and sub.func.id in local_helpers:
            helper_texts.append(ast.unparse(local_helpers[sub.func.id]))
    combined = src_text + "\n" + "\n".join(helper_texts) + "\n" + "\n".join(depends_list)

    evidence: List[str] = []
    auth = "none_detected"
    auth_mech = "none"
    auth_kind = "none_detected"
    authz = "none_detected"
    csrf = "none_detected"
    csrf_kind = "none_detected"
    rate_limit = "none_detected"
    chain_complete = 1
    notes: List[str] = []

    # Public / Login / Health detection
    if full_path in ("/health", "/api/v1/health") or (app_id == "qc_gpu_worker" and full_path == "/health"):
        auth = "public_health_probe"
        auth_mech = "none_intentional"
        auth_kind = "none_detected"
        authz = "public_read_only"
    elif full_path in ("/auth/login", "/auth/logout"):
        if full_path == "/auth/login":
            auth = "public_login_endpoint"
            auth_mech = "credentials_form"
            auth_kind = "none_detected"
            authz = "public_entry"
        else:
            auth = "session_cookie_optional"
            auth_mech = "cookie:qc_session"
            auth_kind = "conditional"
            authz = "authenticated_or_anonymous_logout"

    # `_auth(request, mutating)` pattern used across orchestration/work/watches/studio/files/deliverables
    m_auth = re.search(r"\b_auth\s*\(\s*request(?:\s*,\s*(?P<mut>True|False|mutating\s*=\s*(?:True|False)))?\s*\)", combined)
    if m_auth:
        mut_arg = m_auth.group("mut") or "False"
        is_mut_guard = "True" in mut_arg
        auth = "authenticated_principal"
        auth_mech = "cookie:qc_session | bearer:session_token | bearer:admin_password | bearer:worker_node_token"
        auth_kind = "explicit"
        evidence.append(f"_auth(request, {mut_arg})")
        if "_ensure_human_operator(" in combined:
            authz = "human_operator_only (rejects node:/worker: tokens)"
            evidence.append("_ensure_human_operator(user)")
        else:
            authz = "any_authenticated_principal (admin session or active worker token)"
        if is_mut_guard:
            csrf = "required_for_cookie_exempt_for_bearer (X-CSRF-Token)"
            csrf_kind = "conditional"
            evidence.append("_auth mutating=True -> verify_csrf(X-CSRF-Token) when cookie-authenticated")

    # Worker bearer auth patterns (`Depends(get_authenticated_worker)`, `verify_token`, etc.)
    if auth in ("none_detected",):
        if any(k in combined for k in ("get_authenticated_worker", "_authenticate_worker", "verify_worker", "authenticate_worker_token", "verify_token")):
            auth = "worker_bearer_token"
            auth_mech = "header:Authorization Bearer <worker_token> | X-Worker-Token"
            auth_kind = "explicit"
            authz = "node_scoped_worker_identity"
            evidence.append("Depends(get_authenticated_worker) / worker bearer token check")
        elif "enrollment_token" in combined and "register" in full_path:
            auth = "one_time_enrollment_token"
            auth_mech = "body:enrollment_token (SHA-256 single-use token)"
            auth_kind = "explicit"
            authz = "enrollment_scoped_node"
            evidence.append("enrollment_token verification")
        elif "_guard(" in src_text and "_guard" in local_helpers:
            auth = "authenticated_session"
            auth_mech = "cookie:qc_session"
            auth_kind = "explicit"
            authz = "admin_session_user"
            csrf = "verified_form_or_header_csrf"
            csrf_kind = "explicit"
            evidence.append("_guard(request, csrf_token) -> get_current_user + verify_csrf")
        elif "get_current_user(" in combined or "require_user" in combined or "verify_session_token(" in combined:
            auth = "authenticated_session"
            auth_mech = "cookie:qc_session"
            auth_kind = "explicit"
            authz = "admin_session_user"
            evidence.append("get_current_user(request)")

    if app_id == "qc_gpu_worker" and auth == "none_detected":
        auth = "unauthenticated_loopback_daemon"
        auth_mech = "network_boundary:127.0.0.1:8091 (see AUD-0008)"
        auth_kind = "none_detected"
        authz = "loopback_caller"
        notes.append("Loopback-only GPU daemon without bearer auth (tracked in AUD-0008 / RT-D4).")

    # Explicit CSRF checks if not already resolved
    if method not in MUTATING_METHODS:
        if csrf == "none_detected":
            csrf = "not_applicable_safe_method"
            csrf_kind = "not_applicable_safe_method"
    else:
        if csrf == "none_detected":
            if "verify_csrf(" in combined:
                csrf = "verified_csrf_token"
                csrf_kind = "explicit"
                evidence.append("verify_csrf(...)")
            elif auth in ("worker_bearer_token", "one_time_enrollment_token"):
                csrf = "bearer_or_enrollment_token_endpoint"
                csrf_kind = "bearer_exempt_or_conditional"
            elif app_id == "qc_gpu_worker":
                csrf = "none_loopback_json_daemon"
                csrf_kind = "none_detected"
            elif full_path == "/auth/login":
                csrf = "none_login_form (see AUD-0007)"
                csrf_kind = "none_detected"
                notes.append("Pre-login form has no login-CSRF nonce (tracked in AUD-0007 / RT-D3).")
            else:
                csrf = "none_detected_on_mutating_route"
                csrf_kind = "none_detected"
                chain_complete = 0
                notes.append("Mutating route has no statically detected CSRF check — verify manually.")

    # Rate limiting detection
    if "check_login_rate_limit(" in combined:
        rate_limit = "sqlite_ip_and_account_lockout (5 attempts / 300s)"
        evidence.append("check_login_rate_limit")
    elif "rate_limit" in combined.lower():
        rate_limit = "custom_rate_limit_check"
        evidence.append("rate_limit reference in handler")

    if auth == "none_detected":
        chain_complete = 0
        notes.append("No explicit authentication check statically detected — verify exposure.")

    return {
        "authentication": auth,
        "auth_mechanism": auth_mech,
        "auth_control_kind": auth_kind,
        "authorization": authz,
        "csrf": csrf,
        "csrf_control_kind": csrf_kind,
        "rate_limiting": rate_limit,
        "security_chain_complete": chain_complete,
        "security_notes": " ".join(notes),
        "evidence": evidence,
    }


def run_route_extraction(conn: sqlite3.Connection, repo_root: Path) -> Dict[str, int]:
    conn.execute("DELETE FROM routes")
    conn.execute("DELETE FROM edges WHERE relationship IN ('HANDLED_BY', 'UI_CALLS_ROUTE')")

    # Discover all FastAPI route-bearing files
    route_files = [
        r["path"]
        for r in conn.execute(
            """
            SELECT path FROM files
            WHERE is_first_party_active = 1
              AND language = 'python'
              AND (path IN ('app/main.py', 'qc_gpu_worker/daemon.py', 'worker/vps_worker.py') OR path LIKE 'app/routes/%.py')
            ORDER BY path
            """
        )
    ]

    # Preload symbol IDs per (file, func_name, line)
    sym_by_file_line: Dict[Tuple[str, int], Tuple[str, str]] = {}
    for r in conn.execute("SELECT id, qualified_name, file, start_line FROM symbols WHERE extraction_method = 'python_ast'"):
        sym_by_file_line[(r["file"], r["start_line"])] = (r["id"], r["qualified_name"])

    # Outgoing CALLS from handler symbols to service modules
    callees_by_sym: Dict[str, List[str]] = {}
    for r in conn.execute(
        """
        SELECT e.source, s.qualified_name, s.file
        FROM edges e
        JOIN symbols s ON s.id = e.target
        WHERE e.relationship IN ('CALLS', 'SPAWNS_BACKGROUND')
        """
    ):
        if r["file"].startswith(("app/services/", "qc_gpu_worker/", "vps_agent/")):
            callees_by_sym.setdefault(r["source"], []).append(r["qualified_name"])

    route_rows: List[Tuple[Any, ...]] = []
    edge_rows: List[Tuple[Any, ...]] = []
    unresolved_route_decos = 0

    for rel_path in route_files:
        tree = ast.parse((repo_root / rel_path).read_text(encoding="utf-8-sig", errors="replace"), filename=rel_path)
        mod_name = file_to_module_name(rel_path)

        if rel_path.startswith("app/"):
            app_id = "control_server"
            middlewares = ["UploadSizeLimitMiddleware (app/main.py:83)"]
        elif rel_path.startswith("qc_gpu_worker/"):
            app_id = "qc_gpu_worker"
            middlewares = []
        else:
            app_id = "legacy_vps_worker"
            middlewares = []

        # Collect module string constants (e.g. `API = "/api/v1/projects/{project_id}/orchestration"`) and `router = APIRouter(...)`
        str_consts: Dict[str, str] = {}
        router_prefix = ""
        router_tags: List[str] = []
        router_deps: List[str] = []
        local_helpers: Dict[str, ast.FunctionDef | ast.AsyncFunctionDef] = {}

        for stmt in tree.body:
            if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
                tname = stmt.targets[0].id
                val, ok = _eval_str_expr(stmt.value, str_consts)
                if ok and isinstance(stmt.value, (ast.Constant, ast.JoinedStr, ast.BinOp)):
                    str_consts[tname] = val
                if isinstance(stmt.value, ast.Call) and "APIRouter" in ast.unparse(stmt.value.func):
                    for kw in stmt.value.keywords:
                        if kw.arg == "prefix":
                            p_val, _ = _eval_str_expr(kw.value, str_consts)
                            router_prefix = p_val
                        elif kw.arg == "tags" and isinstance(kw.value, (ast.List, ast.Tuple)):
                            router_tags = [ast.unparse(el).strip("\"'") for el in kw.value.elts]
                        elif kw.arg == "dependencies":
                            router_deps.append(ast.unparse(kw.value))
            elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                local_helpers[stmt.name] = stmt

        def _scan_functions(stmts: List[ast.stmt]) -> None:
            nonlocal unresolved_route_decos
            for stmt in stmts:
                if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    for dec in stmt.decorator_list:
                        if not isinstance(dec, ast.Call) or not isinstance(dec.func, ast.Attribute):
                            continue
                        owner = ast.unparse(dec.func.value)
                        attr = dec.func.attr.lower()
                        if owner not in ("router", "app"):
                            continue
                        methods: List[str] = []
                        if attr in HTTP_METHODS:
                            methods = [attr.upper()]
                        elif attr == "api_route":
                            methods = ["GET"]
                            for kw in dec.keywords:
                                if kw.arg == "methods" and isinstance(kw.value, (ast.List, ast.Tuple)):
                                    methods = [ast.unparse(e).strip("\"'").upper() for e in kw.value.elts]
                        else:
                            continue

                        raw_subpath = ""
                        path_ok = True
                        if dec.args:
                            raw_subpath, path_ok = _eval_str_expr(dec.args[0], str_consts)
                        for kw in dec.keywords:
                            if kw.arg == "path":
                                raw_subpath, path_ok = _eval_str_expr(kw.value, str_consts)

                        eff_prefix = router_prefix if owner == "router" else ""
                        full_path = _join_paths(eff_prefix, raw_subpath)
                        if not path_ok:
                            unresolved_route_decos += 1

                        resp_cls = ""
                        resp_model = ""
                        dec_deps: List[str] = list(router_deps)
                        for kw in dec.keywords:
                            if kw.arg == "response_class":
                                resp_cls = ast.unparse(kw.value)
                            elif kw.arg == "response_model":
                                resp_model = ast.unparse(kw.value)
                            elif kw.arg == "dependencies":
                                dec_deps.append(ast.unparse(kw.value))

                        # Request schema detection from annotated non-primitive args
                        req_schemas: List[str] = []
                        for arg in list(stmt.args.args) + list(stmt.args.kwonlyargs):
                            if arg.annotation is not None:
                                ann_str = ast.unparse(arg.annotation)
                                base_ann = ann_str.split("[", 1)[0].strip()
                                if base_ann not in ("Request", "Response", "str", "int", "float", "bool", "Optional", "Dict", "List", "Any", "UploadFile"):
                                    req_schemas.append(ann_str)

                        sym_id, sym_qname = sym_by_file_line.get(
                            (rel_path, stmt.lineno),
                            (f"symbol:{mod_name}:{stmt.name}", f"{mod_name}.{stmt.name}"),
                        )
                        sec = _analyze_handler_security(stmt, app_id, methods[0], full_path, dec_deps, local_helpers)
                        svc_deps = sorted(set(callees_by_sym.get(sym_id, [])))

                        # Detect external / network side-effects in handler or direct callees
                        ext_calls: List[str] = []
                        body_unp = ast.unparse(stmt).lower()
                        if "httpx" in body_unp or "urlopen" in body_unp:
                            ext_calls.append("outbound_http")
                        if "ssh" in body_unp or "probe_remote" in body_unp:
                            ext_calls.append("outbound_ssh")

                        for m in methods:
                            sec_m = _analyze_handler_security(stmt, app_id, m, full_path, dec_deps, local_helpers) if len(methods) > 1 else sec
                            rid = f"route:{app_id}:{m}:{full_path}"
                            route_rows.append((
                                rid,
                                app_id,
                                m,
                                full_path,
                                eff_prefix,
                                json.dumps(router_tags),
                                sym_id,
                                sym_qname,
                                rel_path,
                                getattr(dec, "lineno", stmt.lineno),
                                resp_cls,
                                ", ".join(req_schemas),
                                resp_model or (ast.unparse(stmt.returns) if stmt.returns else ""),
                                json.dumps(middlewares),
                                sec_m["authentication"],
                                sec_m["auth_mechanism"],
                                sec_m["auth_control_kind"],
                                sec_m["authorization"],
                                sec_m["csrf"],
                                sec_m["csrf_control_kind"],
                                sec_m["rate_limiting"],
                                sec_m["security_chain_complete"],
                                sec_m["security_notes"],
                                json.dumps(svc_deps),
                                "[]",  # populated after Batch 4 SQL data_access extraction
                                json.dumps(ext_calls),
                                "[]",  # populated below from ui_interactions
                                "[]",  # populated after Batch 4 test indexing
                                json.dumps([f"{rel_path}:{stmt.lineno}"] + sec_m["evidence"]),
                                "confirmed" if path_ok else "inferred",
                            ))
                            edge_rows.append((
                                rid, sym_id, "route", "symbol", "HANDLED_BY",
                                "confirmed", rel_path, stmt.lineno, f"{m} {full_path}",
                            ))
                    # Recurse into nested factory functions (e.g. `create_gpu_worker_app` in `qc_gpu_worker/daemon.py`)
                    nested = [s for s in stmt.body if isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef))]
                    if nested:
                        _scan_functions(nested)

                elif isinstance(stmt, (ast.Expr, ast.For)):
                    # Handle direct or loop-unrolled `router.add_api_route(...)` / `app.add_api_route(...)` registrations
                    loop_bindings: List[Dict[str, str]] = [{}]
                    calls_to_check: List[ast.Call] = []
                    if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
                        calls_to_check = [stmt.value]
                    elif isinstance(stmt, ast.For) and isinstance(stmt.target, ast.Name) and isinstance(stmt.iter, (ast.Tuple, ast.List)):
                        lvar = stmt.target.id
                        vals = [el.value for el in stmt.iter.elts if isinstance(el, ast.Constant) and isinstance(el.value, str)]
                        if vals:
                            loop_bindings = [{lvar: v} for v in vals]
                            for bstmt in stmt.body:
                                if isinstance(bstmt, ast.Expr) and isinstance(bstmt.value, ast.Call):
                                    calls_to_check.append(bstmt.value)

                    for call in calls_to_check:
                        if not isinstance(call.func, ast.Attribute) or call.func.attr != "add_api_route":
                            continue
                        owner = ast.unparse(call.func.value)
                        if owner not in ("router", "app") or len(call.args) < 2:
                            continue
                        methods = ["GET"]
                        for kw in call.keywords:
                            if kw.arg == "methods" and isinstance(kw.value, (ast.List, ast.Tuple)):
                                methods = [ast.unparse(e).strip("\"'").upper() for e in kw.value.elts]
                        h_expr = call.args[1]
                        h_fn_name = h_expr.func.id if (isinstance(h_expr, ast.Call) and isinstance(h_expr.func, ast.Name)) else ast.unparse(h_expr)
                        h_node = local_helpers.get(h_fn_name)
                        sym_id, sym_qname = (
                            sym_by_file_line.get((rel_path, h_node.lineno), (f"symbol:{mod_name}:{h_fn_name}", f"{mod_name}.{h_fn_name}"))
                            if h_node is not None
                            else (f"symbol:{mod_name}", mod_name)
                        )
                        svc_deps = sorted(set(callees_by_sym.get(sym_id, [])))
                        for bind in loop_bindings:
                            merged_consts = {**str_consts, **bind}
                            raw_subpath, path_ok = _eval_str_expr(call.args[0], merged_consts)
                            eff_prefix = router_prefix if owner == "router" else ""
                            full_path = _join_paths(eff_prefix, raw_subpath)
                            if not path_ok:
                                unresolved_route_decos += 1
                            for m in methods:
                                sec_m = (
                                    _analyze_handler_security(h_node, app_id, m, full_path, router_deps, local_helpers)
                                    if h_node is not None
                                    else {
                                        "authentication": "none_detected",
                                        "auth_mechanism": "unknown",
                                        "auth_control_kind": "unknown",
                                        "authorization": "unknown",
                                        "csrf": "unknown",
                                        "csrf_control_kind": "unknown",
                                        "rate_limiting": "none_detected",
                                        "security_chain_complete": 0,
                                        "security_notes": "Programmatic add_api_route target could not be resolved locally.",
                                        "evidence": [],
                                    }
                                )
                                rid = f"route:{app_id}:{m}:{full_path}"
                                route_rows.append((
                                    rid, app_id, m, full_path, eff_prefix, json.dumps(router_tags),
                                    sym_id, sym_qname, rel_path, getattr(call, "lineno", stmt.lineno),
                                    "", "", "", json.dumps(middlewares),
                                    sec_m["authentication"], sec_m["auth_mechanism"], sec_m["auth_control_kind"],
                                    sec_m["authorization"], sec_m["csrf"], sec_m["csrf_control_kind"],
                                    sec_m["rate_limiting"], sec_m["security_chain_complete"], sec_m["security_notes"],
                                    json.dumps(svc_deps), "[]", "[]", "[]", "[]",
                                    json.dumps([f"{rel_path}:{getattr(call, 'lineno', stmt.lineno)} (add_api_route)"] + sec_m["evidence"]),
                                    "confirmed" if path_ok else "inferred",
                                ))
                                edge_rows.append((
                                    rid, sym_id, "route", "symbol", "HANDLED_BY",
                                    "confirmed", rel_path, getattr(call, "lineno", stmt.lineno), f"{m} {full_path}",
                                ))

        _scan_functions(tree.body)

    # Deduplicate route IDs if any decorator registered twice
    dedup_routes: Dict[str, Tuple[Any, ...]] = {}
    for r in route_rows:
        dedup_routes[r[0]] = r

    conn.executemany(
        """
        INSERT INTO routes (
            id, app_id, method, path, router_prefix, router_tags_json,
            handler_symbol_id, handler_qualified_name, file, line,
            response_class, request_schema, response_schema, middleware_json,
            authentication, auth_mechanism, auth_control_kind, authorization,
            csrf, csrf_control_kind, rate_limiting, security_chain_complete,
            security_notes, service_dependencies_json, data_dependencies_json,
            external_calls_json, ui_consumers_json, tests_json, evidence_json, confidence
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        list(dedup_routes.values()),
    )

    # Match UI interactions (forms, hx-*, fetch, SSE, nav links) to extracted control_server routes!
    compiled_routes: List[Tuple[str, str, str, re.Pattern[str]]] = [
        (r[0], r[2], r[3], _path_to_regex(r[3]))
        for r in dedup_routes.values()
        if r[1] == "control_server"
    ]
    ui_consumers_by_route: Dict[str, Set[str]] = {}
    wired_ui = 0
    for ui in conn.execute("SELECT id, template_file, line, element_kind, event_or_method, target_url, wiring_status FROM ui_interactions").fetchall():
        raw_u = (ui["target_url"] or "").strip()
        if not raw_u:
            continue
        if raw_u.startswith(("http://", "https://", "#", "javascript:")):
            conn.execute("UPDATE ui_interactions SET wiring_status = 'external_or_anchor' WHERE id = ?", (ui["id"],))
            continue
        norm_u = re.sub(r"\{\{[^}]+\}\}", "{param}", raw_u)
        norm_u = re.sub(r"\$\{[^}]+\}", "{param}", norm_u)
        norm_u = norm_u.split("?", 1)[0].split("#", 1)[0]
        if not norm_u.startswith("/"):
            continue
        matched_rid: Optional[str] = None
        for rid, rmethod, rpath, rx in compiled_routes:
            if rmethod == ui["event_or_method"] and (rpath == norm_u or rx.match(norm_u)):
                matched_rid = rid
                break
        if not matched_rid:
            for rid, _rmethod, rpath, rx in compiled_routes:
                if rpath == norm_u or rx.match(norm_u):
                    matched_rid = rid
                    break
        if matched_rid:
            wired_ui += 1
            status_val = "dynamic_url" if ("{{" in raw_u or "${" in raw_u) else "wired"
            conn.execute(
                "UPDATE ui_interactions SET resolved_route_id = ?, wiring_status = ? WHERE id = ?",
                (matched_rid, status_val, ui["id"]),
            )
            ui_consumers_by_route.setdefault(matched_rid, set()).add(f"{ui['template_file']}:{ui['line']} ({ui['element_kind']})")
            edge_rows.append((
                f"file:{ui['template_file']}", matched_rid, "ui", "route", "UI_CALLS_ROUTE",
                "high" if status_val == "dynamic_url" else "confirmed",
                ui["template_file"], ui["line"], f"{ui['element_kind']} -> {raw_u[:100]}",
            ))

    for rid, consumers in ui_consumers_by_route.items():
        conn.execute("UPDATE routes SET ui_consumers_json = ? WHERE id = ?", (json.dumps(sorted(consumers)), rid))

    conn.executemany(
        """
        INSERT INTO edges (
            source, target, source_kind, target_kind, relationship,
            confidence, evidence_file, evidence_line, detail
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        edge_rows,
    )
    conn.commit()
    return {
        "routes_extracted": len(dedup_routes),
        "control_server_routes": sum(1 for r in dedup_routes.values() if r[1] == "control_server"),
        "qc_gpu_worker_routes": sum(1 for r in dedup_routes.values() if r[1] == "qc_gpu_worker"),
        "legacy_vps_worker_routes": sum(1 for r in dedup_routes.values() if r[1] == "legacy_vps_worker"),
        "ui_controls_wired_to_routes": wired_ui,
        "unresolved_route_decorators": unresolved_route_decos,
    }
