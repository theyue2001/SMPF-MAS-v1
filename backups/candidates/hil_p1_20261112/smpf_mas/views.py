"""Read helpers that resolve gate-approved snapshots into items.

approved/G* entries hold *references* (key + version + approved IDs), written by
the coordinator. Content is always read from the domain agent's own versioned
output, so governance never copies or edits domain answers.
"""
from __future__ import annotations

WEIGHT_KEYS = {"soc_weights": "human/weights/soc", "integration_weights": "human/weights/integration"}


def current_approval(view, gate: str):
    """The approval a gate currently stands on, or None. When a reviewer sends the
    run back to an earlier stage, the coordinator appends a 'superseded' marker as
    a new version of approved/<gate>; earlier versions stay readable for audit."""
    ap = view.get(f"approved/{gate}")
    if not ap or ap.get("superseded"):
        return None
    return ap


def latest_weight_approval(view, kind: str):
    return view.get(WEIGHT_KEYS[kind])


def human_importance(view) -> list:
    return view.get("human/importance") or []


def approved_needs(view) -> list[dict]:
    ap = current_approval(view, "G1")
    if not ap:
        return []
    env = view.get(ap["needs_ref"]["key"], ap["needs_ref"]["version"])
    keep = set(ap["approved_need_ids"])
    return [dict(n, status="approved") for n in env["needs"] if n["need_id"] in keep]


def approved_requirements(view) -> tuple[list[dict], dict | None]:
    ap = current_approval(view, "G2")
    if not ap:
        return [], None
    env = view.get(ap["requirements_ref"]["key"], ap["requirements_ref"]["version"])
    calc = view.get(ap["calc_ref"]["key"], ap["calc_ref"]["version"])
    keep = set(ap["active_requirement_ids"])
    return [dict(r, status="approved") for r in env["requirements"] if r["requirement_id"] in keep], calc


def approved_stage2_aux(view) -> dict:
    ap = current_approval(view, "G2")
    if not ap:
        return {"roof": [], "mandatory_review_tags": []}
    env = view.get(ap["requirements_ref"]["key"], ap["requirements_ref"]["version"])
    keep = set(ap["active_requirement_ids"])
    return {"roof": [r for r in env.get("roof", []) if {r["requirement_a"], r["requirement_b"]} <= keep],
            "mandatory_review_tags": [t for t in env.get("mandatory_review_tags", []) if t["requirement_id"] in keep]}


def approved_soc(view) -> tuple[list[dict], dict | None]:
    ap = current_approval(view, "G3")
    if not ap:
        return [], None
    env = view.get(ap["soc_ref"]["key"], ap["soc_ref"]["version"])
    calc = view.get(ap["calc_ref"]["key"], ap["calc_ref"]["version"])
    return [dict(a, status="approved") for a in env["assessments"]
            if a["requirement_id"] in set(calc["active_requirement_ids"])], calc


def slim_evidence(item: dict) -> dict:
    """Minimum evidence fields for semantic work. Source locators stay local."""
    return {k: item.get(k) for k in ("evidence_id", "evidence_type", "source_type", "participant_id",
                                     "context_id", "text")}
