"""Engine 0.24.0 (D10): the freeze draft prepares what the researcher signs and never signs or freezes anything."""
import json
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path

from smpf_mas import freeze
from smpf_mas.isolation import package as iso

from tests.test_isolation import _build


class FreezeDraft(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="smpf_freeze_"))
        rec = _build(cls.tmp, "ISO-UT-FREEZE")
        cls.A = Path(rec["packages"]["A"]["project_root"])
        cls.B = Path(rec["packages"]["B1"]["project_root"])

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_the_checklist_has_the_13_protocol_items(self):
        items = freeze.checklist()
        self.assertEqual([i["id"] for i in items], list(range(1, 14)))
        self.assertEqual(items[12]["item"], "系統版本凍結")

    def test_draft_is_unsigned_and_the_zips_are_reproducible(self):
        ev = {"source": "unit test", "items": {"4": {"status": "PASS（工程）", "evidence": "x", "missing": "研究者覆核"}}}
        d1 = freeze.draft(self.A, self.B, self.tmp / "d1", ev)
        d2 = freeze.draft(self.A, self.B, self.tmp / "d2")
        self.assertEqual((d1["status"], d1["frozen"], d1["formal_start_authorized"]), ("DRAFT_UNSIGNED", False, False))
        self.assertTrue(all(all(v is None for v in i["researcher"].values()) for i in d1["checklist"]))
        self.assertEqual(d1["checklist"][3]["engineering_evidence"]["status"], "PASS（工程）")
        self.assertIsNone(d2["checklist"][3]["engineering_evidence"])
        self.assertTrue(any("sign-off" in r for r in d1["not_freezable_because"]))
        self.assertTrue(any("development packages" in r for r in d1["not_freezable_because"]))
        self.assertEqual([p["zip_sha256"] for p in d1["packages"]], [p["zip_sha256"] for p in d2["packages"]])
        self.assertEqual([p["content_digest"] for p in d1["packages"]], [p["content_digest"] for p in d2["packages"]])
        for p, root in zip(d1["packages"], (self.A, self.B)):
            man = json.loads((root / iso.MANIFEST_FILE).read_text(encoding="utf-8"))
            with zipfile.ZipFile(self.tmp / "d1" / p["zip"]) as z:
                names = z.namelist()
            self.assertEqual(names, sorted(set(man["files"]) | {iso.MANIFEST_FILE}))
            self.assertFalse(any(n.startswith("runs/") for n in names))
        sums = (self.tmp / "d1" / "SHA256SUMS.txt").read_text(encoding="utf-8")
        self.assertTrue(all(p["zip_sha256"] in sums for p in d1["packages"]))
        on_disk = json.loads((self.tmp / "d1" / "FREEZE_DRAFT.json").read_text(encoding="utf-8"))
        self.assertEqual(on_disk["status"], "DRAFT_UNSIGNED")

    def test_never_overwrites_a_draft(self):
        out = self.tmp / "d3"
        freeze.draft(self.A, self.B, out)
        with self.assertRaises(freeze.FreezeError):
            freeze.draft(self.A, self.B, out)

    def test_a_tampered_package_is_refused_and_nothing_is_zipped(self):
        cp = self.tmp / "tampered"
        shutil.copytree(self.A.parent, cp, symlinks=True)
        a, b = cp / self.A.name, cp / self.B.name
        man = json.loads((a / iso.MANIFEST_FILE).read_text(encoding="utf-8"))
        rel = next(k for k, v in man["files"].items() if v["role"] == "common")
        (a / rel).write_text("changed", encoding="utf-8")
        d = freeze.draft(a, b, self.tmp / "d4")
        self.assertEqual((d["status"], d["frozen"], d["packages"]), ("REFUSED", False, []))
        self.assertFalse(list((self.tmp / "d4").glob("*.zip")))
        with self.assertRaises(freeze.FreezeError):  # the ZIP step on its own also refuses changed bytes
            freeze.package_zip(a, self.tmp / "x.zip")


if __name__ == "__main__":
    unittest.main()
