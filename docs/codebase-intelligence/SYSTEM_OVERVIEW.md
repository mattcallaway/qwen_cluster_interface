# SYSTEM OVERVIEW — Qwen Collective

> Indexed Commit `156cae5ac9ca` (`repair/cis-wave5-post-remediation-2026-12-08`) · Generated `2026-12-09T06:47:03.779772+00:00` · Authoritative data: `docs/codebase-intelligence/data/*.jsonl` & `index.sqlite`

## What Qwen Collective Is

**Qwen Collective** (`qwen_cluster_interface`) is a self-hosted, multi-node AI orchestration, research, coding verification, file analysis, and knowledge management platform coordinated from a Windows Control Server over Tailscale/SSH and pull-based worker leases.

## Runtime Process Topology (4 Distinct Executables)

| Runtime Component | Entry Point | Default Bind / Transport | Role |
|---|---|---|---|
| **1. Control Server (`control_server`)** | `app/main.py` (`app.main:app`, WinSW `QwenCollective` service) | `127.0.0.1:8000` (Tailscale Serve HTTPS proxy) | Operator Jinja2/HTMX Web UI, REST API (`273` routes), SQLite WAL database (`qwen_collective.db`), Project Orchestrator background loop, System Observatory background loop |
| **2. Local CUDA GPU Daemon (`qc_gpu_worker`)** | `qc_gpu_worker/__main__.py` → `qc_gpu_worker/daemon.py` | `127.0.0.1:8091` supervising `llama-server.exe` on `127.0.0.1:8092` | First-party GTX 1650 SUPER CUDA inference supervisor with adaptive VRAM planning, 16-token Radix KV slot pinning, C++ grammar/JSON-schema constrained decoding, and `<50 ms` hardware token-loop abort |
| **3. Remote Pull Worker (`vps_agent`)** | `vps_agent/__main__.py` → `vps_agent/agent.py` (`qwen-worker.service`) | Outbound HTTPS/HTTP pull to `/api/v1/worker/*` | Pull-based worker running on Linux VPS & `qwen-laptop` nodes; leases tasks, verifies signed script manifests, executes inside `bwrap`/Windows Job Objects, buffers results offline in local SQLite (`vps_agent/buffer.py`) |
| **4. Legacy Push Worker (`legacy_vps_worker`)** | `worker/vps_worker.py` | `127.0.0.1:8081` (`QC_WORKER_HOST`) | Milestone 1 push-based diagnostic companion (`3` routes: `/`, `/health`, `/execute`); retained for legacy settings probes and compatibility tests |
