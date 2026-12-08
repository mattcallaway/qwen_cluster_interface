"""CLI Entrypoint for Qwen Collective First-Party GPU Worker (`python -m qc_gpu_worker`).

Includes PID-recycling-safe singleton locking (informed by our Windows Desktop Companion fix!)
and clean `llama-server.exe` teardown on shutdown.
"""
from __future__ import annotations

import argparse
import ctypes
import logging
import os
import sys
from pathlib import Path

import uvicorn

from qc_gpu_worker.daemon import LlamaCppEngineSupervisor, create_gpu_worker_app


def _is_python_pid_alive(pid: int) -> bool:
    """PID-recycling-safe check verifying the process is STILL_ACTIVE (259) and is a Python interpreter."""
    if pid <= 0:
        return False
    if os.name == "nt":
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        STILL_ACTIVE = 259
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
        if not handle:
            return False
        try:
            exit_code = ctypes.c_ulong(0)
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)) or exit_code.value != STILL_ACTIVE:
                return False
            buf = ctypes.create_unicode_buffer(1024)
            sz = ctypes.c_ulong(1024)
            if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(sz)):
                exe_lower = buf.value.lower()
                return "python" in exe_lower
            return True
        finally:
            kernel32.CloseHandle(handle)
    else:
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False


def main() -> int:
    parser = argparse.ArgumentParser(description="Qwen Collective First-Party GPU Inference Daemon")
    parser.add_argument("--host", default=os.getenv("QC_GPU_WORKER_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("QC_GPU_WORKER_PORT", "8091")))
    parser.add_argument("--engine-port", type=int, default=int(os.getenv("QC_GPU_ENGINE_PORT", "8092")))
    parser.add_argument("--model", default=os.getenv("QC_GPU_DEFAULT_MODEL", "qwen2.5:1.5b"))
    parser.add_argument("--slots", type=int, default=int(os.getenv("QC_GPU_PARALLEL_SLOTS", "4")))
    parser.add_argument("--slot-ctx", type=int, default=int(os.getenv("QC_GPU_PER_SLOT_CTX", "2048")))
    parser.add_argument(
        "--runtime-dir",
        default=os.getenv("QC_GPU_RUNTIME_DIR", str(Path.home() / ".qwen-collective" / "gpu_worker_data")),
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    rt_dir = Path(args.runtime_dir).resolve()
    rt_dir.mkdir(parents=True, exist_ok=True)
    pid_file = rt_dir / "qc_gpu_worker.pid"

    if pid_file.is_file():
        try:
            old_pid = int(pid_file.read_text(encoding="utf-8").strip())
            if old_pid != os.getpid() and _is_python_pid_alive(old_pid):
                logging.info("qc_gpu_worker is already running (PID %s); exiting cleanly.", old_pid)
                return 0
        except Exception:
            pass

    pid_file.write_text(str(os.getpid()), encoding="utf-8")
    sup = LlamaCppEngineSupervisor(
        runtime_dir=rt_dir,
        engine_host="127.0.0.1",
        engine_port=args.engine_port,
        preferred_model=args.model,
        parallel_slots=args.slots,
        per_slot_ctx=args.slot_ctx,
    )
    try:
        sup.start_or_switch_model(args.model)
        app = create_gpu_worker_app(sup)
        uvicorn.run(app, host=args.host, port=args.port, log_level="info")
        return 0
    finally:
        sup.stop()
        try:
            if pid_file.is_file() and pid_file.read_text(encoding="utf-8").strip() == str(os.getpid()):
                pid_file.unlink()
        except Exception:
            pass


if __name__ == "__main__":
    sys.exit(main())
