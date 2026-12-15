"""SMPF_Quality_House.pdf rendered with reportlab.

Page 1 follows 01_Project_Brief/SMPF_Quality_House_reference.png: Input box,
Need Structuring (steps 2–4), WHATs + importance, roof matrix, HOWs,
relationship matrix, h_j / h_norm / QFD-only rows, SOC section (steps 10–11),
joint section (steps 12–13) and the Output box. Deviation from the reference
image (OD-1): the final-ranking row names the method the design team selected
instead of a fixed "by P_j", and shows "not decided" until a decision exists.

Content is never truncated: text wraps, and the page grows A3 -> A2 -> A1
(landscape) before design requirements are split over continuation pages.
Appendix pages: three-ranking comparison + design-team decision, UR/evidence
traceability and roof correlations.
"""
from __future__ import annotations

import os
from pathlib import Path

from reportlab.lib.pagesizes import A1, A2, A3, landscape
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from . import qh_view as qv
from .model import CATEGORY_ZH, LEVEL_ZH, METHOD_ZH, ROOF_SYMBOL, consensus_dims, human_reviewed_dims, simulated_dims
from .review import (REVIEW_STATE_ZH, STATEMENT_SENS, dr_trace_rows, findings_text, ranking_rows, roof_summary,
                     top_k_overlap, ur_trace_rows)

FONT_CANDIDATES = [
    ("C:/Windows/Fonts/msjh.ttc", "C:/Windows/Fonts/msjhbd.ttc"),
    ("C:/Windows/Fonts/mingliu.ttc", None),
    ("/System/Library/Fonts/PingFang.ttc", None),
    ("/System/Library/Fonts/STHeiti Medium.ttc", None),  # recent macOS no longer ships PingFang.ttc at this path
    ("/System/Library/Fonts/STHeiti Light.ttc", None),
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"),
]
GREY, DARK, LIGHT = (0.85, 0.85, 0.85), (0.15, 0.15, 0.15), (0.95, 0.95, 0.95)
MARK_RED, MARK_YELLOW = (0.75, 0.0, 0.0), (1.0, 1.0, 0.0)  # 0.9.0: confirmed error / requires review (same as Excel)
LEVELS = ("visceral", "behavioral", "reflective")
CATS = ("form", "function", "use", "emotion")
DIMS = ("comprehensibility", "manageability", "meaningfulness")
SCALES = (1.35, 1.2, 1.1, 1.0, 0.9, 0.8, 0.72, 0.65)
PAGE_MARGIN = 24  # the Output box is kept at least this far from the page edge
ROOF_LEGEND_LINES = 6.0  # roof title (2 lines) + 2 legend rows + note, in leads; minimum roof height


def register_fonts() -> tuple[str, str]:
    env = os.environ.get("SMPF_PDF_FONT")
    cands = [(env, None)] + FONT_CANDIDATES if env else FONT_CANDIDATES
    for reg, bold in cands:
        if reg and Path(reg).exists():
            try:
                kw = {"subfontIndex": 0} if reg.lower().endswith(".ttc") else {}
                pdfmetrics.registerFont(TTFont("SMPF-CJK", reg, **kw))
                bname = "SMPF-CJK"
                if bold and Path(bold).exists():
                    kwb = {"subfontIndex": 0} if bold.lower().endswith(".ttc") else {}
                    pdfmetrics.registerFont(TTFont("SMPF-CJK-Bold", bold, **kwb))
                    bname = "SMPF-CJK-Bold"
                return "SMPF-CJK", bname
            except Exception:  # pragma: no cover - font specific
                continue
    pdfmetrics.registerFont(UnicodeCIDFont("MSung-Light"))  # viewer-supplied CJK font
    return "MSung-Light", "MSung-Light"


def fmt(v, nd=3):
    if v is None:
        return ""
    if isinstance(v, float):
        return f"{v:.{nd}f}"
    return str(v)


class Painter:
    def __init__(self, path, size, model, font, bold):
        self.W, self.H = size
        self.c = canvas.Canvas(str(path), pagesize=size)
        self.c.setTitle(f"SMPF_Quality_House {model['ids']['case_id']} {model['ids']['run_id']}")
        self.c.setSubject(model["analysis"]["label_zh"] if model.get("layout") in ("decision", "diagnostic")
                          and model.get("analysis") else model["status"])
        self.m, self.font, self.bold = model, font, bold
        self.page = 0
        self.axis_labels = []  # 0.6.0: what the HOWs axis shows, for the export check after G4

    # ------------------------------------------------------------ primitives
    def sw(self, text, size, bold=False):
        return pdfmetrics.stringWidth(str(text), self.bold if bold else self.font, size)

    def text(self, x, y, s, size=8, bold=False, align="left", color=DARK):
        self.c.setFillColorRGB(*color)
        self.c.setFont(self.bold if bold else self.font, size)
        s = str(s)
        if align == "center":
            self.c.drawCentredString(x, y, s)
        elif align == "right":
            self.c.drawRightString(x, y, s)
        else:
            self.c.drawString(x, y, s)

    def wrap(self, s, width, size, bold=False) -> list[str]:
        lines = []
        for para in str(s).split("\n"):
            cur = ""
            for ch in para:
                if self.sw(cur + ch, size, bold) > width and cur:
                    cut = cur.rfind(" ")
                    if ch.isascii() and ch != " " and cut > 0 and cur[-1].isascii():
                        lines.append(cur[:cut])
                        cur = cur[cut + 1:] + ch
                    else:
                        lines.append(cur)
                        cur = "" if ch == " " else ch
                else:
                    cur += ch
            lines.append(cur)
        return lines or [""]

    def vlabel(self, cx, y0, label, length, width, size, bold=False) -> str:
        """0.6.0 handbook v0.10.7: a column label written bottom-to-top (rotated 90°) inside a DR header cell of
        `width` x `length`; wraps into as many vertical lines as the width allows, '…' only when it cannot fit
        (the full name is in Appendix 'DR 名稱對照'). Returns the text actually drawn."""
        lh = size * 1.15
        lines = self.wrap(label, max(length, size), size, bold)
        room = max(1, int((width - 2) // lh))
        if len(lines) > room:
            lines = lines[:room]
            last = lines[-1]
            while last and self.sw(last + "…", size, bold) > length:
                last = last[:-1]
            lines[-1] = last + "…"
        block = len(lines) * lh
        self.c.setFillColorRGB(*DARK)
        self.c.setFont(self.bold if bold else self.font, size)
        for k, line in enumerate(lines):
            self.c.saveState()
            self.c.translate(cx - block / 2 + (k + 1) * lh - 0.25 * size, y0)
            self.c.rotate(90)
            self.c.drawString(0, 0, line)
            self.c.restoreState()
        return "".join(lines)

    def box(self, x, y, w, h, fill=None, radius=0, lw=0.6):
        self.c.setLineWidth(lw)
        self.c.setStrokeColorRGB(0.3, 0.3, 0.3)
        if fill:
            self.c.setFillColorRGB(*fill)
        if radius:
            self.c.roundRect(x, y, w, h, radius, stroke=1, fill=1 if fill else 0)
        else:
            self.c.rect(x, y, w, h, stroke=1, fill=1 if fill else 0)

    def roof_symbol(self, x, y, corr, size):
        """Vector symbols so no font glyph can go missing: ◎ ○ # ×."""
        r = size * 0.42
        self.c.setStrokeColorRGB(*DARK)
        self.c.setLineWidth(0.8)
        if corr == "strong_positive":
            self.c.circle(x, y, r, stroke=1, fill=0)
            self.c.circle(x, y, r * 0.45, stroke=1, fill=0)
        elif corr == "weak_positive":
            self.c.circle(x, y, r, stroke=1, fill=0)
        elif corr == "strong_negative":
            self.text(x, y - size * 0.35, "#", size=size, bold=True, align="center")
        elif corr == "weak_negative":
            self.c.line(x - r, y - r, x + r, y + r)
            self.c.line(x - r, y + r, x + r, y - r)

    def step(self, x, y, n, r=6.5):
        self.c.setFillColorRGB(*DARK)
        self.c.circle(x, y, r, stroke=0, fill=1)
        self.text(x, y - r * 0.45, n, size=r * 1.15, bold=True, align="center", color=(1, 1, 1))

    def arrow_down(self, x, y1, y2):
        self.c.setStrokeColorRGB(*DARK)
        self.c.line(x, y1, x, y2 + 4)
        p = self.c.beginPath()
        p.moveTo(x - 3.5, y2 + 5)
        p.lineTo(x + 3.5, y2 + 5)
        p.lineTo(x, y2)
        p.close()
        self.c.setFillColorRGB(*DARK)
        self.c.drawPath(p, stroke=0, fill=1)

    def arrow_right(self, x1, x2, y):
        self.c.setStrokeColorRGB(*DARK)
        self.c.line(x1, y, x2 - 4, y)
        p = self.c.beginPath()
        p.moveTo(x2 - 5, y + 3.5)
        p.lineTo(x2 - 5, y - 3.5)
        p.lineTo(x2, y)
        p.close()
        self.c.setFillColorRGB(*DARK)
        self.c.drawPath(p, stroke=0, fill=1)

    def frame(self, title):
        """New page with header, footer and (for drafts) a watermark."""
        if self.page:
            self.c.showPage()
        self.page += 1
        ids, W, H = self.m["ids"], self.W, self.H
        self.box(18, H - 50, W - 36, 32, fill=GREY, radius=6)
        self.text(W / 2, H - 39, title, size=16, bold=True, align="center")
        an = self.m.get("analysis") if self.m.get("layout") in ("decision", "diagnostic") else None
        if an:  # engine 0.9.0: the analysis status replaces the bare FINAL / DRAFT label (decision layout)
            self.text(W - 30, H - 39, an["short_zh"] + ("" if self.m["status"] == "FINAL" else "｜DRAFT"), size=11,
                      bold=True, align="right",
                      color=(0.1, 0.45, 0.1) if an["analysis_status"] == "complete" else (0.75, 0.1, 0.1))
        else:
            self.text(W - 30, H - 39, self.m["status"], size=11, bold=True, align="right",
                      color=(0.75, 0.1, 0.1) if self.m["status"] == "DRAFT" else (0.1, 0.45, 0.1))
        foot = (f"case_id {ids['case_id']} ｜ run_id {ids['run_id']} ｜ 條件 {ids['condition']} ｜ "
                f"{ids['method_version']} ｜ {'排序政策登錄' if self.m.get('r3') else '決策'} {ids['decision_id'] or '未決定'} v{ids['decision_version'] or '-'} ｜ "
                + (f"revision {ids['revision_id']} ｜ export {ids.get('export_id') or '-'} ｜ " if an else "")
                + f"計算模組 sha256 {ids['scoring_sha256'][:12]}… ｜ 手冊 {str(ids.get('manual_label') or '-').split('（')[0]} ｜ 引擎 {ids['engine_version']} ｜ "
                + f"{'沙盒分支' if ids.get('execution_kind') == 'sandbox_branch' else '新執行'} ｜ 第 {self.page} 頁")
        self.text(18, 10, foot, size=6.5, color=(0.35, 0.35, 0.35))
        rs = (self.m.get("csi_report") or {}).get("result_status") if self.m.get("layout") == "decision" else None
        if rs:  # engine 0.8.0 (CSI-0.1 P2-8): complete / partial, final / provisional, development test on every page
            self.text(W - 30, H - 60, rs["label_zh"], size=7.5, bold=True, align="right",
                      color=(0.1, 0.45, 0.1) if rs["completeness"] == "complete" and rs["data"] == "formal_evaluation"
                      else (0.75, 0.1, 0.1))
        if self.m.get("ur_limit_trial"):  # 0.7.0 (RD-ULC-TIER-20261118)
            t = self.m["ur_limit_trial"]
            self.text(18, 28, f"UR 數量：開發試行規則 {t['policy_id']}（候選）｜{t['formal_urs']} 項 UR 經研究者審查 "
                              f"{t['review_decision_id']} 放行｜非正式評估規則", size=6.5, color=(0.75, 0.1, 0.1))
        if self.m.get("dev_test"):  # 0.5.1: development-test result, simulated data (never formal research evidence)
            self.text(30, H - 39, "開發測試結果｜模擬資料，非正式研究證據", size=9, bold=True, color=(0.75, 0.1, 0.1))
            self.c.saveState()
            self.c.setFillColorRGB(0.8, 0.1, 0.1, alpha=0.07)
            self.c.translate(W / 2, H / 2 - 120)
            self.c.rotate(25)
            self.c.setFont(self.bold, 60)
            self.c.drawCentredString(0, 0, "開發測試結果")
            self.c.restoreState()
        if self.m.get("sandbox"):  # 0.6.2 (RD-ULC-20261118): every page of a pilot sandbox export says so
            self.text(W / 2, H - 62, self.m["sandbox"]["banner"], size=8, bold=True, align="center",
                      color=(0.75, 0.1, 0.1))
            self.text(18, 20, f"PILOT SANDBOX of {self.m['sandbox']['parent_run_id']} ｜ 決議 {self.m['sandbox']['decision_id']} ｜ 執行 {self.m['ids'].get('execution_label')}",
                      size=6.5, color=(0.75, 0.1, 0.1))
            self.c.saveState()
            self.c.setFillColorRGB(0.8, 0.1, 0.1, alpha=0.08)
            self.c.translate(W / 2, H / 2 + 140)
            self.c.rotate(25)
            self.c.setFont(self.bold, 48)
            self.c.drawCentredString(0, 0, "PILOT SANDBOX")
            self.c.restoreState()
        x9 = self.m.get("v0109") or {}
        if (x9.get("mode") or {}).get("mode") == "DEVELOPMENT":  # 0.11.0: the evaluation mode on every page
            self.text(30, H - 60, f"評估模式 {x9['label']}｜開發／試行測試，非正式結果、非實證發現", size=7.5, bold=True,
                      color=(0.75, 0.1, 0.1))
        if (self.m.get("governance") or {}).get("simulated"):  # 0.10.0: simulated SOC on every page
            self.text(W / 2, H - 72, "SOC 含模擬值（SIMULATED）：S、M、P 與排序只供流程測試，不是研究或設計結果",
                      size=8, bold=True, align="center", color=(0.75, 0.1, 0.1))
            self.c.saveState()
            self.c.setFillColorRGB(0.8, 0.1, 0.1, alpha=0.07)
            self.c.translate(W / 2, H / 2 - 260)
            self.c.rotate(25)
            self.c.setFont(self.bold, 54)
            self.c.drawCentredString(0, 0, "SIMULATED SOC")
            self.c.restoreState()
        if self.m["status"] == "DRAFT":
            self.c.saveState()
            self.c.setFillColorRGB(0.8, 0.1, 0.1, alpha=0.10)
            self.c.translate(W / 2, H / 2)
            self.c.rotate(25)
            self.c.setFont(self.bold, 90)
            self.c.drawCentredString(0, 0, "DRAFT 草稿 — 非最終決策")
            self.c.restoreState()

    # ------------------------------------------------------------ generic table with page breaks
    def table(self, x, y, widths, header, rows, title, size=7.5, bottom=30):
        lead = size * 1.3

        def draw_header(yy):
            hh = max(len(self.wrap(h, w - 4, size, True)) for h, w in zip(header, widths)) * lead + 4
            cx = x
            for h, w in zip(header, widths):
                self.box(cx, yy - hh, w, hh, fill=GREY)
                for k, line in enumerate(self.wrap(h, w - 4, size, True)):
                    self.text(cx + 2, yy - 2 - lead * (k + 1) + 2, line, size=size, bold=True)
                cx += w
            return yy - hh

        def lines_of(v, w):
            # engine 0.9.4: {"segments": [{"v", "mark"}, ...]} marks parts of one cell separately (a confirmed error in
            # red next to an unconfirmed assumption on yellow, never one colour for both)
            if isinstance(v, dict) and "segments" in v:
                return [(ln, seg.get("mark")) for seg in v["segments"] for ln in self.wrap(fmt(seg["v"]), w - 4, size)]
            return [(ln, None) for ln in self.wrap(fmt(v["v"] if isinstance(v, dict) and "v" in v else v), w - 4, size)]

        y = draw_header(y)
        for row in rows:
            # engine 0.9.0: a cell may be {"v": value, "mark": "red" | "yellow"} (shared issue-registry markers)
            marks = [v.get("mark") if isinstance(v, dict) and "v" in v else None for v in row]
            wrapped = [lines_of(v, w) for v, w in zip(row, widths)]
            rh = max(len(wl) for wl in wrapped) * lead + 4
            if y - rh < bottom:
                self.frame(title + "（續）")
                y = draw_header(self.H - 62)
            cx = x
            for wl, w, mk in zip(wrapped, widths, marks):
                self.box(cx, y - rh, w, rh, fill=MARK_YELLOW if mk == "yellow" else None)
                for k, (line, lm) in enumerate(wl):
                    ty = y - 2 - lead * (k + 1) + 2
                    if lm == "yellow":
                        self.c.setFillColorRGB(*MARK_YELLOW)
                        self.c.rect(cx + 1, ty - size * 0.3, w - 2, lead, stroke=0, fill=1)
                    if mk == "red" or lm == "red":
                        self.text(cx + 2, ty, line, size=size, bold=True, color=MARK_RED)
                    else:
                        self.text(cx + 2, ty, line, size=size)
                cx += w
            y -= rh
        return y


# ---------------------------------------------------------------- main page
def soc_rows(m) -> int:
    """Rows of the SOC section: 3 ratings + 3 normalized + SOC_j, plus the P1 rating-source row."""
    return 7 + (1 if (m or {}).get("soc", {}).get("rating_provenance") is not None else 0)


BANNER_SIZE, BANNER_LEAD = 8, 10
SOC_RATING_LEGEND_LONG = "Rating source（U＝獨立評分平均，非共識；S＝SIMULATED_PARTICIPANT_RATINGS 模擬；—＝等待評分）"


def _final_label(m) -> str:
    final = m["final"]
    label = (f"Final Design Requirement Ranking (by {METHOD_ZH[final['method']]})" if final
             else "Final Ranking：未決定（待設計團隊選擇方法）")
    if m.get("r3") and final:  # engine 0.19.0 (R3 B7, D01): pre-registered, M primary and final
        label = f"Primary & Final Ranking 主要且最終排序（{METHOD_ZH[final['method']]}；研究者預登錄排序政策）"
    elif m.get("v0107") or (m.get("ranking_policy") or {}).get("enforced"):  # M primary, P sensitivity (v0.10.7+/formal)
        label = (f"Primary Ranking 主要排序（{METHOD_ZH[final['method']]}；P＝敏感度分析）" if final
                 else "Primary Ranking 主要排序：待設計團隊核准（M 為主要、P 為敏感度分析）")
    return label


def _soc_labels(m) -> list:
    """Row labels of the SOC section, in drawing order (also used to size the page)."""
    avg = "（五人平均）" if (m.get("r3") or {}).get("ratings", {}).get("independent_mean") else ""
    labs = [f"Comprehensibility (1–7 rating){avg}", f"Manageability (1–7 rating){avg}", f"Meaningfulness (1–7 rating){avg}",
            "Comprehensibility (normalized)", "Manageability (normalized)", "Meaningfulness (normalized)",
            "Weighted SOC Support Value (SOC_j)"]
    if m["soc"].get("rating_provenance") is not None:
        labs.insert(3, SOC_RATING_LEGEND_LONG)
    return labs


def _joint_labels(m) -> list:
    final = m["final"]
    if not m.get("r3"):
        return ["Multiplicative Joint Appraisal (M_j)［名次］", "Weighted-Addition Score (P_j)［名次］", _final_label(m)]
    labs = ["Multiplicative Joint Appraisal (M_j)［名次］（主要排序：M_j = Q_j × S_j）",
            "Weighted-Addition Score (P_j)［名次］（補充敏感度分析，非主要排序）"]
    if final and final["method"] == "multiplicative_step12":
        labs.append("Final-ranking score: QFD × SOC multiplicative (Q_j × S_j) 最終排序所依乘法式分數")
    labs.append(_final_label(m))
    return labs


def _ur_lines(p, what_w, fs, u, iso_ur) -> list:
    """The lines of one UR row: its text, its two-layer classification and, for an excluded UR, the reason."""
    lines = [(ln, "t") for ln in p.wrap(f"{u['need_id']} {u['text']}", what_w - 4, fs)]
    if p.m.get("r3"):  # engine 0.37.0: the two-layer classification of every UR (R3 runs; earlier layouts unchanged)
        lines += [(ln, "c") for ln in p.wrap("分類：" + qv.class_text(u), what_w - 4, fs * 0.82)]
    if u["need_id"] in iso_ur:
        lines += [(ln, "r") for ln in p.wrap(iso_ur[u["need_id"]], what_w - 4, fs * 0.82)]
    return lines


def _layout(p: Painter, f: float, n: int):
    """Geometry for scale f; returns dict or None if it does not fit."""
    W, H, m = p.W, p.H, p.m
    g = {"f": f, "fs": 8 * f, "lead": 10 * f}
    g["in_x"], g["in_w"] = 18, 120 * f
    g["out_w"] = 150 * f
    g["out_x"] = W - 18 - g["out_w"]
    g["x0"], g["x1"] = g["in_x"] + g["in_w"] + 16, g["out_x"] - 16
    g["box_w"] = 132 * f
    g["tx"] = g["x0"] + g["box_w"] + 14
    g["no_w"], g["what_w"], g["k_w"] = 22 * f, 160 * f, 46 * f
    g["dx0"] = g["tx"] + g["no_w"] + g["what_w"] + g["k_w"]
    g["dx1"] = g["x1"] - 8
    g["colw"] = min(90 * f, (g["dx1"] - g["dx0"]) / n)
    g["dx1"] = g["dx0"] + g["colw"] * n
    if g["colw"] < 30 * f:
        return None
    iso_ur = qv.isolated_ids(m)["ur"]
    g["ur_lines"] = [_ur_lines(p, g["what_w"], g["fs"], u, iso_ur) for u in m["needs"]]
    row_hs = [max(15 * f, len(ls) * g["lead"] + 5) for ls in g["ur_lines"]]
    g["row_hs"] = row_hs
    g["banner"] = [wl for line in qv.banner_lines(m) for wl in p.wrap(line, p.W - 40, BANNER_SIZE)]
    g["banner_h"] = len(g["banner"]) * BANNER_LEAD + 16
    g["roof_h"] = max(min(130 * f, max(40 * f, g["colw"] * n * 0.32)), ROOF_LEGEND_LINES * g["lead"])
    # 0.6.0 handbook v0.10.7: the HOWs axis shows "DR ID + core name" (written vertically); without names (runs
    # before v0.10.7) the header keeps its single-line ID height
    g["hh2"] = 16 * f
    names = m.get("core_names") or {}
    if names:
        size = g["fs"] * 0.85
        longest = max(p.sw(f"{rid} {nm}", size) for rid, nm in names.items())
        g["hh2"] = max(16 * f, min(longest + 10 * f, 130 * f))
    lab_w = g["dx0"] - g["tx"]

    def hsum(labels, rh):
        return sum(max(rh, len(p.wrap(lb, lab_w - 24 * f, g["fs"])) * g["lead"] + 4) for lb in labels)
    need = (62 + g["banner_h"] + g["roof_h"] + 18 + 18 * f + g["hh2"] + sum(row_hs) + 3 * 16 * f + 22   # section 1
            + 20 * f + 30 * f + hsum(_soc_labels(m), 15 * f) + 22             # section 2
            + 20 * f + 30 * f + hsum(_joint_labels(m), 17 * f) + 30)          # section 3 + footer
    return g if need <= H else None


def _main_page(p: Painter, dr_ids: list, part: str):
    m = p.m
    n = len(dr_ids)
    g = None
    for f in SCALES:
        g = _layout(p, f, n)
        if g:
            break
    if g is None:
        raise ValueError("does not fit")
    f, fs, lead = g["f"], g["fs"], g["lead"]
    p.frame("SMPF Structure｜整合式 SMPF 品質屋" + part)
    sub = f"{m['case']['title']}（{m['ids']['case_id']}）"
    p.text(p.W / 2, p.H - 62, sub, size=9, align="center")
    x0, x1, tx, dx0, colw = g["x0"], g["x1"], g["tx"], g["dx0"], g["colw"]
    cx = [dx0 + colw * (i + 0.5) for i in range(n)]
    iso = qv.isolated_ids(m)
    iso_ur, iso_dr = set(iso["ur"]), set(iso["dr"])
    g["iso_dr"] = iso_dr
    for k, ln in enumerate(g["banner"]):
        p.text(p.W / 2, p.H - 84 - k * BANNER_LEAD, ln, size=BANNER_SIZE, align="center",
               color=RED_MARK if ln.startswith("評分性質：SIMULATED") else DARK)
    top = p.H - 70 - g["banner_h"]
    main_top = top
    # ---------------- roof
    base = top - 18 - g["roof_h"]
    width = colw * n
    s = g["roof_h"] / (width / 2)
    c = p.c
    c.setStrokeColorRGB(0.55, 0.55, 0.55)
    c.setLineWidth(0.4)
    for k in range(n + 1):
        xk = dx0 + colw * k
        c.line(xk, base, (xk + g["dx1"]) / 2, base + s * (g["dx1"] - xk) / 2)
        c.line(xk, base, (xk + dx0) / 2, base + s * (xk - dx0) / 2)
    c.setStrokeColorRGB(0.2, 0.2, 0.2)
    c.setLineWidth(0.8)
    c.line(dx0, base, dx0 + width / 2, base + g["roof_h"])
    c.line(g["dx1"], base, dx0 + width / 2, base + g["roof_h"])
    roof = {tuple(sorted((r["requirement_a"], r["requirement_b"]))): r["correlation"] for r in m["roof"]}
    for i in range(n):
        for j in range(i + 1, n):
            corr = roof.get(tuple(sorted((dr_ids[i], dr_ids[j]))))
            if corr not in (None, "none"):
                p.roof_symbol((cx[i] + cx[j]) / 2, base + s * (j - i) * colw / 2, corr,
                              min(fs * 1.2, s * colw * 0.45))
    # title + two-column legend, anchored to the roof top so it never runs into the table below
    # (_layout reserves roof_h >= ROOF_LEGEND_LINES * lead)
    title_y = base + g["roof_h"] - 1.0 * lead
    p.text(tx + 4 * f, title_y, "Correlations among design requirements", size=fs, align="left")
    p.text(tx + 4 * f, title_y - lead, "設計要求間相關（屋頂矩陣；不計入 h_j）", size=fs * 0.9)
    legend = ((("strong_positive", "Strong +"), ("weak_positive", "Weak +")),
              (("strong_negative", "Strong -"), ("weak_negative", "Weak -")))
    for k, row in enumerate(legend):
        yy = title_y - (2.2 + 1.1 * k) * lead
        for c, (corr, lab) in enumerate(row):
            x = tx + (10 + 80 * c) * f
            p.roof_symbol(x, yy + fs * 0.3, corr, fs)
            p.text(x + 8 * f, yy, lab, size=fs * 0.9)
    p.text(tx + 4 * f, title_y - 4.4 * lead, "空白＝未評估（不虛構）", size=fs * 0.9)
    # ---------------- section 1 table
    y = base
    hh1, hh2 = 18 * f, g["hh2"]
    p.box(tx, y - hh1 - hh2, g["no_w"], hh1 + hh2, fill=LIGHT)
    p.text(tx + g["no_w"] / 2, y - hh1 - hh2 / 2, "No.", size=fs, align="center")
    p.box(tx + g["no_w"], y - hh1 - hh2, g["what_w"], hh1 + hh2, fill=LIGHT)
    p.step(tx + g["no_w"] + 12 * f, y - (hh1 + hh2) / 2 + 2, "4", 6 * f)
    p.text(tx + g["no_w"] + 22 * f, y - (hh1 + hh2) / 2, "User Needs (WHATs) 使用者需求", size=fs, bold=True)
    p.box(tx + g["no_w"] + g["what_w"], y - hh1 - hh2, g["k_w"], hh1 + hh2, fill=LIGHT)
    p.step(tx + g["no_w"] + g["what_w"] + 9 * f, y - 8 * f, "5", 5.5 * f)
    p.text(tx + g["no_w"] + g["what_w"] + g["k_w"] / 2 + 4 * f, y - hh1 - 2 * f, "Need", size=fs * 0.85,
           align="center")
    p.text(tx + g["no_w"] + g["what_w"] + g["k_w"] / 2, y - hh1 - hh2 + 4 * f, "Importance", size=fs * 0.85,
           align="center")
    p.box(dx0, y - hh1, width, hh1, fill=LIGHT)
    p.step(dx0 + 10 * f, y - hh1 / 2, "6", 6 * f)
    hows = "Design Requirements (HOWs) 設計要求"
    if p.sw(hows, fs, True) + 80 * f > width:
        hows = "HOWs 設計要求" if p.sw("HOWs 設計要求", fs, True) + 70 * f <= width else "HOWs"
    p.text(dx0 + 20 * f, y - hh1 / 2 - fs * 0.35, hows, size=fs, bold=True)
    names = m.get("core_names") or {}
    for i, rid in enumerate(dr_ids):
        if rid in iso_dr:  # isolated / excluded DR: grey column, drawn but never an axis label of the calculation
            p.box(dx0 + colw * i, y - hh1 - hh2, colw, hh2, fill=qv.ISO_GREY)
            cn = qv.dr_core_name(m, rid)
            p.vlabel(cx[i], y - hh1 - hh2 + 4 * f, f"{rid} {cn}（隔離）" if cn else f"{rid}（隔離）", hh2 - 8 * f, colw,
                     fs * 0.85)
            continue
        p.box(dx0 + colw * i, y - hh1 - hh2, colw, hh2, fill=LIGHT)
        if names:  # 0.6.0 handbook v0.10.7: never only "DR01"
            label = f"{rid} {names.get(rid) or '（未命名）'}"
            drawn = p.vlabel(cx[i], y - hh1 - hh2 + 4 * f, label, hh2 - 8 * f, colw, fs * 0.85)
            p.axis_labels.append({"requirement_id": rid, "label": label, "drawn": drawn})
        else:
            p.text(cx[i], y - hh1 - hh2 / 2 - fs * 0.35, rid, size=fs, bold=True, align="center")
            p.axis_labels.append({"requirement_id": rid, "label": rid, "drawn": rid})
    y -= hh1 + hh2
    s1_top = y
    for idx, (u, rh, ulines) in enumerate(zip(m["needs"], g["row_hs"], g["ur_lines"]), 1):
        u_iso = u["need_id"] in iso_ur
        gf = qv.ISO_GREY if u_iso else None
        p.box(tx, y - rh, g["no_w"], rh, fill=gf)
        p.text(tx + g["no_w"] / 2, y - rh / 2 - fs * 0.35, idx, size=fs, align="center")
        p.box(tx + g["no_w"], y - rh, g["what_w"], rh, fill=gf)
        for k, (line, kind) in enumerate(ulines):
            p.text(tx + g["no_w"] + 2, y - 3 - lead * (k + 1) + 2 * f, line, size=fs if kind == "t" else fs * 0.82,
                   color=RED_MARK if kind == "r" else DARK)
        p.box(tx + g["no_w"] + g["what_w"], y - rh, g["k_w"], rh, fill=gf)
        p.text(tx + g["no_w"] + g["what_w"] + g["k_w"] / 2, y - rh / 2 - fs * 0.35,
               "—" if u_iso else qv.fmt1(u["k"]), size=fs, align="center")
        for i, rid in enumerate(dr_ids):
            p.box(dx0 + colw * i, y - rh, colw, rh, fill=qv.ISO_GREY if (u_iso or rid in iso_dr) else None)
            val = m["relations"].get(f"{u['need_id']}|{rid}")
            p.text(cx[i], y - rh / 2 - fs * 0.35, "—" if (u_iso or rid in iso_dr) else ("" if val is None else val),
                   size=fs, align="center")
        y -= rh
    p.step(dx0 + width - 34 * f, s1_top + hh2 + hh1 / 2, "7", 5.5 * f)
    p.text(dx0 + width - 26 * f, s1_top + hh2 + hh1 / 2 - fs * 0.35, "r_ij", size=fs * 0.9)
    rows1 = [("8", "QFD Requirement Importance (h_j)", {r: fmt(m["h"][r]) for r in dr_ids if r in m["h"]}),
             ("9", "Normalized QFD Importance (h_j,norm)", {r: fmt(m["q"][r]) for r in dr_ids if r in m["q"]}),
             ("", "QFD-Only Ranking (comparison) 比較用",
              {r: fmt(m["qfd_only_rank"][r]) for r in dr_ids if r in m["qfd_only_rank"]})]
    rh = 16 * f
    lab_w = g["no_w"] + g["what_w"] + g["k_w"]
    for stp, lab, vals in rows1:
        p.box(tx, y - rh, lab_w, rh, fill=LIGHT)
        if stp:
            p.step(tx + 10 * f, y - rh / 2, stp, 5.5 * f)
        p.text(tx + 20 * f, y - rh / 2 - fs * 0.35, lab, size=fs)
        for i, rid in enumerate(dr_ids):
            p.box(dx0 + colw * i, y - rh, colw, rh, fill=qv.ISO_GREY if rid in iso_dr else None)
            p.text(cx[i], y - rh / 2 - fs * 0.35, vals.get(rid, "—"), size=fs, align="center")
        y -= rh
    s1_bottom = y
    # need structuring box
    bx, bw = x0 + 6, g["box_w"]
    btop = main_top - 6
    p.box(bx, s1_bottom, bw, btop - s1_bottom, radius=4)
    p.box(bx, btop - 18 * f, bw, 18 * f, fill=GREY, radius=4)
    p.text(bx + bw / 2, btop - 12 * f, "Need Structuring 需求結構化", size=fs, bold=True, align="center")
    cnt = m["classification_counts"]
    lv = "｜".join(f"{LEVEL_ZH[l]} {sum(v for (a, _), v in cnt.items() if a == l)}" for l in LEVELS)
    ct = "｜".join(f"{CATEGORY_ZH[c_]} {sum(v for (_, b), v in cnt.items() if b == c_)}" for c_ in CATS)
    dd = m.get("dedup") or {}
    cnts = qv.counts(m)
    blocks = [("2", "Classify user experience\nVisceral / Behavioral / Reflective\n" + lv),
              ("3", "Classify design aspect\nForm / Function / Use / Emotion\n" + ct),
              ("4", "Review overlap and duplicate needs\n"
                    f"UR 原始 {cnts['ur_raw']}／有效 {cnts['ur_valid']}；DR 原始 {cnts['dr_raw']}／有效 {cnts['dr_valid']}\n"
                    f"合併 {len(dd.get('merges', []))}／拆分 {len(dd.get('splits', []))}"
                    + ("" if dd.get("performed") else "\n（代理未提供紀錄；G1 人工確認）"))]
    yy = btop - 24 * f
    for stp, txt in blocks:
        lines = sum((p.wrap(t, bw - 26 * f, fs * 0.9) for t in txt.split("\n")), [])
        h = len(lines) * lead + 8 * f
        p.box(bx + 4, yy - h, bw - 8, h, radius=3)
        p.step(bx + 13 * f, yy - 9 * f, stp, 5.5 * f)
        for k, line in enumerate(lines):
            p.text(bx + 22 * f, yy - 4 * f - lead * (k + 1) + 2 * f, line, size=fs * 0.9)
        yy -= h + 5 * f
    # ---------------- section 2: SOC
    p.arrow_down(dx0 + width / 2, s1_bottom - 2, s1_bottom - 16 * f)
    y = s1_bottom - 18 * f
    band = 20 * f
    p.box(x0 + 2, y - band, x1 - x0 - 4, band, fill=GREY, radius=4)
    p.text((x0 + x1) / 2, y - band / 2 - fs * 0.4, "SOC-Based Evaluation of Design Requirements｜SOC 心理支持價值評估",
           size=fs * 1.15, bold=True, align="center")
    y -= band + 6 * f
    valid = [r for r in dr_ids if r not in iso_dr]
    avg_tag = "（五人平均）" if (m.get("r3") or {}).get("ratings", {}).get("independent_mean") else ""
    rows2 = [("10", f"Comprehensibility (1–7 rating){avg_tag}",
              {r: qv.fmt1(m["soc"]["ratings"][r]["comprehensibility"]) for r in valid}),
             ("", f"Manageability (1–7 rating){avg_tag}", {r: qv.fmt1(m["soc"]["ratings"][r]["manageability"]) for r in valid}),
             ("", f"Meaningfulness (1–7 rating){avg_tag}", {r: qv.fmt1(m["soc"]["ratings"][r]["meaningfulness"]) for r in valid}),
             ("", "Comprehensibility (normalized)", {r: fmt(m["soc"]["normalized"]["comprehensibility"][r]) for r in valid}),
             ("", "Manageability (normalized)", {r: fmt(m["soc"]["normalized"]["manageability"][r]) for r in valid}),
             ("", "Meaningfulness (normalized)", {r: fmt(m["soc"]["normalized"]["meaningfulness"][r]) for r in valid}),
             ("11", "Weighted SOC Support Value (SOC_j)", {r: fmt(m["soc"]["s"][r]) for r in valid})]
    prov = m["soc"].get("rating_provenance")
    if prov is not None:  # 0.4.4 P1: which ratings a person gave (H) — the rest are agent candidates
        def _src(r):
            h, sm, u = human_reviewed_dims(prov, r), simulated_dims(prov, r), consensus_dims(prov, r)
            return "；".join(x for x in (("H: " + "/".join(h)) if h else "", ("U: " + "/".join(u)) if u else "",
                                         ("S: " + "/".join(sm)) if sm else "") if x) or "—"
        legend = ("Rating source（U＝獨立評分平均，非共識；S＝SIMULATED_PARTICIPANT_RATINGS 模擬；—＝等待評分）"
                  if m.get("r3") and m["r3"]["ratings"].get("independent_mean") else
                  "Rating source（U＝使用者共識 R09；S＝SIMULATED_USER_CONSENSUS 模擬；—＝等待共識）" if m.get("r3") else
                  "Rating source（H＝人工審查 P1；S＝SIMULATED 模擬值；—＝代理候選）")
        rows2.insert(3, ("", legend, {r: _src(r) for r in valid}))
    y2 = _section_table(p, g, dr_ids, y, "Requirement-Level SOC Appraisal", "Aligned to Design Requirements (HOWs)",
                        rows2, 15 * f)
    w = m["soc"]["weights"]
    _weights_box(p, g, y, y2, "SOC Relative Weights", "11", "Weight selection",
                 [("Comprehensibility (w_C)", w["comprehensibility"]), ("Manageability (w_M)", w["manageability"]),
                  ("Meaningfulness (w_Me)", w["meaningfulness"])], "Weights sum to 1 (context-dependent)")
    # ---------------- section 3: joint
    p.arrow_down(dx0 + width / 2, y2 - 2, y2 - 16 * f)
    y = y2 - 18 * f
    p.box(x0 + 2, y - band, x1 - x0 - 4, band, fill=GREY, radius=4)
    p.text((x0 + x1) / 2, y - band / 2 - fs * 0.4, "QFD × SOC Joint Prioritization｜QFD–SOC 整合排序", size=fs * 1.15,
           bold=True, align="center")
    y -= band + 6 * f
    rk = {r["requirement_id"]: r for r in m["rankings"]}
    final = m["final"]
    final_label = _final_label(m)
    jl = _joint_labels(m)
    rows3 = [("12", jl[0], {r: f"{fmt(rk[r]['step12_multiplicative_joint_strength'])} [{rk[r]['multiplicative_rank']}]" for r in valid}),
             ("13", jl[1], {r: f"{fmt(rk[r]['step13_weighted_additive_score'])} [{rk[r]['weighted_additive_rank']}]" for r in valid})]
    if final and final["method"] == "multiplicative_step12" and m.get("r3"):  # the score that ranks the final row, not SOC_j
        rows3.append(("", jl[2], {r: fmt(rk[r]["step12_multiplicative_joint_strength"]) for r in valid}))
    rows3.append(("", final_label, {r: (_final_cell(final, r) if final else "—") for r in valid}))
    y3 = _section_table(p, g, dr_ids, y, "Requirement-Level Joint Results", "", rows3, 17 * f)
    ab = m["integration_weights"]
    _weights_box(p, g, y, y3, "QFD–SOC Weights (α, β)", "13", "",
                 [("QFD emphasis (α)", ab["alpha"]), ("SOC emphasis (β)", ab["beta"])], "Weights sum to 1")
    # ---------------- outer frame, input and output boxes
    p.box(x0, y3 - 8, x1 - x0, main_top - y3 + 8 - 4, lw=1.2, radius=6)
    mid = (main_top + y3) / 2
    ih = 210 * f
    p.box(g["in_x"], mid - ih / 2, g["in_w"], ih, radius=6)
    p.box(g["in_x"], mid + ih / 2 - 22 * f, g["in_w"], 22 * f, fill=GREY, radius=6)
    p.step(g["in_x"] + 14 * f, mid + ih / 2 - 11 * f, "1", 6 * f)
    p.text(g["in_x"] + g["in_w"] / 2 + 6 * f, mid + ih / 2 - 15 * f, "Input", size=fs * 1.2, bold=True, align="center")
    es = m["evidence_summary"]
    lines = (["User-Research Evidence", "使用者研究證據", ""] +
             [f"{k}: {v}" for k, v in sorted(es["by_evidence_type"].items())] +
             [f"來源 {k}: {v}" for k, v in sorted(es["by_source_type"].items())] +
             [f"參與者 {es['participants']}｜情境 {es['contexts']}", f"引用 Evidence {es['cited_evidence']} 筆"])
    yy = mid + ih / 2 - 36 * f
    for line in lines:
        for wl in p.wrap(line, g["in_w"] - 10, fs * 0.9):
            p.text(g["in_x"] + g["in_w"] / 2, yy, wl, size=fs * 0.9, align="center")
            yy -= lead
    p.arrow_right(g["in_x"] + g["in_w"], x0, mid)
    out_lines = ["Prioritized Design Requirements", "優先設計要求", ""]
    tail = []
    if final:
        out_lines += [f"方法：{METHOD_ZH[final['method']]}"]
        if m.get("r3"):  # engine 0.37.0: the Output shows the multiplicative QFD x SOC score, never the SOC score
            mkey = ("step12_multiplicative_joint_strength" if final["method"] == "multiplicative_step12"
                    else "step13_weighted_additive_score")
            letter = "M" if final["method"] == "multiplicative_step12" else "P"
            out_lines += ["分數：" + ("QFD×SOC 乘法式 M" if letter == "M" else "加權加法式 P")]
            ranked = [f"{final['rank'][rid]}. {rid}  {letter} {fmt(rk[rid][mkey], 3)}"
                      + ("（並列）" if final["tied"].get(rid) else "") for rid in final["ordered"]]
        else:
            ranked = [f"{final['rank'][rid]}. {rid}  SOC {fmt(m['soc']['s'][rid], 2)}"
                      + ("（並列）" if final["tied"].get(rid) else "") for rid in final["ordered"]]
        tail = (["", f"排序政策登錄 {m['decision']['decision_id']}", f"登錄：{m['decision']['approved_by_role']}"]
                if m.get("r3") else
                ["", f"決策 {m['decision']['decision_id']} v{m['decision']['decision_version']}",
                 f"核准：{m['decision']['approved_by_role']}"])
        # keep the Output box inside the page (B-3): list what fits, point to Appendix A for the rest
        room = int((p.H - 2 * PAGE_MARGIN - 40 * f) / lead) - 4 - len(out_lines) - len(tail) - 1
        if len(ranked) > room:
            ranked = ranked[:max(room, 0)] + [f"…其餘 {len(ranked) - max(room, 0)} 項：完整排序見附頁 A"]
        out_lines += ranked + tail
    else:
        out_lines += ["Final ranking：未決定", "三種排序已計算（附頁）", "待設計團隊決策紀錄"]
    oh = max(210 * f, (len(out_lines) + 4) * lead)
    oh = min(oh, p.H - 2 * PAGE_MARGIN)
    out_mid = min(max(mid, PAGE_MARGIN + oh / 2), p.H - PAGE_MARGIN - oh / 2)
    p.box(g["out_x"], out_mid - oh / 2, g["out_w"], oh, radius=6)
    p.box(g["out_x"], out_mid + oh / 2 - 22 * f, g["out_w"], 22 * f, fill=GREY, radius=6)
    p.text(g["out_x"] + g["out_w"] / 2, out_mid + oh / 2 - 15 * f, "Output", size=fs * 1.2, bold=True, align="center")
    yy = out_mid + oh / 2 - 36 * f
    for line in out_lines:
        for wl in p.wrap(line, g["out_w"] - 10, fs * 0.9):
            if yy < out_mid - oh / 2 + lead / 2:
                break  # never draw outside the box (the full list is in Appendix A)
            p.text(g["out_x"] + g["out_w"] / 2, yy, wl, size=fs * 0.9, align="center")
            yy -= lead
    arrow_y = min(max(mid, out_mid - oh / 2 + 12 * f), out_mid + oh / 2 - 30 * f)
    p.arrow_right(x1, g["out_x"], arrow_y)
    _unresolved_box(p, g, m, out_mid - oh / 2)


RED_MARK = (0.75, 0.0, 0.0)


def _unresolved_box(p, g, m, y_top):
    """Engine 0.36.0 (RESEARCH-OUTPUT RULE, researcher direction 2026-12-15): the isolated items and the unresolved
    safety items are shown ON the quality house, not only on a later page. Output only: the box reads the release record
    and changes no number; nothing here is a review, a clearance or a deployment statement."""
    rel = ((m.get("r3") or {}).get("release")) or {}
    so = rel.get("safety_open") or {}
    excl = [x.get("id") for x in rel.get("a_handover_excluded") or []]
    if not (so.get("any") or so.get("invalidated_records") or excl):
        return
    f, fs, lead = g["f"], g["fs"], g["lead"]
    lines = ["未解決與隔離項目（已標記）", ""]
    if so.get("isolated"):
        lines += ["隔離（不進有效計算與排序；原始分析紀錄保留）：" + "、".join(so["isolated"]), ""]
    if excl:
        lines += ["排除的無效輸入（不進有效計算與排序；原始分析紀錄保留）：" + "、".join(str(x) for x in excl), ""]
    if so.get("reviews_pending"):
        lines += ["強制覆核未完成（不是通過）：" + "、".join(so["reviews_pending"]), ""]
    if so.get("reviews_blocked"):
        lines += ["強制覆核結果為阻擋（未解決）：" + "、".join(so["reviews_blocked"]), ""]
    if so.get("invalidated_records"):
        lines += [f"{len(so['invalidated_records'])} 筆先前登錄的強制覆核已由更正紀錄標為無效，不算覆核（見附頁）", ""]
    lines += ["研究用輸出：不代表已通過安全審查或具備部署資格"]
    top = y_top - 14 * f
    bottom = PAGE_MARGIN
    wrapped = []
    for i, line in enumerate(lines):
        for wl in (p.wrap(line, g["out_w"] - 12, fs * 0.85) if line else [""]):
            wrapped.append((i, wl))
    room = int((top - bottom - 30 * f) / (lead * 0.95))
    if len(wrapped) > room:
        wrapped = wrapped[:max(room - 1, 0)] + [(len(lines), "…完整清單見 R3｜發布狀態頁")]
    h = (len(wrapped) + 2) * lead * 0.95 + 22 * f
    h = min(h, top - bottom)
    y0 = top - h
    p.box(g["out_x"], y0, g["out_w"], h, radius=6)
    p.box(g["out_x"], top - 22 * f, g["out_w"], 22 * f, fill=GREY, radius=6)
    p.text(g["out_x"] + g["out_w"] / 2, top - 15 * f, "Unresolved / Isolated", size=fs * 1.1, bold=True, align="center")
    yy = top - 36 * f
    for i, wl in wrapped:
        if yy < y0 + lead / 2:
            break
        head = i < 1
        p.text(g["out_x"] + g["out_w"] / 2, yy, wl, size=fs * (1.0 if head else 0.85), bold=head, align="center",
               color=DARK if head else RED_MARK)
        yy -= lead * 0.95


def _section_table(p, g, dr_ids, y, left_title, right_title, rows, rh):
    f, fs = g["f"], g["fs"]
    tx, dx0, colw = g["tx"], g["dx0"], g["colw"]
    lab_w = dx0 - tx
    n = len(dr_ids)
    hh = 15 * f
    p.box(tx, y - hh, lab_w, hh, fill=LIGHT)
    p.text(tx + lab_w / 2, y - hh / 2 - fs * 0.35, left_title, size=fs, bold=True, align="center")
    p.box(dx0, y - hh, colw * n, hh, fill=LIGHT)
    p.text(dx0 + colw * n / 2, y - hh / 2 - fs * 0.35, right_title, size=fs, bold=True, align="center")
    y -= hh
    iso_dr = g.get("iso_dr") or set()
    for i, rid in enumerate(dr_ids):
        p.box(dx0 + colw * i, y - hh, colw, hh, fill=qv.ISO_GREY if rid in iso_dr else LIGHT)
        p.text(dx0 + colw * (i + 0.5), y - hh / 2 - fs * 0.35, rid, size=fs, bold=True, align="center")
    p.box(tx, y - hh, lab_w, hh, fill=LIGHT)
    p.text(tx + lab_w / 2, y - hh / 2 - fs * 0.35, "Appraisal Item", size=fs, align="center")
    y -= hh
    for stp, lab, vals in rows:
        lines = p.wrap(lab, lab_w - 24 * f, fs)
        h = max(rh, len(lines) * g["lead"] + 4)
        p.box(tx, y - h, lab_w, h, fill=LIGHT if stp else None)
        if stp:
            p.step(tx + 10 * f, y - h / 2, stp, 5.5 * f)
        for k, line in enumerate(lines):
            p.text(tx + 20 * f, y - h / 2 - fs * 0.35 + (len(lines) - 1) * g["lead"] / 2 - k * g["lead"], line, size=fs)
        for i, rid in enumerate(dr_ids):
            v = vals.get(rid, "—")
            p.box(dx0 + colw * i, y - h, colw, h, fill=qv.ISO_GREY if rid in iso_dr else None)
            p.text(dx0 + colw * (i + 0.5), y - h / 2 - fs * 0.35, v, size=fs * (0.9 if len(str(v)) > 8 else 1),
                   align="center")
        y -= h
    return y


def _weights_box(p, g, y_top, y_bottom, title, step, subtitle, items, foot):
    f, fs = g["f"], g["fs"]
    bx, bw = g["x0"] + 6, g["box_w"]
    p.box(bx, y_bottom, bw, y_top - y_bottom, radius=4)
    p.box(bx, y_top - 16 * f, bw, 16 * f, fill=LIGHT, radius=4)
    p.step(bx + 10 * f, y_top - 8 * f, step, 5.5 * f)
    p.text(bx + bw / 2 + 6 * f, y_top - 11 * f, title, size=fs, bold=True, align="center")
    yy = y_top - 30 * f
    if subtitle:
        p.text(bx + 8 * f, yy, subtitle, size=fs)
        yy -= 15 * f
    for lab, val in items:
        p.text(bx + 8 * f, yy, lab, size=fs * 0.9)
        p.box(bx + bw - 36 * f, yy - 4 * f, 30 * f, 13 * f)
        p.text(bx + bw - 21 * f, yy, qv.weight_text(val), size=fs * 0.9, align="center")
        yy -= 16 * f
    p.text(bx + bw / 2, yy - 2 * f, foot, size=fs * 0.85, align="center")


def _final_cell(final: dict, rid: str) -> str:
    """Position under the selected method; a tie shows the shared competition rank (03/01)."""
    if final["tied"].get(rid):
        return f"{final['rank'][rid]}（並列）"
    return str(final["position"][rid])


# ---------------------------------------------------------------- appendix pages
def _appendix(p: Painter):
    m = p.m
    title = "附頁 A｜三種排序比較與" + ("預登錄排序政策" if m.get("r3") else "設計團隊決策")
    p.frame(title)
    rk = {r["requirement_id"]: r for r in m["rankings"]}
    final = m["final"]
    rows = []
    for r in m["requirements"]:
        rid = r["requirement_id"]
        x = rk[rid]
        txt = f"【{r['core_name']}】{r['text']}" if r.get("core_name") else r["text"]  # 0.6.0 v0.10.7
        rows.append([rid, txt, ", ".join(r["mandatory"]) or "—", m["h"][rid], m["q"][rid], m["soc"]["s"][rid],
                     x["step12_multiplicative_joint_strength"], x["step13_weighted_additive_score"],
                     x["qfd_only_rank"], x["multiplicative_rank"], x["weighted_additive_rank"],
                     x["multiplicative_rank"] - x["weighted_additive_rank"],
                     _final_cell(final, rid) if final else "未決定"])
    widths = [40, 300, 70, 45, 50, 50, 60, 60, 55, 55, 55, 55, 70]
    y = p.table(24, p.H - 62, widths,
                ["DR", "設計要求", "必備覆核", "h_j", "Q_j", "SOC_j", "M_j", "P_j", "QFD-only 名次", "M 名次", "P 名次",
                 "名次差 M-P", "最終排序（M）位置" if m.get("r3") else "團隊選定方法位置"], rows, title)
    d = m["decision"]
    y -= 16
    if d:
        info = [["決策編號／版本", f"{d['decision_id']} / v{d['decision_version']}"],
                ["採用方法", (f"主要排序：{METHOD_ZH[d['method']]}；敏感度分析：加權加法式 P（Step 13）（手冊 v0.10.7）"
                             if m.get("v0107") else
                             (f"主要排序：{METHOD_ZH[d['method']]}；補充敏感度分析：加權加法式 P（Step 13）；比較：QFD-only"
                              if (m.get("ranking_policy") or {}).get("enforced") else METHOD_ZH[d["method"]]))],
                ["排序政策", (m.get("ranking_policy") or {}).get("label_zh") or ""],
                *([["資料來源", m["evidence_provenance"]]] if m.get("evidence_provenance") else []),
                ["核准角色／人員", f"{d['approved_by_role']} / {d['approved_by']}"],
                ["設計目標", d["design_goal"]], ["理由", d["reason"]],
                ["SOC 權重", ", ".join(f"{k}={v}" for k, v in d["soc_weights"].items())],
                ["α / β", f"{d['integration_weights']['alpha']} / {d['integration_weights']['beta']}"],
                ["方法版本", d["method_version"]], ["決策時間", d["decided_at"]],
                ["預先登錄", "是" if d["preregistered"] else "否"],
                ["性質", ("合成工程測試登錄（非研究核准）" if d.get("synthetic_test_only") else "研究者預登錄排序政策")
                 if m.get("r3") else
                 ("合成工程測試決策（非研究核准）" if d.get("synthetic_test_only") else "設計團隊決策紀錄")]]
        rec = m.get("method_decision_record") or {}
        prov = rec.get("provenance") or {}
        how = {"human_via_ui": "本機介面由人輸入", "human_via_terminal": "人於終端機輸入",
               "claude_code_on_user_instruction": "Claude Code 依人的明確指示轉錄",
               "synthetic_script": "合成測試腳本", "automated_test": "自動化測試"}.get(prov.get("recorded_by"),
                                                                                "未記錄（引擎 < 0.3.0）")
        if prov.get("instruction_sha256"):
            how += f"｜指示 SHA-256 {prov['instruction_sha256'][:16]}…"
        info.append(["紀錄方式", how])
    else:
        info = [["狀態", "尚無設計團隊決策。三種排序皆已計算並保留；本檔為草稿，不可視為最終決策。"]]
    for k, wa in (("SOC 權重核准", m["weight_approvals"]["soc"]), ("α/β 核准", m["weight_approvals"]["integration"])):
        if wa:
            info.append([k, f"{wa['decision_id']}｜{wa['approved_by_role']}｜{wa['approved_at']}｜{wa['provenance']}"
                    + ("｜開發測試參數（非正式案例權重）" if wa.get("parameter_status") == "development_test" else "")])
    y = p.table(24, y, [140, 700], ["預登錄排序政策紀錄" if m.get("r3") else "設計團隊決策紀錄", "內容"], info, title)
    y -= 16
    gate_rows = [[g["gate"], g["attempt"], g["decision"], ", ".join(g["open"]) or "—", ", ".join(g["waived"]) or "—"]
                 for g in m["gate_history"]]
    if gate_rows:
        p.table(24, y, [50, 40, 120, 330, 330], ["Gate", "次數", "結果", "未解決議題", "人工豁免議題"], gate_rows, title)

    title = "附頁 B｜需求分類、證據追溯與屋頂相關"
    p.frame(title)
    rows = [[u["need_id"], u["text"], LEVEL_ZH[u["experience_level"]], CATEGORY_ZH[u["design_category"]],
             ", ".join(u["secondary_levels"] + u["secondary_categories"]) or "—", qv.fmt1(u["k"]),
             f"{u['k_provenance']}：{u['k_source']}"
             + (f"（{u['k_score_source']}）" if u.get("k_score_source") in ("ai_estimate", "human_reviewed") else ""),
             ", ".join(u["evidence_ids"])] for u in m["needs"]]
    y = p.table(24, p.H - 62, [45, 330, 50, 50, 70, 30, 220, 120],
                ["UR", "需求描述", "經驗層次", "設計面向", "次分類", "k", "k 來源", "Evidence ID"], rows, title)
    y -= 16
    ev_rows = [[e["evidence_id"], e["evidence_type"], e["source_type"], e["source_locator"], e["consent_status"],
                ", ".join(e["cited_by"])] for e in m["evidence"]]
    y = p.table(24, y, [70, 110, 80, 330, 140, 160], ["Evidence ID", "證據類型", "來源類型", "來源定位", "同意狀態", "被引用於"],
                ev_rows, title)
    y -= 16
    # 0.5.2 (round-1 review, readability): list the assessed pairs; the unassessed ones are counted, never
    # shown as "none" and never assumed. The full pair list stays in SMPF_Results.xlsx (屋頂Roof).
    dr = m["dr_ids"]
    pos = {d: i for i, d in enumerate(dr)}
    rs = roof_summary(m)
    roof_rows = [[r["requirement_a"], r["requirement_b"], r["correlation"], ROOF_SYMBOL.get(r["correlation"], ""),
                  r.get("status") or "", r.get("rationale") or ""]
                 for r in sorted((r for r in m["roof"] if r.get("correlation") is not None),
                                 key=lambda r: (pos.get(r["requirement_a"], 0), pos.get(r["requirement_b"], 0)))]
    # every unassessed pair is still named explicitly, grouped by its first DR (one row per DR)
    done = {tuple(sorted((r["requirement_a"], r["requirement_b"]))) for r in m["roof"] if r.get("correlation") is not None}
    for i, a in enumerate(dr):
        rest = [b for b in dr[i + 1:] if tuple(sorted((a, b))) not in done]
        if rest:
            roof_rows.append([a, ", ".join(rest), "未評估", "", "", "未評估≠無相關，不計入 h_j"])
    roof_rows.append(["合計", "", "", "", "", f"共 {rs['pairs']} 對 DR：已評估 {rs['assessed']} 對、未評估 {rs['unassessed']} 對"
                      f"（已評估中 {rs['needs_review']} 對 needs_review）。"])
    p.table(24, y, [60, 250, 110, 40, 80, 400], ["DR a", "DR b", "相關", "符號", "狀態", "理由"], roof_rows, title)
    _review_pages(p)
    if m.get("v0107"):
        _v0107_pages(p)


def write_pdf(model: dict, path) -> dict:
    font, bold = register_fonts()
    dr_ids = qv.display_dr_ids(model)  # valid DRs plus the isolated / excluded ones (grey columns), in ID order
    for size in (landscape(A3), landscape(A2), landscape(A1)):
        probe = Painter(os.devnull, size, model, font, bold)
        if any(_layout(probe, f, len(dr_ids)) for f in SCALES):
            chunks = [dr_ids]
            break
    else:
        size = landscape(A1)
        probe = Painter(os.devnull, size, model, font, bold)
        fits = [k for k in range(1, len(dr_ids) + 1) if any(_layout(probe, f, k) for f in SCALES)]
        if not fits:
            # 0.10.0 (handbook v0.10.8, no UR limit): so many URs that no A1 page holds the rows -> a taller page of
            # the same width; every UR and every DR stays on the quality house, nothing is cut
            w, h = size
            for k in range(2, 41):
                size = (w, h * (1 + 0.25 * (k - 1)))
                probe = Painter(os.devnull, size, model, font, bold)
                fits = [n for n in range(1, len(dr_ids) + 1) if any(_layout(probe, f, n) for f in SCALES)]
                if fits:
                    break
            if not fits:
                raise ValueError(f"{len(model['needs'])} URs do not fit any page height; the export stops rather than "
                                 "dropping URs")
        per = max(fits)
        chunks = [dr_ids[i:i + per] for i in range(0, len(dr_ids), per)]
    p = Painter(path, size, model, font, bold)
    for i, ch in enumerate(chunks):
        part = "" if len(chunks) == 1 else f"（設計要求 {i + 1}/{len(chunks)}）"
        _main_page(p, ch, part)
    if model.get("layout") == "decision":  # engine 0.8.0 (CSI-0.1 P2-6): design-team decision workflow
        from .decision_pages import decision_pages
        decision_pages(p)
    else:
        _appendix(p)
    gov = model.get("governance") or {}
    if model.get("v0108") is not None or gov.get("simulated") or gov.get("stale"):  # 0.10.0 handbook v0.10.8
        from .pdf_v0108 import v0108_pages
        v0108_pages(p)
    if model.get("v0109"):  # engine 0.11.0 (v0.10.9-dev)
        from .pdf_v0109 import v0109_pages
        v0109_pages(p)
    if model.get("v01010"):  # engine 0.12.0 (v0.10.10-dev)
        from .pdf_v01010 import v01010_pages
        v01010_pages(p)
    if model.get("r3"):  # engine 0.19.0 (R3 B7)
        from .pdf_r3 import r3_pages
        r3_pages(p, model["r3"])
    p.c.save()
    names = {landscape(A3): "A3", landscape(A2): "A2", landscape(A1): "A1"}
    return {"page_size": names.get(size, f"custom {size[0]:.0f}x{size[1]:.0f}pt") + " landscape", "main_pages": len(chunks), "pages": p.page, "font": font,
            "axis_labels": p.axis_labels}


# ---------------------------------------------------------------- 0.5.2 round-1 review: readability / traceability
def _review_pages(p: Painter):
    m = p.m
    fin = m.get("final")
    title = "附頁 C｜排序摘要與 QFD-only／乘法 M／加權加法 P 比較"
    p.frame(title)
    head = ((("依研究者預登錄排序政策排列：" if m.get("r3") else "依設計團隊選定方法排列：") + METHOD_ZH[fin["method"]]) if fin else
            "尚無設計團隊決策：依 QFD-only 名次列出，不代表最終方法") + \
        "。Q_j 為案例內 Min–Max；M_j＝Q_j×S_j；P_j＝αQ_j＋βS_j；名次差＝QFD-only 名次 − 該方法名次（正數＝前移）。只排列已保存的系統值。"
    y = p.table(24, p.H - 62, [p.W - 48], ["說明"], [[head]], title)
    rows = []
    for x in ranking_rows(m):
        pos = "—" if x["position"] is None else (f"{x['position']}（並列）" if x["tied"] else str(x["position"]))
        rows.append([pos, x["requirement_id"], x["title"], x["q"], x["s"], x["m"], x["p"], x["qfd_only_rank"],
                     x["soc_rank"], x["multiplicative_rank"], x["weighted_additive_rank"],
                     f"{x['delta_qfd_to_m']:+d}", f"{x['delta_qfd_to_p']:+d}", x["note"]])
    widths = [50, 40, 150, 45, 45, 45, 45, 55, 50, 45, 45, 55, 55]
    widths.append(max(160, p.W - 48 - sum(widths)))
    y = p.table(24, y - 10, widths,
                ["位置", "DR", "設計要求（簡稱）", "Q_j", "S_j", "M_j", "P_j", "QFD-only 名次", "S_j 名次", "M 名次",
                 "P 名次", "名次差 QFD→M", "名次差 QFD→P", "說明（事實描述）"], rows, title)
    ov = top_k_overlap(m, 5)
    y = p.table(24, y - 12, [190, 200, 200, 200, 70, 70, 70],
                ["前 5 名重疊（名次 ≤ 5，並列一併列入）", "QFD-only", "乘法 M", "加權加法 P", "QFD∩M", "QFD∩P", "M∩P"],
                [["DR 集合與交集數", ", ".join(ov["qfd_only"]), ", ".join(ov["m"]), ", ".join(ov["p"]),
                  ov["qfd_only_and_m"], ov["qfd_only_and_p"], ov["m_and_p"]]], title)

    title = "附頁 D｜證據追溯與審查狀態（原始證據 → UR → DR → SOC → 排序）"
    p.frame(title)
    note = ("【原始證據】＝受訪者資料的 Evidence ID；【代理詮釋】＝代理產生的 UR／DR 敘述與 SOC／k 理由。"
            "審查狀態來自確定性追溯檢核：「可回溯」只表示 ID 鏈完整，不表示語意已驗證；「需人工審查」列出待審事項。"
            "受訪者數只作描述，不設門檻。")
    y = p.table(24, p.H - 62, [p.W - 48], ["說明"], [[note]], title)
    rows = []
    for x in dr_trace_rows(m):
        sr = x["soc_ratings"] or {}
        rows.append([x["requirement_id"], (x["text"] or "")[:60] + ("…" if len(x["text"] or "") > 60 else ""),
                     "、".join(l.split("（")[0] for l in x["links"]), len(x["evidence_ids"]), len(x["participants"]),
                     ", ".join(x["mandatory"]) or "—",
                     "/".join(str(sr.get(d, "—")) for d in ("comprehensibility", "manageability", "meaningfulness")),
                     f"{x['qfd_only_rank']}/{x['multiplicative_rank']}/{x['weighted_additive_rank']}",
                     REVIEW_STATE_ZH[x["review_state"]],
                     findings_text(x["findings"])])
    widths = [40, 230, 170, 40, 45, 70, 60, 70, 65]
    widths.append(max(160, p.W - 48 - sum(widths)))
    y = p.table(24, y - 10, widths, ["DR", "DR 文字【代理詮釋】（節錄）", "對應 UR", "證據數", "受訪者數", "必備覆核",
                                     "SOC C/M/Me", "QFD/M/P 名次", "審查狀態", "待審事項"], rows, title)
    rows = []
    for x in ur_trace_rows(m):
        rows.append([x["need_id"], x["text"], f"{LEVEL_ZH[x['level']]}／{CATEGORY_ZH[x['category']]}",
                     len(x["evidence_ids"]), len(x["participants"]),
                     f"{x['k']}（{x['k_score_source'] or '—'}；{x['k_review_status'] or '—'}）",
                     ", ".join(x["responding_drs"][:6]) + ("…" if len(x["responding_drs"]) > 6 else "") or "（無）",
                     REVIEW_STATE_ZH[x["review_state"]],
                     findings_text(x["findings"])])
    widths = [40, 260, 80, 40, 45, 150, 220, 65]
    widths.append(max(160, p.W - 48 - sum(widths)))
    y = p.table(24, y - 12, widths, ["UR", "UR 敘述【代理詮釋】", "層次／面向", "證據數", "受訪者數", "k（來源；審核）",
                                     "回應的 DR（r_ij）", "審查狀態", "待審事項"], rows, title)
    ex = m["trace"]["exclusions"]
    if ex:
        p.table(24, y - 12, [80, 50, 160, 90, 520, 300], ["排除項目", "Gate", "決定時間", "角色", "理由（人工紀錄原文）",
                                                       "對計算的影響"],
                [[", ".join(e["subjects"]), e.get("gate") or "—", e.get("decided_at") or "—",
                  e.get("reviewer_role") or "—", e.get("rationale") or "—",
                  e.get("impact") or "不在 h_j Min–Max 參考集合、SOC 與三種排序中；未評估不等於 0"] for e in ex], title)

    sv = m.get("sensitivity")
    if sv:
        title = "附頁 E｜α 敏感度（補充比較，非正式結果）"
        p.frame(title)
        head = (STATEMENT_SENS + f" 已核准 α/β＝{sv['approved_integration_weights']['alpha']}/"
                f"{sv['approved_integration_weights']['beta']}；" + ("最終方法（預登錄排序政策）：" if m.get("r3") else "設計團隊方法：")
                + f"{METHOD_ZH.get(sv['final_method'], '未決定')}。"
                + ("乘法式 M 不含 α/β，本頁不影響最終排序。" if sv["final_method"] == "multiplicative_step12" else ""))
        y = p.table(24, p.H - 62, [p.W - 48], ["說明"], [[head]], title)
        alphas = [x["alpha"] for x in sv["per_alpha"]]
        ref = sv["reference_ranks"]
        rows = [[rid, ref["qfd_only"][rid], ref["multiplicative_step12"][rid]] + [x["ranks"][rid] for x in sv["per_alpha"]]
                for rid in m["dr_ids"]]
        w = min(70, (p.W - 48 - 50 - 140) / max(1, len(alphas)))
        y = p.table(24, y - 10, [50, 70, 70] + [w] * len(alphas),
                    ["DR", "QFD-only 名次", "M 名次"] + [f"P 名次 α={a:g}" for a in alphas], rows, title)
        runs = "；".join(f"α {r['alpha_from']:g}–{r['alpha_to']:g}" + ("（同已核准 α）" if r["same_order_as_approved"] else "")
                        for r in sv["stable_order_runs"])
        p.table(24, y - 12, [p.W - 48], ["排序不變的 α 區段（只在列出的 α 值上計算）"], [[runs]], title)


def _v0107_pages(p: Painter):
    """0.6.0 handbook v0.10.7: DR name reference page (axis labels in full) and the G1/G2 records."""
    m, x = p.m, p.m["v0107"]
    title = "附頁 E｜DR 名稱對照與 v0.10.7 檢核紀錄"
    p.frame(title)
    cov = {c.get("need_id"): c for c in x["coverage"]}
    rows = []
    for r in m["requirements"]:
        d = r.get("details") or {}
        rows.append([r["requirement_id"], r.get("core_name") or "（未命名）", r["text"],
                     ", ".join(d.get("primary_need_ids") or []) or "—", ", ".join(d.get("secondary_need_ids") or []) or "—",
                     d.get("verification") or "—"])
    y = p.table(24, p.H - 62, [45, 150, 470, 70, 90, 300], ["DR ID", "核心解方名稱", "詳細說明", "主要 UR", "次要 UR", "驗收方式"],
                rows, title)
    y -= 16
    zh = {"full": "完整", "partial": "部分", "unaddressed": "未回應", "uncertain": "不確定"}
    cov_rows = [[u["need_id"], zh.get((cov.get(u["need_id"]) or {}).get("status"), "—"),
                 ", ".join((cov.get(u["need_id"]) or {}).get("supporting_requirement_ids") or []) or "—",
                 (cov.get(u["need_id"]) or {}).get("gap") or "—"] for u in m["needs"]]
    y = p.table(24, y, [45, 60, 200, 820], ["UR", "覆蓋狀態", "支持 DR", "缺口"], cov_rows, title)
    y -= 16
    scr = x["roof_screening"]
    flagged = [s for s in scr if s.get("screen") != "no_flag"]
    disp = {c.get("disposition") for c in x["candidate_needs"]}
    summary = [["UR／DR 數量", f"UR {len(m['needs'])}（" + (f"上限 {x['ur_limit']}" if x['ur_limit'] else "v0.10.8 無上限")
                + f"）｜DR {len(m['dr_ids'])}（" + (f"上限 {x['dr_limit']}" if x['dr_limit'] else "v0.10.8 無上限") + "）"],
               ["候選 UR", f"{len(x['candidate_needs'])} 筆；處置：" + "、".join(sorted(d for d in disp if d)) if x["candidate_needs"] else "—"],
               ["屋頂初篩", f"{len(scr)} 組配對逐組初篩；旗標 {len(flagged)} 組進入深入檢核（無旗標≠證明無關）"],
               ["負向影響", f"{len(x['negative_impacts'])} 筆（另列風險紀錄，不進入 QFD 主矩陣）"],
               ["錨點狀態", "k 錨點、r 錨點與屋頂初篩規則為 v0.10.7 候選，須試行校準；非已驗證量尺"]]
    p.table(24, y, [140, 985], ["項目", "內容"], summary, title)
