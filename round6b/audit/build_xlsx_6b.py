"""Round 6B tables workbook: k/r assessment, sensitivity, G2 blockers, coverage reconciliation, decision checklist. Plain data, no formulas."""
import sys
from b6_common import *
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill, Border, Side
from openpyxl.utils import get_column_letter
HDR = PatternFill("solid", fgColor="1F3864"); FILL = PatternFill("solid", fgColor="FFF2CC"); thin = Side(style="thin", color="BBBBBB"); BR = Border(left=thin, right=thin, top=thin, bottom=thin)
def sheet(wb, name, headers, rows, widths, fill_cols=()):
    ws = wb.create_sheet(name); ws.append(headers)
    for c in ws[1]: c.font = Font(bold=True, color="FFFFFF"); c.fill = HDR; c.alignment = Alignment(wrap_text=True, vertical="center"); c.border = BR
    for r in rows: ws.append(["" if x is None else x for x in r])
    for row in ws.iter_rows(min_row=2):
        for c in row: c.alignment = Alignment(wrap_text=True, vertical="top"); c.border = BR
    for i, w in enumerate(widths, 1): ws.column_dimensions[get_column_letter(i)].width = w
    for ci in fill_cols:
        for r in range(2, ws.max_row + 1): ws.cell(r, ci).fill = FILL
    ws.freeze_panes = "B2"; ws.auto_filter.ref = ws.dimensions
    return ws
def build(out, extra=None):
    kr = J(AUD / "kr_rows.json"); wb = Workbook(); ws = wb.active; ws.title = "說明"
    for r in [["SMPF–MAS 第六輪B 表格（DEVELOPMENT／SIMULATED；僅提案，未套用任何數值）"],
              ["k 與 r", "獨立重評（k 為盲評）；所有值都是提案；黃色欄為研究者填寫欄（空白＝pending）"],
              ["情境", "排名情境是假設情境，不是核准結果；k 為 null 的 UR 以『自 h 移除』處理只是診斷"],
              ["沒有公式", "純資料表；本機沒有 LibreOffice，未做公式重算"]]: ws.append(r)
    ws["A1"].font = Font(bold=True, size=13); ws.column_dimensions["A"].width = 18; ws.column_dimensions["B"].width = 110
    sheet(wb, "k評估", kr["kh"] + ["研究者決定（填寫）", "決定者", "決議編號"], [r + ["", "", ""] for r in kr["k"]], [8, 30, 70, 22, 18, 14, 8, 40, 50, 14, 12, 36, 36, 36, 10, 16, 12, 12], fill_cols=(16, 17, 18))
    sheet(wb, "r評估", kr["rh"] + ["研究者決定（填寫）", "決定者", "決議編號"], [r + ["", "", ""] for r in kr["r"]], [14, 30, 30, 8, 40, 60, 8, 10, 8, 10, 50, 50, 12, 40, 16, 12, 12], fill_cols=(15, 16, 17))
    ids = sorted(SC["baseline_rank"], key=lambda r: SC["baseline_rank"][r])
    sheet(wb, "敏感度情境", ["情境", "第 1 名", "前 5 名", "τ-b", "前3重疊", "前5重疊", "名次反轉對數", "最大移動"] + ids,
          [[n, "、".join(x["top1"]), "、".join(x["top5"]), x["tau_b"], x["top3_overlap"], x["top5_overlap"], x["rank_reversals"], x["max_shift"]] + [x["rank"][r] for r in ids] for n, x in SC["scenarios"].items()],
          [70, 14, 40, 8, 8, 8, 10, 8] + [6] * len(ids))
    sheet(wb, "相鄰等級掃描", ["格與方向", "第 1 名", "τ-b", "前3重疊", "前5重疊", "名次反轉對數"], [[n, "、".join(x["top1"]), x["tau_b"], x["top3_overlap"], x["top5_overlap"], x["rank_reversals"]] for n, x in SC["neighbors"].items()], [50, 14, 8, 8, 8, 10])
    for name, headers, rows, widths in (extra or []):
        sheet(wb, name, headers, rows, widths, fill_cols=tuple(range(len(headers) - 2, len(headers) + 1)) if name == "決定清單" else ())
    wb.save(out); return wb.sheetnames
if __name__ == "__main__":
    print(build(OUT / "SMPF_Round6B_Tables.xlsx"))
