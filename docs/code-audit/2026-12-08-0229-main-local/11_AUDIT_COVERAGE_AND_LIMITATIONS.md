# 11 — Audit Coverage and Limitations

> Run `2026-12-08-0229-main-local` · Repo `qwen_cluster_interface` · Branch audited: **`main` (local checkout)** — no branch named `working-` exists in this repository; the user chose the local version · Commit `05ad9883b4ba3008405515fb2c95a69af6fc15b4`

## Scope actually covered

| Item | Value |
|---|---|
| Tracked files | 907 |
| First-party Python files (tracked) | 360 (app 144, tests 153, vps_agent 22, docs 17, qc_gpu_worker 6, scripts 5, audit_evidence 8, scratch 3, worker 1, root 1) |
| Files covered by automated structural scan (AST, identifier counts) | 360 / 360 |
| Files covered by ruff / bandit / vulture / radon / compileall | 172 (`app`, `qc_gpu_worker`, `vps_agent`) |
| Files read by hand (whole or targeted ranges) | ≈30 (≈8% of first-party Python), chosen by risk: auth, routes (auth/projects/deliverables/infrastructure/work/files), upload_security, migrations (tail), metrics, knowledge_store, backup, hardware_probe, protected_repo_verifier, executor (excerpt), evaluator (excerpts), deliverables service, work_mode, compositional_dag, deliberate_loop (excerpts), context_packet, database, config, conftest, selected tests, templates chat/observatory |
| Tests executed | 1,503 collected & run (2 modules not collectable); 72 failing re-run twice |
| Dynamic checks | Reproductions of AUD-0001, 0016, 0017, 0018, 0020 and an XSS reachability probe; orchestrator failure DB probe |

## Not reviewed / only shallowly reviewed

- Most of `app/services/` (117 files) beyond automated tools: research engine internals, observatory, infrastructure, paged_kv, pipeline_parallel, learning, proposals.
- `docs/` rehearsal scripts, `scripts/`, `audit_evidence/`, `scratch/`, ~187 untracked working-tree files.
- Per-button UI wiring, per-route authorization for all 277 routes, concurrency/race analysis, performance measurement.
- Live hosts (VPS, Pi, laptop), Windows service ACLs, TLS/proxy.

## Constraints and honesty notes

- The requested branch `working-` does not exist; audit is of local `main` @ `05ad9883b4ba3008405515fb2c95a69af6fc15b4` with a **dirty working tree** (preserved untouched; findings reference tracked content only).
- Interim result: first 'baseline' comparison run was invalid and was redone (documented in 07).
- **Side effect of this audit:** running the project's own test suite rewrote 3 tracked files (AUD-0040). Their diff is saved in `raw/test_side_effects.patch` and the files were restored with `git checkout` (they were clean at the audited commit). No application source was edited by the auditor; `git status` shows no tracked modifications after restoration.
- Vulnerability data is from `pip-audit`'s online source at audit time; advisory text was not reviewed individually.
- Coverage 77% is statement coverage from one full run that included failing tests; branch coverage was not measured.
- Heuristics (route-auth/CSRF scan, unreferenced-definition scan) produce false positives; the ones I checked are listed in 03 under *Reviewed and NOT reported*. Unchecked heuristic hits are reported only as leads in 04.

## Confidence in completeness

**Partial audit.** Confidence is moderate-high that no *obvious* syntax/import/runtime defects remain in `app/`, `vps_agent/`, `qc_gpu_worker/` that static tools can find (all compile; 0 E9; 8 F821 triaged), moderate for security of reviewed trust boundaries, and **low** for logic correctness in unreviewed services beyond what the tests cover.

## Where to look next

1. Triage the 123 B023 closures in `advance_deliberate_project` after decomposition.
2. Authorization review of all routes (build a route × guard table from the router decorators).
3. Review `research/*`, `observatory/*`, `paged_kv/*`, `pipeline_parallel/*`.
4. Concurrency review of `engine.py` background loop and worker lease handling.
5. Classify the ~187 untracked files.
