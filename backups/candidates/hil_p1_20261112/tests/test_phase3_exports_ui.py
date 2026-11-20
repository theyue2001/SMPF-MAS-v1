"""Phase 3: official exports (PDF/XLSX) and the local review interface."""
import json
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

import openpyxl

from smpf_mas.exports.runner import ExportNotReady, export_run
from smpf_mas.reviewer import review_until_blocked
from smpf_mas.ui.server import make_server
from smpf_mas.util import ROOT

from tests.helpers import SYN, TmpCase, test_decision


class TestExports(TmpCase):
    def completed(self, folder=SYN[0], method="weighted_additive_step13"):
        case, run = self.mas(folder)
        review_until_blocked(run, case, method_decision=test_decision(case, method))
        self.assertEqual(run.state()["status"], "completed")
        return case, run

    def test_official_export_needs_design_team_decision(self):
        case, run = self.mas(SYN[0])
        review_until_blocked(run, case)  # stops at the method decision
        with self.assertRaises(ExportNotReady):
            export_run(run.run_dir)
        r = export_run(run.run_dir, draft=True)
        self.assertEqual(r["status"], "DRAFT")
        self.assertTrue(Path(r["pdf"]).name.endswith("_DRAFT.pdf"))
        wb = openpyxl.load_workbook(r["xlsx"])
        self.assertIn("DRAFT", wb["說明"]["B3"].value)
        self.assertIn("尚無設計團隊決策", wb["團隊決策"]["B2"].value)

    def test_two_deliverables_match_engine_values(self):
        for folder in SYN:
            with self.subTest(case=folder.name):
                case, run = self.completed(folder)
                r = export_run(run.run_dir)
                self.assertEqual(r["status"], "FINAL")
                self.assertEqual({Path(r["pdf"]).name, Path(r["xlsx"]).name},
                                 {"SMPF_Quality_House.pdf", "SMPF_Results.xlsx"})
                self.assertTrue(Path(r["pdf"]).read_bytes().startswith(b"%PDF"))
                self.assertEqual(r["page_size"], "A3 landscape")
                self.assertGreaterEqual(r["pages"], 3)
                pri = run.ctx.memory.get("human", case.case_id, "stage4/prioritization")
                wb = openpyxl.load_workbook(r["xlsx"])
                self.assertEqual(wb["說明"]["B4"].value, case.case_id)
                self.assertEqual(wb["說明"]["B5"].value, run.ctx.run_id)
                ranks = wb["三種排序"]
                for i, row in enumerate(pri["requirements"], 5):
                    self.assertEqual(ranks.cell(row=i, column=1).value, row["requirement_id"])
                    self.assertAlmostEqual(ranks.cell(row=i, column=4).value, row["step12_multiplicative_joint_strength"])
                    self.assertAlmostEqual(ranks.cell(row=i, column=5).value, row["step13_weighted_additive_score"])
                    self.assertEqual(ranks.cell(row=i, column=6).value, row["qfd_only_rank"])
                    self.assertTrue(str(ranks.cell(row=i, column=12).value).startswith("=IF("))  # editable formula
                dec = wb["團隊決策"]
                self.assertEqual(dec["B2"].value, f"SYN-TEST-{case.case_id}")
                # evidence excerpts are not exported unless asked
                ev = wb["證據Evidence"]
                self.assertEqual(ev.cell(row=2, column=9).value, "（未匯出摘錄）")
                self.assertTrue(any(e["event_type"] == "export" for e in run.ctx.log.read()))

    def test_excerpts_only_on_request(self):
        case, run = self.completed()
        r = export_run(run.run_dir, include_excerpts=True)
        ev = openpyxl.load_workbook(r["xlsx"])["證據Evidence"]
        self.assertIn("使用者希望", ev.cell(row=2, column=9).value)

    def test_recalculation_formulas_reproduce_system_values(self):
        try:
            from pycel import ExcelCompiler
        except ImportError:
            self.skipTest("pycel not installed (optional dev dependency)")
        case, run = self.completed(SYN[1])
        xl = ExcelCompiler(filename=export_run(run.run_dir)["xlsx"])
        for c in "DEF":
            self.assertEqual(xl.evaluate(f"'QFD矩陣'!{c}12"), "一致")
        for r in (6, 7, 8):
            self.assertEqual(xl.evaluate(f"SOC!J{r}"), "一致")
        for r in (5, 6, 7):
            self.assertEqual(xl.evaluate(f"'三種排序'!P{r}"), "一致")
            self.assertEqual(xl.evaluate(f"'三種排序'!N{r}"), xl.evaluate(f"'三種排序'!G{r}"))
            self.assertEqual(xl.evaluate(f"'三種排序'!O{r}"), xl.evaluate(f"'三種排序'!H{r}"))


class TestLocalUI(TmpCase):
    def setUp(self):
        super().setUp()
        self.httpd, self.app = make_server(self.runs, port=0)
        self.base = f"http://127.0.0.1:{self.app.port}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        super().tearDown()

    def call(self, path, body=None, token=True, host=None):
        req = urllib.request.Request(self.base + path, method="POST" if body is not None else "GET",
                                     data=json.dumps(body).encode() if body is not None else None)
        req.add_header("Content-Type", "application/json")
        if token:
            req.add_header("X-SMPF-Token", self.app.token)
        if host:
            req.add_header("Host", host)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                data = r.read()
                return r.status, (json.loads(data) if r.headers.get_content_type() == "application/json" else data)
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_page_and_security(self):
        code, html = self.call("/", token=False)
        self.assertEqual(code, 200)
        self.assertIn(self.app.token.encode(), html)
        self.assertEqual(self.call("/api/runs", {"case": "x"}, token=False)[0], 403)
        self.assertEqual(self.call("/api/cases", host="evil.example:80")[0], 403)
        self.assertEqual(self.call("/api/runs/NOPE/files/..%2Fmemory.sqlite")[0], 404)

    def test_case_management_review_and_export_through_ui(self):
        code, cases = self.call("/api/cases")
        self.assertEqual(code, 200)
        paths = {c["path"].replace("\\", "/") for c in cases if c["loadable"]}
        self.assertIn("07_Pilot_Cases/synthetic_01", paths)
        code, r = self.call("/api/runs", {"case": "07_Pilot_Cases/synthetic_01", "condition": "B1",
                                          "backend": "file", "config": "configs/synthetic_engineering_test.json"})
        self.assertEqual(code, 200, r)
        rid = r["run_id"]
        d = self.call(f"/api/runs/{rid}")[1]
        self.assertEqual((d["status"], d["phase"]), ("awaiting_human", "G1"))
        self.assertEqual(len(self.call(f"/api/runs/{rid}/evidence")[1]), 3)
        self.assertIsNotNone(self.call(f"/api/runs/{rid}/stages")[1]["stage1_needs"])
        reqs = self.call(f"/api/runs/{rid}/requests")[1]["requests"]
        base = {"reviewer_id": "R01", "reviewer_role": "researcher", "rationale": "UI test"}
        # incomplete decision is rejected
        self.assertEqual(self.call(f"/api/runs/{rid}/decision", {"request_id": reqs[0]["request_id"],
                                                                "decision": "accept"})[0], 400)
        for _ in range(8):  # accept waivable issues until the design-team decision is the only thing left
            d = self.call(f"/api/runs/{rid}")[1]
            if d["status"] != "awaiting_human":
                break
            req = [x for x in self.call(f"/api/runs/{rid}/requests")[1]["requests"] if x["status"] == "open"][0]
            if {i["code"] for i in req["issues"]} == {"METHOD_SELECTION_REQUIRED"}:
                break
            self.assertEqual(self.call(f"/api/runs/{rid}/decision",
                                       dict(base, request_id=req["request_id"], decision="accept"))[0], 200)
        self.assertEqual(req["kind"], "method_selection")
        st = self.call(f"/api/runs/{rid}/stages")[1]
        md = {"decision_id": "UI-D1", "decision_version": "1", "method": "multiplicative_step12",
              "approved_by_role": "design_team", "approved_by": "DT01", "design_goal": "test goal", "reason": "test",
              "method_version": "SMPF-MAS spec v0.10 / formula 0.7", "soc_weights": st["human_weights_soc"]["weights"],
              "integration_weights": st["human_weights_integration"]["weights"], "decided_at": "2026-11-09T00:00:00Z",
              "preregistered": False}
        code, d = self.call(f"/api/runs/{rid}/decision", dict(base, request_id=req["request_id"], decision="provide_input",
                                                              reviewer_role="design_team",
                                                              payload={"method_decision": md}))
        self.assertEqual(code, 200, d)
        self.assertEqual(d["status"], "completed")
        decs = self.call(f"/api/runs/{rid}/requests")[1]["decisions"]
        self.assertTrue(all(x["channel"] == "ui" for x in decs))
        code, ex = self.call(f"/api/runs/{rid}/export", {"draft": False})
        self.assertEqual((code, ex["status"]), (200, "FINAL"))
        code, pdf = self.call(f"/api/runs/{rid}/files/SMPF_Quality_House.pdf")
        self.assertTrue(pdf.startswith(b"%PDF"))
        lg = self.call(f"/api/runs/{rid}/log?tail=50")[1]
        self.assertTrue(lg["verified"])
        tr = self.call(f"/api/runs/{rid}/trace/DR01")[1]
        self.assertEqual([n["need_id"] for n in tr["linked_needs"]], ["UR01", "UR02"])
        self.assertTrue(any(r["run_id"] == rid for r in self.call("/api/runs")[1]))


if __name__ == "__main__":
    unittest.main()
