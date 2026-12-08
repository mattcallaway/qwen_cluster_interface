"""Batch 5B — Evidence-Backed Feature & User Workflow Atlas Builder."""
from __future__ import annotations

import json
import sqlite3
from collections import defaultdict
from typing import Any, Dict, List, Set, Tuple

# Canonical feature definitions mapped to concrete repository route prefixes, service path prefixes, and templates.
# Every linked route, service, template, table, test, and finding is queried from the extracted SQLite facts!
FEATURE_SPECS: List[Dict[str, Any]] = [
    {
        "id": "auth-and-session-security",
        "name": "Authentication, Session Cookies, CSRF & Login Rate Limiting",
        "subsystem": "auth_security",
        "purpose": "Admin PBKDF2 login, HMAC-signed `qc_session` cookie issuance, deterministic session-bound CSRF verification, and SQLite-persisted IP/account brute-force lockout.",
        "route_prefixes": ["/auth"],
        "file_prefixes": ["app/auth.py", "app/routes/auth.py", "app/templates/login.html"],
        "config_keys": ["QC_SECRET_KEY", "QC_ADMIN_PASSWORD", "QC_SESSION_EXPIRE_HOURS", "QC_ENV"],
        "trace_kind": "sync_ui",
        "unresolved": ["Session tokens are stateless HMAC strings; `/auth/logout` clears the browser cookie without server-side revocation (`AUD-0006`)."],
    },
    {
        "id": "fleet-machines-and-infrastructure",
        "name": "Machine Fleet Registry, SSH Hardware Probes & Infrastructure Topology",
        "subsystem": "machines_infrastructure",
        "purpose": "Registers cluster machines (Windows coordinator, Linux VPS, qwen-laptop), runs SSH/local hardware & runtime probes with `known_hosts` verification, and tracks node roles and audit logs.",
        "route_prefixes": ["/machines", "/infrastructure", "/api/v1/infrastructure", "/api/v1/machines"],
        "file_prefixes": ["app/routes/machines.py", "app/routes/infrastructure.py", "app/services/hardware_probe.py", "app/services/machines.py", "app/services/infrastructure.py", "app/templates/machines/", "app/templates/infrastructure/"],
        "config_keys": ["QC_KNOWN_HOSTS_PATH"],
        "trace_kind": "sync_ui",
        "unresolved": [],
    },
    {
        "id": "inference-routing-and-chat",
        "name": "Tiered Inference Backend Routing, Distributed RPC Groups & Deliberate Chat",
        "subsystem": "inference_routing",
        "purpose": "Manages `llama.cpp` / Ollama inference endpoints, distributed RPC groups, benchmark capture, and multi-session operator chat with project context packet injection.",
        "route_prefixes": ["/inference", "/chat", "/api/v1/chat", "/api/v1/inference"],
        "file_prefixes": ["app/routes/inference.py", "app/routes/chat.py", "app/services/inference.py", "app/services/chat", "app/services/orchestration/model_router.py", "app/templates/inference/", "app/templates/chat.html"],
        "config_keys": [],
        "trace_kind": "sync_ui",
        "unresolved": [],
    },
    {
        "id": "local-cuda-gpu-worker",
        "name": "Phase 4 Local CUDA GPU Worker (`qc_gpu_worker`) & 16-Token Radix KV Reuse",
        "subsystem": "qc_gpu_worker",
        "purpose": "First-party loopback FastAPI daemon (`127.0.0.1:8091`) supervising `llama-server.exe` (`8092`) in a Windows Job Object with adaptive GTX 1650 SUPER VRAM planning, 16-token Radix slot pinning, C++ JSON-schema grammar decoding, and sub-50ms hardware stream cancellation.",
        "route_prefixes": ["/v1/gpu/", "/v1/models", "/v1/chat/completions", "/v1/requests/", "/api/generate", "/api/tags", "/api/generation-status"],
        "file_prefixes": ["qc_gpu_worker/"],
        "config_keys": ["QC_GPU_WORKER_HOST", "QC_GPU_WORKER_PORT"],
        "trace_kind": "async_daemon",
        "unresolved": ["Mutating loopback endpoints `/v1/models/switch` and `/v1/requests/{id}/cancel` currently rely on `127.0.0.1` loopback binding without bearer auth (`AUD-0008`)."],
    },
    {
        "id": "paged-kv-and-pipeline-parallel",
        "name": "Paged KV Cache Allocator & Distributed Pipeline-Parallel Inference",
        "subsystem": "pipeline_parallel",
        "purpose": "Block-level Paged KV cache manager with Radix prefix sharing/eviction and multi-stage distributed pipeline-parallel layer scheduling across heterogeneous cluster nodes (Increment 17).",
        "route_prefixes": ["/api/v1/paged-kv", "/api/v1/pipeline"],
        "file_prefixes": ["app/services/paged_kv/", "app/services/pipeline_parallel/", "app/templates/inference/paged_kv_widget.html", "app/templates/inference/pipeline_widget.html"],
        "config_keys": [],
        "trace_kind": "async_daemon",
        "unresolved": ["Real-model PyTorch authority tests skip when optional `torch`/`transformers` ML stack is not installed (`requirements-ml.txt`); stage server bind policy flagged for review in `AUD-0022`."],
    },
    {
        "id": "knowledge-vault-and-epistemic-memory",
        "name": "Markdown Knowledge Vault, FTS5 Search, Promotions & Epistemic Memory",
        "subsystem": "knowledge_memory",
        "purpose": "Dual-layer knowledge architecture combining a git-friendly Markdown vault (`knowledge_fts`), structured SQLite knowledge records, contradiction tracking, project-to-collective promotions, and token-budgeted project context packets.",
        "route_prefixes": ["/knowledge", "/api/v1/knowledge"],
        "file_prefixes": ["app/routes/knowledge.py", "app/services/knowledge.py", "app/services/knowledge_meta.py", "app/services/knowledge_store.py", "app/services/context_packet.py", "app/templates/knowledge/"],
        "config_keys": ["QC_DATA_DIR"],
        "trace_kind": "sync_ui",
        "unresolved": ["`record_contradiction` is defined twice in `app/services/knowledge_store.py` (`AUD-0010`)."],
    },
    {
        "id": "projects-paths-metrics-and-learning",
        "name": "Project Intelligence: Projects, Paths, Stage Gates, Metrics, Proposals & Learning",
        "subsystem": "projects_tasks_metrics",
        "purpose": "Manages structured projects, competing execution paths (`ux_one_active_path_per_project`), stage-gate evaluations, immutable metric observations/forecasts with provenance verification, proposals, and post-execution learning.",
        "route_prefixes": ["/projects", "/api/v1/projects"],
        "file_prefixes": ["app/routes/projects.py", "app/services/projects.py", "app/services/metrics.py", "app/services/proposals.py", "app/services/learning.py", "app/templates/projects/"],
        "config_keys": [],
        "trace_kind": "sync_ui",
        "unresolved": ["Some legacy Milestone 2/5 deliverable tests fail because deliverable acceptance now strictly requires a verified backing artifact (`AUD-0033`)."],
    },
    {
        "id": "tasks-and-worker-lease-protocol",
        "name": "Pull-Based Worker Lease Protocol, Enrollment, Heartbeats & Execution Ledger",
        "subsystem": "worker_leases",
        "purpose": "Pull-based worker API (`/api/v1/worker/*`) enforcing single-use enrollment tokens, SHA-256 node bearer tokens, atomic SQLite task leasing, lease extension heartbeats, script-start authorization nonces, and idempotent result submission.",
        "route_prefixes": ["/tasks", "/api/v1/tasks", "/api/v1/worker"],
        "file_prefixes": ["app/routes/tasks.py", "app/routes/worker.py", "app/services/tasks.py", "app/services/worker.py", "app/templates/tasks/"],
        "config_keys": [],
        "trace_kind": "async_worker",
        "unresolved": [],
    },
    {
        "id": "vps-worker-agent-and-sandbox",
        "name": "Remote Pull Worker Daemon (`vps_agent`), Sandboxed Execution & Offline SQLite Buffer",
        "subsystem": "vps_agent",
        "purpose": "Standalone daemon (`python -m vps_agent`) running on remote Linux VPS and laptop nodes with `bwrap`/Linux & Windows Job Object process containment, signed script authorization, capability reporting, and SQLite offline submission buffering (`vps_agent/buffer.py`).",
        "route_prefixes": [],
        "file_prefixes": ["vps_agent/", "worker/vps_worker.py"],
        "config_keys": ["QC_CONTROLLER_URL", "QC_WORKER_TOKEN", "QC_AUTH_TOKEN", "QC_ALLOW_PUBLIC_BIND"],
        "trace_kind": "async_worker",
        "unresolved": ["`vps_agent/research_runtime/retrieval.py` is a generated mirror that was mutated as a side effect during full pytest runs (`AUD-0040`)."],
    },
    {
        "id": "autonomous-project-orchestrator",
        "name": "Autonomous Project Orchestrator, Task Graph Planner, Evaluator & Deliberate Loop",
        "subsystem": "orchestration",
        "purpose": "Plans, validates, schedules, dispatches, and evaluates multi-step project DAG runs with token-budgeted Qwen planning, `ActionRegistry` validation, human approval gates, provenance-bound native execution, and the Increment 18/19 Deliberate Task-Solving Loop.",
        "route_prefixes": ["/api/v1/projects/{project_id}/orchestration", "/orchestration"],
        "file_prefixes": [
            "app/routes/orchestration.py",
            "app/services/orchestration/engine.py",
            "app/services/orchestration/planner.py",
            "app/services/orchestration/task_graph.py",
            "app/services/orchestration/evaluator.py",
            "app/services/orchestration/deliberate_loop.py",
            "app/services/orchestration/working_memory.py",
            "app/static/js/orchestrator.js",
            "app/static/js/orchestrator_new.js",
        ],
        "config_keys": ["QC_ORCHESTRATOR_ENABLED"],
        "trace_kind": "async_worker",
        "unresolved": [
            "18 simulated-worker orchestrator tests fail `native_output_provenance` checks because the test `pump` harness does not mint lease/execution/artifact bindings (`AUD-0031`).",
            "17 evaluator tests expect `REJECTED`/`NEEDS_HUMAN_REVIEW`/`ACCEPTED` where `evaluator.py` returns `BLOCKED` (`AUD-0032` — owner decision pending).",
        ],
    },
    {
        "id": "autonomous-work-mode-compositional-dag",
        "name": "Autonomous Work Mode & Compositional Step-Block DAGs (Increment 20)",
        "subsystem": "work_mode",
        "purpose": "Goal-driven Work sessions (`/work`, `/api/v1/work/*`) compiling composable step blocks (web research, file ingestion/comparison, synthesis, verification) under tiered autonomy policies and workspace leases.",
        "route_prefixes": ["/work", "/api/v1/work"],
        "file_prefixes": ["app/routes/work.py", "app/services/orchestration/work_mode.py", "app/services/orchestration/compositional_dag.py", "app/templates/work/"],
        "config_keys": ["QC_ALLOWED_WORKSPACE_ROOTS"],
        "trace_kind": "sync_ui",
        "unresolved": [],
    },
    {
        "id": "standing-watches-and-feed-monitors",
        "name": "Configurable Standing Watches & Defused RSS/Atom/Web Change Monitors (Increment 21)",
        "subsystem": "standing_watch",
        "purpose": "Recurring watch definitions (`/watches`, `/api/v1/watches/*`) that poll HTTP pages and `defusedxml`-parsed RSS/Atom feeds under SSRF/DNS policy guards, computing semantic diffs and emitting alerts/artifacts.",
        "route_prefixes": ["/watches", "/api/v1/watches"],
        "file_prefixes": ["app/routes/watches.py", "app/services/orchestration/standing_watch.py", "vps_agent/standing_watch_probe.py", "app/templates/watches/"],
        "config_keys": [],
        "trace_kind": "async_worker",
        "unresolved": [],
    },
    {
        "id": "software-studio-and-mutation-verifier",
        "name": "Software Studio, Code Proposals & AST Mutation-Gated Protected Repo Verifier",
        "subsystem": "studio_verifier",
        "purpose": "Sandboxed code-change proposals (`/studio`, `/api/v1/studio/*`) verified against an isolated remote/local sandbox repository with AST mutation testing receipts before operator promotion.",
        "route_prefixes": ["/studio", "/api/v1/studio"],
        "file_prefixes": ["app/routes/studio.py", "app/services/orchestration/protected_repo_verifier.py", "app/services/orchestration/code_proposals.py", "app/templates/studio/"],
        "config_keys": ["QC_ALLOWED_WORKSPACE_ROOTS", "QC_KNOWN_HOSTS_PATH"],
        "trace_kind": "sync_ui",
        "unresolved": ["`protected_repo_verifier._ssh_client` currently uses `paramiko.AutoAddPolicy()` instead of `RejectPolicy` + `known_hosts` (`AUD-0002` HIGH — scheduled for `RT-A1`)."],
    },
    {
        "id": "multiformat-file-ingestion-and-comparison",
        "name": "Multi-Format File Upload, Structured Reader, FTS5 Search & Comparison (Increment 24)",
        "subsystem": "file_ingestion",
        "purpose": "Ingests `.csv`, `.tsv`, `.xlsx`, `.xls`, `.docx`, `.doc`, `.rtf`, `.odt`, `.pdf`, `.json`, `.jsonl`, `.yaml`, `.xml`, `.html`, `.md`, `.txt`, and source files with ASGI upload size limits, FTS5 passage indexing (`ingested_files_fts`), multi-file tabular/text comparison, working-memory epistemic binding, and Work Mode DAG blocks.",
        "route_prefixes": ["/files", "/api/v1/files"],
        "file_prefixes": ["app/routes/files.py", "app/services/orchestration/file_ingestion.py", "app/services/upload_security.py", "app/templates/files/"],
        "config_keys": ["QC_MAX_UPLOAD_BYTES"],
        "trace_kind": "sync_ui",
        "unresolved": [
            "Large tabular/document uploads (>2,500 rows, >40 sheets, >250 sections) truncate without an explicit user-visible truncation flag (`AUD-0016` / `RT-A3`).",
            "`.xlsx` date cells currently emit raw Excel serial numbers rather than ISO-8601 dates (`AUD-0017` / `RT-B2`).",
            "`pypdf` 6.21.1 in `.venv` has known upstream advisories (`AUD-0037` / `RT-A2`).",
        ],
    },
    {
        "id": "autonomous-web-research-and-citations",
        "name": "Autonomous Web Research, Multi-Provider Search, Crawling & Citation Verification",
        "subsystem": "research",
        "purpose": "Executes SSRF-guarded web search (DuckDuckGo, Brave, SearXNG, Serper, Tavily), HTML content extraction, source reliability scoring, research checkpoints, and citation-verified synthesis.",
        "route_prefixes": ["/research", "/api/v1/research"],
        "file_prefixes": ["app/routes/research.py", "app/services/research/", "app/services/orchestration/research_checkpoint.py", "app/templates/research/"],
        "config_keys": ["QC_BRAVE_API_KEY", "QC_SERPER_API_KEY", "QC_TAVILY_API_KEY", "QC_SEARXNG_URL"],
        "trace_kind": "async_worker",
        "unresolved": [],
    },
    {
        "id": "cas-artifacts-and-deliverables",
        "name": "Unified CAS Artifact Vault, Lineage & Verified Project Deliverables",
        "subsystem": "artifacts_deliverables",
        "purpose": "Stores immutable SHA-256 content-addressable blobs, versions, cross-project access grants, artifact lineage edges, and provenance-verified project deliverables.",
        "route_prefixes": ["/deliverables", "/api/v1/deliverables", "/api/v1/artifacts"],
        "file_prefixes": ["app/routes/deliverables.py", "app/services/deliverables.py", "app/services/artifacts/", "app/templates/deliverables/"],
        "config_keys": ["QC_DATA_DIR"],
        "trace_kind": "sync_ui",
        "unresolved": [],
    },
    {
        "id": "system-observatory-and-alerting",
        "name": "System Observatory Background Telemetry Collector, Rollups & Alerting",
        "subsystem": "observatory",
        "purpose": "Samples local and worker CPU/RAM/swap/disk/GPU/thermal/queue metrics in a background daemon thread, computes hourly/daily SQLite rollups, evaluates alert thresholds, and serves the `/observatory` dashboard.",
        "route_prefixes": ["/observatory", "/api/v1/observatory", "/api/v1/system"],
        "file_prefixes": ["app/routes/observatory.py", "app/services/observatory/", "app/templates/observatory.html"],
        "config_keys": [],
        "trace_kind": "async_daemon",
        "unresolved": [],
    },
    {
        "id": "operator-dashboard-settings-and-backups",
        "name": "Operator Dashboard, Runtime Health, Settings & Transactional SQLite Backups",
        "subsystem": "core_control_server",
        "purpose": "Serves `/`, `/health`, `/api/v1/health`, `/settings`, pure-Python Git HEAD revision reporting for `LocalSystem` Windows Services, and online SQLite backup/restore verification (`app/services/backup.py`).",
        "route_prefixes": ["/", "/health", "/api/v1/health", "/settings", "/api/v1/settings"],
        "file_prefixes": ["app/main.py", "app/routes/dashboard.py", "app/routes/settings.py", "app/services/backup.py", "app/templates/dashboard.html", "app/templates/settings.html", "app/templates/base.html"],
        "config_keys": ["QC_HOST", "QC_PORT", "QC_GIT_REVISION", "QC_CONFIG_FILE"],
        "trace_kind": "sync_ui",
        "unresolved": [],
    },
]


def run_feature_atlas_builder(conn: sqlite3.Connection) -> Dict[str, int]:
    conn.execute("DELETE FROM features")
    conn.execute("DELETE FROM edges WHERE relationship = 'IMPLEMENTS_FEATURE'")

    all_routes = conn.execute("SELECT id, app_id, method, path, file, authentication, handler_symbol_id, data_dependencies_json, tests_json FROM routes").fetchall()
    all_files = [r["path"] for r in conn.execute("SELECT path FROM files WHERE is_first_party_active = 1")]
    all_ui = conn.execute("SELECT id, template_file, element_kind, target_url, resolved_route_id FROM ui_interactions").fetchall()
    all_conc = conn.execute("SELECT file, line, primitive_kind, detail FROM concurrency_primitives").fetchall()
    all_cfgs = conn.execute("SELECT id, name FROM configurations").fetchall()
    all_findings = conn.execute("SELECT id, reported_status, affected_files_json, affected_routes_json FROM audit_findings").fetchall()
    all_tests = conn.execute("SELECT id, file, last_result, target_routes_json, target_symbols_json FROM tests_catalog").fetchall()

    sym_file_map = {r["id"]: r["file"] for r in conn.execute("SELECT id, file FROM symbols")}
    da_by_file: Dict[str, Set[str]] = defaultdict(set)
    for r in conn.execute("SELECT file, operation, table_name FROM data_access WHERE table_name != '<transaction>'"):
        da_by_file[r["file"]].add(f"{r['operation']}:{r['table_name']}")

    feature_rows: List[Tuple[Any, ...]] = []
    edge_rows: List[Tuple[Any, ...]] = []
    route_to_feat: Dict[str, str] = {}
    cfg_to_feats: Dict[str, Set[str]] = defaultdict(set)
    finding_to_feats: Dict[str, Set[str]] = defaultdict(set)
    test_to_feats: Dict[str, Set[str]] = defaultdict(set)

    for spec in FEATURE_SPECS:
        fid = spec["id"]
        f_prefixes: List[str] = spec["file_prefixes"]
        r_prefixes: List[str] = spec["route_prefixes"]

        def _matches_file(p: str) -> bool:
            return any(p == pref or p.startswith(pref) for pref in f_prefixes)

        matched_files = sorted(p for p in all_files if _matches_file(p))
        svc_files = [p for p in matched_files if p.endswith(".py") and not p.startswith(("app/templates/", "tests/"))]
        tpl_files = [p for p in matched_files if p.startswith("app/templates/") or p.endswith((".html", ".js"))]

        matched_routes = []
        for rt in all_routes:
            p = rt["path"]
            by_file = _matches_file(rt["file"])
            by_pref = any(
                (p == rp) if rp in ("/", "/health", "/api/v1/health") else (p == rp or p.startswith(rp.rstrip("/") + "/"))
                for rp in r_prefixes
            )
            if by_file or by_pref:
                matched_routes.append(rt)
                route_to_feat.setdefault(rt["id"], fid)

        # Tables touched by feature files or route data dependencies
        tables: Set[str] = set()
        for mf in matched_files:
            tables |= da_by_file.get(mf, set())
        for rt in matched_routes:
            for td in json.loads(rt["data_dependencies_json"] or "[]"):
                tables.add(td)

        # Background jobs / concurrency primitives
        bg_jobs = [
            f"{c['file']}:{c['line']} [{c['primitive_kind']}] {c['detail'][:90]}"
            for c in all_conc
            if _matches_file(c["file"]) and c["primitive_kind"] in ("background_thread", "asyncio_task", "subprocess_job", "worker_lease")
        ][:20]

        # Config flags
        cfg_ids: List[str] = []
        wanted_cfgs = set(spec["config_keys"])
        for c in all_cfgs:
            if c["name"] in wanted_cfgs:
                cfg_ids.append(c["id"])
                cfg_to_feats[c["id"]].add(fid)

        # Related tests (via route match or target symbol file match)
        rset = {rt["id"] for rt in matched_routes}
        fset = set(svc_files)
        rel_tests: List[str] = []
        passed_cnt = 0
        failed_cnt = 0
        for tst in all_tests:
            t_routes = set(json.loads(tst["target_routes_json"] or "[]"))
            t_syms = json.loads(tst["target_symbols_json"] or "[]")
            t_files = {sym_file_map.get(s, "") for s in t_syms}
            if (t_routes & rset) or (t_files & fset):
                rel_tests.append(tst["id"])
                test_to_feats[tst["id"]].add(fid)
                if tst["last_result"] == "passed":
                    passed_cnt += 1
                elif tst["last_result"] in ("failed", "error"):
                    failed_cnt += 1

        # Related prior audit findings
        rel_findings: List[str] = []
        for af in all_findings:
            af_files = set(json.loads(af["affected_files_json"] or "[]"))
            af_routes = set(json.loads(af["affected_routes_json"] or "[]"))
            if (af_files & set(matched_files)) or (af_routes & rset):
                rel_findings.append(f"{af['id']} ({af['reported_status']})")
                finding_to_feats[af["id"]].add(fid)

        # Update ui_interactions.feature_id
        for ui in all_ui:
            if _matches_file(ui["template_file"]) or (ui["resolved_route_id"] and ui["resolved_route_id"] in rset):
                conn.execute("UPDATE ui_interactions SET feature_id = ? WHERE id = ? AND feature_id IS NULL", (fid, ui["id"]))

        # Build evidence-backed end-to-end execution trace
        entrypoints: List[str] = []
        trace_steps: List[str] = []
        if matched_routes:
            sample_rt = matched_routes[0]
            entrypoints.extend([f"{rt['method']} {rt['path']} ({rt['app_id']})" for rt in matched_routes[:6]])
            if tpl_files:
                trace_steps.append(f"UI Template: {tpl_files[0]}")
            trace_steps.append(f"HTTP Route: {sample_rt['method']} {sample_rt['path']} -> {sample_rt['file']}")
            trace_steps.append(f"Auth Guard: {sample_rt['authentication']}")
        elif svc_files:
            entrypoints.append(f"Daemon / CLI Module: {svc_files[0]}")
            trace_steps.append(f"Daemon Entry: {svc_files[0]}")
        if svc_files:
            trace_steps.append(f"Core Service(s): {', '.join(svc_files[:4])}")
        if bg_jobs:
            trace_steps.append(f"Async/Background Primitive: {bg_jobs[0]}")
        if tables:
            trace_steps.append(f"SQLite Data Access: {', '.join(sorted(tables)[:6])}")

        if passed_cnt > 0 and failed_cnt == 0:
            ver_status = f"verified_by_tests ({passed_cnt} passing, 0 failing)"
        elif passed_cnt > 0 and failed_cnt > 0:
            ver_status = f"partially_verified_mixed_tests ({passed_cnt} passing, {failed_cnt} failing)"
        else:
            ver_status = "implemented_static_unverified"

        ext_svcs: List[str] = []
        if fid == "autonomous-web-research-and-citations":
            ext_svcs = ["DuckDuckGo HTML/API", "Brave Search API", "SearXNG", "Serper API", "Tavily API"]
        elif fid == "local-cuda-gpu-worker":
            ext_svcs = ["llama-server.exe (CUDA 12.4 on 127.0.0.1:8092)", "nvidia-smi"]
        elif fid in ("fleet-machines-and-infrastructure", "software-studio-and-mutation-verifier"):
            ext_svcs = ["Paramiko SSH / Tailscale nodes (qwen-laptop, VPS)"]

        feature_rows.append((
            fid,
            spec["name"],
            spec["subsystem"],
            spec["purpose"],
            json.dumps(entrypoints),
            json.dumps(tpl_files),
            json.dumps([rt["id"] for rt in matched_routes]),
            json.dumps(svc_files),
            json.dumps(sorted(tables)),
            json.dumps(bg_jobs),
            json.dumps(cfg_ids),
            json.dumps(ext_svcs),
            json.dumps(sorted(rel_tests)),
            json.dumps(sorted(rel_findings)),
            json.dumps(trace_steps),
            "confirmed",
            ver_status,
            json.dumps(spec["unresolved"]),
        ))

        for sf in svc_files:
            edge_rows.append((f"feature:{fid}", f"file:{sf}", "feature", "file", "IMPLEMENTS_FEATURE", "confirmed", sf, 1, spec["name"]))
        for rt in matched_routes:
            edge_rows.append((f"feature:{fid}", rt["id"], "feature", "route", "IMPLEMENTS_FEATURE", "confirmed", rt["file"], 1, spec["name"]))

    conn.executemany(
        """
        INSERT INTO features (
            id, name, subsystem, purpose, entrypoints_json, ui_templates_json,
            routes_json, services_json, tables_json, background_jobs_json,
            config_flags_json, external_services_json, tests_json,
            audit_findings_json, execution_trace_json, implementation_confidence,
            verification_status, unresolved_questions_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        feature_rows,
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

    for cid, fids in cfg_to_feats.items():
        conn.execute("UPDATE configurations SET affected_features_json = ? WHERE id = ?", (json.dumps(sorted(fids)), cid))
    for afid, fids in finding_to_feats.items():
        conn.execute("UPDATE audit_findings SET affected_features_json = ? WHERE id = ?", (json.dumps(sorted(fids)), afid))
    for tid, fids in test_to_feats.items():
        conn.execute("UPDATE tests_catalog SET target_features_json = ? WHERE id = ?", (json.dumps(sorted(fids)), tid))

    conn.commit()
    return {
        "features_mapped": len(feature_rows),
        "feature_implementation_edges": len(edge_rows),
        "routes_linked_to_features": len(route_to_feat),
        "tests_linked_to_features": len(test_to_feats),
    }
