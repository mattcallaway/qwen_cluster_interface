"""Batch 5A — Structural Concurrency & Background Execution Map Extractor."""
from __future__ import annotations

import ast
import sqlite3
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Tuple

from tools.codebase_intelligence.extractors.python_ast import file_to_module_name


def run_concurrency_extraction(conn: sqlite3.Connection, repo_root: Path) -> Dict[str, int]:
    conn.execute("DELETE FROM concurrency_primitives")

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

    py_rows = conn.execute(
        """
        SELECT path, subsystem FROM files
        WHERE is_first_party_active = 1 AND language = 'python'
          AND path NOT LIKE 'tests/%'
          AND path NOT LIKE 'tools/codebase_intelligence/%'
          AND path NOT LIKE 'docs/%'
        ORDER BY path
        """
    ).fetchall()

    rows: List[Tuple[Any, ...]] = []
    for r in py_rows:
        rel_f = r["path"]
        subsys = r["subsystem"]
        try:
            tree = ast.parse((repo_root / rel_f).read_text(encoding="utf-8-sig", errors="replace"), filename=rel_f)
        except SyntaxError:
            continue

        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                ln = getattr(node, "lineno", 1)
                fn = ""
                try:
                    fn = ast.unparse(node.func)
                except Exception:
                    continue
                low = fn.lower()
                sid = _enclosing_sym(rel_f, ln)
                call_preview = ast.unparse(node)[:160]

                if fn.endswith(("threading.Thread", "Thread")) and ("threading" in low or fn == "Thread"):
                    rows.append((rel_f, ln, sid, subsys, "background_thread", call_preview, "daemon_loop_or_worker_thread", "Verify clean shutdown join & exception handling inside thread loop."))
                elif low.endswith(("asyncio.create_task", "create_task", "asyncio.to_thread", "to_thread", "run_in_threadpool", "asyncio.gather")):
                    rows.append((rel_f, ln, sid, subsys, "asyncio_task", call_preview, "event_loop_or_threadpool", "Check task cancellation propagation & blocking I/O isolation."))
                elif fn.endswith(("threading.Lock", "threading.RLock", "threading.Event", "threading.Condition", "threading.Semaphore")) or fn in ("Lock", "RLock"):
                    rows.append((rel_f, ln, sid, subsys, "thread_lock", call_preview, "in_memory_shared_state", "Check lock ordering and whether lock is held across blocking network/DB I/O."))
                elif fn.endswith(("asyncio.Lock", "asyncio.Event", "asyncio.Semaphore", "asyncio.Queue")):
                    rows.append((rel_f, ln, sid, subsys, "asyncio_lock", call_preview, "async_shared_state", "Ensure single-event-loop affinity and bounded queue capacity."))
                elif any(k in low for k in ("subprocess.popen", "subprocess.run", "create_subprocess_exec", "createjobobject", "assignprocesstojobobject")):
                    rows.append((rel_f, ln, sid, subsys, "subprocess_job", call_preview, "child_os_process", "Verify timeout enforcement, stdout/stderr pipe drain, and orphan termination (Job Object / process group)."))
                elif fn.endswith("db_transaction"):
                    rows.append((rel_f, ln, sid, subsys, "db_immediate_txn", call_preview, "sqlite:qwen_collective.db (BEGIN IMMEDIATE)", "Serializes SQLite writers (30s busy_timeout); avoid outbound HTTP/LLM calls inside transaction."))
                elif any(k in low for k in ("lease_task_for_worker", "extend_task_lease", "reclaim_expired_leases", "acquire_workspace_lease")):
                    rows.append((rel_f, ln, sid, subsys, "worker_lease", call_preview, "sqlite:task_leases / workspace_leases", "Verify fencing token / lease expiry reconciliation on network partition."))
                elif any(k in low for k in ("trigger_cancel", "cancel_request", "is_disconnected")):
                    rows.append((rel_f, ln, sid, subsys, "cancellation_token", call_preview, "active_generation_or_run", "Verify sub-50ms stream abort and Radix KV slot release on cancellation."))

    conn.executemany(
        """
        INSERT INTO concurrency_primitives (
            file, line, symbol_id, subsystem, primitive_kind, detail, shared_resource, risk_note
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )
    conn.commit()
    by_kind: Dict[str, int] = defaultdict(int)
    for r in rows:
        by_kind[r[4]] += 1
    return {
        "concurrency_primitives_total": len(rows),
        **{f"concurrency_{k}": v for k, v in sorted(by_kind.items())},
    }
