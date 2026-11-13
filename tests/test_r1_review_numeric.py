"""Round-1 test review (2026-11-13), Priority 1: is QFD normalisation correct?

Authoritative formula (v0.10 package 03_QFD_SOC_Scoring/01 + DECISION_REGISTER, and the manuscript
§3.4.1 with tracked changes accepted): Q_j = (h_j - min h) / (max h - min h) over the assessed, active
DRs of one case. The h_j / max(h) form exists in the manuscript only as a tracked DELETION
(docs/R1_TEST_REVIEW_20261113.md §1). These tests pin that reading:

1. the manuscript's own worked example (§4, DR16 of the sleep-assistance case) is reproduced exactly
   by the pinned calculator;
2. the first-round run (TEST_G_INTERVIEW15, simulated data) is recomputed from its recorded inputs with
   an independent exact-fraction implementation and matches every recorded Q/S/M/P and rank;
3. Min-Max, not h/max, is what the engine computes; the DR excluded at G2 does not enter min/max;
4. a missing relation or importance stops the calculation instead of becoming 0.

Expected values are literals or exact fractions written here; none is produced by smpf_scoring.
"""
import json
import unittest
from fractions import Fraction as F

from smpf_mas import calc, scoring
from smpf_mas.util import ROOT

DIMS = ("comprehensibility", "manageability", "meaningfulness")
FX = ROOT / "tests" / "fixtures" / "r1_review" / "test_g_interview15_r1_calc_inputs.json"


def comp_ranks(scores: dict) -> dict:
    """Competition ranks (1, 2, 2, 4): the calculator's documented tie rule."""
    return {d: 1 + sum(1 for e in scores if scores[e] > scores[d]) for d in scores}


class TestManuscriptWorkedExample(unittest.TestCase):
    """Manuscript §4: DR16 'Habit Progress Visualization', raw h = 79, case range 23–107,
    SOC 7/5/7 with weights 0.30/0.30/0.40, alpha = beta = 0.5 ->
    Q = (79 - 23)/(107 - 23) = 0.67, SOC = 0.90, M = 0.60, P = (0.67 + 0.90)/2 = 0.78."""

    def test_dr16_reproduced_by_pinned_calculator(self):
        h = {"DR_MIN": 23, "DR16": 79, "DR_MAX": 107}
        q = scoring.minmax_qfd(h)
        self.assertAlmostEqual(q["DR16"], float(F(56, 84)), places=12)        # 2/3
        self.assertEqual((q["DR_MIN"], q["DR_MAX"]), (0.0, 1.0))
        self.assertNotAlmostEqual(q["DR16"], 79 / 107, places=3)               # not h/max (0.738)
        s = scoring.soc_weighted({"DR16": dict(zip(DIMS, (7, 5, 7)))},
                                 {"comprehensibility": 0.3, "manageability": 0.3, "meaningfulness": 0.4})
        self.assertAlmostEqual(s["DR16"], 0.9, places=12)                      # 0.3 + 0.2 + 0.4
        rows = {r["requirement_id"]: r for r in scoring.integrate(
            {"DR16": q["DR16"]}, {"DR16": s["DR16"]}, {"alpha": 0.5, "beta": 0.5})}
        self.assertAlmostEqual(rows["DR16"]["step12_multiplicative_joint_strength"], 0.6, places=12)
        self.assertAlmostEqual(rows["DR16"]["step13_weighted_additive_score"], float(F(2, 3) / 2 + F(9, 20)),
                               places=12)                                      # 0.7833...


class TestRoundOneRunRecomputed(unittest.TestCase):
    """Independent exact recomputation of the first-round run from its recorded inputs."""

    @classmethod
    def setUpClass(cls):
        cls.fx = json.loads(FX.read_text(encoding="utf-8"))
        fx = cls.fx
        cls.drs = fx["requirement_ids"]
        cls.k = fx["k"]
        cls.r = {(nid, d): row[j] for nid, row in fx["relation_matrix"].items() for j, d in enumerate(cls.drs)}
        cls.h = {d: sum(cls.k[n] * cls.r[(n, d)] for n in fx["need_ids"]) for d in cls.drs}
        lo, hi = min(cls.h.values()), max(cls.h.values())
        cls.q = {d: F(cls.h[d] - lo, hi - lo) for d in cls.drs}
        w = {x: F(fx["soc_weights"][x]).limit_denominator(1000) for x in DIMS}
        cls.s = {d: sum(w[x] * F(v - 1, 6) for x, v in zip(DIMS, fx["soc_ratings"][d])) for d in cls.drs}
        a = F(fx["integration_weights"]["alpha"]).limit_denominator(1000)
        b = F(fx["integration_weights"]["beta"]).limit_denominator(1000)
        cls.m = {d: cls.q[d] * cls.s[d] for d in cls.drs}
        cls.p = {d: a * cls.q[d] + b * cls.s[d] for d in cls.drs}

    def test_fixture_is_the_documented_simulated_run(self):
        self.assertEqual(self.fx["case_id"], "TEST_G_INTERVIEW15")
        self.assertIn("SIMULATED", self.fx["_about"])
        self.assertEqual(len(self.fx["need_ids"]), 32)
        self.assertEqual(len(self.drs), 22)
        self.assertNotIn("DR14", self.drs)
        self.assertTrue(all(v in scoring.VALID_RELATIONSHIPS for row in self.fx["relation_matrix"].values()
                            for v in row))

    def test_h_matches_recorded_and_range_is_18_to_160(self):
        self.assertEqual(self.h, self.fx["recorded"]["h"])
        self.assertEqual((min(self.h.values()), max(self.h.values())), (18, 160))
        self.assertEqual((self.h["DR21"], self.h["DR03"]), (18, 160))

    def test_recorded_scores_equal_exact_recomputation(self):
        rec = self.fx["recorded"]
        for name, exp in (("q", self.q), ("s", self.s), ("m", self.m), ("p", self.p)):
            for d in self.drs:
                self.assertAlmostEqual(rec[name][d], float(exp[d]), places=12, msg=f"{name} {d}")

    def test_recorded_ranks_equal_exact_recomputation(self):
        rec = self.fx["recorded"]
        self.assertEqual(rec["qfd_only_rank"], comp_ranks(self.q))
        self.assertEqual(rec["multiplicative_rank"], comp_ranks(self.m))
        self.assertEqual(rec["weighted_additive_rank"], comp_ranks(self.p))
        # the only exact tie of the run: DR01 and DR04 share h = 107 -> QFD-only rank 7, next rank 9
        self.assertEqual((rec["qfd_only_rank"]["DR01"], rec["qfd_only_rank"]["DR04"]), (7, 7))
        self.assertNotIn(8, rec["qfd_only_rank"].values())

    def test_engine_compute_qfd_reproduces_recorded_run(self):
        needs = [{"need_id": n} for n in self.fx["need_ids"]]
        reqs = [{"requirement_id": d, "relations": [{"need_id": n, "strength": self.r[(n, d)]}
                                                    for n in self.fx["need_ids"]]} for d in self.drs]
        imp = [{"need_id": n, "score": v} for n, v in self.k.items()]
        out = calc.compute_qfd(needs, reqs, imp, [])
        self.assertEqual(out["status"], "ok")
        self.assertEqual(out["h"], self.fx["recorded"]["h"])
        for d in self.drs:
            self.assertAlmostEqual(out["q"][d], float(self.q[d]), places=12)

    def test_normalisation_is_minmax_not_h_over_max(self):
        rec = self.fx["recorded"]["q"]
        self.assertEqual(rec["DR21"], 0.0)                     # min of the active set -> 0
        self.assertEqual(rec["DR03"], 1.0)
        self.assertNotAlmostEqual(rec["DR21"], 18 / 160, places=6)   # h/max would give 0.1125
        self.assertAlmostEqual(rec["DR08"], float(F(118 - 18, 160 - 18)), places=12)


class TestActiveSetAndMissingValues(unittest.TestCase):
    """D = assessed, active DRs of the case; nothing missing becomes 0."""

    NEEDS = [{"need_id": "UR01"}, {"need_id": "UR02"}]
    IMP = [{"need_id": "UR01", "score": 5}, {"need_id": "UR02", "score": 2}]

    @staticmethod
    def req(rid, s1, s2):
        return {"requirement_id": rid, "relations": [{"need_id": "UR01", "strength": s1},
                                                    {"need_id": "UR02", "strength": s2}]}

    def test_excluded_dr_outside_minmax_reference_range(self):
        reqs = [self.req("DR01", 9, 0), self.req("DR02", 3, 3), self.req("DR03", 1, 1), self.req("DR04", 0, 0)]
        full = calc.compute_qfd(self.NEEDS, reqs, self.IMP, [])
        self.assertEqual(full["h"], {"DR01": 45, "DR02": 21, "DR03": 7, "DR04": 0})
        self.assertAlmostEqual(full["q"]["DR03"], 7 / 45, places=12)
        excl = calc.compute_qfd(self.NEEDS, reqs, self.IMP, [], excluded_requirement_ids=["DR04"])
        self.assertEqual(excl["active_requirement_ids"], ["DR01", "DR02", "DR03"])
        self.assertNotIn("DR04", excl["h"])
        self.assertAlmostEqual(excl["q"]["DR03"], 0.0, places=12)              # new min = 7
        self.assertAlmostEqual(excl["q"]["DR02"], (21 - 7) / (45 - 7), places=12)

    def test_unassessed_relation_blocks_instead_of_zero(self):
        reqs = [self.req("DR01", 9, None), self.req("DR02", 3, 3)]
        out = calc.compute_qfd(self.NEEDS, reqs, self.IMP, [])
        self.assertEqual(out["status"], "relations_incomplete")
        self.assertEqual(out["relations_missing"], ["DR01xUR02"])
        self.assertIsNone(out["h"])
        self.assertIsNone(out["q"])

    def test_missing_importance_blocks_instead_of_zero(self):
        out = calc.compute_qfd(self.NEEDS, [self.req("DR01", 9, 1), self.req("DR02", 3, 3)], self.IMP[:1], [])
        self.assertEqual(out["status"], "importance_missing")
        self.assertEqual(out["importance_missing"], ["UR02"])
        self.assertIsNone(out["q"])

    def test_equal_h_is_undefined_not_zero_or_one(self):
        out = calc.compute_qfd(self.NEEDS, [self.req("DR01", 3, 0), self.req("DR02", 3, 0)], self.IMP, [])
        self.assertEqual(out["status"], "minmax_undefined")
        self.assertIsNone(out["q"])


if __name__ == "__main__":
    unittest.main()
