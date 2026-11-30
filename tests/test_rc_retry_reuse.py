"""ENG-RC-RETRY-20261123 (R2 pilot root cause): a G1 return of the need structurer's output must not re-dispatch the
context analysis. In R2 every G1 return re-ran both stage-1 agents; the third context-analysis run of B1 introduced
a fresh fabricated quotation that blocked G1 (non-waivable) although the previous context analysis had been clean.
The coordinator decides from the Gate report only (the quality checker marks context issues with the subject
stage1/context_analysis); agent permissions and domain content are untouched."""
import unittest

from smpf_mas.agents.backends import FileBackend
from smpf_mas.agents.quality import QualityChecker
from smpf_mas.cases import load_case
from smpf_mas.workflow import MASRun

from tests.helpers import SYN, TmpCase, decide, log_events, open_codes


class CountingBackend(FileBackend):
    """FileBackend that records every task it is asked to generate."""

    def __init__(self, directory, provenance):
        super().__init__(directory, provenance)
        self.calls: list[str] = []

    def generate(self, task):
        self.calls.append(task.task)
        return super().generate(task)


def issue(code, subject, severity="return", resolution="open"):
    return {"code": code, "subject": subject, "severity": severity, "resolution": resolution}


class TestRetryPlan(unittest.TestCase):
    plan = staticmethod(MASRun._retry_agent_plan)

    def test_need_side_return_re_runs_only_the_need_structurer(self):
        rep = {"issues": [issue("INTEGRATION_RATIONALE_MISSING", "UR08"), issue("EVIDENCE_AUDIT_INCONSISTENT",
                                                                                "evidence_audit")]}
        self.assertEqual(self.plan("G1", rep), ["need_structurer"])

    def test_any_open_context_issue_keeps_the_old_rule(self):
        for code in ("SCHEMA_INVALID", "QUOTE_NOT_IN_EVIDENCE", "CONTEXT_ANALYSIS_MISSING"):
            rep = {"issues": [issue("INTEGRATION_RATIONALE_MISSING", "UR08"), issue(code, "stage1/context_analysis")]}
            self.assertIsNone(self.plan("G1", rep), code)

    def test_resolved_or_non_return_issues_do_not_count(self):
        rep = {"issues": [issue("X", "UR01"), issue("CONTEXT_ANALYSIS_NEEDS_REVIEW", "stage1/context_analysis",
                                                    severity="escalate"),
                          issue("OLD", "stage1/context_analysis", resolution="resolved")]}
        self.assertEqual(self.plan("G1", rep), ["need_structurer"])

    def test_other_gates_and_empty_reports_are_unchanged(self):
        rep = {"issues": [issue("X", "DR01")]}
        self.assertIsNone(self.plan("G2", rep))
        self.assertIsNone(self.plan("G3", rep))
        self.assertIsNone(self.plan("G1", {"issues": []}))


class TestContextAnalysisNotRerunOnNeedReturn(TmpCase):
    def _run(self):
        case = load_case(SYN[0])
        be = CountingBackend(case.fixture_dir, "human_authored")  # fixture statuses kept 'approved' -> G1 returns
        run = MASRun.create(case, "B1", be, {}, self.runs)
        run.advance()
        return be, run

    def test_need_return_reruns_only_the_need_structurer(self):
        be, run = self._run()
        st = run.state()
        self.assertEqual(st["domain_retries"]["G1"], 2)            # the need structurer was returned twice
        self.assertEqual(st["stage_attempts"]["stage1"], 3)
        self.assertIn("AGENT_SELF_APPROVAL", open_codes(run))
        self.assertEqual(be.calls.count("structure_needs"), 3)      # the returned agent still re-runs each time
        self.assertEqual(be.calls.count("context_analysis"), 1)     # was 3 before ENG-RC-RETRY-20261123
        rets = log_events(run, "return_to_domain_agent")
        self.assertEqual([e["details"].get("rerun_agents") for e in rets], [["need_structurer"]] * 2)

    def test_context_analysis_memory_version_is_not_rewritten(self):
        be, run = self._run()
        entry = run.ctx.memory.get_entry("quality_checker", run.ctx.case_id, "stage1/context_analysis")
        self.assertEqual(entry["version"], 1)

    def test_a_human_full_revision_still_re_runs_every_agent_of_the_stage(self):
        be, run = self._run()
        decide(run, "request_revision")
        run.advance()
        self.assertEqual(be.calls.count("context_analysis"), 2)     # 05/02: a full revision re-runs the whole stage
        # the fixture's self-approval is returned twice again (domain retries reset), each time without the context
        self.assertEqual(be.calls.count("structure_needs"), 6)

    def test_state_does_not_leak_the_plan_after_the_stage_completes(self):
        be, run = self._run()
        self.assertNotIn("stage1", run.state().get("retry_agents", {}))


class TestContextQuoteIssuesAreAttributedToTheContextAnalysis(TmpCase):
    def test_quote_issue_subject_names_the_context_output(self):
        case = load_case(SYN[0])
        run = MASRun.create(case, "B1", FileBackend(case.fixture_dir, "human_authored"), {}, self.runs)
        run.advance()
        qc = QualityChecker(run.ctx)
        eid = next(iter(qc.evidence))
        payload = {"uncertainties": [f"{eid} 「這句話不在任何證據裡」"]}
        generic = qc._csi_quote_issues("G1", payload)
        named = qc._csi_quote_issues("G1", payload, subject="stage1/context_analysis")
        self.assertTrue(generic and named)
        self.assertEqual({i['code'] for i in generic}, {i['code'] for i in named})
        self.assertEqual({i['subject'] for i in generic}, {"output"})
        self.assertEqual({i['subject'] for i in named}, {"stage1/context_analysis"})
        self.assertIn("QUOTE_NOT_IN_EVIDENCE", {i['code'] for i in named})


if __name__ == "__main__":
    unittest.main()
