"""Engine 0.9.4: the researcher's post-run correction of G2 fields, applied by the engine on a new copy of a completed
run (never the source), re-checked and recomputed with the pinned formulas; the registry shows a corrected confirmed
error as resolved and verified while the field's open design hypothesis stays visible; one confirmed error is red in
both files; the proposed release criteria are evaluated but never change the analysis status."""
from __future__ import annotations

import hashlib
import json
import unittest
from pathlib import Path

import openpyxl
import pymupdf

from smpf_mas import integrity as integ, issue_registry as ir, post_run_correction as prc, post_run_review as prr
from smpf_mas import release_criteria, scoring, calc
from smpf_mas.exports.runner import export_run
from smpf_mas.util import read_json

from tests import test_csi_p2  # module import: the base class's own tests are not collected twice

A1 = {"assumption": "使用者會每天開啟", "evidence_ids": [], "status": "needs_evidence"}
A2 = {"assumption": "看見他人進度不會引發比較焦慮", "evidence_ids": ["E001"], "status": "needs_evidence"}


def _mutate(task, out, pk):
    if task == "translate_qfd":
        out["dr_details"][0]["design_assumptions"] = [dict(A1), dict(A2)]
        out["coverage"][0]["status"], out["coverage"][0]["gap"] = "full", None


def _hashes(d: Path) -> dict:
    return {str(p.relative_to(d)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(d.rglob("*")) if p.is_file()}


def _registry(run_dir, review):
    v = integ.ReadOnlyView(run_dir)
    try:
        ic = integ.current_integrity(v, read_json(Path(run_dir) / "run.json"))
        reg = ir.build_registry(v, ic, review)
        return reg, ic, integ.analysis_status(v, ic, reg)
    finally:
        v.close()


def _env(run_dir):
    v = integ.ReadOnlyView(run_dir)
    try:
        ap = v.get("approved/G2")
        return v.get(ap["requirements_ref"]["key"], ap["requirements_ref"]["version"])
    finally:
        v.close()


def _positive_cell(env):
    notes = {(n["requirement_id"], n["need_id"]) for n in env.get("relation_notes") or []}
    for r in env["requirements"]:
        for x in r["relations"]:
            if x.get("strength") and (r["requirement_id"], x["need_id"]) in notes:
                return r["requirement_id"], x["need_id"], x["strength"]
    raise AssertionError("no positive relation with a note in the synthetic run")


def _proposal(env, run_id) -> dict:
    dr = env["dr_details"][0]["requirement_id"]
    nid = env["coverage"][0]["need_id"]
    rid, cell_ur, _ = _positive_cell(env)
    return {
        "schema": prc.SCHEMA, "correction_id": "PRC-TEST-01", "prepared_by": {"role": "claude_code_triage"},
        "base": {"run_id": run_id},
        "operations": [
            {"op_id": "C01", "decision_id": "PRR-D01", "type": "assumption_evidence", "requirement_id": dr,
             "assumption_index": 2, "expect": dict(A2),
             "set": {"assumption": "預設不排名可降低比較焦慮", "evidence_ids": [], "counter_evidence_ids": ["E001"],
                     "status": "needs_evidence", "mitigation_effectiveness": "unverified"},
             "rationale": "E001 是反證"},
            {"op_id": "C02", "decision_id": "PRR-D13", "type": "coverage_status", "need_id": nid,
             "expect": {"status": "full", "gap": None}, "set": {"status": "partial", "gap": "已記錄的缺口（測試）"},
             "disposition": "accepted_limitation", "disposition_basis": "測試：既有接受理由", "rationale": "標示一致"}],
        "relation_candidates": [{"requirement_id": rid, "need_id": cell_ur, "decision_id": "PRR-D09", "basis": "測試",
                                 "reason_if_changed": {str(v): f"測試理由 {v}" for v in (1, 3, 5, 7, 9)}}]}


def _review(dr, base_rev) -> dict:
    plan = {"method": "原型測試", "measure": "自評", "threshold_owner": "設計團隊", "timing": "原型階段"}
    return {
        "schema": prr.SCHEMA, "review_id": "PRR-TEST-02", "prepared_at": "2026-11-19T00:00:00+00:00",
        "prepared_by": {"role": "claude_code_triage", "note": "測試"}, "base": {"revision_id": base_rev},
        "issue_triage": [
            {"match": {"code": "IC_DESIGN_ASSUMPTION_UNCONFIRMED", "subject": dr, "assumption_index": 2},
             "triage": "confirmed_error", "field": f"{dr} 設計假設 #2", "finding": "支持證據其實是反證", "evidence": [],
             "proposed_action": "授權更正", "decision_id": "PRR-D01",
             "correction": {"correction_id": "PRC-TEST-01", "op_id": "C01", "after": {
                 "triage": "design_assumption", "field": f"{dr} 設計假設 #2（緩解成效）", "finding": "緩解成效未驗證",
                 "proposed_action": "原型驗證", "decision_id": "PRR-D02", "verification_plan": plan,
                 "release_criterion": "RC8"}}},
            {"match": {"code": "IC_DESIGN_ASSUMPTION_UNCONFIRMED", "subject": dr, "assumption_index": 1},
             "triage": "design_assumption", "field": f"{dr} 設計假設 #1", "finding": "未驗證", "evidence": [],
             "proposed_action": "原型驗證", "decision_id": "PRR-D02", "verification_plan": plan,
             "release_criterion": "RC8"}],
        "added_items": [], "mandatory_reviews": [], "ur_reassessment": [],
        "decisions": [{"decision_id": d, "issue": d, "evidence": "—", "proposed_action": "—", "ur_dr_impact": "—"}
                      for d in ("PRR-D01", "PRR-D02", "PRR-D09", "PRR-D13")]}


class TPostRunCorrection(test_csi_p2.TestDecisionExport):
    def _setup(self):
        case, run, folder = self.complete(_mutate)
        run.close()
        src = Path(run.run_dir)
        env = _env(src)
        info = read_json(src / "run.json")
        prop = src.parent / "proposal.json"
        prop.write_text(json.dumps(_proposal(env, info["run_id"]), ensure_ascii=False), encoding="utf-8")
        return src, env, info, prop

    def test_preview_writes_nothing_and_numbers_stay(self):
        src, env, info, prop = self._setup()
        before = _hashes(src)
        out = prc.preview(src, prop, ["C01", "C02"])
        self.assertEqual(_hashes(src), before)                                     # read-only
        self.assertEqual(out["recheck"]["decision"], "pass")
        self.assertFalse(out["recheck"]["calculation"]["qfd_changed"])             # evidence moves change no number
        self.assertTrue(out["recheck"]["calculation"]["h_identical"])
        self.assertFalse(any(p.name.endswith("__PRC-20261119-01") for p in src.parent.iterdir()))

    def test_submit_copy_registry_and_export(self):
        src, env, info, prop = self._setup()
        dr = env["dr_details"][0]["requirement_id"]
        review = _review(dr, "REV-TEST")
        (src / prr.FILE_NAME).write_text(json.dumps(review, ensure_ascii=False), encoding="utf-8")
        reg0, _, an0 = _registry(src, prr.load(src))
        self.assertEqual(reg0["open_red"], 1)                                       # before: the confirmed error
        self.assertEqual(an0["analysis_status"], "blocked_diagnostic")
        before = _hashes(src)
        with self.assertRaises(prc.CorrectionError):                                # the drafting assistant cannot decide
            prc.submit(src, prop, ["C01"], [], "c1", "claude_code_triage", "PRC-20261119-01")
        res = prc.submit(src, prop, ["C01", "C02"], [], "r1", "researcher", "PRC-20261119-01")
        self.assertEqual(_hashes(src), before)                                      # the source run is never written
        dest = Path(res["corrected_run_dir"])
        self.assertTrue(dest.name.endswith("__PRC-20261119-01"))
        self.assertEqual(read_json(dest / "run.json")["run_id"], info["run_id"])    # same run, new revision
        v = integ.ReadOnlyView(dest)
        try:
            ap2 = v.get("approved/G2")
            self.assertEqual(ap2["requirements_ref"]["version"], 2)
            self.assertEqual(v.get("approved/G2", 1)["requirements_ref"]["version"], 1)  # earlier approval kept
            new = v.get("stage2/requirements", 2)
            a = new["dr_details"][0]["design_assumptions"][1]
            self.assertEqual((a["evidence_ids"], a["counter_evidence_ids"], a["mitigation_effectiveness"]),
                             ([], ["E001"], "unverified"))
            self.assertEqual(v.get("stage2/requirements", 1)["dr_details"][0]["design_assumptions"][1], A2)
            self.assertEqual(v.get(prc.DECISION_KEY)["reviewer_id"], "r1")
            self.assertEqual(ap2["calc_ref"], v.get("approved/G2", 1)["calc_ref"])   # no number changed: same calc
        finally:
            v.close()
        reg, ic, an = _registry(dest, prr.load(dest))
        self.assertEqual(reg["open_red"], 0)
        self.assertFalse([f for f in ic["findings"] if f["code"].startswith("IC_CALC")])
        fixed = [i for i in reg["items"] if i["code"] == "POST_RUN_CONFIRMED_ERROR"]
        self.assertEqual([(i["status"], i["marker"]) for i in fixed], [("resolved_verified", None)])
        hyp = next(i for i in reg["items"] if i["code"] == "IC_DESIGN_ASSUMPTION_UNCONFIRMED"
                   and i["field_key"] == "assumption:2")
        self.assertEqual((hyp["status"], hyp["marker"], hyp["triage"]["triage"]), ("unresolved", "yellow",
                                                                                   "design_assumption"))
        self.assertNotEqual(an["analysis_status"], "blocked_diagnostic")
        r = export_run(dest)
        self.assertEqual(r["export_check"]["status"], "pass", r["export_check"])
        chk = {c["id"]: c["result"] for c in read_json(r["export_check"]["path"])["checks"]}
        for cid in ("RED_MARKS_CONSISTENT", "HYPOTHESES_VISIBLE", "REPAIR_LABELS"):
            self.assertEqual(chk.get(cid), "pass", cid)
        rec = read_json(dest / "export_checks" / f"export_record_{r['export_id']}.json")
        self.assertIn("post-run correction", rec["kind"])
        self.assertTrue(rec["corrections_verified"])
        wb = openpyxl.load_workbook(r["xlsx"])
        rows = [x for x in wb["事後更正紀錄"].iter_rows(min_row=4, values_only=True) if x and x[0]]
        self.assertEqual({x[1] for x in rows}, {"C01", "C02"})
        self.assertTrue(all(x[-1] == "已驗證" for x in rows))
        listed = {x[0] for x in wb["設計假設驗證計畫"].iter_rows(min_row=4, values_only=True) if x and x[0]}
        self.assertIn(hyp["issue_id"], listed)
        self.assertIn("G4發布準則（提案）", wb.sheetnames)
        with pymupdf.open(r["pdf"]) as doc:
            flat = "\n".join(pg.get_text() for pg in doc)
        self.assertIn("PRC-TEST-01", flat)

    def test_relation_value_recalculates_with_pinned_formulas(self):
        src, env, info, prop = self._setup()
        rid, nid, cur = _positive_cell(env)
        new = 1 if cur != 1 else 3
        with self.assertRaises(prc.CorrectionError):                                # only listed candidates
            prc.submit(src, prop, [], [f"{rid}|UR99={new}"], "r1", "researcher", "PRC-20261119-02")
        res = prc.submit(src, prop, [], [f"{rid}|{nid}={new}"], "r1", "researcher", "PRC-20261119-02")
        self.assertTrue(res["qfd_changed"])
        dest = Path(res["corrected_run_dir"])
        v = integ.ReadOnlyView(dest)
        try:
            c2 = v.get(v.get("approved/G2")["calc_ref"]["key"], v.get("approved/G2")["calc_ref"]["version"])
            k = {r["need_id"]: r["score"] for r in c2["importance_used"]}
            rel = {(x["need_id"], x["requirement_id"]): x["strength"] for x in c2["relations_used"]}
            self.assertEqual(rel[(nid, rid)], new)
            h = scoring.qfd_importance(k, c2["active_requirement_ids"], rel)
            self.assertEqual(h, c2["h"])                                             # pinned formula, same result
            pri = v.get("stage4/prioritization")
            ref = calc.compute_prioritization(c2["q"], v.get("stage3/soc_calc")["s"], pri["integration_weights"])
            self.assertEqual([r["requirement_id"] for r in ref], [r["requirement_id"] for r in pri["requirements"]])
            self.assertEqual(v.get("approved/G4")["prioritization_ref"]["version"], v.latest_version("stage4/prioritization"))
            ic = integ.current_integrity(v, read_json(dest / "run.json"))
            self.assertFalse([f for f in ic["findings"] if f["code"].startswith("IC_CALC")])
        finally:
            v.close()

    def test_refusals(self):
        src, env, info, prop = self._setup()
        doc = json.loads(prop.read_text(encoding="utf-8"))
        doc["operations"][0]["expect"]["status"] = "supported"                       # not the current value
        bad = src.parent / "bad.json"
        bad.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        with self.assertRaises(prc.CorrectionError):
            prc.preview(src, bad, ["C01"])
        doc = json.loads(prop.read_text(encoding="utf-8"))
        doc["operations"][0]["set"]["evidence_ids"] = ["E001", "E002"]               # never adds support
        bad.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        with self.assertRaises(prc.CorrectionError):
            prc.preview(src, bad, ["C01"])
        doc = json.loads(prop.read_text(encoding="utf-8"))
        doc["operations"].append({"op_id": "R1", "decision_id": "X", "type": "relation_strength", "rationale": "x",
                                  "expect": {"strength": 1}, "set": {"strength": 3}})  # values are never pre-filled
        bad.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        with self.assertRaises(prc.CorrectionError):
            prc.load_proposal(bad)
        prc.submit(src, prop, ["C02"], [], "r1", "researcher", "PRC-20261119-03")
        with self.assertRaises(prc.CorrectionError):                                # never overwrites a copy
            prc.submit(src, prop, ["C02"], [], "r1", "researcher", "PRC-20261119-03")


class TRedAndYellowApart(test_csi_p2.TestDecisionExport):
    def test_confirmed_error_red_everywhere_assumption_yellow(self):
        case, run, folder = self.complete(_mutate)
        run.close()
        src = Path(run.run_dir)
        dr = _env(src)["dr_details"][0]["requirement_id"]
        rv = _review(dr, "REV-TEST")
        (src / prr.FILE_NAME).write_text(json.dumps(rv, ensure_ascii=False), encoding="utf-8")
        r = export_run(src)
        self.assertEqual(r["analysis_status"], "blocked_diagnostic")
        self.assertEqual(r["export_check"]["status"], "pass", r["export_check"])
        reg, ic, _ = _registry(src, prr.load(src))
        red = next(i for i in reg["items"] if i["blocking"])
        with pymupdf.open(r["pdf"]) as doc:
            spans = [(s["text"], s["color"]) for pg in doc for b in pg.get_text("dict")["blocks"]
                     for ln in b.get("lines", []) for s in ln["spans"]]
        reds = [t for t, c in spans if (c >> 16) & 255 > 150 and (c >> 8) & 255 < 60]
        self.assertTrue(any("確認錯誤：假設 #2" in t for t in reds))                  # the error part is red
        self.assertTrue(any("未證實假設 #1" in t for t, c in spans if c == 0 or (c >> 16) & 255 < 100))  # not red
        wb = openpyxl.load_workbook(r["xlsx"])
        ws = wb["目前完整性與Gate歷程"]
        row = next(rr for rr in ws.iter_rows(min_row=1) if rr[5].value == red["issue_id"]) if ws.max_column >= 6 else None
        self.assertIsNotNone(row)
        self.assertTrue(str(row[1].value).startswith("紅字"))                         # same class as 議題登錄 and PDF
        self.assertEqual(row[1].font.color.rgb[-6:], "C00000")


def _item(iid, code, status="unresolved", cls="yellow", marker="yellow", triage=None, field_key="entity"):
    return {"issue_id": iid, "code": code, "status": status, "class": cls, "marker": marker, "triage": triage,
            "field_key": field_key, "blocking": cls == "red" and status == "unresolved"}


class TReleaseCriteriaAndReviewRules(unittest.TestCase):
    def test_release_criteria_separate_validity_from_design_validation(self):
        _criteria_case()

    def test_completed_product_validation_needs_evidence(self):
        d = _review("DR01", "REV")
        d["mandatory_reviews"] = [{"review_id": "MR-DR01", "requirement_id": "DR01", "categories": ["privacy"],
                                   "status": "pending", "product_validation": {"status": "completed"}}]
        with self.assertRaises(prr.ReviewFileError):
            prr.validate(d)


def _criteria_case():
    ic = {"findings": [], "counts": {"red": 0, "yellow": 1}}
    plan = {"method": "m", "measure": "x", "threshold_owner": "o", "timing": "t"}
    hyp = _item("H1", "IC_DESIGN_ASSUMPTION_UNCONFIRMED", triage={"triage": "design_assumption", "verification_plan": plan},
                field_key="assumption:1")
    reg = {"items": [hyp], "open_red": 0}
    out = release_criteria.evaluate(ic, reg, None, {"decided": True, "completed": True})
    assert out["binding"] is False and out["would_be_status"] == "complete"     # visible hypothesis does not block
    assert next(c for c in out["criteria"] if c["id"] == "RC8")["status"] == "visible"
    hyp["triage"] = {"triage": "design_assumption"}                              # no verification plan: not enough
    assert release_criteria.evaluate(ic, reg, None, {"decided": True})["would_be_status"] == "partial"
    reg["items"].append(_item("M1", "MANDATORY_REVIEW_PENDING", field_key="mandatory_review"))
    hyp["triage"]["verification_plan"] = plan
    out = release_criteria.evaluate(ic, reg, None, {"decided": True})
    assert out["failed"] == ["RC6"] and out["would_be_status"] == "partial"     # design-risk review still owed
    reg["items"].append(_item("E1", "X", cls="red", marker="red"))
    reg["open_red"] = 1
    assert release_criteria.evaluate(ic, reg, None, {"decided": True})["would_be_status"] == "blocked_diagnostic"
