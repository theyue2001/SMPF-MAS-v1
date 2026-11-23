"""Diagnostic export for a run that stopped at a gate (engine 0.9.0, RD-QF-20261119 Phase 5 / 7).

When the run has not reached a gate-approved prioritization, the two deliverables cannot be produced. Instead the
system writes SMPF_Quality_House_DIAGNOSTIC.pdf and SMPF_Results_DIAGNOSTIC.xlsx: what exists so far (URs,
candidates, DRs if any), the shared issue registry with the same red / yellow markers, the historical gate record
next to the current integrity status, and the open human decisions with their allowed options. Every page and the
first sheet say "diagnostic result - not a complete result". Nothing is computed beyond the stored values, nothing is
decided.
"""
from __future__ import annotations

import hashlib
from collections import Counter
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font
from reportlab.lib.pagesizes import A3, landscape

from .. import ENGINE_VERSION, METHOD_VERSION, integrity as integ, issue_registry, scoring, versioning
from ..util import now_iso, read_json
from .annotate import RED_FONT, annotate_workbook, integrity_sheet, registry_sheet
from . import identifiers as _ident
from .model import CATEGORY_ZH, LEVEL_ZH, manual_label
from .pdf import Painter, register_fonts
from .xlsx import _header, _row, _widths

BANNER = "診斷結果｜Run 停在 Gate 等待人工決定，不是完整結果，不可作為設計決策依據"


def _model(v, run_dir: Path) -> dict:
    info = read_json(run_dir / "run.json")
    meta = v.get("input/case_meta") or {}
    ic = integ.current_integrity(v, info)
    from .. import attribution_audit  # 0.10.0: verified quote-attribution corrections (history kept)
    reg = issue_registry.build_registry(v, ic, attribution=attribution_audit.audit(v, info))
    an = integ.analysis_status(v, ic, reg)
    rev = versioning.revision_info(v, info["run_id"])
    st = v.get("workflow/state") or {}
    basis = integ.state_basis(v)
    env1, env2 = basis["env1"] or {}, basis["env2"] or {}
    reqs = v.get("human/requests") or {}
    open_reqs = [reqs[r] for r in st.get("open_requests") or [] if r in reqs]
    ids = {"case_id": info["case_id"], "run_id": info["run_id"], "condition": info["condition_id"],
           "method_version": METHOD_VERSION, "scoring_sha256": scoring.PINNED_SHA256, "engine_version": ENGINE_VERSION,
           "decision_id": None, "decision_version": None, "revision_id": rev["revision_id"],
           "export_id": versioning.new_export_id(), "generated_at": now_iso(), "input_hash": info.get("input_hash"),
           "manual_label": manual_label(info.get("config")), "execution_label": Path(run_dir).resolve().name}
    _ident.enrich(ids, info, run_dir)  # Round 6B (E): the same identifiers as every other export
    return {
        "status": "DRAFT", "layout": "diagnostic", "dev_test": False,
        "ids": ids,
        "case": {"title": meta.get("title"), "case_type": meta.get("case_type")},
        "integrity": ic, "registry": reg, "analysis": an, "markers": issue_registry.markers_by_subject(reg, include_fields=True),
        "state": {"phase": st.get("phase"), "status": st.get("status"), "gate_attempts": st.get("gate_attempts")},
        "open_requests": open_reqs, "env1": env1, "env1_basis": basis["env1_basis"], "env2": env2,
        "evidence": v.get("input/evidence") or [], "config": info.get("config") or {}}


def _cell(m, subject, value=None):
    mk = m["markers"].get(subject)
    v = subject if value is None else value
    return {"v": v, "mark": mk["class"]} if mk else v


def _pdf(m: dict, path: Path) -> dict:
    font, bold = register_fonts()
    p = Painter(path, landscape(A3), m, font, bold)
    an, ic, reg = m["analysis"], m["integrity"], m["registry"]
    W = p.W
    # 1 diagnosis summary
    p._title = "診斷摘要"
    p.frame(p._title)
    p.text(24, p.H - 66, BANNER, size=11, bold=True, color=(0.75, 0.1, 0.1))
    st = m["state"]
    rows = [["分析狀態", {"v": an["label_zh"], "mark": "red"}],
            ["Run 位置", f"{st['phase']}／{st['status']}｜Gate 檢核次數 " +
             "、".join(f"{g} {n}" for g, n in (st.get("gate_attempts") or {}).items())],
            ["封鎖原因", "；".join(an["blocked_reasons"]) or "無"],
            ["歷史 Gate", "；".join(f"{h['gate']} {'通過' if h['passed'] else '未通過'}（{h['attempts']} 次，最後 "
                                    f"{h['last_decision'] or '—'}）" for h in ic["historical_gates"])],
            ["目前完整性", f"{integ.STATUS_ZH[ic['status']]}｜紅字 {ic['counts']['red']}、黃底 {ic['counts']['yellow']}"],
            ["議題狀態", "｜".join(f"{reg['definitions']['statuses'][s]} {reg['counts'][s]}" for s in reg["counts"])],
            ["版本", _ident.text(m["ids"])]]
    y = p.table(24, p.H - 80, [180, W - 48 - 180], ["項目", "內容"], rows, p._title, size=9) - 10
    for r in m["open_requests"]:
        iss = [i for i in r.get("issues") or [] if i.get("resolution") == "open"]
        by = Counter(i["code"] for i in iss)
        rows = [["請求", f"{r['request_id']}（{r['gate_id']} 第 {r.get('gate_attempt')} 次檢核）"],
                ["允許的決定", "、".join(r.get("allowed_decisions") or [])],
                ["待處理議題", f"{len(iss)} 項：" + "、".join(f"{c} {n}" for c, n in by.most_common())],
                ["整批審查建議", "先用 issue-groups／decision package 依 UR／DR／共用證據分組，一次決定；每項 UR 至多局部修訂一次，"
                             "修訂會觸發同一 Gate 重檢。系統不代為決定。"]]
        y = p.table(24, y, [180, W - 48 - 180], ["待人工決定", "內容"], rows, p._title, size=8.5) - 10
    red = [it for it in reg["items"] if it["blocking"]]
    if red:
        y = p.table(24, y, [120, 90, 200, W - 48 - 410], ["關鍵議題（紅字）", "對象", "代碼", "說明"],
                    [[{"v": it["issue_id"], "mark": "red"}, {"v": it["subject"], "mark": "red"}, it["code"],
                      it["problem"][:160]] for it in red[:20]], p._title, size=7.5) - 10
    # 2 user needs so far
    env1 = m["env1"]
    if env1.get("needs"):
        p._title = f"使用者需求 UR（{'G1 已核准' if m['env1_basis'] == 'approved' else '提案，尚未通過 G1'}）"
        p.frame(p._title)
        det = {d.get("need_id"): d for d in env1.get("ur_details") or [] if isinstance(d, dict)}
        rows = []
        for n in env1["needs"]:
            nid = n["need_id"]
            mk = m["markers"].get(nid)
            rows.append([_cell(m, nid), _cell(m, nid, (n.get("text") or "")[:110]),
                         f"{LEVEL_ZH.get(n.get('experience_level'), n.get('experience_level'))}／"
                         f"{CATEGORY_ZH.get(n.get('design_category'), n.get('design_category'))}",
                         (det.get(nid) or {}).get("support_type") or "—", len(n.get("evidence_ids") or []),
                         n.get("status"), "、".join(mk["issues"][:3]) + ("…" if mk and len(mk["issues"]) > 3 else "") if mk else "—"])
        p.table(24, p.H - 62, [50, W - 48 - 50 - 110 - 70 - 50 - 80 - 220, 110, 70, 50, 80, 220],
                ["UR", "需求（節錄）", "分類", "支持類型", "證據數", "狀態", "議題編號"], rows, p._title, size=7.5)
    # 3 design requirements so far
    env2 = m["env2"]
    if env2.get("requirements"):
        p._title = "設計要求 DR（尚未通過全部 Gate）"
        p.frame(p._title)
        rows = [[_cell(m, r["requirement_id"]), _cell(m, r["requirement_id"], (r.get("requirement_text") or "")[:140]),
                 ", ".join(r.get("linked_need_ids") or []), r.get("status")] for r in env2["requirements"]]
        p.table(24, p.H - 62, [60, W - 48 - 60 - 200 - 90, 200, 90], ["DR", "設計要求（節錄）", "連結 UR", "狀態"], rows,
                p._title, size=7.5)
    # 4 unresolved registry items (the full registry is in the workbook)
    p._title = "未解決議題（摘要；完整登錄見 Excel「議題登錄」）"
    p.frame(p._title)
    un = [it for it in reg["items"] if it["status"] == "unresolved"]
    rows = [[{"v": it["issue_id"], "mark": it["marker"]} if it["marker"] else it["issue_id"], it["gate"], it["subject"],
             it["code"], it["class_zh"], it["problem"][:120]] for it in un[:60]]
    if len(un) > 60:
        rows.append(["…", "", "", "", "", f"另 {len(un) - 60} 項"])
    p.table(24, p.H - 62, [120, 40, 110, 230, 110, W - 48 - 610], ["議題ID", "Gate", "對象", "代碼", "類別", "問題"],
            rows or [["—", "", "", "", "", "無未解決議題"]], p._title, size=7)
    p.c.save()
    return {"pages": p.page, "page_size": "A3 landscape", "font": font}


def _xlsx(m: dict, path: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "說明"
    ws["A1"] = "SMPF_Results_DIAGNOSTIC.xlsx — 診斷輸出（Run 停在 Gate）"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = BANNER
    ws["A2"].font = RED_FONT
    an, ids = m["analysis"], m["ids"]
    rows = [("分析狀態", an["label_zh"]), ("封鎖原因", "；".join(an["blocked_reasons"]) or "無"),
            ("case_id", ids["case_id"]), ("run_id", ids["run_id"]), ("revision_id", ids["revision_id"]),
            ("export_id", ids["export_id"]), ("Run 位置", f"{m['state']['phase']}／{m['state']['status']}"),
            ("引擎版本", ids["engine_version"]), ("方法版本", ids["method_version"]),
            ("手冊版本", ids.get("manual_label") or "—"), ("執行標籤", ids.get("execution_label") or "—"),
            ("執行性質", ids.get("execution_kind_zh") or "—"), ("此執行第幾次匯出", ids.get("export_seq") or "—"),
            ("計算模組 SHA-256", ids["scoring_sha256"]), ("評估模式", ids.get("mode_zh") or ids.get("mode") or "—"),
            ("產生時間", ids["generated_at"]),
            ("標記說明", "紅字＝確認錯誤；亮黃底＝需要覆核；其餘無標記。與 PDF 使用同一份議題登錄。"),
            ("性質", "開發試行；不是實證驗證，也不是完整結果。")]
    for i, (k, v) in enumerate(rows, 4):
        _row(ws, i, [k, v])
    _widths(ws, [20, 100])
    env1 = m["env1"]
    if env1.get("needs"):
        s = wb.create_sheet("使用者需求UR")
        det = {d.get("need_id"): d for d in env1.get("ur_details") or [] if isinstance(d, dict)}
        _header(s, 1, ["UR", "需求", "經驗層級", "設計類別", "支持類型", "支持說明", "Evidence ID", "狀態", "歧義說明"])
        for i, n in enumerate(env1["needs"], 2):
            d = det.get(n["need_id"]) or {}
            _row(s, i, [n["need_id"], n.get("text"), LEVEL_ZH.get(n.get("experience_level")),
                        CATEGORY_ZH.get(n.get("design_category")), d.get("support_type"), d.get("support_note"),
                        ", ".join(n.get("evidence_ids") or []), n.get("status"), n.get("ambiguity_note")])
        _widths(s, [8, 60, 10, 10, 10, 50, 40, 12, 40])
    if env1.get("candidate_needs"):
        s = wb.create_sheet("候選UR對照")
        _header(s, 1, ["候選", "內容", "處置", "對應 UR", "Evidence ID", "理由"])
        for i, c in enumerate(env1["candidate_needs"], 2):
            _row(s, i, [c.get("candidate_id"), c.get("text"), c.get("disposition"), ", ".join(c.get("formal_need_ids") or []),
                        ", ".join(c.get("evidence_ids") or []), c.get("reason")])
        _widths(s, [8, 60, 14, 16, 40, 60])
    env2 = m["env2"]
    if env2.get("requirements"):
        s = wb.create_sheet("設計要求DR")
        _header(s, 1, ["DR", "設計要求", "連結 UR", "Evidence ID", "狀態"])
        for i, r in enumerate(env2["requirements"], 2):
            _row(s, i, [r["requirement_id"], r.get("requirement_text"), ", ".join(r.get("linked_need_ids") or []),
                        ", ".join(r.get("evidence_ids") or []), r.get("status")])
        _widths(s, [8, 70, 30, 40, 12])
    s = wb.create_sheet("待人工決定")
    _header(s, 1, ["請求", "Gate", "檢核次數", "允許的決定", "議題ID（引擎）", "代碼", "對象", "嚴重度", "可否接受", "訊息"])
    r = 2
    for req in m["open_requests"]:
        for i in req.get("issues") or []:
            if i.get("resolution") != "open":
                continue
            _row(s, r, [req["request_id"], req["gate_id"], req.get("gate_attempt"), "、".join(req.get("allowed_decisions") or []),
                        i["issue_id"], i["code"], i["subject"], i["severity"], "可" if i["waivable"] else "不可", i["message"]])
            r += 1
    _widths(s, [30, 6, 8, 40, 18, 34, 18, 10, 8, 90])
    locs = annotate_workbook(wb, m)
    registry_sheet(wb, m, _header, _row, _widths, locs)
    integrity_sheet(wb, m, _header, _row, _widths)
    wb.properties.title = f"SMPF_Results_DIAGNOSTIC {ids['case_id']} {ids['run_id']}"
    wb.properties.subject = an["label_zh"]
    wb.save(path)


def export_diagnostic(ctx, run_dir, out_dir=None) -> dict:
    run_dir = Path(run_dir)
    v = ctx.memory.view("human")
    m = _model(v, run_dir)
    out = Path(out_dir) if out_dir else run_dir / "exports"
    out.mkdir(parents=True, exist_ok=True)
    pdf_path, xlsx_path = out / "SMPF_Quality_House_DIAGNOSTIC.pdf", out / "SMPF_Results_DIAGNOSTIC.xlsx"
    info = _pdf(m, pdf_path)
    _xlsx(m, xlsx_path)
    ids, reg = m["ids"], m["registry"]
    sha = {pdf_path.name: hashlib.sha256(pdf_path.read_bytes()).hexdigest(),
           xlsx_path.name: hashlib.sha256(xlsx_path.read_bytes()).hexdigest()}
    rec = {"run_id": ids["run_id"], "revision_id": ids["revision_id"], "export_id": ids["export_id"],
           "kind": "diagnostic export of a run stopped at a gate (not a complete result, not a new analysis)",
           "analysis_status": m["analysis"]["analysis_status"], "integrity_status": m["integrity"]["status"],
           "files": sha, "issue_counts": reg["counts"], "open_red": reg["open_red"], "generated_at": ids["generated_at"],
           "engine_version": ids["engine_version"]}
    (run_dir / "export_checks").mkdir(exist_ok=True)
    versioning.export_record(run_dir / "export_checks" / f"export_record_{ids['export_id']}.json", rec)
    ctx.log.event("export", status="DIAGNOSTIC", output_hash=sha[pdf_path.name],
                  details={k: x for k, x in rec.items() if k != "files"})
    return {"status": "DIAGNOSTIC", "pdf": str(pdf_path), "xlsx": str(xlsx_path), **info, **rec, "sha256": sha}
