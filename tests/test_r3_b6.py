"""Engine 0.18.0, R3 B6 (RD-R3-SHEET-20261130: D1-1 B6, A2, A5, A6): revision scope, conditional termination,
issue labels, A's self-check revision, the shared safety review and the release status.

Spec: common analysis rules R04, R08 (shared safety review), R10; D04 T01-T08 (02_實驗控制/02); the A rule (self-check,
local revision, v1 never overwritten); the B1 rule (R04 authorisation, QC of the difference); acceptance T12, RG04,
RG10. D04 thresholds and the R04 dependency rule are candidate rules (A5); the tests show the mechanism.
"""
import contextlib
import copy
import io
import json
import unittest

from smpf_mas import r3_lifecycle as lc
from smpf_mas import runs
from smpf_mas.agents.backends import ClaudeCodeTaskBackend
from smpf_mas.cases import load_case
from smpf_mas.cli import main
from smpf_mas.reviewer import review_until_blocked
from smpf_mas.util import read_json

from tests.helpers import SYN, TmpCase, submit_output
from tests.r3_helpers import answer, fill_consensus
from tests.test_r3_b3 import r3cfg
from tests.test_r3_b5 import stage1, stage2


def cli(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = main([str(a) for a in argv])
    return code, (json.loads(out.getvalue()) if out.getvalue().strip() else None)


class ScopeR04(unittest.TestCase):
    def test_items_scope_and_violations(self):
        base = stage2()
        new = copy.deepcopy(base)
        new["requirements"][0]["relations"][0]["strength"] = 7      # DR01 changed
        new["coverage"][0]["improvement"] = "x"                     # COV:UR01 changed
        self.assertEqual(lc.changed_items("stage2", base, new), ["COV:UR01", "DR01"])
        scope = lc.scope_of("stage2", base, 3, [{"code": "RELATION_DOUBT", "subject": "DR01|UR01"}], {})
        self.assertEqual((scope["allowed_items"], scope["dependent_items"]), (["DR01"], ["COV:UR01"]))
        self.assertEqual(lc.scope_violations("stage2", base, new, scope), [])  # the coverage is a dependency
        new["requirements"][1]["requirement_text"] = "改寫"
        self.assertEqual(lc.scope_violations("stage2", base, new, scope), ["DR02"])
        self.assertEqual(lc.scope_violations("stage2", base, new, scope, {"DR02"}), [])  # an authorised expansion
        off = lc.scope_of("stage2", base, 3, [{"code": "RELATION_DOUBT", "subject": "DR01|UR01"}],
                          {"r3_candidate_params": {"scope_dependency_authorised": False}})
        self.assertEqual(off["dependent_items"], [])
        whole = lc.scope_of("stage2", base, 3, [{"code": "SCHEMA_INVALID", "subject": "stage2/requirements"}], {})
        self.assertEqual(whole["allowed_items"], "ALL")
        self.assertEqual(lc.subject_items("stage2", "roof:DR01~DR02", base),  # engine 0.20.5: and the pair's records
                         {"DR01", "DR02", "PAIR:DR01~DR02"})
        self.assertEqual(lc.subject_items("stage2", "UR02", base), {"COV:UR02"})
        self.assertEqual(lc.subject_items("stage1", "UR02", stage1()), {"UR02"})
        self.assertEqual(lc.subject_items("stage1", "C02", stage1()), {"UR02"})
        self.assertNotIn("content_sha256", json.dumps(lc.packet_scope(scope)))  # the agent never gets the hash

    def test_gate_findings_for_a_scoped_revision(self):
        base = stage1()
        scope = lc.scope_of("stage1", base, 1, [{"code": "R3_SUPPORT_ROLE_MISMATCH", "subject": "UR02"}], {})
        new = copy.deepcopy(base)
        new["needs"][1]["text"] = "知道為什麼收到提醒"          # UR02: allowed
        self.assertEqual(lc.scope_findings("stage1", base, new, scope), [])
        new["needs"][0]["text"] = "能自行控制提醒頻率"          # UR01: not allowed
        f = lc.scope_findings("stage1", base, new, scope)
        self.assertEqual([(x[0], x[1], x[2], x[4]) for x in f], [("R3_REVISION_OUT_OF_SCOPE", "return", "UR01", False)])
        req = copy.deepcopy(base)
        req["scope_expansion_requests"] = [{"item_id": "UR01", "reason": "同一證據", "dependency_impact": "UR01 文字"}]
        self.assertEqual([x[0] for x in lc.scope_findings("stage1", base, req, scope)], ["R3_SCOPE_EXPANSION_REQUEST"])
        moved = copy.deepcopy(base)
        moved["needs"][0]["evidence_ids"] = ["E1"]
        self.assertEqual(lc.scope_findings("stage1", moved, new, scope)[0][0], "R3_REVISION_BASE_MISMATCH")


class TerminationD04(unittest.TestCase):
    @staticmethod
    def h(n, sha, *keys):
        return {"round": n, "content_sha": sha, "open": sorted(keys)}

    def test_conditions(self):
        self.assertEqual(lc.d04([self.h(0, "a")], {})["decision"], "T01")
        self.assertEqual(lc.d04([self.h(0, "a", "k1", "k2"), self.h(1, "b", "k1")], {})["decision"], "continue")
        stuck = [self.h(0, "a", "k1"), self.h(1, "b", "k1"), self.h(2, "c", "k1")]
        dec = lc.d04(stuck, {})
        self.assertEqual((dec["decision"], dec["keys"]), ("T02", ["k1"]))
        progress = [self.h(0, "a", "k1", "k2"), self.h(1, "b", "k1", "k2"), self.h(2, "c", "k1")]
        self.assertEqual(lc.d04(progress, {})["decision"], "continue")   # another error was resolved
        strict = {"r3_candidate_params": {"stagnation_requires_no_other_progress": False}}
        self.assertEqual(lc.d04(progress, strict)["decision"], "T02")
        three = {"r3_candidate_params": {"stagnation_rounds": 3}}
        self.assertEqual(lc.d04(stuck, three)["decision"], "continue")
        cycle = [self.h(0, "a", "k1"), self.h(1, "b", "k2"), self.h(2, "a", "k3")]
        self.assertEqual(lc.d04(cycle, {})["decision"], "T03")
        self.assertEqual(lc.d04(cycle, {"r3_candidate_params": {"cycle_detection": False}})["decision"], "continue")
        many = [self.h(i, f"s{i}", f"k{i}") for i in range(7)]
        self.assertEqual(lc.d04(many, {})["decision"], "T07_dev_cap")
        self.assertIn("not the R-2 limit", lc.d04(many, {})["reason"])


class LabelsA2(unittest.TestCase):
    def test_mapping(self):
        def st(**it):
            return lc.r3_status(dict({"status": "unresolved", "lifecycle_state": "OPEN"}, **it))
        self.assertEqual(st(status="closure_unverified"), "disappeared_unverified")
        self.assertEqual(st(status="resolved_verified", lifecycle_state="VERIFIED_RESOLVED"), "verified_corrected")
        self.assertEqual(st(status="resolved_verified", lifecycle_state="REVISION_APPLIED"),
                         "revision_pending_verification")       # resolved but not verified is not a fix
        self.assertEqual(st(lifecycle_state="REVALIDATION_PENDING"), "revision_pending_verification")
        self.assertEqual(st(lifecycle_state="RESOLUTION_PROPOSED"), "pending_revision")  # a proposal is not a fix
        self.assertEqual(st(lifecycle_state="NEEDS_EVIDENCE"), "pending_revision")
        self.assertEqual(st(status="approved_exception", lifecycle_state="ACCEPTED_LIMITATION"), "approved_exception")
        self.assertEqual(st(lifecycle_state="ESCALATED"), "waiting_human")
        self.assertEqual(st(status="approved_exception", lifecycle_state="SIMULATED_RESOLUTION"), "unresolved")
        self.assertEqual(st(triage={"triage": "design_assumption"}), "pending_prototype")
        self.assertEqual(set(lc.R3_STATUSES), set(lc.R3_STATUS_ZH))

    def test_a_ledger_fix_versus_disappearance(self):
        hist = [{"round": 0, "version": 1, "content_sha": "a", "open": ["stage1:X:UR01", "stage1:Y:UR02"],
                 "subjects": {"stage1:X:UR01": "u1", "stage1:Y:UR02": "u2"}},
                {"round": 1, "version": 2, "content_sha": "b", "open": [],
                 "subjects": {"stage1:X:UR01": "u1b", "stage1:Y:UR02": "u2"}}]
        rows = {r["reason"]: r for r in lc.ledger_records({"stage1": {"history": hist, "issues": {
            "stage1:X:UR01": {"message": "fixed", "severity": "return", "subject": "UR01"},
            "stage1:Y:UR02": {"message": "vanished", "severity": "return", "subject": "UR02"}}}}, "completed")}
        self.assertEqual(rows["fixed"]["status"], "verified_corrected")
        # content changed between the rounds, so the second also counts as corrected by the revision; with an
        # unchanged output the disappearance is never a fix
        hist[1]["content_sha"] = "a"
        rows = {r["reason"]: r for r in lc.ledger_records({"stage1": {"history": hist, "issues": {
            "stage1:Y:UR02": {"message": "vanished", "severity": "return", "subject": "UR02"}}}}, "completed")}
        self.assertEqual(rows["vanished"]["status"], "disappeared_unverified")


class ReleaseR10(unittest.TestCase):
    def test_status(self):
        ok = [{"requirement_id": "DR02", "category": "safety", "status": "pass"}]
        rel = lc.release("A", {"status": "completed"}, ok, {"evaluation_mode": "DEVELOPMENT"}, True, True)
        self.assertEqual((rel["analysis_status"], rel["ranks_publishable"], rel["product_validation"]),
                         ("complete", True, "not_validated"))
        self.assertFalse(rel["formal_eligibility"]["eligible"])
        self.assertIn("contains SIMULATED_USER_CONSENSUS values", rel["formal_eligibility"]["reasons"])
        # engine 0.36.0 (research-output rule): a block / pending review is MARKED, it no longer blocks the release
        block = [dict(ok[0], status="block")]
        rb = lc.release("A", {"status": "completed"}, block, {}, False, True)
        self.assertEqual((rb["analysis_status"], rb["ranks_publishable"], rb["research_output"]), ("complete", True, True))
        self.assertEqual(rb["safety_open"]["reviews_blocked"], ["DR02:safety"])
        self.assertTrue(rb["safety_open"]["any"])
        self.assertTrue(rb["safety_notice"])
        pend = [dict(ok[0], status="pending")]
        rp = lc.release("A", {"status": "completed"}, pend, {}, False, True)
        self.assertEqual((rp["analysis_status"], rp["safety_open"]["reviews_pending"]), ("complete", ["DR02:safety"]))
        clean = lc.release("A", {"status": "completed"}, ok, {}, False, True)
        self.assertFalse(clean["safety_open"]["any"])
        iso = lc.release("A", {"status": "completed", "a_isolated": [{"id": "UR04"}]}, ok, {}, False, True)
        self.assertEqual((iso["analysis_status"], iso["safety_open"]["isolated"]), ("complete", ["UR04"]))
        # the calculation-validity condition is unchanged: a failed independent verification still blocks
        bad = lc.release("A", {"status": "completed"}, ok, {}, False, False)
        self.assertEqual((bad["analysis_status"], bad["ranks_publishable"]), ("blocked", False))
        part = lc.release("B1", {"status": "stopped", "legal_stages": ["stage1"],
                                 "stop": {"reason": "no_consensus"}}, [], {}, False, None)
        self.assertEqual((part["analysis_status"], part["ranks_publishable"]), ("partial", False))
        none = lc.release("B1", {"status": "stopped", "legal_stages": [], "stop": {"reason": "d04_stagnation"}},
                          [], {}, False, None)
        self.assertEqual(none["analysis_status"], "blocked")
        self.assertEqual(lc.release("A", {"status": "failed", "error": "x"}, [], {}, False, None)["analysis_status"],
                         "blocked")
        self.assertEqual(lc.release("A", {"status": "waiting_user_rating"}, [], {}, False, None)["analysis_status"],
                         "in_progress")


def tag_dr02(task, out):
    """A safety tag on DR02; its design assumption is a reasoned derivation (not material)."""
    if task == "translate_qfd":
        out["mandatory_review_tags"] = [{"requirement_id": "DR02", "category": "safety", "note": "synthetic"}]


class Flows(TmpCase):
    def folder(self):
        def unrated(files):
            for n in files["structured_needs.json"]:
                n["importance"] = None
        return self.variant(SYN[0], "syn_r3b6", unrated)

    @staticmethod
    def events(run, kind=None):
        ev = [json.loads(x) for x in (run.run_dir / "execution_log.jsonl").read_text(encoding="utf-8").splitlines()]
        return [e for e in ev if kind is None or e["event_type"] == kind]

    def drive_a(self, run, folder, edit=None, consensus=True, max_rounds=30):
        res = None
        for _ in range(max_rounds):
            res = run.advance()
            if res["status"] == "waiting_user_rating" and consensus:
                fill_consensus(run, seed=960)
                continue
            if res["status"] != "awaiting_agent":
                break
            for t in res["pending_agent_tasks"]:
                pk = read_json(t["packet_path"])
                submit_output(pk, json.dumps(answer(folder, pk, edit=edit), ensure_ascii=False), encoding="utf-8")
        return res

    @staticmethod
    def reopen(run):
        """The CLI runs in another process in real use; the in-process object caches the log tail, so reopen it after
        every CLI call that wrote to the run (a fixture matter, not an engine one)."""
        from smpf_mas.runs import open_run
        path = run.run_dir
        try:
            run.close()
        except AttributeError:
            run.ctx.memory.close()
        return open_run(path)

    def drive_a_to_step10(self, run, folder, edit=None, max_rounds=30):
        """Run A to the Step-10 pause: the stage-2 tags exist and the run is not finished, so a voluntary safety review
        can still be recorded (a finished run refuses it, RR-13). Engine 0.36.0: nothing waits for the review."""
        res = None
        for _ in range(max_rounds):
            res = run.advance()
            if res["status"] == "waiting_user_rating":
                if res["waiting_user_rating"]["step"] == 10:
                    return res
                fill_consensus(run, seed=960)
                continue
            if res["status"] != "awaiting_agent":
                break
            for t in res["pending_agent_tasks"]:
                pk = read_json(t["packet_path"])
                submit_output(pk, json.dumps(answer(folder, pk, edit=edit), ensure_ascii=False), encoding="utf-8")
        return res

    def new_a(self, folder):
        from smpf_mas.baseline import BaselineRun
        return BaselineRun.create(load_case(folder), ClaudeCodeTaskBackend(), r3cfg(), self.runs)

    def pump_b1(self, run, folder, edit=None, rounds=30):
        st = None
        for _ in range(rounds):
            st = run.advance()
            if st["status"] != "awaiting_agent":
                return st
            for t in st["pending_tasks"]:
                pk = read_json(t["packet_path"])
                submit_output(pk, json.dumps(answer(folder, pk, edit=edit), ensure_ascii=False), encoding="utf-8")
        return run.state()


def wrong_role_then_fixed(calls):
    """structure_needs: UR02's support is labelled counterevidence; the self-revision restores the role (UR02 only)."""
    def edit(task, out):
        calls.append(task)
        if task == "structure_needs":
            for x in out["evidence_links"]:
                if x["target_id"] == "UR02":
                    x["role"] = "counterevidence"
        if task == "self_revise_needs":
            for x in out["evidence_links"]:
                if x["target_id"] == "UR02":
                    x["role"] = "direct_support"
            for r in out["revision_log"]:
                r.update(applied=True, note="role restored from the excerpt")
    return edit


class SelfRevisionA(Flows):
    def test_a_checks_itself_revises_locally_and_keeps_v1(self):
        folder = self.folder()
        run = self.new_a(folder)
        calls = []
        res = self.drive_a(run, folder, edit=wrong_role_then_fixed(calls))
        self.assertEqual(res["status"], "completed", res)
        self.assertEqual([c for c in calls if c.startswith("self")][:3],
                         ["self_check", "self_revise_needs", "self_check"])
        mem = run.ctx.memory
        v1 = mem.get("human", run.ctx.case_id, "stage1/needs", 1)
        v2 = mem.get("human", run.ctx.case_id, "stage1/needs", 2)
        self.assertEqual({x["role"] for x in v1["evidence_links"] if x["target_id"] == "UR02"}, {"counterevidence"})
        self.assertEqual({x["role"] for x in v2["evidence_links"] if x["target_id"] == "UR02"}, {"direct_support"})
        self.assertEqual(v2["r3_revision_scope"]["allowed_items"], ["UR02"])
        rounds = [e["status"] for e in self.events(run, "d04_round") if e["stage"] == "stage1"]
        self.assertEqual(rounds, ["continue", "T01"])
        code, out = cli("r3-audit", run.run_dir)
        self.assertEqual(out["schema_errors"], [])
        recs = {r["status"] for r in out["r3_audit"]["issue_records"]}
        self.assertEqual(recs, {"verified_corrected"})
        self.assertEqual(out["release"]["analysis_status"], "complete")
        deep = {f"{r['dr_id']}|{r['ur_id']}": r["deep_review_status"] for r in out["r3_audit"]["relation_rationales"]}
        self.assertEqual(deep["DR01|UR01"], "deep_reviewed")   # A's own complete self-check of the final version
        self.assertEqual(deep["DR01|UR02"], "basic_check")

    def test_a_out_of_scope_change_is_refused_and_an_expansion_is_recorded(self):
        folder = self.folder()
        run = self.new_a(folder)
        state = {"n": 0}

        def edit(task, out):
            wrong_role_then_fixed([])(task, out)
            if task == "self_revise_needs":
                state["n"] += 1
                if state["n"] == 1:  # first try also rewrites UR01 without asking: refused
                    out["needs"][0]["text"] += "（改寫）"
                elif state["n"] == 2:  # second try asks first: recorded and accepted (A authorises itself)
                    out["needs"][0]["text"] += "（改寫）"
                    out["scope_expansion_requests"] = [{"item_id": "UR01", "reason": "同一句證據", "dependency_impact": "UR01"}]
        res = self.drive_a(run, folder, edit=edit, consensus=False)
        self.assertEqual(res["status"], "waiting_user_rating", res)
        refused = self.events(run, "r3_revision_refused")
        self.assertEqual(refused[0]["details"]["out_of_scope_items"], ["UR01"])
        self.assertTrue((run.run_dir / refused[0]["details"]["file"]).exists())
        self.assertEqual(run.v.latest_version("stage1/needs"), 2)  # the refused try never became a version
        self.assertTrue(self.events(run, "r3_scope_expansion_recorded"))

    def test_a_stops_on_stagnation_and_keeps_the_legal_results(self):
        folder = self.folder()
        run = self.new_a(folder)

        def edit(task, out):
            if task == "translate_qfd":  # a DR assumption left without a plan, never fixed by the revisions
                out["dr_details"][0]["r3_assumption"]["assumption_class"] = "assumption_to_validate"
        res = self.drive_a(run, folder, edit=edit)
        self.assertEqual((res["status"], res["stop"]["reason"], res["stop"]["stage"]),
                         ("stopped", "d04_stagnation", "stage2"))
        self.assertEqual(res["legal_stages"], ["stage1"])
        self.assertIsNone(res["rankings"])
        code, rel = cli("r3-release", run.run_dir)
        self.assertEqual((rel["analysis_status"], rel["ranks_publishable"]), ("partial", False))
        self.assertEqual(run.advance()["status"], "stopped")  # a stopped run never resumes by itself
        na = runs.next_actions(run.run_dir)
        self.assertIn("STOP", next(a for a in na["actions"] if a["type"] == "stopped")["how"])


class ScopedReturnB1(Flows):
    def test_b1_return_is_bound_and_an_out_of_scope_change_is_not_adopted(self):
        folder = self.folder()
        case, run = self.mas(folder, config=r3cfg(), backend=ClaudeCodeTaskBackend())
        state = {"n": 0}

        def edit(task, out):
            if task != "structure_needs":
                return
            state["n"] += 1
            if state["n"] == 1:
                for x in out["evidence_links"]:
                    if x["target_id"] == "UR02":
                        x["role"] = "counterevidence"
            elif state["n"] == 2:  # the re-run also rewrites UR01: outside the bound scope
                out["needs"][0]["text"] += "（改寫）"
        st = self.pump_b1(run, folder, edit=edit, rounds=4)
        ret = [e for e in self.events(run, "return_to_domain_agent") if e.get("gate_id") == "G1"]
        self.assertEqual(ret[0]["details"]["revision_scope"]["allowed_items"], ["UR02"])
        packets = [read_json(p / "task.json") for p in (run.run_dir / "agent_tasks").iterdir()]
        scoped = [p for p in packets if p["task"] == "structure_needs" and "revision_scope" in p["inputs"]]
        self.assertTrue(scoped and "content_sha256" not in json.dumps(scoped[0]["inputs"]))
        g1 = run.ctx.memory.get("human", case.case_id, "gate/G1/report")
        oos = [i for i in g1["issues"] if i["code"] == "R3_REVISION_OUT_OF_SCOPE"]
        self.assertEqual([(i["subject"], i["severity"], i["waivable"]) for i in oos], [("UR01", "return", False)])
        self.assertTrue([e for e in self.events(run, "d04_round") if e.get("gate_id") == "G1"])
        st = self.pump_b1(run, folder, edit=edit)
        while st["status"] == "awaiting_human" and run.requests()[0]["gate_id"] == "G1":
            review_until_blocked(run, case, max_rounds=5)
            st = self.pump_b1(run, folder, edit=edit)
        self.assertEqual((st["status"], st["phase"]), ("waiting_user_rating", "G2"))  # the third answer is in scope


class SharedSafetyReview(Flows):
    """Engine 0.36.0 (RESEARCH-OUTPUT RULE, researcher direction 2026-12-15): the mandatory safety review is RECORDED,
    never WAITED FOR. A and B1 complete without it; a pending review, a `block` outcome and an isolated item stay
    marked in the release record and are never read as a pass."""

    def test_a_completes_without_the_review_and_marks_it_pending(self):
        folder = self.folder()
        run = self.new_a(folder)
        res = self.drive_a(run, folder, edit=tag_dr02)
        self.assertEqual(res["status"], "completed", res)  # no waiting_safety_review pause any more
        self.assertFalse(self.events(run, "safety_review_wait"))
        chk = self.events(run, "safety_review_check")
        self.assertEqual(chk[-1]["status"], "open_items_marked")
        rel = cli("r3-release", run.run_dir)[1]
        self.assertEqual((rel["analysis_status"], rel["research_output"]), ("complete", True))
        self.assertEqual(rel["safety_open"]["reviews_pending"], ["DR02:safety"])
        self.assertEqual([m["status"] for m in rel["mandatory_reviews"]], ["pending"])

    def test_a_voluntary_review_is_recorded_before_the_run_ends(self):
        folder = self.folder()
        run = self.new_a(folder)
        res = self.drive_a_to_step10(run, folder, edit=tag_dr02)
        self.assertEqual(res["status"], "waiting_user_rating", res)
        with self.assertRaises(SystemExit):  # a conditional pass without conditions
            cli("safety-review", run.run_dir, "--requirement", "DR02", "--category", "safety", "--outcome",
                "conditional", "--reviewer-id", "R-01", "--reviewer-role", "safety_reviewer", "--rationale", "x")
        with self.assertRaises(SystemExit):  # no such tag
            cli("safety-review", run.run_dir, "--requirement", "DR01", "--category", "safety", "--outcome", "pass",
                "--reviewer-id", "R-01", "--reviewer-role", "safety_reviewer", "--rationale", "x")
        self.assertTrue(self.events(run, "safety_review_refused"))
        cli("safety-review", run.run_dir, "--requirement", "DR02", "--category", "safety", "--outcome", "pass",
            "--reviewer-id", "R-01", "--reviewer-role", "safety_reviewer", "--rationale", "無使用風險")
        run = self.reopen(run)
        res = self.drive_a(run, folder, edit=tag_dr02)
        self.assertEqual(res["status"], "completed")
        rel = cli("r3-release", run.run_dir)[1]
        self.assertEqual(rel["analysis_status"], "complete")
        self.assertFalse(rel["safety_open"]["any"])
        self.assertEqual([m["status"] for m in rel["mandatory_reviews"]], ["pass"])

    def test_b1_completes_without_waiting_at_g4(self):
        folder = self.folder()
        case, b1 = self.mas(folder, config=r3cfg(), backend=ClaudeCodeTaskBackend())
        st = self.pump_b1(b1, folder, edit=tag_dr02)
        for _ in range(8):
            if st["status"] == "waiting_user_rating":
                fill_consensus(b1, seed=970)
            elif st["status"] == "awaiting_human":
                review_until_blocked(b1, case, max_rounds=5)
            else:
                break
            st = self.pump_b1(b1, folder, edit=tag_dr02)
        self.assertEqual(st["status"], "completed", st)
        self.assertNotIn("waiting_safety_review", st)
        rel = cli("r3-release", b1.run_dir)[1]
        self.assertEqual((rel["analysis_status"], rel["safety_open"]["reviews_pending"]), ("complete", ["DR02:safety"]))
        # the G4 finding is a marking record, not an open decision for a person
        for q in b1.requests(only_open=False):
            for i in q["issues"]:
                if i["code"] in ("R3_SAFETY_REVIEW_PENDING", "R3_SAFETY_REVIEW_BLOCK"):
                    self.assertEqual(i["severity"], "info")

    def test_b1_block_outcome_is_marked_and_the_run_still_completes(self):
        folder = self.folder()
        case, b1 = self.mas(folder, config=r3cfg(), backend=ClaudeCodeTaskBackend())
        st = self.pump_b1(b1, folder, edit=tag_dr02)
        recorded = False
        for _ in range(10):
            if st["status"] == "waiting_user_rating":
                if st["waiting_user_rating"]["step"] == 10 and not recorded:
                    cli("safety-review", b1.run_dir, "--requirement", "DR02", "--category", "safety", "--outcome",
                        "block", "--reviewer-id", "R-01", "--reviewer-role", "safety_reviewer",
                        "--rationale", "夜間誤觸風險未處置")
                    recorded = True
                    b1 = self.reopen(b1)
                fill_consensus(b1, seed=970)
            elif st["status"] == "awaiting_human":
                review_until_blocked(b1, case, max_rounds=5)
            else:
                break
            st = self.pump_b1(b1, folder, edit=tag_dr02)
        self.assertTrue(recorded)
        self.assertEqual(st["status"], "completed", st)
        rel = cli("r3-release", b1.run_dir)[1]
        self.assertEqual((rel["analysis_status"], rel["safety_open"]["reviews_blocked"]), ("complete", ["DR02:safety"]))
        self.assertEqual([m["status"] for m in rel["mandatory_reviews"]], ["block"])  # never read as a pass

    def test_a_block_outcome_is_marked_and_the_run_completes(self):
        folder = self.folder()
        run = self.new_a(folder)
        self.drive_a_to_step10(run, folder, edit=tag_dr02)
        cli("safety-review", run.run_dir, "--requirement", "DR02", "--category", "safety", "--outcome", "block",
            "--reviewer-id", "R-01", "--reviewer-role", "safety_reviewer", "--rationale", "未處置")
        run = self.reopen(run)
        res = self.drive_a(run, folder, edit=tag_dr02)
        self.assertEqual(res["status"], "completed", res)  # was: stopped / safety_review_block (engine 0.35.x)
        rel = cli("r3-release", run.run_dir)[1]
        self.assertEqual((rel["analysis_status"], rel["safety_open"]["reviews_blocked"]), ("complete", ["DR02:safety"]))
        self.assertEqual([m["status"] for m in rel["mandatory_reviews"]], ["block"])
        # a finished run refuses any further review (RR-13): the block is marked, not re-decided here
        with self.assertRaises(SystemExit):
            cli("safety-review", run.run_dir, "--requirement", "DR02", "--category", "safety", "--outcome", "pass",
                "--reviewer-id", "R-02", "--reviewer-role", "safety_reviewer", "--rationale", "x")


class SimulatedSafetyReview(Flows):
    """Engine 0.23.4 (RD-R3-SIMREVIEW-20261201): a researcher-authorized SIMULATED review in a DEVELOPMENT run is
    stored and labelled as such; it needs the quoted authorization and is refused in FORMAL."""
    AUTH = "研究者授權原話（測試）"

    def sr(self, run, role, *extra):
        return cli("safety-review", run.run_dir, "--requirement", "DR02", "--category", "safety", "--outcome", "pass",
                   "--reviewer-id", "SIM-01", "--reviewer-role", role, "--rationale", "SIMULATED 測試", *extra)

    def test_needs_the_quoted_authorization_and_is_labelled_everywhere(self):
        from smpf_mas import r3_export
        folder = self.folder()
        run = self.new_a(folder)
        self.assertEqual(self.drive_a_to_step10(run, folder, edit=tag_dr02)["status"], "waiting_user_rating")
        with self.assertRaises(SystemExit):  # a simulated role without the researcher's authorization
            self.sr(run, "simulated_safety_reviewer")
        with self.assertRaises(SystemExit):  # an authorization on a person's role would mislabel it
            self.sr(run, "safety_reviewer", "--simulated-authorization-text", self.AUTH)
        rec = self.sr(run, "simulated_safety_reviewer", "--simulated-authorization-text", self.AUTH)[1]["recorded"]
        self.assertTrue(rec["simulated_review"])
        self.assertIn("SIMULATED_SAFETY_REVIEW", rec["label"])
        self.assertEqual(rec["simulated_authorization"], self.AUTH)
        self.assertTrue(self.events(run, "safety_review_recorded")[-1]["details"]["simulated_review"])
        run = self.reopen(run)
        self.assertEqual(self.drive_a(run, folder, edit=tag_dr02)["status"], "completed")
        rel = cli("r3-release", run.run_dir)[1]
        self.assertEqual((rel["analysis_status"], rel["simulated_mandatory_reviews"]), ("complete", 1))
        self.assertTrue(rel["mandatory_reviews"][0]["simulated"])
        self.assertTrue(any("SIMULATED_SAFETY_REVIEW" in r for r in rel["formal_eligibility"]["reasons"]))
        data = r3_export.gather(run.run_dir)
        self.assertTrue(data["contains_simulated"])
        self.assertEqual(data["release"]["simulated_mandatory_reviews"], 1)

    def test_a_person_review_carries_no_simulated_label(self):
        folder = self.folder()
        run = self.new_a(folder)
        self.drive_a_to_step10(run, folder, edit=tag_dr02)
        rec = self.sr(run, "safety_reviewer")[1]["recorded"]
        self.assertNotIn("simulated_review", rec)
        run = self.reopen(run)
        self.drive_a(run, folder, edit=tag_dr02)
        rel = cli("r3-release", run.run_dir)[1]
        self.assertEqual(rel["simulated_mandatory_reviews"], 0)
        self.assertFalse(rel["mandatory_reviews"][0]["simulated"])

    def test_refused_outside_development(self):
        from smpf_mas import safety_review
        folder = self.folder()
        run = self.new_a(folder)
        self.drive_a_to_step10(run, folder, edit=tag_dr02)
        run.ctx.config = dict(run.ctx.config, evaluation_mode="FORMAL")  # in memory only
        with self.assertRaises(safety_review.SafetyReviewError) as cm:
            safety_review.submit(run.ctx, "A", "DR02", "safety", "pass", "SIM-01", "simulated_safety_reviewer",
                                 "x", [], "2026-12-01T00:00:00+00:00", simulated_authorization=self.AUTH)
        self.assertIn("DEVELOPMENT", str(cm.exception))


class ResearcherStop(Flows):
    def test_no_consensus_stops_both_conditions_with_a_partial_release(self):
        folder = self.folder()
        run = self.new_a(folder)
        res = self.drive_a(run, folder, consensus=False)
        self.assertEqual(res["status"], "waiting_user_rating")
        with self.assertRaises(SystemExit):
            cli("r3-stop", run.run_dir, "--reason", "no_consensus", "--by", "", "--note", "x")
        code, out = cli("r3-stop", run.run_dir, "--reason", "no_consensus", "--by", "researcher-01",
                        "--note", "使用者無法形成共識")
        self.assertEqual((out["status"], out["legal_stages"]), ("stopped", ["stage1"]))
        rel = cli("r3-release", run.run_dir)[1]
        self.assertEqual((rel["analysis_status"], rel["ranks_publishable"], rel["stop"]["reason"]),
                         ("partial", False, "no_consensus"))
        self.assertEqual(run.advance()["status"], "stopped")
        with self.assertRaises(SystemExit):  # already stopped
            cli("r3-stop", run.run_dir, "--reason", "researcher_stop", "--by", "r", "--note", "again")
        case, b1 = self.mas(folder, config=r3cfg(), backend=ClaudeCodeTaskBackend())
        st = self.pump_b1(b1, folder)
        while st["status"] == "awaiting_human":
            review_until_blocked(b1, case, max_rounds=5)
            st = self.pump_b1(b1, folder)
        self.assertEqual(st["status"], "waiting_user_rating")
        code, out = cli("r3-stop", b1.run_dir, "--reason", "no_consensus", "--by", "researcher-01", "--note", "無共識")
        self.assertEqual((out["status"], out["legal_stages"]), ("stopped", ["stage1"]))
        self.assertEqual(cli("r3-release", b1.run_dir)[1]["analysis_status"], "partial")
        self.assertEqual(b1.advance()["status"], "stopped")

    def test_person_only_commands_are_denied_in_a_package(self):
        from smpf_mas.util import ROOT
        layout = read_json(ROOT / "configs" / "isolation" / "package_layout.v1.json")
        for c in ("safety-review", "r3-stop", "consensus-import", "consensus-simulate"):
            self.assertIn(c, layout["engine_commands_denied"])


if __name__ == "__main__":
    unittest.main()
