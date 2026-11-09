"""Phase 2 integration: both synthetic cases end-to-end under B1, B2 and A."""
import unittest
from pathlib import Path

from smpf_mas import calc
from smpf_mas.agents.backends import FileBackend, NullBackend
from smpf_mas.baseline import run_single_llm
from smpf_mas.cases import load_case
from smpf_mas.execlog import ExecutionLog
from smpf_mas.experiment import run_experiment
from smpf_mas.reviewer import SyntheticOnlyError, review_until_blocked
from smpf_mas.trace import trace_requirement
from smpf_mas.util import ROOT, read_json
from smpf_mas.workflow import MASRun

from tests.helpers import SYN, SYN_CONFIG, TmpCase, assert_matches_golden, log_events, test_decision

GATES = ["G1", "G2", "G3", "G4"]


class TestFullMAS(TmpCase):
    def run_case(self, folder, condition="B1", method="multiplicative_step12"):
        case, run = self.mas(folder, condition)
        review_until_blocked(run, case, method_decision=test_decision(case, method))
        return case, run

    def test_both_synthetic_cases_complete_and_match_golden(self):
        for folder in SYN:
            with self.subTest(case=folder.name):
                case, run = self.run_case(folder)
                st = run.state()
                self.assertEqual(st["status"], "completed")
                mem = run.ctx.memory
                pri = mem.get("human", case.case_id, "stage4/prioritization")
                assert_matches_golden(self, pri["requirements"], folder)
                self.assertEqual(pri["final_method"], "multiplicative_step12")
                final = mem.get("human", case.case_id, "stage4/final_selection")
                expected = [r["requirement_id"] for r in calc.apply_method_decision(
                    pri["requirements"], test_decision(case, "multiplicative_step12"))]
                self.assertEqual(final["ordered_requirement_ids"], expected)
                # gates passed in order, each after QC
                passes = [e["gate_id"] for e in log_events(run, "gate_pass")]
                self.assertEqual(passes, GATES)
                # every revalidation happened at the same gate that escalated
                for e in log_events(run, "human_decision"):
                    self.assertIn(e["gate_id"], GATES)
                self.assertGreaterEqual(len(log_events(run, "gate_revalidation")), 4)
                ok, problems = run.ctx.log.verify()
                self.assertTrue(ok, problems)

    def test_all_seven_roles_act_with_their_own_permissions(self):
        case, run = self.run_case(SYN[0])
        agent_runs = {e["agent_id"] for e in log_events(run, "agent_run")}
        self.assertEqual(agent_runs, {"context_analyst", "need_structurer", "qfd_translator",
                                      "soc_evaluator", "prioritizer"})
        self.assertTrue(all(e["agent_id"] == "quality_checker" for e in log_events(run, "gate_check")))
        self.assertTrue(all(e["agent_id"] == "coordinator" for e in log_events(run, "gate_pass")))
        writers = {}
        for row in run.ctx.memory._db.execute("SELECT key, writer FROM entries"):
            writers.setdefault(row[0].split("/")[0] + "/" + row[0].split("/")[1], set()).add(row[1])
        self.assertEqual(writers["stage1/needs"], {"need_structurer"})
        self.assertEqual(writers["stage2/requirements"], {"qfd_translator"})
        self.assertEqual(writers["stage3/soc"], {"soc_evaluator"})
        self.assertEqual(writers["stage4/prioritization"], {"prioritizer"})
        self.assertEqual(writers["stage2/qfd_calc"], {"deterministic_calculator"})
        self.assertEqual(writers["human/method_decision"], {"human"})
        self.assertTrue(all(w == {"coordinator"} for k, w in writers.items() if k.startswith("approved/")))
        self.assertTrue(all(w == {"quality_checker"} for k, w in writers.items() if k.startswith("gate/")))
        # backend outputs are marked as fixture provenance, never as approvals
        calls = log_events(run, "backend_call")
        self.assertTrue(calls and all(c["details"]["provenance"] == "synthetic_fixture" for c in calls))

    def test_b2_ablation_changes_only_supplementary_retrieval(self):
        case, b1 = self.run_case(SYN[1], "B1")
        _, b2 = self.run_case(SYN[1], "B2")
        r1 = b1.ctx.memory.get("human", case.case_id, "stage4/prioritization")["requirements"]
        r2 = b2.ctx.memory.get("human", case.case_id, "stage4/prioritization")["requirements"]
        self.assertEqual(r1, r2)
        self.assertTrue(log_events(b1, "memory_retrieval"))
        self.assertFalse(log_events(b1, "memory_retrieval_ablated"))
        self.assertTrue(log_events(b2, "memory_retrieval_ablated"))
        self.assertFalse(log_events(b2, "memory_retrieval"))
        # all other mechanisms still present in B2
        self.assertEqual([e["gate_id"] for e in log_events(b2, "gate_pass")], GATES)
        self.assertTrue(log_events(b2, "human_decision"))
        self.assertNotEqual(b1.run_dir, b2.run_dir)

    def test_trace_requirement_to_source(self):
        case, run = self.run_case(SYN[0])
        t = trace_requirement(run.ctx, "DR01")
        self.assertEqual([n["need_id"] for n in t["linked_needs"]], ["UR01", "UR02"])
        locs = {e["source_locator"] for n in t["linked_needs"] for e in n["evidence"]}
        self.assertEqual(locs, {"SYNTHETIC:synthetic_01:line_1", "SYNTHETIC:synthetic_01:line_2"})
        self.assertEqual(t["qfd_raw_h"], 39)
        self.assertEqual(t["scores_and_ranks"]["qfd_only_rank"], 2)

    def test_run_can_be_reopened_from_disk(self):
        case, run = self.mas(SYN[0])
        review_until_blocked(run, case)
        reopened = MASRun.open(run.run_dir, FileBackend(case.fixture_dir, "synthetic_fixture"))
        self.assertEqual(reopened.state()["phase"], "G4")
        reopened.submit_decision({"request_id": reopened.requests()[0]["request_id"], "decision": "provide_input",
                                  "reviewer_id": "t", "reviewer_role": "synthetic_test_reviewer",
                                  "rationale": "test", "channel": "test",
                                  "payload": {"method_decision": test_decision(case)}})
        self.assertEqual(reopened.advance()["status"], "completed")


class TestBaselineAndExperiment(TmpCase):
    def test_single_llm_baseline_same_infrastructure(self):
        cfg = read_json(SYN_CONFIG)
        for folder in SYN:
            with self.subTest(case=folder.name):
                case = load_case(folder)
                res = run_single_llm(case, FileBackend(case.fixture_dir, "synthetic_fixture"), cfg, self.runs)
                self.assertEqual(res["status"], "completed")
                assert_matches_golden(self, res["rankings"], folder)
                self.assertIsNone(res["final_method"])  # no human decision -> no final method
                run_dir = Path(res["run_dir"])
                info = read_json(run_dir / "run.json")
                log = ExecutionLog(run_dir / "execution_log.jsonl", info["run_id"], "A", case.case_id)
                types = {e["event_type"] for e in log.read()}
                self.assertNotIn("gate_check", types)
                self.assertNotIn("escalate_to_human", types)
                self.assertIn("handoff_validation", types)
                self.assertEqual({e["agent_id"] for e in log.read() if e["event_type"] == "agent_run"}, {"single_llm"})
                self.assertEqual(info["input_hash"], case.input_hash)

    def test_baseline_without_preapproved_weights_fails_honestly(self):
        case = load_case(SYN[0])
        res = run_single_llm(case, FileBackend(case.fixture_dir, "synthetic_fixture"), {}, self.runs)
        self.assertEqual((res["status"], res["failed_stage"]), ("failed", "stage3"))

    def test_experiment_shares_inputs_and_config(self):
        case = load_case(SYN[1])
        cfg = read_json(SYN_CONFIG)
        out = run_experiment(case, lambda: FileBackend(case.fixture_dir, "synthetic_fixture"), cfg, self.runs,
                             reviewer=lambda run: review_until_blocked(run, case))
        self.assertTrue(out["same_inputs_and_config"])
        self.assertEqual(out["results"]["A"]["status"], "completed")
        # MAS conditions stop at the design-team decision (none was given)
        self.assertEqual(out["results"]["B1"]["phase"], "G4")
        self.assertEqual(out["rank_vectors"]["A"], out["rank_vectors"]["B1"])
        self.assertEqual(out["rank_vectors"]["B1"], out["rank_vectors"]["B2"])
        dirs = {r["run_dir"] for r in out["results"].values()}
        self.assertEqual(len(dirs), 3)


class TestBundleIntake(TmpCase):
    BUNDLES = ROOT / "00_Data_Intake" / "examples"

    def test_bundle_loads_without_pre_intake_gate(self):
        case = load_case(self.BUNDLES / "synthetic_complete.json")
        self.assertEqual(len(case.evidence), 12)
        self.assertTrue(any("quality_review" in n for n in case.load_notes))  # v0.8 remnant ignored
        self.assertEqual(case.case_type, "synthetic")

    def test_dangling_clue_references_are_reported(self):
        case = load_case(self.BUNDLES / "synthetic_intake_incomplete.json")
        notes = " ".join(case.load_notes)
        self.assertIn("E004", notes)
        self.assertIn("E005", notes)

    def test_bundle_goes_straight_to_stage1_and_abstains_without_backend(self):
        case = load_case(self.BUNDLES / "synthetic_complete.json")
        run = MASRun.create(case, "B1", NullBackend(), {}, self.runs)
        run.advance()
        self.assertEqual(run.state()["phase"], "G1")
        mem = run.ctx.memory
        self.assertEqual(mem.get("human", case.case_id, "stage1/needs")["needs"], [])
        ctx = mem.get("human", case.case_id, "stage1/context_analysis")
        self.assertEqual({c["context_id"] for c in ctx["context_summaries"]}, {"CTX001", "CTX002"})
        self.assertTrue(all(c["summary"] is None for c in ctx["context_summaries"]))

    def test_scripted_reviewer_refuses_real_cases(self):
        case = load_case(SYN[0])
        case.case_type = "real"
        run = MASRun.create(case, "B1", NullBackend(), {}, self.runs)
        with self.assertRaises(SyntheticOnlyError):
            review_until_blocked(run, case)


if __name__ == "__main__":
    unittest.main()
