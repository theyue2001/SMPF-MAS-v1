"""G4 robustness analyses (engine 0.10.0, handbook v0.10.8, RD-V0108-20261121). Read-only and descriptive.

Every number comes from the pinned calculator (`scoring.qfd_importance`, `minmax_qfd`, `soc_weighted`, `integrate`).
Nothing here changes an approved rating, relation, weight, formula, ranking, method decision or final order; nothing
is a recommendation, and no result of these analyses is a quality threshold. M (Step 12) stays the primary joint
ranking and P (Step 13) the sensitivity analysis.

  normalization      Min–Max (approved) against two alternative scalings used ONLY as a robustness probe:
                     max-scaling h/h_max and rank-percentile; M ranks under each, Kendall tau-b / Spearman rho and
                     top-k overlap against the approved M ranking
  alpha_beta         P ranks at the explicit alpha list of the run config (no default grid, OD-21)
  k / r / soc        one-step perturbations: each k_i ± 1 (inside 1-5), each positive r_ij to its neighbouring levels
                     on 0/1/3/5/7/9, each SOC rating ± 1 (inside 1-7); the largest M rank shift and the top-k overlap per
                     perturbation; the perturbations that move the top-k set are listed
  agreement          Kendall tau-b, Spearman rho and top-k overlap between QFD-only, M and P
  high_qfd_low_soc   DRs in the top third of Q but the bottom third of S within this case (a relative, descriptive flag
                     for the design team's attention: the multiplication lowers them on purpose)
  relative_zero      what Q_j = 0, S_j = 0 and M_j = 0 mean (relative to this case's active set; never "no value")
"""
from __future__ import annotations

import math

from . import scoring
from .ur_sensitivity import kendall_tau_b

STATEMENT_ZH = ("穩健性分析（描述性）：只以釘選的計算函式重算，不改變任何已核准的評分、關係、權重、公式、三種排序、"
                "設計團隊方法決策或最終排序；不構成建議，也不設任何門檻。乘法 M 仍為主要聯合排序，加權加法 P 為敏感度分析。")
RELATIVE_ZERO_ZH = ("相對零值：Q_j＝0 表示 h_j 是本案有效 DR 集合中最低者（不是沒有價值）；S_j＝0 表示三個 SOC 構面皆評為 1；"
                    "M_j＝Q_j×S_j，只要 Q_j 或 S_j 為 0 即為 0。Min–Max 只在同一案例的有效 DR 集合內有意義。")
LEVELS = (0, 1, 3, 5, 7, 9)


def _ranks(values: dict) -> dict:
    rows = [{"requirement_id": k, "v": v} for k, v in values.items()]
    return scoring.calc._ranks(rows, "v")  # the calculator's own competition-rank and tie rule


def spearman_rho(a: dict, b: dict) -> float | None:
    keys = sorted(set(a) & set(b))
    n = len(keys)
    if n < 2:
        return None
    ma, mb = sum(a[k] for k in keys) / n, sum(b[k] for k in keys) / n
    num = sum((a[k] - ma) * (b[k] - mb) for k in keys)
    den = math.sqrt(sum((a[k] - ma) ** 2 for k in keys) * sum((b[k] - mb) ** 2 for k in keys))
    return None if den == 0 else num / den


def top_k(ranks: dict, k: int) -> set:
    return {x for x, r in ranks.items() if r <= k}


def overlap(a: dict, b: dict, k: int) -> dict:
    ta, tb = top_k(a, k), top_k(b, k)
    return {"k": k, "overlap": len(ta & tb), "a_size": len(ta), "b_size": len(tb),
            "jaccard": (len(ta & tb) / len(ta | tb)) if ta | tb else None}


def _ks(n: int) -> list:
    return sorted({k for k in (3, 5, 10) if k < n} | ({n // 3} if n >= 6 else set())) or [max(1, n // 2)]


def agreement(a: dict, b: dict, ks) -> dict:
    return {"kendall_tau_b": kendall_tau_b(a, b), "spearman_rho": spearman_rho(a, b),
            "top_k": [overlap(a, b, k) for k in ks]}


def _m_ranks(q: dict, s: dict, weights: dict) -> dict:
    rows = scoring.integrate(q, s, weights)
    return {r["requirement_id"]: r["multiplicative_rank"] for r in rows}


def normalization(h: dict, s: dict, weights: dict, base_m: dict, ks) -> dict:
    out = {"approved": "min_max", "alternatives": []}
    hmax = max(h.values())
    alts = {}
    if hmax > 0:
        alts["max_scaling"] = {k: v / hmax for k, v in h.items()}
    hr = _ranks(h)
    n = len(h)
    if n > 1:
        alts["rank_percentile"] = {k: (n - hr[k]) / (n - 1) for k in h}
    for name, q in alts.items():
        m = _m_ranks(q, s, weights)
        out["alternatives"].append({"normalization": name, "m_ranks": m, **agreement(base_m, m, ks),
                                    "max_rank_shift": max(abs(base_m[k] - m[k]) for k in m)})
    out["note"] = "alternative scalings are robustness probes only; the approved normalization stays Min–Max"
    return out


def anchor_removal(h: dict, s: dict, weights: dict, base_m: dict, ks) -> dict:
    """Engine 0.11.0 (v0.10.9-dev), diagnostic only: Min-Max is anchored on the DRs with the lowest and the highest h_j.
    Remove the min anchor(s), the max anchor(s), or both from the normalisation set, renormalise the remaining DRs with
    the same Min-Max formula and compare their M ranking with the approved ranking restricted to the same DRs. Nothing
    replaces the approved normalisation; the removed DRs keep their approved values."""
    if len(h) < 4:
        return {"scenarios": [], "note": "too few DRs for an anchor-removal probe"}
    hmin, hmax = min(h.values()), max(h.values())
    mins = sorted(k for k, v in h.items() if v == hmin)
    maxs = sorted(k for k, v in h.items() if v == hmax)
    out = []
    for name, drop in (("drop_min_anchor", mins), ("drop_max_anchor", maxs), ("drop_both_anchors", mins + maxs)):
        keep = {k: v for k, v in h.items() if k not in drop}
        if len(keep) < 2 or len(set(keep.values())) < 2:
            out.append({"scenario": name, "removed": drop, "status": "undefined (remaining h_j all equal)"})
            continue
        q2 = scoring.minmax_qfd(keep)
        m2 = _m_ranks(q2, {k: s[k] for k in keep}, weights)
        base_sub = _ranks({k: -base_m[k] for k in keep})  # approved order restricted to the remaining DRs
        ks2 = [k for k in ks if k < len(keep)] or [max(1, len(keep) // 2)]
        out.append({"scenario": name, "removed": drop, "remaining": len(keep), "m_ranks": m2,
                    **agreement(base_sub, m2, ks2), "max_rank_shift": max(abs(base_sub[k] - m2[k]) for k in m2)})
    return {"anchors": {"h_min": hmin, "min_drs": mins, "h_max": hmax, "max_drs": maxs}, "scenarios": out,
            "note": "diagnostic only; the approved Min-Max over the full active DR set is unchanged"}


def zero_q_notes(h: dict, q: dict, s: dict) -> list:
    """Every DR whose Q_j is the relative zero of this case, with what that does and does not mean."""
    hmin = min(h.values()) if h else None
    return [{"requirement_id": x, "h": h[x], "q": q[x], "s": s.get(x),
             "note_zh": (f"{x} 的 h_j＝{h[x]} 是本案有效 DR 集合的最低值（Min–Max 下錨點），所以 Q_j＝0、M_j＝Q_j×S_j＝0（不論 S_j）。"
                         "這只表示在本案 UR 重要度與關係值下相對最低，不代表此 DR 沒有設計價值；"
                         "若它有強制設計審查或衝突，仍須照常處理。P_j＝αQ_j＋βS_j 仍保留其 S_j 的資訊。")}
            for x in sorted(q) if q[x] == 0 and h[x] == hmin]


def alpha_beta(q: dict, s: dict, alphas, approved: dict, ks) -> dict | None:
    if not alphas:
        return None
    base = {r["requirement_id"]: r["weighted_additive_rank"] for r in scoring.integrate(q, s, approved)}
    out = []
    for a in alphas:
        w = {"alpha": float(a), "beta": 1.0 - float(a)}
        p = {r["requirement_id"]: r["weighted_additive_rank"] for r in scoring.integrate(q, s, w)}
        out.append({"alpha": w["alpha"], "beta": w["beta"], "p_ranks": p, **agreement(base, p, ks)})
    return {"approved": approved, "scenarios": out, "note": "explicit alpha list of the run config; no default grid"}


def _shift(base: dict, new: dict, ks) -> dict:
    return {"max_rank_shift": max(abs(base[k] - new.get(k, base[k])) for k in base),
            "kendall_tau_b": kendall_tau_b(base, new),
            "top_k_changed": [k for k in ks if top_k(base, k) != top_k(new, k)]}


def _recompute_m(k: dict, rel: dict, ids: list, s: dict, weights: dict):
    try:
        h = scoring.qfd_importance(k, ids, rel)
        q = scoring.minmax_qfd(h)
    except ValueError as exc:
        return None, str(exc)
    return _m_ranks(q, s, weights), None


def k_sensitivity(k: dict, rel: dict, ids: list, s: dict, weights: dict, base_m: dict, ks) -> list:
    out = []
    for nid in sorted(k):
        for step in (-1, 1):
            v = k[nid] + step
            if not 1 <= v <= 5:
                continue
            m, err = _recompute_m(dict(k, **{nid: v}), rel, ids, s, weights)
            out.append({"need_id": nid, "k_from": k[nid], "k_to": v,
                        **(_shift(base_m, m, ks) if m else {"status": f"undefined: {err}"})})
    return out


def r_sensitivity(k: dict, rel: dict, ids: list, s: dict, weights: dict, base_m: dict, ks) -> list:
    out = []
    for (nid, rid), v in sorted(rel.items()):
        if v == 0:
            continue  # an assessed zero is a judgement of no positive relation; perturbing it would invent a link
        i = LEVELS.index(v)
        for j in (i - 1, i + 1):
            if not 0 <= j < len(LEVELS) or LEVELS[j] == 0:
                continue
            rel2 = dict(rel)
            rel2[(nid, rid)] = LEVELS[j]
            m, err = _recompute_m(k, rel2, ids, s, weights)
            out.append({"requirement_id": rid, "need_id": nid, "r_from": v, "r_to": LEVELS[j],
                        **(_shift(base_m, m, ks) if m else {"status": f"undefined: {err}"})})
    return out


def soc_sensitivity(q: dict, ratings: dict, soc_w: dict, weights: dict, base_m: dict, ks) -> list:
    out = []
    for rid in sorted(ratings):
        for d in scoring.SOC_DIMS:
            for step in (-1, 1):
                v = ratings[rid][d] + step
                if not 1 <= v <= 7:
                    continue
                r2 = {x: dict(y) for x, y in ratings.items()}
                r2[rid][d] = v
                s2 = scoring.soc_weighted(r2, soc_w)
                m = _m_ranks(q, s2, weights)
                out.append({"requirement_id": rid, "dimension": d, "x_from": ratings[rid][d], "x_to": v,
                            **_shift(base_m, m, ks)})
    return out


def high_qfd_low_soc(q: dict, s: dict) -> list:
    n = len(q)
    if n < 3:
        return []
    qr, sr = _ranks(q), _ranks(s)
    third = n / 3
    return [{"requirement_id": x, "q": q[x], "s": s[x], "q_rank": qr[x], "s_rank": sr[x]}
            for x in sorted(q) if qr[x] <= third and sr[x] > n - third]


def _summary(items: list, ks) -> dict:
    valid = [x for x in items if "max_rank_shift" in x]
    return {"perturbations": len(items), "max_rank_shift": max((x["max_rank_shift"] for x in valid), default=None),
            "moving_top_k": [x for x in valid if x["top_k_changed"]][:30],
            "min_kendall_tau_b": min((x["kendall_tau_b"] for x in valid if x["kendall_tau_b"] is not None), default=None)}


def analyse(calc2: dict, calc3: dict, pri: dict, alphas=None, simulated_drs=()) -> dict:
    """The analyses use the decimal-input derivation of the pinned calculator (engine 0.31.0): a perturbation of an
    independent-mean k or SOC value (k +/- 1) is a number, not an integer. On integer inputs it is the pinned calculator."""
    with scoring.decimal_inputs(True):
        return _analyse(calc2, calc3, pri, alphas, simulated_drs)


def _analyse(calc2: dict, calc3: dict, pri: dict, alphas=None, simulated_drs=()) -> dict:
    """Every robustness check for one computed G4 basis. `simulated_drs`: DRs whose S rests on a simulated value
    (labelled in the output; never treated as a result)."""
    k = {r["need_id"]: r["score"] for r in calc2.get("importance_used") or []}
    rel = {(x["need_id"], x["requirement_id"]): x["strength"] for x in calc2.get("relations_used") or []}
    ids = list(calc2["active_requirement_ids"])
    h, q, s = calc2["h"], calc2["q"], calc3["s"]
    weights = pri["integration_weights"]
    rows = {r["requirement_id"]: r for r in pri["requirements"]}
    base_m = {x: rows[x]["multiplicative_rank"] for x in rows}
    base_p = {x: rows[x]["weighted_additive_rank"] for x in rows}
    base_q = {x: rows[x]["qfd_only_rank"] for x in rows}
    ks = _ks(len(rows))
    k_items = k_sensitivity(k, rel, ids, s, weights, base_m, ks)
    r_items = r_sensitivity(k, rel, ids, s, weights, base_m, ks)
    soc_items = soc_sensitivity(q, calc3["ratings"], calc3["weights"], weights, base_m, ks)
    return {"analysis": "g4_robustness_v0.10.8", "statement_zh": STATEMENT_ZH, "changes_nothing": True,
            "primary_ranking": "multiplicative_step12", "sensitivity_ranking": "weighted_additive_step13",
            "top_k_levels": ks,
            "agreement": {"qfd_only_vs_m": agreement(base_q, base_m, ks), "qfd_only_vs_p": agreement(base_q, base_p, ks),
                          "m_vs_p": agreement(base_m, base_p, ks)},
            "normalization": normalization(h, s, weights, base_m, ks),
            "anchor_removal": anchor_removal(h, s, weights, base_m, ks),
            "zero_q_notes": zero_q_notes(h, q, s),
            "alpha_beta": alpha_beta(q, s, alphas, weights, ks),
            "k_sensitivity": {"summary": _summary(k_items, ks), "items": k_items},
            "r_sensitivity": {"summary": _summary(r_items, ks), "items": r_items},
            "soc_sensitivity": {"summary": _summary(soc_items, ks), "items": soc_items},
            "high_qfd_low_soc": high_qfd_low_soc(q, s),
            "relative_zero": {"q_zero": sorted(x for x, v in q.items() if v == 0),
                              "s_zero": sorted(x for x, v in s.items() if v == 0),
                              "m_zero": sorted(x for x in rows if rows[x]["step12_multiplicative_joint_strength"] == 0),
                              "note_zh": RELATIVE_ZERO_ZH},
            "simulated_drs": sorted(simulated_drs)}
