"""Engine patch (RD-R3-M2-IMPL-20261204, S5 M-4): the gate issue exposes `content_hash` additively.

`make_issue` always computed subject_hash = sha256(content)[:16] and folded it into issue_id; it was never written to the
issue. M-4 (adopted): write it as `content_hash`. issue_id and its calculation do NOT change, so every recorded run
(historical and new) reproduces; an older report simply has no `content_hash`. Nothing else in a report changes.

Synthetic fixtures only. The pinned values below were produced by engine 0.29.2 (bf22ff5) BEFORE this change.
"""
import json
import unittest
from pathlib import Path

from smpf_mas.agents.quality import make_issue
from smpf_mas.schema import validate_named
from smpf_mas.util import sha256_obj

# issue ids pinned from the unchanged engine (bf22ff5)
PIN_WITH_CONTENT = ("G2", "DR_TECHNICAL_ASSUMPTION_UNVERIFIED", "DR01", {"requirement_id": "DR01", "text": "synthetic"},
                    "0de38530c4233a11", "cbe4ab188797cffc")
PIN_NO_CONTENT = ("G1", "SCHEMA_INVALID", "stage1", "03bb87b4deaecce7")


class ContentHash(unittest.TestCase):
    def test_issue_id_is_unchanged_and_content_hash_is_the_already_computed_subject_hash(self):
        g, code, subj, content, issue_id, chash = PIN_WITH_CONTENT
        i = make_issue(g, code, "escalate", subj, "m", waivable=True, content=content, evidence_ids=["SYN-E001"])
        self.assertEqual(i["issue_id"], issue_id)                       # the calculation did not change
        self.assertEqual(i["content_hash"], chash)
        self.assertEqual(i["content_hash"], sha256_obj(content)[:16])
        self.assertEqual(i["issue_id"], sha256_obj([g, code, subj, i["content_hash"]])[:16])

    def test_an_issue_without_content_has_no_content_hash_and_keeps_its_id(self):
        g, code, subj, issue_id = PIN_NO_CONTENT
        i = make_issue(g, code, "blocked", subj, "m")
        self.assertEqual(i["issue_id"], issue_id)
        self.assertNotIn("content_hash", i)
        self.assertEqual(i["issue_id"], sha256_obj([g, code, subj, "-"])[:16])

    def test_changed_content_changes_content_hash_and_issue_id_together_same_lineage(self):
        a = make_issue("G2", "X", "escalate", "DR01", "m", waivable=True, content={"t": 1})
        b = make_issue("G2", "X", "escalate", "DR01", "m", waivable=True, content={"t": 2})
        c = make_issue("G2", "X", "escalate", "DR01", "m", waivable=True, content={"t": 1})
        self.assertNotEqual(a["content_hash"], b["content_hash"])
        self.assertNotEqual(a["issue_id"], b["issue_id"])
        self.assertEqual((a["issue_id"], a["content_hash"]), (c["issue_id"], c["content_hash"]))

    def test_the_gate_report_schema_accepts_both_old_and_new_issue_records(self):
        base = {"gate_id": "G2", "attempt": 1, "decision": "pass", "checked_at": "2026-12-04T00:00:00+00:00",
                "checked_by": "quality_checker", "numeric_thresholds": "not_calibrated", "input_refs": {}}
        old = {"issue_id": "0de38530c4233a11", "code": "X", "severity": "info", "subject": "DR01", "message": "m",
               "waivable": True, "resolution": "informational"}
        new = dict(old, content_hash="cbe4ab188797cffc")
        for issues in ([old], [new], [old, new]):
            self.assertEqual(validate_named("gate_report", dict(base, issues=issues)), [], issues)
        self.assertNotEqual(validate_named("gate_report", dict(base, issues=[dict(old, content_hash="short")])), [])
        self.assertNotEqual(validate_named("gate_report", dict(base, issues=[dict(old, other="x")])), [])


class InRealRuns(unittest.TestCase):
    """In a real synthetic B1 run every gate issue that has content carries content_hash and its issue_id still obeys
    the unchanged formula; a run recorded before this change (no content_hash) is read by the measurement tool too."""

    def test_gate_reports_of_a_run(self):
        from tests.test_p3_v3_downstream import P3Plumbing

        class _T(P3Plumbing):
            def runTest(self):
                pass
        t = _T()
        t.setUp()
        try:
            folder = t.folder()
            _, b1, st, _ = t.b1_v3(folder, t.seeds(7101))
            rows = []
            import sqlite3
            c = sqlite3.connect(f"file:{b1.run_dir}/memory.sqlite?mode=ro&immutable=1", uri=True)
            for key, pl in c.execute("select key,payload from entries where key like 'gate/G_/report'"):
                for i in json.loads(pl)["issues"]:
                    rows.append((key.split("/")[1], i))
            self.assertTrue(rows, "the run produced gate issues")
            for gate, i in rows:
                if "content_hash" in i:
                    self.assertEqual(i["issue_id"], sha256_obj([gate, i["code"], i["subject"], i["content_hash"]])[:16])
                else:
                    self.assertEqual(i["issue_id"], sha256_obj([gate, i["code"], i["subject"], "-"])[:16])
            self.assertTrue(any("content_hash" in i for _, i in rows), "at least one issue with content")
        finally:
            t.tearDown()


if __name__ == "__main__":
    unittest.main()
