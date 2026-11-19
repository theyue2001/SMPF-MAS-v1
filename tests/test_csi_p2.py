"""Engine 0.8.0 CSI-0.1 P2 (RD-CSI-20261118): robustness checks, roof states, cross-functional roles, the
decision-oriented PDF, the extra workbook sheets and the result-status labels. Synthetic run, no model is called."""
import unittest
from pathlib import Path

import openpyxl
import pymupdf

from smpf_mas import csi, csi_reporting, scoring, supp_sensitivity
from smpf_mas.exports.runner import export_run
from smpf_mas.reviewer import review_until_blocked

from tests.helpers import test_decision
from tests.test_csi_p0 import CSIFlow

DECISION_TITLES = ["2｜設計決策摘要", "3｜優先設計要求與說明", "4｜未滿足需求與關鍵設計風險", "5｜完整有效 DR 優先清單",
                   "6｜QFD／SOC 排序與敏感度分析", "7｜實作相依與跨功能要求", "8｜證據與稽核索引（摘要）"]
CSI_SHEETS = ["結果狀態", "議題帳", "覆蓋重算", "屋頂狀態", "相依與跨功能", "設計假設與規格", "引文檢核", "證據來源類型",
              "敏感度補充"]


class TestSupplementarySensitivity(unittest.TestCase):
    H = {"DR01": 40, "DR02": 10, "DR03": 25, "DR04": 31}
    S = {"DR01": 0.5, "DR02": 0.9, "DR03": 0.4, "DR04": 0.7}
    W = {"alpha": 0.5, "beta": 0.5}

    def test_normalization_and_relative_zero(self):
        q = scoring.minmax_qfd(self.H)
        nm = supp_sensitivity.normalization(self.H, q, self.S)
        self.assertEqual((nm["min_anchor"], nm["max_anchor"], nm["q_zero"], nm["m_zero"]),
                         (["DR02"], ["DR01"], ["DR02"], ["DR02"]))
        self.assertIn("不代表該設計要求沒有價值", nm["note"])

    def test_leave_one_out_uses_the_pinned_formulas(self):
        out = supp_sensitivity.leave_one_out(self.H, self.S, self.W)
        by = {x["removed"]: x for x in out["items"]}
        self.assertTrue(by["DR02"]["anchor_removed"])                     # removing the minimum moves every Q
        self.assertEqual(sorted(by["DR02"]["q_changed"]), ["DR03", "DR04"])
        self.assertFalse(by["DR03"]["anchor_removed"])
        self.assertEqual(by["DR03"]["q_changed"], [])                     # an inner DR: the other Q_j stay
        self.assertEqual(by["DR03"]["tau_b_m"], 1.0)
        rest = {k: v for k, v in self.H.items() if k != "DR02"}
        q = scoring.minmax_qfd(rest)
        self.assertAlmostEqual(q["DR03"], (25 - 25) / (40 - 25))         # Min–Max over the reduced set, not h/max

    def test_alpha_configurations_need_an_explicit_list(self):
        q = scoring.minmax_qfd(self.H)
        with self.assertRaises(supp_sensitivity.SensitivityError):
            supp_sensitivity.weighted_additive(q, self.S, [], self.W)
        out = supp_sensitivity.weighted_additive(q, self.S, [0.5, 0, 1], self.W)
        self.assertEqual([x["alpha"] for x in out["per_alpha"]], [0.0, 0.5, 1.0])
        self.assertTrue(next(x for x in out["per_alpha"] if x["alpha"] == 0.5)["same_order_as_approved"])

    def test_scoring_module_is_still_pinned(self):
        self.assertEqual(scoring.scoring_file_digest(), scoring.PINNED_SHA256)


class TestRoofAndDependencies(unittest.TestCase):
    def test_roof_states(self):
        env = {"roof_screening": [{"pair": "DR01~DR02", "screen": "synergy"}, {"pair": "DR01~DR03", "screen": "no_flag"},
                                  {"pair": "DR02~DR03", "screen": "conflict"}],
               "roof": [{"requirement_a": "DR01", "requirement_b": "DR02", "correlation": "weak_positive", "status": "proposed"},
                        {"requirement_a": "DR02", "requirement_b": "DR03", "correlation": "weak_negative",
                         "status": "needs_review"}]}
        out = csi_reporting.roof_states(env, ["DR01", "DR02", "DR03", "DR04"],
                                        {"w": {"code": "ROOF_NEEDS_REVIEW", "subject": "roof:DR02~DR03"}})
        st = {r["pair"]: r["state"] for r in out["rows"]}
        self.assertEqual(st["DR01~DR02"], "reviewed")
        self.assertEqual(st["DR01~DR03"], "screened")
        self.assertEqual(st["DR02~DR03"], "approved")
        self.assertEqual(st["DR01~DR04"], "unassessed")
        self.assertEqual(out["pairs"], 6)
        self.assertEqual(sum(out["counts"].values()), 6)

    def test_cross_functional_role_from_type_or_text_reference(self):
        env = {"requirements": [{"requirement_id": "DR01", "requirement_text": "措辭依賴 DR03 的規範"},
                                {"requirement_id": "DR02", "requirement_text": "x"},
                                {"requirement_id": "DR03", "requirement_text": "共用措辭規範"}],
               "dr_details": [{"requirement_id": "DR02", "dr_type": "cross_functional_requirement", "depends_on": []}]}
        out = csi_reporting.dependencies(env, ["DR01", "DR02", "DR03"])
        by = {r["requirement_id"]: r for r in out["rows"]}
        self.assertEqual((by["DR03"]["role"], by["DR03"]["role_source"]),
                         ("cross_functional_requirement", "inferred_from_text_references"))
        self.assertEqual(by["DR03"]["dependents"], ["DR01"])
        self.assertEqual((by["DR02"]["role"], by["DR02"]["role_source"]), ("cross_functional_requirement", "dr_type"))
        self.assertEqual(sorted(out["cross_functional"]), ["DR02", "DR03"])


class TestDecisionExport(CSIFlow):
    def complete(self, mutate=None, **over):
        self.mutate = mutate
        case, run, folder = self.start(**over)
        for _ in range(12):
            st = self._drain(run, folder)
            if st["status"] == "completed":
                break
            req = run.requests()[0]
            if req["gate_id"] == "G2" and "importance_review" in req["required_inputs"]:
                self.decide(run, "provide_input", payload={"importance_review": [
                    {"need_id": u, "action": "accept"} for u in ("UR01", "UR02", "UR03")]})
                continue
            if req["gate_id"] == "G4" and "method_decision" in req["required_inputs"]:
                self.decide(run, "provide_input", payload={"method_decision": test_decision(case, "multiplicative_step12")})
                continue
            if "accept" in req["allowed_decisions"] and not req["required_inputs"]:
                self.decide(run, "accept")
                continue
            review_until_blocked(run, case, max_rounds=1)
        self.assertEqual(run.state()["status"], "completed", run.state())
        return case, run, folder

    def test_decision_pdf_sheets_and_status(self):
        def mutate(task, out, pk):
            if task == "translate_qfd":
                out["dr_details"][2]["dr_type"] = "cross_functional_requirement"
                out["dr_details"][0]["design_assumptions"] = [
                    {"assumption": "使用者願意自行調整提醒", "evidence_ids": ["E001"], "status": "supported"}]
                out["coverage"][2]["status"] = "partial"
                out["coverage"][2]["gap"] = "身體疼痛未回應（測試）"
                out["coverage"][2]["disposition_proposal"] = "由研究者決定"
        case, run, folder = self.complete(mutate, sensitivity_alphas=[0, 0.5, 1])
        run.close()
        r = export_run(run.run_dir)
        self.assertEqual((r["status"], r["layout"]), ("FINAL", "decision"))
        self.assertEqual(r["export_check"]["status"], "pass", r["export_check"])
        with pymupdf.open(r["pdf"]) as doc:
            pages = [pg.get_text() for pg in doc]
        flat = "\n".join(pages)
        for t in DECISION_TITLES:
            self.assertIn(t, flat)
        self.assertNotIn("附頁 B｜需求分類、證據追溯與屋頂相關", flat)                   # raw audit pages moved out
        label = r["result_status"]
        self.assertEqual(label, "合成工程測試｜設計團隊已決策｜完整結果")              # a partial UR is a design gap,
        self.assertTrue(all(label in pg for pg in pages))                           # not an incomplete analysis
        self.assertIn("身體疼痛未回應（測試）", flat)                                   # P1-11: the gap is shown
        self.assertIn("跨功能要求", flat)
        self.assertIn("不代表沒有價值", flat)                                            # P2-3 relative zero
        wb = openpyxl.load_workbook(r["xlsx"])
        for s in CSI_SHEETS:
            self.assertIn(s, wb.sheetnames)
        readme = {row[0]: row[1] for row in wb["說明"].iter_rows(min_row=3, max_row=40, max_col=2, values_only=True)
                  if row and row[0]}
        self.assertIn(label, readme["結果狀態"])
        cov = {row[0]: row for row in wb["覆蓋重算"].iter_rows(min_row=2, values_only=True) if row and row[0]}
        self.assertEqual(cov["UR03"][3], "部分")                                       # partial is never upgraded
        sens = [row for row in wb["敏感度補充"].iter_rows(values_only=True) if row and row[0] in (0, 0.5, 1)]
        self.assertEqual(len(sens), 3)

    def test_legacy_layout_still_available(self):
        case, run, folder = self.complete()
        run.close()
        r = export_run(run.run_dir, out_dir=Path(run.run_dir) / "legacy", layout="legacy")
        self.assertEqual(r["layout"], "legacy")
        with pymupdf.open(r["pdf"]) as doc:
            flat = "".join(pg.get_text() for pg in doc)
        self.assertIn("附頁 A｜三種排序比較與設計團隊決策", flat)
        self.assertNotIn("2｜設計決策摘要", flat)
        wb = openpyxl.load_workbook(r["xlsx"])
        self.assertFalse(set(CSI_SHEETS) & set(wb.sheetnames))


if __name__ == "__main__":
    unittest.main()
