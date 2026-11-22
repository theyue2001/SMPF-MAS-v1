"""Human SOC rating review (P1, engine 0.4.4; researcher decision RD-P1-20261109).

SOC SOP, evaluation procedure step 4: "不足以評估時合法 abstain，保留問題供人工補充，
不得任意推估". This module is the path through which a PERSON supplies or confirms
individual SOC ratings at G3:

  * one record per DR × dimension: an explicit integer 1–7, a rationale and the
    evidence IDs it rests on (may be empty for a system-level judgment);
  * nothing is ever filled automatically: a dimension nobody rated stays missing
    (never 0, 1 or 4), and a null "rating" is refused rather than read as a value;
  * a review is bound to the stage3/soc version it was made against; if the SOC
    output is re-evaluated later, earlier reviews no longer apply (they are kept
    as history and have to be given again for the new candidates);
  * the approved formula module is untouched: the calculation receives the
    candidate ratings with the human-reviewed values laid over them.
"""
from __future__ import annotations

from . import scoring

KEY = "human/G3/soc_review"
RECORD_KEYS = {"requirement_id", "dimension", "rating", "rationale", "evidence_ids", "basis"}
# engine 0.10.0 (handbook v0.10.8, RD-V0108-20261121): what a person's rating rests on
BASES = ("evidence", "system_level_judgment", "simulated")
SCALE = range(1, 8)


class SOCReviewError(ValueError):
    pass


def validate(records, soc_env: dict, active_ids: list, evidence_ok, strict: bool = False,
             sandbox: bool = False) -> list[dict]:
    """Checks one soc_rating_review submission. evidence_ok(eid) -> (bool, why).
    Returns normalised records; raises SOCReviewError listing every problem.
    strict (handbook v0.10.8): every record states its `basis` (default `evidence`); an evidence-based rating cites at
    least one evidence ID; a SIMULATED value (basis `simulated` or a rationale starting with 'SIMULATED') is refused
    outside a pilot sandbox. In every rule version a simulated value is refused outside a sandbox.
    Engine 0.11.0 (v0.10.9-dev): `sandbox` means "simulated values permitted", i.e. the run's evaluation mode is
    DEVELOPMENT (a development run or a pilot sandbox); a FORMAL run refuses them."""
    if not isinstance(records, list) or not records:
        raise SOCReviewError("soc_rating_review must be a non-empty list of {requirement_id, dimension, rating, "
                             "rationale, evidence_ids}")
    assessed = {a.get("requirement_id") for a in (soc_env or {}).get("assessments", [])}
    errs, seen, out = [], set(), []
    for k, r in enumerate(records):
        where = f"soc_rating_review[{k}]"
        if not isinstance(r, dict):
            errs.append(f"{where}: must be an object")
            continue
        extra = set(r) - RECORD_KEYS
        if extra:
            errs.append(f"{where}: unknown fields {sorted(extra)}")
        rid, dim, val = r.get("requirement_id"), r.get("dimension"), r.get("rating")
        if rid not in active_ids:
            errs.append(f"{where}: {rid} is not an active approved DR")
        elif rid not in assessed:
            errs.append(f"{where}: {rid} has no SOC assessment in the version under review")
        if dim not in scoring.SOC_DIMS:
            errs.append(f"{where}: dimension must be one of {list(scoring.SOC_DIMS)}")
        if val is None:
            errs.append(f"{where}: rating is null — leave a dimension out to keep it unrated; it is never filled")
        elif isinstance(val, bool) or not isinstance(val, int) or val not in SCALE:
            errs.append(f"{where}: rating must be an integer 1–7")
        if not (r.get("rationale") or "").strip():
            errs.append(f"{where}: rationale is required")
        ev = r.get("evidence_ids", [])
        if not isinstance(ev, list) or not all(isinstance(e, str) for e in ev):
            errs.append(f"{where}: evidence_ids must be a list of evidence IDs")
        else:
            for eid in ev:
                ok, why = evidence_ok(eid)
                if not ok:
                    errs.append(f"{where}: {eid}: {why}")
        if (rid, dim) in seen:
            errs.append(f"{where}: {rid}.{dim} given twice")
        seen.add((rid, dim))
        basis = r.get("basis")
        simulated = basis == "simulated" or str(r.get("rationale") or "").lstrip().upper().startswith("SIMULATED")
        if basis is not None and basis not in BASES:
            errs.append(f"{where}: basis must be one of {list(BASES)}")
        if simulated and not sandbox:
            errs.append(f"{where}: a SIMULATED value is accepted only in DEVELOPMENT mode (a development run or a pilot "
                        "sandbox); it never enters a FORMAL run (engine 0.11.0, v0.10.9-dev)")
        if strict:
            basis = basis or ("simulated" if simulated else "evidence")
            if basis == "evidence" and isinstance(ev, list) and not ev:
                errs.append(f"{where}: an evidence-based rating cites at least one evidence ID (missing evidence is "
                            "never replaced by a score; use basis system_level_judgment only for a stated "
                            "system-level judgment)")
            if simulated and basis != "simulated":
                errs.append(f"{where}: a SIMULATED rationale needs basis 'simulated'")
        rec = {"requirement_id": rid, "dimension": dim, "rating": val,
               "rationale": (r.get("rationale") or "").strip(), "evidence_ids": list(ev or [])}
        if basis is not None:
            rec["basis"] = basis
        out.append(rec)
    if errs:
        raise SOCReviewError("; ".join(errs))
    return out


def current_reviews(entries, soc_ref: dict) -> dict:
    """{(rid, dim): (record, entry_version)} from the review entries bound to
    soc_ref; a later entry replaces an earlier one for the same DR × dimension.
    entries: [(version, entry)] in version order."""
    out = {}
    for version, entry in entries or []:
        if entry.get("soc_ref") != soc_ref:
            continue
        for rec in entry.get("records", []):
            out[(rec["requirement_id"], rec["dimension"])] = (rec, version)
    return out


def overlay(assessments: list, reviews: dict) -> tuple[list, dict]:
    """Candidate assessments with the human-reviewed values laid over them.
    Returns (assessments for the calculation, provenance {rid: {dim: {...}}}).
    An agent abstention counts as rated only once a person has reviewed this DR
    and every one of its null dimensions has a human rating; without any review
    of the DR its status is left exactly as the agent gave it (an abstention with
    numbers present still blocks). Nothing is filled otherwise."""
    out, prov = [], {}
    for a in assessments:
        rid = a.get("requirement_id")
        ratings = dict(a.get("ratings") or {})
        p = {}
        for d in scoring.SOC_DIMS:
            hit = reviews.get((rid, d))
            if hit:
                ratings[d] = hit[0]["rating"]
                p[d] = {"source": "human_review", "review_ref": {"key": KEY, "version": hit[1]}}
            else:
                p[d] = {"source": "candidate", "review_ref": None}
        b = dict(a, ratings=ratings)
        if (a.get("status") == "abstain" and reviewed_dims(reviews, rid)
                and all(ratings.get(d) is not None for d in scoring.SOC_DIMS)):
            b["status"] = "human_reviewed"  # only for the calculation; the stored agent output is unchanged
        out.append(b)
        prov[rid] = p
    return out, prov


def reviewed_dims(reviews: dict, rid: str) -> set:
    return {d for (r, d) in reviews if r == rid}


def load_entries(view) -> list:
    """[(version, entry)] of every stored review entry, oldest first."""
    n = view.latest_version(KEY) or 0
    return [(v, view.get(KEY, v)) for v in range(1, n + 1)]


def reviews_for(view, soc_ref: dict) -> dict:
    return current_reviews(load_entries(view), soc_ref)
