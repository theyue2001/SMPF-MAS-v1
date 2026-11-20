"""Engine 0.9.3 report layer: one registry item per design assumption, field-level markers, one exclusion row per
removed UR, drafting notes shown in their effective state, the ledger sheet derived from the registry, and the
post-run review file (classification, pending mandatory review records, decision table) applied to a copy of a run
as a new revision without changing the run's record."""
from __future__ import annotations

import hashlib
import json
import shutil
import unittest
from pathlib import Path

import openpyxl
import pymupdf

from smpf_mas import integrity as integ, issue_registry as ir, post_run_review as prr, reporting_text, versioning
from smpf_mas.exports.decision_pages import REVIEW_TITLE
from smpf_mas.exports.model import _g1_adjudication_removals
from smpf_mas.exports.runner import export_run
from smpf_mas.util import read_json

from tests import test_csi_p2  # module import: the base class's own tests are not collected twice
from tests.test_qf_regression import FakeView

TWO_ASSUMPTIONS = [{"assumption": "使用者會每天開啟", "evidence_ids": [], "status": "needs_evidence"},
                   {"assumption": "使用者願意分享進度", "evidence_ids": [], "status": "partly_supported"}]


def _mutate(task, out, pk):
    if task == "translate_qfd":
        out["dr_details"][0]["design_assumptions"] = [dict(a) for a in TWO_ASSUMPTIONS]


def _hashes(d: Path) -> dict:
    return {str(p.relative_to(d)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(d.rglob("*")) if p.is_file()}


def _review(dr: str, base_rev: str) -> dict:
    return {
        "schema": prr.SCHEMA, "review_id": "PRR-TEST-01", "prepared_at": "2026-11-19T00:00:00+00:00",
        "prepared_by": {"role": "claude_code_triage", "note": "測試用事後審查"}, "base": {"revision_id": base_rev},
        "issue_triage": [
            {"match": {"code": "IC_DESIGN_ASSUMPTION_UNCONFIRMED", "subject": dr, "assumption_index": 2},
             "triage": "confirmed_error", "field": f"{dr} 設計假設 #2", "finding": "引用的證據是反證", "evidence": [],
             "proposed_action": "授權局部更正", "decision_id": "PRR-D01"},
            {"match": {"code": "IC_DESIGN_ASSUMPTION_UNCONFIRMED", "subject": dr, "assumption_index": 1},
             "triage": "design_assumption", "field": f"{dr} 設計假設 #1", "finding": "未驗證", "evidence": [],
             "proposed_action": "原型驗證", "decision_id": "PRR-D02"}],
        "added_items": [],
        "mandatory_reviews": [{"review_id": f"MR-{dr}", "requirement_id": dr, "categories": ["privacy"],
                               "status": "pending", "decision_id": "PRR-D03", "risks_on_record": ["測試風險"],
                               "open_items": [], "review_questions": ["誰可看見？"], "evidence_ids": []}],
        "ur_reassessment": [],
        "decisions": [{"decision_id": "PRR-D01", "issue": "確認錯誤", "evidence": "—", "proposed_action": "更正",
                       "ur_dr_impact": "數值不變"},
                      {"decision_id": "PRR-D02", "issue": "未證實假設", "evidence": "—", "proposed_action": "驗證",
                       "ur_dr_impact": "無"},
                      {"decision_id": "PRR-D03", "issue": "強制覆核", "evidence": "—", "proposed_action": "覆核",
                       "ur_dr_impact": "無"}]}


class TAssumptionsAndReview(test_csi_p2.TestDecisionExport):
    def _registry(self, run_dir, review=None):
        v = integ.ReadOnlyView(run_dir)
        try:
            ic = integ.current_integrity(v, read_json(Path(run_dir) / "run.json"))
            return ir.build_registry(v, ic, review), ic, versioning.revision_info(v, "x", review)
        finally:
            v.close()

    def test_two_assumptions_of_one_dr_are_two_items(self):
        case, run, folder = self.complete(_mutate)
        run.close()
        reg, ic, _ = self._registry(run.run_dir)
        found = [f for f in ic["findings"] if f["code"] == "IC_DESIGN_ASSUMPTION_UNCONFIRMED"]
        items = [i for i in reg["items"] if i["code"] == "IC_DESIGN_ASSUMPTION_UNCONFIRMED"]
        self.assertEqual(len(found), 2)
        self.assertEqual(len(items), 2)                                          # before 0.9.3: 1 (ID collision)
        dr = found[0]["subject"]
        legacy = ir.stable_id("G2", "IC_DESIGN_ASSUMPTION_UNCONFIRMED", dr, "")
        self.assertIn(legacy, {i["issue_id"] for i in items})                   # the first keeps its earlier ID
        self.assertEqual({i["field_key"] for i in items}, {"assumption:1", "assumption:2"})
        self.assertNotIn(dr, ir.markers_by_subject(reg))                         # never the whole DR
        self.assertEqual(set(ir.field_markers(reg)[dr]), {"assumption:1", "assumption:2"})

    def test_review_copy_is_new_revision_and_original_untouched(self):
        case, run, folder = self.complete(_mutate)
        run.close()
        orig = Path(run.run_dir)
        reg0, ic0, rev0 = self._registry(orig)
        dr = next(f["subject"] for f in ic0["findings"] if f["code"] == "IC_DESIGN_ASSUMPTION_UNCONFIRMED")
        before = _hashes(orig)
        copy = orig.parent / (orig.name + "__PRR")
        shutil.copytree(orig, copy)
        (copy / prr.FILE_NAME).write_text(json.dumps(_review(dr, rev0["revision_id"]), ensure_ascii=False), encoding="utf-8")
        r = export_run(copy)
        self.assertEqual(_hashes(orig), before)                                  # the original run is untouched
        review = prr.load(copy)
        reg, _, rev = self._registry(copy, review)
        self.assertNotEqual(rev["revision_id"], rev0["revision_id"])             # a reviewed report = new revision
        self.assertEqual(r["revision_id"], versioning.revision_info(integ.ReadOnlyView(copy), r["run_id"], review)["revision_id"])
        red = [i for i in reg["items"] if i["blocking"]]
        self.assertEqual([(i["subject"], i["field_key"]) for i in red], [(dr, "assumption:2")])
        da1 = next(i for i in reg["items"] if i["field_key"] == "assumption:1" and i["subject"] == dr)
        self.assertEqual(da1["status"], "unresolved")                            # a design hypothesis is not closed
        mr = next(i for i in reg["items"] if i["code"] == "MANDATORY_REVIEW_PENDING")
        self.assertEqual(mr["status"], "unresolved")                             # not approved by the review file
        self.assertEqual(r["analysis_status"], "blocked_diagnostic")             # confirmed error -> diagnostic
        self.assertTrue(r["pdf"].endswith("_DIAGNOSTIC.pdf"))
        self.assertEqual(r["export_check"]["status"], "pass", r["export_check"])
        chk = read_json(r["export_check"]["path"])
        ids = {c["id"]: c["result"] for c in chk["checks"]}
        for cid in ("REGISTRY_COUNTS_MATCH", "REPAIR_LABELS", "LEDGER_FROM_REGISTRY", "REVIEW_DECISIONS_MATCH",
                    "MANDATORY_REVIEW_NOT_AUTO_APPROVED", "EXCLUSIONS_UNIQUE"):
            self.assertEqual(ids.get(cid), "pass", cid)
        rec = read_json(copy / "export_checks" / f"export_record_{r['export_id']}.json")
        self.assertIn("post-run review revision", rec["kind"])
        self.assertEqual(rec["base_revision_id"], rev0["revision_id"])
        wb = openpyxl.load_workbook(r["xlsx"])
        for s in ("研究者決策表", "強制覆核紀錄", "UR缺口重評", "歷史例外稽核"):
            self.assertIn(s, wb.sheetnames)
        mr_row = next(row for row in wb["強制覆核紀錄"].iter_rows(min_row=2, values_only=True) if row[0] == f"MR-{dr}")
        self.assertTrue(str(mr_row[3]).startswith("待覆核"))
        self.assertIsNone(mr_row[9])                                             # no reviewer filled in
        dcell = next(c for c in wb["設計要求DR"]["A"] if c.value == dr)
        self.assertNotEqual(dcell.fill.fgColor.rgb[-6:], "FFFF00")               # the DR is not highlighted
        asm = wb["設計假設與規格"]
        rows = [r_ for r_ in range(2, asm.max_row + 1) if asm.cell(row=r_, column=1).value == dr
                and asm.cell(row=r_, column=2).value == "設計假設"]
        self.assertEqual(asm.cell(row=rows[1], column=3).font.color.rgb[-6:], "C00000")  # #2 red
        self.assertEqual(asm.cell(row=rows[0], column=3).fill.fgColor.rgb[-6:], "FFFF00")  # #1 yellow
        with pymupdf.open(r["pdf"]) as doc:
            flat = "\n".join(pg.get_text() for pg in doc)
        self.assertIn(REVIEW_TITLE, flat)
        for d in ("PRR-D01", "PRR-D02", "PRR-D03"):
            self.assertIn(d, flat)

    def test_without_review_file_revision_is_unchanged(self):
        v = FakeView({"stage1/needs": [{"needs": []}]})
        self.assertEqual(versioning.revision_info(v, "R"), versioning.revision_info(v, "R", None))


class TReviewFileRules(unittest.TestCase):
    def test_completed_review_needs_a_person(self):
        d = _review("DR01", "REV-000-X")
        d["mandatory_reviews"][0]["status"] = "completed"
        with self.assertRaises(prr.ReviewFileError):
            prr.validate(d)
        d["mandatory_reviews"][0].update(reviewer_id="r1", reviewer_role="claude_code_triage",
                                         reviewed_at="2026-11-19", outcome="approved")
        with self.assertRaises(prr.ReviewFileError):                             # the drafting assistant cannot
            prr.validate(d)
        d["mandatory_reviews"][0]["reviewer_role"] = "researcher"
        prr.validate(d)

    def test_unknown_triage_class_is_refused(self):
        d = _review("DR01", "REV-000-X")
        d["issue_triage"][0]["triage"] = "closed"
        with self.assertRaises(prr.ReviewFileError):
            prr.validate(d)


class TExclusionRowsAndWording(unittest.TestCase):
    def _view(self):
        note = reporting_text.DRAFT_NOTE + "UR22 是採用條件，不是設計需求。"
        adj = lambda req, at: {"request_id": req, "decided_at": at, "reviewer_role": "researcher",  # noqa: E731
                               "reviewer_id": "t1", "adjudication": {"needs": [
                                   {"need_id": "UR22", "action": "exclude", "exclusion_kind": "project_constraint",
                                    "rationale": note}]}}
        return FakeView({"human/G1/adjudication": [adj("REQ-A", "2026-11-19T03:40:00"), adj("REQ-B", "2026-11-19T05:11:00")],
                         "human/decisions": [[{"reviewer_role": "researcher", "decision": "provide_input",
                                               "payload": {"x": note}}]]})  # one version holding the decision list

    def test_one_row_per_removed_ur_latest_in_effect(self):
        rows = _g1_adjudication_removals(self._view())
        self.assertEqual(len(rows), 1)                                           # before 0.9.3: 2 rows for UR22
        self.assertEqual(rows[0]["request_id"], "REQ-B")
        self.assertEqual(rows[0]["superseded"], ["REQ-A"])

    def test_drafting_note_shown_in_effect(self):
        v = self._view()
        self.assertTrue(reporting_text.drafts_submitted(v))
        row = _g1_adjudication_removals(v)[0]
        self.assertNotIn(reporting_text.DRAFT_NOTE, row["rationale"])
        self.assertIn("已生效", row["rationale"])
        self.assertIn("UR22 是採用條件", row["rationale"])                       # the rest is unchanged
        self.assertEqual(reporting_text.show("x", True), "x")


if __name__ == "__main__":
    unittest.main()
