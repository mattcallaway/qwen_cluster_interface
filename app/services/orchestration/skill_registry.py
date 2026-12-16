"""Bounded Read-Only Skills & Capability Registry with S1 Shadow Routing (`DELIB-SKILLS-S1`).

Implements Increment S1 of the External Skills and Verification Plan:
- Preserves all six first-party `v0.1.0` `SKILL.md` cards as immutable, hash-verified baseline fixtures.
- Organizes methods around a reusable 13-capability dictionary (`capabilities.json`) while retaining
  deterministic verifier-and-stage routing (zero raw user-prompt keyword matching and zero unrestricted
  semantic routing during S1).
- Enforces strict evidence prerequisite qualification via `skill_evidence.qualify_skill_prerequisites`
  (never inferring `diagnosis_supported` from `failure_reproduced`).
- Supports ONLY `skills_mode in ("off", "shadow")` (default `"off"`). Active prompt injection is
  structurally disabled in S1.
- Keeps skill metadata and registry versions completely isolated from `procedure_learning.compute_completion_identity`
  so manifest updates, version bumps, or revocations never mutate completion identities or regenerate learning.
"""
from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from app.services.orchestration.domain_resolution import VERIFIER_TO_DOMAIN
from app.services.orchestration.intake import inspect_untrusted_source_for_directive_injection
from app.services.orchestration.skill_evidence import qualify_skill_prerequisites

SKILLS_ROOT = Path(__file__).resolve().parent / "skills"
DEFAULT_MANIFEST_PATH = SKILLS_ROOT / "manifest.json"
DEFAULT_CAPABILITIES_PATH = SKILLS_ROOT / "capabilities.json"

ALLOWED_S1_SKILL_MODES: Tuple[str, ...] = ("off", "shadow")
MAX_SMALL_MODEL_CARD_BODY_CHARS: int = 1200
ADVISORY_WRAPPER_OVERHEAD_CHARS: int = 120
SKILL_ID_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def normalize_s1_skills_mode(skills_mode: Optional[str] = None) -> str:
    """Validate and normalize S1 skill execution mode (`'off'` default or `'shadow'`)."""
    raw = skills_mode if skills_mode is not None else os.environ.get("QC_SKILLS_MODE", "off")
    mode = str(raw or "off").strip().lower()
    if mode not in ALLOWED_S1_SKILL_MODES:
        raise ValueError(
            f"Unsupported skills_mode '{raw}': Increment S1 supports only {ALLOWED_S1_SKILL_MODES} "
            "(active prompt injection is disabled)."
        )
    return mode


def parse_env_revoked_skills(env_value: Optional[str] = None) -> Set[str]:
    """Parse comma-separated `QC_REVOKED_SKILLS` entries (`<id>` or `<id>@<version>`)."""
    raw = env_value if env_value is not None else os.environ.get("QC_REVOKED_SKILLS", "")
    return {tok.strip() for tok in str(raw or "").split(",") if tok.strip()}


def _parse_semver_tuple(version_str: str) -> Tuple[int, ...]:
    parts: List[int] = []
    for piece in str(version_str or "0.0.0").strip().split("."):
        digits = re.match(r"^(\d+)", piece)
        parts.append(int(digits.group(1)) if digits else 0)
    return tuple(parts)


def parse_skill_markdown(raw_bytes: bytes, *, expected_id: Optional[str] = None) -> Dict[str, Any]:
    """Parse and validate an `agentskills`-compatible `SKILL.md` byte payload."""
    if b"\r\n" in raw_bytes:
        raise ValueError("SKILL.md must use LF line endings so exact byte SHA-256 hashes remain portable.")
    text = raw_bytes.decode("utf-8")
    if not text.startswith("---\n"):
        raise ValueError("SKILL.md must begin with YAML frontmatter delimiter '---\\n'.")
    parts = text.split("---\n", 2)
    if len(parts) < 3:
        raise ValueError("SKILL.md is missing closing YAML frontmatter delimiter '---\\n'.")
    fm_raw = parts[1].strip()
    body = parts[2].strip()

    frontmatter: Dict[str, str] = {}
    for line in fm_raw.splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        if ":" not in s:
            raise ValueError(f"Malformed frontmatter line in SKILL.md: {line!r}")
        k, v = s.split(":", 1)
        frontmatter[k.strip()] = v.strip().strip('"').strip("'")

    name = frontmatter.get("name", "")
    desc = frontmatter.get("description", "")
    if not name or len(name) > 64 or not SKILL_ID_PATTERN.match(name):
        raise ValueError(f"Invalid Agent Skills frontmatter name: {name!r}")
    if expected_id is not None and name != expected_id:
        raise ValueError(f"SKILL.md frontmatter name {name!r} does not match manifest id {expected_id!r}")
    if not desc or len(desc) > 1024:
        raise ValueError("SKILL.md frontmatter description must be 1..1024 characters.")
    if "allowed-tools" in frontmatter:
        raise ValueError("S1 skill cards cannot declare 'allowed-tools' or execution authority.")
    if not body:
        raise ValueError("SKILL.md instruction body cannot be empty.")

    inj = inspect_untrusted_source_for_directive_injection(body, source_id=f"skill:{name}")
    if inj.get("contains_injection_attempt"):
        raise ValueError(f"SKILL.md body for {name!r} triggered directive-injection guard: {inj.get('flagged_directives')}")

    return {
        "frontmatter": frontmatter,
        "name": name,
        "description": desc,
        "body": body,
        "body_chars": len(body),
        "total_bytes": len(raw_bytes),
        "sha256": hashlib.sha256(raw_bytes).hexdigest(),
    }


def _model_is_compatible(preferred_model: str, patterns: Sequence[str]) -> bool:
    if not patterns:
        return True
    target = str(preferred_model or "").strip().lower()
    if not target:
        return True
    return any(fnmatch.fnmatchcase(target, str(pat).strip().lower()) for pat in patterns)


@dataclass(frozen=True)
class SkillRegistry:
    """Immutable in-memory snapshot of the bounded first-party skill & capability registry."""

    skills_root: Path
    manifest_version: str
    manifest_sha256: str
    max_card_body_chars: int
    capabilities: Dict[str, Dict[str, Any]]
    entries: Tuple[Dict[str, Any], ...]
    revoked_entries: Tuple[str, ...]

    @classmethod
    def load_default(
        cls,
        *,
        extra_revocations: Optional[Iterable[str]] = None,
    ) -> "SkillRegistry":
        return cls.from_files(
            manifest_path=DEFAULT_MANIFEST_PATH,
            capabilities_path=DEFAULT_CAPABILITIES_PATH,
            skills_root=SKILLS_ROOT,
            extra_revocations=extra_revocations,
        )

    @classmethod
    def from_files(
        cls,
        *,
        manifest_path: Path = DEFAULT_MANIFEST_PATH,
        capabilities_path: Path = DEFAULT_CAPABILITIES_PATH,
        skills_root: Optional[Path] = None,
        extra_revocations: Optional[Iterable[str]] = None,
    ) -> "SkillRegistry":
        root = (skills_root or manifest_path.parent).resolve()
        raw_manifest = manifest_path.read_bytes()
        manifest_obj = json.loads(raw_manifest.decode("utf-8"))
        cap_obj = json.loads(capabilities_path.read_text(encoding="utf-8"))
        return cls.from_dicts(
            manifest_obj=manifest_obj,
            capabilities_obj=cap_obj,
            skills_root=root,
            manifest_sha256=hashlib.sha256(raw_manifest).hexdigest(),
            extra_revocations=extra_revocations,
        )

    @classmethod
    def from_dicts(
        cls,
        *,
        manifest_obj: Any,
        capabilities_obj: Optional[Dict[str, Any]] = None,
        skills_root: Path = SKILLS_ROOT,
        manifest_sha256: Optional[str] = None,
        extra_revocations: Optional[Iterable[str]] = None,
    ) -> "SkillRegistry":
        root = skills_root.resolve()
        if capabilities_obj is None:
            capabilities_obj = json.loads(DEFAULT_CAPABILITIES_PATH.read_text(encoding="utf-8"))
        caps_map = dict(capabilities_obj.get("capabilities") or {})

        if isinstance(manifest_obj, list):
            raw_entries = manifest_obj
            manifest_ver = "0.1.0-prototype"
            base_revoked: Set[str] = set()
            max_chars = MAX_SMALL_MODEL_CARD_BODY_CHARS
        elif isinstance(manifest_obj, dict):
            raw_entries = list(manifest_obj.get("skills") or [])
            manifest_ver = str(manifest_obj.get("manifest_version") or "1.0.0")
            base_revoked = {str(x).strip() for x in (manifest_obj.get("revoked_entries") or []) if str(x).strip()}
            max_chars = min(
                MAX_SMALL_MODEL_CARD_BODY_CHARS,
                int(manifest_obj.get("max_card_body_chars") or MAX_SMALL_MODEL_CARD_BODY_CHARS),
            )
        else:
            raise ValueError("Skills manifest must be a JSON object or list.")

        combined_revoked = base_revoked | parse_env_revoked_skills() | {
            str(x).strip() for x in (extra_revocations or ()) if str(x).strip()
        }

        if not manifest_sha256:
            canonical = json.dumps(manifest_obj, sort_keys=True, separators=(",", ":")).encode("utf-8")
            manifest_sha256 = hashlib.sha256(canonical).hexdigest()

        normalized_entries: List[Dict[str, Any]] = []
        seen_id_ver: Set[Tuple[str, str]] = set()
        for item in raw_entries:
            if not isinstance(item, dict):
                raise ValueError("Every manifest skill entry must be a JSON object.")
            sid = str(item.get("id") or "").strip()
            ver = str(item.get("version") or "0.1.0").strip()
            if not sid or not SKILL_ID_PATTERN.match(sid):
                raise ValueError(f"Invalid skill id in manifest: {sid!r}")
            if (sid, ver) in seen_id_ver:
                raise ValueError(f"Duplicate (id, version) in skills manifest: ({sid!r}, {ver!r})")
            seen_id_ver.add((sid, ver))

            auth = item.get("authority", [])
            if auth != []:
                raise ValueError(f"Skill '{sid}@{ver}' attempted to claim non-empty execution authority: {auth!r}")

            declared_caps = [str(c).strip() for c in (item.get("capabilities") or []) if str(c).strip()]
            unknown_caps = [c for c in declared_caps if c not in caps_map]
            if unknown_caps:
                raise ValueError(f"Skill '{sid}@{ver}' references unregistered capabilities: {unknown_caps}")

            entry_copy = dict(item)
            entry_copy["id"] = sid
            entry_copy["version"] = ver
            entry_copy["authority"] = []
            entry_copy["capabilities"] = declared_caps
            normalized_entries.append(entry_copy)

        return cls(
            skills_root=root,
            manifest_version=manifest_ver,
            manifest_sha256=manifest_sha256,
            max_card_body_chars=max_chars,
            capabilities=caps_map,
            entries=tuple(normalized_entries),
            revoked_entries=tuple(sorted(combined_revoked)),
        )

    def with_revocations(self, revoked_ids: Iterable[str]) -> "SkillRegistry":
        merged = set(self.revoked_entries) | {str(x).strip() for x in revoked_ids if str(x).strip()}
        return SkillRegistry(
            skills_root=self.skills_root,
            manifest_version=self.manifest_version,
            manifest_sha256=self.manifest_sha256,
            max_card_body_chars=self.max_card_body_chars,
            capabilities=self.capabilities,
            entries=self.entries,
            revoked_entries=tuple(sorted(merged)),
        )

    def is_entry_revoked(self, entry: Dict[str, Any]) -> bool:
        sid = str(entry.get("id") or "")
        ver = str(entry.get("version") or "")
        rev_set = set(self.revoked_entries)
        return (
            bool(entry.get("revoked"))
            or str(entry.get("status") or "").lower() == "revoked"
            or sid in rev_set
            or f"{sid}@{ver}" in rev_set
        )

    def load_verified_card(self, entry: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
        """Verify path confinement, exact byte SHA-256, Agent Skills frontmatter, and character ceiling."""
        sid = str(entry.get("id") or "")
        rel_path = str(entry.get("relative_path") or f"cards/{sid}/SKILL.md")
        cards_dir = (self.skills_root / "cards").resolve()
        candidate_path = (self.skills_root / rel_path).resolve()
        try:
            candidate_path.relative_to(cards_dir)
        except ValueError:
            return None, "invalid_path"
        if not candidate_path.is_file():
            return None, "missing_card_file"
        raw = candidate_path.read_bytes()
        actual_sha = hashlib.sha256(raw).hexdigest()
        if actual_sha != str(entry.get("sha256") or ""):
            return None, "digest_mismatch"
        try:
            parsed = parse_skill_markdown(raw, expected_id=sid)
        except ValueError as exc:
            return None, f"invalid_card_format:{exc}"

        entry_max = min(
            self.max_card_body_chars,
            int((entry.get("context_budget") or {}).get("max_body_chars") or self.max_card_body_chars),
        )
        if parsed["body_chars"] > entry_max:
            return None, "card_exceeds_small_model_ceiling"
        return parsed, None

    def validate_all_cards(self) -> Dict[str, Any]:
        """Validate every skill card in the registry (used by CIS & unit validation)."""
        errors: List[str] = []
        verified_count = 0
        for entry in self.entries:
            sid = f"{entry['id']}@{entry['version']}"
            if entry.get("authority") != []:
                errors.append(f"{sid}: non-empty authority")
                continue
            parsed, err = self.load_verified_card(entry)
            if err or parsed is None:
                errors.append(f"{sid}: {err}")
            else:
                verified_count += 1
        return {
            "valid": len(errors) == 0,
            "manifest_version": self.manifest_version,
            "manifest_sha256": self.manifest_sha256,
            "capability_count": len(self.capabilities),
            "skill_entry_count": len(self.entries),
            "verified_card_count": verified_count,
            "errors": errors,
        }


def select_prototype_card(
    task: Dict[str, Any],
    registry: Optional[Any] = None,
    *,
    skills_root: Path = SKILLS_ROOT,
) -> Tuple[Optional[Dict[str, Any]], str]:
    """Prototype-compatible deterministic selector preserving 100% parity with S0 `pilot.py` (28 checks)."""
    if registry is None:
        manifest_data = json.loads(DEFAULT_MANIFEST_PATH.read_text(encoding="utf-8"))
        entries = manifest_data["skills"] if isinstance(manifest_data, dict) else manifest_data
    elif isinstance(registry, SkillRegistry):
        entries = list(registry.entries)
    elif isinstance(registry, dict):
        entries = list(registry.get("skills") or [])
    else:
        entries = list(registry)

    matches = [
        s for s in entries
        if s.get("contract") == task.get("contract") and s.get("stage") == task.get("stage")
    ]
    if len(matches) != 1:
        return None, "abstain"
    s = matches[0]
    revoked_set = set(task.get("revoked") or ()) | parse_env_revoked_skills()
    if isinstance(registry, SkillRegistry):
        revoked_set |= set(registry.revoked_entries)
    if s.get("status") != "pilot" or s["id"] in revoked_set or f"{s['id']}@{s.get('version', '0.1.0')}" in revoked_set:
        return None, "disabled"
    if not set(s.get("requires") or ()).issubset(set(task.get("evidence") or ())):
        return None, "missing_evidence"

    root = (registry.skills_root if isinstance(registry, SkillRegistry) else skills_root).resolve()
    rel = str(s.get("relative_path") or f"cards/{s['id']}/SKILL.md")
    file_path = (root / rel).resolve()
    try:
        file_path.relative_to((root / "cards").resolve())
    except ValueError:
        return None, "invalid_path"
    if not file_path.is_file():
        return None, "invalid_path"
    raw = file_path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != s.get("sha256"):
        return None, "digest_mismatch"
    parts = raw.decode("utf-8").split("---\n", 2)
    body = parts[2].strip() if len(parts) == 3 else raw.decode("utf-8").strip()
    rem = int(task.get("remaining_chars", MAX_SMALL_MODEL_CARD_BODY_CHARS))
    if len(body) > min(MAX_SMALL_MODEL_CARD_BODY_CHARS, rem):
        return None, "budget"
    return {
        "id": s["id"],
        "guidance": body,
        "expected_check": s.get("check", ""),
        "authority": [],
    }, "selected"


def resolve_step_skill_target(
    contract: Dict[str, Any],
    *,
    domain: str,
    domain_inputs: Dict[str, Any],
    capability_registry: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Deterministically derive `(resolved_domain, resolved_stage, applicable_capabilities)` from contract metadata.

    IMPORTANT:
    - Never inspects raw user prompt text (eliminating accidental keyword collisions).
    - Never relies on `task_key` naming conventions (so renamed task keys behave identically).
    """
    verifier_id = str(contract.get("verifier_id") or "").strip()
    val_args = contract.get("validated_arguments") if isinstance(contract.get("validated_arguments"), dict) else {}
    explicit_stage = str(
        val_args.get("skill_stage")
        or val_args.get("verification_stage")
        or contract.get("skill_stage")
        or ""
    ).strip()
    explicit_caps = [str(c).strip() for c in (val_args.get("requested_capabilities") or []) if str(c).strip()]

    contract_domain = VERIFIER_TO_DOMAIN.get(verifier_id) or str(domain or "unknown")
    ambiguous_stage_candidates: List[str] = []

    if explicit_stage:
        stage = explicit_stage
    elif verifier_id == "verifier:repo_inspection_and_reproduction_v1":
        stage = "diagnose"
    elif verifier_id == "verifier:protected_repo_bugfix_v1":
        stage = "patch"
    elif verifier_id == "verifier:web_app_verification_v1":
        raw_wb = domain_inputs.get("web_app_bundle") or domain_inputs.get("web_bundle")
        web_bundle = raw_wb if isinstance(raw_wb, dict) else {}
        has_rendered = bool(
            (isinstance(domain_inputs.get("rendered_view"), dict) and domain_inputs["rendered_view"].get("viewport"))
            or (isinstance(web_bundle.get("rendered_view"), dict) and web_bundle["rendered_view"].get("viewport"))
        )
        has_interaction = bool(web_bundle.get("interaction_cases") or web_bundle.get("required_elements"))
        if has_rendered and has_interaction:
            stage = "ambiguous_web_stage"
            ambiguous_stage_candidates = ["design_review", "test_plan"]
        elif has_rendered:
            stage = "design_review"
        elif has_interaction:
            stage = "test_plan"
        else:
            stage = "unspecified_web_stage"
    elif verifier_id == "verifier:grounded_recommendation_memo_v1":
        stage = "compare"
    elif verifier_id == "verifier:option_constraint_comparison_v1":
        stage = "deterministic_tool_compare"
    elif verifier_id == "verifier:research_synthesis_v1":
        stage = "review"
    else:
        stage = "unmapped_stage"

    inferred_caps: List[str] = list(explicit_caps)
    if capabilities := (capability_registry or {}):
        target_stages = set(ambiguous_stage_candidates) if ambiguous_stage_candidates else {stage}
        for cap_id, cap_meta in sorted(capabilities.items()):
            doms = set(cap_meta.get("cross_domain_applicability") or [])
            stgs = set(cap_meta.get("typical_stages") or [])
            if contract_domain in doms and (target_stages & stgs) and cap_id not in inferred_caps:
                inferred_caps.append(cap_id)

    return {
        "verifier_id": verifier_id,
        "resolved_domain": contract_domain,
        "resolved_stage": stage,
        "ambiguous_stage_candidates": ambiguous_stage_candidates,
        "applicable_capabilities": inferred_caps,
        "explicit_capabilities": explicit_caps,
    }


def evaluate_shadow_skill_selection(
    *,
    contract: Dict[str, Any],
    ledger: Any,
    domain: str,
    domain_inputs: Dict[str, Any],
    all_contracts: Sequence[Dict[str, Any]] = (),
    epistemic_items: Sequence[Dict[str, Any]] = (),
    repair_events: Sequence[Dict[str, Any]] = (),
    preferred_model: str = "qwen2.5:3b",
    remaining_context_chars: int = 3200,
    skills_mode: Optional[str] = None,
    registry: Optional[SkillRegistry] = None,
    explicit_evidence_records: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Perform read-only S1 shadow skill evaluation with full selection, rejection, and evidence telemetry.

    Guarantees:
    - Never returns prompt text for injection (`prompt_injected` is always `False`).
    - Never alters model, tool, contract order, budget accounting, or learning identity.
    """
    mode = normalize_s1_skills_mode(skills_mode)
    tkey = str(contract.get("task_key") or "")
    vid = str(contract.get("verifier_id") or "")
    if mode == "off":
        return {
            "schema": "qc.skill_shadow_evaluation.v1",
            "mode": "off",
            "task_key": tkey,
            "verifier_id": vid,
            "decision": "off",
            "prompt_injected": False,
            "selected_skill": None,
        }

    reg = registry or SkillRegistry.load_default()
    target = resolve_step_skill_target(
        contract,
        domain=domain,
        domain_inputs=domain_inputs,
        capability_registry=reg.capabilities,
    )
    resolved_domain = target["resolved_domain"]
    resolved_stage = target["resolved_stage"]
    ambiguous_stages = target["ambiguous_stage_candidates"]
    explicit_caps = set(target["explicit_capabilities"])

    # Group entries by skill_id to handle version updates cleanly while preserving v0.1.0 fixtures
    rejected_alternatives: List[Dict[str, Any]] = []
    stage_verifier_candidates: List[Dict[str, Any]] = []

    by_skill_id: Dict[str, List[Dict[str, Any]]] = {}
    for entry in reg.entries:
        by_skill_id.setdefault(entry["id"], []).append(entry)

    active_version_winners: List[Dict[str, Any]] = []
    for sid, versions in sorted(by_skill_id.items()):
        sorted_vers = sorted(versions, key=lambda e: _parse_semver_tuple(e["version"]), reverse=True)
        non_revoked_pilot = [
            e for e in sorted_vers
            if not reg.is_entry_revoked(e) and str(e.get("status") or "").lower() == "pilot"
        ]
        if non_revoked_pilot:
            winner = non_revoked_pilot[0]
            active_version_winners.append(winner)
            for older in sorted_vers:
                if older is not winner:
                    reason = "revoked" if reg.is_entry_revoked(older) else (
                        "disabled_status" if str(older.get("status") or "").lower() != "pilot" else "superseded_by_newer_version"
                    )
                    rejected_alternatives.append({
                        "id": older["id"],
                        "version": older["version"],
                        "reason_code": reason,
                        "detail": f"Version {older['version']} not active ({reason}; active={winner['version']}).",
                    })
        else:
            top = sorted_vers[0]
            reason = "revoked" if reg.is_entry_revoked(top) else "disabled_status"
            rejected_alternatives.append({
                "id": top["id"],
                "version": top["version"],
                "reason_code": reason,
                "detail": f"Skill '{sid}@{top['version']}' is {reason}.",
            })

    # Filter by deterministic verifier, domain, stage, and optional explicit capability filter
    candidate_stages = set(ambiguous_stages) if ambiguous_stages else {resolved_stage}
    for entry in active_version_winners:
        sid = entry["id"]
        ver = entry["version"]
        app_verifiers = set(entry.get("applicable_verifier_ids") or [])
        comp_domains = set(entry.get("compatible_domains") or ([entry["contract"]] if entry.get("contract") else []))
        comp_stages = set(entry.get("compatible_stages") or ([entry["stage"]] if entry.get("stage") else []))
        entry_caps = set(entry.get("capabilities") or [])

        if app_verifiers and vid not in app_verifiers:
            rejected_alternatives.append({
                "id": sid,
                "version": ver,
                "reason_code": "verifier_mismatch",
                "detail": f"Verifier '{vid}' not in applicable_verifier_ids {sorted(app_verifiers)}.",
            })
            continue
        if comp_domains and resolved_domain not in comp_domains:
            rejected_alternatives.append({
                "id": sid,
                "version": ver,
                "reason_code": "domain_mismatch",
                "detail": f"Domain '{resolved_domain}' not in compatible_domains {sorted(comp_domains)}.",
            })
            continue
        if comp_stages and not (candidate_stages & comp_stages):
            rejected_alternatives.append({
                "id": sid,
                "version": ver,
                "reason_code": "stage_mismatch",
                "detail": f"Stage '{resolved_stage}' not in compatible_stages {sorted(comp_stages)}.",
            })
            continue
        if explicit_caps and not (explicit_caps & entry_caps):
            rejected_alternatives.append({
                "id": sid,
                "version": ver,
                "reason_code": "capability_mismatch",
                "detail": f"Requested capabilities {sorted(explicit_caps)} do not intersect {sorted(entry_caps)}.",
            })
            continue
        stage_verifier_candidates.append(entry)

    registry_snap = {
        "manifest_version": reg.manifest_version,
        "manifest_sha256": reg.manifest_sha256,
        "active_revocations": list(reg.revoked_entries),
    }

    if not stage_verifier_candidates:
        # Check if a revoked/disabled entry WOULD have matched this verifier+stage so decision code is precise
        had_disabled_match = any(
            (vid in set(e.get("applicable_verifier_ids") or []))
            and bool(candidate_stages & set(e.get("compatible_stages") or ([e.get("stage")] if e.get("stage") else [])))
            and (reg.is_entry_revoked(e) or str(e.get("status") or "").lower() != "pilot")
            for e in reg.entries
        )
        decision_code = "abstain_disabled_or_revoked" if had_disabled_match else "abstain_no_matching_skill"
        return {
            "schema": "qc.skill_shadow_evaluation.v1",
            "mode": "shadow",
            "task_key": tkey,
            "verifier_id": vid,
            "resolved_domain": resolved_domain,
            "resolved_stage": resolved_stage,
            "applicable_capabilities": target["applicable_capabilities"],
            "decision": decision_code,
            "prompt_injected": False,
            "selected_skill": None,
            "selection_rationale": (
                f"Matching skill for ({vid}, {resolved_stage}) is revoked or disabled."
                if had_disabled_match
                else f"No registered skill matches verifier='{vid}', domain='{resolved_domain}', stage='{resolved_stage}'."
            ),
            "rejected_alternatives": rejected_alternatives,
            "evidence_qualifications": {},
            "missing_evidence": [],
            "context_cost": {
                "estimated_body_chars": 0,
                "estimated_wrapper_chars": 0,
                "estimated_total_chars": 0,
                "estimated_tokens": 0,
                "remaining_context_chars": int(remaining_context_chars),
                "max_card_body_chars": reg.max_card_body_chars,
                "within_budget": True,
            },
            "ambiguity": {"ambiguous": False, "competing_skill_ids": [], "reason": ""},
            "registry_snapshot": registry_snap,
        }

    # Ambiguity check: >= 2 distinct skill IDs matching the step target -> deterministic abstention
    if len(stage_verifier_candidates) > 1:
        comp_ids = sorted(f"{e['id']}@{e['version']}" for e in stage_verifier_candidates)
        for e in stage_verifier_candidates:
            rejected_alternatives.append({
                "id": e["id"],
                "version": e["version"],
                "reason_code": "ambiguous_competing_match",
                "detail": f"Multiple distinct skills matched step target: {comp_ids}.",
            })
        return {
            "schema": "qc.skill_shadow_evaluation.v1",
            "mode": "shadow",
            "task_key": tkey,
            "verifier_id": vid,
            "resolved_domain": resolved_domain,
            "resolved_stage": resolved_stage,
            "applicable_capabilities": target["applicable_capabilities"],
            "decision": "abstain_ambiguous_candidates",
            "prompt_injected": False,
            "selected_skill": None,
            "selection_rationale": f"Abstained due to {len(comp_ids)} competing applicable skills: {comp_ids}.",
            "rejected_alternatives": rejected_alternatives,
            "evidence_qualifications": {},
            "missing_evidence": [],
            "context_cost": {
                "estimated_body_chars": 0,
                "estimated_wrapper_chars": 0,
                "estimated_total_chars": 0,
                "estimated_tokens": 0,
                "remaining_context_chars": int(remaining_context_chars),
                "max_card_body_chars": reg.max_card_body_chars,
                "within_budget": True,
            },
            "ambiguity": {
                "ambiguous": True,
                "competing_skill_ids": comp_ids,
                "reason": "multiple_distinct_skills_matched_verifier_and_stage",
            },
            "registry_snapshot": registry_snap,
        }

    candidate = stage_verifier_candidates[0]
    cid = candidate["id"]
    cver = candidate["version"]

    # 1. Model compatibility check
    if not _model_is_compatible(preferred_model, candidate.get("compatible_models") or ()):
        rejected_alternatives.append({
            "id": cid,
            "version": cver,
            "reason_code": "model_incompatible",
            "detail": f"Preferred model '{preferred_model}' is incompatible with {candidate.get('compatible_models')}.",
        })
        return {
            "schema": "qc.skill_shadow_evaluation.v1",
            "mode": "shadow",
            "task_key": tkey,
            "verifier_id": vid,
            "resolved_domain": resolved_domain,
            "resolved_stage": resolved_stage,
            "applicable_capabilities": target["applicable_capabilities"],
            "decision": "abstain_model_incompatible",
            "prompt_injected": False,
            "selected_skill": None,
            "selection_rationale": f"Skill '{cid}@{cver}' is not compatible with model '{preferred_model}'.",
            "rejected_alternatives": rejected_alternatives,
            "evidence_qualifications": {},
            "missing_evidence": [],
            "context_cost": {
                "estimated_body_chars": 0,
                "estimated_wrapper_chars": 0,
                "estimated_total_chars": 0,
                "estimated_tokens": 0,
                "remaining_context_chars": int(remaining_context_chars),
                "max_card_body_chars": reg.max_card_body_chars,
                "within_budget": True,
            },
            "ambiguity": {"ambiguous": False, "competing_skill_ids": [], "reason": ""},
            "registry_snapshot": registry_snap,
        }

    # 2. Card file integrity & hash verification
    parsed_card, card_err = reg.load_verified_card(candidate)
    if card_err or parsed_card is None:
        rejected_alternatives.append({
            "id": cid,
            "version": cver,
            "reason_code": card_err or "card_integrity_failed",
            "detail": f"Card integrity check failed for '{cid}@{cver}': {card_err}.",
        })
        return {
            "schema": "qc.skill_shadow_evaluation.v1",
            "mode": "shadow",
            "task_key": tkey,
            "verifier_id": vid,
            "resolved_domain": resolved_domain,
            "resolved_stage": resolved_stage,
            "applicable_capabilities": target["applicable_capabilities"],
            "decision": "abstain_integrity_error",
            "prompt_injected": False,
            "selected_skill": None,
            "selection_rationale": f"Integrity check failed on '{cid}@{cver}': {card_err}.",
            "rejected_alternatives": rejected_alternatives,
            "evidence_qualifications": {},
            "missing_evidence": [],
            "context_cost": {
                "estimated_body_chars": 0,
                "estimated_wrapper_chars": 0,
                "estimated_total_chars": 0,
                "estimated_tokens": 0,
                "remaining_context_chars": int(remaining_context_chars),
                "max_card_body_chars": reg.max_card_body_chars,
                "within_budget": False,
            },
            "ambiguity": {"ambiguous": False, "competing_skill_ids": [], "reason": ""},
            "registry_snapshot": registry_snap,
        }

    # 3. Strict evidence qualification
    quals = qualify_skill_prerequisites(
        candidate,
        ledger=ledger,
        all_contracts=all_contracts,
        domain_inputs=domain_inputs,
        epistemic_items=epistemic_items,
        repair_events=repair_events,
        explicit_evidence_records=explicit_evidence_records,
    )
    quals_dict = {k: v.to_dict() for k, v in quals.items()}
    missing_ev = sorted(k for k, v in quals.items() if not v.satisfied)

    body_chars = int(parsed_card["body_chars"])
    min_headroom = int((candidate.get("context_budget") or {}).get("min_headroom_chars") or ADVISORY_WRAPPER_OVERHEAD_CHARS)
    total_est_chars = body_chars + min_headroom
    est_tokens = max(1, round(body_chars / 4.0))
    within_budget = (
        body_chars <= reg.max_card_body_chars
        and total_est_chars <= int(remaining_context_chars)
    )
    cost_obj = {
        "estimated_body_chars": body_chars,
        "estimated_wrapper_chars": min_headroom,
        "estimated_total_chars": total_est_chars,
        "estimated_tokens": est_tokens,
        "remaining_context_chars": int(remaining_context_chars),
        "max_card_body_chars": reg.max_card_body_chars,
        "within_budget": within_budget,
    }

    if missing_ev:
        rejected_alternatives.append({
            "id": cid,
            "version": cver,
            "reason_code": "missing_or_unqualified_evidence",
            "detail": f"Unsatisfied prerequisites for '{cid}@{cver}': {missing_ev}.",
        })
        return {
            "schema": "qc.skill_shadow_evaluation.v1",
            "mode": "shadow",
            "task_key": tkey,
            "verifier_id": vid,
            "resolved_domain": resolved_domain,
            "resolved_stage": resolved_stage,
            "applicable_capabilities": list(candidate.get("capabilities") or target["applicable_capabilities"]),
            "decision": "abstain_missing_evidence",
            "prompt_injected": False,
            "selected_skill": None,
            "selection_rationale": f"Abstained on '{cid}@{cver}' due to missing/unqualified evidence: {missing_ev}.",
            "rejected_alternatives": rejected_alternatives,
            "evidence_qualifications": quals_dict,
            "missing_evidence": missing_ev,
            "context_cost": cost_obj,
            "ambiguity": {"ambiguous": False, "competing_skill_ids": [], "reason": ""},
            "registry_snapshot": registry_snap,
        }

    # 4. Context budget check
    if not within_budget:
        rejected_alternatives.append({
            "id": cid,
            "version": cver,
            "reason_code": "context_budget_exceeded",
            "detail": (
                f"Required {total_est_chars} chars ({body_chars} body + {min_headroom} headroom) "
                f"exceeds remaining {int(remaining_context_chars)} chars."
            ),
        })
        return {
            "schema": "qc.skill_shadow_evaluation.v1",
            "mode": "shadow",
            "task_key": tkey,
            "verifier_id": vid,
            "resolved_domain": resolved_domain,
            "resolved_stage": resolved_stage,
            "applicable_capabilities": list(candidate.get("capabilities") or target["applicable_capabilities"]),
            "decision": "abstain_budget_exceeded",
            "prompt_injected": False,
            "selected_skill": None,
            "selection_rationale": (
                f"Dropped '{cid}@{cver}' in shadow evaluation because {total_est_chars} required chars "
                f"exceed remaining context budget ({int(remaining_context_chars)} chars)."
            ),
            "rejected_alternatives": rejected_alternatives,
            "evidence_qualifications": quals_dict,
            "missing_evidence": [],
            "context_cost": cost_obj,
            "ambiguity": {"ambiguous": False, "competing_skill_ids": [], "reason": ""},
            "registry_snapshot": registry_snap,
        }

    # 5. Hypothetical shadow selection (zero prompt injection, zero authority)
    return {
        "schema": "qc.skill_shadow_evaluation.v1",
        "mode": "shadow",
        "task_key": tkey,
        "verifier_id": vid,
        "resolved_domain": resolved_domain,
        "resolved_stage": resolved_stage,
        "applicable_capabilities": list(candidate.get("capabilities") or target["applicable_capabilities"]),
        "decision": "shadow_selected",
        "prompt_injected": False,
        "selected_skill": {
            "id": cid,
            "version": cver,
            "sha256": parsed_card["sha256"],
            "primary_capability": candidate.get("primary_capability", ""),
            "capabilities": list(candidate.get("capabilities") or []),
            "license": candidate.get("license", ""),
            "source_attribution": dict(candidate.get("source_attribution") or {}),
            "expected_check": candidate.get("check", ""),
            "authority": [],
        },
        "selection_rationale": (
            f"Hypothetically selected '{cid}@{cver}' for verifier='{vid}', stage='{resolved_stage}' "
            f"with all prerequisites qualified ({sorted(quals_dict.keys())}) and {total_est_chars}/{int(remaining_context_chars)} chars within budget."
        ),
        "rejected_alternatives": rejected_alternatives,
        "evidence_qualifications": quals_dict,
        "missing_evidence": [],
        "context_cost": cost_obj,
        "ambiguity": {"ambiguous": False, "competing_skill_ids": [], "reason": ""},
        "registry_snapshot": registry_snap,
    }


def evaluate_coordinator_step_shadow_skill(
    project_id: str,
    *,
    skills_mode: str,
    contract: Dict[str, Any],
    ledger: Any,
    domain: str,
    domain_inputs: Dict[str, Any],
    all_contracts: Sequence[Dict[str, Any]],
    repair_events: Sequence[Dict[str, Any]],
    preferred_model: str,
    registry: Optional[SkillRegistry] = None,
    evaluations_out: Optional[List[Dict[str, Any]]] = None,
) -> Optional[Dict[str, Any]]:
    """Read-only coordinator hook for S1 shadow skill evaluation (zero operational side effects)."""
    if skills_mode != "shadow":
        return None
    from app.database import get_db_connection
    from app.services.orchestration import context_manager
    from app.services.orchestration.common import jload

    conn = get_db_connection()
    try:
        rows = conn.execute(
            """SELECT id, epistemic_category, statement, verification_status, qualifiers_json, created_at
                 FROM project_epistemic_items
                WHERE project_id = ?
                ORDER BY created_at ASC, id ASC""",
            (project_id,),
        ).fetchall()
        epistemic_items = [
            {
                "id": r["id"],
                "epistemic_category": r["epistemic_category"],
                "statement": r["statement"],
                "verification_status": r["verification_status"],
                "qualifiers": jload(r["qualifiers_json"], {}),
                "created_at": r["created_at"],
            }
            for r in rows
        ]
    finally:
        conn.close()

    val_args = contract.get("validated_arguments") if isinstance(contract.get("validated_arguments"), dict) else {}
    if "remaining_context_chars" in val_args and val_args["remaining_context_chars"] is not None:
        rem_chars = int(val_args["remaining_context_chars"])
    else:
        active_text_chars = sum(
            len(str(getattr(it, "statement", "") or ""))
            for it in (getattr(ledger, "items", None) or [])
            if getattr(it, "status", "active") == "active"
        )
        base_budget = (
            context_manager.MAX_EXPANDED_CONTEXT_CHARS
            if str(contract.get("verifier_id") or "") == "verifier:protected_repo_bugfix_v1"
            else context_manager.DEFAULT_CONTEXT_CHARS
        )
        rem_chars = max(0, int(base_budget) - len(context_manager.SYSTEM_PREAMBLE) - active_text_chars - 400)

    res = evaluate_shadow_skill_selection(
        contract=contract,
        ledger=ledger,
        domain=domain,
        domain_inputs=domain_inputs,
        all_contracts=all_contracts,
        epistemic_items=epistemic_items,
        repair_events=repair_events,
        preferred_model=preferred_model,
        remaining_context_chars=rem_chars,
        skills_mode="shadow",
        registry=registry,
    )
    if evaluations_out is not None:
        evaluations_out.append(res)
    return res


def build_skill_shadow_telemetry_summary(
    skills_mode: str,
    evaluations: Sequence[Dict[str, Any]],
) -> Dict[str, Any]:
    """Summarize read-only S1 shadow skill evaluations without touching completion or learning state."""
    selected_ids: List[str] = []
    decision_counts: Dict[str, int] = {}
    for ev in evaluations:
        dec = str(ev.get("decision") or "unknown")
        decision_counts[dec] = decision_counts.get(dec, 0) + 1
        sel = ev.get("selected_skill")
        if isinstance(sel, dict) and sel.get("id"):
            selected_ids.append(f"{sel['id']}@{sel.get('version', '0.1.0')}")
    return {
        "schema": "qc.skill_shadow_telemetry.v1",
        "mode": skills_mode,
        "prompt_injection_enabled": False,
        "evaluation_count": len(evaluations),
        "selected_skill_ids": selected_ids,
        "decision_counts": decision_counts,
        "evaluations": list(evaluations),
    }
