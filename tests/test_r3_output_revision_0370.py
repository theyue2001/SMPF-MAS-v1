"""Engine 0.37.0 (researcher instruction 2026-12-15, "智慧冷氣A組最終修訂與驗收", items 1 and 2): the shared text-wording paragraph of
the A / B1 prompts and the output revision of the integrated quality house (PDF page 1 and the new workbook sheet).

NATURE OF THE EVIDENCE: scripted engineering verification on SYNTHETIC fixtures (tests.helpers.SYN). Nothing here is a
person's rating, review or decision, and no participant data is used.

What is checked: the wording paragraph is in the CAP1 text of both conditions and creates no check item; importance and
SOC mean ratings are displayed with one decimal while the stored values keep their precision; equal weights show as 1/3;
an isolated / excluded item is grey with its reason and never a 0; the original and the valid item counts are shown;
the final ranking shows the multiplicative QFD x SOC score (not the SOC score); the workbook has the integrated sheet
first, with the detailed sheets kept.
"""
import unittest

from openpyxl import load_workbook

from smpf_mas import csi
from smpf_mas.agents.backends import compose_prompt
from smpf_mas.exports import qh_view as qv
from smpf_mas.exports.check import pdf_text
from smpf_mas.exports.runner import export_run

from tests.test_r3_a_handover import self_check_says
from tests.test_r3_a_ra2 import RA2, RA2Flows
from tests.test_r3_b6 import tag_dr02
from tests.test_r3_count_cap import with_cap


class WordingParagraph(unittest.TestCase):
    RV = csi.packet_rules(with_cap(RA2(independent=True), max_ur=10, max_dr=20))

    def test_both_conditions_get_the_same_wording_text(self):
        texts = {}
        for agent, task in (("single_llm", "structure_needs"), ("need_structurer", "structure_needs"),
                            ("single_llm", "translate_qfd"), ("qfd_translator", "translate_qfd")):
            text, _ = compose_prompt(agent, task, self.RV)
            for part in ("exactly one independent need meaning", "exactly one concrete design goal",
                         "20 to 30 Chinese characters", "no hard character limit",
                         "never merge different needs only to stay within the count limit"):
                self.assertIn(part, text, (agent, task, part))
            texts[(agent, task)] = text.split("Wording of the items", 1)[1].split("Records:", 1)[0]
        self.assertEqual(texts[("single_llm", "structure_needs")], texts[("need_structurer", "structure_needs")])
        self.assertEqual(texts[("single_llm", "translate_qfd")], texts[("qfd_translator", "translate_qfd")])

    def test_no_check_item_is_created_and_other_runs_are_unchanged(self):
        qc, _ = compose_prompt("quality_checker", "semantic_qc", self.RV)
        self.assertIn("none about the length or wording style", qc)
        sc, _ = compose_prompt("single_llm", "self_check", self.RV)
        self.assertIn("text-length finding", sc)
        plain, ver = compose_prompt("single_llm", "structure_needs", csi.packet_rules(RA2(independent=True)))
        self.assertNotIn("Wording of the items", plain)
        self.assertNotIn("+cap1", ver)


class Formats(unittest.TestCase):
    def test_one_decimal_round_half_up_and_none(self):
        self.assertEqual(qv.fmt1(3.0), "3.0")
        self.assertEqual(qv.fmt1(3.25), "3.3")
        self.assertEqual(qv.fmt1(3.2000000000000002), "3.2")
        self.assertEqual(qv.fmt1(4), "4.0")
        self.assertEqual(qv.fmt1(None), "—")

    def test_equal_weights_show_as_one_third(self):
        self.assertEqual(qv.weight_text(1 / 3), "1/3")
        self.assertEqual(qv.weight_text(0.3333333333333333), "1/3")
        self.assertEqual(qv.weight_text(0.5), "0.50")
        self.assertEqual(qv.weight_text(0.4), "0.40")


class IntegratedHouse(RA2Flows):
    def exported(self):
        folder = self.folder_without_relations_to("UR01")
        run = self.new_a(folder, RA2(independent=True))
        base = self_check_says("SAFEGUARD_UNCLEAR", subject="UR01")

        def edit(task, out):
            base(task, out)
            tag_dr02(task, out)
        self.assertEqual(self.drive_a(run, folder, edit=edit)["status"], "completed")
        return run, export_run(run.run_dir)

    def test_workbook_sheet_pdf_page_and_numbers(self):
        run, exp = self.exported()
        wb = load_workbook(exp["xlsx"])
        self.assertEqual(wb.sheetnames[0], "整合式SMPF品質屋")
        for kept in ("使用者需求UR", "QFD矩陣", "SOC", "三種排序", "屋頂Roof", "R3發布狀態"):  # detailed sheets stay
            self.assertIn(kept, wb.sheetnames)
        ws = wb["整合式SMPF品質屋"]
        cells = {(c.row, c.column): c for row in ws.iter_rows() for c in row if c.value is not None}
        text = "\n".join(str(c.value) for c in cells.values())
        for part in ("原始項目數：UR 3、DR 3", "有效計算項目數：UR 2、DR 3", "5 位使用者獨立評分的平均",
                     "模擬評分", "不以 0 分", "UR01", "【主要】", "【敏感度分析", "QFD × SOC 乘法式分數，不是 SOC 分數",
                     "本能", "行為層", "反思層", "Unresolved / Isolated", "不代表已通過安全審查"):
            self.assertIn(part, text, part)
        grey = {c.coordinate for c in cells.values() if c.fill and c.fill.fgColor and c.fill.fgColor.rgb
                and str(c.fill.fgColor.rgb).endswith(qv.ISO_GREY_HEX)}
        ur01 = next(c for c in cells.values() if str(c.value).startswith("UR01 "))
        self.assertIn(ur01.coordinate, grey)
        row = [c for (r, _), c in cells.items() if r == ur01.row]
        self.assertTrue(all(c.coordinate in grey for c in row if c.column <= 8))
        self.assertNotIn(0, [c.value for c in row if c.column >= 5 and c.column <= 8])  # no 0 stands in for the missing value
        # the final-ranking score row equals the stored M of the same DR; the stored precision is unchanged
        m_rows = {c.row: c for c in cells.values() if "最終排序所依分數" in str(c.value)}
        self.assertEqual(len(m_rows), 1)
        r = next(iter(m_rows))
        main = [c for c in cells.values() if "【主要】Multiplicative" in str(c.value)]
        self.assertEqual(len(main), 1)
        for col in range(6, 9):
            self.assertEqual(ws.cell(row=r, column=col).value, ws.cell(row=main[0].row, column=col).value)
        full = [ws.cell(row=main[0].row, column=col).value for col in range(6, 9)]
        self.assertTrue(any(isinstance(v, float) and len(repr(v)) > 6 for v in full), full)  # not rounded in storage
        # one-decimal display is a number format only
        sheet = wb["SOC"]
        self.assertEqual(sheet["B6"].number_format, "0.0")
        self.assertEqual(wb["使用者需求UR"]["G2"].number_format, "0.0")
        # the PDF page 1 says the same things
        ptext = pdf_text(exp["pdf"])
        flat = "".join(ptext.split())
        for part in ("整合式 SMPF 品質屋", "原始項目數", "有效計算項目數", "Final-ranking score", "補充敏感度分析，非主要排序",
                     "分類：", "行為層", "Unresolved / Isolated"):
            self.assertIn("".join(part.split()), flat, part)
        self.assertNotIn("SOC 0.", ptext.split("Prioritized Design Requirements", 1)[1].split("排序政策登錄", 1)[0])
        self.assertIn(" M 0.", ptext.split("Prioritized Design Requirements", 1)[1].split("排序政策登錄", 1)[0])


if __name__ == "__main__":
    unittest.main()
