"""Gate re-validation in dependency order after an approved upstream change (engine 0.11.0, handbook v0.10.9-dev,
RD-V0109-20261122).

When an approved upstream item changes (evidence, UR, classification, k, DR, r, SOC ratings, SOC weights, ranking
parameters), dependency.py marks every gate whose basis changed as STALE and every gate below it as INVALID DEPENDENCY.
A historical approval never validates the modified result. This module re-validates ONE gate at a time, always the
earliest one that is not current and whose upstream gate is current (G1 and G2 are re-validated through their own gate
workflow or the post-run correction path; this module handles G3 and G4):

  G3  recompute S_j from the current SOC basis with the pinned formulas (same function as the run, same mode rules:
      SIMULATED values only in DEVELOPMENT, participant ratings in a declared FORMAL run); list every DR whose content
      (text or translation-chain record) changed since the SOC ratings were approved - its ratings were given for the
      earlier wording, so the re-validation decision must state how that is handled; no new red integrity finding
  G4  recompute the three rankings from the current approved Q and S with the recorded alpha/beta and method decision,
      run the independent exact verification (must match) and the descriptive robustness analyses; when the order
      changed, the design team's earlier method decision is flagged for re-confirmation

The re-check is recorded (gate/<G>/revalidation), the person's decision (or, in DEVELOPMENT mode only, a SIMULATED
development decision) is recorded (human/revalidation), and only then a new approved/<G> version with fresh dependency
fingerprints is written. Earlier versions stay readable; gate reports are never rewritten.
"""
from __future__ import annotations

from pathlib import Path

from . import calc, dependency, evaluation_mode, soc_review
from . import integrity as integ
from .util import now_iso, read_json, sha256_text
from .views import current_approval, latest_weight_approval

RECHECK_KEY = "gate/{gate}/revalidation"
DECISION_KEY = "human/revalidation"
GATES = ("G3", "G4")


class RevalidationError(ValueError):
    pass


def _dr_fps(env: dict | None) -> dict:
    det = {d.get("requirement_id"): d for d in (env or {}).get("dr_details") or [] if isinstance(d, dict)}
    return {r["requirement_id"]: dependency._fp((r.get("requirement_text"), det.get(r["requirement_id"])))
            for r in (env or {}).get("requirements") or []}


def target_gate(view) -> tuple[str | None, list]:
    rows = dependency.gate_validity(view)
    first = dependency.earliest_invalid(rows)
    return first, rows


def plan(view, info: dict, gate: str) -> dict:
    """The re-check of `gate` on the current content; nothing is written. Raises when the gate is not the next one
    to re-validate."""
    first, rows = target_gate(view)
    if gate not in GATES:
        raise RevalidationError("this path re-validates G3 and G4; G1 / G2 are re-validated through their gate workflow "
                                "or the post-run correction path")
    if first is None:
        raise RevalidationError("every gate is current; nothing to re-validate")
    if first != gate:
        raise RevalidationError(f"re-validate in dependency order: {first} is the earliest gate that is not current")
    up = {"G3": "G2", "G4": "G3"}[gate]
    up_row = next(r for r in rows if r["gate"] == up)
    if up_row["state"] != "current":
        raise RevalidationError(f"{up} is {up_row['state']}: re-validate it first")
    mode = evaluation_mode.for_run(info, view)
    ap2, ap3, ap4 = current_approval(view, "G2"), current_approval(view, "G3"), current_approval(view, "G4")
    calc2 = view.get(ap2["calc_ref"]["key"], ap2["calc_ref"]["version"])
    findings, writes = [], []
    row = next(r for r in rows if r["gate"] == gate)
    out = {"gate": gate, "checked_at": now_iso(), "evaluation_mode": mode["mode"], "changed": row["changed"],
           "state_before": row["state"], "approval_before": row.get("approved_ref")}
    if gate == "G3":
        if not ap3:
            raise RevalidationError("G3 has no approval to re-validate")
        soc_ref = ap3["soc_ref"]
        env3 = view.get(soc_ref["key"], soc_ref["version"])
        active = list(ap2.get("active_requirement_ids") or [])
        excl = set(((view.get("workflow/exclusions") or {}).get("G3")) or [])
        active = [x for x in active if x not in excl]
        w = latest_weight_approval(view, "soc_weights")
        reviews = soc_review.reviews_for(view, soc_ref)
        pcells = None
        if evaluation_mode.participant_ratings_required(info.get("config"), mode["source"] == "pilot_sandbox"):
            from . import participant_ratings
            pcells = participant_ratings.cells_for_view(view, active)
        res = calc.compute_soc(env3["assessments"], active, w["weights"] if w else None, reviews=reviews,
                               refuse_simulated=mode["mode"] != evaluation_mode.DEVELOPMENT, participant_cells=pcells)
        res["soc_ref"] = soc_ref
        res["evaluation_mode"] = mode["mode"]
        if res["status"] != "ok":
            findings.append({"code": "SOC_RECALC_" + res["status"].upper(), "severity": "blocked",
                             "message": f"S_j cannot be recomputed: {res['status']} {res.get('error') or res['missing']}"})
        old = view.get(ap3["calc_ref"]["key"], ap3["calc_ref"]["version"]) or {}
        out["s_changed"] = res.get("s") != old.get("s")
        # the G2 content the SOC ratings were approved on, against the current G2 content
        e3 = view.get_entry("approved/G3")
        g2_then = dependency.entry_at(view, "approved/G2", e3.get("created_at")) if e3 else None
        then_env = None
        if g2_then:
            p = g2_then["payload"]
            then_env = view.get(p["requirements_ref"]["key"], p["requirements_ref"]["version"])
        now_env = view.get(ap2["requirements_ref"]["key"], ap2["requirements_ref"]["version"])
        a, b = _dr_fps(then_env), _dr_fps(now_env)
        changed_drs = sorted(r for r in b if r in active and a.get(r) != b[r])
        out["soc_basis_changed_drs"] = changed_drs
        for r in changed_drs:
            findings.append({"code": "SOC_BASIS_CHANGED", "severity": "escalate", "subject": r,
                             "message": f"{r}: the DR text / translation-chain record changed after its SOC ratings were "
                                        "approved; the ratings were given for the earlier wording. The re-validation "
                                        "decision states whether they still apply or must be re-rated (never silently "
                                        "carried over)"})
        new_ap = dict(ap3)
        writes.append(("deterministic_calculator", "stage3/soc_calc", res))
        out["calc"] = {k: res.get(k) for k in ("status", "s", "missing", "weights", "error")}
        out["_new_approval"] = new_ap
        out["_calc_key"] = "stage3/soc_calc"
    else:
        from . import robustness, soc_provenance, verify_calc
        from .agents.domain import build_prioritization
        if not ap4 or not ap3:
            raise RevalidationError("G4 has no approval to re-validate")
        calc3 = view.get(ap3["calc_ref"]["key"], ap3["calc_ref"]["version"])
        ab = latest_weight_approval(view, "integration_weights")
        decision = view.get("human/method_decision")
        built = build_prioritization(info["case_id"], calc2["q"], calc3["s"], ab["weights"], decision)
        pri, fin = built["prioritization"], built["final_selection"]
        ver = verify_calc.verify(calc2, calc3, pri)
        out["verification"] = {"status": ver["status"], "mismatches": len(ver["mismatches"]),
                               "rank_mismatches": len(ver["rank_mismatches"])}
        if ver["status"] != "verified":
            findings.append({"code": "CALC_VERIFICATION_MISMATCH", "severity": "blocked",
                             "message": f"independent verification: {ver['status']}"})
        old_pri = view.get(ap4["prioritization_ref"]["key"], ap4["prioritization_ref"]["version"]) or {}
        old_rows = {r["requirement_id"]: r for r in old_pri.get("requirements") or []}
        changes = []
        for r in pri["requirements"]:
            o = old_rows.get(r["requirement_id"]) or {}
            if any(o.get(f) != r[f] for f in ("qfd_only_rank", "multiplicative_rank", "weighted_additive_rank")):
                changes.append({"requirement_id": r["requirement_id"],
                                "m_rank": [o.get("multiplicative_rank"), r["multiplicative_rank"]],
                                "p_rank": [o.get("weighted_additive_rank"), r["weighted_additive_rank"]],
                                "qfd_rank": [o.get("qfd_only_rank"), r["qfd_only_rank"]]})
        out["ranking_changes"] = changes
        if changes and decision:
            findings.append({"code": "METHOD_DECISION_RECONFIRM", "severity": "escalate", "subject": "method_decision",
                             "message": f"{len(changes)} DR(s) changed rank; the design team's method decision "
                                        f"({decision.get('decision_id')}) was made on the earlier ranking and is "
                                        "re-confirmed (or changed) by the design team - the recomputed final order "
                                        "uses the same recorded method"})
        sim = soc_provenance.for_view(view)["simulated"]
        rob = robustness.analyse(calc2, calc3, pri, (info.get("config") or {}).get("sensitivity_alphas"),
                                 simulated_drs={r for r, _ in sim}) if calc3.get("s") is not None else None
        writes.append(("prioritizer", "stage4/prioritization", pri))
        if fin is not None:
            writes.append(("prioritizer", "stage4/final_selection", fin))
        writes.append(("deterministic_calculator", "stage4/calc_verification", ver))
        if rob is not None:
            writes.append(("deterministic_calculator", "stage4/robustness", rob))
        out["_new_approval"] = dict(ap4)
    ic = integ.current_integrity(view, info)
    red = [f for f in ic["findings"] if f["class"] == integ.RED and f["code"] != "IC_GATE_STALE"]
    if red:
        findings.append({"code": "INTEGRITY_RED", "severity": "blocked",
                         "message": f"{len(red)} confirmed error(s) in the current integrity check: "
                                    + ", ".join(sorted({f['code'] for f in red}))})
    out["findings"] = findings
    out["decision"] = "blocked" if any(f["severity"] == "blocked" for f in findings) else (
        "needs_decision" if findings else "pass")
    out["_writes"] = writes
    return out


def submit(run_dir, gate: str, *, reviewer_id: str, reviewer_role: str, rationale: str,
           instruction_text: str | None = None, instruction_source: str | None = None) -> dict:
    """Record the re-check, the decision and the new approval of `gate` in the run (in place, hash-chained log)."""
    from .execlog import ExecutionLog
    from .memory import SharedMemory
    run_dir = Path(run_dir).resolve()
    info = read_json(run_dir / "run.json")
    info["_run_dir"] = str(run_dir)
    if not (reviewer_id or "").strip() or not (reviewer_role or "").strip() or not (rationale or "").strip():
        raise RevalidationError("a re-validation decision needs reviewer id, role and rationale")
    if reviewer_role.lower().startswith("claude"):
        raise RevalidationError("the assistant cannot approve a gate")
    simulated = evaluation_mode.is_simulated_decision({"reviewer_role": reviewer_role})
    v = integ.ReadOnlyView(run_dir)
    try:
        mode = evaluation_mode.for_run(info, v)
        if simulated and mode["mode"] != evaluation_mode.DEVELOPMENT:
            raise RevalidationError("a SIMULATED development decision is accepted only in DEVELOPMENT mode")
        p = plan(v, info, gate)
    finally:
        v.close()
    if p["decision"] == "blocked":
        raise RevalidationError(f"{gate} re-check blocked: " + "; ".join(f["message"] for f in p["findings"]))
    log = ExecutionLog(run_dir / "execution_log.jsonl", info["run_id"], info["condition_id"], info["case_id"])
    mem = SharedMemory(run_dir / "memory.sqlite", info["case_id"], info["condition_id"], info["run_id"], log=log)
    try:
        refs = {}
        for actor, key, payload in p["_writes"]:
            refs[key] = mem.put(actor, info["case_id"], key, None, payload)
        recheck = {k: v_ for k, v_ in p.items() if not k.startswith("_")}
        rk = RECHECK_KEY.format(gate=gate)
        rv = mem.put("quality_checker", info["case_id"], rk, None, recheck)
        dec = {"gate": gate, "decision": "approve_revalidated" if p["decision"] in ("pass", "needs_decision") else None,
               "reviewer_id": reviewer_id, "reviewer_role": reviewer_role, "rationale": rationale.strip(),
               "decided_at": now_iso(), "recheck_ref": f"{rk}@v{rv}",
               "accepted_findings": [f.get("code") + (":" + f["subject"] if f.get("subject") else "")
                                     for f in p["findings"]],
               "instruction_text": instruction_text, "instruction_source": instruction_source,
               "instruction_sha256": sha256_text(instruction_text) if instruction_text else None,
               **({"simulated_decision": True,
                   "simulated_note": "SIMULATED development decision (DEVELOPMENT mode): tests the re-validation "
                                     "workflow; never a person's approval"} if simulated else {})}
        dv = mem.put("human", info["case_id"], DECISION_KEY, None, dec)
        ap = p["_new_approval"]
        ap.pop("dependency_fingerprints", None)
        if gate == "G3":
            ap["calc_ref"] = {"key": "stage3/soc_calc", "version": refs["stage3/soc_calc"]}
        else:
            ap["prioritization_ref"] = {"key": "stage4/prioritization", "version": refs["stage4/prioritization"]}
            if "stage4/final_selection" in refs:
                ap["final_selection_ref"] = {"key": "stage4/final_selection", "version": refs["stage4/final_selection"]}
        ap["revalidation"] = {"decision_ref": f"{DECISION_KEY}@v{dv}", "recheck_ref": f"{rk}@v{rv}",
                              "prior_approval": p["approval_before"], "simulated_decision": simulated,
                              "note": "re-validated on the current content after an upstream change; the earlier "
                                      "approval stays as history only"}
        if simulated:
            ap["simulated_decision"] = True
        ap.pop("superseded", None)
        view = mem.view("dependency_tracker")
        ap["dependency_fingerprints"] = dependency.approval_fingerprints(view, gate, ap, layout=dependency.LAYOUT)
        av = mem.put("coordinator", info["case_id"], f"approved/{gate}", None, ap)
        log.event("gate_revalidated", gate_id=gate, agent_id="coordinator", reviewer_role=reviewer_role,
                  status=p["decision"], decision="approve_revalidated",
                  details={"recheck_ref": f"{rk}@v{rv}", "decision_ref": f"{DECISION_KEY}@v{dv}",
                           "approval_ref": f"approved/{gate}@v{av}", "simulated_decision": simulated,
                           "findings": [f["code"] for f in p["findings"]], "refs": refs})
    finally:
        mem.close()
    return {"gate": gate, "recheck": p["decision"], "findings": p["findings"], "approval_ref": f"approved/{gate}@v{av}",
            "decision_ref": f"{DECISION_KEY}@v{dv}", "simulated_decision": simulated,
            **({"ranking_changes": p.get("ranking_changes")} if gate == "G4" else {"s_changed": p.get("s_changed")})}
