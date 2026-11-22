"""Round 6 follow-up: regression tests for the two audit-packaging defects.

(1) SOC packet lacked the rationale the run stores; (2) roof packet labelled the auditor's proposal as the current value.
These guard the audit tooling in round6/audit/packet_builders.py. They use the stored Round 6 agent outputs when present
(skipped otherwise) and never touch a run.
"""
import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AUDIT = ROOT / "round6" / "audit" / "packet_builders.py"
TASKS = ROOT / "round6" / "agent_tasks"
spec = importlib.util.spec_from_file_location("packet_builders", AUDIT)
pb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pb)

ROOF = [{"requirement_a": "DR01", "requirement_b": "DR02", "correlation": "strong_negative", "status": "needs_review"},
        {"requirement_a": "DR03", "requirement_b": "DR04", "correlation": None, "status": "needs_review"}]


class TestRoofCurrentVsProposed(unittest.TestCase):
    def setUp(self):
        self.cur = pb.current_roof_map(ROOF)

    def test_proposed_value_is_never_labelled_current(self):
        it = pb.roof_item({"pair": "DR01~DR02", "correlation": "weak_negative", "agree_with_current": False}, self.cur)
        self.assertEqual(it["current_correlation"], "strong_negative")
        self.assertEqual(it["proposed_correlation"], "weak_negative")
        self.assertTrue(it["proposal_changes_current"])

    def test_null_current_stays_null_and_is_flagged_unevaluated(self):
        it = pb.roof_item({"pair": "DR03~DR04", "correlation": "weak_negative", "agree_with_current": False}, self.cur)
        self.assertIsNone(it["current_correlation"])
        self.assertIs(it["current_is_unevaluated"], True)
        self.assertNotEqual(it["current_correlation"], "none")  # null is not 0 / not 'none'

    def test_pair_order_does_not_matter(self):
        it = pb.roof_item({"pair": "DR02~DR01", "correlation": "strong_negative", "agree_with_current": True}, self.cur)
        self.assertEqual(it["current_correlation"], "strong_negative")
        self.assertFalse(it["proposal_changes_current"])

    def test_pair_without_stored_value_is_refused(self):
        with self.assertRaises(pb.PacketError):
            pb.roof_item({"pair": "DR09~DR10", "correlation": "weak_negative"}, self.cur)

    def test_checker_detects_the_original_defect(self):
        bad = [{"ref": "ROOF-DR01~DR02", "kind": "roof", "current_correlation": "weak_negative"}]  # proposal as current, old shape
        self.assertTrue(pb.check_roof_items(bad, self.cur))
        bad2 = [{"ref": "ROOF-DR01~DR02", "kind": "roof", "current_correlation": "weak_negative", "current_is_unevaluated": False,
                 "proposed_correlation": "weak_negative", "proposal_changes_current": False}]
        self.assertTrue(any("run value" in p for p in pb.check_roof_items(bad2, self.cur)))

    def test_duplicate_roof_pair_is_refused(self):
        with self.assertRaises(pb.PacketError):
            pb.current_roof_map(ROOF + [{"requirement_a": "DR02", "requirement_b": "DR01", "correlation": None}])

    def test_stored_corrected_packet_matches_the_run_roof(self):
        pkt = TASKS / "r6_E2_roof_recheck" / "task.json"
        c = TASKS / "r6_C_matrix_roof_audit" / "task.json"
        if not (pkt.exists() and c.exists()):
            self.skipTest("Round 6 packets not present")
        cur = pb.current_roof_map(json.load(open(c))["inputs"]["roof_pairs"])
        items = json.load(open(pkt))["inputs"]["items"]
        self.assertEqual(len(items), 8)
        self.assertEqual(pb.check_roof_items(items, cur), [])
        # the four null roof pairs are carried as unevaluated, the four strong_negative as stored
        self.assertEqual(sum(1 for i in items if i["current_correlation"] is None), 4)

    def test_original_E_packet_defect_is_documented_by_data(self):
        """The original R6-E packet is kept as audit trail; its roof items show the defect the new check detects."""
        old = TASKS / "r6_E_independent_recheck" / "task.json"
        c = TASKS / "r6_C_matrix_roof_audit" / "task.json"
        if not (old.exists() and c.exists()):
            self.skipTest("Round 6 packets not present")
        cur = pb.current_roof_map(json.load(open(c))["inputs"]["roof_pairs"])
        roof_items = [i for i in json.load(open(old))["inputs"]["items"] if i["kind"] == "roof"]
        self.assertTrue(roof_items)
        self.assertTrue(pb.check_roof_items(roof_items, cur), "the old packet should fail the new consistency check")


class TestSocPacketCarriesRationale(unittest.TestCase):
    def test_cell_keeps_the_rationale_and_run_key_names(self):
        c = pb.soc_cell({"requirement_id": "DR10", "ratings": {"meaningfulness": 3}, "status": "proposed",
                         "evidence_ids": ["E-1"], "system_level_rationale": "reason"})
        self.assertEqual(c["system_level_rationale"], "reason")
        self.assertEqual(c["ai_candidate_ratings"], {"meaningfulness": 3})
        self.assertNotIn("ratings", c)
        self.assertEqual(pb.check_soc_cells([c]), [])

    def test_rated_cell_without_rationale_is_refused(self):
        c = pb.soc_cell({"requirement_id": "DR10", "ratings": {"meaningfulness": 3}, "status": "proposed"})
        self.assertTrue(pb.check_soc_cells([c]))

    def test_abstained_cell_needs_no_rationale(self):
        c = pb.soc_cell({"requirement_id": "DR06", "ratings": {"comprehensibility": None}, "status": "proposed"})
        self.assertEqual(pb.check_soc_cells([c]), [])

    def test_legacy_packet_shape_is_detected(self):
        old = {"requirement_id": "DR10", "ratings": {"meaningfulness": 3}, "status": "proposed", "dimension_rationales": None}
        self.assertTrue(pb.check_soc_cells([old]))

    def test_stored_corrected_soc_packet_has_a_rationale_for_every_rated_cell(self):
        p = TASKS / "r6_D2_soc_audit" / "task.json"
        if not p.exists():
            self.skipTest("Round 6 packets not present")
        cells = json.load(open(p))["inputs"]["soc_ai_candidates"]
        self.assertEqual(pb.check_soc_cells(cells), [])
        self.assertEqual(sum(1 for c in cells for v in (c["ai_candidate_ratings"] or {}).values() if v is not None), 29)

    def test_original_D_packet_defect_is_detected(self):
        p = TASKS / "r6_D_soc_risk_audit" / "task.json"
        if not p.exists():
            self.skipTest("Round 6 packets not present")
        cells = json.load(open(p))["inputs"]["soc_ai_candidates"]
        self.assertTrue(pb.check_soc_cells(cells))


if __name__ == "__main__":
    unittest.main()


class TestApplyCheck(unittest.TestCase):
    """The fresh-run manifest checker: only approved, authorised, still-identical targets are applicable."""

    @classmethod
    def setUpClass(cls):
        p = ROOT / "round6" / "decision_prep" / "apply_check.py"
        spec2 = importlib.util.spec_from_file_location("apply_check", p)
        cls.ac = importlib.util.module_from_spec(spec2)
        spec2.loader.exec_module(cls.ac)

    @staticmethod
    def state(text="需求甲"):
        return {"urs": [{"need_id": "UR03", "text": text, "evidence_ids": ["E-1", "E-2"]}], "drs": [{"requirement_id": "DR01", "text": "設計甲"}]}

    def man(self, **kw):
        d = {"id": "D-X", "status": "approved", "approved_by": "researcher-1", "decision_record_id": "RD-TEST",
             "ops": [{"op": "set_k", "need_id": "UR03", "value": None}]}
        d.update(kw)
        return {"decisions": [d]}

    def test_pending_is_never_applied(self):
        r = self.ac.evaluate(self.man(status="pending"), self.state(), self.state())
        self.assertEqual(r["summary"], {"not_applied": 1})

    def test_approval_without_named_approver_is_refused(self):
        r = self.ac.evaluate(self.man(approved_by=None), self.state(), self.state())
        self.assertEqual(r["summary"], {"refused": 1})

    def test_null_k_is_allowed_but_zero_and_strings_are_not(self):
        ok = self.ac.evaluate(self.man(), self.state(), self.state())
        self.assertEqual(ok["summary"], {"applicable": 1})
        for bad in (0, "1", 6, True):
            r = self.ac.evaluate(self.man(ops=[{"op": "set_k", "need_id": "UR03", "value": bad}]), self.state(), self.state())
            self.assertEqual(r["summary"], {"refused": 1}, bad)

    def test_relation_values_follow_the_scale(self):
        for val, expect in ((7, "applicable"), (None, "applicable"), (2, "refused"), (0, "applicable")):
            r = self.ac.evaluate(self.man(ops=[{"op": "set_r", "need_id": "UR03", "requirement_id": "DR01", "value": val}]), self.state(), self.state())
            self.assertEqual(list(r["summary"]), [expect], val)

    def test_regenerated_target_needs_reconfirmation(self):
        r = self.ac.evaluate(self.man(), self.state(), self.state(text="需求乙"))
        self.assertEqual(r["summary"], {"needs_reconfirmation": 1})

    def test_missing_target_needs_reconfirmation(self):
        new = self.state(); new["urs"] = []
        r = self.ac.evaluate(self.man(), self.state(), new)
        self.assertEqual(r["summary"], {"needs_reconfirmation": 1})

    def test_shipped_template_has_every_decision_pending(self):
        p = ROOT / "round6" / "decision_prep" / "approved_decisions_TEMPLATE.json"
        if not p.exists():
            self.skipTest("template not generated")
        with open(p, encoding="utf-8") as f:
            m = json.load(f)
        self.assertEqual(len(m["decisions"]), 21)
        self.assertTrue(all(d["status"] == "pending" and not d.get("approved_by") and not d.get("ops") for d in m["decisions"]))
