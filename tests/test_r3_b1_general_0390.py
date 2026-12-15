"""Engine 0.39.0 (B1-GEN2, researcher's final B1 governance instruction of 2026-12-15): needs-review flags judged by the
independent QC, reported conflicts through the agent path, and the per-group brief of the human decision package.

Synthetic case, test channel, scripted agents; nothing here is a person's decision or a real result. The checks:
  * B1-GEN1 behaviour is unchanged (flags and conflicts still open a person's request);
  * B1-GEN2: a flag with no related major issue and a completed QC review is carried forward; a conflict is returned to
    the domain agent first and carried when the existing budget stops it; a flag / conflict on the same item as a major
    issue still opens a person's request; the major issue itself is never routed;
  * no budget, round, check item, threshold, formula, role or gate changed; A is not affected;
  * the decision package gains a presentation-only brief (never pre-selected, never accept for a non-acceptable issue).
"""
import copy
import json
import unittest
from pathlib import Path

from smpf_mas import decision_package as dp
from smpf_mas import r3_b1_general as g
from smpf_mas.workflow import validate_config

from tests import test_r3_b1_general_0380 as t038
from tests.test_r3_b1_general_0380 import finding_edit, issue
from tests.test_r3_gov_v2_flows import v2edit
from tests.test_r3_v3 import V3

ROOT = Path(__file__).resolve().parents[1]


def cfg2(**extra):
    c = V3()
    c[g.CONFIG_KEY] = g.RULE_ID_2
    c.update(extra)
    return c


def cfg1():
    c = V3()
    c[g.CONFIG_KEY] = g.RULE_ID
    return c


def conflict_obj(subjects, kind="interpretation_dispute", description="the two needs are read differently",
                 evidence_ids=("E001",)):
    return {"kind": kind, "description": description, "evidence_ids": list(evidence_ids), "subjects": list(subjects)}


def needs_edit(status=None, conflict=None, findings=(), finding_subject="UR01"):
    """Every stage-1 need output carries the flag / conflict (a persistent agent view); the semantic QC of G1 reports
    `findings` on `finding_subject`."""
    def inner(task, out):
        if isinstance(out.get("needs"), list) and out["needs"]:
            if status:
                out["needs"][0]["status"] = status
            if conflict:  # the agent's structured form: kind, description, evidence ids, subjects
                out["conflicts"] = list(out.get("conflicts") or []) + [conflict]
        if task == "semantic_qc" and out.get("gate_id") == "G1":
            for c in findings:
                out["findings"].append({"subject": finding_subject, "code": c, "message": f"scripted {c}",
                                        "evidence_ids": []})
    return v2edit(inner)


class KindTable(unittest.TestCase):
    def kind(self, code, cfg, others=(), judged=True, subject="UR01", message="m", **kw):
        i = issue(code, subject=subject, **kw)
        i["message"] = message
        return g.kind(i, [i, *others], cfg, "G1", judged)

    def test_the_level_of_each_config_value(self):
        self.assertEqual((g.level(V3()), g.level(cfg1()), g.level(cfg2())), (0, 1, 2))

    def test_gen1_leaves_flags_and_conflicts_alone(self):
        for c in ("NEED_NEEDS_REVIEW", "CONTEXT_ANALYSIS_NEEDS_REVIEW", "EVIDENCE_NEEDS_HUMAN_REVIEW",
                  "AGENT_REPORTED_CONFLICT"):
            self.assertIsNone(self.kind(c, cfg1()), c)

    def test_gen2_flag_is_carried_only_when_the_qc_judged_the_current_output(self):
        for c in ("NEED_NEEDS_REVIEW", "CONTEXT_ANALYSIS_NEEDS_REVIEW", "EVIDENCE_NEEDS_HUMAN_REVIEW",
                  "REQUIREMENT_NEEDS_REVIEW"):
            self.assertEqual(self.kind(c, cfg2()), "direct", c)
            self.assertIsNone(self.kind(c, cfg2(), judged=False), c)  # no completed QC review: a person, as before

    def test_gen2_conflict_goes_through_the_agent_path_first(self):
        self.assertEqual(self.kind("AGENT_REPORTED_CONFLICT", cfg2(), judged=False), "revisable")

    def test_a_conflict_kinded_evidence_contradiction_by_its_agent_is_major(self):
        msg = "[evidence_contradiction] UR07 + UR08 | E001,E002 | the interviews contradict each other"
        self.assertIsNone(self.kind("AGENT_REPORTED_CONFLICT", cfg2(), subject="need_structurer", message=msg))
        msg = "[interpretation_dispute] UR07 + UR08 | E001,E002 | read differently"
        self.assertEqual(self.kind("AGENT_REPORTED_CONFLICT", cfg2(), subject="need_structurer", message=msg), "revisable")

    def test_a_related_major_issue_keeps_flag_and_conflict_with_a_person(self):
        major = issue("SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT", subject="UR01")
        for c in ("NEED_NEEDS_REVIEW", "AGENT_REPORTED_CONFLICT"):
            self.assertIsNone(self.kind(c, cfg2(), others=[major]), c)
        # a conflict is related through the ids its text names, a flag through its subject / evidence
        self.assertIsNone(self.kind("AGENT_REPORTED_CONFLICT", cfg2(), subject="need_structurer",
                                    message="UR03 says X, UR01 says Y", others=[major]))
        self.assertEqual(self.kind("AGENT_REPORTED_CONFLICT", cfg2(), subject="need_structurer",
                                   message="UR03 says X, UR04 says Y", others=[major]), "revisable")
        ev = issue("SEMANTIC_QC_UNSUPPORTED_NEED", subject="UR09")
        ev["evidence_ids"] = ["E007"]
        self.assertIsNone(self.kind("EVIDENCE_NEEDS_HUMAN_REVIEW", cfg2(), subject="E007", others=[ev]))

    def test_an_unplaced_evidence_item_stays_with_a_person_while_a_core_or_cap_blocker_is_open(self):
        for blocker in ("R3_COUNT_CAP_EXCEEDED", "R3_COUNT_CAP_ESSENTIAL_LOST", "R3_CORE_UNDETERMINED", "R3_CORE_NEED_MISSING"):
            other = issue(blocker, "return", False, subject="UR09")
            self.assertIsNone(self.kind("EVIDENCE_NEEDS_HUMAN_REVIEW", cfg2(), subject="E007", others=[other]), blocker)
        self.assertEqual(self.kind("EVIDENCE_NEEDS_HUMAN_REVIEW", cfg2(), subject="E007"), "direct")

    def test_a_general_finding_or_another_flag_on_the_same_item_is_not_major(self):
        minor = issue("SEMANTIC_QC_COMPOUND_NEED", subject="UR01")
        self.assertEqual(self.kind("NEED_NEEDS_REVIEW", cfg2(), others=[minor]), "direct")

    def test_only_waivable_open_escalate_flags_qualify_and_abstain_never_does(self):
        self.assertIsNone(self.kind("NEED_NEEDS_REVIEW", cfg2(), waivable=False))
        self.assertIsNone(self.kind("NEED_NEEDS_REVIEW", cfg2(), severity="return"))
        self.assertIsNone(self.kind("NEED_ABSTAIN", cfg2()))
        self.assertIsNone(self.kind("SOC_ABSTAIN", cfg2(), waivable=False))
        self.assertIsNone(self.kind("EVIDENCE_OUT_OF_SCOPE", cfg2()))
        self.assertIsNone(self.kind("EVIDENCE_PSYCH_SIGNAL_NOT_CARRIED", cfg2()))

    def test_every_gen1_classification_is_unchanged_under_gen2(self):
        for c in ("COMPOUND_NEED", "DUPLICATE_MEANING", "SOLUTION_AS_NEED", "VAGUE_REQUIREMENT", "CLASSIFICATION_DOUBT"):
            self.assertEqual(self.kind(f"SEMANTIC_QC_{c}", cfg2()), "revisable", c)
        for c in ("SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT", "SEMANTIC_QC_UNSUPPORTED_NEED", "R3_UR_CLAIM_PARTIALLY_SUPPORTED",
                  "R3_CORE_NEED_MISSING", "SEMANTIC_QC_SAFEGUARD_INADEQUATE", "SEMANTIC_QC_RELATION_DOUBT"):
            self.assertIsNone(self.kind(c, cfg2()), c)


class ConfigScope(unittest.TestCase):
    def test_gen2_is_accepted_and_the_gen2_config_differs_only_by_the_key_and_the_label(self):
        validate_config(cfg2())
        a = json.loads((ROOT / "configs/r3_dev_b1_ac_20261215.json").read_text(encoding="utf-8"))
        b = json.loads((ROOT / "configs/r3_dev_b1_ac_gen2_20261215.json").read_text(encoding="utf-8"))
        self.assertEqual(b[g.CONFIG_KEY], g.RULE_ID_2)
        for k in sorted((set(a) | set(b)) - {"config_id", "description", g.CONFIG_KEY}):
            self.assertEqual(a.get(k), b.get(k), k)  # budgets, caps, weights, ratings: all identical
        self.assertFalse(b["frozen"])
        for k in ("r3_a_handover", "r3_a_last_valid_version", "r3_candidate_params"):
            self.assertNotIn(k, b)
        validate_config(b)

    def test_the_a_driver_still_never_reads_the_b1_routing_rule(self):
        for rel in ("smpf_mas/baseline.py", "smpf_mas/r3_a_handover.py"):
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn("r3_b1_general", text, rel)
            self.assertNotIn(g.CONFIG_KEY, text, rel)

    def test_the_gen2_rule_adds_no_budget_or_key(self):
        from smpf_mas import r3_audit
        self.assertEqual(r3_audit.params(cfg2()), r3_audit.params(V3()))
        self.assertEqual(set(cfg2()) - set(V3()), {g.CONFIG_KEY})


class Routing(t038.Routing):
    """Integration through the real B1 gate loop (scripted agents). Inherited 0.38.0 tests are skipped here."""
    test_without_the_key_a_general_finding_opens_a_persons_request = None
    test_with_the_key_a_persistent_general_finding_is_revised_then_carried_and_the_gate_goes_on = None
    test_an_evidence_fidelity_finding_still_opens_a_persons_request_and_the_general_one_is_not_listed = None
    test_the_evidence_finding_alone_is_the_same_with_and_without_the_key = None

    def open_request_codes(self, b1):
        reqs = b1.ctx.memory.view("human").get("human/requests") or {}
        opened = [r for r in reqs.values() if r.get("gate_id") == "G1" and r.get("status") == "open"]
        return opened, [{i["code"] for i in r["issues"] if i["resolution"] == "open"} for r in opened]

    def test_gen1_still_asks_a_person_about_an_agent_flag(self):
        b1, st, log = self.run_b1("g2_flag_gen1", cfg1(), needs_edit(status="needs_review"))
        self.assertEqual(st["status"], "awaiting_human", st)
        _, codes = self.open_request_codes(b1)
        self.assertIn("NEED_NEEDS_REVIEW", set().union(*codes))

    def test_gen2_judges_the_flag_by_the_qc_and_carries_it_when_nothing_major_is_open(self):
        b1, st, log = self.run_b1("g2_flag_gen2", cfg2(), needs_edit(status="needs_review"))
        self.assertNotEqual(st["status"], "awaiting_human", st)
        rep = self.g1_report(b1)
        carried = [i for i in rep["issues"] if i["resolution"] == "carried_forward"]
        self.assertEqual([i["code"] for i in carried], ["NEED_NEEDS_REVIEW"])
        routing = rep["summary"]["r3_b1_general_routing"]
        self.assertEqual((routing["rule"], routing["accepted_by_person"], routing["semantic_qc_judged_current_output"]),
                         (g.RULE_ID_2, False, True))
        self.assertEqual(routing["carried_reasons"][carried[0]["issue_id"]],
                         "judged by the independent QC, no related major issue")
        self.assertEqual(rep["decision"], "pass")
        self.assertEqual(b1.ctx.memory.view("human").get("human/decisions") or [], [])  # nobody decided anything
        self.assertIn("r3_b1_general_carry", self.kinds(log))

    def test_gen2_a_flag_next_to_a_major_issue_on_the_same_item_still_goes_to_a_person(self):
        b1, st, log = self.run_b1("g2_flag_major", cfg2(),
                                  needs_edit(status="needs_review", findings=["EVIDENCE_DOES_NOT_SUPPORT"]))
        self.assertEqual(st["status"], "awaiting_human", st)
        _, codes = self.open_request_codes(b1)
        codes = set().union(*codes)
        self.assertIn("NEED_NEEDS_REVIEW", codes)
        self.assertIn("SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT", codes)

    def test_gen2_a_flag_on_another_item_is_carried_while_the_major_issue_goes_to_a_person(self):
        b1, st, log = self.run_b1("g2_flag_other", cfg2(),
                                  needs_edit(status="needs_review", findings=["EVIDENCE_DOES_NOT_SUPPORT"],
                                             finding_subject="UR02"))
        self.assertEqual(st["status"], "awaiting_human", st)
        _, codes = self.open_request_codes(b1)
        codes = set().union(*codes)
        self.assertIn("SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT", codes)
        self.assertNotIn("NEED_NEEDS_REVIEW", codes)
        rep = self.g1_report(b1)
        self.assertIn("NEED_NEEDS_REVIEW", [i["code"] for i in rep["issues"] if i["resolution"] == "carried_forward"])

    def test_gen1_still_asks_a_person_about_a_reported_conflict(self):
        b1, st, log = self.run_b1("g2_conf_gen1", cfg1(), needs_edit(conflict=conflict_obj(["UR07", "UR08"])))
        self.assertEqual(st["status"], "awaiting_human", st)
        _, codes = self.open_request_codes(b1)
        self.assertIn("AGENT_REPORTED_CONFLICT", set().union(*codes))

    def test_gen2_a_reported_conflict_is_returned_first_then_carried_with_its_evidence(self):
        b1, st, log = self.run_b1("g2_conf_gen2", cfg2(), needs_edit(conflict=conflict_obj(["UR07", "UR08"])))
        self.assertNotEqual(st["status"], "awaiting_human", st)
        kinds = self.kinds(log)
        self.assertIn("r3_b1_general_return", kinds)  # the existing agent path first
        self.assertLess(kinds.index("r3_b1_general_return"), kinds.index("r3_b1_general_carry"))
        rep = self.g1_report(b1)
        carried = [i for i in rep["issues"] if i["resolution"] == "carried_forward"]
        self.assertEqual([i["code"] for i in carried], ["AGENT_REPORTED_CONFLICT"])
        self.assertIn("the two needs are read differently", carried[0]["message"])  # the positions stay in the record
        self.assertEqual(rep["decision"], "pass")
        rounds = [e for e in log if e.get("event_type") == "return_to_domain_agent" and e.get("gate_id") == "G1"]
        from smpf_mas import r3_audit
        self.assertLessEqual(len(rounds), r3_audit.params(cfg2())["budget_window_auto"])

    def test_gen2_a_conflict_the_agent_kinds_an_evidence_contradiction_goes_to_a_person(self):
        b1, st, log = self.run_b1("g2_conf_evc", cfg2(), needs_edit(conflict=conflict_obj(
            ["UR07", "UR08"], kind="evidence_contradiction", evidence_ids=("E001", "E002"))))
        self.assertEqual(st["status"], "awaiting_human", st)
        _, codes = self.open_request_codes(b1)
        self.assertIn("AGENT_REPORTED_CONFLICT", set().union(*codes))

    def test_gen2_a_conflict_on_the_same_item_as_a_major_issue_still_goes_to_a_person(self):
        b1, st, log = self.run_b1("g2_conf_major", cfg2(),
                                  needs_edit(conflict=conflict_obj(["UR01", "UR08"]), findings=["EVIDENCE_DOES_NOT_SUPPORT"]))
        self.assertEqual(st["status"], "awaiting_human", st)
        _, codes = self.open_request_codes(b1)
        codes = set().union(*codes)
        self.assertIn("AGENT_REPORTED_CONFLICT", codes)
        self.assertIn("SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT", codes)

    def test_gen2_without_findings_the_major_issue_alone_is_the_same_as_gen1(self):
        _, st1, log1 = self.run_b1("g2_maj_1", cfg1(), finding_edit(["EVIDENCE_DOES_NOT_SUPPORT"]))
        _, st2, log2 = self.run_b1("g2_maj_2", cfg2(), finding_edit(["EVIDENCE_DOES_NOT_SUPPORT"]))
        self.assertEqual((st1["status"], st2["status"]), ("awaiting_human", "awaiting_human"))
        self.assertEqual(self.kinds(log1), self.kinds(log2))


def mk(iid, code, severity="escalate", subject="UR01", *, waivable=True, evidence=("E001",), resolution="open",
       requires_input=None, message="m"):
    return {"issue_id": iid, "code": code, "severity": severity, "subject": subject, "message": message,
            "waivable": waivable, "requires_input": requires_input, "evidence_ids": list(evidence), "resolution": resolution}


def pkg_report(issues, summary=None):
    return {"gate_id": "G1", "attempt": 3, "decision": "escalate_to_human", "summary": summary or {},
            "numeric_thresholds": "not_calibrated", "issues": issues}


class DecisionBrief(unittest.TestCase):
    def group(self, issues, iid, **kw):
        pkg = dp.build_package(pkg_report(issues, kw.get("summary")), kw.get("qc", []), [], {})
        return next(x for x in pkg["groups"] if iid in x["issue_ids"]), pkg

    def test_a_group_of_flags_and_general_findings_suggests_recording_but_never_preselects(self):
        iss = [mk("f1", "NEED_NEEDS_REVIEW", subject="UR05", evidence=("E010",)),
               mk("f2", "SEMANTIC_QC_COMPOUND_NEED", subject="UR05", evidence=("E010", "E011"))]
        grp, pkg = self.group(iss, "f1")
        b = grp["brief"]
        self.assertEqual(sorted(grp["issue_ids"]), ["f1", "f2"])  # the same item flagged twice: one group
        self.assertEqual(b["items"]["urs"], ["UR05"])
        self.assertEqual(b["evidence_ids"], ["E010", "E011"])
        self.assertEqual({r["issue_id"]: r["raised_by"] for r in b["reasons"]},
                         {"f1": "domain agent (its own flag)", "f2": "quality_checker (independent semantic QC)"})
        s = b["suggested_decision"]
        self.assertEqual((s["option_id"], s["binding"], s["preselected"]), ("keep_and_record", False, False))
        self.assertIn("raw_judgements_kept", b)
        for m in grp["members"]:
            self.assertEqual(m["code"], next(i["code"] for i in iss if i["issue_id"] == m["issue_id"]))  # raw judgement kept

    def test_a_group_with_an_evidence_fidelity_issue_suggests_revision_never_accept(self):
        iss = [mk("f1", "NEED_NEEDS_REVIEW", subject="UR02"),
               mk("m1", "SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT", subject="UR02")]
        grp, _ = self.group(iss, "m1")
        s = grp["brief"]["suggested_decision"]
        self.assertEqual(s["option_id"], "revise")
        self.assertFalse(s["preselected"])

    def test_a_non_waivable_issue_is_never_suggested_for_acceptance(self):
        iss = [mk("n1", "R3_UR_CLAIM_PARTIALLY_SUPPORTED", "return", "UR02", waivable=False)]
        pkg = dp.build_package(pkg_report(iss), [], [], {})
        for grp in pkg["groups"]:
            if grp.get("brief"):
                self.assertNotEqual(grp["brief"]["suggested_decision"]["option_id"], "keep_and_record")

    def test_the_brief_lists_what_the_agents_already_did_and_related_carried_items(self):
        iss = [mk("m1", "SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT", subject="UR02"),
               mk("c1", "SEMANTIC_QC_COMPOUND_NEED", subject="UR02", resolution="carried_forward")]
        summary = {"r3_b1_general_routing": {"returned": ["x"], "budget": {"window_auto": 2}, "stop_reasons": ["budget"]}}
        qc = [{"gate_id": "G1", "status": "completed", "review_run": 2}]
        grp, _ = self.group(iss, "m1", summary=summary, qc=qc)
        h = grp["brief"]["agent_handling"]
        self.assertEqual(h["semantic_qc_reviews_completed"], 1)
        self.assertEqual([c["issue_id"] for c in h["related_carried_forward"]], ["c1"])
        self.assertEqual(h["returned_to_domain_agent"], ["x"])
        self.assertEqual(h["gate_attempt"], 3)

    def test_a_reported_conflict_is_grouped_with_the_items_its_header_names(self):
        msg = "[interpretation_dispute] UR05 + UR06 | E010,E012 | the two users read the same remark differently"
        iss = [mk("k1", "AGENT_REPORTED_CONFLICT", subject="need_structurer", evidence=(), message=msg),
               mk("f1", "NEED_NEEDS_REVIEW", subject="UR05", evidence=("E010",))]
        grp, _ = self.group(iss, "k1")
        self.assertEqual(sorted(grp["issue_ids"]), ["f1", "k1"])  # one item flagged by two agents: shown once
        self.assertEqual(grp["brief"]["items"]["urs"], ["UR05", "UR06"])
        self.assertEqual(grp["brief"]["suggested_decision"]["option_id"], "keep_and_record")
        kinds = {r["issue_id"]: r["raised_by"] for r in grp["brief"]["reasons"]}
        self.assertEqual(kinds["k1"], "need_structurer (reported conflict)")

    def test_an_evidence_contradiction_conflict_is_never_suggested_for_recording(self):
        msg = "[evidence_contradiction] UR05 + UR06 | E010,E012 | the interviews contradict each other"
        grp, _ = self.group([mk("k1", "AGENT_REPORTED_CONFLICT", subject="need_structurer", evidence=(), message=msg)], "k1")
        self.assertEqual(grp["brief"]["suggested_decision"]["option_id"], "revise")

    def test_the_package_is_still_presentation_only_and_complete(self):
        iss = [mk("f1", "NEED_NEEDS_REVIEW", subject="UR05"), mk("m1", "SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT", subject="UR02"),
               mk("c1", "SEMANTIC_QC_COMPOUND_NEED", subject="UR09", resolution="carried_forward")]
        before = copy.deepcopy(pkg_report(iss))
        pkg = dp.build_package(copy.deepcopy(before), [], [], {})
        self.assertEqual(sorted(dp.package_issue_ids(pkg)), sorted(i["issue_id"] for i in iss))
        self.assertIn("no option is pre-selected", pkg["rules"])


if __name__ == "__main__":
    unittest.main()
