"""Increment 22 / Phase 3 — Autonomous Multi-File Software Studio & AST Mutation-Gated TDD Regression Suite.

Covers:
  1. Schema Migration 27 (`software_studio_runs`, `software_studio_files`, `software_studio_mutants`, `software_studio_snapshots`).
  2. Multi-file path security (traversal, dot-files, interpreter hooks, case/dir collisions) and unified Git diff parser/applier.
  3. Static assertion adequacy check (`tautological_tests_missing_assertions`) and AST Mutant Adequacy Gate rejecting weak tests.
  4. Bounded multi-iteration TDD + Surviving-Mutant self-repair loop -> atomic multi-file workspace apply & 1-click rollback.
  5. Strict No-Host-Execution containment invariant (`held_sandbox_unavailable` when `qwen-laptop` is offline).
  6. Work Mode Compositional DAG port-type safety (`PORT_TYPE_MISMATCH` if `verify_multifile_mutation_tdd` is bypassed) + `/api/v1/studio/*` & `/studio` UI.
  7. Live hardware execution on `qwen-laptop` (`100.101.187.115`, `linux_systemd_root_image_sandbox`, squashfs `43b057aa...`) across a multi-file package + Work Mode DAG.
"""
from __future__ import annotations

from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from app.auth import create_session_token
from app.config import settings
from app.database import get_db_connection, init_db
from app.main import app
from app.services.orchestration import compositional_dag as cdag
from app.services.orchestration import protected_repo_verifier as prv
from app.services.orchestration import software_studio as studio_svc
from app.services.orchestration import work_mode as wm_work


@pytest.fixture(autouse=True)
def isolated_studio_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    data_dir = tmp_path / "qc_studio_data"
    data_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(settings, "data_dir", data_dir)
    ws_parent = str(tmp_path)
    monkeypatch.setenv("QC_ALLOWED_WORKSPACE_ROOTS", ws_parent)
    if hasattr(settings, "allowed_workspace_roots"):
        monkeypatch.setattr(settings, "allowed_workspace_roots", ws_parent)
    init_db()
    yield tmp_path


# ---------------------------------------------------------------------------
# 1. Migration 27, Path Safety & Unified Git Diff Multi-File Application
# ---------------------------------------------------------------------------

def test_migration_27_path_guards_and_multifile_unified_diff(tmp_path: Path):
    conn = get_db_connection()
    try:
        ver = conn.execute("PRAGMA user_version").fetchone()[0]
        assert ver >= 27
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        for expected in (
            "software_studio_runs",
            "software_studio_files",
            "software_studio_mutants",
            "software_studio_snapshots",
        ):
            assert expected in tables
    finally:
        conn.close()

    # Path security rejections
    for bad_path in ("../escape.py", ".env", "pkg/.hidden.py", "conftest.py", "sitecustomize.py", "CON/mod.py"):
        with pytest.raises(studio_svc.SoftwareStudioError):
            studio_svc.validate_studio_rel_path(bad_path)

    # Multi-file unified Git diff application with exact context check
    base = {
        "billing/__init__.py": "",
        "billing/rates.py": "TAX_BPS = 500\n\ndef apply_tax_cents(subtotal: int) -> int:\n    return subtotal\n",
    }
    valid_diff = (
        "diff --git a/billing/rates.py b/billing/rates.py\n"
        "--- a/billing/rates.py\n"
        "+++ b/billing/rates.py\n"
        "@@ -1,4 +1,4 @@\n"
        " TAX_BPS = 500\n"
        " \n"
        " def apply_tax_cents(subtotal: int) -> int:\n"
        "-    return subtotal\n"
        "+    return subtotal + (subtotal * TAX_BPS) // 10000\n"
        "diff --git a/tests/test_rates.py b/tests/test_rates.py\n"
        "--- /dev/null\n"
        "+++ b/tests/test_rates.py\n"
        "@@ -0,0 +1,8 @@\n"
        "+import unittest\n"
        "+from billing.rates import apply_tax_cents\n"
        "+\n"
        "+class TestRates(unittest.TestCase):\n"
        "+    def test_tax(self):\n"
        "+        self.assertEqual(apply_tax_cents(10000), 10500)\n"
        "+        self.assertEqual(apply_tax_cents(0), 0)\n"
    )
    patched = studio_svc.parse_and_apply_unified_diff(base, valid_diff)
    assert "TAX_BPS) // 10000" in patched["billing/rates.py"]
    assert "TestRates" in patched["tests/test_rates.py"]

    # Drifted context line in unified diff MUST fail loudly rather than corrupting source
    bad_context_diff = valid_diff.replace(" TAX_BPS = 500", " TAX_BPS = 999")
    with pytest.raises(studio_svc.SoftwareStudioError, match="Context mismatch"):
        studio_svc.parse_and_apply_unified_diff(base, bad_context_diff)


# ---------------------------------------------------------------------------
# 2. Static Assertion Check & AST Mutant Adequacy Gate Rejecting Weak Suites
# ---------------------------------------------------------------------------

MULTIFILE_DISCOUNT_SOURCE = [
    {"path": "pricing/__init__.py", "content": ""},
    {
        "path": "pricing/tiers.py",
        "content": (
            "def resolve_discount_pct(order_cents: int, vip: bool) -> int:\n"
            "    if order_cents >= 10000 and vip:\n"
            "        return 20\n"
            "    if order_cents >= 10000:\n"
            "        return 10\n"
            "    return 0\n"
        ),
    },
    {
        "path": "pricing/checkout.py",
        "content": (
            "from pricing.tiers import resolve_discount_pct\n\n"
            "def compute_payable_cents(order_cents: int, shipping_cents: int, vip: bool = False) -> int:\n"
            "    pct = resolve_discount_pct(order_cents, vip)\n"
            "    discounted = order_cents - (order_cents * pct) // 100\n"
            "    return discounted + shipping_cents\n"
        ),
    },
]


def test_tautological_and_weak_tests_blocked_by_ast_mutation_gate(tmp_path: Path):
    ws = tmp_path / "weak_suite_repo"
    ws.mkdir()
    local_double = prv.make_local_blackbox_isolated_transport()

    # Case A: Assertionless test method blocked statically before waking sandbox
    tautological_files = MULTIFILE_DISCOUNT_SOURCE + [
        {
            "path": "tests/test_checkout.py",
            "content": (
                "import unittest\n"
                "from pricing.checkout import compute_payable_cents\n\n"
                "class TestTautology(unittest.TestCase):\n"
                "    def test_calls_without_asserting(self):\n"
                "        compute_payable_cents(12000, 500, True)\n"
            ),
        }
    ]
    r_taut = studio_svc.create_studio_run(
        title="Tautological Suite Run",
        workspace_root=str(ws),
        proposed_files=tautological_files,
    )
    v_taut = studio_svc.verify_studio_run(
        r_taut["id"],
        sandbox_transport=local_double,
        allow_uncontained_test_double=True,
    )
    assert v_taut["status"] == "failed_tdd"
    assert v_taut["diagnostics"]["reason"] == "tautological_tests_missing_assertions"

    # Case B: Weak `assertIsInstance` test passes baseline unittest, but FAILS AST Mutation Gate!
    weak_files = MULTIFILE_DISCOUNT_SOURCE + [
        {
            "path": "tests/test_checkout.py",
            "content": (
                "import unittest\n"
                "from pricing.checkout import compute_payable_cents\n\n"
                "class TestWeak(unittest.TestCase):\n"
                "    def test_only_checks_type(self):\n"
                "        res = compute_payable_cents(12000, 500, True)\n"
                "        self.assertIsInstance(res, int)\n"
            ),
        }
    ]
    r_weak = studio_svc.create_studio_run(
        title="Weak Suite Run",
        workspace_root=str(ws),
        proposed_files=weak_files,
        min_mutation_score=0.80,
    )
    v_weak = studio_svc.verify_studio_run(
        r_weak["id"],
        sandbox_transport=local_double,
        allow_uncontained_test_double=True,
    )
    assert v_weak["baseline_tests_run"] == 1
    assert v_weak["baseline_tests_passed"] == 1
    assert v_weak["status"] == "failed_mutation_gate"
    assert v_weak["mutants_survived"] > 0
    assert v_weak["mutation_score"] < 0.80

    # Refuses atomic apply to workspace when mutation gate failed!
    with pytest.raises(studio_svc.SoftwareStudioError, match="must pass the AST Mutation-Gated TDD gate"):
        studio_svc.apply_studio_run_to_workspace(r_weak["id"])


# ---------------------------------------------------------------------------
# 3. Multi-Iteration Mutant-Kill Self-Repair Loop + Atomic Apply & Rollback
# ---------------------------------------------------------------------------

STRONG_CHECKOUT_TEST = (
    "import unittest\n"
    "from pricing.checkout import compute_payable_cents\n"
    "from pricing.tiers import resolve_discount_pct\n\n"
    "class TestCheckoutStrong(unittest.TestCase):\n"
    "    def test_vip_boundary_and_exact_math(self):\n"
    "        self.assertEqual(resolve_discount_pct(9999, True), 0)\n"
    "        self.assertEqual(resolve_discount_pct(10000, True), 20)\n"
    "        self.assertEqual(resolve_discount_pct(10000, False), 10)\n"
    "        self.assertEqual(compute_payable_cents(10000, 500, True), 8500)\n"
    "        self.assertEqual(compute_payable_cents(10000, 500, False), 9500)\n"
    "        self.assertEqual(compute_payable_cents(5000, 300, False), 5300)\n"
)


def test_mutant_kill_self_repair_loop_and_atomic_multifile_rollback(tmp_path: Path):
    ws = tmp_path / "target_service_repo"
    ws.mkdir()
    existing_readme = ws / "README.md"
    existing_readme.write_text("# Legacy Service v1\n", encoding="utf-8")

    local_double = prv.make_local_blackbox_isolated_transport()
    weak_initial = MULTIFILE_DISCOUNT_SOURCE + [
        {"path": "README.md", "content": "# Service v2 with Multi-Tier Pricing\n"},
        {
            "path": "tests/test_checkout.py",
            "content": (
                "import unittest\n"
                "from pricing.checkout import compute_payable_cents\n\n"
                "class TestInitialWeak(unittest.TestCase):\n"
                "    def test_smoke(self):\n"
                "        self.assertIsNotNone(compute_payable_cents(10000, 500, True))\n"
            ),
        },
    ]

    repair_prompts: list[str] = []

    def repair_proposer(prompt: str):
        repair_prompts.append(prompt)
        return MULTIFILE_DISCOUNT_SOURCE + [
            {"path": "README.md", "content": "# Service v2 with Multi-Tier Pricing\n"},
            {"path": "tests/test_checkout.py", "content": STRONG_CHECKOUT_TEST},
        ]

    run = studio_svc.create_studio_run(
        title="Self-Repairing Pricing Engine",
        specification="Multi-tier VIP pricing and shipping calculator.",
        workspace_root=str(ws),
        proposed_files=weak_initial,
        min_mutation_score=0.95,
        max_tdd_iterations=3,
    )
    verified = studio_svc.verify_studio_run(
        run["id"],
        auto_repair=True,
        model_propose_fn=repair_proposer,
        sandbox_transport=local_double,
        allow_uncontained_test_double=True,
    )
    assert len(repair_prompts) == 1
    assert "SURVIVED" in repair_prompts[0]
    assert verified["current_iteration"] == 2
    assert verified["status"] == "passed_mutation_gate"
    assert verified["mutants_total"] >= 4
    assert verified["mutation_score"] >= 0.95

    # Atomic Multi-File Apply
    ap = studio_svc.apply_studio_run_to_workspace(run["id"], actor="matt")
    assert ap["status"] == "applied_to_workspace"
    assert (ws / "pricing" / "tiers.py").is_file()
    assert (ws / "pricing" / "checkout.py").is_file()
    assert (ws / "tests" / "test_checkout.py").is_file()
    assert "Multi-Tier Pricing" in existing_readme.read_text(encoding="utf-8")

    # Atomic 1-Click Multi-File Rollback: restores README.md v1 AND removes newly created modules!
    rb = studio_svc.rollback_studio_run_from_workspace(run["id"], actor="matt")
    assert rb["status"] == "rolled_back"
    assert existing_readme.read_text(encoding="utf-8") == "# Legacy Service v1\n"
    assert not (ws / "pricing" / "tiers.py").exists()
    assert not (ws / "pricing" / "checkout.py").exists()
    assert not (ws / "tests" / "test_checkout.py").exists()


# ---------------------------------------------------------------------------
# 4. Strict No-Host-Execution Containment Invariant
# ---------------------------------------------------------------------------

def test_no_host_execution_when_qwen_laptop_unreachable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    ws = tmp_path / "held_repo"
    ws.mkdir()
    unreachable_test_host = "198.51.100.254"  # RFC 5737 TEST-NET-2 unreachable non-loopback host
    monkeypatch.setenv("QC_STUDIO_ALLOWED_SANDBOX_HOSTS", unreachable_test_host)
    files = MULTIFILE_DISCOUNT_SOURCE + [{"path": "tests/test_checkout.py", "content": STRONG_CHECKOUT_TEST}]
    run = studio_svc.create_studio_run(
        title="Held When Laptop Offline",
        workspace_root=str(ws),
        proposed_files=files,
        sandbox_host=unreachable_test_host,
    )
    res = studio_svc.verify_studio_run(run["id"])
    assert res["status"] == "held_sandbox_unavailable"
    assert res["sandbox_backend"] == "held"
    assert res["baseline_tests_run"] == 0

    # Also verify uncontained double is rejected unless allow_uncontained_test_double=True
    local_double = prv.make_local_blackbox_isolated_transport()
    with pytest.raises(studio_svc.SoftwareStudioError, match="Refusing uncontained sandbox transport"):
        studio_svc.verify_studio_run(run["id"], sandbox_transport=local_double, allow_uncontained_test_double=False)


def test_localsystem_ssh_key_resolution_via_qwen_collective_data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    fake_systemprofile = tmp_path / "systemprofile"
    fake_systemprofile.mkdir()
    fake_operator_home = tmp_path / "OperatorUser"
    ssh_dir = fake_operator_home / ".ssh"
    ssh_dir.mkdir(parents=True)
    key_file = ssh_dir / "id_ed25519"
    key_file.write_text("dummy-public-placeholder", encoding="utf-8")
    op_data_dir = fake_operator_home / ".qwen-collective" / "data"
    op_data_dir.mkdir(parents=True)

    monkeypatch.setattr(Path, "home", classmethod(lambda cls: fake_systemprofile))
    monkeypatch.setattr(settings, "data_dir", op_data_dir)
    monkeypatch.delenv("QC_SANDBOX_SSH_KEY_PATH", raising=False)

    resolved = studio_svc.resolve_sandbox_ssh_key_path()
    assert resolved == key_file


# ---------------------------------------------------------------------------
# 5. Compositional DAG Port Type-Safety & `/studio` HTTP API + UI Routes
# ---------------------------------------------------------------------------

def test_compositional_dag_blocks_unverified_apply_and_serves_studio_http_ui(tmp_path: Path):
    # Port type-checker MUST reject wiring `propose_multifile_software_bundle` -> `apply_verified_multifile_bundle` directly!
    unsafe_dag = {
        "goal": "Attempt to bypass AST Mutation-Gated TDD verification",
        "nodes": [
            {"task_key": "step_propose", "block_id": "propose_multifile_software_bundle", "depends_on": [], "inputs": {"title": "Bypass Test"}},
            {
                "task_key": "step_apply",
                "block_id": "apply_verified_multifile_bundle",
                "depends_on": ["step_propose"],
                "inputs": {"studio_run_id": "$ref:step_propose.studio_run_id"},
            },
        ],
    }
    compiled = cdag.compile_compositional_dag(unsafe_dag)
    assert compiled["valid"] is False
    assert any(e["code"] == "PORT_TYPE_MISMATCH" for e in compiled["errors"])

    # HTTP REST API & UI smoke checks
    token = create_session_token("admin")
    headers = {"Authorization": f"Bearer {token}"}
    client = TestClient(app)

    c_resp = client.post(
        "/api/v1/studio/runs",
        headers=headers,
        json={
            "title": "HTTP Studio Bundle Smoke",
            "proposed_files": MULTIFILE_DISCOUNT_SOURCE + [{"path": "tests/test_checkout.py", "content": STRONG_CHECKOUT_TEST}],
        },
    )
    assert c_resp.status_code == 201, c_resp.text
    s_id = c_resp.json()["result"]["id"]

    client.cookies.set("qc_session", token)
    assert "Multi-File Software Studio" in client.get("/studio").text
    assert "HTTP Studio Bundle Smoke" in client.get(f"/studio/{s_id}").text
    assert "Multi-File Software Studio" in client.get("/").text


# ---------------------------------------------------------------------------
# 6. LIVE Hardware Execution on `qwen-laptop` (`100.101.187.115`) via Work Mode DAG
# ---------------------------------------------------------------------------

def test_live_qwen_laptop_root_image_sandbox_multifile_work_mode_dag(tmp_path: Path):
    probe = studio_svc.probe_qwen_laptop_sandbox_ready()
    if not probe["ready"]:
        pytest.skip(f"qwen-laptop sandbox not reachable in current environment: {probe}")

    ws_dir = tmp_path / "live_laptop_studio_repo"
    ws_dir.mkdir()
    (ws_dir / "README.md").write_text("# Live Fleet Studio Workspace\n", encoding="utf-8")

    files = MULTIFILE_DISCOUNT_SOURCE + [{"path": "tests/test_checkout.py", "content": STRONG_CHECKOUT_TEST}]
    dag = {
        "goal": "Propose, mutation-verify inside qwen-laptop root-image sandbox, apply, and document multi-file pricing package.",
        "nodes": [
            {
                "task_key": "step_propose",
                "block_id": "propose_multifile_software_bundle",
                "depends_on": [],
                "inputs": {
                    "title": "Live qwen-laptop Multi-File Pricing Package",
                    "proposed_files": files,
                    "min_mutation_score": 0.90,
                },
            },
            {
                "task_key": "step_mutation_tdd",
                "block_id": "verify_multifile_mutation_tdd",
                "depends_on": ["step_propose"],
                "inputs": {"studio_run_id": "$ref:step_propose.studio_run_id", "max_mutants": 8},
            },
            {
                "task_key": "step_apply",
                "block_id": "apply_verified_multifile_bundle",
                "depends_on": ["step_mutation_tdd"],
                "inputs": {"studio_run_id": "$ref:step_mutation_tdd.studio_run_id"},
            },
            {
                "task_key": "step_deliverable",
                "block_id": "synthesize_verified_deliverable",
                "depends_on": ["step_mutation_tdd", "step_apply"],
                "inputs": {"title": "Verified Multi-File Software Studio Deliverable"},
            },
        ],
    }

    sess = wm_work.create_work_session(
        title="Live Phase 3 Software Studio DAG",
        objective=dag["goal"],
        actor="matt",
        autonomy_tier=1,
        workspace_leases=[{"root_path": str(ws_dir), "access_mode": "read_write"}],
        explicit_dag=dag,
    )
    adv = wm_work.advance_work_session(sess["id"], max_steps=10, actor="matt")
    assert adv["status"] == "completed", adv

    runs = studio_svc.list_studio_runs(work_session_id=sess["id"])
    assert len(runs) == 1
    live_run = studio_svc.get_studio_run(runs[0]["id"])
    assert live_run["status"] == "applied_to_workspace"
    assert live_run["sandbox_backend"] == "qwen_laptop_root_image"
    assert live_run["pinned_image_sha256"] == prv.PINNED_LINUX_ROOT_IMAGE_SHA256
    assert live_run["diagnostics"]["filesystem_and_network_containment"] is True
    assert live_run["diagnostics"]["cleanup_confirmed"] is True
    assert live_run["mutants_total"] >= 4
    assert live_run["mutation_score"] >= 0.90
    assert all(m["sandbox_unit"].startswith("qc-sandbox-") and m["sandbox_unit"].endswith(".service") for m in live_run["mutants"])
    assert (ws_dir / "pricing" / "checkout.py").is_file()
    assert (ws_dir / "pricing" / "tiers.py").is_file()
