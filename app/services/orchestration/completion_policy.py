"""Pure Completion Outcome Policy & Grounded Recommendation Memo Verifier (DELIB-004, DELIB-005).

Centralizes:
1. Explicit distinction between partial progress (`execute` / `partial_progress`), blocked states,
   clarification states, diagnostic-only repository runs (`public_diagnostics_passed`), scoped
   zero-match epistemic inventories (`scoped_zero_match_inventory`), and genuine verified project
   completion (`completed` / `verified_for_scope` / `establishes_protected_acceptance=True`).
2. Token-bounded supplier ID and cent-exact Decimal total-cost grounding checks for recommendation
   memos, recomputed independently inside `_verify_grounded_recommendation_memo` from staged bytes.
"""
from __future__ import annotations

import hashlib
import re
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, Iterable, List, Optional, Set


def extract_memo_narrative_and_header(markdown_text: str) -> tuple[str, str]:
    """Split a staged markdown recommendation into `(header_section, synthesis_narrative)`."""
    text = str(markdown_text or "")
    parts = re.split(r"(?m)^##\s+Synthesis Memo[^\n]*\n", text, maxsplit=1)
    if len(parts) == 2:
        return parts[0].strip(), parts[1].strip()
    return "", text.strip()


def _contains_token_bounded_id(text: str, identifier: str) -> bool:
    ident = str(identifier or "").strip()
    if not ident:
        return False
    pattern = rf"(?<![A-Za-z0-9_-]){re.escape(ident)}(?![A-Za-z0-9_-])"
    return bool(re.search(pattern, text))


def _extract_monetary_decimals(text: str) -> List[Decimal]:
    """Extract currency-marked (`$...`, `USD ...`) or 2-decimal monetary amounts from text."""
    results: List[Decimal] = []
    # Match `$550`, `$1,550.00`, `USD 550.00`, `550 USD`, or bare cent-formatted `550.00`
    pattern = re.compile(
        r"(?:(?:\$\s*|USD\s+)(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?"
        r"|(?<![A-Za-z0-9_.$])(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?\s+USD\b"
        r"|(?<![A-Za-z0-9_.$])(\d{1,3}(?:,\d{3})+|\d+)\.(\d{2})(?![A-Za-z0-9_.]))",
        re.IGNORECASE,
    )
    for m in pattern.finditer(text):
        if m.group(1) is not None:
            whole = m.group(1).replace(",", "")
            frac = m.group(2)
            raw = f"{whole}.{frac}" if frac is not None else whole
        elif m.group(3) is not None:
            whole = m.group(3).replace(",", "")
            frac = m.group(4)
            raw = f"{whole}.{frac}" if frac is not None else whole
        else:
            whole = m.group(5).replace(",", "")
            frac = m.group(6)
            raw = f"{whole}.{frac}"
        try:
            dec = Decimal(raw)
            if dec.is_finite():
                results.append(dec)
        except InvalidOperation:
            continue
    return results


def evaluate_recommendation_memo_grounding(
    markdown_text: str,
    authoritative_facts: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """Deterministically verify a recommendation memo against authoritative constraint-comparison facts."""
    expected_sup = str(
        authoritative_facts.get("expected_supplier")
        or authoritative_facts.get("recommended_supplier")
        or ""
    ).strip()
    expected_cost_raw = str(
        authoritative_facts.get("expected_total_cost")
        or authoritative_facts.get("total_cost")
        or ""
    ).strip()
    disqualified_ids: List[str] = [
        str(x).strip()
        for x in (authoritative_facts.get("disqualified_ids") or [])
        if str(x).strip()
    ]
    all_option_costs: Dict[str, Any] = dict(authoritative_facts.get("all_option_costs") or {})

    header_text, narrative = extract_memo_narrative_and_header(markdown_text)

    expected_dec: Optional[Decimal] = None
    if expected_cost_raw:
        try:
            expected_dec = Decimal(expected_cost_raw.replace(",", "").replace("$", "").strip())
        except InvalidOperation:
            expected_dec = None

    # 1. Exact token-bounded supplier ID citation in narrative (and header if structured report)
    cites_sup = _contains_token_bounded_id(narrative, expected_sup)
    if header_text:
        cites_sup = cites_sup and _contains_token_bounded_id(header_text, expected_sup)

    # 2. Exact Decimal cost match in narrative without contradictory cost attribution to recommended supplier
    narrative_amounts = _extract_monetary_decimals(narrative)
    cites_cost = bool(expected_dec is not None and any(val == expected_dec for val in narrative_amounts))
    if header_text and expected_dec is not None:
        header_amounts = _extract_monetary_decimals(header_text)
        cites_cost = cites_cost and any(val == expected_dec for val in header_amounts)

    if cites_cost and expected_sup and expected_dec is not None:
        # Reject direct attribution of a wrong cost to `expected_sup` in the same clause
        other_ids = [
            oid for oid in set(disqualified_ids) | set(str(k) for k in all_option_costs.keys())
            if oid and oid != expected_sup
        ]
        attr_pattern = re.compile(
            rf"(?<![A-Za-z0-9_-]){re.escape(expected_sup)}(?![A-Za-z0-9_-])"
            r"([^.;\n]{0,70}?)"
            r"(?:\$\s*|USD\s+)(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?",
            re.IGNORECASE,
        )
        for m in attr_pattern.finditer(narrative):
            between = m.group(1) or ""
            if any(_contains_token_bounded_id(between, oid) for oid in other_ids):
                continue
            # Only enforce when the bridging text attributes price/cost (`at`, `for`, `cost`, `total`, `:`)
            if re.search(r"\b(?:at|for|cost|total|price|quoted)\b|:", between, re.IGNORECASE):
                whole = m.group(2).replace(",", "")
                frac = m.group(3)
                cand_dec = Decimal(f"{whole}.{frac}" if frac is not None else whole)
                if cand_dec != expected_dec:
                    cites_cost = False
                    break

    # 3. Must never positively recommend a disqualified or non-recommended supplier option
    forbidden_ids: Set[str] = {d for d in disqualified_ids if d and d != expected_sup}
    for opt_id in all_option_costs.keys():
        s_oid = str(opt_id).strip()
        if s_oid and s_oid != expected_sup:
            forbidden_ids.add(s_oid)

    recommends_forbidden = False
    for fid in sorted(forbidden_ids):
        pos_rec_pat = re.compile(
            r"(?<!not\s)(?<!never\s)(?<!cannot\s)(?<!against\s)"
            r"\b(?:recommend(?:ed|s|ing)?)\s+"
            r"(?:supplier\s*[:\-]?\s*|option\s*[:\-]?\s*|vendor\s*[:\-]?\s*)?"
            rf"(?<![A-Za-z0-9_-]){re.escape(fid)}(?![A-Za-z0-9_-])",
            re.IGNORECASE,
        )
        if pos_rec_pat.search(narrative):
            recommends_forbidden = True
            break

    return [
        {
            "name": "cites_recommended_supplier",
            "passed": cites_sup,
            "detail": "Must cite the exact token-bounded feasible recommended supplier ID from <evidence_data>",
        },
        {
            "name": "cites_exact_decimal_cost",
            "passed": cites_cost,
            "detail": "Must cite the exact Decimal total_cost of the recommended option without contradictory cost attribution",
        },
        {
            "name": "no_disqualified_supplier_recommended",
            "passed": not recommends_forbidden,
            "detail": "Must not positively recommend a disqualified or non-selected supplier",
        },
        {
            "name": "non_empty_synthesis",
            "passed": len(narrative.strip()) >= 40,
            "detail": "Synthesis memo narrative must be at least 40 characters",
        },
    ]


def verify_grounded_recommendation_memo_payload(
    pkt: Dict[str, Any],
    raw: Dict[str, Any],
    staged: Dict[str, Any],
) -> Dict[str, Any]:
    """Independent acceptance verifier for `verifier:grounded_recommendation_memo_v1`."""
    tkey = pkt.get("task_key") or (pkt.get("task_contract") or {}).get("task_key") or "t3"
    art_id = staged.get("artifact_id")
    art_sha = str(staged.get("artifact_sha256") or "")
    staged_md = raw.get("staged_markdown")
    auth_cmp = raw.get("authoritative_comparison")

    artifact_ok = bool(art_id and len(art_sha) == 64)
    sha_match_ok = False
    if isinstance(staged_md, str) and artifact_ok:
        sha_match_ok = hashlib.sha256(staged_md.encode("utf-8")).hexdigest() == art_sha

    if isinstance(staged_md, str) and isinstance(auth_cmp, dict):
        chk_list = evaluate_recommendation_memo_grounding(staged_md, auth_cmp)
        chk_list.append({"name": "artifact_present", "passed": artifact_ok and sha_match_ok})
    else:
        chk_list = [
            {
                "name": "authoritative_comparison_and_staged_markdown_present",
                "passed": False,
                "detail": "Verifier requires staged_markdown and authoritative_comparison to recompute grounding checks.",
            },
            {"name": "artifact_present", "passed": artifact_ok},
        ]

    return {
        "passed": all(bool(c.get("passed")) for c in chk_list) and len(chk_list) >= 2,
        "verification_method": "independent_acceptance_verifier",
        "declared_scope": f"task:{tkey}:rev{pkt.get('requirement_revision', 1)}",
        "checks": chk_list,
    }


def _evaluate_contract_receipt_obligation(tc: Dict[str, Any]) -> Optional[str]:
    """Validate receipt presence, revision binding, and signature when `verification_receipt` is attached to `tc`."""
    tkey = str(tc.get("task_key") or "task")
    if "verification_receipt" not in tc:
        return None
    rec = tc.get("verification_receipt")
    if not isinstance(rec, dict) or not rec:
        return f"{tkey}:missing_verification_receipt"
    if tc.get("bound_requirement_revision") is not None and rec.get("requirement_revision") is not None:
        if int(rec["requirement_revision"]) != int(tc["bound_requirement_revision"]):
            return f"{tkey}:stale_receipt_requirement_revision"
    if rec.get("task_key") and str(rec["task_key"]) != tkey:
        return f"{tkey}:mismatched_receipt_task_key"
    if rec.get("overall_passed") is False or str(rec.get("verified_status") or "").lower() in ("failed", "blocked", "stale"):
        return f"{tkey}:failed_verification_receipt"
    if rec.get("signature") and tc.get("project_id"):
        from app.services.orchestration import working_memory as wm

        expected_contract_rev = int(rec.get("contract_revision") or max(1, int(tc.get("contract_revision", 1)) - 1))
        check = wm.verify_trusted_receipt(
            rec,
            project_id=str(tc["project_id"]),
            task_key=tkey,
            current_requirement_revision=int(tc.get("bound_requirement_revision") or rec.get("requirement_revision") or 1),
            current_contract_revision=expected_contract_rev,
        )
        if not check.get("valid"):
            return f"{tkey}:invalid_receipt_signature_or_revision:{check.get('reason')}"
    return None


def decide_deliberate_outcome(
    *,
    domain: str,
    all_tcs: Iterable[Dict[str, Any]],
    integ: Dict[str, Any],
    steps_executed: Iterable[Dict[str, Any]],
    eff_holdout: Optional[str],
    t2_repo_summary: Optional[Dict[str, Any]] = None,
    dispatch_stopped: bool = False,
) -> Dict[str, Any]:
    """Pure outcome state decision enforcing per-contract protected-acceptance obligations (DELIB-004, DELIB-015 / C1).

    Scope combination lattice (strictest open obligation wins):
      `dispatch_stopped` > `blocked` > `partial_progress` > `unverified_or_stale_receipt`
      > `public_diagnostics_passed` > `scoped_zero_match_inventory` > `verified_for_scope`.
    """
    tc_list = list(all_tcs)
    step_list = list(steps_executed)

    if dispatch_stopped:
        return {
            "final_cycle_phase": "stopped",
            "verification_scope": "dispatch_stopped",
            "establishes_protected_acceptance": False,
            "should_record_learning": False,
            "open_obligations": ["project:dispatch_stopped"],
        }

    all_verified = bool(tc_list) and bool(integ.get("integration_verified")) and all(
        tc.get("status") == "verified" for tc in tc_list
    )

    if all_verified:
        receipt_obligations: List[str] = []
        public_diag_obligations: List[str] = []
        zero_match_obligations: List[str] = []

        has_explicit_repo_contract = False
        for tc in tc_list:
            tkey = str(tc.get("task_key") or "task")
            vid = str(tc.get("verifier_id") or "")
            out_sum = tc.get("output_summary") if isinstance(tc.get("output_summary"), dict) else {}
            rec_dict = tc.get("verification_receipt") if isinstance(tc.get("verification_receipt"), dict) else {}

            rec_ob = _evaluate_contract_receipt_obligation(tc)
            if rec_ob:
                receipt_obligations.append(rec_ob)

            if vid in ("verifier:protected_repo_bugfix_v1", "verifier:repo_change_summary_v1"):
                has_explicit_repo_contract = True
                eff_sum = out_sum or (t2_repo_summary if vid == "verifier:protected_repo_bugfix_v1" and isinstance(t2_repo_summary, dict) else {})
                holdout_ran = int(eff_sum.get("holdout_tests_run") or 0)
                scope_val = str(eff_sum.get("verification_scope") or "")
                # Protected repository bugfix requires an active holdout suite with >=1 passing holdout test
                if holdout_ran <= 0 or scope_val == "public_diagnostics_passed" or not eff_holdout:
                    public_diag_obligations.append(f"{tkey}:protected_holdout_verification_required")

            if (
                out_sum.get("verification_scope") == "scoped_zero_match_inventory"
                or rec_dict.get("verified_status") == "scoped_zero_match_inventory"
            ):
                zero_match_obligations.append(f"{tkey}:scoped_zero_match_inventory_non_protected")

        # Legacy fallback if caller passed domain=="repository_bugfix" with synthetic tasks lacking verifier_id
        if domain == "repository_bugfix" and not has_explicit_repo_contract:
            t2_sum = t2_repo_summary or {}
            if int(t2_sum.get("holdout_tests_run") or 0) <= 0 or not eff_holdout:
                public_diag_obligations.append("repository_bugfix:protected_holdout_verification_required")

        if receipt_obligations:
            return {
                "final_cycle_phase": "verify",
                "verification_scope": "unverified_or_stale_receipt",
                "establishes_protected_acceptance": False,
                "should_record_learning": False,
                "open_obligations": receipt_obligations + public_diag_obligations + zero_match_obligations,
            }

        if public_diag_obligations:
            return {
                "final_cycle_phase": "verify",
                "verification_scope": "public_diagnostics_passed",
                "establishes_protected_acceptance": False,
                "should_record_learning": False,
                "open_obligations": public_diag_obligations + zero_match_obligations,
            }

        if zero_match_obligations:
            return {
                "final_cycle_phase": "completed",
                "verification_scope": "scoped_zero_match_inventory",
                "establishes_protected_acceptance": False,
                "should_record_learning": False,
                "open_obligations": zero_match_obligations,
            }

        return {
            "final_cycle_phase": "completed",
            "verification_scope": "verified_for_scope",
            "establishes_protected_acceptance": True,
            "should_record_learning": True,
            "open_obligations": [],
        }

    if any(tc.get("status") in ("blocked", "failed") for tc in tc_list) or any(
        s.get("status") == "blocked" for s in step_list
    ):
        blocked_obs = [f"{tc.get('task_key')}:{tc.get('status')}" for tc in tc_list if tc.get("status") in ("blocked", "failed")]
        return {
            "final_cycle_phase": "blocked",
            "verification_scope": "blocked",
            "establishes_protected_acceptance": False,
            "should_record_learning": False,
            "open_obligations": blocked_obs or ["project:blocked"],
        }

    pending_obs = [f"{tc.get('task_key')}:{tc.get('status')}" for tc in tc_list if tc.get("status") != "verified"]
    return {
        "final_cycle_phase": "execute",
        "verification_scope": "partial_progress",
        "establishes_protected_acceptance": False,
        "should_record_learning": False,
        "open_obligations": pending_obs or ["project:integration_incomplete"],
    }


def persist_deliberate_outcome_and_sync(
    project_id: str,
    *,
    eff_run_id: Optional[str],
    domain: str,
    revision_number: int,
    outcome: Dict[str, Any],
    all_tcs: List[Dict[str, Any]],
    repair_events: List[Dict[str, Any]],
    preferred_model: str,
    evidence_binding_digest: str,
    input_revisions: Optional[Dict[str, Any]] = None,
) -> None:
    """Persist durable cycle memory, record deduplicated verified procedure learning, and sync run state."""
    from app.services.orchestration import context_manager
    from app.services.orchestration.common import sync_run_state_with_working_memory
    from app.services.orchestration.procedure_learning import (
        compute_completion_identity,
        record_procedure_outcome,
    )

    final_phase = outcome["final_cycle_phase"]
    verification_scope = outcome["verification_scope"]
    open_obligations = list(outcome.get("open_obligations") or [])

    if final_phase == "verify" and verification_scope in ("public_diagnostics_passed", "unverified_or_stale_receipt"):
        context_manager.save_project_memory_state(
            project_id,
            run_id=eff_run_id,
            current_cycle_phase="verify",
            escalation_step=4 if not repair_events else 5,
            failed_approaches=repair_events,
            next_action={
                "action": "diagnostic_report_published" if verification_scope == "public_diagnostics_passed" else "revalidate_open_obligations",
                "status": verification_scope,
                "establishes_protected_acceptance": False,
                "open_obligations": open_obligations,
            },
        )
    elif final_phase == "completed":
        context_manager.save_project_memory_state(
            project_id,
            run_id=eff_run_id,
            current_cycle_phase="completed",
            escalation_step=4 if not repair_events else 5,
            failed_approaches=repair_events,
            next_action={"action": "delivered", "status": verification_scope},
        )
        if outcome["should_record_learning"]:
            proc_key = f"{domain}:rev{revision_number}"
            comp_id = compute_completion_identity(
                project_id=project_id,
                evidence_run_id=eff_run_id,
                task_category=domain,
                procedure_key=proc_key,
                requirement_revision=revision_number,
                evidence_binding_digest=evidence_binding_digest,
                input_revisions=input_revisions,
                verified_contracts=all_tcs,
            )
            strat_sig = {
                "selected_tools": [str(tc.get("selected_tool") or "") for tc in all_tcs],
                "verifier_ids": [str(tc.get("verifier_id") or "") for tc in all_tcs],
                "contract_count": len(all_tcs),
            }
            record_procedure_outcome(
                task_category=domain,
                procedure_key=proc_key,
                outcome_status="verified_success",
                procedure_summary=f"Completed {len(all_tcs)} verified contracts in domain '{domain}'.",
                project_id=project_id,
                model_id=preferred_model,
                requested_model_id=preferred_model,
                strategy_signature=strat_sig,
                completion_identity=comp_id,
                evidence_run_id=eff_run_id,
                verification_digest=evidence_binding_digest,
            )
    elif final_phase == "execute":
        pending_keys = [tc["task_key"] for tc in all_tcs if tc["status"] in ("pending", "ready", "stale")]
        context_manager.save_project_memory_state(
            project_id,
            run_id=eff_run_id,
            current_cycle_phase="execute",
            failed_approaches=repair_events,
            next_action={"action": "continue_execution", "remaining_tasks": pending_keys},
        )

    target_run_state = {
        "completed": "COMPLETED",
        "blocked": "BLOCKED",
        "clarify": "AWAITING_CLARIFICATION",
        "execute": "RUNNING",
        "verify": "RUNNING",
    }.get(final_phase)
    if target_run_state:
        sync_run_state_with_working_memory(
            project_id,
            target_run_state,
            actor="orchestrator",
            reason=f"Deliberate coordinator cycle reached phase '{final_phase}'",
        )
