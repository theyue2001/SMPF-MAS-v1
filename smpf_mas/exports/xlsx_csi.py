"""Extra SMPF_Results.xlsx sheets of the decision layout (CSI-0.1 P2-7, engine 0.8.0, RD-CSI-20261118).

The PDF shows summaries; the complete records live here: result status, issue ledger, coverage recomputed from
active DRs, roof-pair states, dependencies and cross-functional roles, design assumptions and specification
sources, quotation check, evidence provenance classes and the supplementary sensitivity checks. Read-only facts.
"""
from __future__ import annotations

from .. import csi
from ..csi_reporting import RESOLUTION_ZH, ROOF_FLAG_ZH, ROOF_STATE_ZH

COV_ZH = {"full": "完整", "partial": "部分", "unaddressed": "未回應", "uncertain": "不確定", "needs_recheck": "需重判",
          "unresolved": "未定", None: "—"}
SPEC_SOURCE_ZH = {"user_statement": "使用者原文", "design_derivation": "設計推導", "design_team_decision": "設計團隊決策",
                  "external_standard": "外部規範"}


def csi_sheets(wb, model, header, row, widths, review_fill) -> None:
    rep = model["csi_report"]
    names = model.get("core_names") or {}
    needs = {u["need_id"]: u for u in model["needs"]}

    # ---------------------------------------------------------------- result status
    ws = wb.create_sheet("結果狀態")
    rs = rep["result_status"]
    an = model.get("analysis") or {}
    rows = [("結果狀態", rs["label_zh"]),
            ("完整性", an.get("label_zh") if an.get("rule", "current") != "current" else
             {"complete": "完整結果", "partial": "部分結果"}.get(rs["completeness"], "封鎖／診斷結果（不可作為完整結果）")),
            # 0.9.5: which rule decided the status, and the three layers kept apart
            ("判定規則", an.get("rule_zh") or "現行規則"),
            *[(lay["label_zh"], lay.get("status_zh")) for lay in
              ((model.get("release_criteria") or {}).get("layers") or {}).values()],
            ("決策", "最終排序：研究者預登錄排序政策（乘法式 M）" if model.get("r3") else
             ("設計團隊已決策" if rs["decision"] == "final_decision" else "暫定（尚無設計團隊決策）")),
            ("資料性質", {"formal_evaluation": "正式評估", "synthetic_test": "合成工程測試",
                      "development_test": "開發測試（非正式評估）"}[rs["data"]]),
            ("實證地位", "本結果不構成正式實證驗證"),
            ("CSI 規則", rep.get("rules") or "本 Run 建立時未啟用 CSI-0.1；以下事實為匯出時以 0.8.0 規則唯讀重算")]
    rows += [(f"部分結果原因 {i}", r) for i, r in enumerate(rs["partial_reasons"], 1)]
    header(ws, 1, ["項目", "內容"])
    for i, (k, v) in enumerate(rows, 2):
        row(ws, i, [k, v])
    widths(ws, [22, 120])

    # ---------------------------------------------------------------- issue ledger
    ws = wb.create_sheet("議題帳")
    reg = model.get("registry")
    if reg is not None:
        # 0.9.3: one registry. The per-gate counts come from the shared registry (same four statuses as 議題登錄 and
        # the PDF); the historical gate record keeps only attempts and the last decision. Before, this sheet counted
        # the gate reports separately (e.g. G2 "未解決 0" next to 21 unresolved registry items).
        from ..issue_registry import STATUSES, STATUS_ZH
        header(ws, 1, ["Gate", "檢核次數（歷史）", "最後結果（歷史）"] + [STATUS_ZH[s] for s in STATUSES]
               + ["合計", "其中目前標記（紅／黃）"])
        r = 2
        for g in ("G1", "G2", "G3", "G4"):
            x = rep["issue_ledger"].get(g) or {}
            its = [i for i in reg["items"] if i["gate"] == g]
            row(ws, r, [g, x.get("attempts", 0), x.get("final_decision") or "—"]
                + [sum(1 for i in its if i["status"] == s) for s in STATUSES]
                + [len(its), f"{sum(1 for i in its if i['marker'] == 'red')}／{sum(1 for i in its if i['marker'] == 'yellow')}"])
            r += 1
        row(ws, r, ["合計", "", ""] + [reg["counts"][s] for s in STATUSES] + [len(reg["items"]), ""])
        ws.cell(row=r + 2, column=1, value="逐項議題見「議題登錄」（Excel 與 PDF 共用同一份登錄）。「不再出現但修正未證實」"
                                         "與「核准的非阻擋例外」都不算已修正。資訊性提示不是議題，不列入。")
        widths(ws, [8, 14, 18, 14, 18, 10, 22, 8, 22])
    else:
        _legacy_ledger(ws, rep, header, row, widths, review_fill)

    _rest(wb, model, rep, names, needs, header, row, widths, review_fill)


def _legacy_ledger(ws, rep, header, row, widths, review_fill) -> None:
    header(ws, 1, ["Gate", "檢核次數", "最後結果", "未解決", "核准的非阻擋例外", "資訊", "重檢不再出現（未必已修正；見議題登錄）",
                   "不可豁免卻被豁免"])
    r = 2
    for g, x in rep["issue_ledger"].items():
        c = x["counts"]
        row(ws, r, [g, x["attempts"], x["final_decision"], c["unresolved"], c["approved_exception"], c["informational"],
                    c["resolved"], len(x["non_waivable_accepted"])])
        r += 1
    r += 1
    header(ws, r, ["Gate", "狀態", "代碼", "對象", "說明（節錄）"])
    r += 1
    for g, x in rep["issue_ledger"].items():
        for kind, items in (("unresolved", x["unresolved"]), ("approved_exception", x["approved_exceptions"]),
                            ("resolved", x["resolved"])):
            for it in items:
                fill = review_fill if kind != "resolved" else None
                row(ws, r, [g, RESOLUTION_ZH[kind], it["code"], it["subject"], it.get("message") or ""], fill=fill)
                r += 1
    widths(ws, [8, 26, 36, 24, 100])


def _rest(wb, model, rep, names, needs, header, row, widths, review_fill) -> None:
    # 0.9.3: with the shared registry, coverage and assumption cells are marked field by field (annotate.py), not as
    # whole rows; other review fills (e.g. a specification value without evidence) stay as before
    row_fill = None if model.get("registry") is not None else review_fill
    # ---------------------------------------------------------------- coverage recomputed
    ws = wb.create_sheet("覆蓋重算")
    from .decision_pages import approved_disposition
    header(ws, 1, ["UR", "需求", "代理宣稱", "以有效 DR 重算", "分組", "有效支撐 DR", "已不在有效集合的 DR", "缺口",
                   "建議處置（代理，G2 提出；不是決定）", "已核准處置（研究者）"])
    for i, (nid, x) in enumerate(sorted(rep["coverage"]["per_ur"].items()), 2):
        grp = csi.COVERAGE_GROUP_ZH[csi.COVERAGE_GROUP[x["recomputed"]]]
        appr = approved_disposition(model, nid)
        row(ws, i, [nid, (needs.get(nid) or {}).get("text"), COV_ZH.get(x["claimed"]), COV_ZH.get(x["recomputed"]), grp,
                    ", ".join(x["active_supporting"]), ", ".join(x["inactive_claimed"]), x.get("gap"),
                    x.get("disposition_proposal"), appr or ("—" if x["recomputed"] == "full" else "待研究者決定")],
            fill=None if x["recomputed"] == "full" else row_fill)
    widths(ws, [8, 50, 10, 12, 16, 22, 18, 50, 40, 60])

    # ---------------------------------------------------------------- roof states
    ws = wb.create_sheet("屋頂狀態")
    rr = rep["roof_states"]
    header(ws, 1, ["DR 配對", "初篩旗標", "深審相關", "深審狀態", "狀態", "說明"])
    for i, x in enumerate(rr["rows"], 2):
        row(ws, i, [x["pair"], ROOF_FLAG_ZH.get(x["screen"]), x["correlation"] or "未評", x["deep_status"] or "—",
                    ROOF_STATE_ZH[x["state"]], x["note"]])
    n = len(rr["rows"]) + 3
    row(ws, n, ["合計", "、".join(f"{ROOF_STATE_ZH[k]} {v}" for k, v in rr["counts"].items()) + "；" + rr["note"]])
    widths(ws, [14, 10, 14, 12, 14, 80])

    # ---------------------------------------------------------------- dependencies / cross-functional
    ws = wb.create_sheet("相依與跨功能")
    header(ws, 1, ["DR", "核心解方名稱", "DR 類型", "角色", "角色來源", "依賴", "被誰依賴", "相依來源", "設計假設"])
    for i, x in enumerate(rep["dependencies"]["rows"], 2):
        asm = "；".join(f"［{a.get('status')}］{a.get('assumption')}（{', '.join(a.get('evidence_ids') or []) or '無證據'}）"
                       for a in x["design_assumptions"])
        row(ws, i, [x["requirement_id"], names.get(x["requirement_id"]), csi.DR_TYPE_ZH.get(x["dr_type"]),
                    csi.DR_TYPE_ZH.get(x["role"]), {"dr_type": "DR 類型", "inferred_from_text_references": "推定（文字引用）"}
                    .get(x["role_source"], "—"), ", ".join(x["depends_on"]), ", ".join(x["dependents"]),
                    x["dependency_source"], asm])
    widths(ws, [8, 26, 14, 14, 16, 18, 22, 14, 70])

    # ---------------------------------------------------------------- design assumptions and specification sources
    ws = wb.create_sheet("設計假設與規格")
    header(ws, 1, ["DR", "類型", "項目／假設", "值", "來源", "Evidence ID", "依據", "狀態"])
    r = 2
    for req in model["requirements"]:
        d = req.get("details") or {}
        for s in d.get("specification_items") or []:
            row(ws, r, [req["requirement_id"], "規格項目", s.get("item"), s.get("value"),
                        SPEC_SOURCE_ZH.get(s.get("source"), s.get("source")), ", ".join(s.get("evidence_ids") or []),
                        s.get("basis"), s.get("status")],
                fill=review_fill if s.get("value") and not s.get("evidence_ids") and s.get("source") != "user_statement"
                else None)
            r += 1
        for a in d.get("design_assumptions") or []:
            row(ws, r, [req["requirement_id"], "設計假設", a.get("assumption"), None, "設計推導",
                        ", ".join(a.get("evidence_ids") or []), None, a.get("status")],
                fill=row_fill if a.get("status") != "supported" else None)
            r += 1
    widths(ws, [8, 10, 40, 18, 14, 40, 40, 12])

    # ---------------------------------------------------------------- quotation check
    ws = wb.create_sheet("引文檢核")
    header(ws, 1, ["代碼", "對象", "欄位", "引號內文字", "所引證據"])
    for i, q in enumerate(rep["quotes"]["rows"], 2):
        row(ws, i, [q["code"], q["subject"], q["field"], q["quote"], ", ".join(q["cited"])], fill=review_fill)
    if not rep["quotes"]["rows"]:
        row(ws, 2, ["—", "—", "—", "引號內文字皆可在所引證據原文中找到", "—"])
    widths(ws, [28, 12, 40, 50, 50])

    # ---------------------------------------------------------------- evidence provenance
    ws = wb.create_sheet("證據來源類型")
    header(ws, 1, ["Evidence ID", "證據類型", "來源類型", "來源分類（CSI）", "受訪者", "來源定位", "被引用於"])
    for i, e in enumerate(model["evidence"], 2):
        cls = csi.provenance_class({"evidence_type": e.get("evidence_type"), "source_id": e.get("source_id")})
        row(ws, i, [e["evidence_id"], e.get("evidence_type"), e.get("source_type"), csi.PROVENANCE_ZH.get(cls, cls),
                    e.get("participant_id"), e.get("source_locator"), ", ".join(e.get("cited_by") or [])])
    widths(ws, [22, 16, 12, 18, 10, 40, 40])

    # ---------------------------------------------------------------- supplementary sensitivity
    sv = model.get("supp_sensitivity")
    if sv:
        ws = wb.create_sheet("敏感度補充")
        nm = sv["normalization"]
        rows = [("說明", sv["statement_zh"]), ("Min–Max 下端（Q＝0）", f"h={nm['h_min']}：{', '.join(nm['min_anchor'])}"),
                ("Min–Max 上端（Q＝1）", f"h={nm['h_max']}：{', '.join(nm['max_anchor'])}"),
                ("M＝0 的 DR", ", ".join(nm["m_zero"]) or "無"), ("相對零", nm["note"])]
        header(ws, 1, ["項目", "內容"])
        for i, (k, v) in enumerate(rows, 2):
            row(ws, i, [k, v])
        r = len(rows) + 3
        header(ws, r, ["移除的 DR", "是否錨點", "Q 改變的 DR", "M τ_b", "M 最大名次變動", "P τ_b", "P 最大名次變動"])
        for x in sv["dr_set"]["items"]:
            r += 1
            if x.get("status") != "ok":
                row(ws, r, [x["removed"], x.get("status")])
                continue
            row(ws, r, [x["removed"], "是" if x["anchor_removed"] else "否", ", ".join(x["q_changed"]), x["tau_b_m"],
                        x["max_shift_m"], x["tau_b_p"], x["max_shift_p"]])
        if sv.get("weighted_additive"):
            r += 2
            header(ws, r, ["α", "β", "與核准 α 排序相同", "τ_b"] + model["dr_ids"])
            for x in sv["weighted_additive"]["per_alpha"]:
                r += 1
                row(ws, r, [x["alpha"], x["beta"], "是" if x["same_order_as_approved"] else "否", x["tau_b_vs_approved"]]
                    + [x["ranks"][d] for d in model["dr_ids"]])
        if sv.get("full_set_qfd"):
            f = sv["full_set_qfd"]
            r += 2
            header(ws, r, ["DR（含被排除者）", "h_j", "Q_j", "QFD-only 名次", "是否被排除"])
            for d in sorted(f["h"], key=lambda k: f["qfd_only_rank"][k]):
                r += 1
                row(ws, r, [d, f["h"][d], f["q"][d], f["qfd_only_rank"][d], "是" if d in f["readded"] else "否"])
        widths(ws, [22, 60, 30, 12, 16, 12, 16])
