"""P2a: a Gate probe writes nothing, and a semantic QC is not spent on an output that the deterministic
check will return to its domain agent anyway. Gate decisions and the pre-approval full review are unchanged."""
import copy
import unittest
from unittest import mock

from smpf_mas.agents.backends import ClaudeCodeTaskBackend
from smpf_mas.agents.quality import QualityChecker
from tests.helpers import SYN
from tests.test_qc_q2q3 import Base, QCDriver


class SchemaFirst(Base):
    @staticmethod
    def log_lines(run):
        with open(run.run_dir / "execution_log.jsonl", encoding="utf-8") as fh:
            return sum(1 for _ in fh)

    def at_g2(self):
        drv = QCDriver()
        case, run = self.to_g2(drv)
        return case, run

    def test_probe_writes_no_report_and_no_log_event(self):
        case, run = self.at_g2()
        mem = run.ctx.memory.view("quality_checker")
        before = mem.latest_version("gate/G2/report")
        log_before = self.log_lines(run)
        rep = QualityChecker(run.ctx).probe("G2")
        self.assertIn(rep["decision"], ("pass", "escalate_to_human", "blocked", "return_to_domain_agent", "abstain"))
        self.assertEqual(mem.latest_version("gate/G2/report"), before)
        self.assertEqual(self.log_lines(run), log_before)

    def test_schema_invalid_output_probes_as_return(self):
        case, run = self.at_g2()
        tr = run.ctx.memory.view("qfd_translator")
        bad = copy.deepcopy(tr.get("stage2/requirements"))
        bad.pop("case_id", None)
        bad["requirements"][0].pop("status", None)
        tr.put("stage2/requirements", bad)
        self.assertEqual(QualityChecker(run.ctx).probe("G2")["decision"], "return_to_domain_agent")

    def test_workflow_skips_semantic_qc_only_for_a_returned_output(self):
        case, run = self.at_g2()
        for probe_decision, expected_calls in (("return_to_domain_agent", 0), ("escalate_to_human", 1)):
            st = run.coord.load()
            with mock.patch.object(QualityChecker, "probe", return_value={"decision": probe_decision}), \
                    mock.patch.object(QualityChecker, "semantic_review") as sr:
                run._run_gate("G2", st)
            self.assertEqual(sr.call_count, expected_calls, probe_decision)

    def test_a_passing_gate_still_needs_the_full_review(self):
        # existing Q-3 rule, restated here: probe never lets an output pass without its own full-scope review
        case, run = self.at_g2()
        qc = QualityChecker(run.ctx)
        rec = run.ctx.memory.view("quality_checker").get("gate/G2/semantic_qc")
        self.assertTrue(qc.qualifies_for_approval(rec) or rec.get("scope") == "impact")


if __name__ == "__main__":
    unittest.main()
