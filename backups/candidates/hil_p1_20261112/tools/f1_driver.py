"""B1 helper: scripted TEST ONLY reviewer for the synthetic case F1 (dev copy only).

Authorised by the researcher (2026-11-12): TEST ONLY SOC weights 1/3 each, alpha=beta=0.5, final
method = the one the v0.10 package gate draft names (Step 13 weighted additive); a scripted reviewer
(role synthetic_test_reviewer, channel synthetic_script) answers the other human gates of the F1 run
only. It refuses non-synthetic cases, never invents evidence or importance, and stops at anything
it may not answer (non-waivable issues, adjudication requests, unmappable importance).

  python -B tools/f1_driver.py RUN_DIR      answer the one open request (if any), then advance
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from smpf_mas import METHOD_VERSION
from smpf_mas.cases import load_case
from smpf_mas.reviewer import ROLE, SyntheticOnlyError
from smpf_mas.workflow import MASRun

CASE_PATH = Path(__file__).resolve().parent.parent / "data" / "cases" / "SYN_F_LIBRARY_COMPLETE_V1.json"
SOC_W = {"comprehensibility": 1 / 3, "manageability": 1 / 3, "meaningfulness": 1 / 3}
AB = {"alpha": 0.5, "beta": 0.5}
NOTE = "SYNTHETIC TEST ONLY - not a research approval; engineering test of the human-decision path (case F1)"
BASE = {"reviewer_id": "synthetic-script", "reviewer_role": ROLE, "channel": "synthetic_script"}


def approval(kind: str, weights: dict, case_id: str) -> dict:
    return {"weights": weights, "decision_id": f"SYN-F1-{kind}", "approved_by_role": ROLE,
            "approved_by": "synthetic-script", "approved_at": "synthetic", "provenance": "synthetic_test_reviewer",
            "note": NOTE}


def importance_records(run, case) -> tuple[list, list]:
    """TEST ONLY mapping rule (OD-5 is not decided; nothing here is a research rule): a UR takes the rating of a
    need clue only when the clue was NOT split, i.e. the UR is the only UR whose evidence lies inside that clue's
    evidence and the UR's evidence lies inside exactly one clue. Split or cross-clue URs stay unmapped (their
    object differs from the rated clue), so the run stops rather than inventing a k_i."""
    needs = run.ctx.memory.get("human", case.case_id, "approved/G1") or {}
    urs = needs.get("needs") or needs.get("approved_needs") or []
    if not urs:  # fall back to the latest stage-1 proposal
        urs = (run.ctx.memory.get("human", case.case_id, "stage1/needs") or {}).get("needs") or []
    rating = {r["need_id"]: r["score"] for r in
              (case.importance_records if isinstance(case.importance_records, list)
               else case.importance_records.get("records", []))}
    out, unmapped = [], []
    for u in urs:
        ev = set(u.get("evidence_ids") or [])
        inside = [c for c in case.need_clues if ev and ev <= set(c["evidence_ids"])]
        ok = False
        if len(inside) == 1 and inside[0]["clue_id"] in rating:
            c = inside[0]
            siblings = [x for x in urs if set(x.get("evidence_ids") or []) and
                        set(x.get("evidence_ids") or []) <= set(c["evidence_ids"])]
            split = len(siblings) > 1  # researcher 2026-11-12: split URs inherit the parent clue rating (TEST ONLY)
            ok = True
        if ok:
            out.append({"need_id": u["need_id"], "score": rating[inside[0]["clue_id"]],
                        "source_or_protocol": f"TEST ONLY: rating of clue {inside[0]['clue_id']}"
                                              + (" inherited by a split UR (test-limited, not an OD-5 rule), " if split else ", ")
                                              + "fictional survey n=6"})
        else:
            unmapped.append(u["need_id"])
    return out, unmapped


def main(argv=None) -> int:
    run_dir = Path(argv[0] if argv else sys.argv[1])
    case = load_case(CASE_PATH)
    if case.case_type != "synthetic":
        raise SyntheticOnlyError("synthetic cases only")
    run = MASRun.open(run_dir)
    out = {"action": None}
    try:
        st = run.state()
        reqs = run.requests()
        if st["status"] == "awaiting_human" and reqs:
            req = reqs[0]
            need = set(req["required_inputs"])
            base = dict(BASE, request_id=req["request_id"], rationale=NOTE)
            payload = {}
            if "soc_weights_approval" in need:
                payload["soc_weights_approval"] = approval("SOC", SOC_W, case.case_id)
            if "integration_weights_approval" in need:
                payload["integration_weights_approval"] = approval("AB", AB, case.case_id)
            if "method_decision" in need:
                payload["method_decision"] = {
                    "decision_id": "SYN-F1-METHOD", "decision_version": "1", "method": "weighted_additive_step13",
                    "approved_by_role": ROLE, "approved_by": "synthetic-script",
                    "design_goal": "engineering test of the G4 decision and export path",
                    "reason": "TEST ONLY: the v0.10 gate draft names the Step 13 P ranking as the final output",
                    "method_version": METHOD_VERSION, "soc_weights": SOC_W, "integration_weights": AB,
                    "decided_at": "synthetic", "preregistered": False, "synthetic_test_only": True}
            if "importance_records" in need:
                recs, unmapped = importance_records(run, case)
                if unmapped:
                    out.update(action="STOP", reason=f"importance cannot be mapped for {unmapped}; not invented")
                    print(json.dumps(out, ensure_ascii=False))
                    return 2
                payload["importance_records"] = recs
            if payload:
                run.submit_decision(dict(base, decision="provide_input", payload=payload))
                out.update(action="provide_input", gate=req["gate_id"], inputs=sorted(payload))
            else:
                non = [i for i in req["issues"] if not i["waivable"] and i["resolution"] == "open"]
                waivable = [i["issue_id"] for i in req["issues"] if i["waivable"] and i["resolution"] == "open"]
                if req.get("kind") != "gate_issues" or non or not waivable or "accept" not in req["allowed_decisions"]:
                    out.update(action="STOP", gate=req["gate_id"], kind=req.get("kind"),
                               reason="a request the scripted reviewer may not answer",
                               non_waivable=sorted({i["code"] for i in non}),
                               allowed=req["allowed_decisions"], required_inputs=sorted(need))
                    print(json.dumps(out, ensure_ascii=False))
                    return 2
                run.submit_decision(dict(base, decision="accept", issue_ids=waivable))
                out.update(action="accept", gate=req["gate_id"],
                           codes=sorted({i["code"] for i in req["issues"] if i["waivable"]}), n=len(waivable))
        st = run.advance()
        out.update(status=st["status"], phase=st["phase"], gate_attempts=st["gate_attempts"])
    finally:
        run.close()
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
