"""Engine 0.37.0 scope check (researcher's closing instruction of 2026-12-15): the rules that belong to condition A only
(limited self-revision, stop conditions, last-valid-version fallback, continuation after a stop = R-A2 hand-over) must not
reach condition B1, and B1's gates, QC and conditional human intervention must behave exactly as without those keys.
Synthetic case, test channel; nothing here is a person's decision."""
import json
import unittest
from pathlib import Path

from smpf_mas.agents.backends import ClaudeCodeTaskBackend, compose_prompt
from smpf_mas import csi

from tests.helpers import open_codes
from tests.test_p3_v3_downstream import P3Plumbing
from tests.test_r3_gov_v2_flows import v2edit
from tests.test_r3_v3 import V3

ROOT = Path(__file__).resolve().parents[1]
A_ONLY_EVENTS = ("r3_a_handover", "r3_a_version_fallback")


class B1IgnoresAOnlyKeys(P3Plumbing):
    def run_b1(self, name, a_keys):
        folder = self.fresh(name)
        cfg = V3()
        cfg["count_cap"] = {"max_ur": 1, "max_dr": 20}  # forces a stop at G1 (the case where A would hand over / fall back)
        if a_keys:
            cfg["r3_a_handover"] = "R-A2"
            cfg["r3_a_last_valid_version"] = True
        case, b1 = self.mas(folder, config=cfg, backend=ClaudeCodeTaskBackend())
        st = self.pump_b1(b1, folder, edit=v2edit())
        log = [json.loads(x) for x in (b1.run_dir / "execution_log.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
        return b1, st, log

    def test_a_only_keys_change_nothing_in_a_b1_run(self):
        b1a, sta, loga = self.run_b1("b1_scope_with", True)
        b1b, stb, logb = self.run_b1("b1_scope_without", False)
        self.assertEqual(sta["status"], "awaiting_human", sta)  # B1 stops at its gate and waits for the human, as before
        self.assertEqual(sta["status"], stb["status"])
        self.assertEqual(open_codes(b1a), open_codes(b1b))
        kinds_a = [e.get("event_type") for e in loga]
        kinds_b = [e.get("event_type") for e in logb]
        self.assertEqual(kinds_a, kinds_b)
        for ev in A_ONLY_EVENTS:
            self.assertNotIn(ev, kinds_a)
        self.assertNotIn("a_handover", sta)
        self.assertNotEqual(sta["status"], "stopped")  # B1 never takes the A-style "stopped" end state here

    def test_b1_roles_get_no_self_revision_or_self_check_prompt(self):
        rv = csi.packet_rules(V3())
        for agent, task in (("need_structurer", "structure_needs"), ("qfd_translator", "translate_qfd")):
            text, _ = compose_prompt(agent, task, rv)
            self.assertNotIn("self_revise", text)


class StaticScope(unittest.TestCase):
    """The B1 driver and its gates do not import or read any A-only rule module / key."""
    def test_b1_modules_do_not_reference_the_a_only_rule(self):
        for rel in ("smpf_mas/workflow.py", "smpf_mas/agents/quality.py"):
            text = (ROOT / rel).read_text(encoding="utf-8")
            for needle in ("r3_a_handover", "r3_a_last_valid_version", "r3_a_version_fallback", "BaselineRun"):
                self.assertNotIn(needle, text, (rel, needle))

    def test_the_a_only_keys_are_read_only_by_the_a_driver_and_its_records(self):
        users = sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / "smpf_mas").rglob("*.py")
                       if "r3_a_last_valid_version" in p.read_text(encoding="utf-8"))
        # the A driver (baseline.py), the rule module, and the version note in __init__ only; never a B1 module
        self.assertEqual(users, ["smpf_mas/__init__.py", "smpf_mas/baseline.py", "smpf_mas/r3_a_handover.py"])


class ConfigScope(unittest.TestCase):
    """The A development config carries A-only keys (R-A2 hand-over, last valid version, the 4-round self-revision budgets); the B1
    config derived for the same case carries none of them, so B1 keeps the engine's original revision budgets."""
    A_KEYS = ("r3_a_handover", "r3_a_last_valid_version", "r3_candidate_params")

    @staticmethod
    def cfg(name):
        return json.loads((ROOT / "configs" / name).read_text(encoding="utf-8"))

    def test_the_a_config_carries_the_a_only_keys_and_the_b1_config_none(self):
        a, b = self.cfg("r3_dev_ra3_20261215.json"), self.cfg("r3_dev_b1_ac_20261215.json")
        for k in self.A_KEYS:
            self.assertIn(k, a, k)
            self.assertNotIn(k, b, k)

    def test_b1_revision_budgets_are_the_engine_defaults_and_not_the_a_budgets(self):
        from smpf_mas import r3_audit
        a, b = self.cfg("r3_dev_ra3_20261215.json"), self.cfg("r3_dev_b1_ac_20261215.json")
        default = r3_audit.params({"r3_ruleset": "v3"})
        got = r3_audit.params(b)
        for k in ("budget_window_auto", "budget_concern_auto", "budget_gate", "budget_run", "stagnation_rounds"):
            self.assertEqual(got[k], default[k], k)
        self.assertNotEqual(r3_audit.params(a)["budget_gate"], got["budget_gate"])  # the A budgets would have changed B1

    def test_the_shared_keys_are_the_same_in_both_configs(self):
        a, b = self.cfg("r3_dev_ra3_20261215.json"), self.cfg("r3_dev_b1_ac_20261215.json")
        for k in sorted(set(a) - set(self.A_KEYS) - {"config_id", "description"}):
            self.assertEqual(a[k], b.get(k), k)
        self.assertEqual(b["count_cap"], {"max_ur": 10, "max_dr": 20})
        self.assertFalse(b["frozen"])
        self.assertTrue(csi.packet_rules(b).endswith("+CAP1"))

    def test_both_configs_pass_the_engine_config_validation(self):
        from smpf_mas.workflow import validate_config
        for name in ("r3_dev_ra3_20261215.json", "r3_dev_b1_ac_20261215.json"):
            validate_config(self.cfg(name))  # raises ValueError when invalid


if __name__ == "__main__":
    unittest.main()
