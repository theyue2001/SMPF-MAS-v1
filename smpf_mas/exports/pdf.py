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

from .model import CATEGORY_ZH, LEVEL_ZH, METHOD_ZH, ROOF_SYMBOL, human_reviewed_dims

FONT_CANDIDATES = [
    ("C:/Windows/Fonts/msjh.ttc", "C:/Windows/Fonts/msjhbd.ttc"),
    ("C:/Windows/Fonts/mingliu.ttc", None),
    ("/System/Library/Fonts/PingFang.ttc", None),
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"),
]
GREY, DARK, LIGHT = (0.85, 0.85, 0.85), (0.15, 0.15, 0.15), (0.95, 0.95, 0.95)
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
        self.c.setSubject(model["status"])
        self.m, self.font, self.bold = model, font, bold
        self.page = 0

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
        self.text(W - 30, H - 39, self.m["status"], size=11, bold=True, align="right",
                  color=(0.75, 0.1, 0.1) if self.m["status"] == "DRAFT" else (0.1, 0.45, 0.1))
        foot = (f"case_id {ids['case_id']} ｜ run_id {ids['run_id']} ｜ 條件 {ids['condition']} ｜ "
                f"{ids['method_version']} ｜ 決策 {ids['decision_id'] or '未決定'} v{ids['decision_version'] or '-'} ｜ "
                f"計算模組 sha256 {ids['scoring_sha256'][:12]}… ｜ 第 {self.page} 頁")
        self.text(18, 10, foot, size=6.5, color=(0.35, 0.35, 0.35))
        if self.m.get("dev_test"):  # 0.5.1: development-test result, simulated data (never formal research evidence)
            self.text(30, H - 39, "開發測試結果｜模擬資料，非正式研究證據", size=9, bold=True, color=(0.75, 0.1, 0.1))
            self.c.saveState()
            self.c.setFillColorRGB(0.8, 0.1, 0.1, alpha=0.07)
            self.c.translate(W / 2, H / 2 - 120)
            self.c.rotate(25)
            self.c.setFont(self.bold, 60)
            self.c.drawCentredString(0, 0, "開發測試結果")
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

        y = draw_header(y)
        for row in rows:
            wrapped = [self.wrap(fmt(v), w - 4, size) for v, w in zip(row, widths)]
            rh = max(len(wl) for wl in wrapped) * lead + 4
            if y - rh < bottom:
                self.frame(title + "（續）")
                y = draw_header(self.H - 62)
            cx = x
            for wl, w in zip(wrapped, widths):
                self.box(cx, y - rh, w, rh)
                for k, line in enumerate(wl):
                    self.text(cx + 2, y - 2 - lead * (k + 1) + 2, line, size=size)
                cx += w
            y -= rh
        return y


# ---------------------------------------------------------------- main page
def soc_rows(m) -> int:
    """Rows of the SOC section: 3 ratings + 3 normalized + SOC_j, plus the P1 rating-source row."""
    return 7 + (1 if (m or {}).get("soc", {}).get("rating_provenance") is not None else 0)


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
    row_hs = [max(15 * f, len(p.wrap(f"{u['need_id']} {u['text']}", g["what_w"] - 4, g["fs"])) * g["lead"] + 5)
              for u in m["needs"]]
    g["row_hs"] = row_hs
    g["roof_h"] = max(min(130 * f, max(40 * f, g["colw"] * n * 0.32)), ROOF_LEGEND_LINES * g["lead"])
    need = (62 + g["roof_h"] + 18 + 34 * f + sum(row_hs) + 3 * 16 * f + 22   # section 1
            + 20 * f + 30 * f + soc_rows(m) * 15 * f + 22                     # section 2
            + 20 * f + 30 * f + 3 * 17 * f + 30)                              # section 3 + footer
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
    top = p.H - 70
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
    hh1, hh2 = 18 * f, 16 * f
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
    for i, rid in enumerate(dr_ids):
        p.box(dx0 + colw * i, y - hh1 - hh2, colw, hh2, fill=LIGHT)
        p.text(cx[i], y - hh1 - hh2 / 2 - fs * 0.35, rid, size=fs, bold=True, align="center")
    y -= hh1 + hh2
    s1_top = y
    for idx, (u, rh) in enumerate(zip(m["needs"], g["row_hs"]), 1):
        p.box(tx, y - rh, g["no_w"], rh)
        p.text(tx + g["no_w"] / 2, y - rh / 2 - fs * 0.35, idx, size=fs, align="center")
        p.box(tx + g["no_w"], y - rh, g["what_w"], rh)
        for k, line in enumerate(p.wrap(f"{u['need_id']} {u['text']}", g["what_w"] - 4, fs)):
            p.text(tx + g["no_w"] + 2, y - 3 - lead * (k + 1) + 2 * f, line, size=fs)
        p.box(tx + g["no_w"] + g["what_w"], y - rh, g["k_w"], rh)
        p.text(tx + g["no_w"] + g["what_w"] + g["k_w"] / 2, y - rh / 2 - fs * 0.35, fmt(u["k"]), size=fs,
               align="center")
        for i, rid in enumerate(dr_ids):
            p.box(dx0 + colw * i, y - rh, colw, rh)
            val = m["relations"].get(f"{u['need_id']}|{rid}")
            p.text(cx[i], y - rh / 2 - fs * 0.35, "" if val is None else val, size=fs, align="center")
        y -= rh
    p.step(dx0 + width - 34 * f, s1_top + hh2 + hh1 / 2, "7", 5.5 * f)
    p.text(dx0 + width - 26 * f, s1_top + hh2 + hh1 / 2 - fs * 0.35, "r_ij", size=fs * 0.9)
    rows1 = [("8", "QFD Requirement Importance (h_j)", {r: fmt(m["h"][r]) for r in dr_ids}),
             ("9", "Normalized QFD Importance (h_j,norm)", {r: fmt(m["q"][r]) for r in dr_ids}),
             ("", "QFD-Only Ranking (comparison) 比較用", {r: fmt(m["qfd_only_rank"][r]) for r in dr_ids})]
    rh = 16 * f
    lab_w = g["no_w"] + g["what_w"] + g["k_w"]
    for stp, lab, vals in rows1:
        p.box(tx, y - rh, lab_w, rh, fill=LIGHT)
        if stp:
            p.step(tx + 10 * f, y - rh / 2, stp, 5.5 * f)
        p.text(tx + 20 * f, y - rh / 2 - fs * 0.35, lab, size=fs)
        for i, rid in enumerate(dr_ids):
            p.box(dx0 + colw * i, y - rh, colw, rh)
            p.text(cx[i], y - rh / 2 - fs * 0.35, vals[rid], size=fs, align="center")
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
    blocks = [("2", "Classify user experience\nVisceral / Behavioral / Reflective\n" + lv),
              ("3", "Classify design aspect\nForm / Function / Use / Emotion\n" + ct),
              ("4", "Review overlap and duplicate needs\n"
                    f"UR {len(m['needs'])}；合併 {len(dd.get('merges', []))}／拆分 {len(dd.get('splits', []))}"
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
    rows2 = [("10", "Comprehensibility (1–7 rating)", {r: m["soc"]["ratings"][r]["comprehensibility"] for r in dr_ids}),
             ("", "Manageability (1–7 rating)", {r: m["soc"]["ratings"][r]["manageability"] for r in dr_ids}),
             ("", "Meaningfulness (1–7 rating)", {r: m["soc"]["ratings"][r]["meaningfulness"] for r in dr_ids}),
             ("", "Comprehensibility (normalized)", {r: fmt(m["soc"]["normalized"]["comprehensibility"][r]) for r in dr_ids}),
             ("", "Manageability (normalized)", {r: fmt(m["soc"]["normalized"]["manageability"][r]) for r in dr_ids}),
             ("", "Meaningfulness (normalized)", {r: fmt(m["soc"]["normalized"]["meaningfulness"][r]) for r in dr_ids}),
             ("11", "Weighted SOC Support Value (SOC_j)", {r: fmt(m["soc"]["s"][r]) for r in dr_ids})]
    prov = m["soc"].get("rating_provenance")
    if prov is not None:  # 0.4.4 P1: which ratings a person gave (H) — the rest are agent candidates
        rows2.insert(3, ("", "Rating source（H＝人工審查 P1；—＝代理候選）",
                         {r: ("H: " + "/".join(human_reviewed_dims(prov, r))) if human_reviewed_dims(prov, r) else "—"
                          for r in dr_ids}))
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
    final_label = (f"Final Design Requirement Ranking (by {METHOD_ZH[final['method']]})" if final
                   else "Final Ranking：未決定（待設計團隊選擇方法）")
    rows3 = [("12", "Multiplicative Joint Appraisal (M_j)［名次］",
              {r: f"{fmt(rk[r]['step12_multiplicative_joint_strength'])} [{rk[r]['multiplicative_rank']}]" for r in dr_ids}),
             ("13", "Weighted-Addition Score (P_j)［名次］",
              {r: f"{fmt(rk[r]['step13_weighted_additive_score'])} [{rk[r]['weighted_additive_rank']}]" for r in dr_ids}),
             ("", final_label, {r: (_final_cell(final, r) if final else "—") for r in dr_ids})]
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
        ranked = [f"{final['rank'][rid]}. {rid}  SOC {fmt(m['soc']['s'][rid], 2)}"
                  + ("（並列）" if final["tied"].get(rid) else "") for rid in final["ordered"]]
        tail = ["", f"決策 {m['decision']['decision_id']} v{m['decision']['decision_version']}",
                f"核准：{m['decision']['approved_by_role']}"]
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
    for i, rid in enumerate(dr_ids):
        p.box(dx0 + colw * i, y - hh, colw, hh, fill=LIGHT)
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
            p.box(dx0 + colw * i, y - h, colw, h)
            p.text(dx0 + colw * (i + 0.5), y - h / 2 - fs * 0.35, vals[rid], size=fs * (0.9 if len(str(vals[rid])) > 8 else 1),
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
        p.text(bx + bw - 21 * f, yy, fmt(val, 2), size=fs * 0.9, align="center")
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
    title = "附頁 A｜三種排序比較與設計團隊決策"
    p.frame(title)
    rk = {r["requirement_id"]: r for r in m["rankings"]}
    final = m["final"]
    rows = []
    for r in m["requirements"]:
        rid = r["requirement_id"]
        x = rk[rid]
        rows.append([rid, r["text"], ", ".join(r["mandatory"]) or "—", m["h"][rid], m["q"][rid], m["soc"]["s"][rid],
                     x["step12_multiplicative_joint_strength"], x["step13_weighted_additive_score"],
                     x["qfd_only_rank"], x["multiplicative_rank"], x["weighted_additive_rank"],
                     x["multiplicative_rank"] - x["weighted_additive_rank"],
                     _final_cell(final, rid) if final else "未決定"])
    widths = [40, 300, 70, 45, 50, 50, 60, 60, 55, 55, 55, 55, 70]
    y = p.table(24, p.H - 62, widths,
                ["DR", "設計要求", "必備覆核", "h_j", "Q_j", "SOC_j", "M_j", "P_j", "QFD-only 名次", "M 名次", "P 名次",
                 "名次差 M-P", "團隊選定方法位置"], rows, title)
    d = m["decision"]
    y -= 16
    if d:
        info = [["決策編號／版本", f"{d['decision_id']} / v{d['decision_version']}"],
                ["採用方法", METHOD_ZH[d["method"]]], ["核准角色／人員", f"{d['approved_by_role']} / {d['approved_by']}"],
                ["設計目標", d["design_goal"]], ["理由", d["reason"]],
                ["SOC 權重", ", ".join(f"{k}={v}" for k, v in d["soc_weights"].items())],
                ["α / β", f"{d['integration_weights']['alpha']} / {d['integration_weights']['beta']}"],
                ["方法版本", d["method_version"]], ["決策時間", d["decided_at"]],
                ["預先登錄", "是" if d["preregistered"] else "否"],
                ["性質", "合成工程測試決策（非研究核准）" if d.get("synthetic_test_only") else "設計團隊決策紀錄"]]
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
    y = p.table(24, y, [140, 700], ["設計團隊決策紀錄", "內容"], info, title)
    y -= 16
    gate_rows = [[g["gate"], g["attempt"], g["decision"], ", ".join(g["open"]) or "—", ", ".join(g["waived"]) or "—"]
                 for g in m["gate_history"]]
    if gate_rows:
        p.table(24, y, [50, 40, 120, 330, 330], ["Gate", "次數", "結果", "未解決議題", "人工豁免議題"], gate_rows, title)

    title = "附頁 B｜需求分類、證據追溯與屋頂相關"
    p.frame(title)
    rows = [[u["need_id"], u["text"], LEVEL_ZH[u["experience_level"]], CATEGORY_ZH[u["design_category"]],
             ", ".join(u["secondary_levels"] + u["secondary_categories"]) or "—", u["k"],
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
    roof = {tuple(sorted((r["requirement_a"], r["requirement_b"]))): r for r in m["roof"]}
    dr = m["dr_ids"]
    roof_rows = []
    for i in range(len(dr)):
        for j in range(i + 1, len(dr)):
            rec = roof.get(tuple(sorted((dr[i], dr[j]))))
            roof_rows.append([dr[i], dr[j], (rec or {}).get("correlation") or "未評估",
                              ROOF_SYMBOL.get((rec or {}).get("correlation"), ""), (rec or {}).get("rationale") or ""])
    p.table(24, y, [60, 60, 120, 40, 500], ["DR a", "DR b", "相關", "符號", "理由"], roof_rows, title)


def write_pdf(model: dict, path) -> dict:
    font, bold = register_fonts()
    dr_ids = model["dr_ids"]
    for size in (landscape(A3), landscape(A2), landscape(A1)):
        probe = Painter(os.devnull, size, model, font, bold)
        if any(_layout(probe, f, len(dr_ids)) for f in SCALES):
            chunks = [dr_ids]
            break
    else:
        size = landscape(A1)
        probe = Painter(os.devnull, size, model, font, bold)
        per = max(k for k in range(1, len(dr_ids) + 1) if any(_layout(probe, f, k) for f in SCALES))
        chunks = [dr_ids[i:i + per] for i in range(0, len(dr_ids), per)]
    p = Painter(path, size, model, font, bold)
    for i, ch in enumerate(chunks):
        part = "" if len(chunks) == 1 else f"（設計要求 {i + 1}/{len(chunks)}）"
        _main_page(p, ch, part)
    _appendix(p)
    p.c.save()
    names = {landscape(A3): "A3", landscape(A2): "A2", landscape(A1): "A1"}
    return {"page_size": names[size] + " landscape", "main_pages": len(chunks), "pages": p.page, "font": font}
