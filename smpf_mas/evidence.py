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


def _statement_text(item: dict) -> str:
    return re.sub(r"[\s\W_]+", "", (item.get("text") or "").lower())


def support_profile(ids, evidence: dict) -> dict:
    """ENG-RC-EVIDENCE-20261123 (R2 pilot root cause). How much independent support a UR's cited items really are.
    Items of one participant with the same text (normalised: case, whitespace and punctuation ignored) are one
    statement, not corroboration: R2's case has five participants who each repeat one sentence in four items
    (20 items), which inflated a UR's support from 4 statements to 10 cited items. Presentation only: no
    threshold, and nothing is dropped from `evidence_ids` (the evidence stays; it is just counted once).
    `ids` may repeat; unknown ids are ignored (reported elsewhere as EVIDENCE_NOT_FOUND)."""
    cited = sorted({i for i in ids or [] if i in evidence})
    seen: dict = {}
    for eid in cited:
        item = evidence[eid]
        pid, text = item.get("participant_id") or "", _statement_text(item)
        # without a participant (pilot-case evidence) or without text, identical wording cannot be attributed to
        # one person, so the item stays its own statement
        seen.setdefault((pid, text) if pid and text else (pid, eid), []).append(eid)
    repeated = sorted(e for group in seen.values() if len(group) > 1 for e in group[1:])
    return {"cited_items": len(cited), "distinct_statements": len(seen),
            "participants": len({k[0] for k in seen if k[0]}), "repeated_items": repeated}


def _cjk_share(text: str) -> float:
    body = re.sub(r"\s", "", text or "")
    return sum(1 for c in body if "\u4e00" <= c <= "\u9fff") / len(body) if body else 0.0


def output_language_mismatch(texts: list, evidence_items) -> dict | None:
    """ENG-RC-LANG-20261123 (R2 pilot root cause). The packet gave no output language, and after a reviewer's
    English revision note B1's last need structurer run wrote all 31 URs in English for Chinese interview evidence
    (the three earlier runs were Chinese). Deterministic, script-level only: when the evidence is predominantly CJK
    and most of the given texts are not, return the counts; otherwise None. No threshold on content or quality."""
    ev_texts = [e.get("text") or "" for e in evidence_items if (e.get("text") or "").strip()]
    texts = [t for t in texts if (t or "").strip()]
    if not ev_texts or not texts:
        return None
    if sum(_cjk_share(t) for t in ev_texts) / len(ev_texts) < 0.5:
        return None
    off = [t for t in texts if _cjk_share(t) < 0.2]
    return {"texts": len(texts), "not_in_evidence_language": len(off)} if len(off) * 2 > len(texts) else None
