"""0.6.2 over-limit review standard (RD-ULC-20261118 P1, protocol draft v2 section 3): pure validation."""
import copy
import unittest

from smpf_mas import limit_review as lr
from smpf_mas import rules_v0107

N = 21
NEEDS = [{"need_id": f"UR{i:02d}", "evidence_ids": [f"E{i:02d}a", f"E{i:02d}b"]} for i in range(1, N + 1)]
DETAILS = [{"need_id": n["need_id"], "support_type": "direct"} for n in NEEDS]
USABLE = {e for n in NEEDS for e in n["evidence_ids"]}


def good_review():
    rev = lr.template(NEEDS, DETAILS)
    rev.update(decision_id="RD-T-1", reviewer_id="r1")
    rev["prerequisites"]["other_g1_issues_closed"] = True
    for i, e in enumerate(rev["needs"]):
        me, near = NEEDS[i], NEEDS[(i + 1) % N]
        e["E"].update(result="pass", original_evidence_ids=me["evidence_ids"][:1], duplicate_or_missing_positions_closed=True,
                      known_gaps=[])
        e["S"].update(result="pass", nearest_need_id=near["need_id"], differs_in=["purpose"],
                      evidence_ids=[me["evidence_ids"][0], near["evidence_ids"][0]],
                      loss_if_merged="a merge would lose the distinct purpose of this need")
        e["C"].update(result="pass", classification_confirmed=True)
        e["R"].update(result="pass", scope_basis="inside the case scope: design-study work (test)")
        e["Q"].update(result="pass", atomic=True, is_user_need_not_solution_or_constraint=True, conflicts_resolved=True)
    rev["pairs"] = [{"a": NEEDS[i]["need_id"], "b": NEEDS[(i + 1) % N]["need_id"],
                     "reason": "kept apart because the purposes differ (test)"} for i in range(N)]
    rev["downstream_impact"] = {"max_relation_cells": N * 5, "k_review_items": N, "g2_coverage_records": N,
                                "sensitivity_items": list(lr.IMPACT_ITEMS)}
    return rev


def check(rev, **kw):
    args = dict(active_needs=NEEDS, ur_details=DETAILS, usable_evidence_ids=USABLE,
                other_open_issues=[{"code": lr.LIMIT_CODE, "severity": "escalate", "resolution": "open"}],
                reviewer_role="researcher")
    args.update(kw)
    return lr.validate(rev, **args)


class TestLimitReview(unittest.TestCase):
    def test_complete_review_is_accepted(self):
        self.assertEqual(check(good_review()), [])

    def test_template_is_never_pre_filled_as_pass(self):
        errs = check(lr.template(NEEDS, DETAILS))
        self.assertTrue(errs)
        t = lr.template(NEEDS, DETAILS)
        self.assertTrue(all(e[c]["result"] == "" for e in t["needs"] for c in lr.CRITERIA))

    def test_every_missing_piece_is_refused(self):
        def mut(f):
            r = good_review()
            f(r)
            return r
        cases = {
            "missing UR entry": mut(lambda r: r["needs"].pop()),
            "E fails": mut(lambda r: r["needs"][0]["E"].update(result="fail")),
            "E no evidence": mut(lambda r: r["needs"][0]["E"].update(original_evidence_ids=[])),
            "E foreign evidence": mut(lambda r: r["needs"][0]["E"].update(original_evidence_ids=["E02a"])),
            "E unusable evidence": None,  # handled below with a different usable set
            "inference without confirmation": mut(lambda r: r["needs"][0]["E"].update(support_type_confirmed="inferred")),
            "positions not closed": mut(lambda r: r["needs"][0]["E"].update(duplicate_or_missing_positions_closed=False)),
            "gaps not recorded": mut(lambda r: r["needs"][0]["E"].update(known_gaps=None)),
            "S no nearest": mut(lambda r: r["needs"][0]["S"].update(nearest_need_id="")),
            "S nearest is itself": mut(lambda r: r["needs"][0]["S"].update(nearest_need_id="UR01")),
            "S no dimension": mut(lambda r: r["needs"][0]["S"].update(differs_in=[])),
            "S bad dimension": mut(lambda r: r["needs"][0]["S"].update(differs_in=["wording"])),
            "S no evidence": mut(lambda r: r["needs"][0]["S"].update(evidence_ids=[])),
            "S foreign evidence": mut(lambda r: r["needs"][0]["S"].update(evidence_ids=["E09a"])),
            "S bare 'different'": mut(lambda r: r["needs"][0]["S"].update(loss_if_merged="different")),
            "C not confirmed": mut(lambda r: r["needs"][0]["C"].update(classification_confirmed=False)),
            "R not stated": mut(lambda r: r["needs"][0]["R"].update(scope_basis="")),
            "R fails": mut(lambda r: r["needs"][0]["R"].update(result="fail")),
            "Q not atomic": mut(lambda r: r["needs"][0]["Q"].update(atomic=False)),
            "Q conflicts open": mut(lambda r: r["needs"][0]["Q"].update(conflicts_resolved=False)),
            "pair reason missing": mut(lambda r: r["pairs"].pop()),
            "pair reason empty": mut(lambda r: r["pairs"][0].update(reason="no")),
            "no decision id": mut(lambda r: r.update(decision_id="")),
            "no reviewer": mut(lambda r: r.update(reviewer_id=" ")),
            "review says not researcher": mut(lambda r: r.update(reviewer_role="design_team")),
            "prerequisite flag false": mut(lambda r: r["prerequisites"].update(other_g1_issues_closed=False)),
            "no impact": mut(lambda r: r.pop("downstream_impact")),
            "impact k count wrong": mut(lambda r: r["downstream_impact"].update(k_review_items=3)),
            "impact cells too many": mut(lambda r: r["downstream_impact"].update(
                max_relation_cells=N * rules_v0107.DR_LIMIT + 1)),
            "impact unknown item": mut(lambda r: r["downstream_impact"].update(sensitivity_items=["x"])),
            "wrong schema": mut(lambda r: r.update(schema="other")),
        }
        for name, rev in cases.items():
            if rev is None:
                continue
            with self.subTest(name):
                self.assertTrue(check(rev), f"{name} was accepted")
        with self.subTest("E unusable evidence"):
            self.assertTrue(check(good_review(), usable_evidence_ids=USABLE - {"E01a"}))

    def test_decision_role_must_be_researcher(self):
        for role in ("design_team", "synthetic_test_reviewer", "quality_checker", "coordinator"):
            with self.subTest(role):
                self.assertTrue(any("researcher" in e for e in check(good_review(), reviewer_role=role)))

    def test_other_open_g1_issues_block_the_review(self):
        other = [{"code": lr.LIMIT_CODE, "severity": "escalate", "resolution": "open"},
                 {"code": "CANDIDATE_NOT_CARRIED", "severity": "escalate", "resolution": "open"}]
        errs = check(good_review(), other_open_issues=other)
        self.assertTrue(any("CANDIDATE_NOT_CARRIED" in e for e in errs))
        # info issues and already-resolved ones do not block
        ok = other + [{"code": "UR_SUPPORT_INFERRED", "severity": "info", "resolution": "informational"}]
        ok[1] = dict(ok[1], resolution="waived_by_human")
        self.assertEqual(check(good_review(), other_open_issues=ok), [])

    def test_nothing_to_review_within_the_limit(self):
        errs = check(good_review(), limit=N)
        self.assertTrue(any("nothing to review" in e for e in errs))

    def test_inferred_support_needs_the_researchers_confirmation(self):
        details = copy.deepcopy(DETAILS)
        details[0]["support_type"] = "inferred"
        rev = good_review()
        rev["needs"][0]["E"]["support_type_confirmed"] = "inferred"
        self.assertTrue(any("confirm" in e for e in check(rev, ur_details=details)))
        rev["needs"][0]["E"]["researcher_confirmed_inference"] = True
        self.assertEqual(check(rev, ur_details=details), [])
        rev["needs"][0]["E"]["support_type_confirmed"] = "direct"  # contradicts the recorded type
        self.assertTrue(check(rev, ur_details=details))

    def test_stored_review_covers_only_its_own_ur_set_and_version(self):
        ref = {"key": "stage1/needs", "version": 3}
        rec = lr.record(good_review(), active_needs=NEEDS, needs_ref=ref, decided_at="t", request_id="REQ-1")
        ids = [n["need_id"] for n in NEEDS]
        self.assertTrue(rec["pilot_only"] and rec["not_g1_approval"] and rec["active_count"] == N)
        self.assertTrue(lr.matches_current(rec, ids, ref))
        self.assertFalse(lr.matches_current(rec, ids[:-1], ref))                                   # a UR left
        self.assertFalse(lr.matches_current(rec, ids, {"key": "stage1/needs", "version": 4}))      # a new version
        self.assertFalse(lr.matches_current(None, ids, ref))
        self.assertFalse(lr.matches_current(dict(rec, schema="x"), ids, ref))

    def test_limit_value_is_unchanged(self):
        self.assertEqual((rules_v0107.UR_LIMIT, rules_v0107.DR_LIMIT), (20, 25))


if __name__ == "__main__":
    unittest.main()
