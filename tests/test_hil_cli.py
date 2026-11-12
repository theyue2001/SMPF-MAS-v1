"""hil_cli is read-only: it changes neither the run's files nor any Gate outcome (no LLM)."""
import hashlib
import json
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path

from smpf_mas import hil_cli


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _make_run(td: Path) -> Path:
    run = td / "run"
    run.mkdir()
    con = sqlite3.connect(run / "memory.sqlite")
    con.execute("CREATE TABLE entries (id INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT, condition_id TEXT, run_id TEXT,"
                " key TEXT, version INTEGER, payload TEXT, payload_hash TEXT, evidence_ids TEXT, writer TEXT, created_at TEXT)")
    rep = {"gate_id": "G2", "attempt": 2, "decision": "escalate_to_human", "summary": {}, "numeric_thresholds": "not_calibrated",
           "issues": [
               {"issue_id": "a1", "code": "REQUIREMENT_NEEDS_REVIEW", "severity": "escalate", "subject": "DR01", "message": "m",
                "waivable": True, "requires_input": None, "evidence_ids": ["E01"], "resolution": "open"},
               {"issue_id": "b1", "code": "IMPORTANCE_MISSING", "severity": "blocked", "subject": "UR03", "message": "m",
                "waivable": False, "requires_input": "importance_records", "evidence_ids": [], "resolution": "open"}]}
    con.execute("INSERT INTO entries(case_id,condition_id,run_id,key,version,payload,payload_hash,evidence_ids,writer,created_at)"
                " VALUES('c','B1','r','gate/G2/report',1,?,'h','[]','quality_checker','t')", (json.dumps(rep),))
    con.commit()
    con.close()
    return run


class HilCli(unittest.TestCase):
    def test_triage_and_package_are_read_only(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            run = _make_run(Path(td))
            before = _sha(run / "memory.sqlite")
            t = hil_cli.triage_report(run)
            self.assertEqual(t["gate"], "G2")
            self.assertEqual(t["open_by_level"], {"L2": 1, "L3": 1})
            pkg = hil_cli.build(run)
            ids = decision_ids = decision_package_ids(pkg)
            self.assertEqual(sorted(ids), ["a1", "b1"])
            self.assertEqual(before, _sha(run / "memory.sqlite"))
            self.assertEqual(sorted(p.name for p in run.iterdir()), ["memory.sqlite"])


def decision_package_ids(pkg):
    from smpf_mas import decision_package
    return decision_package.package_issue_ids(pkg)


if __name__ == "__main__":
    unittest.main()
