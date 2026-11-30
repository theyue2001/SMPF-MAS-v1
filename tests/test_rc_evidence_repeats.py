"""ENG-RC-EVIDENCE-20261123 (R2 pilot root cause): evidence the same participant repeats word for word is one
statement. R2's case has 5 participants x 4 identical items (20 items); a UR cited 10 items that were 4 distinct
statements from 2 participants and nothing in the engine said so before the semantic QC did. Presentation only."""
import unittest

from smpf_mas import evidence as ev
from smpf_mas.cases import load_case
from smpf_mas.workflow import MASRun
from smpf_mas.agents.backends import FileBackend

from tests.helpers import SYN, TmpCase


def item(pid, text):
    return {"participant_id": pid, "text": text}


class TestSupportProfile(unittest.TestCase):
    E = {"E1": item("S1", "我很慌。"), "E2": item("S1", " 我很慌 "), "E3": item("S2", "我很慌"),
         "E4": item("S1", ""), "E5": item("S1", ""), "E6": item("S1", "別催我，好嗎？")}

    def test_same_participant_same_text_is_one_statement(self):
        p = ev.support_profile(["E1", "E2"], self.E)
        self.assertEqual((p["cited_items"], p["distinct_statements"], p["participants"]), (2, 1, 1))
        self.assertEqual(p["repeated_items"], ["E2"])

    def test_the_same_sentence_from_another_participant_is_not_a_repeat(self):
        p = ev.support_profile(["E1", "E3"], self.E)
        self.assertEqual((p["distinct_statements"], p["participants"], p["repeated_items"]), (2, 2, []))

    def test_empty_texts_are_never_collapsed_and_unknown_ids_are_ignored(self):
        p = ev.support_profile(["E4", "E5", "E9", "E4"], self.E)
        self.assertEqual((p["cited_items"], p["distinct_statements"], p["repeated_items"]), (2, 2, []))

    def test_without_a_participant_identical_text_is_not_collapsed(self):
        E = {"E1": {"text": "我很慌"}, "E2": {"text": "我很慌"}}
        p = ev.support_profile(["E1", "E2"], E)
        self.assertEqual((p["distinct_statements"], p["participants"], p["repeated_items"]), (2, 0, []))

    def test_nothing_is_removed_from_the_citation(self):
        ids = ["E1", "E2", "E6"]
        ev.support_profile(ids, self.E)
        self.assertEqual(ids, ["E1", "E2", "E6"])


class TestG1ReportsRepeatedSupport(TmpCase):
    def _gate_issues(self, repeated: bool):
        def edit(f):
            if repeated:  # UR01 now cites E001 and E002
                f["structured_needs.json"][0]["evidence_ids"] = ["E001", "E002"]
        case = load_case(self.variant(SYN[0], "rep" if repeated else "norep", edit))
        if repeated:  # pilot-case files carry no participant: set it on the loaded items (E001 = E002, one person)
            for e in case.evidence:
                e["participant_id"] = "S01"
            case.evidence[1]["text"] = case.evidence[0]["text"]
        run = MASRun.create(case, "B1", FileBackend(case.fixture_dir, "synthetic_fixture"), {}, self.runs)
        run.advance()
        report = run.ctx.memory.get("human", case.case_id, "gate/G1/report")
        return [i for i in report["issues"] if i["code"] == "UR_SUPPORT_REPEATED_TEXT"]

    def test_repeated_text_is_an_informational_issue_with_the_counts(self):
        found = self._gate_issues(True)
        self.assertEqual([i["subject"] for i in found], ["UR01"])
        self.assertEqual(found[0]["severity"], "info")
        self.assertFalse(found[0]["waivable"])
        self.assertEqual(found[0]["resolution"], "informational")
        self.assertIn("2 evidence items that are 1 distinct statements", found[0]["message"])

    def test_no_repeats_no_issue(self):
        self.assertEqual(self._gate_issues(False), [])


if __name__ == "__main__":
    unittest.main()
