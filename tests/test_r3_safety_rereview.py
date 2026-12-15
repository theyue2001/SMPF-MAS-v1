"""O-P3-02 (engine 0.30.0, RD-R3-REREVIEW-20261204): the governed mandatory re-review, on SYNTHETIC fixtures only.

NATURE OF THE EVIDENCE: scripted engineering verification. Agent answers are scripted (tests.r3_helpers.answer); the
review records written here are TEST records or synthetic reviewer ids (RV-01, RV-02), never anyone's safety review;
no simulated_* role clears a block (that is one of the things tested). Nothing here uses participant data.

Covers the 17 negative tests of the approved spec (S3 section 5) and the positive paths: re-review lifting a block,
re-review confirming it, a reviewed text change answering an earlier block, the N=2 limit, the X05 history, the
engineering-test labels and the append-only property.
"""
import copy
import json
import re
import sqlite3
import unittest
from pathlib import Path
from unittest import mock

from smpf_mas import control, safety_review as sr
from smpf_mas import r3_export as rx
from smpf_mas.exports.check import pdf_text, workbook_text
from smpf_mas.exports.runner import export_run
from smpf_mas.util import read_json

from tests.test_p3_v3_downstream import P3Plumbing
from tests.test_r3_b6 import cli, tag_dr02
from tests.test_r3_eng_p3_01 import fill_values
from tests.test_r3_gov_v2_flows import v2edit
from tests.test_r3_v2_downstream import _events

NOW = "2026-12-04T10:00:00+00:00"


def rec(run, outcome, *extra, rid="RV-01", role="safety_reviewer", req="DR02", cat="safety",
        rationale="SYNTHETIC: reason"):
    return cli("safety-review", run.run_dir, "--requirement", req, "--category", cat, "--outcome", outcome,
               "--reviewer-id", rid, "--reviewer-role", role, "--rationale", rationale, *extra)


def states(run):
    return sr.states(run.ctx.memory.view("human"), run.ctx.condition_id)


def row(run):
    return next(r for r in states(run) if (r["requirement_id"], r["category"]) == ("DR02", "safety"))


class Rereview(P3Plumbing):
    # ------------------------------------------------------------------ fixtures
    # Engine 0.36.0 (research-output rule): nothing waits for a mandatory review, so a review that is recorded is
    # recorded while the run is OPEN - the Step-10 pause - and the run then goes on to complete (a finished run refuses
    # any review, RR-13). The chain rules RR-01..RR-18 are unchanged; what changed is that a block no longer stops or
    # holds the run: it is marked in the release record and the outputs.
    def b1_blocked(self, name, seed):
        folder = self.fresh(name)
        edit = v2edit(tag_dr02)
        case, b1, st = self.b1_v3_to_step10(folder, seed, edit)
        self.assertEqual((st["status"], st["waiting_user_rating"]["step"]), ("waiting_user_rating", 10))
        self.case, self.seed = case, seed
        rec(b1, "block", rationale="SYNTHETIC: night-time false trigger not handled")
        b1 = self.reopen(b1)
        self.assertEqual(row(b1)["status"], "block")
        return folder, edit, b1

    def a_open(self, name, seed):
        folder = self.fresh(name)
        edit = v2edit(tag_dr02)
        a = self.new_a3(folder)
        res = self.a3_to_step10(a, folder, seed, edit)
        self.assertEqual((res["status"], res["waiting_user_rating"]["step"]), ("waiting_user_rating", 10))
        self.seed = seed
        return folder, edit, a

    def finish(self, b1, folder, edit):
        """B1 goes on from the Step-10 pause to the end; it never waits at G4 (engine 0.36.0)."""
        st = self.finish_b1_v3(b1, self.case, folder, self.seed, edit)
        self.assertEqual(st["status"], "completed", st)
        return st

    def refused(self, run, code, outcome, *extra, **kw):
        with self.assertRaises(SystemExit) as cm:
            rec(run, outcome, *extra, **kw)
        m = re.search(r"refused \[([^\]]*)\]", str(cm.exception))
        self.assertTrue(m and code in [c.strip() for c in m.group(1).split(",")],
                        f"expected {code}, got: {cm.exception}")
        return run

    def block_issue(self, run):
        reqs = run.requests()
        self.assertTrue(reqs, "no open request")
        return next(i for i in reqs[0]["issues"] if i["code"] == "R3_SAFETY_REVIEW_BLOCK")

    # ------------------------------------------------------------------ the two probes of S3 (regression)
    def test_01_ordinary_pass_after_block_is_refused_and_the_block_stands(self):
        folder, edit, b1 = self.b1_blocked("rr01", 8101)
        first = row(b1)["review_id"]
        self.refused(b1, "RR-03", "pass")
        self.refused(b1, "RR-03", "conditional", "--conditions", self._cond_file())
        b1 = self.reopen(b1)
        r = row(b1)
        self.assertEqual((r["status"], r["review_id"], r["basis"]), ("block", first, "review"))
        self.assertEqual(len(r["history"]), 1)  # nothing was appended by a refused record
        self.assertTrue([e for e in _events(b1) if e["event_type"] == "safety_review_refused"
                         and "RR-03" in e["details"]["refusal_codes"]])

    def _cond_file(self):
        p = Path(self.runs) / "cond.json"
        p.write_text(json.dumps([{"condition": "SYNTHETIC condition", "responsible_role": "safety_reviewer",
                                  "due": "before prototype"}]), encoding="utf-8")
        return str(p)

    def test_02_a_block_is_marked_never_cleared_and_never_stops_the_run(self):
        """The S3 section 2.1 exit (block -> ordinary pass -> request_revision -> complete) is gone with the G4 wait:
        the ordinary pass is still refused (RR-03), the block stays the effective state, and the run completes with the
        block MARKED as unresolved in the release record (research output; it is not a pass and not a clearance)."""
        folder, edit, b1 = self.b1_blocked("rr02", 8111)
        self.refused(b1, "RR-03", "pass")
        b1 = self.reopen(b1)
        self.finish(b1, folder, edit)
        self.assertEqual(row(b1)["status"], "block")
        rel = cli("r3-release", b1.run_dir)[1]
        self.assertEqual((rel["analysis_status"], rel["safety_open"]["reviews_blocked"]), ("complete", ["DR02:safety"]))
        self.assertEqual([m["status"] for m in rel["mandatory_reviews"]], ["block"])
        self.assertEqual([i["severity"] for q in b1.requests(only_open=False) for i in q["issues"]
                          if i["code"] == "R3_SAFETY_REVIEW_BLOCK"] or ["info"], ["info"])  # a marking, not a stop

    def test_02b_a_stored_ordinary_pass_after_a_block_is_ineffective(self):
        """The chain, not the last record: even a record the refusal rules never saw (written straight into memory, as
        an older engine did) cannot lift a block."""
        folder, edit, b1 = self.b1_blocked("rr02b", 8121)
        view = b1.ctx.memory.view("human")
        doc = copy.deepcopy(view.get(sr.REVIEW_KEY))
        blk = doc["reviews"][0]
        doc["reviews"].append(dict(blk, review_id="SR-LEGACY-PASS", outcome="pass", recorded_at=NOW))
        for k in ("record_type", "record_kind"):
            doc["reviews"][-1].pop(k, None)
        view.put(sr.REVIEW_KEY, doc)
        r = row(b1)
        self.assertEqual((r["status"], r["review_id"]), ("block", blk["review_id"]))
        self.assertEqual([x["review_id"] for x in r["ineffective"]], ["SR-LEGACY-PASS"])
        hist = sr.history(view, "B1")
        self.assertFalse(next(h for h in hist if h["review_id"] == "SR-LEGACY-PASS")["effective_for_current_text"])

    def test_03_a_finished_run_refuses_any_review_and_the_release_marks_the_block(self):
        folder, edit, a = self.a_open("rr11", 8131)
        rec(a, "block", rationale="SYNTHETIC: unmitigated")
        a = self.reopen(a)
        self.assertEqual(self.drive_a3(a, folder, self.seeds(8131), edit)["status"], "completed")  # not stopped (0.36.0)
        a = self.reopen(a)
        before = cli("r3-release", a.run_dir)[1]
        self.assertEqual(before["analysis_status"], "complete")
        self.assertEqual(before["safety_open"]["reviews_blocked"], ["DR02:safety"])
        self.refused(a, "RR-13", "pass")
        a = self.reopen(a)
        self.refused(a, "RR-13", "pass", "--record-type", "re_review", "--supersedes", row(a)["review_id"],
                     "--new-evidence-ref", "E1", "--addresses-block-reason", "x", "--original-blocker-notified",
                     rid="RV-02")
        a = self.reopen(a)
        after = cli("r3-release", a.run_dir)[1]
        self.assertEqual(after["analysis_status"], "complete")
        self.assertEqual([m["status"] for m in after["mandatory_reviews"]], ["block"])  # still marked, never a pass
        self.assertEqual(len(row(a)["history"]), 1)

    # ------------------------------------------------------------------ refusal rules on a blocked B1
    def test_04_refusal_rules_on_a_blocked_b1(self):
        folder, edit, b1 = self.b1_blocked("rr04", 8141)
        blk = row(b1)["review_id"]
        ok = ["--new-evidence-ref", "E1", "--addresses-block-reason", "SYNTHETIC: answered point by point"]

        def rr(code, outcome, *extra, **kw):
            self.refused(b1, code, outcome, "--record-type", "re_review", *extra, **kw)

        rr("RR-02", "pass", "--supersedes", "SR-NOT-THERE", *ok, "--original-blocker-notified", rid="RV-02")  # 3.
        rr("RR-02", "pass", *ok, "--original-blocker-notified", rid="RV-02")  # no supersedes at all
        rr("RR-06", "pass", "--supersedes", blk, "--new-evidence-ref", "E1", "--original-blocker-notified",
           rid="RV-02")  # 4. answer to the block's reason empty
        rr("RR-06", "pass", "--supersedes", blk, *ok, "--original-blocker-notified", rid="RV-02", rationale="")
        rr("RR-05", "pass", "--supersedes", blk, "--addresses-block-reason", "x")  # 5. same person, no change basis
        rr("RR-18", "pass", "--supersedes", blk, "--addresses-block-reason", "x", "--change-basis",
           "reviewer_reconsideration")  # D-7: reconsideration alone
        rr("RR-17", "pass", "--supersedes", blk, *ok, rid="RV-02")  # D-1: a different reviewer, original not notified
        rr("RR-07", "pass", "--supersedes", blk, *ok, "--original-blocker-notified", rid="SIM-01",
           role="simulated_safety_reviewer",
           *("--simulated-authorization-text", "SYNTHETIC authorisation text"))  # 6.
        rr("RR-09", "pass", "--supersedes", blk, *ok, "--original-blocker-notified", "--record-kind", "PERSON",
           rid="TEST-NOT-A-PERSON")  # 8.
        rr("RR-16", "pass", "--supersedes", blk, *ok, "--original-blocker-notified", "--record-kind", "SIMULATED",
           rid="RV-02")
        # RR-01: a re-review needs a block: DR01 has no tag at all (RR-11), a pending pair is covered at unit level
        self.refused(b1, "RR-11", "pass", req="DR01")
        b1 = self.reopen(b1)
        r = row(b1)
        self.assertEqual((r["status"], r["review_id"], len(r["history"])), ("block", blk, 1))  # nothing stored

    def test_05_stricter_block_after_pass_needs_the_pass_it_supersedes(self):
        folder, edit, a = self.a_open("rr16", 8151)
        rec(a, "pass", rid="RV-01")
        a = self.reopen(a)
        first = row(a)["review_id"]
        self.refused(a, "RR-14", "block", rationale="SYNTHETIC: found a risk after the pass")
        a = self.reopen(a)
        rec(a, "block", "--supersedes", first, rationale="SYNTHETIC: found a risk after the pass")
        a = self.reopen(a)
        r = row(a)
        self.assertEqual((r["status"], r["basis"], len(r["history"])), ("block", "review", 2))
        self.assertEqual(r["history"][1]["supersedes_id"], first)
        self.assertEqual(self.drive_a3(a, folder, self.seeds(8151), edit)["status"], "completed")  # 0.36.0: no stop
        self.assertEqual(cli("r3-release", a.run_dir)[1]["safety_open"]["reviews_blocked"], ["DR02:safety"])

    # ------------------------------------------------------------------ positive paths on B1
    def test_06_re_review_lifts_the_block_and_x05_keeps_the_history(self):
        folder, edit, b1 = self.b1_blocked("rr06", 8161)
        blk = row(b1)["review_id"]
        retries_before = b1.state().get("domain_retries")
        cl = rec(b1, "pass", "--record-type", "re_review", "--supersedes", blk, "--new-evidence-ref", "E1",
                 "--addresses-block-reason", "SYNTHETIC: each point of the block answered",
                 "--original-blocker-notified", rid="RV-02", rationale="SYNTHETIC: safeguard in place")[1]["recorded"]
        self.assertEqual((cl["record_type"], cl["record_kind"], cl["supersedes_id"]), ("re_review", "PERSON", blk))
        b1 = self.reopen(b1)
        r = row(b1)
        self.assertEqual((r["status"], r["basis"], r["cleared_block"]["review_id"]), ("pass", "cleared_by_re_review", blk))
        self.finish(b1, folder, edit)
        ev = [e["event_type"] for e in _events(b1)]
        self.assertIn("safety_review_cleared", ev)
        self.assertEqual(b1.state().get("domain_retries"), retries_before)  # no budget used
        self.assertTrue(b1.ctx.log.verify()[0])
        # export: X05 history shows the block that was lifted, the re-review and the summary; old structure intact
        ex = export_run(b1.run_dir)
        doc = read_json(ex["x05"]["path"])
        self.assertEqual(rx.x05_problems(doc) + rx.recompute_problems(doc), [])
        mr = doc["release"]["mandatory_reviews"][0]
        self.assertEqual((mr["status"], mr["basis"], mr["cleared_block_review_id"]), ("passed", "cleared_by_re_review", blk))
        self.assertEqual([(h["record_type"], h["outcome"]) for h in mr["history"]],
                         [("review", "block"), ("re_review", "pass")])
        self.assertEqual(mr["history"][1]["supersedes_id"], blk)
        self.assertEqual(doc["release"]["mandatory_review_summary"]["cleared_blocks"], 1)
        self.assertEqual(doc["release"]["analysis_status"], "complete")
        # backward compatible: an X05 without any of the new optional fields still validates
        old_doc = copy.deepcopy(doc)
        for item in old_doc["release"]["mandatory_reviews"]:
            for k in ("record_type", "record_kind", "basis", "block_confirmed", "cleared_block_review_id",
                      "rereview_count", "history", "prior_block_review_id"):
                item.pop(k, None)
        old_doc["release"].pop("mandatory_review_summary")
        old_doc["release"].pop("contains_review_test_fixture")
        self.assertEqual(rx.x05_problems(old_doc) + rx.recompute_problems(old_doc), [])
        # the exports show the whole history, not only the last record
        _, xt = workbook_text(ex["xlsx"])
        self.assertIn(blk, xt)
        self.assertIn(cl["review_id"], xt)
        self.assertIn(blk, pdf_text(ex["pdf"]))
        # O-S3-03: the legacy design-risk sheet no longer says "pending" next to an X05 that says passed
        from openpyxl import load_workbook
        ws = next(w for w in load_workbook(ex["xlsx"], data_only=True).worksheets if "強制設計審查" in w.title)
        cells = " ".join(str(c) for r_ in ws.iter_rows(values_only=True) for c in r_ if c is not None)
        self.assertIn("R3 強制覆核：通過", cells)
        self.assertNotIn("待審查", cells)

    def test_07_a_re_review_that_confirms_the_block_keeps_the_block(self):
        folder, edit, b1 = self.b1_blocked("rr07", 8171)
        blk = row(b1)["review_id"]
        rec(b1, "block", "--record-type", "re_review", "--supersedes", blk, "--addresses-block-reason",
            "SYNTHETIC: re-reviewed, the block stands", rationale="SYNTHETIC: still unsafe")
        b1 = self.reopen(b1)
        r = row(b1)
        self.assertEqual((r["status"], r["basis"], r["block_confirmed"], r["rereview_count"]),
                         ("block", "block_confirmed", True, 1))
        self.assertTrue([e for e in _events(b1) if e["event_type"] == "safety_review_block_confirmed"])
        # N = 2: the second re-review is allowed, the third is refused (RR-15), the history keeps all of them
        second = rec(b1, "block", "--record-type", "re_review", "--supersedes", row(b1)["review_id"],
                     "--addresses-block-reason", "SYNTHETIC: again", rationale="SYNTHETIC: still unsafe")[1]["recorded"]
        b1 = self.reopen(b1)
        self.assertEqual(row(b1)["rereview_count"], 2)
        self.refused(b1, "RR-15", "block", "--record-type", "re_review", "--supersedes", second["review_id"],
                     "--addresses-block-reason", "SYNTHETIC: a third time")
        self.refused(b1, "RR-15", "pass", "--record-type", "re_review", "--supersedes", second["review_id"],
                     "--new-evidence-ref", "E1", "--addresses-block-reason", "x", "--original-blocker-notified",
                     rid="RV-02")
        b1 = self.reopen(b1)
        self.assertEqual(len(row(b1)["history"]), 3)
        # the superseded block is an old record: re-reviewing it again is refused (RR-02), the chain is a chain
        self.refused(b1, "RR-02", "block", "--record-type", "re_review", "--supersedes", blk,
                     "--addresses-block-reason", "SYNTHETIC: wrong target")
        # a confirmed block does not hold the run (0.36.0): it completes with the block marked as unresolved
        b1 = self.reopen(b1)
        self.finish(b1, folder, edit)
        rel = cli("r3-release", b1.run_dir)[1]
        self.assertEqual((rel["analysis_status"], rel["safety_open"]["reviews_blocked"]), ("complete", ["DR02:safety"]))

    def test_08_append_only_and_verify_run_detects_an_overwritten_record(self):
        folder, edit, b1 = self.b1_blocked("rr15", 8181)
        blk_doc = copy.deepcopy(b1.ctx.memory.view("human").get(sr.REVIEW_KEY))
        v1 = b1.ctx.memory.view("human").latest_version(sr.REVIEW_KEY)
        rec(b1, "pass", "--record-type", "re_review", "--supersedes", blk_doc["reviews"][0]["review_id"],
            "--new-evidence-ref", "E1", "--addresses-block-reason", "x", "--original-blocker-notified", rid="RV-02")
        b1 = self.reopen(b1)
        v = b1.ctx.memory.view("human")
        self.assertEqual(v.get(sr.REVIEW_KEY, v1), blk_doc)  # the earlier version is untouched: records only append
        self.assertEqual(len(v.get(sr.REVIEW_KEY)["reviews"]), 2)
        b1.ctx.memory.close()
        self.assertEqual(control.verify_run(b1.run_dir).get("problems"), [])
        db = Path(b1.run_dir) / "memory.sqlite"
        con = sqlite3.connect(db)
        con.execute("UPDATE entries SET payload=replace(payload, 'block', 'pass') WHERE key=? AND version=?",
                    (sr.REVIEW_KEY, v1))
        con.commit()
        con.close()
        problems = control.verify_run(b1.run_dir).get("problems")
        self.assertTrue(problems, "an overwritten review record was not detected")

    # ------------------------------------------------------------------ labels
    def test_09_a_test_fixture_clearing_is_labelled_engineering_test_only(self):
        folder, edit, b1 = self.b1_blocked("rr17", 8191)
        blk = row(b1)["review_id"]
        tid = "TEST-NOT-A-PERSON"
        cl = rec(b1, "pass", "--record-type", "re_review", "--supersedes", blk, "--new-evidence-ref", "E1",
                 "--addresses-block-reason", "SYNTHETIC TEST RECORD", "--original-blocker-notified", rid=tid,
                 rationale="SYNTHETIC TEST RECORD")[1]["recorded"]
        self.assertEqual(cl["record_kind"], "TEST_FIXTURE")
        self.assertIn("ENGINEERING TEST ONLY", cl["label"])
        b1 = self.reopen(b1)
        self.finish(b1, folder, edit)
        rel = cli("r3-release", b1.run_dir)[1]
        self.assertTrue(rel["contains_review_test_fixture"])
        self.assertTrue(any("ENGINEERING TEST ONLY" in r for r in rel["formal_eligibility"]["reasons"]))
        ex = export_run(b1.run_dir)
        doc = read_json(ex["x05"]["path"])
        self.assertTrue(doc["release"]["contains_review_test_fixture"])
        self.assertEqual(doc["release"]["mandatory_review_summary"]["test_fixture_records"], 1)  # the clearing record
        self.assertIn("ENGINEERING TEST ONLY", doc["note"])
        self.assertEqual([h["record_kind"] for h in doc["release"]["mandatory_reviews"][0]["history"]],
                         ["PERSON", "TEST_FIXTURE"])
        _, xt = workbook_text(ex["xlsx"])
        self.assertIn("ENGINEERING TEST ONLY", xt)
        self.assertIn("ENGINEERING TEST ONLY", pdf_text(ex["pdf"]))


    def test_10_a_dr_text_change_never_clears_a_block_silently(self):
        """The researcher's direction (2026-12-04): a DR revision cannot silently clear a historical safety block. The
        block is on the old text; revised text is stale until it is reviewed AGAIN. Under engine 0.36.0 no G4 request
        offers a revision route any more, so the changed text is simulated by the DR item hash the engine compares
        (the same input the engine reads); the stale pair is listed as unresolved, the block stays in the history."""
        folder, edit, b1 = self.b1_blocked("rr10", 8201)
        blk = row(b1)
        self.finish(b1, folder, edit)
        view = b1.ctx.memory.view("human")
        changed = [{"requirement_id": "DR02", "category": "safety", "dr_item_hash": "hash-after-a-text-change",
                    "note": None}]
        with mock.patch.object(sr, "subjects", return_value=changed):
            rows = sr.states(view, "B1")
        r = rows[0]
        self.assertNotEqual(r["dr_item_hash"], blk["dr_item_hash"])
        self.assertEqual(r["status"], "stale")  # not pass, not cleared: reviewed again first
        self.assertEqual(r["prior_block_uncleared"]["review_id"], blk["review_id"])
        self.assertEqual(r["history"][0]["review_id"], blk["review_id"])  # the block is still there
        from smpf_mas import r3_lifecycle as lc
        rel = lc.release("B1", {"status": "completed"}, rows, {"evaluation_mode": "DEVELOPMENT"}, False, True)
        self.assertEqual((rel["analysis_status"], rel["safety_open"]["reviews_pending"]), ("complete", ["DR02:safety"]))
        self.assertTrue(rel["safety_open"]["any"])  # listed as unresolved; never a pass


class RuleUnits(unittest.TestCase):
    """The pure rule check (check_record), no run: the cases a run cannot reach (FORMAL, real case, DR text change)."""
    H1, H2 = "hash-v1", "hash-v2"

    def block(self, h=None, rid="SR-1", by="RV-01"):
        return {"review_id": rid, "requirement_id": "DR02", "category": "safety", "dr_item_hash": h or self.H1,
                "outcome": "block", "reviewer_id": by, "reviewer_role": "safety_reviewer", "recorded_at": NOW,
                "record_type": "review", "record_kind": "PERSON"}

    def check(self, recs, h=None, **kw):
        base = dict(subj={"requirement_id": "DR02", "category": "safety", "dr_item_hash": h or self.H1}, recs=recs,
                    outcome="pass", record_type="review", record_kind=None, reviewer_id="RV-02",
                    reviewer_role="safety_reviewer", rationale="SYNTHETIC", conditions=[], supersedes_id=None,
                    change_basis=[], new_evidence_refs=[], design_change_ref=None, addresses_block_reason=None,
                    designation_ref=None, countersign_ref=None, original_blocker_notified=False, authorization="",
                    config={"evaluation_mode": "DEVELOPMENT", "synthetic_test_only": True},
                    case_meta={"case_type": "synthetic"}, development=True, run_status="running")
        base.update(kw)
        errs, derived = sr.check_record(**base)
        return sorted({c for c, _ in errs if c}), derived

    def test_rr01_a_re_review_needs_a_block(self):
        codes, _ = self.check([], record_type="re_review", supersedes_id="SR-X", addresses_block_reason="x",
                              new_evidence_refs=["E1"], original_blocker_notified=True)
        self.assertEqual(codes, ["RR-01"])
        passed = dict(self.block(), outcome="pass")
        codes, _ = self.check([passed], record_type="re_review", supersedes_id="SR-1", addresses_block_reason="x",
                              new_evidence_refs=["E1"], original_blocker_notified=True)
        self.assertEqual(codes, ["RR-01"])

    def test_rr08_a_test_fixture_only_in_an_engineering_test_run(self):
        real = dict(config={"evaluation_mode": "DEVELOPMENT"}, case_meta={"case_type": "real"})
        codes, d = self.check([], reviewer_id="TEST-NOT-A-PERSON", **real)  # inferred TEST_FIXTURE
        self.assertEqual((codes, d["record_kind"]), (["RR-08"], "TEST_FIXTURE"))
        codes, _ = self.check([], reviewer_id="TEST-NOT-A-PERSON", record_kind="TEST_FIXTURE", **real)
        self.assertEqual(codes, ["RR-08"])
        synthetic_without_marker = dict(config={"evaluation_mode": "DEVELOPMENT"}, case_meta={"case_type": "synthetic"})
        codes, _ = self.check([], reviewer_id="TEST-NOT-A-PERSON", **synthetic_without_marker)
        self.assertEqual(codes, ["RR-08"])
        codes, d = self.check([], reviewer_id="TEST-NOT-A-PERSON")  # synthetic + engineering marker: allowed
        self.assertEqual((codes, d["record_kind"]), ([], "TEST_FIXTURE"))
        codes, _ = self.check([], reviewer_id="TEST-NOT-A-PERSON", record_kind="PERSON")
        self.assertEqual(codes, ["RR-09"])
        codes, _ = self.check([], reviewer_id="SYNTHETIC_REVIEWER", record_kind="PERSON", **real)
        self.assertEqual(codes, ["RR-09"])

    def test_rr10_a_changed_text_needs_a_new_first_review_not_a_re_review(self):
        codes, _ = self.check([self.block()], h=self.H2, record_type="re_review", supersedes_id="SR-1",
                              addresses_block_reason="x", new_evidence_refs=["E1"], original_blocker_notified=True)
        self.assertEqual(codes, ["RR-10"])

    def test_text_change_review_must_answer_the_block_and_is_never_silent(self):
        b = [self.block()]
        # a first review of the changed text that says nothing about the earlier block is refused
        codes, _ = self.check(b, h=self.H2, original_blocker_notified=True)
        self.assertEqual(codes, ["RR-06"])
        ok = dict(addresses_block_reason="SYNTHETIC: the revised text removes the trigger",
                  original_blocker_notified=True)
        codes, d = self.check(b, h=self.H2, **ok)
        self.assertEqual(codes, [])
        self.assertEqual(d["clears_block_of"], {"review_id": "SR-1", "dr_item_hash": self.H1})
        self.assertEqual(d["change_basis"], ["dr_text_changed"])  # fixed by the engine, not self-reported
        codes, _ = self.check(b, h=self.H2, addresses_block_reason="x")  # a different person must note the notice
        self.assertEqual(codes, ["RR-17"])
        codes, _ = self.check(b, h=self.H2, addresses_block_reason="x", reviewer_id="RV-01")  # the same blocker: ok
        self.assertEqual(codes, [])
        codes, _ = self.check(b, h=self.H2, reviewer_id="SIM-01", reviewer_role="simulated_safety_reviewer",
                              authorization="SYNTHETIC", **ok)
        self.assertEqual(codes, ["RR-07"])  # a simulated record never clears an earlier block
        codes, d = self.check(b, h=self.H2, outcome="block", rationale="SYNTHETIC")  # a block needs no answer
        self.assertEqual((codes, d.get("clears_block_of")), ([], None))
        # a block that nothing blocked before: a plain first review
        codes, d = self.check([dict(self.block(), outcome="pass")], h=self.H2)
        self.assertEqual((codes, d.get("clears_block_of")), ([], None))

    def test_state_of_a_text_change_review_and_of_a_stale_pair(self):
        def subj(h):
            return mock.patch.object(sr, "subjects", return_value=[{"requirement_id": "DR02", "category": "safety",
                                                                    "dr_item_hash": h, "note": None}])
        view = _FakeView([self.block(h=self.H1)], self.H2)
        with subj(self.H2):
            rows = sr.states(view, "B1")
        self.assertEqual(rows[0]["status"], "stale")
        self.assertEqual(rows[0]["prior_block_uncleared"]["review_id"], "SR-1")
        clearing = dict(self.block(h=self.H2, rid="SR-2", by="RV-02"), outcome="pass",
                        clears_block_of={"review_id": "SR-1", "dr_item_hash": self.H1})
        view = _FakeView([self.block(h=self.H1), clearing], self.H2)
        with subj(self.H2):
            row2 = sr.states(view, "B1")[0]
        self.assertEqual((row2["status"], row2["basis"], row2["cleared_block"]["review_id"]),
                         ("pass", "cleared_by_text_change", "SR-1"))
        self.assertEqual([h["review_id"] for h in row2["history"]], ["SR-1", "SR-2"])  # the block stays in the history

    def test_rr04_formal_needs_designation_and_countersign(self):
        formal = dict(config={"evaluation_mode": "FORMAL", "formal_evaluation": True}, development=False,
                      case_meta={"case_type": "real"})
        b = [self.block()]
        clearing = dict(record_type="re_review", supersedes_id="SR-1", addresses_block_reason="x",
                        new_evidence_refs=["E1"], original_blocker_notified=True)
        codes, _ = self.check(b, **clearing, **formal)
        self.assertEqual(codes, ["RR-04"])
        codes, _ = self.check(b, designation_ref="DES-1", **clearing, **formal)  # designation but no countersign
        self.assertEqual(codes, ["RR-04"])
        codes, _ = self.check(b, designation_ref="DES-1", countersign_ref="CS-1", **clearing, **formal)
        self.assertEqual(codes, [])
        cfg = dict(formal["config"], designated_reviewers=["RV-09"])
        codes, _ = self.check(b, designation_ref="DES-1", countersign_ref="CS-1", **clearing,
                              **dict(formal, config=cfg))
        self.assertEqual(codes, ["RR-04"])  # a reviewer outside the researcher's list

    def test_rr13_and_the_chain_rules(self):
        for status in ("completed", "stopped", "failed"):
            codes, _ = self.check([], run_status=status)
            self.assertEqual(codes, ["RR-13"])
        codes, _ = self.check([], run_status="waiting_safety_review")
        self.assertEqual(codes, [])
        # re-review limit comes from the config
        cfg = {"evaluation_mode": "DEVELOPMENT", "synthetic_test_only": True, "safety_rereview_limit": 1}
        b1 = self.block()
        rr = dict(self.block(rid="SR-2"), record_type="re_review", supersedes_id="SR-1")
        codes, _ = self.check([b1, rr], record_type="re_review", supersedes_id="SR-2", addresses_block_reason="x",
                              outcome="block", config=cfg)
        self.assertEqual(codes, ["RR-15"])
        codes, _ = self.check([b1, rr], record_type="re_review", supersedes_id="SR-2", addresses_block_reason="x",
                              outcome="block")  # default N = 2: one used, one left
        self.assertEqual(codes, [])


class _FakeView:
    """Just enough of a memory view for safety_review.states(): a stage-2 output with one tagged DR."""

    def __init__(self, records, current_hash):
        self._records, self._hash = records, current_hash

    def get(self, key, version=None):
        if key == sr.REVIEW_KEY:
            return {"reviews": self._records}
        return None


if __name__ == "__main__":
    unittest.main()
