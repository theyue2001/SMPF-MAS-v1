"""0.7.0 G1 UR-count tier policy (RD-ULC-TIER-20261118; development-trial candidate, handbook v0.10.7 runs only):
<=20 normal, 21-25 only after the researcher's per-UR review, >=26 blocking, DR<=25 unchanged. No model is called."""
import json
import unittest
from pathlib import Path
from unittest import mock

from smpf_mas import limit_policy as lp
from smpf_mas import limit_review, rules_v0107, sandbox
from smpf_mas.workflow import DecisionError, validate_config

from tests.helpers import SYN_CONFIG
from tests.pilot_helpers import REVIEWER, V0107Flow
from smpf_mas.util import read_json

V = "v0.10.7"


def cfg(**kw):
    return dict(read_json(SYN_CONFIG), handbook_rules=V, config_id="T", **kw)


class TestPolicyFunctions(unittest.TestCase):
    def test_tier_boundaries(self):
        for n, want in ((1, "within"), (15, "within"), (20, "within"), (21, "review"), (25, "review"), (26, "blocked"),
                        (40, "blocked")):
            self.assertEqual(lp.tier(lp.TIER_TRIAL, n), want, n)
        for n, want in ((20, "within"), (21, "blocked"), (25, "blocked")):
            self.assertEqual(lp.tier(lp.STRICT, n), want, n)
        self.assertEqual(lp.tier(None, 99), "none")
        self.assertEqual((rules_v0107.UR_LIMIT, rules_v0107.DR_LIMIT), (20, 25))  # DR limit and the base limit unchanged

    def test_resolution_per_run_and_the_formal_guard(self):
        self.assertEqual(lp.policy_id(cfg()), lp.TIER_TRIAL)                       # dev trial: the candidate rule
        self.assertEqual(lp.policy_id(cfg(ur_limit_policy="strict_20")), lp.STRICT)
        self.assertEqual(lp.policy_id(cfg(formal_evaluation=True)), lp.STRICT)     # a formal run never defaults to it
        self.assertIsNone(lp.policy_id({"handbook_rules": "v0.10"}))                # legacy runs have no UR policy
        self.assertIsNone(lp.policy_id({}))
        with self.assertRaises(ValueError):                                         # trial rule refused in a formal run
            validate_config(cfg(formal_evaluation=True, ur_limit_policy=lp.TIER_TRIAL))
        with self.assertRaises(ValueError):
            validate_config({"ur_limit_policy": lp.TIER_TRIAL})                     # needs handbook v0.10.7
        with self.assertRaises(ValueError):
            validate_config(cfg(ur_limit_policy="unlimited"))
        self.assertEqual(validate_config(cfg(ur_limit_policy=lp.TIER_TRIAL))["ur_limit_policy"], lp.TIER_TRIAL)

    def test_description_is_recorded_with_the_rule_version(self):
        d = lp.describe(lp.TIER_TRIAL, 24)
        self.assertEqual((d["policy_id"], d["status"], d["tier"], d["review_to"], d["blocked_from"], d["decision_id"]),
                         (lp.TIER_TRIAL, "development_trial_candidate", "review", 25, 26, "RD-ULC-TIER-20261118"))
        self.assertEqual((d["recommended_band"], d["dr_limit"]), ([15, 20], 25))
        self.assertIsNone(lp.describe(None, 24))


class TestTierRun(V0107Flow):
    def _g1(self, n):
        # engine 0.8.0 (RD-CSI-20261118): the trial tier is a documented case-specific decision, never the default
        case, run, folder = self.to_g1(n, ur_limit_policy="tier")
        return case, run

    def test_new_runs_default_to_strict_and_the_tier_needs_a_case_bound_decision(self):
        case, run, folder = self.to_g1(21, ur_limit_policy="default")
        info = read_json(Path(run.run_dir) / "run.json")
        self.assertEqual(info["config"]["ur_limit_policy"], lp.STRICT)          # written into run.json at creation
        g1 = run.ctx.memory.get("human", case.case_id, "gate/G1/report")
        self.assertEqual(g1["summary"]["ur_limit_policy"]["policy_id"], lp.STRICT)
        self.assertIn("UR_LIMIT_EXCEEDED", {i["code"] for i in g1["issues"]})
        run.close()
        from smpf_mas.cases import load_case
        from smpf_mas.workflow import MASRun
        c = load_case(folder)
        for bad in ({"ur_limit_policy": lp.TIER_TRIAL},                                           # no decision
                    {"ur_limit_policy": lp.TIER_TRIAL, "ur_limit_policy_decision_id": "RD-X",
                     "ur_limit_policy_case_ids": ["SOME_OTHER_CASE"]}):                          # another case
            with self.assertRaises(ValueError):
                MASRun.create(c, "B1", mock.MagicMock(spec=[]), self._config(**bad), self.runs)
        self.assertEqual(len(list(Path(self.runs).glob(f"{c.case_id}/B1/RUN-*/run.json"))), 1)  # nothing new was created

    def _issues(self, run, case):
        g1 = run.ctx.memory.get("human", case.case_id, "gate/G1/report")
        return g1, {i["code"]: i for i in g1["issues"]}

    def test_20_urs_pass_the_count_check_and_the_rule_is_recorded(self):
        case, run = self._g1(20)
        g1, by = self._issues(run, case)
        self.assertFalse({"UR_LIMIT_EXCEEDED", "UR_LIMIT_REVIEW_REQUIRED"} & set(by))
        self.assertEqual((g1["summary"]["ur_limit_policy"]["policy_id"], g1["summary"]["ur_limit_policy"]["tier"]),
                         (lp.TIER_TRIAL, "within"))
        run.close()

    def test_21_urs_need_the_researchers_review_and_never_accept(self):
        case, run = self._g1(21)
        req = run.requests()[0]
        g1, by = self._issues(run, case)
        self.assertNotIn("UR_LIMIT_EXCEEDED", by)
        lim = by["UR_LIMIT_REVIEW_REQUIRED"]
        self.assertEqual((lim["severity"], lim["waivable"], lim["requires_input"]), ("escalate", False, "limit_review"))
        self.assertIn("provide_input", req["allowed_decisions"])
        self.assertNotIn("accept", req["allowed_decisions"])
        self.assertEqual(g1["summary"]["ur_limit_policy"]["tier"], "review")
        self.assertEqual(g1["decision"], "escalate_to_human")
        # nothing passes without the review
        run.advance()
        self.assertEqual(run.state()["phase"], "G1")
        run.close()

    def test_21_to_25_urs_pass_only_after_a_complete_review_with_the_rule_version_recorded(self):
        for n in (21, 25):
            with self.subTest(n=n):
                self.tearDown(), self.setUp()
                case, run = self._g1(n)
                review = self.full_review(run, case)
                with self.assertRaises(DecisionError):  # no reviewer role, incomplete scope, wrong role
                    self.decide_review(run, review, reviewer_role="synthetic_test_reviewer")
                bad = json.loads(json.dumps(review))
                bad["needs"][0]["R"]["scope_basis"] = ""
                with self.assertRaises(DecisionError):
                    self.decide_review(run, bad)
                self.assertEqual(len(run.requests()), 1)  # still open, nothing recorded
                self.assertIsNone(run.ctx.memory.get("human", case.case_id, limit_review.REVIEW_KEY))
                self.decide_review(run, review)
                run.advance()
                g1, by = self._issues(run, case)
                exc = by["UR_LIMIT_TRIAL_REVIEWED"]
                self.assertEqual((exc["severity"], exc["resolution"]), ("info", "informational"))
                self.assertNotIn("UR_LIMIT_REVIEW_REQUIRED", {i["code"] for i in g1["issues"] if i["resolution"] == "open"})
                lr = g1["summary"]["ur_limit_review"]
                self.assertEqual((lr["mode"], lr["policy_id"], lr["formal_urs"], lr["pilot_only"]),
                                 ("tier", lp.TIER_TRIAL, n, False))
                stored = run.ctx.memory.get("human", case.case_id, limit_review.REVIEW_KEY)
                self.assertEqual((stored["policy"]["policy_id"], stored["policy"]["status"], stored["pilot_only"]),
                                 (lp.TIER_TRIAL, "development_trial_candidate", False))
                ev = [e for e in run.ctx.log.read() if e["event_type"] == "limit_review_recorded"]
                self.assertEqual(len(ev), 1)
                self.assertEqual((ev[0]["details"]["policy"]["policy_id"], ev[0]["details"]["not_a_formal_evaluation_rule"]),
                                 (lp.TIER_TRIAL, True))
                ap = run.ctx.memory.get("human", case.case_id, "approved/G1")
                self.assertIsNotNone(ap)  # G1 passed under the trial rule only because of the review
                self.assertEqual((ap["ur_limit_review"]["policy_id"], ap["ur_limit_review"]["not_a_formal_evaluation_rule"]),
                                 (lp.TIER_TRIAL, True))
                self.assertEqual(len(ap["approved_need_ids"]), n)
                run.close()

    def test_26_urs_stay_blocked_and_no_review_can_pass_them(self):
        case, run = self._g1(26)
        req = run.requests()[0]
        g1, by = self._issues(run, case)
        lim = by["UR_LIMIT_EXCEEDED"]
        self.assertEqual((lim["waivable"], lim["requires_input"]), (False, None))
        self.assertIn("reviewable range", lim["message"])
        self.assertNotIn("UR_LIMIT_REVIEW_REQUIRED", by)
        self.assertNotIn("accept", req["allowed_decisions"])
        self.assertNotIn("provide_input", req["allowed_decisions"])
        with self.assertRaises(DecisionError):
            run._validate_limit_review(self.full_review(run, case), dict(REVIEWER, decided_at="t"), "G1", req)
        # the existing scope decision still works; the researcher chooses what leaves, the engine chooses nothing
        run.submit_decision({"request_id": req["request_id"], "decision": "explicitly_not_evaluate", "subjects": ["UR26"],
                             "reviewer_id": "r1", "reviewer_role": "researcher", "rationale": "scope (test)",
                             "channel": "test"})
        run.advance()
        g1, by = self._issues(run, case)
        self.assertEqual(g1["summary"]["ur_limit_policy"]["tier"], "review")  # 25 left: now needs the review
        self.assertIn("UR_LIMIT_REVIEW_REQUIRED", by)
        run.close()

    def test_strict_policy_and_formal_guard_keep_the_old_rule(self):
        case, run, _ = self.to_g1(21)  # ur_limit_policy: strict_20
        g1 = run.ctx.memory.get("human", case.case_id, "gate/G1/report")
        codes = {i["code"] for i in g1["issues"]}
        self.assertIn("UR_LIMIT_EXCEEDED", codes)
        self.assertNotIn("UR_LIMIT_REVIEW_REQUIRED", codes)
        self.assertEqual(g1["summary"]["ur_limit_policy"]["policy_id"], "strict_20")
        run.close()

    def test_a_run_forked_into_a_sandbox_keeps_its_rules_and_lineage(self):
        from smpf_mas.workflow import MASRun
        case, run = self._g1(24)
        parent = run.run_dir
        run.close()
        rec = sandbox.fork(parent, purpose="t", decision_id="RD-T", approved_by="r")
        sb = MASRun.open(rec["sandbox_dir"])
        try:
            self.assertEqual(lp.policy_id(sb.ctx.config), lp.TIER_TRIAL)
            req = sb.requests()[0]  # the request already offers the review path under the tier policy
            self.assertIn("provide_input", req["allowed_decisions"])
            self.assertIn("UR_LIMIT_REVIEW_REQUIRED", {i["code"] for i in req["issues"]})
            self.assertEqual(sb.ctx.sandbox["not_g1_approval"], True)
        finally:
            sb.close()

    def test_a_trial_exception_is_marked_in_both_deliverables(self):
        from openpyxl import load_workbook
        from smpf_mas import views
        from smpf_mas.exports import model as export_model
        from smpf_mas.exports.runner import export_run
        case, run, _ = self.complete_run()
        d = run.run_dir
        run.close()
        real = views.current_approval

        def with_trial(view, gate):
            ap = real(view, gate)
            if gate == "G1" and ap:
                ap = dict(ap, ur_limit_review={"policy_id": lp.TIER_TRIAL, "status": "development_trial_candidate",
                                               "formal_urs": 24, "review_decision_id": "RD-T-REVIEW", "review_ref": {},
                                               "issue_id": "x", "not_a_formal_evaluation_rule": True})
            return ap
        with mock.patch.object(export_model, "current_approval", with_trial):
            res = export_run(d, out_dir=self.tmp / "trial_exports")
        ws = load_workbook(res["xlsx"], read_only=True)["說明"]
        cells = {r[0]: r[1] for r in ws.iter_rows(min_row=1, max_row=40, max_col=2, values_only=True) if r and r[0]}
        self.assertIn(lp.TIER_TRIAL, cells["UR 數量規則（開發試行）"])
        self.assertIn("RD-T-REVIEW", cells["UR 數量規則（開發試行）"])
        try:
            import pymupdf as fitz
        except ImportError:
            import fitz
        doc = fitz.open(res["pdf"])
        self.assertTrue(all("開發試行規則" in doc[i].get_text() for i in range(len(doc))))
        doc.close()
        self.assertEqual(res["export_check"]["status"], "pass", res["export_check"])


class TestAdjudicationCoverageSkipsCountIssues(unittest.TestCase):
    """0.7.1: a G1 adjudication payload need not cover the count issues (answered only by limit_review afterwards)."""

    def test_uncovered_skips_all_count_codes(self):
        from smpf_mas import adjudication
        issues = [{"issue_id": f"i{n}", "code": c, "subject": "stage1/needs", "resolution": "open"}
                  for n, c in enumerate(adjudication.LIMIT_CODES)]
        issues.append({"issue_id": "x", "code": "SEMANTIC_QC_OTHER", "subject": "UR01", "resolution": "open"})
        left = adjudication.uncovered({"issues": issues}, {"needs": []})
        self.assertEqual([i["issue_id"] for i in left], ["x"])
        self.assertEqual(adjudication.uncovered({"issues": issues}, {"needs": [{"need_id": "UR01"}]}), [])
        self.assertIn("UR_LIMIT_REVIEW_REQUIRED", adjudication.LIMIT_CODES)


if __name__ == "__main__":
    unittest.main()
