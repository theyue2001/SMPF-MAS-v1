"""SOC-PROTO v0.3-candidate: candidate rating ladder (pure functions, no I/O).

STATUS: CANDIDATE. Conditionally approved by the researcher for PILOT USE ONLY (round 40, A1 and A2);
not validated, not frozen, not applied to any live case, D3 not authorized. Refinements R1 to R3 below
change the v0.2 text and need the researcher's confirmation before they are used in a pilot run.

The functions map declared or coded design characteristics to the candidate level that the ladder allows.
They never look at missing evidence, importance (k_i), QFD values, relation strengths or weights, and they
never return 1 or 7 (reserved: the SOP says they need case-evidence review). ``None`` means the cell must be
abstained; it is never converted into a low level.

Changes from v0.2 (each is a candidate refinement, listed in protocol_v0.3_candidate.json):
  R1  meaningfulness: a partial (P) or conflicting (X) link has NO mechanical level (v0.2 mapped P to 3 and
      X to 2). It must be resolved by a researcher record into R or E on a named component, or abstained.
  R2  manageability: the resource item (e) means ACCESS (data, function or help the user can reach). State
      cues, explanations and announcements are comprehensibility items in the SOP's own examples and are
      not credited a second time as resources.
  R3  a level-2 (documented absence) needs an N-gate: specific, non-hypothesis core text and every item
      checked; otherwise the cell is abstained ("absence_not_documented").
"""

RESERVED = (1, 7)
C_MAIN = ("a", "b", "c", "f")        # a state visible, b reason/source, c advance notice, f clarity of presented content
C_ITEMS = ("a", "b", "c", "f", "e")  # e = standing bound (weak predictability)
M_TYPES = ("a", "b", "c", "d")       # a choice, b adjustment, c refusal/stop, d recovery (user-operable)
M_ITEMS = ("a", "b", "c", "d", "e", "A")  # e = access resource (R2), A = system-automatic recovery
FULL_CHECK = {"comprehensibility": frozenset(C_ITEMS), "manageability": frozenset(M_ITEMS)}
TIER_CAP = {"S": 6, "L": 4, "C": 4}
LINKS = ("R", "E", "P", "M", "X")    # realizes / enables-supports / partial / mismatch / affirmative conflict
RESOLVABLE = ("R", "E")              # a resolved partial or conflicting link must become R or E on a named component
BASIS_FOR_LEVEL = {2: "N", 3: "T", 4: "T", 5: "T", 6: "U"}


def absence_documented(a):
    """N-gate (R3): the DR's non-hypothesis core text is specific and every item of the dimension was checked."""
    return bool(a.get("core_specific")) and bool(a.get("checked_all"))


def comprehensibility_level(a):
    """Return (level or None, reason). Attributes (all explicit in non-hypothesis core text):
    main: distinct explicit requirements providing a/b/c/f; e: standing bound; central: one of the DR's own
    explicit requirements *is* the characteristic; verified: a verification clause targets it; open_dep: an
    open design decision determines its content; hyp_only: the only candidate characteristic lives inside a
    labelled provisional design assumption; u_ids: non-duplicated user-evidence IDs on the construct;
    core_specific / checked_all: the N-gate inputs."""
    if a.get("hyp_only"):
        return None, "hypothesis_only"
    if a.get("abstain_reason"):
        return None, a["abstain_reason"]
    main = set(a.get("main") or [])
    if not main:
        if a.get("e"):
            return 3, "bound_only"
        if not absence_documented(a):
            return None, "absence_not_documented"
        return 2, "none"
    if not (a.get("central") and a.get("verified")):
        return 4, "explicit_not_central_or_unverified"
    if len(main) >= 2 and a.get("u_ids") and not a.get("open_dep"):
        return 6, "central_verified_multi_requirement_with_user_evidence"
    return 5, "central_verified"


def manageability_level(a):
    """Attributes: types: user-operable mechanism types a-d explicit in core text; auto_d: system-automatic
    recovery with no user action; e: ACCESS resource (R2); narrow: one-shot toggle or binary choice without
    parameter or scope selection; verified; open_dep; hyp_only; u_ids; core_specific / checked_all."""
    if a.get("hyp_only"):
        return None, "hypothesis_only"
    if a.get("abstain_reason"):
        return None, a["abstain_reason"]
    types = set(a.get("types") or [])
    if not types:
        if a.get("auto_d"):
            return 4, "system_automatic_recovery_only"
        if a.get("e"):
            return 3, "access_resource_only"
        if not absence_documented(a):
            return None, "absence_not_documented"
        return 2, "none"
    if a.get("narrow") or not a.get("verified"):
        return 4, "narrow_or_unverified"
    if len(types) >= 2 and a.get("u_ids") and not a.get("open_dep"):
        return 6, "multi_mechanism_with_user_evidence"
    return 5, "single_mechanism_verified"


def meaningfulness_level(a):
    """Attributes: tier: S (goal evidence in the DR's own list), L (only via a linked UR), C (same context
    only) or None; link: the EFFECTIVE link class: R realizes, E enables or supports, P partial, M object
    mismatch, X affirmative conflict. A P or X link reaches this function only unresolved; a researcher
    record that resolves it replaces the link by R or E before the call (see check_v03.attrs_from_coding).
    verified; open_dep; adjudicated (a researcher ruling exists for this cell)."""
    tier, link = a.get("tier"), a.get("link")
    if tier in (None, "none") or link in (None, "M"):
        return None, "no_goal_evidence_or_object_mismatch"
    if link == "P":
        return None, "partial_link_needs_resolution"
    if link == "X":
        return None, "conflict_needs_resolution"
    if tier == "C" and not a.get("adjudicated"):
        return None, "context_only_needs_adjudication"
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


def expected_basis(dim, lv):
    """Basis a rater must declare for a rated cell: N only for 2, T for 3 to 5, U for 6 (C and M); U for meaningfulness."""
    if dim == "meaningfulness":
        return "U"
    return BASIS_FOR_LEVEL.get(lv)
