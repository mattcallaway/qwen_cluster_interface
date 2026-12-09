# ARCHITECTURE ATLAS

> Indexed Commit `156cae5ac9ca` (`repair/cis-wave5-post-remediation-2026-12-08`) · Generated `2026-12-09T06:47:03.779772+00:00` · Authoritative data: `docs/codebase-intelligence/data/*.jsonl` & `index.sqlite`

## 1. System Component & Process Diagram

```mermaid
flowchart TD
    Browser["Operator Browser (Jinja2 + HTMX + Vanilla JS)"]
    subgraph ControlServer["Control Server (app/main.py :8000)"]
        MW["UploadSizeLimitMiddleware + Auth/CSRF Guards"]
        Routers["19 FastAPI APIRouters (273 Routes)"]
        OrchLoop["Project Orchestrator Loop (engine.py)"]
        ObsLoop["System Observatory Loop (observatory/engine.py)"]
        Services["Domain Services (app/services/** - 117 files)"]
        SQLite[("qwen_collective.db (SQLite WAL, v0 + M01..M28)")]
        Vaults[("CAS Blobs + Knowledge Vault + Workspaces")]
    end
    subgraph LocalGPU["Local GPU Worker (qc_gpu_worker :8091)"]
        GPUDaemon["FastAPI Daemon + RadixSlotRouter"]
        LlamaSrv["llama-server.exe (CUDA :8092 in Windows Job Object)"]
    end
    subgraph RemoteNodes["Remote Nodes (Linux VPS & qwen-laptop)"]
        VPSAgent["vps_agent Pull Daemon + OfflineBuffer SQLite"]
        Sandbox["bwrap Linux Sandbox / Protected Repo Verifier (SSH)"]
    end

    Browser -->|"qc_session + X-CSRF-Token"| MW --> Routers --> Services
    OrchLoop --> Services
    ObsLoop --> Services
    Services --> SQLite
    Services --> Vaults
    Services -->|"HTTP :8091 (OpenAI / Ollama compat)"| GPUDaemon --> LlamaSrv
    VPSAgent -->|"Bearer Token Pull (/api/v1/worker/*)"| Routers
    Services -->|"Paramiko SSH (hardware_probe / studio verifier)"| Sandbox
```

## 2. Pull-Based Worker Lease & Provenance Execution Flow

```mermaid
sequenceDiagram
    participant Op as Operator / Orchestrator
    participant Ctl as Control Server (SQLite WAL)
    participant Agt as vps_agent Worker
    participant CAS as CAS Artifact Vault
    Op->>Ctl: Create/Enqueue Task (status='queued')
    Agt->>Ctl: POST /api/v1/worker/tasks/lease (Bearer node token)
    Ctl-->>Agt: BEGIN IMMEDIATE -> task_leases row + fencing lease_id
    Agt->>Ctl: POST /api/v1/worker/tasks/{id}/authorize-script (nonce + manifest)
    Agt->>Agt: Execute in bounded sandbox + periodic lease heartbeats
    Agt->>CAS: POST /api/v1/worker/tasks/{id}/artifacts (SHA-256 verified)
    Agt->>Ctl: POST /api/v1/worker/tasks/{id}/submit (idempotency_key + execution receipt)
    Ctl->>Ctl: native_output_provenance & evaluator gate -> Deliverable
```
