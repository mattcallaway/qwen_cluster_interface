"""Grammar & JSON-Schema Constrained Decoding Helpers for `qc_gpu_worker`.

Normalizes OpenAI `response_format` or direct `json_schema` payloads for `llama-server.exe`'s
C++ logit-masking grammar engine and deterministically validates decoded outputs against the
schema before returning to callers.
"""
from __future__ import annotations

import json
import math
from typing import Any, Dict, List, Optional, Tuple


WORK_DAG_JSON_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "required": ["goal", "nodes"],
    "additionalProperties": False,
    "properties": {
        "goal": {"type": "string"},
        "nodes": {
            "type": "array",
            "minItems": 1,
            "maxItems": 16,
            "items": {
                "type": "object",
                "required": ["task_key", "block_id", "depends_on", "inputs"],
                "additionalProperties": True,
                "properties": {
                    "task_key": {"type": "string"},
                    "block_id": {"type": "string"},
                    "depends_on": {"type": "array", "items": {"type": "string"}},
                    "inputs": {"type": "object"},
                },
            },
        },
    },
}

STUDIO_MULTIFILE_JSON_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "required": ["files"],
    "additionalProperties": False,
    "properties": {
        "files": {
            "type": "array",
            "minItems": 1,
            "maxItems": 56,
            "items": {
                "type": "object",
                "required": ["path", "content"],
                "additionalProperties": False,
                "properties": {
                    "path": {"type": "string"},
                    "content": {"type": "string"},
                },
            },
        }
    },
}


class SchemaConstraintError(ValueError):
    """Raised when a JSON schema specification or constrained model output violates schema rules."""


def extract_json_schema_from_request(payload: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Extract a normalized JSON Schema dict from `json_schema`, `response_format`, or Ollama `format`."""
    direct = payload.get("json_schema")
    if isinstance(direct, dict) and direct:
        return direct

    rf = payload.get("response_format")
    if isinstance(rf, dict):
        rf_type = rf.get("type")
        if rf_type == "json_schema":
            nested = rf.get("json_schema")
            if isinstance(nested, dict):
                if isinstance(nested.get("schema"), dict):
                    return nested["schema"]
                return nested
        elif rf_type == "json_object":
            return {"type": "object"}

    fmt = payload.get("format")
    if isinstance(fmt, dict) and fmt:
        return fmt
    if fmt == "json":
        return {"type": "object"}

    return None


def _matches_json_type(val: Any, expected_type: str) -> bool:
    if expected_type == "object":
        return isinstance(val, dict)
    if expected_type == "array":
        return isinstance(val, list)
    if expected_type == "string":
        return isinstance(val, str)
    if expected_type == "boolean":
        return isinstance(val, bool)
    if expected_type == "integer":
        return isinstance(val, int) and not isinstance(val, bool)
    if expected_type == "number":
        return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(float(val))
    if expected_type == "null":
        return val is None
    return True


def validate_json_against_schema(instance: Any, schema: Dict[str, Any], path: str = "$") -> List[str]:
    """Deterministic subset Draft-7 JSON Schema validator returning a list of violation strings (empty if valid)."""
    if not isinstance(schema, dict):
        return []
    errors: List[str] = []

    expected_t = schema.get("type")
    if isinstance(expected_t, str):
        if not _matches_json_type(instance, expected_t):
            errors.append(f"{path}: expected type '{expected_t}', got {type(instance).__name__}")
            return errors
    elif isinstance(expected_t, list):
        if not any(_matches_json_type(instance, str(t)) for t in expected_t):
            errors.append(f"{path}: expected one of {expected_t}, got {type(instance).__name__}")
            return errors

    if "enum" in schema and isinstance(schema["enum"], list):
        if instance not in schema["enum"]:
            errors.append(f"{path}: value {instance!r} not in enum {schema['enum']}")

    if isinstance(instance, dict):
        req = schema.get("required")
        if isinstance(req, list):
            for rk in req:
                if rk not in instance:
                    errors.append(f"{path}: missing required key '{rk}'")
        props = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
        addl = schema.get("additionalProperties", True)
        for k, v in instance.items():
            if k in props:
                errors.extend(validate_json_against_schema(v, props[k], path=f"{path}.{k}"))
            elif addl is False:
                errors.append(f"{path}: unexpected additional property '{k}'")
            elif isinstance(addl, dict):
                errors.extend(validate_json_against_schema(v, addl, path=f"{path}.{k}"))

    elif isinstance(instance, list):
        min_it = schema.get("minItems")
        max_it = schema.get("maxItems")
        if isinstance(min_it, int) and len(instance) < min_it:
            errors.append(f"{path}: array length {len(instance)} < minItems {min_it}")
        if isinstance(max_it, int) and len(instance) > max_it:
            errors.append(f"{path}: array length {len(instance)} > maxItems {max_it}")
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for idx, elem in enumerate(instance):
                errors.extend(validate_json_against_schema(elem, item_schema, path=f"{path}[{idx}]"))

    elif isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if "minimum" in schema and instance < schema["minimum"]:
            errors.append(f"{path}: {instance} < minimum {schema['minimum']}")
        if "maximum" in schema and instance > schema["maximum"]:
            errors.append(f"{path}: {instance} > maximum {schema['maximum']}")

    elif isinstance(instance, str):
        if "minLength" in schema and len(instance) < int(schema["minLength"]):
            errors.append(f"{path}: string length {len(instance)} < minLength {schema['minLength']}")

    return errors


def parse_and_verify_constrained_json(raw_text: str, schema: Dict[str, Any]) -> Tuple[Any, List[str]]:
    """Parse raw model output as strict JSON and verify it against `schema`."""
    try:
        parsed = json.loads(raw_text)
    except ValueError as ve:
        return None, [f"$: invalid JSON syntax ({ve})"]
    errs = validate_json_against_schema(parsed, schema)
    return parsed, errs
