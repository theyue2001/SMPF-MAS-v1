"""Development-test weights (RD-DEVW-20261113): SOC 1:1:1 and alpha/beta 0.5/0.5.

SYNTHETIC ENGINEERING TESTS ONLY. They check weight validation, calculation and hand-off with the
existing synthetic cases; they say nothing about real-case validity or about which weights a design
team would choose.
"""
import json
import math
import unittest

from smpf_mas import dev_weights, scoring
from smpf_mas.baseline import run_single_llm
from smpf_mas.agents.backends import FileBackend
from smpf_mas.cases import load_case
from smpf_mas.reviewer import review_until_blocked
from smpf_mas.util import ROOT, read_json
from smpf_mas.workflow import DecisionError, _validate_weight_approval

from tests.helpers import SYN, TmpCase, log_events, test_decision

RANKS = ("qfd_only_rank", "multiplicative_rank", "weighted_additive_rank")


def dev_config(provenance="synthetic_test_reviewer"):
    rec = dev_weights.approvals("synthetic-script", "synthetic_test_reviewer", "synthetic", provenance)
    return {"soc_weights_approval": rec["soc_weights_approval"],
            "integration_weights_approval": rec["integration_weights_approval"]}


class TestValidation(unittest.TestCase):
    def test_ratio_1_1_1_is_full_precision_and_sums_to_one(self):
        w = dev_weights.normalize_ratio(dev_weights.SOC_RATIO)
        self.assertEqual(set(w), set(scoring.SOC_DIMS))
        self.assertEqual(set(w.values()), {1 / 3})
        self.assertNotEqual(w["comprehensibility"], 0.33)
        self.assertTrue(math.isclose(sum(w.values()), 1.0, abs_tol=1e-12))
        self.assertEqual(scoring.validate_weights(w, scoring.SOC_DIMS), [1 / 3] * 3)

    def test_truncated_thirds_are_rejected_by_the_existing_check(self):
        with self.assertRaises(ValueError):
            scoring.validate_weights({k: 0.33 for k in scoring.SOC_DIMS}, scoring.SOC_DIMS)

    def test_ratio_must_be_sane(self):
        for bad in ({}, {"a": 0, "b": 0}, {"a": -1, "b": 2}):
            with self.assertRaises(ValueError):
                dev_weights.normalize_ratio(bad)

    def test_the_two_sets_are_checked_independently(self):
        rec = dev_weights.approvals("r")
        _validate_weight_approval(rec["soc_weights_approval"], "soc_weights")
        _validate_weight_approval(rec["integration_weights_approval"], "integration_weights")
        bad_soc = json.loads(json.dumps(rec["soc_weights_approval"]))
        bad_soc["weights"]["meaningfulness"] = 0.4
        with self.assertRaises(DecisionError):
            _validate_weight_approval(bad_soc, "soc_weights")
        _validate_weight_approval(rec["integration_weights_approval"], "integration_weights")  # unaffected
        bad_ab = json.loads(json.dumps(rec["integration_weights_approval"]))
        bad_ab["weights"] = {"alpha": 0.5, "beta": 0.6}
        with self.assertRaises(DecisionError):
            _validate_weight_approval(bad_ab, "integration_weights")
        _validate_weight_approval(rec["soc_weights_approval"], "soc_weights")  # unaffected

    def test_records_carry_source_version_and_the_development_marker(self):
        rec = dev_weights.approvals("r")
        for r in rec.values():
            self.assertEqual(r["parameter_status"], "development_test")
            self.assertEqual(r["weights_version"], dev_weights.VERSION)
            self.assertEqual(r["decision_id"], dev_weights.DECISION_ID)
            self.assertEqual(r["approved_by_role"], "researcher")
            self.assertIn("DEVELOPMENT TEST", r["note"])
        self.assertEqual(rec["soc_weights_approval"]["source_ratio"], dev_weights.SOC_RATIO)
        self.assertEqual(rec["integration_weights_approval"]["weights"], {"alpha": 0.5, "beta": 0.5})

    def test_example_payload_file_matches_the_module(self):
        path = ROOT / "configs" / "examples" / "dev_test_weights.payload.json"
        self.assertEqual(read_json(path), json.loads(json.dumps(dev_weights.approvals("researcher"))))

    def test_formulas_and_calculator_are_untouched(self):
        self.assertEqual(scoring.scoring_file_digest(), scoring.PINNED_SHA256)


class TestG3G4WithDevWeights(TmpCase):
    def run_b(self, folder, cfg):
        case = load_case(folder)
        be = FileBackend(case.fixture_dir, "synthetic_fixture")
        from smpf_mas.workflow import MASRun
        run = MASRun.create(case, "B1", be, cfg, self.runs)
        method = "multiplicative_step12"
        d = test_decision(case, method, soc_weights=cfg["soc_weights_approval"]["weights"],
                          integration_weights=cfg["integration_weights_approval"]["weights"])
        review_until_blocked(run, case, method_decision=d)
        return case, run

    def test_g3_g4_use_the_dev_weights_and_all_three_rankings_are_computed(self):
        cfg = dev_config()
        case, run = self.run_b(SYN[0], cfg)
        self.assertEqual(run.state()["status"], "completed")
        mem = run.ctx.memory
        soc = mem.get("human", case.case_id, "stage3/soc_calc")
        self.assertTrue(math.isclose(sum(soc["weights"].values()), 1.0, abs_tol=1e-9))
        for rid, s_j in soc["s"].items():
            mean = sum(soc["normalized"][d][rid] for d in scoring.SOC_DIMS) / 3
            self.assertAlmostEqual(s_j, mean, places=12)  # equal weights = plain mean of the three dimensions
        pri = mem.get("human", case.case_id, "stage4/prioritization")
        self.assertEqual(pri["integration_weights"], {"alpha": 0.5, "beta": 0.5})
        for r in pri["requirements"]:
            for f in RANKS:
                self.assertIn(f, r)
            self.assertAlmostEqual(r["step13_weighted_additive_score"],
                                   0.5 * r["qfd_normalized"] + 0.5 * r["soc_weighted"], places=12)
        # source / version are recorded in the run
        pre = [e for e in log_events(run, "preregistered_human_record") if e["details"].get("kind")]
        self.assertEqual({e["details"]["parameter_status"] for e in pre}, {"development_test"})
        self.assertEqual({e["details"]["weights_version"] for e in pre}, {dev_weights.VERSION})
        for key in ("human/weights/soc", "human/weights/integration"):
            self.assertEqual(mem.get("human", case.case_id, key)["parameter_status"], "development_test")

    def test_single_llm_and_mas_with_the_same_weights_give_identical_scores(self):
        cfg = dev_config()
        case, run = self.run_b(SYN[0], cfg)
        a = run_single_llm(case, FileBackend(case.fixture_dir, "synthetic_fixture"), cfg, self.runs)
        self.assertEqual(a["status"], "completed")
        b = run.ctx.memory.get("human", case.case_id, "stage4/prioritization")["requirements"]
        by_id = {r["requirement_id"]: r for r in a["rankings"]}
        for r in b:
            for f in ("step13_weighted_additive_score", "step12_multiplicative_joint_strength", *RANKS):
                self.assertEqual(by_id[r["requirement_id"]][f], r[f], f)

    def test_exports_label_the_weights_as_development_test(self):
        from smpf_mas.exports.runner import export_run
        case, run = self.run_b(SYN[0], dev_config())
        out = export_run(run.run_dir, self.tmp / "exp")
        self.assertTrue(out)

    def test_exports_say_development_test_result_on_both_files(self):
        """0.5.1: both weight approvals are development-test parameters -> the PDF and the workbook are labelled."""
        import openpyxl
        from smpf_mas.exports.model import collect
        from smpf_mas.exports.runner import export_run
        case, run = self.run_b(SYN[0], dev_config())
        self.assertTrue(collect(run.ctx, run.run_dir)["dev_test"])
        out = export_run(run.run_dir, self.tmp / "exp2")
        xlsx = next(p for p in map(str, out.values() if isinstance(out, dict) else out) if str(p).endswith(".xlsx"))
        ws = openpyxl.load_workbook(xlsx)["說明"]
        text = " ".join(str(c.value) for row in ws.iter_rows() for c in row if c.value)
        self.assertIn("開發測試結果", text)
        self.assertIn("非正式研究證據", text)


if __name__ == "__main__":
    unittest.main()
