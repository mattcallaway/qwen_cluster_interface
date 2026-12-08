# 10 — Agent Handoff

> Run `2026-12-08-0229-main-local` · Repo `qwen_cluster_interface` · Branch audited: **`main` (local checkout)** — no branch named `working-` exists in this repository; the user chose the local version · Commit `05ad9883b4ba3008405515fb2c95a69af6fc15b4`

## Repository & constraints

- Repo: `https://github.com/mattcallaway/qwen_cluster_interface.git`, local path `c:\Users\Matt C\.gemini\antigravity-ide\scratch\qwen-collective`, branch `main`, audited commit `05ad9883b4ba3008405515fb2c95a69af6fc15b4`.
- **Git identity:** `Matt Callaway <mattcallawaysemail@gmail.com>`; verify `git config user.name/email` before every commit.
- Use `.\.venv\Scripts\python.exe` / `pip.exe` only (never global pip).
- The working tree contains ~187 untracked files (deliverables, source documents, scripts). **Never modify, stage or delete them** (especially the Sonoma/Russian River deliverables and `*.docx/*.pdf` sources).
- Never print/commit `.env` files, `qwen-collective.env`, tokens, passwords, or SSH keys. The live service runs `QC_ENV=production` from `C:\Users\Matt C\.qwen-collective\`; do not point tests at it (tests/conftest.py isolates a temp dir; keep it).
- Restarting the `QwenCollective` Windows service needs an elevated shell.

## Architecture in 6 lines

FastAPI control server (`app/`) + SQLite → orchestration core (`app/services/orchestration/`) → workers (`vps_agent`) over leases, a local GPU daemon (`qc_gpu_worker`), and a Linux sandbox over SSH. Work Mode DAG blocks live in `compositional_dag.py` (registry) + `work_mode.py` (`_run_single_dag_block`) + `deliberate_loop.py` (verifiers). Files are ingested by `file_ingestion.py` into Working Memory. See 02.

## Do-not-modify-without-review

- `app/migrations.py` (immutable once applied; add new migrations only; never edit existing ones).
- `app/services/orchestration/working_memory.py`, `evaluator.py`, `protected_repo_verifier.py`, `upload_security.py`, `auth.py`, `worker.py` (security/integrity controls). Do not relax `native_output_provenance`, deliverable-acceptance gates, or append-only triggers to make tests pass.
- `vps_agent/research_runtime/*` are generated mirrors of `app/services/research/*`.

## Recommended order

1. RT-F1 (suite collects) → quick wins RT-A2, RT-A4, RT-B1, RT-B3, RT-D5, RT-E3.
2. RT-A1, RT-A3, RT-B2.
3. RT-F5 → RT-F3, RT-F4, RT-F2, decision for RT-B4 → RT-F7 (green baseline).
4. RT-E1/E2, then Phases C and D.
Batch by file ownership (one PR per RT task); never mix lint cleanup with behavior changes.

## Known environmental limitations

- `torch`/`transformers` are not installed (2 test modules cannot be collected).
- Live tests need the fleet (qwen-laptop, qwen-vps, pi-brain) and the GPU; run them alone (concurrent runs contend for the single GPU).
- `$env:TEMP` resolves to an 8.3 short path on this machine, which breaks `Set-Location`/`Remove-Item`; use `$env:LOCALAPPDATA\Temp`.
- Full suite takes ~18 minutes.
- **Running the suite modifies 3 tracked files** (`vps_agent/research_runtime/retrieval.py`, `runtime-manifest.json`, `docs/verified-work/evidence/audit-live-interruption-checks-20261105.json`; AUD-0040). Check `git status` after test runs and restore them (`git checkout -- <file>`) before committing; do not commit regenerated copies without owner approval.

## Verification requirements

For every task: add/adjust a regression test, run the targeted tests, then the full suite and compare to the baseline in 07 (1,421 passed / 72 failed / 10 skipped; 68 deterministic failures). A task is not done if the failure count rises. Record outcome in `repair_tasks.json` (`status`).

## Reusable implementation instruction

> Select the highest-priority uncompleted repair task, inspect the associated audit evidence, implement the smallest safe change, add or update regression tests, verify the change, and record the outcome. Do not proceed with unrelated repairs or destructive actions without authorization.

## Decisions still required from the owner

- AUD-0006: REQUIRES PRODUCT DECISION: confirm whether remote/proxy access is planned.
- AUD-0014: REQUIRES PRODUCT DECISION: evidence retention policy.
- AUD-0022: REQUIRES PRODUCT DECISION: is pipeline_parallel a supported feature?
- AUD-0024: REQUIRES PRODUCT DECISION: owner must classify deliverables vs scratch.
- AUD-0032: REQUIRES PRODUCT DECISION: is `BLOCKED` the intended outcome for these scenarios?
