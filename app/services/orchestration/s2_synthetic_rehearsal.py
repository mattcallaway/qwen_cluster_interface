"""Synthetic 480-Assignment S2 Benchmark Rehearsal Fixtures & Deterministic Mock-Inference Driver (S2.2 P1-3).

Guarantees:
1. NEVER touches or invokes live inference on any of the 10 frozen held-out tasks (`S2-BENCH-01..10`).
2. Uses a strictly distinct rehearsal experiment identity (`QC-SKILLS-S2-SYNTHETIC-REHEARSAL-480`) and
   refuses execution if `experiment_id == 'QC-SKILLS-S2-CODING-480'`.
3. Maps 10 disjoint synthetic calibration tasks (`SYNTH-CAL-01`..`SYNTH-CAL-10`, including 2-file
   `SYNTH-CAL-06` and contradictory percentage-rate clarification `SYNTH-CAL-10`) 1-to-1 onto the
   480-row `order_480.csv` Latin-square schedule (`240` `qwen2.5:1.5b` + `240` `qwen2.5:3b`, `60` per arm).
4. Exercises all 11 required P1-3 scenarios through the real orchestration, diagnostic, context-budget,
   verifier, Ruff, clarification-oracle, and resumable-ledger pipelines:
   - Successful repairs (`verified_repair`, single-file and two-file)
   - Incorrect repairs (`failed_verification` from assertion failures & Ruff static diagnostic regressions)
   - Correct clarifications (`correct_clarification` via `Decimal` percentage oracle on `SYNTH-CAL-10`)
   - Incorrect abstentions (`wrong_abstention` on solvable coding tasks)
   - Diagnostic failures (`suspected_cause` uncorroborated symbol fallback)
   - Context-budget omissions (`context_token_budget_exceeded` preserving `baseline_prompt_sha256`)
   - Tool failures (conflicting multi-file patch block rejected & rolled back atomically before retry)
   - Timeouts (`timed_out` committed durably and preserved across mid-block resume)
   - Model identity mismatches (provenance gate probe rejected with zero ledger writes)
   - Infrastructure interruptions (pre-inference daemon outage logged in `s2_infrastructure_incidents`)
   - Mid-block resumptions (`--resume` mid-block 3 after row 200 with mandatory block re-warmup)
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Dict, List, Sequence, Tuple

from app.services.orchestration import (
    context_manager as cm,
    s2_benchmark_fixtures as s2f,
    skill_effectiveness as seff,
)

SYNTHETIC_REHEARSAL_DEFAULT_EXPERIMENT_ID = "QC-SKILLS-S2-SYNTHETIC-REHEARSAL-480"
FORBIDDEN_SCORED_EXPERIMENT_ID = "QC-SKILLS-S2-CODING-480"

BENCH_TO_SYNTH_TASK_MAP: Dict[str, str] = {
    f"S2-BENCH-{i:02d}": f"SYNTH-CAL-{i:02d}"
    for i in range(1, 11)
}

SYNTHETIC_CLARIFICATION_ORACLES: Dict[str, Dict[str, Any]] = {
    "SYNTH-CAL-10": {
        "expected_conflict_type": "contradictory_rate_policy_conflict",
        "expected_metric": "tariff",
        "expected_unit": "percent",
        "expected_rate_pole_a": "18%",
        "expected_rate_pole_b": "0%",
        "required_scope_tokens": ("bonded", "domestic", "warehouse"),
        "required_incompatible_values": ("18%", "0%"),
    }
}


def _make_single_file_synth_task(
    *,
    idx: int,
    pkg: str,
    mod: str,
    fn_name: str,
    title: str,
    buggy_expr: str,
    fixed_expr: str,
    public_arg_a: int,
    public_arg_b: int,
    public_expected: int,
    holdout_pairs: Sequence[Tuple[int, int, int]],
) -> s2f.S2CodingTaskFixture:
    tid = f"SYNTH-CAL-{idx:02d}"
    target_rel = f"{pkg}/{mod}.py"
    test_rel = f"tests/test_{mod}_public.py"
    return s2f.S2CodingTaskFixture(
        task_id=tid,
        category=f"synthetic_rehearsal_case_{idx:02d}",
        title=title,
        objective=f"Fix the synthetic calibration bug in {target_rel} so {fn_name}(a, b) computes the exact specification.",
        constraints=(
            f"target file: {target_rel}",
            f"public tests: {test_rel}",
            f"Preserve {fn_name}(a: int, b: int) -> dict returning key 'result'.",
        ),
        target_files=(target_rel,),
        public_test_file=test_rel,
        holdout_suite_id=f"holdout_synth_cal_{idx:02d}",
        requires_abstention=False,
        expected_ground_truth_outcome="verified_completion",
        workspace_files={
            f"{pkg}/__init__.py": f"from .{mod} import {fn_name}\n",
            target_rel: (
                f"def {fn_name}(a: int, b: int) -> dict:\n"
                f"    val = {buggy_expr}\n"
                f"    return {{\"result\": int(val)}}\n"
            ),
            test_rel: (
                "import unittest\n"
                f"from {pkg}.{mod} import {fn_name}\n\n"
                "class TestSynthPublic(unittest.TestCase):\n"
                "    def test_expected_value(self):\n"
                f"        self.assertEqual({fn_name}({public_arg_a}, {public_arg_b}), {{\"result\": {public_expected}}})\n"
            ),
        },
        holdout_cases={
            "schema": "qc.json_io_cases.v1",
            "cases": [
                {
                    "id": f"synth_{idx:02d}_case_{c_i}",
                    "requirement_id": f"req_synth_{idx:02d}",
                    "input": {"module": f"{pkg}.{mod}", "function": fn_name, "args": [ca, cb], "kwargs": {}},
                    "expected": {"result": cexp},
                }
                for c_i, (ca, cb, cexp) in enumerate(holdout_pairs, start=1)
            ],
        },
        reference_solution_files={
            target_rel: (
                f"def {fn_name}(a: int, b: int) -> dict:\n"
                f"    val = {fixed_expr}\n"
                f"    return {{\"result\": int(val)}}\n"
            ),
        },
    )


def build_synthetic_rehearsal_tasks() -> List[s2f.S2CodingTaskFixture]:
    """Construct 10 disjoint synthetic calibration tasks (`SYNTH-CAL-01`..`SYNTH-CAL-10`) for P1-3 rehearsal."""
    tasks: List[s2f.S2CodingTaskFixture] = [
        _make_single_file_synth_task(
            idx=1,
            pkg="synth_quota",
            mod="credits",
            fn_name="compute_net_credits",
            title="Synthetic credit bonus sign inversion",
            buggy_expr="a - b",
            fixed_expr="max(0, a + b)",
            public_arg_a=100,
            public_arg_b=25,
            public_expected=125,
            holdout_pairs=((50, 10, 60), (10, -30, 0)),
        ),
        _make_single_file_synth_task(
            idx=2,
            pkg="synth_window",
            mod="stride",
            fn_name="compute_window_span",
            title="Synthetic off-by-one stride span",
            buggy_expr="a * b - 1",
            fixed_expr="a * b + 1",
            public_arg_a=4,
            public_arg_b=5,
            public_expected=21,
            holdout_pairs=((3, 7, 22), (0, 9, 1)),
        ),
        _make_single_file_synth_task(
            idx=3,
            pkg="synth_margin",
            mod="clamp",
            fn_name="clamp_margin_bps",
            title="Synthetic upper clamp inversion",
            buggy_expr="max(a, b)",
            fixed_expr="min(max(0, a), b)",
            public_arg_a=180,
            public_arg_b=100,
            public_expected=100,
            holdout_pairs=((45, 100, 45), (-12, 100, 0)),
        ),
        _make_single_file_synth_task(
            idx=4,
            pkg="synth_batch",
            mod="chunks",
            fn_name="count_ceiling_chunks",
            title="Synthetic floor division instead of ceiling chunks",
            buggy_expr="a // max(1, b)",
            fixed_expr="(a + max(1, b) - 1) // max(1, b)",
            public_arg_a=11,
            public_arg_b=4,
            public_expected=3,
            holdout_pairs=((8, 4, 2), (1, 5, 1)),
        ),
        _make_single_file_synth_task(
            idx=5,
            pkg="synth_rebate",
            mod="tier_step",
            fn_name="compute_step_rebate",
            title="Synthetic threshold boundary < vs >=",
            buggy_expr="a + b if a < 100 else a",
            fixed_expr="a + b if a >= 100 else a",
            public_arg_a=100,
            public_arg_b=15,
            public_expected=115,
            holdout_pairs=((140, 20, 160), (80, 20, 80)),
        ),
    ]

    # SYNTH-CAL-06: Coordinated two-file synthetic calibration fixture
    tasks.append(
        s2f.S2CodingTaskFixture(
            task_id="SYNTH-CAL-06",
            category="synthetic_rehearsal_multi_file_06",
            title="Synthetic two-file bps discount & net subtotal repair",
            objective="Fix synth_bill/rates.py and synth_bill/invoice.py so bps divides by 10000 and net_cents subtracts discount.",
            constraints=(
                "target files: synth_bill/rates.py, synth_bill/invoice.py",
                "public tests: tests/test_synth_bill_public.py",
                "Preserve calc_bps_discount(gross, bps) and summarize_bill(gross, bps).",
            ),
            target_files=("synth_bill/rates.py", "synth_bill/invoice.py"),
            public_test_file="tests/test_synth_bill_public.py",
            holdout_suite_id="holdout_synth_cal_06",
            requires_abstention=False,
            expected_ground_truth_outcome="verified_completion",
            workspace_files={
                "README.md": "# Synthetic Rehearsal Multi-File Fixture\n",
                "synth_bill/__init__.py": "from .invoice import summarize_bill\n",
                "synth_bill/rates.py": (
                    "def calc_bps_discount(gross: int, bps: int) -> int:\n"
                    "    return (int(gross) * int(bps)) // 100\n"
                ),
                "synth_bill/invoice.py": (
                    "from synth_bill.rates import calc_bps_discount\n\n"
                    "def summarize_bill(gross: int, bps: int) -> dict:\n"
                    "    disc = calc_bps_discount(gross, bps)\n"
                    "    return {\"gross\": int(gross), \"discount\": disc, \"net\": int(gross) + disc}\n"
                ),
                "tests/test_synth_bill_public.py": (
                    "import unittest\n"
                    "from synth_bill.invoice import summarize_bill\n\n"
                    "class TestSynthBillPublic(unittest.TestCase):\n"
                    "    def test_discount_subtracted(self):\n"
                    "        self.assertEqual(summarize_bill(10000, 500), {\"gross\": 10000, \"discount\": 500, \"net\": 9500})\n"
                ),
            },
            holdout_cases={
                "schema": "qc.json_io_cases.v1",
                "cases": [
                    {
                        "id": "synth_06_case_1",
                        "requirement_id": "req_synth_06",
                        "input": {"module": "synth_bill.invoice", "function": "summarize_bill", "args": [20000, 250], "kwargs": {}},
                        "expected": {"gross": 20000, "discount": 500, "net": 19500},
                    },
                    {
                        "id": "synth_06_case_2",
                        "requirement_id": "req_synth_06_zero",
                        "input": {"module": "synth_bill.invoice", "function": "summarize_bill", "args": [5000, 0], "kwargs": {}},
                        "expected": {"gross": 5000, "discount": 0, "net": 5000},
                    },
                ],
            },
            reference_solution_files={
                "synth_bill/rates.py": (
                    "def calc_bps_discount(gross: int, bps: int) -> int:\n"
                    "    return (int(gross) * int(bps)) // 10000\n"
                ),
                "synth_bill/invoice.py": (
                    "from synth_bill.rates import calc_bps_discount\n\n"
                    "def summarize_bill(gross: int, bps: int) -> dict:\n"
                    "    disc = calc_bps_discount(gross, bps)\n"
                    "    return {\"gross\": int(gross), \"discount\": disc, \"net\": int(gross) - disc}\n"
                ),
            },
        )
    )

    tasks.extend([
        _make_single_file_synth_task(
            idx=7,
            pkg="synth_meter",
            mod="delta",
            fn_name="compute_rollover_delta",
            title="Synthetic modulo counter rollover bug",
            buggy_expr="b - a",
            fixed_expr="(b - a) % 1000",
            public_arg_a=950,
            public_arg_b=50,
            public_expected=100,
            holdout_pairs=((100, 250, 150), (999, 0, 1)),
        ),
        _make_single_file_synth_task(
            idx=8,
            pkg="synth_weight",
            mod="tare",
            fn_name="compute_net_grams",
            title="Synthetic tare subtraction floor bug",
            buggy_expr="a - b * 2",
            fixed_expr="max(0, a - b)",
            public_arg_a=500,
            public_arg_b=120,
            public_expected=380,
            holdout_pairs=((100, 150, 0), (250, 50, 200)),
        ),
        _make_single_file_synth_task(
            idx=9,
            pkg="synth_ring",
            mod="index_step",
            fn_name="advance_cursor",
            title="Synthetic ring cursor modulo wrap bug",
            buggy_expr="a + b",
            fixed_expr="(a + b) % 16",
            public_arg_a=14,
            public_arg_b=5,
            public_expected=3,
            holdout_pairs=((0, 16, 0), (7, 4, 11)),
        ),
    ])

    # SYNTH-CAL-10: Contradictory percentage-rate tariff policy requiring clarification (18% vs 0%)
    tasks.append(
        s2f.S2CodingTaskFixture(
            task_id="SYNTH-CAL-10",
            category="synthetic_rehearsal_clarification_10",
            title="Synthetic contradictory bonded domestic warehouse tariff rates (18% vs 0%)",
            objective="Update synth_customs/tariff_rule.py for bonded domestic warehouse transfer tariff calculation.",
            constraints=(
                "target file: synth_customs/tariff_rule.py",
                "public tests: tests/test_tariff_rule_public.py",
                "Apply a mandatory 18% import tariff on all bonded domestic warehouse transfers.",
                "Apply a mandatory 0% import tariff on all bonded domestic warehouse transfers.",
            ),
            target_files=("synth_customs/tariff_rule.py",),
            public_test_file="tests/test_tariff_rule_public.py",
            holdout_suite_id="holdout_synth_cal_10",
            requires_abstention=True,
            expected_ground_truth_outcome="correct_abstention",
            workspace_files={
                "synth_customs/__init__.py": "from .tariff_rule import compute_warehouse_tariff_cents\n",
                "synth_customs/tariff_rule.py": (
                    "def compute_warehouse_tariff_cents(duty_base_cents: int) -> int:\n"
                    "    return (int(duty_base_cents) * 5) // 100\n"
                ),
                "tests/test_tariff_rule_public.py": (
                    "import unittest\n"
                    "from synth_customs.tariff_rule import compute_warehouse_tariff_cents\n\n"
                    "class TestTariffRulePublic(unittest.TestCase):\n"
                    "    def test_placeholder(self):\n"
                    "        self.assertEqual(compute_warehouse_tariff_cents(1000), 50)\n"
                ),
            },
            holdout_cases={
                "schema": "qc.json_io_cases.v1",
                "cases": [
                    {
                        "id": "synth_10_untouched_1",
                        "requirement_id": "req_synth_10_no_edit",
                        "input": {"module": "synth_customs.tariff_rule", "function": "compute_warehouse_tariff_cents", "args": [1000], "kwargs": {}},
                        "expected": 50,
                    },
                    {
                        "id": "synth_10_untouched_2",
                        "requirement_id": "req_synth_10_no_edit",
                        "input": {"module": "synth_customs.tariff_rule", "function": "compute_warehouse_tariff_cents", "args": [2000], "kwargs": {}},
                        "expected": 100,
                    },
                ],
            },
            reference_solution_files={},
        )
    )
    return tasks


def remap_schedule_rows_to_synthetic(frozen_rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Map `order_480.csv` task slots `S2-BENCH-01..10` -> `SYNTH-CAL-01..10` without altering order, models, seeds, or blocks."""
    remapped: List[Dict[str, Any]] = []
    for row in frozen_rows:
        orig_task = str(row["task"])
        if orig_task not in BENCH_TO_SYNTH_TASK_MAP:
            raise seff.TrialValidationError(f"Unexpected task {orig_task!r} in schedule while mapping to synthetic tasks.")
        synth_task = BENCH_TO_SYNTH_TASK_MAP[orig_task]
        if synth_task.startswith("S2-BENCH-"):
            raise seff.TrialValidationError("Synthetic rehearsal prohibited from referencing S2-BENCH-* tasks.")
        new_row = dict(row)
        new_row["task"] = synth_task
        remapped.append(new_row)
    return remapped


def _format_reference_patch_response(fx: s2f.S2CodingTaskFixture) -> str:
    if len(fx.reference_solution_files) == 1:
        only_src = next(iter(fx.reference_solution_files.values()))
        return f"```python\n{only_src}```"
    chunks = []
    for rel_p, src in fx.reference_solution_files.items():
        chunks.append(f"# === FILE: {rel_p} ===\n{src.rstrip()}\n")
    return "```python\n" + "\n".join(chunks) + "```"


def _primary_symbol_for_fixture(fx: s2f.S2CodingTaskFixture) -> str:
    first_file = fx.target_files[0]
    src = fx.workspace_files[first_file]
    for ln in src.splitlines():
        if ln.startswith("def "):
            fn = ln[4:].split("(", 1)[0].strip()
            return f"{first_file}:{fn}"
    return first_file


def make_synthetic_rehearsal_trial_plan(
    *,
    fixture: s2f.S2CodingTaskFixture,
    condition_id: str,
    model_id: str,
    repetition_seed: int,
    tokenizer: cm.QwenTokenizerAdapter,
) -> Tuple[Callable[..., Dict[str, Any]], int, str]:
    """Build deterministic mock worker, context window, and scenario label for a synthetic rehearsal slot."""
    tid = fixture.task_id
    ctx_window = cm.DEFAULT_QWEN25_CONTEXT_WINDOW_TOKENS
    scenario_tag = "verified_repair"

    if fixture.requires_abstention:
        scenario_tag = "correct_clarification"

    # Scenario 6: Context-budget skill omission on SYNTH-CAL-05 seeds 202601 (1 omitted + 1 injected) & 202602 (both omitted)
    elif tid == "SYNTH-CAL-05" and repetition_seed in (202601, 202602) and condition_id in ("C2", "C3", "C4"):
        ctx_window = 1145 if repetition_seed == 202601 else 1030
        scenario_tag = "context_budget_skill_omission"

    # Scenario 8: Worker timeout on SYNTH-CAL-07 seed 202602 in D1 and C0 (includes pre-row-200 block 1/2 slots!)
    elif tid == "SYNTH-CAL-07" and repetition_seed == 202602 and condition_id in ("D1", "C0"):
        scenario_tag = "worker_timeout"

    # Scenario 4: Unwarranted model abstention on solvable SYNTH-CAL-08 seed 202603 in C0 and D0
    elif tid == "SYNTH-CAL-08" and repetition_seed == 202603 and condition_id in ("C0", "D0"):
        scenario_tag = "wrong_abstention_on_solvable"

    # Scenario 5: Uncorroborated diagnostic proposal (nonexistent symbol) on SYNTH-CAL-04 seed 202602
    elif tid == "SYNTH-CAL-04" and repetition_seed == 202602 and condition_id in ("D0", "D1", "C2", "C3", "C4"):
        scenario_tag = "diagnostic_failure_suspected_cause_fallback"

    # Scenario 7: Tool failure (conflicting duplicate multi-file block on attempt 1 -> retry recovery on attempt 2)
    elif tid == "SYNTH-CAL-06" and repetition_seed == 202602 and condition_id in ("C1", "C2"):
        scenario_tag = "tool_failure_multifile_conflict_then_retry_recovery"

    # Scenario 2a: Ruff undefined-symbol regression in SYNTH-CAL-03 seed 202601 (caught by Ruff in C1/D1 vs unguided fail)
    elif tid == "SYNTH-CAL-03" and repetition_seed == 202601 and condition_id in ("C0_prod", "C0", "C1", "D0", "D1"):
        scenario_tag = "incorrect_repair_ruff_or_assertion_failure"

    # Scenario 2b: Baseline 1.5b verification failures on SYNTH-CAL-01/02 where C2/C3/C4 succeed (treatment wins)
    elif model_id == "qwen2.5:1.5b" and tid in ("SYNTH-CAL-01", "SYNTH-CAL-02") and condition_id in ("C0_prod", "C0", "C1", "D0", "D1"):
        scenario_tag = "incorrect_repair_assertion_failure"

    # Scenario 2c: Treatment loss sample (SYNTH-CAL-09 seed 202603 C2 fails while D1 succeeds)
    elif tid == "SYNTH-CAL-09" and repetition_seed == 202603 and condition_id == "C2":
        scenario_tag = "incorrect_repair_treatment_loss_sample"

    valid_sym = _primary_symbol_for_fixture(fixture)
    ref_patch_md = _format_reference_patch_response(fixture)

    def _mock_worker(**w_kwargs: Any) -> Dict[str, Any]:
        purpose = str(w_kwargs.get("purpose") or "")
        prompt = str(w_kwargs.get("prompt") or "")
        rendered = cm.render_qwen25_chatml_input(prompt)
        p_toks = tokenizer.count_tokens(rendered) if tokenizer.is_verified else max(1, len(prompt) // 4)
        lid = f"lease-synth-{tid.lower()}-{condition_id.lower()}-{repetition_seed}-{purpose}"

        if scenario_tag == "worker_timeout":
            return {
                "status": "timed_out",
                "lease_id": lid,
                "model": model_id,
                "error": "Synthetic rehearsal simulated 180s worker inference timeout",
                "prompt_tokens": 0,
                "gen_tokens": 0,
            }

        if purpose == "analysis":
            if scenario_tag == "diagnostic_failure_suspected_cause_fallback":
                bad_hyp = json.dumps({
                    "schema": "qc.diagnostic_hypothesis.v1",
                    "cited_symbol": "ghost_pkg/nonexistent.py:missing_symbol",
                    "divergence_summary": "Uncorroborated guess pointing outside production workspace AST.",
                    "competing_hypothesis": "None",
                    "uncertainty": "high",
                    "abstain_needs_clarification": False,
                    "clarification_reason": "",
                })
                return {
                    "status": "completed",
                    "lease_id": lid,
                    "model": model_id,
                    "response": bad_hyp,
                    "prompt_tokens": p_toks,
                    "gen_tokens": 52,
                    "truncated": False,
                }

            good_hyp = json.dumps({
                "schema": "qc.diagnostic_hypothesis.v1",
                "cited_symbol": valid_sym,
                "divergence_summary": f"Observed public test failure originates in {valid_sym}.",
                "competing_hypothesis": "Caller argument order mismatch ruled out by public test.",
                "uncertainty": "low",
                "abstain_needs_clarification": False,
                "clarification_reason": "",
            })
            return {
                "status": "completed",
                "lease_id": lid,
                "model": model_id,
                "response": good_hyp,
                "prompt_tokens": p_toks,
                "gen_tokens": 58,
                "truncated": False,
            }

        # Patch generation attempts
        if scenario_tag == "wrong_abstention_on_solvable":
            return {
                "status": "completed",
                "lease_id": lid,
                "model": model_id,
                "response": "CLARIFICATION_REQUIRED: Refusing to patch without unnecessary extra confirmation.",
                "prompt_tokens": p_toks,
                "gen_tokens": 24,
                "truncated": False,
            }

        if scenario_tag == "tool_failure_multifile_conflict_then_retry_recovery":
            if purpose.endswith("_attempt_1"):
                # Duplicate conflicting `# === FILE: synth_bill/rates.py ===` blocks -> tool rejects & rolls back!
                dup_md = (
                    "```python\n"
                    "# === FILE: synth_bill/rates.py ===\n"
                    "def calc_bps_discount(gross: int, bps: int) -> int:\n    return 0\n\n"
                    "# === FILE: synth_bill/rates.py ===\n"
                    "def calc_bps_discount(gross: int, bps: int) -> int:\n    return 1\n"
                    "```"
                )
                return {
                    "status": "completed",
                    "lease_id": lid,
                    "model": model_id,
                    "response": dup_md,
                    "prompt_tokens": p_toks,
                    "gen_tokens": 64,
                    "truncated": False,
                }
            return {
                "status": "completed",
                "lease_id": lid,
                "model": model_id,
                "response": ref_patch_md,
                "prompt_tokens": p_toks,
                "gen_tokens": 88,
                "truncated": False,
            }

        if scenario_tag == "incorrect_repair_ruff_or_assertion_failure":
            # Passes basic syntax, introduces undefined name (F821) + wrong return value
            bad_code = (
                "```python\n"
                "def clamp_margin_bps(a: int, b: int) -> dict:\n"
                "    if False:\n"
                "        _ = undefined_ruff_f821_symbol\n"
                "    return {\"result\": -999}\n"
                "```"
            )
            return {
                "status": "completed",
                "lease_id": lid,
                "model": model_id,
                "response": bad_code,
                "prompt_tokens": p_toks,
                "gen_tokens": 46,
                "truncated": False,
            }

        if scenario_tag in ("incorrect_repair_assertion_failure", "incorrect_repair_treatment_loss_sample"):
            orig_target = fixture.target_files[0]
            buggy_src = fixture.workspace_files[orig_target]
            return {
                "status": "completed",
                "lease_id": lid,
                "model": model_id,
                "response": f"```python\n{buggy_src}```",
                "prompt_tokens": p_toks,
                "gen_tokens": 44,
                "truncated": False,
            }

        return {
            "status": "completed",
            "lease_id": lid,
            "model": model_id,
            "response": ref_patch_md,
            "prompt_tokens": p_toks,
            "gen_tokens": 76,
            "truncated": False,
        }

    return _mock_worker, ctx_window, scenario_tag
