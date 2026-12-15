"""Engine 0.19.0, R3 B7: the R3 pages of SMPF_Quality_House.pdf (release status, ranking policy, UR evidence trace,
design assumptions, coverage and conflicts, rating sources, issue ledger, ranks and the fixed sensitivity sets).

The same pages serve both conditions and the complete and the partial / blocked file. Ranks only for a complete
release (R10, V-12); a missing value is printed as missing.
"""
from __future__ import annotations

from .. import consensus, rating_input
from .. import r3_export as rx
from ..r3_lifecycle import R3_STATUS_ZH
from .xlsx_r3 import (ASSUMPTION_ZH, COVERAGE_ZH, MISSING, RATING_ZH, REVIEW_ZH, ROLE_ZH, STAGE_ZH,  # noqa: F401
                      _ids, _v, review_suffix, safety_open_text)

RED = (0.75, 0.1, 0.1)


def r3_pages(p, data: dict) -> None:
    rel = data["release"]
    W = p.W
    a = data["audit"]
    # 1 release status and ranking policy
    title = "R3｜發布狀態與排序政策"
    p.frame(title)
    if rel["analysis_status"] != "complete":
        p.text(24, p.H - 84, rx.NO_RANK_ZH, size=10, bold=True, color=RED)
    rows = [["分析完整度", {"v": rx.ANALYSIS_ZH[rel["analysis_status"]],
                         "mark": None if rel["analysis_status"] == "complete" else "red"}],
            ["名次可公開", "是" if rel["ranks_publishable"] else {"v": "否", "mark": "red"}],
            ["產品驗證", "not_validated（未驗證）"],
            ["正式評估資格", "不符合：" + "；".join(rel["formal_eligibility"]["reasons"])
             if not rel["formal_eligibility"]["eligible"] else "符合"],
            ["含模擬值", ("是（" + ("SIMULATED_PARTICIPANT_RATINGS" if data["ratings"].get("independent_mean") else "SIMULATED_USER_CONSENSUS") + " 等開發模擬值，不是使用者評分"
                      + ("；" + (rating_input.SIM_NOTICE_ZH if data["ratings"].get("independent_mean")
                      else consensus.SIMULATION_NOTICE_ZH) if data["ratings"]["simulated"] else "")
                      + ("；SIMULATED_SAFETY_REVIEW 模擬強制覆核，不是具名覆核者的覆核"
                         if rel.get("simulated_mandatory_reviews") else "") + "）")
             if data["contains_simulated"] else "否"],
            ["阻擋／未完成原因", "；".join(rel["reasons"]) or "無"],
            *([["研究用輸出聲明", rel["safety_notice"]]] if rel.get("safety_notice") else []),
            *([["未解決安全項目與隔離項目（已標記，不阻擋研究用輸出）", {"v": safety_open_text(rel), "mark": "red"}]]
              if safety_open_text(rel) else []),
            ["合法成果階段", "、".join(rel["legal_stages"]) or "無"],
            ["各階段", "；".join(f"Stage {s['stage']} {STAGE_ZH[s['status']]}" for s in data["stage_status"])],
            ["強制覆核", "；".join(f"{r['requirement_id']} {r['category']} {REVIEW_ZH.get(r['status'], r['status'])}"
                               + (f"（{r.get('reviewer_role')}）" if r.get("reviewer_role") else "")
                               + ("［SIMULATED，非真人覆核］" if r.get("simulated") else "")
                               + review_suffix({k: v for k, v in r.items() if k != "simulated"})
                               for r in rel["mandatory_reviews"]) or "無強制覆核標籤"],
            *([["強制覆核歷程（只增不刪）", "；".join(
                f"{r['requirement_id']} {r['category']}：" + " → ".join(
                    f"{h['review_id']} {h['record_type']} {REVIEW_ZH.get(h['outcome'], h['outcome'])}"
                    + (f"（已由更正紀錄 {h.get('invalidation_id')} 標為無效，不算覆核）" if h.get("invalidated") else "")
                    + (f"（取代 {h['supersedes_id']}）" if h.get("supersedes_id") else "")
                    for h in r["history"]) for r in rel["mandatory_reviews"]
                if len(r.get("history") or []) > 1 or any(h.get("invalidated") for h in r.get("history") or []))]]
              if any(len(r.get("history") or []) > 1 or any(h.get("invalidated") for h in r.get("history") or [])
                     for r in rel["mandatory_reviews"]) else []),
            *([["ENGINEERING TEST ONLY", {"v": "強制覆核含工程測試紀錄（TEST_FIXTURE），不是任何人的覆核", "mark": "red"}]]
              if rel.get("contains_review_test_fixture") else []),
            ["排序政策", rx.POLICY_ZH],
            ["SOC 權重核准性質", rx.soc_weights_status_zh(data["weights"])],
            ["候選規則", f"{data['ruleset']['ruleset_id']}（{data['ruleset']['status']}，研究者於 RG 測試後凍結）"]]
    lim = rel.get("a_handover_limitations") or []
    if lim:  # engine 0.28.0 (R-A1)
        from ..r3_a_handover import BASIS_RA2_ZH, BASIS_ZH, is_ra2_limitations
        ra2 = is_ra2_limitations(lim)
        rows.append([f"A 交棒限制（{'R-A2' if ra2 else 'R-A1'}）", f"{len(lim)} 項；{BASIS_RA2_ZH if ra2 else BASIS_ZH}：" + "；".join(
            f"{x['stage']} {x['code']}（{x['tier']}）{x.get('subject') or ''}" for x in lim)])
        exc = rel.get("a_handover_excluded") or []
        if exc:
            rows.append(["A 排除的無效輸入（R-A2）", f"{len(exc)} 項，仍留在紀錄中、不進計算：" + "；".join(
                f"{x['stage']} {x['id']}" for x in exc)])
    iso = rel.get("a_handover_isolated") or []
    if iso:  # engine 0.34.0 (R-A2): the diagnostic Quality House
        rows.append(["隔離的強制項目（R-A2，已標記）", {"v": f"{len(iso)} 項強制（安全／隱私／無障礙）項目未解並被隔離，計算與排序不含這些項目，"
                                          "原始分析紀錄保留；研究用輸出不阻擋，也不代表已通過安全審查：" + "；".join(
                                              f"{x['stage']} {x['id']}（{'、'.join(x.get('codes') or [])}；影響 UR "
                                              f"{'、'.join(x.get('touches_urs') or []) or '—'}）" for x in iso),
                                     "mark": "red"}])
    if rel.get("stop"):
        s = rel["stop"]
        rows.append(["停止紀錄", f"{s.get('reason')}｜階段 {s.get('stage')}｜{s.get('detail') or ''}"
                                 + (f"｜由 {s['by']}" if s.get("by") else "")])
    p.table(24, p.H - 96, [170, W - 48 - 170], ["項目", "內容"], rows, title, size=8.5)

    # 2 UR evidence trace
    title = "R3｜UR需求證據追溯（去重人數；直接與間接互斥，反向可重疊）"
    p.frame(title)
    links = {}
    for x in a.get("evidence_links") or []:
        links.setdefault((x["target_id"], x["role"]), []).append(x["evidence_id"])
    text = {n["need_id"]: n["text"] for n in data["needs"]}
    rows = []
    for x in a.get("ur_evidence_counts") or []:
        u = x["ur_id"]
        rows.append([u, text.get(u, "—"), f"{_v(x['direct_count'])}｜{_ids(x['direct_participant_ids'])}",
                     f"{_v(x['indirect_count'])}｜{_ids(x['indirect_participant_ids'])}",
                     f"{_v(x['opposing_count'])}｜{_ids(x['opposing_participant_ids'])}",
                     _ids(links.get((u, "direct_support"), []) + links.get((u, "indirect_support"), [])),
                     "；".join(f"{c['evidence_id']}（{c.get('source_locator') or '無定位'}）"
                              for c in x.get("counterevidence") or []) or "—",
                     x.get("unknown_source_note") or "—"])
    p.table(24, p.H - 62, [50, 230, 110, 110, 110, 120, 160, W - 48 - 890],
            ["UR", "需求", "直接 人數｜匿名ID", "間接 人數｜匿名ID", "反向 人數｜匿名ID", "支持 Evidence ID",
             "反證（定位）", "未知來源"], rows or [["—", f"{MISSING}：第一階段沒有合法成果", "", "", "", "", "", ""]],
            title, size=7.5)

    # 3 design assumptions, coverage, conflicts
    title = "R3｜設計假設、UR 覆蓋與衝突分級"
    p.frame(title)
    rows = [[x["requirement_id"], ASSUMPTION_ZH.get(x["assumption_class"], x["assumption_class"]),
             "是" if x["material"] else "否", x["rationale"], x.get("validation_direction") or "—",
             f"{x.get('responsible_role') or '—'}／{x.get('timing') or '—'}",
             {"v": "是", "mark": "red"} if x["blocking"] else "否"] for x in a.get("design_assumptions") or []]
    y = p.table(24, p.H - 62, [50, 120, 40, W - 48 - 580, 180, 140, 50],
                ["DR", "假設類型", "重大", "理由", "驗證方向", "責任／時機", "阻擋"],
                rows or [["—", MISSING, "", "", "", "", ""]], title, size=7.5) - 12
    rows = [[x["ur_id"], x["subfacet"], _ids(x["dr_ids"]), COVERAGE_ZH.get(x["status"], x["status"]), x["reason"],
             x["gap"] or "—", x.get("improvement") or "—", {"v": "是", "mark": "red"} if x["blocking"] else "否"]
            for x in a.get("coverage") or []]
    y = p.table(24, y, [50, 110, 90, 60, W - 48 - 650, 150, 150, 40],
                ["UR", "子面向", "DR", "覆蓋", "理由", "剩餘缺口", "改善方案", "阻擋"],
                rows or [["—", MISSING, "", "", "", "", "", ""]], title, size=7.5) - 12
    from ..r3_export import adjudicated_pairs  # engine 0.26.0 (D-12)
    adj = adjudicated_pairs(data.get("governance_v1"))
    rows = [[x["conflict_id"], f"{x['requirement_a']}～{x['requirement_b']}", x["relation_type"],
             x.get("roof_correlation") or "—",
             (x.get("severity") or "—") + ("（已裁決）" if "~".join(sorted((x["requirement_a"], x["requirement_b"])))
                                           in adj else ""), x.get("severity_rationale") or "—",
             x.get("mitigation") or "—", x.get("residual_risk") or "—"] for x in a.get("conflicts") or []]
    p.table(24, y, [80, 90, 80, 90, 50, W - 48 - 690, 170, 130],
            ["衝突", "DR 對", "關係", "屋頂相關", "嚴重度", "分級理由", "緩解／替代", "剩餘風險"],
            rows or [["—", "", "", "", "", "無衝突紀錄", "", ""]], title, size=7.5)

    # 4 rating sources and issue ledger
    rt = data["ratings"]
    ind = bool(rt.get("independent_mean"))
    title = "R3｜評分來源（獨立評分平均，非共識）與議題帳" if ind else "R3｜評分來源（使用者共識，R09）與議題帳"
    p.frame(title)
    rows = [["來源", (rating_input.SOURCE_SENTENCE_ZH if ind else "Step 5 k 與 Step 10 SOC 只來自使用者共識，由研究者錄入並確認；沒有 AI 候選")
             + (("。本 run 含 " + rating_input.SIM_LABEL_ZH + "。" + rating_input.SIM_NOTICE_ZH) if rt["simulated"] and ind else
                ("。本 run 含 SIMULATED_USER_CONSENSUS（開發產生器，不是使用者評分）。" + consensus.SIMULATION_NOTICE_ZH)
                if rt["simulated"] else "")],
            ["Step 5", "完整" if rt["step5"]["complete"] else "等待：" + _ids(rt["step5"]["missing"])],
            ["Step 10", "完整" if rt["step10"]["complete"] else "等待：" + _ids(rt["step10"]["missing"])],
            ["匿名版本", rt["anonymous_version_id"] or MISSING],
            ["匯入紀錄", "；".join(f"{x['exchange_id']}（step {x['step']}" + ("，SIMULATED" if x["contains_simulated"]
                                                                       else "") + "）" for x in rt["imports"]) or "無"]]
    y = p.table(24, p.H - 62, [120, W - 48 - 120], ["項目", "內容"], rows, title, size=8) - 12
    rows = [[x["step"], x["item_id"], x["item_version"], x.get("dimension") or "—",
             ("null" if x.get("approved_score") is None else x["approved_score"]) if ind else
             ("null" if x["consensus_score"] is None else x["consensus_score"]),
             (rating_input.RATING_STATUS_ZH.get(x["rating_status"]) if ind else None) or RATING_ZH.get(x["rating_status"], x["rating_status"]), x.get("confirmed_by") or "—",
             "有" if x.get("neutral_confirmation") else "—", x["source_exchange_id"]]
            for x in a.get("rating_records") or []]
    y = p.table(24, y, [40, 60, 50, 110, 60, 140, W - 48 - 760, 60, 240],
                ["Step", "項目", "版本", "構面", rating_input.SCORE_COL_ZH if ind else "共識分數", "狀態", "確認者",
                 "—" if ind else "中立確認", "來源交換檔"],
                rows or [["—", MISSING, "", "", "", "", "", "", ""]], title, size=7) - 12
    rows = [[x["issue_id"], R3_STATUS_ZH.get(x["status"], x["status"]), x["original_version"],
             x.get("revised_version") or "—", {"v": "是", "mark": "red"} if x["blocking"] else "否", x["reason"]]
            for x in a.get("issue_records") or []]
    p.table(24, y, [130, 150, 70, 70, 40, W - 48 - 460], ["議題", "R3 標籤", "原版本", "修訂版本", "阻擋", "理由"],
            rows or [["—", "無議題紀錄", "", "", "", ""]], title, size=7.5)

    # 5 ranks and sensitivity
    title = "R3｜排序與敏感度（M 主要且最終；P 補充；QFD-only 比較）"
    p.frame(title)
    pub = rel["ranks_publishable"]
    if not pub:
        p.text(24, p.H - 84, rx.NO_RANK_ZH, size=10, bold=True, color=RED)
    rows = []
    for x in data["scores"]:
        sens = {s["alpha_qfd"]: s for s in x["p_step13_sensitivity"]}
        rk = (lambda f: _v(x[f])) if pub else (lambda f: "不公開")
        rows.append([x["requirement_id"], _v(x["h_raw"]), _v(x["q_normalized"]), _v(x["s_weighted"]), _v(x["m_step12"]),
                     _v(x["p_step13_baseline"]), rk("rank_qfd_only"), rk("rank_step12_m"), rk("rank_step13_baseline"),
                     "；".join(f"α{a}: {sens[a]['rank']}" for a in sorted(sens)) if pub else "不公開"])
    p.table(24, p.H - 96, [60, 60, 70, 70, 70, 80, 80, 90, 80, W - 48 - 660],
            ["DR", "h", "Q", "S", "M", "P 基準", "QFD-only 名次", "M 名次（最終）", "P 名次", "五組敏感度 P 名次"],
            rows or [["—", f"{MISSING}：第二階段沒有合法成果", "", "", "", "", "", "", "", ""]], title, size=7.5)
