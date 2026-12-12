"""Condition-A labelled supplement: the "AI-candidate, unreviewed" QFD-only view (Round 9, simulated development decision
RD-R9-SIM-D1). A DIAGNOSTIC; it is NOT an engine run, not a ranking of record and never replaces condition A's own outcome.

Why: condition A (OD-12 / OD-28) uses only `valid` AI importance candidates and fails when any UR has no k. On real data
that is almost certain, so A never yields a ranking to compare with B. This module applies ONE fixed rule, registered
before the results are seen, to the AI candidates of ANY run (A's own, or B's candidates before any person touched them),
so A and B are treated identically:

  Rule A-SUPP-1
    k      every AI candidate with a valid integer 1–5 score (state `valid` or `flagged`) is used, labelled unreviewed;
           `abstain`, `invalid` and `absent` URs are NOT given a value: they are left out of h and listed;
    r      a null relation cell is never read as 0: a DR with a null cell in an included UR column is `not computable`
           and is left out of the ordering (listed); a null cell in an excluded UR column has no effect;
    score  the approved calculator functions (qfd_importance, minmax_qfd, qfd_only_ranks), unchanged, on that subset;
           QFD-only (Q) only: no SOC exists for A, so M and P are not computed.
Nothing is approved, filled or reviewed; the person-in-the-loop steps of B are not applied to either side.
"""
from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from . import importance, rules_v0108, scoring

RULE = "A-SUPP-1"
DECISION_REF = "RD-R9-SIM-D1"
USED_STATES = ("valid", "flagged")


def compute(needs: list, requirements: list, per_need: dict) -> dict:
    """Pure function. per_need: importance.assess(...)['per_need'] (state + proposal per UR)."""
    need_ids = [n["need_id"] for n in needs]
    k, left_out = {}, {}
    for nid in need_ids:
        x = per_need.get(nid)
        if x is None:
            left_out[nid] = "user_rated_or_not_assessed"
        elif x["state"] in USED_STATES and importance.is_valid_score((x["proposal"] or {}).get("candidate_score")):
            k[nid] = x["proposal"]["candidate_score"]
        else:
            left_out[nid] = x["state"]
    rel, not_computable = {}, {}
    for r in requirements:
        rid = r["requirement_id"]
        given = {x["need_id"]: x.get("strength") for x in r.get("relations") or []}
        bad = [nid for nid in k if given.get(nid) is None]
        if bad:
            not_computable[rid] = bad
            continue
        for nid in k:
            rel[(nid, rid)] = given[nid]
    active = [r["requirement_id"] for r in requirements if r["requirement_id"] not in not_computable]
    out = {"rule": RULE, "decision_ref": DECISION_REF, "simulated": True, "label": "AI 候選（未覆核）｜QFD-only｜診斷，非引擎執行",
           "k_used": k, "k_states_used": {n: per_need[n]["state"] for n in k},
           "left_out_urs": left_out, "dr_not_computable": not_computable,
           "n_ur": len(need_ids), "n_ur_used": len(k), "n_dr": len(requirements), "n_dr_ranked": len(active),
           "h": None, "q": None, "ranking": None, "status": "ok"}
    if not k or not active:
        out["status"] = "nothing_to_compute"
        return out
    try:
        h = scoring.decimal_inputs_calculator().qfd_importance(k, active, rel)  # 0.31.0
        q = scoring.minmax_qfd(h)
    except ValueError as exc:  # e.g. every h equal: Min–Max undefined (never repaired)
        out.update(status="undefined", error=str(exc))
        return out
    ranks = scoring.qfd_only_ranks(q)
    out.update(h=h, q=q, ranking=sorted(active, key=lambda d: (ranks[d], d)))
    return out


def _copy(run_dir: str) -> tuple[str, str]:
    tmp = tempfile.mkdtemp(prefix="smpf_suppl_")
    dst = str(Path(tmp) / "run")
    shutil.copytree(run_dir, dst)
    return tmp, dst


def from_run(run_dir: str) -> dict:
    """Read-only: works on a temporary COPY of the run directory, so the run (and its logs) is never touched."""
    from . import evidence as ev
    from .workflow import open_context
    from .views import approved_needs
    tmp, dst = _copy(run_dir)
    try:
        ctx = open_context(dst)
        v = ctx.memory.view("deterministic_calculator")
        entry = v.get_entry("stage2/importance")
        if entry is None:
            return {"rule": RULE, "status": "no_importance_candidates"}
        try:
            needs = approved_needs(v)
        except Exception:  # noqa: BLE001
            needs = []
        if not needs:  # condition A has no G1: its own stage-1 needs
            needs = (v.get("stage1/needs") or {}).get("needs") or []
        reqs = (v.get("stage2/requirements") or {}).get("requirements") or []
        usable = {e["evidence_id"] for e in (v.get("input/evidence") or [])
                  if ev.usable_for_analysis(e, ctx.authorization)[0]}
        offered = {e for n in needs for e in n.get("evidence_ids") or []}
        by_id = {n["need_id"]: n for n in needs}
        user_rated = {r["need_id"] for r in v.get("input/importance_records") or []}
        res = importance.assess(entry["payload"], list(by_id), by_id, usable & offered, user_rated,
                                rules_v0108.is_v0108(ctx.config))
        out = compute(needs, reqs, res["per_need"])
        out.update(run_id=getattr(ctx, "run_id", None), condition=ctx.condition_id,
                   importance_version=entry["version"], requirements_version=v.latest_version("stage2/requirements"))
        return out
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
