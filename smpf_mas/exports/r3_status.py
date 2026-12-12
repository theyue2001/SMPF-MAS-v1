"""Engine 0.19.0, R3 B7: the two deliverables of an R3 run whose release is not complete (R10).

A partial or blocked run (stopped by D04, by the researcher, by a safety-review block, or failed) exports ONLY its
legal results: the stages that finished (A: their calculation step; B1: their gate approval), with the release status,
the R3 records and the reasons. No rank, no final order and no sensitivity set is printed, even when numbers exist
(V-12: "不能顯示未完成排序為完整"). A run still in progress gets the same layout labelled IN_PROGRESS, only on request
(diagnostic) and without an X05 seal. File names say what the file is: SMPF_Results_PARTIAL.xlsx,
SMPF_Quality_House_BLOCKED.pdf, ... Nothing is computed or decided here.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font
from reportlab.lib.pagesizes import A3, landscape

from .. import ENGINE_VERSION, METHOD_VERSION, r3_export as rx, rating_input, scoring, versioning
from ..util import now_iso, read_json
from . import identifiers as _ident
from .model import CATEGORY_ZH, LEVEL_ZH, ROOF_SYMBOL, manual_label
from .pdf import Painter, register_fonts
from .xlsx import _header, _row, _widths

SUFFIX = {"partial": "_PARTIAL", "blocked": "_BLOCKED", "in_progress": "_IN_PROGRESS"}
BANNER = {"partial": "部分成果（PARTIAL）：只含合法已有成果；名次與最終排序不公開，不可視為完整結果",
          "blocked": "阻擋（BLOCKED）：只含合法已有成果；名次與最終排序不公開，不可視為完整結果",
          "in_progress": "執行中（IN_PROGRESS）：只含目前合法成果；不是封存成果，名次不公開"}


def _model(data: dict, run_dir: Path) -> dict:
    info = read_json(run_dir / "run.json")
    rel = data["release"]
    reg = (data["config"].get("ranking_policy_registration") or {})
    ids = {"case_id": data["case_id"], "run_id": data["run_id"], "condition": data["condition"],
           "method_version": METHOD_VERSION, "scoring_sha256": scoring.PINNED_SHA256, "engine_version": ENGINE_VERSION,
           "decision_id": reg.get("registration_id"), "decision_version": "1",
           "revision_id": "—", "export_id": versioning.new_export_id(), "generated_at": now_iso(), "input_hash": info.get("input_hash"),
           "manual_label": manual_label(info.get("config")), "execution_label": run_dir.resolve().name}
    _ident.enrich(ids, info, run_dir)
    a = rel["analysis_status"]
    return {"status": "DRAFT", "layout": "diagnostic", "dev_test": False, "r3": data, "ids": ids,
            "case": {}, "analysis": {"analysis_status": a, "short_zh": rx.ANALYSIS_ZH[a],
                                     "label_zh": BANNER[a]}}  # the status page header shows the R3 release status


def _pdf(m: dict, data: dict, path: Path) -> dict:
    from .pdf_r3 import r3_pages
    font, bold = register_fonts()
    p = Painter(path, landscape(A3), m, font, bold)
    W = p.W
    a = data["release"]["analysis_status"]
    r3_pages(p, data)
    if data["needs"]:
        title = "使用者需求 UR（合法成果）"
        p.frame(title)
        p.text(24, p.H - 84, BANNER[a], size=10, bold=True, color=(0.75, 0.1, 0.1))
        rows = [[n["need_id"], n["text"], f"{LEVEL_ZH.get(n['experience_level'])}／{CATEGORY_ZH.get(n['design_category'])}",
                 ", ".join(n.get("evidence_ids") or []),
                 data["ratings"]["step5"]["values"].get(
                     n["need_id"], rating_input.WAITING_ZH if data["ratings"].get("independent_mean") else "等待共識")]
                for n in data["needs"]]
        p.table(24, p.H - 96, [60, W - 48 - 60 - 120 - 200 - 90, 120, 200, 90],
                ["UR", "需求", "分類", "Evidence ID",
                 rating_input.K_COL_ZH if data["ratings"].get("independent_mean") else "k（使用者共識）"], rows, title, size=8)
    if data["requirements"]:
        title = "設計要求 DR 與 QFD 關係（合法成果；名次不公開）"
        p.frame(title)
        p.text(24, p.H - 84, BANNER[a], size=10, bold=True, color=(0.75, 0.1, 0.1))
        rows = [[r["requirement_id"], r["requirement_text"], ", ".join(r.get("linked_need_ids") or []),
                 ", ".join(r.get("evidence_ids") or [])] for r in data["requirements"]]
        y = p.table(24, p.H - 96, [60, W - 48 - 60 - 160 - 200, 160, 200], ["DR", "設計要求", "連結 UR", "Evidence ID"],
                    rows, title, size=8) - 12
        drs = [r["requirement_id"] for r in data["requirements"]]
        cell = {(x["need_id"], x["requirement_id"]): x["strength"] for x in data["relations"]}
        per = 20
        for k in range(0, len(drs), per):
            part = drs[k:k + per]
            rows = [[n["need_id"]] + ["null" if cell.get((n["need_id"], d)) is None else cell[(n["need_id"], d)]
                                      for d in part] for n in data["needs"]]
            y = p.table(24, y, [70] + [min(60, (W - 48 - 70) / len(part))] * len(part), ["UR＼DR"] + part, rows,
                        title, size=8) - 12
        if data["roof"]:
            rows = [[f"{r['requirement_a']}～{r['requirement_b']}", ROOF_SYMBOL.get(r.get("correlation"), ""),
                     r.get("correlation") or "—"] for r in data["roof"]]
            p.table(24, y, [160, 60, 200], ["屋頂 DR 對", "符號", "相關"], rows, title, size=8)
    p.c.save()
    return {"pages": p.page, "page_size": "A3 landscape", "font": font}


def _xlsx(m: dict, data: dict, path: Path) -> None:
    from .xlsx_r3 import r3_sheets
    wb = Workbook()
    ws = wb.active
    ws.title = "說明"
    a = data["release"]["analysis_status"]
    ws["A1"] = f"SMPF_Results{SUFFIX[a]}.xlsx — R3 {rx.ANALYSIS_ZH[a]}"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = BANNER[a]
    ws["A2"].font = Font(bold=True, color="C00000")
    ids = m["ids"]
    rows = [("發布狀態", rx.ANALYSIS_ZH[a]), ("名次", rx.NO_RANK_ZH),
            ("原因", "；".join(data["release"]["reasons"]) or "—"),
            ("合法成果階段", "、".join(data["legal_stages"]) or "無"),
            ("實驗條件", ids["condition"]), ("排序政策登錄", ids["decision_id"] or "—")]
    rows += [(k, v) for k, v in _ident.rows(ids)]
    rows += [("產生時間", ids["generated_at"]),
             ("性質", "開發結果（DEVELOPMENT），不是正式評估成果，也不是實證驗證" if data["evaluation_mode"] != "FORMAL"
              else "正式模式")]
    for i, (k, v) in enumerate(rows, 4):
        _row(ws, i, [k, v])
    _widths(ws, [22, 100])
    r3_sheets(wb, data)
    if data["needs"]:
        s = wb.create_sheet("使用者需求UR")
        _header(s, 1, ["UR", "需求描述", "經驗層次（主）", "設計面向（主）", "Evidence ID",
                       "重要度 k（獨立評分平均）" if data["ratings"].get("independent_mean") else "重要度 k（使用者共識）"])
        for i, n in enumerate(data["needs"], 2):
            _row(s, i, [n["need_id"], n["text"], LEVEL_ZH.get(n["experience_level"]),
                        CATEGORY_ZH.get(n["design_category"]), ", ".join(n.get("evidence_ids") or []),
                        data["ratings"]["step5"]["values"].get(
                            n["need_id"], rating_input.WAITING_ZH if data["ratings"].get("independent_mean") else "等待共識")])
        _widths(s, [8, 60, 12, 12, 30, 18])
    cited = sorted({e for n in data["needs"] for e in n.get("evidence_ids") or []} |
                   {e for r in data["requirements"] for e in r.get("evidence_ids") or []})
    if cited:
        s = wb.create_sheet("證據Evidence")
        _header(s, 1, ["Evidence ID", "類型", "匿名參與者", "定位"])
        for i, e in enumerate(cited, 2):
            x = data["evidence"].get(e) or {}
            _row(s, i, [e, x.get("evidence_type"), x.get("participant_id") or "未知來源", x.get("source_locator")])
        _widths(s, [12, 16, 14, 40])
    if data["requirements"]:
        s = wb.create_sheet("設計要求DR")
        _header(s, 1, ["DR", "設計要求", "連結 UR", "Evidence ID"])
        for i, r in enumerate(data["requirements"], 2):
            _row(s, i, [r["requirement_id"], r["requirement_text"], ", ".join(r.get("linked_need_ids") or []),
                        ", ".join(r.get("evidence_ids") or [])])
        _widths(s, [8, 70, 20, 30])
        s = wb.create_sheet("QFD矩陣")
        drs = [r["requirement_id"] for r in data["requirements"]]
        _header(s, 1, ["UR＼DR"] + drs)
        cell = {(x["need_id"], x["requirement_id"]): x["strength"] for x in data["relations"]}
        for i, n in enumerate(data["needs"], 2):
            _row(s, i, [n["need_id"]] + ["null" if cell.get((n["need_id"], d)) is None else cell[(n["need_id"], d)]
                                         for d in drs])
        s.cell(row=len(data["needs"]) + 3, column=1, value="null＝未評估（不是 0）；本檔不含名次與最終排序。")
    wb.properties.title = f"SMPF_Results{SUFFIX[a]} {ids['case_id']} {ids['run_id']}"
    wb.properties.subject = BANNER[a]
    wb.save(path)


def export_r3_status(ctx, run_dir, data: dict, out_dir=None) -> dict:
    run_dir = Path(run_dir)
    m = _model(data, run_dir)
    a = data["release"]["analysis_status"]
    out = Path(out_dir) if out_dir else run_dir / "exports"
    out.mkdir(parents=True, exist_ok=True)
    pdf_path, xlsx_path = out / f"SMPF_Quality_House{SUFFIX[a]}.pdf", out / f"SMPF_Results{SUFFIX[a]}.xlsx"
    info = _pdf(m, data, pdf_path)
    _xlsx(m, data, xlsx_path)
    ids = m["ids"]
    sha = {pdf_path.name: hashlib.sha256(pdf_path.read_bytes()).hexdigest(),
           xlsx_path.name: hashlib.sha256(xlsx_path.read_bytes()).hexdigest()}
    rec = {"run_id": ids["run_id"], "export_id": ids["export_id"],
           "kind": f"R3 {a} export: legal results only, no ranks (R10, V-12); not a complete result",
           "analysis_status": a, "files": sha, "generated_at": ids["generated_at"], "engine_version": ENGINE_VERSION}
    (run_dir / "export_checks").mkdir(exist_ok=True)
    versioning.export_record(run_dir / "export_checks" / f"export_record_{ids['export_id']}.json", rec)
    from .check import CHECK_VERSION, pdf_text, r3_findings, workbook_text, write_check
    sheets, xtext = workbook_text(xlsx_path)
    checks = [{"id": cid, "result": "pass" if ok else "fail", "kind": "consistency", "detail": d}
              for cid, ok, d in r3_findings(data, sheets, xtext, pdf_text(pdf_path))]
    chk = {"check_version": CHECK_VERSION, "checked_at": now_iso(), "is_gate": False,
           "status": "pass" if all(c["result"] == "pass" for c in checks) else "fail", "warnings": 0,
           "kind": f"R3 {a} export", "files": {"pdf": pdf_path.name, "xlsx": xlsx_path.name}, "sha256": sha,
           "checks": checks}
    chk_path = write_check(chk, run_dir)
    rec["export_check"] = {"status": chk["status"], "path": str(chk_path),
                           "failed": [c["id"] for c in checks if c["result"] != "pass"]}
    x05 = None
    if a != "in_progress":
        doc = rx.sealed_results(data, [{"kind": "quality_house_pdf", "file_name": pdf_path.name,
                                        "sha256": sha[pdf_path.name]},
                                       {"kind": "results_xlsx", "file_name": xlsx_path.name,
                                        "sha256": sha[xlsx_path.name]}], ids["export_id"])
        x05 = rx.seal(ctx, run_dir, doc)
    ctx.log.event("export", status=f"R3_{a.upper()}", output_hash=sha[pdf_path.name],
                  details={k: x for k, x in rec.items() if k != "files"} | {"x05": x05})
    return {"status": f"R3_{a.upper()}", "pdf": str(pdf_path), "xlsx": str(xlsx_path), **info, **rec, "sha256": sha,
            "analysis_status": a, "ranks_publishable": False, "x05": x05, "case_id": ids["case_id"],
            "condition": ids["condition"]}
