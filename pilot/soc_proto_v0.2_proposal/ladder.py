"""SOC-PROTO v0.2 PROPOSAL: candidate rating ladder (pure functions, no I/O).

STATUS: PROPOSAL, NOT APPROVED, NOT VALIDATED. It is not applied to any live
case. Every rule here that is not already in the SOP is a proposed new
operational rule that needs researcher approval.

The functions map *declared or coded design characteristics* to the candidate
level that the proposed ladder allows. They never look at missing evidence,
importance (k_i), QFD values or weights, and they never return 1 or 7 (both
are reserved: the SOP says they need case-evidence review). ``None`` means the
cell must be abstained; it is never converted into a low level.
"""

RESERVED = (1, 7)
C_MAIN = ("a", "b", "c", "f")  # a state visible, b reason/source, c advance notice, f clarity of presented content
M_TYPES = ("a", "b", "c", "d")  # a choice, b adjustment, c refusal/stop, d recovery (user-operable)
TIER_CAP = {"S": 6, "L": 4, "C": 4}
LINKS = ("R", "E", "P", "M", "X")  # realizes / enables-supports / partial / mismatch / affirmative conflict


def comprehensibility_level(a):
    """Return (level or None, reason). Attributes (all explicit in non-hypothesis core text):
    main: distinct explicit requirements providing a/b/c/f; e: standing bound (stated limit, window,
    scope or schedule the system must honour); central: one of the DR's own explicit requirements *is*
    the characteristic; verified: a verification clause targets it; open_dep: an open design decision
    determines its content; hyp_only: the only candidate characteristic lives inside a labelled
    provisional design assumption; u_ids: non-duplicated user-evidence IDs on the construct."""
    if a.get("hyp_only"):
        return None, "hypothesis_only"
    if a.get("abstain_reason"):
        return None, a["abstain_reason"]
    main = set(a.get("main") or [])
    if not main:
        return (3, "bound_only") if a.get("e") else (2, "none")
    if not (a.get("central") and a.get("verified")):
        return 4, "explicit_not_central_or_unverified"
    if len(main) >= 2 and a.get("u_ids") and not a.get("open_dep"):
        return 6, "central_verified_multi_requirement_with_user_evidence"
    return 5, "central_verified"


def manageability_level(a):
    """Attributes: types: user-operable mechanism types a-d explicit in core text; auto_d: system-automatic
    recovery with no user action; e: information or access resource; narrow: one-shot toggle or binary
    choice without parameter or scope selection; verified; open_dep; hyp_only; u_ids."""
    if a.get("hyp_only"):
        return None, "hypothesis_only"
    if a.get("abstain_reason"):
        return None, a["abstain_reason"]
    types = set(a.get("types") or [])
    if not types:
        if a.get("auto_d"):
            return 4, "system_automatic_recovery_only"
        if a.get("e"):
            return 3, "resource_only"
        return 2, "none"
    if a.get("narrow") or not a.get("verified"):
        return 4, "narrow_or_unverified"
    if len(types) >= 2 and a.get("u_ids") and not a.get("open_dep"):
        return 6, "multi_mechanism_with_user_evidence"
    return 5, "single_mechanism_verified"


def meaningfulness_level(a):
    """Attributes: tier: S (goal evidence in the DR's own list), L (only via a linked UR), C (same context
    only) or None; link: R realizes the stated goal/value, E enables or supports it, P partial (part of the
    statement), M object mismatch, X affirmative conflict; verified; open_dep; adjudicated (a documented
    researcher ruling exists for this cell)."""
    tier, link = a.get("tier"), a.get("link")
    if tier in (None, "none") or link in (None, "M"):
        return None, "no_goal_evidence_or_object_mismatch"
    if tier == "C" and not a.get("adjudicated"):
        return None, "context_only_needs_adjudication"
    if link == "X":
        return (2, "affirmative_conflict") if a.get("adjudicated") else (None, "conflict_needs_adjudication")
    if link == "P":
        return (3, "partial_link") if a.get("adjudicated") else (None, "partial_link_needs_adjudication")
    if link == "E":
        level = 4
    elif link == "R":
        level = 6 if (a.get("verified") and not a.get("open_dep")) else 5
    else:
        return None, "unknown_link"
    return min(level, TIER_CAP[tier]), "linked_goal_evidence" if tier != "S" else "own_goal_evidence"


LEVEL_FN = {"comprehensibility": comprehensibility_level, "manageability": manageability_level,
            "meaningfulness": meaningfulness_level}


def level(dim, attrs):
    return LEVEL_FN[dim](attrs)
