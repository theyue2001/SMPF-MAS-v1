"""ENG-RC-LANG-20261123: output language follows the evidence. R2 root cause: no language rule + an English reviewer
note -> B1's last need-structurer run wrote 31 English URs for Chinese interview evidence."""
import unittest

from smpf_mas import evidence as ev
from smpf_mas.agents.backends import compose_prompt
from smpf_mas.cases import load_case
from smpf_mas.workflow import MASRun
from smpf_mas.agents.backends import FileBackend

from tests.helpers import SYN, TmpCase

ZH = [{"text": "我想知道現在應該先做哪一件事"}, {"text": "不要一直催我，我會更慌"}]


class TestMismatchHelper(unittest.TestCase):
    def test_english_texts_for_chinese_evidence_are_reported(self):
        out = ev.output_language_mismatch(["Can see which task first", "Remind me gently", "Less clutter"], ZH)
        self.assertEqual(out, {"texts": 3, "not_in_evidence_language": 3})

    def test_chinese_or_mostly_chinese_outputs_are_not(self):
        self.assertIsNone(ev.output_language_mismatch(["能看到先做哪一件", "提醒要溫和", "Less clutter"], ZH))

    def test_english_evidence_is_never_reported(self):
        self.assertIsNone(ev.output_language_mismatch(["a", "b"], [{"text": "English evidence only"}]))

    def test_empty_inputs_are_safe(self):
        self.assertIsNone(ev.output_language_mismatch([], ZH))
        self.assertIsNone(ev.output_language_mismatch(["x"], []))
        self.assertIsNone(ev.output_language_mismatch([None, ""], ZH))


class TestPromptRule(unittest.TestCase):
    def test_every_agent_prompt_carries_the_language_rule(self):
        for agent, task in (("context_analyst", "context_analysis"), ("need_structurer", "structure_needs"),
                            ("qfd_translator", "translate_qfd"), ("soc_evaluator", "evaluate_soc"),
                            ("single_llm", "structure_needs")):
            text, version = compose_prompt(agent, task)
            self.assertIn("9. Language:", text, agent)
            self.assertIn("even when revision notes", text)
            self.assertRegex(version, r"@v3\+")            # the label family is unchanged; only the hash moves


class TestG1ReportsALanguageMismatch(TmpCase):
    def _issues(self, texts):
        def edit(f):
            for n, t in zip(f["structured_needs.json"], texts):
                n["text"] = t
        case = load_case(self.variant(SYN[0], "lang", edit))
        run = MASRun.create(case, "B1", FileBackend(case.fixture_dir, "synthetic_fixture"), {}, self.runs)
        run.advance()
        report = run.ctx.memory.get("human", case.case_id, "gate/G1/report")
        return [i for i in report["issues"] if i["code"] == "OUTPUT_LANGUAGE_DIFFERS"]

    def test_english_needs_on_chinese_evidence_escalate_waivably(self):
        found = self._issues(["Can adjust reminders", "Can see why it suggests", "Can review weekly progress"])
        self.assertEqual(len(found), 1)
        self.assertEqual((found[0]["severity"], found[0]["waivable"]), ("escalate", True))
        self.assertIn("3 of 3 need texts", found[0]["message"])

    def test_matching_language_raises_nothing(self):
        self.assertEqual(self._issues(["睡前提醒次數可自行調整", "知道系統為何提出建議", "每週回顧目標進度"]), [])


if __name__ == "__main__":
    unittest.main()
