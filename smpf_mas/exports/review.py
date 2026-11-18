"""Display helpers for the readability / traceability additions of engine 0.5.2 (round-1 review).

Nothing here computes a score. Ranks of S_j use the pinned calculator's own tie rule; rank differences
are subtractions of stored ranks. The texts describe facts (which ranks, which records) and make no
recommendation. Used by both deliverables (xlsx.py, pdf.py) so they show the same thing.
"""
from __future__ import annotations

from collections import Counter

from .. import scoring

REVIEW_STATE_ZH = {"evidence_traced": "可回溯", "requires_review": "需人工審查",
                   "insufficient_evidence": "證據不足", "unable_to_determine": "無法判定"}
TRACE_CODE_ZH = {
    "TRACE_TEXT_REFERENCES_INACTIVE_ID": "文字引用已排除／不存在的編號",
    "TRACE_DR_EVIDENCE_NOT_FROM_LINKED_UR": "DR 證據不在其對應 UR 的證據中",
    "TRACE_UR_NOT_ADDRESSED": "UR 與所有 DR 關係皆為 0",
    "TRACE_SOC_EVIDENCE_OUTSIDE_CHAIN": "SOC 證據不在 DR 證據鏈上",
}
STATEMENT_SENS = ("補充比較（描述性敏感度分析）：只變動 α（β＝1−α），不更動已核准權重、三種已保存排序、設計團隊方法決策"
                  "與最終排序，不提供任何建議（OD-21）。")


def finding_zh(f: dict) -> str:
    """Chinese one-line description of a trace finding for the deliverables (gate reports keep the English text)."""
    code, ids = f["code"], ", ".join(f.get("evidence_ids") or [])
    if code == "TRACE_TEXT_REFERENCES_INACTIVE_ID":
        return f"文字提及 {', '.join(f.get('refs') or [])}，該編號已排除或不在本案，所述依賴無法追溯"
    if code == "TRACE_DR_EVIDENCE_NOT_FROM_LINKED_UR":
        return f"{len(f.get('evidence_ids') or [])} 筆證據不在其對應 UR 的證據中：{ids}"
    if code == "TRACE_UR_NOT_ADDRESSED":
        return "與所有有效 DR 的關係皆為 0（沒有設計要求回應此需求）"
    if code == "TRACE_SOC_EVIDENCE_OUTSIDE_CHAIN":
        return f"SOC 評估引用 DR 證據鏈（DR 與其對應 UR）以外的證據：{ids}"
    return f.get("message") or code


def findings_text(findings, sep="；") -> str:
    return sep.join(f"{TRACE_CODE_ZH.get(f['code'], f['code'])}｜{finding_zh(f)}" for f in findings) or "—"


def short_title(text: str, n: int = 18) -> str:
    """The label before the first full-width colon of a DR text (e.g. '優先順序建議'), else the first n chars."""
    head = (text or "").split("：", 1)[0]
    return head if 0 < len(head) <= n else (text or "")[:n] + "…"


def dr_label(model, rid: str) -> str:
    """0.6.0 handbook v0.10.7: the DR's core solution name (Excel column B / PDF axis) when the run has one, else
    the short title derived from its text (runs before v0.10.7)."""
    name = (model.get("core_names") or {}).get(rid)
    if name:
        return name
    text = next((r["text"] for r in model["requirements"] if r["requirement_id"] == rid), "")
    return short_title(text)


def soc_ranks(model) -> dict:
    rows = [{"requirement_id": rid, "s": model["soc"]["s"][rid]} for rid in model["dr_ids"]]
    return scoring.calc._ranks(rows, "s")


def ranking_rows(model) -> list[dict]:
    """One row per DR in the order of the team's method (or QFD-only order before a decision)."""
    rk = {r["requirement_id"]: r for r in model["rankings"]}
    text = {r["requirement_id"]: r["text"] for r in model["requirements"]}
    srank = soc_ranks(model)
    fin = model.get("final")
    if fin:
        order = fin["ordered"]
    else:
        order = sorted(model["dr_ids"], key=lambda d: (rk[d]["qfd_only_rank"], d))
    out = []
    for pos, rid in enumerate(order, 1):
        x = rk[rid]
        qo, mr, pr, sr = x["qfd_only_rank"], x["multiplicative_rank"], x["weighted_additive_rank"], srank[rid]
        notes = [f"Q_j 第 {qo} 名、S_j 第 {sr} 名 → M 第 {mr} 名、P 第 {pr} 名"]
        if sr < qo:
            notes.append("S_j 名次優於 Q_j 名次")
        elif sr > qo:
            notes.append("S_j 名次低於 Q_j 名次")
        if x["qfd_normalized"] == 0:
            notes.append("Q_j＝0（本案 h_j 最小值，Min–Max 下端），M_j 必為 0；不表示無必要（03/01 第 12 步）")
        out.append({"position": (fin["rank"][rid] if fin and fin["tied"].get(rid) else pos) if fin else None,
                    "tied": bool(fin and fin["tied"].get(rid)), "requirement_id": rid,
                    "title": dr_label(model, rid), "q": x["qfd_normalized"], "s": x["soc_weighted"],
                    "m": x["step12_multiplicative_joint_strength"], "p": x["step13_weighted_additive_score"],
                    "qfd_only_rank": qo, "soc_rank": sr, "multiplicative_rank": mr, "weighted_additive_rank": pr,
                    "delta_qfd_to_m": qo - mr, "delta_qfd_to_p": qo - pr, "note": "；".join(notes)})
    return out


def top_k_overlap(model, k: int) -> dict:
    """Descriptive overlap of the first k positions between QFD-only and M / P (k is the display size the
    caller chooses; ties at the boundary are counted by rank <= k, so a set can hold more than k DRs)."""
    rk = model["rankings"]
    sets = {name: {r["requirement_id"] for r in rk if r[field] <= k}
            for name, field in (("qfd_only", "qfd_only_rank"), ("m", "multiplicative_rank"),
                                ("p", "weighted_additive_rank"))}
    return {"k": k, "qfd_only": sorted(sets["qfd_only"]), "m": sorted(sets["m"]), "p": sorted(sets["p"]),
            "qfd_only_and_m": len(sets["qfd_only"] & sets["m"]), "qfd_only_and_p": len(sets["qfd_only"] & sets["p"]),
            "m_and_p": len(sets["m"] & sets["p"])}


def _by_subject(model) -> dict:
    out = {}
    for f in model["trace"]["findings"]:
        out.setdefault(f["subject"], []).append(f)
    return out


def dr_trace_rows(model) -> list[dict]:
    fs = _by_subject(model)
    rk = {r["requirement_id"]: r for r in model["rankings"]}
    k = {n["need_id"]: n["k"] for n in model["needs"]}
    ev = {e["evidence_id"]: e for e in model["evidence"]}
    out = []
    for r in model["requirements"]:
        rid = r["requirement_id"]
        own = fs.get(rid, [])
        links = [f"{n}（k={k.get(n)}，r={model['relations'].get(f'{n}|{rid}')}）" for n in r["linked_need_ids"]]
        a = model["soc"]["assessments"].get(rid, {})
        state = "requires_review" if own else "evidence_traced"
        if a.get("status") == "abstain":
            state = "insufficient_evidence"
        out.append({"requirement_id": rid, "text": r["text"], "links": links,
                    "evidence_ids": r["evidence_ids"],
                    "inference_evidence": [e for e in r["evidence_ids"] if e in ev and not ev[e]["primary_user_evidence"]],
                    "participants": model["trace"]["requirement_participants"].get(rid, []),
                    "mandatory": r["mandatory"], "soc_ratings": model["soc"]["ratings"].get(rid),
                    "soc_evidence_ids": a.get("evidence_ids") or [], "soc_rationale": a.get("system_level_rationale"),
                    "q": rk[rid]["qfd_normalized"], "s": rk[rid]["soc_weighted"],
                    "qfd_only_rank": rk[rid]["qfd_only_rank"], "multiplicative_rank": rk[rid]["multiplicative_rank"],
                    "weighted_additive_rank": rk[rid]["weighted_additive_rank"],
                    "final_position": ((model.get("final") or {}).get("position") or {}).get(rid),
                    "review_state": state, "findings": own})
    return out


def ur_trace_rows(model) -> list[dict]:
    fs = _by_subject(model)
    drs = model["dr_ids"]
    out = []
    for n in model["needs"]:
        nid = n["need_id"]
        rel = {d: model["relations"].get(f"{nid}|{d}") for d in drs}
        pos = sorted((d for d in drs if (rel[d] or 0) > 0), key=lambda d: (-rel[d], d))
        own = fs.get(nid, [])
        out.append({"need_id": nid, "text": n["text"], "level": n["experience_level"], "category": n["design_category"],
                    "evidence_ids": n["evidence_ids"],
                    "participants": model["trace"]["need_participants"].get(nid, []),
                    "k": n["k"], "k_score_source": n.get("k_score_source"), "k_review_status": n.get("k_review_status"),
                    "k_rationale": n.get("k_rationale"),
                    "responding_drs": [f"{d}({rel[d]})" for d in pos], "max_strength": max([rel[d] or 0 for d in drs] or [0]),
                    "review_state": "requires_review" if own else "evidence_traced", "findings": own})
    return out


def roof_summary(model) -> dict:
    n = len(model["dr_ids"])
    total = n * (n - 1) // 2
    assessed = [r for r in model["roof"] if r.get("correlation") is not None]
    return {"pairs": total, "assessed": len(assessed), "unassessed": total - len(assessed),
            "by_correlation": dict(Counter(r["correlation"] for r in assessed)),
            "needs_review": sum(1 for r in assessed if r.get("status") == "needs_review")}
