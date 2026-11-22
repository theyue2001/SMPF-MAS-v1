import sys, json, hashlib
sys.path.insert(0, "/Users/adat/SMPF-MAS-v1/round6/decision_prep")
from build_package import *
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill, Border, Side
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.utils import get_column_letter
wb = Workbook()
HDR = PatternFill("solid", fgColor="1F3864"); FILL = PatternFill("solid", fgColor="FFF2CC"); GRY = PatternFill("solid", fgColor="EDEDED")
thin = Side(style="thin", color="BBBBBB"); BR = Border(left=thin, right=thin, top=thin, bottom=thin)
def sheet(name, headers, rows, widths, fill_cols=(), first=False, validation=None):
    ws = wb.active if first else wb.create_sheet()
    ws.title = name
    ws.append(headers)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF"); c.fill = HDR; c.alignment = Alignment(wrap_text=True, vertical="center"); c.border = BR
    for r in rows: ws.append([("" if x is None else x) for x in r])
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top"); c.border = BR
    for i, wd in enumerate(widths, 1): ws.column_dimensions[get_column_letter(i)].width = wd
    for ci in fill_cols:
        for r in range(2, ws.max_row + 1): ws.cell(r, ci).fill = FILL
    ws.freeze_panes = "D2" if len(headers) > 6 else "B2"; ws.auto_filter.ref = ws.dimensions
    if validation:
        col, opts = validation
        dv = DataValidation(type="list", formula1='"' + ",".join(opts) + '"', allow_blank=True); ws.add_data_validation(dv)
        dv.add(f"{get_column_letter(col)}2:{get_column_letter(col)}{ws.max_row}")
    return ws
CHOICE = ["採用建議", "採用替代", "其他（見備註）", "暫不決定"]
# 0 README
ws = wb.active; ws.title = "說明"
info = [["SMPF–MAS 研究者決定表（第六輪稽核後）"], ["狀態", "DEVELOPMENT／SIMULATED 標示維持；案例 DEV2_AC_INTERVIEW8；基準＝第五輪最終沙盒（RUN-20261121T080323-802c96-SBX-V01010-R5__PRC-20261122-02）"],
        ["性質", "只有證據與建議。未套用任何決定；未改 k、r、UR、DR、SOC、屋頂或 Gate 狀態；未偽造任何核准。黃色欄為研究者填寫欄，空白＝pending。"],
        ["證據 vs 推論", "『證據原話（逐字）』＝受訪者原話，附受訪者 ID；『設計／審查推論』＝稽核代理或設計推論，不是使用者說的話。"],
        ["兩種順序", "『影響序』依對排名與 Gate 的影響；『套用序』依依賴關係（UR 拆分先於 k、r）。"],
        ["Excel 公式", "本表為純資料表，沒有公式；本機沒有 LibreOffice／pycel，故沒有做公式重算。"],
        ["配套文件", "SMPF_Round6_Decision_Document.docx（同內容的文字版；§ 編號與本表分頁對應）"],
        ["Word 與 Excel 的分頁對應", "決定總表＝§1／§3（決定卡）；佔位k明細＝§2.1；DR17_UR26_UR14＝§2.2；UR拆分＝§2.3；DR衝突＝§2.4；診斷情境＝§4；缺陷與對帳＝§5；重跑協議＝§6；比較協議＝§7；證據原文＝附錄 A"],
        ["決定資料來源", "第六輪稽核 04、05、06、07、11（round6/deliverables），加上更正封包 R6-E2 的獨立覆核與診斷情境重算（round6/decision_prep）"]]
for r in info: ws.append(r)
ws["A1"].font = Font(bold=True, size=14); ws.column_dimensions["A"].width = 24; ws.column_dimensions["B"].width = 120
for row in ws.iter_rows(min_row=2):
    for c in row: c.alignment = Alignment(wrap_text=True, vertical="top")
# 1 main
quotes = lambda ids: "\n".join(quote(e) for e in ids) or "（無受訪者證據；治理／規則事項）"
rows = [[d["order"], d["apply"], d["id"], d["layer"], d["refs"], d["current"], quotes(d["evidence_ids"]), d["fact"], d["inference"], d["rec"], d["alt"], d["eff"]["G1"], d["eff"]["G2"], d["eff"]["G3"], d["eff"]["G4"], d["risk"], d["approval"], "", "", "", "", ""] for d in ORDER]
sheet("決定總表", ["影響序", "套用序", "決定編號", "層級", "相關 UR／DR", "目前判斷", "證據原話（逐字，受訪者）", "證據說了什麼", "設計／審查推論（非使用者所說）", "建議判斷", "替代判斷", "G1 影響（R13）", "G2 影響（R13）", "G3 影響（R13）", "G4 影響（R13）", "維持現狀的風險", "需要的核准", "研究者決定（填寫）", "決定者（具名）", "決定日期", "決議編號", "備註"],
      rows, [7, 7, 9, 10, 26, 36, 60, 40, 44, 48, 40, 22, 30, 28, 34, 40, 28, 16, 14, 12, 14, 24], fill_cols=(18, 19, 20, 21, 22), validation=(18, CHOICE))
sheet("佔位k明細", ["UR", "需求文字", "現 k", "證據原話（逐字，受訪者）", "為何沒有後果證據（稽核）", "建議", "獨立覆核", "研究者決定 k（null／1–5）", "理由與證據（研究者填）", "決定者", "決議編號"], K15, [8, 40, 12, 70, 44, 8, 10, 18, 40, 14, 14], fill_cols=(8, 9, 10, 11))
d3 = []
for k_, v in G["k_UR26"].items(): d3.append(["UR26 的 k", "null" if k_ == "None" else k_, "、".join(v[0]), v[1], v[2]])
for k_, v in G["r_DR17xUR26"].items(): d3.append(["DR17×UR26 的 r（現 5）", k_, "、".join(v[0]), v[1], v[2]])
for k_, v in G["r_DR17xUR14"].items(): d3.append(["DR17×UR14 的 r（現 9）", k_, "、".join(v[0]), v[1], v[2]])
for k_, v in G["r_both"].items(): d3.append(["兩格組合", k_, "、".join(v[0]), v[1], v[2]])
sheet("DR17_UR26_UR14", ["變更（其餘維持現行）", "值", "第 1 名", "DR17 名次", "DR18 名次"], d3, [30, 20, 14, 12, 12])
ws = wb["DR17_UR26_UR14"]; ws.append([]); ws.append(["證據"]);
for e in ["E-SRC-INT01-0021", "E-SRC-INT01-0030", "E-SRC-INT01-0041", "E-SRC-INT01-0006", "E-SRC-INT01-0037", "E-SRC-INT01-0040", "E-SRC-INT01-0014", "E-SRC-INT01-0057"]: ws.append([quote(e)])
sm = [x for x in A["split_merge"] if x["verdict"] != "keep"]
sheet("UR拆分", ["UR", "稽核判定", "獨立目的與證據", "語意重複", "獨立覆核", "建議", "研究者決定", "決議編號"],
      [[x["need_id"], "拆分候選", split_objectives(x), split_dup(x), VZ[RECHECK["SPLITR6-" + x["need_id"]]], "拆分" if x["need_id"] != "UR29" else "不拆；重新歸屬 E-0034", "", ""] for x in sm], [8, 12, 80, 12, 12, 26, 18, 14], fill_cols=(7, 8))
sheet("DR衝突", ["衝突", "性質", "使用者證據（受訪者）", "審查／覆核結果", "可行的設計規則（提案）", "建議", "研究者／設計團隊決定", "決議編號"], [list(c) + ["", ""] for c in DD.CONFLICTS], [14, 30, 44, 36, 50, 36, 22, 14], fill_cols=(7, 8))
ids_ = sorted(SC["rank_interval"], key=lambda r: SC["baseline_rank"][r]); names = list(SC["scenarios"])
sc_rows = [[n, "、".join(SC["scenarios"][n]["top1"]), "、".join(SC["scenarios"][n]["top5"]), SC["scenarios"][n]["tau_b_vs_current"]] + [SC["scenarios"][n]["rank"][r] for r in ids_] for n in names]
sheet("診斷情境", ["情境（診斷—未核准）", "第 1 名", "前 5 名", "τ-b（對現行）"] + ids_, sc_rows, [58, 26, 40, 12] + [6] * len(ids_))
ws = wb["診斷情境"]; ws.append([]); ws.append(["說明", SC["note"]])
sheet("缺陷與對帳", ["項目", "歷史說法／紀錄", "目前（已驗證）", "對帳說明", "狀態"], [list(r) for r in DEFECT_ROWS] + [[""] * 5] + [list(r) for r in RECON] + [[""] * 5] + [["屋頂覆核重做", r[0], f"R6-E {r[1]}→R6-E2 {r[2]}", "改變：" + r[3], ""] for r in VER_ROWS], [30, 48, 44, 70, 24])
sheet("重跑協議", ["步驟", "內容／指令", "輸出", "停止條件"], PROTO, [16, 110, 40, 40])
ws = wb["重跑協議"]; ws.append([]); ws.append(["Gate 重新執行"])
for r in GATE_REEXEC: ws.append(r)
ws.append([]); ws.append(["保留與來源標示"])
for r in PRESERVE: ws.append(r)
for row in ws.iter_rows(min_row=2):
    for c in row: c.alignment = Alignment(wrap_text=True, vertical="top")
sheet("比較協議", ["面向", "指標", "第六輪基準（已知）", "核准後新跑一輪", "第二個試行案例", "取得方式"], COMPARE, [16, 46, 70, 22, 22, 36], fill_cols=(4, 5))
ws = wb["比較協議"]; ws.append([]); ws.append(["規則"])
for r in RULES: ws.append([r])
cited = sorted({e for d in DD.DECISIONS for e in d["evidence_ids"]})
sheet("證據原文", ["證據 ID", "受訪者", "問題與回答（原文）"], [[sid(e), pid(e), EVD[e]["text"]] for e in cited], [12, 8, 120])
out = "/Users/adat/SMPF-MAS-v1/round6/decision_prep/SMPF_Round6_Decision_Table.xlsx"
wb.save(out); print(out, wb.sheetnames)
# manifest template: every decision pending, no operations
man = {"schema": "smpf-round6-decision-manifest-0.1", "basis_run": "RUN-20261121T080323-802c96-SBX-V01010-R5__PRC-20261122-02", "evaluation_mode": "DEVELOPMENT",
       "instructions": "status: pending|approved. A decision is applied only if status=approved AND approved_by AND decision_record_id are filled by the researcher. ops: [{op:set_k,need_id,value:1-5|null (null = 不為該 UR 提供 k，只適用於新 run 的 G2；現有 run 的 post-run-correction 只接受 1-5)}|{op:set_r,need_id,requirement_id,value:0/1/3/5/7/9|null}]. Nothing here is pre-approved.",
       "decisions": [{"id": d["id"], "status": "pending", "approved_by": None, "decision_record_id": None, "choice": None, "ops": [], "recommended_ops_for_reference": ([{"op": "set_k", "need_id": u["need_id"], "value": None} for u in ph] if d["id"] == "D-01" else [])} for d in sorted(DD.DECISIONS, key=lambda d: d["id"])]}
json.dump(man, open("/Users/adat/SMPF-MAS-v1/round6/decision_prep/approved_decisions_TEMPLATE.json", "w"), ensure_ascii=False, indent=1)
