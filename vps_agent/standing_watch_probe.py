"""Low-memory SSRF-pinned Standing Watch probe for always-on Linux Sentinel nodes (`qwen-vps`, `qwen-laptop`).

Never executes scripts or shell commands from task payloads. Supports HTML, plain text, JSON APIs,
and RSS/Atom XML feeds under socket-pinned HTTPS retrieval (`HttpsRetrievalPolicy`).
"""
from __future__ import annotations

import hashlib
import time
from typing import Any, Dict, Optional

from vps_agent.research_fetch import HttpsRetrievalPolicy
from vps_agent.research_runtime.extraction import DocumentExtractor, detect_challenge_page
from vps_agent.research_runtime.retrieval import SecureFetcher

MAX_WATCH_BYTES = 1_500_000
MAX_EXCERPT_CHARS = 16_384
MAX_PROSE_TRANSPORT_CHARS = 131_072

ALLOWED_WATCH_MIMES = {
    "text/html",
    "application/xhtml+xml",
    "text/plain",
    "application/json",
    "application/rss+xml",
    "application/atom+xml",
    "application/xml",
    "text/xml",
}


def _is_supported_mime(content_type: str) -> bool:
    base = (content_type or "").split(";")[0].strip().lower()
    if not base:
        return True
    if base in ALLOWED_WATCH_MIMES:
        return True
    return base.endswith("+json") or base.endswith("+xml")


def execute_standing_watch_probe(
    task: Dict[str, Any],
    timeout_seconds: int = 12,
    *,
    allow_web_fetch: bool = False,
    cancel_event: Any = None,
) -> Dict[str, Any]:
    """Execute a bounded SSRF-pinned HTTPS snapshot probe and return raw + extracted digests and excerpt."""
    t0 = time.monotonic()

    def _fail(msg: str, category: str = "standing_watch_probe_failed") -> Dict[str, Any]:
        return {
            "status": "error",
            "exit_code": 1,
            "runtime_seconds": round(time.monotonic() - t0, 4),
            "stdout_summary": "",
            "stderr_summary": msg[:500],
            "error_category": category,
            "result_payload": {},
        }

    if cancel_event is not None and cancel_event.is_set():
        return _fail("Standing watch probe cancelled before dispatch.", category="lease_cancelled")
    if not allow_web_fetch:
        return _fail(
            "Web retrieval is disabled on this worker node (set QC_WORKER_ALLOW_WEB_FETCH=1).",
            category="web_fetch_disabled",
        )

    inputs = task.get("input_data") or {}
    url = str(inputs.get("url") or "").strip()
    if not url.startswith("https://"):
        return _fail("Standing watch probe requires an https:// URL.", category="https_required")

    bounded_timeout = min(15.0, max(2.0, float(timeout_seconds)))
    try:
        fetcher = SecureFetcher(policy=HttpsRetrievalPolicy(rate_limit_per_domain_seconds=0))
        fetched = fetcher.fetch(url, timeout_seconds=bounded_timeout, max_bytes=MAX_WATCH_BYTES)
    except Exception as exc:
        return _fail(f"Fetch error ({type(exc).__name__}): {exc}", category="network_or_ssrf_rejected")

    if cancel_event is not None and cancel_event.is_set():
        return _fail("Standing watch probe cancelled during transfer.", category="lease_cancelled")

    if not fetched.is_success or fetched.status_code != 200:
        return _fail(
            f"HTTP {fetched.status_code}: {fetched.error_message or 'non-200 response'}",
            category=f"http_{fetched.status_code}",
        )

    if not _is_supported_mime(fetched.content_type):
        return _fail(f"Unsupported content-type '{fetched.content_type}'.", category="unsupported_content_type")

    raw_bytes = fetched.content_bytes
    raw_sha = hashlib.sha256(raw_bytes).hexdigest()
    base_mime = (fetched.content_type or "").split(";")[0].strip().lower()

    is_structured = (
        "json" in base_mime
        or "xml" in base_mime
        or fetched.final_url.lower().endswith((".json", ".xml", ".rss", ".atom"))
    )
    if is_structured:
        raw_text = raw_bytes.decode("utf-8", errors="replace")
        title = url
        clean_text = raw_text
        transport_limit = MAX_WATCH_BYTES
    else:
        doc = DocumentExtractor().extract(raw_bytes, fetched.content_type, fetched.final_url)
        raw_html = raw_bytes.decode("utf-8", errors="replace") if "html" in base_mime else ""
        challenge = detect_challenge_page(doc.title, doc.clean_text, raw_html)
        if challenge:
            return _fail(f"Source gated by anti-bot challenge ({challenge}); halting per policy.", category="challenge_gated")
        title = doc.title or url
        clean_text = doc.clean_text
        transport_limit = MAX_PROSE_TRANSPORT_CHARS

    extracted_sha = hashlib.sha256(clean_text.encode("utf-8")).hexdigest()
    runtime = round(time.monotonic() - t0, 4)
    return {
        "status": "success",
        "exit_code": 0,
        "runtime_seconds": runtime,
        "stdout_summary": f"Standing watch snapshot captured from {fetched.final_url} (sha256={extracted_sha[:12]}).",
        "stderr_summary": "",
        "error_category": None,
        "result_payload": {
            "schema": "qc.standing_watch_probe.v1",
            "requested_url": url,
            "final_url": fetched.final_url,
            "http_status": fetched.status_code,
            "content_type": fetched.content_type,
            "title": title[:240],
            "raw_sha256": raw_sha,
            "extracted_sha256": extracted_sha,
            "extracted_text": clean_text[:transport_limit],
        },
    }
