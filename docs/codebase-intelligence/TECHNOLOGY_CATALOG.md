# TECHNOLOGY CATALOG

> Indexed Commit `b24d77d7c582` (`feature/collective-skills-s1`) · Generated `2026-12-16T01:41:37.828560+00:00` · Authoritative data: `docs/codebase-intelligence/data/*.jsonl` & `index.sqlite`

## 1. Languages & File Formats by Git State

| Language / Format | Git State | File Count | Total Lines |
|---|---|---:|---:|
| `python` | `tracked` | 452 | 184,637 |
| `markdown` | `tracked` | 301 | 43,466 |
| `json` | `tracked` | 165 | 116,023 |
| `binary_image` | `tracked` | 91 | 0 |
| `text` | `tracked` | 57 | 26,609 |
| `html_jinja2` | `tracked` | 37 | 9,851 |
| `jsonl` | `tracked` | 22 | 48,465 |
| `batch` | `tracked` | 6 | 147 |
| `powershell` | `tracked` | 5 | 480 |
| `javascript` | `tracked` | 4 | 501 |
| `shell` | `tracked` | 4 | 158 |
| `xml` | `tracked` | 4 | 8,025 |
| `csv` | `tracked` | 3 | 547 |
| `css` | `tracked` | 2 | 647 |
| `diff` | `tracked` | 2 | 23,908 |
| `env_template` | `tracked` | 2 | 50 |
| `gitignore` | `tracked` | 2 | 78 |
| `ignored_path` | `ignored` | 2 | 0 |
| `unknown` | `tracked` | 2 | 9 |
| `ini` | `tracked` | 1 | 7 |
| `sql` | `tracked` | 1 | 27 |
| `systemd_unit` | `tracked` | 1 | 50 |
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
