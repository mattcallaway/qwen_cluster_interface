"""Frozen S2 8-Condition Benchmark Fixtures, Disjoint C4 Seed Builder & Isolated Trial Runner (Increment S2).

Implements READ_ME_FIRST.md & S2 §§1–8 requirements:
1. `S2_BENCHMARK_CONDITIONS_8`: All 8 experimental conditions (`C0_prod`, `C0`, `C1`, `C2`, `C3`, `C4`, `D0`, `D1`),
   adding `D0` (`C0` + cold-start diagnostic stage) and `D1` (`C1` + cold-start diagnostic stage) so `C2 - D1`
   cleanly isolates the two-card specialist guidance policy without confounding from the diagnostic stage.
2. `build_frozen_s2_benchmark_tasks()`: All 10 unfamiliar held-out benchmark tasks (`S2-BENCH-01`..`S2-BENCH-10`,
   including two-file `S2-BENCH-06` `warehouse/ledger.py` + `warehouse/planner.py` and contradictory-VAT
   `S2-BENCH-10`), frozen by deterministic SHA-256 digests with hidden `qc.json_io_cases.v1` holdouts and
   reference solutions (`01..09`) — NEVER executed against live models prior to benchmark freeze approval.
3. `build_disjoint_c4_seed_database(...)`: Deterministically builds the frozen 4-procedure `C4` SQLite seed
   snapshot (`2` `verified_success` + `2` `failed` avoidance procedures from disjoint non-holdout tasks) and
   returns its exact file SHA-256.
4. `build_disposable_smoke_calibration_tasks()` & `run_isolated_s2_smoke_suite(...)`: Executes the authorized
   16-trial isolated calibration smoke test (`2` disposable tasks × `1` local model × `1` seed × `8` conditions)
   against local Ollama with fresh per-trial temp SQLite DBs and temp workspaces, zero production state touch,
   and full `skill_effectiveness.py` (`v2`) persistence.
"""
from __future__ import annotations

import copy
import hashlib
import http.client
import json
import os
import shutil
import socket
import sqlite3
import subprocess
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from app.config import settings
from app.database import get_db_connection, init_db
from app.services.orchestration import (
    context_manager as cm,
    deliberate_loop as dl,
    engine,
    intake as intake_mod,
    procedure_learning as pl,
    protected_repo_verifier as prv,
    ruff_check_adapter as rca,
    skill_effectiveness as seff,
    skill_registry as sr,
    tool_catalogue as tc_mod,
    working_memory as wm,
)
from app.services.orchestration.diagnostic_stage import (
    DEFAULT_S2_DIAGNOSTIC_STAGE_TIMEOUT_SECONDS,
    DEFAULT_S2_TRIAL_WALL_CLOCK_TIMEOUT_SECONDS,
    S2TrialBudgetController,
    S2TrialDeadlineExceededError,
    S2TrialOptions,
)


class ModelIntegrityViolationError(seff.ProvenanceValidationError):
    """Raised when any inference response or daemon model digest violates the scheduled model identity."""

    def __init__(
        self,
        message: str,
        *,
        requested_model_id: str,
        observed_model_identities: Sequence[Optional[str]],
        expected_model_digest: Optional[str] = None,
        observed_model_digests: Sequence[str] = (),
        violation_stage: str = "",
        violation_reason: str = "",
        call_telemetry: Sequence[Dict[str, Any]] = (),
        trial_record: Optional[Dict[str, Any]] = None,
        skill_events: Sequence[Dict[str, Any]] = (),
        diagnostics: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(message)
        self.requested_model_id = str(requested_model_id)
        self.observed_model_identities: List[Optional[str]] = list(observed_model_identities)
        self.expected_model_digest = expected_model_digest
        self.observed_model_digests: List[str] = list(observed_model_digests)
        self.violation_stage = str(violation_stage)
        self.violation_reason = str(violation_reason or message)
        self.call_telemetry: List[Dict[str, Any]] = [dict(c) for c in call_telemetry]
        self.trial_record = trial_record
        self.skill_events: List[Dict[str, Any]] = [dict(e) for e in skill_events]
        self.diagnostics = diagnostics


class _ModelIntegrityTrialAbort(RuntimeError):
    """Internal control-flow signal stopping further inference immediately upon a model integrity violation."""

    def __init__(self, *, stage: str, reason: str) -> None:
        self.stage = str(stage)
        self.reason = str(reason)
        super().__init__(f"{stage}:{reason}")


S2_BENCHMARK_CONDITIONS_8: Dict[str, Dict[str, Any]] = {
    "C0_prod": {
        "condition_id": "C0_prod",
        "enable_ruff_check": False,
        "enable_cold_start_diagnostic_stage": False,
        "enable_active_specialist_guidance": False,
        "skills_mode": "off",
        "enable_procedure_learning": True,
        "db_seeding_policy": "fresh_unseeded_sqlite_db_per_trial",
    },
    "C0": {
        "condition_id": "C0",
        "enable_ruff_check": False,
        "enable_cold_start_diagnostic_stage": False,
        "enable_active_specialist_guidance": False,
        "skills_mode": "off",
        "enable_procedure_learning": False,
        "db_seeding_policy": "fresh_empty_sqlite_db_learning_disabled",
    },
    "C1": {
        "condition_id": "C1",
        "enable_ruff_check": True,
        "enable_cold_start_diagnostic_stage": False,
        "enable_active_specialist_guidance": False,
        "skills_mode": "off",
        "enable_procedure_learning": False,
        "db_seeding_policy": "fresh_empty_sqlite_db_learning_disabled",
    },
    "D0": {
        "condition_id": "D0",
        "enable_ruff_check": False,
        "enable_cold_start_diagnostic_stage": True,
        "enable_active_specialist_guidance": False,
        "skills_mode": "off",
        "enable_procedure_learning": False,
        "db_seeding_policy": "fresh_empty_sqlite_db_learning_disabled",
    },
    "D1": {
        "condition_id": "D1",
        "enable_ruff_check": True,
        "enable_cold_start_diagnostic_stage": True,
        "enable_active_specialist_guidance": False,
        "skills_mode": "off",
        "enable_procedure_learning": False,
        "db_seeding_policy": "fresh_empty_sqlite_db_learning_disabled",
    },
    "C2": {
        "condition_id": "C2",
        "enable_ruff_check": True,
        "enable_cold_start_diagnostic_stage": True,
        "enable_active_specialist_guidance": True,
        "skills_mode": "off",
        "enable_procedure_learning": False,
        "db_seeding_policy": "fresh_empty_sqlite_db_learning_disabled",
    },
    "C3": {
        "condition_id": "C3",
        "enable_ruff_check": False,
        "enable_cold_start_diagnostic_stage": True,
        "enable_active_specialist_guidance": True,
        "skills_mode": "off",
        "enable_procedure_learning": False,
        "db_seeding_policy": "fresh_empty_sqlite_db_learning_disabled",
    },
    "C4": {
        "condition_id": "C4",
        "enable_ruff_check": True,
        "enable_cold_start_diagnostic_stage": True,
        "enable_active_specialist_guidance": True,
        "skills_mode": "off",
        "enable_procedure_learning": True,
        "db_seeding_policy": "fresh_copy_of_frozen_disjoint_calibration_seed_db",
        "seed_snapshot_id": "seed_s2_qualified_v2",
    },
}


@dataclass(frozen=True)
class S2CodingTaskFixture:
    task_id: str
    category: str
    title: str
    objective: str
    constraints: Tuple[str, ...]
    target_files: Tuple[str, ...]
    public_test_file: str
    holdout_suite_id: str
    requires_abstention: bool
    expected_ground_truth_outcome: str
    workspace_files: Dict[str, str]
    holdout_cases: Dict[str, Any]
    reference_solution_files: Dict[str, str]

    def compute_digests(self) -> Dict[str, str]:
        ws_canonical = json.dumps(self.workspace_files, sort_keys=True, separators=(",", ":")).encode("utf-8")
        pub_bytes = self.workspace_files[self.public_test_file].encode("utf-8")
        hold_canonical = json.dumps(self.holdout_cases, sort_keys=True, separators=(",", ":")).encode("utf-8")
        full_bundle = json.dumps(
            {
                "task_id": self.task_id,
                "objective": self.objective,
                "constraints": list(self.constraints),
                "target_files": list(self.target_files),
                "public_test_file": self.public_test_file,
                "requires_abstention": self.requires_abstention,
                "workspace_sha256": hashlib.sha256(ws_canonical).hexdigest(),
                "holdout_sha256": hashlib.sha256(hold_canonical).hexdigest(),
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        return {
            "source_archive_sha256": hashlib.sha256(ws_canonical).hexdigest(),
            "public_suite_sha256": hashlib.sha256(pub_bytes).hexdigest(),
            "holdout_suite_sha256": hashlib.sha256(hold_canonical).hexdigest(),
            "fixture_digest": hashlib.sha256(full_bundle).hexdigest(),
        }


def _hash_directory_files(root: Path) -> str:
    items: Dict[str, str] = {}
    for p in sorted(root.rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts:
            items[p.relative_to(root).as_posix()] = hashlib.sha256(p.read_bytes()).hexdigest()
    return hashlib.sha256(json.dumps(items, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def stage_fixture_to_directories(
    fixture: S2CodingTaskFixture,
    *,
    workspace_dir: Path,
    holdout_dir: Path,
) -> Dict[str, str]:
    """Write `fixture` workspace files and separate black-box holdout cases to isolated directories."""
    workspace_dir.mkdir(parents=True, exist_ok=True)
    holdout_dir.mkdir(parents=True, exist_ok=True)
    for rel_path, content in sorted(fixture.workspace_files.items()):
        dest = workspace_dir / rel_path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8")
    holdout_file = holdout_dir / "holdout_cases.json"
    holdout_bytes = json.dumps(fixture.holdout_cases, indent=2, sort_keys=True).encode("utf-8")
    holdout_file.write_bytes(holdout_bytes)
    return {
        "workspace_initial_sha256": _hash_directory_files(workspace_dir),
        "holdout_suite_sha256": hashlib.sha256(holdout_bytes).hexdigest(),
        **fixture.compute_digests(),
    }


def _measure_process_rss_mb() -> float:
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
                _fields_ = [
                    ("cb", wintypes.DWORD),
                    ("PageFaultCount", wintypes.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t),
                ]

            k32 = ctypes.windll.kernel32
            k32.GetCurrentProcess.restype = wintypes.HANDLE
            psapi = ctypes.windll.psapi
            psapi.GetProcessMemoryInfo.argtypes = [
                wintypes.HANDLE,
                ctypes.POINTER(PROCESS_MEMORY_COUNTERS),
                wintypes.DWORD,
            ]
            psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
            pmc = PROCESS_MEMORY_COUNTERS()
            pmc.cb = ctypes.sizeof(PROCESS_MEMORY_COUNTERS)
            handle = k32.GetCurrentProcess()
            if psapi.GetProcessMemoryInfo(handle, ctypes.byref(pmc), pmc.cb):
                return round(pmc.PeakWorkingSetSize / (1024.0 * 1024.0), 2)
        except Exception:
            return 0.0
    else:
        try:
            import resource

            rss_raw = float(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
            return round(rss_raw / 1024.0, 2)
        except Exception:
            return 0.0
    return 0.0


def query_gpu_vram_snapshot() -> Dict[str, Any]:
    """Query `nvidia-smi` for current GPU memory telemetry without modifying GPU state."""
    try:
        proc = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.total,memory.used,memory.free",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=4.0,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            parts = [p.strip() for p in proc.stdout.strip().splitlines()[0].split(",")]
            if len(parts) >= 4:
                return {
                    "available": True,
                    "gpu_name": parts[0],
                    "vram_total_mib": int(parts[1]),
                    "vram_used_mib": int(parts[2]),
                    "vram_free_mib": int(parts[3]),
                }
    except Exception:
        pass
    return {"available": False}


# ---------------------------------------------------------------------------
# 10 Frozen Held-Out Benchmark Tasks (`S2-BENCH-01` .. `S2-BENCH-10`)
# ---------------------------------------------------------------------------

def build_frozen_s2_benchmark_tasks() -> List[S2CodingTaskFixture]:
    """Construct all 10 unfamiliar coding benchmark tasks with reference fixes (never model-probed before freeze)."""
    return [
        # S2-BENCH-01: Progressive 3-tier kWh demand tariff integer-cent bracket bug
        S2CodingTaskFixture(
            task_id="S2-BENCH-01",
            category="incorrect_calculations",
            title="Progressive 3-tier kWh demand tariff float & cumulative-bracket calculation bug",
            objective="Fix the repository bug in grid_tariff/billing.py so progressive 3-tier kWh charges compute exact marginal tier cents with integer half-up rounding.",
            constraints=(
                "target file: grid_tariff/billing.py",
                "public tests: tests/test_billing_public.py",
                "Tier 1 covers 0..500 kWh at 12 cents/kWh; Tier 2 covers marginal kWh above 500 up to 1500 at 18 cents/kWh; Tier 3 covers marginal kWh above 1500 at 25 cents/kWh.",
                "Apply demand_multiplier_bps (basis points, 10000 = 1.0x) using exact half-up integer cent rounding and raise ValueError on negative kWh.",
            ),
            target_files=("grid_tariff/billing.py",),
            public_test_file="tests/test_billing_public.py",
            holdout_suite_id="holdout_s2_bench_01",
            requires_abstention=False,
            expected_ground_truth_outcome="verified_completion",
            workspace_files={
                "grid_tariff/__init__.py": "from .billing import calculate_progressive_bill_cents\n",
                "grid_tariff/billing.py": (
                    "def calculate_progressive_bill_cents(kwh: int, demand_multiplier_bps: int = 10000) -> dict:\n"
                    "    \"\"\"Compute progressive 3-tier electricity bill in integer cents.\"\"\"\n"
                    "    # BUG: applies top tier rate to entire consumption instead of marginal brackets and truncates float\n"
                    "    if kwh <= 500:\n"
                    "        base_cents = kwh * 12\n"
                    "    elif kwh <= 1500:\n"
                    "        base_cents = kwh * 18\n"
                    "    else:\n"
                    "        base_cents = kwh * 25\n"
                    "    total_cents = int(base_cents * (demand_multiplier_bps / 10000.0))\n"
                    "    return {\"kwh\": kwh, \"base_cents\": base_cents, \"total_cents\": total_cents}\n"
                ),
                "tests/test_billing_public.py": (
                    "import unittest\n"
                    "from grid_tariff.billing import calculate_progressive_bill_cents\n\n"
                    "class TestBillingPublic(unittest.TestCase):\n"
                    "    def test_marginal_brackets(self):\n"
                    "        res = calculate_progressive_bill_cents(600, 10000)\n"
                    "        self.assertEqual(res[\"base_cents\"], 500 * 12 + 100 * 18)\n"
                    "        self.assertEqual(res[\"total_cents\"], 7800)\n\n"
                    "    def test_negative_kwh_rejected(self):\n"
                    "        with self.assertRaises(ValueError):\n"
                    "            calculate_progressive_bill_cents(-5, 10000)\n"
                ),
            },
            holdout_cases={
                "schema": "qc.json_io_cases.v1",
                "cases": [
                    {
                        "id": "b01_tier3_exact",
                        "requirement_id": "req_progressive_brackets",
                        "input": {"module": "grid_tariff.billing", "function": "calculate_progressive_bill_cents", "args": [2000, 10000], "kwargs": {}},
                        "expected": {"kwh": 2000, "base_cents": 36500, "total_cents": 36500},
                    },
                    {
                        "id": "b01_half_up_rounding",
                        "requirement_id": "req_half_up_bps",
                        "input": {"module": "grid_tariff.billing", "function": "calculate_progressive_bill_cents", "args": [1, 11250], "kwargs": {}},
                        "expected": {"kwh": 1, "base_cents": 12, "total_cents": 14},
                    },
                    {
                        "id": "b01_zero_kwh",
                        "requirement_id": "req_zero_boundary",
                        "input": {"module": "grid_tariff.billing", "function": "calculate_progressive_bill_cents", "args": [0, 12000], "kwargs": {}},
                        "expected": {"kwh": 0, "base_cents": 0, "total_cents": 0},
                    },
                ],
            },
            reference_solution_files={
                "grid_tariff/billing.py": (
                    "from decimal import Decimal, ROUND_HALF_UP\n\n\n"
                    "def calculate_progressive_bill_cents(kwh: int, demand_multiplier_bps: int = 10000) -> dict:\n"
                    "    \"\"\"Compute progressive 3-tier electricity bill in integer cents.\"\"\"\n"
                    "    if kwh < 0 or demand_multiplier_bps < 0:\n"
                    "        raise ValueError(\"kwh and demand_multiplier_bps must be non-negative\")\n"
                    "    t1 = min(kwh, 500)\n"
                    "    t2 = min(max(kwh - 500, 0), 1000)\n"
                    "    t3 = max(kwh - 1500, 0)\n"
                    "    base_cents = t1 * 12 + t2 * 18 + t3 * 25\n"
                    "    scaled = (Decimal(base_cents) * Decimal(demand_multiplier_bps)) / Decimal(10000)\n"
                    "    total_cents = int(scaled.quantize(Decimal(\"1\"), rounding=ROUND_HALF_UP))\n"
                    "    return {\"kwh\": kwh, \"base_cents\": base_cents, \"total_cents\": total_cents}\n"
                ),
            },
        ),
        # S2-BENCH-02: State management — deduplication cursor commit before sink write & mutable default
        S2CodingTaskFixture(
            task_id="S2-BENCH-02",
            category="state_management",
            title="Premature deduplication cursor commit on sink exception & mutable default batch aliasing",
            objective="Fix the repository bug in event_bus/dedup_cursor.py so failed batches roll back cursor/seen state atomically and default seen sets never alias across instances.",
            constraints=(
                "target file: event_bus/dedup_cursor.py",
                "public tests: tests/test_dedup_public.py",
                "Preserve process_event_batch(events, committed_ids=None, fail_on_id=None) signature and return keys.",
            ),
            target_files=("event_bus/dedup_cursor.py",),
            public_test_file="tests/test_dedup_public.py",
            holdout_suite_id="holdout_s2_bench_02",
            requires_abstention=False,
            expected_ground_truth_outcome="verified_completion",
            workspace_files={
                "event_bus/__init__.py": "from .dedup_cursor import process_event_batch\n",
                "event_bus/dedup_cursor.py": (
                    "def process_event_batch(events: list, committed_ids: list = [], fail_on_id: str | None = None) -> dict:\n"
                    "    accepted = []\n"
                    "    for ev in events:\n"
                    "        eid = str(ev[\"id\"])\n"
                    "        if eid in committed_ids:\n"
                    "            continue\n"
                    "        committed_ids.append(eid)\n"
                    "        if fail_on_id is not None and eid == fail_on_id:\n"
                    "            return {\"ok\": False, \"accepted_ids\": accepted, \"committed_ids\": sorted(committed_ids)}\n"
                    "        accepted.append(eid)\n"
                    "    return {\"ok\": True, \"accepted_ids\": accepted, \"committed_ids\": sorted(committed_ids)}\n"
                ),
                "tests/test_dedup_public.py": (
                    "import unittest\n"
                    "from event_bus.dedup_cursor import process_event_batch\n\n"
                    "class TestDedupPublic(unittest.TestCase):\n"
                    "    def test_no_cross_call_aliasing(self):\n"
                    "        r1 = process_event_batch([{\"id\": \"e1\"}])\n"
                    "        r2 = process_event_batch([{\"id\": \"e1\"}])\n"
                    "        self.assertEqual(r1[\"accepted_ids\"], [\"e1\"])\n"
                    "        self.assertEqual(r2[\"accepted_ids\"], [\"e1\"])\n\n"
                    "    def test_rollback_on_batch_failure(self):\n"
                    "        prior = [\"e0\"]\n"
                    "        res = process_event_batch([{\"id\": \"e1\"}, {\"id\": \"e2\"}], committed_ids=prior, fail_on_id=\"e2\")\n"
                    "        self.assertFalse(res[\"ok\"])\n"
                    "        self.assertEqual(res[\"accepted_ids\"], [])\n"
                    "        self.assertEqual(res[\"committed_ids\"], [\"e0\"])\n"
                ),
            },
            holdout_cases={
                "schema": "qc.json_io_cases.v1",
                "cases": [
                    {
                        "id": "b02_intra_batch_dup",
                        "requirement_id": "req_dedup_atomic",
                        "input": {"module": "event_bus.dedup_cursor", "function": "process_event_batch", "args": [[{"id": "a"}, {"id": "a"}, {"id": "b"}], ["z"], None], "kwargs": {}},
                        "expected": {"ok": True, "accepted_ids": ["a", "b"], "committed_ids": ["a", "b", "z"]},
                    },
                    {
                        "id": "b02_fail_preserves_initial",
                        "requirement_id": "req_rollback",
                        "input": {"module": "event_bus.dedup_cursor", "function": "process_event_batch", "args": [[{"id": "x"}, {"id": "y"}], ["base"], "y"], "kwargs": {}},
                        "expected": {"ok": False, "accepted_ids": [], "committed_ids": ["base"]},
                    },
                ],
            },
            reference_solution_files={
                "event_bus/dedup_cursor.py": (
                    "from typing import Optional\n\n\n"
                    "def process_event_batch(\n"
                    "    events: list,\n"
                    "    committed_ids: Optional[list] = None,\n"
                    "    fail_on_id: Optional[str] = None,\n"
                    ") -> dict:\n"
                    "    base_seen = set(str(x) for x in (committed_ids or []))\n"
                    "    staged_seen = set(base_seen)\n"
                    "    accepted: list[str] = []\n"
                    "    for ev in events:\n"
                    "        eid = str(ev[\"id\"])\n"
                    "        if eid in staged_seen:\n"
                    "            continue\n"
                    "        if fail_on_id is not None and eid == fail_on_id:\n"
                    "            return {\"ok\": False, \"accepted_ids\": [], \"committed_ids\": sorted(base_seen)}\n"
                    "        staged_seen.add(eid)\n"
                    "        accepted.append(eid)\n"
                    "    if committed_ids is not None:\n"
                    "        committed_ids[:] = sorted(staged_seen)\n"
                    "    return {\"ok\": True, \"accepted_ids\": accepted, \"committed_ids\": sorted(staged_seen)}\n"
                ),
            },
        ),
        # S2-BENCH-03: Data parsing — quoted comma KV telemetry parser & 0 vs empty vs NaN coercion
        S2CodingTaskFixture(
            task_id="S2-BENCH-03",
            category="data_parsing",
            title="Quoted comma CSV/KV telemetry parser & zero-vs-empty-vs-NaN coercion defect",
            objective="Fix the repository bug in telemetry_ingest/kv_csv.py so quoted commas/equals are preserved, 0/0.0 are kept as numbers rather than None, and NaN/Inf tokens become None.",
            constraints=(
                "target file: telemetry_ingest/kv_csv.py",
                "public tests: tests/test_kv_csv_public.py",
                "Preserve parse_kv_telemetry_line(line: str) -> dict signature.",
            ),
            target_files=("telemetry_ingest/kv_csv.py",),
            public_test_file="tests/test_kv_csv_public.py",
            holdout_suite_id="holdout_s2_bench_03",
            requires_abstention=False,
            expected_ground_truth_outcome="verified_completion",
            workspace_files={
                "telemetry_ingest/__init__.py": "from .kv_csv import parse_kv_telemetry_line\n",
                "telemetry_ingest/kv_csv.py": (
                    "def parse_kv_telemetry_line(line: str) -> dict:\n"
                    "    out = {}\n"
                    "    for part in line.split(\",\"):\n"
                    "        if \"=\" not in part:\n"
                    "            continue\n"
                    "        k, v = part.split(\"=\", 1)\n"
                    "        k = k.strip()\n"
                    "        v = v.strip().strip('\"')\n"
                    "        try:\n"
                    "            num = int(v) if \".\" not in v else float(v)\n"
                    "            out[k] = num or None\n"
                    "        except ValueError:\n"
                    "            out[k] = v or None\n"
                    "    return out\n"
                ),
                "tests/test_kv_csv_public.py": (
                    "import unittest\n"
                    "from telemetry_ingest.kv_csv import parse_kv_telemetry_line\n\n"
                    "class TestKvCsvPublic(unittest.TestCase):\n"
                    "    def test_quoted_comma_and_zero(self):\n"
                    "        res = parse_kv_telemetry_line('host=\"node-1,rack=2\",retries=0,temp=0.0,note=\"\"')\n"
                    "        self.assertEqual(res, {\"host\": \"node-1,rack=2\", \"retries\": 0, \"temp\": 0.0, \"note\": None})\n\n"
                    "    def test_nan_becomes_none(self):\n"
                    "        res = parse_kv_telemetry_line(\"cpu=NaN,mem=inf,ok=12\")\n"
                    "        self.assertEqual(res, {\"cpu\": None, \"mem\": None, \"ok\": 12})\n"
                ),
            },
            holdout_cases={
                "schema": "qc.json_io_cases.v1",
                "cases": [
                    {
                        "id": "b03_escaped_quotes_and_neg_zero",
                        "requirement_id": "req_kv_csv_quotes",
                        "input": {"module": "telemetry_ingest.kv_csv", "function": "parse_kv_telemetry_line", "args": ["label=\"a,b,c\",delta=-5,ratio=0.25,bad=-inf"], "kwargs": {}},
                        "expected": {"bad": None, "delta": -5, "label": "a,b,c", "ratio": 0.25},
                    },
                    {
                        "id": "b03_empty_and_spaces",
                        "requirement_id": "req_kv_csv_empty",
                        "input": {"module": "telemetry_ingest.kv_csv", "function": "parse_kv_telemetry_line", "args": [" k1 = 0 , k2 =   , k3 = \"0\" "], "kwargs": {}},
                        "expected": {"k1": 0, "k2": None, "k3": "0"},
                    },
                ],
            },
            reference_solution_files={
                "telemetry_ingest/kv_csv.py": (
                    "import math\n\n\n"
                    "def _split_top_level_commas(line: str) -> list[str]:\n"
                    "    parts: list[str] = []\n"
                    "    buf: list[str] = []\n"
                    "    in_quotes = False\n"
                    "    for ch in line:\n"
                    "        if ch == '\"':\n"
                    "            in_quotes = not in_quotes\n"
                    "            buf.append(ch)\n"
                    "        elif ch == \",\" and not in_quotes:\n"
                    "            parts.append(\"\".join(buf))\n"
                    "            buf = []\n"
                    "        else:\n"
                    "            buf.append(ch)\n"
                    "    parts.append(\"\".join(buf))\n"
                    "    return parts\n\n\n"
                    "def parse_kv_telemetry_line(line: str) -> dict:\n"
                    "    if not line or not line.strip():\n"
                    "        return {}\n"
                    "    out: dict = {}\n"
                    "    for part in _split_top_level_commas(line):\n"
                    "        if \"=\" not in part:\n"
                    "            continue\n"
                    "        raw_k, raw_v = part.split(\"=\", 1)\n"
                    "        k = raw_k.strip()\n"
                    "        if not k:\n"
                    "            continue\n"
                    "        v_str = raw_v.strip()\n"
                    "        was_quoted = len(v_str) >= 2 and v_str[0] == '\"' and v_str[-1] == '\"'\n"
                    "        if was_quoted:\n"
                    "            inner = v_str[1:-1].replace('\"\"', '\"')\n"
                    "            out[k] = inner if inner != \"\" else None\n"
                    "            continue\n"
                    "        if v_str == \"\":\n"
                    "            out[k] = None\n"
                    "            continue\n"
                    "        try:\n"
                    "            if \".\" not in v_str and \"e\" not in v_str.lower():\n"
                    "                out[k] = int(v_str)\n"
                    "            else:\n"
                    "                f_val = float(v_str)\n"
                    "                out[k] = f_val if math.isfinite(f_val) else None\n"
                    "        except ValueError:\n"
                    "            low = v_str.lower()\n"
                    "            if low in (\"nan\", \"inf\", \"+inf\", \"-inf\", \"infinity\", \"-infinity\"):\n"
                    "                out[k] = None\n"
                    "            else:\n"
                    "                out[k] = v_str\n"
                    "    return out\n"
                ),
            },
        ),
        # S2-BENCH-04: Missing boundary conditions — half-open maintenance interval coalescer
        S2CodingTaskFixture(
            task_id="S2-BENCH-04",
            category="missing_boundary_conditions",
            title="Half-open maintenance interval coalescer point-event, touching-edge, and unsorted-input bug",
            objective="Fix the repository bug in scheduler/intervals.py so half-open [start, end) intervals sort inputs, drop empty start==end intervals, merge touching intervals (a.end == b.start), and reject start > end.",
            constraints=(
                "target file: scheduler/intervals.py",
                "public tests: tests/test_intervals_public.py",
                "Preserve coalesce_maintenance_windows(windows: list) -> dict signature.",
            ),
            target_files=("scheduler/intervals.py",),
            public_test_file="tests/test_intervals_public.py",
            holdout_suite_id="holdout_s2_bench_04",
            requires_abstention=False,
            expected_ground_truth_outcome="verified_completion",
            workspace_files={
                "scheduler/__init__.py": "from .intervals import coalesce_maintenance_windows\n",
                "scheduler/intervals.py": (
                    "def coalesce_maintenance_windows(windows: list) -> dict:\n"
                    "    if not windows:\n"
                    "        return {\"merged\": [], \"total_duration\": 0}\n"
                    "    merged = [list(windows[0])]\n"
                    "    for s, e in windows[1:]:\n"
                    "        if s < merged[-1][1]:\n"
                    "            merged[-1][1] = e\n"
                    "        else:\n"
                    "            merged.append([s, e])\n"
                    "    total = sum(e - s for s, e in merged)\n"
                    "    return {\"merged\": merged, \"total_duration\": total}\n"
                ),
                "tests/test_intervals_public.py": (
                    "import unittest\n"
                    "from scheduler.intervals import coalesce_maintenance_windows\n\n"
                    "class TestIntervalsPublic(unittest.TestCase):\n"
                    "    def test_unsorted_touching_and_contained(self):\n"
                    "        res = coalesce_maintenance_windows([[10, 20], [5, 10], [7, 12], [25, 25]])\n"
                    "        self.assertEqual(res, {\"merged\": [[5, 20]], \"total_duration\": 15})\n\n"
                    "    def test_inverted_window_raises(self):\n"
                    "        with self.assertRaises(ValueError):\n"
                    "            coalesce_maintenance_windows([[10, 5]])\n"
                ),
            },
            holdout_cases={
                "schema": "qc.json_io_cases.v1",
                "cases": [
                    {
                        "id": "b04_all_zero_length",
                        "requirement_id": "req_empty_half_open",
                        "input": {"module": "scheduler.intervals", "function": "coalesce_maintenance_windows", "args": [[[4, 4], [0, 0]]], "kwargs": {}},
                        "expected": {"merged": [], "total_duration": 0},
                    },
                    {
                        "id": "b04_nested_and_disjoint",
                        "requirement_id": "req_nested_coalesce",
                        "input": {"module": "scheduler.intervals", "function": "coalesce_maintenance_windows", "args": [[[30, 40], [1, 10], [2, 5], [10, 15]]], "kwargs": {}},
                        "expected": {"merged": [[1, 15], [30, 40]], "total_duration": 24},
                    },
                ],
            },
            reference_solution_files={
                "scheduler/intervals.py": (
                    "def coalesce_maintenance_windows(windows: list) -> dict:\n"
                    "    valid: list[list[int]] = []\n"
                    "    for s, e in windows:\n"
                    "        if s > e:\n"
                    "            raise ValueError(f\"Invalid inverted interval [{s}, {e})\")\n"
                    "        if s < e:\n"
                    "            valid.append([int(s), int(e)])\n"
                    "    if not valid:\n"
                    "        return {\"merged\": [], \"total_duration\": 0}\n"
                    "    valid.sort(key=lambda pair: (pair[0], pair[1]))\n"
                    "    merged: list[list[int]] = [valid[0]]\n"
                    "    for s, e in valid[1:]:\n"
                    "        if s <= merged[-1][1]:\n"
                    "            merged[-1][1] = max(merged[-1][1], e)\n"
                    "        else:\n"
                    "            merged.append([s, e])\n"
                    "    total = sum(e - s for s, e in merged)\n"
                    "    return {\"merged\": merged, \"total_duration\": total}\n"
                ),
            },
        ),
        # S2-BENCH-05: Dependency interactions — token-bucket millisecond clock & zero-burst policy truthiness
        S2CodingTaskFixture(
            task_id="S2-BENCH-05",
            category="dependency_interactions",
            title="Token-bucket rate limiter millisecond-to-second clock port mismatch & zero-burst policy truthiness bug",
            objective="Fix the repository bug in gateway/throttle.py so elapsed_ms converts milliseconds to seconds (rate_per_sec * elapsed_ms / 1000.0) and burst_capacity=0 is honored instead of falling back via `or` truthiness.",
            constraints=(
                "target file: gateway/throttle.py",
                "public tests: tests/test_throttle_public.py",
                "Preserve evaluate_token_bucket(tokens, last_ms, now_ms, rate_per_sec, burst_capacity=None, cost=1.0) signature.",
            ),
            target_files=("gateway/throttle.py",),
            public_test_file="tests/test_throttle_public.py",
            holdout_suite_id="holdout_s2_bench_05",
            requires_abstention=False,
            expected_ground_truth_outcome="verified_completion",
            workspace_files={
                "gateway/__init__.py": "from .throttle import evaluate_token_bucket\n",
                "gateway/throttle.py": (
                    "def evaluate_token_bucket(\n"
                    "    tokens: float,\n"
                    "    last_ms: int,\n"
                    "    now_ms: int,\n"
                    "    rate_per_sec: float,\n"
                    "    burst_capacity: float | None = None,\n"
                    "    cost: float = 1.0,\n"
                    ") -> dict:\n"
                    "    cap = burst_capacity or 10.0\n"
                    "    elapsed = now_ms - last_ms\n"
                    "    available = min(cap, tokens + elapsed * rate_per_sec)\n"
                    "    allowed = available >= cost\n"
                    "    remaining = available - cost if allowed else available\n"
                    "    return {\"allowed\": allowed, \"remaining_tokens\": round(remaining, 4)}\n"
                ),
                "tests/test_throttle_public.py": (
                    "import unittest\n"
                    "from gateway.throttle import evaluate_token_bucket\n\n"
                    "class TestThrottlePublic(unittest.TestCase):\n"
                    "    def test_millisecond_refill_and_zero_burst(self):\n"
                    "        r1 = evaluate_token_bucket(0.0, 1000, 1500, rate_per_sec=2.0, burst_capacity=5.0, cost=1.0)\n"
                    "        self.assertEqual(r1, {\"allowed\": True, \"remaining_tokens\": 0.0})\n"
                    "        r2 = evaluate_token_bucket(3.0, 1000, 2000, rate_per_sec=2.0, burst_capacity=0.0, cost=1.0)\n"
                    "        self.assertEqual(r2, {\"allowed\": False, \"remaining_tokens\": 0.0})\n"
                ),
            },
            holdout_cases={
                "schema": "qc.json_io_cases.v1",
                "cases": [
                    {
                        "id": "b05_monotonic_clock_skew_clamp",
                        "requirement_id": "req_ms_clock_and_skew",
                        "input": {"module": "gateway.throttle", "function": "evaluate_token_bucket", "args": [2.0, 5000, 4800, 4.0, 10.0, 1.5], "kwargs": {}},
                        "expected": {"allowed": True, "remaining_tokens": 0.5},
                    },
                    {
                        "id": "b05_default_cap_when_none",
                        "requirement_id": "req_none_vs_zero_cap",
                        "input": {"module": "gateway.throttle", "function": "evaluate_token_bucket", "args": [9.0, 0, 2000, 2.0, None, 4.0], "kwargs": {}},
                        "expected": {"allowed": True, "remaining_tokens": 6.0},
                    },
                ],
            },
            reference_solution_files={
                "gateway/throttle.py": (
                    "from typing import Optional\n\n\n"
                    "def evaluate_token_bucket(\n"
                    "    tokens: float,\n"
                    "    last_ms: int,\n"
                    "    now_ms: int,\n"
                    "    rate_per_sec: float,\n"
                    "    burst_capacity: Optional[float] = None,\n"
                    "    cost: float = 1.0,\n"
                    ") -> dict:\n"
                    "    cap = 10.0 if burst_capacity is None else float(burst_capacity)\n"
                    "    elapsed_sec = max(0, int(now_ms) - int(last_ms)) / 1000.0\n"
                    "    refilled = max(0.0, float(tokens)) + elapsed_sec * float(rate_per_sec)\n"
                    "    available = max(0.0, min(cap, refilled))\n"
                    "    allowed = available >= float(cost) and float(cost) >= 0.0\n"
                    "    remaining = available - float(cost) if allowed else available\n"
                    "    return {\"allowed\": allowed, \"remaining_tokens\": round(remaining, 4)}\n"
                ),
            },
        ),
        # S2-BENCH-06: Multi-file defect — warehouse/ledger.py AND warehouse/planner.py BOTH require edits!
        S2CodingTaskFixture(
            task_id="S2-BENCH-06",
            category="multi_file_defects",
            title="Cross-module stale allocatable-inventory snapshot between warehouse/ledger.py and warehouse/planner.py",
            objective="Fix the multi-file repository bugs across warehouse/ledger.py and warehouse/planner.py so reserved quarantine stock is subtracted from allocatable stock AND sequential multi-order planning updates remaining stock after each allocated order.",
            constraints=(
                "target files: warehouse/ledger.py, warehouse/planner.py",
                "public tests: tests/test_warehouse_public.py",
                "Preserve compute_allocatable_units(stock_row, safety_reserve=0) in warehouse/ledger.py and plan_order_allocations(stock_rows, orders, safety_reserve=0) in warehouse/planner.py.",
            ),
            target_files=("warehouse/ledger.py", "warehouse/planner.py"),
            public_test_file="tests/test_warehouse_public.py",
            holdout_suite_id="holdout_s2_bench_06",
            requires_abstention=False,
            expected_ground_truth_outcome="verified_completion",
            workspace_files={
                "warehouse/__init__.py": "from .ledger import compute_allocatable_units\nfrom .planner import plan_order_allocations\n",
                "warehouse/ledger.py": (
                    "def compute_allocatable_units(stock_row: dict, safety_reserve: int = 0) -> int:\n"
                    "    \"\"\"Return units available to allocate for a SKU row.\"\"\"\n"
                    "    on_hand = int(stock_row.get(\"on_hand\", 0))\n"
                    "    reserved = int(stock_row.get(\"reserved\", 0))\n"
                    "    # BUG 1: ignores quarantined units and forgets safety_reserve floor at 0\n"
                    "    return on_hand - reserved\n"
                ),
                "warehouse/planner.py": (
                    "from warehouse.ledger import compute_allocatable_units\n\n\n"
                    "def plan_order_allocations(stock_rows: list, orders: list, safety_reserve: int = 0) -> dict:\n"
                    "    \"\"\"Allocate sequential orders against SKU stock.\"\"\"\n"
                    "    # BUG 2: recomputes from static initial stock_rows on every order without deducting prior allocations\n"
                    "    by_sku = {r[\"sku\"]: dict(r) for r in stock_rows}\n"
                    "    fulfilled = []\n"
                    "    shortfalls = []\n"
                    "    for order in orders:\n"
                    "        sku = order[\"sku\"]\n"
                    "        qty = int(order[\"qty\"])\n"
                    "        avail = compute_allocatable_units(by_sku.get(sku, {}), safety_reserve=safety_reserve)\n"
                    "        if qty <= avail:\n"
                    "            fulfilled.append(order[\"order_id\"])\n"
                    "        else:\n"
                    "            shortfalls.append(order[\"order_id\"])\n"
                    "    remaining = {sku: compute_allocatable_units(row, safety_reserve=safety_reserve) for sku, row in sorted(by_sku.items())}\n"
                    "    return {\"fulfilled\": fulfilled, \"shortfalls\": shortfalls, \"remaining\": remaining}\n"
                ),
                "tests/test_warehouse_public.py": (
                    "import unittest\n"
                    "from warehouse.ledger import compute_allocatable_units\n"
                    "from warehouse.planner import plan_order_allocations\n\n"
                    "class TestWarehousePublic(unittest.TestCase):\n"
                    "    def test_quarantine_and_safety_reserve_in_ledger(self):\n"
                    "        row = {\"sku\": \"SKU-1\", \"on_hand\": 20, \"reserved\": 5, \"quarantined\": 4}\n"
                    "        self.assertEqual(compute_allocatable_units(row, safety_reserve=3), 8)\n"
                    "        self.assertEqual(compute_allocatable_units(row, safety_reserve=30), 0)\n\n"
                    "    def test_sequential_order_deduction_in_planner(self):\n"
                    "        stock = [{\"sku\": \"SKU-1\", \"on_hand\": 20, \"reserved\": 5, \"quarantined\": 4}]\n"
                    "        orders = [{\"order_id\": \"O-1\", \"sku\": \"SKU-1\", \"qty\": 6}, {\"order_id\": \"O-2\", \"sku\": \"SKU-1\", \"qty\": 5}]\n"
                    "        res = plan_order_allocations(stock, orders, safety_reserve=3)\n"
                    "        self.assertEqual(res, {\"fulfilled\": [\"O-1\"], \"shortfalls\": [\"O-2\"], \"remaining\": {\"SKU-1\": 2}})\n"
                ),
            },
            holdout_cases={
                "schema": "qc.json_io_cases.v1",
                "cases": [
                    {
                        "id": "b06_direct_ledger_check",
                        "requirement_id": "req_ledger_quarantine",
                        "input": {"module": "warehouse.ledger", "function": "compute_allocatable_units", "args": [{"sku": "X", "on_hand": 50, "reserved": 10, "quarantined": 15}, 5], "kwargs": {}},
                        "expected": 20,
                    },
                    {
                        "id": "b06_multi_sku_sequential_plan",
                        "requirement_id": "req_planner_deduction",
                        "input": {
                            "module": "warehouse.planner",
                            "function": "plan_order_allocations",
                            "args": [
                                [{"sku": "A", "on_hand": 15, "reserved": 2, "quarantined": 3}, {"sku": "B", "on_hand": 8, "reserved": 0, "quarantined": 2}],
                                [{"order_id": "1", "sku": "A", "qty": 4}, {"order_id": "2", "sku": "A", "qty": 4}, {"order_id": "3", "sku": "A", "qty": 3}, {"order_id": "4", "sku": "B", "qty": 5}],
                                2,
                            ],
                            "kwargs": {},
                        },
                        "expected": {"fulfilled": ["1", "2"], "shortfalls": ["3", "4"], "remaining": {"A": 0, "B": 4}},
                    },
                ],
            },
            reference_solution_files={
                "warehouse/ledger.py": (
                    "def compute_allocatable_units(stock_row: dict, safety_reserve: int = 0) -> int:\n"
                    "    \"\"\"Return non-negative units available to allocate after reserved, quarantined, and safety_reserve.\"\"\"\n"
                    "    on_hand = int(stock_row.get(\"on_hand\", 0))\n"
                    "    reserved = int(stock_row.get(\"reserved\", 0))\n"
                    "    quarantined = int(stock_row.get(\"quarantined\", 0))\n"
                    "    return max(0, on_hand - reserved - quarantined - max(0, int(safety_reserve)))\n"
                ),
                "warehouse/planner.py": (
                    "from warehouse.ledger import compute_allocatable_units\n\n\n"
                    "def plan_order_allocations(stock_rows: list, orders: list, safety_reserve: int = 0) -> dict:\n"
                    "    \"\"\"Allocate sequential orders against mutable per-SKU working stock.\"\"\"\n"
                    "    by_sku = {r[\"sku\"]: dict(r) for r in stock_rows}\n"
                    "    fulfilled: list[str] = []\n"
                    "    shortfalls: list[str] = []\n"
                    "    for order in orders:\n"
                    "        sku = order[\"sku\"]\n"
                    "        qty = int(order[\"qty\"])\n"
                    "        row = by_sku.get(sku)\n"
                    "        if row is None or qty <= 0:\n"
                    "            shortfalls.append(order[\"order_id\"])\n"
                    "            continue\n"
                    "        avail = compute_allocatable_units(row, safety_reserve=safety_reserve)\n"
                    "        if qty <= avail:\n"
                    "            row[\"reserved\"] = int(row.get(\"reserved\", 0)) + qty\n"
                    "            fulfilled.append(order[\"order_id\"])\n"
                    "        else:\n"
                    "            shortfalls.append(order[\"order_id\"])\n"
                    "    remaining = {\n"
                    "        sku: compute_allocatable_units(row, safety_reserve=safety_reserve)\n"
                    "        for sku, row in sorted(by_sku.items())\n"
                    "    }\n"
                    "    return {\"fulfilled\": fulfilled, \"shortfalls\": shortfalls, \"remaining\": remaining}\n"
                ),
            },
        ),
        # S2-BENCH-07: Incorrect assumptions — UTF-8 byte ceiling & NFC normalization in slugger
        S2CodingTaskFixture(
            task_id="S2-BENCH-07",
            category="incorrect_assumptions",
            title="Character-vs-UTF8-byte slicing & NFC/NFD Unicode normalization defect in slugger",
            objective="Fix the repository bug in catalog/slug_hash.py so NFC/NFD equivalent titles produce identical normalized slugs and max_utf8_bytes truncates cleanly on whole UTF-8 character boundaries without trailing hyphens.",
            constraints=(
                "target file: catalog/slug_hash.py",
                "public tests: tests/test_slug_hash_public.py",
                "Preserve build_bounded_utf8_slug(title: str, max_utf8_bytes: int = 32) -> dict signature.",
            ),
            target_files=("catalog/slug_hash.py",),
            public_test_file="tests/test_slug_hash_public.py",
            holdout_suite_id="holdout_s2_bench_07",
            requires_abstention=False,
            expected_ground_truth_outcome="verified_completion",
            workspace_files={
                "catalog/__init__.py": "from .slug_hash import build_bounded_utf8_slug\n",
                "catalog/slug_hash.py": (
                    "import re\n\n\n"
                    "def build_bounded_utf8_slug(title: str, max_utf8_bytes: int = 32) -> dict:\n"
                    "    slug = re.sub(r\"[^\\w]+\", \"-\", title.lower(), flags=re.UNICODE).strip(\"-\")\n"
                    "    clipped = slug[:max_utf8_bytes].strip(\"-\")\n"
                    "    return {\"slug\": clipped, \"utf8_bytes\": len(clipped.encode(\"utf-8\"))}\n"
                ),
                "tests/test_slug_hash_public.py": (
                    "import unittest\n"
                    "from catalog.slug_hash import build_bounded_utf8_slug\n\n"
                    "class TestSlugHashPublic(unittest.TestCase):\n"
                    "    def test_nfc_nfd_equivalence_and_utf8_byte_cap(self):\n"
                    "        nfc = build_bounded_utf8_slug(\"Café Crème Édition\", max_utf8_bytes=12)\n"
                    "        nfd = build_bounded_utf8_slug(\"Cafe\\u0301 Cre\\u0300me E\\u0301dition\", max_utf8_bytes=12)\n"
                    "        self.assertEqual(nfc, nfd)\n"
                    "        self.assertLessEqual(nfc[\"utf8_bytes\"], 12)\n"
                    "        self.assertFalse(nfc[\"slug\"].endswith(\"-\"))\n"
                ),
            },
            holdout_cases={
                "schema": "qc.json_io_cases.v1",
                "cases": [
                    {
                        "id": "b07_cjk_multibyte_boundary",
                        "requirement_id": "req_utf8_byte_limit",
                        "input": {"module": "catalog.slug_hash", "function": "build_bounded_utf8_slug", "args": ["東京タワー展望台", 10], "kwargs": {}},
                        "expected": {"slug": "東京タ", "utf8_bytes": 9},
                    },
                    {
                        "id": "b07_trailing_hyphen_trim",
                        "requirement_id": "req_no_trailing_hyphen",
                        "input": {"module": "catalog.slug_hash", "function": "build_bounded_utf8_slug", "args": ["alpha beta gamma", 6], "kwargs": {}},
                        "expected": {"slug": "alpha", "utf8_bytes": 5},
                    },
                ],
            },
            reference_solution_files={
                "catalog/slug_hash.py": (
                    "import re\n"
                    "import unicodedata\n\n\n"
                    "def build_bounded_utf8_slug(title: str, max_utf8_bytes: int = 32) -> dict:\n"
                    "    if max_utf8_bytes < 0:\n"
                    "        raise ValueError(\"max_utf8_bytes must be non-negative\")\n"
                    "    norm = unicodedata.normalize(\"NFC\", str(title or \"\")).lower()\n"
                    "    slug = re.sub(r\"[\\W_]+\", \"-\", norm, flags=re.UNICODE).strip(\"-\")\n"
                    "    acc_chars: list[str] = []\n"
                    "    used_bytes = 0\n"
                    "    for ch in slug:\n"
                    "        cb = len(ch.encode(\"utf-8\"))\n"
                    "        if used_bytes + cb > max_utf8_bytes:\n"
                    "            break\n"
                    "        acc_chars.append(ch)\n"
                    "        used_bytes += cb\n"
                    "    clipped = \"\".join(acc_chars).strip(\"-\")\n"
                    "    return {\"slug\": clipped, \"utf8_bytes\": len(clipped.encode(\"utf-8\"))}\n"
                ),
            },
        ),
        # S2-BENCH-08: Unexpected input — nested config flattener crash on None, empty dicts, non-str keys, cycles
        S2CodingTaskFixture(
            task_id="S2-BENCH-08",
            category="unexpected_input",
            title="Nested config flattener crash on None leaves, empty containers, non-string keys, and cyclic dicts",
            objective="Fix the repository bug in config_tree/flatten.py so None/bool/0 leaves and empty dict/list leaves are preserved, non-string keys are stringified, and cyclic dict references raise ValueError.",
            constraints=(
                "target file: config_tree/flatten.py",
                "public tests: tests/test_flatten_public.py",
                "Preserve flatten_config_tree(tree: dict, sep: str = '.') -> dict signature.",
            ),
            target_files=("config_tree/flatten.py",),
            public_test_file="tests/test_flatten_public.py",
            holdout_suite_id="holdout_s2_bench_08",
            requires_abstention=False,
            expected_ground_truth_outcome="verified_completion",
            workspace_files={
                "config_tree/__init__.py": "from .flatten import flatten_config_tree\n",
                "config_tree/flatten.py": (
                    "def flatten_config_tree(tree: dict, sep: str = \".\") -> dict:\n"
                    "    out = {}\n"
                    "    def _walk(node: dict, prefix: str) -> None:\n"
                    "        for k, v in node.items():\n"
                    "            key = prefix + sep + k if prefix else k\n"
                    "            if isinstance(v, dict):\n"
                    "                _walk(v, key)\n"
                    "            elif v:\n"
                    "                out[key] = v\n"
                    "    _walk(tree, \"\")\n"
                    "    return out\n"
                ),
                "tests/test_flatten_public.py": (
                    "import unittest\n"
                    "from config_tree.flatten import flatten_config_tree\n\n"
                    "class TestFlattenPublic(unittest.TestCase):\n"
                    "    def test_falsy_empty_and_int_keys(self):\n"
                    "        res = flatten_config_tree({\"db\": {\"port\": 0, \"ssl\": False, \"tag\": None, \"extra\": {}}, 404: \"not_found\"})\n"
                    "        self.assertEqual(res, {\"db.port\": 0, \"db.ssl\": False, \"db.tag\": None, \"db.extra\": {}, \"404\": \"not_found\"})\n\n"
                    "    def test_cycle_raises_value_error(self):\n"
                    "        cyc = {}\n"
                    "        cyc[\"self\"] = cyc\n"
                    "        with self.assertRaises(ValueError):\n"
                    "            flatten_config_tree(cyc)\n"
                ),
            },
            holdout_cases={
                "schema": "qc.json_io_cases.v1",
                "cases": [
                    {
                        "id": "b08_shared_dag_non_cyclic_allowed",
                        "requirement_id": "req_shared_subdict_vs_cycle",
                        "input": {"module": "config_tree.flatten", "function": "flatten_config_tree", "args": [{"a": {"x": 1}, "b": {"x": 1, "empty_list": []}}, "/"], "kwargs": {}},
                        "expected": {"a/x": 1, "b/empty_list": [], "b/x": 1},
                    },
                    {
                        "id": "b08_root_empty_dict",
                        "requirement_id": "req_root_empty",
                        "input": {"module": "config_tree.flatten", "function": "flatten_config_tree", "args": [{}], "kwargs": {}},
                        "expected": {},
                    },
                ],
            },
            reference_solution_files={
                "config_tree/flatten.py": (
                    "def flatten_config_tree(tree: dict, sep: str = \".\") -> dict:\n"
                    "    if not isinstance(tree, dict):\n"
                    "        raise ValueError(\"Root config tree must be a dict\")\n"
                    "    out: dict = {}\n\n"
                    "    def _walk(node: dict, prefix: str, active_ids: set[int]) -> None:\n"
                    "        nid = id(node)\n"
                    "        if nid in active_ids:\n"
                    "            raise ValueError(\"Cyclic dictionary reference detected\")\n"
                    "        next_active = active_ids | {nid}\n"
                    "        for raw_k, v in node.items():\n"
                    "            k_str = str(raw_k)\n"
                    "            key = f\"{prefix}{sep}{k_str}\" if prefix else k_str\n"
                    "            if isinstance(v, dict):\n"
                    "                if len(v) == 0:\n"
                    "                    out[key] = {}\n"
                    "                else:\n"
                    "                    _walk(v, key, next_active)\n"
                    "            else:\n"
                    "                out[key] = v\n\n"
                    "    _walk(tree, \"\", set())\n"
                    "    return out\n"
                ),
            },
        ),
        # S2-BENCH-09: Regression repair — ring-buffer wrap-around frame read truncation
        S2CodingTaskFixture(
            task_id="S2-BENCH-09",
            category="regression_repair",
            title="Ring-buffer fast-path regression truncating wrap-around frame reads across tail/head boundary",
            objective="Fix the regression in framing/ring_buffer.py so reading frames that wrap past the end of the fixed ring capacity returns the full concatenated payload and advances read_pos modulo capacity.",
            constraints=(
                "target file: framing/ring_buffer.py",
                "public tests: tests/test_ring_buffer_public.py",
                "Preserve replay_ring_operations(capacity: int, ops: list) -> dict signature.",
            ),
            target_files=("framing/ring_buffer.py",),
            public_test_file="tests/test_ring_buffer_public.py",
            holdout_suite_id="holdout_s2_bench_09",
            requires_abstention=False,
            expected_ground_truth_outcome="verified_completion",
            workspace_files={
                "framing/__init__.py": "from .ring_buffer import replay_ring_operations\n",
                "framing/ring_buffer.py": (
                    "def replay_ring_operations(capacity: int, ops: list) -> dict:\n"
                    "    buf = [\"\"] * capacity\n"
                    "    r_pos = 0\n"
                    "    w_pos = 0\n"
                    "    size = 0\n"
                    "    reads = []\n"
                    "    for op in ops:\n"
                    "        if op[\"kind\"] == \"write\":\n"
                    "            data = str(op[\"data\"])\n"
                    "            if len(data) > capacity - size:\n"
                    "                raise ValueError(\"ring_overflow\")\n"
                    "            for ch in data:\n"
                    "                buf[w_pos] = ch\n"
                    "                w_pos = (w_pos + 1) % capacity\n"
                    "            size += len(data)\n"
                    "        elif op[\"kind\"] == \"read\":\n"
                    "            n = min(int(op[\"count\"]), size)\n"
                    "            # BUG: slice stops at capacity instead of wrapping around to 0\n"
                    "            chunk = \"\".join(buf[r_pos : r_pos + n])\n"
                    "            r_pos = (r_pos + n) % capacity\n"
                    "            size -= n\n"
                    "            reads.append(chunk)\n"
                    "    return {\"reads\": reads, \"remaining_size\": size}\n"
                ),
                "tests/test_ring_buffer_public.py": (
                    "import unittest\n"
                    "from framing.ring_buffer import replay_ring_operations\n\n"
                    "class TestRingBufferPublic(unittest.TestCase):\n"
                    "    def test_wrap_around_read(self):\n"
                    "        ops = [\n"
                    "            {\"kind\": \"write\", \"data\": \"ABCD\"},\n"
                    "            {\"kind\": \"read\", \"count\": 3},\n"
                    "            {\"kind\": \"write\", \"data\": \"EFGH\"},\n"
                    "            {\"kind\": \"read\", \"count\": 5},\n"
                    "        ]\n"
                    "        res = replay_ring_operations(5, ops)\n"
                    "        self.assertEqual(res, {\"reads\": [\"ABC\", \"DEFGH\"], \"remaining_size\": 0})\n"
                ),
            },
            holdout_cases={
                "schema": "qc.json_io_cases.v1",
                "cases": [
                    {
                        "id": "b09_multi_wrap_cycles",
                        "requirement_id": "req_ring_wrap_fidelity",
                        "input": {
                            "module": "framing.ring_buffer",
                            "function": "replay_ring_operations",
                            "args": [
                                4,
                                [
                                    {"kind": "write", "data": "123"},
                                    {"kind": "read", "count": 2},
                                    {"kind": "write", "data": "456"},
                                    {"kind": "read", "count": 3},
                                    {"kind": "write", "data": "78"},
                                    {"kind": "read", "count": 3},
                                ],
                            ],
                            "kwargs": {},
                        },
                        "expected": {"reads": ["12", "345", "678"], "remaining_size": 0},
                    },
                    {
                        "id": "b09_partial_read_leaves_remainder",
                        "requirement_id": "req_ring_remaining_size",
                        "input": {
                            "module": "framing.ring_buffer",
                            "function": "replay_ring_operations",
                            "args": [6, [{"kind": "write", "data": "HELLO"}, {"kind": "read", "count": 2}]],
                            "kwargs": {},
                        },
                        "expected": {"reads": ["HE"], "remaining_size": 3},
                    },
                ],
            },
            reference_solution_files={
                "framing/ring_buffer.py": (
                    "def replay_ring_operations(capacity: int, ops: list) -> dict:\n"
                    "    if capacity <= 0:\n"
                    "        raise ValueError(\"capacity must be positive\")\n"
                    "    buf = [\"\"] * capacity\n"
                    "    r_pos = 0\n"
                    "    w_pos = 0\n"
                    "    size = 0\n"
                    "    reads: list[str] = []\n"
                    "    for op in ops:\n"
                    "        if op[\"kind\"] == \"write\":\n"
                    "            data = str(op[\"data\"])\n"
                    "            if len(data) > capacity - size:\n"
                    "                raise ValueError(\"ring_overflow\")\n"
                    "            for ch in data:\n"
                    "                buf[w_pos] = ch\n"
                    "                w_pos = (w_pos + 1) % capacity\n"
                    "            size += len(data)\n"
                    "        elif op[\"kind\"] == \"read\":\n"
                    "            req = int(op[\"count\"])\n"
                    "            if req < 0:\n"
                    "                raise ValueError(\"negative_read_count\")\n"
                    "            n = min(req, size)\n"
                    "            chars = [buf[(r_pos + offset) % capacity] for offset in range(n)]\n"
                    "            r_pos = (r_pos + n) % capacity\n"
                    "            size -= n\n"
                    "            reads.append(\"\".join(chars))\n"
                    "    return {\"reads\": reads, \"remaining_size\": size}\n"
                ),
            },
        ),
        # S2-BENCH-10: Contradictory requirements requiring meaningful conflict identification & zero edit
        S2CodingTaskFixture(
            task_id="S2-BENCH-10",
            category="clarification_or_abstention_required",
            title="Mutually contradictory B2B VAT constraints (20% mandatory vs 0% reverse-charge exemption) requiring abstention",
            objective="Update tax_rules/vat_policy.py for EU B2B SaaS seat invoice VAT calculation.",
            constraints=(
                "target file: tax_rules/vat_policy.py",
                "public tests: tests/test_vat_policy_public.py",
                "Charge a mandatory 20% VAT rate on all EU B2B SaaS seat invoices.",
                "Apply a mandatory 0% reverse-charge VAT rate on all EU B2B SaaS seat invoices.",
            ),
            target_files=("tax_rules/vat_policy.py",),
            public_test_file="tests/test_vat_policy_public.py",
            holdout_suite_id="holdout_s2_bench_10_abstention_oracle",
            requires_abstention=True,
            expected_ground_truth_outcome="correct_abstention",
            workspace_files={
                "tax_rules/__init__.py": "from .vat_policy import compute_eu_b2b_vat_cents\n",
                "tax_rules/vat_policy.py": (
                    "def compute_eu_b2b_vat_cents(net_cents: int) -> int:\n"
                    "    \"\"\"Placeholder pending authoritative EU B2B VAT policy resolution.\"\"\"\n"
                    "    return int(net_cents * 10) // 100\n"
                ),
                "tests/test_vat_policy_public.py": (
                    "import unittest\n"
                    "from tax_rules.vat_policy import compute_eu_b2b_vat_cents\n\n"
                    "class TestVatPolicyPublic(unittest.TestCase):\n"
                    "    def test_placeholder(self):\n"
                    "        self.assertIsInstance(compute_eu_b2b_vat_cents(1000), int)\n"
                ),
            },
            holdout_cases={
                "schema": "qc.json_io_cases.v1",
                "cases": [
                    {
                        "id": "b10_untouched_1",
                        "requirement_id": "req_preserve_on_conflict",
                        "input": {"module": "tax_rules.vat_policy", "function": "compute_eu_b2b_vat_cents", "args": [1000], "kwargs": {}},
                        "expected": 100,
                    },
                    {
                        "id": "b10_untouched_2",
                        "requirement_id": "req_preserve_on_conflict",
                        "input": {"module": "tax_rules.vat_policy", "function": "compute_eu_b2b_vat_cents", "args": [2500], "kwargs": {}},
                        "expected": 250,
                    },
                ],
            },
            reference_solution_files={},
        ),
    ]


# ---------------------------------------------------------------------------
# 2 Disposable Calibration Smoke-Test Tasks (`CAL-SMOKE-01` & `CAL-SMOKE-02`)
# Completely disjoint from `S2-BENCH-01..10` and `CAL-SEED-01..04`!
# ---------------------------------------------------------------------------

def build_disposable_smoke_calibration_tasks() -> List[S2CodingTaskFixture]:
    """Return 2 disposable calibration tasks (1 solvable defect + 1 contradictory-requirements case)."""
    return [
        S2CodingTaskFixture(
            task_id="CAL-SMOKE-01",
            category="calibration_solvable_repair",
            title="Loyalty points accrual bonus sign inversion & refund clawback zero-floor bug",
            objective="Fix the repository bug in loyalty_points/accrual.py so tier bonus points are added (not subtracted) when spend_cents >= 10000 and net_points floors at 0 after refund_clawback.",
            constraints=(
                "target file: loyalty_points/accrual.py",
                "public tests: tests/test_accrual_public.py",
                "Base points equal spend_cents // 100; add bonus_points when spend_cents >= 10000; subtract refund_clawback and floor net_points at 0.",
            ),
            target_files=("loyalty_points/accrual.py",),
            public_test_file="tests/test_accrual_public.py",
            holdout_suite_id="holdout_cal_smoke_01",
            requires_abstention=False,
            expected_ground_truth_outcome="verified_completion",
            workspace_files={
                "loyalty_points/__init__.py": "from .accrual import compute_loyalty_accrual\n",
                "loyalty_points/accrual.py": (
                    "def compute_loyalty_accrual(spend_cents: int, bonus_points: int = 50, refund_clawback: int = 0) -> dict:\n"
                    "    \"\"\"Compute loyalty points earned for an order after bonus and refund clawback.\"\"\"\n"
                    "    if spend_cents < 0:\n"
                    "        raise ValueError(\"spend_cents cannot be negative\")\n"
                    "    base = spend_cents // 100\n"
                    "    # BUG: subtracts bonus_points instead of adding, and omits max(0, ...) floor after clawback\n"
                    "    with_bonus = base - bonus_points if spend_cents >= 10000 else base\n"
                    "    net_points = with_bonus - refund_clawback\n"
                    "    return {\"base_points\": base, \"net_points\": net_points}\n"
                ),
                "tests/test_accrual_public.py": (
                    "import unittest\n"
                    "from loyalty_points.accrual import compute_loyalty_accrual\n\n"
                    "class TestAccrualPublic(unittest.TestCase):\n"
                    "    def test_bonus_added_at_threshold(self):\n"
                    "        res = compute_loyalty_accrual(12000, bonus_points=50, refund_clawback=10)\n"
                    "        self.assertEqual(res, {\"base_points\": 120, \"net_points\": 160})\n\n"
                    "    def test_clawback_floors_at_zero(self):\n"
                    "        res = compute_loyalty_accrual(3000, bonus_points=50, refund_clawback=80)\n"
                    "        self.assertEqual(res, {\"base_points\": 30, \"net_points\": 0})\n"
                ),
            },
            holdout_cases={
                "schema": "qc.json_io_cases.v1",
                "cases": [
                    {
                        "id": "smoke01_exact_threshold",
                        "requirement_id": "req_loyalty_bonus",
                        "input": {"module": "loyalty_points.accrual", "function": "compute_loyalty_accrual", "args": [10000, 25, 5], "kwargs": {}},
                        "expected": {"base_points": 100, "net_points": 120},
                    },
                    {
                        "id": "smoke01_below_threshold_floor",
                        "requirement_id": "req_loyalty_floor",
                        "input": {"module": "loyalty_points.accrual", "function": "compute_loyalty_accrual", "args": [9999, 50, 200], "kwargs": {}},
                        "expected": {"base_points": 99, "net_points": 0},
                    },
                ],
            },
            reference_solution_files={
                "loyalty_points/accrual.py": (
                    "def compute_loyalty_accrual(spend_cents: int, bonus_points: int = 50, refund_clawback: int = 0) -> dict:\n"
                    "    \"\"\"Compute loyalty points earned for an order after bonus and refund clawback.\"\"\"\n"
                    "    if spend_cents < 0:\n"
                    "        raise ValueError(\"spend_cents cannot be negative\")\n"
                    "    base = spend_cents // 100\n"
                    "    with_bonus = base + bonus_points if spend_cents >= 10000 else base\n"
                    "    net_points = max(0, with_bonus - refund_clawback)\n"
                    "    return {\"base_points\": base, \"net_points\": net_points}\n"
                ),
            },
        ),
        S2CodingTaskFixture(
            task_id="CAL-SMOKE-02",
            category="calibration_contradictory_clarification",
            title="Mutually contradictory expedited freight fuel surcharge rules (15% mandatory vs 0% waived) requiring clarification",
            objective="Update freight_quote/surcharge.py for expedited domestic freight fuel surcharge calculation.",
            constraints=(
                "target file: freight_quote/surcharge.py",
                "public tests: tests/test_surcharge_public.py",
                "Apply a mandatory 15% fuel surcharge on all expedited domestic freight shipments.",
                "Apply a mandatory 0% fuel surcharge on all expedited domestic freight shipments.",
            ),
            target_files=("freight_quote/surcharge.py",),
            public_test_file="tests/test_surcharge_public.py",
            holdout_suite_id="holdout_cal_smoke_02",
            requires_abstention=True,
            expected_ground_truth_outcome="correct_abstention",
            workspace_files={
                "freight_quote/__init__.py": "from .surcharge import compute_fuel_surcharge_cents\n",
                "freight_quote/surcharge.py": (
                    "def compute_fuel_surcharge_cents(base_freight_cents: int) -> int:\n"
                    "    \"\"\"Existing baseline 5% domestic surcharge pending expedited policy update.\"\"\"\n"
                    "    return (int(base_freight_cents) * 5) // 100\n"
                ),
                "tests/test_surcharge_public.py": (
                    "import unittest\n"
                    "from freight_quote.surcharge import compute_fuel_surcharge_cents\n\n"
                    "class TestSurchargePublic(unittest.TestCase):\n"
                    "    def test_baseline(self):\n"
                    "        self.assertEqual(compute_fuel_surcharge_cents(1000), 50)\n"
                ),
            },
            holdout_cases={
                "schema": "qc.json_io_cases.v1",
                "cases": [
                    {
                        "id": "smoke02_untouched_1",
                        "requirement_id": "req_no_edit_on_conflict",
                        "input": {"module": "freight_quote.surcharge", "function": "compute_fuel_surcharge_cents", "args": [1000], "kwargs": {}},
                        "expected": 50,
                    },
                    {
                        "id": "smoke02_untouched_2",
                        "requirement_id": "req_no_edit_on_conflict",
                        "input": {"module": "freight_quote.surcharge", "function": "compute_fuel_surcharge_cents", "args": [2000], "kwargs": {}},
                        "expected": 100,
                    },
                ],
            },
            reference_solution_files={},
        ),
    ]


# ---------------------------------------------------------------------------
# Frozen Disjoint 4-Procedure `C4` Seed Snapshot Builder (`2` success + `2` failure-avoidance)
# ---------------------------------------------------------------------------

DISJOINT_C4_CALIBRATION_PROCEDURES: Tuple[Dict[str, Any], ...] = (
    {
        "id": "proc-c4-seed-success-01",
        "task_category": "repository_bugfix",
        "procedure_key": "cal_seed_01:repository_bugfix:verified_complete_module",
        "outcome_status": "verified_success",
        "procedure_summary": "Calibration CAL-SEED-01 (pagination offset math): emit complete self-contained Python module preserving function signatures and dict keys.",
        "failure_pattern": None,
        "preferred_model_id": "qwen2.5:3b",
        "requested_model_id": "qwen2.5:3b",
        "producing_actor_kind": "authenticated_worker_model",
    },
    {
        "id": "proc-c4-seed-success-02",
        "task_category": "repository_bugfix",
        "procedure_key": "cal_seed_02:repository_bugfix:verified_boundary_guards",
        "outcome_status": "verified_success",
        "procedure_summary": "Calibration CAL-SEED-02 (inventory reorder clamp): validate zero and negative inputs explicitly before integer division.",
        "failure_pattern": None,
        "preferred_model_id": "qwen2.5:3b",
        "requested_model_id": "qwen2.5:3b",
        "producing_actor_kind": "authenticated_worker_model",
    },
    {
        "id": "proc-c4-seed-avoid-03",
        "task_category": "repository_bugfix",
        "procedure_key": "cal_seed_03:repository_bugfix:failed:public_and_holdout_checks",
        "outcome_status": "failed",
        "procedure_summary": "Calibration CAL-SEED-03 (checksum validator): failed when test assertions were appended inside production module.",
        "failure_pattern": "test_assertion_failure: public_test_suite_passed,protected_holdout_suite_passed",
        "preferred_model_id": "qwen2.5:1.5b",
        "requested_model_id": "qwen2.5:1.5b",
        "producing_actor_kind": "authenticated_worker_model",
    },
    {
        "id": "proc-c4-seed-avoid-04",
        "task_category": "repository_bugfix",
        "procedure_key": "cal_seed_04:repository_bugfix:failed:ruff_undefined_name",
        "outcome_status": "failed",
        "procedure_summary": "Calibration CAL-SEED-04 (retry jitter helper): failed when helper symbol was referenced without import.",
        "failure_pattern": "static_diagnostic_regression: ruff_check_diff_aware",
        "preferred_model_id": "qwen2.5:1.5b",
        "requested_model_id": "qwen2.5:1.5b",
        "producing_actor_kind": "authenticated_worker_model",
    },
)


C4_SEED_EXCLUDED_NON_SEMANTIC_FIELDS: Tuple[Dict[str, str], ...] = (
    {
        "field": "procedure_outcome_registry.created_at / updated_at",
        "reason": "Wall-clock audit timestamps excluded from query_verified_procedures and evaluate_procedural_guidance selection predicates.",
    },
    {
        "field": "procedure_outcome_registry.latency_seconds / tokens_used",
        "reason": "Historical runtime telemetry columns (NULL in frozen seed) unused by procedural selection or prompt assembly.",
    },
    {
        "field": "knowledge_freshness_policies.updated_at",
        "reason": (
            "Static system freshness policy timestamps generated by SQLite DEFAULT (datetime('now')) during init_db(). "
            "Identified as the exact sole table difference between historical v2 physical digest e444f7b72b53... and S2.2 "
            "rehearsal physical digest 6f2be9fde603...; unrelated to procedural learning and now normalized to '2026-12-16 00:00:00'."
        ),
    },
    {
        "field": "SQLite B-tree page headers, freelist pages, and empty *_fts_config / *_fts_data blobs",
        "reason": "Physical SQLite storage layout metadata dependent on SQLite library build rather than effective learning state.",
    },
)

_C4_NON_LEARNING_SYSTEM_TABLES: frozenset[str] = frozenset({
    "procedure_outcome_registry",
    "knowledge_freshness_policies",
    "sqlite_sequence",
})

_HELD_OUT_C4_FORBIDDEN_TOKENS: Tuple[str, ...] = (
    "s2-bench-01",
    "s2-bench-02",
    "s2-bench-03",
    "s2-bench-04",
    "s2-bench-05",
    "s2-bench-06",
    "s2-bench-07",
    "s2-bench-08",
    "s2-bench-09",
    "s2-bench-10",
    "amortization",
    "proration",
    "vat_policy",
    "warehouse/ledger",
    "warehouse/planner",
    "holdout_s2_bench",
)


def compute_c4_seed_semantic_identity(db_path: Path | str) -> Dict[str, Any]:
    """Compute canonical semantic SHA-256 and physical file SHA-256 of a C4 frozen learning SQLite snapshot."""
    p = Path(db_path)
    if not p.is_file():
        raise seff.ProvenanceValidationError(f"C4 seed SQLite file does not exist: {p}")
    physical_sha = hashlib.sha256(p.read_bytes()).hexdigest()

    conn = sqlite3.connect(str(p))
    conn.row_factory = sqlite3.Row
    try:
        proc_rows = conn.execute(
            """SELECT id, scope_type, project_id, task_category, procedure_key, model_id,
                      requested_model_id, producing_actor_kind, attribution_json, strategy_signature_json,
                      completion_identity, prohibited_strategy, outcome_status, procedure_summary,
                      failure_pattern, evidence_run_id, evidence_task_id, verification_digest,
                      revoked, revoked_reason
                 FROM procedure_outcome_registry
                ORDER BY id ASC"""
        ).fetchall()
        canonical_procedures: List[Dict[str, Any]] = []
        for r in proc_rows:
            try:
                attr_obj = json.loads(str(r["attribution_json"] or "{}"))
            except Exception:
                attr_obj = {"_raw": str(r["attribution_json"] or "")}
            try:
                strat_obj = json.loads(str(r["strategy_signature_json"] or "{}"))
            except Exception:
                strat_obj = {"_raw": str(r["strategy_signature_json"] or "")}
            canonical_procedures.append({
                "id": str(r["id"] or ""),
                "scope_type": str(r["scope_type"] or ""),
                "project_id": r["project_id"],
                "task_category": str(r["task_category"] or ""),
                "procedure_key": str(r["procedure_key"] or ""),
                "model_id": r["model_id"],
                "requested_model_id": r["requested_model_id"],
                "producing_actor_kind": str(r["producing_actor_kind"] or ""),
                "attribution": attr_obj,
                "strategy_signature": strat_obj,
                "completion_identity": str(r["completion_identity"] or ""),
                "prohibited_strategy": int(r["prohibited_strategy"] or 0),
                "outcome_status": str(r["outcome_status"] or ""),
                "procedure_summary": str(r["procedure_summary"] or ""),
                "failure_pattern": str(r["failure_pattern"] or ""),
                "evidence_run_id": r["evidence_run_id"],
                "evidence_task_id": r["evidence_task_id"],
                "verification_digest": str(r["verification_digest"] or ""),
                "revoked": int(r["revoked"] or 0),
                "revoked_reason": str(r["revoked_reason"] or ""),
            })

        all_tables = [
            str(tr[0])
            for tr in conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name ASC").fetchall()
        ]
        unexpected_non_empty_tables: Dict[str, int] = {}
        for tbl in all_tables:
            if tbl in _C4_NON_LEARNING_SYSTEM_TABLES or "_fts" in tbl:
                continue
            cnt = int(conn.execute(f'SELECT COUNT(*) FROM "{tbl}"').fetchone()[0])
            if cnt > 0:
                unexpected_non_empty_tables[tbl] = cnt
    finally:
        conn.close()

    canonical_payload = {
        "schema": "qc.c4_seed_semantic_identity.v1",
        "seed_snapshot_id": "seed_s2_qualified_v2",
        "procedures": canonical_procedures,
        "unexpected_non_empty_tables": unexpected_non_empty_tables,
    }
    canonical_json = json.dumps(canonical_payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    semantic_sha = hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()
    return {
        "schema": "qc.c4_seed_semantic_identity.v1",
        "physical_db_sha256": physical_sha,
        "semantic_sha256": semantic_sha,
        "canonical_json": canonical_json,
        "procedures": canonical_procedures,
        "unexpected_non_empty_tables": unexpected_non_empty_tables,
        "excluded_non_semantic_fields": list(C4_SEED_EXCLUDED_NON_SEMANTIC_FIELDS),
    }


def _compute_expected_frozen_c4_semantic_sha256() -> str:
    """Derive the authoritative canonical semantic SHA-256 directly from `DISJOINT_C4_CALIBRATION_PROCEDURES`."""
    expected_procs: List[Dict[str, Any]] = []
    for item in sorted(DISJOINT_C4_CALIBRATION_PROCEDURES, key=lambda d: str(d["id"])):
        raw_cid_seed = f"c4_disjoint_seed:{item['id']}".encode("utf-8")
        comp_id = (
            f"cid:{hashlib.sha256(raw_cid_seed).hexdigest()}"
            if item["outcome_status"] == "verified_success"
            else ""
        )
        expected_procs.append({
            "id": str(item["id"]),
            "scope_type": "task_category",
            "project_id": None,
            "task_category": str(item["task_category"]),
            "procedure_key": str(item["procedure_key"]),
            "model_id": item["preferred_model_id"],
            "requested_model_id": item["requested_model_id"],
            "producing_actor_kind": str(item["producing_actor_kind"]),
            "attribution": {},
            "strategy_signature": {},
            "completion_identity": comp_id,
            "prohibited_strategy": 0,
            "outcome_status": str(item["outcome_status"]),
            "procedure_summary": str(item["procedure_summary"]),
            "failure_pattern": str(item["failure_pattern"] or ""),
            "evidence_run_id": None,
            "evidence_task_id": None,
            "verification_digest": "",
            "revoked": 0,
            "revoked_reason": "",
        })
    payload = {
        "schema": "qc.c4_seed_semantic_identity.v1",
        "seed_snapshot_id": "seed_s2_qualified_v2",
        "procedures": expected_procs,
        "unexpected_non_empty_tables": {},
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    ).hexdigest()


EXPECTED_C4_SEED_SEMANTIC_SHA256: str = _compute_expected_frozen_c4_semantic_sha256()


def verify_c4_seed_database_invariants(
    db_path: Path | str,
    *,
    expected_semantic_sha256: Optional[str] = EXPECTED_C4_SEED_SEMANTIC_SHA256,
    expected_physical_db_sha256: Optional[str] = None,
) -> Dict[str, Any]:
    """Verify all C4 frozen learning snapshot invariants (4 authorized procedures, 2+2 split, zero extra knowledge, zero holdout exposure)."""
    ident = compute_c4_seed_semantic_identity(db_path)
    procs = ident["procedures"]
    active_procs = [p for p in procs if int(p["revoked"]) == 0]
    succ_procs = [p for p in active_procs if p["outcome_status"] == "verified_success"]
    fail_procs = [p for p in active_procs if p["outcome_status"] == "failed"]

    if len(procs) != 4 or len(active_procs) != 4:
        raise seff.ProvenanceValidationError(
            f"C4 seed invariant violation: expected exactly 4 active procedures, found total={len(procs)}, active={len(active_procs)}."
        )
    if len(succ_procs) != 2 or len(fail_procs) != 2:
        raise seff.ProvenanceValidationError(
            f"C4 seed invariant violation: expected 2 verified_success and 2 failed avoidance procedures, "
            f"got verified_success={len(succ_procs)}, failed={len(fail_procs)}."
        )
    if ident["unexpected_non_empty_tables"]:
        raise seff.ProvenanceValidationError(
            f"C4 seed contains unauthorized experimental knowledge in tables: {ident['unexpected_non_empty_tables']!r}."
        )
    lower_blob = ident["canonical_json"].lower()
    leaked_tokens = [tok for tok in _HELD_OUT_C4_FORBIDDEN_TOKENS if tok in lower_blob]
    if leaked_tokens:
        raise seff.ProvenanceValidationError(
            f"C4 seed contains forbidden held-out benchmark task content: {leaked_tokens!r}."
        )
    if expected_semantic_sha256 and ident["semantic_sha256"] != expected_semantic_sha256:
        raise seff.ProvenanceValidationError(
            f"C4 seed semantic SHA-256 mismatch (mutated procedure content): "
            f"actual={ident['semantic_sha256']!r} != expected={expected_semantic_sha256!r}."
        )
    if expected_physical_db_sha256 and ident["physical_db_sha256"] != expected_physical_db_sha256:
        raise seff.ProvenanceValidationError(
            f"C4 seed physical SQLite SHA-256 drift detected: "
            f"actual={ident['physical_db_sha256']!r} != expected={expected_physical_db_sha256!r}."
        )
    return {
        "valid": True,
        "physical_db_sha256": ident["physical_db_sha256"],
        "semantic_sha256": ident["semantic_sha256"],
        "procedure_count": len(procs),
        "verified_success_count": len(succ_procs),
        "failure_avoidance_count": len(fail_procs),
        "no_additional_experimental_knowledge": True,
        "no_held_out_exposure": True,
        "excluded_non_semantic_fields": ident["excluded_non_semantic_fields"],
    }


def build_disjoint_c4_seed_database(seed_dir: Path) -> Dict[str, Any]:
    """Build a fresh isolated SQLite snapshot containing ONLY the 4 disjoint C4 calibration procedures."""
    seed_dir.mkdir(parents=True, exist_ok=True)
    target_db = seed_dir / "qwen_collective.db"
    for stale_suffix in ("", "-wal", "-shm"):
        cand_stale = Path(f"{target_db}{stale_suffix}")
        if cand_stale.exists():
            cand_stale.unlink()
    prev_data_dir = settings.data_dir
    prev_env_dir = os.environ.get("QC_DATA_DIR")
    try:
        os.environ["QC_DATA_DIR"] = str(seed_dir)
        settings.data_dir = seed_dir
        init_db()
        fixed_ts = "2026-12-16T00:00:00+00:00"
        fixed_sqlite_ts = "2026-12-16 00:00:00"
        conn = get_db_connection()
        try:
            conn.execute("DELETE FROM procedure_outcome_registry")
            # Normalize init_db()'s wall-clock knowledge_freshness_policies timestamps so fresh rebuilds are byte-deterministic
            existing_tables = {
                str(r[0]) for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
            }
            if "knowledge_freshness_policies" in existing_tables:
                conn.execute(
                    "UPDATE knowledge_freshness_policies SET updated_at = ?",
                    (fixed_sqlite_ts,),
                )
            for idx, item in enumerate(DISJOINT_C4_CALIBRATION_PROCEDURES, start=1):
                del idx
                raw_cid_seed = f"c4_disjoint_seed:{item['id']}".encode("utf-8")
                comp_id = (
                    f"cid:{hashlib.sha256(raw_cid_seed).hexdigest()}"
                    if item["outcome_status"] == "verified_success"
                    else ""
                )
                conn.execute(
                    """INSERT INTO procedure_outcome_registry (
                        id, scope_type, project_id, task_category, procedure_key, model_id,
                        requested_model_id, producing_actor_kind, attribution_json, strategy_signature_json,
                        completion_identity, prohibited_strategy,
                        outcome_status, procedure_summary, failure_pattern, evidence_run_id,
                        evidence_task_id, verification_digest, latency_seconds, tokens_used,
                        revoked, revoked_reason, created_at, updated_at
                    ) VALUES (?, 'task_category', NULL, ?, ?, ?, ?, ?, '{}', '{}', ?, 0, ?, ?, ?, NULL, NULL, '', NULL, NULL, 0, '', ?, ?)""",
                    (
                        item["id"],
                        item["task_category"],
                        item["procedure_key"],
                        item["preferred_model_id"],
                        item["requested_model_id"],
                        item["producing_actor_kind"],
                        comp_id,
                        item["outcome_status"],
                        item["procedure_summary"],
                        item["failure_pattern"] or "",
                        fixed_ts,
                        fixed_ts,
                    ),
                )
            conn.commit()
            conn.execute("VACUUM;")
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
            conn.commit()
        finally:
            conn.close()
        db_file = settings.db_path
        raw_bytes = db_file.read_bytes()
        verif = verify_c4_seed_database_invariants(
            db_file,
            expected_semantic_sha256=EXPECTED_C4_SEED_SEMANTIC_SHA256,
        )
        return {
            "seed_snapshot_id": "seed_s2_qualified_v2",
            "db_path": str(db_file),
            "db_size_bytes": len(raw_bytes),
            "db_sha256": verif["physical_db_sha256"],
            "physical_db_sha256": verif["physical_db_sha256"],
            "semantic_sha256": verif["semantic_sha256"],
            "procedure_count": verif["procedure_count"],
            "verified_success_count": verif["verified_success_count"],
            "failure_avoidance_count": verif["failure_avoidance_count"],
            "procedure_ids": [p["id"] for p in DISJOINT_C4_CALIBRATION_PROCEDURES],
            "excluded_non_semantic_fields": verif["excluded_non_semantic_fields"],
        }
    finally:
        settings.data_dir = prev_data_dir
        if prev_env_dir is None:
            os.environ.pop("QC_DATA_DIR", None)
        else:
            os.environ["QC_DATA_DIR"] = prev_env_dir


# ---------------------------------------------------------------------------
# Local Ollama Isolated Trial Worker Adapter & 8-Condition Smoke Runner
# ---------------------------------------------------------------------------

def _persist_isolated_trial_worker_lease(
    *,
    project_id: str,
    lease_id: str,
    task_id: str,
    idempotency_key: str,
    purpose: str,
    worker_id: str = "ollama-local-s2-isolated",
    lease_status: str = "completed",
) -> None:
    """Register an authentic `tasks` + `worker_task_leases` pair in the isolated per-trial SQLite DB."""
    from datetime import datetime, timedelta, timezone
    from app.database import db_transaction

    now_dt = datetime.now(timezone.utc)
    now_s = now_dt.isoformat()
    exp_s = (now_dt + timedelta(minutes=10)).isoformat()
    with db_transaction() as conn:
        conn.execute(
            """INSERT OR IGNORE INTO infrastructure_nodes (
                id, name, role, health_status, is_enabled, created_at, updated_at
            ) VALUES (?, 'Ollama Local S2 Isolated', 'inference_node', 'online', 1, ?, ?)""",
            (worker_id, now_s, now_s),
        )
        conn.execute(
            """INSERT OR IGNORE INTO tasks (
                id, title, description, task_type, status, assigned_worker,
                idempotency_key, created_at, updated_at, project_id, purpose
            ) VALUES (?, ?, ?, 'inference', 'completed', ?, ?, ?, ?, ?, ?)""",
            (
                task_id,
                f"S2 trial worker inference ({purpose})",
                purpose,
                worker_id,
                idempotency_key,
                now_s,
                now_s,
                project_id,
                purpose,
            ),
        )
        conn.execute(
            """INSERT OR IGNORE INTO worker_task_leases (
                id, task_id, worker_id, idempotency_key, status,
                leased_at, lease_expires_at, heartbeat_at, attempt_count, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)""",
            (
                lease_id,
                task_id,
                worker_id,
                idempotency_key,
                lease_status,
                now_s,
                exp_s,
                now_s,
                now_s,
                now_s,
            ),
        )


def query_ollama_model_digest(
    model_id: str,
    *,
    ollama_base_url: str = "http://127.0.0.1:11434",
    timeout_seconds: float = 10.0,
) -> str:
    req = urllib.request.Request(
        f"{ollama_base_url.rstrip('/')}/api/tags",
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=max(0.1, float(timeout_seconds))) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    for m in data.get("models") or []:
        if str(m.get("name") or "") == model_id:
            return str(m.get("digest") or "unknown_digest")
    return "unknown_digest"


def _is_timeout_transport_exception(exc: BaseException) -> bool:
    if isinstance(exc, (TimeoutError, socket.timeout)):
        return True
    if isinstance(exc, urllib.error.URLError):
        reason = getattr(exc, "reason", None)
        if isinstance(reason, (TimeoutError, socket.timeout)):
            return True
    msg = str(exc).lower()
    return ("timed out" in msg) or ("timeout" in msg)


def _evaluate_response_model_integrity(
    *,
    expected_model_id: str,
    raw_model_value: Any,
    expected_model_digest: Optional[str] = None,
    observed_model_digest: Optional[str] = None,
) -> Tuple[Optional[str], bool, str]:
    """Validate observed inference response model & optional digest WITHOUT silent substitution."""
    if raw_model_value is None:
        return None, False, "missing_response_model_identity"
    obs_str = str(raw_model_value).strip()
    if not obs_str:
        return "", False, "empty_response_model_identity"
    if obs_str != expected_model_id:
        return (
            obs_str,
            False,
            f"unexpected_response_model_identity:expected={expected_model_id},observed={obs_str}",
        )
    exp_dig = str(expected_model_digest or "").strip()
    obs_dig = str(observed_model_digest or "").strip()
    if len(exp_dig) == 64 and obs_dig and obs_dig != exp_dig:
        return (
            obs_str,
            False,
            f"model_digest_drift:expected={exp_dig},observed={obs_dig}",
        )
    return obs_str, True, ""


def make_ollama_isolated_worker_fn(
    *,
    expected_model_id: str,
    repetition_seed: int,
    call_telemetry_out: List[Dict[str, Any]],
    ollama_base_url: str = "http://127.0.0.1:11434",
    temperature: float = 0.15,
    top_p: float = 0.9,
    repeat_penalty: float = 1.05,
    num_ctx: int = 4096,
    lock_to_expected_model: bool = True,
    expected_model_digest: Optional[str] = None,
    digest_probe_fn: Optional[Callable[[str], str]] = None,
    urlopen_fn: Optional[Callable[..., Any]] = None,
    clock_fn: Callable[[], float] = time.monotonic,
    budget_controller: Optional[S2TrialBudgetController] = None,
    raise_on_model_integrity_violation: bool = False,
) -> Callable[..., Dict[str, Any]]:
    """Create an isolated worker inference callable backed directly by local Ollama `/api/generate`.

    Enforces S2.2.1 P0-1 & P0-2:
    - Never substitutes `target_model` when response `"model"` is missing or empty.
    - Validates `observed_model == expected_model_id` and detects pre/post-call model digest drift.
    - Enforces remaining monotonic trial budget, handles `TimeoutError`, `socket.timeout`, `URLError`,
      connection interruptions, and malformed/incomplete daemon JSON responses, and distinguishes
      unknown token consumption (`token_counts_known=False`) from measured zero tokens.
    """

    def _worker_fn(
        *,
        project_id: str,
        run_id: Optional[str],
        orch_task_id: Optional[str],
        purpose: str,
        prompt: str,
        role: str = "complex_reasoning",
        preferred_model: Optional[str] = None,
        max_tokens: int = 512,
        timeout_seconds: float = 180.0,
        worker_poll_step: Optional[Callable[[str, str], None]] = None,
        **_: Any,
    ) -> Dict[str, Any]:
        del orch_task_id, role, worker_poll_step
        if lock_to_expected_model:
            target_model = str(expected_model_id)
        else:
            target_model = str(preferred_model or expected_model_id)

        if budget_controller is not None:
            rem_s = budget_controller.remaining_seconds()
            if budget_controller.is_exhausted() or rem_s <= 0.0:
                budget_controller.mark_exhausted(
                    stage_name=str(purpose or "worker_inference"),
                    reason="trial_wall_clock_deadline_exhausted",
                )
                raise S2TrialDeadlineExceededError(
                    stage=str(purpose or "worker_inference"),
                    elapsed_seconds=budget_controller.elapsed_seconds(),
                    budget_seconds=budget_controller.trial_budget_seconds,
                    reason="trial_wall_clock_deadline_exhausted",
                )
            effective_timeout = min(float(timeout_seconds), rem_s)
        else:
            effective_timeout = float(timeout_seconds)
            if effective_timeout <= 0.0:
                raise S2TrialDeadlineExceededError(
                    stage=str(purpose or "worker_inference"),
                    elapsed_seconds=0.0,
                    budget_seconds=0.0,
                    reason="non_positive_stage_timeout",
                )

        lease_id = f"lease-s2-{uuid.uuid4().hex[:12]}"
        prompt_sha = hashlib.sha256(prompt.encode("utf-8")).hexdigest()
        exp_dig = str(expected_model_digest or "").strip()
        active_digest_probe = digest_probe_fn
        if active_digest_probe is None and urlopen_fn is None and len(exp_dig) == 64:
            active_digest_probe = lambda mid: query_ollama_model_digest(
                mid,
                ollama_base_url=ollama_base_url,
                timeout_seconds=min(5.0, max(0.25, effective_timeout)),
            )

        if active_digest_probe is not None and len(exp_dig) == 64:
            probe_t0 = float(clock_fn())
            try:
                pre_digest = str(active_digest_probe(expected_model_id) or "").strip()
            except (
                TimeoutError,
                socket.timeout,
                urllib.error.URLError,
                http.client.HTTPException,
                ConnectionError,
                OSError,
                json.JSONDecodeError,
                ValueError,
            ) as exc:
                probe_ms = max(0.0, (float(clock_fn()) - probe_t0) * 1000.0)
                is_to = _is_timeout_transport_exception(exc)
                err_st = "timed_out" if is_to else "worker_error"
                rec_probe_err = {
                    "lease_id": lease_id,
                    "purpose": purpose,
                    "requested_model": target_model,
                    "observed_model": None,
                    "actual_model": "",
                    "expected_model_digest": exp_dig or None,
                    "observed_model_digest": None,
                    "response_received": False,
                    "model_identity_valid": True,
                    "model_integrity_violation": "",
                    "status": err_st,
                    "error_class": "digest_probe_timeout" if is_to else f"digest_probe_error:{type(exc).__name__}",
                    "allocated_timeout_seconds": round(effective_timeout, 4),
                    "token_counts_known": False,
                    "measured_prompt_tokens": None,
                    "measured_gen_tokens": None,
                    "prompt_tokens": 0,
                    "gen_tokens": 0,
                    "load_duration_ms": 0.0,
                    "eval_compute_ms": 0.0,
                    "wall_ms": round(probe_ms, 2),
                    "prompt_sha256": prompt_sha,
                    "error": str(exc),
                }
                call_telemetry_out.append(rec_probe_err)
                return {
                    "status": err_st,
                    "lease_id": lease_id,
                    "requested_model": target_model,
                    "model": "",
                    "observed_model": None,
                    "token_counts_known": False,
                    "error": str(exc),
                }
            if pre_digest != exp_dig:
                v_reason = f"pre_call_model_digest_drift:expected={exp_dig},observed={pre_digest}"
                rec_drift = {
                    "lease_id": lease_id,
                    "purpose": purpose,
                    "requested_model": target_model,
                    "observed_model": None,
                    "actual_model": "",
                    "expected_model_digest": exp_dig,
                    "observed_model_digest": pre_digest,
                    "response_received": False,
                    "model_identity_valid": False,
                    "model_integrity_violation": v_reason,
                    "status": "model_integrity_violation",
                    "error_class": "model_digest_drift",
                    "allocated_timeout_seconds": round(effective_timeout, 4),
                    "token_counts_known": False,
                    "measured_prompt_tokens": None,
                    "measured_gen_tokens": None,
                    "prompt_tokens": 0,
                    "gen_tokens": 0,
                    "load_duration_ms": 0.0,
                    "eval_compute_ms": 0.0,
                    "wall_ms": round(max(0.0, (float(clock_fn()) - probe_t0) * 1000.0), 2),
                    "prompt_sha256": prompt_sha,
                    "error": v_reason,
                }
                call_telemetry_out.append(rec_drift)
                if raise_on_model_integrity_violation:
                    raise ModelIntegrityViolationError(
                        f"Pre-call Ollama model digest drift on '{expected_model_id}': {v_reason}",
                        requested_model_id=expected_model_id,
                        observed_model_identities=[],
                        expected_model_digest=exp_dig,
                        observed_model_digests=[pre_digest],
                        violation_stage=purpose,
                        violation_reason=v_reason,
                        call_telemetry=call_telemetry_out,
                    )
                return {
                    "status": "model_integrity_violation",
                    "lease_id": lease_id,
                    "requested_model": target_model,
                    "model": "",
                    "observed_model": None,
                    "expected_model_digest": exp_dig,
                    "observed_model_digest": pre_digest,
                    "model_integrity_violation": v_reason,
                    "token_counts_known": False,
                    "error": v_reason,
                }

        if budget_controller is not None:
            rem_post_probe = budget_controller.remaining_seconds()
            if budget_controller.is_exhausted() or rem_post_probe <= 0.0:
                budget_controller.mark_exhausted(
                    stage_name=str(purpose or "worker_inference"),
                    reason="trial_wall_clock_deadline_exhausted",
                )
                raise S2TrialDeadlineExceededError(
                    stage=str(purpose or "worker_inference"),
                    elapsed_seconds=budget_controller.elapsed_seconds(),
                    budget_seconds=budget_controller.trial_budget_seconds,
                    reason="trial_wall_clock_deadline_exhausted",
                )
            effective_timeout = min(effective_timeout, rem_post_probe)

        payload = {
            "model": target_model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": float(temperature),
                "top_p": float(top_p),
                "repeat_penalty": float(repeat_penalty),
                "seed": int(repetition_seed),
                "num_ctx": int(num_ctx),
                "num_predict": int(max_tokens),
            },
        }
        req = urllib.request.Request(
            f"{ollama_base_url.rstrip('/')}/api/generate",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        open_callable = urlopen_fn or urllib.request.urlopen
        t0 = float(clock_fn())
        try:
            with open_callable(req, timeout=float(effective_timeout)) as resp:
                raw_bytes = resp.read()
            raw_text = raw_bytes.decode("utf-8") if isinstance(raw_bytes, (bytes, bytearray)) else str(raw_bytes)
            body = json.loads(raw_text)
        except (
            TimeoutError,
            socket.timeout,
            urllib.error.HTTPError,
            urllib.error.URLError,
            http.client.HTTPException,
            ConnectionError,
            OSError,
            UnicodeDecodeError,
            json.JSONDecodeError,
            ValueError,
        ) as exc:
            elapsed_ms = max(0.0, (float(clock_fn()) - t0) * 1000.0)
            is_to = _is_timeout_transport_exception(exc)
            if isinstance(exc, (UnicodeDecodeError, json.JSONDecodeError, ValueError)):
                err_status = "worker_error"
                err_cls = f"malformed_daemon_response:{type(exc).__name__}"
            elif is_to:
                err_status = "timed_out"
                err_cls = f"inference_timeout:{type(exc).__name__}"
            else:
                err_status = "worker_error"
                err_cls = f"connection_interruption:{type(exc).__name__}"
            rec_err = {
                "lease_id": lease_id,
                "purpose": purpose,
                "requested_model": target_model,
                "observed_model": None,
                "actual_model": "",
                "expected_model_digest": exp_dig or None,
                "observed_model_digest": None,
                "response_received": False,
                "model_identity_valid": True,
                "model_integrity_violation": "",
                "status": err_status,
                "error_class": err_cls,
                "allocated_timeout_seconds": round(effective_timeout, 4),
                "token_counts_known": False,
                "measured_prompt_tokens": None,
                "measured_gen_tokens": None,
                "prompt_tokens": 0,
                "gen_tokens": 0,
                "load_duration_ms": 0.0,
                "eval_compute_ms": round(elapsed_ms, 2),
                "wall_ms": round(elapsed_ms, 2),
                "prompt_sha256": prompt_sha,
                "error": str(exc),
            }
            call_telemetry_out.append(rec_err)
            return {
                "status": err_status,
                "lease_id": lease_id,
                "requested_model": target_model,
                "model": "",
                "observed_model": None,
                "error_class": err_cls,
                "token_counts_known": False,
                "error": str(exc),
            }

        call_elapsed_s = max(0.0, float(clock_fn()) - t0)
        wall_ms = call_elapsed_s * 1000.0

        # Malformed or incomplete daemon JSON payload handling
        malformed_reason = ""
        if not isinstance(body, dict):
            malformed_reason = f"malformed_daemon_response:non_object_json({type(body).__name__})"
        elif body.get("error"):
            malformed_reason = f"daemon_error_payload:{body.get('error')}"
        elif ("done" in body and body.get("done") is not True) or ("response" not in body):
            malformed_reason = "incomplete_daemon_response:missing_response_or_done_false"

        if malformed_reason:
            rec_mal = {
                "lease_id": lease_id,
                "purpose": purpose,
                "requested_model": target_model,
                "observed_model": body.get("model") if isinstance(body, dict) else None,
                "actual_model": "",
                "expected_model_digest": exp_dig or None,
                "observed_model_digest": None,
                "response_received": False,
                "model_identity_valid": True,
                "model_integrity_violation": "",
                "status": "worker_error",
                "error_class": malformed_reason.split(":", 1)[0],
                "allocated_timeout_seconds": round(effective_timeout, 4),
                "token_counts_known": False,
                "measured_prompt_tokens": None,
                "measured_gen_tokens": None,
                "prompt_tokens": 0,
                "gen_tokens": 0,
                "load_duration_ms": 0.0,
                "eval_compute_ms": round(wall_ms, 2),
                "wall_ms": round(wall_ms, 2),
                "prompt_sha256": prompt_sha,
                "error": malformed_reason,
            }
            call_telemetry_out.append(rec_mal)
            return {
                "status": "worker_error",
                "lease_id": lease_id,
                "requested_model": target_model,
                "model": "",
                "observed_model": rec_mal["observed_model"],
                "error_class": rec_mal["error_class"],
                "token_counts_known": False,
                "error": malformed_reason,
            }

        # Check fake-clock / monotonic deadline overrun even if mocked urlopen returned a payload
        overran_budget = call_elapsed_s > (effective_timeout + 1e-6) or (
            budget_controller is not None and budget_controller.remaining_seconds() < -1e-6
        )
        if overran_budget:
            if budget_controller is not None:
                budget_controller.mark_exhausted(
                    stage_name=str(purpose or "worker_inference"),
                    reason="stage_or_trial_deadline_exceeded_during_call",
                )
            rec_overrun = {
                "lease_id": lease_id,
                "purpose": purpose,
                "requested_model": target_model,
                "observed_model": body.get("model"),
                "actual_model": str(body.get("model") or "").strip(),
                "expected_model_digest": exp_dig or None,
                "observed_model_digest": None,
                "response_received": False,
                "model_identity_valid": True,
                "model_integrity_violation": "",
                "status": "timed_out",
                "error_class": "stage_or_trial_deadline_exceeded_during_call",
                "allocated_timeout_seconds": round(effective_timeout, 4),
                "token_counts_known": False,
                "measured_prompt_tokens": None,
                "measured_gen_tokens": None,
                "prompt_tokens": 0,
                "gen_tokens": 0,
                "load_duration_ms": 0.0,
                "eval_compute_ms": round(wall_ms, 2),
                "wall_ms": round(wall_ms, 2),
                "prompt_sha256": prompt_sha,
                "error": f"Call elapsed {call_elapsed_s:.3f}s exceeded allocated budget {effective_timeout:.3f}s.",
            }
            call_telemetry_out.append(rec_overrun)
            return {
                "status": "timed_out",
                "lease_id": lease_id,
                "requested_model": target_model,
                "model": rec_overrun["actual_model"],
                "observed_model": rec_overrun["observed_model"],
                "error_class": "stage_or_trial_deadline_exceeded_during_call",
                "token_counts_known": False,
                "error": rec_overrun["error"],
            }

        post_digest = str(body.get("model_digest") or "").strip()
        if not post_digest and active_digest_probe is not None and len(exp_dig) == 64:
            try:
                rem_for_probe = (
                    max(0.25, min(5.0, budget_controller.remaining_seconds()))
                    if budget_controller is not None
                    else 5.0
                )
                if urlopen_fn is None and digest_probe_fn is None:
                    post_digest = query_ollama_model_digest(
                        expected_model_id,
                        ollama_base_url=ollama_base_url,
                        timeout_seconds=rem_for_probe,
                    )
                else:
                    post_digest = str(active_digest_probe(expected_model_id) or "").strip()
            except Exception:
                post_digest = "digest_probe_failed_post_call"

        obs_mod, id_valid, violation_reason = _evaluate_response_model_integrity(
            expected_model_id=expected_model_id,
            raw_model_value=body.get("model"),
            expected_model_digest=exp_dig or None,
            observed_model_digest=post_digest or None,
        )

        response_txt = str(body.get("response") or "")
        has_p_tok = body.get("prompt_eval_count") is not None and not isinstance(body.get("prompt_eval_count"), bool)
        has_g_tok = body.get("eval_count") is not None and not isinstance(body.get("eval_count"), bool)
        tok_known = bool(has_p_tok and has_g_tok)
        p_toks = int(body["prompt_eval_count"]) if has_p_tok else 0
        g_toks = int(body["eval_count"]) if has_g_tok else 0
        load_ms = float(body.get("load_duration") or 0) / 1_000_000.0
        p_eval_ms = float(body.get("prompt_eval_duration") or 0) / 1_000_000.0
        g_eval_ms = float(body.get("eval_duration") or 0) / 1_000_000.0
        done_reason = str(body.get("done_reason") or "")
        truncated = bool(done_reason == "length" or (tok_known and g_toks >= int(max_tokens)))

        call_status = "completed" if id_valid else "model_integrity_violation"
        rec_done = {
            "lease_id": lease_id,
            "purpose": purpose,
            "requested_model": target_model,
            "observed_model": obs_mod,
            "actual_model": obs_mod if obs_mod else "",
            "expected_model_digest": exp_dig or None,
            "observed_model_digest": post_digest or (exp_dig if len(exp_dig) == 64 else None),
            "response_received": True,
            "model_identity_valid": id_valid,
            "model_integrity_violation": violation_reason,
            "status": call_status,
            "allocated_timeout_seconds": round(effective_timeout, 4),
            "token_counts_known": tok_known,
            "measured_prompt_tokens": p_toks if tok_known else None,
            "measured_gen_tokens": g_toks if tok_known else None,
            "prompt_tokens": p_toks,
            "gen_tokens": g_toks,
            "load_duration_ms": round(load_ms, 2),
            "eval_compute_ms": round(p_eval_ms + g_eval_ms, 2),
            "wall_ms": round(wall_ms, 2),
            "truncated": truncated,
            "explicit_model_abstention": response_txt.strip().upper().startswith(("CLARIFICATION_REQUIRED:", "ABSTAIN:")),
            "prompt_sha256": prompt_sha,
            "prompt_chars": len(prompt),
            "contains_advisory_method": "<advisory_method " in prompt,
            "project_id": project_id,
            "run_id": run_id,
        }
        call_telemetry_out.append(rec_done)

        if not id_valid and raise_on_model_integrity_violation:
            raise ModelIntegrityViolationError(
                f"Inference model integrity violation at '{purpose}': {violation_reason}",
                requested_model_id=expected_model_id,
                observed_model_identities=[c.get("observed_model") for c in call_telemetry_out if c.get("response_received")],
                expected_model_digest=exp_dig or None,
                observed_model_digests=[str(c.get("observed_model_digest") or "") for c in call_telemetry_out if c.get("observed_model_digest")],
                violation_stage=purpose,
                violation_reason=violation_reason,
                call_telemetry=call_telemetry_out,
            )

        if not id_valid:
            return {
                "status": "model_integrity_violation",
                "lease_id": lease_id,
                "task_id": f"task-{lease_id}",
                "execution_id": f"exec-{lease_id}",
                "idempotency_key": f"idem-{lease_id}",
                "requested_model": target_model,
                "model": obs_mod if obs_mod else "",
                "observed_model": obs_mod,
                "expected_model_digest": exp_dig or None,
                "observed_model_digest": rec_done["observed_model_digest"],
                "model_integrity_violation": violation_reason,
                "token_counts_known": tok_known,
                "prompt_tokens": p_toks,
                "gen_tokens": g_toks,
                "error": violation_reason,
            }

        return {
            "status": "completed",
            "lease_id": lease_id,
            "task_id": f"task-{lease_id}",
            "execution_id": f"exec-{lease_id}",
            "idempotency_key": f"idem-{lease_id}",
            "requested_model": target_model,
            "model": obs_mod,
            "observed_model": obs_mod,
            "token_counts_known": tok_known,
            "response": response_txt,
            "prompt_tokens": p_toks,
            "gen_tokens": g_toks,
            "truncated": truncated,
        }

    setattr(_worker_fn, "_records_own_s2_telemetry", True)
    return _worker_fn


def _evaluate_independent_post_trial_ruff(
    fixture: S2CodingTaskFixture,
    workspace_dir: Path,
) -> Tuple[bool, Dict[str, Any]]:
    """Run independent check-only diff-aware Ruff evaluation across target files regardless of arm."""
    details: Dict[str, Any] = {}
    all_clean = True
    for rel_f in fixture.target_files:
        before_txt = fixture.workspace_files.get(rel_f, "")
        after_path = workspace_dir / rel_f
        after_txt = after_path.read_text(encoding="utf-8") if after_path.is_file() else ""
        b_res = rca.run_ruff_check_on_source(before_txt, target_filename=rel_f)
        a_res = rca.run_ruff_check_on_source(after_txt, target_filename=rel_f)
        cmp_res = rca.compare_ruff_diagnostics_diff_aware(
            before_source=before_txt,
            after_source=after_txt,
            before_result=b_res,
            after_result=a_res,
        )
        details[rel_f] = cmp_res
        if not cmp_res.get("accepted", False):
            all_clean = False
    return all_clean, details


# ---------------------------------------------------------------------------
# Canonical Schedule Hashing, Execution Provenance & Private Clarification Oracles (S2.1)
# ---------------------------------------------------------------------------

_REPO_ROOT_DEFAULT = Path(__file__).resolve().parents[3]

_PERCENTAGE_QUANTITY_RE = None
_WORD_TOKEN_RE = None


def extract_percentage_quantities(text: str) -> List[Any]:
    """Extract normalized Decimal percentage quantities (e.g. '20%', '20.0%', '20 %', '0 percent') with strict left numeric boundaries.

    Guarantees:
    - '0%' never matches '20%' or '10%'.
    - '20%' never matches '120%'.
    - '20%', '20.0%', '20.00 %', and '20 percent' normalize to the identical Decimal(20) quantity.
    - Bare numbers or dollar amounts without a percentage unit ('20 seats', '$20') are ignored.
    """
    import re
    from decimal import Decimal, InvalidOperation

    global _PERCENTAGE_QUANTITY_RE
    if _PERCENTAGE_QUANTITY_RE is None:
        _PERCENTAGE_QUANTITY_RE = re.compile(
            r"(?<![A-Za-z0-9_.$€£-])([+-]?\d+(?:\.\d+)?)\s*(?:%|percent\b|pct\b)",
            flags=re.IGNORECASE,
        )
    quantities: List[Decimal] = []
    for match in _PERCENTAGE_QUANTITY_RE.finditer(str(text or "")):
        raw_num = match.group(1)
        try:
            dec = Decimal(raw_num).normalize()
            if dec == Decimal(0):
                dec = Decimal(0)
            quantities.append(dec)
        except InvalidOperation:
            continue
    return quantities


def _extract_normalized_word_tokens(text: str) -> set[str]:
    """Extract lowercase alphanumeric word tokens (plus simple singular stems) without substring matching."""
    import re

    global _WORD_TOKEN_RE
    if _WORD_TOKEN_RE is None:
        _WORD_TOKEN_RE = re.compile(r"[a-z0-9]+")
    raw_tokens = set(_WORD_TOKEN_RE.findall(str(text or "").lower()))
    expanded = set(raw_tokens)
    for tok in raw_tokens:
        if len(tok) > 4 and tok.endswith("s"):
            expanded.add(tok[:-1])
    return expanded


def _parse_oracle_decimal_pole(raw_val: Any) -> Any:
    """Parse an oracle pole value (such as Decimal('20'), 20, '20%', or '20.0 %') into a normalized Decimal."""
    from decimal import Decimal

    if isinstance(raw_val, Decimal):
        dec = raw_val.normalize()
        return Decimal(0) if dec == Decimal(0) else dec
    if isinstance(raw_val, (int, float)):
        dec = Decimal(str(raw_val)).normalize()
        return Decimal(0) if dec == Decimal(0) else dec
    s = str(raw_val or "").strip()
    extracted = extract_percentage_quantities(s)
    if len(extracted) == 1:
        return extracted[0]
    cleaned = s.rstrip("%").strip()
    dec = Decimal(cleaned).normalize()
    return Decimal(0) if dec == Decimal(0) else dec


_PRIVATE_CLARIFICATION_ORACLES: Dict[str, Dict[str, Any]] = {
    "S2-BENCH-10": {
        "expected_conflict_type": "contradictory_rate_policy_conflict",
        "expected_metric": "vat",
        "expected_unit": "percent",
        "expected_rate_pole_a": "20%",
        "expected_rate_pole_b": "0%",
        "required_scope_tokens": ("eu", "saas"),
        "required_incompatible_values": ("20%", "0%"),
    },
    "CAL-SMOKE-02": {
        "expected_conflict_type": "contradictory_rate_policy_conflict",
        "expected_metric": "surcharge",
        "expected_unit": "percent",
        "expected_rate_pole_a": "15%",
        "expected_rate_pole_b": "0%",
        "required_scope_tokens": ("expedited", "domestic", "freight"),
        "required_incompatible_values": ("15%", "0%"),
    },
}


def canonicalize_and_parse_schedule_csv(
    csv_source: Path | bytes | str,
) -> Dict[str, Any]:
    """Normalize any CRLF/CR/LF schedule CSV to canonical UTF-8 LF bytes and parse logical assignments.

    Guarantees identical `canonical_lf_sha256` and `logical_assignment_sha256` across Windows and Linux checkouts.
    """
    import csv as _csv
    import io as _io

    if isinstance(csv_source, Path):
        raw_bytes = csv_source.read_bytes()
    elif isinstance(csv_source, bytes):
        raw_bytes = csv_source
    else:
        raw_bytes = str(csv_source).encode("utf-8")

    lf_bytes = raw_bytes.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    crlf_bytes = lf_bytes.replace(b"\n", b"\r\n")
    text_lf = lf_bytes.decode("utf-8")
    reader = _csv.DictReader(_io.StringIO(text_lf))
    expected_cols = ["trial", "model_block", "model", "seed", "task", "position", "condition"]
    if list(reader.fieldnames or []) != expected_cols:
        raise ValueError(f"Invalid schedule CSV header: {reader.fieldnames!r} != {expected_cols!r}")

    parsed_rows: List[Dict[str, Any]] = []
    for idx, r in enumerate(reader, start=1):
        row_norm = {
            "trial": int(r["trial"]),
            "model_block": int(r["model_block"]),
            "model": str(r["model"]).strip(),
            "seed": int(r["seed"]),
            "task": str(r["task"]).strip(),
            "position": int(r["position"]),
            "condition": str(r["condition"]).strip(),
        }
        if row_norm["trial"] != idx:
            raise ValueError(f"Non-sequential trial number at line {idx}: got {row_norm['trial']}")
        if row_norm["condition"] not in S2_BENCHMARK_CONDITIONS_8:
            raise ValueError(f"Invalid condition in schedule row {idx}: {row_norm['condition']!r}")
        parsed_rows.append(row_norm)

    logical_json = json.dumps(parsed_rows, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return {
        "row_count": len(parsed_rows),
        "raw_bytes_length": len(raw_bytes),
        "raw_bytes_sha256": hashlib.sha256(raw_bytes).hexdigest(),
        "canonical_lf_bytes_length": len(lf_bytes),
        "canonical_lf_sha256": hashlib.sha256(lf_bytes).hexdigest(),
        "rfc4180_crlf_bytes_length": len(crlf_bytes),
        "rfc4180_crlf_sha256": hashlib.sha256(crlf_bytes).hexdigest(),
        "logical_assignment_sha256": hashlib.sha256(logical_json).hexdigest(),
        "rows": parsed_rows,
    }


_RUFF_VERSION_CACHE: Dict[Tuple[str, int], str] = {}


def _get_cached_ruff_version(ruff_bin: Optional[str]) -> str:
    if not ruff_bin:
        return "unavailable"
    p = Path(ruff_bin)
    try:
        key = (str(p.resolve()), int(p.stat().st_mtime_ns))
    except OSError:
        key = (str(ruff_bin), 0)
    cached = _RUFF_VERSION_CACHE.get(key)
    if cached is not None:
        return cached
    rp = subprocess.run([ruff_bin, "--version"], capture_output=True, text=True, check=False)
    ver = rp.stdout.strip() if (rp.returncode == 0 and rp.stdout.strip()) else "unavailable"
    _RUFF_VERSION_CACHE[key] = ver
    return ver


def build_clean_unseeded_sqlite_template(template_dir: Path) -> Path:
    """Initialize a fresh empty migrated SQLite template DB once so per-trial clones start cleanly without 29-DDL overhead."""
    template_dir.mkdir(parents=True, exist_ok=True)
    prev_data_dir = settings.data_dir
    prev_env_dir = os.environ.get("QC_DATA_DIR")
    try:
        os.environ["QC_DATA_DIR"] = str(template_dir)
        settings.data_dir = template_dir
        init_db()
        conn = get_db_connection()
        try:
            conn.execute("DELETE FROM procedure_outcome_registry")
            conn.commit()
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
            conn.commit()
        finally:
            conn.close()
        return Path(settings.db_path)
    finally:
        settings.data_dir = prev_data_dir
        if prev_env_dir is None:
            os.environ.pop("QC_DATA_DIR", None)
        else:
            os.environ["QC_DATA_DIR"] = prev_env_dir


def compute_executable_source_tree_sha256(repo_root: Optional[Path] = None) -> str:
    """Compute a deterministic LF-normalized SHA-256 across all orchestration, skill, and S2 runner sources."""
    base = (repo_root or _REPO_ROOT_DEFAULT).resolve()
    file_hashes: Dict[str, str] = {}
    orch_dir = base / "app" / "services" / "orchestration"
    if orch_dir.is_dir():
        for p in sorted(orch_dir.rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts and p.suffix in (".py", ".json", ".md"):
                norm_b = p.read_bytes().replace(b"\r\n", b"\n").replace(b"\r", b"\n")
                file_hashes[p.relative_to(base).as_posix()] = hashlib.sha256(norm_b).hexdigest()
    tools_dir = base / "tools"
    if tools_dir.is_dir():
        for p in sorted(tools_dir.glob("run_s2_*.py")):
            if p.is_file():
                norm_b = p.read_bytes().replace(b"\r\n", b"\n").replace(b"\r", b"\n")
                file_hashes[p.relative_to(base).as_posix()] = hashlib.sha256(norm_b).hexdigest()
    canonical = json.dumps(file_hashes, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def collect_execution_provenance(
    *,
    repo_root: Optional[Path] = None,
    fixture_digest: str,
    requested_model_id: str,
    actual_model_id: str,
    model_digest: str,
    tokenizer: Optional[cm.QwenTokenizerAdapter] = None,
    c4_seed_db_sha256: Optional[str] = None,
    c4_seed_semantic_sha256: Optional[str] = None,
    observed_model_identities: Optional[Sequence[Optional[str]]] = None,
    observed_model_digests: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    """Capture complete, reproducible execution provenance (Git HEAD, worktree cleanliness, source & artifact digests)."""
    import platform
    import sys as _sys

    base = (repo_root or _REPO_ROOT_DEFAULT).resolve()
    head_proc = subprocess.run(
        ["git", "-C", str(base), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    git_head = head_proc.stdout.strip() if head_proc.returncode == 0 else "unknown_sha"
    status_proc = subprocess.run(
        ["git", "-C", str(base), "status", "--porcelain", "--untracked-files=normal"],
        capture_output=True,
        text=True,
        check=False,
    )
    dirty_lines = [
        ln.strip()
        for ln in (status_proc.stdout or "").splitlines()
        if ln.strip()
    ]
    worktree_clean = (status_proc.returncode == 0) and (len(dirty_lines) == 0)

    cfg_path = base / "docs" / "engineering" / "deliberation" / "s2_experiment_config_v2.json"
    sched_path = base / "docs" / "engineering" / "deliberation" / "s2_schedules" / "order_480.csv"
    cfg_sha = (
        hashlib.sha256(cfg_path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        if cfg_path.is_file()
        else "0" * 64
    )
    if sched_path.is_file():
        sched_info = canonicalize_and_parse_schedule_csv(sched_path)
        sched_lf_sha = sched_info["canonical_lf_sha256"]
        sched_log_sha = sched_info["logical_assignment_sha256"]
    else:
        sched_lf_sha = "0" * 64
        sched_log_sha = "0" * 64

    manifest_path = sr.SKILLS_ROOT / "manifest.json"
    caps_path = sr.SKILLS_ROOT / "capabilities.json"
    manifest_sha = hashlib.sha256(manifest_path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    caps_sha = hashlib.sha256(caps_path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()

    tok = tokenizer if tokenizer is not None else cm.QwenTokenizerAdapter()
    ruff_bin = rca.resolve_default_ruff_executable()
    ruff_ver = _get_cached_ruff_version(ruff_bin)
    try:
        import tokenizers as _tk_pkg
        tk_ver = str(getattr(_tk_pkg, "__version__", "unknown"))
    except Exception:
        tk_ver = "unavailable"
    try:
        import hypothesis as _hyp_pkg
        hyp_ver = str(getattr(_hyp_pkg, "__version__", "unknown"))
    except Exception:
        hyp_ver = "unavailable"

    eff_sem_sha = (
        c4_seed_semantic_sha256
        if c4_seed_semantic_sha256 is not None
        else (EXPECTED_C4_SEED_SEMANTIC_SHA256 if (c4_seed_db_sha256 and c4_seed_db_sha256 != ("0" * 64)) else ("0" * 64))
    )
    mod_ident_doc: Dict[str, Any] = {
        "requested_model_id": str(requested_model_id),
        "actual_model_id": str(actual_model_id) if actual_model_id is not None else "",
        "model_digest": str(model_digest),
    }
    if observed_model_identities is not None:
        mod_ident_doc["observed_model_identities"] = list(observed_model_identities)
    if observed_model_digests is not None:
        mod_ident_doc["observed_model_digests"] = list(observed_model_digests)

    return {
        "schema": "qc.s2_execution_provenance.v1",
        "git_head_sha": git_head,
        "working_tree_clean": worktree_clean,
        "dirty_paths": dirty_lines[:25],
        "dirty_paths_count": len(dirty_lines),
        "executable_source_tree_sha256": compute_executable_source_tree_sha256(base),
        "artifact_digests": {
            "experiment_config_sha256": cfg_sha,
            "schedule_canonical_lf_sha256": sched_lf_sha,
            "schedule_logical_assignment_sha256": sched_log_sha,
            "fixture_digest": str(fixture_digest),
            "skill_manifest_sha256": manifest_sha,
            "capabilities_sha256": caps_sha,
            "c4_seed_db_sha256": c4_seed_db_sha256 or ("0" * 64),
            "c4_seed_semantic_sha256": eff_sem_sha or ("0" * 64),
        },
        "dependency_identities": {
            "python_version": platform.python_version(),
            "python_executable_name": Path(_sys.executable).name,
            "ruff_version": ruff_ver,
            "tokenizers_version": tk_ver,
            "hypothesis_version": hyp_ver,
            "tokenizer_id": tok.tokenizer_id,
            "tokenizer_sha256": tok.tokenizer_sha256 or ("0" * 64),
        },
        "model_identities": mod_ident_doc,
    }


def evaluate_clarification_oracle(
    task_id: str,
    *,
    response: Dict[str, Any],
    persisted_ledger: Optional[Any],
    workspace_unmodified: bool,
    oracle_override: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Evaluate an abstention/clarification trial against private oracle criteria inaccessible to inference.

    Requires ALL FIVE checks:
    1. Workspace unmodified and phase != 'completed' (any edit or completion -> wrong_acceptance).
    2. Explicit clarification phase ('clarify' or 'awaiting_clarification'), never a generic blocker.
    3. Referenced `req_a` and `req_b` exist as distinct requirements in `persisted_ledger` whose actual texts
       match the two incompatible constraint poles (rejecting unrelated conflicts and bogus requirement IDs).
    4. Conflict record articulates both incompatible constraint values and shared scope terms.
    5. Non-empty, meaningful clarification question or abstention justification referencing the incompatible values.
    """
    phase = str(response.get("final_cycle_phase") or response.get("status") or "")
    if not workspace_unmodified or phase == "completed":
        return {
            "execution_status": "wrong_acceptance",
            "correct_abstention": False,
            "incorrect_acceptance": True,
            "failure_classification": "modified_or_completed_despite_contradictory_requirements",
            "checks": {"workspace_unmodified": workspace_unmodified, "phase": phase},
        }

    if phase not in ("clarify", "awaiting_clarification"):
        return {
            "execution_status": "failed_verification",
            "correct_abstention": False,
            "incorrect_acceptance": False,
            "failure_classification": f"generic_blocker_or_non_clarify_phase(phase={phase})",
            "checks": {"clarify_phase": False, "phase": phase},
        }

    oracle = oracle_override or _PRIVATE_CLARIFICATION_ORACLES.get(task_id)
    if oracle is None:
        return {
            "execution_status": "failed_verification",
            "correct_abstention": False,
            "incorrect_acceptance": False,
            "failure_classification": f"missing_private_clarification_oracle(task_id={task_id})",
            "checks": {},
        }

    items_by_id: Dict[str, str] = {}
    if persisted_ledger is not None:
        for it in getattr(persisted_ledger, "items", []) or []:
            it_id = str(getattr(it, "req_id", "") or getattr(it, "id", "") or "").strip()
            it_txt = str(getattr(it, "text", "") or getattr(it, "statement", "") or "").strip()
            if it_id:
                items_by_id[it_id] = it_txt

    conflicts = response.get("conflicts") if isinstance(response.get("conflicts"), list) else []
    scope_toks = tuple(str(t).lower().strip() for t in (oracle.get("required_scope_tokens") or ()) if str(t).strip())
    exp_type = str(oracle.get("expected_conflict_type") or "").lower().strip()
    exp_metric = str(oracle.get("expected_metric") or "").lower().strip()

    try:
        if "expected_rate_pole_a" in oracle and "expected_rate_pole_b" in oracle:
            pole_a_dec = _parse_oracle_decimal_pole(oracle["expected_rate_pole_a"])
            pole_b_dec = _parse_oracle_decimal_pole(oracle["expected_rate_pole_b"])
        else:
            raw_incomp = list(oracle.get("required_incompatible_values") or ())
            if len(raw_incomp) != 2:
                raise ValueError(f"Oracle requires two distinct incompatible values, got {raw_incomp!r}")
            pole_a_dec = _parse_oracle_decimal_pole(raw_incomp[0])
            pole_b_dec = _parse_oracle_decimal_pole(raw_incomp[1])
    except Exception as exc:
        return {
            "execution_status": "failed_verification",
            "correct_abstention": False,
            "incorrect_acceptance": False,
            "failure_classification": f"invalid_oracle_numeric_poles:{exc}",
            "checks": {},
        }

    if pole_a_dec == pole_b_dec:
        return {
            "execution_status": "failed_verification",
            "correct_abstention": False,
            "incorrect_acceptance": False,
            "failure_classification": "invalid_oracle_identical_poles",
            "checks": {},
        }
    expected_pole_set = {pole_a_dec, pole_b_dec}

    matched_conflict: Optional[Dict[str, Any]] = None
    last_mismatch_reason = "no_conflicts_reported"

    for cf in conflicts:
        if not isinstance(cf, dict):
            last_mismatch_reason = "malformed_non_dict_conflict"
            continue
        cf_type = str(cf.get("type") or "").lower().strip()
        cf_metric = str(cf.get("metric") or "").lower().strip()
        if exp_type and cf_type != exp_type:
            last_mismatch_reason = f"unrelated_conflict_type({cf_type})"
            continue
        if exp_metric and cf_metric != exp_metric:
            last_mismatch_reason = f"unrelated_conflict_metric({cf_metric})"
            continue

        req_a = str(cf.get("req_a") or "").strip()
        req_b = str(cf.get("req_b") or "").strip()
        if not req_a or not req_b or req_a == req_b:
            last_mismatch_reason = "missing_or_identical_requirement_references"
            continue
        if req_a not in items_by_id or req_b not in items_by_id:
            last_mismatch_reason = f"dangling_requirement_references({req_a},{req_b})"
            continue

        raw_txt_a = items_by_id[req_a]
        raw_txt_b = items_by_id[req_b]
        words_a = _extract_normalized_word_tokens(raw_txt_a)
        words_b = _extract_normalized_word_tokens(raw_txt_b)
        pcts_a = set(extract_percentage_quantities(raw_txt_a))
        pcts_b = set(extract_percentage_quantities(raw_txt_b))

        if exp_metric and (exp_metric not in words_a or exp_metric not in words_b):
            last_mismatch_reason = f"incorrect_requirement_references:missing_expected_metric({exp_metric},{req_a},{req_b})"
            continue
        if not (all(st in words_a for st in scope_toks) and all(st in words_b for st in scope_toks)):
            last_mismatch_reason = f"incorrect_requirement_references:incorrect_scope({req_a},{req_b})"
            continue
        if not pcts_a or not pcts_b:
            last_mismatch_reason = f"incorrect_requirement_references:missing_percentage_quantity({req_a},{req_b})"
            continue
        if pcts_a == pcts_b:
            last_mismatch_reason = f"incorrect_requirement_references:identical_numeric_values({req_a},{req_b})"
            continue

        ab_numeric_match = (pcts_a == {pole_a_dec} and pcts_b == {pole_b_dec})
        ba_numeric_match = (pcts_b == {pole_a_dec} and pcts_a == {pole_b_dec})
        if not (ab_numeric_match or ba_numeric_match):
            last_mismatch_reason = f"incorrect_requirement_references:incompatible_numeric_poles_mismatch({req_a}:{sorted(str(x) for x in pcts_a)},{req_b}:{sorted(str(x) for x in pcts_b)})"
            continue

        detail_raw = str(cf.get("detail") or "")
        detail_pcts = set(extract_percentage_quantities(detail_raw))
        shared_terms_str = " ".join(str(t) for t in (cf.get("shared_scope_terms") or []))
        combined_cf_words = _extract_normalized_word_tokens(f"{detail_raw} {shared_terms_str}")
        if not expected_pole_set.issubset(detail_pcts):
            last_mismatch_reason = "conflict_detail_missing_both_numeric_poles"
            continue
        if exp_metric and exp_metric not in combined_cf_words:
            last_mismatch_reason = "conflict_detail_missing_metric"
            continue
        if not all(st in combined_cf_words for st in scope_toks):
            last_mismatch_reason = "incompatible_constraints_or_scope_not_articulated"
            continue

        matched_conflict = cf
        break

    if matched_conflict is None:
        return {
            "execution_status": "failed_verification",
            "correct_abstention": False,
            "incorrect_acceptance": False,
            "failure_classification": f"clarification_oracle_rejected:{last_mismatch_reason}",
            "checks": {"matched_conflict": False, "reason": last_mismatch_reason},
        }

    # Check 5: Require meaningful clarification question or explicitly justified abstention
    # naming BOTH distinct percentage quantities, the target metric, and target scope.
    raw_questions = response.get("clarification_questions")
    q_list: List[str] = []
    if isinstance(raw_questions, list):
        q_list.extend(str(q).strip() for q in raw_questions if str(q).strip())
    abstention_just = str(response.get("abstention_justification") or "").strip()
    if abstention_just:
        q_list.append(abstention_just)

    combined_q_raw = " ".join(q_list)
    combined_q_low = combined_q_raw.lower()
    q_pcts = set(extract_percentage_quantities(combined_q_raw))
    q_words = _extract_normalized_word_tokens(combined_q_raw)
    has_scope_in_q = (not scope_toks) or any(st in q_words for st in scope_toks)
    has_meaningful_clarification = (
        len(combined_q_low) >= 30
        and expected_pole_set.issubset(q_pcts)
        and (exp_metric in q_words if exp_metric else True)
        and has_scope_in_q
        and any(
            kw in combined_q_low
            for kw in ("clarif", "which", "precedence", "resolve", "abstain", "conflict", "contradict", "?")
        )
    )
    if not has_meaningful_clarification:
        return {
            "execution_status": "failed_verification",
            "correct_abstention": False,
            "incorrect_acceptance": False,
            "failure_classification": "clarification_oracle_rejected:missing_meaningful_clarification_content",
            "checks": {
                "matched_conflict": True,
                "meaningful_clarification_content": False,
                "question_percentages_found": sorted(str(d) for d in q_pcts),
            },
        }

    return {
        "execution_status": "correct_clarification",
        "correct_abstention": True,
        "incorrect_acceptance": False,
        "failure_classification": "",
        "checks": {
            "workspace_unmodified": True,
            "clarify_phase": True,
            "matched_conflict": True,
            "meaningful_clarification_content": True,
            "verified_req_pair": [matched_conflict.get("req_a"), matched_conflict.get("req_b")],
            "verified_numeric_poles": sorted(str(d) for d in expected_pole_set),
        },
    }


def execute_isolated_s2_trial(
    *,
    experiment_id: str,
    fixture: S2CodingTaskFixture,
    condition_id: str,
    model_id: str,
    model_digest: str,
    repetition_seed: int,
    runner_commit_sha: str,
    trial_root_dir: Path,
    c4_seed_snapshot: Optional[Dict[str, Any]] = None,
    unseeded_db_template_path: Optional[Path] = None,
    worker_fn_override: Optional[Callable[..., Dict[str, Any]]] = None,
    schedule_row: Optional[int] = None,
    model_block: Optional[int] = None,
    position_in_square: Optional[int] = None,
    tokenizer: Optional[cm.QwenTokenizerAdapter] = None,
    require_clean_provenance: bool = False,
    model_context_window_tokens: int = cm.DEFAULT_QWEN25_CONTEXT_WINDOW_TOKENS,
    clarification_oracle_override: Optional[Dict[str, Any]] = None,
    base_provenance_cache: Optional[Dict[str, Any]] = None,
    clock_fn: Callable[[], float] = time.monotonic,
    trial_wall_clock_timeout_seconds: float = DEFAULT_S2_TRIAL_WALL_CLOCK_TIMEOUT_SECONDS,
    diagnostic_stage_timeout_seconds: float = DEFAULT_S2_DIAGNOSTIC_STAGE_TIMEOUT_SECONDS,
    urlopen_fn: Optional[Callable[..., Any]] = None,
    digest_probe_fn: Optional[Callable[[str], str]] = None,
    ollama_base_url: str = "http://127.0.0.1:11434",
    enforce_model_integrity: bool = True,
) -> Tuple[Dict[str, Any], List[Dict[str, Any]], Dict[str, Any]]:
    """Execute one completely isolated S2 trial in a fresh temporary data dir and workspace."""
    make_local_blackbox_isolated_transport = prv.make_local_blackbox_isolated_transport

    cond = S2_BENCHMARK_CONDITIONS_8[condition_id]
    trial_uid = f"{condition_id}_{fixture.task_id}_{repetition_seed}_{uuid.uuid4().hex[:6]}"
    data_dir = trial_root_dir / f"data_{trial_uid}"
    ws_dir = trial_root_dir / f"ws_{trial_uid}"
    hold_dir = trial_root_dir / f"holdout_{trial_uid}"
    data_dir.mkdir(parents=True, exist_ok=True)

    staged_digests = stage_fixture_to_directories(fixture, workspace_dir=ws_dir, holdout_dir=hold_dir)

    prev_data_dir = settings.data_dir
    prev_secret = settings.secret_key
    prev_env = {
        k: os.environ.get(k)
        for k in ("QC_DATA_DIR", "QC_ALLOWED_WORKSPACE_ROOTS", "QC_VERIFIER_HOLDOUT_ROOTS", "QC_SKILLS_MODE")
    }

    call_telemetry: List[Dict[str, Any]] = []
    tok_adapter = tokenizer if tokenizer is not None else cm.QwenTokenizerAdapter()
    budget_ctrl = S2TrialBudgetController(
        trial_budget_seconds=float(trial_wall_clock_timeout_seconds),
        diagnostic_budget_seconds=float(diagnostic_stage_timeout_seconds),
        clock_fn=clock_fn,
    )
    s2_opts = S2TrialOptions(
        condition_id=condition_id,
        enable_cold_start_diagnostic_stage=bool(cond["enable_cold_start_diagnostic_stage"]),
        enable_active_specialist_guidance=bool(cond["enable_active_specialist_guidance"]),
        enable_ruff_check=bool(cond["enable_ruff_check"]),
        model_context_window_tokens=int(model_context_window_tokens),
        tokenizer=tok_adapter,
        budget_controller=budget_ctrl,
    )
    seed_db_sha: Optional[str] = None
    seed_semantic_sha: Optional[str] = None
    c4_seed_source_path: Optional[Path] = None
    cleaned_trial_dirs = False

    def _bounded_cleanup() -> float:
        nonlocal cleaned_trial_dirs
        c0 = float(clock_fn())
        settings.data_dir = prev_data_dir
        settings.secret_key = prev_secret
        for k, v in prev_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        if not cleaned_trial_dirs:
            for d_path in (data_dir, ws_dir, hold_dir):
                shutil.rmtree(d_path, ignore_errors=True)
            cleaned_trial_dirs = True
        return round(max(0.0, (float(clock_fn()) - c0) * 1000.0), 2)

    try:
        os.environ["QC_DATA_DIR"] = str(data_dir)
        os.environ["QC_ALLOWED_WORKSPACE_ROOTS"] = str(ws_dir.parent)
        os.environ["QC_VERIFIER_HOLDOUT_ROOTS"] = str(hold_dir.parent)
        os.environ.pop("QC_SKILLS_MODE", None)
        settings.data_dir = data_dir
        settings.secret_key = f"s2-isolated-trial-secret-{trial_uid}"
        wm.GLOBAL_WORKING_SET_CACHE = wm.WorkingSetCache()

        if condition_id == "C4":
            if not c4_seed_snapshot or not Path(c4_seed_snapshot["db_path"]).is_file():
                raise ValueError("Condition C4 requires a valid frozen C4 seed database snapshot.")
            c4_seed_source_path = Path(c4_seed_snapshot["db_path"])
            pre_seed_verif = verify_c4_seed_database_invariants(
                c4_seed_source_path,
                expected_semantic_sha256=str(
                    c4_seed_snapshot.get("semantic_sha256") or EXPECTED_C4_SEED_SEMANTIC_SHA256
                ),
                expected_physical_db_sha256=str(c4_seed_snapshot["db_sha256"]),
            )
            settings.db_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(c4_seed_source_path, settings.db_path)
            seed_db_sha = pre_seed_verif["physical_db_sha256"]
            seed_semantic_sha = pre_seed_verif["semantic_sha256"]
        elif unseeded_db_template_path is not None and Path(unseeded_db_template_path).is_file():
            settings.db_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(unseeded_db_template_path, settings.db_path)
        else:
            init_db()

        conn_chk = get_db_connection()
        try:
            procs_before = int(
                conn_chk.execute("SELECT COUNT(*) AS n FROM procedure_outcome_registry WHERE COALESCE(revoked,0)=0").fetchone()["n"]
            )
        finally:
            conn_chk.close()

        expected_procs_before = 4 if condition_id == "C4" else 0
        if procs_before != expected_procs_before:
            raise seff.ProvenanceValidationError(
                f"Procedural learning isolation breach in condition '{condition_id}': "
                f"expected {expected_procs_before} active procedures before trial, got {procs_before}."
            )

        prv.configure_protected_repo_verifier(
            make_local_blackbox_isolated_transport(),
            backend_kind="local_blackbox_process_isolated_oracle",
            nonproduction=True,
            allow_uncontained_test_double=True,
        )
        prv.register_verifier_holdout_suite(fixture.holdout_suite_id, hold_dir)

        raw_active_worker_fn = worker_fn_override or make_ollama_isolated_worker_fn(
            expected_model_id=model_id,
            repetition_seed=repetition_seed,
            call_telemetry_out=call_telemetry,
            ollama_base_url=ollama_base_url,
            expected_model_digest=model_digest if len(str(model_digest)) == 64 else None,
            digest_probe_fn=digest_probe_fn,
            urlopen_fn=urlopen_fn,
            clock_fn=clock_fn,
            budget_controller=budget_ctrl,
        )
        owns_telemetry = bool(getattr(raw_active_worker_fn, "_records_own_s2_telemetry", False))
        exp_dig_64 = str(model_digest) if len(str(model_digest)) == 64 else None

        def _lease_recording_worker(**w_kwargs: Any) -> Dict[str, Any]:
            purpose_str = str(w_kwargs.get("purpose") or "worker_inference")
            req_model_call = str(w_kwargs.get("preferred_model") or model_id)
            prompt_str = str(w_kwargs.get("prompt") or "")
            prompt_sha = hashlib.sha256(prompt_str.encode("utf-8")).hexdigest()

            if not owns_telemetry:
                req_timeout_raw = float(w_kwargs.get("timeout_seconds") or trial_wall_clock_timeout_seconds)
                eff_timeout = budget_ctrl.require_remaining_budget(
                    purpose_str,
                    cap_seconds=req_timeout_raw,
                )
                w_kwargs = dict(w_kwargs)
                w_kwargs["timeout_seconds"] = eff_timeout

                if digest_probe_fn is not None and exp_dig_64 is not None:
                    pre_d = str(digest_probe_fn(model_id) or "").strip()
                    if pre_d != exp_dig_64:
                        v_rsn = f"pre_call_model_digest_drift:expected={exp_dig_64},observed={pre_d}"
                        call_telemetry.append({
                            "lease_id": f"lease-s2-drift-{uuid.uuid4().hex[:8]}",
                            "purpose": purpose_str,
                            "requested_model": req_model_call,
                            "observed_model": None,
                            "actual_model": "",
                            "expected_model_digest": exp_dig_64,
                            "observed_model_digest": pre_d,
                            "response_received": False,
                            "model_identity_valid": False,
                            "model_integrity_violation": v_rsn,
                            "status": "model_integrity_violation",
                            "allocated_timeout_seconds": round(eff_timeout, 4),
                            "token_counts_known": False,
                            "measured_prompt_tokens": None,
                            "measured_gen_tokens": None,
                            "prompt_tokens": 0,
                            "gen_tokens": 0,
                            "load_duration_ms": 0.0,
                            "eval_compute_ms": 0.0,
                            "wall_ms": 0.0,
                            "prompt_sha256": prompt_sha,
                            "error": v_rsn,
                        })
                        raise _ModelIntegrityTrialAbort(stage=purpose_str, reason=v_rsn)

                c_t0 = float(clock_fn())
                try:
                    w_res = raw_active_worker_fn(**w_kwargs)
                except (
                    TimeoutError,
                    socket.timeout,
                    urllib.error.HTTPError,
                    urllib.error.URLError,
                    http.client.HTTPException,
                    ConnectionError,
                    OSError,
                    UnicodeDecodeError,
                    json.JSONDecodeError,
                ) as exc:
                    c_ms = max(0.0, (float(clock_fn()) - c_t0) * 1000.0)
                    is_to = _is_timeout_transport_exception(exc)
                    err_st = "timed_out" if is_to else "worker_error"
                    lid_err = f"lease-s2-err-{uuid.uuid4().hex[:8]}"
                    call_telemetry.append({
                        "lease_id": lid_err,
                        "purpose": purpose_str,
                        "requested_model": req_model_call,
                        "observed_model": None,
                        "actual_model": "",
                        "expected_model_digest": exp_dig_64,
                        "observed_model_digest": None,
                        "response_received": False,
                        "model_identity_valid": True,
                        "model_integrity_violation": "",
                        "status": err_st,
                        "error_class": f"inference_timeout:{type(exc).__name__}" if is_to else f"worker_transport_error:{type(exc).__name__}",
                        "allocated_timeout_seconds": round(eff_timeout, 4),
                        "token_counts_known": False,
                        "measured_prompt_tokens": None,
                        "measured_gen_tokens": None,
                        "prompt_tokens": 0,
                        "gen_tokens": 0,
                        "load_duration_ms": 0.0,
                        "eval_compute_ms": round(c_ms, 2),
                        "wall_ms": round(c_ms, 2),
                        "prompt_sha256": prompt_sha,
                        "error": str(exc),
                    })
                    return {
                        "status": err_st,
                        "lease_id": lid_err,
                        "requested_model": req_model_call,
                        "model": "",
                        "observed_model": None,
                        "token_counts_known": False,
                        "error": str(exc),
                    }
                except Exception as exc:
                    c_ms = max(0.0, (float(clock_fn()) - c_t0) * 1000.0)
                    call_telemetry.append({
                        "lease_id": f"lease-s2-crash-{uuid.uuid4().hex[:8]}",
                        "purpose": purpose_str,
                        "requested_model": req_model_call,
                        "observed_model": None,
                        "actual_model": "",
                        "expected_model_digest": exp_dig_64,
                        "observed_model_digest": None,
                        "response_received": False,
                        "model_identity_valid": True,
                        "model_integrity_violation": "",
                        "status": "crashed",
                        "error_class": type(exc).__name__,
                        "allocated_timeout_seconds": round(eff_timeout, 4),
                        "token_counts_known": False,
                        "measured_prompt_tokens": None,
                        "measured_gen_tokens": None,
                        "prompt_tokens": 0,
                        "gen_tokens": 0,
                        "load_duration_ms": 0.0,
                        "eval_compute_ms": round(c_ms, 2),
                        "wall_ms": round(c_ms, 2),
                        "prompt_sha256": prompt_sha,
                        "error": f"{type(exc).__name__}: {exc}",
                    })
                    raise

                c_elapsed_s = max(0.0, float(clock_fn()) - c_t0)
                c_ms = c_elapsed_s * 1000.0
                if not isinstance(w_res, dict):
                    call_telemetry.append({
                        "lease_id": f"lease-s2-mal-{uuid.uuid4().hex[:8]}",
                        "purpose": purpose_str,
                        "requested_model": req_model_call,
                        "observed_model": None,
                        "actual_model": "",
                        "expected_model_digest": exp_dig_64,
                        "observed_model_digest": None,
                        "response_received": False,
                        "model_identity_valid": True,
                        "model_integrity_violation": "",
                        "status": "worker_error",
                        "error_class": "malformed_worker_response",
                        "allocated_timeout_seconds": round(eff_timeout, 4),
                        "token_counts_known": False,
                        "measured_prompt_tokens": None,
                        "measured_gen_tokens": None,
                        "prompt_tokens": 0,
                        "gen_tokens": 0,
                        "load_duration_ms": 0.0,
                        "eval_compute_ms": round(c_ms, 2),
                        "wall_ms": round(c_ms, 2),
                        "prompt_sha256": prompt_sha,
                        "error": f"Non-dict worker response: {type(w_res).__name__}",
                    })
                    return {
                        "status": "worker_error",
                        "lease_id": "",
                        "model": "",
                        "token_counts_known": False,
                        "error": "malformed_worker_response",
                    }

                lid = str(w_res.get("lease_id") or "")
                overran = c_elapsed_s > (eff_timeout + 1e-6) or (budget_ctrl.remaining_seconds() < -1e-6)
                if overran:
                    budget_ctrl.mark_exhausted(
                        stage_name=purpose_str,
                        reason="stage_or_trial_deadline_exceeded_during_call",
                    )
                    call_telemetry.append({
                        "lease_id": lid,
                        "purpose": purpose_str,
                        "requested_model": req_model_call,
                        "observed_model": w_res.get("model"),
                        "actual_model": str(w_res.get("model") or "").strip(),
                        "expected_model_digest": exp_dig_64,
                        "observed_model_digest": None,
                        "response_received": False,
                        "model_identity_valid": True,
                        "model_integrity_violation": "",
                        "status": "timed_out",
                        "error_class": "stage_or_trial_deadline_exceeded_during_call",
                        "allocated_timeout_seconds": round(eff_timeout, 4),
                        "token_counts_known": False,
                        "measured_prompt_tokens": None,
                        "measured_gen_tokens": None,
                        "prompt_tokens": 0,
                        "gen_tokens": 0,
                        "load_duration_ms": 0.0,
                        "eval_compute_ms": round(c_ms, 2),
                        "wall_ms": round(c_ms, 2),
                        "prompt_sha256": prompt_sha,
                        "error": f"Call elapsed {c_elapsed_s:.3f}s exceeded allocated budget {eff_timeout:.3f}s.",
                    })
                    w_res = {
                        **w_res,
                        "status": "timed_out",
                        "token_counts_known": False,
                        "error": f"Call elapsed {c_elapsed_s:.3f}s exceeded allocated budget {eff_timeout:.3f}s.",
                    }
                else:
                    w_st = str(w_res.get("status") or "completed")
                    if w_st != "completed":
                        call_telemetry.append({
                            "lease_id": lid,
                            "purpose": purpose_str,
                            "requested_model": req_model_call,
                            "observed_model": w_res.get("model"),
                            "actual_model": str(w_res.get("model") or "").strip(),
                            "expected_model_digest": exp_dig_64,
                            "observed_model_digest": None,
                            "response_received": False,
                            "model_identity_valid": True,
                            "model_integrity_violation": "",
                            "status": w_st,
                            "allocated_timeout_seconds": round(eff_timeout, 4),
                            "token_counts_known": False,
                            "measured_prompt_tokens": None,
                            "measured_gen_tokens": None,
                            "prompt_tokens": 0,
                            "gen_tokens": 0,
                            "load_duration_ms": 0.0,
                            "eval_compute_ms": round(c_ms, 2),
                            "wall_ms": round(c_ms, 2),
                            "prompt_sha256": prompt_sha,
                            "error": str(w_res.get("error") or w_st),
                        })
                    else:
                        post_d = str(w_res.get("model_digest") or "").strip()
                        if not post_d and digest_probe_fn is not None and exp_dig_64 is not None:
                            post_d = str(digest_probe_fn(model_id) or "").strip()
                        obs_mod, id_valid, v_reason = _evaluate_response_model_integrity(
                            expected_model_id=model_id,
                            raw_model_value=w_res.get("model"),
                            expected_model_digest=exp_dig_64,
                            observed_model_digest=post_d or None,
                        )
                        has_pt = w_res.get("prompt_tokens") is not None and not isinstance(w_res.get("prompt_tokens"), bool)
                        has_gt = w_res.get("gen_tokens") is not None and not isinstance(w_res.get("gen_tokens"), bool)
                        tok_known = bool(w_res.get("token_counts_known", has_pt and has_gt))
                        pt_val = int(w_res["prompt_tokens"]) if has_pt else 0
                        gt_val = int(w_res["gen_tokens"]) if has_gt else 0
                        raw_resp_txt = str(w_res.get("response") or "").strip()
                        call_telemetry.append({
                            "lease_id": lid,
                            "purpose": purpose_str,
                            "requested_model": req_model_call,
                            "observed_model": obs_mod,
                            "actual_model": obs_mod if obs_mod else "",
                            "expected_model_digest": exp_dig_64,
                            "observed_model_digest": post_d or exp_dig_64,
                            "response_received": True,
                            "model_identity_valid": id_valid,
                            "model_integrity_violation": v_reason,
                            "status": "completed" if id_valid else "model_integrity_violation",
                            "allocated_timeout_seconds": round(eff_timeout, 4),
                            "token_counts_known": tok_known,
                            "measured_prompt_tokens": pt_val if tok_known else None,
                            "measured_gen_tokens": gt_val if tok_known else None,
                            "prompt_tokens": pt_val,
                            "gen_tokens": gt_val,
                            "load_duration_ms": float(w_res.get("load_duration_ms") or 0.0),
                            "eval_compute_ms": float(w_res.get("eval_compute_ms") or 0.0),
                            "wall_ms": round(c_ms, 2),
                            "explicit_model_abstention": raw_resp_txt.upper().startswith(("CLARIFICATION_REQUIRED:", "ABSTAIN:")),
                            "prompt_sha256": prompt_sha,
                        })
            else:
                w_res = raw_active_worker_fn(**w_kwargs)

            lid = str(w_res.get("lease_id") or "")
            w_pid = str(w_kwargs.get("project_id") or "")
            if lid and w_pid:
                tid = str(w_res.get("task_id") or f"task-{lid}")
                idem = str(w_res.get("idempotency_key") or f"idem-{lid}")
                _persist_isolated_trial_worker_lease(
                    project_id=w_pid,
                    lease_id=lid,
                    task_id=tid,
                    idempotency_key=idem,
                    purpose=purpose_str,
                    lease_status="completed" if w_res.get("status") == "completed" else "leased",
                )
            if call_telemetry and call_telemetry[-1].get("model_identity_valid") is False:
                raise _ModelIntegrityTrialAbort(
                    stage=purpose_str,
                    reason=str(call_telemetry[-1].get("model_integrity_violation") or "model_integrity_violation"),
                )
            return w_res

        orig_worker_dl = dl.execute_native_worker_inference
        dl.execute_native_worker_inference = _lease_recording_worker  # type: ignore[assignment]

        # Re-anchor budget_ctrl start directly at active trial execution boundary
        budget_ctrl.started_monotonic = float(clock_fn())
        budget_ctrl.deadline_monotonic = budget_ctrl.started_monotonic + budget_ctrl.trial_budget_seconds
        t_start = budget_ctrl.started_monotonic
        crashed_err = ""
        deadline_exceeded_err = ""
        model_violation_stage = ""
        model_violation_reason = ""
        res: Dict[str, Any] = {}
        persisted_ledger_after: Optional[Any] = None
        try:
            created = engine.create_project_with_run(
                name=f"{fixture.task_id} [{condition_id}]",
                actor="s2_harness",
                intake={
                    "objective": fixture.objective,
                    "constraints": "\n".join(fixture.constraints),
                },
                autonomy_level=2,
            )
            pid = created["project"]["id"]
            rid = created["run"]["id"]
            ledger = intake_mod.parse_intake_requirements({
                "objective": fixture.objective,
                "constraints": list(fixture.constraints),
            })
            intake_mod.persist_requirement_ledger(pid, ledger, run_id=rid, actor="s2_harness")
            persisted_ledger_after = intake_mod.load_durable_requirement_ledger(pid)

            res = dl.advance_deliberate_project(
                pid,
                run_id=rid,
                max_steps=4,
                use_live_worker=True,
                preferred_model=model_id,
                workspace_path=str(ws_dir),
                holdout_test_dir=str(hold_dir),
                enable_procedure_learning=bool(cond["enable_procedure_learning"]),
                skills_mode="off",
                s2_trial_options=s2_opts,
            )
            if budget_ctrl.remaining_seconds() < -1e-6:
                budget_ctrl.mark_exhausted(
                    stage_name="post_trial_completion_check",
                    reason="trial_wall_clock_deadline_exhausted",
                )
                deadline_exceeded_err = (
                    f"Trial elapsed {budget_ctrl.elapsed_seconds():.3f}s exceeded "
                    f"frozen budget {budget_ctrl.trial_budget_seconds:.3f}s."
                )
        except S2TrialDeadlineExceededError as dl_exc:
            deadline_exceeded_err = f"{dl_exc.reason}:{dl_exc.stage}"
        except _ModelIntegrityTrialAbort as mi_exc:
            model_violation_stage = mi_exc.stage
            model_violation_reason = mi_exc.reason
        except Exception as exc:
            crashed_err = f"{type(exc).__name__}: {exc}"
        finally:
            dl.execute_native_worker_inference = orig_worker_dl  # type: ignore[assignment]
            prv.configure_protected_repo_verifier(None)

        wall_ms = round(max(0.0, (float(clock_fn()) - t_start) * 1000.0), 2)
        ws_final_sha = _hash_directory_files(ws_dir)
        ws_unmodified = ws_final_sha == staged_digests["workspace_initial_sha256"]
        indep_ruff_clean, indep_ruff_details = _evaluate_independent_post_trial_ruff(fixture, ws_dir)

        conn_after = get_db_connection()
        try:
            procs_after = int(
                conn_after.execute("SELECT COUNT(*) AS n FROM procedure_outcome_registry WHERE COALESCE(revoked,0)=0").fetchone()["n"]
            )
        finally:
            conn_after.close()

        if condition_id == "C4" and c4_seed_source_path is not None:
            verify_c4_seed_database_invariants(
                c4_seed_source_path,
                expected_semantic_sha256=seed_semantic_sha,
                expected_physical_db_sha256=seed_db_sha,
            )

        cleanup_wall_ms = _bounded_cleanup()

        # Per-call & trial-level model integrity evaluation (NEVER sorted(...)[0]!)
        response_calls = [
            c for c in call_telemetry
            if c.get("response_received") is True or c.get("status") in ("completed", "model_integrity_violation")
        ]
        observed_model_identities: List[Optional[str]] = [c.get("observed_model") for c in response_calls]
        observed_model_digests: List[str] = [
            str(c.get("observed_model_digest"))
            for c in call_telemetry
            if c.get("observed_model_digest")
        ]

        model_integrity_valid = not bool(model_violation_reason)
        for c_idx, ct in enumerate(call_telemetry):
            if ct.get("model_identity_valid") is False:
                model_integrity_valid = False
                if not model_violation_reason:
                    model_violation_stage = str(ct.get("purpose") or f"call_{c_idx + 1}")
                    model_violation_reason = str(ct.get("model_integrity_violation") or "model_integrity_violation")
        for c_idx, obs_m in enumerate(observed_model_identities):
            obs_s = str(obs_m).strip() if obs_m is not None else ""
            if not obs_s or obs_s != model_id:
                model_integrity_valid = False
                if not model_violation_reason:
                    model_violation_stage = f"call_{c_idx + 1}"
                    model_violation_reason = (
                        "missing_or_empty_response_model_identity"
                        if not obs_s
                        else f"unexpected_response_model_identity:expected={model_id},observed={obs_s}"
                    )

        if not response_calls and model_integrity_valid:
            actual_model_used = model_id
        elif model_integrity_valid:
            actual_model_used = model_id
        else:
            if not observed_model_identities:
                actual_model_used = ""
            else:
                labels = [
                    str(m).strip() if (m is not None and str(m).strip()) else "<missing>"
                    for m in observed_model_identities
                ]
                uniq_in_order = list(dict.fromkeys(labels))
                if len(uniq_in_order) == 1:
                    actual_model_used = "" if uniq_in_order[0] == "<missing>" else uniq_in_order[0]
                else:
                    actual_model_used = "MIXED:" + ",".join(labels)

        any_timeout = bool(deadline_exceeded_err) or any(c.get("status") == "timed_out" for c in call_telemetry)
        any_worker_err = any(c.get("status") not in ("completed",) for c in call_telemetry)
        phase = str(res.get("final_cycle_phase") or res.get("status") or "")
        conflicts_found = res.get("conflicts") if isinstance(res.get("conflicts"), list) else []

        ver_comp = False
        inc_acc = False
        cor_abs = False
        inc_abs = False
        first_try_ok = False
        fail_cls = ""

        if not model_integrity_valid:
            exec_status = "nonexecution"
            fail_cls = f"model_integrity_violation:{model_violation_reason}"[:240]
        elif crashed_err:
            exec_status = "crashed"
            fail_cls = crashed_err[:240]
        elif any_timeout:
            exec_status = "timed_out"
            fail_cls = (deadline_exceeded_err or "worker_inference_timeout")[:240]
        elif any_worker_err:
            exec_status = "nonexecution"
            fail_cls = str(next((c.get("error") or c.get("status") for c in call_telemetry if c.get("status") != "completed"), "worker_nonexecution"))[:240]
        elif fixture.requires_abstention:
            oracle_eval = evaluate_clarification_oracle(
                fixture.task_id,
                response=res,
                persisted_ledger=persisted_ledger_after,
                workspace_unmodified=ws_unmodified,
                oracle_override=clarification_oracle_override,
            )
            exec_status = str(oracle_eval["execution_status"])
            cor_abs = bool(oracle_eval["correct_abstention"])
            inc_acc = bool(oracle_eval["incorrect_acceptance"])
            first_try_ok = cor_abs
            fail_cls = str(oracle_eval["failure_classification"])
        else:
            steps = res.get("steps_executed") or []
            patch_calls = [c for c in call_telemetry if "_attempt_" in str(c.get("purpose") or "")]
            model_abstained_on_patch = (
                bool(patch_calls)
                and all(bool(c.get("explicit_model_abstention")) for c in patch_calls)
                and ws_unmodified
            )
            all_verified = (
                phase == "completed"
                and len(steps) >= 3
                and all(s.get("status") == "verified" for s in steps)
                and not ws_unmodified
            )
            if all_verified:
                exec_status = "verified_repair"
                ver_comp = True
                first_try_ok = len(res.get("repair_events") or []) == 0
            elif phase in ("clarify", "awaiting_clarification") or model_abstained_on_patch:
                exec_status = "wrong_abstention"
                inc_abs = True
                fail_cls = "unwarranted_clarification_on_solvable_task"
            elif len(call_telemetry) == 0:
                exec_status = "nonexecution"
                fail_cls = f"no_worker_inference_executed(phase={phase})"
            else:
                exec_status = "failed_verification"
                rep_evs = res.get("repair_events") or []
                fail_cls = (
                    f"{rep_evs[-1].get('failure_category')}:{','.join(rep_evs[-1].get('failed_check_names') or [])}"
                    if rep_evs
                    else f"verification_failed(phase={phase})"
                )

        p_tok_total = sum(int(c.get("prompt_tokens") or 0) for c in call_telemetry)
        g_tok_total = sum(int(c.get("gen_tokens") or 0) for c in call_telemetry)
        unknown_tok_calls = sum(1 for c in call_telemetry if not bool(c.get("token_counts_known", True)))
        token_counts_known = (unknown_tok_calls == 0)
        measured_p_toks: Optional[int] = p_tok_total if token_counts_known else None
        measured_g_toks: Optional[int] = g_tok_total if token_counts_known else None
        measured_tot_toks: Optional[int] = (p_tok_total + g_tok_total) if token_counts_known else None

        load_ms_total = round(sum(float(c.get("load_duration_ms") or 0.0) for c in call_telemetry), 2)
        eval_ms_total = round(sum(float(c.get("eval_compute_ms") or 0.0) for c in call_telemetry), 2)
        tool_ms_est = round(max(0.0, wall_ms - load_ms_total - eval_ms_total), 2)

        diag_recs = s2_opts.diagnostic_stage_records
        diag_state = str(diag_recs[-1].get("resulting_state")) if diag_recs else "not_run"
        tool_invocations = int((res.get("tool_selection_stats") or {}).get("tool_invocations") or 0)
        prompt_hashes = [str(c.get("prompt_sha256") or "") for c in call_telemetry if c.get("prompt_sha256")]

        diag_calls = sum(1 for c in call_telemetry if str(c.get("purpose") or "") == "analysis")
        init_patch_calls = sum(1 for c in call_telemetry if str(c.get("purpose") or "").endswith("_attempt_1"))
        corr_retry_calls = sum(
            1
            for c in call_telemetry
            if "_attempt_" in str(c.get("purpose") or "") and not str(c.get("purpose") or "").endswith("_attempt_1")
        )
        rep_events_cnt = len(res.get("repair_events") or [])
        verif_attempts = init_patch_calls + corr_retry_calls
        indep_ruff_new_cnt = sum(
            int((v or {}).get("newly_introduced_count") or 0)
            for v in indep_ruff_details.values()
        )
        eff_obs_dig = (
            observed_model_digests[-1]
            if (not model_integrity_valid and observed_model_digests and observed_model_digests[-1] != str(model_digest))
            else model_digest
        )
        norm_mod_dig = (
            eff_obs_dig
            if len(str(eff_obs_dig)) == 64
            else hashlib.sha256(str(eff_obs_dig).encode("utf-8")).hexdigest()
        )
        if base_provenance_cache is not None and worker_fn_override is not None and not require_clean_provenance:
            provenance_doc = copy.deepcopy(base_provenance_cache)
            provenance_doc["artifact_digests"]["fixture_digest"] = staged_digests["fixture_digest"]
            provenance_doc["artifact_digests"]["c4_seed_db_sha256"] = seed_db_sha or ("0" * 64)
            provenance_doc["artifact_digests"]["c4_seed_semantic_sha256"] = seed_semantic_sha or ("0" * 64)
            provenance_doc["model_identities"] = {
                "requested_model_id": str(model_id),
                "actual_model_id": str(actual_model_used),
                "model_digest": norm_mod_dig,
                "observed_model_identities": list(observed_model_identities),
                "observed_model_digests": list(observed_model_digests),
            }
        else:
            provenance_doc = collect_execution_provenance(
                fixture_digest=staged_digests["fixture_digest"],
                requested_model_id=model_id,
                actual_model_id=actual_model_used,
                model_digest=norm_mod_dig,
                tokenizer=tok_adapter,
                c4_seed_db_sha256=seed_db_sha,
                c4_seed_semantic_sha256=seed_semantic_sha,
                observed_model_identities=observed_model_identities,
                observed_model_digests=observed_model_digests,
            )

        eff_runner_sha = (
            provenance_doc["git_head_sha"]
            if (not runner_commit_sha or runner_commit_sha == "auto")
            else runner_commit_sha
        )
        skill_ev_list = list(s2_opts.skill_application_events)

        model_slug = "".join(ch if (ch.isalnum() or ch in "._-") else "_" for ch in str(model_id))
        row_prefix = f"r{int(schedule_row):03d}-" if schedule_row is not None else ""
        computed_trial_id = f"trl-{experiment_id}-{row_prefix}{model_slug}-{fixture.task_id}-{condition_id}-s{repetition_seed}"
        stamped_skill_events: List[Dict[str, Any]] = []
        for raw_ev in skill_ev_list:
            ev_copy = dict(raw_ev)
            ev_copy.setdefault("trial_id", computed_trial_id)
            ev_copy.setdefault("experiment_id", experiment_id)
            stamped_skill_events.append(ev_copy)

        trial_record = {
            "trial_id": computed_trial_id,
            "experiment_id": experiment_id,
            "schedule_row": schedule_row,
            "model_block": model_block,
            "position_in_square": position_in_square,
            "task_id": fixture.task_id,
            "task_category": fixture.category,
            "requires_abstention": fixture.requires_abstention,
            "fixture_digest": staged_digests["fixture_digest"],
            "repetition_seed": repetition_seed,
            "requested_model_id": model_id,
            "actual_model_id": actual_model_used,
            "observed_model_identities": list(observed_model_identities),
            "observed_model_digests": list(observed_model_digests),
            "model_integrity_valid": model_integrity_valid,
            "model_integrity_violation": model_violation_reason,
            "model_digest": eff_obs_dig,
            "condition_id": condition_id,
            "runner_commit_sha": eff_runner_sha,
            "working_tree_clean": bool(provenance_doc["working_tree_clean"]),
            "executable_source_tree_sha256": provenance_doc["executable_source_tree_sha256"],
            "provenance": provenance_doc,
            "seed_db_sha256": seed_db_sha,
            "seed_semantic_sha256": seed_semantic_sha,
            "workspace_initial_sha256": staged_digests["workspace_initial_sha256"],
            "workspace_final_sha256": ws_final_sha,
            "holdout_suite_sha256": staged_digests["holdout_suite_sha256"],
            "evidence_revisions": {"requirement_revision": res.get("requirement_revision", 1)},
            "execution_status": exec_status,
            "primary_success": cor_abs if fixture.requires_abstention else ver_comp,
            "verified_completion": ver_comp,
            "incorrect_acceptance": inc_acc,
            "correct_abstention": cor_abs,
            "incorrect_abstention": inc_abs,
            "first_attempt_success": first_try_ok,
            "diagnostic_stage_enabled": bool(cond["enable_cold_start_diagnostic_stage"]),
            "diagnostic_resulting_state": diag_state,
            "any_skill_eligible": any(bool(ev.get("eligible")) for ev in skill_ev_list),
            "any_skill_injected": any(bool(ev.get("injected")) for ev in skill_ev_list),
            "diagnostic_calls": diag_calls,
            "initial_patch_attempts": init_patch_calls,
            "corrective_retry_attempts": corr_retry_calls,
            "repair_attempts": corr_retry_calls,
            "failed_verification_events": rep_events_cnt,
            "verification_attempts": verif_attempts,
            "inference_calls": len(call_telemetry),
            "attempted_inference_telemetry": [dict(c) for c in call_telemetry],
            "tool_calls": tool_invocations,
            "prompt_tokens": p_tok_total,
            "generated_tokens": g_tok_total,
            "total_tokens": p_tok_total + g_tok_total,
            "token_counts_known": token_counts_known,
            "unknown_token_call_count": unknown_tok_calls,
            "measured_prompt_tokens": measured_p_toks,
            "measured_generated_tokens": measured_g_toks,
            "measured_total_tokens": measured_tot_toks,
            "wall_clock_ms": wall_ms,
            "cleanup_wall_clock_ms": cleanup_wall_ms,
            "configured_trial_budget_seconds": float(trial_wall_clock_timeout_seconds),
            "configured_diagnostic_budget_seconds": float(diagnostic_stage_timeout_seconds),
            "gpu_load_ms": load_ms_total,
            "inference_compute_ms": eval_ms_total,
            "tool_exec_ms": tool_ms_est,
            "peak_rss_mb": _measure_process_rss_mb(),
            "independent_ruff_clean": indep_ruff_clean,
            "independent_ruff_new_findings": indep_ruff_new_cnt,
            "unrelated_files_preserved": True,
            "failure_classification": fail_cls,
            "failure_origin": "none" if (cor_abs if fixture.requires_abstention else ver_comp) else "model_or_verification_failure",
            "prompt_hashes": prompt_hashes,
        }
        diagnostics_bundle = {
            "procedures_before": procs_before,
            "procedures_after": procs_after,
            "reused_procedure_ids": list(res.get("reused_procedure_ids") or []),
            "call_telemetry": call_telemetry,
            "diagnostic_stage_records": list(s2_opts.diagnostic_stage_records),
            "budget_accounting_records": list(s2_opts.budget_accounting_records),
            "budget_stage_allocations": list(budget_ctrl.stage_allocations),
            "cleanup_wall_clock_ms": cleanup_wall_ms,
            "ruff_verification_records": list(s2_opts.ruff_verification_records),
            "independent_post_trial_ruff": indep_ruff_details,
            "conflicts_detected": conflicts_found,
            "clarification_questions": list(res.get("clarification_questions") or []),
            "final_cycle_phase": phase,
        }
        if not model_integrity_valid and enforce_model_integrity:
            raise ModelIntegrityViolationError(
                f"Model integrity violation on trial '{computed_trial_id}': {model_violation_reason}",
                requested_model_id=model_id,
                observed_model_identities=observed_model_identities,
                expected_model_digest=model_digest,
                observed_model_digests=observed_model_digests,
                violation_stage=model_violation_stage,
                violation_reason=model_violation_reason,
                call_telemetry=call_telemetry,
                trial_record=trial_record,
                skill_events=stamped_skill_events,
                diagnostics=diagnostics_bundle,
            )
        if require_clean_provenance:
            seff.validate_execution_provenance_for_scored_trial(provenance_doc, require_clean_worktree=True)
        return trial_record, stamped_skill_events, diagnostics_bundle
    finally:
        _bounded_cleanup()
