"""Unified quality markers for SMPF_Results.xlsx (engine 0.9.0, RD-QF-20261119 P2).

One registry (issue_registry.build_registry) drives both files. In the workbook:
  red bold text       confirmed error (invalid / inactive reference, wrong quotation, calculation mismatch,
                      missing evidence ID, blocking rule violation)
  bright yellow fill  requires review (insufficient / ambiguous evidence, uncertain relation, partial or unaddressed
                      UR, unresolved SOC interpretation, unconfirmed design assumption)
  no marker           no identified issue
Only the affected cells are marked (the ID cell, its description cell, a QFD relation cell or a SOC rating cell),
each with a comment naming the issue IDs. A low priority value is never marked for being low.
"""
from __future__ import annotations

import re

from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill

from ..integrity import ANALYSIS_ZH, CODES as IC_CODES, STATUS_ZH as IC_STATUS_ZH

RED_FONT = Font(color="C00000", bold=True)
YELLOW_FILL = PatternFill("solid", fgColor="FFFF00")
ID_RE = re.compile(r"^(UR|DR|C)\d{1,3}$")
HEAD_ID_RE = re.compile(r"^(DR\d{1,3})")
DIMS = {"comprehensibility": ("C 原始", "可理解"), "manageability": ("M 原始", "可管理"), "meaningfulness": ("Me 原始", "意義")}
SKIP = {"議題登錄", "目前完整性與Gate歷程", "說明"}
MAX_ROWS = 6000


def _mark(ws, cell, mk, locs) -> None:
    if mk["class"] == "red":
        cell.font = RED_FONT
    else:
        cell.fill = YELLOW_FILL
    lines = mk["text"][:6] + ([f"…另 {len(mk['text']) - 6} 項，見「議題登錄」"] if len(mk["text"]) > 6 else [])
    old = cell.comment.text + "\n" if cell.comment else ""
    cell.comment = Comment(old + "\n".join(lines), "SMPF-MAS")
    for iid in mk["issues"]:
        locs.setdefault(iid, []).append((ws.title, cell.coordinate))


def _pointer(cell, subject, fm) -> None:
    """0.9.3: a comment without fill on a UR / DR ID cell, naming its field-level issues (traceability without
    highlighting the whole item)."""
    lines = [f"欄位層級議題（{k}）：" + "、".join(x["issues"]) for k, x in fm.items()]
    old = cell.comment.text + "\n" if cell.comment else ""
    cell.comment = Comment(old + f"{subject} " + "\n".join(lines) + "\n見「設計假設與規格」「覆蓋重算」「強制覆核紀錄」",
                           "SMPF-MAS")


def _field_cells(wb, model, locs) -> None:
    """0.9.3: mark only the cells of the field an issue is about."""
    fms = model.get("field_markers") or {}
    if not fms:
        return

    def mark_row(ws, r, cols, mk):
        for c in cols:
            _mark(ws, ws.cell(row=r, column=c), mk, locs)

    if "設計假設與規格" in wb.sheetnames:
        ws = wb["設計假設與規格"]
        seen = {}
        for r in range(2, min(ws.max_row, MAX_ROWS) + 1):
            dr, kind, item = ws.cell(row=r, column=1).value, ws.cell(row=r, column=2).value, ws.cell(row=r, column=3).value
            fm = fms.get(dr) or {}
            if kind == "設計假設":
                seen[dr] = seen.get(dr, 0) + 1
                mk = fm.get(f"assumption:{seen[dr]}")
                if mk:
                    mark_row(ws, r, (3, 6, 8), mk)
            elif kind == "規格項目":
                mk = fm.get(f"spec:{item}")
                if mk:
                    mark_row(ws, r, (3, 4, 5), mk)
    for title, cols in (("覆蓋重算", (1, 4, 8)), ("UR覆蓋", (1, 2, 4))):
        if title in wb.sheetnames:
            ws = wb[title]
            for r in range(2, min(ws.max_row, MAX_ROWS) + 1):
                mk = (fms.get(ws.cell(row=r, column=1).value) or {}).get("coverage")
                if mk:
                    mark_row(ws, r, cols, mk)
    if "強制覆核紀錄" in wb.sheetnames:
        ws = wb["強制覆核紀錄"]
        for r in range(2, min(ws.max_row, MAX_ROWS) + 1):
            mk = (fms.get(ws.cell(row=r, column=2).value) or {}).get("mandatory_review")
            if mk:
                mark_row(ws, r, (1, 4), mk)
    for title, col in (("設計要求DR", 3), ("使用者需求UR", 2)):  # wording issues: the description cell only
        if title in wb.sheetnames:
            ws = wb[title]
            for r in range(2, min(ws.max_row, MAX_ROWS) + 1):
                sid = ws.cell(row=r, column=1).value
                fm = fms.get(sid) or {}
                if fm.get("text"):
                    _mark(ws, ws.cell(row=r, column=col), fm["text"], locs)
                if fm:
                    _pointer(ws.cell(row=r, column=1), sid, fm)


def annotate_workbook(wb, model) -> dict:
    """Mark affected cells; returns issue_id -> [(sheet, cell)]."""
    markers = model.get("markers") or {}
    locs: dict = {}
    _field_cells(wb, model, locs)
    if not markers:
        return locs
    for ws in wb.worksheets:
        if ws.title in SKIP:
            continue
        if ws.title == "QFD矩陣":
            cols = {}
            for c in ws[1]:
                m = HEAD_ID_RE.match(str(c.value or ""))
                if m:
                    cols[m[1]] = c.column
            for r in range(2, min(ws.max_row, MAX_ROWS) + 1):
                ur = ws.cell(row=r, column=1).value
                if not (isinstance(ur, str) and ur.startswith("UR")):
                    continue
                for dr, col in cols.items():
                    mk = markers.get(f"{dr}|{ur}")
                    if mk:
                        _mark(ws, ws.cell(row=r, column=col), mk, locs)
        if ws.title == "SOC":
            head_row, dim_cols = None, {}
            for r in range(1, 12):
                for c in ws[r]:
                    for d, keys in DIMS.items():
                        if any(k in str(c.value or "") for k in keys) and d not in dim_cols and r > 3:
                            dim_cols[d], head_row = c.column, r
            if head_row:
                for r in range(head_row + 1, min(ws.max_row, MAX_ROWS) + 1):
                    dr = ws.cell(row=r, column=1).value
                    for d, col in dim_cols.items():
                        mk = markers.get(f"{dr}:{d}")
                        if mk:
                            _mark(ws, ws.cell(row=r, column=col), mk, locs)
        for r in range(1, min(ws.max_row, MAX_ROWS) + 1):
            for col in (1, 2):
                cell = ws.cell(row=r, column=col)
                v = cell.value
                if isinstance(v, str) and ID_RE.match(v.strip()) and v.strip() in markers:
                    mk = markers[v.strip()]
                    _mark(ws, cell, mk, locs)
                    nxt = ws.cell(row=r, column=col + 1)
                    if isinstance(nxt.value, str) and not ID_RE.match(nxt.value.strip()) and len(nxt.value) > 8:
                        if mk["class"] == "red":
                            nxt.font = RED_FONT
                        else:
                            nxt.fill = YELLOW_FILL
                    break
    return locs


def _fmt_decisions(hs, drafts_submitted: bool = False) -> str:
    from ..reporting_text import show
    return "\n".join(f"{h.get('decided_at') or ''} {h.get('decision')}｜{h.get('reviewer_role') or ''}｜"
                     + str(show(h.get('rationale') or '', drafts_submitted and h.get("reviewer_role") == "researcher",
                                h.get("reviewer_id"), h.get("decided_at")))[:120] for h in hs[-4:])


def registry_sheet(wb, model, header, row, widths, locs) -> None:
    reg = model["registry"]
    ws = wb.create_sheet("議題登錄", 1)
    ws["A1"] = ("議題登錄（Excel 與 PDF 共用同一份議題編號、嚴重度與狀態）｜紅字＝確認錯誤；亮黃底＝需要覆核；"
                "其餘無標記。「不再出現但修正未證實」不算已修正。")
    ws["A1"].font = Font(bold=True)
    from .decision_pages import registry_counts_text
    from ..reporting_text import show
    ds = bool(model.get("drafts_submitted"))
    ws["A2"] = registry_counts_text(reg) + \
        f"　｜目前阻擋（紅字未解決）{reg['open_red']}｜需覆核未解決 {reg['open_yellow']}"
    from ..post_run_review import blocks_header, blocks_text
    rc = model.get("release_criteria")  # 0.9.6: the last column follows the adopted criteria, if any
    cols = ["議題ID", "Gate", "對象", "受影響 UR/DR", "代碼", "類別", "狀態", "目前阻擋", "Gate 當時是否阻擋",
            "來源", "原始問題", "最新訊息", "建議修正（人工指示）", "人工決定", "修正前（節錄）", "修正後（節錄）",
            "內容是否改變", "重檢結果", "狀態理由", "目前完整性檢核", "標記位置",
            # 0.9.3 post-run review (Claude-drafted classification; not a human decision)
            "標記欄位", "事後分類", "事後發現", "建議處置（待研究者決定）", "決策編號", blocks_header(rc)]
    header(ws, 4, cols)
    for i, it in enumerate(reg["items"], 5):
        ch, rv = it.get("change_record") or {}, it.get("revalidation") or {}
        loc = locs.get(it["issue_id"]) or []
        tri = it.get("triage") or {}
        row(ws, i, [it["issue_id"], it["gate"], it["subject"], ", ".join(it["affected"]), it["code"], it["class_zh"],
                    it["status_zh"], "是" if it["blocking"] else "否", "是" if it["gate_blocking"] else "否",
                    it["source"], show(it["problem"], ds),
                    show(it["latest_message"], ds) if it["latest_message"] != it["problem"] else "",
                    show(it.get("proposed_correction"), ds) or "未記錄", _fmt_decisions(it["human_decisions"], ds) or "—",
                    ch.get("before_excerpt") or "—", ch.get("after_excerpt") or "—",
                    {True: "是", False: "否"}.get(ch.get("changed"), "—"),
                    {"not_detected": f"重檢未再出現（第 {rv.get('attempt')} 次）", "still_detected": "仍偵測到",
                     "verified": f"事後更正已驗證（{rv.get('report_version')}）"}
                    .get(rv.get("result"), "—"), it["status_reason"],
                    (it["current_integrity"] or {}).get("code") or "—",
                    "、".join(f"{s}!{c}" for s, c in loc[:4]) or "—",
                    tri.get("field") or it.get("field_key") or "—", tri.get("triage_zh") or "—",
                    tri.get("finding") or "—", tri.get("proposed_action") or "—", tri.get("decision_id") or "—",
                    blocks_text([it], rc) if (it["status"] == "unresolved" or it["marker"]) else "否"])
        idc, clc = ws.cell(row=i, column=1), ws.cell(row=i, column=6)
        if it["marker"] == "red":
            idc.font = clc.font = RED_FONT
        elif it["marker"] == "yellow":
            idc.fill = clc.fill = YELLOW_FILL
        if loc:
            idc.hyperlink = f"#'{loc[0][0]}'!{loc[0][1]}"
    widths(ws, [16, 6, 16, 16, 30, 14, 16, 8, 8, 26, 60, 40, 40, 50, 30, 30, 8, 18, 40, 22, 30,
                24, 18, 50, 50, 12, 22])
    ws.freeze_panes = "B5"


def integrity_sheet(wb, model, header, row, widths) -> None:
    ic, an, ids = model["integrity"], model["analysis"], model["ids"]
    ws = wb.create_sheet("目前完整性與Gate歷程", 2)
    ws["A1"] = "歷史 Gate 決定照原紀錄保留；目前完整性以今日規則重新檢核目前狀態。歷史通過不覆蓋目前的確認錯誤。"
    ws["A1"].font = Font(bold=True)
    from .decision_pages import issue_mark_summary
    summary, scls = issue_mark_summary(ic, model["registry"])
    rows = [("分析狀態", an["label_zh"]),
            ("目前完整性（確定性規則）", f"{IC_STATUS_ZH[ic['status']]}｜紅字 {ic['counts']['red']} 項、黃底 {ic['counts']['yellow']} 項"),
            ("議題標記（PDF 與 Excel 共用）", summary),
            ("run_id", ids["run_id"]), ("revision_id", ids.get("revision_id")), ("export_id", ids.get("export_id")),
            ("檢核時間", ic["checked_at"]),
            ("封鎖原因", "；".join(an["blocked_reasons"]) or "無"), ("部分結果原因", "；".join(an["partial_reasons"]) or "無")]
    for i, (k, v) in enumerate(rows, 3):
        row(ws, i, [k, v])
        if k.startswith("議題標記") and scls == "red":  # 0.9.4: the confirmed error is red here too
            ws.cell(row=i, column=2).font = RED_FONT
        elif k.startswith("議題標記") and scls == "yellow":
            ws.cell(row=i, column=2).fill = YELLOW_FILL
    r0 = len(rows) + 5
    header(ws, r0, ["Gate", "檢核次數", "最後一次結果（歷史）", "最後檢核時間", "目前是否通過（歷史核准）", "核准時豁免議題數"])
    for i, h in enumerate(ic["historical_gates"], r0 + 1):
        row(ws, i, [h["gate"], h["attempts"], h["last_decision"] or "—", h["last_checked_at"] or "—",
                    "通過" if h["passed"] else ("已被取代" if h["superseded"] else "未通過"), h["waived_at_pass"]])
    r1 = r0 + len(ic["historical_gates"]) + 3
    header(ws, r1, ["目前完整性檢核", "類別（議題登錄）", "Gate", "對象", "說明", "議題ID"])
    # 0.9.4: the class shown is the shared registry's, so a finding a post-run review confirmed as an error is red here
    # as in 議題登錄 and the PDF (the deterministic rule alone would show it yellow)
    by_finding = {}
    for it in model["registry"]["items"]:
        ci = it.get("current_integrity")
        if ci:
            by_finding.setdefault((ci["code"], it["subject"], ci["message"]), it)
    for i, f in enumerate(ic["findings"], r1 + 1):
        it = by_finding.get((f["code"], f["subject"], f["message"])) or {}
        cls = "red" if it.get("marker") == "red" or f["class"] == "red" else "yellow"
        row(ws, i, [IC_CODES[f["code"]][2], ("紅字：確認錯誤" if cls == "red" else "黃底：需要覆核")
                    + ("（事後審查確認）" if cls == "red" and f["class"] != "red" else ""), f["gate"],
                    f["subject"], f["message"], it.get("issue_id") or "—"])
        c = ws.cell(row=i, column=2)
        if cls == "red":
            c.font = RED_FONT
        else:
            c.fill = YELLOW_FILL
    widths(ws, [30, 30, 22, 30, 26, 90, 16])
    for r in ws.iter_rows(min_row=3):
        for c in r:
            c.alignment = Alignment(wrap_text=True, vertical="top")


def corrections_text(corrections: list) -> str:
    """Round 6: who decided the recorded correction operations (a SIMULATED decision is never "the researcher decided"),
    and that 'verified' here is operation-level (applied + re-checked), not an issue's VERIFIED_RESOLVED."""
    n = len(corrections)
    sim = sum(1 for c in corrections if c.get("simulated_decision"))
    ver = sum(1 for c in corrections if c.get("verified"))
    ids = "、".join(sorted({c["correction_id"] for c in corrections}))
    return (f"{ids}（共 {n} 項操作：{n - sim} 項研究者決定、{sim} 項模擬覆核者決定（SIMULATED，不是研究者授權）；"
            f"操作已套用並通過重驗 {ver}（這是操作層驗證，不等於議題 VERIFIED_RESOLVED）；見「事後更正紀錄」）")


def analysis_rows(model) -> list:
    from .decision_pages import issue_mark_summary
    an, ids = model["analysis"], model["ids"]
    return [("分析狀態", an["label_zh"] + ("" if an["analysis_status"] == "complete" else
                                          "（原因見「目前完整性與Gate歷程」）")),
            ("revision_id", ids.get("revision_id")), ("export_id", ids.get("export_id")),
            *([("事後審查", f"{model['review']['review_id']}（基準 revision {model['review']['base'].get('revision_id')}；"
                          "Claude 起草的分類與紀錄，不是人工決定）")] if model.get("review") else []),
            *([("事後更正", corrections_text(model["corrections"]))]
              if model.get("corrections") else []),
            ("議題標記（PDF 與 Excel 共用）", issue_mark_summary(model["integrity"], model["registry"])[0]),
            ("標記說明", "紅字＝確認錯誤；亮黃底＝需要覆核（淡黃底仍是可編輯輸入欄）；詳見「議題登錄」。"
                     "分析狀態：" + "／".join(ANALYSIS_ZH.values()))]
