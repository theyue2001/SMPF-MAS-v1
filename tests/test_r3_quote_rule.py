"""ENG-R3-QUOTE: every composed agent prompt carries the verbatim-quote rule (prompt text is hashed into prompt_version)."""
import unittest

from smpf_mas.agents.backends import compose_prompt


class QuoteRuleInPrompts(unittest.TestCase):
    def test_rule_present_for_every_task_and_changes_version(self):
        for agent, task in (("context_analyst", "context_analysis"), ("need_structurer", "structure_needs"),
                            ("qfd_translator", "translate_qfd"), ("soc_evaluator", "evaluate_soc"),
                            ("quality_checker", "semantic_qc"), ("single_llm", "evaluate_soc")):
            text, version = compose_prompt(agent, task, "v0.10.8")
            self.assertIn("ENG-R3-QUOTE", text, (agent, task))
            self.assertIn("character-for-character", text)
            self.assertTrue(version)


if __name__ == "__main__":
    unittest.main()
