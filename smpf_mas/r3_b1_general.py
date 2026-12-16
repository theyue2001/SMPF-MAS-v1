"""Engine 0.38.0 / 0.39.0: B1 routing of general quality findings (rules B1-GEN1 and B1-GEN2; researcher's instructions of
2026-12-15, DEVELOPMENT, opt-in; config key `r3_b1_general_routing`: "B1-GEN1" or "B1-GEN2").

Before 0.38.0 a semantic-QC finding was always an `escalate` issue, so a B1 gate opened a person's request for every
finding, however general (a compound need, a duplicate meaning, wording, a classification doubt), and for every
candidate left out by the shared UR cap - even while the revision budgets were not used up. B1-GEN1 changes only the
routing of those general findings at G1 / G2 of a B1 run of r3_ruleset v1 / v2 / v3:

  1. GENERAL findings (the semantic-QC findings COMPOUND_NEED, DUPLICATE_MEANING, SOLUTION_AS_NEED,
     VAGUE_REQUIREMENT, CLASSIFICATION_DOUBT and - only where the agent rules forbid its misuse, v3 - OTHER) are
     returned to the domain agent as `return` issues while the EXISTING C-8 budgets (window / concern / gate / run) and
     the S1 / S2 / S3 / T03 checks allow another automatic round (the independent QC re-checks the new version).
  2. When the existing budget logic stops the automatic revision, the general findings still open are CARRIED FORWARD:
     they stay in the gate report as resolution `carried_forward` (an unresolved limitation, judged by the independent
     QC, never accepted by a person, never waived) and the gate continues. They are listed in the run state
     (`gov_carried`), the execution log (`r3_b1_general_carry`) and the report summary.
  3. CANDIDATE_NOT_CARRIED (a candidate left out of the formal URs) is general only while the shared UR cap is
     configured and no cap / core-need blocker is open (R3_COUNT_CAP_EXCEEDED, R3_COUNT_CAP_ESSENTIAL_LOST,
     R3_CORE_UNDETERMINED, R3_CORE_NEED_MISSING): the existing cap check already decides whether an essential need was
     lost. It is carried forward directly (a revision cannot add a UR over the cap).

Everything else is untouched: evidence-fidelity (T2), core (T3), safety / privacy / accessibility (T4), non-waivable
and schema issues, an agent's own needs_review / abstain flags, reported conflicts and EVIDENCE_NEEDS_HUMAN_REVIEW keep
their severity and still open a person's request. No budget, round, check item, threshold, formula, scale, agent role
or gate is added or changed. A config without the key behaves exactly as engine 0.37.0.

Engine 0.39.0 (rule B1-GEN2 = B1-GEN1 + the two items below; researcher's final governance instruction of 2026-12-15,
DEVELOPMENT, opt-in; config value `"B1-GEN2"`). It does not add a budget, a round, a check item or a threshold; it only
stops treating an agent's own uncertainty as a reason to ask a person by itself:

  4. NEEDS-REVIEW FLAGS (`*_NEEDS_REVIEW`, EVIDENCE_NEEDS_HUMAN_REVIEW) are judged by the independent semantic QC on the
     actual content, not by the flag: when the QC completed its full review of the CURRENT output and no major issue is
     open on the same UR / DR / evidence (for an evidence item also: no cap / core-need blocker open at the gate), the
     flag is carried forward (recorded, never accepted by a person). Without a
     completed QC review, or with a related major issue open, the flag keeps its old route (a person decides).
  5. REPORTED CONFLICTS (AGENT_REPORTED_CONFLICT; a medium conflict) go through the existing multi-agent path first (returned
     to the domain agent, re-checked by the independent QC, within the existing budgets). When that path stops, the
     conflict - with the evidence and the positions of each side - is carried forward; a person is not asked to pick a
     side. A conflict the reporting agent itself kinds `evidence_contradiction`, or that shares a UR / DR / evidence with
     an open major issue, stays a person's decision (a major evidence contradiction).

A MAJOR issue is every open, non-info issue that is not itself general (items 1-5): evidence support, evidence
fidelity, core / missing needs, safety / privacy / accessibility, count-cap loss, non-waivable and schema issues. Items
1-5 are classified by code only; nothing is reclassified at run time to avoid a check.
"""
from __future__ import annotations

import re

from .util import now_iso

RULE_ID = "B1-GEN1"
RULE_ID_2 = "B1-GEN2"  # engine 0.39.0: GEN1 + needs-review flags judged by the QC + reported conflicts via the agent path
RULES = (RULE_ID, RULE_ID_2)
CONFIG_KEY = "r3_b1_general_routing"
CARRIED = "carried_forward"
GATES = ("G1", "G2")
GENERAL_REVISABLE = frozenset({"SEMANTIC_QC_COMPOUND_NEED", "SEMANTIC_QC_DUPLICATE_MEANING",
                               "SEMANTIC_QC_SOLUTION_AS_NEED", "SEMANTIC_QC_VAGUE_REQUIREMENT",
                               "SEMANTIC_QC_CLASSIFICATION_DOUBT"})
OTHER_CODE = "SEMANTIC_QC_OTHER"  # general only in a v3 run, whose agent rules forbid OTHER for fidelity / core / safety
CAP_DIRECT = "CANDIDATE_NOT_CARRIED"
CAP_BLOCKERS = frozenset({"R3_COUNT_CAP_EXCEEDED", "R3_COUNT_CAP_ESSENTIAL_LOST", "R3_CORE_UNDETERMINED",
                          "R3_CORE_NEED_MISSING"})
CONFLICT_CODE = "AGENT_REPORTED_CONFLICT"
FLAG_EVIDENCE = "EVIDENCE_NEEDS_HUMAN_REVIEW"
_REF_RX = re.compile(r"\b(?:UR|DR)\d+\b|\bE\d{3,}\b")
BASIS = ("B1-GEN1 / B1-GEN2: a general finding or an agent flag, judged by the independent QC on the content; revised "
         "within the existing budget where that applies, otherwise carried forward as an unresolved limitation - not "
         "accepted by a person")
BASIS_ZH = "B1-GEN1／GEN2：一般品質問題或代理旗標，由獨立品質檢核依內容判定；適用時先在既有預算內修訂，仍未解決則保留為未解決限制接續流程，未經真人接受"


def level(config: dict | None) -> int:
    """0 = off (engine 0.37.0 behaviour), 1 = B1-GEN1, 2 = B1-GEN2."""
    v = (config or {}).get(CONFIG_KEY)
    return 2 if v == RULE_ID_2 else 1 if v == RULE_ID else 0


def enabled(config: dict | None) -> bool:
    from . import r3_gov
    return level(config) > 0 and r3_gov.is_v1(config)


def enabled_tag(config: dict | None) -> bool:
    """Engine 0.39.1: only a B1-GEN2 config gives its packets the rule tag `+GEN2` (agent rule section
    prompts/rules_r3_gen2.md, the terms of an evidence contradiction); every other config keeps its packets byte for byte."""
    return enabled(config) and level(config) >= 2


def is_flag(code: str | None) -> bool:
    return bool(code) and (code.endswith("_NEEDS_REVIEW") or code == FLAG_EVIDENCE)


def is_minor_code(code: str | None) -> bool:
    """Codes B1-GEN1 / B1-GEN2 may route (by code only). Every other open, non-info issue is a major issue."""
    return (code in GENERAL_REVISABLE or code in (OTHER_CODE, CAP_DIRECT, CONFLICT_CODE)
            or is_flag(code) or code == "SEMANTIC_QC_NOT_PERFORMED")


def refs_of(issue: dict) -> set:
    """UR / DR / evidence ids an issue concerns (its subject, its evidence ids and the ids named in its text; the text is
    only scanned for ids, never stored or printed)."""
    out = set(issue.get("evidence_ids") or [])
    out.update(_REF_RX.findall(str(issue.get("subject") or "")))
    out.update(_REF_RX.findall(str(issue.get("message") or "")))
    return out


def conflict_kind(issue: dict) -> str | None:
    """The kind the reporting agent gave the conflict ('[kind] subjects | evidence | description')."""
    m = re.match(r"\s*\[(\w+)\]", str(issue.get("message") or ""))
    return m.group(1) if m else None


def related_major(issue: dict, open_: list) -> list:
    """Open major issues (not the issue itself) that share a UR / DR / evidence id with `issue`."""
    mine = refs_of(issue)
    if not mine:
        return []
    return [i for i in open_ if i is not issue and i.get("resolution") == "open" and i.get("severity") != "info"
            and not is_minor_code(i.get("code")) and mine & refs_of(i)]


def applies(run, gate: str) -> bool:
    return enabled(run.ctx.config) and run.ctx.condition_id == "B1" and gate in GATES


def _cap_on(config: dict | None) -> bool:
    from . import r3_count_cap
    return r3_count_cap.cap_of(config, "max_ur") is not None


def kind(issue: dict, open_: list, config: dict | None, gate: str, judged: bool = False) -> str | None:
    """'revisable' (returned to the domain agent first), 'direct' (carried at once) or None (not general).
    `judged` = the independent semantic QC completed its full review of the current output (needed for a flag)."""
    if issue.get("resolution") != "open" or issue.get("severity") != "escalate" or not issue.get("waivable"):
        return None
    code = issue.get("code")
    if level(config) >= 2 and (code == CONFLICT_CODE or is_flag(code)):
        if related_major(issue, open_):
            return None  # a major issue is open on the same item: a person decides, as before
        if code == FLAG_EVIDENCE and any(i.get("code") in CAP_BLOCKERS and i.get("resolution") == "open" for i in open_):
            return None  # an evidence item the agent could not place, while a core need / cap loss is open: a person decides
        if code == CONFLICT_CODE:
            # the agent's own conflict kind is the one existing signal of a major evidence contradiction
            return None if conflict_kind(issue) == "evidence_contradiction" else "revisable"
        return "direct" if judged else None
    if code in GENERAL_REVISABLE:
        return "revisable"
    if code == OTHER_CODE:
        from . import r3_v3
        return "revisable" if r3_v3.is_v3(config) else None
    if code == CAP_DIRECT and gate == "G1" and _cap_on(config):
        return None if any(i.get("code") in CAP_BLOCKERS and i.get("resolution") == "open" for i in open_) \
            else "direct"
    return None


def decision_of(issues: list) -> str:
    sev = {i["severity"] for i in issues if i["resolution"] == "open"}
    if "return" in sev:
        return "return_to_domain_agent"
    if "blocked" in sev:
        return "blocked"
    if "escalate" in sev:
        return "escalate_to_human"
    if "abstain" in sev:
        return "abstain"
    return "pass"


def qc_judged(qc, gate: str, config: dict | None) -> bool:
    """True when the independent semantic QC completed its full-scope review of the CURRENT stage output."""
    key = qc.SEMANTIC_KEYS.get(gate)
    if not key or not (config or {}).get("semantic_qc"):
        return False
    entry = qc.mem.get_entry(key)
    rec = qc.mem.get(f"gate/{gate}/semantic_qc")
    if entry is None or not rec:
        return False
    ref = qc._review_subject(gate, entry)[0]
    return rec.get("subject_ref") == ref and rec.get("status") == "completed" and bool(qc.qualifies_for_approval(rec))


def _prefix(issue: dict, how: str, lvl: int) -> str:
    rule = RULE_ID_2 if lvl >= 2 else RULE_ID
    if how == "return":
        if issue.get("code") == CONFLICT_CODE:
            return (f"[{rule}: a reported conflict goes through the agent path first - resolve it from the evidence, or "
                    "keep each evidence-supported position side by side in the output; do not drop either]")
        return f"[{rule}: returned to the domain agent within the existing budget]"
    if is_flag(issue.get("code")):
        return (f"[{rule}: the agent's flag was judged by the independent QC on the content - no related major issue; "
                "carried forward as an unresolved limitation, not accepted by a person]")
    return f"[{rule}: carried forward as an unresolved limitation, not accepted by a person]"


def route(run, st: dict, gate: str, report: dict, qc) -> dict:
    """Apply B1-GEN1 / B1-GEN2 to a fresh G1 / G2 report. Returns the (possibly re-decided) report; when anything was
    routed the new report is stored as the next version of gate/<gate>/report (the QC's own report stays as the earlier
    version)."""
    from . import r3_gov_flow
    from .schema import validate_named
    cfg = run.ctx.config
    lvl = level(cfg)
    rule = RULE_ID_2 if lvl >= 2 else RULE_ID
    issues = report["issues"]
    open_ = [i for i in issues if i["resolution"] == "open"]
    judged = qc_judged(qc, gate, cfg) if lvl >= 2 and not any(
        i.get("code") == "SEMANTIC_QC_NOT_PERFORMED" for i in open_) else False
    carried_state = st.setdefault("gov_carried", {}).setdefault(gate, {})
    # a flag already carried (judged by a completed QC review of its content) stays judged while that content is unchanged
    kinds = {i["issue_id"]: kind(i, open_, cfg, gate, judged or i["issue_id"] in carried_state) for i in open_}
    reopened = sorted(iid for iid, k in kinds.items() if not k and iid in carried_state)
    for iid in reopened:  # carried earlier, but a major issue is open on the same item now: a person decides again
        carried_state.pop(iid)
    general = [i for i in open_ if kinds[i["issue_id"]]]
    if not general:
        return report
    sticky = [i for i in general if i["issue_id"] in carried_state]  # carried earlier: stays carried (a person's later decision never reopens it)
    fresh = [i for i in general if i["issue_id"] not in carried_state]
    carry = list(sticky)
    new_carry = [i for i in fresh if kinds[i["issue_id"]] == "direct"]
    revisable = [i for i in fresh if kinds[i["issue_id"]] == "revisable"]
    promoted, info = [], None
    if revisable:
        ret = [i for i in open_ if i["severity"] == "return"] + revisable
        ok, info = r3_gov_flow.auto_return(run, st, gate, report, ret)
        if ok:
            promoted = revisable
        else:
            new_carry += revisable
    for i in promoted:
        i["severity"] = "return"
        i["message"] = f"{_prefix(i, 'return', lvl)} {i['message']}"
    why = {}
    for i in new_carry:
        k = kinds[i["issue_id"]]
        why[i["issue_id"]] = ("budget stop" if k == "revisable" else
                              "judged by the independent QC, no related major issue" if is_flag(i["code"]) else "count cap")
        carried_state[i["issue_id"]] = {"code": i["code"], "subject": i["subject"], "at": now_iso(),
                                        "attempt": report.get("attempt"), "basis": BASIS, "reason": why[i["issue_id"]],
                                        "rule": rule}
    for i in carry + new_carry:
        i["resolution"] = CARRIED
        if not i["message"].startswith("[B1-GEN"):
            i["message"] = f"{_prefix(i, 'carry', lvl)} {i['message']}"
    if not (promoted or carry or new_carry):
        return report
    before = report["decision"]
    report["decision"] = decision_of(issues)
    summ = dict(report.get("summary") or {})
    summ["r3_b1_general_routing"] = {
        "rule": rule, "basis": BASIS, "basis_zh": BASIS_ZH,
        "returned": sorted(i["issue_id"] for i in promoted),
        "carried_forward": sorted(i["issue_id"] for i in carry + new_carry),
        "carried_reasons": {iid: carried_state[iid].get("reason") for iid in sorted(carried_state)
                            if iid in {i["issue_id"] for i in carry + new_carry}},
        "reopened_for_a_person": reopened,
        "semantic_qc_judged_current_output": judged,
        "decision_before": before, "decision_after": report["decision"],
        "budget": (info or {}).get("budget"), "stop_reasons": (info or {}).get("reasons"),
        "accepted_by_person": False}
    report["summary"] = summ
    errs = validate_named("gate_report", report)
    if errs:
        raise ValueError(f"gate report invalid after {rule}: {errs}")
    v = qc.mem.put(f"gate/{gate}/report", report)
    run.ctx.log.event("r3_b1_general_carry" if (carry or new_carry) else "r3_b1_general_return", gate_id=gate,
                      agent_id="coordinator", status=report["decision"],
                      details={"rule": rule, "report_ref": f"gate/{gate}/report@v{v}", "decision_before": before,
                               "returned": [(i["code"], i["subject"]) for i in promoted],
                               "carried_forward": [(i["code"], i["subject"]) for i in carry + new_carry],
                               "reopened_for_a_person": reopened,
                               "stop_reasons": (info or {}).get("reasons"), "accepted_by_person": False})
    return report
