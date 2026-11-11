"""SOC rating provenance in the two deliverables (P1, RD-P1-20261109; engine 0.4.4+).

A synthetic run where the agent abstained on DR02 meaningfulness and a person gave
it 4 through the human SOC rating review. SMPF_Results.xlsx must say, per DR and
dimension, which rating is human-reviewed (with the review record version) and
which is an agent candidate; SMPF_Quality_House.pdf must mark the human-reviewed
dimensions. The numbers themselves are unchanged and nothing is filled."""
import openpyxl

from smpf_mas.exports.runner import export_run
from smpf_mas.reviewer import review_until_blocked

from tests.helpers import SYN, TmpCase, decide, test_decision

KEY = "human/G3/soc_review"


class TestSOCProvenanceExports(TmpCase):
    def _reviewed_run(self):
        def edit(f):
            f["soc_assessments.json"][1]["ratings"]["meaningfulness"] = None
            f["soc_assessments.json"][1]["status"] = "abstain"
        case, run = self.mas(self.variant(SYN[0], "prov", edit))
        review_until_blocked(run, case)
        soc = run.ctx.memory.get("human", case.case_id, "stage3/soc")
        dr02 = next(a for a in soc["assessments"] if a["requirement_id"] == "DR02")
        decide(run, "provide_input", rationale="person supplies the abstained dimension (synthetic test)",
               payload={"soc_rating_review": [{"requirement_id": "DR02", "dimension": "meaningfulness", "rating": 4,
                                               "rationale": "synthetic test: human review",
                                               "evidence_ids": dr02["evidence_ids"][:1]}]})
        run.advance()
        review_until_blocked(run, case, method_decision=test_decision(case))
        self.assertEqual(run.state()["status"], "completed")
        run.close()
        return case, run, export_run(run.run_dir)

    def test_workbook_states_the_source_of_every_rating(self):
        case, run, out = self._reviewed_run()
        ws = openpyxl.load_workbook(out["xlsx"])["SOC"]
        self.assertEqual(ws.cell(row=5, column=13).value, "評分來源（C／M／Me）")
        rows = {ws.cell(row=r, column=1).value: r for r in range(6, ws.max_row + 1) if ws.cell(row=r, column=1).value}
        src = {rid: ws.cell(row=r, column=13).value for rid, r in rows.items()}
        self.assertEqual(src["DR02"], f"C 代理候選；M 代理候選；Me 人工審查（{KEY} v1）")
        for rid, text in src.items():
            if rid != "DR02":
                self.assertEqual(text, "C 代理候選；M 代理候選；Me 代理候選", rid)
        self.assertEqual(ws.cell(row=rows["DR02"], column=4).value, 4)  # the rating the person gave, unchanged
        self.assertIn("人工審查", ws["E1"].value)

    def test_quality_house_marks_human_reviewed_dimensions(self):
        import pymupdf
        case, run, out = self._reviewed_run()
        with pymupdf.open(out["pdf"]) as doc:
            page = doc[0]
            text = page.get_text()
            words = page.get_text("words")
            W, H = page.rect.width, page.rect.height
        self.assertIn("Rating source", text)
        self.assertEqual(text.count("H: Me"), 1)
        self.assertNotIn("H: C", text)
        self.assertFalse([w for w in words if w[0] < 0 or w[1] < 0 or w[2] > W or w[3] > H])  # nothing off the page
