"""Cold-Start Repository Root-Cause Diagnostic Stage & Isolated S2 Trial Options (Increment S2).

Implements READ_ME_FIRST.md & S2 §3–§4 requirements:
1. `S2TrialOptions`: Internal-only experimental configuration passed programmatically by the
   isolated S2 benchmark/smoke-test harness (never exposed via production HTTP routes).
2. `build_workspace_ast_symbol_index`: Deterministic AST symbol & call-slice localization across
   single-file and multi-file Python workspaces.
3. `execute_cold_start_diagnostic_stage`: Optional diagnostic stage between `t1` failure
   reproduction and `t2` patch generation:
   - Gives `D0` and `D1` 100% identical deterministic localization, model diagnostic opportunity,
     neutral JSON output schema (`qc.diagnostic_hypothesis.v1`), model, sampling, tool access, and
     token/call budgets as `C3` and `C2` respectively — differing ONLY in the absence of the
     `<advisory_method id="trace-defect">` card (and never substituting instructions that leak
     the card's intervention).
   - Never allows a model-generated diagnostic proposal to self-certify `diagnosis_supported`:
     every proposal is first persisted as `model_proposal` (`proposed`), and `diagnosis_supported`
     is established ONLY when independent deterministic corroboration verifies:
       (a) `abstain_needs_clarification` is False,
       (b) `cited_symbol` resolves to an actual AST symbol in a production workspace module,
       (c) `cited_symbol` (or its module) lies in the failing public test's static AST call slice
           or traceback frames, AND
       (d) `supporting_observation_ref` resolves cleanly via `skill_evidence.resolve_supporting_observation`
           to a fresh, same-project, positively provenanced `t1` reproduction observation/receipt.
   - Preserves original fallback behavior (`suspected_cause` -> unguided `t2` patch attempt) whenever
     diagnosis cannot be corroborated.
"""
from __future__ import annotations

import ast
import hashlib
import json
import re
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple

from app.database import get_db_connection
from app.services.orchestration import (
    context_manager as cm,
    intake as intake_mod,
    skill_evidence as se,
    skill_registry as sr,
    working_memory as wm,
)
from app.services.orchestration.common import jload
from app.services.orchestration.repair_policy import (
    compact_test_failure_excerpt,
    strip_private_chain_of_thought,
)


NEUTRAL_DIAGNOSTIC_INSTRUCTION = (
    "Analyze the reproduced public unit-test failure in the repository workspace. "
    "Return ONLY a single valid JSON object matching schema \"qc.diagnostic_hypothesis.v1\" with keys:\n"
    "{\n"
    "  \"schema\": \"qc.diagnostic_hypothesis.v1\",\n"
    "  \"cited_symbol\": \"<relative/module.py:qualified_symbol>\",\n"
    "  \"divergence_summary\": \"<concise statement of observed vs expected behavior>\",\n"
    "  \"competing_hypothesis\": \"<alternative explanation considered>\",\n"
    "  \"uncertainty\": \"low|medium|high\",\n"
    "  \"abstain_needs_clarification\": false,\n"
    "  \"clarification_reason\": \"\"\n"
    "}\n"
    "Do not output replacement module code in this diagnostic step."
)

DIAGNOSTIC_MAX_GENERATION_TOKENS: int = 384
DEFAULT_S2_DIAGNOSTIC_STAGE_TIMEOUT_SECONDS: float = 45.0
DEFAULT_S2_TRIAL_WALL_CLOCK_TIMEOUT_SECONDS: float = 180.0


class S2TrialDeadlineExceededError(TimeoutError):
    """Raised when an S2 trial or diagnostic stage exhausts its frozen monotonic time budget."""

    def __init__(
        self,
        *,
        stage: str,
        elapsed_seconds: float,
        budget_seconds: float,
        reason: str = "trial_wall_clock_deadline_exhausted",
    ) -> None:
        self.stage = str(stage)
        self.elapsed_seconds = float(elapsed_seconds)
        self.budget_seconds = float(budget_seconds)
        self.reason = str(reason)
        super().__init__(
            f"S2 monotonic budget exhausted at stage '{self.stage}' "
            f"(reason={self.reason}, elapsed={self.elapsed_seconds:.3f}s, budget={self.budget_seconds:.3f}s)."
        )


class S2TrialBudgetController:
    """S2-scoped monotonic trial & diagnostic stage deadline controller (`clock_fn` injectable for fake-clock tests)."""

    def __init__(
        self,
        *,
        trial_budget_seconds: float = DEFAULT_S2_TRIAL_WALL_CLOCK_TIMEOUT_SECONDS,
        diagnostic_budget_seconds: float = DEFAULT_S2_DIAGNOSTIC_STAGE_TIMEOUT_SECONDS,
        clock_fn: Callable[[], float] = time.monotonic,
    ) -> None:
        if float(trial_budget_seconds) <= 0.0:
            raise ValueError(f"trial_budget_seconds must be positive, got {trial_budget_seconds}")
        if float(diagnostic_budget_seconds) <= 0.0:
            raise ValueError(f"diagnostic_budget_seconds must be positive, got {diagnostic_budget_seconds}")
        self.clock_fn: Callable[[], float] = clock_fn
        self.trial_budget_seconds: float = float(trial_budget_seconds)
        self.diagnostic_budget_seconds: float = float(diagnostic_budget_seconds)
        self.started_monotonic: float = float(self.clock_fn())
        self.deadline_monotonic: float = self.started_monotonic + self.trial_budget_seconds
        self.deadline_exhausted: bool = False
        self.exhausted_stage: str = ""
        self.exhausted_reason: str = ""
        self.stage_allocations: List[Dict[str, Any]] = []

    def elapsed_seconds(self) -> float:
        return max(0.0, float(self.clock_fn()) - self.started_monotonic)

    def remaining_seconds(self) -> float:
        return self.deadline_monotonic - float(self.clock_fn())

    def is_exhausted(self) -> bool:
        return self.deadline_exhausted or (self.remaining_seconds() <= 0.0)

    def mark_exhausted(self, *, stage_name: str, reason: str = "trial_wall_clock_deadline_exhausted") -> None:
        self.deadline_exhausted = True
        if not self.exhausted_stage:
            self.exhausted_stage = str(stage_name)
        if not self.exhausted_reason:
            self.exhausted_reason = str(reason)

    def require_remaining_budget(
        self,
        stage_name: str,
        *,
        cap_seconds: Optional[float] = None,
    ) -> float:
        rem = self.remaining_seconds()
        if self.deadline_exhausted or rem <= 0.0:
            self.mark_exhausted(stage_name=stage_name, reason="trial_wall_clock_deadline_exhausted")
            self.stage_allocations.append({
                "stage": str(stage_name),
                "remaining_before_s": round(rem, 4),
                "allocated_s": 0.0,
                "exhausted": True,
            })
            raise S2TrialDeadlineExceededError(
                stage=stage_name,
                elapsed_seconds=self.elapsed_seconds(),
                budget_seconds=self.trial_budget_seconds,
                reason=self.exhausted_reason or "trial_wall_clock_deadline_exhausted",
            )
        alloc = min(float(cap_seconds), rem) if cap_seconds is not None else rem
        self.stage_allocations.append({
            "stage": str(stage_name),
            "remaining_before_s": round(rem, 4),
            "allocated_s": round(alloc, 4),
            "exhausted": False,
        })
        return alloc

    def allocate_diagnostic_timeout(self) -> float:
        """Diagnostic timeout is strictly `min(diagnostic_budget_seconds, remaining_trial_budget)`."""
        return self.require_remaining_budget(
            "cold_start_diagnosis",
            cap_seconds=self.diagnostic_budget_seconds,
        )


@dataclass
class S2TrialOptions:
    """Isolated experimental controls for S2 8-condition trials (not reachable from HTTP routes)."""

    condition_id: str = "C0"
    enable_cold_start_diagnostic_stage: bool = False
    enable_active_specialist_guidance: bool = False
    enable_ruff_check: bool = False
    force_model_diagnostic_call: bool = False
    model_context_window_tokens: int = cm.DEFAULT_QWEN25_CONTEXT_WINDOW_TOKENS
    safety_margin_tokens: int = cm.DEFAULT_CONTEXT_SAFETY_MARGIN_TOKENS
    max_prompt_chars: Optional[int] = None
    tokenizer: Optional[cm.QwenTokenizerAdapter] = None
    skill_registry: Optional[sr.SkillRegistry] = None
    budget_controller: Optional[S2TrialBudgetController] = None
    skill_application_events: List[Dict[str, Any]] = field(default_factory=list)
    diagnostic_stage_records: List[Dict[str, Any]] = field(default_factory=list)
    budget_accounting_records: List[Dict[str, Any]] = field(default_factory=list)
    ruff_verification_records: List[Dict[str, Any]] = field(default_factory=list)


def _extract_called_names(node: ast.AST) -> Set[str]:
    called: Set[str] = set()
    for sub in ast.walk(node):
        if isinstance(sub, ast.Call):
            fn = sub.func
            if isinstance(fn, ast.Name):
                called.add(fn.id)
            elif isinstance(fn, ast.Attribute):
                called.add(fn.attr)
    return called


def build_workspace_ast_symbol_index(
    files_map: Dict[str, Dict[str, Any]],
    *,
    production_files: Sequence[str],
    public_test_rel_path: str,
    failure_excerpt: str,
) -> Dict[str, Any]:
    """Deterministically index production AST symbols and compute the failing test call slice."""
    prod_set = set(production_files)
    symbols_by_canonical: Dict[str, Dict[str, Any]] = {}
    short_name_to_canonicals: Dict[str, List[str]] = {}
    callees_by_canonical: Dict[str, Set[str]] = {}

    for rel_path in sorted(prod_set):
        src = str((files_map.get(rel_path) or {}).get("sanitized_content") or "")
        if not src.strip():
            continue
        try:
            tree = ast.parse(src, filename=rel_path)
        except SyntaxError:
            continue

        mod_dotted = rel_path[:-3].replace("/", ".") if rel_path.endswith(".py") else rel_path

        def _visit_prod(parent: ast.AST, prefix: Tuple[str, ...]) -> None:
            for child in ast.iter_child_nodes(parent):
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    q_parts = (*prefix, child.name)
                    q_name = ".".join(q_parts)
                    canonical = f"{rel_path}:{q_name}"
                    kind = "class" if isinstance(child, ast.ClassDef) else "function"
                    start_ln = int(getattr(child, "lineno", 1) or 1)
                    end_ln = int(getattr(child, "end_lineno", start_ln) or start_ln)
                    direct_calls = _extract_called_names(child)
                    symbols_by_canonical[canonical] = {
                        "canonical": canonical,
                        "dotted": f"{mod_dotted}.{q_name}",
                        "file": rel_path,
                        "qualified_name": q_name,
                        "short_name": child.name,
                        "kind": kind,
                        "start_line": start_ln,
                        "end_line": end_ln,
                    }
                    for alias in (canonical, f"{mod_dotted}.{q_name}", f"{mod_dotted}:{q_name}", q_name, child.name):
                        short_name_to_canonicals.setdefault(alias, []).append(canonical)
                    callees_by_canonical[canonical] = direct_calls
                    _visit_prod(child, q_parts)

        _visit_prod(tree, ())

    # Parse public test AST to find failing test methods (or all test methods if excerpt names none)
    test_src = str((files_map.get(public_test_rel_path) or {}).get("sanitized_content") or "")
    failing_test_names: Set[str] = set(re.findall(r"\b(test_[A-Za-z0-9_]+)\b", failure_excerpt or ""))
    seed_called_names: Set[str] = set()
    all_test_called_names: Set[str] = set()

    if test_src.strip():
        try:
            t_tree = ast.parse(test_src, filename=public_test_rel_path)
            for node in ast.walk(t_tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
                    c_names = _extract_called_names(node)
                    all_test_called_names |= c_names
                    if not failing_test_names or node.name in failing_test_names:
                        seed_called_names |= c_names
        except SyntaxError:
            pass

    if not seed_called_names:
        seed_called_names = set(all_test_called_names)

    # Also extract any traceback line references inside production files
    traceback_canonicals: Set[str] = set()
    for m_tb in re.finditer(r'File "([^"]+)", line (\d+), in ([A-Za-z0-9_]+)', failure_excerpt or ""):
        tb_file_raw, tb_line_raw, tb_fn = m_tb.group(1).replace("\\", "/"), int(m_tb.group(2)), m_tb.group(3)
        for rel_p in prod_set:
            if tb_file_raw.endswith(rel_p):
                for can_id, meta in symbols_by_canonical.items():
                    if meta["file"] == rel_p and (meta["short_name"] == tb_fn or (meta["start_line"] <= tb_line_raw <= meta["end_line"])):
                        traceback_canonicals.add(can_id)

    # Transitive call-slice closure across workspace production symbols
    call_slice: Set[str] = set(traceback_canonicals)
    queue: List[str] = []
    for s_name in seed_called_names:
        for can_id in short_name_to_canonicals.get(s_name, ()):
            if can_id not in call_slice:
                call_slice.add(can_id)
                queue.append(can_id)

    while queue:
        cur_can = queue.pop(0)
        for callee_short in callees_by_canonical.get(cur_can, ()):
            for next_can in short_name_to_canonicals.get(callee_short, ()):
                if next_can not in call_slice:
                    call_slice.add(next_can)
                    queue.append(next_can)

    if not call_slice and len(symbols_by_canonical) == 1:
        call_slice = set(symbols_by_canonical.keys())

    return {
        "symbols_by_canonical": symbols_by_canonical,
        "alias_to_canonicals": short_name_to_canonicals,
        "failing_test_names": sorted(failing_test_names),
        "call_slice_canonicals": sorted(call_slice),
        "traceback_canonicals": sorted(traceback_canonicals),
    }


def resolve_cited_symbol_in_index(
    raw_symbol: str,
    ast_index: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    """Resolve a model- or tool-cited symbol string against the deterministic workspace AST index."""
    cleaned = str(raw_symbol or "").strip().strip("`'\"")
    if not cleaned:
        return None
    cleaned = re.sub(r"\(.*\)$", "", cleaned).strip()
    alias_map: Dict[str, List[str]] = ast_index.get("alias_to_canonicals") or {}
    sym_map: Dict[str, Dict[str, Any]] = ast_index.get("symbols_by_canonical") or {}
    call_slice = set(ast_index.get("call_slice_canonicals") or ())

    candidates = list(alias_map.get(cleaned) or ())
    if not candidates and ":" in cleaned:
        rhs = cleaned.split(":", 1)[1].strip()
        lhs = cleaned.split(":", 1)[0].strip().lstrip("./")
        for can_id, meta in sym_map.items():
            if meta["file"].endswith(lhs) and (meta["qualified_name"] == rhs or meta["short_name"] == rhs):
                candidates.append(can_id)
    if not candidates and "." in cleaned:
        tail = cleaned.rsplit(".", 1)[-1].strip()
        prefix = cleaned.rsplit(".", 1)[0].replace(".", "/")
        for can_id, meta in sym_map.items():
            if (meta["file"][:-3].endswith(prefix) or prefix in meta["dotted"]) and (
                meta["qualified_name"].endswith(tail) or meta["short_name"] == tail
            ):
                candidates.append(can_id)

    if not candidates:
        return None

    # Prefer candidate inside the failing test call slice when multiple modules define the same short name
    in_slice = [c for c in candidates if c in call_slice]
    chosen_id = sorted(set(in_slice))[0] if in_slice else sorted(set(candidates))[0]
    return sym_map.get(chosen_id)


def parse_diagnostic_hypothesis_response(raw_response: str) -> Tuple[Optional[Dict[str, Any]], str]:
    """Parse bounded model diagnostic output into a validated dict without granting any authority."""
    cleaned = strip_private_chain_of_thought(raw_response or "")
    if not cleaned:
        return None, "empty_diagnostic_response"

    fenced = re.findall(r"```(?:json)?\s*([\s\S]*?)```", cleaned, re.IGNORECASE)
    candidates = [*fenced, cleaned]
    for cand in candidates:
        s = cand.strip()
        start = s.find("{")
        end = s.rfind("}")
        if 0 <= start < end:
            snippet = s[start : end + 1]
            try:
                obj = json.loads(snippet)
                if isinstance(obj, dict):
                    return obj, ""
            except ValueError:
                continue
    return None, "invalid_diagnostic_json"


def _load_project_epistemic_items(project_id: str) -> List[Dict[str, Any]]:
    conn = get_db_connection()
    try:
        rows = conn.execute(
            """SELECT id, project_id, task_key, epistemic_category, statement, verification_status,
                      source_refs_json, artifact_refs_json, depends_on_item_ids_json,
                      qualifiers_json, revision_number, superseded_by_id, stale_reason, created_at
                 FROM project_epistemic_items
                WHERE project_id = ?
                ORDER BY created_at ASC, id ASC""",
            (project_id,),
        ).fetchall()
        return [
            {
                "id": r["id"],
                "project_id": r["project_id"],
                "task_key": r["task_key"],
                "epistemic_category": r["epistemic_category"],
                "statement": r["statement"],
                "verification_status": r["verification_status"],
                "source_refs": jload(r["source_refs_json"], []),
                "artifact_refs": jload(r["artifact_refs_json"], []),
                "depends_on_item_ids": jload(r["depends_on_item_ids_json"], []),
                "qualifiers": jload(r["qualifiers_json"], {}),
                "revision_number": r["revision_number"],
                "superseded_by_id": r["superseded_by_id"],
                "stale_reason": r["stale_reason"],
                "created_at": r["created_at"],
            }
            for r in rows
        ]
    finally:
        conn.close()


def execute_cold_start_diagnostic_stage(
    *,
    project_id: str,
    run_id: Optional[str],
    t2_task_key: str,
    ledger: intake_mod.DurableRequirementLedger,
    domain: str,
    domain_inputs: Dict[str, Any],
    files_map: Dict[str, Dict[str, Any]],
    target_files: Sequence[str],
    public_test_rel_path: str,
    public_test_source: str,
    public_failure_excerpt: str,
    use_live_worker: bool,
    preferred_model: str,
    worker_poll_step: Optional[Callable[[str, str], None]],
    worker_inference_fn: Callable[..., Dict[str, Any]],
    native_leases: List[str],
    repair_events: Sequence[Dict[str, Any]],
    trial_options: S2TrialOptions,
) -> Dict[str, Any]:
    """Execute the controlled S2 cold-start root-cause diagnostic stage between `t1` and `t2`.

    Guarantees identical diagnostic opportunities, schema, model, sampling, and budgets across
    `D0`/`D1` (no `<advisory_method>`) and `C3`/`C2`/`C4` (`trace-defect@0.1.0` via exact
    post-assembly context budgeting).
    """
    if trial_options.budget_controller is not None:
        trial_options.budget_controller.require_remaining_budget(
            "cold_start_diagnosis_entry",
            cap_seconds=trial_options.budget_controller.diagnostic_budget_seconds,
        )
    all_contracts = wm.list_task_contracts(project_id)
    epistemic_items = _load_project_epistemic_items(project_id)

    # Locate upstream verified t1 contract or deterministic reproduction observation
    t1_contract = next(
        (
            tc for tc in all_contracts
            if str(tc.get("verifier_id") or "") == "verifier:repo_inspection_and_reproduction_v1"
            and str(tc.get("status") or "") == "verified"
        ),
        None,
    )
    candidate_obs_ref = ""
    if t1_contract is not None:
        art_ids = [str(a) for a in (t1_contract.get("output_artifact_ids") or []) if a]
        t1_key = str(t1_contract.get("task_key") or "")
        candidate_obs_ref = f"contract:{t1_key}:artifact:{art_ids[-1]}" if art_ids else f"contract:{t1_key}"
    else:
        for item in reversed(epistemic_items):
            quals = item.get("qualifiers") if isinstance(item.get("qualifiers"), dict) else {}
            if (
                str(item.get("epistemic_category") or "") == "source_observation"
                and str(quals.get("producing_actor") or "") == "deterministic_tool"
                and isinstance(quals.get("file_hashes"), dict)
            ):
                candidate_obs_ref = f"epistemic:{item['id']}"
                break

    t2_contract = next((tc for tc in all_contracts if str(tc.get("task_key") or "") == t2_task_key), None) or {
        "task_key": t2_task_key,
        "verifier_id": "verifier:protected_repo_bugfix_v1",
        "project_id": project_id,
    }
    eval_scope = se._build_eval_scope(
        active_project_id=project_id,
        target_contract=t2_contract,
        all_contracts=all_contracts,
        domain_inputs=domain_inputs,
        req_rev=ledger.revision_number,
        explicit_evidence_records=None,
    )
    resolved_obs = se.resolve_supporting_observation(
        candidate_obs_ref,
        eval_scope,
        relevant_input_kind="workspace_config",
        epistemic_items=epistemic_items,
        all_contracts=all_contracts,
    )

    ast_index = build_workspace_ast_symbol_index(
        files_map,
        production_files=target_files,
        public_test_rel_path=public_test_rel_path,
        failure_excerpt=public_failure_excerpt,
    )
    func_slice = [
        c for c in ast_index["call_slice_canonicals"]
        if ast_index["symbols_by_canonical"].get(c, {}).get("kind") == "function"
    ]
    ws_in_rev = (domain_inputs.get("input_revisions") or {}).get("workspace_config")
    ws_in_dig = (domain_inputs.get("input_digests") or {}).get("workspace_config")

    # Evaluate optional `trace-defect@0.1.0` skill card ONLY when `enable_active_specialist_guidance` is True (C2, C3, C4).
    # In D0 and D1 (`enable_active_specialist_guidance=False`), `optional_skill` is strictly None.
    optional_trace_card: Optional[Dict[str, Any]] = None
    skill_eval_record: Optional[Dict[str, Any]] = None
    diag_synth_contract = {
        "task_key": t1_contract["task_key"] if t1_contract else t2_task_key,
        "verifier_id": "verifier:repo_inspection_and_reproduction_v1",
        "project_id": project_id,
        "validated_arguments": {"skill_stage": "diagnose"},
    }
    if trial_options.enable_active_specialist_guidance:
        cand_res = sr.evaluate_s2_trial_skill_candidate(
            contract=diag_synth_contract,
            ledger=ledger,
            domain=domain,
            domain_inputs=domain_inputs,
            all_contracts=all_contracts,
            epistemic_items=epistemic_items,
            repair_events=repair_events,
            preferred_model=preferred_model,
            registry=trial_options.skill_registry,
            active_project_id=project_id,
        )
        skill_eval_record = cand_res
        if cand_res["eligible"] and isinstance(cand_res["card"], dict):
            optional_trace_card = cand_res["card"]

    # Deterministic zero-LLM diagnosis fast path ONLY when:
    # - caller did not request model diagnostic call AND active specialist guidance is NOT being tested on model diagnosis,
    # - Wait: TO MAINTAIN 100% IDENTICAL DIAGNOSTIC OPPORTUNITIES BETWEEN D0/D1 AND C3/C2 (READ_ME_FIRST.md §3),
    #   the deterministic vs model-assisted decision MUST depend ONLY on workspace/evidence structure — NEVER on
    #   whether `enable_active_specialist_guidance` is True or False!
    can_diagnose_deterministically = (
        not trial_options.force_model_diagnostic_call
        and not use_live_worker
        and len(func_slice) == 1
        and resolved_obs.get("resolved") is True
    )

    if can_diagnose_deterministically:
        only_sym = ast_index["symbols_by_canonical"][func_slice[0]]
        supp_item = wm.record_epistemic_item(
            project_id,
            epistemic_category="supported_claim",
            statement=(
                f"Deterministic AST call-slice localization corroborated single production fault site "
                f"'{only_sym['canonical']}' from {resolved_obs['source_ref']}."
            ),
            verification_status="supported",
            run_id=run_id,
            task_key=t2_task_key,
            source_refs=[resolved_obs["source_ref"]],
            qualifiers={
                "producing_actor": "deterministic_verifier",
                "evidence_state": "diagnosis_supported",
                "diagnosis_origin": "deterministic_ast_single_function_slice",
                "cited_symbol": only_sym["canonical"],
                "supporting_observation_ref": resolved_obs["source_ref"],
                "requirement_revision": int(ledger.revision_number),
                "input_revision": ws_in_rev,
                "input_digest": ws_in_dig,
            },
        )
        rec = {
            "schema": "qc.cold_start_diagnosis_result.v1",
            "condition_id": trial_options.condition_id,
            "mode": "deterministic_only",
            "inference_invoked": False,
            "resulting_state": "diagnosis_supported",
            "cited_symbol": only_sym["canonical"],
            "supporting_observation_ref": resolved_obs["source_ref"],
            "epistemic_item_id": supp_item["id"],
            "skill_injected": False,
            "prompt_sha256": None,
        }
        trial_options.diagnostic_stage_records.append(rec)
        return rec

    if not use_live_worker:
        rec = {
            "schema": "qc.cold_start_diagnosis_result.v1",
            "condition_id": trial_options.condition_id,
            "mode": "skipped_no_live_worker_and_multi_symbol_slice",
            "inference_invoked": False,
            "resulting_state": "failure_reproduced" if resolved_obs.get("resolved") else "absent",
            "cited_symbol": None,
            "supporting_observation_ref": resolved_obs.get("source_ref", ""),
            "skill_injected": False,
            "prompt_sha256": None,
        }
        trial_options.diagnostic_stage_records.append(rec)
        return rec

    # Assemble identical inputs across D0, D1, C2, C3, C4
    diag_inputs: Dict[str, Any] = {}
    for rel_f in target_files:
        diag_inputs[f"module:{rel_f}"] = str((files_map.get(rel_f) or {}).get("sanitized_content") or "")
    compact_fail = compact_test_failure_excerpt(public_failure_excerpt, max_chars=500)
    diag_inputs["public_tests_and_reproduced_failure"] = f"{public_test_source}\n\nFAILURE:\n{compact_fail}"
    diag_inputs["ast_symbol_candidates"] = {
        "call_slice_symbols": func_slice or list(ast_index["symbols_by_canonical"].keys()),
        "failing_tests": ast_index["failing_test_names"],
    }
    constraint_texts = [c.text for c in ledger.get_items_by_category(intake_mod.RequirementKind.CONSTRAINT)]

    budget_res = cm.assemble_budgeted_inference_prompt(
        instruction=NEUTRAL_DIAGNOSTIC_INSTRUCTION,
        inputs=diag_inputs,
        user_constraints=constraint_texts,
        optional_skill=optional_trace_card,
        reserved_generation_tokens=DIAGNOSTIC_MAX_GENERATION_TOKENS,
        model_context_window_tokens=trial_options.model_context_window_tokens,
        safety_margin_tokens=trial_options.safety_margin_tokens,
        max_prompt_chars=trial_options.max_prompt_chars,
        tokenizer=trial_options.tokenizer,
    )
    trial_options.budget_accounting_records.append({
        "stage": "diagnose",
        "task_key": t2_task_key,
        **{k: v for k, v in budget_res.items() if k != "prompt"},
    })

    if trial_options.enable_active_specialist_guidance:
        ev_card = (
            optional_trace_card
            or ((skill_eval_record or {}).get("evaluation", {}).get("selected_skill") or {})
            or ((skill_eval_record or {}).get("candidate_card_meta") or {})
        )
        if not ev_card.get("sha256"):
            reg_fb = trial_options.skill_registry or sr.SkillRegistry.load_default()
            ent_fb = next(
                (e for e in reg_fb.entries if e.get("id") == "trace-defect" and e.get("version") == "0.1.0"),
                None,
            )
            if ent_fb is not None:
                ev_card = {"id": "trace-defect", "version": "0.1.0", "sha256": str(ent_fb.get("sha256") or "")}
        trial_options.skill_application_events.append({
            "stage": "diagnose",
            "task_key": t2_task_key,
            "skill_id": str(ev_card.get("id") or "trace-defect"),
            "skill_version": str(ev_card.get("version") or "0.1.0"),
            "skill_sha256": str(ev_card.get("sha256") or ""),
            "eligible": bool(optional_trace_card is not None),
            "injected": bool(budget_res.get("skill_injected")),
            "omitted": bool(not budget_res.get("skill_injected")),
            "omission_reason": (
                str(budget_res.get("omission_reason") or "")
                if optional_trace_card is not None
                else str((skill_eval_record or {}).get("omission_reason") or "not_eligible")
            ),
            "skill_incremental_tokens": int(budget_res.get("skill_incremental_tokens") or 0),
            "final_rendered_tokens": budget_res.get("final_rendered_tokens"),
            "prompt_sha256": budget_res.get("prompt_sha256"),
            "baseline_prompt_sha256": budget_res.get("baseline_prompt_sha256"),
        })

    if not budget_res.get("mandatory_fits") or not budget_res.get("prompt"):
        rec = {
            "schema": "qc.cold_start_diagnosis_result.v1",
            "condition_id": trial_options.condition_id,
            "mode": "mandatory_budget_exceeded",
            "inference_invoked": False,
            "resulting_state": "suspected_cause",
            "cited_symbol": None,
            "supporting_observation_ref": candidate_obs_ref,
            "skill_injected": False,
            "prompt_sha256": None,
            "budget_status": budget_res.get("status"),
        }
        trial_options.diagnostic_stage_records.append(rec)
        return rec

    diag_prompt = str(budget_res["prompt"])
    if trial_options.budget_controller is not None:
        diag_timeout_s: float = trial_options.budget_controller.allocate_diagnostic_timeout()
    else:
        diag_timeout_s = 180.0
    inf_diag = worker_inference_fn(
        project_id=project_id,
        run_id=run_id,
        orch_task_id=None,
        purpose="analysis",
        prompt=diag_prompt,
        role="complex_reasoning",
        preferred_model=preferred_model,
        max_tokens=DIAGNOSTIC_MAX_GENERATION_TOKENS,
        timeout_seconds=diag_timeout_s,
        worker_poll_step=worker_poll_step,
    )
    lease_id = inf_diag.get("lease_id")
    if lease_id:
        native_leases.append(lease_id)

    if inf_diag.get("status") != "completed":
        is_diag_timeout = inf_diag.get("status") == "timed_out"
        rec = {
            "schema": "qc.cold_start_diagnosis_result.v1",
            "condition_id": trial_options.condition_id,
            "mode": "diagnostic_stage_timed_out" if is_diag_timeout else "worker_inference_incomplete",
            "inference_invoked": True,
            "allocated_timeout_seconds": round(float(diag_timeout_s), 4),
            "worker_status": inf_diag.get("status"),
            "lease_id": lease_id,
            "model": inf_diag.get("model"),
            "resulting_state": "suspected_cause",
            "cited_symbol": None,
            "supporting_observation_ref": candidate_obs_ref,
            "skill_injected": bool(budget_res.get("skill_injected")),
            "prompt_sha256": budget_res.get("prompt_sha256"),
            "baseline_prompt_sha256": budget_res.get("baseline_prompt_sha256"),
        }
        trial_options.diagnostic_stage_records.append(rec)
        if trial_options.budget_controller is not None and (
            is_diag_timeout or trial_options.budget_controller.remaining_seconds() <= 0.0
        ):
            reason_code = (
                "diagnostic_stage_timeout"
                if is_diag_timeout
                else "trial_wall_clock_deadline_exhausted"
            )
            trial_options.budget_controller.mark_exhausted(
                stage_name="cold_start_diagnosis",
                reason=reason_code,
            )
            raise S2TrialDeadlineExceededError(
                stage="cold_start_diagnosis",
                elapsed_seconds=trial_options.budget_controller.elapsed_seconds(),
                budget_seconds=trial_options.budget_controller.trial_budget_seconds,
                reason=reason_code,
            )
        return rec

    raw_resp = str(inf_diag.get("response") or "")
    parsed_hyp, parse_err = parse_diagnostic_hypothesis_response(raw_resp)
    raw_cited = str((parsed_hyp or {}).get("cited_symbol") or "").strip()

    # 1. Always persist the untrusted model diagnostic assertion first as `model_proposal` (`proposed`).
    prop_item = wm.record_epistemic_item(
        project_id,
        epistemic_category="model_proposal",
        statement=(
            f"Worker diagnostic hypothesis proposed symbol='{raw_cited or 'unspecified'}' "
            f"(parse_err='{parse_err or 'none'}', lease={lease_id})."
        ),
        verification_status="proposed",
        run_id=run_id,
        task_key=t2_task_key,
        qualifiers={
            "producing_actor": "authenticated_worker_model",
            "evidence_state": "suspected_cause",
            "cited_symbol": raw_cited,
            "supporting_observation_ref": candidate_obs_ref,
            "lease_id": lease_id,
            "model": inf_diag.get("model") or preferred_model,
            "requirement_revision": int(ledger.revision_number),
            "input_revision": ws_in_rev,
            "response_sha256": hashlib.sha256(raw_resp.encode("utf-8")).hexdigest(),
        },
    )

    # 2. Independent deterministic corroboration (NEVER allows model proposal to self-certify!).
    corroboration_checks: List[Dict[str, Any]] = []
    json_ok = parsed_hyp is not None and not parse_err
    corroboration_checks.append({"name": "valid_diagnostic_json", "passed": json_ok})

    not_abstained = bool(
        parsed_hyp is not None
        and not bool(parsed_hyp.get("abstain_needs_clarification"))
        and str(parsed_hyp.get("uncertainty") or "low").strip().lower() != "abstain"
    )
    corroboration_checks.append({"name": "non_abstained_hypothesis", "passed": not_abstained})

    resolved_sym = resolve_cited_symbol_in_index(raw_cited, ast_index) if json_ok else None
    sym_exists = resolved_sym is not None
    corroboration_checks.append({
        "name": "cited_symbol_exists_in_production_ast",
        "passed": sym_exists,
        "detail": resolved_sym["canonical"] if resolved_sym else raw_cited,
    })

    call_slice_set = set(ast_index["call_slice_canonicals"])
    slice_files = {ast_index["symbols_by_canonical"][c]["file"] for c in call_slice_set if c in ast_index["symbols_by_canonical"]}
    in_call_slice = bool(
        resolved_sym is not None
        and (
            not call_slice_set
            or resolved_sym["canonical"] in call_slice_set
            or resolved_sym["file"] in slice_files
        )
    )
    corroboration_checks.append({
        "name": "cited_symbol_reachable_from_failing_test_slice",
        "passed": in_call_slice,
    })

    obs_valid = bool(resolved_obs.get("resolved") is True)
    corroboration_checks.append({
        "name": "supporting_reproduction_observation_verified",
        "passed": obs_valid,
        "detail": resolved_obs.get("source_ref") or resolved_obs.get("reason", ""),
    })

    corroborated = all(c["passed"] for c in corroboration_checks)
    supp_item_id: Optional[str] = None
    resulting_state = "suspected_cause"
    canonical_sym = resolved_sym["canonical"] if resolved_sym else raw_cited

    if corroborated and resolved_sym is not None:
        resulting_state = "diagnosis_supported"
        supp_item = wm.record_epistemic_item(
            project_id,
            epistemic_category="supported_claim",
            statement=(
                f"Independently corroborated root-cause diagnosis on '{resolved_sym['canonical']}' "
                f"against AST failing-test call slice and reproduction observation {resolved_obs['source_ref']}."
            ),
            verification_status="supported",
            run_id=run_id,
            task_key=t2_task_key,
            source_refs=[str(resolved_obs["source_ref"])],
            depends_on_item_ids=[str(prop_item["id"])],
            qualifiers={
                "producing_actor": "deterministic_verifier",
                "evidence_state": "diagnosis_supported",
                "cited_symbol": resolved_sym["canonical"],
                "supporting_observation_ref": str(resolved_obs["source_ref"]),
                "corroborated_from_proposal_id": str(prop_item["id"]),
                "corroboration_checks": corroboration_checks,
                "divergence_summary": str((parsed_hyp or {}).get("divergence_summary") or "")[:300],
                "competing_hypothesis": str((parsed_hyp or {}).get("competing_hypothesis") or "")[:240],
                "requirement_revision": int(ledger.revision_number),
                "input_revision": ws_in_rev,
                "input_digest": ws_in_dig,
            },
        )
        supp_item_id = str(supp_item["id"])

    rec = {
        "schema": "qc.cold_start_diagnosis_result.v1",
        "condition_id": trial_options.condition_id,
        "mode": "model_assisted_with_deterministic_corroboration",
        "inference_invoked": True,
        "allocated_timeout_seconds": round(float(diag_timeout_s), 4),
        "lease_id": lease_id,
        "model": inf_diag.get("model"),
        "proposal_epistemic_item_id": str(prop_item["id"]),
        "supported_epistemic_item_id": supp_item_id,
        "resulting_state": resulting_state,
        "cited_symbol": canonical_sym,
        "divergence_summary": str((parsed_hyp or {}).get("divergence_summary") or "")[:300] if parsed_hyp else "",
        "supporting_observation_ref": str(resolved_obs.get("source_ref") or candidate_obs_ref),
        "corroboration_checks": corroboration_checks,
        "skill_injected": bool(budget_res.get("skill_injected")),
        "injected_skill": budget_res.get("injected_skill"),
        "prompt_sha256": budget_res.get("prompt_sha256"),
        "baseline_prompt_sha256": budget_res.get("baseline_prompt_sha256"),
        "final_rendered_tokens": budget_res.get("final_rendered_tokens"),
    }
    trial_options.diagnostic_stage_records.append(rec)
    if trial_options.budget_controller is not None and trial_options.budget_controller.remaining_seconds() <= 0.0:
        trial_options.budget_controller.mark_exhausted(
            stage_name="post_cold_start_diagnosis",
            reason="trial_wall_clock_deadline_exhausted",
        )
        raise S2TrialDeadlineExceededError(
            stage="post_cold_start_diagnosis",
            elapsed_seconds=trial_options.budget_controller.elapsed_seconds(),
            budget_seconds=trial_options.budget_controller.trial_budget_seconds,
            reason="trial_wall_clock_deadline_exhausted",
        )
    return rec
