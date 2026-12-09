# SYMBOL DICTIONARY

> Indexed Commit `6198390fdd48` (`repair/cis-wave3-2026-12-08`) · Generated `2026-12-09T01:44:32.746219+00:00` · Authoritative data: `docs/codebase-intelligence/data/*.jsonl` & `index.sqlite`

Full machine-readable catalog (`5,395` records): `docs/codebase-intelligence/data/symbols.jsonl`.
Query any symbol via `.\.venv\Scripts\python.exe -m tools.codebase_intelligence.query_index symbol <name>`.

## 1. Symbol Counts by Kind

| Symbol Kind | Count |
|---|---:|
| `function` | 2,998 |
| `method` | 701 |
| `constant` | 623 |
| `module` | 411 |
| `class` | 256 |
| `async_function` | 208 |
| `fixture` | 111 |
| `js_function` | 53 |
| `variable` | 22 |
| `async_method` | 12 |

## 2. Reachability Distribution

| Reachability Classification | Symbol Count | Meaning |
|---|---:|---|
| `test_only` | 2,316 | Conservative static graph reachability from production vs test roots |
| `reachable` | 1,903 | Conservative static graph reachability from production vs test roots |
| `indirectly_reachable` | 1,095 | Conservative static graph reachability from production vs test roots |
| `potentially_orphaned` | 77 | Conservative static graph reachability from production vs test roots |
| `dynamically_reachable_or_unresolved` | 4 | Conservative static graph reachability from production vs test roots |

## 3. Top 30 Production Cyclomatic Complexity Hotspots

| Qualified Symbol | Kind | Location | Lines | Cyclomatic Complexity | Reachability |
|---|---|---|---:|---:|---|
| `app.services.orchestration.deliberate_loop.advance_deliberate_project` | `function` | `app/services/orchestration/deliberate_loop.py:2392-3929` | 1538 | **238** | `indirectly_reachable` |
| `app.services.research.synthesis.ResearchSynthesizer` | `class` | `app/services/research/synthesis.py:49-1265` | 1217 | **198** | `reachable` |
| `app.services.artifacts.service.ArtifactService` | `class` | `app/services/artifacts/service.py:89-1441` | 1353 | **177** | `reachable` |
| `app.services.orchestration.work_mode._run_single_dag_block` | `function` | `app/services/orchestration/work_mode.py:1368-2047` | 680 | **164** | `reachable` |
| `app.services.context_packet.build_project_context_packet` | `function` | `app/services/context_packet.py:45-577` | 533 | **162** | `reachable` |
| `app.services.orchestration.intake.RequirementLedger` | `class` | `app/services/orchestration/intake.py:123-570` | 448 | **159** | `reachable` |
| `app.services.orchestration.evaluator.evaluate_report` | `function` | `app/services/orchestration/evaluator.py:301-644` | 344 | **127** | `reachable` |
| `app.services.orchestration.tool_catalogue.ToolCatalogue` | `class` | `app/services/orchestration/tool_catalogue.py:1193-1759` | 567 | **121** | `reachable` |
| `app.services.research.claim_contracts.ClaimDocumentReview` | `class` | `app/services/research/claim_contracts.py:38-214` | 177 | **112** | `reachable` |
| `qc_gpu_worker.daemon.LlamaCppEngineSupervisor` | `class` | `qc_gpu_worker/daemon.py:115-607` | 493 | **111** | `reachable` |
| `app.services.orchestration.engine._evaluate_deliverables` | `function` | `app/services/orchestration/engine.py:1541-1898` | 358 | **109** | `reachable` |
| `app.services.research.entailment.verify_claim_against_source` | `function` | `app/services/research/entailment.py:124-388` | 265 | **108** | `reachable` |
| `app.services.research.citations.CitationEngine` | `class` | `app/services/research/citations.py:108-431` | 324 | **104** | `reachable` |
| `app.services.orchestration.task_graph.validate_plan` | `function` | `app/services/orchestration/task_graph.py:299-479` | 181 | **100** | `reachable` |
| `docs.code-audit.intelligence-driven-2026-12-08-0442.raw.generate_audit_deliverables.generate_markdown_reports` | `function` | `docs/code-audit/intelligence-driven-2026-12-08-0442/raw/generate_audit_deliverables.py:339-1054` | 716 | **98** | `test_only` |
| `vps_agent.executor.execute_task` | `function` | `vps_agent/executor.py:773-1322` | 550 | **98** | `reachable` |
| `app.services.orchestration.working_memory.execute_checkpointed_work_boundary` | `function` | `app/services/orchestration/working_memory.py:1599-2173` | 575 | **97** | `reachable` |
| `app.services.worker.submit_task_result` | `function` | `app/services/worker.py:1783-2163` | 381 | **97** | `reachable` |
| `app.services.orchestration.code_proposals.CodeProposalReview` | `class` | `app/services/orchestration/code_proposals.py:71-274` | 204 | **93** | `reachable` |
| `app.services.orchestration.compositional_dag.compile_compositional_dag` | `function` | `app/services/orchestration/compositional_dag.py:533-857` | 325 | **92** | `reachable` |
| `app.routes.chat.chat_deliberate_api` | `async_function` | `app/routes/chat.py:523-916` | 394 | **91** | `reachable` |
| `app.services.research.feedback.ProjectEvidenceFeedback` | `class` | `app/services/research/feedback.py:35-246` | 212 | **91** | `reachable` |
| `app.services.research.extraction.DocumentExtractor` | `class` | `app/services/research/extraction.py:138-407` | 270 | **87** | `reachable` |
| `vps_agent.research_runtime.extraction.DocumentExtractor` | `class` | `vps_agent/research_runtime/extraction.py:138-407` | 270 | **87** | `reachable` |
| `app.services.orchestration.evaluator.evaluate_deliverable_acceptance` | `function` | `app/services/orchestration/evaluator.py:881-1121` | 241 | **86** | `reachable` |
| `vps_agent.agent.VPSWorkerAgent` | `class` | `vps_agent/agent.py:62-594` | 533 | **85** | `reachable` |
| `app.services.orchestration.tool_catalogue.ToolCatalogue.execute_tool` | `method` | `app/services/orchestration/tool_catalogue.py:1457-1759` | 303 | **82** | `reachable` |
| `app.services.research.planner.ResearchPlanner` | `class` | `app/services/research/planner.py:90-376` | 287 | **82** | `reachable` |
| `app.services.orchestration.financial_ledger.reconcile` | `function` | `app/services/orchestration/financial_ledger.py:70-211` | 142 | **78** | `reachable` |
| `app.services.orchestration.evaluator.evaluate_inference` | `function` | `app/services/orchestration/evaluator.py:126-298` | 173 | **76** | `reachable` |

## 4. Duplicate / Shadowed Sibling Definitions (`#2` Disambiguated IDs)

| Symbol ID | Qualified Name | Location |
|---|---|---|
| `symbol:vps_agent.agent:VPSWorkerAgent.session#2` | `vps_agent.agent.VPSWorkerAgent.session` | `vps_agent/agent.py:87-88` |
