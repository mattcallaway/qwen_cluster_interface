"""Batch 4C — Test & Verification Atlas Extractor (AST + JUnit Results + Coverage Import)."""
from __future__ import annotations

import ast
import json
import re
import sqlite3
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from tools.codebase_intelligence.extractors.python_ast import file_to_module_name

COVERAGE_LINE_RE = re.compile(r"^(?P<path>(?:app|vps_agent|qc_gpu_worker|worker)[\\/]\S+\.py)\s+\d+\s+\d+\s+(?P<pct>\d+)%")
URL_LITERAL_RE = re.compile(r"^/(?:api/v1|auth|projects|work|watches|studio|files|deliverables|research|observatory|machines|inference|chat|knowledge|tasks|infrastructure|settings|health)(?:/[^\s\"'?]*)?$")


def _load_latest_junit(repo_root: Path) -> Tuple[Dict[Tuple[str, Optional[str], str], Tuple[str, str]], Optional[str]]:
    """Load test pass/fail/skip outcomes from the most recent audit JUnit XML report."""
    audit_raw = repo_root / "docs" / "code-audit" / "2026-12-08-0229-main-local" / "raw"
    candidates = [
        (audit_raw / "junit_after_batch1.xml", "72bd6c6"),
        (audit_raw / "junit.xml", "05ad988"),
    ]
    results: Dict[Tuple[str, Optional[str], str], Tuple[str, str]] = {}
    used_commit: Optional[str] = None
    for xml_path, commit_ref in candidates:
        if not xml_path.is_file():
            continue
        used_commit = commit_ref
        tree = ET.parse(xml_path)
        for tc in tree.findall(".//testcase"):
            cn = tc.attrib.get("classname", "")
            raw_name = tc.attrib.get("name", "")
            base_name = raw_name.split("[", 1)[0]
            # classname is e.g. `tests.test_milestone3` or `tests.test_foo.TestBar`
            parts = cn.split(".")
            cls_name: Optional[str] = None
            if parts and parts[-1][:1].isupper():
                cls_name = parts[-1]
                mod_path = "/".join(parts[:-1]) + ".py"
            else:
                mod_path = "/".join(parts) + ".py" if cn else ""

            fail_el = tc.find("failure")
            err_el = tc.find("error")
            skip_el = tc.find("skipped")
            if fail_el is not None:
                status = "failed"
                msg = (fail_el.attrib.get("message") or (fail_el.text or ""))[:240]
            elif err_el is not None:
                status = "error"
                msg = (err_el.attrib.get("message") or (err_el.text or ""))[:240]
            elif skip_el is not None:
                status = "skipped"
                msg = (skip_el.attrib.get("message") or "")[:180]
            else:
                status = "passed"
                msg = ""

            key = (mod_path, cls_name, base_name)
            # If parametrized cases mix pass & fail, fail wins so defects are never hidden
            prev = results.get(key)
            if prev is None or (prev[0] == "passed" and status in ("failed", "error")):
                results[key] = (status, msg)
        break
    return results, used_commit


def _load_coverage_report(repo_root: Path) -> Dict[str, float]:
    cov_file = repo_root / "docs" / "code-audit" / "2026-12-08-0229-main-local" / "raw" / "coverage_report.txt"
    cov_map: Dict[str, float] = {}
    if not cov_file.is_file():
        return cov_map
    for ln in cov_file.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        m = COVERAGE_LINE_RE.match(ln.strip())
        if m:
            p = m.group("path").replace("\\", "/")
            cov_map[p] = float(m.group("pct"))
    return cov_map


def run_tests_extraction(conn: sqlite3.Connection, repo_root: Path) -> Dict[str, int]:
    conn.execute("DELETE FROM tests_catalog")
    conn.execute("DELETE FROM edges WHERE relationship IN ('TESTS_SYMBOL', 'TESTS_ROUTE')")

    # Import existing measured statement coverage into `files.coverage_pct`
    cov_map = _load_coverage_report(repo_root)
    for rel_p, pct in cov_map.items():
        conn.execute("UPDATE files SET coverage_pct = ? WHERE path = ?", (pct, rel_p))

    junit_results, verified_commit = _load_latest_junit(repo_root)

    # Known fixtures
    known_fixtures: Set[str] = {
        r["name"]
        for r in conn.execute("SELECT name FROM symbols WHERE kind = 'fixture'")
    } | {"tmp_path", "tmp_path_factory", "monkeypatch", "capsys", "caplog", "request", "pytestconfig"}

    # Outgoing CALLS from each test symbol to production symbols
    prod_callees_by_sym: Dict[str, Set[str]] = defaultdict(set)
    for r in conn.execute(
        """
        SELECT e.source, e.target, s.file
        FROM edges e
        JOIN symbols s ON s.id = e.target
        WHERE e.relationship IN ('CALLS', 'SPAWNS_BACKGROUND')
        """
    ):
        if not r["file"].startswith("tests/"):
            prod_callees_by_sym[r["source"]].add(r["target"])

    # Valid symbol IDs in DB (so re-exported imports fall back cleanly to the module symbol without dangling IDs)
    existing_symbol_ids: Set[str] = {r["id"] for r in conn.execute("SELECT id FROM symbols")}

    # Also module-level imports per test file for inferred file-level targets when a test uses TestClient
    file_prod_imports: Dict[str, Set[str]] = defaultdict(set)
    for r in conn.execute("SELECT source_file, resolved_symbol_id, resolved_file FROM imports WHERE source_file LIKE 'tests/%'"):
        if r["resolved_file"] and not r["resolved_file"].startswith("tests/"):
            cand = r["resolved_symbol_id"]
            if cand and cand in existing_symbol_ids:
                file_prod_imports[r["source_file"]].add(cand)
            else:
                mod_cand = f"symbol:{file_to_module_name(r['resolved_file'])}"
                if mod_cand in existing_symbol_ids:
                    file_prod_imports[r["source_file"]].add(mod_cand)

    # Compiled route matchers for associating HTTP calls in tests to routes
    route_patterns: List[Tuple[str, str, str, re.Pattern[str]]] = []
    for rt in conn.execute("SELECT id, method, path FROM routes"):
        esc = re.escape(rt["path"])
        pat = re.sub(r"\\\{[^}]+\\\}", r"[^/\"'?]+", esc)
        route_patterns.append((rt["id"], rt["method"], rt["path"], re.compile("^" + pat + "$")))

    test_files = [
        r["path"]
        for r in conn.execute(
            "SELECT path FROM files WHERE is_first_party_active = 1 AND language = 'python' AND path LIKE 'tests/%' ORDER BY path"
        )
    ]

    test_rows: List[Tuple[Any, ...]] = []
    edge_rows: List[Tuple[Any, ...]] = []
    route_to_tests: Dict[str, Set[str]] = defaultdict(set)

    for rel_f in test_files:
        try:
            source = (repo_root / rel_f).read_text(encoding="utf-8-sig", errors="replace")
            tree = ast.parse(source, filename=rel_f)
        except SyntaxError:
            continue

        mod_name = file_to_module_name(rel_f)
        # File-level execution requirements & markers
        file_markers: Set[str] = set()
        file_reqs: Set[str] = set()
        if "importorskip('torch')" in source or 'importorskip("torch")' in source or "import torch" in source:
            file_reqs.add("optional_ml_torch")
        if "127.0.0.1:8091" in source or "qc_gpu_worker" in source and "live" in rel_f.lower():
            file_reqs.add("local_gpu_daemon")
        if "qwen-laptop" in source or "paramiko" in source:
            file_reqs.add("ssh_or_sandbox")

        for stmt in tree.body:
            if isinstance(stmt, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "pytestmark" for t in stmt.targets):
                file_markers.add(ast.unparse(stmt.value))

        def _process_test_fn(fn: ast.FunctionDef | ast.AsyncFunctionDef, cls_name: Optional[str], cls_decos: List[str]) -> None:
            if not fn.name.startswith("test_"):
                return
            qual = f"{cls_name}.{fn.name}" if cls_name else fn.name
            tid = f"test:{rel_f}::{qual}"
            sym_id = f"symbol:{mod_name}:{qual}"

            # Fixtures from function args
            arg_names = [a.arg for a in fn.args.args if a.arg not in ("self", "cls")]
            fixtures = [a for a in arg_names if a in known_fixtures or not a.startswith("_")]

            # Markers from decorators
            markers = list(file_markers)
            for d in cls_decos + [ast.unparse(x) for x in fn.decorator_list]:
                if "mark." in d:
                    markers.append(d)

            # Mocked dependencies
            mocks: Set[str] = set()
            http_calls: List[Tuple[str, str]] = []
            for sub in ast.walk(fn):
                if isinstance(sub, ast.Call):
                    fn_u = ""
                    try:
                        fn_u = ast.unparse(sub.func)
                    except Exception:
                        pass
                    if any(k in fn_u for k in ("monkeypatch.setattr", "monkeypatch.setenv", "mock.patch", "patch(")):
                        arg0 = ast.unparse(sub.args[0]) if sub.args else fn_u
                        mocks.add(arg0.strip("\"'")[:100])
                    # Detect client.get("/path"), client.post("/path"), etc.
                    if isinstance(sub.func, ast.Attribute) and sub.func.attr.lower() in ("get", "post", "put", "delete", "patch"):
                        verb = sub.func.attr.upper()
                        if sub.args:
                            a0 = sub.args[0]
                            url_cand = ""
                            if isinstance(a0, ast.Constant) and isinstance(a0.value, str):
                                url_cand = a0.value
                            elif isinstance(a0, ast.JoinedStr):
                                url_cand = "".join(
                                    v.value if isinstance(v, ast.Constant) and isinstance(v.value, str) else "param_val"
                                    for v in a0.values
                                )
                            url_cand = url_cand.split("?", 1)[0]
                            if url_cand.startswith("/"):
                                http_calls.append((verb, url_cand))

            # Match HTTP calls to routes
            matched_routes: Set[str] = set()
            for verb, u in http_calls:
                for rid, rverb, rpath, rx in route_patterns:
                    if rverb == verb and (rpath == u or rx.match(u)):
                        matched_routes.add(rid)
                        route_to_tests[rid].add(tid)
                        break

            direct_targets = sorted(prod_callees_by_sym.get(sym_id, set()))
            conf = "confirmed" if (direct_targets or matched_routes) else "inferred"
            if not direct_targets and not matched_routes:
                direct_targets = sorted(file_prod_imports.get(rel_f, set()))[:12]

            for tgt_sym in direct_targets:
                edge_rows.append((tid, tgt_sym, "test", "symbol", "TESTS_SYMBOL", conf, rel_f, fn.lineno, fn.name))
            for rid in sorted(matched_routes):
                edge_rows.append((tid, rid, "test", "route", "TESTS_ROUTE", "confirmed", rel_f, fn.lineno, fn.name))

            reqs = set(file_reqs)
            body_low = ast.unparse(fn).lower()
            if "live" in fn.name.lower() or "gtx_1650" in fn.name.lower():
                reqs.add("live_runtime")

            j_res = junit_results.get((rel_f, cls_name, fn.name))
            last_res = j_res[0] if j_res else "unverified_static"
            fail_msg = j_res[1] if j_res else ""

            test_rows.append((
                tid,
                rel_f,
                fn.name,
                cls_name,
                fn.lineno,
                getattr(fn, "end_lineno", fn.lineno),
                1 if isinstance(fn, ast.AsyncFunctionDef) else 0,
                json.dumps(fixtures),
                json.dumps(sorted(set(markers))),
                json.dumps(direct_targets),
                json.dumps(sorted(matched_routes)),
                "[]",
                json.dumps(sorted(mocks)),
                json.dumps(sorted(reqs)),
                last_res,
                fail_msg,
                verified_commit if j_res else None,
                conf,
            ))

        for stmt in tree.body:
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                _process_test_fn(stmt, None, [])
            elif isinstance(stmt, ast.ClassDef) and stmt.name.startswith("Test"):
                cdecos = [ast.unparse(d) for d in stmt.decorator_list]
                for mstmt in stmt.body:
                    if isinstance(mstmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        _process_test_fn(mstmt, stmt.name, cdecos)

    conn.executemany(
        """
        INSERT INTO tests_catalog (
            id, file, name, class_name, start_line, end_line, is_async,
            fixtures_json, markers_json, target_symbols_json, target_routes_json,
            target_features_json, mocked_dependencies_json, execution_requirements_json,
            last_result, last_failure_message, verified_commit, confidence
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        test_rows,
    )
    conn.executemany(
        """
        INSERT INTO edges (
            source, target, source_kind, target_kind, relationship,
            confidence, evidence_file, evidence_line, detail
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        edge_rows,
    )
    for rid, tids in route_to_tests.items():
        conn.execute("UPDATE routes SET tests_json = ? WHERE id = ?", (json.dumps(sorted(tids)), rid))

    conn.commit()
    by_res: Dict[str, int] = defaultdict(int)
    for r in test_rows:
        by_res[r[14]] += 1
    return {
        "test_files_indexed": len(test_files),
        "test_cases_indexed": len(test_rows),
        "tests_passed_last_run": by_res["passed"],
        "tests_failed_last_run": by_res["failed"] + by_res["error"],
        "tests_skipped_last_run": by_res["skipped"],
        "routes_with_direct_tests": len(route_to_tests),
        "files_with_coverage_pct": len(cov_map),
    }
