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

CHECK_VERSION = "export-check-v0.10.8-0.1"  # 0.10.0: + v0.10.8 checks (earlier: v0.10.7-0.1)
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
        if model.get("registry") is not None:  # 0.9.3 one registry / report wording checks
            _registry_checks(model, joined, xlsx_path, add)
    gov = model.get("governance") or {}
    if model.get("v0108") is not None or gov.get("simulated") or gov.get("stale"):  # engine 0.10.0 (handbook v0.10.8)
        _v0108_checks(model, pdf_path, xlsx_path, add)
    if model.get("v0109"):  # engine 0.11.0 (v0.10.9-dev)
        _v0109_checks(model, pdf_path, xlsx_path, add)
    if model.get("v01010"):  # engine 0.12.0 (v0.10.10-dev)
        _v01010_checks(model, pdf_path, xlsx_path, add)
    if model.get("r3"):  # engine 0.19.0 (R3 B7)
        _r3_checks(model, pdf_path, xlsx_path, add)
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


def _registry_checks(model, pdf_text: str, xlsx_path, add) -> None:
    """0.9.3: the two files show one registry; no duplicate exclusion rows; no out-of-date drafting note; no approved
    exception or unverified closure shown as repaired; the post-run review tables agree and no mandatory review is
    shown as approved without a reviewer."""
    from openpyxl import load_workbook
    from ..issue_registry import STATUS_ZH
    from ..reporting_text import DRAFT_NOTE
    from .decision_pages import REVIEW_TITLE, registry_counts_text
    reg = model["registry"]
    flat = _norm(pdf_text)
    counts = registry_counts_text(reg)
    wb = load_workbook(xlsx_path, read_only=True, data_only=True)
    try:
        ws = wb["議題登錄"]
        a2 = str(next(ws.iter_rows(min_row=2, max_row=2, max_col=1, values_only=True))[0] or "")
        add("REGISTRY_COUNTS_MATCH", _norm(counts) in flat and a2.startswith(counts),
            f"PDF 與 Excel 議題登錄的四種狀態數相同（{counts}）", kind="consistency")
        rows = [r for r in ws.iter_rows(min_row=5, values_only=True) if r and r[0]]
        status_of = {i["issue_id"]: i["status"] for i in reg["items"]}
        wrong = [r[0] for r in rows if r[0] in status_of and r[6] != STATUS_ZH[status_of[r[0]]]]
        repaired = [r[0] for r in rows if status_of.get(r[0]) in ("approved_exception", "closure_unverified")
                    and r[6] == STATUS_ZH["resolved_verified"]]
        add("REPAIR_LABELS", not wrong and not repaired and len(rows) == len(reg["items"]),
            f"議題登錄 {len(rows)} 列的狀態都等於登錄狀態；核准例外 {reg['counts']['approved_exception']} 項與未證實結案 "
            f"{reg['counts']['closure_unverified']} 項沒有一項標成已修正" if not (wrong or repaired) else
            f"狀態不一致：{wrong[:5]}；被標成已修正：{repaired[:5]}", kind="consistency")
        led = list(wb["議題帳"].iter_rows(min_row=1, max_row=7, values_only=True))
        tot = next((r for r in led if r and r[0] == "合計"), None)
        add("LEDGER_FROM_REGISTRY", tot is not None and list(tot[3:7]) == [reg["counts"][s] for s in
                                                                           ("resolved_verified", "approved_exception",
                                                                            "unresolved", "closure_unverified")],
            "議題帳的合計＝議題登錄（同一份登錄）", kind="consistency")
        stale = []
        for wsx in wb.worksheets:
            keep = set()
            for ri, r in enumerate(wsx.iter_rows(values_only=True), 1):
                for ci, v in enumerate(r or (), 1):
                    if v == "指示原文":
                        keep.add(ci)
                    elif isinstance(v, str) and DRAFT_NOTE in v and ci not in keep:
                        stale.append(f"{wsx.title}!R{ri}C{ci}")
        if model.get("drafts_submitted"):
            add("NO_STALE_DRAFT_NOTE", not stale and _norm(DRAFT_NOTE) not in flat,
                "已提交的 Claude 起草文字不再標「審閱後才生效」（PDF 與 Excel；指示原文欄保留原文）" if not stale else
                f"仍有過時註記：{stale[:5]}", kind="consistency")
        # 0.9.4: one confirmed error is red in both files, with one count; unconfirmed assumptions are all listed
        from .decision_pages import issue_mark_summary
        summary, _ = issue_mark_summary(model["integrity"], reg)
        integ_rows = list(wb["目前完整性與Gate歷程"].iter_rows(min_row=1, values_only=True))
        x_summary = next((r[1] for r in integ_rows if r and str(r[0] or "").startswith("議題標記")), None)
        red_ids = [i["issue_id"] for i in reg["items"] if i["blocking"]]
        reg_rows = {r[0]: r for r in rows}
        wsr = wb["議題登錄"]
        red_font = set()
        if red_ids:
            from openpyxl import load_workbook as _lw
            wbf = _lw(xlsx_path)  # fonts need the full workbook (read-only mode has no styles for every cell)
            try:
                for r in range(5, wbf["議題登錄"].max_row + 1):
                    c = wbf["議題登錄"].cell(row=r, column=1)
                    if c.value in red_ids and c.font and c.font.color is not None and \
                            str(c.font.color.rgb or "").endswith("C00000"):
                        red_font.add(c.value)
            finally:
                wbf.close()
        bad = [i for i in red_ids if i not in flat or i not in reg_rows or i not in red_font]
        add("RED_MARKS_CONSISTENT", x_summary == summary and _norm(summary) in flat and not bad,
            f"兩份檔案的議題標記一致（{summary}）" if x_summary == summary and not bad else
            f"不一致：Excel「{x_summary}」／PDF 是否含同句 {_norm(summary) in flat}；紅字議題未在兩檔標紅：{bad}",
            kind="consistency")
        hyp = (model.get("hypotheses") or []) if model.get("review") else []
        if hyp:
            want = {h["issue_id"] for h in hyp}
            listed = {r[0] for r in wb["設計假設驗證計畫"].iter_rows(min_row=4, values_only=True) if r and r[0]} \
                if "設計假設驗證計畫" in wb.sheetnames else set()
            ic_n = sum(1 for f in model["integrity"]["findings"] if f["code"] == "IC_DESIGN_ASSUMPTION_UNCONFIRMED")
            add("HYPOTHESES_VISIBLE", listed == want and len(want) == ic_n and all(i in flat for i in want),
                f"未證實設計假設 {ic_n} 項全部列在 Excel「設計假設驗證計畫」與 PDF 第 9 頁" if listed == want else
                f"缺漏：{sorted(want - listed)[:5]}", kind="consistency")
        rv = model.get("review")
        if rv:
            dec_ids = [r[0] for r in wb["研究者決策表"].iter_rows(min_row=4, values_only=True) if r and r[0]]
            want = [d["decision_id"] for d in rv.get("decisions") or []]
            add("REVIEW_DECISIONS_MATCH", dec_ids == want and all(d in pdf_text for d in want) and REVIEW_TITLE in pdf_text,
                f"研究者決策表 {len(want)} 列在 PDF 第 9 頁與 Excel 一致", kind="consistency")
            mr = [r for r in wb["強制覆核紀錄"].iter_rows(min_row=2, values_only=True) if r and str(r[0] or "").startswith("MR-")]
            approved = [r[0] for r in mr if not str(r[3]).startswith("待覆核") and not (r[9] and r[10] and r[11] and r[12])]
            add("MANDATORY_REVIEW_NOT_AUTO_APPROVED", not approved and len(mr) == len(rv.get("mandatory_reviews") or []),
                f"強制覆核紀錄 {len(mr)} 筆：沒有覆核者、角色、時間與結果者一律是「待覆核」" if not approved else
                f"未填覆核者卻不是待覆核：{approved}", kind="consistency")
            # 0.9.5: a completed review in the deliverables must be one a named reviewer submitted
            unsub = [r["review_id"] for r in rv.get("mandatory_reviews") or [] if r.get("status") == "completed"
                     and not r.get("recorded_ref")]
            add("MANDATORY_REVIEW_SUBMITTED", not unsub,
                "每筆已完成的強制覆核都有提交紀錄（具名覆核者以自己的身分提交）" if not unsub else f"沒有提交紀錄：{unsub}",
                kind="consistency")
        rc = model.get("release_criteria")
        if rc:
            # 0.9.5 (G4-RC-0.2 L4 / L5): every design-team specification item and every review condition is listed in
            # both files, and the three layers are shown
            sheet = lambda n, col=0: {r[col] for r in wb[n].iter_rows(min_row=4, values_only=True) if r and r[col]} \
                if n in wb.sheetnames else set()  # noqa: E731
            specs = {s["id"] for s in rc["spec_register"]}
            items = {s["item"] for s in rc["spec_register"]}
            ok_s = sheet("待定規格登錄") == specs and all(_norm(i) in flat for i in items)
            add("SPECS_VISIBLE", ok_s, f"設計團隊規格項 {len(specs)} 項全部列在 Excel「待定規格登錄」與 PDF 第 10 頁" if ok_s
                else f"缺漏：{sorted(specs - sheet('待定規格登錄'))[:5]}", kind="consistency")
            conds = {c["id"] for c in rc["conditions"]}
            ok_c = sheet("覆核條件追蹤") == conds and all(_norm(c["text"]) in flat for c in rc["conditions"])
            add("CONDITIONS_VISIBLE", ok_c, f"強制覆核條件 {len(conds)} 項全部列在 Excel「覆核條件追蹤」與 PDF 第 10 頁"
                if ok_c else f"缺漏：{sorted(conds - sheet('覆核條件追蹤'))[:5]}", kind="consistency")
            ok_l = all(_norm(lay["label_zh"]) in flat for lay in rc["layers"].values()) and "三層狀態" in wb.sheetnames
            add("LAYERS_VISIBLE", ok_l, "分析完整性／原型驗證／正式研究評估三層狀態在兩份檔案都列出", kind="consistency")
            if rc["binding"]:
                _blocks_check(model, rc, wb, flat, rows, add)
    finally:
        wb.close()
    subjects = [s for e in model["trace"]["exclusions"] for s in e["subjects"]]
    dup = sorted({s for s in subjects if subjects.count(s) > 1})
    add("EXCLUSIONS_UNIQUE", not dup, "每個被排除或合併的 UR 只列一列" if not dup else f"重複的排除紀錄：{dup}",
        kind="consistency")


def _blocks_check(model, rc, wb, flat, reg_rows, add) -> None:
    """0.9.6: under the adopted criteria, the "blocks analysis completion" field of the issue registry, the decision
    table and the assumption register says 'yes' exactly for a confirmed error, an open item of a layer-A criterion
    or an item failing the visibility requirement of RC8-RC10, and 'no' for everything else (a design assumption
    awaiting prototype validation is never shown as blocking). The predicate is re-derived here from the criteria
    rows, not from the function that wrote the field."""
    from ..post_run_review import blocks_header
    crit = {r["id"]: r for r in rc["criteria"]}
    where = rc.get("issue_criterion") or {}
    items = {i["issue_id"]: i for i in model["registry"]["items"]}

    def holds(iid):
        it, cid = items.get(iid), where.get(iid)
        return bool(it and it["blocking"]) or bool(cid and iid in (crit[cid].get("deficient_items") or []))

    def says_yes(r, k):
        return str((r[k] if len(r) > k else None) or "").startswith("是")

    head = blocks_header(rc)
    bad = []
    cols = list(next(wb["議題登錄"].iter_rows(min_row=4, max_row=4, values_only=True)))
    if head not in cols:
        bad.append(f"議題登錄 欄名不是「{head}」")
    else:
        k = cols.index(head)
        bad += [f"議題登錄 {r[0]}" for r in reg_rows if r[0] in items and says_yes(r, k) != holds(r[0])]
    if "設計假設驗證計畫" in wb.sheetnames:
        hs = list(wb["設計假設驗證計畫"].iter_rows(min_row=3, values_only=True))
        hc = list(hs[0]) if hs else []
        if head not in hc:
            bad.append(f"設計假設驗證計畫 欄名不是「{head}」")
        else:
            k = hc.index(head)
            bad += [f"設計假設 {r[0]}" for r in hs[1:] if r and r[0] in items and says_yes(r, k) != holds(r[0])]
    if "研究者決策表" in wb.sheetnames:
        ds = list(wb["研究者決策表"].iter_rows(min_row=3, values_only=True))
        dc = list(ds[0]) if ds else []
        if head not in dc:
            bad.append(f"研究者決策表 欄名不是「{head}」")
        else:
            k, li = dc.index(head), dc.index("相關議題ID")
            for r in ds[1:]:
                if not (r and r[0]):
                    continue
                linked = [x for x in str(r[li] or "").split("、") if x in items]
                if says_yes(r, k) != any(holds(x) for x in linked):
                    bad.append(f"研究者決策表 {r[0]}")
    in_pdf = _norm(head) in flat
    add("BLOCKS_FOLLOW_RULE", not bad and in_pdf,
        f"「{head}」在議題登錄、研究者決策表與設計假設表都依已採用準則判定：只有確認錯誤、A 層未決項目或未滿足"
        "可見性要求者為「是」；待原型驗證的設計假設不標為阻擋（PDF 第 9 頁同欄名）" if not bad and in_pdf else
        f"不一致：{bad[:6]}；PDF 欄名 {in_pdf}", kind="consistency")


def write_check(result: dict, run_dir) -> Path:
    """System record in the run directory (not in exports/: the handbook allows exactly two deliverables)."""
    d = Path(run_dir) / "export_checks"
    d.mkdir(parents=True, exist_ok=True)
    stamp = re.sub(r"[^0-9T]", "", result["checked_at"])[:15]
    path = d / f"export_check_{stamp}.json"
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def _v0109_checks(model, pdf_path, xlsx_path, add) -> None:
    """0.11.0: the evaluation mode and the four concepts are in both files; a DEVELOPMENT result is labelled on every
    PDF page; the SOC source counts and the matrix are identical in both files; no 'design team decided' / 'final' label
    sits on a simulated method decision."""
    from openpyxl import load_workbook
    try:
        import pymupdf as fitz
    except ImportError:  # older PyMuPDF
        import fitz
    x = model["v0109"]
    wb = load_workbook(xlsx_path, read_only=True, data_only=True)
    need = ["評估模式與資格", "SOC評分來源（模式）", "G2稽核議題", "UR覆蓋缺口稽核", "k稽核", "r稽核", "衝突狀態", "強制設計審查",
            "議題治理分類", "穩健性（錨點與零值）"]
    add("XLSX_V0109_SHEETS", all(s in wb.sheetnames for s in need),
        f"v0.10.9-dev 工作表：{[s for s in need if s not in wb.sheetnames] or '齊全'}")
    ws = wb["評估模式與資格"]
    a1 = str(ws["A1"].value or "")
    add("XLSX_MODE_LABEL", x["label"] in a1, f"Excel 標示評估模式 {x['label']}", kind="consistency")
    counts = None
    for r in ws.iter_rows(values_only=True):
        if r and r[0] == "格數":
            counts = list(r[1:7])
    sc = x["soc_source_counts"]
    want = [sc["simulated"], sc["participant"], sc["participant_missing"], sc["ai_candidate"], sc["human_reviewed"], sc["abstain"]]
    add("XLSX_SOC_SOURCE_COUNTS", counts == want, f"SOC 來源格數 Excel {counts} = 模型 {want}", kind="consistency")
    if "QFD矩陣" in wb.sheetnames:  # every assessed relation value of the model is in the workbook matrix, cell by cell
        rows = list(wb["QFD矩陣"].iter_rows(values_only=True))
        hdr = [str(h or "").split("\n")[0] for h in rows[0]]
        got = {}
        for r in rows[1:]:
            if r and str(r[0] or "").startswith("UR"):
                for j, h in enumerate(hdr):
                    if h.startswith("DR") and isinstance(r[j], (int, float)):
                        got[f"{r[0]}|{h}"] = r[j]
        want_rel = {k: v for k, v in (model.get("relations") or {}).items() if v is not None}
        same = all(got.get(k) == v for k, v in want_rel.items())
        add("MATRIX_VALUES_PRESERVED", same, f"QFD 矩陣 {len(want_rel)} 個已評估值在 Excel 逐格一致（0 與未評估分開）"
            if same else "Excel QFD 矩陣與模型關係值不一致", kind="consistency")
    wb.close()
    doc = fitz.open(str(pdf_path))
    texts = [pg.get_text() for pg in doc]
    doc.close()
    flat = re.sub(r"\s+", "", "".join(texts))
    add("PDF_MODE_PAGE", "評估模式與四項治理概念" in flat, "PDF 含評估模式與四項治理概念頁", kind="consistency")
    if x["mode"]["mode"] == "DEVELOPMENT":
        unmarked = [i + 1 for i, t in enumerate(texts) if "DEVELOPMENT" not in t]
        add("PDF_DEVELOPMENT_EVERY_PAGE", not unmarked, "PDF 每頁標示 DEVELOPMENT" if not unmarked else
            f"這些頁沒有 DEVELOPMENT 標示：{unmarked}", kind="consistency")
        bad = "設計團隊已決策" in flat and x["method_decision_simulated"]
        add("PDF_NO_CONTRADICTORY_LABEL", not bad, "模擬方法決策未被標成「設計團隊已決策」" if not bad else
            "PDF 把模擬方法決策標成設計團隊已決策", kind="consistency")
    blocks = x["matrix_blocks"]
    found = sum(1 for b in range(1, len(blocks) + 1) if f"附頁Y{b}｜" in flat)
    add("PDF_MATRIX_CONTINUATION", found == len(blocks), f"矩陣可讀續頁 {found}/{len(blocks)}", kind="consistency")


def _v01010_checks(model, pdf_path, xlsx_path, add) -> None:
    """0.12.0: the R01-R14 sheets and pages exist; no UR / DR count cap is printed; one integrated house (one
    normalisation scope) is stated; the G2 release state and the lifecycle counts agree in both files; a PROVISIONAL
    release is never printed as officially approved."""
    from openpyxl import load_workbook
    try:
        import pymupdf as fitz
    except ImportError:  # older PyMuPDF
        import fitz
    from .. import rules_v01010 as r10
    x = model["v01010"]
    f = x.get("facts") or {}
    rel = f.get("release") or {}
    need = ["R01-R14規則狀態", "G2放行與議題生命週期", "動態風險篩查", "UR覆蓋四軌與拆分", "衝突紀錄與選擇性失效"]
    wb = load_workbook(xlsx_path, read_only=True, data_only=True)
    add("XLSX_V01010_SHEETS", all(sn in wb.sheetnames for sn in need),
        f"v0.10.10-dev 工作表：{[sn for sn in need if sn not in wb.sheetnames] or '齊全'}")
    ws = wb["G2放行與議題生命週期"]
    a1 = str(ws["A1"].value or "")
    add("XLSX_G2_RELEASE_STATE", str(rel.get("state")) in a1, f"Excel 的 G2 放行狀態 {rel.get('state')}", kind="consistency")
    counts = {}
    for r in ws.iter_rows(values_only=True):
        if r and r[0] and "｜" in str(r[0]) and isinstance(r[1], int) and str(r[0]).split("｜")[0] in r10.LIFECYCLE:
            counts[str(r[0]).split("｜")[0]] = r[1]
    want = {k: n for k, n in (x.get("lifecycle_counts") or {}).items()}
    add("XLSX_LIFECYCLE_COUNTS", counts == want, f"議題生命週期計數 Excel {counts} = 模型", kind="consistency")
    wb.close()
    doc = fitz.open(str(pdf_path))
    texts = [pg.get_text() for pg in doc]
    doc.close()
    flat = re.sub(r"\s+", "", "".join(texts))
    add("PDF_V01010_PAGES", "附頁R1｜" in flat and "附頁R2｜" in flat, "PDF 含 R01–R14 狀態頁（R1、R2）", kind="consistency")
    capped = [m_.group(0) for m_ in r10.NUMERIC_CAP_RE.finditer("".join(texts)) if "歷史" not in m_.group(0)]
    add("NO_COUNT_CAP_PRINTED", not capped, "輸出沒有印出 UR／DR 數量上限" if not capped else f"輸出出現數量上限：{capped[:3]}",
        kind="consistency")
    add("PDF_ONE_INTEGRATED_HOUSE", "單一Min–Max" in flat and "UR／DR數量上限：無" in flat,
        "PDF 聲明一案一個整合品質屋、單一正規化範圍、無數量上限", kind="consistency")
    if rel.get("provisional"):
        bad = ("正式核准" in flat and "PROVISIONAL" not in flat)
        add("PDF_PROVISIONAL_LABEL", "PROVISIONAL" in flat and not bad, "G2 阻擋議題未解決時，下游標 PROVISIONAL，未標為正式核准",
            kind="consistency")
    if x.get("rank_stability"):  # Round 9 (RD-R9-SIM-D5)
        wb2 = load_workbook(xlsx_path, read_only=True, data_only=True)
        has_sheet = "排名穩定度標示" in wb2.sheetnames
        wb2.close()
        add("RANK_STABILITY_MARKS", has_sheet and "附頁R4｜" in flat,
            "Excel 與 PDF 都含排名穩定度標示（第一名領先幅度、前五名的模擬 SOC／佔位 k 標記）", kind="consistency")
    _round6b_checks(model, flat, xlsx_path, rel, add)


def _round6b_checks(model, pdf_flat: str, xlsx_path, rel: dict, add) -> None:
    """Round 6B: identifiers, current-vs-historical gate state, mandatory-review list, legacy wording and coverage statuses
    are the same in both files and are never presented as something stronger than they are."""
    from openpyxl import load_workbook
    ids = model["ids"]
    wb = load_workbook(xlsx_path, read_only=True, data_only=True)
    sheets = wb.sheetnames
    cells = [str(c) for ws_ in wb for r in ws_.iter_rows(values_only=True) for c in r if c is not None]
    wb.close()
    xflat = re.sub(r"\s+", "", "".join(cells))
    must = {"case_id": ids.get("case_id"), "run_id": ids.get("run_id"), "execution_label": ids.get("execution_label"),
            "export_id": ids.get("export_id"), "revision_id": ids.get("revision_id"), "engine_version": ids.get("engine_version"),
            "manual": str(ids.get("manual_label") or "").split("（")[0], "mode": ids.get("mode")}
    if model.get("layout") != "decision":  # the legacy layout never printed revision / export ids (unchanged behaviour)
        must.pop("export_id", None)
        must.pop("revision_id", None)
    miss = [k for k, v in must.items() if v and (re.sub(r"\s+", "", str(v)) not in pdf_flat or re.sub(r"\s+", "", str(v)) not in xflat)]
    add("IDENTIFIERS_BOTH_FILES", not miss, "PDF 與 Excel 都顯示 case_id、run_id、執行標籤、export_id、revision_id、引擎、手冊、模式"
        if not miss else f"以下識別碼未同時出現在 PDF 與 Excel：{miss}", kind="consistency")
    add("EXECUTION_KIND_SHOWN", re.sub(r"\s+", "", str(ids.get("execution_kind_zh") or "")) in pdf_flat
        and re.sub(r"\s+", "", str(ids.get("execution_kind_zh") or "")) in xflat,
        f"兩份檔案都標示執行性質：{ids.get('execution_kind_zh')}（新執行與再匯出分開：此執行第 {ids.get('export_seq')} 次匯出）", kind="consistency")
    if rel.get("state") == "BLOCKED":
        add("GATE_EFFECTIVE_NOT_OVERRIDDEN", "BLOCKED：" in pdf_flat and "歷史核准不覆蓋" in pdf_flat and "BLOCKED：" in xflat,
            "G2 有阻擋議題時，PDF 與 Excel 的目前有效狀態欄顯示 BLOCKED，歷史核准不覆蓋", kind="consistency")
    ms = (model.get("v01010") or {}).get("mandatory_summary")
    if ms:
        add("MANDATORY_LIST_SOURCES", ms["text"][:20] in "".join(cells) and "歷史清單" in pdf_flat and
            (not ms["new"] or "R12動態新增" in pdf_flat) and f"現行{ms['total']}項" in pdf_flat,
            f"強制審查名單顯示來源：歷史 {len(ms['historical'])}＋新增 {len(ms['new'])}＝現行 {ms['total']}", kind="consistency")
    # legacy wording: the old label may appear only as a named legacy label or as the strict state's own glossary line
    def _bad(t: str) -> int:
        n = 0
        for m_ in re.finditer("已驗證解決", t):
            before = t[max(0, m_.start() - 20):m_.start()]
            if not any(k in before for k in ("舊稱「", "舊稱", "VERIFIED_RESOLVED｜", "VERIFIED_RESOLVED|")):
                n += 1
        return n
    add("LEGACY_VERIFIED_LABEL", _bad("\n".join(cells)) == 0 and _bad(pdf_flat) == 0,
        "『已驗證解決』只作為舊稱或嚴格狀態名稱出現，沒有當成目前的已驗證解決計數", kind="consistency")
    add("COVERAGE_RECON_PRESENT", "UR覆蓋狀態對照" in sheets and "附頁R3｜" in pdf_flat,
        "PDF 與 Excel 含 UR 覆蓋狀態對照（現行核准／獨立重算／代理四軌提案／品質檢核分開）", kind="consistency")


def _v0108_checks(model, pdf_path, xlsx_path, add) -> None:
    """0.10.0: both files carry the same identifiers and every approved UR / DR; a simulation or a non-final result is
    labelled as such in both; the current validity is shown next to the historical gate result."""
    from openpyxl import load_workbook
    try:
        import pymupdf as fitz
    except ImportError:  # older PyMuPDF
        import fitz
    gov = model.get("governance") or {}
    wb = load_workbook(xlsx_path, read_only=True, data_only=True)
    sheets = wb.sheetnames
    urs = [r[0] for r in wb["使用者需求UR"].iter_rows(min_row=2, max_col=1, values_only=True) if r and r[0]]
    want_urs = [n["need_id"] for n in model["needs"]]
    add("XLSX_ALL_URS", urs[:len(want_urs)] == want_urs, f"使用者需求UR 分頁列出全部 {len(want_urs)} 項核准 UR（無數量截斷）"
        if urs[:len(want_urs)] == want_urs else f"UR 不一致：Excel {urs[:len(want_urs) + 3]} vs 核准 {want_urs}",
        kind="consistency")
    rd = {r[0]: r[1] for r in wb["說明"].iter_rows(min_row=1, max_row=80, max_col=2, values_only=True) if r and r[0]}
    need = ["Gate有效性", "SOC來源狀態", "獨立驗算", "穩健性分析"] + (
        ["證據稽核", "UR分類理由", "DR轉譯鏈", "關係理由（結構化）"] if model.get("v0108") is not None else [])
    add("XLSX_V0108_SHEETS", all(x in sheets for x in need), f"v0.10.8 工作表：{[x for x in need if x not in sheets] or '齊全'}")
    add("XLSX_VALIDITY_ROW", bool(rd.get("Gate 目前有效性")), "說明頁列出歷史 Gate 結果與目前有效性", kind="consistency")
    if gov.get("simulated"):
        add("XLSX_SIMULATED_LABEL", bool(rd.get("SOC 模擬值")), "說明頁標示 SOC 模擬值", kind="consistency")
    if model["status"] != "FINAL" and model.get("not_final_reasons"):
        add("XLSX_NOT_FINAL_LABEL", bool(rd.get("非正式最終結果")), "說明頁標示非正式最終結果與原因", kind="consistency")
    wb.close()
    doc = fitz.open(str(pdf_path))
    texts = [pg.get_text() for pg in doc]
    doc.close()
    flat = re.sub(r"\s+", "", "".join(texts))
    add("PDF_V0108_PAGE", "目前有效性" in flat, "PDF 含目前有效性／SOC 來源／獨立驗算頁", kind="consistency")
    ids = model["ids"]
    add("PDF_XLSX_SAME_REVISION", (ids.get("revision_id") or "") in flat if ids.get("revision_id") else True,
        f"PDF 與 Excel 使用同一 revision_id（{ids.get('revision_id')}）", kind="consistency")
    if gov.get("simulated"):
        unmarked = [i + 1 for i, t in enumerate(texts) if "SIMULATED" not in t]
        add("PDF_SIMULATED_EVERY_PAGE", not unmarked, "PDF 每頁標示 SIMULATED SOC" if not unmarked else
            f"這些頁沒有 SIMULATED 標示：{unmarked}", kind="consistency")
    if model["status"] != "FINAL":
        add("PDF_NOT_FINAL", "DRAFT" in flat, "PDF 標示 DRAFT（非正式最終結果）", kind="consistency")


# engine 0.19.0 (R3 B7, D01): wording that frames the final method as a design-team choice; an R3 deliverable never
# carries it (the method comes from the researcher's pre-registered ranking policy)
TEAM_FRAMING = ("設計團隊選", "團隊選定", "尚無設計團隊決策", "設計團隊已決策", "設計團隊決策紀錄", "方法決策：見決策紀錄",
                "待設計團隊核准", "設計團隊方法", "待設計團隊選擇方法", "依設計團隊決策")


def workbook_text(xlsx_path) -> tuple[list, str]:
    from openpyxl import load_workbook
    wb = load_workbook(xlsx_path, read_only=True, data_only=True)
    names = wb.sheetnames
    cells = [str(c) for ws in wb.worksheets for r in ws.iter_rows(values_only=True) for c in r if c is not None]
    wb.close()
    return names, "\n".join(names + cells)


def pdf_text(pdf_path) -> str:
    try:
        import pymupdf as fitz
    except ImportError:  # older PyMuPDF
        import fitz
    doc = fitz.open(str(pdf_path))
    try:
        return "\n".join(pg.get_text() for pg in doc)
    finally:
        doc.close()


def r3_findings(data: dict, sheets: list, xtext: str, ptext: str) -> list[tuple[str, bool, str]]:
    """The R3 deliverable checks shared by the complete and the partial / blocked export."""
    from .. import r3_export as rx
    from .xlsx_r3 import SHEETS
    rel = data["release"]
    flat_x, flat_p = re.sub(r"\s+", "", xtext), re.sub(r"\s+", "", ptext)
    label = re.sub(r"\s+", "", rx.ANALYSIS_ZH[rel["analysis_status"]])
    framing = sorted({t for t in TEAM_FRAMING if t in xtext or t in ptext or t in flat_p})
    out = [("R3_SHEETS", all(x in sheets for x in SHEETS), f"R3 工作表：{[x for x in SHEETS if x not in sheets] or '齊全'}"),
           ("R3_RELEASE_BOTH", label in flat_x and label in flat_p, f"兩份檔案都標示發布狀態 {rx.ANALYSIS_ZH[rel['analysis_status']]}"),
           ("R3_NO_TEAM_METHOD_FRAMING", not framing,
            "沒有「設計團隊選擇方法」的敘述（最終方法來自預登錄排序政策）" if not framing else f"仍有：{framing}"),
           ("R3_POLICY_SHOWN", re.sub(r"\s+", "", rx.POLICY_ZH)[:30] in flat_x and "預登錄排序政策" in flat_p,
            "兩份檔案都說明預登錄排序政策（M 主要且最終）"),
           ("R3_NO_AI_RATING_SOURCE", "AI候選（G3已核准）" not in flat_x and "AI候選（G3已核准）" not in flat_p,
            "評分來源沒有標成 AI 候選（R09：只來自使用者共識）")]
    if not rel["ranks_publishable"]:
        out.append(("R3_NO_RANK_WHEN_NOT_COMPLETE", "團隊決策" not in sheets and "三種排序" not in sheets
                    and "排序摘要" not in sheets and re.sub(r"\s+", "", rx.NO_RANK_ZH) in flat_x,
                    "發布狀態不是 complete：沒有排序工作表，並明示名次不公開"))
    return out


def _r3_checks(model, pdf_path, xlsx_path, add) -> None:
    sheets, xtext = workbook_text(xlsx_path)
    for cid, ok, detail in r3_findings(model["r3"], sheets, xtext, pdf_text(pdf_path)):
        add(cid, ok, detail, kind="consistency")
