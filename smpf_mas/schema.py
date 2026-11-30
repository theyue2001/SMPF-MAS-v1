"""JSON Schema registry and a strict, dependency-free validator.

Supports exactly the draft 2020-12 keywords used by the package schemas.
Any other keyword raises SchemaKeywordError at load time, so a schema can never
be silently half-enforced. Cross-record rules (weights sum, IDs exist, consent)
are checked in code, as 06/01 requires.
"""
from __future__ import annotations

import math
import re
from functools import lru_cache

from .util import PKG, SPEC_DIRS, SPEC_PIN_DIR, read_json

SUPPORTED_KEYWORDS = {
    "$schema", "$id", "title", "description", "type", "enum", "const", "required",
    "properties", "additionalProperties", "items", "minItems", "uniqueItems",
    "minLength", "minimum", "maximum", "pattern", "anyOf",
}

SPEC_SCHEMAS = {
    "research_intake": SPEC_DIRS["intake"] / "schemas" / "research_intake.schema.json",
    "standardized_research_bundle": SPEC_DIRS["intake"] / "schemas" / "standardized_research_bundle.schema.json",
    "agent_run": SPEC_DIRS["schemas"] / "schemas" / "agent_run.schema.json",
    "evidence_record": SPEC_DIRS["schemas"] / "schemas" / "evidence_record.schema.json",
    "prioritization_output": SPEC_DIRS["schemas"] / "schemas" / "prioritization_output.schema.json",
    "qfd_requirement": SPEC_DIRS["schemas"] / "schemas" / "qfd_requirement.schema.json",
    "soc_assessment": SPEC_DIRS["schemas"] / "schemas" / "soc_assessment.schema.json",
    "structured_need": SPEC_DIRS["schemas"] / "schemas" / "structured_need.schema.json",
    # engine 0.20.0 (R3 B8): the v0.10 schema for runs of the earlier rule sets (P may be their final method)
    "prioritization_output_v010": SPEC_PIN_DIR / "06_Data_Schemas_and_Evidence" / "schemas" /
    "prioritization_output.schema.json",
}
EXT_DIR = PKG / "schemas"


class SchemaKeywordError(ValueError):
    pass


def all_schema_names() -> list[str]:
    ext = sorted(p.name[: -len(".schema.json")] for p in EXT_DIR.glob("*.schema.json"))
    return sorted(SPEC_SCHEMAS) + ext


def schema_path(name: str):
    if name in SPEC_SCHEMAS:
        return SPEC_SCHEMAS[name]
    p = EXT_DIR / f"{name}.schema.json"
    if not p.exists():
        raise KeyError(f"unknown schema {name!r}")
    return p


def _check_keywords(schema, where="#"):
    if not isinstance(schema, dict):
        raise SchemaKeywordError(f"{where}: schema must be an object")
    unknown = set(schema) - SUPPORTED_KEYWORDS
    if unknown:
        raise SchemaKeywordError(f"{where}: unsupported keywords {sorted(unknown)}")
    for k, sub in (schema.get("properties") or {}).items():
        _check_keywords(sub, f"{where}/properties/{k}")
    if isinstance(schema.get("items"), dict):
        _check_keywords(schema["items"], f"{where}/items")
    if isinstance(schema.get("additionalProperties"), dict):
        _check_keywords(schema["additionalProperties"], f"{where}/additionalProperties")
    for i, sub in enumerate(schema.get("anyOf") or []):
        _check_keywords(sub, f"{where}/anyOf/{i}")


@lru_cache(maxsize=None)
def _load_cached(name: str):
    schema = read_json(schema_path(name))
    _check_keywords(schema, name)
    return schema


def get_schema(name: str) -> dict:
    return _load_cached(name)


def _is_type(value, t: str) -> bool:
    if t == "null":
        return value is None
    if t == "boolean":
        return isinstance(value, bool)
    if t == "integer":
        if isinstance(value, bool):
            return False
        return isinstance(value, int) or (isinstance(value, float) and math.isfinite(value) and value.is_integer())
    if t == "number":
        return not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value)
    if t == "string":
        return isinstance(value, str)
    if t == "array":
        return isinstance(value, list)
    if t == "object":
        return isinstance(value, dict)
    raise SchemaKeywordError(f"unknown type {t!r}")


def _json_equal(a, b) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return type(a) is type(b) and a == b
    if a is None or b is None:
        return a is b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a == b
    if type(a) is not type(b):
        return False
    if isinstance(a, list):
        return len(a) == len(b) and all(_json_equal(x, y) for x, y in zip(a, b))
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(_json_equal(a[k], b[k]) for k in a)
    return a == b


def validate(instance, schema: dict, path: str = "$") -> list[str]:
    errors: list[str] = []
    if "anyOf" in schema:
        if not any(not validate(instance, sub, path) for sub in schema["anyOf"]):
            errors.append(f"{path}: does not match any allowed alternative")
            return errors
    if "type" in schema:
        types = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(_is_type(instance, t) for t in types):
            return [f"{path}: expected {types}, got {type(instance).__name__}"]
    if "const" in schema and not _json_equal(instance, schema["const"]):
        errors.append(f"{path}: must equal {schema['const']!r}")
    if "enum" in schema and not any(_json_equal(instance, e) for e in schema["enum"]):
        errors.append(f"{path}: {instance!r} not in {schema['enum']}")
    if isinstance(instance, str):
        if "minLength" in schema and len(instance) < schema["minLength"]:
            errors.append(f"{path}: shorter than {schema['minLength']}")
        if "pattern" in schema and not re.search(schema["pattern"], instance):
            errors.append(f"{path}: does not match pattern {schema['pattern']}")
    if _is_type(instance, "number"):
        if "minimum" in schema and instance < schema["minimum"]:
            errors.append(f"{path}: {instance} < minimum {schema['minimum']}")
        if "maximum" in schema and instance > schema["maximum"]:
            errors.append(f"{path}: {instance} > maximum {schema['maximum']}")
    if isinstance(instance, list):
        if "minItems" in schema and len(instance) < schema["minItems"]:
            errors.append(f"{path}: fewer than {schema['minItems']} items")
        if schema.get("uniqueItems"):
            for i in range(len(instance)):
                for j in range(i + 1, len(instance)):
                    if _json_equal(instance[i], instance[j]):
                        errors.append(f"{path}: duplicate items at {i} and {j}")
        if isinstance(schema.get("items"), dict):
            for i, item in enumerate(instance):
                errors += validate(item, schema["items"], f"{path}[{i}]")
    if isinstance(instance, dict):
        for k in schema.get("required", []):
            if k not in instance:
                errors.append(f"{path}: missing required '{k}'")
        props = schema.get("properties", {})
        for k, v in instance.items():
            if k in props:
                errors += validate(v, props[k], f"{path}.{k}")
            else:
                ap = schema.get("additionalProperties", True)
                if ap is False:
                    errors.append(f"{path}: unexpected property '{k}'")
                elif isinstance(ap, dict):
                    errors += validate(v, ap, f"{path}.{k}")
    return errors


def validate_named(name: str, instance) -> list[str]:
    return validate(instance, get_schema(name))
