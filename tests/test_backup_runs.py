"""tools/backup_runs.py: verified snapshot, tamper detection, restore safety.
Synthetic runs in temp dirs only."""
from __future__ import annotations

import importlib.util
import json
import os
import stat
import unittest
import zipfile

from smpf_mas.reviewer import review_until_blocked
from smpf_mas.util import ROOT

from .helpers import SYN, TmpCase

_spec = importlib.util.spec_from_file_location("backup_runs", ROOT / "tools" / "backup_runs.py")
br = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(br)


class TestBackupRuns(TmpCase):
    def setUp(self):
        super().setUp()
        case, run = self.mas(SYN[0])
        review_until_blocked(run, case)  # stops at the G4 method decision (open request)
        self.state = run.state()
        run.close()
        self.case_dir = self.runs / case.case_id
        self.dest = self.tmp / "backups"

    def tearDown(self):
        for p in self.dest.rglob("*") if self.dest.exists() else []:
            os.chmod(p, stat.S_IWRITE | stat.S_IREAD)
        super().tearDown()

    def test_snapshot_is_byte_identical_and_restorable(self):
        before = br._hashes(self.case_dir)
        res = br.snapshot(self.case_dir, self.dest, "unit")
        self.assertEqual(br._hashes(self.case_dir), before)          # source untouched (read-only access)
        with open(res["manifest"], encoding="utf-8") as fh:
            man = json.load(fh)
        self.assertEqual({f["path"]: f["sha256"] for f in man["files"]}, before)
        self.assertEqual(len(man["runs"]), 1)
        self.assertEqual(man["runs"][0]["state"]["phase"], self.state["phase"])
        self.assertTrue(man["runs"][0]["execution_log"]["chain_ok"])
        self.assertFalse(os.access(res["archive"], os.W_OK))           # archive marked read-only
        rep = br.verify(res["archive"])
        self.assertTrue(rep["ok"], rep)
        self.assertEqual(rep["runs"][0]["engine_open"]["phase"], self.state["phase"])

    def test_tampered_archive_is_refused(self):
        res = br.snapshot(self.case_dir, self.dest, "unit")
        os.chmod(res["archive"], stat.S_IWRITE | stat.S_IREAD)
        with zipfile.ZipFile(res["archive"], "a") as z:
            z.writestr("extra.txt", "x")
        with self.assertRaises(SystemExit):
            br.verify(res["archive"])

    def test_restore_never_overwrites(self):
        res = br.snapshot(self.case_dir, self.dest, "unit")
        target = self.tmp / "restore"
        (target / self.case_dir.name).mkdir(parents=True)
        (target / self.case_dir.name / "keep.txt").write_text("existing", encoding="utf-8")
        with self.assertRaises(SystemExit):
            br.restore(res["archive"], target)
        self.assertEqual((target / self.case_dir.name / "keep.txt").read_text(encoding="utf-8"), "existing")


if __name__ == "__main__":
    unittest.main()
