"""Executable Query Engine CLI for the Codebase Intelligence System (Section 15)."""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from tools.codebase_intelligence.schema import DATA_DIR, DEFAULT_DB_PATH, ensure_query_db


def _print_result(data: Any, as_json: bool) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass
    if as_json:
        print(json.dumps(data, indent=2, ensure_ascii=False))
        return
    if isinstance(data, dict):
        for k, v in data.items():
            if isinstance(v, (list, dict)):
                print(f"{k}: {json.dumps(v, ensure_ascii=False)}")
            else:
                print(f"{k}: {v}")
        return
    if isinstance(data, list):
        if not data:
            print("(0 results)")
            return
        print(f"({len(data)} results)")
        for row in data:
            if isinstance(row, dict):
                parts = [f"{k}={v}" for k, v in row.items() if v not in (None, "", [], {})]
                print(" - " + " | ".join(parts))
            else:
                print(f" - {row}")


def execute_query(conn: sqlite3.Connection, args: argparse.Namespace) -> Any:
    cmd = args.command

    if cmd == "list-subsystems":
        rows = conn.execute(
            """
            SELECT subsystem,
                   SUM(CASE WHEN tracked = 1 THEN 1 ELSE 0 END) AS tracked_files,
                   SUM(CASE WHEN tracked = 0 THEN 1 ELSE 0 END) AS untracked_or_ignored,
                   SUM(symbols_count) AS symbols,
                   SUM(line_count) AS lines
            FROM files
            GROUP BY subsystem
            ORDER BY tracked_files DESC, symbols DESC
            """
        ).fetchall()
        return [dict(r) for r in rows]

    if cmd == "list-files":
        sql = "SELECT path, language, subsystem, file_type, git_state, line_count, symbols_count, coverage_pct, index_status FROM files WHERE 1=1"
        params: List[Any] = []
        if args.subsystem:
            sql += " AND subsystem = ?"
            params.append(args.subsystem)
        if args.git_state:
            sql += " AND git_state = ?"
            params.append(args.git_state)
        if args.file_type:
            sql += " AND file_type = ?"
            params.append(args.file_type)
        sql += " ORDER BY path LIMIT ?"
        params.append(args.limit)
        return [dict(r) for r in conn.execute(sql, params).fetchall()]

    if cmd == "list-entrypoints":
        rows = conn.execute(
            """
            SELECT id, qualified_name, kind, entrypoint_kind, file, start_line
            FROM symbols
            WHERE is_entrypoint = 1
            ORDER BY entrypoint_kind, file, start_line
            """
        ).fetchall()
        return [dict(r) for r in rows]

    if cmd == "list-unindexed":
        rows = conn.execute(
            """
            SELECT path, language, git_state, untracked_category, index_status, extraction_method, extraction_errors_json
            FROM files
            WHERE index_status != 'complete'
            ORDER BY index_status, path
            LIMIT ?
            """,
            (args.limit,),
        ).fetchall()
        return [dict(r) for r in rows]

    if cmd == "symbol":
        q = args.query
        rows = conn.execute(
            """
            SELECT id, qualified_name, kind, file, start_line, end_line, signature,
                   subsystem, complexity, reachability, reachability_root, side_effects_json, summary
            FROM symbols
            WHERE id = ? OR qualified_name = ? OR name = ? OR qualified_name LIKE ?
            ORDER BY CASE WHEN name = ? THEN 0 WHEN qualified_name = ? THEN 1 ELSE 2 END, file, start_line
            LIMIT ?
            """,
            (q, q, q, f"%{q}%", q, q, args.limit),
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            sid = r["id"]
            d["callers_count"] = conn.execute("SELECT COUNT(*) AS c FROM edges WHERE target = ? AND relationship IN ('CALLS', 'SPAWNS_BACKGROUND', 'HANDLED_BY')", (sid,)).fetchone()["c"]
            d["callees_count"] = conn.execute("SELECT COUNT(*) AS c FROM edges WHERE source = ? AND relationship IN ('CALLS', 'SPAWNS_BACKGROUND')", (sid,)).fetchone()["c"]
            d["related_tests"] = [
                x["source"] for x in conn.execute("SELECT source FROM edges WHERE target = ? AND relationship = 'TESTS_SYMBOL' LIMIT 15", (sid,))
            ]
            out.append(d)
        return out

    if cmd in ("callers", "callees", "references"):
        q = args.query
        targets = [
            r["id"]
            for r in conn.execute(
                "SELECT id FROM symbols WHERE id = ? OR qualified_name = ? OR name = ? OR qualified_name LIKE ? LIMIT 25",
                (q, q, q, f"%{q}%"),
            )
        ]
        if not targets:
            return []
        ph = ", ".join("?" for _ in targets)
        if cmd == "callers":
            rows = conn.execute(
                f"""
                SELECT e.source, e.target, e.relationship, e.confidence, e.evidence_file, e.evidence_line,
                       s.qualified_name AS caller_name
                FROM edges e
                LEFT JOIN symbols s ON s.id = e.source
                WHERE e.target IN ({ph}) AND e.relationship IN ('CALLS', 'SPAWNS_BACKGROUND', 'HANDLED_BY', 'TESTS_SYMBOL')
                ORDER BY e.evidence_file, e.evidence_line
                LIMIT ?
                """,
                [*targets, args.limit],
            ).fetchall()
        elif cmd == "callees":
            rows = conn.execute(
                f"""
                SELECT e.source, e.target, e.relationship, e.confidence, e.evidence_file, e.evidence_line,
                       s.qualified_name AS callee_name
                FROM edges e
                LEFT JOIN symbols s ON s.id = e.target
                WHERE e.source IN ({ph}) AND e.relationship IN ('CALLS', 'SPAWNS_BACKGROUND', 'READS_TABLE', 'WRITES_TABLE', 'READS_CONFIG')
                ORDER BY e.relationship, e.evidence_line
                LIMIT ?
                """,
                [*targets, args.limit],
            ).fetchall()
        else:
            rows = conn.execute(
                f"""
                SELECT e.source, e.target, e.relationship, e.confidence, e.evidence_file, e.evidence_line, e.detail
                FROM edges e
                WHERE e.target IN ({ph}) OR e.source IN ({ph})
                ORDER BY e.relationship, e.evidence_file, e.evidence_line
                LIMIT ?
                """,
                [*targets, *targets, args.limit],
            ).fetchall()
        return [dict(r) for r in rows]

    if cmd == "unused-candidates":
        sql = """
            SELECT id, qualified_name, kind, subsystem, file, start_line, end_line, reachability
            FROM symbols
            WHERE reachability IN ('potentially_orphaned', 'test_only')
              AND file NOT LIKE 'tests/%'
              AND file NOT LIKE 'docs/%'
              AND kind NOT IN ('constant', 'variable')
        """
        params = []
        if args.subsystem:
            sql += " AND subsystem = ?"
            params.append(args.subsystem)
        sql += " ORDER BY reachability, file, start_line LIMIT ?"
        params.append(args.limit)
        return [dict(r) for r in conn.execute(sql, params).fetchall()]

    if cmd == "routes":
        sql = """
            SELECT id, app_id, method, path, handler_qualified_name, file, line,
                   authentication, authorization, csrf, rate_limiting, security_chain_complete
            FROM routes WHERE 1=1
        """
        params = []
        if args.method:
            sql += " AND method = ?"
            params.append(args.method.upper())
        if args.app:
            sql += " AND app_id = ?"
            params.append(args.app)
        if args.authorization:
            if args.authorization.lower() == "unknown":
                sql += " AND (security_chain_complete = 0 OR authentication LIKE '%none%' OR authentication LIKE '%unauthenticated%')"
            else:
                sql += " AND (authentication LIKE ? OR authorization LIKE ?)"
                params.extend([f"%{args.authorization}%", f"%{args.authorization}%"])
        sql += " ORDER BY app_id, path, method LIMIT ?"
        params.append(args.limit)
        return [dict(r) for r in conn.execute(sql, params).fetchall()]

    if cmd == "route":
        q = args.path_query
        rows = conn.execute(
            "SELECT * FROM routes WHERE path = ? OR id = ? OR path LIKE ? ORDER BY CASE WHEN path = ? THEN 0 ELSE 1 END, path, method",
            (q, q, f"%{q}%", q),
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            for k in list(d.keys()):
                if k.endswith("_json") and isinstance(d[k], str):
                    d[k[:-5]] = json.loads(d.pop(k))
            out.append(d)
        return out

    if cmd == "features":
        rows = conn.execute(
            "SELECT id, name, subsystem, verification_status, routes_json, services_json, tables_json, audit_findings_json FROM features ORDER BY id"
        ).fetchall()
        return [
            {
                "id": r["id"],
                "name": r["name"],
                "subsystem": r["subsystem"],
                "verification_status": r["verification_status"],
                "routes_count": len(json.loads(r["routes_json"])),
                "services_count": len(json.loads(r["services_json"])),
                "table_ops_count": len(json.loads(r["tables_json"])),
                "audit_findings": json.loads(r["audit_findings_json"]),
            }
            for r in rows
        ]

    if cmd in ("feature", "trace-feature"):
        q = args.query
        r = conn.execute(
            "SELECT * FROM features WHERE id = ? OR id LIKE ? OR name LIKE ? ORDER BY CASE WHEN id = ? THEN 0 ELSE 1 END LIMIT 1",
            (q, f"%{q}%", f"%{q}%", q),
        ).fetchone()
        if not r:
            return {}
        d = dict(r)
        for k in list(d.keys()):
            if k.endswith("_json") and isinstance(d[k], str):
                d[k[:-5]] = json.loads(d.pop(k))
        if cmd == "trace-feature":
            ui_controls = conn.execute(
                "SELECT template_file, line, element_kind, event_or_method, target_url, resolved_route_id, wiring_status FROM ui_interactions WHERE feature_id = ? LIMIT 30",
                (d["id"],),
            ).fetchall()
            return {
                "feature_id": d["id"],
                "name": d["name"],
                "purpose": d["purpose"],
                "execution_trace": d["execution_trace"],
                "entrypoints": d["entrypoints"],
                "ui_controls_sample": [dict(u) for u in ui_controls],
                "routes": d["routes"],
                "services": d["services"],
                "tables_read_written": d["tables"],
                "background_jobs": d["background_jobs"],
                "config_flags": d["config_flags"],
                "audit_findings": d["audit_findings"],
                "unresolved_questions": d["unresolved_questions"],
            }
        return d

    if cmd == "tables":
        sql = "SELECT id, store, name, model_kind, defined_in_file, defined_at_line, introduced_in_migration, columns_json, foreign_keys_json FROM data_models WHERE 1=1"
        params = []
        if args.store:
            sql += " AND store = ?"
            params.append(args.store)
        sql += " ORDER BY store, name"
        return [
            {
                "id": r["id"],
                "store": r["store"],
                "name": r["name"],
                "kind": r["model_kind"],
                "defined_at": f"{r['defined_in_file']}:{r['defined_at_line']}",
                "migration": r["introduced_in_migration"],
                "columns_count": len(json.loads(r["columns_json"])),
                "foreign_keys_count": len(json.loads(r["foreign_keys_json"])),
            }
            for r in conn.execute(sql, params).fetchall()
        ]

    if cmd == "table":
        q = args.name
        r = conn.execute(
            "SELECT * FROM data_models WHERE name = ? OR id = ? OR name LIKE ? ORDER BY CASE WHEN name = ? THEN 0 ELSE 1 END LIMIT 1",
            (q, q, f"%{q}%", q),
        ).fetchone()
        if not r:
            return {}
        d = dict(r)
        for k in list(d.keys()):
            if k.endswith("_json") and isinstance(d[k], str):
                d[k[:-5]] = json.loads(d.pop(k))
        return d

    if cmd == "table-consumers":
        q = args.name
        rows = conn.execute(
            """
            SELECT table_name, operation, file, line, symbol_id, in_transaction, is_dynamic_sql, query_excerpt
            FROM data_access
            WHERE table_name = ? OR table_name LIKE ?
            ORDER BY operation, file, line
            LIMIT ?
            """,
            (q, f"%{q}%", args.limit),
        ).fetchall()
        return [dict(r) for r in rows]

    if cmd in ("dependencies", "dependents", "impact"):
        q = args.target.replace("\\", "/")
        mod_dot = q[:-3].replace("/", ".") if q.endswith(".py") else q
        matched_files = [
            r["path"]
            for r in conn.execute(
                "SELECT path FROM files WHERE path = ? OR path LIKE ? OR subsystem = ?",
                (q, f"%{mod_dot.replace('.', '/')}%", q),
            )
            if r["path"].endswith(".py")
        ]
        if cmd == "dependencies":
            if not matched_files:
                return []
            ph = ", ".join("?" for _ in matched_files)
            rows = conn.execute(
                f"""
                SELECT DISTINCT source_file, imported_module, imported_name, resolved_file, category, is_optional_try
                FROM imports
                WHERE source_file IN ({ph})
                ORDER BY category, imported_module
                """,
                matched_files,
            ).fetchall()
            return [dict(r) for r in rows]

        if cmd == "dependents":
            if not matched_files:
                return []
            ph = ", ".join("?" for _ in matched_files)
            rows = conn.execute(
                f"""
                SELECT DISTINCT source_file, imported_module, imported_name, resolved_file, line
                FROM imports
                WHERE resolved_file IN ({ph})
                ORDER BY source_file, line
                """,
                matched_files,
            ).fetchall()
            return [dict(r) for r in rows]

        # `impact` — comprehensive blast-radius report across dependents, callers, routes, features, tables, tests, co-changes, and findings!
        sym_ids = [
            r["id"]
            for r in conn.execute(
                "SELECT id FROM symbols WHERE id = ? OR qualified_name = ? OR name = ? OR file IN ({})".format(
                    ",".join("?" for _ in matched_files) if matched_files else "''"
                ),
                [q, q, q, *matched_files],
            )
        ]
        direct_dependents = []
        if matched_files:
            ph_f = ", ".join("?" for _ in matched_files)
            direct_dependents = [
                r["source_file"]
                for r in conn.execute(f"SELECT DISTINCT source_file FROM imports WHERE resolved_file IN ({ph_f}) ORDER BY source_file", matched_files)
            ]
        callers = []
        rel_tests = []
        if sym_ids:
            ph_s = ", ".join("?" for _ in sym_ids[:200])
            callers = [
                f"{r['evidence_file']}:{r['evidence_line']} ({r['source']})"
                for r in conn.execute(
                    f"SELECT DISTINCT source, evidence_file, evidence_line FROM edges WHERE target IN ({ph_s}) AND relationship IN ('CALLS', 'SPAWNS_BACKGROUND', 'HANDLED_BY') LIMIT 40",
                    sym_ids[:200],
                )
            ]
            rel_tests = [
                r["source"]
                for r in conn.execute(
                    f"SELECT DISTINCT source FROM edges WHERE target IN ({ph_s}) AND relationship = 'TESTS_SYMBOL' LIMIT 40",
                    sym_ids[:200],
                )
            ]
        affected_routes = [
            r["id"]
            for r in conn.execute("SELECT id, file, service_dependencies_json FROM routes")
            if r["file"] in matched_files or any(mod_dot in s for s in json.loads(r["service_dependencies_json"] or "[]"))
        ]
        affected_features = [
            r["id"]
            for r in conn.execute("SELECT id, services_json, routes_json FROM features")
            if (set(json.loads(r["services_json"])) & set(matched_files)) or (set(json.loads(r["routes_json"])) & set(affected_routes))
        ]
        cochanges = []
        if matched_files:
            ph_f = ", ".join("?" for _ in matched_files)
            cochanges = [
                dict(r)
                for r in conn.execute(
                    f"SELECT file_a, file_b, cochange_commits, jaccard, has_import_edge FROM git_cochanges WHERE file_a IN ({ph_f}) OR file_b IN ({ph_f}) ORDER BY cochange_commits DESC LIMIT 15",
                    [*matched_files, *matched_files],
                )
            ]
        findings = [
            f"{r['id']} [{r['severity']}] ({r['reported_status']}): {r['title']}"
            for r in conn.execute("SELECT id, severity, reported_status, title, affected_files_json FROM audit_findings")
            if set(json.loads(r["affected_files_json"])) & set(matched_files)
        ]
        return {
            "target": q,
            "matched_files": matched_files,
            "direct_dependent_files": direct_dependents,
            "external_callers_sample": callers,
            "affected_routes": affected_routes,
            "affected_features": affected_features,
            "related_tests": rel_tests,
            "historical_cochanges": cochanges,
            "prior_audit_findings": findings,
        }

    if cmd == "history":
        q = args.path_or_query.replace("\\", "/")
        rows = conn.execute(
            """
            SELECT short_sha, committed_at, author_name, subject, significance_tags_json, insertions, deletions
            FROM git_commits
            WHERE files_json LIKE ? OR subject LIKE ?
            ORDER BY committed_at DESC
            LIMIT ?
            """,
            (f"%{q}%", f"%{q}%", args.limit),
        ).fetchall()
        return [dict(r) for r in rows]

    if cmd == "recent-changes":
        q = (args.filter or "").strip()
        if q:
            rows = conn.execute(
                """
                SELECT short_sha, committed_at, author_name, subject, significance_tags_json, files_changed_count
                FROM git_commits
                WHERE significance_tags_json LIKE ? OR files_json LIKE ? OR subject LIKE ?
                ORDER BY committed_at DESC
                LIMIT ?
                """,
                (f"%{q}%", f"%{q}%", f"%{q}%", args.limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT short_sha, committed_at, author_name, subject, significance_tags_json, files_changed_count FROM git_commits ORDER BY committed_at DESC LIMIT ?",
                (args.limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    if cmd == "cochanges":
        sql = "SELECT * FROM git_cochanges WHERE 1=1"
        params = []
        if args.file:
            sql += " AND (file_a LIKE ? OR file_b LIKE ?)"
            params.extend([f"%{args.file}%", f"%{args.file}%"])
        sql += " ORDER BY cochange_commits DESC, jaccard DESC LIMIT ?"
        params.append(args.limit)
        return [dict(r) for r in conn.execute(sql, params).fetchall()]

    if cmd == "concurrency":
        sql = "SELECT file, line, symbol_id, subsystem, primitive_kind, detail, shared_resource FROM concurrency_primitives WHERE 1=1"
        params = []
        if args.subsystem:
            sql += " AND subsystem = ?"
            params.append(args.subsystem)
        if args.kind:
            sql += " AND primitive_kind = ?"
            params.append(args.kind)
        sql += " ORDER BY subsystem, file, line LIMIT ?"
        params.append(args.limit)
        return [dict(r) for r in conn.execute(sql, params).fetchall()]

    if cmd == "audit-coverage":
        sql = """
            SELECT target_kind, subsystem,
                   COUNT(*) AS targets,
                   SUM(CASE WHEN logic_review_level >= 3 THEN 1 ELSE 0 END) AS logic_reviewed_L3_plus,
                   SUM(CASE WHEN logic_review_level < 3 THEN 1 ELSE 0 END) AS awaiting_logic_review,
                   SUM(CASE WHEN is_stale = 1 THEN 1 ELSE 0 END) AS stale_reviews
            FROM audit_coverage
            WHERE 1=1
        """
        params = []
        if args.subsystem:
            sql += " AND subsystem = ?"
            params.append(args.subsystem)
        sql += " GROUP BY target_kind, subsystem ORDER BY target_kind, awaiting_logic_review DESC"
        return [dict(r) for r in conn.execute(sql, params).fetchall()]

    if cmd == "audit-gaps":
        sql = """
            SELECT target_id, target_kind, subsystem, overall_level, logic_review_level,
                   is_stale, gap_priority_score, gap_reasons_json, related_findings_json
            FROM audit_coverage
            WHERE logic_review_level < 3 OR is_stale = 1
        """
        params = []
        if args.subsystem:
            sql += " AND subsystem = ?"
            params.append(args.subsystem)
        if args.kind:
            sql += " AND target_kind = ?"
            params.append(args.kind)
        sql += " ORDER BY gap_priority_score DESC, target_id LIMIT ?"
        params.append(args.limit)
        out = []
        for r in conn.execute(sql, params):
            d = dict(r)
            d["gap_reasons"] = json.loads(d.pop("gap_reasons_json"))
            d["related_findings"] = json.loads(d.pop("related_findings_json"))
            out.append(d)
        return out

    if cmd == "findings":
        sql = "SELECT id, audit_source, severity, reported_status, verification_state, subsystem, title, affected_files_json, repair_tasks_json FROM audit_findings WHERE 1=1"
        params = []
        if args.subsystem:
            sql += " AND (subsystem = ? OR affected_files_json LIKE ?)"
            params.extend([args.subsystem, f"%{args.subsystem}%"])
        if args.status:
            sql += " AND reported_status = ?"
            params.append(args.status)
        sql += " ORDER BY audit_source, id"
        return [dict(r) for r in conn.execute(sql, params).fetchall()]

    if cmd == "record-review":
        now_iso = datetime.now(timezone.utc).isoformat()
        conn.execute(
            """
            UPDATE audit_coverage
            SET overall_level = MAX(overall_level, ?),
                logic_review_level = ?,
                review_method = ?,
                reviewer = ?,
                reviewed_at = ?,
                reviewed_commit = ?,
                is_stale = 0,
                evidence = ?
            WHERE target_id = ?
            """,
            (args.level, args.level, args.method, args.reviewer, now_iso, args.commit, args.evidence, args.target_id),
        )
        conn.commit()
        return {"updated": conn.total_changes, "target_id": args.target_id, "level": args.level}

    if cmd == "search":
        tokens = [t.strip() for t in args.query.replace('"', " ").replace("'", " ").split() if len(t.strip()) >= 2]
        fts_q = " OR ".join(f'"{t}"*' for t in tokens)
        if not fts_q:
            return []
        rows = conn.execute(
            """
            SELECT entity_id, entity_kind, subsystem, title, snippet(search_fts, 4, '[', ']', '...', 18) AS snippet
            FROM search_fts
            WHERE search_fts MATCH ?
            ORDER BY bm25(search_fts)
            LIMIT ?
            """,
            (fts_q, args.limit),
        ).fetchall()
        return [dict(r) for r in rows]

    raise ValueError(f"Unknown command: {cmd}")


def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Query the Qwen Collective Codebase Intelligence System (CIS).")
    p.add_argument("--json", action="store_true", help="Emit JSON output.")
    p.add_argument("--db-path", type=Path, default=DEFAULT_DB_PATH)
    p.add_argument("--data-dir", type=Path, default=DATA_DIR)
    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("list-subsystems")

    sp = sub.add_parser("list-files")
    sp.add_argument("--subsystem", default=None)
    sp.add_argument("--git-state", default=None)
    sp.add_argument("--file-type", default=None)
    sp.add_argument("--limit", type=int, default=100)

    sub.add_parser("list-entrypoints")

    sp = sub.add_parser("list-unindexed")
    sp.add_argument("--limit", type=int, default=100)

    for s_cmd in ("symbol", "callers", "callees", "references"):
        sp = sub.add_parser(s_cmd)
        sp.add_argument("query")
        sp.add_argument("--limit", type=int, default=40)

    sp = sub.add_parser("unused-candidates")
    sp.add_argument("--subsystem", default=None)
    sp.add_argument("--limit", type=int, default=60)

    sp = sub.add_parser("routes")
    sp.add_argument("--method", default=None)
    sp.add_argument("--app", default=None)
    sp.add_argument("--authorization", default=None)
    sp.add_argument("--limit", type=int, default=300)

    sp = sub.add_parser("route")
    sp.add_argument("path_query")

    sub.add_parser("features")

    for f_cmd in ("feature", "trace-feature"):
        sp = sub.add_parser(f_cmd)
        sp.add_argument("query")

    sp = sub.add_parser("tables")
    sp.add_argument("--store", default=None)

    sp = sub.add_parser("table")
    sp.add_argument("name")

    sp = sub.add_parser("table-consumers")
    sp.add_argument("name")
    sp.add_argument("--limit", type=int, default=60)

    for d_cmd in ("dependencies", "dependents", "impact"):
        sp = sub.add_parser(d_cmd)
        sp.add_argument("target")

    sp = sub.add_parser("history")
    sp.add_argument("path_or_query")
    sp.add_argument("--limit", type=int, default=25)

    sp = sub.add_parser("recent-changes")
    sp.add_argument("filter", nargs="?", default="")
    sp.add_argument("--limit", type=int, default=25)

    sp = sub.add_parser("cochanges")
    sp.add_argument("file", nargs="?", default=None)
    sp.add_argument("--limit", type=int, default=30)

    sp = sub.add_parser("concurrency")
    sp.add_argument("--subsystem", default=None)
    sp.add_argument("--kind", default=None)
    sp.add_argument("--limit", type=int, default=60)

    sp = sub.add_parser("audit-coverage")
    sp.add_argument("--subsystem", default=None)

    sp = sub.add_parser("audit-gaps")
    sp.add_argument("--subsystem", default=None)
    sp.add_argument("--kind", default="file")
    sp.add_argument("--limit", type=int, default=30)

    sp = sub.add_parser("findings")
    sp.add_argument("--subsystem", default=None)
    sp.add_argument("--status", default=None)

    sp = sub.add_parser("record-review")
    sp.add_argument("target_id")
    sp.add_argument("--level", type=int, required=True)
    sp.add_argument("--reviewer", required=True)
    sp.add_argument("--commit", required=True)
    sp.add_argument("--method", default="manual_agent_logic_review")
    sp.add_argument("--evidence", required=True)

    sp = sub.add_parser("search")
    sp.add_argument("query")
    sp.add_argument("--limit", type=int, default=25)

    return p


def main() -> None:
    parser = build_arg_parser()
    args = parser.parse_args()
    conn = ensure_query_db(db_path=args.db_path, data_dir=args.data_dir)
    try:
        res = execute_query(conn, args)
        _print_result(res, as_json=args.json)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
