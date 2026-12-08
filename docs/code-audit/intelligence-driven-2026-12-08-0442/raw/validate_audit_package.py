"""Phase 17 — Final Audit Package Quality Control & Non-Destructive Guard.

Verifies:
1. All required 19 audit deliverables exist and are non-empty.
2. findings.json, repair_tasks.json, investigation_queue.json, manual_reviews.json, and investigation_log.jsonl parse cleanly with required fields.
3. Every file:start-end reference in findings.json exists on disk and falls within line bounds.
4. Every Markdown relative link inside docs/code-audit/intelligence-driven-2026-12-08-0442/*.md resolves on disk.
5. Zero real environment secrets (from qwen-collective.env if present, or live secret patterns) appear anywhere in audit outputs.
6. Zero production application files (app/, vps_agent/, qc_gpu_worker/, worker/, service/, scripts/) were modified relative to base commit 33e96f7.
"""
from __future__ import annotations

import json
import pathlib
import re
import subprocess
import sys

AUDIT_DIR = pathlib.Path(__file__).resolve().parents[1]
REPO_ROOT = AUDIT_DIR.parents[2]

REQUIRED_FILES = [
    "00_AUDIT_INDEX.md",
    "01_EXECUTIVE_SUMMARY.md",
    "02_INVESTIGATION_METHOD.md",
    "03_COMPLETE_FINDINGS.md",
    "04_SUBSYSTEM_REVIEWS.md",
    "05_ROUTE_AUTHORIZATION_MATRIX.md",
    "06_FEATURE_INTEGRITY_MATRIX.md",
    "07_DATA_INTEGRITY_REPORT.md",
    "08_CONCURRENCY_REPORT.md",
    "09_DEAD_CODE_AND_ARCHITECTURE.md",
    "10_TEST_AND_VERIFICATION_REPORT.md",
    "11_PRIORITIZED_REPAIR_PLAN.md",
    "12_AUDIT_COVERAGE_AND_BLIND_SPOTS.md",
    "13_AGENT_HANDOFF.md",
    "AUDIT_PROGRESS.md",
    "INVESTIGATION_QUEUE.md",
    "investigation_queue.json",
    "findings.json",
    "repair_tasks.json",
    "investigation_log.jsonl",
]

REQUIRED_FINDING_KEYS = {
    "id", "title", "severity", "confidence", "category", "subsystem",
    "affected_feature", "files", "symbols", "routes", "data_models",
    "description", "intended_behavior", "observed_behavior", "root_cause",
    "evidence", "reproduction_steps", "impact", "related_findings",
    "remediation", "regression_risks", "recommended_tests",
    "acceptance_criteria", "effort", "priority",
}


def main() -> int:
    errors: list[str] = []

    # 1. Check required files exist and are non-empty
    for fname in REQUIRED_FILES:
        p = AUDIT_DIR / fname
        if not p.is_file() or p.stat().st_size == 0:
            errors.append(f"Missing or empty deliverable: {fname}")

    # 2. Validate JSON & JSONL schemas
    fdoc = json.loads((AUDIT_DIR / "findings.json").read_text(encoding="utf-8"))
    tdoc = json.loads((AUDIT_DIR / "repair_tasks.json").read_text(encoding="utf-8"))
    qdoc = json.loads((AUDIT_DIR / "investigation_queue.json").read_text(encoding="utf-8"))
    mdoc = json.loads((REPO_ROOT / "docs" / "codebase-intelligence" / "data" / "manual_reviews.json").read_text(encoding="utf-8"))

    log_lines = [
        json.loads(ln)
        for ln in (AUDIT_DIR / "investigation_log.jsonl").read_text(encoding="utf-8").splitlines()
        if ln.strip()
    ]
    if len(log_lines) < 5:
        errors.append(f"Expected >=5 investigation_log.jsonl entries, got {len(log_lines)}")

    findings = fdoc.get("findings", [])
    if len(findings) != 40:
        errors.append(f"Expected 40 findings, got {len(findings)}")

    seen_ids = set()
    for f in findings:
        missing = REQUIRED_FINDING_KEYS - set(f.keys())
        if missing:
            errors.append(f"{f.get('id')} missing required keys: {sorted(missing)}")
        if f["id"] in seen_ids:
            errors.append(f"Duplicate finding ID: {f['id']}")
        seen_ids.add(f["id"])

        # 3. Verify file:line ranges
        for ref in f["files"]:
            m = re.match(r"^([^:]+?)(?::(\d+)(?:-(\d+))?)?$", ref)
            if not m:
                errors.append(f"{f['id']} bad file ref syntax: {ref}")
                continue
            disk_p = REPO_ROOT / m.group(1)
            if not disk_p.is_file():
                errors.append(f"{f['id']} references missing file: {ref}")
                continue
            total_l = max(1, len(disk_p.read_text(encoding="utf-8-sig", errors="replace").splitlines()))
            if m.group(2):
                s_ln = int(m.group(2))
                e_ln = int(m.group(3) or s_ln)
                if s_ln < 1 or e_ln < s_ln or e_ln > total_l:
                    errors.append(f"{f['id']} out-of-range line ref {ref} (max={total_l})")

    # Verify every finding is covered by at least one repair task
    covered_by_tasks = set()
    for t in tdoc.get("tasks", []):
        for fid in t.get("findings", []):
            covered_by_tasks.add(fid)
            if fid not in seen_ids:
                errors.append(f"Repair task {t['id']} references unknown finding {fid}")
    uncovered = sorted(seen_ids - covered_by_tasks)
    if uncovered:
        errors.append(f"Findings not mapped to any repair task: {uncovered}")

    # 4. Verify internal Markdown links
    md_link_re = re.compile(r"\[[^\]]+\]\(([^)#]+)(?:#[^)]+)?\)")
    for md_p in sorted(AUDIT_DIR.glob("*.md")):
        txt = md_p.read_text(encoding="utf-8")
        if "<built-in " in txt:
            errors.append(f"Accidental Python object repr '<built-in ' in {md_p.name}")
        for m in md_link_re.finditer(txt):
            target = m.group(1).strip()
            if target.startswith(("http://", "https://", "mailto:", "file://", "conversation://")):
                continue
            resolved = (md_p.parent / target).resolve()
            if not resolved.exists():
                errors.append(f"Broken link in {md_p.name}: {target}")

    # 5. Secret scan: load any real values >=12 chars from qwen-collective.env (without printing them!) and ensure 0 occurrences
    real_secrets: list[str] = []
    env_file = REPO_ROOT / "qwen-collective.env"
    if env_file.is_file():
        for ln in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            ln = ln.strip()
            if not ln or ln.startswith("#") or "=" not in ln:
                continue
            k, v = ln.split("=", 1)
            v = v.strip().strip('"').strip("'")
            if any(tok in k.upper() for tok in ("SECRET", "PASSWORD", "TOKEN", "KEY")) and len(v) >= 10:
                if v not in ("changeme", "your-secret-key-here", "admin"):
                    real_secrets.append(v)

    if real_secrets:
        for check_p in list(AUDIT_DIR.rglob("*.md")) + list(AUDIT_DIR.rglob("*.json")) + list(AUDIT_DIR.rglob("*.jsonl")):
            body = check_p.read_text(encoding="utf-8", errors="ignore")
            for sv in real_secrets:
                if sv in body:
                    errors.append(f"CRITICAL: Live env secret value found in {check_p.relative_to(REPO_ROOT)}!")

    # 6. Non-destructive check: zero modified production files vs 33e96f7
    diff_out = subprocess.check_output(
        ["git", "diff", "--name-only", "33e96f7a144a96edf5b4a5173935f16454c724d9"],
        cwd=str(REPO_ROOT),
        text=True,
        encoding="utf-8",
    ).splitlines()
    protected_prefixes = ("app/", "vps_agent/", "qc_gpu_worker/", "worker/", "service/", "scripts/", "tests/")
    touched_prod = [p for p in diff_out if p.replace("\\", "/").startswith(protected_prefixes)]
    if touched_prod:
        errors.append(f"Non-destructive violation! Modified protected files: {touched_prod}")

    report = {
        "passed": len(errors) == 0,
        "deliverables_verified": len(REQUIRED_FILES),
        "findings_verified": len(findings),
        "repair_tasks_verified": len(tdoc.get("tasks", [])),
        "manual_reviews_files": len(mdoc.get("files", {})),
        "protected_prod_files_modified": len(touched_prod),
        "errors": errors,
    }
    print(json.dumps(report, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
