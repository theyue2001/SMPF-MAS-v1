"""Engine 0.15.0, R3 B3 (RD-R3-SHEET-20261130): conditions and the pre-registered ranking policy.

Experiment 2 control v0.5-R3, 02_實驗控制/06 D01 (Step 12 M primary and final; Step 13 supplementary; QFD-only
comparison), D02 (SOC weights pre-approved per case, identical for A and B1; Step 13 baseline 50/50; five fixed sets
10/90, 30/70, 50/50, 70/30, 90/10), the v0.5 scope decision (no B2 formal condition, Experiment 3 cancelled) and 05 T13
(a config that loads B2 or disagrees with the Step 12 primary ranking is refused before anything starts).

Everything runs the real engine on the synthetic case with the R3 engineering config; the independent recomputation
uses plain arithmetic in this file, not the pinned calculator. Formula SHA pinned in test_scoring.
"""
import json
import math
import unittest
from pathlib import Path

from smpf_mas import rules_r3, scoring
from smpf_mas.agents.backends import ClaudeCodeTaskBackend
from smpf_mas.cases import load_case
from smpf_mas.reviewer import review_until_blocked
from smpf_mas.util import ROOT, read_json
from smpf_mas.workflow import DecisionError, MASRun, validate_config

from tests.helpers import SYN, TmpCase, submit_output
from tests.test_v0108 import answer

R3_CONFIG = ROOT / "configs" / "synthetic_r3_engineering_test.json"


def r3cfg(**kw) -> dict:
    cfg = read_json(R3_CONFIG)
    for k, v in kw.items():
        if v is _DROP:
            cfg.pop(k, None)
        else:
            cfg[k] = v
    return cfg


_DROP = object()


def comp_ranks(values: dict) -> dict:
    """Competition ranks (1, 1, 3), higher value first, ties by isclose(1e-12) - written independently of the engine."""
    order = sorted(values, key=lambda r: (-values[r], r))
    out, last, last_rank = {}, None, 0
    for pos, rid in enumerate(order, 1):
        if last is None or not math.isclose(values[rid], last, rel_tol=1e-12, abs_tol=1e-12):
            last_rank = pos
        out[rid] = last_rank
        last = values[rid]
    return out


class ConfigT13(unittest.TestCase):
    """T13: configs that load B2 or disagree with the pre-registered Step 12 primary ranking never start."""

    def refused(self, cfg, needle):
        with self.assertRaises(ValueError) as cm:
            validate_config(cfg)
        self.assertIn(needle, str(cm.exception))

    def test_the_r3_engineering_config_is_valid_and_formulas_are_pinned(self):
        cfg = validate_config(r3cfg())
        self.assertTrue(rules_r3.is_r3(cfg))
        self.assertEqual(scoring.PINNED_SHA256, "c2edfc6af90820133439669d6fd1cb08bdf124470cf919a78a4a74911a180212")

    def test_design_team_choices_and_other_weights_are_refused(self):
        md = {"decision_id": "X", "decision_version": "1", "method": "multiplicative_step12", "approved_by_role": "t",
              "approved_by": "t", "design_goal": "g", "reason": "r", "method_version": "0.7",
              "soc_weights": {"comprehensibility": 0.3, "manageability": 0.3, "meaningfulness": 0.4},
              "integration_weights": {"alpha": 0.5, "beta": 0.5}, "decided_at": "t", "preregistered": True}
        self.refused(r3cfg(method_decision=md), "method_decision is not given in an R3 config")
        self.refused(r3cfg(method_decision=dict(md, method="weighted_additive_step13")), "method_decision")
        iw = {"weights": {"alpha": 0.7, "beta": 0.3}, "decision_id": "X", "approved_by_role": "t", "approved_at": "t",
              "provenance": "synthetic_test_reviewer"}
        self.refused(r3cfg(integration_weights_approval=iw), "integration_weights_approval is not given")
        self.refused(r3cfg(sensitivity_alphas=[0, 1]), "sensitivity_alphas is fixed by D02")
        reg = read_json(R3_CONFIG)["ranking_policy_registration"]
        self.refused(r3cfg(ranking_policy_registration=dict(reg, method="weighted_additive_step13")),
                     "fields R3 does not define")
        self.refused(r3cfg(ranking_policy_registration=dict(reg, step13_baseline={"alpha": 0.7, "beta": 0.3})),
                     "fields R3 does not define")
        self.refused(r3cfg(ranking_policy_registration=dict(reg, policy_id="OTHER")), "policy_id must be")

    def test_missing_preregistration_and_wrong_layers_are_refused(self):
        self.refused(r3cfg(ranking_policy_registration=_DROP), "ranking_policy_registration is missing")
        self.refused(r3cfg(soc_weights_approval=_DROP), "soc_weights_approval is missing")
        self.refused(r3cfg(rules_overlay=_DROP), "rules_overlay")
        self.refused(r3cfg(handbook_rules="v0.10.7"), "handbook_rules")
        self.refused(r3cfg(evaluation_mode=_DROP), "evaluation_mode")
        self.refused(r3cfg(synthetic_test_only=False), "synthetic_test_only configs")
        reg = read_json(R3_CONFIG)["ranking_policy_registration"]
        self.refused(r3cfg(ranking_policy_registration=dict(reg, registered_by_role="design_team")),
                     "registered_by_role")
        legacy = read_json(ROOT / "configs" / "synthetic_engineering_test.json")
        self.refused(dict(legacy, ranking_policy_registration=reg), "belongs to rule_revision R3")

    def test_b2_is_refused_for_r3_and_for_formal_runs(self):
        self.assertIn("only conditions ['A', 'B1']", rules_r3.condition_problem(r3cfg(), "B2"))
        self.assertIsNone(rules_r3.condition_problem(r3cfg(), "A"))
        self.assertIsNone(rules_r3.condition_problem(r3cfg(), "B1"))
        self.assertIn("never uses condition B2", rules_r3.condition_problem({"formal_evaluation": True}, "B2"))
        self.assertIn("never uses condition B2", rules_r3.condition_problem({"evaluation_mode": "FORMAL"}, "B2"))
        self.assertIsNone(rules_r3.condition_problem({}, "B2"))  # legacy development configs keep B2


class RefusalBeforeAnythingExists(TmpCase):
    def test_r3_b2_creates_nothing(self):
        case = load_case(SYN[0])
        with self.assertRaisesRegex(ValueError, "only conditions"):
            MASRun.create(case, "B2", ClaudeCodeTaskBackend(), r3cfg(), self.runs)
        self.assertFalse(self.runs.exists() and any(self.runs.rglob("run.json")))


class R3EndToEnd(TmpCase):
    """B1 and A on the synthetic case under R3: nobody chooses a method; M is final from creation; the five fixed
    sensitivity sets are produced; an independent recomputation matches every stored rank."""

    def _folder(self):
        def unrated(files):
            for n in files["structured_needs.json"]:
                n["importance"] = None
        return self.variant(SYN[0], "syn_r3", unrated)

    def _b1(self):
        folder = self._folder()
        case, run = self.mas(folder, config=r3cfg(), backend=ClaudeCodeTaskBackend())
        seen_codes = set()

        def pump():
            for _ in range(30):
                st = run.advance()
                if st["status"] != "awaiting_agent":
                    return st
                for t in st["pending_tasks"]:
                    pk = read_json(t["packet_path"])
                    submit_output(pk, json.dumps(answer(folder, pk), ensure_ascii=False), encoding="utf-8")
            return run.state()
        pump()
        req = run.requests()[0]
        urs = [n["need_id"] for n in run.ctx.memory.get("human", case.case_id, "stage1/needs")["needs"]]
        run.submit_decision({"request_id": req["request_id"], "decision": "provide_input", "reviewer_id": "t1",
                             "reviewer_role": "synthetic_test_reviewer", "rationale": "test", "channel": "test",
                             "payload": {"importance_review": [{"need_id": u, "action": "accept"} for u in urs]}})
        for _ in range(6):
            pump()
            for r in run.requests():
                seen_codes |= {i["code"] for i in r["issues"]}
            if run.state()["status"] == "completed":
                break
            review_until_blocked(run, case, max_rounds=5)
        return case, run, seen_codes

    def test_b1_completes_with_m_final_and_no_design_team_step(self):
        case, run, seen = self._b1()
        st = run.state()
        self.assertEqual(st["status"], "completed", st)
        events = [json.loads(x) for x in (run.run_dir / "execution_log.jsonl").read_text(encoding="utf-8").splitlines()]
        codes = {c for e in events if e["event_type"] == "gate_check"
                 for c in (e.get("details") or {}).get("open_issue_codes") or []}
        self.assertTrue(any(e["event_type"] == "gate_check" and e.get("gate_id") == "G4" for e in events))
        self.assertFalse(codes & {"METHOD_SELECTION_REQUIRED", "METHOD_NOT_PRIMARY_V0107", "METHOD_DECISION_STALE",
                                  "METHOD_DECISION_WEIGHTS_MISMATCH", "SYSTEM_SELECTED_METHOD"}, codes)
        self.assertNotIn("method_selection", {(e.get("details") or {}).get("kind") for e in events
                                              if e["event_type"] == "escalate_to_human"})
        self.assertNotIn("METHOD_SELECTION_REQUIRED", seen)
        mem, cid = run.ctx.memory, case.case_id
        dec = mem.get("human", cid, "human/method_decision")
        self.assertEqual((dec["method"], dec["decision_id"], dec["preregistered"]),
                         ("multiplicative_step12", "SYN-R3-RANKING", True))
        self.assertIn("pre-registered ranking policy", dec["design_goal"])
        self.assertEqual(mem.get("human", cid, "human/weights/integration")["weights"], {"alpha": 0.5, "beta": 0.5})
        self.assertEqual(mem.latest_version("human", "human/method_decision"), 1)  # never re-decided
        pri = mem.get("human", cid, "stage4/prioritization")
        self.assertEqual(pri["final_method"], "multiplicative_step12")
        self.assertEqual(pri["system_status"], "final_method_from_preregistered_ranking_policy")
        self._independent_recompute(mem, cid, pri)
        created = next(e for e in map(json.loads, (run.run_dir / "execution_log.jsonl").read_text(
            encoding="utf-8").splitlines()) if e["event_type"] == "run_created")
        pol = created["details"]["ranking_policy"]
        self.assertEqual((pol["policy_id"], pol["final"], pol["step13_baseline"]),
                         (rules_r3.POLICY_ID, "multiplicative_step12", {"alpha": 0.5, "beta": 0.5}))
        self.assertEqual([s["alpha"] for s in pol["step13_sensitivity_sets"]], [0.1, 0.3, 0.5, 0.7, 0.9])
        # nobody can choose a method, change alpha/beta or the SOC weights during an R3 run
        md = dict(dec, decision_id="LATE", method="weighted_additive_step13")
        for payload, needle in (({"method_decision": md}, "method_decision is refused in an R3 run"),
                                ({"integration_weights_approval": {"weights": {"alpha": 0.9, "beta": 0.1}}},
                                 "integration_weights_approval is refused"),
                                ({"soc_weights_approval": {"weights": {}}}, "soc_weights_approval is refused")):
            with self.assertRaisesRegex(DecisionError, needle):
                run._validate_inputs(payload, {"reviewer_role": "synthetic_test_reviewer", "decided_at": "t"})
        run.close()

    def _independent_recompute(self, mem, cid, pri):
        rows = pri["requirements"]
        q = {r["requirement_id"]: r["qfd_normalized"] for r in rows}
        s = {r["requirement_id"]: r["soc_weighted"] for r in rows}
        stored = {r["requirement_id"]: r for r in rows}
        for field, values in (("qfd_only_rank", q), ("multiplicative_rank", {k: q[k] * s[k] for k in q}),
                              ("weighted_additive_rank", {k: 0.5 * q[k] + 0.5 * s[k] for k in q})):
            ranks = comp_ranks(values)
            self.assertEqual({k: stored[k][field] for k in q}, ranks, field)
        final = mem.get("human", cid, "stage4/final_selection")
        m = {k: q[k] * s[k] for k in q}
        self.assertEqual(final["method"], "multiplicative_step12")
        self.assertEqual(final["ordered_requirement_ids"], sorted(m, key=lambda r: (-m[r], r)))
        rob = mem.get("human", cid, "stage4/robustness")
        sc = rob["alpha_beta"]["scenarios"]
        self.assertEqual([x["alpha"] for x in sc], [0.1, 0.3, 0.5, 0.7, 0.9])
        for x in sc:
            self.assertAlmostEqual(x["alpha"] + x["beta"], 1.0, places=12)
            self.assertEqual(x["p_ranks"], comp_ranks({k: x["alpha"] * q[k] + x["beta"] * s[k] for k in q}))
        self.assertEqual(rob["alpha_beta"]["approved"], {"alpha": 0.5, "beta": 0.5})

    def test_condition_a_carries_the_same_registration_and_m_final(self):
        from smpf_mas.baseline import BaselineRun
        folder = self._folder()
        run = BaselineRun.create(load_case(folder), ClaudeCodeTaskBackend(), r3cfg(), self.runs)
        for _ in range(14):
            res = run.advance()
            if res["status"] != "awaiting_agent":
                break
            for t in res["pending_agent_tasks"]:
                pk = read_json(t["packet_path"])
                submit_output(pk, json.dumps(answer(folder, pk), ensure_ascii=False), encoding="utf-8")
        self.assertEqual(res["status"], "completed", res)
        mem, cid = run.ctx.memory, run.ctx.case_id
        dec = mem.get("human", cid, "human/method_decision")
        self.assertEqual((dec["method"], dec["decision_id"]), ("multiplicative_step12", "SYN-R3-RANKING"))
        pri = mem.get("human", cid, "stage4/prioritization")
        self.assertEqual(pri["integration_weights"], {"alpha": 0.5, "beta": 0.5})
        self.assertEqual(pri["final_method"], "multiplicative_step12")
        rob = mem.get("human", cid, "stage4/robustness")
        self.assertEqual([x["alpha"] for x in rob["alpha_beta"]["scenarios"]], [0.1, 0.3, 0.5, 0.7, 0.9])
        self._independent_recompute(mem, cid, pri)


class PilotR3(TmpCase):
    def test_pilot_refuses_b2_under_r3_and_defaults_to_a_b1_without_an_ess_slot(self):
        from smpf_mas.pilot import core, environment as envmod
        from tests import pilot_smoke_driver as drv
        roots, envmod.PROTECTED_ROOTS = envmod.PROTECTED_ROOTS, ("07_Pilot_Cases",)
        try:
            case = drv.make_case(self.tmp / "case_syn01")
            cfgp = self.tmp / "r3cfg.json"
            cfgp.write_text(json.dumps(r3cfg(), ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(core.PilotError, "variant B2: rule revision R3"):
                core.init_pilot("R3P1", case, cfgp, ["A", "B1", "B2"], root=self.tmp / "pilots",
                                orchestrator_model="test-model")
            self.assertFalse((self.tmp / "pilots" / "R3P1").exists())
            res = core.init_pilot("R3P2", case, cfgp, root=self.tmp / "pilots", orchestrator_model="test-model")
            self.assertEqual([v["variant_id"] for v in res["variants"]], ["A", "B1"])
            self.assertNotIn("PREREGISTRATION_INCOMPLETE", [f["code"] for f in res["flags"]])
            slot = read_json(Path(res["pilot_dir"]) / "expert_evaluation" / core.EXPERT_SLOT)
            self.assertNotIn("interaction_review_ess", slot)
        finally:
            envmod.PROTECTED_ROOTS = roots


class DefaultsAndExperiment3(unittest.TestCase):
    def test_default_conditions_are_a_and_b1(self):
        import argparse

        from smpf_mas import cli
        from smpf_mas.pilot import cli as pcli
        p = argparse.ArgumentParser()
        sub = p.add_subparsers(dest="cmd")
        pcli.register(sub)
        a = p.parse_args(["pilot", "init", "--pilot-id", "P", "--case", "x", "--config", "y"])
        self.assertEqual(getattr(a, "variants"), "A,B1")
        src = Path(cli.__file__).read_text(encoding="utf-8")
        self.assertIn('e.add_argument("--conditions", default="A,B1"', src)

    def test_no_experiment_3_slot_in_new_pilots(self):
        import tempfile

        from smpf_mas.pilot import core
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "expert_evaluation").mkdir()
            core._write_expert_slot(Path(d), "PILOT-T")
            slot = read_json(Path(d) / "expert_evaluation" / core.EXPERT_SLOT)
        self.assertNotIn("interaction_review_ess", slot)
        self.assertFalse(slot["filled_by_system"])


if __name__ == "__main__":
    unittest.main()
