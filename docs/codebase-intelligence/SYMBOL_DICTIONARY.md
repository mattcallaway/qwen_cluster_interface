# SYMBOL DICTIONARY

> Indexed Commit `2f9a21ed982d` (`repair/cis-wave1-2026-12-08`) · Generated `2026-12-08T21:05:25.043087+00:00` · Authoritative data: `docs/codebase-intelligence/data/*.jsonl` & `index.sqlite`

Full machine-readable catalog (`5,282` records): `docs/codebase-intelligence/data/symbols.jsonl`.
Query any symbol via `.\.venv\Scripts\python.exe -m tools.codebase_intelligence.query_index symbol <name>`.

## 1. Symbol Counts by Kind

| Symbol Kind | Count |
|---|---:|
| `function` | 2,921 |
| `method` | 690 |
| `constant` | 612 |
| `module` | 407 |
| `class` | 251 |
| `async_function` | 208 |
| `fixture` | 110 |
| `js_function` | 52 |
| `variable` | 22 |
| `async_method` | 9 |

## 2. Reachability Distribution

| Reachability Classification | Symbol Count | Meaning |
|---|---:|---|
| `test_only` | 2,263 | Conservative static graph reachability from production vs test roots |
| `reachable` | 1,859 | Conservative static graph reachability from production vs test roots |
| `indirectly_reachable` | 1,071 | Conservative static graph reachability from production vs test roots |
| `potentially_orphaned` | 85 | Conservative static graph reachability from production vs test roots |
| `dynamically_reachable_or_unresolved` | 4 | Conservative static graph reachability from production vs test roots |

## 3. Top 30 Production Cyclomatic Complexity Hotspots

| Qualified Symbol | Kind | Location | Lines | Cyclomatic Complexity | Reachability |
|---|---|---|---:|---:|---|
| `app.services.orchestration.deliberate_loop.advance_deliberate_project` | `function` | `app/services/orchestration/deliberate_loop.py:2392-3929` | 1538 | **238** | `indirectly_reachable` |
| `app.services.research.synthesis.ResearchSynthesizer` | `class` | `app/services/research/synthesis.py:49-1255` | 1207 | **191** | `reachable` |
| `app.services.artifacts.service.ArtifactService` | `class` | `app/services/artifacts/service.py:89-1433` | 1345 | **177** | `reachable` |
| `app.services.orchestration.intake.RequirementLedger` | `class` | `app/services/orchestration/intake.py:123-558` | 436 | **152** | `reachable` |
| `app.services.orchestration.work_mode._run_single_dag_block` | `function` | `app/services/orchestration/work_mode.py:1305-1967` | 663 | **143** | `reachable` |
| `app.services.orchestration.evaluator.evaluate_report` | `function` | `app/services/orchestration/evaluator.py:301-644` | 344 | **127** | `reachable` |
| `app.services.orchestration.tool_catalogue.ToolCatalogue` | `class` | `app/services/orchestration/tool_catalogue.py:1193-1759` | 567 | **121** | `reachable` |
| `app.services.research.claim_contracts.ClaimDocumentReview` | `class` | `app/services/research/claim_contracts.py:38-214` | 177 | **112** | `reachable` |
| `app.services.context_packet.build_project_context_packet` | `function` | `app/services/context_packet.py:38-441` | 404 | **110** | `reachable` |
| `app.services.orchestration.acceptance_harness.run_all_20_acceptance_tasks` | `function` | `app/services/orchestration/acceptance_harness.py:670-1553` | 884 | **104** | `indirectly_reachable` |
| `qc_gpu_worker.daemon.LlamaCppEngineSupervisor` | `class` | `qc_gpu_worker/daemon.py:113-576` | 464 | **103** | `reachable` |
| `app.services.research.entailment.verify_claim_against_source` | `function` | `app/services/research/entailment.py:124-370` | 247 | **102** | `reachable` |
| `app.services.orchestration.engine._evaluate_deliverables` | `function` | `app/services/orchestration/engine.py:1479-1788` | 310 | **100** | `reachable` |
| `app.services.orchestration.task_graph.validate_plan` | `function` | `app/services/orchestration/task_graph.py:299-479` | 181 | **99** | `reachable` |
| `docs.code-audit.intelligence-driven-2026-12-08-0442.raw.generate_audit_deliverables.generate_markdown_reports` | `function` | `docs/code-audit/intelligence-driven-2026-12-08-0442/raw/generate_audit_deliverables.py:339-1054` | 716 | **98** | `test_only` |
| `vps_agent.executor.execute_task` | `function` | `vps_agent/executor.py:764-1313` | 550 | **98** | `reachable` |
| `app.services.orchestration.working_memory.execute_checkpointed_work_boundary` | `function` | `app/services/orchestration/working_memory.py:1599-2173` | 575 | **97** | `reachable` |
| `app.services.worker.submit_task_result` | `function` | `app/services/worker.py:1783-2163` | 381 | **97** | `reachable` |
| `app.services.orchestration.code_proposals.CodeProposalReview` | `class` | `app/services/orchestration/code_proposals.py:71-274` | 204 | **93** | `reachable` |
| `app.services.orchestration.compositional_dag.compile_compositional_dag` | `function` | `app/services/orchestration/compositional_dag.py:531-851` | 321 | **91** | `reachable` |
| `app.services.research.feedback.ProjectEvidenceFeedback` | `class` | `app/services/research/feedback.py:35-246` | 212 | **91** | `reachable` |
| `app.services.research.extraction.DocumentExtractor` | `class` | `app/services/research/extraction.py:138-407` | 270 | **87** | `reachable` |
| `vps_agent.research_runtime.extraction.DocumentExtractor` | `class` | `vps_agent/research_runtime/extraction.py:138-407` | 270 | **87** | `reachable` |
| `app.services.orchestration.evaluator.evaluate_deliverable_acceptance` | `function` | `app/services/orchestration/evaluator.py:881-1121` | 241 | **86** | `reachable` |
| `app.routes.chat.chat_deliberate_api` | `async_function` | `app/routes/chat.py:495-870` | 376 | **84** | `reachable` |
| `vps_agent.agent.VPSWorkerAgent` | `class` | `vps_agent/agent.py:62-578` | 517 | **83** | `reachable` |
| `app.services.orchestration.tool_catalogue.ToolCatalogue.execute_tool` | `method` | `app/services/orchestration/tool_catalogue.py:1457-1759` | 303 | **82** | `reachable` |
| `app.services.research.planner.ResearchPlanner` | `class` | `app/services/research/planner.py:90-376` | 287 | **82** | `reachable` |
| `app.services.research.citations.CitationEngine` | `class` | `app/services/research/citations.py:64-342` | 279 | **79** | `reachable` |
| `app.services.orchestration.financial_ledger.reconcile` | `function` | `app/services/orchestration/financial_ledger.py:70-211` | 142 | **78** | `reachable` |

## 4. Duplicate / Shadowed Sibling Definitions (`#2` Disambiguated IDs)

| Symbol ID | Qualified Name | Location |
|---|---|---|
| `symbol:app.services.knowledge_store:record_contradiction#2` | `app.services.knowledge_store.record_contradiction` | `app/services/knowledge_store.py:920-934` |
