"""Structured I/O hand-off validation (06/02 §3), shared by conditions A and B.

handoff.validate(stage, payload, schema_version) checks the stage envelope and
every item against the original package schema for that item type.
"""
from __future__ import annotations

from . import SCHEMA_VERSION
from .schema import validate_named

STAGE_SCHEMAS = {
    "stage1/context_analysis": ("context_analysis_output", None, None),
    "stage1/needs": ("stage1_output", "needs", "structured_need"),
    "stage2/requirements": ("stage2_output", "requirements", "qfd_requirement"),
    "stage2/importance": ("stage2_importance_output", "proposals", "importance_proposal"),
    "stage3/soc": ("stage3_output", "assessments", "soc_assessment"),
    "stage4/prioritization": ("prioritization_output", None, None),
}
AUX_ITEM_SCHEMAS = {
    "stage2/requirements": {"roof": "roof_correlation", "mandatory_review_tags": "mandatory_review_tag"},
}


class HandoffError(ValueError):
    pass


def validate(stage: str, payload, schema_version: str = SCHEMA_VERSION) -> list[str]:
    if schema_version != SCHEMA_VERSION:
        return [f"schema_version {schema_version} != engine {SCHEMA_VERSION}"]
    if stage not in STAGE_SCHEMAS:
        return [f"no hand-off schema for '{stage}'"]
    envelope, items_key, item_schema = STAGE_SCHEMAS[stage]
    errors = validate_named(envelope, payload)
    if errors or not items_key:
        return errors
    for i, item in enumerate(payload.get(items_key, [])):
        errors += [f"{items_key}[{i}] {e}" for e in validate_named(item_schema, item)]
    for key, sch in AUX_ITEM_SCHEMAS.get(stage, {}).items():
        for i, item in enumerate(payload.get(key, [])):
            errors += [f"{key}[{i}] {e}" for e in validate_named(sch, item)]
    return errors


def require_valid(stage: str, payload) -> None:
    errors = validate(stage, payload)
    if errors:
        raise HandoffError(f"{stage}: {errors[:5]}")
