"""SMPF_Results.xlsx sheets of a post-run review (engine 0.9.3, development; not ratified).

研究者決策表   the decision table (same rows as PDF page 9); the "blocks" field is computed from the shared registry
               (0.9.6: under the adopted G4-RC-0.2 it follows the criterion each linked item is held under)
強制覆核紀錄   one pending record per mandatory review, with empty reviewer / time / outcome columns to fill in
UR缺口重評     the partially addressed URs with their missing sub-aspects and whether an existing DR can be improved
歷史例外稽核   approved exceptions and unverified closures counted from the registry (neither is a repair)
0.9.4:
事後更正紀錄       the researcher's recorded post-run corrections, each with whether the current state holds it
設計假設驗證計畫   every unconfirmed design assumption: provenance, evidence / counter-evidence, verification plan
G4發布準則（提案）  the release criteria (G4-RC-0.2 since 0.9.5) evaluated on this state; named
                    G4發布準則（已採用） once the researcher's adoption (PRR-D14) is recorded (0.9.6)
"""
from __future__ import annotations

from openpyxl.styles import Font, PatternFill

from ..post_run_review import MANDATORY_ZH, MR_STATUS_ZH, PV_STATUS_ZH, conditions_text, decision_rows

RED = Font(color="C00000", bold=True)
YELLOW = PatternFill("solid", fgColor="FFFF00")
STATUS_ZH = {"complete": "完整結果", "partial": "部分結果", "blocked_diagnostic": "封鎖／診斷結果"}

COV_ZH = {"full": "完整", "partial": "部分", "unaddressed": "未回應"}


def review_sheets(wb, model, header, row, widths) -> None:
    from ..post_run_review import blocks_header, blocks_note
    rv = model.get("review")
    au = model.get("audit")
    rc = model.get("release_criteria")
    if rv:
        ws = wb.create_sheet("研究者決策表")
        ws["A1"] = (f"事後審查 {rv['review_id']}（基準 revision {rv['base'].get('revision_id')}）｜"
                    f"{rv['prepared_by'].get('note')}｜{blocks_note(rc)}")
        ws["A1"].font = Font(bold=True)
        header(ws, 3, ["決策編號", "議題", "證據", "建議處置（尚未決定的部分由研究者決定）", "對 UR／DR 覆蓋的影響",
                       blocks_header(rc), "相關議題ID", "研究者決定（填寫）", "決定者／時間（填寫）",
                       # 0.9.5: computed from the recorded decisions, never typed
                       "決定狀態（依已記錄的決定）", "已記錄的研究者決定", "仍待決定的議題ID", "待原型驗證的議題ID"])
        drows = decision_rows(rv, model["registry"], model.get("corrections"), rc)
        for i, d in enumerate(drows, 4):
            row(ws, i, [d["decision_id"], d["issue"], d["evidence"], d["proposed_action"], d["ur_dr_impact"], d["blocks"],
                        "、".join(d["linked_issue_ids"]) or "—", None, None, d["status_zh"],
                        "；".join(d["recorded"]) or "—", "、".join(d["still_open_ids"]) or "—",
                        "、".join(d["prototype_ids"]) or "—"])
            if d["blocks"].startswith("是（確認錯誤"):
                ws.cell(row=i, column=6).font = Font(color="C00000", bold=True)
            if d["status"] != "decided":
                ws.cell(row=i, column=10).fill = YELLOW
        from ..post_run_review import decision_status_text
        ws["A2"] = decision_status_text(drows)  # above the table: rows below it are read as decisions
        widths(ws, [11, 40, 34, 50, 30, 22, 30, 24, 20, 18, 50, 30, 30])
        ws.freeze_panes = "B4"

        ws = wb.create_sheet("強制覆核紀錄")
        header(ws, 1, ["覆核紀錄", "設計要求", "類別", "狀態", "已記錄的風險", "待設計團隊決定的規格", "覆核問題",
                       "Evidence ID", "決策編號", "覆核者（填寫）", "角色（填寫）", "時間（填寫）", "結果（填寫）",
                       "條件／修改要求（填寫）",
                       # 0.9.4: a design-risk review now is not the validation of an implemented product later
                       "設計風險覆核範圍（分析階段，現在）", "可選結果", "實作產品驗證（原型階段，之後）", "產品驗證狀態",
                       # 0.9.5: risk-bound specification items and the submission record
                       "風險相關規格（須在本覆核內決定或列為條件）", "規格決定（覆核者）", "提交紀錄"])
        for i, r in enumerate(rv.get("mandatory_reviews") or [], 2):
            row(ws, i, [r["review_id"], r["requirement_id"], "、".join(MANDATORY_ZH.get(c, c) for c in r["categories"]),
                        MR_STATUS_ZH[r["status"]], "\n".join(r.get("risks_on_record") or []),
                        "\n".join(r.get("open_items") or []), "\n".join(r.get("review_questions") or []),
                        ", ".join(r.get("evidence_ids") or []), r.get("decision_id"), r.get("reviewer_id"),
                        r.get("reviewer_role"), r.get("reviewed_at"), r.get("outcome"), conditions_text(r.get("conditions")),
                        (r.get("design_risk_review") or {}).get("scope"),
                        "\n".join((r.get("design_risk_review") or {}).get("decision_options") or []),
                        (r.get("product_validation") or {}).get("plan"),
                        PV_STATUS_ZH.get((r.get("product_validation") or {}).get("status")),
                        "\n".join(r.get("bound_spec_items") or []) or "—",
                        "\n".join(f"{x.get('item')}：{x.get('resolution')}｜{x.get('text')}" for x in r.get("spec_resolutions") or [])
                        or "—", r.get("recorded_ref") or ("審查檔標示完成，但未經提交，不算覆核" if r.get("unsubmitted_completion")
                                                          else "—")])
        n = len(rv.get("mandatory_reviews") or []) + 3
        ws.cell(row=n, column=1, value="狀態「待覆核」＝紀錄已備妥、尚未覆核、未核准。G4 的接受只確認「須另行覆核」，不是覆核結果。"
                                     "低名次不得刪除強制要求。")
        ws.cell(row=n + 1, column=1, value="設計風險覆核＝現在對設計規格與已記錄風險的覆核，可由具名覆核者完成；實作產品驗證＝原型做出來後"
                                         "的測試，現在無法完成，也不能用設計風險覆核代替。")
        ws.cell(row=n + 2, column=1, value="覆核結果只由具名且獨立的覆核者以自己的身分提交（post-run-correction submit "
                                         "--review-outcome）才生效；審查檔或本表的填寫欄不會使覆核生效。")
        widths(ws, [10, 8, 10, 22, 50, 40, 50, 30, 10, 14, 12, 14, 12, 30, 50, 34, 50, 18, 34, 40, 34])

        ws = wb.create_sheet("UR缺口重評")
        header(ws, 1, ["UR", "優先", "子面向", "子面向內容", "子面向來源", "Evidence ID", "覆蓋", "回應的 DR", "缺少什麼",
                       "既有 DR 能否合理改進", "需要的步驟", "建議", "決策編號"])
        r = 2
        for u in rv.get("ur_reassessment") or []:
            for k, a in enumerate(u.get("sub_aspects") or []):
                row(ws, r, [u["need_id"], "★" if u.get("priority") else "", a["id"], a["text"], u.get("sub_aspect_source"),
                            ", ".join(a.get("evidence_ids") or []) or "（見 G1 紀錄）", COV_ZH.get(a.get("coverage"), a.get("coverage")),
                            ", ".join(a.get("drs") or []) or "（無）", a.get("missing") or "—",
                            u.get("existing_dr_improvement") if k == 0 else "", u.get("requires") if k == 0 else "",
                            u.get("recommendation") if k == 0 else "", u.get("decision_id") if k == 0 else ""])
                r += 1
        ws.cell(row=r + 1, column=1, value="不新增設計要求；子面向只依 UR 文字與既有證據拆解。改進既有 DR 須授權 G2 局部修訂，"
                                         "並依引擎流程重判 r、重算與重新確認 G3、G4。")
        widths(ws, [7, 5, 9, 26, 22, 30, 10, 14, 44, 44, 34, 34, 10])
        ws.freeze_panes = "C2"

    if au:
        ws = wb.create_sheet("歷史例外稽核")
        header(ws, 1, ["類別", "數量", "依 Gate", "細分", "說明"])
        ae, cu, rvf = au["approved_exception"], au["closure_unverified"], au["resolved_verified"]
        fmt = lambda d: "、".join(f"{k} {v}" for k, v in d.items())  # noqa: E731
        rows = [["核准的非阻擋例外", ae["count"], fmt(ae["by_gate"]),
                 f"依代碼：{fmt(ae['by_code'])}｜成批接受：{fmt(ae['batch_accepts'])}｜目前檢核仍偵測 "
                 f"{ae['condition_still_detected']}｜連到待研究者決定 {ae['linked_to_open_decision']}", ae["statement"]],
                ["不再出現但修正未證實", cu["count"], fmt(cu["by_gate"]),
                 f"原因：{fmt(cu['by_reason'])}｜歷史分類為紅字 {cu['red_class_history']}（目前未標記）", cu["statement"]],
                ["已修正並驗證", rvf["count"], "", "整份輸出層級比對：" + ("、".join(rvf["envelope_level"]) or "無"),
                 rvf["statement"]],
                ["是否被寫成已修正", "", "", "見匯出檢查 REPAIR_LABELS", au["reported_as_repair"]["statement"]]]
        for i, x in enumerate(rows, 2):
            row(ws, i, x)
        widths(ws, [20, 8, 22, 80, 70])


def correction_sheets(wb, model, header, row, widths) -> None:
    """0.9.4: 事後更正紀錄, 設計假設驗證計畫 and G4發布準則（提案）."""
    from .decision_pages import _correction_text
    corr = model.get("corrections") or []
    if corr:
        ws = wb.create_sheet("事後更正紀錄")
        ws["A1"] = ("研究者決定的事後更正：只改列出的欄位，由引擎依決定直接套用（未執行模型或提示），在 Run 副本上寫成新版本；"
                    "原 Run 與先前版本保留。")
        ws["A1"].font = Font(bold=True)
        header(ws, 3, ["更正編號", "操作", "決策編號", "類型", "更正內容", "原值", "新值", "理由", "決定者", "角色", "時間",
                       "決定紀錄", "G2 重檢", "驗證"])
        for i, c in enumerate(corr, 4):
            row(ws, i, [c["correction_id"], c["op_id"], c["decision_id"], c["type"], _correction_text(c),
                        "；".join(f"{k}={v}" for k, v in (c.get("expect") or {}).items()) or "—（只記錄決定）",
                        ("；".join(f"{k}={v}" for k, v in (c.get("set") or {}).items())
                         + (f"；option={c['option']}" if c.get("option") else "")
                         + (f"；outcome={c['outcome']}" if c.get("outcome") else "")
                         + (f"；adopt={c['adopt']}" if c.get("adopt") else "")).strip("；") or "—",
                        c.get("rationale"), c.get("reviewer_id"),
                        c.get("reviewer_role"), c.get("decided_at"), c["decision_ref"], c.get("recheck_ref") or "—",
                        (("已記錄（覆核結果，不改 G2 欄位）" if c["type"] == "mandatory_review_result" else "已記錄（決定，不改 G2 欄位）") if c["verified"] and c["type"] in ("decision_record",
                                                                         "mandatory_review_result") else
                         "已驗證" if c["verified"] else f"已由 {c['superseded_by']} 取代（紀錄保留）" if c.get("superseded_by")
                         else "未驗證：目前狀態未見更正值")])
            if not c["verified"] and not c.get("superseded_by"):
                ws.cell(row=i, column=14).font = RED
        widths(ws, [24, 10, 10, 18, 50, 40, 50, 50, 14, 12, 22, 34, 34, 12])
    from ..post_run_review import blocks_header
    rc = model.get("release_criteria")
    hyp = (model.get("hypotheses") or []) if model.get("review") else []  # listed with the review's plans
    if hyp:
        ws = wb.create_sheet("設計假設驗證計畫")
        ws["A1"] = (f"未證實的設計假設 {len(hyp)} 項（取自今日完整性檢核，不會因分類而消失；不自動關閉）。驗證計畫為 Claude 起草，"
                    "研究者可修改；門檻一律由所列決定者核定，本表不提出數值。")
        ws["A1"].font = Font(bold=True)
        header(ws, 3, ["議題ID", "DR", "假設 #", "假設", "狀態", "支持證據", "反證", "相關風險", "緩解成效", "來源", "分類",
                       "決策編號", "驗證方法", "觀察指標", "判準決定者", "時機", "備註", "DR 驗收條件（G2 原文）",
                       blocks_header(rc), "議題狀態"])
        for i, h in enumerate(hyp, 4):
            vp = h["verification_plan"] or {}
            row(ws, i, [h["issue_id"], h["requirement_id"], h["index"], h["assumption"], h["status"],
                        ", ".join(h["evidence_ids"]) or "（無）", ", ".join(h["counter_evidence_ids"]) or "—",
                        h["risk_ref"] or "—", h["mitigation_effectiveness"] or "—", h["provenance"], h["triage_zh"],
                        h["decision_id"] or "—", vp.get("method") or "（尚無驗證計畫）", vp.get("measure"),
                        vp.get("threshold_owner"), vp.get("timing"), vp.get("note"), h["dr_verification"], h["blocks"],
                        h["registry_status"]])
            for col in (1, 4):
                cell = ws.cell(row=i, column=col)
                if h["marker"] == "red":
                    cell.font = RED
                elif h["marker"] == "yellow":
                    cell.fill = YELLOW
        widths(ws, [16, 6, 6, 40, 14, 30, 24, 22, 12, 34, 22, 10, 34, 40, 24, 22, 30, 60, 26, 14])
        ws.freeze_panes = "D4"
    if rc:
        from ..release_criteria import STATUS_ZH as RC_STATUS_ZH
        # 0.9.6: once adopted the sheet is no longer a proposal; the status wording is the analysis label
        ws = wb.create_sheet("G4發布準則（已採用）" if rc["binding"] else "G4發布準則（提案）")
        ws["A1"] = (f"{rc['version']}（已由研究者採用：{rc['adopted_by']}；分析狀態依本準則判定）" if rc["binding"] else
                    f"{rc['version']}（尚未經提交機制採用，不具約束力）：本表只試算；交付檔的分析狀態仍依現行規則"
                    f"（目前：{model['analysis']['label_zh']}）。採用與否由研究者決定（PRR-D14）。")
        ws["A1"].font = Font(bold=True)
        ws["A2"] = (f"本準則判定：{model['analysis']['label_zh']}" if rc["binding"] else
                    f"若採用，本狀態會是：{RC_STATUS_ZH[rc['would_be_status']]}")
        header(ws, 4, ["準則", "類別", "是否阻擋分析完成", "內容", "結果" if rc["binding"] else "試算結果", "未決項目數",
                       "未決議題ID"])
        zh = {"pass": "通過", "fail": "未通過", "visible": "可見（不阻擋）"}
        for i, c in enumerate(rc["criteria"], 5):
            row(ws, i, [c["id"], c["group_zh"], "是" if c["blocks_complete"] else "否", c["text_zh"], zh[c["status"]],
                        c["open_count"], "、".join(c["open_items"][:30]) + ("…" if len(c["open_items"]) > 30 else "")])
        widths(ws, [8, 30, 10, 60, 14, 10, 80])


def criteria_sheets(wb, model, header, row, widths) -> None:
    """0.9.5: the specification register (L4) and the review conditions (L5) of G4-RC-0.2, plus the three layers.
    Everything still open in prototype validation stays listed; nothing here closes it."""
    rc = model.get("release_criteria")
    if not rc:
        return
    ws = wb.create_sheet("待定規格登錄")
    ws["A1"] = ("設計團隊決定的規格項（L4）：每項列決定者與時機，或負責決定的強制覆核。值空白＝尚未決定，不是 0；這些值不進 r、k、SOC。"
                + ("" if rc["binding"] else "決定者與時機要經研究者提交 PRR-D14 後才登錄。"))
    ws["A1"].font = Font(bold=True)
    header(ws, 3, ["規格ID", "DR", "規格項", "目前值", "決定者", "時機", "負責的強制覆核", "狀態", "覆核內的決定", "備註", "登錄紀錄"])
    for i, s in enumerate(rc["spec_register"], 4):
        res = s.get("resolution") or {}
        row(ws, i, [s["id"], s["requirement_id"], s["item"], s["value"] if s["value"] is not None else "（空白，待決定）",
                    s["decision_maker"] or "（未登錄）", s["timing_zh"] or "（未登錄）", s["resolve_in"] or "—", s["state_zh"],
                    (f"{res.get('resolution')}｜{res.get('text')}" if res else "—"), s.get("note") or "—",
                    s.get("decision_ref") or "—"])
        if s["state"] != "resolved_in_review":
            ws.cell(row=i, column=8).fill = YELLOW
    widths(ws, [34, 6, 30, 30, 26, 22, 14, 26, 40, 50, 40])
    ws.freeze_panes = "D4"

    ws = wb.create_sheet("覆核條件追蹤")
    ws["A1"] = ("通過的強制覆核所附條件（L5）：逐項追蹤負責人與期限；安全相關條件須在原型建置前或受測者參與前完成；不自動關閉。"
                + ("" if rc["conditions"] else "目前沒有已提交的覆核，所以沒有條件。"))
    ws["A1"].font = Font(bold=True)
    header(ws, 3, ["條件ID", "覆核紀錄", "條件內容", "負責人", "期限", "安全相關", "狀態", "覆核者"])
    for i, c in enumerate(rc["conditions"], 4):
        row(ws, i, [c["id"], c["review_id"], c["text"], c["owner"], c["due_zh"], "是" if c["safety"] else "否",
                    c["status_zh"], c["reviewer"]])
        ws.cell(row=i, column=7).fill = YELLOW
    widths(ws, [18, 12, 60, 20, 24, 8, 30, 26])

    ws = wb.create_sheet("三層狀態")
    header(ws, 1, ["層次", "狀態"])
    an = model.get("analysis") or {}
    row(ws, 2, ["判定規則", an.get("rule_zh") or "現行規則"])
    for i, lay in enumerate(rc["layers"].values(), 3):
        row(ws, i, [lay["label_zh"], lay.get("status_zh")])
    widths(ws, [40, 110])
