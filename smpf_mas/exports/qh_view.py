"""Display helpers shared by the integrated quality house of SMPF_Quality_House.pdf and SMPF_Results.xlsx (engine 0.37.0).

Output formatting only (researcher instruction 2026-12-15, "智慧冷氣A組最終修訂與驗收" item 2): nothing here computes, rounds
or stores a number that feeds a calculation. Every function reads the already built export model and returns text or
small structures; the stored values keep full precision.
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from .model import CATEGORY_ZH, LEVEL_ZH

# researcher-facing reason labels for the isolation / exclusion codes of the R-A2 handover (names only; no new rule)
CODE_ZH = {
    "SAFEGUARD_UNCLEAR": "強制安全項目的防護措施不清楚",
    "SAFEGUARD_INADEQUATE": "強制安全項目的防護措施不足",
    "EVIDENCE_DOES_NOT_SUPPORT": "證據不支持該項文字",
    "UNSUPPORTED_NEED": "沒有證據支持的需求",
    "RESEARCHER_INFERENCE_AS_USER_VOICE": "把研究者推論當成使用者原話",
}
TRIGGER_ZH = {"BUDGET": "自我修訂輪數用盡仍未解決", "T02": "證據不支持（T2）"}
ISO_GREY = (0.78, 0.78, 0.78)  # PDF fill of an isolated / excluded item (0-1 RGB)
ISO_GREY_HEX = "BFBFBF"  # the same grey in the workbook


def fmt1(v) -> str:
    """One decimal place, round-half-up on the decimal text; None -> '—'. Display only."""
    if v is None or isinstance(v, bool):
        return "—" if v is None else str(v)
    try:
        return str(Decimal(str(float(v))).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))
    except (ValueError, ArithmeticError):
        return str(v)


def weight_text(w) -> str:
    """A weight as 1/3 (or 2/3) when it is that fraction, else two decimals."""
    try:
        x = float(w)
    except (TypeError, ValueError):
        return str(w)
    for num, den in ((1, 3), (2, 3)):
        if abs(x - num / den) < 1e-9:
            return f"{num}/{den}"
    return f"{x:.2f}"


def _num(rid) -> int:
    digits = "".join(ch for ch in str(rid) if ch.isdigit())
    return int(digits) if digits else 0


def release_of(m: dict) -> dict:
    return ((m.get("r3") or {}).get("release")) or {}


def isolated_ids(m: dict) -> dict:
    """{'ur': {id: reason}, 'dr': {id: reason}}: items kept in the analysis record but outside the calculation."""
    rel = release_of(m)
    lims = rel.get("a_handover_limitations") or []
    iso = {x.get("id"): x for x in rel.get("a_handover_isolated") or []}
    out = {"ur": {}, "dr": {}}
    for x in rel.get("a_handover_excluded") or []:
        rid = x.get("id")
        if not rid:
            continue
        stage = "dr" if x.get("stage") == "stage2" or str(rid).startswith("DR") else "ur"
        codes = list((iso.get(rid) or {}).get("codes") or [])
        tier = None
        if not codes:
            for lim in lims:
                if lim.get("subject") == rid and lim.get("tier") in ("T1", "T2", "T3", "T4", "T5"):
                    codes.append(lim.get("code"))
                    tier = lim.get("tier")
        if rid in iso and tier is None:
            for lim in lims:
                if lim.get("subject") == rid and lim.get("code") in codes:
                    tier = lim.get("tier")
                    break
        why = "；".join(CODE_ZH.get(c, str(c)) + (f"（{c}" + (f"，{tier}" if tier else "") + "）") for c in codes)
        trig = TRIGGER_ZH.get(x.get("trigger"), x.get("trigger"))
        kind = "隔離" if rid in iso else "排除"
        out[stage][rid] = f"{kind}：{why or '見分析紀錄'}" + (f"；{trig}" if trig else "") + "；不進有效計算，不以 0 分代替"
    for rid, x in iso.items():  # an isolated item that is not in the excluded list still stays outside the calculation
        stage = "dr" if x.get("stage") == "stage2" or str(rid).startswith("DR") else "ur"
        if rid not in out[stage]:
            codes = list(x.get("codes") or [])
            out[stage][rid] = ("隔離：" + "；".join(CODE_ZH.get(c, str(c)) for c in codes)
                               + "；不進有效計算，不以 0 分代替")
    return out


def counts(m: dict) -> dict:
    """Original item counts vs the items that enter the calculation."""
    iso = isolated_ids(m)
    ur_raw = len(m["needs"])
    ur_valid = len([u for u in m["needs"] if u["need_id"] not in iso["ur"]])
    dr_valid = len(m["dr_ids"])
    dr_raw = dr_valid + len([d for d in iso["dr"] if d not in set(m["dr_ids"])])
    return {"ur_raw": ur_raw, "ur_valid": ur_valid, "dr_raw": dr_raw, "dr_valid": dr_valid}


def display_dr_ids(m: dict) -> list:
    """The valid DR ids plus the isolated / excluded DR ids, in ID order (the grey columns keep their place)."""
    extra = [d for d in isolated_ids(m)["dr"] if d not in set(m["dr_ids"])]
    return sorted(list(m["dr_ids"]) + extra, key=lambda d: (_num(d), str(d)))


def dr_core_name(m: dict, rid: str) -> str:
    names = m.get("core_names") or {}
    if names.get(rid):
        return names[rid]
    for r in m.get("_stage2_requirements_all") or []:
        if isinstance(r, dict) and r.get("requirement_id") == rid:
            return ((r.get("details") or {}).get("core_name") or r.get("core_name") or "")
    return ""


def class_text(u: dict) -> str:
    """Two-layer classification of one UR: experience level / design aspect (+ the secondary ones, if any)."""
    def lv(x):
        return f"{LEVEL_ZH[x]}層" if x in LEVEL_ZH else str(x)
    main = f"{lv(u.get('experience_level')) if u.get('experience_level') else '—'}／" \
           f"{CATEGORY_ZH.get(u.get('design_category'), u.get('design_category') or '—')}"
    sec = [lv(x) for x in u.get("secondary_levels") or []] + \
          [CATEGORY_ZH.get(x, x) for x in u.get("secondary_categories") or []]
    return main + (f"（次：{'、'.join(sec)}）" if sec else "")


def rating_basis(m: dict) -> list:
    """The lines that say what Step 5 / Step 10 are (a five-user mean) and whether the ratings are simulated or formal."""
    r3 = m.get("r3") or {}
    rt = r3.get("ratings") or {}
    if not rt.get("independent_mean"):
        return []

    def n_of(agg):
        ns = {v.get("n_expected") for v in (agg or {}).values() if isinstance(v, dict) and v.get("n_expected")}
        return max(ns) if ns else None
    n5, n10 = n_of(rt.get("step5_aggregation")), n_of(rt.get("step10_aggregation"))

    def lab(step, n, sim):
        who = f"{n} 位使用者" if n else "使用者"
        return (f"{step}＝{who}獨立評分的平均" + ("（模擬評分）" if sim else "（正式評分）"))
    s5 = bool((rt.get("step5") or {}).get("simulated"))
    s10 = bool((rt.get("step10") or {}).get("simulated"))
    lines = [lab("Step 5 使用者需求重要度 k", n5, s5) + "；" + lab("Step 10 SOC 三構面", n10, s10)]
    if s5 or s10:
        lines.append("評分性質：SIMULATED 模擬評分，僅供流程測試，不是真人使用者的正式評分，不得用於方法比較或對外結論")
    else:
        lines.append("評分性質：正式評分（真人使用者獨立評分）")
    lines.append("顯示格式：需求重要度與 SOC 三構面平均評分顯示至小數點後一位；內部計算與封存資料保留完整精度")
    return lines


def banner_lines(m: dict) -> list:
    """All the notes printed under the quality-house title (rating basis, item counts, grey-item reasons)."""
    if not m.get("r3"):  # earlier layouts keep their page unchanged
        return []
    lines = list(rating_basis(m))
    iso = isolated_ids(m)
    c = counts(m)
    if iso["ur"] or iso["dr"] or c["ur_raw"] != c["ur_valid"] or c["dr_raw"] != c["dr_valid"]:
        lines.append(f"原始項目數：UR {c['ur_raw']}、DR {c['dr_raw']}｜有效計算項目數：UR {c['ur_valid']}、DR {c['dr_valid']}"
                     "｜灰底＝隔離或排除項目：保留在分析紀錄，不進計算與排序，缺值不以 0 分取代")
        for rid, why in sorted({**iso["ur"], **iso["dr"]}.items(), key=lambda kv: (kv[0][:2], _num(kv[0]))):
            lines.append(f"{rid}　{why}")
    else:
        lines.append(f"項目數：UR {c['ur_raw']}、DR {c['dr_raw']}（原始項目數與有效計算項目數相同）")
    return lines


def main_ranking_note() -> str:
    return "主要排序＝乘法式聯合 M_j＝Q_j×S_j（QFD×SOC）；加權加法式 P_j 僅為補充敏感度分析，不是主要排序"
