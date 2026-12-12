"""Engine after 0.29.2 (RD-R3-ENG-S2-01-20261204): the governed `revision_log` channel for B1's regeneration (ENG-S2-01), the P-4
clarification (a person-excluded target keeps its historical records, incl. counterevidence) and the opt-in
`r3_revision_log: "RLOG1"` packet tag.

ENG-S2-01 (found by the S2 verification): the v3 rule text tells an agent to give a removed counterevidence's reason in the
`revision_log` for the checker to judge (P-4), but B1's stage-1 / stage-2 regeneration (`structure_needs`, `translate_qfd`
with `previous_output` + `revision_scope`) had no `revision_log` in its output contract, so the log was dropped and P-4's
"reason given, checker judges justified" path could not be reached (build16 B1: 0 of 7 regenerations carried one).

The channel (opt-in per run, like R-A1): config `r3_revision_log: "RLOG1"` with `r3_ruleset` v3 adds the packet tag
`+RLOG1` (a config without it keeps every packet, prompt and schema byte for byte - golden hashes below). Governed:
an entry is accepted only if it names a subject INSIDE the revision scope (allowed + dependent items), has a non-empty
reason, a field and a change type; anything else is kept in the log as REJECTED with the engine's reason (never
silently dropped, never counted by P-4). The agent can not set the engine's status. The entries live in the stage output
(append-only versions), in the execution log (`revision_log_recorded`) and are visible to the independent QC.

NATURE OF THE EVIDENCE: scripted engineering verification on the synthetic case SYN_A_SLEEP. Agent answers are scripted
(tests.r3_helpers.answer); B1's gate decisions are the scripted SYNTHETIC reviewer; the Step 5 / Step 10 values are CONTROLLED
SYNTHETIC test values in a SIMULATED_USER_CONSENSUS file. No live agent (a scripted agent is not a real agent), no human
review, no external service, no participant data.
"""
import hashlib
import json
import unittest

from smpf_mas import csi, r3_revlog
from smpf_mas.agents import backends as bk
from smpf_mas.agents.backends import ClaudeCodeTaskBackend
from smpf_mas.util import read_json

from tests.helpers import SYN, log_events, submit_output
from tests.r3_helpers import answer
from tests.test_r3_b3 import r3cfg
from tests.test_r3_eng_p3_01 import Plumbing, fill_values, relations_edit
from tests.test_r3_gov_v2_flows import v2edit

# prompt / schema fingerprints of engine 0.29.2 (bf22ff5) for configs WITHOUT r3_revision_log: they must not move
# 2026-12-12 (RD-R3-RATING-POLICY-20261212): the prompt-text fingerprints of translate_qfd and self_revise_requirements
# changed on purpose - the QFD SOP sentence on Step 5 now says independent rating mean instead of consensus. The schema
# fingerprints and every other task are unchanged.
GOLDEN = {
    "v1": {"rules": "v0.10.8+R-v0.10.10+R3+GOV1",
           "need_structurer/structure_needs": ["c13a1d71581b495e", "f8b810595f299854"],
           "qfd_translator/translate_qfd": ["bfc9750c4843fea3", "8f5dac8ecf558463"],
           "single_llm/self_revise_requirements": ["9f7e63fd31b6d49f", "8240cbd7897efc18"],
           "quality_checker/semantic_qc": ["0514cfa9b5147c5e", "57a360d6c6a62f09"]},
    "v2": {"rules": "v0.10.8+R-v0.10.10+R3+GOV1+GOV2",
           "need_structurer/structure_needs": ["468260c559b4c5a6", "ffba831abc1f8c2b"],
           "qfd_translator/translate_qfd": ["14b9ca0be86352b0", "449d315db2090237"],
           "single_llm/self_revise_requirements": ["f37c41269d2781ff", "052988f6bc2dc46e"],
           "quality_checker/semantic_qc": ["3aa105e92be7b212", "7d9098ea9a36e634"]},
    "v3": {"rules": "v0.10.8+R-v0.10.10+R3+GOV1+GOV2+GOV3",
           "need_structurer/structure_needs": ["f3b4d81e1366cc67", "ffba831abc1f8c2b"],
           "qfd_translator/translate_qfd": ["01191db18bd08057", "449d315db2090237"],
           "single_llm/self_revise_requirements": ["514c9ac7e56c4102", "052988f6bc2dc46e"],
           "quality_checker/semantic_qc": ["e94a1f4593b19c4a", "23337212170739da"]},
}


def h(x) -> str:
    return hashlib.sha256(x.encode()).hexdigest()[:16]


def fingerprint(agent, task, rules):
    text, _ = bk.compose_prompt(agent, task, rules)
    return [h(text), h(json.dumps(bk.llm_output_schema(task, rules), sort_keys=True))]


class ConfigAndPackets(unittest.TestCase):
    def test_without_the_key_every_packet_prompt_and_schema_is_byte_identical_to_0_29_2(self):
        for rs, gold in GOLDEN.items():
            with self.subTest(ruleset=rs):
                rules = csi.packet_rules(r3cfg(r3_ruleset=rs))
                self.assertEqual(rules, gold["rules"])
                for k, v in gold.items():
                    if k != "rules":
                        agent, task = k.split("/")
                        self.assertEqual(fingerprint(agent, task, rules), v, k)

    def test_the_key_adds_the_tag_only_in_a_v3_run(self):
        self.assertTrue(csi.packet_rules(r3cfg(r3_ruleset="v3", r3_revision_log="RLOG1")).endswith("+GOV3+RLOG1"))
        for rs in ("v1", "v2"):  # the rule text builds on v3: other rule sets ignore the key (packets unchanged)
            self.assertEqual(csi.packet_rules(r3cfg(r3_ruleset=rs, r3_revision_log="RLOG1")), GOLDEN[rs]["rules"])

    def test_the_channel_is_in_the_output_contract_of_both_regeneration_tasks_but_never_required(self):
        rules = csi.packet_rules(r3cfg(r3_ruleset="v3", r3_revision_log="RLOG1"))
        for task in ("structure_needs", "translate_qfd"):
            sch = bk.llm_output_schema(task, rules)
            self.assertIn("revision_log", sch["properties"], task)
            self.assertNotIn("revision_log", sch["required"], task)
            item = sch["properties"]["revision_log"]["items"]
            self.assertEqual(sorted(item["required"]), ["change_type", "field", "reason", "subject"])
            self.assertEqual(set(item["properties"]["change_type"]["enum"]), set(r3_revlog.CHANGE_TYPES))
        # A's own channel is untouched; the checker's contract is untouched
        self.assertEqual(fingerprint("single_llm", "self_revise_requirements", rules)[1],
                         GOLDEN["v3"]["single_llm/self_revise_requirements"][1])
        self.assertEqual(fingerprint("quality_checker", "semantic_qc", rules)[1],
                         GOLDEN["v3"]["quality_checker/semantic_qc"][1])

    def test_the_clarification_text_is_a_separate_section_appended_after_the_v3_text(self):
        rules = csi.packet_rules(r3cfg(r3_ruleset="v3", r3_revision_log="RLOG1"))
        base, _ = bk.compose_prompt("qfd_translator", "translate_qfd", GOLDEN["v3"]["rules"])
        text, label = bk.compose_prompt("qfd_translator", "translate_qfd", rules)
        self.assertIn("rlog1", label)
        self.assertIn("excluded_targets", text)
        self.assertIn("revision_log", text)
        self.assertNotEqual(h(text), h(base))
        # nothing of the v3 text changed: the old text is a prefix-equal part of the new one
        self.assertIn(base.split("# R3 candidate rules v3")[1][:400], text)


class Vetting(unittest.TestCase):
    SCOPE = {"allowed_items": ["DR03"], "dependent_items": ["COV:UR01"]}
    ENV = {"requirements": [{"requirement_id": "DR01"}, {"requirement_id": "DR02"}, {"requirement_id": "DR03"}]}

    def entry(self, **kw):
        e = {"subject": "DR03", "field": "evidence_links", "change_type": "removed", "reason": "E001 never opposed DR03"}
        e.update(kw)
        return e

    def vet(self, entries, scope="default"):
        return r3_revlog.vet(entries, "stage2", self.ENV, self.SCOPE if scope == "default" else scope)

    def test_an_entry_inside_the_scope_with_a_reason_is_accepted(self):
        out = self.vet([self.entry()])
        self.assertEqual([x["engine_status"] for x in out], ["accepted"])

    def test_negatives_are_kept_as_rejected_with_the_engines_reason(self):
        cases = {
            "empty reason": self.entry(reason="   "),
            "missing reason": {k: v for k, v in self.entry().items() if k != "reason"},
            "reason not a string": self.entry(reason=7),
            "unknown change type": self.entry(change_type="vanished"),
            "missing field": self.entry(field=""),
            "subject outside the scope": self.entry(subject="DR01"),
            "subject that is no item of this output": self.entry(subject="DR99"),
            "subject not a string": self.entry(subject=None),
        }
        for name, e in cases.items():
            with self.subTest(name):
                out = self.vet([e])
                self.assertEqual(out[0]["engine_status"], "rejected", out)
                self.assertTrue(out[0]["engine_reason"])
        out = self.vet(["just a string", 3])
        self.assertEqual([x["engine_status"] for x in out], ["rejected", "rejected"])

    def test_an_entry_about_a_person_excluded_target_is_never_accepted(self):
        out = r3_revlog.vet([self.entry(subject="DR03")], "stage2", self.ENV, self.SCOPE, excluded={"DR03"})
        self.assertEqual(out[0]["engine_status"], "rejected")
        self.assertIn("excluded by a person", out[0]["engine_reason"])
        # a pair that has an excluded side is the excluded target's record too
        out = r3_revlog.vet([self.entry(subject="DR02~DR03")], "stage2", self.ENV,
                            {"allowed_items": ["DR02", "DR03", "PAIR:DR02~DR03"], "dependent_items": []},
                            excluded={"DR03"})
        self.assertEqual(out[0]["engine_status"], "rejected")
        self.assertEqual(r3_revlog.vet([self.entry()], "stage2", self.ENV, self.SCOPE, excluded={"DR01"})[0][
            "engine_status"], "accepted")

    def test_the_agent_cannot_set_the_engines_status(self):
        out = self.vet([self.entry(subject="DR01", engine_status="accepted", engine_reason="fine")])
        self.assertEqual(out[0]["engine_status"], "rejected")
        self.assertNotEqual(out[0]["engine_reason"], "fine")

    def test_no_scope_means_nothing_is_a_revision(self):
        self.assertEqual([x["engine_status"] for x in self.vet([self.entry()], scope=None)], ["rejected"])

    def test_whole_output_scope_accepts_any_item_of_the_output_only(self):
        s = {"allowed_items": "ALL", "dependent_items": []}
        self.assertEqual(self.vet([self.entry(subject="DR01")], scope=s)[0]["engine_status"], "accepted")
        self.assertEqual(self.vet([self.entry(subject="DR99")], scope=s)[0]["engine_status"], "rejected")

    def test_p4_counts_only_accepted_entries(self):
        from smpf_mas import r3_v3
        env = {"revision_log": self.vet([self.entry(), self.entry(subject="DR01", reason="E001 is irrelevant to DR01")])}
        self.assertEqual([x["subject"] for x in r3_v3.revision_log(env)], ["DR03"])
        # A's own self-revision entries (no engine_status) keep counting, unchanged
        env = {"revision_log": [{"issue_key": "k", "applied": True, "note": "DR03: E001 removed because x"}]}
        self.assertEqual(len(r3_v3.revision_log(env)), 1)


    def test_stage_one_subjects_are_urs_and_follow_the_same_scope_rule(self):
        env = {"needs": [{"need_id": "UR01"}, {"need_id": "UR02"}]}
        scope = {"allowed_items": ["UR02"], "dependent_items": []}
        out = r3_revlog.vet([self.entry(subject="UR02", field="evidence_links"), self.entry(subject="UR01"),
                             self.entry(subject="DR01")], "stage1", env, scope)
        self.assertEqual([x["engine_status"] for x in out], ["accepted", "rejected", "rejected"])

    def test_a_version_whose_removal_the_checker_judged_not_justified_is_no_validated_baseline(self):
        from smpf_mas import r3_v3

        def rec(v, verdict=None):
            r = {"status": "completed", "subject_ref": {"key": "stage2/requirements", "version": v}}
            if verdict:
                r["r3_v2"] = {"assessments": {"counterevidence_removal_assessments": [{"verdict": verdict}]}}
            return r
        reviewed = r3_v3.qc_reviewed([rec(1, "not_justified"), rec(2, "justified"), rec(3)])
        self.assertFalse(reviewed("stage2/requirements", 1))  # the removal is still an open P-4 obligation
        self.assertTrue(reviewed("stage2/requirements", 2))
        self.assertTrue(reviewed("stage2/requirements", 3))  # every record that predates the channel is unchanged


def counter_reason(rid, e, why):
    return {"subject": rid, "field": "evidence_links", "change_type": "removed",
            "reason": f"{e} removed from the counterevidence of {rid} because {why}"}


class Flow(Plumbing):
    """B1, v3, G2: the S2 situation (an exclusion of DR01, a revision of DR02 in which the scripted translator drops a
    counterevidence), now with and without the channel. In SYN_A_SLEEP the three DRs share URs, so each is a DEPENDENT item of
    a revision of another: a log entry about it is inside the scope (the scope arithmetic itself is tested in `Vetting`)."""
    COUNTER = {"DR01": "E003", "DR03": "E001"}

    def edit_factory(self, st):
        base = v2edit()

        def edit(task, out):
            base(task, out)
            if task == "translate_qfd":
                st["n"] += 1
                for rid, e in self.COUNTER.items():
                    if rid in {x["requirement_id"] for x in out["dr_details"]}:
                        out["evidence_links"].append({"target_id": rid, "evidence_id": e, "role": "counterevidence",
                                                      "rationale": "scripted: this excerpt qualifies the DR"})
                        next(x for x in out["dr_details"] if x["requirement_id"] == rid)["r3_justification"][
                            "counterevidence_ids"] = [e]
                if st["n"] >= 2 and st["drop"]:
                    rid = st["drop"]
                    e = self.COUNTER[rid]
                    out["evidence_links"] = [x for x in out["evidence_links"]
                                             if not (x["target_id"] == rid and x["evidence_id"] == e)]
                    next(x for x in out["dr_details"] if x["requirement_id"] == rid)["r3_justification"][
                        "counterevidence_ids"] = []
                    v = st["log"]
                    if v == "reason":
                        out["revision_log"] = [counter_reason(rid, e, "it never opposed " + rid)]
                    elif v == "empty_reason":
                        out["revision_log"] = [dict(counter_reason(rid, e, "x"), reason="  ")]
                    elif v == "bad_subject":
                        out["revision_log"] = [dict(counter_reason(rid, e, "x"), subject="DR99")]
                    elif v == "not_a_list":
                        out["revision_log"] = "removed it"
            if task == "semantic_qc" and out["gate_id"] == "G2":
                for subj in st["qc"]:
                    out["findings"].append({"subject": subj, "code": "OTHER", "message": "scripted finding",
                                            "evidence_ids": []})
                    for c in out["checklist_results"]:
                        if c["item_id"] == subj:
                            c["verdict"] = "finding"
                for a in ((out.get("r3_v2_assessments") or {}).get("counterevidence_removal_assessments") or []):
                    a["verdict"] = st["verdict"]
                    st["judged"] = st.get("judged", 0) + 1
        return edit

    def decide(self, run, **kw):
        req = run.requests()[0]
        return run.submit_decision({"request_id": req["request_id"], "reviewer_id": "synthetic-script",
                                    "reviewer_role": "synthetic_test_reviewer", "channel": "synthetic_script",
                                    "rationale": "synthetic RLOG1 step", **kw})

    def pump(self, run, folder, edit, rounds=30):
        out = None
        for _ in range(rounds):
            out = run.advance()
            if out["status"] != "awaiting_agent":
                return out
            for t in out["pending_tasks"]:
                pk = read_json(t["packet_path"])
                submit_output(pk, json.dumps(answer(folder, pk, edit=edit), ensure_ascii=False), encoding="utf-8")
        return run.state()

    def settle(self, run, folder, edit, stt):
        for _ in range(12):
            if stt["status"] == "waiting_user_rating":
                fill_values(run, {"DR01": 4, "DR02": 5, "DR03": 3})
                stt = self.pump(run, folder, edit)
            elif stt["status"] == "awaiting_human" and run.requests()[0]["gate_id"] == "G1":
                req = run.requests()[0]
                self.decide(run, decision="accept", issue_ids=[i["issue_id"] for i in req["issues"] if i["waivable"]])
                stt = self.pump(run, folder, edit)
            else:
                break
        return stt

    def run_scenario(self, label, drop, log, flag, verdict="justified", exclude=True):
        """(Exclude DR01 at G2,) revise DR02: the scripted translator drops the counterevidence of `drop` in the
        regeneration and writes a revision_log of kind `log`; the scripted checker judges every removal `verdict`."""
        folder = self.variant(SYN[0], f"rlog_{label}", relations_edit(None))
        st = {"n": 0, "qc": ["DR01", "DR02"], "drop": drop, "log": log, "verdict": verdict}
        edit = self.edit_factory(st)
        cfg = r3cfg(r3_ruleset="v3", **({"r3_revision_log": "RLOG1"} if flag else {}))
        case, run = self.mas(folder, config=cfg, backend=ClaudeCodeTaskBackend())
        stt = self.settle(run, folder, edit, self.pump(run, folder, edit))
        self.assertEqual(stt["status"], "awaiting_human", stt)
        if exclude:
            self.decide(run, decision="explicitly_not_evaluate", subjects=["DR01"])
            st["qc"] = ["DR02"]
            stt = self.settle(run, folder, edit, self.pump(run, folder, edit))
            self.assertEqual(stt["status"], "awaiting_human", stt)
        req = run.requests()[0]
        ids = [i["issue_id"] for i in req["issues"] if i["code"] == "SEMANTIC_QC_OTHER" and i["subject"] == "DR02"]
        self.decide(run, decision="request_revision", issue_ids=ids, target_stage="stage2")
        stt = self.settle(run, folder, edit, self.pump(run, folder, edit))
        return run, stt, st

    @staticmethod
    def p4(run):
        rep = run.ctx.memory.view("human").get("gate/G2/report") or {}
        return [(i["subject"], i["resolution"], i["message"]) for i in rep.get("issues") or []
                if i["code"] == "R3_COUNTEREVIDENCE_REMOVED"]

    def open_p4(self, run, subject):
        return [p for p in self.p4(run) if p[0] == subject and p[1] == "open"]

    def stage2(self, run):
        return run.ctx.memory.view("human").get("stage2/requirements") or {}

    # ------------------------------------------------------------------ with the channel
    def test_an_accepted_reason_reaches_the_checker_and_a_justified_verdict_clears_p4(self):
        run, stt, st = self.run_scenario("accepted", "DR03", "reason", True)
        env = self.stage2(run)
        mine = [x for x in env.get("revision_log") or [] if x.get("subject") == "DR03"]
        self.assertTrue(mine, env.get("revision_log"))
        self.assertEqual(mine[0]["engine_status"], "accepted")
        self.assertGreaterEqual(st.get("judged", 0), 1)  # the checker was asked although the check would have returned it
        self.assertEqual(self.open_p4(run, "DR03"), [], self.p4(run))
        self.assertTrue(run.ctx.log.verify()[0])
        run.close()

    def test_the_checker_still_decides_a_not_justified_verdict_keeps_p4_open(self):
        run, stt, st = self.run_scenario("not_justified", "DR03", "reason", True, verdict="not_justified")
        self.assertGreaterEqual(st.get("judged", 0), 1)
        left = self.open_p4(run, "DR03")
        self.assertTrue(left, self.p4(run))
        self.assertIn("judged not justified", left[0][2])
        self.assertEqual(stt["status"], "awaiting_human")
        run.close()

    def test_an_excluded_drs_counterevidence_must_be_restored_no_reason_and_no_verdict_clears_p4(self):
        # P-4's historical requirement for a person-excluded DR is preserved: an entry about DR01 is rejected (history is
        # restored, never explained), so even a checker that would say 'justified' is never asked and P-4 stays open
        run, stt, st = self.run_scenario("excluded", "DR01", "reason", True, verdict="justified")
        ent = [x for x in self.stage2(run).get("revision_log") or [] if x.get("subject") == "DR01"]
        self.assertTrue(ent)
        self.assertEqual({x["engine_status"] for x in ent}, {"rejected"}, ent)
        self.assertIn("excluded by a person", ent[0]["engine_reason"])
        left = self.open_p4(run, "DR01")
        self.assertTrue(left, self.p4(run))
        self.assertIn("no reason in the revision log", left[0][2])
        self.assertEqual(st.get("judged", 0), 0)
        self.assertEqual(stt["status"], "awaiting_human")
        run.close()

    def test_rejected_entries_never_count_and_p4_keeps_reporting_a_missing_reason(self):
        for kind in ("empty_reason", "bad_subject"):
            with self.subTest(kind):
                run, stt, st = self.run_scenario(f"rej_{kind}", "DR03", kind, True)
                log = [x for x in self.stage2(run).get("revision_log") or []]
                self.assertTrue(log)
                self.assertEqual({x["engine_status"] for x in log}, {"rejected"}, log)
                self.assertTrue(all(x.get("engine_reason") for x in log))
                left = self.open_p4(run, "DR03")
                self.assertTrue(left)
                self.assertIn("no reason in the revision log", left[0][2])
                self.assertEqual(st.get("judged", 0), 0)  # nothing to judge: the checker is not spent on it
                run.close()

    def test_a_log_that_is_not_a_list_is_a_format_error_not_a_crash(self):
        run, stt, st = self.run_scenario("not_a_list", "DR03", "not_a_list", True)
        self.assertIn("revision_log must be an array", " ".join(self.stage2(run).get("format_errors") or []))
        run.close()

    def test_the_entries_are_in_the_execution_log_and_visible_to_the_independent_qc(self):
        run, stt, st = self.run_scenario("visible", "DR03", "reason", True)
        ev = log_events(run, "revision_log_recorded")
        self.assertTrue(ev)
        d = ev[-1].get("details") or {}
        self.assertEqual(d["stage"], "stage2")
        self.assertGreaterEqual(d["accepted"], 1)
        self.assertTrue(all(set(x) >= {"subject", "field", "change_type", "reason", "engine_status"}
                            for x in d["entries"]))
        # the checker's packet for that version carries the entries (and the engine's status of each)
        seen = []
        for p in sorted((run.run_dir / "agent_tasks").glob("*/task.json")):
            pk = read_json(p)
            if pk.get("task") == "semantic_qc" and (pk.get("inputs") or {}).get("gate_id") == "G2":
                so = (pk["inputs"].get("stage_output") or {})
                seen += [x for x in so.get("revision_log") or [] if isinstance(x, dict)]
        self.assertTrue(any(x.get("engine_status") == "accepted" for x in seen), seen)
        # append-only: the logged version is a later version; version 1 (the first translation) has no log and is unchanged
        ref = ev[-1]["details"]["output_ref"]
        self.assertTrue(ref.startswith("stage2/requirements@v"), ref)
        self.assertGreaterEqual(int(ref.rsplit("@v", 1)[1]), 2)
        first = run.ctx.memory.view("human").get("stage2/requirements", 1)
        self.assertEqual(first.get("revision_log") or [], [])
        self.assertTrue(run.ctx.log.verify()[0])
        run.close()

    def test_the_regeneration_packet_tells_the_agent_which_targets_a_person_excluded(self):
        run, stt, st = self.run_scenario("packet", "DR03", "reason", True)
        packets = [read_json(p) for p in sorted((run.run_dir / "agent_tasks").glob("*/task.json"),
                                                key=lambda x: x.stat().st_mtime_ns)]
        qfd = [p for p in packets if p.get("task") == "translate_qfd" and (p.get("inputs") or {}).get("revision_scope")]
        self.assertTrue(qfd)
        ex = qfd[-1]["inputs"].get("excluded_targets")
        self.assertEqual((ex or {}).get("targets"), ["DR01"], ex)
        self.assertIn("exactly", json.dumps(ex))
        self.assertIn("revision_log", qfd[-1].get("output_schema", {}).get("properties", {}))
        self.assertNotIn("revision_log", qfd[-1]["inputs"]["previous_output"])  # a revision logs only itself
        run.close()

    def test_no_exclusion_no_excluded_targets_field(self):
        run, stt, st = self.run_scenario("noexcl", "DR03", "reason", True, exclude=False)
        for p in (read_json(q) for q in (run.run_dir / "agent_tasks").glob("*/task.json")):
            self.assertNotIn("excluded_targets", p.get("inputs") or {})
        run.close()

    # ------------------------------------------------------------------ without the channel (every old config)
    def test_without_the_key_the_log_is_still_dropped_the_checker_is_not_asked_and_no_field_appears(self):
        run, stt, st = self.run_scenario("off", "DR03", "reason", False)
        self.assertEqual(self.stage2(run).get("revision_log") or [], [])
        left = self.open_p4(run, "DR03")
        self.assertTrue(left)
        self.assertIn("no reason in the revision log", left[0][2])
        self.assertEqual(st.get("judged", 0), 0)
        for p in (read_json(q) for q in (run.run_dir / "agent_tasks").glob("*/task.json")):
            self.assertNotIn("excluded_targets", p.get("inputs") or {})
            if p.get("task") in ("translate_qfd", "structure_needs"):
                self.assertNotIn("revision_log", (p.get("output_schema") or {}).get("properties", {}))
        self.assertEqual(log_events(run, "revision_log_recorded"), [])
        run.close()


if __name__ == "__main__":
    unittest.main()
