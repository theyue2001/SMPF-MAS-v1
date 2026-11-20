"""Evidence model, adapters and usage guards.

Two evidence shapes exist in the package (see docs/ENGINEERING_AUDIT.md A-05):
  * 06/schemas/evidence_record.schema.json (pilot cases): deidentified_excerpt, status
  * bundle original_evidence (00/schemas): text, evidence_type, source_id, participant_id
Both map losslessly into one internal item (smpf_mas/schemas/evidence_item.schema.json).

The PII scan is a safety net that only *flags* likely identifiers; it is not a
de-identification step. Flagged evidence is never analysed or sent externally
until a human clears it.
"""
from __future__ import annotations

import re

from .schema import validate_named

PII_PATTERNS = {
    "email": re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    "phone_tw_mobile": re.compile(r"(?<!\d)(?:\+?886[- ]?|0)9\d{2}[- ]?\d{3}[- ]?\d{3}(?!\d)"),
    "phone_generic": re.compile(r"(?<!\d)\(?0\d{1,2}\)?[- ]?\d{3,4}[- ]?\d{4}(?!\d)"),
    "tw_national_id": re.compile(r"(?<![A-Za-z0-9])[A-Z][12]\d{8}(?!\d)"),
    "long_digit_sequence": re.compile(r"(?<!\d)\d{8,}(?!\d)"),
}

SOURCE_TYPE_MAP = {
    "interview": "interview", "survey": "survey", "questionnaire": "survey",
    "observation": "observation", "focus_group": "focus_group",
    "course_case": "course_case",
}


def pii_flags(text: str) -> list[str]:
    return sorted(name for name, rx in PII_PATTERNS.items() if rx.search(text or ""))


def from_evidence_record(rec: dict) -> dict:
    """06 evidence_record (pilot cases) -> internal item."""
    item = {
        "evidence_id": rec["evidence_id"],
        "case_id": rec["case_id"],
        "source_id": None,
        "source_type": rec["source_type"],
        "evidence_type": "unspecified",
        "participant_id": None,
        "context_id": None,
        "text": rec["deidentified_excerpt"],
        "source_locator": rec.get("source_locator"),
        "consent_status": rec["consent_status"],
        "status": rec["status"],
        "pii_flags": pii_flags(rec["deidentified_excerpt"]),
    }
    return item


def from_bundle_evidence(ev: dict, case_id: str, sources_by_id: dict) -> dict:
    """00 bundle original_evidence -> internal item. Status is derived only from
    consent: approved -> ready, otherwise excluded. No content is created."""
    src = sources_by_id.get(ev.get("source_id")) or {}
    stype = SOURCE_TYPE_MAP.get(str(src.get("source_type", "")).lower(), "other")
    consent = ev.get("consent_status", "unverified")
    item = {
        "evidence_id": ev["evidence_id"],
        "case_id": case_id,
        "source_id": ev.get("source_id"),
        "source_type": stype,
        "evidence_type": ev.get("evidence_type") or "unspecified",
        "participant_id": ev.get("participant_id"),
        "context_id": ev.get("context_id"),
        "text": ev["text"],
        "source_locator": ev.get("source_locator"),
        "consent_status": consent,
        "status": "ready" if consent == "approved_for_processing" else "excluded",
        "pii_flags": pii_flags(ev["text"]),
    }
    return item


def to_evidence_record(item: dict) -> dict:
    """Projection to the original 06 evidence_record schema."""
    return {
        "evidence_id": item["evidence_id"],
        "case_id": item["case_id"],
        "source_type": item["source_type"],
        "deidentified_excerpt": item["text"],
        "source_locator": item["source_locator"],
        "consent_status": item["consent_status"],
        "status": item["status"],
    }


def validate_item(item: dict) -> list[str]:
    return validate_named("evidence_item", item) + validate_named("evidence_record", to_evidence_record(item))


def usable_for_analysis(item: dict, authorization: dict) -> tuple[bool, str]:
    if not authorization.get("research_use_approved"):
        return False, "case research use not approved"
    if not authorization.get("deidentified"):
        return False, "case not confirmed de-identified"
    if item["consent_status"] != "approved_for_processing":
        return False, f"consent_status={item['consent_status']}"
    if item["status"] != "ready":
        return False, f"status={item['status']}"
    if item["pii_flags"]:
        return False, f"possible identifiers: {', '.join(item['pii_flags'])}"
    return True, "ok"


def usable_for_external_llm(item: dict, authorization: dict) -> tuple[bool, str]:
    ok, why = usable_for_analysis(item, authorization)
    if not ok:
        return ok, why
    if not authorization.get("external_ai_processing_approved"):
        return False, "external AI processing not approved for this case"
    return True, "ok"


def is_primary_user_evidence(item: dict) -> bool:
    """Researcher inference is kept distinct and never counts as original user evidence."""
    return item.get("evidence_type") != "researcher_inference"
