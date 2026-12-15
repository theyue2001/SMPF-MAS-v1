"""Engine 0.35.0: the shared 10 / 20 limit as a HARD limit at generation (packet tag +CAP1, A and B1 alike) and condition
A's rule "at a stop use the latest version that meets the cap and the existing execution conditions"
(`r3_a_last_valid_version`, with R-A2). Synthetic case, test channel; nothing here is a person's decision."""
import copy
import unittest

from smpf_mas import csi, r3_count_cap as cap
from smpf_mas.agents.backends import compose_prompt
from smpf_mas.util import read_json

from smpf_mas.agents.backends import ClaudeCodeTaskBackend

from tests.helpers import open_codes
from tests.test_p3_v3_downstream import P3Plumbing
from tests.test_r3_a_handover import self_check_says
from tests.test_r3_a_ra2 import RA2, RA2Flows
from tests.test_r3_count_cap import with_cap
from tests.test_r3_gov_v2_flows import v2edit
from tests.test_r3_v3 import V3


class Tags(unittest.TestCase):
    def test_the_tag_is_added_only_with_a_configured_cap(self):
        plain = csi.packet_rules(RA2(independent=True))
        capped = csi.packet_rules(with_cap(RA2(independent=True), max_ur=10, max_dr=20))
        self.assertNotIn("CAP1", plain)
        self.assertEqual(capped, plain + "+CAP1")

    def test_prompts_of_both_conditions_carry_the_hard_limit_text(self):
        rv = csi.packet_rules(with_cap(RA2(independent=True), max_ur=10, max_dr=20))
        for agent, task in (("single_llm", "structure_needs"), ("single_llm", "translate_qfd"),
                            ("single_llm", "self_revise_needs"), ("single_llm", "self_revise_requirements"),
                            ("single_llm", "self_check"), ("need_structurer", "structure_needs"),
                            ("qfd_translator", "translate_qfd")):
            text, ver = compose_prompt(agent, task, rv)
            self.assertIn("CAP1", text, (agent, task))
            self.assertIn("REPLACES every statement", text, (agent, task))
            self.assertIn("+cap1", ver, (agent, task))
        text, _ = compose_prompt("single_llm", "structure_needs", rv)
        self.assertIn("FIRST version you write already has at most `inputs.count_cap.max_ur`", text)
        text, _ = compose_prompt("single_llm", "translate_qfd", rv)
        self.assertIn("FIRST version you write already has at most `inputs.count_cap.max_dr`", text)
        plain, ver = compose_prompt("single_llm", "structure_needs", csi.packet_rules(RA2(independent=True)))
        self.assertNotIn("CAP1", plain)
        self.assertNotIn("+cap1", ver)

    def test_the_cap_text_is_a_limit_and_names_no_new_check(self):
        c = cap.packet_input({"count_cap": {"max_ur": 10, "max_dr": 20}})
        self.assertEqual((c["max_ur"], c["max_dr"]), (10, 20))
        self.assertIn("HARD LIMIT", c["rule"])
        self.assertIn("FIRST version", c["rule"])
        self.assertIsNone(cap.packet_input({}))


class Generation(RA2Flows):
    def packets(self, run):
        return [read_json(p) for p in sorted((run.run_dir / "agent_tasks").glob("*/task.json"))]

    def test_generation_and_revision_packets_carry_the_cap(self):
        folder = self.folder()
        run = self.new_a(folder, with_cap(RA2(independent=True), max_ur=10, max_dr=20))
        res = self.drive_a(run, folder, edit=self_check_says("CLASSIFICATION_DOUBT"))
        self.assertEqual(res["status"], "completed", res)
        pk = self.packets(run)
        by = {}
        for p in pk:
            by.setdefault(p["task"], []).append(p)
        for task in ("structure_needs", "translate_qfd", "self_revise_needs"):
            self.assertIn(task, by, sorted(by))
            for p in by[task]:
                self.assertEqual(p["inputs"]["count_cap"]["max_ur"], 10, task)
                self.assertEqual(p["inputs"]["count_cap"]["max_dr"], 20, task)
                self.assertTrue(p["handbook_rules"].endswith("+CAP1"), p["handbook_rules"])
        self.assertEqual(by["structure_needs"][0]["inputs"]["handbook_v0108"]["ur_limit"], 10)

    def test_a_run_without_the_key_has_no_cap_in_its_packets(self):
        folder = self.folder()
        run = self.new_a(folder, RA2(independent=True))
        res = self.drive_a(run, folder, edit=self_check_says("CLASSIFICATION_DOUBT"))
        self.assertEqual(res["status"], "completed", res)
        for p in self.packets(run):
            self.assertNotIn("count_cap", p["inputs"])
            self.assertNotIn("CAP1", p["handbook_rules"])


def add_a_ur(task, out):
    """The revision grows the list by one UR (a copy of the last one): version 2 is over a cap of 3."""
    if task == "self_revise_needs":
        last = copy.deepcopy(out["needs"][-1])
        last["need_id"] = "UR%02d" % (len(out["needs"]) + 1)
        out["needs"].append(last)


class LastValidVersion(RA2Flows):
    def cfg(self, flag=True, **cap_kw):
        cfg = with_cap(RA2(independent=True), **(cap_kw or dict(max_ur=3, max_dr=20)))
        if flag:
            cfg["r3_a_last_valid_version"] = True
        return cfg

    def edit(self):
        base = self_check_says("CLASSIFICATION_DOUBT", subject="stage1/needs")  # a T5 issue on the whole output: scope ALL

        def inner(task, out):
            base(task, out)
            add_a_ur(task, out)
        return inner

    def test_the_stop_restores_the_latest_version_within_the_cap(self):
        folder = self.folder()
        run = self.new_a(folder, self.cfg())
        res = self.drive_a(run, folder, edit=v2edit(self.edit()))
        st = run.state()
        self.assertIn(res["status"], ("completed", "waiting_safety_review"), (res, st.get("stop")))
        fb = self.events(run, "r3_a_version_fallback")
        self.assertTrue(fb, "the stopped version was over the cap: an earlier version must be restored")
        d = fb[0]["details"]
        self.assertEqual(d["restored_content_of_version"], 1)
        self.assertGreater(d["stored_as_version"], d["from_version"])
        v = run.ctx.memory.view("single_llm")
        needs = [n for n in v.get("stage1/needs")["needs"] if n.get("status") != "abstain"]
        self.assertLessEqual(len(needs), 3)
        self.assertEqual(st["self_check"]["stage1"]["version_fallback"]["restored_content_of_version"], 1)
        self.assertEqual(self.events(run, "r3_count_cap_stop"), [])  # the cap stop never fired
        # the later steps use the restored version: the Step-5 list has no more items than the cap
        items = (v.get("stage1/needs") or {}).get("needs") or []
        self.assertEqual(sorted(n["need_id"] for n in items), ["UR01", "UR02", "UR03"])

    def test_without_the_flag_the_over_cap_version_stops_the_run_as_before(self):
        folder = self.folder()
        run = self.new_a(folder, self.cfg(flag=False))
        res = self.drive_a(run, folder, edit=v2edit(self.edit()))
        st = run.state()
        self.assertEqual(res["status"], "stopped", res)
        self.assertEqual(st["stop"]["reason"], "count_cap_exceeded")
        self.assertEqual(self.events(run, "r3_a_version_fallback"), [])

    def test_when_no_version_meets_the_cap_the_run_still_stops(self):
        folder = self.folder()
        run = self.new_a(folder, self.cfg(max_ur=1, max_dr=20))
        res = self.drive_a(run, folder, edit=v2edit(self.edit()))
        self.assertEqual(res["status"], "stopped", res)
        self.assertEqual(run.state()["stop"]["reason"], "count_cap_exceeded")
        self.assertEqual(self.events(run, "r3_a_version_fallback"), [])

    def test_the_current_version_is_kept_when_it_already_meets_the_cap(self):
        folder = self.folder()
        run = self.new_a(folder, self.cfg(max_ur=99, max_dr=99))
        res = self.drive_a(run, folder, edit=v2edit(self_check_says("CLASSIFICATION_DOUBT")))
        self.assertEqual(res["status"], "completed", res)
        self.assertEqual(self.events(run, "r3_a_version_fallback"), [])


class B1Cap(P3Plumbing):
    """Condition B1 gets the same count control: the shared G1 finding, non-waivable, before any list is exported."""
    def start(self, name, **cap_kw):
        folder = self.fresh(name)
        cfg = V3()
        cfg["count_cap"] = cap_kw
        case, b1 = self.mas(folder, config=cfg, backend=ClaudeCodeTaskBackend())
        return b1, self.pump_b1(b1, folder, edit=v2edit())

    def test_b1_gate_one_raises_the_cap_issue_and_exports_nothing(self):
        b1, st = self.start("b1cap_over", max_ur=1, max_dr=20)
        self.assertEqual(st["status"], "awaiting_human", st)  # no uncaught CountCapExceeded any more
        self.assertIn("R3_COUNT_CAP_EXCEEDED", open_codes(b1))
        self.assertFalse(list((b1.run_dir / "exchange").glob("X01-*")) if (b1.run_dir / "exchange").exists() else [])

    def test_b1_inside_the_cap_has_no_cap_issue(self):
        b1, st = self.start("b1cap_in", max_ur=99, max_dr=99)
        self.assertNotIn("R3_COUNT_CAP_EXCEEDED", open_codes(b1))

    def test_the_cap_issue_is_not_waivable_and_a_run_without_the_key_has_none(self):
        from smpf_mas import r3_audit
        self.assertIn("R3_COUNT_CAP_EXCEEDED", r3_audit.NON_WAIVABLE)
        self.assertEqual(r3_audit._cap_finding("stage1", 50, {}), [])
        self.assertEqual(r3_audit._cap_finding("stage1", 10, {"count_cap": {"max_ur": 10}}), [])
        self.assertEqual(len(r3_audit._cap_finding("stage2", 21, {"count_cap": {"max_dr": 20}})), 1)


if __name__ == "__main__":
    unittest.main()
