"""RD-R3-B14-REVIEW-20261203 section 3 (D-17 review): existing implementation defects of engine 0.27.1, documented as
expected failures. Each test states the behaviour the approved rule asks for on a v2 (`r3_ruleset` v2) record.

Engine 0.29.0 (RD-R3-D17-20261203, 'D-17 照建議'): the fixes are R3-CANDIDATE-RULES-v3 (r3_v3.py, tests/test_r3_v3.py).
A v2 run keeps its historical behaviour, so these stay expected failures here: they document what builds 13 - 14 ran.

D17-D1 (C3 / I-5): an unsupported claim is tracked by its normalised text, so rewording it - with or without a
relabel to `inferred` - counts as removal, and `inferred` segments are never assessed segment by segment.
D17-D2 (E6 / I-8): I-8 says that when several DRs support a UR the checker's need_effect decides, but need_effect is
never compared with the coverage: a fall in need fulfilment of a UR supported by several DRs has no consequence.
"""
import unittest

from smpf_mas import r3_v2

from tests.test_r3_gov_v1 import v1env
from tests.test_r3_gov_v2 import OFFERED, OLD_TEXT, assessment, dr, exits, revised, s1env, seg, x_old


def base_full():
    """test_e6_lower_fulfilment_needs_partial_coverage's base: full need fulfilment, still category 4."""
    base = dr(v1env(tags=[("DR01", "privacy")]), OLD_TEXT, [x_old()])
    base["dr_details"][0]["r3_assumptions"][0]["requirement_effect"]["need_fulfillment_with_safeguard"] = "full"
    base["dr_details"][0]["r3_assumptions"][0]["residual_risk"]["severity"] = "high"
    return base


def a_():
    return assessment(addressed_reasons=["critical_parameter_undecided", "residual_risk"])


class C3ParaphraseD1(unittest.TestCase):
    PRIOR = [{"unit": "UR04", "segment": r3_v2.norm("能得知並找到自己的衣物"), "cited": ["E3"]}]

    def test_verbatim_claim_still_open(self):  # today's behaviour, kept
        env = s1env("能得知並找到自己的衣物", [seg("能得知並找到自己的衣物", "inferred", basis="推論")],
                    support="inferred")
        out = r3_v2.carried_claims(self.PRIOR, env, {"UR04"}, [], OFFERED, None, [])
        self.assertEqual([f[0] for f in out], [r3_v2.CLAIM_UNSUPPORTED])

    @unittest.expectedFailure
    def test_reworded_claim_relabelled_inferred_stays_open(self):  # D17-D1
        env = s1env("能得知且尋回自己的衣服", [seg("能得知且尋回自己的衣服", "inferred", basis="推論")],
                    support="inferred")
        out = r3_v2.carried_claims(self.PRIOR, env, {"UR04"}, [], OFFERED, None, [])
        self.assertEqual([f[0] for f in out], [r3_v2.CLAIM_UNSUPPORTED])

    @unittest.expectedFailure
    def test_inferred_segments_are_assessed(self):  # D17-D1 (second half)
        env = s1env("能得知且尋回自己的衣服", [seg("能得知且尋回自己的衣服", "inferred", basis="推論")],
                    support="inferred")
        items = r3_v2.g1_items(env, {"UR04"}, [])
        self.assertTrue(any(i["item_id"].startswith("ur_segment:UR04#") for i in items), items)


class E6MultiDrD2(unittest.TestCase):
    def test_single_dr_lower_fulfilment_needs_partial(self):  # today's behaviour, kept
        found, _ = exits(revised(), a_(), base=base_full())
        self.assertTrue(any(x.startswith("E6") for x in found[0][5]["redesign_exit_failed"]["A1"]))

    @unittest.expectedFailure
    def test_multi_dr_lower_fulfilment_is_not_silent(self):  # D17-D2
        env = revised()
        env["coverage"][0]["supporting_requirement_ids"] = ["DR01", "DR02"]  # UR01 also supported by DR02
        found, _ = exits(env, a_(), base=base_full())
        failed = (found[0][5] or {}).get("redesign_exit_failed", {}).get("A1") if found and isinstance(
            found[0][5], dict) else None
        self.assertTrue(failed and any(x.startswith("E6") for x in failed), found)


if __name__ == "__main__":
    unittest.main()
