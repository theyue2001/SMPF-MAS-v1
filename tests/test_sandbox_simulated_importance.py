"""Pilot-sandbox SIMULATED k fill for a failed condition-A run (fix branch of engine 0.11.3).

Synthetic fixtures and test doubles only; no model is called. The real A run stays failed; the fill exists only in a
forked DEVELOPMENT sandbox and is the agent's own AI candidate score, unchanged."""
import json
import shutil
import sqlite3
import unittest
from pathlib import Path

from smpf_mas import importance, sandbox
from smpf_mas import sandbox_simulated_importance as sim
from smpf_mas.agents.backends import ClaudeCodeTaskBackend
from smpf_mas.baseline import BaselineRun
from smpf_mas.cases import load_case
from smpf_mas.util import read_json, write_json

from tests.helpers import TmpCase
from tests.test_rules_v0107 import TestV0107Run, answer

SBX = dict(decision_id="RD-TEST-SIMK", approved_by="researcher-test", purpose="exercise A stage 2+ (test)")


class SimKBase(TmpCase):
    _case, _config = TestV0107Run._case, TestV0107Run._config

    def a_run(self, flagged=("UR02",), abstained=(), **cfg):
        """A condition-A run (handbook v0.10.7, DEVELOPMENT) whose AI k candidates for `flagged` are needs_review
        (score kept) and for `abstained` abstain; it fails at stage 2 with importance_missing."""
        folder = self._case()
        cfg.setdefault("evaluation_mode", "DEVELOPMENT")
        run = BaselineRun.create(load_case(folder), ClaudeCodeTaskBackend(), self._config(**cfg), self.runs)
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
                        if p["need_id"] in flagged:
                            p["status"] = "needs_review"
                        if p["need_id"] in abstained:
                            p.update(status="abstain", candidate_score=None, rationale=None, evidence_ids=[])
                Path(pk["output_path"]).write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
        return folder, run, res

    def fork(self, run, **kw):
        run.ctx.memory.close() if hasattr(run.ctx.memory, "close") else None
        return Path(sandbox.fork(run.run_dir, purpose="test", decision_id="RD-TEST-FORK", approved_by="researcher-test",
                                 **kw)["sandbox_dir"])

    def finish(self, sb, folder):
        run = BaselineRun.open(sb)
        res = run.advance()
        for _ in range(12):
            if res["status"] != "awaiting_agent":
                break
            for t in res["pending_agent_tasks"]:
                pk = read_json(t["packet_path"])
                Path(pk["output_path"]).write_text(json.dumps(answer(folder, pk), ensure_ascii=False), encoding="utf-8")
            res = run.advance()
        return run, res

    def mem(self, d, key):
        c = sqlite3.connect(f"file:{d}/memory.sqlite?mode=ro", uri=True)
        try:
            r = c.execute("select payload from entries where key=? order by version desc limit 1", (key,)).fetchone()
        finally:
            c.close()
        return json.loads(r[0]) if r else None


class TestSimulatedFill(SimKBase):
    def test_a_fails_without_the_fill_and_stays_failed(self):
        _, run, res = self.a_run()
        self.assertEqual(res["status"], "failed")
        self.assertIn("importance_missing", res["error"])
        self.assertEqual(run.v.get("stage2/qfd_calc")["importance_missing"], ["UR02"])

    def test_fill_takes_the_ai_candidate_unchanged_and_a_completes_in_the_sandbox_only(self):
        folder, run, _ = self.a_run(flagged=("UR02", "UR03"))
        parent = run.run_dir
        sb = self.fork(run)
        parent_before = sandbox.tree_hashes(parent)
        out = sim.apply(sb, **SBX)
        self.assertEqual(out["filled"], ["UR02", "UR03"])
        self.assertEqual(out["scores"], {"UR02": 3, "UR03": 3})  # the candidates' own score, not generated
        doc = read_json(sb / sim.FILE)
        self.assertTrue(doc["simulated"] and doc["not_a_person_rating"] and doc["not_formal_evaluation"])
        self.assertEqual(doc["signature"], sim.signature(doc["records"]))
        for r in doc["records"]:
            self.assertEqual((r["provenance"], r["review_status"], r["score_source"]),
                             (importance.PROV_SIM_FILL, importance.REVIEW_SIM_FILL, "ai_estimate"))
            self.assertEqual(r["score"], r["ai_candidate_score"])
            self.assertIn("SIMULATED", r["review_note"])
        run2, res = self.finish(sb, folder)
        self.assertEqual(res["status"], "completed", res)
        used = {r["need_id"]: r["provenance"] for r in run2.v.get("stage2/qfd_calc")["importance_used"]}
        self.assertEqual({k for k, v in used.items() if v == importance.PROV_SIM_FILL}, {"UR02", "UR03"})
        self.assertEqual(used["UR01"], "ai_candidate_unreviewed")  # clean candidates are unchanged from the plain A rule
        self.assertEqual(run2.v.get("stage2/qfd_calc")["status"], "ok")
        self.assertEqual(run2.v.get("human/importance") or [], [])  # no human channel was introduced into A
        self.assertTrue(sandbox.verify_log(sb)[0])
        events = [json.loads(x)["event_type"] for x in (sb / "execution_log.jsonl").read_text().splitlines()]
        self.assertLess(events.index("run_failed"), events.index("sandbox_simulated_importance_applied"))  # failure kept
        # the parent run: not one byte changed, still failed
        self.assertEqual(sandbox.tree_hashes(parent), parent_before)
        self.assertEqual(read_json(parent / "baseline_state.json")["status"], "failed")
        self.assertFalse((parent / sim.FILE).exists())

    def test_fairness_flags_the_simulated_k(self):
        from smpf_mas.evaluation.fairness import RunReader, fairness_from_profiles, run_profile
        folder, run, _ = self.a_run()
        sb = self.fork(run)
        sim.apply(sb, **SBX)
        self.finish(sb, folder)
        with RunReader(str(sb)) as r:
            prof = run_profile(r)
        self.assertEqual(prof["importance_k_provenance"], {"ai_candidate_simulated_fill": 1, "ai_candidate_unreviewed": 2})
        other = dict(prof, run_id="OTHER", run_dir="/other")
        rep = fairness_from_profiles({"A": prof, "B1": other})
        flagged = {c["id"] for c in rep["checks"] if c["status"] == "flag"} if "checks" in rep else set()
        self.assertIn("simulated_importance_in_A", flagged, rep)

    def test_fallback_seed_draws_only_for_urs_without_a_usable_candidate(self):
        import random
        folder, run, _ = self.a_run(flagged=("UR02",), abstained=("UR03",))
        sb = self.fork(run)
        out = sim.apply(sb, fallback_seed=20261130, **SBX)
        self.assertEqual(out["filled"], ["UR02", "UR03"])
        self.assertEqual(out["random_need_ids"], ["UR03"])
        self.assertEqual(out["scores"]["UR02"], 3)  # the valid candidate is still taken unchanged
        self.assertEqual(out["scores"]["UR03"], random.Random(20261130).randint(1, 5))  # one draw, fixed order, explicit seed
        self.assertEqual(out["generator"], sim.GENERATOR_COMBINED)
        doc = read_json(sb / sim.FILE)
        self.assertEqual(doc["signature"], sim.signature(doc["records"], doc["generator"]))
        by = {r["need_id"]: r for r in doc["records"]}
        self.assertEqual((by["UR03"]["provenance"], by["UR03"]["score_source"], by["UR03"]["evidence_ids"]),
                         (importance.PROV_SIM_RANDOM, "simulated_random", []))
        self.assertIsNone(by["UR03"]["ai_candidate_score"])
        self.assertEqual(by["UR02"]["provenance"], importance.PROV_SIM_FILL)
        run2, res = self.finish(sb, folder)
        self.assertEqual(res["status"], "completed", res)
        used = {r["need_id"]: r["provenance"] for r in run2.v.get("stage2/qfd_calc")["importance_used"]}
        self.assertEqual(used["UR03"], importance.PROV_SIM_RANDOM)
        self.assertEqual(used["UR01"], "ai_candidate_unreviewed")
        self.assertEqual(run2.v.get("human/importance") or [], [])

    def test_fairness_flags_the_seeded_random_k(self):
        from smpf_mas.evaluation.fairness import RunReader, fairness_from_profiles, run_profile
        folder, run, _ = self.a_run(abstained=("UR03",))
        sb = self.fork(run)
        sim.apply(sb, fallback_seed=7, **SBX)
        self.finish(sb, folder)
        with RunReader(str(sb)) as r:
            prof = run_profile(r)
        self.assertIn("random_simulated_fill", prof["importance_k_provenance"])
        rep = fairness_from_profiles({"A": prof, "B1": dict(prof, run_id="OTHER", run_dir="/other")})
        flagged = {c["id"] for c in rep["checks"] if c["status"] == "flag"} if "checks" in rep else set()
        self.assertIn("simulated_random_importance_in_A", flagged, rep)

    def test_altered_seeded_record_stops_a(self):
        folder, run, _ = self.a_run(abstained=("UR03",))
        sb = self.fork(run)
        sim.apply(sb, fallback_seed=7, **SBX)
        doc = read_json(sb / sim.FILE)
        for r in doc["records"]:
            if r["provenance"] == importance.PROV_SIM_RANDOM:
                r["score"] = 1 if r["score"] != 1 else 2
        write_json(sb / sim.FILE, doc)
        with self.assertRaises(sandbox.SandboxError):
            sim.load_for_run(sb, "A")


class TestRefusals(SimKBase):
    def assertRefused(self, d, text, **kw):
        with self.assertRaises(sandbox.SandboxError) as cm:
            sim.apply(d, **{**SBX, **kw})
        self.assertIn(text, str(cm.exception))

    def test_refused_in_a_formal_run_dir_nothing_written(self):
        _, run, _ = self.a_run()
        before = sandbox.tree_hashes(run.run_dir)
        self.assertRefused(run.run_dir, "not a pilot sandbox")
        self.assertEqual(sandbox.tree_hashes(run.run_dir), before)

    def test_refused_without_researcher_role_or_decision_id(self):
        _, run, _ = self.a_run()
        sb = self.fork(run)
        self.assertRefused(sb, "researcher", approver_role="synthetic_test_reviewer")
        self.assertRefused(sb, "decision_id", decision_id=" ")
        self.assertFalse((sb / sim.FILE).exists())

    def test_refused_outside_development_mode(self):
        _, run, _ = self.a_run()
        sb = self.fork(run)
        info = read_json(sb / "run.json")
        info["config"]["evaluation_mode"] = "FORMAL"
        info["config"]["formal_evaluation"] = True
        write_json(sb / "run.json", info)
        self.assertRefused(sb, "DEVELOPMENT")
        info["config"].pop("evaluation_mode")  # legacy undeclared is not DEVELOPMENT either
        info["config"]["formal_evaluation"] = False
        write_json(sb / "run.json", info)
        self.assertRefused(sb, "DEVELOPMENT")

    def test_refused_for_condition_b(self):
        case, run = self.mas(self._case(), condition="B1", config=self._config(evaluation_mode="DEVELOPMENT"),
                             backend=ClaudeCodeTaskBackend())
        run.close()
        sb = self.fork(run)
        self.assertRefused(sb, "only condition A")

    def test_abstained_candidate_is_never_filled_and_nothing_is_written(self):
        _, run, _ = self.a_run(flagged=("UR02",), abstained=("UR03",))
        sb = self.fork(run)
        state = (sb / "baseline_state.json").read_text()
        self.assertRefused(sb, "UR03")
        self.assertFalse((sb / sim.FILE).exists())
        self.assertEqual((sb / "baseline_state.json").read_text(), state)  # still failed

    def test_refused_when_the_run_did_not_fail_with_importance_missing(self):
        folder, run, _ = self.a_run()
        sb = self.fork(run)
        sim.apply(sb, **SBX)
        self.assertRefused(sb, "already applied")
        # a run that is not failed (fresh A, no failure) is refused too
        run3 = BaselineRun.create(load_case(folder), ClaudeCodeTaskBackend(), self._config(evaluation_mode="DEVELOPMENT"),
                                  self.tmp / "r3")
        sb3 = self.fork(run3)
        self.assertRefused(sb3, "failed with importance_missing")

    def test_altered_record_file_stops_a_and_feeds_no_k(self):
        folder, run, _ = self.a_run()
        sb = self.fork(run)
        sim.apply(sb, **SBX)
        doc = read_json(sb / sim.FILE)
        doc["records"][0]["score"] = 5  # a hand edit that would change k
        write_json(sb / sim.FILE, doc)
        with self.assertRaises(sandbox.SandboxError):
            sim.load_for_run(sb, "A")
        _, res = self.finish(sb, folder)
        self.assertEqual(res["status"], "failed")
        self.assertIn("simulated k records refused", res["error"])

    def test_record_file_in_a_formal_run_dir_is_an_error_not_ignored(self):
        _, run, _ = self.a_run()
        write_json(run.run_dir / sim.FILE, {"records": []})
        with self.assertRaises(sandbox.SandboxError):
            sim.load_for_run(run.run_dir, "A")
        self.assertEqual(sim.load_for_run(self.tmp, "A"), [])  # no file: ordinary runs read nothing


class TestCli(SimKBase):
    def test_cli_command_applies_and_reports(self):
        import io
        import contextlib
        from smpf_mas import cli
        _, run, _ = self.a_run()
        sb = self.fork(run)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = cli.main(["pilot-simulate-k", str(sb), "--decision-id", "RD-TEST-SIMK", "--approved-by", "researcher-test",
                           "--purpose", "test"])
        self.assertEqual(rc or 0, 0)
        self.assertEqual(json.loads(buf.getvalue())["filled"], ["UR02"])
        with self.assertRaises(SystemExit) as cm:
            cli.main(["pilot-simulate-k", str(run.run_dir), "--decision-id", "RD-X", "--approved-by", "r", "--purpose", "p"])
        self.assertIn("refused", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
