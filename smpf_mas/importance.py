"""G2 UR importance (k_i, 1–5): evidence-bound AI candidates, source labels and review rules.

Engine supplement RD-G2IMP-20261113 (researcher instruction: the QFD translator makes the first
importance assessment at G2; the research team no longer pre-scores URs). Nothing here changes the
approved formulas: the fixed calculator still receives plain integers 1–5.

What is fixed here (structural, no calibration needed):
  * a candidate is an integer 1–5, cites existing authorised evidence of that UR, carries a
    rationale and is always labelled `ai_estimate`;
  * a UR with a recorded user/protocol rating keeps that rating; an AI candidate for it is ignored;
  * a candidate that is invalid, `needs_review` or `abstain` is never turned into a score;
  * a valid candidate becomes k_i only through (a) a person's acceptance (default policy
    `all_candidates`), (b) the researcher-approved policy `flagged_only` (needs a recorded decision
    id in the run config), or (c) condition A, which has no in-run reviewer by design.

What is NOT fixed (candidate only, see docs/G2_IMPORTANCE_AI_CANDIDATE_20261113.md): the rubric
anchors below, evidence-count thresholds and the human-review trigger rules. They are passed to the
agent as guidance labelled unratified; the engine enforces none of their numbers.
"""
from __future__ import annotations

RUBRIC_VERSION = "UR-IMPORTANCE-RUBRIC-CANDIDATE-0.1"
POLICIES = ("all_candidates", "flagged_only")
DEFAULT_POLICY = "all_candidates"

# Candidate anchors. NOT ratified by the researcher; never presented as a validated rule.
RUBRIC = {
    "version": RUBRIC_VERSION,
    "ratified": False,
    "status_note": "candidate guidance for the researcher to confirm; unvalidated; no numeric threshold is calibrated",
    "scale": "integer 1–5; 5 = most important to the user; never 0 (an unrated UR is abstained, not scored)",
    "basis": ["how explicitly the users state the importance or priority of this need",
              "how strongly the problem affects the user's main task or goal",
              "how consistently the evidence repeats (across participants, contexts or sources)"],
    "anchors": {
        "5": "users explicitly call it essential/critical, or its absence blocks the main task or causes a serious "
             "negative outcome; the evidence repeats across participants or contexts",
        "4": "users clearly say it is important, or its absence repeatedly disrupts the main task; "
             "supported by more than one evidence item",
        "3": "clearly stated and relevant but with moderate impact, or supported by a single context or source",
        "2": "mentioned as a nice-to-have, minor annoyance or occasional issue",
        "1": "mentioned in passing with no sign that it affects the user's task or goal",
    },
    "abstain_when": ["the evidence does not show how much this need matters to the user",
                     "the only evidence is praise or satisfaction with how current products perform, with no statement of what happens when the need is not met",
                     "the evidence for this UR conflicts about its importance",
                     "only researcher inference (no user-side evidence) supports the UR"],
    "do_not": ["infer importance from the UR's category or experience level",
               "treat an unrated UR as 0", "invent evidence, quotes or participant statements",
               "overwrite or reinterpret a user-supplied rating"],
}

# provenance values written to importance records by this module
PROV_ACCEPTED = "ai_candidate_accepted"
PROV_AUTO = "ai_candidate_auto_passed"
PROV_UNREVIEWED = "ai_candidate_unreviewed"
# pilot-sandbox only (condition A, DEVELOPMENT): the agent's own candidate score taken unchanged as a labelled SIMULATED fill
PROV_SIM_FILL = "ai_candidate_simulated_fill"
REVIEW_SIM_FILL = "simulated_fill_sandbox"
# pilot-sandbox only (condition A, DEVELOPMENT), researcher chat authorisation 2026-11-30: for a UR with NO usable AI candidate
# (abstained / invalid / absent) a score from a seeded generator; carries no evidence and is never an AI candidate
PROV_SIM_RANDOM = "random_simulated_fill"
SCORE_SOURCE_SIM_RANDOM = "simulated_random"
AI_PROVENANCES = (PROV_ACCEPTED, PROV_AUTO, PROV_UNREVIEWED, PROV_SIM_FILL)
USER_PROVENANCES = ("existing_rating", "approved_protocol", "synthetic_fixture")


def score_source_of(rec: dict) -> str:
    """user_original | ai_estimate | human_reviewed — derived when the record does not carry it."""
    if rec.get("score_source"):
        return rec["score_source"]
    prov = rec.get("provenance")
    if prov in USER_PROVENANCES:
        return "user_original"
    if prov in AI_PROVENANCES:
        return "ai_estimate"
    return "human_reviewed"


def is_valid_score(x) -> bool:
    return type(x) is int and 1 <= x <= 5


def proposals_by_need(payload: dict | None) -> tuple[dict, list[str]]:
    """(first proposal per UR, duplicate UR ids). A payload of None means no proposals were produced."""
    out, dup = {}, []
    for p in (payload or {}).get("proposals", []):
        nid = p.get("need_id")
        if nid in out:
            dup.append(nid)
        else:
            out[nid] = p
    return out, dup


def proposal_problems(p: dict, need: dict | None, usable_ids: set, v0108: bool = False) -> list[str]:
    """Deterministic checks of one proposal. Problems mean the proposal cannot become a score.
    v0108 (handbook v0.10.8, RD-V0108-20261121): the candidate must also name the consequence of the unmet need
    (functional / operational / psychological support); frequency alone never carries k."""
    probs = []
    status, score = p.get("status"), p.get("candidate_score")
    if p.get("score_source") != "ai_estimate":
        probs.append("score_source must be 'ai_estimate' (an AI candidate never passes as a user rating)")
    if status not in ("proposed", "needs_review", "abstain"):
        probs.append(f"status {status!r} is not proposed / needs_review / abstain")
    if status == "abstain":
        if score is not None:
            probs.append("an abstained proposal must not carry a score")
    elif score is None:
        if status == "proposed":
            probs.append("a proposed candidate needs a 1–5 integer score")
    elif not is_valid_score(score):
        probs.append(f"candidate_score {score!r} is not an integer 1–5")
    ids = p.get("evidence_ids") or []
    unknown = [e for e in ids if e not in usable_ids]
    if unknown:
        probs.append(f"cites evidence that is not authorised/available: {unknown}")
    if score is not None or status == "proposed":
        if not ids:
            probs.append("a scored candidate must cite at least one evidence id")
        elif not unknown and need is not None and not (set(ids) & set(need.get("evidence_ids") or [])):
            probs.append("none of the cited evidence supports this UR (its own evidence_ids)")
        if not (p.get("rationale") or "").strip():
            probs.append("a scored candidate needs a rationale")
    if v0108:
        from .rules_v0108 import importance_problems
        probs += importance_problems(p)
    return probs


def assess(payload: dict | None, need_ids: list, needs: dict, usable_ids: set, user_rated: set,
           v0108: bool = False) -> dict:
    """State of every UR that has no user/protocol rating.

    state: valid (proposed, checks pass) | flagged (needs_review, score usable) | abstain |
           invalid (checks failed) | absent (no proposal for it).
    `payload is None` = the stage produced no proposals at all (a legacy output): every unrated UR is `absent`
    and `legacy` is True."""
    by_need, dup = proposals_by_need(payload)
    per = {}
    for nid in need_ids:
        if nid in user_rated:
            continue
        p = by_need.get(nid)
        if p is None:
            per[nid] = {"state": "absent", "problems": [], "proposal": None}
            continue
        probs = proposal_problems(p, needs.get(nid), usable_ids, v0108)
        if probs:
            state = "invalid"
        elif p["status"] == "abstain":
            state = "abstain"
        elif p["status"] == "needs_review":
            state = "flagged" if is_valid_score(p.get("candidate_score")) else "abstain"
        else:
            state = "valid"
        per[nid] = {"state": state, "problems": probs, "proposal": p}
    known = set(need_ids)
    return {"legacy": payload is None, "per_need": per, "duplicate_need_ids": sorted(set(dup)),
            "unknown_need_ids": sorted(n for n in by_need if n not in known),
            "ignored_user_rated": sorted(n for n in by_need if n in user_rated)}


def rubric_version_of(payload: dict | None) -> str:
    """Rubric the candidates were made with (0.6.0: v0.10.7 runs use the handbook's k anchors)."""
    return (payload or {}).get("rubric_version") or RUBRIC_VERSION


def record_from_proposal(p: dict, provenance: str, proposal_ref: dict | None, review_status: str,
                         rater_role: str | None = None, rated_at: str | None = None,
                         rubric_version: str | None = None) -> dict:
    rv = rubric_version or RUBRIC_VERSION
    return {"need_id": p["need_id"], "score": p["candidate_score"],
            "source_or_protocol": f"AI candidate ({rv}; unratified rubric)",
            "provenance": provenance, "score_source": "ai_estimate", "review_status": review_status,
            "rater_role": rater_role, "rated_at": rated_at,
            "evidence_ids": list(p.get("evidence_ids") or []), "rationale": p.get("rationale"),
            "proposal_ref": proposal_ref, "rubric_version": rv}


def qualified_ai_records(payload: dict | None, proposal_ref: dict | None, need_ids: list, needs: dict,
                         usable_ids: set, user_rated: set, mode: str, v0108: bool = False) -> list[dict]:
    """AI candidates that may become k_i WITHOUT a person in the loop.

    mode "human" (condition B, policy all_candidates) -> none (a person must accept each one)
         "auto"  (condition B, policy flagged_only + recorded decision id) -> state `valid` only
         "single_llm" (condition A: no in-run reviewer) -> state `valid` only, labelled unreviewed
    `flagged`, `abstain`, `invalid` and `absent` are never returned."""
    if mode == "human":
        return []
    prov, review = ((PROV_AUTO, "auto_passed_by_policy") if mode == "auto"
                    else (PROV_UNREVIEWED, "unreviewed_single_llm"))
    res = assess(payload, need_ids, needs, usable_ids, user_rated, v0108)
    return [record_from_proposal(v["proposal"], prov, proposal_ref, review, rubric_version=rubric_version_of(payload))
            for nid, v in res["per_need"].items() if v["state"] == "valid"]


def review_mode(config: dict, condition_id: str) -> str:
    if condition_id == "A":
        return "single_llm"
    if config.get("importance_human_review_policy", DEFAULT_POLICY) == "flagged_only" \
            and config.get("importance_policy_decision_id"):
        return "auto"
    return "human"


def policy_problem(config: dict) -> str | None:
    """flagged_only without a recorded researcher decision is refused (same pattern as SOC OD-3)."""
    pol = config.get("importance_human_review_policy", DEFAULT_POLICY)
    if pol not in POLICIES:
        return f"importance_human_review_policy {pol!r} is not one of {POLICIES}"
    if pol == "flagged_only" and not config.get("importance_policy_decision_id"):
        return ("flagged_only importance review needs a recorded researcher decision id "
                "(importance_policy_decision_id); the review-trigger rule is not yet ratified")
    return None
