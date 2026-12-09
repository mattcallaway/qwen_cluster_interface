"""Batch 1 — Complete repository filesystem inventory, untracked classification, and directory atlas."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import subprocess
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

LANGUAGE_BY_EXT: Dict[str, str] = {
    ".py": "python",
    ".html": "html_jinja2",
    ".js": "javascript",
    ".cjs": "javascript",
    ".mjs": "javascript",
    ".css": "css",
    ".sql": "sql",
    ".md": "markdown",
    ".json": "json",
    ".jsonl": "jsonl",
    ".ps1": "powershell",
    ".bat": "batch",
    ".cmd": "batch",
    ".sh": "shell",
    ".vbs": "vbscript",
    ".xml": "xml",
    ".ini": "ini",
    ".toml": "toml",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".service": "systemd_unit",
    ".txt": "text",
    ".example": "env_template",
    ".patch": "diff",
    ".diff": "diff",
    ".csv": "csv",
    ".png": "binary_image",
    ".jpg": "binary_image",
    ".jpeg": "binary_image",
    ".pdf": "binary_pdf",
    ".docx": "binary_docx",
    ".zip": "binary_archive",
}

BINARY_LANGUAGES: Set[str] = {"binary_image", "binary_pdf", "binary_docx", "binary_archive"}

SENSITIVE_BASENAMES: Set[str] = {
    ".env",
    "worker.env",
    "qwen-collective.env",
    "id_rsa",
    "id_ed25519",
}

SENSITIVE_EXTS: Set[str] = {".pem", ".key", ".pfx", ".p12", ".kdbx", ".db", ".sqlite", ".sqlite3"}

STAGING_PREFIXES: Tuple[str, ...] = (
    "tmp_rehearsal_staging/",
    "tmp_rc1_staging/",
    "tmp_rc1_staging_restore/",
    "tmp_rc4_live_research/",
)


def is_sensitive_path(rel_path: str) -> bool:
    p = Path(rel_path)
    name_low = p.name.lower()
    if name_low.endswith(".example"):
        return False
    if name_low in SENSITIVE_BASENAMES:
        return True
    if name_low.endswith(".env") or ".env." in name_low:
        return True
    if p.suffix.lower() in SENSITIVE_EXTS:
        return True
    return False


def infer_subsystem(rel_path: str) -> str:
    p = rel_path.replace("\\", "/")
    low = p.lower()
    if p.startswith(STAGING_PREFIXES):
        return "staging_snapshots"
    if p.startswith(("tools/codebase_intelligence/", "docs/codebase-intelligence/")):
        return "codebase_intelligence"
    if p.startswith("qc_gpu_worker/"):
        return "qc_gpu_worker"
    if p.startswith("vps_agent/"):
        return "vps_agent"
    if p.startswith("worker/"):
        return "legacy_vps_worker"
    if p.startswith("service/"):
        return "service_deployment"
    if p.startswith("tests/"):
        return "tests"
    if p.startswith("scratch/"):
        return "scratch_historical"
    if p.startswith("scripts/"):
        return "scripts_ops"
    if p.startswith(("docs/", "audit_evidence/", "artifacts/", "evidence/")):
        return "audit_and_docs"

    # Fine-grained subsystem classification inside app/
    if p.startswith("app/services/paged_kv/"):
        return "paged_kv"
    if p.startswith("app/services/pipeline_parallel/"):
        return "pipeline_parallel"
    if p.startswith("app/services/observatory/") or p in ("app/routes/observatory.py", "app/templates/observatory.html"):
        return "observatory"
    if p.startswith("app/services/research/") or p == "app/routes/research.py" or p.startswith("app/templates/research/"):
        return "research"
    if p.startswith("app/services/artifacts/") or "deliverable" in low or p in ("app/services/upload_security.py",):
        return "artifacts_deliverables"
    if "file_ingestion" in low or p == "app/routes/files.py" or p.startswith("app/templates/files/"):
        return "file_ingestion"
    if "standing_watch" in low or p == "app/routes/watches.py" or p.startswith("app/templates/watches/"):
        return "standing_watch"
    if "work_mode" in low or "compositional_dag" in low or p == "app/routes/work.py" or p.startswith("app/templates/work/"):
        return "work_mode"
    if "studio" in low or "protected_repo_verifier" in low or "code_proposals" in low or "mutation" in low:
        return "studio_verifier"
    if p.startswith("app/services/orchestration/") or p in ("app/routes/orchestration.py", "app/static/js/orchestrator.js", "app/static/js/orchestrator_new.js"):
        return "orchestration"
    if p in ("app/auth.py", "app/routes/auth.py", "app/templates/login.html"):
        return "auth_security"
    if "worker" in low and p.startswith("app/"):
        return "worker_leases"
    if any(k in low for k in ("knowledge", "context_packet", "epistemic", "learning")) and p.startswith("app/"):
        return "knowledge_memory"
    if any(k in low for k in ("inference", "chat", "model_router", "benchmark")) and p.startswith("app/"):
        return "inference_routing"
    if any(k in low for k in ("machine", "infrastructure", "hardware_probe", "ssh")) and p.startswith("app/"):
        return "machines_infrastructure"
    if any(k in low for k in ("project", "metric", "task")) and p.startswith("app/"):
        return "projects_tasks_metrics"
    if p.startswith(("app/templates/", "app/static/")) or p in ("app/routes/dashboard.py", "app/routes/settings.py"):
        return "web_ui"
    if p.startswith("app/"):
        return "core_control_server"
    if p.endswith(".md"):
        return "audit_and_docs"
    if p in ("requirements.txt", "requirements-ml.txt", "requirements-lock.txt", "pytest.ini", ".gitignore", ".env.example"):
        return "core_control_server"
    return "root_misc"


def classify_file_type(rel_path: str, language: str) -> str:
    p = rel_path.replace("\\", "/")
    name = Path(p).name
    if p == "app/migrations.py" or language == "sql":
        return "migration"
    if p.startswith("tests/") or (name.startswith("test_") and name.endswith(".py")):
        return "test"
    if p.startswith("app/templates/") or (language == "html_jinja2" and "templates/" in p):
        return "template"
    if p == "app/static/js/htmx.min.js":
        return "vendored_frontend"
    if p.startswith("app/static/"):
        return "frontend_asset"
    if p.startswith("vps_agent/research_runtime/") and name in ("retrieval.py", "runtime-manifest.json"):
        return "generated_mirror"
    if p.startswith("docs/codebase-intelligence/data/"):
        return "generated_cis_data"
    if p.startswith("docs/codebase-intelligence/") and p.endswith(".md"):
        return "generated_cis_doc"
    if p.startswith("service/") or name in (".env.example", "pytest.ini", ".gitignore", "requirements.txt", "requirements-ml.txt", "requirements-lock.txt"):
        return "configuration_deployment"
    if p.startswith(("scripts/", "tools/")) or language in ("powershell", "batch", "shell", "vbscript"):
        return "script_tooling"
    if p in ("app/main.py", "vps_agent/__main__.py", "qc_gpu_worker/__main__.py", "worker/vps_worker.py"):
        return "entrypoint"
    if p.startswith(("app/", "vps_agent/", "qc_gpu_worker/", "worker/")) and language == "python":
        return "source"
    if p.startswith("scratch/"):
        return "legacy_or_scratch"
    if p.startswith(STAGING_PREFIXES):
        return "staging_snapshot"
    if language in ("markdown", "binary_pdf", "binary_docx") or p.startswith("docs/"):
        return "documentation"
    if p.startswith(("audit_evidence/", "artifacts/", "evidence/")):
        return "audit_or_run_artifact"
    if language in ("json", "jsonl", "xml", "csv", "text"):
        return "data_or_evidence"
    return "other"


def classify_untracked_category(rel_path: str, file_type: str, is_sens: bool, git_state: str) -> Optional[str]:
    if git_state == "tracked":
        return None
    p = rel_path.replace("\\", "/")
    if is_sens:
        return "sensitive_or_local_only"
    if git_state == "ignored":
        if p.startswith((".venv", "__pycache__", ".pytest_cache")) or "/__pycache__" in p:
            return "generated_outputs"
        if p.startswith(("data", "dist")):
            return "sensitive_or_local_only"
        return "temporary_artifacts"
    if p.startswith(STAGING_PREFIXES):
        return "temporary_artifacts"
    if p.startswith(("app/", "vps_agent/", "qc_gpu_worker/", "worker/", "tools/codebase_intelligence/")):
        return "relevant_first_party_source"
    if p.startswith("tests/"):
        return "tests"
    if p.startswith("docs/codebase-intelligence/"):
        return "generated_outputs" if "/data/" in p else "documentation"
    if p.startswith(("artifacts/", "evidence/")):
        return "generated_outputs"
    if p.startswith("scratch/"):
        return "potentially_abandoned_code"
    if p.startswith("scripts/"):
        return "potentially_abandoned_code"
    if file_type == "test":
        return "tests"
    if file_type == "documentation" or p.endswith((".md", ".docx", ".pdf")):
        return "documentation"
    if p.endswith((".py", ".ps1", ".bat", ".sql", ".html", ".js")):
        return "potentially_abandoned_code"
    return "temporary_artifacts"


DIRECTORY_PURPOSES: Dict[str, Tuple[str, str]] = {
    "<root>": ("Root documentation, requirements manifests, pytest config, and untracked historical deliverables", "Mixed: 105+ tracked architecture/audit Markdown specs + core config manifests + untracked Oct 2026 deliverables"),
    "app": ("Primary Qwen Collective Control Server FastAPI package", "First-party production controller (`app.main:app` on port 8000)"),
    "app/routes": ("FastAPI APIRouter modules (19 routers covering UI pages, JSON APIs, and worker protocol)", "First-party HTTP surface"),
    "app/services": ("Core domain services (knowledge, metrics, worker leases, tasks, inference router, hardware probes, upload security)", "First-party business logic"),
    "app/services/orchestration": ("Autonomous Project Orchestrator, Deliberate Loop, Work Mode Compositional DAG, Standing Watch, File Ingestion, Studio Verifier", "First-party orchestration core (38 modules)"),
    "app/services/research": ("Autonomous Web Research pipeline, search, crawling, source verification, native retrieval, epistemic memory", "First-party research subsystem"),
    "app/services/research/providers": ("Pluggable search provider adapters (DuckDuckGo, Brave, SearXNG, Serper, Tavily)", "First-party external search integrations"),
    "app/services/observatory": ("System Observatory background telemetry collector, SQLite rollups, anomaly/threshold alerting", "First-party telemetry & health engine"),
    "app/services/artifacts": ("Content-addressable storage (CAS) blob vault, lineage, and transfer validation", "First-party artifact persistence"),
    "app/services/paged_kv": ("Paged KV cache allocator, Radix prefix tree, quantization, and eviction policy", "First-party KV memory management"),
    "app/services/pipeline_parallel": ("Distributed pipeline-parallel inference scheduler, transport, and stage runtime", "First-party distributed inference"),
    "app/templates": ("Jinja2 server-rendered HTML templates + HTMX/vanilla-JS UI views", "First-party web interface (36 templates)"),
    "app/static": ("Static CSS stylesheets, orchestrator frontend JS, and vendored htmx.min.js", "First-party + 1 vendored asset"),
    "vps_agent": ("Pull-based remote VPS/Laptop worker agent daemon, sandboxed executors, capabilities, and SQLite offline buffer", "First-party worker daemon (`python -m vps_agent`)"),
    "vps_agent/research_runtime": ("Self-contained research retrieval runtime mirror generated by scripts/build_retrieval_worker.py", "Generated first-party runtime mirror (watch AUD-0040 test side effect)"),
    "qc_gpu_worker": ("Phase 4 local CUDA GPU inference FastAPI daemon supervising llama-server.exe with 16-token Radix slot pinning & <50ms cancel", "First-party local GPU daemon (`127.0.0.1:8091`)"),
    "worker": ("Legacy Milestone 1 push-based VPS companion FastAPI worker (`worker/vps_worker.py`)", "Legacy first-party service (superseded by pull-based `vps_agent` for orchestrated tasks, still exercised by tests)"),
    "service": ("Windows Service XML (`WinSW`), Linux `systemd` unit (`qwen-worker.service`), and registration scripts", "First-party deployment manifests"),
    "scripts": ("Build, database compaction, operational maintenance, and untracked diagnostic scripts", "Mixed tracked maintenance utilities + untracked ad-hoc diagnostic scripts"),
    "tests": ("Pytest suite (unit, route, milestone, stage remediation, increment E2E, and audit regression tests)", "First-party verification suite (156 tracked files)"),
    "docs": ("Engineering documentation, verified-work audit records, 9-stage remediation evidence, 2026-12 code audit, and CIS atlases", "Documentation & audit ledgers"),
    "docs/code-audit": ("2026-12-08 comprehensive codebase audit (`AUD-0001..0040`, `29` `RT-*` tasks, `REPAIR_STATUS.md`, raw tool outputs)", "Authoritative recent audit baseline"),
    "docs/verified-work": ("2026-11 Verified-Work audit register (`AUD-01..AUD-12`), release manifests, and Increment 16-19 reports", "Historical verified-work audit corpus"),
    "docs/remediation": ("2026-10 9-Stage Remediation traceability (`F-01..F-18`), checkpoints, and evidence", "Historical remediation corpus"),
    "docs/codebase-intelligence": ("Generated Codebase Intelligence System (CIS) human-readable atlases and portable JSONL data", "Generated by `tools/codebase_intelligence`"),
    "tools/codebase_intelligence": ("Persistent Codebase Intelligence System extractors, analyzers, query CLI, incremental updater, and validator", "First-party developer & AI navigation tooling"),
    "audit_evidence": ("Committed three-node & production acceptance evidence scripts and snapshots", "Historical verification evidence"),
    "scratch": ("Experimental and historical one-off scripts (3 tracked, 62 untracked)", "Non-production scratch area; not imported by `app/`"),
    "artifacts": ("Untracked local run deliverables and generated reports", "Untracked local outputs"),
    "evidence": ("Untracked local verification output captures", "Untracked local outputs"),
    "tmp_rehearsal_staging": ("Untracked temporary staging snapshot (~280 files) from earlier release rehearsal", "Temporary untracked clone — excluded from active symbol index"),
    "tmp_rc1_staging": ("Untracked temporary RC1 staging snapshot (~226 files)", "Temporary untracked clone — excluded from active symbol index"),
    "tmp_rc1_staging_restore": ("Untracked temporary RC1 restore test directory", "Temporary untracked artifact"),
    "tmp_rc4_live_research": ("Untracked temporary RC4 live research scratch directory", "Temporary untracked artifact"),
    "_local_historical_archive_2026_12_08": ("Git-ignored local historical archive preserving 776 untracked workspace files with SHA-256 MANIFEST.json", "Ignored local historical archive — excluded from active symbol index"),
}


def run_inventory_extraction(conn: sqlite3.Connection, repo_root: Path) -> Dict[str, int]:
    tracked_raw = subprocess.check_output(
        ["git", "ls-files"], cwd=str(repo_root), text=True, encoding="utf-8"
    ).splitlines()
    untracked_raw = subprocess.check_output(
        ["git", "ls-files", "--others", "--exclude-standard"], cwd=str(repo_root), text=True, encoding="utf-8"
    ).splitlines()
    ignored_raw = subprocess.check_output(
        ["git", "ls-files", "--others", "-i", "--exclude-standard", "--directory"],
        cwd=str(repo_root),
        text=True,
        encoding="utf-8",
    ).splitlines()

    tracked_set = {p.replace("\\", "/").strip() for p in tracked_raw if p.strip()}
    untracked_set = {
        p.replace("\\", "/").strip()
        for p in untracked_raw
        if p.strip()
        and "/__pycache__/" not in p.replace("\\", "/")
        and not p.endswith(".pyc")
    }
    ignored_list = [
        p.replace("\\", "/").strip().rstrip("/")
        for p in ignored_raw
        if p.strip() and not p.replace("\\", "/").startswith("docs/codebase-intelligence/data/index.sqlite")
    ]

    conn.execute("DELETE FROM directories")
    conn.execute("DELETE FROM files")

    file_rows: List[Tuple] = []
    dir_stats: Dict[str, Dict[str, object]] = defaultdict(
        lambda: {"tracked": 0, "untracked": 0, "ignored": 0, "langs": Counter()}
    )

    def _dir_bucket(rel_p: str) -> str:
        parts = rel_p.split("/")
        if len(parts) == 1:
            return "<root>"
        if parts[0] == "app" and len(parts) >= 3 and parts[1] == "services":
            sub = f"app/services/{parts[2]}"
            if sub in DIRECTORY_PURPOSES:
                if parts[2] == "research" and len(parts) >= 4 and parts[3] == "providers":
                    return "app/services/research/providers"
                return sub
            return "app/services"
        if parts[0] in ("app", "vps_agent", "docs", "tools") and len(parts) >= 2:
            two = f"{parts[0]}/{parts[1]}"
            if two in DIRECTORY_PURPOSES:
                return two
        return parts[0]

    for git_state, paths in (("tracked", sorted(tracked_set)), ("untracked", sorted(untracked_set))):
        for rel in paths:
            abs_p = repo_root / rel
            if not abs_p.exists() or abs_p.is_dir():
                continue
            ext = abs_p.suffix.lower()
            if abs_p.name == ".gitignore":
                lang = "gitignore"
            elif abs_p.name == ".env.example" or rel.endswith(".env.example"):
                lang = "env_template"
            else:
                lang = LANGUAGE_BY_EXT.get(ext, "unknown")

            subsystem = infer_subsystem(rel)
            ftype = classify_file_type(rel, lang)
            sens = is_sensitive_path(rel)
            untracked_cat = classify_untracked_category(rel, ftype, sens, git_state)
            tracked_int = 1 if git_state == "tracked" else 0

            # Active first-party code includes tracked packages + any new untracked files inside first-party package dirs
            is_active = 1 if (
                (tracked_int == 1 and subsystem not in ("staging_snapshots", "scratch_historical"))
                or rel.startswith(("app/", "vps_agent/", "qc_gpu_worker/", "worker/", "tests/", "tools/codebase_intelligence/"))
            ) else 0

            size_b = 0
            line_cnt = 0
            chash: Optional[str] = None
            idx_status = "metadata_only"
            ext_method = "filesystem_stat"

            try:
                st = abs_p.stat()
                size_b = st.st_size
            except OSError:
                pass

            if sens:
                idx_status = "skipped_sensitive"
                ext_method = "path_policy_redacted"
            elif rel.startswith(STAGING_PREFIXES):
                idx_status = "skipped_staging_copy"
                ext_method = "staging_directory_classifier"
            elif lang in BINARY_LANGUAGES:
                idx_status = "skipped_binary"
                ext_method = "binary_header_stat"
                if size_b <= 25 * 1024 * 1024:
                    try:
                        chash = hashlib.sha256(abs_p.read_bytes()).hexdigest()
                    except OSError:
                        chash = None
            else:
                try:
                    raw_bytes = abs_p.read_bytes()
                    chash = hashlib.sha256(raw_bytes).hexdigest()
                    text = raw_bytes.decode("utf-8", errors="replace")
                    line_cnt = text.count("\n") + (1 if text and not text.endswith("\n") else 0)
                    idx_status = "complete"
                    ext_method = "utf8_hash_and_lines"
                except OSError as exc:
                    idx_status = "parse_error"
                    ext_method = f"io_error:{exc}"

            bkt = _dir_bucket(rel)
            dir_stats[bkt][git_state] = int(dir_stats[bkt][git_state]) + 1
            dir_stats[bkt]["langs"][lang] += 1  # type: ignore[index]

            file_rows.append((
                rel,
                lang,
                subsystem,
                ftype,
                git_state,
                tracked_int,
                untracked_cat,
                is_active,
                1 if sens else 0,
                chash,
                size_b,
                line_cnt,
                idx_status,
                ext_method,
                "[]",
            ))

    for rel_ig in sorted(set(ignored_list)):
        sens = is_sensitive_path(rel_ig) or rel_ig in ("data", "app.db")
        subsystem = infer_subsystem(rel_ig)
        untracked_cat = classify_untracked_category(rel_ig, "ignored_entry", sens, "ignored")
        bkt = _dir_bucket(rel_ig)
        dir_stats[bkt]["ignored"] = int(dir_stats[bkt]["ignored"]) + 1
        file_rows.append((
            rel_ig,
            "ignored_path",
            subsystem,
            "ignored_entry",
            "ignored",
            0,
            untracked_cat,
            0,
            1 if sens else 0,
            None,
            0,
            0,
            "skipped_sensitive" if sens else "metadata_only",
            "git_ignored_listing",
            "[]",
        ))

    conn.executemany(
        """
        INSERT INTO files (
            path, language, subsystem, file_type, git_state, tracked,
            untracked_category, is_first_party_active, is_sensitive,
            content_hash, size_bytes, line_count, index_status,
            extraction_method, extraction_errors_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        file_rows,
    )

    dir_rows: List[Tuple] = []
    for dpath, st in sorted(dir_stats.items()):
        purpose, notes = DIRECTORY_PURPOSES.get(
            dpath,
            ("Unclassified repository directory — review ownership", "Discovered automatically during inventory"),
        )
        subsys = infer_subsystem(f"{dpath}/placeholder" if dpath != "<root>" else "README.md")
        cat = "active_first_party" if int(st["tracked"]) > 0 and not dpath.startswith("tmp_") else "untracked_or_ignored"
        dir_rows.append((
            dpath,
            subsys,
            cat,
            int(st["tracked"]),
            int(st["untracked"]),
            int(st["ignored"]),
            json.dumps(dict(st["langs"].most_common()), ensure_ascii=False),  # type: ignore[union-attr]
            purpose,
            notes,
        ))

    conn.executemany(
        """
        INSERT INTO directories (
            path, subsystem, category, tracked_files, untracked_files,
            ignored_entries, languages_json, purpose, ownership_notes
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        dir_rows,
    )
    conn.commit()

    return {
        "total_entries": len(file_rows),
        "tracked_files": sum(1 for r in file_rows if r[4] == "tracked"),
        "untracked_files": sum(1 for r in file_rows if r[4] == "untracked"),
        "ignored_entries": sum(1 for r in file_rows if r[4] == "ignored"),
        "directories_cataloged": len(dir_rows),
    }
