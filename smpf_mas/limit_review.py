"""Over-limit review standard for the UR limit (engine 0.6.2 / 0.7.0, RD-ULC-20261118, RD-ULC-TIER-20261118).

Pure functions, no I/O, no agent. A researcher's per-UR review that lets G1 continue when the number of formal URs
exceeds 20: in a pilot sandbox (any count), or under the development-trial tier policy (21-25 URs, limit_policy.py).
A formal-evaluation run (strict_20) refuses it. It never removes or merges a UR and never changes a limit. It only
checks that the review is complete and consistent with the recorded evidence; whether each criterion really holds
is the researcher's judgement.

Criteria, every active UR:
  E evidence completeness  - original evidence cited and known; support type confirmed (inference needs the
                             researcher's confirmation); duplicate / missing positions closed; known gaps recorded
  S semantic independence  - names the nearest UR, says in which of purpose / context / outcome it differs, cites
                             evidence, and states what a merge would lose
  C classification         - classification confirmed after all review decisions
  R research scope         - states why the UR belongs to this case's research scope (0.7.0, RD-ULC-TIER-20261118)
  Q requirement quality    - atomic; a user need (not a design solution or project constraint); conflicts decided
Set level: every nearest-neighbour pair has a reason; the downstream-impact estimate is attached.
"""
from __future__ import annotations

from . import rules_v0107
from .schema import validate_named

SCHEMA = "smpf-limit-review/1"
LIMIT_CODE = "UR_LIMIT_EXCEEDED"
COUNT_CODES = (LIMIT_CODE, "UR_LIMIT_REVIEW_REQUIRED", "UR_LIMIT_PILOT_REVIEW_STALE")  # the count issues themselves
REVIEW_KEY = "human/G1/limit_review"
DIFF_DIMENSIONS = ("purpose", "context", "outcome")
SUPPORT_TYPES = rules_v0107.SUPPORT_TYPES
IMPACT_ITEMS = ("full_vs_scenarios", "leave_one_out", "threshold_scan", "soc_evidence_chain")
MIN_TEXT = 10  # characters of a reason; 'different' alone is not a reason
CRITERIA = ("E", "S", "C", "R", "Q")


def _txt(x) -> str:
    return x.strip() if isinstance(x, str) else ""


def _ids(x) -> list:
    return [i for i in x if isinstance(i, str) and i.strip()] if isinstance(x, list) else []


def _reason_ok(x) -> bool:
    t = _txt(x)
    return len("".join(t.split())) >= MIN_TEXT


def template(active_needs: list, ur_details: list | None = None) -> dict:
    """An empty review for the researcher to fill in (every judgement left blank/false; nothing pre-filled as 'pass')."""
    det = {d.get("need_id"): d for d in ur_details or [] if isinstance(d, dict)}
    return {
        "schema": SCHEMA, "decision_id": "", "reviewer_id": "", "reviewer_role": "researcher",
        "prerequisites": {"other_g1_issues_closed": False},
        "needs": [{
            "need_id": n["need_id"],
            "E": {"result": "", "original_evidence_ids": [], "support_type_confirmed": (det.get(n["need_id"]) or {}).get("support_type", ""),
                  "researcher_confirmed_inference": False, "duplicate_or_missing_positions_closed": False, "known_gaps": []},
            "S": {"result": "", "nearest_need_id": "", "differs_in": [], "evidence_ids": [], "loss_if_merged": ""},
            "C": {"result": "", "classification_confirmed": False, "note": ""},
            "R": {"result": "", "scope_basis": ""},
            "Q": {"result": "", "atomic": False, "is_user_need_not_solution_or_constraint": False, "conflicts_resolved": False},
        } for n in active_needs],
        "pairs": [], "downstream_impact": {"max_relation_cells": 0, "k_review_items": 0, "g2_coverage_records": 0,
                                           "sensitivity_items": []}}


def validate(review, *, active_needs: list, ur_details: list, usable_evidence_ids, other_open_issues: list,
             reviewer_role: str, limit: int = rules_v0107.UR_LIMIT, dr_limit: int = rules_v0107.DR_LIMIT,
             max_count: int | None = None) -> list:
    """All reasons the review is not acceptable (empty list = acceptable). `max_count`: the highest UR count a
    review may cover (25 under the tier policy); above it the count stays a blocking issue."""
    errs: list = []
    if not isinstance(review, dict):
        return ["limit_review must be an object"]
    if review.get("schema") != SCHEMA:
        errs.append(f"schema must be {SCHEMA}")
    n_active = len(active_needs)
    if n_active <= limit:
        errs.append(f"{n_active} active URs do not exceed the limit {limit}; there is nothing to review")
    if max_count is not None and n_active > max_count:
        errs.append(f"{n_active} active URs exceed {max_count}: no review can cover this; re-check the integration "
                    "and the research scope (the count stays blocking)")
    for k in ("decision_id", "reviewer_id"):
        if not _txt(review.get(k)):
            errs.append(f"{k} is required (the exception must be traceable to a recorded researcher decision)")
    if reviewer_role != "researcher" or review.get("reviewer_role") != "researcher":
        errs.append("only a researcher may approve an over-limit review (reviewer_role must be 'researcher' in both the "
                    "decision and the review)")
    blocking = sorted({i.get("code") for i in other_open_issues
                       if i.get("code") not in COUNT_CODES and i.get("severity") != "info" and i.get("resolution", "open") == "open"})
    if blocking:
        errs.append(f"prerequisite not met: other G1 issues are still open ({blocking}); close them by their own "
                    "decisions first (the count review does not replace them)")
    if (review.get("prerequisites") or {}).get("other_g1_issues_closed") is not True:
        errs.append("prerequisites.other_g1_issues_closed must be true")

    by_id = {n["need_id"]: n for n in active_needs}
    det = {d.get("need_id"): d for d in ur_details or [] if isinstance(d, dict)}
    usable = set(usable_evidence_ids)
    items = review.get("needs")
    entries: dict = {}
    if not isinstance(items, list):
        errs.append("needs must be a list with one entry per active UR")
        items = []
    for it in items:
        nid = it.get("need_id") if isinstance(it, dict) else None
        if nid in entries:
            errs.append(f"{nid}: reviewed twice")
        elif nid not in by_id:
            errs.append(f"{nid}: not an active UR")
        else:
            entries[nid] = it
    missing = [n for n in by_id if n not in entries]
    if missing:
        errs.append(f"no review entry for {missing}: every active UR needs E, S, C and Q results")

    nearest_pairs = set()
    for nid, it in entries.items():
        need, d = by_id[nid], det.get(nid) or {}
        own = set(_ids(need.get("evidence_ids")))
        for c in CRITERIA:
            if not isinstance(it.get(c), dict):
                errs.append(f"{nid}: criterion {c} is missing")
            elif it[c].get("result") != "pass":
                errs.append(f"{nid}: criterion {c} result must be 'pass' to continue (got {it[c].get('result')!r}); a UR that "
                            "does not pass is decided by its own G1 decision (revise / merge / exclude), not by this review")
        e = it.get("E") if isinstance(it.get("E"), dict) else {}
        cited = _ids(e.get("original_evidence_ids"))
        if not cited:
            errs.append(f"{nid}: E needs at least one original evidence id")
        bad = [x for x in cited if x not in own]
        if bad:
            errs.append(f"{nid}: E cites {bad}, which are not evidence of this UR")
        unusable = [x for x in cited if x in own and x not in usable]
        if unusable:
            errs.append(f"{nid}: E cites evidence that is not usable for analysis (not authorised or excluded): {unusable}")
        st = e.get("support_type_confirmed")
        if st not in SUPPORT_TYPES:
            errs.append(f"{nid}: E.support_type_confirmed must be one of {list(SUPPORT_TYPES)}")
        elif d.get("support_type") and st != d.get("support_type"):
            errs.append(f"{nid}: E.support_type_confirmed ({st}) differs from the recorded support_type "
                        f"({d.get('support_type')}); correct the record through a G1 decision first")
        elif st != "direct" and e.get("researcher_confirmed_inference") is not True:
            errs.append(f"{nid}: support type is {st}; the researcher must confirm it (E.researcher_confirmed_inference)")
        if e.get("duplicate_or_missing_positions_closed") is not True:
            errs.append(f"{nid}: E.duplicate_or_missing_positions_closed must be true (duplicate / lost evidence positions closed)")
        if not isinstance(e.get("known_gaps"), list):
            errs.append(f"{nid}: E.known_gaps must be a list (empty when there are none)")
        s = it.get("S") if isinstance(it.get("S"), dict) else {}
        near = s.get("nearest_need_id")
        if near not in by_id or near == nid:
            errs.append(f"{nid}: S.nearest_need_id must name another active UR")
        else:
            nearest_pairs.add(tuple(sorted((nid, near))))
            allowed_ev = own | set(_ids(by_id[near].get("evidence_ids")))
            sev = _ids(s.get("evidence_ids"))
            if not sev:
                errs.append(f"{nid}: S must cite evidence ids that show the difference from {near}")
            elif [x for x in sev if x not in allowed_ev]:
                errs.append(f"{nid}: S cites evidence outside {nid} and {near}: {[x for x in sev if x not in allowed_ev]}")
        diff = s.get("differs_in")
        if not isinstance(diff, list) or not diff or [x for x in diff if x not in DIFF_DIMENSIONS]:
            errs.append(f"{nid}: S.differs_in must list at least one of {list(DIFF_DIMENSIONS)}")
        if not _reason_ok(s.get("loss_if_merged")):
            errs.append(f"{nid}: S.loss_if_merged must say what a merge with {near} would lose (a real reason, "
                        f"at least {MIN_TEXT} characters)")
        c = it.get("C") if isinstance(it.get("C"), dict) else {}
        if c.get("classification_confirmed") is not True:
            errs.append(f"{nid}: C.classification_confirmed must be true (alternative classes / classification doubts decided)")
        r = it.get("R") if isinstance(it.get("R"), dict) else {}
        if not _reason_ok(r.get("scope_basis")):
            errs.append(f"{nid}: R.scope_basis must state why this UR belongs to the case's research scope "
                        f"(at least {MIN_TEXT} characters)")
        q = it.get("Q") if isinstance(it.get("Q"), dict) else {}
        for k in ("atomic", "is_user_need_not_solution_or_constraint", "conflicts_resolved"):
            if q.get(k) is not True:
                errs.append(f"{nid}: Q.{k} must be true")

    pairs = review.get("pairs")
    covered = set()
    if not isinstance(pairs, list):
        errs.append("pairs must be a list (a reason for every nearest-neighbour pair that is kept apart)")
        pairs = []
    for p in pairs:
        a, b = (p.get("a"), p.get("b")) if isinstance(p, dict) else (None, None)
        if a not in by_id or b not in by_id or a == b:
            errs.append(f"pair {a}/{b}: both must be distinct active URs")
        elif not _reason_ok(p.get("reason")):
            errs.append(f"pair {a}/{b}: a reason is required (at least {MIN_TEXT} characters)")
        else:
            covered.add(tuple(sorted((a, b))))
    lacking = sorted(nearest_pairs - covered)
    if lacking:
        errs.append(f"pairs lacks a reason for {['/'.join(p) for p in lacking]}: every nearest-neighbour pair named in S needs one")

    imp = review.get("downstream_impact")
    if not isinstance(imp, dict):
        errs.append("downstream_impact is required")
    else:
        cells = imp.get("max_relation_cells")
        if not isinstance(cells, int) or isinstance(cells, bool) or not (n_active <= cells <= n_active * dr_limit):
            errs.append(f"downstream_impact.max_relation_cells must be an integer between {n_active} and {n_active * dr_limit} "
                        f"({n_active} URs x at most {dr_limit} DRs)")
        for k in ("k_review_items", "g2_coverage_records"):
            if imp.get(k) != n_active:
                errs.append(f"downstream_impact.{k} must be {n_active} (one per active UR under v0.10.7)")
        si = imp.get("sensitivity_items")
        if not isinstance(si, list) or not si or [x for x in si if x not in IMPACT_ITEMS]:
            errs.append(f"downstream_impact.sensitivity_items must be a non-empty subset of {list(IMPACT_ITEMS)}")
    return errs


def record(review: dict, *, active_needs: list, needs_ref: dict, decided_at: str, request_id: str,
           policy: dict | None = None) -> dict:
    """The stored form of an accepted review (call only after validate() returned no errors).
    `policy` (limit_policy.describe) is given for a tier-policy review; a sandbox review is pilot-only."""
    ids = sorted(n["need_id"] for n in active_needs)
    rec = dict(review, schema=SCHEMA, active_need_ids=ids, active_count=len(ids), limit=rules_v0107.UR_LIMIT,
               needs_ref=dict(needs_ref), request_id=request_id, decided_at=decided_at,
               pilot_only=policy is None, not_g1_approval=policy is None, policy=policy)
    errs = validate_named("limit_review", rec)
    if errs:
        raise ValueError(f"limit review record invalid: {errs}")
    return rec


def matches_current(rec, active_ids, needs_ref: dict | None) -> bool:
    """A stored review counts only for the exact UR set and stage-1 version it was written for."""
    if not isinstance(rec, dict) or rec.get("schema") != SCHEMA:
        return False
    if sorted(rec.get("active_need_ids") or []) != sorted(active_ids):
        return False
    ref = rec.get("needs_ref") or {}
    return bool(needs_ref) and ref.get("key") == needs_ref.get("key") and ref.get("version") == needs_ref.get("version")
