"""Engine 0.25.0 (D09, item 12): the development-case registry holds fingerprints only, and the read-only overlap
check finds a reused case even when it is renamed or its quotes are reformatted."""
import json
import tempfile
import unittest
from pathlib import Path

from smpf_mas import dev_cases
from smpf_mas.util import ROOT

LAUNDRY = ROOT / "tests" / "fixtures" / "r3_semantic" / "SYN_R3_LAUNDRY.json"


class Registry(unittest.TestCase):
    def test_the_committed_registry_lists_the_development_cases_without_text(self):
        reg = dev_cases.load_registry()
        ids = {c["case_id"] for c in reg["cases"]}
        for cid in ("SYN_A_SLEEP", "SYN_C_SLEEP_COMPLETE", "SYN_R3_LAUNDRY", "TEST_G_INTERVIEW15", "DEV2_AC_INTERVIEW8",
                    "COURSE_SIX_GROUPS_HISTORICAL"):
            self.assertIn(cid, ids)
        kinds = {c["case_id"]: c["kind"] for c in reg["cases"]}
        self.assertEqual(kinds["TEST_G_INTERVIEW15"], "authentic_course_interview_derived")
        raw = (ROOT / dev_cases.REGISTRY).read_text(encoding="utf-8")
        for e in json.loads(LAUNDRY.read_text(encoding="utf-8"))["original_evidence"]:
            self.assertNotIn(e["text"][:10], raw)

    def test_normalization_ignores_spacing_punctuation_and_width(self):
        self.assertEqual(dev_cases.norm_hash("洗衣機 常常被佔用，很煩。"), dev_cases.norm_hash("洗衣機常常被佔用很煩"))
        self.assertEqual(dev_cases.norm_hash("ＡＢＣ"), dev_cases.norm_hash("abc"))
        self.assertIsNone(dev_cases.norm_hash("  ，。 "))


class Overlap(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="smpf_d09_"))
        self.reg = {"schema": dev_cases.SCHEMA, "cases": [dict(dev_cases.fingerprint(LAUNDRY), kind="synthetic_engineering",
                                                              input_hashes=[dev_cases.fingerprint(LAUNDRY)["input_hash"]])]}

    def bundle(self, edit) -> Path:
        d = json.loads(LAUNDRY.read_text(encoding="utf-8"))
        edit(d)
        p = self.tmp / f"{d['case_id']}.json"
        p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        return p

    def test_the_same_case_overlaps(self):
        r = dev_cases.overlap(LAUNDRY, self.reg)
        self.assertEqual(r["status"], "OVERLAP_FOUND")
        self.assertIn("same input hash", r["matches"][0]["why"])

    def test_a_renamed_copy_with_reformatted_quotes_still_overlaps(self):
        def edit(d):
            d["case_id"] = "CANDIDATE_X"
            d["original_evidence"][0]["text"] = " " + d["original_evidence"][0]["text"].replace("，", ",") + "。"
        r = dev_cases.overlap(self.bundle(edit), self.reg)
        self.assertEqual(r["status"], "OVERLAP_FOUND")
        self.assertNotIn("same case_id", r["matches"][0]["why"])
        self.assertTrue(any("evidence text" in w for w in r["matches"][0]["why"]))

    def test_a_case_with_new_evidence_reports_no_overlap_but_decides_nothing(self):
        def edit(d):
            d["case_id"] = "CANDIDATE_Y"
            for i, e in enumerate(d["original_evidence"]):
                e["text"] = f"全新的受訪陳述第{i}則，與開發案例無關"
        r = dev_cases.overlap(self.bundle(edit), self.reg)
        self.assertEqual((r["status"], r["matches"]), ("NO_OVERLAP_FOUND", []))
        self.assertIn("not an eligibility decision", r["note"])


if __name__ == "__main__":
    unittest.main()
