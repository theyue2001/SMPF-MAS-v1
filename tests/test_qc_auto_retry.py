"""HIL-reduction P2b: engine-run retry of a semantic QC that did not complete (config semantic_qc_auto_retries).
It waives nothing, records no human decision, is bounded (max 2 per gate and output version), is off by default."""
import json
from pathlib import Path

from smpf_mas.agents.backends import ClaudeCodeTaskBackend
from smpf_mas.util import read_json

from tests.helpers import SYN, TmpCase, log_events
from tests.test_phase3_claude_code import Driver, fixture_answer


class TestAutoRetry(TmpCase):
    def _drive(self, cfg, bad_qc_runs):
        case, run = self.mas(SYN[0], config=dict({"semantic_qc": True}, **cfg), backend=ClaudeCodeTaskBackend())
        st, seen = run.advance(), {"qc": 0}
        while st["status"] == "awaiting_agent":
            for t in st["pending_tasks"]:
                pk = read_json(t["packet_path"])
                ans = fixture_answer(SYN[0], pk)
                if pk["task"] == "semantic_qc" and pk["inputs"]["gate_id"] == "G1":
                    seen["qc"] += 1
                    if seen["qc"] <= bad_qc_runs:
                        ans["checklist_results"] = ans["checklist_results"][:-1]  # incomplete ledger
                Path(pk["output_path"]).write_text(json.dumps(ans, ensure_ascii=False), encoding="utf-8")
            st = run.advance()
        return case, run, st, seen

    def test_off_by_default_person_is_asked(self):
        case, run, st, seen = self._drive({}, 1)
        self.assertEqual((st["phase"], st["status"]), ("G1", "awaiting_human"))
        self.assertEqual({i["code"] for i in run.requests()[0]["issues"]}, {"SEMANTIC_QC_NOT_PERFORMED"})
        self.assertFalse(log_events(run, "semantic_qc_auto_retry"))

    def test_one_fault_is_retried_without_a_person(self):
        case, run, st, seen = self._drive({"semantic_qc_auto_retries": 2}, 1)
        self.assertNotEqual((st["phase"], st["status"]), ("G1", "awaiting_human"))
        self.assertEqual(seen["qc"], 2)
        self.assertEqual(len(log_events(run, "semantic_qc_auto_retry")), 1)
        self.assertEqual(len(run.ctx.memory.get("human", case.case_id, "human/decisions") or []), 0)
        self.assertFalse(run.ctx.memory.view("human").get("workflow/waivers"))
        self.assertEqual(run.ctx.memory.view("human").get("gate/G1/semantic_qc")["status"], "completed")
        self.assertTrue(run.ctx.log.verify()[0])

    def test_bounded_at_two_then_a_person_decides(self):
        case, run, st, seen = self._drive({"semantic_qc_auto_retries": 2}, 99)
        self.assertEqual((st["phase"], st["status"]), ("G1", "awaiting_human"))
        self.assertEqual(seen["qc"], 3)  # first review + 2 automatic retries
        self.assertEqual(len(log_events(run, "semantic_qc_auto_retry")), 2)
        req = run.requests()[0]
        self.assertEqual({i["code"] for i in req["issues"]}, {"SEMANTIC_QC_NOT_PERFORMED"})
        self.assertNotIn("accept", req["allowed_decisions"])  # still not waivable

    def test_limit_one(self):
        case, run, st, seen = self._drive({"semantic_qc_auto_retries": 1}, 99)
        self.assertEqual(seen["qc"], 2)
        self.assertEqual((st["phase"], st["status"]), ("G1", "awaiting_human"))

    def test_blocked_transfer_is_not_retried_by_the_engine(self):
        from unittest import mock
        from smpf_mas.agents import backends
        real = backends.guard_external_transfer

        def guard(task):
            if task.task == "semantic_qc":
                raise backends.ExternalTransferBlocked("authorization")
            return real(task)
        case, run = self.mas(SYN[0], config={"semantic_qc": True, "semantic_qc_auto_retries": 2},
                             backend=ClaudeCodeTaskBackend())
        drv = Driver(SYN[0])
        with mock.patch.object(backends, "guard_external_transfer", guard):
            st = run.advance()
            while st["status"] == "awaiting_agent":
                drv.answer_pending(st["pending_tasks"])
                st = run.advance()
        self.assertEqual((st["phase"], st["status"]), ("G1", "awaiting_human"))
        self.assertFalse(log_events(run, "semantic_qc_auto_retry"))
