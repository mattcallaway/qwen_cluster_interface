"""Batch 4B — Configuration, Environment Variable, CLI Argument & Deployment Setting Extractor."""
from __future__ import annotations

import ast
import json
import re
import sqlite3
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from tools.codebase_intelligence.extractors.python_ast import file_to_module_name

SENSITIVE_KEY_TOKENS = ("SECRET", "PASSWORD", "TOKEN", "API_KEY", "PRIVATE_KEY", "AUTH_KEY", "CREDENTIAL")
ENV_TEMPLATE_LINE_RE = re.compile(r"^\s*(?:Environment=)?(?P<k>QC_[A-Z0-9_]+|[A-Z][A-Z0-9_]{2,})\s*=\s*(?P<v>.*)$")
XML_ENV_RE = re.compile(r'<env\s+name="(?P<k>[^"]+)"\s+value="(?P<v>[^"]*)"', re.IGNORECASE)


def _is_sensitive_key(name: str) -> bool:
    up = name.upper()
    return any(tok in up for tok in SENSITIVE_KEY_TOKENS)


def _sanitize_default(name: str, raw_val: Optional[str]) -> Optional[str]:
    if raw_val is None:
        return None
    if _is_sensitive_key(name):
        return "<REDACTED_SENSITIVE_DEFAULT>"
    cleaned = str(raw_val).strip().strip("\"'")
    return cleaned[:140]


BEHAVIOR_NOTES: Dict[str, str] = {
    "QC_ORCHESTRATOR_ENABLED": "Feature gate: controls whether the Project Orchestrator background engine loop starts during FastAPI lifespan (`app/main.py:49`).",
    "QC_ENV": "Deployment mode (`development` vs `production`): enables fail-closed startup secret/password length enforcement and forbids `uvicorn --reload`.",
    "QC_DATA_DIR": "Redirects all SQLite (`qwen_collective.db`), CAS artifacts, Markdown knowledge vault, evidence, and workspaces to a custom directory.",
    "QC_SECRET_KEY": "HMAC-SHA256 signing key for `qc_session` cookies and deterministic CSRF tokens (>=32 chars required in production).",
    "QC_ADMIN_PASSWORD": "Bootstraps/rotates default `admin` PBKDF2 password hash on startup and authorizes `Bearer <admin_password>` API calls.",
    "QC_SESSION_EXPIRE_HOURS": "Controls `verify_session_token` server-side token max-age (default 72h).",
    "QC_ALLOWED_WORKSPACE_ROOTS": "Restricts host filesystem directories eligible for Software Studio & workspace coding leases.",
    "QC_KNOWN_HOSTS_PATH": "Custom `known_hosts` file path used by SSH hardware probes (`app/services/hardware_probe.py`).",
    "QC_ALLOW_PUBLIC_BIND": "Safety override required before `vps_worker` binds `0.0.0.0` / `::`.",
    "QC_DEV_RELOAD": "Development-only toggle enabling `uvicorn` auto-reload when `QC_ENV=development`.",
    "QC_GIT_REVISION": "Overrides runtime Git SHA reported by `/health` and `/api/v1/health`.",
}


def run_config_extraction(conn: sqlite3.Connection, repo_root: Path) -> Dict[str, int]:
    conn.execute("DELETE FROM configurations")
    conn.execute("DELETE FROM edges WHERE relationship = 'READS_CONFIG'")

    configs: Dict[str, Dict[str, Any]] = {}
    edge_rows: List[Tuple[Any, ...]] = []

    def _ensure_cfg(
        source_kind: str,
        name: str,
        rel_file: str,
        line: int,
        value_type: str = "string",
        default_val: Optional[str] = None,
        req_status: str = "optional",
        val_note: str = "",
    ) -> str:
        cid = f"config:{source_kind}:{name}"
        sens = _is_sensitive_key(name)
        safe_def = _sanitize_default(name, default_val)
        if cid not in configs:
            configs[cid] = {
                "id": cid,
                "name": name,
                "source_kind": source_kind,
                "defined_in_file": rel_file,
                "defined_at_line": line,
                "value_type": value_type,
                "default_value": safe_def,
                "is_sensitive": 1 if sens else 0,
                "required_status": "required_in_production" if (sens and name in ("QC_SECRET_KEY", "QC_ADMIN_PASSWORD", "QC_AUTH_TOKEN")) else req_status,
                "validation_note": val_note,
                "alters_behavior": BEHAVIOR_NOTES.get(name, ""),
                "consumers": set(),
            }
        else:
            # Prefer definition in config.py / .env.example over ad-hoc consumer sites
            if rel_file in ("app/config.py", "vps_agent/config.py", ".env.example") and configs[cid]["defined_in_file"] not in ("app/config.py", "vps_agent/config.py"):
                configs[cid]["defined_in_file"] = rel_file
                configs[cid]["defined_at_line"] = line
            if safe_def is not None and configs[cid]["default_value"] is None:
                configs[cid]["default_value"] = safe_def
            if val_note and not configs[cid]["validation_note"]:
                configs[cid]["validation_note"] = val_note
        return cid

    # 1. Scan `.env.example`, `service/worker.env.example`, `service/qwen-collective-service.xml`, `service/qwen-worker.service`
    for env_tpl in (".env.example", "service/worker.env.example", "service/qwen-worker.service", "service/qwen-collective-service.xml"):
        p = repo_root / env_tpl
        if not p.is_file():
            continue
        for idx, ln in enumerate(p.read_text(encoding="utf-8-sig", errors="replace").splitlines(), start=1):
            s = ln.strip()
            if not s or s.startswith("#"):
                continue
            if env_tpl.endswith(".xml"):
                for xm in XML_ENV_RE.finditer(s):
                    _ensure_cfg("env_var", xm.group("k"), env_tpl, idx, default_val=xm.group("v"))
            else:
                m = ENV_TEMPLATE_LINE_RE.match(s)
                if m:
                    _ensure_cfg("env_var", m.group("k"), env_tpl, idx, default_val=m.group("v"))

    # Preload enclosing symbol ranges
    sym_ranges: Dict[str, List[Tuple[int, int, str]]] = defaultdict(list)
    for r in conn.execute("SELECT id, file, start_line, end_line, kind FROM symbols WHERE extraction_method = 'python_ast'"):
        if r["kind"] != "module":
            sym_ranges[r["file"]].append((r["start_line"], r["end_line"], r["id"]))
    for f in sym_ranges:
        sym_ranges[f].sort(key=lambda t: (t[1] - t[0], t[0]))

    def _enclosing_sym(rel_f: str, ln: int) -> str:
        for s_ln, e_ln, sid in sym_ranges.get(rel_f, []):
            if s_ln <= ln <= e_ln:
                return sid
        return f"symbol:{file_to_module_name(rel_f)}"

    # 2. Scan all active Python files (excluding tests and CIS tools) for Settings fields, os.getenv/os.environ, settings.<attr>, and argparse flags
    py_files = [
        r["path"]
        for r in conn.execute(
            """
            SELECT path FROM files
            WHERE is_first_party_active = 1 AND language = 'python'
              AND path NOT LIKE 'tests/%'
              AND path NOT LIKE 'tools/codebase_intelligence/%'
            ORDER BY path
            """
        )
    ]

    settings_fields: Set[str] = set()
    cfg_py = repo_root / "app/config.py"
    if cfg_py.is_file():
        cfg_tree = ast.parse(cfg_py.read_text(encoding="utf-8-sig", errors="replace"), filename="app/config.py")
        for stmt in cfg_tree.body:
            if isinstance(stmt, ast.ClassDef) and stmt.name == "Settings":
                for cstmt in stmt.body:
                    if isinstance(cstmt, ast.AnnAssign) and isinstance(cstmt.target, ast.Name):
                        fname = cstmt.target.id
                        vtype = ast.unparse(cstmt.annotation)
                        def_str = ast.unparse(cstmt.value) if cstmt.value is not None else None
                        val_note = "Enforced in validate_production_settings()" if fname in ("secret_key", "admin_password") else ""
                        _ensure_cfg("settings_field", f"settings.{fname}", "app/config.py", cstmt.lineno, value_type=vtype, default_val=def_str, val_note=val_note)
                        settings_fields.add(fname)
                    elif isinstance(cstmt, ast.FunctionDef) and any("property" in ast.unparse(d) for d in cstmt.decorator_list):
                        fname = cstmt.name
                        ret_t = ast.unparse(cstmt.returns) if cstmt.returns else "Path"
                        _ensure_cfg("settings_field", f"settings.{fname}", "app/config.py", cstmt.lineno, value_type=ret_t, default_val=f"derived_from_data_dir:{fname}")
                        settings_fields.add(fname)

    for rel_f in py_files:
        try:
            tree = ast.parse((repo_root / rel_f).read_text(encoding="utf-8-sig", errors="replace"), filename=rel_f)
        except SyntaxError:
            continue

        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                ln = getattr(node, "lineno", 1)
                fn_str = ""
                try:
                    fn_str = ast.unparse(node.func)
                except Exception:
                    pass
                # os.getenv("QC_...") or os.environ.get("QC_...")
                if fn_str in ("os.getenv", "getenv", "os.environ.get") and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                    env_name = node.args[0].value
                    def_val = ast.unparse(node.args[1]) if len(node.args) >= 2 else None
                    cid = _ensure_cfg("env_var", env_name, rel_f, ln, default_val=def_val)
                    sid = _enclosing_sym(rel_f, ln)
                    configs[cid]["consumers"].add(f"{rel_f}:{ln} ({sid})")
                    edge_rows.append((sid, cid, "symbol", "config", "READS_CONFIG", "confirmed", rel_f, ln, env_name))

                # argparse `parser.add_argument("--flag", ...)`
                elif fn_str.endswith("add_argument") and node.args:
                    flags = [a.value for a in node.args if isinstance(a, ast.Constant) and isinstance(a.value, str) and a.value.startswith("-")]
                    if flags:
                        flag_name = flags[-1]
                        def_val = None
                        req_st = "optional"
                        for kw in node.keywords:
                            if kw.arg == "default":
                                def_val = ast.unparse(kw.value)
                            elif kw.arg == "required" and ast.unparse(kw.value) == "True":
                                req_st = "required"
                        cid = _ensure_cfg("cli_arg", f"{rel_f}:{flag_name}", rel_f, ln, default_val=def_val, req_status=req_st)
                        sid = _enclosing_sym(rel_f, ln)
                        configs[cid]["consumers"].add(f"{rel_f}:{ln} ({sid})")
                        edge_rows.append((sid, cid, "symbol", "config", "READS_CONFIG", "confirmed", rel_f, ln, flag_name))

            # os.environ["QC_..."]
            elif isinstance(node, ast.Subscript) and ast.unparse(node.value) == "os.environ":
                sl = node.slice
                if isinstance(sl, ast.Constant) and isinstance(sl.value, str):
                    ln = getattr(node, "lineno", 1)
                    env_name = sl.value
                    cid = _ensure_cfg("env_var", env_name, rel_f, ln)
                    sid = _enclosing_sym(rel_f, ln)
                    configs[cid]["consumers"].add(f"{rel_f}:{ln} ({sid})")
                    edge_rows.append((sid, cid, "symbol", "config", "READS_CONFIG", "confirmed", rel_f, ln, env_name))

            # settings.<field>
            elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "settings" and node.attr in settings_fields:
                ln = getattr(node, "lineno", 1)
                cid = f"config:settings_field:settings.{node.attr}"
                if cid in configs:
                    sid = _enclosing_sym(rel_f, ln)
                    configs[cid]["consumers"].add(f"{rel_f}:{ln} ({sid})")
                    edge_rows.append((sid, cid, "symbol", "config", "READS_CONFIG", "confirmed", rel_f, ln, f"settings.{node.attr}"))

    # Map configurations to affected routes (1-2 hops from route handler)
    sym_to_routes: Dict[str, Set[str]] = defaultdict(set)
    callees_map: Dict[str, Set[str]] = defaultdict(set)
    for r in conn.execute("SELECT source, target FROM edges WHERE relationship IN ('CALLS', 'SPAWNS_BACKGROUND')"):
        callees_map[r["source"]].add(r["target"])
    for rt in conn.execute("SELECT id, handler_symbol_id FROM routes"):
        h = rt["handler_symbol_id"]
        if not h:
            continue
        reach = {h} | callees_map.get(h, set())
        for s1 in list(reach):
            reach |= callees_map.get(s1, set())
        for s in reach:
            sym_to_routes[s].add(rt["id"])

    cfg_routes: Dict[str, Set[str]] = defaultdict(set)
    for src_sym, tgt_cfg, *_ in edge_rows:
        cfg_routes[tgt_cfg] |= sym_to_routes.get(src_sym, set())

    conn.executemany(
        """
        INSERT INTO configurations (
            id, name, source_kind, defined_in_file, defined_at_line,
            value_type, default_value, is_sensitive, required_status,
            validation_note, alters_behavior, consumers_json,
            affected_routes_json, affected_features_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                c["id"], c["name"], c["source_kind"], c["defined_in_file"], c["defined_at_line"],
                c["value_type"], c["default_value"], c["is_sensitive"], c["required_status"],
                c["validation_note"], c["alters_behavior"],
                json.dumps(sorted(c["consumers"])),
                json.dumps(sorted(cfg_routes.get(c["id"], set()))),
                "[]",
            )
            for c in sorted(configs.values(), key=lambda x: x["id"])
        ],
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
    conn.commit()
    return {
        "configurations_cataloged": len(configs),
        "env_vars": sum(1 for c in configs.values() if c["source_kind"] == "env_var"),
        "settings_fields": sum(1 for c in configs.values() if c["source_kind"] == "settings_field"),
        "cli_args": sum(1 for c in configs.values() if c["source_kind"] == "cli_arg"),
        "config_consumer_edges": len(edge_rows),
    }
