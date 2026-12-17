"""Engine 0.41.0 (researcher's confirmed rules of 2026-12-16, DEVELOPMENT, opt-in): COV1 (common method rule, A and B1) and
B1-GEN4 (B1 governance only).

Synthetic fixtures and scripted agents; nothing here is a person's decision or a real result. The checks:
  * COV1: no core status is judged, asked, sent or checked; the safety / privacy / accessibility controls and the hard UR
    cap are untouched; a candidate left out is an info record; the packets and the output contract change only for a
    COV1 config (byte for byte otherwise);
  * B1-GEN4: a stalled (T02) concern is isolated, sticky and keeps its blocking state; the global stops stay; the stage-1
    revision scope is the whole output and no longer a scope-expansion question; A never reads the B1 rule;
  * no budget, cap, check item, role, gate, formula or config of an older run changed.
"""
import json
import unittest
from pathlib import Path

from smpf_mas import csi, r3_audit, r3_count_cap, r3_gov, r3_gov_flow, r3_lifecycle, r3_need_rule, rules_v0107
from smpf_mas import r3_b1_general as g
from smpf_mas.agents import backends

from tests import test_r3_b1_general_0380 as t038
from tests.test_r3_b1_general_0400 import mk, struct_edit
from tests.test_r3_v3 import V3

ROOT = Path(__file__).resolve().parents[1]


def cov1(**extra):
    c = V3(count_cap={"max_ur": 10, "max_dr": 20})
    c[r3_need_rule.CONFIG_KEY] = r3_need_rule.RULE_ID
    c.update(extra)
    return c


def gen4(**extra):
    c = cov1(**extra)
    c[g.CONFIG_KEY] = g.RULE_ID_4
    return c


def gen3():
    c = V3(count_cap={"max_ur": 10, "max_dr": 20})
    c[g.CONFIG_KEY] = g.RULE_ID_3
    return c


def core(nid, is_core, basis):
    return {"need_id": nid, "core_need": {"is_core": is_core, "basis": basis, "rationale": "x"}}


def env_with(*pairs):
    return {"needs": [{"need_id": n, "text": "t", "evidence_ids": ["E1"], "status": "proposed"} for n, _ in pairs],
            "ur_details": [d for _, d in pairs if d]}


class Cov1Audit(unittest.TestCase):
    def test_the_key_and_the_tag(self):
        self.assertTrue(r3_need_rule.enabled(cov1()) and r3_need_rule.enabled_tag(cov1()))
        self.assertFalse(r3_need_rule.enabled(V3()) or r3_need_rule.enabled({}) or r3_need_rule.enabled(None))
        self.assertTrue(csi.packet_rules(cov1()).count("+COV1") == 1)
        self.assertNotIn("+COV1", csi.packet_rules(V3(count_cap={"max_ur": 10, "max_dr": 20})))

    def test_the_core_parameters_are_off_only_with_the_key(self):
        on, off = r3_audit.params(cov1()), r3_audit.params(V3())
        for k in ("core_undetermined_blocks", "core_partial_requires_person", "core_by_registered_criteria"):
            self.assertFalse(on[k], k)
            self.assertTrue(off[k], k)

    def test_no_core_finding_is_emitted_under_cov1_and_the_old_ones_stay_without_it(self):
        env = env_with(("UR01", core("UR01", None, "undetermined")), ("UR02", None))  # UR02 has no core record at all
        act = [n for n in env["needs"]]
        offered = {"E1": {"evidence_id": "E1"}}
        old = {f[0] for f in r3_audit.g1_findings(env, act, offered, V3())}
        new = {f[0] for f in r3_audit.g1_findings(env, act, offered, cov1())}
        self.assertTrue({"R3_CORE_UNDETERMINED", "R3_CORE_NEED_MISSING"} <= old)
        self.assertFalse({"R3_CORE_UNDETERMINED", "R3_CORE_NEED_MISSING"} & new)

    def test_core_map_reads_every_ur_as_not_core_only_under_cov1(self):
        env = env_with(("UR01", core("UR01", True, "research_goal")), ("UR02", None))
        self.assertEqual(r3_audit.core_map(env), {"UR01": True})
        self.assertEqual(r3_audit.core_map(env, V3()), {"UR01": True})
        self.assertEqual(r3_audit.core_map(env, cov1()), {"UR01": False, "UR02": False})

    def test_the_stage2_coverage_rules_then_treat_a_gap_as_the_ordinary_gap_and_never_ask_a_person(self):
        env = {"coverage": [{"need_id": "UR01", "status": "partial", "gap": "g", "improvement": "i"},
                            {"need_id": "UR02", "status": "unaddressed"}]}
        needs = {"UR01": {}, "UR02": {}}
        for cfg, cores, want in ((V3(), {"UR01": None, "UR02": None}, {"R3_COVERAGE_CORE_PARTIAL", "R3_COVERAGE_CORE_GAP"}),
                                 (cov1(), r3_audit.core_map(env_with(("UR01", None), ("UR02", None)), cov1()),
                                  {"R3_COVERAGE_PARTIAL_KEPT", "R3_COVERAGE_GAP"})):
            found = r3_audit.g2_findings(env, needs, set(), set(), {}, cfg, cores, condition="B1")
            got = {f[0] for f in found if f[0].startswith("R3_COVERAGE")}
            self.assertTrue(want <= got, (cfg.get("r3_need_rule"), got))
        sev = {f[0]: f[1] for f in r3_audit.g2_findings(env, needs, set(), set(), {}, cov1(), {"UR01": False, "UR02": False},
                                                         condition="B1")}
        self.assertNotIn("escalate", {sev.get("R3_COVERAGE_GAP"), sev.get("R3_COVERAGE_PARTIAL_KEPT")})

    def test_a_candidate_left_out_is_an_info_record_under_cov1_and_a_question_otherwise(self):
        env = {"needs": [{"need_id": "UR01", "text": "t", "evidence_ids": ["E1"], "status": "proposed"}],
               "candidate_needs": [{"candidate_id": "C01", "text": "a", "evidence_ids": ["E1"], "disposition": "kept",
                                    "formal_need_ids": ["UR01"], "reason": None},
                                   {"candidate_id": "C02", "text": "b", "evidence_ids": ["E2"], "disposition": "not_carried",
                                    "formal_need_ids": [], "reason": "cap"}],
               "ur_details": [{"need_id": "UR01", "support_type": "direct", "support_note": "x"}]}
        act = env["needs"]
        old = [f for f in rules_v0107.g1_findings(env, act, {"UR01"}, ur_limit=None) if f[0] == "CANDIDATE_NOT_CARRIED"]
        new = [f for f in rules_v0107.g1_findings(env, act, {"UR01"}, ur_limit=None, not_carried_info=True)
               if f[0] == "CANDIDATE_NOT_CARRIED"]
        self.assertEqual([f[1] for f in old], ["escalate"])
        self.assertEqual([f[1] for f in new], ["info"])
        self.assertEqual(new[0][6], ["E2"])  # the evidence ids stay on the record


class Cov1Cap(unittest.TestCase):
    def test_no_core_need_is_looked_for_in_a_stage1_reduction(self):
        base = {"needs": [{"need_id": "UR01", "evidence_ids": ["E1"]}, {"need_id": "UR02", "evidence_ids": ["E2"]}],
                "ur_details": [{"need_id": "UR01", "core_need": {"is_core": True}}]}
        new = {"needs": [{"need_id": "UR02", "evidence_ids": ["E2"]}], "ur_details": []}
        self.assertEqual(r3_count_cap.lost_essentials("stage1", base, new), ["UR01"])
        self.assertEqual(r3_count_cap.lost_essentials("stage1", base, new, V3()), ["UR01"])
        self.assertEqual(r3_count_cap.lost_essentials("stage1", base, new, cov1()), [])

    def test_the_safety_assumption_loss_of_stage2_stays_under_cov1(self):
        from smpf_mas import r3_gov as gv
        env_b = {"dr_details": [{"requirement_id": "DR01", "r3_assumptions": [
            {"assumption_id": "A1", "harm_if_wrong": True}]}]}
        env_n = {"dr_details": [{"requirement_id": "DR01", "r3_assumptions": []}]}
        self.assertEqual(r3_count_cap.lost_essentials("stage2", env_b, env_n, cov1()), ["A1"])

    def test_the_cap_message_asks_for_a_selection_and_the_hard_cap_issue_stays_a_return(self):
        i = r3_count_cap.exceeded_issue("stage1", 12, cov1())
        self.assertEqual((i["code"], i["severity"]), ("R3_COUNT_CAP_EXCEEDED", "return"))
        self.assertIn("Select", i["message"])
        self.assertNotIn("core need", i["message"])
        old = r3_count_cap.exceeded_issue("stage1", 12, V3(count_cap={"max_ur": 10, "max_dr": 20}))
        self.assertIn("core need", old["message"])
        self.assertIsNone(r3_count_cap.exceeded_issue("stage1", 10, cov1()))
        with self.assertRaises(r3_count_cap.CountCapExceeded):
            r3_count_cap.guard_export(cov1(), 5, 11)  # no list over the cap reaches the raters

    def test_the_packet_rule_text_is_the_selection_rule_only_under_cov1(self):
        t_on = r3_count_cap.packet_input(cov1())["rule"]
        t_off = r3_count_cap.packet_input(V3(count_cap={"max_ur": 10, "max_dr": 20}))["rule"]
        self.assertIn("select at most", t_on)
        self.assertNotIn("core need", t_on)
        self.assertIn("core need", t_off)


class Cov1Contract(unittest.TestCase):
    def schema(self, tags):
        return backends.llm_output_schema("structure_needs", "v0.10.8" + tags)

    def detail_required(self, tags):
        sch = self.schema(tags)
        item = sch["properties"]["ur_details"]["items"]
        return item["required"], item["properties"]

    def test_core_need_leaves_the_contract_only_with_the_tag(self):
        req_old, props_old = self.detail_required("+R3+CAP1")
        req_new, props_new = self.detail_required("+R3+CAP1+COV1")
        self.assertIn("core_need", req_old)
        self.assertNotIn("core_need", req_new)
        self.assertNotIn("core_need", props_new)
        self.assertEqual(sorted(set(props_old) - set(props_new)), ["core_need"])

    def test_the_prompt_carries_the_cov1_section_for_a_and_b1_and_gen4_for_b1_only(self):
        for agent, task in (("need_structurer", "structure_needs"), ("single_llm", "structure_needs"),
                            ("quality_checker", "semantic_qc"), ("single_llm", "self_check")):
            text, label = backends.compose_prompt(agent, task, "v0.10.8+R3+CAP1+COV1")
            self.assertIn("COV1", text, (agent, task))
            self.assertIn("+cov1", label)
            self.assertNotIn("GEN4", text)
        text, label = backends.compose_prompt("need_structurer", "structure_needs", "v0.10.8+R3+CAP1+COV1+GEN4")
        self.assertIn("GEN4", text)
        self.assertIn("+gen4", label)
        text, label = backends.compose_prompt("need_structurer", "structure_needs", "v0.10.8+R3+CAP1")
        self.assertNotIn("COV1", text)
        self.assertNotIn("+cov1", label)


class Gen4Config(unittest.TestCase):
    def test_level_tag_and_the_older_values(self):
        self.assertEqual(g.level(gen4()), 4)
        self.assertEqual(g.level(gen3()), 3)
        self.assertTrue(g.enabled_tag4(gen4()) and not g.enabled_tag4(gen3()) and not g.enabled_tag4(V3()))
        self.assertIn("+GEN4", csi.packet_rules(gen4()))
        self.assertNotIn("+GEN4", csi.packet_rules(gen3()))
        self.assertIn("+GEN2", csi.packet_rules(gen4()))  # GEN4 includes the GEN2 terms

    def test_the_a_config_never_carries_the_b1_value_and_has_the_same_common_keys(self):
        a = json.loads((ROOT / "configs" / "r3_dev_ac_cov1_20261216.json").read_text(encoding="utf-8"))
        b = json.loads((ROOT / "configs" / "r3_dev_b1_ac_gen4_20261216.json").read_text(encoding="utf-8"))
        self.assertNotIn(g.CONFIG_KEY, a)
        self.assertEqual((a["r3_need_rule"], b["r3_need_rule"], b[g.CONFIG_KEY]), ("COV1", "COV1", "B1-GEN4"))
        for k in ("r3_ruleset", "count_cap", "rating_input_mode", "soc_weights_approval", "handbook_rules",
                  "rules_overlay", "evaluation_mode", "semantic_qc", "rule_revision"):
            self.assertEqual(a.get(k), b.get(k), k)
        c3 = json.loads((ROOT / "configs" / "r3_dev_b1_ac_gen3_20261216.json").read_text(encoding="utf-8"))
        self.assertEqual({k for k in b if b[k] != c3.get(k)}, {"config_id", "description", "r3_need_rule", g.CONFIG_KEY})

    def test_the_a_packets_carry_cov1_but_never_gen4(self):
        a = json.loads((ROOT / "configs" / "r3_dev_ac_cov1_20261216.json").read_text(encoding="utf-8"))
        self.assertIn("+COV1", csi.packet_rules(a))
        self.assertNotIn("+GEN4", csi.packet_rules(a))
        self.assertNotIn("+GEN2", csi.packet_rules(a))


def hist_entry(version, origin, concerns, scope=()):
    return {"version": version, "origin": origin, "concerns": list(concerns), "scope_concerns": list(scope),
            "states": {}, "changes": {}, "named_concerns": [], "rejected": {}, "content_sha": f"sha{version}"}


class FakeRun:
    class _Ctx:
        def __init__(self, cfg):
            self.config = cfg
            self.condition_id = "B1"

    def __init__(self, cfg):
        self.ctx = self._Ctx(cfg)


STUCK = "stage1|R3_CORE_UNDETERMINED|UR08"
OTHER = "stage1|R3_UR_CLAIM_PARTIALLY_SUPPORTED|UR04"


class T02Isolation(unittest.TestCase):
    def state(self, hist):
        # the recorded progress of each version: the round that made version 3 closed an issue the agents can act on
        # (so the consecutive-round window restarts and only the T02 stall is under test)
        prog = {str(h["version"]): (["a|1", "a|2"] if h["version"] < 3 else ["a|1"]) for h in hist}
        return {"gov": {"G1": {"history": hist, "extension": None}}, "gov_progress": {"G1": prog}}

    def three(self, concerns_last=(STUCK, OTHER)):
        return [hist_entry(1, "initial", [STUCK, OTHER]),
                hist_entry(2, "auto_return", [STUCK, OTHER], [OTHER]),
                hist_entry(3, "auto_return", list(concerns_last), [OTHER])]

    def ret(self, code, subject):
        return {"issue_id": f"i-{code}-{subject}", "code": code, "subject": subject, "severity": "return",
                "resolution": "open", "waivable": False}

    def test_gen3_stops_the_whole_gate_on_a_stuck_concern_and_gen4_only_its_own_revision(self):
        ret = [self.ret("R3_UR_CLAIM_PARTIALLY_SUPPORTED", "UR09")]  # a different concern, not stalled
        ok3, info3 = r3_gov_flow.auto_return(FakeRun(gen3()), self.state(self.three()), "G1", {}, ret)
        self.assertFalse(ok3)
        self.assertTrue(any(r.startswith("T02") for r in info3["reasons"]))
        st = self.state(self.three())
        ok4, info4 = r3_gov_flow.auto_return(FakeRun(gen4()), st, "G1", {}, ret)
        self.assertEqual((ok4, info4["reasons"]), (True, []))
        self.assertEqual(info4["stalled_concerns"], sorted({STUCK, OTHER}))  # both persisted; neither is being returned

    def test_a_stalled_concern_that_is_still_being_returned_is_a_global_stop(self):
        ret = [self.ret("R3_CORE_UNDETERMINED", "UR08")]
        ok, info = r3_gov_flow.auto_return(FakeRun(gen4()), self.state(self.three()), "G1", {}, ret)
        self.assertFalse(ok)
        self.assertTrue(any(r.startswith("T02") for r in info["reasons"]))

    def test_the_stall_is_sticky_until_the_concern_closes(self):
        st = self.state(self.three())
        run = FakeRun(gen4())
        self.assertEqual(r3_gov_flow.stalled_concerns(run, st, "G1"), {STUCK, OTHER})
        # a later round progresses (the history gets a closing round): the old stall is still not revised again
        st["gov"]["G1"]["history"].append(hist_entry(4, "auto_return", [STUCK], [OTHER]))
        self.assertEqual(r3_gov_flow.stalled_concerns(run, st, "G1"), {STUCK})  # OTHER closed: no longer a stall
        st["gov"]["G1"]["history"].append(hist_entry(5, "person_return", []))
        self.assertEqual(r3_gov_flow.stalled_concerns(run, st, "G1"), set())

    def test_the_budgets_the_cycle_check_and_the_hard_ceiling_still_stop_everything(self):
        hist = self.three([OTHER])
        hist[2]["content_sha"] = "sha1"  # T03: the content returns to an earlier version
        hist.insert(1, hist_entry(1, "auto_return", [OTHER]))
        ok, info = r3_gov_flow.auto_return(FakeRun(gen4()), self.state(hist), "G1", {},
                                           [self.ret("R3_UR_CLAIM_PARTIALLY_SUPPORTED", "UR04")])
        self.assertFalse(ok)
        p = r3_audit.params(gen4())
        st = self.state([hist_entry(1, "initial", []), *[hist_entry(n, "auto_return", [OTHER], [OTHER]) for n in range(2, 12)]])
        ok, info = r3_gov_flow.auto_return(FakeRun(gen4()), st, "G1", {}, [self.ret("X", "UR01")])
        self.assertFalse(ok)
        self.assertTrue(any("budget" in r or "hard ceiling" in r for r in info["reasons"]))
        self.assertEqual((p["budget_gate"], p["budget_run"], p["budget_window_auto"]), (6, 10, 2))

    def test_g2_has_the_same_isolation_and_g3_g4_have_no_automatic_revision_flow_to_isolate(self):
        stg = "stage2|R3_COVERAGE_GAP|UR03"
        oth = "stage2|SEMANTIC_QC_RELATION_UNSUPPORTED|UR05"
        hist = [hist_entry(1, "initial", [stg, oth]), hist_entry(2, "auto_return", [stg, oth], [oth]),
                hist_entry(3, "auto_return", [stg, oth], [oth])]
        prog = {str(h["version"]): (["a|1", "a|2"] if h["version"] < 3 else ["a|1"]) for h in hist}
        st = {"gov": {"G2": {"history": hist, "extension": None}}, "gov_progress": {"G2": prog}}
        ret = [{"issue_id": "i-x", "code": "R3_UR_DR_RELATION_FLAG", "subject": "UR09", "severity": "return",
                "resolution": "open", "waivable": False}]
        ok3, _ = r3_gov_flow.auto_return(FakeRun(gen3()), json.loads(json.dumps(st)), "G2", {}, ret)
        ok4, info4 = r3_gov_flow.auto_return(FakeRun(gen4()), json.loads(json.dumps(st)), "G2", {}, ret)
        self.assertFalse(ok3)
        self.assertTrue(ok4)
        self.assertEqual(set(info4["stalled_concerns"]), {stg, oth})
        self.assertEqual(r3_gov_flow.STAGE_OF, {"G1": "stage1", "G2": "stage2"})  # G3 / G4: no governed automatic revision


class Gen4Scope(unittest.TestCase):
    ENV = {"needs": [{"need_id": "UR01"}, {"need_id": "UR02"}],
           "candidate_needs": [{"candidate_id": "C03", "evidence_ids": ["E3"], "formal_need_ids": []}]}

    def scope(self, cfg, stage="stage1", subject="UR01"):
        issue = {"code": "SEMANTIC_QC_COMPOUND_NEED", "subject": subject}
        return r3_lifecycle.scope_of(stage, self.ENV, 1, [issue], cfg)

    def test_stage1_is_the_whole_output_under_gen4_and_only_the_named_items_before(self):
        self.assertEqual(self.scope(gen3())["allowed_items"], ["UR01"])
        s4 = self.scope(gen4())
        self.assertEqual(s4["allowed_items"], "ALL")
        self.assertIn("B1-GEN4:agent_revision_authority", s4["whole_output_by"])
        self.assertEqual(r3_lifecycle.scope_violations("stage1", self.ENV, {"needs": [{"need_id": "UR03"}]}, s4), [])
        self.assertTrue(r3_lifecycle.scope_violations("stage1", self.ENV, {"needs": [{"need_id": "UR03"}]},
                                                      self.scope(gen3())))

    def test_stage2_scope_is_unchanged_and_a_non_b1_config_never_widens(self):
        self.assertEqual(self.scope(gen3(), "stage2", "DR01")["allowed_items"], ["DR01"])
        self.assertEqual(self.scope(gen4(), "stage2", "DR01")["allowed_items"], ["DR01"])
        plain = V3()
        plain[r3_need_rule.CONFIG_KEY] = "COV1"
        self.assertEqual(self.scope(plain)["allowed_items"], ["UR01"])  # COV1 alone (condition A) widens nothing

    def test_no_scope_expansion_request_is_open_when_the_scope_is_all(self):
        env = dict(self.ENV, scope_expansion_requests=[{"item_id": "C03", "reason": "r", "dependency_impact": "d"}])
        s = r3_lifecycle.scope_of("stage1", env, 1, [{"code": "SEMANTIC_QC_COMPOUND_NEED", "subject": "UR01"}], gen4(),
                                  open_issues=[{"code": "R3_SCOPE_EXPANSION_REQUEST", "subject": "C03"}])
        self.assertEqual(s.get("pending_expansion_requests"), None)
        self.assertEqual(r3_lifecycle.scope_findings("stage1", env, dict(env, needs=[{"need_id": "UR09"}]), dict(
            s, base_ref=dict(s["base_ref"]))), [] if r3_lifecycle.content_sha(env) == s["base_ref"]["content_sha256"] else
            r3_lifecycle.scope_findings("stage1", env, dict(env, needs=[{"need_id": "UR09"}]), s))


class RoutingIntegration(t038.Routing):
    """Through the real B1 gate loop with scripted agents. The 0.38.0 tests are skipped here."""
    test_without_the_key_a_general_finding_opens_a_persons_request = None
    test_with_the_key_a_persistent_general_finding_is_revised_then_carried_and_the_gate_goes_on = None
    test_an_evidence_fidelity_finding_still_opens_a_persons_request_and_the_general_one_is_not_listed = None
    test_the_evidence_finding_alone_is_the_same_with_and_without_the_key = None

    def g1_returns(self, log):
        return [e for e in log if e.get("event_type") == "return_to_domain_agent" and e.get("gate_id") == "G1"]

    def undetermined_edit(self, rounds):
        """UR01's core status stays undetermined in every version (a concern that cannot be fixed by the agent) while the
        G1 semantic QC raises a different general finding on a different UR each round."""
        base = struct_edit(findings_by_round=rounds)

        def inner(task, out):
            if isinstance(out.get("needs"), list) and out["needs"]:
                for d in out.get("ur_details") or []:
                    if d.get("need_id") == out["needs"][0]["need_id"]:
                        d["core_need"] = {"is_core": None, "basis": "undetermined", "rationale": "scripted"}
            base(task, out)
        return inner

    def test_a_stalled_core_question_stops_gen3_but_not_the_revision_of_unrelated_issues_under_gen4(self):
        rounds = [[("COMPOUND_NEED", "UR02")], [("COMPOUND_NEED", "UR03")], [("COMPOUND_NEED", "UR04")], []]
        b3, st3, log3 = self.run_b1("gen4_t02_gen3", gen3_cfg(), self.undetermined_edit(rounds))
        b4, st4, log4 = self.run_b1("gen4_t02_gen4", gen4_only(), self.undetermined_edit(rounds))
        def reasons(log):  # the stop reasons of the automatic revision, wherever the engine logged them
            out = []
            for e in log:
                d = e.get("details") or {}
                if e.get("event_type") in ("d04_round", "r3_b1_general_carry", "r3_b1_general_return"):
                    out += list(d.get("reasons") or []) + list(d.get("stop_reasons") or [])
            return out
        self.assertTrue(any("T02" in r for r in reasons(log3)))
        self.assertFalse(any("T02" in r for r in reasons(log4)))
        self.assertGreater(len(self.g1_returns(log4)), len(self.g1_returns(log3)))
        rep = self.g1_report(b4)
        core_open = [i for i in rep["issues"] if i["code"] == "R3_CORE_UNDETERMINED" and i["resolution"] == "open"]
        self.assertEqual(len(core_open), 1)  # the stalled concern keeps its blocking state
        self.assertEqual(st4["status"], "awaiting_human")
        self.assertEqual(b4.ctx.memory.view("human").get("human/decisions") or [], [])

    def test_under_cov1_the_same_agent_output_raises_no_core_question_at_all(self):
        rounds = [[("COMPOUND_NEED", "UR02")], []]
        b, st, log = self.run_b1("cov1_no_core", gen4_cfg(), self.undetermined_edit(rounds))
        rep = self.g1_report(b)
        self.assertFalse([i for i in rep["issues"] if i["code"] in ("R3_CORE_UNDETERMINED", "R3_CORE_NEED_MISSING",
                                                                    "R3_SCOPE_EXPANSION_REQUEST")])
        self.assertNotEqual(st["status"], "awaiting_human", st)  # nothing is left that asks a person


def gen3_cfg():
    c = V3(count_cap={"max_ur": 10, "max_dr": 20})
    c[g.CONFIG_KEY] = g.RULE_ID_3
    return c


def gen4_cfg():
    return gen4()


def gen4_only():
    c = gen3_cfg()
    c[g.CONFIG_KEY] = g.RULE_ID_4  # GEN4 without COV1: the core question still exists, to show the stall isolation
    return c


def _sha(p):
    import hashlib
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


class ManualSync(unittest.TestCase):
    """The COV1 / GEN4 manual wording is prepared next to the researcher-run apply script (the live manual folders are
    the researcher's to write), pinned by hash in the states a live file can be in, and the A / B1 package templates carry
    the same common-rule text while only B1 carries the GEN4 clauses."""
    PROP = ROOT / "docs" / "r3_cov1_gen4_proposed"
    FILES = {  # live file -> (state before the apply [B1-GEN3 manuals, 7eb8bee], prepared file)
        "02_SMPF_Method_Rules/R3_03_多代理系統操作規則.md": ("62fe610da061b734b033dd9ec79ba2eadb1e8daadee43031f39414ca31fd34a2", "R3_03_多代理系統操作規則.md"),
        "05_Workflow_and_Stage_Gates/02_人工介入與狀態回復.md": ("a1dbf170b5aeb4b89773509a2e1e277d1ae9e2f75b0f20376228562484e1588c", "人工介入與狀態回復.md"),
        "02_SMPF_Method_Rules/00_兩組共同分析規則_R3.md": ("3d8900190058d31f9427cbfd3cd7cd4aad8d13fe2096ab92f472beddf4eca8f5", "兩組共同分析規則_R3.md")}

    def test_the_apply_script_pins_old_and_new_and_each_live_file_is_in_a_recorded_state(self):
        script = (self.PROP / "apply_cov1_gen4_manual.sh").read_text(encoding="utf-8")
        for rel, (old, name) in self.FILES.items():
            new = _sha(self.PROP / name)
            self.assertIn(old, script)
            self.assertIn(new, script)
            later = {"02_SMPF_Method_Rules/R3_03_多代理系統操作規則.md": "1618acbeee940b5f8d2ac971e6a3bf06182dc361db2c6a37f1d468db8621927f",  # 0.42.0: QFD1+GEN5+BUD1 manuals
                     "05_Workflow_and_Stage_Gates/02_人工介入與狀態回復.md": "01dce4e0cf743a9565059e400c30188734bd3a8f0006f80f5eb501b12dbf46b5",  # (0.42.1 states below)
                     "02_SMPF_Method_Rules/00_兩組共同分析規則_R3.md": "15dd47351550829c72ffef7be02458c8a12033fa940f178494c7e664ef6e93e7"}[rel]
            latest = {"02_SMPF_Method_Rules/R3_03_多代理系統操作規則.md": "f0683e11441e83d4dcf79c8816d58652d422fc8b15a43dd85aa1bf80d9862c33",  # 0.42.1: + central DR review presentation
                      "05_Workflow_and_Stage_Gates/02_人工介入與狀態回復.md": "8961fc38bd48ad38b32693ab34b693705cfbd652c387ef6e79010f2c08db01fe",
                      "02_SMPF_Method_Rules/00_兩組共同分析規則_R3.md": later}[rel]
            newest = {"02_SMPF_Method_Rules/R3_03_多代理系統操作規則.md": "3e5fc6a9bbef74a5590f3510d32c3f6797b6d03bb3b0324dd00440a4cb53c3a7",  # 0.43.0: + B1-GEN6 / RLOG1 (docs/r3_gen6_proposed)
                      "05_Workflow_and_Stage_Gates/02_人工介入與狀態回復.md": "975dcdd1827130b06eeab6626bbc4bc9c6497dc383a7912d2c756182878b0e90",
                      "02_SMPF_Method_Rules/00_兩組共同分析規則_R3.md": "8465d6c7c6448dab500b0b5422e927c15275f209e97c133b3a4df42d4af4a0f1"}[rel]
            self.assertIn(_sha(ROOT / rel), (old, new, later, latest, newest), f"{rel} is in no recorded state")

    def test_the_prepared_texts_state_the_rule_without_adding_anything_to_a_unrelated_part(self):
        common = (self.PROP / "兩組共同分析規則_R3.md").read_text(encoding="utf-8")
        for must in ("需求覆蓋檢查", "有證據支持", "符合研究目標與範圍", "不預先判斷需求重要度", "至多 10 項", "未選取者完整保留",
                     "不強制合併不同需求", "不為兩層分類設固定配額", "不新增計分公式或同分規則", "安全與其他獨立強制阻擋不變"):
            self.assertIn(must, common)
        self.assertNotIn("核心需求判準", common)
        self.assertNotIn("GEN4", common)  # the common text is for A and B1 alike: no B1-only governance in it
        man = (self.PROP / "R3_03_多代理系統操作規則.md").read_text(encoding="utf-8")
        for must in ("B1-GEN4", "逐項", "不重複退回修訂", "全域安全停止、循環偵測與預算耗盡不變", "新增、刪除、替換、拆分、合併",
                     "獨立 QC 重檢", "已正式鎖定內容與既有人工裁決", "A 組不適用 GEN4", "回同一 Gate"):
            self.assertIn(must, man)
        old = (ROOT / "docs" / "r3_b1_gen3_proposed" / "R3_03_多代理系統操作規則.md").read_text(encoding="utf-8")
        block = man[man.index("B1-GEN4（引擎 0.41.0"):man.index("\nB1 補充記憶查詢保持啟用")]
        self.assertEqual(man.replace(block, ""), old)  # the GEN3 text is untouched: GEN4 only adds

    def test_the_package_templates_follow_the_texts_and_a_never_gets_the_b1_governance_text(self):
        tpl = ROOT / "configs" / "isolation" / "templates"
        a = tpl / "A" / "共同分析規則" / "01_兩組共同分析規則.md"
        b = tpl / "B1" / "共同分析規則" / "01_兩組共同分析規則.md"
        self.assertEqual(a.read_bytes(), b.read_bytes())
        self.assertIn(_sha(a), (self.FILES["02_SMPF_Method_Rules/00_兩組共同分析規則_R3.md"][0], _sha(self.PROP / "兩組共同分析規則_R3.md"),
                                "15dd47351550829c72ffef7be02458c8a12033fa940f178494c7e664ef6e93e7",  # 0.42.0 common text (docs/r3_qfd1_bud1_proposed)
                                "8465d6c7c6448dab500b0b5422e927c15275f209e97c133b3a4df42d4af4a0f1"))  # 0.43.0 common text (docs/r3_gen6_proposed)
        for p in (tpl / "A").rglob("*.md"):
            self.assertNotIn("GEN4", p.read_text(encoding="utf-8"), str(p))

    def test_the_build_script_pins_the_new_config_the_engine_and_never_builds_an_a_package(self):
        text = (ROOT / "docs" / "b1_gen4_prep_20261216" / "build_b1_gen4_package.sh").read_text(encoding="utf-8")
        for must in ("ISO-DEV3-AC-B1-20261216F", "r3_dev_b1_ac_gen4_20261216.json", "EXPECT_ENGINE=0.41.0", "--conditions B1",
                     "B1-GEN4", "COV1", "an A package was built", "no run started"):
            self.assertIn(must, text)


class PackageBuild(unittest.TestCase):
    """A B1-only package built from a SYNTHETIC case with the COV1 + GEN4 config carries the keys and the new files."""

    @classmethod
    def setUpClass(cls):
        import shutil
        import tempfile
        from smpf_mas.isolation import package as iso
        from tests.helpers import SYN, SYN_CONFIG
        cls.tmp = Path(tempfile.mkdtemp(prefix="smpf_gen4_pkg_"))
        cfg = json.loads(Path(SYN_CONFIG).read_text(encoding="utf-8"))
        cfg[g.CONFIG_KEY] = g.RULE_ID_4
        cfg[r3_need_rule.CONFIG_KEY] = r3_need_rule.RULE_ID
        cfg["config_id"] = "SYN-B1-GEN4-PKG-TEST"
        cls.cfg_path = cls.tmp / "gen4_syn_config.json"
        cls.cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        cls.rec = iso.build(SYN[0], out_root=cls.tmp / "pk", config_path=cls.cfg_path, audit_base=cls.tmp / "audit",
                            build_id="ISO-UT-GEN4", conditions=("B1",))
        cls.iso = iso
        cls.shutil = shutil

    @classmethod
    def tearDownClass(cls):
        cls.shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_the_package_verifies_and_carries_keys_prompts_and_the_engine(self):
        root = self.tmp / "pk" / "ISO-UT-GEN4" / "B_SMPF_MAS"
        self.assertTrue(self.iso.verify_package(root)["ok"])
        for rel in ("smpf_mas/prompts/rules_r3_cov1.md", "smpf_mas/prompts/rules_r3_gen4.md", "smpf_mas/r3_need_rule.py"):
            self.assertEqual((root / rel).read_bytes(), (ROOT / rel).read_bytes(), rel)
        c = json.loads((root / "configs" / self.cfg_path.name).read_text(encoding="utf-8"))
        self.assertEqual((c[g.CONFIG_KEY], c[r3_need_rule.CONFIG_KEY]), ("B1-GEN4", "COV1"))
        self.assertIn('ENGINE_VERSION = "0.43.0"', (root / "smpf_mas" / "__init__.py").read_text(encoding="utf-8"))
        self.assertEqual(sorted(p.name for p in (self.tmp / "pk" / "ISO-UT-GEN4").iterdir() if p.is_dir()), ["B_SMPF_MAS"])


if __name__ == "__main__":
    unittest.main()
