"""Adaptive 4 GB NVIDIA GTX 1650 SUPER VRAM Planner & Local GGUF Model Discovery.

Resolves existing SHA-256 GGUF model blobs directly from `~/.ollama/models` (zero duplicate
downloads), probes real-time available WDDM VRAM via `nvidia-smi`, and computes safe
`n_gpu_layers` (`-ngl`) and quantized `q8_0` KV-cache slot budgets so `llama-server.exe`
never OOMs alongside Windows desktop apps, browsers, or Plex Transcoder.
"""
from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional


DEFAULT_WDDM_RESERVE_MB = 360
# Approximate transformer block counts for Qwen 2.5 architectures (plus output head)
KNOWN_MODEL_LAYERS: Dict[str, int] = {
    "0.5b": 25,
    "1.5b": 29,
    "3b": 37,
    "7b": 29,
}


@dataclass(frozen=True)
class LocalGGUFModel:
    tag: str
    blob_path: Path
    sha256_digest: str
    size_bytes: int

    @property
    def size_mb(self) -> float:
        return round(self.size_bytes / (1024.0 * 1024.0), 1)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "tag": self.tag,
            "blob_path": str(self.blob_path),
            "sha256_digest": self.sha256_digest,
            "size_bytes": self.size_bytes,
            "size_mb": self.size_mb,
        }


@dataclass(frozen=True)
class VRAMAllocationPlan:
    gpu_name: str
    driver_version: str
    total_vram_mb: int
    free_vram_mb: int
    used_vram_mb: int
    model_tag: str
    model_size_mb: float
    total_model_layers: int
    n_gpu_layers: int
    full_gpu_offload: bool
    parallel_slots: int
    per_slot_ctx: int
    total_ctx: int
    kv_cache_type: str
    estimated_kv_vram_mb: int
    wddm_reserve_mb: int

    def to_dict(self) -> Dict[str, Any]:
        return {
            "gpu_name": self.gpu_name,
            "driver_version": self.driver_version,
            "total_vram_mb": self.total_vram_mb,
            "free_vram_mb": self.free_vram_mb,
            "used_vram_mb": self.used_vram_mb,
            "model_tag": self.model_tag,
            "model_size_mb": self.model_size_mb,
            "total_model_layers": self.total_model_layers,
            "n_gpu_layers": self.n_gpu_layers,
            "full_gpu_offload": self.full_gpu_offload,
            "parallel_slots": self.parallel_slots,
            "per_slot_ctx": self.per_slot_ctx,
            "total_ctx": self.total_ctx,
            "kv_cache_type": self.kv_cache_type,
            "estimated_kv_vram_mb": self.estimated_kv_vram_mb,
            "wddm_reserve_mb": self.wddm_reserve_mb,
        }


def resolve_operator_home_candidates() -> List[Path]:
    """Return candidate home directories across interactive users and Windows `LocalSystem` services."""
    homes: List[Path] = []
    env_home = os.getenv("QC_OPERATOR_HOME", "").strip()
    if env_home:
        homes.append(Path(env_home))
    homes.append(Path.home())
    try:
        from app.config import settings
        for anc in Path(settings.data_dir).resolve().parents:
            if anc.name.lower() == ".qwen-collective" and anc.parent != anc:
                homes.append(anc.parent)
                break
    except Exception:
        pass
    users_dir = Path("C:/Users")
    if users_dir.is_dir():
        for child in sorted(users_dir.iterdir()):
            if child.is_dir() and (child / ".ollama" / "models").is_dir():
                homes.append(child)
    deduped: List[Path] = []
    seen: set[str] = set()
    for h in homes:
        key = str(h).lower()
        if key not in seen:
            seen.add(key)
            deduped.append(h)
    return deduped


def resolve_llama_server_binary() -> Optional[Path]:
    """Locate `llama-server.exe` (or POSIX `llama-server`) in `QC_LLAMA_SERVER_BIN` or `~/.qwen-collective/gpu_runtime`."""
    explicit = os.getenv("QC_LLAMA_SERVER_BIN", "").strip()
    if explicit:
        p = Path(explicit)
        if p.is_file():
            return p.resolve()

    exe_name = "llama-server.exe" if os.name == "nt" else "llama-server"
    for home in resolve_operator_home_candidates():
        rt_dir = home / ".qwen-collective" / "gpu_runtime"
        if rt_dir.is_dir():
            for match in sorted(rt_dir.rglob(exe_name), reverse=True):
                if match.is_file():
                    return match.resolve()
    return None


def resolve_cuda_dll_directories() -> List[Path]:
    """Locate CUDA 12 runtime DLL directories (including local Ollama `cuda_v12` and NVIDIA Toolkit)."""
    dirs: List[Path] = []
    explicit = os.getenv("QC_CUDA_DLL_DIR", "").strip()
    if explicit and Path(explicit).is_dir():
        dirs.append(Path(explicit).resolve())

    for home in resolve_operator_home_candidates():
        ollama_cuda12 = home / "AppData" / "Local" / "Programs" / "Ollama" / "lib" / "ollama" / "cuda_v12"
        if ollama_cuda12.is_dir():
            dirs.append(ollama_cuda12.resolve())

    toolkit_root = Path("C:/Program Files/NVIDIA GPU Computing Toolkit/CUDA")
    if toolkit_root.is_dir():
        for sub in sorted(toolkit_root.glob("v12*/bin"), reverse=True):
            if sub.is_dir():
                dirs.append(sub.resolve())
    return dirs


def discover_local_gguf_models(ollama_models_dir: Optional[Path] = None) -> Dict[str, LocalGGUFModel]:
    """Discover verified `b'GGUF'` model weight blobs from local Ollama manifests without duplicating storage."""
    roots: List[Path] = []
    if ollama_models_dir is not None:
        roots.append(Path(ollama_models_dir))
    env_dir = os.getenv("QC_OLLAMA_MODELS_DIR", "").strip()
    if env_dir:
        roots.append(Path(env_dir))
    for home in resolve_operator_home_candidates():
        roots.append(home / ".ollama" / "models")

    discovered: Dict[str, LocalGGUFModel] = {}
    for root in roots:
        lib_dir = root / "manifests" / "registry.ollama.ai" / "library"
        blobs_dir = root / "blobs"
        if not lib_dir.is_dir() or not blobs_dir.is_dir():
            continue
        for family_dir in sorted(lib_dir.iterdir()):
            if not family_dir.is_dir():
                continue
            for tag_file in sorted(family_dir.iterdir()):
                if not tag_file.is_file():
                    continue
                tag_name = f"{family_dir.name}:{tag_file.name}"
                if tag_name in discovered:
                    continue
                try:
                    manifest = json.loads(tag_file.read_text(encoding="utf-8"))
                except Exception:
                    continue
                for layer in manifest.get("layers", []):
                    media = str(layer.get("mediaType") or "")
                    raw_digest = str(layer.get("digest") or "")
                    if "model" not in media or not raw_digest.startswith("sha256:"):
                        continue
                    sha_hex = raw_digest.split(":", 1)[1].strip().lower()
                    blob_path = blobs_dir / f"sha256-{sha_hex}"
                    if not blob_path.is_file():
                        continue
                    try:
                        with blob_path.open("rb") as bf:
                            magic = bf.read(4)
                        if magic != b"GGUF":
                            continue
                        sz = blob_path.stat().st_size
                    except OSError:
                        continue
                    discovered[tag_name] = LocalGGUFModel(
                        tag=tag_name,
                        blob_path=blob_path.resolve(),
                        sha256_digest=sha_hex,
                        size_bytes=sz,
                    )
                    break
    return discovered


def probe_nvidia_vram(
    runner_fn: Optional[Callable[[List[str]], str]] = None,
) -> Dict[str, Any]:
    """Query `nvidia-smi` for total, free, and used VRAM in MiB."""
    cmd = [
        "nvidia-smi",
        "--query-gpu=name,driver_version,memory.total,memory.free,memory.used",
        "--format=csv,noheader,nounits",
    ]
    try:
        if runner_fn is not None:
            raw = runner_fn(cmd)
        else:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=4, check=True)
            raw = proc.stdout
        first_line = next((ln.strip() for ln in raw.splitlines() if ln.strip()), "")
        parts = [p.strip() for p in first_line.split(",")]
        if len(parts) >= 5:
            return {
                "available": True,
                "gpu_name": parts[0],
                "driver_version": parts[1],
                "total_vram_mb": int(float(parts[2])),
                "free_vram_mb": int(float(parts[3])),
                "used_vram_mb": int(float(parts[4])),
            }
    except Exception as exc:
        return {
            "available": False,
            "gpu_name": "CPU Fallback",
            "driver_version": "n/a",
            "total_vram_mb": 0,
            "free_vram_mb": 0,
            "used_vram_mb": 0,
            "error": str(exc),
        }
    return {
        "available": False,
        "gpu_name": "Unknown",
        "driver_version": "n/a",
        "total_vram_mb": 0,
        "free_vram_mb": 0,
        "used_vram_mb": 0,
    }


def _estimate_total_layers(model_tag: str) -> int:
    lower = model_tag.lower()
    for suffix, count in KNOWN_MODEL_LAYERS.items():
        if suffix in lower:
            return count
    return 33


def plan_gtx_vram_allocation(
    *,
    model_tag: str,
    model_size_mb: float,
    vram_probe: Dict[str, Any],
    parallel_slots: int = 4,
    per_slot_ctx: int = 2048,
    wddm_reserve_mb: int = DEFAULT_WDDM_RESERVE_MB,
    kv_cache_type: str = "q8_0",
) -> VRAMAllocationPlan:
    """Compute non-OOM `n_gpu_layers` and `q8_0` KV-cache budget for a 4 GB WDDM GPU."""
    slots = max(1, min(8, int(parallel_slots)))
    slot_ctx = max(512, min(8192, int(per_slot_ctx)))
    total_ctx = slots * slot_ctx
    total_layers = _estimate_total_layers(model_tag)

    # With q8_0 KV quantization on Qwen2.5 GQA (2 KV heads on 1.5B/3B), 8192 total KV tokens use ~110-160 MiB
    bytes_per_token_est = 18_432 if kv_cache_type == "q8_0" else 36_864
    est_kv_mb = max(48, int((total_ctx * bytes_per_token_est) / (1024 * 1024)) + 48)

    total_vram = int(vram_probe.get("total_vram_mb") or 0)
    free_vram = int(vram_probe.get("free_vram_mb") or 0)
    used_vram = int(vram_probe.get("used_vram_mb") or 0)

    usable_for_weights = free_vram - int(wddm_reserve_mb) - est_kv_mb
    if usable_for_weights <= 64 or not vram_probe.get("available", True):
        ngl = 0
        full_offload = False
    elif usable_for_weights >= (model_size_mb + 80):
        ngl = 99  # Offload all transformer + output layers to CUDA0
        full_offload = True
    else:
        mb_per_layer = max(24.0, float(model_size_mb) / float(total_layers))
        ngl = max(1, min(total_layers - 1, int(usable_for_weights // mb_per_layer)))
        full_offload = False

    return VRAMAllocationPlan(
        gpu_name=str(vram_probe.get("gpu_name") or "CUDA0"),
        driver_version=str(vram_probe.get("driver_version") or "unknown"),
        total_vram_mb=total_vram,
        free_vram_mb=free_vram,
        used_vram_mb=used_vram,
        model_tag=model_tag,
        model_size_mb=round(float(model_size_mb), 1),
        total_model_layers=total_layers,
        n_gpu_layers=ngl,
        full_gpu_offload=full_offload,
        parallel_slots=slots,
        per_slot_ctx=slot_ctx,
        total_ctx=total_ctx,
        kv_cache_type=kv_cache_type,
        estimated_kv_vram_mb=est_kv_mb,
        wddm_reserve_mb=int(wddm_reserve_mb),
    )
