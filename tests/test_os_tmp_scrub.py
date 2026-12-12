"""T16 residual (engine 0.31.0): the sequential workflow with interleaved pauses leaves no OS-temp residue from one
condition for the other. T16 itself (simultaneous execution) stays NOT accepted; this is the validated alternative.
Real package build, synthetic case, a synthetic stand-in for /tmp/claude-<uid>."""
import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from smpf_mas.isolation import package as iso
from smpf_mas.util import read_json

from tests.helpers import SYN, SYN_CONFIG


class OsTmpScrub(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="smpf_scrub_"))
        cls.rec = iso.build(SYN[0], out_root=cls.tmp / "pk", config_path=SYN_CONFIG, audit_base=cls.tmp / "audit",
                            build_id="ISO-UT-SCRUB")
        cls.A = Path(cls.rec["packages"]["A"]["project_root"])
        cls.B = Path(cls.rec["packages"]["B1"]["project_root"])

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def fake_tmp(self):
        base = self.tmp / f"claude-{self._testMethodName}"
        base.mkdir()
        for pkg, token in ((self.A, "CANARY-FROM-A"), (self.B, "CANARY-FROM-B")):
            d = base / iso._claude_tmp_key(pkg) / "tasks"
            d.mkdir(parents=True)
            (d / "out.txt").write_text(token, encoding="utf-8")
        other = base / "-Users-someone-else-project"
        other.mkdir()
        (other / "keep.txt").write_text("not ours", encoding="utf-8")
        return base

    def test_key_is_the_absolute_path_with_every_non_alphanumeric_replaced(self):
        self.assertEqual(iso._claude_tmp_key(Path("/Users/x/Pkg_One/Sub-Dir")), "-Users-x-Pkg-One-Sub-Dir")

    def test_scrub_removes_both_packages_dirs_logs_hashes_and_spares_everything_else(self):
        base = self.fake_tmp()
        rec = iso.os_tmp_scrub(self.B, tmp_base=base)  # B1 is about to start: the sibling's residue must be gone
        self.assertEqual(set(rec["scrubbed"]), {"own", f"sibling:{self.A.name}"})
        for label, x in rec["scrubbed"].items():
            self.assertTrue(x["removed"])
            self.assertEqual(x["files_removed"], 1)
            self.assertEqual(len(x["listing"][0]["sha256"]), 64)
        self.assertEqual(sorted(p.name for p in base.iterdir()), ["-Users-someone-else-project"])
        self.assertEqual((base / "-Users-someone-else-project" / "keep.txt").read_text(), "not ours")
        self.assertEqual(rec["other_entries_not_touched"], 1)
        self.assertIn(hashlib.sha256(b"CANARY-FROM-A").hexdigest(), json.dumps(rec))  # identifiable
        self.assertNotIn("CANARY-FROM-A", json.dumps(rec))  # the content itself is not kept
        ident = read_json(self.B / iso.PACKAGE_FILE)
        log = Path(ident["audit_root"]) / iso.PAIR_LOG
        events = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines() if x.strip()]
        self.assertTrue([e for e in events if e.get("kind") == "os_tmp_scrubbed"])

    def test_no_residue_means_nothing_to_do_and_a_missing_base_is_fine(self):
        rec = iso.os_tmp_scrub(self.A, tmp_base=self.tmp / "does-not-exist")
        self.assertEqual(rec["scrubbed"], {})
        empty = self.tmp / "claude-empty"
        empty.mkdir()
        self.assertEqual(iso.os_tmp_scrub(self.A, tmp_base=empty)["scrubbed"], {})

    def test_simultaneous_execution_is_still_refused_by_the_pair_lock(self):
        pol = read_json(self.A / iso.PACKAGE_FILE)["parallel_execution"]
        self.assertFalse(pol["allowed"])
        specs = iso.session_lock_specs(self.A.parent, read_json(self.A / iso.PACKAGE_FILE)["condition_id"], pol)
        self.assertIn("pair", [s["kind"] for s in specs])


if __name__ == "__main__":
    unittest.main()
