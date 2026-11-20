"""0.6.2 pilot sandbox (RD-ULC-20261118 P1, protocol draft v2 sections 2, 4, 12.1): fork lineage and isolation,
Gate protection of a formal run, the sandbox-only over-limit review, watermarked exports. No model is called."""
import json
import shutil
import unittest
from pathlib import Path

from smpf_mas import limit_review, sandbox
from smpf_mas.workflow import DecisionError, MASRun

from tests.pilot_helpers import REVIEWER, V0107Flow


def fork(parent_dir, **kw):
    args = dict(purpose="UR-limit calibration pilot (test)", decision_id="RD-ULC-TEST", approved_by="researcher-test")
    args.update(kw)
    return sandbox.fork(parent_dir, **args)


class TestFormalRunStaysProtected(V0107Flow):
    def test_01_formal_run_refuses_an_over_limit_review_and_keeps_the_gate_rule(self):
        case, run, _ = self.to_g1(21)
        req = run.requests()[0]
        lim = [i for i in req["issues"] if i["code"] == "UR_LIMIT_EXCEEDED"]
        self.assertEqual((len(lim), lim[0]["waivable"], lim[0]["requires_input"]), (1, False, None))
        self.assertNotIn("accept", req["allowed_decisions"])
        self.assertNotIn("provide_input", req["allowed_decisions"])  # nothing in a formal run answers the limit by input
        review = self.full_review(run, case)
        with self.assertRaises(DecisionError):
            self.decide_review(run, review)
        # even a request that does accept provide_input refuses the key outside a sandbox
        with self.assertRaises(DecisionError) as cm:
            run._validate_limit_review(review, dict(REVIEWER, decided_at="t"), "G1", req)
        self.assertIn("policy strict_20", str(cm.exception))
        run.advance()
        g1 = run.ctx.memory.get("human", case.case_id, "gate/G1/report")
        self.assertIn("UR_LIMIT_EXCEEDED", {i["code"] for i in g1["issues"] if i["resolution"] == "open"})
        self.assertNotIn("pilot_sandbox", g1["summary"])
        self.assertNotIn("UR_LIMIT_PILOT_EXCEPTION", {i["code"] for i in g1["issues"]})
        self.assertIsNone(run.ctx.sandbox)


class TestFork(V0107Flow):
    def test_02_fork_records_lineage_and_leaves_the_parent_untouched(self):
        case, run, _ = self.to_g1(21)
        parent = run.run_dir
        run.close()
        tree_before, core_before = sandbox.tree_hashes(parent), sandbox.core_hashes(parent)
        rec = fork(parent)
        sb = Path(rec["sandbox_dir"])
        # resolve(): on macOS the temp dir /var is a symlink to /private/var
        self.assertEqual(sb.resolve(), (parent.parent.parent / "PILOT_SANDBOX" / f"{rec['parent_run_id']}-SBX01").resolve())
        # the parent: not one byte changed anywhere
        self.assertEqual(sandbox.tree_hashes(parent), tree_before)
        self.assertEqual(sandbox.core_hashes(parent), core_before)
        # lineage record
        on_disk = sandbox.read(sb)
        for k in ("parent_run_dir", "parent_run_id", "parent_core_sha256", "parent_log_head_hash", "forked_at", "purpose",
                  "decision_id", "approved_by", "approver_role", "banner"):
            self.assertTrue(on_disk[k], k)
        self.assertEqual(on_disk["parent_core_sha256"], core_before)
        self.assertEqual((on_disk["approver_role"], on_disk["not_g1_approval"], on_disk["not_formal_evaluation"]),
                         ("researcher", True, True))
        # the sandbox log continues the parent's chain and records the fork; both verify
        events = [json.loads(x) for x in (sb / "execution_log.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
        self.assertEqual(events[-1]["event_type"], "sandbox_forked")
        self.assertEqual(events[-1]["seq"], on_disk["parent_log_seq"] + 1)
        self.assertEqual(events[-1]["prev_hash"], on_disk["parent_log_head_hash"])
        self.assertEqual(events[-1]["details"]["parent_core_sha256"], core_before)
        self.assertEqual(sandbox.verify_log(parent), (True, []))
        self.assertEqual(sandbox.verify_log(sb), (True, []))
        self.assertTrue(sandbox.is_sandbox(sb) and not sandbox.is_sandbox(parent))
        self.assertFalse((sb / ".lock").exists())

    def test_03_fork_refuses_unsafe_requests(self):
        case, run, _ = self.to_g1(21)
        parent = run.run_dir
        run.close()
        for kw in ({"approver_role": "design_team"}, {"approver_role": "quality_checker"}, {"decision_id": ""},
                   {"approved_by": " "}, {"purpose": ""}):
            with self.subTest(kw), self.assertRaises(sandbox.SandboxError):
                fork(parent, **kw)
        self.assertFalse((parent.parent.parent / "PILOT_SANDBOX").exists())  # nothing left behind
        rec = fork(parent)
        with self.assertRaises(sandbox.SandboxError):  # not over an existing folder
            fork(parent)
        with self.assertRaises(sandbox.SandboxError):  # a sandbox is not forked again
            fork(rec["sandbox_dir"], label="SBX02")
        with self.assertRaises(sandbox.SandboxError):  # not inside the parent
            fork(parent, destination=parent / "inner")
        # a broken parent log is refused before anything is copied
        bad = self.tmp / "badparent"
        shutil.copytree(parent, bad)
        log = bad / "execution_log.jsonl"
        log.write_text(log.read_text(encoding="utf-8").replace('"status"', '"statuz"', 1), encoding="utf-8")
        with self.assertRaises(sandbox.SandboxError):
            fork(bad, destination=self.tmp / "nowhere")
        self.assertFalse((self.tmp / "nowhere").exists())

    def test_04_everything_the_sandbox_writes_stays_inside_it(self):
        case, run, _ = self.to_g1(21)
        parent = run.run_dir
        run.close()
        rec = fork(parent)
        tree_before = sandbox.tree_hashes(parent)
        sb_run = self.open_sandbox(rec)
        try:
            rep = sandbox.isolation_report(rec["sandbox_dir"])
            self.assertTrue(rep["tasks_dir_inside_sandbox"] and rep["parent_core_unchanged"], rep)
            self.assertEqual(rep["tasks_dir_action"], "rebound")  # the parent's packet folder is never used
            self.assertEqual(sb_run.ctx.sandbox["parent_run_id"], rec["parent_run_id"])
            sb_run.submit_decision(dict(request_id=sb_run.requests()[0]["request_id"], decision="provide_input",
                                        rationale="x", payload={"limit_review": self.full_review(sb_run, case)},
                                        **REVIEWER))
            sb_run.advance()
        finally:
            sb_run.close()
        self.assertEqual(sandbox.tree_hashes(parent), tree_before)  # the parent run dir, byte for byte
        self.assertEqual(sandbox.verify_log(parent), (True, []))
        self.assertEqual(sandbox.verify_log(rec["sandbox_dir"]), (True, []))
        self.assertEqual(sandbox.isolation_report(rec["sandbox_dir"])["parent_core_unchanged"], True)


class TestSandboxLimitReview(V0107Flow):
    def _sandbox(self, n_urs=21):
        case, run, _ = self.to_g1(n_urs)
        parent = run.run_dir
        run.close()
        rec = fork(parent)
        return case, self.open_sandbox(rec), rec, parent

    def test_05_a_valid_review_records_a_pilot_exception_not_a_g1_approval(self):
        case, run, rec, parent = self._sandbox()
        try:
            req = run.requests()[0]
            lim = [i for i in req["issues"] if i["code"] == "UR_LIMIT_EXCEEDED"][0]
            self.assertEqual((lim["requires_input"], lim["waivable"]), ("limit_review", False))
            self.assertIn("provide_input", req["allowed_decisions"])
            self.assertNotIn("accept", req["allowed_decisions"])
            self.decide_review(run, self.full_review(run, case))
            run.advance()
            g1 = run.ctx.memory.get("human", case.case_id, "gate/G1/report")
            by = {i["code"]: i for i in g1["issues"]}
            self.assertNotIn("UR_LIMIT_EXCEEDED", {i["code"] for i in g1["issues"] if i["resolution"] == "open"})
            exc = by["UR_LIMIT_PILOT_EXCEPTION"]
            self.assertEqual((exc["severity"], exc["resolution"]), ("info", "informational"))
            self.assertIn("limit UR<=20", exc["message"])
            self.assertIn("not a G1 approval", exc["message"])
            pe = g1["summary"]["pilot_limit_exception"]  # the original issue is kept by reference
            self.assertEqual((pe["pilot_only"], pe["review_decision_id"], pe["formal_urs"], pe["limit"]),
                             (True, "RD-PILOT-TEST-1", 21, 20))
            self.assertEqual(pe["issue_id"], exc["issue_id"])
            self.assertTrue(g1["summary"]["pilot_sandbox"]["not_g1_approval"])
            self.assertEqual(g1["summary"]["pilot_sandbox"]["parent_run_id"], rec["parent_run_id"])
            stored = run.ctx.memory.get("human", case.case_id, limit_review.REVIEW_KEY)
            self.assertTrue(stored["pilot_only"] and stored["not_g1_approval"] and stored["active_count"] == 21)
            self.assertEqual(len(stored["needs"]), 21)  # every UR's E/S/C/Q is kept
            ev = [e for e in run.ctx.log.read() if e["event_type"] == "pilot_limit_review_recorded"]
            self.assertEqual(len(ev), 1)
            self.assertEqual((ev[0]["reviewer_role"], ev[0]["details"]["sandbox_decision_id"]), ("researcher", "RD-ULC-TEST"))
            ap = run.ctx.memory.get("human", case.case_id, "approved/G1")  # G1 passes inside the sandbox only, flagged
            self.assertIsNotNone(ap)
            self.assertTrue(ap["pilot_sandbox"] and ap["not_g1_approval"] and ap["not_formal_evaluation"])
            self.assertEqual(ap["pilot_exception_issue_ids"], [exc["issue_id"]])
            self.assertEqual(len(ap["approved_need_ids"]), 21)
            self.assertEqual(g1["decision"], "pass")
        finally:
            run.close()

    def test_06_the_sandbox_refuses_incomplete_or_unauthorised_reviews(self):
        case, run, rec, parent = self._sandbox()
        try:
            good = self.full_review(run, case)
            bad_missing = json.loads(json.dumps(good))
            bad_missing["needs"].pop()
            bad_no_sem = json.loads(json.dumps(good))
            bad_no_sem["needs"][3]["S"]["nearest_need_id"] = ""
            bad_no_ev = json.loads(json.dumps(good))
            bad_no_ev["needs"][3]["S"]["evidence_ids"] = []
            bad_no_impact = {k: v for k, v in good.items() if k != "downstream_impact"}
            bad_no_id = dict(good, decision_id="")
            for name, review in (("missing UR", bad_missing), ("no nearest UR", bad_no_sem), ("no evidence", bad_no_ev),
                                 ("no impact", bad_no_impact), ("no decision id", bad_no_id)):
                with self.subTest(name), self.assertRaises(DecisionError):
                    self.decide_review(run, review)
            with self.assertRaises(DecisionError):  # an agent / design team / test reviewer cannot approve it
                self.decide_review(run, good, reviewer_role="design_team")
            with self.assertRaises(DecisionError):
                self.decide_review(run, good, reviewer_role="synthetic_test_reviewer")
            with self.assertRaises(DecisionError):  # sent together with another input
                self.decide_review(run, dict(good), payload={"limit_review": good, "importance_review": []})
            # after all refusals the request is still open and nothing was recorded
            self.assertEqual(len(run.requests()), 1)
            self.assertIsNone(run.ctx.memory.get("human", case.case_id, limit_review.REVIEW_KEY))
        finally:
            run.close()

    def test_07_a_frozen_or_formal_configuration_admits_no_exception(self):
        case, run, rec, parent = self._sandbox()
        try:
            review = self.full_review(run, case)
            req = run.requests()[0]
            dec = dict(REVIEWER, decided_at="t")
            for key in ("formal_evaluation", "frozen"):
                run.ctx.config[key] = True  # in-memory only, never written
                with self.subTest(key), self.assertRaises(DecisionError):
                    run._validate_limit_review(review, dec, "G1", req)
                run.ctx.config.pop(key)
            run.ctx.config["handbook_rules"] = "v0.10"
            with self.assertRaises(DecisionError):
                run._validate_limit_review(review, dec, "G1", req)
        finally:
            run.close()


class TestSandboxExports(V0107Flow):
    def test_08_sandbox_exports_are_marked_on_every_page_and_never_final(self):
        from openpyxl import load_workbook
        from smpf_mas.exports.runner import export_run
        case, run, _ = self.complete_run()
        parent = run.run_dir
        run.close()
        official = export_run(parent)  # the formal run itself is unaffected
        self.assertEqual(official["status"], "FINAL")
        chk_parent = json.loads(Path(official["export_check"]["path"]).read_text(encoding="utf-8"))
        self.assertIsNone(chk_parent["sandbox"])
        self.assertNotIn("SANDBOX_PDF_MARKED", {c["id"] for c in chk_parent["checks"]})
        rec = fork(parent)
        res = export_run(rec["sandbox_dir"])
        self.assertEqual(res["status"], "DRAFT")  # a sandbox never exports as an official result
        self.assertTrue(res["pdf"].endswith("_DRAFT.pdf") and res["xlsx"].endswith("_DRAFT.xlsx"))
        chk = json.loads(Path(res["export_check"]["path"]).read_text(encoding="utf-8"))
        self.assertEqual(chk["status"], "pass", chk)
        results = {c["id"]: c["result"] for c in chk["checks"]}
        self.assertEqual([results[k] for k in ("SANDBOX_PDF_MARKED", "SANDBOX_XLSX_MARKED", "SANDBOX_NOT_FINAL")],
                         ["pass"] * 3)
        self.assertEqual(chk["sandbox"]["parent_run_id"], rec["parent_run_id"])
        try:
            import pymupdf as fitz
        except ImportError:
            import fitz
        doc = fitz.open(res["pdf"])
        self.assertTrue(len(doc) >= 1)
        for i in range(len(doc)):
            self.assertIn("PILOT SANDBOX", doc[i].get_text(), f"page {i + 1}")
        doc.close()
        ws = load_workbook(res["xlsx"], read_only=True)["說明"]
        cells = {r[0]: r[1] for r in ws.iter_rows(min_row=1, max_row=40, max_col=2, values_only=True) if r and r[0]}
        self.assertIn("PILOT SANDBOX", cells)
        self.assertEqual(cells["沙盒來源 Run"], rec["parent_run_id"])
        # the export check of a sandbox is written inside the sandbox, not into the parent
        self.assertTrue(Path(res["export_check"]["path"]).is_relative_to(Path(rec["sandbox_dir"])))
        self.assertTrue(official["pdf"].endswith("SMPF_Quality_House.pdf"))
        self.assertEqual(sandbox.verify_log(parent)[0], True)


if __name__ == "__main__":
    unittest.main()
