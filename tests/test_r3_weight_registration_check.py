"""Synthetic tests for tools/check_weight_registration.py (final acceptance 2026-12-04). No participant data."""
import copy
import importlib.util
import unittest
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "check_weight_registration", Path(__file__).resolve().parent.parent / "tools" / "check_weight_registration.py")
cwr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cwr)

NOTE = "DEVELOPMENT 開發用；等權不代表三構面同等重要的實證主張；不得用於正式案例、正式評估或對外結論"
GOOD = {
    "kind": "soc_weights",
    "weights": {"comprehensibility": 0.3333333333333333, "manageability": 0.3333333333333333,
                "meaningfulness": 0.3333333333333333},
    "parameter_status": "development_only", "approved_by_role": "researcher", "provenance": "preregistered",
    "decision_id": "SYNTH-1", "approved_by": "synthetic-researcher-code", "approved_at": "2026-01-01T00:00:00Z",
    "weights_version": "dev-test-v1", "note": NOTE,
}


class TestWeightRegistrationCheck(unittest.TestCase):
    def test_good_record_passes(self):
        self.assertEqual(cwr.check(GOOD), [])

    def test_development_test_status_is_rejected(self):
        r = copy.deepcopy(GOOD)
        r["parameter_status"] = "development_test"
        msgs = cwr.check(r)
        self.assertTrue(any("development_only" in m for m in msgs))
        self.assertTrue(any("expected 'approved_development_only'" in m for m in msgs))

    def test_formal_status_is_rejected(self):
        r = copy.deepcopy(GOOD)
        r["parameter_status"] = "formal"
        self.assertTrue(cwr.check(r))

    def test_rounded_or_unequal_weights_are_rejected(self):
        for val in (0.33, 0.333, "1/3"):
            r = copy.deepcopy(GOOD)
            r["weights"]["meaningfulness"] = val
            self.assertTrue(cwr.check(r), val)

    def test_non_researcher_or_synthetic_provenance_rejected(self):
        r = copy.deepcopy(GOOD)
        r["approved_by_role"] = "simulated_researcher"
        self.assertTrue(cwr.check(r))
        r = copy.deepcopy(GOOD)
        r["provenance"] = "synthetic_test_reviewer"
        self.assertTrue(cwr.check(r))

    def test_note_disclaimer_required(self):
        r = copy.deepcopy(GOOD)
        r["note"] = "ok"
        self.assertTrue(cwr.check(r))

    def test_unsigned_template_only_with_flag(self):
        r = copy.deepcopy(GOOD)
        for f in ("decision_id", "approved_by", "approved_at", "weights_version"):
            r[f] = ""
        self.assertTrue(cwr.check(r))
        self.assertEqual(cwr.check(r, unsigned=True), [])


if __name__ == "__main__":
    unittest.main()
