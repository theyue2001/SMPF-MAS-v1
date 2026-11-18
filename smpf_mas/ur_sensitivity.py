"""UR-subset sensitivity of the three rankings (engine 0.6.2, RD-ULC-20261118 P1; protocol draft v2 section 8).

Read-only and deterministic. Every number comes from the pinned calculator through `calc` / `scoring`; no formula is
written here. A scenario only changes WHICH URs enter the QFD step (h_j = sum k_i * r_ij, per-case Min-Max); k, r and
the SOC values of the DRs stay exactly as recorded. A "merge" scenario is modelled as removing the absorbed UR (the
target keeps its own k and relations): the engine never invents a k or an r for a merged UR, so this is a stated
approximation, not a re-rating. Results are descriptive evidence for the researcher; nothing is written to a run, and
the CLI refuses an output path inside a run dir.

inputs (plain dict, so the module is testable without a run):
  needs:               [{"need_id", "evidence_ids"?, ...}]   the approved URs
  requirements:        [{"requirement_id", "relations": [{"need_id", "strength"}]}]   the active DRs
  input_importance, human_importance, ai_importance: k records as calc.compute_qfd takes them
  excluded_requirement_ids: DRs excluded at G2
  soc_s:               {requirement_id: S}    approved SOC values per DR (UR-independent)
  integration_weights: {"alpha", "beta"}
"""
from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from . import calc, scoring
from .views import approved_needs, approved_requirements, current_approval, human_importance, latest_weight_approval

RANKINGS = {"qfd_only": "qfd_only_rank", "multiplicative": "multiplicative_rank",
            "weighted_additive": "weighted_additive_rank"}
THRESHOLDS = (15, 20, 25, None)  # None = no limit
TOP_N = 5


class SensitivityError(RuntimeError):
    pass


def compute(inputs: dict, drop=()) -> dict:
    """QFD (Steps 8-9) over the URs not in `drop`, then the three rankings (Steps 12-13) with the recorded S."""
    drop = set(drop)
    needs = [n for n in inputs["needs"] if n["need_id"] not in drop]
    unknown = drop - {n["need_id"] for n in inputs["needs"]}
    if unknown:
        raise SensitivityError(f"unknown URs in scenario: {sorted(unknown)}")
    if not needs:
        return {"status": "no_urs", "urs": [], "rows": None}
    res = calc.compute_qfd(needs, inputs["requirements"], inputs.get("input_importance") or [],
                           inputs.get("human_importance") or [], inputs.get("excluded_requirement_ids") or (),
                           ai_importance=inputs.get("ai_importance"))
    out = {"status": res["status"], "urs": [n["need_id"] for n in needs], "h": res["h"], "q": res["q"], "rows": None,
           "error": res["error"]}
    if res["status"] != "ok":
        return out
    soc = {rid: inputs["soc_s"][rid] for rid in res["q"]}
    out["rows"] = scoring.integrate(res["q"], soc, inputs["integration_weights"])
    return out


def _rank_vector(rows: list, field: str) -> dict:
    return {r["requirement_id"]: r[field] for r in rows}


def kendall_tau_b(a: dict, b: dict) -> float | None:
    """Kendall tau-b between two rank vectors over the same ids (ties handled); None when undefined."""
    ids = sorted(a)
    if ids != sorted(b) or len(ids) < 2:
        return None
    conc = disc = ta = tb = 0
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            da, db = a[ids[i]] - a[ids[j]], b[ids[i]] - b[ids[j]]
            if da == 0 and db == 0:
                continue
            if da == 0:
                ta += 1
            elif db == 0:
                tb += 1
            elif (da > 0) == (db > 0):
                conc += 1
            else:
                disc += 1
    denom = ((conc + disc + ta) * (conc + disc + tb)) ** 0.5
    return None if denom == 0 else (conc - disc) / denom


def compare(full: dict, scen: dict) -> dict:
    """Per ranking: tau-b, top-N overlap, max and mean absolute rank shift of scenario vs the full set."""
    if full.get("rows") is None or scen.get("rows") is None:
        return {"status": scen.get("status") if scen.get("rows") is None else full.get("status"), "rankings": None}
    out = {}
    for name, field in RANKINGS.items():
        a, b = _rank_vector(full["rows"], field), _rank_vector(scen["rows"], field)
        top_a = {k for k, v in a.items() if v <= TOP_N}
        top_b = {k for k, v in b.items() if v <= TOP_N}
        shifts = [abs(a[k] - b[k]) for k in a]
        out[name] = {"tau_b": kendall_tau_b(a, b),
                     "top_n_overlap": (len(top_a & top_b) / len(top_a | top_b)) if (top_a | top_b) else None,
                     "top_n": TOP_N, "max_rank_shift": max(shifts), "mean_rank_shift": sum(shifts) / len(shifts)}
    return {"status": "ok", "rankings": out}


def evidence_chain_loss(inputs: dict, drop) -> dict:
    """Descriptive (protocol 8.4): for each DR, the evidence ids that reach it only through the dropped URs
    (UR with r > 0 to the DR). Nothing is re-rated."""
    drop = set(drop)
    ev = {n["need_id"]: set(n.get("evidence_ids") or []) for n in inputs["needs"]}
    out = {}
    for r in inputs["requirements"]:
        if r["requirement_id"] in set(inputs.get("excluded_requirement_ids") or ()):
            continue
        linked = [x["need_id"] for x in r.get("relations", []) if (x.get("strength") or 0) > 0 and x["need_id"] in ev]
        before = set().union(*[ev[n] for n in linked]) if linked else set()
        after = set().union(*[ev[n] for n in linked if n not in drop]) if linked else set()
        lost = sorted(before - after)
        if lost or [n for n in linked if n in drop]:
            out[r["requirement_id"]] = {"linked_urs": linked, "dropped_urs": [n for n in linked if n in drop],
                                        "evidence_lost": lost, "urs_left": [n for n in linked if n not in drop]}
    return out


def threshold_scan(n_urs: int, thresholds=THRESHOLDS) -> list:
    """How many URs would have to be merged away / scoped out at each threshold (0 = none needed)."""
    return [{"threshold": t if t is not None else "unlimited", "forced_dispositions": 0 if t is None else max(0, n_urs - t)}
            for t in thresholds]


def analyse(inputs: dict, scenarios: dict | None = None, leave_one_out: bool = True) -> dict:
    """The protocol-8 report for one case. `scenarios`: {name: [UR ids to remove]}."""
    full = compute(inputs)
    if full["status"] != "ok":
        raise SensitivityError(f"the full UR set does not compute: {full['status']} {full.get('error') or ''}")
    report = {"n_urs": len(full["urs"]), "n_drs": len(full["q"]),
              "full": {"urs": full["urs"], "rows": full["rows"]},
              "threshold_scan": threshold_scan(len(full["urs"])), "scenarios": {}, "leave_one_out": {}}
    for name, drop in sorted((scenarios or {}).items()):
        s = compute(inputs, drop)
        report["scenarios"][name] = {"removed_urs": sorted(drop), "status": s["status"],
                                     "comparison": compare(full, s),
                                     "evidence_chain_loss": evidence_chain_loss(inputs, drop)}
    if leave_one_out:
        for n in full["urs"]:
            s = compute(inputs, [n])
            report["leave_one_out"][n] = {"status": s["status"], "comparison": compare(full, s),
                                          "h_max_change": _h_change(full, s)}
    return report


def _h_change(full: dict, scen: dict) -> float | None:
    if full.get("h") is None or scen.get("h") is None:
        return None
    return max(abs(full["h"][k] - scen["h"][k]) for k in full["h"])


def matches_formal(inputs: dict, stored_qfd_calc: dict, stored_rows: list | None = None) -> dict:
    """Acceptance check: the full-set result equals what the run itself computed (difference must be exactly 0)."""
    full = compute(inputs)
    out = {"status": full["status"], "h_max_abs_diff": None, "q_max_abs_diff": None, "rows_max_abs_diff": None}
    if full["status"] != "ok":
        return out
    out["h_max_abs_diff"] = max(abs(full["h"][k] - stored_qfd_calc["h"][k]) for k in full["h"])
    out["q_max_abs_diff"] = max(abs(full["q"][k] - stored_qfd_calc["q"][k]) for k in full["q"])
    if stored_rows is not None:
        by = {r["requirement_id"]: r for r in stored_rows}
        diffs = [abs(r[f] - by[r["requirement_id"]][f]) for r in full["rows"]
                 for f in ("step12_multiplicative_joint_strength", "step13_weighted_additive_score")]
        diffs += [abs(r[f] - by[r["requirement_id"]][f]) for r in full["rows"] for f in RANKINGS.values()]
        out["rows_max_abs_diff"] = max(diffs) if diffs else 0
    return out


def load_inputs(run_dir) -> dict:
    """Read the inputs from a run WITHOUT touching it: the three core files are copied to a temporary folder and
    opened there (opening a run can add memory access rows). Needs approved G1, G2 and G3."""
    from .workflow import ai_importance_records, open_context
    run_dir = Path(run_dir)
    tmp = Path(tempfile.mkdtemp(prefix="smpf_sens_"))
    try:
        for name in ("run.json", "execution_log.jsonl", "memory.sqlite"):
            shutil.copy2(run_dir / name, tmp / name)
        for extra in ("sandbox.json",):
            if (run_dir / extra).exists():
                shutil.copy2(run_dir / extra, tmp / extra)
        ctx = open_context(tmp)
        try:
            v = ctx.memory.view("human")  # read-only use, on the temporary copy
            needs = approved_needs(v)
            ap2, ap3 = current_approval(v, "G2"), current_approval(v, "G3")
            if not needs or not ap2 or not ap3:
                raise SensitivityError("the run needs approved G1, G2 and G3 (the sandbox must have passed G3) before a "
                                       "UR sensitivity analysis")
            reqs, _ = approved_requirements(v)
            soc_calc = v.get(ap3["calc_ref"]["key"], ap3["calc_ref"]["version"])
            w = latest_weight_approval(v, "integration_weights")
            if w is None or soc_calc.get("s") is None:
                raise SensitivityError("integration weights or SOC values are not recorded in this run")
            return {"needs": needs, "requirements": reqs, "input_importance": v.get("input/importance_records") or [],
                    "human_importance": human_importance(v), "ai_importance": ai_importance_records(ctx, v, needs),
                    "excluded_requirement_ids": ap2.get("excluded_requirement_ids") or [], "soc_s": soc_calc["s"],
                    "integration_weights": w["weights"]}
        finally:
            ctx.memory.close()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
