"""Increment S2 — Post-Assembly Context Budget Accounting & Live Ruff 0.17.7 Verification Suite.

Covers READ_ME_FIRST.md & S2 §5–§6 requirements:
1. Verified matching Qwen2.5 BPE tokenizer (`QwenTokenizerAdapter`) counting fully rendered ChatML input
   (`<|im_start|>system...`, `<|im_start|>user...`, `<|im_start|>assistant\\n`), user constraints,
   `<evidence_data>`, repair feedback, optional `<advisory_method>` skill cards, `reserved_generation_tokens`,
   and `64`-token safety margin.
2. Proof that `bytes / 3` is NOT a guaranteed upper bound and is never relied upon as one.
3. Fail-safe card omission when tokenizer capacity is uncertain/unverified, preserving exact baseline prompt SHA-256.
4. Explicit structured `mandatory_budget_exceeded` result when mandatory input alone cannot fit.
5. Boundary tests across Unicode (CJK, emoji, combining marks), Python source, unified diffs, diagnostic logs,
   long 256-char identifiers, and exact 1-token overflow (`available == candidate_tokens` vs `candidate_tokens - 1`).
6. Live check-only `ruff 0.17.7` execution and diff-aware comparison (`run_ruff_check_on_source` &
   `compare_ruff_diagnostics_diff_aware`) against the isolated experimental environment binary.
"""
from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

import pytest

from app.services.orchestration import (
    context_manager as cm,
    ruff_check_adapter as rca,
    skill_registry as sr,
)


def _get_verified_tokenizer() -> cm.QwenTokenizerAdapter:
    tok = cm.QwenTokenizerAdapter()
    assert tok.is_verified is True, f"Expected verified Qwen2.5 tokenizer in S2 venv, got: {tok.unverified_reason}"
    assert tok.tokenizer_sha256 == cm.PINNED_QWEN25_TOKENIZER_SHA256
    return tok


def _load_repair_v020_card() -> dict:
    reg = sr.SkillRegistry.load_default()
    entry = next(e for e in reg.entries if e["id"] == "repair-with-test" and e["version"] == "0.2.0")
    parsed, err = reg.load_verified_card(entry)
    assert err is None and parsed is not None
    return {
        "id": entry["id"],
        "version": entry["version"],
        "sha256": parsed["sha256"],
        "body": parsed["body"],
    }


def test_qwen25_tokenizer_proves_bytes_div_3_is_not_guaranteed_upper_bound() -> None:
    """Demonstrate concrete ASCII operator/punctuation inputs where Qwen2.5 BPE tokens > utf8_bytes / 3."""
    tok = _get_verified_tokenizer()
    # Single-byte ASCII punctuation/symbols separated so BPE cannot merge adjacent tokens
    dense_ascii = "".join(["~`@^|\\$"[(i % 7)] + "\n" for i in range(120)])
    utf8_bytes = len(dense_ascii.encode("utf-8"))
    actual_tokens = tok.count_tokens(dense_ascii)
    assert actual_tokens is not None
    # 240 UTF-8 bytes -> bytes/3 == 80, whereas actual BPE token count is >= 120!
    assert actual_tokens > (utf8_bytes / 3.0), (
        f"Expected actual BPE tokens ({actual_tokens}) > bytes/3 ({utf8_bytes / 3.0})"
    )


def test_exact_one_token_overflow_and_baseline_hash_preservation() -> None:
    """Verify exact 1-token boundary: `candidate_tokens == available` injects; `candidate_tokens == available + 1` omits with identical baseline SHA-256."""
    tok = _get_verified_tokenizer()
    skill = _load_repair_v020_card()
    inputs = {
        "target_file_source": "def compute_margin(rev: int, cost: int) -> int:\n    return rev + cost\n",
        "public_tests_and_failure": "AssertionError: 150 != 50 in test_margin_subtraction",
    }
    constraints = ["Preserve function signature compute_margin(rev: int, cost: int) -> int."]

    probe = cm.assemble_budgeted_inference_prompt(
        instruction="Fix the subtraction defect in compute_margin.",
        inputs=inputs,
        user_constraints=constraints,
        repair_feedback_text="Attempt 1 failed public_test_suite_passed.",
        optional_skill=skill,
        reserved_generation_tokens=512,
        safety_margin_tokens=64,
        model_context_window_tokens=4096,
        tokenizer=tok,
    )
    assert probe["status"] == "ok_skill_injected"
    assert probe["skill_injected"] is True
    cand_tokens = probe["final_rendered_tokens"]
    mand_tokens = probe["mandatory_rendered_tokens"]
    assert cand_tokens > mand_tokens > probe["chat_template_and_system_tokens"] > 0

    # 1. Exact fit: available_input_tokens == cand_tokens -> window = cand_tokens + 512 + 64
    exact_window = cand_tokens + 512 + 64
    fit_res = cm.assemble_budgeted_inference_prompt(
        instruction="Fix the subtraction defect in compute_margin.",
        inputs=inputs,
        user_constraints=constraints,
        repair_feedback_text="Attempt 1 failed public_test_suite_passed.",
        optional_skill=skill,
        reserved_generation_tokens=512,
        safety_margin_tokens=64,
        model_context_window_tokens=exact_window,
        tokenizer=tok,
    )
    assert fit_res["status"] == "ok_skill_injected"
    assert fit_res["skill_injected"] is True
    assert fit_res["remaining_input_headroom_tokens"] == 0
    assert '<advisory_method id="repair-with-test" version="0.2.0"' in fit_res["prompt"]

    # 2. One-token overflow: window = exact_window - 1 -> available_input_tokens == cand_tokens - 1
    one_over_res = cm.assemble_budgeted_inference_prompt(
        instruction="Fix the subtraction defect in compute_margin.",
        inputs=inputs,
        user_constraints=constraints,
        repair_feedback_text="Attempt 1 failed public_test_suite_passed.",
        optional_skill=skill,
        reserved_generation_tokens=512,
        safety_margin_tokens=64,
        model_context_window_tokens=exact_window - 1,
        tokenizer=tok,
    )
    assert one_over_res["status"] == "ok_skill_omitted_token_budget"
    assert one_over_res["skill_injected"] is False
    assert one_over_res["skill_omitted"] is True
    assert one_over_res["omission_reason"] == "context_token_budget_exceeded"
    assert one_over_res["overflow_tokens"] == 1
    assert "<advisory_method" not in one_over_res["prompt"]

    # Baseline prompt hash when skill is omitted MUST equal the baseline prompt built with optional_skill=None
    base_only = cm.assemble_budgeted_inference_prompt(
        instruction="Fix the subtraction defect in compute_margin.",
        inputs=inputs,
        user_constraints=constraints,
        repair_feedback_text="Attempt 1 failed public_test_suite_passed.",
        optional_skill=None,
        reserved_generation_tokens=512,
        safety_margin_tokens=64,
        model_context_window_tokens=exact_window - 1,
        tokenizer=tok,
    )
    assert one_over_res["prompt_sha256"] == base_only["prompt_sha256"] == one_over_res["baseline_prompt_sha256"]
    assert one_over_res["prompt"] == base_only["prompt"]


@pytest.mark.parametrize(
    "case_name,payload_text",
    [
        (
            "unicode_cjk_emoji_combining",
            "多币种税率计算：价格=¥12,450.00，税率=13% 🧪👨‍🔬 café naïve e\u0301 a\u0308 o\u0302!\n" * 6,
        ),
        (
            "long_256_char_identifiers",
            (
                "def calculate_" + ("consolidated_fiscal_quarter_adjustment_" * 6) + "v2(x: int) -> int:\n"
                "    return x * 2\n"
            ),
        ),
        (
            "unified_diff_payload",
            (
                "--- a/warehouse/ledger.py\n+++ b/warehouse/ledger.py\n"
                "@@ -14,7 +14,9 @@ def apply_allocation(batch, qty):\n"
                "-    remaining = batch.total + qty\n"
                "+    if qty < 0:\n+        raise ValueError('negative_qty')\n"
                "+    remaining = batch.total - qty\n"
            ),
        ),
        (
            "diagnostic_traceback_logs",
            (
                "Traceback (most recent call last):\n"
                "  File \"/src/src/tests/test_public.py\", line 42, in test_edge_boundary\n"
                "    self.assertEqual(reconcile_buckets([0, -1, 999999]), {'ok': True, 'net': 999998})\n"
                "AssertionError: {'ok': False, 'net': 1000000} != {'ok': True, 'net': 999998}\n"
            ),
        ),
    ],
)
def test_context_budget_across_unicode_identifiers_diffs_and_logs(case_name: str, payload_text: str) -> None:
    tok = _get_verified_tokenizer()
    skill = _load_repair_v020_card()
    res = cm.assemble_budgeted_inference_prompt(
        instruction=f"Diagnose and repair defect ({case_name}).",
        inputs={"artifact_payload": payload_text},
        optional_skill=skill,
        reserved_generation_tokens=384,
        safety_margin_tokens=64,
        model_context_window_tokens=4096,
        tokenizer=tok,
    )
    assert res["status"] == "ok_skill_injected"
    rendered = cm.render_qwen25_chatml_input(res["prompt"])
    assert tok.count_tokens(rendered) == res["final_rendered_tokens"]
    assert res["final_rendered_tokens"] + 384 + 64 <= 4096


def test_unverified_or_tampered_tokenizer_omits_optional_card_safely(tmp_path: Path) -> None:
    skill = _load_repair_v020_card()
    unverified_tok = cm.QwenTokenizerAdapter(force_unverified=True)
    assert unverified_tok.is_verified is False

    res = cm.assemble_budgeted_inference_prompt(
        instruction="Repair target function.",
        inputs={"target_file_source": "def f(x):\n    return x\n"},
        optional_skill=skill,
        reserved_generation_tokens=512,
        tokenizer=unverified_tok,
    )
    assert res["status"] == "ok_unverified_tokenizer_skill_omitted"
    assert res["skill_injected"] is False
    assert res["skill_omitted"] is True
    assert res["omission_reason"].startswith("unverified_tokenizer_capacity_uncertain:")
    assert res["prompt_sha256"] == res["baseline_prompt_sha256"]
    assert "<advisory_method" not in res["prompt"]

    # Tampered SHA-256 file also fails closed into unverified mode
    fake_tok_file = tmp_path / "bad_tokenizer.json"
    fake_tok_file.write_text('{"version": "1.0"}', encoding="utf-8")
    tampered_tok = cm.QwenTokenizerAdapter(tokenizer_json_path=fake_tok_file)
    assert tampered_tok.is_verified is False
    assert tampered_tok.unverified_reason.startswith("tokenizer_sha256_mismatch:")


def test_mandatory_input_overflow_returns_explicit_budget_error_without_truncation() -> None:
    tok = _get_verified_tokenizer()
    skill = _load_repair_v020_card()
    huge_code = "\n".join(f"def helper_fn_{i}(a: int, b: int) -> int:\n    return (a * {i}) - (b + {i})" for i in range(250))

    res = cm.assemble_budgeted_inference_prompt(
        instruction="Repair all functions.",
        inputs={"target_file_source": huge_code},
        per_input_chars=12000,
        optional_skill=skill,
        reserved_generation_tokens=1024,
        safety_margin_tokens=64,
        model_context_window_tokens=1400,
        tokenizer=tok,
    )
    assert res["status"] == "mandatory_budget_exceeded"
    assert res["mandatory_fits"] is False
    assert res["prompt"] is None
    assert res["skill_injected"] is False
    assert res["omission_reason"] == "mandatory_input_exceeds_context_window"
    assert res["overflow_tokens"] > 0


def test_live_ruff_0177_binary_check_only_and_diff_aware_comparison() -> None:
    ruff_bin = rca.resolve_default_ruff_executable()
    assert Path(ruff_bin).is_file() or shutil.which(ruff_bin) is not None, (
        f"Expected pinned ruff==0.17.7 executable in isolated S2 venv, got: {ruff_bin}"
    )

    before_src = (
        "def existing_helper(items=[]):\n"
        "    unused_legacy = 42\n"
        "    return len(items)\n\n"
        "def compute_net(gross: int, fee: int) -> int:\n"
        "    return gross + fee\n"
    )
    # Candidate 1: shifts existing_helper down by adding docstring/imports, fixes compute_net without adding defects
    after_clean_shift = (
        '"""Module docstring shifting line numbers down."""\n'
        "from typing import List\n\n"
        "def existing_helper(items=[]):\n"
        "    unused_legacy = 42\n"
        "    return len(items)\n\n"
        "def compute_net(gross: int, fee: int) -> int:\n"
        "    return gross - fee\n"
    )
    before_res = rca.run_ruff_check_on_source(before_src, target_filename="billing/net.py", executable=ruff_bin)
    after_clean_res = rca.run_ruff_check_on_source(after_clean_shift, target_filename="billing/net.py", executable=ruff_bin)
    assert before_res["status"] == "ok"
    assert len(before_res["diagnostics"]) >= 2  # B006 mutable default + F841 unused variable

    cmp_clean = rca.compare_ruff_diagnostics_diff_aware(
        before_source=before_src,
        after_source=after_clean_shift,
        before_result=before_res,
        after_result=after_clean_res,
    )
    # Only newly introduced or fatal issues fail; shifted B006/F841 are matched and preserved, while F401 is not in DEFAULT_CHECK_RULES
    assert cmp_clean["accepted"] is True, cmp_clean
    assert cmp_clean["newly_introduced_count"] == 0
    assert cmp_clean["preserved_or_shifted_count"] >= 2

    # Candidate 2: introduces undefined variable `missing_rate` (F821 fatal)
    after_undef = (
        "def existing_helper(items=[]):\n"
        "    unused_legacy = 42\n"
        "    return len(items)\n\n"
        "def compute_net(gross: int, fee: int) -> int:\n"
        "    return gross - fee - missing_rate\n"
    )
    after_undef_res = rca.run_ruff_check_on_source(after_undef, target_filename="billing/net.py", executable=ruff_bin)
    cmp_undef = rca.compare_ruff_diagnostics_diff_aware(
        before_source=before_src,
        after_source=after_undef,
        before_result=before_res,
        after_result=after_undef_res,
    )
    assert cmp_undef["accepted"] is False
    assert cmp_undef["has_fatal_syntax_or_undefined"] is True
    assert any(d["code"] == "F821" for d in cmp_undef["newly_introduced"])
