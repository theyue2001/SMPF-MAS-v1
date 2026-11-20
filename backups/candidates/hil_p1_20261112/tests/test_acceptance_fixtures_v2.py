"""Engine 0.3.1: corrected synthetic fixtures (v2) and prompt v3 (UR = user need).

The v1 fixtures must stay byte-identical (negative tests); v2 must fix the
provenance / context / clue-link defects found at G1 without losing the planted
conflicts, the restricted item or the researcher inference."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "data" / "cases"
sys.path.insert(0, str(ROOT))

from smpf_mas.agents.backends import SEMANTIC_QC_CODES, _task_section, compose_prompt, llm_output_schema  # noqa: E402
from smpf_mas.cases import load_case  # noqa: E402


def _generate(script: str) -> Path:
    out = Path(tempfile.mkdtemp())
    subprocess.run([sys.executable, str(ROOT / "tools" / script), str(out)], check=True, capture_output=True)
    return out


def _bundle(name: str) -> dict:
    return json.loads((CASES / f"{name}.json").read_text(encoding="utf-8"))


class TestFixtureVersions(unittest.TestCase):
    def test_v1_fixtures_unchanged(self):
        out = _generate("make_synthetic_acceptance_cases.py")
        for name in ("SYN_C_SLEEP_COMPLETE", "SYN_D_ACTIVITY_COMPLETE"):
            self.assertEqual((out / f"{name}.json").read_bytes(), (CASES / f"{name}.json").read_bytes(), name)

    def test_v2_regenerates_identically(self):
        out = _generate("make_synthetic_acceptance_cases_v2.py")
        for name in ("SYN_C_SLEEP_COMPLETE_V2", "SYN_D_ACTIVITY_COMPLETE_V2"):
            self.assertEqual((out / f"{name}.json").read_bytes(), (CASES / f"{name}.json").read_bytes(), name)

    def test_v2_is_a_distinct_version(self):
        for name in ("SYN_C_SLEEP_COMPLETE", "SYN_D_ACTIVITY_COMPLETE"):
            v1, v2 = _bundle(name), _bundle(name + "_V2")
            self.assertNotEqual(v1["case_id"], v2["case_id"])
            self.assertNotEqual(v1["bundle_version"], v2["bundle_version"])
            self.assertEqual(v2["supersedes_for_testing"]["case_id"], name)


class TestFixtureV2Integrity(unittest.TestCase):
    NAMES = ("SYN_C_SLEEP_COMPLETE_V2", "SYN_D_ACTIVITY_COMPLETE_V2")

    def test_every_usable_item_has_a_declared_context(self):
        for name in self.NAMES:
            b = _bundle(name)
            ctx = {c["context_id"] for c in b["contexts_behaviors"]}
            for e in b["original_evidence"]:
                if e["consent_status"] == "approved_for_processing":
                    self.assertIn(e["context_id"], ctx, f"{name} {e['evidence_id']}")

    def test_focus_group_quotes_are_individual_and_members(self):
        for name in self.NAMES:
            b = _bundle(name)
            fg = next(s for s in b["methods_sources"]["sources"] if s["source_type"] == "focus_group")
            quotes = [e for e in b["original_evidence"] if e["source_id"] == fg["source_id"]]
            self.assertGreaterEqual(len(quotes), 2)
            for e in quotes:
                self.assertEqual(e["evidence_type"], "quote")
                self.assertIn(e["participant_id"], fg["participant_ids"])
                self.assertNotIn("結論", e["text"])  # no group conclusion filed as one person's words

    def test_group_summaries_and_memos_are_not_user_voice(self):
        for name in self.NAMES:
            for e in _bundle(name)["original_evidence"]:
                if "主持人摘要" in e["text"] or "研究者推論" in e["text"]:
                    self.assertEqual(e["evidence_type"], "researcher_inference", e["evidence_id"])
                    self.assertIsNone(e["participant_id"], e["evidence_id"])

    def test_no_mixed_observation_and_self_report(self):
        for name in self.NAMES:
            for e in _bundle(name)["original_evidence"]:
                if e["evidence_type"] == "observation":
                    self.assertNotIn("表示", e["text"], e["evidence_id"])

    def test_survey_items_carry_question_wording(self):
        for name in self.NAMES:
            for e in _bundle(name)["original_evidence"]:
                if e["evidence_type"] == "survey_response":
                    self.assertIn("題目：", e["text"], e["evidence_id"])

    def test_clues_cite_only_usable_user_evidence(self):
        for name in self.NAMES:
            b = _bundle(name)
            ev = {e["evidence_id"]: e for e in b["original_evidence"]}
            for cl in b["pain_points_need_clues"]:
                for eid in cl["evidence_ids"]:
                    self.assertIn(eid, ev, f"{name} {cl['clue_id']}")
                    self.assertEqual(ev[eid]["consent_status"], "approved_for_processing")
                    self.assertNotEqual(ev[eid]["evidence_type"], "researcher_inference")
            rated = {r["need_id"] for r in b["need_importance"]["records"]}
            self.assertEqual(rated, {cl["clue_id"] for cl in b["pain_points_need_clues"]})

    def test_planted_test_conditions_are_preserved(self):
        c, d = _bundle("SYN_C_SLEEP_COMPLETE_V2"), _bundle("SYN_D_ACTIVITY_COMPLETE_V2")
        for b, restricted in ((c, "E17"), (d, "E16")):
            ev = {e["evidence_id"]: e for e in b["original_evidence"]}
            self.assertEqual(ev[restricted]["consent_status"], "restricted")
            case = load_case(CASES / f"{b['case_id']}.json")
            self.assertEqual([e["evidence_id"] for e in case.evidence if e["status"] == "excluded"], [restricted])
        cev = {e["evidence_id"]: e for e in c["original_evidence"]}
        # context-dependent opposite preference: fewer on ordinary nights vs more on stressful nights
        self.assertEqual(cev["E01"]["context_id"], "CTX-SC1")
        self.assertEqual(cev["E04"]["context_id"], "CTX-SC2")
        dev = {e["evidence_id"]: e for e in d["original_evidence"]}
        # real inter-participant conflict in the same context
        self.assertEqual(dev["E07"]["context_id"], dev["E13"]["context_id"])
        self.assertNotEqual(dev["E07"]["participant_id"], dev["E13"]["participant_id"])


class TestPromptV3(unittest.TestCase):
    def test_ur_is_a_need_and_drs_belong_to_stage2(self):
        sec = _task_section("structure_needs")
        for phrase in ("USER NEED", "WHAT", "HOW", "Stage 2", "solution idea for Stage 2", "Context-dependent"):
            self.assertIn(phrase, sec)
        self.assertIn("@v3+", compose_prompt("need_structurer", "structure_needs")[1])

    def test_semantic_qc_section_and_code(self):
        self.assertIn("SOLUTION_AS_NEED", _task_section("semantic_qc"))
        self.assertIn("SOLUTION_AS_NEED", SEMANTIC_QC_CODES)
        enum = llm_output_schema("semantic_qc")["properties"]["findings"]["items"]["properties"]["code"]["enum"]
        self.assertIn("SOLUTION_AS_NEED", enum)
        for code in SEMANTIC_QC_CODES:
            self.assertIn(code, _task_section("semantic_qc"))


class TestRunPathBudget(unittest.TestCase):
    """A too-deep runs dir must be refused before anything is written (seen live:
    WinError 206 while writing the first task packet)."""

    @unittest.skipUnless(sys.platform == "win32", "Windows MAX_PATH only")
    def test_deep_run_dir_refused_up_front(self):
        from smpf_mas.workflow import check_path_budget
        deep = Path(tempfile.gettempdir()) / ("x" * 200) / "CASE" / "B1" / "RUN-1"
        with self.assertRaises(ValueError):
            check_path_budget(deep)
        self.assertFalse(deep.exists())
        check_path_budget(Path(tempfile.gettempdir()) / "r" / "CASE" / "B1" / "RUN-1")


if __name__ == "__main__":
    unittest.main()
