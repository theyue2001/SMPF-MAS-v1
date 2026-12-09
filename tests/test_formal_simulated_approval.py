"""engine 0.25.1 (RD-R3-SIMSHEET2-20261201, rehearsal P1): simulated or synthetic approvals never enter a formal config.

The R3 candidate rules are patched to "frozen" inside the test only, so the check that would otherwise hide the gap
(FORMAL waits for the frozen rules) is out of the way; the shipped constant is untouched."""
import copy
import json
import unittest
from pathlib import Path
from unittest import mock

from smpf_mas import r3_audit
from smpf_mas.workflow import validate_config

ROOT = Path(__file__).resolve().parents[1]


def formal_r3(**w):
    base = json.loads((ROOT / "configs" / "synthetic_r3_engineering_test.json").read_text(encoding="utf-8"))
    cfg = copy.deepcopy(base)
    cfg.update({"config_id": "TEST-FORMAL-R3", "frozen": True, "synthetic_test_only": False,
                "evaluation_mode": "FORMAL", "formal_evaluation": True})
    cfg["soc_weights_approval"] = dict(base["soc_weights_approval"], decision_id="TEST-W", approved_by="unit-test",
                                       approved_at="test", **w)
    cfg["ranking_policy_registration"] = dict(base["ranking_policy_registration"], registration_id="TEST-REG",
                                              registered_by_role="researcher", registered_by="unit-test",
                                              registered_at="test")
    return cfg


class TestFormalRefusesSimulatedApprovals(unittest.TestCase):
    def test_simulated_and_synthetic_soc_weight_approvals_are_refused(self):
        variants = [("simulated_researcher", "preregistered"), ("simulated_researcher", "human_entry"),
                    ("synthetic_test_reviewer", "synthetic_test_reviewer"), ("researcher", "synthetic_test_reviewer"),
                    ("synthetic_test_reviewer", "preregistered")]
        with mock.patch.object(r3_audit, "RULESET_STATUS", "frozen"):
            for role, prov in variants:
                with self.subTest(role=role, provenance=prov):
                    with self.assertRaises(ValueError) as cm:
                        validate_config(formal_r3(approved_by_role=role, provenance=prov))
                    self.assertIn("soc_weights_approval", str(cm.exception))
                    self.assertIn("RD-OD21", str(cm.exception))

    def test_a_researcher_approval_still_passes_once_the_rules_are_frozen(self):
        with mock.patch.object(r3_audit, "RULESET_STATUS", "frozen"):
            cfg = validate_config(formal_r3(approved_by_role="researcher", provenance="preregistered"))
        self.assertTrue(cfg["formal_evaluation"])

    def test_shipped_rules_are_frozen_and_a_candidate_status_still_refuses_every_formal_r3_config(self):
        # RD-R3-RULESET-FREEZE-20261209: the shipped status is frozen; the refusal itself is unchanged
        self.assertEqual(r3_audit.RULESET_STATUS, "frozen")
        with mock.patch.object(r3_audit, "RULESET_STATUS", "candidate_pending_RG"):
            with self.assertRaises(ValueError) as cm:
                validate_config(formal_r3(approved_by_role="researcher", provenance="preregistered"))
        self.assertIn("candidate rules", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
