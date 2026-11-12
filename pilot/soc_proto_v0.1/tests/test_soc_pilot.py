"""Isolated tests for SOC-PROTO 0.1-pilot.

Fixtures are synthetic and in-memory; tests that read a live run only read
(never write) and are skipped when the run is absent. No LLM, no engine write.

    python -B -m unittest discover -s pilot/soc_proto_v0.1/tests -t pilot/soc_proto_v0.1
"""
import copy
import glob
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import unittest


def _rb(path):
    with open(path, "rb") as f:
        return f.read()


def jl(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


HERE = os.path.dirname(os.path.abspath(__file__))
PILOT = os.path.dirname(HERE)
ROOT = os.path.abspath(os.path.join(PILOT, "..", ".."))
sys.path.insert(0, PILOT)
import soc_pilot_check as chk  # noqa: E402

PROTO = chk.load_protocol()
LIVE = "C:/Users/YueLiao/AppData/Local/Temp/claude/9905ed52388a956f/1fa9be18-0037-4626-89cb-ee67cea3b9e4/scratchpad/live/"
PINNED = "c2edfc6af90820133439669d6fd1cb08bdf124470cf919a78a4a74911a180212"


def mini_cfg():
    ev = {
        "E1": {"class": "goal_value", "me_eligible": True},
        "E2": {"class": "mechanism_preference", "me_eligible": False},
        "E3": {"class": "goal_value", "me_eligible": True},
        "E4": {"class": "emotion", "me_eligible": False},
    }

    def dr(c_cls, m_cls, strong=(), ctx=(), adj=None, boundary=False):
        return {"evidence_ids": ["E1"], "linked_needs": [], "allowed_goal_evidence": sorted(set(strong) | set(ctx)),
                "goal_evidence_own_or_linked": list(strong), "goal_evidence_context_only": list(ctx), "adjudication": adj,
                "coding": {"comprehensibility": {"class": c_cls, "items": [], "note": "", "boundary": boundary},
                           "manageability": {"class": m_cls, "items": [], "note": "", "boundary": False}}}
    return {"case": "T", "evidence": ev, "drs": {
        "DR1": dr("none", "hypothesis_only", strong=["E1"]),
        "DR2": dr("core", "info_only", strong=["E1"]),
        "DR3": dr("bound_only", "control", strong=[], ctx=["E3"]),
        "DR4": dr("none", "none", strong=["E1"], adj="pilot adjudication: abstain retained (test)"),
    }}


def asm(rid, c=None, m=None, me=None, status="abstain", ev=("E1",), rat=""):
    return {"requirement_id": rid, "ratings": {"comprehensibility": c, "manageability": m, "meaningfulness": me},
            "status": status, "evidence_ids": list(ev), "system_level_rationale": rat}


TAGGED = "[SOC-C basis=N ev=] [SOC-M abstain reason=hypothesis_only] [SOC-Me abstain reason=no_goal_value]"


def rules(findings, level=None):
    return sorted({f["rule"] for f in findings if level is None or f["level"] == level})


class TestEvidenceClassification(unittest.TestCase):
    def test_taxonomy_complete_and_only_goal_value_is_me_eligible(self):
        for case in "CD":
            cfg = chk.load_config(case)
            for eid, e in cfg["evidence"].items():
                self.assertIn(e["class"], PROTO["evidence_classes"], (case, eid))
                self.assertEqual(e["me_eligible"], e["class"] in PROTO["dimensions"]["meaningfulness"]["rateable_evidence_classes"], (case, eid))

    def test_expected_goal_evidence_sets(self):
        goal = lambda c: sorted(e for e, v in chk.load_config(c)["evidence"].items() if v["me_eligible"])
        self.assertEqual(goal("C"), ["E09", "E10", "E15"])
        self.assertEqual(goal("D"), ["E02", "E08", "E09", "E14"])

    def test_preference_emotion_observation_never_me_eligible(self):
        for case in "CD":
            for eid, e in chk.load_config(case)["evidence"].items():
                if e["class"] in ("mechanism_preference", "information_preference", "emotion", "observation", "difficulty_or_question",
                                  "need_statement", "recollection_nonindependent"):
                    self.assertFalse(e["me_eligible"], (case, eid))

    def test_every_packet_evidence_is_classified(self):
        for case, pat in (("C", "SYN_C_SLEEP_COMPLETE_V2/B1/*/agent_tasks/soc_evaluator__evaluate_soc__a1__*/task.json"),
                          ("D", "SYN_D_ACTIVITY_COMPLETE_V2/B1/*/agent_tasks/soc_evaluator__evaluate_soc__a2__*/task.json")):
            files = glob.glob(LIVE + pat)
            if not files:
                self.skipTest("live packet absent")
            t = jl(files[0])
            ids = {e["evidence_id"] for e in t["inputs"]["evidence"]}
            self.assertEqual(ids, set(chk.load_config(case)["evidence"]))

    def test_dr09_boundary_is_recorded_as_adjudicated_abstention(self):
        self.assertIn("abstain retained", chk.load_config("C")["drs"]["DR09"]["adjudication"])


class TestAbstention(unittest.TestCase):
    cfg = mini_cfg()

    def run_one(self, a):
        return chk.check_output({"assessments": [a]}, self.cfg, PROTO)

    def test_null_dimension_requires_abstain_status(self):
        self.assertIn("R-STATUS", rules(self.run_one(asm("DR2", c=5, status="proposed", rat=TAGGED)), "fail"))
        self.assertNotIn("R-STATUS", rules(self.run_one(asm("DR2", c=5, status="abstain", rat=TAGGED)), "fail"))

    def test_hypothesis_only_cell_must_abstain(self):
        fs = self.run_one(asm("DR1", c=2, m=3, status="abstain", rat="[SOC-C basis=N ev=] [SOC-M basis=T ev=E1]"))
        self.assertIn("R-H1", rules(fs, "fail"))
        fs = self.run_one(asm("DR1", c=2, status="abstain", rat="[SOC-C basis=N ev=] [SOC-M abstain reason=hypothesis_only]"))
        self.assertNotIn("R-H1", rules(fs, "fail"))

    def test_missing_evidence_is_never_turned_into_a_rating(self):
        a = asm("DR1", status="abstain", rat="[SOC-C abstain reason=other] [SOC-M abstain reason=hypothesis_only] [SOC-Me abstain reason=no_goal_value]")
        before = copy.deepcopy(a)
        fs = self.run_one(a)
        self.assertEqual(a, before)
        self.assertEqual(rules(fs, "fail"), [])
        self.assertTrue(all("rating" not in f for f in fs))

    def test_zero_and_reserved_values_rejected(self):
        for v in (0, 1, 7, 8, 2.5, True):
            fs = self.run_one(asm("DR2", c=v, m=2, me=None, status="abstain", rat=TAGGED))
            self.assertIn("R-RANGE", rules(fs, "fail"), v)

    def test_low_rating_without_basis_rejected(self):
        a = asm("DR4", c=2, m=2, me=None, status="abstain", rat="[SOC-C basis=H ev=] [SOC-M basis=N ev=]")
        self.assertIn("R-LOW", rules(self.run_one(a), "fail"))

    def test_d1_eligible_is_reported_as_change_not_as_rating(self):
        fs = self.run_one(asm("DR2", c=None, m=None, status="abstain", rat="[SOC-C abstain reason=other] [SOC-M abstain reason=other] [SOC-Me abstain reason=no_goal_value]"))
        self.assertIn("D1-ELIGIBLE", rules(fs, "change"))


class TestMeaningfulnessEvidence(unittest.TestCase):
    cfg = mini_cfg()

    def run_one(self, **kw):
        return chk.check_output({"assessments": [asm(**kw)]}, self.cfg, PROTO)

    def test_me_rating_needs_goal_value_evidence(self):
        fs = self.run_one(rid="DR2", c=5, m=2, me=5, status="proposed", ev=("E2", "E4"),
                          rat="[SOC-C basis=T ev=E1] [SOC-M basis=N ev=] [SOC-Me basis=U ev=E2,E4]")
        self.assertIn("R-ME-GOAL", rules(fs, "fail"))

    def test_me_rating_with_goal_evidence_in_allowed_set_passes(self):
        fs = self.run_one(rid="DR2", c=5, m=2, me=5, status="proposed", ev=("E1",),
                          rat="[SOC-C basis=T ev=E1] [SOC-M basis=N ev=] [SOC-Me basis=U ev=E1]")
        self.assertEqual([r for r in rules(fs, "fail") if r.startswith("R-ME")], [])

    def test_goal_evidence_outside_allowed_set_rejected(self):
        fs = self.run_one(rid="DR2", c=5, m=2, me=5, status="proposed", ev=("E1",),
                          rat="[SOC-C basis=T ev=E1] [SOC-M basis=N ev=] [SOC-Me basis=U ev=E3]")
        self.assertIn("R-ME-LINK", rules(fs, "fail"))

    def test_context_only_goal_evidence_needs_adjudication(self):
        fs = self.run_one(rid="DR3", c=3, m=5, me=4, status="proposed", ev=("E3",),
                          rat="[SOC-C basis=T ev=E1] [SOC-M basis=T ev=E1] [SOC-Me basis=U ev=E3]")
        self.assertIn("R-ME-CTX", rules(fs, "warn"))

    def test_pending_adjudication_blocks_rating(self):
        fs = self.run_one(rid="DR4", c=2, m=2, me=4, status="proposed", ev=("E1",),
                          rat="[SOC-C basis=N ev=] [SOC-M basis=N ev=] [SOC-Me basis=U ev=E1]")
        self.assertIn("R-ME-ADJ", rules(fs, "fail"))

    def test_abstention_without_goal_evidence_is_valid(self):
        cfg = copy.deepcopy(self.cfg)
        cfg["drs"]["DR2"]["goal_evidence_own_or_linked"] = []
        cfg["drs"]["DR2"]["allowed_goal_evidence"] = []
        fs = chk.check_output({"assessments": [asm("DR2", c=5, m=2, status="abstain", rat=TAGGED.replace("[SOC-C basis=N ev=]", "[SOC-C basis=T ev=E1] [SOC-M basis=N ev=]").replace(" [SOC-M abstain reason=hypothesis_only]", ""))]}, cfg, PROTO)
        self.assertIn("D2-ABSTAIN", rules(fs, "info"))
        self.assertEqual(rules(fs, "fail"), [])

    def test_real_outputs_have_no_unsupported_me_inference(self):
        for case, pat in (("C", "SYN_C_SLEEP_COMPLETE_V2/B1/*/agent_tasks/soc_evaluator__evaluate_soc__a1__*/output.json"),
                          ("D", "SYN_D_ACTIVITY_COMPLETE_V2/B1/*/agent_tasks/soc_evaluator__evaluate_soc__a2__*/output.json")):
            files = glob.glob(LIVE + pat)
            if not files:
                self.skipTest("live output absent")
            fs = chk.check_output(jl(files[0]), chk.load_config(case), PROTO)
            self.assertEqual([f for f in fs if f["level"] == "fail" and f["rule"].startswith("R-ME")], [], case)


class TestConsistency(unittest.TestCase):
    def test_same_class_same_band_across_cases(self):
        cfgA, cfgB = mini_cfg(), mini_cfg()
        outA = {"assessments": [asm("DR2", c=5, m=2, status="abstain")]}
        outB = {"assessments": [asm("DR2", c=6, m=2, status="abstain")]}
        res = chk.consistency([("A", outA, cfgA), ("B", outB, cfgB)], PROTO)
        self.assertTrue(all(r["consistent"] for r in res))

    def test_info_only_manageability_must_agree_across_cases(self):
        cfgA, cfgB = mini_cfg(), mini_cfg()
        outA = {"assessments": [asm("DR2", c=5, m=2, status="abstain")]}
        outB = {"assessments": [asm("DR2", c=5, m=4, status="abstain")]}
        res = chk.consistency([("A", outA, cfgA), ("B", outB, cfgB)], PROTO)
        bad = [r for r in res if not r["consistent"]]
        self.assertEqual([(r["dim"], r["class"]) for r in bad], [("manageability", "info_only")])

    def test_equivalent_characteristics_share_a_class_across_c_and_d(self):
        c, d = chk.load_config("C"), chk.load_config("D")
        # information-only manageability: C DR06/07/08/12 vs D DR05/06/07/09
        for rid in ("DR06", "DR07", "DR08", "DR12"):
            self.assertEqual(c["drs"][rid]["coding"]["manageability"]["class"], "info_only")
        for rid in ("DR05", "DR06", "DR07", "DR09"):
            self.assertEqual(d["drs"][rid]["coding"]["manageability"]["class"], "info_only")
        # user-set limit or window or choice: control in both cases
        for rid in ("DR01", "DR02", "DR03", "DR09"):
            self.assertEqual(c["drs"][rid]["coding"]["manageability"]["class"], "control")

    def test_real_outputs_conformity_summary(self):
        runs = []
        for case, pat in (("C", "SYN_C_SLEEP_COMPLETE_V2/B1/*/agent_tasks/soc_evaluator__evaluate_soc__a1__*/output.json"),
                          ("D", "SYN_D_ACTIVITY_COMPLETE_V2/B1/*/agent_tasks/soc_evaluator__evaluate_soc__a2__*/output.json")):
            files = glob.glob(LIVE + pat)
            if not files:
                self.skipTest("live output absent")
            runs.append((case, jl(files[0]), chk.load_config(case)))
        outside = [(r["dim"], r["class"], c) for r in chk.consistency(runs, PROTO) for c in r["outside_band"]]
        # documented non-conformities of the CURRENT outputs (not edited):
        # C DR04 manageability 5 (system-automatic restore only); D DR04 manageability 6 (mechanism is a design hypothesis)
        self.assertEqual(sorted(outside), [("manageability", "hypothesis_only", ("D", "DR04", 6)),
                                           ("manageability", "system_auto", ("C", "DR04", 5))])


class TestTagParsing(unittest.TestCase):
    def test_tags(self):
        t = chk.parse_tags("x [SOC-C basis=T ev=E1,E2] [SOC-Me abstain reason=no_goal_value] [SOC-M basis=N ev=]")
        self.assertEqual(t["C"], {"basis": "T", "ev": ["E1", "E2"], "abstain": False})
        self.assertTrue(t["Me"]["abstain"])
        self.assertEqual(t["M"]["basis"], "N")


class TestNoUnintendedCalculationChange(unittest.TestCase):
    def test_scoring_module_hash_is_the_pinned_one(self):
        p = os.path.join(ROOT, "03_QFD_SOC_Scoring", "smpf_scoring.py")
        self.assertEqual(hashlib.sha256(_rb(p)).hexdigest(), PINNED)

    def test_soc_weighted_still_rejects_missing_dimension(self):
        spec = importlib.util.spec_from_file_location("smpf_scoring_pilot_probe", os.path.join(ROOT, "03_QFD_SOC_Scoring", "smpf_scoring.py"))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        w = {"comprehensibility": 1 / 3, "manageability": 1 / 3, "meaningfulness": 1 / 3}
        with self.assertRaises(ValueError):
            m.soc_weighted({"DR1": {"comprehensibility": 4, "manageability": None, "meaningfulness": 4}}, w)
        self.assertAlmostEqual(m.soc_weighted({"DR1": {"comprehensibility": 7, "manageability": 4, "meaningfulness": 1}}, w)["DR1"], (1 + 0.5 + 0) / 3)

    def test_checker_does_not_touch_live_runs(self):
        files = glob.glob(LIVE + "SYN_C_SLEEP_COMPLETE_V2/B1/*/memory.sqlite") + glob.glob(LIVE + "SYN_D_ACTIVITY_COMPLETE_V2/B1/*/memory.sqlite")
        if not files:
            self.skipTest("live runs absent")
        h = lambda: [hashlib.sha256(_rb(f)).hexdigest() for f in files]
        before = h()
        for case, pat in (("C", "SYN_C_SLEEP_COMPLETE_V2/B1/*/agent_tasks/soc_evaluator__evaluate_soc__a1__*/output.json"),
                          ("D", "SYN_D_ACTIVITY_COMPLETE_V2/B1/*/agent_tasks/soc_evaluator__evaluate_soc__a2__*/output.json")):
            chk.check_output(jl(glob.glob(LIVE + pat)[0]), chk.load_config(case), PROTO)
        self.assertEqual(h(), before)

    def test_engine_scoring_and_package_files_equal_git_head(self):
        r = subprocess.run(["git", "diff", "--quiet", "HEAD", "--", "smpf_mas/agents", "smpf_mas/workflow.py", "smpf_mas/scoring.py",
                            "smpf_mas/prompts", "smpf_mas/soc_review.py", "03_QFD_SOC_Scoring", "02_SMPF_Method_Rules", "05_Workflow_and_Stage_Gates",
                            "06_Data_Schemas_and_Evidence"], cwd=ROOT)
        self.assertEqual(r.returncode, 0)

    def test_protocol_changes_no_scale_or_weight(self):
        self.assertFalse(PROTO["frozen"])
        self.assertFalse(PROTO["formal_evaluation"])
        for k in ("1-7 scale", "(x-1)/6 normalization", "SOC weights", "QFD x SOC formula", "Gate thresholds"):
            self.assertIn(k, PROTO["unchanged"])
        for dim in ("comprehensibility", "manageability"):
            for band in PROTO["dimensions"][dim]["proposed_bands"].values():
                self.assertTrue(all(2 <= x <= 6 for x in band))  # 1 and 7 reserved


if __name__ == "__main__":
    unittest.main()
