# Deep Audit Report: IQ-06 (Autonomous Web Research Subsystem) & IQ-02 (Inference Routing, Model Router, Chat & Context Packet)

Repository: `c:\Users\Matt C\.gemini\antigravity-ide\scratch\qwen-collective` (`audit/cis-deep-2026-12-08`)
Non-destructive compliance: Verified via `git status --short`; zero repository or `data/` files modified, created, or deleted.

---

## Part 1A — Detailed Evidence-Backed Findings for IQ-06 (`research`, `research_checkpoint`, `vps_agent/research_*`)

### [IQ06-01] HIGH (Confidence: Confirmed) — Lead #1 Root Cause: `execute_research_checkpoint` Passes `orchestration_runs.id` as `research_run_id`, Triggering `sqlite3.IntegrityError: FOREIGN KEY constraint failed` in `_record_query_audit` and `add_claim`, Silently Dropping Search Audit Trails, Retrieved Sources, and Evidence Claims
- **Locations:**
  - `app/services/orchestration/research_checkpoint.py:183-185, 268-353, 402-430` (`execute_research_checkpoint`)
  - `app/services/research/search.py:98-109, 129-143, 195-210, 212-288` (`SearchManager.execute_query`, `SearchManager._check_and_increment_budget`, `SearchManager._record_query_audit`)
  - `app/services/research/manager.py:141-189, 213-255` (`ResearchManager.create_or_get_budget`, `ResearchManager.execute_search_step`)
  - `app/services/research/verification.py:213-243` (`EvidenceLedger.record_claim` / `add_claim`)
  - `app/migrations.py:1346-1406, 1473-1485, 1545-1560, 1672-1710`
- **Routes / Callers / Tables:**
  - Production callers: `engine._escalate_if_failed` (`app/services/orchestration/engine.py:697`), `engine._dispatch` (`engine.py:726`), `engine._evaluate_deliverables` (`engine.py:1522, 1712`), `planner.generate_plan` (`app/services/orchestration/planner.py:1243`).
  - Tables: `research_runs`, `research_queries`, `research_search_results`, `research_provider_status`, `research_budgets`, `research_claims`, `research_evidence`, `stage_research_checkpoints`.
- **Root Cause:**
  1. In SQLite (`PRAGMA foreign_keys = ON`), `stage_research_checkpoints.run_id` has `REFERENCES orchestration_runs(id)` (`app/migrations.py:1677`), whereas `research_queries.research_run_id` (`app/migrations.py:1372`) and `research_claims.research_run_id` (`app/migrations.py:1476`) have `REFERENCES research_runs(id) ON DELETE CASCADE`. (Furthermore, `research_queries.project_id` has `REFERENCES projects(id)`, which also fails if tests call `SearchManager` with a synthetic `project_id` not inserted into `projects`.)
  2. Every orchestration caller passes `run_id = run["id"]` (an `orchestration_runs.id`, e.g., `run-...`) into `execute_research_checkpoint(...)`. Unlike `engine._run_research_controller_step` (`engine.py:994-1009`), which creates or looks up a `research_runs` row (`id = f"rrun-{orch_run_id}"`), `execute_research_checkpoint` never resolves or creates a `research_runs` row—nor does it sanitize `run_id` when `run_row` is missing (unlike `effective_run_id = run["id"] if run else None` at line 402).
  3. At `research_checkpoint.py:269`, `rm.execute_search_step(project_id, chk_id, assessment["external_queries"], research_run_id=run_id)` forwards `research_run_id=run_id` into `SearchManager.execute_query` -> `_record_query_audit` (`search.py:129` -> `230`). The `INSERT INTO research_queries` immediately violates `research_run_id REFERENCES research_runs(id)`, catches `sqlite3.IntegrityError` at `search.py:285-286`, logs `"Failed to write query audit record: FOREIGN KEY constraint failed"`, and closes `conn` without committing.
  4. **Secondary dead budget gate:** `SearchManager._check_and_increment_budget` (`search.py:198`) queries `SELECT * FROM research_budgets WHERE research_run_id = ?`, but `ResearchManager.create_or_get_budget` (`manager.py:171-184`) inserts `research_budgets` rows scoped only by `project_id` with `research_run_id = NULL`, so `SearchManager`'s per-run budget check always returns `(True, None)`.
- **Silent Data Loss & Downstream Breakage:**
  1. **Lost Audit & Telemetry Rows:** Every checkpoint search with `run_id != None` silently loses 100% of its `research_queries` audit rows, `research_search_results` rows, and `research_provider_status` health/failure counter updates (`search.py:230-284`).
  2. **Broken Checkpoint Retrieval Loop & False Provenance:** At `research_checkpoint.py:270`, `sources_retrieved_count` is set to `ext_results.get("results_count", 0)` (in-memory search hit count). Immediately afterward (`lines 275-284`), `execute_research_checkpoint` discards `ext_results["results"]` and queries `SELECT url, title, snippet, provider FROM research_search_results WHERE project_id = ? ORDER BY rank LIMIT 5`. Because `_record_query_audit` failed to commit `research_search_results`, a fresh project gets `items = []`—skipping `execute_fetch_and_extract_step` completely (0 pages fetched, 0 knowledge records created) while recording `status = 'completed'` and a non-zero `sources_retrieved_count` in `stage_research_checkpoints`!
  3. **Cascading Claim FK Failure When Stale Results Exist:** If `research_search_results` contains leftover rows from an earlier `run_id=None` run, line 279 (which lacks any `query_id`/`research_run_id` filter) re-fetches stale URLs, creates a `knowledge_record` (`line 302`), increments `claims_verified_count += 1` (`line 317`), and then calls `rm.evidence_ledger.add_claim(..., research_run_id=run_id)` (`line 320`), which hits the exact same `FOREIGN KEY constraint failed` on `research_claims.research_run_id REFERENCES research_runs(id)`—caught and silenced by `except Exception` at `line 351`, dropping `research_claims`, `research_evidence`, and `propose_promotion` while persisting an inflated `claims_verified_count`!
- **Reproduction Conditions:**
  - Create a valid `projects` row and `orchestration_runs` row (`run_id = "run-test"`), with no `research_runs` row having `id = "run-test"`, and invoke `execute_research_checkpoint(project_id=proj_id, stage_phase="planning", run_id="run-test", objective="latest water pricing")` with a stubbed `SearchProvider`. Observe `ERROR qwen_collective.research.search: Failed to write query audit record: FOREIGN KEY constraint failed`, 0 rows in `research_queries` / `research_search_results`, 0 fetched sources, yet `stage_research_checkpoints.sources_retrieved_count > 0`.
- **Remediation:**
  - Add a canonical helper `ensure_research_run_for_orchestration(conn, project_id, orchestration_run_id, objective)` returning a valid `research_runs.id` (e.g., `rrun-{orchestration_run_id}`), and pass `ext_results["results"]` directly into `execute_fetch_and_extract_step` instead of re-querying unscoped `research_search_results`. Do not swallow `sqlite3.IntegrityError` in `_record_query_audit` or increment `claims_verified_count` before `add_claim` / `attach_evidence` commit. Align `research_budgets` lookup key (`project_id` vs `research_run_id`) between `ResearchManager` and `SearchManager`.

---

### [IQ06-02] HIGH (Confidence: Confirmed) — Stored XSS via Scraped Web Titles/Claims in `research/index.html`, Unchecked `original_url` Scheme, Broken Claim Field Bindings, and Missing Project Existence Checks on Research Routes
- **Locations:**
  - `app/templates/research/index.html:79-106, 142-158`
  - `app/routes/research.py:50-51, 123-233`
  - `app/services/research/verification.py:598-649` (`EvidenceLedger.list_claims`, `ClaimRecord`)
- **Routes / Tables:**
  - `GET /projects/{project_id}/research`, `GET /api/v1/projects/{project_id}/research/{status,queries,sources,claims,citations,export}`, `POST /api/v1/projects/{project_id}/research/export`
  - Tables: `research_sources`, `research_claims`
- **Root Cause:**
  1. **Stored XSS in inline `onclick` JS string literals:** `app/templates/research/index.html:103` renders `onclick="viewClaimDetails('{{ c.claim_id }}', '{{ c.claim_text|escape }}')"` and line 156 renders `onclick="viewSourceContent('{{ s.source_id }}', '{{ s.title|escape }}')"`. `s.title` and `c.claim_text` originate directly from untrusted external web documents (`extraction.py:217, 221`). Jinja2's `|escape` applies HTML entity encoding (`'` -> `&#39;`) rather than JavaScript string escaping (`|tojson`). Because browsers HTML-decode attribute values before executing the `onclick` JavaScript handler, any single quote `'`, backslash `\`, or newline in a scraped `<title>` or paragraph breaks out of the JS string literal and executes arbitrary JavaScript in the authenticated operator's session on click.
  2. **Unvalidated `href` scheme:** `index.html:143` renders `<a href="{{ s.original_url }}" ...>`, while `SourceLibrary.add_source` (`sources.py:52-76`) does not validate URL schemes before inserting `original_url`.
  3. **Broken template-to-service schema contract:** `project_research_page` (`app/routes/research.py:68`) calls `mgr.evidence_ledger.list_claims(project_id)`, which returns raw `dict(r)` rows (`verification.py:618`) with keys `id`, `category`, lowercase `verification_status` (`'supported'`, `'corroborated'`, `'contradicted'`), and `contradiction_details`. However, `research/index.html:82-103` accesses `c.claim_id` (empty), `c.claim_type` (empty), uppercase `c.verification_status in ['SUPPORTED', 'CORROBORATED']` / `== 'CONTRADICTED'` (always falls through to the amber warning badge), and `c.contradictory_evidence` (never renders contradictions).
  4. **Missing project existence checks & raw exception leakage:** None of `api_research_status`, `api_research_queries`, `api_research_sources`, `api_research_claims`, `api_research_citations`, or `api_research_export` (`app/routes/research.py:124-233`) verify `ps.get_project(project_id)` (returning HTTP 200 empty payloads or empty markdown reports for nonexistent projects), and `_do` (`line 50-51`) returns raw `str(e)` to clients on unhandled exceptions.
- **Remediation:**
  - Replace inline `onclick` string interpolation with `data-source-id` / `data-title` attributes or `{{ s.title | tojson | forceescape }}` event listeners; enforce `http://` or `https://` on `s.original_url` before rendering `href`; wrap `list_claims` rows in `ClaimRecord` (or normalize `claim_id`, `claim_type`, `contradictory_evidence`, and `verification_status`); and validate `ps.get_project(project_id)` across all `/api/v1/projects/{project_id}/research/*` routes.

---

### [IQ06-03] HIGH (Confidence: Confirmed) — Lead #2 Assessment: Outbound SSRF / Redirect / Streaming Defenses Are Strong in `SecureFetcher`, but Bypassed or Incomplete in `HeadlessBrowserService`, `PinningSyncBackend` Port Checks, and Search Providers
- **Locations:**
  - `app/services/research/browser.py:164-209, 234-265` (`HeadlessBrowserService.render_page`)
  - `app/services/research/browser_proxy.py:160-299` (`OutboundFilteringProxy._handle_client`)
  - `app/services/research/retrieval.py:51-95` (`PinningSyncBackend.connect_tcp`) and `vps_agent/research_runtime/retrieval.py:51-95`
  - `app/services/research/providers/api_provider.py:46-63` (`ApiSearchProvider.search`)
  - `app/services/research/providers/duckduckgo.py:59-67, 106-123` (`DuckDuckGoProvider.search`)
  - `app/services/research/providers/searxng.py:24-69, 109-117` (`SearXNGProvider.search`, `health_check`)
- **Detailed Lead #2 Findings:**
  1. **What `SecureFetcher` & `vps_agent` do well:** `ResearchSecurityPolicy` (`app/services/research/policy.py:27-92, 161-263`) blocks RFC1918, loopback, link-local/cloud metadata (`169.254.0.0/16`, `100.100.100.200`, `fd00:ec2::254`), and Tailscale (`100.64.0.0/10`, `fd7a:115c:a1e0::/48`), unwraps IPv4-mapped/compatible IPv6 and octal/hex/integer IPv4 forms (`inet_aton`, `int(..., 0)`), and restricts `validate_url` ports to `{80, 443}`. `SecureFetcher.fetch` (`retrieval.py:243-408`) disables auto-redirects (`follow_redirects=False`), re-runs `validate_url` + `resolve_and_verify_destination` on every `301/302/303/307/308` hop, pins the socket IP via `PinningSyncBackend` (`expected_ips` intersection check preventing TOCTOU DNS rebinding), disables keepalive reuse (`max_keepalive_connections=0`), and bounds streaming downloads in 16 KiB chunks (`5 MiB` default; `2 MiB` + `HttpsRetrievalPolicy` in `vps_agent/research_job.py:86-87`).
  2. **Gap A — Playwright Proxy Loopback Bypass & Server-Side Redirect Gap (`browser.py:165-209`):** `browser.py:167` passes `proxy={"server": proxy.proxy_url, "bypass": ""}` to Playwright `p.chromium.launch(...)` while also passing `"--proxy-bypass-list=<-loopback>"` in `args` (`line 170`). Playwright's `proxy` option overrides Chromium's proxy bypass configuration with an empty bypass string (`""`) lacking `<-loopback>`, leaving Chromium's built-in implicit loopback bypass (`127.0.0.0/8`, `[::1]`, `localhost`) active. Simultaneously, Playwright's `context.route("**/*", _route_filter)` (`line 209`) only intercepts initial navigation/subresource requests—Chromium follows server-side HTTP `301/302/307/308` redirects internally without re-invoking `context.route`. Consequently, an external page that triggers browser fallback and responds with a redirect to `http://127.0.0.1:8091/...` can bypass both `_route_filter` and `OutboundFilteringProxy`. Additionally, `browser.py:235-264` loads `page.content()` and `page.evaluate(...)` into memory with no response/DOM byte cap, and `OutboundFilteringProxy._handle_client` (`browser_proxy.py:261-274`) inspects only the first HTTP request on a plain-HTTP socket before entering raw bidirectional `_tunnel_sockets`.
  3. **Gap B — `PinningSyncBackend.connect_tcp` Does Not Check `allowed_ports` (`retrieval.py:51-94`):** Port validation (`{80, 443}`) exists only in `ResearchSecurityPolicy.validate_url`, not in `PinningSyncBackend.connect_tcp(host, port, ...)`. Any caller using `PinningHTTPTransport` without calling `validate_url` on every hop bypasses port restrictions.
  4. **Gap C — `ApiSearchProvider` Cross-Origin API Key Leak, Redirect Port Bypass & Unbounded Body Read (`api_provider.py:48-62`):** `ApiSearchProvider.search` sets `"X-Subscription-Token": self.api_key` alongside `"Authorization"` and configures `httpx.Client(transport=transport, follow_redirects=True)` without calling `policy.validate_url`. On a cross-origin `30x` redirect, `httpx` strips `Authorization` **but preserves `X-Subscription-Token`**, leaking `self.api_key` to the redirect target, following redirects to arbitrary non-80/443 ports, and reading unbounded response bodies into RAM (`client.get`).
  5. **Gap D — `DuckDuckGoProvider` & `SearXNGProvider` Transport Inconsistencies (`duckduckgo.py:59-67, 110, 121`; `searxng.py:26, 64-68, 111-112`):** `DuckDuckGoProvider` Attempt 1 delegates to third-party `DDGS().text(...)` (`duckduckgo.py:59-66`), bypassing `PinningHTTPTransport` and `trust_env=False`, and Attempt 2 (`client.post`) buffers full HTML responses without streaming byte caps. `SearXNGProvider` defaults to `base_url="http://localhost:8080"`: `health_check()` (`line 111`) uses raw `httpx.Client()` and reports healthy, whereas `search()` (`line 64`) uses `PinningHTTPTransport`, which deterministically blocks `localhost`, RFC1918 LAN hosts, and Tailscale hosts—breaking self-hosted SearXNG deployments.
- **Remediation:**
  - In `browser.py`, set `proxy={"server": proxy.proxy_url, "bypass": "<-loopback>"}` (and remove conflicting duplicate CLI flags), close plain-HTTP proxy connections after single request (`Connection: close` in `browser_proxy.py`), and enforce response byte limits.
  - Enforce `port in self.policy.allowed_ports` directly inside `PinningSyncBackend.connect_tcp`.
  - Disable `follow_redirects=True` in `ApiSearchProvider`, stream responses with a strict byte cap across all search providers, and validate `SearXNGProvider.base_url` via an explicit operator-configured service endpoint policy (`network_security.safe_execute_http`) rather than public-web `PinningHTTPTransport`.

---

### [IQ06-04] HIGH (Confidence: Confirmed) — Citation Verification Bypass on Multi-Source `[1, 2]` & Repeated Markers, Fabricated Fallback Citations in `synthesis.py`, Cross-Run Corrupt Persistence in `record_citations`, and Destructive Line Replacement in `repair.py`
- **Locations:**
  - `app/services/research/citations.py:26, 100-123, 210-260, 297-342` (`CitationEngine.extract_citation_indices`, `validate_citations`, `record_citations`)
  - `app/services/research/manager.py:527-533` (`ResearchManager.execute_synthesis_and_citation_step`)
  - `app/services/research/synthesis.py:1206-1221` (`ResearchSynthesizer.assemble_research_report`)
  - `app/services/research/repair.py:153-210` (`EvidenceRepairEngine.repair_deliverable`)
- **Tables:** `research_citations`, `research_sources`
- **Root Cause & Mechanics:**
  1. **Entailment check bypassed on grouped citations `[1, 2]` and subsequent `[N]` occurrences (`citations.py:211-259`):** `extract_citation_indices` splits `[1, 2]` into `[1, 2]` (note also `CITATION_REGEX` does not parse `[1-3]` ranges despite its line-25 comment). Then `validate_citations` searches for `marker = f"[{idx}]"` via `m_pos = body_markdown.find(marker)` (`line 212`). When a sentence cites `[1, 2]` (which `ResearchSynthesizer.assemble_research_report` itself generates at `synthesis.py:1219`!), `body_markdown.find("[1]")` returns `-1`, **skipping `if m_pos != -1:` (`lines 213-259`) completely**—so `verify_claim_against_source` never runs, no error is appended, and `is_valid` returns `True` even for contradicted or ungrounded claims! Even for single `[1]` markers, `.find("[1]")` inspects **only the first occurrence** in the entire report, leaving all subsequent claims citing `[1]` unaudited.
  2. **Fabricated modulo citations (`synthesis.py:1217-1218`):** In `assemble_research_report`, if a claim has no matching evidence `source_id` in `sources`, lines 1217-1218 execute `if not cites and sources: cites.append(str((idx % len(sources)) + 1))`—fabricating a citation to an unrelated source.
  3. **Corrupt & unscoped `record_citations` (`manager.py:532`, `citations.py:297-342`):** `manager.py:532` calls `self.citation_engine.record_citations(project_id, task_id, audit)` **without passing `sources=sources` or `research_run_id`**. `record_citations` falls back to `SourceLibrary().list_sources(project_id, limit=200)` (unscoped across all runs!), never populates `research_citations.research_run_id`, ignores `task_id`, and loops `for idx in range(1, (audit.get("total_citations") or len(source_by_idx)) + 1):`—treating the *count* of distinct markers as a contiguous `1..K` index range (binding `[3]` to source `1`, and when `total_citations == 0`, recording *every* project source into `research_citations`).
  4. **Destructive repair & bibliography corruption (`repair.py:154-163, 206-209`):** `EvidenceRepairEngine` searches `current_md.find(f"[{idx}]")` without slicing off `## References` first (so if `[1]` only appeared inside `[1, 2]` in the body, `.find("[1]")` matches `[1] **Title**` in `## References` and overwrites the bibliography!) and replaces the entire line `current_md[line_start:line_end]`, wiping out adjacent sentences and Markdown list prefixes on multi-sentence lines.
- **Remediation:**
  - Scan every citation occurrence in `body_markdown` using `CITATION_REGEX.finditer` (supporting ranges `[1-3]`), auditing *every* citing sentence/table row against each cited source index; remove the modulo citation fabrication in `synthesis.py:1217-1218`; pass run-scoped `sources`, `cited_indices`, and `research_run_id` to `record_citations`; and scope `repair.py` replacements strictly to individual citing sentences before `## References`.

---

### [IQ06-05] MEDIUM-HIGH (Confidence: Confirmed) — Cross-Module Field & Case Mismatches Break Coverage Authority Metrics, Corroborated-Claim Counting, Evidence-Gap Queries, and Currency Entailment
- **Locations:**
  - `app/services/research/coverage.py:37-41, 106-135` (`assess_evidence_coverage`)
  - `app/services/research/planner.py:200-209` (`ResearchPlanner.identify_evidence_gaps`)
  - `app/services/research/entailment.py:69-85, 96-112, 304-322, 341-349` (`verify_claim_against_source`)
- **Root Cause & Impact:**
  1. **Always-zero source authority (`coverage.py:37-41`):** Reads `s.get("reliability_score", 0.0)` and `s.get("is_primary")`, whereas `SourceLibrary.list_sources` (`sources.py:354-360`, `migrations.py:1427`) stores `quality_score` and `reliability_assessment_json`. As a result, `authoritative_sources_count` is always `0` and `average_source_authority` is always `0.0`.
  2. **Corroborated claims excluded from `supported_claims` (`coverage.py:106-110, 126`):** Checks `c.get("verification_status") in ("SUPPORTED", "supported") or c.get("status") in ("corroborated", "supported", "verified")`. Rows from `EvidenceLedger.list_claims` have column `verification_status` (no `status` key!), and multi-source verified claims have `verification_status == "corroborated"` (`verification.py:486`). Consequently, claims corroborated across 2+ independent publishers are excluded from `supported_claims`, yielding `corroborated_claims_count == 0` and preventing deliverables from reaching `"SUFFICIENT"`.
  3. **Dead unverified/contradicted claim gap-query generator (`planner.py:201-209`):** `identify_evidence_gaps` checks `claim.get("verification_status") in ("UNVERIFIED", "INSUFFICIENT_EVIDENCE", "CONTRADICTED")` (uppercase only), whereas `EvidenceLedger.list_claims` returns lowercase SQLite values (`'unverified'`, `'insufficient_evidence'`, `'contradicted'`).
  4. **Broken `\b` regex on `$` currency metrics & unstemmed predicate check (`entailment.py:102, 307, 344`):** `extract_numbers_and_metrics` formats dollar amounts as `f"${val}"` (`"$500"`), and line 307 tests `re.search(r"\b" + re.escape(val) + r"\b", clean_source)`. Because `$` is non-word (`\W`), `\b\$` never matches after whitespace (`"awards $500 million"`), causing every non-verbatim paraphrased claim containing a `$` figure to fail entailment with `INSUFFICIENT_EVIDENCE`. At line 344, unstemmed words `("favored", "voted", "approved", "unanimously", "prohibited")` are checked for membership in `claim_predicates` (which contains `_stem(w)` values `"favor"`, `"vot"`, `"approv"`, `"unanimousl"`, `"prohibit"`), so 5 of 7 guard predicates can never match.
- **Remediation:**
  - Read `s.get("quality_score", s.get("reliability_score", 0.0))` and normalize `(c.get("verification_status") or "").lower() in ("supported", "corroborated")` in `coverage.py` and `planner.py`; use `(?:(?<!\w)|(?<=\s))` instead of `\b` before `$` and compare stemmed predicates `{_stem(p) for p in ...}` in `entailment.py`.

---

### [IQ06-06] MEDIUM (Confidence: Confirmed) — Lead #3 Cross-Module & Mirror Audit: Unwired `ResearchSecurityScanner`, Unconfined `SourceLibrary` Path Join & Cross-Project `get_source_versions`, No-Op Telemetry/Cache, Hardcoded Domain Templates, and `research_runtime` Mirror Drift
- **Locations:**
  - `app/services/research/manager.py:127-139, 241-248, 357-372`
  - `app/services/research/security.py:53-123` (`ResearchSecurityScanner`, `wrap_untrusted_evidence`)
  - `app/services/research/sources.py:47-50, 207-211, 302-313, 325-337, 384-413`
  - `app/services/research/telemetry.py:65-111` (`ResearchTelemetryService.record_event`)
  - `app/services/research/cache.py:71-96` (`ResearchCache`)
  - `app/services/research/native_retrieval.py:19-32` (`_HttpsRetrievalPolicy`)
  - `app/services/research/synthesis.py:9-11, 37-46, 340-398, 505-540, 613-725, 764-851, 916-1012`
  - `vps_agent/research_runtime/retrieval.py`, `vps_agent/research_runtime/runtime-manifest.json`, `scripts/build_retrieval_worker.py:13-35`
- **Root Cause & Findings:**
  1. **Prompt-injection scanner is completely unwired in production:** `ResearchManager.__init__` instantiates `self.scanner = ResearchSecurityScanner()` (`manager.py:127`), but neither `self.scanner` nor `wrap_untrusted_evidence` / `scan_content_for_injections` has a single production caller anywhere in `app/`. Scraped web text flows raw into `research_sources`, `knowledge_records`, and LLM synthesis inputs.
  2. **`SourceLibrary` filesystem & project-isolation defects (`sources.py`):** `_get_project_dir` (`lines 47-50`) joins `self.data_dir / project_id` and creates directories/files (`lines 208-210`) *before* SQLite checks the `projects(id)` FK (allowing path traversal if an unvalidated `project_id` reaches `record_source`); `get_source_versions(self, project_id, source_id)` (`lines 302-313`) ignores `project_id` completely in its `SELECT`; `add_source` (`lines 52-76`) hardcodes `retrieval_method='http'` even when `HeadlessBrowserService` retrieved the document (`manager.py:357-371`); and `list_sources` / `reuse_source_in_run` (`lines 325, 384`) execute inline `CREATE TABLE IF NOT EXISTS research_source_reuses` DDL lacking `reused_at` while line 409 inserts `reused_at` (relying on Migration M15 having already run).
  3. **Dead `ResearchTelemetryService.record_event` & `ResearchCache`:** `record_event` (`telemetry.py:65-110`) builds a `ResearchTelemetryRecord` dataclass and discards it, only writing to SQLite `if provider:` (`line 82`)—and `ResearchManager` never passes `provider=` in any of its 6 `record_event` calls (`manager.py:241, 379, 447, 477, 535, 574`), turning every telemetry call into an empty DB open/commit/close (without `try/finally: conn.close()`). `ResearchCache` (`cache.py:74-77`) accepts `db_path=self.base_dir / "research_cache.db"` (`manager.py:128`), ignores `db_path`, and `self.cache` is never read or written anywhere.
  4. **Unused `_HttpsRetrievalPolicy` & `research_runtime` mirror drift:** `native_retrieval.py:27-31` defines `_HttpsRetrievalPolicy` (plus unused imports `SecureFetcher`, `DocumentExtractor`, `detect_challenge_page`) and never uses it (relying instead on `vps_agent.research_job.perform_retrieval` importing `HttpsRetrievalPolicy` from `vps_agent.research_fetch`). Comparing `app/services/research/` against `vps_agent/research_runtime/runtime-manifest.json` confirms `policy.py` and `retrieval.py` SHA-256 hashes in `runtime-manifest.json` do not match `app/services/research/{policy,retrieval}.py` (464 vs 448 lines in `retrieval.py`—comment/docstring drift; functional logic currently matches), and `scripts/build_retrieval_worker.py:13-29` mutates tracked `vps_agent/` files in-place (corroborating `AUD-0040`).
  5. **Hardcoded domain boilerplate in `synthesis.py`:** Despite claiming `"Completely domain-agnostic ... Zero cross-domain boilerplate contamination"` (`lines 9-11`), `_detect_domain` (`lines 37-46`) matches keywords like `"cyber"`, `"solar"`, `"grid"`, `"volunteer"`, `"donor"` and emits hundreds of lines of uncited, hardcoded domain policies, SLAs, contact emails (`lead@organization.internal`), and 90-day task tables unrelated to retrieved evidence.
- **Remediation:**
  - Wire `ResearchSecurityScanner.scan_text` / `wrap_untrusted_evidence` into `execute_fetch_and_extract_step` and `context_packet.py`; confine `_get_project_dir` with `.resolve().is_relative_to(self.data_dir.resolve())`, scope `get_source_versions` via `JOIN research_sources s ON s.id = source_id WHERE s.project_id = ?`, and remove inline `CREATE TABLE` DDL from `sources.py`; persist `ResearchTelemetryRecord` (with `try/finally: conn.close()`); and make `build_retrieval_worker.py` stage into a build temp directory with a read-only parity check in CI/pytest.

---

## Part 1B — Detailed Evidence-Backed Findings for IQ-02 (`inference.py`, `routes/inference.py`, `routes/chat.py`, `model_router.py`, `context_packet.py`)

### [IQ02-01] HIGH (Confidence: Confirmed) — SSRF & Security Policy Bypass: Rejected Inference Backends Are Persisted with `is_active = 1` and Dispatched by `send_chat_completion` Without `validate_endpoint_url` or IP Pinning
- **Locations:**
  - `app/routes/inference.py:55-82` (`add_backend`), `103-126` (`configure_backend`)
  - `app/services/inference.py:194-250` (`get_active_backend`, `get_ordered_backends`, `register_inference_backend`)
  - `app/services/inference.py:439, 496-619` (`send_chat_completion`)
- **Routes / Tables:**
  - `POST /inference/backends/add`, `POST /chat/send`, `POST /api/v1/chat/deliberate` (plus orchestration callers of `send_chat_completion_sync`)
  - Table: `inference_backends`
- **Root Cause:**
  1. `add_backend` (`app/routes/inference.py:68-80`) calls `register_inference_backend(...)` **before** calling `test_inference_endpoint(...)`. `register_inference_backend` (`app/services/inference.py:222-249`) performs **zero URL validation** and inserts the row with `is_active = 1, status = 'untested'`.
  2. When `test_inference_endpoint` rejects a prohibited URL via `validate_endpoint_url` (e.g., cloud metadata `http://169.254.169.254`, arbitrary internal/localhost ports, non-HTTP schemes, or DNS-rebinding hosts), `add_backend` (`line 80`) merely sets `status = 'error'`—**leaving `is_active = 1` in `inference_backends`**.
  3. Unlike `get_active_backend()` (`inference.py:197`, which requires `WHERE is_active = 1 AND status = 'ready'`), `get_ordered_backends()` (`inference.py:210`) executes `SELECT * FROM inference_backends WHERE is_active = 1 ORDER BY priority ASC, created_at ASC`—**including all `status = 'error'`, `'offline'`, and `'untested'` rows**.
  4. `send_chat_completion()` (`inference.py:496-619`) **never calls `validate_endpoint_url` or `safe_execute_http`**! It instantiates a default `httpx.AsyncClient(timeout=timeout_sec, follow_redirects=False)` (with `trust_env=True` and no socket IP pinning against TOCTOU DNS rebinding) and sends HTTP `POST` requests (`{url}/v1/chat/completions` or `{url}/api/chat`) to every `is_active = 1` backend, and even reflects `resp.text[:200]` from non-200 responses into `inference_backends.error_details` and `attempts_log` (`lines 562, 615, 639`).
- **Reproduction Conditions:**
  - Register a backend with a policy-rejected URL via `POST /inference/backends/add` (and set priority 1 via `/configure` or trigger failover from a primary backend). Confirm `test_inference_endpoint` rejects the URL (`status='error'`), yet `get_ordered_backends()` returns it and `send_chat_completion()` issues an outbound `POST` directly to that rejected URL.
- **Remediation:**
  - Validate `endpoint_url` with `validate_endpoint_url(endpoint_url, allow_localhost=True)` inside `register_inference_backend` (rejecting registration on failure before DB insert); route all outbound requests in `test_inference_endpoint`, `send_chat_completion`, `get_gpu_worker_status`, and `cancel_gpu_worker_request` through `network_security.safe_execute_http` (enforcing DNS-pinned socket execution on every call) with `trust_env=False`.

---

### [IQ02-02] HIGH (Confidence: Confirmed) — Port `8091` Self-Block Breaks First-Party `qc_gpu_worker` Status Probe, `<50 ms` Hardware Cancellation, and Backend Verification + Unsanitized `request_id` / Unhandled Exceptions in `cancel_gpu_worker_request`
- **Locations:**
  - `app/services/network_security.py:51-67, 160-167, 253-256` (`ALLOWED_LOCALHOST_PORTS`, `ALLOWED_ENDPOINT_PORTS`, `resolve_and_pin_endpoint_url`)
  - `app/services/inference.py:141-143, 685-712` (`test_inference_endpoint`, `get_gpu_worker_status`, `cancel_gpu_worker_request`)
  - `app/routes/inference.py:40, 244-261` (`inference_index`, `api_gpu_worker_status`, `api_gpu_worker_cancel`)
- **Routes:** `GET /inference`, `GET /api/v1/inference/gpu-worker/status`, `POST /api/v1/inference/gpu-worker/cancel/{request_id}`, `POST /inference/backends/add`
- **Root Cause & Impact:**
  1. `get_gpu_worker_status` (`inference.py:687`) and `cancel_gpu_worker_request` (`inference.py:706`) default `QC_GPU_WORKER_URL` to `"http://127.0.0.1:8091"` and call `validate_endpoint_url(url, allow_localhost=True)`.
  2. However, `network_security.py` omits port `8091` from **both** `ALLOWED_ENDPOINT_PORTS` (`{80, 443, 8000, 8080, 8081, 11434}`) and `ALLOWED_LOCALHOST_PORTS` (`{8000, 8080, 8081, 11434, 50052}`). Consequently, `validate_endpoint_url("http://127.0.0.1:8091", allow_localhost=True)` **deterministically returns `(False, "Port 8091 is prohibited for service endpoints...")`**!
  3. As a result: (a) `GET /inference` and `GET /api/v1/inference/gpu-worker/status` permanently report `qc_gpu_worker` as `online: False` (`STANDBY`) even when the daemon is live; (b) `POST /api/v1/inference/gpu-worker/cancel/{request_id}` permanently fails with `{"cancelled": False, "error": "Port 8091 is prohibited..."}` (completely disabling hardware token-loop cancellation from the controller API); and (c) verifying `http://127.0.0.1:8091` via `/inference/backends/{id}/test` always marks the backend `status = 'error'`.
  4. Additionally, `cancel_gpu_worker_request` (`inference.py:710-712`) has **no `try/except`** (throwing unhandled `httpx.HTTPError` / `JSONDecodeError` -> HTTP 500 if an allowed-port worker is unreachable or returns non-JSON) and interpolates `request_id` raw into `f"{url}/v1/requests/{request_id}/cancel"` without validating `[A-Za-z0-9._-]+`.
- **Remediation:**
  - Add `8091` to `ALLOWED_LOCALHOST_PORTS` (and permit `ALLOWED_LOCALHOST_PORTS` for loopback destinations in `resolve_and_pin_endpoint_url` without opening `8091` to external global IPs); validate `request_id` against `^[A-Za-z0-9._-]{1,128}$`; and wrap `cancel_gpu_worker_request` in `try/except` returning structured failure JSON.

---

### [IQ02-03] MEDIUM-HIGH (Confidence: Confirmed) — OpenAI `/v1/chat/completions` Payload Incompatibility, Dead-Backend Failover Storm, and Orphaned Thread Timeout in `send_chat_completion_sync`
- **Locations:**
  - `app/services/inference.py:439, 496-683` (`send_chat_completion`, `send_chat_completion_sync`)
- **Root Cause & Impact:**
  1. **Missing `"model"` & non-standard top-level fields on `/v1/chat/completions` (`inference.py:569-581`):** For any non-`ollama` backend, `send_chat_completion` constructs `payload = {"messages": ..., "temperature": ..., "max_tokens": ..., "stream": False}` **without `"model"`** (even when `backend["model_name"]` is populated!) and injects custom `qc_gpu_worker` fields (`"json_schema"`, `"request_id"`, `"tenant_id"`) directly at the top level. Standard OpenAI-compatible servers (vLLM, LiteLLM, OpenAI, LM Studio multi-model, OpenRouter) reject missing `"model"` and unknown top-level keys (`request_id`, `tenant_id`, `json_schema` vs `response_format`) with `HTTP 400`.
  2. **No circuit-breaker / health ordering in failover (`inference.py:210, 496-635`):** Because `get_ordered_backends` does not order `'ready'` backends ahead of `'offline'`/`'error'` backends or apply a cooldown window, every chat/orchestration request repeatedly blocks for up to `timeout_seconds` (30–45s) on dead higher-priority backends before reaching a healthy fallback.
  3. **Orphaned background thread & unhandled `TimeoutError` (`inference.py:677-682`):** When `send_chat_completion_sync` runs while an event loop is active, it spawns a `ThreadPoolExecutor(max_workers=1)` and waits `.result(timeout=130)`—Wait: `with ThreadPoolExecutor(max_workers=1) as pool:` calls `pool.shutdown(wait=True)` in `__exit__`, so after `.result(timeout=130)` raises `concurrent.futures.TimeoutError`, `__exit__` **still blocks waiting for `_run_coro` to finish** and then propagates an uncaught `TimeoutError` (instead of a `{"success": False, ...}` dict) when cumulative candidate timeouts exceed 130s!
- **Remediation:**
  - Include `"model": backend.get("model_name")` when present and gate `qc_gpu_worker`-specific top-level fields (`request_id`, `tenant_id`, raw `json_schema`) by `backend_type` (using standard `response_format` for OpenAI-compatible endpoints); prioritize `status = 'ready'` backends ahead of `error`/`offline` backends with a short retry cooldown; and catch `TimeoutError` in `send_chat_completion_sync` (using `shutdown(wait=False, cancel_futures=True)`).

---

### [IQ02-04] MEDIUM-HIGH (Confidence: Confirmed) — Systemic SQLite Connection Leaks Across `inference.py`, `chat.py`, and `context_packet.py`, Plus Synchronous Blocking I/O Inside `async def` Handlers
- **Locations:**
  - `app/services/inference.py:186-201, 208-213, 235-249, 259-271, 273-285, 287-315, 329-344, 400-423, 439, 469-486, 537-634`
  - `app/routes/chat.py:26-34, 43-85, 197-206, 253-261, 288-296, 316-324, 416-471, 484-490, 615-865`
  - `app/services/context_packet.py:152-160, 337-347`
- **Root Cause & Impact:**
  1. **`with get_db_connection() as conn:` leak (`context_packet.py:152, 337`):** `sqlite3.Connection.__exit__` commits or rolls back transactions **without closing the connection**. Every call to `build_project_context_packet()` leaks **2 open SQLite file handles/connections** until GC (holding WAL read snapshots under load).
  2. **18 unguarded `conn = get_db_connection()` sites without `try/finally`:** All 11 SQLite functions in `app/services/inference.py` and 7 SQLite functions/handlers in `app/routes/chat.py` call `conn.close()` only on the happy path; any `sqlite3.OperationalError` (`database is locked`) or `IntegrityError` leaks the connection.
  3. **Event-loop starvation in `async def` handlers:**
     - `async def send_chat_completion` (`inference.py:424`) runs synchronous SQLite reads/writes (`get_ordered_backends`, `update_backend_status`) and disk-backed `PagedKVManager` I/O directly on the FastAPI event loop.
     - `async def chat_send` (`chat.py:405-472`) runs 8+ synchronous SQLite queries and filesystem reads (`build_context_messages` -> `build_project_context_packet`) directly on the event loop.
     - `async def chat_deliberate_api` (`chat.py:615, 627, 646, 658, 682, 686, 725, 745, 794-845, 865`) wraps `advance_deliberate_project` in `run_in_threadpool`, but executes `build_coherent_user_status`, `get_run_for_project`, and the entire durable-project creation & intake persistence pipeline (`lines 794-844`) synchronously on the event loop.
- **Remediation:**
  - Replace `with get_db_connection() as conn:` with `closing(get_db_connection())` or `try/finally: conn.close()`, add `try/finally` across all DB helpers in `inference.py` and `chat.py`, and offload synchronous DB/disk work in `async def` routes via `run_in_threadpool`.

---

### [IQ02-05] MEDIUM-HIGH (Confidence: Confirmed) — Cross-Project Context Leakage in Standalone Chat Sessions, Legacy `default-session` Takeover, Silent Message Drop on Backend Error State, and Failover Error History Pollution
- **Locations:**
  - `app/routes/chat.py:57-66, 98-150, 200-232, 328-367, 419-472`
- **Routes / Tables:** `GET /chat`, `GET /chat/context-preview`, `POST /chat/send` | Tables: `chat_conversations`, `chat_messages`, `projects`, `deliverables`, `artifact_metadata`
- **Root Cause & Impact:**
  1. **Undisclosed cross-project injection in standalone sessions (`chat.py:105-149` vs `350-366`):** When a session is explicitly set to `-- No Project (Standalone) --` (`project_id = None`), `GET /chat/context-preview` (`lines 350-366`) reports `"mode": "standalone", "project_context": None, "notice": "Conversation operates in standalone / project-independent mode."` In reality, `build_system_context` (`lines 106-112`) checks `if p["name"].lower() in query_lower or p["id"].lower() in query_lower:` across **all projects in the database**—so any prompt containing a substring matching any project name (e.g. `"API"`, `"Solar"`, `"Test"`) silently binds that project for the turn and injects its full 3,500-token `build_project_context_packet` (including raw artifact file contents!). Even when no substring matches (`lines 121-131`), it injects up to 8 projects' names, objectives, and deliverables into the standalone system prompt.
  2. **Legacy `default-session` takeover (`chat.py:57-66`):** `chat_messages` has no `user_id` column or FK to `chat_conversations`. If `default-session` is absent from `chat_conversations`, the first authenticated user calling `/chat?session_id=default-session` or `POST /chat/send` with default `session_id="default-session"` inserts `('default-session', username, ...)` and inherits any pre-existing `chat_messages` under `session_id = 'default-session'`.
  3. **Silent user-prompt drop & permanent chat lockout after a single backend error (`chat.py:419-421`):** `chat_send` gates on `active_backend = get_active_backend()` (`WHERE is_active = 1 AND status = 'ready'`). If the primary backend experiences one transient timeout/HTTP error, `send_chat_completion` marks it `status = 'error'`; if fallback backends are `'untested'` or `'error'`, `get_active_backend()` becomes `None`, causing `chat_send` to silently drop the user's message with a 302 redirect and causing `/chat` (`chat.html:8`) to lock into `"Inference Engine Offline"` without ever attempting recovery.
  4. **Error trace pollution in LLM conversation context (`chat.py:456-467, 207-223`):** Failed completions are saved into `chat_messages` with `role = 'assistant'` and `content = "Error from model backend: All N candidate inference backend(s) failed. Failover summary: [...]"`, which `build_context_messages` subsequently feeds back to the model as prior assistant turns.
- **Remediation:**
  - Respect explicit `project_id is None` in `build_system_context` (never auto-attach projects via substring matching or dump cross-project portfolios into standalone sessions, and keep `chat_context_preview` identical to `build_system_context`); remove implicit `'default-session'` claiming; allow `chat_send` to attempt `get_ordered_backends()` recovery instead of hard-blocking on `status == 'ready'`; and tag error messages (`role = 'system_error'` or metadata flag) so `build_context_messages` excludes them from model prompts.

---

### [IQ02-06] MEDIUM (Confidence: Confirmed) — `chat_deliberate_api` Non-Dict JSON Crash, Unbounded `max_steps`, Non-Atomic 6-Transaction Project Creation, Unchecked `project_id` FKs, and Non-Constant-Time Admin Password Comparison
- **Locations:**
  - `app/routes/chat.py:286-325, 500-522, 601-866`
  - `app/routes/inference.py:215-223`
- **Routes:** `POST /api/v1/chat/deliberate`, `POST /chat/new`, `POST /chat/project`, `/api/v1/inference/*`
- **Root Cause & Impact:**
  1. **HTTP 500 on valid non-object JSON & invalid/unbounded `max_steps` (`chat.py:518-522, 669, 711, 732, 851`):** `body = await request.json()` does not verify `isinstance(body, dict)`, so JSON payloads like `[]`, `null`, or `"hi"` crash at `body.get("intake")` with `AttributeError` (HTTP 500). `int(body.get("max_steps", 5))` raises unhandled `ValueError`/`TypeError` on non-numeric values and enforces no upper cap (e.g. `1 <= max_steps <= 25`), allowing unbounded step execution in a worker thread.
  2. **Non-atomic multi-step durable project initialization (`chat.py:794-844`):** `create_project_with_run`, `persist_requirement_ledger`, `save_project_memory_state`, two `record_epistemic_item` calls, and `ensure_deliberate_task_contracts` execute across 6 independent SQLite transactions. An exception in requirement parsing or contract setup leaves an orphaned, partially initialized `projects` + `orchestration_runs` row permanently committed. Also, `action in ("park", "cancel", "resume", "steer", "clarify", "advance")` (`lines 601-746`) never verifies `proj_svc.get_project(project_id)` exists (returning 500s or empty status dicts instead of 404).
  3. **Unchecked `project_id` FK in `chat_new` / `chat_set_project` (`chat.py:286-295, 314-324`):** `chat_conversations.project_id` has a foreign key to `projects(id)`. Submitting a stale/deleted `project_id` raises an unhandled `sqlite3.IntegrityError` (HTTP 500) and leaks `conn`.
  4. **Timing side-channel on admin password Bearer fallback (`chat.py:504`, `routes/inference.py:220`):** `tok == settings.admin_password` uses non-constant-time string equality instead of `hmac.compare_digest` (and does not guard against empty `settings.admin_password` in non-production environments).
- **Remediation:**
  - Coerce non-dict JSON bodies to `{}` (or reject with HTTP 400), validate `max_steps` as a bounded integer (`1..25`), verify `proj_svc.get_project` (returning 404/400) before mutating or binding `project_id`, wrap durable project bootstrap in a single coordinated transaction/cleanup block, and use `bool(settings.admin_password) and hmac.compare_digest(tok.encode(), settings.admin_password.encode())`.

---

### [IQ02-07] MEDIUM (Confidence: Confirmed) — `build_project_context_packet` Unconfined & Unvalidated Artifact File Read, Legacy M09 vs M13 CAS Split, Token-Budget Overflow / Wholesale Deliverable Drop, and Nullable-Column Crashes
- **Locations:**
  - `app/services/context_packet.py:58-66, 102, 151-225, 295, 385-427`
- **Tables:** `artifact_metadata` (M09) vs `artifacts` / `artifact_versions` (M13)
- **Root Cause & Impact:**
  1. **Unconfined filesystem read & quarantined artifact injection as `verified_records` (`context_packet.py:154-174, 200-225`):** Queries `SELECT ... storage_path, provenance, validation_state FROM artifact_metadata WHERE project_id = ?` **without filtering `validation_state = 'valid'`** and reads `Path(storage_path).read_text(...)` **without confining `Path(storage_path).resolve()` to `settings.data_dir`**. Quarantined or invalid artifacts in `artifact_metadata` are embedded verbatim inside `<!-- Section: Decisions & Deliverables | Trust: verified_records -->`. Meanwhile, canonical M13 CAS artifacts stored in `artifacts` / `artifact_versions` are never queried at all.
  2. **Silent discard of matched project artifacts (`context_packet.py:208-217`):** Lines 209-215 append `Referenced Project Artifact` blocks to `dec_lines` when `art["filename"].lower() in query_lower`, **but line 217 evaluates `if (decisions or all_deliverables) else ""`**, discarding all matched artifacts whenever a project has no decisions or deliverables yet! Also an empty `art["filename"]` (`""`) trivially matches every `query_lower`.
  3. **Token budget overflow & coarse all-or-nothing pruning (`context_packet.py:386-427`):**
     - `total_estimated` omits the 330-char packet header, section HTML comments, and `Notice of Omitted Context` footer (~180–300 tokens combined), so `final_tokens` regularly exceeds `token_budget`.
     - Priority 1–3 (`required: True`) sections have no size cap and can exceed `token_budget` on their own.
     - Non-required sections are dropped wholesale (`line 402`): because Priority 4 (`Decisions & Deliverables`) embeds up to `6 * 2500 = 15,000` chars (~3,750 tokens) of raw artifact text, a 3,500-token chat budget causes the **entire `Decisions & Deliverables` section** (every deliverable name/status and every decision!) to be omitted instead of truncating embedded artifact previews first.
  4. **Weak untrusted-evidence boundary & nullable dereferences:** Untrusted uploaded file chunks (`Priority 4.5`) and scraped candidate knowledge snippets (`Priority 7`) are placed directly in the system prompt separated only by spoofable HTML comments `<!-- Section: ... -->`. Nullable fields (`project["selected_path_id"]` pointing to a missing path at `line 61`, `d["decided_at"][:10]` at `line 180`, `art["filename"].lower()` at `lines 201, 210`, `summary["status_assessment"].upper()` at `line 295`) lack `None` guards.
- **Remediation:**
  - Read canonical artifacts through `artifact_service` (filtering `validation_status == 'valid'` and confining legacy `storage_path` under `settings.data_dir.resolve()`); include `embedded_artifact_names` in the line-217 condition; account for header/wrapper tokens upfront and progressively trim embedded artifact bodies before dropping core deliverable/decision metadata; wrap untrusted sections with `wrap_untrusted_evidence`; and guard nullable fields.

---

### [IQ02-08] MEDIUM (Confidence: Confirmed) — `model_router.py` Model-Blind Capability Verification (`F-18` Incomplete Fix) and Per-Node N+1 SQLite Connection Churn
- **Locations:**
  - `app/services/orchestration/model_router.py:63-71, 136-152, 161-210` (`_model_matches`, `eligible_nodes`, `verify_node_model_capability`)
- **Tables:** `infrastructure_capabilities`, `infrastructure_verifications`
- **Root Cause & Impact:**
  1. **Model-blind probe lookup (`lines 140-150` vs `199-208`):** `verify_node_model_capability(node_id, model, ...)` stores only one shared `cap_id = f"cap-{node_id}-inference"` row and embeds `model` only inside free-text `details = f"Model '{model}': ..."`. `eligible_nodes` then queries `SELECT result_status FROM infrastructure_verifications WHERE node_id = ? AND verification_test = 'model_inference_probe' ORDER BY verified_at DESC LIMIT 1` **without filtering by `model`**. Thus, passing a probe for `qwen2.5:0.5b` falsely marks an unprobed `qwen2.5:32b` on the same node as verified, while a single failed probe for a missing tag marks *every* working model on that node unverified.
  2. **N+1 SQLite connection open/close inside node loop (`lines 138-151`):** Opens and closes a fresh SQLite connection per candidate node inside `for n in nodes:` on every scheduler dispatch tick instead of batch-loading verification statuses once in `node_inventory()`.
  3. **Tag fallback asymmetry (`lines 63-71` vs `chat.py:671, 713, 734, 853`):** `_model_matches(requested, available)` only falls back by model family when `":" not in requested`, yet `chat_deliberate_api` hardcodes default `preferred_model = "qwen2.5:3b"` (with `:3b`), preventing nodes hosting `qwen2.5:7b` or `qwen2.5:14b` from matching when no `:3b` tag is installed.
- **Remediation:**
  - Key capability verification by `(node_id, model)` (or structured column/capability ID `f"cap-{node_id}-inference-{model}"`), preload verified `(node_id, model)` pairs in `node_inventory()` in one query, and allow configurable family/tier fallback when default `preferred_model` wasn't explicitly pinned by the caller.

---

## Part 2 — Subsystem Assessments

### 1. `research` Subsystem (+ `research_checkpoint.py` & `vps_agent` Research Runtime)
- **Architectural Strengths:** The subsystem has a well-conceived defense-in-depth architecture for native worker attestation (`NativeRetrievalVerifier` HMAC-signed controller re-observation receipts, killable `subprocess.Popen` deadline isolation in `vps_agent/research_job.py`, append-only SQLite triggers on `research_feedback_items` and `research_retrieval_events`, conservative non-refundable budget reservations in `retrieval_attempts.py`, and socket-level IP pinning in `SecureFetcher` / `PinningSyncBackend`). `ClaimDocumentReview` and `verify_financial_document` fail closed cleanly with strict duplicate-key JSON rejection and 64-digit `Decimal` reconciliation.
- **Systemic Weaknesses:** The subsystem suffers from **two divergent generations of code coexisting without integration**:
  1. The newer Increment-level append-only attestation stack (`feedback.py`, `native_retrieval.py`, `retrieval_attempts.py`, `claim_contracts.py`, `financial_reasoning.py`) is clean and fail-closed, **but its schema (`install_feedback_schema`) is not even installed by `app/migrations.py`**, leaving it opt-in only.
  2. The active production research pipeline (`research_checkpoint.py`, `manager.py`, `search.py`, `sources.py`, `verification.py`, `coverage.py`, `citations.py`, `synthesis.py`, `repair.py`, `routes/research.py`, `templates/research/index.html`) had 0% prior manual logic review and contains **critical cross-module contract mismatches**: `orchestration_runs.id` vs `research_runs.id` foreign-key violations silently eating all checkpoint search/claim records (`IQ06-01`), stored XSS and broken template bindings in `research/index.html` (`IQ06-02`), Playwright proxy loopback bypass and search-provider key-leak/port gaps (`IQ06-03`), `[1, 2]` entailment bypass + broken `record_citations` + fabricated fallback citations (`IQ06-04`), `quality_score` vs `reliability_score` and case-sensitivity mismatches (`IQ06-05`), and completely unwired `ResearchSecurityScanner` / dead `ResearchTelemetryService` / stale `vps_agent/research_runtime` manifest hashes (`IQ06-06`).

### 2. `inference_routing` Subsystem (+ `model_router.py` & `context_packet.py`)
- **Architectural Strengths:** `model_router.py` (`WorkerOllamaProvider`) properly avoids controller-to-worker direct Ollama calls for orchestrated tasks and checks `worker_task_leases` + `worker_executions` provenance (`AUD-04`) before accepting worker inference output. `network_security.py` provides a capable `safe_execute_http` primitive with IPv4-mapped IPv6 normalization and `sni_hostname` preservation.
- **Systemic Weaknesses:** `app/services/inference.py` (#1 CIS Audit Gap, score 125.0) **does not actually use `safe_execute_http`**—creating a full SSRF/validation gap between `test_inference_endpoint` and `send_chat_completion` (`IQ02-01`) while `network_security.py` simultaneously blocks the collective's own `qc_gpu_worker` port `8091` on status/cancel/verify endpoints (`IQ02-02`). Non-Ollama `/v1/chat/completions` payloads omit `"model"` and inject custom keys (`IQ02-03`). Resource and concurrency hygiene across `inference.py`, `routes/chat.py`, and `context_packet.py` is fragile: 20 SQLite connection leak sites (including `with get_db_connection()` not closing handles) and heavy synchronous SQLite/filesystem I/O inside `async def` handlers (`IQ02-04`). Finally, `routes/chat.py` leaks project data into standalone sessions (`IQ02-05`), lacks atomic project creation and dict/bounds validation in `chat_deliberate_api` (`IQ02-06`), and `context_packet.py` reads unconfined/unvalidated `artifact_metadata.storage_path` files while overflowing its own token budget or dropping `Decisions & Deliverables` wholesale (`IQ02-07`).

---

## Part 3 — Exact List of Substantively Reviewed Files (`L3`/`L4`) for CIS `audit_coverage` Ledger

All **54** files below were read 100% end-to-end and manually audited for control flow, data/schema contracts, security boundaries, error handling, and concurrency/transaction semantics (`L4` deep logic + cross-module boundary review; template/manifest files `L3` full content & sink review):

### IQ-06 Files (43 files)
1. `app/routes/research.py` (`L4`)
2. `app/services/orchestration/research_checkpoint.py` (`L4`)
3. `app/services/research/__init__.py` (`L3`)
4. `app/services/research/browser.py` (`L4`)
5. `app/services/research/browser_proxy.py` (`L4`)
6. `app/services/research/cache.py` (`L4`)
7. `app/services/research/citations.py` (`L4`)
8. `app/services/research/claim_contracts.py` (`L4`)
9. `app/services/research/coverage.py` (`L4`)
10. `app/services/research/critic.py` (`L4`)
11. `app/services/research/entailment.py` (`L4`)
12. `app/services/research/extraction.py` (`L4`)
13. `app/services/research/feedback.py` (`L4`)
14. `app/services/research/financial_reasoning.py` (`L4`)
15. `app/services/research/manager.py` (`L4`)
16. `app/services/research/native_retrieval.py` (`L4`)
17. `app/services/research/planner.py` (`L4`)
18. `app/services/research/policy.py` (`L4`)
19. `app/services/research/public_suffix.py` (`L4`)
20. `app/services/research/repair.py` (`L4`)
21. `app/services/research/retrieval.py` (`L4`)
22. `app/services/research/retrieval_attempts.py` (`L4`)
23. `app/services/research/search.py` (`L4`)
24. `app/services/research/security.py` (`L4`)
25. `app/services/research/sources.py` (`L4`)
26. `app/services/research/synthesis.py` (`L4`)
27. `app/services/research/telemetry.py` (`L4`)
28. `app/services/research/verification.py` (`L4`)
29. `app/services/research/providers/__init__.py` (`L3`)
30. `app/services/research/providers/api_provider.py` (`L4`)
31. `app/services/research/providers/base.py` (`L4`)
32. `app/services/research/providers/duckduckgo.py` (`L4`)
33. `app/services/research/providers/searxng.py` (`L4`)
34. `app/templates/research/index.html` (`L4`)
35. `vps_agent/research_fetch.py` (`L4`)
36. `vps_agent/research_job.py` (`L4`)
37. `vps_agent/research_runtime/__init__.py` (`L3`)
38. `vps_agent/research_runtime/cache.py` (`L4`)
39. `vps_agent/research_runtime/extraction.py` (`L4`)
40. `vps_agent/research_runtime/policy.py` (`L4`)
41. `vps_agent/research_runtime/retrieval.py` (`L4`)
42. `vps_agent/research_runtime/runtime-manifest.json` (`L3`)
43. `scripts/build_retrieval_worker.py` (`L4`)

### IQ-02 Files (11 files)
44. `app/services/inference.py` (`L4`)
45. `app/routes/inference.py` (`L4`)
46. `app/routes/chat.py` (`L4`)
47. `app/services/orchestration/model_router.py` (`L4`)
48. `app/services/context_packet.py` (`L4`)
49. `app/services/network_security.py` (`L4`)
50. `app/templates/chat.html` (`L3`)
51. `app/templates/inference/index.html` (`L3`)
52. `app/templates/inference/group_detail.html` (`L3`)
53. `app/templates/inference/paged_kv_widget.html` (`L3`)
54. `app/templates/inference/pipeline_widget.html` (`L3`)