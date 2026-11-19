"""Shared flow for the 0.6.2 pilot-sandbox tests (RD-ULC-20261118): a v0.10.7 synthetic run driven by test doubles
for the Claude Code subagents (the same doubles as tests/test_rules_v0107.py). No model is called."""
from __future__ import annotations

import json
from pathlib import Path

from smpf_mas import limit_review
from smpf_mas.agents.backends import ClaudeCodeTaskBackend
from smpf_mas.reviewer import review_until_blocked
from smpf_mas.util import read_json
from smpf_mas.workflow import MASRun

from tests.helpers import TmpCase, test_decision
from tests.test_rules_v0107 import TestV0107Run, answer

REVIEWER = {"reviewer_id": "researcher-test", "reviewer_role": "researcher", "channel": "test"}


class V0107Flow(TmpCase):
    _case, _config, _answer = TestV0107Run._case, TestV0107Run._config, TestV0107Run._answer

    def to_g1(self, n_urs=21, **config):
        folder = self._case()
        if config.get("ur_limit_policy") == "default":  # no key: the engine's default (0.8.0: strict_20 is written)
            config.pop("ur_limit_policy")
        elif config.get("ur_limit_policy") == "tier":  # 0.8.0: the trial tier only as a case-bound decision
            from smpf_mas.cases import load_case
            config.update(ur_limit_policy="UR-LIMIT-TIER-TRIAL-0.1", ur_limit_policy_decision_id="RD-TEST-TIER",
                          ur_limit_policy_case_ids=[load_case(folder).case_id])
        else:
            config.setdefault("ur_limit_policy", "strict_20")  # the P1 sandbox tests exercise the strict rule
        case, run = self.mas(folder, config=self._config(**config), backend=ClaudeCodeTaskBackend())
        packets = []
        for _ in range(10):
            st = run.advance()
            if st["status"] != "awaiting_agent":
                break
            self._answer(st, folder, packets, n_urs=n_urs)
        return case, run, folder

    def complete_run(self):
        """A 3-UR v0.10.7 run taken through G1-G4 to completion (synthetic reviewer)."""
        folder = self._case()
        case, run = self.mas(folder, config=self._config(), backend=ClaudeCodeTaskBackend())
        packets = []

        def drain(limit):
            for _ in range(limit):
                st = run.advance()
                if st["status"] != "awaiting_agent":
                    return st
                self._answer(st, folder, packets)
            return st

        drain(30)
        req = run.requests()[0]
        run.submit_decision({"request_id": req["request_id"], "decision": "provide_input", "reviewer_id": "t1",
                             "reviewer_role": "synthetic_test_reviewer", "rationale": "test", "channel": "test",
                             "payload": {"importance_review": [{"need_id": u, "action": "accept"}
                                                               for u in ("UR01", "UR02", "UR03")]}})
        drain(10)
        review_until_blocked(run, case, max_rounds=5)
        drain(5)
        review_until_blocked(run, case, max_rounds=5)
        req = run.requests()[0]
        run.submit_decision({"request_id": req["request_id"], "decision": "provide_input", "reviewer_id": "t1",
                             "reviewer_role": "synthetic_test_reviewer", "rationale": "test", "channel": "test",
                             "payload": {"method_decision": test_decision(case, "multiplicative_step12")}})
        review_until_blocked(run, case, max_rounds=5)
        assert run.state()["status"] == "completed", run.state()
        return case, run, folder

    # ------------------------------------------------------------ the researcher's review for the current G1 request
    def g1_state(self, run, case):
        mem = run.ctx.memory
        rep = mem.get("human", case.case_id, "gate/G1/report")
        env = mem.get("human", case.case_id, "stage1/needs", rep["input_refs"]["needs"]["version"])
        ids = set(rep["summary"]["candidate_need_ids"])
        return env, [n for n in env["needs"] if n["need_id"] in ids]

    def full_review(self, run, case, **over):
        """A complete, internally consistent review for every active UR (what a researcher would have to supply)."""
        env, active = self.g1_state(run, case)
        n = len(active)
        rev = limit_review.template(active, env["ur_details"])
        rev.update(decision_id="RD-PILOT-TEST-1", reviewer_id="researcher-test")
        rev["prerequisites"]["other_g1_issues_closed"] = True
        ids = [a["need_id"] for a in active]
        for i, entry in enumerate(rev["needs"]):
            me, near = active[i], active[(i + 1) % n]
            entry["E"].update(result="pass", original_evidence_ids=me["evidence_ids"][:1], researcher_confirmed_inference=True,
                              duplicate_or_missing_positions_closed=True, known_gaps=[])
            entry["S"].update(result="pass", nearest_need_id=ids[(i + 1) % n], differs_in=["context"],
                              evidence_ids=[me["evidence_ids"][0], near["evidence_ids"][0]],
                              loss_if_merged="merging would lose the separate use context of this need")
            entry["C"].update(result="pass", classification_confirmed=True, note="confirmed")
            entry["R"].update(result="pass", scope_basis="inside the case scope: design-study work and support (test)")
            entry["Q"].update(result="pass", atomic=True, is_user_need_not_solution_or_constraint=True,
                              conflicts_resolved=True)
        rev["pairs"] = [{"a": ids[i], "b": ids[(i + 1) % n], "reason": "kept apart: different use context (test)"}
                        for i in range(n)]
        rev["downstream_impact"] = {"max_relation_cells": n * 5, "k_review_items": n, "g2_coverage_records": n,
                                    "sensitivity_items": ["full_vs_scenarios", "leave_one_out"]}
        rev.update(over)
        return rev

    def decide_review(self, run, review, **kw):
        req = run.requests()[0]
        d = {"request_id": req["request_id"], "decision": "provide_input", "rationale": "over-limit review (test)",
             "payload": {"limit_review": review}}
        d.update(REVIEWER)
        d.update(kw)
        return run.submit_decision(d)

    def open_sandbox(self, rec):
        """Open a sandbox forked at a blocked G1 and reissue the stale request so it offers the review path
        (the engine withdraws and re-checks the same gate; no agent runs, nothing is decided or waived)."""
        run = MASRun.open(rec["sandbox_dir"])
        req = run.requests()[0]
        run.reissue_request(req["request_id"], "pilot sandbox: offer the over-limit review path (test)")
        run.advance()
        return run

