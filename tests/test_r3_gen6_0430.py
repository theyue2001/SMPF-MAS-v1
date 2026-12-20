"""Engine 0.43.0 (researcher's confirmed root-cause fixes of 2026-12-17, DEVELOPMENT): B1-GEN6 + RLOG1 for B1; out_of_scope,
identical partial-support findings and the COV1 text for A and B1 alike.

Synthetic fixtures and scripted agents; nothing here is a person's decision or a real result. The checks:
  * B1-GEN6 routing: a reported conflict that is linked to an open evidence-support / fidelity issue that a person already
    decides is recorded with it (never asked twice); a real evidence contradiction, the support issue itself and every
    safety / non-waivable block still open a request; nothing is released at a budget stop; GEN5 behaviour is unchanged;
  * the prompts that really reach the agents (packet text, output contract) carry the rules: stable ids, difference of
    users is not a conflict, the revision_log channel of B1's regeneration (RLOG1); a config without the values keeps every
    packet byte for byte; A never receives a B1-only tag;
  * the R3 candidate check accepts out_of_scope (and keeps its reason / formal-id rules), a non-R3 check is unchanged;
  * identical partial-support findings of one claim are one finding, different claims / evidence / verdicts stay separate,
    unsupported claims are never merged (C3 tracking), and the checker's assessments are untouched;
  * the COV1 packet no longer carries the "a person reviews every not_carried candidate" instruction, a non-COV1 packet does;
  * budgets, caps, check items, formulas and rating keys are unchanged.
"""
import copy
import json
import unittest
from pathlib import Path

from smpf_mas import csi, r3_revlog, r3_stage_budget, r3_v2, rules_v0107
from smpf_mas import r3_b1_general as g
from smpf_mas.agents import backends
from smpf_mas.workflow import validate_config

from tests.test_r3_b1_general_0390 import conflict_obj, needs_edit
from tests.test_r3_b1_general_0400 import Routing as Routing0400
from tests.test_r3_b1_general_0400 import capped, mk
from tests.test_r3_v3 import V3
from tests import manual_states as ms

ROOT = Path(__file__).resolve().parents[1]
CAP = {"max_ur": 10, "max_dr": 20}


def gen_cfg(level=g.RULE_ID_6, rlog=False, **extra):
    c = V3(count_cap=dict(CAP))
    c["r3_need_rule"] = "COV1"
    c[g.CONFIG_KEY] = level
    if rlog:
        c[r3_revlog.CONFIG_KEY] = r3_revlog.TAG
    c.update(extra)
    return c


def a_cfg():
    c = V3(count_cap=dict(CAP))
    c["r3_need_rule"] = "COV1"
    return c


NEEDS = {"needs": [{"need_id": "UR07", "evidence_ids": ["E054", "E055"]}, {"need_id": "UR08", "evidence_ids": ["E060"]}],
         "candidate_needs": []}


def conflict(subject="need_structurer", kind="other", items="UR07+UR08", ev="E054,E060"):
    return mk("AGENT_REPORTED_CONFLICT", subject, message=f"[{kind}] {items} | {ev} | text")


class Level(unittest.TestCase):
    def test_the_value_the_tag_and_the_older_levels(self):
        self.assertEqual((g.level(gen_cfg()), g.level(gen_cfg(g.RULE_ID_5))), (6, 5))
        self.assertTrue(g.enabled_tag6(gen_cfg()) and g.enabled_tag5(gen_cfg()) and g.enabled_tag4(gen_cfg()))
        self.assertFalse(g.enabled_tag6(gen_cfg(g.RULE_ID_5)) or g.enabled_tag6(a_cfg()) or g.enabled_tag6(None))
        self.assertIn("B1-GEN6", g.RULES)
        label = csi.packet_rules(gen_cfg(rlog=True))
        self.assertEqual(label.count("+GEN6"), 1)
        self.assertEqual(label.count("+RLOG1"), 1)
        self.assertLess(label.index("+GEN5"), label.index("+GEN6"))
        self.assertNotIn("+GEN6", csi.packet_rules(gen_cfg(g.RULE_ID_5)))

    def test_a_config_carries_no_b1_only_tag(self):
        label = csi.packet_rules(a_cfg())
        for tag in ("+GEN2", "+GEN4", "+GEN5", "+GEN6", "+RLOG1"):
            self.assertNotIn(tag, label)

    def test_the_new_config_is_valid_and_only_changes_the_two_b1_keys_and_the_text(self):
        new = json.loads((ROOT / "configs" / "r3_dev_b1_ac_gen6_20261217.json").read_text(encoding="utf-8"))
        old = json.loads((ROOT / "configs" / "r3_dev_b1_ac_gen5_20261216.json").read_text(encoding="utf-8"))
        validate_config(new)
        diff = sorted(k for k in set(new) | set(old) if new.get(k) != old.get(k))
        self.assertEqual(diff, sorted(["config_id", "description", "r3_b1_general_routing", "r3_revision_log"]))
        self.assertEqual((new["r3_b1_general_routing"], new["r3_revision_log"]), ("B1-GEN6", "RLOG1"))
        self.assertFalse(new["frozen"])
        # budgets, caps and every rating / formula key are the old config's own
        for k in ("count_cap", "r3_stage_budget", "r3_need_rule", "r3_qfd_rule", "rating_input_mode", "soc_weights_approval",
                  "ranking_policy_registration", "rating_release_policy"):
            self.assertEqual(new[k], old[k], k)
        self.assertTrue(r3_revlog.enabled(new))
        self.assertEqual((r3_stage_budget.CONFIG_KEY, new[r3_stage_budget.CONFIG_KEY]), ("r3_stage_budget", "BUD1"))


class Classify(unittest.TestCase):
    def cl(self, issue_, others=(), judged=True, pending=(), cfg=None, gate="G1", needs=NEEDS):
        return g.classify3(issue_, [issue_, *others], cfg or gen_cfg(), gate, judged, needs, set(pending))

    SUP = mk("SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT", "UR08", evidence=["E060"])

    def test_a_conflict_linked_to_an_open_support_issue_that_is_not_being_revised_is_folded_in_gen6_and_held_in_gen5(self):
        c = conflict()
        self.assertIsNone(self.cl(c, [self.SUP], cfg=gen_cfg(g.RULE_ID_5)))   # GEN5: a second request for a person
        self.assertEqual(self.cl(c, [self.SUP]), "fold")                     # GEN6: recorded with the open item

    def test_a_conflict_still_waits_while_its_related_issue_is_being_revised(self):
        self.assertEqual(self.cl(conflict(), [self.SUP], pending={self.SUP["issue_id"]}), "wait")

    def test_an_unrelated_conflict_goes_to_the_domain_agent_first_and_the_analysts_is_judged_by_the_qc(self):
        sup = mk("SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT", "UR03", evidence=["E003"])
        self.assertEqual(self.cl(conflict(), [sup]), "revisable")
        self.assertEqual(self.cl(conflict("context_analyst"), [sup]), "direct")
        self.assertIsNone(self.cl(conflict("context_analyst"), [sup], judged=False))

    def test_a_real_evidence_contradiction_is_never_folded(self):
        c = conflict(kind="evidence_contradiction")
        self.assertIsNone(self.cl(c, [self.SUP]))
        self.assertIsNone(self.cl(c))

    def test_the_relation_is_structural_not_free_text(self):
        sup = mk("SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT", "UR03", evidence=["E003"], message="mentions UR07 and E054 in text")
        self.assertEqual(self.cl(conflict(), [sup]), "revisable")  # ids in free text do not relate the two

    def test_a_safety_or_non_waivable_block_is_not_a_fold_target_and_never_routed(self):
        for c in ("SEMANTIC_QC_SAFEGUARD_INADEQUATE", "SEMANTIC_QC_SAFEGUARD_UNCLEAR"):
            self.assertIsNone(self.cl(mk(c, "UR08", evidence=["E060"])))
        # a safeguard issue on the conflict's own item is a major issue that holds the conflict: it is folded under it, and
        # the safeguard issue itself is not changed by the routing
        saf = mk("SEMANTIC_QC_SAFEGUARD_INADEQUATE", "UR08", evidence=["E060"])
        self.assertEqual(self.cl(conflict(), [saf]), "fold")
        self.assertIsNone(self.cl(saf, [conflict()]))

    def test_a_named_g2_person_step_does_not_hold_or_fold_a_conflict(self):
        step = mk("R3_TAGGED_ASSUMPTION_CONFIRM", "DR01", waivable=False, evidence=["E060"])
        c = mk("AGENT_REPORTED_CONFLICT", "qfd_translator", message="[other] DR01+DR02 | E060 | text")
        self.assertEqual(self.cl(c, [step], gate="G2", needs=None), "revisable")

    def test_gen5_and_older_classes_are_unchanged_for_the_other_codes(self):
        for code in g.REVISE_FIRST:
            self.assertEqual(self.cl(mk(code)), "revise_first")
        self.assertEqual(self.cl(mk("SEMANTIC_QC_COMPOUND_NEED")), "revisable")
        self.assertEqual(self.cl(mk("NEED_NEEDS_REVIEW", "UR03")), "direct")
        self.assertEqual(self.cl(mk("NEED_NEEDS_REVIEW", "UR03"), cfg=gen_cfg(g.RULE_ID_5)), "direct")


class _Plumbing(Routing0400):
    """The scripted B1 gate loop of the 0.38.0 / 0.40.0 tests; those tests run in their own files (unchanged, so the older
    levels are proven not to have moved) and are switched off here."""


for _name in [n for n in dir(Routing0400) if n.startswith("test_")]:
    setattr(_Plumbing, _name, None)


class EndToEnd(_Plumbing):
    """Through the real B1 gate loop (scripted agents); only the GEN6 tests below use the new value."""

    def test_a_conflict_on_the_evidence_of_an_unsettled_support_finding_opens_one_request_not_two_in_gen6(self):
        edit = lambda: needs_edit(conflict=conflict_obj(["UR01", "UR08"]), findings=["EVIDENCE_DOES_NOT_SUPPORT"])  # noqa: E731
        b5, st5, _ = self.run_b1("g6_conf_gen5", gen_cfg(g.RULE_ID_5), edit())
        b6, st6, log6 = self.run_b1("g6_conf_gen6", gen_cfg(), edit())
        self.assertEqual((st5["status"], st6["status"]), ("awaiting_human", "awaiting_human"))
        _, codes5 = self.open_codes(b5)
        _, codes6 = self.open_codes(b6)
        self.assertIn("AGENT_REPORTED_CONFLICT", codes5)                        # the recorded behaviour of the 0.42.1 run
        self.assertNotIn("AGENT_REPORTED_CONFLICT", codes6)                     # GEN6: not a request of its own
        self.assertIn("SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT", codes6)         # the support issue is still the person's
        rep = self.g1_report(b6)
        sup = [i for i in rep["issues"] if i["code"] == "SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT"]
        self.assertTrue(sup and all(i["resolution"] == "open" for i in sup))   # never carried, never waived, never released
        conf = [i for i in rep["issues"] if i["code"] == "AGENT_REPORTED_CONFLICT"]
        self.assertEqual([i["resolution"] for i in conf], ["carried_forward"])
        self.assertIn(sup[0]["issue_id"], conf[0]["message"])                  # linked to the open item
        self.assertIn("the two needs are read differently", conf[0]["message"])  # its own text stays in the record
        routing = rep["summary"]["r3_b1_general_routing"]
        self.assertEqual(routing["rule"], g.RULE_ID_6)
        self.assertEqual(routing["folded_conflicts"], {conf[0]["issue_id"]: [sup[0]["issue_id"]]})
        self.assertFalse(routing["accepted_by_person"])
        self.assertEqual(rep["decision"], "escalate_to_human")                 # the gate still waits for the person
        self.assertEqual(b6.ctx.memory.view("human").get("human/decisions") or [], [])   # nobody was simulated
        ok, problems = b6.ctx.log.verify()
        self.assertTrue(ok, problems)
        folded = [e for e in log6 if e.get("event_type") == "r3_b1_general_carry"]
        self.assertTrue(any("folded_conflicts" in (e.get("details") or {}) for e in folded))

    def test_the_first_report_keeps_the_original_conflict_issue_as_the_qc_wrote_it(self):
        b6, _, _ = self.run_b1("g6_conf_record", gen_cfg(), needs_edit(
            conflict=conflict_obj(["UR01", "UR08"]), findings=["EVIDENCE_DOES_NOT_SUPPORT"]))
        first = b6.ctx.memory.view("human").get("gate/G1/report", 1)
        self.assertTrue(any(i["code"] == "AGENT_REPORTED_CONFLICT" and i["resolution"] == "open" for i in first["issues"]))

    def test_a_real_evidence_contradiction_and_the_support_issue_both_still_open_a_request(self):
        b6, st6, _ = self.run_b1("g6_conf_evc", gen_cfg(), needs_edit(
            conflict=conflict_obj(["UR01", "UR08"], kind="evidence_contradiction", evidence_ids=("E001", "E002")),
            findings=["EVIDENCE_DOES_NOT_SUPPORT"]))
        self.assertEqual(st6["status"], "awaiting_human", st6)
        _, codes = self.open_codes(b6)
        self.assertIn("AGENT_REPORTED_CONFLICT", codes)
        self.assertIn("SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT", codes)

    def test_a_safety_finding_with_a_conflict_on_its_item_still_blocks_and_is_never_released(self):
        b6, st6, _ = self.run_b1("g6_safety", gen_cfg(), needs_edit(
            conflict=conflict_obj(["UR01", "UR08"]), findings=["SAFEGUARD_INADEQUATE"]))
        self.assertEqual(st6["status"], "awaiting_human", st6)
        _, codes = self.open_codes(b6)
        self.assertIn("SEMANTIC_QC_SAFEGUARD_INADEQUATE", codes)

    def test_a_difference_of_users_alone_is_still_returned_then_carried_with_its_positions_in_gen6(self):
        b6, st6, log6 = self.run_b1("g6_diff_users", gen_cfg(), needs_edit(conflict=conflict_obj(["UR07", "UR08"], kind="other")))
        self.assertNotEqual(st6["status"], "awaiting_human", st6)
        rep = self.g1_report(b6)
        carried = [i for i in rep["issues"] if i["resolution"] == "carried_forward"]
        self.assertEqual([i["code"] for i in carried], ["AGENT_REPORTED_CONFLICT"])
        self.assertIn("the two needs are read differently", carried[0]["message"])

    def test_the_budget_is_not_extended_by_gen6(self):
        b6, _, log6 = self.run_b1("g6_budget", gen_cfg(), needs_edit(
            conflict=conflict_obj(["UR01", "UR08"]), findings=["EVIDENCE_DOES_NOT_SUPPORT"]))
        n = len([e for e in log6 if e.get("event_type") == "return_to_domain_agent" and e.get("gate_id") == "G1"])
        self.assertLessEqual(n, 6)  # BUD1 gate 6 / the default windows stay the ceiling


class Packets(unittest.TestCase):
    STAGE1 = ("need_structurer", "structure_needs")

    def prompt(self, agent, task, label):
        return backends.compose_prompt(agent, task, label)[0]

    def test_the_gen6_sections_exist_and_carry_the_rules(self):
        t = (ROOT / "smpf_mas/prompts/rules_r3_gen6.md").read_text(encoding="utf-8")
        for sec in ("## common", "## context_analysis", "## structure_needs", "## revise_needs", "## semantic_qc"):
            self.assertIn(sec, t)
        for must in ("not a conflict", "Do not renumber", "never give the id", "only what is needed", "Counterevidence",
                     "revision_log", "replaces the sentence of GEN2"):
            self.assertIn(must.lower(), t.lower(), must)

    def test_the_text_reaches_the_actual_agent_prompts_and_only_with_the_tag(self):
        base = "v0.10.8+R-v0.10.10+R3+GOV1+GOV2+GOV3+RLOG1+CAP1+COV1+GEN2+GEN4+QFD1+GEN5"
        for agent, task, marker in (("need_structurer", "structure_needs", "Stable ids"),
                                    ("need_structurer", "revise_needs", "keeps its `need_id`"),
                                    ("context_analyst", "context_analysis", "apply point 1 above"),
                                    ("quality_checker", "semantic_qc", "is only a difference between users")):
            old, ol = backends.compose_prompt(agent, task, base)
            new, nl = backends.compose_prompt(agent, task, base + "+GEN6")
            self.assertNotEqual(old, new, (agent, task))
            self.assertNotEqual(ol, nl)
            self.assertIn(marker, new, (agent, task))
            self.assertNotIn(marker, old, (agent, task))
            self.assertTrue(new.startswith(old[:300]))
            self.assertIn("+gen6", nl)
        # a task that GEN6 does not touch keeps its prompt byte for byte
        o, _ = backends.compose_prompt("qfd_translator", "translate_qfd", base)
        n, _ = backends.compose_prompt("qfd_translator", "translate_qfd", base + "+GEN6")
        self.assertEqual(o.split("# GEN6")[0].strip(), n.split("# GEN6")[0].strip()) if "# GEN6" in n else self.assertEqual(o, n)

    def test_the_gen6_text_resolves_the_gen2_sentence_it_replaces(self):
        gen2 = (ROOT / "smpf_mas/prompts/rules_r3_gen2.md").read_text(encoding="utf-8")
        gen6 = (ROOT / "smpf_mas/prompts/rules_r3_gen6.md").read_text(encoding="utf-8")
        self.assertIn("use `kind` `other`, never `evidence_contradiction`", gen2)   # the old permission
        self.assertIn("not even with `kind` `other`", gen6)                            # explicitly withdrawn by GEN6
        label = "v0.10.8+R-v0.10.10+R3+GOV1+GOV2+GOV3+RLOG1+CAP1+COV1+GEN2+GEN4+QFD1+GEN5+GEN6"
        text = self.prompt("need_structurer", "structure_needs", label)
        self.assertLess(text.index("# GEN2"), text.index("# GEN6"))   # the later text takes precedence
        self.assertIn("takes precedence where it differs", text[text.index("# GEN6"):][:600])

    def test_the_output_contract_of_a_b1_regeneration_has_the_revision_log_only_with_rlog1(self):
        for task in ("structure_needs", "translate_qfd"):
            with_log = backends.llm_output_schema(task, "v0.10.8+R3+GOV1+GOV2+GOV3+RLOG1")
            without = backends.llm_output_schema(task, "v0.10.8+R3+GOV1+GOV2+GOV3")
            self.assertIn("revision_log", with_log["properties"], task)
            self.assertNotIn("revision_log", without["properties"], task)
            props = with_log["properties"]["revision_log"]["items"]["properties"]
            self.assertEqual(sorted(props), ["change_type", "field", "reason", "subject"])

    def test_the_new_config_makes_the_packet_carry_both_the_prompt_rule_and_the_log_channel(self):
        c = json.loads((ROOT / "configs" / "r3_dev_b1_ac_gen6_20261217.json").read_text(encoding="utf-8"))
        label = csi.packet_rules(c)
        self.assertTrue(backends.gen6_packet(label) and backends.rlog1_packet(label) and backends.gen5_packet(label))
        text = self.prompt("need_structurer", "structure_needs", label)
        self.assertIn("Revision log of a regeneration", text)   # the RLOG1 rule section (the log channel the P-4 answer needs)
        self.assertIn("GEN6: stable need ids", text)

    def test_a_packet_never_carries_the_b1_only_tags_for_a(self):
        a_label = csi.packet_rules(a_cfg())
        for tag in ("GEN2", "GEN4", "GEN5", "GEN6", "RLOG1"):
            self.assertFalse(backends.gen6_packet(a_label) or ("+" + tag) in a_label)
        text = self.prompt("single_llm", "structure_needs", a_label)
        self.assertNotIn("GEN6", text)
        self.assertNotIn("Stable ids", text)


class Cov1Text(unittest.TestCase):
    def test_the_stale_human_review_sentence_is_withdrawn_only_under_cov1_and_for_both_conditions(self):
        stale = "A person reviews every not_carried candidate"
        plain = "v0.10.8+R-v0.10.10+R3+GOV1+GOV2+GOV3+CAP1"
        cov1 = plain + "+COV1"
        for agent in ("need_structurer", "single_llm"):
            p, _ = backends.compose_prompt(agent, "structure_needs", plain)
            c, _ = backends.compose_prompt(agent, "structure_needs", cov1)
            self.assertIn(stale, p)                               # non-COV1 runs keep the old rule (the check escalates there)
            self.assertIn(stale, c)                               # the handbook text itself is not edited ...
            tail = c[c.index("# COV1"):]
            self.assertIn("every statement that a person reviews or confirms a candidate left out", tail)   # ... it is replaced
            self.assertIn("does not apply in this run", tail)
            self.assertIn("do not write a request or a question about your selection", tail)

    def test_the_cov1_rule_files_agree_with_the_engine_check(self):
        cov = (ROOT / "smpf_mas/prompts/rules_r3_cov1.md").read_text(encoding="utf-8")
        self.assertIn("is NOT a reason to set `needs_review` or to ask a person", cov)
        env = {"needs": [{"need_id": "UR01"}], "candidate_needs": [
            {"candidate_id": "C01", "disposition": "not_carried", "formal_need_ids": [], "evidence_ids": ["E1"], "reason": "r"}]}
        found = rules_v0107.g1_findings(env, env["needs"], {"UR01"}, not_carried_info=True, r3=True)
        self.assertEqual([(f[0], f[1]) for f in found if f[0] == "CANDIDATE_NOT_CARRIED"], [("CANDIDATE_NOT_CARRIED", "info")])
        found = rules_v0107.g1_findings(env, env["needs"], {"UR01"}, not_carried_info=False, r3=True)
        self.assertEqual([(f[0], f[1]) for f in found if f[0] == "CANDIDATE_NOT_CARRIED"], [("CANDIDATE_NOT_CARRIED", "escalate")])


def _env(cands):
    return {"needs": [{"need_id": "UR01", "text": "t", "evidence_ids": ["E1"]}], "candidate_needs": cands,
            "ur_details": [{"need_id": "UR01", "support_type": "direct"}]}


def cand(cid, disp, formal=(), reason="reason", ev=("E1",)):
    return {"candidate_id": cid, "disposition": disp, "formal_need_ids": list(formal), "evidence_ids": list(ev), "reason": reason}


class OutOfScope(unittest.TestCase):
    def find(self, cands, **kw):
        env = _env(cands)
        return rules_v0107.g1_findings(env, env["needs"], {"UR01"}, **kw)

    def codes(self, found, code):
        return [(f[0], f[1], f[2]) for f in found if f[0] == code]

    def test_an_r3_run_accepts_out_of_scope_and_a_non_r3_run_still_rejects_it(self):
        c = [cand("C01", "kept", ["UR01"]), cand("C02", "out_of_scope")]
        self.assertEqual(self.codes(self.find(c, r3=True), "CANDIDATE_TRACE_INVALID"), [])
        old = self.codes(self.find(c), "CANDIDATE_TRACE_INVALID")                      # a non-R3 check: unchanged
        self.assertEqual([x[2] for x in old], ["C02"])
        self.assertEqual(self.codes(self.find(c, r3=False), "CANDIDATE_TRACE_INVALID"), old)

    def test_out_of_scope_is_a_record_under_cov1_and_a_scope_confirmation_otherwise(self):
        c = [cand("C01", "kept", ["UR01"]), cand("C02", "out_of_scope")]
        self.assertEqual(self.codes(self.find(c, r3=True, not_carried_info=True), "CANDIDATE_NOT_CARRIED"),
                         [("CANDIDATE_NOT_CARRIED", "info", "C02")])
        self.assertEqual(self.codes(self.find(c, r3=True), "CANDIDATE_NOT_CARRIED"),
                         [("CANDIDATE_NOT_CARRIED", "escalate", "C02")])      # a person confirms the scope (waivable)
        esc = [f for f in self.find(c, r3=True) if f[0] == "CANDIDATE_NOT_CARRIED"][0]
        self.assertTrue(esc[4])

    def test_an_out_of_scope_candidate_still_takes_no_formal_ids_and_needs_evidence(self):
        bad = [cand("C01", "kept", ["UR01"]), cand("C02", "out_of_scope", ["UR01"])]
        self.assertEqual([x[2] for x in self.codes(self.find(bad, r3=True), "CANDIDATE_TRACE_INVALID")], ["C02"])
        no_ev = [cand("C01", "kept", ["UR01"]), cand("C02", "out_of_scope", ev=())]
        self.assertEqual([x[2] for x in self.codes(self.find(no_ev, r3=True), "CANDIDATE_TRACE_INVALID")], ["C02"])

    def test_an_unknown_disposition_is_still_invalid_in_an_r3_run(self):
        c = [cand("C01", "kept", ["UR01"]), cand("C02", "dropped")]
        self.assertEqual([x[2] for x in self.codes(self.find(c, r3=True), "CANDIDATE_TRACE_INVALID")], ["C02"])

    def test_the_r3_audit_still_demands_a_reason(self):
        from smpf_mas import r3_audit
        env = _env([cand("C01", "kept", ["UR01"]), cand("C02", "out_of_scope", reason="")])
        found = r3_audit.g1_findings(env, env["needs"], {"E1": {"evidence_id": "E1", "text": "x"}}, V3())
        self.assertIn("R3_CANDIDATE_REASON_MISSING", [f[0] for f in found])

    def test_the_two_disposition_lists_agree(self):
        from smpf_mas import r3_audit
        self.assertEqual(tuple(rules_v0107.CANDIDATE_DISPOSITIONS_R3), tuple(r3_audit.CANDIDATE_DISPOSITIONS_R3))


# -- F4: identical partial-support findings ------------------------------------------------------------------------
SEG = "the unit can be switched off remotely"
QUOTE = "q"


def seg(kind="supported", segment=SEG, ev="E1", quote=QUOTE):
    return {"segment": segment, "kind": kind, "evidence_id": ev, "quote": quote}


def stage1(sub_texts=(SEG,), main=SEG):
    return {"needs": [{"need_id": "UR08", "text": main, "evidence_ids": ["E1", "E2"]}],
            "ur_details": [{"need_id": "UR08", "support_type": "direct", "r3_text_map": [seg(segment=main)],
                            "sub_aspects": [{"aspect_id": f"UR08-{chr(67 + i)}", "text": t, "support_type": "direct",
                                             "evidence_ids": ["E1"], "r3_text_map": [seg(segment=t)]}
                                            for i, t in enumerate(sub_texts)]}]}


class Duplicates(unittest.TestCase):
    def items_and_answers(self, env, verdicts):
        items = r3_v2.g1_items(env, {"UR08"}, [])
        seg_items = [i for i in items if i["type"] == "segment"]
        ans = {"segment_assessments": [{"item_id": i["item_id"], "verdict": verdicts.get(i["item_id"], "supports"),
                                        "reason": f"reason {n}"} for n, i in enumerate(seg_items)]}
        return items, ans, seg_items

    def partial(self, env, verdict="partially_supports", code=None):
        items, ans, seg_items = self.items_and_answers(env, {i["item_id"]: verdict for i in
                                                               r3_v2.g1_items(env, {"UR08"}, []) if i["type"] == "segment"})
        found = r3_v2.assessment_findings_g1(env, {"UR08"}, items, ans)
        return [f for f in found if f[0] == (code or r3_v2.CLAIM_PARTIAL)], ans

    def test_the_unit_makes_two_items_for_a_repeated_claim_and_one_finding_for_the_problem(self):
        env = stage1()
        self.assertEqual(len([u for u in r3_v2.units(env, {"UR08"})]), 2)       # the cause: a mirror unit per sub-aspect
        found, ans = self.partial(env)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0][2], "UR08")
        content = found[0][5]
        self.assertEqual(len(content["merged_duplicates"]), 1)                   # the repeat stays in the record
        self.assertEqual(content["merged_duplicates"][0]["unit"], "UR08-C")
        self.assertEqual(len(ans["segment_assessments"]), 2)                     # the checker's own answers are untouched

    def test_a_single_claim_keeps_its_original_content_so_issue_ids_do_not_move(self):
        env = stage1(sub_texts=())
        found, _ = self.partial(env)
        self.assertEqual(len(found), 1)
        self.assertNotIn("merged_duplicates", found[0][5])

    def test_different_claims_or_evidence_are_never_merged(self):
        env = stage1(sub_texts=("another claim of the same need",))
        found, _ = self.partial(env)
        self.assertEqual(len(found), 2)
        env = stage1()
        env["ur_details"][0]["sub_aspects"][0]["r3_text_map"][0]["evidence_id"] = "E2"
        env["ur_details"][0]["sub_aspects"][0]["evidence_ids"] = ["E1", "E2"]
        found, _ = self.partial(env)
        self.assertEqual(len(found), 2)
        env = stage1()
        env["ur_details"][0]["sub_aspects"][0]["r3_text_map"][0]["quote"] = "a different quotation"
        found, _ = self.partial(env)
        self.assertEqual(len(found), 2)

    def test_a_different_verdict_is_a_different_finding(self):
        env = stage1()
        items = r3_v2.g1_items(env, {"UR08"}, [])
        ids = [i["item_id"] for i in items if i["type"] == "segment"]
        ans = {"segment_assessments": [{"item_id": ids[0], "verdict": "partially_supports", "reason": "r"},
                                       {"item_id": ids[1], "verdict": "does_not_support", "reason": "r"}]}
        found = r3_v2.assessment_findings_g1(env, {"UR08"}, items, ans)
        self.assertEqual(sorted(f[0] for f in found), sorted([r3_v2.CLAIM_PARTIAL, r3_v2.CLAIM_UNSUPPORTED]))

    def test_an_unsupported_claim_is_never_merged_so_the_c3_tracking_of_each_unit_stays(self):
        found, _ = self.partial(stage1(), verdict="does_not_support", code=r3_v2.CLAIM_UNSUPPORTED)
        self.assertEqual(len(found), 2)
        self.assertEqual(sorted(f[5]["unit"] for f in found), ["UR08", "UR08-C"])
        for f in found:
            self.assertNotIn("merged_duplicates", f[5])

    def test_the_standard_is_not_lowered_a_partial_claim_is_still_a_return_finding_with_the_same_message(self):
        found, _ = self.partial(stage1())
        self.assertEqual((found[0][1], found[0][4]), ("return", False))
        self.assertIn("only partly supports", found[0][3])


class Scope(unittest.TestCase):
    def test_a_and_b1_share_only_the_documented_changes(self):
        # the B1-only governance module is never imported by A's baseline path, and the A config has no B1-only key
        base = (ROOT / "smpf_mas" / "baseline.py").read_text(encoding="utf-8")
        self.assertNotIn("r3_b1_general", base)
        self.assertNotIn("rlog", base.lower().replace("revision_log", ""))
        a = json.loads((ROOT / "configs" / "r3_dev_ac_cov1_qfd1_20261216.json").read_text(encoding="utf-8"))
        for k in ("r3_b1_general_routing", "r3_revision_log", "r3_stage_budget"):
            self.assertNotIn(k, a)

    def test_the_candidate_check_change_is_in_the_b1_qc_path_only(self):
        # A's checks (baseline.py) call r3_audit, not the handbook candidate check that rejected out_of_scope
        base = (ROOT / "smpf_mas" / "baseline.py").read_text(encoding="utf-8")
        self.assertNotIn("rules_v0107.g1_findings", base)

    def test_the_count_budgets_are_the_registered_ones(self):
        self.assertEqual(r3_stage_budget.STAGE_CAPS, {"G1": 6, "G2": 6, "G3": 2, "G4": 0})
        self.assertEqual(r3_stage_budget.RUN_CAP, 14)

# -- manuals, apply script, package ---------------------------------------------------------------------------------
import hashlib  # noqa: E402


def _sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


class ManualSync(unittest.TestCase):
    PROP = ROOT / "docs" / "r3_gen6_proposed"
    PREV = ROOT / "docs" / "r3_dr_review_0421_proposed"
    FILES = {"02_SMPF_Method_Rules/R3_03_多代理系統操作規則.md": "R3_03_多代理系統操作規則.md",
             "05_Workflow_and_Stage_Gates/02_人工介入與狀態回復.md": "人工介入與狀態回復.md",
             "02_SMPF_Method_Rules/00_兩組共同分析規則_R3.md": "兩組共同分析規則_R3.md"}

    def test_the_apply_script_pins_the_previous_and_the_prepared_files_and_each_live_file_is_in_a_recorded_state(self):
        script = (self.PROP / "apply_gen6_manual.sh").read_text(encoding="utf-8")
        for rel, name in self.FILES.items():
            self.assertIn(_sha(self.PREV / name), script)
            self.assertIn(_sha(self.PROP / name), script)
            # the apply script's pins plus any later recorded state (docs/r3_gen*_proposed, up to 0.45.0)
            self.assertIn(_sha(ROOT / rel), {_sha(self.PREV / name), _sha(self.PROP / name)} | ms.recorded_hashes(), rel)
        self.assertIn("dev/gen6-0430-20261217", script)

    def test_the_prepared_texts_say_what_the_code_does_and_the_common_text_has_no_b1_only_governance(self):
        common = (self.PROP / "兩組共同分析規則_R3.md").read_text(encoding="utf-8")
        for must in ("out_of_scope", "不降低證據標準", "同一需求、同一證據、同一引文、同一主張", "沒有任何人審查或確認未選取候選的要求",
                     "研究範圍的確認機制不變"):
            self.assertIn(must, common)
        for b1_only in ("GEN", "RLOG", "BUD1", "revision_log"):
            self.assertNotIn(b1_only, common)
        prev = (self.PREV / "兩組共同分析規則_R3.md").read_text(encoding="utf-8")
        block = common[common.index("- 候選去向與重複檢核（引擎 0.43.0"):common.index("- 記錄前後ID")]
        self.assertEqual(common.replace(block, ""), prev)  # the common text only gains the shared block
        man = (self.PROP / "R3_03_多代理系統操作規則.md").read_text(encoding="utf-8")
        for must in ("B1-GEN6", "RLOG1", "需求識別碼穩定", "使用者差異不是證據矛盾", "不重複要求真人決定", "carried_forward",
                     "不因預算用完而放行", "A 組不適用", "G1 6、G2 6、G3 2、G4 0"):
            self.assertIn(must, man)
        old = (self.PREV / "R3_03_多代理系統操作規則.md").read_text(encoding="utf-8")
        block = man[man.index("(15) B1-GEN6"):man.index("B1 補充記憶查詢保持啟用")]
        self.assertEqual(man.replace(block, ""), old.replace("GEN5／BUD1 與集中呈現不新增代理、角色、Gate、檢核項、公式、門檻；沒有這些值的 run 行為不變。\n\n",
                                                             "GEN5／BUD1 與集中呈現不新增代理、角色、Gate、檢核項、公式、門檻；沒有這些值的 run 行為不變。\n\n"))
        hi = (self.PROP / "人工介入與狀態回復.md").read_text(encoding="utf-8")
        prev_hi = (self.PREV / "人工介入與狀態回復.md").read_text(encoding="utf-8")
        blk = hi[hi.index("## B1-GEN6 與修訂紀錄通道"):hi.index("## 集中人工審查呈現")]
        self.assertEqual(hi.replace(blk, ""), prev_hi)
        for must in ("P-4", "使用者差異不是衝突", "衝突不重複交真人", "預算耗盡不放行", "A 組不適用"):
            self.assertIn(must, blk)

    def test_the_apply_script_works_on_a_copy_is_repeatable_and_refuses_an_unknown_state(self):
        import shutil
        import subprocess
        import tempfile
        tmp = Path(tempfile.mkdtemp(prefix="smpf_apply6_"))
        try:
            repo = tmp / "repo"
            tpls = ("configs/isolation/templates/B1/多代理系统操作规则.md".replace("系统", "系統").replace("规则", "規則"),
                    "configs/isolation/templates/A/共同分析規則/01_兩組共同分析規則.md",
                    "configs/isolation/templates/B1/共同分析規則/01_兩組共同分析規則.md")
            for rel in (*self.FILES, *tpls):
                (repo / rel).parent.mkdir(parents=True, exist_ok=True)
            for rel, name in self.FILES.items():  # the live copies start from the 0.42.1 text (the current live state)
                shutil.copyfile(self.PREV / name, repo / rel)
            shutil.copyfile(self.PREV / "R3_03_多代理系統操作規則.md", repo / tpls[0])
            for t in tpls[1:]:
                shutil.copyfile(self.PREV / "兩組共同分析規則_R3.md", repo / t)
            shutil.copytree(self.PROP, repo / "docs" / "r3_gen6_proposed")
            sp = tmp / "apply.sh"
            sp.write_text((self.PROP / "apply_gen6_manual.sh").read_text(encoding="utf-8").replace(
                "REPO=/Users/adat/SMPF-MAS-v1-ra2", f"REPO={repo}"), encoding="utf-8")
            env = dict(__import__("os").environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@x", GIT_COMMITTER_NAME="t",
                       GIT_COMMITTER_EMAIL="t@x")
            subprocess.run(["git", "init", "-q", "-b", "dev/gen6-0430-20261217"], cwd=repo, check=True, env=env)
            subprocess.run(["git", "commit", "-q", "--allow-empty", "-m", "base"], cwd=repo, check=True, env=env)
            run = lambda: subprocess.run(["bash", str(sp)], cwd=repo, capture_output=True, text=True, env=env)  # noqa: E731
            r = run()
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            for rel, name in self.FILES.items():
                self.assertEqual(_sha(repo / rel), _sha(self.PROP / name), rel)
            self.assertEqual(_sha(repo / tpls[0]), _sha(self.PROP / "R3_03_多代理系統操作規則.md"))
            for t in tpls[1:]:
                self.assertEqual(_sha(repo / t), _sha(self.PROP / "兩組共同分析規則_R3.md"))
            self.assertEqual(len(list((repo / "backups").glob("gen6_manual_*"))), 1)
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

    def test_a_package_never_gets_the_b1_text(self):
        tpl = ROOT / "configs" / "isolation" / "templates"
        for p in (tpl / "A").rglob("*.md"):
            t = p.read_text(encoding="utf-8")
            for banned in ("B1-GEN6", "RLOG1"):
                self.assertNotIn(banned, t, str(p))

    def test_the_build_and_finish_scripts_pin_the_new_package_the_engine_and_the_same_input(self):
        build = (ROOT / "docs" / "b1_gen6_prep_20261217" / "build_b1_gen6_package.sh").read_text(encoding="utf-8")
        for must in ("ISO-DEV3-AC-B1-20261217H", "r3_dev_b1_ac_gen6_20261217.json", "EXPECT_ENGINE=0.43.0", "--conditions B1",
                     "B1-GEN6", "RLOG1", "rules_r3_gen6.md", "apply_gen6_manual.sh", "dev/gen6-0430-20261217",
                     "5587272c89c59e1bce79fec542190e00bad26a8d6e5c507bfe8cf7445aff0246",  # the same input as packages F and G
                     "8f542eeea631e8a921b539ade16aad0e75b54b294530aa6eb437b4d31b7dcf0c", "APR-DEV-AC-20261215-02",
                     "an A package was built", "no run started"):
            self.assertIn(must, build)
        fin = (ROOT / "docs" / "b1_gen6_prep_20261217" / "finish_in_terminal_0430.sh").read_text(encoding="utf-8")
        for must in ("apply_gen6_manual.sh", "build_b1_gen6_package.sh", "dev/gen6-0430-20261217", "backups/gen6_manual_*",
                     "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"):
            self.assertIn(must, fin)
        self.assertNotIn("git push", fin)
        self.assertNotIn("git merge", fin)


class PackageBuild(unittest.TestCase):
    """A B1-only package built from a SYNTHETIC case with the GEN6 + RLOG1 config carries the keys, files and the engine."""

    @classmethod
    def setUpClass(cls):
        import shutil
        import tempfile
        from smpf_mas.isolation import package as iso
        from tests.helpers import SYN, SYN_CONFIG
        cls.tmp = Path(tempfile.mkdtemp(prefix="smpf_gen6_pkg_"))
        cfg = json.loads(Path(SYN_CONFIG).read_text(encoding="utf-8"))
        cfg[g.CONFIG_KEY] = g.RULE_ID_6
        cfg["r3_need_rule"] = "COV1"
        cfg[r3_revlog.CONFIG_KEY] = r3_revlog.TAG
        cfg["config_id"] = "SYN-B1-GEN6-PKG-TEST"
        cls.cfg_path = cls.tmp / "gen6_syn_config.json"
        cls.cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        cls.rec = iso.build(SYN[0], out_root=cls.tmp / "pk", config_path=cls.cfg_path, audit_base=cls.tmp / "audit",
                            build_id="ISO-UT-GEN6", conditions=("B1",))
        cls.iso = iso
        cls.shutil = shutil

    @classmethod
    def tearDownClass(cls):
        cls.shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_the_package_verifies_and_carries_keys_prompts_and_the_engine(self):
        root = self.tmp / "pk" / "ISO-UT-GEN6" / "B_SMPF_MAS"
        self.assertTrue(self.iso.verify_package(root)["ok"])
        self.assertEqual(self.rec["engine_version"], "0.45.1")
        for rel in ("smpf_mas/prompts/rules_r3_gen6.md", "smpf_mas/prompts/rules_r3_rlog1.md", "smpf_mas/prompts/rules_r3_cov1.md",
                    "smpf_mas/r3_b1_general.py", "smpf_mas/r3_revlog.py", "smpf_mas/r3_v2.py", "smpf_mas/rules_v0107.py",
                    "smpf_mas/agents/backends.py", "smpf_mas/agents/quality.py", "smpf_mas/__init__.py"):
            self.assertEqual((root / rel).read_bytes(), (ROOT / rel).read_bytes(), rel)
        c = json.loads((root / "configs" / self.cfg_path.name).read_text(encoding="utf-8"))
        self.assertEqual((c[g.CONFIG_KEY], c[r3_revlog.CONFIG_KEY]), ("B1-GEN6", "RLOG1"))
        self.assertEqual(sorted(p.name for p in (self.tmp / "pk" / "ISO-UT-GEN6").iterdir() if p.is_dir()), ["B_SMPF_MAS"])


if __name__ == "__main__":
    unittest.main()
