"""Scripted reviewer for SYNTHETIC engineering cases only.

It exists so the full human-in-the-loop path can be exercised end-to-end in
tests. Every decision it records carries reviewer_role
'synthetic_test_reviewer'; it refuses to act on non-synthetic cases and never
invents a method decision (the caller must pass one explicitly, if any).
"""
from __future__ import annotations

ROLE = "synthetic_test_reviewer"


class SyntheticOnlyError(RuntimeError):
    pass


def synthetic_weight_approvals(case) -> dict:
    """Turn a synthetic run_config's PROPOSED weights into approval records that
    are explicitly labelled as synthetic test approvals."""
    out = {}
    pw = case.proposed_weights or {}
    if "soc_weights" in pw:
        out["soc_weights_approval"] = {"weights": pw["soc_weights"], "decision_id": f"SYN-W-SOC-{case.case_id}",
                                       "approved_by_role": ROLE, "approved_by": "synthetic-script",
                                       "approved_at": "synthetic", "provenance": "synthetic_test_reviewer",
                                       "note": "engineering test only; not a research approval"}
    if "integration_weights" in pw:
        out["integration_weights_approval"] = {"weights": pw["integration_weights"],
                                               "decision_id": f"SYN-W-AB-{case.case_id}",
                                               "approved_by_role": ROLE, "approved_by": "synthetic-script",
                                               "approved_at": "synthetic", "provenance": "synthetic_test_reviewer",
                                               "note": "engineering test only; not a research approval"}
    return out


def review_until_blocked(run, case, method_decision: dict | None = None, max_rounds: int = 30,
                         exclusions: dict | None = None) -> dict:
    """Drive run.advance() and answer each request: provide synthetic inputs if
    needed, otherwise accept waivable issues. Stops on anything else."""
    if case.case_type != "synthetic":
        raise SyntheticOnlyError("the scripted reviewer only runs on synthetic engineering cases")
    weights = synthetic_weight_approvals(case)
    exclusions = exclusions or {}
    trail = []
    for _ in range(max_rounds):
        st = run.advance()
        if st["status"] != "awaiting_human":
            break
        req = run.requests()[0]
        needs = set(req["required_inputs"])
        payload = {}
        if "soc_weights_approval" in needs and "soc_weights_approval" in weights:
            payload["soc_weights_approval"] = weights["soc_weights_approval"]
        if "integration_weights_approval" in needs and "integration_weights_approval" in weights:
            payload["integration_weights_approval"] = weights["integration_weights_approval"]
        if "method_decision" in needs and method_decision:
            payload["method_decision"] = method_decision
        base = {"request_id": req["request_id"], "reviewer_id": "synthetic-script", "reviewer_role": ROLE,
                "channel": "synthetic_script"}
        if req["gate_id"] in exclusions and "explicitly_not_evaluate" in req["allowed_decisions"]:
            subj = [s for s in exclusions.pop(req["gate_id"]) if s in {i["subject"] for i in req["issues"]}]
            if subj:
                run.submit_decision(dict(base, decision="explicitly_not_evaluate", subjects=subj,
                                         rationale="synthetic test exclusion"))
                trail.append((req["gate_id"], "explicitly_not_evaluate", subj))
                continue
        if payload:
            run.submit_decision(dict(base, decision="provide_input", payload=payload,
                                     rationale="synthetic engineering test input"))
            trail.append((req["gate_id"], "provide_input", sorted(payload)))
            continue
        waivable = [i["issue_id"] for i in req["issues"] if i["waivable"]]
        if waivable and "accept" in req["allowed_decisions"]:
            run.submit_decision(dict(base, decision="accept", issue_ids=waivable,
                                     rationale="synthetic engineering test acceptance"))
            trail.append((req["gate_id"], "accept", sorted({i["code"] for i in req["issues"] if i["waivable"]})))
            continue
        break  # needs a real decision (e.g. method selection) -> leave it open
    return {"state": run.state(), "trail": trail}
