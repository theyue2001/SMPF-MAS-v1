"""Engine 0.4.5: reissue a stale gate request (researcher instruction 2026-11-09:
"Reissue the G3 human-review request at the same Gate").

A G3 request created before 0.4.4 has SOC issues but no provide_input, so the
P1 human SOC rating review cannot be submitted on it. The engine may withdraw
such a request and check the same gate again: nothing is decided or waived, no
stage agent runs, the old request is kept, and the issues come back (same issue
IDs) in a new request that offers soc_rating_review."""
from smpf_mas import soc_review
from smpf_mas.reviewer import review_until_blocked
from smpf_mas.workflow import DecisionError

from tests.helpers import SYN, TmpCase, decide, log_events

INSTRUCTION = "Reissue the G3 human-review request at the same Gate."


class TestReissueRequest(TmpCase):
    def _stale_g3(self):
        def edit(f):
            f["soc_assessments.json"][1]["ratings"]["meaningfulness"] = None
            f["soc_assessments.json"][1]["status"] = "abstain"
        case, run = self.mas(self.variant(SYN[0], "reissue", edit))
        review_until_blocked(run, case)
        self.assertEqual(run.state()["phase"], "G3")
        # make the open request look like one an older engine (before 0.4.4) created
        reqs = dict(run.coord.mem.get("human/requests"))
        rid = run.requests()[0]["request_id"]
        old = dict(reqs[rid])
        old["allowed_decisions"] = sorted(set(old["allowed_decisions"]) - {"provide_input"})
        old["required_inputs"] = []
        old["issues"] = [dict(i, requires_input=None) for i in old["issues"]]
        reqs[rid] = old
        run.coord.mem.put("human/requests", reqs)
        return case, run, rid

    def _agent_runs(self, run):
        return [e for e in log_events(run, "agent_run")]

    def test_reissue_opens_the_input_path_without_rerunning_agents(self):
        case, run, rid = self._stale_g3()
        old = run.requests()[0]
        with self.assertRaises(DecisionError):  # the stale request cannot take a SOC review
            decide(run, "provide_input", payload={"soc_rating_review": [
                {"requirement_id": "DR02", "dimension": "meaningfulness", "rating": 4, "rationale": "x",
                 "evidence_ids": []}]})
        soc_v = run.ctx.memory.view("human").latest_version("stage3/soc")
        qc_v = run.ctx.memory.view("human").latest_version("gate/G3/semantic_qc")
        agents_before = len(self._agent_runs(run))
        decisions_before = run.ctx.memory.get("human", case.case_id, "human/decisions")
        attempt = run.state()["gate_attempts"]["G3"]

        with self.assertRaises(DecisionError):
            run.reissue_request(rid, " ")  # a reason is required
        st = run.reissue_request(rid, "request predates the P1 input path", instruction=INSTRUCTION)
        self.assertEqual((st["phase"], st["status"]), ("G3", "running"))
        st = run.advance()
        self.assertEqual((st["phase"], st["status"]), ("G3", "awaiting_human"))

        # the old request is kept, withdrawn by the engine, not resolved
        kept = run.coord.mem.get("human/requests")[rid]
        self.assertEqual(kept["status"], "withdrawn")
        self.assertEqual((kept["withdrawn"]["by"], kept["withdrawn"]["kind"], kept["withdrawn"]["missing_input_paths"]),
                         ("engine", "reissue", ["soc_rating_review"]))
        self.assertEqual(len(kept["withdrawn"]["instruction_sha256"]), 64)
        ev = log_events(run, "request_reissued")
        self.assertEqual([e["details"]["request_id"] for e in ev], [rid])

        # same gate, same issues, now with the input path; nothing decided, nothing rerun
        new = run.requests()[0]
        self.assertNotEqual(new["request_id"], rid)
        self.assertEqual(new["gate_id"], "G3")
        self.assertEqual(new["gate_attempt"], attempt + 1)
        self.assertEqual({i["issue_id"] for i in new["issues"]}, {i["issue_id"] for i in old["issues"]})
        self.assertIn("provide_input", new["allowed_decisions"])
        self.assertEqual(new["required_inputs"], ["soc_rating_review"])
        view = run.ctx.memory.view("human")
        self.assertEqual(view.latest_version("stage3/soc"), soc_v)  # no Stage 3 agent rerun
        self.assertEqual(view.latest_version("gate/G3/semantic_qc"), qc_v)
        self.assertEqual(len(self._agent_runs(run)), agents_before)
        self.assertEqual(run.ctx.memory.get("human", case.case_id, "human/decisions"), decisions_before)

        # the repaired pathway: an explicit human 1–7 rating is accepted on the new request
        decide(run, "provide_input", payload={"soc_rating_review": [
            {"requirement_id": "DR02", "dimension": "meaningfulness", "rating": 4,
             "rationale": "synthetic test: human review", "evidence_ids": []}]})
        run.advance()
        calc = run.ctx.memory.get("human", case.case_id, "stage3/soc_calc")
        self.assertEqual(calc["rating_provenance"]["DR02"]["meaningfulness"]["source"], "human_review")
        self.assertIsNone(run.ctx.memory.get("human", case.case_id, "stage3/soc")["assessments"][1]["ratings"]
                          ["meaningfulness"])  # agent output untouched
        self.assertTrue(run.ctx.log.verify()[0])

    def test_reissue_refused_when_nothing_is_missing(self):
        case, run, rid = self._stale_g3()
        run.reissue_request(rid, "stale", instruction=INSTRUCTION)
        run.advance()
        fresh = run.requests()[0]["request_id"]
        with self.assertRaises(DecisionError):  # already offers soc_rating_review
            run.reissue_request(fresh, "again")
        with self.assertRaises(DecisionError):  # withdrawn requests are not open
            run.reissue_request(rid, "again")
        self.assertEqual(len(log_events(run, "request_reissued")), 1)

    def test_reissue_refused_outside_soc_issues_at_g3(self):
        case, run = self.mas(SYN[0])
        run.advance()  # G1 request: no input path is missing there
        rid = run.requests()[0]["request_id"]
        with self.assertRaises(DecisionError):
            run.reissue_request(rid, "not stale")
        self.assertEqual(run.requests()[0]["status"], "open")
        self.assertIsNone(run.ctx.memory.get("human", case.case_id, soc_review.KEY))
