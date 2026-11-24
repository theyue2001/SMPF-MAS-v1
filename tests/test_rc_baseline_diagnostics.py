"""ENG-RC-DIAG-20261123 (R2 pilot root cause, condition A). A uses only `valid` k candidates: a `needs_review` one is
never turned into a score (importance.py, OD-25/OD-28), so A fails at stage2_calc whenever its own agent flags a k.
That is the intended baseline limitation, not a defect. What was missing is the reason in the failure record: a
reader had to replay the run to learn which candidates were flagged. These tests pin BOTH facts: the failure stays
(nothing is filled, accepted or defaulted) and the record now says why."""
import json
from pathlib import Path

from smpf_mas.agents.backends import ClaudeCodeTaskBackend
from smpf_mas.baseline import BaselineRun
from smpf_mas.cases import load_case
from smpf_mas.util import read_json

from tests.helpers import SYN, SYN_CONFIG, TmpCase, log_events
from tests.test_v0108 import V8, answer


class TestConditionAFailureReasons(TmpCase):
    def _run(self, flag):
        def unrated(files):
            for n in files["structured_needs.json"]:
                n["importance"] = None
        folder = self.variant(SYN[0], "a_diag", unrated)
        cfg = dict(read_json(SYN_CONFIG), handbook_rules=V8, config_id="TEST-RC-DIAG")
        run = BaselineRun.create(load_case(folder), ClaudeCodeTaskBackend(), cfg, self.runs)
        res = {}
        for _ in range(12):
            res = run.advance()
            if res["status"] != "awaiting_agent":
                break
            for t in res["pending_agent_tasks"]:
                pk = read_json(t["packet_path"])
                out = answer(folder, pk)
                if pk["task"] == "assess_importance":
                    for p in out["proposals"]:
                        if p["need_id"] in flag:
                            p["status"] = "needs_review"
                            p["uncertainty_note"] = "only one participant states this need"
                Path(pk["output_path"]).write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
        return run, res

    def test_flagged_k_still_fails_the_baseline_and_is_never_filled(self):
        run, res = self._run({"UR02"})
        self.assertEqual(res["status"], "failed")
        self.assertEqual(res["failed_stage"], "stage2")
        calc_out = run.ctx.memory.get("human", run.ctx.case_id, "stage2/qfd_calc")
        self.assertEqual(calc_out["status"], "importance_missing")
        self.assertEqual(calc_out["importance_missing"], ["UR02"])
        self.assertIsNone(calc_out["h"])                                  # nothing was calculated or defaulted

    def test_the_failure_record_names_the_candidate_status_and_note_but_not_the_score(self):
        run, res = self._run({"UR02", "UR03"})
        ev = log_events(run, "importance_missing_detail")
        self.assertEqual(len(ev), 1)
        d = ev[0]["details"]
        self.assertEqual(d["missing_k"], ["UR02", "UR03"])
        self.assertEqual({u: r["candidate_status"] for u, r in d["reasons"].items()},
                         {"UR02": "needs_review", "UR03": "needs_review"})
        self.assertEqual(d["reasons"]["UR02"]["note"], "only one participant states this need")
        self.assertNotIn("score", json.dumps(d["reasons"]).lower())
        self.assertIn("candidate_status", str(res.get("error") or res))

    def test_no_flagged_candidate_no_failure_record(self):
        run, res = self._run(set())
        self.assertEqual(res["status"], "completed")
        self.assertEqual(log_events(run, "importance_missing_detail"), [])
