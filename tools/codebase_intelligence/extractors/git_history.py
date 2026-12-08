"""Batch 6A — Git History, File Evolution Metadata & Co-Change Coupling Extractor."""
from __future__ import annotations

import json
import sqlite3
import subprocess
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple


def _classify_commit_tags(subject: str, files: List[str]) -> List[str]:
    tags: Set[str] = set()
    low = subject.lower()
    if any(f == "app/migrations.py" or f.endswith(".sql") for f in files):
        tags.add("schema_migration")
    if any(f.startswith("app/routes/") or f in ("app/main.py", "qc_gpu_worker/daemon.py", "worker/vps_worker.py") for f in files):
        tags.add("route_surface")
    if any(f in ("app/auth.py", "app/routes/auth.py", "app/services/upload_security.py") or "csrf" in low or "auth" in low or "security" in low for f in files):
        tags.add("auth_or_security")
    if any(f in ("requirements.txt", "requirements-ml.txt", "requirements-lock.txt") for f in files):
        tags.add("dependency_change")
    if any(f.startswith("app/services/orchestration/") for f in files):
        tags.add("orchestration")
    if any(f.startswith("qc_gpu_worker/") or f.startswith("app/services/paged_kv/") or f.startswith("app/services/pipeline_parallel/") for f in files):
        tags.add("gpu_or_distributed_inference")
    if any(f.startswith("vps_agent/") for f in files):
        tags.add("vps_worker_agent")
    if any(f.startswith("tests/") for f in files):
        tags.add("tests")
    if any(k in low for k in ("audit", "rt-", "aud-", "remediat", "stage")):
        tags.add("audit_or_remediation")
    if low.startswith("feat") or "increment" in low or "milestone" in low:
        tags.add("feature_addition")
    if "refactor" in low:
        tags.add("refactor")
    return sorted(tags)


def run_git_history_extraction(conn: sqlite3.Connection, repo_root: Path) -> Dict[str, int]:
    conn.execute("DELETE FROM git_commits")
    conn.execute("DELETE FROM git_cochanges")

    raw_log = subprocess.check_output(
        ["git", "log", "--date=iso-strict", "--pretty=format:__COMMIT__%x1f%H%x1f%h%x1f%an%x1f%ad%x1f%s", "--numstat"],
        cwd=str(repo_root),
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    commits: List[Dict[str, Any]] = []
    cur: Dict[str, Any] | None = None

    for line in raw_log.splitlines():
        if line.startswith("__COMMIT__\x1f"):
            if cur is not None:
                commits.append(cur)
            parts = line.split("\x1f")
            cur = {
                "sha": parts[1],
                "short_sha": parts[2],
                "author": parts[3],
                "date": parts[4],
                "subject": parts[5] if len(parts) > 5 else "",
                "files": [],
                "ins": 0,
                "dels": 0,
            }
        elif cur is not None and line.strip():
            parts = line.split("\t")
            if len(parts) >= 3:
                ins_s, del_s, fpath = parts[0], parts[1], parts[2]
                # Normalize git rename syntax `a/{old => new}/b`
                if "=>" in fpath:
                    if "{" in fpath and "}" in fpath:
                        pre, rest = fpath.split("{", 1)
                        mid, post = rest.split("}", 1)
                        new_mid = mid.split("=>", 1)[1].strip()
                        fpath = (pre + new_mid + post).replace("//", "/")
                    else:
                        fpath = fpath.split("=>", 1)[1].strip()
                fpath = fpath.replace("\\", "/")
                cur["files"].append(fpath)
                if ins_s.isdigit():
                    cur["ins"] += int(ins_s)
                if del_s.isdigit():
                    cur["dels"] += int(del_s)
    if cur is not None:
        commits.append(cur)

    # Track per-file creation, last-modified, and touch count (commits are newest -> oldest)
    last_mod: Dict[str, Tuple[str, str]] = {}
    created_in: Dict[str, str] = {}
    touch_counts: Counter[str] = Counter()

    commit_rows: List[Tuple[Any, ...]] = []
    for c in commits:
        flist = c["files"]
        tags = _classify_commit_tags(c["subject"], flist)
        commit_rows.append((
            c["sha"],
            c["short_sha"],
            c["author"],
            c["date"],
            c["subject"][:300],
            json.dumps(tags),
            len(flist),
            c["ins"],
            c["dels"],
            json.dumps(flist[:150]),
        ))
        for fp in set(flist):
            touch_counts[fp] += 1
            if fp not in last_mod:
                last_mod[fp] = (c["short_sha"], c["date"])
            created_in[fp] = c["short_sha"]

    conn.executemany(
        """
        INSERT INTO git_commits (
            sha, short_sha, author_name, committed_at, subject,
            significance_tags_json, files_changed_count, insertions, deletions, files_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        commit_rows,
    )

    tracked_paths = {r["path"] for r in conn.execute("SELECT path FROM files WHERE tracked = 1")}
    file_updates: List[Tuple[str, str, str, int, str]] = []
    for fp in tracked_paths:
        lm_sha, lm_dt = last_mod.get(fp, ("", ""))
        cr_sha = created_in.get(fp, "")
        tc = touch_counts.get(fp, 0)
        if lm_sha:
            file_updates.append((cr_sha, lm_sha, lm_dt, tc, fp))
    conn.executemany(
        "UPDATE files SET created_commit = ?, last_modified_commit = ?, last_modified_date = ?, commit_touch_count = ? WHERE path = ?",
        file_updates,
    )

    # Compute co-change coupling across first-party source/route/template/test files (skip bulk commits touching >25 code files)
    import_pairs: Set[Tuple[str, str]] = set()
    for r in conn.execute("SELECT DISTINCT source_file, resolved_file FROM imports WHERE resolved_file IS NOT NULL"):
        a, b = sorted((r["source_file"], r["resolved_file"]))
        if a != b:
            import_pairs.add((a, b))

    code_prefixes = ("app/", "vps_agent/", "qc_gpu_worker/", "worker/", "tests/")
    pair_counts: Counter[Tuple[str, str]] = Counter()
    code_touches: Counter[str] = Counter()

    for c in commits:
        cfiles = sorted({f for f in c["files"] if f in tracked_paths and f.startswith(code_prefixes)})
        if len(cfiles) < 2 or len(cfiles) > 25:
            continue
        for f in cfiles:
            code_touches[f] += 1
        for a, b in combinations(cfiles, 2):
            pair_counts[(a, b)] += 1

    cochange_rows: List[Tuple[str, str, int, float, int]] = []
    for (a, b), cnt in pair_counts.most_common():
        if cnt < 3:
            break
        union = code_touches[a] + code_touches[b] - cnt
        jaccard = round(cnt / union, 3) if union > 0 else 0.0
        if jaccard >= 0.25 or cnt >= 5:
            cochange_rows.append((a, b, cnt, jaccard, 1 if (a, b) in import_pairs else 0))

    conn.executemany(
        "INSERT INTO git_cochanges (file_a, file_b, cochange_commits, jaccard, has_import_edge) VALUES (?, ?, ?, ?, ?)",
        cochange_rows[:400],
    )
    conn.commit()
    return {
        "git_commits_indexed": len(commit_rows),
        "tracked_files_with_git_history": len(file_updates),
        "cochange_coupled_pairs": min(len(cochange_rows), 400),
        "hidden_cochanges_without_direct_import": sum(1 for r in cochange_rows[:400] if r[4] == 0),
    }
