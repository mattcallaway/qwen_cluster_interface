"""
Structured Citation Engine & Deterministic Reference Auditing.

Enforces:
1. Citation resolution: every inline marker `[1]`, `[2]` maps to a verified source record.
2. Deterministic validation: ensures no hallucinated citations or unretrieved URLs exist in final reports.
3. Formal bibliography formatting: title, publisher, URL, publication date, retrieval date, and exact supporting excerpt.
4. Detection of unsupported factual claims or broken references.
"""

from __future__ import annotations

import logging
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

from app.database import get_db_connection
from app.services.research.entailment import verify_claim_against_source

logger = logging.getLogger("qwen_collective.research.citations")

# Matches inline citation markers like [1], [2], [1, 2], [1-3]
CITATION_REGEX = re.compile(r"\[(\d+(?:\s*[-–,]\s*\d+)*)\]")


def _expand_citation_inner(inner: str, max_valid_index: Optional[int] = None) -> List[int]:
    """Expand inner citation text such as '1', '1, 2', or '1-3' into integer indices."""
    expanded: List[int] = []
    for part in inner.split(","):
        token = part.strip()
        if not token:
            continue
        range_match = re.fullmatch(r"(\d+)\s*[-–]\s*(\d+)", token)
        if range_match:
            start_n = int(range_match.group(1))
            end_n = int(range_match.group(2))
            if (1900 <= start_n <= 2099 or 1900 <= end_n <= 2099) and (
                max_valid_index is None or max(start_n, end_n) > max_valid_index
            ):
                continue
            if start_n <= end_n and (end_n - start_n) <= 25:
                expanded.extend(range(start_n, end_n + 1))
            continue
        try:
            num = int(token)
            if 1900 <= num <= 2099 and (max_valid_index is None or num > max_valid_index):
                continue
            expanded.append(num)
        except ValueError:
            pass
    return expanded


def _mask_markdown_links_preserving_offsets(text: str) -> str:
    """Replace markdown links `[label](url)` with spaces of identical length so offsets match `text`."""
    return re.sub(r"\[([^\]]+)\]\([^\)]+\)", lambda m: " " * len(m.group(0)), text)


_BIBLIOGRAPHY_HEADER_RE = re.compile(
    r"(?im)^[ \t]*#{1,3}[ \t]+(?:References|Sources|Bibliography|Cited\s+Sources)[ \t]*$"
)


def _find_bibliography_pos(text: str) -> int:
    """Return start index of the trailing bibliography/references section, or -1 if absent."""
    m = _BIBLIOGRAPHY_HEADER_RE.search(text)
    return m.start() if m else -1


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class CitationValidationReport:
    """Audit report validating citation integrity in a research deliverable."""
    is_valid: bool
    total_markers_found: int
    resolved_citations: int
    unresolved_citation_numbers: List[int]
    unretrieved_sources: List[str]
    missing_evidence_claims: List[str]
    errors: List[str]
    supported_citations: Optional[List[str]] = None
    contradicted_citations: Optional[List[str]] = None
    insufficient_evidence_citations: Optional[List[str]] = None
    unverified_citations: Optional[List[str]] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "is_valid": self.is_valid,
            "total_markers_found": self.total_markers_found,
            "resolved_citations": self.resolved_citations,
            "unresolved_citation_numbers": self.unresolved_citation_numbers,
            "unretrieved_sources": self.unretrieved_sources,
            "missing_evidence_claims": self.missing_evidence_claims,
            "supported_citations": self.supported_citations or [],
            "contradicted_citations": self.contradicted_citations or [],
            "insufficient_evidence_citations": self.insufficient_evidence_citations or [],
            "unverified_citations": self.unverified_citations or [],
            "errors": self.errors,
        }


class CitationEngine:
    """Generates structured citations and deterministically audits references in reports."""

    def format_bibliography(self, sources: List[Dict[str, Any]]) -> str:
        """Format an auditable bibliography list for final deliverable reports."""
        if not sources:
            return "## References\n\n*No external sources cited.*"

        lines = ["## References\n"]
        for idx, src in enumerate(sources, start=1):
            title = src.get("title") or "Untitled Source"
            url = src.get("canonical_url") or src.get("original_url") or ""
            pub = src.get("publisher") or ""
            pub_date = src.get("publication_date") or "Date not stated"
            ret_date = (src.get("retrieved_at") or "")[:10]

            pub_str = f" — *{pub}*" if pub else ""
            lines.append(f"[{idx}] **{title}**{pub_str}")
            lines.append(f"    - URL: {url}")
            lines.append(f"    - Published: {pub_date} | Retrieved: {ret_date}")
            if src.get("quality_score"):
                lines.append(f"    - Reliability Score: {src['quality_score']:.2f}")
            lines.append("")

        return "\n".join(lines)

    def format_single_citation(self, idx: int, src: Dict[str, Any]) -> str:
        """Format an individual citation entry."""
        title = src.get("title") or "Untitled Source"
        url = src.get("canonical_url") or src.get("original_url") or ""
        pub = src.get("publisher") or ""
        pub_date = src.get("publication_date") or "Date not stated"
        ret_date = (src.get("retrieved_at") or "")[:10]
        pub_str = f" — {pub}" if pub else ""
        return f"[{idx}] {title}{pub_str}. URL: {url} (Published: {pub_date}, Retrieved: {ret_date})"

    def extract_citation_indices(self, text: str, max_valid_index: Optional[int] = None) -> List[int]:
        """Extract all cited numbers from markdown body text (e.g., [1], [2, 3], [1-3] -> [1, 2, 3])."""
        ref_pos = _find_bibliography_pos(text)
        body_text = text[:ref_pos] if ref_pos != -1 else text

        body_no_links = _mask_markdown_links_preserving_offsets(body_text)

        indices: Set[int] = set()
        for match in CITATION_REGEX.finditer(body_no_links):
            for num in _expand_citation_inner(match.group(1), max_valid_index=max_valid_index):
                indices.add(num)
        return sorted(indices)

    def validate_citations(
        self,
        project_id: str,
        report_markdown: str,
        sources: Optional[List[Dict[str, Any]]] = None,
        research_run_id: Optional[str] = None,
    ) -> CitationValidationReport:
        """
        Deterministically audit all citations in report_markdown (Findings F-07, F-09):
        1. Strict zero-citation rejection: reports with 0 citations fail with MISSING_REQUIRED_CITATIONS.
        2. Ensures every [N] has a corresponding source index.
        3. Ensures every cited source actually exists in the project source library.
        4. Confirms the source was successfully fetched (not failed or empty).
        5. Enforces claim-level grounding: citations must demonstrate support for text.
        6. Enforces run isolation: cited sources must not violate research_run_id scope.
        """
        if sources is None:
            from app.services.research.sources import SourceLibrary
            sources = SourceLibrary().list_sources(project_id, limit=200, research_run_id=research_run_id)

        source_by_idx = {i + 1: s for i, s in enumerate(sources)}
        citation_indices = self.extract_citation_indices(report_markdown, max_valid_index=len(source_by_idx))

        # Finding F-07: Zero-citation reports must strictly fail validation
        if len(citation_indices) == 0:
            return CitationValidationReport(
                is_valid=False,
                total_markers_found=0,
                resolved_citations=0,
                unresolved_citation_numbers=[],
                unretrieved_sources=[],
                missing_evidence_claims=["all"],
                errors=["MISSING_REQUIRED_CITATIONS: Report contains 0 citations. All research deliverables must cite authoritative sources."],
            )

        unresolved: List[int] = []
        unretrieved: List[str] = []
        unsupported: List[str] = []
        supported: List[str] = []
        contradicted: List[str] = []
        insufficient: List[str] = []
        unverified: List[str] = []
        errors: List[str] = []

        # Scope body text before references/sources bibliography section
        ref_header_pos = _find_bibliography_pos(report_markdown)
        body_markdown = report_markdown[:ref_header_pos] if ref_header_pos != -1 else report_markdown
        body_masked = _mask_markdown_links_preserving_offsets(body_markdown)

        occurrences_by_idx: Dict[int, List[Tuple[int, int, str]]] = {}
        for match in CITATION_REGEX.finditer(body_masked):
            for num in _expand_citation_inner(match.group(1), max_valid_index=len(source_by_idx)):
                occurrences_by_idx.setdefault(num, []).append(
                    (match.start(), match.end(), body_markdown[match.start():match.end()])
                )

        # Find paragraphs and sentences containing EVERY occurrence of each citation marker
        for idx in citation_indices:
            src = source_by_idx.get(idx)
            if not src:
                unresolved.append(idx)
                errors.append(f"Citation [{idx}] does not resolve to any retrieved project source.")
                continue

            # Verify run isolation if research_run_id is specified
            src_run_id = src.get("research_run_id")
            if research_run_id and src_run_id and src_run_id != research_run_id:
                # Check if authorized reuse exists in database
                is_authorized_reuse = False
                try:
                    conn = get_db_connection()
                    try:
                        row = conn.execute(
                            "SELECT 1 FROM research_source_reuses WHERE source_id = ? AND target_run_id = ?",
                            (src.get("id"), research_run_id),
                        ).fetchone()
                        is_authorized_reuse = bool(row)
                    finally:
                        conn.close()
                except Exception:
                    is_authorized_reuse = False

                if not is_authorized_reuse:
                    errors.append(f"Citation [{idx}] violates research run isolation: source belongs to run '{src_run_id}', expected '{research_run_id}'.")

            src_text = src.get("extracted_text") or src.get("clean_text") or ""
            has_content = bool(src.get("content_hash") or src_text)
            if src.get("status") == "failed" or not has_content:
                unretrieved.append(src.get("canonical_url", f"Source {idx}"))
                errors.append(f"Citation [{idx}] ({src.get('canonical_url')}) has failed/unretrieved status.")
                continue

            # Verify claim-level entailment across EVERY occurrence of [idx] (including [1, 2] / [1-3])
            occ_list = occurrences_by_idx.get(idx) or []
            idx_all_supported = bool(occ_list)
            for m_pos, m_end, raw_marker in occ_list:
                line_start = max(0, body_markdown.rfind("\n", 0, m_pos) + 1)
                line_end = body_markdown.find("\n", m_pos)
                if line_end == -1:
                    line_end = len(body_markdown)
                current_line = body_markdown[line_start:line_end]

                if "|" in current_line:
                    # Markdown table row - extract claim text from table cells
                    parts = [
                        part.strip() for part in current_line.split("|")
                        if part.strip()
                        and not part.strip().startswith("[")
                        and not part.strip().startswith(":")
                        and part.strip() not in (
                            "Fact", "Assumption", "Analysis", "Finding", "Category",
                            "Verified Fact", "SUPPORTED", "CORROBORATED", "UNVERIFIED", "CONTRADICTED",
                        )
                        and not re.match(r"^C\d+$", part.strip())
                        and not (part.strip().startswith("**") and part.strip().endswith("**"))
                    ]
                    claim_sentence = max(parts, key=len) if parts else current_line.strip()
                else:
                    # Extract the exact sentence spanning the marker position, preserving decimals like 99.8%
                    rel_pos = m_pos - line_start
                    claim_sentence = ""
                    cursor = 0
                    for s_chunk in re.split(r"(?<=[.!?])\s+", current_line):
                        chunk_pos = current_line.find(s_chunk, cursor)
                        if chunk_pos == -1:
                            chunk_pos = cursor
                        chunk_end = chunk_pos + len(s_chunk)
                        if chunk_pos <= rel_pos <= chunk_end or raw_marker in s_chunk:
                            claim_sentence = s_chunk.strip()
                            if chunk_pos <= rel_pos <= chunk_end:
                                break
                        cursor = chunk_end
                    if not claim_sentence or len(claim_sentence) < 15:
                        claim_sentence = current_line.strip()

                entailment = verify_claim_against_source(claim_sentence, src_text)
                marker_label = f"[{idx}]"
                if entailment.status == "SUPPORTED":
                    continue
                idx_all_supported = False
                if marker_label not in unsupported:
                    unsupported.append(marker_label)
                if entailment.status == "CONTRADICTED":
                    if marker_label not in contradicted:
                        contradicted.append(marker_label)
                    errors.append(f"CLAIM_CONTRADICTED: Citation [{idx}] is contradicted by referenced source '{src.get('canonical_url')}': {entailment.reason}")
                elif entailment.status == "INSUFFICIENT_EVIDENCE":
                    if marker_label not in insufficient:
                        insufficient.append(marker_label)
                    errors.append(f"INSUFFICIENT_EVIDENCE: Citation [{idx}] lacks verifiable evidence in source '{src.get('canonical_url')}': {entailment.reason}")
                elif entailment.status == "UNVERIFIED":
                    if marker_label not in unverified:
                        unverified.append(marker_label)
                    errors.append(f"UNVERIFIED: Citation [{idx}] cannot be verified against source '{src.get('canonical_url')}': {entailment.reason}")

            if idx_all_supported:
                supported.append(f"[{idx}]")

        is_valid = len(unresolved) == 0 and len(unretrieved) == 0 and len(unsupported) == 0 and len(errors) == 0
        return CitationValidationReport(
            is_valid=is_valid,
            total_markers_found=len(citation_indices),
            resolved_citations=len(citation_indices) - len(unresolved),
            unresolved_citation_numbers=unresolved,
            unretrieved_sources=unretrieved,
            missing_evidence_claims=unsupported,
            supported_citations=supported,
            contradicted_citations=contradicted,
            insufficient_evidence_citations=insufficient,
            unverified_citations=unverified,
            errors=errors,
        )

    def validate_report_citations(
        self,
        project_id: str,
        report_markdown: str,
        sources: Optional[List[Dict[str, Any]]] = None,
        research_run_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Convenience method returning dictionary representation of citation audit."""
        report = self.validate_citations(project_id, report_markdown, sources, research_run_id=research_run_id)
        return {
            "valid": report.is_valid,
            "total_citations": report.total_markers_found,
            "resolved_citations": report.resolved_citations,
            "errors": report.errors,
            "unresolved": report.unresolved_citation_numbers,
            "missing_evidence_claims": report.missing_evidence_claims,
            "supported": report.supported_citations or [],
            "contradicted": report.contradicted_citations or [],
            "insufficient_evidence": report.insufficient_evidence_citations or [],
            "unverified": report.unverified_citations or [],
        }

    def record_citations(
        self,
        project_id: str,
        task_id: str,
        audit: Dict[str, Any],
        sources: Optional[List[Dict[str, Any]]] = None,
        research_run_id: Optional[str] = None,
    ) -> None:
        """Records citation audit outcome into the database per actually cited source index."""
        conn = get_db_connection()
        try:
            if not sources:
                from app.services.research.sources import SourceLibrary
                sources = SourceLibrary().list_sources(project_id, limit=200, research_run_id=research_run_id)

            source_by_idx = {i + 1: s for i, s in enumerate(sources)}
            now = datetime.now(timezone.utc).isoformat()

            valid_run_id: Optional[str] = None
            if research_run_id:
                rr_row = conn.execute("SELECT id FROM research_runs WHERE id = ?", (research_run_id,)).fetchone()
                if rr_row:
                    valid_run_id = rr_row[0]

            supported_set = set(audit.get("supported") or audit.get("supported_citations") or [])
            unsupported_set = (
                set(audit.get("missing_evidence_claims") or [])
                | set(audit.get("contradicted") or audit.get("contradicted_citations") or [])
                | set(audit.get("insufficient_evidence") or audit.get("insufficient_evidence_citations") or [])
                | set(audit.get("unverified") or audit.get("unverified_citations") or [])
            )

            cited_indices: Set[int] = set()
            for label in (supported_set | unsupported_set):
                m = re.fullmatch(r"\[(\d+)\]", str(label).strip())
                if m:
                    cited_indices.add(int(m.group(1)))

            if not cited_indices:
                total_citations = int(audit.get("total_citations") or audit.get("total_markers_found") or 0)
                if total_citations > 0:
                    cited_indices = set(range(1, min(total_citations, len(source_by_idx)) + 1))

            for idx in sorted(cited_indices):
                src = source_by_idx.get(idx)
                if not src:
                    continue
                marker = f"[{idx}]"
                if supported_set or unsupported_set:
                    is_verified = 1 if (marker in supported_set and marker not in unsupported_set) else 0
                else:
                    is_verified = 1 if audit.get("valid") or audit.get("is_valid") else 0
                cit_id = f"cit-{uuid.uuid4().hex[:12]}"
                formatted = self.format_single_citation(idx, src)
                conn.execute(
                    """
                    INSERT INTO research_citations (
                        id, project_id, research_run_id, citation_num, source_id,
                        formatted_citation, is_verified, validation_notes, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        cit_id,
                        project_id,
                        valid_run_id,
                        idx,
                        src.get("id"),
                        formatted,
                        is_verified,
                        "Deterministically validated against source library"
                        if is_verified
                        else "Citation failed deterministic entailment or verification check",
                        now,
                    ),
                )
            conn.commit()
        except Exception as e:
            logger.warning("Failed to record research citations to database: %s", e)
        finally:
            conn.close()

