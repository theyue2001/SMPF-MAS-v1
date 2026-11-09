"""G3/G4 engineering checks on two independent fictional fixtures (tests/fixtures/g34).

Every expected value below is a literal, derived by hand with exact fractions
(docs/G3G4_EXPORT_TESTS.md); none is produced by smpf_scoring / smpf_mas.scoring.
Decisions and approvals are synthetic_test_reviewer records (synthetic_test_only):
engineering checks only, never research approvals.
"""
import json
import unittest
from fractions import Fraction as F

from smpf_mas.reviewer import review_until_blocked
from smpf_mas.util import ROOT, read_json
from smpf_mas.workflow import DecisionError, MASRun

from tests.helpers import TmpCase, decide, open_codes, test_decision

G34 = ROOT / "tests" / "fixtures" / "g34"
LIBRARY_DIR = G34 / "g34_library"
GARDEN_DIR = G34 / "g34_garden"
DIMS = ("comprehensibility", "manageability", "meaningfulness")
SELECTABLE = ("multiplicative_step12", "weighted_additive_step13")

# (x - 1) / 6 for every value of the 1–7 scale
NORM = {1: F(0), 2: F(1, 6), 3: F(1, 3), 4: F(1, 2), 5: F(2, 3), 6: F(5, 6), 7: F(1)}

# ---- Fixture A: SYN_G34_LIBRARY (w = 0.2/0.3/0.5, α/β = 0.6/0.4)
LIBRARY = {
    "case_id": "SYN_G34_LIBRARY",
    "soc_weights": {"comprehensibility": 0.2, "manageability": 0.3, "meaningfulness": 0.5},
    "integration_weights": {"alpha": 0.6, "beta": 0.4},
    "k": {"UR01": 5, "UR02": 3, "UR03": 4, "UR04": 2},
    "h": {"DR01": 57, "DR02": 44, "DR03": 13, "DR04": 40, "DR05": 44},   # min 13, max 57, range 44
    "q": {"DR01": F(1), "DR02": F(31, 44), "DR03": F(0), "DR04": F(27, 44), "DR05": F(31, 44)},
    "ratings": {"DR01": (2, 3, 1), "DR02": (6, 5, 7), "DR03": (4, 4, 4), "DR04": (7, 6, 5), "DR05": (3, 2, 6)},
    "n": {"DR01": (F(1, 6), F(1, 3), F(0)), "DR02": (F(5, 6), F(2, 3), F(1)), "DR03": (F(1, 2), F(1, 2), F(1, 2)),
          "DR04": (F(1), F(5, 6), F(2, 3)), "DR05": (F(1, 3), F(1, 6), F(5, 6))},
    "s": {"DR01": F(2, 15), "DR02": F(13, 15), "DR03": F(1, 2), "DR04": F(47, 60), "DR05": F(8, 15)},
    "m": {"DR01": F(2, 15), "DR02": F(403, 660), "DR03": F(0), "DR04": F(423, 880), "DR05": F(62, 165)},
    "p": {"DR01": F(49, 75), "DR02": F(2539, 3300), "DR03": F(1, 5), "DR04": F(2249, 3300), "DR05": F(2099, 3300)},
    "rank_qfd": {"DR01": 1, "DR02": 2, "DR03": 5, "DR04": 4, "DR05": 2},   # tie DR02 = DR05 (same h)
    "rank_m": {"DR01": 4, "DR02": 1, "DR03": 5, "DR04": 2, "DR05": 3},
    "rank_p": {"DR01": 3, "DR02": 1, "DR03": 5, "DR04": 2, "DR05": 4},
    "final_order": {"multiplicative_step12": ["DR02", "DR04", "DR05", "DR01", "DR03"],
                    "weighted_additive_step13": ["DR02", "DR04", "DR01", "DR05", "DR03"]},
}

# ---- Fixture B: SYN_G34_GARDEN (w = 0.5/0.25/0.25, α/β = 0.3/0.7)
GARDEN = {
    "case_id": "SYN_G34_GARDEN",
    "soc_weights": {"comprehensibility": 0.5, "manageability": 0.25, "meaningfulness": 0.25},
    "integration_weights": {"alpha": 0.3, "beta": 0.7},
    "k": {"UR01": 1, "UR02": 4, "UR03": 5},
    "h": {"DR01": 61, "DR02": 18, "DR03": 30, "DR04": 18},                # min 18 (two DRs), max 61, range 43
    "q": {"DR01": F(1), "DR02": F(0), "DR03": F(12, 43), "DR04": F(0)},
    "ratings": {"DR01": (1, 2, 2), "DR02": (3, 6, 6), "DR03": (6, 4, 2), "DR04": (7, 5, 4)},
    "n": {"DR01": (F(0), F(1, 6), F(1, 6)), "DR02": (F(1, 3), F(5, 6), F(5, 6)), "DR03": (F(5, 6), F(1, 2), F(1, 6)),
          "DR04": (F(1), F(2, 3), F(1, 2))},
    "s": {"DR01": F(1, 12), "DR02": F(7, 12), "DR03": F(7, 12), "DR04": F(19, 24)},
    "m": {"DR01": F(1, 12), "DR02": F(0), "DR03": F(7, 43), "DR04": F(0)},  # Q = 0 -> M = 0 (P > 0)
    "p": {"DR01": F(43, 120), "DR02": F(49, 120), "DR03": F(2539, 5160), "DR04": F(133, 240)},
    "rank_qfd": {"DR01": 1, "DR02": 3, "DR03": 2, "DR04": 3},              # tie DR02 = DR04
    "rank_m": {"DR01": 2, "DR02": 3, "DR03": 1, "DR04": 3},                # tie DR02 = DR04 (both 0)
    "rank_p": {"DR01": 4, "DR02": 3, "DR03": 2, "DR04": 1},
    "final_order": {"multiplicative_step12": ["DR03", "DR01", "DR02", "DR04"],
                    "weighted_additive_step13": ["DR04", "DR03", "DR02", "DR01"]},
}

FIXTURES = {"g34_library": (LIBRARY_DIR, LIBRARY), "g34_garden": (GARDEN_DIR, GARDEN)}


def f(x) -> float:
    return float(x)


def complete_run(tc: TmpCase, folder, method: str, ab: dict | None = None, name: str | None = None):
    """Drive a fixture (optionally with other PROPOSED α/β) to completion with a
    synthetic test decision. Returns (case, run)."""
    if ab is not None:
        def edit(files):
            files["run_config.json"]["integration_weights"] = ab
        folder = tc.variant(folder, name or f"{folder.name}_ab", edit)
    case, run = tc.mas(folder)
    review_until_blocked(run, case, method_decision=test_decision(case, method))
    st = run.state()
    tc.assertEqual((st["phase"], st["status"]), ("completed", "completed"), run.requests())
    return case, run


def mem(run, key):
    return run.ctx.memory.get("human", run.ctx.case_id, key)


class G34Assertions:
    def assertClose(self, got, exp, msg=None):
        self.assertAlmostEqual(got, f(exp), places=12, msg=msg)

    def assertDictClose(self, got: dict, exp: dict, label: str):
        self.assertEqual(set(got), set(exp), label)
        for k, v in exp.items():
            self.assertClose(got[k], v, f"{label}.{k}")

    def assert_all_values(self, run, E: dict, method: str):
        c2, c3 = mem(run, "stage2/qfd_calc"), mem(run, "stage3/soc_calc")
        self.assertEqual(c2["h"], E["h"])
        self.assertDictClose(c2["q"], E["q"], "Q")
        self.assertEqual(c2["qfd_only_rank"], E["rank_qfd"])
        self.assertEqual(c3["weights"], E["soc_weights"])
        self.assertEqual(c3["ratings"], {r: dict(zip(DIMS, v)) for r, v in E["ratings"].items()})
        for i, d in enumerate(DIMS):
            self.assertDictClose(c3["normalized"][d], {r: v[i] for r, v in E["n"].items()}, f"n.{d}")
        self.assertDictClose(c3["s"], E["s"], "S")
        pri = mem(run, "stage4/prioritization")
        self.assertEqual(pri["integration_weights"], E["integration_weights"])
        rows = {r["requirement_id"]: r for r in pri["requirements"]}
        self.assertEqual(set(rows), set(E["h"]))
        for rid, row in rows.items():
            self.assertClose(row["qfd_normalized"], E["q"][rid], f"{rid} Q")
            self.assertClose(row["soc_weighted"], E["s"][rid], f"{rid} S")
            self.assertClose(row["step12_multiplicative_joint_strength"], E["m"][rid], f"{rid} M")
            self.assertClose(row["step13_weighted_additive_score"], E["p"][rid], f"{rid} P")
            self.assertEqual(row["qfd_only_rank"], E["rank_qfd"][rid], rid)
            self.assertEqual(row["multiplicative_rank"], E["rank_m"][rid], rid)
            self.assertEqual(row["weighted_additive_rank"], E["rank_p"][rid], rid)
        self.assertEqual(pri["final_method"], method)
        fs = mem(run, "stage4/final_selection")
        self.assertEqual(fs["method"], method)
        self.assertEqual(fs["ordered_requirement_ids"], E["final_order"][method])
        self.assertEqual(fs["decision_id"], f"SYN-TEST-{E['case_id']}")
        return pri, fs


class TestG34Fixtures(unittest.TestCase):
    def test_fixtures_are_fictional_synthetic_and_independent(self):
        ids = set()
        for name, (folder, E) in FIXTURES.items():
            cfg = read_json(folder / "run_config.json")
            self.assertEqual(cfg["type"], "SYNTHETIC_ENGINEERING_ONLY", name)
            self.assertEqual(cfg["case_id"], E["case_id"])
            self.assertIn("虛構", cfg["scenario"])
            self.assertEqual(cfg["soc_weights"], E["soc_weights"])
            self.assertEqual(cfg["integration_weights"], E["integration_weights"])
            ids.add(cfg["case_id"])
            for ev in read_json(folder / "evidence.json"):
                self.assertTrue(ev["deidentified_excerpt"].startswith("虛構"), ev["evidence_id"])
        self.assertTrue(ids.isdisjoint({read_json(ROOT / "07_Pilot_Cases" / s / "run_config.json")["case_id"]
                                        for s in ("synthetic_01", "synthetic_02")}))

    def test_fixture_inputs_and_documented_expectations_match_literals(self):
        for name, (folder, E) in FIXTURES.items():
            with self.subTest(name):
                needs = {n["need_id"]: n["importance"] for n in read_json(folder / "structured_needs.json")}
                self.assertEqual(needs, E["k"])
                soc = {a["requirement_id"]: tuple(a["ratings"][d] for d in DIMS)
                       for a in read_json(folder / "soc_assessments.json")}
                self.assertEqual(soc, E["ratings"])
                exp = read_json(folder / "expected_calculation_output.json")
                self.assertEqual(exp["qfd_raw"], E["h"])
                self.assertEqual({k: F(v) for k, v in exp["qfd_normalized_fraction"].items()}, E["q"])
                self.assertEqual({k: F(v) for k, v in exp["soc_weighted_fraction"].items()}, E["s"])
                self.assertEqual({k: F(v) for k, v in exp["step12_fraction"].items()}, E["m"])
                self.assertEqual({k: F(v) for k, v in exp["step13_fraction"].items()}, E["p"])
                for row in exp["all_requirement_scores_and_ranks"]:
                    rid = row["requirement_id"]
                    self.assertEqual((row["qfd_only_rank"], row["multiplicative_rank"], row["weighted_additive_rank"]),
                                     (E["rank_qfd"][rid], E["rank_m"][rid], E["rank_p"][rid]))

    def test_rankings_differ_and_contain_ties(self):
        for E in (LIBRARY, GARDEN):
            self.assertNotEqual(E["rank_qfd"], E["rank_m"])
            self.assertNotEqual(E["rank_m"], E["rank_p"])
            self.assertNotEqual(E["rank_qfd"], E["rank_p"])
            self.assertLess(len(set(E["rank_qfd"].values())), len(E["rank_qfd"]))  # a tie in QFD-only
        self.assertLess(len(set(GARDEN["rank_m"].values())), len(GARDEN["rank_m"]))  # a tie in M
        self.assertEqual({x for E in (LIBRARY, GARDEN) for v in E["ratings"].values() for x in v}, set(range(1, 8)))


class TestG34Calculations(G34Assertions, TmpCase):
    def test_library_steps_8_to_13_weighted_additive(self):
        case, run = complete_run(self, LIBRARY_DIR, "weighted_additive_step13")
        self.assert_all_values(run, LIBRARY, "weighted_additive_step13")
        # the Q = 0 requirement has M = 0 but P > 0, and is kept with its mandatory privacy tag
        pri = mem(run, "stage4/prioritization")
        dr03 = next(r for r in pri["requirements"] if r["requirement_id"] == "DR03")
        self.assertEqual((dr03["qfd_normalized"], dr03["step12_multiplicative_joint_strength"]), (0.0, 0.0))
        self.assertClose(dr03["step13_weighted_additive_score"], F(1, 5))
        req = mem(run, "stage2/requirements")
        self.assertEqual(req["mandatory_review_tags"][0]["requirement_id"], "DR03")

    def test_garden_steps_8_to_13_multiplicative_keeps_ties(self):
        case, run = complete_run(self, GARDEN_DIR, "multiplicative_step12")
        pri, fs = self.assert_all_values(run, GARDEN, "multiplicative_step12")
        rows = {r["requirement_id"]: r for r in fs["rows"]}
        # tie (M = 0 for DR02 and DR04): equal ranks are retained; the listed order only breaks the tie by ID
        self.assertEqual(rows["DR02"]["multiplicative_rank"], rows["DR04"]["multiplicative_rank"])
        self.assertEqual(rows["DR02"]["step12_multiplicative_joint_strength"], 0.0)
        self.assertEqual(rows["DR04"]["step12_multiplicative_joint_strength"], 0.0)
        self.assertGreater(rows["DR04"]["step13_weighted_additive_score"], rows["DR02"]["step13_weighted_additive_score"])

    def test_every_scale_value_1_to_7_normalised_by_engine(self):
        seen = {}
        for folder in (LIBRARY_DIR, GARDEN_DIR):
            case, run = complete_run(self, folder, "weighted_additive_step13")
            c3 = mem(run, "stage3/soc_calc")
            for rid, ratings in c3["ratings"].items():
                for d in DIMS:
                    x, n = ratings[d], c3["normalized"][d][rid]
                    self.assertClose(n, NORM[x], f"{case.case_id} {rid}.{d}")
                    seen.setdefault(x, n)
        self.assertEqual(sorted(seen), [1, 2, 3, 4, 5, 6, 7])

    def test_three_rankings_unchanged_by_the_chosen_method(self):
        out = {}
        for method in SELECTABLE:
            case, run = complete_run(self, LIBRARY_DIR, method)
            pri = mem(run, "stage4/prioritization")
            out[method] = ({r["requirement_id"]: {k: v for k, v in r.items()} for r in pri["requirements"]},
                           mem(run, "stage4/final_selection")["ordered_requirement_ids"], pri["final_method"])
            self.assertEqual(mem(run, "stage2/qfd_calc")["qfd_only_rank"], LIBRARY["rank_qfd"])
        (rows_m, order_m, fm), (rows_p, order_p, fp) = out["multiplicative_step12"], out["weighted_additive_step13"]
        self.assertEqual(rows_m, rows_p)  # same scores and three independent ranks whichever method is chosen
        self.assertEqual((fm, fp), SELECTABLE)
        self.assertEqual(order_m, LIBRARY["final_order"]["multiplicative_step12"])
        self.assertEqual(order_p, LIBRARY["final_order"]["weighted_additive_step13"])
        self.assertNotEqual(order_m, order_p)

    def test_alpha_one_beta_zero_gives_qfd_only_order(self):
        ab = {"alpha": 1.0, "beta": 0.0}
        case, run = complete_run(self, LIBRARY_DIR, "weighted_additive_step13", ab, "lib_a1")
        appr = mem(run, "human/weights/integration")
        self.assertEqual((appr["weights"], appr["provenance"]), (ab, "synthetic_test_reviewer"))
        pri = mem(run, "stage4/prioritization")
        self.assertEqual(pri["integration_weights"], ab)
        for r in pri["requirements"]:
            rid = r["requirement_id"]
            self.assertClose(r["step13_weighted_additive_score"], LIBRARY["q"][rid])
            self.assertEqual(r["weighted_additive_rank"], LIBRARY["rank_qfd"][rid])  # incl. the DR02 = DR05 tie
            self.assertEqual(r["multiplicative_rank"], LIBRARY["rank_m"][rid])      # M does not depend on α
        self.assertEqual(mem(run, "stage4/final_selection")["ordered_requirement_ids"],
                         ["DR01", "DR02", "DR05", "DR04", "DR03"])

    def test_alpha_zero_beta_one_gives_soc_order_with_cross_rating_tie(self):
        ab = {"alpha": 0.0, "beta": 1.0}
        case, run = complete_run(self, GARDEN_DIR, "weighted_additive_step13", ab, "garden_a0")
        pri = mem(run, "stage4/prioritization")
        rows = {r["requirement_id"]: r for r in pri["requirements"]}
        for rid, r in rows.items():
            self.assertClose(r["step13_weighted_additive_score"], GARDEN["s"][rid])
            self.assertEqual(r["qfd_only_rank"], GARDEN["rank_qfd"][rid])
        # DR02 (3,6,6) and DR03 (6,4,2) both give S = 7/12: competition ranks 1, 2, 2, 4
        self.assertEqual({rid: r["weighted_additive_rank"] for rid, r in rows.items()},
                         {"DR01": 4, "DR02": 2, "DR03": 2, "DR04": 1})
        self.assertEqual(mem(run, "stage4/final_selection")["ordered_requirement_ids"], ["DR04", "DR02", "DR03", "DR01"])

    def test_minmax_uses_only_the_active_set_after_g2_exclusion(self):
        def edit(files):  # DR01|UR02 not evaluated -> reviewer excludes DR01 (the max) at G2
            for r in files["qfd_requirements.json"]:
                if r["requirement_id"] == "DR01":
                    r["relations"][1]["strength"] = None
        case, run = self.mas(self.variant(LIBRARY_DIR, "lib_excl", edit))
        review_until_blocked(run, case)
        self.assertEqual(open_codes(run), {"RELATION_NOT_EVALUATED"})
        decide(run, "explicitly_not_evaluate", subjects=["DR01"])
        review_until_blocked(run, case, method_decision=test_decision(case))
        self.assertEqual(run.state()["status"], "completed")
        c2 = mem(run, "stage2/qfd_calc")
        self.assertEqual(c2["active_requirement_ids"], ["DR02", "DR03", "DR04", "DR05"])
        self.assertEqual(c2["h"], {"DR02": 44, "DR03": 13, "DR04": 40, "DR05": 44})  # new max 44, range 31
        exp_q = {"DR02": F(1), "DR03": F(0), "DR04": F(27, 31), "DR05": F(1)}
        exp_m = {"DR02": F(13, 15), "DR03": F(0), "DR04": F(423, 620), "DR05": F(8, 15)}
        exp_p = {"DR02": F(71, 75), "DR03": F(1, 5), "DR04": F(3887, 4650), "DR05": F(61, 75)}
        self.assertDictClose(c2["q"], exp_q, "Q")
        rows = {r["requirement_id"]: r for r in mem(run, "stage4/prioritization")["requirements"]}
        self.assertEqual(set(rows), set(exp_q))
        for rid in rows:
            self.assertClose(rows[rid]["step12_multiplicative_joint_strength"], exp_m[rid])
            self.assertClose(rows[rid]["step13_weighted_additive_score"], exp_p[rid])
        self.assertEqual({k: r["qfd_only_rank"] for k, r in rows.items()}, {"DR02": 1, "DR03": 4, "DR04": 3, "DR05": 1})
        self.assertEqual({k: r["multiplicative_rank"] for k, r in rows.items()}, {"DR02": 1, "DR03": 4, "DR04": 2, "DR05": 3})
        self.assertEqual({k: r["weighted_additive_rank"] for k, r in rows.items()}, {"DR02": 1, "DR03": 4, "DR04": 2, "DR05": 3})
        g3 = mem(run, "gate/G3/report")
        self.assertIn(("SOC_FOR_EXCLUDED_DR_IGNORED", "DR01"), {(i["code"], i["subject"]) for i in g3["issues"]})

    def test_partial_soc_abstain_blocks_g3_and_is_never_filled(self):
        def edit(files):
            for a in files["soc_assessments.json"]:
                if a["requirement_id"] == "DR04":  # one dimension missing, agent flags needs_review
                    a["ratings"]["meaningfulness"] = None
                    a["status"] = "needs_review"
                if a["requirement_id"] == "DR05":  # abstains although numbers are present
                    a["status"] = "abstain"
        case, run = self.mas(self.variant(LIBRARY_DIR, "lib_partial", edit))
        review_until_blocked(run, case, method_decision=test_decision(case))  # accepts every waivable issue
        st = run.state()
        self.assertEqual((st["phase"], st["status"]), ("G3", "awaiting_human"))
        req = run.requests()[0]
        self.assertEqual({(i["code"], i["subject"], i["waivable"]) for i in req["issues"]},
                         {("SOC_RATING_MISSING", "DR04", False), ("SOC_ABSTAIN", "DR05", False)})
        self.assertNotIn("accept", req["allowed_decisions"])
        calc = mem(run, "stage3/soc_calc")
        self.assertEqual((calc["status"], calc["missing"]), ("ratings_incomplete", ["DR04", "DR05"]))
        self.assertIsNone(calc["s"])
        self.assertIsNone(calc["normalized"])
        self.assertEqual(sorted(calc["ratings"]), ["DR01", "DR02", "DR03"])
        soc = {a["requirement_id"]: a for a in mem(run, "stage3/soc")["assessments"]}
        self.assertIsNone(soc["DR04"]["ratings"]["meaningfulness"])  # never filled with 1, 0 or 4
        self.assertIsNone(mem(run, "approved/G3"))
        self.assertIsNone(mem(run, "stage4/prioritization"))
        with self.assertRaises(DecisionError):
            decide(run, "accept")

    def test_soc_and_integration_weights_must_be_valid_and_sum_to_one(self):
        case, run = self.mas(GARDEN_DIR)
        review_until_blocked(run, case, max_rounds=1)  # G1 only
        run.advance()
        self.assertIn("SOC_WEIGHTS_NOT_APPROVED", open_codes(run))
        base = {"decision_id": "SYN-BAD", "approved_by_role": "synthetic_test_reviewer", "approved_at": "synthetic",
                "provenance": "synthetic_test_reviewer"}
        for bad in ({"comprehensibility": 0.33, "manageability": 0.33, "meaningfulness": 0.33},
                    {"comprehensibility": 0.5, "manageability": 0.25, "meaningfulness": 0.250001},
                    {"comprehensibility": 1.2, "manageability": -0.1, "meaningfulness": -0.1},
                    {"comprehensibility": 0.5, "manageability": 0.5},
                    {"comprehensibility": "0.5", "manageability": 0.25, "meaningfulness": 0.25}):
            with self.subTest(bad=bad), self.assertRaises(DecisionError):
                decide(run, "provide_input", payload={"soc_weights_approval": dict(base, weights=bad)})
        self.assertIsNone(mem(run, "human/weights/soc"))
        calc = mem(run, "stage3/soc_calc")
        self.assertEqual(calc["status"], "weights_not_approved")
        self.assertIsNone(calc["s"])
        # the same rule applies to α/β and to pre-registered approvals
        with self.assertRaises(DecisionError):
            decide(run, "provide_input", payload={"integration_weights_approval": dict(
                base, weights={"alpha": 0.6, "beta": 0.5})})
        with self.assertRaises(DecisionError):
            MASRun.create(case, "B1", run.ctx.backend, {"soc_weights_approval": dict(
                base, weights={"comprehensibility": 0.4, "manageability": 0.4, "meaningfulness": 0.4})}, self.runs)
        self.assertEqual(run.state()["status"], "awaiting_human")

    def test_method_decision_with_invalid_weights_or_version_is_not_final(self):
        case, run = self.mas(GARDEN_DIR)
        review_until_blocked(run, case)
        self.assertEqual(open_codes(run), {"METHOD_SELECTION_REQUIRED"})
        n_dec = len(mem(run, "human/decisions"))
        bad = test_decision(case, soc_weights={"comprehensibility": 0.5, "manageability": 0.25, "meaningfulness": 0.2})
        with self.assertRaises(ValueError):  # refused before anything is written
            decide(run, "provide_input", payload={"method_decision": bad})
        self.assertEqual(len(mem(run, "human/decisions")), n_dec)
        self.assertIsNone(mem(run, "human/method_decision"))
        decide(run, "provide_input", payload={"method_decision": test_decision(case, method_version="formula 0.6")})
        run.advance()
        self.assertIn("METHOD_VERSION_MISMATCH", open_codes(run))
        self.assertNotEqual(run.state()["status"], "completed")
        self.assertIsNone(mem(run, "approved/G4"))


if __name__ == "__main__":
    unittest.main()
