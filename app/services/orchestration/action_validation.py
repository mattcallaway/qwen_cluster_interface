"""Constraint Extraction & Trusted Controller Action Validation Gate (DELIB-011).

Validates every proposed action (whether from deterministic template, explicit caller contract,
or model proposal) against registered tool schemas, authority keys, side-effect permissions,
requirement revisions, dependency readiness, retry budgets, and workspace path confinement.
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional

from app.services.orchestration import intake as intake_mod, tool_catalogue
from app.services.orchestration.repair_policy import (
    strip_private_chain_of_thought,
    summarize_operational_decision,
)

FORBIDDEN_PROPOSAL_AUTHORITY_KEYS = frozenset({
    "verified",
    "validation_state",
    "verification_status",
    "trusted_receipt",
    "bypass_permissions",
    "auto_approve",
    "override_verifier_id",
    "override_permitted_effects",
    "force_publish",
    "override_skill_id",
    "grant_skill_authority",
    "skill_authority",
})


def extract_constraints_from_ledger(ledger: intake_mod.DurableRequirementLedger) -> Dict[str, Any]:
    """Extract structured constraint parameters from active requirement ledger items across domains."""
    max_budget: Optional[str] = None
    max_delivery_days: Optional[int] = None
    required_capabilities: List[str] = []
    required_dependencies: List[str] = []
    excluded_suppliers: List[str] = []
    ranking_preference = "lowest_cost"
    quantity = 10
    target_file: Optional[str] = None
    target_files: List[str] = []
    public_test_rel_path: Optional[str] = None
    min_free_reserve: Optional[int] = None
    allow_expired_batches: Optional[bool] = None
    require_positive_order_qty: bool = True

    for item in ledger.items:
        if item.status != "active":
            continue
        txt = item.statement
        low = txt.lower()

        q_m = re.search(r"\b(?:for|quantity[:\s]+)\s*(\d+)\s+units?\b", low)
        if q_m:
            quantity = int(q_m.group(1))

        if "budget" in low or "ceiling" in low or "stay under" in low or ("max" in low and "$" in txt):
            b_m = re.search(r"\$\s*([0-9,]+(?:\.\d{1,2})?)", txt)
            if b_m:
                max_budget = b_m.group(1).replace(",", "")

        if "delivery" in low or "lead time" in low:
            d_m = re.search(r"(\d+)\s*days?", low)
            if d_m:
                max_delivery_days = int(d_m.group(1))

        if "required capabilities:" in low:
            after = txt.split(":", 1)[1]
            for cap in after.split(","):
                c_clean = cap.strip().strip(".")
                if c_clean and c_clean not in required_capabilities:
                    required_capabilities.append(c_clean)
        elif "must support sso" in low and "sso" not in required_capabilities:
            required_capabilities.append("sso")

        if "required dependencies:" in low:
            after = txt.split(":", 1)[1]
            for dep in after.split(","):
                d_clean = dep.strip().strip(".")
                if d_clean and d_clean not in required_dependencies:
                    required_dependencies.append(d_clean)

        if item.kind == intake_mod.RequirementKind.EXCLUSION or "exclude" in low:
            for sup_m in re.findall(r"\b(SUP-[A-Z0-9_-]+)\b", txt):
                if sup_m not in excluded_suppliers:
                    excluded_suppliers.append(sup_m)

        if "fastest_delivery" in low or "fastest delivery" in low:
            ranking_preference = "fastest_delivery"
        elif "lowest_cost" in low or "lowest cost" in low:
            ranking_preference = "lowest_cost"

        tfs_m = re.search(r"\btarget[_\s]+(?:files|modules)[:\s]+([A-Za-z0-9_.,/\s-]+)", txt, re.I)
        if tfs_m:
            for cand_tf in re.findall(r"[A-Za-z0-9_./-]+\.py", tfs_m.group(1)):
                if cand_tf not in target_files:
                    target_files.append(cand_tf)
        tf_m = re.search(r"\btarget[_\s]+(?:file|module)[:\s]+([A-Za-z0-9_./-]+\.py)\b", txt, re.I)
        if tf_m:
            tf_val = tf_m.group(1).strip()
            target_file = tf_val
            if tf_val not in target_files:
                target_files.append(tf_val)
        pt_m = re.search(r"\bpublic[_\s]+tests?[:\s]+([A-Za-z0-9_./-]+\.py)\b", txt, re.I)
        if pt_m:
            public_test_rel_path = pt_m.group(1).strip()
        res_m = re.search(r"\bsafety[_\s]+reserve[:\s]+(\d+)\b", low)
        if res_m:
            min_free_reserve = int(res_m.group(1))
        if "never allocate expired" in low or "exclude expired" in low:
            allow_expired_batches = False

    out: Dict[str, Any] = {
        "ranking_preference": ranking_preference,
        "quantity": quantity,
    }
    if max_budget is not None:
        out["max_budget"] = max_budget
    if max_delivery_days is not None:
        out["max_delivery_days"] = max_delivery_days
    if required_capabilities:
        out["required_capabilities"] = required_capabilities
    if required_dependencies:
        out["required_dependencies"] = required_dependencies
    if excluded_suppliers:
        out["excluded_suppliers"] = excluded_suppliers
        out["excluded_vendors"] = excluded_suppliers
    if target_file:
        out["target_file"] = target_file
    if target_files:
        out["target_files"] = target_files
        if not target_file:
            out["target_file"] = target_files[0]
    if public_test_rel_path:
        out["public_test_rel_path"] = public_test_rel_path
    if min_free_reserve is not None:
        out["min_free_reserve"] = min_free_reserve
    if allow_expired_batches is not None:
        out["allow_expired_batches"] = allow_expired_batches
    if require_positive_order_qty:
        out["require_positive_order_qty"] = True
    return out


def validate_proposed_action(
    project_id: str,
    contract: Dict[str, Any],
    proposed_action: Dict[str, Any],
    *,
    current_requirement_revision: Optional[int] = None,
    all_contracts_by_key: Optional[Dict[str, Dict[str, Any]]] = None,
    dispatch_already_checked: bool = False,
) -> Dict[str, Any]:
    """Trusted controller validation gate for any model-proposed or coordinator-proposed action."""
    from app.services.orchestration import working_memory as wm

    if not dispatch_already_checked and wm.is_project_dispatch_stopped(project_id):
        return {
            "valid": False,
            "error_class": "dispatch_stopped",
            "reason": f"Project '{project_id}' dispatch is stopped.",
        }

    present_forbidden = sorted(set(proposed_action.keys()) & FORBIDDEN_PROPOSAL_AUTHORITY_KEYS)
    if present_forbidden:
        return {
            "valid": False,
            "error_class": "authority_escalation_rejected",
            "reason": f"Proposed action contains forbidden authority/verification override fields: {present_forbidden}",
        }

    if current_requirement_revision is not None:
        bound_rev = int(contract.get("bound_requirement_revision") or 1)
        if bound_rev != int(current_requirement_revision):
            return {
                "valid": False,
                "error_class": "stale_requirement_revision",
                "reason": f"Contract bound_requirement_revision={bound_rev} does not match current revision={current_requirement_revision}",
            }

    if all_contracts_by_key is not None:
        unmet = [
            dep for dep in (contract.get("depends_on_task_keys") or [])
            if all_contracts_by_key.get(dep, {}).get("status") != "verified"
        ]
        if unmet:
            return {
                "valid": False,
                "error_class": "unmet_task_dependencies",
                "reason": f"Cannot execute '{contract.get('task_key')}': upstream dependencies not verified: {unmet}",
            }

    attempt_count = int(contract.get("attempts_used") or contract.get("attempt_count") or 0)
    max_attempts = int(contract.get("max_retries") or contract.get("max_attempts") or 2)
    if attempt_count >= max_attempts:
        return {
            "valid": False,
            "error_class": "task_retry_budget_exhausted",
            "reason": f"Task '{contract.get('task_key')}' exhausted retry budget ({attempt_count}/{max_attempts}).",
        }

    tool_id = str(
        proposed_action.get("selected_tool")
        or proposed_action.get("tool_id")
        or contract.get("selected_tool")
        or ""
    ).strip()
    if not tool_id:
        return {
            "valid": False,
            "error_class": "missing_tool_id",
            "reason": "Proposed action must specify a registered tool_id.",
        }

    spec = tool_catalogue.GLOBAL_TOOL_CATALOGUE.get_tool(tool_id)
    if spec is None:
        return {
            "valid": False,
            "error_class": "unregistered_tool",
            "reason": f"Tool '{tool_id}' is not registered in GLOBAL_TOOL_CATALOGUE.",
        }

    permitted_effects = set(contract.get("permitted_effects") or ["read_only", "write_project_artifact"])
    required_effects = set(spec.required_effects)
    missing_effects = sorted(required_effects - permitted_effects)
    if missing_effects:
        return {
            "valid": False,
            "error_class": "permission_denied",
            "reason": (
                f"Tool '{tool_id}' requires effects {missing_effects} which are not permitted by contract "
                f"'{contract.get('task_key')}' (permitted={sorted(permitted_effects)})."
            ),
        }

    raw_args = proposed_action.get("arguments")
    if not isinstance(raw_args, dict):
        return {
            "valid": False,
            "error_class": "invalid_arguments_schema",
            "reason": "Proposed action 'arguments' must be a JSON object/dict.",
        }

    _DOMAIN_INPUT_BOUND_TOOLS = {
        "resolve_quote_revisions",
        "compare_options_against_constraints",
        "create_or_revise_artifact",
        "analyze_structured_dataset",
        "decimal_calculate_and_reconcile",
        "search_and_retrieve_sources",
        "verify_web_application_behavior",
        "inspect_repository_workspace",
        "apply_and_verify_repository_patch",
    }
    origin_str = str(proposed_action.get("action_origin") or "")
    is_template_proposal = len(raw_args) == 0 and (
        origin_str in ("template", "caller_supplied_contract")
        or (origin_str == "model_proposal" and tool_id in _DOMAIN_INPUT_BOUND_TOOLS)
    )
    schema_chk = tool_catalogue.GLOBAL_TOOL_CATALOGUE.validate_tool_arguments(
        tool_id,
        raw_args,
        allow_template_empty=is_template_proposal,
    )
    if not schema_chk["valid"]:
        return {
            "valid": False,
            "error_class": schema_chk["error_class"],
            "reason": schema_chk["reason"],
        }

    if "target_file" in raw_args:
        tf = str(raw_args.get("target_file") or "")
        if ".." in tf or tf.startswith("/") or tf.startswith("\\") or ":" in tf:
            return {
                "valid": False,
                "error_class": "workspace_escape_rejected",
                "reason": f"Target file '{tf}' violates workspace path confinement.",
            }

    return {
        "valid": True,
        "selected_tool": tool_id,
        "tool_spec": spec.to_dict(),
        "validated_arguments": dict(raw_args),
        "verifier_id": contract.get("verifier_id") or "",
        "verification_method": contract.get("verification_method") or "independent_acceptance_verifier",
        "authority_scope": contract.get("authority_scope") or "controller_validated",
        "permitted_effects": sorted(permitted_effects),
    }


def parse_and_validate_model_action_proposal(
    raw_model_text: str,
    *,
    project_id: str,
    contract: Dict[str, Any],
    gen_tokens: Optional[int] = None,
    num_predict: Optional[int] = None,
    current_requirement_revision: Optional[int] = None,
    all_contracts_by_key: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Parse structured JSON action proposal from model output, detect truncation, strip CoT, and validate via controller gate."""
    from app.services.orchestration.worker_inference import detect_generation_truncation

    cleaned = strip_private_chain_of_thought(raw_model_text)
    trunc = detect_generation_truncation(cleaned, gen_tokens=gen_tokens, num_predict=num_predict, expected_format="json")
    if trunc["truncated"]:
        return {
            "valid": False,
            "error_class": "truncated_model_output",
            "reason": trunc["reason"],
            "sanitized_raw": cleaned[:300],
        }

    json_str = cleaned
    fence_m = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned, re.I)
    if fence_m:
        json_str = fence_m.group(1).strip()

    try:
        parsed = json.loads(json_str)
    except ValueError as exc:
        return {
            "valid": False,
            "error_class": "malformed_json_output",
            "reason": f"Invalid JSON in model action proposal: {exc}",
            "sanitized_raw": cleaned[:300],
        }

    if not isinstance(parsed, dict):
        return {
            "valid": False,
            "error_class": "malformed_json_output",
            "reason": "Model action proposal root must be a JSON object.",
        }

    val_res = validate_proposed_action(
        project_id,
        contract,
        parsed,
        current_requirement_revision=current_requirement_revision,
        all_contracts_by_key=all_contracts_by_key,
    )
    if not val_res["valid"]:
        return val_res

    decision_summary = summarize_operational_decision(
        task_key=contract["task_key"],
        selected_tool=val_res["selected_tool"],
        verification_method=val_res["verification_method"],
        rationale=str(parsed.get("decision_summary") or parsed.get("rationale") or contract["purpose"]),
        escalation_step=int(contract.get("escalation_step") or 1),
    )
    return {
        **val_res,
        "decision_summary": decision_summary,
    }


def prepare_step_action_proposal(
    project_id: str,
    next_tc: Dict[str, Any],
    *,
    revision_number: int,
    model_selected_override: Optional[Dict[str, Any]],
    tool_selection_stats: Dict[str, Any],
) -> tuple[str, Dict[str, Any], Dict[str, Any]]:
    """Normalize step arguments, record `action_origin` counters, and build the controller validation proposal."""
    tkey = str(next_tc["task_key"])
    raw_val_args = dict(next_tc.get("validated_arguments") or {})
    action_origin = str(raw_val_args.pop("action_origin", "template") or "template")
    raw_val_args.pop("rebind_scope", None)
    if model_selected_override is not None:
        action_origin = "model_proposal"
        if model_selected_override.get("validated_arguments"):
            raw_val_args.update(model_selected_override["validated_arguments"])
    if action_origin not in tool_selection_stats["action_origin_counts"]:
        action_origin = "template"
    tool_selection_stats["action_origin_counts"][action_origin] += 1
    if next_tc.get("selected_tool") == "search_and_retrieve_sources" and raw_val_args and "project_id" not in raw_val_args:
        raw_val_args["project_id"] = project_id

    proposed_action = {
        "selected_tool": (model_selected_override or {}).get("selected_tool") or next_tc.get("selected_tool"),
        "arguments": raw_val_args,
        "action_origin": action_origin,
        "decision_summary": (
            (model_selected_override or {}).get("decision_summary")
            or f"Execute contract '{tkey}' via tool '{next_tc.get('selected_tool')}' (origin={action_origin}) under revision {revision_number}."
        ),
    }
    tool_selection_stats["total_proposals"] += 1
    return action_origin, raw_val_args, proposed_action
