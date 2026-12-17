"""Engine 0.40.0 (B1-GEN3, researcher's root-cause instruction of 2026-12-16): structural relations, evidence-support
findings revised first, the QC judgement across an impact review, the window counted by progress.

Synthetic case, test channel, scripted agents; nothing here is a person's decision or a real result. The checks:
  * every GEN1 / GEN2 behaviour is unchanged for a config without the GEN3 value (the older test files run unchanged);
  * an issue is related to another only through the items / evidence in its own structured fields, never through ids in
    free text; a core / scope question holds back only the items it concerns, count-cap blockers still hold back all;
  * an evidence-support finding is returned first and, when the existing budget stops the revision, STAYS a person's
    blocking issue (never carried, waived or downgraded); safety / non-waivable issues are never routed;
  * a wrong agent label (needs_review / conflict kind) neither blocks the gate nor lets a major issue through;
  * the window restarts only after a round that closed an actionable issue; no budget is extended (gate 6, run 10);
  * A is not affected; no budget, key, check item, role or gate changed.
"""
import json
import unittest
from pathlib import Path

from smpf_mas import r3_audit
from smpf_mas import r3_b1_general as g
from smpf_mas.workflow import validate_config

from tests import test_r3_b1_general_0380 as t038
from tests.test_r3_b1_general_0380 import issue
from tests.test_r3_b1_general_0390 import conflict_obj, needs_edit
from tests.test_r3_gov_v2_flows import v2edit
from tests.test_r3_v3 import V3

ROOT = Path(__file__).resolve().parents[1]


def cfg3(**extra):
    c = V3()
    c[g.CONFIG_KEY] = g.RULE_ID_3
    c.update(extra)
    return c


def capped(**extra):
    return cfg3(count_cap={"max_ur": 10, "max_dr": 20}, **extra)


def cfg2():
    c = V3()
    c[g.CONFIG_KEY] = g.RULE_ID_2
    return c


def mk(code, subject="UR01", severity="escalate", waivable=True, evidence=(), message="m", iid=None):
    return {"issue_id": iid or f"id-{code}-{subject}", "code": code, "severity": severity, "waivable": waivable,
            "resolution": "open", "subject": subject, "message": message, "evidence_ids": list(evidence)}


NEEDS = {"needs": [{"need_id": "UR07", "evidence_ids": ["E054", "E055"]}, {"need_id": "UR08", "evidence_ids": ["E060"]}],
         "candidate_needs": [{"candidate_id": "C03", "evidence_ids": ["E031"], "formal_need_ids": []},
                             {"candidate_id": "C19", "evidence_ids": ["E070"], "formal_need_ids": []},
                             {"candidate_id": "C20", "evidence_ids": ["E055"], "formal_need_ids": []}]}


class Classify(unittest.TestCase):
    def cl(self, issue_, others=(), judged=True, needs=NEEDS, pending=(), cfg=None, gate="G1"):
        open_ = [issue_, *others]
        return g.classify3(issue_, open_, cfg or capped(), gate, judged, needs, set(pending))

    def test_the_level_of_the_value_and_the_gen2_behaviours_it_includes(self):
        self.assertEqual((g.level(cfg3()), g.level(cfg2())), (3, 2))
        self.assertTrue(g.enabled(cfg3()) and g.enabled_tag(cfg3()))

    # -- evidence-support findings -------------------------------------------------------------------------------
    def test_an_evidence_support_finding_is_revised_first(self):
        for c in g.REVISE_FIRST:
            self.assertEqual(self.cl(mk(c)), "revise_first", c)

    def test_only_an_open_waivable_escalate_support_finding_is_routed_and_safety_never_is(self):
        self.assertIsNone(self.cl(mk("SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT", waivable=False)))
        self.assertIsNone(self.cl(mk("SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT", severity="return")))
        for c in ("SEMANTIC_QC_SAFEGUARD_INADEQUATE", "SEMANTIC_QC_SAFEGUARD_UNCLEAR", "SEMANTIC_QC_RELATION_DOUBT",
                  "R3_CORE_NEED_MISSING", "R3_COUNT_CAP_EXCEEDED", "R3_UR_CLAIM_PARTIALLY_SUPPORTED",
                  "SEMANTIC_QC_NOT_PERFORMED"):
            self.assertIsNone(self.cl(mk(c)), c)

    # -- structural relations --------------------------------------------------------------------------------------
    def test_refs_come_from_the_structured_fields_and_never_from_free_text(self):
        i = mk("SEMANTIC_QC_COMPOUND_NEED", "UR01", evidence=["E001"], message="UR09 and E077 are only mentioned here")
        self.assertEqual(g.refs3(i), {"UR01", "E001"})
        c = mk("AGENT_REPORTED_CONFLICT", "need_structurer",
               message="[other] UR07+UR08 | E054,E060 | UR02 and E099 appear only in the text")
        self.assertEqual(g.refs3(c), {"UR07", "UR08", "E054", "E060"})

    def test_a_core_question_holds_back_only_what_its_item_cites(self):
        core = mk("R3_CORE_UNDETERMINED", "UR07", severity="escalate", waivable=False)
        unrelated = mk("CANDIDATE_NOT_CARRIED", "C03", evidence=["E031"])
        related = mk("CANDIDATE_NOT_CARRIED", "C20", evidence=["E055"])  # E055 is cited by UR07
        self.assertEqual(self.cl(unrelated, [core]), "direct")
        self.assertIsNone(self.cl(related, [core]))
        flag_unrelated = mk("EVIDENCE_NEEDS_HUMAN_REVIEW", "E031", evidence=["E031"])
        flag_related = mk("EVIDENCE_NEEDS_HUMAN_REVIEW", "E054", evidence=["E054"])
        self.assertEqual(self.cl(flag_unrelated, [core]), "direct")
        self.assertIsNone(self.cl(flag_related, [core]))

    def test_a_scope_expansion_request_holds_back_its_own_candidate_only(self):
        scope = mk("R3_SCOPE_EXPANSION_REQUEST", "C19", severity="escalate", waivable=False)
        self.assertIsNone(self.cl(mk("CANDIDATE_NOT_CARRIED", "C19", evidence=["E070"]), [scope]))
        self.assertEqual(self.cl(mk("CANDIDATE_NOT_CARRIED", "C03", evidence=["E031"]), [scope]), "direct")

    def test_a_count_cap_blocker_or_a_missing_core_need_still_holds_back_every_candidate_and_evidence_flag(self):
        for code in ("R3_COUNT_CAP_EXCEEDED", "R3_COUNT_CAP_ESSENTIAL_LOST", "R3_CORE_NEED_MISSING"):
            b = mk(code, "UR09", severity="return", waivable=False)
            self.assertIsNone(self.cl(mk("CANDIDATE_NOT_CARRIED", "C03", evidence=["E031"]), [b]), code)
            self.assertIsNone(self.cl(mk("EVIDENCE_NEEDS_HUMAN_REVIEW", "E031", evidence=["E031"]), [b]), code)

    def test_without_the_stage_output_the_relation_is_unknown_and_a_person_decides(self):
        core = mk("R3_CORE_UNDETERMINED", "UR07", waivable=False)
        self.assertIsNone(self.cl(mk("CANDIDATE_NOT_CARRIED", "C03", evidence=["E031"]), [core], needs=None))
        self.assertIsNone(self.cl(mk("EVIDENCE_NEEDS_HUMAN_REVIEW", "E031", evidence=["E031"]), [core], needs=None))

    def test_the_cap_candidate_rule_needs_the_cap_and_g1(self):
        c = mk("CANDIDATE_NOT_CARRIED", "C03", evidence=["E031"])
        self.assertEqual(self.cl(c), "direct")
        self.assertIsNone(self.cl(c, gate="G2"))
        self.assertIsNone(self.cl(c, cfg=cfg3()))  # no count_cap in the config: the cap check is what judges a lost need

    # -- conflicts -----------------------------------------------------------------------------------------------
    def conflict(self, subject="need_structurer", kind="other", items="UR07+UR08", ev="E054,E060"):
        return mk("AGENT_REPORTED_CONFLICT", subject, message=f"[{kind}] {items} | {ev} | text")

    def test_a_difference_of_users_is_not_a_contradiction_and_a_core_question_on_its_item_does_not_make_it_one(self):
        core = mk("R3_CORE_UNDETERMINED", "UR07", waivable=False)
        self.assertEqual(self.cl(self.conflict(), [core]), "revisable")
        self.assertEqual(self.cl(self.conflict("context_analyst"), [core]), "direct")  # the analyst cannot revise alone
        self.assertIsNone(self.cl(self.conflict("context_analyst"), judged=False))     # no completed QC review: a person

    def test_the_agents_own_evidence_contradiction_kind_stays_with_a_person(self):
        self.assertIsNone(self.cl(self.conflict(kind="evidence_contradiction")))

    def test_a_conflict_on_the_evidence_of_an_open_support_finding_waits_while_that_finding_is_revised_then_goes_to_a_person(self):
        sup = mk("SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT", "UR08", evidence=["E060"])
        c = self.conflict()
        self.assertEqual(self.cl(c, [sup], pending={sup["issue_id"]}), "wait")
        self.assertIsNone(self.cl(c, [sup], pending=()))  # the revision stopped: the major issue is not being revised

    def test_a_conflict_unrelated_to_any_major_issue_is_not_held_by_one(self):
        sup = mk("SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT", "UR03", evidence=["E003"])
        self.assertEqual(self.cl(self.conflict(), [sup]), "revisable")

    # -- flags -------------------------------------------------------------------------------------------------
    def test_a_flag_is_judged_by_the_qc_and_never_by_the_label(self):
        f = mk("NEED_NEEDS_REVIEW", "UR03")
        self.assertEqual(self.cl(f), "direct")
        self.assertIsNone(self.cl(f, judged=False))

    def test_a_flag_on_the_item_of_a_core_question_or_a_non_revised_major_issue_stays_with_a_person(self):
        self.assertIsNone(self.cl(mk("NEED_NEEDS_REVIEW", "UR07"), [mk("R3_CORE_UNDETERMINED", "UR07", waivable=False)]))
        sup = mk("SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT", "UR09", evidence=["E009"])
        self.assertIsNone(self.cl(mk("NEED_NEEDS_REVIEW", "UR09"), [sup]))
        self.assertEqual(self.cl(mk("NEED_NEEDS_REVIEW", "UR09"), [sup], pending={sup["issue_id"]}), "wait")

    def test_a_general_finding_on_the_same_item_is_not_major(self):
        self.assertEqual(self.cl(mk("NEED_NEEDS_REVIEW", "UR03"), [mk("SEMANTIC_QC_COMPOUND_NEED", "UR03")]), "direct")

    def test_other_issues_are_not_touched(self):
        for c in ("NEED_ABSTAIN", "SOC_ABSTAIN", "EVIDENCE_OUT_OF_SCOPE", "R3_CORE_UNDETERMINED"):
            self.assertIsNone(self.cl(mk(c)), c)


class FakeQC:
    """Just enough of the QC for qc_judged3: a memory with the stage output and the semantic-QC records."""
    SEMANTIC_KEYS = {"G1": "stage1/needs"}

    def __init__(self, recs, version=3):
        self.recs, self.version = recs, version
        qc = self
        self.mem = type("M", (), {
            "get_entry": lambda s, k: {"version": qc.version, "payload": {}},
            "get": lambda s, k, v=None: qc.recs[-1]})()

    @staticmethod
    def qualifies_for_approval(rec):
        return bool(rec) and rec.get("status") == "completed" and rec.get("scope") == "full" \
            and (rec.get("coverage") or {}).get("complete") is True

    def _review_subject(self, gate, entry):
        return {"key": "stage1/needs", "version": entry["version"]}, entry["payload"], []

    def _qc_records(self, gate):
        return self.recs


def rec(version, scope, complete=True, status="completed", base=None):
    return {"subject_ref": {"key": "stage1/needs", "version": version}, "status": status, "scope": scope,
            "coverage": {"complete": complete}, "change_impact": {"base_ref": base} if base else None}


class QcJudgement(unittest.TestCase):
    cfg = {"semantic_qc": True, "r3_ruleset": "v3"}

    def test_a_full_review_of_the_current_output_judges_it(self):
        self.assertTrue(g.qc_judged3(FakeQC([rec(3, "full")]), "G1", self.cfg))

    def test_an_impact_review_judges_it_when_its_base_is_a_complete_full_review_of_the_same_output(self):
        base = {"key": "stage1/needs", "version": 2}
        recs = [rec(2, "full"), rec(3, "impact", base=base)]
        self.assertFalse(g.qc_judged(FakeQC(recs), "G1", self.cfg))      # GEN2: never, from the second revision on
        self.assertTrue(g.qc_judged3(FakeQC(recs), "G1", self.cfg))

    def test_an_incomplete_unbased_or_failed_review_does_not_judge(self):
        base = {"key": "stage1/needs", "version": 2}
        for recs in ([rec(2, "full"), rec(3, "impact", complete=False, base=base)],
                     [rec(2, "full"), rec(3, "impact", base=None)],
                     [rec(2, "full", complete=False), rec(3, "impact", base=base)],
                     [rec(2, "full"), rec(3, "impact", base=base, status="not_performed")],
                     [rec(2, "full"), rec(3, "impact", base={"key": "stage1/needs", "version": 1})]):
            self.assertFalse(g.qc_judged3(FakeQC(recs), "G1", self.cfg), recs[-1])

    def test_no_review_of_the_current_output_does_not_judge(self):
        self.assertFalse(g.qc_judged3(FakeQC([rec(2, "full")], version=3), "G1", self.cfg))


class Window(unittest.TestCase):
    AUTO = ("auto_return", "self_revision")

    def hist(self, origins):
        return [{"version": n + 1, "origin": o} for n, o in enumerate(origins)]

    def test_rounds_without_progress_count_like_the_plain_window(self):
        h = self.hist(["initial", "auto_return", "auto_return"])
        st = {"gov_progress": {"G1": {"1": ["a|UR1"], "2": ["a|UR1"], "3": ["a|UR1"]}}}
        self.assertEqual(g.window_without_progress(st, "G1", h, self.AUTO), 2)

    def test_a_round_that_closed_an_actionable_issue_restarts_the_count(self):
        h = self.hist(["initial", "auto_return", "auto_return"])
        st = {"gov_progress": {"G1": {"1": ["a|UR1", "b|UR2"], "2": ["a|UR1"], "3": ["a|UR1"]}}}
        self.assertEqual(g.window_without_progress(st, "G1", h, self.AUTO), 1)
        st["gov_progress"]["G1"]["3"] = []
        self.assertEqual(g.window_without_progress(st, "G1", h, self.AUTO), 0)

    def test_a_person_decision_ends_the_window_as_before(self):
        h = self.hist(["initial", "auto_return", "person_return", "auto_return"])
        st = {"gov_progress": {"G1": {"1": ["a"], "2": ["a"], "3": ["a"], "4": ["a"]}}}
        self.assertEqual(g.window_without_progress(st, "G1", h, self.AUTO), 1)

    def test_a_missing_record_is_never_more_lenient_than_the_plain_window(self):
        h = self.hist(["initial", "auto_return", "auto_return"])
        self.assertEqual(g.window_without_progress({}, "G1", h, self.AUTO), 2)

    def test_actionable_keys_ignore_labels(self):
        iss = [mk("NEED_NEEDS_REVIEW", "UR01"), mk("AGENT_REPORTED_CONFLICT", "need_structurer"),
               mk("CANDIDATE_NOT_CARRIED", "C03"), mk("SEMANTIC_QC_COMPOUND_NEED", "UR02"),
               mk("SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT", "UR03"), mk("R3_CORE_UNDETERMINED", "UR07", waivable=False),
               mk("R3_UR_CLAIM_PARTIALLY_SUPPORTED", "UR05", "return", False)]
        self.assertEqual(g.actionable_keys(iss), ["R3_CORE_UNDETERMINED|UR07", "R3_UR_CLAIM_PARTIALLY_SUPPORTED|UR05",
                                                  "SEMANTIC_QC_COMPOUND_NEED|UR02", "SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT|UR03"])


class ConfigScope(unittest.TestCase):
    def test_gen3_is_accepted_and_the_gen3_config_differs_from_gen2_only_by_the_value_and_the_labels(self):
        validate_config(cfg3())
        a = json.loads((ROOT / "configs/r3_dev_b1_ac_gen2_20261215.json").read_text(encoding="utf-8"))
        b = json.loads((ROOT / "configs/r3_dev_b1_ac_gen3_20261216.json").read_text(encoding="utf-8"))
        self.assertEqual(b[g.CONFIG_KEY], g.RULE_ID_3)
        for k in sorted((set(a) | set(b)) - {"config_id", "description", g.CONFIG_KEY}):
            self.assertEqual(a.get(k), b.get(k), k)
        self.assertFalse(b["frozen"])
        validate_config(b)

    def test_no_budget_key_or_check_was_added(self):
        self.assertEqual(r3_audit.params(cfg3()), r3_audit.params(V3()))
        self.assertEqual(set(cfg3()) - set(V3()), {g.CONFIG_KEY})
        p = r3_audit.params(cfg3())
        self.assertEqual((p["budget_window_auto"], p["budget_gate"], p["budget_run"], p["budget_gate_max"],
                          p["budget_run_max"], p["budget_concern_auto"]), (2, 6, 10, 8, 12, 3))

    def test_the_a_driver_never_reads_the_b1_routing_rule_or_the_window_change(self):
        for rel in ("smpf_mas/baseline.py", "smpf_mas/r3_a_handover.py"):
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn("r3_b1_general", text, rel)
            self.assertNotIn("window_without_progress", text, rel)

    def test_an_older_b1_config_counts_the_window_as_before(self):
        text = (ROOT / "smpf_mas/r3_gov_flow.py").read_text(encoding="utf-8")
        self.assertIn("level(run.ctx.config) >= 3", text)  # the window change is behind the GEN3 value only


def _sha(p):
    import hashlib
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


class ManualSync(unittest.TestCase):
    """The B1-GEN3 manual wording: prepared next to the apply script (the live manual folders are the researcher's to
    write), copied verbatim into the B1 package template, pinned by hash in the states a live file can be in."""
    PROP = ROOT / "docs" / "r3_b1_gen3_proposed"
    R3 = "02_SMPF_Method_Rules/R3_03_多代理系統操作規則.md"
    HI = "05_Workflow_and_Stage_Gates/02_人工介入與狀態回復.md"
    STATES = {R3: ("4de0bed68559eb3a1289d3ce8d028ac3fe04ca210d4030d232975834fe67a766",
                   "62fe610da061b734b033dd9ec79ba2eadb1e8daadee43031f39414ca31fd34a2", "R3_03_多代理系統操作規則.md"),
              HI: ("1a5d023202544eeb47c676ba861f22974944c40234079d7e3727884edc65abb9",
                   "a1dbf170b5aeb4b89773509a2e1e277d1ae9e2f75b0f20376228562484e1588c", "人工介入與狀態回復.md")}

    def test_the_prepared_files_are_the_ones_the_apply_script_pins(self):
        script = (self.PROP / "apply_b1_gen3_manual.sh").read_text(encoding="utf-8")
        for rel, (old, new, name) in self.STATES.items():
            self.assertEqual(_sha(self.PROP / name), new, name)
            self.assertIn(old, script)
            self.assertIn(new, script)

    def test_each_live_manual_is_in_a_recorded_state(self):
        for rel, (old, new, name) in self.STATES.items():
            gen4 = {self.R3: "465e42940349e6146f8e1b197dfbc887e7c00cd4082f7313373b5bef020c469d", self.HI: "bba6568f2ede6379a4acb27a0b04b484d968c46808a9ecf4e56062aa15ef4020"}[rel]  # 0.41.0: COV1+GEN4 manuals (docs/r3_cov1_gen4_proposed)
            gen5 = {self.R3: "1618acbeee940b5f8d2ac971e6a3bf06182dc361db2c6a37f1d468db8621927f", self.HI: "01dce4e0cf743a9565059e400c30188734bd3a8f0006f80f5eb501b12dbf46b5"}[rel]  # 0.42.0: QFD1+GEN5+BUD1 manuals (docs/r3_qfd1_bud1_proposed)
            gen6 = {self.R3: "f0683e11441e83d4dcf79c8816d58652d422fc8b15a43dd85aa1bf80d9862c33", self.HI: "8961fc38bd48ad38b32693ab34b693705cfbd652c387ef6e79010f2c08db01fe"}[rel]  # 0.42.1: + central DR review presentation (docs/r3_dr_review_0421_proposed)
            gen7 = {self.R3: "3e5fc6a9bbef74a5590f3510d32c3f6797b6d03bb3b0324dd00440a4cb53c3a7", self.HI: "975dcdd1827130b06eeab6626bbc4bc9c6497dc383a7912d2c756182878b0e90"}[rel]  # 0.43.0: + B1-GEN6 / RLOG1 (docs/r3_gen6_proposed)
            self.assertIn(_sha(ROOT / rel), (old, new, gen4, gen5, gen6, gen7), f"{rel} is in no recorded state")

    def test_the_prepared_text_only_adds_and_the_b1_template_carries_it_while_a_is_untouched(self):
        old = (ROOT / self.R3).read_text(encoding="utf-8") if _sha(ROOT / self.R3) == self.STATES[self.R3][0] else None
        new = (self.PROP / self.STATES[self.R3][2]).read_text(encoding="utf-8")
        block = new[new.index("B1-GEN3（引擎 0.40.0"):new.index("GEN3 不增加預算")]
        if old is not None:
            self.assertIn(block, new)
            self.assertEqual(new.replace(block, "").replace("GEN3 不增加預算、次數、檢核項、門檻、代理、角色、Gate、公式或 Prompt；沒有此值的 run 行為不變。\n", ""), old)
        tpl = ROOT / "configs" / "isolation" / "templates"
        gen4 = ROOT / "docs" / "r3_cov1_gen4_proposed" / self.STATES[self.R3][2]  # 0.41.0: the template follows the newest text
        self.assertIn((tpl / "B1" / "多代理系統操作規則.md").read_bytes(),
                      ((self.PROP / self.STATES[self.R3][2]).read_bytes(), gen4.read_bytes(),
                       (ROOT / "docs" / "r3_qfd1_bud1_proposed" / self.STATES[self.R3][2]).read_bytes(),  # 0.42.0
                       (ROOT / "docs" / "r3_dr_review_0421_proposed" / self.STATES[self.R3][2]).read_bytes(),  # 0.42.1
                       (ROOT / "docs" / "r3_gen6_proposed" / self.STATES[self.R3][2]).read_bytes()))  # 0.43.0 (the researcher-applied GEN6 text)
        self.assertFalse(any("GEN3" in p.read_text(encoding="utf-8") for p in (tpl / "A").rglob("*.md")))
        for must in ("不增加預算", "階段 6、全流程 10", "不標為未解決限制", "10／20" if False else "窗口（上限 2 不變）"):
            self.assertIn(must, new)


def struct_edit(*, findings_by_round=None, conflict=None, status=None, status_subject_index=0):
    """Scripted agents: the G1 semantic QC of round n reports `findings_by_round[n-1]` (a list of (code, subject));
    the last list repeats. Every stage-1 need output may carry a needs_review flag / a reported conflict."""
    state = {"n": 0}

    def inner(task, out):
        if isinstance(out.get("needs"), list) and out["needs"]:
            if status:
                out["needs"][status_subject_index]["status"] = status
            if conflict:
                out["conflicts"] = list(out.get("conflicts") or []) + [conflict]
        if task == "semantic_qc" and out.get("gate_id") == "G1" and findings_by_round:
            rnd = findings_by_round[min(state["n"], len(findings_by_round) - 1)]
            state["n"] += 1
            for code, subj in rnd:
                out["findings"].append({"subject": subj, "code": code, "message": f"scripted {code}", "evidence_ids": []})
    return v2edit(inner)


class Routing(t038.Routing):
    """Integration through the real B1 gate loop (scripted agents). The 0.38.0 tests are skipped here."""
    test_without_the_key_a_general_finding_opens_a_persons_request = None
    test_with_the_key_a_persistent_general_finding_is_revised_then_carried_and_the_gate_goes_on = None
    test_an_evidence_fidelity_finding_still_opens_a_persons_request_and_the_general_one_is_not_listed = None
    test_the_evidence_finding_alone_is_the_same_with_and_without_the_key = None

    def open_codes(self, b1):
        reqs = b1.ctx.memory.view("human").get("human/requests") or {}
        opened = [r for r in reqs.values() if r.get("gate_id") == "G1" and r.get("status") == "open"]
        return opened, set().union(*[{i["code"] for i in r["issues"] if i["resolution"] == "open"} for r in opened]) \
            if opened else set()

    def g1_returns(self, log):
        return [e for e in log if e.get("event_type") == "return_to_domain_agent" and e.get("gate_id") == "G1"]

    def test_an_evidence_support_finding_is_returned_first_and_then_stays_a_blocking_issue_for_a_person(self):
        edit = struct_edit(findings_by_round=[[("EVIDENCE_DOES_NOT_SUPPORT", "UR01")]])
        b2, st2, log2 = self.run_b1("g3_sup_gen2", cfg2(), edit)
        b3, st3, log3 = self.run_b1("g3_sup_gen3", cfg3(), struct_edit(findings_by_round=[[("EVIDENCE_DOES_NOT_SUPPORT", "UR01")]]))
        self.assertEqual((st2["status"], st3["status"]), ("awaiting_human", "awaiting_human"))
        self.assertEqual(self.g1_returns(log2), [])               # GEN2: straight to a person, the agent never saw it
        self.assertGreaterEqual(len(self.g1_returns(log3)), 1)    # GEN3: the agent path first
        notes = " ".join(str(e.get("details", {}).get("notes")) for e in self.g1_returns(log3))
        self.assertIn("SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT UR01", notes)  # the QC's finding reached the domain agent
        _, codes = self.open_codes(b3)
        self.assertIn("SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT", codes)       # after the stop: still the person's issue
        rep = self.g1_report(b3)
        sup = [i for i in rep["issues"] if i["code"] == "SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT"]
        self.assertTrue(sup and all(i["resolution"] == "open" for i in sup))  # never carried, never waived
        self.assertEqual(b3.ctx.memory.view("human").get("human/decisions") or [], [])

    def test_the_revision_stays_inside_the_existing_budget_when_nothing_progresses(self):
        b3, st3, log3 = self.run_b1("g3_budget", cfg3(), struct_edit(findings_by_round=[[("EVIDENCE_DOES_NOT_SUPPORT", "UR01")]]))
        p = r3_audit.params(cfg3())
        self.assertLessEqual(len(self.g1_returns(log3)), p["budget_window_auto"])  # no progress: the same window as before

    def test_progress_restarts_the_window_but_never_passes_the_gate_and_run_budgets(self):
        a, b = ("EVIDENCE_DOES_NOT_SUPPORT", "UR01"), ("EVIDENCE_DOES_NOT_SUPPORT", "UR02")
        rounds = [[a], [b], [a], [b], [a], [b], [a], [b], [a], [b], [a], [b]]
        _, st2, log2 = self.run_b1("g3_prog_gen2", cfg2(), struct_edit(findings_by_round=rounds))
        _, st3, log3 = self.run_b1("g3_prog_gen3", cfg3(), struct_edit(findings_by_round=rounds))
        p = r3_audit.params(cfg3())
        n2, n3 = len(self.g1_returns(log2)), len(self.g1_returns(log3))
        self.assertLessEqual(n2, p["budget_window_auto"])
        self.assertGreater(n3, n2)                       # a round that closed something restarts the window
        self.assertLessEqual(n3, p["budget_gate"])       # gate 6 and run 10 stay the ceiling
        self.assertEqual(st3["status"], "awaiting_human", st3)

    def test_a_general_finding_and_a_support_finding_together_the_person_sees_only_the_support_finding(self):
        b3, st3, _ = self.run_b1("g3_mixed", cfg3(), struct_edit(findings_by_round=[
            [("EVIDENCE_DOES_NOT_SUPPORT", "UR01"), ("COMPOUND_NEED", "UR02")]]))
        self.assertEqual(st3["status"], "awaiting_human", st3)
        _, codes = self.open_codes(b3)
        self.assertIn("SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT", codes)
        self.assertNotIn("SEMANTIC_QC_COMPOUND_NEED", codes)

    def test_a_safety_finding_is_never_routed(self):
        _, st2, log2 = self.run_b1("g3_safe_gen2", cfg2(), struct_edit(findings_by_round=[[("SAFEGUARD_INADEQUATE", "UR01")]]))
        b3, st3, log3 = self.run_b1("g3_safe_gen3", cfg3(), struct_edit(findings_by_round=[[("SAFEGUARD_INADEQUATE", "UR01")]]))
        self.assertEqual((st2["status"], st3["status"]), ("awaiting_human", "awaiting_human"))
        self.assertEqual(self.kinds(log2), self.kinds(log3))  # identical event sequence: nothing routed

    def test_a_wrong_needs_review_label_does_not_block_the_gate_when_the_qc_finds_nothing(self):
        b3, st3, log3 = self.run_b1("g3_flag_ok", cfg3(), needs_edit(status="needs_review"))
        self.assertNotEqual(st3["status"], "awaiting_human", st3)
        rep = self.g1_report(b3)
        self.assertEqual([i["code"] for i in rep["issues"] if i["resolution"] == "carried_forward"], ["NEED_NEEDS_REVIEW"])
        self.assertEqual(rep["summary"]["r3_b1_general_routing"]["rule"], g.RULE_ID_3)
        self.assertFalse(rep["summary"]["r3_b1_general_routing"]["accepted_by_person"])

    def test_a_flag_next_to_an_unsettled_support_finding_on_its_item_is_not_carried(self):
        b3, st3, _ = self.run_b1("g3_flag_major", cfg3(), needs_edit(
            status="needs_review", findings=["EVIDENCE_DOES_NOT_SUPPORT"]))
        self.assertEqual(st3["status"], "awaiting_human", st3)
        _, codes = self.open_codes(b3)
        self.assertIn("NEED_NEEDS_REVIEW", codes)
        self.assertIn("SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT", codes)

    def test_a_conflict_kinded_evidence_contradiction_still_goes_to_a_person(self):
        b3, st3, _ = self.run_b1("g3_conf_evc", cfg3(), needs_edit(conflict=conflict_obj(
            ["UR07", "UR08"], kind="evidence_contradiction", evidence_ids=("E001", "E002"))))
        self.assertEqual(st3["status"], "awaiting_human", st3)
        _, codes = self.open_codes(b3)
        self.assertIn("AGENT_REPORTED_CONFLICT", codes)

    def test_a_difference_of_users_is_returned_then_carried_with_its_positions(self):
        b3, st3, log3 = self.run_b1("g3_conf_other", cfg3(), needs_edit(conflict=conflict_obj(["UR07", "UR08"], kind="other")))
        self.assertNotEqual(st3["status"], "awaiting_human", st3)
        rep = self.g1_report(b3)
        carried = [i for i in rep["issues"] if i["resolution"] == "carried_forward"]
        self.assertEqual([i["code"] for i in carried], ["AGENT_REPORTED_CONFLICT"])
        self.assertIn("the two needs are read differently", carried[0]["message"])

    def test_a_conflict_on_the_evidence_of_an_unsettled_support_finding_is_not_carried(self):
        b3, st3, _ = self.run_b1("g3_conf_major", cfg3(), needs_edit(
            conflict=conflict_obj(["UR01", "UR08"]), findings=["EVIDENCE_DOES_NOT_SUPPORT"]))
        self.assertEqual(st3["status"], "awaiting_human", st3)
        _, codes = self.open_codes(b3)
        self.assertIn("AGENT_REPORTED_CONFLICT", codes)
        self.assertIn("SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT", codes)

    def test_the_record_keeps_the_original_issues_and_the_log_chain(self):
        b3, st3, log3 = self.run_b1("g3_log", cfg3(), struct_edit(findings_by_round=[[("EVIDENCE_DOES_NOT_SUPPORT", "UR01")]]))
        reports = b3.ctx.memory.view("human")
        v = reports.latest_version("gate/G1/report")
        self.assertGreaterEqual(v, 2)
        first = reports.get("gate/G1/report", 1)           # the QC's own report stays an earlier version
        self.assertTrue(any(i["code"] == "SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT" and i["severity"] == "escalate"
                            for i in first["issues"]))
        ok, problems = b3.ctx.log.verify()
        self.assertTrue(ok, problems)


if __name__ == "__main__":
    unittest.main()
