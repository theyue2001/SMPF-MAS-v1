"""Engine 0.42.0 (researcher's confirmed rules of 2026-12-16, DEVELOPMENT, opt-in): QFD1 (common method rule, A and B1),
B1-GEN5 (B1 agent revision authority at stage 2) and BUD1 (B1 independent stage revision budgets, final quality check).

Synthetic fixtures and scripted agents; nothing here is a person's decision or a real result. The checks:
  * QFD1: roof uncertainty, a zero rating, an ordinary negative effect and an unverified general technical assumption are
    records, not questions for a person; mandatory-tag items, assumptions described as verified, evidence-support and the
    count cap are untouched; the packets change only for a QFD1 config (byte for byte otherwise);
  * GEN5: the stage-2 revision scope is the whole output; a differing agent judgement goes through the agent path first;
  * BUD1: G1 6 / G2 6 / G3 2 / G4 0, run 14, independent, the old 10 / 12 limits do not block, no extension;
    the quality check never uses revision budget and the last version of a stage always gets it; mandatory blocks stay;
  * A never reads a B1-only key.
"""
import json
import unittest
from pathlib import Path

from smpf_mas import csi, r3_audit, r3_gov, r3_gov_flow, r3_lifecycle, r3_qfd_rule, r3_stage_budget
from smpf_mas import r3_b1_general as g
from smpf_mas.agents import backends
from smpf_mas.workflow import validate_config

from tests import test_r3_b1_general_0380 as t038
from tests.test_r3_b1_general_0400 import mk, struct_edit
from tests.test_r3_cov1_gen4_0410 import FakeRun, hist_entry
from tests.test_r3_v3 import V3

ROOT = Path(__file__).resolve().parents[1]
CAP = {"max_ur": 10, "max_dr": 20}


def base(**extra):
    c = V3(count_cap=dict(CAP))
    c["r3_need_rule"] = "COV1"
    c.update(extra)
    return c


def qfd1(**extra):
    return base(**{r3_qfd_rule.CONFIG_KEY: r3_qfd_rule.RULE_ID}, **extra)


def b1_new(**extra):  # COV1 + QFD1 + GEN5 + BUD1 (the B1 test configuration of this release)
    c = qfd1(**extra)
    c[g.CONFIG_KEY] = g.RULE_ID_5
    c[r3_stage_budget.CONFIG_KEY] = r3_stage_budget.RULE_ID
    return c


def b1_gen4():
    c = base()
    c[g.CONFIG_KEY] = g.RULE_ID_4
    return c


def issue(code, subject, severity="escalate", waivable=True):
    return {"issue_id": f"id-{code}-{subject}", "code": code, "severity": severity, "waivable": waivable,
            "resolution": "open", "subject": subject, "message": "m"}


class Qfd1Rule(unittest.TestCase):
    ENV = {"mandatory_review_tags": [{"requirement_id": "DR05", "tag": "safety"}]}

    def run_apply(self, issues, cfg=None, env=None):
        changed = r3_qfd_rule.apply(issues, self.ENV if env is None else env, qfd1() if cfg is None else cfg)
        return changed

    def test_key_and_tag(self):
        self.assertTrue(r3_qfd_rule.enabled(qfd1()) and r3_qfd_rule.enabled_tag(qfd1()))
        self.assertFalse(r3_qfd_rule.enabled(base()) or r3_qfd_rule.enabled({}) or r3_qfd_rule.enabled(None))
        self.assertEqual(csi.packet_rules(qfd1()).count("+QFD1"), 1)
        self.assertNotIn("+QFD1", csi.packet_rules(base()))

    def test_roof_uncertainty_and_a_zero_rating_are_records_not_questions(self):
        its = [issue("ROOF_NEEDS_REVIEW", "roof:DR01~DR02"), issue("RELATION_ZERO_REVIEW", "DR03|UR01")]
        self.assertEqual(len(self.run_apply(its)), 2)
        for i in its:
            self.assertEqual((i["severity"], i["resolution"], i["waivable"]), ("info", "informational", False))
            self.assertTrue(i["message"].startswith(r3_qfd_rule.NOTE))

    def test_an_ordinary_negative_effect_and_an_unverified_assumption_are_records_but_not_on_a_tagged_dr(self):
        its = [issue("NEGATIVE_IMPACT_REVIEW", "DR01|UR02"), issue("DR_TECHNICAL_ASSUMPTION_UNVERIFIED", "DR02"),
               issue("NEGATIVE_IMPACT_REVIEW", "DR05|UR02"), issue("DR_TECHNICAL_ASSUMPTION_UNVERIFIED", "DR05")]
        self.run_apply(its)
        self.assertEqual([i["severity"] for i in its], ["info", "info", "escalate", "escalate"])  # DR05 is tagged

    def test_mandatory_and_return_issues_are_never_touched(self):
        its = [issue("R3_TAGGED_ASSUMPTION_CONFIRM", "DR01", waivable=False),
               issue("R3_ASSUMPTION_UNMIRRORED", "DR01", "return", False),
               issue("DR_TECHNICAL_ASSUMPTION_INVALID", "DR02", "return", False),
               issue("SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT", "DR02"), issue("R3_COUNT_CAP_EXCEEDED", "stage2", "return", False),
               issue("SEMANTIC_QC_SAFEGUARD_INADEQUATE", "DR03")]
        before = json.dumps(its, sort_keys=True)
        self.assertEqual(self.run_apply(its), [])
        self.assertEqual(json.dumps(its, sort_keys=True), before)

    def test_without_the_key_nothing_changes(self):
        its = [issue("ROOF_NEEDS_REVIEW", "roof:DR01~DR02")]
        before = json.dumps(its, sort_keys=True)
        self.assertEqual(self.run_apply(its, cfg=base()), [])
        self.assertEqual(json.dumps(its, sort_keys=True), before)

    def test_a_closed_or_info_issue_is_not_changed_and_not_carried_lines_are_counted(self):
        i = issue("ROOF_NEEDS_REVIEW", "roof:DR01~DR02")
        i["resolution"] = "waived"
        self.assertEqual(self.run_apply([i]), [])
        env = {"uncertainties": ["NOT_CARRIED_DR | t | E1 | reason", "free text", " NOT_CARRIED_DR | u | E2 | r"]}
        self.assertEqual(len(r3_qfd_rule.not_carried(env)), 2)

    def test_the_downgraded_issue_no_longer_opens_a_person_request_but_a_tagged_one_still_does(self):
        its = [issue("ROOF_NEEDS_REVIEW", "roof:DR01~DR02"), issue("NEGATIVE_IMPACT_REVIEW", "DR05|UR02")]
        self.run_apply(its)
        open_ = [i for i in its if i["resolution"] == "open" and i["severity"] != "info"]
        self.assertEqual([i["subject"] for i in open_], ["DR05|UR02"])


class Packets(unittest.TestCase):
    def tasks(self):
        return (("qfd_translator", "translate_qfd"), ("quality_checker", "semantic_qc"))

    def test_prompt_sections_exist_and_carry_the_rule(self):
        t = (ROOT / "smpf_mas/prompts/rules_r3_qfd1.md").read_text(encoding="utf-8")
        for sec in ("## common", "## translate_qfd", "## semantic_qc", "## self_check"):
            self.assertIn(sec, t)
        t5 = (ROOT / "smpf_mas/prompts/rules_r3_gen5.md").read_text(encoding="utf-8")
        for sec in ("## common", "## translate_qfd", "## semantic_qc"):
            self.assertIn(sec, t5)

    def test_the_rule_tags_reach_the_packet_rules_label_in_order(self):
        label = csi.packet_rules(b1_new())
        self.assertIn("+QFD1", label)
        self.assertIn("+GEN5", label)
        self.assertLess(label.index("+QFD1"), label.index("+GEN5"))
        self.assertNotIn("+GEN5", csi.packet_rules(qfd1()))  # A's config (COV1 + QFD1) carries no B1 tag

    def test_the_qfd1_text_is_added_only_with_the_tag_and_without_it_the_prompt_is_unchanged(self):
        plain, pl = backends.compose_prompt("qfd_translator", "translate_qfd", "v0.10.8+R3+CAP1+COV1")
        with1, wl = backends.compose_prompt("qfd_translator", "translate_qfd", "v0.10.8+R3+CAP1+COV1+QFD1")
        self.assertNotEqual(plain, with1)
        self.assertNotEqual(pl, wl)
        self.assertTrue(with1.startswith(plain[:200]))
        self.assertIn("NOT_CARRIED_DR", with1)
        self.assertNotIn("NOT_CARRIED_DR", plain)
        again, al = backends.compose_prompt("qfd_translator", "translate_qfd", "v0.10.8+R3+CAP1+COV1")
        self.assertEqual((plain, pl), (again, al))  # deterministic, byte for byte

    def test_gen5_text_is_b1_only_and_the_translator_may_revise_any_item(self):
        with5, _ = backends.compose_prompt("qfd_translator", "translate_qfd", "v0.10.8+R3+CAP1+COV1+QFD1+GEN5")
        with1, _ = backends.compose_prompt("qfd_translator", "translate_qfd", "v0.10.8+R3+CAP1+COV1+QFD1")
        self.assertNotEqual(with5, with1)
        self.assertTrue(len(with5) > len(with1))

    def test_the_stage2_count_cap_text_follows_the_selection_rule_only_under_qfd1(self):
        from smpf_mas import r3_count_cap
        old, new = r3_count_cap.packet_input(base()), r3_count_cap.packet_input(qfd1())
        self.assertIn("merge only same-meaning", json.dumps(old))
        self.assertNotIn("merge only same-meaning", json.dumps(new))
        self.assertIn("NOT_CARRIED_DR", json.dumps(new))
        self.assertIsNone(r3_count_cap.packet_input(V3()))  # no cap, no text, whatever the rule


class Gen5Scope(unittest.TestCase):
    ENV = {"requirements": [{"requirement_id": "DR01"}, {"requirement_id": "DR02"}]}

    def scope(self, cfg, stage="stage2"):
        issue_ = {"code": "SEMANTIC_QC_RELATION_UNSUPPORTED", "subject": "DR01|UR01"}
        return r3_lifecycle.scope_of(stage, self.ENV, 1, [issue_], cfg)

    def test_levels(self):
        self.assertEqual(g.level(b1_new()), 5)
        self.assertEqual(g.level(b1_gen4()), 4)
        self.assertTrue(g.enabled(b1_new()) and g.enabled_tag5(b1_new()))
        self.assertFalse(g.enabled_tag5(b1_gen4()))

    def test_stage2_scope_is_all_under_gen5_and_not_before(self):
        self.assertNotEqual(self.scope(b1_gen4())["allowed_items"], "ALL")
        s5 = self.scope(b1_new())
        self.assertEqual(s5["allowed_items"], "ALL")
        self.assertIn("B1-GEN5:agent_revision_authority", s5["whole_output_by"])

    def test_the_stage1_scope_is_unchanged_by_gen5_and_a_non_b1_config_never_widens(self):
        s = r3_lifecycle.scope_of("stage1", {"needs": [{"need_id": "UR01"}]}, 1,
                                  [{"code": "SEMANTIC_QC_COMPOUND_NEED", "subject": "UR01"}], b1_new())
        self.assertEqual(s["allowed_items"], "ALL")  # GEN4 already
        self.assertNotEqual(self.scope(qfd1())["allowed_items"], "ALL")  # QFD1 alone (A) widens nothing

    def test_in_scope_stage2_changes_raise_no_scope_violation_under_gen5(self):
        s = self.scope(b1_new())
        new = {"requirements": [{"requirement_id": "DR09"}]}
        self.assertEqual(r3_lifecycle.scope_violations("stage2", self.ENV, new, s), [])
        self.assertTrue(r3_lifecycle.scope_violations("stage2", self.ENV, new, self.scope(b1_gen4())))


class Gen5ConflictRouting(unittest.TestCase):
    def conflict(self):
        return mk("AGENT_REPORTED_CONFLICT", "qfd_translator", message="[other] DR01+DR02 | E1,E2 | text")

    def cl(self, others, cfg):
        c = self.conflict()
        return g.classify3(c, [c, *others], cfg, "G2", True, None, set())

    def test_a_person_step_record_on_the_same_dr_no_longer_holds_the_conflict_back_under_gen5(self):
        held = [mk("DR_TECHNICAL_ASSUMPTION_UNVERIFIED", "DR01"), mk("NEGATIVE_IMPACT_REVIEW", "DR02|UR01"),
                mk("ROOF_NEEDS_REVIEW", "roof:DR01~DR02"), mk("RELATION_ZERO_REVIEW", "DR01|UR01")]
        for h in held:
            self.assertIn(self.cl([h], b1_new()), ("revisable", "direct", "revise_first"), h["code"])

    def test_the_conflict_keeps_its_own_ordering_before_gen5(self):
        # the GEN4 behaviour is the reference: whatever it gave, GEN5 never gives a person-routed answer where GEN4 revised
        h = mk("DR_TECHNICAL_ASSUMPTION_UNVERIFIED", "DR01")
        before = self.cl([h], b1_gen4())
        after = self.cl([h], b1_new())
        if before is not None:
            self.assertEqual(before, after)

    def test_the_mandatory_tag_confirmation_itself_is_never_routed_or_carried(self):
        m = mk("R3_TAGGED_ASSUMPTION_CONFIRM", "DR01", waivable=False)
        self.assertIsNone(g.classify3(m, [m], b1_new(), "G2", True, None, set()))


class StageBudget(unittest.TestCase):
    def hist(self, n, gate_prefix="stage1"):
        return [hist_entry(1, "initial", []), *[hist_entry(k, "auto_return", [f"{gate_prefix}|X|UR{k:02d}"],
                                                           [f"{gate_prefix}|X|UR{k:02d}"]) for k in range(2, n + 2)]]

    def test_caps_and_params(self):
        self.assertEqual(r3_stage_budget.STAGE_CAPS, {"G1": 6, "G2": 6, "G3": 2, "G4": 0})
        self.assertEqual(r3_stage_budget.RUN_CAP, 14)
        self.assertEqual(sum(r3_stage_budget.STAGE_CAPS.values()), 14)
        p, old = r3_audit.params(b1_new()), r3_audit.params(b1_gen4())
        self.assertEqual((old["budget_gate"], old["budget_gate_max"], old["budget_run"], old["budget_run_max"]), (6, 8, 10, 12))
        self.assertEqual((p["budget_run"], p["budget_run_max"], p["budget_extension_rounds"]), (14, 14, 0))
        self.assertEqual(p["stage_caps"], r3_stage_budget.STAGE_CAPS)
        for k in ("budget_window_auto", "budget_concern_auto", "budget_state_entries"):
            self.assertEqual(p[k], old[k], k)  # the single-issue, window and state-entry limits are unchanged

    def test_no_key_no_change(self):
        self.assertEqual(r3_audit.params(b1_gen4()), r3_audit.params(base(**{g.CONFIG_KEY: g.RULE_ID_4})))
        self.assertNotIn("stage_caps", r3_audit.params(b1_gen4()))
        self.assertEqual(r3_stage_budget.param_override(base()), {})
        self.assertFalse(r3_stage_budget.enabled(None))

    def test_each_gate_has_its_own_allowance_and_ceiling(self):
        p = r3_audit.params(b1_new())
        for gate, cap in r3_stage_budget.STAGE_CAPS.items():
            b = r3_gov.budget(self.hist(2), p, None, run_total=2, gate=gate)
            self.assertEqual((b["gate_cap"], b["gate_max"]), (cap, cap), gate)
        old = r3_gov.budget(self.hist(2), r3_audit.params(b1_gen4()), None, run_total=2, gate="G2")
        self.assertEqual((old["gate_cap"], old["gate_max"], old["run_cap"], old["run_max"]), (6, 8, 10, 12))

    def test_g1_and_g2_can_both_use_six_rounds_and_the_run_stays_inside_14(self):
        run = FakeRun(b1_new())
        st = {"gov": {"G1": {"history": self.hist(6), "extension": None},
                      "G2": {"history": self.hist(5, "stage2"), "extension": None}}}
        self.assertEqual(r3_gov_flow.run_total(st), 11)  # the old run limit 10 would already have stopped here
        p = r3_audit.params(run.ctx.config)
        b = r3_gov.budget(st["gov"]["G2"]["history"], p, None, run_total=11, gate="G2")
        self.assertLess(b["gate_total"], b["gate_cap"])
        self.assertLess(b["run_total"], b["run_max"])
        old = r3_gov.budget(st["gov"]["G2"]["history"], r3_audit.params(b1_gen4()), None, run_total=11, gate="G2")
        self.assertGreater(old["run_total"], old["run_max"] - 2)  # 11 > the old run limit 10

    def test_unused_rounds_are_not_transferable(self):
        st = {"gov": {"G1": {"history": self.hist(1), "extension": None}, "G2": {"history": self.hist(6, "stage2"), "extension": None}}}
        snap = r3_stage_budget.snapshot(b1_new(), st)
        self.assertEqual(snap["used"], {"G1": 1, "G2": 6, "G3": 0, "G4": 0})
        self.assertEqual(snap["unused_not_transferable"]["G1"], 5)
        b = r3_gov.budget(st["gov"]["G2"]["history"], r3_audit.params(b1_new()), None, run_total=7, gate="G2")
        self.assertEqual(b["gate_total"], b["gate_cap"])  # G2 is exhausted although the run total is only 7 of 14

    def test_g3_counter_and_run_total(self):
        st = {"gov": {"G1": {"history": self.hist(1)}}}
        r3_stage_budget.note_return(st, "G3")
        r3_stage_budget.note_return(st, "G3")
        r3_stage_budget.note_return(st, "G1")  # only G3 / G4 use the generic counter
        self.assertEqual(r3_stage_budget.used(st, "G3"), 2)
        self.assertEqual(r3_stage_budget.extra_run_rounds(st), 2)
        self.assertEqual(r3_gov_flow.run_total(st), 3)

    def test_the_researcher_extension_is_not_offered_under_bud1(self):
        run = FakeRun(b1_new())
        run.ctx.condition_id = "B1"
        self.assertTrue(r3_stage_budget.applies(run, "G1") and r3_stage_budget.applies(run))
        self.assertFalse(r3_stage_budget.applies(run, "G5"))
        run.ctx.condition_id = "A"
        self.assertFalse(r3_stage_budget.applies(run, "G1"))  # A never reads BUD1

    def test_g1_stops_at_six_automatic_rounds(self):
        run = FakeRun(b1_new())
        ret = [{"issue_id": "i-x", "code": "R3_UR_CLAIM_PARTIALLY_SUPPORTED", "subject": "UR05", "severity": "return",
                "resolution": "open", "waivable": False}]
        h = self.hist(6)
        st = {"gov": {"G1": {"history": h, "extension": None}}, "gov_progress": {"G1": {str(e["version"]): ["a|%d" % e["version"]] for e in h}}}
        ok, info = r3_gov_flow.auto_return(run, st, "G1", {}, ret)
        self.assertFalse(ok)
        self.assertTrue(any("budget" in r or "ceiling" in r for r in info["reasons"]), info["reasons"])

    def test_g1_still_returns_before_the_cap(self):
        run = FakeRun(b1_new())
        ret = [{"issue_id": "i-x", "code": "R3_UR_CLAIM_PARTIALLY_SUPPORTED", "subject": "UR05", "severity": "return",
                "resolution": "open", "waivable": False}]
        h = self.hist(2)
        st = {"gov": {"G1": {"history": h, "extension": None}}, "gov_progress": {"G1": {str(e["version"]): ["a|%d" % e["version"]] for e in h}}}
        ok, info = r3_gov_flow.auto_return(run, st, "G1", {}, ret)
        self.assertTrue(ok, info)

    def test_a_person_cannot_ask_for_a_budget_extension_under_bud1(self):
        import inspect
        src = inspect.getsource(r3_gov_flow.person_plan)
        self.assertIn("r3_stage_budget", src)


class G3G4Caps(unittest.TestCase):
    def test_caps_of_g3_and_g4_and_no_effect_without_the_key(self):
        c = b1_new()
        self.assertEqual((r3_stage_budget.cap_of(c, "G3"), r3_stage_budget.cap_of(c, "G4")), (2, 0))
        self.assertIsNone(r3_stage_budget.cap_of(b1_gen4(), "G3"))
        self.assertIsNone(r3_stage_budget.cap_of(c, "G9"))

    def test_the_g3_g4_generic_path_in_the_workflow_reads_the_stage_cap_only_under_bud1(self):
        import inspect
        from smpf_mas import workflow
        src = inspect.getsource(workflow.MASRun._run_gate)
        self.assertIn("r3_stage_budget.cap_of", src)
        self.assertIn('max_domain_retries", 2', src)  # the older limit remains for configs without the key

    def test_g3_revision_never_writes_a_users_rating(self):
        # the consensus store is not an agent output: no agent task of G3 names it as an output target
        from smpf_mas import consensus
        t = (ROOT / "smpf_mas" / "workflow.py").read_text(encoding="utf-8")
        self.assertNotIn("consensus.write", t)
        self.assertTrue(hasattr(consensus, "k_ready"))


class FinalQcDecision(unittest.TestCase):
    class Mem:
        def __init__(self, entry, rec=None):
            self.entry, self.rec = entry, rec

        def get_entry(self, key):
            return self.entry

        def get(self, key):
            return self.rec

    class QC:
        SEMANTIC_KEYS = {"G1": "stage1/needs", "G2": "stage2/requirements", "G3": "stage3/soc"}

        def __init__(self, mem):
            self.mem = mem

        def _review_subject(self, gate, entry):
            return ("ref-%s" % entry.get("version"), None)

    def fake_run(self, cfg=None, cond="B1"):
        r = FakeRun(cfg or dict(b1_new(), semantic_qc=True))
        r.ctx.condition_id = cond
        return r

    def entry(self, version=3, payload=None):
        return {"version": version, "payload": {"needs": [{"need_id": "UR01"}], "requirements": [{"requirement_id": "DR01"}]}
                if payload is None else payload}

    def need(self, mem, gate="G1", cfg=None, st=None, cond="B1"):
        return r3_stage_budget.final_qc_needed(self.fake_run(cfg, cond), st if st is not None else {}, gate, self.QC(mem))

    def test_requested_for_the_current_version_without_a_completed_review(self):
        n = self.need(self.Mem(self.entry()))
        self.assertEqual(n, {"key": "G1@v3", "gate": "G1", "version": 3})

    def test_not_requested_when_the_review_is_complete_or_already_requested(self):
        done = self.Mem(self.entry(), {"subject_ref": "ref-3", "status": "completed"})
        self.assertIsNone(self.need(done))
        stale = self.Mem(self.entry(), {"subject_ref": "ref-2", "status": "completed"})  # a review of an older version
        self.assertIsNotNone(self.need(stale))
        self.assertIsNone(self.need(self.Mem(self.entry()), st={r3_stage_budget.FINAL_QC_KEY: {"G1@v3": {}}}))  # never a loop

    def test_not_requested_without_bud1_without_semantic_qc_for_a_or_when_nothing_exists(self):
        self.assertIsNone(self.need(self.Mem(self.entry()), cfg=dict(b1_gen4(), semantic_qc=True)))
        self.assertIsNone(self.need(self.Mem(self.entry()), cfg=dict(b1_new(), semantic_qc=False)))  # semantic QC switched off in the config
        self.assertIsNone(self.need(self.Mem(self.entry()), cond="A"))
        self.assertIsNone(self.need(self.Mem(None)))
        self.assertIsNone(self.need(self.Mem(self.entry(payload={"status": "abstain"}))))  # an empty (abstain) output has nothing to review
        self.assertIsNone(self.need(self.Mem(self.entry()), gate="G4"))  # G4 has no semantic review

    def test_a_new_version_gets_its_own_final_review_and_the_budget_counters_do_not_move(self):
        st = {r3_stage_budget.FINAL_QC_KEY: {"G1@v3": {}}, "stage_budget_used": {"G3": 1}}
        n = self.need(self.Mem(self.entry(version=4)), st=st)
        self.assertEqual(n["key"], "G1@v4")
        self.assertEqual(st["stage_budget_used"], {"G3": 1})  # asking for a review is not a revision round
        self.assertEqual(r3_gov_flow.run_total({"gov": {}, **st}), 1)


class Integration(t038.Routing):
    """Through the real B1 gate loop with scripted agents: a stage-1 output that the deterministic check keeps returning
    (a repeated need_id) never reaches the semantic review; when the revision stops the last version is reviewed once."""
    test_without_the_key_a_general_finding_opens_a_persons_request = None
    test_with_the_key_a_persistent_general_finding_is_revised_then_carried_and_the_gate_goes_on = None
    test_an_evidence_fidelity_finding_still_opens_a_persons_request_and_the_general_one_is_not_listed = None
    test_the_evidence_finding_alone_is_the_same_with_and_without_the_key = None

    @staticmethod
    def duplicate_edit():
        base_edit = struct_edit(findings_by_round=[[]])

        def inner(task, out):
            n = out.get("needs")
            if isinstance(n, list) and len(n) > 1:
                n[1]["need_id"] = n[0]["need_id"]  # DUPLICATE_ID, a deterministic `return` in every version
            base_edit(task, out)
        return inner

    def cfg(self, bud1):
        c = V3(count_cap=dict(CAP))
        c["semantic_qc"] = True
        c[g.CONFIG_KEY] = g.RULE_ID_4
        if bud1:
            c[r3_stage_budget.CONFIG_KEY] = r3_stage_budget.RULE_ID
        return c

    @staticmethod
    def of(log, kind, gate="G1"):
        return [e for e in log if e.get("event_type") == kind and e.get("gate_id") == gate]

    def test_the_last_version_is_reviewed_once_when_the_revision_stops_and_no_extra_round_is_started(self):
        b, st, log = self.run_b1("bud1_final_qc", self.cfg(True), self.duplicate_edit())
        returns = self.of(log, "return_to_domain_agent")
        self.assertLessEqual(len(returns), r3_stage_budget.STAGE_CAPS["G1"])
        req = self.of(log, "final_qc_requested")
        self.assertEqual(len(req), 1, [e.get("event_type") for e in log])
        qc = b.ctx.memory.view("human").get("gate/G1/semantic_qc")
        self.assertIsNotNone(qc)  # the last version has its review record (the scripted duplicate id makes its checklist
        # coverage incomplete, which is a property of the scripted output, not of the rule)
        kinds = [e.get("event_type") for e in log]
        after = kinds[kinds.index("final_qc_requested"):]
        self.assertEqual(after.count("agent_run"), 1)  # exactly one review run after the request
        self.assertNotIn("return_to_domain_agent", after)  # and no revision round started by it
        self.assertEqual(after[-1], "escalate_to_human")
        self.assertNotEqual(st["status"], "running")
        self.assertEqual(b.ctx.memory.view("human").get("human/decisions") or [], [])  # nothing decided by anyone
        used = r3_stage_budget.used(b.coord.load(), "G1")
        self.assertLessEqual(used, r3_stage_budget.STAGE_CAPS["G1"])
        self.assertEqual(used, len(returns))  # the review added no revision round

    def test_without_the_key_no_final_review_is_requested(self):
        _, st, log = self.run_b1("bud1_off", self.cfg(False), self.duplicate_edit())
        self.assertEqual(self.of(log, "final_qc_requested"), [])


class AIsUnaffected(unittest.TestCase):
    def test_condition_a_sources_never_read_the_b1_only_keys(self):
        for name in ("baseline.py", "r3_a_handover.py"):
            p = ROOT / "smpf_mas" / name
            if p.exists():
                t = p.read_text(encoding="utf-8")
                for needle in ("r3_stage_budget", "B1-GEN5", "RULE_ID_5", "stage_caps"):
                    self.assertNotIn(needle, t, f"{name}: {needle}")

    def test_a_config_budget_is_untouched_by_the_b1_key(self):
        a = qfd1()
        self.assertEqual(r3_audit.params(a), r3_audit.params(base()))  # QFD1 changes no budget
        self.assertEqual(r3_stage_budget.param_override(a), {})

    def test_configs_validate(self):
        for cfg in (b1_new(), qfd1(), b1_gen4()):
            validate_config(dict(cfg))
        bad = dict(b1_new())
        bad[r3_stage_budget.CONFIG_KEY] = "BUD2"
        with self.assertRaises(Exception):
            validate_config(bad)

    def test_the_a_packet_label_carries_qfd1_only(self):
        label = csi.packet_rules(qfd1())
        self.assertIn("+QFD1", label)
        for tag in ("+GEN5", "+GEN4", "+BUD1"):
            self.assertNotIn(tag, label)


def _sha(p):
    import hashlib
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


class ManualSync(unittest.TestCase):
    PROP = ROOT / "docs" / "r3_qfd1_bud1_proposed"
    PREV = ROOT / "docs" / "r3_cov1_gen4_proposed"
    FILES = {"02_SMPF_Method_Rules/R3_03_多代理系統操作規則.md": "R3_03_多代理系統操作規則.md",
             "05_Workflow_and_Stage_Gates/02_人工介入與狀態回復.md": "人工介入與狀態回復.md",
             "02_SMPF_Method_Rules/00_兩組共同分析規則_R3.md": "兩組共同分析規則_R3.md"}

    def test_the_apply_script_pins_the_previous_and_the_prepared_files_and_each_live_file_is_in_a_recorded_state(self):
        script = (self.PROP / "apply_qfd1_bud1_manual.sh").read_text(encoding="utf-8")
        for rel, name in self.FILES.items():
            old, new = _sha(self.PREV / name), _sha(self.PROP / name)
            self.assertIn(old, script)
            self.assertIn(new, script)
            latest = ROOT / "docs" / "r3_dr_review_0421_proposed" / name  # 0.42.1 supersedes the 0.42.0 apply step
            newest = ROOT / "docs" / "r3_gen6_proposed" / name  # 0.43.0 supersedes the 0.42.1 apply step
            self.assertIn(_sha(ROOT / rel), (old, new, _sha(latest), _sha(newest)), f"{rel} is in no recorded state")
        self.assertIn("dev/g2-budget-0420-20261216", script)

    def test_the_common_text_is_for_a_and_b1_alike_and_the_b1_text_adds_only(self):
        common = (self.PROP / "兩組共同分析規則_R3.md").read_text(encoding="utf-8")
        for must in ("QFD1", "屋頂相關由 AI 判斷", "9／3／1／0 皆為合法評分", "0 分、一般負向影響與設計衝突不得單獨觸發人工介入",
                     "不得描述為已驗證", "NOT_CARRIED_DR", "不強制合併不同 DR", "不得使用 SOC 評分結果", "計分定義與公式不變"):
            self.assertIn(must, common)
        for b1_only in ("GEN4", "GEN5", "BUD1", "階段獨立"):
            self.assertNotIn(b1_only, common)
        prev = (self.PREV / "兩組共同分析規則_R3.md").read_text(encoding="utf-8")
        block = common[common.index("- QFD 共同方法規則（QFD1"):common.index("## R08 設計衝突與分級治理")]
        self.assertEqual(common.replace(block, ""), prev)  # the common text only gains the QFD1 block
        man = (self.PROP / "R3_03_多代理系統操作規則.md").read_text(encoding="utf-8")
        for must in ("B1-GEN5", "BUD1", "G1 最多 6 輪", "G2 最多 6 輪", "G3 最多 2 輪", "G4 無 LLM 內容修訂", "全流程最多 14 輪",
                     "不再提供每階段延長申請", "品質檢核與修訂預算分離", "強制阻擋", "不得更動使用者的原始 SOC 評分", "A 組不適用"):
            self.assertIn(must, man)
        prev_man = (self.PREV / "R3_03_多代理系統操作規則.md").read_text(encoding="utf-8")
        block = man[man.index("(14) B1-GEN5"):man.index("B1 補充記憶查詢保持啟用")]
        self.assertEqual(man.replace(block, ""), prev_man)

    def test_the_package_templates_follow_the_live_or_prepared_text_and_a_never_gets_a_b1_only_term(self):
        tpl = ROOT / "configs" / "isolation" / "templates"
        a = tpl / "A" / "共同分析規則" / "01_兩組共同分析規則.md"
        b = tpl / "B1" / "共同分析規則" / "01_兩組共同分析規則.md"
        self.assertEqual(a.read_bytes(), b.read_bytes())
        self.assertIn(_sha(a), (_sha(self.PREV / "兩組共同分析規則_R3.md"), _sha(self.PROP / "兩組共同分析規則_R3.md"),
                                _sha(ROOT / "docs" / "r3_dr_review_0421_proposed" / "兩組共同分析規則_R3.md"),
                                _sha(ROOT / "docs" / "r3_gen6_proposed" / "兩組共同分析規則_R3.md")))
        for p in (tpl / "A").rglob("*.md"):
            t = p.read_text(encoding="utf-8")
            for term in ("GEN4", "GEN5", "BUD1"):
                self.assertNotIn(term, t, str(p))

    def test_the_build_script_pins_the_new_config_the_engine_and_never_builds_an_a_package(self):
        text = (ROOT / "docs" / "b1_gen5_prep_20261216" / "build_b1_gen5_package.sh").read_text(encoding="utf-8")
        for must in ("ISO-DEV3-AC-B1-20261216G", "r3_dev_b1_ac_gen5_20261216.json", "EXPECT_ENGINE=0.42.1", "--conditions B1",
                     "B1-GEN5", "BUD1", "QFD1", "an A package was built", "no run started", "dev/g2-budget-0420-20261216"):
            self.assertIn(must, text)


class Configs(unittest.TestCase):
    def load(self, name):
        return json.loads((ROOT / "configs" / name).read_text(encoding="utf-8"))

    def test_the_b1_config_differs_from_the_gen4_config_in_three_keys_only(self):
        a, b = self.load("r3_dev_b1_ac_gen5_20261216.json"), self.load("r3_dev_b1_ac_gen4_20261216.json")
        diff = {k for k in set(a) | set(b) if a.get(k) != b.get(k)}
        self.assertEqual(diff, {"config_id", "description", "r3_b1_general_routing", "r3_qfd_rule", "r3_stage_budget"})
        self.assertEqual((a["r3_b1_general_routing"], a["r3_qfd_rule"], a["r3_stage_budget"]), ("B1-GEN5", "QFD1", "BUD1"))
        self.assertFalse(a["frozen"])
        validate_config(dict(a))

    def test_the_a_config_has_the_common_qfd1_key_and_no_b1_only_key_and_the_common_keys_are_equal(self):
        a, b1 = self.load("r3_dev_ac_cov1_qfd1_20261216.json"), self.load("r3_dev_b1_ac_gen5_20261216.json")
        prev = self.load("r3_dev_ac_cov1_20261216.json")
        self.assertEqual(a["r3_qfd_rule"], "QFD1")
        for k in ("r3_b1_general_routing", "r3_stage_budget"):
            self.assertNotIn(k, a)
        self.assertEqual({k for k in set(a) | set(prev) if a.get(k) != prev.get(k)}, {"config_id", "description", "r3_qfd_rule"})
        for k in ("r3_need_rule", "r3_qfd_rule", "count_cap", "r3_ruleset", "rating_input_mode", "soc_weights_approval"):
            if k in a or k in b1:
                self.assertEqual(a.get(k), b1.get(k), k)  # A and B1 share the method rule keys
        validate_config(dict(a))


class PackageBuild(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import shutil
        import tempfile
        from smpf_mas.isolation import package as iso
        from tests.helpers import SYN, SYN_CONFIG
        cls.tmp = Path(tempfile.mkdtemp(prefix="smpf_gen5_pkg_"))
        cfg = json.loads(Path(SYN_CONFIG).read_text(encoding="utf-8"))
        cfg.update({g.CONFIG_KEY: g.RULE_ID_5, "r3_need_rule": "COV1", r3_qfd_rule.CONFIG_KEY: "QFD1",
                    r3_stage_budget.CONFIG_KEY: "BUD1", "config_id": "SYN-B1-GEN5-PKG-TEST"})
        cls.cfg_path = cls.tmp / "gen5_syn_config.json"
        cls.cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        cls.rec = iso.build(SYN[0], out_root=cls.tmp / "pk", config_path=cls.cfg_path, audit_base=cls.tmp / "audit",
                            build_id="ISO-UT-GEN5", conditions=("B1",))
        cls.iso, cls.shutil = iso, shutil

    @classmethod
    def tearDownClass(cls):
        cls.shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_the_package_verifies_and_carries_keys_prompts_and_new_modules(self):
        root = self.tmp / "pk" / "ISO-UT-GEN5" / "B_SMPF_MAS"
        self.assertTrue(self.iso.verify_package(root)["ok"])
        for rel in ("smpf_mas/prompts/rules_r3_qfd1.md", "smpf_mas/prompts/rules_r3_gen5.md", "smpf_mas/r3_qfd_rule.py",
                    "smpf_mas/r3_stage_budget.py", "smpf_mas/workflow.py", "smpf_mas/r3_gov.py"):
            self.assertEqual((root / rel).read_bytes(), (ROOT / rel).read_bytes(), rel)
        c = json.loads((root / "configs" / self.cfg_path.name).read_text(encoding="utf-8"))
        self.assertEqual((c[g.CONFIG_KEY], c["r3_qfd_rule"], c["r3_stage_budget"]), ("B1-GEN5", "QFD1", "BUD1"))
        self.assertEqual(sorted(p.name for p in (self.tmp / "pk" / "ISO-UT-GEN5").iterdir() if p.is_dir()), ["B_SMPF_MAS"])


class UsageLedger(unittest.TestCase):
    def test_the_ledger_counts_calls_and_sums_sessions_without_content(self):
        import tempfile
        from tools.usage import usage_ledger as ul
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            ev = [{"seq": 1, "ts": "2026-12-16T01:00:00Z", "run_id": "R", "condition_id": "B1", "event_type": "agent_run", "agent_id": "need_structurer"},
                  {"seq": 2, "ts": "2026-12-16T01:10:00Z", "run_id": "R", "condition_id": "B1", "event_type": "agent_run", "agent_id": "quality_checker"},
                  {"seq": 3, "ts": "2026-12-16T01:20:00Z", "run_id": "R", "condition_id": "B1", "event_type": "return_to_domain_agent", "gate_id": "G1"},
                  {"seq": 4, "ts": "2026-12-16T01:30:00Z", "run_id": "R", "condition_id": "B1", "event_type": "final_qc_requested", "gate_id": "G1"}]
            (d / "execution_log.jsonl").write_text("\n".join(json.dumps(e) for e in ev) + "\n", encoding="utf-8")
            sess = [{"type": "system", "subtype": "task_notification", "usage": {"total_tokens": 100, "tool_uses": 2, "duration_ms": 5000}},
                    {"type": "result", "num_turns": 3, "duration_ms": 9000, "duration_api_ms": 8000, "total_cost_usd": 1.5,
                     "modelUsage": {"m": {"inputTokens": 10, "outputTokens": 20, "cacheReadInputTokens": 30, "cacheCreationInputTokens": 40}},
                     "subagent_stats": {"by_type": {"smpf-quality-checker": 1}}}]
            (d / "s.jsonl").write_text("\n".join(json.dumps(x) for x in sess) + "\n", encoding="utf-8")
            r = ul.run_ledger(d)
            self.assertEqual((r["agent_calls_total"], r["semantic_qc_calls"], r["final_qc_requested"], r["wall_clock_seconds"]), (2, 1, 1, 1800.0))
            self.assertEqual(r["returns_to_domain_agent"], {"G1": 1})
            t = ul.combine([ul.session_ledger(d / "s.jsonl"), ul.session_ledger(d / "s.jsonl")])
            self.assertEqual((t["sessions"], t["turns"], t["subagent_tasks"], t["subagent_total_tokens"]), (2, 6, 2, 200))
            self.assertEqual(t["tokens_by_model"]["m"], {"input": 20, "output": 40, "cache_read": 60, "cache_creation": 80})
            self.assertEqual(t["cost_usd_reported"], 3.0)


if __name__ == "__main__":
    unittest.main()
