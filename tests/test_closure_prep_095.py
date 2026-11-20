"""Engine 0.9.5 (closure preparation of REV-016; report layer and review rules only):

* a mandatory review closes only with outcome approved / approved_with_conditions; revise_dr / not_acceptable keep the
  review and the items handed to it open (adopting the proposed release criteria cannot turn a recorded "no" into a pass)
* one category set (researcher decision / mandatory review / prototype validation / accepted limitation) shared by the
  analysis status reasons, the marking sentence of both files and the release-criteria trial
* the decision-table status is computed from recorded decisions, never typed
* the researcher's recorded coverage disposition is shown next to the agent's G2 proposal
* G4-RC-0.2: an item still waiting for a researcher decision never passes as merely 'visible'
"""
from __future__ import annotations

import json
import shutil
import unittest
from pathlib import Path

import openpyxl
import pymupdf

from smpf_mas import integrity as integ, issue_registry as ir, post_run_correction as prc
from smpf_mas import post_run_review as prr, release_criteria
from smpf_mas.exports.decision_pages import issue_mark_summary
from smpf_mas.exports.runner import export_run
from smpf_mas.util import read_json

from tests import test_csi_p2  # module import: the base class's own tests are not collected twice
from tests.test_post_run_review import _mutate, _review

PLAN = {"method": "原型測試", "measure": "自評", "threshold_owner": "設計團隊", "timing": "原型階段"}


def _review_095(dr: str, base_rev: str, mr: dict | None = None) -> dict:
    """No confirmed error: assumption #1 waits for the prototype, #2 for a researcher decision, plus one review-found
    item handed to the mandatory review."""
    d = _review(dr, base_rev)
    d["issue_triage"] = [
        {"match": {"code": "IC_DESIGN_ASSUMPTION_UNCONFIRMED", "subject": dr, "assumption_index": 1},
         "triage": "design_assumption", "field": f"{dr} 設計假設 #1", "finding": "未驗證", "evidence": [],
         "proposed_action": "原型驗證", "decision_id": "PRR-D02", "verification_plan": PLAN, "release_criterion": "RC8"},
        {"match": {"code": "IC_DESIGN_ASSUMPTION_UNCONFIRMED", "subject": dr, "assumption_index": 2},
         "triage": "researcher_decision", "field": f"{dr} 設計假設 #2", "finding": "待決定", "evidence": [],
         "proposed_action": "研究者決定", "decision_id": "PRR-D01", "release_criterion": "RC8"}]
    d["added_items"] = [{"key": "T-TEXT", "code": "PRR_COVERAGE_TEXT_INCONSISTENT", "gate": "G2", "subject": dr,
                         "triage": "researcher_decision", "finding": "兩欄互相矛盾", "decision_id": "PRR-D03",
                         "release_criterion": "RC3", "resolved_by_review": f"MR-{dr}"}]
    if mr:
        d["mandatory_reviews"][0].update(mr)
    return d


class TMandatoryReviewOutcomes(unittest.TestCase):
    def test_outcome_must_be_known_and_conditions_written(self):
        d = _review("DR01", "REV")
        d["mandatory_reviews"][0].update(status="completed", reviewer_id="r1", reviewer_role="researcher",
                                         reviewed_at="2026-11-20", outcome="ok")
        with self.assertRaises(prr.ReviewFileError):
            prr.validate(d)
        d["mandatory_reviews"][0]["outcome"] = "approved_with_conditions"
        with self.assertRaises(prr.ReviewFileError):                             # conditions must be written
            prr.validate(d)
        d["mandatory_reviews"][0]["conditions"] = "預設最小可見"
        prr.validate(d)

    def test_only_closing_outcomes_close(self):
        base = {"status": "completed", "reviewer_id": "r1", "reviewer_role": "researcher", "reviewed_at": "2026-11-20"}
        self.assertTrue(prr.mr_closed({**base, "outcome": "approved"}))
        self.assertTrue(prr.mr_closed({**base, "outcome": "approved_with_conditions"}))
        self.assertFalse(prr.mr_closed({**base, "outcome": "revise_dr"}))
        self.assertFalse(prr.mr_closed({**base, "outcome": "not_acceptable"}))
        self.assertFalse(prr.mr_closed({"status": "pending"}))


class TReleaseCriteria02(unittest.TestCase):
    @staticmethod
    def _item(iid, code, triage=None, status="unresolved", detail=None):
        return {"issue_id": iid, "code": code, "status": status, "class": "yellow", "marker": "yellow",
                "triage": triage, "field_key": "assumption:1", "blocking": False,
                "current_integrity": {"detail": detail or {}}}

    def test_researcher_decision_never_merely_visible(self):
        ic = {"findings": [], "counts": {"red": 0, "yellow": 2}}
        hyp = self._item("H1", "IC_DESIGN_ASSUMPTION_UNCONFIRMED",
                         {"triage": "design_assumption", "verification_plan": PLAN, "release_criterion": "RC8"})
        dec = self._item("H2", "IC_DESIGN_ASSUMPTION_UNCONFIRMED",
                         {"triage": "researcher_decision", "release_criterion": "RC8", "decision_id": "D"})
        out = release_criteria.evaluate(ic, {"items": [hyp, dec], "open_red": 0}, None, {"decided": True})
        rc = {c["id"]: c for c in out["criteria"]}
        self.assertEqual(rc["RC8"]["open_items"], ["H1"])
        self.assertEqual((rc["RC4"]["status"], rc["RC4"]["open_items"]), ("fail", ["H2"]))
        self.assertEqual(out["would_be_status"], "partial")

    def test_counter_evidence_needs_recorded_risk(self):
        ic = {"findings": [], "counts": {"red": 0, "yellow": 1}}
        tri = {"triage": "design_assumption", "verification_plan": PLAN, "release_criterion": "RC8"}
        hyp = self._item("H1", "IC_DESIGN_ASSUMPTION_UNCONFIRMED", tri, detail={"counter_evidence_ids": ["E1"]})
        reg = {"items": [hyp], "open_red": 0}
        self.assertEqual(release_criteria.evaluate(ic, reg, None, {"decided": True})["would_be_status"], "partial")
        hyp["current_integrity"]["detail"].update(risk_ref="negative_impacts:DR01:1", mitigation_effectiveness="unverified")
        self.assertEqual(release_criteria.evaluate(ic, reg, None, {"decided": True})["would_be_status"], "complete")

    def test_blocks_field_follows_adopted_criteria(self):
        """0.9.6: once adopted, an assumption awaiting prototype validation is not shown as blocking the analysis;
        an item still owed to the researcher, or one missing its verification plan, is."""
        ic = {"findings": [], "counts": {"red": 0, "yellow": 3}}
        hyp = self._item("H1", "IC_DESIGN_ASSUMPTION_UNCONFIRMED",
                         {"triage": "design_assumption", "verification_plan": PLAN, "release_criterion": "RC8"})
        dec = self._item("H2", "IC_DESIGN_ASSUMPTION_UNCONFIRMED",
                         {"triage": "researcher_decision", "release_criterion": "RC8", "decision_id": "D"})
        noplan = self._item("H3", "IC_DESIGN_ASSUMPTION_UNCONFIRMED",
                            {"triage": "design_assumption", "release_criterion": "RC8"})
        out = release_criteria.evaluate(ic, {"items": [hyp, dec, noplan], "open_red": 0}, None, {"decided": True})
        self.assertEqual(prr.blocks_text([hyp], out), "是（未解決 → 部分結果）")    # not adopted: current rule
        self.assertEqual(prr.blocks_header(out), "是否阻擋完整結果（現行規則）")
        out["binding"] = True                                                     # as after a recorded adoption
        v = release_criteria.VERSION
        self.assertTrue(prr.blocks_text([hyp], out).startswith(f"否（{v}：RC8 待原型驗證"), prr.blocks_text([hyp], out))
        self.assertTrue(prr.blocks_text([dec], out).startswith(f"是（{v}：RC4"))
        self.assertTrue(prr.blocks_text([noplan], out).startswith(f"是（{v}：RC8 缺驗證計畫"))
        self.assertTrue(prr.blocks_text([hyp, dec], out).startswith("是"))
        red = {**hyp, "issue_id": "R1", "blocking": True}
        self.assertTrue(prr.blocks_text([red], out).startswith("是（確認錯誤"))
        self.assertEqual(prr.blocks_header(out), f"是否阻擋分析完成（{v}）")


class TDecisionStatus(unittest.TestCase):
    def test_status_from_recorded_decisions(self):
        reg = {"items": [
            {"issue_id": "A", "status": "unresolved", "marker": "yellow", "blocking": False,
             "triage": {"triage": "researcher_decision", "decision_id": "D1"}},
            {"issue_id": "B", "status": "unresolved", "marker": "yellow", "blocking": False,
             "triage": {"triage": "design_assumption", "decision_id": "D2"}},
            {"issue_id": "C", "status": "approved_exception", "marker": None, "blocking": False, "triage": None}]}
        review = {"decisions": [{"decision_id": d} for d in ("D1", "D2", "D3", "D4")], "mandatory_reviews": []}
        ops = [{"op_id": "K1", "decision_id": "D1", "verified": True}, {"op_id": "K2", "decision_id": "D2", "verified": True},
               {"op_id": "K3", "decision_id": "D3", "verified": True}]
        rows = {r["decision_id"]: r for r in prr.decision_rows(review, reg, ops)}
        self.assertEqual(rows["D1"]["status"], "partly_decided")                 # a decision is still owed on A
        self.assertEqual(rows["D2"]["status"], "decided")                        # only prototype validation is left
        self.assertEqual(rows["D2"]["prototype_ids"], ["B"])
        self.assertEqual(rows["D3"]["status"], "decided")
        self.assertEqual(rows["D4"]["status"], "open")                           # nothing recorded
        self.assertIn("已決定 2、部分決定 1、待決定 1", prr.decision_status_text(list(rows.values())))


class TCategoriesAndExport(test_csi_p2.TestDecisionExport):
    def _copy(self, mr=None):
        case, run, folder = self.complete(_mutate)
        run.close()
        orig = Path(run.run_dir)
        v = integ.ReadOnlyView(orig)
        try:
            ic = integ.current_integrity(v, read_json(orig / "run.json"))
        finally:
            v.close()
        dr = next(f["subject"] for f in ic["findings"] if f["code"] == "IC_DESIGN_ASSUMPTION_UNCONFIRMED")
        copy = orig.parent / (orig.name + "__CP")
        shutil.copytree(orig, copy)
        (copy / prr.FILE_NAME).write_text(json.dumps(_review_095(dr, "REV-X", mr), ensure_ascii=False), encoding="utf-8")
        return copy, dr

    def _registry(self, run_dir):
        v = integ.ReadOnlyView(run_dir)
        try:
            ic = integ.current_integrity(v, read_json(Path(run_dir) / "run.json"))
            reg = ir.build_registry(v, ic, prr.load(run_dir))
            return reg, ic, integ.analysis_status(v, ic, reg) if hasattr(integ, "analysis_status") else None
        finally:
            v.close()

    # ------------------------------------------------------------------ 0.9.5: decisions and reviews only via submit
    def _env(self, run_dir):
        v = integ.ReadOnlyView(run_dir)
        try:
            ap = v.get("approved/G2")
            return v.get(ap["requirements_ref"]["key"], ap["requirements_ref"]["version"])
        finally:
            v.close()

    def _decisions(self, copy, dr):
        """The researcher's recorded decisions: adopt G4-RC-0.2 with the full specification register, and the choice
        that lets assumption #2 move to prototype validation once the review has passed."""
        rv = json.loads((copy / prr.FILE_NAME).read_text(encoding="utf-8"))
        rv["review_id"] = "PRR-TEST-03"
        t = next(x for x in rv["issue_triage"] if x["match"].get("assumption_index") == 2)
        t["conditional"] = [{"requires": [{"decision_id": "PRR-D01", "option": "CPX"}, {"review_passed": f"MR-{dr}"}],
                             "after": {"triage": "design_assumption", "verification_plan": PLAN,
                                       "release_criterion": "RC8"}}]
        rvf = copy.parent / "rv03.json"
        rvf.write_text(json.dumps(rv, ensure_ascii=False), encoding="utf-8")
        specs = prc.design_team_specs(self._env(copy))
        prop = {"schema": prc.SCHEMA, "correction_id": "PRC-TEST-0120", "prepared_by": {"role": "claude_code_triage"},
                "base": {"run_id": read_json(copy / "run.json")["run_id"]}, "operations": [
                    {"op_id": "D14", "type": "decision_record", "decision_id": "PRR-D14", "option": "A",
                     "statement": "採用", "rationale": "測試", "adopt": release_criteria.VERSION,
                     "spec_register": [{"requirement_id": x["requirement_id"], "item": x["item"],
                                        "decision_maker": "設計團隊", "timing": "before_prototype_build"} for x in specs]},
                    {"op_id": "D01", "type": "decision_record", "decision_id": "PRR-D01", "option": "CPX",
                     "statement": "假設 #2 在覆核通過後改列待原型驗證", "rationale": "測試"}]}
        pf = copy.parent / "prop0120.json"
        pf.write_text(json.dumps(prop, ensure_ascii=False), encoding="utf-8")
        res = prc.submit(copy, pf, ["D14", "D01"], [], "r1", "researcher", "PRC-20261120-01", review_file=rvf)
        return Path(res["corrected_run_dir"])

    def _form(self, where, dr, conds=None, **extra):
        op = {"op_id": f"MR-{dr}", "type": "mandatory_review_result", "decision_id": "PRR-D03", "review_id": f"MR-{dr}",
              "requirement_id": dr, "categories": ["privacy"], "rationale": "已依覆核問題逐項審閱設計規格",
              "set": {"conditions": conds or [], "spec_resolutions": [], "notes": ""}, **extra}
        f = where.parent / f"form_{len(list(where.parent.glob('form_*')))}.json"
        f.write_text(json.dumps({"schema": prc.SCHEMA, "correction_id": f"MRR-{dr}", "base": {"form": "test"},
                                 "prepared_by": {"role": "claude_code_triage"}, "operations": [op]},
                                ensure_ascii=False), encoding="utf-8")
        return f

    def _state(self, run_dir):
        v = integ.ReadOnlyView(run_dir)
        try:
            review = prr.load(run_dir)
            ic = integ.current_integrity(v, read_json(Path(run_dir) / "run.json"))
            reg = ir.build_registry(v, ic, review)
            an = integ.analysis_status(v, ic, reg, review)
            rc = release_criteria.evaluate(ic, reg, review, an, release_criteria.context_from_view(v, review))
            return reg, an, {c["id"]: c for c in rc["criteria"]}, rc
        finally:
            v.close()

    def test_review_completed_only_in_the_file_is_not_a_review(self):
        copy, dr = self._copy({"status": "completed", "reviewer_id": "r1", "reviewer_role": "researcher",
                               "reviewed_at": "2026-11-20", "outcome": "approved"})
        reg, an, rc, _ = self._state(copy)
        mr = next(i for i in reg["items"] if i["code"] == "MANDATORY_REVIEW_PENDING")
        handed = next(i for i in reg["items"] if i["code"] == "PRR_COVERAGE_TEXT_INCONSISTENT")
        self.assertEqual((mr["status"], handed["status"]), ("unresolved", "unresolved"))
        self.assertIn("SUBMITTED", mr["status_reason"])
        self.assertEqual(an["rule"], "current")                                  # nothing adopted through submission

    def test_submission_path_independence_revise_and_pass(self):
        copy, dr = self._copy()
        d1 = self._decisions(copy, dr)
        reg, an, rc, full0 = self._state(d1)
        self.assertEqual(an["rule"], release_criteria.VERSION)                   # adopted through the recorded decision
        self.assertEqual(rc["RC6"]["status"], "fail")
        h2 = next(i for i in reg["items"] if i["code"] == "IC_DESIGN_ASSUMPTION_UNCONFIRMED"
                  and ((i.get("current_integrity") or {}).get("detail") or {}).get("assumption_index") == 2)
        self.assertIn(h2["issue_id"], rc["RC4"]["open_items"])                   # still owed: review not passed yet
        # 0.9.6: the field says what it waits for (the researcher has decided; the review has not passed)
        self.assertEqual(h2["triage"].get("waiting_on_review"), [f"MR-{dr}"])
        self.assertIn(f"待 MR-{dr} 通過後改列待原型驗證", prr.blocks_text([h2], full0))
        conds = [{"id": "C1", "text": "預設最小可見", "owner": "設計團隊", "due": "before_prototype_build"}]
        # the researcher who submitted the decisions is not an independent reviewer
        same = Path(prc.submit(d1, self._form(d1, dr), [f"MR-{dr}"], [], "r1", "researcher", "PRC-20261120-02",
                               review_outcomes=[f"MR-{dr}=approved"])["corrected_run_dir"])
        self.assertIn(f"MR-{dr}:NOT_INDEPENDENT", self._state(same)[2]["RC6"]["open_items"])
        # a recorded 'revise_dr' keeps the review and the item handed to it open
        rev = Path(prc.submit(d1, self._form(d1, dr, conds), [f"MR-{dr}"], [], "rv2", "privacy_reviewer",
                              "PRC-20261120-03", review_outcomes=[f"MR-{dr}=revise_dr"])["corrected_run_dir"])
        reg, an, rc, _ = self._state(rev)
        mr = next(i for i in reg["items"] if i["code"] == "MANDATORY_REVIEW_PENDING")
        handed = next(i for i in reg["items"] if i["code"] == "PRR_COVERAGE_TEXT_INCONSISTENT")
        self.assertEqual((mr["status"], handed["status"]), ("unresolved", "unresolved"))
        self.assertIn("revise_dr", mr["status_reason"])
        self.assertEqual(rc["RC6"]["status"], "fail")
        # an independent pass with a condition: review and handed item closed, #2 moves to prototype validation,
        # the condition is tracked (L5)
        ok = Path(prc.submit(d1, self._form(d1, dr, conds), [f"MR-{dr}"], [], "rv2", "privacy_reviewer",
                             "PRC-20261120-04", review_outcomes=[f"MR-{dr}=approved_with_conditions"])["corrected_run_dir"])
        reg, an, rc, full = self._state(ok)
        mr = next(i for i in reg["items"] if i["code"] == "MANDATORY_REVIEW_PENDING")
        handed = next(i for i in reg["items"] if i["code"] == "PRR_COVERAGE_TEXT_INCONSISTENT")
        h2 = next(i for i in reg["items"] if i["issue_id"] == h2["issue_id"])
        self.assertEqual((mr["status"], handed["status"]), ("approved_exception", "approved_exception"))
        self.assertEqual((h2["status"], h2["triage"]["triage"]), ("unresolved", "design_assumption"))
        self.assertEqual(rc["RC6"]["status"], "pass")
        self.assertEqual((rc["RC10"]["status"], rc["RC10"]["open_count"]), ("visible", 1))
        self.assertNotIn(h2["issue_id"], rc["RC4"]["open_items"])
        self.assertEqual(an["analysis_status"], full["would_be_status"])        # the adopted criteria decide
        r = export_run(ok)
        self.assertEqual(r["export_check"]["status"], "pass", r["export_check"])
        wb = openpyxl.load_workbook(r["xlsx"])
        self.assertIn("待定規格登錄", wb.sheetnames)
        self.assertIn("覆核條件追蹤", wb.sheetnames)
        self.assertIn(f"MR-{dr}", [c.value for c in wb["覆核條件追蹤"]["B"]])
        # 0.9.6: the adopted criteria decide the "blocks" field; #2 now waits for the prototype and is not blocking
        head = prr.blocks_header(full)
        hcols = [c.value for c in wb["設計假設驗證計畫"][3]]
        hs = {x[0]: x for x in wb["設計假設驗證計畫"].iter_rows(min_row=4, values_only=True) if x and x[0]}
        self.assertTrue(hs[h2["issue_id"]][hcols.index(head)].startswith(f"否（{release_criteria.VERSION}：RC8"))
        checks = json.loads(Path(r["export_check"]["path"]).read_text(encoding="utf-8"))["checks"]
        self.assertEqual(next(c for c in checks if c["id"] == "BLOCKS_FOLLOW_RULE")["result"], "pass")
        self.assertIn("G4發布準則（已採用）", wb.sheetnames)
        with pymupdf.open(r["pdf"]) as doc:
            flat = "".join(pg.get_text() for pg in doc).replace("\n", "")
        self.assertIn("預設最小可見", flat)
        self.assertIn("C 正式研究評估", flat)

    def test_review_form_rules(self):
        copy, dr = self._copy()
        d1 = self._decisions(copy, dr)
        bad = self._form(d1, dr, outcome="approved")                              # never pre-filled
        with self.assertRaises(prc.CorrectionError):
            prc.preview(d1, bad, [f"MR-{dr}"], review_outcomes=[f"MR-{dr}=approved"])
        with self.assertRaises(prc.CorrectionError):                              # the outcome must be given
            prc.preview(d1, self._form(d1, dr), [f"MR-{dr}"])
        safety = self._form(d1, dr, [{"id": "C1", "text": "x", "owner": "o", "due": "during_prototype"}],
                            categories=["safety"])
        with self.assertRaises(prc.CorrectionError):                              # safety conditions are due early
            prc.preview(d1, safety, [f"MR-{dr}"], review_outcomes=[f"MR-{dr}=approved_with_conditions"])

    def test_one_category_set_in_registry_status_and_both_files(self):
        copy, dr = self._copy()
        reg, ic, _ = self._registry(copy)
        cat = reg["categories"]
        open_sum = sum(len(cat[k]) for k in ("confirmed_error", "researcher_decision", "mandatory_review",
                                             "design_assumption", "unclassified"))
        self.assertEqual(open_sum, reg["open_yellow"] + reg["open_red"])
        self.assertEqual((len(cat["researcher_decision"]), len(cat["mandatory_review"]), len(cat["design_assumption"])),
                         (2, 1, 1))
        r = export_run(copy)
        self.assertEqual(r["export_check"]["status"], "pass", r["export_check"])
        summary = issue_mark_summary(ic, reg)[0]
        self.assertIn("待研究者決定 2、強制覆核待完成 1、待原型驗證（未證實設計假設） 1", summary)
        with pymupdf.open(r["pdf"]) as doc:
            flat = "".join(pg.get_text() for pg in doc).replace("\n", "")
        self.assertIn("待原型驗證（未證實設計假設） 1", flat)
        self.assertIn("研究者決策表 3 列", flat)
        self.assertNotIn("事後分類（未解決或連到待決事項）", flat)
        wb = openpyxl.load_workbook(r["xlsx"])
        self.assertIn(summary, [c.value for c in wb["說明"]["B"]])
        heads = [c.value for c in wb["研究者決策表"][3]]
        self.assertIn("決定狀態（依已記錄的決定）", heads)
        self.assertIn("已核准處置（研究者）", [c.value for c in wb["UR覆蓋"][1]])
        reasons = "".join(r_[1].value or "" for r_ in wb["結果狀態"].iter_rows() if r_[0].value and "部分結果原因" in r_[0].value)
        self.assertIn("待研究者決定 2", reasons)                                  # same numbers as the summary
        rc = {c["id"]: c for c in release_criteria.evaluate(ic, reg, prr.load(copy), {"decided": True})["criteria"]}
        self.assertEqual(rc["RC8"]["open_count"], len(cat["design_assumption"]))


if __name__ == "__main__":
    unittest.main()
