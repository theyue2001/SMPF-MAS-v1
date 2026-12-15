"""Engine 0.38.0: B1 routing of general quality findings (rule B1-GEN1; researcher's instruction of 2026-12-15,
DEVELOPMENT, opt-in; config key `r3_b1_general_routing: "B1-GEN1"`).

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
"""
from __future__ import annotations

from .util import now_iso

RULE_ID = "B1-GEN1"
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
BASIS = ("B1-GEN1: a general quality finding, judged by the independent QC; revised within the existing budget, "
         "otherwise carried forward as an unresolved limitation - not accepted by a person")
BASIS_ZH = "B1-GEN1：一般品質問題，由獨立品質檢核判定；先在既有預算內修訂，仍未解決則保留為未解決限制接續流程，未經真人接受"


def enabled(config: dict | None) -> bool:
    from . import r3_gov
    return (config or {}).get(CONFIG_KEY) == RULE_ID and r3_gov.is_v1(config)


def applies(run, gate: str) -> bool:
    return enabled(run.ctx.config) and run.ctx.condition_id == "B1" and gate in GATES


def _cap_on(config: dict | None) -> bool:
    from . import r3_count_cap
    return r3_count_cap.cap_of(config, "max_ur") is not None


def kind(issue: dict, open_: list, config: dict | None, gate: str) -> str | None:
    """'revisable' (returned to the domain agent first), 'direct' (carried at once) or None (not general)."""
    if issue.get("resolution") != "open" or issue.get("severity") != "escalate" or not issue.get("waivable"):
        return None
    code = issue.get("code")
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


def route(run, st: dict, gate: str, report: dict, qc) -> dict:
    """Apply B1-GEN1 to a fresh G1 / G2 report. Returns the (possibly re-decided) report; when anything was routed the
    new report is stored as the next version of gate/<gate>/report (the QC's own report stays as the earlier version)."""
    from . import r3_gov_flow
    from .schema import validate_named
    cfg = run.ctx.config
    issues = report["issues"]
    open_ = [i for i in issues if i["resolution"] == "open"]
    kinds = {i["issue_id"]: kind(i, open_, cfg, gate) for i in open_}
    general = [i for i in open_ if kinds[i["issue_id"]]]
    if not general:
        return report
    carried_state = st.setdefault("gov_carried", {}).setdefault(gate, {})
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
        i["message"] = f"[B1-GEN1: returned to the domain agent within the existing budget] {i['message']}"
    for i in new_carry:
        carried_state[i["issue_id"]] = {"code": i["code"], "subject": i["subject"], "at": now_iso(),
                                        "attempt": report.get("attempt"), "basis": BASIS,
                                        "reason": "budget stop" if kinds[i["issue_id"]] == "revisable" else "count cap"}
    for i in carry + new_carry:
        i["resolution"] = CARRIED
        if not i["message"].startswith("[B1-GEN1"):
            i["message"] = f"[B1-GEN1: carried forward as an unresolved limitation, not accepted by a person] {i['message']}"
    if not (promoted or carry or new_carry):
        return report
    before = report["decision"]
    report["decision"] = decision_of(issues)
    summ = dict(report.get("summary") or {})
    summ["r3_b1_general_routing"] = {
        "rule": RULE_ID, "basis": BASIS, "basis_zh": BASIS_ZH,
        "returned": sorted(i["issue_id"] for i in promoted),
        "carried_forward": sorted(i["issue_id"] for i in carry + new_carry),
        "decision_before": before, "decision_after": report["decision"],
        "budget": (info or {}).get("budget"), "stop_reasons": (info or {}).get("reasons"),
        "accepted_by_person": False}
    report["summary"] = summ
    errs = validate_named("gate_report", report)
    if errs:
        raise ValueError(f"gate report invalid after B1-GEN1: {errs}")
    v = qc.mem.put(f"gate/{gate}/report", report)
    run.ctx.log.event("r3_b1_general_carry" if (carry or new_carry) else "r3_b1_general_return", gate_id=gate,
                      agent_id="coordinator", status=report["decision"],
                      details={"rule": RULE_ID, "report_ref": f"gate/{gate}/report@v{v}", "decision_before": before,
                               "returned": [(i["code"], i["subject"]) for i in promoted],
                               "carried_forward": [(i["code"], i["subject"]) for i in carry + new_carry],
                               "stop_reasons": (info or {}).get("reasons"), "accepted_by_person": False})
    return report
