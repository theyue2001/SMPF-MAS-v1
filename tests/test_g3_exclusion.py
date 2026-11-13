"""RD-G3EXCL-20261113 (engine 0.5.1): a DR explicitly not evaluated at G3 leaves the effective DR set.

Expected values are the hand-derived literals of test_g34_calculations
(test_minmax_uses_only_the_active_set_after_g2_exclusion: DR01 removed -> new max 44, range 31); none comes
from the engine. Synthetic fixtures and synthetic_test_reviewer decisions only: engineering checks, not research
approvals. The scoring formulas, weights and ranking methods are untouched by this change; these tests also
prove the G3 route and the G2 route give identical numbers.
"""
import unittest
from fractions import Fraction as F

from smpf_mas.reviewer import review_until_blocked
from smpf_mas.views import current_approval

from tests.helpers import SYN, TmpCase, decide, log_events, open_codes, test_decision
from tests.test_g34_calculations import LIBRARY_DIR

EXP_Q = {"DR02": F(1), "DR03": F(0), "DR04": F(27, 31), "DR05": F(1)}
EXP_M = {"DR02": F(13, 15), "DR03": F(0), "DR04": F(423, 620), "DR05": F(8, 15)}
EXP_P = {"DR02": F(71, 75), "DR03": F(1, 5), "DR04": F(3887, 4650), "DR05": F(61, 75)}


def mem(run, key):
    return run.ctx.memory.get("human", run.ctx.case_id, key)


class TestG3Exclusion(TmpCase):
    def run_g3_exclusion(self, name="lib_g3"):
        case, run = self.mas(self.variant(LIBRARY_DIR, name, lambda f: None))
        review_until_blocked(run, case, method_decision=test_decision(case), exclusions={"G3": ["DR01"]})
        return case, run

    def test_g3_exclusion_removes_the_dr_everywhere_and_renormalises_q(self):
        case, run = self.run_g3_exclusion()
        self.assertEqual(run.state()["status"], "completed")
        v = run.ctx.memory.view("human")
        self.assertEqual(current_approval(v, "G2")["active_requirement_ids"], ["DR02", "DR03", "DR04", "DR05"])
        self.assertEqual(current_approval(v, "G2")["excluded_requirement_ids"], ["DR01"])
        c2, c3 = mem(run, "stage2/qfd_calc"), mem(run, "stage3/soc_calc")
        self.assertEqual(c2["active_requirement_ids"], ["DR02", "DR03", "DR04", "DR05"])
        self.assertEqual(c2["h"], {"DR02": 44, "DR03": 13, "DR04": 40, "DR05": 44})
        self.assertEqual(set(c3["s"]), {"DR02", "DR03", "DR04", "DR05"})  # no S for the excluded DR
        for rid, q in EXP_Q.items():
            self.assertAlmostEqual(c2["q"][rid], float(q), places=12)
        pri = mem(run, "stage4/prioritization")
        rows = {r["requirement_id"]: r for r in pri["requirements"]}
        self.assertEqual(set(rows), set(EXP_Q))  # absent from the final ranking tables
        for rid in rows:
            self.assertAlmostEqual(rows[rid]["step12_multiplicative_joint_strength"], float(EXP_M[rid]), places=12)
            self.assertAlmostEqual(rows[rid]["step13_weighted_additive_score"], float(EXP_P[rid]), places=12)
        self.assertEqual({k: r["multiplicative_rank"] for k, r in rows.items()}, {"DR02": 1, "DR03": 4, "DR04": 2, "DR05": 3})
        self.assertEqual({k: r["weighted_additive_rank"] for k, r in rows.items()}, {"DR02": 1, "DR03": 4, "DR04": 2, "DR05": 3})
        self.assertNotIn("DR01", mem(run, "stage4/final_selection")["ordered_requirement_ids"])
        g3 = mem(run, "gate/G3/report")
        self.assertIn(("SOC_FOR_EXCLUDED_DR_IGNORED", "DR01"), {(i["code"], i["subject"]) for i in g3["issues"]})
        self.assertNotIn("SOC_EXCLUDED_REQUIRES_G2_REVISION", {i["code"] for i in g3["issues"]})
        self.assertEqual(mem(run, "workflow/exclusions")["G3"], ["DR01"])  # the G3 decision stays on record

    def test_g3_route_equals_g2_route(self):
        _, run3 = self.run_g3_exclusion("lib_g3")

        def edit(files):  # the existing G2 route: DR01|UR02 not evaluated -> excluded at G2
            for r in files["qfd_requirements.json"]:
                if r["requirement_id"] == "DR01":
                    r["relations"][1]["strength"] = None
        case2, run2 = self.mas(self.variant(LIBRARY_DIR, "lib_g2", edit))
        review_until_blocked(run2, case2)
        decide(run2, "explicitly_not_evaluate", subjects=["DR01"])
        review_until_blocked(run2, case2, method_decision=test_decision(case2))
        self.assertEqual(run2.state()["status"], "completed")
        p3, p2 = mem(run3, "stage4/prioritization"), mem(run2, "stage4/prioritization")
        self.assertEqual(p3["requirements"], p2["requirements"])
        self.assertEqual(mem(run3, "stage4/final_selection")["ordered_requirement_ids"],
                         mem(run2, "stage4/final_selection")["ordered_requirement_ids"])

    def test_no_agent_is_re_run_and_the_log_chain_holds(self):
        _, run = self.run_g3_exclusion()
        started = [e["stage"] for e in log_events(run, "stage_started")]
        self.assertEqual(started.count("stage3"), 1)  # the SOC evaluator is not asked again
        self.assertEqual(started.count("stage2"), 1)
        types = [e["event_type"] for e in log_events(run)]
        self.assertIn("g3_exclusion_returned_to_g2", types)
        self.assertIn("g3_exclusion_resume_g3", types)
        self.assertTrue(run.ctx.log.verify()[0])
        g2_versions = [h for h in run.ctx.log.read() if h["event_type"] == "approval_superseded"]
        self.assertTrue(g2_versions)  # the earlier G2 approval stays readable and is marked superseded

    def test_other_drs_keep_their_soc_ratings(self):
        _, run = self.run_g3_exclusion()
        soc = {a["requirement_id"]: a["ratings"] for a in mem(run, "stage3/soc")["assessments"]}
        c3 = mem(run, "stage3/soc_calc")
        self.assertIn("DR01", soc)  # the candidate output is kept as evidence
        for rid in ("DR02", "DR03", "DR04", "DR05"):
            self.assertIn(rid, c3["s"])

    def test_a_dr_still_in_the_g2_set_cannot_pass_g3_silently(self):
        """Guard for a run recorded before 0.5.1: G3 exclusion present but the DR is still approved at G2."""
        def edit(f):
            f["soc_assessments.json"][1]["ratings"]["meaningfulness"] = None
            f["soc_assessments.json"][1]["status"] = "abstain"
        case, run = self.mas(self.variant(SYN[0], "guard", edit))
        review_until_blocked(run, case)
        self.assertEqual(run.state()["phase"], "G3")
        excl = dict(run.coord.mem.get("workflow/exclusions"))
        excl["G3"] = ["DR02"]
        run.coord.mem.put("workflow/exclusions", excl)  # as an older engine would have left it
        st = run.coord.load()
        st["phase"], st["status"] = "G3", "running"
        run.coord.save(st)
        run.advance()
        codes = {i["code"] for i in mem(run, "gate/G3/report")["issues"]}  # the fresh report of the re-check
        self.assertIn("SOC_EXCLUDED_REQUIRES_G2_REVISION", codes)
        self.assertNotIn("SOC_ABSTAIN", codes)  # an excluded DR is not SOC-checked any more


if __name__ == "__main__":
    unittest.main()
