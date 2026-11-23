"""Round 7 regression tests: no cross-case contamination. Everything that names a UR or DR in an audit packet, an instruction or an
export must come from the ACTIVE case; the special-review cells, focus URs and split-review URs are derived from the run's own data;
the blocker counts shown in the PDF and the Excel agree."""
import re
import shutil
import tempfile
import unittest
from pathlib import Path

from smpf_mas import audit_v01010 as av
from smpf_mas import g2_audit as ga

ROOT = Path(__file__).resolve().parent.parent
ID = re.compile(r"\b(?:UR|DR)\d{2}\b")
SANDBOX = ROOT / "pilot_testing/DEV2-FRESH-R6B-20261122/variants/B1/rep01/runs/DEV2_AC_INTERVIEW8/PILOT_SANDBOX/RUN-20261122T114006-7637d7-SBX-R6B-SIMSOC"


class TestNoHardCodedIdsInAuditAndExportText(unittest.TestCase):
    FILES = ("smpf_mas/g2_audit.py", "smpf_mas/audit_v01010.py", "smpf_mas/exports/v01010.py", "smpf_mas/exports/v0109.py",
             "smpf_mas/g2_adjudication.py")

    def test_no_literal_ur_or_dr_id_in_these_modules(self):
        for f in self.FILES:
            text = (ROOT / f).read_text(encoding="utf-8")
            self.assertEqual(ID.findall(text), [], f"{f} still names a concrete UR/DR id: {sorted(set(ID.findall(text)))}")


class TestNoHardCodedCountsInInstructions(unittest.TestCase):
    COUNT = re.compile(r"\d+\s*(?:項|個)\s*(?:DR|UR)")

    def test_no_literal_dr_or_ur_count_in_instruction_text(self):
        for f in TestNoHardCodedIdsInAuditAndExportText.FILES:
            text = (ROOT / f).read_text(encoding="utf-8")
            self.assertEqual(self.COUNT.findall(text), [], f"{f} hard-codes a UR/DR count")


def _env(rels, reqs=("DR01", "DR02", "DR03")):
    return {"requirements": [{"requirement_id": r, "relations": [{"need_id": n, "strength": s} for n, s in rels.get(r, [])]} for r in reqs]}


class TestSpecialCellsAreDerived(unittest.TestCase):
    def test_top_cells_by_k_times_r_of_the_active_case(self):
        env = _env({"DR01": [("UR01", 9), ("UR02", 3)], "DR02": [("UR02", 7)], "DR03": [("UR03", 0)]})
        calc = {"importance_used": [{"need_id": "UR01", "score": 1}, {"need_id": "UR02", "score": 5}, {"need_id": "UR03", "score": 5}]}
        self.assertEqual(ga.special_cells(env, ["DR01", "DR02", "DR03"], calc, n=2), [["DR02", "UR02"], ["DR01", "UR02"]])

    def test_ids_not_in_the_case_never_appear(self):
        env = _env({"DR01": [("UR01", 5)]}, reqs=("DR01",))
        out = ga.special_cells(env, ["DR01"], {"importance_used": [{"need_id": "UR01", "score": 3}]})
        self.assertEqual(out, [["DR01", "UR01"]])
        self.assertNotIn(["DR17", "UR26"], out)
        self.assertNotIn(["DR32", "UR13"], out)

    def test_inactive_dr_is_ignored_and_empty_matrix_gives_no_cells(self):
        env = _env({"DR01": [("UR01", 9)], "DR02": [("UR01", 9)]})
        self.assertEqual(ga.special_cells(env, ["DR02"], {"importance_used": []}), [["DR02", "UR01"]])
        self.assertEqual(ga.special_cells(_env({}), ["DR01"], {}), [])


class TestFocusListsAreDerived(unittest.TestCase):
    def test_focus_is_partial_coverage_plus_needs_review(self):
        needs = [{"need_id": "UR01", "status": "proposed"}, {"need_id": "UR02", "status": "needs_review"}, {"need_id": "UR03", "status": "proposed"}]
        env = {"coverage": [{"need_id": "UR01", "status": "full"}, {"need_id": "UR03", "status": "partial"}]}
        self.assertEqual(av.focus_urs(needs, env), ["UR02", "UR03"])

    def test_split_focus_is_urs_with_two_or_more_sub_aspects(self):
        needs = [{"need_id": "UR01", "sub_aspects": ["a"]}, {"need_id": "UR02", "sub_aspects": ["a", "b"]}, {"need_id": "UR03"}]
        self.assertEqual(av.split_focus(needs), ["UR02"])
        self.assertEqual(av.split_focus([{"need_id": "UR05"}]), [])

    def test_split_focus_reads_ur_details_and_compound_findings(self):
        needs = [{"need_id": "UR01"}, {"need_id": "UR02"}, {"need_id": "UR03"}]
        details = [{"need_id": "UR01", "sub_aspects": [{"aspect_id": "a"}, {"aspect_id": "b"}]}, {"need_id": "UR02", "sub_aspects": [{"aspect_id": "a"}]}]
        reg = [{"code": "SEMANTIC_QC_COMPOUND_NEED", "affected": ["UR03", "UR99"]}, {"code": "OTHER", "affected": ["UR02"]}]
        self.assertEqual(av.split_focus(needs, details, reg), ["UR01", "UR03"])  # UR99 is not in the case


@unittest.skipUnless((SANDBOX / "run.json").exists(), "Round 6B fresh-run sandbox is not on this machine")
class TestExportOfFreshRunHasOnlyActiveIds(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.run_dir = Path(cls.tmp) / "RUN-copy"
        shutil.copytree(SANDBOX, cls.run_dir)
        from smpf_mas import cli
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):
            cli.main(["export", str(cls.run_dir), "--draft", "--out", str(Path(cls.tmp) / "out")])
        cls.out = Path(cls.tmp) / "out"
        cls.ur = {f"UR{i:02d}" for i in range(1, 28)}
        cls.dr = {f"DR{i:02d}" for i in range(1, 31)}

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_excel_names_no_ur_or_dr_outside_the_case(self):
        from openpyxl import load_workbook
        wb = load_workbook(self.out / "SMPF_Results_DRAFT.xlsx", read_only=True, data_only=True)
        stray = set()
        for ws in wb:
            for row in ws.iter_rows(values_only=True):
                for c in row:
                    if isinstance(c, str):
                        stray |= {m for m in ID.findall(c) if m not in self.ur | self.dr}
        wb.close()
        self.assertEqual(stray, set())

    def test_pdf_names_no_ur_or_dr_outside_the_case(self):
        import pymupdf
        t = "".join(p.get_text() for p in pymupdf.open(str(self.out / "SMPF_Quality_House_DRAFT.pdf")))
        self.assertEqual({m for m in ID.findall(t) if m not in self.ur | self.dr}, set())

    def test_pdf_and_excel_agree_on_the_number_of_blocking_issues(self):
        import pymupdf
        from openpyxl import load_workbook
        t = re.sub(r"\s+", "", "".join(p.get_text() for p in pymupdf.open(str(self.out / "SMPF_Quality_House_DRAFT.pdf"))))
        m = re.search(r"BLOCKED（(\d+)項阻擋議題）", t)
        self.assertIsNotNone(m)
        wb = load_workbook(self.out / "SMPF_Results_DRAFT.xlsx", read_only=True, data_only=True)
        rows = [r for r in wb["G2放行與議題生命週期"].iter_rows(min_row=3, values_only=True) if r and r[2] == "阻擋"]
        wb.close()
        self.assertEqual(int(m.group(1)), len(rows))


if __name__ == "__main__":
    unittest.main()
