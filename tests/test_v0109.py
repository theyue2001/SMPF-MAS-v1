"""Engine 0.11.0 / handbook v0.10.9-dev (RD-V0109-20261122): regression tests for the researcher instruction of
2026-11-22 (third development test). Formulas and the pinned calculator are untouched.

The 21 required test areas and where they are covered (v0.10.8 tests stay in force):
   1 valid UR counts above 20 ................ test_v0108.TestMoreThan20URs, test_v0108.TestV0108Run (26 URs)
   2 DR counts under the latest policy ....... test_v0108.TestNoDrLimit; TestG2Audit.test_dr_count_policy
   3 evidence completeness / provenance ...... test_v0108.TestEvidenceAudit; TestG2Audit.test_proposal_validation
   4 two-level classification reasoning ...... test_v0108 (UR_CLASSIFICATION_REASON_MISSING)
   5 k = 1-5 ................................. TestCorrections.test_importance_k_checks; test_v0108 importance tests
   6 QFD values 0/1/3/5/7/9 .................. TestCorrections.test_relation_scale_and_new_link; TestG2Audit
   7 null vs zero ............................ TestG2Audit.test_null_is_never_zero; test_v0108 matrix profile
   8 incomplete UR coverage .................. TestG2Audit.test_coverage_and_gap_types
   9 unverified DR assumptions ............... TestG2Audit.test_issue_categories
  10 conflict identification / states ........ TestConflicts
  11 mandatory risk reviews .................. TestMandatoryReviews
  12 simulated SOC accepted in DEVELOPMENT ... TestEvaluationMode.test_simulated_accepted_in_development; TestDevRun
  13 simulated SOC rejected in FORMAL ........ TestEvaluationMode.test_simulated_refused_in_formal (entry + calc)
  14 participant ratings preserved ........... TestParticipantRatings.test_records_kept_as_imported
  15 missing-score handling .................. TestParticipantRatings.test_missing_blocks_never_imputed
  16 SOC weight validation ................... test_v0108 (invalid SOC weights); TestParticipantRatings (aggregation)
  17 exact QFD/SOC calculations .............. TestDevRun.test_correction_revalidation_and_export (verify_calc)
  18 ranking ties and sensitivity ............ TestRobustness; test_v0108 ties
  19 cross-gate dependency invalidation ...... TestDevRun.test_correction_revalidation_and_export
  20 historical approval vs current validity . TestDevRun (four concepts); TestEvaluationMode.test_four_concepts
  21 Excel / PDF consistency ................. TestDevRun.test_correction_revalidation_and_export (export check)
"""
import json
import unittest
from pathlib import Path

from smpf_mas import (calc, conflicts, evaluation_mode as em, g2_audit, issue_registry, mandatory_review,
                      participant_ratings as pr, post_run_correction as prc, revalidation, robustness, scoring,
                      simulate_soc, soc_review)
from smpf_mas.agents.backends import ClaudeCodeTaskBackend
from smpf_mas.reviewer import review_until_blocked
from smpf_mas.util import read_json
from smpf_mas.workflow import DecisionError, validate_config

from tests.helpers import SYN, SYN_CONFIG, TmpCase, test_decision
from tests.test_v0108 import answer

V8 = "v0.10.8"


class FakeView:
    """Minimal read-only view (get / get_entry / latest_version) over {key: [payload v1, v2, ...]}."""

    def __init__(self, data=None, run_dir=None):
        self.data = {k: (v if isinstance(v, list) and k.startswith(("human/G3/participant", "approved/")) else [v])
                     for k, v in (data or {}).items()}
        self.run_dir = run_dir

    def latest_version(self, key):
        return len(self.data.get(key, [])) or None

    def get_entry(self, key, version=None):
        vs = self.data.get(key) or []
        if not vs:
            return None
        version = version or len(vs)
        return {"payload": vs[version - 1], "version": version, "created_at": f"t{version}"}

    def get(self, key, version=None):
        e = self.get_entry(key, version)
        return e["payload"] if e else None


# ----------------------------------------------------------------- 12, 13, 20: evaluation mode
class TestEvaluationMode(unittest.TestCase):
    def test_resolution_and_config(self):
        self.assertEqual(em.resolve({}, sandbox=True)["mode"], em.DEVELOPMENT)
        self.assertEqual(em.resolve({"evaluation_mode": "DEVELOPMENT"})["mode"], em.DEVELOPMENT)
        self.assertEqual(em.resolve({"formal_evaluation": True})["mode"], em.FORMAL)
        legacy = em.resolve({})
        self.assertEqual((legacy["mode"], legacy["declared"]), (em.FORMAL, False))
        # a sandbox stays DEVELOPMENT even when its parent declared FORMAL
        self.assertEqual(em.resolve({"evaluation_mode": "FORMAL", "formal_evaluation": True}, sandbox=True)["mode"],
                         em.DEVELOPMENT)
        base = dict(read_json(SYN_CONFIG), config_id="T")
        self.assertEqual(validate_config(dict(base, evaluation_mode="DEVELOPMENT"))["evaluation_mode"], "DEVELOPMENT")
        with self.assertRaises(ValueError):
            validate_config(dict(base, evaluation_mode="DEVELOPMENT", formal_evaluation=True))
        with self.assertRaises(ValueError):
            validate_config(dict(base, evaluation_mode="FORMAL"))  # FORMAL needs the RD-OD21 formal config
        with self.assertRaises(ValueError):
            validate_config(dict(base, evaluation_mode="PILOT"))
        self.assertTrue(em.participant_ratings_required({"evaluation_mode": "FORMAL", "formal_evaluation": True}))
        self.assertFalse(em.participant_ratings_required({"formal_evaluation": True}))  # not declared at creation
        self.assertFalse(em.participant_ratings_required({"evaluation_mode": "DEVELOPMENT"}))

    def _env(self):
        return {"assessments": [{"requirement_id": "DR01", "ratings": {"comprehensibility": 5, "manageability": None,
                                                                         "meaningfulness": 4}, "status": "needs_review"}]}

    def test_simulated_accepted_in_development(self):
        rec = [{"requirement_id": "DR01", "dimension": "manageability", "rating": 3, "basis": "simulated",
                "rationale": "SIMULATED test", "evidence_ids": []}]
        out = soc_review.validate(rec, self._env(), ["DR01"], lambda e: (True, ""), strict=True, sandbox=True)
        self.assertEqual(out[0]["basis"], "simulated")
        res = calc.compute_soc(self._env()["assessments"], ["DR01"], {"comprehensibility": 1 / 3, "manageability": 1 / 3,
                                                                      "meaningfulness": 1 / 3},
                               reviews={("DR01", "manageability"): (out[0], 1)}, refuse_simulated=False)
        self.assertEqual(res["status"], "ok")

    def test_simulated_refused_in_formal(self):
        rec = [{"requirement_id": "DR01", "dimension": "manageability", "rating": 3, "basis": "simulated",
                "rationale": "SIMULATED test", "evidence_ids": []}]
        with self.assertRaises(soc_review.SOCReviewError):  # entry
            soc_review.validate(rec, self._env(), ["DR01"], lambda e: (True, ""), strict=True, sandbox=False)
        w = {"comprehensibility": 1 / 3, "manageability": 1 / 3, "meaningfulness": 1 / 3}
        res = calc.compute_soc(self._env()["assessments"], ["DR01"], w,
                               reviews={("DR01", "manageability"): (dict(rec[0]), 1)}, refuse_simulated=True)
        self.assertEqual(res["status"], "simulated_refused")  # calculation level, not only the gate
        self.assertIsNone(res["s"])

    def test_simulated_decision_detection(self):
        self.assertTrue(em.is_simulated_decision({"reviewer_role": "simulated_development_reviewer"}))
        self.assertTrue(em.is_simulated_decision({"provenance": {"simulated_decision": True}}))
        self.assertFalse(em.is_simulated_decision({"reviewer_role": "researcher"}))

    def test_label_cannot_make_formal(self):
        # the label follows the resolved mode and the data; nothing in an output label feeds back into the mode
        m = em.resolve({"evaluation_mode": "DEVELOPMENT"})
        self.assertEqual(em.label(m, 3, 0), "DEVELOPMENT / SIMULATED")
        self.assertEqual(em.label(m, 0, 0), "DEVELOPMENT")
        self.assertEqual(em.label(em.resolve({}), 0, 0), "UNDECLARED (legacy)")


# ----------------------------------------------------------------- 14, 15, 16: participant ratings (FORMAL)
class TestParticipantRatings(unittest.TestCase):
    def doc(self, recs):
        return {"import_id": "IMP-1", "instrument_version": "SOC-Q v1", "collected_at": "2026-12-01",
                "source_ref": "file sha256 abc", "records": recs}

    def test_records_kept_as_imported(self):
        recs = [{"participant_id": "P01", "requirement_id": "DR01", "dimension": "comprehensibility", "rating": 6},
                {"participant_id": "P02", "requirement_id": "DR01", "dimension": "comprehensibility", "rating": 3}]
        d = pr.validate_import(self.doc(recs), ["DR01"])
        self.assertEqual(d["records"], recs)  # nothing rewritten
        with self.assertRaises(pr.ParticipantRatingError):
            pr.validate_import(self.doc([dict(recs[0], participant_id="Wang Xiaoming")]), ["DR01"])
        with self.assertRaises(pr.ParticipantRatingError):
            pr.validate_import(self.doc([dict(recs[0], rating=8)]), ["DR01"])
        with self.assertRaises(pr.ParticipantRatingError):
            pr.validate_import(self.doc([dict(recs[0], note="SIMULATED")]), ["DR01"])

    def test_missing_blocks_never_imputed(self):
        recs = [{"participant_id": "P01", "requirement_id": "DR01", "dimension": "comprehensibility", "rating": None,
                 "missing_reason": "skipped"},
                {"participant_id": "P02", "requirement_id": "DR01", "dimension": "comprehensibility", "rating": 5}]
        with self.assertRaises(pr.ParticipantRatingError):  # a missing rating needs its reason
            pr.validate_import(self.doc([dict(recs[0], missing_reason=None)]), ["DR01"])
        cells = pr.aggregate_cells(recs, None, ["DR01"])
        self.assertEqual(cells[("DR01", "comprehensibility")]["state"], "incomplete")
        self.assertIsNone(cells[("DR01", "comprehensibility")]["value"])
        self.assertEqual(cells[("DR01", "manageability")]["state"], "missing")
        # the calculation leaves a missing cell missing; the AI candidate is NOT used in its place
        ass = [{"requirement_id": "DR01", "ratings": {"comprehensibility": 7, "manageability": 7, "meaningfulness": 7},
                "status": "proposed"}]
        res = calc.compute_soc(ass, ["DR01"], {"comprehensibility": 1 / 3, "manageability": 1 / 3, "meaningfulness": 1 / 3},
                               participant_cells=cells)
        self.assertEqual(res["status"], "ratings_incomplete")
        self.assertEqual(res["missing"], ["DR01"])

    def test_aggregation_is_arithmetic_mean_by_rule(self):
        # R14 (RD-V01010-20261122): valid ratings are aggregated by the arithmetic mean; the earlier "approved
        # procedure needed" step no longer exists, and median is no longer an accepted procedure
        recs = [{"participant_id": f"P0{i}", "requirement_id": "DR01", "dimension": d, "rating": v}
                for i, v in ((1, 2), (2, 5), (3, 6)) for d in scoring.SOC_DIMS]
        cells = pr.aggregate_cells(recs, None, ["DR01"])
        c = cells[("DR01", "comprehensibility")]
        self.assertEqual(c["state"], "aggregated")
        self.assertAlmostEqual(c["value"], 13 / 3)
        self.assertEqual((c["n"], c["range"]), (3, 4))  # sample count and dispersion preserved
        self.assertAlmostEqual(c["sd"], 2.081666, places=5)
        with self.assertRaises(pr.ParticipantRatingError):
            pr.validate_aggregation({"decision_id": "D", "procedure": "median", "missing_rule": "block",
                                     "approved_by": "x", "approved_by_role": "researcher", "approved_at": "t"})
        with self.assertRaises(pr.ParticipantRatingError):
            pr.validate_aggregation({"decision_id": "D", "procedure": "arithmetic_mean", "missing_rule": "block",
                                     "approved_by": "x", "approved_by_role": "simulated_development_reviewer",
                                     "approved_at": "t"})
        res = calc.compute_soc([], ["DR01"], {"comprehensibility": 1 / 3, "manageability": 1 / 3, "meaningfulness": 1 / 3},
                               participant_cells=cells)
        self.assertEqual(res["status"], "ok")
        self.assertAlmostEqual(res["s"]["DR01"], (13 / 3 - 1) / 6)  # (x-1)/6 on the mean, formula unchanged

    def test_disagreement_needs_calibrated_criteria(self):
        recs = [{"participant_id": f"P0{i}", "requirement_id": "DR01", "dimension": "comprehensibility", "rating": v}
                for i, v in ((1, 1), (2, 7))]
        c = pr.aggregate_cells(recs, None, ["DR01"])[("DR01", "comprehensibility")]
        self.assertEqual(c["disagreement"], {"state": "criteria_not_calibrated", "flag": None})  # no invented threshold
        c2 = pr.aggregate_cells(recs, None, ["DR01"], {"decision_id": "PILOT-CAL-1", "max_range": 3})[
            ("DR01", "comprehensibility")]
        self.assertTrue(c2["disagreement"]["flag"])

    def test_partial_sample_is_blocked_not_imputed(self):
        recs = [{"participant_id": "P01", "requirement_id": "DR01", "dimension": "comprehensibility", "rating": 4},
                {"participant_id": "P02", "requirement_id": "DR01", "dimension": "comprehensibility", "rating": None,
                 "missing_reason": "left blank"}]
        c = pr.aggregate_cells(recs, None, ["DR01"])[("DR01", "comprehensibility")]
        self.assertEqual((c["state"], c["value"], c["missing"]), ("incomplete", None, ["P02"]))

    def test_findings_never_waivable(self):
        v = FakeView({pr.RATINGS_KEY: [self.doc([{"participant_id": "P01", "requirement_id": "DR01",
                                                   "dimension": "comprehensibility", "rating": 4}])]})
        f = pr.g3_findings(v, ["DR01"])
        self.assertEqual({x[0] for x in f}, {"SOC_PARTICIPANT_RATING_MISSING"})
        self.assertTrue(all(x[4] is False for x in f))


# ----------------------------------------------------------------- 10: conflicts
def roof_env():
    reqs = [{"requirement_id": r, "relations": [{"need_id": "UR01", "strength": 9 if r == "DR01" else 0},
                                                {"need_id": "UR02", "strength": 9 if r == "DR02" else 0}]}
            for r in ("DR01", "DR02", "DR03")]
    return {"requirements": reqs, "roof": [
        {"requirement_a": "DR01", "requirement_b": "DR02", "correlation": "strong_negative", "status": "needs_review",
         "evidence_ids": ["E1"], "rationale": "trade-off"},
        {"requirement_a": "DR02", "requirement_b": "DR03", "correlation": "weak_negative", "status": "needs_review",
         "evidence_ids": ["E2"], "rationale": "minor"},
        {"requirement_a": "DR01", "requirement_b": "DR03", "correlation": "weak_positive", "status": "ok",
         "evidence_ids": [], "rationale": "x"}],
        "negative_impacts": [{"requirement_id": "DR01", "affected": "UR02", "risk": "dries", "evidence_ids": ["E3"]}],
        "conflicts": [], "mandatory_review_tags": [{"requirement_id": "DR02", "category": "privacy", "note": "mic"}]}


class TestConflicts(unittest.TestCase):
    def test_identification(self):
        found = conflicts.identified(roof_env())
        self.assertEqual(sorted(found), ["DR01~DR02", "DR02~DR03"])  # positive roof pairs are not conflicts
        kinds = [s["kind"] for s in found["DR01~DR02"]["sources"]]
        self.assertIn("negative_impact", kinds)  # recorded separately from the positive matrix

    def test_confirmed_is_not_resolved(self):
        env = roof_env()
        v = FakeView({"stage2/requirements": env,
                      "workflow/waivers": {"x": {"code": "ROOF_NEEDS_REVIEW", "subject": "roof:DR01~DR02",
                                                 "reviewer_role": "researcher", "decided_at": "t"}}})
        st = {c["pair"]: c for c in conflicts.states(v)}
        self.assertEqual(st["DR01~DR02"]["state"], "confirmed")
        self.assertFalse(st["DR01~DR02"]["resolved"])
        self.assertTrue(st["DR01~DR02"]["escalate_to_human"])  # strong negative = high impact
        self.assertEqual(st["DR02~DR03"]["state"], "identified")

    def test_resolution_needs_rule(self):
        op = {"op_id": "A1", "type": "conflict_state", "pair": "DR01~DR02", "set": {"state": "resolved"}}
        self.assertTrue(any("priority_rule" in e for e in prc._check_conflict_state(roof_env(), op)))
        op["set"].update(resolution="mode switch", priority_rule="manual overrides automatic")
        self.assertTrue(any("trigger_conditions" in e for e in prc._check_conflict_state(roof_env(), op)))  # R08
        op["set"].update(trigger_conditions=["user selects simple mode"], acceptance_criteria=["automatic features stay off"])
        self.assertEqual(prc._check_conflict_state(roof_env(), op), [])
        op["pair"] = "DR01~DR03"  # a positive pair is not a conflict
        self.assertTrue(prc._check_conflict_state(roof_env(), op))


# ----------------------------------------------------------------- 11: mandatory reviews
class TestMandatoryReviews(unittest.TestCase):
    def test_states(self):
        v = FakeView({"stage2/requirements": roof_env()})
        self.assertEqual([r["state"] for r in mandatory_review.states(v)], ["pending"])
        v = FakeView({"stage2/requirements": roof_env(),
                      "workflow/waivers": {"x": {"code": "MANDATORY_REVIEW_ACK", "subject": "mandatory"}}})
        r = mandatory_review.states(v)[0]
        self.assertEqual(r["state"], "acknowledged_only")  # acknowledging is not reviewing
        self.assertFalse(r["settled"])
        self.assertTrue(r["never_excluded_for_rank"])
        v.data["audit/g2/proposals"] = [{"mandatory_reviews": [{"requirement_id": "DR02", "risk": "voice data",
                                                                "risk_status": "hypothetical"}]}]
        self.assertEqual(mandatory_review.states(v)[0]["state"], "analysis_proposed")


# ----------------------------------------------------------------- 18: robustness additions
class TestRobustness(unittest.TestCase):
    def test_anchor_removal_and_relative_zero(self):
        h = {"DR01": 10, "DR02": 6, "DR03": 4, "DR04": 2, "DR05": 2}
        q = scoring.minmax_qfd(h)
        s = {k: 0.5 for k in h}
        w = {"alpha": 0.5, "beta": 0.5}
        base = {r["requirement_id"]: r["multiplicative_rank"] for r in scoring.integrate(q, s, w)}
        ar = robustness.anchor_removal(h, s, w, base, [3])
        self.assertEqual(ar["anchors"]["min_drs"], ["DR04", "DR05"])
        names = [x["scenario"] for x in ar["scenarios"]]
        self.assertEqual(names, ["drop_min_anchor", "drop_max_anchor", "drop_both_anchors"])
        self.assertEqual(ar["scenarios"][0]["remaining"], 3)
        z = robustness.zero_q_notes(h, q, s)
        self.assertEqual([x["requirement_id"] for x in z], ["DR04", "DR05"])
        self.assertIn("不代表此 DR 沒有設計價值", z[0]["note_zh"])


# ----------------------------------------------------------------- 5, 6: corrections
def g2_env():
    reqs = [{"requirement_id": "DR01", "requirement_text": "t1", "status": "proposed", "evidence_ids": ["E1"],
             "linked_need_ids": ["UR01"],
             "relations": [{"need_id": "UR01", "strength": 9, "direction": "positive"},
                           {"need_id": "UR02", "strength": 0, "direction": "none"}]}]
    return {"requirements": reqs, "relation_notes": [{"requirement_id": "DR01", "need_id": "UR01", "reason": "core",
                                                      "ur_objective": "o", "dr_mechanism": "m", "strength_rationale": "9"}],
            "dr_details": [{"requirement_id": "DR01", "functional_objective": "fo", "verification_criteria": ["c"],
                            "design_assumptions": []}], "roof": [], "coverage": [], "uncertainties": []}


class TestCorrections(unittest.TestCase):
    def test_importance_k_checks(self):
        env = dict(g2_env(), _k_now={"UR01": 1})
        ok = {"op_id": "A1", "type": "importance_k", "decision_id": "D", "need_id": "UR01", "expect": {"score": 1},
              "set": {"score": 3}, "evidence_ids": ["E1"], "consequences": {"functional": "task stalls"}}
        self.assertEqual(prc.check_ops(env, [ok], {"E1"}), [])
        self.assertTrue(prc.check_ops(env, [dict(ok, set={"score": 0})], {"E1"}))   # never 0
        self.assertTrue(prc.check_ops(env, [dict(ok, set={"score": 6})], {"E1"}))
        self.assertTrue(prc.check_ops(env, [dict(ok, consequences={})], {"E1"}))   # argued from consequences
        self.assertTrue(prc.check_ops(env, [dict(ok, expect={"score": 2})], {"E1"}))  # stale expectation

    def test_relation_scale_and_new_link(self):
        env = g2_env()
        base = {"op_id": "R1", "type": "relation_strength", "decision_id": "D", "requirement_id": "DR01",
                "need_id": "UR02", "expect": {"strength": 0}, "rationale": "x"}
        self.assertTrue(prc.check_ops(env, [dict(base, set={"strength": 4})], {"E1"}))  # 2/4/6/8 never allowed
        errs = prc.check_ops(env, [dict(base, set={"strength": 3, "reason": "indirect"})], {"E1"})
        self.assertTrue(any("note_if_new" in e for e in errs))  # a new link carries its full note
        note = {"ur_objective": "o2", "dr_mechanism": "m2", "strength_rationale": "3: indirect", "evidence_ids": ["E1"]}
        op = dict(base, set={"strength": 3, "reason": "indirect", "note": note})
        self.assertEqual(prc.check_ops(env, [op], {"E1"}), [])
        new, _ = prc.apply_ops(env, [op], "ref", "C1")
        self.assertEqual(prc._strength(new, "DR01", "UR02"), 3)
        self.assertEqual(prc.fidelity(env, new, [op]), [])
        down = dict(base, need_id="UR01", expect={"strength": 9}, set={"strength": 0})
        self.assertTrue(prc.check_ops(env, [down], {"E1"}))  # removing a link needs its reason
        self.assertEqual(prc.check_ops(env, [dict(down, set={"strength": 0, "reason": "no mechanism"})], {"E1"}), [])

    def test_dr_detail_only_translation_fields(self):
        env = g2_env()
        op = {"op_id": "D1", "type": "dr_detail", "decision_id": "D", "requirement_id": "DR01",
              "expect": {"verification_criteria": ["c"]}, "set": {"verification_criteria": ["c", "observable d"]}}
        self.assertEqual(prc.check_ops(env, [op], set()), [])
        self.assertTrue(prc.check_ops(env, [dict(op, set={"relations": []}, expect={})], set()))
        new, _ = prc.apply_ops(env, [op], "ref", "C1")
        self.assertEqual(prc.fidelity(env, new, [op]), [])


# ----------------------------------------------------------------- 2, 3, 7, 8, 9: G2 audit
class TestG2Audit(unittest.TestCase):
    def test_proposal_validation(self):
        ev = {"E1": {"evidence_id": "E1", "text": "冷氣太吵睡不著"}}
        out = {"issues": [{"issue_id": "I1", "category": "unverified_design_assumption", "handling": "human_review",
                           "evidence_ids": ["E1"]}],
               "coverage": [{"need_id": "UR01", "gap_type": "new_dr", "evidence_ids": ["E1"]}],
               "relation_rechecks": [{"requirement_id": "DR01", "need_id": "UR01", "proposed_strength": 5,
                                      "basis": "direct_user_need", "evidence_ids": ["E1"]}],
               "conflicts": [{"pair": "DR01~DR02"}],
               "mandatory_reviews": [{"requirement_id": "DR01", "risk_status": "hypothetical"}]}
        ok = g2_audit.validate_output("qfd_translator", out, ev, {"UR01"}, {"DR01", "DR02"}, {})
        self.assertEqual(ok, [])
        bad = json.loads(json.dumps(out))
        bad["relation_rechecks"][0]["proposed_strength"] = None  # null is "not evaluated", never a proposal value
        bad["issues"][0]["evidence_ids"] = ["E9"]
        bad["coverage"][0]["gap_type"] = "merge_everything"
        bad["mandatory_reviews"][0]["risk_status"] = "likely"
        bad["issues"][0]["proposal"] = "受訪者說「冷氣很安靜」"  # a quotation not in the evidence
        errs = g2_audit.validate_output("qfd_translator", bad, ev, {"UR01"}, {"DR01", "DR02"}, {})
        joined = " ".join(errs)
        for want in ("proposed_strength", "unknown evidence", "gap_type", "risk_status", "QUOTE"):
            self.assertIn(want, joined)

    def test_importance_proposals(self):
        ev = {"E1": {"evidence_id": "E1", "text": "x"}}
        good = {"importance": [{"need_id": "UR01", "proposed_k": 3, "evidence_ids": ["E1"],
                                "consequences": {"functional": "a", "operational": None, "psychological_support": None}}]}
        self.assertEqual(g2_audit.validate_output("need_structurer", good, ev, {"UR01"}, set(), {"UR01": {"E1"}}), [])
        bad = {"importance": [{"need_id": "UR01", "proposed_k": 0, "evidence_ids": ["E2"], "consequences": {}}]}
        errs = " ".join(g2_audit.validate_output("need_structurer", bad, {**ev, "E2": {"text": "y"}}, {"UR01", "UR02"},
                                                 set(), {"UR01": {"E1"}}))
        for want in ("proposed_k", "consequences", "not this UR's evidence", "missing ['UR02']"):
            self.assertIn(want, errs)

    def test_null_is_never_zero(self):
        from smpf_mas import rules_v0108
        env = {"requirements": [{"requirement_id": "DR01", "relations": [{"need_id": "UR01", "strength": None},
                                                                         {"need_id": "UR02", "strength": 0}]}]}
        prof = rules_v0108.matrix_profile(env, {"UR01": {}, "UR02": {}}, {"DR01"})
        self.assertEqual((prof["zero"], prof["not_assessed_null"]), (1, 1))

    def test_issue_categories_and_coverage_gap_types(self):
        self.assertEqual(g2_audit.CODE_CATEGORY["IC_DESIGN_ASSUMPTION_UNCONFIRMED"], "unverified_design_assumption")
        self.assertEqual(g2_audit.CODE_CATEGORY["IC_UR_PARTIAL"], "incomplete_ur_coverage")
        self.assertEqual(set(g2_audit.GAP_TYPES), {"new_dr", "revise_dr", "additional_verification_criteria",
                                                   "additional_evidence", "design_scope_exception", "no_gap"})
        self.assertFalse(hasattr(g2_audit, "SPECIAL_CELLS"))  # Round 7: special-review cells are derived from the active case (tests/test_round7.py)

    def test_issue_governance_classes(self):
        it = {"status": "approved_exception", "waiver": {"decided_at": "2026-11-21T13:00", "reviewer_role": "researcher"},
              "human_decisions": []}
        self.assertEqual(issue_registry._governance_class(it, None), "accepted_limitation")
        self.assertEqual(issue_registry._governance_class(it, "2026-11-21T12:00"), "simulated_development_decision")
        it2 = dict(it, waiver={"reviewer_role": "simulated_development_reviewer", "decided_at": "x"})
        self.assertEqual(issue_registry._governance_class(it2, None), "simulated_development_decision")
        self.assertEqual(issue_registry._governance_class({"status": "closure_unverified"}, None),
                         "unverified_disappearance")  # never counted as resolved
        self.assertEqual(issue_registry._governance_class({"status": "unresolved"}, None), "pending_decision")


# ----------------------------------------------------------------- end to end in DEVELOPMENT mode
class TestDevRun(TmpCase):
    def _case(self):
        def unrated(files):
            for n in files["structured_needs.json"]:
                n["importance"] = None
        return self.variant(SYN[0], "syn_v0109", unrated)

    def _run(self, mode="DEVELOPMENT"):
        folder = self._case()
        cfg = dict(read_json(SYN_CONFIG), handbook_rules=V8, config_id="TEST-V0109")
        if mode:
            cfg["evaluation_mode"] = mode
        case, run = self.mas(folder, config=cfg, backend=ClaudeCodeTaskBackend())

        def pump():
            for _ in range(30):
                st = run.advance()
                if st["status"] != "awaiting_agent":
                    return st
                for t in st["pending_tasks"]:
                    pk = read_json(t["packet_path"])
                    Path(pk["output_path"]).write_text(json.dumps(answer(folder, pk), ensure_ascii=False), encoding="utf-8")
            return run.state()
        pump()
        req = run.requests()[0]
        urs = [n["need_id"] for n in run.ctx.memory.get("human", case.case_id, "stage1/needs")["needs"]]
        run.submit_decision({"request_id": req["request_id"], "decision": "provide_input", "reviewer_id": "t1",
                             "reviewer_role": "synthetic_test_reviewer", "rationale": "test", "channel": "test",
                             "payload": {"importance_review": [{"need_id": u, "action": "accept"} for u in urs]}})
        for _ in range(4):
            pump()
            review_until_blocked(run, case, max_rounds=5)
            reqs = run.requests()
            if reqs and reqs[0]["gate_id"] == "G4" and any(i["code"] == "METHOD_SELECTION_REQUIRED" for i in reqs[0]["issues"]):
                break
        req = run.requests()[0]
        run.submit_decision({"request_id": req["request_id"], "decision": "provide_input", "reviewer_id": "t1",
                             "reviewer_role": "synthetic_test_reviewer", "rationale": "test", "channel": "test",
                             "payload": {"method_decision": test_decision(case, "multiplicative_step12")}})
        review_until_blocked(run, case, max_rounds=5)
        return case, run

    def test_simulated_decision_refused_outside_development(self):
        case, run = self._run(mode=None)  # legacy undeclared -> FORMAL rules
        self.assertEqual(run.state()["status"], "completed")
        info = read_json(run.run_dir / "run.json")
        from smpf_mas import integrity as integ
        v = integ.ReadOnlyView(run.run_dir)
        try:
            el = em.eligibility(v, dict(info, _run_dir=str(run.run_dir)), integ.current_integrity(v, info))
        finally:
            v.close()
        self.assertFalse(el["formal_eligibility"]["eligible"])
        self.assertFalse(el["development_completion"]["applicable"])
        run.close()
        doc = {"schema": prc.SCHEMA, "correction_id": "C-T", "prepared_by": "test", "base": {"run_id": info["run_id"]},
               "operations": [{"op_id": "D1", "type": "decision_record", "decision_id": "PRR-D01", "option": "A",
                               "statement": "s", "rationale": "r"}], "relation_candidates": []}
        p = self.tmp / "p.json"
        p.write_text(json.dumps(doc), encoding="utf-8")
        with self.assertRaises(prc.CorrectionError) as cm:
            prc.submit(run.run_dir, p, ["D1"], [], "SIM-1", "simulated_development_reviewer", "PRC-20261122-01")
        self.assertIn("DEVELOPMENT", str(cm.exception))

    def test_correction_revalidation_and_export(self):
        case, run = self._run()
        self.assertEqual(run.state()["status"], "completed")
        run_dir = run.run_dir
        run.close()
        from smpf_mas import dependency, integrity as integ
        v = integ.ReadOnlyView(run_dir)
        try:
            ap2 = v.get("approved/G2")
            c2 = v.get(ap2["calc_ref"]["key"], ap2["calc_ref"]["version"])
            env2 = v.get(ap2["requirements_ref"]["key"], ap2["requirements_ref"]["version"])
        finally:
            v.close()
        nid = c2["importance_used"][0]["need_id"]
        k0 = c2["importance_used"][0]["score"]
        ev = (next(n for n in read_json(SYN[0] / "structured_needs.json") if n["need_id"] == nid) or {})["evidence_ids"][:1]
        doc = {"schema": prc.SCHEMA, "correction_id": "C-T", "prepared_by": "test",
               "base": {"run_id": read_json(run_dir / "run.json")["run_id"]}, "relation_candidates": [],
               "operations": [{"op_id": "K1", "type": "importance_k", "decision_id": "D", "need_id": nid,
                               "expect": {"score": k0}, "set": {"score": 5 if k0 != 5 else 4}, "rationale": "test",
                               "evidence_ids": ev, "consequences": {"functional": "the task stalls"}}]}
        p = self.tmp / "p.json"
        p.write_text(json.dumps(doc), encoding="utf-8")
        out = prc.submit(run_dir, p, ["K1"], [], "SIM-1", "simulated_development_reviewer", "PRC-20261122-01")
        dest = Path(out["corrected_run_dir"])
        self.assertTrue(out["qfd_changed"])
        v = integ.ReadOnlyView(dest)
        try:
            rows = {r["gate"]: r for r in dependency.gate_validity(v)}
            self.assertEqual(rows["G2"]["state"], "current")      # re-approved on the corrected content
            self.assertEqual(rows["G3"]["state"], "stale")        # Q changed under the S approval
            self.assertNotEqual(rows["G4"]["state"], "current")   # a historical approval never covers it
            self.assertTrue(rows["G3"]["historical_passed"])      # history stays readable
            with self.assertRaises(revalidation.RevalidationError):
                revalidation.plan(v, dict(read_json(dest / "run.json"), _run_dir=str(dest)), "G4")  # order
        finally:
            v.close()
        with self.assertRaises(revalidation.RevalidationError):  # the assistant never approves a gate
            revalidation.submit(dest, "G3", reviewer_id="x", reviewer_role="claude_code", rationale="r")
        r3 = revalidation.submit(dest, "G3", reviewer_id="SIM-1", reviewer_role="simulated_development_reviewer",
                                 rationale="test")
        self.assertTrue(r3["simulated_decision"])
        r4 = revalidation.submit(dest, "G4", reviewer_id="SIM-1", reviewer_role="simulated_development_reviewer",
                                 rationale="test")
        self.assertEqual(r4["gate"], "G4")
        info = dict(read_json(dest / "run.json"), _run_dir=str(dest))
        v = integ.ReadOnlyView(dest)
        try:
            self.assertEqual([r["state"] for r in dependency.gate_validity(v)], ["current"] * 4)
            ver = v.get("stage4/calc_verification")
            self.assertEqual(ver["status"], "verified")  # exact independent recomputation
            el = em.eligibility(v, info, integ.current_integrity(v, info))
            self.assertEqual(el["mode"]["mode"], "DEVELOPMENT")
            self.assertFalse(el["formal_eligibility"]["eligible"])
            self.assertTrue(any("模擬" in x for x in el["formal_eligibility"]["reasons"]))
            imp = v.get("human/importance")
            self.assertIn("SIMULATED", imp[-1]["review_note"])
        finally:
            v.close()
        from smpf_mas.exports.runner import export_run
        res = export_run(dest, draft=True)
        self.assertEqual(res["export_check"]["status"], "pass", res["export_check"])
        chk = {c["id"]: c["result"] for c in read_json(res["export_check"]["path"])["checks"]}
        for k in ("XLSX_V0109_SHEETS", "XLSX_MODE_LABEL", "XLSX_SOC_SOURCE_COUNTS", "PDF_MODE_PAGE",
                  "PDF_DEVELOPMENT_EVERY_PAGE", "PDF_MATRIX_CONTINUATION", "MATRIX_VALUES_PRESERVED"):
            self.assertEqual(chk.get(k), "pass", k)

    def test_participant_input_refused_in_development_and_simulation_generator(self):
        case, run = self._run()
        run_dir = run.run_dir
        run.close()
        from smpf_mas import integrity as integ
        info = dict(read_json(run_dir / "run.json"), _run_dir=str(run_dir))
        v = integ.ReadOnlyView(run_dir)
        try:
            with self.assertRaises(simulate_soc.SimulationError):  # nothing abstained in the synthetic run
                simulate_soc.generate(v, info, 1)
        finally:
            v.close()
        v = integ.ReadOnlyView(run_dir)
        try:
            with self.assertRaises(simulate_soc.SimulationError):  # FORMAL refuses simulation
                simulate_soc.generate(v, dict(info, config={"formal_evaluation": True}, _run_dir=None), 1)
        finally:
            v.close()


if __name__ == "__main__":
    unittest.main()
