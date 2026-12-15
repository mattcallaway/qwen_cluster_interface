"""Compositional Cross-Domain DAG Synthesis & Deterministic Policy Compiler (Increment 20 / Phase 1).

Replaces rigid monolithic templates with composable, typed building blocks whose edges,
input/output port contracts, dataflow references (`$ref:<task_key>.<field>`), and tiered
autonomy requirements are deterministically type-checked by the controller before execution.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from app.services.orchestration import task_graph

logger = logging.getLogger("qc.orchestrator.compositional_dag")

DAG_SCHEMA = "qc.compositional_dag.v1"
REF_TOKEN_RE = re.compile(r"^\$ref:([a-z][a-z0-9_]{0,39})(?:\.([A-Za-z0-9_.\-]+))?$")

# Commands permitted at Tier 1 inside a leased workspace under bounded kernel process containment.
# Arbitrary code-execution test runners (pytest, unittest, doctest, node --test) are excluded from
# unsandboxed host Tier 1 and escalate to Tier 2 human approval (use Software Studio's Linux root-image
# sandbox for autonomous untrusted test execution).
TIER1_SAFE_COMMAND_PATTERNS: Tuple[Tuple[str, Optional[Tuple[str, ...]]], ...] = (
    ("python", ("-m",)),
    ("python.exe", ("-m",)),
    ("py", ("-m",)),
    ("git", ("status", "diff", "log", "branch", "rev-parse", "show")),
    ("node", ("--check",)),
)

TIER1_SAFE_PYTHON_MODULES: Set[str] = {
    "py_compile",
    "compileall",
    "json.tool",
}

DANGEROUS_GIT_FLAG_PREFIXES: Tuple[str, ...] = (
    "-c",
    "-C",
    "--config-env",
    "--ext-diff",
    "--exec",
    "--output",
    "--upload-pack",
    "--receive-pack",
    "--git-dir",
    "--work-tree",
)

DANGEROUS_NODE_CHECK_FLAG_PREFIXES: Tuple[str, ...] = (
    "-e",
    "--eval",
    "-p",
    "--print",
    "-r",
    "--require",
    "--import",
    "--loader",
    "--experimental-loader",
)

SENSITIVE_PATH_SEGMENTS: Set[str] = {
    ".ssh",
    ".aws",
    ".gnupg",
    ".qwen-collective",
    "system32",
    "syswow64",
}

SENSITIVE_FILENAME_PATTERNS: Tuple[re.Pattern[str], ...] = (
    re.compile(r"^\.env(\..+)?$", re.I),
    re.compile(r".*(secret|credential|private_key|id_rsa|id_ed25519).*", re.I),
)


@dataclass(frozen=True)
class StepBlockSpec:
    block_id: str
    category: str
    title: str
    description: str
    base_autonomy_tier: int  # 0 = autonomous read/compute, 1 = scoped workspace write/sandbox, 2 = explicit approval
    accepted_input_ports: Tuple[str, ...]  # ("*",) accepts any upstream port or root entry
    output_port_type: str
    required_inputs: Tuple[str, ...]
    optional_inputs: Tuple[str, ...]
    selected_tool: str
    verifier_id: str
    verification_method: str
    authority_scope: str
    permitted_effects: Tuple[str, ...]
    default_output_ext: str = "json"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "block_id": self.block_id,
            "category": self.category,
            "title": self.title,
            "description": self.description,
            "base_autonomy_tier": self.base_autonomy_tier,
            "accepted_input_ports": list(self.accepted_input_ports),
            "output_port_type": self.output_port_type,
            "required_inputs": list(self.required_inputs),
            "optional_inputs": list(self.optional_inputs),
            "selected_tool": self.selected_tool,
            "verifier_id": self.verifier_id,
            "verification_method": self.verification_method,
            "authority_scope": self.authority_scope,
            "permitted_effects": list(self.permitted_effects),
            "default_output_ext": self.default_output_ext,
        }


STEP_BLOCK_REGISTRY: Dict[str, StepBlockSpec] = {
    "workspace_inspect": StepBlockSpec(
        block_id="workspace_inspect",
        category="workspace",
        title="Inspect Scoped Workspace",
        description="Inventory files, SHA-256 digests, and sanitized previews inside a leased workspace folder.",
        base_autonomy_tier=0,
        accepted_input_ports=("*",),
        output_port_type="workspace_inventory",
        required_inputs=(),
        optional_inputs=("workspace_path", "include_globs", "max_file_chars"),
        selected_tool="inspect_repository_workspace",
        verifier_id="verifier:work_workspace_inspect_v1",
        verification_method="deterministic_tool_check",
        authority_scope="scoped_workspace_read",
        permitted_effects=("read_only", "read_scoped_workspace", "write_project_artifact"),
    ),
    "workspace_read_file": StepBlockSpec(
        block_id="workspace_read_file",
        category="workspace",
        title="Read & Sanitize Workspace File",
        description="Read a specific file inside a leased workspace with untrusted-directive stripping and SHA-256 hashing.",
        base_autonomy_tier=0,
        accepted_input_ports=("*", "workspace_inventory"),
        output_port_type="document_text",
        required_inputs=("rel_path",),
        optional_inputs=("workspace_path", "max_chars"),
        selected_tool="inspect_document_or_repo",
        verifier_id="verifier:work_document_read_v1",
        verification_method="deterministic_tool_check",
        authority_scope="scoped_workspace_read",
        permitted_effects=("read_only", "read_scoped_workspace", "write_project_artifact"),
    ),
    "web_retrieve_snapshot": StepBlockSpec(
        block_id="web_retrieve_snapshot",
        category="internet",
        title="Retrieve SSRF-Pinned Web Snapshot",
        description="Fetch an HTTPS web page using socket-pinned SSRF protection, extract clean text, and strip prompt injections.",
        base_autonomy_tier=0,
        accepted_input_ports=("*", "search_results"),
        output_port_type="web_snapshot",
        required_inputs=("url",),
        optional_inputs=("max_chars", "timeout_seconds"),
        selected_tool="inspect_document_or_repo",
        verifier_id="verifier:work_web_snapshot_v1",
        verification_method="deterministic_tool_check",
        authority_scope="external_retrieval",
        permitted_effects=("read_only", "external_retrieval", "write_project_artifact"),
    ),
    "web_search_discovery": StepBlockSpec(
        block_id="web_search_discovery",
        category="internet",
        title="Search Web & Epistemic Sources",
        description="Run bounded search queries across configured search providers and verified project epistemic memory.",
        base_autonomy_tier=0,
        accepted_input_ports=("*",),
        output_port_type="search_results",
        required_inputs=("queries",),
        optional_inputs=("max_results", "include_web"),
        selected_tool="search_and_retrieve_sources",
        verifier_id="verifier:work_web_search_v1",
        verification_method="independent_acceptance_verifier",
        authority_scope="external_retrieval",
        permitted_effects=("read_only", "external_retrieval", "write_project_artifact"),
    ),
    "extract_structured_table": StepBlockSpec(
        block_id="extract_structured_table",
        category="extraction",
        title="Extract Structured Table / Records",
        description="Deterministically parse CSV, JSON array, or Markdown table text from an upstream document or web snapshot into typed rows.",
        base_autonomy_tier=0,
        accepted_input_ports=("document_text", "ingested_document", "web_snapshot", "workspace_inventory", "command_execution"),
        output_port_type="tabular_rows",
        required_inputs=("source_text",),
        optional_inputs=("format_hint", "required_columns"),
        selected_tool="inspect_document_or_repo",
        verifier_id="verifier:work_structured_table_v1",
        verification_method="deterministic_tool_check",
        authority_scope="deterministic_compute",
        permitted_effects=("read_only", "deterministic_compute", "write_project_artifact"),
    ),
    "analyze_tabular_dataset": StepBlockSpec(
        block_id="analyze_tabular_dataset",
        category="analysis",
        title="Analyze Tabular Dataset",
        description="Compute exact Decimal aggregations, group statistics, and z-score anomalies across structured rows.",
        base_autonomy_tier=0,
        accepted_input_ports=("tabular_rows", "document_text", "ingested_document"),
        output_port_type="dataset_analysis",
        required_inputs=("rows",),
        optional_inputs=("group_by", "value_field", "anomaly_z_threshold"),
        selected_tool="analyze_structured_dataset",
        verifier_id="verifier:structured_data_analysis_v1",
        verification_method="deterministic_tool_check",
        authority_scope="deterministic_compute",
        permitted_effects=("read_only", "deterministic_compute", "write_project_artifact"),
    ),
    "reconcile_financial_ledger": StepBlockSpec(
        block_id="reconcile_financial_ledger",
        category="finance",
        title="Reconcile Financial / Grant Ledger",
        description="Verify fund caps, cost allocations, and match-share requirements using 64-digit Decimal arithmetic.",
        base_autonomy_tier=0,
        accepted_input_ports=("*", "tabular_rows", "document_text", "web_snapshot"),
        output_port_type="financial_reconciliation",
        required_inputs=("payload",),
        optional_inputs=(),
        selected_tool="decimal_calculate_and_reconcile",
        verifier_id="verifier:financial_reconciliation_v1",
        verification_method="deterministic_tool_check",
        authority_scope="deterministic_compute",
        permitted_effects=("read_only", "deterministic_compute", "write_project_artifact"),
    ),
    "evaluate_options_constraints": StepBlockSpec(
        block_id="evaluate_options_constraints",
        category="decision",
        title="Evaluate Options Against Constraints",
        description="Resolve quote/option revisions, compute exact Decimal total costs, and rank feasible options against hard constraints.",
        base_autonomy_tier=0,
        accepted_input_ports=("*", "tabular_rows", "document_text", "web_snapshot"),
        output_port_type="option_evaluation",
        required_inputs=("options",),
        optional_inputs=("constraints", "quantity", "as_of_date"),
        selected_tool="compare_options_against_constraints",
        verifier_id="verifier:option_constraint_comparison_v1",
        verification_method="deterministic_tool_check",
        authority_scope="deterministic_compute",
        permitted_effects=("read_only", "deterministic_compute", "write_project_artifact"),
    ),
    "workspace_write_file": StepBlockSpec(
        block_id="workspace_write_file",
        category="workspace_mutation",
        title="Write Snapshotted Workspace File",
        description="Create or update a file inside a read_write leased workspace with automatic pre-mutation rollback snapshot.",
        base_autonomy_tier=1,
        accepted_input_ports=("*",),
        output_port_type="workspace_mutation",
        required_inputs=("rel_path", "content"),
        optional_inputs=("workspace_path", "require_approval"),
        selected_tool="create_or_revise_artifact",
        verifier_id="verifier:work_workspace_write_v1",
        verification_method="deterministic_tool_check",
        authority_scope="scoped_workspace_write",
        permitted_effects=("read_only", "read_scoped_workspace", "write_scoped_workspace", "write_project_artifact"),
    ),
    "run_bounded_command": StepBlockSpec(
        block_id="run_bounded_command",
        category="execution",
        title="Run Bounded Command in OS Job/Sandbox",
        description="Execute an argv command inside a leased workspace under Windows Job Object / Linux sandbox process-tree containment.",
        base_autonomy_tier=1,
        accepted_input_ports=("*",),
        output_port_type="command_execution",
        required_inputs=("argv",),
        optional_inputs=("workspace_path", "timeout_seconds", "expected_exit_code", "require_approval"),
        selected_tool="execute_and_test_code",
        verifier_id="verifier:work_bounded_command_v1",
        verification_method="deterministic_tool_check",
        authority_scope="isolated_code_sandbox",
        permitted_effects=("read_only", "read_scoped_workspace", "isolated_code_sandbox", "write_project_artifact"),
    ),
    "verify_web_bundle": StepBlockSpec(
        block_id="verify_web_bundle",
        category="verification",
        title="Verify Web Application Bundle",
        description="Validate HTML/JS/CSS bundle syntax, required DOM selectors, and deterministic interaction checks.",
        base_autonomy_tier=0,
        accepted_input_ports=("*", "workspace_mutation", "document_text"),
        output_port_type="web_verification",
        required_inputs=("html_content",),
        optional_inputs=("js_content", "css_content", "required_elements", "interaction_cases"),
        selected_tool="verify_web_application_behavior",
        verifier_id="verifier:web_app_verification_v1",
        verification_method="independent_acceptance_verifier",
        authority_scope="artifact_publication",
        permitted_effects=("read_only", "deterministic_compute", "write_project_artifact"),
    ),
    "synthesize_verified_deliverable": StepBlockSpec(
        block_id="synthesize_verified_deliverable",
        category="synthesis",
        title="Synthesize Citation-Backed Deliverable",
        description="Compile verified upstream observations, metrics, and citations into a versioned project deliverable.",
        base_autonomy_tier=0,
        accepted_input_ports=("*",),
        output_port_type="deliverable_report",
        required_inputs=(),
        optional_inputs=("title", "sections", "format", "use_model_synthesis"),
        selected_tool="create_or_revise_artifact",
        verifier_id="verifier:work_deliverable_synthesis_v1",
        verification_method="independent_acceptance_verifier",
        authority_scope="artifact_publication",
        permitted_effects=("read_only", "worker_inference", "write_project_artifact"),
        default_output_ext="md",
    ),
    "configure_standing_watch": StepBlockSpec(
        block_id="configure_standing_watch",
        category="monitoring",
        title="Configure Topic-Agnostic Standing Watch",
        description="Register a recurring Standing Watch on any HTTPS page, RSS/Atom feed, JSON API, GitHub repo, or local folder.",
        base_autonomy_tier=1,
        accepted_input_ports=("*",),
        output_port_type="standing_watch_subscription",
        required_inputs=("name", "target_kind", "target_ref"),
        optional_inputs=("topic_category", "diff_strategy", "selector_expr", "cadence_seconds", "on_change_action", "link_current_work_session"),
        selected_tool="create_or_revise_artifact",
        verifier_id="verifier:work_standing_watch_v1",
        verification_method="deterministic_tool_check",
        authority_scope="artifact_publication",
        permitted_effects=("read_only", "write_project_artifact"),
    ),
    "propose_multifile_software_bundle": StepBlockSpec(
        block_id="propose_multifile_software_bundle",
        category="software_studio",
        title="Propose Multi-File Software & TDD Bundle",
        description="Create or parse a coordinated multi-file repository bundle (files, unified Git diff, or Qwen synthesis) with unittest suite.",
        base_autonomy_tier=0,
        accepted_input_ports=("*",),
        output_port_type="software_bundle",
        required_inputs=("title",),
        optional_inputs=("specification", "workspace_path", "proposed_files", "unified_diff", "min_mutation_score", "max_tdd_iterations"),
        selected_tool="create_or_revise_artifact",
        verifier_id="verifier:work_software_bundle_v1",
        verification_method="deterministic_tool_check",
        authority_scope="scoped_workspace_read",
        permitted_effects=("read_only", "read_scoped_workspace", "worker_inference", "write_project_artifact"),
    ),
    "verify_multifile_mutation_tdd": StepBlockSpec(
        block_id="verify_multifile_mutation_tdd",
        category="software_studio",
        title="Verify Multi-File AST Mutation-Gated TDD (qwen-laptop Sandbox)",
        description="Run baseline unittest + Python AST Mutant Adequacy Gate inside qwen-laptop's pinned Linux root-image sandbox.",
        base_autonomy_tier=1,
        accepted_input_ports=("software_bundle",),
        output_port_type="mutation_tdd_report",
        required_inputs=("studio_run_id",),
        optional_inputs=("auto_repair", "max_mutants"),
        selected_tool="execute_and_test_code",
        verifier_id="verifier:work_mutation_tdd_v1",
        verification_method="independent_acceptance_verifier",
        authority_scope="isolated_code_sandbox",
        permitted_effects=("read_only", "isolated_code_sandbox", "worker_inference", "write_project_artifact"),
    ),
    "apply_verified_multifile_bundle": StepBlockSpec(
        block_id="apply_verified_multifile_bundle",
        category="software_studio",
        title="Apply Verified Multi-File Bundle with Atomic Rollback Snapshots",
        description="Atomically snapshot and apply a mutation-verified multi-file Software Studio bundle to a read_write leased workspace.",
        base_autonomy_tier=1,
        accepted_input_ports=("mutation_tdd_report",),
        output_port_type="workspace_mutation",
        required_inputs=("studio_run_id",),
        optional_inputs=("workspace_path", "require_approval"),
        selected_tool="create_or_revise_artifact",
        verifier_id="verifier:work_multifile_apply_v1",
        verification_method="deterministic_tool_check",
        authority_scope="scoped_workspace_write",
        permitted_effects=("read_only", "read_scoped_workspace", "write_scoped_workspace", "write_project_artifact"),
    ),
    "read_ingested_file": StepBlockSpec(
        block_id="read_ingested_file",
        category="file_ingestion",
        title="Read Uploaded Multi-Format File / Dataset",
        description="Load structured sections, tables, typed rows, and SHA-256 provenance from an uploaded file (.csv, .xlsx, .xls, .docx, .doc, .pdf, .json, .html, etc.).",
        base_autonomy_tier=0,
        accepted_input_ports=("*",),
        output_port_type="ingested_document",
        required_inputs=("file_id",),
        optional_inputs=("table_index", "max_table_rows", "max_chars"),
        selected_tool="inspect_document_or_repo",
        verifier_id="verifier:work_ingested_file_read_v1",
        verification_method="deterministic_tool_check",
        authority_scope="deterministic_compute",
        permitted_effects=("read_only", "deterministic_compute", "write_project_artifact"),
    ),
    "compare_ingested_files": StepBlockSpec(
        block_id="compare_ingested_files",
        category="file_ingestion",
        title="Compare Multiple Uploaded Files & Datasets",
        description="Deterministically compare schemas, Decimal column totals, keyed row changes, and text sections across 2+ uploaded files.",
        base_autonomy_tier=0,
        accepted_input_ports=("*", "ingested_document"),
        output_port_type="document_comparison",
        required_inputs=("file_ids",),
        optional_inputs=("focus_prompt", "use_gpu_reasoning"),
        selected_tool="inspect_document_or_repo",
        verifier_id="verifier:work_ingested_files_compare_v1",
        verification_method="deterministic_tool_check",
        authority_scope="deterministic_compute",
        permitted_effects=("read_only", "deterministic_compute", "worker_inference", "write_project_artifact"),
    ),
}


def list_step_blocks() -> List[Dict[str, Any]]:
    """Return all registered compositional DAG building blocks in deterministic order."""
    return [spec.to_dict() for spec in STEP_BLOCK_REGISTRY.values()]


def is_sensitive_path(path_obj: Path) -> Tuple[bool, str]:
    """Check whether a path touches sensitive OS, credential, or controller state locations."""
    parts_lower = [p.lower() for p in path_obj.parts]
    for seg in parts_lower:
        if seg in SENSITIVE_PATH_SEGMENTS:
            return True, f"Path touches protected directory segment '{seg}'."
    if len(parts_lower) >= 2 and parts_lower[0].endswith(":\\") and parts_lower[1] in ("windows", "program files", "program files (x86)"):
        return True, f"Path touches protected Windows system root '{parts_lower[1]}'."
    fname = path_obj.name
    for pat in SENSITIVE_FILENAME_PATTERNS:
        if pat.match(fname):
            return True, f"Filename '{fname}' matches protected secret/credential file pattern."
    return False, ""


def classify_command_autonomy_tier(argv: Sequence[Any]) -> Tuple[int, str]:
    """Classify an argv command into Tier 1 (safe bounded test/inspect) vs Tier 2 (requires explicit human approval)."""
    if not isinstance(argv, (list, tuple)) or len(argv) == 0:
        return 2, "Empty or malformed argv requires human review."
    tokens = [str(a).strip() for a in argv]
    if any(not t or "\x00" in t for t in tokens):
        return 2, "Null or empty token in command argv."

    # Shell metacharacter / interpreter command-string flags always escalate to Tier 2
    exe_name = Path(tokens[0]).name.lower()
    if exe_name in ("cmd", "cmd.exe", "powershell", "powershell.exe", "pwsh", "pwsh.exe", "sh", "bash", "zsh"):
        return 2, f"Shell interpreter '{exe_name}' requires explicit Tier-2 human approval."

    for allowed_exe, required_sub in TIER1_SAFE_COMMAND_PATTERNS:
        if exe_name == allowed_exe:
            if required_sub is None:
                return 1, f"Allowlisted bounded verification utility '{exe_name}'."
            if len(tokens) >= 2 and tokens[1] in required_sub:
                if exe_name in ("python", "python.exe", "py") and tokens[1] == "-m":
                    if len(tokens) >= 3 and tokens[2] in TIER1_SAFE_PYTHON_MODULES:
                        return 1, f"Allowlisted Python verification module 'python -m {tokens[2]}'."
                    return 2, f"Python module '{tokens[2] if len(tokens) >= 3 else ''}' requires explicit Tier-2 human approval on the controller host."
                if exe_name == "git":
                    for arg_tok in tokens[2:]:
                        if arg_tok in ("-c", "-C") or any(
                            arg_tok == pref or arg_tok.startswith(pref + "=") or (len(pref) == 2 and arg_tok.startswith(pref))
                            for pref in DANGEROUS_GIT_FLAG_PREFIXES
                        ):
                            return 2, f"Git flag '{arg_tok}' can execute external helpers or write outside workspace; Tier-2 approval required."
                if exe_name == "node" and tokens[1] == "--check":
                    for arg_tok in tokens[2:]:
                        if any(
                            arg_tok == pref or arg_tok.startswith(pref + "=")
                            for pref in DANGEROUS_NODE_CHECK_FLAG_PREFIXES
                        ):
                            return 2, f"Node flag '{arg_tok}' executes code beyond syntax check; Tier-2 approval required."
                return 1, f"Allowlisted read/check subcommand '{exe_name} {tokens[1]}'."

    return 2, f"Command '{exe_name}' is not in the Tier-1 verification allowlist; explicit Tier-2 approval required."


def extract_ref_dependencies(value: Any) -> List[Tuple[str, Optional[str]]]:
    """Recursively find all `$ref:<task_key>[.<field>]` bindings inside an input dict/list."""
    found: List[Tuple[str, Optional[str]]] = []
    if isinstance(value, str):
        m = REF_TOKEN_RE.match(value.strip())
        if m:
            found.append((m.group(1), m.group(2)))
    elif isinstance(value, dict):
        for v in value.values():
            found.extend(extract_ref_dependencies(v))
    elif isinstance(value, (list, tuple)):
        for item in value:
            found.extend(extract_ref_dependencies(item))
    return found


def _check_workspace_lease_for_write(
    inputs: Dict[str, Any],
    workspace_leases: Sequence[Dict[str, Any]],
) -> Tuple[int, str]:
    """Determine whether a `workspace_write_file` node falls cleanly inside an active `read_write` lease."""
    rel_path_raw = str(inputs.get("rel_path") or "").strip()
    if not rel_path_raw:
        return 2, "Missing rel_path for workspace write."
    if extract_ref_dependencies(inputs.get("rel_path")) or extract_ref_dependencies(inputs.get("workspace_path")):
        return 2, "Dynamic '$ref:' target path cannot be statically verified against sensitive-path policy; Tier-2 approval required."
    rel_p = Path(rel_path_raw)
    if rel_p.is_absolute() or ".." in rel_p.parts:
        return 2, f"Target path '{rel_path_raw}' is absolute or contains parent traversal ('..'); Tier-2 approval required."
    sens, sens_reason = is_sensitive_path(rel_p)
    if sens:
        return 2, f"Target path '{rel_path_raw}' touches sensitive file ({sens_reason}); Tier-2 approval required."

    active_leases = [l for l in workspace_leases if int(l.get("active", 1)) == 1]
    if not active_leases:
        return 2, "No active workspace lease attached to session; Tier-2 approval required."

    requested_ws = str(inputs.get("workspace_path") or "").strip()
    matched_lease = None
    if requested_ws:
        try:
            req_resolved = Path(requested_ws).resolve()
            for l in active_leases:
                root_res = Path(str(l["root_path"])).resolve()
                if req_resolved == root_res or req_resolved.is_relative_to(root_res):
                    matched_lease = l
                    break
        except Exception:
            matched_lease = None
        if matched_lease is None:
            return 2, f"Workspace path '{requested_ws}' is outside all leased roots; Tier-2 approval required."
    else:
        matched_lease = active_leases[0]

    if str(matched_lease.get("access_mode")) != "read_write":
        return 2, f"Workspace lease '{matched_lease.get('root_path')}' is read_only; Tier-2 approval required."

    return 1, f"Scoped write inside read_write workspace lease '{matched_lease.get('root_path')}'."


def compile_compositional_dag(
    raw_dag: Dict[str, Any],
    *,
    session_autonomy_tier: int = 1,
    allow_web_access: bool = True,
    allowed_domains: Optional[Sequence[str]] = None,
    workspace_leases: Optional[Sequence[Dict[str, Any]]] = None,
    max_dag_nodes: int = 16,
) -> Dict[str, Any]:
    """Deterministically validate, type-check, and compile a candidate cross-domain DAG.

    Enforces:
      1. Structural bounds (1..max_dag_nodes), valid task keys, uniqueness, and prompt-injection screening.
      2. DAG acyclicity and topological execution order.
      3. Explicit `$ref:<task_key>` edge consistency (every dataflow reference must be declared in `depends_on`).
      4. Port type-checking (`upstream.output_port_type` compatible with `downstream.accepted_input_ports`).
      5. Required block input presence and web-access / domain allowlist policy checks.
      6. Tiered autonomy classification (`effective_autonomy_tier` & `requires_human_approval` gate).
    """
    errors: List[Dict[str, Any]] = []
    warnings: List[str] = []
    leases = list(workspace_leases or [])
    domain_allowlist = [str(d).strip().lower() for d in (allowed_domains or []) if str(d).strip()]

    if not isinstance(raw_dag, dict):
        return {
            "valid": False,
            "schema": DAG_SCHEMA,
            "errors": [{"code": "INVALID_DAG_ROOT", "message": "Candidate DAG must be a JSON object."}],
            "warnings": [],
            "compiled_nodes": [],
            "topological_order": [],
        }

    raw_nodes = raw_dag.get("nodes")
    if not isinstance(raw_nodes, list) or len(raw_nodes) == 0:
        return {
            "valid": False,
            "schema": DAG_SCHEMA,
            "errors": [{"code": "EMPTY_DAG_NODES", "message": "DAG must contain a non-empty 'nodes' list."}],
            "warnings": [],
            "compiled_nodes": [],
            "topological_order": [],
        }

    if len(raw_nodes) > int(max_dag_nodes):
        errors.append({
            "code": "MAX_NODES_EXCEEDED",
            "message": f"DAG has {len(raw_nodes)} nodes, exceeding max_dag_nodes={max_dag_nodes}.",
        })

    # Prompt-injection / hostile-directive scan across all strings in the proposed graph
    for s_val in task_graph._walk_strings(raw_dag):
        hits = task_graph.scan_text_for_injection(s_val)
        if hits:
            errors.append({
                "code": "DIRECTIVE_INJECTION_REJECTED",
                "message": f"Candidate DAG contains disallowed directive pattern: {hits[0]}",
            })
            break

    nodes_by_key: Dict[str, Dict[str, Any]] = {}
    deps_map: Dict[str, List[str]] = {}

    for idx, item in enumerate(raw_nodes):
        if not isinstance(item, dict):
            errors.append({"code": "INVALID_NODE_OBJECT", "node_index": idx, "message": "Each DAG node must be an object."})
            continue
        tkey = str(item.get("task_key") or item.get("stage_key") or item.get("id") or "").strip()
        if not task_graph.KEY_RE.match(tkey):
            errors.append({
                "code": "INVALID_TASK_KEY",
                "node_index": idx,
                "task_key": tkey,
                "message": f"Invalid task_key '{tkey}'; must match {task_graph.KEY_RE.pattern}.",
            })
            continue
        if tkey in nodes_by_key:
            errors.append({
                "code": "DUPLICATE_TASK_KEY",
                "task_key": tkey,
                "message": f"Duplicate task_key '{tkey}' in DAG.",
            })
            continue

        block_id = str(item.get("block_id") or item.get("block") or "").strip()
        if block_id not in STEP_BLOCK_REGISTRY:
            errors.append({
                "code": "UNKNOWN_STEP_BLOCK",
                "task_key": tkey,
                "block_id": block_id,
                "message": f"Unknown block_id '{block_id}'. Must be one of {sorted(STEP_BLOCK_REGISTRY.keys())}.",
            })
            continue

        raw_deps = item.get("depends_on")
        if raw_deps is None:
            deps: List[str] = []
        elif isinstance(raw_deps, list) and all(isinstance(d, str) for d in raw_deps):
            deps = [d.strip() for d in raw_deps if d.strip()]
        else:
            errors.append({
                "code": "INVALID_DEPENDS_ON",
                "task_key": tkey,
                "message": f"Node '{tkey}' depends_on must be a list of task_key strings.",
            })
            deps = []

        if tkey in deps:
            errors.append({
                "code": "SELF_DEPENDENCY",
                "task_key": tkey,
                "message": f"Node '{tkey}' cannot depend on itself.",
            })

        inputs = item.get("inputs") if isinstance(item.get("inputs"), dict) else {}
        nodes_by_key[tkey] = {
            "task_key": tkey,
            "block_id": block_id,
            "title": str(item.get("title") or STEP_BLOCK_REGISTRY[block_id].title).strip()[:200],
            "purpose": str(item.get("purpose") or item.get("description") or STEP_BLOCK_REGISTRY[block_id].description).strip()[:600],
            "depends_on": list(dict.fromkeys(deps)),
            "inputs": dict(inputs),
            "expected_output": str(
                item.get("expected_output")
                or f"{tkey}.{STEP_BLOCK_REGISTRY[block_id].default_output_ext}"
            ).strip()[:160],
            "require_approval": bool(item.get("require_approval", False)),
        }
        deps_map[tkey] = nodes_by_key[tkey]["depends_on"]

    # Validate dependency existence & acyclicity
    for tkey, deps in deps_map.items():
        for dep in deps:
            if dep not in nodes_by_key:
                errors.append({
                    "code": "UNKNOWN_DEPENDENCY",
                    "task_key": tkey,
                    "dependency": dep,
                    "message": f"Node '{tkey}' depends on non-existent task_key '{dep}'.",
                })

    cycle_keys = task_graph.detect_cycle(deps_map) if nodes_by_key else None
    if cycle_keys:
        errors.append({
            "code": "DAG_CYCLE_DETECTED",
            "cycle_nodes": cycle_keys,
            "message": f"Cycle detected in compositional DAG across nodes: {', '.join(cycle_keys)}.",
        })

    topo_keys: List[str] = []
    if not errors and nodes_by_key:
        topo_keys = task_graph.topo_order(deps_map)
    else:
        topo_keys = list(nodes_by_key.keys())

    # Type-check ports, required inputs, `$ref:` bindings, web policy, and autonomy tiers
    compiled_nodes: List[Dict[str, Any]] = []
    for tkey in topo_keys:
        node = nodes_by_key[tkey]
        spec = STEP_BLOCK_REGISTRY[node["block_id"]]
        inputs = node["inputs"]
        deps = node["depends_on"]

        # 1. Check required inputs
        for req_in in spec.required_inputs:
            if req_in not in inputs or inputs[req_in] is None or (isinstance(inputs[req_in], str) and not inputs[req_in].strip()):
                errors.append({
                    "code": "MISSING_REQUIRED_INPUT",
                    "task_key": tkey,
                    "block_id": spec.block_id,
                    "input_key": req_in,
                    "message": f"Node '{tkey}' ({spec.block_id}) is missing required input '{req_in}'.",
                })

        # 2. Check `$ref:` bindings & port compatibility
        ref_deps = extract_ref_dependencies(inputs)
        for ref_key, ref_field in ref_deps:
            if ref_key not in nodes_by_key:
                errors.append({
                    "code": "UNRESOLVED_REF_TARGET",
                    "task_key": tkey,
                    "ref_task_key": ref_key,
                    "message": f"Node '{tkey}' references '$ref:{ref_key}', which does not exist in the DAG.",
                })
                continue
            if ref_key not in deps:
                errors.append({
                    "code": "UNDECLARED_REF_DEPENDENCY",
                    "task_key": tkey,
                    "ref_task_key": ref_key,
                    "message": f"Node '{tkey}' binds '$ref:{ref_key}' in inputs without declaring '{ref_key}' in depends_on.",
                })
                continue
            up_spec = STEP_BLOCK_REGISTRY[nodes_by_key[ref_key]["block_id"]]
            if "*" not in spec.accepted_input_ports and up_spec.output_port_type not in spec.accepted_input_ports:
                errors.append({
                    "code": "PORT_TYPE_MISMATCH",
                    "task_key": tkey,
                    "upstream_task_key": ref_key,
                    "upstream_port": up_spec.output_port_type,
                    "accepted_ports": list(spec.accepted_input_ports),
                    "message": (
                        f"Port type mismatch on edge '{ref_key}' ({up_spec.output_port_type}) -> "
                        f"'{tkey}' ({spec.block_id} accepts {list(spec.accepted_input_ports)})."
                    ),
                })

        # Even without `$ref:`, if a block has restricted `accepted_input_ports` (not `*`),
        # verify at least one declared upstream dependency emits an accepted port type!
        if "*" not in spec.accepted_input_ports and deps:
            valid_up_ports = [
                STEP_BLOCK_REGISTRY[nodes_by_key[d]["block_id"]].output_port_type
                for d in deps
                if d in nodes_by_key
            ]
            if valid_up_ports and not any(p in spec.accepted_input_ports for p in valid_up_ports):
                errors.append({
                    "code": "PORT_TYPE_MISMATCH",
                    "task_key": tkey,
                    "upstream_ports": valid_up_ports,
                    "accepted_ports": list(spec.accepted_input_ports),
                    "message": (
                        f"Node '{tkey}' ({spec.block_id}) accepts {list(spec.accepted_input_ports)}, "
                        f"but upstream dependencies emit {valid_up_ports}."
                    ),
                })

        # 3. Web policy check
        if spec.category == "internet":
            if not allow_web_access:
                errors.append({
                    "code": "WEB_ACCESS_DISABLED",
                    "task_key": tkey,
                    "block_id": spec.block_id,
                    "message": f"Node '{tkey}' uses internet block '{spec.block_id}', but web access is disabled for this Work session.",
                })
            if spec.block_id == "web_retrieve_snapshot" and isinstance(inputs.get("url"), str) and not inputs["url"].startswith("$ref:"):
                from urllib.parse import urlparse
                parsed_u = urlparse(inputs["url"].strip())
                if parsed_u.scheme.lower() != "https":
                    errors.append({
                        "code": "HTTPS_REQUIRED",
                        "task_key": tkey,
                        "url": inputs["url"],
                        "message": f"Node '{tkey}' URL '{inputs['url']}' must use https://.",
                    })
                elif domain_allowlist:
                    host = (parsed_u.hostname or "").lower()
                    if not any(host == d or host.endswith("." + d) for d in domain_allowlist):
                        errors.append({
                            "code": "DOMAIN_NOT_ALLOWLISTED",
                            "task_key": tkey,
                            "url": inputs["url"],
                            "message": f"Host '{host}' is not in session allowed_domains {domain_allowlist}.",
                        })

        # 4. Tiered Autonomy Classification
        eff_tier = spec.base_autonomy_tier
        tier_reason = f"Base tier {spec.base_autonomy_tier} for block '{spec.block_id}'."
        if spec.block_id == "workspace_write_file":
            eff_tier, tier_reason = _check_workspace_lease_for_write(inputs, leases)
        elif spec.block_id == "apply_verified_multifile_bundle":
            active_rw = [
                l for l in leases
                if int(l.get("active", 1)) == 1 and str(l.get("access_mode")) == "read_write"
            ]
            if active_rw:
                eff_tier = 1
                tier_reason = f"Multi-file mutation-gated apply inside read_write workspace lease '{active_rw[0].get('root_path')}'."
            else:
                eff_tier = 2
                tier_reason = "Multi-file workspace apply has no active read_write workspace lease; Tier-2 human approval required."
        elif spec.block_id == "run_bounded_command":
            argv_in = inputs.get("argv")
            if extract_ref_dependencies(argv_in):
                eff_tier = 2
                tier_reason = "Dynamic '$ref:' command argv cannot be statically allowlisted; Tier-2 approval required."
            else:
                cmd_tier, cmd_reason = classify_command_autonomy_tier(argv_in if isinstance(argv_in, list) else [])
                if cmd_tier == 1 and not any(int(l.get("active", 1)) == 1 for l in leases):
                    eff_tier = 2
                    tier_reason = "Bounded command has no active workspace lease directory; Tier-2 approval required."
                else:
                    eff_tier, tier_reason = cmd_tier, cmd_reason

        if node["require_approval"]:
            eff_tier = 2
            tier_reason = "Node explicitly flagged require_approval=True."

        # Determine whether human approval is required before executing this node:
        # - Any effective Tier-2 action ALWAYS requires explicit human approval (even if session_autonomy_tier == 2).
        # - Any effective Tier-1 action requires human approval when session_autonomy_tier == 0 (Read/Observe-Only mode).
        requires_approval = (eff_tier >= 2) or (eff_tier > int(session_autonomy_tier))
        if requires_approval and eff_tier == 1 and int(session_autonomy_tier) == 0:
            tier_reason = f"Session is in Tier-0 (Read-Only) autonomy; Tier-1 action requires approval ({tier_reason})"

        compiled_nodes.append({
            **node,
            "category": spec.category,
            "accepted_input_ports": list(spec.accepted_input_ports),
            "output_port_type": spec.output_port_type,
            "selected_tool": spec.selected_tool,
            "verifier_id": spec.verifier_id,
            "verification_method": spec.verification_method,
            "authority_scope": spec.authority_scope,
            "permitted_effects": list(spec.permitted_effects),
            "effective_autonomy_tier": eff_tier,
            "requires_human_approval": requires_approval,
            "autonomy_reason": tier_reason,
            "dataflow_refs": [{"upstream_task_key": rk, "field": rf} for rk, rf in ref_deps],
        })

    is_valid = len(errors) == 0
    return {
        "valid": is_valid,
        "schema": DAG_SCHEMA,
        "goal": str(raw_dag.get("goal") or raw_dag.get("objective") or "").strip()[:1000],
        "errors": errors,
        "warnings": warnings,
        "node_count": len(compiled_nodes),
        "topological_order": topo_keys if is_valid else [],
        "approval_gated_task_keys": [n["task_key"] for n in compiled_nodes if n["requires_human_approval"]],
        "compiled_nodes": compiled_nodes if is_valid else [],
    }


def synthesize_heuristic_compositional_dag(
    objective: str,
    *,
    workspace_leases: Optional[Sequence[Dict[str, Any]]] = None,
    watched_urls: Optional[Sequence[str]] = None,
    structured_inputs: Optional[Dict[str, Any]] = None,
    attached_files: Optional[Sequence[Dict[str, Any]]] = None,
    allow_web_access: bool = True,
) -> Dict[str, Any]:
    """Deterministic multi-domain DAG composer from objective, leased workspaces, URLs, uploaded files, and structured payloads.

    Produces a valid typed DAG combining workspace inspection, multi-format file reading & comparison, web snapshot retrieval,
    structured extraction/analysis, financial/option evaluation, bounded test checks, and citation-backed deliverable synthesis.
    """
    obj_low = (objective or "").lower()
    leases = [l for l in (workspace_leases or []) if int(l.get("active", 1)) == 1]
    urls = [str(u).strip() for u in (watched_urls or []) if str(u).strip().startswith("https://")]
    files_list = [f for f in (attached_files or []) if isinstance(f, dict) and f.get("id")]
    s_in = dict(structured_inputs or {})

    nodes: List[Dict[str, Any]] = []
    upstream_for_synthesis: List[str] = []

    # 0. Uploaded Multi-Format File Reading, Tabular Analysis & Multi-File Comparison
    read_file_keys: List[str] = []
    first_numeric_tabular_step: Optional[Tuple[str, str, Optional[str]]] = None
    for idx, fmeta in enumerate(files_list[:6], start=1):
        tkey = f"step_read_uploaded_file_{idx}"
        fname = str(fmeta.get("original_filename") or fmeta["id"])
        fmt = str(fmeta.get("detected_format") or "file")
        nodes.append({
            "task_key": tkey,
            "block_id": "read_ingested_file",
            "title": f"Read Uploaded File: {fname[:80]}",
            "purpose": f"Load structured sections, tables, and provenance from uploaded {fmt} file '{fname}'.",
            "depends_on": [],
            "inputs": {"file_id": str(fmeta["id"])},
            "expected_output": f"ingested_file_{idx}.json",
        })
        read_file_keys.append(tkey)
        upstream_for_synthesis.append(tkey)

        if first_numeric_tabular_step is None and (fmeta.get("tables") or []):
            t0 = fmeta["tables"][0]
            nsum = t0.get("numeric_summary") or {}
            cols = t0.get("columns") or []
            if nsum and int(t0.get("row_count") or 0) >= 1:
                val_col = str(s_in.get("value_field") or next(iter(nsum.keys())))
                non_num_cols = [c for c in cols if c not in nsum]
                grp_col = s_in.get("group_by") or (non_num_cols[0] if non_num_cols else None)
                first_numeric_tabular_step = (tkey, val_col, grp_col)

    if first_numeric_tabular_step is not None and not s_in.get("dataset_rows"):
        up_key, val_col, grp_col = first_numeric_tabular_step
        nodes.append({
            "task_key": "step_analyze_uploaded_table",
            "block_id": "analyze_tabular_dataset",
            "title": f"Analyze Uploaded Dataset ({val_col})",
            "purpose": f"Compute exact Decimal aggregations, group totals, and anomaly checks on '{val_col}'.",
            "depends_on": [up_key],
            "inputs": {
                "rows": f"$ref:{up_key}.rows",
                "group_by": grp_col,
                "value_field": val_col,
            },
            "expected_output": "uploaded_dataset_analysis.json",
        })
        upstream_for_synthesis.append("step_analyze_uploaded_table")

    if len(files_list) >= 2:
        nodes.append({
            "task_key": "step_compare_uploaded_files",
            "block_id": "compare_ingested_files",
            "title": f"Compare {len(files_list[:6])} Uploaded Files",
            "purpose": "Deterministically compare schemas, numeric column deltas, keyed rows, and prose sections across uploaded files.",
            "depends_on": list(read_file_keys),
            "inputs": {
                "file_ids": [str(f["id"]) for f in files_list[:6]],
                "focus_prompt": objective[:400],
                "use_gpu_reasoning": bool(s_in.get("use_model_synthesis", False)),
            },
            "expected_output": "uploaded_files_comparison.json",
        })
        upstream_for_synthesis.append("step_compare_uploaded_files")

    # 1. Workspace inspection & file read steps if a local folder lease is attached
    if leases:
        nodes.append({
            "task_key": "step_inspect_workspace",
            "block_id": "workspace_inspect",
            "title": "Inspect Leased Local Workspace",
            "purpose": f"Inventory files and SHA-256 baseline inside leased workspace '{leases[0].get('root_path')}'.",
            "depends_on": [],
            "inputs": {"workspace_path": str(leases[0].get("root_path"))},
            "expected_output": "workspace_inventory.json",
        })
        upstream_for_synthesis.append("step_inspect_workspace")

        if s_in.get("target_rel_path"):
            nodes.append({
                "task_key": "step_read_target_file",
                "block_id": "workspace_read_file",
                "title": f"Read {s_in['target_rel_path']}",
                "purpose": f"Read and sanitize target workspace file '{s_in['target_rel_path']}'.",
                "depends_on": ["step_inspect_workspace"],
                "inputs": {
                    "workspace_path": str(leases[0].get("root_path")),
                    "rel_path": str(s_in["target_rel_path"]),
                },
                "expected_output": "target_file_snapshot.json",
            })
            upstream_for_synthesis.append("step_read_target_file")

    # 2. Web retrieval steps for any attached HTTPS URLs
    if allow_web_access and urls:
        for idx, u in enumerate(urls[:4], start=1):
            tkey = f"step_fetch_web_{idx}"
            nodes.append({
                "task_key": tkey,
                "block_id": "web_retrieve_snapshot",
                "title": f"Fetch HTTPS Source #{idx}",
                "purpose": f"Retrieve SSRF-pinned snapshot and clean text from {u}.",
                "depends_on": [],
                "inputs": {"url": u},
                "expected_output": f"web_snapshot_{idx}.json",
            })
            upstream_for_synthesis.append(tkey)
    elif allow_web_access and any(k in obj_low for k in ("search the web", "research online", "internet", "look up")):
        nodes.append({
            "task_key": "step_search_sources",
            "block_id": "web_search_discovery",
            "title": "Search Web & Epistemic Sources",
            "purpose": f"Search sources for objective: {objective[:180]}",
            "depends_on": [],
            "inputs": {"queries": [objective[:160]], "include_web": True},
            "expected_output": "search_discovery.json",
        })
        upstream_for_synthesis.append("step_search_sources")

    # 3. Structured Table Extraction -> Dataset Analysis pipeline
    if s_in.get("dataset_rows"):
        nodes.append({
            "task_key": "step_analyze_dataset",
            "block_id": "analyze_tabular_dataset",
            "title": "Analyze Structured Dataset",
            "purpose": "Compute exact Decimal aggregations, group totals, and anomaly checks over dataset rows.",
            "depends_on": [],
            "inputs": {
                "rows": s_in["dataset_rows"],
                "group_by": s_in.get("group_by"),
                "value_field": s_in.get("value_field") or "amount",
            },
            "expected_output": "dataset_analysis.json",
        })
        upstream_for_synthesis.append("step_analyze_dataset")
    elif s_in.get("extract_table_from_file") and "step_read_target_file" in upstream_for_synthesis:
        nodes.append({
            "task_key": "step_extract_table",
            "block_id": "extract_structured_table",
            "title": "Extract Structured Table from File",
            "purpose": "Parse tabular records from the inspected workspace file.",
            "depends_on": ["step_read_target_file"],
            "inputs": {"source_text": "$ref:step_read_target_file.sanitized_text"},
            "expected_output": "extracted_table.json",
        })
        nodes.append({
            "task_key": "step_analyze_extracted_table",
            "block_id": "analyze_tabular_dataset",
            "title": "Analyze Extracted Table",
            "purpose": "Run Decimal group statistics and anomaly detection on extracted table rows.",
            "depends_on": ["step_extract_table"],
            "inputs": {
                "rows": "$ref:step_extract_table.rows",
                "group_by": s_in.get("group_by"),
                "value_field": s_in.get("value_field") or "amount",
            },
            "expected_output": "extracted_dataset_analysis.json",
        })
        upstream_for_synthesis.extend(["step_extract_table", "step_analyze_extracted_table"])

    # 4. Financial Ledger Reconciliation
    if isinstance(s_in.get("financial_ledger"), dict):
        nodes.append({
            "task_key": "step_reconcile_ledger",
            "block_id": "reconcile_financial_ledger",
            "title": "Reconcile Financial / Grant Ledger",
            "purpose": "Verify fund ceilings, line-item allocations, and match-share rules with exact Decimal arithmetic.",
            "depends_on": [],
            "inputs": {"payload": s_in["financial_ledger"]},
            "expected_output": "financial_reconciliation.json",
        })
        upstream_for_synthesis.append("step_reconcile_ledger")

    # 5. Supplier / Option Constraint Evaluation
    if isinstance(s_in.get("options"), list) and s_in["options"]:
        nodes.append({
            "task_key": "step_evaluate_options",
            "block_id": "evaluate_options_constraints",
            "title": "Evaluate Candidate Options Against Constraints",
            "purpose": "Resolve quote revisions and evaluate candidate options against budget and capability constraints.",
            "depends_on": [],
            "inputs": {
                "options": s_in["options"],
                "constraints": s_in.get("constraints") or {},
                "quantity": int(s_in.get("quantity") or 1),
            },
            "expected_output": "option_evaluation.json",
        })
        upstream_for_synthesis.append("step_evaluate_options")

    # 6. Optional bounded test run if requested on leased workspace
    if leases and (s_in.get("run_pytest") or "pytest" in obj_low or "run tests" in obj_low):
        nodes.append({
            "task_key": "step_run_workspace_tests",
            "block_id": "run_bounded_command",
            "title": "Run Bounded Pytest Verification",
            "purpose": "Execute pytest inside a Windows Job Object / Linux sandbox on the leased workspace.",
            "depends_on": ["step_inspect_workspace"],
            "inputs": {
                "workspace_path": str(leases[0].get("root_path")),
                "argv": ["python", "-m", "pytest", "-q"],
                "timeout_seconds": 20,
            },
            "expected_output": "test_execution_receipt.json",
        })
        upstream_for_synthesis.append("step_run_workspace_tests")

    # 7. Optional workspace output file write if requested
    if leases and s_in.get("write_output_rel_path") and s_in.get("write_output_content") is not None:
        nodes.append({
            "task_key": "step_write_workspace_file",
            "block_id": "workspace_write_file",
            "title": f"Write {s_in['write_output_rel_path']}",
            "purpose": f"Write snapshotted output file '{s_in['write_output_rel_path']}' inside leased workspace.",
            "depends_on": list(dict.fromkeys(upstream_for_synthesis[:1])),
            "inputs": {
                "workspace_path": str(leases[0].get("root_path")),
                "rel_path": str(s_in["write_output_rel_path"]),
                "content": str(s_in["write_output_content"]),
            },
            "expected_output": "workspace_write_receipt.json",
        })
        upstream_for_synthesis.append("step_write_workspace_file")

    # 8. Terminal Deliverable Synthesis Node (always ensures a clean verified report summarizing all stages)
    nodes.append({
        "task_key": "step_synthesize_deliverable",
        "block_id": "synthesize_verified_deliverable",
        "title": "Synthesize Verified Work Deliverable",
        "purpose": f"Compile verified stage findings, provenance hashes, and citations for: {objective[:200]}",
        "depends_on": list(dict.fromkeys(upstream_for_synthesis)),
        "inputs": {
            "title": f"Work Session Deliverable — {objective[:80]}",
            "use_model_synthesis": bool(s_in.get("use_model_synthesis", False)),
        },
        "expected_output": "work_session_deliverable.md",
    })

    return {
        "schema": DAG_SCHEMA,
        "goal": objective,
        "origin": "deterministic_composer",
        "nodes": nodes,
    }


def propose_compositional_dag(
    objective: str,
    *,
    explicit_dag: Optional[Dict[str, Any]] = None,
    workspace_leases: Optional[Sequence[Dict[str, Any]]] = None,
    watched_urls: Optional[Sequence[str]] = None,
    structured_inputs: Optional[Dict[str, Any]] = None,
    attached_files: Optional[Sequence[Dict[str, Any]]] = None,
    session_autonomy_tier: int = 1,
    allow_web_access: bool = True,
    allowed_domains: Optional[Sequence[str]] = None,
    max_dag_nodes: int = 16,
    use_model_planner: bool = False,
) -> Dict[str, Any]:
    """Propose and deterministically compile a compositional cross-domain DAG.

    - If `explicit_dag` is supplied, validates and compiles it directly (never silently replacing caller errors).
    - If `use_model_planner=True`, prompts the local planning model (`qwen2.5:3b`) with the typed block catalogue,
      validates via `compile_compositional_dag`, allows 1 bounded compiler-feedback repair turn, and falls back
      cleanly to `synthesize_heuristic_compositional_dag` if local inference is offline.
    """
    if explicit_dag is not None:
        compiled = compile_compositional_dag(
            explicit_dag,
            session_autonomy_tier=session_autonomy_tier,
            allow_web_access=allow_web_access,
            allowed_domains=allowed_domains,
            workspace_leases=workspace_leases,
            max_dag_nodes=max_dag_nodes,
        )
        compiled["proposal_origin"] = (
            str(explicit_dag.get("origin") or "explicit_dag")
            if isinstance(explicit_dag, dict)
            else "explicit_dag"
        )
        return compiled

    if use_model_planner:
        try:
            from app.services.inference import send_chat_completion_sync
            from qc_gpu_worker.schema_constraints import WORK_DAG_JSON_SCHEMA
            blocks_summary = [
                {
                    "block_id": b.block_id,
                    "accepted_input_ports": list(b.accepted_input_ports),
                    "output_port_type": b.output_port_type,
                    "required_inputs": list(b.required_inputs),
                }
                for b in STEP_BLOCK_REGISTRY.values()
                if allow_web_access or b.category != "internet"
            ]
            lease_roots = [str(l.get("root_path")) for l in (workspace_leases or []) if int(l.get("active", 1)) == 1]
            files_brief = [
                {"file_id": f.get("id"), "filename": f.get("original_filename"), "format": f.get("detected_format"), "table_count": f.get("table_count")}
                for f in (attached_files or [])
                if isinstance(f, dict) and f.get("id")
            ]
            sys_prompt = (
                "You are Qwen Collective's Compositional DAG Planner. Emit ONLY a valid JSON object matching:\n"
                '{"goal": "...", "nodes": [{"task_key": "step_...", "block_id": "...", "title": "...", '
                '"purpose": "...", "depends_on": [], "inputs": {}}]}\n'
                f"Available typed blocks: {json.dumps(blocks_summary)}\n"
                f"Leased workspaces: {json.dumps(lease_roots)}\n"
                f"Attached HTTPS URLs: {json.dumps(list(watched_urls or []))}\n"
                f"Uploaded ingested files: {json.dumps(files_brief)}\n"
                "Rules: task_key must match ^[a-z][a-z0-9_]{0,39}$. Every $ref:<task_key>.<field> in inputs must list <task_key> in depends_on."
            )
            messages = [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": f"Compose a minimal verified DAG for objective:\n{objective}"},
            ]
            for attempt in range(2):
                resp = send_chat_completion_sync(
                    messages,
                    temperature=0.1,
                    max_tokens=1400,
                    json_schema=WORK_DAG_JSON_SCHEMA,
                )
                if not resp.get("success"):
                    break
                raw_txt = str(resp.get("content") or "").strip()
                fenced = re.findall(r"```(?:json)?\s*([\s\S]*?)```", raw_txt, re.I)
                cand_txt = fenced[0].strip() if fenced else raw_txt
                parsed = json.loads(cand_txt)
                compiled = compile_compositional_dag(
                    parsed,
                    session_autonomy_tier=session_autonomy_tier,
                    allow_web_access=allow_web_access,
                    allowed_domains=allowed_domains,
                    workspace_leases=workspace_leases,
                    max_dag_nodes=max_dag_nodes,
                )
                if compiled["valid"]:
                    compiled["proposal_origin"] = "model_planner" if attempt == 0 else "model_planner_repaired"
                    return compiled
                messages.append({"role": "assistant", "content": cand_txt})
                messages.append({
                    "role": "user",
                    "content": f"Controller DAG compiler rejected your graph with errors: {json.dumps(compiled['errors'])}. Emit corrected JSON only.",
                })
        except Exception as exc:
            logger.info("Model DAG planner unavailable or invalid (%s); using deterministic composer.", exc)

    heuristic_dag = synthesize_heuristic_compositional_dag(
        objective,
        workspace_leases=workspace_leases,
        watched_urls=watched_urls,
        structured_inputs=structured_inputs,
        attached_files=attached_files,
        allow_web_access=allow_web_access,
    )
    compiled = compile_compositional_dag(
        heuristic_dag,
        session_autonomy_tier=session_autonomy_tier,
        allow_web_access=allow_web_access,
        allowed_domains=allowed_domains,
        workspace_leases=workspace_leases,
        max_dag_nodes=max_dag_nodes,
    )
    compiled["proposal_origin"] = "deterministic_composer"
    return compiled
