"""G2 human-review report (read-only renderer, smpf_mas/g2_adjudication.py).

Synthetic pilot case in a temp dir, driven to an open G2 gate_issues request with
missing k_i, a DR flagged needs_review, a not-evaluated (null) relation cell, a
roof pair needing review, a reported conflict and an advisory semantic-QC finding.
The renderer must list every open issue, quote evidence verbatim, never show null
as 0, propose no k_i, and change nothing in the run except op=read access rows."""
import hashlib
import json
import sqlite3
from pathlib import Path

from smpf_mas import g2_adjudication as g2
from smpf_mas.agents.backends import ClaudeCodeTaskBackend
from smpf_mas.cases import load_case
from smpf_mas.util import read_json
from smpf_mas.workflow import MASRun

from tests.helpers import SYN, TmpCase, submit_output
from tests.test_phase3_claude_code import fixture_answer

QC_FINDING = {"subject": "DR01", "code": "RELATION_DOUBT", "evidence_ids": ["E002"],
              "message": "DR01 x UR02 is 1 but the DR text does not address UR02 (synthetic finding)"}
CONFLICT = {"kind": "interpretation_dispute", "description": "DR01 and DR03 may pull in opposite directions (synthetic)",
            "evidence_ids": ["E001", "E003"], "subjects": ["UR01", "DR01", "DR03"]}
CLUE = {"clue_id": "CL01", "evidence_ids": ["E001", "E009"], "text": "synthetic need clue"}
CLUE_RATING = {"need_id": "CL01", "score": 4, "source_or_protocol": "synthetic clue rating (test only)",
               "provenance": "synthetic_fixture", "rater_role": "synthetic", "rated_at": "synthetic"}


class G2Driver:
    """Answers packets from the synthetic fixture, then disturbs the QFD answer."""

    def __init__(self, folder):
        self.folder = folder

    def answer(self, pending):
        for t in pending:
            pk = read_json(t["packet_path"])
            ans = fixture_answer(self.folder, pk, {"G2": [QC_FINDING]})
            if pk["task"] == "translate_qfd":  # 0.5.0 contract: the agent answers for every unrated UR (here: abstains)
                ans["importance_proposals"] = [
                    {"need_id": n, "candidate_score": None, "evidence_ids": [], "rationale": "",
                     "score_source": "ai_estimate", "status": "abstain",
                     "uncertainty_note": "synthetic stand-in: no importance judgement", "rubric_anchor": None}
                    for n in pk["inputs"]["importance_needed_for"]]
            if pk["task"] == "translate_qfd":
                reqs = {r["requirement_id"]: r for r in ans["requirements"]}
                reqs["DR01"]["status"] = "needs_review"
                reqs["DR02"]["status"] = "needs_review"
                for rel in reqs["DR02"]["relations"]:
                    if rel["need_id"] == "UR03":
                        rel.update(strength=None, direction="undetermined")
                reqs["DR02"]["linked_need_ids"] = [x for x in reqs["DR02"]["linked_need_ids"] if x != "UR03"]
                ans["roof"] = [{"requirement_a": "DR01", "requirement_b": "DR03", "correlation": "weak_negative",
                                "rationale": "synthetic roof rationale", "evidence_ids": ["E001"],
                                "status": "needs_review"}]
                ans["conflicts"] = [CONFLICT]
                ans["uncertainties"] = ["DR02 x UR03 left null: synthetic uncertainty"]
            submit_output(pk, json.dumps(ans, ensure_ascii=False), encoding="utf-8")


def state_digest(run_dir: Path) -> dict:
    """run.json and log hashes; memory tables except `access`; the access rows."""
    db = sqlite3.connect(f"file:{(run_dir / 'memory.sqlite').as_posix()}?mode=ro", uri=True)
    try:
        tables = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        h = hashlib.sha256()
        for t in tables:
            if t in ("access", "sqlite_sequence"):
                continue
            for row in db.execute(f"SELECT * FROM {t} ORDER BY rowid"):
                h.update(repr(row).encode("utf-8"))
    finally:
        db.close()
    from smpf_mas.memory import read_access_log  # 0.14.0: legacy table + memory_access.sqlite sidecar
    access = [(a["id"], a["op"]) for a in read_access_log(run_dir / "memory.sqlite")]
    return {"run.json": hashlib.sha256((run_dir / "run.json").read_bytes()).hexdigest(),
            "log": hashlib.sha256((run_dir / "execution_log.jsonl").read_bytes()).hexdigest(),
            "tables": h.hexdigest(), "access": access}


class TestG2Report(TmpCase):
    def _to_g2(self):
        case = load_case(SYN[0])
        case.importance_records = [CLUE_RATING]  # rated as a need clue only: no UR has k_i (OD-5)
        case.need_clues = [CLUE]
        run = MASRun.create(case, "B1", ClaudeCodeTaskBackend(), {"semantic_qc": True}, self.runs)
        drv = G2Driver(SYN[0])
        st = run.advance()
        while st["status"] == "awaiting_agent":
            drv.answer(st["pending_tasks"])
            st = run.advance()
        self.assertEqual((st["phase"], st["status"]), ("G2", "awaiting_human"))
        req = run.requests()[0]
        self.assertEqual((req["gate_id"], req["kind"]), ("G2", "gate_issues"))
        return case, run, req

    def test_report_lists_every_open_issue_grouped_by_subject(self):
        case, run, req = self._to_g2()
        md, ws = g2.render_report(run, req)
        codes = {i["code"] for i in req["issues"] if i["resolution"] == "open"}
        self.assertTrue({"IMPORTANCE_AI_ABSTAIN", "REQUIREMENT_NEEDS_REVIEW", "RELATION_NOT_EVALUATED",
                         "ROOF_NEEDS_REVIEW", "AGENT_REPORTED_CONFLICT", "SEMANTIC_QC_RELATION_DOUBT"} <= codes)
        for i in req["issues"]:
            if i["resolution"] == "open":
                self.assertIn(i["issue_id"], md, i["code"])
        listed = {x for sect in ws["item_decisions"].values() for e in sect for x in e.get("issue_ids", [e.get("issue_id")])}
        listed |= {next(i["issue_id"] for i in req["issues"] if i["code"] == "IMPORTANCE_AI_ABSTAIN" and i["subject"] == r["need_id"])
                   for r in ws["provide_input_payload"]["importance_records"]}
        self.assertEqual(listed, {i["issue_id"] for i in req["issues"] if i["resolution"] == "open"})
        self.assertEqual([e["requirement_id"] for e in ws["item_decisions"]["requirements"]], ["DR01", "DR02"])
        self.assertEqual([(e["requirement_id"], e["need_id"]) for e in ws["item_decisions"]["relations"]],
                         [("DR02", "UR03")])
        self.assertEqual([(e["requirement_a"], e["requirement_b"]) for e in ws["item_decisions"]["roof"]],
                         [("DR01", "DR03")])
        self.assertEqual(len(ws["item_decisions"]["conflicts"]), 1)
        ev = {e["evidence_id"]: e for e in run.ctx.memory.get("human", case.case_id, "input/evidence")}
        for eid in ("E001", "E002", "E003"):  # verbatim evidence
            self.assertIn(ev[eid]["text"].replace("|", "／"), md)
        self.assertIn(QC_FINDING["message"], md)  # semantic QC quoted verbatim
        self.assertIn("advisory", md)
        self.assertIn(g2.E1_NOTE, md)

    def test_null_is_never_shown_as_zero(self):
        case, run, req = self._to_g2()
        md, ws = g2.render_report(run, req)
        cell = ws["item_decisions"]["relations"][0]
        self.assertIsNone(cell["strength"])
        self.assertIsNone(cell["current_strength"])
        self.assertIn(f"### DR02 × UR03（目前 {g2.NULL_TEXT}）", md)
        dr02 = md.split("### DR02（")[1].split("\n### ")[0]
        ur03_row = next(line for line in dr02.splitlines() if line.startswith("| UR03 |"))
        self.assertIn(g2.NULL_TEXT, ur03_row)
        self.assertNotIn("| 0 |", ur03_row)
        self.assertIn("DR01×UR02 目前 1", md)  # QC-mentioned cell, current value shown

    def test_importance_reference_only_and_no_k_proposed(self):
        case, run, req = self._to_g2()
        md, ws = g2.render_report(run, req)
        self.assertIn("OD-5 未決：不自動對映，僅供參考", md)
        ur01 = md.split("### UR01：")[1].split("\n### ")[0]
        self.assertIn("| CL01 |", ur01)  # clue evidence E001 overlaps UR01's evidence
        row = next(line for line in ur01.splitlines() if line.startswith("| CL01 |"))
        self.assertIn("| E001 |", row)
        self.assertIn("E009", row)  # the clue's other evidence, not overlapping
        ur02 = md.split("### UR02：")[1].split("\n### ")[0]
        self.assertNotIn("| CL01 |", ur02)
        recs = ws["provide_input_payload"]["importance_records"]
        self.assertEqual([r["need_id"] for r in recs], ["UR01", "UR02", "UR03"])
        self.assertTrue(all(r["score"] is None for r in recs))

    def test_options_follow_the_engine_rules(self):
        case, run, req = self._to_g2()
        md, _ = g2.render_report(run, req)
        cell = md.split("### DR02 × UR03")[1].split("\n### ")[0].split("\n## ")[0]
        self.assertNotIn("`accept`", cell)  # RELATION_NOT_EVALUATED is not waivable
        self.assertIn("不可接受（豁免無效）：RELATION_NOT_EVALUATED", cell)
        self.assertIn("`explicitly_not_evaluate`（subjects DR02）", cell)
        self.assertIn("`request_revision`", cell)
        self.assertIn("OD-6", cell)
        ur = md.split("### UR01：")[1].split("\n### ")[0]
        self.assertIn("`provide_input`", ur)
        self.assertIn("OD-19", ur)
        with self.assertRaises(ValueError):
            g2.render_report(run, dict(req, gate_id="G1"))

    def test_rendering_changes_nothing_but_read_access_rows(self):
        case, run, req = self._to_g2()
        rd = run.run_dir
        before = state_digest(rd)
        g2.render_report(run, req)
        after = state_digest(rd)
        for k in ("run.json", "log", "tables"):
            self.assertEqual(before[k], after[k], k)
        new = after["access"][len(before["access"]):]
        self.assertTrue(new)
        self.assertEqual({op for _, op in new}, {"read"})

    def test_importance_payload_is_accepted_by_the_existing_engine(self):
        case, run, req = self._to_g2()
        _, ws = g2.render_report(run, req)
        recorded = {n["need_id"]: n["importance"] for n in read_json(SYN[0] / "structured_needs.json")}
        payload = json.loads(json.dumps(ws["provide_input_payload"]))
        for r in payload["importance_records"]:  # scores from the synthetic fixture's own ratings
            r.update(score=recorded[r["need_id"]], source_or_protocol="synthetic_01 fixture importance (test only)")
        run.submit_decision({"request_id": req["request_id"], "decision": "provide_input", "payload": payload,
                             "reviewer_id": "t1", "reviewer_role": "synthetic_test_reviewer", "rationale": "test",
                             "channel": "test"})
        st = run.advance()
        self.assertEqual((st["phase"], st["status"]), ("G2", "awaiting_human"))
        codes = {i["code"] for i in run.requests()[0]["issues"] if i["resolution"] == "open"}
        self.assertNotIn("IMPORTANCE_MISSING", codes)
        self.assertIn("RELATION_NOT_EVALUATED", codes)
        stored = run.ctx.memory.get("human", case.case_id, "human/importance")
        self.assertEqual({r["provenance"] for r in stored}, {"human_entry"})
