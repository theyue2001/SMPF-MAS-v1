"""Descriptive α sensitivity of the Step-13 weighted-additive ranking (read-only).

method_rules_v07.json stage4: "sensitivity_analysis: can compare alternative
weight combinations; not required to redefine final method".

For one run whose Step 12–13 prioritization has been computed from approved
weights, this module reads Q_j and S_j from `stage4/prioritization` (read-only
memory view, like `cli.cmd_rankings`) and, for an explicit caller-supplied list
of α values (β = 1 − α), recomputes P_j and its ranks by calling the pinned
`scoring.integrate`. It never re-implements a formula, never writes to the run,
and is not part of the official deliverables (output spec v0.10 unchanged).

There is no default α grid: the caller passes the α values, or the CLI builds
the grid 0, step, 2·step, … ≤ 1 from an explicit --step.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

from . import scoring
from .util import read_json
from .views import latest_weight_approval

ANALYSIS = "descriptive_sensitivity_weighted_additive_step13"
STATEMENT = ("Descriptive sensitivity analysis only. It does not change the approved SOC weights or α/β, the three "
             "stored rankings, the design team's method decision or the final order, and it is not part of the "
             "official deliverables (SMPF_Quality_House.pdf / SMPF_Results.xlsx). It makes no recommendation.")
STATEMENT_ZH = ("僅為描述性敏感度分析：不更動已核准的 SOC 權重與 α/β、三種已保存排序、設計團隊方法決策與最終排序，"
                "也不屬於正式交付檔；不提供任何建議。")
RESOLUTION_NOTE = ("The order is evaluated only at the supplied α values. Between two adjacent supplied values whose "
                   "orders differ, the change lies somewhere in that open interval; it is not located exactly.")
TOL = 1e-12  # same tolerance as the calculator's tie rule (math.isclose rel/abs 1e-12)


class SensitivityError(ValueError):
    pass


# ---------------------------------------------------------------- α inputs (explicit, validated)
def validate_alphas(alphas) -> list[float]:
    """Explicit α values, each a finite number with 0 ≤ α ≤ 1. Returns them sorted,
    exact duplicates removed. An empty list is refused (no hidden default grid)."""
    if alphas is None or isinstance(alphas, (str, bytes)):
        raise SensitivityError("alphas must be an explicit list of numbers in [0, 1]")
    out = []
    for a in alphas:
        if isinstance(a, bool) or not isinstance(a, (int, float)) or not math.isfinite(a):
            raise SensitivityError(f"α {a!r} is not a finite number")
        if not 0 <= a <= 1:
            raise SensitivityError(f"α {a!r} is outside [0, 1]")
        out.append(float(a))
    if not out:
        raise SensitivityError("at least one α value is required (there is no default grid)")
    return sorted(set(out))


def parse_alphas(text: str) -> list[float]:
    """'0,0.25,0.5' -> [0.0, 0.25, 0.5]."""
    parts = [p.strip() for p in str(text).split(",") if p.strip()]
    try:
        values = [float(p) for p in parts]
    except ValueError as exc:
        raise SensitivityError(f"--alphas must be comma-separated numbers: {text!r}") from exc
    return validate_alphas(values)


def alphas_from_step(step) -> list[float]:
    """Grid 0, step, 2·step, … up to and including 1 when 1 is reached (rounded to
    10 decimals so that 0.1·3 is 0.3). 1 is not appended when the step does not reach it."""
    if isinstance(step, bool) or not isinstance(step, (int, float)) or not math.isfinite(step) or not 0 < step <= 1:
        raise SensitivityError(f"--step must be a number with 0 < step ≤ 1, got {step!r}")
    n = int(math.floor(1 / step + 1e-9))
    return validate_alphas([min(1.0, round(i * step, 10)) for i in range(n + 1)])


# ---------------------------------------------------------------- reading the run (read-only)
def _read_run(run_dir) -> dict:
    from .agents.backends import NullBackend
    from .workflow import open_context
    run_dir = Path(run_dir)
    info = read_json(run_dir / "run.json")
    ctx = open_context(run_dir, NullBackend())
    try:
        v = ctx.memory.view("human")  # read-only use, as in cli.cmd_rankings
        pri = v.get("stage4/prioritization")
        state = v.get("workflow/state")
        decision = v.get("human/method_decision")
        approval = latest_weight_approval(v, "integration_weights")
    finally:
        ctx.memory.close()
    if state is None and (run_dir / "baseline_state.json").exists():  # condition A
        state = read_json(run_dir / "baseline_state.json")
    return {"info": info, "pri": pri, "state": state or {}, "decision": decision, "approval": approval}


def _ranks_of(rows: list) -> dict:
    return {r["requirement_id"]: r["weighted_additive_rank"] for r in rows}


def _groups(ranks: dict) -> list[list[str]]:
    """Tie groups in rank order; IDs inside a group are equals (sorted only for display)."""
    by = {}
    for rid, rk in ranks.items():
        by.setdefault(rk, []).append(rid)
    return [sorted(by[k]) for k in sorted(by)]


# ---------------------------------------------------------------- analysis
def analyze(run_dir, alphas) -> dict:
    """Per-α Step-13 scores and ranks for the explicit α values (β = 1 − α).
    Raises SensitivityError when the run has no current Step 12–13 prioritization."""
    alphas = validate_alphas(alphas)
    data = _read_run(run_dir)
    pri, st, info = data["pri"], data["state"], data["info"]
    if pri is None:
        raise SensitivityError("stage4/prioritization not computed yet; run through G4 first")
    if info["condition_id"] != "A" and st.get("phase") not in ("G4", "completed"):
        raise SensitivityError(f"run is at {st.get('phase')}: the stored prioritization is not current "
                               "(re-run through G4 first)")
    rows = pri["requirements"]
    q = {r["requirement_id"]: r["qfd_normalized"] for r in rows}
    s = {r["requirement_id"]: r["soc_weighted"] for r in rows}
    approved = dict(pri["integration_weights"])
    approved_ranks = _ranks_of(rows)
    # integrity: the pinned calculator must reproduce the stored Step-13 result at the approved α/β
    check = {r["requirement_id"]: r for r in scoring.integrate(q, s, approved)}
    for r in rows:
        c = check[r["requirement_id"]]
        if (not math.isclose(c["step13_weighted_additive_score"], r["step13_weighted_additive_score"],
                             rel_tol=TOL, abs_tol=TOL) or c["weighted_additive_rank"] != r["weighted_additive_rank"]):
            raise SensitivityError(f"stored prioritization does not reproduce at the approved α/β for "
                                   f"{r['requirement_id']}; refusing to analyse")
    per_alpha = []
    for a in alphas:
        b = 1.0 - a
        res = {r["requirement_id"]: r for r in scoring.integrate(q, s, {"alpha": a, "beta": b})}
        ranks = {rid: res[rid]["weighted_additive_rank"] for rid in sorted(res)}
        groups = _groups(ranks)
        per_alpha.append({
            "alpha": a, "beta": b,
            "scores": {rid: res[rid]["step13_weighted_additive_score"] for rid in sorted(res)},
            "ranks": ranks,
            "rank_shift_vs_approved": {rid: ranks[rid] - approved_ranks[rid] for rid in ranks},
            "top1": groups[0],
            "order": groups,
            "same_order_as_approved": ranks == approved_ranks,
        })
    runs, changes = [], []
    for item in per_alpha:
        if runs and runs[-1]["ranks"] == item["ranks"]:
            runs[-1]["alpha_to"] = item["alpha"]
            runs[-1]["alphas"].append(item["alpha"])
            continue
        if runs:
            changes.append([runs[-1]["alpha_to"], item["alpha"]])
        runs.append({"alpha_from": item["alpha"], "alpha_to": item["alpha"], "alphas": [item["alpha"]],
                     "ranks": item["ranks"], "order": item["order"],
                     "same_order_as_approved": item["same_order_as_approved"]})
    method = pri.get("final_method")
    if method == "multiplicative_step12":
        note = ("The design team selected multiplicative_step12. α/β do not enter M_j, so this analysis does not "
                "affect the final order.")
    elif method == "weighted_additive_step13":
        note = (f"The design team selected weighted_additive_step13 with the approved α={approved['alpha']}, "
                f"β={approved['beta']}. Other α values are shown for comparison only.")
    else:
        note = "No design-team method decision is recorded; this analysis does not select a method."
    dec = data["decision"] or {}
    return {
        "analysis": ANALYSIS,
        "statement": STATEMENT, "statement_zh": STATEMENT_ZH,
        "changes_approved_weights": False, "changes_final_method": False, "official_deliverable": False,
        "run_id": info["run_id"], "case_id": info["case_id"], "condition": info["condition_id"],
        "run_phase": st.get("phase"), "run_status": st.get("status"),
        "formula_module_sha256": scoring.PINNED_SHA256,
        "final_method": method, "method_decision_id": dec.get("decision_id"),
        "method_decision_version": dec.get("decision_version"), "final_method_note": note,
        "approved_integration_weights": approved,
        "approved_integration_weights_decision_id": (data["approval"] or {}).get("decision_id"),
        "requirement_ids": sorted(q),
        "inputs": {rid: {"qfd_normalized": q[rid], "soc_weighted": s[rid]} for rid in sorted(q)},
        "reference_ranks": {
            "qfd_only": {r["requirement_id"]: r["qfd_only_rank"] for r in rows},
            "multiplicative_step12": {r["requirement_id"]: r["multiplicative_rank"] for r in rows},
            "weighted_additive_step13_at_approved_alpha": approved_ranks},
        "alphas": alphas,
        "per_alpha": per_alpha,
        "stable_order_runs": runs,
        "order_changes_between": changes,
        "resolution_note": RESOLUTION_NOTE,
        "tie_rule": "competition ranks (1,1,3) from the pinned calculator; IDs inside a tie group are equals",
    }


# ---------------------------------------------------------------- CLI (wired into cli.py by the integrator)
def cmd_sensitivity(args) -> int:
    try:
        alphas = parse_alphas(args.alphas) if args.alphas is not None else alphas_from_step(args.step)
        out = analyze(args.run_dir, alphas)
    except SensitivityError as exc:
        sys.stdout.write(json.dumps({"error": str(exc)}, ensure_ascii=False, indent=2) + "\n")
        return 2
    sys.stdout.write(json.dumps(out, ensure_ascii=False, indent=2) + "\n")
    return 0


def register(subparsers):
    """Add the `sensitivity` subcommand to an argparse subparsers object."""
    sp = subparsers.add_parser(
        "sensitivity", help="descriptive α sensitivity of the Step-13 ranking (read-only; not an official "
                            "deliverable; changes no weight or decision)")
    sp.add_argument("run_dir")
    grid = sp.add_mutually_exclusive_group(required=True)
    grid.add_argument("--alphas", help="explicit comma-separated α values in [0,1], e.g. 0,0.25,0.5 (β = 1 − α)")
    grid.add_argument("--step", type=float, help="explicit α grid 0, step, 2·step, … ≤ 1 (0 < step ≤ 1)")
    sp.set_defaults(fn=cmd_sensitivity)
    return sp
