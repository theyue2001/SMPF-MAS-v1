"""ENG-RC-LABEL-20261123: a registered, hash-bound overlay corrects the two descriptive fields agents see (title,
context environment) without touching the confirmed intake file, its evidence or its authorization."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from smpf_mas import case_descriptors as cd
from smpf_mas import cases
from smpf_mas.util import ROOT

TESTG = ROOT / "data" / "intake" / "TEST_G_INTERVIEW15" / "TEST_G_INTERVIEW15.bundle.json"
DEV2 = ROOT / "data" / "intake" / "DEV2_AC_INTERVIEW8" / "DEV2_AC_INTERVIEW8.bundle.json"
LABEL = "Authentic course-based interview-derived data, organized and synthesized by the researcher."
STALE = ("TEST ONLY", "模擬訪談演練", "虛構")


class TestRealRegistry(unittest.TestCase):
    def setUp(self):
        self.new = cases.load_case(TESTG)
        self.old = cases.load_bundle(TESTG, descriptor_registry=[])

    def test_active_descriptors_no_longer_call_the_case_fictional(self):
        text = self.new.title + json.dumps(self.new.contexts, ensure_ascii=False)
        for stale in STALE:
            self.assertNotIn(stale, text)
        self.assertIn(LABEL, self.new.title)

    def test_the_uncorrected_load_still_carries_the_historical_text(self):
        self.assertIn("TEST ONLY", self.old.title)            # the intake file itself is untouched

    def test_evidence_authorization_ids_and_type_are_identical(self):
        self.assertEqual(self.new.evidence, self.old.evidence)
        self.assertEqual(len(self.new.evidence), 390)
        self.assertEqual(self.new.authorization, self.old.authorization)
        self.assertEqual((self.new.case_id, self.new.case_type), (self.old.case_id, self.old.case_type))
        self.assertEqual([c["context_id"] for c in self.new.contexts], [c["context_id"] for c in self.old.contexts])

    def test_the_correction_is_in_the_audit_trail(self):
        notes = " | ".join(self.new.load_notes)
        self.assertIn("CDC-TESTG15-20261123-1", notes)
        self.assertIn("RD-PROVENANCE-TESTG15-20261123", notes)
        self.assertIn("superseded", notes)
        self.assertIn("TEST ONLY 模擬訪談演練", notes)          # the superseded wording is kept in the record
        self.assertNotEqual(self.new.input_hash, self.old.input_hash)  # a new descriptor version is a new input

    def test_other_cases_are_unaffected(self):
        if DEV2.exists():
            a, b = cases.load_case(DEV2), cases.load_bundle(DEV2, descriptor_registry=[])
            self.assertEqual((a.title, a.contexts, a.input_hash), (b.title, b.contexts, b.input_hash))

    def test_the_confirmed_intake_file_is_byte_identical_to_its_recorded_hash(self):
        rec = json.loads((TESTG.parent / "TEST_G_INTERVIEW15.intake_confirmation.json").read_text(encoding="utf-8"))
        self.assertEqual(cd.file_sha256(TESTG), rec["bundle_sha256"])


class TestOverlayGuards(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="smpf_cdc_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def entry(self, **over):
        e = {"correction_id": "T-1", "decision_id": "RD-T", "case_id": "TEST_G_INTERVIEW15",
             "bundle_sha256": cd.file_sha256(TESTG), "set": {"title": "new title"}}
        e.update(over)
        return e

    def test_a_changed_file_is_never_corrected(self):
        changed = self.tmp / "b.json"
        changed.write_bytes(TESTG.read_bytes() + b"\n")
        loaded = cases.load_bundle(changed, descriptor_registry=[self.entry()])
        self.assertIn("TEST ONLY", loaded.title)

    def test_only_title_and_context_environment_can_be_corrected(self):
        for bad in ({"authorization": {"research_use_approved": False}}, {"evidence": []}, {"case_type": "synthetic"},
                    {"title": "x", "task": "y"}):
            with self.assertRaises(cd.DescriptorCorrectionError, msg=str(bad)):
                cd.load_registry(self._write([self.entry(set=bad)]))

    def test_incomplete_or_duplicate_entries_are_refused(self):
        for bad in (self.entry(decision_id=""), self.entry(bundle_sha256="abc"), self.entry(correction_id="")):
            with self.assertRaises(cd.DescriptorCorrectionError):
                cd.load_registry(self._write([bad]))
        with self.assertRaises(cd.DescriptorCorrectionError):
            cd.load_registry(self._write([self.entry(), self.entry()]))

    def test_an_unknown_context_is_refused_not_ignored(self):
        e = self.entry(set={"context_environment": {"CTX99": "x"}})
        with self.assertRaises(cases.CaseLoadError):
            cases.load_bundle(TESTG, descriptor_registry=[e])

    def test_the_input_contexts_are_not_edited_in_place(self):
        before = cases.load_bundle(TESTG, descriptor_registry=[]).contexts
        cd.apply("TEST_G_INTERVIEW15", cd.file_sha256(TESTG), "t", before,
                 [self.entry(set={"context_environment": {"CTX01": "changed"}})])
        self.assertNotEqual(before[0]["environment"], "changed")

    def _write(self, entries):
        p = self.tmp / "reg.json"
        p.write_text(json.dumps({"version": "1", "corrections": entries}, ensure_ascii=False), encoding="utf-8")
        return p


if __name__ == "__main__":
    unittest.main()
