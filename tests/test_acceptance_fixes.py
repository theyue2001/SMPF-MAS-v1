"""Engine 0.3.0: fixes for the four issues found in the 2026-11-09 acceptance run.

1. approvals superseded by a revision are marked (memory + hash-chained log)
2. conflict entries are structured; "no conflict" entries go back to the agent
3. every human decision carries provenance; Claude Code transcriptions quote
   the person's instruction and its SHA-256
4. classification instability: alternatives force needs_review; optional
   independent replicates on identical inputs are compared at G1
"""
import json
from pathlib import Path

from smpf_mas.agents.backends import ClaudeCodeTaskBackend
from smpf_mas.agents.domain import compare_replicates, normalize_conflicts, normalize_needs_payload
from smpf_mas.agents.backends import BackendResult
from smpf_mas.cases import load_case
from smpf_mas.reviewer import review_until_blocked
from smpf_mas.runs import next_actions
from smpf_mas.util import read_json, sha256_text
from smpf_mas.views import approved_requirements, current_approval
from smpf_mas.workflow import DecisionError, MASRun

from tests.helpers import SYN, SYN_CONFIG, TmpCase, decide, log_events, open_codes, test_decision
from tests.test_phase3_claude_code import Driver, fixture_answer


def _result(payload, provenance="claude_code_subagent"):
    return BackendResult(payload, "m", "p", provenance)


class TestSupersededApprovals(TmpCase):
    def test_revision_marks_downstream_approvals_superseded(self):
        case, run = self.mas(SYN[0], config=read_json(SYN_CONFIG))
        review_until_blocked(run, case)  # stops at G4: method decision is the team's
        v = run.ctx.memory.view("human")
        self.assertEqual(run.state()["phase"], "G4")
        g2_before = run.ctx.memory.get_entry("human", case.case_id, "approved/G2")["version"]
        decide(run, "request_revision", target_stage="stage2", rationale="test: redo QFD")
        for g in ("G2", "G3"):
            ap = v.get(f"approved/{g}")
            self.assertTrue(ap["superseded"], g)
            self.assertIsNone(current_approval(v, g))
        self.assertEqual(v.get("approved/G2")["superseded_ref"]["version"], g2_before)
        self.assertIsNotNone(current_approval(v, "G1"))  # earlier gate untouched
        self.assertEqual(approved_requirements(v), ([], None))  # nothing downstream reads stale approvals
        ev = log_events(run, "approval_superseded")
        self.assertEqual(sorted(e["gate_id"] for e in ev), ["G2", "G3"])
        self.assertTrue(all(e["details"]["request_id"] for e in ev))
        self.assertTrue(run.ctx.log.verify()[0])
        # the old approval is still readable for audit
        self.assertFalse(v.get("approved/G2", g2_before).get("superseded", False))
        review_until_blocked(run, case)  # stage 2 again, G2/G3 re-pass
        self.assertIsNotNone(current_approval(v, "G2"))
        self.assertGreater(run.ctx.memory.get_entry("human", case.case_id, "approved/G2")["version"], g2_before + 1)

    def test_reconciliation_repairs_runs_without_markers_and_is_idempotent(self):
        case, run = self.mas(SYN[0], config=read_json(SYN_CONFIG))
        review_until_blocked(run, case)
        done = run.reconcile_approvals({"phase": "stage2"})  # what a pre-0.3.0 revision left behind
        self.assertEqual(done, ["G2", "G3"])
        self.assertEqual(run.reconcile_approvals({"phase": "stage2"}), [])
        self.assertEqual(run.reconcile_approvals({"phase": "completed"}), [])


class TestStructuredConflicts(TmpCase):
    def test_normalize_conflicts(self):
        ok = {"kind": "evidence_contradiction", "description": "E001 wants fewer reminders, E004 more",
              "evidence_ids": ["E001", "E004"], "subjects": ["UR01"]}
        out, errs = normalize_conflicts([ok], strict=True)
        self.assertEqual(errs, [])
        self.assertIn("[evidence_contradiction] UR01 | E001,E004 |", out[0])
        bad = [
            "plain string",
            {"kind": "other", "description": "No contradictions were found among E001, E002 and E003.",
             "evidence_ids": ["E001"], "subjects": []},
            {"kind": "other", "description": "未發現證據之間的矛盾", "evidence_ids": ["E001"], "subjects": []},
            {"kind": "other", "description": "None", "evidence_ids": ["E001"], "subjects": []},
            {"kind": "evidence_contradiction", "description": "x", "evidence_ids": ["E001"], "subjects": []},
            {"kind": "interpretation_dispute", "description": "x", "evidence_ids": [], "subjects": []},
            {"kind": "made_up", "description": "x", "evidence_ids": ["E001"], "subjects": []},
        ]
        out, errs = normalize_conflicts(bad, strict=True)
        self.assertEqual(out, [])
        self.assertEqual(len(errs), len(bad))
        self.assertTrue(all(e.startswith("BACKEND_OUTPUT_INVALID:") for e in errs))
        # pre-authored fixture files keep legacy string conflicts
        self.assertEqual(normalize_conflicts(["legacy"], strict=False), (["legacy"], []))
        # a genuine dispute is kept
        dispute = {"kind": "interpretation_dispute", "description": "E003 supports reflective or behavioral",
                   "evidence_ids": ["E003"], "subjects": ["UR03"]}
        self.assertEqual(len(normalize_conflicts([dispute], strict=True)[0]), 1)

    def test_no_conflict_entry_returns_to_agent_instead_of_escalating(self):
        folder = SYN[0]

        class NoConflictOnce(Driver):
            injected = False

            def answer_pending(self, pending):
                for t in pending:
                    pk = read_json(t["packet_path"])
                    self.packets.append(pk)
                    ans = fixture_answer(self.folder, pk)
                    if pk["task"] == "structure_needs" and not NoConflictOnce.injected:
                        NoConflictOnce.injected = True
                        ans["conflicts"] = [{"kind": "other", "subjects": [], "evidence_ids": ["E001", "E002"],
                                             "description": "No contradictions were found among E001-E003."}]
                    Path(pk["output_path"]).write_text(json.dumps(ans), encoding="utf-8")

        case, run = self.mas(folder, backend=ClaudeCodeTaskBackend())
        drv = NoConflictOnce(folder)
        for _ in range(12):
            st = run.advance()
            if st["status"] != "awaiting_agent":
                break
            drv.answer_pending(st["pending_tasks"])
        self.assertEqual([p["attempt"] for p in drv.packets if p["task"] == "structure_needs"], [1, 2])
        self.assertTrue(any("no conflict" in n for p in drv.packets if p["attempt"] == 2 for n in p["revision_notes"]))
        self.assertNotIn("AGENT_REPORTED_CONFLICT", open_codes(run))


class TestDecisionProvenance(TmpCase):
    def _at_request(self):
        case, run = self.mas(SYN[0])
        run.advance()
        self.assertEqual(run.state()["status"], "awaiting_human")
        return case, run

    def test_transcription_requires_quoted_instruction(self):
        case, run = self._at_request()
        n = len(run.ctx.memory.get("human", case.case_id, "human/decisions") or [])
        with self.assertRaises(DecisionError):
            decide(run, "pause", channel="claude_code_transcription")
        with self.assertRaises(DecisionError):
            decide(run, "pause", channel="claude_code_transcription",
                   provenance={"recorded_by": "claude_code_on_user_instruction", "instruction_source": "guess",
                               "instruction_text": "pause it"})
        with self.assertRaises(DecisionError):
            decide(run, "pause", channel=None)
        with self.assertRaises(DecisionError):  # a transcription cannot claim to be typed by a human
            decide(run, "pause", channel="claude_code_transcription",
                   provenance={"recorded_by": "human_via_terminal", "instruction_text": "x",
                               "instruction_source": "chat_message"})
        self.assertEqual(len(run.ctx.memory.get("human", case.case_id, "human/decisions") or []), n)
        text = "1. PAUSE runs A, B, and C at G1."
        decide(run, "pause", channel="claude_code_transcription",
               provenance={"recorded_by": "claude_code_on_user_instruction", "instruction_source": "chat_message",
                           "instruction_text": text})
        rec = run.ctx.memory.get("human", case.case_id, "human/decisions")[-1]
        self.assertEqual(rec["provenance"]["instruction_sha256"], sha256_text(text))
        self.assertEqual(rec["provenance"]["research_status"], "synthetic_test_only: not a research approval")
        ev = log_events(run, "human_decision")[-1]
        self.assertEqual(ev["details"]["provenance"]["recorded_by"], "claude_code_on_user_instruction")

    def test_default_provenance_per_channel(self):
        case, run = self._at_request()
        decide(run, "pause", channel="test")
        self.assertEqual(run.ctx.memory.get("human", case.case_id, "human/decisions")[-1]["provenance"]["recorded_by"],
                         "automated_test")

    def test_synthetic_reviewer_refused_on_real_case(self):
        def make_real(files):
            cfg = files["run_config.json"]
            cfg["type"] = "PILOT_REAL_TEST_DOUBLE"
            cfg["authorization"] = {"deidentified": True, "research_use_approved": True,
                                    "external_ai_processing_approved": False, "verified_by": "test",
                                    "verified_at": None}
        folder = self.variant(SYN[0], "real_double", make_real)
        case, run = self.mas(folder, provenance="human_authored")
        run.advance()
        self.assertEqual(case.case_type, "real")
        with self.assertRaises(DecisionError):
            decide(run, "pause")  # reviewer_role synthetic_test_reviewer


class TestClassificationStability(TmpCase):
    def test_listed_alternative_forces_needs_review(self):
        need = {"need_id": "UR03", "text": "t", "experience_level": "reflective", "design_category": "function",
                "evidence_ids": ["E003"], "status": "proposed", "case_id": "X"}
        payload = {"needs": [need], "uncertainties": [], "conflicts": [], "status": "proposed",
                   "dedup_review": {"performed": True, "merges": [], "splits": [], "note": None},
                   "classification_review": [{"need_id": "UR03", "alternatives": [
                       {"experience_level": "behavioral", "design_category": "use", "reason": "weekly routine"}]}]}
        env = normalize_needs_payload(_result(payload), "X")
        self.assertEqual(env["needs"][0]["status"], "needs_review")
        self.assertTrue(any("alternative primary" in u for u in env["uncertainties"]))
        payload["classification_review"] = []
        self.assertEqual(normalize_needs_payload(_result(payload), "X")["needs"][0]["status"], "proposed")

    def test_compare_replicates(self):
        def env(*needs):
            return {"needs": [dict(zip(("need_id", "experience_level", "design_category", "evidence_ids", "status"), n))
                              for n in needs]}
        a = env(("UR01", "behavioral", "use", ["E001"], "proposed"), ("UR02", "reflective", "function", ["E002"], "proposed"))
        b = env(("UR01", "behavioral", "use", ["E001"], "proposed"), ("UR07", "behavioral", "function", ["E002"], "needs_review"),
                ("UR08", "visceral", "form", ["E009"], "proposed"))
        rep = compare_replicates([a, b])
        fields = sorted((d["need_id"] or "", d["field"]) for d in rep["disagreements"])
        self.assertEqual(fields, [("", "structure"), ("UR02", "experience_level"), ("UR02", "status")])
        self.assertEqual(compare_replicates([a, a])["disagreements"], [])

    def test_replicates_write_parallel_packets_and_escalate_disagreement(self):
        folder = SYN[0]

        class SecondReplicateDiffers(Driver):
            def answer_pending(self, pending):
                for t in pending:
                    pk = read_json(t["packet_path"])
                    self.packets.append(pk)
                    ans = fixture_answer(self.folder, pk)
                    if pk["task"] == "structure_needs" and pk["replicate"] == 2:
                        ans["needs"][1]["design_category"] = "emotion"
                    Path(pk["output_path"]).write_text(json.dumps(ans), encoding="utf-8")

        case, run = self.mas(folder, config={"classification_replicates": 2}, backend=ClaudeCodeTaskBackend())
        drv = SecondReplicateDiffers(folder)
        st = run.advance()
        drv.answer_pending(st["pending_tasks"])  # context analysis
        st = run.advance()
        acts = next_actions(run.run_dir)["actions"]
        self.assertEqual([a["subagent"] for a in acts], ["smpf-need-structurer"] * 2)
        self.assertTrue(acts[1]["packet_path"].endswith("__r2\\task.json") or acts[1]["packet_path"].endswith("__r2/task.json"))
        pks = [read_json(a["packet_path"]) for a in acts]
        self.assertEqual(pks[0]["inputs_hash"], pks[1]["inputs_hash"])  # identical inputs
        drv.answer_pending(st["pending_tasks"])
        st = run.advance()
        self.assertEqual(st["status"], "awaiting_human")
        req = run.requests()[0]
        unstable = [i for i in req["issues"] if i["code"] == "CLASSIFICATION_UNSTABLE"]
        self.assertEqual([i["subject"] for i in unstable], ["UR02"])
        self.assertTrue(unstable[0]["waivable"])
        env = run.ctx.memory.get("human", case.case_id, "stage1/needs")
        self.assertEqual(env["needs"][1]["design_category"], "function")  # replicate 1 stays the proposal
        self.assertEqual(env["replicate_check"]["replicates"], 2)
        self.assertEqual(len(log_events(run, "backend_call")), 3)

    def test_condition_a_never_replicates(self):
        from smpf_mas.agents.domain import NeedStructurer
        case, run = self.mas(SYN[0], config={"classification_replicates": 3})
        self.assertEqual(NeedStructurer(run.ctx).replicates(), 3)
        self.assertEqual(NeedStructurer(run.ctx, "single_llm").replicates(), 1)


if __name__ == "__main__":
    import unittest
    unittest.main()
