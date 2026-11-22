"""Engine 0.10.0 / handbook v0.10.8 (RD-V0108-20261121): regression tests for the researcher instruction of 2026-11-21.

Covers: more than 20 URs; evidence coverage and source attribution; two-layer classification reasoning; the full 1-5
importance scale; relation values 0/1/3/5/7/9; null vs zero; incomplete UR coverage; unsupported DR assumptions;
missing / simulated SOC values; invalid SOC weights; calculation correctness and ties; cross-gate invalidation;
historical approval vs current validity; Excel/PDF consistency. Formulas and the pinned calculator are untouched.
"""
import json
import unittest
from fractions import Fraction
from itertools import combinations
from pathlib import Path

from smpf_mas import (attribution_audit, authority, calc, csi, dependency, issue_registry, limit_policy, robustness,
                      rules_v0107, rules_v0108, scoring, soc_review, verify_calc)
from smpf_mas.agents.backends import ClaudeCodeTaskBackend, compose_prompt, llm_output_schema
from smpf_mas.reviewer import review_until_blocked
from smpf_mas.util import read_json
from smpf_mas.workflow import DecisionError, validate_config, _bind_ur_limit_policy

from tests.helpers import SYN, SYN_CONFIG, TmpCase, test_decision
from tests.test_rules_v0107 import answer as answer_v0107

V8 = "v0.10.8"


def codes(f):
    return {x[0] for x in f}


# ----------------------------------------------------------------- G1 fixtures
def need(nid, ev, level="behavioral", cat="use"):
    return {"case_id": "C", "need_id": nid, "text": f"need {nid}", "experience_level": level, "design_category": cat,
            "evidence_ids": list(ev), "importance": None, "status": "proposed"}


def env1(n=3, extra_evidence=()):
    needs = [need(f"UR{i:02d}", (f"E{i}",)) for i in range(1, n + 1)]
    audit = [{"evidence_id": f"E{i}", "status": "generates_new_ur", "need_ids": [f"UR{i:02d}"], "reason": None,
              "psychological_support_signal": False} for i in range(1, n + 1)]
    for e, st, psych in extra_evidence:
        audit.append({"evidence_id": e, "status": st, "need_ids": [], "reason": f"{e} is {st}",
                      "psychological_support_signal": psych})
    return {"needs": needs, "evidence_audit": audit,
            "candidate_needs": [{"candidate_id": f"C{i:02d}", "text": "c", "evidence_ids": [f"E{i}"], "disposition": "kept",
                                 "formal_need_ids": [f"UR{i:02d}"], "reason": None} for i in range(1, n + 1)],
            "ur_details": [{"need_id": f"UR{i:02d}", "support_type": "direct", "support_note": None,
                            "integration_note": None,
                            "classification_rationale": {"experience_level": "the user describes doing a task",
                                                         "design_category": "it concerns how the product is used"},
                            "justification": f"E{i} states the need"} for i in range(1, n + 1)],
            "limit_note": None}


def offered(env, extra=()):
    ids = {e for n in env["needs"] for e in n["evidence_ids"]} | set(extra)
    return {e: {"evidence_id": e, "text": "t"} for e in ids}


def g1_v8(env, extra=()):
    return rules_v0108.g1_findings(env, env["needs"], {n["need_id"] for n in env["needs"]}, offered(env, extra))


class TestMoreThan20URs(unittest.TestCase):
    def test_no_ur_limit_in_v0108_rules(self):
        env = env1(26)
        v7 = rules_v0107.g1_findings(env, env["needs"], {n["need_id"] for n in env["needs"]})
        v8 = rules_v0107.g1_findings(env, env["needs"], {n["need_id"] for n in env["needs"]}, ur_limit=None)
        self.assertIn("UR_LIMIT_EXCEEDED", codes(v7))      # v0.10.7 kept as the historical reference
        self.assertNotIn("UR_LIMIT_EXCEEDED", codes(v8))
        self.assertEqual(g1_v8(env), [])

    def test_policy_and_config(self):
        cfg = {"handbook_rules": V8}
        self.assertEqual(limit_policy.policy_id(cfg), limit_policy.NO_LIMIT)
        self.assertEqual(limit_policy.tier(limit_policy.NO_LIMIT, 300), "within")
        self.assertIsNone(limit_policy.describe(limit_policy.NO_LIMIT, 40)["ur_limit"])
        base = dict(read_json(SYN_CONFIG), config_id="T", handbook_rules=V8)
        self.assertEqual(_bind_ur_limit_policy(validate_config(base), "X")["ur_limit_policy"], limit_policy.NO_LIMIT)
        with self.assertRaises(ValueError):
            validate_config(dict(base, ur_limit_policy="strict_20"))
        with self.assertRaises(ValueError):  # the no-limit policy belongs to v0.10.8 only
            validate_config(dict(base, handbook_rules="v0.10.7", ur_limit_policy=limit_policy.NO_LIMIT))

    def test_prompts_never_show_a_ur_limit_in_v0108(self):
        for task, ag in (("structure_needs", "need_structurer"), ("revise_needs", "need_structurer"),
                         ("translate_qfd", "qfd_translator")):
            text, ver = compose_prompt(ag, task, V8 + "+CSI-0.1-20261118")
            self.assertIn("+r0108", ver)
            self.assertNotIn("at most 20 formal URs", text)
            self.assertNotIn("more than 20 formal URs", text)
            self.assertNotIn("reach 20", text)
            self.assertIn("NO limit on the number of formal URs", text)
        # v0.10.7 packets keep the v0.10.7 wording byte for byte
        self.assertIn("at most 20 formal URs", compose_prompt("need_structurer", "structure_needs", "v0.10.7")[0])
        self.assertNotIn("+r0108", compose_prompt("need_structurer", "structure_needs", "v0.10.7")[1])


class TestNoDrLimit(unittest.TestCase):
    """RD-V0108-DRLIMIT-20261121: handbook v0.10.8 removes the DR<=25 limit as well (v0.10.7 keeps it)."""

    def test_rules_describe_and_prompts(self):
        from tests.test_rules_v0107 import g2_env
        env, needs = g2_env(30)
        act = {r["requirement_id"] for r in env["requirements"]}
        v7 = rules_v0107.g2_findings(env, needs, act, set())
        v8 = rules_v0107.g2_findings(env, needs, act, set(), dr_limit=None)
        self.assertIn("DR_LIMIT_EXCEEDED", codes(v7))      # v0.10.7 stays the historical reference
        self.assertNotIn("DR_LIMIT_EXCEEDED", codes(v8))
        d = limit_policy.describe(limit_policy.NO_LIMIT, 40)
        self.assertEqual((d["ur_limit"], d["dr_limit"]), (None, None))
        self.assertEqual(limit_policy.describe("strict_20", 10)["dr_limit"], rules_v0107.DR_LIMIT)
        text, _ = compose_prompt("qfd_translator", "translate_qfd", V8 + "+CSI-0.1-20261118")
        self.assertNotIn("At most 25 DRs", text)
        self.assertNotIn("at most 25 DRs", text)
        self.assertIn("NO limit on the number of DRs", text)
        self.assertIn("At most 25 DRs", compose_prompt("qfd_translator", "translate_qfd", "v0.10.7")[0])


class TestEvidenceAudit(unittest.TestCase):
    def test_missing_incomplete_inconsistent(self):
        env = env1()
        env["evidence_audit"] = []
        self.assertIn("EVIDENCE_AUDIT_MISSING", codes(g1_v8(env)))
        env = env1()
        env["evidence_audit"] = env["evidence_audit"][:2]
        self.assertIn("EVIDENCE_AUDIT_INCOMPLETE", codes(g1_v8(env)))
        env = env1()
        env["evidence_audit"][0]["need_ids"] = ["UR02"]  # E1 said to generate UR02, which does not cite it
        self.assertIn("EVIDENCE_AUDIT_INCONSISTENT", codes(g1_v8(env)))
        env = env1()
        env["evidence_audit"][0]["status"] = "supports_existing_ur"  # UR01 has no originating evidence
        self.assertIn("EVIDENCE_AUDIT_INCONSISTENT", codes(g1_v8(env)))
        env = env1()
        env["evidence_audit"][0]["psychological_support_signal"] = None
        self.assertIn("EVIDENCE_AUDIT_INVALID", codes(g1_v8(env)))

    def test_non_generating_items_need_a_reason_and_scope_goes_to_a_person(self):
        env = env1(extra_evidence=[("E8", "context_only", False), ("E9", "out_of_scope", False)])
        f = {x[0]: x for x in g1_v8(env, ("E8", "E9"))}
        self.assertEqual(f["EVIDENCE_CONTEXT_ONLY"][1], "info")
        self.assertEqual((f["EVIDENCE_OUT_OF_SCOPE"][1], f["EVIDENCE_OUT_OF_SCOPE"][4]), ("escalate", True))
        env["evidence_audit"][-1]["reason"] = None
        self.assertIn("EVIDENCE_AUDIT_INVALID", codes(g1_v8(env, ("E8", "E9"))))

    def test_low_frequency_psychological_support_is_preserved(self):
        env = env1(extra_evidence=[("E7", "context_only", True)])
        f = [x for x in g1_v8(env, ("E7",)) if x[0] == "EVIDENCE_PSYCH_SIGNAL_NOT_CARRIED"]
        self.assertEqual(len(f), 1)
        self.assertEqual((f[0][1], f[0][2]), ("escalate", "E7"))

    def test_coverage_report_explains_unused_evidence(self):
        env = env1(extra_evidence=[("E8", "context_only", False)])
        cov = rules_v0108.evidence_coverage(env, offered(env, ("E8",)), {"UR01", "UR02", "UR03"})
        self.assertEqual((cov["offered"], cov["used_by_active_urs"]), (4, 3))
        self.assertEqual(cov["counts"]["generates_new_ur"], 3)
        self.assertEqual(cov["not_used"][0]["evidence_id"], "E8")
        self.assertIn("context_only", cov["not_used"][0]["reason"])
        cov = rules_v0108.evidence_coverage(env, offered(env, ("E8",)), {"UR01", "UR02"}, excluded={"UR03"})
        e3 = next(x for x in cov["not_used"] if x["evidence_id"] == "E3")
        self.assertEqual(e3["removed_with_urs"], ["UR03"])


class TestClassificationReasoning(unittest.TestCase):
    def test_both_layers_need_reasons_and_a_justification(self):
        env = env1()
        env["ur_details"][0]["classification_rationale"] = {"experience_level": "x", "design_category": ""}
        env["ur_details"][1].pop("classification_rationale")
        env["ur_details"][2]["justification"] = None
        f = g1_v8(env)
        self.assertEqual({x[2] for x in f if x[0] == "UR_CLASSIFICATION_REASON_MISSING"}, {"UR01", "UR02"})
        self.assertEqual({x[2] for x in f if x[0] == "UR_JUSTIFICATION_MISSING"}, {"UR03"})
        self.assertTrue(all(x[1] == "return" for x in f))

    def test_contract_requires_the_fields_only_in_v0108(self):
        s8 = llm_output_schema("structure_needs", V8)
        self.assertIn("evidence_audit", s8["required"])
        self.assertIn("classification_rationale", s8["properties"]["ur_details"]["items"]["required"])
        s7 = llm_output_schema("structure_needs", "v0.10.7")
        self.assertNotIn("evidence_audit", s7["properties"])
        self.assertNotIn("classification_rationale", s7["properties"]["ur_details"]["items"]["properties"])


# ----------------------------------------------------------------- G2 importance
def proposal(nid, score, cons=True, ev=("E1",)):
    return {"need_id": nid, "candidate_score": score, "evidence_ids": list(ev), "rationale": "r",
            "score_source": "ai_estimate", "status": "proposed", "uncertainty_note": None, "rubric_anchor": str(score),
            "unmet_consequences": {"functional": "cannot finish the task" if cons else None, "operational": None,
                                   "psychological_support": None},
            "frequency_note": "mentioned by one participant"}


class TestImportanceScale(unittest.TestCase):
    def test_full_scale_and_consequences(self):
        from smpf_mas import importance
        n = {"need_id": "UR01", "evidence_ids": ["E1"]}
        for k in (1, 2, 3, 4, 5):
            self.assertEqual(importance.proposal_problems(proposal("UR01", k), n, {"E1"}, v0108=True), [])
        self.assertTrue(importance.proposal_problems(proposal("UR01", 6), n, {"E1"}, v0108=True))
        self.assertTrue(importance.proposal_problems(proposal("UR01", 0), n, {"E1"}, v0108=True))
        bad = importance.proposal_problems(proposal("UR01", 4, cons=False), n, {"E1"}, v0108=True)
        self.assertTrue(any("frequency alone" in b for b in bad))
        self.assertEqual(importance.proposal_problems(proposal("UR01", 4, cons=False), n, {"E1"}), [])  # v0.10.7
        abst = dict(proposal("UR01", None, cons=False), status="abstain", rubric_anchor=None)
        self.assertEqual(importance.proposal_problems(abst, n, {"E1"}, v0108=True), [])

    def test_distribution_is_reported_not_forced(self):
        d = rules_v0108.importance_distribution([5, 5, 5, 1, None, True])
        self.assertEqual(d["counts"], {"1": 1, "2": 0, "3": 0, "4": 0, "5": 3})
        self.assertEqual(d["levels_used"], [1, 5])


# ----------------------------------------------------------------- G2 translation / matrix
def g2_env(rel=None, basis=True, tech=None, notes=True):
    rel = rel or {("DR01", "UR01"): 9, ("DR01", "UR02"): 0, ("DR02", "UR01"): 0, ("DR02", "UR02"): 7}
    needs = {"UR01": need("UR01", ("E1",)), "UR02": need("UR02", ("E2", "E9"))}
    reqs = []
    for rid in ("DR01", "DR02"):
        reqs.append({"requirement_id": rid, "requirement_text": "t", "evidence_ids": ["E1"] if rid == "DR01" else ["E2"],
                     "relations": [{"need_id": u, "strength": rel[(rid, u)]} for u in ("UR01", "UR02")]})
    det = []
    for r in reqs:
        linked = [u for u in ("UR01", "UR02") if (rel[(r["requirement_id"], u)] or 0) > 0]
        det.append({"requirement_id": r["requirement_id"], "functional_objective": "fo", "principal_requirement": "pr",
                    "verification_criteria": ["observable"],
                    **({"evidence_basis": {"user_evidence_ids": list(r["evidence_ids"]), "design_inference": None,
                                           "technical_assumptions": tech or []}} if basis else {}),
                    "primary_need_ids": linked, "secondary_need_ids": []})
    rn = [{"requirement_id": d, "need_id": u, "reason": "r", "evidence_ids": ["E1"],
           **({"ur_objective": "o", "dr_mechanism": "m", "strength_rationale": "s"} if notes else {})}
          for (d, u), s in rel.items() if (s or 0) > 0]
    return {"requirements": reqs, "dr_details": det, "relation_notes": rn}, needs


class TestTranslationChain(unittest.TestCase):
    def test_clean(self):
        env, needs = g2_env()
        self.assertEqual(rules_v0108.g2_findings(env, needs, {"DR01", "DR02"}, set()), [])

    def test_chain_and_unsupported_assumptions(self):
        env, needs = g2_env(basis=False)
        self.assertIn("DR_CHAIN_INCOMPLETE", codes(rules_v0108.g2_findings(env, needs, {"DR01", "DR02"}, set())))
        env, needs = g2_env(tech=[{"assumption": "occupancy sensing works in the dark", "status": "unverified",
                                   "evidence_ids": []}])
        f = [x for x in rules_v0108.g2_findings(env, needs, {"DR01", "DR02"}, set())
             if x[0] == "DR_TECHNICAL_ASSUMPTION_UNVERIFIED"]
        self.assertEqual(len(f), 2)
        self.assertEqual(f[0][1], "escalate")
        env, needs = g2_env(tech=[{"assumption": "x", "status": "evidence_supported", "evidence_ids": []}])
        self.assertIn("DR_TECHNICAL_ASSUMPTION_INVALID", codes(rules_v0108.g2_findings(env, needs, {"DR01", "DR02"}, set())))
        env, needs = g2_env()
        env["dr_details"][0]["evidence_basis"]["user_evidence_ids"] = []
        self.assertIn("DR_USER_EVIDENCE_MISSING", codes(rules_v0108.g2_findings(env, needs, {"DR01", "DR02"}, set())))
        env["dr_details"][0]["evidence_basis"]["user_evidence_ids"] = ["E2"]  # not evidence of UR01 (its only UR)
        self.assertIn("DR_USER_EVIDENCE_OFF_CHAIN", codes(rules_v0108.g2_findings(env, needs, {"DR01", "DR02"}, set())))

    def test_structured_relation_note(self):
        env, needs = g2_env(notes=False)
        f = [x for x in rules_v0108.g2_findings(env, needs, {"DR01", "DR02"}, set()) if x[0] == "RELATION_NOTE_INCOMPLETE"]
        self.assertEqual({x[2] for x in f}, {"DR01|UR01", "DR02|UR02"})


class TestRelationValues(unittest.TestCase):
    def test_only_approved_values(self):
        for bad in (2, 4, 6, 8, 10, -1, True, 0.5):
            env, needs = g2_env(rel={("DR01", "UR01"): bad, ("DR01", "UR02"): 0, ("DR02", "UR01"): 0, ("DR02", "UR02"): 7})
            self.assertIn("RELATION_VALUE_INVALID", codes(rules_v0108.g2_findings(env, needs, {"DR01", "DR02"}, set())),
                          bad)
        for ok in (0, 1, 3, 5, 7, 9):
            self.assertTrue(rules_v0108.is_relation_value(ok))
        with self.assertRaises(ValueError):
            scoring.qfd_importance({"UR01": 3}, ["DR01"], {("UR01", "DR01"): 4})
        with self.assertRaises(verify_calc.VerificationInputError):
            verify_calc.h_values({"UR01": 3}, {("UR01", "DR01"): 4}, ["DR01"])


class TestNullVersusZero(unittest.TestCase):
    def test_null_is_never_zero(self):
        needs = [need("UR01", ("E1",)), need("UR02", ("E2",))]
        reqs = [{"requirement_id": "DR01", "relations": [{"need_id": "UR01", "strength": 9},
                                                         {"need_id": "UR02", "strength": None}]},
                {"requirement_id": "DR02", "relations": [{"need_id": "UR01", "strength": 0},
                                                         {"need_id": "UR02", "strength": 3}]}]
        imp = [{"need_id": "UR01", "score": 3}, {"need_id": "UR02", "score": 2}]
        res = calc.compute_qfd(needs, reqs, imp, [])
        self.assertEqual(res["status"], "relations_incomplete")
        self.assertIsNone(res["h"])
        self.assertEqual(res["relations_missing"], ["DR01xUR02"])
        with self.assertRaises(verify_calc.VerificationInputError):
            verify_calc.h_values({"UR01": 3, "UR02": 2}, {("UR01", "DR01"): 9, ("UR02", "DR01"): None,
                                                          ("UR01", "DR02"): 0, ("UR02", "DR02"): 3}, ["DR01", "DR02"])
        reqs[0]["relations"][1]["strength"] = 0  # an assessed zero is a value
        res = calc.compute_qfd(needs, reqs, imp, [])
        self.assertEqual(res["h"], {"DR01": 27, "DR02": 6})
        prof = rules_v0108.matrix_profile({"requirements": [dict(reqs[0], relations=[{"need_id": "UR01", "strength": 9},
                                                                                    {"need_id": "UR02", "strength": None}]),
                                                            reqs[1]]},
                                          {"UR01": needs[0], "UR02": needs[1]}, {"DR01", "DR02"})
        self.assertEqual((prof["not_assessed_null"], prof["zero"], prof["positive"]), (1, 1, 2))

    def test_zero_cell_review_without_quota(self):
        env, needs = g2_env()
        env["requirements"][1]["evidence_ids"] = ["E2", "E1"]  # DR02 also rests on E1 (UR01's evidence), cell = 0
        f = [x for x in rules_v0108.g2_findings(env, needs, {"DR01", "DR02"}, set()) if x[0] == "RELATION_ZERO_REVIEW"]
        self.assertEqual([(x[2], x[1], x[4]) for x in f], [("DR02", "escalate", True)])
        env, needs = g2_env()
        self.assertNotIn("RELATION_ZERO_REVIEW", codes(rules_v0108.g2_findings(env, needs, {"DR01", "DR02"}, set())))


class TestIncompleteCoverage(unittest.TestCase):
    def test_partial_ur_is_kept_and_escalated(self):
        env = {"requirements": [{"requirement_id": "DR01", "relations": [{"need_id": "UR01", "strength": 3}],
                                 "evidence_ids": ["E1"]}],
               "dr_details": [], "relation_notes": [{"requirement_id": "DR01", "need_id": "UR01", "reason": "r",
                                                     "evidence_ids": ["E1"]}],
               "coverage": [{"need_id": "UR01", "status": "partial", "supporting_requirement_ids": ["DR01"],
                             "gap": "night use not answered", "disposition_proposal": "add a DR"}],
               "negative_impacts": [], "roof_screening": []}
        f = [x for x in rules_v0107.g2_findings(env, {"UR01": need("UR01", ("E1",))}, {"DR01"}, set())
             if x[0] == "COVERAGE_GAP"]
        self.assertEqual(len(f), 1)
        self.assertIn("night use not answered", f[0][3])


# ----------------------------------------------------------------- G3
def soc_env(meaning=(5, None)):
    return {"assessments": [
        {"requirement_id": "DR01", "ratings": {"comprehensibility": 5, "manageability": 4, "meaningfulness": meaning[0]},
         "evidence_ids": ["E1"], "status": "proposed"},
        {"requirement_id": "DR02", "ratings": {"comprehensibility": 6, "manageability": 4, "meaningfulness": meaning[1]},
         "evidence_ids": ["E1"], "status": "abstain" if meaning[1] is None else "proposed"}],
        "dimension_rationales": [
            {"requirement_id": "DR01", "dimension": d, "mechanism": "m", "basis": "participant_statement",
             "evidence_ids": ["E1"], "rationale": "r"} for d in ("comprehensibility", "manageability", "meaningfulness")
        ] + [{"requirement_id": "DR02", "dimension": d, "mechanism": "m", "basis": "participant_statement",
              "evidence_ids": ["E1"], "rationale": "r"} for d in ("comprehensibility", "manageability")]}


REQS = [{"requirement_id": "DR01", "evidence_ids": ["E1"], "relations": [{"need_id": "UR01", "strength": 9}]},
        {"requirement_id": "DR02", "evidence_ids": ["E1"], "relations": [{"need_id": "UR01", "strength": 7}]}]
NEEDS = [need("UR01", ("E1",))]


class TestSOC(unittest.TestCase):
    def test_score_without_evidence_and_missing_is_missing(self):
        env = soc_env()
        env["dimension_rationales"][0]["evidence_ids"] = []
        f = rules_v0108.g3_findings(env, {"DR01", "DR02"}, REQS, NEEDS, {}, sandbox=False)
        self.assertIn("SOC_SCORE_WITHOUT_EVIDENCE", codes(f))
        res = calc.compute_soc(env["assessments"], ["DR01", "DR02"], {"comprehensibility": 0.3, "manageability": 0.3,
                                                                       "meaningfulness": 0.4})
        self.assertEqual(res["missing"], ["DR02"])  # never filled with 4 (or anything)
        self.assertIsNone(res["s"])

    def test_meaningfulness_consistency(self):
        f = [x for x in rules_v0108.g3_findings(soc_env(), {"DR01", "DR02"}, REQS, NEEDS, {}, sandbox=False)
             if x[0] == "SOC_MEANINGFULNESS_INCONSISTENT"]
        self.assertEqual([x[2] for x in f], ["DR02:meaningfulness"])
        self.assertEqual(f[0][1], "escalate")  # the abstention is preserved until a person decides
        self.assertEqual(f[0][5]["rated"][0]["requirement_id"], "DR01")

    def test_simulated_values(self):
        sim = {"requirement_id": "DR02", "dimension": "meaningfulness", "rating": 4,
               "rationale": "SIMULATED placeholder", "evidence_ids": []}
        rev = {("DR02", "meaningfulness"): (sim, 1)}
        formal = [x for x in rules_v0108.g3_findings(soc_env(), {"DR01", "DR02"}, REQS, NEEDS, rev, sandbox=False)
                  if x[0] == "SOC_SIMULATED_VALUE"]
        self.assertEqual(formal[0][1], "blocked")
        sbx = [x for x in rules_v0108.g3_findings(soc_env(), {"DR01", "DR02"}, REQS, NEEDS, rev, sandbox=True)
               if x[0] == "SOC_SIMULATED_VALUE"]
        self.assertEqual(sbx[0][1], "info")
        ok = lambda e: (True, "")  # noqa: E731
        with self.assertRaises(soc_review.SOCReviewError):  # never outside a sandbox, in any rule version
            soc_review.validate([sim], soc_env(), ["DR01", "DR02"], ok)
        self.assertEqual(soc_review.validate([sim], soc_env(), ["DR01", "DR02"], ok, strict=True,
                                             sandbox=True)[0]["basis"], "simulated")
        no_ev = dict(sim, rationale="a person's rating")
        with self.assertRaises(soc_review.SOCReviewError):  # v0.10.8: an evidence-based rating cites evidence
            soc_review.validate([no_ev], soc_env(), ["DR01", "DR02"], ok, strict=True)
        self.assertEqual(soc_review.validate([dict(no_ev, basis="system_level_judgment")], soc_env(), ["DR01", "DR02"],
                                             ok, strict=True)[0]["basis"], "system_level_judgment")

    def test_invalid_soc_weights(self):
        for w in ({"comprehensibility": 0.5, "manageability": 0.5, "meaningfulness": 0.5},
                  {"comprehensibility": 1.2, "manageability": -0.2, "meaningfulness": 0.0},
                  {"comprehensibility": 0.5, "manageability": 0.5}):
            with self.assertRaises(ValueError):
                scoring.soc_weighted({"DR01": {"comprehensibility": 5, "manageability": 4, "meaningfulness": 3}}, w)
            with self.assertRaises(verify_calc.VerificationInputError):
                verify_calc.soc_values({"DR01": {"comprehensibility": 5, "manageability": 4, "meaningfulness": 3}}, w)
        from smpf_mas.workflow import _validate_weight_approval
        with self.assertRaises(DecisionError):
            _validate_weight_approval({"weights": {"comprehensibility": 0.5, "manageability": 0.5, "meaningfulness": 0.5},
                                       "decision_id": "X", "approved_by_role": "researcher", "approved_by": "x",
                                       "approved_at": "t", "provenance": "researcher"}, "soc_weights")


# ----------------------------------------------------------------- calculation verification / ties / robustness
class TestCalculation(unittest.TestCase):
    def test_golden_synthetic_cases_verify_exactly(self):
        for folder in SYN:
            exp = read_json(folder / "expected_calculation_output.json")
            needs = read_json(folder / "structured_needs.json")
            reqs = read_json(folder / "qfd_requirements.json")
            soc = read_json(folder / "soc_assessments.json")
            cfg = read_json(folder / "run_config.json")
            k = {n["need_id"]: n["importance"] for n in needs}
            rel = {(x["need_id"], r["requirement_id"]): x["strength"] for r in reqs for x in r["relations"]}
            ids = [r["requirement_id"] for r in reqs]
            h = scoring.qfd_importance(k, ids, rel)
            q = scoring.minmax_qfd(h)
            s = scoring.soc_weighted({a["requirement_id"]: a["ratings"] for a in soc}, cfg["soc_weights"])
            rows = scoring.integrate(q, s, cfg["integration_weights"])
            calc2 = {"h": h, "q": q, "qfd_only_rank": scoring.qfd_only_ranks(q), "active_requirement_ids": ids,
                     "importance_used": [{"need_id": n, "score": v} for n, v in k.items()],
                     "relations_used": [{"need_id": a, "requirement_id": b, "strength": v} for (a, b), v in rel.items()]}
            calc3 = {"s": s, "ratings": {a["requirement_id"]: a["ratings"] for a in soc}, "weights": cfg["soc_weights"]}
            out = verify_calc.verify(calc2, calc3, {"requirements": rows, "integration_weights": cfg["integration_weights"]})
            self.assertEqual(out["status"], "verified", out)
            self.assertEqual(out["checked"], ["h", "Q", "S", "M", "P", "ranks"])
            got = {r["requirement_id"]: r for r in exp.get("rows") or exp.get("requirements") or []} or None
            if got:
                for r in rows:
                    self.assertAlmostEqual(r["step12_multiplicative_joint_strength"],
                                           got[r["requirement_id"]]["step12_multiplicative_joint_strength"], places=12)

    def test_exact_ties_with_thirds(self):
        # DR14: Q=1, S=1/3 and DR16: Q=5/9, S=7/9 give P = 2/3 exactly (the DEV2 sandbox pattern)
        thirds = {"comprehensibility": 1 / 3, "manageability": 1 / 3, "meaningfulness": 1 / 3}
        self.assertEqual(verify_calc._frac(1 / 3, "w"), Fraction(1, 3))
        self.assertEqual(verify_calc._frac(0.3, "w"), Fraction(3, 10))
        q = {"A": Fraction(1), "B": Fraction(5, 9), "C": Fraction(0)}
        s = verify_calc.soc_values({"A": {"comprehensibility": 4, "manageability": 4, "meaningfulness": 1},
                                    "B": {"comprehensibility": 7, "manageability": 6, "meaningfulness": 4},
                                    "C": {"comprehensibility": 7, "manageability": 7, "meaningfulness": 7}}, thirds)
        self.assertEqual((s["A"], s["B"]), (Fraction(1, 3), Fraction(7, 9)))
        p = {x: Fraction(1, 2) * q[x] + Fraction(1, 2) * s[x] for x in q}
        self.assertEqual(p["A"], p["B"])
        self.assertEqual(verify_calc.competition_ranks(p), {"A": 1, "B": 1, "C": 3})
        self.assertEqual(verify_calc.tie_groups(p), [["A", "B"]])

    def test_mismatch_and_rank_mismatch_are_reported(self):
        calc2 = {"h": {"D1": 10, "D2": 4}, "q": {"D1": 1.0, "D2": 0.0}, "qfd_only_rank": {"D1": 1, "D2": 2},
                 "active_requirement_ids": ["D1", "D2"], "importance_used": [{"need_id": "U1", "score": 2}],
                 "relations_used": [{"need_id": "U1", "requirement_id": "D1", "strength": 5},
                                    {"need_id": "U1", "requirement_id": "D2", "strength": 1}]}
        self.assertEqual(verify_calc.verify(calc2)["status"], "mismatch")  # h(D2) = 2, not 4
        calc2["h"]["D2"] = 2
        calc2["qfd_only_rank"] = {"D1": 1, "D2": 1}
        out = verify_calc.verify(calc2)
        self.assertEqual(out["rank_mismatches"][0]["requirement_id"], "D2")

    def test_robustness_is_descriptive(self):
        k = {"U1": 3, "U2": 5}
        rel = {("U1", "D1"): 9, ("U2", "D1"): 1, ("U1", "D2"): 3, ("U2", "D2"): 7, ("U1", "D3"): 0, ("U2", "D3"): 3}
        ids = ["D1", "D2", "D3"]
        h = scoring.qfd_importance(k, ids, rel)
        q = scoring.minmax_qfd(h)
        ratings = {"D1": {"comprehensibility": 5, "manageability": 5, "meaningfulness": 2},
                   "D2": {"comprehensibility": 3, "manageability": 4, "meaningfulness": 5},
                   "D3": {"comprehensibility": 7, "manageability": 7, "meaningfulness": 7}}
        w = {"comprehensibility": 0.3, "manageability": 0.3, "meaningfulness": 0.4}
        s = scoring.soc_weighted(ratings, w)
        rows = scoring.integrate(q, s, {"alpha": 0.5, "beta": 0.5})
        calc2 = {"h": h, "q": q, "active_requirement_ids": ids,
                 "importance_used": [{"need_id": a, "score": b} for a, b in k.items()],
                 "relations_used": [{"need_id": a, "requirement_id": b, "strength": v} for (a, b), v in rel.items()]}
        before = json.dumps([calc2, rows], sort_keys=True, default=str)
        out = robustness.analyse(calc2, {"s": s, "ratings": ratings, "weights": w},
                                 {"requirements": rows, "integration_weights": {"alpha": 0.5, "beta": 0.5}}, [0, 0.5, 1])
        self.assertEqual(json.dumps([calc2, rows], sort_keys=True, default=str), before)  # nothing changed
        self.assertTrue(out["changes_nothing"])
        self.assertEqual(out["primary_ranking"], "multiplicative_step12")
        self.assertEqual(len(out["alpha_beta"]["scenarios"]), 3)
        self.assertTrue(out["k_sensitivity"]["items"] and out["r_sensitivity"]["items"] and out["soc_sensitivity"]["items"])
        self.assertTrue(all(x["r_from"] != 0 for x in out["r_sensitivity"]["items"]))  # a zero is never perturbed
        self.assertIn("D3", out["relative_zero"]["q_zero"])
        self.assertIn("D3", out["normalization"]["alternatives"][0]["m_ranks"])


# ----------------------------------------------------------------- attribution
EVID = {"E-SRC-INT01-0033": {"text": "我比較喜歡單一化功能"},
        "E-SRC-INT01-0034": {"text": "我睡不睡得好我自己知道，不需要它幫我判斷"},
        "E-SRC-INT01-0059": {"text": "未必需要使用習慣設定的功能，常常會自己變更"}}


class TestAttribution(unittest.TestCase):
    def test_proximity_false_positive_and_evidence_aware_fix(self):
        text = "P04 表示比較喜歡單一化功能並說「我睡不睡得好我自己知道」（E-SRC-INT01-0033、E-SRC-INT01-0034）。"
        payload = {"conflicts": [text]}
        old = csi.quote_findings(payload, EVID, attribution=csi.ATTR_PROXIMITY)
        new = csi.quote_findings(payload, EVID, attribution=csi.ATTR_EVIDENCE)
        self.assertEqual([x[0] for x in old], ["QUOTE_SOURCE_MISATTRIBUTED"])
        self.assertEqual(new, [])
        v = attribution_audit.verify_quote("我睡不睡得好我自己知道", text, EVID)
        self.assertEqual(v["verdict"], "engine_false_positive")
        self.assertEqual(v["containing_evidence_ids"], ["E-SRC-INT01-0034"])
        self.assertEqual(csi.attribution_mode({"handbook_rules": V8}), csi.ATTR_EVIDENCE)
        self.assertEqual(csi.attribution_mode({"handbook_rules": "v0.10.7"}), csi.ATTR_PROXIMITY)

    def test_true_misattribution_is_still_caught(self):
        text = "P07 說「未必需要使用習慣設定的功能」（E-SRC-INT01-0033）。"
        new = csi.quote_findings({"x": text}, EVID, attribution=csi.ATTR_EVIDENCE)
        self.assertEqual([x[0] for x in new], ["QUOTE_SOURCE_MISATTRIBUTED"])
        self.assertEqual(attribution_audit.verify_quote("未必需要使用習慣設定的功能", text, EVID)["verdict"],
                         "confirmed_misattribution")
        self.assertEqual(attribution_audit.verify_quote("不存在的話", "「不存在的話」（E-SRC-INT01-0033）", EVID)["verdict"],
                         "quote_not_in_evidence")

    def test_registry_keeps_history_and_resolves_only_verified_items(self):
        def item(eid):
            return {"code": "QUOTE_SOURCE_MISATTRIBUTED", "engine_issue_ids": [eid], "status": "unresolved",
                    "status_reason": "accepted by a person although the rule does not allow a waiver",
                    "current_integrity": None, "occurrences": 3}
        items = {"a": item("x1"), "b": item("x2")}
        audit = {"items": [{"issue_id": "x1", "status": "verified_engine_false_positive", "quote": "q",
                            "engine_cited": ["E1"], "verification": {}, "independent_recheck": {"rule": "r",
                                                                                               "finding_present": False},
                            "correction": {"corrected_source_evidence_ids": ["E2"]}, "history": [{"resolution": "open"}]},
                           {"issue_id": "x2", "status": "confirmed_misattribution_output_must_be_corrected"}]}
        issue_registry._apply_attribution(items, audit)
        self.assertEqual(items["a"]["status"], "resolved_verified")
        self.assertIn("historical reports", items["a"]["status_reason"])
        self.assertEqual(items["a"]["occurrences"], 3)  # the history stays
        self.assertEqual(items["b"]["status"], "unresolved")


# ----------------------------------------------------------------- authority table / codes
class TestCodes(unittest.TestCase):
    def test_every_v0108_code_is_graded(self):
        known = authority.known_codes()
        self.assertEqual([c for c in rules_v0108.ISSUE_CODES if c not in known], [])
        for c in rules_v0108.GATE_ITEM["G1"]:
            self.assertTrue(rules_v0107.gate_item("G1", c).startswith("G1-"))


# ----------------------------------------------------------------- run flow (subagent packets, test double)
def answer(folder, pk, n_urs=None):
    out = answer_v0107(folder, pk, n_urs=n_urs)
    task = pk["task"]
    if task == "structure_needs":
        out["limit_note"] = None
        offered_ids = pk["inputs"]["handbook_v0108"]["audit_every_evidence_id"]
        cites = {}
        for n in out["needs"]:
            for e in n["evidence_ids"]:
                cites.setdefault(e, []).append(n["need_id"])
        out["evidence_audit"] = [{"evidence_id": e, "status": "generates_new_ur" if e in cites else "context_only",
                                  "need_ids": cites.get(e, []), "reason": None if e in cites else "background only",
                                  "psychological_support_signal": False} for e in offered_ids]
        for d in out["ur_details"]:
            d["classification_rationale"] = {"experience_level": "test reason", "design_category": "test reason"}
            d["justification"] = "the cited excerpt states it"
    elif task == "assess_importance":
        for i, p in enumerate(out["proposals"]):
            p["candidate_score"] = 1 + i % 5  # the whole scale is allowed
            p["rubric_anchor"] = str(p["candidate_score"])
            p["unmet_consequences"] = {"functional": "the task fails", "operational": None, "psychological_support": None}
            p["frequency_note"] = None
    elif task == "translate_qfd":
        approved = {n["need_id"] for n in pk["inputs"]["approved_needs"]}
        if n_urs:  # relations for every approved UR: copy the column of the base UR (UR01..UR03)
            for r in out["requirements"]:
                base = {x["need_id"]: x for x in r["relations"]}
                r["relations"] = [dict(base[f"UR{(int(u[2:]) - 1) % 3 + 1:02d}"], need_id=u) for u in sorted(approved)]
                r["linked_need_ids"] = [x["need_id"] for x in r["relations"] if x["strength"]]
            ev = {n["need_id"]: n["evidence_ids"] for n in pk["inputs"]["approved_needs"]}
            pos = [(r["requirement_id"], x["need_id"]) for r in out["requirements"] for x in r["relations"] if x["strength"]]
            out["relation_notes"] = [{"requirement_id": d, "need_id": u, "reason": "synthetic", "evidence_ids": ev[u][:1]}
                                     for d, u in pos]
            out["coverage"] = [{"need_id": u, "status": "full",
                                "supporting_requirement_ids": sorted({d for d, x in pos if x == u}), "gap": None,
                                "disposition_proposal": None} for u in sorted(approved)]
            for d in out["dr_details"]:
                linked = [x for x in next(r for r in out["requirements"] if r["requirement_id"] == d["requirement_id"])
                          ["relations"] if x["strength"]]
                linked.sort(key=lambda x: -x["strength"])
                d["primary_need_ids"] = [linked[0]["need_id"]]
                d["secondary_need_ids"] = [x["need_id"] for x in linked[1:]]
        ev = {n["need_id"]: n["evidence_ids"] for n in pk["inputs"]["approved_needs"]}
        for d in out["dr_details"]:
            chain = sorted({e for u in d["primary_need_ids"] + d["secondary_need_ids"] for e in ev[u]})
            d.update(functional_objective="fo", principal_requirement="one testable requirement",
                     verification_criteria=["observable result"],
                     evidence_basis={"user_evidence_ids": chain[:1], "design_inference": None, "technical_assumptions": []})
        for nt in out["relation_notes"]:
            nt.update(ur_objective="o", dr_mechanism="m", strength_rationale="anchor fits")
    return out


class TestV0108Run(TmpCase):
    def _case(self):
        def unrated(files):
            for n in files["structured_needs.json"]:
                n["importance"] = None
        return self.variant(SYN[0], "syn_v0108", unrated)

    def _run_to_end(self, n_urs=None):
        folder = self._case()
        cfg = dict(read_json(SYN_CONFIG), handbook_rules=V8, config_id="TEST-V0108")
        case, run = self.mas(folder, config=cfg, backend=ClaudeCodeTaskBackend())
        packets = []

        def pump():
            for _ in range(30):
                st = run.advance()
                if st["status"] != "awaiting_agent":
                    return st
                for t in st["pending_tasks"]:
                    pk = read_json(t["packet_path"])
                    packets.append(pk)
                    Path(pk["output_path"]).write_text(json.dumps(answer(folder, pk, n_urs=n_urs), ensure_ascii=False),
                                                       encoding="utf-8")
            return run.state()
        st = pump()
        g1 = run.ctx.memory.get("human", case.case_id, "gate/G1/report", 1)
        req = run.requests()[0]
        self.assertEqual(req["gate_id"], "G2", [i["code"] for i in req["issues"]])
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
        return case, run, g1, packets

    def test_full_run_more_than_20_urs_and_consistent_exports(self):
        case, run, g1, packets = self._run_to_end(n_urs=26)
        self.assertNotIn("UR_LIMIT_EXCEEDED", {i["code"] for i in g1["issues"]})
        self.assertEqual(g1["summary"]["ur_limit_policy"]["policy_id"], limit_policy.NO_LIMIT)
        self.assertEqual(g1["summary"]["evidence_coverage"]["used_by_active_urs"], 3)
        self.assertEqual(run.state()["status"], "completed")
        self.assertTrue(all("+r0108" in p["prompt_version"] for p in packets if p["task"] != "context_analysis"))
        g4 = run.ctx.memory.get("human", case.case_id, "gate/G4/report")
        self.assertEqual(g4["summary"]["calc_verification"]["status"], "verified")
        self.assertIn("robustness", g4["summary"])
        from openpyxl import load_workbook
        from smpf_mas.exports.runner import export_run
        res = export_run(run.run_dir)
        self.assertEqual(res["status"], "FINAL")
        self.assertEqual(res["export_check"]["status"], "pass", res["export_check"])
        chk = {c["id"]: c["result"] for c in read_json(res["export_check"]["path"])["checks"]}
        for cid in ("XLSX_ALL_URS", "XLSX_V0108_SHEETS", "XLSX_VALIDITY_ROW", "PDF_V0108_PAGE", "PDF_XLSX_SAME_REVISION"):
            self.assertEqual(chk[cid], "pass", cid)
        wb = load_workbook(res["xlsx"], read_only=True)
        urs = [r[0] for r in wb["使用者需求UR"].iter_rows(min_row=2, max_col=1, values_only=True) if r and r[0]]
        self.assertEqual(len([u for u in urs if str(u).startswith("UR")]), 26)
        self.assertEqual(len([r for r in wb["UR分類理由"].iter_rows(min_row=2, values_only=True) if r[0]]), 26)
        import pymupdf
        text = "".join(pg.get_text() for pg in pymupdf.open(res["pdf"]))
        for u in ("UR01", "UR20", "UR21", "UR26"):
            self.assertIn(u, text)

    def test_g1_semantic_qc_sees_every_audited_excerpt(self):
        # the reviewer checks each evidence_audit status against its excerpt, so context-only items go in too
        def background_item(files):
            files["structured_needs.json"] = [dict(n, importance=None) for n in files["structured_needs.json"]]
            files["evidence.json"].append(dict(files["evidence.json"][0], evidence_id="E099",
                                               deidentified_excerpt="使用者描述目前的設備型號（背景）。",
                                               source_locator="SYNTHETIC:synthetic_01:line_99"))
        folder = self.variant(SYN[0], "syn_v0108_bg", background_item)
        cfg = dict(read_json(SYN_CONFIG), handbook_rules=V8, config_id="TEST-V0108", semantic_qc=True)
        case, run = self.mas(folder, config=cfg, backend=ClaudeCodeTaskBackend())
        audited, qc1 = None, None
        for _ in range(10):
            st = run.advance()
            pks = [read_json(t["packet_path"]) for t in st.get("pending_tasks") or []]
            qc1 = next((p for p in pks if p["task"] == "semantic_qc"), None)
            if qc1 or st["status"] != "awaiting_agent":
                break
            for pk in pks:
                if pk["task"] == "structure_needs":
                    audited = set(pk["inputs"]["handbook_v0108"]["audit_every_evidence_id"])
                Path(pk["output_path"]).write_text(json.dumps(answer(folder, pk), ensure_ascii=False), encoding="utf-8")
        self.assertIsNotNone(qc1)
        self.assertEqual(qc1["inputs"]["gate_id"], "G1")
        cited = {e for n in qc1["inputs"]["stage_output"]["needs"] for e in n["evidence_ids"]}
        self.assertEqual(audited - cited, {"E099"})  # the context-only item
        self.assertEqual({e["evidence_id"] for e in qc1["inputs"]["evidence"]}, audited)

    def test_cross_gate_invalidation_and_historical_validity(self):
        case, run, _, _ = self._run_to_end()
        self.assertEqual(run.state()["status"], "completed")
        view = run.ctx.memory.view("dependency_tracker")
        self.assertEqual([r["state"] for r in dependency.gate_validity(view)], ["current"] * 4)
        ap = run.ctx.memory.get("human", case.case_id, "approved/G2")
        self.assertIn("dependency_fingerprints", ap)
        # an approved input changes after the approvals: k of UR01 becomes 5
        hv = run.ctx.memory.view("human")
        recs = list(hv.get("human/importance"))
        old_g2 = hv.latest_version("approved/G2")
        hv.put("human/importance", recs + [dict(next(r for r in recs if r["need_id"] == "UR01"), score=5)])
        rows = {r["gate"]: r for r in dependency.gate_validity(view)}
        self.assertEqual(rows["G1"]["state"], "current")
        self.assertEqual((rows["G2"]["state"], rows["G2"]["changed"]), ("stale", ["k"]))
        self.assertTrue(rows["G2"]["historical_passed"])  # history kept next to the current validity
        self.assertIn("h", rows["G2"]["recompute"])
        self.assertEqual((rows["G3"]["state"], rows["G4"]["state"]), ("invalid_dependency", "invalid_dependency"))
        from smpf_mas import integrity
        ic = integrity.current_integrity(hv, read_json(run.run_dir / "run.json"))
        self.assertIn("IC_GATE_STALE", {f["code"] for f in ic["findings"]})
        fin = dependency.final_status(hv, ic)
        self.assertFalse(fin["final_eligible"])
        # the engine supersedes G2-G4 (history kept), recomputes and re-validates at the same gate
        st = run.advance()
        self.assertEqual(run.ctx.memory.get("human", case.case_id, "approved/G2", old_g2)["active_requirement_ids"],
                         ap["active_requirement_ids"])  # the historical approval is still readable
        events = [json.loads(x) for x in (run.run_dir / "execution_log.jsonl").read_text(encoding="utf-8").splitlines()]
        inv = [e for e in events if e.get("event_type") == "dependency_invalidated"]
        self.assertEqual(len(inv), 1)
        self.assertEqual(inv[0]["details"]["changed"], ["k"])
        # G4 needs the design team to re-confirm the method on the recomputed ranking
        req = run.requests()[0]
        self.assertEqual(req["gate_id"], "G4")
        self.assertIn("METHOD_DECISION_STALE", {i["code"] for i in req["issues"] if i["resolution"] == "open"})
        calc2 = run.ctx.memory.get("human", case.case_id, "stage2/qfd_calc")
        self.assertEqual(next(r["score"] for r in calc2["importance_used"] if r["need_id"] == "UR01"), 5)
        run.submit_decision({"request_id": req["request_id"], "decision": "provide_input", "reviewer_id": "t1",
                             "reviewer_role": "synthetic_test_reviewer", "rationale": "re-confirmed", "channel": "test",
                             "payload": {"method_decision": test_decision(case, "multiplicative_step12",
                                                                          decision_version="2")}})
        review_until_blocked(run, case, max_rounds=5)
        self.assertEqual(run.state()["status"], "completed")
        self.assertEqual([r["state"] for r in dependency.gate_validity(view)], ["current"] * 4)

    def test_simulated_soc_is_never_formal_and_export_says_so(self):
        case, run, _, _ = self._run_to_end()
        hv = run.ctx.memory.view("human")
        soc_ref = {"key": "stage3/soc", "version": hv.latest_version("stage3/soc")}
        hv.put(soc_review.KEY, {"soc_ref": soc_ref, "records": [
            {"requirement_id": "DR01", "dimension": "meaningfulness", "rating": 4,
             "rationale": "SIMULATED placeholder", "evidence_ids": []}]})
        from smpf_mas.exports.runner import export_run
        res = export_run(run.run_dir, draft=True)
        self.assertEqual(res["status"], "DRAFT")
        chk = {c["id"]: c["result"] for c in read_json(res["export_check"]["path"])["checks"]}
        self.assertEqual(chk["PDF_SIMULATED_EVERY_PAGE"], "pass")
        self.assertEqual(chk["XLSX_SIMULATED_LABEL"], "pass")
        from openpyxl import load_workbook
        rd = {r[0]: r[1] for r in load_workbook(res["xlsx"], read_only=True)["說明"].iter_rows(
            min_row=1, max_row=80, max_col=2, values_only=True) if r and r[0]}
        self.assertIn("非正式最終結果", rd)

    def test_condition_a_runs_v0108_with_verification_and_robustness(self):
        """Engine 0.10.1: A under v0.10.8 answers the same v0.10.8 packets as B (evidence audit, consequence-based k,
        translation chain) and stores the same Step 12-13 independent verification and robustness analysis."""
        from smpf_mas.baseline import BaselineRun
        from smpf_mas.cases import load_case
        folder = self._case()
        cfg = dict(read_json(SYN_CONFIG), handbook_rules=V8, config_id="TEST-V0108", sensitivity_alphas=[0, 0.5, 1])
        run = BaselineRun.create(load_case(folder), ClaudeCodeTaskBackend(), cfg, self.runs)
        self.assertEqual(run.steps[-1], "stage4_checks")
        packets = []
        for _ in range(12):
            res = run.advance()
            if res["status"] != "awaiting_agent":
                break
            for t in res["pending_agent_tasks"]:
                pk = read_json(t["packet_path"])
                packets.append(pk)
                Path(pk["output_path"]).write_text(json.dumps(answer(folder, pk), ensure_ascii=False), encoding="utf-8")
        self.assertEqual(res["status"], "completed", res)
        needs_pk = next(pk for pk in packets if pk["task"] == "structure_needs")
        self.assertIn("handbook_v0108", needs_pk["inputs"])
        self.assertIsNone(needs_pk["inputs"]["handbook_v0108"]["ur_limit"])
        imp_pk = next(pk for pk in packets if pk["task"] == "assess_importance")
        self.assertIn("consequence_dimensions", imp_pk["inputs"])
        self.assertTrue(any("+r0108" in pk["prompt_version"] for pk in packets))
        mem, cid = run.ctx.memory, run.ctx.case_id
        self.assertIn("evidence_audit", mem.get("human", cid, "stage1/needs"))
        ver = mem.get("human", cid, "stage4/calc_verification")
        self.assertEqual(ver["status"], "verified")
        rob = mem.get("human", cid, "stage4/robustness")
        self.assertIsNotNone(rob)
        self.assertEqual(rob["prioritization_ref"], ver["prioritization_ref"])
        # same packet contract as B for the shared tasks: prompt label family and output schema per task
        from smpf_mas.evaluation.fairness import prompt_family
        for pk in packets:
            pv_b = compose_prompt({"assess_importance": "need_structurer", "context_analysis": "context_analyst",
                                   "structure_needs": "need_structurer", "translate_qfd": "qfd_translator",
                                   "evaluate_soc": "soc_evaluator"}[pk["task"]], pk["task"], V8)[1]
            self.assertEqual(prompt_family(pk["prompt_version"]), prompt_family(pv_b), pk["task"])
            self.assertEqual(pk["output_schema"], llm_output_schema(pk["task"], V8), pk["task"])

    def test_condition_a_verification_mismatch_fails_the_run(self):
        from smpf_mas import verify_calc as vc
        from smpf_mas.baseline import BaselineRun
        from smpf_mas.cases import load_case
        folder = self._case()
        cfg = dict(read_json(SYN_CONFIG), handbook_rules=V8, config_id="TEST-V0108")
        run = BaselineRun.create(load_case(folder), ClaudeCodeTaskBackend(), cfg, self.runs)
        real = vc.verify
        vc.verify = lambda *a, **k: dict(real(*a, **k), status="mismatch", mismatches=[{"x": 1}])
        try:
            for _ in range(12):
                res = run.advance()
                if res["status"] != "awaiting_agent":
                    break
                for t in res["pending_agent_tasks"]:
                    pk = read_json(t["packet_path"])
                    Path(pk["output_path"]).write_text(json.dumps(answer(folder, pk), ensure_ascii=False), encoding="utf-8")
        finally:
            vc.verify = real
        self.assertEqual(res["status"], "failed")
        self.assertEqual(res["failed_stage"], "stage4")


if __name__ == "__main__":
    unittest.main()
