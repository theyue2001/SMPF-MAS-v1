"""Official exports (SMPF_Quality_House.pdf, SMPF_Results.xlsx) of the g34 fixtures.

Extends tests/test_phase3_exports_ui.py: every checked cell is compared with the
hand-derived literals of tests/test_g34_calculations.py; pycel recalculation;
PDF text via pymupdf; shared IDs; no 0 for 未評估; draft vs final; page growth.
Engineering checks on synthetic_test_only decisions, not research approvals.
"""
import json
import re
import shutil
import unittest
from collections import Counter
from pathlib import Path

import openpyxl

from smpf_mas import METHOD_VERSION
from smpf_mas.exports.runner import ExportNotReady, export_run
from smpf_mas.reviewer import review_until_blocked
from smpf_mas.util import read_json

from tests.helpers import TmpCase, test_decision
from tests.test_g34_calculations import (DIMS, GARDEN, GARDEN_DIR, LIBRARY, LIBRARY_DIR, G34Assertions, complete_run,
                                         mem)

try:
    import pymupdf
except ImportError:  # pragma: no cover - older PyMuPDF
    import fitz as pymupdf

try:
    from pycel import ExcelCompiler
except ImportError:  # pragma: no cover - optional dev dependency
    ExcelCompiler = None

METHOD_LABEL = {"multiplicative_step12": "乘法式 M（Step 12）", "weighted_additive_step13": "加權加法式 P（Step 13）"}
# 0.5.2 (round-1 review): 排序摘要 after the README, the two traceability sheets after the rankings
SHEETS = ["說明", "排序摘要", "使用者需求UR", "證據Evidence", "設計要求DR", "QFD矩陣", "屋頂Roof", "SOC", "三種排序",
          "追溯鏈DR", "追溯鏈UR", "團隊決策", "閘門與人工審查"]
PAGE = {"A3 landscape": (1190.55, 841.89), "A2 landscape": (1683.78, 1190.55), "A1 landscape": (2383.94, 1683.78)}


def squash(s: str) -> str:
    return re.sub(r"\s+", "", s)


def pdf_pages(path) -> list[str]:
    with pymupdf.open(path) as doc:
        return [p.get_text() for p in doc]


def info_sheet(wb) -> dict:
    return {r[0]: r[1] for r in wb["說明"].iter_rows(min_row=3, max_row=16, max_col=2, values_only=True) if r[0]}


def dr_texts(folder) -> dict:
    return {r["requirement_id"]: r["requirement_text"] for r in read_json(folder / "qfd_requirements.json")}


def appendix_row(E, folder, rid, last, mandatory="—") -> str:
    """Expected appendix-A row (whitespace removed) built from the literals."""
    return squash(f"{rid}{dr_texts(folder)[rid]}{mandatory}{E['h'][rid]}{float(E['q'][rid]):.3f}"
                  f"{float(E['s'][rid]):.3f}{float(E['m'][rid]):.3f}{float(E['p'][rid]):.3f}{E['rank_qfd'][rid]}"
                  f"{E['rank_m'][rid]}{E['rank_p'][rid]}{E['rank_m'][rid] - E['rank_p'][rid]}{last}")


class _Runs(TmpCase):
    """Per-class runs (setUpClass) so several tests share one completed export."""

    @classmethod
    def setUpClass(cls):
        cls._holder = TmpCase(methodName="setUp")  # temp-dir owner only; not collected as a test
        cls._holder.setUp()
        cls.done = {}
        for key, folder, method in (("library", LIBRARY_DIR, "weighted_additive_step13"),
                                    ("garden", GARDEN_DIR, "multiplicative_step12")):
            case, run = complete_run(cls._holder, folder, method)
            run.close()
            res = export_run(run.run_dir)
            cls.done[key] = {"case": case, "run_dir": run.run_dir, "run_id": run.ctx.run_id, "method": method,
                             "export": res, "E": LIBRARY if key == "library" else GARDEN}

    @classmethod
    def tearDownClass(cls):
        cls._holder.tearDown()

    def setUp(self):  # the per-test temp dir of TmpCase is not needed here
        pass

    def tearDown(self):
        pass


class TestG34OfficialExports(G34Assertions, _Runs):
    def test_xlsx_system_values_equal_literals(self):
        for key, d in self.done.items():
            E, res = d["E"], d["export"]
            with self.subTest(key):
                self.assertEqual(res["status"], "FINAL")
                wb = openpyxl.load_workbook(res["xlsx"])
                self.assertEqual(wb.sheetnames, SHEETS)
                drs = sorted(E["h"])
                needs = sorted(E["k"])
                m = len(needs)
                dr = wb["設計要求DR"]
                # 0.6.0 handbook v0.10.7: A = DR ID, B = core name, C = description; other columns follow
                col = {dr.cell(1, c).value: c for c in range(1, dr.max_column + 1)}
                self.assertEqual([dr.cell(1, c).value for c in (1, 2, 3)], ["DR ID", "核心解方名稱", "詳細說明"])
                for i, rid in enumerate(drs, 2):
                    self.assertEqual(dr.cell(i, 1).value, rid)
                    self.assertEqual(dr.cell(i, col["h_j（系統值）"]).value, E["h"][rid])
                    self.assertClose(dr.cell(i, col["Q_j（系統值）"]).value, E["q"][rid])
                    self.assertEqual(dr.cell(i, col["QFD-only 名次"]).value, E["rank_qfd"][rid])
                qm = wb["QFD矩陣"]
                self.assertEqual([qm.cell(1, 4 + j).value for j in range(len(drs))], drs)
                for i, nid in enumerate(needs, 2):
                    self.assertEqual((qm.cell(i, 1).value, qm.cell(i, 3).value), (nid, E["k"][nid]))
                for j, rid in enumerate(drs):
                    self.assertEqual(qm.cell(m + 3, 4 + j).value, E["h"][rid])            # h system row
                    self.assertClose(qm.cell(m + 5, 4 + j).value, E["q"][rid])            # Q system row
                    self.assertEqual(qm.cell(m + 7, 4 + j).value, E["rank_qfd"][rid])     # QFD-only rank row
                soc = wb["SOC"]
                self.assertEqual([soc.cell(r, 2).value for r in (1, 2, 3)], [E["soc_weights"][x] for x in DIMS])
                for i, rid in enumerate(drs, 6):
                    self.assertEqual(soc.cell(i, 1).value, rid)
                    self.assertEqual(tuple(soc.cell(i, c).value for c in (2, 3, 4)), E["ratings"][rid])
                    self.assertClose(soc.cell(i, 9).value, E["s"][rid])
                rk = wb["三種排序"]
                self.assertEqual((rk["B1"].value, rk["B2"].value), (E["integration_weights"]["alpha"],
                                                                    E["integration_weights"]["beta"]))
                pos = {rid: i for i, rid in enumerate(E["final_order"][d["method"]], 1)}
                for i, rid in enumerate(drs, 5):
                    v = [rk.cell(i, c).value for c in range(1, 10)]
                    self.assertEqual(v[0], rid)
                    for got, exp in zip(v[1:5], (E["q"][rid], E["s"][rid], E["m"][rid], E["p"][rid])):
                        self.assertClose(got, exp, rid)
                    self.assertEqual(v[5:8], [E["rank_qfd"][rid], E["rank_m"][rid], E["rank_p"][rid]], rid)
                    self.assertEqual(v[8], pos[rid])
                    rank = E["rank_m"] if d["method"] == "multiplicative_step12" else E["rank_p"]
                    mates = [x for x in E["final_order"][d["method"]] if rank[x] == rank[rid]]
                    self.assertEqual(rk.cell(i, 17).value,
                                     f"並列第 {rank[rid]} 名（{'、'.join(mates)}）" if len(mates) > 1 else "—", rid)
                dec = {r[0]: r[1] for r in wb["團隊決策"].iter_rows(min_row=2, max_col=2, values_only=True)}
                self.assertEqual(dec["決策編號"], f"SYN-TEST-{E['case_id']}")
                self.assertEqual(dec["採用方法"], METHOD_LABEL[d["method"]])
                self.assertEqual(dec["合成測試決策"], "是（非研究核准）")
                self.assertEqual(dec["最終排序"], " > ".join(E["final_order"][d["method"]]))

    @unittest.skipIf(ExcelCompiler is None, "pycel not installed (optional dev dependency)")
    def test_pycel_recalculation_reproduces_literals(self):
        for key, d in self.done.items():
            E = d["E"]
            with self.subTest(key):
                xl = ExcelCompiler(filename=d["export"]["xlsx"])
                drs, m = sorted(E["h"]), len(E["k"])
                for j, rid in enumerate(drs):
                    c = chr(ord("D") + j)
                    self.assertEqual(xl.evaluate(f"'QFD矩陣'!{c}{m + 4}"), E["h"][rid])
                    self.assertClose(xl.evaluate(f"'QFD矩陣'!{c}{m + 6}"), E["q"][rid])
                    self.assertEqual(xl.evaluate(f"'QFD矩陣'!{c}{m + 8}"), E["rank_qfd"][rid])
                    self.assertEqual(xl.evaluate(f"'QFD矩陣'!{c}{m + 9}"), "一致")
                self.assertEqual(xl.evaluate("SOC!C1"), "權重和=1")
                for i, rid in enumerate(drs, 6):
                    for col, n in zip("EFG", E["n"][rid]):
                        self.assertClose(xl.evaluate(f"SOC!{col}{i}"), n, f"{rid} n {col}")
                    self.assertClose(xl.evaluate(f"SOC!H{i}"), E["s"][rid])
                    self.assertEqual(xl.evaluate(f"SOC!J{i}"), "一致")
                self.assertEqual(xl.evaluate("'三種排序'!C1"), "α+β=1")
                for i, rid in enumerate(drs, 5):
                    for col, exp in zip("JKLM", (E["q"][rid], E["s"][rid], E["m"][rid], E["p"][rid])):
                        self.assertClose(xl.evaluate(f"'三種排序'!{col}{i}"), exp, f"{rid} {col}")
                    self.assertEqual(xl.evaluate(f"'三種排序'!N{i}"), E["rank_m"][rid], rid)
                    self.assertEqual(xl.evaluate(f"'三種排序'!O{i}"), E["rank_p"][rid], rid)
                    self.assertEqual(xl.evaluate(f"'三種排序'!P{i}"), "一致")

    @unittest.skipIf(ExcelCompiler is None, "pycel not installed (optional dev dependency)")
    def test_blank_editable_inputs_give_not_evaluated_never_zero(self):
        path = self.done["library"]["export"]["xlsx"]

        def fresh(addr, value):  # pycel: evaluate the input once, set it, then evaluate dependents
            xl = ExcelCompiler(filename=path)
            xl.evaluate(addr)
            xl.set_value(addr, value)
            return xl

        xl = fresh("'QFD矩陣'!D2", None)  # UR01 x DR01 blanked
        self.assertEqual(xl.evaluate("'QFD矩陣'!D8"), "未評估")
        self.assertEqual(xl.evaluate("'QFD矩陣'!E8"), 44)
        self.assertEqual([xl.evaluate(f"'QFD矩陣'!{c}10") for c in "DEFGH"], ["未評估"] * 5)  # Min–Max needs all
        self.assertEqual([xl.evaluate(f"'QFD矩陣'!{c}12") for c in "DEFGH"], ["—"] * 5)
        self.assertEqual([xl.evaluate(f"'三種排序'!{c}5") for c in "JLMNO"], ["未評估", "未評估", "未評估", "—", "—"])
        xl = fresh("SOC!B6", None)  # DR01 comprehensibility blanked
        self.assertEqual([xl.evaluate(f"SOC!{c}6") for c in "EHJ"], ["未評估", "未評估", "—"])
        self.assertEqual([xl.evaluate(f"'三種排序'!{c}5") for c in "KLMNOP"], ["未評估"] * 3 + ["—"] * 3)
        xl = fresh("SOC!B1", 0.3)  # weights no longer sum to 1
        self.assertEqual(xl.evaluate("SOC!C1"), "權重和≠1：不可計算")
        self.assertEqual([xl.evaluate(f"SOC!H{r}") for r in range(6, 11)], ["未評估"] * 5)
        xl = fresh("'三種排序'!B1", 0.7)  # α + β = 1.1
        self.assertEqual(xl.evaluate("'三種排序'!C1"), "α+β≠1：不可計算")
        self.assertEqual(xl.evaluate("'三種排序'!M6"), "未評估")
        xl = fresh("'QFD矩陣'!C2", 1)  # an edited k_i is flagged against the system value
        self.assertEqual([xl.evaluate(f"'QFD矩陣'!{c}8") for c in "DEFGH"], [21, 32, 13, 36, 24])
        self.assertEqual(xl.evaluate("'QFD矩陣'!F13"), "一致")
        self.assertEqual(xl.evaluate("'QFD矩陣'!D13"), "已修改")

    def test_pdf_text_ids_rankings_and_chosen_method(self):
        for key, d in self.done.items():
            E, res = d["E"], d["export"]
            with self.subTest(key):
                pages = pdf_pages(res["pdf"])
                self.assertEqual((res["page_size"], res["main_pages"], len(pages)), ("A3 landscape", 1, res["pages"]))
                foot = squash(f"case_id {E['case_id']} ｜ run_id {d['run_id']} ｜ 條件 B1 ｜ {METHOD_VERSION} ｜ "
                              f"決策 SYN-TEST-{E['case_id']} v1")
                for i, p in enumerate(pages, 1):
                    self.assertIn(foot, squash(p), f"footer page {i}")
                    self.assertIn("FINAL", p)
                    self.assertNotIn("DRAFT", p)
                main, appx = squash(pages[0]), squash(pages[1])
                for label in ("QFD-OnlyRanking(comparison)", "MultiplicativeJointAppraisal(M_j)",
                              "Weighted-AdditionScore(P_j)"):
                    self.assertIn(label, main)
                for label in ("QFD-only名次", "M名次", "P名次", "團隊選定方法位置"):
                    self.assertIn(label, appx)
                lab = squash(METHOD_LABEL[d["method"]])
                self.assertIn(f"FinalDesignRequirementRanking(by{lab})", main)
                self.assertIn(f"方法：{lab}", main)
                self.assertIn(f"採用方法{lab}", appx)
                self.assertIn("合成工程測試決策（非研究核准）", appx)
                for rid in sorted(E["h"]):  # M_j [rank] and P_j [rank] cells, 3 decimals
                    self.assertIn(f"{float(E['m'][rid]):.3f}[{E['rank_m'][rid]}]", main)
                    self.assertIn(f"{float(E['p'][rid]):.3f}[{E['rank_p'][rid]}]", main)
                # 03/01: ties are marked; a tied DR shows its shared competition rank + （並列）
                rank = E["rank_m"] if d["method"] == "multiplicative_step12" else E["rank_p"]
                tied = {rid: list(rank.values()).count(rank[rid]) > 1 for rid in rank}
                order = "".join(f"{rank[rid]}.{rid}" + ("（並列）" if tied[rid] else "")
                                for rid in E["final_order"][d["method"]])
                self.assertIn(order, re.sub(r"SOC\d\.\d\d", "", main))
                folder = LIBRARY_DIR if key == "library" else GARDEN_DIR
                pos = {rid: i for i, rid in enumerate(E["final_order"][d["method"]], 1)}
                for rid in sorted(E["h"]):
                    tag = "privacy" if (key, rid) == ("library", "DR03") else "—"
                    last = f"{rank[rid]}（並列）" if tied[rid] else pos[rid]
                    self.assertIn(appendix_row(E, folder, rid, last, tag), appx, rid)

    def test_both_deliverables_share_ids(self):
        for key, d in self.done.items():
            E, res = d["E"], d["export"]
            with self.subTest(key):
                info = read_json(Path(d["run_dir"]) / "run.json")
                wb = openpyxl.load_workbook(res["xlsx"])
                x = info_sheet(wb)
                self.assertEqual((x["case_id"], x["run_id"], x["method_version"], x["決策編號"], x["決策版本"]),
                                 (E["case_id"], info["run_id"], METHOD_VERSION, f"SYN-TEST-{E['case_id']}", "1"))
                self.assertEqual((res["case_id"], res["run_id"], res["decision_id"], res["decision_version"]),
                                 (x["case_id"], x["run_id"], x["決策編號"], x["決策版本"]))
                self.assertEqual(x["計算模組 SHA-256"], info["scoring_sha256"])
                self.assertIn(info["run_id"], wb.properties.title)
                with pymupdf.open(res["pdf"]) as doc:
                    self.assertEqual(doc.metadata["title"], f"SMPF_Quality_House {E['case_id']} {info['run_id']}")
                    self.assertEqual(doc.metadata["subject"], "FINAL")
                self.assertEqual(sorted(p.name for p in Path(res["pdf"]).parent.iterdir()),
                                 ["SMPF_Quality_House.pdf", "SMPF_Results.xlsx"])  # only the two deliverables

    def test_not_evaluated_is_never_rendered_as_zero(self):
        d = self.done["library"]
        wb = openpyxl.load_workbook(d["export"]["xlsx"])
        roof = {(r[0], r[1]): r for r in wb["屋頂Roof"].iter_rows(min_row=2, max_row=11, values_only=True)}
        self.assertEqual(len(roof), 10)  # every DR pair listed
        self.assertEqual(roof[("DR01", "DR02")][2:4], ("strong_positive", "◎ Strong +"))
        self.assertEqual(roof[("DR01", "DR03")][2:4], ("weak_negative", "× Weak −"))
        self.assertEqual(roof[("DR03", "DR04")][2:4], (None, "未評估"))      # listed but correlation null
        self.assertEqual(roof[("DR04", "DR05")][2:], (None, "未評估", None, "未評估"))  # never proposed
        for pair, row in roof.items():
            self.assertNotIn(0, row, pair)
        qm = wb["QFD矩陣"]
        self.assertEqual(qm["D3"].value, 0)        # UR02 x DR01: an explicitly evaluated 0 stays 0
        self.assertIsInstance(qm["D3"].value, int)
        appx_b = squash(pdf_pages(d["export"]["pdf"])[2])
        # 0.5.2: unassessed pairs are grouped per first DR (each pair still named, never shown as 0 / none)
        self.assertIn("DR03DR04,DR05未評估", appx_b)
        self.assertIn("DR04DR05未評估", appx_b)
        # the lowest-ranked DR keeps its mandatory review tag in both files
        drs = wb["設計要求DR"]
        tag_col = next(c for c in range(1, drs.max_column + 1) if drs.cell(1, c).value == "必備覆核標記")
        self.assertEqual(drs.cell(4, tag_col).value, "privacy")  # 0.6.0: column moved by the v0.10.7 A/B/C layout
        self.assertIn("DR03預約紀錄僅限本人查看privacy", squash(pdf_pages(d["export"]["pdf"])[1]))

    def test_excerpts_only_with_include_excerpts(self):
        d = self.done["garden"]
        texts = [e["deidentified_excerpt"] for e in read_json(GARDEN_DIR / "evidence.json")]
        ev = openpyxl.load_workbook(d["export"]["xlsx"])["證據Evidence"]
        self.assertEqual([ev.cell(i, 9).value for i in range(2, 5)], ["（未匯出摘錄）"] * 3)
        out = Path(d["run_dir"]) / "exports_with_excerpts"
        r = export_run(d["run_dir"], out_dir=out, include_excerpts=True)
        self.assertTrue(r["include_excerpts"])
        ev = openpyxl.load_workbook(r["xlsx"])["證據Evidence"]
        self.assertEqual([ev.cell(i, 9).value for i in range(2, 5)], texts)
        for pdf in (d["export"]["pdf"], r["pdf"]):  # the PDF never carries excerpts
            body = "".join(pdf_pages(pdf))
            for t in texts:
                self.assertNotIn(t, body)
        shutil.rmtree(out, ignore_errors=True)


class TestG34DraftExports(G34Assertions, TmpCase):
    def test_draft_before_decision_is_watermarked_and_final_is_refused(self):
        case, run = self.mas(GARDEN_DIR)
        review_until_blocked(run, case)
        self.assertEqual(run.requests()[0]["kind"], "method_selection")
        out = self.tmp / "draft_out"
        with self.assertRaises(ExportNotReady):
            export_run(run.run_dir, out_dir=out)
        self.assertFalse(out.exists() and any(out.iterdir()))  # nothing written by the refused export
        r = export_run(run.run_dir, out_dir=out, draft=True)
        self.assertEqual((r["status"], r["decision_id"], r["decision_version"]), ("DRAFT", None, None))
        self.assertEqual(sorted(p.name for p in out.iterdir()), ["SMPF_Quality_House_DRAFT.pdf", "SMPF_Results_DRAFT.xlsx"])
        pages = pdf_pages(r["pdf"])
        for i, p in enumerate(pages, 1):
            s = squash(p)
            self.assertIn("DRAFT草稿—非最終決策", s, f"watermark page {i}")
            self.assertIn("決策未決定v-", s)
            self.assertNotIn("FINAL", p)
        main, appx = squash(pages[0]), squash(pages[1])
        self.assertIn("FinalRanking：未決定（待設計團隊選擇方法）", main)
        self.assertIn("Finalranking：未決定", main)
        for rid in sorted(GARDEN["h"]):  # three rankings are computed and shown; final position is not decided
            self.assertIn(f"{float(GARDEN['m'][rid]):.3f}[{GARDEN['rank_m'][rid]}]", main)
            self.assertIn(f"{float(GARDEN['p'][rid]):.3f}[{GARDEN['rank_p'][rid]}]", main)
            self.assertIn(appendix_row(GARDEN, GARDEN_DIR, rid, "未決定"), appx, rid)
        with pymupdf.open(r["pdf"]) as doc:
            self.assertEqual(doc.metadata["subject"], "DRAFT")
        wb = openpyxl.load_workbook(r["xlsx"])
        self.assertTrue(info_sheet(wb)["狀態"].startswith("DRAFT"))
        self.assertIsNone(info_sheet(wb)["決策編號"])
        rk = wb["三種排序"]
        for i, rid in enumerate(sorted(GARDEN["h"]), 5):
            self.assertEqual(rk.cell(i, 9).value, "未決定")
            self.assertEqual([rk.cell(i, c).value for c in (6, 7, 8)],
                             [GARDEN["rank_qfd"][rid], GARDEN["rank_m"][rid], GARDEN["rank_p"][rid]])
        self.assertEqual(wb["團隊決策"]["B2"].value, "尚無設計團隊決策：三種排序已計算，最終方法未選定（DRAFT）")
        # after the (synthetic) decision the official files carry no watermark
        review_until_blocked(run, case, method_decision=test_decision(case, "multiplicative_step12"))
        f = export_run(run.run_dir, out_dir=out)
        self.assertEqual(f["status"], "FINAL")
        self.assertTrue(all("DRAFT" not in p for p in pdf_pages(f["pdf"])))
        self.assertEqual(len(list(out.iterdir())), 4)  # draft copies are kept beside the final files

    def test_no_export_at_all_before_g4(self):
        def edit(files):
            files["soc_assessments.json"][0]["status"] = "abstain"
        case, run = self.mas(self.variant(LIBRARY_DIR, "lib_abstain", edit))
        review_until_blocked(run, case)
        self.assertEqual(run.state()["phase"], "G3")
        for draft in (False, True):
            with self.assertRaises(ExportNotReady):
                export_run(run.run_dir, draft=draft)


def write_large_case(folder: Path, n: int) -> Path:
    """Generated fictional case with n DRs (3 URs) for layout tests. IDs DR001…"""
    folder.mkdir(parents=True)
    cid = f"SYN_G34_LAYOUT_{n}"
    cycle = (1, 3, 5, 7, 9)
    needs = [("UR01", 1), ("UR02", 2), ("UR03", 3)]
    files = {
        "run_config.json": {"case_id": cid, "type": "SYNTHETIC_ENGINEERING_ONLY",
                            "scenario": f"虛構工程測試：{n} 項設計要求版面", "status": "ENGINEERING_TEST_ONLY",
                            "soc_weights": {"comprehensibility": 0.2, "manageability": 0.3, "meaningfulness": 0.5},
                            "integration_weights": {"alpha": 0.6, "beta": 0.4}},
        "evidence.json": [{"evidence_id": f"E00{i}", "case_id": cid, "source_type": "other",
                           "deidentified_excerpt": f"虛構句子{i}", "source_locator": f"SYNTHETIC:layout:{i}",
                           "consent_status": "approved_for_processing", "status": "ready"} for i in (1, 2, 3)],
        "structured_needs.json": [{"case_id": cid, "need_id": nid, "text": f"虛構需求{i}", "importance": k,
                                   "experience_level": "behavioral", "design_category": "use",
                                   "evidence_ids": [f"E00{i}"], "status": "approved"}
                                  for i, (nid, k) in enumerate(needs, 1)],
        "qfd_requirements.json": [], "soc_assessments.json": []}
    for j in range(1, n + 1):
        rid, rel = f"DR{j:03d}", (cycle[j % 5], cycle[(j // 5) % 5], 0)
        linked = [nid for (nid, _), s in zip(needs, rel) if s]
        files["qfd_requirements.json"].append({
            "case_id": cid, "requirement_id": rid, "requirement_text": f"虛構設計要求{j}", "linked_need_ids": linked,
            "evidence_ids": [f"E00{x[-1]}" for x in linked], "status": "approved",
            "relations": [{"need_id": nid, "strength": s, "direction": "positive" if s else "none"}
                          for (nid, _), s in zip(needs, rel)]})
        files["soc_assessments.json"].append({
            "case_id": cid, "requirement_id": rid, "evidence_ids": ["E001"], "status": "approved",
            "system_level_rationale": "虛構", "ratings": {"comprehensibility": 1 + j % 7,
                                                        "manageability": 1 + (3 * j) % 7,
                                                        "meaningfulness": 1 + (5 * j) % 7}})
    for name, obj in files.items():
        (folder / name).write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
    return folder


class TestG34PageGrowth(TmpCase):
    """pdf.py: 'Content is never truncated … the page grows A3 -> A2 -> A1 (landscape)
    before design requirements are split over continuation pages.'"""

    def test_page_grows_instead_of_truncating(self):
        for n, size, main_pages in ((14, "A3 landscape", 1), (36, "A2 landscape", 1), (100, "A1 landscape", 2)):
            with self.subTest(n=n):
                case, run = self.mas(write_large_case(self.tmp / f"layout{n}", n))
                review_until_blocked(run, case, method_decision=test_decision(case))
                self.assertEqual(run.state()["status"], "completed")
                pri = mem(run, "stage4/prioritization")
                run.close()
                r = export_run(run.run_dir)
                self.assertEqual((r["page_size"], r["main_pages"]), (size, main_pages))
                with pymupdf.open(r["pdf"]) as doc:
                    w, h = PAGE[size]
                    self.assertAlmostEqual(doc[0].rect.width, w, delta=0.5)
                    self.assertAlmostEqual(doc[0].rect.height, h, delta=0.5)
                    main = [doc[i].get_text() for i in range(main_pages)]
                    # B-3 regression: nothing is drawn outside the page (Output box clamped)
                    for i in range(main_pages):
                        outside = [wd[4] for wd in doc[i].get_text("words")
                                   if wd[1] < -0.5 or wd[3] > h + 0.5 or wd[0] < -0.5 or wd[2] > w + 0.5]
                        self.assertEqual(outside, [], f"page {i + 1}")
                ids = [f"DR{j:03d}" for j in range(1, n + 1)]
                # a DR's columns show its ID in the HOWs, SOC and joint header rows (>= 3 times); the Output
                # box lists the full final order once on every main page
                counts = [Counter(re.findall(r"\bDR\d{3}\b", t)) for t in main]
                cols = [{rid for rid, c in cnt.items() if c >= 3} for cnt in counts]
                self.assertEqual(set().union(*cols), set(ids))                   # every DR has its columns
                self.assertEqual(sum(len(x) for x in cols), n)                   # on exactly one main page
                # the Output box lists the full order, or what fits plus a pointer to Appendix A
                for cnt, t in zip(counts, main):
                    if "完整排序見附頁A" not in squash(t):
                        self.assertEqual(set(cnt), set(ids))
                if main_pages > 1:
                    self.assertIn(f"（設計要求 1/{main_pages}）", main[0])
                rk = openpyxl.load_workbook(r["xlsx"])["三種排序"]
                rows = {x["requirement_id"]: x for x in pri["requirements"]}
                for i, rid in enumerate(ids, 5):
                    self.assertEqual(rk.cell(i, 1).value, rid)
                    self.assertAlmostEqual(rk.cell(i, 5).value, rows[rid]["step13_weighted_additive_score"], places=12)
                    self.assertEqual(rk.cell(i, 8).value, rows[rid]["weighted_additive_rank"])


if __name__ == "__main__":
    unittest.main()
