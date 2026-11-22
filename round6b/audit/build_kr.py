from b6_common import *
ET_ZH = {"states_consequence": "陳述了未滿足後果", "states_minor_preference": "明確表示次要偏好", "only_current_strength": "只有現有優點", "only_future_wish": "只有未來願望",
         "conflicting": "證據互相衝突", "no_information": "沒有可判斷重要度的資訊"}
CONF = {"high": "高", "medium": "中", "low": "低"}
kcur = {n: (u["k"], u["k_source"]) for n, u in UR.items()}
ph_single = SCEN_OLD["placeholder_single_null"]; grid_k = SCEN_OLD["grid"]["k_UR26"]
a6 = {x["need_id"]: x for x in A6["k_audit"]}
rows = []
for it in K6["items"]:
    n = it["need_id"]; cur, src = kcur[n]
    prov = "研究者佔位規則（非證據判斷）" if src == "researcher_rule_placeholder" else "證據導出（AI 候選經研究者審查接受）"
    uc = it.get("unmet_consequence") or {}
    cons = "；".join(f"{lab}：{uc.get(key)}" for key, lab in (("task", "任務"), ("burden", "負擔"), ("psychological_support", "心理支持")) if uc.get(key)) or "三面皆無陳述"
    r6 = a6[n]["proposed_k"]
    if n == "UR26": imp = "UR26 的 k 設為 2 或不提供都使第 1 名由 DR17 變 DR18；維持 3 不變（診斷）"
    elif n in ph_single: imp = "單獨改為不提供：第 1 名仍 DR17；集體 15 項才造成排名移動（見敏感度報告）"
    else: imp = "—"
    need_dec = "是" if (it["proposed_k"] is None and src == "researcher_rule_placeholder") or n in ("UR26", "UR30") else "否"
    rows.append([n, UR[n]["text"], "；".join(quote(e) for e in UR[n]["evidence_ids"]), f"{cur}（{prov}）", ET_ZH[it["evidence_type"]],
                 "不提供（棄權）" if it["proposed_k"] is None else it["proposed_k"], CONF[it["confidence"]], cons, it["reasoning"],
                 "不提供" if r6 is None else r6, "一致" if r6 == it["proposed_k"] else "不一致", imp, it.get("what_would_change_it") or "—",
                 it.get("supplementary_question") or "—", need_dec])
KROWS = rows
KH = ["UR", "需求", "原始證據與受訪者（逐字）", "現行 k（來源）", "證據性質（獨立判斷）", "獨立建議 k", "信心", "未滿足後果（任務／負擔／心理支持）", "理由", "第六輪原提案", "兩次評估", "對排名的影響", "什麼證據會改變它", "建議補訪題", "需研究者決定"]
# r cells
def r6_alt(d, u):
    for x in C6["nonzero_review"]:
        if x["requirement_id"] == d and x["need_id"] == u: return x
infl = {(x["cell"], x["from"], x["to"]): x for x in SENS["r_influential"]}
RROWS = []
for c in R6B["cells"]:
    d, u = c["requirement_id"], c["need_id"]; cell = f"{d}×{u}"; cur = c["current"]; a = r6_alt(d, u) or {}
    r6alt = {("DR17", "UR26"): 3, ("DR17", "UR14"): 7, ("DR32", "UR13"): 0}.get((d, u), a.get("alternative_strength"))
    nb = [f"{v['from']}→{v['to']}：" + ("第 1 名改變" if v["top1_changed"] else "前 3 名組成改變" if v["top3_changed"] else "名次小幅移動") for (cc, f, t), v in infl.items() if cc == cell]
    nbs = "；".join(nb) or "相鄰一級不改變前 3 名"
    rrow = [cell, c["core_ur_objective"], c["dr_mechanism"], {"direct": "直接", "indirect": "間接", "none": "無"}[c["support_type"]],
            ("有：" + "、".join(c["double_counting"].get("with") or []) if c["double_counting"]["risk"] else "無") + "；" + c["double_counting"]["explanation"][:140],
            "；".join(quote(e) for e in c["evidence_ids"][:3]), cur, c["recommended_r"], CONF[c["confidence"]],
            "維持" if c["keep_current"] else "建議調整", (c["neighbor_comparison"].get("why_not_higher") or "—") + "｜" + (c["neighbor_comparison"].get("why_not_lower") or "—"),
            c["reasoning"], r6alt if r6alt is not None else "—", nbs]
    RROWS.append(rrow)
RH = ["格", "UR 核心目標", "DR 的支持機制", "支持型態", "重複計入", "原始證據（逐字）", "現行 r", "獨立建議 r", "信心", "結論", "為何不是更高／更低一級", "理由", "第六輪原替代值", "相鄰一級的排名影響"]
md = ["# 交付 7｜證據導向的 k 與 r 建議表（第六輪B；僅提案，未套用）",
      "> DEVELOPMENT／SIMULATED 標示維持。k 部分是**盲評**（評估代理看不到現行 k 與第六輪提案）；r 部分顯示現行值（檢查重複計入需要）但不顯示第六輪提案。所有數值都是提案，沒有任何 k、r 被修改；是否採用屬研究者權限。",
      "## 1. 結論摘要",
      f"- **k（15 項佔位＋UR26，共 16 項）**：獨立評估 14 項棄權（不提供 k）、UR30 給 1（信心低，證據明確呈現次要偏好）、UR26 給 3（信心低）。**沒有一項是『全部設成 3』或『全部設成 1』**；棄權的理由是證據性質（只有未來願望、現有優點或無資訊），不是重要度低。",
      "- **與第六輪原提案的差異**：UR30（原提案不提供，現為 1）與 UR26（原提案 2，現為 3）；其餘 14 項一致。兩次評估的差異本身就是不確定的證據，**需研究者判斷**。",
      "- **r（13 格高敏感度關係）**：12 格維持現值，只有 DR02×UR12 建議 3→1（信心低，屬詮釋差異）。**獨立評估不支持第六輪的 DR17×UR26 5→3（兩級都站得住腳，信心低）與 DR17×UR14 9→7（信心高，維持 9）。**DR32×UR13 維持 1（0 與 1 皆可辯護）。",
      "- 我沒有自動採用任何一個值：第六輪與第六輪B 的分歧都留給研究者（見交付 11）。",
      "## 2. k：16 項逐項評估", table(KH, KROWS),
      "## 3. r：13 格逐格評估", "r 是設計對應強度，不是實測效果，也不是證據強度。", table(RH, RROWS),
      "## 4. 限制",
      "- 評估由 Claude Code 子代理完成，經決定性驗證（Evidence ID 存在、引文逐字、每項皆回覆、k／r 值合法）；子代理判斷不是真相，也不是研究者決定。",
      "- 重複計入檢查受限：封包沒有提供 DR10、DR12、DR27 與 UR01、UR27 的內容，相關格的重複計入無法檢查（評估代理已揭露）。",
      "- k 量尺錨點是未核定候選，數值門檻未校準；本結果只是試行提案。"]
write("07_k與r建議表.md", "\n".join(md))
json.dump({"k": KROWS, "r": RROWS, "kh": KH, "rh": RH}, open(AUD / "kr_rows.json", "w"), ensure_ascii=False, indent=1)
