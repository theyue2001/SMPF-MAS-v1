"""Phase 3: Claude Code subagent task packets (no API), resumable runs,
advisory semantic QC, and the .claude project definitions."""
import json
import re
import unittest
from pathlib import Path

from smpf_mas.agents.backends import SUBAGENTS, ClaudeCodeTaskBackend, llm_output_schema
from smpf_mas.baseline import BaselineRun
from smpf_mas.cases import load_case
from smpf_mas.reviewer import review_until_blocked
from smpf_mas.runs import next_actions
from smpf_mas.util import ROOT, read_json
from smpf_mas.workflow import MASRun

from tests.helpers import (SYN, SYN_CONFIG, TmpCase, assert_matches_golden, decide, log_events, open_codes,
                           submit_output, test_decision)


def fixture_answer(folder: Path, packet: dict, findings=None) -> dict:
    """Plays the role of a Claude Code subagent for tests: answers a packet
    from the synthetic fixture files (statuses as proposals, no importance)."""
    task = packet["task"]
    if task == "context_analysis":
        ids = [e["evidence_id"] for e in packet["inputs"]["evidence"]]
        return {"case_id": packet["case_id"], "context_summaries": [
            {"context_id": "UNSPECIFIED", "evidence_ids": ids, "summary": "synthetic test summary"}],
            "risks": [], "uncertainties": [], "conflicts": [], "status": "proposed",
            "_meta": {"subagent": packet["subagent"], "notes": "test double"}}
    if task == "structure_needs":
        needs = read_json(folder / "structured_needs.json")
        for n in needs:
            n.update(status="proposed", importance=None)
        return {"case_id": packet["case_id"], "needs": needs, "uncertainties": [], "conflicts": [],
                "status": "proposed", "dedup_review": {"performed": True, "merges": [], "splits": [], "note": None}}
    if task == "translate_qfd":
        reqs = read_json(folder / "qfd_requirements.json")
        for r in reqs:
            r["status"] = "proposed"
        return {"case_id": packet["case_id"], "requirements": reqs, "roof": [], "mandatory_review_tags": [],
                "uncertainties": [], "conflicts": [], "status": "proposed"}
    if task == "evaluate_soc":
        soc = read_json(folder / "soc_assessments.json")
        for a in soc:
            a["status"] = "proposed"
        return {"case_id": packet["case_id"], "assessments": soc, "uncertainties": [], "conflicts": [],
                "status": "proposed"}
    if task == "semantic_qc":
        from smpf_mas.qc_scope import owner
        found = (findings or {}).get(packet["inputs"]["gate_id"], [])
        subjects = {f["subject"] for f in found}
        # 0.4.5 (Q-2): one verdict per checklist item; "finding" where a finding names the item or its DR
        ledger = [{"item_id": c["item_id"],
                   "verdict": "finding" if {c["item_id"], owner(c["item_id"])} & subjects else "ok"}
                  for c in packet["inputs"].get("checklist") or []]
        return {"gate_id": packet["inputs"]["gate_id"], "findings": found,
                "reviewed_subjects": [], "checklist_results": ledger, "status": "completed"}
    raise AssertionError(task)


class Driver:
    def __init__(self, folder, findings=None, bad_json_once=False, schema_invalid_once=False, malformed_once=None):
        self.folder, self.findings, self.bad = folder, findings, bad_json_once
        self.schema_invalid = schema_invalid_once
        self.malformed = malformed_once  # a readable JSON answer whose `needs` has the wrong shape
        self.packets = []

    def answer_pending(self, pending):
        for t in pending:
            pk = read_json(t["packet_path"])
            self.packets.append(pk)
            if self.bad and pk["task"] == "structure_needs":
                self.bad = False
                submit_output(pk, "{not json")  # unreadable: a technical failure (0.13.0, D07)
                continue
            if self.malformed is not None and pk["task"] == "structure_needs":
                bad, self.malformed = self.malformed, None
                submit_output(pk, json.dumps({"case_id": pk["case_id"], "needs": bad, "status": "proposed"}))
                continue
            if self.schema_invalid and pk["task"] == "structure_needs":
                self.schema_invalid = False  # readable JSON that misses required fields: returns to the agent
                submit_output(pk, json.dumps({"case_id": pk["case_id"], "needs": [{"need_id": "UR01"}],
                                              "status": "proposed"}))
                continue
            submit_output(pk, json.dumps(fixture_answer(self.folder, pk, self.findings), ensure_ascii=False))

    def drive(self, run, case, decision=None, loops=80):
        for _ in range(loops):
            st = run.advance() if isinstance(run, BaselineRun) else run.advance()
            status = st["status"]
            if status == "awaiting_agent":
                self.answer_pending(st.get("pending_tasks") or st.get("pending_agent_tasks"))
                continue
            if status == "awaiting_human":
                n = len(run.ctx.memory.get("human", case.case_id, "human/decisions") or [])
                review_until_blocked(run, case, method_decision=decision, max_rounds=1)
                if len(run.ctx.memory.get("human", case.case_id, "human/decisions") or []) == n:
                    return st
                continue
            return st
        raise AssertionError("did not settle")


class TestClaudeCodeWorkflow(TmpCase):
    def test_full_mas_with_subagent_packets_and_semantic_qc(self):
        for folder in SYN:
            with self.subTest(case=folder.name):
                case, run = self.mas(folder, config={"semantic_qc": True}, backend=ClaudeCodeTaskBackend())
                drv = Driver(folder)
                st = drv.drive(run, case, decision=test_decision(case, "multiplicative_step12"))
                self.assertEqual(st["status"], "completed")
                pri = run.ctx.memory.get("human", case.case_id, "stage4/prioritization")
                assert_matches_golden(self, pri["requirements"], folder)
                tasks = [(p["subagent"], p["task"]) for p in drv.packets]
                self.assertEqual(tasks, [("smpf-context-analyst", "context_analysis"),
                                         ("smpf-need-structurer", "structure_needs"),
                                         ("smpf-quality-checker", "semantic_qc"),
                                         ("smpf-qfd-translator", "translate_qfd"),
                                         ("smpf-quality-checker", "semantic_qc"),
                                         ("smpf-soc-evaluator", "evaluate_soc"),
                                         ("smpf-quality-checker", "semantic_qc")])
                for pk in drv.packets:
                    self.assertIn(str(run.run_dir.resolve()), pk["output_path"])  # isolated per run
                    self.assertNotIn("source_locator", json.dumps(pk["inputs"]))  # locators stay local
                    self.assertTrue(pk["instructions"] and pk["output_schema"] and pk["prompt_version"])
                calls = log_events(run, "backend_call")
                self.assertTrue(all(c["model_version"].startswith("claude-code:smpf-") for c in calls))
                self.assertEqual(len(log_events(run, "agent_task_pending")), 7)
                self.assertTrue(run.ctx.log.verify()[0])

    def test_semantic_qc_finding_escalates_and_never_edits(self):
        folder = SYN[0]
        finding = {"G1": [{"subject": "UR02", "code": "CLASSIFICATION_DOUBT",
                           "message": "test finding", "evidence_ids": ["E002"]}]}
        case, run = self.mas(folder, config={"semantic_qc": True}, backend=ClaudeCodeTaskBackend())
        drv = Driver(folder, findings=finding)
        for _ in range(10):
            st = run.advance()
            if st["status"] != "awaiting_agent":
                break
            drv.answer_pending(st["pending_tasks"])
        self.assertEqual(st["status"], "awaiting_human")
        self.assertIn("SEMANTIC_QC_CLASSIFICATION_DOUBT", open_codes(run))
        needs = run.ctx.memory.get("human", case.case_id, "stage1/needs")["needs"]
        self.assertEqual(needs[1]["design_category"], "function")  # unchanged by QC
        decide(run, "accept")
        run.advance()
        self.assertIsNotNone(run.ctx.memory.get("human", case.case_id, "approved/G1"))

    def test_unreadable_subagent_output_is_a_technical_retry_with_a_new_packet(self):
        """0.13.0 (D07): an unreadable answer is a technical failure, not a semantic abstention: the same semantic
        attempt gets a new packet (technical attempt 2), no QC return, no revision budget spent."""
        from smpf_mas import control
        folder = SYN[0]
        case, run = self.mas(folder, backend=ClaudeCodeTaskBackend())
        drv = Driver(folder, bad_json_once=True)
        for _ in range(12):
            st = run.advance()
            if st["status"] != "awaiting_agent":
                break
            drv.answer_pending(st["pending_tasks"])
        sn = [p for p in drv.packets if p["task"] == "structure_needs"]
        self.assertEqual([(p["attempt"], p.get("technical_attempt")) for p in sn], [(1, None), (1, 2)])
        self.assertEqual(sn[1]["technical_retry_of"], sn[0]["task_id"])
        self.assertEqual(sn[1]["task_id"], sn[0]["task_id"] + "__t2")
        self.assertEqual(len(log_events(run, "return_to_domain_agent")), 0)
        with control.RunControl(run.run_dir, read_only=True) as rc:
            self.assertEqual(rc.packet(sn[0]["task_id"])["state"], "rejected_technical")
            self.assertEqual(len(rc.events("technical_failure")), 1)

    def test_schema_invalid_output_returns_to_agent_with_new_packet(self):
        folder = SYN[0]
        case, run = self.mas(folder, backend=ClaudeCodeTaskBackend())
        drv = Driver(folder, schema_invalid_once=True)
        for _ in range(12):
            st = run.advance()
            if st["status"] != "awaiting_agent":
                break
            drv.answer_pending(st["pending_tasks"])
        attempts = [p["attempt"] for p in drv.packets if p["task"] == "structure_needs"]
        self.assertEqual(attempts, [1, 2])
        self.assertEqual(len(log_events(run, "return_to_domain_agent")), 1)

    def test_wrongly_shaped_needs_return_to_the_agent_instead_of_crashing(self):
        """0.14.0 (B1 known limitation 6): `needs` that is not an array, or holds non-objects, is a SCHEMA_INVALID
        return with a new packet - never a crash and never a silent empty (abstaining) needs list."""
        for bad in ("not-a-list", ["x", 5], {"UR01": {}}):
            with self.subTest(bad=bad):
                folder = SYN[0]
                case, run = self.mas(folder, backend=ClaudeCodeTaskBackend())
                drv = Driver(folder, malformed_once=bad)
                for _ in range(12):
                    st = run.advance()
                    if st["status"] != "awaiting_agent":
                        break
                    drv.answer_pending(st["pending_tasks"])
                attempts = [p["attempt"] for p in drv.packets if p["task"] == "structure_needs"]
                self.assertEqual(attempts, [1, 2])
                self.assertEqual(len(log_events(run, "return_to_domain_agent")), 1)
                run.close()

    def test_condition_a_wrongly_shaped_needs_fail_the_hand_off_not_the_engine(self):
        from smpf_mas.baseline import BaselineRun, run_single_llm
        case = load_case(SYN[0])
        st = run_single_llm(case, ClaudeCodeTaskBackend(), {}, self.runs)
        rd = Path(st["run_dir"])
        drv = Driver(SYN[0], malformed_once="not-a-list")
        for _ in range(6):
            if st["status"] != "awaiting_agent":
                break
            drv.answer_pending(st["pending_agent_tasks"])
            st = BaselineRun.open(rd).advance()
        self.assertNotEqual(st["status"], "awaiting_agent")
        ev = [e for e in BaselineRun.open(rd).ctx.log.read()
              if e["event_type"] == "handoff_validation" and e["status"] == "invalid"]
        self.assertTrue(any("needs must be an array" in " ".join(e["details"]["errors"]) for e in ev))

    def test_external_ai_flag_is_not_verified_but_deidentification_still_is(self):
        # 2026-12-12: third-party AI usage / research authorization are researcher-managed outside the system
        case = load_case(SYN[0])
        case.authorization = dict(case.authorization, external_ai_processing_approved=False,
                                  research_use_approved=False)
        run = MASRun.create(case, "B1", ClaudeCodeTaskBackend(), {}, self.runs)
        st = run.advance()
        self.assertEqual(st["status"], "awaiting_agent")
        self.assertTrue((run.run_dir / "agent_tasks").exists())
        case2 = load_case(SYN[0])
        case2.authorization = dict(case2.authorization, deidentified=False)
        run2 = MASRun.create(case2, "B1", ClaudeCodeTaskBackend(), {}, self.runs)
        st2 = run2.advance()
        self.assertEqual(st2["status"], "awaiting_human")
        self.assertFalse((run2.run_dir / "agent_tasks").exists())

    def test_b2_packets_carry_no_supplementary_context(self):
        seen = {}
        for cond in ("B1", "B2"):
            case, run = self.mas(SYN[1], condition=cond, backend=ClaudeCodeTaskBackend())
            drv = Driver(SYN[1])
            drv.drive(run, case)
            seen[cond] = {p["task"]: ("supplementary_context" in p["inputs"]) for p in drv.packets}
        self.assertTrue(seen["B1"]["translate_qfd"] and seen["B1"]["evaluate_soc"])
        self.assertFalse(seen["B2"]["translate_qfd"] or seen["B2"]["evaluate_soc"])

    def test_condition_a_is_resumable_with_single_llm_subagent(self):
        folder = SYN[1]
        case = load_case(folder)
        run = BaselineRun.create(case, ClaudeCodeTaskBackend(), read_json(SYN_CONFIG), self.runs)
        drv = Driver(folder)
        res = None
        for _ in range(20):
            res = run.advance()
            if res["status"] != "awaiting_agent":
                break
            drv.answer_pending(res["pending_agent_tasks"])
        self.assertEqual(res["status"], "completed")
        assert_matches_golden(self, res["rankings"], folder)
        self.assertEqual({p["subagent"] for p in drv.packets}, {"smpf-single-llm"})

    def test_next_actions_names_subagent_and_packet(self):
        case, run = self.mas(SYN[0], backend=ClaudeCodeTaskBackend())
        run.advance()
        acts = next_actions(run.run_dir)["actions"]
        self.assertEqual(acts[0]["type"], "dispatch_subagent")
        self.assertEqual(acts[0]["subagent"], "smpf-context-analyst")
        self.assertTrue(Path(acts[0]["packet_path"]).exists())


class TestProjectDefinitions(unittest.TestCase):
    AGENTS = ROOT / ".claude" / "agents"

    def frontmatter(self, path):
        text = path.read_text(encoding="utf-8")
        m = re.match(r"^---\n(.*?)\n---\n", text, flags=re.S)
        self.assertIsNotNone(m, path)
        return dict(line.split(":", 1) for line in m.group(1).splitlines() if ":" in line), text

    def test_seven_agents_plus_baseline_with_restricted_tools(self):
        names = {p.stem for p in self.AGENTS.glob("*.md")}
        expected = set(SUBAGENTS.values()) | {"smpf-prioritizer", "smpf-coordinator"}
        self.assertEqual(names, expected)
        self.assertEqual(len(expected - {"smpf-single-llm"}), 7)
        models = set()
        for p in self.AGENTS.glob("*.md"):
            fm, body = self.frontmatter(p)
            self.assertEqual(fm["name"].strip(), p.stem)
            tools = {t.strip() for t in fm["tools"].split(",")}
            self.assertNotIn("Agent", tools)  # no subagent can spawn others
            self.assertNotIn("Edit", tools)
            if p.stem in ("smpf-prioritizer", "smpf-coordinator"):
                self.assertEqual(tools, {"Bash", "Read"})
                self.assertIn("python -m smpf_mas", body)
            else:
                self.assertEqual(tools, {"Read", "Write"})
            self.assertIn("Hard limits", body)  # every role states what it may not do
            models.add(fm["model"].strip())
        self.assertEqual(len(models), 1, "all subagents must declare the same model (A/B fairness)")

    def test_skills_exist_and_forbid_human_decisions(self):
        for name in ("smpf-run", "smpf-step", "smpf-status", "smpf-export", "smpf-ui", "smpf-experiment"):
            p = ROOT / ".claude" / "skills" / name / "SKILL.md"
            fm, body = self.frontmatter(p)
            self.assertEqual(fm["name"].strip(), name)
            self.assertIn("python -m smpf_mas", body)
        step = (ROOT / ".claude" / "skills" / "smpf-step" / "SKILL.md").read_text(encoding="utf-8")
        # RD-CC-DECIDE-20261121: no human decision without the researcher's authorisation; when authorised, only
        # through the transcription channel; simulated ratings are labelled and carry no evidence IDs
        self.assertIn("without the researcher's authorisation above, never answer a human request", step.lower())
        self.assertIn("--channel claude_code_transcription", step)
        self.assertIn("SIMULATED", step)

    def test_no_api_integration_in_engine(self):
        for p in (ROOT / "smpf_mas").rglob("*.py"):
            src = p.read_text(encoding="utf-8")
            self.assertNotRegex(src, r"^\s*(import|from)\s+anthropic", p.name)
            self.assertNotIn("ANTHROPIC_API_KEY", src, p.name)
            self.assertNotIn("api.anthropic.com", src, p.name)
            self.assertNotRegex(src, r"^\s*(import|from)\s+(urllib\.request|http\.client|requests|httpx)", p.name)

    def test_output_schemas_closed(self):
        def walk(s):
            yield s
            for v in (s.get("properties") or {}).values():
                yield from walk(v)
            if isinstance(s.get("items"), dict):
                yield from walk(s["items"])
            for a in s.get("anyOf") or []:
                yield from walk(a)
        for task in ("context_analysis", "structure_needs", "translate_qfd", "evaluate_soc", "semantic_qc"):
            for node in walk(llm_output_schema(task)):
                if node.get("type") == "object":
                    self.assertIs(node.get("additionalProperties"), False, task)


if __name__ == "__main__":
    unittest.main()
