"""Batch 4A — SQLite Schema, Migration Lineage, Filesystem Stores & AST SQL Data-Access Extractor."""
from __future__ import annotations

import ast
import json
import re
import sqlite3
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from tools.codebase_intelligence.extractors.python_ast import file_to_module_name

CREATE_TABLE_RE = re.compile(
    r"CREATE\s+(?:(?P<virtual>VIRTUAL)\s+)?TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(?P<name>[A-Za-z_][A-Za-z0-9_]*)"
    r"(?:\s+USING\s+fts5\s*\((?P<fts_body>.*?)\)|\s*\((?P<body>.*?)\))\s*;?\s*$",
    re.IGNORECASE | re.DOTALL,
)
ALTER_ADD_COL_RE = re.compile(
    r"ALTER\s+TABLE\s+(?P<table>[A-Za-z_][A-Za-z0-9_]*)\s+ADD\s+(?:COLUMN\s+)?(?P<coldef>.+?)\s*;?\s*$",
    re.IGNORECASE | re.DOTALL,
)
CREATE_INDEX_RE = re.compile(
    r"CREATE\s+(?P<unique>UNIQUE\s+)?INDEX\s+(?:IF\s+NOT\s+EXISTS\s+)?(?P<idx>[A-Za-z_][A-Za-z0-9_]*)\s+ON\s+(?P<table>[A-Za-z_][A-Za-z0-9_]*)\s*\((?P<cols>[^)]+)\)",
    re.IGNORECASE | re.DOTALL,
)
CREATE_TRIGGER_RE = re.compile(
    r"CREATE\s+TRIGGER\s+(?:IF\s+NOT\s+EXISTS\s+)?(?P<trg>[A-Za-z_][A-Za-z0-9_]*)\s+.*?\s+ON\s+(?P<table>[A-Za-z_][A-Za-z0-9_]*)",
    re.IGNORECASE | re.DOTALL,
)
REFERENCES_RE = re.compile(r"REFERENCES\s+(?P<ref_table>[A-Za-z_][A-Za-z0-9_]*)\s*(?:\((?P<ref_col>[^)]+)\))?", re.IGNORECASE)

SQL_READ_RE = re.compile(r"\b(?:FROM|JOIN)\s+([A-Za-z_][A-Za-z0-9_]*)", re.IGNORECASE)
SQL_INSERT_RE = re.compile(r"\bINSERT\s+(?:OR\s+\w+\s+)?INTO\s+([A-Za-z_][A-Za-z0-9_]*)", re.IGNORECASE)
SQL_UPDATE_RE = re.compile(r"\bUPDATE\s+(?:OR\s+\w+\s+)?([A-Za-z_][A-Za-z0-9_]*)", re.IGNORECASE)
SQL_DELETE_RE = re.compile(r"\bDELETE\s+FROM\s+([A-Za-z_][A-Za-z0-9_]*)", re.IGNORECASE)


def _split_top_level_commas(body: str) -> List[str]:
    parts: List[str] = []
    depth = 0
    cur: List[str] = []
    in_quote: Optional[str] = None
    for ch in body:
        if in_quote:
            cur.append(ch)
            if ch == in_quote:
                in_quote = None
            continue
        if ch in ("'", '"'):
            in_quote = ch
            cur.append(ch)
        elif ch == "(":
            depth += 1
            cur.append(ch)
        elif ch == ")":
            depth = max(0, depth - 1)
            cur.append(ch)
        elif ch == "," and depth == 0:
            parts.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
    if cur:
        parts.append("".join(cur).strip())
    return [p for p in parts if p]


def _parse_table_body(body: str, is_fts: bool) -> Tuple[List[Dict[str, Any]], List[str], List[Dict[str, str]], List[str]]:
    # Strip SQL `--` line comments first
    cleaned_lines = [ln.split("--", 1)[0] for ln in body.splitlines()]
    cleaned = "\n".join(cleaned_lines)
    items = _split_top_level_commas(cleaned)

    cols: List[Dict[str, Any]] = []
    pks: List[str] = []
    fks: List[Dict[str, str]] = []
    constraints: List[str] = []

    for item in items:
        one = " ".join(item.split())
        if not one:
            continue
        up = one.upper()
        if is_fts:
            if up.startswith(("TOKENIZE", "CONTENT=", "PREFIX=")):
                constraints.append(one)
            else:
                cname = one.split()[0].strip("\"'`")
                cols.append({"name": cname, "type": "FTS5_TEXT", "notnull": False, "pk": False, "raw": one})
            continue

        if up.startswith(("PRIMARY KEY", "FOREIGN KEY", "UNIQUE", "CHECK", "CONSTRAINT")):
            constraints.append(one)
            if up.startswith("PRIMARY KEY"):
                m_pk = re.search(r"PRIMARY\s+KEY\s*\(([^)]+)\)", one, re.IGNORECASE)
                if m_pk:
                    pks.extend([c.strip() for c in m_pk.group(1).split(",")])
            if "FOREIGN KEY" in up or "REFERENCES" in up:
                m_fk_col = re.search(r"FOREIGN\s+KEY\s*\(([^)]+)\)", one, re.IGNORECASE)
                m_ref = REFERENCES_RE.search(one)
                if m_ref:
                    fks.append({
                        "column": m_fk_col.group(1).strip() if m_fk_col else "",
                        "ref_table": m_ref.group("ref_table"),
                        "ref_column": (m_ref.group("ref_col") or "id").strip(),
                    })
            continue

        tokens = one.split()
        cname = tokens[0].strip("\"'`")
        ctype = tokens[1].upper() if len(tokens) > 1 and tokens[1].upper() not in ("PRIMARY", "NOT", "UNIQUE", "REFERENCES", "DEFAULT", "CHECK") else "TEXT"
        is_pk = "PRIMARY KEY" in up
        if is_pk:
            pks.append(cname)
        m_ref = REFERENCES_RE.search(one)
        if m_ref:
            fks.append({
                "column": cname,
                "ref_table": m_ref.group("ref_table"),
                "ref_column": (m_ref.group("ref_col") or "id").strip(),
            })
        cols.append({
            "name": cname,
            "type": ctype,
            "notnull": ("NOT NULL" in up) or is_pk,
            "pk": is_pk,
            "raw": one[:180],
        })
    return cols, pks, fks, constraints


def run_database_extraction(conn: sqlite3.Connection, repo_root: Path) -> Dict[str, int]:
    conn.execute("DELETE FROM data_models")
    conn.execute("DELETE FROM data_access")
    conn.execute("DELETE FROM edges WHERE relationship IN ('READS_TABLE', 'WRITES_TABLE')")
    conn.execute("DELETE FROM unresolved_references WHERE ref_kind = 'dynamic_sql'")

    models: Dict[Tuple[str, str], Dict[str, Any]] = {}

    def _register_sql(sql_str: str, store: str, rel_file: str, line: int, mig_label: str) -> None:
        m_ct = CREATE_TABLE_RE.search(sql_str.strip())
        if m_ct:
            tname = m_ct.group("name")
            is_fts = bool(m_ct.group("virtual")) or (m_ct.group("fts_body") is not None)
            body = m_ct.group("fts_body") if m_ct.group("fts_body") is not None else (m_ct.group("body") or "")
            cols, pks, fks, constrs = _parse_table_body(body, is_fts=is_fts)
            key = (store, tname)
            models[key] = {
                "id": f"table:{store}:{tname}",
                "store": store,
                "name": tname,
                "model_kind": "fts5_virtual_table" if is_fts else "table",
                "defined_in_file": rel_file,
                "defined_at_line": line,
                "introduced_in_migration": mig_label,
                "columns": cols,
                "primary_keys": pks,
                "foreign_keys": fks,
                "indexes": [],
                "triggers": [],
                "constraints": constrs,
                "migration_history": [f"{mig_label} ({rel_file}:{line}): CREATE TABLE"],
                "notes": "",
            }
            return

        m_alt = ALTER_ADD_COL_RE.search(sql_str.strip())
        if m_alt:
            tname = m_alt.group("table")
            coldef = " ".join(m_alt.group("coldef").split())
            key = (store, tname)
            if key in models:
                c_cols, _, c_fks, _ = _parse_table_body(coldef, is_fts=False)
                existing_names = {c["name"] for c in models[key]["columns"]}
                for c in c_cols:
                    if c["name"] not in existing_names:
                        models[key]["columns"].append(c)
                models[key]["foreign_keys"].extend(c_fks)
                models[key]["migration_history"].append(f"{mig_label} ({rel_file}:{line}): ADD COLUMN {coldef[:90]}")
            return

        m_idx = CREATE_INDEX_RE.search(sql_str.strip())
        if m_idx:
            tname = m_idx.group("table")
            idx_desc = f"{'UNIQUE ' if m_idx.group('unique') else ''}{m_idx.group('idx')}({ ' '.join(m_idx.group('cols').split()) })"
            key = (store, tname)
            if key in models:
                models[key]["indexes"].append(idx_desc)
            return

        m_trg = CREATE_TRIGGER_RE.search(sql_str.strip())
        if m_trg:
            tname = m_trg.group("table")
            key = (store, tname)
            if key in models:
                models[key]["triggers"].append(f"{m_trg.group('trg')} ({mig_label})")

    # 1. Extract DDL from app/database.py, app/migrations.py, vps_agent/buffer.py, research caches
    ddl_sources = [
        ("app/database.py", "qwen_collective_sqlite", "v0_baseline"),
        ("app/migrations.py", "qwen_collective_sqlite", "migrations"),
        ("vps_agent/buffer.py", "vps_offline_buffer_sqlite", "vps_buffer_init"),
        ("app/services/research/native_retrieval.py", "research_cache_sqlite", "research_retrieval_cache"),
        ("vps_agent/research_runtime/cache.py", "research_cache_sqlite", "worker_research_cache"),
    ]
    for rel_f, store, default_mig in ddl_sources:
        abs_f = repo_root / rel_f
        if not abs_f.is_file():
            continue
        tree = ast.parse(abs_f.read_text(encoding="utf-8-sig", errors="replace"), filename=rel_f)
        if rel_f == "app/migrations.py":
            for stmt in tree.body:
                mig_tag = default_mig
                target_name = ""
                val_node = None
                if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
                    target_name = stmt.targets[0].id
                    val_node = stmt.value
                elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
                    target_name = stmt.target.id
                    val_node = stmt.value
                if target_name.startswith("_M") and target_name[2:].isdigit() and isinstance(val_node, (ast.List, ast.Tuple)):
                    mig_tag = f"M{int(target_name[2:]):02d}"
                    for el in val_node.elts:
                        if isinstance(el, ast.Constant) and isinstance(el.value, str):
                            _register_sql(el.value, store, rel_f, getattr(el, "lineno", stmt.lineno), mig_tag)
                else:
                    for sub in ast.walk(stmt):
                        if isinstance(sub, ast.Constant) and isinstance(sub.value, str) and any(k in sub.value.upper() for k in ("CREATE TABLE", "CREATE VIRTUAL TABLE", "ALTER TABLE", "CREATE INDEX", "CREATE UNIQUE INDEX", "CREATE TRIGGER")):
                            _register_sql(sub.value, store, rel_f, getattr(sub, "lineno", 1), mig_tag)
        else:
            for sub in ast.walk(tree):
                if isinstance(sub, ast.Constant) and isinstance(sub.value, str) and any(k in sub.value.upper() for k in ("CREATE TABLE", "CREATE VIRTUAL TABLE", "ALTER TABLE", "CREATE INDEX", "CREATE UNIQUE INDEX", "CREATE TRIGGER")):
                    _register_sql(sub.value, store, rel_f, getattr(sub, "lineno", 1), default_mig)

    # 2. Register structured filesystem persistence stores
    fs_stores = [
        ("cas_artifact_blobs", "app/services/artifacts/storage.py", 1, "SHA-256 content-addressable blob vault under `settings.artifacts_dir` (`data/artifacts/cas/`)."),
        ("markdown_knowledge_vault", "app/services/knowledge.py", 1, "Structured Markdown notes (`system`, `projects`, `research`, `sources`, `decisions`, `journal`, `inbox`) mirrored into `knowledge_fts`."),
        ("project_workspaces", "app/config.py", 62, "Isolated project coding workspaces under `settings.workspaces_dir` (`data/workspaces/`)."),
        ("verification_evidence_dir", "app/config.py", 48, "Verification and audit evidence artifacts under `settings.evidence_dir` (`data/evidence/`)."),
    ]
    for name, dfile, dline, note in fs_stores:
        models[("filesystem_store", name)] = {
            "id": f"table:filesystem_store:{name}",
            "store": "filesystem_store",
            "name": name,
            "model_kind": "filesystem_collection",
            "defined_in_file": dfile,
            "defined_at_line": dline,
            "introduced_in_migration": "filesystem_layout",
            "columns": [],
            "primary_keys": [],
            "foreign_keys": [],
            "indexes": [],
            "triggers": [],
            "constraints": [],
            "migration_history": [f"Defined in {dfile}:{dline}"],
            "notes": note,
        }

    known_tables: Dict[str, Tuple[str, str]] = {}  # table_name_lower -> (canonical_name, store)
    for (store, tname), m in models.items():
        known_tables.setdefault(tname.lower(), (tname, store))

    conn.executemany(
        """
        INSERT INTO data_models (
            id, store, name, model_kind, defined_in_file, defined_at_line,
            introduced_in_migration, columns_json, primary_keys_json,
            foreign_keys_json, indexes_json, triggers_json, constraints_json,
            migration_history_json, notes
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                m["id"], m["store"], m["name"], m["model_kind"], m["defined_in_file"], m["defined_at_line"],
                m["introduced_in_migration"], json.dumps(m["columns"]), json.dumps(m["primary_keys"]),
                json.dumps(m["foreign_keys"]), json.dumps(m["indexes"]), json.dumps(m["triggers"]),
                json.dumps(m["constraints"]), json.dumps(m["migration_history"]), m["notes"],
            )
            for m in sorted(models.values(), key=lambda x: x["id"])
        ],
    )

    # 3. Scan AST `.execute(...)` / `.executemany(...)` calls across active Python code to build data_access & READS_TABLE/WRITES_TABLE edges!
    py_files = [
        r["path"]
        for r in conn.execute(
            """
            SELECT path FROM files
            WHERE is_first_party_active = 1 AND language = 'python'
              AND path NOT LIKE 'tools/codebase_intelligence/%'
            ORDER BY path
            """
        )
    ]
    sym_ranges_by_file: Dict[str, List[Tuple[int, int, str]]] = defaultdict(list)
    for r in conn.execute("SELECT id, file, start_line, end_line, kind FROM symbols WHERE extraction_method = 'python_ast'"):
        if r["kind"] != "module":
            sym_ranges_by_file[r["file"]].append((r["start_line"], r["end_line"], r["id"]))
    for f in sym_ranges_by_file:
        # Innermost symbol first (smallest span)
        sym_ranges_by_file[f].sort(key=lambda t: (t[1] - t[0], t[0]))

    def _enclosing_sym(rel_f: str, ln: int) -> str:
        for s_ln, e_ln, sid in sym_ranges_by_file.get(rel_f, []):
            if s_ln <= ln <= e_ln:
                return sid
        return f"symbol:{file_to_module_name(rel_f)}"

    access_rows: List[Tuple[Any, ...]] = []
    edge_rows: List[Tuple[Any, ...]] = []
    unresolved_sql: List[Tuple[Any, ...]] = []
    sym_table_ops: Dict[str, Set[str]] = defaultdict(set)

    for rel_f in py_files:
        if rel_f in ("app/migrations.py",):
            continue
        try:
            tree = ast.parse((repo_root / rel_f).read_text(encoding="utf-8-sig", errors="replace"), filename=rel_f)
        except SyntaxError:
            continue

        txn_lines: Set[int] = set()
        for node in ast.walk(tree):
            if isinstance(node, (ast.With, ast.AsyncWith)):
                hdr = " ".join(ast.unparse(it.context_expr) for it in node.items)
                if "db_transaction" in hdr or "_get_conn" in hdr:
                    end_ln = getattr(node, "end_lineno", node.lineno)
                    for l_i in range(node.lineno, end_ln + 1):
                        txn_lines.add(l_i)

        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
                continue
            if node.func.attr not in ("execute", "executemany", "executescript"):
                continue
            if not node.args:
                continue
            arg0 = node.args[0]
            ln = getattr(node, "lineno", 1)
            sid = _enclosing_sym(rel_f, ln)
            in_txn = 1 if ln in txn_lines else 0

            sql_txt = ""
            is_dyn = 0
            if isinstance(arg0, ast.Constant) and isinstance(arg0.value, str):
                sql_txt = arg0.value
            elif isinstance(arg0, ast.JoinedStr):
                is_dyn = 1
                parts = [v.value if isinstance(v, ast.Constant) and isinstance(v.value, str) else "{expr}" for v in arg0.values]
                sql_txt = "".join(parts)
            else:
                is_dyn = 1
                sql_txt = ast.unparse(arg0)

            norm_sql = " ".join(sql_txt.split())
            up_sql = norm_sql.upper()
            if "BEGIN IMMEDIATE" in up_sql or up_sql.startswith("BEGIN"):
                access_rows.append((sid, rel_f, ln, "<transaction>", "qwen_collective_sqlite", "TRANSACTION", "[]", 1, is_dyn, norm_sql[:160], "confirmed"))
                continue

            matched_any = False
            for op, rx, edge_rel in (
                ("INSERT", SQL_INSERT_RE, "WRITES_TABLE"),
                ("UPDATE", SQL_UPDATE_RE, "WRITES_TABLE"),
                ("DELETE", SQL_DELETE_RE, "WRITES_TABLE"),
                ("SELECT", SQL_READ_RE, "READS_TABLE"),
            ):
                for m in rx.finditer(norm_sql):
                    cand = m.group(1).lower()
                    if cand in known_tables:
                        canon_t, store = known_tables[cand]
                        actual_op = "FTS_MATCH" if (op == "SELECT" and "MATCH" in up_sql and canon_t.endswith("_fts")) else op
                        matched_any = True
                        access_rows.append((
                            sid, rel_f, ln, canon_t, store, actual_op, "[]", in_txn, is_dyn,
                            norm_sql[:180], "high" if is_dyn else "confirmed",
                        ))
                        tid = f"table:{store}:{canon_t}"
                        edge_rows.append((
                            sid, tid, "symbol", "table", edge_rel,
                            "high" if is_dyn else "confirmed", rel_f, ln, actual_op,
                        ))
                        sym_table_ops[sid].add(f"{actual_op}:{canon_t}")

            if is_dyn and not matched_any and any(k in up_sql for k in ("SELECT ", "INSERT ", "UPDATE ", "DELETE ")):
                unresolved_sql.append((
                    rel_f, sid, ln, norm_sql[:180], "dynamic_sql",
                    "Dynamically constructed SQL query whose target table could not be resolved statically", "[]",
                ))

    conn.executemany(
        """
        INSERT INTO data_access (
            symbol_id, file, line, table_name, store, operation, columns_hint_json,
            in_transaction, is_dynamic_sql, query_excerpt, confidence
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        access_rows,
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
    conn.executemany(
        """
        INSERT INTO unresolved_references (
            source_file, source_symbol_id, line, expression, ref_kind, reason, candidate_targets_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        unresolved_sql,
    )

    # 4. Backfill `routes.data_dependencies_json` via 2-hop call graph traversal from route handler
    callees_map: Dict[str, Set[str]] = defaultdict(set)
    for r in conn.execute("SELECT source, target FROM edges WHERE relationship IN ('CALLS', 'SPAWNS_BACKGROUND')"):
        callees_map[r["source"]].add(r["target"])

    for rt in conn.execute("SELECT id, handler_symbol_id FROM routes").fetchall():
        h = rt["handler_symbol_id"]
        if not h:
            continue
        reachable_syms = {h} | callees_map.get(h, set())
        hop2: Set[str] = set()
        for s1 in list(reachable_syms):
            hop2 |= callees_map.get(s1, set())
        reachable_syms |= hop2
        t_ops: Set[str] = set()
        for s in reachable_syms:
            t_ops |= sym_table_ops.get(s, set())
        if t_ops:
            conn.execute("UPDATE routes SET data_dependencies_json = ? WHERE id = ?", (json.dumps(sorted(t_ops)), rt["id"]))

    conn.commit()
    return {
        "data_models_cataloged": len(models),
        "sqlite_tables": sum(1 for m in models.values() if m["model_kind"] in ("table", "fts5_virtual_table")),
        "filesystem_stores": sum(1 for m in models.values() if m["model_kind"] == "filesystem_collection"),
        "sql_data_access_sites": len(access_rows),
        "unresolved_dynamic_sql": len(unresolved_sql),
    }
