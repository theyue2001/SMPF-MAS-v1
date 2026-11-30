"""Pilot-sandbox SIMULATED SOC cells for a failed condition-A run (fix branch of engine 0.11.3).

Synthetic fixtures and test doubles only; no model is called. The real A run stays failed; the fill exists only in a
forked DEVELOPMENT sandbox, covers only the cells the A evaluator abstained on, and uses the existing seeded generator."""
import json
import unittest
from pathlib import Path

from smpf_mas import sandbox, simulate_soc
from smpf_mas import sandbox_simulated_importance as simk
from smpf_mas import sandbox_simulated_soc as sims
from smpf_mas.baseline import BaselineRun
from smpf_mas.util import read_json, write_json

from tests.helpers import SYN
from tests.test_rules_v0107 import answer
from tests.test_sandbox_simulated_importance import SimKBase

DEC = "RD-DEV-SIMK-CHAT-AUTH-20261123"  # a chat-authorisation id, not a ratified decision
SBX = dict(decision_id=DEC, approved_by="researcher-test", purpose="exercise A stage 3-4 (test)", seed=20261123)


class SimSocBase(SimKBase):
    def a_soc_run(self, abstain=None, null_dims=None, **cfg):
        """A (v0.10.7, DEVELOPMENT) whose SOC evaluator abstained: `abstain` = {DR: [dims set to null]}, optional
        `null_dims` = {DR: status} to also set the agent status. Fails at stage 3 with ratings_incomplete."""
        abstain = {"DR01": ["meaningfulness"], "DR02": ["comprehensibility", "manageability"]} if abstain is None else abstain
        folder = self._case()
        cfg.setdefault("evaluation_mode", "DEVELOPMENT")
        from smpf_mas.agents.backends import ClaudeCodeTaskBackend
        from smpf_mas.cases import load_case
        run = BaselineRun.create(load_case(folder), ClaudeCodeTaskBackend(), self._config(**cfg), self.runs)
        res = {}
        for _ in range(14):
            res = run.advance()
            if res["status"] != "awaiting_agent":
                break
            for t in res["pending_agent_tasks"]:
                pk = read_json(t["packet_path"])
                out = answer(folder, pk)
                if pk["task"] == "evaluate_soc":
                    for a in out["assessments"]:
                        for d in abstain.get(a["requirement_id"], []):
                            a["ratings"][d] = None
                        if (null_dims or {}).get(a["requirement_id"]):
                            a["status"] = null_dims[a["requirement_id"]]
                Path(pk["output_path"]).write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
        return folder, run, res


class TestSimulatedSoc(SimSocBase):
    def test_a_fails_at_stage3_without_the_fill(self):
        _, run, res = self.a_soc_run()
        self.assertEqual(res["status"], "failed")
        self.assertEqual(res["failed_stage"], "stage3")
        self.assertIn("ratings_incomplete", res["error"])

    def test_fill_covers_only_abstained_cells_with_the_seeded_generator_and_a_completes(self):
        folder, run, _ = self.a_soc_run()
        parent = run.run_dir
        sb = self.fork(run)
        before = sandbox.tree_hashes(parent)
        out = sims.apply(sb, **SBX)
        self.assertEqual(out["cells"], 3)  # DR01.meaningfulness + DR02 x2, nothing else
        doc = read_json(sb / sims.FILE)
        cells = [(r["requirement_id"], r["dimension"]) for r in doc["records"]]
        self.assertEqual(cells, [("DR01", "meaningfulness"), ("DR02", "comprehensibility"), ("DR02", "manageability")])
        expect, _ = simulate_soc.records_for_cells(cells, 20261123)  # the existing generator, same seed, same order
        self.assertEqual([r["rating"] for r in doc["records"]], [r["rating"] for r in expect])
        self.assertEqual((doc["generator"], doc["seed"], doc["generator_decision"], doc["decision_id"]),
                         ("uniform_int_1_7_seeded", 20261123, "RD-V0109-20261122", DEC))
        self.assertTrue(all(r["basis"] == "simulated" and r["rationale"].startswith("SIMULATED") for r in doc["records"]))
        run2, res = self.finish(sb, folder)
        self.assertEqual(res["status"], "completed", res)
        c3 = run2.v.get("stage3/soc_calc")
        self.assertEqual(c3["status"], "ok")
        # the agent's own numbers are untouched; only the simulated cells differ from null
        by = {a["requirement_id"]: a for a in run2.v.get("stage3/soc")["assessments"]}
        self.assertIsNone(by["DR01"]["ratings"]["meaningfulness"])  # the stored agent output is never rewritten
        self.assertEqual(c3["ratings"]["DR01"]["comprehensibility"], by["DR01"]["ratings"]["comprehensibility"])
        self.assertEqual(c3["ratings"]["DR01"]["meaningfulness"], doc["records"][0]["rating"])
        self.assertEqual(c3["simulated_soc_fill"]["cells"], ["DR01.meaningfulness", "DR02.comprehensibility",
                                                             "DR02.manageability"])
        self.assertEqual(c3["rating_provenance"]["DR01"]["meaningfulness"]["source"], sims.SOURCE)
        self.assertEqual(c3["rating_provenance"]["DR01"]["comprehensibility"]["source"], "candidate")
        self.assertEqual(c3["rating_provenance"]["DR03"]["meaningfulness"]["source"], "candidate")
        self.assertEqual(run2.v.get("human/importance") or [], [])  # no human channel added to A
        ev = [json.loads(x)["event_type"] for x in (sb / "execution_log.jsonl").read_text().splitlines()]
        self.assertLess(ev.index("run_failed"), ev.index("sandbox_simulated_soc_applied"))
        self.assertTrue(sandbox.verify_log(sb)[0])
        self.assertEqual(sandbox.tree_hashes(parent), before)  # the real A run: not a byte changed, still failed
        self.assertEqual(read_json(parent / "baseline_state.json")["status"], "failed")
        self.assertFalse((parent / sims.FILE).exists())

    def test_same_seed_same_values_other_seed_other_stream(self):
        _, run, _ = self.a_soc_run()
        a, b = self.fork(run, label="SBX01"), self.fork(run, label="SBX02")
        sims.apply(a, **SBX)
        sims.apply(b, **{**SBX, "seed": 7})
        ra, rb = (read_json(d / sims.FILE) for d in (a, b))
        self.assertEqual(ra["signature"], simulate_soc.signature_of(ra["records"]))
        self.assertNotEqual(ra["signature"], rb["signature"])

    def test_works_together_with_the_simulated_k_fill(self):
        folder, run, _ = self.a_run(flagged=("UR02",))  # k first: A fails at stage 2
        sb = self.fork(run)
        simk.apply(sb, decision_id=DEC, approved_by="researcher-test", purpose="t")
        run2, res = self.finish(sb, folder)
        self.assertEqual(res["status"], "completed")  # the plain evaluator answer has no abstention: no SOC fill needed
        self.assertIn("refused", self.refusal(sb))

    def refusal(self, sb):
        try:
            sims.apply(sb, **SBX)
        except sandbox.SandboxError as exc:
            return str(exc)
        return ""

    def test_fairness_flags_the_simulated_soc(self):
        from smpf_mas.evaluation.fairness import RunReader, fairness_from_profiles, run_profile
        folder, run, _ = self.a_soc_run()
        sb = self.fork(run)
        sims.apply(sb, **SBX)
        self.finish(sb, folder)
        with RunReader(str(sb)) as r:
            prof = run_profile(r)
        self.assertEqual(prof["simulated_soc_fill_cells"], 3)
        rep = fairness_from_profiles({"A": prof, "B1": dict(prof, run_id="OTHER", run_dir="/other")})
        self.assertIn("simulated_soc_in_A", {c["id"] for c in rep["checks"] if c["status"] == "flag"})


class TestRefusals(SimSocBase):
    def assertRefused(self, d, text, **kw):
        with self.assertRaises(sandbox.SandboxError) as cm:
            sims.apply(d, **{**SBX, **kw})
        self.assertIn(text, str(cm.exception))

    def test_refused_in_a_formal_run_dir_nothing_written(self):
        _, run, _ = self.a_soc_run()
        before = sandbox.tree_hashes(run.run_dir)
        self.assertRefused(run.run_dir, "not a pilot sandbox")
        self.assertEqual(sandbox.tree_hashes(run.run_dir), before)

    def test_refused_without_researcher_decision_id_or_explicit_seed(self):
        _, run, _ = self.a_soc_run()
        sb = self.fork(run)
        self.assertRefused(sb, "researcher", approver_role="synthetic_test_reviewer")
        self.assertRefused(sb, "decision_id", decision_id="")
        self.assertRefused(sb, "seed", seed=None)
        self.assertRefused(sb, "seed", seed=True)
        self.assertFalse((sb / sims.FILE).exists())

    def test_refused_outside_development_mode(self):
        _, run, _ = self.a_soc_run()
        sb = self.fork(run)
        info = read_json(sb / "run.json")
        info["config"].update(evaluation_mode="FORMAL", formal_evaluation=True)
        write_json(sb / "run.json", info)
        self.assertRefused(sb, "DEVELOPMENT")

    def test_refused_for_condition_b(self):
        from smpf_mas.agents.backends import ClaudeCodeTaskBackend
        case, run = self.mas(self._case(), condition="B1", config=self._config(evaluation_mode="DEVELOPMENT"),
                             backend=ClaudeCodeTaskBackend())
        run.close()
        self.assertRefused(self.fork(run), "only condition A")

    def test_refused_when_a_failed_for_another_reason(self):
        _, run, _ = self.a_run()  # failed at stage 2 (importance_missing), not at stage 3
        sb = self.fork(run)
        self.assertRefused(sb, "failed at stage 3")

    def test_refused_when_a_dr_is_blocked_by_status_not_by_a_missing_cell(self):
        _, run, _ = self.a_soc_run(abstain={"DR01": ["meaningfulness"]}, null_dims={"DR03": "abstain"})
        sb = self.fork(run)
        state = (sb / "baseline_state.json").read_text()
        self.assertRefused(sb, "DR03")
        self.assertFalse((sb / sims.FILE).exists())
        self.assertEqual((sb / "baseline_state.json").read_text(), state)

    def test_refused_when_applied_twice(self):
        _, run, _ = self.a_soc_run()
        sb = self.fork(run)
        sims.apply(sb, **SBX)
        self.assertRefused(sb, "already applied")

    def test_altered_record_file_stops_a_and_feeds_no_rating(self):
        folder, run, _ = self.a_soc_run()
        sb = self.fork(run)
        sims.apply(sb, **SBX)
        doc = read_json(sb / sims.FILE)
        doc["records"][0]["rating"] = 7 if doc["records"][0]["rating"] != 7 else 1
        write_json(sb / sims.FILE, doc)
        with self.assertRaises(sandbox.SandboxError):
            sims.load_for_run(sb, "A")
        _, res = self.finish(sb, folder)
        self.assertEqual(res["status"], "failed")
        self.assertIn("simulated SOC records refused", res["error"])

    def test_record_file_outside_a_sandbox_is_an_error_not_ignored(self):
        _, run, _ = self.a_soc_run()
        write_json(run.run_dir / sims.FILE, {"records": []})
        with self.assertRaises(sandbox.SandboxError):
            sims.load_for_run(run.run_dir, "A")
        self.assertIsNone(sims.load_for_run(self.tmp, "A"))


class TestGeneratorRefactor(unittest.TestCase):
    def test_records_for_cells_matches_the_documented_generator(self):
        cells = [("DR02", "manageability"), ("DR01", "meaningfulness"), ("DR01", "comprehensibility")]
        recs, src = simulate_soc.records_for_cells(cells, 20261123)
        self.assertEqual([(r["requirement_id"], r["dimension"]) for r in recs],
                         [("DR01", "comprehensibility"), ("DR01", "meaningfulness"), ("DR02", "manageability")])
        import random
        rng = random.Random(20261123)
        self.assertEqual([r["rating"] for r in recs], [rng.randint(1, 7) for _ in range(3)])
        self.assertEqual(src, {"carried_over": 0, "generated": 3})


class TestCli(SimSocBase):
    def test_cli_command_applies_and_refuses_the_formal_run(self):
        import contextlib
        import io
        from smpf_mas import cli
        _, run, _ = self.a_soc_run()
        sb = self.fork(run)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = cli.main(["pilot-simulate-soc", str(sb), "--decision-id", DEC, "--approved-by", "researcher-test",
                           "--purpose", "test", "--seed", "20261123"])
        self.assertEqual(rc or 0, 0)
        self.assertEqual(json.loads(buf.getvalue())["cells"], 3)
        with self.assertRaises(SystemExit) as cm:
            cli.main(["pilot-simulate-soc", str(run.run_dir), "--decision-id", DEC, "--approved-by", "r", "--purpose", "p",
                      "--seed", "1"])
        self.assertIn("refused", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
