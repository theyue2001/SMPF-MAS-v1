"""Engine 0.33.0: condition A's CANDIDATE handover rule R-A2 (researcher's instruction of 2026-12-15, DEVELOPMENT).

Stopping the self-revision (budget, S1 cycle, T02 stagnation, T03 content cycle) no longer ends A's analysis by
itself: when no T1 (schema) / T4 (safety) issue is open, A hands over, every open issue stays a recorded limitation
(A's own judgement), and the URs / DRs with an open evidence-fidelity (T2) issue are excluded from the calculations
and listed. Opt-in per run (`r3_a_handover: "R-A2"`); R-A1 runs, runs without the key and every B1 run are unchanged.
Synthetic case, test channel; nothing here is a person's decision.
"""
import json
import unittest

from smpf_mas import r3_a_handover as ra
from smpf_mas import r3_audit
from smpf_mas.exports.runner import export_run
from smpf_mas.schema import validate_named
from smpf_mas.util import read_json

from tests.helpers import SYN

from tests.test_r3_a_handover import HandoverFlows, V2RA1, self_check_says
from tests.test_r3_b6 import cli

LIMITS = dict(budget_window_auto=4, budget_concern_auto=4, budget_gate=6, budget_run=10)  # the candidate limits


def RA2(ruleset="v3", independent=False, **params):
    cfg = V2RA1(ruleset=ruleset, **(params or LIMITS))
    cfg[ra.CONFIG_KEY] = ra.RULE_ID_2
    if independent:
        cfg["rating_input_mode"] = "independent_mean_v1"
        cfg["rating_release_policy"] = {"min_valid_responses": 5, "expected_raters": 5,
                                        "status": "PROPOSED_PENDING_RESEARCHER_APPROVAL", "approval_ref": None,
                                        "disagreement_criteria": None}
    return cfg


class RulesAndLimits(unittest.TestCase):
    def test_the_candidate_limits_are_run_parameters_and_valid(self):
        cfg = RA2()
        p = r3_audit.params(cfg)
        self.assertEqual((p["budget_window_auto"], p["budget_concern_auto"], p["budget_gate"], p["budget_run"]),
                         (4, 4, 6, 10))
        self.assertEqual(p["stagnation_rounds"], 2)  # two consecutive rounds without substantive improvement
        self.assertTrue(p["semantic_cycle_detection"])  # a revision cycle stops the self-revision
        self.assertEqual(r3_audit.param_problems(cfg["r3_candidate_params"], v1=True), [])

    def test_default_limits_are_unchanged_without_the_parameters(self):
        p = r3_audit.params(V2RA1())
        self.assertEqual((p["budget_window_auto"], p["budget_concern_auto"], p["budget_gate"], p["budget_run"]),
                         (2, 3, 6, 10))

    def test_opt_in_rule_ids_and_decisions(self):
        self.assertTrue(ra.enabled(RA2()) and ra.is_ra2(RA2()))
        self.assertTrue(ra.enabled(V2RA1()) and not ra.is_ra2(V2RA1()))  # R-A1 stays R-A1
        self.assertEqual((ra.rule_id(RA2()), ra.rule_id(V2RA1())), ("R-A2", "R-A1"))
        self.assertEqual(ra.handover_decisions(V2RA1()), ("BUDGET",))
        self.assertEqual(ra.handover_decisions(RA2()), ("BUDGET", "S1", "T02", "T03"))
        cfg = RA2()
        cfg.pop("r3_ruleset")
        self.assertFalse(ra.enabled(cfg))

    def test_r_a2_hands_over_t2_t3_t5_t6_and_isolates_t1_t4_that_name_an_item(self):
        i = lambda c, subj="UR01": {"issue_key": f"stage1:{c}:{subj}", "code": c, "subject": subj}  # noqa: E731
        valid = {"UR01", "UR02"}
        for c in ("EVIDENCE_DOES_NOT_SUPPORT", "R3_CORE_UNDETERMINED", "CLASSIFICATION_DOUBT", "COMPOUND_NEED"):
            self.assertTrue(ra.decide([i(c)], RA2(), valid)["allowed"], c)
        for c in ("SCHEMA_INVALID", "SAFEGUARD_UNCLEAR", "R3_HARM_TAG_MISSING", "R3_SAFETY_REVIEW_PENDING",
                  "R3_CONFLICT_HIGH"):  # engine 0.34.0: isolated WITH the item they name
            self.assertTrue(ra.decide([i(c)], RA2(), valid)["allowed"], c)
            self.assertFalse(ra.decide([i(c, "stage1/needs")], RA2(), valid)["allowed"], c)  # names no item: stop
            self.assertFalse(ra.decide([i(c)], RA2())["allowed"], c)  # no id list: nothing can be isolated
        self.assertTrue(ra.decide([i("ROOF_HIGH_RISK", "roof:UR01~UR02")], RA2(), valid)["allowed"])
        self.assertFalse(ra.decide([i("NEW_CODE")], RA2(), valid)["allowed"])  # unlisted codes still stop
        self.assertFalse(ra.decide([i("R3_COUNT_CAP_EXCEEDED", "stage1/needs")], RA2(), valid)["allowed"])
        self.assertFalse(ra.decide([i("EVIDENCE_DOES_NOT_SUPPORT")], V2RA1(), valid)["allowed"])  # R-A1 unchanged
        self.assertFalse(ra.decide([i("SAFEGUARD_UNCLEAR")], V2RA1(), valid)["allowed"])

    def test_isolated_ids_impact_and_dependency_check(self):
        env2 = {"requirements": [
            {"requirement_id": "DR01", "linked_need_ids": ["UR01"],
             "relations": [{"need_id": "UR01", "strength": 9}, {"need_id": "UR02", "strength": 0}]},
            {"requirement_id": "DR02", "relations": [{"need_id": "UR01", "strength": 3},
                                                     {"need_id": "UR02", "strength": 5}]},
            {"requirement_id": "DR03", "relations": [{"need_id": "UR01", "strength": 0},
                                                     {"need_id": "UR02", "strength": 7}]}],
            "roof": [{"requirement_a": "DR01", "requirement_b": "DR02"}]}
        issues = [{"issue_key": "a", "code": "SAFEGUARD_UNCLEAR", "subject": "DR01"},
                  {"issue_key": "b", "code": "ROOF_HIGH_RISK", "subject": "roof:DR01~DR02"},
                  {"issue_key": "c", "code": "COMPOUND_NEED", "subject": "DR03"}]
        tiers = {"a": "T4", "b": "T4", "c": "T6"}
        iso = ra.isolated_ids("stage2", issues, tiers, env2)
        self.assertEqual(iso, {"DR01": ["ROOF_HIGH_RISK", "SAFEGUARD_UNCLEAR"], "DR02": ["ROOF_HIGH_RISK"]})
        rows = {r["id"]: r for r in ra.impact_of("stage2", iso, env2)}
        self.assertEqual(rows["DR01"]["touches_urs"], ["UR01"])
        self.assertEqual(rows["DR01"]["touches_pairs"], ["DR01~DR02"])
        needs = [{"need_id": "UR01"}, {"need_id": "UR02"}]
        core = {"UR01": True, "UR02": False}
        ok = ra.dependency_check("stage2", env2, needs, {"DR01", "DR02"}, {"UR01": False, "UR02": False})
        self.assertFalse(ok["ok"])  # one DR left: Min-Max needs two
        self.assertEqual(ok["problems"][-1]["item"], "requirements")
        bad = ra.dependency_check("stage2", env2, needs, {"DR01", "DR02"}, core)  # UR01 (core) loses every DR
        self.assertFalse(bad["ok"])
        self.assertIn(("stage2_calc", "UR01"), [(x["step"], x["item"]) for x in bad["problems"]])
        env3 = dict(env2, requirements=env2["requirements"] + [{"requirement_id": "DR04", "relations": [
            {"need_id": "UR01", "strength": 1}, {"need_id": "UR02", "strength": 1}]}])
        good = ra.dependency_check("stage2", env3, needs, {"DR01"}, core)
        self.assertEqual(good, {"ok": True, "problems": []})
        gap = ra.dependency_check("stage2", {"requirements": [dict(r, relations=r["relations"][:1])
                                                              for r in env3["requirements"]]},
                                  needs, {"DR01"}, core)
        self.assertTrue(any("incomplete" in x["fix"] for x in gap["problems"]))
        self.assertFalse(ra.dependency_check("stage1", None, [], {"UR01"}, {"UR01": True})["ok"])  # a core UR
        self.assertTrue(ra.dependency_check("stage1", None, [], {"UR01"}, {"UR01": False})["ok"])

    def test_only_t2_subjects_that_are_urs_or_drs_are_excluded(self):
        env1 = {"needs": [{"need_id": "UR01"}, {"need_id": "UR02"}, {"need_id": "UR03"}]}
        issues = [{"issue_key": "k1", "subject": "UR01"}, {"issue_key": "k2", "subject": "UR02"},
                  {"issue_key": "k3", "subject": "coverage"}, {"issue_key": "k4", "subject": "UR09"}]
        tiers = {"k1": "T2", "k2": "T3", "k3": "T2", "k4": "T2"}
        self.assertEqual(ra.excluded_ids("stage1", issues, tiers, env1), ["UR01"])  # T3 / unknown / non-UR: none
        env2 = {"requirements": [{"requirement_id": "DR01"}, {"requirement_id": "DR02"}]}
        iss2 = [{"issue_key": "a", "subject": "DR02|UR01"}, {"issue_key": "b", "subject": "DR01"}]
        self.assertEqual(ra.excluded_ids("stage2", iss2, {"a": "T2", "b": "T6"}, env2), ["DR02"])


class RA2Flows(HandoverFlows):
    def folder_without_relations_to(self, ur):
        """The scripted QFD answer of the synthetic fixture relates every UR; a UR that A excludes must not appear."""
        def unrated(files):
            for n in files["structured_needs.json"]:
                n["importance"] = None
            for r in files["qfd_requirements.json"]:
                r["relations"] = [x for x in r["relations"] if x["need_id"] != ur]
        return self.variant(SYN[0], "syn_ra2_excl", unrated)

    def test_r_a1_with_the_same_limits_still_stops_on_t2(self):  # the new rule is not R-A1 in disguise
        folder = self.folder()
        cfg = V2RA1(ruleset="v3", **LIMITS)
        run = self.new_a(folder, cfg)
        res = self.drive_a(run, folder, edit=self_check_says("EVIDENCE_DOES_NOT_SUPPORT"))
        self.assertEqual(res["status"], "stopped", res)
        self.assertEqual(run.state()["stop"]["stage"], "stage1")

    def test_t5_t6_are_handed_over_not_excluded_and_the_analysis_goes_on(self):
        folder = self.folder()
        run = self.new_a(folder, RA2())
        res = self.drive_a(run, folder, edit=self_check_says("CLASSIFICATION_DOUBT", "COMPOUND_NEED"))
        self.assertEqual(res["status"], "completed", res)  # all four stages and the checks
        ho = self.events(run, "r3_a_handover")
        self.assertEqual([e["status"] for e in ho], ["handover"])
        self.assertEqual(ho[0]["details"]["rule"], "R-A2")
        h = run.state()["self_check"]["stage1"]["handover"]
        self.assertEqual(h["rule"], "R-A2")
        self.assertEqual(h["excluded"], [])
        self.assertEqual(sorted(x["code"] for x in h["limitations"]), ["CLASSIFICATION_DOUBT", "COMPOUND_NEED"])
        self.assertTrue(all(x["basis"] == ra.BASIS_RA2 for x in h["limitations"]))
        code, out = cli("r3-audit", run.run_dir)
        self.assertEqual(out["schema_errors"], [])
        rel = out["release"]
        self.assertEqual(rel["a_handover_excluded"], [])
        recs = [r for r in out["r3_audit"]["issue_records"] if r.get("exception_basis") == ra.BASIS_RA2]
        self.assertEqual([(r["status"], r["blocking"]) for r in recs], [("unresolved", False)] * 2)

    def test_stagnation_hands_over_before_the_budget_with_the_candidate_limits(self):
        folder = self.folder()
        run = self.new_a(folder, RA2())
        res = self.drive_a(run, folder, edit=self_check_says("CLASSIFICATION_DOUBT"))
        self.assertEqual(res["status"], "completed", res)
        rounds = [e["status"] for e in self.events(run, "d04_round") if e["stage"] == "stage1"]
        self.assertEqual(rounds[-1], "T02")  # two consecutive rounds without improvement (not all 4 rounds used)
        self.assertLess(len(rounds), 5)
        ho = self.events(run, "r3_a_handover")
        self.assertEqual(ho[0]["details"]["trigger"], "T02")
        # the same situation under R-A1 stops: T02 is not a budget decision
        run1 = self.new_a(folder, V2RA1(ruleset="v3", **LIMITS))
        res1 = self.drive_a(run1, folder, edit=self_check_says("CLASSIFICATION_DOUBT"))
        self.assertEqual(res1["status"], "stopped", res1)
        self.assertEqual(run1.state()["stop"]["reason"], "d04_stagnation")

    def test_t2_ur_is_excluded_listed_and_leaves_the_calculations(self):
        folder = self.folder_without_relations_to("UR01")
        run = self.new_a(folder, RA2())
        res = self.drive_a(run, folder, edit=self_check_says("EVIDENCE_DOES_NOT_SUPPORT", subject="UR01"))
        self.assertEqual(res["status"], "completed", res)
        h = run.state()["self_check"]["stage1"]["handover"]
        self.assertEqual(h["excluded"], ["UR01"])
        self.assertEqual(self.events(run, "r3_a_exclusion")[0]["details"]["excluded_ids"], ["UR01"])
        v = run.ctx.memory.view("single_llm")
        self.assertEqual(v.get("stage1/exclusions")["excluded_need_ids"], ["UR01"])
        self.assertIn("UR01", [n["need_id"] for n in v.get("stage1/needs")["needs"]])  # still in the record
        c2 = v.get("stage2/qfd_calc")
        self.assertNotIn("UR01", c2["need_ids"])  # never counted
        self.assertTrue(c2["need_ids"])  # the other URs are
        code, out = cli("r3-audit", run.run_dir)
        self.assertEqual(out["schema_errors"], [])
        self.assertEqual([x["id"] for x in out["release"]["a_handover_excluded"]], ["UR01"])
        rec = [r for r in out["r3_audit"]["issue_records"] if r.get("exception_basis") == ra.BASIS_RA2]
        self.assertIn("excluded from the calculations", rec[0]["verification_result"])
        exp = export_run(run.run_dir)
        self.assertTrue(exp["xlsx"] and exp["pdf"])

    def test_t4_on_a_ur_is_isolated_with_it_and_the_run_goes_on_to_a_research_output(self):
        folder = self.folder_without_relations_to("UR01")
        run = self.new_a(folder, RA2())
        res = self.drive_a(run, folder, edit=self_check_says("SAFEGUARD_UNCLEAR", subject="UR01"))
        self.assertEqual(res["status"], "completed", res)  # not stopped by the T4 issue, no review to wait for (0.36.0)
        ho = self.events(run, "r3_a_handover")
        self.assertEqual([e["status"] for e in ho], ["handover"])
        h = run.state()["self_check"]["stage1"]["handover"]
        self.assertEqual(h["excluded"], ["UR01"])
        iso = h["isolated"]
        self.assertEqual([(x["id"], x["codes"], x["safety_status"], x["kept_in_record"]) for x in iso],
                         [("UR01", ["SAFEGUARD_UNCLEAR"], "unresolved_mandatory_limit", True)])
        self.assertTrue(h["dependency"]["ok"] or h["dependency"]["problems"])
        self.assertEqual(self.events(run, "r3_a_isolation")[0]["details"]["kept_in_record"], True)
        v = run.ctx.memory.view("single_llm")
        self.assertIn("UR01", [n["need_id"] for n in v.get("stage1/needs")["needs"]])  # still in the record
        self.assertNotIn("UR01", v.get("stage2/qfd_calc")["need_ids"])
        code, out = cli("r3-audit", run.run_dir)
        self.assertEqual(out["schema_errors"], [])
        rel = out["release"]
        self.assertEqual([x["id"] for x in rel["a_handover_isolated"]], ["UR01"])
        # engine 0.36.0 (research-output rule): the isolated item does not block the research output; it is marked
        self.assertEqual(rel["analysis_status"], "complete")
        self.assertTrue(rel["ranks_publishable"])
        self.assertTrue(rel["research_output"])
        self.assertEqual(rel["safety_open"]["isolated"], ["UR01"])
        self.assertTrue(rel["safety_open"]["any"])
        exp = export_run(run.run_dir)
        self.assertTrue(exp["xlsx"] and exp["pdf"])
        note = read_json(exp["x05"]["path"])["note"]
        self.assertIn("研究用輸出", note)
        self.assertIn("不代表已通過安全審查", note)
        self.assertNotIn("診斷版", note)

    def test_t4_on_a_core_ur_blocks_with_a_record_when_the_remaining_steps_depend_on_it(self):
        folder = self.folder_without_relations_to("UR01")
        run = self.new_a(folder, RA2())
        core_make = lambda files: [n.__setitem__("is_core", True) for n in files.get("structured_needs.json", [])]  # noqa: E731,F841
        # a T4 issue about a subject that names no UR / DR cannot be isolated: the run stops, as before
        res = self.drive_a(run, folder, edit=self_check_says("SAFEGUARD_UNCLEAR", subject="stage1/needs"))
        self.assertEqual(res["status"], "stopped", res)
        ho = self.events(run, "r3_a_handover")
        self.assertEqual([e["status"] for e in ho], ["stop"])
        self.assertEqual([k.split(":")[1] for k in ho[0]["details"]["blocking"]], ["SAFEGUARD_UNCLEAR"])

    def test_without_the_key_nothing_changes(self):
        folder = self.folder()
        cfg = RA2()
        cfg.pop(ra.CONFIG_KEY)
        run = self.new_a(folder, cfg)
        res = self.drive_a(run, folder, edit=self_check_says("CLASSIFICATION_DOUBT"))
        self.assertEqual(res["status"], "stopped", res)
        self.assertEqual(self.events(run, "r3_a_handover"), [])

    def test_independent_simulated_ratings_import_and_the_run_completes(self):
        folder = self.folder()
        run = self.new_a(folder, RA2(independent=True))
        res = self.drive_a(run, folder, edit=self_check_says("CLASSIFICATION_DOUBT"))
        self.assertEqual(res["status"], "completed", res)
        v = run.ctx.memory.view("human")
        imports = (v.get("human/consensus") or {}).get("imports") or []
        self.assertEqual(len(imports), 2)  # Step 5 and Step 10
        self.assertTrue(all(i.get("contains_simulated") for i in imports))
        res = export_run(run.run_dir)
        doc = read_json(res["x05"]["path"])
        self.assertEqual(validate_named("r3x05_sealed_results", doc), [])
        self.assertIn("SIMULATED_PARTICIPANT_RATINGS", doc["note"])
        self.assertIn("R-A2", doc["note"])
        self.assertTrue(all(x["rating_status"] == "approved" and x["score_source"] == "independent_participant_mean"
                            for x in doc["r3_audit"]["rating_records"]))
        json.dumps(doc["release"])
        code, out = cli("r3-audit", run.run_dir)  # engine 0.34.1: the audit schema knows the independent-mean fields
        self.assertEqual(out["schema_errors"], [])

    def test_audit_schema_rating_records_match_the_sealed_results_schema(self):
        from smpf_mas.schema import get_schema
        audit = get_schema("r3x05_r3_audit")["properties"]["rating_records"]["items"]
        sealed = get_schema("r3x05_sealed_results")["properties"]["r3_audit"]["properties"]["rating_records"]["items"]
        self.assertEqual(audit, sealed)


if __name__ == "__main__":
    unittest.main()
