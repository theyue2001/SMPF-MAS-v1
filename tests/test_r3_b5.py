"""Engine 0.17.0, R3 B5 (RD-R3-SHEET-20261130: D1-1 B5, A5): method audit fields R3-R01..R03 and R05..R08.

Spec: common analysis rules R01-R03, R05-R08 (v0.5-R3 / handbook v0.11 R3), output mapping 04_R3輸出與欄位映射, exchange
draft R3-ext-0.2-draft X05 r3_audit (DEC-01), acceptance RG01-RG03 and RG05-RG08 (05). The criteria are CANDIDATE rules
with parameters (A5): the tests show the mechanism and its parameters on synthetic data; they do not freeze any answer
(RG05a: "不得寫死這四項答案"). Both conditions run the same functions; the flow tests show the same codes for the same
output in A (shared validation) and B1 (Gate).
"""
import contextlib
import copy
import io
import json
import unittest

from smpf_mas import r3_audit, rules_r3
from smpf_mas.agents.backends import ClaudeCodeTaskBackend, compose_prompt, llm_output_schema
from smpf_mas.cases import load_case
from smpf_mas.qc_scope import checklist_items
from smpf_mas.reviewer import review_until_blocked
from smpf_mas.util import read_json

from tests.helpers import SYN, TmpCase, submit_output
from tests.r3_helpers import answer, fill_consensus, waiting
from tests.test_r3_b3 import r3cfg

R3_RULES = "v0.10.8+R-v0.10.10+R3"
OLD_RULES = "v0.10.8+R-v0.10.10"


def codes(findings, sev=None):
    return sorted({f[0] for f in findings if sev is None or f[1] == sev})


def by_code(findings, code):
    return [f for f in findings if f[0] == code]


EV = {"E1": {"evidence_id": "E1", "participant_id": "P01", "source_locator": "I1#3"},
      "E2": {"evidence_id": "E2", "participant_id": "P02", "source_locator": "I2#1"},
      "E3": {"evidence_id": "E3", "participant_id": "P02", "source_locator": "I2#5"},
      "E4": {"evidence_id": "E4", "participant_id": None, "source_locator": "form"},
      "E5": {"evidence_id": "E5", "participant_id": "P03", "source_locator": "I3#2"}}


def link(t, e, role="direct_support"):
    return {"target_id": t, "evidence_id": e, "role": role, "rationale": "r"}


def stage1(**over):
    env = {"needs": [{"need_id": "UR01", "text": "能控制提醒頻率", "evidence_ids": ["E1", "E2"]},
                     {"need_id": "UR02", "text": "知道為何收到提醒", "evidence_ids": ["E3"]}],
           "evidence_links": [link("UR01", "E1"), link("UR01", "E2", "indirect_support"), link("UR02", "E3")],
           "candidate_needs": [{"candidate_id": "C01", "text": "提醒太多", "evidence_ids": ["E1"], "disposition": "kept",
                                "formal_need_ids": ["UR01"], "reason": None},
                               {"candidate_id": "C02", "text": "想知道原因", "evidence_ids": ["E3"],
                                "disposition": "kept", "formal_need_ids": ["UR02"], "reason": None}],
           "ur_details": [{"need_id": u, "core_need": {"is_core": False, "basis": "not_core", "rationale": "r"}}
                          for u in ("UR01", "UR02")]}
    env.update(over)
    return env


def stage2(**over):
    env = {"requirements": [
        {"requirement_id": "DR01", "requirement_text": "提供提醒頻率設定", "evidence_ids": ["E1"], "linked_need_ids": ["UR01"],
         "relations": [{"need_id": "UR01", "strength": 9}, {"need_id": "UR02", "strength": 0}]},
        {"requirement_id": "DR02", "requirement_text": "顯示提醒原因", "evidence_ids": ["E3"], "linked_need_ids": ["UR02"],
         "relations": [{"need_id": "UR01", "strength": 0}, {"need_id": "UR02", "strength": 5}]}],
        "evidence_links": [link("DR01", "E1"), link("DR02", "E3")],
        "dr_details": [{"requirement_id": d, "r3_assumption": {
            "assumption_class": "reasonable_design_derivation", "material": False, "material_basis": [],
            "rationale": "r", "supporting_evidence_ids": [], "counterevidence_ids": [], "limitations": None,
            "risk": None, "validation_direction": None, "responsible_role": None, "timing": None}}
            for d in ("DR01", "DR02")],
        "coverage": [{"need_id": "UR01", "status": "full", "supporting_requirement_ids": ["DR01"], "gap": None,
                      "disposition_proposal": None, "improvement": None},
                     {"need_id": "UR02", "status": "full", "supporting_requirement_ids": ["DR02"], "gap": None,
                      "disposition_proposal": None, "improvement": None}],
        "relation_notes": [{"requirement_id": "DR01", "need_id": "UR01", "reason": "x", "evidence_ids": ["E1"],
                            "strength_rationale": "直接回應"},
                           {"requirement_id": "DR02", "need_id": "UR02", "reason": "x", "evidence_ids": ["E3"]}],
        "roof": [], "roof_screening": [{"pair": "DR01~DR02", "screen": "no_flag", "note": None}],
        "mandatory_review_tags": [], "negative_impacts": [], "dr_conflicts": []}
    env.update(over)
    return env


NEEDS = {n["need_id"]: n for n in stage1()["needs"]}
ACT = {"DR01", "DR02"}


def g2(env=None, cores=None, config=None, needs=None):
    return r3_audit.g2_findings(env or stage2(), needs or NEEDS, ACT, set(), EV, config or {},
                                cores if cores is not None else {"UR01": False, "UR02": False})


class EvidenceRolesR01(unittest.TestCase):
    def test_valid_output_has_no_blocking_finding(self):
        f = r3_audit.g1_findings(stage1(), stage1()["needs"], EV, {})
        self.assertEqual(codes(f, "return") + codes(f, "escalate"), [])
        self.assertEqual(codes(g2()), [])

    def test_missing_mixed_and_misplaced_roles(self):
        env = stage1(evidence_links=[link("UR01", "E1"), link("UR02", "E3")])  # E2 of UR01 has no role
        self.assertIn("R3_EVIDENCE_ROLE_MISSING", codes(r3_audit.g1_findings(env, env["needs"], EV, {})))
        env = stage1(evidence_links=stage1()["evidence_links"] + [link("UR01", "E1", "counterevidence")])
        f = r3_audit.g1_findings(env, env["needs"], EV, {})
        self.assertIn("R3_EVIDENCE_ROLE_MIXED", codes(f))  # support and counterevidence for one judgement
        env = stage1(evidence_links=[link("UR01", "E1"), link("UR01", "E2", "counterevidence"), link("UR02", "E3")])
        self.assertIn("R3_SUPPORT_ROLE_MISMATCH", codes(r3_audit.g1_findings(env, env["needs"], EV, {})))
        env = stage1(evidence_links=stage1()["evidence_links"] + [link("UR09", "E1"), link("UR01", "E9", "context"),
                                                                  dict(link("UR02", "E1"), role="maybe")])
        self.assertIn("R3_EVIDENCE_LINK_INVALID", codes(r3_audit.g1_findings(env, env["needs"], EV, {})))
        # a counterevidence item may not be audited as supporting the same UR (v0.10.8 evidence_audit)
        env = stage1(evidence_links=stage1()["evidence_links"] + [link("UR02", "E5", "counterevidence")],
                     evidence_audit=[{"evidence_id": "E5", "status": "supports_existing_ur", "need_ids": ["UR02"]}])
        self.assertIn("R3_EVIDENCE_ROLE_MIXED", codes(r3_audit.g1_findings(env, env["needs"], EV, {})))
        for c in ("R3_EVIDENCE_ROLE_MIXED", "R3_SUPPORT_ROLE_MISMATCH"):
            self.assertIn(c, r3_audit.NON_WAIVABLE)

    def test_dr_counterevidence_is_carried_into_a_risk_record(self):
        env = stage2(evidence_links=stage2()["evidence_links"] + [link("DR01", "E5", "counterevidence")])
        self.assertIn("R3_COUNTEREVIDENCE_UNHANDLED", codes(g2(env)))
        env["dr_details"][0]["r3_assumption"]["counterevidence_ids"] = ["E5"]
        self.assertNotIn("R3_COUNTEREVIDENCE_UNHANDLED", codes(g2(env)))   # carried as a limitation of DR01
        cfg = {"r3_candidate_params": {"counterevidence_must_be_carried": False}}
        env = stage2(evidence_links=stage2()["evidence_links"] + [link("DR01", "E5", "counterevidence")])
        self.assertNotIn("R3_COUNTEREVIDENCE_UNHANDLED", codes(g2(env, config=cfg)))  # parameter, not frozen


class CountsR02(unittest.TestCase):
    def test_deduplicated_exclusive_overlapping_and_unknown(self):
        needs = [{"need_id": "UR01", "text": "t", "evidence_ids": ["E1", "E2", "E3"]}]
        links = [link("UR01", "E1"), link("UR01", "E2"), link("UR01", "E3", "indirect_support"),  # P02 direct + indirect
                 link("UR01", "E5", "counterevidence"), link("UR01", "E4", "indirect_support")]       # unknown source
        c = r3_audit.ur_evidence_counts(needs, links, EV)[0]
        self.assertEqual((c["direct_count"], c["indirect_count"], c["opposing_count"]), (2, 0, 1))
        self.assertEqual(c["direct_participant_ids"], ["P01", "P02"])  # P02 with both counts as direct only
        self.assertEqual(c["opposing_participant_ids"], ["P03"])
        self.assertIn("未知來源", c["unknown_source_note"])               # never guessed
        self.assertEqual([x["evidence_id"] for x in c["counterevidence"]], ["E5"])
        c = r3_audit.ur_evidence_counts(needs, [link("UR01", "E1"), link("UR01", "E5", "counterevidence"),
                                                link("UR01", "E2"), dict(link("UR01", "E2"))], EV)[0]
        self.assertEqual((c["direct_count"], c["opposing_count"]), (2, 1))  # opposing may overlap, never summed

    def test_single_participant_is_kept_and_labelled_not_blocked(self):
        env = stage1(needs=[{"need_id": "UR02", "text": "t", "evidence_ids": ["E3"]}],
                     evidence_links=[link("UR02", "E3")], candidate_needs=[],
                     ur_details=[{"need_id": "UR02", "core_need": {"is_core": False, "basis": "not_core",
                                                                   "rationale": "r"}}])
        f = r3_audit.g1_findings(env, env["needs"], EV, {})
        self.assertEqual(codes(f), ["R3_SINGLE_PARTICIPANT"])
        self.assertEqual(f[0][1], "info")


class CandidatesR03(unittest.TestCase):
    def test_reason_evidence_and_subfacets(self):
        env = stage1()
        env["candidate_needs"].append({"candidate_id": "C03", "text": "x", "evidence_ids": ["E5"],
                                       "disposition": "out_of_scope", "formal_need_ids": [], "reason": None})
        self.assertIn("R3_CANDIDATE_REASON_MISSING", codes(r3_audit.g1_findings(env, env["needs"], EV, {})))
        env = stage1()
        env["candidate_needs"].append({"candidate_id": "C03", "text": "也想自己設定", "evidence_ids": ["E5"],
                                       "disposition": "merged", "formal_need_ids": ["UR01"], "reason": "same need"})
        f = r3_audit.g1_findings(env, env["needs"], EV, {})
        self.assertIn("R3_MERGE_EVIDENCE_LOST", codes(f))       # E5 is kept by no UR
        self.assertIn("R3_MERGE_SUBFACETS_MISSING", codes(f))   # UR01 merges C01 and C03 without sub-aspects
        env["needs"][0]["evidence_ids"].append("E5")
        env["evidence_links"].append(link("UR01", "E5"))
        env["ur_details"][0]["sub_aspects"] = [{"aspect_id": "UR01-a", "text": "頻率", "support_type": "direct",
                                                "evidence_ids": ["E1"]},
                                               {"aspect_id": "UR01-b", "text": "自己設定", "support_type": "direct",
                                                "evidence_ids": ["E5"]}]
        self.assertEqual(codes(r3_audit.g1_findings(env, env["needs"], EV, {}), "return"), [])
        rows = r3_audit.candidate_mapping(env)
        self.assertEqual([r["operation"] for r in rows], ["keep", "keep", "merge"])
        self.assertEqual(rows[2]["subfacets"], ["頻率", "自己設定"])


class CoreAndCoverageR06(unittest.TestCase):
    def test_core_status_records(self):
        env = stage1()
        env["ur_details"][0]["core_need"] = {"is_core": True, "basis": "frequency", "rationale": "most said it"}
        f = r3_audit.g1_findings(env, env["needs"], EV, {})
        self.assertIn("R3_CORE_NEED_MISSING", codes(f))   # frequency is never a basis
        env["ur_details"][0]["core_need"] = {"is_core": None, "basis": "undetermined", "rationale": "unclear goal"}
        f = r3_audit.g1_findings(env, env["needs"], EV, {})
        self.assertEqual(by_code(f, "R3_CORE_UNDETERMINED")[0][1], "escalate")
        self.assertIn("R3_CORE_UNDETERMINED", r3_audit.NON_WAIVABLE)

    def test_coverage_grades(self):
        unaddressed = stage2()
        unaddressed["coverage"][1].update(status="unaddressed", supporting_requirement_ids=[], gap="無對應")
        f = g2(unaddressed, cores={"UR01": False, "UR02": True})
        self.assertEqual(by_code(f, "R3_COVERAGE_CORE_GAP")[0][1], "return")
        self.assertIn("R3_COVERAGE_CORE_GAP", r3_audit.NON_WAIVABLE)       # no exception bypasses it
        f = g2(unaddressed, cores={"UR01": False, "UR02": None})           # undetermined counts as core
        self.assertIn("R3_COVERAGE_CORE_GAP", codes(f))
        f = g2(unaddressed)
        self.assertEqual(by_code(f, "R3_COVERAGE_GAP")[0][4], True)        # non-core: waivable after revision
        partial = stage2()
        partial["coverage"][1].update(status="partial", gap="只顯示部分原因", improvement=None)
        self.assertIn("R3_COVERAGE_PARTIAL_UNDOCUMENTED", codes(g2(partial)))
        partial["coverage"][1]["improvement"] = "加上原因分類"
        self.assertEqual(codes(g2(partial)), ["R3_COVERAGE_PARTIAL_KEPT"])
        self.assertEqual(by_code(g2(partial), "R3_COVERAGE_PARTIAL_KEPT")[0][1], "info")
        self.assertEqual(by_code(g2(partial, cores={"UR01": False, "UR02": True}),
                                 "R3_COVERAGE_CORE_PARTIAL")[0][1], "escalate")


class AssumptionsR05(unittest.TestCase):
    def test_classes_material_and_plan(self):
        env = stage2()
        env["dr_details"][1]["r3_assumption"].update(assumption_class="assumption_to_validate")
        self.assertIn("R3_ASSUMPTION_PLAN_MISSING", codes(g2(env)))
        env["dr_details"][1]["r3_assumption"].update(validation_direction="原型測試", responsible_role="設計團隊",
                                                     timing="原型階段")
        self.assertEqual(codes(g2(env)), [])  # a non-critical assumption may wait for the prototype
        tagged = copy.deepcopy(env)
        tagged["mandatory_review_tags"] = [{"requirement_id": "DR02", "category": "privacy", "note": None}]
        f = by_code(g2(tagged), "R3_ASSUMPTION_MATERIAL_UNRESOLVED")
        self.assertTrue(f and "R05-MATERIAL-TAG:privacy" in json.dumps(f[0][5], ensure_ascii=False))
        cfg = {"r3_candidate_params": {"material_tag_categories": ["safety"]}}
        self.assertNotIn("R3_ASSUMPTION_MATERIAL_UNRESOLVED", codes(g2(tagged, config=cfg)))  # a parameter
        mat = copy.deepcopy(env)
        mat["dr_details"][1]["r3_assumption"].update(material=True, material_basis=["decides_need_response"])
        self.assertIn("R3_ASSUMPTION_MATERIAL_UNRESOLVED", codes(g2(mat)))
        # R05-MATERIAL-SOLE is off until RG05; switched on, DR02 is UR02's only r >= 7 response
        sole = copy.deepcopy(env)
        sole["requirements"][1]["relations"][1]["strength"] = 7
        self.assertNotIn("R3_ASSUMPTION_MATERIAL_UNRESOLVED", codes(g2(sole)))
        on = {"r3_candidate_params": {"sole_primary_response_is_material": True}}
        self.assertIn("R3_ASSUMPTION_MATERIAL_UNRESOLVED", codes(g2(sole, config=on)))
        nob = copy.deepcopy(env)
        nob["dr_details"][0]["r3_assumption"]["assumption_class"] = "no_need_basis_or_material_risk"
        self.assertIn("R3_ASSUMPTION_NO_NEED_BASIS", codes(g2(nob)))
        bad = copy.deepcopy(env)
        bad["dr_details"][0]["r3_assumption"].update(material=True, material_basis=[])
        self.assertIn("R3_ASSUMPTION_MISSING", codes(g2(bad)))


class RelationsR07(unittest.TestCase):
    def test_states_and_deep_review_selection(self):
        env = stage2()
        env["requirements"][0]["relations"][1] = {"need_id": "UR02", "strength": None}
        env["requirements"][1]["relations"] = [{"need_id": "UR02", "strength": 5}]  # DR02 x UR01 never assessed
        audit = r3_audit.build(stage1(), env, EV)
        st = {(r["dr_id"], r["ur_id"]): r["assessment_state"] for r in audit["relation_rationales"]}
        self.assertEqual(st, {("DR01", "UR01"): "assessed", ("DR01", "UR02"): "insufficient_evidence",
                              ("DR02", "UR01"): "not_assessed", ("DR02", "UR02"): "assessed"})
        env = stage2(evidence_links=stage2()["evidence_links"] + [link("DR02", "E5", "counterevidence")],
                     targeted_revision={"revision_log": [{"subject": "DR01|UR02", "applied": True, "note": ""}]})
        env["requirements"][1]["evidence_ids"].append("E1")          # DR02 shares E1 with UR01 but r = 0
        sel = r3_audit.deep_review_selection_with_needs(env, NEEDS, {})
        self.assertEqual(sel, {"DR01|UR01": ["r=9"], "DR01|UR02": ["disputed"],
                               "DR02|UR01": ["counterevidence", "suspicious_zero"],
                               "DR02|UR02": ["counterevidence"]})
        sel = r3_audit.deep_review_selection_with_needs(env, NEEDS, {"r3_candidate_params": {
            "deep_review_strengths": [7], "suspicious_zero_shared_evidence": False}})
        self.assertNotIn("DR01|UR01", sel)
        self.assertEqual(sel["DR02|UR01"], ["counterevidence"])

    def test_checklist_lists_priority_cells_only_in_r3(self):
        env = stage2(r3_deep_review={"DR02|UR01": ["suspicious_zero"], "DR01|UR01": ["r=9"]})
        items = {i["item_id"]: i for i in checklist_items("G2", env)}
        self.assertEqual(items["DR02|UR01"]["deep_review"], ["suspicious_zero"])  # a zero cell joins the checklist
        self.assertEqual(items["DR01|UR01"]["deep_review"], ["r=9"])
        self.assertNotIn("deep_review", items["DR02|UR02"])
        plain = {k: v for k, v in stage2().items()}
        self.assertEqual([i["item_id"] for i in checklist_items("G2", plain)],
                         ["DR01", "DR01|UR01", "DR02", "DR02|UR02"])  # outside R3: unchanged


class ConflictsR08(unittest.TestCase):
    def conflict(self, **over):
        c = {"requirement_a": "DR01", "requirement_b": "DR02", "context": "夜間", "relation_type": "conflict",
             "severity": "medium", "severity_rationale": "偏好相抵", "evidence_ids": ["E1"], "counterevidence_ids": [],
             "mitigation": None, "alternatives": "模式切換", "residual_risk": None}
        c.update(over)
        return c

    def test_record_grade_floor_and_blocking(self):
        neg = stage2(roof=[{"requirement_a": "DR01", "requirement_b": "DR02", "correlation": "weak_negative"}])
        self.assertIn("R3_CONFLICT_RECORD_MISSING", codes(g2(neg)))
        ok = dict(neg, dr_conflicts=[self.conflict()])
        self.assertEqual(codes(g2(ok)), [])
        self.assertIn("R3_CONFLICT_MEDIUM_NO_PLAN", codes(g2(dict(neg, dr_conflicts=[self.conflict(alternatives=None)]))))
        self.assertEqual(by_code(g2(dict(neg, dr_conflicts=[self.conflict(severity="low")])), "R3_CONFLICT_LOW")[0][1],
                         "info")
        # a weak negative roof is not a low risk: untreated conflict on a privacy-tagged DR is at least high
        tagged = dict(neg, dr_conflicts=[self.conflict(severity="low")],
                      mandatory_review_tags=[{"requirement_id": "DR02", "category": "privacy", "note": None}])
        self.assertIn("R3_CONFLICT_SEVERITY_FLOOR", codes(g2(tagged)))
        hi = dict(tagged, dr_conflicts=[self.conflict(severity="high", severity_rationale="未處置的隱私風險")])
        f = by_code(g2(hi), "R3_CONFLICT_HIGH")
        self.assertEqual(f[0][1], "escalate")
        self.assertIn("R3_CONFLICT_HIGH", r3_audit.NON_WAIVABLE)
        screened = stage2(roof_screening=[{"pair": "DR01~DR02", "screen": "high_risk", "note": "x"}],
                          dr_conflicts=[self.conflict()])
        self.assertIn("R3_CONFLICT_SEVERITY_FLOOR", codes(g2(screened)))
        bad = stage2(dr_conflicts=[self.conflict(relation_type="dependency")])  # severity on a dependency
        self.assertIn("R3_CONFLICT_INVALID", codes(g2(bad)))
        imp = stage2(negative_impacts=[{"requirement_id": "DR01", "need_id": "UR09", "affected": "x", "risk": "y",
                                        "evidence_ids": [], "handling_proposal": None}])
        self.assertIn("R3_NEGATIVE_IMPACT_NEED", codes(g2(imp)))

    def test_audit_keeps_the_roof_sign_and_the_grade_apart(self):
        env = stage2(roof=[{"requirement_a": "DR01", "requirement_b": "DR02", "correlation": "weak_negative"}],
                     dr_conflicts=[self.conflict(severity="high", severity_rationale="核心任務互斥")])
        row = r3_audit.build(stage1(), env, EV)["conflicts"][0]
        self.assertEqual((row["roof_correlation"], row["severity"]), ("weak_negative", "high"))


class AuditRecordAndParameters(unittest.TestCase):
    def test_sections_validate_against_the_x05_draft(self):
        env1 = stage1()
        env2 = stage2(negative_impacts=[{"requirement_id": "DR01", "need_id": "UR02", "affected": "UR02",
                                         "risk": "設定過多造成負擔", "evidence_ids": ["E3"], "handling_proposal": None}],
                      dr_conflicts=[{"requirement_a": "DR01", "requirement_b": "DR02", "context": None,
                                     "relation_type": "dependency", "severity": None, "severity_rationale": None,
                                     "evidence_ids": [], "counterevidence_ids": [], "mitigation": None,
                                     "alternatives": None, "residual_risk": None}])
        audit = r3_audit.build(env1, env2, EV)
        self.assertEqual(r3_audit.section_errors(audit), [])
        self.assertEqual(len(audit["relation_rationales"]), 4)
        self.assertEqual(audit["negative_ur_dr_impacts"][0]["need_id"], "UR02")
        self.assertEqual(audit["ur_evidence_counts"][0]["indirect_participant_ids"], ["P02"])

    def test_parameters_are_checked_and_formal_waits_for_freezing(self):
        self.assertEqual(r3_audit.param_problems({"deep_review_strengths": [7, 9]}), [])
        self.assertTrue(r3_audit.param_problems({"unknown": 1}))
        self.assertTrue(r3_audit.param_problems({"core_undetermined_blocks": 1}))   # bool, not int
        self.assertTrue(r3_audit.param_problems({"deep_review_strengths": [4]}))
        self.assertTrue(any("r3_candidate_params" in p for p in rules_r3.config_problems(
            r3cfg(r3_candidate_params={"unknown": True}))))
        from unittest import mock  # RD-R3-RULESET-FREEZE-20261209: shipped status is frozen; the refusal is unchanged
        self.assertEqual(r3_audit.RULESET_STATUS, "frozen")
        with mock.patch.object(r3_audit, "RULESET_STATUS", "candidate_pending_RG"):
            formal = rules_r3.config_problems(r3cfg(evaluation_mode="FORMAL"))
        self.assertTrue(any("candidate rules" in p and "FORMAL" in p for p in formal))
        self.assertFalse(any("candidate rules" in p for p in rules_r3.config_problems(r3cfg(evaluation_mode="FORMAL"))))
        self.assertEqual(rules_r3.config_problems({"r3_candidate_params": {}}),
                         ["r3_candidate_params belongs to rule_revision R3"])
        rec = r3_audit.ruleset_record(r3cfg(r3_candidate_params={"deep_review_strengths": [9]}))
        self.assertEqual((rec["status"], rec["overridden"]), (r3_audit.RULESET_STATUS, ["deep_review_strengths"]))


class ContractAndPrompt(unittest.TestCase):
    def test_r3_fields_only_in_r3_packets(self):
        def keys(task, rules):
            sch = llm_output_schema(task, rules)
            s = json.dumps(sch, ensure_ascii=False)
            out = {k: (k in s) for k in ("evidence_links", "core_need", "r3_assumption", "dr_conflicts",
                                         "\"improvement\"")}
            props = sch["properties"]
            enums = []
            if "candidate_needs" in props:
                enums = props["candidate_needs"]["items"]["properties"]["disposition"]["enum"]
            if "coverage" in props:
                enums = props["coverage"]["items"]["properties"]["aspect_coverage"]["items"]["properties"]["status"]["enum"]
            out["out_of_scope"] = "out_of_scope" in enums
            return out
        for task in ("structure_needs", "revise_needs"):
            self.assertEqual({k for k, v in keys(task, R3_RULES).items() if v},
                             {"evidence_links", "core_need", "out_of_scope"})
        for task in ("translate_qfd", "revise_requirements"):
            self.assertEqual({k for k, v in keys(task, R3_RULES).items() if v},
                             {"evidence_links", "r3_assumption", "dr_conflicts", "\"improvement\"", "out_of_scope"})
        for task in ("structure_needs", "translate_qfd"):
            self.assertFalse(any(keys(task, OLD_RULES).values()), task)  # other runs' packets are unchanged
        s = llm_output_schema("translate_qfd", R3_RULES)
        self.assertIn("need_id", s["properties"]["negative_impacts"]["items"]["required"])
        for agent in ("single_llm", "qfd_translator"):
            text, ver = compose_prompt(agent, "translate_qfd", R3_RULES)
            self.assertIn("R3 stage 2 (R01, R05-R08)", text)
            self.assertIn("+r3", ver)
            text, ver = compose_prompt(agent, "translate_qfd", OLD_RULES)
            self.assertNotIn("R3 stage 2", text)
            self.assertNotIn("+r3", ver)
        a, _ = compose_prompt("single_llm", "structure_needs", R3_RULES)
        b, _ = compose_prompt("need_structurer", "structure_needs", R3_RULES)
        r3a, r3b = a[a.index("# R3 common analysis rules"):], b[b.index("# R3 common analysis rules"):]
        self.assertEqual(r3a.split("\n\n# ")[0], r3b.split("\n\n# ")[0])  # the same R3 text for A and B1


def participants(files):
    """Pilot-case evidence carries no participant IDs (only intake bundles do): counts stay unknown, never guessed."""
    for n in files["structured_needs.json"]:
        n["importance"] = None


def tag_dr02(task, out):
    """A safety tag on DR02 and an assumption only a prototype can validate: material by R05-MATERIAL-TAG."""
    if task == "translate_qfd":
        out["mandatory_review_tags"] = [{"requirement_id": "DR02", "category": "safety", "note": "synthetic"}]
        a = next(d for d in out["dr_details"] if d["requirement_id"] == "DR02")["r3_assumption"]
        a.update(assumption_class="assumption_to_validate", validation_direction="原型", responsible_role="設計團隊",
                 timing="原型階段")


def misplaced_role(task, out):
    """UR02 lists E002 as support but calls it counterevidence."""
    if task == "structure_needs":
        for x in out["evidence_links"]:
            if x["target_id"] == "UR02":
                x["role"] = "counterevidence"


class Flows(TmpCase):
    def folder(self):
        return self.variant(SYN[0], "syn_r3b5", participants)

    def pump_b1(self, run, folder, edit=None, rounds=30):
        st = None
        for _ in range(rounds):
            st = run.advance()
            if st["status"] != "awaiting_agent":
                return st
            for t in st["pending_tasks"]:
                pk = read_json(t["packet_path"])
                submit_output(pk, json.dumps(answer(folder, pk, edit=edit), ensure_ascii=False), encoding="utf-8")
        return run.state()

    def run_a(self, folder, edit=None):
        from smpf_mas.baseline import BaselineRun
        run = BaselineRun.create(load_case(folder), ClaudeCodeTaskBackend(), r3cfg(), self.runs)
        res = None
        for _ in range(20):
            res = run.advance()
            if res["status"] == "waiting_user_rating":
                fill_consensus(run, seed=950)
                continue
            if res["status"] != "awaiting_agent":
                break
            for t in res["pending_agent_tasks"]:
                pk = read_json(t["packet_path"])
                submit_output(pk, json.dumps(answer(folder, pk, edit=edit), ensure_ascii=False), encoding="utf-8")
        return run, res

    @staticmethod
    def events(run):
        return [json.loads(x) for x in (run.run_dir / "execution_log.jsonl").read_text(encoding="utf-8").splitlines()]

    def a_codes(self, run):
        chk = [e for e in self.events(run) if e["event_type"] == "r3_shared_check"]
        return sorted({(f["code"], f["subject"]) for f in chk[-1]["details"]["findings"] if f["severity"] != "info"})

    @staticmethod
    def b1_codes(report):
        return sorted({(i["code"], i["subject"]) for i in report["issues"]
                       if i["code"].startswith("R3_") and i["severity"] != "info"})

    def test_b1_and_a_run_the_same_checks_and_reach_the_audit(self):
        folder = self.folder()
        case, run = self.mas(folder, config=r3cfg(), backend=ClaudeCodeTaskBackend())
        st = self.pump_b1(run, folder)
        while st["status"] == "awaiting_human":  # G1 classification reviews of the synthetic case
            review_until_blocked(run, case, max_rounds=5)
            st = self.pump_b1(run, folder)
        self.assertEqual((st["status"], st["phase"]), ("waiting_user_rating", "G2"))
        g1 = run.ctx.memory.get("human", case.case_id, "gate/G1/report")
        rules = g1["summary"]["r3_candidate_rules"]
        self.assertEqual((rules["ruleset_id"], rules["status"]), (r3_audit.RULESET_ID, r3_audit.RULESET_STATUS))
        self.assertEqual(self.b1_codes(g1), [])
        self.assertTrue(any(e["event_type"] == "r3_candidate_rules" for e in self.events(run)))
        packets = [read_json(p / "task.json") for p in (run.run_dir / "agent_tasks").iterdir()]
        qfd = next(p for p in packets if p["task"] == "translate_qfd")
        self.assertIn("+R3", qfd["handbook_rules"])
        self.assertIn("+r3", qfd["prompt_version"])
        self.assertEqual({x["is_core"] for x in qfd["inputs"]["r3"]["core_needs"]}, {False})
        fill_consensus(run, seed=809)
        st = self.pump_b1(run, folder)
        while st["status"] == "awaiting_human":
            review_until_blocked(run, case, max_rounds=5)
            st = self.pump_b1(run, folder)
        self.assertEqual((st["status"], st["phase"]), ("waiting_user_rating", "stage3"))
        g2r = run.ctx.memory.get("human", case.case_id, "gate/G2/report")
        self.assertEqual(self.b1_codes(g2r), [])
        self.assertEqual(sorted(g2r["summary"]["r3_deep_review"]), ["DR01|UR01", "DR02|UR02", "DR03|UR03"])
        out = io.StringIO()
        from smpf_mas.cli import main
        with contextlib.redirect_stdout(out):
            self.assertEqual(main(["r3-audit", str(run.run_dir)]), 0)
        res = json.loads(out.getvalue())
        self.assertEqual(res["schema_errors"], [])
        audit = res["r3_audit"]
        counts = {c["ur_id"]: c for c in audit["ur_evidence_counts"]}
        self.assertEqual((counts["UR02"]["direct_count"], counts["UR02"]["direct_participant_ids"]), (0, []))
        self.assertIn("未知來源", counts["UR02"]["unknown_source_note"])
        self.assertTrue(any(i["code"] == "R3_PARTICIPANT_UNKNOWN" and i["severity"] == "info" for i in g1["issues"]))
        self.assertEqual(len(audit["relation_rationales"]), 9)
        self.assertEqual({r["assessment_state"] for r in audit["relation_rationales"]}, {"assessed"})
        deep = {f"{r['dr_id']}|{r['ur_id']}": r["deep_review_status"] for r in audit["relation_rationales"]}
        self.assertEqual(deep["DR01|UR02"], "basic_check")
        self.assertIn(deep["DR01|UR01"], ("deep_reviewed", "not_reviewed"))
        self.assertEqual(len(audit["design_assumptions"]), 3)
        # A: the same R3 functions as its shared validation; a correct answer passes them and A goes on to wait
        run_a, res_a = self.run_a(folder)
        self.assertEqual(res_a["status"], "completed", res_a)
        self.assertEqual({e["status"] for e in self.events(run_a) if e["event_type"] == "r3_shared_check"}, {"ok"})

    def test_same_defect_same_codes_in_a_and_b1(self):
        folder = self.folder()
        # stage 1: a support item labelled counterevidence
        case, run = self.mas(folder, config=r3cfg(), backend=ClaudeCodeTaskBackend())
        g1 = None
        for _ in range(6):  # context analysis, then the needs, then the first G1 check
            self.pump_b1(run, folder, edit=misplaced_role, rounds=1)
            g1 = run.ctx.memory.get("human", case.case_id, "gate/G1/report")
            if g1:
                break
        run_a, res = self.run_a(folder, edit=misplaced_role)
        # engine 0.18.0 (B6): A revises itself; an unchanged answer stagnates (D04 T02) and A stops, legal results kept
        self.assertEqual((res["status"], res["stop"]["stage"], res["stop"]["reason"]),
                         ("stopped", "stage1", "d04_stagnation"))
        self.assertEqual(self.b1_codes(g1), self.a_codes(run_a))
        self.assertIn(("R3_SUPPORT_ROLE_MISMATCH", "UR02"), self.a_codes(run_a))
        issue = next(i for i in g1["issues"] if i["code"] == "R3_SUPPORT_ROLE_MISMATCH")
        self.assertEqual((issue["severity"], issue["waivable"]), ("return", False))
        # stage 2: a material assumption on a safety-tagged DR
        case, run = self.mas(folder, config=r3cfg(), backend=ClaudeCodeTaskBackend())
        st = self.pump_b1(run, folder, edit=tag_dr02)
        while st["status"] == "awaiting_human" and run.requests()[0]["gate_id"] == "G1":
            review_until_blocked(run, case, max_rounds=5)
            st = self.pump_b1(run, folder, edit=tag_dr02)
        fill_consensus(run, seed=809)
        st = self.pump_b1(run, folder, edit=tag_dr02)
        self.assertEqual(st["status"], "awaiting_human")   # returned to the translator twice, then a person
        req = run.requests()[0]
        self.assertEqual(req["gate_id"], "G2")
        mat = next(i for i in req["issues"] if i["code"] == "R3_ASSUMPTION_MATERIAL_UNRESOLVED")
        self.assertFalse(mat["waivable"])                  # confirming is not resolving; never accepted away
        g2r = run.ctx.memory.get("human", case.case_id, "gate/G2/report")
        run_a, res = self.run_a(folder, edit=tag_dr02)
        self.assertEqual((res["status"], res["stop"]["stage"], res["stop"]["reason"]),
                         ("stopped", "stage2", "d04_stagnation"))
        self.assertEqual(res["legal_stages"], ["stage1"])
        self.assertEqual(self.b1_codes(g2r), self.a_codes(run_a))
        self.assertEqual(self.a_codes(run_a), [("R3_ASSUMPTION_MATERIAL_UNRESOLVED", "DR02")])


if __name__ == "__main__":
    unittest.main()
