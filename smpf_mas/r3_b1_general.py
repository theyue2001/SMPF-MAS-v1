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

Engine 0.40.0 (rule B1-GEN3 = B1-GEN2 + the five items below; researcher's root-cause instruction of 2026-12-16,
DEVELOPMENT, opt-in; config value `"B1-GEN3"`). The replay of the 0.39.1 G1 record (36 open items at a window stop with
the budgets 2/6 and 2/10 unused) showed how GEN2's own conditions let one major issue pull unrelated items to a person.
GEN3 changes how a relation is decided and where an evidence-support finding goes first; it adds no budget, round, check
item, threshold, formula, role, gate or agent, and every non-waivable / core / safety / fidelity block stays:

  6. RELATION IS STRUCTURAL. Two issues are related only through the items and evidence they name in their own structured
     fields (subject, evidence ids, a conflict's `[kind] items | evidence | text` header) - never through ids that happen
     to appear in free text. A core-undetermined or scope-expansion issue (R3_CORE_UNDETERMINED,
     R3_SCOPE_EXPANSION_REQUEST) concerns one item: it holds back only the candidates / evidence flags that item cites
     (its own evidence ids and the candidates merged into it), not every candidate and every evidence flag of the gate.
     Count-cap blockers and R3_CORE_NEED_MISSING still hold back all of them (the record does not say which item).
  7. EVIDENCE-SUPPORT FINDINGS GO TO THE DOMAIN AGENT FIRST (SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT, _UNSUPPORTED_NEED,
     _RESEARCHER_INFERENCE_AS_USER_VOICE): returned with the QC's reason inside the existing budget; when that budget
     stops the revision they stay what they were - a blocking `escalate` issue for a person. They are never carried
     forward, never waived, never downgraded to a general finding.
  8. A flag / conflict related to an issue that is being returned this round WAITS (stays open, not asked of a person);
     one related to a major issue that is NOT being returned stays with a person; an unrelated one is judged by the QC
     as in GEN2. A conflict is major only by its own kind (evidence_contradiction) or through a related evidence-fidelity
     issue; a core / scope question on the same item does not turn a difference of users into a contradiction.
  9. THE QC JUDGEMENT STANDS ACROSS AN IMPACT REVIEW. A completed impact-scope review whose base is a complete full review
     of the same output (Q-3) counts as the QC's judgement of the current output (GEN2 required a full review of the
     current version, which an impact review never is - so every flag was reopened from the second revision on).
 10. THE CONSECUTIVE-ROUND WINDOW COUNTS ROUNDS WITHOUT PROGRESS. A round that closed at least one issue the agents can act
     on (return, evidence-support, general, non-waivable) restarts the window count. The window limit itself (2), the
     concern / gate / run budgets (6 / 10), the state-entry cap, S1 / S2 / S3 and T03 are unchanged; a round that closes
     nothing still counts, so a run that does not progress stops at the same window as before.

Engine 0.45.0 (rule B1-GEN8 = B1-GEN7 + GOV-01 / GOV-02 / GOV-04 and the convergence record of GOV-03; researcher's
authorization of 2026-12-17; the full text is in smpf_mas/r3_gov8.py). It adds no budget, round, threshold or formula:
 11. A CONCERN AT ITS OWN LIMIT (3 automatic rounds, or the state-entry cap) IS ISOLATED AND ESCALATED; it no longer stops the
     automatic return of the other concerns (the window, gate and run budgets and the other stops stay global).
 12. A BLOCKING ISSUE IS NEVER CARRIED FORWARD (registry in r3_gov8): classification doubt, solution-as-need, compound need and
     relation doubt are revised by the domain agent first and then stay an open issue for an authorized person; only a
     non-blocking warning is carried, with its rule and reason, and every gate decision records `gate_release`.
 13. THE ROUTE OF EVERY ISSUE FOLLOWS ITS RISK CATEGORY (r3_gov8.CATEGORY_OF_CODE); mandatory-review items are never routed
     away from a person.
"""
from __future__ import annotations

import re

from .util import now_iso

RULE_ID = "B1-GEN1"
RULE_ID_2 = "B1-GEN2"  # engine 0.39.0: GEN1 + needs-review flags judged by the QC + reported conflicts via the agent path
RULE_ID_3 = "B1-GEN3"  # engine 0.40.0: GEN2 + structural relations, support findings revised first, QC judgement across an impact review, window by progress
RULE_ID_4 = "B1-GEN4"  # engine 0.41.0: GEN3 + stalled concerns isolated (T02), the domain agent's revision authority
RULE_ID_5 = "B1-GEN5"  # engine 0.42.0: GEN4 + the domain agent's revision authority also in stage 2 (G2)
RULE_ID_6 = "B1-GEN6"  # engine 0.43.0: GEN5 + stable UR ids / user differences are not conflicts (prompts) + a conflict linked to an open item is not asked twice
RULE_ID_7 = "B1-GEN7"  # engine 0.44.0: GEN6 + conflict levels (low / moderate / high), a controlled re-execution of the context analysis
RULE_ID_8 = "B1-GEN8"  # engine 0.45.0: GEN7 + per-issue limits (GOV-01), blocking / non-blocking release (GOV-02), convergence record (GOV-03), risk routing (GOV-04)
RULES = (RULE_ID, RULE_ID_2, RULE_ID_3, RULE_ID_4, RULE_ID_5, RULE_ID_6, RULE_ID_7, RULE_ID_8)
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
RELATION_DOUBT = "SEMANTIC_QC_RELATION_DOUBT"  # engine 0.45.0 (B1-GEN8): revised first, then a person; never auto-returned before
# engine 0.42.0 (B1-GEN5): open stage-2 issues that are a person's own named step or a recorded risk / assumption of a DR - none
# is a statement about evidence fidelity, so none holds a differing agent judgement back from the multi-agent path
G2_PERSON_STEPS = frozenset({"R3_TAGGED_ASSUMPTION_CONFIRM", "DR_TECHNICAL_ASSUMPTION_UNVERIFIED",
                             "NEGATIVE_IMPACT_REVIEW", "RELATION_ZERO_REVIEW", "ROOF_NEEDS_REVIEW"})
FLAG_EVIDENCE = "EVIDENCE_NEEDS_HUMAN_REVIEW"
_REF_RX = re.compile(r"\b(?:UR|DR)\d+\b|\bE\d{3,}\b")
BASIS = ("B1-GEN1 / B1-GEN2: a general finding or an agent flag, judged by the independent QC on the content; revised "
         "within the existing budget where that applies, otherwise carried forward as an unresolved limitation - not "
         "accepted by a person")
BASIS_ZH = "B1-GEN1／GEN2：一般品質問題或代理旗標，由獨立品質檢核依內容判定；適用時先在既有預算內修訂，仍未解決則保留為未解決限制接續流程，未經真人接受"


def level(config: dict | None) -> int:
    """0 = off (engine 0.37.0 behaviour), 1 = B1-GEN1, ..., 7 = B1-GEN7, 8 = B1-GEN8."""
    v = (config or {}).get(CONFIG_KEY)
    return 8 if v == RULE_ID_8 else 7 if v == RULE_ID_7 else 6 if v == RULE_ID_6 else 5 if v == RULE_ID_5 else 4 if v == RULE_ID_4 else 3 if v == RULE_ID_3 else 2 if v == RULE_ID_2 else 1 if v == RULE_ID else 0


def enabled(config: dict | None) -> bool:
    from . import r3_gov
    return level(config) > 0 and r3_gov.is_v1(config)


def enabled_tag(config: dict | None) -> bool:
    """Engine 0.39.1: only a B1-GEN2 config gives its packets the rule tag `+GEN2` (agent rule section
    prompts/rules_r3_gen2.md, the terms of an evidence contradiction); every other config keeps its packets byte for byte."""
    return enabled(config) and level(config) >= 2


def enabled_tag4(config: dict | None) -> bool:
    """Engine 0.41.0: only a B1-GEN4 config gives its packets the rule tag `+GEN4` (prompts/rules_r3_gen4.md, the revision
    authority of the domain agent); every other config keeps its packets byte for byte."""
    return enabled(config) and level(config) >= 4


def enabled_tag5(config: dict | None) -> bool:
    """Engine 0.42.0: only a B1-GEN5 config gives its packets the rule tag `+GEN5` (prompts/rules_r3_gen5.md, the revision
    authority of the domain agent in stage 2); every other config keeps its packets byte for byte."""
    return enabled(config) and level(config) >= 5


def enabled_tag6(config: dict | None) -> bool:
    """Engine 0.43.0: only a B1-GEN6 config gives its packets the rule tag `+GEN6` (prompts/rules_r3_gen6.md: stable UR ids,
    a difference of users is not a conflict); every other config keeps its packets byte for byte."""
    return enabled(config) and level(config) >= 6


def enabled_tag7(config: dict | None) -> bool:
    """Engine 0.44.0: only a B1-GEN7 config gives its packets the rule tag `+GEN7` (prompts/rules_r3_gen7.md: conflict levels, a
    controlled re-execution of the context analysis); every other config keeps its packets byte for byte."""
    return enabled(config) and level(config) >= 7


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


def _rule_of(lvl: int) -> str:
    return RULE_ID_8 if lvl >= 8 else RULE_ID_7 if lvl >= 7 else RULE_ID_6 if lvl >= 6 else RULE_ID_5 if lvl >= 5 else RULE_ID_4 if lvl >= 4 else RULE_ID_3 if lvl >= 3 else RULE_ID_2 if lvl >= 2 else RULE_ID


def _prefix(issue: dict, how: str, lvl: int, cls: str | None = None) -> str:
    rule = _rule_of(lvl)
    if how == "return" and cls == "compare":
        return (f"[{rule}: moderate conflict - one comparison round: re-read the evidence of every side, apply the "
                "comparability test (object, matter, time, conditions); reconcile it from the evidence and say how, or keep "
                "it as an evidence contradiction with the comparison written; the independent QC re-inspects the revised "
                "output; if it is still open afterwards a person decides]")
    if how == "return" and cls == "correct":
        return (f"[{rule}: low-level conflict - the responsible agent corrects it: keep every side with its view, context "
                "and Evidence IDs in the item's own records and remove the entry from conflicts; the independent QC "
                "re-inspects the revised output]")
    if how == "return" and lvl >= 8 and issue.get("code") not in REVISE_FIRST and cls == "revise_first":
        return (f"[{rule}: a blocking semantic finding goes to the domain agent first, within its own revision limit - "
                "correct it locally from the cited evidence (re-classify, restate or restructure only the item concerned); "
                "if it is still open afterwards it is never carried forward: an authorized person decides]")
    if how == "return":
        if issue.get("code") in REVISE_FIRST:
            return (f"[{rule}: an evidence-support finding goes to the domain agent first - re-compare the cited "
                    "evidence, narrow the need to what it supports, or restructure it; if it is still unsupported after "
                    "the revision it stays a blocking issue for a person]")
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
    if lvl >= 3:
        return route3(run, st, gate, report, qc)
    rule = _rule_of(lvl)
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


# ---------------------------------------------------------------------------------------------------------------
# engine 0.40.0: B1-GEN3 (structural relations, evidence-support findings revised first, QC judgement across an impact
# review, window counted by progress). Nothing below runs for a config whose value is not "B1-GEN3".
# ---------------------------------------------------------------------------------------------------------------
REVISE_FIRST = frozenset({"SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT", "SEMANTIC_QC_UNSUPPORTED_NEED",
                          "SEMANTIC_QC_RESEARCHER_INFERENCE_AS_USER_VOICE"})
SCOPED_BLOCKERS = frozenset({"R3_CORE_UNDETERMINED", "R3_SCOPE_EXPANSION_REQUEST"})  # one item, named in the subject
GLOBAL_BLOCKERS = frozenset({"R3_COUNT_CAP_EXCEEDED", "R3_COUNT_CAP_ESSENTIAL_LOST", "R3_CORE_NEED_MISSING"})
ITEM_DECISIONS = SCOPED_BLOCKERS | GLOBAL_BLOCKERS  # a decision about an item, not a statement about evidence fidelity
_ITEM_RX = re.compile(r"\b(?:UR|DR|C)\d+\b|\bE\d{3,}\b")
_HEADER_RX = re.compile(r"\s*\[\w+\]\s*(.*?)\s*\|\s*(.*?)\s*\|")
from .r3_gov8 import BASIS_8, BASIS_ZH_8  # noqa: E402  (text only; r3_gov8 imports this module lazily)

BASIS_3 = ("B1-GEN3: relation decided on the structured items and evidence of each issue; an evidence-support finding is "
           "revised by the domain agent first and stays a person's issue if the revision stops; the QC judgement of the "
           "current output stands across an impact review; carried forward = recorded, never accepted by a person")


def refs3(issue: dict) -> set:
    """Items (UR / DR / candidate) and evidence ids an issue names in its OWN structured fields: its subject, its
    evidence_ids and, for a reported conflict, the items and evidence of its header. Free text is never scanned."""
    out = set(issue.get("evidence_ids") or [])
    out.update(_ITEM_RX.findall(str(issue.get("subject") or "")))
    if issue.get("code") == CONFLICT_CODE:
        m = _HEADER_RX.match(str(issue.get("message") or ""))
        if m:
            out.update(_ITEM_RX.findall(m.group(1)))
            out.update(_ITEM_RX.findall(m.group(2)))
    return out


def expansion(refs: set, needs: dict | None) -> set | None:
    """`refs` plus what the items in it cite: a need's evidence ids, a candidate's evidence ids and the needs it was merged
    into, the candidates merged into a need. None when the stage output is not available (then the caller must treat the
    relation as unknown)."""
    if not isinstance(needs, dict):
        return None
    out = set(refs)
    cands = [c for c in needs.get("candidate_needs") or [] if isinstance(c, dict)]
    for n in needs.get("needs") or []:
        if isinstance(n, dict) and n.get("need_id") in refs:
            out.update(n.get("evidence_ids") or [])
            out.update(c.get("candidate_id") for c in cands if n.get("need_id") in (c.get("formal_need_ids") or []))
    for c in cands:
        if c.get("candidate_id") in refs:
            out.update(c.get("evidence_ids") or [])
            out.update(c.get("formal_need_ids") or [])
    out.discard(None)
    return out


def _fidelity_major(i: dict) -> bool:
    """An open, non-info issue that is neither general nor a decision about an item (evidence support / fidelity, safety,
    privacy, accessibility, schema, non-waivable checks)."""
    return (i.get("resolution") == "open" and i.get("severity") != "info" and not is_minor_code(i.get("code"))
            and i.get("code") not in ITEM_DECISIONS)


def _blocked_by_item_decision(issue: dict, open_: list, needs: dict | None) -> bool:
    """True when an open count-cap blocker (all items) or a core / scope issue on the issue's own item is open."""
    blockers = [i for i in open_ if i.get("resolution") == "open" and i.get("code") in ITEM_DECISIONS]
    mine = refs3(issue)
    for b in blockers:
        if b["code"] in GLOBAL_BLOCKERS:
            return True
        theirs = expansion(refs3(b), needs)
        if theirs is None or (mine | (expansion(mine, needs) or set())) & theirs:
            return True  # the same item or evidence, or the relation cannot be decided from the record: a person
    return False


def related_fidelity(issue: dict, open_: list, config: dict | None) -> list:
    """Open evidence-fidelity / support / safety issues that share an item or evidence id with `issue` in their own structured
    fields (GEN3 item 6). Under B1-GEN5 and later a named person step of stage 2 (G2_PERSON_STEPS) is not one of them."""
    mine = refs3(issue)
    related = [i for i in open_ if i is not issue and _fidelity_major(i) and mine & refs3(i)]
    if issue.get("code") == CONFLICT_CODE and level(config) >= 5:
        # engine 0.42.0 (B1-GEN5): a differing judgement between agents goes through the multi-agent path first; a named
        # confirmation of a safeguard (R3_TAGGED_ASSUMPTION_CONFIRM) is a separate person step that does not depend on it
        related = [i for i in related if i.get("code") not in G2_PERSON_STEPS]
    return related


SAFETY_WORDS = ("SAFETY", "PRIVACY", "ACCESS", "MANDATORY")  # codes of a mandatory safety / privacy / accessibility control
CONFLICT_STATE = "gov_conflicts"  # run state: {gate: {conflict_key: {"rounds": n, "tier": ..., "last_attempt": n}}}
BASIS_7 = ("B1-GEN7: a reported conflict is routed by level - low (a difference of users / situations or a mislabelled "
           "conflict) is corrected by the responsible domain agent, moderate (an evidence contradiction or an interpretation "
           "dispute not yet judged) gets one comparison round by the domain agent and the independent QC, high or unresolved "
           "goes to a person; the governance agent only routes, the independent QC inspects every revised output")


def conflict_key(issue: dict) -> str:
    """A key of the conflict that survives a revision: its kind, the items and the evidence of its own header."""
    import hashlib
    msg = str(issue.get("message") or "")
    m = _HEADER_RX.match(msg)
    if not m:
        return "-|" + hashlib.sha1(msg[:160].encode("utf-8")).hexdigest()[:12]
    items = sorted(set(_ITEM_RX.findall(m.group(1))) | set(_ITEM_RX.findall(m.group(2))))
    return f"{conflict_kind(issue) or '-'}|{','.join(items)}"


def conflict_tier(issue: dict, open_: list, rounds_done: int) -> tuple:
    """(level, reason) of one open reported conflict (B1-GEN7), decided on structured signals only: the reporting agent's own
    kind, the independent QC's own finding on the same items (`OTHER` = it judges the label does not fit), a mandatory
    safety / privacy / accessibility issue on the same items, and the rounds this conflict already had."""
    mine = refs3(issue)
    for i in open_:
        if i is not issue and i.get("resolution") == "open" and i.get("severity") != "info" \
                and any(w in str(i.get("code")) for w in SAFETY_WORDS) and mine & refs3(i):
            return "high", "touches a safety / privacy / accessibility item"
    kind = conflict_kind(issue)
    misfit = any(i is not issue and i.get("resolution") == "open" and i.get("code") == OTHER_CODE and mine & refs3(i)
                 for i in open_)
    if misfit:
        return "low", "the independent QC judges that the label does not fit (a difference, not a contradiction)"
    if kind in (None, ""):
        return "high", "the conflict names no kind"
    if kind in ("other", "source_disagreement"):
        return ("low", "a difference of users, situations or sources reported as a conflict") if rounds_done == 0 \
            else ("high", "still reported after the correction round and the QC does not judge it a difference")
    # evidence_contradiction / interpretation_dispute
    return ("moderate", f"{kind} not yet compared") if rounds_done == 0 \
        else ("high", f"{kind} still open after the comparison round")


def classify3(issue: dict, open_: list, config: dict | None, gate: str, judged: bool, needs: dict | None,
              pending: set, rounds: dict | None = None) -> str | None:
    """GEN3 class of one open issue: 'revise_first', 'revisable', 'direct', 'wait', 'fold' (B1-GEN6) or None (not routed: a
    person / the existing path). `pending` = issue ids that are being returned to a domain agent in this round."""
    if issue.get("resolution") != "open" or issue.get("severity") != "escalate" or not issue.get("waivable"):
        return None
    code = issue.get("code")
    if code in REVISE_FIRST:
        return "revise_first"
    if level(config) >= 8:  # engine 0.45.0 (B1-GEN8, GOV-02 / GOV-04): a blocking semantic finding is revised first and never carried
        from . import r3_gov8
        if code in r3_gov8.blocking_semantic_codes(config) and (code in GENERAL_REVISABLE or code == RELATION_DOUBT):
            return "revise_first"
    if code in GENERAL_REVISABLE:
        return "revisable"
    if code == OTHER_CODE:
        from . import r3_v3
        return "revisable" if r3_v3.is_v3(config) else None
    if code == CAP_DIRECT:
        if gate != "G1" or not _cap_on(config) or _blocked_by_item_decision(issue, open_, needs):
            return None
        return "direct"
    if code != CONFLICT_CODE and not is_flag(code):
        return None
    if code == CONFLICT_CODE and level(config) < 7 and conflict_kind(issue) == "evidence_contradiction":
        return None  # the reporting agent's own signal of a major evidence contradiction (from B1-GEN7 on: routed by level)
    mine = refs3(issue)
    related = related_fidelity(issue, open_, config)
    hard = []  # item decisions (core / scope / count cap) are never being returned: they hold the issue for a person
    if is_flag(code):  # an agent flag also concerns the decision taken on its own item / evidence
        for b in open_:
            if b is issue or b.get("resolution") != "open" or b.get("code") not in ITEM_DECISIONS:
                continue
            if b["code"] in GLOBAL_BLOCKERS:
                if code == FLAG_EVIDENCE:  # the record does not say which item: as in GEN2
                    hard.append(b)
                continue
            theirs = expansion(refs3(b), needs)
            if (theirs is None and (code == FLAG_EVIDENCE or mine & refs3(b))) or (theirs is not None and mine & theirs):
                hard.append(b)
    if hard or any(i.get("issue_id") not in pending for i in related):
        if level(config) >= 6 and code == CONFLICT_CODE and not hard and related:
            # engine 0.43.0 (B1-GEN6): a person already decides the related issue; the conflict is recorded with it, never asked twice
            return "fold"
        return None  # a major issue that is not being revised stays with a person, together with this one
    if related:
        return "wait"  # the related issue is being returned now: judge this one after the revision
    if code == CONFLICT_CODE and level(config) >= 7:
        tier, _why = conflict_tier(issue, open_, (rounds or {}).get(conflict_key(issue), 0))
        if tier == "high":
            return None  # a person decides, with both positions and their evidence
        if tier == "moderate":
            return "compare"  # one comparison round by the domain agent, re-inspected by the independent QC
        misfit = any(i is not issue and i.get("resolution") == "open" and i.get("code") == OTHER_CODE
                     and mine & refs3(i) for i in open_)
        return "revisable" if misfit else "correct"  # low: the responsible agent corrects it
    if code == CONFLICT_CODE:
        return "revisable" if issue.get("subject") != "context_analyst" else ("direct" if judged else None)
    return "direct" if judged else None


def rollback_enabled(config: dict | None) -> bool:
    """Engine 0.44.0 (B1-GEN7): an issue that originates in the context analysis returns to the Context Analysis Agent."""
    return enabled(config) and level(config) >= 7


def qc_judged3(qc, gate: str, config: dict | None) -> bool:
    """The independent QC judged the CURRENT output: a completed full-scope review of it (GEN2), or a completed impact
    review whose base is a complete full review of the same output (Q-3: items not re-reviewed are unchanged from that
    base, the changed and affected ones were re-reviewed, the coverage is complete)."""
    if qc_judged(qc, gate, config):
        return True
    key = qc.SEMANTIC_KEYS.get(gate)
    if not key or not (config or {}).get("semantic_qc"):
        return False
    entry = qc.mem.get_entry(key)
    rec = qc.mem.get(f"gate/{gate}/semantic_qc")
    if entry is None or not rec:
        return False
    if rec.get("subject_ref") != qc._review_subject(gate, entry)[0] or rec.get("status") != "completed" \
            or rec.get("scope") != "impact" or (rec.get("coverage") or {}).get("complete") is not True:
        return False
    base = ((rec.get("change_impact") or {}).get("base_ref"))
    return bool(base) and any(r.get("subject_ref") == base and qc.qualifies_for_approval(r) for r in qc._qc_records(gate))


def actionable_keys(issues: list) -> list:
    """Open issues the agents can act on: returned, evidence-support, general and non-waivable ones (by code and severity
    only; the agents' own flags, conflicts and candidates left out are labels, not progress)."""
    out = set()
    for i in issues:
        if i.get("resolution") != "open" or i.get("severity") == "info":
            continue
        if i.get("severity") == "return" or i.get("code") in REVISE_FIRST or i.get("code") in GENERAL_REVISABLE \
                or i.get("code") == OTHER_CODE or not i.get("waivable"):
            out.add(f"{i['code']}|{i['subject']}")
    return sorted(out)


def window_without_progress(st: dict, gate: str, history: list, auto_origins: tuple) -> int:
    """Consecutive automatic rounds at the end of the gate history that did not close an actionable issue (a round that did
    restarts the count). Missing records count as no progress: never more lenient than the plain window."""
    keys = (st.get("gov_progress") or {}).get(gate) or {}
    entries = [h for h in history if h.get("origin") != "initial"]
    n = 0
    for h in reversed(entries):
        if h.get("origin") not in auto_origins:
            break
        idx = history.index(h)
        prev = history[idx - 1] if idx else None
        cur_k, prev_k = keys.get(str(h.get("version"))), keys.get(str((prev or {}).get("version")))
        if cur_k is not None and prev_k is not None and set(prev_k) - set(cur_k):
            break  # this round closed something: the window restarts after it
        n += 1
    return n


def r3_gov_flow_concern(run, gate: str, issue: dict) -> str:
    from . import r3_gov, r3_gov_flow
    return r3_gov.concern(r3_gov_flow.STAGE_OF[gate], issue["code"], issue["subject"])


def _release_into(run, st: dict, gate: str, report: dict, qc, cfg) -> None:
    """GOV-02 / GOV-04 / GOV-03: the gate's release record, the routes and the refreshed gate items, written into the
    report summary and the execution log. Only the gate report and the log are written."""
    from . import r3_gov8
    bad = r3_gov8.check_invariants(report, cfg)
    if bad:
        raise ValueError(f"{RULE_ID_8}: {bad}")
    summ = dict(report.get("summary") or {})
    conv = None
    hist = (st.get("gov") or {}).get(gate, {}).get("history") or []
    if hist:
        conv = hist[-1].get("convergence")
    rel = r3_gov8.release_record(st, gate, report, cfg, conv)
    summ["gate_release"] = rel
    summ["convergence"] = conv
    summ["risk_routes"] = {r["issue_id"]: {"category": r["category"], "route": r["route"]} for r in
                           rel["blocking_open"] + rel["non_blocking"]}
    report["summary"] = summ
    r3_gov8.refresh_gate_items(report)
    run.ctx.log.event("r3_gate_release", gate_id=gate, agent_id="coordinator", status=report["decision"],
                      details={"rule": RULE_ID_8, "criteria_version": rel["criteria_version"],
                               "decision": report["decision"], "justification": rel["justification"],
                               "blocking_open": [(r["code"], r["subject"], r["disposition"]) for r in rel["blocking_open"]],
                               "non_blocking": [(r["code"], r["subject"], r["disposition"]) for r in rel["non_blocking"]],
                               "mandatory_review_items": [(r["code"], r["subject"]) for r in rel["mandatory_review_items"]],
                               "isolated_concerns": rel["isolated_concerns"],
                               "upstream_carried": [(u["gate"], u["code"], u["subject"]) for u in rel["upstream_carried"]],
                               "convergence": conv, "accepted_by_person": False})


def _attach_release(run, st: dict, gate: str, report: dict, qc, cfg, _extra: dict, _routed: bool) -> dict:
    """A gate check that routed nothing still records its release decision (B1-GEN8): a new version of the gate report."""
    from .schema import validate_named
    _release_into(run, st, gate, report, qc, cfg)
    errs = validate_named("gate_report", report)
    if errs:
        raise ValueError(f"gate report invalid after {RULE_ID_8}: {errs}")
    qc.mem.put(f"gate/{gate}/report", report)
    return report


def route3(run, st: dict, gate: str, report: dict, qc) -> dict:
    """B1-GEN3 routing of a fresh G1 / G2 report (see the module docstring, items 6-10)."""
    from . import r3_gov_flow
    from .schema import validate_named
    cfg = run.ctx.config
    lvl = level(cfg)
    rule = _rule_of(lvl)
    issues = report["issues"]
    open_ = [i for i in issues if i["resolution"] == "open"]
    entry = qc.mem.get_entry("stage1/needs") if gate == "G1" else None
    needs = (entry or {}).get("payload") if entry else None
    judged = qc_judged3(qc, gate, cfg) and not any(i.get("code") == "SEMANTIC_QC_NOT_PERFORMED" for i in open_)
    carried_state = st.setdefault("gov_carried", {}).setdefault(gate, {})
    from . import r3_lifecycle
    ver = (qc.mem.get_entry(r3_lifecycle.STAGE_KEYS[r3_gov_flow.STAGE_OF[gate]]) or {}).get("version")
    if ver is not None:
        st.setdefault("gov_progress", {}).setdefault(gate, {})[str(ver)] = actionable_keys(issues)
    stalled, no_retry, stalled_converted = set(), set(), []
    if lvl >= 4:  # engine 0.41.0 (B1-GEN4): a stalled concern keeps its blocking state and is not revised again
        from . import r3_gov
        stalled = r3_gov_flow.stalled_concerns(run, st, gate)
        stage_ = r3_gov_flow.STAGE_OF[gate]
        no_retry = {i["issue_id"] for i in open_ if r3_gov.concern(stage_, i["code"], i["subject"]) in stalled}
        for i in open_:
            if i["issue_id"] in no_retry and i["severity"] == "return":
                i["severity"] = "escalate"  # stays blocking (non-waivable): it goes to a person, not back to the agent
                i["message"] = (f"[{rule}: stalled - open over the T02 rounds without progress; kept as a blocking issue "
                                f"and not revised again; the other issues continue] {i['message']}")
                stalled_converted.append(i)

    isolated, isolated_converted = {}, []
    if lvl >= 8:  # engine 0.45.0 (B1-GEN8, GOV-01): a concern at its own limit is isolated and escalated, the others continue
        from . import r3_gov
        isolated = r3_gov_flow.isolated_concerns(run, st, gate, open_)
        stage_i = r3_gov_flow.STAGE_OF[gate]
        iso_ids = {i["issue_id"] for i in open_ if r3_gov.concern(stage_i, i["code"], i["subject"]) in isolated}
        no_retry |= iso_ids
        for i in open_:
            if i["issue_id"] in iso_ids and i["severity"] == "return":
                i["severity"] = "escalate"  # blocking: a person decides this one; nothing is carried
                i["message"] = (f"[{rule}: per-issue limit reached - isolated and escalated; the other issues continue] "
                                f"{i['message']}")
                isolated_converted.append(i)

    conf_state = st.setdefault(CONFLICT_STATE, {}).setdefault(gate, {}) if lvl >= 7 else {}
    conf_rounds = {k: v.get("rounds", 0) for k, v in conf_state.items()}
    RET = ("revise_first", "revisable", "compare", "correct")

    def classify(pending: set) -> dict:
        return {i["issue_id"]: classify3(i, open_, cfg, gate, judged or i["issue_id"] in carried_state, needs, pending,
                                         conf_rounds) for i in open_}

    ret_sev = [i for i in open_ if i["severity"] == "return"]
    first = classify(set())  # code-based classes do not depend on `pending`
    code_ret = [i for i in open_ if first[i["issue_id"]] in RET
                and i["issue_id"] not in no_retry]
    pend_try = {i["issue_id"] for i in ret_sev + code_ret}
    kinds = classify(pend_try)
    cand_ret = ret_sev + [i for i in open_ if kinds[i["issue_id"]] in RET
                          and i["issue_id"] not in no_retry]
    ok, info = (False, None)
    if cand_ret:
        ok, info = r3_gov_flow.auto_return(run, st, gate, report, cand_ret)
    if not ok:  # the revision stops here: nothing is being returned any more, relations are judged as they stand
        kinds = classify(set())
    reopened = sorted(iid for iid, k in kinds.items() if not k and iid in carried_state)
    if lvl >= 8:  # GOV-02: whatever was carried under another rule but is blocking here is a person's issue again
        from . import r3_gov8
        reopened = sorted(set(reopened) | {
            i["issue_id"] for i in open_ if i["issue_id"] in carried_state
            and (r3_gov8.is_blocking(i, cfg) or r3_gov8.is_mandatory(i))})
    for iid in reopened:
        carried_state.pop(iid)
    sticky = [i for i in open_ if kinds[i["issue_id"]] and i["issue_id"] in carried_state]
    fresh = [i for i in open_ if kinds[i["issue_id"]] and i["issue_id"] not in carried_state]
    promoted, carry_new, waiting, held, folded, conf_held = [], [], [], [], [], []
    tier_of = {}
    if lvl >= 7:  # the level of every open reported conflict, recorded before any message is changed
        for i in open_:
            if i.get("code") == CONFLICT_CODE:
                t, why_ = conflict_tier(i, open_, conf_rounds.get(conflict_key(i), 0))
                tier_of[i["issue_id"]] = {"level": t, "reason": why_, "key": conflict_key(i),
                                          "rounds_before": conf_rounds.get(conflict_key(i), 0)}
    for i in fresh:
        k = kinds[i["issue_id"]]
        if k == "wait":
            waiting.append(i)
        elif k == "fold":  # engine 0.43.0 (B1-GEN6): recorded with the open item a person already decides, not asked twice
            folded.append(i)
        elif k in RET:
            if ok and i["issue_id"] not in no_retry:
                promoted.append(i)
            elif k == "revisable":
                carry_new.append(i)
            elif k in ("compare", "correct"):
                conf_held.append(i)  # B1-GEN7: no round left (budget stop): a person decides; never carried, never released
            else:
                held.append(i)  # an evidence-support finding the revision did not settle: stays a person's issue
        else:
            carry_new.append(i)
    for i in promoted:
        if i.get("code") == CONFLICT_CODE and lvl >= 7:
            e = conf_state.setdefault(tier_of[i["issue_id"]]["key"], {"rounds": 0})
            if e.get("last_attempt") != report.get("attempt"):  # one round per gate check, however often routing repeats
                e["rounds"] = e.get("rounds", 0) + 1
                e["last_attempt"] = report.get("attempt")
            e["tier"] = tier_of[i["issue_id"]]["level"]
        i["severity"] = "return"
        i["message"] = f"{_prefix(i, 'return', lvl, kinds[i['issue_id']])} {i['message']}"
    why = {}
    for i in carry_new:
        k = kinds[i["issue_id"]]
        why[i["issue_id"]] = ("budget stop" if k == "revisable" else
                              "judged by the independent QC, no related major issue" if is_flag(i["code"])
                              or i["code"] == CONFLICT_CODE else "count cap")
        carried_state[i["issue_id"]] = {"code": i["code"], "subject": i["subject"], "at": now_iso(),
                                        "attempt": report.get("attempt"), "basis": BASIS_3, "reason": why[i["issue_id"]],
                                        "rule": rule}
    for i in sticky + carry_new:
        i["resolution"] = CARRIED
        if not i["message"].startswith("[B1-GEN"):
            i["message"] = f"{_prefix(i, 'carry', lvl)} {i['message']}"
    folded_into = {}
    for i in folded:  # the conflict keeps its text, evidence and subjects; the related issue stays open and blocking
        rel = sorted(r["issue_id"] for r in related_fidelity(i, open_, cfg))
        folded_into[i["issue_id"]] = rel
        i["resolution"] = CARRIED
        i["message"] = (f"[{rule}: linked to the open item(s) {', '.join(rel)} that a person already decides; recorded with "
                        f"them, not asked separately; judged again if those items are closed] {i['message']}")
    if lvl >= 8:  # a blocking issue is never carried (GOV-02); mandatory items never leave a person (GOV-04)
        from . import r3_gov8
        for i in sticky + carry_new:
            if r3_gov8.is_blocking(i, cfg) or r3_gov8.is_mandatory(i):
                raise ValueError(f"{rule}: a blocking / mandatory issue ({i['code']}|{i['subject']}) must not be carried")
    routed = bool(promoted or sticky or carry_new or waiting or held or reopened or stalled_converted or folded
                  or conf_held or isolated_converted)
    if not routed and lvl < 8:
        return report
    if not routed:
        return _attach_release(run, st, gate, report, qc, cfg, {}, False)
    before = report["decision"]
    report["decision"] = decision_of(issues)
    summ = dict(report.get("summary") or {})
    summ["r3_b1_general_routing"] = {
        "rule": rule, "basis": BASIS_7 if lvl == 7 else BASIS_8 if lvl >= 8 else BASIS_3,
        "basis_zh": BASIS_ZH_8 if lvl >= 8 else BASIS_ZH,
        "stalled_concerns": sorted(stalled),
        "stalled_kept_blocking": sorted(i["issue_id"] for i in stalled_converted),
        "returned": sorted(i["issue_id"] for i in promoted),
        "carried_forward": sorted(i["issue_id"] for i in sticky + carry_new),
        "carried_reasons": {iid: carried_state[iid].get("reason") for iid in sorted(carried_state)
                            if iid in {i["issue_id"] for i in sticky + carry_new}},
        "waiting_for_related_revision": sorted(i["issue_id"] for i in waiting),
        **({"folded_conflicts": folded_into} if folded_into else {}),
        **({"conflict_levels": {iid: {"level": t["level"], "reason": t["reason"], "rounds_before": t["rounds_before"],
                                     "route": ("returned" if iid in {i["issue_id"] for i in promoted} else
                                               "carried_forward" if iid in {i["issue_id"] for i in sticky + carry_new} else
                                               "linked_to_open_item" if iid in folded_into else
                                               "waiting_for_related_revision" if iid in {i["issue_id"] for i in waiting} else
                                               "held_for_a_person" if iid in {i["issue_id"] for i in conf_held} else
                                               "person")}
                                for iid, t in sorted(tier_of.items())}} if tier_of else {}),
        "support_findings_held_for_a_person": sorted(i["issue_id"] for i in held),
        **({"isolated_concerns": dict(isolated),
            "isolated_issue_ids": sorted(i["issue_id"] for i in open_ if i["issue_id"] in no_retry
                                         and r3_gov_flow_concern(run, gate, i) in isolated)} if lvl >= 8 else {}),
        "reopened_for_a_person": reopened,
        "semantic_qc_judged_current_output": judged,
        "decision_before": before, "decision_after": report["decision"],
        "budget": (info or {}).get("budget"), "stop_reasons": (info or {}).get("reasons"),
        "accepted_by_person": False}
    report["summary"] = summ
    if lvl >= 8:
        _release_into(run, st, gate, report, qc, cfg)
    errs = validate_named("gate_report", report)
    if errs:
        raise ValueError(f"gate report invalid after {rule}: {errs}")
    v = qc.mem.put(f"gate/{gate}/report", report)
    run.ctx.log.event("r3_b1_general_carry" if (sticky or carry_new or folded) else "r3_b1_general_return", gate_id=gate,
                      agent_id="coordinator", status=report["decision"],
                      details={"rule": rule, "report_ref": f"gate/{gate}/report@v{v}", "decision_before": before,
                               "returned": [(i["code"], i["subject"]) for i in promoted],
                               "carried_forward": [(i["code"], i["subject"]) for i in sticky + carry_new],
                               **({"folded_conflicts": folded_into} if folded_into else {}),
                               "waiting": [(i["code"], i["subject"]) for i in waiting],
                               "stalled_concerns": sorted(stalled),
                               "stalled_kept_blocking": [(i["code"], i["subject"]) for i in stalled_converted],
                               "held_for_a_person": [(i["code"], i["subject"]) for i in held + conf_held],
                               **({"conflict_levels": {iid: t["level"] for iid, t in sorted(tier_of.items())}}
                                  if tier_of else {}),
                               "reopened_for_a_person": reopened,
                               "stop_reasons": (info or {}).get("reasons"), "accepted_by_person": False})
    return report
