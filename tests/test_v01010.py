"""Engine 0.12.0 / handbook v0.10.10-dev (RD-V01010-20261122): regression tests for rules R01-R14 (researcher instruction
of 2026-11-22, fifth development test). Formulas and the pinned calculator are untouched (test_scoring pins the SHA).

Where each rule is covered (the v0.10.7 / v0.10.8 / v0.10.9-dev tests stay in force):
  R01 UR split / merge ........ TestRules.test_split_candidate_rules (independent objectives, evidence, classification,
                                fresh k, duplicate check); TestDevRun.test_records_change_nothing
  R02 UR -> DR translation .... TestRules.test_dr_fields_and_vague_dr; test_coverage_tracks_are_separate
  R03 r anchors ............... test_v0108 relation tests; TestRules.test_stage_a_b_null_is_not_zero
  R04 two-stage matrix ........ TestRules.test_stage_a_b_null_is_not_zero
  R05 k ....................... TestRules.test_split_candidate_rules (no copy / divide / average); test_v0108
  R06 k review ................ TestRules.test_k_review_policy_and_status
  R07 evidence concepts ....... TestRules.test_release_classification (A-D concepts decide blocking)
  R08 DR conflicts ............ test_v0109.TestConflicts.test_resolution_needs_rule (triggers + acceptance criteria)
  R09 issue closure ........... TestRules.test_lifecycle_states
  R10 integrated HoQ, no caps . TestRules.test_no_count_caps_and_one_house; TestDevRun (export check)
  R11 G2 conditional release .. TestRules.test_release_classification
  R12 dynamic risk screen ..... TestRules.test_risk_screen_validation; test_mandatory_reviews_follow_the_screen
  R13 selective recalculation . TestRules.test_invalidation_matrix; TestDevRun.test_selective_invalidation
  R14 SOC aggregation ......... test_v0109.TestParticipantRatings (mean, dispersion, no invented threshold,
                                balanced design); TestRules.test_technical_freeze_is_separate
"""
import json
import unittest
from pathlib import Path

from smpf_mas import (audit_v01010, evaluation_mode as em, limit_policy, mandatory_review, post_run_correction as prc,
                      revalidation, rules_v01010 as r10, scoring)
from smpf_mas.agents.backends import ClaudeCodeTaskBackend
from smpf_mas.reviewer import review_until_blocked
from smpf_mas.util import read_json

from tests.helpers import SYN, SYN_CONFIG, TmpCase, test_decision
from tests.test_v0108 import answer
from tests.test_v0109 import FakeView


class TestRules(unittest.TestCase):
    def test_formulas_untouched(self):
        self.assertEqual(scoring.PINNED_SHA256, "c2edfc6af90820133439669d6fd1cb08bdf124470cf919a78a4a74911a180212")

    # ---------------------------------------------------------- R09
    def test_lifecycle_states(self):
        ctx = {"audit": {"issues": [{"issue_id": "I2", "handling": "human_review", "proposal": "x",
                                      "proposed_change": {"type": "dr_detail"}}],
                         "recheck_verdicts": {}, "verifications": {}}, "ops": [], "gates_current": True}
        base = {"issue_id": "I1", "status": "unresolved", "governance_class": "pending_decision"}
        self.assertEqual(r10.lifecycle(base, ctx)["state"], "OPEN")
        # a proposal is not a fix
        self.assertEqual(r10.lifecycle(dict(base, issue_id="I2"), ctx)["state"], "RESOLUTION_PROPOSED")
        # a warning that stopped appearing is not proof of correction
        self.assertEqual(r10.lifecycle(dict(base, status="closure_unverified"), ctx)["state"], "OPEN")
        # an accepted limitation is not a verified fix; a simulated exception is not a human decision
        self.assertEqual(r10.lifecycle(dict(base, status="approved_exception", governance_class="accepted_limitation"),
                                       ctx)["state"], "ACCEPTED_LIMITATION")
        self.assertEqual(r10.lifecycle(dict(base, status="approved_exception",
                                            governance_class="simulated_development_decision"), ctx)["state"],
                         "SIMULATED_RESOLUTION")
        # resolved but without an affirmative independent verification -> only REVISION_APPLIED
        res = dict(base, status="resolved_verified", human_decisions=[{"decision": "request_revision"}],
                   revalidation={"result": "not_detected"})
        out = r10.lifecycle(res, ctx)
        self.assertEqual(out["state"], "REVISION_APPLIED")
        self.assertFalse(out["verified_conditions"]["independent_qc_verified"])
        ctx2 = dict(ctx, audit={"verifications": {"I1": [{"verdict": "verified"}]}})
        self.assertEqual(r10.lifecycle(res, ctx2)["state"], "VERIFIED_RESOLVED")
        # ... but not while a gate is stale (version consistency)
        self.assertEqual(r10.lifecycle(res, dict(ctx2, gates_current=False))["state"], "REVALIDATION_PENDING")
        # needs evidence / escalated
        ev = {"issue_id": "I3", "status": "unresolved", "governance_class": "pending_decision",
              "assumption_status": "needs_evidence"}
        self.assertEqual(r10.lifecycle(ev, ctx)["state"], "NEEDS_EVIDENCE")
        ctx3 = {"audit": {"issues": [{"issue_id": "I4", "handling": "human_review", "escalate": True}],
                          "recheck_verdicts": {"I4": [{"verdict": "uncertain"}]}}, "ops": [], "gates_current": True}
        self.assertEqual(r10.lifecycle(dict(base, issue_id="I4"), ctx3)["state"], "ESCALATED")
        self.assertEqual(len(r10.LIFECYCLE), 9)

    # ---------------------------------------------------------- R07 / R11
    def test_release_classification(self):
        def it(code, iid, **kw):
            return dict({"issue_id": iid, "gate": "G2", "status": "unresolved", "code": code, "subject": iid}, **kw)
        items = [it("IC_DESIGN_ASSUMPTION_UNCONFIRMED", "A"), it("IC_DESIGN_ASSUMPTION_UNCONFIRMED", "B"),
                 it("IC_DESIGN_ASSUMPTION_UNCONFIRMED", "C"), it("IC_QUOTE_NOT_IN_EVIDENCE", "D"),
                 it("IC_UR_UNADDRESSED", "E"), it("DR_TECHNICAL_ASSUMPTION_UNVERIFIED", "F")]
        ctx = {"concepts": {"A": "feasibility", "B": "effectiveness", "C": "need"},
               "assumption_status": {"C": "needs_evidence"}}
        rel = r10.g2_release(items, [], ctx, development=True)
        types = {r["issue_id"]: r["type"] for r in rel["blocking"] + rel["nonblocking"]}
        self.assertEqual(types["A"], "documented_untested_feasibility")        # C: nonblocking
        self.assertEqual(types["B"], "documented_untested_effectiveness")      # D: nonblocking
        self.assertEqual(types["C"], "unauthorized_assumption")                # A without evidence: blocking
        self.assertEqual(types["D"], "incorrect_evidence")
        self.assertEqual(types["E"], "material_missing_need")
        self.assertEqual(types["F"], "documented_untested_feasibility")
        self.assertEqual(rel["state"], "BLOCKED")
        # DEVELOPMENT still allows diagnostic downstream, but PROVISIONAL; FORMAL does not
        self.assertTrue(rel["diagnostic_downstream_allowed"] and rel["provisional"] and rel["development_only_diagnostic"])
        self.assertIn("PROVISIONAL", rel["downstream_label"])
        formal = r10.g2_release(items, [], ctx, development=False)
        self.assertFalse(formal["diagnostic_downstream_allowed"])
        self.assertTrue(formal["formal_blocked"])
        # unclassified assumptions stay blocking (never released silently); a high-risk conflict blocks
        self.assertEqual(r10.g2_release([it("IC_DESIGN_ASSUMPTION_UNCONFIRMED", "Z")], [], {}, True)["state"], "BLOCKED")
        self.assertEqual(r10.g2_release([], ["DR05~DR17"], {}, True)["state"], "BLOCKED")
        # only nonblocking -> CONDITIONAL; nothing open -> PASS
        self.assertEqual(r10.g2_release([items[0]], [], ctx, True)["state"], "CONDITIONAL")
        self.assertEqual(r10.g2_release([], [], {}, True)["state"], "PASS")

    # ---------------------------------------------------------- R12
    def test_risk_screen_validation(self):
        seed = {"DR10": {"privacy": ["辨識"]}, "DR01": {}}
        ok = [{"requirement_id": "DR10", "categories": ["privacy"], "level": "material", "detail": "d", "risk_status": "hypothetical",
               "mitigations": ["m"], "decision_authority": "reviewer"},
              {"requirement_id": "DR01", "categories": [], "level": "none"}]
        self.assertEqual(r10.risk_validate(ok, {"DR10", "DR01"}, seed), [])
        # every DR is screened; a seed hit screened none needs a reason; a material risk is fully stated
        self.assertTrue(r10.risk_validate(ok[:1], {"DR10", "DR01"}, seed))
        bad = [dict(ok[1], requirement_id="DR10"), ok[1]]
        self.assertTrue(any("seed" in e for e in r10.risk_validate(bad, {"DR10", "DR01"}, seed)))
        self.assertTrue(any("decision_authority" in e or "mitigations" in e for e in r10.risk_validate(
            [dict(ok[0], mitigations=[], decision_authority=None), ok[1]], {"DR10", "DR01"}, seed)))
        env = {"requirements": [{"requirement_id": "DR10", "requirement_text": "依各使用者位置辨識並送風"}],
               "dr_details": [{"requirement_id": "DR10", "system_behavior": "辨識使用者與其位置", "trigger_context": "多人"}]}
        hits = r10.risk_seed(env, ["DR10"])["DR10"]
        self.assertIn("privacy", hits)  # the seed asks an agent to look at DR10's personal / location detection

    def test_mandatory_reviews_follow_the_screen(self):
        env2 = {"mandatory_review_tags": [{"requirement_id": "DR05", "category": "privacy", "note": "n"}]}
        screen = {"risk_screen": [{"requirement_id": "DR10", "level": "serious", "categories": ["privacy"],
                                   "detail": "個人與位置辨識", "risk_status": "hypothetical", "mitigations": ["不辨識個人"],
                                   "decision_authority": "隱私覆核者"},
                                  {"requirement_id": "DR01", "level": "none", "categories": []}],
                  "recheck_verdicts": {"RISK-DR10": [{"verdict": "agree"}]}}
        v = FakeView({"approved/G2": {"requirements_ref": {"key": "stage2/requirements", "version": 1}},
                      "stage2/requirements": env2, "audit/g2/proposals": screen})
        rows = {r["requirement_id"]: r for r in mandatory_review.states(v)}
        self.assertEqual(set(rows), {"DR05", "DR10"})  # not only the historical tag list
        self.assertEqual(rows["DR10"]["source"], "dynamic_risk_screen")
        self.assertTrue(rows["DR10"]["escalated"])     # serious -> a person decides
        self.assertEqual(rows["DR10"]["state"], "analysis_proposed")  # an analysis is not a review
        self.assertNotIn("reviewed_formal", {r["state"] for r in rows.values()})

    # ---------------------------------------------------------- R13
    def test_invalidation_matrix(self):
        k = r10.invalidation(["k"])
        self.assertEqual(k["invalidated_gates"], ["G2", "G4"])  # QFD and G4; SOC is not touched
        self.assertIn("G3", k["preserved_gates"])
        self.assertEqual(r10.invalidation(["r"])["invalidated_gates"], ["G2", "G4"])
        self.assertEqual(r10.invalidation(["dr_mechanism"])["invalidated_gates"], ["G2", "G3", "G4"])
        self.assertEqual(r10.invalidation(["soc_scores"])["invalidated_gates"], ["G3", "G4"])
        self.assertEqual(r10.invalidation(["soc_weights"])["invalidated_gates"], ["G3", "G4"])
        self.assertEqual(r10.invalidation(["ur_or_evidence"])["invalidated_gates"], ["G1", "G2", "G3", "G4"])
        self.assertEqual(r10.invalidation(["risk_record"])["invalidated_gates"], [])
        self.assertEqual(r10.op_change_kinds([{"type": "importance_k"}, {"type": "dr_detail"}, {"type": "risk_record"}]),
                         ["dr_mechanism", "k", "risk_record"])

    # ---------------------------------------------------------- R10
    def test_no_count_caps_and_one_house(self):
        env = {"requirements": [{"requirement_id": f"DR{i:02d}"} for i in range(1, 61)]}
        sc = r10.hoq_scope(env, [f"DR{i:02d}" for i in range(1, 61)], [f"UR{i:02d}" for i in range(1, 51)])
        self.assertEqual((sc["ur_cap"], sc["dr_cap"], sc["replacement_cap"]), (None, None, None))
        self.assertEqual(sc["matrix_cells"], 3000)
        self.assertFalse(sc["independent_thematic_houses"])
        self.assertEqual(sc["normalization_scope"], "all_active_DRs_of_the_case")
        self.assertEqual(limit_policy.tier(limit_policy.NO_LIMIT, 500), "within")  # no UR count limit (v0.10.8+)
        self.assertIsNone(limit_policy.describe(limit_policy.NO_LIMIT, 60)["dr_limit"])

    # ---------------------------------------------------------- R02 / R07
    def test_dr_fields_and_vague_dr(self):
        full = {"design_objective": "o", "trigger_context": "t", "system_behavior": "b", "verification_criteria": ["c"],
                "primary_need_ids": ["UR01"], "evidence_basis": {"user_evidence_ids": ["E1"]}, "design_assumptions": []}
        self.assertEqual(r10.dr_field_gaps(full), [])
        gaps = r10.dr_field_gaps({"design_objective": "o"})
        self.assertTrue({"trigger_context", "system_behavior", "verification_criteria"} <= set(gaps))
        self.assertTrue(r10.vague_dr({"system_behavior": "", "verification_criteria": []}))
        self.assertFalse(r10.vague_dr(full))

    def test_coverage_tracks_are_separate(self):
        dets = {"DR01": {"system_behavior": "b", "verification_criteria": ["c"]}, "DR02": {"system_behavior": ""}}
        t = {"requirement_coverage": "FULL", "technical_feasibility": "untested", "specification_completeness": "partial",
             "product_effectiveness": "not_tested"}
        # FULL does not need proven feasibility or effectiveness
        self.assertEqual(r10.track_problems(t, dets, ["DR01"]), [])
        # a vague DR never makes a UR FULL
        self.assertTrue(r10.track_problems(t, dets, ["DR02"]))
        self.assertTrue(r10.track_problems(dict(t, requirement_coverage="MOSTLY"), dets, ["DR01"]))
        self.assertTrue(r10.track_problems(dict(t, technical_feasibility="proven"), dets, ["DR01"]))
        self.assertEqual(r10.track_problems(dict(t, requirement_coverage="UNCERTAIN"), dets, []), [])

    # ---------------------------------------------------------- R04
    def test_stage_a_b_null_is_not_zero(self):
        env = {"requirements": [{"requirement_id": "DR01", "relations": [{"need_id": "UR01", "strength": 0},
                                                                          {"need_id": "UR02", "strength": None}]},
                                {"requirement_id": "DR02", "relations": [{"need_id": "UR01", "strength": 5}]}]}
        ab = r10.stage_ab(env, ["UR01", "UR02"], ["DR01", "DR02"],
                          [{"requirement_id": "DR01", "need_id": "UR01", "reasons": ["zero_with_shared_evidence"]}],
                          ["DR02|UR01"])
        a = ab["stage_a"]
        self.assertEqual((a["valid_pairs"], a["assessed"], a["zero"], a["positive"], a["not_assessed_null"]), (4, 2, 1, 1, 2))
        self.assertFalse(a["complete"])       # null is not 0: the matrix is not complete
        self.assertTrue(a["no_positive_quota"])
        self.assertEqual(ab["stage_b"]["pairs"]["DR02|UR01"], ["agent_disagreement"])

    # ---------------------------------------------------------- R06
    def test_k_review_policy_and_status(self):
        pol = r10.k_review_policy({"case_role": "pilot"}, development=False)
        self.assertEqual(pol["mode"], "all_k_researcher_review")
        self.assertIsNone(pol["numeric_threshold"])  # no invented threshold
        self.assertEqual(r10.k_review_policy({}, development=True)["mode"], "all_k_simulated_allowed")
        # selective review needs a recorded researcher approval and never applies to a pilot / calibration case
        sel = {"mode": "selective", "decision_id": "D1", "approved_by": "researcher"}
        self.assertEqual(r10.k_review_policy({"case_role": "formal", "k_review_policy": sel}, False)["mode"],
                         "selective_after_calibration")
        self.assertEqual(r10.k_review_policy({"case_role": "pilot", "k_review_policy": sel}, False)["mode"],
                         "all_k_researcher_review")
        self.assertEqual(r10.k_review_policy({"case_role": "formal", "k_review_policy": {"mode": "selective"}}, False)["mode"],
                         "all_k_researcher_review")
        used = [{"need_id": "UR01", "score": 3}, {"need_id": "UR02", "score": 1}, {"need_id": "UR03", "score": 2}]
        hum = [{"need_id": "UR01", "rater_role": "researcher", "rated_at": "2026-01-01"},
               {"need_id": "UR02", "rater_role": "simulated_development_reviewer", "rated_at": "2026-01-01"}]
        st = r10.k_review_status(used, hum, True)
        self.assertEqual((st["researcher_review"], st["simulated_review"], st["no_person_review"]), (1, 1, 1))
        # a record written after a sandbox fork is a simulated review
        st2 = r10.k_review_status(used, hum[:1], True, fork_at="2025-12-31")
        self.assertEqual(st2["simulated_review"], 1)

    # ---------------------------------------------------------- R01 / R05
    def test_split_candidate_rules(self):
        ev = {"E1": {}, "E2": {}}
        good = {"need_id": "UR13", "verdict": "split_recommended", "duplicate_check": {"synonymous_with": []},
                "independent_objectives": [
                    {"objective": "a", "evidence_ids": ["E1"], "classification": {"experience_level": "行為", "design_category": "使用"}},
                    {"objective": "b", "evidence_ids": ["E2"], "classification": {"experience_level": "本能", "design_category": "情感"}}],
                "k_reassessment": [{"objective": "a", "proposed_k": 3, "rationale": "r", "method": "fresh_assessment"},
                                   {"objective": "b", "proposed_k": None}]}
        self.assertEqual(r10.split_problems(good, {"UR13"}, ev), [])
        # k is never copied / divided / averaged / summed from the parent
        bad = json.loads(json.dumps(good))
        bad["k_reassessment"][0]["method"] = "divided"
        self.assertTrue(any("never copied" in e for e in r10.split_problems(bad, {"UR13"}, ev)))
        # independent objectives need evidence and both classification levels; uncertainty stays a reviewable candidate
        bad2 = json.loads(json.dumps(good))
        bad2["independent_objectives"][1]["evidence_ids"] = []
        bad2["independent_objectives"][0]["classification"] = {}
        errs = r10.split_problems(bad2, {"UR13"}, ev)
        self.assertTrue(any("Evidence" in e for e in errs) and any("classification" in e for e in errs))
        self.assertEqual(r10.split_problems(dict(good, verdict="keep_single", independent_objectives=[], k_reassessment=[]),
                                            {"UR13"}, ev), [])
        self.assertTrue(r10.split_problems({k: v for k, v in good.items() if k != "duplicate_check"}, {"UR13"}, ev))

    # ---------------------------------------------------------- R14
    def test_technical_freeze_is_separate(self):
        self.assertFalse(em.technical_freeze({})["frozen"])
        self.assertFalse(em.technical_freeze({"technical_freeze": {"decision_id": "D"}})["frozen"])  # needs an approver
        self.assertTrue(em.technical_freeze({"technical_freeze": {"decision_id": "D", "approved_by": "researcher"}})["frozen"])
        self.assertTrue(r10.is_v01010({"rules_overlay": "v0.10.10"}))
        self.assertFalse(r10.is_v01010({}))

    def test_new_record_types_change_no_value(self):
        for t in prc.NEW_RECORD_TYPES:
            self.assertIn(t, prc.RECORD_TYPES)
        env2 = {"requirements": [{"requirement_id": "DR10"}], "coverage": [{"need_id": "UR13"}]}
        split = {"op_id": "S1", "type": "split_candidate", "need_id": "UR13",
                 "set": {"status": "applied", "independent_objectives": [1]}}
        self.assertTrue(prc._check_new_record(env2, split))  # a split is only ever a reviewable candidate
        split["set"]["status"] = "candidate_pending_review"
        self.assertEqual(prc._check_new_record(env2, split), [])
        risk = {"op_id": "R1", "type": "risk_record", "requirement_id": "DR10", "set": {"level": "serious"}}
        self.assertEqual(prc._check_new_record(env2, risk), [])
        self.assertTrue(prc._check_new_record(env2, dict(risk, requirement_id="DR99")))
        self.assertTrue(prc._check_new_record(env2, {"op_id": "C1", "type": "coverage_track", "need_id": "UR13",
                                                     "set": {"requirement_coverage": "FULL"}}))  # four tracks together

    def test_audit_sections_validated(self):
        ev = {"E1": {"evidence_id": "E1", "text": "x"}}
        facts = {"risk_seed": {"DR01": {}}, "focus_urs": ["UR01"], "split_focus": ["UR01"], "dr_details": {}, "require_extra": True}
        errs = audit_v01010.validate_extra("qfd_translator", {"issues": [], "conflicts": [{"pair": "DR01~DR02"}]}, ev,
                                           {"UR01"}, {"DR01"}, {}, facts)
        self.assertTrue(any("risk_screen is required" in e for e in errs))
        self.assertTrue(any("coverage_tracks" in e for e in errs))
        self.assertTrue(any("trigger_conditions" in e for e in errs))  # R08 fields required on every conflict
        errs = audit_v01010.validate_extra("need_structurer", {}, ev, {"UR01"}, {"DR01"}, {"UR01": {"E1"}}, facts)
        self.assertTrue(any("split_review" in e for e in errs) and any("need_tension" in e for e in errs))
        errs = audit_v01010.validate_extra("quality_verifier", {"verifications": [{"ref": "A01", "verdict": "fine"}]},
                                           ev, set(), set(), {}, facts)
        self.assertTrue(errs)


class TestDevRun(TmpCase):
    """Synthetic end-to-end run in DEVELOPMENT mode with the v0.10.10 overlay."""

    def _run(self):
        def unrated(files):
            for n in files["structured_needs.json"]:
                n["importance"] = None
        folder = self.variant(SYN[0], "syn_v01010", unrated)
        cfg = dict(read_json(SYN_CONFIG), handbook_rules="v0.10.8", rules_overlay="v0.10.10",
                   evaluation_mode="DEVELOPMENT", config_id="TEST-V01010")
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

    def test_selective_invalidation_and_records(self):
        case, run = self._run()
        self.assertEqual(run.state()["status"], "completed")
        run_dir = run.run_dir
        run.close()
        from smpf_mas import dependency, integrity as integ
        v = integ.ReadOnlyView(run_dir)
        try:
            ap3 = v.get("approved/G3")
            self.assertEqual(ap3["dependency_fingerprints"]["_layout"], dependency.LAYOUT)  # R13 layout from the overlay
            self.assertNotIn("upstream_drs", ap3["dependency_fingerprints"])
            ap2 = v.get("approved/G2")
            c2 = v.get(ap2["calc_ref"]["key"], ap2["calc_ref"]["version"])
            env2 = v.get(ap2["requirements_ref"]["key"], ap2["requirements_ref"]["version"])
            self.assertEqual([r["state"] for r in dependency.gate_validity(v)], ["current"] * 4)
        finally:
            v.close()
        nid, k0 = c2["importance_used"][0]["need_id"], c2["importance_used"][0]["score"]
        ev = (next(n for n in read_json(SYN[0] / "structured_needs.json") if n["need_id"] == nid))["evidence_ids"][:1]
        rid = env2["requirements"][0]["requirement_id"]
        info = read_json(run_dir / "run.json")
        # 1. a k change: QFD (G2) and G4 are recalculated; the SOC gate G3 and its ratings are NOT invalidated
        doc = {"schema": prc.SCHEMA, "correction_id": "C-K", "prepared_by": "test", "base": {"run_id": info["run_id"]},
               "relation_candidates": [],
               "operations": [{"op_id": "K1", "type": "importance_k", "decision_id": "D", "need_id": nid,
                               "expect": {"score": k0}, "set": {"score": 5 if k0 != 5 else 4}, "rationale": "test",
                               "evidence_ids": ev, "consequences": {"functional": "the task stalls"}}]}
        p = self.tmp / "k.json"
        p.write_text(json.dumps(doc), encoding="utf-8")
        out = prc.submit(run_dir, p, ["K1"], [], "SIM-1", "simulated_development_reviewer", "PRC-20261122-01")
        dest = Path(out["corrected_run_dir"])
        v = integ.ReadOnlyView(dest)
        try:
            rows = {r["gate"]: r["state"] for r in dependency.gate_validity(v)}
            self.assertEqual(rows, {"G1": "current", "G2": "current", "G3": "current", "G4": "stale"})
            rc = v.get("gate/G2/post_run_recheck")
            self.assertEqual(rc["r13_expected_invalidation"]["invalidated_gates"], ["G2", "G4"])
            self.assertEqual(rc["r13_expected_invalidation"]["preserved_gates"], ["G1", "G3"])
        finally:
            v.close()
        with self.assertRaises(revalidation.RevalidationError):
            revalidation.plan(integ.ReadOnlyView(dest), dict(read_json(dest / "run.json"), _run_dir=str(dest)), "G3")
        revalidation.submit(dest, "G4", reviewer_id="SIM-1", reviewer_role="simulated_development_reviewer", rationale="test")
        v = integ.ReadOnlyView(dest)
        try:
            self.assertEqual([r["state"] for r in dependency.gate_validity(v)], ["current"] * 4)
        finally:
            v.close()
        # 2. a DR mechanism change: the DR's own G2 record, its SOC basis (G3) and G4 are invalidated
        env_now = None
        v = integ.ReadOnlyView(dest)
        try:
            ap2 = v.get("approved/G2")
            env_now = v.get(ap2["requirements_ref"]["key"], ap2["requirements_ref"]["version"])
        finally:
            v.close()
        dd = next(d for d in env_now["dr_details"] if d["requirement_id"] == rid)
        doc2 = {"schema": prc.SCHEMA, "correction_id": "C-DR", "prepared_by": "test",
                "base": {"run_id": read_json(dest / "run.json")["run_id"]}, "relation_candidates": [],
                "operations": [{"op_id": "D1", "type": "dr_detail", "decision_id": "D", "requirement_id": rid,
                                "expect": {"open_points": dd.get("open_points")},
                                "set": {"open_points": "revised open point (test)"}, "rationale": "test"}]}
        p2 = self.tmp / "dr.json"
        p2.write_text(json.dumps(doc2), encoding="utf-8")
        out2 = prc.submit(dest, p2, ["D1"], [], "SIM-1", "simulated_development_reviewer", "PRC-20261122-02")
        dest2 = Path(out2["corrected_run_dir"])
        v = integ.ReadOnlyView(dest2)
        try:
            rows = {r["gate"]: r["state"] for r in dependency.gate_validity(v)}
            self.assertEqual(rows["G2"], "current")
            self.assertEqual(rows["G3"], "stale")                    # the SOC basis (DR content) changed
            self.assertEqual(rows["G4"], "invalid_dependency")
            self.assertEqual(dependency.changed_items(v, "G3")["drs"], [rid])  # only the affected DR
        finally:
            v.close()
        # 3. records change no UR, k or r
        doc3 = {"schema": prc.SCHEMA, "correction_id": "C-R", "prepared_by": "test",
                "base": {"run_id": read_json(dest2 / "run.json")["run_id"]}, "relation_candidates": [],
                "operations": [{"op_id": "R1", "type": "risk_record", "decision_id": "D", "requirement_id": rid,
                                "set": {"level": "material", "categories": ["privacy"], "detail": "test"},
                                "rationale": "test"}]}
        self.assertEqual(prc.validate_proposal(doc3), [])
        self.assertEqual(r10.invalidation(r10.op_change_kinds(doc3["operations"]))["invalidated_gates"], [])
        revalidation.submit(dest2, "G3", reviewer_id="SIM-1", reviewer_role="simulated_development_reviewer", rationale="test")
        # G4's own inputs (Q and S) did not change, so once G3 is re-validated nothing is left for G4 to redo
        with self.assertRaises(revalidation.RevalidationError):
            revalidation.submit(dest2, "G4", reviewer_id="SIM-1", reviewer_role="simulated_development_reviewer",
                                rationale="test")
        info2 = dict(read_json(dest2 / "run.json"), _run_dir=str(dest2))
        v = integ.ReadOnlyView(dest2)
        try:
            self.assertEqual([r["state"] for r in dependency.gate_validity(v)], ["current"] * 4)
            el = em.eligibility(v, info2, integ.current_integrity(v, info2))
            self.assertIsNotNone(el["rules_v01010"])
            self.assertFalse(el["formal_eligibility"]["eligible"])
            self.assertFalse(el["technical_freeze"]["frozen"])
            self.assertTrue(any("技術版本尚未凍結" in x for x in el["formal_eligibility"]["reasons"]))
            self.assertEqual(el["rules_v01010"]["hoq_scope"]["dr_cap"], None)
        finally:
            v.close()
        from smpf_mas.exports.runner import export_run
        res = export_run(dest2, draft=True)
        self.assertEqual(res["export_check"]["status"], "pass", res["export_check"])
        chk = {c["id"]: c["result"] for c in read_json(res["export_check"]["path"])["checks"]}
        for k in ("XLSX_V01010_SHEETS", "XLSX_G2_RELEASE_STATE", "XLSX_LIFECYCLE_COUNTS", "PDF_V01010_PAGES",
                  "NO_COUNT_CAP_PRINTED", "PDF_ONE_INTEGRATED_HOUSE"):
            self.assertEqual(chk.get(k), "pass", k)


if __name__ == "__main__":
    unittest.main()
