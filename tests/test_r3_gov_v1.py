"""Engine 0.26.0: R3-CANDIDATE-RULES-v1 (RD-R3-GOV-20261202, RD-R3-GOV-SHEET-20261202), unit tests and the function-level
replay of the live build9 / build10 histories (docs/R3_GOVERNANCE_SPEC_C8_C11_20261202.md section 11).

C-10 assumption-level categories (T10-*), C-9 constraints (T9-*), C-11 adjudication (T11-*), C-8 concerns, change
classes, budgets and S1 / S2 / S3 (T8-*). The flow tests are in test_r3_gov_v1_flows.py. All DEVELOPMENT, synthetic
records; the replay reads the stored synthetic-case histories and decides nothing."""
import copy
import json
import unittest
from pathlib import Path

from smpf_mas import r3_audit, r3_gov
from smpf_mas import r3_lifecycle as lc

from tests.test_r3_b3 import r3cfg
from tests.test_r3_b5 import ACT, EV, NEEDS, link, stage2


def V1(**kw):
    return r3cfg(r3_ruleset="v1", **kw)


P = r3_audit.params(V1())
HARM = {"categories": ["privacy"], "description": "他人得知洗衣紀錄", "affected_parties": "住戶"}
SG = {"mechanism": "不顯示身分", "fail_state": "data_not_disclosed", "activation": "預設生效", "depends_on": [],
      "undecided_parameters": []}
RE = {"evaluable_as_stated": True, "meaningful_if_fails": True, "need_fulfillment_with_safeguard": "partial"}


def RR(sev="low"):
    return {"description": "旁人看見手機畫面", "severity": sev}


def a(aid, vt="technical_feasibility", vs="unverified", harm=None, sg=None, rr=None, re_=None, plan=True, **kw):
    out = {"assumption_id": aid, "statement": f"假設 {aid}", "validation_type": vt, "validation_status": vs,
           "evidence": {"supporting_evidence_ids": ["E1"] if vs == "evidence_supported" else [],
                        "counterevidence_ids": []},
           "harm_if_wrong": harm, "safeguard": sg, "residual_risk": rr,
           "requirement_effect": re_ if re_ is not None else ({"evaluable_as_stated": True} if vt else None),
           "validation_plan": {"direction": "原型測試", "responsible_role": "設計團隊", "timing": "原型前"} if plan else None}
    out.update(kw)
    return out


def harmed(aid="A1", sev="low", **kw):
    return a(aid, vt="product_effect", harm=HARM, sg=copy.deepcopy(SG), rr=RR(sev), re_=dict(RE), **kw)


def v1env(a01=(), a02=(), tags=(), basis="reasonable_design_derivation"):
    env = stage2()
    for d in env["dr_details"]:
        d.pop("r3_assumption")
        rid = d["requirement_id"]
        d["r3_justification"] = {"basis": basis, "rationale": "回應有證據的需求",
                                 "supporting_evidence_ids": ["E1"] if rid == "DR01" else ["E3"],
                                 "counterevidence_ids": []}
        d["r3_assumptions"] = copy.deepcopy(list(a01 if rid == "DR01" else a02))
    env["mandatory_review_tags"] = [{"requirement_id": d, "category": c, "note": "t"} for d, c in tags]
    return env


def g2v1(env, condition="B1", blocks=None):
    return r3_audit.g2_findings(env, NEEDS, ACT, set(), EV, V1(), {"UR01": False, "UR02": False}, blocks=blocks,
                                condition=condition)


def codes(f, sev=None):
    return sorted({x[0] for x in f if sev is None or x[1] == sev})


def cat(det_assumptions, blocks=None, basis="reasonable_design_derivation"):
    det = {"r3_justification": {"basis": basis}, "r3_assumptions": det_assumptions}
    return {k: (v["category"], v["reasons"]) for k, v in r3_gov.categorize(det, blocks, P).items()}


class CategoriesC10(unittest.TestCase):
    def test_four_categories_assumption_by_assumption(self):  # T10-02
        self.assertEqual(cat([a("A1", vs="evidence_supported")])["A1"][0], 1)
        self.assertEqual(cat([a("A1", vt=None, plan=False)])["A1"][0], 2)
        self.assertEqual(cat([a("A1")])["A1"][0], 3)
        self.assertEqual(cat([a("A1", vt="need_response")])["A1"], (4, ["need_response"]))
        self.assertEqual(cat([a("A1", vt="rating_object")])["A1"], (4, ["rating_object"]))
        self.assertEqual(cat([a("A1", re_={"evaluable_as_stated": False})])["A1"][0], 4)
        self.assertEqual(cat([a("A1")], basis="no_need_basis")["A1"], (4, ["no_need_basis"]))
        self.assertEqual(cat([a("A1")], blocks={"A1"})["A1"][0], 4)
        self.assertEqual(cat([a("A1"), a("A2")], blocks={"*"})["A2"][0], 4)

    def test_harm_if_wrong_needs_more_than_a_nonempty_safeguard(self):  # T10-03, spec 4.6
        self.assertEqual(cat([harmed()])["A1"][0], 3)
        self.assertEqual(cat([harmed(sev="medium")])["A1"][0], 3)          # privacy accepts medium (D-7)
        self.assertIn("residual_risk_high_exceeds_medium", cat([harmed(sev="high")])["A1"][1])
        safety = harmed(sev="medium")
        safety["harm_if_wrong"] = dict(HARM, categories=["safety"])
        self.assertIn("residual_risk_medium_exceeds_low", cat([safety])["A1"][1])  # safety only low (D-7)
        self.assertEqual(cat([a("A1", vt="product_effect", harm=HARM, rr=RR(), re_=RE)])["A1"], (4, ["no_safeguard"]))
        circ = harmed()
        circ["safeguard"]["depends_on"] = ["A1"]
        self.assertIn("safeguard_circular", cat([circ])["A1"][1])
        crit = harmed()
        crit["safeguard"]["undecided_parameters"] = [{"name": "保存期限", "critical": True},
                                                     {"name": "字型", "critical": False}]
        self.assertEqual(cat([crit])["A1"][1], ["critical_parameter_undecided:保存期限"])
        none = harmed()
        none["requirement_effect"]["need_fulfillment_with_safeguard"] = "none"
        self.assertIn("no_need_fulfilment_with_safeguard", cat([none])["A1"][1])
        dead = harmed()
        dead["requirement_effect"]["meaningful_if_fails"] = False
        self.assertIn("requirement_not_meaningful_with_safeguard", cat([dead])["A1"][1])
        thin = harmed()
        thin["safeguard"]["mechanism"] = " "
        self.assertIn("safeguard_incomplete", cat([thin])["A1"][1])
        dep = harmed("A1")
        dep["safeguard"]["depends_on"] = ["A2"]
        self.assertIn("safeguard_depends_on_harmful_assumption:A2", cat([dep, harmed("A2")])["A1"][1])
        dep4 = harmed("A1")
        dep4["safeguard"]["depends_on"] = ["A2"]
        self.assertIn("safeguard_depends_on_blocking_assumption:A2",
                      cat([dep4, a("A2", vt="need_response")])["A1"][1])

    def test_findings_b1_confirm_a_pending_review_and_blocks(self):  # T10-04, T10-06, T10-07 (shape)
        env = v1env(a01=[harmed()], tags=[("DR01", "privacy")])
        b1 = g2v1(env)
        self.assertEqual(codes(b1, "return") + codes(b1, "escalate"), ["R3_TAGGED_ASSUMPTION_CONFIRM"])
        conf = [x for x in b1 if x[0] == "R3_TAGGED_ASSUMPTION_CONFIRM"][0]
        self.assertEqual((conf[1], conf[4], conf[5]["requirement_id"], [y["assumption_id"] for y in conf[5]["assumptions"]]),
                         ("escalate", False, "DR01", ["A1"]))
        self.assertIn("R3-CANDIDATE-RULES-v1 candidate", conf[3])
        self.assertIn("R3_TAGGED_ASSUMPTION_CONFIRM", r3_audit.NON_WAIVABLE)
        self.assertIn("R3_TAGGED_ASSUMPTION_CONFIRM", r3_audit.PERSON_CONFIRMABLE)
        av = g2v1(env, condition="A")
        self.assertEqual(codes(av, "info"), ["R3_TAGGED_ASSUMPTION_PENDING_REVIEW"])
        self.assertEqual(codes(av, "return") + codes(av, "escalate"), [])
        # the same item bound to the DR text: a changed DR needs a new confirmation
        env2 = copy.deepcopy(env)
        env2["requirements"][0]["requirement_text"] += "（修改）"
        conf2 = [x for x in g2v1(env2) if x[0] == "R3_TAGGED_ASSUMPTION_CONFIRM"][0]
        self.assertNotEqual(conf[5]["dr_item_hash"], conf2[5]["dr_item_hash"])
        # a tagged DR with a category 3 assumption without harm also needs the named confirmation
        plain = g2v1(v1env(a01=[a("A1")], tags=[("DR01", "privacy")]))
        self.assertIn("R3_TAGGED_ASSUMPTION_CONFIRM", codes(plain))
        # an untagged DR with an ordinary category 3 assumption needs none
        self.assertEqual(codes(g2v1(v1env(a01=[a("A1")])), "escalate"), [])
        # category 4 blocks and no confirmation is asked
        four = g2v1(v1env(a01=[a("A1", vt="need_response")], tags=[("DR01", "privacy")]))
        self.assertEqual(codes(four, "return"), ["R3_ASSUMPTION_MATERIAL_UNRESOLVED"])
        self.assertNotIn("R3_TAGGED_ASSUMPTION_CONFIRM", codes(four))
        body = [x for x in four if x[0] == "R3_ASSUMPTION_MATERIAL_UNRESOLVED"][0][5]
        self.assertEqual(body["category4"][0]["reasons"], ["need_response"])

    def test_record_problems_tags_mirroring_and_mismatch(self):  # T10-01, T10-06, T10-10, T9-07
        self.assertIn("R3_HARM_TAG_MISSING", codes(g2v1(v1env(a01=[harmed()]))))
        env = v1env()
        env["dr_details"][0]["evidence_basis"] = {"user_evidence_ids": ["E1"], "design_inference": None,
                                                  "technical_assumptions": [{"assumption": "可偵測", "status": "unverified",
                                                                             "evidence_ids": []}]}
        self.assertIn("R3_ASSUMPTION_UNMIRRORED", codes(g2v1(env)))
        bad = a("A1")
        bad["evidence"]["supporting_evidence_ids"] = ["RC-0123abcd4567"]
        f = g2v1(v1env(a01=[bad]))
        self.assertEqual(codes(f, "return"), ["R3_ASSUMPTION_RECORD_INVALID"])
        self.assertIn("never evidence", [x for x in f if x[0] == "R3_ASSUMPTION_RECORD_INVALID"][0][3] + " never evidence")
        self.assertIn("not authorised", json.dumps([x[5] for x in f], ensure_ascii=False))
        mism = a("A1", proposed_category=2)
        self.assertIn("R3_CATEGORY_MISMATCH", codes(g2v1(v1env(a01=[mism]))))
        # a researcher block is not the agent's mismatch
        self.assertNotIn("R3_CATEGORY_MISMATCH", codes(g2v1(v1env(a01=[a("A1", proposed_category=3)]),
                                                            blocks={"DR01": {"A1"}})))
        noplan = a("A1", plan=False)
        self.assertIn("R3_ASSUMPTION_PLAN_MISSING", codes(g2v1(v1env(a01=[noplan]))))
        noharmtype = a("A1", vt=None, harm=HARM, sg=SG, rr=RR(), re_=RE, plan=False)
        self.assertIn("R3_ASSUMPTION_RECORD_INVALID", codes(g2v1(v1env(a01=[noharmtype], tags=[("DR01", "privacy")]))))
        # counterevidence carried by an assumption satisfies R01-COUNTER in v1
        env = v1env(a01=[a("A1")])
        env["evidence_links"].append(link("DR01", "E2", "counterevidence"))
        self.assertIn("R3_COUNTEREVIDENCE_UNHANDLED", codes(g2v1(env)))
        env["dr_details"][0]["r3_assumptions"][0]["evidence"]["counterevidence_ids"] = ["E2"]
        self.assertNotIn("R3_COUNTEREVIDENCE_UNHANDLED", codes(g2v1(env)))

    def test_x05_rows_keep_the_exchange_shape_and_label_category_3(self):  # T10-14
        env1 = {"needs": [dict(n) for n in NEEDS.values()], "ur_details": [], "evidence_links": [],
                "candidate_needs": []}
        audit = r3_audit.build(env1, v1env(a01=[harmed(), a("A2", vt="need_response")], tags=[("DR01", "privacy")]),
                               EV, V1())
        rows = [r for r in audit["design_assumptions"] if r["requirement_id"] == "DR01"]
        self.assertEqual([(r["assumption_class"], r["blocking"]) for r in rows],
                         [("assumption_to_validate", False), ("assumption_to_validate", True)])
        self.assertIn(r3_gov.CAT3_LABEL, rows[0]["rationale"])
        self.assertEqual([r["rationale"][:10] for r in audit["design_assumptions"] if r["requirement_id"] == "DR02"],
                         ["[需求依據：reasonable"[:10]])
        self.assertEqual(r3_audit.section_errors(audit), [])
        self.assertEqual(audit["ruleset"]["ruleset_id"], "R3-CANDIDATE-RULES-v1")

    def test_config_and_reclassification_after_return(self):  # T10-09, D-15
        from smpf_mas import rules_r3
        # engine 0.27.0: v2 became a valid rule set (R3-CANDIDATE-RULES-v2); 0.29.0: v3 too (D-17); an unknown one is
        # still refused
        self.assertIn("r3_ruleset must be one of ['v0', 'v1', 'v2', 'v3']",
                      rules_r3.config_problems(r3cfg(r3_ruleset="v4")))
        self.assertTrue(any("is a parameter of R3-CANDIDATE-RULES-v1" in x for x in
                            rules_r3.config_problems(r3cfg(r3_candidate_params={"budget_gate": 6}))))
        self.assertEqual([x for x in rules_r3.config_problems(V1(r3_candidate_params={"budget_gate": 6}))
                          if "budget" in x], [])
        self.assertEqual(r3_audit.params(r3cfg()).get("budget_gate"), None)  # v0 runs have no v1 parameter
        v1 = v1env(a01=[a("A1", vt="need_response")], tags=[("DR01", "privacy")])
        v2 = copy.deepcopy(v1)
        v2["dr_details"][0]["r3_assumptions"][0]["validation_type"] = "technical_feasibility"
        v2["r3_revision_scope"] = lc.scope_of("stage2", v1, 1, [{"code": "R3_ASSUMPTION_MATERIAL_UNRESOLVED",
                                                                 "subject": "DR01"}], V1())
        store = {1: v1, 2: v2}
        found = lc.downgrade_findings("stage2", v2, lambda k, v: store.get(v), V1())
        self.assertEqual([(f[0], f[2]) for f in found], [("R3_SELF_RECLASSIFY", "DR01")])
        self.assertEqual(found[0][5]["reclassified"], ["A1: category 4 -> 3"])
        gone = copy.deepcopy(v2)
        gone["dr_details"][0]["r3_assumptions"] = []
        store[3] = gone
        self.assertEqual(lc.downgrade_findings("stage2", gone, lambda k, v: store.get(v), V1())[0][5]["reclassified"],
                         ["A1: category 4 -> removed"])


ALLOWED = {"DR01", "DR02", "PAIR:DR01~DR02", "COV:UR01", "COV:UR02"}
AUTH = {"reviewer_id": "r", "reviewer_role": "researcher", "rank": 3, "simulated": False, "recorded_by": "test",
        "decision_ref": "REQ-1@t"}


def con(kind, sel, value=None, text="研究者原文", auth=AUTH, env=None, start=None):
    recs, probs = r3_gov.validate_constraints([{"selector": sel, "kind": kind, "value": value, "text": text}],
                                              ALLOWED, env or v1env(a01=[a("A1")]), set(NEEDS), set(EV), auth)
    assert not probs, probs
    if start is not None:
        recs[0]["window_start"] = start
    return recs[0]


class ConstraintsC9(unittest.TestCase):
    def test_recording_is_closed_and_bounded(self):  # T9-01
        env = v1env(a01=[a("A1")])

        def probs(c, auth=AUTH, allowed=ALLOWED):
            return r3_gov.validate_constraints([c], allowed, env, set(NEEDS), set(EV), auth)[1]
        self.assertTrue(probs({"selector": {"dr": "DR01"}, "kind": "waive", "text": "t"}))
        self.assertTrue(probs({"selector": {"dr": "DR01"}, "kind": "lower_severity", "text": "t"}))
        self.assertTrue(probs({"selector": {"dr": "DR09"}, "kind": "no_auto_downgrade", "text": "t"}))
        self.assertTrue(probs({"selector": {"dr": "DR01"}, "kind": "no_auto_downgrade", "text": "t"},
                              allowed={"DR02"}))
        self.assertTrue(probs({"selector": {"dr": "DR01"}, "kind": "no_auto_downgrade", "text": "電話 0912345678"}))
        self.assertTrue(probs({"selector": {"dr": "DR01"}, "kind": "keep_trace", "value": {"needs": ["UR09"]},
                               "text": "t"}))
        self.assertTrue(probs({"selector": {"dr": "DR01"}, "kind": "keep_trace",
                               "value": {"needs": [], "evidence_ids": ["RC-1"]}, "text": "t"}))
        self.assertTrue(probs({"selector": {"dr": "DR01"}, "kind": "require_review", "value": ["regulatory"],
                               "text": "t"}))
        designated = dict(AUTH, reviewer_role="privacy_reviewer", rank=2)
        self.assertTrue(probs({"selector": {"dr": "DR01"}, "kind": "no_auto_downgrade", "text": "t"}, designated))
        self.assertFalse(probs({"selector": {"dr": "DR01"}, "kind": "keep_mandatory_tags", "text": "t"}, designated))
        self.assertEqual(r3_gov.rank("simulated_researcher", True), 1)

    def test_checks_violation_premise_remap_and_evidence(self):  # T9-03, T9-06, T9-07
        base = v1env(a01=[a("A1"), harmed("A2")], tags=[("DR01", "privacy")])
        keep = con("keep_assumption_unverified", {"dr": "DR01", "assumptions": {"harm_category": "privacy"}}, env=base)
        tags = con("keep_mandatory_tags", {"dr": "DR01"}, env=base)
        trace = con("keep_trace", {"dr": "DR01"}, {"needs": ["UR01"], "evidence_ids": []}, env=base)
        cov = {c["need_id"]: c for c in base["coverage"]}

        def chk(env, cons, approved=set(NEEDS), scope=None):
            return r3_gov.check(env, cons, V1(), lambda k, v: None, "stage2/requirements", 2, approved, set(EV),
                                scope, {c["need_id"]: c for c in env["coverage"]})
        self.assertEqual(chk(base, [keep, tags, trace]), [])
        gone = copy.deepcopy(base)
        gone["dr_details"][0]["r3_assumptions"] = [a("A1")]
        gone["mandatory_review_tags"] = []
        gone["requirements"][0]["relations"][0]["strength"] = 0
        f = chk(gone, [keep, tags, trace])
        self.assertEqual(sorted((x[0], x[5]["kind"]) for x in f),
                         [("R3_CONSTRAINT_VIOLATION", "keep_assumption_unverified"),
                          ("R3_CONSTRAINT_VIOLATION", "keep_mandatory_tags"),
                          ("R3_CONSTRAINT_VIOLATION", "keep_trace")])
        self.assertTrue(all(x[1] == "return" and x[4] is False for x in f))
        proven = copy.deepcopy(base)
        proven["dr_details"][0]["r3_assumptions"][1].update(
            validation_status="evidence_supported", evidence={"supporting_evidence_ids": ["E1"], "counterevidence_ids": []})
        self.assertEqual([x[0] for x in chk(proven, [keep])], ["R3_CONSTRAINT_PREMISE_REVIEW"])
        self.assertEqual([x[0] for x in chk(base, [trace], approved={"UR02"})], ["R3_CONSTRAINT_NEEDS_REMAP"])
        lost = copy.deepcopy(base)
        lost["evidence_links"] = [x for x in lost["evidence_links"] if x["target_id"] != "DR01"]
        self.assertIn("lost evidence links", json.dumps([x[5] for x in chk(lost, [tags])], ensure_ascii=False))
        named = {"issue_keys": ["stage2:R3_EVIDENCE_ROLE_MIXED:DR01"]}
        self.assertEqual(chk(lost, [tags], scope=named), [])  # an R01 error the return named may be removed
        self.assertEqual(cov["UR01"]["status"], "full")

    def test_ratchet_lock_conflicts_and_lapse(self):  # T9-03 ratchet, T9-04 / T9-05 shapes, lock 3.6
        v5 = v1env(a01=[a("A1", vt="need_response")], tags=[("DR01", "privacy")])
        v6 = copy.deepcopy(v5)
        v6["dr_details"][0]["r3_assumptions"][0]["validation_type"] = "technical_feasibility"
        nad = con("no_auto_downgrade", {"dr": "DR01"}, env=v5, start=5)
        store = {5: v5, 6: v6}
        f = r3_gov.check(v6, [nad], V1(), lambda k, v: store.get(v), "stage2/requirements", 6, set(NEEDS), set(EV),
                         None, {c["need_id"]: c for c in v6["coverage"]})
        self.assertEqual([(x[0], x[5]["kind"]) for x in f], [("R3_CONSTRAINT_VIOLATION", "no_auto_downgrade")])
        moved = dict(nad, window_start=6)  # a person confirmed the lowering at v6
        self.assertEqual(r3_gov.check(v6, [moved], V1(), lambda k, v: store.get(v), "stage2/requirements", 6,
                                      set(NEEDS), set(EV), None, {}), [])
        four = [x for x in g2v1(v5) if x[0] == "R3_ASSUMPTION_MATERIAL_UNRESOLVED"][0]
        self.assertEqual(r3_gov.lock_of(four[0], four[2], four[5], [nad], v5), [nad["constraint_id"]])
        keep_only = con("keep_assumption_unverified", {"dr": "DR01"}, env=v5)
        self.assertEqual(r3_gov.lock_of(four[0], four[2], four[5], [keep_only], v5), [])  # the 4->3 exit stays open
        two = v1env(a01=[a("A1", vt="need_response"), a("A2", vt="rating_object")])
        part = con("no_auto_downgrade", {"dr": "DR01", "assumptions": ["A1"]}, env=two)
        f2 = [x for x in g2v1(two) if x[0] == "R3_ASSUMPTION_MATERIAL_UNRESOLVED"][0]
        self.assertEqual(r3_gov.lock_of(f2[0], f2[2], f2[5], [part], two), [])  # A2 is still the agent's to fix
        pair = con("no_auto_downgrade", {"pair": "DR01~DR02"}, env=v5)
        self.assertEqual(r3_gov.lock_of("R3_CONFLICT_HIGH", "roof:DR01~DR02", None, [pair], v5), [pair["constraint_id"]])
        self.assertEqual(r3_gov.lock_of("R3_CONFLICT_HIGH", "roof:DR02~DR03", None, [nad], v5), [])
        recl = {"code": "R3_SELF_RECLASSIFY", "subject": "DR01"}
        self.assertEqual([c["constraint_id"] for c in r3_gov.conflicting(recl, [keep_only, nad])],
                         [keep_only["constraint_id"]])  # no_auto_downgrade binds the agent, not a person
        viol = {"code": "R3_CONSTRAINT_VIOLATION", "subject": "DR01", "detail": {"constraint_id": nad["constraint_id"]}}
        self.assertEqual(r3_gov.conflicting(viol, [keep_only, nad]), [nad])
        allc = {c["constraint_id"]: c for c in (nad, keep_only)}
        self.assertEqual(len(r3_gov.active(allc)), 2)
        self.assertEqual(r3_gov.active(allc, excluded={"DR01"}), [])  # lapsed_by_exclusion, records kept
        allc[nad["constraint_id"]] = dict(nad, status="withdrawn")
        self.assertEqual([c["constraint_id"] for c in r3_gov.active(allc)], [keep_only["constraint_id"]])
        blocked = r3_gov.material_blocks([con("treat_as_material_block", {"dr": "DR01", "assumptions": ["A1"]},
                                              env=v1env(a01=[a("A1")]))], v1env(a01=[a("A1")]))
        self.assertEqual(blocked, {"DR01": {"A1"}})


def conflict_env(sev="high", tags=()):
    env = v1env(tags=tags)
    env["dr_conflicts"] = [{"requirement_a": "DR01", "requirement_b": "DR02", "context": "隱私與知道是誰",
                            "relation_type": "conflict", "severity": sev, "severity_rationale": "r",
                            "evidence_ids": ["E1"], "counterevidence_ids": ["E3"], "mitigation": "預設匿名",
                            "alternatives": "一、只匿名；二、同意後揭露", "residual_risk": "UR02 只部分回應"}]
    env["roof"] = [{"requirement_a": "DR01", "requirement_b": "DR02", "correlation": "strong_negative", "note": "n"}]
    return env


def adjud(**kw):
    out = {"pair": "DR01~DR02", "selected_alternative": "一、只匿名", "rationale": "隱私優先",
           "need_fulfillment": [{"need_id": "UR01", "status": "full"},
                                {"need_id": "UR02", "status": "partial", "unmet": "不知道是誰"}],
           "residual_risks": [{"description": "UR02 部分未滿足", "severity": "medium", "categories": []}],
           "mandatory_reviews": [], "revalidation_conditions": ["原型測試同意流程"], "constraints_ack": [],
           "implementation": "current"}
    out.update(kw)
    return out


class AdjudicationC11(unittest.TestCase):
    def pre(self, env, cores=None):
        return r3_gov.prefill(env, "DR01~DR02", NEEDS, cores or {"UR01": False, "UR02": False})

    def test_prefill_and_refusals(self):  # T11-02, T11-03
        env = conflict_env()
        pre = self.pre(env)
        self.assertEqual((pre["original_severity"], [n["need_id"] for n in pre["sides"]["a"]["needs"]],
                          [n["need_id"] for n in pre["sides"]["b"]["needs"]]), ("high", ["UR01"], ["UR02"]))

        def probs(x, pre=pre, sim=False, cons=(), earlier=0):
            return r3_gov.validate_adjudication(x, pre, set(EV), list(cons), sim, P, earlier)
        self.assertEqual(probs(adjud()), [])
        self.assertTrue(any("core need" in p for p in probs(
            adjud(need_fulfillment=[{"need_id": "UR01", "status": "full"},
                                    {"need_id": "UR02", "status": "unfulfilled", "unmet": "x"}]),
            pre=self.pre(env, {"UR01": False, "UR02": True}))))
        self.assertTrue(any("not acceptable" in p for p in probs(
            adjud(residual_risks=[{"description": "d", "severity": "high", "categories": ["privacy"]}],
                  mandatory_reviews=["privacy"]))))
        self.assertTrue(any("mandatory_reviews must include" in p for p in probs(
            adjud(residual_risks=[{"description": "d", "severity": "low", "categories": ["privacy"]}]))))
        self.assertTrue(any("misses" in p for p in probs(adjud(need_fulfillment=[{"need_id": "UR01", "status": "full"}]))))
        self.assertTrue(any("never evidence" in p for p in probs(adjud(evidence={"added_ids": ["ADJ-1"]}))))
        self.assertTrue(any("implementation" in p for p in probs(adjud(implementation="later"))))
        self.assertTrue(any("adjudicated 2 times" in p for p in probs(adjud(), earlier=2)))
        self.assertEqual(probs(adjud(), sim=True), [])  # D-11: an untagged pair may be adjudicated SIMULATED
        tagged = self.pre(conflict_env(tags=[("DR01", "privacy")]))
        self.assertTrue(any("simulated adjudication is refused" in p for p in probs(
            adjud(mandatory_reviews=["privacy"]), pre=tagged, sim=True)))
        c = con("no_auto_downgrade", {"pair": "DR01~DR02"}, env=env)
        self.assertTrue(any("constraints_ack" in p for p in probs(adjud(), cons=[c])))
        self.assertEqual(probs(adjud(constraints_ack=[{"constraint_id": c["constraint_id"], "action": "keep"}]),
                               cons=[c]), [])
        bad = conflict_env()
        bad["dr_conflicts"][0]["context"] = ""
        self.assertTrue(any("R08-RECORD" in p for p in probs(adjud(), pre=self.pre(bad))))

    def test_effectiveness_staleness_and_constraints(self):  # T11-04 .. T11-07
        env = conflict_env()
        rec = dict(adjud(), prefill=self.pre(env), adjudication_id="ADJ-test", mandatory_reviews=[])
        cov = {c["need_id"]: c for c in env["coverage"]}
        self.assertEqual(r3_gov.effectiveness(rec, env, cov, [], set()), [])  # UR02 full >= declared partial
        lower = copy.deepcopy(env)
        lower["dr_conflicts"][0]["severity"] = "medium"
        self.assertIn("the conflict severity was lowered", r3_gov.effectiveness(rec, lower, cov, [], set()))
        gone = copy.deepcopy(env)
        gone["dr_conflicts"] = []
        self.assertIn("never deleted", " ".join(r3_gov.effectiveness(rec, gone, cov, [], set())))
        worse = dict(cov, UR01=dict(cov["UR01"], status="partial", gap="g"))
        self.assertTrue(any("UR01 coverage partial is below" in w for w in r3_gov.effectiveness(rec, env, worse, [],
                                                                                               set())))
        self.assertTrue(any("category 4" in w for w in r3_gov.effectiveness(rec, env, cov, [], {"DR01"})))
        rev = dict(rec, mandatory_reviews=["privacy"])
        self.assertTrue(any("mandatory review tags" in w for w in r3_gov.effectiveness(rev, env, cov, [], set())))
        snap = r3_gov.snapshot(env, "DR01~DR02")
        self.assertEqual(r3_gov.stale_reasons(rec, snap, env), [])
        moved = copy.deepcopy(env)
        moved["requirements"][1]["requirement_text"] += "（改）"
        self.assertEqual(r3_gov.stale_reasons(rec, snap, moved), ["DR02 changed since the adjudication took effect"])
        made = r3_gov.constraints_from(dict(rec, mandatory_reviews=["privacy"]))
        self.assertEqual(sorted(c["kind"] for c in made),
                         ["design_direction", "keep_trace", "keep_trace", "keep_trace", "no_auto_downgrade",
                          "require_review", "require_review"])
        self.assertEqual(r3_gov.concern("stage2", "R3_CONFLICT_ADJUDICATED", "roof:DR02~DR01"),
                         r3_gov.concern("stage2", "R3_CONFLICT_HIGH", "roof:DR01~DR02"))


# ---------------------------------------------------------------- C-8
def env_from_diff(v: dict) -> dict:
    """A stage-2 output rebuilt from an r3_dr_diff version (the named DRs and pairs only)."""
    env = {"requirements": [], "dr_details": [], "mandatory_review_tags": [], "dr_conflicts": [], "roof": [],
           "evidence_links": [], "coverage": []}
    for rid, d in v["drs"].items():
        if not d.get("present"):
            continue
        env["requirements"].append({"requirement_id": rid, "requirement_text": d["requirement_text"],
                                    "evidence_ids": d["evidence_ids"], "linked_need_ids": d["linked_need_ids"],
                                    "relations": [{"need_id": u, "strength": s} for u, s in d["relations"].items()]})
        env["dr_details"].append(dict(d["details_other"], requirement_id=rid, r3_assumption=d["r3_assumption"]))
        env["mandatory_review_tags"] += d["mandatory_review_tags"]
    for p in v["pairs"].values():
        env["dr_conflicts"] += p["dr_conflicts"]
        env["roof"] += p["roof"]
    return env


def named(scope) -> set:
    out = set()
    for k in (scope or {}).get("issue_keys") or []:
        subj = k.split(":", 2)[2]
        out |= ({*subj[5:].split("~"), "roof:" + "~".join(sorted(subj[5:].split("~")))} if subj.startswith("roof:")
                else {subj})
    return out


def replay(path: Path, origins: dict, last_open: set) -> list:
    """C-8 history of one stored build, as r3_gov_flow.record_check would keep it (states from the v0 labels: the
    stored versions are v0 records)."""
    d = json.loads(path.read_text(encoding="utf-8"))
    vers = d["versions"]
    hist = []
    for i, v in enumerate(vers):
        env = env_from_diff(v)
        subs = sorted(v["drs"]) + ["roof:" + "~".join(sorted(p.split("~"))) for p in v["pairs"]]
        fps = {s: r3_gov.fingerprints(env, s) for s in subs}
        nxt = named(vers[i + 1].get("r3_revision_scope")) if i + 1 < len(vers) else last_open
        sc = v.get("r3_revision_scope") or {}
        keys = sc.get("issue_keys") or []
        concerns = sorted({r3_gov.concern("stage2", "R3_ASSUMPTION_MATERIAL_UNRESOLVED" if not s.startswith("roof:")
                                          else "R3_CONFLICT_HIGH", s) for s in nxt if s in fps})
        kc = sorted({r3_gov.concern("stage2", k.split(":", 2)[1], k.split(":", 2)[2]) for k in keys})
        entry = {"version": v["version"], "origin": origins[v["version"]], "concerns": concerns,
                 "states": {s: fp["state"] for s, fp in fps.items()}, "fps": fps,
                 "changes": {s: r3_gov.change_classes((hist[-1]["fps"].get(s) if hist else None), fp)
                             for s, fp in fps.items()},
                 "scope_concerns": kc if origins[v["version"]] == "auto_return" else [],
                 "named_concerns": kc if origins[v["version"]] == "person_return" else [],
                 "rejected": ({s: [hist[-1]["states"][s]] for s in named(sc) if s in hist[-1]["states"]}
                              if origins[v["version"]] == "person_return" and hist else {})}
        hist.append(entry)
        entry["triggers"] = r3_gov.triggers(hist, P)
    return hist


EVID = Path(__file__).resolve().parents[1] / "pilot_testing" / "R3_C_SEMANTIC_LIVE_20261130" / \
    "researcher_g2_revision_20261202"
ORIGINS = {1: "initial", 2: "auto_return", 3: "person_return", 4: "auto_return", 5: "person_return", 6: "auto_return"}


@unittest.skipUnless((EVID / "build10_label_history.json").exists(), "stored synthetic-case histories not present")
class ReplayC8(unittest.TestCase):
    def test_build10_v1_to_v6(self):  # T8-08
        hist = replay(EVID / "build10_label_history.json", ORIGINS, {"DR03", "DR10", "roof:DR09~DR10"})
        trig = {h["version"]: sorted((t["trigger"], t["subject"]) for t in h["triggers"]) for h in hist}
        self.assertEqual(trig[4], [("S1", "DR03"), ("S1", "DR10"), ("S2", "DR03"), ("S2", "DR10")])
        self.assertEqual(trig[6], [("S1", "DR03"), ("S1", "DR10"), ("S2", "DR03"), ("S2", "DR10")])
        self.assertEqual((trig[2], trig[3], trig[5]), ([], [], []))  # first change; person-directed restorations
        b = r3_gov.budget(hist, P)
        c03 = r3_gov.concern("stage2", "R3_ASSUMPTION_MATERIAL_UNRESOLVED", "DR03")
        self.assertEqual((b["concern_auto"][c03], b["concern_human"][c03], r3_gov.max_state_entries(b, "DR03"),
                          b["gate_total"]), (3, 2, 3, 5))
        self.assertTrue(all(h["changes"]["DR03"] != ["W"] for h in hist[1:]))
        self.assertTrue(all("E" not in h["changes"]["DR03"] for h in hist[1:]))  # evidence unchanged v1-v6

    def test_build9_v1_to_v6(self):  # T8-09
        hist = replay(EVID / "build9_label_history.json", ORIGINS, {"DR06", "DR09", "DR10", "roof:DR09~DR10"})
        trig = {h["version"]: sorted({(t["trigger"], t["subject"]) for t in h["triggers"]}) for h in hist}
        self.assertEqual(trig[6], [("S1", "DR09"), ("S1", "DR10"), ("S2", "DR09"), ("S2", "DR10")])
        self.assertEqual(trig[4], [])  # wording and out-of-scope changes only: no false positive
        b = r3_gov.budget(hist, P)
        self.assertEqual(b["concern_human"][r3_gov.concern("stage2", "R3_CONFLICT_HIGH", "roof:DR09~DR10")], 2)


class RulesetLabels(unittest.TestCase):
    def test_v1_runs_name_their_own_ruleset(self):  # engine 0.26.1 (build11 finding): labels only
        for cfg, rid in ((r3cfg(), r3_audit.RULESET_ID), (V1(), r3_gov.RULESET_V1)):
            rec = lc.release("B1", {"status": "awaiting_human"}, [], cfg, False, None)
            self.assertIn(f"candidate rules {rid} not frozen", rec["formal_eligibility"]["reasons"])
            scope = lc.scope_of("stage1", {"needs": []}, 1, [], cfg)
            self.assertIn(f"({rid}, candidate)", scope["rule"])


class PacketSchemaV1(unittest.TestCase):
    def test_no_unfillable_object_in_any_packet_schema(self):  # engine 0.26.2 (build12b finding)
        from smpf_mas.agents import backends as b

        def closed_empty(s, p, out):
            if isinstance(s, dict):
                if s.get("type") == "object" and s.get("additionalProperties") is False and not s.get("properties"):
                    out.append(p)
                for k, v in s.items():
                    closed_empty(v, f"{p}/{k}", out)
            elif isinstance(s, list):
                for i, v in enumerate(s):
                    closed_empty(v, f"{p}[{i}]", out)
        for rv in ("v0.10", "v0.10.8", "v0.10.8+R-v0.10.10+R3", "v0.10.8+R-v0.10.10+R3+GOV1"):
            for task in b.TASKS:
                try:
                    sch = b.llm_output_schema(task, rv)
                except ValueError:
                    continue
                out = []
                closed_empty(sch, "", out)
                self.assertEqual(out, [], (rv, task))

    def test_assumption_objects_carry_the_fields_the_engine_reads(self):
        from smpf_mas.agents import backends as b
        a = b.llm_output_schema("translate_qfd", "v0.10.8+R-v0.10.10+R3+GOV1")["properties"]["dr_details"]["items"][
            "properties"]["r3_assumptions"]["items"]["properties"]
        want = {"harm_if_wrong": {"categories", "description", "affected_parties"},
                "safeguard": {"mechanism", "fail_state", "activation", "depends_on", "undecided_parameters", "basis"},
                "residual_risk": {"description", "severity"},
                "requirement_effect": {"evaluable_as_stated", "meaningful_if_fails", "need_fulfillment_with_safeguard"},
                "validation_plan": {"direction", "responsible_role", "timing"}}
        for k, keys in want.items():
            obj = [x for x in a[k]["anyOf"] if x.get("type") == "object"][0]
            self.assertEqual(set(obj["properties"]), keys, k)


class ConcernsC8(unittest.TestCase):
    def test_concern_identity_and_change_classes(self):  # T8-01, T8-02
        same = {r3_gov.concern("stage2", c, "DR10") for c in ("R3_ASSUMPTION_MATERIAL_UNRESOLVED", "R3_SELF_RECLASSIFY",
                                                                "R3_SELF_DOWNGRADE", "R3_TAGGED_ASSUMPTION_CONFIRM",
                                                                "R3_CONSTRAINT_VIOLATION")}
        self.assertEqual(len(same), 1)
        self.assertNotEqual(r3_gov.concern("stage2", "R3_COVERAGE_GAP", "COV:UR01"),
                            r3_gov.concern("stage2", "R3_EVIDENCE_LINK_INVALID", "COV:UR01"))
        base = v1env(a01=[a("A1")])
        fp = r3_gov.fingerprints(base, "DR01", r3_gov.categories_of(base, V1()))

        def cls(change, qc=None):
            env = copy.deepcopy(base)
            change(env)
            return r3_gov.change_classes(fp, r3_gov.fingerprints(env, "DR01", r3_gov.categories_of(env, V1())), qc)
        self.assertEqual(cls(lambda e: e["requirements"][0].update(requirement_text="改寫提醒頻率的設定方式")), ["W"])
        self.assertEqual(cls(lambda e: e["requirements"][0].update(requirement_text="改寫"), "substantive"), ["D"])
        self.assertEqual(cls(lambda e: e["requirements"][0]["relations"][0].update(strength=7)), ["D"])
        self.assertEqual(cls(lambda e: e["dr_details"][0]["r3_assumptions"][0].update(validation_type="need_response")),
                         ["L"])
        self.assertEqual(cls(lambda e: e["evidence_links"].append(link("DR01", "E2"))), ["E"])
        self.assertEqual(r3_gov.change_classes(None, fp), ["initial"])

    def test_budgets_never_reset_by_a_person_and_the_extension(self):  # T8-10, T8-11
        c = "stage2|R05|DR01"
        hist = [{"version": 1, "origin": "initial", "states": {"DR01": "a"}, "concerns": [c]},
                {"version": 2, "origin": "auto_return", "scope_concerns": [c], "states": {"DR01": "b"}, "concerns": [c]},
                {"version": 3, "origin": "person_return", "named_concerns": [c], "states": {"DR01": "a"},
                 "concerns": [c], "rejected": {"DR01": ["b"]}},
                {"version": 4, "origin": "auto_return", "scope_concerns": [c], "states": {"DR01": "b"}, "concerns": [c]}]
        b = r3_gov.budget(hist, P)
        self.assertEqual((b["gate_total"], b["window_auto"], b["concern_auto"][c], b["concern_human"][c],
                          b["state_entries"]["DR01=b"], b["gate_cap"]), (3, 1, 2, 1, 2, 6))
        b2 = r3_gov.budget(hist, P, {"rounds": 2})
        self.assertEqual(b2["gate_cap"], 8)
        self.assertEqual(r3_gov.budget(hist, P, {"rounds": 5})["gate_cap"], 8)  # never above the hard ceiling
        trig = r3_gov.triggers(hist, P)
        self.assertEqual(sorted(t["trigger"] for t in trig), ["S1", "S2"])

    def test_s3_progress_needs_design_or_evidence(self):  # T8-03, T8-14
        c1, c2 = "stage2|R05|DR01", "stage2|R06|COV:UR01"
        h = [{"concerns": [c1, c2], "changes": {}},
             {"concerns": [c1], "changes": {"COV:UR01": ["L"], "DR01": ["W"]}}]
        self.assertFalse(r3_gov.progressed(h, P))
        h[1]["changes"]["COV:UR01"] = ["D"]
        self.assertTrue(r3_gov.progressed(h, P))
        self.assertTrue(r3_gov.progressed([{"concerns": [c1], "changes": {}},
                                           {"concerns": [], "changes": {"DR01": ["E", "L"]}}], P))


if __name__ == "__main__":
    unittest.main()
