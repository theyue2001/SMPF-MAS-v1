"""Q-2 checklist / coverage and Q-3 change-impact scope (smpf_mas/qc_scope.py). Synthetic values only."""
import unittest

from smpf_mas import qc_scope as s


def dr(rid, rels, text="t", ev=("E1",)):
    return {"requirement_id": rid, "requirement_text": text, "evidence_ids": list(ev), "linked_need_ids": list(rels),
            "status": "proposed", "relations": [{"need_id": u, "strength": v} for u, v in rels.items()]}


BASE = {"requirements": [dr("DR01", {"UR01": 3, "UR02": 0}), dr("DR02", {"UR01": 9, "UR02": None}),
                         dr("DR03", {"UR02": 1})],
        "roof": [{"requirement_a": "DR01", "requirement_b": "DR03", "correlation": "weak_negative", "status": "proposed"}]}


class TestChecklist(unittest.TestCase):
    def test_g2_items_are_drs_nonzero_cells_and_roof(self):
        ids = [i["item_id"] for i in s.checklist_items("G2", BASE)]
        self.assertEqual(ids, ["DR01", "DR01|UR01", "DR02", "DR02|UR01", "DR03", "DR03|UR02", "roof:DR01~DR03"])

    def test_g1_and_g3_items(self):
        needs = {"needs": [{"need_id": "UR01"}, {"need_id": "UR02", "status": "abstain"}]}
        self.assertEqual([i["item_id"] for i in s.checklist_items("G1", needs)], ["UR01"])
        soc = {"assessments": [{"requirement_id": "DR01", "ratings": {d: None for d in s.SOC_DIMS}}]}
        self.assertEqual([i["item_id"] for i in s.checklist_items("G3", soc)],
                         ["DR01:comprehensibility", "DR01:manageability", "DR01:meaningfulness"])

    def test_coverage_complete_only_with_one_backed_verdict_per_item(self):
        ids = [i["item_id"] for i in s.checklist_items("G2", BASE)]
        res = [{"item_id": i, "verdict": "ok"} for i in ids]
        self.assertTrue(s.validate_coverage("G2", BASE, res, [])["complete"])
        cov = s.validate_coverage("G2", BASE, res[:-1], [])
        self.assertFalse(cov["complete"])
        self.assertEqual(cov["missing"], ["roof:DR01~DR03"])
        bad = res[:-1] + [{"item_id": "roof:DR01~DR03", "verdict": "finding"}]
        self.assertEqual(s.validate_coverage("G2", BASE, bad, [])["finding_without_finding"], ["roof:DR01~DR03"])
        good = s.validate_coverage("G2", BASE, bad, [{"subject": "roof:DR01~DR03", "code": "OTHER"}])
        self.assertTrue(good["complete"])
        cell = [r if r["item_id"] != "DR02|UR01" else {"item_id": "DR02|UR01", "verdict": "finding"} for r in res]
        self.assertTrue(s.validate_coverage("G2", BASE, cell, [{"subject": "DR02", "code": "RELATION_DOUBT"}])["complete"])
        dup = res + [{"item_id": "DR01", "verdict": "ok"}, {"item_id": "DR09", "verdict": "ok"},
                     {"item_id": "DR03", "verdict": "maybe"}]
        cov = s.validate_coverage("G2", BASE, dup, [])
        self.assertEqual((cov["duplicate"], cov["unexpected"], cov["invalid"], cov["complete"]),
                         (["DR01"], ["DR09"], ["DR03"], False))


class TestImpact(unittest.TestCase):
    ALL_OK = {"verdict_by_item": {i["item_id"]: "ok" for i in s.checklist_items("G2", BASE)}}

    def test_unchanged_output_needs_only_items_without_ok(self):
        imp = s.impact_items("G2", BASE, BASE, self.ALL_OK)
        self.assertEqual((imp["items"], imp["changed"]), ([], []))
        led = {"verdict_by_item": dict(self.ALL_OK["verdict_by_item"], DR03="finding")}
        self.assertEqual(s.impact_items("G2", BASE, BASE, led)["items"], ["DR03"])

    def test_cell_change_expands_to_dr_column_and_roof(self):
        cur = {"requirements": [dr("DR01", {"UR01": 1, "UR02": 0}), dr("DR02", {"UR01": 9, "UR02": None}),
                                dr("DR03", {"UR02": 1})], "roof": BASE["roof"]}
        imp = s.impact_items("G2", BASE, cur, self.ALL_OK)
        self.assertEqual(imp["changed"], ["DR01|UR01"])
        self.assertEqual(imp["items"], ["DR01", "DR01|UR01", "DR02|UR01", "roof:DR01~DR03"])
        self.assertIn("same UR column as DR01|UR01", imp["reasons"]["DR02|UR01"])
        self.assertFalse(imp["is_everything"])

    def test_dr_text_change_and_g3_anchor_consistency(self):
        cur = {"requirements": [dr("DR01", {"UR01": 3, "UR02": 0}), dr("DR02", {"UR01": 9, "UR02": None}, text="new"),
                                dr("DR03", {"UR02": 1})], "roof": BASE["roof"]}
        self.assertEqual(s.impact_items("G2", BASE, cur, self.ALL_OK)["items"], ["DR02", "DR02|UR01"])
        a = lambda rid, me: {"requirement_id": rid, "ratings": {"comprehensibility": 5, "manageability": 5,
                                                               "meaningfulness": me}, "evidence_ids": ["E1"]}
        b3, c3 = {"assessments": [a("DR01", 4), a("DR02", 6)]}, {"assessments": [a("DR01", 5), a("DR02", 6)]}
        ok3 = {"verdict_by_item": {i["item_id"]: "ok" for i in s.checklist_items("G3", b3)}}
        self.assertEqual(s.impact_items("G3", b3, c3, ok3)["items"],
                         ["DR01:comprehensibility", "DR01:manageability", "DR01:meaningfulness", "DR02:meaningfulness"])

    def test_no_base_ledger_means_everything(self):
        self.assertTrue(s.impact_items("G2", BASE, BASE, None)["is_everything"])


if __name__ == "__main__":
    unittest.main()
