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


def validate(stage: str, payload, schema_version: str = SCHEMA_VERSION, r3: bool = False, agg: bool = False) -> list[str]:
    """r3 (engine 0.20.0): an R3 run's stage-4 output is checked against the live package schema (v0.11 / R3: M is
    the only final method); runs of the earlier rule sets against the pinned v0.10 schema."""
    if schema_version != SCHEMA_VERSION:
        return [f"schema_version {schema_version} != engine {SCHEMA_VERSION}"]
    if stage not in STAGE_SCHEMAS:
        return [f"no hand-off schema for '{stage}'"]
    envelope, items_key, item_schema = STAGE_SCHEMAS[stage]
    if agg and stage == "stage3/soc":  # engine 0.31.0: independent-mean ratings are decimals in 1-7
        item_schema = "soc_assessment_aggregate"
    if envelope == "prioritization_output" and not r3:
        envelope = "prioritization_output_v010"
    errors = validate_named(envelope, payload)
    if errors or not items_key:
        return errors
    for i, item in enumerate(payload.get(items_key, [])):
        errors += [f"{items_key}[{i}] {e}" for e in validate_named(item_schema, item)]
    for key, sch in AUX_ITEM_SCHEMAS.get(stage, {}).items():
        for i, item in enumerate(payload.get(key, [])):
            errors += [f"{key}[{i}] {e}" for e in validate_named(sch, item)]
    return errors


def require_valid(stage: str, payload, r3: bool = False, agg: bool = False) -> None:
    errors = validate(stage, payload, r3=r3, agg=agg)
    if errors:
        raise HandoffError(f"{stage}: {errors[:5]}")
