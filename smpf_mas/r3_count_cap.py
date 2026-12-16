"""Engine 0.34.0 / 0.35.0: the shared question-list cap (researcher's instruction of 2026-12-15, DEVELOPMENT; opt-in).

Config key `count_cap: {"max_ur": 10, "max_dr": 20}`. Absent = no cap (every earlier run is unchanged). The cap is a
shared resource limit counted by program, never by an agent, for condition A and B1 alike:

  * before the Step-5 list (the URs that go to the raters) at most `max_ur` active URs,
  * before the Step-10 list (the DRs that go to the raters) at most `max_dr` active DRs.

An active item is one that is not excluded (an excluded item stays in the record but is not counted). Over the cap
the stage output is first revised (condition A: its own self-revision, same 4 / 4 / 6 / 10 budget; B1: its own
return path), merging only same-meaning items and trading off with evidence; every merge or trade-off keeps its reason
and Evidence IDs through the existing R02 / R03 checks (no new check item). If the output is still over the cap, or the
trade-off lost a core need (stage 1) or a required safety assumption (stage 2), the run stops BEFORE the list is
exported. The export functions of Step 5 and Step 10 (shared by A and B1) refuse an over-cap list, so no list that
exceeds the cap can reach the raters.

Engine 0.35.0 (researcher's instruction of 2026-12-15, "common generation rule"): the cap is told to the agents as a HARD
limit at the FIRST generation (packet tag `+CAP1`, `inputs.count_cap`, `handbook_v0108.ur_limit`), so that the initial
version is already within it; a revision merges, edits or replaces existing items. Nothing else changes: no new check
item, formula or threshold beyond the two cap codes above.
"""
from __future__ import annotations

from .consensus import ConsensusError

CONFIG_KEY = "count_cap"
CODE_EXCEEDED = "R3_COUNT_CAP_EXCEEDED"
CODE_LOST = "R3_COUNT_CAP_ESSENTIAL_LOST"
CODES = (CODE_EXCEEDED, CODE_LOST)
STOP_REASON = "count_cap_exceeded"
STEP_KEY = {1: "max_ur", 2: "max_dr", 5: "max_ur", 10: "max_dr"}
STAGE_KEY = {"stage1": "stage1/needs", "stage2": "stage2/requirements"}
LABEL = {"max_ur": "UR（使用者需求）", "max_dr": "DR（設計要求）"}


class CountCapExceeded(ConsensusError):
    """An export (Step 5 / Step 10) was refused because the list is over the shared cap."""


def caps(config: dict | None) -> dict:
    raw = (config or {}).get(CONFIG_KEY)
    if not isinstance(raw, dict):
        return {}
    return {k: int(v) for k, v in raw.items() if k in ("max_ur", "max_dr") and isinstance(v, int)
            and not isinstance(v, bool) and v > 0}


def cap_of(config: dict | None, which: str):
    return caps(config).get(which)


def configured(config: dict | None) -> bool:
    return bool(caps(config))


def guard_export(config: dict | None, step: int, n_items: int) -> None:
    """The program check at the two export points (Step 5: URs, Step 10: DRs); a no-op without the config key."""
    which = STEP_KEY[step]
    cap = cap_of(config, which)
    if cap is not None and n_items > cap:
        raise CountCapExceeded(f"{LABEL[which]} count {n_items} is over the shared cap {cap}; the Step-{step} list is "
                               "not exported (merge same-meaning items or trade off with evidence first)")


def exceeded_issue(stage: str, n: int, config: dict | None) -> dict | None:
    which = "max_ur" if stage == "stage1" else "max_dr"
    cap = cap_of(config, which)
    if cap is None or n <= cap:
        return None
    key = STAGE_KEY[stage]
    from . import r3_need_rule
    if stage == "stage1" and r3_need_rule.enabled(config):  # engine 0.41.0 (COV1): the agent selects; no forced merge
        return {"code": CODE_EXCEEDED, "severity": "return", "subject": key, "evidence_ids": [],
                "message": (f"{LABEL[which]} count is {n}; the cap shared by condition A and B1 is {cap} per case. Select "
                            f"at most {cap} valid, distinct needs yourself by evidence clarity, research relevance, "
                            "coverage and independence. Keep every other valid need as a candidate (`not_carried`) with "
                            "its full text, Evidence IDs and reason; do not merge different needs only to meet the cap")}
    from . import r3_qfd_rule
    if stage == "stage2" and r3_qfd_rule.enabled(config):  # engine 0.42.0 (QFD1): the agent selects; no forced merge
        return {"code": CODE_EXCEEDED, "severity": "return", "subject": key, "evidence_ids": [],
                "message": (f"{LABEL[which]} count is {n}; the cap shared by condition A and B1 is {cap} per case. Select "
                            f"at most {cap} valid, distinct design requirements yourself by evidence support, "
                            "reasonableness of the translation from the user needs, coverage and independence. Record "
                            "every other valid DR as a `NOT_CARRIED_DR | title | Evidence IDs | reason` line in "
                            "`uncertainties`; do not merge different design requirements only to meet the cap, and "
                            "never select away a required safety requirement")}
    return {"code": CODE_EXCEEDED, "severity": "return", "subject": key, "evidence_ids": [],
            "message": (f"{LABEL[which]} count is {n}; the cap shared by condition A and B1 is {cap} per case. Reduce it "
                        "without losing a core need" + (" or a required safety assumption" if stage == "stage2" else "")
                        + ": merge only items with the same meaning (keep every source's Evidence IDs and name each "
                        "sub-aspect), or trade an item off with evidence (record the reason and the Evidence IDs of "
                        "what leaves). Do not drop a core need; if the cap cannot be met without that, say so")}


def _core_ids(env1: dict | None) -> set:
    from . import r3_audit
    return {u for u, c in r3_audit.core_map(env1).items() if c is not False}


def lost_essentials(stage: str, base: dict | None, env: dict | None, config: dict | None = None) -> list:
    """What an over-cap reduction lost: stage 1 - a core (or core-undetermined) UR of the base version whose evidence is
    no longer cited by any core active UR of the new version; stage 2 - a harm assumption of the base version that
    no DR of the new version carries. Program-computed from the stored outputs."""
    if not isinstance(base, dict) or not isinstance(env, dict):
        return []
    from . import r3_need_rule
    if stage == "stage1" and r3_need_rule.enabled(config):
        return []  # engine 0.41.0 (COV1): no core need exists; the agent selects, the rest stays a candidate record
    if stage == "stage1":
        def active(e):
            return [n for n in e.get("needs") or [] if isinstance(n, dict) and n.get("status") != "abstain"]
        core_now = _core_ids(env)
        carried = {e for n in active(env) if n.get("need_id") in core_now for e in n.get("evidence_ids") or []}
        lost = []
        for n in active(base):
            if n.get("need_id") not in _core_ids(base):
                continue
            ev = set(n.get("evidence_ids") or [])
            if n.get("need_id") in {m.get("need_id") for m in active(env)} and n.get("need_id") in core_now:
                continue
            if not ev or not ev <= carried:
                lost.append(n.get("need_id"))
        return sorted(x for x in lost if x)
    from . import r3_gov

    def harm(e):
        return {a.get("assumption_id") for d in r3_gov.details_of(e).values() for a in r3_gov.assumptions_of(d)
                if a.get("harm_if_wrong")}
    return sorted(x for x in harm(base) - {a.get("assumption_id") for d in r3_gov.details_of(env).values()
                                           for a in r3_gov.assumptions_of(d)} if x)


def lost_issue(stage: str, lost: list) -> dict:
    key = STAGE_KEY[stage]
    what = "core-need URs" if stage == "stage1" else "harm assumptions (required safety)"
    return {"code": CODE_LOST, "severity": "return", "subject": key, "evidence_ids": [],
            "message": f"the reduction to the cap lost {what}: {', '.join(lost)}. A trade-off may not drop a core need "
                       "or a required safety assumption; restore them (merge them into another item instead)"}


def hard_issues(stage: str, env: dict, n_active: int, base: dict | None, config: dict | None) -> list:
    """The cap issues of A's shared validation of one stage output (empty without the config key)."""
    if not configured(config):
        return []
    out = []
    ex = exceeded_issue(stage, n_active, config)
    if ex:
        out.append(ex)
    which = "max_ur" if stage == "stage1" else "max_dr"
    cap = cap_of(config, which)
    if cap is not None and base is not None:
        n_base = len([n for n in (base.get("needs") if stage == "stage1" else base.get("requirements")) or []
                      if isinstance(n, dict) and n.get("status") != "abstain"])
        if n_base > cap:  # a cap-driven reduction happened (or is under way): the essentials must have survived
            lost = lost_essentials(stage, base, env, config)
            if lost:
                out.append(lost_issue(stage, lost))
    for i in out:
        i["issue_key"] = f"{stage}:{i['code']}:{i['subject']}"
        i["source"] = "shared_validation"
    return out


def packet_input(config: dict | None) -> dict | None:
    c = caps(config)
    if not c:
        return None
    from . import r3_need_rule, r3_qfd_rule
    if r3_qfd_rule.enabled(config):  # engine 0.42.0 (QFD1): stage-2 selection over the DR limit
        out = _packet_input_base(c, config)
        out["rule"] = out["rule"].replace(
            "Stage 2: generate the FIRST version within the limit, merge only same-meaning DRs, and keep a required "
            "safety requirement.",
            "Stage 2: generate the FIRST version within the limit; when more valid, distinct DRs exist, select at most "
            "the DR limit yourself by evidence support, reasonableness of the translation, coverage and independence, "
            "and record every other valid DR as a `NOT_CARRIED_DR | title | Evidence IDs | reason` line in "
            "`uncertainties`; never merge different DRs only to meet the limit, and keep a required safety requirement.")
        return out
    return _packet_input_base(c, config)


def _packet_input_base(c: dict, config: dict | None) -> dict:
    from . import r3_need_rule
    if r3_need_rule.enabled(config):  # engine 0.41.0 (COV1)
        return dict(c, rule="HARD LIMIT shared by condition A and B1, counted by program over the active (not excluded) "
                            "items. Stage 1: select at most the UR limit yourself from the valid, distinct needs by "
                            "evidence clarity, research relevance, coverage and independence; keep every other valid need "
                            "in `candidate_needs` (`not_carried`) with its full text, Evidence IDs and reason; never "
                            "merge different needs only to meet the limit. Stage 2: generate the FIRST version within "
                            "the limit, merge only same-meaning DRs, and keep a required safety requirement. When you "
                            "revise, change, merge or replace the items you already have; never add items beyond the "
                            "limit. Keep every original Evidence ID.")
    return dict(c, rule="HARD LIMIT shared by condition A and B1, counted by program over the active (not excluded) "
                        "items. Generate the FIRST version within it: choose, merge and de-duplicate from the original "
                        "user research evidence and the case design goal yourself. When you revise, change, merge or "
                        "replace the items you already have; never add items beyond the limit. The formal output may "
                        "never exceed it. Keep every original Evidence ID, and record each merge and each item not "
                        "carried (with its reason and Evidence IDs) in the existing candidate / sub-aspect records. "
                        "Never drop a core need or a required safety requirement to meet the limit.")


def enabled_tag(config: dict | None) -> bool:
    """Engine 0.35.0: the packets of a run with a `count_cap` carry the rule tag `+CAP1` (agent rule section
    prompts/rules_r3_cap1.md); every other run keeps its packets byte for byte."""
    return configured(config)


def keys_have_cap_issue(keys) -> bool:
    """True when one of the open issue keys ("stage:CODE:subject") of a stored round is a cap issue."""
    return any(str(k).split(":")[1:2] and str(k).split(":")[1] in CODES for k in keys or [])
