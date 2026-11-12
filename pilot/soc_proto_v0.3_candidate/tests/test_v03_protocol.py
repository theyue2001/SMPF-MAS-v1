"""Isolated verification of the SOC-PROTO v0.3-candidate protocol.

Groups: protocol integrity, rating-anchor consistency, evidence sufficiency, abstention behavior, DR09, cross-case
consistency, effects of refinements R1 to R3, no unintended change. No LLM, no engine write, no run write. Live files are
only read; tests that need them skip when they are absent.

Run:  python -B -m unittest discover -s pilot/soc_proto_v0.3_candidate/tests -t pilot/soc_proto_v0.3_candidate
"""
import ast
import copy
import glob
import hashlib
import importlib.util
import itertools
import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
PILOT = os.path.dirname(PKG)
ROOT = os.path.dirname(PILOT)
sys.path.insert(0, PKG)
import build_protocol_md as bmd  # noqa: E402
import check_v03 as chk  # noqa: E402
import ladder  # noqa: E402
import spec_eval  # noqa: E402

LIVE = "C:/Users/YueLiao/AppData/Local/Temp/claude/9905ed52388a956f/1fa9be18-0037-4626-89cb-ee67cea3b9e4/scratchpad/live/"
SRC = {"C": "SYN_C_SLEEP_COMPLETE_V2/B1/*/agent_tasks/soc_evaluator__evaluate_soc__a1__*/output.json",
       "D": "SYN_D_ACTIVITY_COMPLETE_V2/B1/*/agent_tasks/soc_evaluator__evaluate_soc__a2__*/output.json"}
PKT = {"C": "SYN_C_SLEEP_COMPLETE_V2/B1/*/agent_tasks/soc_evaluator__evaluate_soc__a1__*/task.json",
       "D": "SYN_D_ACTIVITY_COMPLETE_V2/B1/*/agent_tasks/soc_evaluator__evaluate_soc__a2__*/task.json"}
TF = (False, True)
DIMS = ("comprehensibility", "manageability", "meaningfulness")
SHORT = {"comprehensibility": "C", "manageability": "M", "meaningfulness": "Me"}


def jl(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def rb(path):
    with open(path, "rb") as f:
        return f.read()


def rt(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def live(kind, case):
    files = glob.glob(LIVE + kind[case])
    if not files:
        raise unittest.SkipTest("live file absent")
    return files[0]


P = jl(os.path.join(PKG, "protocol_v0.3_candidate.json"))
SPEC = P["ladder_spec"]


def c_attrs(**k):
    base = {"main": [], "e": False, "central": False, "verified": False, "open_dep": False, "hyp_only": False, "u_ids": [],
            "core_specific": True, "checked_all": True}
    base.update(k)
    return base


def m_attrs(**k):
    base = {"types": [], "auto_d": False, "e": False, "narrow": False, "verified": False, "open_dep": False, "hyp_only": False,
            "u_ids": [], "core_specific": True, "checked_all": True}
    base.update(k)
    return base


def grid(dim):
    if dim == "comprehensibility":
        for main in ([], ["b"], ["a", "b"]):
            for e, c, v, o, h, u, cs, ca, ab in itertools.product(TF, TF, TF, TF, TF, ([], ["E01"]), TF, TF, (None, "vague_text")):
                yield {"main": main, "e": e, "central": c, "verified": v, "open_dep": o, "hyp_only": h, "u_ids": u,
                       "core_specific": cs, "checked_all": ca, "abstain_reason": ab}
    elif dim == "manageability":
        for types in ([], ["a"], ["a", "b"]):
            for auto, e, nar, v, o, h, u, cs, ca, ab in itertools.product(TF, TF, TF, TF, TF, TF, ([], ["E01"]), TF, TF, (None, "vague_text")):
                yield {"types": types, "auto_d": auto, "e": e, "narrow": nar, "verified": v, "open_dep": o, "hyp_only": h,
                       "u_ids": u, "core_specific": cs, "checked_all": ca, "abstain_reason": ab}
    else:
        for tier, link, v, o, adj in itertools.product((None, "S", "L", "C"), (None, "R", "E", "P", "M", "X", "Z"), TF, TF, TF):
            yield {"tier": tier, "link": link, "verified": v, "open_dep": o, "adjudicated": adj}


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    saved = list(sys.path)
    sys.path.insert(0, os.path.dirname(path))
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.path[:] = saved
    return mod


def tagged_output(case, rid, tags, ratings):
    """A minimal output for one DR: ratings and tags for the three dimensions."""
    return {"assessments": [{"requirement_id": rid, "ratings": dict(zip(DIMS, ratings)),
                             "status": "abstain" if any(r is None for r in ratings) else "proposed",
                             "system_level_rationale": " ".join(tags)}]}


class TestProtocolIntegrity(unittest.TestCase):
    def test_status_flags(self):
        s = P["status"]
        self.assertEqual(s["stage"], "candidate")
        for k in ("validated", "frozen", "formal_evaluation", "applied_to_live_cases", "d3_authorized", "dr09_resolved", "refinements_confirmed"):
            self.assertFalse(s[k], k)
        self.assertIn("pilot use only", s["pilot_use"])

    def test_researcher_decisions_are_recorded_verbatim(self):
        d = P["researcher_decisions_round40"]
        self.assertEqual(d["A1"], "Conditionally approve the candidate comprehensibility and manageability rating criteria for pilot use only.")
        self.assertIn("Keep DR09 unresolved for researcher adjudication.", d["A2"])
        self.assertIn("Do not impose a maximum rating of 3 without an independently justified and approved rule.", d["A2"])
        self.assertEqual(d["A3"], "Do not authorize a live Case C rerun yet.")

    def test_four_layers_and_unique_ids(self):
        ids = [r["id"] for r in P["rules"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual({r["layer"] for r in P["rules"]}, {"SMPF_EXISTING", "PILOT_CANDIDATE", "MAS_MECHANISM", "NEEDS_AUTHORIZATION"})
        for r in P["rules"]:
            self.assertTrue(r["id"][0] == {"SMPF_EXISTING": "S", "PILOT_CANDIDATE": "P", "MAS_MECHANISM": "M", "NEEDS_AUTHORIZATION": "X"}[r["layer"]], r["id"])
            self.assertIn(r["id"], bmd.ZH, r["id"])

    def test_smpf_rules_cite_real_text(self):
        for r in (x for x in P["rules"] if x["layer"] == "SMPF_EXISTING"):
            s = r["source"]
            text = rt(os.path.join(ROOT, s["file"]))
            self.assertIn(s["quote"], text, r["id"])
            if s.get("line"):
                self.assertIn(s["quote"], text.splitlines()[s["line"] - 1], (r["id"], s["line"]))
            self.assertNotIn("approval", r, "an existing SMPF requirement carries no pilot approval")

    def test_mas_rules_cite_real_files_and_quotes(self):
        for r in (x for x in P["rules"] if x["layer"] == "MAS_MECHANISM"):
            s = r["source"]
            path = os.path.join(ROOT, s["file"])
            self.assertTrue(os.path.exists(path), (r["id"], s["file"]))
            self.assertIn(s["quote"], rt(path), r["id"])

    def test_pilot_rules_have_approval_readiness_and_change(self):
        ready = {"ready_for_pilot", "ready_pending_confirmation", "needs_refinement", "blocked_on_researcher"}
        for r in (x for x in P["rules"] if x["layer"] == "PILOT_CANDIDATE"):
            self.assertTrue(r["approval"].startswith(("A1", "A2")), r["id"])
            self.assertIn(r["readiness"], ready, r["id"])
            self.assertIn("change_from_v0.2", r)
            self.assertTrue(r["readiness"] != "ready_for_pilot" or r["change_from_v0.2"] in ("none", "R4", "R1"), r["id"])

    def test_authorization_rules_are_open_or_not_authorized(self):
        for r in (x for x in P["rules"] if x["layer"] == "NEEDS_AUTHORIZATION"):
            self.assertRegex(r["status"], r"^(not authorized|not proposed|open|optional)", r["id"])
        d3 = next(r for r in P["rules"] if r["id"] == "X-01")
        self.assertIn("not authorized", d3["status"])

    def test_ambiguity_map_is_complete_and_two_way_consistent(self):
        ids = {r["id"] for r in P["rules"]}
        derived = {}
        for r in P["rules"]:
            for u in r["u"]:
                derived.setdefault(u, set()).add(r["id"])
        self.assertEqual(set(P["ambiguity_map"]), {f"U{i}" for i in range(1, 11)})
        for u, rules in P["ambiguity_map"].items():
            self.assertTrue(set(rules) <= ids, u)
            self.assertEqual(set(rules), derived[u], u)

    def test_refinements_are_flagged(self):
        R = P["refinements_from_v0.2"]
        self.assertEqual(set(R), {"R1", "R2", "R3", "R4"})
        self.assertTrue(R["R2"]["needs_confirmation"] and R["R3"]["needs_confirmation"])
        self.assertFalse(R["R1"]["needs_confirmation"])
        confirmed = [r for r in P["rules"] if r["id"] == "X-02"][0]
        self.assertEqual(confirmed["status"], "open")

    def test_markdown_is_the_rendering_of_the_json(self):
        self.assertEqual(rt(os.path.join(PKG, "PROTOCOL_v0.3_candidate.md")), bmd.render(P))

    def test_display_values_are_translated(self):
        for r in P["rules"]:
            if r["layer"] == "PILOT_CANDIDATE":
                self.assertIn(r["approval"], bmd.APPROVAL_ZH, r["id"])
                self.assertIn(r["change_from_v0.2"], bmd.CHANGE_ZH, r["id"])
                self.assertIn(r["readiness"], bmd.READY_ZH, r["id"])
            if r["layer"] == "NEEDS_AUTHORIZATION":
                self.assertIn(r["status"], bmd.STATUS_ZH, r["id"])

    def test_every_refinement_and_abstention_has_chinese_text(self):
        self.assertEqual(set(bmd.ZH_REF), set(P["refinements_from_v0.2"]))
        self.assertEqual(set(bmd.ZH_AB), set(P["mandatory_abstention"]))


class TestRatingAnchorConsistency(unittest.TestCase):
    """The documented ladder (JSON spec) and the implementation agree on every attribute combination."""

    def test_spec_equals_implementation_on_the_full_grid(self):
        n = 0
        for dim in DIMS:
            for a in grid(dim):
                n += 1
                lv, why = ladder.level(dim, a)
                slv, swhy = spec_eval.level_from_spec(SPEC, dim, a)
                self.assertEqual(lv, slv, (dim, a))
                if not a.get("abstain_reason"):
                    self.assertEqual(why, swhy, (dim, a))
        self.assertGreater(n, 4000)

    def test_reachable_levels_equal_documented_anchors(self):
        for dim in DIMS:
            reach = {ladder.level(dim, a)[0] for a in grid(dim)} - {None}
            documented = set()
            for key in P["anchors"][dim]:
                if key in ("abstain", "1,7", "2,3"):
                    continue
                documented.add(int(key))
            self.assertEqual(reach, documented, dim)

    def test_reserved_and_unassigned_levels_are_unreachable(self):
        for dim in DIMS:
            reach = {ladder.level(dim, a)[0] for a in grid(dim)}
            self.assertFalse(reach & {1, 7}, dim)
        me = {ladder.level("meaningfulness", a)[0] for a in grid("meaningfulness")}
        self.assertFalse(me & {2, 3}, "meaningfulness 2 and 3 are unassigned in the pilot (R1)")
        self.assertEqual(me - {None}, {4, 5, 6})
        self.assertEqual(P["reserved_levels"], [1, 7])

    def test_each_documented_example_matches_its_anchor_level(self):
        for dim in DIMS:
            coding_cache = {}
            for key, a in P["anchors"][dim].items():
                ex = a["example"]
                if not ex:
                    continue
                case = ex["case"]
                coding = coding_cache.setdefault(case, chk.load_coding(case))
                cfg = chk.load_cfg(case)
                attrs = chk.attrs_from_coding(coding, cfg, ex["dr"], dim, {}, case)
                lv, _ = ladder.level(dim, attrs)
                if key == "abstain":
                    self.assertIsNone(lv, (dim, ex))
                else:
                    self.assertEqual(lv, int(key), (dim, key, ex))
                self.assertEqual(ex["dim"], SHORT[dim])

    def test_basis_of_each_anchor_matches_the_rule(self):
        for dim in ("comprehensibility", "manageability"):
            for key, a in P["anchors"][dim].items():
                if key.isdigit():
                    self.assertEqual(a["basis"], ladder.expected_basis(dim, int(key)), (dim, key))
        for key, a in P["anchors"]["meaningfulness"].items():
            if key.isdigit():
                self.assertEqual(a["basis"], "U")

    def test_monotone_more_characteristics_never_lower_the_level(self):
        def lvv(dim, a):
            return ladder.level(dim, a)[0]
        for e, v, o, u, cs, ca in itertools.product(TF, TF, TF, ([], ["E01"]), TF, TF):
            base = c_attrs(e=e, verified=v, open_dep=o, u_ids=u, core_specific=cs, checked_all=ca)
            one = c_attrs(main=["b"], central=True, verified=v, open_dep=o, u_ids=u, e=e)
            two = c_attrs(main=["a", "b"], central=True, verified=v, open_dep=o, u_ids=u, e=e)
            if lvv("comprehensibility", base) is not None:
                self.assertLessEqual(lvv("comprehensibility", base), lvv("comprehensibility", one))
            self.assertLessEqual(lvv("comprehensibility", one), lvv("comprehensibility", two))
        for o, n_, v, u in itertools.product(TF, TF, TF, ([], ["E01"])):
            res = m_attrs(e=True)
            auto = m_attrs(auto_d=True)
            one = m_attrs(types=["a"], narrow=n_, verified=v, open_dep=o, u_ids=u)
            self.assertLessEqual(lvv("manageability", res), lvv("manageability", auto))
            self.assertLessEqual(lvv("manageability", res), lvv("manageability", one))
        for dim in ("comprehensibility", "manageability"):
            for a in grid(dim):
                if a.get("abstain_reason") or a.get("hyp_only"):
                    continue
                lv = ladder.level(dim, a)[0]
                worse = dict(a, open_dep=True)
                if lv is not None and ladder.level(dim, worse)[0] is not None:
                    self.assertLessEqual(ladder.level(dim, worse)[0], lv)

    def test_open_dependency_never_raises_and_user_evidence_only_matters_at_six(self):
        for dim in ("comprehensibility", "manageability"):
            for a in grid(dim):
                lv = ladder.level(dim, a)[0]
                if lv is None:
                    continue
                with_u = dict(a, u_ids=["E01"])
                no_u = dict(a, u_ids=[])
                l_with, l_no = ladder.level(dim, with_u)[0], ladder.level(dim, no_u)[0]
                self.assertTrue(l_with == l_no or (l_with == 6 and l_no == 5), (dim, a))

    def test_six_needs_every_condition(self):
        base = c_attrs(main=["a", "b"], central=True, verified=True, u_ids=["E01"])
        self.assertEqual(ladder.level("comprehensibility", base)[0], 6)
        for k, bad in (("main", ["a"]), ("central", False), ("verified", False), ("u_ids", []), ("open_dep", True)):
            self.assertLess(ladder.level("comprehensibility", dict(base, **{k: bad}))[0], 6, k)
        mb = m_attrs(types=["a", "b"], verified=True, u_ids=["E01"])
        self.assertEqual(ladder.level("manageability", mb)[0], 6)
        for k, bad in (("types", ["a"]), ("verified", False), ("u_ids", []), ("open_dep", True), ("narrow", True)):
            self.assertLess(ladder.level("manageability", dict(mb, **{k: bad}))[0], 6, k)

    def test_levels_2_3_4_are_distinguished_by_stated_characteristics(self):
        self.assertEqual(ladder.level("comprehensibility", c_attrs())[0], 2)
        self.assertEqual(ladder.level("comprehensibility", c_attrs(e=True))[0], 3)
        self.assertEqual(ladder.level("comprehensibility", c_attrs(main=["c"]))[0], 4)
        self.assertEqual(ladder.level("comprehensibility", c_attrs(e=True, main=["c"], central=True, verified=False))[0], 4)
        self.assertEqual(ladder.level("manageability", m_attrs())[0], 2)
        self.assertEqual(ladder.level("manageability", m_attrs(e=True))[0], 3)
        self.assertEqual(ladder.level("manageability", m_attrs(auto_d=True))[0], 4)
        self.assertEqual(ladder.level("manageability", m_attrs(types=["a"], narrow=True, verified=True))[0], 4)
        self.assertEqual(ladder.level("manageability", m_attrs(types=["a"], verified=False))[0], 4)

    def test_pure_and_deterministic(self):
        for dim in DIMS:
            for a in itertools.islice(grid(dim), 0, 4000, 37):
                before = copy.deepcopy(a)
                first = ladder.level(dim, a)
                self.assertEqual(a, before)
                self.assertEqual(first, ladder.level(dim, a))


class TestEvidenceSufficiency(unittest.TestCase):
    def test_level_2_needs_the_n_gate_and_never_comes_from_missing_text(self):
        for dim, mk in (("comprehensibility", c_attrs), ("manageability", m_attrs)):
            self.assertEqual(ladder.level(dim, mk())[0], 2)
            self.assertEqual(ladder.level(dim, mk(core_specific=False)), (None, "absence_not_documented"))
            self.assertEqual(ladder.level(dim, mk(checked_all=False)), (None, "absence_not_documented"))
            self.assertEqual(ladder.level(dim, mk(core_specific=False, checked_all=False))[0], None)

    def test_no_low_level_follows_from_missing_user_evidence(self):
        for dim in ("comprehensibility", "manageability"):
            for a in grid(dim):
                lv = ladder.level(dim, a)[0]
                if lv is not None and lv <= 5:
                    self.assertEqual(ladder.level(dim, dict(a, u_ids=[]))[0], lv)

    def test_meaningfulness_without_goal_evidence_is_always_abstained(self):
        for a in grid("meaningfulness"):
            if a["tier"] is None:
                self.assertIsNone(ladder.level("meaningfulness", a)[0], a)

    def test_goal_value_class_is_the_only_meaningfulness_evidence(self):
        for case in "CD":
            cfg = chk.load_cfg(case)
            for eid, e in cfg["evidence"].items():
                self.assertEqual(e["me_eligible"], e["class"] == "goal_value", (case, eid))

    def test_tiers_follow_the_dr_evidence_lists(self):
        c, d = chk.load_cfg("C"), chk.load_cfg("D")
        self.assertEqual({r: chk.tier_for(c, r) for r in c["drs"] if chk.tier_for(c, r)}, {"DR08": "S", "DR09": "S", "DR11": "S"})
        tiers = {r: chk.tier_for(d, r) for r in d["drs"]}
        self.assertTrue(set(tiers.values()) <= {"S", "L", "C", None})
        for case, cfg in (("C", c), ("D", d)):
            for rid, dr in cfg["drs"].items():
                if chk.tier_for(cfg, rid) == "S":
                    self.assertTrue(set(dr["own_goal_evidence"]) <= set(dr["evidence_ids"]), (case, rid))

    def test_user_evidence_excludes_observations_and_recollections(self):
        for case in "CD":
            cfg = chk.load_cfg(case)
            for eid, e in cfg["evidence"].items():
                in_user = bool(chk.user_ids(cfg, [eid]))
                self.assertEqual(in_user, e["class"] not in ("observation", "recollection_nonindependent"))
            coding = chk.load_coding(case)
            for rid, d in coding["drs"].items():
                for key in ("C", "M"):
                    for e in d[key]["u_ids"]:
                        self.assertTrue(chk.user_ids(cfg, [e]), (case, rid, key, e))

    def test_tag_basis_must_match_the_level(self):
        # C DR10: documented absence = level 2, basis N with all items checked
        ok = "[SOC-C basis=N ev=E14 main=- central=0 verified=0 open=0 e=0 hyp=0 checked=abcfe]"
        out = tagged_output("C", "DR10", [ok, "[SOC-M abstain reason=other]", "[SOC-Me abstain reason=no_goal_value]"], [2, None, None])
        f = chk.check_output(out, "C", {})
        self.assertFalse([x for x in f if x["level"] == "fail" and x["dim"] == "comprehensibility"], f)
        # documented absence declared as basis T is not a documented absence: the ladder abstains
        bad_basis = ok.replace("basis=N", "basis=T")
        f = chk.check_output(tagged_output("C", "DR10", [bad_basis, "[SOC-M abstain reason=other]", "[SOC-Me abstain reason=no_goal_value]"], [2, None, None]), "C", {})
        self.assertIn("R-LADDER-ABST", {x["rule"] for x in f if x["level"] == "fail"})
        # level 6 declared with basis T
        six = "[SOC-C basis=T ev=E05 main=ab central=1 verified=1 open=0 e=0 hyp=0]"
        f = chk.check_output(tagged_output("C", "DR10", [six, "[SOC-M abstain reason=other]", "[SOC-Me abstain reason=no_goal_value]"], [6, None, None]), "C", {})
        self.assertIn("R-BASIS", {x["rule"] for x in f if x["level"] == "fail"})
        # level 4 declared with basis N
        four_n = "[SOC-C basis=N ev=E05 main=b central=0 verified=1 open=0 e=0 hyp=0 checked=abcfe]"
        f = chk.check_output(tagged_output("C", "DR10", [four_n, "[SOC-M abstain reason=other]", "[SOC-Me abstain reason=no_goal_value]"], [4, None, None]), "C", {})
        self.assertIn("R-BASIS", {x["rule"] for x in f if x["level"] == "fail"})
        # level 3 (bound only) with basis U is also rejected
        three_u = "[SOC-C basis=U ev=E01 main=- central=0 verified=1 open=0 e=1 hyp=0]"
        f = chk.check_output(tagged_output("C", "DR10", [three_u, "[SOC-M abstain reason=other]", "[SOC-Me abstain reason=no_goal_value]"], [3, None, None]), "C", {})
        self.assertIn("R-BASIS", {x["rule"] for x in f if x["level"] == "fail"})

    def test_n_basis_requires_the_checklist_and_no_items(self):
        no_check = "[SOC-C basis=N ev=E14 main=- central=0 verified=0 open=0 e=0 hyp=0]"
        f = chk.check_output(tagged_output("C", "DR10", [no_check, "[SOC-M abstain reason=other]", "[SOC-Me abstain reason=no_goal_value]"], [2, None, None]), "C", {})
        self.assertIn("R-TAG", {x["rule"] for x in f if x["level"] == "fail"})
        partial = "[SOC-C basis=N ev=E14 main=- central=0 verified=0 open=0 e=0 hyp=0 checked=abc]"
        f = chk.check_output(tagged_output("C", "DR10", [partial, "[SOC-M abstain reason=other]", "[SOC-Me abstain reason=no_goal_value]"], [2, None, None]), "C", {})
        self.assertTrue({x["rule"] for x in f if x["level"] == "fail"} & {"R-LADDER-ABST", "R-LADDER"}, f)
        items_present = "[SOC-C basis=N ev=E14 main=b central=1 verified=1 open=0 e=0 hyp=0 checked=abcfe]"
        f = chk.check_output(tagged_output("C", "DR10", [items_present, "[SOC-M abstain reason=other]", "[SOC-Me abstain reason=no_goal_value]"], [2, None, None]), "C", {})
        self.assertTrue({x["rule"] for x in f if x["level"] == "fail"} & {"R-LADDER", "R-BASIS"}, f)

    def test_rating_must_equal_the_level_of_the_declared_criteria(self):
        tag = "[SOC-C basis=T ev=E05 main=b central=1 verified=1 open=0 e=0 hyp=0]"
        for rating, expect_fail in ((5, False), (4, True), (6, True)):
            f = chk.check_output(tagged_output("C", "DR10", [tag, "[SOC-M abstain reason=other]", "[SOC-Me abstain reason=no_goal_value]"], [rating, None, None]), "C", {})
            self.assertEqual("R-LADDER" in {x["rule"] for x in f if x["level"] == "fail"}, expect_fail, rating)

    def test_incomplete_tag_and_range_are_rejected(self):
        short = "[SOC-C basis=T ev=E05 main=b]"
        f = chk.check_output(tagged_output("C", "DR10", [short, "[SOC-M abstain reason=other]", "[SOC-Me abstain reason=no_goal_value]"], [5, None, None]), "C", {})
        self.assertIn("R-TAG", {x["rule"] for x in f if x["level"] == "fail"})
        for bad in (1, 7, 0, 8, True, 4.5):
            out = tagged_output("C", "DR10", ["[SOC-C abstain reason=other]"] * 1 + ["[SOC-M abstain reason=other]", "[SOC-Me abstain reason=no_goal_value]"], [bad, None, None])
            f = chk.check_output(out, "C", {})
            self.assertIn("R-RANGE", {x["rule"] for x in f if x["level"] == "fail"}, bad)

    def test_me_tag_must_cite_goal_value_evidence_within_the_dr_set(self):
        me = "[SOC-Me basis=U ev=%s tier=S link=R verified=1 open=0 adj=none]"
        c_abst = "[SOC-C abstain reason=other]"
        m_abst = "[SOC-M abstain reason=other]"
        # DR08 cites only a non-goal item (E11, emotion): no goal_value evidence
        f = chk.check_output(tagged_output("C", "DR08", [c_abst, m_abst, me % "E11"], [None, None, 6]), "C", {})
        self.assertIn("R-ME-GOAL", {x["rule"] for x in f if x["level"] == "fail"})
        # DR10 has no goal evidence of its own, linked or in context: citing E09 is outside its allowed set
        f = chk.check_output(tagged_output("C", "DR10", [c_abst, m_abst, me % "E09"], [None, None, 6]), "C", {})
        self.assertIn("R-ME-LINK", {x["rule"] for x in f if x["level"] == "fail"})
        self.assertIn("R-ME-TIER", {x["rule"] for x in f if x["level"] == "fail"})
        ok = chk.check_output(tagged_output("C", "DR08", [c_abst, m_abst, me % "E09,E10"], [None, None, 6]), "C", {})
        self.assertFalse([x for x in ok if x["level"] == "fail" and x["dim"] == "meaningfulness"], ok)
        tier_bad = me.replace("tier=S", "tier=L") % "E09,E10"
        f = chk.check_output(tagged_output("C", "DR08", [c_abst, m_abst, tier_bad], [None, None, 4]), "C", {})
        self.assertIn("R-ME-TIER", {x["rule"] for x in f if x["level"] == "fail"})


class TestAbstentionBehavior(unittest.TestCase):
    def test_hypothesis_only_and_declared_abstention_always_win(self):
        for dim in ("comprehensibility", "manageability"):
            for a in grid(dim):
                if a["hyp_only"]:
                    self.assertEqual(ladder.level(dim, a), (None, "hypothesis_only"))
                elif a["abstain_reason"]:
                    self.assertEqual(ladder.level(dim, a), (None, "vague_text"))

    def test_object_mismatch_and_unresolved_links_abstain(self):
        for tier in ("S", "L", "C"):
            for v, o in itertools.product(TF, TF):
                self.assertIsNone(ladder.level("meaningfulness", {"tier": tier, "link": "M", "verified": v, "open_dep": o, "adjudicated": True})[0])
                for link, why in (("P", "partial_link_needs_resolution"), ("X", "conflict_needs_resolution")):
                    for adj in TF:
                        self.assertEqual(ladder.level("meaningfulness", {"tier": tier, "link": link, "verified": v, "open_dep": o, "adjudicated": adj}), (None, why))
        self.assertEqual(ladder.level("meaningfulness", {"tier": "C", "link": "E", "adjudicated": False}), (None, "context_only_needs_adjudication"))
        self.assertEqual(ladder.level("meaningfulness", {"tier": "C", "link": "E", "adjudicated": True})[0], 4)

    def test_abstention_is_never_a_checker_failure(self):
        for case in "CD":
            coding = chk.load_coding(case)
            for rid in coding["drs"]:
                tags = ["[SOC-C abstain reason=other]", "[SOC-M abstain reason=other]", "[SOC-Me abstain reason=no_goal_value]"]
                f = chk.check_output(tagged_output(case, rid, tags, [None, None, None]), case, {})
                self.assertFalse([x for x in f if x["level"] == "fail"], (case, rid, f))

    def test_unknown_abstain_reason_is_only_a_warning(self):
        f = chk.check_output(tagged_output("C", "DR10", ["[SOC-C abstain reason=whatever]", "[SOC-M abstain reason=other]", "[SOC-Me abstain reason=no_goal_value]"], [None] * 3), "C", {})
        self.assertEqual({x["level"] for x in f if x["rule"] == "R-TAG"}, {"warn"})

    def test_rated_tag_on_abstained_cell_and_missing_tag_are_rejected(self):
        rated_tag = "[SOC-C basis=T ev=E05 main=b central=1 verified=1 open=0 e=0 hyp=0]"
        f = chk.check_output(tagged_output("C", "DR10", [rated_tag, "[SOC-M abstain reason=other]", "[SOC-Me abstain reason=no_goal_value]"], [None, None, None]), "C", {})
        self.assertIn("R-TAG", {x["rule"] for x in f if x["level"] == "fail"})
        f = chk.check_output(tagged_output("C", "DR10", ["[SOC-C abstain reason=other]", "[SOC-M abstain reason=other]"], [None, 3, None]), "C", {})
        self.assertIn("R-TAG", {x["rule"] for x in f if x["level"] == "fail"})

    def test_cell_table_exposes_no_level_for_abstained_cells(self):
        for case in "CD":
            for r in chk.cell_table(jl(live(SRC, case)), case):
                if r["current"] == "abstain":
                    self.assertIsNone(r["delta"])
                    self.assertFalse({"level", "rating", "score", "candidate"} & set(r))
                    self.assertIn(r["status"], ("eligible", "abstain_required", "needs_adjudication"))

    def test_hypothesis_only_cells_by_case(self):
        for case, expect in (("C", {("DR05", "C"), ("DR05", "M"), ("DR11", "M"), ("DR13", "M")}), ("D", {("DR04", "C"), ("DR04", "M")})):
            coding, cfg = chk.load_coding(case), chk.load_cfg(case)
            got = set()
            for rid in coding["drs"]:
                for dim in ("comprehensibility", "manageability"):
                    if ladder.level(dim, chk.attrs_from_coding(coding, cfg, rid, dim, {}, case))[1] == "hypothesis_only":
                        got.add((rid, SHORT[dim]))
            self.assertEqual(got, expect, case)

    def test_every_hypothesis_label_in_the_dr_texts_is_recorded_in_the_coding(self):
        markers = ("暫定設計假設", "設計假設")
        for case in "CD":
            pkt = jl(live(PKT, case))
            coding = chk.load_coding(case)
            for r in pkt["inputs"]["approved_requirements"]:
                labelled = any(m in r["requirement_text"] for m in markers)
                self.assertEqual(bool(coding["drs"][r["requirement_id"]]["hypothesis_elements"]), labelled, (case, r["requirement_id"]))

    def test_dr13_comprehensibility_abstains_because_the_whole_core_is_an_assumption(self):
        coding, cfg = chk.load_coding("C"), chk.load_cfg("C")
        self.assertEqual(ladder.level("comprehensibility", chk.attrs_from_coding(coding, cfg, "DR13", "comprehensibility", {}, "C")),
                         (None, "absence_not_documented"))
        txt = next(r for r in jl(live(PKT, "C"))["inputs"]["approved_requirements"] if r["requirement_id"] == "DR13")["requirement_text"]
        self.assertGreaterEqual(txt.count("暫定設計假設"), 2)

    def test_legacy_rated_cells_where_the_ladder_requires_abstention_are_found(self):
        rows = chk.cell_table(jl(live(SRC, "C")), "C")
        self.assertEqual({(r["dr"], r["dim"]) for r in rows if r["status"] == "rated_must_abstain"}, {("DR13", "M")})
        rows = chk.cell_table(jl(live(SRC, "D")), "D")
        self.assertEqual({(r["dr"], r["dim"]) for r in rows if r["status"] == "rated_must_abstain"}, {("DR04", "C"), ("DR04", "M")})

    def test_mandatory_abstention_set_for_case_c(self):
        rows = chk.cell_table(jl(live(SRC, "C")), "C")
        required = {(r["dr"], r["dim"]) for r in rows if r["status"] == "abstain_required"}
        me_blocked = {(d, "Me") for d in ("DR01", "DR02", "DR03", "DR04", "DR05", "DR06", "DR07", "DR10", "DR12", "DR13")}
        self.assertEqual(required, me_blocked | {("DR05", "C"), ("DR05", "M"), ("DR11", "M"), ("DR13", "C")})


class TestDR09(unittest.TestCase):
    rec = jl(os.path.join(PKG, "adjudications", "C_DR09_meaningfulness.json"))

    def test_record_is_unresolved_and_the_default_is_not_a_ruling(self):
        r = self.rec
        self.assertEqual((r["status"], r["decision"], r["decided_by"], r["resolved_link"]), ("unresolved", None, None, None))
        self.assertEqual(r["pilot_default"], "abstain")
        self.assertFalse(r["pilot_default_is_a_ruling"])
        self.assertIsNone(chk.ruling(chk.load_adjudications(), "C", "DR09"))

    def test_unresolved_record_leaves_the_cell_abstained(self):
        rows = {(r["dr"], r["dim"]): r for r in chk.cell_table(jl(live(SRC, "C")), "C")}
        self.assertEqual(rows[("DR09", "Me")]["status"], "needs_adjudication")
        self.assertEqual(rows[("DR09", "Me")]["reason"], "partial_link_needs_resolution")
        self.assertNotIn(rows[("DR09", "C")]["status"], ("needs_adjudication",))

    def test_no_cap_of_3_exists_anywhere_in_the_ladder(self):
        for a in grid("meaningfulness"):
            self.assertNotEqual(ladder.level("meaningfulness", a)[0], 3)
        self.assertEqual(ladder.level("meaningfulness", {"tier": "S", "link": "P", "verified": True, "open_dep": False, "adjudicated": True})[0], None)
        p12 = next(r for r in P["rules"] if r["id"] == "P-12")
        self.assertIn("no cap", p12["text"])
        self.assertEqual(ladder.TIER_CAP, {"S": 6, "L": 4, "C": 4})  # evidence-tier caps only (P-14); none for a partial link

    def test_options_are_evidence_based_and_carry_no_level(self):
        opts = self.rec["options"]
        self.assertGreaterEqual(len(opts), 5)
        cfg = chk.load_cfg("C")
        allowed = set(cfg["drs"]["DR09"]["evidence_ids"]) | set(cfg["drs"]["DR09"]["allowed_goal_evidence"])
        for o in opts:
            self.assertFalse({"level", "rating", "score"} & set(o), o["id"])
            self.assertTrue(set(o["evidence_ids"]) <= allowed, o["id"])
            self.assertTrue(o["requires"])
        self.assertEqual([o["id"] for o in opts], [f"OPT-{i}" for i in range(6)])

    def test_facts_match_the_packet(self):
        pkt = jl(live(PKT, "C"))["inputs"]
        f = self.rec["facts"]
        ev = {e["evidence_id"]: e for e in pkt["evidence"]}
        for eid, quote in f["quotes"].items():
            self.assertIn(quote, ev[eid]["text"], eid)
        reqs = {r["requirement_id"]: r for r in pkt["approved_requirements"]}
        rel = lambda dr, ur: next(x["strength"] for x in reqs[dr]["relations"] if x["need_id"] == ur)
        s = f["approved_relation_strengths"]
        self.assertEqual((rel("DR09", "UR07"), rel("DR09", "UR08"), rel("DR08", "UR07"), rel("DR08", "UR08")), (s["DR09xUR07"], s["DR09xUR08"], s["DR08xUR07"], s["DR08xUR08"]))
        needs = {n["need_id"]: n for n in pkt["linked_needs"]}
        for ur, text in f["linked_needs"].items():
            self.assertEqual(needs[ur]["text"], text)
        self.assertEqual(reqs["DR09"]["evidence_ids"].__len__(), 3)
        self.assertEqual(sorted(reqs["DR09"]["evidence_ids"]), sorted(f["own_evidence"]))
        for h in f["dr_hypothesis_labelled"]:
            self.assertIn(h, reqs["DR09"]["requirement_text"])
        cfg = chk.load_cfg("C")
        self.assertEqual({e for e in f["own_evidence"] if cfg["evidence"][e]["class"] == "goal_value"}, set(f["goal_value_evidence"]))
        self.assertEqual(cfg["evidence"]["E11"]["class"], "emotion")

    def test_a_researcher_ruling_resolves_without_a_default_level(self):
        coding, cfg = chk.load_coding("C"), chk.load_cfg("C")
        for link, verified, open_dep, expect in (("E", True, False, 4), ("R", True, True, 5), ("R", True, False, 6)):
            rec = {"record_id": "ADJ-C-DR09-Me", "case": "C", "dr": "DR09", "dim": "meaningfulness", "status": "ruled",
                   "decision": "rate", "decided_by": "researcher", "resolved_link": link}
            adjs = {("C", "DR09", "Me"): rec}
            c2 = copy.deepcopy(coding)
            c2["drs"]["DR09"]["Me"].update({"verified": verified, "open_dep": open_dep})
            attrs = chk.attrs_from_coding(c2, cfg, "DR09", "meaningfulness", adjs, "C")
            self.assertEqual(ladder.level("meaningfulness", attrs)[0], expect, (link, verified, open_dep))
        rec["decision"], rec["resolved_link"] = "abstain", None
        attrs = chk.attrs_from_coding(coding, cfg, "DR09", "meaningfulness", {("C", "DR09", "Me"): rec}, "C")
        self.assertIsNone(ladder.level("meaningfulness", attrs)[0])

    def test_only_a_ruled_record_by_the_researcher_has_effect(self):
        base = {"record_id": "X", "case": "C", "dr": "DR09", "dim": "meaningfulness", "decision": "rate", "resolved_link": "E"}
        for status, by in (("unresolved", "researcher"), ("ruled", None), ("ruled", "claude"), ("ruled", "pilot")):
            adjs = {("C", "DR09", "Me"): dict(base, status=status, decided_by=by)}
            self.assertIsNone(chk.ruling(adjs, "C", "DR09"), (status, by))
        self.assertIsNotNone(chk.ruling({("C", "DR09", "Me"): dict(base, status="ruled", decided_by="researcher")}, "C", "DR09"))

    def test_rated_tag_for_dr09_is_rejected_without_a_ruling_and_with_a_partial_link(self):
        c_abst, m_abst = "[SOC-C abstain reason=other]", "[SOC-M abstain reason=other]"
        for link in ("P", "E"):
            tag = "[SOC-Me basis=U ev=E10 tier=S link=%s verified=1 open=1 adj=ADJ-C-DR09-Me]" % link
            f = chk.check_output(tagged_output("C", "DR09", [c_abst, m_abst, tag], [None, None, 4]), "C", chk.load_adjudications())
            self.assertIn("R-ME-RES", {x["rule"] for x in f if x["level"] == "fail"}, link)
        rec = {"record_id": "ADJ-C-DR09-Me", "case": "C", "dr": "DR09", "dim": "meaningfulness", "status": "ruled",
               "decision": "rate", "decided_by": "researcher", "resolved_link": "E"}
        tag = "[SOC-Me basis=U ev=E10 tier=S link=E verified=1 open=1 adj=ADJ-C-DR09-Me]"
        f = chk.check_output(tagged_output("C", "DR09", [c_abst, m_abst, tag], [None, None, 4]), "C", {("C", "DR09", "Me"): rec})
        self.assertFalse([x for x in f if x["level"] == "fail" and x["dim"] == "meaningfulness"], f)
        tag_r = tag.replace("link=E", "link=R")
        f = chk.check_output(tagged_output("C", "DR09", [c_abst, m_abst, tag_r], [None, None, 5]), "C", {("C", "DR09", "Me"): rec})
        self.assertIn("R-ME-RES", {x["rule"] for x in f if x["level"] == "fail"})

    def test_the_legacy_pilot_record_is_unchanged_and_superseded(self):
        h = jl(os.path.join(PILOT, "soc_proto_v0.1", "MANIFEST.json"))["files"]
        self.assertEqual(hashlib.sha256(rb(os.path.join(PILOT, "soc_proto_v0.1", "adjudications", "C_DR09_meaningfulness.md"))).hexdigest(),
                         h["adjudications\\C_DR09_meaningfulness.md"])
        self.assertIn("Supersedes", self.rec["recorded"])


class TestCrossCaseConsistency(unittest.TestCase):
    def runs(self):
        return [(c, jl(live(SRC, c))) for c in "CD"]

    def test_equal_characteristics_give_equal_levels_in_both_cases(self):
        for dim in DIMS:
            by_sig = {}
            for case in "CD":
                coding, cfg = chk.load_coding(case), chk.load_cfg(case)
                for rid in coding["drs"]:
                    a = chk.attrs_from_coding(coding, cfg, rid, dim, {}, case)
                    if dim == "meaningfulness" and a["link"] is None:
                        continue
                    by_sig.setdefault(chk.signature(dim, a), set()).add(ladder.level(dim, a)[0])
            for sig, levels in by_sig.items():
                self.assertEqual(len(levels), 1, (dim, sig, levels))

    def test_no_rating_is_copied_between_cases(self):
        c_out, d_out = jl(live(SRC, "C")), jl(live(SRC, "D"))
        before = chk.cell_table(c_out, "C")
        d2 = copy.deepcopy(d_out)
        for a in d2["assessments"]:
            for dim in DIMS:
                a["ratings"][dim] = 4
        self.assertEqual(chk.cell_table(c_out, "C"), before)
        coding = chk.load_coding("C")
        self.assertNotIn("D", json.dumps(coding["case"]))

    def test_expected_nonconformities_of_the_existing_candidates(self):
        expect = {
            "C": {("DR01", "M", 1), ("DR03", "M", 2), ("DR04", "M", 1), ("DR06", "C", 1), ("DR08", "Me", -1), ("DR09", "M", 1), ("DR11", "Me", 1), ("DR12", "C", 1)},
            "D": {("DR01", "M", 1), ("DR02", "C", 2), ("DR03", "M", 1), ("DR05", "C", 1), ("DR08", "C", 1), ("DR09", "Me", 1), ("DR11", "C", -1), ("DR11", "Me", 1)},
        }
        for case in "CD":
            rows = chk.cell_table(jl(live(SRC, case)), case)
            self.assertEqual({(r["dr"], r["dim"], r["delta"]) for r in rows if r["status"] in ("calibrate", "off")}, expect[case], case)

    def test_status_counts(self):
        from collections import Counter
        c = Counter(r["status"] for r in chk.cell_table(jl(live(SRC, "C")), "C"))
        self.assertEqual(dict(c), {"eligible": 12, "abstain_required": 14, "needs_adjudication": 1, "rated_must_abstain": 1, "conforms": 3, "calibrate": 7, "off": 1})
        d = Counter(r["status"] for r in chk.cell_table(jl(live(SRC, "D")), "D"))
        self.assertEqual(dict(d), {"conforms": 20, "calibrate": 7, "off": 1, "rated_must_abstain": 2, "abstain_required": 6})

    def test_eligible_basis_split_for_case_c(self):
        coding, cfg = chk.load_coding("C"), chk.load_cfg("C")
        n = t = 0
        for r in chk.cell_table(jl(live(SRC, "C")), "C"):
            if r["status"] == "eligible":
                dim = {"C": "comprehensibility", "M": "manageability"}[r["dim"]]
                why = ladder.level(dim, chk.attrs_from_coding(coding, cfg, r["dr"], dim, {}, "C"))[1]
                n, t = n + (why == "none"), t + (why != "none")
        self.assertEqual((n, t), (7, 5))

    def test_g3_assessability_by_design_requirement(self):
        def split(case):
            rows = chk.cell_table(jl(live(SRC, case)), case)
            by = {}
            for r in rows:
                by.setdefault(r["dr"], []).append(r["status"])
            ok = ("conforms", "calibrate", "off", "eligible")
            full = sorted(d for d, v in by.items() if all(s in ok for s in v))
            cond = sorted(d for d, v in by.items() if any(s == "needs_adjudication" for s in v) and not any(s in ("abstain_required", "rated_must_abstain") for s in v))
            return full, cond
        self.assertEqual(split("C"), (["DR08"], ["DR09"]))
        self.assertEqual(split("D")[0], ["DR01", "DR02", "DR03", "DR09", "DR10", "DR11"])

    def test_documented_cross_case_treatment_differences(self):
        g = chk.equivalence_groups(self.runs(), {})
        def cells(dim, pred):
            return [c for (d, sig), c in g.items() if d == dim and pred(sig)]
        # documented absence of manageability items: Case C abstains on all of them, Case D rates them
        absence = cells("manageability", lambda s: s[0] == 0 and not s[1] and not s[2] and not s[6] and s[8])[0]
        flat = {(c, r): v for c, r, v in absence}
        self.assertTrue(all(flat[("C", r)] is None for r in ("DR06", "DR07", "DR08", "DR10", "DR12")))
        self.assertTrue(all(flat[("D", r)] is not None for r in ("DR01", "DR05", "DR06", "DR07", "DR09")))
        # bound-only comprehensibility
        bound = {(c, r): v for cs in cells("comprehensibility", lambda s: s[0] == 0 and s[1] and not s[5]) for c, r, v in cs}
        self.assertTrue(all(bound[("C", r)] is None for r in ("DR01", "DR02", "DR03", "DR04")))
        self.assertEqual((bound[("D", "DR02")], bound[("D", "DR08")]), (5, 4))
        # narrow single toggle: the largest spread of rated cells
        toggle = next(c for c in cells("manageability", lambda s: s[0] == 1 and s[3] and not s[1]))
        self.assertEqual({(c, r): v for c, r, v in toggle}, {("C", "DR03"): 6, ("C", "DR09"): 5, ("D", "DR12"): 4})
        self.assertEqual(chk.spread(toggle), 2)
        # hypothesis-only handled inconsistently
        hyp = {(c, r): v for cs in cells("manageability", lambda s: s[6]) for c, r, v in cs}
        self.assertEqual((hyp[("C", "DR05")], hyp[("C", "DR11")], hyp[("C", "DR13")], hyp[("D", "DR04")]), (None, None, 5, 6))

    def test_hypothesis_labelling_differs_between_the_cases(self):
        counts = {}
        for case in "CD":
            reqs = jl(live(PKT, case))["inputs"]["approved_requirements"]
            counts[case] = (sum(1 for r in reqs if "設計假設" in r["requirement_text"]), len(reqs))
        self.assertEqual(counts, {"C": (12, 13), "D": (1, 12)})

    def test_comparison_file_matches_a_fresh_computation(self):
        import compare_v03
        stored = jl(os.path.join(PKG, "comparison_v03.json"))
        outs = {c: jl(live(SRC, c)) for c in "CD"}
        adjs = chk.load_adjudications()
        for case in "CD":
            self.assertEqual(stored["cases"][case]["cell_status"], {k: v for k, v in __import__("collections").Counter(r["status"] for r in chk.cell_table(outs[case], case, adjs)).items()})
        self.assertEqual(stored["status"].split(";")[0], "CANDIDATE")
        self.assertTrue(hasattr(compare_v03, "main"))


class TestRefinementEffects(unittest.TestCase):
    """R1 to R3 change exactly the cells they claim to change (v0.2 ladder and coding are loaded from the untouched v0.2 files)."""

    @classmethod
    def setUpClass(cls):
        v02 = os.path.join(PILOT, "soc_proto_v0.2_proposal")
        cls.l2 = load_module("ladder_v02", os.path.join(v02, "ladder.py"))
        cls.c2 = {c: jl(os.path.join(v02, f"coding_v02_{c}.json")) for c in "CD"}

    def test_r1_changes_only_partial_and_conflict_links(self):
        diff = set()
        for a in grid("meaningfulness"):
            old = self.l2.level("meaningfulness", dict(a))[0]
            new = ladder.level("meaningfulness", a)[0]
            if old != new:
                diff.add((a["link"], old, new))
        self.assertTrue(all(link in ("P", "X") for link, _, _ in diff), diff)
        self.assertEqual({(l, o) for l, o, n in diff}, {("P", 3), ("X", 2)})
        self.assertTrue(all(n is None for _, _, n in diff))

    def test_changes_from_v02_in_the_coding_are_exactly_the_documented_cells(self):
        changed = set()
        for case in "CD":
            cfg = chk.load_cfg(case)
            c3 = chk.load_coding(case)
            for rid in c3["drs"]:
                for dim in DIMS:
                    old = self.l2.level(dim, self._v02_attrs(case, cfg, rid, dim))[0]
                    new = ladder.level(dim, chk.attrs_from_coding(c3, cfg, rid, dim, {}, case))[0]
                    if old != new:
                        changed.add((case, rid, SHORT[dim], old, new))
        self.assertEqual(changed, {("C", "DR06", "M", 3, 2), ("C", "DR07", "M", 3, 2), ("C", "DR08", "M", 3, 2), ("C", "DR12", "M", 3, 2),
                                   ("D", "DR01", "M", 3, 2), ("D", "DR05", "M", 3, 2), ("D", "DR06", "M", 3, 2), ("D", "DR07", "M", 3, 2),
                                   ("D", "DR09", "M", 3, 2), ("C", "DR13", "C", 2, None)})
        # C DR09 meaningfulness: v0.2 also gave no level unless a ruling existed; R1 only removes the level it would have given after one
        old_dr09 = self.l2.level("meaningfulness", {"tier": "S", "link": "P", "verified": True, "open_dep": False, "adjudicated": True})[0]
        self.assertEqual(old_dr09, 3)

    def _v02_attrs(self, case, cfg, rid, dim):
        c = self.c2[case]["drs"][rid]
        if dim == "meaningfulness":
            m = c["Me"]
            return {"tier": chk.tier_for(cfg, rid), "link": m["link"], "verified": m["verified"], "open_dep": m["open_dep"], "adjudicated": False}
        return dict(c[SHORT[dim]])

    def test_every_change_is_listed_in_the_coding_file_with_a_reference(self):
        for case in "CD":
            for ch in chk.load_coding(case)["changes_from_v02"]:
                self.assertIn(ch["ref"], ("R1", "R2", "R3"))
                self.assertTrue(ch["why"])

    def test_cells_that_depend_on_pending_refinements_are_listed(self):
        dep = {}
        for case in "CD":
            for rid, d in chk.load_coding(case)["drs"].items():
                for key in ("C", "M", "Me"):
                    if d[key]["depends_on"]:
                        dep[(case, rid, key)] = tuple(d[key]["depends_on"])
        self.assertEqual({k for k, v in dep.items() if v == ("R2",)},
                         {("C", "DR06", "M"), ("C", "DR07", "M"), ("C", "DR08", "M"), ("C", "DR12", "M"), ("D", "DR01", "M"), ("D", "DR05", "M"),
                          ("D", "DR06", "M"), ("D", "DR07", "M"), ("D", "DR08", "M"), ("D", "DR09", "M")})
        self.assertEqual({k for k, v in dep.items() if v == ("R1",)}, {("C", "DR09", "Me")})

    def test_unchanged_v02_files_stay_unchanged(self):
        for mf, base in (("MANIFEST.json", "soc_proto_v0.1"), ("MANIFEST_v02.json", "soc_proto_v0.2_proposal")):
            m = jl(os.path.join(PILOT, base, mf))
            for rel, h in m["files"].items():
                self.assertEqual(hashlib.sha256(rb(os.path.join(PILOT, base, rel))).hexdigest(), h, (base, rel))


class TestDefinitionConformance(unittest.TestCase):
    """The items measure what the SOP definitions name, and each function is credited once."""

    sop = rt(os.path.join(ROOT, P["sop_file"])).splitlines()

    def test_each_item_maps_to_words_in_its_sop_definition_line(self):
        for dim, items in P["definition_map"].items():
            line = self.sop[P["sop_lines"][dim] - 1]
            for item, words in items.items():
                for w in words:
                    self.assertIn(w, line, (dim, item, w))

    def test_every_protocol_item_has_a_definition_mapping(self):
        self.assertEqual(set(P["definition_map"]["comprehensibility"]), set(ladder.C_ITEMS))
        self.assertEqual(set(P["definition_map"]["manageability"]), set(ladder.M_ITEMS))

    def test_no_sop_word_is_credited_to_both_comprehensibility_and_manageability(self):
        c = {w for ws in P["definition_map"]["comprehensibility"].values() for w in ws}
        m = {w for ws in P["definition_map"]["manageability"].values() for w in ws}
        self.assertFalse(c & m)

    def test_r2_rests_on_the_sop_examples_and_the_affected_cells_carry_no_access_item(self):
        q = P["r2_basis_quote"]
        self.assertIn(q["quote"], self.sop[q["line"] - 1])
        for case, rids in (("C", ("DR06", "DR07", "DR08", "DR12")), ("D", ("DR01", "DR05", "DR06", "DR07", "DR09"))):
            coding = chk.load_coding(case)
            for rid in rids:
                m = coding["drs"][rid]["M"]
                self.assertFalse(m["e"] or m["types"] or m["auto_d"], (case, rid))
                self.assertEqual(m["depends_on"], ["R2"])
        self.assertTrue(chk.load_coding("D")["drs"]["DR08"]["M"]["e"])

    def test_levels_use_the_sop_strength_words(self):
        for lvl, word in P["sop_strength_words"].items():
            self.assertTrue(any(re.match(r"^\|%s\|%s\|" % (lvl, word), line) for line in self.sop), (lvl, word))

    def test_non_definition_elements_are_declared_pilot_rules(self):
        ids = {r["id"]: r for r in P["rules"]}
        for x in P["non_definition_elements"]:
            self.assertEqual(ids[x["rule"]]["layer"], "PILOT_CANDIDATE", x)
            self.assertIn(x["rule"], bmd.ZH_NONDEF)

    def test_meaningfulness_evidence_is_goal_value_only_never_emotion(self):
        for case in "CD":
            cfg = chk.load_cfg(case)
            for rid, d in cfg["drs"].items():
                for e in d["own_goal_evidence"] + d["goal_evidence_own_or_linked"] + d["goal_evidence_context_only"] + d["allowed_goal_evidence"]:
                    self.assertEqual(cfg["evidence"][e]["class"], "goal_value", (case, rid, e))
        self.assertEqual(chk.load_cfg("C")["evidence"]["E11"]["class"], "emotion")
        self.assertEqual(chk.load_cfg("D")["evidence"]["E14"]["class"], "goal_value")
        self.assertIn("prompted_construct", chk.load_coding("D")["evidence_notes"]["E14"])


class TestLowLevelDefensibility(unittest.TestCase):
    """Every level at or below 4 rests on a stated design characteristic or a documented absence, never on missing evidence."""

    def test_every_low_level_in_the_coding_has_a_stated_reason(self):
        allowed = {"none", "bound_only", "access_resource_only", "system_automatic_recovery_only", "narrow_or_unverified",
                   "explicit_not_central_or_unverified", "linked_goal_evidence", "own_goal_evidence"}
        seen = set()
        for case in "CD":
            coding, cfg = chk.load_coding(case), chk.load_cfg(case)
            for rid in coding["drs"]:
                for dim in DIMS:
                    a = chk.attrs_from_coding(coding, cfg, rid, dim, {}, case)
                    lv, why = ladder.level(dim, a)
                    if lv is not None and lv <= 4:
                        self.assertIn(why, allowed, (case, rid, dim))
                        seen.add(why)
                    if lv == 2:
                        self.assertTrue(a["core_specific"] and a["checked_all"] and not a["hyp_only"], (case, rid, dim))
                        self.assertFalse(a.get("main") or a.get("types") or a.get("e") or a.get("auto_d"), (case, rid, dim))
        self.assertTrue({"none", "bound_only", "access_resource_only", "system_automatic_recovery_only", "narrow_or_unverified"} <= seen)

    def test_a_cell_with_no_documented_text_is_never_a_low_level(self):
        for dim, mk in (("comprehensibility", c_attrs), ("manageability", m_attrs)):
            for cs, ca in ((False, True), (True, False), (False, False)):
                lv, why = ladder.level(dim, mk(core_specific=cs, checked_all=ca))
                self.assertIsNone(lv)
                self.assertEqual(why, "absence_not_documented")

    def test_low_levels_need_no_user_evidence_and_high_levels_need_it(self):
        for dim, mk, hi in (("comprehensibility", c_attrs, c_attrs(main=["a", "b"], central=True, verified=True)),
                            ("manageability", m_attrs, m_attrs(types=["a", "b"], verified=True))):
            self.assertEqual(ladder.level(dim, mk())[0], 2)
            self.assertEqual(ladder.level(dim, hi)[0], 5)
            self.assertEqual(ladder.level(dim, dict(hi, u_ids=["E01"]))[0], 6)


class TestNoUnintendedChange(unittest.TestCase):
    def test_package_modules_are_local_pure_code(self):
        banned = {"anthropic", "openai", "requests", "urllib", "http", "socket", "subprocess", "smpf_mas", "sqlite3"}
        for name in ("ladder.py", "check_v03.py", "spec_eval.py"):
            tree = ast.parse(rt(os.path.join(PKG, name)))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    self.assertFalse({a.name.split(".")[0] for a in node.names} & banned, name)
                if isinstance(node, ast.ImportFrom):
                    self.assertNotIn((node.module or "").split(".")[0], banned, name)
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "open":
                    mode = node.args[1].value if len(node.args) > 1 and isinstance(node.args[1], ast.Constant) else "r"
                    self.assertNotIn("w", str(mode), (name, "writes a file"))

    def test_ladder_has_no_importance_qfd_relation_or_weight_input(self):
        tree = ast.parse(rt(os.path.join(PKG, "ladder.py")))
        used = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "get" and node.args and isinstance(node.args[0], ast.Constant):
                used.add(node.args[0].value)
        self.assertFalse({k for k in used if re.search(r"importance|qfd|weight|relation|strength|k_i|h_j", str(k), re.I)})

    def test_runs_engine_sop_and_scoring_are_untouched(self):
        files = glob.glob(LIVE + "SYN_C_SLEEP_COMPLETE_V2/B1/*/memory.sqlite") + glob.glob(LIVE + "SYN_D_ACTIVITY_COMPLETE_V2/B1/*/memory.sqlite")
        if not files:
            self.skipTest("live runs absent")
        before = [hashlib.sha256(rb(f)).hexdigest() for f in files]
        for case in "CD":
            chk.check_output(jl(live(SRC, case)), case)
            chk.cell_table(jl(live(SRC, case)), case)
        self.assertEqual([hashlib.sha256(rb(f)).hexdigest() for f in files], before)
        r = subprocess.run(["git", "diff", "--quiet", "HEAD", "--", "smpf_mas/agents", "smpf_mas/workflow.py", "smpf_mas/scoring.py", "smpf_mas/prompts",
                            "smpf_mas/soc_review.py", "03_QFD_SOC_Scoring", "02_SMPF_Method_Rules", "05_Workflow_and_Stage_Gates",
                            "06_Data_Schemas_and_Evidence", "CLAUDE.md"], cwd=ROOT)
        self.assertEqual(r.returncode, 0)

    def test_scoring_hash_is_pinned(self):
        self.assertEqual(hashlib.sha256(rb(os.path.join(ROOT, "03_QFD_SOC_Scoring", "smpf_scoring.py"))).hexdigest(),
                         "c2edfc6af90820133439669d6fd1cb08bdf124470cf919a78a4a74911a180212")

    def test_preregistered_coding_hashes_match_the_manifest(self):
        path = os.path.join(PKG, "MANIFEST_v03.json")
        if not os.path.exists(path):
            self.skipTest("manifest not written yet")
        m = jl(path)
        for rel, h in m["files"].items():
            self.assertEqual(hashlib.sha256(rb(os.path.join(PKG, rel))).hexdigest(), h, rel)
        for case in "CD":
            c = chk.load_coding(case)
            self.assertEqual(c["v0.2_coding_sha256"], hashlib.sha256(rb(os.path.join(PILOT, "soc_proto_v0.2_proposal", f"coding_v02_{case}.json"))).hexdigest())
            self.assertEqual(c["v0.1_config_sha256"], hashlib.sha256(rb(os.path.join(PILOT, "soc_proto_v0.1", f"case_config_{case}.json"))).hexdigest())
            self.assertIn("not independent", c["coding_note"])

    def test_d3_draft_is_unsent_and_states_the_status(self):
        path = os.path.join(PKG, "D3_revision_notes_v0.3_DRAFT.txt")
        if not os.path.exists(path):
            self.skipTest("draft not written yet")
        first = rt(path).splitlines()[0]
        self.assertTrue(first.startswith("NOT SUBMITTED. DRAFT ONLY."))
        self.assertIn("D3 is not authorized", first)


if __name__ == "__main__":
    unittest.main()
