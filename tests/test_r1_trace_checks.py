"""Round-1 test review (2026-11-13), Priorities 3–4: deterministic evidence-traceability checks.

smpf_mas/trace_checks.py reports structural facts only (IDs, no thresholds, no LLM). In a gate the
severity comes from the run config `trace_check_severity`; default `info` keeps every existing gate
decision unchanged, `escalate` routes the finding to a person (waivable) and the run returns to the
same gate after the decision.
"""
import unittest

from smpf_mas import trace_checks as tc
from smpf_mas.reviewer import review_until_blocked
from smpf_mas.util import ROOT
from smpf_mas.workflow import validate_config

from tests.helpers import TmpCase, decide, open_codes

LIBRARY_DIR = ROOT / "tests" / "fixtures" / "g34" / "g34_library"

NEEDS = [{"need_id": "UR01", "evidence_ids": ["E1", "E2"]}, {"need_id": "UR02", "evidence_ids": ["E3"]},
         {"need_id": "UR03", "evidence_ids": ["E4"]}]


def dr(rid, text, linked, ev):
    return {"requirement_id": rid, "requirement_text": text, "linked_need_ids": linked, "evidence_ids": ev}


class TestTraceCheckFunctions(unittest.TestCase):
    def rel(self, cells):
        out = {(n["need_id"], d): 0 for n in NEEDS for d in ("DR01", "DR02")}
        out.update(cells)
        return out

    def test_reference_to_excluded_or_unknown_id_is_reported_and_cjk_adjacent_ids_are_found(self):
        reqs = [dr("DR01", "依DR14的檢核；語氣依 DR02 設定（DR01 自身）", ["UR01"], ["E1"]),
                dr("DR02", "見UR09與DR01", ["UR02"], ["E3"])]
        f = tc.requirement_findings(NEEDS, reqs, self.rel({("UR01", "DR01"): 9, ("UR02", "DR02"): 3,
                                                           ("UR03", "DR01"): 1}), excluded_ids={"DR14"})
        refs = {(x["subject"], x["message"]) for x in f if x["code"] == "TRACE_TEXT_REFERENCES_INACTIVE_ID"}
        self.assertEqual({s for s, _ in refs}, {"DR01", "DR02"})
        msg = dict(refs)
        self.assertIn("DR14 (excluded)", msg["DR01"])
        self.assertNotIn("DR02 (", msg["DR01"])            # an active DR is a traceable dependency
        self.assertIn("UR09 (not in this case)", msg["DR02"])
        self.assertTrue(all(x["review_state"] == "requires_review" for x in f))

    def test_dr_evidence_outside_linked_urs(self):
        reqs = [dr("DR01", "x", ["UR01"], ["E1", "E4"]), dr("DR02", "y", ["UR02"], ["E3"])]
        f = tc.requirement_findings(NEEDS, reqs, self.rel({("UR01", "DR01"): 9, ("UR02", "DR02"): 3,
                                                           ("UR03", "DR02"): 1}))
        hit = [x for x in f if x["code"] == "TRACE_DR_EVIDENCE_NOT_FROM_LINKED_UR"]
        self.assertEqual([(x["subject"], x["evidence_ids"]) for x in hit], [("DR01", ["E4"])])

    def test_ur_with_only_zero_relations_is_not_addressed_but_missing_is_not_zero(self):
        reqs = [dr("DR01", "x", ["UR01"], ["E1"]), dr("DR02", "y", ["UR02"], ["E3"])]
        f = tc.requirement_findings(NEEDS, reqs, self.rel({("UR01", "DR01"): 9, ("UR02", "DR02"): 3}))
        self.assertEqual([x["subject"] for x in f if x["code"] == "TRACE_UR_NOT_ADDRESSED"], ["UR03"])
        rel = self.rel({("UR01", "DR01"): 9, ("UR02", "DR02"): 3})
        rel[("UR03", "DR02")] = None                       # not evaluated: another check owns it
        f = tc.requirement_findings(NEEDS, reqs, rel)
        self.assertEqual([x for x in f if x["code"] == "TRACE_UR_NOT_ADDRESSED"], [])

    def test_roof_rationale_reference(self):
        reqs = [dr("DR01", "x", ["UR01"], ["E1"]), dr("DR02", "y", ["UR02"], ["E3"])]
        roof = [{"requirement_a": "DR01", "requirement_b": "DR02", "rationale": "與 DR14 共用設定"}]
        f = tc.requirement_findings(NEEDS, reqs, self.rel({("UR01", "DR01"): 9, ("UR02", "DR02"): 3,
                                                           ("UR03", "DR01"): 1}), roof)
        self.assertEqual([x["subject"] for x in f], ["roof:DR01~DR02"])

    def test_soc_evidence_must_lie_on_the_dr_chain(self):
        reqs = [dr("DR01", "x", ["UR01"], ["E1"])]
        ok = tc.soc_findings(NEEDS, reqs, [{"requirement_id": "DR01", "evidence_ids": ["E1", "E2"]}])
        self.assertEqual(ok, [])                           # E2 comes through linked UR01
        bad = tc.soc_findings(NEEDS, reqs, [{"requirement_id": "DR01", "evidence_ids": ["E1", "E3"]}])
        self.assertEqual([(x["code"], x["evidence_ids"]) for x in bad], [("TRACE_SOC_EVIDENCE_OUTSIDE_CHAIN", ["E3"])])

    def test_severity_default_info_and_only_known_values(self):
        self.assertEqual(tc.severity_for({}, "TRACE_UR_NOT_ADDRESSED"), "info")
        self.assertEqual(tc.severity_for({"trace_check_severity": {"TRACE_UR_NOT_ADDRESSED": "escalate"}},
                                         "TRACE_UR_NOT_ADDRESSED"), "escalate")
        self.assertEqual(tc.severity_for({"trace_check_severity": {"TRACE_UR_NOT_ADDRESSED": "blocked"}},
                                         "TRACE_UR_NOT_ADDRESSED"), "info")

    def test_config_schema_accepts_listed_codes_only(self):
        validate_config({"trace_check_severity": {"TRACE_TEXT_REFERENCES_INACTIVE_ID": "escalate"}})
        with self.assertRaises(Exception):
            validate_config({"trace_check_severity": {"TRACE_TEXT_REFERENCES_INACTIVE_ID": "blocked"}})
        with self.assertRaises(Exception):
            validate_config({"trace_check_severity": {"UNKNOWN_CODE": "info"}})


class TestTraceChecksInGate(TmpCase):
    """G2 on the fictional SYN_G34_LIBRARY fixture with DR02's text pointing to a DR that does not exist."""

    def case_with_bad_reference(self):
        def edit(files):
            for r in files["qfd_requirements.json"]:
                if r["requirement_id"] == "DR02":
                    r["requirement_text"] += "（依 DR99 的設定）"
        return self.variant(LIBRARY_DIR, "lib_ref", edit)

    def g2_issues(self, run):
        rep = run.ctx.memory.get("human", run.ctx.case_id, "gate/G2/report")
        return [i for i in rep["issues"] if i["code"].startswith("TRACE_")]

    def test_default_info_records_finding_and_run_still_completes(self):
        case, run = self.mas(self.case_with_bad_reference())
        from tests.helpers import test_decision
        review_until_blocked(run, case, method_decision=test_decision(case))
        self.assertEqual(run.state()["status"], "completed")
        hits = self.g2_issues(run)
        self.assertEqual([(i["code"], i["subject"], i["severity"], i["resolution"]) for i in hits],
                         [("TRACE_TEXT_REFERENCES_INACTIVE_ID", "DR02", "info", "informational")])

    def test_escalate_config_stops_g2_for_a_person_and_rechecks_same_gate(self):
        cfg = {"trace_check_severity": {"TRACE_TEXT_REFERENCES_INACTIVE_ID": "escalate"}}
        case, run = self.mas(self.case_with_bad_reference(), config=cfg)
        for _ in range(10):
            st = run.advance()
            if st["status"] == "awaiting_human":
                if run.requests()[0]["gate_id"] == "G2":
                    break
                decide(run, "accept")                      # G1 candidate approval of the fixture
        req = run.requests()[0]
        self.assertEqual(req["gate_id"], "G2")
        self.assertIn("TRACE_TEXT_REFERENCES_INACTIVE_ID", open_codes(run))
        decide(run, "accept")                              # a person waives it after review
        st = run.advance()
        g2 = run.ctx.memory.get("human", run.ctx.case_id, "gate/G2/report")
        trace = [i for i in g2["issues"] if i["code"] == "TRACE_TEXT_REFERENCES_INACTIVE_ID"]
        self.assertEqual([i["resolution"] for i in trace], ["waived_by_human"])   # same gate re-checked
        self.assertGreaterEqual(g2["attempt"], 2)


if __name__ == "__main__":
    unittest.main()
