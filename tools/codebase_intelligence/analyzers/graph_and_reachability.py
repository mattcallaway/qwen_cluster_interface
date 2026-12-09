"""Batch 7A — Execution Graph Reachability, Reverse Dependencies & Change-Impact Analyzer."""
from __future__ import annotations

import json
import sqlite3
from collections import defaultdict, deque
from typing import Dict, List, Optional, Set, Tuple


def run_reachability_analysis(conn: sqlite3.Connection) -> Dict[str, int]:
    """Compute conservative multi-root reachability from production entrypoints and test entrypoints."""
    symbols = conn.execute(
        "SELECT id, qualified_name, name, kind, file, containing_symbol, is_entrypoint, entrypoint_kind FROM symbols"
    ).fetchall()

    sym_by_id: Dict[str, sqlite3.Row] = {r["id"]: r for r in symbols}
    syms_in_file: Dict[str, List[str]] = defaultdict(list)
    mod_sym_by_file: Dict[str, str] = {}
    children_of_sym: Dict[str, List[str]] = defaultdict(list)

    for r in symbols:
        syms_in_file[r["file"]].append(r["id"])
        if r["kind"] == "module":
            mod_sym_by_file[r["file"]] = r["id"]
        if r["containing_symbol"]:
            children_of_sym[r["containing_symbol"]].append(r["id"])

    # Directed adjacency across CALLS, IMPORTS, INHERITS, SPAWNS_BACKGROUND
    adj: Dict[str, Set[str]] = defaultdict(set)
    rev_adj: Dict[str, Set[str]] = defaultdict(set)
    for e in conn.execute(
        "SELECT source, target, relationship FROM edges WHERE relationship IN ('CALLS', 'IMPORTS', 'INHERITS', 'SPAWNS_BACKGROUND')"
    ):
        s, t = e["source"], e["target"]
        if s in sym_by_id and t in sym_by_id:
            adj[s].add(t)
            rev_adj[t].add(s)

    # Importing a module reaches its top-level symbols, and reaching a symbol reaches its enclosing module
    for r in symbols:
        f_mod = mod_sym_by_file.get(r["file"])
        if f_mod and f_mod != r["id"]:
            adj[r["id"]].add(f_mod)

    # Also file-level imports table ensures module->module edges even for `from pkg import mod`
    for imp in conn.execute("SELECT DISTINCT source_file, resolved_file, resolved_symbol_id FROM imports WHERE resolved_file IS NOT NULL"):
        s_mod = mod_sym_by_file.get(imp["source_file"])
        t_mod = mod_sym_by_file.get(imp["resolved_file"])
        if s_mod and t_mod:
            adj[s_mod].add(t_mod)
        if s_mod and imp["resolved_symbol_id"] and imp["resolved_symbol_id"] in sym_by_id:
            adj[s_mod].add(imp["resolved_symbol_id"])

    # 1. Identify Production Execution Roots
    prod_roots: Dict[str, str] = {}
    root_files = (
        "app/main.py",
        "qc_gpu_worker/__main__.py",
        "qc_gpu_worker/daemon.py",
        "vps_agent/__main__.py",
        "vps_agent/agent.py",
        "worker/vps_worker.py",
    )
    for rf in root_files:
        if rf in mod_sym_by_file:
            prod_roots[mod_sym_by_file[rf]] = f"entrypoint:{rf}"

    for rt in conn.execute("SELECT id, handler_symbol_id FROM routes"):
        h = rt["handler_symbol_id"]
        if h and h in sym_by_id:
            prod_roots.setdefault(h, rt["id"])

    for r in symbols:
        f = r["file"]
        if f.startswith(("tests/", "tools/codebase_intelligence/", "docs/")):
            continue
        if r["is_entrypoint"] == 1:
            prod_roots.setdefault(r["id"], f"entrypoint:{r['qualified_name']}")
        elif f.startswith("scripts/") and r["kind"] == "module":
            prod_roots.setdefault(r["id"], f"cli_script:{f}")

    # CIS tooling roots (developer CLI entrypoints)
    for cis_ep in (
        "tools/codebase_intelligence/build_index.py",
        "tools/codebase_intelligence/update_index.py",
        "tools/codebase_intelligence/query_index.py",
        "tools/codebase_intelligence/validate_index.py",
        "tools/codebase_intelligence/export_docs.py",
    ):
        if cis_ep in mod_sym_by_file:
            prod_roots.setdefault(mod_sym_by_file[cis_ep], f"cis_cli:{cis_ep}")

    # UI JS functions wired via onclick in templates or IIFE initialization in template-loaded JS bundles
    onclick_handlers = {
        r["js_handler"]
        for r in conn.execute("SELECT js_handler FROM ui_interactions WHERE js_handler != '' AND element_kind != 'script_include'")
    }
    for r in symbols:
        if r["kind"] == "js_function" and (
            r["is_entrypoint"] == 1
            or r["name"] in onclick_handlers
            or r["file"].startswith("app/templates/")
        ):
            prod_roots.setdefault(r["id"], f"ui_template:{r['file']}")

    # BFS from production roots
    prod_reached: Dict[str, str] = {}
    q: deque[Tuple[str, str]] = deque()
    for sid, rlabel in prod_roots.items():
        prod_reached[sid] = rlabel
        q.append((sid, rlabel))

    while q:
        cur, rlabel = q.popleft()
        for nxt in adj.get(cur, ()):
            if nxt not in prod_reached:
                prod_reached[nxt] = rlabel
                q.append((nxt, rlabel))

    # Reachable modules
    reachable_files: Set[str] = {sym_by_id[sid]["file"] for sid in prod_reached if sid in sym_by_id}

    # 2. BFS from Test Execution Roots (kept strictly separate from production reachability!)
    test_roots: Dict[str, str] = {}
    for r in symbols:
        if r["file"].startswith(("tests/", "tools/codebase_intelligence/tests/")):
            test_roots[r["id"]] = f"test:{r['file']}"

    test_reached: Dict[str, str] = dict(test_roots)
    tq: deque[Tuple[str, str]] = deque(test_roots.items())
    while tq:
        cur, rlabel = tq.popleft()
        for nxt in adj.get(cur, ()):
            if nxt not in test_reached:
                test_reached[nxt] = rlabel
                tq.append((nxt, rlabel))

    # Files with dynamic/unresolved dispatch references
    dynamic_files: Set[str] = {
        r["source_file"] for r in conn.execute("SELECT DISTINCT source_file FROM unresolved_references")
    }

    updates: List[Tuple[str, Optional[str], str]] = []
    counts: Dict[str, int] = defaultdict(int)

    for r in symbols:
        sid = r["id"]
        fp = r["file"]
        if fp.startswith(("tests/", "tools/codebase_intelligence/tests/")):
            status = "test_only"
            root = f"test_suite:{fp}"
        elif sid in prod_reached:
            status = "reachable"
            root = prod_reached[sid]
        elif r["containing_symbol"] and r["containing_symbol"] in prod_reached:
            status = "indirectly_reachable"
            root = prod_reached[r["containing_symbol"]]
        elif fp in reachable_files and r["kind"] in ("method", "async_method", "constant", "variable", "class"):
            status = "indirectly_reachable"
            mod_id = mod_sym_by_file.get(fp, "")
            root = prod_reached.get(mod_id, f"module:{fp}")
        elif "<locals>" in r["qualified_name"] and fp in reachable_files and any(
            sym_by_id[c]["file"] in reachable_files for c in rev_adj.get(sid, ()) if c != sid
        ):
            status = "indirectly_reachable"
            mod_id = mod_sym_by_file.get(fp, "")
            root = prod_reached.get(mod_id, f"module:{fp}")
        elif sid in test_reached:
            status = "test_only"
            root = test_reached[sid]
        elif fp in dynamic_files or fp.startswith("app/services/research/providers/"):
            status = "dynamically_reachable_or_unresolved"
            root = "dynamic_dispatch_or_provider"
        elif fp.startswith("docs/"):
            status = "test_only"
            root = "audit_analysis_script"
        else:
            status = "potentially_orphaned"
            root = None

        counts[status] += 1
        updates.append((status, root, sid))

    conn.executemany("UPDATE symbols SET reachability = ?, reachability_root = ? WHERE id = ?", updates)
    conn.commit()
    return dict(counts)
