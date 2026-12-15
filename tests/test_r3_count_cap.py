"""Engine 0.34.0: the shared question-list cap (max_ur / max_dr, researcher's instruction of 2026-12-15, DEVELOPMENT) and
the R-A2 stage-2 isolation of a mandatory (T4) DR. Synthetic case, test channel; nothing here is a person's decision.
"""
import unittest

from smpf_mas import consensus, r3_a_handover as ra, r3_count_cap as cap
from smpf_mas.schema import validate_named  # noqa: F401

from tests.test_r3_a_handover import self_check_says
from tests.test_r3_a_ra2 import RA2, RA2Flows
from tests.test_r3_b6 import cli


def with_cap(cfg, **c):
    cfg = dict(cfg)
    cfg[cap.CONFIG_KEY] = dict(c)
    return cfg


class FakeCtx:
    def __init__(self, config):
        self.config = config


class CapUnits(unittest.TestCase):
    def test_caps_parse_and_absent_means_no_cap(self):
        self.assertEqual(cap.caps(None), {})
        self.assertEqual(cap.caps({}), {})
        self.assertEqual(cap.caps({"count_cap": {"max_ur": 10, "max_dr": 20}}), {"max_ur": 10, "max_dr": 20})
        self.assertEqual(cap.caps({"count_cap": {"max_ur": True, "max_dr": 0, "other": 3}}), {})
        self.assertFalse(cap.configured({"count_cap": {}}))

    def test_the_export_guard_refuses_only_over_the_cap_and_only_when_configured(self):
        cfg = {"count_cap": {"max_ur": 10, "max_dr": 20}}
        cap.guard_export(cfg, 5, 10)
        cap.guard_export(cfg, 10, 20)
        cap.guard_export({}, 5, 99)
        cap.guard_export(None, 10, 99)
        with self.assertRaises(cap.CountCapExceeded):
            cap.guard_export(cfg, 5, 11)
        with self.assertRaises(cap.CountCapExceeded):
            cap.guard_export(cfg, 10, 21)
        self.assertTrue(issubclass(cap.CountCapExceeded, consensus.ConsensusError))  # B1 handlers still apply

    def test_the_shared_export_function_of_a_and_b1_refuses_an_over_cap_list_before_writing_anything(self):
        items = [{"id": f"UR{i:02d}", "text": "x", "src": {}} for i in range(1, 12)]
        with self.assertRaises(cap.CountCapExceeded):  # raised before the run's memory is even opened
            consensus.ensure_export(FakeCtx({"count_cap": {"max_ur": 10, "max_dr": 20}}), "unused", 5, items, "now")
        items = [{"id": f"DR{i:02d}", "text": "x", "src": {}, "linked": []} for i in range(1, 22)]
        with self.assertRaises(cap.CountCapExceeded):
            consensus.ensure_export(FakeCtx({"count_cap": {"max_ur": 10, "max_dr": 20}}), "unused", 10, items, "now")

    def test_exceeded_issue_and_packet_text(self):
        cfg = {"count_cap": {"max_ur": 10, "max_dr": 20}}
        self.assertIsNone(cap.exceeded_issue("stage1", 10, cfg))
        self.assertIsNone(cap.exceeded_issue("stage2", 20, cfg))
        self.assertIsNone(cap.exceeded_issue("stage1", 99, {}))
        i = cap.exceeded_issue("stage1", 25, cfg)
        self.assertEqual((i["code"], i["subject"]), ("R3_COUNT_CAP_EXCEEDED", "stage1/needs"))
        self.assertIn("same meaning", i["message"])
        self.assertIn("Evidence IDs", i["message"])
        self.assertIn("safety", cap.exceeded_issue("stage2", 21, cfg)["message"])
        self.assertEqual(cap.packet_input(cfg)["max_ur"], 10)
        self.assertIsNone(cap.packet_input({}))

    def test_lost_essentials_stage1_core_ur_must_stay_or_be_carried_by_a_core_ur(self):
        def env(*rows):
            return {"needs": [{"need_id": u, "evidence_ids": e} for u, e, _c in rows],
                    "ur_details": [{"need_id": u, "core_need": {"is_core": c}} for u, _e, c in rows]}
        base = env(("UR01", ["E1"], True), ("UR02", ["E2"], True), ("UR03", ["E3"], False))
        self.assertEqual(cap.lost_essentials("stage1", base, env(("UR01", ["E1", "E2"], True))), [])  # UR02 merged
        self.assertEqual(cap.lost_essentials("stage1", base, env(("UR01", ["E1"], True))), ["UR02"])  # dropped
        self.assertEqual(cap.lost_essentials("stage1", base, env(("UR01", ["E1", "E2"], False))), ["UR01", "UR02"])
        self.assertEqual(cap.lost_essentials("stage1", base, env(("UR01", ["E1"], True), ("UR02", ["E2"], True))), [])
        self.assertEqual(cap.lost_essentials("stage1", None, base), [])

    def test_lost_essentials_stage2_harm_assumptions_must_stay(self):
        def env(*aids):
            return {"requirements": [{"requirement_id": "DR01"}],
                    "dr_details": [{"requirement_id": "DR01", "r3_assumptions": [
                        {"assumption_id": a, "statement": "s", "harm_if_wrong": "h" if a.startswith("H") else None}
                        for a in aids]}]}
        self.assertEqual(cap.lost_essentials("stage2", env("H1", "H2", "N1"), env("H1")), ["H2"])
        self.assertEqual(cap.lost_essentials("stage2", env("H1"), env("H1", "N1")), [])

    def test_hard_issues_need_the_config_and_only_check_loss_after_a_cap_driven_reduction(self):
        cfg = {"count_cap": {"max_ur": 2}}
        base = {"needs": [{"need_id": f"UR0{i}", "evidence_ids": [f"E{i}"]} for i in (1, 2, 3)],
                "ur_details": [{"need_id": f"UR0{i}", "core_need": {"is_core": True}} for i in (1, 2, 3)]}
        self.assertEqual(cap.hard_issues("stage1", base, 3, None, {}), [])
        over = cap.hard_issues("stage1", base, 3, None, cfg)
        self.assertEqual([x["code"] for x in over], ["R3_COUNT_CAP_EXCEEDED"])
        self.assertEqual(over[0]["issue_key"], "stage1:R3_COUNT_CAP_EXCEEDED:stage1/needs")
        new = {"needs": [{"need_id": "UR01", "evidence_ids": ["E1"]}, {"need_id": "UR02", "evidence_ids": ["E2"]}],
               "ur_details": base["ur_details"][:2]}
        lost = cap.hard_issues("stage1", new, 2, base, cfg)  # within the cap but UR03 (core) vanished
        self.assertEqual([x["code"] for x in lost], ["R3_COUNT_CAP_ESSENTIAL_LOST"])
        self.assertIn("UR03", lost[0]["message"])
        self.assertEqual(cap.hard_issues("stage1", new, 2, new, {"count_cap": {"max_ur": 2}}), [])


class CapFlows(RA2Flows):
    def test_over_the_ur_cap_the_run_stops_before_the_step_5_list_and_nothing_is_exported(self):
        folder = self.folder()
        run = self.new_a(folder, with_cap(RA2(), max_ur=1, max_dr=20))  # the synthetic fixture has more than one UR
        res = self.drive_a(run, folder)
        self.assertEqual(res["status"], "stopped", res)
        st = run.state()
        self.assertEqual((st["stop"]["reason"], st["stop"]["stage"]), ("count_cap_exceeded", "stage1"))
        self.assertIn("R3_COUNT_CAP_EXCEEDED", st["stop"]["detail"])
        self.assertEqual(self.events(run, "r3_a_handover"), [])  # never handed over
        ev = self.events(run, "r3_count_cap_stop")
        self.assertTrue(ev and ev[0]["details"]["before_question_list"])
        self.assertNotIn("r3_k_export", st["done"])
        self.assertEqual(st["legal_stages"], [])  # the stage-1 self-check did not conclude: no legal stage yet
        self.assertFalse(list((run.run_dir / "exchange").glob("X01-*")) if (run.run_dir / "exchange").exists() else [])
        code, out = cli("r3-audit", run.run_dir)
        self.assertEqual(out["release"]["analysis_status"], "blocked")
        self.assertIn("count_cap_exceeded", out["release"]["reasons"][0])

    def test_over_the_dr_cap_the_run_stops_before_the_step_10_list(self):
        folder = self.folder()
        run = self.new_a(folder, with_cap(RA2(independent=True), max_ur=99, max_dr=1))
        res = self.drive_a(run, folder)
        self.assertEqual(res["status"], "stopped", res)
        st = run.state()
        self.assertEqual((st["stop"]["reason"], st["stop"]["stage"]), ("count_cap_exceeded", "stage2"))
        self.assertIn("r3_k_export", st["done"])  # the UR cap (99) was met; the Step-5 list went out
        self.assertNotIn("stage3", st["done"])
        self.assertFalse(list((run.run_dir / "exchange").glob("X03-*")) if (run.run_dir / "exchange").exists() else [])

    def test_inside_the_cap_nothing_changes_and_the_run_completes(self):
        folder = self.folder()
        run = self.new_a(folder, with_cap(RA2(independent=True), max_ur=99, max_dr=99))
        res = self.drive_a(run, folder, edit=self_check_says("CLASSIFICATION_DOUBT"))
        self.assertEqual(res["status"], "completed", res)
        self.assertEqual(self.events(run, "r3_count_cap_stop"), [])

    def test_the_cap_does_not_touch_a_run_without_the_key(self):
        folder = self.folder()
        run = self.new_a(folder, RA2(independent=True))
        res = self.drive_a(run, folder, edit=self_check_says("CLASSIFICATION_DOUBT"))
        self.assertEqual(res["status"], "completed", res)

    def test_t4_on_a_dr_is_isolated_and_the_calculation_goes_on_without_it(self):
        folder = self.folder()
        run = self.new_a(folder, RA2(independent=True))
        res = self.drive_a(run, folder, edit=self_check_says("SAFEGUARD_UNCLEAR", stage="stage2", subject="DR01"))
        st = run.state()
        h = st["self_check"]["stage2"]["handover"]
        iso = {x["id"]: x for x in h["isolated"]}
        self.assertEqual(sorted(iso), ["DR01"])
        self.assertEqual(iso["DR01"]["safety_status"], "unresolved_mandatory_limit")
        self.assertTrue(iso["DR01"]["touches_urs"])  # what it affects is recorded
        if h["dependency"]["ok"]:
            self.assertIn(res["status"], ("completed", "waiting_safety_review"), res)
            c2 = run.ctx.memory.view("single_llm").get("stage2/qfd_calc")
            self.assertNotIn("DR01", c2["active_requirement_ids"])
            self.assertIn("DR01", c2["excluded_requirement_ids"])
            self.assertEqual(ra.run_isolations(st["self_check"])[0]["dependency_ok"], True)
        else:
            self.assertEqual(res["status"], "stopped")
            self.assertEqual(st["stop"]["reason"], "safety_isolation_blocked")
            self.assertTrue(h["dependency"]["problems"])


if __name__ == "__main__":
    unittest.main()
