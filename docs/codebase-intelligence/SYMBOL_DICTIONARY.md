# SYMBOL DICTIONARY

> Indexed Commit `baf7c0f3d06a` (`feature/collective-skills-s1`) · Generated `2026-12-16T01:41:37.828560+00:00` · Authoritative data: `docs/codebase-intelligence/data/*.jsonl` & `index.sqlite`

Full machine-readable catalog (`6,116` records): `docs/codebase-intelligence/data/symbols.jsonl`.
Query any symbol via `.\.venv\Scripts\python.exe -m tools.codebase_intelligence.query_index symbol <name>`.

## 1. Symbol Counts by Kind

| Symbol Kind | Count |
|---|---:|
| `function` | 3,437 |
| `method` | 791 |
| `constant` | 718 |
| `module` | 452 |
| `class` | 304 |
| `async_function` | 211 |
| `fixture` | 116 |
| `js_function` | 53 |
| `variable` | 22 |
| `async_method` | 12 |

## 2. Reachability Distribution

| Reachability Classification | Symbol Count | Meaning |
|---|---:|---|
| `test_only` | 2,584 | Conservative static graph reachability from production vs test roots |
| `reachable` | 2,533 | Conservative static graph reachability from production vs test roots |
| `indirectly_reachable` | 982 | Conservative static graph reachability from production vs test roots |
| `potentially_orphaned` | 17 | Conservative static graph reachability from production vs test roots |

## 3. Top 30 Production Cyclomatic Complexity Hotspots

| Qualified Symbol | Kind | Location | Lines | Cyclomatic Complexity | Reachability |
|---|---|---|---:|---:|---|
| `app.services.orchestration.skill_effectiveness.S2ResumableBenchmarkLedger` | `class` | `app/services/orchestration/skill_effectiveness.py:1462-2255` | 794 | **237** | `reachable` |
| `app.services.orchestration.execution_handlers.repository_workflow.handle_repository_step` | `function` | `app/services/orchestration/execution_handlers/repository_workflow.py:64-969` | 906 | **226** | `reachable` |
| `app.services.research.synthesis.ResearchSynthesizer` | `class` | `app/services/research/synthesis.py:49-1265` | 1217 | **198** | `reachable` |
| `app.services.orchestration.s2_benchmark_fixtures.execute_isolated_s2_trial` | `function` | `app/services/orchestration/s2_benchmark_fixtures.py:2984-3819` | 836 | **196** | `reachable` |
| `app.services.orchestration.intake.RequirementLedger` | `class` | `app/services/orchestration/intake.py:123-625` | 503 | **180** | `reachable` |
| `app.services.artifacts.service.ArtifactService` | `class` | `app/services/artifacts/service.py:89-1441` | 1353 | **177** | `reachable` |
| `app.services.orchestration.work_mode._run_single_dag_block` | `function` | `app/services/orchestration/work_mode.py:1393-2091` | 699 | **169** | `reachable` |
| `app.services.context_packet.build_project_context_packet` | `function` | `app/services/context_packet.py:45-583` | 539 | **164** | `reachable` |
| `app.services.orchestration.tool_catalogue.ToolCatalogue` | `class` | `app/services/orchestration/tool_catalogue.py:1441-2152` | 712 | **154** | `reachable` |
| `app.services.orchestration.evaluator.evaluate_report` | `function` | `app/services/orchestration/evaluator.py:301-644` | 344 | **127** | `reachable` |
| `app.services.orchestration.tool_catalogue.ToolCatalogue.execute_tool` | `method` | `app/services/orchestration/tool_catalogue.py:1717-2152` | 436 | **115** | `reachable` |
| `app.services.research.claim_contracts.ClaimDocumentReview` | `class` | `app/services/research/claim_contracts.py:38-214` | 177 | **112** | `reachable` |
| `qc_gpu_worker.daemon.LlamaCppEngineSupervisor` | `class` | `qc_gpu_worker/daemon.py:115-607` | 493 | **111** | `reachable` |
| `app.services.orchestration.diagnostic_stage.execute_cold_start_diagnostic_stage` | `function` | `app/services/orchestration/diagnostic_stage.py:411-875` | 465 | **109** | `reachable` |
| `app.services.orchestration.engine._evaluate_deliverables` | `function` | `app/services/orchestration/engine.py:1560-1917` | 358 | **109** | `reachable` |
| `app.services.research.entailment.verify_claim_against_source` | `function` | `app/services/research/entailment.py:130-394` | 265 | **108** | `reachable` |
| `app.services.orchestration.execution_handlers.supplier_workflow.handle_supplier_step` | `function` | `app/services/orchestration/execution_handlers/supplier_workflow.py:29-569` | 541 | **107** | `reachable` |
| `app.services.orchestration.tool_catalogue.apply_and_verify_repository_patch` | `function` | `app/services/orchestration/tool_catalogue.py:934-1434` | 501 | **107** | `reachable` |
| `app.services.research.citations.CitationEngine` | `class` | `app/services/research/citations.py:108-431` | 324 | **104** | `reachable` |
| `app.routes.chat.chat_deliberate_api` | `async_function` | `app/routes/chat.py:523-924` | 402 | **101** | `reachable` |
| `app.services.orchestration.task_graph.validate_plan` | `function` | `app/services/orchestration/task_graph.py:299-479` | 181 | **100** | `reachable` |
| `docs.code-audit.intelligence-driven-2026-12-08-0442.raw.generate_audit_deliverables.generate_markdown_reports` | `function` | `docs/code-audit/intelligence-driven-2026-12-08-0442/raw/generate_audit_deliverables.py:339-1054` | 716 | **98** | `test_only` |
| `vps_agent.executor.execute_task` | `function` | `vps_agent/executor.py:773-1322` | 550 | **98** | `reachable` |
| `app.services.worker.submit_task_result` | `function` | `app/services/worker.py:1783-2176` | 394 | **98** | `reachable` |
| `app.services.orchestration.skill_evidence.inspect_project_defect_lifecycle` | `function` | `app/services/orchestration/skill_evidence.py:439-565` | 127 | **98** | `reachable` |
| `app.services.orchestration.working_memory.execute_checkpointed_work_boundary` | `function` | `app/services/orchestration/working_memory.py:1636-2218` | 583 | **97** | `reachable` |
| `app.services.orchestration.skill_effectiveness.S2ResumableBenchmarkLedger._validate_trial_against_header_and_catalogs` | `method` | `app/services/orchestration/skill_effectiveness.py:1990-2183` | 194 | **96** | `reachable` |
| `app.services.orchestration.compositional_dag.compile_compositional_dag` | `function` | `app/services/orchestration/compositional_dag.py:533-857` | 325 | **93** | `reachable` |
| `app.services.orchestration.code_proposals.CodeProposalReview` | `class` | `app/services/orchestration/code_proposals.py:71-274` | 204 | **93** | `reachable` |
| `app.services.orchestration.s2_benchmark_fixtures.make_ollama_isolated_worker_fn` | `function` | `app/services/orchestration/s2_benchmark_fixtures.py:1897-2400` | 504 | **91** | `reachable` |

## 4. Duplicate / Shadowed Sibling Definitions (`#2` Disambiguated IDs)

| Symbol ID | Qualified Name | Location |
|---|---|---|
| `symbol:vps_agent.agent:VPSWorkerAgent.session#2` | `vps_agent.agent.VPSWorkerAgent.session` | `vps_agent/agent.py:101-102` |
