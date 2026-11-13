"""G1–G4 hard checks, abstention, human review and same-gate revalidation."""
import unittest

from smpf_mas.agents.backends import NullBackend
from smpf_mas.reviewer import review_until_blocked
from smpf_mas.views import current_approval
from smpf_mas.workflow import DecisionError

from tests.helpers import SYN, TmpCase, decide, log_events, open_codes, test_decision


def set_relations(files, dr_id, mapping):
    for dr in files["qfd_requirements.json"]:
        if dr["requirement_id"] == dr_id:
            for rel in dr["relations"]:
                if rel["need_id"] in mapping:
                    rel["strength"] = mapping[rel["need_id"]]


class TestG1(TmpCase):
    def test_hallucinated_evidence_blocks(self):
        def edit(f):
            f["structured_needs.json"][0]["evidence_ids"] = ["E999"]
        case, run = self.mas(self.variant(SYN[0], "halluc", edit))
        run.advance()
        self.assertEqual(run.state()["phase"], "G1")
        self.assertIn("EVIDENCE_NOT_FOUND", open_codes(run))
        issue = next(i for i in run.requests()[0]["issues"] if i["code"] == "EVIDENCE_NOT_FOUND")
        self.assertFalse(issue["waivable"])
        # 'accept' only waives waivable issues; the hallucinated source still blocks G1
        decide(run, "accept")
        run.advance()
        self.assertEqual(run.state()["phase"], "G1")
        self.assertEqual(open_codes(run), {"EVIDENCE_NOT_FOUND"})
        self.assertNotIn("accept", run.requests()[0]["allowed_decisions"])
        self.assertIsNone(run.ctx.memory.get("human", case.case_id, "approved/G1"))

    def test_unauthorized_evidence_is_excluded_and_blocks_its_need(self):
        def edit(f):
            f["evidence.json"][2]["consent_status"] = "unverified"
        case, run = self.mas(self.variant(SYN[0], "unauth", edit))
        run.advance()
        ctx_out = run.ctx.memory.get("human", case.case_id, "stage1/context_analysis")
        self.assertEqual([x["evidence_id"] for x in ctx_out["excluded_evidence"]], ["E003"])
        self.assertIn("EVIDENCE_NOT_AUTHORIZED", open_codes(run))
        # human excludes the unsupported UR; G1 revalidates; remaining waivable item accepted
        decide(run, "explicitly_not_evaluate", subjects=["UR03"])
        run.advance()
        self.assertEqual(open_codes(run), {"DEDUP_REVIEW_NOT_DOCUMENTED"})
        decide(run, "accept")
        run.advance()
        ap = run.ctx.memory.get("human", case.case_id, "approved/G1")
        self.assertEqual(ap["approved_need_ids"], ["UR01", "UR02"])
        self.assertEqual(run.state()["gate_attempts"]["G1"], 3)

    def test_agent_self_approval_returns_then_escalates(self):
        case, run = self.mas(SYN[0], provenance="human_authored")  # fixture statuses kept as 'approved'
        run.advance()
        st = run.state()
        self.assertEqual(st["domain_retries"]["G1"], 2)
        self.assertEqual(st["stage_attempts"]["stage1"], 3)
        self.assertIn("AGENT_SELF_APPROVAL", open_codes(run))
        self.assertEqual(len(log_events(run, "return_to_domain_agent")), 2)

    def test_no_backend_means_abstain_not_fabrication(self):
        case, run = self.mas(SYN[0], backend=NullBackend())
        run.advance()
        needs = run.ctx.memory.get("human", case.case_id, "stage1/needs")
        self.assertEqual(needs["needs"], [])
        self.assertEqual(needs["status"], "abstain")
        self.assertIn("NO_NEEDS", open_codes(run))

    def test_request_revision_reruns_stage_then_same_gate(self):
        case, run = self.mas(SYN[0])
        run.advance()
        decide(run, "request_revision")
        run.advance()
        st = run.state()
        self.assertEqual(st["stage_attempts"]["stage1"], 2)
        self.assertEqual(st["gate_attempts"]["G1"], 2)
        self.assertEqual(st["phase"], "G1")

    def test_disallowed_decision_rejected(self):
        def edit(f):
            f["structured_needs.json"][0]["evidence_ids"] = ["E999"]
        case, run = self.mas(self.variant(SYN[0], "halluc2", edit))
        run.advance()
        self.assertNotIn("provide_input", run.requests()[0]["allowed_decisions"])
        with self.assertRaises(DecisionError):
            decide(run, "provide_input", payload={"importance_records": []})
        with self.assertRaises(DecisionError):  # subject not in the request
            decide(run, "explicitly_not_evaluate", subjects=["UR77"])


class TestG2(TmpCase):
    def test_missing_relation_is_not_zero(self):
        case, run = self.mas(self.variant(SYN[0], "norel", lambda f: set_relations(f, "DR01", {"UR03": None})))
        review_until_blocked(run, case)
        self.assertEqual(run.state()["phase"], "G2")
        self.assertIn("RELATION_NOT_EVALUATED", open_codes(run))
        calc = run.ctx.memory.get("human", case.case_id, "stage2/qfd_calc")
        self.assertEqual(calc["status"], "relations_incomplete")
        self.assertIsNone(calc["q"])

    def test_missing_importance_needs_human_input_then_revalidates(self):
        def edit(f):
            f["structured_needs.json"][2]["importance"] = None
        case, run = self.mas(self.variant(SYN[0], "nok", edit))
        review_until_blocked(run, case)
        self.assertIn("IMPORTANCE_MISSING", open_codes(run))
        self.assertIn("provide_input", run.requests()[0]["allowed_decisions"])
        decide(run, "provide_input", payload={"importance_records": [
            {"need_id": "UR03", "score": 3, "source_or_protocol": "synthetic test entry"}]})
        run.advance()
        st = run.state()
        self.assertEqual(st["gate_attempts"]["G2"], 2)
        self.assertNotEqual(st["phase"], "G2")
        reval = [e for e in log_events(run, "gate_revalidation") if e["gate_id"] == "G2"]
        self.assertEqual(len(reval), 1)
        calc = run.ctx.memory.get("human", case.case_id, "stage2/qfd_calc")
        self.assertEqual(calc["h"], {"DR01": 39, "DR02": 44, "DR03": 31})
        used = {r["need_id"]: r["provenance"] for r in calc["importance_used"]}
        self.assertEqual(used["UR03"], "human_entry")

    def test_importance_cannot_be_invalid(self):
        def edit(f):
            f["structured_needs.json"][2]["importance"] = None
        case, run = self.mas(self.variant(SYN[0], "nok2", edit))
        review_until_blocked(run, case)
        with self.assertRaises(DecisionError):
            decide(run, "provide_input", payload={"importance_records": [
                {"need_id": "UR03", "score": 6, "source_or_protocol": "x"}]})

    def test_minmax_undefined_stops(self):
        def edit(f):
            for dr in ("DR01", "DR02", "DR03"):
                set_relations(f, dr, {"UR01": 1, "UR02": 1, "UR03": 1})
                for d in f["qfd_requirements.json"]:
                    if d["requirement_id"] == dr:
                        d["linked_need_ids"] = ["UR01", "UR02", "UR03"]
                        for rel in d["relations"]:
                            rel["direction"] = "positive"
        case, run = self.mas(self.variant(SYN[0], "flat", edit))
        review_until_blocked(run, case)
        self.assertIn("MINMAX_UNDEFINED", open_codes(run))
        calc = run.ctx.memory.get("human", case.case_id, "stage2/qfd_calc")
        self.assertEqual(calc["status"], "minmax_undefined")
        self.assertIsNone(calc["q"])
        self.assertNotIn("accept", run.requests()[0]["allowed_decisions"])

    def test_excluding_a_dr_changes_the_active_minmax_set(self):
        case, run = self.mas(self.variant(SYN[0], "excl", lambda f: set_relations(f, "DR03", {"UR01": None})))
        review_until_blocked(run, case)
        self.assertIn("RELATION_NOT_EVALUATED", open_codes(run))
        decide(run, "explicitly_not_evaluate", subjects=["DR03"])
        review_until_blocked(run, case)
        calc = run.ctx.memory.get("human", case.case_id, "stage2/qfd_calc")
        self.assertEqual(calc["active_requirement_ids"], ["DR01", "DR02"])
        self.assertEqual(calc["q"], {"DR01": 0.0, "DR02": 1.0})  # Min–Max over the active set only
        pri = run.ctx.memory.get("human", case.case_id, "stage4/prioritization")
        self.assertEqual([r["requirement_id"] for r in pri["requirements"]], ["DR01", "DR02"])

    def test_negative_relation_is_reviewed(self):
        def edit(f):
            for d in f["qfd_requirements.json"]:
                if d["requirement_id"] == "DR01":
                    d["relations"][1]["direction"] = "negative"
        case, run = self.mas(self.variant(SYN[0], "neg", edit))
        review_until_blocked(run, case)
        trail_codes = [e["details"]["issue_codes"] for e in log_events(run, "escalate_to_human")]
        self.assertTrue(any("NEGATIVE_RELATION_REVIEW" in c for c in trail_codes))


class TestG3G4(TmpCase):
    def test_soc_abstain_never_filled(self):
        def edit(f):
            f["soc_assessments.json"][1]["ratings"]["meaningfulness"] = None
            f["soc_assessments.json"][1]["status"] = "abstain"
        case, run = self.mas(self.variant(SYN[0], "socab", edit))
        review_until_blocked(run, case)
        self.assertEqual(run.state()["phase"], "G3")
        self.assertIn("SOC_ABSTAIN", open_codes(run))
        calc = run.ctx.memory.get("human", case.case_id, "stage3/soc_calc")
        self.assertEqual(calc["status"], "ratings_incomplete")
        self.assertIsNone(calc["s"])
        decide(run, "explicitly_not_evaluate", subjects=["DR02"])
        run.advance()
        # RD-G3EXCL-20261113: the exclusion is carried into G2 and G2 is re-checked; DR02 leaves the effective set
        self.assertNotIn("SOC_EXCLUDED_REQUIRES_G2_REVISION", open_codes(run))
        self.assertNotIn("SOC_ABSTAIN", open_codes(run))
        v = run.ctx.memory.view("human")
        self.assertNotIn("DR02", current_approval(v, "G2")["active_requirement_ids"])
        self.assertEqual(run.state()["phase"], "G4")  # G2 re-checked, G3 re-checked on the same SOC output, no agent re-run
        review_until_blocked(run, case, method_decision=test_decision(case))
        self.assertEqual(run.state()["status"], "completed")
        pri = run.ctx.memory.get("human", case.case_id, "stage4/prioritization")
        self.assertNotIn("DR02", [r["requirement_id"] for r in pri["requirements"]])
        self.assertNotIn("DR02", run.ctx.memory.get("human", case.case_id, "stage4/final_selection")["ordered_requirement_ids"])
        self.assertIn(("SOC_FOR_EXCLUDED_DR_IGNORED", "DR02"),
                      {(i["code"], i["subject"]) for i in v.get("gate/G3/report")["issues"]})

    def test_weights_must_be_approved_and_valid(self):
        case, run = self.mas(SYN[0])
        review_until_blocked(run, case, max_rounds=1)  # only G1
        run.advance()
        self.assertIn("SOC_WEIGHTS_NOT_APPROVED", open_codes(run))
        bad = {"weights": {"comprehensibility": 0.5, "manageability": 0.5, "meaningfulness": 0.5},
               "decision_id": "X", "approved_by_role": "r", "approved_at": "t", "provenance": "human_entry"}
        with self.assertRaises(DecisionError):
            decide(run, "provide_input", payload={"soc_weights_approval": bad})

    def test_no_final_method_without_human_decision(self):
        case, run = self.mas(SYN[0])
        review_until_blocked(run, case)
        st = run.state()
        self.assertEqual((st["phase"], st["status"]), ("G4", "awaiting_human"))
        self.assertEqual(open_codes(run), {"METHOD_SELECTION_REQUIRED"})
        pri = run.ctx.memory.get("human", case.case_id, "stage4/prioritization")
        self.assertIsNone(pri["final_method"])
        for row in pri["requirements"]:
            for k in ("qfd_only_rank", "multiplicative_rank", "weighted_additive_rank"):
                self.assertIn(k, row)
        self.assertIsNone(run.ctx.memory.get("human", case.case_id, "stage4/final_selection"))

    def test_qfd_only_or_incomplete_decisions_rejected(self):
        case, run = self.mas(SYN[0])
        review_until_blocked(run, case)
        for bad in (test_decision(case, method="qfd_only"),
                    {k: v for k, v in test_decision(case).items() if k != "design_goal"},
                    test_decision(case, approved_by_role="")):
            with self.assertRaises(DecisionError):
                decide(run, "provide_input", payload={"method_decision": bad})
        self.assertEqual(run.state()["status"], "awaiting_human")

    def test_decision_weights_must_match_approved_weights(self):
        case, run = self.mas(SYN[0])
        review_until_blocked(run, case)
        decide(run, "provide_input", payload={"method_decision": test_decision(
            case, integration_weights={"alpha": 0.7, "beta": 0.3})})
        run.advance()
        self.assertIn("METHOD_DECISION_WEIGHTS_MISMATCH", open_codes(run))
        self.assertNotEqual(run.state()["status"], "completed")


if __name__ == "__main__":
    unittest.main()
