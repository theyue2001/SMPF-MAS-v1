"""Engine 0.20.1-0.20.4, R3 C (acceptance): defects the live semantic acceptance run found, kept fixed.

1. An R3 config without `semantic_qc` created a B1 run with no quality-checker round at all (R3_03 多代理系統操作規則:
   at least one independent QC round per stage, semantic QC recorded apart from the hard rules). The R3 test helper
   never answered a semantic_qc packet, so B3-B7 never exercised it.
2. With semantic QC on, the G3 QC packet could be blocked by the outbound identifier check: the stage-3 note listed the
   consensus exchange IDs, whose hash digits can read as a long digit sequence (it depends on the hash).
3. After a person's decision recorded with --no-advance, `next-actions` listed nothing for a running run, so a
   dispatcher that follows the loop strictly stopped (it now lists `advance`).
4. A person's request_revision re-ran the whole stage without an R04 scope: the live need structurer renumbered every
   UR and changed a core status the decision had not named, and the Gate adopted it. Now a same-stage return that
   names issue_ids is bound to their items, and the Gate refuses changes outside them.
5. A scoped revision packet (person's or automatic return) carried the scope but not the bound base output, so the live
   need structurer could not keep the other items unchanged and wrote nothing; the base now travels as previous_output.
6. The audit mirror path was recomputed from the calling engine copy's environment: the person-side consensus import
   ran with the repository engine on a run created inside a package, opened a second mirror elsewhere, and the next
   check marked the run PROVENANCE_COMPROMISED although no output had changed. The path recorded at creation is used.
Everything runs the real engine on the synthetic case with the R3 engineering config.
"""
import json
import unittest
from pathlib import Path

from smpf_mas.agents.backends import ClaudeCodeTaskBackend
from smpf_mas.evidence import pii_flags
from smpf_mas.workflow import validate_config

from tests.test_r3_b3 import _DROP, r3cfg
from tests.test_r3_b7 import Base


class SemanticQcRequired(unittest.TestCase):
    def test_r3_config_without_semantic_qc_is_refused(self):
        for value in (_DROP, False):
            with self.assertRaises(ValueError) as cm:
                validate_config(r3cfg(semantic_qc=value))
            self.assertIn("R3 needs semantic_qc true", str(cm.exception))
        for value in (None, "yes"):  # the config schema already refuses a non-boolean
            with self.assertRaises(ValueError):
                validate_config(r3cfg(semantic_qc=value))
        validate_config(r3cfg())  # the engineering config carries it


class LiveDefectsStayFixed(Base):
    def test_b1_has_a_qc_round_at_g1_g2_g3_and_no_packet_is_blocked(self):
        folder = self.folder()
        b1, st = self.complete_b1(folder)
        self.assertEqual(st["status"], "completed", st)
        ev = self.events(b1)
        qc_gates = {e.get("gate_id") or (e.get("details") or {}).get("gate_id") for e in ev
                    if e["event_type"] == "agent_task_pending" and (e.get("details") or {}).get("task") == "semantic_qc"}
        qc_gates |= {json.loads(p.read_text(encoding="utf-8"))["inputs"]["gate_id"]
                     for p in (b1.run_dir / "agent_tasks").glob("quality_checker__semantic_qc__*/task.json")}
        self.assertLessEqual({"G1", "G2", "G3"}, qc_gates)
        blocked = [e for e in ev if e["event_type"] == "backend_call"
                   and (e.get("details") or {}).get("provenance") == "blocked"]
        self.assertEqual(blocked, [])
        soc = b1.ctx.memory.view("human").get("stage3/soc")
        note = " ".join(soc["uncertainties"])
        self.assertNotIn("XSIM-", note)
        self.assertEqual(pii_flags(note), [])
        self.assertTrue(any(e["event_type"] == "user_consensus_applied" and (e.get("details") or {}).get("sources")
                            for e in ev))  # the exchange IDs stay in the log
        b1.close()

    def test_a_no_packet_is_blocked(self):
        folder = self.folder()
        a = self.new_a(folder)
        res = self.drive_a(a, folder)
        self.assertEqual(res["status"], "completed", res)
        blocked = [e for e in self.events(a) if e["event_type"] == "backend_call"
                   and (e.get("details") or {}).get("provenance") == "blocked"]
        self.assertEqual(blocked, [])


    def test_a_running_run_after_a_decision_lists_advance(self):
        from smpf_mas.runs import next_actions

        def flag(task, out):
            if task == "structure_needs":
                out["needs"][0]["status"] = "needs_review"
        folder = self.folder()
        case, b1 = self.mas(folder, config=r3cfg(), backend=ClaudeCodeTaskBackend())
        st = self.pump_b1(b1, folder, edit=flag)
        self.assertEqual((st["status"], st["phase"]), ("awaiting_human", "G1"), st)
        req = b1.requests()[0]
        b1.submit_decision({"request_id": req["request_id"], "decision": "accept", "reviewer_id": "t",
                            "reviewer_role": "synthetic_test_reviewer", "rationale": "test", "channel": "test",
                            "issue_ids": [i["issue_id"] for i in req["issues"] if i["waivable"]]})
        run_dir = b1.run_dir
        b1.close()
        na = next_actions(run_dir)
        self.assertEqual(na["status"], "running")
        self.assertEqual([a["type"] for a in na["actions"]], ["advance"])


    def test_a_persons_return_is_bound_to_the_issues_it_names(self):
        state = {"n": 0}

        def edit(task, out):
            if task != "structure_needs":
                return
            state["n"] += 1
            if state["n"] == 1:
                out["needs"][1]["status"] = "needs_review"  # UR02: the person returns it
            elif state["n"] == 2:  # the re-run also rewrites UR01: outside the person's scope
                out["needs"][0]["text"] += "（改寫）"
        folder = self.folder()
        case, b1 = self.mas(folder, config=r3cfg(), backend=ClaudeCodeTaskBackend())
        st = self.pump_b1(b1, folder, edit=edit)
        self.assertEqual((st["status"], st["phase"]), ("awaiting_human", "G1"), st)
        req = b1.requests()[0]
        named = [i["issue_id"] for i in req["issues"] if i["subject"] == "UR02"]
        self.assertTrue(named)
        base = {"request_id": req["request_id"], "decision": "request_revision", "reviewer_id": "t",
                "reviewer_role": "synthetic_test_reviewer", "rationale": "fix UR02 only", "channel": "test"}
        with self.assertRaisesRegex(Exception, "not issues of request"):
            b1.submit_decision(dict(base, issue_ids=["no-such-issue"]))
        b1.submit_decision(dict(base, issue_ids=named))
        bound = [e for e in self.events(b1, "r3_revision_scope_bound")]
        self.assertEqual(bound[-1]["details"]["allowed_items"], ["UR02"])
        st = self.pump_b1(b1, folder, edit=edit, rounds=4)
        packets = [json.loads((p / "task.json").read_text(encoding="utf-8"))
                   for p in (b1.run_dir / "agent_tasks").iterdir()]
        scoped = sorted((p for p in packets if p["task"] == "structure_needs" and "revision_scope" in p["inputs"]),
                        key=lambda p: (p["attempt"], p["created_at"]))
        self.assertTrue(scoped)
        self.assertEqual(scoped[0]["inputs"]["revision_scope"]["allowed_items"], ["UR02"])
        base = b1.ctx.memory.get("human", case.case_id, "stage1/needs", 1)
        prev = scoped[0]["inputs"]["previous_output"]  # the bound base travels with the packet, without stamps
        self.assertEqual([n["need_id"] for n in prev["needs"]], [n["need_id"] for n in base["needs"]])
        self.assertFalse({"r3_revision_scope", "r3_deep_review", "targeted_revision"} & set(prev))
        self.assertNotIn("content_sha256", json.dumps(scoped[0]["inputs"]))
        self.assertFalse([p for p in packets if p["task"] == "context_analysis" and p["attempt"] > 1])
        g1 = b1.ctx.memory.get("human", case.case_id, "gate/G1/report")
        oos = [(i["subject"], i["severity"], i["waivable"]) for i in g1["issues"]
               if i["code"] == "R3_REVISION_OUT_OF_SCOPE"]
        self.assertEqual(oos, [("UR01", "return", False)])
        b1.close()

    def test_a_return_without_issue_ids_stays_a_whole_stage_revision(self):
        def flag(task, out):
            if task == "structure_needs":
                out["needs"][1]["status"] = "needs_review"
        folder = self.folder()
        case, b1 = self.mas(folder, config=r3cfg(), backend=ClaudeCodeTaskBackend())
        st = self.pump_b1(b1, folder, edit=flag)
        req = b1.requests()[0]
        b1.submit_decision({"request_id": req["request_id"], "decision": "request_revision", "reviewer_id": "t",
                            "reviewer_role": "synthetic_test_reviewer", "rationale": "redo", "channel": "test"})
        self.assertEqual(self.events(b1, "r3_revision_scope_bound"), [])
        b1.close()


    def test_the_mirror_recorded_at_creation_is_used_whoever_calls(self):
        import os
        import tempfile
        from smpf_mas import control
        from smpf_mas.runs import open_run
        folder = self.folder()
        case, b1 = self.mas(folder, config=r3cfg(), backend=ClaudeCodeTaskBackend())
        st = self.pump_b1(b1, folder, rounds=3)  # some packets consumed under the first audit root
        run_dir = b1.run_dir
        with control.RunControl(run_dir, read_only=True) as rc:
            first = rc.mirror().path
        b1.close()
        self.assertTrue(first.is_file())
        old = os.environ.get("SMPF_AUDIT_ROOT")
        other = tempfile.mkdtemp(prefix="smpf_other_audit_")
        os.environ["SMPF_AUDIT_ROOT"] = other  # another engine copy / terminal with a different audit root
        try:
            run = open_run(run_dir)
            for _ in range(10):
                st = run.advance()
                if st["status"] == "waiting_user_rating":
                    from tests.r3_helpers import fill_consensus
                    fill_consensus(run)
                    continue
                if st["status"] != "awaiting_agent":
                    break
                for t in st["pending_tasks"]:
                    from tests.helpers import submit_output
                    from tests.r3_helpers import answer
                    pk = json.loads(open(t["packet_path"], encoding="utf-8").read())
                    submit_output(pk, json.dumps(answer(folder, pk), ensure_ascii=False), encoding="utf-8")
            run.close()
            res = control.verify_run(run_dir)
            self.assertEqual(res["problems"], [], res)
            self.assertFalse(any(Path(other).rglob("*_mirror.jsonl")))  # nothing written to the other root
            with control.RunControl(run_dir, read_only=True) as rc:
                self.assertEqual(rc.mirror().path, first)
        finally:
            if old is None:
                os.environ.pop("SMPF_AUDIT_ROOT", None)
            else:
                os.environ["SMPF_AUDIT_ROOT"] = old


if __name__ == "__main__":
    unittest.main()
