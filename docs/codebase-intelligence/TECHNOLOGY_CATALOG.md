# TECHNOLOGY CATALOG

> Indexed Commit `c197112031a7` (`feat/codebase-intelligence`) · Generated `2026-12-08T12:37:44.185725+00:00` · Authoritative data: `docs/codebase-intelligence/data/*.jsonl` & `index.sqlite`

## 1. Languages & File Formats by Git State

| Language / Format | Git State | File Count | Total Lines |
|---|---|---:|---:|
| `python` | `untracked` | 483 | 24,711 |
| `python` | `tracked` | 409 | 151,868 |
| `markdown` | `tracked` | 274 | 41,362 |
| `json` | `tracked` | 150 | 102,559 |
| `markdown` | `untracked` | 96 | 8,950 |
| `binary_image` | `tracked` | 91 | 0 |
| `ignored_path` | `ignored` | 81 | 0 |
| `text` | `tracked` | 57 | 26,609 |
| `html_jinja2` | `untracked` | 52 | 0 |
| `unknown` | `untracked` | 43 | 2,680 |
| `html_jinja2` | `tracked` | 37 | 9,801 |
| `json` | `untracked` | 30 | 5,727 |
| `text` | `untracked` | 20 | 34,821 |
| `jsonl` | `tracked` | 19 | 41,899 |
| `powershell` | `untracked` | 10 | 0 |
| `batch` | `untracked` | 8 | 0 |
| `sql` | `untracked` | 7 | 428 |
| `batch` | `tracked` | 6 | 147 |
| `javascript` | `untracked` | 6 | 0 |
| `binary_image` | `untracked` | 5 | 0 |
| `powershell` | `tracked` | 5 | 492 |
| `css` | `untracked` | 4 | 0 |
| `javascript` | `tracked` | 4 | 501 |
| `shell` | `tracked` | 4 | 158 |
| `xml` | `tracked` | 4 | 8,025 |
| `binary_docx` | `untracked` | 3 | 0 |
| `csv` | `untracked` | 3 | 37 |
| `binary_pdf` | `untracked` | 2 | 0 |
| `css` | `tracked` | 2 | 647 |
| `diff` | `tracked` | 2 | 23,908 |
| `env_template` | `tracked` | 2 | 50 |
| `env_template` | `untracked` | 2 | 0 |
| `vbscript` | `untracked` | 2 | 0 |
| `gitignore` | `tracked` | 1 | 70 |
| `ini` | `tracked` | 1 | 7 |
| `sql` | `tracked` | 1 | 27 |
| `systemd_unit` | `tracked` | 1 | 50 |
| `unknown` | `tracked` | 1 | 4 |
| `vbscript` | `tracked` | 1 | 5 |

## 2. Core Runtime Stack

- **Backend Framework:** FastAPI + Starlette + Uvicorn + Pydantic v2
- **Frontend Architecture:** Server-rendered Jinja2 templates (`app/templates/**`), vendored HTMX (`app/static/js/htmx.min.js`), and vanilla ES6 modules/scripts (`orchestrator.js`, `orchestrator_new.js`, inline template controllers)
- **Primary Persistence:** SQLite 3 in `WAL` mode (`PRAGMA foreign_keys = ON`, `busy_timeout = 30000`, `BEGIN IMMEDIATE` write transactions, `FTS5` full-text search virtual tables `knowledge_fts` and `ingested_files_fts`)
- **Document & Ingestion Parsers:** `pypdf` (PDF), `defusedxml` (RSS/Atom/XLSX/DOCX/ODT XML), stdlib `zipfile`/`csv`/`json`, `PyYAML`, `beautifulsoup4` (HTML extraction)
- **Remote Transport & Process Containment:** `httpx` (async/sync HTTP), `paramiko` (SSH probes & sandbox transport), Windows Job Objects (`ctypes` Win32 API), Linux `bwrap` (`bubblewrap`) sandboxing
- **Local GPU Inference Engine:** `llama.cpp` (`llama-server.exe`, CUDA 12.4) supervised by `qc_gpu_worker`

## 3. Declared Python Dependencies

### `requirements.txt` (17 entries)
- `fastapi>=0.110.0`
- `uvicorn[standard]>=0.28.0`
- `jinja2>=3.1.3`
- `python-multipart>=0.0.9`
- `httpx>=0.27.0`
- `markdown>=3.6`
- `paramiko>=3.4.0`
- `python-dotenv>=1.0.0`
- `requests>=2.31.0`
- `pytest>=8.1.0`
- `beautifulsoup4>=4.12.0`
- `pypdf>=4.0.0`
- `ddgs>=9.0.0`
- `playwright>=1.40.0`
- `defusedxml>=0.7.1`
- `PyYAML>=6.0`
- `xlrd>=2.0.1`

### `requirements-ml.txt` (2 entries)
- `torch`
- `transformers`
