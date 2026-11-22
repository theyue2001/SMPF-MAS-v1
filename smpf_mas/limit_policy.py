"""G1 UR-count policy (engine 0.7.0, RD-ULC-TIER-20261118; handbook v0.10.7 runs only). Pure functions.

Two policies, chosen per run and recorded in every G1 report:

  strict_20                 UR <= 20 passes the count check; anything above is a blocking, non-waivable issue
                            (UR_LIMIT_EXCEEDED). The v0.10.7 handbook rule as first implemented. Always used by a
                            formal-evaluation run until the researcher ratifies and freezes a rule.
  UR-LIMIT-TIER-TRIAL-0.1   DEVELOPMENT-TRIAL CANDIDATE (researcher's proposal, 2026-11-18):
                              UR <= 20     normal (15-20 is the recommended band; advisory only, never a gate)
                              UR 21-25     UR_LIMIT_REVIEW_REQUIRED: only the researcher's per-UR review
                                           (limit_review.py: E evidence, S independence / why it cannot be merged,
                                           C classification, R research scope, Q quality) lets G1 pass; never `accept`
                              UR >= 26     UR_LIMIT_EXCEEDED stays blocking: re-check integration and research scope
                              DR <= 25     unchanged
                            Used by default for runs that are NOT a formal evaluation (config.formal_evaluation absent).
                            Neither 20 nor 25 is calibrated; the rule is a trial candidate until the researcher ratifies
                            and freezes one rule for all formal cases (docs/UR_LIMIT_CALIBRATION_PROTOCOL_DRAFT_20261118.md).

Under both policies the engine never merges, deletes or re-scores anything.
"""
from __future__ import annotations

from . import rules_v0107

STRICT = "strict_20"
TIER_TRIAL = "UR-LIMIT-TIER-TRIAL-0.1"
NO_LIMIT = "UR-NO-LIMIT-v0.10.8"   # engine 0.10.0, RD-V0108-20261121: handbook v0.10.8 removes the UR count limit
POLICY_IDS = (STRICT, TIER_TRIAL, NO_LIMIT)
DECISION_ID = "RD-ULC-TIER-20261118"

POLICIES = {
    STRICT: {"policy_id": STRICT, "status": "handbook_v0.10.7", "review_from": None, "review_to": None,
             "blocked_from": rules_v0107.UR_LIMIT + 1, "recommended_band": None},
    TIER_TRIAL: {"policy_id": TIER_TRIAL, "status": "development_trial_candidate",
                 "recommended_band": [15, rules_v0107.UR_LIMIT], "review_from": rules_v0107.UR_LIMIT + 1,
                 "review_to": 25, "blocked_from": 26, "decision_id": DECISION_ID},
    NO_LIMIT: {"policy_id": NO_LIMIT, "status": "handbook_v0.10.8", "recommended_band": None, "review_from": None,
               "review_to": None, "blocked_from": None, "decision_id": "RD-V0108-20261121"},
}


class PolicyError(ValueError):
    pass


def policy_id(config: dict | None) -> str | None:
    """The UR-count policy of a run, or None for a run that is not under handbook v0.10.7."""
    config = config or {}
    if not rules_v0107.is_v0107(config):
        return None
    if config.get("handbook_rules") == "v0.10.8":
        return NO_LIMIT
    chosen = config.get("ur_limit_policy")
    if chosen is None:
        return STRICT if config.get("formal_evaluation") else TIER_TRIAL
    return chosen


def check_config(config: dict) -> None:
    """Called when a run is created: refuse a combination that would let a trial rule into a formal evaluation."""
    chosen = config.get("ur_limit_policy")
    if chosen is None:
        return
    if chosen not in POLICY_IDS:
        raise PolicyError(f"ur_limit_policy must be one of {list(POLICY_IDS)}")
    if not rules_v0107.is_v0107(config):
        raise PolicyError("ur_limit_policy applies to handbook v0.10.7 runs only")
    if config.get("handbook_rules") == "v0.10.8":
        if chosen != NO_LIMIT:
            raise PolicyError(f"handbook v0.10.8 has no UR count limit: ur_limit_policy must be {NO_LIMIT} or absent "
                              "(RD-V0108-20261121)")
        return
    if chosen == NO_LIMIT:
        raise PolicyError(f"{NO_LIMIT} belongs to handbook v0.10.8 runs only")
    if config.get("formal_evaluation") and chosen != STRICT:
        raise PolicyError(f"a formal-evaluation run must use {STRICT}: {TIER_TRIAL} is a development-trial candidate "
                          "until the researcher ratifies and freezes a rule (RD-ULC-TIER-20261118)")


def tier(pid: str | None, n_active: int) -> str:
    """'none' (no policy), 'within', 'review' (needs the researcher's per-UR review) or 'blocked'."""
    if pid is None:
        return "none"
    p = POLICIES[pid]
    if p["blocked_from"] is None:  # v0.10.8: no count limit
        return "within"
    if n_active < p["blocked_from"] and (p["review_from"] is None or n_active < p["review_from"]):
        return "within"
    if p["review_from"] is not None and p["review_from"] <= n_active <= p["review_to"]:
        return "review"
    return "blocked"


def describe(pid: str | None, n_active: int) -> dict | None:
    """What every G1 report of a v0.10.7 run records about the count rule that was applied."""
    if pid is None:
        return None
    p = POLICIES[pid]
    return {"policy_id": pid, "status": p["status"], "n_active": n_active, "tier": tier(pid, n_active),
            "ur_limit": None if pid == NO_LIMIT else rules_v0107.UR_LIMIT, "review_to": p["review_to"], "blocked_from": p["blocked_from"],
            "recommended_band": p["recommended_band"], "dr_limit": None if pid == NO_LIMIT else rules_v0107.DR_LIMIT,
            "decision_id": p.get("decision_id")}


def max_reviewable(pid: str | None) -> int | None:
    return POLICIES[pid]["review_to"] if pid else None
