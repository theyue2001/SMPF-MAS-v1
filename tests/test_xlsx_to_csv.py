"""Excel hand-over route: researcher's .xlsx (one per group, per-person rows + optional order sheet) -> CSV (tools/r3_xlsx_to_csv.py)
-> converter (tools/r3_gform_csv_to_aggregate.py). SYNTHETIC values only: the pending lists are the committed contract samples."""
import contextlib
import io
import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook

from tools import r3_gform_csv_to_aggregate as cv
from tools import r3_xlsx_to_csv as xc

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "docs" / "r3_rating_contract_v04"
PEND = {"A": SAMPLES / "A_complete" / "X01_pending_ur_ratings.json",
        "B1": SAMPLES / "B1_complete" / "X01_pending_ur_ratings.json"}
RATERS = ["P01", "P02", "P03", "P04", "P05"]


def titles(cond):
    p = cv.load_pending(PEND[cond])
    return [cv.question_title(p, k, it, d) for k, it, d in cv.cells_of(p)]


def run(main, argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = main(argv)
    return rc, out.getvalue(), err.getvalue()


def make_xlsx(path, cond, *, order=None, shift=0, second_token_sheet=False, formula=False, rows_override=None,
              first_values=None):
    """Google-Sheets-like workbook: header row 1 (or `shift` rows lower), ints / floats / datetimes as Excel stores them;
    row 4 is a completely empty row and P03 submitted twice (rows 5 and 8)."""
    wb = Workbook()
    ws = wb.active
    ws.title = "表單回應 1"
    t = titles(cond)
    head = ["Timestamp", "評分者代碼"] + t
    for _ in range(shift):
        ws.append(["（說明列）"])
    ws.append(head)
    codes = rows_override or ["P01", "P02", None, "P03", "P04", "P05", "P03"]
    for i, c in enumerate(codes):
        if c is None:
            ws.append([])
            continue
        vals = [(i + j) % 5 + 1 for j in range(len(t))]
        if first_values and i == first_values[0]:
            vals[0] = first_values[1]
        # Excel stores whole numbers as floats in many exports: keep one float among the ints
        row = [datetime(2026, 12, 14, 15, 10 + i, 0), c] + [float(v) if j == 0 else v for j, v in enumerate(vals)]
        ws.append(row)
    if formula:
        ws.cell(row=3, column=3).value = "=1+1"
    if second_token_sheet:
        ws2 = wb.create_sheet("複本")
        ws2.append(head)
    if order is not None:
        wo = wb.create_sheet("逐人順序")
        wo.append(["評分者代碼", "先做"])
        for code, first in order.items():
            wo.append([code, first])
    wb.save(path)


GROUP_ORDER = {"P01": "單一 LLM", "P02": "多代理系統", "P03": "單一 LLM", "P04": "多代理系統", "P05": "單一 LLM"}


class XlsxAdapter(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.tmp = Path(self._td.name)

    def tearDown(self):
        self._td.cleanup()

    def adapt(self, *files, extra=()):
        return run(xc.main, [*map(str, files), "--out-dir", str(self.tmp / "csv"), *extra])

    def test_row_numbers_values_and_order_sheet_survive(self):
        a, b = self.tmp / "單一LLM_重要度.xlsx", self.tmp / "多代理系統_重要度.xlsx"
        make_xlsx(a, "A", order=GROUP_ORDER)
        make_xlsx(b, "B1", order=GROUP_ORDER)
        rc, out, err = self.adapt(a, b)
        self.assertEqual(rc, 0, err)
        with (self.tmp / "csv" / "單一LLM_重要度_responses.csv").open(encoding="utf-8-sig", newline="") as fh:
            rows = list(__import__("csv").reader(fh))
        self.assertEqual(rows[0][1], "評分者代碼")
        self.assertEqual([r[1] if r else "" for r in rows[1:]], ["P01", "P02", "", "P03", "P04", "P05", "P03"])  # row 4 empty, duplicate at row 8
        self.assertEqual(rows[1][0], "2026/12/14 15:10:00")
        self.assertEqual(rows[1][2], "1")          # an Excel float 1.0 is written as the integer text
        order = (self.tmp / "csv" / "order.csv").read_text(encoding="utf-8-sig").splitlines()
        self.assertEqual(order, ["評分者代碼,先做", "P01,X", "P02,Y", "P03,X", "P04,Y", "P05,X"])

    def test_adapter_output_goes_through_the_converter_and_duplicate_rows_use_excel_numbers(self):
        a, b = self.tmp / "A.xlsx", self.tmp / "B.xlsx"
        make_xlsx(a, "A", order=GROUP_ORDER)
        make_xlsx(b, "B1", order=GROUP_ORDER, rows_override=["P01", "P02", None, "P03", "P04", "P05"])
        self.assertEqual(self.adapt(a, b)[0], 0)
        base = ["convert", "--input", str(PEND["A"]), str(self.tmp / "csv" / "A_responses.csv"),
                "--input", str(PEND["B1"]), str(self.tmp / "csv" / "B_responses.csv"),
                "--raters", ",".join(RATERS), "--plan", str(self.tmp / "csv" / "order.csv"), "--simulated",
                "--out-dir", str(self.tmp / "conv")]
        rc, out, _ = run(cv.main, base)
        self.assertEqual(rc, 2, out)                           # P03 twice in A: never resolved automatically
        rep = json.loads(out)
        self.assertTrue(any("P03" in e and "[5, 8]" in e for e in rep["errors"]), rep["errors"])   # Excel row numbers
        rc, out, _ = run(cv.main, base + ["--exclude-row", "A:8", "--exclude-reason", "TEST: keep the first row", "--emit"])
        self.assertEqual(rc, 0, out)
        self.assertEqual(json.loads(out)["status"], "EMITTED")

    def test_same_values_as_the_csv_route(self):
        """The Excel route and a CSV written straight from the same cells give identical aggregate records."""
        a, b = self.tmp / "A.xlsx", self.tmp / "B.xlsx"
        make_xlsx(a, "A", order=GROUP_ORDER, rows_override=["P01", "P02", "P03", "P04", "P05"])
        make_xlsx(b, "B1", order=GROUP_ORDER, rows_override=["P01", "P02", "P03", "P04", "P05"])
        self.assertEqual(self.adapt(a, b)[0], 0)
        base = lambda ca, cb, d: ["convert", "--input", str(PEND["A"]), str(ca), "--input", str(PEND["B1"]), str(cb),
                                  "--raters", ",".join(RATERS), "--simulated", "--out-dir", str(self.tmp / d), "--emit"]
        self.assertEqual(run(cv.main, base(self.tmp / "csv" / "A_responses.csv", self.tmp / "csv" / "B_responses.csv", "x"))[0], 0)
        # direct CSV with the same cells
        direct = {}
        for cond in ("A", "B1"):
            t = titles(cond)
            p = self.tmp / f"direct_{cond}.csv"
            with p.open("w", encoding="utf-8-sig", newline="") as fh:
                w = __import__("csv").writer(fh)
                w.writerow(["Timestamp", "評分者代碼"] + t)
                for i, c in enumerate(RATERS):
                    w.writerow([f"2026/12/14 15:{10 + i}:00", c] + [(i + j) % 5 + 1 for j in range(len(t))])
            direct[cond] = p
        self.assertEqual(run(cv.main, base(direct["A"], direct["B1"], "y"))[0], 0)
        for f in sorted((self.tmp / "x").glob("X02A_*.json")):
            g = self.tmp / "y" / f.name
            ra = json.loads(f.read_text(encoding="utf-8"))["records"]
            rb = json.loads(g.read_text(encoding="utf-8"))["records"]
            self.assertEqual(ra, rb)

    def test_refusals(self):
        a = self.tmp / "A.xlsx"
        make_xlsx(a, "A", shift=2)
        rc, _, err = self.adapt(a)
        self.assertEqual(rc, 1)
        self.assertIn("row 3", err)                            # header not in row 1 is named, not guessed
        make_xlsx(a, "A", second_token_sheet=True)
        rc, _, err = self.adapt(a)
        self.assertEqual(rc, 1)
        self.assertIn("several sheets", err)
        make_xlsx(a, "A", formula=True)
        rc, _, err = self.adapt(a)
        self.assertEqual(rc, 1)
        self.assertIn("formula", err)                           # never read as an empty answer
        make_xlsx(a, "A", order={**GROUP_ORDER, "P02": "不知道"})
        rc, _, err = self.adapt(a)
        self.assertEqual(rc, 1)
        self.assertIn("先做", err)
        b = self.tmp / "B.xlsx"
        make_xlsx(a, "A", order=GROUP_ORDER)
        make_xlsx(b, "B1", order={**GROUP_ORDER, "P01": "多代理系統"})
        rc, _, err = self.adapt(a, b)
        self.assertEqual(rc, 1)
        self.assertIn("differ", err)

    def test_a_header_saying_代號_is_renamed_and_reported_but_values_are_untouched(self):
        a = self.tmp / "A.xlsx"
        make_xlsx(a, "A", rows_override=["P01", "P02", "P03", "P04", "P05"])
        from openpyxl import load_workbook
        wb = load_workbook(a)
        wb.active.cell(row=1, column=2).value = "請填寫您的代號（例如 P01）"
        wb.save(a)
        rc, out, err = self.adapt(a)
        self.assertEqual(rc, 0, err)
        rep = json.loads((self.tmp / "csv" / "A_xlsx_report.json").read_text(encoding="utf-8"))
        self.assertEqual(rep["rater_header_renamed"], {"column": 2, "from": "請填寫您的代號（例如 P01）", "to": "評分者代碼"})
        with (self.tmp / "csv" / "A_responses.csv").open(encoding="utf-8-sig", newline="") as fh:
            rows = list(__import__("csv").reader(fh))
        self.assertEqual(rows[0][1], "評分者代碼")
        self.assertEqual([r[1] for r in rows[1:]], ["P01", "P02", "P03", "P04", "P05"])
        wb = load_workbook(a)
        ws = wb.active
        ws.insert_cols(3)
        ws.cell(row=1, column=3).value = "再一個代號"
        wb.save(a)
        rc, _, err = self.adapt(a)
        self.assertEqual(rc, 1)
        self.assertIn("several columns", err)

    def test_a_label_y_swaps_the_group_names(self):
        a = self.tmp / "A.xlsx"
        make_xlsx(a, "A", order=GROUP_ORDER)
        rc, _, err = self.adapt(a, extra=("--a-label", "Y"))
        self.assertEqual(rc, 0, err)
        order = (self.tmp / "csv" / "order.csv").read_text(encoding="utf-8-sig").splitlines()
        self.assertEqual(order[1:3], ["P01,Y", "P02,X"])

    def test_out_of_range_and_decimal_scores_are_left_to_the_converter(self):
        a, b = self.tmp / "A.xlsx", self.tmp / "B.xlsx"
        make_xlsx(a, "A", rows_override=["P01", "P02", "P03", "P04", "P05"], first_values=(1, 3.5))
        make_xlsx(b, "B1", rows_override=["P01", "P02", "P03", "P04", "P05"])
        self.assertEqual(self.adapt(a, b)[0], 0)               # the adapter does not judge scores
        rc, out, _ = run(cv.main, ["convert", "--input", str(PEND["A"]), str(self.tmp / "csv" / "A_responses.csv"),
                                    "--input", str(PEND["B1"]), str(self.tmp / "csv" / "B_responses.csv"),
                                    "--raters", ",".join(RATERS), "--out-dir", str(self.tmp / "c")])
        self.assertEqual(rc, 2)
        self.assertIn("3.5", out)


if __name__ == "__main__":
    unittest.main()
