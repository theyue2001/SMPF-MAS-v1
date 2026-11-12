"""Targeted isolated tests for the SOC-PROTO v0.2 PROPOSAL (U1 to U10 and cross-case consistency).

No LLM, no engine write, no run write. Live runs are only read and every such test skips when the run
is absent. Run:  python -B -m unittest discover -s pilot/soc_proto_v0.2_proposal/tests -t pilot/soc_proto_v0.2_proposal
"""
import glob
import hashlib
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
import check_v02 as chk  # noqa: E402
import ladder  # noqa: E402

LIVE = "C:/Users/YueLiao/AppData/Local/Temp/claude/9905ed52388a956f/1fa9be18-0037-4626-89cb-ee67cea3b9e4/scratchpad/live/"
SRC = {"C": "SYN_C_SLEEP_COMPLETE_V2/B1/*/agent_tasks/soc_evaluator__evaluate_soc__a1__*/output.json",
       "D": "SYN_D_ACTIVITY_COMPLETE_V2/B1/*/agent_tasks/soc_evaluator__evaluate_soc__a2__*/output.json"}
PKT = {"C": "SYN_C_SLEEP_COMPLETE_V2/B1/*/agent_tasks/soc_evaluator__evaluate_soc__a1__*/task.json",
       "D": "SYN_D_ACTIVITY_COMPLETE_V2/B1/*/agent_tasks/soc_evaluator__evaluate_soc__a2__*/task.json"}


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


def C_(**k):
    base = {"main": [], "e": False, "central": False, "verified": False, "open_dep": False, "hyp_only": False, "u_ids": []}
    base.update(k)
    return base


def M_(**k):
    base = {"types": [], "auto_d": False, "e": False, "narrow": False, "verified": False, "open_dep": False, "hyp_only": False, "u_ids": []}
    base.update(k)
    return base


def lv(dim, attrs):
    return ladder.level(dim, attrs)[0]


class TestU1BoundVersusControl(unittest.TestCase):
    """U1: predictability by a standing bound versus control, in comprehensibility and manageability."""

    def test_bound_only_is_weak_predictability_level_3(self):
        self.assertEqual(lv("comprehensibility", C_(e=True, verified=True)), 3)

    def test_bound_cannot_lift_comprehensibility_above_3_even_with_user_evidence(self):
        self.assertEqual(lv("comprehensibility", C_(e=True, verified=True, u_ids=["E1", "E2"], central=True)), 3)

    def test_none_is_2_and_below_bound(self):
        self.assertEqual(lv("comprehensibility", C_()), 2)
        self.assertLess(lv("comprehensibility", C_()), lv("comprehensibility", C_(e=True)))

    def test_comprehensibility_function_never_sees_manageability_attributes(self):
        a = C_(e=False)
        a.update({"types": ["a", "b"], "verified": True})  # control attributes must not leak into C
        self.assertEqual(lv("comprehensibility", a), 2)

    def test_control_dr_gets_bound_credit_but_no_more(self):
        c = chk.load_coding("C")
        for rid in ("DR01", "DR02"):
            self.assertTrue(c["drs"][rid]["C"]["e"])
            self.assertEqual(c["drs"][rid]["C"]["main"], [])

    def test_bound_cells_with_hypothesis_dependent_determinacy_are_boundary(self):
        c = chk.load_coding("C")
        for rid in ("DR03", "DR04", "DR09"):
            self.assertTrue(c["drs"][rid]["C"]["boundary"], rid)

    def test_user_own_reason_is_not_the_systems_reason(self):
        c = chk.load_coding("C")
        self.assertEqual(c["drs"]["DR11"]["C"]["main"], [])  # strict C-b
        self.assertTrue(c["drs"]["DR11"]["C"]["boundary"])


class TestU2LevelsTwoThreeFour(unittest.TestCase):
    """U2: the distinction between ratings 2, 3 and 4."""

    def test_comprehensibility_2_3_4(self):
        self.assertEqual(lv("comprehensibility", C_()), 2)
        self.assertEqual(lv("comprehensibility", C_(e=True)), 3)
        self.assertEqual(lv("comprehensibility", C_(main=["b"], central=False, verified=True)), 4)
        self.assertEqual(lv("comprehensibility", C_(main=["b"], central=True, verified=False)), 4)

    def test_manageability_2_3_4(self):
        self.assertEqual(lv("manageability", M_()), 2)
        self.assertEqual(lv("manageability", M_(e=True)), 3)
        self.assertEqual(lv("manageability", M_(auto_d=True)), 4)
        self.assertEqual(lv("manageability", M_(types=["c"], narrow=True, verified=True)), 4)
        self.assertEqual(lv("manageability", M_(types=["a"], verified=False)), 4)

    def test_resource_only_is_above_none(self):
        self.assertGreater(lv("manageability", M_(e=True)), lv("manageability", M_()))

    def test_levels_stay_inside_2_to_6_for_every_attribute_combination(self):
        seen = set()
        for m, e, ce, ve, op, u in itertools.product([[], ["a"], ["a", "b"]], (False, True), (False, True), (False, True), (False, True), ([], ["E1"])):
            seen.add(lv("comprehensibility", C_(main=m, e=e, central=ce, verified=ve, open_dep=op, u_ids=u)))
        for t, au, e, na, ve, op, u in itertools.product([[], ["a"], ["a", "c"]], (False, True), (False, True), (False, True), (False, True), (False, True), ([], ["E1"])):
            seen.add(lv("manageability", M_(types=t, auto_d=au, e=e, narrow=na, verified=ve, open_dep=op, u_ids=u)))
        self.assertTrue(seen <= {2, 3, 4, 5, 6}, seen)
        self.assertTrue(1 not in seen and 7 not in seen)

    def test_monotonicity_more_characteristics_never_lower_the_level(self):
        grid = list(itertools.product([[], ["a"], ["a", "b"]], (False, True), (False, True), (False, True), ([], ["E1"])))
        for m, e, ce, ve, u in grid:
            base = lv("comprehensibility", C_(main=m, e=e, central=ce, verified=ve, u_ids=u))
            for k, v in (("e", True), ("central", True), ("verified", True), ("u_ids", ["E1"])):
                a = C_(main=m, e=e, central=ce, verified=ve, u_ids=u)
                a[k] = v
                self.assertGreaterEqual(lv("comprehensibility", a), base, (m, e, ce, ve, u, k))
            a = C_(main=m + ["c"] if "c" not in m else m, e=e, central=ce, verified=ve, u_ids=u)
            self.assertGreaterEqual(lv("comprehensibility", a), base)
            a = C_(main=m, e=e, central=ce, verified=ve, u_ids=u, open_dep=True)
            self.assertLessEqual(lv("comprehensibility", a), max(base, 5))
        gridm = list(itertools.product([[], ["a"], ["a", "c"]], (False, True), (False, True), (False, True), ([], ["E1"])))
        for t, au, e, ve, u in gridm:
            base = lv("manageability", M_(types=t, auto_d=au, e=e, verified=ve, u_ids=u))
            a = M_(types=t, auto_d=au, e=e, verified=ve, u_ids=u)
            a["e"] = True
            self.assertGreaterEqual(lv("manageability", a), base)
            a = M_(types=t + ["b"] if "b" not in t else t, auto_d=au, e=e, verified=ve, u_ids=u)
            self.assertGreaterEqual(lv("manageability", a), base)

    def test_six_needs_two_requirements_user_evidence_and_no_open_dependency(self):
        good = C_(main=["a", "b"], central=True, verified=True, u_ids=["E1"])
        self.assertEqual(lv("comprehensibility", good), 6)
        for k, v in (("u_ids", []), ("open_dep", True), ("main", ["a"]), ("verified", False), ("central", False)):
            bad = dict(good)
            bad[k] = v
            self.assertLess(lv("comprehensibility", bad), 6, k)
        goodm = M_(types=["a", "c"], verified=True, u_ids=["E1"])
        self.assertEqual(lv("manageability", goodm), 6)
        for k, v in (("u_ids", []), ("open_dep", True), ("types", ["a"]), ("verified", False)):
            bad = dict(goodm)
            bad[k] = v
            self.assertLess(lv("manageability", bad), 6, k)

    def test_pure_and_deterministic(self):
        a = C_(main=["a"], central=True, verified=True)
        self.assertEqual([lv("comprehensibility", a) for _ in range(5)], [5] * 5)
        self.assertEqual(a, C_(main=["a"], central=True, verified=True))  # input not mutated


class TestU3ProvisionalAssumptions(unittest.TestCase):
    """U3: characteristics supported only by provisional design assumptions."""

    def test_hypothesis_only_cells_are_abstained(self):
        self.assertIsNone(lv("comprehensibility", C_(hyp_only=True, main=["a"], central=True, verified=True)))
        self.assertIsNone(lv("manageability", M_(hyp_only=True, types=["a"], verified=True)))

    def test_expected_hypothesis_only_cells(self):
        got = {}
        for case in "CD":
            c = chk.load_coding(case)
            got[case] = sorted((rid, k) for rid, d in c["drs"].items() for k in ("C", "M") if d[k]["hyp_only"])
        self.assertEqual(got["C"], [("DR05", "C"), ("DR05", "M"), ("DR11", "M"), ("DR13", "M")])
        self.assertEqual(got["D"], [("DR04", "C"), ("DR04", "M")])

    def test_dr13_manageability_is_hypothesis_only_because_the_core_claim_is_labelled(self):
        c = chk.load_coding("C")
        self.assertTrue(c["drs"]["DR13"]["M"]["hyp_only"])
        self.assertIn("single settings page for all controls", c["drs"]["DR13"]["hypothesis_elements"])

    def test_hypothesis_elements_are_recorded_wherever_the_dr_text_labels_a_hypothesis(self):
        for case in "CD":
            pkt = jl(live(PKT, case))
            c = chk.load_coding(case)
            for r in pkt["inputs"]["approved_requirements"]:
                has_label = "設計假設" in r["requirement_text"]
                self.assertEqual(has_label, bool(c["drs"][r["requirement_id"]]["hypothesis_elements"]), (case, r["requirement_id"]))

    def test_current_ratings_that_rest_on_hypotheses_are_found(self):
        for case, expect in (("C", {("DR13", "M")}), ("D", {("DR04", "C"), ("DR04", "M")})):
            rows = chk.cell_table(jl(live(SRC, case)), case)
            got = {(r["dr"], r["dim"]) for r in rows if r["status"] == "rated_must_abstain"}
            self.assertEqual(got, expect, case)

    def test_hypothesis_content_is_never_counted_as_the_characteristic(self):
        c = chk.load_coding("C")
        # DR04 keeps only the non-hypothesis restore bound; the status display is excluded
        self.assertEqual(c["drs"]["DR04"]["C"]["main"], [])
        self.assertTrue(c["drs"]["DR04"]["C"]["e"])


class TestU4LadderIsAProposal(unittest.TestCase):
    """U4: the pilot ladder is a proposal, not validated, not approved."""

    def test_protocol_flags(self):
        p = jl(os.path.join(PKG, "protocol_v0.2_proposal.json"))
        self.assertEqual((p["status"], p["approved"], p["validated"], p["frozen"], p["applied_to_live_cases"]),
                         ("proposal", False, False, False, False))
        self.assertEqual(p["reserved_levels"], [1, 7])

    def test_every_new_rule_is_classified(self):
        p = jl(os.path.join(PKG, "protocol_v0.2_proposal.json"))
        for k, r in p["rules"].items():
            self.assertTrue(r["class"] and r["ambiguity"], k)
        self.assertEqual(sorted({u for r in p["rules"].values() for u in r["ambiguity"].replace("U", "").split(",")}, key=int),
                         ["1", "2", "3", "4", "5", "6", "7", "8", "9", "10"])

    def test_v01_pilot_files_are_untouched(self):
        m = jl(os.path.join(PILOT, "soc_proto_v0.1", "MANIFEST.json"))
        for rel, h in m["files"].items():
            self.assertEqual(hashlib.sha256(rb(os.path.join(PILOT, "soc_proto_v0.1", rel))).hexdigest(), h, rel)

    def test_ladder_has_no_importance_qfd_or_weight_input(self):
        import ast
        tree = ast.parse(rt(os.path.join(PKG, "ladder.py")))
        names = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Name):
                names.add(node.id.lower())
            elif isinstance(node, ast.Attribute):
                names.add(node.attr.lower())
            elif isinstance(node, ast.arg):
                names.add(node.arg.lower())
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "get" and node.args:
                if isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                    names.add(node.args[0].value.lower())
        self.assertFalse(names & {"importance", "k_i", "qfd", "qfd_raw", "weights", "weight", "h", "q"}, names & {"importance", "k_i", "qfd", "weights"})

    def test_resource_level_rationale_is_documented(self):
        p = jl(os.path.join(PKG, "protocol_v0.2_proposal.json"))
        self.assertIn("resource", p["ladder"]["manageability"]["3"])


class TestU5ToU7MeaningfulnessEvidence(unittest.TestCase):
    """U5 same-context rule, U6 DR09 versus E10, U7 evidence from another participant via a linked UR."""

    def test_tiers_from_config(self):
        cfgC, cfgD = chk.load_cfg("C"), chk.load_cfg("D")
        self.assertEqual([chk.tier_for(cfgC, r) for r in ("DR08", "DR09", "DR11")], ["S", "S", "S"])
        self.assertEqual([chk.tier_for(cfgC, r) for r in ("DR01", "DR05", "DR13")], [None, None, None])
        self.assertEqual([chk.tier_for(cfgD, r) for r in ("DR01", "DR03")], ["L", "L"])
        self.assertEqual([chk.tier_for(cfgD, r) for r in ("DR02", "DR09", "DR10")], ["S", "S", "S"])
        self.assertEqual([chk.tier_for(cfgD, r) for r in ("DR04", "DR05", "DR08", "DR12")], ["C", "C", "C", "C"])

    def test_context_only_evidence_is_never_enough(self):
        self.assertIsNone(lv("meaningfulness", {"tier": "C", "link": "R", "verified": True}))
        self.assertEqual(lv("meaningfulness", {"tier": "C", "link": "R", "verified": True, "adjudicated": True}), 4)

    def test_object_mismatch_abstains_even_with_linked_goal_evidence(self):
        self.assertIsNone(lv("meaningfulness", {"tier": "L", "link": "M"}))
        c = chk.load_coding("D")
        self.assertEqual(c["drs"]["DR06"]["Me"]["link"], "M")
        self.assertEqual(c["drs"]["DR07"]["Me"]["link"], "M")

    def test_no_goal_evidence_means_abstain_not_low(self):
        for case in "CD":
            cfg, coding = chk.load_cfg(case), chk.load_coding(case)
            for rid in cfg["drs"]:
                if chk.tier_for(cfg, rid) is None:
                    self.assertIsNone(lv("meaningfulness", chk.attrs_from_coding(coding, cfg, rid, "meaningfulness")), (case, rid))

    def test_link_levels(self):
        S = {"tier": "S", "verified": True, "open_dep": False}
        self.assertEqual(lv("meaningfulness", dict(S, link="R")), 6)
        self.assertEqual(lv("meaningfulness", dict(S, link="R", open_dep=True)), 5)
        self.assertEqual(lv("meaningfulness", dict(S, link="R", verified=False)), 5)
        self.assertEqual(lv("meaningfulness", dict(S, link="E")), 4)
        self.assertIsNone(lv("meaningfulness", dict(S, link="P")))
        self.assertEqual(lv("meaningfulness", dict(S, link="P", adjudicated=True)), 3)
        self.assertIsNone(lv("meaningfulness", dict(S, link="X")))
        self.assertEqual(lv("meaningfulness", dict(S, link="X", adjudicated=True)), 2)

    def test_dr09_partial_link_needs_an_adjudication_and_changes_nothing_else(self):
        out = jl(live(SRC, "C"))
        base = {(r["dr"], r["dim"]): r["status"] for r in chk.cell_table(out, "C")}
        self.assertEqual(base[("DR09", "Me")], "needs_adjudication")
        adj = {("DR09", "meaningfulness")}
        with_adj = {(r["dr"], r["dim"]): r["status"] for r in chk.cell_table(out, "C", adj)}
        self.assertEqual(with_adj[("DR09", "Me")], "eligible")
        self.assertEqual({k: v for k, v in base.items() if k != ("DR09", "Me")}, {k: v for k, v in with_adj.items() if k != ("DR09", "Me")})

    def test_dr09_adjudication_record_retains_abstention(self):
        t = rt(os.path.join(PILOT, "soc_proto_v0.1", "adjudications", "C_DR09_meaningfulness.md"))
        self.assertIn("維持棄權", t)

    def test_linked_ur_evidence_is_capped_at_4_and_matches_the_current_d_candidates(self):
        self.assertEqual(lv("meaningfulness", {"tier": "L", "link": "R", "verified": True}), 4)
        rows = {(r["dr"], r["dim"]): r for r in chk.cell_table(jl(live(SRC, "D")), "D")}
        for rid in ("DR01", "DR03"):
            self.assertEqual(rows[(rid, "Me")]["status"], "conforms", rid)

    def test_d_abstained_meaningfulness_cells_stay_abstained(self):
        rows = {(r["dr"], r["dim"]): r for r in chk.cell_table(jl(live(SRC, "D")), "D")}
        for rid in ("DR04", "DR05", "DR06", "DR07", "DR08", "DR12"):
            self.assertEqual(rows[(rid, "Me")]["status"], "abstain_required", rid)

    def test_checker_rejects_declared_tier_that_differs_from_the_configuration(self):
        out = {"assessments": [{"requirement_id": "DR09", "ratings": {"comprehensibility": None, "manageability": None, "meaningfulness": 4},
                                "status": "proposed", "evidence_ids": ["E10"],
                                "system_level_rationale": "[SOC-Me basis=U ev=E10 tier=L link=E verified=1 open=0 adj=none]"}]}
        f = chk.check_output(out, "C")
        self.assertIn("R-ME-TIER", {x["rule"] for x in f if x["level"] == "fail"})


class TestU8CodingIndependence(unittest.TestCase):
    """U8: the coding is not independent; declared criteria, pre-registration and agreement measure."""

    def test_rating_must_match_the_raters_own_declared_criteria(self):
        tag = "[SOC-C basis=T ev=E05,E06 main=b central=1 verified=1 open=0 e=0 hyp=0]"
        base = {"requirement_id": "DR06", "ratings": {"comprehensibility": 5, "manageability": None, "meaningfulness": None},
                "status": "abstain", "evidence_ids": ["E05"],
                "system_level_rationale": tag + " [SOC-M abstain reason=other] [SOC-Me abstain reason=no_goal_value]"}
        ok = chk.check_output({"assessments": [base]}, "C")
        self.assertEqual([x["rule"] for x in ok if x["level"] == "fail"], [])
        bad = json.loads(json.dumps(base))
        bad["ratings"]["comprehensibility"] = 6
        self.assertIn("R-LADDER", {x["rule"] for x in chk.check_output({"assessments": [bad]}, "C") if x["level"] == "fail"})

    def test_rating_with_declared_hypothesis_only_is_rejected(self):
        a = {"requirement_id": "DR05", "ratings": {"comprehensibility": 2, "manageability": None, "meaningfulness": None}, "status": "abstain",
             "evidence_ids": ["E04"], "system_level_rationale": "[SOC-C basis=N ev= main=- central=0 verified=0 open=0 e=0 hyp=1] [SOC-M abstain reason=hypothesis_only] [SOC-Me abstain reason=no_goal_value]"}
        self.assertIn("R-LADDER-ABST", {x["rule"] for x in chk.check_output({"assessments": [a]}, "C") if x["level"] == "fail"})

    def test_declared_criteria_that_differ_from_analyst_coding_are_audit_warnings_not_failures(self):
        a = {"requirement_id": "DR06", "ratings": {"comprehensibility": 6, "manageability": None, "meaningfulness": None}, "status": "abstain",
             "evidence_ids": ["E05"], "system_level_rationale": "[SOC-C basis=U ev=E05,E06 main=a,b central=1 verified=1 open=0 e=0 hyp=0] [SOC-M abstain reason=other] [SOC-Me abstain reason=no_goal_value]"}
        f = chk.check_output({"assessments": [a]}, "C")
        self.assertEqual([x["rule"] for x in f if x["level"] == "fail"], [])
        self.assertIn("R-AUDIT", {x["rule"] for x in f if x["level"] == "warn"})

    def test_incomplete_tag_is_rejected(self):
        a = {"requirement_id": "DR06", "ratings": {"comprehensibility": 5, "manageability": None, "meaningfulness": None}, "status": "abstain",
             "evidence_ids": ["E05"], "system_level_rationale": "[SOC-C basis=T ev=E05] [SOC-M abstain reason=other] [SOC-Me abstain reason=no_goal_value]"}
        self.assertIn("R-TAG2", {x["rule"] for x in chk.check_output({"assessments": [a]}, "C") if x["level"] == "fail"})

    def test_cohen_kappa(self):
        self.assertAlmostEqual(chk.cohen_kappa(list("aabb"), list("aabb")), 1.0)
        self.assertAlmostEqual(chk.cohen_kappa(list("aabb"), list("abab")), 0.0)
        self.assertAlmostEqual(chk.cohen_kappa(list("aabb"), list("bbaa")), -1.0)

    def test_coding_files_carry_the_independence_caveat_and_the_v01_hash(self):
        for case in "CD":
            c = chk.load_coding(case)
            self.assertIn("not independent", c["coding_note"])
            self.assertEqual(c["v0.1_config_sha256"], hashlib.sha256(rb(os.path.join(PILOT, "soc_proto_v0.1", f"case_config_{case}.json"))).hexdigest())

    def test_preregistered_coding_hash_matches_the_manifest(self):
        m = jl(os.path.join(PKG, "MANIFEST_v02.json"))
        for case in "CD":
            rel = f"coding_v02_{case}.json"
            self.assertEqual(hashlib.sha256(rb(os.path.join(PKG, rel))).hexdigest(), m["files"][rel], rel)

    def test_user_evidence_ids_exclude_observations_and_recollections(self):
        for case in "CD":
            cfg, c = chk.load_cfg(case), chk.load_coding(case)
            for rid, d in c["drs"].items():
                for k in ("C", "M"):
                    for e in d[k]["u_ids"]:
                        self.assertNotIn(cfg["evidence"][e]["class"], ("observation", "recollection_nonindependent"), (case, rid, e))


class TestU9PromptedEvidence(unittest.TestCase):
    """U9: evidence elicited by a question that names the construct is annotated, not capped."""

    def test_annotation_exists_and_nothing_is_capped(self):
        d = chk.load_coding("D")
        self.assertIn("prompted_construct", d["evidence_notes"]["E14"])
        # D DR09 meaningfulness: the open dependency, not the prompting, sets the level
        self.assertEqual(lv("meaningfulness", {"tier": "S", "link": "R", "verified": True, "open_dep": False}), 6)


class TestU10PacketAndImportance(unittest.TestCase):
    """U10: the SOC packet carries no importance or QFD values; the ladder does not use them."""

    def test_packets_carry_no_importance_or_qfd(self):
        for case in "CD":
            t = jl(live(PKT, case))
            self.assertTrue(all(n.get("importance") is None for n in t["inputs"]["linked_needs"]), case)
            self.assertTrue(all(r.get("qfd_raw") is None for r in t["inputs"]["approved_requirements"]), case)
            self.assertIsNone(t["inputs"]["approved_soc_weights_readonly"], case)
            for s in t["inputs"].get("supplementary_context") or []:
                if s["key"] == "input/need_clues":
                    self.assertTrue(all("importance" not in c and "score" not in c for c in s["payload"]), case)

    def test_packet_builder_composes_only_the_documented_inputs(self):
        src = rt(os.path.join(ROOT, "smpf_mas", "agents", "domain.py"))
        i = src.index("class SOCEvaluator")
        block = src[i:i + 3000]
        for key in ("approved_requirements", "linked_needs", "evidence", "soc_rules", "approved_soc_weights_readonly"):
            self.assertIn('"%s"' % key, block)
        self.assertNotIn('"importance"', block)
        self.assertNotIn("qfd", block.lower().split("def run")[1].split("supp =")[0])


class TestCrossCaseConsistency(unittest.TestCase):
    """Cross-case: equivalent characteristics receive the same ladder level; current outputs are compared, not trusted."""

    def runs(self):
        return [(c, jl(live(SRC, c))) for c in "CD"]

    def test_equivalent_characteristics_get_equal_levels_by_construction(self):
        for case in "CD":
            cfg, coding = chk.load_cfg(case), chk.load_coding(case)
            for dim in ("comprehensibility", "manageability"):
                by_sig = {}
                for rid in coding["drs"]:
                    a = chk.attrs_from_coding(coding, cfg, rid, dim)
                    by_sig.setdefault(chk.signature(dim, a), set()).add(ladder.level(dim, a)[0])
                for sig, levels in by_sig.items():
                    self.assertEqual(len(levels), 1, (case, dim, sig, levels))

    def test_groups_across_cases(self):
        g = chk.equivalence_groups(self.runs())
        # narrow single toggle: C DR03, C DR09 and D DR12 are equivalent; the C candidates are higher
        toggle = [cells for (dim, sig), cells in g.items() if dim == "manageability" and sig[0] == 1 and sig[3] is True and not sig[1]]
        flat = {(c, r): v for cells in toggle for c, r, v in cells}
        self.assertEqual(flat[("C", "DR03")], 6)
        self.assertEqual(flat[("C", "DR09")], 5)
        self.assertEqual(flat[("D", "DR12")], 4)
        self.assertEqual(chk.spread(next(c for c in toggle if ("D", "DR12", 4) in c)), 2)

    def test_resource_only_cells_are_equivalent_across_cases(self):
        g = chk.equivalence_groups(self.runs())
        cells = [c for (dim, sig), c in g.items() if dim == "manageability" and sig[0] == 0 and sig[2] is True and not sig[1] and not sig[5]]
        flat = {(c, r): v for cs in cells for c, r, v in cs}
        for rid in ("DR06", "DR07", "DR08", "DR12"):
            self.assertIsNone(flat[("C", rid)])
        self.assertEqual([flat[("D", r)] for r in ("DR01", "DR05", "DR06", "DR07", "DR08", "DR09")], [3, 2, 2, 2, 3, 2])

    def test_current_nonconformities_are_the_documented_ones(self):
        expect = {
            "C": {("DR01", "M", 1), ("DR03", "M", 2), ("DR04", "M", 1), ("DR06", "C", 1), ("DR08", "Me", -1), ("DR09", "M", 1),
                  ("DR11", "Me", 1), ("DR12", "C", 1)},
            "D": {("DR02", "C", 2), ("DR03", "M", 1), ("DR05", "C", 1), ("DR05", "M", -1), ("DR06", "M", -1), ("DR07", "M", -1),
                  ("DR08", "C", 1), ("DR09", "M", -1), ("DR09", "Me", 1), ("DR11", "C", -1), ("DR11", "Me", 1)},
        }
        for case in "CD":
            rows = chk.cell_table(jl(live(SRC, case)), case)
            got = {(r["dr"], r["dim"], r["delta"]) for r in rows if r["status"] in ("calibrate", "off")}
            self.assertEqual(got, expect[case], case)

    def test_counts_per_case(self):
        from collections import Counter
        c = Counter(r["status"] for r in chk.cell_table(jl(live(SRC, "C")), "C"))
        self.assertEqual((c["eligible"], c["abstain_required"], c["needs_adjudication"], c["rated_must_abstain"]), (13, 13, 1, 1))
        self.assertEqual(sum(c.values()), 39)
        d = Counter(r["status"] for r in chk.cell_table(jl(live(SRC, "D")), "D"))
        self.assertEqual((d["eligible"], d["abstain_required"], d["rated_must_abstain"]), (0, 6, 2))
        self.assertEqual(sum(d.values()), 36)

    def test_g3_assessability_by_design_requirement(self):
        def full(case):
            rows = chk.cell_table(jl(live(SRC, case)), case)
            by = {}
            for r in rows:
                by.setdefault(r["dr"], []).append(r["status"])
            ok = lambda s: s in ("conforms", "calibrate", "off", "eligible")
            return ({d: v for d, v in by.items() if all(ok(s) for s in v)},
                    {d for d, v in by.items() if any(s in ("abstain_required", "rated_must_abstain") for s in v)},
                    {d for d, v in by.items() if any(s == "needs_adjudication" for s in v) and not any(s in ("abstain_required", "rated_must_abstain") for s in v)})
        fc, blocked_c, cond_c = full("C")
        self.assertEqual(sorted(fc), ["DR08"])
        self.assertEqual(cond_c, {"DR09"})
        self.assertEqual(blocked_c, {"DR01", "DR02", "DR03", "DR04", "DR05", "DR06", "DR07", "DR10", "DR11", "DR12", "DR13"})
        fd, blocked_d, _ = full("D")
        self.assertEqual(sorted(fd), ["DR01", "DR02", "DR03", "DR09", "DR10", "DR11"])
        self.assertEqual(blocked_d, {"DR04", "DR05", "DR06", "DR07", "DR08", "DR12"})


class TestNoUnintendedChange(unittest.TestCase):
    def test_runs_and_engine_untouched(self):
        files = glob.glob(LIVE + "SYN_C_SLEEP_COMPLETE_V2/B1/*/memory.sqlite") + glob.glob(LIVE + "SYN_D_ACTIVITY_COMPLETE_V2/B1/*/memory.sqlite")
        if not files:
            self.skipTest("live runs absent")
        before = [hashlib.sha256(rb(f)).hexdigest() for f in files]
        for case in "CD":
            chk.check_output(jl(live(SRC, case)), case)
            chk.cell_table(jl(live(SRC, case)), case)
        self.assertEqual([hashlib.sha256(rb(f)).hexdigest() for f in files], before)
        r = subprocess.run(["git", "diff", "--quiet", "HEAD", "--", "smpf_mas/agents", "smpf_mas/workflow.py", "smpf_mas/scoring.py",
                            "smpf_mas/prompts", "smpf_mas/soc_review.py", "03_QFD_SOC_Scoring", "02_SMPF_Method_Rules",
                            "05_Workflow_and_Stage_Gates", "06_Data_Schemas_and_Evidence"], cwd=ROOT)
        self.assertEqual(r.returncode, 0)

    def test_scoring_hash_is_pinned(self):
        h = hashlib.sha256(rb(os.path.join(ROOT, "03_QFD_SOC_Scoring", "smpf_scoring.py"))).hexdigest()
        self.assertEqual(h, "c2edfc6af90820133439669d6fd1cb08bdf124470cf919a78a4a74911a180212")


if __name__ == "__main__":
    unittest.main()
