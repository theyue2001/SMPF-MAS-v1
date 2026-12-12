"""SMPF_Results.xlsx sheets of handbook v0.10.10-dev (engine 0.12.0, RD-V01010-20261122). Same model as the PDF."""
from __future__ import annotations

from openpyxl.styles import Font

from .. import rules_v01010 as r10
from .v01010 import rule_rows

RED = Font(color="C00000", bold=True)


def _j(x) -> str:
    if isinstance(x, list):
        return "；".join(str(i) for i in x)
    if isinstance(x, dict):
        return "；".join(f"{k}：{v}" for k, v in x.items() if v not in (None, ""))
    return "" if x is None else str(x)


def _qc(x: dict, ref: str) -> str:
    vs = (x.get("recheck_verdicts") or {}).get(ref) or []
    return "；".join(f"{v.get('verdict')}" for v in vs) or "（未覆核）"


def v01010_sheets(wb, m, header, row, widths, review_fill) -> None:
    x = m.get("v01010")
    if not x:
        return
    f = x.get("facts") or {}
    # ------------------------------------------------------------ rules status
    ws = wb.create_sheet("R01-R14規則狀態", 1)
    ws["A1"] = f"手冊 v0.10.10-dev｜規則 R01–R14 在本 Run 的狀態（{m['v0109']['label']}）"
    ws["A1"].font = RED if m["v0109"]["mode"]["mode"] == "DEVELOPMENT" else Font(bold=True)
    ws["A2"] = "狀態是從 Run 的資料算出的事實；提案不是決定，模擬決定不是人的決定。公式未更動。" + (
        "｜R3 run：本表是 v0.10.10 覆蓋層的舊編號 R01–R14；R3 規則 R01–R10（同名不同義）的紀錄見各「R3」工作表"
        if m.get("r3") else "")
    header(ws, 4, ["規則", "內容", "本 Run 狀態"])
    for i, r in enumerate(rule_rows(x), 5):
        row(ws, i, r)
    i = 5 + 14 + 1
    hq = f.get("hoq_scope") or {}
    row(ws, i, ["R10", "整合品質屋範圍", hq.get("note_zh")])
    pol = f.get("k_policy") or {}
    row(ws, i + 1, ["R06", "k 審查政策", (("R3：k 為目標使用者獨立評分的算術平均（不是共識）；本列的舊 k 審查政策不適用"
                                          if (m.get("r3") or {}).get("ratings", {}).get("independent_mean") else
                                          "R3：k 只來自使用者共識（R09）；本列的舊 k 審查政策不適用") if m.get("r3") else
                                         (pol.get("note_zh") or "未記錄")) + f"（模式 {pol.get('mode')}）"])
    fr = x.get("freeze") or {}
    row(ws, i + 2, ["R14", "技術版本凍結", fr.get("note_zh")])
    widths(ws, [8, 70, 90])
    # ------------------------------------------------------------ release + lifecycle
    ws = wb.create_sheet("G2放行與議題生命週期")
    rel = f.get("release") or {}
    ws["A1"] = f"G2 條件放行：{rel.get('state')}｜{rel.get('downstream_label')}"
    ws["A1"].font = RED if rel.get("provisional") else Font(bold=True)
    ws["A2"] = ("阻擋：重大需求缺漏、證據錯誤、未解決的重大評分爭議、未授權假設、未解決高風險衝突；"
                "不阻擋：有文件記載且未測試的技術可行性、已核准限制。DEVELOPMENT 可跑診斷 G3／G4，但結果一律 PROVISIONAL。")
    header(ws, 4, ["議題", "類型", "嚴重度", "生命週期", "代碼／對象"])
    i = 5
    for r in (rel.get("blocking") or []) + (rel.get("nonblocking") or []):
        row(ws, i, [r["issue_id"], r["type_zh"], "阻擋" if r["severity"] == "blocking" else "不阻擋",
                    r10.LIFECYCLE_ZH.get(r.get("lifecycle"), r.get("lifecycle")), f"{r['code']} {r['subject']}"],
            fill=review_fill if r["severity"] == "blocking" else None)
        i += 1
    i += 1
    from .v01010 import SOURCE_CAT_ZH as _SC
    header(ws, i, ["議題生命週期（九態；VERIFIED_RESOLVED 需肯定的 QC 驗證，舊稱「已驗證解決」≠ VERIFIED_RESOLVED）", "數量", "決定來源（誰作的決定）"])
    ls = x.get("lifecycle_sources") or {}
    for k, n in (x.get("lifecycle_counts") or {}).items():
        i += 1
        row(ws, i, [f"{k}｜{r10.LIFECYCLE_ZH[k]}", n, "；".join(f"{_SC[c]} {ls.get(k, {})[c]}" for c in _SC if ls.get(k, {}).get(c)) or "—"])
    i += 2
    header(ws, i, ["議題", "Gate", "代碼", "對象", "生命週期", "治理分類（舊鍵 resolved_verified＝已修訂且不再被偵測）", "理由", "決定來源"])
    for it in x.get("lifecycle_items") or []:
        i += 1
        row(ws, i, [it["issue_id"], it["gate"], it["code"], it["subject"], f"{it['lifecycle_state']}｜{it['lifecycle_zh']}",
                    it["governance_class"], it.get("reason"), _SC.get(it.get("decision_source"), "—")])
    widths(ws, [24, 40, 12, 30, 34, 34, 70, 18])
    # ------------------------------------------------------------ risk screen
    ws = wb.create_sheet("動態風險篩查")
    ws["A1"] = "動態風險篩查（R12）：全部有效 DR 都篩查；風險等級不是審查結果；品質檢核代理獨立覆核；嚴重者升級給人"
    header(ws, 3, ["DR", "類別", "等級", "風險性質", "細節", "緩解措施", "決定權責", "關鍵字種子", "種子說明", "品質檢核"])
    seed = f.get("risk_seed") or {}
    for i, r in enumerate(x.get("risk_screen") or [], 4):
        rid = r.get("requirement_id")
        row(ws, i, [rid, _j([r10.RISK_CATEGORY_ZH.get(c, c) for c in r.get("categories") or []]), r.get("level"),
                    {"confirmed": "已確認", "hypothetical": "假設性"}.get(r.get("risk_status"), "—"), r.get("detail"),
                    _j(r.get("mitigations")), r.get("decision_authority"), _j(seed.get(rid)), r.get("seed_reason"),
                    _qc(x, f"RISK-{rid}")], fill=review_fill if r.get("level") in ("material", "serious") else None)
    widths(ws, [8, 18, 10, 12, 60, 50, 36, 30, 40, 20])
    # ------------------------------------------------------------ coverage tracks, split, tension
    ws = wb.create_sheet("UR覆蓋四軌與拆分")
    ws["A1"] = "UR 覆蓋四軌（R02、R07）：需求覆蓋／技術可行性／規格完整度／產品效果分開記錄；FULL 不要求已證實可行或有效"
    header(ws, 3, ["UR", "需求覆蓋", "技術可行性", "規格完整度", "產品效果", "支持的 DR", "理由", "品質檢核"])
    i = 3
    for t in x.get("coverage_tracks") or []:
        i += 1
        row(ws, i, [t["need_id"], t["requirement_coverage"], t["technical_feasibility"], t["specification_completeness"],
                    t["product_effectiveness"], _j(t.get("supporting_requirement_ids")), t.get("reason"),
                    _qc(x, f"TRACK-{t['need_id']}")], fill=review_fill if t["requirement_coverage"] != "FULL" else None)
    i += 2
    header(ws, i, ["拆分候選（R01）", "代理判定", "獨立目標", "重複檢查", "k 重新評估", "品質檢核", "狀態"])
    for s in x.get("split_review") or []:
        i += 1
        row(ws, i, [s["need_id"], s.get("verdict"), _j([o.get("objective") for o in s.get("independent_objectives") or []]),
                    _j(s.get("duplicate_check")), _j([f"{k.get('objective')}：k={k.get('proposed_k')}" for k in s.get("k_reassessment") or []]),
                    _qc(x, f"SPLIT-{s['need_id']}"), "待審候選（未改 UR／k／r）"])
    i += 2
    header(ws, i, ["矛盾需求（R13）", "性質", "使用模式", "評估", "品質檢核"])
    for t in x.get("need_tension") or []:
        i += 1
        ref = "TENSION-" + "~".join(sorted(t.get("need_ids") or []))
        row(ws, i, ["~".join(t.get("need_ids") or []), t.get("nature"), _j(t.get("usage_modes")), t.get("assessment"), _qc(x, ref)])
    widths(ws, [14, 22, 30, 40, 50, 30, 40, 20])
    # ------------------------------------------------------------ conflicts R08 + invalidation R13 + SOC aggregation R14
    ws = wb.create_sheet("衝突紀錄與選擇性失效")
    header(ws, 1, ["衝突", "狀態", "成因", "相互競爭的使用者目標", "觸發條件", "優先規則", "驗收條件", "決定權責", "重驗 Gate", "提案完整"])
    for i, c in enumerate(x.get("conflict_fields") or [], 2):
        row(ws, i, [c["pair"], c["state"], c.get("cause"), _j(c.get("competing_user_objectives")), _j(c.get("trigger_conditions")),
                    c.get("priority_rule"), _j(c.get("acceptance_criteria")), c.get("decision_authority"), c.get("revalidation_gate"),
                    "是" if c.get("r08_proposal_complete") else "否"], fill=review_fill if c.get("high_impact") else None)
    i = len(x.get("conflict_fields") or []) + 4
    header(ws, i, ["R13 變更種類", "失效的 Gate", "重算", "說明"])
    for k, v_ in r10.INVALIDATION.items():
        i += 1
        row(ws, i, [k, "、".join(v_["gates"]) or "（無）", "、".join(v_["recompute"]) or "（無）", v_["note"]])
    inv = x.get("invalidation")
    if inv and inv.get("expected"):
        i += 2
        row(ws, i, ["最近一次事後更正", f"預期失效 {inv['expected'].get('invalidated_gates')}", f"保留 {inv['expected'].get('preserved_gates')}",
                    f"更正後各 Gate：{inv.get('gates_after')}"])
    agg = x.get("soc_aggregation")
    i += 2
    if agg:
        header(ws, i, ["SOC 格", "狀態", "樣本數", "預期受測者數", "缺值", "平均（用於 S）", "範圍", "SD", "分歧旗標"])
        for k, c in agg.items():
            i += 1
            row(ws, i, [k, c["state"], c["n"], c["n_raters_expected"], _j(c["missing"]), c["value"], c["range"], c["sd"],
                        (c.get("disagreement") or {}).get("state")])
    else:
        row(ws, i, ["SOC 聚合（R14）", "本 Run 沒有受測者評分；DEVELOPMENT 的 SOC 為 SIMULATED 或 AI 候選。正式評估須用受測者評分的算術平均，"
                                      "並保存樣本數、缺值與離散度；缺值不補。"])
    widths(ws, [16, 18, 30, 40, 40, 40, 40, 30, 12, 12])

    # ------------------------------------------------------------ Round 6B (F): coverage statuses, four sources kept apart
    ws = wb.create_sheet("UR覆蓋狀態對照")
    ws["A1"] = ("同一個 UR 的覆蓋狀態有四個來源，分開呈現、不互相覆蓋：現行核准（有效）／以有效 DR 的獨立重算／領域代理的四軌提案／品質檢核對提案的判定。"
                "不一致且沒有已記錄處置者標為『未解決的歧見』，不以單一狀態取代。")
    ws["A1"].font = Font(bold=True)
    header(ws, 3, ["UR", "現行核准（有效）", "獨立重算（以有效 DR）", "領域代理宣稱（G2 輸出）", "領域代理四軌提案：需求覆蓋", "技術可行性", "規格完整度", "產品效果",
                   "品質檢核（對四軌提案）", "已記錄處置", "不一致原因", "未解決的歧見"])
    for i, c in enumerate(x.get("coverage_recon") or [], 4):
        row(ws, i, [c["need_id"], c["effective"], c["recomputed"] or "—", c["agent_claim"] or "—", c["agent_track"] or "（未提案）",
                    c["technical_feasibility"] or "—", c["specification_completeness"] or "—", c["product_effectiveness"] or "—",
                    "；".join(c["qc"]) or "（未覆核）", c["disposition"] or "—", "；".join(c["flags"]) or "—", "是" if c["unresolved"] else "否"],
            fill=review_fill if c["unresolved"] else None)
    widths(ws, [8, 16, 18, 18, 22, 22, 16, 14, 22, 30, 60, 12])
    # ------------------------------------------------------------ Round 9 (RD-R9-SIM-D5): ranking stability marks
    st = x.get("rank_stability")
    if st:
        ws = wb.create_sheet("排名穩定度標示")
        ws["A1"] = "排名穩定度標示（唯讀；不改任何分數或名次）｜RD-R9-SIM-D5（模擬的開發決定）"
        ws["A1"].font = RED
        ws["A2"] = st.get("note_zh")
        lead = st.get("lead_rank1_over_rank2") or {}
        header(ws, 4, ["項目", "內容"])
        row(ws, 5, ["第一名對第二名的領先幅度（占第一名分數）", lead.get("share_of_rank1")])
        row(ws, 6, ["第一名對第二名的絕對差", lead.get("absolute")])
        row(ws, 7, ["近似並列（相差 ≤ 2%）", "；".join("、".join(g) for g in st.get("near_tie_groups_in_top") or []) or "前五名內沒有近似並列"])
        row(ws, 8, ["佔位 k 的 UR", f"{st.get('n_placeholder_k')} 個：{'、'.join(st.get('placeholder_k_urs') or []) or '無'}"])
        header(ws, 10, ["前五名 DR", "名次", "分數", "模擬 SOC 維度", "佔位 k 占 h 比例", "含佔位 k 的 UR（r>0）"])
        for i, t in enumerate(st.get("top") or [], 11):
            row(ws, i, [t["requirement_id"], t["rank"], t["score"], "、".join(t["simulated_soc_dimensions"]) or "無",
                        t["placeholder_k_share_of_h"], "、".join(t["placeholder_k_urs"]) or "—"],
                fill=review_fill if t["simulated_soc_dimensions"] else None)
        widths(ws, [44, 24, 18, 30, 22, 40])
