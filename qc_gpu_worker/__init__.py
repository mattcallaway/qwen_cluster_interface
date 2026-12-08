"""First-Party Local GPU Inference Daemon (`qc_gpu_worker`) — Phase 4 / Increment 23.

Provides real 16-token Radix Paged-KV slot sharing (`AUD-09`), grammar/JSON-schema constrained
decoding, adaptive 4 GB GTX 1650 SUPER VRAM layer budgeting, and `<50 ms` hardware token-loop
cancellation (`AUD-11a`) backed by `llama.cpp` CUDA 12 (`llama-server.exe`).
"""
__version__ = "1.0.0"
