"""smpf_mas.sensitivity: descriptive α sensitivity of the Step-13 ranking.

Expected ranks are hand-derived literals (P_j(α) = S_j + α(Q_j − S_j) from the
fractions in tests/test_g34_calculations.py; breakpoints for SYN_G34_LIBRARY at
α = 121/451, 88/153, 143/228, 484/679, 11/15). The module must call the pinned
scoring.integrate, write nothing to the run, and change no weight or decision.
"""
import argparse
import hashlib
import io
import json
import sqlite3
import unittest
from contextlib import redirect_stdout
from fractions import Fraction as F
from pathlib import Path
from unittest import mock

import openpyxl

from smpf_mas import scoring, sensitivity
from smpf_mas.exports.runner import export_run
from smpf_mas.reviewer import review_until_blocked

from tests.helpers import TmpCase, decide
from tests.test_g34_calculations import GARDEN_DIR, LIBRARY_DIR, complete_run, mem

try:
    import pymupdf
except ImportError:  # pragma: no cover
    import fitz as pymupdf

LIB_APPROVED = {"DR01": 3, "DR02": 1, "DR03": 5, "DR04": 2, "DR05": 4}           # α = 0.6
LIB_ORDER = {  # rank vectors between the breakpoints
    "a": {"DR01": 5, "DR02": 1, "DR03": 4, "DR04": 2, "DR05": 3},                # 0 ≤ α < 121/451
    "b": {"DR01": 4, "DR02": 1, "DR03": 5, "DR04": 2, "DR05": 3},                # 121/451 < α < 88/153
    "c": LIB_APPROVED,                                                           # 88/153 < α < 143/228
    "d": {"DR01": 2, "DR02": 1, "DR03": 5, "DR04": 3, "DR05": 4},                # 143/228 < α < 484/679
    "e": {"DR01": 1, "DR02": 2, "DR03": 5, "DR04": 4, "DR05": 3},                # 11/15 < α < 1
    "f": {"DR01": 1, "DR02": 2, "DR03": 5, "DR04": 4, "DR05": 2},                # α = 1 (Q tie DR02 = DR05)
}
LIB_ALPHAS = [0.0, 0.25, 0.5, 0.6, 0.7, 0.75, 1.0]
LIB_EXPECT = ["a", "a", "b", "c", "d", "e", "f"]
GARDEN_APPROVED = {"DR01": 4, "DR02": 3, "DR03": 2, "DR04": 1}                   # α = 0.3
GARDEN_EXPECT = {0.0: {"DR01": 4, "DR02": 2, "DR03": 2, "DR04": 1},              # S tie 7/12 (3,6,6 vs 6,4,2)
                 0.3: GARDEN_APPROVED,
                 0.5: {"DR01": 1, "DR02": 4, "DR03": 2, "DR04": 3},
                 1.0: {"DR01": 1, "DR02": 3, "DR03": 2, "DR04": 3}}              # Q tie 0 (DR02 = DR04)
GARDEN_P_HALF = {"DR01": F(13, 24), "DR02": F(7, 24), "DR03": F(445, 1032), "DR04": F(19, 48)}


def run_cli(argv) -> tuple[int, dict]:
    parser = argparse.ArgumentParser(prog="smpf_mas")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sensitivity.register(sub)
    args = parser.parse_args(argv)
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = args.fn(args)
    return rc, json.loads(buf.getvalue())


def run_fingerprint(run_dir: Path) -> tuple:
    """Memory entries (not the read-audit table) + execution log bytes."""
    con = sqlite3.connect(str(run_dir / "memory.sqlite"))
    try:
        rows = con.execute("SELECT key, version, payload_hash FROM entries ORDER BY id").fetchall()
    finally:
        con.close()
    return rows, hashlib.sha256((run_dir / "execution_log.jsonl").read_bytes()).hexdigest()


class _Completed(TmpCase):
    @classmethod
    def setUpClass(cls):
        cls._holder = TmpCase(methodName="setUp")
        cls._holder.setUp()
        _, lib = complete_run(cls._holder, LIBRARY_DIR, "weighted_additive_step13")
        _, gar = complete_run(cls._holder, GARDEN_DIR, "multiplicative_step12")
        lib.close()
        gar.close()
        cls.lib, cls.garden = lib.run_dir, gar.run_dir

    @classmethod
    def tearDownClass(cls):
        cls._holder.tearDown()

    def setUp(self):
        pass

    def tearDown(self):
        pass


class TestSensitivity(_Completed):
    def test_library_ranks_shifts_top1_and_stable_runs(self):
        out = sensitivity.analyze(self.lib, [1, 0.75, 0.7, 0.6, 0.5, 0.25, 0])  # order of input does not matter
        self.assertEqual(out["alphas"], LIB_ALPHAS)
        self.assertEqual(out["approved_integration_weights"], {"alpha": 0.6, "beta": 0.4})
        self.assertEqual(out["reference_ranks"]["weighted_additive_step13_at_approved_alpha"], LIB_APPROVED)
        self.assertEqual(out["reference_ranks"]["qfd_only"], {"DR01": 1, "DR02": 2, "DR03": 5, "DR04": 4, "DR05": 2})
        self.assertEqual(out["reference_ranks"]["multiplicative_step12"],
                         {"DR01": 4, "DR02": 1, "DR03": 5, "DR04": 2, "DR05": 3})
        for item, a, key in zip(out["per_alpha"], LIB_ALPHAS, LIB_EXPECT):
            with self.subTest(alpha=a):
                exp = LIB_ORDER[key]
                self.assertEqual((item["alpha"], item["ranks"]), (a, exp))
                self.assertAlmostEqual(item["alpha"] + item["beta"], 1.0, places=12)
                self.assertEqual(item["rank_shift_vs_approved"], {r: exp[r] - LIB_APPROVED[r] for r in exp})
                self.assertEqual(item["same_order_as_approved"], key == "c")
                self.assertEqual(item["top1"], ["DR01"] if key in "ef" else ["DR02"])
        self.assertEqual(out["per_alpha"][0]["rank_shift_vs_approved"],
                         {"DR01": 2, "DR02": 0, "DR03": -1, "DR04": 0, "DR05": -1})
        self.assertEqual(out["per_alpha"][-1]["order"], [["DR01"], ["DR02", "DR05"], ["DR04"], ["DR03"]])
        self.assertEqual([(r["alpha_from"], r["alpha_to"]) for r in out["stable_order_runs"]],
                         [(0.0, 0.25), (0.5, 0.5), (0.6, 0.6), (0.7, 0.7), (0.75, 0.75), (1.0, 1.0)])
        self.assertEqual(out["order_changes_between"], [[0.25, 0.5], [0.5, 0.6], [0.6, 0.7], [0.7, 0.75], [0.75, 1.0]])
        self.assertEqual(out["final_method"], "weighted_additive_step13")
        self.assertIn("approved α=0.6", out["final_method_note"])

    def test_cli_step_grid_is_explicit(self):
        rc, out = run_cli(["sensitivity", str(self.lib), "--step", "0.1"])
        self.assertEqual(rc, 0)
        self.assertEqual(out["alphas"], [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0])
        exp = ["a"] * 3 + ["b"] * 3 + ["c", "d", "e", "e", "f"]
        self.assertEqual([x["ranks"] for x in out["per_alpha"]], [LIB_ORDER[k] for k in exp])
        self.assertEqual([(r["alpha_from"], r["alpha_to"]) for r in out["stable_order_runs"]],
                         [(0.0, 0.2), (0.3, 0.5), (0.6, 0.6), (0.7, 0.7), (0.8, 0.9), (1.0, 1.0)])
        rc, out = run_cli(["sensitivity", str(self.lib), "--alphas", "0, 0.6 ,1"])
        self.assertEqual((rc, out["alphas"]), (0, [0.0, 0.6, 1.0]))
        self.assertEqual(sensitivity.alphas_from_step(0.3), [0.0, 0.3, 0.6, 0.9])  # 1 is not reached, not appended

    def test_garden_ties_and_multiplicative_final_method(self):
        out = sensitivity.analyze(self.garden, [0, 0.3, 0.5, 1])
        self.assertEqual(out["approved_integration_weights"], {"alpha": 0.3, "beta": 0.7})
        for item in out["per_alpha"]:
            self.assertEqual(item["ranks"], GARDEN_EXPECT[item["alpha"]], item["alpha"])
        half = out["per_alpha"][2]
        for rid, p in GARDEN_P_HALF.items():
            self.assertAlmostEqual(half["scores"][rid], float(p), places=12)
        self.assertEqual(out["per_alpha"][0]["order"], [["DR04"], ["DR02", "DR03"], ["DR01"]])
        self.assertEqual(out["per_alpha"][0]["top1"], ["DR04"])
        self.assertEqual(out["per_alpha"][2]["top1"], ["DR01"])
        self.assertEqual(out["per_alpha"][3]["order"], [["DR01"], ["DR03"], ["DR02", "DR04"]])
        self.assertEqual(out["final_method"], "multiplicative_step12")
        self.assertIn("does not affect the final order", out["final_method_note"])
        self.assertEqual(out["method_decision_id"], "SYN-TEST-SYN_G34_GARDEN")

    def test_scores_come_from_the_pinned_integrate(self):
        with mock.patch.object(scoring, "integrate", wraps=scoring.integrate) as spy:
            out = sensitivity.analyze(self.garden, [0.1, 0.9])
        self.assertEqual(spy.call_count, 3)  # approved-α integrity check + one per α
        self.assertEqual([c.args[2] for c in spy.call_args_list][1:], [{"alpha": 0.1, "beta": 0.9},
                                                                        {"alpha": 0.9, "beta": 1 - 0.9}])
        self.assertEqual(out["formula_module_sha256"], scoring.PINNED_SHA256)

    def test_read_only_and_changes_no_decision(self):
        for run_dir in (self.lib, self.garden):
            before = run_fingerprint(Path(run_dir))
            out = sensitivity.analyze(run_dir, [0, 0.5, 1])
            self.assertEqual(run_fingerprint(Path(run_dir)), before)
            self.assertFalse(out["changes_approved_weights"])
            self.assertFalse(out["changes_final_method"])
            self.assertFalse(out["official_deliverable"])
            self.assertIn("does not change the approved SOC weights or α/β", out["statement"])
            self.assertIn("不更動已核准的 SOC 權重與 α/β", out["statement_zh"])

    def test_invalid_alpha_input_is_refused(self):
        for bad in ([], [-0.1], [1.5], [float("nan")], [True], ["0.5"], None, "0.5"):
            with self.subTest(bad=bad), self.assertRaises(sensitivity.SensitivityError):
                sensitivity.analyze(self.lib, bad)
        for bad in (0, -0.1, 1.5, float("inf")):
            with self.subTest(step=bad), self.assertRaises(sensitivity.SensitivityError):
                sensitivity.alphas_from_step(bad)
        rc, out = run_cli(["sensitivity", str(self.lib), "--alphas", "0,x"])
        self.assertEqual(rc, 2)
        self.assertIn("comma-separated", out["error"])
        rc, out = run_cli(["sensitivity", str(self.lib), "--alphas", "0,1.2"])
        self.assertEqual(rc, 2)
        with redirect_stdout(io.StringIO()), mock.patch("sys.stderr", io.StringIO()):
            for argv in (["sensitivity", str(self.lib)],                              # no hidden default grid
                         ["sensitivity", str(self.lib), "--alphas", "0", "--step", "0.5"]):
                with self.assertRaises(SystemExit):
                    run_cli(argv)

    def test_not_part_of_the_official_deliverables(self):
        r = export_run(self.lib, out_dir=Path(self.lib) / "exports_check")
        wb = openpyxl.load_workbook(r["xlsx"])
        self.assertFalse([s for s in wb.sheetnames if "敏感" in s or "sensit" in s.lower()])
        with pymupdf.open(r["pdf"]) as doc:
            text = "".join(p.get_text() for p in doc).lower()
        self.assertNotIn("sensitivity", text)
        self.assertNotIn("敏感度", text)


class TestSensitivityRefusal(TmpCase):
    def test_refused_before_g4_computation(self):
        def edit(files):
            files["soc_assessments.json"][0]["status"] = "abstain"
        case, run = self.mas(self.variant(LIBRARY_DIR, "lib_abstain", edit))
        review_until_blocked(run, case)
        self.assertEqual(run.state()["phase"], "G3")
        self.assertIsNone(mem(run, "stage4/prioritization"))
        run.close()
        with self.assertRaises(sensitivity.SensitivityError):
            sensitivity.analyze(run.run_dir, [0.5])
        rc, out = run_cli(["sensitivity", str(run.run_dir), "--alphas", "0.5"])
        self.assertEqual(rc, 2)
        self.assertIn("not computed", out["error"])

    def test_stale_prioritization_after_revision_is_refused(self):
        case, run = self.mas(GARDEN_DIR)
        review_until_blocked(run, case)
        decide(run, "request_revision", target_stage="stage3")  # back to Stage 3: stored P is no longer current
        self.assertEqual(run.state()["phase"], "stage3")
        self.assertIsNotNone(mem(run, "stage4/prioritization"))
        run.close()
        with self.assertRaises(sensitivity.SensitivityError) as cm:
            sensitivity.analyze(run.run_dir, [0.5])
        self.assertIn("not current", str(cm.exception))

    def test_works_before_the_method_decision_and_says_so(self):
        case, run = self.mas(GARDEN_DIR)
        review_until_blocked(run, case)  # stops at the design-team decision
        self.assertEqual(run.requests()[0]["kind"], "method_selection")
        run.close()
        out = sensitivity.analyze(run.run_dir, [0.3])
        self.assertIsNone(out["final_method"])
        self.assertEqual((out["run_phase"], out["run_status"]), ("G4", "awaiting_human"))
        self.assertIn("does not select a method", out["final_method_note"])
        self.assertEqual(out["per_alpha"][0]["ranks"], GARDEN_APPROVED)


if __name__ == "__main__":
    unittest.main()
