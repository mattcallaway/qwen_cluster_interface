"""Evidence Prerequisite Qualification Engine for Qwen Collective Skills Registry (Increment S1).

Enforces strict epistemic qualification of skill prerequisites without mutating project state:
- Explicitly distinguishes the six defect-repair evidence states:
    1. `failure_observed`
    2. `failure_reproduced`
    3. `suspected_cause`
    4. `diagnosis_supported`
    5. `repair_proposed`
    6. `repair_independently_verified`
- NEVER infers `diagnosis_supported` solely from `failure_reproduced` (e.g., a failing pytest run
  in `t1` satisfies `failing_test` / `failure`, NOT `diagnosis`) or from an unverified `suspected_cause`.
- Rejects stale evidence whose bound `requirement_revision` or `input_revision` lags the current
  authoritative project revisions, or whose artifact/epistemic status is superseded/withdrawn/invalid.
- Records explicit `origin`, `source_ref`, `confidence`, `observed_state`, and `freshness` for every
  evaluated prerequisite.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Sequence

from app.services.orchestration.evidence_context import parse_chronological_evidence_date


DEFECT_EVIDENCE_LIFECYCLE_STATES = (
    "failure_observed",
    "failure_reproduced",
    "suspected_cause",
    "diagnosis_supported",
    "repair_proposed",
    "repair_independently_verified",
)

ALL_QUALIFIED_EVIDENCE_STATES = frozenset({
    *DEFECT_EVIDENCE_LIFECYCLE_STATES,
    "absent",
    "workspace_mapped",
    "task_specified",
    "static_source_only",
    "rendered_view_observed",
    "interaction_spec_present",
    "quotes_observed",
    "requirements_active",
    "implicit_wall_clock_date",
    "invalid_chronological_date",
    "as_of_date_explicit",
    "queries_only",
    "claims_extracted",
    "sources_retrieved",
})


@dataclass(frozen=True)
class EvidenceQualification:
    prerequisite: str
    satisfied: bool
    observed_state: str
    required_state: str
    origin: str  # observation | artifact | receipt | proposal | ledger | domain_input | none
    source_ref: str
    confidence: str  # confirmed | high | medium | low | proposed | none
    freshness: str  # current | stale | not_applicable | missing
    detail: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "prerequisite": self.prerequisite,
            "satisfied": self.satisfied,
            "observed_state": self.observed_state,
            "required_state": self.required_state,
            "origin": self.origin,
            "source_ref": self.source_ref,
            "confidence": self.confidence,
            "freshness": self.freshness,
            "detail": self.detail,
        }


def _is_record_stale(
    rec: Dict[str, Any],
    *,
    current_requirement_revision: int,
    current_input_revisions: Dict[str, int],
    relevant_input_kind: Optional[str] = None,
    current_input_digests: Optional[Dict[str, str]] = None,
) -> Optional[str]:
    """Return a non-empty staleness reason if `rec` belongs to an older requirement or input revision."""
    if bool(rec.get("superseded")) or str(rec.get("validation_state") or "valid").lower() in (
        "superseded",
        "invalidated",
        "revoked",
        "withdrawn",
        "stale",
    ):
        return "record_marked_superseded_or_invalidated"

    rec_req_rev = rec.get("bound_requirement_revision") or rec.get("requirement_revision")
    if rec_req_rev is not None:
        try:
            if int(rec_req_rev) != int(current_requirement_revision):
                return (
                    f"stale_requirement_revision(record={int(rec_req_rev)},"
                    f"current={int(current_requirement_revision)})"
                )
        except (TypeError, ValueError):
            return "malformed_requirement_revision"

    if relevant_input_kind and relevant_input_kind in current_input_revisions:
        cur_in_rev = int(current_input_revisions[relevant_input_kind])
        quals = rec.get("qualifiers") if isinstance(rec.get("qualifiers"), dict) else {}
        rec_in_rev = rec.get("input_revision") if "input_revision" in rec else quals.get("input_revision")
        if rec_in_rev is not None:
            try:
                if int(rec_in_rev) != cur_in_rev:
                    return (
                        f"stale_input_revision:{relevant_input_kind}"
                        f"(record={int(rec_in_rev)},current={cur_in_rev})"
                    )
            except (TypeError, ValueError):
                return f"malformed_input_revision:{relevant_input_kind}"

        if current_input_digests and relevant_input_kind in current_input_digests:
            rec_digest = rec.get("input_digest") or quals.get("input_digest")
            if rec_digest and str(rec_digest) != str(current_input_digests[relevant_input_kind]):
                return f"stale_input_digest:{relevant_input_kind}"

    return None


def inspect_project_defect_lifecycle(
    *,
    all_contracts: Sequence[Dict[str, Any]],
    domain_inputs: Dict[str, Any],
    epistemic_items: Sequence[Dict[str, Any]],
    repair_events: Sequence[Dict[str, Any]],
    current_requirement_revision: int,
    explicit_evidence_records: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Classify the current repository defect/repair evidence states with provenance and freshness."""
    input_revs = {
        str(k): int(v)
        for k, v in (domain_inputs.get("input_revisions") or {}).items()
        if v is not None
    }
    input_digests = {
        str(k): str(v)
        for k, v in (domain_inputs.get("input_digests") or {}).items()
        if v
    }
    explicit = explicit_evidence_records or {}

    states_found: Dict[str, Dict[str, Any]] = {}

    # 1. Inspect explicit structured evidence records if supplied (e.g., shadow harness or unit tests)
    for key, rec in explicit.items():
        if not isinstance(rec, dict):
            continue
        stale_reason = _is_record_stale(
            rec,
            current_requirement_revision=current_requirement_revision,
            current_input_revisions=input_revs,
            relevant_input_kind=rec.get("input_kind"),
            current_input_digests=input_digests,
        )
        states_found[key] = {
            "state": str(rec.get("state") or "absent"),
            "origin": str(rec.get("origin") or "observation"),
            "source_ref": str(rec.get("source_ref") or f"explicit:{key}"),
            "confidence": str(rec.get("confidence") or "high"),
            "freshness": "stale" if stale_reason else "current",
            "stale_reason": stale_reason or "",
            "cited_symbol": str(rec.get("cited_symbol") or "").strip(),
            "supporting_observation_ref": str(rec.get("supporting_observation_ref") or "").strip(),
        }

    # 2. Inspect verified upstream inspection/reproduction contracts (`t1`)
    for tc in all_contracts:
        vid = str(tc.get("verifier_id") or "")
        tkey = str(tc.get("task_key") or "")
        status = str(tc.get("status") or "")
        out_sum = tc.get("output_summary") if isinstance(tc.get("output_summary"), dict) else {}
        receipt = tc.get("verification_receipt") if isinstance(tc.get("verification_receipt"), dict) else {}
        stale_tc = _is_record_stale(
            tc,
            current_requirement_revision=current_requirement_revision,
            current_input_revisions=input_revs,
            relevant_input_kind="workspace_config",
            current_input_digests=input_digests,
        )
        if vid == "verifier:repo_inspection_and_reproduction_v1" and status == "verified":
            art_ids = list(tc.get("output_artifact_ids") or [])
            ref_id = f"contract:{tkey}:artifact:{art_ids[-1]}" if art_ids else f"contract:{tkey}"
            has_receipt = bool(receipt.get("signature") or receipt.get("passed"))
            origin_kind = "receipt" if has_receipt else "artifact"
            if int(out_sum.get("file_count") or 0) >= 1 and "repository_map" not in states_found:
                states_found["repository_map"] = {
                    "state": "workspace_mapped",
                    "origin": origin_kind,
                    "source_ref": ref_id,
                    "confidence": "confirmed" if has_receipt else "high",
                    "freshness": "stale" if stale_tc else "current",
                    "stale_reason": stale_tc or "",
                }
            init_ran = int(out_sum.get("initial_tests_run") or 0)
            init_fail = int(out_sum.get("initial_failures") or 0)
            if init_ran > 0 and init_fail > 0:
                repro_entry = {
                    "state": "failure_reproduced",
                    "origin": origin_kind,
                    "source_ref": ref_id,
                    "confidence": "confirmed" if has_receipt else "high",
                    "freshness": "stale" if stale_tc else "current",
                    "stale_reason": stale_tc or "",
                }
                states_found.setdefault("failure", repro_entry)
                states_found.setdefault("failing_test", repro_entry)

        elif vid == "verifier:protected_repo_bugfix_v1" and status == "verified" and not stale_tc:
            art_ids = list(tc.get("output_artifact_ids") or [])
            states_found.setdefault(
                "verified_repair",
                {
                    "state": "repair_independently_verified",
                    "origin": "receipt",
                    "source_ref": f"contract:{tkey}:artifact:{art_ids[-1]}" if art_ids else f"contract:{tkey}",
                    "confidence": "confirmed",
                    "freshness": "current",
                    "stale_reason": "",
                },
            )

    # 3. Inspect epistemic items for failure_observed, suspected_cause, diagnosis_supported, repair_proposed
    for item in epistemic_items:
        if not isinstance(item, dict):
            continue
        iid = str(item.get("id") or "epistemic_item")
        ecat = str(item.get("epistemic_category") or "").strip().lower()
        vstat = str(item.get("verification_status") or "").strip().lower()
        quals = item.get("qualifiers") if isinstance(item.get("qualifiers"), dict) else {}
        stale_item = _is_record_stale(
            {
                **item,
                "requirement_revision": quals.get("requirement_revision", item.get("requirement_revision")),
                "qualifiers": quals,
            },
            current_requirement_revision=current_requirement_revision,
            current_input_revisions=input_revs,
            relevant_input_kind="workspace_config",
            current_input_digests=input_digests,
        )
        explicit_state = str(quals.get("evidence_state") or "").strip()

        if explicit_state == "diagnosis_supported" or ecat in ("diagnosis", "root_cause_diagnosis"):
            # Require concrete symbol/boundary + observation reference so a bare assertion cannot self-promote
            cited_sym = str(quals.get("cited_symbol") or quals.get("symbol") or "").strip()
            obs_ref = str(quals.get("supporting_observation_ref") or quals.get("observation_ref") or "").strip()
            if cited_sym and obs_ref and vstat not in ("rejected", "superseded", "invalidated", "failed"):
                origin = "receipt" if vstat in ("verified", "confirmed") else "proposal" if ecat == "model_proposal" else "observation"
                conf = "confirmed" if vstat in ("verified", "confirmed") else "high"
                if "diagnosis" not in states_found:
                    states_found["diagnosis"] = {
                        "state": "diagnosis_supported",
                        "origin": origin,
                        "source_ref": f"epistemic:{iid}",
                        "confidence": conf,
                        "freshness": "stale" if stale_item else "current",
                        "stale_reason": stale_item or "",
                        "cited_symbol": cited_sym,
                        "supporting_observation_ref": obs_ref,
                    }
            elif "diagnosis" not in states_found:
                states_found["diagnosis"] = {
                    "state": "suspected_cause",
                    "origin": "proposal",
                    "source_ref": f"epistemic:{iid}",
                    "confidence": "low",
                    "freshness": "stale" if stale_item else "current",
                    "stale_reason": stale_item or "",
                }
        elif explicit_state == "suspected_cause" or ecat in ("hypothesis", "suspected_cause"):
            states_found.setdefault(
                "diagnosis",
                {
                    "state": "suspected_cause",
                    "origin": "proposal",
                    "source_ref": f"epistemic:{iid}",
                    "confidence": "low",
                    "freshness": "stale" if stale_item else "current",
                    "stale_reason": stale_item or "",
                },
            )
        elif explicit_state == "failure_observed":
            states_found.setdefault(
                "failure",
                {
                    "state": "failure_observed",
                    "origin": "observation",
                    "source_ref": f"epistemic:{iid}",
                    "confidence": "medium",
                    "freshness": "stale" if stale_item else "current",
                    "stale_reason": stale_item or "",
                },
            )
        elif ecat == "model_proposal" and quals.get("code_sha256"):
            states_found.setdefault(
                "repair_proposal",
                {
                    "state": "repair_proposed",
                    "origin": "proposal",
                    "source_ref": f"epistemic:{iid}",
                    "confidence": "proposed",
                    "freshness": "stale" if stale_item else "current",
                    "stale_reason": stale_item or "",
                },
            )

    # 4. Sanitized controller repair feedback from a prior verified test-runner failure provides bounded diagnosis_supported
    # ONLY when it names specific failed_check_names + sanitized_diagnostics (not merely a generic retry counter).
    if "diagnosis" not in states_found and repair_events:
        last_rep = repair_events[-1]
        if isinstance(last_rep, dict):
            failed_checks = [str(x) for x in (last_rep.get("failed_check_names") or []) if str(x).strip()]
            diag_lines = [str(x) for x in (last_rep.get("sanitized_diagnostics") or []) if str(x).strip()]
            cited_sym = str(last_rep.get("cited_symbol") or "").strip()
            if failed_checks and diag_lines and cited_sym:
                states_found["diagnosis"] = {
                    "state": "diagnosis_supported",
                    "origin": "observation",
                    "source_ref": f"repair_event:attempt_{last_rep.get('attempt_number', 1)}",
                    "confidence": "high",
                    "freshness": "current",
                    "stale_reason": "",
                    "cited_symbol": cited_sym,
                }

    return states_found


def qualify_skill_prerequisites(
    skill_entry: Dict[str, Any],
    *,
    ledger: Any,
    all_contracts: Sequence[Dict[str, Any]],
    domain_inputs: Dict[str, Any],
    epistemic_items: Sequence[Dict[str, Any]] = (),
    repair_events: Sequence[Dict[str, Any]] = (),
    explicit_evidence_records: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Dict[str, EvidenceQualification]:
    """Qualify every prerequisite declared by `skill_entry` with explicit origin, confidence, and freshness."""
    req_rev = int(getattr(ledger, "revision_number", 1) or 1)
    active_items = [
        it for it in (getattr(ledger, "items", None) or [])
        if getattr(it, "status", "active") == "active"
    ]
    defect_states = inspect_project_defect_lifecycle(
        all_contracts=all_contracts,
        domain_inputs=domain_inputs,
        epistemic_items=epistemic_items,
        repair_events=repair_events,
        current_requirement_revision=req_rev,
        explicit_evidence_records=explicit_evidence_records,
    )
    explicit = explicit_evidence_records or {}
    prereq_specs = skill_entry.get("evidence_prerequisites") or {}
    required_keys: List[str] = list(skill_entry.get("requires") or [])

    results: Dict[str, EvidenceQualification] = {}
    for key in required_keys:
        spec = prereq_specs.get(key) if isinstance(prereq_specs.get(key), dict) else {}
        min_state = str(spec.get("minimum_state") or key)
        accepted = set(spec.get("accepted_states") or [min_state])

        # Check defect lifecycle & explicit overrides first
        if key in defect_states:
            ds = defect_states[key]
            obs_state = str(ds.get("state") or "absent")
            fresh = str(ds.get("freshness") or "current")
            if fresh == "stale":
                results[key] = EvidenceQualification(
                    prerequisite=key,
                    satisfied=False,
                    observed_state=obs_state,
                    required_state=min_state,
                    origin=str(ds.get("origin") or "observation"),
                    source_ref=str(ds.get("source_ref") or ""),
                    confidence=str(ds.get("confidence") or "none"),
                    freshness="stale",
                    detail=f"Rejected stale evidence for '{key}': {ds.get('stale_reason')}",
                )
                continue
            ok = obs_state in accepted
            results[key] = EvidenceQualification(
                prerequisite=key,
                satisfied=ok,
                observed_state=obs_state,
                required_state=min_state,
                origin=str(ds.get("origin") or "observation"),
                source_ref=str(ds.get("source_ref") or ""),
                confidence=str(ds.get("confidence") or ("high" if ok else "low")),
                freshness="current",
                detail=(
                    f"Qualified '{key}' as '{obs_state}' via {ds.get('source_ref')}."
                    if ok
                    else f"Insufficient qualification for '{key}': observed '{obs_state}', requires '{min_state}'."
                ),
            )
            continue

        # Domain-general prerequisite qualification (never inferring diagnosis from failure_reproduced!)
        if key == "diagnosis":
            # Look if failure was reproduced so we report accurate observed_state='failure_reproduced' (not diagnosis!)
            repro = defect_states.get("failing_test") or defect_states.get("failure")
            obs_st = str(repro["state"]) if repro else "absent"
            results[key] = EvidenceQualification(
                prerequisite=key,
                satisfied=False,
                observed_state=obs_st,
                required_state=min_state,
                origin=str(repro["origin"]) if repro else "none",
                source_ref=str(repro["source_ref"]) if repro else "",
                confidence="none",
                freshness="missing",
                detail=(
                    "Reproduced test failure alone does not establish a supported diagnosis (`diagnosis_supported`)."
                    if obs_st == "failure_reproduced"
                    else "No supported root-cause diagnosis observation, artifact, or receipt found."
                ),
            )
            continue

        if key in ("failure", "failing_test"):
            results[key] = EvidenceQualification(
                prerequisite=key,
                satisfied=False,
                observed_state="absent",
                required_state=min_state,
                origin="none",
                source_ref="",
                confidence="none",
                freshness="missing",
                detail=f"Missing reproduced failure evidence for '{key}'.",
            )
            continue

        if key == "repository_map":
            results[key] = EvidenceQualification(
                prerequisite=key,
                satisfied=False,
                observed_state="absent",
                required_state=min_state,
                origin="none",
                source_ref="",
                confidence="none",
                freshness="missing",
                detail="No verified workspace file map observation found at active workspace revision.",
            )
            continue

        if key in ("task", "requirements"):
            if active_items:
                results[key] = EvidenceQualification(
                    prerequisite=key,
                    satisfied=True,
                    observed_state=min_state,
                    required_state=min_state,
                    origin="ledger",
                    source_ref=f"requirement_ledger:rev{req_rev}",
                    confidence="confirmed",
                    freshness="current",
                    detail=f"Active requirement ledger contains {len(active_items)} item(s) at rev {req_rev}.",
                )
            else:
                results[key] = EvidenceQualification(
                    prerequisite=key,
                    satisfied=False,
                    observed_state="absent",
                    required_state=min_state,
                    origin="none",
                    source_ref="",
                    confidence="none",
                    freshness="missing",
                    detail="Requirement ledger has no active items.",
                )
            continue

        if key == "rendered_view":
            rv = domain_inputs.get("rendered_view") or explicit.get("rendered_view")
            raw_wb = domain_inputs.get("web_app_bundle") or domain_inputs.get("web_bundle")
            web_bundle = raw_wb if isinstance(raw_wb, dict) else {}
            if isinstance(rv, dict) and rv.get("viewport"):
                results[key] = EvidenceQualification(
                    prerequisite=key,
                    satisfied=True,
                    observed_state="rendered_view_observed",
                    required_state=min_state,
                    origin="observation",
                    source_ref=str(rv.get("source_ref") or "domain_input:rendered_view"),
                    confidence="confirmed",
                    freshness="current",
                    detail=f"Rendered viewport observation present ({rv.get('viewport')}).",
                )
            elif web_bundle.get("rendered_view") and isinstance(web_bundle["rendered_view"], dict):
                results[key] = EvidenceQualification(
                    prerequisite=key,
                    satisfied=True,
                    observed_state="rendered_view_observed",
                    required_state=min_state,
                    origin="observation",
                    source_ref="domain_input:web_bundle.rendered_view",
                    confidence="confirmed",
                    freshness="current",
                    detail="Rendered viewport observation present in web_app_bundle.",
                )
            else:
                has_raw_html = bool(web_bundle.get("html_content"))
                obs_st = "static_source_only" if has_raw_html else "absent"
                results[key] = EvidenceQualification(
                    prerequisite=key,
                    satisfied=False,
                    observed_state=obs_st,
                    required_state=min_state,
                    origin="domain_input" if has_raw_html else "none",
                    source_ref="domain_input:web_bundle.html_content" if has_raw_html else "",
                    confidence="low" if has_raw_html else "none",
                    freshness="missing",
                    detail=(
                        "Static HTML source alone does not satisfy `rendered_view_observed`."
                        if has_raw_html
                        else "No rendered view observation available."
                    ),
                )
            continue

        if key == "interaction_spec":
            raw_wb = domain_inputs.get("web_app_bundle") or domain_inputs.get("web_bundle")
            web_bundle = raw_wb if isinstance(raw_wb, dict) else {}
            has_spec = bool(web_bundle.get("interaction_cases") or web_bundle.get("required_elements"))
            if has_spec:
                in_rev = (domain_inputs.get("input_revisions") or {}).get("web_app_bundle", 1)
                results[key] = EvidenceQualification(
                    prerequisite=key,
                    satisfied=True,
                    observed_state="interaction_spec_present",
                    required_state=min_state,
                    origin="domain_input",
                    source_ref=f"domain_input:web_app_bundle:rev{in_rev}",
                    confidence="confirmed",
                    freshness="current",
                    detail="Structured UI interaction specification present in active web_app_bundle.",
                )
            else:
                results[key] = EvidenceQualification(
                    prerequisite=key,
                    satisfied=False,
                    observed_state="absent",
                    required_state=min_state,
                    origin="none",
                    source_ref="",
                    confidence="none",
                    freshness="missing",
                    detail="No structured UI interaction_cases or required_elements present.",
                )
            continue

        if key == "quotes":
            quotes = domain_inputs.get("quotes") or []
            if isinstance(quotes, list) and len(quotes) > 0:
                q_rev = (domain_inputs.get("input_revisions") or {}).get("raw_quotes", 1)
                results[key] = EvidenceQualification(
                    prerequisite=key,
                    satisfied=True,
                    observed_state="quotes_observed",
                    required_state=min_state,
                    origin="domain_input",
                    source_ref=f"domain_input:raw_quotes:rev{q_rev}",
                    confidence="confirmed",
                    freshness="current",
                    detail=f"{len(quotes)} supplier quote record(s) active at raw_quotes rev {q_rev}.",
                )
            else:
                results[key] = EvidenceQualification(
                    prerequisite=key,
                    satisfied=False,
                    observed_state="absent",
                    required_state=min_state,
                    origin="none",
                    source_ref="",
                    confidence="none",
                    freshness="missing",
                    detail="No active supplier quote records attached.",
                )
            continue

        if key == "as_of_date":
            in_revs = domain_inputs.get("input_revisions") or {}
            if "as_of_date" in domain_inputs:
                raw_date = domain_inputs.get("as_of_date")
            elif "effective_as_of_date" in in_revs:
                raw_date = domain_inputs.get("effective_as_of_date")
            else:
                raw_date = None
            if raw_date is not None and str(raw_date).strip() != "":
                try:
                    norm_dt = parse_chronological_evidence_date(raw_date, field_name="as_of_date")
                    dt_rev = (domain_inputs.get("input_revisions") or {}).get("effective_as_of_date", 1)
                    results[key] = EvidenceQualification(
                        prerequisite=key,
                        satisfied=True,
                        observed_state="as_of_date_explicit",
                        required_state=min_state,
                        origin="domain_input",
                        source_ref=f"domain_input:effective_as_of_date:rev{dt_rev}({norm_dt})",
                        confidence="confirmed",
                        freshness="current",
                        detail=f"Explicit chronological as_of_date validated as '{norm_dt}'.",
                    )
                except ValueError as exc:
                    results[key] = EvidenceQualification(
                        prerequisite=key,
                        satisfied=False,
                        observed_state="invalid_chronological_date",
                        required_state=min_state,
                        origin="domain_input",
                        source_ref="domain_input:effective_as_of_date",
                        confidence="none",
                        freshness="missing",
                        detail=f"Invalid chronological as_of_date rejected: {exc}",
                    )
            else:
                results[key] = EvidenceQualification(
                    prerequisite=key,
                    satisfied=False,
                    observed_state="absent",
                    required_state=min_state,
                    origin="none",
                    source_ref="",
                    confidence="none",
                    freshness="missing",
                    detail="Explicit effective as_of_date is missing (implicit wall-clock date is not permitted).",
                )
            continue

        if key in ("sources", "claims"):
            valid_sources: List[str] = []
            valid_claims: List[str] = []
            for item in epistemic_items:
                if not isinstance(item, dict):
                    continue
                vstat = str(item.get("verification_status") or "").lower()
                if vstat in ("withdrawn", "superseded", "rejected", "invalidated"):
                    continue
                ecat = str(item.get("epistemic_category") or "").lower()
                iid = str(item.get("id") or "item")
                if ecat in ("source_observation", "external_source", "retrieved_source", "verified_fact"):
                    valid_sources.append(iid)
                if ecat in ("claim", "extracted_claim", "model_proposal", "verified_fact", "source_observation"):
                    valid_claims.append(iid)

            if key == "sources":
                if valid_sources:
                    results[key] = EvidenceQualification(
                        prerequisite=key,
                        satisfied=True,
                        observed_state="sources_retrieved",
                        required_state=min_state,
                        origin="observation",
                        source_ref=f"epistemic_sources:{len(valid_sources)}",
                        confidence="confirmed",
                        freshness="current",
                        detail=f"{len(valid_sources)} active non-withdrawn source record(s) available.",
                    )
                else:
                    results[key] = EvidenceQualification(
                        prerequisite=key,
                        satisfied=False,
                        observed_state="absent",
                        required_state=min_state,
                        origin="none",
                        source_ref="",
                        confidence="none",
                        freshness="missing",
                        detail="No retrieved non-withdrawn source records available.",
                    )
            else:
                has_queries_only = bool(domain_inputs.get("research_queries")) and not valid_claims
                if valid_claims:
                    results[key] = EvidenceQualification(
                        prerequisite=key,
                        satisfied=True,
                        observed_state="claims_extracted",
                        required_state=min_state,
                        origin="observation",
                        source_ref=f"epistemic_claims:{len(valid_claims)}",
                        confidence="high",
                        freshness="current",
                        detail=f"{len(valid_claims)} candidate/extracted claim record(s) available for review.",
                    )
                else:
                    results[key] = EvidenceQualification(
                        prerequisite=key,
                        satisfied=False,
                        observed_state="queries_only" if has_queries_only else "absent",
                        required_state=min_state,
                        origin="domain_input" if has_queries_only else "none",
                        source_ref="domain_input:research_queries" if has_queries_only else "",
                        confidence="none",
                        freshness="missing",
                        detail=(
                            "Raw search queries alone do not constitute extracted claims (`claims_extracted`)."
                            if has_queries_only
                            else "No extracted claims available for contradiction review."
                        ),
                    )
            continue

        # Unknown prerequisite -> fail closed
        results[key] = EvidenceQualification(
            prerequisite=key,
            satisfied=False,
            observed_state="absent",
            required_state=min_state,
            origin="none",
            source_ref="",
            confidence="none",
            freshness="missing",
            detail=f"Unrecognized evidence prerequisite '{key}' failed closed.",
        )

    return results
