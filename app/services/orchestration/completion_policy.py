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


_MONEY_SPAN_PATTERN = re.compile(
    r"(?:(?:US\$\s*|\$\s*|USD\s+)(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?"
    r"|(?<![A-Za-z0-9_.$])(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?\s+(?:US\s+dollars?|dollars?|USD|bucks?)\b(?:\s+and\s+(\d{1,2})\s+cents?\b)?"
    r"|(?<![A-Za-z0-9_.$])(\d{1,3}(?:,\d{3})+|\d+)\.(\d{2})(?![A-Za-z0-9_.]))",
    re.IGNORECASE,
)

_NUMBER_WORD_UNITS: Dict[str, int] = {
    "zero": 0,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
}

_NUMBER_WORD_SCALES: Dict[str, int] = {
    "hundred": 100,
    "thousand": 1000,
    "million": 1000000,
    "billion": 1000000000,
}

_WORD_NUM_TOKEN_ALT = "|".join(
    sorted([*_NUMBER_WORD_UNITS.keys(), *_NUMBER_WORD_SCALES.keys()], key=len, reverse=True)
)

_WORD_MONEY_SPAN_PATTERN = re.compile(
    rf"\b((?:(?:{_WORD_NUM_TOKEN_ALT})(?:[-\s]+(?:and\s+)?(?:{_WORD_NUM_TOKEN_ALT}))*))\s+"
    r"(?:US\s+)?(?:dollars?|USD|bucks?)\b"
    rf"(?:\s+and\s+((?:{_WORD_NUM_TOKEN_ALT})(?:[-\s]+(?:{_WORD_NUM_TOKEN_ALT}))*|\d{{1,2}})\s+cents?\b)?",
    re.IGNORECASE,
)


def _parse_english_number_words(phrase: str) -> Optional[int]:
    """Parse an English cardinal number phrase (e.g. `'seven hundred and seventy'`) into an integer."""
    tokens = [
        t
        for t in re.split(r"[-\s]+", str(phrase or "").strip().lower())
        if t and t != "and"
    ]
    if not tokens:
        return None
    total = 0
    current = 0
    saw_number = False
    for tok in tokens:
        if tok in _NUMBER_WORD_UNITS:
            current += _NUMBER_WORD_UNITS[tok]
            saw_number = True
        elif tok == "hundred":
            current = (current if current > 0 else 1) * 100
            saw_number = True
        elif tok in ("thousand", "million", "billion"):
            scale = _NUMBER_WORD_SCALES[tok]
            total += (current if current > 0 else 1) * scale
            current = 0
            saw_number = True
        else:
            return None
    return (total + current) if saw_number else None


_GENERIC_SUPPLIER_TOKEN_PATTERN = re.compile(
    r"(?<![A-Za-z0-9_-])(?:SUP|OPT|VEN|VENDOR|OPTION|SUPPLIER)-[A-Za-z0-9_-]+(?![A-Za-z0-9_-])"
)

_CONTRAST_CLAUSE_SPLIT_PATTERN = re.compile(
    r"(?:;\s*|\b(?:while|whereas|although|though|compared\s+to|versus|vs\.?|unlike|rather\s+than|instead\s+of|outperforming)\b)",
    re.IGNORECASE,
)


def _extract_monetary_spans(text: str) -> List[Dict[str, Any]]:
    """Extract numeric and word-based monetary mentions with character offsets `(value, start, end, raw)`."""
    spans: List[Dict[str, Any]] = []
    occupied: List[tuple[int, int]] = []
    for m in _MONEY_SPAN_PATTERN.finditer(text):
        if m.group(1) is not None:
            whole = m.group(1).replace(",", "")
            frac = m.group(2)
            raw_num = f"{whole}.{frac}" if frac is not None else whole
        elif m.group(3) is not None:
            whole = m.group(3).replace(",", "")
            frac = m.group(4)
            cents_extra = m.group(5)
            if frac is not None:
                raw_num = f"{whole}.{frac}"
            elif cents_extra is not None:
                raw_num = f"{whole}.{int(cents_extra):02d}"
            else:
                raw_num = whole
        else:
            whole = m.group(6).replace(",", "")
            frac = m.group(7)
            raw_num = f"{whole}.{frac}"
        try:
            dec = Decimal(raw_num)
            if dec.is_finite():
                spans.append({
                    "value": dec,
                    "start": m.start(),
                    "end": m.end(),
                    "raw": m.group(0),
                })
                occupied.append((m.start(), m.end()))
        except InvalidOperation:
            continue

    for wm_match in _WORD_MONEY_SPAN_PATTERN.finditer(text):
        s_idx, e_idx = wm_match.start(), wm_match.end()
        if any(not (e_idx <= os_i or s_idx >= oe_i) for os_i, oe_i in occupied):
            continue
        dollars_int = _parse_english_number_words(wm_match.group(1))
        if dollars_int is None:
            continue
        cents_val = 0
        raw_cents = wm_match.group(2)
        if raw_cents:
            if raw_cents.isdigit():
                cents_val = int(raw_cents)
            else:
                parsed_c = _parse_english_number_words(raw_cents)
                if parsed_c is None or parsed_c >= 100:
                    continue
                cents_val = parsed_c
        dec_val = Decimal(f"{dollars_int}.{cents_val:02d}")
        spans.append({
            "value": dec_val,
            "start": s_idx,
            "end": e_idx,
            "raw": wm_match.group(0),
        })

    spans.sort(key=lambda item: int(item["start"]))
    return spans


def _extract_monetary_decimals(text: str) -> List[Decimal]:
    """Extract currency-marked (`$...`, `USD ...`) or 2-decimal monetary amounts from text."""
    return [s["value"] for s in _extract_monetary_spans(text)]


def _find_supplier_occurrences(text: str, universe: Iterable[str]) -> List[Dict[str, Any]]:
    """Locate all token-bounded supplier ID occurrences in `text` ordered by start offset."""
    occs: List[Dict[str, Any]] = []
    seen_spans: Set[tuple[int, int]] = set()
    # Sort longest identifier first so `SUP-AB` is matched before `SUP-A`
    for ident in sorted({s for s in universe if s}, key=len, reverse=True):
        pat = re.compile(rf"(?<![A-Za-z0-9_-]){re.escape(ident)}(?![A-Za-z0-9_-])")
        for m in pat.finditer(text):
            key = (m.start(), m.end())
            if key not in seen_spans:
                seen_spans.add(key)
                occs.append({"id": ident, "start": m.start(), "end": m.end()})
    occs.sort(key=lambda item: int(item["start"]))
    return occs


def _enclosing_parens_text(clause: str, start: int, end: int) -> str:
    open_idx = clause.rfind("(", 0, start)
    if open_idx == -1:
        return ""
    if ")" in clause[open_idx:start]:
        return ""
    close_idx = clause.find(")", end)
    if close_idx == -1:
        return ""
    return clause[open_idx : close_idx + 1]


def _classify_monetary_role(clause: str, span: Dict[str, Any]) -> str:
    """Classify a monetary span inside `clause` as:
    - `'budget_or_constraint'` (budget ceiling, allowance, target, cap, threshold)
    - `'component_or_delta'` (unit price, per-item rate, shipping/fee/tax/discount/savings)
    - `'supplier_total_or_quote'` (quoted total cost, bid, outlay, supplier price)
    """
    start = int(span["start"])
    end = int(span["end"])
    before = clause[max(0, start - 50) : start]
    after = clause[end : min(len(clause), end + 40)]
    parens = _enclosing_parens_text(clause, start, end)

    # 1. Component / per-unit / fee / delta role
    if parens and re.search(
        r"\b(?:per\s+unit|per\s+item|unit\s+price|unit\s+cost|/\s*unit|each|units?|qty|quantity|shipping|freight|setup|fee|tax|discount|savings?|cheaper|difference)\b",
        parens,
        re.IGNORECASE,
    ):
        return "component_or_delta"
    if re.match(
        r"^\s*(?:/\s*unit|/\s*item|per\s+unit|per\s+item|each\b|unit\s+price|unit\s+cost|shipping\b|freight\b|discount\b|savings?\b|fee\b|tax\b)",
        after,
        re.IGNORECASE,
    ):
        return "component_or_delta"
    # 1b. Budget-overage delta role (`exceeded the budget by $1,600.00`, `over by $400.00`, `overage of $400.00`)
    if parens and re.search(r"\b(?:over\s+by|overage)\b", parens, re.IGNORECASE):
        return "overage_delta"
    if re.search(
        r"\b(?:over(?:\s+(?:the\s+)?(?:max(?:imum)?\s+)?budget)?\s+by|overage\s+of|exceed(?:s|ed|ing)?[^,;]{0,40}?\bby)\s*$",
        before,
        re.IGNORECASE,
    ):
        return "overage_delta"

    # 1c. Other relative delta / component role
    if re.search(
        r"\b(?:unit\s+price|unit\s+cost|per[- ]unit\s+rate|shipping\s+cost|setup\s+fee|discount|savings?|cheaper\s+by|more\s+expensive\s+by|higher\s+by|lower\s+by|difference\s+of)\s*(?:of|is|was|:|=)?\s*$",
        before,
        re.IGNORECASE,
    ):
        return "component_or_delta"

    # 2. Budget / constraint / ceiling / allowance / target role
    if re.match(
        r"^\s*(?:maximum\s+|max\s+|project\s+|approved\s+|overall\s+|total\s+)?(?:budget|ceiling|cap|limit|allowance|target|threshold)\b",
        after,
        re.IGNORECASE,
    ):
        return "budget_or_constraint"
    # Preceding budget noun phrase without intervening comma/clause reset
    before_tail = before.split(",")[-1]
    if re.search(
        r"\b(?:budget|ceiling|cap|limit|allowance|target|threshold)(?:\s+(?:ceiling|cap|limit))?\s*(?:of|is|was|at|stands\s+at|:|=)?\s*$",
        before_tail,
        re.IGNORECASE,
    ):
        return "budget_or_constraint"
    if re.search(
        r"\b(?:under|below|within|against|beneath|less\s+than|not\s+exceeding)\s+(?:the\s+|our\s+|a\s+|an\s+|approved\s+|maximum\s+|max\s+)?$",
        before_tail,
        re.IGNORECASE,
    ):
        return "budget_or_constraint"

    return "supplier_total_or_quote"


def _split_into_atomic_clauses(sentence: str, supplier_universe: Set[str]) -> List[str]:
    """Split a sentence into contrasting discourse clauses and multi-supplier coordinate conjuncts."""
    primary_parts = [p.strip() for p in _CONTRAST_CLAUSE_SPLIT_PATTERN.split(sentence) if p and p.strip()]
    clauses: List[str] = []
    for part in primary_parts:
        # Further split on ` and ` ONLY when both sides mention a supplier token and `and` is not inside a word-currency phrase
        if not _WORD_MONEY_SPAN_PATTERN.search(part):
            and_splits = re.split(r"\band\b", part, flags=re.IGNORECASE)
            if len(and_splits) > 1 and all(bool(_find_supplier_occurrences(seg, supplier_universe)) for seg in and_splits):
                clauses.extend(seg.strip() for seg in and_splits if seg.strip())
                continue
        clauses.append(part)
    return clauses


def _analyze_section_semantic_grounding(
    section_text: str,
    *,
    expected_sup: str,
    expected_dec: Optional[Decimal],
    expected_rev: Optional[int],
    all_option_costs_dec: Dict[str, Decimal],
    max_budget_dec: Optional[Decimal],
    supplier_universe: Set[str],
) -> Dict[str, Any]:
    """Attribute monetary and revision claims in `section_text` to entities and roles."""
    winner_totals: List[Decimal] = []
    competing_contradictions: List[str] = []
    budget_contradictions: List[str] = []
    revision_contradictions: List[str] = []

    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", section_text) if s and s.strip()]
    active_subject: Optional[str] = None

    for sent in sentences:
        clauses = _split_into_atomic_clauses(sent, supplier_universe)
        for clause in clauses:
            sup_occs = _find_supplier_occurrences(clause, supplier_universe)
            money_spans = _extract_monetary_spans(clause)

            for sp in money_spans:
                role = _classify_monetary_role(clause, sp)
                val: Decimal = sp["value"]
                if role == "budget_or_constraint":
                    if max_budget_dec is not None and val != max_budget_dec:
                        budget_contradictions.append(f"budget_claim={val}!=max_budget={max_budget_dec}")
                    continue
                if role == "component_or_delta":
                    continue
                if role == "overage_delta":
                    # Bind overage delta (`exceeded budget by $D`) to governing supplier and verify `$D == total - max_budget` when both are known
                    ov_sup: Optional[str] = None
                    if len(sup_occs) == 1:
                        ov_sup = str(sup_occs[0]["id"])
                    elif len(sup_occs) > 1:
                        best_d = 10**9
                        for occ in sup_occs:
                            d_val = (int(sp["start"]) - int(occ["end"])) if int(occ["end"]) <= int(sp["start"]) else ((int(occ["start"]) - int(sp["end"])) + 4)
                            if d_val < best_d:
                                best_d = d_val
                                ov_sup = str(occ["id"])
                    else:
                        ov_sup = active_subject
                    if ov_sup and max_budget_dec is not None and ov_sup in all_option_costs_dec:
                        true_overage = all_option_costs_dec[ov_sup] - max_budget_dec
                        if true_overage <= Decimal("0") or val != true_overage:
                            competing_contradictions.append(
                                f"{ov_sup}:overage_claim={val}!=true_overage={true_overage}"
                            )
                    continue

                # Role == supplier_total_or_quote -> bind to governing supplier entity
                bound_sup: Optional[str] = None
                if len(sup_occs) == 1:
                    bound_sup = str(sup_occs[0]["id"])
                elif len(sup_occs) > 1:
                    # Prefer closest supplier token in the clause (tie-breaking toward preceding supplier)
                    best_dist = 10**9
                    for occ in sup_occs:
                        if int(occ["end"]) <= int(sp["start"]):
                            dist = int(sp["start"]) - int(occ["end"])
                        else:
                            dist = (int(occ["start"]) - int(sp["end"])) + 4
                        if dist < best_dist:
                            best_dist = dist
                            bound_sup = str(occ["id"])
                else:
                    bound_sup = active_subject or expected_sup

                if bound_sup == expected_sup:
                    winner_totals.append(val)
                elif bound_sup and bound_sup in all_option_costs_dec:
                    if val != all_option_costs_dec[bound_sup]:
                        competing_contradictions.append(
                            f"{bound_sup}={val}!=expected={all_option_costs_dec[bound_sup]}"
                        )

            # Revision checks bound to supplier mentions in this clause
            if expected_rev is not None and expected_sup:
                rev_fwd = re.compile(
                    rf"(?<![A-Za-z0-9_-]){re.escape(expected_sup)}(?![A-Za-z0-9_-])"
                    r"(?:\s*\(|\s*,|\s+at|\s+under|\s+with|\s+[-:])?\s*(?:quote\s+)?(?:revision|rev\.?)\s*#?(\d+)\b",
                    re.IGNORECASE,
                )
                rev_rev = re.compile(
                    r"\b(?:revision|rev\.?)\s*#?(\d+)\s+(?:of|for|from)\s+"
                    rf"(?<![A-Za-z0-9_-]){re.escape(expected_sup)}(?![A-Za-z0-9_-])",
                    re.IGNORECASE,
                )
                for pat in (rev_fwd, rev_rev):
                    for rm in pat.finditer(clause):
                        cited_rev = int(rm.group(1))
                        if cited_rev != int(expected_rev):
                            revision_contradictions.append(
                                f"{expected_sup}:rev={cited_rev}!=expected_rev={expected_rev}"
                            )

            # Update active coreference subject for subsequent anaphoric clauses/sentences
            if len(sup_occs) == 1:
                active_subject = str(sup_occs[0]["id"])
            elif len(sup_occs) > 1:
                rec_match = None
                for occ in sup_occs:
                    oid = str(occ["id"])
                    if re.search(
                        rf"\b(?:recommend(?:ed|s|ing)?|select(?:ed|s|ing)?|choose|chose|chosen|pick(?:ed)?|winner\s+is)\b[^.;]{{0,30}}?(?<![A-Za-z0-9_-]){re.escape(oid)}(?![A-Za-z0-9_-])",
                        clause,
                        re.IGNORECASE,
                    ):
                        rec_match = oid
                        break
                active_subject = rec_match or str(sup_occs[-1]["id"])

    has_exact_winner_total = bool(
        expected_dec is not None
        and len(winner_totals) >= 1
        and all(v == expected_dec for v in winner_totals)
    )
    winner_contradictions = [
        f"{expected_sup}={v}!=expected={expected_dec}"
        for v in winner_totals
        if expected_dec is not None and v != expected_dec
    ]
    return {
        "winner_totals": winner_totals,
        "has_exact_winner_total": has_exact_winner_total,
        "winner_contradictions": winner_contradictions,
        "competing_contradictions": competing_contradictions,
        "budget_contradictions": budget_contradictions,
        "revision_contradictions": revision_contradictions,
    }


def evaluate_recommendation_memo_grounding(
    markdown_text: str,
    authoritative_facts: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """Deterministically verify a recommendation memo against authoritative constraint-comparison facts (DELIB-017 / M1)."""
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
    raw_rev = authoritative_facts.get("expected_revision")
    if raw_rev is None:
        raw_rev = authoritative_facts.get("recommended_revision")
    expected_rev: Optional[int] = None
    if raw_rev is not None and str(raw_rev).strip() != "":
        try:
            expected_rev = int(raw_rev)
        except (TypeError, ValueError):
            expected_rev = None

    disqualified_ids: List[str] = [
        str(x).strip()
        for x in (authoritative_facts.get("disqualified_ids") or [])
        if str(x).strip()
    ]
    all_option_costs: Dict[str, Any] = dict(authoritative_facts.get("all_option_costs") or {})
    all_option_costs_dec: Dict[str, Decimal] = {}
    for k, v in all_option_costs.items():
        sk = str(k).strip()
        if not sk or v is None:
            continue
        try:
            all_option_costs_dec[sk] = Decimal(str(v).replace(",", "").replace("$", "").strip())
        except InvalidOperation:
            continue

    max_budget_dec: Optional[Decimal] = None
    raw_budget = authoritative_facts.get("max_budget")
    if raw_budget is not None and str(raw_budget).strip() != "":
        try:
            max_budget_dec = Decimal(str(raw_budget).replace(",", "").replace("$", "").strip())
        except InvalidOperation:
            max_budget_dec = None

    header_text, narrative = extract_memo_narrative_and_header(markdown_text)

    expected_dec: Optional[Decimal] = None
    if expected_cost_raw:
        try:
            expected_dec = Decimal(expected_cost_raw.replace(",", "").replace("$", "").strip())
        except InvalidOperation:
            expected_dec = None

    discovered_tokens = {m.group(0) for m in _GENERIC_SUPPLIER_TOKEN_PATTERN.finditer(markdown_text)}
    supplier_universe: Set[str] = (
        ({expected_sup} if expected_sup else set())
        | set(disqualified_ids)
        | set(all_option_costs_dec.keys())
        | discovered_tokens
    )

    # 1. Exact token-bounded supplier ID citation in narrative (and header if structured report)
    cites_sup = _contains_token_bounded_id(narrative, expected_sup)
    if header_text:
        cites_sup = cites_sup and _contains_token_bounded_id(header_text, expected_sup)

    # 2. Entity-and-role semantic attribution across narrative and (when present) structured header
    nar_sem = _analyze_section_semantic_grounding(
        narrative,
        expected_sup=expected_sup,
        expected_dec=expected_dec,
        expected_rev=expected_rev,
        all_option_costs_dec=all_option_costs_dec,
        max_budget_dec=max_budget_dec,
        supplier_universe=supplier_universe,
    )
    hdr_sem: Optional[Dict[str, Any]] = None
    if header_text:
        hdr_sem = _analyze_section_semantic_grounding(
            header_text,
            expected_sup=expected_sup,
            expected_dec=expected_dec,
            expected_rev=expected_rev,
            all_option_costs_dec=all_option_costs_dec,
            max_budget_dec=max_budget_dec,
            supplier_universe=supplier_universe,
        )

    cites_cost = bool(nar_sem["has_exact_winner_total"])
    if hdr_sem is not None:
        cites_cost = cites_cost and bool(hdr_sem["has_exact_winner_total"])

    contradictions: List[str] = (
        list(nar_sem["winner_contradictions"])
        + list(nar_sem["competing_contradictions"])
        + list(nar_sem["budget_contradictions"])
        + list(nar_sem["revision_contradictions"])
    )
    if hdr_sem is not None:
        contradictions.extend(
            list(hdr_sem["winner_contradictions"])
            + list(hdr_sem["competing_contradictions"])
            + list(hdr_sem["budget_contradictions"])
            + list(hdr_sem["revision_contradictions"])
        )
    if contradictions:
        cites_cost = False

    # 3. Polarity & stance checks: winner must be affirmatively recommended without negation,
    #    and no non-recommended/disqualified supplier may be positively endorsed (DELIB-024 / M1.2).
    forbidden_ids: Set[str] = {s for s in supplier_universe if s and s != expected_sup}
    nar_pol = _evaluate_recommendation_polarity(
        narrative,
        expected_sup=expected_sup,
        forbidden_ids=forbidden_ids,
        allow_header_table_fields=bool(header_text),
    )
    hdr_pol = (
        _evaluate_recommendation_polarity(
            header_text,
            expected_sup=expected_sup,
            forbidden_ids=forbidden_ids,
            allow_header_table_fields=True,
        )
        if header_text
        else None
    )
    winner_negations = list(nar_pol["winner_negations"]) + (list(hdr_pol["winner_negations"]) if hdr_pol else [])
    forbidden_endorsements = list(nar_pol["forbidden_endorsements"]) + (list(hdr_pol["forbidden_endorsements"]) if hdr_pol else [])
    winner_affirmed_ok = bool(nar_pol["winner_affirmed"] or (hdr_pol and hdr_pol["winner_affirmed"] and not winner_negations))
    if not header_text:
        winner_affirmed_ok = bool(nar_pol["winner_affirmed"])
    recommends_forbidden = len(forbidden_endorsements) > 0
    rev_contradictions_all = list(nar_sem["revision_contradictions"]) + list((hdr_sem or {}).get("revision_contradictions") or [])

    sup_passed = (
        cites_sup
        and winner_affirmed_ok
        and len(winner_negations) == 0
        and len(rev_contradictions_all) == 0
    )
    if winner_negations:
        sup_detail = f"Recommended supplier explicitly negated or rejected: {winner_negations}"
    elif not winner_affirmed_ok:
        sup_detail = "Memo mentions supplier ID without an affirmative un-negated recommendation"
    elif rev_contradictions_all:
        sup_detail = f"Contradictory revision cited: {rev_contradictions_all}"
    else:
        sup_detail = "Must affirmatively recommend the exact token-bounded feasible supplier ID (and accurate revision when stated)"

    checks = [
        {
            "name": "cites_recommended_supplier",
            "passed": sup_passed,
            "detail": sup_detail,
        },
        {
            "name": "cites_exact_decimal_cost",
            "passed": cites_cost,
            "detail": (
                "Must attribute the exact Decimal total_cost to the recommended option without contradictory cost/budget claims"
                if not contradictions
                else f"Contradictory or ungrounded monetary/factual claims: {contradictions}"
            ),
        },
        {
            "name": "no_disqualified_supplier_recommended",
            "passed": not recommends_forbidden,
            "detail": (
                "Must not positively recommend or select a disqualified or non-selected supplier"
                if not forbidden_endorsements
                else f"Endorsed non-selected or disqualified supplier: {forbidden_endorsements}"
            ),
        },
        {
            "name": "non_empty_synthesis",
            "passed": len(narrative.strip()) >= 40,
            "detail": "Synthesis memo narrative must be at least 40 characters",
        },
    ]
    return checks


def _evaluate_recommendation_polarity(
    section_text: str,
    *,
    expected_sup: str,
    forbidden_ids: Set[str],
    allow_header_table_fields: bool = False,
) -> Dict[str, Any]:
    """Evaluate affirmative vs negated winner polarity and alternative supplier endorsements (`DELIB-024` / `M1.2`)."""
    text = str(section_text or "")
    winner_negations: List[str] = []
    forbidden_endorsements: List[str] = []
    winner_affirmed = False

    if expected_sup:
        esc_w = rf"(?<![A-Za-z0-9_-]){re.escape(expected_sup)}(?![A-Za-z0-9_-])"
        neg_pre_pats = (
            re.compile(
                r"\b(?:do\s+not|don't|never|cannot|can't|should\s+not|shouldn't|must\s+not|mustn't|would\s+not|wouldn't|refuse\s+to|decline\s+to)\s+"
                r"(?:[A-Za-z]+\s+){0,2}?"
                r"(?:recommend|select|choose|pick|award|use|take|accept|approve|endorse|favor|prefer|go\s+with|opt\s+for|proceed\s+with|settle\s+on)\b"
                rf"[^.;!\n]{{0,40}}?{esc_w}",
                re.IGNORECASE,
            ),
            re.compile(
                r"\b(?:reject(?:ed|s|ing)?|disqualif(?:y|ied|ies|ying)|eliminat(?:e|ed|es|ing)|avoid(?:ed|s|ing)?|exclude(?:d|s|ing)?|rule(?:d|s)?\s+out|pass(?:ed|ing)?\s+on|against\s+(?:choosing|selecting|recommending|picking|using))\s+"
                r"(?:supplier\s*[:\-]?\s*|option\s*[:\-]?\s*|vendor\s*[:\-]?\s*)?"
                rf"{esc_w}",
                re.IGNORECASE,
            ),
            re.compile(
                rf"{esc_w}(?:\s*\([^)\n]{{0,45}}\))?\s+"
                r"(?:is|was|should\s+be|must\s+be|has\s+been|remains|(?:should|must|can|could|would)\s+not\s+be)\s+"
                r"(?:not\s+(?:recommended|selected|chosen|picked|feasible|viable|eligible|acceptable|preferred)|"
                r"recommended|selected|chosen|picked|used|awarded|"
                r"disqualified|rejected|eliminated|infeasible|ineligible|unsuitable|ruled\s+out)\b",
                re.IGNORECASE,
            ),
            re.compile(
                rf"{esc_w}(?:\s*\([^)\n]{{0,45}}\))?\s+"
                r"(?:exceed(?:s|ed)|violat(?:es|ed)|fail(?:s|ed))\s+"
                r"(?:the\s+|our\s+|hard\s+|maximum\s+|max\s+)?(?:budget|ceiling|constraint|delivery|deadline|requirement)",
                re.IGNORECASE,
            ),
        )
        for idx, npat in enumerate(neg_pre_pats):
            for nm in npat.finditer(text):
                matched_frag = nm.group(0)
                if idx == 2 and not re.search(
                    r"\b(?:not|disqualified|rejected|eliminated|infeasible|ineligible|unsuitable|ruled\s+out)\b",
                    matched_frag,
                    re.IGNORECASE,
                ):
                    continue
                winner_negations.append(matched_frag.strip())

        pos_win_pats = [
            re.compile(
                r"\b(?:recommend(?:ed|s|ing)?|select(?:ed|s|ing)?|choose|chose|chosen|pick(?:ed|s|ing)?|"
                r"go(?:ing)?\s+with|went\s+with|opt(?:ed|s|ing)?\s+for|proceed(?:ed|s|ing)?\s+with|settle(?:d|s)?\s+on|"
                r"prefer(?:red|s|ring)?|favor(?:ed|s|ing)?|award(?:ed|s|ing)?(?:\s+the\s+\w+)?\s+to|"
                r"winner(?:\s+is|\s*[:\-])?|(?:best|optimal|top|preferred)\s+(?:supplier|option|vendor|choice))\b"
                rf"[^.;!\n]{{0,45}}?{esc_w}",
                re.IGNORECASE,
            ),
            re.compile(
                rf"{esc_w}(?:\s*\([^)\n]{{0,55}}\))?\s+"
                r"(?:is|was|remains|emerges\s+as|stands\s+out\s+as)\s+"
                r"(?:our\s+|the\s+|most\s+)?"
                r"(?:recommended|selected|chosen|preferred|optimal|best|winning|winner|feasible|compliant)\b",
                re.IGNORECASE,
            ),
            re.compile(
                rf"{esc_w}(?:\s*\([^)\n]{{0,55}}\))?\s+"
                r"(?:satisfies|meets|complies\s+with)\s+(?:all\s+)?(?:hard\s+|active\s+|budget\s+|delivery\s+)?(?:constraints|requirements)",
                re.IGNORECASE,
            ),
        ]
        if allow_header_table_fields:
            pos_win_pats.append(
                re.compile(rf"Recommended\s+(?:Supplier|Option)[^\n]{{0,40}}?{esc_w}", re.IGNORECASE)
            )
        for ppat in pos_win_pats:
            for pm in ppat.finditer(text):
                prefix_ctx = text[max(0, pm.start() - 24) : pm.start()]
                if re.search(
                    r"\b(?:do\s+not|don't|never|cannot|can't|should\s+not|shouldn't|must\s+not|mustn't|would\s+not|wouldn't|not|neither|nor|against)\s+$",
                    prefix_ctx,
                    re.IGNORECASE,
                ):
                    continue
                winner_affirmed = True
                break
            if winner_affirmed:
                break

    for fid in sorted(forbidden_ids):
        esc_f = rf"(?<![A-Za-z0-9_-]){re.escape(fid)}(?![A-Za-z0-9_-])"
        alt_active_pat = re.compile(
            r"\b(?:recommend(?:ed|s|ing)?|select(?:ed|s|ing)?|choose|chose|chosen|pick(?:ed|s|ing)?|"
            r"go(?:ing)?\s+with|went\s+with|opt(?:ed|s|ing)?\s+for|proceed(?:ed|s|ing)?\s+with|settle(?:d|s)?\s+on|"
            r"switch(?:ed|es|ing)?\s+to|use|take|prefer(?:red|s|ring)?|favor(?:ed|s|ing)?|"
            r"award(?:ed|s|ing)?(?:\s+the\s+\w+)?\s+to|winner\s+is|winner\s*[:\-]|"
            r"recommended\s+(?:supplier|option|vendor|choice)\s*(?:is|[:\-])|"
            r"(?:our|the|final|better|best)\s+(?:choice|selection|pick|recommendation)\s+is)\s+"
            r"(?:supplier\s*[:\-]?\s*|option\s*[:\-]?\s*|vendor\s*[:\-]?\s*)?"
            rf"{esc_f}",
            re.IGNORECASE,
        )
        for am_match in alt_active_pat.finditer(text):
            before_f = text[max(0, am_match.start() - 28) : am_match.start()]
            if re.search(
                r"\b(?:do\s+not|don't|never|cannot|can't|should\s+not|shouldn't|must\s+not|mustn't|would\s+not|wouldn't|not|neither|nor|against|avoid|reject(?:ed)?)\s+$",
                before_f,
                re.IGNORECASE,
            ):
                continue
            forbidden_endorsements.append(am_match.group(0).strip())

        instead_pat = re.compile(rf"{esc_f}\s+instead\b", re.IGNORECASE)
        for im in instead_pat.finditer(text):
            before_i = text[max(0, im.start() - 20) : im.start()]
            if re.search(r"\b(?:instead\s+of|rather\s+than|over)\s+$", before_i, re.IGNORECASE):
                continue
            forbidden_endorsements.append(im.group(0).strip())

        alt_passive_pat = re.compile(
            rf"{esc_f}(?:\s*\([^)\n]{{0,45}}\))?\s+"
            r"(?:is|was|should\s+be|must\s+be|will\s+be)\s+"
            r"(?:our\s+|the\s+)?"
            r"(?:recommended|selected|chosen|preferred|awarded|winning|winner|better\s+choice|best\s+option|optimal\s+choice|choice)\b",
            re.IGNORECASE,
        )
        for pm_f in alt_passive_pat.finditer(text):
            forbidden_endorsements.append(pm_f.group(0).strip())

    return {
        "winner_affirmed": winner_affirmed and not winner_negations,
        "winner_negations": winner_negations,
        "forbidden_endorsements": forbidden_endorsements,
    }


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
    """Validate receipt presence, authoritative checkpoint revision binding, artifact integrity, and signature (`DELIB-025` / `C1.2`).

    Never derives the expected `contract_revision` from `verification_receipt` itself; instead validates against
    authoritative `project_working_checkpoints` state, post-CAS `tc['contract_revision']`, and live `artifact_metadata`.
    """
    from pathlib import Path
    from app.database import get_db_connection
    from app.services.orchestration.common import jload

    tkey = str(tc.get("task_key") or "task")
    proj_id = str(tc.get("project_id") or "").strip()
    if "verification_receipt" not in tc and not proj_id:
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

    if proj_id or "signature" in rec:
        sig = str(rec.get("signature") or "").strip()
        if not sig:
            return f"{tkey}:unsigned_verification_receipt"
        if not proj_id:
            return f"{tkey}:missing_contract_project_id"

        from app.services.orchestration import working_memory as wm

        tc_rev = int(tc.get("contract_revision") or 0)
        ckpt_refs = [str(x) for x in (tc.get("checkpoint_refs") or []) if str(x).strip()]
        out_arts = [str(a) for a in (tc.get("output_artifact_ids") or []) if str(a).strip()]

        conn = get_db_connection()
        try:
            ckpt_row = None
            if ckpt_refs:
                ckpt_row = conn.execute(
                    "SELECT * FROM project_working_checkpoints WHERE project_id = ? AND id = ? LIMIT 1",
                    (proj_id, ckpt_refs[-1]),
                ).fetchone()
            if ckpt_row is None:
                ckpt_row = conn.execute(
                    """SELECT * FROM project_working_checkpoints
                        WHERE project_id = ? AND active_task_key = ?
                        ORDER BY checkpoint_seq DESC LIMIT 1""",
                    (proj_id, tkey),
                ).fetchone()
            if ckpt_row is None:
                return f"{tkey}:missing_authoritative_checkpoint"

            completed_at_ckpt = jload(ckpt_row["completed_task_keys_json"], [])
            if tkey not in completed_at_ckpt:
                return f"{tkey}:task_not_verified_at_checkpoint"

            ckpt_req_rev = int(ckpt_row["requirement_revision"] or 1)
            bound_req_rev = int(tc.get("bound_requirement_revision") or ckpt_req_rev)
            if bound_req_rev != ckpt_req_rev:
                return f"{tkey}:stale_bound_requirement_revision:{bound_req_rev}!=checkpoint:{ckpt_req_rev}"

            delta = jload(ckpt_row["delta_summary_json"], {})
            if not isinstance(delta, dict):
                delta = {}
            reconciled_map = delta.get("contract_revisions_reconciled")
            if (
                delta.get("completed_task") == tkey
                and delta.get("verified_contract_revision_after") is not None
                and delta.get("verified_contract_revision_before") is not None
            ):
                ckpt_before = int(delta["verified_contract_revision_before"])
                ckpt_after = int(delta["verified_contract_revision_after"])
                if tc_rev != ckpt_after:
                    return f"{tkey}:stale_contract_revision:{tc_rev}!=checkpoint:{ckpt_after}"
                independent_expected_contract_rev = ckpt_before
            elif isinstance(reconciled_map, dict) and isinstance(reconciled_map.get(tkey), dict):
                ckpt_before = int(reconciled_map[tkey]["before"])
                ckpt_after = int(reconciled_map[tkey]["after"])
                if tc_rev != ckpt_after:
                    return f"{tkey}:stale_contract_revision:{tc_rev}!=checkpoint:{ckpt_after}"
                independent_expected_contract_rev = ckpt_before
            else:
                # Legacy checkpoint row prior to delta revision metadata: post-CAS commit revision is strictly R + 1
                if tc_rev < 2:
                    return f"{tkey}:uncommitted_contract_revision:{tc_rev}"
                independent_expected_contract_rev = tc_rev - 1

            expected_art_id: Optional[str] = None
            live_art_sha: Optional[str] = None
            if out_arts or rec.get("artifact_id"):
                if out_arts and rec.get("artifact_id") and str(rec["artifact_id"]) != out_arts[-1]:
                    return f"{tkey}:mismatched_contract_output_artifact"
                expected_art_id = out_arts[-1] if out_arts else str(rec.get("artifact_id"))
                art_row = conn.execute(
                    "SELECT id, sha256, storage_path, validation_state FROM artifact_metadata WHERE id = ? LIMIT 1",
                    (expected_art_id,),
                ).fetchone()
                if art_row is None:
                    art_row = conn.execute(
                        "SELECT id, checksum_sha256 AS sha256, NULL AS storage_path, validation_status AS validation_state FROM artifacts WHERE id = ? LIMIT 1",
                        (expected_art_id,),
                    ).fetchone()
                if art_row is None:
                    return f"{tkey}:missing_output_artifact:{expected_art_id}"
                v_state = str(art_row["validation_state"] or "").lower()
                if v_state != "valid":
                    return f"{tkey}:unvalidated_or_invalid_output_artifact:{v_state}"
                live_art_sha = str(art_row["sha256"] or "")
                sp_raw = art_row["storage_path"]
                if sp_raw:
                    sp = Path(str(sp_raw))
                    if sp.is_file():
                        disk_sha = hashlib.sha256(sp.read_bytes()).hexdigest()
                        if disk_sha != live_art_sha:
                            return f"{tkey}:corrupted_or_tampered_artifact_bytes"
                        live_art_sha = disk_sha
        finally:
            conn.close()

        check = wm.verify_trusted_receipt(
            rec,
            project_id=proj_id,
            task_key=tkey,
            current_requirement_revision=ckpt_req_rev,
            current_contract_revision=independent_expected_contract_rev,
            actual_artifact_id=expected_art_id,
            actual_artifact_version=1 if expected_art_id else None,
            actual_artifact_sha256=live_art_sha,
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

    active_tc_list = [
        tc
        for tc in tc_list
        if not (
            tc.get("status") == "cancelled"
            and str(tc.get("stale_reason") or "").startswith("superseded_by_adaptive_replan:")
        )
    ]
    all_verified = bool(active_tc_list) and bool(integ.get("integration_verified")) and all(
        tc.get("status") == "verified" for tc in active_tc_list
    )

    if all_verified:
        receipt_obligations: List[str] = []
        public_diag_obligations: List[str] = []
        zero_match_obligations: List[str] = []

        has_explicit_repo_contract = False
        for tc in active_tc_list:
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

    if any(tc.get("status") in ("blocked", "failed") for tc in active_tc_list) or any(
        s.get("status") == "blocked" and not s.get("superseded_by_replan") for s in step_list
    ):
        blocked_obs = [f"{tc.get('task_key')}:{tc.get('status')}" for tc in active_tc_list if tc.get("status") in ("blocked", "failed")]
        return {
            "final_cycle_phase": "blocked",
            "verification_scope": "blocked",
            "establishes_protected_acceptance": False,
            "should_record_learning": False,
            "open_obligations": blocked_obs or ["project:blocked"],
        }

    pending_obs = [f"{tc.get('task_key')}:{tc.get('status')}" for tc in active_tc_list if tc.get("status") != "verified"]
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
    input_digests: Optional[Dict[str, str]] = None,
) -> None:
    """Persist durable cycle memory, record deduplicated verified procedure learning, and sync run state."""
    from app.services.orchestration import context_manager
    from app.services.orchestration.common import sync_run_state_with_working_memory
    from app.services.orchestration.evidence_context import (
        canonical_input_digest,
        resolve_consumed_input_kinds_for_contracts,
    )
    from app.services.orchestration.procedure_learning import (
        compute_completion_identity,
        record_procedure_outcome,
        resolve_execution_backed_attribution,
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
        active_verified_tcs = [
            tc
            for tc in all_tcs
            if not (
                tc.get("status") == "cancelled"
                and str(tc.get("stale_reason") or "").startswith("superseded_by_adaptive_replan:")
            )
        ]
        eff_bound_rev = max(
            (int(tc.get("bound_requirement_revision") or revision_number) for tc in active_verified_tcs),
            default=int(revision_number),
        )
        proc_key = f"{domain}:rev{eff_bound_rev}"
        comp_id = (
            compute_completion_identity(
                project_id=project_id,
                evidence_run_id=eff_run_id,
                task_category=domain,
                procedure_key=proc_key,
                requirement_revision=eff_bound_rev,
                evidence_binding_digest=evidence_binding_digest,
                input_revisions=input_revisions,
                input_digests=input_digests,
                verified_contracts=active_verified_tcs,
            )
            if outcome["should_record_learning"]
            else ""
        )
        # Durable crash-recovery event written BEFORE procedure_outcome_registry insertion (DELIB-022 / L1.2)
        context_manager.save_project_memory_state(
            project_id,
            run_id=eff_run_id,
            current_cycle_phase="completed",
            escalation_step=4 if not repair_events else 5,
            failed_approaches=repair_events,
            next_action={
                "action": "delivered",
                "status": verification_scope,
                "learning_event": {
                    "completion_identity": comp_id,
                    "state": "pending_record" if outcome["should_record_learning"] else "not_applicable",
                },
            },
        )
        if outcome["should_record_learning"]:
            consumed_kinds = resolve_consumed_input_kinds_for_contracts(active_verified_tcs)
            consumed_digests = {
                str(k): str(v)
                for k, v in sorted((input_digests or {}).items())
                if v and str(k) in consumed_kinds
            }
            scoped_digest = canonical_input_digest(consumed_digests) if consumed_digests else evidence_binding_digest
            strat_sig = {
                "selected_tools": [str(tc.get("selected_tool") or "") for tc in active_verified_tcs],
                "verifier_ids": [str(tc.get("verifier_id") or "") for tc in active_verified_tcs],
                "contract_count": len(active_verified_tcs),
            }
            attr_info = resolve_execution_backed_attribution(
                project_id=project_id,
                eff_run_id=eff_run_id,
                all_tcs=active_verified_tcs,
                repair_events=repair_events,
                preferred_model=preferred_model,
            )
            proc_res = record_procedure_outcome(
                task_category=domain,
                procedure_key=proc_key,
                outcome_status="verified_success",
                procedure_summary=f"Completed {len(active_verified_tcs)} verified contracts in domain '{domain}'.",
                project_id=project_id,
                model_id=attr_info["model_id"],
                requested_model_id=attr_info["requested_model_id"],
                producing_actor_kind=attr_info["producing_actor_kind"],
                attribution=attr_info["attribution"],
                strategy_signature=strat_sig,
                completion_identity=comp_id,
                evidence_run_id=eff_run_id,
                verification_digest=scoped_digest,
                latency_seconds=attr_info["latency_seconds"],
                tokens_used=attr_info["tokens_used"],
            )
            learning_state = (
                "suppressed_revoked"
                if proc_res.get("suppressed_by_revocation")
                else ("suppressed_prohibited" if proc_res.get("suppressed_by_prohibition") else ("deduplicated" if proc_res.get("deduplicated") else "recorded"))
            )
            context_manager.save_project_memory_state(
                project_id,
                run_id=eff_run_id,
                current_cycle_phase="completed",
                escalation_step=4 if not repair_events else 5,
                failed_approaches=repair_events,
                next_action={
                    "action": "delivered",
                    "status": verification_scope,
                    "learning_event": {
                        "completion_identity": comp_id,
                        "state": learning_state,
                        "procedure_id": proc_res.get("id"),
                    },
                },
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


def persist_clarification_turn_and_build_response(
    project_id: str,
    *,
    eff_run_id: Optional[str],
    empty_stats: Dict[str, Any],
    material_gaps: List[str],
    conflicts: List[Any],
    domain: Optional[str] = None,
    include_extended_keys: bool = False,
) -> Dict[str, Any]:
    """Persist durable `'clarify'` state, synchronize `AWAITING_CLARIFICATION`, and return turn payload."""
    import copy
    from app.services.orchestration import context_manager
    from app.services.orchestration.common import sync_run_state_with_working_memory

    clarification_questions: List[str] = [str(g).strip() for g in (material_gaps or []) if str(g).strip()]
    for cf in (conflicts or []):
        if isinstance(cf, dict):
            detail = str(cf.get("detail") or "").strip()
            req_a = str(cf.get("req_a") or "").strip()
            req_b = str(cf.get("req_b") or "").strip()
            metric = str(cf.get("metric") or cf.get("type") or "requirement").strip()
            if detail:
                ref_pair = f" ({req_a} vs {req_b})" if (req_a and req_b) else ""
                clarification_questions.append(
                    f"Clarification required to resolve incompatible {metric} constraints{ref_pair}: {detail} "
                    "Which requirement takes precedence before any repository or artifact changes are executed?"
                )
        elif str(cf).strip():
            clarification_questions.append(f"Clarification required to resolve requirement conflict: {str(cf).strip()}")

    context_manager.save_project_memory_state(
        project_id,
        run_id=eff_run_id,
        current_cycle_phase="clarify",
        unresolved_questions=clarification_questions,
        contradictions=conflicts,
        next_action={"action": "clarify_material_gaps", "gaps": clarification_questions},
    )
    sync_run_state_with_working_memory(
        project_id,
        "AWAITING_CLARIFICATION",
        actor="orchestrator",
        reason="Clarification required",
    )
    clarify_stats = copy.deepcopy(empty_stats)
    clarify_stats["action_origin_counts"]["controller_policy"] = 1
    resp: Dict[str, Any] = {
        "project_id": project_id,
        "status": "clarify",
        "material_gaps": material_gaps,
        "conflicts": conflicts,
        "clarification_questions": clarification_questions,
        "tool_selection_stats": clarify_stats,
    }
    if include_extended_keys:
        resp.update({
            "run_id": eff_run_id,
            "domain": domain,
            "final_cycle_phase": "clarify",
            "steps_executed": [],
            "native_worker_lease_ids": [],
        })
    return resp


def record_coordinator_step_block(
    project_id: str,
    *,
    eff_run_id: Optional[str],
    error_class: str,
    reason: str,
    action_origin: str,
    proposal_validity: bool,
    action_appropriateness: bool,
    steps_executed: List[Dict[str, Any]],
    tkey: Optional[str] = None,
    update_contract: bool = False,
    next_action: Optional[Dict[str, Any]] = None,
    failed_approaches: Optional[List[Dict[str, Any]]] = None,
    epistemic_qualifiers: Optional[Dict[str, Any]] = None,
) -> None:
    """Persist a controller-gated step block (budget, validation rejection, or unproductive-loop cap)."""
    from app.database import db_transaction
    from app.services.orchestration import context_manager, working_memory as wm
    from app.services.orchestration.common import jdump, now_iso

    if epistemic_qualifiers is not None and tkey:
        wm.record_epistemic_item(
            project_id,
            epistemic_category="verification_failure",
            statement=f"Controller rejected invalid action proposal for '{tkey}': {reason}",
            verification_status="blocked",
            run_id=eff_run_id,
            task_key=tkey,
            qualifiers=epistemic_qualifiers,
        )
    if update_contract and tkey:
        with db_transaction() as c:
            c.execute(
                "UPDATE project_task_contracts SET status = 'blocked', blocker_conditions_json = ?, updated_at = ? WHERE project_id = ? AND task_key = ?",
                (jdump([reason]), now_iso(), project_id, tkey),
            )
    if next_action is not None:
        context_manager.save_project_memory_state(
            project_id,
            run_id=eff_run_id,
            current_cycle_phase="blocked",
            escalation_step=7,
            failed_approaches=failed_approaches,
            next_action=next_action,
        )
    step_entry: Dict[str, Any] = {
        "status": "blocked",
        "error_class": error_class,
        "reason": reason,
        "action_origin": action_origin,
        "proposal_validity": proposal_validity,
        "action_appropriateness": action_appropriateness,
        "execution_outcome": "not_executed",
        "task_outcome": "blocked",
    }
    if tkey:
        step_entry["task_key"] = tkey
    steps_executed.append(step_entry)
