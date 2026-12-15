"""Engine 0.36.0 (RESEARCH-OUTPUT RULE, researcher direction 2026-12-15): the append-only CORRECTION record that marks an
earlier mandatory-review record invalid (for example one whose reviewer id, role and reason were template placeholders),
on SYNTHETIC fixtures only.

NATURE OF THE EVIDENCE: scripted engineering verification. The review records written here are synthetic (the
placeholder strings stand for the defect being corrected); nothing here is anyone's safety review and no participant data
is used.

What is checked: the original record is never rewritten or deleted; the corrected record stops counting (status falls
back to pending, the release lists it as an unresolved item); the history keeps it, flagged; refusals; the exports and
X05 mark the invalidation; an earlier X05 stays untouched and a new export seals a new file; every number is unchanged.
"""
import hashlib
import json

from smpf_mas import r3_export as rx
from smpf_mas import safety_review as sr
from smpf_mas.exports.check import pdf_text, workbook_text
from smpf_mas.exports.runner import export_run
from smpf_mas.util import read_json

from tests.test_r3_b6 import Flows, cli, tag_dr02

PLACEHOLDER = dict(rid="你的代號", role="你的角色", rationale="你的審查理由")
REASON = "SYNTHETIC: the record carries template placeholder text, not a named person's review"
AUTH = "SYNTHETIC researcher dialogue instruction (test)"
BY = "SYNTHETIC recorder (test)"


def sha(path) -> str:
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


class Invalidation(Flows):
    def placeholder_review(self, run, outcome="pass"):
        return cli("safety-review", run.run_dir, "--requirement", "DR02", "--category", "safety", "--outcome", outcome,
                   "--reviewer-id", PLACEHOLDER["rid"], "--reviewer-role", PLACEHOLDER["role"],
                   "--rationale", PLACEHOLDER["rationale"])[1]["recorded"]

    def invalidate(self, run, *ids, reason=REASON, authority=AUTH, by=BY):
        args = ["safety-review-invalidate", run.run_dir, "--reason", reason, "--authority", authority,
                "--recorded-by", by]
        for i in ids:
            args += ["--review-id", i]
        return cli(*args)

    def finished_with_placeholder_review(self):
        folder = self.folder()
        run = self.new_a(folder)
        self.drive_a_to_step10(run, folder, edit=tag_dr02)
        rec = self.placeholder_review(run)
        run = self.reopen(run)
        self.assertEqual(self.drive_a(run, folder, edit=tag_dr02)["status"], "completed")
        return folder, run, rec

    def rows(self, run):
        return sr.states(run.ctx.memory.view("human"), run.ctx.condition_id)

    # ------------------------------------------------------------------ the correction itself
    def test_the_original_record_is_kept_and_stops_counting(self):
        folder, run, rec = self.finished_with_placeholder_review()
        before = cli("r3-release", run.run_dir)[1]
        self.assertEqual([m["status"] for m in before["mandatory_reviews"]], ["pass"])  # as the engine counted it
        self.assertFalse(before["safety_open"]["any"])
        view = run.ctx.memory.view("human")
        v1 = view.latest_version(sr.REVIEW_KEY)
        original = json.dumps(view.get(sr.REVIEW_KEY), sort_keys=True, ensure_ascii=False)
        n_events = len(self.events(run))
        run.ctx.memory.close()
        code, out = self.invalidate(run, rec["review_id"])
        self.assertEqual(code, 0)
        self.assertEqual([c["review_id"] for c in out["corrections"]], [rec["review_id"]])
        from smpf_mas.runs import open_run
        run = open_run(run.run_dir)
        view = run.ctx.memory.view("human")
        # append-only: the review store is byte-for-byte what it was, an earlier version is still readable
        self.assertEqual(json.dumps(view.get(sr.REVIEW_KEY), sort_keys=True, ensure_ascii=False), original)
        self.assertEqual(view.latest_version(sr.REVIEW_KEY), v1)
        cor = view.get(sr.CORRECTION_KEY)["corrections"]
        self.assertEqual(len(cor), 1)
        c = cor[0]
        self.assertEqual((c["review_id"], c["correction_type"], c["original_outcome"], c["reason"], c["authority"],
                          c["recorded_by"]), (rec["review_id"], "invalidation", "pass", REASON, AUTH, BY))
        raw = [r for r in view.get(sr.REVIEW_KEY)["reviews"] if r["review_id"] == rec["review_id"]][0]
        self.assertEqual(c["original_record_sha256"],
                         hashlib.sha256(json.dumps(raw, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest())
        self.assertEqual(raw["reviewer_id"], PLACEHOLDER["rid"])  # the original text is still there
        # the log only grew; the chain verifies
        self.assertEqual(len(self.events(run)), n_events + 1)
        self.assertEqual(self.events(run, "safety_review_invalidated")[-1]["details"]["review_id"], rec["review_id"])
        self.assertTrue(run.ctx.log.verify()[0])
        # the corrected record no longer counts: the pair is pending again, listed as an unresolved item
        row = self.rows(run)[0]
        self.assertEqual((row["status"], row["review_id"]), ("pending", None))
        self.assertEqual([(h["review_id"], h["invalidated"]) for h in row["history"]], [(rec["review_id"], True)])
        rel = cli("r3-release", run.run_dir)[1]
        self.assertEqual((rel["analysis_status"], rel["safety_open"]["reviews_pending"]), ("complete", ["DR02:safety"]))
        self.assertEqual([i["review_id"] for i in rel["safety_open"]["invalidated_records"]], [rec["review_id"]])
        self.assertEqual([m["status"] for m in rel["mandatory_reviews"]], ["pending"])
        run.ctx.memory.close()

    def test_refusals(self):
        folder, run, rec = self.finished_with_placeholder_review()
        run.ctx.memory.close()
        for args, needle in (((["SR-NOT-THERE"]), "not a recorded"),):
            with self.assertRaises(SystemExit) as cm:
                self.invalidate(run, *args)
            self.assertIn(needle, str(cm.exception))
        for kw in (dict(reason=" "), dict(authority=""), dict(by="")):
            with self.assertRaises(SystemExit):
                self.invalidate(run, rec["review_id"], **kw)
        self.invalidate(run, rec["review_id"])
        with self.assertRaises(SystemExit) as cm:  # already invalidated: no second correction
            self.invalidate(run, rec["review_id"])
        self.assertIn("already invalidated", str(cm.exception))
        from smpf_mas.runs import open_run
        run = open_run(run.run_dir)
        self.assertEqual(len(run.ctx.memory.view("human").get(sr.CORRECTION_KEY)["corrections"]), 1)
        run.ctx.memory.close()

    def test_on_an_open_run_the_chain_restarts_without_the_invalid_record(self):
        """An invalidated BLOCK no longer holds a later ordinary pass (RR-03 reads the effective chain only)."""
        folder = self.folder()
        run = self.new_a(folder)
        self.drive_a_to_step10(run, folder, edit=tag_dr02)
        blk = self.placeholder_review(run, "block")
        with self.assertRaises(SystemExit) as cm:
            cli("safety-review", run.run_dir, "--requirement", "DR02", "--category", "safety", "--outcome", "pass",
                "--reviewer-id", "RV-02", "--reviewer-role", "safety_reviewer", "--rationale", "SYNTHETIC: pass")
        self.assertIn("RR-03", str(cm.exception))
        self.invalidate(run, blk["review_id"])
        ok = cli("safety-review", run.run_dir, "--requirement", "DR02", "--category", "safety", "--outcome", "pass",
                 "--reviewer-id", "RV-02", "--reviewer-role", "safety_reviewer", "--rationale", "SYNTHETIC: pass")[1]
        run = self.reopen(run)
        row = self.rows(run)[0]
        self.assertEqual((row["status"], row["review_id"]), ("pass", ok["recorded"]["review_id"]))
        self.assertEqual([h["invalidated"] for h in row["history"]], [True, False])  # both stay in the history

    # ------------------------------------------------------------------ exports and the sealed file
    def test_exports_mark_it_and_an_earlier_x05_and_every_number_stay_the_same(self):
        folder, run, rec = self.finished_with_placeholder_review()
        first = export_run(run.run_dir)
        x1 = first["x05"]["path"]
        sha_x1 = sha(x1)
        d1 = read_json(x1)
        self.assertEqual([m["status"] for m in d1["release"]["mandatory_reviews"]], ["passed"])  # as it was counted
        run.ctx.memory.close()
        self.invalidate(run, rec["review_id"])
        from smpf_mas.runs import open_run
        run = open_run(run.run_dir)
        second = export_run(run.run_dir)
        x2 = second["x05"]["path"]
        self.assertNotEqual(x1, x2)  # a new seal; the earlier X05 is never overwritten
        self.assertEqual(sha(x1), sha_x1)  # the sealed file is never rewritten (the PDF / workbook of a status are)
        import os
        self.assertEqual(os.stat(x1).st_mode & 0o777, 0o444)
        d2 = read_json(x2)
        self.assertEqual(rx.x05_problems(d2) + rx.recompute_problems(d2), [])
        rev = d2["release"]["mandatory_reviews"][0]
        self.assertEqual(rev["status"], "pending")
        self.assertNotIn(rec["review_id"], json.dumps(rev.get("history") or [], ensure_ascii=False))  # closed schema
        self.assertIn(rec["review_id"], d2["note"])
        self.assertIn("標為無效", d2["note"])
        self.assertEqual(d2["release"]["analysis_status"], "complete")
        # not one calculated value moved
        for key in ("scores", "integrity", "weights"):
            self.assertEqual(d2[key], d1[key], key)
        _, xtext = workbook_text(second["xlsx"])
        ptext = pdf_text(second["pdf"])
        for text in (xtext, ptext):
            self.assertIn(rec["review_id"], text)
            self.assertIn("無效", text)
            self.assertIn("未解決安全項目", text)
        run.ctx.memory.close()
