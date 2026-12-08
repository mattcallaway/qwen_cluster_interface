# 12 — Updated CIS Audit Coverage Ledger & Remaining Blind Spots

## 1. Quantified Coverage Transformation (Persisted in CIS `audit_coverage` & `manual_reviews.json`)

| Target Kind | Total Active Targets | Prior Audit `L3+` | Post-Audit `L3+` (`Logic Reviewed`) | Post-Audit `L4+` (`Execution Traced`) | Post-Audit `L5` (`Behavior Verified`) | Remaining `< L3` |
|---|---:|---:|---:|---:|---:|---:|
| **Production / Repo Files** | `266` | `27` (`10.2%`) | **`221` (`83.1%`)** | **`206`** | **`48`** | `45` |
| **HTTP Routes (3 FastAPI Apps)** | `285` | `0` (`0.0%`) | **`285` (`100.0%`)** | `0` | `0` | **`0`** |
| **End-to-End Features** | `18` | `0` (`0.0%`) | **`18` (`100.0%`)** | **`18` (`100.0%`)** | `0` | **`0`** |

### Accounting for the Remaining `45` Non-Test Files at `L1/L2`
In strict compliance with honest coverage accounting, we did **not** inflate non-application files to `L3`. All `45` remaining `< L3` files are non-application support/tooling artifacts (`codebase_intelligence` (25), `core_control_server` (7), `root_misc` (1), `scripts_ops` (5), `service_deployment` (5), `web_ui` (2)):
- `25` CIS indexer/analyzer files under `tools/codebase_intelligence/` (validated via `validate_index.py` `9/9` checks and `test_cis_system.py` `3/3` tests).
- Static stylesheets (`app/static/css/*`), packaging/config templates (`.env.example`, `.gitignore`, `requirements*.txt`), legacy PowerShell utility helpers, and service wrapper manifests (`service/*`).
- **Zero (`0`) active Python modules, HTML templates, or JS bundles in `app/`, `vps_agent/`, `qc_gpu_worker/`, or `worker/` remain unreviewed!**

## 2. Honest Accounting of Remaining Runtime Blind Spots

Even with 100% of application source modules reviewed at `L3–L5`, static trace + isolated harness reproduction cannot substitute for live multi-host testing in the following areas:
1. **Live Multi-GPU / CUDA `llama-server.exe` Hardware Timing**: `CIS-AUD-0020` (`RadixSlotRouter` busy-slot collision and `/slots/{id}?action=erase` timing) was proven by code/async-flow analysis (`L4`), not yet stress-tested against a live physical NVIDIA GPU running `llama-server.exe` with concurrent token streams.
2. **Live Remote Linux VPS `systemd` / `bubblewrap` Kernel Namespaces**: `CIS-AUD-0019` (`WindowsJob` crash on Linux and `/etc/qwen-collective` bind exposure) must be verified on an actual Linux VPS host running `qwen-worker.service` with unprivileged user namespaces and `cgroup v2`.
3. **Live Headless Chromium Redirect Behavior**: `CIS-AUD-0012` (`bypass: ""` vs `bypass: "<-loopback>"`) should be verified against an installed Playwright Chromium binary attempting a `302 -> http://127.0.0.1` redirect through `BrowserPinningProxy`.
4. **Live Multi-Node Tailscale Partition Recovery**: `CIS-AUD-0017` and `CIS-AUD-0018` should be verified under simulated packet drop between a remote `VPSWorkerAgent` and the Windows controller.
