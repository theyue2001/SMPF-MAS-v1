"""Deterministic calculation steps (Steps 8–13) as pure functions.

Every number comes from the pinned v0.10 module via smpf_mas.scoring; this file
only assembles inputs, records which inputs were used, and turns calculator
exceptions into explicit statuses so a Gate can stop (never default to 0/1).
"""
from __future__ import annotations

from . import scoring, soc_review
from .util import sha256_obj

ONE_HOT = {d: {k: (1.0 if k == d else 0.0) for k in scoring.SOC_DIMS} for d in scoring.SOC_DIMS}


def resolve_importance(need_ids, input_records, human_records, ai_records=None) -> tuple[dict, list, list]:
    """k_i comes only from recorded ratings. A human entry for the same UR
    supersedes an imported one; both stay in memory. Returns (k, used, missing).

    0.5.0 (RD-G2IMP-20261113): `ai_records` are AI candidates that already qualified under the run's review
    policy (importance.qualified_ai_records). They rank LOWEST: a user/protocol rating or a human entry
    for the same UR always wins, so an AI estimate never replaces a rating a person supplied."""
    by_need = {}
    for rec in ai_records or []:
        by_need[rec["need_id"]] = rec
    for rec in input_records or []:
        by_need[rec["need_id"]] = rec
    for rec in human_records or []:
        by_need[rec["need_id"]] = rec
    k, used, missing = {}, [], []
    for nid in need_ids:
        rec = by_need.get(nid)
        if rec is None:
            missing.append(nid)
        else:
            k[nid] = rec["score"]
            used.append(rec)
    return k, used, missing


def _sc(decimal_inputs: bool):
    """The calculator functions: the pinned module, or (engine 0.31.0, independent-mean rating input) its mechanically
    derived decimal-input variant - same formulas, range-only validation of k and SOC (scoring.decimal_inputs_*)."""
    return scoring.decimal_inputs_calculator() if decimal_inputs else scoring.calc


def compute_qfd(needs: list, requirements: list, input_importance: list, human_importance: list,
                excluded_requirement_ids=(), ai_importance=None, decimal_inputs: bool = False) -> dict:
    """Steps 8–9 + QFD-only ranking over the active, evaluated DR set of one case."""
    sc = _sc(decimal_inputs)
    need_ids = [n["need_id"] for n in needs]
    active = [r for r in requirements if r["requirement_id"] not in set(excluded_requirement_ids)]
    active_ids = [r["requirement_id"] for r in active]
    k, used, missing_k = resolve_importance(need_ids, input_importance, human_importance, ai_importance)
    relations, missing_rel = {}, []
    for r in active:
        given = {rel["need_id"]: rel.get("strength") for rel in r.get("relations", [])}
        for nid in need_ids:
            v = given.get(nid)
            if v is None:
                missing_rel.append(f"{r['requirement_id']}x{nid}")
            else:
                relations[(nid, r["requirement_id"])] = v
    out = {"status": "ok", "need_ids": need_ids, "active_requirement_ids": active_ids,
           "excluded_requirement_ids": sorted(excluded_requirement_ids),
           "importance_used": used, "importance_missing": missing_k, "relations_missing": missing_rel,
           "relations_used": [{"need_id": a, "requirement_id": b, "strength": v}
                              for (a, b), v in sorted(relations.items())],
           "h": None, "q": None, "qfd_only_rank": None, "error": None,
           "formula_module_sha256": scoring.PINNED_SHA256}
    if decimal_inputs:
        out.update(input_mode="decimal", derived_module_sha256=scoring.decimal_inputs_digest())
    if not active_ids:
        out["status"] = "no_active_requirements"
    elif missing_k:
        out["status"] = "importance_missing"
    elif missing_rel:
        out["status"] = "relations_incomplete"
    else:
        try:
            h = sc.qfd_importance(k, active_ids, relations)
        except ValueError as exc:
            out.update(status="calc_error", error=str(exc))
            return out
        out["h"] = h
        try:
            q = sc.minmax_qfd(h)
        except ValueError as exc:
            out.update(status="minmax_undefined", error=str(exc))
            return out
        out["q"] = q
        out["qfd_only_rank"] = sc._ranks([{"requirement_id": r, "qfd_normalized": x} for r, x in q.items()],
                                         "qfd_normalized") if decimal_inputs else scoring.qfd_only_ranks(q)
    out["input_hash"] = sha256_obj({"needs": need_ids, "k": k, "relations": out["relations_used"]})
    return out


def _participant_s(ratings: dict, weights: dict, cells: dict):
    import math
    s, norm, agg = {}, {d: {} for d in scoring.SOC_DIMS}, {}
    for rid in ratings:
        pids = None
        for d in scoring.SOC_DIMS:
            by = (cells.get((rid, d)) or {}).get("by_participant") or {}
            pids = set(by) if pids is None else pids & set(by)
        pids = sorted(pids or [])
        if not pids:
            raise ValueError(f"{rid}: no participant rated all three SOC dimensions")
        s_vals, n_vals = [], {d: [] for d in scoring.SOC_DIMS}
        for pid in pids:
            prof = {d: cells[(rid, d)]["by_participant"][pid] for d in scoring.SOC_DIMS}
            s_vals.append(scoring.soc_weighted({rid: prof}, weights)[rid])
            for d in scoring.SOC_DIMS:
                n_vals[d].append(scoring.soc_weighted({rid: prof}, ONE_HOT[d])[rid])
        s[rid] = math.fsum(s_vals) / len(s_vals)
        for d in scoring.SOC_DIMS:
            norm[d][rid] = math.fsum(n_vals[d]) / len(n_vals[d])
        agg[rid] = {"procedure": "arithmetic_mean", "n_participants": len(pids), "participants": pids}
    return s, norm, agg


def compute_soc(assessments: list, active_requirement_ids: list, weights: dict | None,
                reviews: dict | None = None, refuse_simulated: bool = False,
                participant_cells: dict | None = None, decimal_inputs: bool = False,
                ratings_exact: dict | None = None) -> dict:
    """Steps 10–11. Per-dimension normalised values use the same approved
    soc_weighted() with one-hot weights, so (x-1)/6 is never re-implemented.
    0.4.4 (P1): `reviews` lays the human-reviewed ratings over the candidates
    (soc_review.overlay); a dimension nobody rated stays missing — nothing is filled."""
    prov = None
    sc = _sc(decimal_inputs)
    # engine 0.11.0 (v0.10.9-dev): the calculation itself refuses SIMULATED values in a FORMAL run (not only the gate)
    if refuse_simulated and reviews:
        from . import rules_v0108
        sim = sorted(f"{rid}.{d}" for (rid, d), (rec, _v) in reviews.items() if rules_v0108.is_simulated_record(rec))
        if sim:
            return {"status": "simulated_refused", "active_requirement_ids": list(active_requirement_ids),
                    "weights": weights, "ratings": {}, "normalized": None, "s": None, "missing": [],
                    "formula_module_sha256": scoring.PINNED_SHA256, "rating_provenance": None,
                    "error": f"FORMAL mode: SIMULATED values are never used in a formal ranking calculation ({sim[:10]})"}
    if participant_cells is not None:  # FORMAL (declared): participant values replace the AI candidates
        from . import participant_ratings
        assessments = participant_ratings.overlay_assessments(assessments, active_requirement_ids, participant_cells)
        reviews = None
    if reviews is not None:
        assessments, prov = soc_review.overlay(assessments, reviews)
    out = {"status": "ok", "active_requirement_ids": list(active_requirement_ids), "weights": weights,
           "ratings": {}, "normalized": None, "s": None, "missing": [], "error": None,
           "formula_module_sha256": scoring.PINNED_SHA256,
           "rating_provenance": None if prov is None else
           {rid: prov[rid] for rid in active_requirement_ids if rid in prov}}
    if decimal_inputs:  # independent-mean rating input (0.31.0): decimal means, exact values kept beside the floats
        out.update(input_mode="decimal", derived_module_sha256=scoring.decimal_inputs_digest())
        if ratings_exact:
            out["ratings_exact"] = {r: ratings_exact[r] for r in active_requirement_ids if r in ratings_exact}
    if participant_cells is not None:
        out["rating_source"] = "participant"
        out["participant_cells"] = {f"{r}:{d}": {k: c[k] for k in ("state", "value", "n")}
                                    for (r, d), c in participant_cells.items() if r in active_requirement_ids}
    by_id = {a["requirement_id"]: a for a in assessments}
    for rid in active_requirement_ids:
        a = by_id.get(rid)
        if a is None or any(a["ratings"].get(d) is None for d in scoring.SOC_DIMS) or a.get("status") == "abstain":
            out["missing"].append(rid)
        else:
            out["ratings"][rid] = {d: a["ratings"][d] for d in scoring.SOC_DIMS}
    if out["missing"]:
        out["status"] = "ratings_incomplete"
        return out
    if weights is None:
        out["status"] = "weights_not_approved"
        return out
    try:
        if participant_cells is not None:
            # R14: the arithmetic mean over participants, computed with the PINNED integer calculator per participant
            # (the calculator accepts integer ratings only and is never changed). (x-1)/6 and the weighted sum are
            # linear, so the mean of per-participant S_j (and of per-participant normalised dimension values) equals
            # S_j on the mean ratings exactly; every participant rated all three dimensions of the DR (balanced).
            out["s"], out["normalized"], out["aggregation"] = _participant_s(out["ratings"], weights, participant_cells)
        else:
            out["s"] = sc.soc_weighted(out["ratings"], weights)
            out["normalized"] = {d: sc.soc_weighted(out["ratings"], ONE_HOT[d]) for d in scoring.SOC_DIMS}
    except ValueError as exc:
        out.update(status="calc_error", error=str(exc))
    return out


def compute_prioritization(q: dict, s: dict, integration_weights: dict) -> list[dict]:
    """Steps 12–13: all three rankings, no final method chosen."""
    return scoring.integrate(q, s, integration_weights)


def apply_method_decision(rows: list, decision: dict) -> list[dict]:
    """Only a recorded design-team decision orders the final list."""
    return scoring.select_final_order(rows, decision["method"], decision)
