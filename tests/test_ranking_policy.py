"""Engine 0.11.1: stage-specific ranking policy (RD-RANKING-STAGE-20261122), synthetic data only.

SMPF-MAS pilot and formal evaluation: the multiplicative M (Step 12) is the primary and final ranking, P (Step 13) the
supplementary sensitivity analysis, QFD-only the comparison ranking, the same approved method for A, B1 and B2.
Runs of earlier rule sets and the historical P-primary course cases are untouched. No formula or weight changes."""
import json
import unittest

from smpf_mas import ENGINE_VERSION, ranking_policy, rules_v0107, scoring
from smpf_mas.agents.backends import FileBackend
from smpf_mas.baseline import run_single_llm
from smpf_mas.cases import load_case
from smpf_mas.pilot import core, environment as envmod
from smpf_mas.util import ROOT, read_json
from smpf_mas.workflow import MASRun, validate_config

from tests import pilot_smoke_driver as drv
from tests.helpers import SYN, TmpCase, test_decision

M, P = "multiplicative_step12", "weighted_additive_step13"


class TestPolicyFunctions(unittest.TestCase):
    def test_scope(self):
        self.assertTrue(ranking_policy.applies({"handbook_rules": "v0.10.7"}))
        self.assertTrue(ranking_policy.applies({"handbook_rules": "v0.10.8"}))
        self.assertTrue(ranking_policy.applies({"formal_evaluation": True}))
        self.assertFalse(ranking_policy.applies({}))
        self.assertFalse(ranking_policy.applies(None))

    def test_methods(self):
        cfg = {"handbook_rules": "v0.10.8"}
        self.assertIsNone(ranking_policy.method_problem(cfg, M))
        for bad in (P, "qfd_only", None):
            self.assertIn("RD-RANKING-STAGE-20261122", ranking_policy.method_problem(cfg, bad))
        self.assertIsNone(ranking_policy.method_problem({}, P))  # earlier rule sets keep the design team's choice
        self.assertEqual(ranking_policy.PRIMARY, rules_v0107.PRIMARY_METHOD)

    def test_describe_is_labels_only(self):
        on, off = ranking_policy.describe({"handbook_rules": "v0.10.8"}), ranking_policy.describe({})
        self.assertTrue(on["enforced"] and on["primary"] == M and on["supplementary_sensitivity"] == P)
        self.assertEqual(on["comparison"], "qfd_only")
        self.assertFalse(off["enforced"])
        self.assertIsNone(off["primary"])

    def test_historical_stage_is_p_primary_and_not_run_by_the_engine(self):
        h = ranking_policy.STAGES["historical_formative"]
        self.assertEqual(h["primary"], P)
        self.assertEqual(ranking_policy.STAGES["established_smpf"]["primary"], M)
        self.assertEqual(ranking_policy.STAGES["smpf_mas_evaluation"]["primary"], M)

    def test_formulas_and_selectable_methods_unchanged(self):
        self.assertEqual(scoring.SELECTABLE_METHODS, (M, P))  # the pinned calculator still offers both
        self.assertEqual(scoring.scoring_file_digest(), scoring.PINNED_SHA256)
        self.assertGreaterEqual(tuple(int(x) for x in ENGINE_VERSION.split(".")), (0, 11, 1))


class TestConfigValidation(TmpCase):
    def case(self):
        return load_case(SYN[0])

    def test_p_is_refused_for_a_and_b_under_the_m_primary_rule_sets(self):
        case = self.case()
        for rules in ("v0.10.7", "v0.10.8"):
            cfg = {"handbook_rules": rules, "method_decision": test_decision(case, P, preregistered=True)}
            with self.assertRaises(ValueError) as cm:
                validate_config(cfg)
            self.assertIn("RD-RANKING-STAGE-20261122", str(cm.exception))
            backend = FileBackend(case.fixture_dir, "synthetic_fixture")
            with self.assertRaises(ValueError):  # condition A has no G4: the creation check is what protects it
                run_single_llm(case, backend, dict(cfg), self.runs)
            for cond in ("B1", "B2"):
                with self.assertRaises(ValueError):
                    MASRun.create(case, cond, backend, dict(cfg), self.runs)
        self.assertFalse(self.runs.exists() and any(self.runs.iterdir()))  # nothing was created

    def test_m_is_accepted_and_p_stays_possible_for_earlier_rule_sets(self):
        case = self.case()
        validate_config({"handbook_rules": "v0.10.8", "method_decision": test_decision(case, M, preregistered=True)})
        validate_config({"method_decision": test_decision(case, P, preregistered=True)})  # earlier rule set: unchanged
        validate_config({"method_decision": test_decision(case, M, preregistered=True)})

    def test_formal_config_needs_m(self):
        case = self.case()

        def rec(name, w):
            return {"weights": w, "decision_id": f"T-{name}", "approved_by_role": "automated_test",
                    "approved_by": "unit-test", "approved_at": "test", "provenance": "preregistered"}
        base = {"config_id": "T", "frozen": True, "formal_evaluation": True, "synthetic_test_only": False,
                "soc_weights_approval": rec("S", case.proposed_weights["soc_weights"]),
                "integration_weights_approval": rec("AB", case.proposed_weights["integration_weights"])}
        # engine 0.25.1: a formal config refuses a synthetic_test_reviewer / synthetic_test_only decision
        human = {"approved_by_role": "automated_test", "approved_by": "unit-test", "synthetic_test_only": False}
        with self.assertRaises(ValueError) as cm:
            validate_config(dict(base, method_decision=test_decision(case, P, preregistered=True, **human)))
        self.assertIn("RD-RANKING-STAGE-20261122", str(cm.exception))
        self.assertTrue(validate_config(dict(base, method_decision=test_decision(case, M, preregistered=True, **human)))
                        ["formal_evaluation"])

    def test_template_stays_unapproved_and_pending(self):
        t = read_json(ROOT / "configs" / "pilot_v0108_TEMPLATE.json")
        for key in ("soc_weights_approval", "integration_weights_approval", "method_decision"):
            self.assertIsNone(t[key], key)
        self.assertFalse(t["frozen"] or t["formal_evaluation"])
        self.assertIn("RD-RANKING-STAGE-20261122", t["description"])
        validate_config(t)  # still a valid config


class TestPilotAndFairness(TmpCase):
    def setUp(self):
        super().setUp()
        self._roots = envmod.PROTECTED_ROOTS
        envmod.PROTECTED_ROOTS = ("07_Pilot_Cases",)
        self.case = drv.make_case(self.tmp / "case_syn01")

    def tearDown(self):
        envmod.PROTECTED_ROOTS = self._roots
        super().tearDown()

    def test_pilot_refuses_an_earlier_rule_set_and_records_the_policy(self):
        legacy = self.tmp / "legacy.json"
        legacy.write_text(json.dumps({"config_id": "LEGACY-1", "frozen": False}), encoding="utf-8")
        with self.assertRaises(core.PilotError) as cm:
            core.init_pilot("PIL-LEG", self.case, legacy, ["B1"], root=self.tmp / "pilots")
        self.assertIn("RD-RANKING-STAGE-20261122", str(cm.exception))
        self.assertFalse((self.tmp / "pilots" / "PIL-LEG").exists())
        cfg = drv.make_config(self.case, self.tmp / "cfg.json")
        init = core.init_pilot("PIL-M1", self.case, cfg, ["A", "B1", "B2"], root=self.tmp / "pilots",
                               orchestrator_model="test-model")
        man = core.load_manifest(init["pilot_dir"])
        self.assertTrue(man["ranking_policy"]["enforced"])
        self.assertEqual(man["ranking_policy"]["primary"], M)
        self.assertEqual(man["ranking_policy"]["supplementary_sensitivity"], P)

    def test_pilot_refuses_p_in_the_preregistered_decision(self):
        cfg_path = drv.make_config(self.case, self.tmp / "cfg.json")
        cfg = read_json(cfg_path)
        cfg["method_decision"] = dict(cfg["method_decision"], method=P)
        (self.tmp / "cfg_p.json").write_text(json.dumps(cfg), encoding="utf-8")
        with self.assertRaises(core.PilotError) as cm:
            core.init_pilot("PIL-P1", self.case, self.tmp / "cfg_p.json", ["A", "B1", "B2"], root=self.tmp / "pilots")
        self.assertIn("RD-RANKING-STAGE-20261122", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
