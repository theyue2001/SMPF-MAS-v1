"""Where every SOC number of a DR comes from (engine 0.10.0, handbook v0.10.8, RD-V0108-20261121). Read-only.

Per DR x dimension one state, so that the workbook, the PDF and the gates never show a candidate, an abstention or a
simulation as an approved score:

    abstain                 no rating (null): the DR stays SOC-unassessed; never 0, never 4
    candidate               the SOC evaluator's proposal, not (yet) covered by a G3 approval
    approved_candidate      the candidate as covered by the current G3 approval
    human_reviewed          a person's rating (P1 SOC rating review) with evidence or a stated system-level judgment
    simulated               a SIMULATED value (DEVELOPMENT mode only); never a research or design result
    participant             (engine 0.11.0, declared FORMAL run) a study participant's rating, or the approved
                            aggregate of several; the AI candidate is reference only
    participant_missing     (declared FORMAL run) no usable participant rating: missing, never imputed
"""
from __future__ import annotations

from . import rules_v0108, scoring, soc_review
from .views import current_approval

STATES = ("abstain", "candidate", "approved_candidate", "human_reviewed", "simulated", "participant",
          "participant_missing", "user_consensus", "independent_mean")
STATE_ZH = {"abstain": "棄權（未評估）", "candidate": "候選（未核准）", "approved_candidate": "候選（G3 已核准）",
            "human_reviewed": "人工評分", "simulated": "模擬值 SIMULATED（非研究結果）",
            "participant": "受測者評分（FORMAL）", "participant_missing": "缺受測者評分（不補值）",
            "user_consensus": "使用者共識（R09）", "independent_mean": "參與者獨立評分的算術平均（非共識）"}
SOURCE_ZH = {"abstain": "無", "candidate": "AI 候選", "approved_candidate": "AI 候選（G3 已核准）", "human_reviewed": "研究者人工評分",
             "simulated": "SIMULATED（模擬）", "participant": "受測者 PARTICIPANT", "participant_missing": "缺受測者評分",
             "user_consensus": "使用者共識（R09）", "independent_mean": "參與者獨立評分平均（非共識）"}


def cells(view, soc_env: dict | None, soc_ref: dict | None, active, approved: bool) -> dict:
    reviews = soc_review.reviews_for(view, soc_ref) if soc_ref else {}
    by_id = {a.get("requirement_id"): a for a in (soc_env or {}).get("assessments") or [] if isinstance(a, dict)}
    out = {}
    for rid in active:
        a = by_id.get(rid) or {}
        row = {}
        for d in scoring.SOC_DIMS:
            hit = reviews.get((rid, d))
            if hit is not None:
                rec = hit[0]
                st = "simulated" if rules_v0108.is_simulated_record(rec) else "human_reviewed"
                row[d] = {"state": st, "value": rec.get("rating"), "evidence_ids": list(rec.get("evidence_ids") or []),
                          "basis": rec.get("basis") or ("simulated" if st == "simulated" else None)}
                continue
            val = (a.get("ratings") or {}).get(d)
            if val is None:
                row[d] = {"state": "abstain", "value": None, "evidence_ids": [], "basis": None}
            else:
                row[d] = {"state": "approved_candidate" if approved else "candidate", "value": val,
                          "evidence_ids": list(a.get("evidence_ids") or []), "basis": None}
        out[rid] = row
    return out


def for_view(view, participant: bool = False) -> dict:
    """SOC provenance of the run's current SOC basis: the G3-approved version when there is one, else the latest
    proposal (shown as candidates). Returns {"basis", "soc_ref", "cells", "simulated", "counts"}.
    participant (engine 0.11.0, declared FORMAL run): the participant values are the scoring source."""
    ap3 = current_approval(view, "G3")
    ap2 = current_approval(view, "G2")
    if ap3:
        ref, approved = ap3["soc_ref"], True
    else:
        v = view.latest_version("stage3/soc")
        ref, approved = ({"key": "stage3/soc", "version": v} if v else None), False
    env = view.get(ref["key"], ref["version"]) if ref else None
    excl = set(((view.get("workflow/exclusions") or {}).get("G3")) or [])
    active = [x for x in (ap2 or {}).get("active_requirement_ids") or [] if x not in excl]
    c = cells(view, env, ref, active, approved) if env else {}
    if participant:
        from . import participant_ratings
        pc = participant_ratings.cells_for_view(view, active)
        for rid in active:
            row = c.setdefault(rid, {})
            for d in scoring.SOC_DIMS:
                cell = pc.get((rid, d)) or {}
                ref_ai = (row.get(d) or {}).get("value")
                if cell.get("value") is not None:
                    row[d] = {"state": "participant", "value": cell["value"], "evidence_ids": [], "basis": "participant",
                              "raters": cell.get("n"), "ai_candidate_reference": ref_ai}
                else:
                    row[d] = {"state": "participant_missing", "value": None, "evidence_ids": [], "basis": None,
                              "raters": cell.get("n"), "participant_state": cell.get("state"),
                              "ai_candidate_reference": ref_ai}
    sim = sorted((rid, d) for rid, row in c.items() for d, x in row.items() if x["state"] == "simulated")
    counts = {s: sum(1 for row in c.values() for x in row.values() if x["state"] == s) for s in STATES}
    return {"basis": "approved" if approved else ("proposal" if env else None), "soc_ref": ref, "cells": c,
            "simulated": sim, "counts": counts}


def r3_relabel(view, prov: dict, is_r3: bool) -> dict:
    """Engine 0.19.0 (R3 B7), export layer only: in an R3 run every SOC value is the users' consensus (R09), imported
    and confirmed by the researcher; the run's own provenance calls the approved stage-3 values candidates. Relabel each
    assessed cell `user_consensus`, or `simulated` when it came from a SIMULATED_USER_CONSENSUS import. Condition A has
    no gate approvals, so its cells are taken from its own calculation basis. The run is not changed."""
    if not is_r3:
        return prov
    from . import consensus
    src = {}
    for imp in consensus._imports(view):
        if imp["step"] == 10:
            for r in imp["records"]:
                if r.get("rating_status") in ("confirmed", "approved"):
                    src[(r.get("requirement_id"), r.get("dimension"), consensus.score_of(r))] = imp
    cells = {rid: {d: dict(c) for d, c in row.items()} for rid, row in (prov.get("cells") or {}).items()}
    if not cells:
        env, calc = view.get("stage3/soc") or {}, view.get("stage3/soc_calc") or {}
        act = set(calc.get("active_requirement_ids") or [])
        for a in env.get("assessments") or []:
            if a.get("requirement_id") in act:
                cells[a["requirement_id"]] = {d: {"state": "abstain" if (a.get("ratings") or {}).get(d) is None
                                                  else "candidate", "value": (a.get("ratings") or {}).get(d),
                                                  "evidence_ids": [], "basis": None} for d in scoring.SOC_DIMS}
    for rid, row in cells.items():
        for d, c in row.items():
            if c.get("value") is None:
                continue
            imp = src.get((rid, d, c["value"]))
            if imp is not None:
                mean = bool(imp.get("rating_mode"))  # engine 0.31.0: independent participant mean, never "consensus"
                c.update(state="simulated" if imp.get("contains_simulated") else
                         ("independent_mean" if mean else "user_consensus"),
                         basis="independent_mean" if mean else "user_consensus", source_exchange_id=imp["exchange_id"])
    sim = sorted((rid, d) for rid, row in cells.items() for d, x in row.items() if x["state"] == "simulated")
    counts = {s_: sum(1 for row in cells.values() for x in row.values() if x["state"] == s_) for s_ in STATES}
    return dict(prov, cells=cells, simulated=sim, counts=counts)
