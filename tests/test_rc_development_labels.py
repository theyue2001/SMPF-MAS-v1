"""ENG-RC-LABEL-20261123: simulated reviewer decisions / SOC cells are reported apart from the interview evidence."""
from smpf_mas.pilot.snapshot import snapshot

from tests.helpers import SYN, TmpCase, decide


class TestDevelopmentLabels(TmpCase):
    def _g1_run(self):
        case, run = self.mas(SYN[0], config={"evaluation_mode": "DEVELOPMENT"})
        run.advance()
        self.assertEqual(run.state()["phase"], "G1")
        return run

    def test_a_person_s_decision_is_not_counted_as_simulated(self):
        run = self._g1_run()
        decide(run, "accept", reviewer_role="synthetic_test_reviewer")
        lab = snapshot(run.run_dir)["development_labels"]
        self.assertEqual((lab["human_decisions"], lab["simulated_decisions"]), (1, 0))
        self.assertEqual(lab["simulated_soc_cells"], [])
        self.assertIn("not interview data", lab["note"])

    def test_a_simulated_reviewer_decision_is_counted_and_labelled(self):
        run = self._g1_run()
        decide(run, "accept", reviewer_role="simulated_dev_reviewer", reviewer_id="SIMULATED-DEVTEST-REVIEWER")
        lab = snapshot(run.run_dir)["development_labels"]
        self.assertEqual((lab["human_decisions"], lab["simulated_decisions"]), (1, 1))

    def test_a_run_without_decisions_reports_zero_not_missing(self):
        run = self._g1_run()
        lab = snapshot(run.run_dir)["development_labels"]
        self.assertEqual((lab["human_decisions"], lab["simulated_decisions"], lab["simulated_soc_cells"]), (0, 0, []))


    def test_a_formal_run_still_refuses_a_simulated_decision(self):
        """The label never loosens the rule: outside DEVELOPMENT mode a simulated decision is not accepted."""
        from smpf_mas.workflow import DecisionError
        case, run = self.mas(SYN[0])           # undeclared mode = the strictest (formal) rules
        run.advance()
        with self.assertRaises(DecisionError):
            decide(run, "accept", reviewer_role="simulated_dev_reviewer")
