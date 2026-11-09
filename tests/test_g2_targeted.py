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

    def __init__(self, roof=False):
        self.packets, self.tamper, self.roof = [], None, roof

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
                        if x["need_id"] == NULL_CELL[1]:
                            x.update(strength=None, direction="undetermined")
                    if self.roof:  # one roof item whose rationale overstates its evidence
                        ans["roof"] = [{"requirement_a": "DR01", "requirement_b": "DR02",
                                        "correlation": "weak_positive", "status": "proposed",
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
    def _to_g2(self, config=None, roof=False):
        case, run = self.mas(SYN[0], config=config or {}, backend=ClaudeCodeTaskBackend())
        drv = G2Driver(roof=roof)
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
