"""Regression tests for fixes made while integrating the parallel workstreams
(docs/ENGINEERING_AUDIT.md §9). Synthetic cases only."""
from __future__ import annotations

import unittest

from smpf_mas.reviewer import review_until_blocked
from smpf_mas.workflow import DecisionError

from .helpers import SYN, TmpCase, test_decision


class TestMethodDecisionWeights(TmpCase):
    """B-4: decision weights that do not sum to 1 are refused as a DecisionError
    (previously a bare ValueError crashed `decide`), and nothing is recorded."""

    def test_unbalanced_weights_refused_cleanly(self):
        case, run = self.mas(SYN[0])
        review_until_blocked(run, case)
        req = [r for r in run.requests() if r["kind"] == "method_selection"][0]
        before = len(run.ctx.memory.view("human").get("human/decisions") or [])
        bad = test_decision(case, integration_weights={"alpha": 0.6, "beta": 0.6})
        with self.assertRaisesRegex(DecisionError, "method decision weights"):
            run.submit_decision({"request_id": req["request_id"], "decision": "provide_input",
                                 "reviewer_id": "t1", "reviewer_role": "synthetic_test_reviewer",
                                 "rationale": "test", "channel": "test", "payload": {"method_decision": bad}})
        self.assertEqual(len(run.ctx.memory.view("human").get("human/decisions") or []), before)
        self.assertEqual(run.requests()[0]["status"], "open")


class TestTieDisplayOrder(unittest.TestCase):
    """RD-OD20 appendix (2026-11-09): within a tie the display order is by DR ID, also when the
    calculator ordered two near-equal scores (< 1e-12 apart) by score."""

    def test_near_tie_shown_by_dr_id_and_non_ties_unchanged(self):
        from smpf_mas.exports.model import display_order
        # calculator order: DR07 (0.5 + 5e-13) before DR02 (0.5) — same competition rank 2
        ordered = ["DR05", "DR07", "DR02", "DR01"]
        rank = {"DR05": 1, "DR07": 2, "DR02": 2, "DR01": 4}
        self.assertEqual(display_order(ordered, rank), ["DR05", "DR02", "DR07", "DR01"])
        self.assertEqual(display_order(["DR03", "DR01", "DR02"], {"DR03": 1, "DR01": 2, "DR02": 3}),
                         ["DR03", "DR01", "DR02"])


class TestURRemovalReport(TmpCase):
    """0.4.3 integration: `adjudication-report` renders an open RD-OD19 ur_removal request
    (lists the removable URs, pre-selects nothing) instead of a near-empty G1 report."""

    def test_removal_request_report_and_template(self):
        import json

        from smpf_mas.cli import main

        from . import test_od19_od21 as od
        t = od.TestTargetedReturnToG1()
        t.tmp, t.runs = self.tmp, self.runs
        case, run, drv = t.to_g2_without_k()
        od.decide(run, "request_revision", target_stage="stage1", payload=od.RETURN)
        req = run.requests()[0]
        self.assertEqual(req.get("scope"), "ur_removal")
        run.close()
        out = self.tmp / "rep"
        self.assertEqual(main(["adjudication-report", str(run.run_dir), "--out", str(out)]), 0)
        md = (out / f"G1_ur_removal_{req['request_id']}.md").read_text(encoding="utf-8")
        tpl = json.loads((out / f"G1_ur_removal_{req['request_id']}_template.json").read_text(encoding="utf-8"))
        for nid in req["removable_need_ids"]:
            self.assertIn(f"### {nid}", md)
        self.assertIn("RD-OD19", md)
        self.assertEqual(tpl["payload"], {"g1_adjudication": {"needs": []}})   # nothing pre-selected


class TestRoofLegendLayout(TmpCase):
    """The roof legend (Strong/Weak symbols, 未評估 note) used to be drawn partly behind the
    WHATs table header when the roof was short (few DRs). It must sit above the table."""

    def test_legend_above_table_for_small_and_large_cases(self):
        import pymupdf

        from smpf_mas.exports.runner import export_run

        from . import test_g34_exports as g34
        for folder in (SYN[0], g34.GARDEN_DIR, g34.write_large_case(self.tmp / "n36", 36)):
            with self.subTest(folder=folder.name):
                case, run = self.mas(folder)
                review_until_blocked(run, case, method_decision=test_decision(case))
                run.close()
                with pymupdf.open(export_run(run.run_dir)["pdf"]) as doc:
                    words = doc[0].get_text("words")
                legend = [w for w in words if w[4] in ("Strong", "Weak", "空白＝未評估（不虛構）")]
                header = [w for w in words if w[4] == "No."]
                self.assertEqual(len([w for w in legend if w[4] in ("Strong", "Weak")]), 4)
                self.assertLess(max(w[3] for w in legend), min(w[1] for w in header))


if __name__ == "__main__":
    unittest.main()
