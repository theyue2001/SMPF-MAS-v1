"""Engine 0.8.0 CSI-0.1 P1 (RD-CSI-20261118): evidence alignment, requirement translation and assessment quality.
Deterministic facts only; semantic judgements stay with the agents, the semantic QC and the researcher."""
import unittest

from smpf_mas import calc, csi, rules_v0107

from tests.test_csi_p0 import CSIFlow
from tests.test_rules_v0107 import g2_env, need, req


class TestEvidenceChain(unittest.TestCase):
    def test_relation_reason_must_carry_the_urs_own_evidence(self):
        env, needs = g2_env()
        env["relation_notes"][0]["evidence_ids"] = ["E9"]          # DR01|UR01 reason cites nothing of UR01
        f = csi.relation_ur_evidence_findings(env, needs, {"DR01", "DR02", "DR03"})
        self.assertEqual([(x[0], x[1]) for x in f], [("RELATION_EVIDENCE_NOT_FROM_UR", "DR01|UR01")])
        env, needs = g2_env()
        self.assertEqual(csi.relation_ur_evidence_findings(env, needs, {"DR01", "DR02", "DR03"}), [])


class TestDRQuality(unittest.TestCase):
    def env(self):
        env, needs = g2_env()
        for d in env["dr_details"]:
            d.update(dr_type="design_solution", depends_on=[], design_assumptions=[])
        return env, needs

    def codes(self, env, needs):
        return {(x[0], x[2]): x for x in csi.dr_quality_findings(env, {"DR01", "DR02", "DR03"}, set(needs))}

    def test_dr_type_required(self):
        env, needs = self.env()
        env["dr_details"][1].pop("dr_type")
        got = self.codes(env, needs)
        self.assertEqual(got[("DR_TYPE_MISSING", "DR02")][1], "return")

    def test_invented_specification_value(self):
        env, needs = self.env()
        env["dr_details"][0]["specification_items"] = [
            {"item": "提醒間隔", "value": "15 分鐘", "source": "design_derivation", "status": "candidate", "evidence_ids": []},
            {"item": "靜音時段", "value": "22:00", "source": "design_derivation", "status": "candidate", "evidence_ids": [],
             "basis": "使用者睡前情境（設計推導）"},
            {"item": "字級", "value": None, "source": "design_team_decision", "status": "candidate", "evidence_ids": []}]
        got = self.codes(env, needs)
        hits = [k for k in got if k[0] == "SPEC_VALUE_WITHOUT_BASIS"]
        self.assertEqual(hits, [("SPEC_VALUE_WITHOUT_BASIS", "DR01")])         # only the value with no basis
        self.assertIn("15 分鐘", got[hits[0]][3])
        self.assertTrue(got[hits[0]][4])                                       # a person may record it as an assumption

    def test_redundant_and_non_primary_drs_are_recorded(self):
        env, needs = self.env()
        got = self.codes(env, needs)
        self.assertIn(("DR_RELATION_PROFILE_DUPLICATE", "DR02~DR03"), got)    # identical positive profiles
        self.assertEqual(got[("DR_RELATION_PROFILE_DUPLICATE", "DR02~DR03")][1], "info")
        env["requirements"][2] = req("DR03", {"UR01": 3, "UR02": 1}, ("E1",))
        got = self.codes(env, needs)
        self.assertEqual(got[("DR_NO_PRIMARY_RESPONSE", "DR03")][1], "info")  # a proposed solution, not a primary answer


class TestImportance(unittest.TestCase):
    def test_anchor_must_match_the_score(self):
        p = [{"need_id": "UR01", "candidate_score": 4, "rubric_anchor": "3"},
             {"need_id": "UR02", "candidate_score": 3, "rubric_anchor": "3"},
             {"need_id": "UR03", "candidate_score": None, "rubric_anchor": None, "status": "abstain"}]
        self.assertEqual([(x[0], x[1]) for x in csi.importance_findings(p, {})],
                         [("IMPORTANCE_ANCHOR_MISMATCH", "UR01")])

    def test_merged_ur_needs_a_new_assessment(self):
        p = [{"need_id": "UR01", "candidate_score": 4, "rubric_anchor": "4", "needs_version": 2},
             {"need_id": "UR02", "candidate_score": 2, "rubric_anchor": "2", "needs_version": 3}]
        f = csi.importance_findings(p, {"UR01": 3, "UR02": 3})
        self.assertEqual([(x[0], x[1]) for x in f], [("IMPORTANCE_STALE_AFTER_MERGE", "UR01")])
        self.assertIn("never the maximum, mean or sum", f[0][2])


class TestScaleAndNull(unittest.TestCase):
    """P1-6: 0/1/3/5/7/9 only, unassessed is not 0, negative effects stay out of the main matrix."""
    def test_unassessed_is_not_zero(self):
        n = [need("UR01"), need("UR02")]
        r = [req("DR01", {"UR01": 9, "UR02": None}), req("DR02", {"UR01": 1, "UR02": 0})]
        out = calc.compute_qfd(n, r, [{"need_id": "UR01", "score": 3}, {"need_id": "UR02", "score": 2}], [])
        self.assertEqual(out["status"], "relations_incomplete")
        self.assertIsNone(out["h"])                                            # nothing computed from a blank cell

    def test_negative_effect_never_enters_the_matrix(self):
        env, needs = g2_env()
        env["requirements"][1]["relations"][0]["direction"] = "negative"
        f = rules_v0107.g2_findings(env, needs, {"DR01", "DR02", "DR03"}, set())
        self.assertIn("NEGATIVE_IN_MAIN_MATRIX", {x[0] for x in f})

    def test_csi_codes_sit_under_the_existing_major_items(self):
        for code in csi.ISSUE_CODES:
            for gate in ("G1", "G2"):
                item = rules_v0107.gate_item(gate, code)
                self.assertIn(item, {i for i, _ in rules_v0107.GATE_ITEMS[gate]})
        self.assertEqual(rules_v0107.gate_item("G2", "DR_REFERENCE_INVALID"), "G2-02")
        self.assertEqual(rules_v0107.gate_item("G2", "COVERAGE_RECHECK_REQUIRED"), "G2-03")
        self.assertEqual(rules_v0107.gate_item("G2", "IMPORTANCE_STALE_AFTER_MERGE"), "G2-01")
        self.assertEqual(len(rules_v0107.GATE_ITEMS["G1"]), 4)
        self.assertEqual(len(rules_v0107.GATE_ITEMS["G2"]), 5)


class TestSOCRecords(unittest.TestCase):
    def env(self):
        a = {"requirement_id": "DR01", "ratings": {"comprehensibility": 5, "manageability": 4, "meaningfulness": None},
             "status": "abstain"}
        rats = [{"requirement_id": "DR01", "dimension": d, "mechanism": "m", "basis": "participant_statement",
                 "evidence_ids": ["E1"], "rationale": "r"} for d in ("comprehensibility", "manageability")]
        diag = [{"requirement_id": "DR01", "dimensions": ["meaningfulness"], "reason": "inadequate_reasoning",
                 "missing": "goal link", "note": None}]
        return {"assessments": [a], "dimension_rationales": rats, "abstain_diagnoses": diag}

    def test_complete_records_pass(self):
        self.assertEqual(csi.soc_findings(self.env(), {"DR01"}), [])

    def test_missing_mechanism_or_diagnosis(self):
        env = self.env()
        env["dimension_rationales"][0]["mechanism"] = ""
        env["abstain_diagnoses"] = []
        self.assertEqual({x[0] for x in csi.soc_findings(env, {"DR01"})},
                         {"SOC_RATIONALE_INCOMPLETE", "SOC_ABSTAIN_DIAGNOSIS_MISSING"})
        env = self.env()
        env["dimension_rationales"][1]["basis"] = "sounds_supportive"          # not a basis
        self.assertEqual([x[0] for x in csi.soc_findings(env, {"DR01"})], ["SOC_RATIONALE_INCOMPLETE"])
        self.assertEqual(csi.abstain_summary(self.env(), "DR01")[0]["reason"], "inadequate_reasoning")


class TestCSIRunP1(CSIFlow):
    def test_g2_returns_missing_dr_type_and_routes_k_anchor_errors_to_the_person(self):
        def mutate(task, out, pk):
            if task == "translate_qfd":
                out["dr_details"][1].pop("dr_type")
            if task == "assess_importance":
                out["proposals"][0]["rubric_anchor"] = "5"                    # score 3 with anchor 5
        self.mutate = mutate
        case, run, folder = self.start(max_domain_retries=0)
        for _ in range(4):
            st = self._drain(run, folder)
            req = run.requests()[0] if st["status"] == "awaiting_human" else None
            if req is None or req["gate_id"] != "G1":
                break
            self.decide(run, "accept")
        g2 = self.report(run, case, "G2", 1)
        by = {i["code"]: i for i in g2["issues"]}
        self.assertEqual((by["DR_TYPE_MISSING"]["severity"], by["DR_TYPE_MISSING"]["subject"]), ("return", "DR02"))
        mism = by["IMPORTANCE_ANCHOR_MISMATCH"]
        self.assertEqual((mism["severity"], mism["waivable"], mism["requires_input"]),
                         ("escalate", False, "importance_review"))
        items = {x["item_id"]: x for x in g2["summary"]["gate_items"]}
        self.assertEqual(items["G2-02"]["status"], "open")
        self.assertIn("IMPORTANCE_ANCHOR_MISMATCH", items["G2-01"]["open_codes"])
        run.close()


if __name__ == "__main__":
    unittest.main()
