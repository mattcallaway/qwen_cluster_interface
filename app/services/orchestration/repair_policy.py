"""Adaptive Effort Escalation Ladder, Oracle-Safe Failure Repair & Decision Summaries (DELIB-011).

Provides:
1. `ESCALATION_LADDER` (bounded 7-step adaptive effort budgets).
2. `build_sanitized_repair_feedback` (5-step failure diagnosis without hidden test-oracle leakage).
3. `build_repository_repair_prompt` (domain-neutral repair prompt construction).
4. `strip_private_chain_of_thought`, `summarize_operational_decision`, and `extract_python_code_from_model_response`.
"""
from __future__ import annotations

import ast
import re
from typing import Any, Dict, List, Optional

from app.services.orchestration import context_manager

ESCALATION_LADDER: Dict[int, Dict[str, Any]] = {
    1: {
        "step": 1,
        "name": "direct_or_single_pass",
        "description": "Single-pass bounded inference or direct deterministic tool execution.",
        "max_model_calls": 1,
        "max_tokens": 512,
        "max_tool_calls": 2,
        "timeout_seconds": 60,
    },
    2: {
        "step": 2,
        "name": "structured_decomposition_and_tools",
        "description": "Decompose subproblems and invoke deterministic calculation/comparison/inspection tools.",
        "max_model_calls": 2,
        "max_tokens": 1024,
        "max_tool_calls": 5,
        "timeout_seconds": 120,
    },
    3: {
        "step": 3,
        "name": "targeted_retrieval_and_evidence_check",
        "description": "Retrieve scoped source snapshots, strip untrusted directives, and verify claim support.",
        "max_model_calls": 3,
        "max_tokens": 1536,
        "max_tool_calls": 8,
        "timeout_seconds": 180,
    },
    4: {
        "step": 4,
        "name": "role_model_upgrade",
        "description": "Route complex reasoning, code generation, or JSON synthesis to stronger local model (qwen2.5:3b).",
        "max_model_calls": 4,
        "max_tokens": 2048,
        "max_tool_calls": 10,
        "timeout_seconds": 240,
    },
    5: {
        "step": 5,
        "name": "targeted_failure_repair",
        "description": "Run 5-step failure diagnosis and targeted repair prompt against independent verifier feedback.",
        "max_model_calls": 6,
        "max_tokens": 2048,
        "max_tool_calls": 12,
        "timeout_seconds": 300,
    },
    6: {
        "step": 6,
        "name": "selective_replan_preserving_work",
        "description": "Replan failed or invalidated subgraph while preserving verified upstream artifacts.",
        "max_model_calls": 8,
        "max_tokens": 3072,
        "max_tool_calls": 15,
        "timeout_seconds": 360,
    },
    7: {
        "step": 7,
        "name": "honest_blocker_or_human_clarification",
        "description": "Halt unproductive retries; report exact verified partial work, blocker cause, and required user decision.",
        "max_model_calls": 8,
        "max_tokens": 3072,
        "max_tool_calls": 15,
        "timeout_seconds": 360,
    },
}


def strip_private_chain_of_thought(text: str) -> str:
    """Remove any <think>...</think> or raw chain-of-thought blocks before persistence or user display."""
    cleaned = re.sub(r"<think>[\s\S]*?</think>", "", str(text or ""), flags=re.I)
    cleaned = re.sub(r"<reasoning>[\s\S]*?</reasoning>", "", cleaned, flags=re.I)
    return cleaned.strip()


def summarize_operational_decision(
    *,
    task_key: str,
    selected_tool: str,
    verification_method: str,
    rationale: str,
    escalation_step: int = 1,
) -> str:
    """Create a concise, auditable operational decision summary without raw private chain-of-thought."""
    clean_rat = strip_private_chain_of_thought(rationale)
    first_line = clean_rat.splitlines()[0].strip() if clean_rat else "Selected next bounded contract action."
    return (
        f"[task={task_key} | tool={selected_tool} | verify={verification_method} | step={escalation_step}] "
        f"{first_line[:220]}"
    )


def extract_python_code_from_model_response(raw_text: str) -> str:
    """Extract candidate Python code from a model response (fenced or unfenced) after stripping any CoT tags."""
    cleaned = strip_private_chain_of_thought(raw_text)
    fenced = re.findall(r"```(?:python|py)?\s*([\s\S]*?)```", cleaned, re.I)
    code = max(fenced, key=len).strip() if fenced else cleaned.strip()
    code = re.sub(r"(?m)^(\s*)(\[UNTRUSTED_DIRECTIVE_STRIPPED[^\n]*\])", r"\1# \2", code)
    lines = code.splitlines()
    if lines and lines[0].endswith('"""') and not lines[0].lstrip().startswith(('"""', "'''", "#")):
        lines[0] = '"""' + lines[0]
        code = "\n".join(lines)
    elif len(lines) >= 2 and not lines[0].lstrip().startswith(('"""', "'''", "#")):
        try:
            ast.parse(code)
        except SyntaxError as syn_err:
            if getattr(syn_err, "lineno", None) == 1:
                commented_first = "\n".join([f"# {lines[0]}", *lines[1:]])
                try:
                    ast.parse(commented_first)
                    code = commented_first
                except SyntaxError:
                    pass
    return code + "\n"


def extract_multi_file_patches_from_model_response(
    raw_text: str,
    *,
    allowed_target_files: List[str],
    original_sources: Dict[str, str],
) -> Dict[str, str]:
    """Extract multi-file Python patches (`# === FILE: rel/path.py ===` blocks or JSON `{"files": {...}}`).

    Falls back cleanly for single-file responses and leaves unmentioned allowed target files at their
    original source so partial multi-file repairs remain syntactically evaluable.
    """
    import json

    allowed_norm = [f.replace("\\", "/").lstrip("/") for f in allowed_target_files]
    if len(allowed_norm) == 1:
        return {allowed_norm[0]: extract_python_code_from_model_response(raw_text)}

    cleaned = strip_private_chain_of_thought(raw_text or "")
    extracted: Dict[str, str] = {}

    # 1. Check JSON `{"files": {"rel/path.py": "..."}}` format
    start_j = cleaned.find("{")
    end_j = cleaned.rfind("}")
    if 0 <= start_j < end_j:
        try:
            parsed_j = json.loads(cleaned[start_j : end_j + 1])
            files_obj = parsed_j.get("files") if isinstance(parsed_j, dict) else None
            if isinstance(files_obj, dict):
                for raw_k, raw_v in files_obj.items():
                    nk = str(raw_k).replace("\\", "/").lstrip("/")
                    matched = next((af for af in allowed_norm if af == nk or af.endswith(f"/{nk}")), None)
                    if matched and isinstance(raw_v, str) and raw_v.strip():
                        extracted[matched] = raw_v.rstrip() + "\n"
        except ValueError:
            pass

    # 2. Check `# === FILE: rel/path.py ===` markers inside or across fenced python blocks
    if not extracted:
        fenced_blocks = re.findall(r"```(?:python|py)?\s*([\s\S]*?)```", cleaned, re.I)
        combined = "\n".join(fenced_blocks) if fenced_blocks else cleaned
        marker_re = re.compile(
            r"(?m)^\s*#\s*={2,}\s*FILE:\s*([A-Za-z0-9_./\\-]+\.py)\s*={0,}\s*$"
        )
        matches = list(marker_re.finditer(combined))
        for idx, m in enumerate(matches):
            raw_rel = m.group(1).replace("\\", "/").lstrip("/")
            seg_start = m.end()
            seg_end = matches[idx + 1].start() if idx + 1 < len(matches) else len(combined)
            seg_code = combined[seg_start:seg_end].strip()
            matched = next((af for af in allowed_norm if af == raw_rel or af.endswith(f"/{raw_rel}")), None)
            if matched and seg_code:
                norm_seg = seg_code + "\n"
                if matched in extracted and extracted[matched] != norm_seg:
                    extracted[matched] = f"<<CONFLICTING_DUPLICATE_FILE_BLOCKS:{matched}>>\n"
                else:
                    extracted[matched] = norm_seg

    # 3. Check markdown headings followed by fenced code blocks (`### warehouse/ledger.py` \n ```python ... ```)
    if not extracted:
        heading_block_re = re.compile(
            r"(?:^|\n)[#*`\s-]*([A-Za-z0-9_./-]+\.py)[`*:\s]*\n+```(?:python|py)?\s*([\s\S]*?)```",
            re.I,
        )
        for m in heading_block_re.finditer(cleaned):
            raw_rel = m.group(1).replace("\\", "/").lstrip("/")
            seg_code = m.group(2).strip()
            matched = next((af for af in allowed_norm if af == raw_rel or af.endswith(f"/{raw_rel}")), None)
            if matched and seg_code:
                norm_seg = seg_code + "\n"
                if matched in extracted and extracted[matched] != norm_seg:
                    extracted[matched] = f"<<CONFLICTING_DUPLICATE_FILE_BLOCKS:{matched}>>\n"
                else:
                    extracted[matched] = norm_seg

    if not extracted:
        # Fallback: assign single extracted code block to first target file
        extracted[allowed_norm[0]] = extract_python_code_from_model_response(raw_text)

    out: Dict[str, str] = {}
    for af in allowed_norm:
        out[af] = extracted.get(af, original_sources.get(af, ""))
    return out


def build_sanitized_repair_feedback(
    failure_class: str,
    verification_checks: List[Dict[str, Any]],
    raw_error: str = "",
    attempt_number: int = 1,
) -> Dict[str, Any]:
    """Execute Steps 1-4 of the 5-step failure repair cycle without leaking hidden test code/oracles."""
    failed_checks = [c for c in verification_checks if not c.get("passed", False)]
    failed_names = [c.get("name", "check") for c in failed_checks]

    sanitized_diagnostics: List[str] = []
    for c in failed_checks:
        detail = str(c.get("detail") or "")
        redacted = re.sub(
            r"(AssertionError:.*?)==\s*['\"]?[^'\"\n]+['\"]?",
            r"\1(expected value hidden by oracle guard)",
            detail,
        )
        redacted = re.sub(r"tests/[A-Za-z0-9_./-]+", "[independent_test_suite]", redacted)
        sanitized_diagnostics.append(f"{c.get('name')}: {redacted[:240]}")

    if raw_error and not sanitized_diagnostics:
        redacted_err = re.sub(
            r"(AssertionError:.*?)==\s*['\"]?[^'\"\n]+['\"]?",
            r"\1(expected value hidden)",
            raw_error,
        )
        sanitized_diagnostics.append(redacted_err[:240])

    if any("syntax" in n for n in failed_names):
        category = "syntax_error"
        repair_instruction = "Fix the syntax error so the module parses cleanly and exports all required functions."
        next_escalation = 4
    elif any("truncated" in n for n in failed_names) or failure_class == "truncation":
        category = "truncation"
        repair_instruction = "Emit a concise, complete response within token limits without repeating prompt boilerplate."
        next_escalation = 4
    elif any("ruff_check" in n for n in failed_names):
        category = "static_diagnostic_regression"
        repair_instruction = (
            "Remove newly introduced undefined names, syntax defects, or mutable-default/bugbear lint regressions "
            "flagged by Ruff while keeping all unit tests passing."
        )
        next_escalation = 4
    elif any("test_suite" in n or "isolated_execution" in n for n in failed_names):
        category = "test_assertion_failure"
        repair_instruction = (
            "Review the edge cases, boundary conditions, and return types required by the specification. "
            "Do not hardcode example outputs; implement the general algorithm."
        )
        next_escalation = 5
    elif any("citation" in n or "claim" in n or "factual" in n for n in failed_names):
        category = "missing_or_contradicted_evidence"
        repair_instruction = "Restrict all claims strictly to verified sources in <evidence_data> and include explicit source citations."
        next_escalation = 3
    else:
        category = failure_class or "validation_failure"
        repair_instruction = "Address the failed validation checks while preserving all mandatory user constraints."
        next_escalation = min(7, 3 + attempt_number)

    recommended_max_tokens = int(ESCALATION_LADDER.get(next_escalation, {}).get("max_tokens", 1024))
    return {
        "schema": "qc.repair_plan.v1",
        "attempt_number": attempt_number,
        "failure_category": category,
        "failed_check_names": failed_names,
        "sanitized_diagnostics": sanitized_diagnostics,
        "repair_instruction": repair_instruction,
        "recommended_escalation_step": next_escalation,
        "recommended_max_tokens": recommended_max_tokens,
        "oracle_exposure_prevented": True,
    }


def compact_test_failure_excerpt(raw_excerpt: str, max_chars: int = 360) -> str:
    """Strip verbose pytest/unittest runner banners and ephemeral execution tokens, keeping actionable assertion lines."""
    if not raw_excerpt:
        return ""
    sanitized_raw = re.sub(
        r'"(?:execution_token|hmac_sha256)"\s*:\s*"[0-9a-fA-F]+"',
        '"execution_token":"<redacted>"',
        str(raw_excerpt),
    )
    keep: List[str] = []
    for line in sanitized_raw.splitlines():
        s = line.strip()
        if not s:
            continue
        low = s.lower()
        if low.startswith(("platform ", "rootdir:", "cachedir:", "plugins:", "collecting ", "collected ")):
            continue
        if set(s) <= {"=", "-", "_"}:
            continue
        if any(tok in s for tok in ("FAIL", "ERROR", "AssertionError", "ValueError", "TypeError", "KeyError", "assert", "E   ", "!=")):
            keep.append(s)
    sanitized_lines = [l.strip() for l in sanitized_raw.splitlines() if l.strip()]
    chosen = "\n".join(keep[-8:]) if keep else "\n".join(sanitized_lines)[-max_chars:]
    return chosen[:max_chars]


def build_repository_repair_prompt(
    *,
    target_file: str,
    attempt: int,
    obj_texts: List[str],
    constraint_texts: List[str],
    target_source: str,
    pub_test_source: str,
    pub_failure_excerpt: str,
    last_repair: Dict[str, Any],
    prior_verified_procedures: Optional[List[Dict[str, Any]]] = None,
) -> str:
    """Build a domain-neutral repair prompt for repository bug-fix tasks."""
    proc_hint = ""
    if prior_verified_procedures:
        summaries = [
            str(p.get("procedure_summary") or "").strip()[:120]
            for p in prior_verified_procedures[:1]
            if p.get("procedure_summary")
        ]
        if summaries:
            proc_hint = f"Prior verified context: {'; '.join(summaries)}\n"

    compact_fail = compact_test_failure_excerpt(pub_failure_excerpt)
    return context_manager.build_inference_prompt(
        instruction=(
            f"REPAIR ATTEMPT {attempt} for `{target_file}` ({'; '.join(obj_texts)}).\n"
            f"Repair focus: {last_repair.get('repair_instruction', '')}\n"
            f"Failed checks: {', '.join(last_repair.get('failed_check_names', []))}; "
            f"Diagnostics: {'; '.join(last_repair.get('sanitized_diagnostics', []))}\n"
            f"{proc_hint}"
            "Output ONLY the complete, corrected Python module inside one ```python ... ``` block. "
            "Preserve all public function signatures and return dict keys, and fix every failing assertion and active user constraint."
        ),
        inputs={
            "target_file_source": target_source,
            "public_tests_and_failure": f"{pub_test_source}\n\nFAILURE:\n{compact_fail}",
        },
        budget_chars=context_manager.MAX_EXPANDED_CONTEXT_CHARS,
        user_constraints=constraint_texts,
    )
