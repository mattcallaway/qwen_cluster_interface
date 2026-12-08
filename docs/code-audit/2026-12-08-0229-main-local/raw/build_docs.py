"""Generate all audit deliverables from findings_data + findings_tests. Read-only w.r.t. application code."""
import json, collections, re, sys, os, datetime
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import findings_data as FD
import findings_tests  # noqa: registers test findings
F = sorted(FD.F, key=lambda f: f["id"])
RUN = Path(__file__).resolve().parents[1]
RAW = RUN / "raw"
COMMIT = "05ad9883b4ba3008405515fb2c95a69af6fc15b4"
SEV_ORDER = ["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"]
sev_count = collections.Counter(f["severity"] for f in F)
by_id = {f["id"]: f for f in F}
assert len(by_id) == len(F), "duplicate finding ids"

def anchor(fid): return fid.lower()
def sev_sort(f): return (SEV_ORDER.index(f["severity"]), f["id"])
def w(name, text): (RUN / name).write_text(text, encoding="utf-8"); print("wrote", name, len(text))

HEADER = (f"> Run `2026-12-08-0229-main-local` · Repo `qwen_cluster_interface` · Branch audited: **`main` (local checkout)** "
          f"(no branch named `working-` exists in this repo; user selected the local version) · Commit `{COMMIT}`\n\n")

# ---------------- repair tasks ----------------
RT = []
def rt(id, phase, findings, title, files, deps=(), side="", quick=False, decision=None, priority=None, objective=None):
    fs = [by_id[x] for x in findings]
    steps = []
    for f in fs: steps += f["steps"]
    RT.append(dict(id=id, phase=phase, findings=findings, title=title, files=files, depends_on=list(deps),
                   objective=objective or title, steps=steps,
                   side_effects=side or "; ".join(f["regression_risk"] for f in fs),
                   acceptance=[f["verification"] for f in fs], tests=[f["verification"] for f in fs],
                   effort=max((f["effort"] for f in fs), key=["S","M","L","XL"].index),
                   priority=priority or min(f["priority"] for f in fs), quick_win=quick, decision=decision, status="not_started"))

rt("RT-A1","A",["AUD-0002"],"Fail-closed SSH host key verification for the sandbox transport",["app/services/orchestration/protected_repo_verifier.py","app/services/hardware_probe.py","app/services/ssh_hostkeys.py (new)"],side="Studio verification fails closed until qwen-laptop key is in known_hosts; pre-seed key first.")
rt("RT-A2","A",["AUD-0037"],"Upgrade pypdf, certifi, soupsieve, opentelemetry-api, filelock in a test venv, then promote",["requirements.txt",".venv (test copy)"],quick=True)
rt("RT-A3","A",["AUD-0016"],"Record and surface ingestion truncation; compute totals over full data",["app/services/orchestration/file_ingestion.py","app/templates/files/detail.html","app/services/orchestration/work_mode.py","tests/test_increment24_multiformat_file_ingestion.py"])
rt("RT-A4","A",["AUD-0038"],"Escape all dynamic strings inserted via innerHTML (chat context preview, observatory)",["app/templates/chat.html","app/templates/observatory.html","app/routes/chat.py"],quick=True)
rt("RT-B1","B",["AUD-0001"],"Import `pathlib.Path` in metrics.py and add a regression test",["app/services/metrics.py","tests/test_milestone3.py"],quick=True)
rt("RT-B2","B",["AUD-0017"],"Convert .xlsx date cells via styles.xml number formats",["app/services/orchestration/file_ingestion.py","tests/test_increment24_multiformat_file_ingestion.py"])
rt("RT-B3","B",["AUD-0019","AUD-0020"],"Make /work/create upload failures visible and atomic",["app/routes/work.py","app/services/orchestration/file_ingestion.py"],quick=True)
rt("RT-B4","B",["AUD-0032"],"Decide and document the evaluator decision table; align code or tests",["app/services/orchestration/evaluator.py","tests/test_stage03_execution.py","tests/test_stage04_review_corrections.py","tests/test_strict_contract_evaluator.py"],decision="Owner must confirm intended BLOCKED vs REJECTED semantics.")
rt("RT-C1","C",["AUD-0012","AUD-0011"],"Mechanical lint cleanup (F401/F541 auto-fix, add missing annotation imports, review F841)",["app/**/*.py (see raw/ruff.json)","app/config.py:59"],deps=["RT-F7"])
rt("RT-C2","C",["AUD-0010"],"Resolve duplicate `record_contradiction` in knowledge_store",["app/services/knowledge_store.py"],deps=["RT-F7"])
rt("RT-C3","C",["AUD-0014"],"Relocate acceptance/benchmark harness out of the app package; archive evidence",["app/services/orchestration/acceptance_harness.py","docs/remediation/evidence/working_tree_patch.diff"],deps=["RT-F7"],decision="Owner decides evidence retention policy.")
rt("RT-D1","D",["AUD-0013"],"Decompose `_run_single_dag_block` and `build_project_context_packet` (pure moves)",["app/services/orchestration/work_mode.py","app/services/context_packet.py"],deps=["RT-F7"])
rt("RT-D2","D",["AUD-0009"],"Triage swallowed exceptions in executor/capabilities/config/daemon files",["vps_agent/executor.py","vps_agent/capabilities.py","vps_agent/config.py","qc_gpu_worker/daemon.py","app/services/hardware_probe.py"],deps=["RT-F7"])
rt("RT-D3","D",["AUD-0006","AUD-0007"],"Server-side session revocation, configurable cookie lifetime, login nonce",["app/auth.py","app/routes/auth.py","app/migrations.py (new migration)"],deps=["RT-F7"],decision="Confirm whether remote/proxy access is planned; schema change requires approval.")
rt("RT-D4","D",["AUD-0008"],"Optional bearer token for the GPU daemon; refuse non-loopback bind without it",["qc_gpu_worker/daemon.py","qc_gpu_worker/__main__.py","app/services/inference.py"])
rt("RT-D5","D",["AUD-0015"],"Parse Standing Watch XML with defusedxml",["app/services/orchestration/standing_watch.py","vps_agent/standing_watch_probe.py"],quick=True)
rt("RT-D6","D",["AUD-0022"],"Inspect pipeline_parallel bind address and capabilities URL scheme allowlist",["app/services/pipeline_parallel/stage1_server.py","vps_agent/capabilities.py"],decision="Is pipeline_parallel a supported production feature?")
rt("RT-E1","E",["AUD-0004"],"Lock file and minimal CI workflow",[".github/workflows/ci.yml (new)","requirements.lock (new)","requirements.txt"],deps=["RT-F1"])
rt("RT-E2","E",["AUD-0005"],"Declare/guard direct dependencies; split optional ML requirements",["requirements.txt","requirements-ml.txt (new)","app/services/paged_kv/model_loader.py"],deps=["RT-F1"])
rt("RT-E3","E",["AUD-0018"],"Scope FTS query to requested files in SQL",["app/services/orchestration/file_ingestion.py"],quick=True)
rt("RT-E4","E",["AUD-0021"],"Measure N+1 candidates; batch only if slow",["app/services/orchestration/work_mode.py","app/routes/projects.py"])
rt("RT-F1","F",["AUD-0003","AUD-0036"],"importorskip for torch tests; pytest.ini markers; opt-in live tests",["tests/test_increment17_comprehensive_verification.py","tests/test_paged_kv_real_model_authority.py","pytest.ini (new)","tests/test_live_web_research.py","tests/test_increment23_qc_gpu_worker.py"],quick=True)
rt("RT-F2","F",["AUD-0031"],"Rebuild orchestrator test harness with provenance-bound worker results",["tests/test_orchestrator_units.py","tests/test_orchestrator_core.py","tests/test_orchestrator_routes.py","tests/test_orchestrator_project_isolation.py","tests/test_real_world_acceptance_task4.py"],deps=["RT-F5"])
rt("RT-F3","F",["AUD-0033"],"Verified-artifact helper for Milestone 2/5 tests",["tests/test_milestone2.py","tests/test_milestone2_routes.py","tests/test_milestone5.py","tests/test_milestone5_routes.py","tests/test_milestone_2_acceptance.py","tests/test_deliverable_artifact_resolution.py"])
rt("RT-F4","F",["AUD-0034"],"Fix individually broken tests",["tests/test_increment19_general_coordinator_transfer_e2e.py","tests/test_increment18_live_native_project_e2e.py","tests/test_migration_robustness_and_backup.py","tests/test_stage08c1_loop_detection.py","tests/test_worker_reliability.py","tests/test_stage01_security.py"],deps=["RT-F5"])
rt("RT-F5","F",["AUD-0035"],"Per-module fresh DB fixture to remove order dependence",["tests/conftest.py"])
rt("RT-F7","F",["AUD-0030"],"Reach a green baseline and gate it in CI",["tests/","(CI workflow)"],deps=["RT-F1","RT-F2","RT-F3","RT-F4","RT-F5","RT-B4"])
rt("RT-F9","F",["AUD-0040"],"Stop tests from rewriting tracked files; refresh the research-runtime mirror deliberately",["tests/test_audit_r4_live_interruption_checks.py","tests/test_native_worker_stage.py","scripts/build_retrieval_worker.py","vps_agent/research_runtime/"],decision="Owner approves regenerating the deployed worker runtime.")
rt("RT-F8","F",["AUD-0023","AUD-0024","AUD-0039"],"Repository hygiene: token ID truncation, untracked-file classification, README claims",["QWEN_LAPTOP_NODE_REPORT.md","VPS_ENROLLMENT_AND_AUTH_REPORT.md","docs/remediation/reports/STAGE_09_PHASE3_LIVE_NETWORK_CERTIFICATION.md","README.md","repository root"],decision="Owner classifies deliverables vs scratch; do not delete.")
RT.sort(key=lambda r: (r["phase"], r["priority"], r["id"]))
for r in RT:
    for d in r["depends_on"]: assert any(x["id"] == d for x in RT), d

# ---------------- findings.json ----------------
def fj(f):
    return {**{k: f.get(k) for k in ("id","title","severity","category","confidence","subsystem","files","what","evidence","expected","actual","impact","root_cause","remediation","steps","prereqs","regression_risk","verification","effort","priority")},
            "decision_required": f.get("decision"), "status": "open", "doc": f"03_COMPLETE_FINDINGS.md#{anchor(f['id'])}"}
(RUN / "findings.json").write_text(json.dumps({"run": "2026-12-08-0229-main-local", "commit": COMMIT, "branch": "main (local)", "findings": [fj(f) for f in F]}, indent=1), encoding="utf-8")
(RUN / "repair_tasks.json").write_text(json.dumps({"run": "2026-12-08-0229-main-local", "tasks": RT}, indent=1), encoding="utf-8")

# ---------------- 03 complete findings ----------------
def render(f):
    L = [f"<a id=\"{anchor(f['id'])}\"></a>", f"### {f['id']} — {f['title']}", "",
         f"- **Severity:** {f['severity']} · **Category:** {f['category']} · **Confidence:** {f['confidence']}",
         f"- **Subsystem:** {f['subsystem']} · **Effort:** {f['effort']} · **Priority:** {f['priority']}"]
    if f.get("decision"): L.append(f"- **{f['decision']}**")
    L += ["- **Files:** " + "; ".join(f"`{x}`" for x in f["files"]), "",
          f"**What is wrong.** {f['what']}", "", f"**Evidence.** {f['evidence']}", "",
          f"**Expected.** {f['expected']}", "", f"**Actual.** {f['actual']}", "", f"**Impact.** {f['impact']}", "",
          f"**Root cause.** {f['root_cause']}", "", f"**Recommended remediation.** {f['remediation']}", "", "**Implementation steps.**"]
    L += [f"{i}. {s}" for i, s in enumerate(f["steps"], 1)]
    L += ["", f"**Prerequisites.** {f['prereqs']}", f"**Regression risks.** {f['regression_risk']}", f"**Verification.** {f['verification']}", ""]
    return "\n".join(L)
body = [f"# 03 — Complete Findings\n", HEADER, f"{len(F)} findings. Severity: " + ", ".join(f"{s} {sev_count.get(s,0)}" for s in SEV_ORDER) + ". Confidence labels are as assigned; `Suspected` items are not confirmed defects.\n"]
for s in SEV_ORDER:
    fs = [f for f in F if f["severity"] == s]
    if not fs: continue
    body.append(f"\n## {s} ({len(fs)})\n")
    for f in sorted(fs, key=lambda x: (x["subsystem"], x["id"])): body.append(render(f))
body.append("\n## Decisions Required\n")
for f in F:
    if f.get("decision"): body.append(f"- **{f['id']}** — {f['decision']}")
body.append("\n## Reviewed and NOT reported as findings (false-positive review)\n")
body += ["- **CSRF 'gaps' on ~63 mutating routes** (my route heuristic): false positive. Spot-checked `/projects/*` (uses `_guard` = session + `verify_csrf`), `/infrastructure/*` (`_guard`), `/api/v1/artifacts/*` (`_authenticate_request(mutating=True)`). Not every handler was read; this is a sampled conclusion.",
         "- **`_is_safe_tar_member_path` unused (backup.py:185)**: not a security gap. Restore uses `_validate_tar_member_safety` plus a resolved-path `is_relative_to` containment check (backup.py:930-948). The helper is simply redundant (see 04).",
         "- **31 f-string SQL executes / ruff S608 (28)**: sampled sites build placeholder lists (`IN (?,?,..)`) or internal column lists with bound parameters; no injection path found. Not every site was traced.",
         "- **Hard-coded secret-like strings**: ruff/AST hits were identifiers/placeholders; git-grep for key/token formats found only test fixtures (dummy `BEGIN PRIVATE KEY` text) and truncated enrollment IDs (AUD-0023). Live service config is `QC_ENV=production` with non-default secret/admin password (checked by length/default-equality only; values never read into this report).",
         "- **vps_agent/research_runtime/* vs app/services/research/***: intentional generated mirror (tests/test_native_worker_stage.py asserts the packaged copy equals source with a namespace replacement).",
         "- **`route files not included in main: settings`**: false positive (imported as `settings_route`)."]
w("03_COMPLETE_FINDINGS.md", "\n".join(body))

# ---------------- 08 debt register ----------------
rows = ["| ID | Severity | Subsystem | Problem | Effort | Risk | Priority | Status |", "|---|---|---|---|---|---|---|---|"]
for f in sorted(F, key=sev_sort):
    risk = "High" if "High" in f["regression_risk"] or "Medium-High" in f["regression_risk"] else ("Medium" if f["regression_risk"].startswith("Medium") else "Low")
    rows.append(f"| [{f['id']}](03_COMPLETE_FINDINGS.md#{anchor(f['id'])}) | {f['severity']} | {f['subsystem']} | {f['title'].replace('|','/')} | {f['effort']} | {risk} | {f['priority']} | open |")
w("08_TECHNICAL_DEBT_REGISTER.md", "# 08 — Technical Debt Register\n\n" + HEADER + "Risk = regression risk of the repair.\n\n" + "\n".join(rows) + "\n")

# ---------------- 09 repair plan ----------------
PH = {"A":"Critical Stabilization (security, data-integrity, vulnerable dependencies)","B":"Broken Functionality","C":"Dead Code and Redundancy","D":"Architecture and Maintainability","E":"Performance and Dependency Health","F":"Testing and Long-Term Prevention"}
P = ["# 09 — Prioritized Repair Plan\n", HEADER,
     "No CRITICAL findings were confirmed. Phase A therefore contains the highest-severity confirmed items (HIGH security, vulnerable parser dependency, silent numeric truncation). **Do not start Phase C or D before Phase F's green-baseline task (RT-F7) is complete**, because refactors and deletions need a trustworthy test signal.\n",
     "## Quick wins (small, low-risk)\n"]
P += [f"- **{r['id']}** — {r['title']} ({', '.join(r['findings'])}, effort {r['effort']})" for r in RT if r["quick_win"]]
P.append("\n## Recommended execution order\n\n1. RT-F1 (suite collects, markers) → RT-A2, RT-B1, RT-B3, RT-D5, RT-E3 (quick wins)\n2. RT-A1, RT-A3, RT-B2\n3. RT-F5 → RT-F3, RT-F4, RT-F2; decision on RT-B4 → RT-F7 (green baseline)\n4. RT-E1/E2 (CI + lock), then Phases C and D\n")
for ph in "ABCDEF":
    P.append(f"\n## Phase {ph} — {PH[ph]}\n")
    for r in [x for x in RT if x["phase"] == ph]:
        P += [f"### {r['id']} — {r['title']}", "",
              f"- **Related findings:** " + ", ".join(f"[{x}](03_COMPLETE_FINDINGS.md#{anchor(x)})" for x in r["findings"]),
              f"- **Target files:** " + "; ".join(f"`{x}`" for x in r["files"]),
              f"- **Objective:** {r['objective']}",
              f"- **Dependencies:** {', '.join(r['depends_on']) or 'none'}",
              f"- **Effort / Priority:** {r['effort']} / {r['priority']}" + (f" · **Decision required:** {r['decision']}" if r["decision"] else ""),
              "- **Steps:**"]
        P += [f"  {i}. {s}" for i, s in enumerate(r["steps"], 1)]
        P += [f"- **Potential side effects:** {r['side_effects']}", "- **Acceptance criteria / tests:**"]
        P += [f"  - {a}" for a in r["acceptance"]]
        P.append("")
w("09_PRIORITIZED_REPAIR_PLAN.md", "\n".join(P))

print("findings", len(F), dict(sev_count), "tasks", len(RT))
json.dump({"sev": dict(sev_count), "n": len(F), "rt": len(RT)}, open(RAW / "gen_summary.json", "w"))

