"""Round 6 follow-up: audit-packet builders with explicit current-vs-proposed separation.

Two packaging defects were found in Round 6 (both in the audit tooling, not in the product):

1. Packet R6-D carried the SOC cells under `ratings` / `dimension_rationales` keys that the run does not use, so the
   reviewing agent saw no rationale and reported 0 reviewable cells (re-done as R6-D2).
2. Packet R6-E labelled the auditor's *proposed* roof correlation as `current_correlation`.

The functions below make both mistakes impossible to repeat silently: the current value is always taken from the run's
stored roof, the proposal is a separate field, and a packet whose current value cannot be confirmed is refused.
"""
from __future__ import annotations

ROOF_SCALE = {None, "none", "weak_positive", "weak_negative", "strong_positive", "strong_negative"}


class PacketError(ValueError):
    pass


def _key(a: str, b: str) -> tuple:
    return tuple(sorted((a, b)))


def current_roof_map(roof_pairs: list) -> dict:
    """{(DRa, DRb): stored correlation or None} from the run's own roof (null stays null, never 0)."""
    out = {}
    for r in roof_pairs:
        k = _key(r["requirement_a"], r["requirement_b"])
        if k in out:
            raise PacketError(f"duplicate roof pair {k}")
        out[k] = r.get("correlation")
    return out


def roof_item(review: dict, current: dict) -> dict:
    """One roof packet item. `review` is the auditor's roof_review row; `current` is current_roof_map(run roof)."""
    pair = review["pair"]
    a, b = pair.split("~")
    k = _key(a, b)
    if k not in current:
        raise PacketError(f"{pair}: no stored roof value to compare with; refuse to label anything 'current'")
    cur = current[k]
    prop = review.get("correlation")
    return {"ref": f"ROOF-{pair}", "kind": "roof",
            "current_correlation": cur, "current_is_unevaluated": cur is None,
            "proposed_correlation": prop, "proposal_changes_current": prop != cur,
            "agree_with_current": review.get("agree_with_current"),
            "cause": (review.get("cause") or "")[:250],
            "alternatives": review.get("alternative_solutions"), "trigger_rules": review.get("trigger_rules"),
            "decision_authority": review.get("decision_authority"), "remaining_risks": review.get("remaining_risks"),
            "reason": (review.get("reason") or "")[:250]}


def check_roof_items(items: list, current: dict) -> list:
    """Problems found in already-built roof items (empty list = consistent with the run)."""
    probs = []
    for it in items:
        if it.get("kind") != "roof":
            continue
        a, b = it["ref"].removeprefix("ROOF-").split("~")
        k = _key(a, b)
        if k not in current:
            probs.append(f"{it['ref']}: not in the run roof"); continue
        if "current_correlation" not in it or "proposed_correlation" not in it:
            probs.append(f"{it['ref']}: current and proposed are not separate fields")
            continue
        if it["current_correlation"] != current[k]:
            probs.append(f"{it['ref']}: current_correlation {it['current_correlation']!r} != run value {current[k]!r}")
        if it["proposal_changes_current"] != (it["proposed_correlation"] != it["current_correlation"]):
            probs.append(f"{it['ref']}: proposal_changes_current is inconsistent")
        if it["current_correlation"] is None and it["current_is_unevaluated"] is not True:
            probs.append(f"{it['ref']}: null current must be flagged unevaluated")
    return probs


def soc_cell(assessment: dict) -> dict:
    """One SOC cell of an audit packet, carrying the rationale the run actually stores."""
    return {"requirement_id": assessment["requirement_id"], "ai_candidate_ratings": assessment.get("ratings"),
            "status": assessment.get("status"), "evidence_ids": assessment.get("evidence_ids"),
            "system_level_rationale": assessment.get("system_level_rationale")}


def check_soc_cells(cells: list) -> list:
    """A rated cell without any rationale cannot be reviewed; refuse such a packet."""
    probs = []
    for c in cells:
        r = c.get("ai_candidate_ratings") or {}
        if any(isinstance(v, int) for v in r.values()) and not (c.get("system_level_rationale") or "").strip():
            probs.append(f"{c['requirement_id']}: rated cell without rationale")
        for legacy in ("ratings", "dimension_rationales"):
            if legacy in c:
                probs.append(f"{c['requirement_id']}: legacy key {legacy!r} (the run does not store it)")
    return probs
