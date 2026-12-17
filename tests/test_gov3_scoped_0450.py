"""Engine 0.45.0, GOV-03 (researcher's authorization of 2026-12-17, DEVELOPMENT, opt-in via B1-GEN8): scoped regeneration.

Synthetic structural fixtures only (ids, counts, hashes). Nothing here is a person's decision or a real result.
  * level 8: a revision is bound to the items the issues name (+ dependencies); the GEN4 / GEN5 whole-output authority is
    not added; levels 4-7 keep it;
  * an item that changed outside the scope is a violation; a NEW item is inside only with an evidence-bound, reasoned
    scope expansion request; its coverage and pair records follow it; a request without evidence is not enough;
  * unaffected items keep their hashes (preservation);
  * the agent's packet states the rule only for a GEN8 scope.
"""
import unittest

from smpf_mas import r3_b1_general as g
from smpf_mas import r3_lifecycle as lc

from tests.test_r3_v3 import V3


def cfg(level_value):
    c = V3(count_cap={"max_ur": 10, "max_dr": 20})
    c[g.CONFIG_KEY] = level_value
    return c


def dr(rid, needs):
    return {"requirement_id": rid, "linked_need_ids": list(needs),
            "relations": [{"need_id": n, "strength": 9} for n in needs]}


BASE = {"requirements": [dr("DR01", ["UR01"]), dr("DR02", ["UR02"]), dr("DR03", ["UR03"])],
        "coverage": [{"need_id": "UR01", "status": "full", "supporting_requirement_ids": ["DR01"]},
                     {"need_id": "UR02", "status": "full", "supporting_requirement_ids": ["DR02"]},
                     {"need_id": "UR03", "status": "full", "supporting_requirement_ids": ["DR03"]}]}


def issue(subject="DR01"):
    return {"code": "SEMANTIC_QC_RELATION_DOUBT", "subject": subject}


class ScopeLevels(unittest.TestCase):
    def scope(self, value, stage="stage2", env=BASE):
        return lc.scope_of(stage, env, 1, [issue()], cfg(value))

    def test_levels_5_to_7_keep_the_whole_output_authority_and_level_8_does_not(self):
        for v in (g.RULE_ID_5, g.RULE_ID_6, g.RULE_ID_7):
            self.assertEqual(self.scope(v)["allowed_items"], "ALL", v)
        s8 = self.scope(g.RULE_ID_8)
        self.assertEqual(s8["allowed_items"], ["DR01"])
        self.assertNotIn("whole_output_by", s8)
        self.assertTrue(s8["justified_additions"])
        self.assertIn("GOV-03", s8["rule"])

    def test_stage1_is_scoped_at_level_8_and_the_whole_output_at_level_4_to_7(self):
        env = {"needs": [{"need_id": "UR01"}, {"need_id": "UR02"}]}
        i = {"code": "SEMANTIC_QC_COMPOUND_NEED", "subject": "UR01"}
        self.assertEqual(lc.scope_of("stage1", env, 1, [i], cfg(g.RULE_ID_4))["allowed_items"], "ALL")
        self.assertEqual(lc.scope_of("stage1", env, 1, [i], cfg(g.RULE_ID_7))["allowed_items"], "ALL")
        s8 = lc.scope_of("stage1", env, 1, [i], cfg(g.RULE_ID_8))
        self.assertEqual(s8["allowed_items"], ["UR01"])

    def test_a_non_gen8_scope_has_no_gov3_stamp_and_its_packet_is_unchanged(self):
        s7 = self.scope(g.RULE_ID_7)
        self.assertNotIn("justified_additions", s7)
        self.assertNotIn("new_items_rule", lc.packet_scope(s7))
        self.assertIn("new_items_rule", lc.packet_scope(self.scope(g.RULE_ID_8)))

    def test_return_scope_keeps_the_stamp(self):
        s = lc.return_scope("stage2", BASE, 1, [issue()], cfg(g.RULE_ID_8), lambda k, v: BASE)
        self.assertTrue(s["justified_additions"])
        self.assertEqual(s["allowed_items"], ["DR01"])


class Preservation(unittest.TestCase):
    def setUp(self):
        self.s8 = lc.scope_of("stage2", BASE, 1, [issue()], cfg(g.RULE_ID_8))

    def test_a_change_outside_the_scope_is_a_violation_and_unaffected_hashes_stay(self):
        new = {"requirements": [dr("DR01", ["UR01"]), dr("DR02", ["UR02", "UR03"]), dr("DR03", ["UR03"])],
               "coverage": BASE["coverage"]}
        self.assertEqual(lc.scope_violations("stage2", BASE, new, self.s8), ["DR02"])
        a, b = lc.item_records("stage2", BASE), lc.item_records("stage2", new)
        self.assertEqual(a["DR03"], b["DR03"])
        self.assertEqual(a["DR01"], b["DR01"])

    def test_a_change_of_the_named_item_is_inside(self):
        new = {"requirements": [dict(dr("DR01", ["UR01"]), requirement_text="x"), BASE["requirements"][1],
                                BASE["requirements"][2]], "coverage": BASE["coverage"]}
        self.assertEqual(lc.scope_violations("stage2", BASE, new, self.s8), [])


class JustifiedAdditions(unittest.TestCase):
    def setUp(self):
        self.s8 = lc.scope_of("stage2", BASE, 1, [issue()], cfg(g.RULE_ID_8))
        self.s7 = lc.scope_of("stage2", BASE, 1, [issue()], cfg(g.RULE_ID_6))
        cov = [dict(BASE["coverage"][0], supporting_requirement_ids=["DR01", "DR04"])] + BASE["coverage"][1:]
        self.new = {"requirements": BASE["requirements"] + [dr("DR04", ["UR01"])], "coverage": cov}

    def req(self, **kw):
        r = {"item_id": "DR04", "reason": "the evidence needs a separate design response",
             "dependency_impact": "adds one relation row", "evidence_ids": ["E011"]}
        r.update(kw)
        return r

    def test_a_new_item_without_a_request_is_a_violation(self):
        self.assertIn("DR04", lc.scope_violations("stage2", BASE, self.new, self.s8))

    def test_a_new_item_with_evidence_and_reason_is_adopted_with_its_coverage_entry(self):
        new = dict(self.new, scope_expansion_requests=[self.req()])
        self.assertEqual(lc.scope_violations("stage2", BASE, new, self.s8), [])
        added = lc.justified_additions("stage2", BASE, new)
        self.assertEqual(list(added), ["DR04"])
        self.assertEqual(added["DR04"]["evidence_ids"], ["E011"])

    def test_a_request_without_evidence_or_reason_is_not_enough(self):
        for bad in (self.req(evidence_ids=[]), self.req(reason=" "), {k: v for k, v in self.req().items()
                                                                      if k != "evidence_ids"}):
            new = dict(self.new, scope_expansion_requests=[bad])
            self.assertEqual(lc.justified_additions("stage2", BASE, new), {})
            self.assertIn("DR04", lc.scope_violations("stage2", BASE, new, self.s8))

    def test_a_changed_existing_item_is_never_justified_by_a_request(self):
        new = {"requirements": [BASE["requirements"][0], dr("DR02", ["UR02", "UR03"]), BASE["requirements"][2]],
               "coverage": BASE["coverage"], "scope_expansion_requests": [self.req(item_id="DR02")]}
        self.assertEqual(lc.justified_additions("stage2", BASE, new), {})
        self.assertEqual(lc.scope_violations("stage2", BASE, new, self.s8), ["DR02"])

    def test_below_level_8_the_addition_rule_does_not_exist(self):
        new = dict(self.new, scope_expansion_requests=[self.req()])
        self.assertEqual(self.s7["allowed_items"], "ALL")  # GEN6: the whole-output authority, as before
        self.assertNotIn("justified_additions", self.s7)  # and no addition rule: the request is not what authorises there
        self.assertEqual(lc.scope_violations("stage2", BASE, new, self.s7), [])


if __name__ == "__main__":
    unittest.main()
