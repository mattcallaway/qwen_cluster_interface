"""Production-Inactive Diff-Aware Check-Only Ruff Diagnostic Comparator (Increment S1 -> S2 Prep).

Status in Increment S1:
- `PRODUCTION_ACTIVE = False` (strictly inactive in live coordinator/tool execution during S1).
- Check-only execution contract (`--no-fix`, `--isolated`, `--output-format json`); autofix flags
  (`--fix`, `--unsafe-fixes`, `--fix-only`) are structurally prohibited.

Addresses all S2 diagnostic comparison requirements beyond raw `(code, line_number)` pairs:
1. Existing defects moving between lines when lines are added/removed above or around an edit.
2. Enclosing AST function/class scope resolution (`ClassA.method_b`, `outer_fn.inner_fn`, `<module>`).
3. Normalized diagnostic messages (stripping line references, temp filenames, and variable whitespace).
4. Normalized offending source expressions (ignoring trailing comments and indentation shifts).
5. `difflib.SequenceMatcher` diff-aware line mapping (`before_line -> after_line` for unchanged blocks).
6. Unsupported file types (non-Python extensions fail gracefully as `unsupported_file_type`).
7. Missing executable (`FileNotFoundError` / `shutil.which` miss -> `tool_unavailable`).
8. Tool timeouts (`subprocess.TimeoutExpired` -> bounded kill + `tool_timeout`).
9. Partial or malformed JSON results (recovers valid diagnostic arrays or reports `partial_results`).
"""
from __future__ import annotations

import ast
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

PRODUCTION_ACTIVE: bool = False

SUPPORTED_PYTHON_EXTENSIONS: Tuple[str, ...] = (".py", ".pyi")
DEFAULT_CHECK_RULES: Tuple[str, ...] = ("E9", "F63", "F7", "F82", "F821", "F841", "B")
FORBIDDEN_RUFF_FLAGS = frozenset({"--fix", "--unsafe-fixes", "--fix-only", "--add-noqa"})
FATAL_DIAGNOSTIC_PREFIXES: Tuple[str, ...] = ("E9", "F63", "F7", "F82", "F821", "invalid-syntax")


def build_check_only_ruff_command(
    *,
    executable: str = "ruff",
    stdin_filename: str = "module.py",
    select_rules: Sequence[str] = DEFAULT_CHECK_RULES,
    extra_args: Sequence[str] = (),
) -> List[str]:
    """Construct a check-only `ruff check` argv list, rejecting any autofix or workspace-mutating flags."""
    bad = sorted(set(extra_args) & FORBIDDEN_RUFF_FLAGS)
    if bad:
        raise ValueError(f"Ruff adapter is strictly check-only; forbidden mutating flags requested: {bad}")
    rules_csv = ",".join(str(r).strip() for r in select_rules if str(r).strip()) or ",".join(DEFAULT_CHECK_RULES)
    cmd = [
        executable,
        "check",
        "--no-fix",
        "--isolated",
        "--output-format",
        "json",
        "--select",
        rules_csv,
        "--stdin-filename",
        stdin_filename,
        *list(extra_args),
        "-",
    ]
    return cmd


def is_supported_python_file(target_path: str) -> bool:
    ext = Path(str(target_path or "")).suffix.lower()
    return ext in SUPPORTED_PYTHON_EXTENSIONS


def build_ast_line_scope_index(source_code: str) -> Dict[int, str]:
    """Map 1-based line numbers to their innermost enclosing qualified AST scope (`Class.method` or `<module>`)."""
    lines = source_code.splitlines()
    scope_by_line: Dict[int, str] = {i: "<module>" for i in range(1, len(lines) + 1)}
    try:
        tree = ast.parse(source_code)
    except SyntaxError:
        return scope_by_line

    def _visit(node: ast.AST, prefix: Tuple[str, ...]) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                new_prefix = (*prefix, child.name)
                qual = ".".join(new_prefix)
                start = int(getattr(child, "lineno", 1) or 1)
                end = int(getattr(child, "end_lineno", start) or start)
                for ln in range(max(1, start), min(len(lines), end) + 1):
                    scope_by_line[ln] = qual
                _visit(child, new_prefix)
            else:
                _visit(child, prefix)

    _visit(tree, ())
    return scope_by_line


def normalize_diagnostic_message(message: str) -> str:
    """Normalize line numbers and ephemeral paths out of Ruff diagnostic messages."""
    msg = str(message or "").strip()
    msg = re.sub(r"\bline\s+\d+\b", "line <N>", msg, flags=re.IGNORECASE)
    msg = re.sub(r":\d+:\d+", ":<L>:<C>", msg)
    msg = re.sub(r"\s+", " ", msg)
    return msg


def extract_normalized_source_expression(
    source_lines: Sequence[str],
    row: int,
    col: Optional[int] = None,
    end_row: Optional[int] = None,
    end_col: Optional[int] = None,
) -> str:
    """Extract a whitespace- and trailing-comment-normalized source expression around a diagnostic span."""
    if not source_lines or row < 1 or row > len(source_lines):
        return ""
    erow = end_row if (end_row is not None and row <= end_row <= len(source_lines)) else row
    if erow == row:
        line_txt = source_lines[row - 1]
        if col is not None and end_col is not None and 1 <= col <= end_col <= len(line_txt) + 1:
            span = line_txt[col - 1 : end_col - 1].strip()
            if span:
                return re.sub(r"\s+", " ", span)
        stripped = re.sub(r"\s+#.*$", "", line_txt).strip()
        return re.sub(r"\s+", " ", stripped)

    chunk = " ".join(
        re.sub(r"\s+#.*$", "", source_lines[idx - 1]).strip()
        for idx in range(row, min(erow, row + 3) + 1)
    )
    return re.sub(r"\s+", " ", chunk).strip()


def build_diff_line_mapping(before_source: str, after_source: str) -> Dict[int, int]:
    """Map 1-based line numbers from `before_source` to `after_source` across unchanged and similar lines."""
    before_lines = [ln.strip() for ln in before_source.splitlines()]
    after_lines = [ln.strip() for ln in after_source.splitlines()]
    matcher = difflib.SequenceMatcher(a=before_lines, b=after_lines, autojunk=False)
    mapping: Dict[int, int] = {}
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for offset in range(i2 - i1):
                mapping[i1 + offset + 1] = j1 + offset + 1
        elif tag == "replace":
            # Map identical or high-similarity lines inside replaced blocks
            used_j: set[int] = set()
            for bi in range(i1, i2):
                b_txt = before_lines[bi]
                if not b_txt:
                    continue
                best_j: Optional[int] = None
                best_ratio = 0.0
                for aj in range(j1, j2):
                    if aj in used_j:
                        continue
                    ratio = difflib.SequenceMatcher(a=b_txt, b=after_lines[aj]).ratio()
                    if ratio >= 0.86 and ratio > best_ratio:
                        best_ratio = ratio
                        best_j = aj
                if best_j is not None:
                    used_j.add(best_j)
                    mapping[bi + 1] = best_j + 1
    return mapping


@dataclass(frozen=True)
class NormalizedRuffDiagnostic:
    code: str
    message: str
    normalized_message: str
    row: int
    column: int
    end_row: int
    end_column: int
    enclosing_scope: str
    source_expression: str
    line_statement: str
    is_fatal: bool

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def parse_ruff_json_output(raw_stdout: str, source_code: str) -> Tuple[List[NormalizedRuffDiagnostic], bool, str]:
    """Parse Ruff `--output-format json` stdout, handling partial/truncated JSON output safely.

    Returns `(diagnostics, is_partial, parse_warning)`.
    """
    txt = (raw_stdout or "").strip()
    if not txt:
        return [], False, ""

    is_partial = False
    parse_warning = ""
    raw_items: List[Any] = []
    try:
        parsed = json.loads(txt)
        if isinstance(parsed, list):
            raw_items = parsed
        else:
            return [], True, "ruff_json_root_not_list"
    except ValueError as exc:
        # Attempt safe recovery of complete JSON objects inside a truncated JSON array `[ {...}, {...`
        is_partial = True
        parse_warning = f"truncated_or_malformed_json:{exc}"
        decoder = json.JSONDecoder()
        idx = txt.find("{")
        while 0 <= idx < len(txt):
            try:
                obj, next_idx = decoder.raw_decode(txt, idx)
                if isinstance(obj, dict) and ("code" in obj or "message" in obj):
                    raw_items.append(obj)
                idx = txt.find("{", next_idx)
            except ValueError:
                break

    source_lines = source_code.splitlines()
    scopes = build_ast_line_scope_index(source_code)
    out: List[NormalizedRuffDiagnostic] = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        code = str(item.get("code") or "invalid-syntax").strip()
        msg = str(item.get("message") or "").strip()
        loc = item.get("location") if isinstance(item.get("location"), dict) else {}
        end_loc = item.get("end_location") if isinstance(item.get("end_location"), dict) else loc
        row = max(1, int(loc.get("row") or 1))
        col = max(1, int(loc.get("column") or 1))
        erow = max(row, int(end_loc.get("row") or row))
        ecol = max(col, int(end_loc.get("column") or col))
        scope = scopes.get(row, "<module>")
        expr = extract_normalized_source_expression(source_lines, row, col, erow, ecol)
        line_stmt = extract_normalized_source_expression(source_lines, row)
        is_fatal = any(code.startswith(pfx) for pfx in FATAL_DIAGNOSTIC_PREFIXES)
        out.append(
            NormalizedRuffDiagnostic(
                code=code,
                message=msg,
                normalized_message=normalize_diagnostic_message(msg),
                row=row,
                column=col,
                end_row=erow,
                end_column=ecol,
                enclosing_scope=scope,
                source_expression=expr,
                line_statement=line_stmt,
                is_fatal=is_fatal,
            )
        )
    return out, is_partial, parse_warning


def _make_ruff_run_result(
    status: str,
    target_filename: str,
    *,
    diagnostics: Sequence[NormalizedRuffDiagnostic] = (),
    partial_results: bool = False,
    detail: str = "",
    **extra: Any,
) -> Dict[str, Any]:
    return {
        "status": status,
        "target_filename": target_filename,
        "diagnostics": [d.to_dict() for d in diagnostics],
        "partial_results": bool(partial_results),
        "detail": detail,
        **extra,
    }


def resolve_default_ruff_executable(explicit_executable: Optional[str] = None) -> str:
    """Resolve `ruff` preferring the active Python virtual environment's `Scripts/bin` directory before `PATH`."""
    if explicit_executable:
        return explicit_executable
    py_dir = Path(sys.executable).resolve().parent
    cand_names = ("ruff.exe", "ruff") if os.name == "nt" else ("ruff",)
    for name in cand_names:
        cand = py_dir / name
        if cand.is_file():
            return str(cand)
    return shutil.which("ruff") or "ruff"


def run_ruff_check_on_source(
    source_code: str,
    *,
    target_filename: str = "module.py",
    select_rules: Sequence[str] = DEFAULT_CHECK_RULES,
    timeout_seconds: float = 5.0,
    executable: Optional[str] = None,
    runner_fn: Optional[Callable[..., subprocess.CompletedProcess]] = None,
) -> Dict[str, Any]:
    """Execute check-only Ruff against `source_code` via stdin (no disk mutation)."""
    if not is_supported_python_file(target_filename):
        return _make_ruff_run_result(
            "unsupported_file_type",
            target_filename,
            detail=f"File '{target_filename}' is not a supported Python file {SUPPORTED_PYTHON_EXTENSIONS}.",
        )

    exe = resolve_default_ruff_executable(executable)
    cmd = build_check_only_ruff_command(
        executable=exe,
        stdin_filename=target_filename,
        select_rules=select_rules,
    )
    run_callable = runner_fn or subprocess.run
    try:
        proc = run_callable(
            cmd,
            input=source_code,
            text=True,
            capture_output=True,
            timeout=float(timeout_seconds),
            check=False,
        )
    except FileNotFoundError as exc:
        return _make_ruff_run_result(
            "tool_unavailable",
            target_filename,
            detail=f"Ruff executable not installed or not found on PATH: {exc}",
        )
    except subprocess.TimeoutExpired as exc:
        partial_out = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else str(exc.stdout or "")
        diags, _, warn = parse_ruff_json_output(partial_out, source_code)
        return _make_ruff_run_result(
            "tool_timeout",
            target_filename,
            diagnostics=diags,
            partial_results=bool(diags),
            detail=f"Ruff check timed out after {timeout_seconds}s.",
            timeout_seconds=float(timeout_seconds),
            parse_warning=warn,
        )

    # Exit codes: 0 = clean, 1 = lint violations found, 2 = abnormal ruff invocation/config error
    diags, is_partial, warn = parse_ruff_json_output(proc.stdout or "", source_code)
    if proc.returncode not in (0, 1) and not diags:
        return _make_ruff_run_result(
            "tool_error",
            target_filename,
            detail=f"Ruff exited with error status {proc.returncode}.",
            returncode=proc.returncode,
            stderr=(proc.stderr or "")[:600],
        )
    if is_partial:
        return _make_ruff_run_result(
            "partial_results",
            target_filename,
            diagnostics=diags,
            partial_results=True,
            detail=f"Recovered {len(diags)} diagnostic(s) from partial Ruff JSON output ({warn}).",
            returncode=proc.returncode,
            parse_warning=warn,
        )
    return _make_ruff_run_result(
        "ok",
        target_filename,
        diagnostics=diags,
        detail=f"Collected {len(diags)} check-only diagnostic(s).",
        returncode=proc.returncode,
    )


def compare_ruff_diagnostics_diff_aware(
    *,
    before_source: str,
    after_source: str,
    before_result: Dict[str, Any],
    after_result: Dict[str, Any],
) -> Dict[str, Any]:
    """Compare baseline vs candidate Ruff diagnostics accounting for shifted lines, AST scopes, and expressions."""
    for side_label, res in (("before", before_result), ("after", after_result)):
        st = str(res.get("status") or "")
        if st in ("unsupported_file_type", "tool_unavailable", "tool_timeout", "tool_error"):
            return {
                "schema": "qc.ruff_diff_comparison.v1",
                "production_active": PRODUCTION_ACTIVE,
                "status": st,
                "failing_side": side_label,
                "accepted": st in ("unsupported_file_type", "tool_unavailable"),
                "partial_results": bool(res.get("partial_results")),
                "newly_introduced": [],
                "pre_existing_preserved_or_shifted": [],
                "resolved": [],
                "detail": str(res.get("detail") or st),
            }

    line_map = build_diff_line_mapping(before_source, after_source)
    before_diags = list(before_result.get("diagnostics") or [])
    after_diags = list(after_result.get("diagnostics") or [])

    unmatched_before_idxs = set(range(len(before_diags)))
    unmatched_after_idxs = set(range(len(after_diags)))
    preserved_or_shifted: List[Dict[str, Any]] = []

    # Pass 1: Diff-mapped exact line + code + normalized message match
    for bi in sorted(list(unmatched_before_idxs)):
        bd = before_diags[bi]
        mapped_row = line_map.get(int(bd["row"]))
        if mapped_row is None:
            continue
        for ai in sorted(list(unmatched_after_idxs)):
            ad = after_diags[ai]
            if (
                ad["code"] == bd["code"]
                and int(ad["row"]) == mapped_row
                and ad["normalized_message"] == bd["normalized_message"]
            ):
                unmatched_before_idxs.remove(bi)
                unmatched_after_idxs.remove(ai)
                preserved_or_shifted.append({
                    "match_kind": "exact_line" if int(bd["row"]) == int(ad["row"]) else "diff_mapped_line_shift",
                    "before_row": bd["row"],
                    "after_row": ad["row"],
                    "diagnostic": ad,
                })
                break

    # Pass 2: Same enclosing AST scope + code + (source expression OR line statement OR normalized message)
    for bi in sorted(list(unmatched_before_idxs)):
        bd = before_diags[bi]
        for ai in sorted(list(unmatched_after_idxs)):
            ad = after_diags[ai]
            if ad["code"] != bd["code"] or ad["enclosing_scope"] != bd["enclosing_scope"]:
                continue
            same_expr = bool(ad["source_expression"]) and ad["source_expression"] == bd["source_expression"]
            same_stmt = bool(ad.get("line_statement")) and ad.get("line_statement") == bd.get("line_statement")
            same_msg = ad["normalized_message"] == bd["normalized_message"]
            if (same_expr and same_msg) or (same_stmt and same_msg) or (same_msg and not bd["source_expression"]):
                unmatched_before_idxs.remove(bi)
                unmatched_after_idxs.remove(ai)
                preserved_or_shifted.append({
                    "match_kind": "scope_and_expression_shift",
                    "before_row": bd["row"],
                    "after_row": ad["row"],
                    "diagnostic": ad,
                })
                break

    # Pass 3: Cross-scope relocation (e.g., helper extracted or moved) with identical code + message + line statement
    before_sig_counter: Counter[Tuple[str, str, str]] = Counter()
    before_by_sig: Dict[Tuple[str, str, str], List[int]] = {}
    for bi in sorted(list(unmatched_before_idxs)):
        bd = before_diags[bi]
        stmt_key = str(bd.get("line_statement") or bd.get("source_expression") or "")
        if stmt_key:
            sig = (str(bd["code"]), str(bd["normalized_message"]), stmt_key)
            before_sig_counter[sig] += 1
            before_by_sig.setdefault(sig, []).append(bi)

    for ai in sorted(list(unmatched_after_idxs)):
        ad = after_diags[ai]
        stmt_key = str(ad.get("line_statement") or ad.get("source_expression") or "")
        sig = (str(ad["code"]), str(ad["normalized_message"]), stmt_key)
        if stmt_key and before_sig_counter[sig] > 0:
            bi = before_by_sig[sig].pop(0)
            before_sig_counter[sig] -= 1
            unmatched_before_idxs.remove(bi)
            unmatched_after_idxs.remove(ai)
            preserved_or_shifted.append({
                "match_kind": "relocated_expression_match",
                "before_row": before_diags[bi]["row"],
                "after_row": ad["row"],
                "diagnostic": ad,
            })

    newly_introduced = [after_diags[ai] for ai in sorted(unmatched_after_idxs)]
    resolved = [before_diags[bi] for bi in sorted(unmatched_before_idxs)]
    has_partial = bool(before_result.get("partial_results") or after_result.get("partial_results"))
    has_after_fatal = any(bool(d.get("is_fatal")) for d in after_diags)

    accepted = (len(newly_introduced) == 0) and (not has_after_fatal) and (not has_partial)
    return {
        "schema": "qc.ruff_diff_comparison.v1",
        "production_active": PRODUCTION_ACTIVE,
        "status": "partial_results" if has_partial else "compared",
        "accepted": accepted,
        "partial_results": has_partial,
        "newly_introduced_count": len(newly_introduced),
        "preserved_or_shifted_count": len(preserved_or_shifted),
        "resolved_count": len(resolved),
        "has_fatal_syntax_or_undefined": has_after_fatal,
        "newly_introduced": newly_introduced,
        "pre_existing_preserved_or_shifted": preserved_or_shifted,
        "resolved": resolved,
    }
