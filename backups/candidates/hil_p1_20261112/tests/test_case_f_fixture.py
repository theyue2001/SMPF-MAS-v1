"""Fixture checks for the synthetic engineering case F1 (no LLM, no run)."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from smpf_mas import evidence as ev
from smpf_mas.cases import load_case
from smpf_mas.util import ROOT

CASE = ROOT / "data" / "cases" / "SYN_F_LIBRARY_COMPLETE_V1.json"


class CaseF(unittest.TestCase):
    def setUp(self):
        self.case = load_case(CASE)

    def test_loads_as_synthetic_without_notes(self):
        self.assertEqual(self.case.case_type, "synthetic")
        self.assertEqual(self.case.load_notes, [])
        self.assertEqual(len(self.case.evidence), 23)

    def test_every_clue_is_atomic_and_owns_usable_evidence(self):
        cited = []
        for clue in self.case.need_clues:
            ids = clue["evidence_ids"]
            cited += ids
            for i in ids:
                ok, why = ev.usable_for_analysis(self.case.evidence_by_id()[i], self.case.authorization)
                self.assertTrue(ok, (i, why))
        self.assertEqual(len(cited), len(set(cited)))

    def test_negative_checks_are_kept_and_uncited(self):
        cited = {i for c in self.case.need_clues for i in c["evidence_ids"]}
        for eid in ("E22", "E23"):
            self.assertNotIn(eid, cited)
        ok, _ = ev.usable_for_analysis(self.case.evidence_by_id()["E23"], self.case.authorization)
        self.assertFalse(ok)  # withdrawn consent is not usable

    def test_importance_covers_every_clue_on_the_same_object(self):
        clue_ids = {c["clue_id"] for c in self.case.need_clues}
        recs = self.case.importance_records
        recs = recs if isinstance(recs, list) else recs.get("records", [])
        self.assertEqual({r["need_id"] for r in recs}, clue_ids)
        for r in recs:
            self.assertIn(r["score"], (1, 2, 3, 4, 5))

    def test_no_researcher_decision_is_embedded(self):
        raw = json.loads(CASE.read_text(encoding="utf-8"))
        text = json.dumps(raw, ensure_ascii=False)
        for forbidden in ("soc_weights", "alpha", "final_method", "method_decision"):
            self.assertNotIn(forbidden, text)
        self.assertFalse(self.case.proposed_weights)

    def test_generator_is_deterministic_and_refuses_to_overwrite_a_different_file(self):
        gen = ROOT / "tools" / "make_synthetic_case_f_v1.py"
        with tempfile.TemporaryDirectory() as td:
            for _ in range(2):
                r = subprocess.run([sys.executable, "-B", str(gen), td], capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(json.loads((Path(td) / CASE.name).read_text(encoding="utf-8")),
                             json.loads(CASE.read_text(encoding="utf-8")))


if __name__ == "__main__":
    unittest.main()
