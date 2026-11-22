"""Participant SOC ratings for FORMAL case evaluation (engine 0.11.0, handbook v0.10.9-dev, RD-V0109-20261122).

In an explicitly declared FORMAL run the SOC ratings that enter S_j come from actual study participants: each rates
the expected psychological-support value of the relevant DRs on comprehensibility, manageability and meaningfulness,
1-7 (the approved scale; the formulas are unchanged). The AI's candidate ratings stay visible as reference only.

  records        kept exactly as imported (human/G3/participant_ratings, every import a new version); a participant is
                 identified only by a pseudonymous code (P01 ...), never a name
  missing        a missing rating carries a missing_reason; it is NEVER imputed. The only implemented missing-data rule
                 is `block` (a cell without a usable rating blocks G3); a protocol rule must be approved before any other
                 handling is used
  aggregation    one rating per cell needs no aggregation. Several ratings per cell are aggregated ONLY with a recorded,
                 approved procedure (human/G3/soc_aggregation_approval: decision id, procedure, approver). The engine
                 implements candidate procedures (median, arithmetic_mean) so that an approved choice can be applied
                 deterministically; none of them is approved by default and the engine never picks one
  simulated      a simulated value can never be a participant rating (refused at import)
"""
from __future__ import annotations

import re
from fractions import Fraction

from . import scoring

RATINGS_KEY = "human/G3/participant_ratings"
AGGREGATION_KEY = "human/G3/soc_aggregation_approval"
PARTICIPANT_ID = re.compile(r"^[A-Z]{1,4}\d{1,4}$")
SCALE = range(1, 8)
# implemented so that an APPROVED choice can be applied; none is approved by default (no default, no fallback)
CANDIDATE_PROCEDURES = ("median", "arithmetic_mean")
MISSING_RULES = ("block",)
RECORD_KEYS = {"participant_id", "requirement_id", "dimension", "rating", "missing_reason", "note"}


class ParticipantRatingError(ValueError):
    pass


def validate_import(doc: dict, active_ids: list) -> dict:
    """One import: {'import_id', 'instrument_version', 'collected_at', 'source_ref', 'records': [...]}."""
    errs = []
    if not isinstance(doc, dict):
        raise ParticipantRatingError("participant_soc_ratings must be an object")
    for k in ("import_id", "instrument_version", "collected_at", "source_ref"):
        if not str(doc.get(k) or "").strip():
            errs.append(f"{k} is required (provenance of the participant data)")
    recs = doc.get("records")
    if not isinstance(recs, list) or not recs:
        errs.append("records must be a non-empty list")
        recs = []
    seen = set()
    for i, r in enumerate(recs):
        w = f"records[{i}]"
        if not isinstance(r, dict):
            errs.append(f"{w}: must be an object")
            continue
        extra = set(r) - RECORD_KEYS
        if extra:
            errs.append(f"{w}: unknown fields {sorted(extra)}")
        pid = str(r.get("participant_id") or "")
        if not PARTICIPANT_ID.match(pid):
            errs.append(f"{w}: participant_id must be a pseudonymous code like P01 (never a name)")
        if r.get("requirement_id") not in active_ids:
            errs.append(f"{w}: {r.get('requirement_id')} is not an active approved DR")
        if r.get("dimension") not in scoring.SOC_DIMS:
            errs.append(f"{w}: dimension must be one of {list(scoring.SOC_DIMS)}")
        v = r.get("rating")
        if v is None:
            if not str(r.get("missing_reason") or "").strip():
                errs.append(f"{w}: a missing rating needs missing_reason (it is never imputed)")
        elif isinstance(v, bool) or not isinstance(v, int) or v not in SCALE:
            errs.append(f"{w}: rating must be an integer 1-7 or null with missing_reason")
        if "SIMULATED" in str(r.get("note") or "").upper() or "SIMULATED" in str(r.get("missing_reason") or "").upper():
            errs.append(f"{w}: a simulated value is never a participant rating")
        key = (pid, r.get("requirement_id"), r.get("dimension"))
        if key in seen:
            errs.append(f"{w}: {key} given twice in one import")
        seen.add(key)
    if errs:
        raise ParticipantRatingError("; ".join(errs))
    return {k: doc[k] for k in ("import_id", "instrument_version", "collected_at", "source_ref")} | {
        "records": [dict(r) for r in recs]}


def validate_aggregation(rec: dict) -> dict:
    errs = []
    for k in ("decision_id", "procedure", "missing_rule", "approved_by", "approved_by_role", "approved_at"):
        if not str((rec or {}).get(k) or "").strip():
            errs.append(f"{k} is required")
    if (rec or {}).get("procedure") not in CANDIDATE_PROCEDURES:
        errs.append(f"procedure must be one of the implemented procedures {list(CANDIDATE_PROCEDURES)}")
    if (rec or {}).get("missing_rule") not in MISSING_RULES:
        errs.append(f"missing_rule must be one of {list(MISSING_RULES)} (no other missing-data rule is approved)")
    if str((rec or {}).get("approved_by_role") or "").lower().startswith(("claude", "simulated")):
        errs.append("an aggregation procedure is approved by the research team, never by the assistant or a simulation")
    if errs:
        raise ParticipantRatingError("; ".join(errs))
    return dict(rec)


def _get(view, key, version=None):
    try:
        return view.get(key, version)
    except Exception:  # noqa: BLE001
        return None


def all_records(view) -> list:
    """Every imported record (all imports, in order), as imported."""
    out = []
    n = 0
    try:
        n = view.latest_version(RATINGS_KEY) or 0
    except Exception:  # noqa: BLE001
        n = 0
    for v in range(1, n + 1):
        doc = _get(view, RATINGS_KEY, v) or {}
        for r in doc.get("records") or []:
            out.append(dict(r, import_id=doc.get("import_id"), import_version=v))
    return out


def aggregate_cells(records: list, approval: dict | None, active_ids: list) -> dict:
    """{(rid, dim): {'state', 'value', 'n', 'ratings', 'missing'}}. A later import's rating for the same participant x
    cell replaces the earlier one (the earlier stays in the record). state: participant (one rater) | aggregated |
    missing | incomplete (some raters missing, rule block) | aggregation_not_approved."""
    latest = {}
    for r in records:
        latest[(r.get("participant_id"), r.get("requirement_id"), r.get("dimension"))] = r
    cells = {}
    for (pid, rid, dim), r in latest.items():
        cells.setdefault((rid, dim), []).append(r)
    out = {}
    for rid in active_ids:
        for dim in scoring.SOC_DIMS:
            rs = cells.get((rid, dim), [])
            vals = [r["rating"] for r in rs if r.get("rating") is not None]
            miss = [r["participant_id"] for r in rs if r.get("rating") is None]
            cell = {"n": len(vals), "ratings": sorted(vals), "missing": sorted(miss), "value": None}
            if not vals:
                cell["state"] = "missing"
            elif miss:
                cell["state"] = "incomplete"  # rule block: a cell with a missing rater is not aggregated
            elif len(vals) == 1:
                cell.update(state="participant", value=vals[0])
            elif approval is None:
                cell["state"] = "aggregation_not_approved"
            else:
                cell.update(state="aggregated", value=_apply(approval["procedure"], vals))
            out[(rid, dim)] = cell
    return out


def _apply(procedure: str, vals: list):
    """Exact arithmetic; the result is a value on the 1-7 scale that (x-1)/6 normalises like any rating."""
    xs = sorted(Fraction(v) for v in vals)
    if procedure == "median":
        n = len(xs)
        mid = xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2
        return float(mid)
    if procedure == "arithmetic_mean":
        return float(sum(xs) / len(xs))
    raise ParticipantRatingError(f"procedure {procedure!r} is not implemented")


def cells_for_view(view, active_ids: list) -> dict:
    return aggregate_cells(all_records(view), _get(view, AGGREGATION_KEY), active_ids)


def g3_findings(view, active_ids: list) -> list:
    """(code, severity, subject, message, waivable) for an explicitly FORMAL run. Never waivable."""
    out = []
    cells = cells_for_view(view, active_ids)
    for (rid, dim), c in sorted(cells.items()):
        if c["state"] in ("missing", "incomplete"):
            out.append(("SOC_PARTICIPANT_RATING_MISSING", "blocked", f"{rid}:{dim}",
                        f"{rid}.{dim}: no usable participant rating ({c['state']}; raters {c['n']}, missing "
                        f"{c['missing'] or '-'}). FORMAL mode: ratings come from study participants; a missing rating is "
                        "never imputed (approved missing-data rule: block)", False))
        elif c["state"] == "aggregation_not_approved":
            out.append(("SOC_AGGREGATION_NOT_APPROVED", "blocked", f"{rid}:{dim}",
                        f"{rid}.{dim}: {c['n']} participant ratings but no approved aggregation procedure "
                        f"(human/G3/soc_aggregation_approval); the engine never picks one", False))
    return out


def overlay_assessments(assessments: list, active_ids: list, cells: dict) -> list:
    """FORMAL: the participant values replace the AI candidates for the calculation (the candidates stay stored as
    reference). A cell without a usable participant value is missing - the candidate is NOT used in its place."""
    by = {a.get("requirement_id"): a for a in assessments or []}
    out = []
    for rid in active_ids:
        base = dict(by.get(rid) or {"requirement_id": rid})
        ratings = {d: cells.get((rid, d), {}).get("value") for d in scoring.SOC_DIMS}
        base["ratings"] = ratings
        base["status"] = "proposed" if all(v is not None for v in ratings.values()) else "abstain"
        base["rating_source"] = "participant"
        out.append(base)
    return out


def formal_gaps(view, info: dict | None) -> str | None:
    """A one-line formal-eligibility reason, or None."""
    from . import evaluation_mode as em
    cfg = (info or {}).get("config") or {}
    if not em.participant_ratings_required(cfg):
        return ("FORMAL 資格需要受測者 SOC 評分（v0.10.9-dev）；本 Run 建立時未宣告 evaluation_mode FORMAL，"
                "SOC 來自 AI 候選或人工覆核，不是受測者評分")
    from .views import current_approval
    ap2 = current_approval(view, "G2")
    excl = set(((_get(view, "workflow/exclusions") or {}).get("G3")) or [])
    active = [x for x in (ap2 or {}).get("active_requirement_ids") or [] if x not in excl]
    cells = cells_for_view(view, active)
    bad = [k for k, c in cells.items() if c["value"] is None]
    if bad:
        return f"{len(bad)} 格缺少可用的受測者 SOC 評分（缺值不補，依核准規則阻擋）"
    return None
