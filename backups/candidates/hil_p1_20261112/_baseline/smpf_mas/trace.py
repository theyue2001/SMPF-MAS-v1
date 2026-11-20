"""Evidence ID traceability: DR -> UR -> Evidence -> source locator, plus
scores, ranks, gate history and human decisions for one requirement."""
from __future__ import annotations


def trace_requirement(ctx, requirement_id: str) -> dict:
    v = ctx.memory.view("human")  # reviewer read access
    from .views import current_approval
    evidence = {e["evidence_id"]: e for e in (v.get("input/evidence") or [])}
    needs_env = v.get("stage1/needs") or {"needs": []}
    ap1 = current_approval(v, "G1")
    if ap1:
        needs_env = v.get(ap1["needs_ref"]["key"], ap1["needs_ref"]["version"])
    needs = {n["need_id"]: n for n in needs_env["needs"]}
    req_env = v.get("stage2/requirements") or {"requirements": []}
    ap2 = current_approval(v, "G2")
    if ap2:
        req_env = v.get(ap2["requirements_ref"]["key"], ap2["requirements_ref"]["version"])
    dr = next((r for r in req_env["requirements"] if r["requirement_id"] == requirement_id), None)
    if dr is None:
        return {"requirement_id": requirement_id, "found": False}

    def ev_view(eid):
        e = evidence.get(eid)
        if e is None:
            return {"evidence_id": eid, "missing": True}
        return {k: e.get(k) for k in ("evidence_id", "evidence_type", "source_id", "source_locator",
                                      "participant_id", "context_id", "consent_status", "status", "text")}

    soc_env = v.get("stage3/soc") or {"assessments": []}
    soc = next((a for a in soc_env["assessments"] if a["requirement_id"] == requirement_id), None)
    pri = v.get("stage4/prioritization")
    row = next((r for r in (pri or {}).get("requirements", []) if r["requirement_id"] == requirement_id), None)
    calc2 = v.get("stage2/qfd_calc") or {}
    return {
        "requirement_id": requirement_id, "found": True, "requirement_text": dr["requirement_text"],
        "status_at_G2": "approved" if ap2 and requirement_id in ap2["active_requirement_ids"] else "not approved",
        "linked_needs": [{"need_id": nid, "text": needs.get(nid, {}).get("text"),
                          "experience_level": needs.get(nid, {}).get("experience_level"),
                          "design_category": needs.get(nid, {}).get("design_category"),
                          "evidence": [ev_view(e) for e in needs.get(nid, {}).get("evidence_ids", [])]}
                         for nid in dr["linked_need_ids"]],
        "relations": dr["relations"],
        "requirement_evidence": [ev_view(e) for e in dr["evidence_ids"]],
        "qfd_raw_h": (calc2.get("h") or {}).get(requirement_id),
        "soc_assessment": soc,
        "scores_and_ranks": row,
        "final_method": (pri or {}).get("final_method"),
        "decisions": [d for d in (v.get("human/decisions") or [])],
    }
