"""Engine 0.29.0: R3-CANDIDATE-RULES-v3 (the D-17 consolidated review as the researcher decided it,
RD-R3-D17-20261203: 'OTHER 選 (a)，D-17 照建議'). Function-level and flow regression tests on synthetic records only;
DEVELOPMENT, nothing here is a person's decision.

D17-D1 (C3 / I-5) and D17-D2 (E6 / I-8) are the two defects tests/test_r3_v2_review_findings.py documents for v2 (they
stay expected failures there: a v2 run keeps its historical behaviour); here the same cases pass under v3. P-1 .. P-4
are the adopted rule improvements; OTHER (a) is in tests/test_r3_a_handover.py.
"""
import copy
import unittest

from smpf_mas import csi, r3_audit, r3_gov, r3_v2, r3_v3
from smpf_mas import r3_lifecycle as lc
from smpf_mas.agents.backends import ClaudeCodeTaskBackend, compose_prompt, llm_output_schema

from tests.test_r3_b3 import r3cfg
from tests.test_r3_gov_v2 import OFF2, OFFERED, OLD_TEXT, assessment, dr, get_base, revised, s1env, seg, x_old
from tests.test_r3_gov_v1 import v1env
from tests.test_r3_gov_v2_flows import V2Flows, v2edit


def V3(**kw):
    return r3cfg(r3_ruleset="v3", **kw)


def V2(**kw):
    return r3cfg(r3_ruleset="v2", **kw)


def codes(found):
    return sorted({f[0] for f in found})


PRIOR = [{"unit": "UR04", "segment": r3_v2.norm("能得知並找到自己的衣物"), "cited": ["E3"]}]
REWORDED = s1env("能得知且尋回自己的衣服", [seg("能得知且尋回自己的衣服", "inferred", basis="推論")], support="inferred")


def ans(key, item_id, verdict, **kw):
    return {key: [dict({"item_id": item_id, "verdict": verdict, "reason": "r"}, **kw)]}


class Ruleset(unittest.TestCase):
    def test_v3_is_v2_plus_d17(self):
        self.assertTrue(r3_v2.is_v2(V3()) and r3_gov.is_v1(V3()) and r3_v3.is_v3(V3()))
        self.assertFalse(r3_v3.is_v3(V2()))
        rec = r3_audit.ruleset_record(V3())
        self.assertEqual(rec["ruleset_id"], "R3-CANDIDATE-RULES-v3")
        self.assertTrue({"D22-V2-EXIT", "D17-V3-PRIOR-CLAIM", "P4-V3-COUNTEREVIDENCE"} <= set(rec["rules"]))
        self.assertIn("RD-R3-D17-20261203", rec["decision_id"])
        self.assertNotIn("D17-V3-PRIOR-CLAIM", r3_audit.ruleset_record(V2())["rules"])
        self.assertIn(r3_v3.COUNTER_REMOVED, r3_audit.NON_WAIVABLE)
        self.assertNotIn(r3_v3.COUNTER_REMOVED, r3_audit.PERSON_CONFIRMABLE)
        from smpf_mas import rules_r3
        self.assertEqual(rules_r3.config_problems(V3()), [])

    def test_packets_v3_add_to_v2_and_v2_is_unchanged(self):
        r2, r3 = csi.packet_rules(V2()), csi.packet_rules(V3())
        self.assertTrue(r3.endswith("+GOV1+GOV2+GOV3") and not r2.endswith("+GOV3"))
        for task in ("structure_needs", "semantic_qc", "self_check", "translate_qfd"):
            t2, _ = compose_prompt("single_llm" if task == "self_check" else "need_structurer", task, r2)
            t3, _ = compose_prompt("single_llm" if task == "self_check" else "need_structurer", task, r3)
            self.assertNotIn("R3 candidate rules v3", t2)
            self.assertIn("R3 candidate rules v3", t3)
            self.assertTrue(t3.startswith(t2[:200]))
        qc, _ = compose_prompt("quality_checker", "semantic_qc", r3)
        self.assertIn("never use `OTHER` for an evidence-fidelity", qc)
        sc, _ = compose_prompt("single_llm", "self_check", r3)
        self.assertIn("Never use `OTHER` for an evidence-fidelity", sc)
        s2 = llm_output_schema("semantic_qc", r2)["properties"]["r3_v2_assessments"]
        s3 = llm_output_schema("semantic_qc", r3)["properties"]["r3_v2_assessments"]
        self.assertNotIn("prior_claim_assessments", s2["properties"])
        self.assertTrue(set(r3_v3.ASSESSMENT_KEYS.values()) <= set(s3["required"]))
        a3 = llm_output_schema("self_check", r3)["properties"]["r3_v2_assessments"]
        self.assertEqual(a3["required"], s3["required"])  # A and B1 answer the same lists


class PriorClaimD1(unittest.TestCase):  # D17-D1 (C3 / I-5)
    def items(self, env=REWORDED):
        return r3_v3.g1_items(env, {"UR04"}, [], PRIOR, None)

    def test_reworded_claim_is_asked_and_assessed(self):
        ids = [i["item_id"] for i in self.items()]
        self.assertEqual(len([i for i in ids if i.startswith("prior_claim:UR04#")]), 1)
        self.assertIn("inference:UR04#1", ids)  # P-1: the inferred segment is judged too
        self.assertFalse(any(any(ch.isdigit() for ch in i.split("#")[1]) for i in ids if i.startswith("prior_claim")))

    def carried(self, verdict=None, current=""):
        items = self.items()
        pid = next(i["item_id"] for i in items if i["type"] == "prior_claim")
        a = ans("prior_claim_assessments", pid, verdict, current_segment=current) if verdict else None
        return r3_v3.carried_claims(PRIOR, REWORDED, {"UR04"}, [], OFFERED, a, items)

    def test_still_asserted_or_unjudged_stays_open(self):
        self.assertEqual(codes(self.carried("still_asserted", "能得知且尋回自己的衣服")), [r3_v2.CLAIM_UNSUPPORTED])
        self.assertEqual(codes(self.carried(None)), [r3_v2.CLAIM_UNSUPPORTED])
        self.assertEqual(codes(self.carried("now_supported", "能得知且尋回自己的衣服")), [r3_v2.CLAIM_UNSUPPORTED])

    def test_removed_clears_and_the_carried_content_is_stable(self):
        self.assertEqual(self.carried("removed"), [])
        f = self.carried("still_asserted", "x")[0]
        self.assertEqual(f[5], dict(PRIOR[0]))  # A's ledger of claims does not grow with a reworded copy

    def test_verbatim_claim_is_not_asked_and_stays_open(self):  # the v2 check keeps it
        env = s1env("能得知並找到自己的衣物", [seg("能得知並找到自己的衣物", "inferred", basis="推論")],
                    support="inferred")
        items = r3_v3.g1_items(env, {"UR04"}, [], PRIOR, None)
        self.assertFalse(any(i["type"] == "prior_claim" for i in items))
        self.assertEqual(codes(r3_v3.carried_claims(PRIOR, env, {"UR04"}, [], OFFERED, None, items)),
                         [r3_v2.CLAIM_UNSUPPORTED])

    def test_assessment_validation(self):
        items = self.items()
        self.assertFalse(r3_v2.validate_assessments(items, None)["complete"])
        pid = next(i["item_id"] for i in items if i["type"] == "prior_claim")
        a = {"segment_assessments": [], "criterion_wording": [{"item_id": "criterion_wording:UR04",
                                                               "criterion_only_segments": [], "reason": "r"}]}
        a.update(ans("prior_claim_assessments", pid, "removed", current_segment=""))
        a.update(ans("inference_assessments", "inference:UR04#1", "reasonable"))
        self.assertTrue(r3_v2.validate_assessments(items, a)["complete"], r3_v2.validate_assessments(items, a))
        a["inference_assessments"][0]["verdict"] = "maybe"
        self.assertEqual(r3_v2.validate_assessments(items, a)["invalid"], ["inference:UR04#1"])
        kept = r3_v2.kept_assessments(items, dict(a, inference_assessments=[]))
        self.assertIn("prior_claim_assessments", kept)


class InferenceP1(unittest.TestCase):
    def test_not_reasonable_is_partial_support(self):
        items = r3_v3.inference_items(REWORDED, {"UR04"})
        f = r3_v3.inference_findings(items, ans("inference_assessments", "inference:UR04#1", "not_reasonable"))
        self.assertEqual(codes(f), [r3_v2.CLAIM_PARTIAL])
        self.assertIn(r3_v2.CLAIM_PARTIAL, r3_audit.NON_WAIVABLE)
        self.assertEqual(r3_v3.inference_findings(items, ans("inference_assessments", "inference:UR04#1",
                                                             "reasonable")), [])


def base_full():
    base = dr(v1env(tags=[("DR01", "privacy")]), OLD_TEXT, [x_old()])
    base["dr_details"][0]["r3_assumptions"][0]["requirement_effect"]["need_fulfillment_with_safeguard"] = "full"
    base["dr_details"][0]["r3_assumptions"][0]["residual_risk"]["severity"] = "high"
    return base


def exits(env, ass, cfg, base):
    found = lc.downgrade_findings("stage2", env, get_base(base), cfg)
    return r3_v2.apply_exits(found, env, get_base(base), cfg, ass, OFF2, [], [], [])


def multi():
    env = revised()
    env["coverage"][0]["supporting_requirement_ids"] = ["DR01", "DR02"]
    return env


def e6(found):
    c = found[0][5] if found and isinstance(found[0][5], dict) else {}
    return [x for x in (c.get("redesign_exit_failed") or {}).get("A1") or [] if x.startswith("E6")]


class CoverageEffectD2(unittest.TestCase):  # D17-D2 (E6 / I-8)
    A = assessment(addressed_reasons=["critical_parameter_undecided", "residual_risk"])

    def test_v2_keeps_its_historical_gap(self):
        found, _ = exits(multi(), self.A, V2(), base_full())
        self.assertEqual(e6(found), [])

    def test_v3_asks_and_fails_e6_unless_judged_full(self):
        items = r3_v3.coverage_items(multi(), get_base(base_full()), V3(), {})
        self.assertEqual([i["item_id"] for i in items], ["coverage_effect:UR01"])
        found, _ = exits(multi(), self.A, V3(), base_full())
        self.assertTrue(e6(found), found)  # no coverage_effect answer
        a = dict(self.A, **ans("coverage_effect_assessments", "coverage_effect:UR01", "partial"))
        self.assertTrue(e6(exits(multi(), a, V3(), base_full())[0]))
        a = dict(self.A, **ans("coverage_effect_assessments", "coverage_effect:UR01", "full"))
        self.assertEqual(e6(exits(multi(), a, V3(), base_full())[0]), [])

    def test_single_dr_rule_unchanged(self):
        found, _ = exits(revised(), self.A, V3(), base_full())
        self.assertTrue(e6(found))


class CoverageP2(unittest.TestCase):
    def pair(self, lower=False, drop=False):
        base = v1env()
        base["coverage"][0]["supporting_requirement_ids"] = ["DR01", "DR02"]
        env = copy.deepcopy(base)
        if drop:
            env["coverage"][0]["supporting_requirement_ids"] = ["DR01"]
        if lower:
            env["dr_details"][1]["r3_assumptions"] = [{"assumption_id": "A9", "requirement_effect": {
                "need_fulfillment_with_safeguard": "partial"}}]
        env["r3_revision_scope"] = {"base_ref": {"key": "stage2/requirements", "version": 2}}
        return env, (lambda k, v: copy.deepcopy(base) if v == 2 else None)

    def test_core_ur_with_fewer_or_weaker_drs_is_judged(self):
        for kw, trig in (({"drop": True}, "p2:supporting_drs_reduced"), ({"lower": True},
                                                                          "p2:fulfilment_lowered:DR02")):
            env, get = self.pair(**kw)
            items = r3_v3.coverage_items(env, get, V3(), {"UR01": True})
            self.assertEqual([(i["item_id"], i["triggers"]) for i in items], [("coverage_effect:UR01", [trig])])
            self.assertEqual(codes(r3_v3.coverage_findings(items, None, env)), ["R3_COVERAGE_CORE_PARTIAL"])
            f = r3_v3.coverage_findings(items, ans("coverage_effect_assessments", "coverage_effect:UR01", "partial"),
                                        env)
            self.assertEqual((f[0][1], f[0][4]), ("escalate", True))  # the existing code and escalation
            self.assertEqual(r3_v3.coverage_findings(items, ans("coverage_effect_assessments",
                                                                "coverage_effect:UR01", "full"), env), [])

    def test_non_core_or_unchanged_is_not_asked(self):
        env, get = self.pair(drop=True)
        self.assertEqual(r3_v3.coverage_items(env, get, V3(), {"UR01": False}), [])
        env, get = self.pair()
        self.assertEqual(r3_v3.coverage_items(env, get, V3(), {"UR01": True}), [])


class RemovedCapabilityP3(unittest.TestCase):
    def test_capability_moved_to_another_dr_is_not_removed(self):
        old = dr(v1env(), OLD_TEXT, [], spec="全部住戶")
        new = revised(redesign=dict(copy.deepcopy(revised()["dr_details"][0]["redesign"]),
                                    removed_capability=[{"item_quote": "通知對象：全部住戶",
                                                         "harm_categories": ["privacy"]}]))
        new["dr_details"][1]["specification_items"] = [{"item": "通知對象：全部住戶", "value": None}]
        v2r = r3_v2.removed_capabilities(old, new, "DR01", confirmed=["通知對象：全部住戶"])
        v3r = r3_v2.removed_capabilities(old, new, "DR01", confirmed=["通知對象：全部住戶"], every_dr=True)
        self.assertTrue(v2r["通知對象：全部住戶"]["ok"])
        self.assertFalse(v3r["通知對象：全部住戶"]["ok"])
        del new["dr_details"][1]["specification_items"]
        new["dr_details"][1]["trigger_context"] = "通知全部住戶時"  # another wording elsewhere still holds a clause
        self.assertFalse(r3_v2.removed_capabilities(old, new, "DR01", confirmed=["通知對象：全部住戶"],
                                                    every_dr=True)["通知對象：全部住戶"]["ok"])


class CounterevidenceP4(unittest.TestCase):
    def pair(self, log=None):
        base = s1env("能得知此事", [seg("能得知此事", eid="E3", quote="我也想知道")])
        base["evidence_links"] = [{"target_id": "UR04", "evidence_id": "E1", "role": "counterevidence",
                                   "rationale": "r"}]
        env = copy.deepcopy(base)
        env["evidence_links"] = []
        env["r3_revision_scope"] = {"base_ref": {"key": "stage1/needs", "version": 1}}
        if log is not None:
            env["revision_log"] = log
        return env, (lambda k, v: copy.deepcopy(base) if v == 1 else None)

    def items(self, env, get):
        return [i for i in r3_v3.g1_items(env, {"UR04"}, [], [], get) if i["type"] == "counterevidence_removed"]

    def test_removal_without_reason_is_returned_never_waived(self):
        env, get = self.pair()
        items = self.items(env, get)
        self.assertEqual([i["item_id"] for i in items], ["counterevidence_removed:UR04/E1"])
        f = r3_v3.counter_findings(items, ans("counterevidence_removal_assessments",
                                              "counterevidence_removed:UR04/E1", "justified"))
        self.assertEqual((codes(f), f[0][1], f[0][4]), ([r3_v3.COUNTER_REMOVED], "return", False))

    def test_reason_and_checker_decide(self):
        env, get = self.pair([{"issue_key": "stage1:X:UR04", "applied": True,
                               "note": "UR04：E1 談的是空機器，不是反對得知衣物被移動，移除反面連結"}])
        items = self.items(env, get)
        self.assertTrue(items[0]["revision_log_reason"])
        key = "counterevidence_removed:UR04/E1"
        self.assertEqual(r3_v3.counter_findings(items, ans("counterevidence_removal_assessments", key,
                                                           "justified")), [])
        self.assertEqual(codes(r3_v3.counter_findings(items, ans("counterevidence_removal_assessments", key,
                                                                 "not_justified"))), [r3_v3.COUNTER_REMOVED])
        self.assertEqual(codes(r3_v3.counter_findings(items, None)), [r3_v3.COUNTER_REMOVED])

    def test_stage2_locations_and_no_base(self):
        base = v1env()
        base["dr_details"][0]["r3_justification"]["counterevidence_ids"] = ["E5"]
        env = copy.deepcopy(base)
        env["dr_details"][0]["r3_justification"]["counterevidence_ids"] = []
        self.assertEqual([i["item_id"] for i in r3_v3.counter_items(env, base, "stage2")],
                         ["counterevidence_removed:DR01/E5"])
        env["dr_details"][0]["r3_assumptions"] = [{"assumption_id": "A1", "evidence": {"counterevidence_ids": ["E5"]}}]
        self.assertEqual(r3_v3.counter_items(env, base, "stage2"), [])  # still carried by the DR
        self.assertEqual(r3_v3.counter_items(env, None, "stage2"), [])


class FlowsV3(V2Flows):
    def test_b1_v3_g1_qc_packet_carries_the_v3_items(self):
        folder = self.folder()
        run = self.new_b1(folder, V3())

        def inferred(task, out):
            v2edit()(task, out)
            if task == "structure_needs":
                d = out["ur_details"][0]
                d["support_type"] = "inferred"
                for s in d["r3_text_map"]:
                    s.update(kind="inferred", evidence_id=None, quote=None, basis="由證據推論")
            if task == "semantic_qc" and out["gate_id"] == "G1":
                for x in out["r3_v2_assessments"]["inference_assessments"]:
                    x.update(verdict="not_reasonable", reason="adds a claim")
        self.pump_b1(run, folder, edit=inferred)
        qc = [pk for pk in self.packets(run, "semantic_qc") if pk["inputs"]["gate_id"] == "G1"]
        self.assertIn("+GOV3", qc[0]["handbook_rules"])
        types = {i["type"] for i in qc[0]["inputs"]["r3_v2"]["assessment_items"]}
        self.assertIn("inference", types)
        rec = run.ctx.memory.view("human").get("gate/G1/semantic_qc")
        self.assertEqual(rec["r3_v2"]["ruleset_id"], "R3-CANDIDATE-RULES-v3")
        self.assertTrue(rec["r3_v2"]["validation"]["complete"])
        rep = self.last_report(run, "G1")
        partial = [i for i in rep["issues"] if i["code"] == r3_v2.CLAIM_PARTIAL and i["resolution"] == "open"]
        self.assertTrue(partial and not partial[0]["waivable"], rep["issues"])

    def test_a_v3_runs_through(self):
        folder = self.folder()
        from smpf_mas.baseline import BaselineRun
        from smpf_mas.cases import load_case
        a = BaselineRun.create(load_case(folder), ClaudeCodeTaskBackend(), V3(), self.runs)
        res = self.drive_a(a, folder, edit=v2edit())
        self.assertEqual(res["status"], "completed", res)
        own = a.ctx.memory.view("human").get("selfcheck/stage1")
        self.assertEqual(own["r3_v2"]["ruleset_id"], "R3-CANDIDATE-RULES-v3")
        pk = self.packets(a, "self_check")[0]
        self.assertIn("+GOV3", pk["handbook_rules"])


if __name__ == "__main__":
    unittest.main()
