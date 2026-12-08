# AUDIT_PROGRESS (live ledger)

- **Run ID:** 2026-12-08-0229-main-local
- **Repository:** qwen_cluster_interface (Qwen Collective) — remote `https://github.com/mattcallaway/qwen_cluster_interface.git`
- **Branch audited:** `main` (local checkout; user explicitly chose "local version"). NOTE: no branch named `working-` exists in this repo.
- **Audited commit:** `05ad9883b4ba3008405515fb2c95a69af6fc15b4` (HEAD at start)
- **Working tree:** dirty (~187 untracked/modified entries from earlier work, preserved untouched). Audit runs in place; only `docs/code-audit/` is written.
- **Safety:** tests run with `QC_DATA_DIR` pointed at a temp dir; no live DB touched by the suite by design. Analysis tools live in an isolated venv (`%TEMP%\qc_audit\tools`), not the project `.venv`.

## Phase status

| Phase | Status |
|---|---|
| 0 Pre-flight | DONE |
| 1 Inventory & architecture | DONE |
| 2 Static audit | DONE (automated 100% of Python in app/vps_agent/qc_gpu_worker; manual ≈8%) |
| 3 Feature integrity | DONE (test-evidence based; no UI click-through) |
| 4 Deps/config/build | DONE |
| 5 Security/reliability | DONE (partial depth) |
| 6 Performance | DONE (static only; unmeasured) |
| 7 Tests | DONE |
| 8-13 Docs, QA, report | DONE |

## Commands run

See `07_BUILD_TEST_AND_DEPENDENCY_REPORT.md` (15 entries).

## Known blockers

None outstanding. Interim issues: first baseline run invalid (redone); scanner O(n·m) slowness (rewritten).

## Next actions

- **Batch 1 Repairs Completed & Verified (`2026-12-08` on branch `repair/audit-2026-12-08`):**
  - Rollback anchor: `main` and tag `pre-repair-2026-12-08` preserved untouched at `05ad9883b4ba3008405515fb2c95a69af6fc15b4`.
  - Commits landed: `da432b9` (audit baseline), `eb918b2` (`RT-F1` partial / `AUD-0003`), `a58fa40` (`RT-B1` / `AUD-0001`), `92796b6` (`RT-B3` + `RT-E3` / `AUD-0019`, `AUD-0020`, `AUD-0018`), `d499e31` (`RT-D5` / `AUD-0015`), `72bd6c6` (`RT-A4` / `AUD-0038`).
  - Full-suite verification (`raw/junit_after_batch1.xml`): `1,441 passed, 69 failed, 12 skipped` in `31m 52s` with zero `--ignore` workarounds (`+20` passing tests, deterministic standing failures reduced from `68` -> `66`, `0` new regressions).
  - Tracked-file test side effects (`AUD-0040`) restored cleanly via `git checkout --`.
- **Paused per owner instruction after Batch 1 suite completion.** See [REPAIR_STATUS.md](REPAIR_STATUS.md) for the complete ledger of completed work and remaining repairs (`Batch 2`: `RT-A3`, `RT-B2`, `RT-A1`, `RT-A2`; `Batch 3`: green test baseline; `Batch 4`: CI, lint, hardening & decomposition).

## Resume notes

Re-run `python docs/code-audit/2026-12-08-0229-main-local/raw/build_docs.py` then `build_docs2.py` after editing `raw/findings_data.py` / `raw/findings_tests.py`.
