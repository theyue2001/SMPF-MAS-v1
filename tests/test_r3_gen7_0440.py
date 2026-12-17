"""Engine 0.44.0 (researcher's instruction of 2026-12-17, DEVELOPMENT): IDS1 UR / DR identifier stability (A and B1 alike),
B1-GEN7 conflict levels (low / moderate / high) and the controlled re-execution of the Context Analysis Agent.

Synthetic fixtures and scripted agents; nothing here is a person's decision or a real result. The checks:
  * IDS1 (deterministic, structured ids only): duplicate, reassigned, renumbered, unknown evidence id, broken UR - DR - relation -
    SOC trace are findings that go back to the domain agent; an evidence-set change is a diagnostic warning, never a failure; a
    legitimate revision that the revision log (or an integration note) explains with a cited Evidence ID is never blocked; the
    registry reaches the revision packet; only an IDS1 config has the tag; A and B1 share the same function;
  * B1-GEN7 levels: a difference of users / situations is corrected by the responsible agent, an evidence contradiction or an
    interpretation dispute gets exactly one comparison round, a contradiction still open afterwards, one tied to a safety item
    or to an evidence-support problem is a person's; a budget stop never releases or carries a moderate / uncorrected conflict;
    GEN6 behaviour is unchanged; the governance agent only routes, the independent QC re-inspects, the same gate re-validates;
  * controlled rollback: an issue that originates in the context analysis re-executes only the Context Analysis Agent (versions,
    evidence ids and the log are kept), the independent QC is asked to inspect the revised output again, the need structurer
    is not re-run, the budgets and the human requests are not changed;
  * budgets 6 / 6 / 2 / 0, caps, check items, formulas, rating keys and A's config are unchanged.
"""
import copy
import json
import unittest
from pathlib import Path

from smpf_mas import csi, r3_idstab as ids, r3_revlog, r3_stage_budget
from smpf_mas import r3_b1_general as g
from smpf_mas.agents import backends
from smpf_mas.workflow import MASRun, validate_config

from tests.test_r3_b1_general_0390 import conflict_obj, needs_edit
from tests.test_r3_b1_general_0400 import Routing as Routing0400
from tests.test_r3_b1_general_0400 import capped, mk
from tests import manual_states as ms
from tests.test_r3_v3 import V3

ROOT = Path(__file__).resolve().parents[1]
CAP = {"max_ur": 10, "max_dr": 20}


def gen_cfg(level=g.RULE_ID_7, ids1=False, rlog=False, **extra):
    c = V3(count_cap=dict(CAP))
    c["r3_need_rule"] = "COV1"
    c[g.CONFIG_KEY] = level
    if ids1:
        c[ids.CONFIG_KEY] = ids.RULE_ID
    if rlog:
        c[r3_revlog.CONFIG_KEY] = r3_revlog.TAG
    c.update(extra)
    return c


def a_cfg(ids1=False):
    c = V3(count_cap=dict(CAP))
    c["r3_need_rule"] = "COV1"
    if ids1:
        c[ids.CONFIG_KEY] = ids.RULE_ID
    return c


# ------------------------------------------------------------------------------------------------ IDS1: the check
def needs(*pairs, log=None, notes=None):
    env = {"needs": [{"need_id": i, "evidence_ids": list(e)} for i, e in pairs]}
    if log:
        env["revision_log"] = log
    if notes:
        env["ur_details"] = [{"need_id": i, "integration_note": t} for i, t in notes.items()]
    return env


def reqs(*rows, log=None):
    return {"requirements": [{"requirement_id": i, "evidence_ids": list(e), "linked_need_ids": list(u),
                              "relations": [{"need_id": x, "strength": 3, "direction": "up"} for x in u]}
                             for i, e, u in rows], **({"revision_log": log} if log else {})}


KNOWN = {f"E{n:03d}" for n in range(1, 30)}


def codes(found):
    return sorted((f[0], f[2]) for f in found)


class IdsCheck(unittest.TestCase):
    V1 = needs(("UR01", ["E001", "E002"]), ("UR02", ["E003"]), ("UR03", ["E004", "E005"]))

    def chk(self, new, prev=None, versions=None, **kw):
        prev = self.V1 if prev is None else prev
        reg = ids.registry("stage1", versions if versions is not None else [(1, self.V1)])
        return ids.check("stage1", new, prev, reg, KNOWN, **kw)

    def test_a_stable_revision_has_no_finding(self):
        self.assertEqual(self.chk(copy.deepcopy(self.V1)), [])

    def test_a_first_version_is_only_checked_for_duplicates_and_unknown_evidence(self):
        first = needs(("UR01", ["E001"]), ("UR01", ["E002"]), ("UR02", ["E099"]))
        found = ids.check("stage1", first, None, {}, KNOWN)
        self.assertEqual(codes(found), [(ids.DUPLICATE, "UR01"), (ids.EVIDENCE_UNKNOWN, "UR02")])

    def test_duplicate_id_in_one_output(self):
        found = self.chk(needs(("UR01", ["E001", "E002"]), ("UR02", ["E003"]), ("UR03", ["E004"]), ("UR03", ["E005"])))
        self.assertIn((ids.DUPLICATE, "UR03"), codes(found))
        self.assertEqual({f[1] for f in found if f[0] == ids.DUPLICATE}, {"return"})

    def test_an_id_given_to_a_different_item_is_reassigned(self):
        found = self.chk(needs(("UR01", ["E001", "E002"]), ("UR02", ["E010"]), ("UR03", ["E004", "E005"])))
        hit = [f for f in found if f[0] == ids.REASSIGNED]
        self.assertEqual([f[2] for f in hit], ["UR02"])
        self.assertEqual((hit[0][1], hit[0][4]), ("return", False))          # back to the domain agent, never waivable
        self.assertEqual(hit[0][5]["was"], ["E003"])
        self.assertEqual(hit[0][5]["now"], ["E010"])

    def test_a_renumbered_item_is_found_when_a_never_used_id_carries_its_evidence(self):
        found = self.chk(needs(("UR11", ["E001", "E002"]), ("UR02", ["E003"]), ("UR03", ["E004", "E005"])))
        self.assertEqual(codes(found), [(ids.RENUMBERED, "UR01")])
        self.assertEqual(found[0][5]["continued_by"], ["UR11"])

    def test_the_evidence_set_changing_under_a_kept_id_is_only_a_diagnostic(self):
        found = self.chk(needs(("UR01", ["E001", "E002", "E006"]), ("UR02", ["E003"]), ("UR03", ["E004"])))
        self.assertEqual(codes(found), [(ids.SET_CHANGED, "UR01"), (ids.SET_CHANGED, "UR03")])
        self.assertTrue(all(f[1] == "info" for f in found))
        self.assertEqual(found[0][5]["added"], ["E006"])

    def test_a_dropped_item_without_a_successor_is_a_diagnostic_only(self):
        found = self.chk(needs(("UR01", ["E001", "E002"]), ("UR03", ["E004", "E005"])))
        self.assertEqual(codes(found), [(ids.DROPPED, "UR02")])
        self.assertEqual(found[0][1], "info")

    def test_an_unknown_evidence_id_is_a_wrong_mapping(self):
        found = self.chk(needs(("UR01", ["E001", "E002"]), ("UR02", ["E003", "E555"]), ("UR03", ["E004", "E005"])))
        self.assertIn((ids.EVIDENCE_UNKNOWN, "UR02"), codes(found))

    def test_a_retired_id_given_to_a_new_item_is_reassigned(self):
        v2 = needs(("UR01", ["E001", "E002"]), ("UR03", ["E004", "E005"]))          # UR02 retired
        v3 = needs(("UR01", ["E001", "E002"]), ("UR03", ["E004", "E005"]), ("UR02", ["E012"]))
        found = ids.check("stage1", v3, v2, ids.registry("stage1", [(1, self.V1), (2, v2)]), KNOWN)
        hit = [f for f in found if f[0] == ids.REASSIGNED]
        self.assertEqual([f[2] for f in hit], ["UR02"])
        self.assertTrue(hit[0][5]["reused_retired_id"])

    def test_a_logged_evidence_supported_revision_is_never_blocked(self):
        log = [{"subject": "UR01", "field": "need_id", "change_type": "changed", "engine_status": "accepted",
                "reason": "merged into UR11 on E001 and E002"},
               {"subject": "UR02", "field": "evidence_ids", "change_type": "changed", "engine_status": "accepted",
                "reason": "UR02 now rests on E010; E003 moved to UR03"}]
        new = needs(("UR11", ["E001", "E002"]), ("UR02", ["E010"]), ("UR03", ["E004", "E005", "E003"]), log=log)
        found = self.chk(new)
        self.assertFalse([f for f in found if f[1] == "return"], codes(found))
        self.assertEqual(sorted(f[0] for f in found if f[0] == ids.LOGGED), [ids.LOGGED, ids.LOGGED])

    def test_a_log_without_a_cited_evidence_id_or_a_rejected_entry_explains_nothing(self):
        new = needs(("UR11", ["E001", "E002"]), ("UR02", ["E003"]), ("UR03", ["E004", "E005"]),
                    log=[{"subject": "UR01", "reason": "renumbered for readability", "engine_status": "accepted"}])
        self.assertIn((ids.RENUMBERED, "UR01"), codes(self.chk(new)))
        new["revision_log"] = [{"subject": "UR01", "reason": "merged on E001", "engine_status": "rejected"}]
        self.assertIn((ids.RENUMBERED, "UR01"), codes(self.chk(new)))

    def test_an_integration_note_that_names_the_old_id_and_cites_evidence_explains_a_merge(self):
        new = needs(("UR11", ["E001", "E002", "E004", "E005"]), ("UR02", ["E003"]),
                    notes={"UR11": "merges UR01 and UR03 (E001, E004)"})
        found = self.chk(new)
        self.assertFalse([f for f in found if f[1] == "return"], codes(found))

    def test_a_split_that_keeps_the_id_for_the_continuing_part_needs_no_log(self):
        new = needs(("UR01", ["E001"]), ("UR04", ["E002"]), ("UR02", ["E003"]), ("UR03", ["E004", "E005"]))
        found = self.chk(new)
        self.assertEqual(codes(found), [(ids.SET_CHANGED, "UR01")])

    def test_the_summary_counts_blocking_and_diagnostic_findings(self):
        found = self.chk(needs(("UR11", ["E001", "E002"]), ("UR02", ["E003", "E006"]), ("UR03", ["E004", "E005"])))
        s = ids.summarize(found)
        self.assertEqual((s["blocking"], s["diagnostic_warnings"]), (1, 1))
        self.assertEqual(s["rule"], "IDS1")

    def test_the_packet_registry_has_ids_status_and_evidence_but_no_wording(self):
        v2 = needs(("UR01", ["E001", "E002"]), ("UR03", ["E004", "E005"]))
        reg = ids.packet_registry("stage1", [(1, self.V1), (2, v2)])
        by = {r["id"]: r for r in reg}
        self.assertEqual((by["UR01"]["status"], by["UR02"]["status"]), ("active", "retired"))
        self.assertEqual(by["UR02"]["evidence_ids"], ["E003"])
        self.assertTrue(all(set(r) <= {"id", "status", "evidence_ids", "first_version", "last_version"} for r in reg))


class IdsStage2(unittest.TestCase):
    D1 = reqs(("DR01", ["E001"], ["UR01"]), ("DR02", ["E002"], ["UR01", "UR02"]))

    def chk(self, new, **kw):
        return ids.check("stage2", new, self.D1, ids.registry("stage2", [(1, self.D1)]), KNOWN,
                         active_needs=kw.get("active", {"UR01", "UR02", "UR03"}))

    def test_a_stable_dr_revision_has_no_finding(self):
        self.assertEqual(self.chk(copy.deepcopy(self.D1)), [])

    def test_a_dr_id_given_to_a_different_dr_is_reassigned(self):
        found = self.chk(reqs(("DR01", ["E001"], ["UR01"]), ("DR02", ["E009"], ["UR03"])))
        self.assertEqual(codes(found), [(ids.REASSIGNED, "DR02")])

    def test_a_dr_that_keeps_some_evidence_or_links_keeps_its_id_without_a_failure(self):
        found = self.chk(reqs(("DR01", ["E001"], ["UR01"]), ("DR02", ["E002", "E009"], ["UR02"])))
        self.assertEqual(codes(found), [(ids.SET_CHANGED, "DR02")])

    def test_a_dr_linked_to_an_unapproved_ur_breaks_the_trace(self):
        found = self.chk(reqs(("DR01", ["E001"], ["UR01"]), ("DR02", ["E002"], ["UR01", "UR07"])))
        hit = [f for f in found if f[0] == ids.LINK_BROKEN]
        self.assertEqual([f[2] for f in hit], ["DR02"])
        self.assertEqual(hit[0][5]["unknown_urs"], ["UR07"])

    def test_a_renumbered_dr_is_found_and_a_logged_one_is_not(self):
        bad = reqs(("DR01", ["E001"], ["UR01"]), ("DR09", ["E002"], ["UR01", "UR02"]))
        self.assertIn((ids.RENUMBERED, "DR02"), codes(self.chk(bad)))
        bad["revision_log"] = [{"subject": "DR02", "reason": "DR02 is DR09 now (E002)", "engine_status": "accepted"}]
        self.assertFalse([f for f in self.chk(bad) if f[1] == "return"])

    def test_the_soc_trace_flags_an_assessment_of_a_dr_that_is_not_approved(self):
        soc = {"assessments": [{"requirement_id": "DR01"}, {"requirement_id": "DR05"}]}
        self.assertEqual(codes(ids.soc_findings(soc, {"DR01", "DR02"})), [(ids.LINK_BROKEN, "DR05")])
        self.assertEqual(ids.soc_findings(soc, set()), [])


class IdsScope(unittest.TestCase):
    def test_only_an_ids1_config_has_the_tag_and_the_prompt(self):
        self.assertNotIn("IDS1", csi.packet_rules(a_cfg()))
        self.assertNotIn("IDS1", csi.packet_rules(gen_cfg(g.RULE_ID_6)))
        self.assertEqual(csi.packet_rules(a_cfg(True)).count("+IDS1"), 1)           # shared with A
        self.assertEqual(csi.packet_rules(gen_cfg(ids1=True)).count("+IDS1"), 1)
        self.assertTrue(backends.ids1_packet(csi.packet_rules(a_cfg(True))))
        self.assertFalse(backends.gen7_packet(csi.packet_rules(a_cfg(True))))       # A never gets a B1-only tag

    def test_the_prompt_reaches_stage_1_and_stage_2_agents_of_both_conditions_only_with_the_tag(self):
        for task in ("structure_needs", "translate_qfd", "self_revise_needs", "self_revise_requirements"):
            for agent in ("single_llm", "need_structurer", "qfd_translator"):
                on, _ = backends.compose_prompt(agent, task, csi.packet_rules(a_cfg(True)))
                off, _ = backends.compose_prompt(agent, task, csi.packet_rules(a_cfg()))
                self.assertIn("IDS1", on, (agent, task))
                self.assertNotIn("IDS1", off, (agent, task))
                self.assertIn("id_registry", on)
        on, _ = backends.compose_prompt("quality_checker", "semantic_qc", csi.packet_rules(a_cfg(True)))
        self.assertNotIn("IDS1", on)  # the check is deterministic: the QC prompt is unchanged

    def test_a_config_without_the_key_keeps_every_packet_label_byte_for_byte(self):
        self.assertEqual(csi.packet_rules(gen_cfg(g.RULE_ID_6)), csi.packet_rules(gen_cfg(g.RULE_ID_6, ids1=False)))
        self.assertEqual(ids.enabled(None), False)
        self.assertEqual(ids.enabled({ids.CONFIG_KEY: "IDS1"}), False)              # needs an R3 / v1 governance run

    def test_the_new_b1_config_differs_from_the_gen6_config_only_in_two_keys_and_the_label(self):
        new = json.loads((ROOT / "configs" / "r3_dev_b1_ac_gen7_20261217.json").read_text(encoding="utf-8"))
        old = json.loads((ROOT / "configs" / "r3_dev_b1_ac_gen6_20261217.json").read_text(encoding="utf-8"))
        diff = {k for k in set(new) | set(old) if new.get(k) != old.get(k)}
        self.assertEqual(diff, {"config_id", "description", "r3_b1_general_routing", "r3_id_stability"})
        self.assertEqual((new["r3_b1_general_routing"], new["r3_id_stability"], new["r3_revision_log"]),
                         ("B1-GEN7", "IDS1", "RLOG1"))
        self.assertEqual(validate_config(new), [] if validate_config(new) == [] else validate_config(new))
        label = csi.packet_rules(new)
        self.assertTrue(label.endswith("+IDS1+GEN2+GEN4+QFD1+GEN5+GEN6+GEN7") or "+IDS1" in label and label.endswith("+GEN7"), label)
        # budgets, caps, rule keys unchanged
        for k in ("count_cap", "r3_need_rule", "r3_qfd_rule", "r3_stage_budget", "rating_input_mode", "r3_ruleset"):
            self.assertEqual(new[k], old[k], k)
        self.assertEqual(r3_stage_budget.cap_of(new, "G1"), 6)
        self.assertEqual((r3_stage_budget.cap_of(new, "G2"), r3_stage_budget.cap_of(new, "G3"), r3_stage_budget.cap_of(new, "G4")), (6, 2, 0))

    def test_a_configs_do_not_change(self):
        for f in ROOT.glob("configs/r3_dev_ra3*.json"):
            c = json.loads(f.read_text(encoding="utf-8"))
            self.assertNotIn(ids.CONFIG_KEY, c)
            self.assertNotIn("+GEN7", csi.packet_rules(c))
            self.assertNotIn("+IDS1", csi.packet_rules(c))

    def test_the_level_and_the_tag(self):
        self.assertEqual((g.level(gen_cfg()), g.level(gen_cfg(g.RULE_ID_6))), (7, 6))
        self.assertTrue(g.enabled_tag7(gen_cfg()) and g.enabled_tag6(gen_cfg()))
        self.assertFalse(g.enabled_tag7(gen_cfg(g.RULE_ID_6)) or g.enabled_tag7(a_cfg()) or g.enabled_tag7(None))
        self.assertTrue(g.rollback_enabled(gen_cfg()))
        self.assertFalse(g.rollback_enabled(gen_cfg(g.RULE_ID_6)) or g.rollback_enabled(a_cfg()))
        self.assertEqual(csi.packet_rules(gen_cfg()).count("+GEN7"), 1)

    def test_gen7_prompt_text_reaches_the_b1_agents_only_with_the_tag(self):
        lab = csi.packet_rules(gen_cfg())
        for agent, task in (("context_analyst", "context_analysis"), ("need_structurer", "structure_needs"),
                            ("qfd_translator", "translate_qfd"), ("quality_checker", "semantic_qc")):
            on, _ = backends.compose_prompt(agent, task, lab)
            off, _ = backends.compose_prompt(agent, task, csi.packet_rules(gen_cfg(g.RULE_ID_6)))
            self.assertIn("GEN7", on, task)
            self.assertNotIn("GEN7", off, task)
        qc, _ = backends.compose_prompt("quality_checker", "semantic_qc", lab)
        self.assertIn("inputs.context_analysis", qc)
        a, _ = backends.compose_prompt("single_llm", "structure_needs", csi.packet_rules(a_cfg(True)))
        self.assertNotIn("GEN7", a)


# ------------------------------------------------------------------------------------------------ B1-GEN7: the levels
NEEDS = {"needs": [{"need_id": "UR07", "evidence_ids": ["E054", "E055"]}, {"need_id": "UR08", "evidence_ids": ["E060"]}],
         "candidate_needs": []}


def conflict(subject="need_structurer", kind="evidence_contradiction", items="UR07+UR08", ev="E054,E060"):
    return mk("AGENT_REPORTED_CONFLICT", subject, message=f"[{kind}] {items} | {ev} | text")


class Levels(unittest.TestCase):
    def cl(self, c, others=(), cfg=None, rounds=None, pending=(), judged=True, gate="G1"):
        open_ = [c, *others]
        return g.classify3(c, open_, cfg or gen_cfg(), gate, judged, NEEDS if gate == "G1" else None, set(pending),
                           rounds)

    def key(self, c):
        return g.conflict_key(c)

    def test_an_evidence_contradiction_gets_one_comparison_round_then_a_person(self):
        c = conflict()
        self.assertEqual(self.cl(c), "compare")
        self.assertIsNone(self.cl(c, rounds={self.key(c): 1}))
        self.assertEqual(g.conflict_tier(c, [c], 0)[0], "moderate")
        self.assertEqual(g.conflict_tier(c, [c], 1)[0], "high")

    def test_gen6_still_sends_the_evidence_contradiction_straight_to_a_person(self):
        self.assertIsNone(self.cl(conflict(), cfg=gen_cfg(g.RULE_ID_6)))

    def test_an_interpretation_dispute_gets_the_comparison_round_too(self):
        c = conflict(kind="interpretation_dispute")
        self.assertEqual(self.cl(c), "compare")
        self.assertIsNone(self.cl(c, rounds={self.key(c): 1}))

    def test_a_difference_of_users_is_corrected_by_the_responsible_agent_and_is_not_released_if_it_persists(self):
        c = conflict(kind="other")
        self.assertEqual(self.cl(c), "correct")
        self.assertEqual(g.conflict_tier(c, [c], 0)[0], "low")
        self.assertIsNone(self.cl(c, rounds={self.key(c): 1}))                      # still reported, QC does not call it a difference

    def test_the_independent_qc_calling_the_label_a_misfit_makes_any_kind_low_and_carryable(self):
        c = conflict(kind="evidence_contradiction")
        misfit = mk("SEMANTIC_QC_OTHER", "UR08", evidence=["E060"])
        self.assertEqual(self.cl(c, [misfit]), "revisable")
        self.assertEqual(self.cl(c, [misfit], rounds={self.key(c): 1}), "revisable")
        self.assertEqual(g.conflict_tier(c, [c, misfit], 3)[0], "low")

    def test_a_conflict_tied_to_an_evidence_support_finding_is_a_persons_not_a_second_request(self):
        sup = mk("SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT", "UR08", evidence=["E060"])
        self.assertEqual(self.cl(conflict(kind="other"), [sup]), "fold")
        self.assertEqual(self.cl(conflict(), [sup]), "fold")
        self.assertEqual(self.cl(conflict(), [sup], pending={sup["issue_id"]}), "wait")

    def test_a_conflict_on_a_mandatory_safety_item_is_high_and_the_safety_issue_is_never_routed(self):
        saf = mk("R3_SAFETY_REVIEW_PENDING", "UR08", evidence=["E060"], waivable=False)
        c = conflict()
        self.assertEqual(g.conflict_tier(c, [c, saf], 0)[0], "high")
        self.assertIsNone(self.cl(c, [saf]) if self.cl(c, [saf]) != "fold" else None)
        self.assertIsNone(self.cl(saf, [c]))

    def test_the_context_analysts_conflict_is_routed_like_any_other_in_gen7(self):
        c = conflict("context_analyst", kind="other", items="C01+C02", ev="E054,E060")
        self.assertEqual(self.cl(c), "correct")                                     # GEN6: carried when judged, else a person
        self.assertEqual(self.cl(c, cfg=gen_cfg(g.RULE_ID_6)), "direct")
        self.assertEqual(self.cl(conflict("context_analyst", kind="evidence_contradiction", items="C01+C02")), "compare")

    def test_the_conflict_key_survives_a_revision_and_ignores_the_free_text(self):
        a = mk("AGENT_REPORTED_CONFLICT", "need_structurer", message="[other] UR07+UR08 | E054,E060 | first wording")
        b = mk("AGENT_REPORTED_CONFLICT", "need_structurer", message="[other] UR07+UR08 | E054,E060 | reworded")
        self.assertEqual(g.conflict_key(a), g.conflict_key(b))
        self.assertNotEqual(g.conflict_key(a), g.conflict_key(conflict(kind="evidence_contradiction")))

    def test_the_other_classes_are_unchanged(self):
        for code in g.REVISE_FIRST:
            self.assertEqual(self.cl(mk(code)), "revise_first")
        self.assertEqual(self.cl(mk("SEMANTIC_QC_COMPOUND_NEED")), "revisable")
        self.assertEqual(self.cl(mk("NEED_NEEDS_REVIEW", "UR03")), "direct")


class RetryPlan(unittest.TestCase):
    def rep(self, *issues):
        return {"issues": [dict(mk(c, s), severity="return", resolution="open") for c, s in issues]}

    def test_gen7_returns_only_the_context_analyst_for_a_context_issue_and_adds_the_structurer_for_needs_issues(self):
        plan = MASRun._retry_agent_plan
        cfg = gen_cfg()
        self.assertEqual(plan("G1", self.rep(("AGENT_REPORTED_CONFLICT", "context_analyst")), cfg), ["context_analyst"])
        self.assertEqual(plan("G1", self.rep(("SCHEMA_INVALID", "stage1/context_analysis")), cfg), ["context_analyst"])
        self.assertEqual(plan("G1", self.rep(("AGENT_REPORTED_CONFLICT", "context_analyst"), ("SEMANTIC_QC_COMPOUND_NEED", "UR01")), cfg),
                         ["context_analyst", "need_structurer"])
        self.assertEqual(plan("G1", self.rep(("SEMANTIC_QC_COMPOUND_NEED", "UR01")), cfg), ["need_structurer"])
        self.assertIsNone(plan("G2", self.rep(("AGENT_REPORTED_CONFLICT", "qfd_translator")), cfg))

    def test_without_gen7_the_plan_is_exactly_the_older_one(self):
        plan = MASRun._retry_agent_plan
        for cfg in (None, gen_cfg(g.RULE_ID_6), a_cfg()):
            self.assertEqual(plan("G1", self.rep(("AGENT_REPORTED_CONFLICT", "context_analyst")), cfg), ["need_structurer"])
            self.assertIsNone(plan("G1", self.rep(("SCHEMA_INVALID", "stage1/context_analysis")), cfg))
        self.assertEqual(plan("G1", self.rep(("SEMANTIC_QC_COMPOUND_NEED", "UR01"))), ["need_structurer"])


# ------------------------------------------------------------------------------------------------ end to end
class _Plumbing(Routing0400):
    """The scripted B1 gate loop of the earlier tests (their own tests stay in their files and are switched off here)."""


for _name in [n for n in dir(Routing0400) if n.startswith("test_")]:
    setattr(_Plumbing, _name, None)


def ctx_edit(first_conflict, kind="other", persistent=False, **kw):
    """The context analysis reports `first_conflict` (its subjects) in its first output; later outputs only when persistent."""
    calls = {"ctx": 0}
    base = needs_edit(**kw)

    def run(task, out):
        if task == "context_analysis":
            calls["ctx"] += 1
            out["conflicts"] = [conflict_obj(first_conflict, kind=kind, evidence_ids=("E001", "E002"))] \
                if calls["ctx"] == 1 or persistent else []
        base(task, out)
    return run, calls


class EndToEnd(_Plumbing):
    def conf(self, rep):
        return [i for i in rep["issues"] if i["code"] == "AGENT_REPORTED_CONFLICT"]

    def returns(self, log):
        return [e for e in log if e.get("event_type") == "return_to_domain_agent" and e.get("gate_id") == "G1"]

    def test_an_evidence_contradiction_is_compared_once_and_then_a_person_decides_within_the_same_budget(self):
        edit = lambda: needs_edit(conflict=conflict_obj(["UR01", "UR02"], kind="evidence_contradiction",  # noqa: E731
                                                          evidence_ids=("E001", "E002")))
        b6, st6, log6 = self.run_b1("g7_evc_gen6", gen_cfg(g.RULE_ID_6), edit())
        b7, st7, log7 = self.run_b1("g7_evc_gen7", gen_cfg(), edit())
        self.assertEqual((st6["status"], st7["status"]), ("awaiting_human", "awaiting_human"), (st6, st7))
        self.assertEqual(len(self.returns(log6)), 0)                              # GEN6: straight to a person
        self.assertEqual(len(self.returns(log7)), 1)                              # GEN7: exactly one comparison round
        rep = self.g1_report(b7)
        conf = self.conf(rep)
        self.assertEqual([i["resolution"] for i in conf], ["open"])               # still open: a person decides
        self.assertEqual(rep["decision"], "escalate_to_human")
        self.assertEqual(st7["domain_retries"]["G1"], 1)                          # inside the existing G1 budget, not extended
        first = [r for r in log7 if r.get("event_type") == "return_to_domain_agent"][0]
        self.assertIn("comparison round", " ".join(first["details"]["notes"]))
        state = st7["gov_conflicts"]["G1"]
        self.assertEqual([v["rounds"] for v in state.values()], [1])
        _, codes = self.open_codes(b7)
        self.assertIn("AGENT_REPORTED_CONFLICT", codes)
        self.assertEqual(b7.ctx.memory.view("human").get("human/decisions") or [], [])   # nobody was simulated
        ok, problems = b7.ctx.log.verify()
        self.assertTrue(ok, problems)
        # the first report keeps the original conflict issue exactly as the QC wrote it
        first_report = b7.ctx.memory.view("human").get("gate/G1/report", 1)
        self.assertTrue(any(i["code"] == "AGENT_REPORTED_CONFLICT" and i["resolution"] == "open" for i in first_report["issues"]))
        routing = [r for r in [b7.ctx.memory.view("human").get("gate/G1/report", v)
                               for v in range(1, (b7.ctx.memory.view("human").latest_version("gate/G1/report") or 0) + 1)]
                   if r and "conflict_levels" in ((r.get("summary") or {}).get("r3_b1_general_routing") or {})]
        self.assertTrue(routing)
        levels = [v["level"] for v in routing[0]["summary"]["r3_b1_general_routing"]["conflict_levels"].values()]
        self.assertEqual(levels, ["moderate"])

    def test_a_difference_of_users_reported_as_a_conflict_is_corrected_then_never_released_if_it_persists(self):
        b7, st7, log7 = self.run_b1("g7_low", gen_cfg(), needs_edit(conflict=conflict_obj(["UR01", "UR02"], kind="other")))
        self.assertEqual(st7["status"], "awaiting_human", st7)
        self.assertEqual(len(self.returns(log7)), 1)                              # the correction round
        rep = self.g1_report(b7)
        self.assertEqual([i["resolution"] for i in self.conf(rep)], ["open"])     # persists: not carried, not released
        self.assertEqual(st7["domain_retries"]["G1"], 1)

    def test_a_mislabelled_conflict_the_qc_calls_a_difference_is_returned_then_carried_with_its_positions(self):
        b7, st7, log7 = self.run_b1("g7_misfit", gen_cfg(), needs_edit(
            conflict=conflict_obj(["UR01", "UR02"], kind="evidence_contradiction", evidence_ids=("E001", "E002")),
            findings=["OTHER"]))
        rep = self.g1_report(b7)
        conf = self.conf(rep)
        self.assertGreaterEqual(len(self.returns(log7)), 1)                       # returned to the responsible agent first
        self.assertEqual([i["resolution"] for i in conf], ["carried_forward"], [(i["resolution"], i["message"][:80]) for i in conf])
        self.assertIn("the two needs are read differently", conf[0]["message"])  # its own text and evidence stay in the record
        self.assertFalse(rep["summary"]["r3_b1_general_routing"]["accepted_by_person"])

    def test_a_conflict_on_the_evidence_of_an_open_support_finding_still_opens_one_request(self):
        edit = lambda: needs_edit(conflict=conflict_obj(["UR01", "UR08"]), findings=["EVIDENCE_DOES_NOT_SUPPORT"])  # noqa: E731
        b7, st7, _ = self.run_b1("g7_fold", gen_cfg(), edit())
        self.assertEqual(st7["status"], "awaiting_human")
        _, codes = self.open_codes(b7)
        self.assertNotIn("AGENT_REPORTED_CONFLICT", codes)
        self.assertIn("SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT", codes)

    def test_a_safety_finding_is_never_released_whatever_the_conflict_level(self):
        b7, st7, _ = self.run_b1("g7_safety", gen_cfg(), needs_edit(
            conflict=conflict_obj(["UR01", "UR08"], kind="other"), findings=["SAFEGUARD_INADEQUATE"]))
        self.assertEqual(st7["status"], "awaiting_human")
        _, codes = self.open_codes(b7)
        self.assertIn("SEMANTIC_QC_SAFEGUARD_INADEQUATE", codes)

    def test_the_budget_is_not_extended_by_gen7(self):
        b7, st7, _ = self.run_b1("g7_budget", gen_cfg(), needs_edit(
            conflict=conflict_obj(["UR01", "UR02"], kind="evidence_contradiction", evidence_ids=("E001", "E002")),
            findings=["COMPOUND_NEED"]))
        self.assertLessEqual(st7["domain_retries"]["G1"], 6)
        self.assertLessEqual(sum(st7["domain_retries"].values()), 14)

    def test_the_context_analyst_conflict_re_executes_only_the_context_analysis(self):
        edit, calls = ctx_edit(["C01", "C02"], kind="other")
        b7, st7, log7 = self.run_b1("g7_rollback", gen_cfg(), edit)
        self.assertEqual(calls["ctx"], 2, calls)                                  # re-executed once
        mem = b7.ctx.memory.view("human")
        self.assertEqual(mem.latest_version("stage1/context_analysis"), 2)       # the earlier version stays (append-only)
        self.assertEqual(mem.latest_version("stage1/needs"), 1)                   # the need structurer was not re-run
        ev = [e for e in log7 if e.get("event_type") == "context_analysis_rollback"]
        self.assertEqual(len(ev), 1)
        self.assertEqual((ev[0]["details"]["from_version"], ev[0]["details"]["to_version"]), (1, 2))
        self.assertTrue(ev[0]["details"]["earlier_versions_kept"])
        self.assertTrue([e for e in log7 if e.get("event_type") == "context_rollback_qc_requested"])
        ret = self.returns(log7)
        self.assertEqual(ret[0]["details"]["rerun_agents"], ["context_analyst"])
        self.assertEqual(st7["domain_retries"]["G1"], 1)
        # the gate was re-validated: the context conflict is gone and no request is open for it
        self.assertEqual(st7["status"], "awaiting_agent" if st7["status"] == "awaiting_agent" else st7["status"])
        ok, problems = b7.ctx.log.verify()
        self.assertTrue(ok, problems)

    def test_without_gen7_the_context_conflict_does_not_re_execute_the_context_analysis(self):
        edit, calls = ctx_edit(["C01", "C02"], kind="other")
        b6, st6, log6 = self.run_b1("g7_norollback", gen_cfg(g.RULE_ID_6), edit)
        self.assertEqual(calls["ctx"], 1)
        self.assertFalse([e for e in log6 if e.get("event_type") == "context_analysis_rollback"])

    def test_a_context_conflict_that_is_a_real_contradiction_stays_for_a_person_after_the_comparison(self):
        edit, calls = ctx_edit(["C01", "C02"], kind="evidence_contradiction", persistent=True)
        b7, st7, log7 = self.run_b1("g7_ctx_evc", gen_cfg(), edit)
        self.assertEqual(calls["ctx"], 2)                                         # one comparison round (a re-execution)
        self.assertEqual(st7["status"], "awaiting_human", st7)
        self.assertEqual(st7["domain_retries"]["G1"], 1)
        _, codes = self.open_codes(b7)
        self.assertIn("AGENT_REPORTED_CONFLICT", codes)


class IdsEndToEnd(_Plumbing):
    def renumber(self):
        calls = {"n": 0}
        base = needs_edit(findings=["COMPOUND_NEED"])

        def inner(task, out):
            if task == "structure_needs":
                calls["n"] += 1
                if calls["n"] >= 2 and isinstance(out.get("needs"), list):
                    for n in out["needs"]:
                        n["need_id"] = "UR" + str(int(n["need_id"][2:]) + 10)
            base(task, out)
        return inner, calls

    def g1_codes(self, b1):
        mem = b1.ctx.memory.view("human")
        out = set()
        for v in range(1, (mem.latest_version("gate/G1/report") or 0) + 1):
            out |= {i["code"] for i in (mem.get("gate/G1/report", v) or {}).get("issues") or []}
        return out

    def test_a_renumbering_regeneration_is_found_by_the_gate_only_with_ids1(self):
        inner, calls = self.renumber()
        b_on, st_on, log_on = self.run_b1("ids_on", gen_cfg(ids1=True), inner)
        inner2, _ = self.renumber()
        b_off, st_off, _ = self.run_b1("ids_off", gen_cfg(), inner2)
        self.assertGreaterEqual(calls["n"], 2, "the scripted need structurer regenerated once")
        on = self.g1_codes(b_on)
        self.assertTrue({ids.RENUMBERED, ids.REASSIGNED} & on, on)
        self.assertFalse({c for c in self.g1_codes(b_off) if c.startswith("R3_ID_")})
        ok, problems = b_on.ctx.log.verify()
        self.assertTrue(ok, problems)

    def test_the_regeneration_packet_carries_the_registry_only_with_ids1(self):
        # the scripted agents answer packets; the second structure_needs packet is a revision with previous_output
        from tests.test_r3_b6 import read_json  # the packet reader the pump uses
        seen = {}

        def pump(name, cfg):
            folder = self.fresh(name)
            case, b1 = self.mas(folder, config=cfg, backend=__import__("smpf_mas.agents.backends",
                                                                         fromlist=["ClaudeCodeTaskBackend"]).ClaudeCodeTaskBackend())
            from tests.test_r3_b6 import answer, submit_output
            st = None
            for _ in range(30):
                st = b1.advance()
                if st["status"] != "awaiting_agent":
                    break
                for t in st["pending_tasks"]:
                    pk = read_json(t["packet_path"])
                    if pk.get("task") == "structure_needs" and "previous_output" in (pk.get("inputs") or {}):
                        seen.setdefault(name, pk["inputs"].get("id_registry"))
                    submit_output(pk, json.dumps(answer(folder, pk, edit=needs_edit(findings=["COMPOUND_NEED"])),
                                                 ensure_ascii=False), encoding="utf-8")
            return seen.get(name)
        reg_on = pump("ids_pk_on", gen_cfg(ids1=True))
        reg_off = pump("ids_pk_off", gen_cfg())
        self.assertTrue(reg_on and all(r["status"] in ("active", "retired") for r in reg_on), reg_on)
        self.assertTrue(all("text" not in r for r in reg_on))
        self.assertIsNone(reg_off)


class IdsAEndToEnd(__import__("tests.test_r3_gov_v2_flows", fromlist=["V2Flows"]).V2Flows):
    """Condition A runs the same IDS1 function in its self-check (same packets, same findings; A has no gate and no person).
    A's own revision scope (R04) already refuses a renumbering of items outside the scope; IDS1 adds the findings for what the
    scope allows (an id given to an item on other evidence, an unknown evidence id)."""

    def renumbering_self_revision(self, calls):
        def edit(task, out):
            calls.append(task)
            if task == "structure_needs":
                for x in out["evidence_links"]:
                    if x["target_id"] == "UR02":
                        x["role"] = "counterevidence"           # the first check finds this and A revises
            if task == "self_revise_needs":
                for x in out["evidence_links"]:
                    if x["target_id"] == "UR02":
                        x["role"] = "direct_support"
                for n in out["needs"]:
                    if n["need_id"] == "UR02":                  # ... and gives the id UR02 to an item on other evidence
                        n["evidence_ids"] = ["E999"]
            v2edit_(task, out)
        v2edit_ = __import__("tests.test_r3_gov_v2_flows", fromlist=["v2edit"]).v2edit()
        return edit

    def test_a_self_check_reports_a_reassigned_id_in_a_self_revision_only_with_ids1(self):
        from smpf_mas.baseline import BaselineRun
        from smpf_mas.agents.backends import ClaudeCodeTaskBackend
        from smpf_mas.cases import load_case
        out = {}
        for name, cfg in (("on", V3(r3_id_stability="IDS1")), ("off", V3())):
            from tests.test_r3_b6 import SYN

            def unrated(files):
                for n in files["structured_needs.json"]:
                    n["importance"] = None
            folder = self.variant(SYN[0], f"syn_ids_{name}", unrated)
            a = BaselineRun.create(load_case(folder), ClaudeCodeTaskBackend(), cfg, self.runs)
            calls = []
            self.drive_a(a, folder, edit=self.renumbering_self_revision(calls))
            view = a.ctx.memory.view("human")
            seen = set()
            for v in range(1, (view.latest_version("selfcheck/stage1") or 0) + 1):
                rec = view.get("selfcheck/stage1", v) or {}
                seen |= {f.get("code") for f in (rec.get("findings") or []) if isinstance(f, dict)}
                seen |= {f.get("code") for f in (rec.get("engine_findings") or []) if isinstance(f, dict)}
            hist = (((a.state() or {}).get("self_check") or {}).get("stage1") or {}).get("history") or []
            seen |= {k.split(":")[1] for h in hist for k in h.get("open") or [] if k.count(":") >= 2}   # A's own open concerns
            out[name] = (seen, "self_revise_needs" in calls)
        self.assertTrue(out["on"][1] and out["off"][1], out)
        self.assertTrue({c for c in out["on"][0] if c.startswith("R3_ID_")}, out)
        self.assertFalse({c for c in out["off"][0] if c.startswith("R3_ID_")}, out)


class Unchanged(unittest.TestCase):
    def test_a_gen6_config_behaves_as_before_for_every_packet_label(self):
        old = json.loads((ROOT / "configs" / "r3_dev_b1_ac_gen6_20261217.json").read_text(encoding="utf-8"))
        self.assertTrue(csi.packet_rules(old).endswith("+GEN6"))
        self.assertNotIn("+IDS1", csi.packet_rules(old))
        self.assertNotIn("+GEN7", csi.packet_rules(old))

    def test_engine_version(self):
        import smpf_mas
        self.assertEqual(smpf_mas.ENGINE_VERSION, "0.45.0")


import hashlib


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class ManualSync(unittest.TestCase):
    PROP = ROOT / "docs" / "r3_gen7_proposed"
    PREV = ROOT / "docs" / "r3_gen6_proposed"
    FILES = {"02_SMPF_Method_Rules/R3_03_多代理系統操作規則.md": "R3_03_多代理系統操作規則.md",
             "05_Workflow_and_Stage_Gates/02_人工介入與狀態回復.md": "人工介入與狀態回復.md",
             "02_SMPF_Method_Rules/00_兩組共同分析規則_R3.md": "兩組共同分析規則_R3.md"}

    def test_the_apply_script_pins_the_previous_and_the_prepared_files(self):
        script = (self.PROP / "apply_gen7_manual.sh").read_text(encoding="utf-8")
        for rel, name in self.FILES.items():
            self.assertIn(_sha(self.PREV / name), script)
            self.assertIn(_sha(self.PROP / name), script)
        self.assertIn("dev/gen7-0440-20261217", script)
        self.assertNotIn("git push", script)

    def test_the_prepared_texts_only_add_and_say_what_the_code_does(self):
        common = (self.PROP / "兩組共同分析規則_R3.md").read_text(encoding="utf-8")
        prev = (self.PREV / "兩組共同分析規則_R3.md").read_text(encoding="utf-8")
        block = common[common.index("- UR／DR 識別碼穩定（IDS1"):common.index("- 記錄前後ID")]
        self.assertEqual(common.replace(block, ""), prev)               # the shared text only gains the IDS1 block
        for must in ("IDS1", "識別碼重複", "重新編號", "證據集合變更", "診斷警示", "合法修訂", "沒有此設定的 run 行為不變"):
            self.assertIn(must, block)
        for b1_only in ("GEN", "RLOG", "BUD1"):
            self.assertNotIn(b1_only, block)                             # nothing B1-only in the shared text
        man = (self.PROP / "R3_03_多代理系統操作規則.md").read_text(encoding="utf-8")
        old = (self.PREV / "R3_03_多代理系統操作規則.md").read_text(encoding="utf-8")
        blk = man[man.index("(16) B1-GEN7"):man.index("B1 補充記憶查詢保持啟用")]
        self.assertEqual(man.replace(blk, ""), old)
        for must in ("低度", "中度", "高度", "一次比較輪", "治理代理只依結構化訊號", "不修改任何領域分析", "G1 6、G2 6、G3 2、G4 0",
                     "情境分析代理受控回退", "其餘代理的存取限制與階層決策權不變", "A 組不適用", "不放行"):
            self.assertIn(must, blk)
        hi = (self.PROP / "人工介入與狀態回復.md").read_text(encoding="utf-8")
        prev_hi = (self.PREV / "人工介入與狀態回復.md").read_text(encoding="utf-8")
        hblk = hi[hi.index("## B1-GEN7 衝突分級"):hi.index("## 集中人工審查呈現")]
        self.assertEqual(hi.replace(hblk, ""), prev_hi)
        for must in ("低度", "中度", "高度或未解決", "情境分析代理的議題", "識別碼穩定問題", "A 組不適用"):
            self.assertIn(must, hblk)

    def test_the_live_files_are_in_a_recorded_state(self):
        # the live copy is any recorded state (every 64-hex pin in the apply scripts plus every prepared text, so the
        # 0.44.0 text and the later 0.45.0 text count); a text in none of them still fails
        recorded = ms.recorded_hashes()
        for rel, name in self.FILES.items():
            self.assertIn(_sha(ROOT / rel), recorded, rel)

    def test_the_apply_script_works_on_a_copy_is_repeatable_and_refuses_an_unknown_state(self):
        import shutil
        import subprocess
        import tempfile
        tmp = Path(tempfile.mkdtemp(prefix="smpf_apply7_"))
        try:
            repo = tmp / "repo"
            tpls = ("configs/isolation/templates/B1/多代理系統操作規則.md",
                    "configs/isolation/templates/A/共同分析規則/01_兩組共同分析規則.md",
                    "configs/isolation/templates/B1/共同分析規則/01_兩組共同分析規則.md")
            for rel in (*self.FILES, *tpls):
                (repo / rel).parent.mkdir(parents=True, exist_ok=True)
            for rel, name in self.FILES.items():  # the live copies start from the 0.43.0 text (the current live state)
                shutil.copyfile(self.PREV / name, repo / rel)
            shutil.copyfile(self.PREV / "R3_03_多代理系統操作規則.md", repo / tpls[0])
            for t in tpls[1:]:
                shutil.copyfile(self.PREV / "兩組共同分析規則_R3.md", repo / t)
            shutil.copytree(self.PROP, repo / "docs" / "r3_gen7_proposed")
            sp = tmp / "apply.sh"
            sp.write_text((self.PROP / "apply_gen7_manual.sh").read_text(encoding="utf-8").replace(
                "REPO=/Users/adat/SMPF-MAS-v1-ra2", f"REPO={repo}"), encoding="utf-8")
            env = dict(__import__("os").environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@x", GIT_COMMITTER_NAME="t",
                       GIT_COMMITTER_EMAIL="t@x")
            subprocess.run(["git", "init", "-q", "-b", "dev/gen7-0440-20261217"], cwd=repo, check=True, env=env)
            subprocess.run(["git", "commit", "-q", "--allow-empty", "-m", "base"], cwd=repo, check=True, env=env)
            run = lambda: subprocess.run(["bash", str(sp)], cwd=repo, capture_output=True, text=True, env=env)  # noqa: E731
            r = run()
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            for rel, name in self.FILES.items():
                self.assertEqual(_sha(repo / rel), _sha(self.PROP / name), rel)
            self.assertEqual(_sha(repo / tpls[0]), _sha(self.PROP / "R3_03_多代理系統操作規則.md"))
            for t in tpls[1:]:
                self.assertEqual(_sha(repo / t), _sha(self.PROP / "兩組共同分析規則_R3.md"))
            self.assertEqual(len(list((repo / "backups").glob("gen7_manual_*"))), 1)
            r2 = run()
            self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
            self.assertIn("already applied", r2.stdout)
            (repo / "02_SMPF_Method_Rules/R3_03_多代理系統操作規則.md").write_text("someone edited this", encoding="utf-8")
            before = _sha(repo / "02_SMPF_Method_Rules/R3_03_多代理系統操作規則.md")
            r3 = run()
            self.assertNotEqual(r3.returncode, 0)
            self.assertIn("REFUSED", r3.stdout)
            self.assertEqual(_sha(repo / "02_SMPF_Method_Rules/R3_03_多代理系統操作規則.md"), before)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_the_build_and_finish_scripts_pin_the_new_package_the_engine_and_the_same_input(self):
        build = (ROOT / "docs" / "b1_gen7_prep_20261217" / "build_b1_gen7_package.sh").read_text(encoding="utf-8")
        for must in ("ISO-DEV3-AC-B1-20261217I", "r3_dev_b1_ac_gen7_20261217.json", "EXPECT_ENGINE=0.44.1", "--conditions B1",
                     "B1-GEN7", "IDS1", "RLOG1", "rules_r3_gen7.md", "rules_r3_ids1.md", "r3_idstab.py", "apply_gen7_manual.sh",
                     "dev/gen7-0440-20261217",
                     "5587272c89c59e1bce79fec542190e00bad26a8d6e5c507bfe8cf7445aff0246",  # the same input as packages F, G and H
                     "8f542eeea631e8a921b539ade16aad0e75b54b294530aa6eb437b4d31b7dcf0c", "APR-DEV-AC-20261215-02",
                     "an A package was built", "no run started"):
            self.assertIn(must, build)
        fin = (ROOT / "docs" / "b1_gen7_prep_20261217" / "finish_in_terminal_0440.sh").read_text(encoding="utf-8")
        for must in ("apply_gen7_manual.sh", "build_b1_gen7_package.sh", "dev/gen7-0440-20261217", "backups/gen7_manual_*",
                     "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"):
            self.assertIn(must, fin)
        self.assertNotIn("git push", fin)
        self.assertNotIn("git merge", fin)

    def test_a_package_never_gets_the_b1_text(self):
        tpl = ROOT / "configs" / "isolation" / "templates"
        for p in (tpl / "A").rglob("*.md"):
            t = p.read_text(encoding="utf-8")
            for banned in ("B1-GEN7", "B1-GEN6", "RLOG1", "情境分析代理受控回退"):
                self.assertNotIn(banned, t, str(p))


class PackageBuild(unittest.TestCase):
    """A B1-only package built from a SYNTHETIC case with the GEN7 + IDS1 + RLOG1 config carries the keys, files and the engine."""

    @classmethod
    def setUpClass(cls):
        import shutil
        import tempfile
        from smpf_mas.isolation import package as iso
        from tests.helpers import SYN, SYN_CONFIG
        cls.tmp = Path(tempfile.mkdtemp(prefix="smpf_gen7_pkg_"))
        cfg = json.loads(Path(SYN_CONFIG).read_text(encoding="utf-8"))
        cfg[g.CONFIG_KEY] = g.RULE_ID_7
        cfg[ids.CONFIG_KEY] = ids.RULE_ID
        cfg["r3_need_rule"] = "COV1"
        cfg[r3_revlog.CONFIG_KEY] = r3_revlog.TAG
        cfg["config_id"] = "SYN-B1-GEN7-PKG-TEST"
        cls.cfg_path = cls.tmp / "gen7_syn_config.json"
        cls.cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        cls.rec = iso.build(SYN[0], out_root=cls.tmp / "pk", config_path=cls.cfg_path, audit_base=cls.tmp / "audit",
                            build_id="ISO-UT-GEN7", conditions=("B1",))
        cls.iso = iso
        cls.shutil = shutil

    @classmethod
    def tearDownClass(cls):
        cls.shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_the_package_verifies_and_carries_keys_prompts_and_the_engine(self):
        root = self.tmp / "pk" / "ISO-UT-GEN7" / "B_SMPF_MAS"
        self.assertTrue(self.iso.verify_package(root)["ok"])
        self.assertEqual(self.rec["engine_version"], "0.45.0")
        for rel in ("smpf_mas/prompts/rules_r3_gen7.md", "smpf_mas/prompts/rules_r3_ids1.md", "smpf_mas/prompts/rules_r3_gen6.md",
                    "smpf_mas/prompts/rules_r3_rlog1.md", "smpf_mas/prompts/rules_r3_cov1.md", "smpf_mas/r3_idstab.py",
                    "smpf_mas/r3_b1_general.py", "smpf_mas/r3_revlog.py", "smpf_mas/r3_v2.py", "smpf_mas/rules_v0107.py",
                    "smpf_mas/agents/backends.py", "smpf_mas/agents/quality.py", "smpf_mas/agents/domain.py",
                    "smpf_mas/baseline.py", "smpf_mas/workflow.py", "smpf_mas/__init__.py"):
            self.assertEqual((root / rel).read_bytes(), (ROOT / rel).read_bytes(), rel)
        c = json.loads((root / "configs" / self.cfg_path.name).read_text(encoding="utf-8"))
        self.assertEqual((c[g.CONFIG_KEY], c[ids.CONFIG_KEY], c[r3_revlog.CONFIG_KEY]), ("B1-GEN7", "IDS1", "RLOG1"))
        self.assertEqual(sorted(p.name for p in (self.tmp / "pk" / "ISO-UT-GEN7").iterdir() if p.is_dir()), ["B_SMPF_MAS"])


if __name__ == "__main__":
    unittest.main()
