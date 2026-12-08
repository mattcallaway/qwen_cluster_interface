# Intelligence-Driven Investigation Queue (`IQ-01 .. IQ-10`)

- **Status**: `COMPLETED (10/10 Units Completed)`
- **Audited Branch**: `audit/cis-deep-2026-12-08` (from `feat/codebase-intelligence` @ `33e96f7a144a`)
- **Completed At**: `2026-12-08T05:35:00Z`

| Unit | Title | Subsystems | Status | Findings Discovered |
|---|---|---|---|---|
| `IQ-01` | All 285 HTTP Routes: Authentication, Principal Scope (Worker vs Human Operator), CSRF, Input Validation & Error Leakage | `auth_security`, `core_control_server`, `orchestration`, `work_mode`, `standing_watch`, `studio_verifier`, `file_ingestion`, `worker_leases`, `qc_gpu_worker`, `legacy_vps_worker` | `COMPLETED` | `CIS-AUD-0002`, `CIS-AUD-0015`, `CIS-AUD-0029`, `CIS-AUD-0030` |
| `IQ-02` | Inference Routing, Tiered Failover, Model Router, Deliberate Chat & Context Packet Pipeline | `inference_routing`, `knowledge_memory` | `COMPLETED` | `CIS-AUD-0008`, `CIS-AUD-0009`, `CIS-AUD-0027`, `CIS-AUD-0031`, `CIS-AUD-0032`, `CIS-AUD-0033` |
| `IQ-03` | Autonomous Project Orchestrator, Deliberate Loop, Planner, Task Graph, Intake, Evaluator, Approval & Working Memory | `orchestration` | `COMPLETED` | `CIS-AUD-0010`, `CIS-AUD-0021`, `CIS-AUD-0022`, `CIS-AUD-0023`, `CIS-AUD-0035` |
| `IQ-04` | Work Mode Compositional DAG, Standing Watch, Multi-Format File Ingestion & Software Studio Verifier | `work_mode`, `standing_watch`, `file_ingestion`, `studio_verifier` | `COMPLETED` | `CIS-AUD-0003`, `CIS-AUD-0006`, `CIS-AUD-0007`, `CIS-AUD-0021`, `CIS-AUD-0022`, `CIS-AUD-0035`, `CIS-AUD-0036` |
| `IQ-05` | Worker Lease Protocol, Remote `vps_agent` Daemon, OS Sandboxes & Local CUDA `qc_gpu_worker` Concurrency | `worker_leases`, `vps_agent`, `qc_gpu_worker`, `legacy_vps_worker` | `COMPLETED` | `CIS-AUD-0017`, `CIS-AUD-0018`, `CIS-AUD-0019`, `CIS-AUD-0020` |
| `IQ-06` | Autonomous Web Research, Search Providers, Crawler/SSRF Policy, Extraction, Citations & Checkpoints | `research` | `COMPLETED` | `CIS-AUD-0010`, `CIS-AUD-0011`, `CIS-AUD-0012`, `CIS-AUD-0013`, `CIS-AUD-0034` |
| `IQ-07` | Project Intelligence: Projects, Tasks, Metrics, Proposals, Learning, Knowledge Store & CAS Artifacts/Deliverables | `projects_tasks_metrics`, `knowledge_memory`, `artifacts_deliverables` | `COMPLETED` | `CIS-AUD-0004`, `CIS-AUD-0014`, `CIS-AUD-0016`, `CIS-AUD-0027`, `CIS-AUD-0028`, `CIS-AUD-0037`, `CIS-AUD-0040` |
| `IQ-08` | System Observatory, Fleet Machines, Infrastructure SSH Probes, Backups, Database Transactions & Operational Scripts | `observatory`, `machines_infrastructure`, `core_control_server`, `scripts_ops`, `service_deployment` | `COMPLETED` | `CIS-AUD-0001`, `CIS-AUD-0005`, `CIS-AUD-0024`, `CIS-AUD-0027`, `CIS-AUD-0038`, `CIS-AUD-0039`, `CIS-AUD-0040` |
| `IQ-09` | Paged KV Cache Manager & Distributed Pipeline-Parallel Inference Runtime | `paged_kv`, `pipeline_parallel` | `COMPLETED` | `CIS-AUD-0025`, `CIS-AUD-0026` |
| `IQ-10` | Frontend UI Templates & JS Client Contracts, Orphaned Code Verification & Test Suite Failure Forensics | `web_ui`, `tests` | `COMPLETED` | `CIS-AUD-0011`, `CIS-AUD-0030`, `CIS-AUD-0040` |
