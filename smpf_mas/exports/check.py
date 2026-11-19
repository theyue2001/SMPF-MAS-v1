"""Export check after G4 (handbook v0.10.7 §四 "G4 通過後｜成果匯出檢查"; engine 0.6.0, RD-V0107-20261117).

Not a fifth gate: it reads back the two files that were just written and reports format, version and cross-file
consistency. It never changes the run, never re-opens a gate and never decides anything. Per the handbook a pure
format error is fixed by re-exporting; a difference in analysis content goes back to the stage gate (reported here,
acted on only by a person).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from ..util import now_iso

CHECK_VERSION = "export-check-v0.10.7-0.1"
# engineering readability guard for column B (not a research threshold): one short line, one core solution
CORE_NAME_SOFT_MAX = 30
_MIXED = re.compile(r"[;；\n\r]")


def _norm(s) -> str:
    return re.sub(r"\s+", "", str(s or ""))


def check_exports(model: dict, pdf_path, xlsx_path, pdf_info: dict) -> dict:
    from openpyxl import load_workbook
    checks = []

    def add(cid, ok, detail, kind="format", level="fail"):
        checks.append({"id": cid, "result": "pass" if ok else level, "kind": kind, "detail": detail})

    ids = model["ids"]
    drs = model["dr_ids"]
    v0107 = bool(model.get("v0107"))
    fmt_level = "fail" if v0107 else "warn"  # runs before v0.10.7 have no core names: reported, not failed
    # ---------------------------------------------------------------- SMPF_Results.xlsx
    wb = load_workbook(xlsx_path, read_only=True, data_only=False)
    ws = wb["設計要求DR"]
    rows = list(ws.iter_rows(min_row=1, max_row=len(drs) + 1, max_col=3, values_only=True))
    head = tuple(rows[0]) if rows else ()
    add("XLSX_DR_COLUMNS", head[:3] == ("DR ID", "核心解方名稱", "詳細說明"),
        f"設計要求DR 分頁 A/B/C 欄標題 = {list(head[:3])}（應為 DR ID／核心解方名稱／詳細說明）")
    got_ids = [r[0] for r in rows[1:]]
    add("XLSX_DR_UNIQUE", got_ids == drs and len(set(got_ids)) == len(got_ids),
        f"A 欄 DR ID 與核准 DR 集合及順序一致、無重複（{len(got_ids)} 筆）", kind="consistency")
    names = {r[0]: r[1] for r in rows[1:]}
    texts = {r["requirement_id"]: r["text"] for r in model["requirements"]}
    missing = [d for d in drs if not (model.get("core_names") or {}).get(d)]
    add("XLSX_CORE_NAME_PRESENT", not missing,
        "每個 DR 的 B 欄都有核心解方名稱" if not missing else f"缺核心解方名稱：{missing}（v0.10.7 之前的 Run 或代理未提供）",
        level=fmt_level)
    mixed = [d for d in drs if _MIXED.search(str(names.get(d) or ""))]
    add("XLSX_CORE_NAME_SINGLE", not mixed,
        "B 欄皆為單行、未混合多項內容" if not mixed else f"B 欄含換行或分號（冗長混合內容）：{mixed}",
        level=fmt_level)
    long_ = [d for d in drs if len(str(names.get(d) or "")) > CORE_NAME_SOFT_MAX]
    add("XLSX_CORE_NAME_LENGTH", not long_,
        f"B 欄長度 ≤ {CORE_NAME_SOFT_MAX} 字（排版可讀性提醒，非研究門檻）" if not long_ else
        f"B 欄超過 {CORE_NAME_SOFT_MAX} 字：{long_}（排版可讀性提醒）", level="warn")
    same_as_c = [d for d in drs if names.get(d) and _norm(names.get(d)) == _norm(texts.get(d))]
    add("XLSX_B_NOT_COPY_OF_C", not same_as_c, "B 欄核心名稱與 C 欄詳細說明不同" if not same_as_c else
        f"B 欄與 C 欄相同（未精簡為核心名稱）：{same_as_c}", level=fmt_level)
    readme = {r[0]: r[1] for r in wb["說明"].iter_rows(min_row=3, max_row=40, max_col=2, values_only=True) if r and r[0]}
    for key, want in (("case_id", ids["case_id"]), ("run_id", ids["run_id"]), ("method_version", ids["method_version"]),
                      ("決策編號", ids["decision_id"]), ("決策版本", ids["decision_version"])):
        add(f"XLSX_ID_{key}", readme.get(key) == want, f"說明分頁 {key} = {readme.get(key)!r}（應為 {want!r}）",
            kind="consistency")
    summ = wb["排序摘要"]
    rk = {r["requirement_id"]: r for r in model["rankings"]}
    bad = []
    for r in summ.iter_rows(min_row=5, max_row=4 + len(drs), max_col=11, values_only=True):
        rid = r[1]
        x = rk.get(rid)
        if x is None:
            bad.append(str(rid))
            continue
        vals = (x["qfd_normalized"], x["soc_weighted"], x["step12_multiplicative_joint_strength"],
                x["step13_weighted_additive_score"], x["qfd_only_rank"], x["multiplicative_rank"], x["weighted_additive_rank"])
        got = (r[3], r[4], r[5], r[6], r[7], r[9], r[10])
        if any(abs((g or 0) - v) > 1e-12 if isinstance(v, float) else g != v for g, v in zip(got, vals)):
            bad.append(rid)
    add("XLSX_RANKINGS_MATCH", not bad, "排序摘要的 Q/S/M/P 與三種名次＝系統值" if not bad else f"與系統值不一致：{bad}",
        kind="consistency")
    wb.close()
    # ---------------------------------------------------------------- SMPF_Quality_House.pdf
    axis = pdf_info.get("axis_labels") or []
    only_ids = [a["requirement_id"] for a in axis if _norm(a["drawn"]) == _norm(a["requirement_id"])]
    add("PDF_AXIS_NAMES", not only_ids and bool(axis),
        "品質屋 HOWs／DR 軸顯示「DR ID＋核心解方名稱」" if not only_ids else f"只顯示 DR 編號：{only_ids}",
        level=fmt_level)
    cut = [a["requirement_id"] for a in axis if a["drawn"].endswith("…")]
    add("PDF_AXIS_TRUNCATED", not cut, "軸標籤完整顯示" if not cut else
        f"軸標籤因欄寬截斷（完整名稱見附頁 E 名稱對照）：{cut}", level="warn")
    try:
        import pymupdf as fitz  # noqa: F401
    except ImportError:  # older PyMuPDF
        import fitz
    doc = fitz.open(str(pdf_path))
    page1 = doc[0].get_text()
    meta_title = (doc.metadata or {}).get("title") or ""
    doc.close()
    add("PDF_ID", ids["run_id"] in meta_title and ids["case_id"] in meta_title,
        f"PDF 標題含 case_id 與 run_id（{meta_title}）", kind="consistency")
    sb = model.get("sandbox")
    if sb:  # 0.6.2 (RD-ULC-20261118): a pilot sandbox export must be marked on every PDF page and in the workbook
        doc2 = fitz.open(str(pdf_path))
        unmarked = [i + 1 for i in range(len(doc2)) if "PILOT SANDBOX" not in doc2[i].get_text()]
        doc2.close()
        add("SANDBOX_PDF_MARKED", not unmarked, "PDF 每一頁都有 PILOT SANDBOX 標示" if not unmarked else
            f"這些頁面沒有 PILOT SANDBOX 標示：{unmarked}", kind="sandbox")
        wb2 = load_workbook(xlsx_path, read_only=True, data_only=True)
        wrow = {r[0]: r[1] for r in wb2["說明"].iter_rows(min_row=1, max_row=40, max_col=2, values_only=True) if r and r[0]}
        wb2.close()
        add("SANDBOX_XLSX_MARKED", "PILOT SANDBOX" in wrow and wrow.get("沙盒來源 Run") == sb["parent_run_id"],
            "Excel 說明頁標示 PILOT SANDBOX 與來源 Run", kind="sandbox")
        add("SANDBOX_NOT_FINAL", model["status"] == "DRAFT", "沙盒匯出一律為 DRAFT（不可為正式成果）", kind="sandbox")
    flat = _norm(page1)
    unseen = [a["requirement_id"] for a in axis if _norm(a["drawn"].rstrip("…"))[:6] not in flat]
    add("PDF_AXIS_TEXT", not unseen, "第 1 頁文字可讀到每個 DR 軸標籤" if not unseen else
        f"第 1 頁文字讀不到：{unseen}", level="warn")
    if model.get("decision"):
        add("PDF_DECISION", (model["decision"]["decision_id"] in page1), "第 1 頁 Output 區標示決策編號", kind="consistency")
    if model.get("layout") == "decision":  # engine 0.8.0 (CSI-0.1 P2-6 / P2-8)
        from .decision_pages import TITLES
        label = model["csi_report"]["result_status"]["label_zh"]
        doc3 = fitz.open(str(pdf_path))
        texts = [pg.get_text() for pg in doc3]
        doc3.close()
        unmarked = [i + 1 for i, t in enumerate(texts) if label not in t]
        add("PDF_RESULT_STATUS", not unmarked, f"PDF 每頁標示結果狀態「{label}」" if not unmarked else
            f"這些頁面沒有結果狀態標示：{unmarked}", kind="consistency")
        joined = "\n".join(texts)
        missing = [t for t in TITLES.values() if t not in joined]
        add("PDF_DECISION_SECTIONS", not missing, "決策流程八部分齊全（品質屋＋2–8）" if not missing else
            f"缺少：{missing}")
        wb3 = load_workbook(xlsx_path, read_only=True, data_only=True)
        rd = {r[0]: r[1] for r in wb3["說明"].iter_rows(min_row=3, max_row=40, max_col=2, values_only=True) if r and r[0]}
        sheets = wb3.sheetnames
        wb3.close()
        add("XLSX_RESULT_STATUS", label in str(rd.get("結果狀態") or ""), "Excel 說明頁的結果狀態與 PDF 相同",
            kind="consistency")
        need = ["結果狀態", "議題帳", "覆蓋重算", "屋頂狀態", "相依與跨功能", "引文檢核", "證據來源類型"]
        add("XLSX_CSI_SHEETS", all(s in sheets for s in need), f"Excel 含完整紀錄工作表：{[s for s in need if s not in sheets] or '齊全'}")
    # ---------------------------------------------------------------- summary
    fails = [c for c in checks if c["result"] == "fail"]
    warns = [c for c in checks if c["result"] == "warn"]
    content = [c for c in fails if c["kind"] == "consistency"]
    status = "pass" if not fails else "fail"
    return {"check_version": CHECK_VERSION, "checked_at": now_iso(), "handbook_rules": model.get("handbook_rules"),
            "is_gate": False, "status": status, "warnings": len(warns),
            "sandbox": ({"parent_run_id": sb["parent_run_id"], "decision_id": sb["decision_id"],
                         "not_g1_approval": True} if sb else None),
            "ids": {k: ids[k] for k in ("case_id", "run_id", "method_version", "decision_id", "decision_version",
                                        "engine_version")},
            "files": {"pdf": str(Path(pdf_path).name), "xlsx": str(Path(xlsx_path).name)},
            "next_step": ("none" if status == "pass" else
                          "re-export after fixing the format (no gate is re-opened)" if not content else
                          "content differs between the files and the approved run: a person decides whether the "
                          "analysis must return to its stage gate"),
            "applies_v0107_format": v0107, "checks": checks}


def write_check(result: dict, run_dir) -> Path:
    """System record in the run directory (not in exports/: the handbook allows exactly two deliverables)."""
    d = Path(run_dir) / "export_checks"
    d.mkdir(parents=True, exist_ok=True)
    stamp = re.sub(r"[^0-9T]", "", result["checked_at"])[:15]
    path = d / f"export_check_{stamp}.json"
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return path
