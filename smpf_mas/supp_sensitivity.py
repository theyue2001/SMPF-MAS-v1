"""Supplementary sensitivity checks (CSI-0.1 P2-2 / P2-3, engine 0.8.0). Read-only, descriptive.

Three checks over the values a run already approved; every number is produced by the pinned calculator
(`scoring.minmax_qfd`, `scoring.integrate`, `scoring.qfd_only_ranks`). Nothing is written to the run, no approved
weight, method, ranking or final order changes, and nothing here is a recommendation or a quality threshold.

  normalization    which DRs hold min(h) and max(h) of the active set D (Min–Max anchors) and which DRs therefore
                   get Q = 0 or Q = 1; a relative zero (Q_j = 0, M_j = 0) means "lowest in this case's active set",
                   never "no value" (03/01 §12).
  dr_set           leave-one-out over D: remove one DR, renormalise Q over the rest, recompute M and P at the approved
                   weights; report the rank agreement (Kendall tau-b) and the largest rank shift of the remaining DRs.
                   Optionally the QFD-only order with the excluded DRs put back (when their cells are all assessed).
  weighted_additive  P ranks at an EXPLICIT list of alpha values (beta = 1 - alpha); no default grid (OD-21).
"""
from __future__ import annotations

from . import scoring
from .sensitivity import SensitivityError, validate_alphas  # noqa: F401  (explicit alpha lists only; OD-21)
from .ur_sensitivity import kendall_tau_b

ANALYSIS = "supplementary_sensitivity_csi_0.1"
STATEMENT_ZH = ("補充性敏感度檢查（描述性）：只以釘選的計算函式重算，不改變已核准的權重、方法、三種排序與最終排序，"
                "不提供建議，也不設任何門檻。")
RELATIVE_ZERO_ZH = ("Min–Max 的 0 是相對值：Q_j＝0 表示該 DR 的 h_j 是本案有效 DR 集合中最低者，"
                    "M_j＝Q_j×S_j 因而也是 0；不代表該設計要求沒有價值或沒有心理支持。")


def _ranks(rows: list, field: str) -> dict:
    return {r["requirement_id"]: r[field] for r in rows}


def normalization(h: dict, q: dict, s: dict | None = None) -> dict:
    lo, hi = min(h.values()), max(h.values())
    zero_q = sorted(x for x, v in q.items() if v == 0)
    zero_m = sorted(x for x in q if s and s.get(x) is not None and q[x] * s[x] == 0)
    return {"h_min": lo, "h_max": hi, "min_anchor": sorted(x for x, v in h.items() if v == lo),
            "max_anchor": sorted(x for x, v in h.items() if v == hi), "q_zero": zero_q, "q_one": sorted(
                x for x, v in q.items() if v == 1), "m_zero": zero_m, "note": RELATIVE_ZERO_ZH}


def leave_one_out(h: dict, s: dict, weights: dict) -> dict:
    """Remove each DR in turn; Min–Max over the rest; M and P ranks of the remaining DRs vs the full set."""
    full_q = scoring.minmax_qfd(h)
    full = scoring.integrate(full_q, s, weights)
    fm, fp = _ranks(full, "multiplicative_rank"), _ranks(full, "weighted_additive_rank")
    out = []
    for drop in sorted(h):
        rest = {k: v for k, v in h.items() if k != drop}
        if len(rest) < 2:
            continue
        try:
            q = scoring.minmax_qfd(rest)
        except ValueError as exc:
            out.append({"removed": drop, "status": f"minmax_undefined: {exc}"})
            continue
        rows = scoring.integrate(q, {k: s[k] for k in rest}, weights)
        m, p = _ranks(rows, "multiplicative_rank"), _ranks(rows, "weighted_additive_rank")
        base_m = {k: v for k, v in fm.items() if k in m}
        base_p = {k: v for k, v in fp.items() if k in p}
        # ranks of the remaining DRs re-based to the reduced set before comparing
        base_m = _rebase(base_m)
        base_p = _rebase(base_p)
        out.append({"removed": drop, "status": "ok",
                    "anchor_removed": drop in {x for x, v in h.items() if v in (min(h.values()), max(h.values()))},
                    "q_changed": sorted(k for k in q if abs(q[k] - full_q[k]) > 1e-12),
                    "tau_b_m": kendall_tau_b(base_m, m), "max_shift_m": max(abs(base_m[k] - m[k]) for k in m),
                    "tau_b_p": kendall_tau_b(base_p, p), "max_shift_p": max(abs(base_p[k] - p[k]) for k in p)})
    return {"items": out, "note": "同一份已核准的 h、S 與權重；只移除一個 DR 後重新 Min–Max，比較其餘 DR 的名次一致性"}


def _rebase(ranks: dict) -> dict:
    """Competition ranks (1, 1, 3, …) recomputed after some ids were removed."""
    vals = sorted(ranks.values())
    return {k: 1 + sum(1 for x in vals if x < v) for k, v in ranks.items()}


def weighted_additive(q: dict, s: dict, alphas, approved: dict) -> dict:
    alphas = validate_alphas(alphas)
    base = _ranks(scoring.integrate(q, s, approved), "weighted_additive_rank")
    per = []
    for a in alphas:
        r = _ranks(scoring.integrate(q, s, {"alpha": a, "beta": 1.0 - a}), "weighted_additive_rank")
        per.append({"alpha": a, "beta": 1.0 - a, "ranks": r, "tau_b_vs_approved": kendall_tau_b(base, r),
                    "same_order_as_approved": r == base})
    return {"approved": approved, "per_alpha": per}


def full_set_qfd(k: dict, requirements: list, active_ids: list) -> dict | None:
    """QFD-only order with the excluded DRs put back, when every cell of every DR is assessed (else None)."""
    ids = [r["requirement_id"] for r in requirements]
    rel = {}
    for r in requirements:
        for x in r.get("relations") or []:
            if x.get("need_id") in k and isinstance(x.get("strength"), int):
                rel[(x["need_id"], r["requirement_id"])] = x["strength"]
    if set(ids) == set(active_ids) or any((n, d) not in rel for n in k for d in ids):
        return None
    try:
        h = scoring.qfd_importance(k, ids, rel)
        q = scoring.minmax_qfd(h)
    except ValueError:
        return None
    ranks = scoring.qfd_only_ranks(q)
    return {"h": h, "q": q, "qfd_only_rank": ranks, "readded": sorted(set(ids) - set(active_ids))}


def analyse(model: dict, alphas=None, stage2_requirements: list | None = None) -> dict:
    """Engine 0.31.0: decimal-input derivation of the pinned calculator (independent-mean k); identical on integers."""
    with scoring.decimal_inputs(True):
        return _analyse(model, alphas, stage2_requirements)


def _analyse(model: dict, alphas=None, stage2_requirements: list | None = None) -> dict:
    """All checks for an export model (exports/model.collect). `alphas` None = the alpha part is not run."""
    h, q, s = model["h"], model["q"], model["soc"]["s"]
    weights = model["integration_weights"]
    out = {"analysis": ANALYSIS, "statement_zh": STATEMENT_ZH, "official_deliverable_value_changed": False,
           "normalization": normalization(h, q, s), "dr_set": leave_one_out(h, s, weights),
           "weighted_additive": weighted_additive(q, s, alphas, weights) if alphas is not None else None,
           "full_set_qfd": None}
    if stage2_requirements:
        k = {u["need_id"]: u["k"] for u in model["needs"] if u.get("k") is not None}
        out["full_set_qfd"] = full_set_qfd(k, stage2_requirements, model["dr_ids"])
    return out
