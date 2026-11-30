"""Engine 0.9.2 G1 revision recovery (development trial).

A revision task blocked by the transfer guard (an eight-digit QC reference in a rationale) once produced empty
stage-1 outputs, G1 checks on them and a human request over an empty proposal. Now:
 - the G1 pre-check and the decision validation run the guard's own check (the protection is not relaxed);
 - a blocked / failed / empty agent call is an execution failure: no stage output, no gate, no human request;
 - an adjudication is rebuilt on the last non-empty proposal when an earlier empty output is still what G1 checked."""
import json
import unittest
from pathlib import Path
from unittest import mock

from smpf_mas import adjudication as adj
from smpf_mas import runs
from smpf_mas.agents import domain as dmod
from smpf_mas.agents.backends import ClaudeCodeTaskBackend
from smpf_mas.agents.quality import empty_stage_output
from smpf_mas.util import read_json
from smpf_mas.workflow import DecisionError, MASRun

from tests.helpers import TmpCase, log_events, submit_output
from tests.test_g1_partial_revision import TestTargetedRunV0107, base_env, request, revise_answer
from tests.test_rules_v0107 import TestV0107Run

DIGITS = "語意 QC 86300727：解法不寫進需求"      # the real cause: eight digits in a rationale
SAFE = "語意 QC SOLUTION_AS_NEED@UR01：解法不寫進需求"  # code and subject, no digit run


class Flow(TmpCase):
    _case, _config, _answer = TestV0107Run._case, TestV0107Run._config, TestV0107Run._answer
    _to_g1, _decision, _adjudication = (TestTargetedRunV0107._to_g1, TestTargetedRunV0107._decision,
                                        TestTargetedRunV0107._adjudication)

    def draft(self, req, rationale=SAFE, exclude_ur20=True):
        a = self._adjudication(req)
        for e in a["needs"]:
            if e["need_id"] == "UR01":
                e["rationale"] = rationale
            if e["need_id"] == "UR20" and not exclude_ur20:
                e.clear()
                e.update({"need_id": "UR20", "action": "keep", "rationale": "kept (test)"})
        return {"g1_adjudication": a, "partial": False}

    def open_adjudication(self, run, req):
        run.submit_decision(self._decision(req, decision="request_revision", target_stage="stage1",
                                           payload={"revision_scope": "targeted"}))
        return run.requests()[0]

    def versions(self, run, case, key):
        return run.ctx.memory.latest_version("human", key) or 0

    def snapshot(self, run, case):
        m = run.ctx.memory
        return {k: self.versions(run, case, k) for k in ("stage1/needs", "gate/G1/report", "human/G1/adjudication")}


# ----------------------------------------------------------------- pre-check and decision validation
class TestTransmissionSafety(Flow):
    def test_precheck_reports_the_identifier_and_where_it_is(self):
        case, run, folder = self._to_g1()
        req = run.requests()[0]
        log_before = (run.run_dir / "execution_log.jsonl").read_text(encoding="utf-8")
        bad = run.precheck_adjudication(self.draft(req, DIGITS))
        self.assertFalse(bad["valid"])
        chk = bad["transfer_check"]
        self.assertFalse(chk["ok"])
        self.assertEqual([x["match"] for x in chk["locations"]], ["86300727"])
        self.assertIn("needs[", chk["locations"][0]["path"])
        self.assertIn("rationale", chk["locations"][0]["path"])
        self.assertTrue(any("transmission safety" in e for e in bad["errors"]))
        self.assertIn("SEMANTIC_QC_SOLUTION_AS_NEED@UR13", chk["hint"])
        good = run.precheck_adjudication(self.draft(req, SAFE))
        self.assertTrue(good["valid"], good)
        self.assertTrue(good["transfer_check"]["ok"])
        self.assertEqual((run.run_dir / "execution_log.jsonl").read_text(encoding="utf-8"), log_before)  # read-only

    def test_the_guard_itself_is_not_relaxed(self):
        from smpf_mas import evidence as ev
        self.assertIn("long_digit_sequence", ev.pii_flags(DIGITS))
        self.assertEqual(ev.pii_flags(SAFE), [])
        # the check applies the guard's function, so a stricter guard is a stricter check
        from smpf_mas.agents import backends
        case, run, folder = self._to_g1()
        req = run.requests()[0]
        with mock.patch.object(backends, "transfer_problems", return_value=["simulated stricter rule"]):
            pre = run.precheck_adjudication(self.draft(req))
        self.assertFalse(pre["valid"])
        self.assertIn("transmission safety: simulated stricter rule", pre["errors"])

    def test_submission_refuses_what_the_guard_would_block_and_records_nothing(self):
        case, run, folder = self._to_g1()
        req = run.requests()[0]
        areq = self.open_adjudication(run, req)
        before = self.snapshot(run, case)
        reqs_before = json.dumps(run.requests(only_open=False), sort_keys=True)
        with self.assertRaises(DecisionError) as cm:
            run.submit_decision(self._decision(areq, decision="provide_input", payload=self.draft(areq, DIGITS)))
        self.assertIn("transfer guard", str(cm.exception))
        self.assertIn("SOLUTION_AS_NEED@UR13", str(cm.exception))
        self.assertEqual(self.snapshot(run, case), before)
        self.assertEqual(json.dumps(run.requests(only_open=False), sort_keys=True), reqs_before)
        self.assertEqual(run.requests()[0]["request_id"], areq["request_id"])  # still open for a corrected decision
        run.submit_decision(self._decision(areq, decision="provide_input", payload=self.draft(areq, SAFE)))


# ----------------------------------------------------------------- execution failure
class TestExecutionFailure(Flow):
    def to_revision(self):
        case, run, folder = self._to_g1()
        areq = self.open_adjudication(run, run.requests()[0])
        run.submit_decision(self._decision(areq, decision="provide_input", payload=self.draft(areq)))
        return case, run, folder

    def block(self):
        return mock.patch.object(dmod, "timed_generate", _blocked_revise(dmod.timed_generate))

    def test_blocked_revision_is_an_execution_failure_not_an_output(self):
        case, run, folder = self.to_revision()
        before = self.snapshot(run, case)
        with self.block():
            st = run.advance()
        self.assertEqual(st["status"], "execution_failed")
        self.assertEqual(self.snapshot(run, case), before)  # no stage output, no gate report
        self.assertEqual(len(run.requests()), 0)  # no human request over an empty output
        f = st["execution_failure"]
        self.assertEqual((f["stage"], f["agent_id"], f["task"], f["provenance"]), ("stage1", "need_structurer",
                                                                                     "revise_needs", "blocked"))
        self.assertIn("long_digit_sequence", f["reason"])
        ev = log_events(run, "agent_execution_failed")
        self.assertEqual(len(ev), 1)
        self.assertEqual({k: ev[0]["details"][k] for k in ("stage_output_written", "gate_run", "human_request_opened")},
                         {"stage_output_written": False, "gate_run": False, "human_request_opened": False})
        self.assertFalse(log_events(run, "gate_check")[-1]["details"]["attempt"] > 1)  # no gate ran on it
        na = runs.next_actions(run.run_dir)
        self.assertEqual([a["type"] for a in na["actions"]], ["execution_failed"])
        self.assertTrue(run.ctx.log.verify()[0])

    def test_repeated_failures_never_write_an_output_or_open_a_request(self):
        case, run, folder = self.to_revision()
        before = self.snapshot(run, case)
        with self.block():
            for n in range(1, 5):
                st = run.advance()
                self.assertEqual(st["status"], "execution_failed")
                self.assertEqual(st["execution_failure"]["count"], n)
        self.assertEqual(self.snapshot(run, case), before)
        self.assertEqual(len(run.requests()), 0)
        self.assertEqual(len(log_events(run, "agent_execution_failed")), 4)
        self.assertEqual(len(log_events(run, "execution_retry")), 3)
        self.assertTrue(run.ctx.log.verify()[0])

    def test_a_failed_call_is_retried_and_the_failure_cleared_on_success(self):
        case, run, folder = self.to_revision()
        before = self.snapshot(run, case)
        st = run.advance()  # packet written, waiting for the subagent
        self.assertEqual(st["status"], "awaiting_agent")
        pk = read_json(st["pending_tasks"][0]["packet_path"])
        submit_output(pk, "this is not json", encoding="utf-8")  # a failed (unreadable) subagent answer
        st = run.advance()
        # 0.13.0 (D07): a technical failure is retried automatically with a new packet (technical attempt 2) of the
        # same semantic attempt; nothing is written to the stage output and no execution failure is opened
        self.assertEqual(st["status"], "awaiting_agent")
        self.assertNotIn("execution_failure", st)
        self.assertEqual(self.snapshot(run, case), before)
        pk2 = read_json(st["pending_tasks"][0]["packet_path"])
        self.assertEqual(pk2["task_id"], pk["task_id"] + "__t2")
        self.assertEqual((pk2["attempt"], pk2["technical_attempt"]), (pk["attempt"], 2))
        submit_output(pk2, json.dumps(revise_answer(pk2), ensure_ascii=False), encoding="utf-8")
        st = run.advance()
        self.assertNotIn("execution_failure", st)
        self.assertGreater(self.versions(run, case, "stage1/needs"), before["stage1/needs"])
        g1 = run.ctx.memory.get("human", case.case_id, "gate/G1/report")
        self.assertNotIn("NO_NEEDS", {i["code"] for i in g1["issues"]})

    def test_an_empty_answer_is_an_execution_failure(self):
        case, run, folder = self.to_revision()
        before = self.snapshot(run, case)
        st = run.advance()
        pk = read_json(st["pending_tasks"][0]["packet_path"])
        submit_output(pk, json.dumps({"status": "abstain", "needs": []}), encoding="utf-8")
        st = run.advance()
        self.assertEqual(st["status"], "execution_failed")
        self.assertIn("empty output", st["execution_failure"]["reason"])
        self.assertEqual(self.snapshot(run, case), before)
        self.assertEqual(len(run.requests()), 0)


def _blocked_revise(real):
    from smpf_mas.agents.backends import BackendResult

    def fake(backend, task):
        if task.task == "revise_needs":
            return BackendResult(None, "n/a", "n/a", "blocked", error="external transfer blocked: possible identifiers "
                                 "in task inputs: ['long_digit_sequence']"), 0.0
        return real(backend, task)
    return fake


# ----------------------------------------------------------------- recovery of a run that already holds empty outputs
class TestRecovery(Flow):
    def old_failure(self):
        """The state the live run reached before 0.9.2: an adjudication that the guard blocked, empty stage-1 outputs,
        G1 checks on them and a gate_issues request over an empty proposal."""
        case, run, folder = self._to_g1()
        req0 = run.requests()[0]
        areq = self.open_adjudication(run, req0)
        with mock.patch.object(MASRun, "_refuse_untransmittable", lambda *a, **k: None):
            run.submit_decision(self._decision(areq, decision="provide_input", payload=self.draft(areq, DIGITS)))
        with mock.patch.object(dmod, "timed_generate", _blocked_revise(dmod.timed_generate)), \
                mock.patch.object(dmod, "execution_failure_reason", lambda r: None):  # the engine before the fix
            st = run.advance()
        self.assertEqual(st["status"], "awaiting_human")
        return case, run, folder, req0, areq

    def test_recovery_restores_the_last_non_empty_snapshot_and_keeps_history(self):
        case, run, folder, req0, areq = self.old_failure()
        mem = run.ctx.memory
        n_empty = mem.latest_version("human", "stage1/needs")
        self.assertGreater(n_empty, 1)
        self.assertTrue(empty_stage_output(mem.get("human", case.case_id, "stage1/needs", n_empty)))
        base = mem.get("human", case.case_id, "stage1/needs", 1)
        stuck = run.requests()[0]
        self.assertEqual(stuck["kind"], "gate_issues")
        self.assertIn("NO_NEEDS", {i["code"] for i in stuck["issues"]})
        history = {k: [json.dumps(mem.get("human", case.case_id, k, v), sort_keys=True)
                       for v in range(1, (mem.latest_version("human", k) or 0) + 1)]
                   for k in ("stage1/needs", "gate/G1/report", "human/G1/adjudication")}
        old_req = json.dumps(next(r for r in run.requests(only_open=False) if r["request_id"] == areq["request_id"]),
                             sort_keys=True)
        # read-only pre-check: the restored context, valid draft
        log_before = (run.run_dir / "execution_log.jsonl").read_text(encoding="utf-8")
        pre = run.precheck_adjudication(self.draft(areq, SAFE, exclude_ur20=False))
        self.assertTrue(pre["valid"], pre)
        self.assertEqual(pre["base_ref"], "stage1/needs@v1")
        self.assertEqual(pre["recovered_from"]["failed_adjudication_request"], areq["request_id"])
        self.assertEqual(pre["recovered_from"]["restored_ur_count"], len(base["needs"]))
        self.assertEqual(pre["uncovered"], [])
        self.assertEqual((run.run_dir / "execution_log.jsonl").read_text(encoding="utf-8"), log_before)
        # the person asks for the targeted revision again: the new request is built on v1, never on the empty output
        run.submit_decision(self._decision(stuck, decision="request_revision", target_stage="stage1",
                                           payload={"revision_scope": "targeted"}))
        new = run.requests()[0]
        self.assertEqual((new["kind"], new["base_ref"]["version"]), ("adjudication", 1))
        self.assertEqual(new["recovered_from"]["empty_output_versions"], list(range(2, n_empty + 1)))
        self.assertEqual({i["issue_id"] for i in new["issues"]}, {i["issue_id"] for i in areq["issues"]})
        self.assertNotIn("NO_NEEDS", {i["code"] for i in new["issues"]})
        self.assertTrue(all(i["resolution"] == "open" for i in new["issues"]))
        self.assertEqual(adj.validate(self.draft(areq, SAFE)["g1_adjudication"], base, new, {
            e["evidence_id"]: e for e in mem.get("human", case.case_id, "input/evidence")}, run.ctx.authorization,
            v0107=True)["needs"][0]["need_id"], "UR21")
        # a corrected decision (this time UR20 is kept: the failed decision's exclusion must not linger)
        self.assertEqual(mem.get("human", case.case_id, "workflow/exclusions")["G1"], ["UR20"])
        run.submit_decision(self._decision(new, decision="provide_input", payload=self.draft(new, SAFE,
                                                                                            exclude_ur20=False)))
        self.assertEqual(mem.get("human", case.case_id, "workflow/exclusions")["G1"], [])
        st = run.advance()
        self.assertEqual(st["status"], "awaiting_agent")
        pk = read_json(st["pending_tasks"][0]["packet_path"])
        self.assertEqual({n["need_id"] for n in pk["inputs"]["previous_output"]["needs"]},
                         {n["need_id"] for n in base["needs"]})  # all original URs reach the agent
        submit_output(pk, json.dumps(revise_answer(pk), ensure_ascii=False), encoding="utf-8")
        run.advance()
        # G1 revalidation on the new, non-empty output
        env = mem.get("human", case.case_id, "stage1/needs")
        self.assertFalse(empty_stage_output(env))
        self.assertTrue({n["need_id"] for n in base["needs"]} - {"UR21"} <= {n["need_id"] for n in env["needs"]})
        g1 = mem.get("human", case.case_id, "gate/G1/report")
        codes = {i["code"] for i in g1["issues"]}
        self.assertFalse(codes & {"NO_NEEDS", "ADJUDICATION_NOT_APPLIED", "UNADJUDICATED_UR_REMOVED",
                                  "CANDIDATE_TRACE_MISSING", "ADJUDICATION_FIDELITY_V0107"}, codes)
        # history is append-only: every earlier version, report and the failed request are untouched
        for k, saved in history.items():
            for v, text in enumerate(saved, 1):
                self.assertEqual(json.dumps(mem.get("human", case.case_id, k, v), sort_keys=True), text, (k, v))
        self.assertEqual(json.dumps(next(r for r in run.requests(only_open=False)
                                         if r["request_id"] == areq["request_id"]), sort_keys=True), old_req)
        self.assertEqual(len(log_events(run, "g1_revision_context_restored")), 1)
        self.assertTrue(run.ctx.log.verify()[0])

    def test_nothing_is_restored_when_the_output_is_not_empty(self):
        case, run, folder = self._to_g1()
        req = run.requests()[0]
        base_ref = {"key": "stage1/needs", "version": run.ctx.memory.latest_version("human", "stage1/needs")}
        self.assertEqual(run._g1_recovery_context(base_ref, req), (base_ref, req["issues"], None))

    def test_an_empty_output_not_from_the_latest_adjudication_is_not_restored(self):
        case, run, folder, req0, areq = self.old_failure()
        stuck = run.requests()[0]
        reqs = dict(run.coord.mem.get("human/requests"))
        reqs[areq["request_id"]] = dict(reqs[areq["request_id"]], status="withdrawn")  # no longer the resolved request
        run.coord.mem.put("human/requests", reqs)
        with self.assertRaises(DecisionError):
            run.precheck_adjudication(self.draft(areq, SAFE))


if __name__ == "__main__":
    unittest.main()
