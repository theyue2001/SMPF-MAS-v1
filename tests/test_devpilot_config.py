"""Engine 0.11.2: the per-case development-pilot configs generated from the researcher-approved record
RD-DEVPILOT-SOCW-20261122. No real interview data is read; weights are parameters, not scores."""
import copy
import json
import unittest

from smpf_mas import dev_weights, scoring
from smpf_mas.exports.model import EVIDENCE_PROVENANCE_ZH
from smpf_mas.pilot import core, environment as envmod, mechanisms
from smpf_mas.schema import validate_named
from smpf_mas.util import ROOT, read_json
from smpf_mas.workflow import _validate_method_decision, _validate_weight_approval, validate_config

from tests import pilot_smoke_driver as drv
from tests.helpers import TmpCase

CASES = ("TEST_G_INTERVIEW15", "DEV2_AC_INTERVIEW8")
APPROVED = ROOT / "configs" / "approved" / "devpilot_soc_weights_v1.APPROVED.json"
M = "multiplicative_step12"


def cfg_of(case):
    return read_json(ROOT / "configs" / f"pilot_v0108_{case}.json")


class TestGeneratedConfigs(unittest.TestCase):
    def test_reproducible_from_the_approved_record_and_the_template_is_untouched(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("mk", ROOT / "tools" / "make_devpilot_configs.py")
        mk = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mk)
        self.assertEqual(mk.main(["--check"]), 0)
        t = read_json(ROOT / "configs" / "pilot_v0108_TEMPLATE.json")
        for key in ("soc_weights_approval", "integration_weights_approval", "method_decision"):
            self.assertIsNone(t[key])
        self.assertNotIn("evaluation_mode", t)

    def test_parameters_are_exactly_the_approved_ones(self):
        full = dev_weights.normalize_ratio({"comprehensibility": 1, "manageability": 1, "meaningfulness": 1})
        for case in CASES:
            c = cfg_of(case)
            self.assertEqual(c["soc_weights_approval"]["weights"], full)
            self.assertEqual(set(full.values()), {1 / 3})  # full precision, not 0.33
            self.assertEqual(c["soc_weights_approval"]["source_ratio"], {"comprehensibility": 1, "manageability": 1,
                                                                         "meaningfulness": 1})
            self.assertEqual(c["integration_weights_approval"]["weights"], {"alpha": 0.5, "beta": 0.5})
            md = c["method_decision"]
            self.assertEqual(md["method"], M)
            self.assertEqual((md["soc_weights"], md["integration_weights"]),
                             (c["soc_weights_approval"]["weights"], c["integration_weights_approval"]["weights"]))
            self.assertTrue(md["preregistered"])
            self.assertNotIn("synthetic_test_only", md)
            for rec in (c["soc_weights_approval"], c["integration_weights_approval"]):
                self.assertEqual((rec["decision_id"], rec["provenance"], rec["parameter_status"]),
                                 ("RD-DEVPILOT-SOCW-20261122", "preregistered", "development_test"))
            self.assertEqual(md["decision_id"], "RD-DEVPILOT-SOCW-20261122")

    def test_alternative_scenario_is_not_implemented_or_present(self):
        for case in CASES:
            c = cfg_of(case)
            self.assertNotIn(0.4, c["soc_weights_approval"]["weights"].values())
            self.assertNotIn("scenario", " ".join(c.keys()).lower())

    def test_development_mode_not_frozen_not_formal(self):
        for case in CASES:
            c = cfg_of(case)
            self.assertEqual(c["evaluation_mode"], "DEVELOPMENT")
            self.assertFalse(c["frozen"])
            self.assertFalse(c["formal_evaluation"])
            self.assertFalse(c["synthetic_test_only"])
            self.assertEqual(c["handbook_rules"], "v0.10.8")
            self.assertEqual(c["intended_case_id"], case)

    def test_evidence_provenance_declarations(self):
        self.assertEqual(cfg_of("TEST_G_INTERVIEW15")["evidence_provenance"], "simulated_interview_evidence")
        self.assertEqual(cfg_of("DEV2_AC_INTERVIEW8")["evidence_provenance"], "research_data_per_intake")
        enum = read_json(ROOT / "smpf_mas" / "schemas" / "experiment_config.schema.json")["properties"][
            "evidence_provenance"]["enum"]
        self.assertEqual(set(enum), set(EVIDENCE_PROVENANCE_ZH))
        bad = dict(cfg_of("DEV2_AC_INTERVIEW8"), evidence_provenance="authentic")
        with self.assertRaises(ValueError):
            validate_config(bad)

    def test_validation_and_records_pass_the_engine_checks(self):
        for case in CASES:
            c = cfg_of(case)
            self.assertEqual(validate_config(c)["intended_case_id"], case)
            _validate_weight_approval(c["soc_weights_approval"], "soc_weights")
            _validate_weight_approval(c["integration_weights_approval"], "integration_weights")
            _validate_method_decision(c["method_decision"])
            self.assertEqual(validate_named("method_selection_decision", c["method_decision"]), [])
            scoring.validate_weights(c["soc_weights_approval"]["weights"], scoring.SOC_DIMS)
            scoring.validate_weights(c["integration_weights_approval"]["weights"], ("alpha", "beta"))

    def test_a_b1_b2_receive_identical_parameters_within_each_case(self):
        for case in CASES:
            c = validate_config(cfg_of(case))
            specs = mechanisms.build_variants(c, ["A", "B1", "B2"], None, "real")
            keys = ("soc_weights_approval", "integration_weights_approval", "method_decision", "evaluation_mode",
                    "handbook_rules", "csi_rules", "semantic_qc", "frozen", "evidence_provenance")
            ref = specs[0]["config"]
            for s in specs[1:]:
                self.assertEqual({k: s["config"].get(k) for k in keys}, {k: ref.get(k) for k in keys})
                self.assertEqual(s["config"], ref)  # the whole config, not only the parameters
                self.assertEqual(s["config_delta"], {})

    def test_the_two_cases_differ_only_where_they_must(self):
        a, b = cfg_of(CASES[0]), cfg_of(CASES[1])
        diff = {k for k in set(a) | set(b) if a.get(k) != b.get(k)}
        self.assertEqual(diff, {"config_id", "intended_case_id", "evidence_provenance", "description"})


class TestPilotInitSupport(TmpCase):
    def setUp(self):
        super().setUp()
        self._roots = envmod.PROTECTED_ROOTS
        envmod.PROTECTED_ROOTS = ("07_Pilot_Cases",)
        self.case = drv.make_case(self.tmp / "case_syn01")
        self.cfg_path = drv.make_config(self.case, self.tmp / "cfg.json")

    def tearDown(self):
        envmod.PROTECTED_ROOTS = self._roots
        super().tearDown()

    def test_dry_run_checks_everything_and_writes_nothing(self):
        root = self.tmp / "pilots"
        out = core.init_pilot("PIL-DRY", self.case, self.cfg_path, ["A", "B1", "B2"], root=root,
                              orchestrator_model="test-model", dry_run=True)
        self.assertTrue(out["dry_run"])
        self.assertEqual([v["variant_id"] for v in out["variants"]], ["A", "B1", "B2"])
        self.assertTrue(out["ranking_policy"]["enforced"])
        self.assertIn("SYNTHETIC_EVIDENCE_DECLARED", [f["code"] for f in out["flags"]])
        self.assertFalse(root.exists())  # not even the root folder
        with self.assertRaises(core.PilotError):  # a dry run still refuses what init refuses
            cfg = read_json(self.cfg_path)
            cfg["method_decision"] = dict(cfg["method_decision"], method="weighted_additive_step13")
            (self.tmp / "p.json").write_text(json.dumps(cfg), encoding="utf-8")
            core.init_pilot("PIL-DRY2", self.case, self.tmp / "p.json", ["A"], root=root, dry_run=True)

    def test_a_per_case_config_is_refused_for_another_case(self):
        cfg = read_json(self.cfg_path)
        cfg["intended_case_id"] = "TEST_G_INTERVIEW15"
        (self.tmp / "other.json").write_text(json.dumps(cfg), encoding="utf-8")
        with self.assertRaises(core.PilotError) as cm:
            core.init_pilot("PIL-OTH", self.case, self.tmp / "other.json", ["B1"], root=self.tmp / "pilots",
                            dry_run=True)
        self.assertIn("TEST_G_INTERVIEW15", str(cm.exception))
        self.assertFalse((self.tmp / "pilots").exists())


if __name__ == "__main__":
    unittest.main()
