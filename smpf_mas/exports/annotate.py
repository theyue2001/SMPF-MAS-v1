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


def annotate_workbook(wb, model) -> dict:
    """Mark affected cells; returns issue_id -> [(sheet, cell)]."""
    markers = model.get("markers") or {}
    locs: dict = {}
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


def _fmt_decisions(hs) -> str:
    return "\n".join(f"{h.get('decided_at') or ''} {h.get('decision')}｜{h.get('reviewer_role') or ''}｜"
                     f"{(h.get('rationale') or '')[:80]}" for h in hs[-4:])


def registry_sheet(wb, model, header, row, widths, locs) -> None:
    reg = model["registry"]
    ws = wb.create_sheet("議題登錄", 1)
    ws["A1"] = ("議題登錄（Excel 與 PDF 共用同一份議題編號、嚴重度與狀態）｜紅字＝確認錯誤；亮黃底＝需要覆核；"
                "其餘無標記。「不再出現但修正未證實」不算已修正。")
    ws["A1"].font = Font(bold=True)
    ws["A2"] = "　".join(f"{v} {reg['counts'][k]}" for k, v in reg["definitions"]["statuses"].items()) + \
        f"　｜目前阻擋（紅字未解決）{reg['open_red']}｜需覆核未解決 {reg['open_yellow']}"
    cols = ["議題ID", "Gate", "對象", "受影響 UR/DR", "代碼", "類別", "狀態", "目前阻擋", "Gate 當時是否阻擋",
            "來源", "原始問題", "最新訊息", "建議修正（人工指示）", "人工決定", "修正前（節錄）", "修正後（節錄）",
            "內容是否改變", "重檢結果", "狀態理由", "目前完整性檢核", "標記位置"]
    header(ws, 4, cols)
    for i, it in enumerate(reg["items"], 5):
        ch, rv = it.get("change_record") or {}, it.get("revalidation") or {}
        loc = locs.get(it["issue_id"]) or []
        row(ws, i, [it["issue_id"], it["gate"], it["subject"], ", ".join(it["affected"]), it["code"], it["class_zh"],
                    it["status_zh"], "是" if it["blocking"] else "否", "是" if it["gate_blocking"] else "否",
                    it["source"], it["problem"], it["latest_message"] if it["latest_message"] != it["problem"] else "",
                    it.get("proposed_correction") or "未記錄", _fmt_decisions(it["human_decisions"]) or "—",
                    ch.get("before_excerpt") or "—", ch.get("after_excerpt") or "—",
                    {True: "是", False: "否"}.get(ch.get("changed"), "—"),
                    {"not_detected": f"重檢未再出現（第 {rv.get('attempt')} 次）", "still_detected": "仍偵測到"}
                    .get(rv.get("result"), "—"), it["status_reason"],
                    (it["current_integrity"] or {}).get("code") or "—",
                    "、".join(f"{s}!{c}" for s, c in loc[:4]) or "—"])
        idc, clc = ws.cell(row=i, column=1), ws.cell(row=i, column=6)
        if it["marker"] == "red":
            idc.font = clc.font = RED_FONT
        elif it["marker"] == "yellow":
            idc.fill = clc.fill = YELLOW_FILL
        if loc:
            idc.hyperlink = f"#'{loc[0][0]}'!{loc[0][1]}"
    widths(ws, [16, 6, 16, 16, 30, 14, 16, 8, 8, 26, 60, 40, 40, 50, 30, 30, 8, 18, 40, 22, 30])
    ws.freeze_panes = "B5"


def integrity_sheet(wb, model, header, row, widths) -> None:
    ic, an, ids = model["integrity"], model["analysis"], model["ids"]
    ws = wb.create_sheet("目前完整性與Gate歷程", 2)
    ws["A1"] = "歷史 Gate 決定照原紀錄保留；目前完整性以今日規則重新檢核目前狀態。歷史通過不覆蓋目前的確認錯誤。"
    ws["A1"].font = Font(bold=True)
    rows = [("分析狀態", an["label_zh"]), ("目前完整性", IC_STATUS_ZH[ic["status"]]),
            ("run_id", ids["run_id"]), ("revision_id", ids.get("revision_id")), ("export_id", ids.get("export_id")),
            ("檢核時間", ic["checked_at"]),
            ("封鎖原因", "；".join(an["blocked_reasons"]) or "無"), ("部分結果原因", "；".join(an["partial_reasons"]) or "無")]
    for i, (k, v) in enumerate(rows, 3):
        row(ws, i, [k, v])
    r0 = len(rows) + 5
    header(ws, r0, ["Gate", "檢核次數", "最後一次結果（歷史）", "最後檢核時間", "目前是否通過（歷史核准）", "核准時豁免議題數"])
    for i, h in enumerate(ic["historical_gates"], r0 + 1):
        row(ws, i, [h["gate"], h["attempts"], h["last_decision"] or "—", h["last_checked_at"] or "—",
                    "通過" if h["passed"] else ("已被取代" if h["superseded"] else "未通過"), h["waived_at_pass"]])
    r1 = r0 + len(ic["historical_gates"]) + 3
    header(ws, r1, ["目前完整性檢核", "類別", "Gate", "對象", "說明"])
    for i, f in enumerate(ic["findings"], r1 + 1):
        row(ws, i, [IC_CODES[f["code"]][2], "紅字：確認錯誤" if f["class"] == "red" else "黃底：需要覆核", f["gate"],
                    f["subject"], f["message"]])
        c = ws.cell(row=i, column=2)
        if f["class"] == "red":
            c.font = RED_FONT
        else:
            c.fill = YELLOW_FILL
    widths(ws, [30, 30, 22, 30, 26, 90])
    for r in ws.iter_rows(min_row=3):
        for c in r:
            c.alignment = Alignment(wrap_text=True, vertical="top")


def analysis_rows(model) -> list:
    an, ids = model["analysis"], model["ids"]
    return [("分析狀態", an["label_zh"] + ("" if an["analysis_status"] == "complete" else
                                          "（原因見「目前完整性與Gate歷程」）")),
            ("revision_id", ids.get("revision_id")), ("export_id", ids.get("export_id")),
            ("標記說明", "紅字＝確認錯誤；亮黃底＝需要覆核（淡黃底仍是可編輯輸入欄）；詳見「議題登錄」。"
                     "分析狀態：" + "／".join(ANALYSIS_ZH.values()))]
