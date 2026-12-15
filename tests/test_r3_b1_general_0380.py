"""Engine 0.38.0 (B1-GEN1, researcher's instruction of 2026-12-15): routing of general quality findings in B1.

Synthetic case, test channel, scripted agents; nothing here is a person's decision or a real result. The checks:
  * without the config key B1 behaves as in 0.37.0 (a general semantic finding opens a person's request);
  * with `r3_b1_general_routing: "B1-GEN1"` a general finding is returned to the domain agent within the existing budget
    and, when the existing budget stops the revision, is carried forward (resolution carried_forward) and the gate goes on;
  * evidence-fidelity / non-waivable / agent-flag issues keep opening a person's request;
  * no budget, round count or check item changed; A is not affected.
"""
import copy
import json
import unittest
from pathlib import Path

from smpf_mas import r3_b1_general as g1
from smpf_mas.agents.backends import ClaudeCodeTaskBackend
from smpf_mas.workflow import validate_config

from tests.test_p3_v3_downstream import P3Plumbing
from tests.test_r3_gov_v2_flows import v2edit
from tests.test_r3_v3 import V3

ROOT = Path(__file__).resolve().parents[1]


def issue(code, severity="escalate", waivable=True, resolution="open", subject="UR01"):
    return {"issue_id": f"id-{code}-{subject}", "code": code, "severity": severity, "waivable": waivable,
            "resolution": resolution, "subject": subject, "message": "m"}


def gen_cfg(**extra):
    cfg = V3()
    cfg[g1.CONFIG_KEY] = g1.RULE_ID
    cfg.update(extra)
    return cfg


def finding_edit(codes, gate_ids=("G1",)):
    """Every semantic QC round of the listed gates reports these codes on UR01 (a persistent finding)."""
    def inner(task, out):
        if task == "semantic_qc" and out.get("gate_id") in gate_ids:
            for c in codes:
                out["findings"].append({"subject": "UR01", "code": c, "message": f"scripted {c}", "evidence_ids": []})
    return v2edit(inner)


class KindTable(unittest.TestCase):
    """Which findings are general (the classification is fixed by code; nothing here is chosen at run time)."""
    def kind(self, code, cfg=None, gate="G1", others=(), **kw):
        i = issue(code, **kw)
        return g1.kind(i, [i, *others], cfg if cfg is not None else gen_cfg(), gate)

    def test_the_general_semantic_findings_are_revisable(self):
        for c in ("COMPOUND_NEED", "DUPLICATE_MEANING", "SOLUTION_AS_NEED", "VAGUE_REQUIREMENT", "CLASSIFICATION_DOUBT"):
            self.assertEqual(self.kind(f"SEMANTIC_QC_{c}"), "revisable", c)

    def test_other_is_general_only_in_a_v3_run(self):
        self.assertEqual(self.kind("SEMANTIC_QC_OTHER"), "revisable")
        v2 = gen_cfg()
        v2["r3_ruleset"] = "v2"
        self.assertIsNone(self.kind("SEMANTIC_QC_OTHER", cfg=v2))

    def test_evidence_core_safety_and_flags_are_not_general(self):
        for c in ("SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT", "SEMANTIC_QC_UNSUPPORTED_NEED",
                  "SEMANTIC_QC_RESEARCHER_INFERENCE_AS_USER_VOICE", "SEMANTIC_QC_RELATION_DOUBT",
                  "SEMANTIC_QC_SAFEGUARD_INADEQUATE", "SEMANTIC_QC_SAFEGUARD_UNCLEAR", "NEED_NEEDS_REVIEW",
                  "CONTEXT_ANALYSIS_NEEDS_REVIEW", "AGENT_REPORTED_CONFLICT", "EVIDENCE_NEEDS_HUMAN_REVIEW",
                  "R3_UR_CLAIM_PARTIALLY_SUPPORTED", "R3_CORE_NEED_MISSING", "R3_COUNT_CAP_EXCEEDED"):
            self.assertIsNone(self.kind(c), c)

    def test_only_an_open_waivable_escalate_issue_can_be_general(self):
        c = "SEMANTIC_QC_COMPOUND_NEED"
        self.assertIsNone(self.kind(c, severity="return"))
        self.assertIsNone(self.kind(c, waivable=False))
        self.assertIsNone(self.kind(c, resolution="waived_by_human"))
        self.assertIsNone(self.kind(c, resolution="carried_forward"))

    def test_a_candidate_left_out_is_general_only_under_the_cap_and_without_a_cap_or_core_blocker(self):
        c = "CANDIDATE_NOT_CARRIED"
        self.assertIsNone(self.kind(c))  # no count_cap in the config -> the candidate is not general
        capped = gen_cfg(count_cap={"max_ur": 10, "max_dr": 20})
        self.assertEqual(self.kind(c, cfg=capped), "direct")
        self.assertIsNone(self.kind(c, cfg=capped, gate="G2"))
        for blocker in ("R3_COUNT_CAP_EXCEEDED", "R3_COUNT_CAP_ESSENTIAL_LOST", "R3_CORE_UNDETERMINED",
                        "R3_CORE_NEED_MISSING"):
            self.assertIsNone(self.kind(c, cfg=capped, others=[issue(blocker, "return", False, subject="UR02")]), blocker)

    def test_the_rule_applies_only_to_b1_gates_g1_g2_of_a_v1_plus_run(self):
        class Ctx:  # minimal stand-in for run.ctx
            def __init__(self, cfg, cond):
                self.config, self.condition_id = cfg, cond

        class Run:
            def __init__(self, cfg, cond):
                self.ctx = Ctx(cfg, cond)
        self.assertTrue(g1.applies(Run(gen_cfg(), "B1"), "G1"))
        self.assertTrue(g1.applies(Run(gen_cfg(), "B1"), "G2"))
        self.assertFalse(g1.applies(Run(gen_cfg(), "B1"), "G3"))
        self.assertFalse(g1.applies(Run(gen_cfg(), "A"), "G1"))
        self.assertFalse(g1.applies(Run(V3(), "B1"), "G1"))  # no key = 0.37.0 behaviour
        self.assertFalse(g1.applies(Run({"r3_ruleset": None, g1.CONFIG_KEY: g1.RULE_ID}, "B1"), "G1"))


class ConfigScope(unittest.TestCase):
    def test_the_key_is_accepted_and_a_wrong_value_is_refused(self):
        validate_config(gen_cfg())
        bad = gen_cfg()
        bad[g1.CONFIG_KEY] = "B1-GEN9"
        with self.assertRaises(ValueError):
            validate_config(bad)

    def test_the_gen1_config_differs_from_the_b1_dev_config_only_by_the_key_and_the_label(self):
        a = json.loads((ROOT / "configs/r3_dev_b1_ac_20261215.json").read_text(encoding="utf-8"))
        b = json.loads((ROOT / "configs/r3_dev_b1_ac_gen1_20261215.json").read_text(encoding="utf-8"))
        self.assertEqual(b[g1.CONFIG_KEY], g1.RULE_ID)
        for k in sorted((set(a) | set(b)) - {"config_id", "description", g1.CONFIG_KEY}):
            self.assertEqual(a.get(k), b.get(k), k)  # budgets, caps, weights, ratings: all identical
        self.assertFalse(b["frozen"])
        for k in ("r3_a_handover", "r3_a_last_valid_version", "r3_candidate_params"):
            self.assertNotIn(k, b)
        validate_config(b)

    def test_the_a_driver_never_reads_the_b1_routing_rule(self):
        for rel in ("smpf_mas/baseline.py", "smpf_mas/r3_a_handover.py"):
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn("r3_b1_general", text, rel)
            self.assertNotIn(g1.CONFIG_KEY, text, rel)

    def test_the_revision_budgets_are_the_engine_defaults(self):
        from smpf_mas import r3_audit
        self.assertEqual(r3_audit.params(gen_cfg()), r3_audit.params(V3()))


class Routing(P3Plumbing):
    def run_b1(self, name, cfg, edit):
        folder = self.fresh(name)
        case, b1 = self.mas(folder, config=cfg, backend=ClaudeCodeTaskBackend())
        st = self.pump_b1(b1, folder, edit=edit)
        log = [json.loads(x) for x in (b1.run_dir / "execution_log.jsonl").read_text(encoding="utf-8").splitlines()
               if x.strip()]
        return b1, st, log

    @staticmethod
    def kinds(log):
        return [e.get("event_type") for e in log]

    def g1_report(self, b1):
        return b1.ctx.memory.view("human").get("gate/G1/report")

    def test_without_the_key_a_general_finding_opens_a_persons_request(self):
        b1, st, log = self.run_b1("gen_off", V3(), finding_edit(["COMPOUND_NEED"]))
        self.assertEqual(st["status"], "awaiting_human", st)
        codes = {i["code"] for i in self.g1_report(b1)["issues"] if i["resolution"] == "open"}
        self.assertIn("SEMANTIC_QC_COMPOUND_NEED", codes)
        for ev in ("r3_b1_general_return", "r3_b1_general_carry"):
            self.assertNotIn(ev, self.kinds(log))

    def test_with_the_key_a_persistent_general_finding_is_revised_then_carried_and_the_gate_goes_on(self):
        b1, st, log = self.run_b1("gen_on", gen_cfg(), finding_edit(["COMPOUND_NEED"]))
        self.assertNotEqual(st["status"], "awaiting_human", st)  # no person's request for a general finding
        kinds = self.kinds(log)
        self.assertIn("r3_b1_general_carry", kinds)
        self.assertIn("r3_b1_general_return", kinds)  # it was returned to the domain agent first (within the budget)
        self.assertLess(kinds.index("r3_b1_general_return"), kinds.index("r3_b1_general_carry"))
        rep = self.g1_report(b1)
        carried = [i for i in rep["issues"] if i["resolution"] == "carried_forward"]
        self.assertEqual([i["code"] for i in carried], ["SEMANTIC_QC_COMPOUND_NEED"])
        self.assertEqual(rep["decision"], "pass")
        routing = rep["summary"]["r3_b1_general_routing"]
        self.assertFalse(routing["accepted_by_person"])
        self.assertEqual(routing["carried_forward"], [carried[0]["issue_id"]])
        self.assertIn(carried[0]["issue_id"], b1.coord.load()["gov_carried"]["G1"])
        self.assertFalse([e for e in log if e.get("event_type") == "human_request_opened" and e.get("gate_id") == "G1"])
        # the existing budget was not extended: automatic rounds at G1 stay within the window cap
        rounds = [e for e in log if e.get("event_type") == "return_to_domain_agent" and e.get("gate_id") == "G1"]
        from smpf_mas import r3_audit
        self.assertLessEqual(len(rounds), r3_audit.params(gen_cfg())["budget_window_auto"])

    def test_an_evidence_fidelity_finding_still_opens_a_persons_request_and_the_general_one_is_not_listed(self):
        b1, st, log = self.run_b1("gen_mixed", gen_cfg(),
                                  finding_edit(["COMPOUND_NEED", "EVIDENCE_DOES_NOT_SUPPORT"]))
        self.assertEqual(st["status"], "awaiting_human", st)
        reqs = b1.ctx.memory.view("human").get("human/requests") or {}
        opened = [r for r in reqs.values() if r.get("gate_id") == "G1" and r.get("status") == "open"]
        self.assertEqual(len(opened), 1)
        in_request = {i["code"] for i in opened[0]["issues"] if i["resolution"] == "open"}
        self.assertIn("SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT", in_request)
        self.assertNotIn("SEMANTIC_QC_COMPOUND_NEED", in_request)  # carried forward, recorded, not asked of the person
        self.assertNotIn("accept", [])  # (nothing was decided by anyone)
        decisions = b1.ctx.memory.view("human").get("human/decisions") or []
        self.assertEqual(decisions, [])

    def test_the_evidence_finding_alone_is_the_same_with_and_without_the_key(self):
        _, st_off, log_off = self.run_b1("gen_ev_off", V3(), finding_edit(["EVIDENCE_DOES_NOT_SUPPORT"]))
        _, st_on, log_on = self.run_b1("gen_ev_on", gen_cfg(), finding_edit(["EVIDENCE_DOES_NOT_SUPPORT"]))
        self.assertEqual(st_off["status"], "awaiting_human")
        self.assertEqual(st_on["status"], "awaiting_human")
        self.assertEqual(self.kinds(log_off), self.kinds(log_on))  # nothing is routed: identical event sequence


if __name__ == "__main__":
    unittest.main()
