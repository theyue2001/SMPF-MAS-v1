"""SOC-PROTO v0.3.1-candidate: candidate rating ladder (pure functions, no I/O).

STATUS: CANDIDATE. Provisional interpretation for ONE isolated D3-B pilot (researcher round 42). Not validated, not
frozen, not applied to any live case. The v0.3 package (pilot/soc_proto_v0.3_candidate/) is not modified; this file is a
separate copy with the two changes below.

Changes from v0.3 (researcher round 42, provisional decisions R2 = option B, R3.3 = audit recommendation only):
  R2-B  manageability item e (resource). v0.3: access only. v0.3.1: access, OR information / instructions / status /
        guidance that the user needs to carry out or decide a task named in the linked UR or evidence, when a four-part
        function test can be recorded (efunc=instruction|decision). The ladder levels do not change: e alone is still
        level 3 at most, and e never raises a level when an a-d mechanism or automatic recovery exists. What changes is
        what a rater may declare as e=1 and the tag field efunc, which the checker (check_v031.py) enforces.
  R3.3  the N-gate. v0.3: level 2 needs specific non-hypothesis core text AND every item listed as checked. v0.3.1: level 2
        needs the specific non-hypothesis core text (R3.1 documented design characteristic, R3.2 H1 and vague text); listing
        the checked items is an audit recommendation (a warning in the checker), not a condition of the ladder.

Everything else is identical to v0.3 (R1: a partial P or conflicting X meaningfulness link has no mechanical level; levels
1 and 7 are never returned; ``None`` means abstain and is never converted into a low level).
"""

RESERVED = (1, 7)
C_MAIN = ("a", "b", "c", "f")        # a state visible, b reason/source, c advance notice, f clarity of presented content
C_ITEMS = ("a", "b", "c", "f", "e")  # e = standing bound (weak predictability)
M_TYPES = ("a", "b", "c", "d")       # a choice, b adjustment, c refusal/stop, d recovery (user-operable)
M_ITEMS = ("a", "b", "c", "d", "e", "A")  # e = resource (R2-B), A = system-automatic recovery
FULL_CHECK = {"comprehensibility": frozenset(C_ITEMS), "manageability": frozenset(M_ITEMS)}  # audit list only (R3.3)
EFUNC = ("access", "instruction", "decision")   # R2-B: the function that makes e a resource
EFUNC_INFORMATIONAL = ("instruction", "decision")  # the two that need the four-part record (UR task, DR clause, reach, distinct)
TIER_CAP = {"S": 6, "L": 4, "C": 4}
LINKS = ("R", "E", "P", "M", "X")    # realizes / enables-supports / partial / mismatch / affirmative conflict
RESOLVABLE = ("R", "E")              # a resolved partial or conflicting link must become R or E on a named component
BASIS_FOR_LEVEL = {2: "N", 3: "T", 4: "T", 5: "T", 6: "U"}


def absence_documented(a):
    """N-gate (R3.1 + R3.2): the DR's non-hypothesis core text is specific. The checklist (R3.3) is audit only."""
    return bool(a.get("core_specific"))


def checklist_complete(a):
    """R3.3 audit recommendation: every item of the dimension was listed as checked. Never used by the ladder."""
    return bool(a.get("checked_all"))


def comprehensibility_level(a):
    """Return (level or None, reason). Attributes (all explicit in non-hypothesis core text):
    main: distinct explicit requirements providing a/b/c/f; e: standing bound; central: one of the DR's own
    explicit requirements *is* the characteristic; verified: a verification clause targets it; open_dep: an
    open design decision determines its content; hyp_only: the only candidate characteristic lives inside a
    labelled provisional design assumption; u_ids: non-duplicated user-evidence IDs on the construct;
    core_specific: the N-gate input (checked_all is audit only)."""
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
    recovery with no user action; e: resource (access, or information that passes the R2-B function test; the
    function itself is recorded in the tag field efunc and enforced by the checker); narrow: one-shot toggle or
    binary choice without parameter or scope selection; verified; open_dep; hyp_only; u_ids; core_specific."""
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
    record that resolves it replaces the link by R or E before the call (see check_v031.attrs_from_coding).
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
