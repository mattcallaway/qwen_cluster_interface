# 07 — Build, Test and Dependency Report

> Run `2026-12-08-0229-main-local` · Repo `qwen_cluster_interface` · Branch audited: **`main` (local checkout)** — no branch named `working-` exists in this repository; the user chose the local version · Commit `05ad9883b4ba3008405515fb2c95a69af6fc15b4`

Environment: Windows, Python 3.12.10, project `.venv`; analysis tools installed in an isolated venv (`%LOCALAPPDATA%\Temp\qc_audit\tools`), **not** in the project venv. Test runs used the project's own isolated temp data dir (`tests/conftest.py`), plus `QC_DATA_DIR` pointed at a temp folder.

## Commands executed

| # | Command | Result |
|---|---|---|
| 1 | `pytest tests -q -p no:cacheprovider` | **Exit 1** — 2 collection errors (`import torch`), zero tests ran (AUD-0003) |
| 2 | `coverage run --source=app,qc_gpu_worker,vps_agent -m pytest tests -q --ignore=<2 torch modules>` | **Exit 1** — 1,503 tests: **1,421 passed, 72 failed, 10 skipped**, 18m19s |
| 3 | `pytest <72 failed ids>` at HEAD (fresh process) | 68 failed, 4 passed |
| 4 | same 72 ids at clean `git archive` of `f82f51b` (pre-Increment 24) | 68 failed, 4 passed — **identical set** (AUD-0030). *A first baseline attempt was invalid (corrupt tar pipe; it actually ran at HEAD) and was discarded.* |
| 5 | `coverage report` | **77% statement coverage**, 36211 statements, 8378 missed (excludes the 2 torch modules; includes failing tests' partial execution) |
| 6 | `ruff check app qc_gpu_worker vps_agent --select F,E9` | 256 findings: F401×180, F541×45, F841×19, F821×8, F811×3, F601×1; **0 syntax errors (E9)** |
| 7 | `ruff ... --select B,S,BLE,PLE` | BLE001×395, B023×134 (123 in `deliberate_loop.py`, 11 in `work_mode.py`: closures defined in loops but invoked immediately; consistent with benign, **not individually triaged**), S110×122, B904×82, S101×29, S608×28 (reviewed, AUD-03 note), S603×11, S105×5, S507×1 |
| 8 | `vulture app qc_gpu_worker vps_agent --min-confidence 80` | 17 items (see 04) |
| 9 | `bandit -r app qc_gpu_worker vps_agent` (72,788 LOC) | HIGH 3, MEDIUM 41, LOW 190 |
| 10 | `radon cc -n D -s` | 20+ functions grade D–F; worst: `chat_deliberate_api` F(82), `build_project_context_packet` F(103), `create_backup` F(56), `transition_trust_tier`/`LoopDetectorManager.evaluate_task` F(43–68) |
| 11 | `python -m compileall -q app qc_gpu_worker vps_agent` | **Exit 0**, no output (all files compile) |
| 12 | `pip check` (project venv) | `No broken requirements found` |
| 13 | `pip-audit -r requirements.txt` | `No known vulnerabilities found` (fresh resolution to newest versions — not the installed set) |
| 14 | `pip-audit --path .venv/Lib/site-packages` | **58 advisories in 5 of 74 installed packages** (AUD-0037) |
| 15 | AST/regex scanner `raw/audit_scan.py` over all 360 tracked `.py` files | 0 parse errors; 277 route decorators; 183 non-test swallowed-exception sites |

## Not run (and why)

- Type checker (mypy/pyright): no config in repo; not run — type-error coverage is therefore limited to ruff F-rules.
- `tests/test_increment17_comprehensive_verification.py`, `tests/test_paged_kv_real_model_authority.py`: need `torch` (not installed; AUD-0003).
- 10 skipped tests: live protected-verification (6), PyTorch adapter (2), others (2) — skipped by their own guards.
- No frontend toolchain exists (Jinja templates + one vendored `htmx.min.js`); no JS lint/build.
- Dynamic security testing and load/performance testing were out of scope.

## Failure clusters (72 in full run)

See `raw/failure_clusters.json`. Distinct causes are tracked as AUD-0030..AUD-0036 plus AUD-0001 (two Milestone-3 tests fail because of the confirmed `Path` NameError — the suite already detects this defect).

## Dependency findings

- Declared (17 lines, all `>=`): fastapi, uvicorn, jinja2, python-multipart, httpx, markdown, paramiko, python-dotenv, requests, pytest, beautifulsoup4, pypdf, ddgs, playwright, defusedxml, PyYAML, xlrd. `pytest` is in runtime requirements.
- Undeclared direct imports: `duckduckgo_search`, `torch`, `transformers`, plus transitive `pydantic`, `starlette`, `httpcore` (AUD-0005).
- Vulnerable installed versions: AUD-0037. No lock file/CI: AUD-0004.
- `starlette.testclient` warns that `httpx` usage is deprecated in favor of `httpx2` (will need attention on upgrade).
- FastAPI warns of a duplicate OpenAPI operation id for `api_research_export` (two decorators on one function or duplicate route names, `app/routes/research.py`) — LOW, folded into routing hygiene; not separately registered.

## Recommended new tests (NOT yet written)

- metrics evidence path refs (AUD-0001); full-data numeric totals & truncation flags (AUD-0016); xlsx date conversion (AUD-0017); FTS scoping (AUD-0018); corrupt multipart on `/work/create` (AUD-0019); innerHTML escaping (AUD-0038); host-key policy (AUD-0002); GPU daemon token (AUD-0008); defusedxml feed payload (AUD-0015); socket-block fixture proving default runs make no network calls (AUD-0036).
