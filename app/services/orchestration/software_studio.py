"""Autonomous Multi-File Software Studio & AST Mutation-Gated TDD Coordinator (Increment 22 / Phase 3).

Extends Qwen Collective's software engineering pipeline from single-file patches to full multi-file
repository changes verified inside `qwen-laptop`'s cryptographically pinned Linux systemd root-image sandbox
(`linux_systemd_root_image_sandbox`, `43b057aa6a7133de2bbed57a8caaeecd07aea9228fa7cb6bec1608286b967b61`):

1. **Multi-File Bundle & Unified Git Diff Engine**:
   - Accepts coordinated multi-file trees (`pkg/a.py`, `pkg/b.py`, `tests/test_pkg.py`, `web/*`, `docs/*`),
     unified Git diffs (`--- a/...`, `+++ b/...`, `@@ ... @@`) applied with strict context verification,
     or autonomous local-Qwen multi-file synthesis from a natural-language specification + leased workspace.
2. **AST Mutation-Gated TDD Adequacy Gate**:
   - Statically blocks zero-test and tautological assertion-free test suites (`tautological_tests_missing_assertions`).
   - Deterministically generates syntax-verified Python AST mutants (`compare_op`, `bin_op`, `bool_op`,
     `constant_boundary`, `return_value`) round-robin across every modified source module.
   - Executes `1 baseline + up to 15 AST mutants` in a single cryptographic verification grant (`run_protected`),
     isolating every baseline and mutant run inside its own ephemeral `qc-sandbox-<32hex>.service` container
     (`PrivateNetwork=yes`, `DynamicUser=yes`, `RootImage=...raw`, `MemoryMax=256M`, `KillMode=control-group`).
   - Blocks `passed_mutation_gate` and workspace apply unless `baseline_passed` is True AND
     `mutation_score >= min_mutation_score` (default `0.80`).
3. **Bounded Multi-Iteration TDD + Mutant-Kill Self-Repair Loop**:
   - Feeds failing test diagnostics OR exact surviving AST mutant sites (`file:line`, `orig -> mutated`)
     back into bounded repair iterations (`max_tdd_iterations`, default `3`).
4. **Atomic Multi-File Apply & 1-Click Multi-File Rollback**:
   - Snapshots pre-mutation bytes for all touched files before writing to an authorized workspace and
     supports atomic rollback restoring modified files and removing newly created files.
"""
from __future__ import annotations

import ast
import copy
import difflib
import hashlib
import json
import logging
import os
import re
import secrets
import socket
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from app.database import db_connection, db_transaction, get_db_connection
from app.services.orchestration import protected_repo_verifier as prv
from app.services.orchestration import work_mode as wm_work
from app.services.orchestration.common import NotFound, OrchestrationError, jdump, jload, new_id, now_iso
from vps_agent.independent_verifier import check_receipt, digest, encoded

logger = logging.getLogger("qc.orchestrator.software_studio")

MAX_STUDIO_FILES = 56  # Leaves room inside independent_verifier's 64-file cap for harness + mutant catalog
MAX_STUDIO_FILE_BYTES = 240_000
MAX_STUDIO_TOTAL_BYTES = 900_000
MAX_MUTANTS_PER_BATCH = 15  # 1 baseline + 15 mutants == 16 cases (independent_verifier max cases per grant)
DEFAULT_QWEN_LAPTOP_HOST = "100.101.187.115"
DEFAULT_QWEN_LAPTOP_USER = "emceemcee"

ALLOWED_STUDIO_EXTENSIONS = {".py", ".json", ".md", ".txt", ".html", ".css", ".js"}
FORBIDDEN_HOOK_FILENAMES = {
    "conftest.py",
    "sitecustomize.py",
    "usercustomize.py",
    "setup.py",
    "package.json",
    "package-lock.json",
}
WINDOWS_RESERVED_BASENAMES = (
    {"con", "prn", "aux", "nul", "clock$"}
    | {f"com{i}" for i in range(1, 10)}
    | {f"lpt{i}" for i in range(1, 10)}
)


class SoftwareStudioError(OrchestrationError):
    """Raised when a Software Studio bundle, diff, sandbox policy, or workspace apply fails validation."""


# ---------------------------------------------------------------------------
# 1. Path Safety, Unified Diff Parser & Multi-File Bundle Normalization
# ---------------------------------------------------------------------------

def validate_studio_rel_path(raw_path: str) -> str:
    """Validate and normalize a relative POSIX repository path for multi-file Software Studio bundles."""
    if not isinstance(raw_path, str):
        raise SoftwareStudioError("File path must be a string.")
    norm = raw_path.strip().replace("\\", "/").lstrip("/")
    if not norm or len(norm) > 160 or not re.fullmatch(r"[A-Za-z0-9_./-]+", norm):
        raise SoftwareStudioError(f"Invalid relative ASCII file path: '{raw_path}'.")
    parts = norm.split("/")
    if any(not p or p in (".", "..") or p.startswith(".") or p.endswith((".", " ")) for p in parts):
        raise SoftwareStudioError(f"Path '{raw_path}' contains forbidden traversal or dot segments.")
    if any(p.split(".")[0].lower() in WINDOWS_RESERVED_BASENAMES for p in parts):
        raise SoftwareStudioError(f"Path '{raw_path}' uses a reserved device name.")
    fname = parts[-1].lower()
    if fname in FORBIDDEN_HOOK_FILENAMES:
        raise SoftwareStudioError(f"Configuration/interpreter hook file '{parts[-1]}' is prohibited.")
    ext = Path(norm).suffix.lower()
    if ext not in ALLOWED_STUDIO_EXTENSIONS:
        raise SoftwareStudioError(
            f"Unsupported extension '{ext}' on '{norm}'. Allowed: {sorted(ALLOWED_STUDIO_EXTENSIONS)}."
        )
    return norm


def classify_studio_file_role(rel_path: str) -> str:
    parts = rel_path.split("/")
    fname = parts[-1].lower()
    if parts[0] == "tests" or fname.startswith("test_") or fname.endswith("_test.py"):
        return "test"
    if Path(rel_path).suffix.lower() in {".md", ".txt"} or parts[0] == "docs":
        return "doc"
    return "source"


def compute_unified_diff_text(rel_path: str, before_text: Optional[str], after_text: str) -> str:
    before_lines = (before_text or "").splitlines(keepends=True)
    after_lines = after_text.splitlines(keepends=True)
    from_label = "/dev/null" if before_text is None else f"a/{rel_path}"
    to_label = f"b/{rel_path}"
    return "".join(difflib.unified_diff(before_lines, after_lines, fromfile=from_label, tofile=to_label, n=3))


_HUNK_HEADER_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def parse_and_apply_unified_diff(
    base_files: Dict[str, str],
    unified_diff_text: str,
) -> Dict[str, str]:
    """Deterministically parse a multi-file unified Git diff and apply it against `base_files`.

    Verifies exact context (` `) and deletion (`-`) lines so hallucinated or drifted hunks fail loudly.
    Returns `{rel_path: updated_content}` for all touched files.
    """
    if not isinstance(unified_diff_text, str) or not unified_diff_text.strip():
        raise SoftwareStudioError("Unified diff text is empty.")

    lines = unified_diff_text.replace("\r\n", "\n").splitlines()
    idx = 0
    n = len(lines)
    patched: Dict[str, str] = {}

    while idx < n:
        line = lines[idx]
        if line.startswith("diff --git ") or line.startswith("index ") or line.startswith("new file mode"):
            idx += 1
            continue
        if not line.startswith("--- "):
            idx += 1
            continue

        from_header = line[4:].strip().split("\t")[0]
        idx += 1
        if idx >= n or not lines[idx].startswith("+++ "):
            raise SoftwareStudioError(f"Malformed unified diff: expected '+++ ' after '{line}'.")
        to_header = lines[idx][4:].strip().split("\t")[0]
        idx += 1

        if to_header == "/dev/null":
            raise SoftwareStudioError("File deletions (+++ /dev/null) are not permitted in Software Studio diffs.")

        raw_rel = to_header[2:] if to_header.startswith("b/") else to_header
        rel_path = validate_studio_rel_path(raw_rel)
        is_new_file = (from_header == "/dev/null")

        current_source = patched.get(rel_path, base_files.get(rel_path))
        if is_new_file and current_source is not None and current_source != "":
            # Allow overwriting if explicitly starting empty or absent
            pass
        if not is_new_file and current_source is None:
            raise SoftwareStudioError(f"Diff targets existing file '{rel_path}', which was not found in workspace.")

        orig_lines = [] if current_source is None else current_source.replace("\r\n", "\n").splitlines()
        out_lines: List[str] = []
        orig_cursor = 0
        hunk_count = 0

        while idx < n and lines[idx].startswith("@@ "):
            m = _HUNK_HEADER_RE.match(lines[idx])
            if not m:
                raise SoftwareStudioError(f"Malformed hunk header in '{rel_path}': '{lines[idx]}'")
            old_start = int(m.group(1))
            target_idx = max(0, old_start - 1)
            if target_idx < orig_cursor or target_idx > len(orig_lines):
                raise SoftwareStudioError(
                    f"Out-of-range hunk start line {old_start} for '{rel_path}' (file has {len(orig_lines)} lines)."
                )
            out_lines.extend(orig_lines[orig_cursor:target_idx])
            orig_cursor = target_idx
            idx += 1
            hunk_count += 1

            while idx < n:
                hline = lines[idx]
                if hline.startswith(("diff --git ", "--- ", "@@ ")):
                    break
                if hline.startswith("\\ No newline at end of file"):
                    idx += 1
                    continue
                prefix = hline[0] if hline else " "
                body = hline[1:] if hline else ""
                if prefix == " ":
                    if orig_cursor >= len(orig_lines) or orig_lines[orig_cursor] != body:
                        actual = orig_lines[orig_cursor] if orig_cursor < len(orig_lines) else "<EOF>"
                        raise SoftwareStudioError(
                            f"Context mismatch in '{rel_path}' at line {orig_cursor + 1}: expected '{body}', found '{actual}'."
                        )
                    out_lines.append(body)
                    orig_cursor += 1
                elif prefix == "-":
                    if orig_cursor >= len(orig_lines) or orig_lines[orig_cursor] != body:
                        actual = orig_lines[orig_cursor] if orig_cursor < len(orig_lines) else "<EOF>"
                        raise SoftwareStudioError(
                            f"Deletion mismatch in '{rel_path}' at line {orig_cursor + 1}: expected '{body}', found '{actual}'."
                        )
                    orig_cursor += 1
                elif prefix == "+":
                    out_lines.append(body)
                else:
                    break
                idx += 1

        if hunk_count == 0:
            raise SoftwareStudioError(f"Diff entry for '{rel_path}' contained zero hunks.")

        out_lines.extend(orig_lines[orig_cursor:])
        patched[rel_path] = "\n".join(out_lines) + ("\n" if out_lines else "")

    if not patched:
        raise SoftwareStudioError("No valid file patches were parsed from unified diff.")
    return patched


def load_workspace_base_files(workspace_root: Optional[str]) -> Dict[str, str]:
    """Read supported text files from an authorized workspace directory."""
    if not workspace_root:
        return {}
    root = wm_work.validate_and_resolve_workspace_root(workspace_root)
    files: Dict[str, str] = {}
    total_bytes = 0
    for p in sorted(root.rglob("*")):
        if prv.is_reparse_or_symlink(p):
            raise SoftwareStudioError(f"Symlink or reparse point forbidden in workspace: {p}")
        if not p.is_file():
            continue
        rel_parts = p.relative_to(root).parts
        if any(part.startswith(".") or part in ("__pycache__", "node_modules", ".venv", "venv") for part in rel_parts):
            continue
        rel_posix = p.relative_to(root).as_posix()
        if Path(rel_posix).suffix.lower() not in ALLOWED_STUDIO_EXTENSIONS:
            continue
        if p.name.lower() in FORBIDDEN_HOOK_FILENAMES:
            continue
        size = p.stat().st_size
        if size > MAX_STUDIO_FILE_BYTES:
            continue
        if len(files) >= MAX_STUDIO_FILES or (total_bytes + size) > MAX_STUDIO_TOTAL_BYTES:
            break
        validate_studio_rel_path(rel_posix)
        raw = p.read_bytes()
        if b"\x00" in raw:
            continue
        files[rel_posix] = raw.decode("utf-8", errors="replace")
        total_bytes += len(raw)
    return files


def normalize_multifile_proposal(
    *,
    base_files: Dict[str, str],
    proposed_files: Optional[Sequence[Dict[str, str]]] = None,
    unified_diff: Optional[str] = None,
) -> Dict[str, Dict[str, Any]]:
    """Merge `base_files` with either `proposed_files` or `unified_diff` into a validated multi-file tree."""
    merged: Dict[str, str] = dict(base_files)
    touched_paths: set[str] = set()

    if unified_diff and str(unified_diff).strip():
        diff_updates = parse_and_apply_unified_diff(merged, unified_diff)
        for rel_p, content in diff_updates.items():
            merged[rel_p] = content
            touched_paths.add(rel_p)

    if proposed_files:
        if not isinstance(proposed_files, (list, tuple)):
            raise SoftwareStudioError("proposed_files must be a list of {'path': ..., 'content': ...} dicts.")
        for entry in proposed_files:
            if not isinstance(entry, dict) or "path" not in entry or "content" not in entry:
                raise SoftwareStudioError("Each proposed file entry must contain 'path' and 'content'.")
            rel_p = validate_studio_rel_path(str(entry["path"]))
            content_str = str(entry["content"])
            if "\x00" in content_str:
                raise SoftwareStudioError(f"Null byte prohibited in '{rel_p}'.")
            merged[rel_p] = content_str
            touched_paths.add(rel_p)

    if not merged:
        raise SoftwareStudioError("Software Studio bundle contains zero files.")
    if len(merged) > MAX_STUDIO_FILES:
        raise SoftwareStudioError(f"Bundle exceeds {MAX_STUDIO_FILES}-file limit ({len(merged)} files).")

    # Case-collision & file/directory collision checks
    lower_seen: set[str] = set()
    for rel_p in merged:
        cf = rel_p.casefold()
        if cf in lower_seen:
            raise SoftwareStudioError(f"Case-colliding path detected: '{rel_p}'.")
        lower_seen.add(cf)
    for rel_p in merged:
        parts = rel_p.split("/")
        for i in range(1, len(parts)):
            prefix = "/".join(parts[:i]).casefold()
            if prefix in lower_seen:
                raise SoftwareStudioError(f"File/directory path collision at '{rel_p}'.")

    total_bytes = 0
    catalog: Dict[str, Dict[str, Any]] = {}
    for rel_p in sorted(merged):
        content_str = merged[rel_p]
        raw_b = content_str.encode("utf-8")
        if len(raw_b) > MAX_STUDIO_FILE_BYTES:
            raise SoftwareStudioError(f"File '{rel_p}' exceeds {MAX_STUDIO_FILE_BYTES} byte limit.")
        total_bytes += len(raw_b)
        if total_bytes > MAX_STUDIO_TOTAL_BYTES:
            raise SoftwareStudioError(f"Multi-file bundle exceeds {MAX_STUDIO_TOTAL_BYTES} total byte limit.")
        orig_text = base_files.get(rel_p)
        orig_sha = hashlib.sha256(orig_text.encode("utf-8")).hexdigest() if orig_text is not None else None
        prop_sha = hashlib.sha256(raw_b).hexdigest()
        if orig_text is None:
            op = "create"
        elif orig_sha != prop_sha or rel_p in touched_paths:
            op = "modify" if orig_sha != prop_sha else "unchanged"
        else:
            op = "unchanged"
        diff_txt = compute_unified_diff_text(rel_p, orig_text, content_str) if op in ("create", "modify") else ""
        catalog[rel_p] = {
            "rel_path": rel_p,
            "file_role": classify_studio_file_role(rel_p),
            "operation": op,
            "original_sha256": orig_sha,
            "proposed_sha256": prop_sha,
            "unified_diff": diff_txt,
            "content_text": content_str,
            "size_bytes": len(raw_b),
        }
    return catalog


# ---------------------------------------------------------------------------
# 2. Static Multi-File Syntax, Import & Test-Assertion Adequacy Analysis
# ---------------------------------------------------------------------------

def _count_assertions_in_function(fn_node: ast.AST) -> int:
    count = 0
    for sub in ast.walk(fn_node):
        if isinstance(sub, ast.Assert):
            count += 1
        elif isinstance(sub, ast.Call):
            func = sub.func
            if isinstance(func, ast.Attribute) and (
                func.attr.startswith("assert") or func.attr in ("fail",)
            ):
                count += 1
            elif isinstance(func, ast.Name) and func.id.startswith("assert"):
                count += 1
    return count


def inspect_multifile_bundle_statically(file_catalog: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """Verify Python syntax across all `.py` files, check cross-file local imports, and block tautological tests."""
    syntax_errors: List[str] = []
    available_modules: set[str] = set()
    module_exports: Dict[str, set[str]] = {}
    parsed_trees: Dict[str, ast.Module] = {}

    for rel_p, meta in file_catalog.items():
        if not rel_p.endswith(".py"):
            continue
        no_ext = rel_p[:-3]
        if no_ext.endswith("/__init__"):
            pkg_mod = no_ext[: -len("/__init__")].replace("/", ".")
            available_modules.add(pkg_mod)
            mod_key = pkg_mod
        else:
            mod_key = no_ext.replace("/", ".")
            available_modules.add(mod_key)
            # Ensure implicit namespace parent packages are recognized
            parts = mod_key.split(".")
            for i in range(1, len(parts)):
                available_modules.add(".".join(parts[:i]))

        try:
            tree = ast.parse(meta["content_text"], filename=rel_p)
            parsed_trees[rel_p] = tree
        except SyntaxError as se:
            syntax_errors.append(f"{rel_p}:{se.lineno}:{se.offset}: {se.msg}")
            continue

        exports: set[str] = set()
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                exports.add(node.name)
            elif isinstance(node, ast.Assign):
                for t in node.targets:
                    if isinstance(t, ast.Name):
                        exports.add(t.id)
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                exports.add(node.target.id)
        module_exports.setdefault(mod_key, set()).update(exports)

    if syntax_errors:
        return {
            "valid": False,
            "reason": "python_syntax_error",
            "syntax_errors": syntax_errors,
            "import_warnings": [],
            "test_files": [],
            "expected_test_count": 0,
            "assertion_count": 0,
        }

    # Check internal package imports across files
    top_level_roots = {m.split(".")[0] for m in available_modules if m}
    import_issues: List[str] = []
    for rel_p, tree in parsed_trees.items():
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                root_pkg = node.module.split(".")[0]
                if root_pkg in top_level_roots and node.module not in available_modules:
                    import_issues.append(f"{rel_p}:{node.lineno}: local module '{node.module}' not found in bundle")

    if import_issues:
        return {
            "valid": False,
            "reason": "unresolved_cross_file_import",
            "syntax_errors": [],
            "import_warnings": import_issues,
            "test_files": [],
            "expected_test_count": 0,
            "assertion_count": 0,
        }

    # Discover unittest.TestCase methods and enforce non-tautological assertion presence
    test_files: List[str] = []
    unittest_method_count = 0
    total_assertions = 0
    assertionless_methods: List[str] = []

    for rel_p, meta in sorted(file_catalog.items()):
        if meta["file_role"] != "test" or not rel_p.endswith(".py"):
            continue
        test_files.append(rel_p)
        tree = parsed_trees[rel_p]
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                for item in node.body:
                    if isinstance(item, ast.FunctionDef) and item.name.startswith("test_"):
                        unittest_method_count += 1
                        ac = _count_assertions_in_function(item)
                        total_assertions += ac
                        if ac == 0:
                            assertionless_methods.append(f"{rel_p}::{node.name}.{item.name}")

    if unittest_method_count == 0:
        return {
            "valid": False,
            "reason": "zero_unittest_methods_discovered",
            "syntax_errors": [],
            "import_warnings": [],
            "test_files": test_files,
            "expected_test_count": 0,
            "assertion_count": 0,
        }

    if total_assertions == 0 or assertionless_methods:
        return {
            "valid": False,
            "reason": "tautological_tests_missing_assertions",
            "assertionless_methods": assertionless_methods,
            "syntax_errors": [],
            "import_warnings": [],
            "test_files": test_files,
            "expected_test_count": unittest_method_count,
            "assertion_count": total_assertions,
        }

    return {
        "valid": True,
        "reason": None,
        "syntax_errors": [],
        "import_warnings": [],
        "test_files": test_files,
        "expected_test_count": unittest_method_count,
        "assertion_count": total_assertions,
    }


# ---------------------------------------------------------------------------
# 3. Deterministic Multi-File Python AST Mutant Generator
# ---------------------------------------------------------------------------

_COMPARE_MUTATION_MAP = {
    ast.Eq: ast.NotEq,
    ast.NotEq: ast.Eq,
    ast.Lt: ast.LtE,
    ast.LtE: ast.Gt,
    ast.Gt: ast.GtE,
    ast.GtE: ast.Lt,
    ast.In: ast.NotIn,
    ast.NotIn: ast.In,
}

_BINOP_MUTATION_MAP = {
    ast.Add: ast.Sub,
    ast.Sub: ast.Add,
    ast.Mult: ast.FloorDiv,
    ast.FloorDiv: ast.Mult,
    ast.Div: ast.Mult,
}

_BOOLOP_MUTATION_MAP = {
    ast.And: ast.Or,
    ast.Or: ast.And,
}


def _collect_SingleFile_mutant_candidates(rel_path: str, source_text: str) -> List[Dict[str, Any]]:
    """Generate syntax-validated single-site AST mutants for one Python source module."""
    tree = ast.parse(source_text, filename=rel_path)
    baseline_unparsed = ast.unparse(tree)

    # Index mutable AST nodes inside functions/methods (skipping module-level `if __name__ == '__main__'` & annotations)
    sites: List[Tuple[str, int, str]] = []  # (category, node_ordinal, description)
    ordinal = 0
    for top in tree.body:
        if isinstance(top, ast.If):
            try:
                if "__name__" in ast.unparse(top.test):
                    continue
            except Exception:
                pass
        for node in ast.walk(top):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                # Walk statements inside function bodies only so signatures/defaults/annotations stay intact
                for stmt in node.body:
                    # Skip leading docstring Expr
                    if (
                        stmt is node.body[0]
                        and isinstance(stmt, ast.Expr)
                        and isinstance(getattr(stmt, "value", None), ast.Constant)
                        and isinstance(stmt.value.value, str)
                    ):
                        continue
                    for sub in ast.walk(stmt):
                        if isinstance(sub, ast.Compare) and len(sub.ops) == 1 and type(sub.ops[0]) in _COMPARE_MUTATION_MAP:
                            sites.append(("compare_op", ordinal, getattr(sub, "lineno", 0)))
                        elif isinstance(sub, ast.BinOp) and type(sub.op) in _BINOP_MUTATION_MAP:
                            sites.append(("bin_op", ordinal, getattr(sub, "lineno", 0)))
                        elif isinstance(sub, ast.BoolOp) and type(sub.op) in _BOOLOP_MUTATION_MAP:
                            sites.append(("bool_op", ordinal, getattr(sub, "lineno", 0)))
                        elif isinstance(sub, ast.Return) and sub.value is not None:
                            if not (isinstance(sub.value, ast.Constant) and sub.value.value is None):
                                sites.append(("return_value", ordinal, getattr(sub, "lineno", 0)))
                        elif isinstance(sub, ast.Constant) and isinstance(sub.value, bool):
                            sites.append(("constant_boundary", ordinal, getattr(sub, "lineno", 0)))
                        ordinal += 1

    mutants: List[Dict[str, Any]] = []
    seen_sources: set[str] = {baseline_unparsed}

    for category, target_ord, lineno in sites:
        cloned = copy.deepcopy(tree)
        cur_ord = 0
        orig_snip = ""
        mut_snip = ""
        applied = False

        for top in cloned.body:
            if isinstance(top, ast.If):
                try:
                    if "__name__" in ast.unparse(top.test):
                        continue
                except Exception:
                    pass
            for node in ast.walk(top):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    for stmt in node.body:
                        if (
                            stmt is node.body[0]
                            and isinstance(stmt, ast.Expr)
                            and isinstance(getattr(stmt, "value", None), ast.Constant)
                            and isinstance(stmt.value.value, str)
                        ):
                            continue
                        for sub in ast.walk(stmt):
                            if cur_ord == target_ord and not applied:
                                orig_snip = ast.unparse(sub)[:140]
                                if category == "compare_op" and isinstance(sub, ast.Compare) and len(sub.ops) == 1:
                                    sub.ops[0] = _COMPARE_MUTATION_MAP[type(sub.ops[0])]()
                                    applied = True
                                elif category == "bin_op" and isinstance(sub, ast.BinOp):
                                    sub.op = _BINOP_MUTATION_MAP[type(sub.op)]()
                                    applied = True
                                elif category == "bool_op" and isinstance(sub, ast.BoolOp):
                                    sub.op = _BOOLOP_MUTATION_MAP[type(sub.op)]()
                                    applied = True
                                elif category == "return_value" and isinstance(sub, ast.Return):
                                    if isinstance(sub.value, ast.Constant) and isinstance(sub.value.value, bool):
                                        sub.value = ast.Constant(value=not sub.value.value)
                                    else:
                                        sub.value = ast.Constant(value=None)
                                    applied = True
                                elif category == "constant_boundary" and isinstance(sub, ast.Constant) and isinstance(sub.value, bool):
                                    sub.value = not sub.value
                                    applied = True
                                if applied:
                                    mut_snip = ast.unparse(sub)[:140]
                            cur_ord += 1

        if not applied:
            continue
        ast.fix_missing_locations(cloned)
        mut_code = ast.unparse(cloned) + "\n"
        if mut_code in seen_sources:
            continue
        try:
            ast.parse(mut_code, filename=rel_path)
        except SyntaxError:
            continue
        seen_sources.add(mut_code)
        mutants.append({
            "rel_path": rel_path,
            "lineno": int(lineno or 0),
            "operator_category": category,
            "original_snippet": orig_snip,
            "mutated_snippet": mut_snip,
            "mutated_content": mut_code,
        })
        if len(mutants) >= MAX_MUTANTS_PER_BATCH:
            break

    return mutants


def generate_ast_mutants(
    file_catalog: Dict[str, Dict[str, Any]],
    *,
    max_mutants: int = MAX_MUTANTS_PER_BATCH,
) -> List[Dict[str, Any]]:
    """Generate balanced AST mutants round-robin across modified/created Python source files."""
    limit = max(1, min(MAX_MUTANTS_PER_BATCH, int(max_mutants)))
    candidate_files = [
        rel_p
        for rel_p, meta in sorted(file_catalog.items())
        if meta["file_role"] == "source"
        and rel_p.endswith(".py")
        and meta["operation"] in ("create", "modify")
    ]
    if not candidate_files:
        candidate_files = [
            rel_p
            for rel_p, meta in sorted(file_catalog.items())
            if meta["file_role"] == "source" and rel_p.endswith(".py")
        ]

    per_file_queues: List[List[Dict[str, Any]]] = []
    for rel_p in candidate_files:
        txt = file_catalog[rel_p]["content_text"]
        if not txt.strip():
            continue
        file_muts = _collect_SingleFile_mutant_candidates(rel_p, txt)
        if file_muts:
            per_file_queues.append(file_muts)

    # Round-robin selection across modules so multi-file commits test adequacy in EVERY module!
    selected: List[Dict[str, Any]] = []
    cursor = 0
    while len(selected) < limit and any(per_file_queues):
        q = per_file_queues[cursor % len(per_file_queues)]
        if q:
            m = q.pop(0)
            m_copy = dict(m)
            m_copy["mutant_key"] = f"mut_{len(selected) + 1:02d}"
            selected.append(m_copy)
        cursor += 1
        if cursor > limit * max(1, len(per_file_queues)) * 4:
            break

    # Enforce 220 KB byte budget on `src/qc_mutants.json` so `independent_verifier` 250 KB file cap is never exceeded
    while len(selected) > 1:
        catalog_bytes = json.dumps(
            {m["mutant_key"]: {"rel_path": m["rel_path"], "mutated_content": m["mutated_content"]} for m in selected},
            separators=(",", ":"),
        ).encode("utf-8")
        if len(catalog_bytes) <= 220_000:
            break
        selected.pop()

    return selected


# ---------------------------------------------------------------------------
# 4. Confined Sandbox Harness & `qwen-laptop` Root-Image Execution
# ---------------------------------------------------------------------------

STUDIO_SANDBOX_ENTRYPOINT = """import importlib.util, io, json, os, shutil, sys, unittest

_orig_open = open
_orig_exit = sys.exit
_orig_int = int
_orig_len = len
_orig_str = str

_src_base = "/src/src" if os.path.exists("/src/src") else "src"
_repo_src = os.path.join(_src_base, "repo")
_mutants_file = os.path.join(_src_base, "qc_mutants.json")
_input_path = "/run/qc-input.json" if os.path.exists("/run/qc-input.json") else "_qc_input.json"

with _orig_open(_input_path, "r", encoding="utf-8") as _f:
    _req = json.load(_f)

_mode = _orig_str(_req.get("mode") or "baseline")
_token = _orig_str(_req["execution_token"])

if _mode == "probe":
    sys.stdout.write(json.dumps({"execution_token": _token, "mode": "probe", "probe_ok": True}, sort_keys=True, separators=(",", ":")) + "\\n")
    sys.stdout.flush()
    _orig_exit(0)

_work_base = "/work" if (os.path.isdir("/work") and os.access("/work", os.W_OK)) else os.getcwd()
_work_repo = os.path.join(_work_base, "qc_active_repo")
if os.path.exists(_work_repo):
    shutil.rmtree(_work_repo)
shutil.copytree(_repo_src, _work_repo)

if _mode == "mutant":
    _mut_id = _orig_str(_req["mutant_id"])
    with _orig_open(_mutants_file, "r", encoding="utf-8") as _mf:
        _mut_cat = json.load(_mf)
    _entry = _mut_cat[_mut_id]
    _target_p = os.path.join(_work_repo, _entry["rel_path"].lstrip("/"))
    try:
        os.chmod(_target_p, 0o644)
    except OSError:
        pass
    with _orig_open(_target_p, "w", encoding="utf-8") as _wf:
        _wf.write(_entry["mutated_content"])

sys.path.insert(0, _work_repo)
os.chdir(_work_repo)

_test_paths = _req.get("test_files") or []
_loader = unittest.TestLoader()
_suite = unittest.TestSuite()
for _idx, _rel_t in enumerate(_test_paths):
    _abs_t = os.path.join(_work_repo, _orig_str(_rel_t).lstrip("/"))
    _mod_name = f"_qc_studio_test_{_idx}"
    _spec = importlib.util.spec_from_file_location(_mod_name, _abs_t)
    _mod = importlib.util.module_from_spec(_spec)
    sys.modules[_mod_name] = _mod
    _spec.loader.exec_module(_mod)
    _suite.addTests(_loader.loadTestsFromModule(_mod))

_stream = io.StringIO()
_runner = unittest.TextTestRunner(stream=_stream, verbosity=1)
_res = _runner.run(_suite)
_ran = _orig_int(_res.testsRun)
_failures = _orig_int(_orig_len(_res.failures))
_errors = _orig_int(_orig_len(_res.errors))
_skipped = _orig_int(_orig_len(getattr(_res, "skipped", [])))
_passed = bool(_ran > 0 and _failures == 0 and _errors == 0 and _skipped == 0)

if _mode == "baseline":
    _out = {
        "execution_token": _token,
        "mode": "baseline",
        "suite_passed": _passed,
        "tests_run": _ran,
        "failures": _failures,
        "errors": _errors,
        "skipped": _skipped,
    }
else:
    _out = {
        "execution_token": _token,
        "mode": "mutant",
        "mutant_id": _orig_str(_req["mutant_id"]),
        "killed": bool(not _passed),
    }

sys.stdout.write(json.dumps(_out, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\\n")
sys.stdout.flush()
_orig_exit(0)
"""


def validate_allowed_sandbox_host(host: str) -> str:
    """Validate that `host` is an authorized, registered Software Studio Linux sandbox target."""
    from app.services.network_security import normalize_ip, resolve_hostname_ips, validate_probe_target

    clean_host = str(host or DEFAULT_QWEN_LAPTOP_HOST).strip().strip("[]")
    if not clean_host or any(c in clean_host for c in ("@", "/", "\\", " ", "\x00", "%", "$")):
        raise SoftwareStudioError("Invalid sandbox_host format.")

    is_safe, reason = validate_probe_target(clean_host, 22)
    if not is_safe:
        raise SoftwareStudioError(f"Sandbox host '{clean_host}' rejected by SSRF policy: {reason}")

    ok_res, ips = resolve_hostname_ips(clean_host, 22)
    if not ok_res or not isinstance(ips, list):
        raise SoftwareStudioError(f"Sandbox host '{clean_host}' could not be resolved.")
    for ip_obj in ips:
        if normalize_ip(ip_obj).is_loopback:
            raise SoftwareStudioError(f"Sandbox host '{clean_host}' cannot target controller loopback.")

    allowed_hosts = {DEFAULT_QWEN_LAPTOP_HOST.lower()}
    env_extra = os.getenv("QC_STUDIO_ALLOWED_SANDBOX_HOSTS", "")
    for part in re.split(r"[,;]", env_extra):
        if part.strip():
            allowed_hosts.add(part.strip().lower().strip("[]"))

    conn = get_db_connection()
    try:
        for row in conn.execute(
            "SELECT ip_address, tailscale_ip, hostname FROM infrastructure_nodes WHERE is_enabled = 1"
        ).fetchall():
            for col in ("ip_address", "tailscale_ip", "hostname"):
                val = str(row[col] or "").strip().lower().strip("[]")
                if val:
                    allowed_hosts.add(val)
        for row in conn.execute(
            "SELECT ip_address, hostname FROM machines WHERE is_enabled = 1"
        ).fetchall():
            for col in ("ip_address", "hostname"):
                val = str(row[col] or "").strip().lower().strip("[]")
                if val:
                    allowed_hosts.add(val)
    except Exception:
        pass
    finally:
        conn.close()

    if clean_host.lower() not in allowed_hosts and not any(str(normalize_ip(ip)).lower() in allowed_hosts for ip in ips):
        raise SoftwareStudioError(
            f"Sandbox host '{clean_host}' is not registered as an enabled collective sandbox node."
        )
    return clean_host


def resolve_sandbox_ssh_key_path() -> Optional[Path]:
    """Resolve the operator's SSH Ed25519 key across interactive sessions and Windows `LocalSystem` service runs."""
    from app.config import settings

    candidates: List[Path] = []
    explicit = os.getenv("QC_SANDBOX_SSH_KEY_PATH", "").strip()
    if explicit and "%" not in explicit and "$" not in explicit:
        candidates.append(Path(os.path.expanduser(explicit)))
    candidates.append(Path.home() / ".ssh" / "id_ed25519")
    try:
        data_p = Path(settings.data_dir).resolve()
        # When running as Windows LocalSystem service, settings.data_dir is <user_home>/.qwen-collective/data
        for anc in data_p.parents:
            if anc.name.lower() == ".qwen-collective" and anc.parent != anc:
                candidates.append(anc.parent / ".ssh" / "id_ed25519")
                break
    except Exception:
        pass
    for c in candidates:
        try:
            if c.is_file():
                return c
        except OSError:
            continue
    return None


def get_qwen_laptop_sandbox_passive_status(
    host: str = DEFAULT_QWEN_LAPTOP_HOST,
) -> Dict[str, Any]:
    """Return side-effect-free sandbox status without opening outbound TCP/SSH connections (safe for HTTP GET)."""
    try:
        clean_host = validate_allowed_sandbox_host(host)
    except SoftwareStudioError as exc:
        return {"ready": False, "host": host, "passive": True, "reason": f"host_rejected:{exc}"}
    key_path = resolve_sandbox_ssh_key_path()
    if key_path is None:
        return {"ready": False, "host": clean_host, "passive": True, "reason": "ssh_key_missing"}
    node_online = False
    cached_status = "unprobed"
    try:
        with db_connection() as conn:
            row = conn.execute(
                """SELECT health_status FROM infrastructure_nodes
                   WHERE ip_address = ? OR id = 'qwen-laptop' OR hostname = 'qwen-laptop'
                   ORDER BY updated_at DESC LIMIT 1""",
                (clean_host,),
            ).fetchone()
            if row and row["health_status"]:
                cached_status = str(row["health_status"])
                node_online = cached_status == "online"
            else:
                mrow = conn.execute(
                    """SELECT connection_status FROM machines
                       WHERE ip_address = ? OR id = 'qwen-laptop'
                       ORDER BY updated_at DESC LIMIT 1""",
                    (clean_host,),
                ).fetchone()
                if mrow and mrow["connection_status"]:
                    cached_status = str(mrow["connection_status"])
                    node_online = cached_status == "online"
    except Exception:
        node_online = False
    if node_online:
        return {
            "ready": True,
            "host": clean_host,
            "passive": True,
            "backend_kind": "linux_systemd_root_image_sandbox",
            "pinned_image_sha256": prv.PINNED_LINUX_ROOT_IMAGE_SHA256,
        }
    return {
        "ready": False,
        "host": clean_host,
        "passive": True,
        "reason": f"cached_status:{cached_status}",
    }


def probe_qwen_laptop_sandbox_ready(
    host: str = DEFAULT_QWEN_LAPTOP_HOST,
    port: int = 22,
    timeout_seconds: float = 2.5,
) -> Dict[str, Any]:
    """Check whether `qwen-laptop`'s SSH sandbox endpoint and key are reachable without hanging."""
    try:
        clean_host = validate_allowed_sandbox_host(host)
    except SoftwareStudioError as exc:
        return {"ready": False, "host": host, "reason": f"host_rejected:{exc}"}
    key_path = resolve_sandbox_ssh_key_path()
    if key_path is None:
        return {"ready": False, "host": clean_host, "reason": "ssh_key_missing"}
    try:
        with socket.create_connection((clean_host, int(port)), timeout=timeout_seconds):
            return {
                "ready": True,
                "host": clean_host,
                "backend_kind": "linux_systemd_root_image_sandbox",
                "pinned_image_sha256": prv.PINNED_LINUX_ROOT_IMAGE_SHA256,
            }
    except OSError as exc:
        return {"ready": False, "host": clean_host, "reason": f"tcp_unreachable:{exc}"}


def execute_multifile_mutation_tdd_grant(
    *,
    studio_run_id: str,
    file_catalog: Dict[str, Dict[str, Any]],
    mutants: List[Dict[str, Any]],
    expected_test_count: int,
    test_files: List[str],
    sandbox_host: str = DEFAULT_QWEN_LAPTOP_HOST,
    sandbox_user: str = DEFAULT_QWEN_LAPTOP_USER,
    sandbox_transport: Optional[Callable[[Dict[str, Any], bytes], Dict[str, Any]]] = None,
    allow_uncontained_test_double: bool = False,
    per_case_seconds: int = 10,
) -> Dict[str, Any]:
    """Package a multi-file repo + AST mutant catalog into a single `qc.protected_verifier_grant.v1` and verify."""
    # Resolve transport without EVER falling back to uncontained host execution
    if sandbox_transport is not None:
        caps = getattr(sandbox_transport, "_qc_backend_capabilities", {}) or {}
        is_real_linux = bool(
            caps.get("backend_kind") == "linux_systemd_root_image_sandbox"
            and caps.get("filesystem_and_network_containment") is True
            and not caps.get("is_uncontained_test_double", True)
            and caps.get("image_sha256") == prv.PINNED_LINUX_ROOT_IMAGE_SHA256
        )
        if not is_real_linux and not allow_uncontained_test_double:
            raise SoftwareStudioError(
                "Refusing uncontained sandbox transport unless allow_uncontained_test_double=True is explicitly set."
            )
        transport = sandbox_transport
        backend_label = "qwen_laptop_root_image" if is_real_linux else "injected_test_double"
    else:
        probe = probe_qwen_laptop_sandbox_ready(host=sandbox_host)
        if not probe["ready"]:
            return {
                "executed": False,
                "status": "held_sandbox_unavailable",
                "sandbox_backend": "held",
                "filesystem_and_network_containment": False,
                "reason": f"qwen-laptop sandbox ({sandbox_host}) unavailable: {probe.get('reason')}. Uncontained host execution is prohibited.",
            }
        resolved_key = resolve_sandbox_ssh_key_path()
        transport = prv.make_laptop_ssh_verifier_transport(
            host=sandbox_host,
            user=sandbox_user,
            key_filename=str(resolved_key) if resolved_key else None,
        )
        is_real_linux = True
        backend_label = "qwen_laptop_root_image"

    mutant_payload_map = {
        m["mutant_key"]: {
            "rel_path": m["rel_path"],
            "mutated_content": m["mutated_content"],
        }
        for m in mutants
    }
    bundle_files: List[Dict[str, str]] = [
        {"path": "src/main.py", "content": STUDIO_SANDBOX_ENTRYPOINT},
        {"path": "src/qc_mutants.json", "content": json.dumps(mutant_payload_map, sort_keys=True, separators=(",", ":"))},
    ]
    for rel_p, meta in sorted(file_catalog.items()):
        bundle_files.append({
            "path": f"src/repo/{rel_p}",
            "content": meta["content_text"],
        })
    source_bundle = {
        "schema": "qc.code_bundle.v1",
        "files": sorted(bundle_files, key=lambda x: x["path"]),
    }
    source_json = encoded(source_bundle).decode("utf-8")
    source_sha = digest(source_json.encode("utf-8"))

    # Build cases: Case 0 = clean multi-file baseline TDD; Cases 1..K = AST mutants (or 1 probe case if 0 mutants)
    cases: List[Dict[str, Any]] = []
    req_ids: List[str] = ["req_baseline_multifile_tdd"]
    base_token = secrets.token_hex(16)
    cases.append({
        "id": "case_00_baseline",
        "requirement_id": "req_baseline_multifile_tdd",
        "input": {
            "mode": "baseline",
            "execution_token": base_token,
            "test_files": test_files,
        },
        "expected": {
            "execution_token": base_token,
            "mode": "baseline",
            "suite_passed": True,
            "tests_run": int(expected_test_count),
            "failures": 0,
            "errors": 0,
            "skipped": 0,
        },
    })

    if mutants:
        req_ids.append("req_ast_mutation_adequacy")
        for m in mutants:
            mtok = secrets.token_hex(16)
            mkey = m["mutant_key"]
            cases.append({
                "id": f"case_{mkey}",
                "requirement_id": "req_ast_mutation_adequacy",
                "input": {
                    "mode": "mutant",
                    "mutant_id": mkey,
                    "execution_token": mtok,
                    "test_files": test_files,
                },
                "expected": {
                    "execution_token": mtok,
                    "mode": "mutant",
                    "mutant_id": mkey,
                    "killed": True,
                },
            })
    else:
        req_ids.append("req_sandbox_token_probe")
        ptok = secrets.token_hex(16)
        cases.append({
            "id": "case_01_probe",
            "requirement_id": "req_sandbox_token_probe",
            "input": {"mode": "probe", "execution_token": ptok},
            "expected": {"execution_token": ptok, "mode": "probe", "probe_ok": True},
        })

    suite_content = json.dumps({"schema": "qc.json_io_cases.v1", "cases": cases}, sort_keys=True, separators=(",", ":"))
    tests_doc = {
        "schema": "qc.independent_tests.v1",
        "requirement_ids": req_ids,
        "files": [{"path": "tests/cases.json", "content": suite_content}],
    }
    tests_json = encoded(tests_doc).decode("utf-8")
    tests_sha = digest(tests_json.encode("utf-8"))

    now_utc = datetime.now(timezone.utc)
    nonce = secrets.token_hex(16)
    key = secrets.token_bytes(32)
    binding = {
        "review_id": digest(f"studio-review:{studio_run_id}:{source_sha}".encode("utf-8")),
        "project_id": studio_run_id,
        "run_id": f"run_{studio_run_id}",
        "native_execution_id": f"exec_{nonce[:12]}",
        "native_lease_id": f"lease_{nonce[:12]}",
        "native_idempotency_key": f"idem_{nonce[:12]}",
        "proposal": {"artifact_id": f"art_src_{source_sha[:12]}", "version": 1, "sha256": source_sha},
        "approved_tests": {"artifact_id": f"art_tst_{tests_sha[:12]}", "version": 1, "sha256": tests_sha},
        "plan_revision_id": "studio_rev_1",
        "plan_sha256": digest(f"studio-plan:{studio_run_id}".encode("utf-8")),
        "contract_sha256": digest(f"studio-contract:{source_sha}:{tests_sha}".encode("utf-8")),
        "image_sha256": prv.PINNED_LINUX_ROOT_IMAGE_SHA256,
        "requirement_ids": req_ids,
    }
    grant = {
        "schema": "qc.protected_verifier_grant.v1",
        "nonce": nonce,
        "expires_at": (now_utc + timedelta(seconds=180)).isoformat(),
        "binding": binding,
        "source_json": source_json,
        "tests_json": tests_json,
        "seconds": max(2, min(15, int(per_case_seconds))),
    }

    try:
        receipt = transport(grant, key)
    finally:
        close_fn = getattr(transport, "close", None)
        if not sandbox_transport and callable(close_fn):
            try:
                close_fn()
            except Exception:
                pass
    evaluated = check_receipt(grant, receipt, key)
    observations = receipt["body"]["observations"]
    obs_by_case = {o["case_id"]: o for o in observations}
    eval_by_case = {e["case_id"]: e for e in evaluated}

    containment = prv.verify_receipt_containment_evidence(
        grant,
        receipt,
        {
            "backend_kind": "linux_systemd_root_image_sandbox" if is_real_linux else "local_blackbox_process_isolated_oracle",
            "filesystem_and_network_containment": is_real_linux,
            "is_uncontained_test_double": not is_real_linux,
        },
    )

    base_obs = obs_by_case["case_00_baseline"]
    base_passed = bool(eval_by_case["case_00_baseline"]["passed"] and containment["cleanup_confirmed"])
    base_parsed: Dict[str, Any] = {}
    try:
        base_parsed = json.loads(base_obs.get("stdout") or "{}")
    except Exception:
        base_parsed = {}

    tests_run = int(base_parsed.get("tests_run") or 0)
    failures = int(base_parsed.get("failures") or 0)
    errors = int(base_parsed.get("errors") or 0)

    mutant_outcomes: List[Dict[str, Any]] = []
    killed_count = 0
    survived_count = 0
    for m in mutants:
        cid = f"case_{m['mutant_key']}"
        m_obs = obs_by_case.get(cid, {})
        # A mutant only counts as legitimately killed if the baseline clean suite PASSED!
        m_killed = bool(base_passed and eval_by_case.get(cid, {}).get("passed") is True)
        if m_killed:
            killed_count += 1
            m_status = "killed"
        elif base_passed:
            survived_count += 1
            m_status = "survived"
        else:
            m_status = "not_run"
        mutant_outcomes.append({
            "mutant_key": m["mutant_key"],
            "rel_path": m["rel_path"],
            "lineno": m["lineno"],
            "operator_category": m["operator_category"],
            "original_snippet": m["original_snippet"],
            "mutated_snippet": m["mutated_snippet"],
            "status": m_status,
            "sandbox_unit": str(m_obs.get("unit") or ""),
        })

    mut_total = len(mutants)
    mut_score = round((killed_count / mut_total), 4) if (base_passed and mut_total > 0) else (1.0 if base_passed else 0.0)
    receipt_sha = digest(encoded(receipt))

    return {
        "executed": True,
        "sandbox_backend": backend_label,
        "filesystem_and_network_containment": containment["filesystem_and_network_containment"],
        "cleanup_confirmed": containment["cleanup_confirmed"],
        "pinned_image_sha256": containment["image_sha256"],
        "units_observed": containment["units_observed"],
        "bundle_sha256": source_sha,
        "receipt_sha256": receipt_sha,
        "grant_nonce": nonce,
        "baseline_passed": base_passed,
        "baseline_tests_run": tests_run,
        "baseline_failures": failures,
        "baseline_errors": errors,
        "baseline_reason": base_obs.get("reason"),
        "baseline_stdout": str(base_obs.get("stdout") or "")[:1000],
        "mutants_total": mut_total,
        "mutants_killed": killed_count,
        "mutants_survived": survived_count,
        "mutation_score": mut_score,
        "mutant_outcomes": mutant_outcomes,
        "receipt_summary": {
            "schema": receipt["body"]["schema"],
            "nonce": nonce,
            "grant_sha256": receipt["body"]["grant_sha256"],
            "signature_prefix": receipt["signature"][:24],
            "case_count": len(observations),
            "cleanup_confirmed": containment["cleanup_confirmed"],
        },
    }


# ---------------------------------------------------------------------------
# 5. Studio Run Lifecycle, Autonomous TDD + Mutant-Kill Loop, Apply & Rollback
# ---------------------------------------------------------------------------

def _extract_json_bundle_from_llm(raw_text: str) -> List[Dict[str, str]]:
    """Extract `{"files": [{"path": "...", "content": "..."}]}` from a local LLM response."""
    txt = str(raw_text or "").strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", txt, flags=re.DOTALL)
    candidates = [fence.group(1)] if fence else []
    first_brace = txt.find("{")
    last_brace = txt.rfind("}")
    if 0 <= first_brace < last_brace:
        candidates.append(txt[first_brace : last_brace + 1])

    for cand in candidates:
        try:
            doc = json.loads(cand)
            if isinstance(doc, dict) and isinstance(doc.get("files"), list) and doc["files"]:
                return [
                    {"path": str(f["path"]), "content": str(f["content"])}
                    for f in doc["files"]
                    if isinstance(f, dict) and "path" in f and "content" in f
                ]
        except Exception:
            continue
    raise SoftwareStudioError("Model response did not contain a valid JSON `{'files': [{'path': ..., 'content': ...}]}` bundle.")


def _default_llm_multifile_proposer(prompt: str) -> List[Dict[str, str]]:
    from app.services.inference import send_chat_completion_sync
    from qc_gpu_worker.schema_constraints import STUDIO_MULTIFILE_JSON_SCHEMA

    resp = send_chat_completion_sync(
        [
            {
                "role": "system",
                "content": (
                    "You are Qwen Collective's Multi-File Software Studio Engineer. "
                    "Respond ONLY with strict JSON matching: "
                    '{"files": [{"path": "pkg/module.py", "content": "..."}, {"path": "tests/test_module.py", "content": "..."}]}. '
                    "All tests MUST use Python standard library `unittest.TestCase` with thorough assertions covering edge cases "
                    "and boundary comparisons (`<`, `<=`, `==`, arithmetic, and return values) so AST mutation tests are killed."
                ),
            },
            {"role": "user", "content": prompt},
        ],
        temperature=0.1,
        max_tokens=2400,
        json_schema=STUDIO_MULTIFILE_JSON_SCHEMA,
    )
    if not resp.get("success") or not resp.get("content"):
        raise SoftwareStudioError(f"Local model inference failed during Software Studio synthesis: {resp.get('error')}")
    return _extract_json_bundle_from_llm(str(resp["content"]))


def create_studio_run(
    *,
    title: str,
    specification: str = "",
    workspace_root: Optional[str] = None,
    proposed_files: Optional[Sequence[Dict[str, str]]] = None,
    unified_diff: Optional[str] = None,
    project_id: Optional[str] = None,
    work_session_id: Optional[str] = None,
    sandbox_host: str = DEFAULT_QWEN_LAPTOP_HOST,
    min_mutation_score: float = 0.80,
    max_tdd_iterations: int = 3,
    actor: str = "admin",
    model_propose_fn: Optional[Callable[[str], List[Dict[str, str]]]] = None,
) -> Dict[str, Any]:
    """Create a Multi-File Software Studio run and record its initial Iteration 1 file bundle."""
    clean_title = str(title or "").strip()[:180]
    if not clean_title:
        raise SoftwareStudioError("Software Studio run title is required.")
    validated_host = validate_allowed_sandbox_host(sandbox_host)
    resolved_ws = str(wm_work.validate_and_resolve_workspace_root(workspace_root)) if workspace_root else None
    bounded_min_score = max(0.0, min(1.0, float(min_mutation_score)))
    bounded_iters = max(1, min(5, int(max_tdd_iterations)))

    base_files = load_workspace_base_files(resolved_ws)
    if not proposed_files and not (unified_diff and str(unified_diff).strip()):
        if not str(specification or "").strip():
            raise SoftwareStudioError("Provide proposed_files, unified_diff, or a non-empty specification.")
        proposer = model_propose_fn or _default_llm_multifile_proposer
        ws_context = "\n\n".join(
            f"### Existing File: `{p}`\n```python\n{c[:4000]}\n```"
            for p, c in sorted(base_files.items())[:12]
        )
        prompt = (
            f"Specification:\n{specification}\n\n"
            + (f"Existing Workspace Files:\n{ws_context}\n\n" if ws_context else "")
            + "Return the complete multi-file JSON bundle (`files`) implementing the specification and its `tests/test_*.py` `unittest.TestCase` suite."
        )
        proposed_files = proposer(prompt)

    catalog = normalize_multifile_proposal(
        base_files=base_files,
        proposed_files=proposed_files,
        unified_diff=unified_diff,
    )

    run_id = new_id("ssr")
    now = now_iso()
    with db_transaction() as c:
        c.execute(
            """INSERT INTO software_studio_runs (
                id, project_id, work_session_id, title, specification, workspace_root,
                sandbox_backend, sandbox_host, pinned_image_sha256, min_mutation_score,
                max_tdd_iterations, current_iteration, status, created_by, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, 'qwen_laptop_root_image', ?, ?, ?, ?, 1, 'draft', ?, ?, ?)""",
            (
                run_id,
                project_id,
                work_session_id,
                clean_title,
                str(specification or "").strip()[:8000],
                resolved_ws,
                validated_host,
                prv.PINNED_LINUX_ROOT_IMAGE_SHA256,
                bounded_min_score,
                bounded_iters,
                actor,
                now,
                now,
            ),
        )
        _persist_iteration_files(c, run_id, 1, catalog, now)

    return get_studio_run(run_id)


def _persist_iteration_files(conn, run_id: str, iteration: int, catalog: Dict[str, Dict[str, Any]], ts: str) -> None:
    conn.execute(
        "DELETE FROM software_studio_files WHERE studio_run_id = ? AND iteration = ?",
        (run_id, int(iteration)),
    )
    for rel_p, meta in sorted(catalog.items()):
        conn.execute(
            """INSERT INTO software_studio_files (
                id, studio_run_id, iteration, rel_path, file_role, operation,
                original_sha256, proposed_sha256, unified_diff, content_text, size_bytes, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                new_id("ssf"),
                run_id,
                int(iteration),
                rel_p,
                meta["file_role"],
                meta["operation"],
                meta["original_sha256"],
                meta["proposed_sha256"],
                meta["unified_diff"],
                meta["content_text"],
                meta["size_bytes"],
                ts,
            ),
        )


def _load_iteration_catalog(run_id: str, iteration: int) -> Dict[str, Dict[str, Any]]:
    c = get_db_connection()
    try:
        rows = c.execute(
            "SELECT * FROM software_studio_files WHERE studio_run_id = ? AND iteration = ? ORDER BY rel_path ASC",
            (run_id, int(iteration)),
        ).fetchall()
        return {r["rel_path"]: dict(r) for r in rows}
    finally:
        c.close()


def verify_studio_run(
    run_id: str,
    *,
    auto_repair: bool = False,
    model_propose_fn: Optional[Callable[[str], List[Dict[str, str]]]] = None,
    sandbox_transport: Optional[Callable[[Dict[str, Any], bytes], Dict[str, Any]]] = None,
    allow_uncontained_test_double: bool = False,
    max_mutants: int = MAX_MUTANTS_PER_BATCH,
) -> Dict[str, Any]:
    """Run static checks, baseline multi-file `unittest`, and AST Mutation Gate inside `qwen-laptop`'s sandbox.

    When `auto_repair=True`, iterates up to `max_tdd_iterations` to fix failing tests or kill surviving AST mutants.
    """
    run = get_studio_run(run_id)
    cur_iter = max(1, int(run["current_iteration"]))
    max_iters = int(run["max_tdd_iterations"]) if auto_repair else cur_iter
    base_files = load_workspace_base_files(run["workspace_root"])

    while True:
        catalog = _load_iteration_catalog(run_id, cur_iter)
        static_check = inspect_multifile_bundle_statically(catalog)
        now = now_iso()

        if not static_check["valid"]:
            diag = {"iteration": cur_iter, "phase": "static_analysis", **static_check}
            with db_transaction() as c:
                c.execute(
                    """UPDATE software_studio_runs
                          SET status = 'failed_tdd', current_iteration = ?, diagnostics_json = ?, updated_at = ?
                        WHERE id = ?""",
                    (cur_iter, jdump(diag), now, run_id),
                )
            if not auto_repair or cur_iter >= max_iters:
                return get_studio_run(run_id)
            cur_iter = _run_repair_iteration(
                run=run,
                prev_catalog=catalog,
                base_files=base_files,
                next_iter=cur_iter + 1,
                failure_feedback=f"Static analysis rejected bundle ({static_check['reason']}): {json.dumps(static_check)}",
                model_propose_fn=model_propose_fn,
            )
            continue

        mutants = generate_ast_mutants(catalog, max_mutants=max_mutants)
        exec_res = execute_multifile_mutation_tdd_grant(
            studio_run_id=run_id,
            file_catalog=catalog,
            mutants=mutants,
            expected_test_count=static_check["expected_test_count"],
            test_files=static_check["test_files"],
            sandbox_host=run["sandbox_host"],
            sandbox_transport=sandbox_transport,
            allow_uncontained_test_double=allow_uncontained_test_double,
        )

        if not exec_res.get("executed"):
            with db_transaction() as c:
                c.execute(
                    """UPDATE software_studio_runs
                          SET status = 'held_sandbox_unavailable',
                              sandbox_backend = 'held',
                              diagnostics_json = ?,
                              updated_at = ?
                        WHERE id = ?""",
                    (jdump(exec_res), now_iso(), run_id),
                )
            return get_studio_run(run_id)

        baseline_ok = bool(exec_res["baseline_passed"])
        mut_score = float(exec_res["mutation_score"])
        gate_ok = bool(baseline_ok and mut_score >= float(run["min_mutation_score"]))

        if not baseline_ok:
            new_status = "failed_tdd"
        elif not gate_ok:
            new_status = "failed_mutation_gate"
        else:
            new_status = "passed_mutation_gate"

        diag = {
            "iteration": cur_iter,
            "static_analysis": static_check,
            "baseline_passed": baseline_ok,
            "baseline_reason": exec_res["baseline_reason"],
            "filesystem_and_network_containment": exec_res["filesystem_and_network_containment"],
            "cleanup_confirmed": exec_res["cleanup_confirmed"],
            "units_observed_count": len(exec_res["units_observed"]),
            "mutation_gate_passed": gate_ok,
            "min_mutation_score": run["min_mutation_score"],
        }

        with db_transaction() as c:
            c.execute(
                "DELETE FROM software_studio_mutants WHERE studio_run_id = ? AND iteration = ?",
                (run_id, cur_iter),
            )
            for mo in exec_res["mutant_outcomes"]:
                c.execute(
                    """INSERT INTO software_studio_mutants (
                        id, studio_run_id, iteration, mutant_key, rel_path, lineno,
                        operator_category, original_snippet, mutated_snippet, status, sandbox_unit, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        new_id("ssm"),
                        run_id,
                        cur_iter,
                        mo["mutant_key"],
                        mo["rel_path"],
                        mo["lineno"],
                        mo["operator_category"],
                        mo["original_snippet"],
                        mo["mutated_snippet"],
                        mo["status"],
                        mo["sandbox_unit"],
                        now_iso(),
                    ),
                )
            c.execute(
                """UPDATE software_studio_runs
                      SET status = ?,
                          current_iteration = ?,
                          sandbox_backend = ?,
                          pinned_image_sha256 = ?,
                          baseline_tests_run = ?,
                          baseline_tests_passed = ?,
                          mutants_total = ?,
                          mutants_killed = ?,
                          mutants_survived = ?,
                          mutation_score = ?,
                          latest_bundle_sha256 = ?,
                          latest_receipt_sha256 = ?,
                          receipt_json = ?,
                          diagnostics_json = ?,
                          updated_at = ?
                    WHERE id = ?""",
                (
                    new_status,
                    cur_iter,
                    exec_res["sandbox_backend"],
                    exec_res["pinned_image_sha256"],
                    exec_res["baseline_tests_run"],
                    exec_res["baseline_tests_run"] if baseline_ok else max(0, exec_res["baseline_tests_run"] - exec_res["baseline_failures"] - exec_res["baseline_errors"]),
                    exec_res["mutants_total"],
                    exec_res["mutants_killed"],
                    exec_res["mutants_survived"],
                    mut_score,
                    exec_res["bundle_sha256"],
                    exec_res["receipt_sha256"],
                    jdump(exec_res["receipt_summary"]),
                    jdump(diag),
                    now_iso(),
                    run_id,
                ),
            )

        if new_status == "passed_mutation_gate" or not auto_repair or cur_iter >= max_iters:
            return get_studio_run(run_id)

        # Build targeted TDD / Mutant-Kill feedback for the next self-repair iteration!
        if not baseline_ok:
            feedback = (
                f"Baseline unittest suite FAILED (ran={exec_res['baseline_tests_run']}, "
                f"failures={exec_res['baseline_failures']}, errors={exec_res['baseline_errors']}, "
                f"reason={exec_res['baseline_reason']}, stdout={exec_res['baseline_stdout']}). "
                "Fix the implementation and/or tests so all unittest assertions pass."
            )
        else:
            survivors = [m for m in exec_res["mutant_outcomes"] if m["status"] == "survived"]
            surv_lines = "\n".join(
                f"- {s['mutant_key']} at `{s['rel_path']}:{s['lineno']}` ({s['operator_category']}): `{s['original_snippet']}` -> `{s['mutated_snippet']}` SURVIVED!"
                for s in survivors
            )
            feedback = (
                f"Baseline tests passed, but AST Mutation Adequacy score {mut_score:.2f} is below required "
                f"{run['min_mutation_score']:.2f}. Add targeted unittest assertions (or eliminate redundant dead branches) "
                f"to kill these exact surviving mutants:\n{surv_lines}"
            )

        cur_iter = _run_repair_iteration(
            run=run,
            prev_catalog=catalog,
            base_files=base_files,
            next_iter=cur_iter + 1,
            failure_feedback=feedback,
            model_propose_fn=model_propose_fn,
        )


def _run_repair_iteration(
    *,
    run: Dict[str, Any],
    prev_catalog: Dict[str, Dict[str, Any]],
    base_files: Dict[str, str],
    next_iter: int,
    failure_feedback: str,
    model_propose_fn: Optional[Callable[[str], List[Dict[str, str]]]],
) -> int:
    proposer = model_propose_fn or _default_llm_multifile_proposer
    files_dump = "\n\n".join(
        f"### `{rel_p}`\n```python\n{meta['content_text']}\n```"
        for rel_p, meta in sorted(prev_catalog.items())
    )
    prompt = (
        f"Specification:\n{run['specification'] or run['title']}\n\n"
        f"Current Multi-File Bundle (Iteration {next_iter - 1}):\n{files_dump}\n\n"
        f"Sandbox TDD / AST Mutation Feedback:\n{failure_feedback}\n\n"
        "Return the repaired complete multi-file JSON bundle (`{'files': [...]}`)."
    )
    repaired_files = proposer(prompt)
    new_catalog = normalize_multifile_proposal(base_files=base_files, proposed_files=repaired_files)
    now = now_iso()
    with db_transaction() as c:
        _persist_iteration_files(c, run["id"], next_iter, new_catalog, now)
        c.execute(
            "UPDATE software_studio_runs SET current_iteration = ?, updated_at = ? WHERE id = ?",
            (next_iter, now, run["id"]),
        )
    return next_iter


def update_studio_run_bundle(
    run_id: str,
    *,
    proposed_files: Optional[Sequence[Dict[str, str]]] = None,
    unified_diff: Optional[str] = None,
) -> Dict[str, Any]:
    """Record a new operator-supplied or replanned multi-file iteration on an existing Studio run."""
    run = get_studio_run(run_id)
    if run["status"] == "applied_to_workspace":
        raise SoftwareStudioError("Cannot overwrite bundle after it has been applied to workspace; create a new run or rollback first.")
    next_iter = int(run["current_iteration"]) + 1
    if next_iter > int(run["max_tdd_iterations"]) + 3:
        raise SoftwareStudioError("Exceeded maximum manual + automated iterations for this Studio run.")
    prev_catalog = _load_iteration_catalog(run_id, run["current_iteration"])
    prev_as_base = {p: m["content_text"] for p, m in prev_catalog.items()}
    orig_base = load_workspace_base_files(run["workspace_root"])
    # Apply diff/files on top of previous iteration, then diff against original workspace baseline
    merged_step = normalize_multifile_proposal(
        base_files=prev_as_base,
        proposed_files=proposed_files,
        unified_diff=unified_diff,
    )
    final_catalog = normalize_multifile_proposal(
        base_files=orig_base,
        proposed_files=[{"path": p, "content": m["content_text"]} for p, m in merged_step.items()],
    )
    now = now_iso()
    with db_transaction() as c:
        _persist_iteration_files(c, run_id, next_iter, final_catalog, now)
        c.execute(
            "UPDATE software_studio_runs SET current_iteration = ?, status = 'draft', updated_at = ? WHERE id = ?",
            (next_iter, now, run_id),
        )
    return get_studio_run(run_id)


def apply_studio_run_to_workspace(
    run_id: str,
    *,
    workspace_root: Optional[str] = None,
    actor: str = "admin",
) -> Dict[str, Any]:
    """Atomically snapshot pre-mutation files and apply a `passed_mutation_gate` multi-file bundle to disk."""
    run = get_studio_run(run_id)
    if run["status"] != "passed_mutation_gate":
        raise SoftwareStudioError(
            f"Refusing to apply Studio run '{run_id}' in status '{run['status']}': run must pass the AST Mutation-Gated TDD gate first."
        )
    target_ws = workspace_root or run["workspace_root"]
    if not target_ws:
        raise SoftwareStudioError("A target workspace_root is required to apply a verified multi-file bundle.")
    root_path = wm_work.validate_and_resolve_workspace_root(target_ws)

    catalog = _load_iteration_catalog(run_id, run["current_iteration"])
    changed_entries = [m for m in catalog.values() if m["operation"] in ("create", "modify")]
    if not changed_entries:
        raise SoftwareStudioError("No created or modified files to apply.")

    # Pre-validate every destination path and capture pre-mutation binary snapshots BEFORE writing any file
    plan_writes: List[Tuple[str, Path, bool, Optional[bytes], Optional[str], bytes, str]] = []
    for meta in changed_entries:
        rel_p = meta["rel_path"]
        dest = wm_work.resolve_scoped_file_within_lease(root_path, rel_p, must_exist=False)
        existed = dest.exists()
        pre_bytes = dest.read_bytes() if existed else None
        pre_sha = hashlib.sha256(pre_bytes).hexdigest() if pre_bytes is not None else None
        post_bytes = meta["content_text"].encode("utf-8")
        post_sha = hashlib.sha256(post_bytes).hexdigest()
        plan_writes.append((rel_p, dest, existed, pre_bytes, pre_sha, post_bytes, post_sha))

    now = now_iso()
    preserved_existing_snaps = False
    with db_transaction() as c:
        # Remove only previously completed rollbacks; preserve any active pre-mutation baseline snapshots
        c.execute(
            "DELETE FROM software_studio_snapshots WHERE studio_run_id = ? AND rolled_back_at IS NOT NULL",
            (run_id,),
        )
        existing_by_path = {
            r["rel_path"]: dict(r)
            for r in c.execute(
                "SELECT id, rel_path FROM software_studio_snapshots WHERE studio_run_id = ? AND rolled_back_at IS NULL",
                (run_id,),
            ).fetchall()
        }
        preserved_existing_snaps = bool(existing_by_path)
        for rel_p, _dest, existed, pre_bytes, pre_sha, _post_bytes, post_sha in plan_writes:
            if rel_p in existing_by_path:
                c.execute(
                    "UPDATE software_studio_snapshots SET post_sha256 = ? WHERE id = ?",
                    (post_sha, existing_by_path[rel_p]["id"]),
                )
            else:
                c.execute(
                    """INSERT INTO software_studio_snapshots (
                        id, studio_run_id, rel_path, existed_before, pre_sha256, post_sha256, backup_blob, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (new_id("sss"), run_id, rel_p, 1 if existed else 0, pre_sha, post_sha, pre_bytes, now),
                )

    written_paths: List[str] = []
    already_applied: List[Tuple[Path, bool, Optional[bytes]]] = []
    try:
        for rel_p, dest, existed, pre_bytes, _pre_sha, post_bytes, post_sha in plan_writes:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(post_bytes)
            already_applied.append((dest, existed, pre_bytes))
            if hashlib.sha256(dest.read_bytes()).hexdigest() != post_sha:
                raise SoftwareStudioError(f"Post-write SHA-256 verification failed on '{rel_p}'.")
            written_paths.append(rel_p)
    except Exception:
        # Automatically roll back any partially written files so workspace never stays half-mutated
        for dest, existed, pre_bytes in reversed(already_applied):
            try:
                if existed and pre_bytes is not None:
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(pre_bytes)
                elif dest.exists() and dest.is_file():
                    dest.unlink()
            except Exception:
                pass
        if not preserved_existing_snaps:
            try:
                with db_transaction() as c_rb:
                    c_rb.execute(
                        "DELETE FROM software_studio_snapshots WHERE studio_run_id = ? AND created_at = ?",
                        (run_id, now),
                    )
            except Exception:
                pass
        raise

    with db_transaction() as c:
        c.execute(
            """UPDATE software_studio_runs
                  SET status = 'applied_to_workspace',
                      workspace_root = ?,
                      applied_at = ?,
                      rolled_back_at = NULL,
                      updated_at = ?
                WHERE id = ?""",
            (str(root_path), now, now, run_id),
        )
    return {
        "studio_run_id": run_id,
        "status": "applied_to_workspace",
        "workspace_root": str(root_path),
        "applied_files": written_paths,
        "applied_count": len(written_paths),
        "actor": actor,
    }


def rollback_studio_run_from_workspace(run_id: str, *, actor: str = "admin") -> Dict[str, Any]:
    """Atomically roll back all files modified or created by `apply_studio_run_to_workspace`."""
    run = get_studio_run(run_id)
    if run["status"] != "applied_to_workspace" or not run["workspace_root"]:
        raise SoftwareStudioError(f"Studio run '{run_id}' is not currently applied to a workspace.")
    root_path = wm_work.validate_and_resolve_workspace_root(run["workspace_root"])

    c = get_db_connection()
    try:
        snaps = [
            dict(r)
            for r in c.execute(
                "SELECT * FROM software_studio_snapshots WHERE studio_run_id = ? ORDER BY rel_path ASC",
                (run_id,),
            ).fetchall()
        ]
    finally:
        c.close()

    if not snaps:
        raise SoftwareStudioError(f"No pre-mutation snapshots found for Studio run '{run_id}'.")

    restored: List[str] = []
    removed: List[str] = []
    for sr in snaps:
        dest = wm_work.resolve_scoped_file_within_lease(root_path, sr["rel_path"], must_exist=False)
        if int(sr["existed_before"]) == 1 and sr["backup_blob"] is not None:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(bytes(sr["backup_blob"]))
            restored.append(sr["rel_path"])
        else:
            if dest.exists() and dest.is_file():
                dest.unlink()
            removed.append(sr["rel_path"])

    now = now_iso()
    with db_transaction() as c2:
        c2.execute(
            "UPDATE software_studio_snapshots SET rolled_back_at = ? WHERE studio_run_id = ?",
            (now, run_id),
        )
        c2.execute(
            "UPDATE software_studio_runs SET status = 'rolled_back', rolled_back_at = ?, updated_at = ? WHERE id = ?",
            (now, now, run_id),
        )
    return {
        "studio_run_id": run_id,
        "status": "rolled_back",
        "restored_files": restored,
        "removed_files": removed,
        "actor": actor,
    }


def list_studio_runs(*, work_session_id: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
    c = get_db_connection()
    try:
        sql = "SELECT * FROM software_studio_runs WHERE 1=1"
        params: List[Any] = []
        if work_session_id:
            sql += " AND work_session_id = ?"
            params.append(work_session_id)
        sql += " ORDER BY updated_at DESC LIMIT ?"
        params.append(int(limit))
        rows = c.execute(sql, params).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["file_count"] = c.execute(
                "SELECT COUNT(*) FROM software_studio_files WHERE studio_run_id = ? AND iteration = ?",
                (d["id"], d["current_iteration"]),
            ).fetchone()[0]
            d["receipt"] = jload(d.get("receipt_json"), {})
            d["diagnostics"] = jload(d.get("diagnostics_json"), {})
            out.append(d)
        return out
    finally:
        c.close()


def get_studio_run(run_id: str) -> Dict[str, Any]:
    c = get_db_connection()
    try:
        row = c.execute("SELECT * FROM software_studio_runs WHERE id = ?", (run_id,)).fetchone()
        if not row:
            raise NotFound(f"Software Studio run '{run_id}' not found.")
        d = dict(row)
        cur_iter = int(d["current_iteration"])
        files = [
            dict(fr)
            for fr in c.execute(
                "SELECT * FROM software_studio_files WHERE studio_run_id = ? AND iteration = ? ORDER BY file_role ASC, rel_path ASC",
                (run_id, cur_iter),
            ).fetchall()
        ]
        mutants = [
            dict(mr)
            for mr in c.execute(
                "SELECT * FROM software_studio_mutants WHERE studio_run_id = ? AND iteration = ? ORDER BY mutant_key ASC",
                (run_id, cur_iter),
            ).fetchall()
        ]
        snapshots = [
            {k: v for k, v in dict(sr).items() if k != "backup_blob"}
            for sr in c.execute(
                "SELECT * FROM software_studio_snapshots WHERE studio_run_id = ? ORDER BY rel_path ASC",
                (run_id,),
            ).fetchall()
        ]
        d["receipt"] = jload(d.get("receipt_json"), {})
        d["diagnostics"] = jload(d.get("diagnostics_json"), {})
        d["files"] = files
        d["mutants"] = mutants
        d["snapshots"] = snapshots
        return d
    finally:
        c.close()
