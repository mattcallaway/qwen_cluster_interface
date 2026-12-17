# SYMBOL DICTIONARY

> Indexed Commit `b24d77d7c582` (`feature/collective-skills-s1`) · Generated `2026-12-16T01:41:37.828560+00:00` · Authoritative data: `docs/codebase-intelligence/data/*.jsonl` & `index.sqlite`

Full machine-readable catalog (`6,020` records): `docs/codebase-intelligence/data/symbols.jsonl`.
Query any symbol via `.\.venv\Scripts\python.exe -m tools.codebase_intelligence.query_index symbol <name>`.

## 1. Symbol Counts by Kind

| Symbol Kind | Count |
|---|---:|
| `function` | 3,387 |
| `method` | 770 |
| `constant` | 703 |
| `module` | 449 |
| `class` | 297 |
| `async_function` | 211 |
| `fixture` | 116 |
| `js_function` | 53 |
| `variable` | 22 |
| `async_method` | 12 |

## 2. Reachability Distribution

| Reachability Classification | Symbol Count | Meaning |
|---|---:|---|
| `test_only` | 2,541 | Conservative static graph reachability from production vs test roots |
| `reachable` | 2,492 | Conservative static graph reachability from production vs test roots |
| `indirectly_reachable` | 970 | Conservative static graph reachability from production vs test roots |
| `potentially_orphaned` | 17 | Conservative static graph reachability from production vs test roots |

## 3. Top 30 Production Cyclomatic Complexity Hotspots

| Qualified Symbol | Kind | Location | Lines | Cyclomatic Complexity | Reachability |
|---|---|---|---:|---:|---|
| `app.services.orchestration.skill_effectiveness.S2ResumableBenchmarkLedger` | `class` | `app/services/orchestration/skill_effectiveness.py:1359-2128` | 770 | **222** | `reachable` |
| `app.services.research.synthesis.ResearchSynthesizer` | `class` | `app/services/research/synthesis.py:49-1265` | 1217 | **198** | `reachable` |
| `app.services.orchestration.execution_handlers.repository_workflow.handle_repository_step` | `function` | `app/services/orchestration/execution_handlers/repository_workflow.py:64-873` | 810 | **187** | `reachable` |
| `app.services.orchestration.intake.RequirementLedger` | `class` | `app/services/orchestration/intake.py:123-625` | 503 | **180** | `reachable` |
| `app.services.artifacts.service.ArtifactService` | `class` | `app/services/artifacts/service.py:89-1441` | 1353 | **177** | `reachable` |
| `app.services.orchestration.work_mode._run_single_dag_block` | `function` | `app/services/orchestration/work_mode.py:1393-2091` | 699 | **169** | `reachable` |
| `app.services.context_packet.build_project_context_packet` | `function` | `app/services/context_packet.py:45-583` | 539 | **164** | `reachable` |
| `app.services.orchestration.tool_catalogue.ToolCatalogue` | `class` | `app/services/orchestration/tool_catalogue.py:1431-2142` | 712 | **154** | `reachable` |
| `app.services.orchestration.evaluator.evaluate_report` | `function` | `app/services/orchestration/evaluator.py:301-644` | 344 | **127** | `reachable` |
| `app.services.orchestration.s2_benchmark_fixtures.execute_isolated_s2_trial` | `function` | `app/services/orchestration/s2_benchmark_fixtures.py:2241-2658` | 418 | **116** | `reachable` |
| `app.services.orchestration.tool_catalogue.ToolCatalogue.execute_tool` | `method` | `app/services/orchestration/tool_catalogue.py:1707-2142` | 436 | **115** | `reachable` |
| `app.services.research.claim_contracts.ClaimDocumentReview` | `class` | `app/services/research/claim_contracts.py:38-214` | 177 | **112** | `reachable` |
| `qc_gpu_worker.daemon.LlamaCppEngineSupervisor` | `class` | `qc_gpu_worker/daemon.py:115-607` | 493 | **111** | `reachable` |
| `app.services.orchestration.engine._evaluate_deliverables` | `function` | `app/services/orchestration/engine.py:1560-1917` | 358 | **109** | `reachable` |
| `app.services.research.entailment.verify_claim_against_source` | `function` | `app/services/research/entailment.py:130-394` | 265 | **108** | `reachable` |
| `app.services.orchestration.execution_handlers.supplier_workflow.handle_supplier_step` | `function` | `app/services/orchestration/execution_handlers/supplier_workflow.py:29-569` | 541 | **107** | `reachable` |
| `app.services.orchestration.tool_catalogue.apply_and_verify_repository_patch` | `function` | `app/services/orchestration/tool_catalogue.py:933-1424` | 492 | **107** | `reachable` |
| `app.services.research.citations.CitationEngine` | `class` | `app/services/research/citations.py:108-431` | 324 | **104** | `reachable` |
| `app.services.orchestration.diagnostic_stage.execute_cold_start_diagnostic_stage` | `function` | `app/services/orchestration/diagnostic_stage.py:308-731` | 424 | **102** | `reachable` |
| `app.routes.chat.chat_deliberate_api` | `async_function` | `app/routes/chat.py:523-924` | 402 | **101** | `reachable` |
| `app.services.orchestration.task_graph.validate_plan` | `function` | `app/services/orchestration/task_graph.py:299-479` | 181 | **100** | `reachable` |
| `docs.code-audit.intelligence-driven-2026-12-08-0442.raw.generate_audit_deliverables.generate_markdown_reports` | `function` | `docs/code-audit/intelligence-driven-2026-12-08-0442/raw/generate_audit_deliverables.py:339-1054` | 716 | **98** | `test_only` |
| `vps_agent.executor.execute_task` | `function` | `vps_agent/executor.py:773-1322` | 550 | **98** | `reachable` |
| `app.services.worker.submit_task_result` | `function` | `app/services/worker.py:1783-2176` | 394 | **98** | `reachable` |
| `app.services.orchestration.skill_evidence.inspect_project_defect_lifecycle` | `function` | `app/services/orchestration/skill_evidence.py:439-565` | 127 | **98** | `reachable` |
| `app.services.orchestration.working_memory.execute_checkpointed_work_boundary` | `function` | `app/services/orchestration/working_memory.py:1636-2218` | 583 | **97** | `reachable` |
| `app.services.orchestration.compositional_dag.compile_compositional_dag` | `function` | `app/services/orchestration/compositional_dag.py:533-857` | 325 | **93** | `reachable` |
| `app.services.orchestration.code_proposals.CodeProposalReview` | `class` | `app/services/orchestration/code_proposals.py:71-274` | 204 | **93** | `reachable` |
| `app.services.research.feedback.ProjectEvidenceFeedback` | `class` | `app/services/research/feedback.py:35-246` | 212 | **91** | `reachable` |
| `app.services.orchestration.task_selection.validate_and_apply_mid_project_replan` | `function` | `app/services/orchestration/task_selection.py:323-613` | 291 | **90** | `reachable` |

## 4. Duplicate / Shadowed Sibling Definitions (`#2` Disambiguated IDs)

| Symbol ID | Qualified Name | Location |
|---|---|---|
| `symbol:vps_agent.agent:VPSWorkerAgent.session#2` | `vps_agent.agent.VPSWorkerAgent.session` | `vps_agent/agent.py:101-102` |
