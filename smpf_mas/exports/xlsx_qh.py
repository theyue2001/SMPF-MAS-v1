"""The integrated SMPF quality-house sheet of SMPF_Results.xlsx (engine 0.37.0): the same structure as page 1 of
SMPF_Quality_House.pdf (UR with two-layer classification and importance, DR columns, roof, UR x DR matrix, h / h_norm /
QFD-only rank, SOC three dimensions with weights and the weighted SOC value, the multiplicative joint score M as the
primary ranking, the additive P as a sensitivity row, the final ranking, and the isolated / unresolved items).

Output only: it writes the values the pinned calculation already produced (full precision in the cell; the one-decimal /
three-decimal looks are number formats). The detailed analysis sheets stay as they were; nothing here feeds a calculation.
"""
from __future__ import annotations

from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter as L

from . import qh_view as qv
from .model import METHOD_ZH, ROOF_SYMBOL

SHEET = "整合式SMPF品質屋"
HEAD = PatternFill("solid", fgColor="D9D9D9")
BAND = PatternFill("solid", fgColor="BFBFBF")
ISO = PatternFill("solid", fgColor=qv.ISO_GREY_HEX)
SYS = PatternFill("solid", fgColor="E2EFDA")
THIN = Side(style="thin", color="999999")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
WRAP = Alignment(wrap_text=True, vertical="top")
CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
RED = Font(color="C00000", bold=True)
FIRST_DR_COL = 6  # A No., B UR, C level, D aspect, E importance, F.. DR columns


def _put(ws, r, c, v, fill=None, fmt=None, bold=False, align=None, font=None):
    cell = ws.cell(row=r, column=c, value=v)
    cell.border = BOX
    cell.alignment = align or WRAP
    if fill is not None:
        cell.fill = fill
    if fmt:
        cell.number_format = fmt
    if bold:
        cell.font = Font(bold=True)
    if font is not None:
        cell.font = font
    return cell


def _band(ws, r, text, last_col):
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=last_col)
    c = ws.cell(row=r, column=1, value=text)
    c.fill, c.font, c.alignment = BAND, Font(bold=True, size=12), Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[r].height = 22


def integrated_sheet(wb, model: dict) -> None:
    ws = wb.create_sheet(SHEET, 0)
    m = model
    disp = qv.display_dr_ids(m)
    iso = qv.isolated_ids(m)
    iso_dr, iso_ur = set(iso["dr"]), set(iso["ur"])
    n = len(disp)
    reason_col = FIRST_DR_COL + n
    last = reason_col
    col = {rid: FIRST_DR_COL + i for i, rid in enumerate(disp)}
    ids = m["ids"]

    ws["A1"] = "SMPF Structure｜整合式 SMPF 品質屋（與 SMPF_Quality_House.pdf 第 1 頁同一架構）"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = f"{m['case']['title']}（{ids['case_id']}）｜run {ids['run_id']}｜{m['status']}"
    r = 3
    for line in qv.banner_lines(m):
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=last)
        c = ws.cell(row=r, column=1, value=line)
        c.alignment = Alignment(wrap_text=True, vertical="top")
        if line.startswith("評分性質：SIMULATED") or line.split("　")[0][:2] in ("UR", "DR"):
            c.font = RED
        ws.row_dimensions[r].height = 15 * (1 + len(line) // 110)
        r += 1
    ws.cell(row=r, column=1, value=qv.main_ranking_note()).font = Font(bold=True)
    r += 2

    # ------------------------------------------------ roof (DR x DR)
    _band(ws, r, "Correlations among design requirements｜設計要求間相關（屋頂；不計入 h_j；空白＝未評估，不虛構）", last)
    r += 1
    roof = {tuple(sorted((x["requirement_a"], x["requirement_b"]))): x["correlation"] for x in m["roof"]}
    _put(ws, r, 1, "圖例", HEAD, bold=True)
    ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=5)
    _put(ws, r, 2, "◎ Strong +　○ Weak +　# Strong −　× Weak −", HEAD)
    for rid in disp:
        _put(ws, r, col[rid], rid, ISO if rid in iso_dr else HEAD, bold=True, align=CENTER)
    r += 1
    for i, a in enumerate(disp):
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=5)
        _put(ws, r, 1, a + ("（隔離）" if a in iso_dr else ""), ISO if a in iso_dr else HEAD, bold=True)
        for j, b in enumerate(disp):
            v = None
            fill = ISO if (a in iso_dr or b in iso_dr) else None
            if j > i and not fill:
                corr = roof.get(tuple(sorted((a, b))))
                v = ROOF_SYMBOL.get(corr, "") if corr not in (None, "none") else None
            _put(ws, r, col[b], v, fill, align=CENTER)
        r += 1
    r += 1

    # ------------------------------------------------ section 1: UR x DR
    _band(ws, r, "Need Structuring + House of Quality｜需求結構化與 UR×DR 關係矩陣（Step 2–9）", last)
    r += 1
    names = m.get("core_names") or {}
    hdr = ["No.", "User Needs (WHATs) 使用者需求", "經驗層次（本能／行為／反思層）", "設計面向（造形／功能／使用／情感）",
           "Need Importance 重要度（五人平均，1 位小數）"]
    for k, h in enumerate(hdr, 1):
        _put(ws, r, k, h, HEAD, bold=True, align=CENTER)
    for rid in disp:
        nm = qv.dr_core_name(m, rid) if rid in iso_dr else names.get(rid, "")
        _put(ws, r, col[rid], f"{rid}\n{nm}".strip() + ("\n（隔離）" if rid in iso_dr else ""),
             ISO if rid in iso_dr else HEAD, bold=True, align=CENTER)
    _put(ws, r, reason_col, "排除／隔離原因", HEAD, bold=True)
    ws.row_dimensions[r].height = 78
    r += 1
    for idx, u in enumerate(m["needs"], 1):
        u_iso = u["need_id"] in iso_ur
        f = ISO if u_iso else None
        _put(ws, r, 1, idx, f, align=CENTER)
        _put(ws, r, 2, f"{u['need_id']} {u['text']}", f)
        lv = qv.class_text(u)
        level, _, rest = lv.partition("／")
        _put(ws, r, 3, level, f)
        _put(ws, r, 4, rest, f)
        _put(ws, r, 5, None if u_iso else u["k"], f, fmt="0.0", align=CENTER)
        if u_iso:
            ws.cell(row=r, column=5).value = "—"
        for rid in disp:
            if u_iso or rid in iso_dr:
                _put(ws, r, col[rid], "—", ISO, align=CENTER)
            else:
                _put(ws, r, col[rid], m["relations"].get(f"{u['need_id']}|{rid}"), align=CENTER)
        _put(ws, r, reason_col, iso["ur"].get(u["need_id"]), f, font=RED if u_iso else None)
        r += 1
    for lab, src, fmt_ in (("QFD Requirement Importance (h_j) 系統值", m["h"], "0.000"),
                           ("Normalized QFD Importance (h_j,norm) 系統值", m["q"], "0.000"),
                           ("QFD-Only Ranking 名次（比較用）", m["qfd_only_rank"], "0")):
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=5)
        _put(ws, r, 1, lab, HEAD, bold=True)
        for rid in disp:
            if rid in iso_dr:
                _put(ws, r, col[rid], "—", ISO, align=CENTER)
            else:
                _put(ws, r, col[rid], src.get(rid), SYS, fmt=fmt_, align=CENTER)
        r += 1
    r += 1

    # ------------------------------------------------ section 2: SOC
    _band(ws, r, "SOC-Based Evaluation of Design Requirements｜SOC 心理支持價值評估（Step 10–11）", last)
    r += 1
    w = m["soc"]["weights"]
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=5)
    _put(ws, r, 1, "SOC Relative Weights 權重（等權重顯示為 1/3；儲存值保留完整精度）", HEAD, bold=True)
    for k, (lab, key) in enumerate((("w_C 可理解性", "comprehensibility"), ("w_M 可管理性", "manageability"),
                                    ("w_Me 意義感", "meaningfulness"))):
        _put(ws, r, FIRST_DR_COL + 2 * k, lab, HEAD, bold=True)
        txt = qv.weight_text(w[key])
        _put(ws, r, FIRST_DR_COL + 2 * k + 1, w[key], SYS, fmt="# ?/?" if txt in ("1/3", "2/3") else "0.00",
             align=CENTER)
    r += 1
    avg = "（五人平均）" if (m.get("r3") or {}).get("ratings", {}).get("independent_mean") else ""
    soc = m["soc"]
    rows = [(f"Comprehensibility (1–7 rating){avg}", {d: soc["ratings"][d]["comprehensibility"] for d in soc["ratings"]}, "0.0"),
            (f"Manageability (1–7 rating){avg}", {d: soc["ratings"][d]["manageability"] for d in soc["ratings"]}, "0.0"),
            (f"Meaningfulness (1–7 rating){avg}", {d: soc["ratings"][d]["meaningfulness"] for d in soc["ratings"]}, "0.0"),
            ("Comprehensibility (normalized)", soc["normalized"]["comprehensibility"], "0.000"),
            ("Manageability (normalized)", soc["normalized"]["manageability"], "0.000"),
            ("Meaningfulness (normalized)", soc["normalized"]["meaningfulness"], "0.000"),
            ("Weighted SOC Support Value (SOC_j) 心理支持價值", soc["s"], "0.000")]
    for lab, src, fmt_ in rows:
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=5)
        _put(ws, r, 1, lab, HEAD, bold=True)
        for rid in disp:
            if rid in iso_dr:
                _put(ws, r, col[rid], "—", ISO, align=CENTER)
            else:
                _put(ws, r, col[rid], src.get(rid), SYS, fmt=fmt_, align=CENTER)
        r += 1
    r += 1

    # ------------------------------------------------ section 3: joint
    _band(ws, r, "QFD × SOC Joint Prioritization｜QFD–SOC 整合排序（Step 12–13）", last)
    r += 1
    rk = {x["requirement_id"]: x for x in m["rankings"]}
    final = m["final"]
    ab = m["integration_weights"]
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=5)
    _put(ws, r, 1, "QFD–SOC Weights（α, β；僅用於加權加法式 P 敏感度分析）", HEAD, bold=True)
    _put(ws, r, FIRST_DR_COL, "α QFD", HEAD, bold=True)
    _put(ws, r, FIRST_DR_COL + 1, ab["alpha"], SYS, fmt="0.00", align=CENTER)
    _put(ws, r, FIRST_DR_COL + 2, "β SOC", HEAD, bold=True)
    _put(ws, r, FIRST_DR_COL + 3, ab["beta"], SYS, fmt="0.00", align=CENTER)
    r += 1

    def joint_row(lab, fn, fmt_):
        nonlocal r
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=5)
        _put(ws, r, 1, lab, HEAD, bold=True)
        for rid in disp:
            if rid in iso_dr or rid not in rk:
                _put(ws, r, col[rid], "—", ISO, align=CENTER)
            else:
                _put(ws, r, col[rid], fn(rid), SYS, fmt=fmt_, align=CENTER)
        r += 1
    joint_row("【主要】Multiplicative Joint Appraisal 乘法式聯合 M_j = Q_j × S_j（QFD × SOC）",
              lambda d: rk[d]["step12_multiplicative_joint_strength"], "0.000")
    joint_row("【主要】M 名次", lambda d: rk[d]["multiplicative_rank"], "0")
    joint_row("【敏感度分析，非主要排序】Weighted-Addition Score 加權加法式 P_j = α·Q_j + β·S_j",
              lambda d: rk[d]["step13_weighted_additive_score"], "0.000")
    joint_row("【敏感度分析】P 名次", lambda d: rk[d]["weighted_additive_rank"], "0")
    if final:
        sc_key = ("step12_multiplicative_joint_strength" if final["method"] == "multiplicative_step12"
                  else "step13_weighted_additive_score")
        joint_row(f"最終排序所依分數：{METHOD_ZH[final['method']]}（QFD × SOC 乘法式分數，不是 SOC 分數）",
                  lambda d: rk[d][sc_key], "0.000")
        joint_row("Final Design Requirement Ranking 最終排序位置（並列顯示共同名次）",
                  lambda d: (f"{final['rank'][d]}（並列）" if final["tied"].get(d) else final["position"][d]), "0")
    r += 1

    # ------------------------------------------------ isolated / unresolved
    _band(ws, r, "Unresolved / Isolated｜未解決與隔離項目（已標記；研究用輸出，不代表已通過安全審查或具備部署資格）", last)
    r += 1
    from .xlsx_r3 import safety_open_text
    items = [f"{rid}　{why}" for rid, why in {**iso["ur"], **iso["dr"]}.items()]
    so_text = safety_open_text(qv.release_of(m))
    if so_text:
        items.append(so_text)
    items.append("研究用輸出：安全項目的辨識、判定、自我修訂、隔離與未解決紀錄全部保留；本表不是安全驗證，也不是可部署判定。")
    for t in items:
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=last)
        c = ws.cell(row=r, column=1, value=t)
        c.alignment = Alignment(wrap_text=True, vertical="top")
        ws.row_dimensions[r].height = 15 * (1 + len(t) // 110)
        r += 1

    widths = [6, 44, 12, 14, 14] + [11] * n + [48]
    for i, wd in enumerate(widths, 1):
        ws.column_dimensions[L(i)].width = wd
    ws.freeze_panes = None
