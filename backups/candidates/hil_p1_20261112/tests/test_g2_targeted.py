"""Engine 0.4.0 (E-1, approved with restrictions on 2026-11-09): targeted G2 revision.
0.4.1: a roof pair's rationale text may be corrected by decision (C-6=B); nothing
else of the roof.

A person sets individual UR×DR relation values and has the wording of individual
DRs revised; only the QFD translator applies those decisions (no full Stage 2
regeneration); a deterministic check confirms every other DR, cell, roof item,
tag and conflict is unchanged; G2 is checked again. Nothing else is in scope."""
import copy
import json
from pathlib import Path

from smpf_mas import evidence as ev
from smpf_mas import g2_targeted
from smpf_mas.agents.backends import ClaudeCodeTaskBackend
from smpf_mas.util import read_json
from smpf_mas.workflow import DecisionError

from tests.helpers import SYN, TmpCase, decide, log_events
from tests.test_phase3_claude_code import fixture_answer

NULL_CELL = ("DR01", "UR03")


def apply_revision(packet: dict) -> dict:
    """A faithful QFD translator: previous output + exactly the human decisions."""
    prev = copy.deepcopy(packet["inputs"]["previous_output"])
    hr = packet["inputs"]["human_revision"]
    reqs = {r["requirement_id"]: r for r in prev["requirements"]}
    log = []
    for c in hr["relations"]:
        r = reqs[c["requirement_id"]]
        for x in r["relations"]:
            if x["need_id"] == c["need_id"]:
                x.update(strength=c["strength"], direction="none" if c["strength"] == 0 else "positive")
        linked = set(r["linked_need_ids"])
        r["linked_need_ids"] = sorted(linked | {c["need_id"]} if c["strength"] else linked - {c["need_id"]})
        log.append({"subject": f"{c['requirement_id']}|{c['need_id']}", "applied": True, "note": "set"})
    for w in hr["requirements"]:
        reqs[w["requirement_id"]]["requirement_text"] += "（依人工指示修訂）"
        log.append({"subject": w["requirement_id"], "applied": True, "note": "reworded"})
    for x in hr.get("roof", []):
        want = {x["requirement_a"], x["requirement_b"]}
        for rf in prev["roof"]:
            if {rf["requirement_a"], rf["requirement_b"]} == want:
                rf["rationale"] = "E-text records only what was observed (corrected)"
        log.append({"subject": f"roof:{min(want)}~{max(want)}", "applied": True, "note": "rationale corrected"})
    return {"case_id": packet["case_id"], "requirements": list(reqs.values()), "roof": prev["roof"],
            "mandatory_review_tags": prev["mandatory_review_tags"], "conflicts": prev["conflicts"],
            "uncertainties": [], "status": "proposed", "revision_log": log}


class G2Driver:
    """Subagent stand-in: Stage 2 proposal with one unevaluated cell (DR01|UR03)."""

    def __init__(self, roof=False, null_cell=True, roof_status="proposed"):
        self.packets, self.tamper, self.roof = [], None, roof
        self.null_cell, self.roof_status = null_cell, roof_status  # 0.4.6 tests: a G2 with only a roof issue

    def answer(self, pending):
        for t in pending:
            pk = read_json(t["packet_path"])
            self.packets.append(pk)
            if pk["task"] == "revise_requirements":
                ans = apply_revision(pk)
                if self.tamper:
                    self.tamper(ans)
                    self.tamper = None
            else:
                ans = fixture_answer(SYN[0], pk)
                if pk["task"] == "translate_qfd":
                    for x in ans["requirements"][0]["relations"]:
                        if x["need_id"] == NULL_CELL[1] and self.null_cell:
                            x.update(strength=None, direction="undetermined")
                    if self.roof:  # one roof item whose rationale overstates its evidence
                        ans["roof"] = [{"requirement_a": "DR01", "requirement_b": "DR02",
                                        "correlation": "weak_positive", "status": self.roof_status,
                                        "evidence_ids": ans["requirements"][0]["evidence_ids"][:1],
                                        "rationale": "the evidence shows the user could not find it (overstated)"}]
            Path(pk["output_path"]).write_text(json.dumps(ans, ensure_ascii=False), encoding="utf-8")


def revision(**over):
    rev = {"relations": [{"requirement_id": "DR01", "need_id": "UR03", "strength": 0, "human_assessed": True,
                          "rationale": "human-assessed: no direct relationship (synthetic test)"}],
           "requirements": [{"requirement_id": "DR02", "instruction": "drop the unsupported clause",
                             "rationale": "no evidence for that clause"}]}
    rev.update(over)
    return {"revision_scope": "targeted", "g2_revision": rev}


class TestG2TargetedRevision(TmpCase):
    def _to_g2(self, config=None, roof=False, **driver):
        case, run = self.mas(SYN[0], config=config or {}, backend=ClaudeCodeTaskBackend())
        drv = G2Driver(roof=roof, **driver)
        st = run.advance()
        for _ in range(20):
            if st["status"] == "awaiting_agent":
                drv.answer(st["pending_tasks"])
                st = run.advance()
            elif st["phase"] == "G1":
                decide(run, "accept")
                st = run.advance()
            else:
                break
        self.assertEqual((st["phase"], st["status"]), ("G2", "awaiting_human"))
        codes = {(i["code"], i["subject"]) for i in run.requests()[0]["issues"] if i["resolution"] == "open"}
        if drv.null_cell:
            self.assertIn(("RELATION_NOT_EVALUATED", "DR01|UR03"), codes)
        return case, run, drv

    def _settle(self, run, drv):
        st = run.advance()
        while st["status"] == "awaiting_agent":
            drv.answer(st["pending_tasks"])
            st = run.advance()
        return st

    def test_decided_cells_and_wording_only(self):
        case, run, drv = self._to_g2()
        v = run.ctx.memory.view("human")
        base_version = run.ctx.memory.latest_version("human", "stage2/requirements")
        base = copy.deepcopy(v.get("stage2/requirements"))
        n_translate = len([p for p in drv.packets if p["task"] == "translate_qfd"])
        decide(run, "request_revision", target_stage="stage2", payload=revision(),
               rationale="E-1: relation value + DR wording")
        st = run.advance()
        self.assertEqual([t["task_id"].split("__")[1] for t in st["pending_tasks"]], ["revise_requirements"])
        pk = read_json(st["pending_tasks"][0]["packet_path"])
        self.assertEqual(pk["subagent"], "smpf-qfd-translator")
        self.assertEqual(pk["inputs"]["human_revision"]["relations"][0]["strength"], 0)
        self.assertEqual(ev.pii_flags(json.dumps(pk["inputs"], ensure_ascii=False)), [])
        drv.answer(st["pending_tasks"])
        st = self._settle(run, drv)
        self.assertNotIn(st["phase"], ("stage2", "G2"))  # G2 passed after the same-gate recheck
        new = v.get("stage2/requirements")
        self.assertEqual(run.ctx.memory.latest_version("human", "stage2/requirements"), base_version + 1)
        by = {r["requirement_id"]: r for r in new["requirements"]}
        old = {r["requirement_id"]: r for r in base["requirements"]}
        cell = {x["need_id"]: x for x in by["DR01"]["relations"]}["UR03"]
        self.assertEqual((cell["strength"], cell["direction"]), (0, "none"))
        self.assertNotEqual(by["DR02"]["requirement_text"], old["DR02"]["requirement_text"])
        self.assertEqual(by["DR03"], old["DR03"])  # untouched DR
        self.assertEqual(by["DR02"]["relations"], old["DR02"]["relations"])
        self.assertIsNone({x["need_id"]: x for x in v.get("stage2/requirements", base_version)["requirements"][0]
                           ["relations"]}["UR03"]["strength"])  # the original proposal stays readable
        rec = v.get("human/G2/revision")
        self.assertTrue(rec["revision"]["relations"][0]["human_assessed"])
        self.assertEqual(len([p for p in drv.packets if p["task"] == "translate_qfd"]), n_translate)  # no rerun
        for e in ("human_input_recorded", "targeted_revision_requested", "gate_revalidation"):
            self.assertTrue(log_events(run, e), e)
        self.assertNotIn("targeted_revision", run.state())
        self.assertTrue(run.ctx.log.verify()[0])

    def test_scope_coverage_and_values_are_enforced(self):
        case, run, drv = self._to_g2()
        bad = [revision(importance=[{"need_id": "UR01", "score": 5}]),  # outside the approved scope
               revision(roof=[{"requirement_a": "DR01", "requirement_b": "DR02", "instruction": "x",
                               "rationale": "y"}]),  # no such roof item in the proposal
               revision(relations=[dict(revision()["g2_revision"]["relations"][0], strength=2)]),
               revision(relations=[dict(revision()["g2_revision"]["relations"][0], strength=None)]),
               revision(relations=[]),  # the open DR01|UR03 cell left undecided
               revision(relations=[dict(revision()["g2_revision"]["relations"][0], rationale="")]),
               revision(requirements=[{"requirement_id": "DR09", "instruction": "x", "rationale": "y"}]),
               revision(requirements=[{"requirement_id": "DR02", "instruction": "x", "rationale": "y",
                                       "status": "approved"}]),
               {"revision_scope": "targeted", "g2_revision": revision()["g2_revision"], "notes": []}]
        for payload in bad:
            with self.assertRaises(DecisionError):
                decide(run, "request_revision", target_stage="stage2", payload=payload)
        noop = revision(relations=[revision()["g2_revision"]["relations"][0],
                                   {"requirement_id": "DR01", "need_id": "UR01", "strength": 7, "rationale": "same"}])
        with self.assertRaises(DecisionError):  # DR01|UR01 is already 7
            decide(run, "request_revision", target_stage="stage2", payload=noop)
        self.assertIsNone(run.ctx.memory.get("human", case.case_id, "human/G2/revision"))
        self.assertEqual(run.state()["phase"], "G2")

    def test_unrequested_change_is_returned_to_the_translator(self):
        case, run, drv = self._to_g2()
        decide(run, "request_revision", target_stage="stage2", payload=revision())
        st = run.advance()
        drv.tamper = lambda ans: ans["requirements"][2].update(requirement_text="silently reworded")
        drv.answer(st["pending_tasks"])
        st = run.advance()
        self.assertEqual([t["task_id"].split("__")[1] for t in st["pending_tasks"]], ["revise_requirements"])
        ret = log_events(run, "return_to_domain_agent")
        self.assertTrue(any("UNADJUDICATED_DR_CHANGED" in n for n in ret[-1]["details"]["notes"]))
        drv.answer(st["pending_tasks"])
        st = self._settle(run, drv)
        self.assertNotIn(st["phase"], ("stage2", "G2"))

    def test_semantic_qc_sees_decisions_not_bookkeeping(self):
        case, run, drv = self._to_g2(config={"semantic_qc": True})
        decide(run, "request_revision", target_stage="stage2", payload=revision())
        st = run.advance()
        drv.answer(st["pending_tasks"])  # revise_requirements
        st = run.advance()
        pk = read_json(st["pending_tasks"][0]["packet_path"])
        self.assertEqual((pk["task"], pk["inputs"]["gate_id"]), ("semantic_qc", "G2"))
        self.assertNotIn("targeted_revision", pk["inputs"]["stage_output"])
        self.assertEqual(pk["inputs"]["human_adjudication"]["relations"][0]["need_id"], "UR03")
        self.assertEqual(pk["inputs"]["human_adjudication"]["earlier_decisions"], [])  # first G2 round
        self.assertIsInstance(pk["inputs"]["human_adjudication"]["accepted_findings"], list)
        self.assertEqual(ev.pii_flags(json.dumps(pk["inputs"], ensure_ascii=False)), [])

    def test_engine_note_request_id_is_not_review_content(self):
        """0.4.6: an [engine] uncertainties note that names an engine request ID
        (the live C run's v9 note) reaches the semantic QC without the ID, so the
        PII guard does not block the packet; the stored output and the checklist
        are unchanged, and the guard itself is not weakened."""
        old_note = g2_targeted.ENGINE_NOTE
        g2_targeted.ENGINE_NOTE = old_note.replace("{decision_ref}", "REQ-G2-20261110T034251-b62885")
        try:
            case, run, drv = self._to_g2(config={"semantic_qc": True}, roof=True, null_cell=False,
                                         roof_status="needs_review")
            decide(run, "request_revision", target_stage="stage2",
                   payload={"revision_scope": "targeted", "g2_revision": {"roof": [
                       {"requirement_a": "DR01", "requirement_b": "DR02", "correlation": "strong_positive",
                        "rationale": "human decision (synthetic test)"}]}})
            st = run.advance()
        finally:
            g2_targeted.ENGINE_NOTE = old_note
        pk = read_json(st["pending_tasks"][0]["packet_path"])
        self.assertEqual((pk["task"], pk["inputs"]["gate_id"]), ("semantic_qc", "G2"))
        stored = run.ctx.memory.view("human").get("stage2/requirements")["uncertainties"][-1]
        self.assertIn("REQ-G2-20261110T034251-b62885", stored)  # the stored output keeps its exact text
        shown = pk["inputs"]["stage_output"]["uncertainties"][-1]
        self.assertEqual(shown, stored.replace("REQ-G2-20261110T034251-b62885", "REQ-(engine id)"))
        self.assertEqual(ev.pii_flags(json.dumps(pk["inputs"], ensure_ascii=False)), [])
        self.assertFalse([c for c in pk["inputs"]["checklist"] if "uncertaint" in c["item_id"]])
        # the guard is not weakened: agent lines and other digit runs in [engine] lines still block
        for line in ("an agent wrote 20261110 here", "REQ-G2-20261110T034251-b62885 (agent-authored)",
                     "[engine] note with another number 123456789",
                     "[engine] REQ-G2-20261110T034251-b62885 and 987654321"):
            self.assertIn("long_digit_sequence", ev.pii_flags(g2_targeted.review_safe(line)), line)

    def test_translator_packet_with_old_engine_note(self):
        """0.4.6: a translator revision on a base whose [engine] note names an engine
        request ID (the live C run's v9) is not blocked; the agent sees the note
        review-safe and the stored revision keeps it verbatim."""
        old_note = g2_targeted.ENGINE_NOTE
        g2_targeted.ENGINE_NOTE = old_note.replace("{decision_ref}", "REQ-G2-20261110T034251-b62885")
        try:
            case, run, drv = self._to_g2(roof=True, null_cell=False, roof_status="needs_review")
            decide(run, "request_revision", target_stage="stage2",
                   payload={"revision_scope": "targeted", "g2_revision": {"roof": [
                       {"requirement_a": "DR01", "requirement_b": "DR02", "correlation": "strong_positive",
                        "rationale": "human decision (synthetic test)"}]}})
            st = self._settle(run, drv)
        finally:
            g2_targeted.ENGINE_NOTE = old_note
        self.assertEqual((st["phase"], st["status"]), ("G2", "awaiting_human"))
        v = run.ctx.memory.view("human")
        base_v = run.ctx.memory.latest_version("human", "stage2/requirements")
        note = v.get("stage2/requirements")["uncertainties"][-1]
        self.assertIn("REQ-G2-20261110T034251-b62885", note)
        decide(run, "request_revision", target_stage="stage2",
               payload={"revision_scope": "targeted", "g2_revision": {"roof": [
                   {"requirement_a": "DR01", "requirement_b": "DR02", "instruction": "state only what the evidence records",
                    "rationale": "the rationale overstates the evidence"}]}})
        st = run.advance()
        tasks = [t for t in st["pending_tasks"] if t["task"] == "revise_requirements"]
        self.assertEqual(len(tasks), 1)  # the packet went out (not PII-blocked)
        pk = read_json(tasks[0]["packet_path"])
        self.assertEqual(ev.pii_flags(json.dumps(pk["inputs"], ensure_ascii=False)), [])
        self.assertIn(note.replace("REQ-G2-20261110T034251-b62885", "REQ-(engine id)"), pk["inputs"]["previous_output"]["uncertainties"])
        self.assertEqual(len(pk["inputs"]["previous_output"]["requirements"]),
                         len(v.get("stage2/requirements", base_v)["requirements"]))
        drv.answer(st["pending_tasks"])
        st = self._settle(run, drv)
        new = v.get("stage2/requirements", base_v + 1)
        self.assertIn(note, new["uncertainties"])  # verbatim, never the review-safe form
        self.assertFalse([u for u in new["uncertainties"] if "REQ-(engine id)" in u])
        codes = {i["code"] for i in run.requests()[-1]["issues"] if i["resolution"] == "open"}
        self.assertFalse(codes & {"ROOF_CHANGED", "ADJUDICATION_NOT_APPLIED", "UNADJUDICATED_DR_CHANGED"}, codes)
        self.assertTrue(run.ctx.log.verify()[0])

    def test_empty_output_gets_no_qc_and_orphan_is_withdrawn(self):
        """0.4.6: when the translator's packet is blocked the stage output is empty
        (abstain, no items). No QC packet is sent for it; a QC task queued for it by
        the earlier engine is withdrawn by the engine (logged, never ingested); the
        gate returns to the translator with the reviewed base, not the empty output;
        SEMANTIC_QC_NOT_PERFORMED stays non-waivable."""
        from smpf_mas.agents import domain as dmod
        from smpf_mas.agents import quality as qmod
        from smpf_mas.agents.backends import BackendResult
        case, run, drv = self._to_g2(config={"semantic_qc": True}, roof=True, null_cell=False,
                                     roof_status="needs_review")
        v = run.ctx.memory.view("human")
        base_v = run.ctx.memory.latest_version("human", "stage2/requirements")
        n_base = len(v.get("stage2/requirements", base_v)["requirements"])
        seen, real_gen, real_empty = [], dmod.timed_generate, qmod.empty_stage_output

        def blocked_translator(backend, task):
            if task.task == "revise_requirements":
                seen.append(len(task.inputs["previous_output"]["requirements"]))
                return BackendResult(None, "n/a", "n/a", "blocked", error="external transfer blocked: possible "
                                     "identifiers in task inputs: ['long_digit_sequence']"), 0.0
            return real_gen(backend, task)
        dmod.timed_generate = blocked_translator
        try:
            qmod.empty_stage_output = lambda payload: False  # the engine before this fix
            try:
                decide(run, "request_revision", target_stage="stage2",
                       payload={"revision_scope": "targeted", "g2_revision": {"roof": [
                           {"requirement_a": "DR01", "requirement_b": "DR02", "instruction": "state only the evidence",
                            "rationale": "the rationale overstates the evidence"}]}})
                st = run.advance()
            finally:
                qmod.empty_stage_output = real_empty
            empty_v = base_v + 1
            self.assertEqual(v.get("stage2/requirements", empty_v)["status"], "abstain")
            orphan = [t for t in st["pending_tasks"] if t["task"] == "semantic_qc"]
            self.assertEqual(len(orphan), 1)
            self.assertEqual(read_json(orphan[0]["packet_path"])["attempt"], empty_v)
            n_packets = len(list(Path(orphan[0]["packet_path"]).parents[1].glob("quality_checker__semantic_qc__*")))
            st = run.advance()
        finally:
            dmod.timed_generate = real_gen
        withdrawn = log_events(run, "agent_task_withdrawn")
        self.assertEqual([(e["details"]["task_id"], e["details"]["kind"], e["details"]["subject_ref"]["version"])
                          for e in withdrawn], [(orphan[0]["task_id"], "engine", empty_v)])
        self.assertEqual(len(list(Path(orphan[0]["packet_path"]).parents[1].glob("quality_checker__semantic_qc__*"))),
                         n_packets)  # no QC packet for any later empty output
        self.assertTrue(seen and all(n == n_base for n in seen), seen)  # every retry revises the reviewed base
        self.assertTrue(log_events(run, "return_to_domain_agent"))
        qc = qmod.QualityChecker(run.ctx)
        recs = [r for r in qc._qc_records("G2") if r.get("trigger") == "empty_stage_output"]
        self.assertTrue(recs)
        self.assertTrue(all(r["provenance"] == "engine" and not qc.qualifies_for_approval(r) for r in recs))
        self.assertEqual(st["status"], "awaiting_human")  # retries exhausted
        nqc = [i for i in run.requests()[-1]["issues"] if i["code"] == "SEMANTIC_QC_NOT_PERFORMED"]
        self.assertTrue(nqc and all(not i["waivable"] for i in nqc))
        # an output written later for the withdrawn task is never ingested
        Path(orphan[0]["output_path"]).write_text(json.dumps({"status": "completed", "findings": []}), encoding="utf-8")
        n_recs = len(qc._qc_records("G2"))
        run.advance()
        self.assertEqual(len(qc._qc_records("G2")), n_recs)
        self.assertTrue(run.ctx.log.verify()[0])

    def test_pending_qc_on_nonempty_output_still_blocks(self):
        from smpf_mas.agents.quality import QualityChecker
        case, run, drv = self._to_g2(config={"semantic_qc": True})
        decide(run, "request_revision", target_stage="stage2", payload=revision())
        st = run.advance()
        drv.answer(st["pending_tasks"])  # revise_requirements
        st = run.advance()
        self.assertEqual(st["pending_tasks"][0]["task"], "semantic_qc")
        st = run.advance()
        self.assertEqual(st["status"], "awaiting_agent")
        self.assertFalse(log_events(run, "agent_task_withdrawn"))
        self.assertIsNone(QualityChecker(run.ctx).obsolete_qc_task(st["pending_tasks"][0]))

    def test_revision_text_the_pii_guard_would_block_is_refused(self):
        """0.4.6 fix 3: any string of the payload that the agent packet would carry is
        checked with the PII guard at decide time; nothing is written on refusal."""
        case, run, drv = self._to_g2()
        n = run.ctx.memory.latest_version("human", "human/G2/revision") or 0
        for bad in (revision(requirements=[{"requirement_id": "DR02", "instruction": "drop the clause",
                                            "rationale": "QC issue bdbc0f5432768641 says so"}]),
                    revision(relations=[{"requirement_id": "DR01", "need_id": "UR03", "strength": 0,
                                         "human_assessed": True, "rationale": "call 0912345678"}])):
            with self.assertRaises(DecisionError) as cm:
                decide(run, "request_revision", target_stage="stage2", payload=bad)
            self.assertIn("PII guard", str(cm.exception))
        self.assertEqual(run.ctx.memory.latest_version("human", "human/G2/revision") or 0, n)
        # a normal non-empty report: the proposal under review is exactly the report's input
        req = run.requests()[-1]
        rec = run._validate_g2_revision(revision(), req)
        self.assertEqual(rec["base_ref"], run.ctx.memory.view("human").get("gate/G2/report")["input_refs"]["requirements"])

    def test_revision_after_blocked_outputs_revises_last_nonempty_base(self):
        """0.4.6 fix 3: after the translator packet was blocked until retries ran out,
        G2 opened a request on an empty output. A re-recorded revision on that request
        is validated against the last non-empty version in the base chain, must answer
        the issues of the request whose decision produced the empty output, and goes
        to the translator with that base."""
        from smpf_mas.agents import domain as dmod
        from smpf_mas.agents.backends import BackendResult
        case, run, drv = self._to_g2(config={"semantic_qc": True}, roof=True, null_cell=False,
                                     roof_status="needs_review")
        v = run.ctx.memory.view("human")
        base_v = run.ctx.memory.latest_version("human", "stage2/requirements")
        n_base = len(v.get("stage2/requirements", base_v)["requirements"])
        roof = {"requirement_a": "DR01", "requirement_b": "DR02", "instruction": "state only the evidence",
                "rationale": "the rationale overstates the evidence"}
        real_gen = dmod.timed_generate

        def blocked(backend, task):
            if task.task == "revise_requirements":
                return BackendResult(None, "n/a", "n/a", "blocked", error="external transfer blocked"), 0.0
            return real_gen(backend, task)
        dmod.timed_generate = blocked
        try:
            decide(run, "request_revision", target_stage="stage2",
                   payload={"revision_scope": "targeted", "g2_revision": {"roof": [roof]}})
            st = run.advance()
        finally:
            dmod.timed_generate = real_gen
        self.assertEqual(st["status"], "awaiting_human")
        last = run.ctx.memory.latest_version("human", "stage2/requirements")
        self.assertGreater(last, base_v + 1)  # several empty versions (retries)
        self.assertTrue(all(v.get("stage2/requirements", x)["status"] == "abstain" for x in range(base_v + 1, last + 1)))
        with self.assertRaises(DecisionError):  # must answer the issue of the request that produced the empty output
            decide(run, "request_revision", target_stage="stage2", payload={
                "revision_scope": "targeted", "g2_revision": {"requirements": [
                    {"requirement_id": "DR02", "instruction": "x", "rationale": "y"}]}})
        decide(run, "request_revision", target_stage="stage2", rationale="corrected transcription",
               payload={"revision_scope": "targeted", "g2_revision": {"roof": [roof]}})
        self.assertEqual(v.get("human/G2/revision")["base_ref"], {"key": "stage2/requirements", "version": base_v})
        st = run.advance()
        tasks = [t for t in st["pending_tasks"] if t["task"] == "revise_requirements"]
        self.assertEqual(len(tasks), 1)
        pk = read_json(tasks[0]["packet_path"])
        self.assertEqual(len(pk["inputs"]["previous_output"]["requirements"]), n_base)
        drv.answer(st["pending_tasks"])
        st = self._settle(run, drv)
        new = v.get("stage2/requirements", last + 1)
        self.assertEqual(new["targeted_revision"]["base_ref"]["version"], base_v)
        self.assertEqual(len(new["requirements"]), n_base)
        codes = {i["code"] for i in run.requests()[-1]["issues"] if i["resolution"] == "open"}
        self.assertFalse(codes & {"ROOF_CHANGED", "ADJUDICATION_NOT_APPLIED", "UNADJUDICATED_DR_REMOVED",
                                  "SEMANTIC_QC_NOT_PERFORMED"}, codes)
        self.assertTrue(run.ctx.log.verify()[0])

    def test_empty_base_chain_refuses_an_old_request(self):
        """0.4.6 fix 3: the request named in the empty output's chain must be the one
        behind this run's latest G2 revision decision."""
        from smpf_mas.workflow import MASRun

        class View:
            def __init__(self, data):
                self.data = data

            def get(self, key, version=None):
                return self.data.get((key, version)) if version is not None else self.data.get((key, None))
        empty = {"status": "abstain", "requirements": [],
                 "targeted_revision": {"base_ref": {"key": "stage2/requirements", "version": 3},
                                       "request_id": "REQ-OLD"}}
        good = {"status": "proposed", "requirements": [{"requirement_id": "DR01"}]}
        data = {("stage2/requirements", 3): good,
                ("human/requests", None): {"REQ-OLD": {"gate_id": "G2", "status": "resolved", "issues": []}},
                ("human/G2/revision", None): {"request_id": "REQ-NEWER"}}
        req = {"request_id": "REQ-NOW"}
        with self.assertRaises(DecisionError):
            MASRun._g2_revision_base_after_empty(None, View(data), {"key": "stage2/requirements", "version": 4},
                                                 empty, req)
        data[("human/G2/revision", None)] = {"request_id": "REQ-OLD"}
        ref, base, cover = MASRun._g2_revision_base_after_empty(None, View(data), {"key": "stage2/requirements",
                                                                                   "version": 4}, empty, req)
        self.assertEqual((ref["version"], base, cover["status"]), (3, good, "resolved"))

    def test_roof_rationale_only(self):
        """0.4.1 (C-6=B): the rationale text of one roof pair is corrected; its
        correlation, evidence and status stay; the pair is unordered."""
        case, run, drv = self._to_g2(roof=True)
        v = run.ctx.memory.view("human")
        base_roof = copy.deepcopy(v.get("stage2/requirements")["roof"])
        for bad in ({"requirement_a": "DR02", "requirement_b": "DR01", "instruction": "x", "rationale": "y",
                     "correlation": "none"},  # the correlation is not part of this path
                    {"requirement_a": "DR02", "requirement_b": "DR01", "instruction": "", "rationale": "y"}):
            with self.assertRaises(DecisionError):
                decide(run, "request_revision", target_stage="stage2", payload=revision(roof=[bad]))
        decide(run, "request_revision", target_stage="stage2", rationale="E-1 roof rationale",
               payload=revision(roof=[{"requirement_a": "DR02", "requirement_b": "DR01",
                                       "instruction": "state only what the evidence records",
                                       "rationale": "the rationale overstates the evidence"}]))
        st = run.advance()
        pk = read_json(st["pending_tasks"][0]["packet_path"])
        self.assertEqual(pk["inputs"]["human_revision"]["roof"][0]["requirement_a"], "DR02")
        self.assertTrue(set(base_roof[0]["evidence_ids"]) <= {e["evidence_id"] for e in pk["inputs"]["evidence"]})
        drv.answer(st["pending_tasks"])
        st = self._settle(run, drv)
        self.assertNotIn(st["phase"], ("stage2", "G2"))
        roof = v.get("stage2/requirements")["roof"]
        self.assertNotEqual(roof[0]["rationale"], base_roof[0]["rationale"])
        self.assertEqual({k: x for k, x in roof[0].items() if k != "rationale"},
                         {k: x for k, x in base_roof[0].items() if k != "rationale"})
        rec = log_events(run, "human_input_recorded")[-1]
        self.assertEqual(rec["details"]["roof_rationale"], ["DR02|DR01"])
        self.assertTrue(run.ctx.log.verify()[0])


    def test_roof_correlation_applied_by_engine(self):
        """0.4.6 (RD-E1R-20261110, C-25=B): a person sets the correlation of one
        roof pair; the engine applies it without a model or prompt run, the
        rationale and every other field stay byte-identical, and the fidelity
        check passes."""
        case, run, drv = self._to_g2(roof=True, null_cell=False, roof_status="needs_review")
        req = run.requests()[0]
        open_ = {(i["code"], i["subject"]) for i in req["issues"] if i["resolution"] == "open"}
        self.assertIn(("ROOF_NEEDS_REVIEW", "roof:DR01~DR02"), open_)
        self.assertTrue(all(s.startswith("roof:DR01~DR02") for _, s in open_), open_)
        v = run.ctx.memory.view("human")
        base_env = copy.deepcopy(v.get("stage2/requirements"))
        base_v = run.ctx.memory.latest_version("human", "stage2/requirements")
        item = {"requirement_a": "DR02", "requirement_b": "DR01", "correlation": "strong_positive",
                "rationale": "human decision (synthetic test)"}
        for bad in (dict(item, correlation=None), dict(item, correlation="weak_positive"),
                    dict(item, correlation="very_strong"), dict(item, instruction="also reword"),
                    dict(item, rationale="")):
            with self.assertRaises(DecisionError, msg=str(bad)):
                decide(run, "request_revision", target_stage="stage2",
                       payload={"revision_scope": "targeted", "g2_revision": {"roof": [bad]}})
        with self.assertRaises(DecisionError):  # a correlation decision stands alone
            decide(run, "request_revision", target_stage="stage2",
                   payload={"revision_scope": "targeted",
                            "g2_revision": {"roof": [item], "requirements": [
                                {"requirement_id": "DR02", "instruction": "x", "rationale": "y"}]}})
        decide(run, "request_revision", target_stage="stage2", rationale="E-1 roof correlation",
               payload={"revision_scope": "targeted", "g2_revision": {"roof": [item]}})
        n_packets = len(drv.packets)
        st = run.advance()
        self.assertFalse([t for t in st.get("pending_tasks", []) if t["task"] == "revise_requirements"])
        st = self._settle(run, drv)
        self.assertFalse([pk for pk in drv.packets[n_packets:] if pk["task"] == "revise_requirements"])
        self.assertEqual(run.ctx.memory.latest_version("human", "stage2/requirements"), base_v + 1)
        env = v.get("stage2/requirements", base_v + 1)
        self.assertEqual(env["roof"][0]["correlation"], "strong_positive")
        self.assertEqual({k: x for k, x in env["roof"][0].items() if k != "correlation"},
                         {k: x for k, x in base_env["roof"][0].items() if k != "correlation"})
        for k in ("requirements", "mandatory_review_tags", "conflicts", "status"):
            self.assertEqual(env[k], base_env[k], k)
        self.assertEqual(env["uncertainties"][:-1], base_env["uncertainties"])
        self.assertTrue(env["uncertainties"][-1].startswith("[engine] 屋頂 DR01~DR02 的 correlation"))
        log = env["targeted_revision"]["revision_log"]
        self.assertEqual([(r["subject"], r["applied"], r["applied_by"]) for r in log],
                         [("roof:DR01~DR02", True, "engine")])
        runs = [e for e in log_events(run, "agent_run") if e["details"].get("provenance") == "engine_applied_human_decision"]
        self.assertEqual(len(runs), 1)
        self.assertEqual(runs[0]["agent_id"], "qfd_translator")
        rec = log_events(run, "human_input_recorded")[-1]["details"]
        self.assertEqual(rec["roof_rationale"], [])
        self.assertEqual(rec["roof_correlation"], {"DR02|DR01": "strong_positive"})
        self.assertIn("applied_by", log_events(run, "targeted_revision_requested")[-1]["details"])
        # the gate re-checks: no fidelity finding; the pair's own needs_review status is untouched
        req = run.requests()[-1]
        codes = {i["code"] for i in req["issues"] if i["resolution"] == "open"}
        self.assertFalse(codes & {"ROOF_CHANGED", "ADJUDICATION_NOT_APPLIED", "UNADJUDICATED_DR_CHANGED"}, codes)
        self.assertTrue(run.ctx.log.verify()[0])


class TestG2Fidelity(TmpCase):
    NEEDS = [{"need_id": "UR01", "evidence_ids": ["E1"]}, {"need_id": "UR02", "evidence_ids": ["E2"]}]
    BASE = {"requirements": [
        {"requirement_id": "DR01", "case_id": "X", "requirement_text": "a", "status": "proposed",
         "linked_need_ids": ["UR01", "UR02"], "evidence_ids": ["E1", "E2"],
         "relations": [{"need_id": "UR01", "strength": 9, "direction": "positive"},
                       {"need_id": "UR02", "strength": 3, "direction": "positive"}]},
        {"requirement_id": "DR02", "case_id": "X", "requirement_text": "b", "status": "proposed",
         "linked_need_ids": ["UR02"], "evidence_ids": ["E2"],
         "relations": [{"need_id": "UR01", "strength": None, "direction": "undetermined"},
                       {"need_id": "UR02", "strength": 9, "direction": "positive"}]}],
        "roof": [{"requirement_a": "DR01", "requirement_b": "DR02", "correlation": "weak_negative",
                  "rationale": "overstated", "evidence_ids": ["E1"], "status": "proposed"}],
        "mandatory_review_tags": [], "conflicts": ["[other] DR01+DR02 | E1,E2 | tension"]}
    REC = {"relations": [{"requirement_id": "DR01", "need_id": "UR02", "strength": 0, "rationale": "r"},
                         {"requirement_id": "DR02", "need_id": "UR01", "strength": 0, "rationale": "r"}],
           "requirements": [{"requirement_id": "DR02", "instruction": "i", "rationale": "r"}]}

    def _good(self):
        g = copy.deepcopy(self.BASE)
        d1, d2 = g["requirements"]
        d1["relations"][1].update(strength=0, direction="none")
        d1["linked_need_ids"], d1["evidence_ids"] = ["UR01"], ["E1"]  # E2 no longer cited by a linked UR
        d2["relations"][0].update(strength=0, direction="none")
        d2["requirement_text"] = "b (revised)"
        return g

    def test_exact_application_passes(self):
        self.assertEqual(g2_targeted.check_fidelity(self.BASE, self._good(), self.REC, self.NEEDS), [])

    def test_every_unauthorised_change_is_caught(self):
        cases = {
            "ADJUDICATION_NOT_APPLIED": lambda g: g["requirements"][1].update(requirement_text="b"),
            "UNADJUDICATED_DR_CHANGED": lambda g: g["requirements"][0].update(requirement_text="a2"),
            "UNADJUDICATED_RELATION_CHANGED": lambda g: g["requirements"][0]["relations"][0].update(strength=7),
            "ROOF_CHANGED": lambda g: g["roof"][0].update(correlation="none"),
            "CONFLICT_DROPPED": lambda g: g.update(conflicts=[]),
            "UNADJUDICATED_DR_ADDED": lambda g: g["requirements"].append(dict(g["requirements"][1], requirement_id="DR03")),
        }
        for code, edit in cases.items():
            g = self._good()
            edit(g)
            self.assertIn(code, {c for c, _, _ in g2_targeted.check_fidelity(self.BASE, g, self.REC, self.NEEDS)}, code)
        g = self._good()
        g["requirements"][1]["evidence_ids"] = []  # DR02 keeps UR02 linked, so E2 may not go
        self.assertIn("UNADJUDICATED_DR_CHANGED",
                      {c for c, _, _ in g2_targeted.check_fidelity(self.BASE, g, self.REC, self.NEEDS)})
        g = self._good()
        g["requirements"][0]["linked_need_ids"] = ["UR01", "UR02"]  # link kept although set to 0
        self.assertIn("ADJUDICATION_NOT_APPLIED",
                      {c for c, _, _ in g2_targeted.check_fidelity(self.BASE, g, self.REC, self.NEEDS)})

    def test_roof_rationale_fidelity(self):
        rec = dict(self.REC, roof=[{"requirement_a": "DR02", "requirement_b": "DR01", "instruction": "i",
                                    "rationale": "r"}])
        good = self._good()
        good["roof"][0]["rationale"] = "corrected"
        self.assertEqual(g2_targeted.check_fidelity(self.BASE, good, rec, self.NEEDS), [])
        self.assertIn("ROOF_CHANGED",  # an undecided roof change is still caught
                      {c for c, _, _ in g2_targeted.check_fidelity(self.BASE, good, self.REC, self.NEEDS)})
        for code, edit in {"ADJUDICATION_NOT_APPLIED": lambda g: g["roof"][0].update(rationale="overstated"),
                           "ROOF_CHANGED": lambda g: g["roof"][0].update(correlation="none")}.items():
            g = copy.deepcopy(good)
            edit(g)
            self.assertIn(code, {c for c, _, _ in g2_targeted.check_fidelity(self.BASE, g, rec, self.NEEDS)}, code)
        for edit in (lambda g: g["roof"][0].update(evidence_ids=[]),
                     lambda g: g["roof"][0].update(requirement_a="DR02", requirement_b="DR01"),
                     lambda g: g["roof"].append(dict(g["roof"][0], requirement_b="DR03"))):
            g = copy.deepcopy(good)
            edit(g)
            self.assertIn("ROOF_CHANGED", {c for c, _, _ in g2_targeted.check_fidelity(self.BASE, g, rec, self.NEEDS)})

    def test_roof_decision_covers_its_drs(self):
        rec = {"relations": [], "requirements": [],
               "roof": [{"requirement_a": "DR03", "requirement_b": "DR13", "instruction": "i", "rationale": "r"}]}
        self.assertTrue(g2_targeted.covered({"subject": "DR13"}, rec))
        self.assertTrue(g2_targeted.covered({"subject": "DR03"}, rec))
        self.assertFalse(g2_targeted.covered({"subject": "DR12"}, rec))
        self.assertFalse(g2_targeted.covered({"subject": "DR13|UR12"}, rec))
        # 0.4.2: a roof issue is answered by a decision on that same (unordered) pair, and only that pair
        self.assertTrue(g2_targeted.covered({"subject": "roof:DR13~DR03"}, rec))
        self.assertTrue(g2_targeted.covered({"subject": "roof:DR03~DR13"}, rec))
        self.assertFalse(g2_targeted.covered({"subject": "roof:DR01~DR13"}, rec))
        self.assertFalse(g2_targeted.covered({"subject": "roof:DR03"}, rec))

    def test_roof_issue_answered_only_for_a_listed_pair(self):
        base = {"requirements": [{"requirement_id": d, "relations": []} for d in ("DR01", "DR02", "DR03")],
                "roof": [{"requirement_a": "DR01", "requirement_b": "DR02", "correlation": "weak_positive",
                          "rationale": "x", "evidence_ids": [], "status": "proposed"}]}
        req = {"issues": [{"issue_id": "i1", "code": "SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT",
                           "subject": "roof:DR02~DR01", "resolution": "open"}]}
        ok = {"roof": [{"requirement_a": "DR01", "requirement_b": "DR02", "instruction": "i", "rationale": "r"}]}
        self.assertEqual(len(g2_targeted.validate(ok, base, req, [])["roof"]), 1)
        absent = {"roof": [{"requirement_a": "DR01", "requirement_b": "DR03", "instruction": "i", "rationale": "r"}]}
        req_absent = {"issues": [dict(req["issues"][0], subject="roof:DR01~DR03")]}
        with self.assertRaises(g2_targeted.G2RevisionError):  # an unlisted pair cannot be added or "answered"
            g2_targeted.validate(absent, base, req_absent, [])

    def test_roof_correlation_validation(self):
        """0.4.6 (RD-E1R-20261110): a correlation decision names a valid new value,
        keeps the rationale (no instruction) and stands alone."""
        base = {"requirements": [{"requirement_id": d, "relations": []} for d in ("DR01", "DR02")],
                "roof": [{"requirement_a": "DR01", "requirement_b": "DR02", "correlation": "strong_positive",
                          "rationale": "x", "evidence_ids": ["E1"], "status": "proposed"}],
                "uncertainties": ["u"]}
        req = {"issues": [{"issue_id": "i1", "code": "SEMANTIC_QC_RELATION_DOUBT", "subject": "roof:DR02~DR01",
                           "resolution": "open"}]}
        item = {"requirement_a": "DR02", "requirement_b": "DR01", "correlation": "weak_positive", "rationale": "r"}
        rec = g2_targeted.validate({"roof": [item]}, base, req, [])
        self.assertTrue(g2_targeted.correlation_only(rec))
        self.assertTrue(g2_targeted.covered(req["issues"][0], rec))
        for bad in ({"roof": [dict(item, correlation=None)]}, {"roof": [dict(item, correlation="strong_positive")]},
                    {"roof": [dict(item, correlation="strong")]}, {"roof": [dict(item, instruction="i")]},
                    {"roof": [dict(item, rationale=" ")]},
                    {"roof": [item], "relations": [{"requirement_id": "DR01", "need_id": "UR01", "strength": 0,
                                                    "rationale": "r"}]}):
            with self.assertRaises(g2_targeted.G2RevisionError, msg=str(bad)):
                g2_targeted.validate(bad, base, req, [{"need_id": "UR01"}])
        self.assertFalse(g2_targeted.correlation_only(
            {"relations": [], "requirements": [], "roof": [{"requirement_a": "DR01", "requirement_b": "DR02",
                                                           "instruction": "i", "rationale": "r"}]}))
        env, log = g2_targeted.apply_correlation_only(base, rec, "human/G2/revision@v8")
        self.assertEqual(base["roof"][0]["correlation"], "strong_positive")  # the base is not touched
        self.assertEqual(env["roof"][0], dict(base["roof"][0], correlation="weak_positive"))
        self.assertEqual(env["uncertainties"][0], "u")
        self.assertIn("human/G2/revision@v8", env["uncertainties"][1])
        self.assertEqual(ev.pii_flags(env["uncertainties"][1]), [])  # the note never blocks an agent packet
        # an engine note that names a request ID (live C run, 0.4.6 before this fix) is made review-safe
        old = "[engine] 屋頂 DR02~DR12 的 correlation 依 G2 人工決定（REQ-G2-20261110T034251-b62885）由 a 改為 b"
        self.assertEqual(ev.pii_flags(old), ["long_digit_sequence"])
        self.assertEqual(ev.pii_flags(g2_targeted.review_safe(old)), [])
        self.assertIn("REQ-(engine id)", g2_targeted.review_safe(old))
        agent_line = "REQ-G2-20261110T034251-b62885 mentioned by an agent"
        self.assertEqual(g2_targeted.review_safe(agent_line), agent_line)  # only [engine] lines are touched
        self.assertEqual(log[0]["applied_by"], "engine")
        self.assertIn("set correlation weak_positive", g2_targeted.revision_notes(rec)[0])

    def test_roof_correlation_fidelity(self):
        rec = {"relations": [], "requirements": [],
               "roof": [{"requirement_a": "DR02", "requirement_b": "DR01", "correlation": "weak_positive",
                         "rationale": "r"}]}
        good = copy.deepcopy(self.BASE)
        good["roof"][0]["correlation"] = "weak_positive"
        self.assertEqual(g2_targeted.check_fidelity(self.BASE, good, rec, self.NEEDS), [])
        self.assertIn("ROOF_CHANGED",  # without the decision the same change is caught
                      {c for c, _, _ in g2_targeted.check_fidelity(self.BASE, good, self.REC, self.NEEDS)})
        cases = {"ADJUDICATION_NOT_APPLIED": lambda g: g["roof"][0].update(correlation="weak_negative"),
                 "ROOF_CHANGED": lambda g: g["roof"][0].update(rationale="reworded"),
                 "UNADJUDICATED_RELATION_CHANGED": lambda g: g["requirements"][0]["relations"][0].update(strength=7)}
        for code, edit in cases.items():
            g = copy.deepcopy(good)
            edit(g)
            self.assertIn(code, {c for c, _, _ in g2_targeted.check_fidelity(self.BASE, g, rec, self.NEEDS)}, code)
        for edit in (lambda g: g["roof"][0].update(evidence_ids=[]), lambda g: g["roof"][0].update(status="abstain")):
            g = copy.deepcopy(good)
            edit(g)
            self.assertIn("ROOF_CHANGED", {c for c, _, _ in g2_targeted.check_fidelity(self.BASE, g, rec, self.NEEDS)})

    def test_restore_engine_notes(self):
        base = ["a", "[engine] n1 REQ-G2-20261110T034251-b62885", "b", "[engine] n2"]
        safe = g2_targeted.review_safe(base[1])
        # echoed (review-safe) notes return verbatim in place; dropped ones follow; agent-made ones go
        self.assertEqual(g2_targeted.restore_engine_notes(base, ["x", safe, "y", "[engine] forged"]),
                         ["x", base[1], "y", base[3]])
        self.assertEqual(g2_targeted.restore_engine_notes(base, []), [base[1], base[3]])
        self.assertEqual(g2_targeted.restore_engine_notes(["a"], ["x"]), ["x"])
        self.assertEqual(g2_targeted.review_safe_tree({"k": [base[1], {"z": base[1]}], "n": 3}),
                         {"k": [safe, {"z": safe}], "n": 3})
