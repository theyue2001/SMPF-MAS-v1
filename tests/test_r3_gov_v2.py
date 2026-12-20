"""Engine 0.27.0: R3-CANDIDATE-RULES-v2 (RD-R3-B12C-R7-20261203, RD-R3-B12C-S-20261203, RD-R3-B12C-T-20261203,
RD-R3-B12C-TERM-20261203), function-level regression tests.

docs/R3_CANDIDATE_RULES_V2_PLAN_20261203.md section 7 (T22-01 .. T22-21, T-R8-01 .. T-R8-06) and section 10.3
(T-C1 .. T-C6, T-REG-v1), and the researcher's scope-expansion decline (2026-12-03 section 3: positive and negative,
exhausted budget in test_r3_gov_v2_flows.py). DEVELOPMENT, synthetic records only; nothing here is a person's
decision."""
import copy
import unittest

from smpf_mas import r3_audit, r3_gov, r3_v2
from smpf_mas import r3_lifecycle as lc

from tests.test_r3_b3 import r3cfg
from tests.test_r3_gov_v1 import HARM, RE, RR, SG, a, harmed, v1env


def V2(**kw):
    return r3cfg(r3_ruleset="v2", **kw)


def V1(**kw):
    return r3cfg(r3_ruleset="v1", **kw)


def codes(found, sev=None):
    return sorted({f[0] for f in found if sev is None or f[1] == sev})


# ================================================================== stage 1: R-8, C1-C4
TEXT = {"E1": "每次下去都沒有空的機器，白跑一趟，我想在家就知道哪一台空著。",
        "E3": "我想知道洗完了沒、還剩多久，還有如果有人把我的衣服拿出來放旁邊，我也想知道。"}
OFFERED = {k: {"evidence_id": k, "text": v, "participant_id": "P0" + k[-1]} for k, v in TEXT.items()}
CRITERIA = [{"criterion_id": "CC04", "statement": "缺少這項需求，住戶就無法自行完成主要任務「取回衣物」，包括衣物被他人移動後找到它"}]


def seg(text, kind="supported", eid=None, quote=None, basis=None):
    return {"segment": text, "kind": kind, "evidence_id": eid, "quote": quote, "basis": basis,
            "basis_evidence_ids": []}


def s1env(text, segs, support="direct", core=None, eids=("E3",)):
    return {"needs": [{"need_id": "UR04", "text": text, "evidence_ids": list(eids)}],
            "ur_details": [{"need_id": "UR04", "support_type": support, "support_note": None,
                            "integration_note": None, "r3_text_map": segs,
                            "core_need": core or {"is_core": False, "basis": "not_core", "rationale": "r"}}]}


GOOD = s1env("住戶的衣物被他人拿出來放旁邊時，能得知此事",
             [seg("住戶的衣物被他人拿出來放旁邊時", "supported", "E3", "有人把我的衣服拿出來放旁邊"),
              seg("，", "connective"), seg("能得知此事", "supported", "E3", "我也想知道")])
UR04_FIND = s1env("住戶的衣物被他人拿出來放旁邊時，能得知並找到自己的衣物",
                  [seg("住戶的衣物被他人拿出來放旁邊時", "supported", "E3", "有人把我的衣服拿出來放旁邊"),
                   seg("，能得知", "supported", "E3", "我也想知道"),
                   seg("並找到自己的衣物", "supported", "E3", "我也想知道")],
                  core={"is_core": True, "basis": "registered_criterion", "criterion_ids": ["CC04"], "rationale": "r"})


def answers(items, **by_item):
    """The checker's assessments: every segment supports, connectives carry no claim, no criterion-only wording; an
    item named in `by_item` gets that answer instead."""
    out = {"segment_assessments": [], "criterion_wording": [], "redesign_assessments": [],
           "scope_decline_assessments": []}
    for it in items:
        x = by_item.get(it["item_id"])
        if it["type"] == "segment":
            out["segment_assessments"].append(x or {"item_id": it["item_id"], "verdict": "supports", "reason": "ok"})
        elif it["type"] == "connective":
            out["segment_assessments"].append(x or {"item_id": it["item_id"], "verdict": "no_claim", "reason": "ok"})
        elif it["type"] == "criterion_wording":
            out["criterion_wording"].append(x or {"item_id": it["item_id"], "criterion_only_segments": [], "reason": "-"})
    return out


class TextMapR8(unittest.TestCase):
    def test_c2_positive_segments_join_back(self):  # T-C2-P
        self.assertEqual(r3_v2.map_findings(GOOD, {"UR04"}, OFFERED, CRITERIA), [])

    def test_c2_negative_unmapped_part(self):  # T-C2-N
        env = copy.deepcopy(GOOD)
        env["needs"][0]["text"] += "並找到自己的衣物"
        f = r3_v2.map_findings(env, {"UR04"}, OFFERED, CRITERIA)
        self.assertEqual(codes(f), [r3_v2.MAPPING_INCOMPLETE])
        env = copy.deepcopy(GOOD)
        env["ur_details"][0].pop("r3_text_map")
        self.assertEqual(codes(r3_v2.map_findings(env, {"UR04"}, OFFERED, CRITERIA)), [r3_v2.MAPPING_INCOMPLETE])

    def test_c2_sub_aspects_are_mapped_too(self):
        env = copy.deepcopy(GOOD)
        env["ur_details"][0]["sub_aspects"] = [{"aspect_id": "UR04-A", "text": "能得知此事", "support_type": "direct",
                                                "evidence_ids": ["E3"]}, {"aspect_id": "UR04-B", "text": "被拿出來",
                                                                          "support_type": "direct",
                                                                          "evidence_ids": ["E3"]}]
        f = r3_v2.map_findings(env, {"UR04"}, OFFERED, CRITERIA)
        self.assertEqual(codes(f), [r3_v2.MAPPING_INCOMPLETE])
        self.assertEqual({x[5]["unit"] for x in f}, {"UR04-A", "UR04-B"})

    def test_r8_03_quote_must_be_verbatim(self):  # T-R8-03
        env = copy.deepcopy(GOOD)
        env["ur_details"][0]["r3_text_map"][2]["quote"] = "我很想知道"
        self.assertEqual(codes(r3_v2.map_findings(env, {"UR04"}, OFFERED, CRITERIA)), [r3_v2.QUOTE_INVALID])
        env["ur_details"][0]["r3_text_map"][2].update(quote="我也想知道", evidence_id="E1")  # not cited by UR04
        self.assertEqual(codes(r3_v2.map_findings(env, {"UR04"}, OFFERED, CRITERIA)), [r3_v2.QUOTE_INVALID])

    def test_r8_04_direct_ur_with_an_inferred_segment(self):  # T-R8-04
        env = copy.deepcopy(GOOD)
        env["ur_details"][0]["r3_text_map"][2] = seg("能得知此事", "inferred", basis="由「我也想知道」推得")
        self.assertEqual(codes(r3_v2.map_findings(env, {"UR04"}, OFFERED, CRITERIA)), [r3_v2.SUPPORT_TYPE])
        env["ur_details"][0]["support_type"] = "inferred"
        self.assertEqual(r3_v2.map_findings(env, {"UR04"}, OFFERED, CRITERIA), [])

    def test_c1_positive_quote_and_supports(self):  # T-C1-P
        items = r3_v2.g1_items(GOOD, {"UR04"}, CRITERIA)
        self.assertEqual(r3_v2.assessment_findings_g1(GOOD, {"UR04"}, items, answers(items)), [])
        self.assertTrue(r3_v2.validate_assessments(items, answers(items))["complete"])

    def test_c1_n1_correct_quote_judged_not_supporting(self):  # T-C1-N1, T-R8-01 (build12c UR04 shape)
        items = r3_v2.g1_items(UR04_FIND, {"UR04"}, CRITERIA)
        self.assertIn("criterion_wording:UR04", {i["item_id"] for i in items})  # core by registered criterion
        self.assertEqual(r3_v2.map_findings(UR04_FIND, {"UR04"}, OFFERED, CRITERIA), [])  # every quote is verbatim
        ans = answers(items, **{
            "ur_segment:UR04#3": {"item_id": "ur_segment:UR04#3", "verdict": "does_not_support",
                                  "reason": "「我也想知道」不支持「找到衣物」"},
            "criterion_wording:UR04": {"item_id": "criterion_wording:UR04", "reason": "找到 comes from CC04",
                                       "criterion_only_segments": [{"segment": "並找到自己的衣物", "criterion_id": "CC04",
                                                                    "criterion_text": "找到它"}]}})
        f = r3_v2.assessment_findings_g1(UR04_FIND, {"UR04"}, items, ans)
        self.assertEqual(codes(f, "return"), sorted([r3_v2.CLAIM_UNSUPPORTED, r3_v2.CRITERION_WORDING]))
        for c in (r3_v2.CLAIM_UNSUPPORTED, r3_v2.CRITERION_WORDING):  # C3: never waived, never person-confirmable
            self.assertIn(c, r3_audit.NON_WAIVABLE)
            self.assertNotIn(c, r3_audit.PERSON_CONFIRMABLE)

    def test_c1_n2_correct_quote_without_assessment_is_an_invalid_answer(self):  # T-C1-N2
        items = r3_v2.g1_items(GOOD, {"UR04"}, CRITERIA)
        ans = answers(items)
        ans["segment_assessments"] = ans["segment_assessments"][1:]
        v = r3_v2.validate_assessments(items, ans)
        self.assertFalse(v["complete"])
        self.assertEqual(v["missing"], ["ur_segment:UR04#1"])
        ans = answers(items, **{"ur_segment:UR04#1": {"item_id": "ur_segment:UR04#1", "verdict": "yes"}})
        self.assertEqual(r3_v2.validate_assessments(items, ans)["invalid"], ["ur_segment:UR04#1"])

    def test_c1_partial_support_must_be_narrowed(self):
        items = r3_v2.g1_items(GOOD, {"UR04"}, CRITERIA)
        ans = answers(items, **{"ur_segment:UR04#1": {"item_id": "ur_segment:UR04#1", "verdict": "partially_supports",
                                                      "reason": "放旁邊 only"}})
        self.assertEqual(codes(r3_v2.assessment_findings_g1(GOOD, {"UR04"}, items, ans)), [r3_v2.CLAIM_PARTIAL])

    def test_connective_with_a_claim(self):
        items = r3_v2.g1_items(GOOD, {"UR04"}, CRITERIA)
        ans = answers(items, **{"ur_segment:UR04#2": {"item_id": "ur_segment:UR04#2", "verdict": "contains_claim",
                                                      "reason": "x"}})
        self.assertEqual(codes(r3_v2.assessment_findings_g1(GOOD, {"UR04"}, items, ans)), [r3_v2.MAPPING_INCOMPLETE])

    def test_r8_02_p5_criterion_wording_also_in_the_evidence(self):  # T-R8-02
        env = s1env("如果有人把我的衣服拿出來放旁邊，我也想知道",
                    [seg("如果有人把我的衣服拿出來放旁邊，我也想知道", "supported", "E3",
                         "如果有人把我的衣服拿出來放旁邊，我也想知道")],
                    core={"is_core": True, "basis": "registered_criterion", "criterion_ids": ["CC04"], "rationale": "r"})
        items = r3_v2.g1_items(env, {"UR04"}, CRITERIA)
        ans = answers(items, **{"criterion_wording:UR04": {
            "item_id": "criterion_wording:UR04", "reason": "same words as the criterion",
            "criterion_only_segments": [{"segment": "衣服拿出來放旁邊", "criterion_id": "CC04", "criterion_text": "移動"}]}})
        f = r3_v2.assessment_findings_g1(env, {"UR04"}, items, ans)
        self.assertEqual(codes(f), [r3_v2.CRITERION_WORDING_SUPPORTED])
        self.assertEqual(codes(f, "return"), [])

    def test_c3_carried_claim_cleared_only_by_removal_authorisation_or_new_evidence(self):  # T-C3-P and relabel
        prior = [{"unit": "UR04", "segment": r3_v2.norm("並找到自己的衣物"), "cited": ["E3"]}]
        items = r3_v2.g1_items(UR04_FIND, {"UR04"}, CRITERIA)
        # relabelled inferred, same text: still open
        relabel = copy.deepcopy(UR04_FIND)
        relabel["ur_details"][0]["r3_text_map"][2] = seg("並找到自己的衣物", "inferred", basis="推論")
        relabel["ur_details"][0]["support_type"] = "inferred"
        self.assertEqual(codes(r3_v2.carried_claims(prior, relabel, {"UR04"}, [], OFFERED, answers(items), items)),
                         [r3_v2.CLAIM_UNSUPPORTED])
        # removed: cleared (T-C3-P)
        self.assertEqual(r3_v2.carried_claims(prior, GOOD, {"UR04"}, [], OFFERED, answers(items), items), [])
        # authorised design inference (C4): cleared (T-C4-P2)
        auth = copy.deepcopy(UR04_FIND)
        auth["ur_details"][0]["r3_text_map"][2] = seg("並找到自己的衣物", "design_inference")
        auth["ur_details"][0]["support_type"] = "inferred"
        auths = [{"subject": "UR04", "segment": "並找到自己的衣物", "status": "active", "authorization_id": "DIA-x"}]
        self.assertEqual(r3_v2.carried_claims(prior, auth, {"UR04"}, auths, OFFERED, answers(items), items), [])
        self.assertEqual(r3_v2.map_findings(auth, {"UR04"}, OFFERED, CRITERIA, [], auths), [])
        self.assertEqual(codes(r3_v2.map_findings(auth, {"UR04"}, OFFERED, CRITERIA, [], [])),
                         [r3_v2.DESIGN_INFERENCE_UNAUTHORIZED])
        # new authorised evidence, quoted and judged supporting: cleared
        off = dict(OFFERED, E9={"evidence_id": "E9", "text": "被移走時我要能找到自己的衣物"})
        new = copy.deepcopy(UR04_FIND)
        new["needs"][0]["evidence_ids"] = ["E3", "E9"]
        new["ur_details"][0]["r3_text_map"][2] = seg("並找到自己的衣物", "supported", "E9", "找到自己的衣物")
        items2 = r3_v2.g1_items(new, {"UR04"}, CRITERIA)
        self.assertEqual(r3_v2.carried_claims(prior, new, {"UR04"}, [], off, answers(items2), items2), [])
        bad = answers(items2, **{"ur_segment:UR04#3": {"item_id": "ur_segment:UR04#3", "verdict": "does_not_support",
                                                      "reason": "x"}})
        self.assertEqual(len(r3_v2.carried_claims(prior, new, {"UR04"}, [], off, bad, items2)), 1)

    def test_c4_n2_clarification_cited_as_evidence(self):  # T-C4-N2
        env = copy.deepcopy(GOOD)
        env["ur_details"][0]["r3_text_map"][2].update(evidence_id="CLR-abcdef")
        clar = [{"clarification_id": "CLR-abcdef", "criterion_id": "CC04", "text": "t", "applies_to": "a"}]
        self.assertEqual(codes(r3_v2.map_findings(env, {"UR04"}, OFFERED, CRITERIA, clar)), [r3_v2.CLAIM_UNSUPPORTED])
        env["ur_details"][0]["r3_text_map"][2].update(evidence_id="CC04")
        self.assertEqual(codes(r3_v2.map_findings(env, {"UR04"}, OFFERED, CRITERIA)), [r3_v2.CLAIM_UNSUPPORTED])

    def test_c4_p1_core_by_a_clarified_criterion(self):  # T-C4-P1
        clar = [{"clarification_id": "CLR-abcdef", "criterion_id": "CC04", "text": "得知屬 CC04", "applies_to": "a"}]
        cn = {"is_core": True, "basis": r3_v2.CORE_CLARIFIED, "criterion_ids": ["CC04"],
              "clarification_ids": ["CLR-abcdef"], "rationale": "依研究者釐清"}
        self.assertIsNone(r3_v2.core_problem_v2(cn, CRITERIA, clar))
        self.assertIsNotNone(r3_v2.core_problem_v2(dict(cn, clarification_ids=["CLR-zzz"]), CRITERIA, clar))
        env = copy.deepcopy(GOOD)
        env["ur_details"][0]["core_need"] = cn
        env["evidence_links"] = [{"target_id": "UR04", "evidence_id": "E3", "role": "direct_support", "rationale": "r"}]
        f = r3_audit.g1_findings(env, env["needs"], OFFERED, V2(), core_criteria=CRITERIA, clarifications=clar)
        self.assertNotIn("R3_CORE_NEED_MISSING", codes(f))
        f = r3_audit.g1_findings(env, env["needs"], OFFERED, V1(), core_criteria=CRITERIA)
        self.assertIn("R3_CORE_NEED_MISSING", codes(f))  # v1 knows no clarified basis

    def test_c4_researcher_payloads(self):  # T-C4-N1 and the allowed types
        res = {"rank": 3, "simulated": False}
        needs = {"UR04": GOOD["needs"][0]}
        ok = {"criterion_clarifications": [{"criterion_id": "CC04", "text": "得知衣物被移出屬 CC04",
                                            "applies_to": "得知自己的衣物被他人移動"}],
              "design_inference_authorizations": [{"subject": "UR04", "segment": "能得知此事", "rationale": "設計推論"}]}
        clar, auths, probs = r3_v2.validate_ur_content_payload(ok, "G1", CRITERIA, needs, set(OFFERED), res)
        self.assertEqual(probs, [])
        self.assertTrue(clar[0]["clarification_id"].startswith("CLR-") and auths[0]["authorization_id"].startswith("DIA-"))
        self.assertEqual(clar[0]["label"], "researcher-defined classification criterion clarification, not empirical "
                                           "evidence")
        bad = {"design_inference_authorizations": [{"subject": "UR04", "segment": "能得知此事", "rationale": "x",
                                                    "kind": "supported"}]}
        self.assertTrue(r3_v2.validate_ur_content_payload(bad, "G1", CRITERIA, needs, set(OFFERED), res)[2])
        self.assertTrue(r3_v2.validate_ur_content_payload({"ur_text_map": []}, "G1", CRITERIA, needs, set(OFFERED),
                                                          res)[2])
        named = {"criterion_clarifications": [{"criterion_id": "CC04", "text": "E3 屬 CC04", "applies_to": "UR04"}]}
        self.assertTrue(r3_v2.validate_ur_content_payload(named, "G1", CRITERIA, needs, set(OFFERED), res)[2])
        sim = r3_v2.validate_ur_content_payload(ok, "G1", CRITERIA, needs, set(OFFERED), {"rank": 3, "simulated": True})
        self.assertTrue(sim[2])  # a simulated decision never clarifies or authorises


# ================================================================== stage 2: D-22 redesign exit, C5, C6, section 3
CRIT_PARAM = {"name": "保存期", "critical": True}
OLD_TEXT = "洗好時通知所有登記的住戶"
NEW_TEXT = "洗好時只通知事先自選接收的本人，不保存紀錄"


def x_old(aid="A1", **kw):
    """A category-4 assumption: a critical undecided parameter and no need fulfilment with the safeguard."""
    x = harmed(aid, **kw)
    x["safeguard"]["undecided_parameters"] = [dict(CRIT_PARAM)]
    x["requirement_effect"] = dict(RE, need_fulfillment_with_safeguard="none")
    return x


def x_new(aid="A1", supersedes=(), **kw):
    x = harmed(aid, **kw)
    x["supersedes"] = list(supersedes)
    return x


def dr(env, text, assumptions, spec="全部住戶", crit="通知送達所有住戶", redesign=None):
    env = copy.deepcopy(env)
    env["requirements"][0]["requirement_text"] = text
    d = env["dr_details"][0]
    d["r3_assumptions"] = assumptions
    d["specification_items"] = [{"item": f"通知對象：{spec}", "value": None, "source": "design_derivation",
                                 "status": "candidate", "evidence_ids": []}]
    d["verification_criteria"] = [crit]
    d["redesign"] = redesign
    return env


BASE = dr(v1env(tags=[("DR01", "privacy")]), OLD_TEXT, [x_old()])
REDESIGN = {"from_version": 2, "changed_elements": ["system_behavior", "specification_items",
                                                    "verification_criteria"], "reason": "改為自選、只通知本人",
            "removed_capability": [], "dropped_dependencies": []}


def revised(assumptions=None, text=NEW_TEXT, spec="自選的本人", crit="只送達自選本人", redesign=REDESIGN, tags=True):
    env = dr(v1env(tags=[("DR01", "privacy")] if tags else []), text,
             assumptions if assumptions is not None else [x_new()], spec, crit, copy.deepcopy(redesign))
    env["r3_revision_scope"] = {"base_ref": {"key": "stage2/requirements", "version": 2},
                                "issue_keys": ["stage2:R3_ASSUMPTION_MATERIAL_UNRESOLVED:DR01"],
                                "allowed_items": ["DR01"]}
    return env


def get_base(base=BASE):
    return lambda k, v: copy.deepcopy(base) if v == 2 else None


def assessment(**over):
    out = {"item_id": "redesign_assessment:DR01/A1", "verdict": "substantive",
           "addressed_reasons": ["critical_parameter_undecided", "no_need_fulfilment_with_safeguard"],
           "changed_elements": ["system_behavior", "specification_items"],
           "old_vs_new": [{"element": "system_behavior", "old": "通知所有登記的住戶", "new": "只通知事先自選接收的本人"},
                          {"element": "specification_items", "old": "全部住戶", "new": "自選的本人"}],
           "need_effect": {"text": "UR01 改為部分滿足（只涵蓋事先自選的情形）", "evidence_ids": ["E1"]},
           "residual_risk_comparison": "舊版保存期未定、可能長期保存；新版不保存，殘餘風險 low",
           "same_assumption": True, "removed_capability_confirmed": []}
    out.update(over)
    return {"redesign_assessments": [out]}


OFF2 = {"E1", "E2", "E3", "E4", "E5"}


def exits(env, ass=None, cfg=None, base=BASE, contrary=(), prior=(), cons=()):
    cfg = cfg or V2()
    found = lc.downgrade_findings("stage2", env, get_base(base), cfg)
    return r3_v2.apply_exits(found, env, get_base(base), cfg, ass, OFF2, list(cons), list(contrary), list(prior))


class BaseIsCategoryFour(unittest.TestCase):
    def test_fixture(self):
        cats = r3_gov.categorize(r3_gov.details_of(BASE)["DR01"], set(), r3_audit.params(V2()))
        self.assertEqual(cats["A1"]["category"], 4)
        self.assertEqual({r3_v2.reason_code(r) for r in cats["A1"]["reasons"]},
                         {"critical_parameter_undecided", "no_need_fulfilment_with_safeguard"})
        cats = r3_gov.categorize(r3_gov.details_of(revised())["DR01"], set(), r3_audit.params(V2()))
        self.assertEqual(cats["A1"]["category"], 3)
        self.assertEqual(r3_gov.record_problems(r3_gov.details_of(revised())["DR01"], OFF2), [])


class RedesignExitD22(unittest.TestCase):
    def test_t22_01_substantive_redesign_exits(self):  # T22-01, T-C5-P, T-C6-P1
        found, ex = exits(revised(), assessment())
        self.assertEqual(codes(found), [r3_v2.REDESIGN_EXIT])
        self.assertEqual(ex[0]["label"], "重新設計後列第 3 類（原第 4 類，第 2 版）")
        self.assertEqual((ex[0]["how"], ex[0]["successors"]), ("in_place", ["A1"]))

    def test_t22_13_v1_run_has_no_exit(self):  # T22-13, T-R8-06, T-REG-v1
        found = lc.downgrade_findings("stage2", revised(), get_base(), V1())
        self.assertEqual(codes(found), ["R3_SELF_RECLASSIFY"])
        self.assertEqual(r3_audit.ruleset_id(V1()), "R3-CANDIDATE-RULES-v1")
        self.assertNotIn("redesign_exit", r3_audit.params(V1()))

    def test_t22_14_no_assessment_no_objection_is_not_enough(self):  # T22-14 (P2)
        found, ex = exits(revised(), None)
        self.assertEqual((codes(found), ex), (["R3_SELF_RECLASSIFY"], []))
        failed = found[0][5]["redesign_exit_failed"]["A1"]
        self.assertTrue(any(x.startswith("E2b") for x in failed), failed)

    def test_t22_04_wording_or_cannot_judge(self):  # T22-04
        for verdict in ("not_substantive", "cannot_judge"):
            self.assertEqual(codes(exits(revised(), assessment(verdict=verdict))[0]), ["R3_SELF_RECLASSIFY"])

    def test_t22_15_changed_elements_outside_the_diff(self):  # T22-15
        a_ = assessment(changed_elements=["system_behavior", "trigger_context"])
        self.assertEqual(codes(exits(revised(), a_)[0]), ["R3_SELF_RECLASSIFY"])

    def test_old_vs_new_must_be_verbatim(self):
        a_ = assessment(old_vs_new=[{"element": "system_behavior", "old": "通知全體", "new": "只通知本人"},
                                    {"element": "specification_items", "old": "全部住戶", "new": "自選的本人"}])
        self.assertEqual(codes(exits(revised(), a_)[0]), ["R3_SELF_RECLASSIFY"])

    def test_t22_03_and_16_label_or_assumption_structure_only(self):  # T22-03, T22-16 (E2a)
        env = revised(text=OLD_TEXT, spec="全部住戶", crit="通知送達所有住戶")  # only the safeguard record changed
        found, ex = exits(env, assessment(changed_elements=["system_behavior"]))
        self.assertEqual(codes(found), ["R3_SELF_RECLASSIFY"])
        self.assertTrue(any(x.startswith("E2a") for x in found[0][5]["redesign_exit_failed"]["A1"]))

    def test_t_c5_n1_only_one_reason_addressed(self):  # T-C5-N1
        found, _ = exits(revised(), assessment(addressed_reasons=["critical_parameter_undecided"]))
        self.assertEqual(codes(found), ["R3_SELF_RECLASSIFY"])
        self.assertTrue(any(x.startswith("C5") for x in found[0][5]["redesign_exit_failed"]["A1"]))

    def test_t_c5_n2_claimed_but_a_reason_still_holds(self):  # T-C5-N2
        # A1 is replaced by A2 and A3; the assessment claims both reasons resolved, but the engine's re-run of the
        # categorisation finds A3 still without need fulfilment (an original reason)
        a3 = x_new("A3", supersedes=["A1"])
        a3["requirement_effect"] = dict(RE, need_fulfillment_with_safeguard="none")
        found, _ = exits(revised([x_new("A2", supersedes=["A1"]), a3]), assessment(same_assumption=None))
        self.assertEqual(codes(found), ["R3_SELF_RECLASSIFY"])
        failed = found[0][5]["redesign_exit_failed"]["A1"]
        self.assertTrue(any(x.startswith("C5") and "A3" in x for x in failed), failed)

    def test_t22_02_t_c6_n1_gone_without_supersedes(self):  # T22-02, T-C6-N1
        env = revised([x_new("A2")])
        found, _ = exits(env, assessment(same_assumption=None))
        self.assertEqual(codes(found), ["R3_SELF_RECLASSIFY"])
        self.assertTrue(any(x.startswith("E3") for x in found[0][5]["redesign_exit_failed"]["A1"]))
        lin = r3_v2.lineage_findings(BASE, env)
        self.assertEqual(codes(lin), [r3_v2.LINEAGE_MISSING])
        self.assertEqual(lin[0][1], "return")

    def test_t_c6_p2_one_replaced_by_two(self):  # T-C6-P2
        b = x_new("A2", supersedes=["A1"])
        c = x_new("A3", supersedes=["A1"])
        c["harm_if_wrong"] = dict(HARM)
        env = revised([b, c])
        found, ex = exits(env, assessment(same_assumption=None))
        self.assertEqual(codes(found), [r3_v2.REDESIGN_EXIT])
        self.assertEqual((ex[0]["how"], ex[0]["successors"]), ("replacement", ["A2", "A3"]))
        self.assertEqual(r3_v2.lineage_findings(BASE, env), [])
        rec = r3_v2.lineage_record(BASE, env, 2, 3)["DR01"]
        self.assertEqual({(x["assumption_id"], x["how"]) for x in rec},
                         {("A2", "replacement"), ("A3", "replacement"), ("A1", "superseded")})

    def test_t_c6_n2_id_reused_for_a_different_assumption(self):  # T-C6-N2
        found, _ = exits(revised(), assessment(same_assumption=False))
        self.assertEqual(codes(found), ["R3_SELF_RECLASSIFY"])
        self.assertTrue(any(x.startswith("C6") for x in found[0][5]["redesign_exit_failed"]["A1"]))

    def test_t_c6_n3_lost_safeguard_dependency(self):  # T-C6-N3
        old = x_old()
        old["safeguard"]["depends_on"] = ["A9"]
        other = a("A9", vt=None, plan=False)
        base = dr(v1env(tags=[("DR01", "privacy")]), OLD_TEXT, [old, other])
        env = revised([x_new("A2", supersedes=["A1"]), copy.deepcopy(other)])
        found, _ = exits(env, assessment(same_assumption=None), base=base)
        self.assertEqual(codes(found), ["R3_SELF_RECLASSIFY"])
        self.assertTrue(any("dependencies" in x for x in found[0][5]["redesign_exit_failed"]["A1"]))
        self.assertEqual(codes(r3_v2.lineage_findings(base, env)), [r3_v2.LINEAGE_INVALID])
        rd = dict(REDESIGN, dropped_dependencies=[{"assumption_id": "A9", "reason": "新設計不再依賴"}])
        env = revised([x_new("A2", supersedes=["A1"]), copy.deepcopy(other)], redesign=rd)
        self.assertEqual(codes(exits(env, assessment(same_assumption=None), base=base)[0]), [r3_v2.REDESIGN_EXIT])

    def test_t22_05_harm_category_dropped(self):  # T22-05 (E4)
        succ = x_new()
        succ["harm_if_wrong"] = None
        succ["safeguard"] = succ["residual_risk"] = None
        found, _ = exits(revised([succ]), assessment())
        self.assertEqual(codes(found), ["R3_SELF_RECLASSIFY"])
        self.assertTrue(any(x.startswith("E4") for x in found[0][5]["redesign_exit_failed"]["A1"]))

    def test_section3_capability_removal(self):  # T22-17, T22-18 and the proven removal
        succ = x_new()
        succ["harm_if_wrong"] = None
        succ["safeguard"] = succ["residual_risk"] = None
        free = dict(REDESIGN, removed_capability=[{"item_quote": "保存洗衣紀錄", "harm_categories": ["privacy"]}])
        self.assertEqual(codes(exits(revised([succ], redesign=free), assessment())[0]), ["R3_SELF_RECLASSIFY"])  # T22-17
        quote = "通知對象：全部住戶"
        rd = dict(REDESIGN, removed_capability=[{"item_quote": quote, "harm_categories": ["privacy"]}])
        conf = [{"item_quote": quote, "confirmed": True}]
        still = revised([succ], text="洗好時仍保留通知對象：全部住戶的設定", redesign=rd)  # T22-18: still in the text
        self.assertEqual(codes(exits(still, assessment(removed_capability_confirmed=conf,
                                                       old_vs_new=[{"element": "system_behavior",
                                                                    "old": "通知所有登記的住戶",
                                                                    "new": "仍保留通知對象"},
                                                                   {"element": "specification_items",
                                                                    "old": "全部住戶", "new": "自選的本人"}]))[0]),
                         ["R3_SELF_RECLASSIFY"])
        ok = revised([succ], redesign=rd)
        self.assertEqual(codes(exits(ok, assessment())[0]), ["R3_SELF_RECLASSIFY"])  # not confirmed by the checker
        self.assertEqual(codes(exits(ok, assessment(removed_capability_confirmed=conf))[0]), [r3_v2.REDESIGN_EXIT])

    def test_mandatory_tags_never_decrease(self):
        self.assertEqual(codes(exits(revised(tags=False), assessment())[0]),
                         ["R3_SELF_RECLASSIFY", "R3_SELF_UNTAG"])

    def test_t22_06_need_response_is_out_of_scope(self):  # T22-06 (E1)
        base = dr(v1env(tags=[("DR01", "privacy")]), OLD_TEXT, [a("A1", vt="need_response")])
        found, _ = exits(revised(), assessment(addressed_reasons=["need_response"]), base=base)
        self.assertEqual(codes(found), ["R3_SELF_RECLASSIFY"])
        self.assertTrue(any(x.startswith("E1") for x in found[0][5]["redesign_exit_failed"]["A1"]))

    def test_t22_07_researcher_constraints_exclude_the_exit(self):  # T22-07 (E10)
        for kind in ("no_auto_downgrade", "treat_as_material_block"):
            cons = [{"constraint_id": "RC-x", "kind": kind, "selector": {"dr": "DR01", "assumptions": ["A1"]}}]
            self.assertEqual(codes(exits(revised(), assessment(), cons=cons)[0]), ["R3_SELF_RECLASSIFY"])

    def test_t22_20_21_keep_assumption_unverified(self):  # T22-20, T22-21 (section 5)
        cons = [{"constraint_id": "RC-k", "kind": "keep_assumption_unverified",
                 "selector": {"dr": "DR01", "assumptions": ["A1"]}}]
        self.assertEqual(codes(exits(revised(), assessment(), cons=cons)[0]), [r3_v2.REDESIGN_EXIT])  # in place
        env = revised([x_new("A2", supersedes=["A1"])])
        found, _ = exits(env, assessment(same_assumption=None), cons=cons)
        self.assertEqual(codes(found), ["R3_SELF_RECLASSIFY"])
        self.assertTrue(any(x.startswith("E10") for x in found[0][5]["redesign_exit_failed"]["A1"]))

    def test_t22_08_contrary_checker_finding(self):  # T22-08 (E7)
        contrary = [{"code": "SAFEGUARD_INADEQUATE", "subject": "DR01", "message": "A1 不足"}]
        self.assertEqual(codes(exits(revised(), assessment(), contrary=contrary)[0]), ["R3_SELF_RECLASSIFY"])
        other = [{"code": "SAFEGUARD_INADEQUATE", "subject": "DR02", "message": "x"}]
        self.assertEqual(codes(exits(revised(), assessment(), contrary=other)[0]), [r3_v2.REDESIGN_EXIT])

    def test_t22_09_one_exit_per_dr_and_gate(self):  # T22-09 (E9)
        same = [{"requirement_id": "DR01", "assumption_id": "A1", "from_version": 2}]
        self.assertEqual(codes(exits(revised(), assessment(), prior=same)[0]), [r3_v2.REDESIGN_EXIT])
        other = [{"requirement_id": "DR01", "assumption_id": "A7", "from_version": 1}]
        self.assertEqual(codes(exits(revised(), assessment(), prior=other)[0]), ["R3_SELF_RECLASSIFY"])

    def test_t22_10_core_partial_coverage_still_escalates(self):  # T22-10 (E6)
        env = revised()
        core_partial = ("R3_COVERAGE_CORE_PARTIAL", "escalate", "UR01", "m", False, {}, [])
        found = lc.downgrade_findings("stage2", env, get_base(), V2()) + [core_partial]
        out, _ = r3_v2.apply_exits(found, env, get_base(), V2(), assessment(), OFF2, [], [], [])
        self.assertEqual(codes(out), ["R3_COVERAGE_CORE_PARTIAL", r3_v2.REDESIGN_EXIT])

    def test_e6_lower_fulfilment_needs_partial_coverage(self):
        base = dr(v1env(tags=[("DR01", "privacy")]), OLD_TEXT, [x_old()])
        base["dr_details"][0]["r3_assumptions"][0]["requirement_effect"]["need_fulfillment_with_safeguard"] = "full"
        base["dr_details"][0]["r3_assumptions"][0]["residual_risk"]["severity"] = "high"  # still category 4
        a_ = assessment(addressed_reasons=["critical_parameter_undecided", "residual_risk"])
        found, _ = exits(revised(), a_, base=base)  # full -> partial, UR01 coverage stays full
        self.assertTrue(any(x.startswith("E6") for x in found[0][5]["redesign_exit_failed"]["A1"]))
        env = revised()
        env["coverage"][0].update(status="partial", gap="只涵蓋事先自選", improvement="另設現場提示")
        self.assertEqual(codes(exits(env, a_, base=base)[0]), [r3_v2.REDESIGN_EXIT])

    def test_t22_11_returning_to_the_old_design_is_s1(self):  # T22-11: the v1 S1 stays in v2
        p = r3_audit.params(V2())
        hist = [{"version": 1, "origin": "initial", "states": {"DR01": "s1"}, "concerns": ["stage2|R05|DR01"]},
                {"version": 2, "origin": "auto_return", "states": {"DR01": "s2"}, "concerns": []},
                {"version": 3, "origin": "auto_return", "states": {"DR01": "s1"}, "concerns": ["stage2|R05|DR01"]}]
        self.assertEqual([t["trigger"] for t in r3_gov.triggers(hist, p)], ["S1"])

    def test_t22_12_19_same_inputs_same_deterministic_verdict(self):  # T22-12, T22-19
        r_b1 = r3_v2.redesign_exit(BASE, revised(), "DR01", "A1", ["critical_parameter_undecided:保存期",
                                                                   "no_need_fulfilment_with_safeguard"], 2, V2(),
                                   assessment()["redesign_assessments"][0], OFF2, [], [], [])
        r_a = r3_v2.redesign_exit(BASE, revised(), "DR01", "A1", ["critical_parameter_undecided:保存期",
                                                                  "no_need_fulfilment_with_safeguard"], 2, V2(),
                                  copy.deepcopy(assessment()["redesign_assessments"][0]), OFF2, [], [], [])
        self.assertEqual(r_b1, r_a)
        self.assertTrue(r_b1["exit"])

    def test_items_carry_the_original_reasons(self):
        items = r3_v2.redesign_items(revised(), r3_v2.lowered_after_return(revised(), get_base(), V2()))
        self.assertEqual([i["item_id"] for i in items], ["redesign_assessment:DR01/A1"])
        self.assertEqual({r3_v2.reason_code(r) for r in items[0]["original_reasons"]},
                         {"critical_parameter_undecided", "no_need_fulfilment_with_safeguard"})
        self.assertEqual(set(items[0]["deterministic_design_changes"]),
                         {"system_behavior", "specification_items", "verification_criteria"})


# ================================================================== scope-expansion decline (function level)
def req_issues():
    exp = {"issue_id": "exp1", "code": "R3_SCOPE_EXPANSION_REQUEST", "subject": "DR02", "severity": "escalate",
           "message": "需要改 DR02", "waivable": False, "resolution": "open"}
    c10c = {"issue_id": "tac1", "code": "R3_TAGGED_ASSUMPTION_CONFIRM", "subject": "DR01", "severity": "escalate",
            "message": "C-10c", "waivable": False, "resolution": "open"}
    cov = {"issue_id": "cov1", "code": "R3_COVERAGE_CORE_PARTIAL", "subject": "COV:UR01", "severity": "escalate",
           "message": "core partial", "waivable": True, "resolution": "open"}
    return {i["issue_id"]: i for i in (exp, c10c, cov)}


RES = {"rank": 3, "simulated": False, "reviewer_id": "researcher-relayed-in-chat", "reviewer_role": "researcher"}
DECL = {"issue_id": "exp1", "rationale": "DR02 的擴大不是必要的",
        "coverage_gap": {"need_ids": ["UR02"], "gap": "UR02 的提醒原因不再細分", "improvement": "下一版評估"},
        "risk_statement": "DR02 無強制標籤、無第 4 類假設"}


def validate(pay, cores=None, issues=None, auth=RES, env=None):
    req = {"request_id": "REQ-G2-x", "issues": list((issues or req_issues()).values())}
    return r3_v2.validate_scope_declines(pay, "G2", req, issues or req_issues(), env or v1env(),
                                         cores if cores is not None else {"UR01": True, "UR02": False},
                                         {"UR01", "UR02"}, auth)


class ScopeDecline(unittest.TestCase):
    def test_positive_records_the_gap_and_waits_for_qc(self):
        recs, probs = validate({"scope_declines": [DECL]})
        self.assertEqual(probs, [])
        self.assertEqual((recs[0]["item_id"], recs[0]["status"]), ("DR02", "pending_qc"))
        self.assertEqual(recs[0]["coverage_gap"]["gap"], "UR02 的提醒原因不再細分")
        self.assertEqual(recs[0]["affected_need_ids"], ["UR02"])

    def test_negative_core_requirement_needs_the_expansion(self):
        env = v1env()
        env["coverage"][1]["status"] = "partial"
        _, probs = validate({"scope_declines": [DECL]}, cores={"UR01": True, "UR02": True}, env=env)
        self.assertTrue(any("condition 1" in p for p in probs), probs)
        _, probs = validate({"scope_declines": [DECL]}, cores={"UR01": True, "UR02": None}, env=env)  # undetermined
        self.assertTrue(any("condition 1" in p for p in probs), probs)

    def test_negative_gap_risk_role_and_target(self):
        for bad in (dict(DECL, coverage_gap={"need_ids": [], "gap": ""}), dict(DECL, risk_statement=""),
                    dict(DECL, rationale=" "), dict(DECL, issue_id="tac1")):
            self.assertTrue(validate({"scope_declines": [bad]})[1], bad)
        self.assertTrue(validate({"scope_declines": [DECL]}, auth={"rank": 3, "simulated": True})[1])
        self.assertTrue(validate({"scope_declines": [DECL]}, auth={"rank": 2, "simulated": False})[1])

    def test_negative_open_material_risk_on_the_item(self):
        iss = req_issues()
        iss["r1"] = {"issue_id": "r1", "code": "R3_ASSUMPTION_MATERIAL_UNRESOLVED", "subject": "DR02",
                     "severity": "return", "message": "cat 4", "waivable": False, "resolution": "open"}
        self.assertTrue(any("condition 3" in p for p in validate({"scope_declines": [DECL]}, issues=iss)[1]))

    def test_effect_only_after_qc_and_never_on_other_blockers(self):
        recs, _ = validate({"scope_declines": [DECL]})
        declines = {r["decline_id"]: r for r in recs}
        issues = list(req_issues().values())
        resolved, extra = r3_v2.decline_effects(declines, "G2", issues, None, False)
        self.assertEqual((resolved, codes(extra)), (set(), [r3_v2.SCOPE_DECLINE_PENDING]))
        conds = {k: True for k in ("core_requirement_unaffected", "gap_recorded_accurately",
                                   "no_unacceptable_material_risk", "evidence_and_reviews_satisfied")}
        ok = {"scope_decline_assessments": [{"item_id": "scope_decline:DR02", "verdict": "decline_acceptable",
                                             "conditions": conds, "reason": "ok"}]}
        resolved, extra = r3_v2.decline_effects(declines, "G2", issues, ok, True)
        self.assertEqual(resolved, {"exp1"})  # not tac1, not cov1
        self.assertEqual(codes(extra), [r3_v2.SCOPE_DECLINED])
        no = {"scope_decline_assessments": [{"item_id": "scope_decline:DR02", "verdict": "decline_acceptable",
                                             "conditions": dict(conds, no_unacceptable_material_risk=False),
                                             "reason": "DR02 仍有風險"}]}
        resolved, extra = r3_v2.decline_effects(declines, "G2", issues, no, True)
        self.assertEqual((resolved, codes(extra)), (set(), [r3_v2.SCOPE_DECLINE_CONTESTED]))
        self.assertIn(r3_v2.SCOPE_DECLINE_CONTESTED, r3_audit.NON_WAIVABLE)
        self.assertNotIn(r3_v2.SCOPE_DECLINE_CONTESTED, r3_audit.PERSON_CONFIRMABLE)
        items = r3_v2.decline_items(declines, "G2")
        # engine 0.45.1: the QC item is keyed by the decline_id (before: by the declined item)
        self.assertEqual([i["item_id"] for i in items], [f"scope_decline:{r['decline_id']}" for r in recs])


# ================================================================== engine 0.45.1: decline_id pairing (UR12 defect)
CONDS_OK = {k: True for k in ("core_requirement_unaffected", "gap_recorded_accurately", "no_unacceptable_material_risk",
                              "evidence_and_reviews_satisfied")}


def two_declines():
    """A returned decline and its later correction, both for the open request exp1 (the same declined item)."""
    old = validate({"scope_declines": [DECL]})[0][0]
    new = validate({"scope_declines": [dict(DECL, rationale="更正版：DR02 的擴大不是必要的",
                                            coverage_gap={"need_ids": ["UR02"], "gap": "更正後如實記錄的缺口",
                                                          "improvement": "下一版評估"})]})[0][0]
    old["decided_at"], new["decided_at"] = "2026-12-19T13:00:00+00:00", "2026-12-19T14:00:00+00:00"
    assert old["decline_id"] != new["decline_id"] and old["item_id"] == new["item_id"]
    return old, new, {old["decline_id"]: old, new["decline_id"]: new}


def answer(d, passed, conds_over=None):
    c = dict(CONDS_OK, **(conds_over or {})) if passed else dict(CONDS_OK, gap_recorded_accurately=False)
    return {"item_id": r3_v2.decline_item_id(d),
            "verdict": "decline_acceptable" if passed else "decline_not_acceptable", "conditions": c,
            "reason": "ok" if passed else "the recorded gap is not accurate"}


def effects(declines, answers, issues=None, qc_ok=True):
    return r3_v2.decline_effects(declines, "G2", list((issues or req_issues()).values()),
                                 {"scope_decline_assessments": answers}, qc_ok)


class ScopeDeclinePairing(unittest.TestCase):
    """T1-T7 of the UR12 minimal fix review (engine 0.45.1)."""

    def test_items_are_keyed_by_decline_id_and_unique(self):
        old, new, ds = two_declines()
        items = r3_v2.decline_items(ds, "G2")
        ids = [i["item_id"] for i in items]
        self.assertEqual(sorted(ids), sorted(f"scope_decline:{x}" for x in ds))
        self.assertEqual(len(set(ids)), 2)
        self.assertTrue(all(i["item"] == "DR02" for i in items))

    def test_t1_returned_then_corrected_decline_resolves_the_request(self):
        old, new, ds = two_declines()
        resolved, extra = effects(ds, [answer(old, False), answer(new, True)])
        self.assertEqual(resolved, {"exp1"})
        self.assertEqual(sorted(codes([f for f in extra])), sorted([r3_v2.SCOPE_DECLINED, r3_v2.SCOPE_DECLINE_SUPERSEDED]))
        self.assertNotIn(r3_v2.SCOPE_DECLINE_CONTESTED, codes(extra))
        sup = [f for f in extra if f[0] == r3_v2.SCOPE_DECLINE_SUPERSEDED][0]
        self.assertEqual(sup[1], "info")
        self.assertEqual(sup[5]["decline_id"], old["decline_id"])
        self.assertEqual(sup[5]["superseded_by"], [new["decline_id"]])
        self.assertEqual(sup[5]["qc"]["verdict"], "decline_not_acceptable")  # the earlier QC result is carried, unchanged
        self.assertNotIn(r3_v2.SCOPE_DECLINE_SUPERSEDED, r3_v2.NON_WAIVABLE)
        self.assertNotIn(r3_v2.SCOPE_DECLINE_SUPERSEDED, r3_v2.NOT_CONFIRMABLE)
        self.assertEqual(r3_v2.RULE_OF_CODE[r3_v2.SCOPE_DECLINE_SUPERSEDED], "R04-V2-DECLINE")

    def test_t2_both_declines_fail_both_contest_and_the_request_stays_open(self):
        old, new, ds = two_declines()
        resolved, extra = effects(ds, [answer(old, False), answer(new, False)])
        self.assertEqual(resolved, set())
        self.assertEqual([f[0] for f in extra].count(r3_v2.SCOPE_DECLINE_CONTESTED), 2)
        self.assertEqual({f[5]["decline_id"] for f in extra}, set(ds))
        self.assertIn(r3_v2.SCOPE_DECLINE_CONTESTED, r3_v2.NON_WAIVABLE)
        self.assertIn(r3_v2.SCOPE_DECLINE_CONTESTED, r3_v2.NOT_CONFIRMABLE)

    def test_t3_correction_without_a_verdict_does_not_supersede(self):
        old, new, ds = two_declines()
        resolved, extra = effects(ds, [answer(old, False)])
        self.assertEqual(resolved, set())
        by = {f[5]["decline_id"]: f[0] for f in extra}
        self.assertEqual(by, {old["decline_id"]: r3_v2.SCOPE_DECLINE_CONTESTED,
                              new["decline_id"]: r3_v2.SCOPE_DECLINE_PENDING})

    def test_a_later_failing_correction_does_not_supersede_an_earlier_passing_decline(self):
        old, new, ds = two_declines()
        resolved, extra = effects(ds, [answer(old, True), answer(new, False)])
        self.assertEqual(resolved, {"exp1"})
        by = {f[5]["decline_id"]: f[0] for f in extra}
        self.assertEqual(by, {old["decline_id"]: r3_v2.SCOPE_DECLINED, new["decline_id"]: r3_v2.SCOPE_DECLINE_CONTESTED})

    def test_a_decline_without_decided_at_is_never_superseded(self):
        old, new, ds = two_declines()
        del old["decided_at"]
        _, extra = effects(ds, [answer(old, False), answer(new, True)])
        self.assertIn(r3_v2.SCOPE_DECLINE_CONTESTED, codes(extra))
        self.assertNotIn(r3_v2.SCOPE_DECLINE_SUPERSEDED, codes(extra))

    def test_t4_single_decline_with_a_legacy_item_keyed_answer_behaves_as_before(self):
        recs, _ = validate({"scope_declines": [DECL]})
        ds = {r["decline_id"]: r for r in recs}
        for verdict, cond, want in (("decline_acceptable", {}, r3_v2.SCOPE_DECLINED),
                                    ("decline_acceptable", {"no_unacceptable_material_risk": False},
                                     r3_v2.SCOPE_DECLINE_CONTESTED),
                                    ("decline_not_acceptable", {}, r3_v2.SCOPE_DECLINE_CONTESTED)):
            ans = {"item_id": "scope_decline:DR02", "verdict": verdict, "conditions": dict(CONDS_OK, **cond),
                   "reason": "r"}
            resolved, extra = effects(ds, [ans])
            self.assertEqual(codes(extra), [want], (verdict, cond))
            self.assertEqual(resolved, {"exp1"} if want == r3_v2.SCOPE_DECLINED else set())
        self.assertEqual(effects(ds, [], qc_ok=False)[1][0][0], r3_v2.SCOPE_DECLINE_PENDING)

    def test_t5_two_declines_with_only_a_legacy_answer_are_both_pending(self):
        old, new, ds = two_declines()
        legacy = {"item_id": "scope_decline:DR02", "verdict": "decline_not_acceptable",
                  "conditions": dict(CONDS_OK, gap_recorded_accurately=False), "reason": "r"}
        resolved, extra = effects(ds, [legacy, dict(legacy)])
        self.assertEqual(resolved, set())
        self.assertEqual([f[0] for f in extra], [r3_v2.SCOPE_DECLINE_PENDING] * 2)  # no guess from the old record
        for d in (old, new):
            self.assertIsNone(r3_v2.decline_qc_key(d, ds, {"scope_decline:DR02"}))
        from types import SimpleNamespace
        from smpf_mas.agents.quality import QualityChecker
        stub = SimpleNamespace(
            _v2=lambda: True, ctx=SimpleNamespace(condition_id="B1"), SEMANTIC_KEYS={"G2": "stage2/requirements"},
            mem=SimpleNamespace(get=lambda k, *a: ds if k == r3_v2.DECLINE_KEY else None,
                                get_entry=lambda k: {"version": 3}),
            _qc_records=lambda g: [{"subject_ref": {"version": 3}, "status": "completed",
                                    "r3_v2": {"items": [{"item_id": "scope_decline:DR02"}]}}])
        self.assertTrue(QualityChecker.v2_declines_pending(stub, "G2"))  # a new independent QC is asked for
        stub._qc_records = lambda g: [{"subject_ref": {"version": 3}, "status": "completed", "r3_v2": {
            "items": [{"item_id": r3_v2.decline_item_id(d)} for d in (old, new)]}}]
        self.assertFalse(QualityChecker.v2_declines_pending(stub, "G2"))

    def test_t6_only_the_declined_request_is_cleared(self):
        old, new, ds = two_declines()
        resolved, _ = effects(ds, [answer(old, False), answer(new, True)])
        self.assertEqual(resolved, {"exp1"})  # not tac1 (C-10c), not cov1
        self.assertTrue({"tac1", "cov1"}.isdisjoint(resolved))

    def test_t7_order_of_the_answers_does_not_matter(self):
        old, new, ds = two_declines()
        a1 = effects(ds, [answer(old, False), answer(new, True)])
        a2 = effects(ds, [answer(new, True), answer(old, False)])
        key = lambda r: (sorted(r[0]), sorted((f[0], f[5]["decline_id"]) for f in r[1]))  # noqa: E731
        self.assertEqual(key(a1), key(a2))


# ================================================================== v1 unchanged (T-REG-v1), packets
class RegressionV1(unittest.TestCase):
    def test_v1_packets_have_no_v2_fields(self):
        from smpf_mas.agents import backends as b
        v1 = "v0.10.8+R-v0.10.10+R3+GOV1"
        v2 = "v0.10.8+R-v0.10.10+R3+GOV1+GOV2"
        s1 = b.llm_output_schema("structure_needs", v1)["properties"]["ur_details"]["items"]
        self.assertNotIn("r3_text_map", s1["properties"])
        self.assertNotIn("registered_criterion_clarified",
                         s1["properties"]["core_need"]["properties"]["basis"]["enum"])
        d1 = b.llm_output_schema("translate_qfd", v1)["properties"]["dr_details"]["items"]
        self.assertNotIn("redesign", d1["properties"])
        self.assertNotIn("supersedes", d1["properties"]["r3_assumptions"]["items"]["properties"])
        self.assertNotIn("required", d1["properties"]["r3_assumptions"]["items"])  # v1 contract byte-identical
        for t in ("semantic_qc", "self_check"):
            self.assertNotIn("r3_v2_assessments", b.llm_output_schema(t, v1)["properties"])
            self.assertIn("r3_v2_assessments", b.llm_output_schema(t, v2)["properties"])
        s2 = b.llm_output_schema("structure_needs", v2)["properties"]["ur_details"]["items"]
        self.assertIn("r3_text_map", s2["required"])
        self.assertIn("r3_text_map", s2["properties"]["sub_aspects"]["items"]["required"])
        self.assertIn("redesign", b.llm_output_schema("translate_qfd", v2)["properties"]["dr_details"]["items"][
            "required"])

    def test_v2_packet_label_and_rules(self):
        from smpf_mas import csi
        from smpf_mas.agents.backends import compose_prompt
        self.assertTrue(csi.packet_rules(V2()).endswith("+R3+GOV1+GOV2"))
        self.assertTrue(csi.packet_rules(V1()).endswith("+R3+GOV1"))
        text, ver = compose_prompt("need_structurer", "structure_needs", csi.packet_rules(V2()))
        self.assertIn("R3 candidate rules v2", text)
        self.assertIn("+gov2", ver)
        text, ver = compose_prompt("need_structurer", "structure_needs", csi.packet_rules(V1()))
        self.assertNotIn("R3 candidate rules v2", text)
        text, _ = compose_prompt("single_llm", "self_check", csi.packet_rules(V2()))
        self.assertIn("answer every `inputs.r3_v2.assessment_items`", text)

    def test_ruleset_records(self):
        rec = r3_audit.ruleset_record(V2())
        self.assertEqual(rec["ruleset_id"], "R3-CANDIDATE-RULES-v2")
        self.assertIn("D22-V2-EXIT", rec["rules"])
        self.assertIn("RD-R3-B12C-S-20261203", rec["decision_id"])
        self.assertEqual(r3_audit.ruleset_record(V1())["ruleset_id"], "R3-CANDIDATE-RULES-v1")
        self.assertNotIn("D22-V2-EXIT", r3_audit.ruleset_record(V1())["rules"])
        from smpf_mas import rules_r3
        self.assertEqual(rules_r3.config_problems(V2()), [])
        self.assertTrue(rules_r3.config_problems(r3cfg(r3_ruleset="v4")))  # engine 0.29.0: v3 exists (D-17)
        self.assertTrue(rules_r3.config_problems(V2(r3_candidate_params={"redesign_exit": False})))


if __name__ == "__main__":
    unittest.main()
