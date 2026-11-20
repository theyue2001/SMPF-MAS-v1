"""P0 guard: the methodology manifest tool detects any change to protected files (no LLM)."""
import importlib.util
import shutil
import tempfile
import unittest
from pathlib import Path

from smpf_mas.util import ROOT

spec = importlib.util.spec_from_file_location("methodology_manifest", ROOT / "tools" / "methodology_manifest.py")
mm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mm)


class Manifest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.copy = cls.tmp / "root"
        cls.copy.mkdir()
        for sub in mm.PACKAGE_FOLDERS + ["smpf_mas"]:
            shutil.copytree(ROOT / sub, cls.copy / sub, ignore=shutil.ignore_patterns("__pycache__"))
        for f in mm.PACKAGE_ROOT_FILES:
            if (ROOT / f).exists():
                shutil.copy(ROOT / f, cls.copy / f)
        cls.base = mm.build(cls.copy, None)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_unchanged_copy_has_no_differences(self):
        self.assertEqual(mm.compare(self.base, mm.build(self.copy, None)), [])

    def test_scoring_module_change_is_detected(self):
        p = self.copy / "03_QFD_SOC_Scoring" / "smpf_scoring.py"
        old = p.read_bytes()
        try:
            p.write_bytes(old + b"\n# x\n")
            self.assertTrue(any("smpf_scoring.py" in d for d in mm.compare(self.base, mm.build(self.copy, None))))
        finally:
            p.write_bytes(old)

    def test_gate_decision_logic_change_is_detected_but_a_new_helper_is_not(self):
        p = self.copy / "smpf_mas" / "agents" / "quality.py"
        old = p.read_text(encoding="utf-8")
        try:
            p.write_text(old.replace('decision = "pass"', 'decision = "escalate_to_human"', 1), encoding="utf-8")
            self.assertTrue(any("_finish" in d for d in mm.compare(self.base, mm.build(self.copy, None))))
            p.write_text(old + "\n\ndef _new_helper():\n    return 1\n", encoding="utf-8")
            self.assertEqual(mm.compare(self.base, mm.build(self.copy, None)), [])
        finally:
            p.write_text(old, encoding="utf-8")

    def test_frozen_prompt_section_change_is_detected_but_semantic_qc_may_change(self):
        p = self.copy / "smpf_mas" / "prompts" / "tasks.md"
        old = p.read_text(encoding="utf-8")
        try:
            p.write_text(old.replace("## evaluate_soc\n", "## evaluate_soc\nX ", 1), encoding="utf-8")
            self.assertTrue(any("evaluate_soc" in d for d in mm.compare(self.base, mm.build(self.copy, None))))
            p.write_text(old + "\nextra line\n", encoding="utf-8")  # appended to the last section (semantic_qc)
            self.assertEqual(mm.compare(self.base, mm.build(self.copy, None)), [])
        finally:
            p.write_text(old, encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
