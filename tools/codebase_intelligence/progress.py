"""Resumable batch progress tracker for the Codebase Intelligence System."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from tools.codebase_intelligence.schema import DATA_DIR, DOCS_CIS_DIR

CHECKPOINT_JSON = DATA_DIR / "checkpoints.json"
PROGRESS_MD = DOCS_CIS_DIR / "INDEX_PROGRESS.md"

BATCH_DEFINITIONS: List[Dict[str, str]] = [
    {"id": "batch_1", "name": "Batch 1 — Discovery, Filesystem Inventory & Storage Foundation"},
    {"id": "batch_2", "name": "Batch 2 — AST Symbol Dictionary, Imports & JS/Template Symbols"},
    {"id": "batch_3", "name": "Batch 3 — Route, Middleware & Auth/CSRF Security Chain Extraction"},
    {"id": "batch_4", "name": "Batch 4 — Database Schema, SQL Data-Access, Configuration & Tests"},
    {"id": "batch_5", "name": "Batch 5 — Feature & Workflow Atlas, UI Interactions & Concurrency Map"},
    {"id": "batch_6", "name": "Batch 6 — Git Evolution History, Co-Change Coupling & Multi-Era Audit Import"},
    {"id": "batch_7", "name": "Batch 7 — Unified Execution Graph, Reachability, Audit Coverage Ledger & FTS5"},
    {"id": "batch_8", "name": "Batch 8 — Independent Validation, JSONL Export & Human-Readable Atlases"},
]


class ProgressLedger:
    def __init__(self, commit_sha: str, branch: str) -> None:
        self.commit_sha = commit_sha
        self.branch = branch
        self.state: Dict[str, Any] = self._load_or_init()

    def _load_or_init(self) -> Dict[str, Any]:
        if CHECKPOINT_JSON.is_file():
            try:
                existing = json.loads(CHECKPOINT_JSON.read_text(encoding="utf-8"))
                if existing.get("commit_sha") == self.commit_sha:
                    return existing
            except Exception:
                pass
        return {
            "commit_sha": self.commit_sha,
            "branch": self.branch,
            "started_at": datetime.now(timezone.utc).isoformat(),
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "batches": {b["id"]: {"status": "pending", "metrics": {}, "updated_at": None} for b in BATCH_DEFINITIONS},
        }

    def is_completed(self, batch_id: str) -> bool:
        return self.state.get("batches", {}).get(batch_id, {}).get("status") == "completed"

    def mark(self, batch_id: str, status: str, metrics: Dict[str, Any] | None = None) -> None:
        now = datetime.now(timezone.utc).isoformat()
        self.state["updated_at"] = now
        self.state.setdefault("batches", {})[batch_id] = {
            "status": status,
            "metrics": metrics or {},
            "updated_at": now,
        }
        self.save()

    def save(self) -> None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        DOCS_CIS_DIR.mkdir(parents=True, exist_ok=True)
        CHECKPOINT_JSON.write_text(json.dumps(self.state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")

        lines = [
            "# INDEX PROGRESS — Codebase Intelligence System (CIS)",
            "",
            f"- **Indexed Branch:** `{self.branch}`",
            f"- **Indexed Commit:** `{self.commit_sha}`",
            f"- **Started (UTC):** `{self.state.get('started_at')}`",
            f"- **Last Updated (UTC):** `{self.state.get('updated_at')}`",
            "",
            "## Batch Execution Ledger",
            "",
            "| Batch | Status | Updated (UTC) | Key Metrics |",
            "|---|---|---|---|",
        ]
        for b in BATCH_DEFINITIONS:
            bid = b["id"]
            info = self.state.get("batches", {}).get(bid, {})
            st = info.get("status", "pending").upper()
            upd = info.get("updated_at") or "—"
            m = info.get("metrics") or {}
            m_str = ", ".join(f"`{k}={v}`" for k, v in m.items()) if m else "—"
            lines.append(f"| {b['name']} | **{st}** | `{upd}` | {m_str} |")

        lines.extend([
            "",
            "## Resumability",
            "",
            "- Re-running `python -m tools.codebase_intelligence.build_index --resume` skips completed batches when `HEAD` matches `commit_sha`.",
            "- Running `python -m tools.codebase_intelligence.build_index` performs a clean deterministic rebuild.",
            "- Running `python -m tools.codebase_intelligence.update_index` performs an incremental file-hash refresh.",
            "",
        ])
        PROGRESS_MD.write_text("\n".join(lines), encoding="utf-8", newline="\n")
