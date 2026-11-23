"""Round 9 (RD-R9-ROOTCAUSE) focused regression tests. Methodology-preserving corrections only:
no formula, weight, Gate rule, blocking rule or approved value is touched; each change is a record or an explanation.

1. attribution audit: a quote issue raised on an output version that a gate return already replaced is `superseded`.
2. mandatory review: a DR's material / serious screened categories are not lost behind a historical tag.
3. G2 audit: the engine's own high-impact flag reaches the packet; the agent-vs-engine gap is a read-only list.
4. condition A: the failure record states the candidate states and that it is the designed outcome.
"""
import unittest

from smpf_mas import (attribution_audit, audit_v01010, baseline_supplement, g2_audit, importance, mandatory_review,
                      rank_stability, rules_v01010 as r10, rules_v0107)
from smpf_mas.baseline import BaselineRun
from tests.test_v0109 import FakeView


class _Versioned(FakeView):
    """FakeView whose every key holds the given list of versions."""

    def __init__(self, data):
        super().__init__({})
        self.data = {k: list(v) for k, v in data.items()}


class TestSupersededQuoteIssue(unittest.TestCase):
    REF = {"key": "stage1/context_analysis", "version": 1}

    def _view(self, v2_text, listed_in_latest):
        issues = [{"issue_id": "QI-G1-X"}] if listed_in_latest else []
        return _Versioned({"stage1/context_analysis": [{"s": "P06 說「應該會」（E-SRC-INT01-0048）"}, {"s": v2_text}],
                           "gate/G1/report": [{"issues": [{"issue_id": "QI-G1-X"}]}, {"issues": issues}]})

    def test_corrected_in_later_version_is_superseded(self):
        got = attribution_audit._superseded(self._view("P06 說假設性的想法", False), "G1", "QI-G1-X", self.REF, "應該會")
        self.assertEqual(got["latest_output_version"], 2)
        self.assertFalse(got["quote_in_latest_output"])

    def test_still_in_latest_output_is_not_superseded(self):
        self.assertIsNone(attribution_audit._superseded(
            self._view("P06 說「應該會」", False), "G1", "QI-G1-X", self.REF, "應該會"))

    def test_still_listed_by_the_gate_is_not_superseded(self):
        self.assertIsNone(attribution_audit._superseded(
            self._view("沒有引文", True), "G1", "QI-G1-X", self.REF, "應該會"))

    def test_same_version_cannot_be_superseded(self):
        v = _Versioned({"stage1/context_analysis": [{"s": "x"}], "gate/G1/report": [{"issues": []}]})
        self.assertIsNone(attribution_audit._superseded(v, "G1", "QI-G1-X", self.REF, "應該會"))


class TestMandatoryReviewCategories(unittest.TestCase):
    def test_screened_categories_join_a_historically_tagged_dr(self):
        env2 = {"mandatory_review_tags": [{"requirement_id": "DR03", "category": "privacy", "note": "n"}]}
        screen = {"risk_screen": [{"requirement_id": "DR03", "level": "material", "categories": ["privacy", "safety"],
                                   "detail": "睡眠熱暴露", "risk_status": "hypothetical", "mitigations": ["m"],
                                   "decision_authority": "安全審查者"},
                                  {"requirement_id": "DR04", "level": "low", "categories": ["privacy"]}],
                  "recheck_verdicts": {}}
        v = FakeView({"approved/G2": {"requirements_ref": {"key": "stage2/requirements", "version": 1}},
                      "stage2/requirements": env2, "audit/g2/proposals": screen})
        rows = mandatory_review.states(v)
        self.assertEqual([r["requirement_id"] for r in rows], ["DR03"])        # no new row, no change of review_id
        self.assertEqual(rows[0]["review_id"], "MR-DR03")
        self.assertEqual(rows[0]["category"], "privacy")                        # primary category unchanged
        self.assertEqual(rows[0]["categories"], ["privacy", "safety"])         # the safety item is no longer lost
        self.assertEqual(rows[0]["categories_added_by_risk_screen"], ["safety"])

    def test_two_historical_rows_do_not_repeat_each_others_categories(self):
        env2 = {"mandatory_review_tags": [{"requirement_id": "DR05", "category": "privacy", "note": "n"},
                                          {"requirement_id": "DR05", "category": "accessibility", "note": "n"}]}
        screen = {"risk_screen": [{"requirement_id": "DR05", "level": "material",
                                   "categories": ["privacy", "security", "accessibility"], "detail": "d",
                                   "risk_status": "hypothetical", "mitigations": [], "decision_authority": "x"}],
                  "recheck_verdicts": {}}
        v = FakeView({"approved/G2": {"requirements_ref": {"key": "stage2/requirements", "version": 1}},
                      "stage2/requirements": env2, "audit/g2/proposals": screen})
        rows = mandatory_review.states(v)
        self.assertEqual([r["categories_added_by_risk_screen"] for r in rows], [["security"], []])  # once, first row

    def test_low_level_screen_adds_nothing(self):
        env2 = {"mandatory_review_tags": [{"requirement_id": "DR03", "category": "privacy", "note": "n"}]}
        screen = {"risk_screen": [{"requirement_id": "DR03", "level": "low", "categories": ["privacy", "safety"]}],
                  "recheck_verdicts": {}}
        v = FakeView({"approved/G2": {"requirements_ref": {"key": "stage2/requirements", "version": 1}},
                      "stage2/requirements": env2, "audit/g2/proposals": screen})
        rows = mandatory_review.states(v)
        self.assertEqual(rows[0]["categories"], ["privacy"])
        self.assertEqual(rows[0]["categories_added_by_risk_screen"], [])


class TestConflictFlagGap(unittest.TestCase):
    DET = {"conflicts": [{"pair": "DR03~DR11", "high_impact": False}, {"pair": "DR07~DR08", "high_impact": True},
                         {"pair": "DR01~DR02", "high_impact": False}]}

    def test_gap_lists_agent_only_flags_and_changes_no_blocking(self):
        agent = [{"pair": "DR03~DR11", "high_impact": True}, {"pair": "DR07~DR08", "high_impact": True},
                 {"pair": "DR01~DR02", "high_impact": False}, {"pair": "DR99~DR98", "high_impact": True}]
        gap = g2_audit.conflict_flag_gap(self.DET, agent)
        self.assertEqual(gap["agent_flagged_engine_not_high_impact"], ["DR03~DR11"])
        self.assertEqual(gap["engine_high_impact"], ["DR07~DR08"])
        self.assertFalse(gap["changes_blocking"])

    def test_merge_carries_the_gap(self):
        m = g2_audit.merge(self.DET, {"qfd_translator": {"output": {"conflicts": [
            {"pair": "DR03~DR11", "high_impact": True}]}}})
        self.assertEqual(m["conflict_flag_gap"]["agent_flagged_engine_not_high_impact"], ["DR03~DR11"])

    def test_prompt_defines_the_two_flags(self):
        import inspect
        src = inspect.getsource(g2_audit)
        self.assertIn("engine_high_impact", src)
        self.assertIn("不會自動變成阻擋", src)


class TestConditionAExplanation(unittest.TestCase):
    def test_failure_message_names_the_designed_rule(self):
        import inspect
        src = inspect.getsource(BaselineRun._step)
        self.assertIn("OD-12/OD-28", src)
        self.assertIn("no value filled", src)


# ------------------------------------------------------------------ simulated development decisions D1–D5
def _prop(status, score):
    return {"state": status, "proposal": {"candidate_score": score}}


class TestD1BaselineSupplement(unittest.TestCase):
    NEEDS = [{"need_id": f"UR0{i}"} for i in range(1, 5)]
    REQS = [{"requirement_id": "DR01", "relations": [{"need_id": "UR01", "strength": 9}, {"need_id": "UR02", "strength": 3},
                                                     {"need_id": "UR03", "strength": 0}, {"need_id": "UR04", "strength": None}]},
            {"requirement_id": "DR02", "relations": [{"need_id": "UR01", "strength": 0}, {"need_id": "UR02", "strength": 9},
                                                     {"need_id": "UR03", "strength": 1}, {"need_id": "UR04", "strength": 0}]}]

    def test_valid_and_flagged_are_used_abstain_is_left_out_and_nothing_is_filled(self):
        per = {"UR01": _prop("valid", 5), "UR02": _prop("flagged", 2), "UR03": _prop("abstain", None),
               "UR04": _prop("abstain", None)}
        out = baseline_supplement.compute(self.NEEDS, self.REQS, per)
        self.assertEqual(out["k_used"], {"UR01": 5, "UR02": 2})
        self.assertEqual(set(out["left_out_urs"]), {"UR03", "UR04"})
        self.assertEqual(out["h"], {"DR01": 5 * 9 + 2 * 3, "DR02": 2 * 9})   # UR04's null cell is in an excluded column
        self.assertEqual(out["ranking"][0], "DR01")
        self.assertTrue(out["simulated"])
        self.assertEqual(out["rule"], "A-SUPP-1")

    def test_null_cell_in_an_included_column_is_never_read_as_zero(self):
        per = {n["need_id"]: _prop("valid", 3) for n in self.NEEDS}
        out = baseline_supplement.compute(self.NEEDS, self.REQS, per)
        self.assertEqual(out["dr_not_computable"], {"DR01": ["UR04"]})   # left out, listed, not 0
        self.assertEqual(out["n_dr_ranked"], 1)

    def test_nothing_to_compute_is_reported_not_repaired(self):
        per = {n["need_id"]: _prop("abstain", None) for n in self.NEEDS}
        self.assertEqual(baseline_supplement.compute(self.NEEDS, self.REQS, per)["status"], "nothing_to_compute")


class TestD2D3D4ReleaseTightening(unittest.TestCase):
    def test_d2_audit_needs_evidence_overrides_a_supported_self_declaration_only_upward(self):
        audit = {"issues": [
            {"issue_id": "I1", "requirement_id": "DR17", "proposed_change": {"type": "assumption_status",
                                                                              "detail": {"status": "needs_evidence"}}},
            {"issue_id": "I2", "requirement_id": "DR05", "proposed_change": {"type": "assumption_status",
                                                                              "detail": {"status": "needs_evidence"}}},
            {"issue_id": "I3", "requirement_id": "DR06", "proposed_change": {"type": "assumption_status",
                                                                              "detail": {"status": "partly_supported"}}}]}
        concepts = {"I1": "mechanism", "I2": "feasibility", "I3": "mechanism"}
        ast = {"I1": "partly_supported", "I2": "partly_supported", "I3": "needs_evidence"}
        changed = audit_v01010.severity_propagation(audit, concepts, ast)
        self.assertEqual([c["issue_id"] for c in changed], ["I1"])
        self.assertEqual(ast, {"I1": "needs_evidence", "I2": "partly_supported", "I3": "needs_evidence"})  # never relaxed
        item = {"gate": "G2", "status": "unresolved", "code": "IC_DESIGN_ASSUMPTION_UNCONFIRMED", "issue_id": "I1",
                "subject": "DR17", "lifecycle": {"state": "OPEN"}}
        rel = r10.g2_release([item], [], {"concepts": concepts, "assumption_status": ast}, True)
        self.assertEqual(rel["n_blocking"], 1)

    def test_d3_semantic_high_impact_needs_a_material_safety_or_privacy_risk(self):
        audit = {"conflicts": [{"pair": "DR03~DR11", "high_impact": True}, {"pair": "DR04~DR15", "high_impact": True},
                               {"pair": "DR01~DR02", "high_impact": True}, {"pair": "DR07~DR08", "high_impact": True},
                               {"pair": "DR09~DR10", "high_impact": False}],
                 "risk_screen": [{"requirement_id": "DR03", "level": "material", "categories": ["privacy", "safety"]},
                                 {"requirement_id": "DR04", "level": "low", "categories": ["privacy"]},
                                 {"requirement_id": "DR15", "level": "material", "categories": ["security"]},
                                 {"requirement_id": "DR09", "level": "serious", "categories": ["safety"]}]}
        states = [{"pair": p, "state": "identified"} for p in ("DR03~DR11", "DR04~DR15", "DR01~DR02", "DR07~DR08", "DR09~DR10")]
        states[2]["state"] = "resolved_simulated"
        got = audit_v01010.semantic_high_impact(audit, states, engine_high_open=["DR07~DR08"])
        self.assertEqual(got["added_pairs"], ["DR03~DR11"])      # low / security-only / resolved / engine-high / unflagged: not added

    def test_d4_qc_disagree_on_k_is_a_blocking_scoring_dispute(self):
        audit = {"recheck_verdicts": {"UR20": [{"kind": "importance", "verdict": "disagree"}],
                                      "UR21": [{"kind": "importance", "verdict": "agree"}],
                                      "DR01|UR02": [{"kind": "relation", "verdict": "disagree"}]}}
        self.assertEqual(audit_v01010.k_disputes(audit), ["UR20"])
        rel = r10.g2_release([], [], {"k_disputes": ["UR20"]}, True)
        self.assertEqual([r["type"] for r in rel["blocking"]], ["unresolved_scoring_dispute"])

    def test_d4_praise_only_evidence_abstains_in_both_rubrics(self):
        for rub in (importance.RUBRIC, rules_v0107.K_RUBRIC):
            self.assertTrue(any("praise" in a for a in rub["abstain_when"]))

    def test_tightening_never_removes_a_blocker(self):
        item = {"gate": "G2", "status": "unresolved", "code": "IC_DESIGN_ASSUMPTION_UNCONFIRMED", "issue_id": "I9",
                "subject": "DR01", "lifecycle": {"state": "OPEN"}}
        base = r10.g2_release([item], ["DR07~DR08"], {"concepts": {"I9": "need"}, "assumption_status": {"I9": "needs_evidence"}}, True)
        more = r10.g2_release([item], ["DR07~DR08", "DR03~DR11"], {"concepts": {"I9": "need"}, "assumption_status": {"I9": "needs_evidence"},
                                                                    "k_disputes": ["UR20"]}, True)
        self.assertGreaterEqual(more["n_blocking"], base["n_blocking"])
        self.assertEqual(base["n_blocking"], 2)


class TestD5RankStability(unittest.TestCase):
    def _model(self):
        rows = [{"requirement_id": f"DR0{i}", "step12_multiplicative_joint_strength": s}
                for i, s in zip(range(1, 7), (0.50, 0.40, 0.395, 0.30, 0.20, 0.10))]
        return {"final": {"method": "multiplicative_step12", "ordered": [r["requirement_id"] for r in rows]},
                "rankings": rows,
                "needs": [{"need_id": "UR01", "k": 3, "k_provenance": "human_entry", "k_review_note": "SIMULATED PLACEHOLDER"},
                          {"need_id": "UR02", "k": 5, "k_provenance": "ai_candidate_accepted", "k_review_note": "x"}],
                "relations": {"UR01|DR01": 9, "UR02|DR01": 3, "UR02|DR02": 9},
                "soc": {"rating_provenance": {"DR01": {"comprehensibility": {"source": "simulated"},
                                                       "manageability": {"source": "candidate"}}}}}

    def test_lead_ties_and_marks(self):
        st = rank_stability.analyse(self._model())
        self.assertAlmostEqual(st["lead_rank1_over_rank2"]["share_of_rank1"], 0.2)
        self.assertIn(["DR02", "DR03"], st["near_tie_groups_in_top"])      # 0.40 vs 0.395 is within 2 %
        top1 = st["top"][0]
        self.assertEqual(top1["simulated_soc_dimensions"], ["comprehensibility"])
        self.assertAlmostEqual(top1["placeholder_k_share_of_h"], 27 / (27 + 15))
        self.assertEqual(top1["placeholder_k_urs"], ["UR01"])
        self.assertEqual(st["n_placeholder_k"], 1)

    def test_no_final_means_no_marks(self):
        self.assertIsNone(rank_stability.analyse({"final": None, "rankings": []}))


if __name__ == "__main__":
    unittest.main()
