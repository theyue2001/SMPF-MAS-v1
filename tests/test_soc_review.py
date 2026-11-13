"""Engine 0.4.4 (P1, RD-P1-20261109): human SOC rating review at G3.

SOC SOP step 4 keeps an abstention open for a person to supply; this path lets
the person give explicit 1–7 ratings (with rationale and evidence) per DR ×
dimension. Nothing is ever filled automatically, the reviews are bound to the
SOC version they were made against, and the approved formula is untouched."""
from smpf_mas import soc_review
from smpf_mas.reviewer import review_until_blocked
from smpf_mas.workflow import DecisionError

from tests.helpers import SYN, TmpCase, decide, log_events, open_codes

DIMS = ("comprehensibility", "manageability", "meaningfulness")


def rec(rid, dim, rating, rationale="synthetic test: human review", ev=()):
    return {"requirement_id": rid, "dimension": dim, "rating": rating, "rationale": rationale,
            "evidence_ids": list(ev)}


class TestSOCHumanReview(TmpCase):
    def _abstain_run(self):
        def edit(f):
            f["soc_assessments.json"][1]["ratings"]["meaningfulness"] = None
            f["soc_assessments.json"][1]["status"] = "abstain"
        case, run = self.mas(self.variant(SYN[0], "p1", edit))
        review_until_blocked(run, case)
        self.assertEqual(run.state()["phase"], "G3")
        self.assertEqual(open_codes(run), {"SOC_ABSTAIN"})
        return case, run

    def _get(self, run, case, key):
        return run.ctx.memory.get("human", case.case_id, key)

    def _dr02(self, run, case):
        return next(a for a in self._get(run, case, "stage3/soc")["assessments"] if a["requirement_id"] == "DR02")

    def test_nothing_is_filled_and_bad_records_are_refused(self):
        case, run = self._abstain_run()
        req = run.requests()[0]
        self.assertIn("provide_input", req["allowed_decisions"])
        self.assertEqual(req["required_inputs"], ["soc_rating_review"])
        calc = self._get(run, case, "stage3/soc_calc")
        self.assertEqual((calc["status"], calc["missing"]), ("ratings_incomplete", ["DR02"]))
        self.assertEqual(calc["rating_provenance"]["DR02"]["meaningfulness"], {"source": "candidate", "review_ref": None})
        ev = self._dr02(run, case)["evidence_ids"][:1]
        good = rec("DR02", "meaningfulness", 4, ev=ev)
        bad = [[], [dict(good, rating=None)], [dict(good, rating=0)], [dict(good, rating=8)], [dict(good, rating=4.0)],
               [dict(good, rating=True)], [dict(good, rationale=" ")], [dict(good, requirement_id="DR99")],
               [dict(good, dimension="joy")], [dict(good, evidence_ids=["E999"])], [good, dict(good, rating=5)],
               [dict(good, note="x")], "DR02=4"]
        for b in bad:
            with self.assertRaises(DecisionError, msg=str(b)):
                decide(run, "provide_input", payload={"soc_rating_review": b})
        self.assertIsNone(self._get(run, case, soc_review.KEY))  # nothing written
        self.assertEqual(open_codes(run), {"SOC_ABSTAIN"})

    def test_partial_review_supplies_only_the_rated_dimension(self):
        case, run = self._abstain_run()
        ev = self._dr02(run, case)["evidence_ids"][:1]
        decide(run, "provide_input", payload={"soc_rating_review": [rec("DR02", "meaningfulness", 4, ev=ev)]},
               rationale="person supplies the abstained dimension")
        run.advance()
        calc = self._get(run, case, "stage3/soc_calc")
        cand = self._dr02(run, case)["ratings"]
        self.assertEqual(calc["ratings"]["DR02"], dict(cand, meaningfulness=4))
        prov = calc["rating_provenance"]["DR02"]
        self.assertEqual(prov["meaningfulness"], {"source": "human_review",
                                                  "review_ref": {"key": soc_review.KEY, "version": 1}})
        self.assertEqual(prov["comprehensibility"]["source"], "candidate")
        self.assertIsNone(self._dr02(run, case)["ratings"]["meaningfulness"])  # agent output untouched
        # the agent's remaining candidate dimensions still need a reviewer decision
        req = run.requests()[0]
        self.assertEqual({(i["code"], i["subject"]) for i in req["issues"]}, {("SOC_CANDIDATE_APPROVAL", "DR02")})
        self.assertIn("still need reviewer approval", req["issues"][0]["message"])
        self.assertTrue(any(e.get("corrected_output_ref") == soc_review.KEY
                            for e in log_events(run, "human_input_recorded")))
        review_until_blocked(run, case)  # accepts the remaining candidates
        self.assertEqual(run.state()["phase"], "G4")
        self.assertTrue(run.ctx.log.verify()[0])

    def test_full_review_replaces_the_candidates(self):
        case, run = self._abstain_run()
        recs = [rec("DR02", d, r) for d, r in zip(DIMS, (5, 3, 2))]
        decide(run, "provide_input", payload={"soc_rating_review": recs})
        st = run.advance()
        self.assertEqual(st["phase"], "G4")  # every SOC issue of DR02 answered by the review itself
        rep = self._get(run, case, "gate/G3/report")
        self.assertIn(("SOC_HUMAN_REVIEWED", "DR02"), {(i["code"], i["subject"]) for i in rep["issues"]})
        calc = self._get(run, case, "stage3/soc_calc")
        self.assertEqual(calc["ratings"]["DR02"], dict(zip(DIMS, (5, 3, 2))))
        self.assertEqual(calc["status"], "ok")

    def test_only_at_g3_and_bound_to_the_soc_version(self):
        case, run = self.mas(SYN[0])
        run.advance()  # stops at G1
        with self.assertRaises(DecisionError):
            decide(run, "provide_input", payload={"soc_rating_review": [rec("DR02", "meaningfulness", 4)]})
        entry = {"soc_ref": {"key": "stage3/soc", "version": 1},
                 "records": [rec("DR02", "meaningfulness", 4)]}
        self.assertEqual(set(soc_review.current_reviews([(1, entry)], {"key": "stage3/soc", "version": 1})),
                         {("DR02", "meaningfulness")})
        self.assertEqual(soc_review.current_reviews([(1, entry)], {"key": "stage3/soc", "version": 2}), {})
        later = {"soc_ref": entry["soc_ref"], "records": [rec("DR02", "meaningfulness", 6)]}
        cur = soc_review.current_reviews([(1, entry), (2, later)], entry["soc_ref"])
        self.assertEqual(cur[("DR02", "meaningfulness")][0]["rating"], 6)  # later review replaces earlier

    def test_real_case_refuses_human_rating_review_without_a_recorded_decision(self):
        # RD-P1-20261109 was approved for synthetic cases; a real case needs a decision ID in the config
        def to_real(f):
            f["run_config.json"].pop("type")
            f["run_config.json"]["authorization"] = {
                "deidentified": True, "research_use_approved": True, "external_ai_processing_approved": True,
                "verified_by": "test fixture", "verified_at": None}
        folder = self.variant(SYN[0], "real_like", to_real)
        records = [rec("DR02", "meaningfulness", 4)]
        dec = {"reviewer_role": "researcher_test", "reviewer_id": "t1", "request_id": "x", "decided_at": "t"}
        case, run = self.mas(folder)
        self.assertEqual(case.case_type, "real")
        with self.assertRaisesRegex(DecisionError, "soc_human_rating_review_decision_id"):
            run._validate_soc_review(records, dec, "G3")
        # with the decision ID set the check passes (the next refusal is a different one: no SOC output yet)
        case2, run2 = self.mas(folder, config={"soc_human_rating_review_decision_id": "RD-TEST"})
        with self.assertRaisesRegex(DecisionError, "no SOC output to review"):
            run2._validate_soc_review(records, dec, "G3")

    def test_abstention_with_numbers_is_untouched_without_a_review(self):
        # the agent abstains although all three numbers are present: with no human review of
        # that DR the status must stay "abstain" (it blocks), exactly as before 0.4.4
        a = {"requirement_id": "DR05", "status": "abstain",
             "ratings": {"comprehensibility": 4, "manageability": 4, "meaningfulness": 4}}
        out, prov = soc_review.overlay([a], {})
        self.assertEqual(out[0]["status"], "abstain")
        self.assertEqual({p["source"] for p in prov["DR05"].values()}, {"candidate"})
        other = {("DR04", "meaningfulness"): (rec("DR04", "meaningfulness", 3), 1)}
        self.assertEqual(soc_review.overlay([a], other)[0][0]["status"], "abstain")  # another DR's review
        own = {("DR05", "meaningfulness"): (rec("DR05", "meaningfulness", 3), 1)}
        self.assertEqual(soc_review.overlay([a], own)[0][0]["status"], "human_reviewed")
