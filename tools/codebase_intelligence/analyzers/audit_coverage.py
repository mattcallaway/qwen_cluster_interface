"""Batch 7B — Multi-Dimension Audit Coverage Ledger (Levels 0..5) & Explainable Gap Priority Ranker."""
from __future__ import annotations

import json
import sqlite3
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

# Files that received explicit manual line-by-line logic review during the 2026-12-08 audit (Level 3)
# or explicit Batch 1 repair + regression test verification on 2026-12-08 (Level 5 for the repaired behavior).
# Everything else is NEVER promoted above Level 2 (static tool scan) or Level 1 (structural AST index)!
BATCH1_REPAIRED_AND_VERIFIED_FILES: Dict[str, Tuple[str, str]] = {
    "app/services/metrics.py": ("72bd6c6", "Batch 1 RT-B1 (AUD-0001) manual review + 34 passing metric provenance tests."),
    "app/routes/work.py": ("72bd6c6", "Batch 1 RT-B3 (AUD-0019/AUD-0020) manual review + multipart error & rollback regression tests."),
    "app/services/orchestration/file_ingestion.py": ("72bd6c6", "Increment 24 + Batch 1 RT-E3 (AUD-0018) manual review & FTS scoping tests; AUD-0016/0017 remain open."),
    "app/services/orchestration/standing_watch.py": ("72bd6c6", "Batch 1 RT-D5 (AUD-0015) defusedxml feed parser manual review + regression tests."),
    "app/templates/chat.html": ("72bd6c6", "Batch 1 RT-A4 (AUD-0038) innerHTML escaping manual review + JS syntax & XSS tests."),
    "app/templates/observatory.html": ("72bd6c6", "Batch 1 RT-A4 (AUD-0038) innerHTML escaping & dataset attribute manual review + tests."),
}

PRIOR_AUDIT_MANUALLY_SAMPLED_FILES: Set[str] = {
    "app/main.py",
    "app/auth.py",
    "app/config.py",
    "app/database.py",
    "app/migrations.py",
    "app/routes/auth.py",
    "app/routes/files.py",
    "app/routes/orchestration.py",
    "app/routes/worker.py",
    "app/services/upload_security.py",
    "app/services/hardware_probe.py",
    "app/services/knowledge_store.py",
    "app/services/deliverables.py",
    "app/services/orchestration/evaluator.py",
    "app/services/orchestration/protected_repo_verifier.py",
    "app/services/orchestration/work_mode.py",
    "app/services/orchestration/compositional_dag.py",
    "qc_gpu_worker/daemon.py",
    "vps_agent/capabilities.py",
    "worker/vps_worker.py",
}


def run_audit_coverage_builder(conn: sqlite3.Connection, repo_root: Path, head_sha: str) -> Dict[str, int]:
    # Preserve any pre-existing manual L3+ records if they were added by later deep-audit agents
    preserved_manual: Dict[str, sqlite3.Row] = {}
    for row in conn.execute("SELECT * FROM audit_coverage WHERE reviewer NOT LIKE 'cis_indexer%' AND logic_review_level >= 3"):
        preserved_manual[row["target_id"]] = row

    # Load durable git-tracked manual review ledger when present (`docs/codebase-intelligence/data/manual_reviews.json`)
    ledger_files: Dict[str, Dict[str, Any]] = {}
    ledger_routes_default: Dict[str, Any] = {}
    ledger_routes: Dict[str, Dict[str, Any]] = {}
    ledger_features: Dict[str, Dict[str, Any]] = {}
    ledger_path = repo_root / "docs" / "codebase-intelligence" / "data" / "manual_reviews.json"
    if ledger_path.is_file():
        try:
            ldoc = json.loads(ledger_path.read_text(encoding="utf-8-sig"))
            ledger_files = ldoc.get("files") or {}
            ledger_routes_default = ldoc.get("routes_all") or {}
            ledger_routes = ldoc.get("routes") or {}
            ledger_features = ldoc.get("features") or {}
        except Exception:
            pass

    conn.execute("DELETE FROM audit_coverage")
    now_iso = datetime.now(timezone.utc).isoformat()

    # Determine which files received static lint/security tool scans in the 2026-12 audit (`ruff`/`bandit`/`radon`)
    static_scanned_prefixes = ("app/", "vps_agent/", "qc_gpu_worker/", "worker/")

    # Precompute metrics per file for explainable gap ranking
    dependents_count: Dict[str, int] = defaultdict(int)
    for r in conn.execute("SELECT resolved_file, COUNT(DISTINCT source_file) AS c FROM imports WHERE resolved_file IS NOT NULL GROUP BY resolved_file"):
        dependents_count[r["resolved_file"]] = int(r["c"])

    write_ops_by_file: Dict[str, int] = defaultdict(int)
    read_ops_by_file: Dict[str, int] = defaultdict(int)
    for r in conn.execute("SELECT file, operation, COUNT(*) AS c FROM data_access GROUP BY file, operation"):
        if r["operation"] in ("INSERT", "UPDATE", "DELETE"):
            write_ops_by_file[r["file"]] += int(r["c"])
        elif r["operation"] in ("SELECT", "FTS_MATCH"):
            read_ops_by_file[r["file"]] += int(r["c"])

    max_cc_by_file: Dict[str, int] = defaultdict(int)
    side_effects_by_file: Dict[str, Set[str]] = defaultdict(set)
    for r in conn.execute("SELECT file, complexity, side_effects_json FROM symbols"):
        if r["complexity"] > max_cc_by_file[r["file"]]:
            max_cc_by_file[r["file"]] = int(r["complexity"])
        for se in json.loads(r["side_effects_json"] or "[]"):
            side_effects_by_file[r["file"]].add(se)

    conc_by_file: Dict[str, int] = defaultdict(int)
    for r in conn.execute("SELECT file, COUNT(*) AS c FROM concurrency_primitives GROUP BY file"):
        conc_by_file[r["file"]] = int(r["c"])

    routes_by_file: Dict[str, int] = defaultdict(int)
    for r in conn.execute("SELECT file, COUNT(*) AS c FROM routes GROUP BY file"):
        routes_by_file[r["file"]] = int(r["c"])

    open_findings_by_file: Dict[str, List[str]] = defaultdict(list)
    all_findings_by_file: Dict[str, List[str]] = defaultdict(list)
    for af in conn.execute("SELECT id, reported_status, affected_files_json FROM audit_findings"):
        for fp in json.loads(af["affected_files_json"] or "[]"):
            all_findings_by_file[fp].append(f"{af['id']}:{af['reported_status']}")
            if af["reported_status"] in ("open", "partial_open", "partially_fixed"):
                open_findings_by_file[fp].append(af["id"])

    cfg_by_file: Dict[str, int] = defaultdict(int)
    for e in conn.execute("SELECT evidence_file, COUNT(*) AS c FROM edges WHERE relationship = 'READS_CONFIG' GROUP BY evidence_file"):
        cfg_by_file[e["evidence_file"]] = int(e["c"])

    rows: List[Tuple[Any, ...]] = []

    # 1. File-level coverage ledger across active first-party non-test files
    prod_files = conn.execute(
        """
        SELECT path, content_hash, language, subsystem, file_type, index_status, coverage_pct, commit_touch_count, last_modified_commit
        FROM files
        WHERE is_first_party_active = 1
          AND path NOT LIKE 'tests/%'
          AND path NOT LIKE 'docs/%'
          AND path NOT LIKE 'audit_evidence/%'
          AND file_type NOT IN ('documentation', 'vendored_frontend')
        ORDER BY path
        """
    ).fetchall()

    for f in prod_files:
        fp = f["path"]
        tid = f"file:{fp}"
        if tid in preserved_manual and fp not in ledger_files:
            pm = preserved_manual[tid]
            is_stale = 1 if (f["last_modified_commit"] and pm["reviewed_commit"] and not pm["reviewed_commit"].startswith(f["last_modified_commit"])) else int(pm["is_stale"])
            rows.append((
                pm["target_id"], pm["target_kind"], pm["target_path"], pm["subsystem"],
                pm["overall_level"], pm["structural_level"], pm["static_diag_level"], pm["logic_review_level"],
                pm["route_auth_level"], pm["feature_trace_level"], pm["test_level"], pm["config_level"],
                pm["data_flow_level"], pm["concurrency_level"], pm["security_level"],
                pm["review_method"], pm["reviewer"], pm["reviewed_at"], pm["reviewed_commit"],
                is_stale, pm["gap_priority_score"], pm["gap_reasons_json"], pm["evidence"],
                pm["related_findings_json"], pm["unresolved_questions_json"],
            ))
            continue

        struct_lvl = 1 if f["index_status"] == "complete" else 0
        static_lvl = 2 if (f["language"] == "python" and fp.startswith(static_scanned_prefixes)) else struct_lvl
        logic_lvl = 0
        sec_lvl = 1 if static_lvl == 2 else 0
        conc_override = None
        data_override = None
        route_override = None
        feat_override = None
        reviewer = "cis_indexer_v1"
        rev_commit = head_sha[:12]
        rev_at = now_iso
        method = "deterministic_ast_index"
        evidence = "CIS structural AST + dependency/SQL/config extraction."
        is_stale_file = 0

        if fp in ledger_files:
            lf = ledger_files[fp]
            logic_lvl = int(lf.get("logic_review_level", 4))
            sec_lvl = int(lf.get("security_level", max(3, logic_lvl)))
            conc_override = lf.get("concurrency_level")
            data_override = lf.get("data_flow_level")
            route_override = lf.get("route_auth_level")
            feat_override = lf.get("feature_trace_level")
            reviewer = str(lf.get("reviewer") or "cis_deep_audit_2026_12_08")
            rev_commit = str(lf.get("reviewed_commit") or head_sha[:12])
            rev_at = str(lf.get("reviewed_at") or now_iso)
            method = str(lf.get("review_method") or "cis_guided_line_by_line_deep_audit")
            evidence = str(lf.get("evidence") or "Substantive line-by-line logic, contract, data-flow, concurrency, and security review.")
            if lf.get("reviewed_sha256") and f["content_hash"] and lf["reviewed_sha256"] != f["content_hash"]:
                is_stale_file = 1
        elif fp in BATCH1_REPAIRED_AND_VERIFIED_FILES:
            b_sha, b_ev = BATCH1_REPAIRED_AND_VERIFIED_FILES[fp]
            logic_lvl = 3
            sec_lvl = 3
            reviewer = "audit_and_batch1_repair_2026_12_08"
            rev_commit = b_sha
            method = "targeted_manual_review_and_regression_test"
            evidence = b_ev
        elif fp in PRIOR_AUDIT_MANUALLY_SAMPLED_FILES:
            logic_lvl = 3
            sec_lvl = 3
            reviewer = "code_audit_2026_12_08"
            rev_commit = "05ad988"
            method = "partial_depth_manual_audit_inspection"
            evidence = "Manually inspected during 2026-12-08 codebase audit (~8% manual sample)."

        cov_pct = f["coverage_pct"]
        test_lvl = 5 if (logic_lvl >= 5 or (cov_pct is not None and cov_pct >= 80.0 and fp in BATCH1_REPAIRED_AND_VERIFIED_FILES)) else (2 if (cov_pct is not None and cov_pct >= 50.0) else (1 if cov_pct is not None and cov_pct > 0 else 0))
        route_lvl = int(route_override) if route_override is not None else ((3 if logic_lvl >= 3 else 2) if routes_by_file[fp] > 0 else 0)
        data_lvl = int(data_override) if data_override is not None else ((3 if logic_lvl >= 3 else 2) if (write_ops_by_file[fp] + read_ops_by_file[fp]) > 0 else 1)
        cfg_lvl = (3 if logic_lvl >= 3 else 2) if cfg_by_file[fp] > 0 else 1
        conc_lvl = int(conc_override) if conc_override is not None else ((3 if logic_lvl >= 3 else 1) if conc_by_file[fp] > 0 else 0)
        feat_lvl = int(feat_override) if feat_override is not None else (3 if logic_lvl >= 3 else 1)

        # Overall level reflects true review depth: never exceeds 2 unless logic_lvl >= 3!
        overall = max(struct_lvl, static_lvl) if logic_lvl < 3 else max(logic_lvl, 4 if test_lvl >= 5 else 3)

        # Explainable Gap Priority Score
        score = 0.0
        reasons: List[str] = []
        if logic_lvl < 3:
            score += 25.0
            reasons.append("+25: No manual logic review recorded (only structural/static indexing)")
        se = side_effects_by_file[fp]
        if routes_by_file[fp] > 0 or ("ssh_network" in se) or ("http_client" in se) or ("subprocess" in se):
            score += 15.0
            reasons.append(f"+15: Runtime I/O or network boundary (routes={routes_by_file[fp]}, side_effects={sorted(se)})")
        deps = dependents_count[fp]
        if deps > 0:
            pts = float(min(20, deps * 2))
            score += pts
            reasons.append(f"+{pts:.0f}: Imported by {deps} dependent module(s)")
        writes = write_ops_by_file[fp]
        if writes > 0:
            pts = float(min(15, writes * 3))
            score += pts
            reasons.append(f"+{pts:.0f}: Performs {writes} SQL write query site(s)")
        mcc = max_cc_by_file[fp]
        if mcc >= 25:
            score += 15.0
            reasons.append(f"+15: High max symbol cyclomatic complexity (CC={mcc})")
        elif mcc >= 12:
            score += 8.0
            reasons.append(f"+8: Moderate-high max symbol cyclomatic complexity (CC={mcc})")
        if conc_by_file[fp] > 0 and conc_lvl < 3:
            score += 12.0
            reasons.append(f"+12: Contains {conc_by_file[fp]} unreviewed concurrency/lock/process primitive(s)")
        if f["commit_touch_count"] >= 10:
            score += 8.0
            reasons.append(f"+8: High historical change churn ({f['commit_touch_count']} commits)")
        if open_findings_by_file[fp]:
            score += 15.0
            reasons.append(f"+15: Has open audit finding(s): {', '.join(open_findings_by_file[fp])}")
        if cov_pct is None or cov_pct < 50.0:
            score += 10.0
            cov_s = f"{cov_pct:.0f}%" if cov_pct is not None else "unmeasured"
            reasons.append(f"+10: Low or unmeasured statement test coverage ({cov_s})")

        rows.append((
            tid, "file", fp, f["subsystem"],
            overall, struct_lvl, static_lvl, logic_lvl,
            route_lvl, feat_lvl, test_lvl, cfg_lvl, data_lvl, conc_lvl, sec_lvl,
            method, reviewer, rev_at, rev_commit,
            is_stale_file, round(score, 1), json.dumps(reasons), evidence,
            json.dumps(all_findings_by_file[fp]), "[]",
        ))

    # 2. Route-level authorization audit coverage entries
    route_findings_map: Dict[str, List[str]] = defaultdict(list)
    for af in conn.execute("SELECT id, reported_status, affected_routes_json FROM audit_findings"):
        for r_id in json.loads(af["affected_routes_json"] or "[]"):
            route_findings_map[r_id].append(f"{af['id']}:{af['reported_status']}")

    for rt in conn.execute("SELECT id, app_id, method, path, file, authentication, csrf, security_chain_complete, tests_json FROM routes"):
        tid = rt["id"]
        tests = json.loads(rt["tests_json"] or "[]")
        is_mut = rt["method"] in ("POST", "PUT", "DELETE", "PATCH")
        rl = ledger_routes.get(tid) or ledger_routes_default
        if rl:
            r_logic = int(rl.get("logic_review_level", 3))
            auth_lvl = int(rl.get("route_auth_level", 3))
            sec_lvl_rt = int(rl.get("security_level", 3))
            test_lvl = 2 if tests else 0
            r_overall = max(3, r_logic)
            r_method = str(rl.get("review_method") or "endpoint_authorization_and_csrf_matrix_review")
            r_reviewer = str(rl.get("reviewer") or "cis_deep_audit_2026_12_08")
            r_at = str(rl.get("reviewed_at") or now_iso)
            r_commit = str(rl.get("reviewed_commit") or head_sha[:12])
            score = 0.0
            reasons = []
            if not tests:
                score += 10.0
                reasons.append("+10: No direct HTTP route test call linked statically")
            if route_findings_map.get(tid):
                score += 15.0
                reasons.append(f"+15: Linked to audit finding(s): {', '.join(route_findings_map[tid])}")
            r_ev = str(rl.get("evidence") or f"Endpoint auth/CSRF/IDOR matrix verified (auth={rt['authentication']}, csrf={rt['csrf']})")
            rows.append((
                tid, "route", f"{rt['method']} {rt['path']}", rt["app_id"],
                r_overall, 1, 2, r_logic, auth_lvl, 3, test_lvl, 2, 2, 2, sec_lvl_rt,
                r_method, r_reviewer, r_at, r_commit,
                0, round(score, 1), json.dumps(reasons),
                r_ev, json.dumps(route_findings_map.get(tid, [])), "[]",
            ))
            continue

        auth_lvl = 2 if rt["security_chain_complete"] == 1 else 1
        test_lvl = 2 if tests else 0
        score = 20.0
        reasons = ["+20: Route authorization chain extracted statically (L2), awaiting human/agent endpoint authorization review (L3)"]
        if is_mut:
            score += 12.0
            reasons.append(f"+12: State-mutating {rt['method']} endpoint")
        if rt["security_chain_complete"] == 0 or "unauthenticated" in rt["authentication"]:
            score += 18.0
            reasons.append(f"+18: Unauthenticated or incomplete static security chain ({rt['authentication']})")
        if not tests:
            score += 10.0
            reasons.append("+10: No direct HTTP route test call linked statically")

        rows.append((
            tid, "route", f"{rt['method']} {rt['path']}", rt["app_id"],
            2, 1, 2, 0, auth_lvl, 1, test_lvl, 1, 1, 0, auth_lvl,
            "static_route_security_extractor", "cis_indexer_v1", now_iso, head_sha[:12],
            0, round(score, 1), json.dumps(reasons),
            f"Static auth={rt['authentication']}, csrf={rt['csrf']}", "[]", "[]",
        ))

    # 3. Feature-level trace coverage entries
    for ft in conn.execute("SELECT id, name, subsystem, verification_status, audit_findings_json, unresolved_questions_json FROM features"):
        tid = f"feature:{ft['id']}"
        unres = json.loads(ft["unresolved_questions_json"] or "[]")
        fnds = json.loads(ft["audit_findings_json"] or "[]")
        t_lvl = 3 if ft["verification_status"].startswith("verified_by_tests") else 2
        fl = ledger_features.get(tid) or ledger_features.get(ft["id"])
        if fl:
            f_logic = int(fl.get("logic_review_level", 4))
            f_trace = int(fl.get("feature_trace_level", 4))
            f_overall = max(f_logic, f_trace)
            extra_fnds = sorted(set(fnds + list(fl.get("finding_ids") or [])))
            score = (15.0 if unres else 0.0) + (10.0 if "partially_verified" in ft["verification_status"] else 0.0)
            reasons = []
            if unres:
                reasons.append(f"+15: Has {len(unres)} recorded open question(s)/known gap(s)")
            if "partially_verified" in ft["verification_status"]:
                reasons.append("+10: Linked test suite currently has mixed passing/failing tests")
            rows.append((
                tid, "feature", ft["name"], ft["subsystem"],
                f_overall, 1, 2, f_logic, 3, f_trace, t_lvl, 3, 3, 3, 3,
                str(fl.get("review_method") or "end_to_end_cis_feature_execution_trace"),
                str(fl.get("reviewer") or "cis_deep_audit_2026_12_08"),
                str(fl.get("reviewed_at") or now_iso),
                str(fl.get("reviewed_commit") or head_sha[:12]),
                0, round(score, 1), json.dumps(reasons),
                str(fl.get("evidence") or ft["verification_status"]),
                json.dumps(extra_fnds), json.dumps(unres),
            ))
            continue

        score = 15.0 + (15.0 if unres else 0.0) + (10.0 if "partially_verified" in ft["verification_status"] else 0.0)
        reasons = ["+15: Feature mapped structurally from routes/services/SQL; end-to-end invariant review still worthwhile"]
        if unres:
            reasons.append(f"+15: Has {len(unres)} recorded open question(s)/known gap(s)")
        if "partially_verified" in ft["verification_status"]:
            reasons.append("+10: Linked test suite currently has mixed passing/failing tests")
        rows.append((
            tid, "feature", ft["name"], ft["subsystem"],
            2, 1, 2, 0, 2, 2, t_lvl, 2, 2, 1, 2,
            "cis_feature_atlas_linker", "cis_indexer_v1", now_iso, head_sha[:12],
            0, round(score, 1), json.dumps(reasons),
            ft["verification_status"], json.dumps(fnds), json.dumps(unres),
        ))

    conn.executemany(
        """
        INSERT INTO audit_coverage (
            target_id, target_kind, target_path, subsystem,
            overall_level, structural_level, static_diag_level, logic_review_level,
            route_auth_level, feature_trace_level, test_level, config_level,
            data_flow_level, concurrency_level, security_level,
            review_method, reviewer, reviewed_at, reviewed_commit,
            is_stale, gap_priority_score, gap_reasons_json, evidence,
            related_findings_json, unresolved_questions_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )
    conn.commit()

    file_l3 = sum(1 for r in rows if r[1] == "file" and r[7] >= 3)
    file_unreviewed = sum(1 for r in rows if r[1] == "file" and r[7] < 3)
    return {
        "coverage_records_total": len(rows),
        "files_logic_reviewed_L3_plus": file_l3,
        "files_awaiting_logic_review": file_unreviewed,
        "routes_tracked_for_auth_audit": sum(1 for r in rows if r[1] == "route"),
        "features_tracked": sum(1 for r in rows if r[1] == "feature"),
    }
