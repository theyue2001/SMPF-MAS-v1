"""Engine 0.42.0: rule QFD1 - how stage 2 treats uncertainty, zero ratings, negative effects, design assumptions and the
DR limit (researcher's confirmed common method rules of 2026-12-16, DEVELOPMENT, opt-in; config key `r3_qfd_rule: "QFD1"`).
One rule for condition A and condition B1 alike: same packet text (prompts/rules_r3_qfd1.md), same program check.

  1. ROOF. A roof pair the agent could not judge (status needs_review / abstain, no correlation symbol) is a recorded
     uncertainty, not a question for a person; a blank cell is never given a symbol. (ROOF_NEEDS_REVIEW -> info.)
     High / mandatory conflicts keep their own existing handling (R3_CONFLICT_*, adjudication): untouched.
  2. RELATION MATRIX. 9 / 3 / 1 / 0 are all legitimate; a zero rating never asks a person (RELATION_ZERO_REVIEW -> info). A
     negative effect (NEGATIVE_IMPACT_REVIEW) is a risk record: info for a DR without a mandatory review tag.
  3. DESIGN ASSUMPTIONS. A reasonable design assumption with a translation basis is allowed; an unverified general technical
     assumption (DR_TECHNICAL_ASSUMPTION_UNVERIFIED) is marked and recorded: info for a DR without a mandatory review tag.
     Describing an assumption as verified stays a `return` (R3_ASSUMPTION_UNMIRRORED, DR_TECHNICAL_ASSUMPTION_INVALID).
  4. DR LIMIT. Over `max_dr` valid, distinct DRs the agent selects at most `max_dr` itself (evidence support, translation
     reasonableness, coverage, independence) and records each left-out DR as a `NOT_CARRIED_DR` line in `uncertainties`
     (content, Evidence IDs, reason); no forced merge, no SOC value or score used. The hard count cap itself is unchanged.

Everything a person must decide for safety / privacy / accessibility / regulatory reasons is untouched: a DR with a mandatory
review tag keeps NEGATIVE_IMPACT_REVIEW and DR_TECHNICAL_ASSUMPTION_UNVERIFIED as they were, R3_TAGGED_ASSUMPTION_CONFIRM,
the category-4 block, harm tags, evidence-support and non-waivable issues are never reclassified here. The downgrade works by
code only, never on text, and keeps the issue in the report (severity info, same code, same id).

No formula, scale, weight, budget, check item, threshold, gate or role is added or changed. A config without the key behaves
exactly as engine 0.41.0.
"""
from __future__ import annotations

CONFIG_KEY = "r3_qfd_rule"
RULE_ID = "QFD1"
ALWAYS_INFO = ("ROOF_NEEDS_REVIEW", "RELATION_ZERO_REVIEW")
INFO_WITHOUT_TAG = ("NEGATIVE_IMPACT_REVIEW", "DR_TECHNICAL_ASSUMPTION_UNVERIFIED")
NOTE = "[QFD1: recorded for the researcher's record; not a question for a person]"
NOT_CARRIED_PREFIX = "NOT_CARRIED_DR"


def enabled(config: dict | None) -> bool:
    return (config or {}).get(CONFIG_KEY) == RULE_ID


def enabled_tag(config: dict | None) -> bool:
    return enabled(config)


def tagged_drs(env: dict | None) -> set:
    """DRs that carry a mandatory safety / privacy / accessibility / regulatory review tag in the stage-2 output."""
    return {str(t.get("requirement_id")) for t in (env or {}).get("mandatory_review_tags") or []
            if isinstance(t, dict) and t.get("requirement_id")}


def subject_dr(subject: str) -> str:
    return str(subject).split("|", 1)[0]


def apply(issues: list, env: dict | None, config: dict | None) -> list:
    """Downgrade, in place, the open issues QFD1 turns into records. Returns the list of (issue_id, code, subject) it changed
    (descriptive, for the gate summary and the replay)."""
    if not enabled(config):
        return []
    tags = tagged_drs(env)
    changed = []
    for i in issues:
        if i.get("resolution") != "open" or i.get("severity") == "info":
            continue
        code = i.get("code")
        if code in ALWAYS_INFO or (code in INFO_WITHOUT_TAG and subject_dr(i.get("subject")) not in tags):
            i["severity"] = "info"
            i["resolution"] = "informational"
            i["waivable"] = False
            i["message"] = f"{NOTE} {i.get('message')}"
            changed.append((i.get("issue_id"), code, i.get("subject")))
    return changed


def not_carried(env: dict | None) -> list:
    """The `NOT_CARRIED_DR | title | Evidence IDs | reason` lines of a stage-2 output (descriptive; no check, no score)."""
    return [u for u in (env or {}).get("uncertainties") or [] if isinstance(u, str) and u.lstrip().startswith(NOT_CARRIED_PREFIX)]
