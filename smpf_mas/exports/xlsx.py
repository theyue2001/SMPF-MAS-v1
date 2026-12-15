"""SMPF_Results.xlsx: editable House of Quality and full calculation record.

* "系統值" columns hold the values the pinned calculator produced (authoritative).
* "公式重算" columns re-express the same approved formulas in Excel so the team
  can edit inputs and see the effect. Blank inputs yield "未評估", max=min yields
  "STOP: max=min"; nothing is silently treated as 0. A check column flags any
  difference from the system value.
"""
from __future__ import annotations

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter as L

from .model import CATEGORY_ZH, LEVEL_ZH, METHOD_ZH, rating_source_text
from .review import (REVIEW_STATE_ZH, STATEMENT_SENS, dr_trace_rows, findings_text, ranking_rows, roof_summary,
                     top_k_overlap, ur_trace_rows)

HEAD = PatternFill("solid", fgColor="D9D9D9")
INPUT = PatternFill("solid", fgColor="FFF2CC")
SYSTEM = PatternFill("solid", fgColor="E2EFDA")
THIN = Side(style="thin", color="999999")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
WRAP = Alignment(wrap_text=True, vertical="top")
REVIEW = PatternFill("solid", fgColor="FCE4D6")  # 0.5.2: rows that need a person's review
SPEC_SOURCE_ZH = {"user_statement": "使用者原文", "design_derivation": "設計推導", "design_team_decision": "設計團隊決策",
                  "external_standard": "外部規範"}
SPEC_STATUS_ZH = {"candidate": "候選", "approved": "核准"}
COVERAGE_ZH = {"full": "完整 full", "partial": "部分 partial", "unaddressed": "未回應 unaddressed",
               "uncertain": "不確定 uncertain"}
SUPPORT_ZH = {"direct": "直接需求", "inferred": "合理推論", "insufficient": "證據不足"}
DISPOSITION_ZH = {"kept": "保留", "merged": "合併", "split": "拆分", "not_carried": "未納入"}
SCREEN_ZH = {"no_flag": "無旗標", "synergy": "顯著協同", "conflict": "可能衝突", "dependency": "重要依賴",
             "uncertain": "不確定", "high_risk": "高風險"}


def _header(ws, row, values, col=1):
    for i, v in enumerate(values):
        c = ws.cell(row=row, column=col + i, value=v)
        c.font, c.fill, c.border, c.alignment = Font(bold=True), HEAD, BOX, WRAP


def _row(ws, row, values, col=1, fill=None):
    for i, v in enumerate(values):
        c = ws.cell(row=row, column=col + i, value=v)
        c.border, c.alignment = BOX, WRAP
        if fill is not None:
            c.fill = fill


def _widths(ws, widths):
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[L(i)].width = w


def write_xlsx(model: dict, path) -> None:
    wb = Workbook()
    ids = model["ids"]
    m, n = len(model["needs"]), len(model["dr_ids"])
    drs = model["dr_ids"]

    # ---------------------------------------------------------------- README
    ws = wb.active
    ws.title = "說明"
    ws["A1"] = "SMPF_Results.xlsx — 可編輯品質屋與完整計算紀錄"
    ws["A1"].font = Font(bold=True, size=14)
    if model.get("dev_test"):  # 0.5.1
        ws["A2"] = "開發測試結果｜模擬資料，非正式研究證據；權重為開發測試參數，不可作為正式案例結論"
        ws["A2"].font = Font(bold=True, size=11, color="C00000")
    quality = model.get("layout") == "decision" and model.get("analysis") is not None
    # 0.9.0: in the decision layout no bare FINAL label (this row only says whether a decision is recorded); the
    # legacy layout keeps the v0.10 row unchanged
    _state = ((("已有設計團隊決策紀錄（是否為完整結果見「分析狀態」）" if model["status"] == "FINAL" else
                "DRAFT：尚無設計團隊決策，不可作為最終成果") if quality else
               model["status"] + ("（尚無設計團隊決策，不可作為最終成果）" if model["status"] == "DRAFT" else ""))
              + ("（開發測試結果：模擬資料，非正式研究證據）" if model.get("dev_test") else ""))
    if model.get("r3"):  # engine 0.19.0 (R3 B7, D01)
        _state = model["status"] + "｜最終排序：研究者預登錄排序政策（乘法式 M）"
    rows = [("狀態", _state),
            ("case_id", ids["case_id"]), ("run_id", ids["run_id"]), ("實驗條件", ids["condition"]),
            ("method_version", ids["method_version"]), ("formula_version", ids["formula_version"]),
            ("計算模組 SHA-256", ids["scoring_sha256"]), ("引擎版本", ids["engine_version"]),
            ("輸入資料雜湊", ids["input_hash"]), ("決策編號", ids["decision_id"]),
            ("決策版本", ids["decision_version"]), ("產生時間", ids["generated_at"]),
            ("案例名稱", model["case"]["title"]), ("案例類型", model["case"]["case_type"]),
            ("規則版本（手冊）", model.get("handbook_rules") or "v0.10")]
    # Round 6B (E): the identifiers the PDF footer / version rows also show (execution label and kind, export sequence,
    # manual version, mode) so the two files expose the same set
    from . import identifiers as _ident
    _shown = {"執行標籤（execution label）", "執行性質", "此執行第幾次匯出", "手冊版本", "評估模式"}
    rows += [(k, v) for k, v in _ident.rows(ids) if k in _shown]
    if model.get("ur_limit_trial"):  # 0.7.0: the UR count passed G1 only through the researcher's per-UR review
        t = model["ur_limit_trial"]
        rows.append(("UR 數量規則（開發試行）", f"{t['policy_id']}（{t['status']}）：{t['formal_urs']} 項 UR 經研究者逐項審查 "
                                         f"{t['review_decision_id']} 放行；非正式評估規則"))
    if model.get("sandbox"):  # 0.6.2 (RD-ULC-20261118): pilot sandbox marking, first rows of the description sheet
        sb = model["sandbox"]
        rows = [("PILOT SANDBOX", sb["banner"]), ("沙盒來源 Run", sb["parent_run_id"]),
                ("沙盒決議編號", f"{sb['decision_id']}（{sb['approved_by']}，{sb['forked_at']}）")] + rows
        ws["A2"] = "PILOT SANDBOX — 非 G1 核准結果；試行用途，不是正式評估成果" + (
            "｜開發測試結果：模擬資料" if model.get("dev_test") else "")
        ws["A2"].font = Font(bold=True, size=11, color="C00000")
    if model.get("layout") == "decision":  # engine 0.8.0 (CSI-0.1 P2-8): complete / partial, final / provisional
        rs = model["csi_report"]["result_status"]
        rows.insert(0, ("結果狀態", rs["label_zh"] + ("" if rs["completeness"] == "complete" else
                                                     "（原因見「結果狀態」工作表）")))
    if quality:  # engine 0.9.0: analysis status + revision / export identity (no bare FINAL)
        from .annotate import analysis_rows
        rows[1:1] = analysis_rows(model)
    from .v0108 import summary_rows  # 0.10.0: current validity / FINAL eligibility / SOC provenance / verification
    rows += summary_rows(model)
    if model.get("not_final_reasons"):
        rows.insert(0, ("非正式最終結果", "；".join(model["not_final_reasons"])))
    if model.get("r3"):  # engine 0.19.0 (R3 B7, R10 / R09 / D01): the R3 release, rating source and ranking policy
        from .. import r3_export as _rx
        _rel = model["r3"]["release"]
        rows[0:0] = [("R3 發布狀態", _rx.ANALYSIS_ZH[_rel["analysis_status"]] + "｜產品驗證 not_validated｜正式資格："
                      + ("符合" if _rel["formal_eligibility"]["eligible"] else "不符合（見「R3發布狀態」）")),
                     ("評分來源", ("k 與 SOC＝目標使用者獨立評分的算術平均（不是共識），經研究者核准；沒有 AI 候選"
                                  + ("｜含 SIMULATED_PARTICIPANT_RATINGS 模擬值（開發產生器，不是使用者評分）"
                                     if model["r3"]["ratings"]["simulated"] else ""))
                      if model["r3"]["ratings"].get("independent_mean") else
                      ("k 與 SOC＝使用者共識（R09），由研究者錄入並確認；沒有 AI 候選"
                       + ("｜含 SIMULATED_USER_CONSENSUS 模擬值（開發產生器，不是使用者評分）"
                          if model["r3"]["ratings"]["simulated"] else ""))),
                     ("排序政策", _rx.POLICY_ZH)]
    for i, (k, v) in enumerate(rows, 3):
        _row(ws, i, [k, v])
        if k in ("非正式最終結果", "SOC 模擬值"):
            ws.cell(row=i, column=2).font = Font(color="C00000", bold=True)
        if quality and str(k).startswith("議題標記") and model["registry"]["open_red"]:
            ws.cell(row=i, column=2).font = Font(color="C00000", bold=True)  # 0.9.4: same red as the PDF
    notes = ["綠底「系統值」＝固定 Python 計算模組在本次執行產生的正式值（權威值）。",
             "黃底欄位＝可編輯輸入；「公式重算」欄位以相同公式即時重算，" + ("供研究者試算（不改變正式值）。" if model.get("r3")
                                                              else "供設計團隊試算。"),
             "空白＝未評估，公式回傳「未評估」，不會當成 0；Min–Max 兩端相等時回傳「STOP: max=min」。",
             "QFD-only、乘法式 M、加權加法式 P 三種排序全部保留；" + ("最終方法由研究者預登錄排序政策決定：乘法式 M（D01）。"
                                                         if model.get("r3") else "最終方法只由設計團隊決策紀錄決定。"),
             "本檔與 SMPF_Quality_House.pdf 以相同 case_id、run_id、method_version 與決策版本對照。",
             "系統內部 JSON 與 Execution Log 留存於執行目錄，不屬正式交付成果。",
             "「排序摘要」＝依" + ("預登錄排序政策（乘法式 M）" if model.get("r3") else "設計團隊選定方法")
             + "排列的精簡清單，並列 QFD-only／M／P 名次與名次差（0.5.2）。",
             "「追溯鏈DR」「追溯鏈UR」＝原始證據 → UR → DR → SOC → 排序的追溯與審查狀態；"
             "標【原始證據】者為受訪者資料，標【代理詮釋】者為代理產生的敘述或理由（0.5.2）。"]
    notes.append((model.get("ranking_policy") or {}).get("label_zh") or "")  # 0.11.1 RD-RANKING-STAGE-20261122
    if model.get("evidence_provenance"):
        notes.append(model["evidence_provenance"])  # 0.11.2 researcher's declaration of what the evidence is
    if model.get("v0107"):  # 0.6.0 handbook v0.10.7
        notes += ["手冊 v0.10.7：乘法式 M 為主要聯合排序，加權加法式 P 為敏感度分析；QFD-only 保留比較。",
                  "「設計要求DR」分頁：A 欄 DR ID、B 欄核心解方名稱、C 欄詳細說明，其餘欄位順延。",
                  "「候選UR對照」「UR覆蓋」「關係理由」「負向影響」「屋頂初篩」＝ v0.10.7 G1/G2 檢核紀錄"
                  + (f"（UR≤{model['v0107']['ur_limit']}、DR≤{model['v0107']['dr_limit']}" if model['v0107']['ur_limit']
                     else "（手冊 v0.10.8：UR、DR 皆無數量上限")
                  + "；k 錨點、r 錨點、屋頂初篩規則為候選，須試行校準）。"]
    if model.get("v0108") is not None:  # 0.10.0 handbook v0.10.8
        notes += ["手冊 v0.10.8：「證據稽核」「UR分類理由」「DR轉譯鏈」「關係理由（結構化）」「Gate有效性」「SOC來源狀態」"
                  "「獨立驗算」「穩健性分析」為 v0.10.8 紀錄；穩健性分析為描述性，不改變任何已核准值。",
                  "QFD 關係：0＝已評估、確認無正向關係；空白／未評估＝未評估，永不當成 0。"]
    if quality:  # 0.9.3
        notes += ["紅字＝確認錯誤；亮黃底只標在有問題的欄位（設計假設、規格項、覆蓋判定、強制覆核），不把整個 UR／DR 標黃；"
                  "UR／DR 編號儲存格的註解列出它的欄位層級議題（0.9.3）。"]
        if model.get("drafts_submitted"):
            notes.append("原紀錄中 Claude 起草文字所附的「審閱後才生效」註記，研究者提交後已過時；本檔改寫為實際生效狀態，"
                         "原文保存在 Run 的 Shared Memory（「指示原文」欄不改）（0.9.3）。")
        if model.get("review"):
            rv = model["review"]
            notes.append(f"事後審查 {rv['review_id']}（基準 revision {rv['base'].get('revision_id')}）：分類、強制覆核紀錄、"
                         "UR 缺口重評與研究者決策表見「研究者決策表」「強制覆核紀錄」「UR缺口重評」「歷史例外稽核」；"
                         "Claude 起草，不是人工決定，沒有核准或關閉任何議題（0.9.3）。")
    for i, t in enumerate(notes, len(rows) + 4):
        ws.cell(row=i, column=1, value=t)
    _widths(ws, [22, 90])

    _ranking_summary_sheet(wb, model)

    # ---------------------------------------------------------------- UR
    ws = wb.create_sheet("使用者需求UR")
    _header(ws, 1, ["UR", "需求描述", "經驗層次（主）", "設計面向（主）", "次分類", "Evidence ID",
                    "重要度 k (1–5)", "k 來源／程序", "k provenance", "k 分數來源",
                    "k 審核狀態", "k 依據證據（AI）", "k 理由（AI）"])
    for i, nd in enumerate(model["needs"], 2):
        _row(ws, i, [nd["need_id"], nd["text"], LEVEL_ZH[nd["experience_level"]],
                     CATEGORY_ZH[nd["design_category"]],
                     ", ".join([LEVEL_ZH.get(x, x) for x in nd["secondary_levels"]] +
                               [CATEGORY_ZH.get(x, x) for x in nd["secondary_categories"]]),
                     ", ".join(nd["evidence_ids"]), nd["k"], nd["k_source"], nd["k_provenance"],
                     nd.get("k_score_source"), nd.get("k_review_status"), ", ".join(nd.get("k_evidence_ids") or []),
                     nd.get("k_rationale")])
    _widths(ws, [8, 40, 12, 12, 14, 18, 12, 36, 16, 14, 18, 18, 40])

    # ---------------------------------------------------------------- Evidence
    ws = wb.create_sheet("證據Evidence")
    _header(ws, 1, ["Evidence ID", "證據類型", "來源類型", "source_id", "來源定位", "同意狀態", "狀態", "被引用於", "摘錄",
                    "證據性質"])
    for i, e in enumerate(model["evidence"], 2):
        _row(ws, i, [e["evidence_id"], e["evidence_type"], e["source_type"], e["source_id"], e["source_locator"],
                     e["consent_status"], e["status"], ", ".join(e["cited_by"]),
                     e["excerpt"] if e["excerpt"] is not None else "（未匯出摘錄）",
                     "原始證據（使用者資料）" if e.get("primary_user_evidence", True) else "研究者推論（非使用者原話）"])
    _widths(ws, [12, 16, 12, 12, 30, 22, 10, 18, 50, 18])

    # ---------------------------------------------------------------- DR
    # 0.6.0 handbook v0.10.7: A = DR ID, B = single core solution name, C = detailed description; the other
    # columns follow (no other sheet refers to this one, so no cross-sheet reference moves)
    ws = wb.create_sheet("設計要求DR")
    _header(ws, 1, ["DR ID", "核心解方名稱", "詳細說明", "主要 UR", "次要 UR", "對應 UR（r>0 全部）", "Evidence ID",
                    "設計目的", "觸發情境／適用條件", "系統行為", "可觀察結果", "驗收方式", "規格項目（來源｜狀態）",
                    "未定之處", "必備覆核標記", "h_j（系統值）", "Q_j（系統值）", "QFD-only 名次"])
    for i, r in enumerate(model["requirements"], 2):
        rid = r["requirement_id"]
        d = r.get("details") or {}
        specs = "；".join(f"{s.get('item')}={s.get('value') if s.get('value') is not None else '未定'}"
                         f"（{SPEC_SOURCE_ZH.get(s.get('source'), s.get('source'))}｜{SPEC_STATUS_ZH.get(s.get('status'), s.get('status'))}）"
                         for s in d.get("specification_items") or [] if isinstance(s, dict))
        _row(ws, i, [rid, r.get("core_name") or "（未提供核心名稱：v0.10.7 之前的 Run）", r["text"],
                     ", ".join(d.get("primary_need_ids") or []) or "—", ", ".join(d.get("secondary_need_ids") or []) or "—",
                     ", ".join(r["linked_need_ids"]), ", ".join(r["evidence_ids"]),
                     d.get("design_objective") or "—", d.get("trigger_context") or "—", d.get("system_behavior") or "—",
                     d.get("observable_result") or "—", d.get("verification") or "—", specs or "—",
                     d.get("open_points") or "—", ", ".join(r["mandatory"]) or "—", model["h"][rid], model["q"][rid],
                     model["qfd_only_rank"][rid]],
             fill=None)
    _widths(ws, [8, 24, 50, 12, 14, 16, 18, 30, 30, 36, 28, 36, 36, 24, 14, 12, 12, 12])
    ws.freeze_panes = "C2"

    # ---------------------------------------------------------------- QFD matrix
    ws = wb.create_sheet("QFD矩陣")
    q = ws
    names = model.get("core_names") or {}
    _header(q, 1, ["UR", "需求描述", "k_i"] + [f"{rid}\n{names[rid]}" if names.get(rid) else rid for rid in drs])
    first, last = 2, m + 1
    for i, nd in enumerate(model["needs"], first):
        _row(q, i, [nd["need_id"], nd["text"]])
        q.cell(row=i, column=3, value=nd["k"]).fill = INPUT
        q.cell(row=i, column=3).border = BOX
        for j, rid in enumerate(drs):
            c = q.cell(row=i, column=4 + j, value=model["relations"].get(f"{nd['need_id']}|{rid}"))
            c.fill, c.border = INPUT, BOX
    rh_sys, rh_f, rq_sys, rq_f, rr_sys, rr_f, rchk = (last + 2 + k for k in range(7))
    labels = {rh_sys: "h_j 系統值（Step 8）", rh_f: "h_j 公式重算", rq_sys: "Q_j 系統值（Step 9 Min–Max）",
              rq_f: "Q_j 公式重算", rr_sys: "QFD-only 名次（系統值）", rr_f: "QFD-only 名次（公式重算）", rchk: "一致性檢查"}
    for r, lab in labels.items():
        q.cell(row=r, column=1, value=lab).font = Font(bold=True)
        q.merge_cells(start_row=r, start_column=1, end_row=r, end_column=3)
    kcol = f"$C${first}:$C${last}"
    c0, c1 = L(4), L(3 + n)
    for j, rid in enumerate(drs):
        col = L(4 + j)
        rng = f"{col}{first}:{col}{last}"
        _row(q, rh_sys, [model["h"][rid]], col=4 + j, fill=SYSTEM)
        terms = "+".join(f"$C${i}*{col}{i}" for i in range(first, last + 1))
        _row(q, rh_f, [f'=IF(COUNT({rng})+COUNT({kcol})<{2 * m},"未評估",{terms})'], col=4 + j)
        _row(q, rq_sys, [model["q"][rid]], col=4 + j, fill=SYSTEM)
        hr = f"${c0}${rh_f}:${c1}${rh_f}"
        _row(q, rq_f, [f'=IF(COUNT({hr})<{n},"未評估",IF(MAX({hr})=MIN({hr}),"STOP: max=min",'
                       f'({col}{rh_f}-MIN({hr}))/(MAX({hr})-MIN({hr}))))'], col=4 + j)
        _row(q, rr_sys, [model["qfd_only_rank"][rid]], col=4 + j, fill=SYSTEM)
        qr = f"${c0}${rq_f}:${c1}${rq_f}"
        # ties within 1E-12 share a rank, as in the pinned calculator's _ranks
        _row(q, rr_f, [f'=IF(ISNUMBER({col}{rq_f}),SUMPRODUCT(ISNUMBER({qr})*({qr}>{col}{rq_f}+1E-12))+1,"—")'], col=4 + j)
        _row(q, rchk, [f'=IF(ISNUMBER({col}{rq_f}),IF(ABS({col}{rq_f}-{col}{rq_sys})<1E-9,"一致","已修改"),"—")'],
             col=4 + j)
    # Round 6B (D): the comment says what the k values actually rest on (never a blanket "researcher approved")
    _kr = (((model.get("v01010") or {}).get("facts") or {}).get("k_review")) or {}
    _kc = "UR 重要度 1–5"
    if _kr:
        _kc += (f"｜證據導出且經研究者審查 {_kr.get('researcher_review')}／{_kr.get('n')}；模擬審查 {_kr.get('simulated_review')}（SIMULATED，非研究者）；"
                f"研究者佔位規則 {_kr.get('rule_placeholder')}（非證據判斷）")
    q.cell(row=1, column=3).comment = Comment(_kc, "SMPF")
    q.cell(row=first, column=4).comment = Comment("r_ij：0=確認無關；1/3/5/7/9；空白=未評估（不得當 0）", "SMPF")
    _widths(q, [8, 36, 8] + [10] * n)
    if model.get("core_names"):  # 0.6.0: DR ID + core name in the header
        q.row_dimensions[1].height = 64
    q.freeze_panes = "D2"

    # ---------------------------------------------------------------- Roof
    ws = wb.create_sheet("屋頂Roof")
    _header(ws, 1, ["DR a", "DR b", "相關", "符號", "理由", "狀態"])
    sym = {"strong_positive": "◎ Strong +", "weak_positive": "○ Weak +", "strong_negative": "# Strong −",
           "weak_negative": "× Weak −", "none": "無", None: "未評估"}
    roof = {tuple(sorted((r["requirement_a"], r["requirement_b"]))): r for r in model["roof"]}
    row = 2
    for a in range(n):
        for b in range(a + 1, n):
            key = (drs[a], drs[b])
            rec = roof.get(tuple(sorted(key)))
            corr = rec["correlation"] if rec else None
            _row(ws, row, [drs[a], drs[b], corr if rec else None, sym[corr],
                           (rec or {}).get("rationale"), (rec or {}).get("status", "未評估")])
            row += 1
    ws.cell(row=row + 1, column=1, value="屋頂相關為質性檢視，不計入 h_j。未評估者保持空白，不虛構關係。")
    _widths(ws, [8, 8, 16, 12, 40, 12])

    # ---------------------------------------------------------------- SOC
    ws = wb.create_sheet("SOC")
    s = ws
    w = model["soc"]["weights"]
    s["A1"], s["A2"], s["A3"] = "w_C 可理解性", "w_M 可管理性", "w_Me 意義感"
    for i, d in enumerate(("comprehensibility", "manageability", "meaningfulness"), 1):
        c = s.cell(row=i, column=2, value=w[d])
        c.fill, c.border = INPUT, BOX
    s["C1"] = "=IF(ABS(B1+B2+B3-1)<1E-9,\"權重和=1\",\"權重和≠1：不可計算\")"
    hdr = ["DR", "C 原始(1–7)", "M 原始(1–7)", "Me 原始(1–7)", "C 正規化 (x−1)/6", "M 正規化", "Me 正規化",
           "SOC_j 公式重算", "SOC_j 系統值", "一致性", "Evidence ID", "系統層級理由", "評分來源（C／M／Me）"]
    _header(s, 5, hdr)
    prov = model["soc"].get("rating_provenance")
    s["E1"] = (("評分來源（R3）：「獨立評分平均」＝目標使用者各自獨立評分的算術平均（不是共識），經研究者核准，附交換檔編號；"
                "「模擬 SIMULATED」＝SIMULATED_PARTICIPANT_RATINGS 開發產生器的值，不是使用者評分。沒有 AI 候選；缺分保持空白，不補分。")
               if model.get("r3") and model["r3"]["ratings"].get("independent_mean") else
               "評分來源（R3，R09）：「使用者共識」＝使用者小組的共識分數，由研究者錄入並確認，附交換檔編號；"
               "「模擬 SIMULATED」＝SIMULATED_USER_CONSENSUS 開發產生器的值，不是使用者評分。沒有 AI 候選；缺分保持空白，不補分。"
               if model.get("r3") else
               "評分來源：「人工審查」＝研究者以 P1（RD-P1-20261109）逐項給的 1–7 分，附審查紀錄版本；"
               "「模擬 SIMULATED」＝開發測試的模擬值，不是研究者或受測者評分；「代理候選」＝SOC 評估代理的候選值。缺分保持空白，不補分。" if prov is not None else
               "評分來源：此執行未記錄（引擎 0.4.4 前計算，或單一 LLM 條件 A）。")
    for i, rid in enumerate(drs, 6):
        rt = model["soc"]["ratings"][rid]
        a = model["soc"]["assessments"].get(rid, {})
        s.cell(row=i, column=1, value=rid).border = BOX
        for j, d in enumerate(("comprehensibility", "manageability", "meaningfulness")):
            c = s.cell(row=i, column=2 + j, value=rt[d])
            c.fill, c.border = INPUT, BOX
        for j, src in enumerate(("B", "C", "D")):
            _row(s, i, [f'=IF(ISBLANK({src}{i}),"未評估",({src}{i}-1)/6)'], col=5 + j)
        _row(s, i, [f'=IF(OR(NOT(ISNUMBER(E{i})),NOT(ISNUMBER(F{i})),NOT(ISNUMBER(G{i})),ABS($B$1+$B$2+$B$3-1)>=1E-9),'
                    f'"未評估",$B$1*E{i}+$B$2*F{i}+$B$3*G{i})'], col=8)
        _row(s, i, [model["soc"]["s"][rid]], col=9, fill=SYSTEM)
        _row(s, i, [f'=IF(ISNUMBER(H{i}),IF(ABS(H{i}-I{i})<1E-9,"一致","已修改"),"—")',
                    ", ".join(a.get("evidence_ids", [])), a.get("system_level_rationale"),
                    rating_source_text(prov, rid)], col=10)
    _widths(s, [14, 11, 11, 11, 14, 11, 11, 14, 12, 10, 18, 40, 44])

    # ---------------------------------------------------------------- Rankings
    ws = wb.create_sheet("三種排序")
    r = ws
    ab = model["integration_weights"]
    r["A1"], r["B1"] = "α（QFD 權重）", ab["alpha"]
    r["A2"], r["B2"] = "β（SOC 權重）", ab["beta"]
    for c in ("B1", "B2"):
        r[c].fill, r[c].border = INPUT, BOX
    r["C1"] = '=IF(ABS(B1+B2-1)<1E-9,"α+β=1","α+β≠1：不可計算")'
    hdr = ["DR", "Q_j 系統值", "SOC_j 系統值", "M_j 系統值", "P_j 系統值", "QFD-only 名次", "乘法 M 名次", "加權加法 P 名次",
           "最終排序（M）位置" if model.get("r3") else "團隊選定方法下位置", "Q_j 公式", "SOC_j 公式", "M_j 公式 (Q×S)", "P_j 公式 (αQ+βS)", "M 名次公式", "P 名次公式", "一致性",
           "最終排序並列標示" if model.get("r3") else "團隊選定方法並列標示"]
    _header(r, 4, hdr)
    f0, f1 = 5, 4 + n
    qrow_f = {rid: rq_f for rid in drs}
    for i, row_ in enumerate(model["rankings"], f0):
        rid = row_["requirement_id"]
        j = drs.index(rid)
        pos = (model["final"] or {}).get("position", {}).get(rid) if model["final"] else None
        _row(r, i, [rid, row_["qfd_normalized"], row_["soc_weighted"], row_["step12_multiplicative_joint_strength"],
                    row_["step13_weighted_additive_score"], row_["qfd_only_rank"], row_["multiplicative_rank"],
                    row_["weighted_additive_rank"], pos if pos is not None else "未決定"])
        for c in range(2, 9):
            r.cell(row=i, column=c).fill = SYSTEM
        soc_row = 6 + drs.index(rid)
        _row(r, i, [f"='QFD矩陣'!{L(4 + j)}{qrow_f[rid]}", f"=SOC!H{soc_row}",
                    f'=IF(AND(ISNUMBER(J{i}),ISNUMBER(K{i})),J{i}*K{i},"未評估")',
                    f'=IF(AND(ISNUMBER(J{i}),ISNUMBER(K{i}),ABS($B$1+$B$2-1)<1E-9),$B$1*J{i}+$B$2*K{i},"未評估")',
                    f'=IF(ISNUMBER(L{i}),SUMPRODUCT(ISNUMBER($L${f0}:$L${f1})*($L${f0}:$L${f1}>L{i}+1E-12))+1,"—")',
                    f'=IF(ISNUMBER(M{i}),SUMPRODUCT(ISNUMBER($M${f0}:$M${f1})*($M${f0}:$M${f1}>M{i}+1E-12))+1,"—")',
                    f'=IF(AND(ISNUMBER(L{i}),ISNUMBER(M{i})),IF(AND(ABS(L{i}-D{i})<1E-9,ABS(M{i}-E{i})<1E-9,'
                    f'N{i}=G{i},O{i}=H{i}),"一致","已修改"),"—")'],
             col=10)
        fin = model["final"]
        tie = "—"
        if fin and fin["tied"].get(rid):
            mates = [x for x in fin["ordered"] if fin["rank"][x] == fin["rank"][rid]]
            tie = f"並列第 {fin['rank'][rid]} 名（{'、'.join(mates)}）"
        _row(r, i, [tie], col=17)
    note = ("並列採競賽名次（1,1,3），與系統計算模組相同；「位置」只為顯示而以 DR 編號排開並列，並列者不代表名次差異。"
            "公式欄供試算；正式名次以系統值與" + ("預登錄排序政策" if model.get("r3") else "設計團隊決策紀錄") + "為準。")
    r.cell(row=f1 + 2, column=1, value=note)
    _widths(r, [8, 11, 11, 11, 11, 11, 11, 13, 14, 10, 10, 13, 15, 11, 11, 10, 24])
    r.freeze_panes = "B5"

    _trace_sheets(wb, model)

    # ---------------------------------------------------------------- Decision
    # engine 0.19.0 (R3 B7, D01): an R3 run has no design-team method decision; its pre-registered ranking policy is
    # the R3 sheet 「排序政策」, so this legacy sheet is not written
    if not model.get("r3"):
        ws = wb.create_sheet("團隊決策")
        d = model["decision"]
        _header(ws, 1, ["欄位", "內容"])
        if d:
            items = [("決策編號", d["decision_id"]), ("決策版本", d["decision_version"]),
                     ("採用方法", METHOD_ZH[d["method"]]), ("核准角色", d["approved_by_role"]),
                     ("核准人（匿名代號）", d["approved_by"]), ("設計目標", d["design_goal"]), ("理由", d["reason"]),
                     ("方法版本", d["method_version"]), ("SOC 權重", str(d["soc_weights"])),
                     ("α/β", str(d["integration_weights"])), ("決策時間", d["decided_at"]),
                     ("預先登錄（預註冊）", "是" if d["preregistered"] else "否"),
                     ("合成測試決策", "是（非研究核准）" if d.get("synthetic_test_only") else "否"),
                     ("最終排序", " > ".join(model["final"]["ordered"]))]
        else:
            items = [("狀態", "尚無設計團隊決策：三種排序已計算，最終方法未選定（DRAFT）")]
        for k, wa in (("SOC 權重核准", model["weight_approvals"]["soc"]),
                      ("α/β 核准", model["weight_approvals"]["integration"])):
            if wa:
                items.append((k, f"{wa['decision_id']} / {wa['approved_by_role']} / {wa['approved_at']} / {wa['provenance']}"
                         + (" / 開發測試參數（非正式案例權重）" if wa.get("parameter_status") == "development_test" else "")))
        for i, (k, v_) in enumerate(items, 2):
            _row(ws, i, [k, v_])
        _widths(ws, [20, 90])

    # ---------------------------------------------------------------- Gates & human decisions
    ws = wb.create_sheet("閘門與人工審查")
    _header(ws, 1, ["Gate", "次數", "結果", "檢核時間", "未解決議題", "人工豁免議題"])
    for i, g in enumerate(model["gate_history"], 2):
        _row(ws, i, [g["gate"], g["attempt"], g["decision"], g["checked_at"], ", ".join(g["open"]),
                     ", ".join(g["waived"])])
    start = len(model["gate_history"]) + 4
    _header(ws, start, ["人工決策時間", "請求", "決策", "審核角色", "審核人", "理由", "管道",
                        "紀錄者", "指示來源", "指示原文", "指示 SHA-256", "研究性質"])
    for i, h in enumerate(model["human_decisions"], start + 1):
        prov = h.get("provenance") or {}
        _row(ws, i, [h.get("decided_at"), h.get("request_id"), h.get("decision"), h.get("reviewer_role"),
                     h.get("reviewer_id"), h.get("rationale"), h.get("channel"),
                     prov.get("recorded_by") or "未記錄（引擎 < 0.3.0）", prov.get("instruction_source"),
                     prov.get("instruction_text"), prov.get("instruction_sha256"), prov.get("research_status")])
    _widths(ws, [24, 30, 22, 26, 40, 40, 10, 30, 18, 50, 20, 30])

    if model.get("sensitivity"):
        _sensitivity_sheet(wb, model)
    if model.get("v0107"):
        _v0107_sheets(wb, model)
    if model.get("layout") == "decision":  # engine 0.8.0 (CSI-0.1 P2-7): complete records for the decision pages
        from .xlsx_csi import csi_sheets
        csi_sheets(wb, model, _header, _row, _widths, REVIEW)

    if quality:  # engine 0.9.0 (RD-QF-20261119 P2): one registry, cell markers (decision layout)
        from .annotate import annotate_workbook, integrity_sheet, registry_sheet
        from .xlsx_review import review_sheets
        review_sheets(wb, model, _header, _row, _widths)  # 0.9.3 post-run review sheets (before marking)
        from .xlsx_review import correction_sheets
        correction_sheets(wb, model, _header, _row, _widths)  # 0.9.4 corrections, assumption register, criteria
        from .xlsx_review import criteria_sheets
        criteria_sheets(wb, model, _header, _row, _widths)  # 0.9.5 spec register (L4), conditions (L5), layers
        locs = annotate_workbook(wb, model)
        registry_sheet(wb, model, _header, _row, _widths, locs)
        integrity_sheet(wb, model, _header, _row, _widths)
    if model.get("v0108") is not None or (model.get("governance") or {}).get("simulated") \
            or (model.get("governance") or {}).get("stale"):  # 0.10.0
        from .xlsx_v0108 import v0108_sheets
        v0108_sheets(wb, model, _header, _row, _widths, REVIEW)
        if model.get("drafts_submitted"):
            _effective_wording(wb)
    if model.get("v0109"):  # engine 0.11.0 (v0.10.9-dev)
        from .xlsx_v0109 import v0109_sheets
        v0109_sheets(wb, model, _header, _row, _widths, REVIEW)
    if model.get("v01010"):  # engine 0.12.0 (v0.10.10-dev)
        from .xlsx_v01010 import v01010_sheets
        v01010_sheets(wb, model, _header, _row, _widths, REVIEW)

    if model.get("r3"):  # engine 0.19.0 (R3 B7): the R3 sheets (same writer for A / B1 and complete / partial)
        from .xlsx_r3 import r3_sheets, r3_wording
        r3_sheets(wb, model["r3"], front=0)
        r3_wording(wb)
    if model.get("r3"):  # engine 0.37.0: the integrated quality house sheet and the one-decimal display (R3 runs only)
        from .xlsx_qh import integrated_sheet
        integrated_sheet(wb, model)
        _display_formats(wb, model)
    wb.properties.title = f"SMPF_Results {ids['case_id']} {ids['run_id']}"
    wb.properties.subject = model["analysis"]["label_zh"] if quality else model["status"]
    wb.save(path)


def _display_formats(wb, model) -> None:
    """Engine 0.37.0: importance k and the SOC mean ratings are DISPLAYED with one decimal. Only the number format
    changes; the stored values (and every formula that reads them) keep their full precision."""
    if "使用者需求UR" in wb.sheetnames:
        for row in wb["使用者需求UR"].iter_rows(min_row=2, min_col=7, max_col=7):
            row[0].number_format = "0.0"
    if "QFD矩陣" in wb.sheetnames:
        for row in wb["QFD矩陣"].iter_rows(min_row=2, max_row=1 + len(model["needs"]), min_col=3, max_col=3):
            row[0].number_format = "0.0"
    if "SOC" in wb.sheetnames:
        for row in wb["SOC"].iter_rows(min_row=6, max_row=5 + len(model["dr_ids"]), min_col=2, max_col=4):
            for c in row:
                c.number_format = "0.0"


def _effective_wording(wb) -> None:
    """0.9.3: the drafting note "（Claude 起草，研究者審閱後才生效）" is out of date once the researcher submitted the text;
    the workbook shows the actual state. Verbatim records whose hash is shown next to them (指示原文) keep the
    original wording, and the run's Shared Memory is never changed."""
    from ..reporting_text import DRAFT_NOTE, show
    for ws in wb.worksheets:
        cells = [c for row in ws.iter_rows() for c in row if isinstance(c.value, str)]
        keep = {c.column for c in cells if c.value == "指示原文"}
        for c in cells:
            if c.column not in keep and DRAFT_NOTE in c.value:
                c.value = show(c.value)


# ---------------------------------------------------------------- 0.5.2 round-1 review: readability / traceability
def _findings_text(findings) -> str:
    return findings_text(findings, "\n")


def _ranking_summary_sheet(wb, model):
    ws = wb.create_sheet("排序摘要")
    fin = model.get("final")
    ws["A1"] = ("排序摘要｜依" + ("研究者預登錄排序政策（最終）：" if model.get("r3") else "設計團隊選定方法：")
                + METHOD_ZH[fin["method"]]) if fin else \
        "排序摘要｜尚無設計團隊決策：依 QFD-only 名次列出，三種排序皆保留，不代表最終方法"
    ws["A1"].font = Font(bold=True, size=12)
    ws["A2"] = ("Q_j＝案例內 Min–Max 正規化（03/01 第 9 步）；M_j＝Q_j×S_j；P_j＝αQ_j＋βS_j。名次為競賽名次（1,1,3）。"
                "名次差＝QFD-only 名次 − 該方法名次（正數＝前移）。本表只排列已保存的系統值，不重算、不提供建議。")
    if model.get("v0107"):  # 0.6.0 handbook v0.10.7: M primary, P sensitivity
        ws["A3"] = "手冊 v0.10.7：" + ("主要排序＝" + METHOD_ZH[fin["method"]] + "；P 為敏感度分析" if fin
                                       else "主要排序（M）待設計團隊核准；P 為敏感度分析")
    if model.get("r3"):  # engine 0.19.0 (R3 B7, D01 / D02)
        ws["A3"] = "排序政策（預登錄，D01／D02）：主要且最終＝乘法式 M；P 為補充（基準 0.5/0.5 與五組敏感度）；QFD-only 為比較"
    elif (model.get("ranking_policy") or {}).get("enforced"):  # formal evaluation without the v0.10.7 rule set
        ws["A3"] = "排序政策：" + ("主要排序＝" + METHOD_ZH[fin["method"]] + "；P 為補充敏感度分析；QFD-only 為比較" if fin
                                   else "主要排序（M）待核准；P 為補充敏感度分析；QFD-only 為比較")
    hdr = ["位置", "DR", "核心解方名稱" if model.get("core_names") else "設計要求（簡稱）", "Q_j", "S_j", "M_j", "P_j",
           "QFD-only 名次", "S_j 名次", "M 名次", "P 名次", "名次差 QFD→M", "名次差 QFD→P", "說明（事實描述）"]
    _header(ws, 4, hdr)
    for i, x in enumerate(ranking_rows(model), 5):
        pos = "—" if x["position"] is None else (f"{x['position']}（並列）" if x["tied"] else x["position"])
        _row(ws, i, [pos, x["requirement_id"], x["title"], x["q"], x["s"], x["m"], x["p"], x["qfd_only_rank"],
                     x["soc_rank"], x["multiplicative_rank"], x["weighted_additive_rank"], x["delta_qfd_to_m"],
                     x["delta_qfd_to_p"], x["note"]])
        for c in range(4, 8):
            ws.cell(row=i, column=c).number_format = "0.000"
    row = 6 + len(model["dr_ids"])
    ov = top_k_overlap(model, 5)
    _header(ws, row, ["前 5 名重疊（描述）", "QFD-only 前 5", "M 前 5", "P 前 5", "QFD∩M", "QFD∩P", "M∩P"])
    _row(ws, row + 1, ["名次 ≤ 5 的 DR（並列者一併列入）", ", ".join(ov["qfd_only"]), ", ".join(ov["m"]),
                       ", ".join(ov["p"]), ov["qfd_only_and_m"], ov["qfd_only_and_p"], ov["m_and_p"]])
    _widths(ws, [9, 7, 22, 8, 8, 8, 8, 10, 9, 8, 8, 10, 10, 70])
    ws.freeze_panes = "C5"


def _trace_sheets(wb, model):
    ws = wb.create_sheet("追溯鏈DR")
    ws["A1"] = ("追溯鏈（DR）｜原始證據 → UR → DR → SOC → 排序。【原始證據】＝受訪者資料的 Evidence ID；"
                "【代理詮釋】＝代理產生的 DR 文字或 SOC 理由（非受訪者原話）。審查狀態依確定性追溯檢核（trace_checks）；"
                "「可回溯」只表示 ID 鏈完整，不表示語意已驗證。")
    ws["A1"].alignment = WRAP
    ws.merge_cells("A1:P1")
    ws.row_dimensions[1].height = 45
    hdr = ["DR", "DR 文字【代理詮釋】", "對應 UR（k、r_ij）", "DR 證據 ID【原始證據】", "證據受訪者數", "受訪者",
           "研究者推論證據", "必備覆核標記", "SOC C/M/Me", "SOC 證據 ID", "SOC 理由【代理詮釋】", "Q_j／S_j",
           "QFD-only／M／P 名次", "最終位置", "審查狀態", "待審事項"]
    _header(ws, 3, hdr)
    for i, x in enumerate(dr_trace_rows(model), 4):
        sr = x["soc_ratings"] or {}
        _row(ws, i, [x["requirement_id"], x["text"], "\n".join(x["links"]), ", ".join(x["evidence_ids"]),
                     len(x["participants"]), ", ".join(x["participants"]), ", ".join(x["inference_evidence"]) or "—",
                     ", ".join(x["mandatory"]) or "—",
                     "/".join(str(sr.get(d, "—")) for d in ("comprehensibility", "manageability", "meaningfulness")),
                     ", ".join(x["soc_evidence_ids"]), x["soc_rationale"], f"{x['q']:.3f}／{x['s']:.3f}",
                     f"{x['qfd_only_rank']}／{x['multiplicative_rank']}／{x['weighted_additive_rank']}",
                     x["final_position"] if x["final_position"] is not None else "—",
                     REVIEW_STATE_ZH[x["review_state"]], _findings_text(x["findings"])],
             fill=REVIEW if x["review_state"] != "evidence_traced" else None)
    row = 5 + len(model["requirements"])
    _header(ws, row, ["排除項目", "Gate", "決定時間", "角色",
                      # 0.9.3: a drafting note is shown in its effective state, so the column is no longer verbatim
                      "理由（人工紀錄；起草註記顯示為生效狀態）" if model.get("drafts_submitted") else "理由（人工紀錄原文）",
                      "對計算的影響"])
    ex = model["trace"]["exclusions"] or [{"subjects": []}]
    for j, e in enumerate(ex, row + 1):
        _row(ws, j, [", ".join(e["subjects"]) or "（無）", e.get("gate") or "—", e.get("decided_at") or "—",
                     e.get("reviewer_role") or "—", e.get("rationale") or "—",
                     e.get("impact") or ("不在 h_j Min–Max 參考集合、SOC 與三種排序中；未評估不等於 0"
                                         if e["subjects"] else "—")])
    _widths(ws, [7, 50, 26, 22, 8, 22, 12, 12, 10, 22, 50, 12, 12, 8, 11, 50])
    ws.freeze_panes = "B4"

    ws = wb.create_sheet("追溯鏈UR")
    ws["A1"] = ("追溯鏈（UR）｜UR 敘述為需求結構化代理的整理【代理詮釋】；Evidence ID 指向受訪者資料【原始證據】；"
                "k 理由若為 AI 候選亦屬代理詮釋。受訪者數只作描述，不設最低門檻。")
    ws["A1"].alignment = WRAP
    ws.merge_cells("A1:N1")
    ws.row_dimensions[1].height = 32
    hdr = ["UR", "UR 敘述【代理詮釋】", "經驗層次", "設計面向", "Evidence ID【原始證據】", "受訪者數", "受訪者", "k",
           "k 分數來源", "k 審核狀態", "k 理由【代理詮釋】", "回應的 DR（r_ij，由強到弱）", "審查狀態", "待審事項"]
    _header(ws, 3, hdr)
    for i, x in enumerate(ur_trace_rows(model), 4):
        _row(ws, i, [x["need_id"], x["text"], LEVEL_ZH[x["level"]], CATEGORY_ZH[x["category"]],
                     ", ".join(x["evidence_ids"]), len(x["participants"]), ", ".join(x["participants"]), x["k"],
                     x["k_score_source"], x["k_review_status"], x["k_rationale"],
                     ", ".join(x["responding_drs"]) or "（無）", REVIEW_STATE_ZH[x["review_state"]],
                     _findings_text(x["findings"])],
             fill=REVIEW if x["review_state"] != "evidence_traced" else None)
    rs = roof_summary(model)
    ws.cell(row=5 + len(model["needs"]), column=1,
            value=(f"屋頂：{rs['pairs']} 對 DR 中已評估 {rs['assessed']} 對、未評估 {rs['unassessed']} 對"
                   f"（未評估≠無相關，不計入 h_j）；已評估中 {rs['needs_review']} 對標 needs_review。"))
    _widths(ws, [7, 40, 8, 8, 30, 8, 22, 5, 12, 14, 40, 34, 11, 44])
    ws.freeze_panes = "B4"


def _sensitivity_sheet(wb, model):
    sv = model["sensitivity"]
    ws = wb.create_sheet("α敏感度（補充）")
    ws["A1"] = STATEMENT_SENS
    ws["A1"].alignment = WRAP
    ws.merge_cells("A1:L1")
    ws.row_dimensions[1].height = 30
    ws["A2"] = (f"已核准 α/β＝{sv['approved_integration_weights']['alpha']}/{sv['approved_integration_weights']['beta']}；"
                + ("最終方法（預登錄排序政策）：" if model.get("r3") else "設計團隊方法：")
                + f"{METHOD_ZH.get(sv['final_method'], '未決定')}。"
                + ("乘法式 M 不含 α/β，本表不影響最終排序。" if sv["final_method"] == "multiplicative_step12" else ""))
    alphas = [x["alpha"] for x in sv["per_alpha"]]
    _header(ws, 4, ["DR", "QFD-only 名次", "M 名次"] + [f"P 名次 α={a:g}" for a in alphas])
    ref = sv["reference_ranks"]
    for i, rid in enumerate(model["dr_ids"], 5):
        _row(ws, i, [rid, ref["qfd_only"][rid], ref["multiplicative_step12"][rid]]
             + [x["ranks"][rid] for x in sv["per_alpha"]])
    row = 6 + len(model["dr_ids"])
    ws.cell(row=row, column=1, value="排序不變的 α 區段：" + "；".join(
        f"α {r['alpha_from']:g}–{r['alpha_to']:g}" + ("（同已核准 α 的排序）" if r["same_order_as_approved"] else "")
        for r in sv["stable_order_runs"]))
    ws.cell(row=row + 1, column=1, value="只在列出的 α 值上計算；相鄰兩值排序不同時，變化點位於該區間內，未精確定位。")
    _widths(ws, [8, 12, 8] + [11] * len(alphas))


def _v0107_sheets(wb, model):
    """0.6.0 handbook v0.10.7 G1/G2 records of the approved outputs (read-only copies; nothing recomputed)."""
    x = model["v0107"]
    names = model.get("core_names") or {}
    ws = wb.create_sheet("候選UR對照")
    _header(ws, 1, ["候選 ID", "候選內容", "Evidence ID", "處置", "正式 UR", "理由"])
    for i, c in enumerate(x["candidate_needs"], 2):
        _row(ws, i, [c.get("candidate_id"), c.get("text"), ", ".join(c.get("evidence_ids") or []),
                     DISPOSITION_ZH.get(c.get("disposition"), c.get("disposition")),
                     ", ".join(c.get("formal_need_ids") or []) or "—", c.get("reason") or "—"],
             fill=REVIEW if c.get("disposition") == "not_carried" else None)
    r0 = len(x["candidate_needs"]) + 3
    _header(ws, r0, ["正式 UR", "支持類型", "支持說明", "整合理由"])
    for i, d in enumerate(x["ur_details"], r0 + 1):
        _row(ws, i, [d.get("need_id"), SUPPORT_ZH.get(d.get("support_type"), d.get("support_type")),
                     d.get("support_note") or "—", d.get("integration_note") or "—"],
             fill=REVIEW if d.get("support_type") == "insufficient" else None)
    if x.get("limit_note"):
        ws.cell(row=r0 + len(x["ur_details"]) + 2, column=1, value=f"超限說明（UR≤{x['ur_limit']}）：{x['limit_note']}")
    _widths(ws, [12, 44, 22, 10, 14, 50])

    ws = wb.create_sheet("UR覆蓋")
    # 0.9.5: the agent's G2 proposal and the researcher's recorded disposition are separate columns
    from .decision_pages import approved_disposition
    _header(ws, 1, ["UR", "覆蓋狀態", "支持 DR", "缺口", "處置建議（代理，G2 提出；不是決定）", "已核准處置（研究者）"])
    for i, c in enumerate(x["coverage"], 2):
        sup = [f"{d} {names[d]}" if names.get(d) else d for d in c.get("supporting_requirement_ids") or []]
        appr = approved_disposition(model, c.get("need_id"))
        _row(ws, i, [c.get("need_id"), COVERAGE_ZH.get(c.get("status"), c.get("status")), "；".join(sup) or "—",
                     c.get("gap") or "—", c.get("disposition_proposal") or "—",
                     appr or ("—" if c.get("status") == "full" else "待研究者決定")],
             fill=None if c.get("status") == "full" else REVIEW)
    _widths(ws, [8, 18, 36, 50, 40, 60])

    ws = wb.create_sheet("關係理由")
    _header(ws, 1, ["DR", "核心解方名稱", "UR", "r", "理由（代理詮釋）", "Evidence ID"])
    for i, nt in enumerate(x["relation_notes"], 2):
        rid, nid = nt.get("requirement_id"), nt.get("need_id")
        _row(ws, i, [rid, names.get(rid) or "—", nid, model["relations"].get(f"{nid}|{rid}"), nt.get("reason"),
                     ", ".join(nt.get("evidence_ids") or [])])
    _widths(ws, [8, 24, 8, 6, 70, 22])

    ws = wb.create_sheet("負向影響")
    _header(ws, 1, ["DR", "影響對象", "風險", "Evidence ID", "處理建議（代理）"])
    for i, ng in enumerate(x["negative_impacts"], 2):
        _row(ws, i, [ng.get("requirement_id"), ng.get("affected"), ng.get("risk"), ", ".join(ng.get("evidence_ids") or []),
                     ng.get("handling_proposal") or "—"], fill=REVIEW)
    if not x["negative_impacts"]:
        ws.cell(row=2, column=1, value="（無負向影響紀錄）")
    _widths(ws, [8, 16, 50, 22, 40])

    ws = wb.create_sheet("屋頂初篩")
    roof = {tuple(sorted((r["requirement_a"], r["requirement_b"]))): r for r in model["roof"]}
    _header(ws, 1, ["配對", "初篩", "說明", "深入檢核（屋頂相關）", "規則版本", "初篩時間"])
    for i, s in enumerate(x["roof_screening"], 2):
        pid = s.get("pair_id") or s.get("pair")
        deep = roof.get(tuple(sorted(pid.split("~"))))
        _row(ws, i, [pid, SCREEN_ZH.get(s.get("screen"), s.get("screen")), s.get("note") or "—",
                     (f"{deep.get('correlation')}｜{deep.get('status')}" if deep else "—"),
                     s.get("screen_rule_version"), s.get("screened_at")],
             fill=None if s.get("screen") == "no_flag" else REVIEW)
    n_flag = sum(1 for s in x["roof_screening"] if s.get("screen") != "no_flag")
    ws.cell(row=len(x["roof_screening"]) + 3, column=1,
            value=f"共 {len(x['roof_screening'])} 組配對逐組初篩；旗標 {n_flag} 組進入深入檢核。無旗標不等於證明無關。")
    _widths(ws, [14, 12, 50, 26, 34, 26])
