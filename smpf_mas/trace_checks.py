"""Deterministic evidence-traceability checks (round-1 test review, engine 0.5.2, RD-R1TRACE-20261113 candidate).

Chain checked: original Evidence -> UR -> DR (UR x DR relation) -> SOC assessment -> ranking.
Every check is a structural fact about IDs (no numeric threshold, no semantic judgement, no LLM):

TRACE_TEXT_REFERENCES_INACTIVE_ID   a DR text or roof rationale names a DR/UR ID that is excluded or unknown
                                    (round 1: DR23 still says "DR14" after DR14 was excluded at G2)
TRACE_DR_EVIDENCE_NOT_FROM_LINKED_UR a DR cites evidence that none of its linked URs cites, so the DR's
                                    support does not run through the approved user needs
TRACE_UR_NOT_ADDRESSED              an approved UR has strength 0 to every active DR (no design response)
TRACE_SOC_EVIDENCE_OUTSIDE_CHAIN    a SOC assessment cites evidence that neither its DR nor the DR's linked
                                    URs cite

The checks never change domain content. The gate severity of each code comes from the run config
(`trace_check_severity`); the default is `info` (recorded in the gate report, never stops a gate), so
existing runs behave as before. A researcher can set a code to `escalate` (human review, waivable) for a
run. Which codes should escalate by default is an open decision (docs/R1_TEST_REVIEW_20261113.md).
"""
from __future__ import annotations

import re

CHECKS = {
    "TRACE_TEXT_REFERENCES_INACTIVE_ID": ("G2", "requires_review"),
    "TRACE_DR_EVIDENCE_NOT_FROM_LINKED_UR": ("G2", "requires_review"),
    "TRACE_UR_NOT_ADDRESSED": ("G2", "requires_review"),
    "TRACE_SOC_EVIDENCE_OUTSIDE_CHAIN": ("G3", "requires_review"),
}
SEVERITIES = ("info", "escalate")
DEFAULT_SEVERITY = "info"
# an ID written next to CJK text has no \b boundary (CJK letters are \w), hence explicit look-arounds
ID_RE = re.compile(r"(?<![A-Za-z0-9])((?:DR|UR)\d{2,})(?![0-9])")


def severity_for(config: dict | None, code: str) -> str:
    sev = ((config or {}).get("trace_check_severity") or {}).get(code, DEFAULT_SEVERITY)
    return sev if sev in SEVERITIES else DEFAULT_SEVERITY


def _finding(code, subject, message, evidence_ids=(), refs=()):
    return {"code": code, "subject": subject, "message": message, "review_state": CHECKS[code][1],
            "evidence_ids": sorted(evidence_ids), "refs": sorted(refs)}


def referenced_ids(text: str | None) -> list[str]:
    return sorted(set(ID_RE.findall(text or "")))


def requirement_findings(needs: list, requirements: list, relations: dict, roof: list = (),
                         excluded_ids=()) -> list[dict]:
    """G2 checks over the active DR set.

    needs: approved URs ({need_id, evidence_ids}); requirements: active DRs ({requirement_id,
    requirement_text, linked_need_ids, evidence_ids}); relations: {(need_id, requirement_id): strength};
    roof: roof items between active DRs; excluded_ids: DR/UR IDs a person excluded (named in the message)."""
    need_ev = {n["need_id"]: set(n.get("evidence_ids") or []) for n in needs}
    active = {r["requirement_id"] for r in requirements} | set(need_ev)
    excluded = set(excluded_ids)
    out = []

    def bad_refs(owner, text):
        return [x for x in referenced_ids(text) if x != owner and x not in active]

    for r in requirements:
        rid = r["requirement_id"]
        bad = bad_refs(rid, r.get("requirement_text"))
        if bad:
            kinds = ", ".join(f"{x} ({'excluded' if x in excluded else 'not in this case'})" for x in bad)
            out.append(_finding("TRACE_TEXT_REFERENCES_INACTIVE_ID", rid,
                                f"{rid} text refers to {kinds}; the dependency it states cannot be traced", refs=bad))
        linked = [n for n in r.get("linked_need_ids") or [] if n in need_ev]
        chain = set().union(*(need_ev[n] for n in linked)) if linked else set()
        extra = [e for e in r.get("evidence_ids") or [] if e not in chain]
        if extra:
            out.append(_finding("TRACE_DR_EVIDENCE_NOT_FROM_LINKED_UR", rid,
                                f"{rid} cites {len(extra)} evidence item(s) that none of its linked URs "
                                f"{sorted(linked)} cites: {', '.join(extra)}", extra))
    for rf in roof or []:
        subj = f"roof:{rf.get('requirement_a')}~{rf.get('requirement_b')}"
        bad = [x for x in referenced_ids(rf.get("rationale")) if x not in active]
        if bad:
            out.append(_finding("TRACE_TEXT_REFERENCES_INACTIVE_ID", subj,
                                f"{subj} rationale refers to {', '.join(bad)}, not active in this case", refs=bad))
    dr_ids = [r["requirement_id"] for r in requirements]
    for nid in need_ev:
        if dr_ids and all(relations.get((nid, d)) == 0 for d in dr_ids):
            out.append(_finding("TRACE_UR_NOT_ADDRESSED", nid,
                                f"{nid} has strength 0 to every active DR ({len(dr_ids)}); no design requirement "
                                "responds to this approved user need", need_ev[nid]))
    return out


def soc_findings(needs: list, requirements: list, assessments: list) -> list[dict]:
    """G3 check: SOC evidence must come from the DR's own evidence or its linked URs' evidence."""
    need_ev = {n["need_id"]: set(n.get("evidence_ids") or []) for n in needs}
    reqs = {r["requirement_id"]: r for r in requirements}
    out = []
    for a in assessments:
        r = reqs.get(a.get("requirement_id"))
        if r is None:
            continue
        chain = set(r.get("evidence_ids") or [])
        for n in r.get("linked_need_ids") or []:
            chain |= need_ev.get(n, set())
        extra = [e for e in a.get("evidence_ids") or [] if e not in chain]
        if extra:
            rid = r["requirement_id"]
            out.append(_finding("TRACE_SOC_EVIDENCE_OUTSIDE_CHAIN", rid,
                                f"SOC assessment of {rid} cites evidence outside the DR's evidence chain "
                                f"(DR and its linked URs): {', '.join(extra)}", extra))
    return out
