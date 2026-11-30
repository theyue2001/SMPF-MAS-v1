"""Engine 0.11.3: a G1 adjudication request is answerable when the deterministic check skipped the semantic QC.

Defect reproduced by the DEVPILOT-TESTG15 B1 development pilot (synthetic / simulated interviews only):
the deterministic G1 check returns an output to its domain agent before any semantic review is spent on it
(0.4.9 P2a), so a gate request that opens after the retry limit lists SEMANTIC_QC_NOT_PERFORMED next to the
returning issue. A targeted adjudication request copies every open issue and demands that each one is covered by a
human decision; SEMANTIC_QC_NOT_PERFORMED is not waivable and no payload can answer it, so the final decision
was refused for ever.

Correction (adjudication.uncovered): the issue is answered by the re-check, like the UR-limit codes - the
adjudication always makes the need structurer produce a new output, and G1 passes only on a completed full-scope
semantic review of that output. Nothing is waived, completed or skipped.
"""
import json
import unittest
from copy import deepcopy
from pathlib import Path

from smpf_mas import adjudication as adj
from smpf_mas.agents.backends import ClaudeCodeTaskBackend
from smpf_mas.agents.quality import QualityChecker
from smpf_mas.csi import CSI_VERSION
from smpf_mas.util import read_json
from smpf_mas.workflow import DecisionError

from tests.helpers import TmpCase
from tests.test_phase3_claude_code import fixture_answer
from tests.test_g1_partial_revision import AUTH, EV, TestTargetedRunV0107, base_env, payload, request, revise_answer
from tests.test_rules_v0107 import TestV0107Run, answer

QC_NOT_PERFORMED = {"issue_id": "Q1", "code": "SEMANTIC_QC_NOT_PERFORMED", "subject": "semantic_qc",
                    "waivable": False, "severity": "escalate", "message": "semantic review missing (test)"}
QUOTE = {"issue_id": "R1", "code": "QUOTE_NOT_IN_EVIDENCE", "subject": "UR01", "waivable": False,
         "severity": "return", "message": "quote not in evidence (test)"}
REVISE_UR01 = {"need_id": "UR01", "action": "revise", "rationale": "wording only (test)",
               "correct_details": {"support_note": "paraphrase without quotation marks"}}


class TestCoverageRule(unittest.TestCase):
    def check(self, p, issues):
        return adj.validate(p, base_env(), request(issues), EV, AUTH, v0107=True)

    def test_a_qc_not_performed_issue_does_not_make_the_decision_unanswerable(self):
        rec = self.check(payload(REVISE_UR01), [QUOTE, QC_NOT_PERFORMED])
        self.assertEqual([e["need_id"] for e in rec["needs"]], ["UR01"])
        self.assertEqual(adj.uncovered(request([QUOTE, QC_NOT_PERFORMED]), payload(REVISE_UR01)), [])

    def test_the_issue_is_still_open_and_still_not_waivable(self):
        req = request([QUOTE, QC_NOT_PERFORMED])
        with self.assertRaises(adj.AdjudicationError) as cm:  # accepting / waiving it is refused
            self.check(payload(REVISE_UR01, other_issues=[{"issue_id": "Q1", "response": "accept", "rationale": "x"}]),
                       [QUOTE, QC_NOT_PERFORMED])
        self.assertIn("waivable", str(cm.exception))
        self.assertEqual([i["code"] for i in req["issues"] if i["resolution"] == "open"],
                         ["QUOTE_NOT_IN_EVIDENCE", "SEMANTIC_QC_NOT_PERFORMED"])

    def test_every_other_open_issue_still_needs_a_decision(self):
        with self.assertRaises(adj.AdjudicationError) as cm:  # UR01 is returned for a quote; nobody decided it
            self.check(payload(), [QUOTE, QC_NOT_PERFORMED])
        self.assertIn("QUOTE_NOT_IN_EVIDENCE", str(cm.exception))
        self.assertNotIn("SEMANTIC_QC_NOT_PERFORMED", str(cm.exception))
        other = {"issue_id": "O1", "code": "NEED_NEEDS_REVIEW", "subject": "UR02", "waivable": True,
                 "severity": "escalate", "message": "needs review (test)"}
        with self.assertRaises(adj.AdjudicationError) as cm:
            self.check(payload(REVISE_UR01), [QUOTE, other, QC_NOT_PERFORMED])
        self.assertIn("NEED_NEEDS_REVIEW", str(cm.exception))

    def test_only_not_performed_is_skipped_not_other_semantic_qc_codes(self):
        malformed = dict(QC_NOT_PERFORMED, issue_id="Q2", code="SEMANTIC_QC_MALFORMED", severity="info")
        finding = {"issue_id": "F1", "code": "SEMANTIC_QC_OTHER", "subject": "stage1/needs", "waivable": True,
                   "severity": "escalate", "message": "advisory (test)"}
        left = adj.uncovered(request([QUOTE, QC_NOT_PERFORMED, finding]), payload(REVISE_UR01))
        self.assertEqual([i["code"] for i in left], ["SEMANTIC_QC_OTHER"])
        self.assertEqual(adj.QC_RECHECK_CODES, ("SEMANTIC_QC_NOT_PERFORMED",))
        del malformed


def with_quote_defect(out: dict) -> dict:
    """A stage-1 output whose support_note puts words that are in no evidence text inside quotation marks."""
    out = deepcopy(out)
    eid = out["needs"][0]["evidence_ids"][0]
    out["ur_details"][0]["support_note"] = f"{eid} 受訪者說「這句話沒有出現在任何證據中」"
    return out


class TestControlledG1Flow(TmpCase):
    """Synthetic data only: retry limit -> escalation -> targeted adjudication -> revision -> real semantic QC."""
    _case, _config = TestV0107Run._case, TestV0107Run._config
    _decision = TestTargetedRunV0107._decision

    def drive(self, run, folder, fix=None, limit=12, incomplete_qc=False):
        """Answer every pending task; need-structurer outputs keep the quote defect until `fix` is given."""
        seen = []
        for _ in range(limit):
            st = run.advance()
            if st["status"] != "awaiting_agent":
                return st, seen
            for t in st["pending_tasks"]:
                pk = read_json(t["packet_path"])
                seen.append((pk["task"], pk.get("attempt")))
                if pk["task"] == "revise_needs" and "human_adjudication" in pk["inputs"]:
                    out = revise_answer(pk)
                    for e in pk["inputs"]["human_adjudication"]["needs"]:
                        note = (e.get("correct_details") or {}).get("support_note")
                        for d in out["ur_details"]:
                            if note and d["need_id"] == e["need_id"]:
                                d["support_note"] = note
                    out["revision_log"] = [{"need_id": e["need_id"], "applied": True, "note": None}
                                           for e in pk["inputs"]["human_adjudication"]["needs"]]
                elif pk["task"] in ("structure_needs", "revise_needs"):
                    prev = pk["inputs"].get("previous_output")
                    out = with_quote_defect(prev if prev else answer(folder, pk))
                elif pk["task"] == "semantic_qc":  # a complete, finding-free review (scripted test double)
                    out = fixture_answer(folder, pk)
                    if incomplete_qc:
                        out["checklist_results"] = out["checklist_results"][:-1]  # ledger incomplete = not performed
                else:
                    out = answer(folder, pk)
                Path(pk["output_path"]).write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
        return run.state(), seen

    def to_escalation(self):
        folder = self._case()
        case, run = self.mas(folder, config=self._config(csi_rules=CSI_VERSION, semantic_qc=True), backend=ClaudeCodeTaskBackend())
        st, seen = self.drive(run, folder)
        return case, run, folder, st, seen

    def test_the_deadlock_is_reproduced_and_resolved_with_a_real_qc(self):
        case, run, folder, st, seen = self.to_escalation()
        self.assertEqual(st["status"], "awaiting_human")
        self.assertNotIn("semantic_qc", [t for t, _ in seen])  # P2a: no QC is spent on a returned output
        req = run.requests()[0]
        codes = {i["code"] for i in req["issues"] if i["resolution"] == "open"}
        self.assertTrue({"QUOTE_NOT_IN_EVIDENCE", "SEMANTIC_QC_NOT_PERFORMED"} <= codes, codes)
        run.submit_decision(self._decision(req, decision="request_revision", target_stage="stage1",
                                           payload={"revision_scope": "targeted"}))
        areq = run.requests()[0]
        self.assertEqual(areq["kind"], "adjudication")
        open_codes = {i["code"] for i in areq["issues"] if i["resolution"] == "open"}
        self.assertIn("SEMANTIC_QC_NOT_PERFORMED", open_codes)
        note = "paraphrase without quotation marks"
        needs = [{"need_id": "UR01", "action": "revise", "rationale": "wording only (test)",
                  "correct_details": {"support_note": note}}]
        draft = {"g1_adjudication": {"needs": needs, "conflicts": [], "other_issues": []}, "partial": False}
        pre = run.precheck_adjudication(draft)  # read-only preview: no longer reports the QC issue as uncovered
        self.assertTrue(pre["valid"], pre)
        self.assertEqual(pre["uncovered"], [])
        log_before = (run.run_dir / "execution_log.jsonl").read_text(encoding="utf-8")
        run.submit_decision(self._decision(areq, decision="provide_input", payload=draft))
        self.assertTrue((run.run_dir / "execution_log.jsonl").read_text(encoding="utf-8").startswith(log_before))
        waivers = run.ctx.memory.get("human", case.case_id, "workflow/waivers") or {}
        qc_ids = {i["issue_id"] for i in areq["issues"] if i["code"] == "SEMANTIC_QC_NOT_PERFORMED"}
        self.assertFalse(qc_ids & set(waivers), "the QC issue must never be waived")
        # the revision runs; G1 may not pass until a semantic review of the NEW output is performed
        st, seen = self.drive(run, folder, limit=1)  # answers the revise_needs task only
        self.assertEqual([t for t, _ in seen], ["revise_needs"])
        st = run.advance()
        self.assertEqual(st["status"], "awaiting_agent")
        self.assertEqual({t["task"] for t in st["pending_tasks"]}, {"semantic_qc"})
        self.assertEqual(run.state()["phase"], "G1")
        self.assertNotIn(run.state()["phase"], ("stage2", "G2"))
        needs_v = run.ctx.memory.latest_version("human", "stage1/needs")
        rec_before = run.ctx.memory.get("human", case.case_id, "gate/G1/semantic_qc") or {}
        self.assertNotEqual((rec_before.get("subject_ref") or {}).get("version"), needs_v)
        # the review is performed (scripted reviewer = test double) and only then is the gate decided
        st, seen = self.drive(run, folder)
        rec = run.ctx.memory.get("human", case.case_id, "gate/G1/semantic_qc")
        self.assertEqual(rec["status"], "completed")
        self.assertEqual(rec["subject_ref"]["version"], run.ctx.memory.latest_version("human", "stage1/needs"))
        g1 = run.ctx.memory.get("human", case.case_id, "gate/G1/report")
        self.assertNotIn("SEMANTIC_QC_NOT_PERFORMED", {i["code"] for i in g1["issues"] if i["resolution"] == "open"})
        self.assertNotIn("QUOTE_NOT_IN_EVIDENCE", {i["code"] for i in g1["issues"] if i["resolution"] == "open"})

    def test_an_incomplete_review_after_the_revision_still_blocks_g1(self):
        case, run, folder, st, seen = self.to_escalation()
        req = run.requests()[0]
        run.submit_decision(self._decision(req, decision="request_revision", target_stage="stage1",
                                           payload={"revision_scope": "targeted"}))
        areq = run.requests()[0]
        needs = [{"need_id": "UR01", "action": "revise", "rationale": "wording only (test)",
                  "correct_details": {"support_note": "paraphrase without quotation marks"}}]
        run.submit_decision(self._decision(areq, decision="provide_input", payload={
            "g1_adjudication": {"needs": needs, "conflicts": [], "other_issues": []}, "partial": False}))
        st, seen = self.drive(run, folder, incomplete_qc=True, limit=4)
        self.assertNotIn(run.state()["phase"], ("stage2", "G2"))  # G1 did not pass
        self.assertEqual(st["status"], "awaiting_human")
        codes = {i["code"] for i in run.requests()[0]["issues"] if i["resolution"] == "open"}
        self.assertIn("SEMANTIC_QC_NOT_PERFORMED", codes)  # still open, still not waivable
        self.assertEqual([i["waivable"] for i in run.requests()[0]["issues"]
                          if i["code"] == "SEMANTIC_QC_NOT_PERFORMED"], [False])

    def test_a_gate_without_a_completed_review_still_cannot_pass(self):
        case, run, folder, st, seen = self.to_escalation()
        qc = QualityChecker(run.ctx)
        issues = qc._semantic_issues("G1")  # no completed review of the current output exists
        (i,) = [x for x in issues if x["code"] == "SEMANTIC_QC_NOT_PERFORMED"]
        self.assertFalse(i["waivable"])
        report = run.ctx.memory.get("human", case.case_id, "gate/G1/report")
        self.assertNotEqual(report["decision"], "pass")


if __name__ == "__main__":
    unittest.main()
