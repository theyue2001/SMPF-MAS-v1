"""Engine 0.4.5: Q-2 checklist QC and Q-3 change-impact QC (RD-Q2/RD-Q3-20261109).

- Q-2: every semantic-QC packet carries the stage-specific checklist (prompt v4); a
  review whose per-item ledger is incomplete is not a completed review, so the gate
  treats it as not performed.
- Q-3: between revisions only changed and affected items are reviewed; before the
  gate can pass, the current output gets its own complete full-scope review that
  sees no earlier QC result except findings a person explicitly accepted.
- Nothing is waived or approved automatically; gate thresholds are untouched.
Synthetic pilot case only."""
import json
from pathlib import Path

from smpf_mas import qc_scope
from smpf_mas.agents.backends import ClaudeCodeTaskBackend
from smpf_mas.agents.quality import QualityChecker
from smpf_mas.util import read_json

from tests import test_g2_targeted as e1
from tests.helpers import SYN, TmpCase, decide
from tests.test_phase3_claude_code import fixture_answer

IMPACT_FINDING = {"subject": "DR02", "code": "VAGUE_REQUIREMENT", "evidence_ids": [],
                  "message": "DR02 still has an unverifiable clause after the revision (synthetic finding)"}


class QCDriver(e1.G2Driver):
    """G2 stand-in that can add a finding to impact-scope reviews and records every QC packet."""

    def __init__(self, impact_findings=None):
        super().__init__()
        self.impact_findings = impact_findings

    def answer(self, pending):
        rest = []
        for t in pending:
            pk = read_json(t["packet_path"])
            if pk["task"] == "semantic_qc" and pk["inputs"].get("review_scope") == "impact" and self.impact_findings:
                self.packets.append(pk)
                ans = fixture_answer(SYN[0], pk, {"G2": self.impact_findings})
                self.impact_findings = None
                Path(pk["output_path"]).write_text(json.dumps(ans, ensure_ascii=False), encoding="utf-8")
            else:
                rest.append(t)
        super().answer(rest)

    def qc_packets(self, gate="G2"):
        return [p for p in self.packets if p["task"] == "semantic_qc" and p["inputs"]["gate_id"] == gate]


class Base(TmpCase):
    def to_g2(self, drv):
        t = e1.TestG2TargetedRevision()
        t.tmp, t.runs = self.tmp, self.runs
        case, run = self.mas(SYN[0], config={"semantic_qc": True}, backend=ClaudeCodeTaskBackend())
        st = run.advance()
        for _ in range(30):
            if st["status"] == "awaiting_agent":
                drv.answer(st["pending_tasks"])
                st = run.advance()
            elif st["phase"] == "G1":
                decide(run, "accept")
                st = run.advance()
            else:
                break
        self.assertEqual((st["phase"], st["status"]), ("G2", "awaiting_human"))
        return case, run

    def settle(self, run, drv):
        st = run.advance()
        while st["status"] == "awaiting_agent" and st["phase"] in ("stage2", "G2"):
            drv.answer(st["pending_tasks"])
            st = run.advance()
        return st

    @staticmethod
    def qc(run, gate="G2"):
        return run.ctx.memory.view("human").get(f"gate/{gate}/semantic_qc")


class TestChecklistQC(Base):
    def test_first_review_is_full_with_stage_checklist_and_prompt_v4(self):
        drv = QCDriver()
        case, run = self.to_g2(drv)
        pk = drv.qc_packets()[0]
        out = run.ctx.memory.view("human").get("stage2/requirements")
        self.assertEqual(pk["inputs"]["review_scope"], "full")
        self.assertEqual(pk["inputs"]["checklist_version"], qc_scope.CHECKLIST_VERSION)
        self.assertEqual([c["item_id"] for c in pk["inputs"]["checklist"]],
                         [c["item_id"] for c in qc_scope.checklist_items("G2", out)])
        self.assertIn("checklist_results", pk["output_schema"]["required"])
        self.assertIn("/semantic_qc@v5+", pk["prompt_version"])
        self.assertIn("Checks per item `type`", pk["instructions"])
        rec = self.qc(run)
        self.assertTrue(QualityChecker.qualifies_for_approval(rec))
        self.assertEqual(rec["coverage"]["required"], len(pk["inputs"]["checklist"]))

    def test_incomplete_ledger_is_not_performed_and_a_retry_is_a_new_packet(self):
        case, run = self.mas(SYN[0], config={"semantic_qc": True}, backend=ClaudeCodeTaskBackend())
        st, cut = run.advance(), {"n": 0}
        while st["status"] == "awaiting_agent":
            for t in st["pending_tasks"]:
                pk = read_json(t["packet_path"])
                ans = fixture_answer(SYN[0], pk)
                if pk["task"] == "semantic_qc" and cut["n"] == 0:
                    cut["n"] += 1
                    ans["checklist_results"] = ans["checklist_results"][:-1]  # one item left unchecked
                Path(pk["output_path"]).write_text(json.dumps(ans, ensure_ascii=False), encoding="utf-8")
            st = run.advance()
        self.assertEqual((st["phase"], st["status"]), ("G1", "awaiting_human"))
        rec = self.qc(run, "G1")
        self.assertEqual(rec["status"], "incomplete")
        self.assertEqual(len(rec["coverage"]["missing"]), 1)
        req = run.requests()[0]
        self.assertEqual({i["code"] for i in req["issues"] if i["resolution"] == "open"}, {"SEMANTIC_QC_NOT_PERFORMED"})
        self.assertIn("coverage incomplete", next(i["message"] for i in req["issues"]))
        run.retry_semantic_qc(req["request_id"], "subagent left a checklist item without a verdict")
        st = run.advance()
        pk = read_json(st["pending_tasks"][0]["packet_path"])
        self.assertEqual((pk["task"], pk["inputs"]["review_run"]), ("semantic_qc", 2))
        Path(pk["output_path"]).write_text(json.dumps(fixture_answer(SYN[0], pk), ensure_ascii=False), encoding="utf-8")
        st = run.advance()
        self.assertTrue(QualityChecker.qualifies_for_approval(self.qc(run, "G1")))
        self.assertEqual(len(run.ctx.memory.get("human", case.case_id, "human/decisions") or []), 0)  # nobody decided

    def test_only_a_complete_full_review_qualifies(self):
        full = {"status": "completed", "scope": "full", "coverage": {"complete": True}}
        self.assertTrue(QualityChecker.qualifies_for_approval(full))
        for bad in ({"status": "completed", "findings": []},                      # pre-0.4.5 record
                    dict(full, scope="impact"), dict(full, status="incomplete"),
                    dict(full, coverage={"complete": False})):
            self.assertFalse(QualityChecker.qualifies_for_approval(bad))


class TestChangeImpactQC(Base):
    def test_impact_review_then_complete_independent_review_before_the_gate_passes(self):
        drv = QCDriver()
        case, run = self.to_g2(drv)
        n0 = len(drv.qc_packets())
        decide(run, "request_revision", target_stage="stage2", payload=e1.revision())
        st = self.settle(run, drv)
        impact, full = drv.qc_packets()[n0:]
        all_items = [c["item_id"] for c in qc_scope.checklist_items("G2", run.ctx.memory.view("human").get("stage2/requirements"))]
        self.assertEqual(impact["inputs"]["review_scope"], "impact")
        self.assertIn("DR02", impact["inputs"]["change_impact"]["changed_items"])  # reworded DR
        self.assertLess(len(impact["inputs"]["checklist"]), len(all_items))
        self.assertTrue(all(c["reasons"] for c in impact["inputs"]["checklist"]))
        self.assertEqual(full["inputs"]["review_scope"], "full")
        self.assertEqual([c["item_id"] for c in full["inputs"]["checklist"]], all_items)
        self.assertNotIn("change_impact", full["inputs"])
        # independent: no earlier QC output reaches it (only findings a person accepted, none here)
        self.assertEqual(full["inputs"]["human_adjudication"]["accepted_findings"], [])
        for k in ("checklist_results", "coverage", "findings", "verdict_by_item"):
            self.assertNotIn(f'"{k}"', json.dumps(full["inputs"]))
        self.assertNotIn(st["phase"], ("stage2", "G2"))  # passed only after the full review
        self.assertTrue(QualityChecker.qualifies_for_approval(self.qc(run)))
        rep = run.ctx.memory.view("human").get("gate/G2/report")
        self.assertEqual(rep["decision"], "pass")

    def test_impact_findings_go_to_the_person_and_nothing_is_waived(self):
        drv = QCDriver(impact_findings=[IMPACT_FINDING])
        case, run = self.to_g2(drv)
        n0 = len(drv.qc_packets())
        waivers = dict(run.ctx.memory.view("human").get("workflow/waivers") or {})
        decide(run, "request_revision", target_stage="stage2", payload=e1.revision())
        st = self.settle(run, drv)
        self.assertEqual((st["phase"], st["status"]), ("G2", "awaiting_human"))
        self.assertEqual([p["inputs"]["review_scope"] for p in drv.qc_packets()[n0:]], ["impact"])  # no full yet
        open_ = [i for i in run.requests()[0]["issues"] if i["resolution"] == "open"]
        self.assertEqual({(i["code"], i["subject"]) for i in open_}, {("SEMANTIC_QC_VAGUE_REQUIREMENT", "DR02")})
        self.assertEqual(dict(run.ctx.memory.view("human").get("workflow/waivers") or {}), waivers)
        decide(run, "accept")  # the person accepts the finding explicitly
        st = self.settle(run, drv)
        scopes = [p["inputs"]["review_scope"] for p in drv.qc_packets()[n0:]]
        self.assertEqual(scopes, ["impact", "full"])
        accepted = drv.qc_packets()[-1]["inputs"]["human_adjudication"]["accepted_findings"]
        self.assertIn(IMPACT_FINDING["message"], json.dumps(accepted, ensure_ascii=False))
        self.assertNotIn(st["phase"], ("stage2", "G2"))


class TestQCCannotBeBypassed(TmpCase):
    """Researcher 2026-11-09: "Human approval cannot bypass required QC." A missing or
    incomplete semantic review cannot be accepted; only a retry (or new content) moves on."""

    def test_not_performed_is_not_waivable(self):
        from smpf_mas.workflow import DecisionError
        case, run = self.mas(SYN[0], config={"semantic_qc": True}, backend=ClaudeCodeTaskBackend())
        st, cut = run.advance(), {"n": 0}
        while st["status"] == "awaiting_agent":
            for t in st["pending_tasks"]:
                pk = read_json(t["packet_path"])
                ans = fixture_answer(SYN[0], pk)
                if pk["task"] == "semantic_qc" and cut["n"] == 0:
                    cut["n"] += 1
                    ans["checklist_results"] = []
                Path(pk["output_path"]).write_text(json.dumps(ans, ensure_ascii=False), encoding="utf-8")
            st = run.advance()
        req = run.requests()[0]
        np_ = [i for i in req["issues"] if i["code"] == "SEMANTIC_QC_NOT_PERFORMED"]
        self.assertEqual([i["waivable"] for i in np_], [False])
        with self.assertRaises(DecisionError):
            run.submit_decision({"request_id": req["request_id"], "decision": "accept", "issue_ids": [np_[0]["issue_id"]],
                                 "reviewer_id": "t1", "reviewer_role": "synthetic_test_reviewer",
                                 "rationale": "test", "channel": "test"})
        self.assertEqual(dict(run.ctx.memory.view("human").get("workflow/waivers") or {}), {})


class TestG3HumanRatingsAreQCed(TmpCase):
    """Researcher 2026-11-09: reissuing needs no redundant agent run, "but new SOC ratings
    must be checked before Gate approval". A P1 rating makes a new G3 review subject."""

    def test_human_rating_gets_a_review_and_no_stage3_agent_reruns(self):
        def edit(f):
            f["soc_assessments.json"][1]["ratings"]["meaningfulness"] = None
            f["soc_assessments.json"][1]["status"] = "abstain"
        folder = self.variant(SYN[0], "g3qc", edit)
        case, run = self.mas(folder, config={"semantic_qc": True}, backend=ClaudeCodeTaskBackend())
        packets = []

        def answer(st):
            for t in st["pending_tasks"]:
                pk = read_json(t["packet_path"])
                packets.append(pk)
                Path(pk["output_path"]).write_text(json.dumps(fixture_answer(folder, pk), ensure_ascii=False),
                                                   encoding="utf-8")

        st = run.advance()
        for _ in range(60):
            if st["status"] == "awaiting_agent":
                answer(st)
                st = run.advance()
            elif st["phase"] in ("G1", "G2"):
                decide(run, "accept")
                st = run.advance()
            else:
                break
        self.assertEqual((st["phase"], st["status"]), ("G3", "awaiting_human"))
        view = run.ctx.memory.view("human")
        self.assertNotIn("soc_review", view.get("gate/G3/semantic_qc")["subject_ref"])
        self.assertIn("provide_input", run.requests()[0]["allowed_decisions"])
        n = len(packets)
        dr02 = next(a for a in view.get("stage3/soc")["assessments"] if a["requirement_id"] == "DR02")
        decide(run, "provide_input", rationale="person supplies the abstained dimension (synthetic test)",
               payload={"soc_rating_review": [{"requirement_id": "DR02", "dimension": "meaningfulness", "rating": 4,
                                               "rationale": "synthetic test: human review",
                                               "evidence_ids": dr02["evidence_ids"][:1]}]})
        st = run.advance()
        while st["status"] == "awaiting_agent":
            answer(st)
            st = run.advance()
        new = packets[n:]
        self.assertEqual({p["task"] for p in new}, {"semantic_qc"})  # no Stage 3 agent rerun
        first = new[0]["inputs"]
        self.assertEqual([(r["requirement_id"], r["dimension"], r["rating"]) for r in first["human_soc_reviews"]],
                         [("DR02", "meaningfulness", 4)])
        a = next(x for x in first["stage_output"]["assessments"] if x["requirement_id"] == "DR02")
        self.assertEqual((a["ratings"]["meaningfulness"], sorted(a["human_reviews"])), (4, ["meaningfulness"]))
        self.assertEqual(new[-1]["inputs"]["review_scope"], "full")  # the complete pre-approval review
        rec = run.ctx.memory.view("human").get("gate/G3/semantic_qc")
        self.assertEqual(rec["subject_ref"]["soc_review"]["key"], "human/G3/soc_review")
        self.assertTrue(QualityChecker.qualifies_for_approval(rec))
        self.assertIsNone(dr02["ratings"]["meaningfulness"])  # agent output untouched; nothing filled
