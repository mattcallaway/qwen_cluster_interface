"""Batch 2 — Python AST Symbol Dictionary, Import Resolver, Call Graph & Unresolved Reference Extractor."""
from __future__ import annotations

import ast
import json
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

STDLIB_MODULES: Set[str] = set(getattr(sys, "stdlib_module_names", ())) | {
    "typing_extensions",
    "__future__",
}


def file_to_module_name(rel_path: str) -> str:
    p = rel_path.replace("\\", "/")
    if p.endswith("/__init__.py"):
        return p[: -len("/__init__.py")].replace("/", ".")
    if p.endswith(".py"):
        return p[:-3].replace("/", ".")
    return p.replace("/", ".")


def compute_cyclomatic_complexity(node: ast.AST) -> int:
    cc = 1
    for child in ast.walk(node):
        if isinstance(child, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.IfExp, ast.With, ast.AsyncWith)):
            cc += 1
        elif isinstance(child, ast.BoolOp):
            cc += max(1, len(child.values) - 1)
        elif isinstance(child, ast.comprehension):
            cc += 1 + len(child.ifs)
    return cc


def format_signature(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    args_parts: List[str] = []
    posonly = getattr(node.args, "posonlyargs", [])
    all_pos = list(posonly) + list(node.args.args)
    defaults = list(node.args.defaults)
    pad = len(all_pos) - len(defaults)
    for idx, arg in enumerate(all_pos):
        ann = f": {ast.unparse(arg.annotation)}" if arg.annotation is not None else ""
        d_idx = idx - pad
        default = f" = {ast.unparse(defaults[d_idx])}" if d_idx >= 0 else ""
        args_parts.append(f"{arg.arg}{ann}{default}")
        if posonly and idx == len(posonly) - 1:
            args_parts.append("/")
    if node.args.vararg:
        va = node.args.vararg
        ann = f": {ast.unparse(va.annotation)}" if va.annotation is not None else ""
        args_parts.append(f"*{va.arg}{ann}")
    elif node.args.kwonlyargs:
        args_parts.append("*")
    for kw_arg, kw_def in zip(node.args.kwonlyargs, node.args.kw_defaults):
        ann = f": {ast.unparse(kw_arg.annotation)}" if kw_arg.annotation is not None else ""
        default = f" = {ast.unparse(kw_def)}" if kw_def is not None else ""
        args_parts.append(f"{kw_arg.arg}{ann}{default}")
    if node.args.kwarg:
        ka = node.args.kwarg
        ann = f": {ast.unparse(ka.annotation)}" if ka.annotation is not None else ""
        args_parts.append(f"**{ka.arg}{ann}")
    ret = f" -> {ast.unparse(node.returns)}" if node.returns is not None else ""
    prefix = "async def " if isinstance(node, ast.AsyncFunctionDef) else "def "
    sig = f"{prefix}{node.name}({', '.join(args_parts)}){ret}"
    return sig if len(sig) <= 280 else sig[:277] + "..."


def detect_side_effects(node: ast.AST) -> List[str]:
    tags: Set[str] = set()
    for sub in ast.walk(node):
        if isinstance(sub, ast.Call):
            fn_txt = ""
            try:
                fn_txt = ast.unparse(sub.func)
            except Exception:
                pass
            low = fn_txt.lower()
            if any(k in low for k in ("execute(", "executemany", ".execute", "get_db_connection", "sqlite3.connect")):
                tags.add("db_query")
            if "db_transaction" in low or "begin immediate" in low:
                tags.add("db_transaction")
            if any(k in low for k in ("httpx.", "requests.", "urlopen", "asyncclient", "client.post", "client.get")):
                tags.add("http_client")
            if any(k in low for k in ("subprocess.", "popen", "create_subprocess")):
                tags.add("subprocess")
            if any(k in low for k in ("paramiko", "sshclient", "_ssh_client", "probe_remote_ssh")):
                tags.add("ssh_network")
            if any(k in low for k in (".write_text", ".write_bytes", "open(", ".mkdir", "shutil.", ".unlink")):
                tags.add("filesystem_io")
            if any(k in low for k in ("threading.thread", ".start_background")):
                tags.add("background_thread")
            if any(k in low for k in ("asyncio.create_task", "asyncio.to_thread", "loop.run_in_executor")):
                tags.add("asyncio_spawn")
            if any(k in low for k in ("os.getenv", "os.environ")):
                tags.add("env_access")
    return sorted(tags)


def summarize_docstring(doc: Optional[str], fallback: str) -> Tuple[str, str]:
    if not doc:
        return "", fallback
    cleaned = doc.strip()
    first_line = next((ln.strip() for ln in cleaned.splitlines() if ln.strip()), "")
    summary = first_line[:220] if first_line else fallback
    return cleaned[:1500], f"[docstring] {summary}"


def resolve_relative_module(current_file: str, module: Optional[str], level: int) -> str:
    parts = current_file.replace("\\", "/").split("/")
    pkg_parts = parts[:-1]
    if level > 1:
        up = level - 1
        pkg_parts = pkg_parts[:-up] if up <= len(pkg_parts) else []
    base = ".".join(pkg_parts)
    if module:
        return f"{base}.{module}" if base else module
    return base


def run_python_ast_extraction(
    conn: sqlite3.Connection,
    repo_root: Path,
    target_paths: Optional[List[str]] = None,
) -> Dict[str, int]:
    """Extract Python AST symbols, imports, call edges, and dynamic unresolved references.

    If target_paths is None, indexes all active first-party Python files.
    """
    all_py_rows = conn.execute(
        "SELECT path, subsystem FROM files WHERE language = 'python' AND is_first_party_active = 1 ORDER BY path"
    ).fetchall()
    module_to_file: Dict[str, str] = {}
    file_to_subsys: Dict[str, str] = {}
    for r in all_py_rows:
        mod = file_to_module_name(r["path"])
        module_to_file[mod] = r["path"]
        file_to_subsys[r["path"]] = r["subsystem"]

    if target_paths is None:
        files_to_parse = [r["path"] for r in all_py_rows]
        conn.execute("DELETE FROM symbols WHERE extraction_method = 'python_ast'")
        conn.execute("DELETE FROM imports")
        conn.execute("DELETE FROM edges WHERE relationship IN ('IMPORTS', 'CALLS', 'INHERITS')")
        conn.execute("DELETE FROM unresolved_references WHERE ref_kind IN ('dynamic_import', 'getattr_reflection', 'callback_dispatch')")
    else:
        files_to_parse = [p for p in target_paths if p in file_to_subsys]
        for p in files_to_parse:
            conn.execute("DELETE FROM symbols WHERE file = ? AND extraction_method = 'python_ast'", (p,))
            conn.execute("DELETE FROM imports WHERE source_file = ?", (p,))
            conn.execute("DELETE FROM edges WHERE evidence_file = ? AND relationship IN ('IMPORTS', 'CALLS', 'INHERITS')", (p,))
            conn.execute("DELETE FROM unresolved_references WHERE source_file = ? AND ref_kind IN ('dynamic_import', 'getattr_reflection', 'callback_dispatch')", (p,))

    parsed_trees: Dict[str, ast.Module] = {}
    symbol_rows: List[Tuple[Any, ...]] = []
    import_rows: List[Tuple[Any, ...]] = []
    edge_rows: List[Tuple[Any, ...]] = []
    unresolved_rows: List[Tuple[Any, ...]] = []

    # Per-file import alias table: file -> local_alias -> (imported_module, imported_name, resolved_file)
    file_aliases: Dict[str, Dict[str, Tuple[str, Optional[str], Optional[str]]]] = defaultdict(dict)
    seen_symbol_ids: Dict[str, int] = {}
    parse_errors = 0

    def _alloc_symbol_id(base_id: str) -> str:
        cnt = seen_symbol_ids.get(base_id, 0) + 1
        seen_symbol_ids[base_id] = cnt
        return base_id if cnt == 1 else f"{base_id}#{cnt}"

    # Pass 1: Parse ASTs, collect symbols and imports
    for rel_path in files_to_parse:
        abs_path = repo_root / rel_path
        subsys = file_to_subsys[rel_path]
        mod_name = file_to_module_name(rel_path)
        try:
            source = abs_path.read_text(encoding="utf-8-sig", errors="replace")
            tree = ast.parse(source, filename=rel_path)
            parsed_trees[rel_path] = tree
        except SyntaxError as exc:
            parse_errors += 1
            err_msg = f"SyntaxError line {exc.lineno}: {exc.msg}"
            conn.execute(
                "UPDATE files SET index_status = 'parse_error', extraction_method = 'python_ast', extraction_errors_json = ? WHERE path = ?",
                (json.dumps([err_msg]), rel_path),
            )
            continue

        line_total = source.count("\n") + 1
        mod_doc, mod_sum = summarize_docstring(ast.get_docstring(tree), f"[module] Python module `{mod_name}`")
        has_main_guard = any(
            isinstance(stmt, ast.If)
            and "__name__" in ast.unparse(stmt.test)
            and "__main__" in ast.unparse(stmt.test)
            for stmt in tree.body
        )
        mod_sym_id = _alloc_symbol_id(f"symbol:{mod_name}")
        symbol_rows.append((
            mod_sym_id,
            mod_name,
            mod_name.split(".")[-1],
            "module",
            rel_path,
            subsys,
            1,
            max(1, line_total),
            f"module {mod_name}",
            None,
            "[]",
            "[]",
            mod_doc,
            mod_sum,
            "",
            1,
            1 if (has_main_guard or rel_path in ("app/main.py", "worker/vps_worker.py", "qc_gpu_worker/daemon.py")) else 0,
            "cli_or_daemon_main" if has_main_guard else ("asgi_app_module" if rel_path in ("app/main.py", "worker/vps_worker.py", "qc_gpu_worker/daemon.py") else None),
            1,
            "[]",
            "[]",
            "unknown",
            None,
            "confirmed",
            "python_ast",
        ))

        file_sym_count = 1
        file_imp_count = 0

        # Identify imports inside `try ... except ImportError` blocks
        optional_import_nodes: Set[int] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Try):
                catches_imp = any(
                    h.type is None or any(k in ast.unparse(h.type) for k in ("ImportError", "ModuleNotFoundError", "Exception"))
                    for h in node.handlers
                )
                if catches_imp:
                    for sub in node.body:
                        for sub2 in ast.walk(sub):
                            if isinstance(sub2, (ast.Import, ast.ImportFrom)):
                                optional_import_nodes.add(id(sub2))

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                is_opt = 1 if id(node) in optional_import_nodes else 0
                for alias in node.names:
                    imp_mod = alias.name
                    as_name = alias.asname or imp_mod.split(".")[0]
                    res_file = module_to_file.get(imp_mod)
                    if not res_file and "." in imp_mod:
                        parts = imp_mod.split(".")
                        for i in range(len(parts) - 1, 0, -1):
                            cand = ".".join(parts[:i])
                            if cand in module_to_file:
                                res_file = module_to_file[cand]
                                break
                    top_pkg = imp_mod.split(".")[0]
                    cat = "first_party" if res_file else ("stdlib" if top_pkg in STDLIB_MODULES else "third_party")
                    import_rows.append((
                        rel_path, mod_name, imp_mod, None, alias.asname, res_file,
                        f"symbol:{file_to_module_name(res_file)}" if res_file else None,
                        getattr(node, "lineno", 1), 0, 0, is_opt, cat,
                    ))
                    file_imp_count += 1
                    file_aliases[rel_path][alias.asname or imp_mod] = (imp_mod, None, res_file)
                    if not alias.asname:
                        file_aliases[rel_path][top_pkg] = (top_pkg, None, module_to_file.get(top_pkg))
                    if res_file and res_file != rel_path:
                        edge_rows.append((
                            mod_sym_id, f"symbol:{file_to_module_name(res_file)}",
                            "symbol", "symbol", "IMPORTS", "confirmed", rel_path, getattr(node, "lineno", 1), imp_mod,
                        ))
            elif isinstance(node, ast.ImportFrom):
                is_opt = 1 if id(node) in optional_import_nodes else 0
                is_rel = 1 if (node.level or 0) > 0 else 0
                eff_mod = resolve_relative_module(rel_path, node.module, node.level) if is_rel else (node.module or "")
                for alias in node.names:
                    imp_name = alias.name
                    local_name = alias.asname or imp_name
                    sub_mod = f"{eff_mod}.{imp_name}" if eff_mod else imp_name
                    res_file = module_to_file.get(sub_mod) or module_to_file.get(eff_mod)
                    if not res_file and "." in eff_mod:
                        parts = eff_mod.split(".")
                        for i in range(len(parts) - 1, 0, -1):
                            cand = ".".join(parts[:i])
                            if cand in module_to_file:
                                res_file = module_to_file[cand]
                                break
                    top_pkg = eff_mod.split(".")[0] if eff_mod else imp_name.split(".")[0]
                    cat = "first_party" if res_file else ("stdlib" if top_pkg in STDLIB_MODULES else "third_party")
                    res_sym = None
                    if res_file:
                        res_mod = file_to_module_name(res_file)
                        res_sym = f"symbol:{res_mod}" if res_mod == sub_mod else f"symbol:{res_mod}:{imp_name}"
                    import_rows.append((
                        rel_path, mod_name, eff_mod, imp_name, alias.asname, res_file, res_sym,
                        getattr(node, "lineno", 1), is_rel, 0, is_opt, cat,
                    ))
                    file_imp_count += 1
                    file_aliases[rel_path][local_name] = (eff_mod, imp_name, res_file)
                    if res_file and res_file != rel_path:
                        edge_rows.append((
                            mod_sym_id, f"symbol:{file_to_module_name(res_file)}",
                            "symbol", "symbol", "IMPORTS", "confirmed", rel_path, getattr(node, "lineno", 1),
                            f"from {eff_mod} import {imp_name}",
                        ))

        def _collect_immediate_nested_defs(body_stmts: List[ast.stmt]) -> List[ast.stmt]:
            found: List[ast.stmt] = []
            for s in body_stmts:
                if isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    found.append(s)
                elif isinstance(s, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.With, ast.AsyncWith)):
                    found.extend(_collect_immediate_nested_defs(getattr(s, "body", [])))
                    found.extend(_collect_immediate_nested_defs(getattr(s, "orelse", [])))
                elif isinstance(s, ast.Try):
                    found.extend(_collect_immediate_nested_defs(s.body))
                    for h in s.handlers:
                        found.extend(_collect_immediate_nested_defs(h.body))
                    found.extend(_collect_immediate_nested_defs(s.orelse))
                    found.extend(_collect_immediate_nested_defs(s.finalbody))
            return found

        def _visit_scope(stmts: List[ast.stmt], parent_qname: str, parent_sym_id: str, in_class: bool = False) -> None:
            nonlocal file_sym_count
            for stmt in stmts:
                if isinstance(stmt, ast.ClassDef):
                    qname = f"{parent_qname}.{stmt.name}"
                    sym_id = _alloc_symbol_id(f"symbol:{mod_name}:{qname[len(mod_name)+1:]}")
                    decos = [ast.unparse(d) for d in stmt.decorator_list]
                    bases = [ast.unparse(b) for b in stmt.bases]
                    doc, summ = summarize_docstring(ast.get_docstring(stmt), f"[class] `{stmt.name}` ({', '.join(bases) or 'object'})")
                    symbol_rows.append((
                        sym_id, qname, stmt.name, "class", rel_path, subsys,
                        stmt.lineno, getattr(stmt, "end_lineno", stmt.lineno),
                        f"class {stmt.name}({', '.join(bases)})" if bases else f"class {stmt.name}",
                        parent_sym_id, json.dumps(decos), json.dumps(bases), doc, summ, "",
                        0 if stmt.name.startswith("_") else 1, 0, None,
                        compute_cyclomatic_complexity(stmt),
                        json.dumps(detect_side_effects(stmt)),
                        "[]", "unknown", None, "confirmed", "python_ast",
                    ))
                    file_sym_count += 1
                    _visit_scope(stmt.body, qname, sym_id, in_class=True)

                elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    is_async = isinstance(stmt, ast.AsyncFunctionDef)
                    decos = [ast.unparse(d) for d in stmt.decorator_list]
                    is_fixture = any("fixture" in d for d in decos)
                    if is_fixture:
                        kind = "fixture"
                    elif in_class:
                        kind = "async_method" if is_async else "method"
                    else:
                        kind = "async_function" if is_async else "function"
                    qname = f"{parent_qname}.{stmt.name}"
                    local_qual = qname[len(mod_name) + 1 :]
                    sym_id = _alloc_symbol_id(f"symbol:{mod_name}:{local_qual}")
                    sig = format_signature(stmt)
                    doc, summ = summarize_docstring(ast.get_docstring(stmt), f"[{kind}] `{sig}`")
                    ret_ann = ast.unparse(stmt.returns) if stmt.returns is not None else ""
                    regs = [
                        d for d in decos
                        if any(k in d for k in ("router.", "app.", "fixture", "asynccontextmanager", "contextmanager"))
                    ]
                    is_ep = 1 if (
                        any(k in d for k in ("router.", "app.get", "app.post", "app.put", "app.delete", "app.patch", "app.exception_handler"))
                        for d in decos
                    ) and regs else 0
                    ep_kind = None
                    if any(any(m in d for m in (".get(", ".post(", ".put(", ".delete(", ".patch(", ".api_route(")) for d in decos):
                        is_ep = 1
                        ep_kind = "http_route_handler"
                    elif stmt.name in ("main", "start_background", "lifespan"):
                        is_ep = 1
                        ep_kind = f"lifecycle_{stmt.name}"

                    symbol_rows.append((
                        sym_id, qname, stmt.name, kind, rel_path, subsys,
                        stmt.lineno, getattr(stmt, "end_lineno", stmt.lineno),
                        sig, parent_sym_id, json.dumps(decos), "[]", doc, summ, ret_ann,
                        0 if stmt.name.startswith("_") and not stmt.name.startswith("__") else 1,
                        is_ep, ep_kind,
                        compute_cyclomatic_complexity(stmt),
                        json.dumps(detect_side_effects(stmt)),
                        json.dumps(regs),
                        "unknown", None, "confirmed", "python_ast",
                    ))
                    file_sym_count += 1
                    # Index nested functions/classes (including inside if/try/with blocks)
                    nested_defs = _collect_immediate_nested_defs(stmt.body)
                    if nested_defs:
                        _visit_scope(nested_defs, f"{qname}.<locals>", sym_id, in_class=False)

                elif isinstance(stmt, (ast.Assign, ast.AnnAssign)) and not in_class and parent_qname == mod_name:
                    targets: List[str] = []
                    if isinstance(stmt, ast.Assign):
                        for t in stmt.targets:
                            if isinstance(t, ast.Name):
                                targets.append(t.id)
                    elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
                        targets.append(stmt.target.id)
                    for tname in targets:
                        if tname.isupper() or tname in ("app", "router", "settings", "MIGRATIONS", "_MIGRATIONS"):
                            kind = "constant" if tname.isupper() else "variable"
                            qname = f"{mod_name}.{tname}"
                            sym_id = _alloc_symbol_id(f"symbol:{mod_name}:{tname}")
                            val_preview = ""
                            val_node = stmt.value
                            if val_node is not None:
                                try:
                                    unp = ast.unparse(val_node)
                                    val_preview = unp if len(unp) <= 90 else unp[:87] + "..."
                                except Exception:
                                    pass
                            is_ep = 1 if tname in ("app", "router") else 0
                            symbol_rows.append((
                                sym_id, qname, tname, kind, rel_path, subsys,
                                stmt.lineno, getattr(stmt, "end_lineno", stmt.lineno),
                                f"{tname} = {val_preview}" if val_preview else tname,
                                parent_sym_id, "[]", "[]", "",
                                f"[{kind}] Module-level `{tname}` in `{mod_name}`",
                                "", 0 if tname.startswith("_") else 1,
                                is_ep, "framework_object" if is_ep else None,
                                1, "[]", "[]", "unknown", None, "confirmed", "python_ast",
                            ))
                            file_sym_count += 1

        _visit_scope(tree.body, mod_name, mod_sym_id, in_class=False)
        conn.execute(
            "UPDATE files SET symbols_count = ?, imports_count = ?, index_status = 'complete', extraction_method = 'python_ast', extraction_errors_json = '[]' WHERE path = ?",
            (file_sym_count, file_imp_count, rel_path),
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
        symbol_rows,
    )
    conn.executemany(
        """
        INSERT INTO imports (
            source_file, source_module, imported_module, imported_name, alias,
            resolved_file, resolved_symbol_id, line, is_relative, is_dynamic,
            is_optional_try, category
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        import_rows,
    )
    conn.commit()

    # Build global lookup tables across ALL symbols in DB (so incremental runs resolve against untouched files too!)
    qname_to_id: Dict[str, str] = {}
    file_name_to_id: Dict[Tuple[str, str], str] = {}
    scope_children: Dict[Tuple[Optional[str], str], str] = {}
    children_by_parent: Dict[str, Dict[str, str]] = defaultdict(dict)
    class_methods: Dict[str, Dict[str, str]] = defaultdict(dict)
    unique_name_to_ids: Dict[str, List[str]] = defaultdict(list)

    for r in conn.execute("SELECT id, qualified_name, name, kind, file, start_line, containing_symbol, bases_json FROM symbols WHERE extraction_method = 'python_ast'"):
        qname_to_id[r["qualified_name"]] = r["id"]
        if r["containing_symbol"]:
            scope_children[(r["containing_symbol"], r["name"])] = r["id"]
            children_by_parent[r["containing_symbol"]][r["name"]] = r["id"]
        # Prefer top-level module definitions in file_name_to_id so nested <locals> never shadow top-level functions globally
        if (r["file"], r["name"]) not in file_name_to_id or (r["containing_symbol"] and ":" not in r["containing_symbol"].split("symbol:", 1)[-1]):
            file_name_to_id[(r["file"], r["name"])] = r["id"]
        if r["kind"] not in ("module", "constant", "variable"):
            unique_name_to_ids[r["name"]].append(r["id"])
        if r["kind"] in ("method", "async_method") and r["containing_symbol"]:
            class_methods[r["containing_symbol"]][r["name"]] = r["id"]

    # Package hierarchy edges (`pkg.submod` imports enclosing `pkg/__init__.py`) + Class -> Class.__init__ constructor edges
    for rel_path in parsed_trees:
        mod_name = file_to_module_name(rel_path)
        mod_id = qname_to_id.get(mod_name)
        if mod_id and "." in mod_name:
            parent_pkg = mod_name.rsplit(".", 1)[0]
            parent_pkg_id = qname_to_id.get(parent_pkg)
            if parent_pkg_id and parent_pkg_id != mod_id:
                edge_rows.append((mod_id, parent_pkg_id, "symbol", "symbol", "IMPORTS", "confirmed", rel_path, 1, f"package:{parent_pkg}"))

    for r in conn.execute("SELECT id, file, start_line, bases_json FROM symbols WHERE kind = 'class'"):
        if target_paths is not None and r["file"] not in files_to_parse:
            continue
        init_id = class_methods.get(r["id"], {}).get("__init__")
        if init_id:
            edge_rows.append((r["id"], init_id, "symbol", "symbol", "CALLS", "confirmed", r["file"], r["start_line"], "__init__"))
        bases = json.loads(r["bases_json"] or "[]")
        aliases = file_aliases.get(r["file"], {})
        for b in bases:
            b_clean = b.split("[", 1)[0].strip()
            target_id = file_name_to_id.get((r["file"], b_clean))
            if not target_id and b_clean in aliases:
                imp_mod, imp_name, res_f = aliases[b_clean]
                if res_f and imp_name:
                    target_id = file_name_to_id.get((res_f, imp_name))
            if target_id:
                edge_rows.append((r["id"], target_id, "symbol", "symbol", "INHERITS", "confirmed", r["file"], r["start_line"], b))

    def _iter_shallow_scope_nodes(stmt_node: ast.AST):
        """Yield AST nodes belonging to the current scope without descending into nested def/class bodies."""
        stack = [stmt_node]
        while stack:
            cur = stack.pop()
            yield cur
            for child in reversed(list(ast.iter_child_nodes(cur))):
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    continue
                stack.append(child)

    def _collect_nested_scope_stmts(body_stmts: List[ast.stmt]) -> List[ast.stmt]:
        found: List[ast.stmt] = []
        for s in body_stmts:
            if isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                found.append(s)
            elif isinstance(s, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.With, ast.AsyncWith)):
                found.extend(_collect_nested_scope_stmts(getattr(s, "body", [])))
                found.extend(_collect_nested_scope_stmts(getattr(s, "orelse", [])))
            elif isinstance(s, ast.Try):
                found.extend(_collect_nested_scope_stmts(s.body))
                for h in s.handlers:
                    found.extend(_collect_nested_scope_stmts(h.body))
                found.extend(_collect_nested_scope_stmts(s.orelse))
                found.extend(_collect_nested_scope_stmts(s.finalbody))
        return found

    # Pass 2: Resolve function/method CALLS (including lexical <locals> closures) and capture dynamic unresolved references
    for rel_path, tree in parsed_trees.items():
        mod_name = file_to_module_name(rel_path)
        aliases = file_aliases.get(rel_path, {})
        mod_sym_id = qname_to_id.get(mod_name, f"symbol:{mod_name}")

        def _resolve_callee(
            expr: ast.AST,
            enclosing_class_id: Optional[str],
            lexical_env: Dict[str, str],
        ) -> Tuple[Optional[str], str]:
            if isinstance(expr, ast.Name):
                nm = expr.id
                # 0. Enclosing lexical `<locals>` closure / nested class
                if nm in lexical_env:
                    return lexical_env[nm], "confirmed"
                # 1. Intra-file definition
                if (rel_path, nm) in file_name_to_id:
                    return file_name_to_id[(rel_path, nm)], "confirmed"
                # 2. Imported symbol
                if nm in aliases:
                    imp_mod, imp_name, res_f = aliases[nm]
                    if res_f and imp_name and (res_f, imp_name) in file_name_to_id:
                        return file_name_to_id[(res_f, imp_name)], "confirmed"
                    if res_f:
                        rmod = file_to_module_name(res_f)
                        if rmod in qname_to_id:
                            return qname_to_id[rmod], "high"
                return None, ""
            if isinstance(expr, ast.Attribute):
                attr = expr.attr
                if isinstance(expr.value, ast.Name):
                    base = expr.value.id
                    if base in ("self", "cls") and enclosing_class_id and attr in class_methods.get(enclosing_class_id, {}):
                        return class_methods[enclosing_class_id][attr], "confirmed"
                    if base in aliases:
                        imp_mod, imp_name, res_f = aliases[base]
                        if res_f and (res_f, attr) in file_name_to_id:
                            return file_name_to_id[(res_f, attr)], "confirmed"
                        if res_f and imp_name and (res_f, imp_name) in file_name_to_id:
                            cls_id = file_name_to_id[(res_f, imp_name)]
                            if attr in class_methods.get(cls_id, {}):
                                return class_methods[cls_id][attr], "confirmed"
                    if (rel_path, base) in file_name_to_id:
                        cls_id = file_name_to_id[(rel_path, base)]
                        if attr in class_methods.get(cls_id, {}):
                            return class_methods[cls_id][attr], "confirmed"
                cands = unique_name_to_ids.get(attr, [])
                if len(cands) == 1 and attr not in ("get", "set", "items", "keys", "values", "close", "clear", "read", "write", "run", "start", "stop"):
                    return cands[0], "inferred"
            return None, ""

        def _walk_calls(
            body_nodes: List[ast.stmt],
            caller_id: str,
            class_id: Optional[str],
            lexical_env: Optional[Dict[str, str]] = None,
        ) -> None:
            active_lex: Dict[str, str] = dict(lexical_env or {})
            # Bind any `<locals>` nested functions/classes owned directly by caller_id (not class methods)
            if caller_id != mod_sym_id and caller_id != class_id:
                for child_name, child_id in children_by_parent.get(caller_id, {}).items():
                    active_lex[child_name] = child_id

            seen_edges: Set[Tuple[str, int]] = set()

            # Recurse into all nested classes and functions defined inside this scope (including inside if/try/with blocks)
            for nested in _collect_nested_scope_stmts(body_nodes):
                if isinstance(nested, ast.ClassDef):
                    cid = scope_children.get((caller_id, nested.name)) or file_name_to_id.get((rel_path, nested.name))
                    _walk_calls(nested.body, cid or caller_id, cid, active_lex)
                elif isinstance(nested, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    for dec in nested.decorator_list:
                        dec_fn = dec.func if isinstance(dec, ast.Call) else dec
                        tid, conf = _resolve_callee(dec_fn, class_id, active_lex)
                        if tid and tid != caller_id:
                            edge_rows.append((caller_id, tid, "symbol", "symbol", "CALLS", conf, rel_path, getattr(dec, "lineno", nested.lineno), "decorator"))
                    if class_id and caller_id == class_id:
                        fn_id = class_methods.get(class_id, {}).get(nested.name) or scope_children.get((caller_id, nested.name)) or caller_id
                        _walk_calls(nested.body, fn_id, class_id, active_lex)
                    else:
                        fn_id = scope_children.get((caller_id, nested.name)) or file_name_to_id.get((rel_path, nested.name), caller_id)
                        _walk_calls(nested.body, fn_id, class_id, active_lex)

            # Walk non-def statements and expressions belonging to caller_id's own lexical scope
            for stmt in body_nodes:
                if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    continue
                for sub in _iter_shallow_scope_nodes(stmt):
                    if isinstance(sub, ast.Call):
                        ln = getattr(sub, "lineno", 1)
                        fn_str = ""
                        try:
                            fn_str = ast.unparse(sub.func)
                        except Exception:
                            pass
                        if fn_str in ("importlib.import_module", "__import__"):
                            arg0 = ast.unparse(sub.args[0]) if sub.args else ""
                            unresolved_rows.append((
                                rel_path, caller_id, ln, ast.unparse(sub)[:180],
                                "dynamic_import", f"Dynamic module import via `{fn_str}`", json.dumps([arg0] if arg0 else []),
                            ))
                            continue
                        if fn_str == "getattr" and len(sub.args) >= 2 and not isinstance(sub.args[1], ast.Constant):
                            unresolved_rows.append((
                                rel_path, caller_id, ln, ast.unparse(sub)[:180],
                                "getattr_reflection", "Dynamic attribute lookup with non-literal attribute name", "[]",
                            ))

                        tid, conf = _resolve_callee(sub.func, class_id, active_lex)
                        if tid and (tid, ln) not in seen_edges:
                            seen_edges.add((tid, ln))
                            edge_rows.append((caller_id, tid, "symbol", "symbol", "CALLS", conf, rel_path, ln, fn_str[:120]))

                        if fn_str.endswith(("Thread", "Process")):
                            for kw in sub.keywords:
                                if kw.arg == "target" and kw.value is not None:
                                    cb_id, cb_conf = _resolve_callee(kw.value, class_id, active_lex)
                                    if cb_id:
                                        edge_rows.append((caller_id, cb_id, "symbol", "symbol", "SPAWNS_BACKGROUND", cb_conf, rel_path, ln, f"{fn_str}(target=...)"))
                                    else:
                                        unresolved_rows.append((rel_path, caller_id, ln, ast.unparse(sub)[:180], "callback_dispatch", "Thread/Process target could not be resolved statically", "[]"))
                        elif fn_str.endswith(("to_thread", "run_in_threadpool")) and sub.args:
                            cb_id, cb_conf = _resolve_callee(sub.args[0], class_id, active_lex)
                            if cb_id:
                                edge_rows.append((caller_id, cb_id, "symbol", "symbol", "SPAWNS_BACKGROUND", cb_conf, rel_path, ln, fn_str[:80]))

                    elif isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Load) and sub.id in active_lex:
                        # Local `<locals>` closure passed as callback argument, assigned to hook attribute, or returned by factory
                        ln = getattr(sub, "lineno", 1)
                        tid = active_lex[sub.id]
                        if tid != caller_id and (tid, ln) not in seen_edges:
                            seen_edges.add((tid, ln))
                            edge_rows.append((caller_id, tid, "symbol", "symbol", "CALLS", "confirmed", rel_path, ln, f"closure_ref:{sub.id}"))

        _walk_calls(tree.body, mod_sym_id, None, {})

    conn.executemany(
        """
        INSERT INTO edges (
            source, target, source_kind, target_kind, relationship,
            confidence, evidence_file, evidence_line, detail
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        edge_rows,
    )
    conn.executemany(
        """
        INSERT INTO unresolved_references (
            source_file, source_symbol_id, line, expression, ref_kind, reason, candidate_targets_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        unresolved_rows,
    )
    conn.commit()

    return {
        "python_files_parsed": len(parsed_trees),
        "python_parse_errors": parse_errors,
        "symbols_extracted": len(symbol_rows),
        "imports_extracted": len(import_rows),
        "ast_edges_extracted": len(edge_rows),
        "unresolved_dynamic_refs": len(unresolved_rows),
    }
