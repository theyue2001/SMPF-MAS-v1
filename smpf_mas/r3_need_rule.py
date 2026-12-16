"""Engine 0.41.0: rule COV1 - requirement coverage check instead of a core-need judgement; the agent selects at most
`max_ur` needs (researcher's confirmed common method rules of 2026-12-16, DEVELOPMENT, opt-in; config key
`r3_need_rule: "COV1"`). One rule for condition A and condition B1 alike (same packets, same program checks).

What it replaces (R06 core status, R06-CORE-*, the UR-cap trade-off that looked for a lost core need):

  1. NO CORE-NEED JUDGEMENT. No UR is judged core / non-core / undetermined. `ur_details[].core_need` leaves the agent
     contract, the program no longer emits R3_CORE_NEED_MISSING / R3_CORE_UNDETERMINED, the registered core-need
     criteria are not applied or sent, the stage-1 `lost essential` check of the count cap is off. Every UR is read as
     "not core" by the stage-2 coverage rules, so a UR with no or an uncertain DR response is the existing
     R3_COVERAGE_GAP (return, a documented gap) and a documented partial coverage is the existing info record; the
     person-escalation that only existed for a core UR (R3_COVERAGE_CORE_PARTIAL from the cross-version check) becomes a
     return to the agent. The independent safety / privacy / accessibility blocks are untouched.
  2. REQUIREMENT COVERAGE CHECK (the same existing records, no new field, check item, score or threshold): a need is kept
     when (a) its original evidence supports it (R01-R03, the independent QC), (b) it is inside the case's research goal
     and scope (price wishes stay `out_of_scope` candidates; the QC's scope findings stay), (c) no other structured need
     already covers it (dedup / merge findings). A valid need not covered by a formal UR stays a candidate in
     `candidate_needs` with its full text, Evidence IDs and reason.
  3. SELECTION OVER THE CAP. With more than `max_ur` valid, distinct needs the agent itself chooses at most `max_ur`
     by evidence clarity, research relevance, coverage and independence; the others stay candidates (disposition
     `not_carried`, reason). No forced merge of different needs, no fixed quota per layer of the two-layer
     classification, no scoring formula, no tie rule. Importance stays with the later user ratings. A candidate left
     out is a recorded decision, not a question: CANDIDATE_NOT_CARRIED is an info record and never asks a person. The
     hard UR cap itself (R3_COUNT_CAP_EXCEEDED: no list over `max_ur` reaches the raters) is unchanged.

Nothing here touches a formula, a scale, a weight, a budget, a gate, a role or a mandatory safety control. A config
without the key behaves exactly as engine 0.40.0.
"""
from __future__ import annotations

CONFIG_KEY = "r3_need_rule"
RULE_ID = "COV1"


def enabled(config: dict | None) -> bool:
    return (config or {}).get(CONFIG_KEY) == RULE_ID


def enabled_tag(config: dict | None) -> bool:
    """The packets of a COV1 config carry the rule tag `+COV1` (agent rule section prompts/rules_r3_cov1.md); every other
    config keeps its packets byte for byte."""
    return enabled(config)


def core_override(config: dict | None) -> dict:
    """Parameter overrides of r3_audit.params(): no core status blocks or asks a person."""
    if not enabled(config):
        return {}
    return {"core_undetermined_blocks": False, "core_partial_requires_person": False,
            "core_by_registered_criteria": False}
