"""QC consistency / first-pass analysis (engine 0.4.7): read-only, deterministic counts."""
import copy
import hashlib
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from unittest import mock

from smpf_mas import cli, qc_consistency as qcc
from smpf_mas.reviewer import review_until_blocked

from tests.helpers import SYN, TmpCase


class FakeView:
    def __init__(self):
        self.d = {}

    def put(self, key, payload):
        self.d.setdefault(key, []).append(copy.deepcopy(payload))
        return len(self.d[key])

    def latest_version(self, key):
        return len(self.d.get(key, [])) or None

    def get(self, key, version=None):
        rows = self.d.get(key) or []
        if not rows:
            return None
        return copy.deepcopy(rows[(version or len(rows)) - 1])


def req_payload(dr02_text="DR02 text"):
    return {"status": "proposed", "requirements": [
        {"requirement_id": "DR01", "requirement_text": "DR01 text", "evidence_ids": ["E01"], "status": "proposed",
         "relations": [{"need_id": "UR01", "strength": 9, "direction": "positive"}]},
        {"requirement_id": "DR02", "requirement_text": dr02_text, "evidence_ids": ["E02"], "status": "proposed",
         "relations": [{"need_id": "UR01", "strength": 0, "direction": "none"}]}],
        "roof": [{"requirement_a": "DR01", "requirement_b": "DR02", "correlation": "weak_positive",
                  "rationale": "shared state", "evidence_ids": ["E01"], "status": "proposed"}]}


ITEMS = ["DR01", "DR02", "DR01|UR01", "roof:DR01~DR02"]


def qc(version, scope, verdicts, findings=()):
    return {"status": "completed", "scope": scope, "subject_ref": {"key": "stage2/requirements", "version": version},
            "findings": [dict(f) for f in findings], "prompt_version": "quality_checker/semantic_qc@v4+x",
            "coverage": {"complete": True, "verdict_by_item": verdicts}}


F_DR01 = {"code": "EVIDENCE_DOES_NOT_SUPPORT", "subject": "DR01", "evidence_ids": ["E01"], "message": "m"}
F_ROOF = {"code": "RELATION_DOUBT", "subject": "roof:DR01~DR02", "evidence_ids": ["E01"], "message": "m"}


def scenario():
    v = FakeView()
    v.put("stage2/requirements", req_payload())            # v1
    v.put("stage2/requirements", req_payload("DR02 new"))  # v2: DR02 revised
    v.put("stage2/requirements", req_payload("DR02 new"))  # v3: same content as v2
    ok = {i: "ok" for i in ITEMS}
    v.put("gate/G2/semantic_qc", qc(1, "full", ok))                                                     # QC1
    v.put("gate/G2/semantic_qc", qc(2, "impact", {"DR02": "ok", "roof:DR01~DR02": "ok"}))              # QC2
    v.put("gate/G2/semantic_qc", qc(2, "full", dict(ok, DR01="finding", **{"roof:DR01~DR02": "finding"}),
                                    [F_DR01, F_ROOF]))                                                  # QC3
    v.put("gate/G2/semantic_qc", qc(3, "full", dict(ok, DR01="finding"), [F_DR01]))                     # QC4
    v.put("gate/G2/report", {"issues": [{"code": "SEMANTIC_QC_RELATION_DOUBT", "subject": "roof:DR01~DR02",
                                         "resolution": "waived_by_human"}]})
    return v


STUB_TRACK = {"first_pass": {"available": True, "first_pass_findings": 2,
                             "latent_later": [{"round": 3, "code": "SEMANTIC_QC_X", "subject": "DR01"}]}}


class TestCounts(unittest.TestCase):
    def setUp(self):
        self.v = scenario()
        patcher = mock.patch.object(qcc.qc_rounds, "track", return_value=STUB_TRACK)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.r = qcc.analyse(self.v, "G2")

    def pair(self, a, b):
        return next(p for p in self.r["full_agreement"]["pairs"] if (p["a"], p["b"]) == (a, b))

    def test_only_unchanged_items_are_compared(self):
        c = self.pair(1, 3)["counts"]
        self.assertEqual(c["changed_items"], 1)  # DR02 was revised between v1 and v2
        self.assertEqual(c["comparable"], 3)
        self.assertEqual(c["raised_on_unchanged"], 2)  # DR01 and the roof: ok on v1, finding on unchanged v2
        self.assertEqual(c["agree_ok"], 1)

    def test_accepted_finding_not_raised_again_is_not_variance(self):
        c = self.pair(3, 4)["counts"]
        self.assertEqual(c["agree_finding"], 1)  # DR01 raised by both
        self.assertEqual(c["dropped_accepted_earlier"], 1)  # roof accepted by a person in between
        self.assertEqual(c["dropped_not_accepted"], 0)
        self.assertEqual(self.pair(3, 4)["agreement"], round(3 / 4, 3))

    def test_impact_vs_full_same_version(self):
        (x,) = self.r["impact_vs_full"]
        self.assertEqual((x["impact"], x["full"], x["items"]), (2, 3, 2))
        self.assertEqual([d["item"] for d in x["disagree"]], ["roof:DR01~DR02"])  # impact ok, full finding
        self.assertEqual(x["full_findings_outside_impact"], ["DR01"])

    def test_finding_persistence(self):
        rows = {(r["review"], r["item"]): r["outcome"] for r in self.r["finding_persistence"]["rows"]}
        self.assertEqual(rows[(3, "DR01")], "raised_again_same_identity")
        self.assertEqual(rows[(3, "roof:DR01~DR02")], "not_raised_accepted_earlier")
        self.assertEqual(rows[(4, "DR01")], "no_later_review_on_unchanged_item")

    def test_first_pass_proxy(self):
        self.assertEqual(self.r["first_pass"]["coverage_proxy"], round(2 / 3, 3))

    def test_analysis_never_mutates_the_view(self):
        before = copy.deepcopy(self.v.d)
        qcc.analyse(self.v, "G2")
        self.assertEqual(self.v.d, before)

    def test_markdown_renders(self):
        md = qcc.render_markdown("TEST", [self.r])
        self.assertIn("QC v1（1）→ v3（2）", md)
        self.assertIn("raised_on_unchanged", md)


class TestReadOnlyOnARealRun(TmpCase):
    def test_reader_adds_no_access_rows_and_changes_no_byte(self):
        case, run = self.mas(SYN[0])
        review_until_blocked(run, case)
        rd = Path(run.run_dir)
        run.close()
        db = rd / "memory.sqlite"
        before = hashlib.sha256(db.read_bytes()).hexdigest()
        with closing(sqlite3.connect(db)) as con:
            rows = con.execute("SELECT COUNT(*) FROM access").fetchone()[0]
        out = self.tmp / "qcc"
        self.assertEqual(cli.main(["qc-consistency", str(rd), "--out", str(out)]), 0)
        self.assertEqual(hashlib.sha256(db.read_bytes()).hexdigest(), before)
        with closing(sqlite3.connect(db)) as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM access").fetchone()[0], rows)
        self.assertTrue(list(out.glob("QC_consistency_*.md")))
        self.assertFalse((rd / "reports").exists(), "nothing written into the run without --out")

    def test_readonly_view_cannot_write(self):
        case, run = self.mas(SYN[0])
        rd = Path(run.run_dir)
        run.close()
        v = qcc.ReadOnlyView(rd)
        try:
            with self.assertRaises(sqlite3.OperationalError):
                v.con.execute("INSERT INTO access (actor) VALUES ('x')")
        finally:
            v.close()
