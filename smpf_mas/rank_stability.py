"""Read-only ranking-stability marks for a DRAFT export (Round 9, simulated development decision RD-R9-SIM-D5).

Computes nothing that enters a score. It restates what the run already records so a reader can see how thin a ranking is:
  * the lead of rank 1 over rank 2 in the final method's score (absolute and as a share of rank 1's score);
  * tied or near-tied groups among the top ranks (a tie group is reported instead of one "first place");
  * for each of the top five DRs: how many of its SOC cells are SIMULATED, and the share of its QFD weight h that
    comes from URs whose k is a SIMULATED PLACEHOLDER (never an importance assessment).
No formula, weight or approved value is changed; the approved ranking stays as computed.
"""
from __future__ import annotations

REF = "RD-R9-SIM-D5"
NEAR_TIE = 0.02  # relative difference below which two scores are listed as "near-tied" (a display label, not a rule)
SCORE_FIELD = {"multiplicative_step12": "step12_multiplicative_joint_strength",
               "weighted_additive_step13": "step13_weighted_additive_score"}


def is_placeholder_k(need: dict) -> bool:
    """A human-entered stand-in for an abstained AI candidate (its review note says so); not an assessment."""
    note = str(need.get("k_review_note") or need.get("k_source") or "")
    return need.get("k_provenance") == "human_entry" and ("PLACEHOLDER" in note.upper() or "研究者規則" in note)


def analyse(model: dict) -> dict | None:
    fin = model.get("final")
    rows = {r["requirement_id"]: r for r in model.get("rankings") or []}
    if not fin or not rows:
        return None
    field = SCORE_FIELD.get(fin["method"])
    order = list(fin["ordered"])
    if not field or any(field not in rows[r] for r in order):
        return None
    scores = {r: rows[r][field] for r in order}
    top = order[:5]
    first, second = (scores[order[0]], scores[order[1]]) if len(order) > 1 else (scores[order[0]], None)
    lead_abs = None if second is None else first - second
    lead_rel = None if not first or second is None else lead_abs / first
    # tie / near-tie groups among the top five (adjacent scores within NEAR_TIE of the higher one)
    groups, cur = [], [order[0]]
    for a, b in zip(order[:6], order[1:6]):
        hi, lo = scores[a], scores[b]
        if hi and (hi - lo) / hi <= NEAR_TIE:
            cur.append(b)
        else:
            groups.append(cur)
            cur = [b]
    groups.append(cur)
    groups = [g for g in groups if len(g) > 1 and g[0] in top]
    # placeholder k and simulated SOC per top DR
    needs = {n["need_id"]: n for n in model.get("needs") or []}
    ph = {n for n, x in needs.items() if is_placeholder_k(x)}
    rel = {}
    for key, s in (model.get("relations") or {}).items():
        a, _, b = key.partition("|")
        rel.setdefault(b, {})[a] = s
    prov = (model.get("soc") or {}).get("rating_provenance") or {}
    marks = []
    for rid in top:
        h_total = sum((needs[u].get("k") or 0) * s for u, s in rel.get(rid, {}).items() if u in needs)
        h_ph = sum((needs[u].get("k") or 0) * s for u, s in rel.get(rid, {}).items() if u in ph)
        sim = sorted(d for d, x in (prov.get(rid) or {}).items() if isinstance(x, dict) and x.get("source") == "simulated")
        marks.append({"requirement_id": rid, "rank": order.index(rid) + 1, "score": scores[rid],
                      "simulated_soc_dimensions": sim,
                      "placeholder_k_share_of_h": (h_ph / h_total) if h_total else None,
                      "placeholder_k_urs": sorted(u for u in rel.get(rid, {}) if u in ph and rel[rid][u] > 0)})
    return {"ref": REF, "method": fin["method"], "score_field": field,
            "lead_rank1_over_rank2": {"absolute": lead_abs, "share_of_rank1": lead_rel},
            "near_tie_groups_in_top": groups, "near_tie_threshold": NEAR_TIE, "top": marks,
            "n_placeholder_k": len(ph), "placeholder_k_urs": sorted(ph),
            "note_zh": ("第一名領先幅度與前五名是否含模擬 SOC／佔位 k 的標示（唯讀；不是新規則，也不改任何分數或名次）。"
                        "領先幅度小、或前五名含模擬／佔位值時，不應把單一第一名當作結論。"),
            "simulated": True}
