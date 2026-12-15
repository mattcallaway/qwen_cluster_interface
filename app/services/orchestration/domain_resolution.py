"""Token-Bounded Project Domain Resolution & Requirement-Rebinding Policy (DELIB-009).

Eliminates raw substring collisions (such as `"dispatch"` matching `"patch"` or `"bug habitat"`
matching `"bug"` without software context), removes benchmark-specific filename triggers,
prioritizes existing registered contracts and active non-superseded domain inputs, and supports
multi-domain compositional deliberation (`composite_deliberation`).
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

from app.database import get_db_connection
from app.services.orchestration import intake as intake_mod
from app.services.orchestration.common import jload

VERIFIER_TO_DOMAIN: Dict[str, str] = {
    "verifier:repo_inspection_and_reproduction_v1": "repository_bugfix",
    "verifier:protected_repo_bugfix_v1": "repository_bugfix",
    "verifier:repo_change_summary_v1": "repository_bugfix",
    "verifier:financial_reconciliation_v1": "financial_reconciliation",
    "verifier:structured_data_analysis_v1": "structured_data_analysis",
    "verifier:web_app_verification_v1": "web_app_verification",
    "verifier:research_synthesis_v1": "research_synthesis",
    "verifier:quote_reconciliation_v1": "supplier_option_evaluation",
    "verifier:option_constraint_comparison_v1": "supplier_option_evaluation",
    "verifier:grounded_recommendation_memo_v1": "supplier_option_evaluation",
}

_SOFTWARE_CONTEXT_RE = re.compile(
    r"\b(?:python|pytest|code|codebase|module|modules|package|function|functions|class|classes|"
    r"method|methods|repo|repository|script|scripts|unit\s+tests?|test\s+suite|holdout|syntax|"
    r"traceback|exception|compile|workspace|git|diff)\b"
    r"|\b[A-Za-z0-9_]+\.(?:py|js|ts|tsx|rs|go|java|c|cpp)\b",
    re.IGNORECASE,
)

_STRONG_REPO_RE = re.compile(
    r"\b(?:repository|pytest|unit\s+tests?|test\s+suite|holdout|codebase|traceback)\b"
    r"|\b[A-Za-z0-9_]+\.py\b",
    re.IGNORECASE,
)

_REPO_DEFECT_WORD_RE = re.compile(
    r"\b(?:patch|patches|bug|bugs|bugfix|defect|defects|regression|regressions)\b",
    re.IGNORECASE,
)

_DOMAIN_PATTERNS: Sequence[Tuple[str, re.Pattern[str]]] = (
    (
        "financial_reconciliation",
        re.compile(
            r"\b(?:financial_reconciliation|reconcile\s+grant|grant\s+budget|match_rate|"
            r"match_deficits|funding_gap|financial\s+ledger|budget\s+reconciliation)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "structured_data_analysis",
        re.compile(
            r"\b(?:structured\s+dataset|dataset_analysis|z-score|anomal(?:y|ies)|"
            r"sensor\s+readings?|tabular\s+data|analyze\s+(?:custom\s+|structured\s+|tabular\s+)?dataset)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "web_app_verification",
        re.compile(
            r"\b(?:verify\s+web\s+application|web_app_verification|dom\s+elements?|"
            r"interactive\s+js|html\s+dom|web\s+app(?:lication)?\s+bundle)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "research_synthesis",
        re.compile(
            r"\b(?:search\s+and\s+retrieve|research_synthesis|rfc\s*\d+|source\s+snapshots?|"
            r"cite\s+sources?|research|synthesize\s+findings)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "supplier_option_evaluation",
        re.compile(
            r"\b(?:suppliers?|vendors?|quotes?|procurement)\b",
            re.IGNORECASE,
        ),
    ),
)


def detect_matched_domains_from_text(text: str) -> List[str]:
    """Return ordered list of distinct deliberation domains matched using whole-token boundaries."""
    clean = str(text or "")
    matched: List[str] = []

    has_strong_repo = bool(_STRONG_REPO_RE.search(clean))
    has_guarded_repo_defect = bool(_REPO_DEFECT_WORD_RE.search(clean) and _SOFTWARE_CONTEXT_RE.search(clean))
    if has_strong_repo or has_guarded_repo_defect:
        matched.append("repository_bugfix")

    for dom, pat in _DOMAIN_PATTERNS:
        if pat.search(clean) and dom not in matched:
            matched.append(dom)

    return matched


def detect_active_input_domains(project_id: str) -> List[str]:
    """Inspect active (non-superseded, non-failed) epistemic qualifiers for attached domain payloads."""
    conn = get_db_connection()
    try:
        q_rows = conn.execute(
            """SELECT qualifiers_json, verification_status
               FROM project_epistemic_items
               WHERE project_id = ?
               ORDER BY created_at DESC""",
            (project_id,),
        ).fetchall()
    finally:
        conn.close()

    found: List[str] = []
    for r in q_rows:
        v_status = str(r["verification_status"] or "observed").lower()
        if v_status in ("stale", "superseded", "failed", "blocked"):
            continue
        qd = jload(r["qualifiers_json"], {})
        if not isinstance(qd, dict):
            continue
        cand: Optional[str] = None
        if qd.get("workspace_path"):
            cand = "repository_bugfix"
        elif isinstance(qd.get("financial_ledger"), dict):
            cand = "financial_reconciliation"
        elif isinstance(qd.get("dataset_rows"), list):
            cand = "structured_data_analysis"
        elif isinstance(qd.get("web_app_bundle"), dict):
            cand = "web_app_verification"
        elif isinstance(qd.get("research_queries"), list):
            cand = "research_synthesis"
        elif isinstance(qd.get("raw_quotes"), list):
            cand = "supplier_option_evaluation"
        if cand and cand not in found:
            found.append(cand)
    return found


def resolve_project_domains(
    project_id: str,
    ledger: Optional[intake_mod.DurableRequirementLedger] = None,
) -> Tuple[str, List[str]]:
    """Return `(primary_or_composite_domain, component_domains)` for `project_id`."""
    from app.services.orchestration import working_memory as wm

    # 1. Existing registered contracts take precedence so custom/explicit contracts never misclassify
    existing_tcs = wm.list_task_contracts(project_id)
    if existing_tcs:
        tc_domains: List[str] = []
        for tc in existing_tcs:
            vid = str(tc.get("verifier_id") or "")
            dom = VERIFIER_TO_DOMAIN.get(vid)
            if dom and dom not in tc_domains:
                tc_domains.append(dom)
        if len(tc_domains) == 1:
            return tc_domains[0], tc_domains
        if len(tc_domains) > 1:
            return "composite_deliberation", tc_domains
        return "custom_contracts", ["custom_contracts"]

    # 2. Active non-superseded structured domain inputs
    input_domains = detect_active_input_domains(project_id)
    if len(input_domains) == 1:
        return input_domains[0], input_domains
    if len(input_domains) > 1:
        return "composite_deliberation", input_domains

    # 3. Token-bounded active requirement statements
    if ledger is None:
        ledger = intake_mod.load_durable_requirement_ledger(project_id)
    combined_text = " ".join(it.statement for it in ledger.items if it.status == "active")
    text_domains = detect_matched_domains_from_text(combined_text)
    if len(text_domains) == 1:
        return text_domains[0], text_domains
    if len(text_domains) > 1:
        return "composite_deliberation", text_domains

    return "awaiting_clarification", []


def detect_project_domain(
    project_id: str,
    ledger: Optional[intake_mod.DurableRequirementLedger] = None,
) -> str:
    """Classify the project's primary or composite execution domain."""
    primary, _ = resolve_project_domains(project_id, ledger=ledger)
    return primary


def compute_rebound_requirement_ids(
    contract: Dict[str, Any],
    ledger: intake_mod.DurableRequirementLedger,
) -> List[str]:
    """Recompute `bound_requirement_ids` when refreshing a stale contract for a new ledger revision.

    - `rebind_scope == "append_active_requirements"`: merges existing active bound IDs with newly added
      active non-`MISSING_INFO` requirements (for downstream evaluation/synthesis stages).
    - Default (`"preserve_bound_ids"`): preserves the contract's scoped requirement bindings, replacing
      only superseded requirement IDs with their active steered replacements so unrelated requirement
      edits never widen an independent or custom contract's invalidation surface.
    """
    val_args = contract.get("validated_arguments") if isinstance(contract.get("validated_arguments"), dict) else {}
    rebind_scope = str(val_args.get("rebind_scope") or "").strip()
    if not rebind_scope:
        # Backward-compatible default for pre-existing DB rows without explicit rebind_scope metadata
        action_origin = str(val_args.get("action_origin") or "")
        tkey = str(contract.get("task_key") or "")
        if action_origin == "caller_supplied_contract" or tkey in ("t1_inspect_and_reproduce", "t1_reconcile_quotes"):
            rebind_scope = "preserve_bound_ids"
        else:
            rebind_scope = "append_active_requirements"

    items_by_id = {r.req_id: r for r in ledger.items}
    # Map superseded requirement IDs -> replacement active requirement IDs via `supersedes_req_id` / `req_code`
    replacement_by_old_id: Dict[str, str] = {}
    active_by_code: Dict[str, str] = {}
    for r in ledger.items:
        if r.status == "active" and r.kind != intake_mod.RequirementKind.MISSING_INFO:
            if getattr(r, "req_code", None):
                active_by_code[str(r.req_code)] = r.req_id
            sup_id = getattr(r, "supersedes_req_id", None)
            if sup_id:
                replacement_by_old_id[str(sup_id)] = r.req_id

    remapped_existing: List[str] = []
    for old_id in list(contract.get("bound_requirement_ids") or []):
        item = items_by_id.get(old_id)
        if item is not None and item.status == "active":
            remapped_existing.append(old_id)
        elif old_id in replacement_by_old_id:
            remapped_existing.append(replacement_by_old_id[old_id])
        elif item is not None and getattr(item, "req_code", None) in active_by_code:
            remapped_existing.append(active_by_code[str(item.req_code)])
        else:
            remapped_existing.append(old_id)

    if rebind_scope != "append_active_requirements":
        return list(dict.fromkeys(remapped_existing))

    active_req_ids = [
        r.req_id
        for r in ledger.items
        if r.status == "active" and r.kind != intake_mod.RequirementKind.MISSING_INFO
    ]
    return list(dict.fromkeys(remapped_existing + active_req_ids))
