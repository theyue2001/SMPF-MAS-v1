"""Engine 0.3.2: targeted G1 human adjudication (05/02 steps 4–5).

A person decides individual disputed URs and conflicts; only the need structurer
applies those decisions (no full Stage 1 regeneration, no replicates, context
analysis untouched); the quality checker verifies fidelity deterministically and
G1 is checked again. Undecided disputes block; nothing is waived silently."""
import copy
import json
from pathlib import Path

from smpf_mas import adjudication
from smpf_mas.agents.backends import ClaudeCodeTaskBackend
from smpf_mas.util import read_json
from smpf_mas.views import approved_needs, current_approval
from smpf_mas.workflow import DecisionError

from tests.helpers import SYN, TmpCase, decide, log_events
from tests.test_phase3_claude_code import Driver, fixture_answer

CONFLICT = {"kind": "evidence_contradiction", "description": "E001 and E002 point in opposite directions",
            "evidence_ids": ["E001", "E002"], "subjects": ["UR01", "UR02"]}


def apply_decisions(packet: dict) -> dict:
    """A faithful need structurer: previous output + exactly the human decisions."""
    prev = copy.deepcopy(packet["inputs"]["previous_output"])
    dec = {d["need_id"]: d for d in packet["inputs"]["human_adjudication"]["needs"]}
    out, log = [], []
    for n in prev["needs"]:
        d = dec.get(n["need_id"])
        if d is None or d["action"] == "exclude":
            out.append(n)
            continue
        log.append({"need_id": n["need_id"], "applied": True, "note": d["action"]})
        if d["action"] == "keep":
            out.append(dict(n, status="proposed"))
        elif d["action"] == "revise":
            m = dict(n, status="proposed")
            for f in ("text", "experience_level", "design_category", "secondary_levels", "secondary_categories"):
                if f in d:
                    m[f] = d[f]
            if d.get("correct_note"):
                m["ambiguity_note"] = "corrected: " + d["correct_note"]
            m["evidence_ids"] = sorted((set(n["evidence_ids"]) - set(d.get("remove_evidence_ids") or []))
                                       | set(d.get("add_evidence_ids") or []))
            out.append(m)
        elif d["action"] == "split":
            for k, p in enumerate(d["split_into"], 1):
                out.append({"need_id": p.get("need_id") or f"{n['need_id']}{'ab'[k - 1]}", "case_id": n["case_id"],
                            "text": p["text"], "experience_level": p["experience_level"],
                            "design_category": p["design_category"], "evidence_ids": p["evidence_ids"],
                            "secondary_levels": p.get("secondary_levels") or [],
                            "secondary_categories": p.get("secondary_categories") or [],
                            "importance": None, "status": "proposed", "ambiguity_note": "split by human decision"})
    return {"case_id": packet["case_id"], "needs": out, "uncertainties": [], "conflicts": prev["conflicts"],
            "status": "proposed", "dedup_review": {"performed": True, "merges": [], "splits": [], "note": None},
            "classification_review": [], "revision_log": log}


class AdjDriver(Driver):
    """Disputed proposal: UR02 needs_review plus one reported conflict."""
    tamper = False

    def answer_pending(self, pending):
        for t in pending:
            pk = read_json(t["packet_path"])
            self.packets.append(pk)
            if pk["task"] == "revise_needs":
                ans = apply_decisions(pk)
                if self.tamper:
                    self.tamper = False
                    ans["needs"][0]["text"] = "silently reworded"  # UR01 had no human decision
            else:
                ans = fixture_answer(self.folder, pk, self.findings)
                if pk["task"] == "structure_needs":
                    ans["needs"][1]["status"] = "needs_review"
                    ans["conflicts"] = [CONFLICT]
            Path(pk["output_path"]).write_text(json.dumps(ans, ensure_ascii=False), encoding="utf-8")


class TestG1Adjudication(TmpCase):
    def _to_g1(self, tamper=False, config=None):
        case, run = self.mas(SYN[0], config=config or {}, backend=ClaudeCodeTaskBackend())
        drv = AdjDriver(SYN[0])
        drv.tamper = tamper
        st = run.advance()
        while st["status"] == "awaiting_agent":
            drv.answer_pending(st["pending_tasks"])
            st = run.advance()
        self.assertEqual(st["status"], "awaiting_human")
        return case, run, drv

    def _targeted(self, run):
        decide(run, "request_revision", payload={"revision_scope": "targeted"}, target_stage="stage1",
               rationale="adjudicate individually")
        req = run.requests()[0]
        self.assertEqual((req["kind"], req["allowed_decisions"]), ("adjudication", ["pause", "provide_input", "request_revision"]))
        return req

    def _adj(self, req, **over):
        conflict = next(i for i in req["issues"] if i["code"] == "AGENT_REPORTED_CONFLICT")
        a = {"needs": [{"need_id": "UR02", "action": "revise", "design_category": "use", "rationale": "control flow"}],
             "conflicts": [{"issue_id": conflict["issue_id"], "resolution": "participant_difference",
                            "rationale": "two participants, keep both"}]}
        a.update(over)
        return {"g1_adjudication": a}

    def test_request_revision_targeted_opens_adjudication_without_rerun(self):
        case, run, drv = self._to_g1()
        n_packets = len(drv.packets)
        req = self._targeted(run)
        self.assertEqual(run.state()["phase"], "G1")
        self.assertEqual(len(drv.packets), n_packets)  # nothing regenerated
        self.assertTrue(log_events(run, "adjudication_requested"))
        self.assertEqual(req["base_ref"]["key"], "stage1/needs")

    def test_undecided_disputes_and_invented_evidence_are_refused(self):
        case, run, drv = self._to_g1()
        req = self._targeted(run)
        with self.assertRaises(DecisionError) as cm:  # conflict left undecided
            decide(run, "provide_input", payload=self._adj(req, conflicts=[]))
        self.assertIn("no human decision for", str(cm.exception))
        with self.assertRaises(DecisionError):  # UR02 left undecided
            decide(run, "provide_input", payload=self._adj(req, needs=[]))
        bad = self._adj(req, needs=[{"need_id": "UR02", "action": "revise", "add_evidence_ids": ["E999"],
                                     "rationale": "x"}])
        with self.assertRaises(DecisionError):
            decide(run, "provide_input", payload=bad)
        bad = self._adj(req, needs=[{"need_id": "UR02", "action": "revise", "design_category": "use", "rationale": ""}])
        with self.assertRaises(DecisionError):  # every decision needs a rationale
            decide(run, "provide_input", payload=bad)
        self.assertIsNone(run.ctx.memory.get("human", case.case_id, "human/G1/adjudication"))

    def test_targeted_revision_applies_only_decisions_and_revalidates_g1(self):
        case, run, drv = self._to_g1()
        v = run.ctx.memory.view("human")
        base_version = run.ctx.memory.latest_version("human", "stage1/needs")
        req = self._targeted(run)
        decide(run, "provide_input", payload=self._adj(req))
        st = run.advance()
        self.assertEqual(st["status"], "awaiting_agent")
        self.assertEqual([t["task_id"].split("__")[1] for t in st["pending_tasks"]], ["revise_needs"])
        pk = read_json(st["pending_tasks"][0]["packet_path"])
        self.assertEqual(pk["subagent"], "smpf-need-structurer")
        self.assertEqual({e["evidence_id"] for e in pk["inputs"]["evidence"]}, {"E002"})  # only what UR02 cites
        self.assertEqual(pk["inputs"]["human_adjudication"]["needs"][0]["need_id"], "UR02")
        drv.answer_pending(st["pending_tasks"])
        st = run.advance()
        self.assertNotEqual(st["phase"], "G1")  # G1 passed after the same-gate recheck
        rep = v.get("gate/G1/report")
        self.assertEqual(rep["attempt"], 2)
        codes = {i["code"]: i["resolution"] for i in rep["issues"]}
        self.assertEqual(codes.get("CONFLICT_ADJUDICATED"), "informational")
        self.assertNotIn("AGENT_REPORTED_CONFLICT", codes)
        ap = current_approval(v, "G1")
        self.assertEqual(ap["needs_ref"]["version"], base_version + 1)
        ur02 = next(n for n in approved_needs(v) if n["need_id"] == "UR02")
        self.assertEqual(ur02["design_category"], "use")
        base = v.get("stage1/needs", base_version)  # the agent's original proposal stays readable
        self.assertEqual(base["needs"][1]["design_category"], "function")
        self.assertEqual(len([p for p in drv.packets if p["task"] == "context_analysis"]), 1)
        for e in ("human_input_recorded", "targeted_revision_requested", "gate_revalidation"):
            self.assertTrue(log_events(run, e), e)
        self.assertTrue(run.ctx.log.verify()[0])

    def test_unrequested_change_is_returned_to_the_agent(self):
        case, run, drv = self._to_g1(tamper=True)
        req = self._targeted(run)
        decide(run, "provide_input", payload=self._adj(req))
        st = run.advance()
        drv.answer_pending(st["pending_tasks"])  # tampered answer
        st = run.advance()
        self.assertEqual(st["status"], "awaiting_agent")  # returned, targeted again
        self.assertEqual([t["task_id"].split("__")[1] for t in st["pending_tasks"]], ["revise_needs"])
        ret = log_events(run, "return_to_domain_agent")
        self.assertTrue(any("UNADJUDICATED_UR_CHANGED" in n for n in ret[-1]["details"]["notes"]))
        drv.answer_pending(st["pending_tasks"])  # faithful answer
        st = run.advance()
        self.assertIsNotNone(current_approval(run.ctx.memory.view("human"), "G1"))


def finish_qc(test, run, drv, st):
    """0.4.5 (RD-Q3-20261109): a clean change-impact review is followed by the complete
    full-scope review before the gate can pass; answer it and check that it ran."""
    while st["status"] == "awaiting_agent" and (
            {read_json(t["packet_path"])["task"] for t in st["pending_tasks"]} == {"semantic_qc"}):
        drv.answer_pending(st["pending_tasks"])
        st = run.advance()
    rec = run.ctx.memory.view("human").get("gate/G1/semantic_qc")
    test.assertEqual((rec["scope"], rec["coverage"]["complete"]), ("full", True))
    return st


class TestSemanticQCAfterAdjudication(TmpCase):
    """0.3.5: with semantic QC on, the re-check after a targeted revision must reach
    the quality checker (the identifier guard blocked engine request IDs before)."""

    def test_recheck_packet_passes_identifier_guard(self):
        from smpf_mas import evidence as ev
        t = TestG1Adjudication()
        t.runs, t.tmp = self.runs, self.tmp
        case, run, drv = t._to_g1(config={"semantic_qc": True})
        req = t._targeted(run)
        decide(run, "provide_input", payload=t._adj(req))
        st = run.advance()
        drv.answer_pending(st["pending_tasks"])  # revise_needs
        st = run.advance()
        self.assertEqual(st["status"], "awaiting_agent")
        pk = read_json(st["pending_tasks"][0]["packet_path"])
        self.assertEqual(pk["task"], "semantic_qc")
        self.assertNotIn("targeted_revision", pk["inputs"]["stage_output"])
        self.assertEqual(pk["inputs"]["human_adjudication"]["needs"][0]["need_id"], "UR02")
        self.assertEqual(ev.pii_flags(json.dumps(pk["inputs"], ensure_ascii=False)), [])
        drv.answer_pending(st["pending_tasks"])
        st = finish_qc(self, run, drv, run.advance())
        self.assertNotEqual(st["phase"], "G1")
        self.assertEqual(run.ctx.memory.view("human").get("gate/G1/semantic_qc")["status"], "completed")


class TestSemanticQCRetry(TmpCase):
    """0.3.5: a semantic QC that did not run (system fault) is performed again at the
    same gate; nothing is waived and other issues still need a person."""

    def _blocked_once(self):
        from unittest import mock
        from smpf_mas.agents import backends
        real, state = backends.guard_external_transfer, {"n": 0}

        def guard(task):
            if task.task == "semantic_qc" and state["n"] == 0:
                state["n"] += 1
                raise backends.ExternalTransferBlocked("simulated system fault")
            return real(task)
        return mock.patch.object(backends, "guard_external_transfer", guard)

    def test_retry_reperforms_qc_and_withdraws_request(self):
        case, run = self.mas(SYN[0], config={"semantic_qc": True}, backend=ClaudeCodeTaskBackend())
        drv = Driver(SYN[0])
        with self._blocked_once():
            st = run.advance()
            while st["status"] == "awaiting_agent":
                drv.answer_pending(st["pending_tasks"])
                st = run.advance()
        self.assertEqual((st["phase"], st["status"]), ("G1", "awaiting_human"))
        req = run.requests()[0]
        self.assertEqual({i["code"] for i in req["issues"]}, {"SEMANTIC_QC_NOT_PERFORMED"})
        with self.assertRaises(DecisionError):
            run.retry_semantic_qc(req["request_id"], "")
        run.retry_semantic_qc(req["request_id"], "engine fault fixed")
        st = run.advance()
        self.assertEqual([t["task_id"].split("__")[1] for t in st["pending_tasks"]], ["semantic_qc"])
        drv.answer_pending(st["pending_tasks"])
        st = run.advance()
        self.assertNotEqual(st["phase"], "G1")
        reqs = run.requests(only_open=False)
        self.assertEqual(next(r for r in reqs if r["request_id"] == req["request_id"])["status"], "withdrawn")
        self.assertEqual(len(run.ctx.memory.get("human", case.case_id, "human/decisions") or []), 0)  # nobody decided
        self.assertFalse(run.ctx.memory.view("human").get("workflow/waivers"))  # nothing waived
        self.assertTrue(log_events(run, "semantic_qc_retry"))
        self.assertTrue(run.ctx.log.verify()[0])

    def test_retry_refused_when_other_issues_are_open(self):
        t = TestG1Adjudication()
        t.runs, t.tmp = self.runs, self.tmp
        with self._blocked_once():
            case, run, drv = t._to_g1(config={"semantic_qc": True})
        req = run.requests()[0]
        self.assertIn("SEMANTIC_QC_NOT_PERFORMED", {i["code"] for i in req["issues"]})
        with self.assertRaises(DecisionError):
            run.retry_semantic_qc(req["request_id"], "x")


class TestRulingsAcrossRounds(TmpCase):
    """0.3.7: a conflict ruled in an earlier adjudication round stays a human ruling in a
    later G1 check (not a waiver), and the semantic QC sees every round's decisions."""

    def test_second_round_keeps_first_round_conflict_ruling(self):
        t = TestG1Adjudication()
        t.runs, t.tmp = self.runs, self.tmp
        case, run = self.mas(SYN[0], config={"semantic_qc": True}, backend=ClaudeCodeTaskBackend())
        drv = AdjDriver(SYN[0])
        drv.findings = {"G1": [{"subject": "UR02", "code": "CLASSIFICATION_DOUBT", "message": "doubt",
                                "evidence_ids": []}]}

        def settle():
            st = run.advance()
            while st["status"] == "awaiting_agent":
                drv.answer_pending(st["pending_tasks"])
                st = run.advance()
            return st

        settle()
        req = t._targeted(run)
        decide(run, "provide_input", payload=t._adj(req))  # round 1: UR02 + the conflict
        st = settle()
        self.assertEqual((st["phase"], st["status"]), ("G1", "awaiting_human"))  # QC doubts UR02 again
        open_codes = {i["code"] for i in run.requests()[0]["issues"] if i["resolution"] == "open"}
        self.assertEqual(open_codes, {"SEMANTIC_QC_CLASSIFICATION_DOUBT"})
        t._targeted(run)
        drv.findings = None
        decide(run, "provide_input", payload={"g1_adjudication": {"needs": [
            {"need_id": "UR02", "action": "keep", "rationale": "decided"}]}})  # round 2: no conflict ruling
        st = run.advance()
        drv.answer_pending(st["pending_tasks"])  # revise_needs
        st = run.advance()
        pk = read_json(st["pending_tasks"][0]["packet_path"])
        ha = pk["inputs"]["human_adjudication"]
        self.assertEqual([c["resolution"] for c in ha["conflicts"]], ["participant_difference"])
        self.assertEqual([e["need_id"] for e in ha["earlier_need_decisions"]], ["UR02"])
        drv.answer_pending(st["pending_tasks"])
        st = finish_qc(self, run, drv, run.advance())
        self.assertNotEqual(st["phase"], "G1")
        codes = {i["code"]: i["resolution"] for i in run.ctx.memory.view("human").get("gate/G1/report")["issues"]}
        self.assertEqual(codes.get("CONFLICT_ADJUDICATED"), "informational")
        self.assertNotIn("AGENT_REPORTED_CONFLICT", codes)


class TestPartialAdjudication(TmpCase):
    """0.3.3: decisions given over several messages are recorded as they come;
    nothing is applied until every open issue has a human decision."""

    def test_partial_records_keep_request_open_until_complete(self):
        t = TestG1Adjudication()
        t.runs, t.tmp = self.runs, self.tmp
        case, run, drv = t._to_g1()
        req = t._targeted(run)
        full = t._adj(req)["g1_adjudication"]
        n_packets = len(drv.packets)
        decide(run, "provide_input", payload={"g1_adjudication": {"conflicts": full["conflicts"]}, "partial": True})
        st = run.state()
        self.assertEqual((st["status"], st["phase"]), ("awaiting_human", "G1"))
        self.assertEqual(run.requests()[0]["request_id"], req["request_id"])  # still open
        merged, pending = run.adjudication_progress(req)
        self.assertEqual([i["subject"] for i in pending], ["UR02"])
        self.assertIsNone(run.ctx.memory.get("human", case.case_id, "human/G1/adjudication"))
        self.assertEqual(len(drv.packets), n_packets)  # no agent ran
        ev = [e for e in log_events(run, "human_input_recorded") if e["details"].get("partial")]
        self.assertEqual(ev[-1]["details"]["pending_issue_ids"], [pending[0]["issue_id"]])
        # a later partial decision on the same UR replaces the earlier one (both stay logged)
        decide(run, "provide_input", payload={"g1_adjudication": {"needs": [
            {"need_id": "UR02", "action": "keep", "rationale": "first thought"}]}, "partial": True})
        with self.assertRaises(DecisionError):  # final record must still be valid as a whole
            decide(run, "provide_input", payload={"g1_adjudication": {"needs": [
                {"need_id": "UR02", "action": "revise", "rationale": "no field"}]}})
        decide(run, "provide_input", payload={"g1_adjudication": {"needs": full["needs"]}})  # final, merged
        adj = run.ctx.memory.get("human", case.case_id, "human/G1/adjudication")["adjudication"]
        self.assertEqual(adj["needs"][0]["action"], "revise")  # the final decision replaced the partial 'keep'
        self.assertEqual(len(adj["conflicts"]), 1)  # carried over from the first partial record
        st = run.advance()
        self.assertEqual([x["task_id"].split("__")[1] for x in st["pending_tasks"]], ["revise_needs"])
        self.assertTrue(run.ctx.log.verify()[0])


class TestFidelityAndReport(TmpCase):
    BASE = {"needs": [
        {"need_id": "UR01", "text": "a", "experience_level": "behavioral", "design_category": "use",
         "evidence_ids": ["E1", "E2"], "status": "needs_review"},
        {"need_id": "UR02", "text": "b", "experience_level": "reflective", "design_category": "emotion",
         "evidence_ids": ["E3"], "status": "proposed"}]}

    def test_split_and_keep(self):
        adj = {"needs": [{"need_id": "UR01", "action": "split", "rationale": "r", "split_into": [
            {"text": "a1", "evidence_ids": ["E1"], "experience_level": "behavioral", "design_category": "use"},
            {"text": "a2", "evidence_ids": ["E2"], "experience_level": "reflective", "design_category": "function"}]}]}
        good = {"needs": [self.BASE["needs"][1],
                          {"need_id": "UR03", "text": "a1", "experience_level": "behavioral", "design_category": "use",
                           "evidence_ids": ["E1"]},
                          {"need_id": "UR04", "text": "a2", "experience_level": "reflective",
                           "design_category": "function", "evidence_ids": ["E2"]}]}
        self.assertEqual(adjudication.check_fidelity(self.BASE, good, adj), [])
        bad = copy.deepcopy(good)
        bad["needs"][2]["evidence_ids"] = ["E2", "E3"]  # evidence not decided by the person
        bad["needs"][0]["design_category"] = "use"  # undecided UR changed
        codes = sorted(c for c, _, _ in adjudication.check_fidelity(self.BASE, bad, adj))
        self.assertEqual(codes, ["ADJUDICATION_NOT_APPLIED", "UNADJUDICATED_UR_ADDED", "UNADJUDICATED_UR_CHANGED"])

    def test_split_part_secondary_tags_are_checked(self):
        adj = {"needs": [{"need_id": "UR01", "action": "split", "rationale": "r", "split_into": [
            {"need_id": "UR01", "text": "a1", "evidence_ids": ["E1"], "experience_level": "behavioral",
             "design_category": "use", "secondary_categories": ["function"]},
            {"need_id": "UR03", "text": "a2", "evidence_ids": ["E2"], "experience_level": "behavioral",
             "design_category": "use"}]}]}
        good = {"needs": [self.BASE["needs"][1],
                          {"need_id": "UR01", "text": "a1", "experience_level": "behavioral", "design_category": "use",
                           "secondary_categories": ["function"], "evidence_ids": ["E1"]},
                          {"need_id": "UR03", "text": "a2", "experience_level": "behavioral", "design_category": "use",
                           "secondary_categories": [], "evidence_ids": ["E2"]}]}
        self.assertEqual(adjudication.check_fidelity(self.BASE, good, adj), [])
        for k, val in ((1, []), (2, ["function"])):  # secondary tag dropped / added without a decision
            bad = copy.deepcopy(good)
            bad["needs"][k]["secondary_categories"] = val
            codes = {c for c, _, _ in adjudication.check_fidelity(self.BASE, bad, adj)}
            self.assertIn("ADJUDICATION_NOT_APPLIED", codes)

    def test_correct_note_is_validated_and_checked(self):
        req = {"issues": [{"issue_id": "i1", "code": "SEMANTIC_QC_OTHER", "subject": "UR01", "resolution": "open",
                           "waivable": True, "message": "m"}]}
        base = {"needs": [dict(self.BASE["needs"][0], ambiguity_note="E2 is evidence of the impact.")]}
        adj = adjudication.validate({"needs": [{"need_id": "UR01", "action": "revise", "rationale": "stale note",
                                                "correct_note": "E2 is no longer cited"}]}, base, req, {}, {})
        for act, note in (("keep", "x"), ("revise", " ")):  # keep takes no change; an empty correction says nothing
            with self.assertRaises(adjudication.AdjudicationError):
                adjudication.validate({"needs": [{"need_id": "UR01", "action": act, "rationale": "r",
                                                  "correct_note": note}]}, base, req, {}, {})
        same = {"needs": [base["needs"][0]]}
        self.assertEqual([c for c, _, _ in adjudication.check_fidelity(base, same, adj)], ["ADJUDICATION_NOT_APPLIED"])
        fixed = {"needs": [dict(base["needs"][0], ambiguity_note="E2 is not linked to this UR.")]}
        self.assertEqual(adjudication.check_fidelity(base, fixed, adj), [])
        moved = {"needs": [dict(fixed["needs"][0], evidence_ids=["E1"])]}  # note fix may not touch evidence
        self.assertEqual([c for c, _, _ in adjudication.check_fidelity(base, moved, adj)], ["ADJUDICATION_NOT_APPLIED"])

    def test_clearing_secondary_tags_is_a_revision(self):
        req = {"issues": [{"issue_id": "i1", "code": "NEED_NEEDS_REVIEW", "subject": "UR01", "resolution": "open",
                           "waivable": True, "message": "m"}]}
        base = {"needs": [dict(self.BASE["needs"][0], secondary_categories=["emotion"])]}
        rec = adjudication.validate({"needs": [{"need_id": "UR01", "action": "revise", "secondary_categories": [],
                                                "rationale": "no evidence for emotion"}]}, base, req, {}, {})
        self.assertEqual(adjudication.expected_after(base["needs"][0], rec["needs"][0])["secondary_categories"], [])
        with self.assertRaises(adjudication.AdjudicationError):  # keep takes no change fields, even a clear
            adjudication.validate({"needs": [{"need_id": "UR01", "action": "keep", "secondary_categories": [],
                                              "rationale": "r"}]}, base, req, {}, {})

    def test_conflict_matching_survives_rewording(self):
        adj = {"conflicts": [{"conflict_text": "[evidence_contradiction] UR01 | E1,E2 | old words",
                              "resolution": "participant_difference", "rationale": "r"}]}
        self.assertIsNotNone(adjudication.conflict_resolution("[evidence_contradiction] UR01+UR02 | E2,E1 | new", adj))
        self.assertIsNone(adjudication.conflict_resolution("[evidence_contradiction] UR01 | E1,E3 | x", adj))

    def test_report_quotes_evidence_and_lists_every_dispute(self):
        case, run, drv = TestG1Adjudication._to_g1(self)
        req = run.requests()[0]
        md, template = adjudication.render_report(run, req)
        ev = {e["evidence_id"]: e for e in run.ctx.memory.get("human", case.case_id, "input/evidence")}
        self.assertIn(ev["E002"]["text"].replace("|", "／")[:30], md)
        self.assertIn("UR02", md)
        self.assertIn("advisory", md.lower())
        decided = {n["need_id"] for n in template["g1_adjudication"]["needs"]}
        self.assertTrue({"UR01", "UR02"} <= decided)  # UR01 is named in the conflict
        self.assertEqual(len(template["g1_adjudication"]["conflicts"]), 1)
