"""Engine 0.45.0, rule B1-GEN8 (researcher's authorization of 2026-12-17, DEVELOPMENT, opt-in): the governance revisions
GOV-01, GOV-02, GOV-03 (convergence record) and GOV-04 for the B1 gates G1 / G2.

A config opts in with `r3_b1_general_routing: "B1-GEN8"` (level 8, GEN7 + the items below). A config without that value
behaves exactly as before (engine 0.44.1). Nothing here adds or changes a budget (G1-G4 regeneration 6 / 6 / 2 / 0, the
per-issue limit 3, the window 2, the run limit), a check item, a formula, a scale, a role or a gate, and nothing here is
validated by a run yet: it is tested on synthetic fixtures and on structural replays of recorded gate states only.

GOV-01  INDEPENDENT PER-ISSUE REVISION LIMITS. Before 0.45.0 one concern that reached the per-issue limit (3 automatic
        rounds) stopped the whole automatic return (`r3_gov_flow.auto_return` is all-or-nothing), so the concerns raised
        for the first time in the same check were carried without one revision round. From level 8 a concern at its limit
        (or whose subject re-entered one state `budget_state_entries` times) is ISOLATED: it is not returned again, a
        returned issue of it becomes a blocking `escalate` issue for a person, and the other issues keep their revision
        rounds. Every other stop stays global: the window, the gate / run budgets, the hard ceilings, T02 / T03, S1 / S2.
        Nothing is reset: an isolated concern stays isolated until it is closed.

GOV-02  EXPLICIT RELEASE CRITERIA. Every issue code is BLOCKING or NON-BLOCKING (registry below; override with the config
        key `r3_gov8: {"blocking_codes": [...], "non_blocking_codes": [...]}`; a mandatory-review code can never be made
        non-blocking). A BLOCKING issue is never carried forward: when its automatic revision stops it stays an open
        `escalate` issue (decision `escalate_to_human`) that a person must correct, exclude or resolve in an authorized
        review. Only NON-BLOCKING warnings can be carried, and each is recorded with the rule and the reason. Every gate
        check writes `gate_release` (summary and execution log): the rule applied, the disposition and justification of
        every issue, and `upstream_carried` - the warnings carried at earlier gates, listed again so nothing is carried
        silently into a later stage.
        PROPOSAL FOR THE RESEARCHER (the default registry is a proposal, not a decision): BLOCKING semantic codes are
        SEMANTIC_QC_CLASSIFICATION_DOUBT, SEMANTIC_QC_SOLUTION_AS_NEED, SEMANTIC_QC_COMPOUND_NEED and
        SEMANTIC_QC_RELATION_DOUBT, the evidence-support findings (B1-GEN3 REVISE_FIRST) and every non-waivable, safety,
        privacy, accessibility or evidence-fidelity code (as before). NON-BLOCKING are SEMANTIC_QC_VAGUE_REQUIREMENT,
        SEMANTIC_QC_DUPLICATE_MEANING, SEMANTIC_QC_OTHER, a judged QC flag, a carried candidate and a low / moderate
        reported conflict. Open question: whether SEMANTIC_QC_DUPLICATE_MEANING / SEMANTIC_QC_OTHER are material.

GOV-03  CONVERGENCE RECORD (this module records; the scope of a regeneration is a separate part). Per gate check the
        engine records, against the previous checked version, the issue keys that are NEW, REPEATED and RESOLVED, and the
        UR / DR ids that did not exist in the previous version (`convergence` in the gate history and the report
        summary). NO numerical convergence threshold is active. The researcher may set, in `r3_gov8.convergence`,
          `max_new_over_resolved`             (a round is non-converging when new > this x resolved),
          `consecutive_non_converging_rounds` (automatic revision stops after this many non-converging rounds in a row),
          `max_new_ids_per_round`             (a round is non-converging when more new UR / DR ids than this appear);
        every value defaults to None = recorded only. PROPOSAL (not active): max_new_over_resolved 1.0,
        consecutive_non_converging_rounds 2, max_new_ids_per_round 0 - the researcher has not approved any of them.

GOV-04  RISK-BASED ROUTING. `CATEGORY_OF_CODE` maps issue codes to one of the researcher's seven categories and
        `ROUTES` states how that category is handled; the route of every open issue is recorded in the report summary.
        SEMANTIC_QC_RELATION_DOUBT goes to the domain agent first (within the per-issue limit 3) and then stays a blocking
        issue for a person. Mandatory-review items (a tagged assumption's named confirmation, a safeguard finding, any
        safety / privacy / accessibility code) are never carried, never waived by routing, never simulated and never
        approved automatically; the governance agent only routes (it writes a gate report and run state, never the domain
        content).
"""
from __future__ import annotations

from . import qc_rounds
from .util import now_iso

RULE_ID = "B1-GEN8"
CONFIG_KEY = "r3_gov8"
CRITERIA_VERSION = "GOV02-PROPOSAL-1"
CARRIED = "carried_forward"

BASIS_8 = ("B1-GEN8: each issue has its own revision limit (3) - a concern at its limit is isolated and escalated while the "
           "others continue; a blocking issue is never carried forward - it is corrected or resolved by an authorized "
           "person; a non-blocking warning may be carried with its rule and reason and is listed again at every later "
           "gate; the route of every issue follows its risk category; the governance agent only routes")
BASIS_ZH_8 = ("B1-GEN8：每個議題有各自的修訂上限（3 次），達上限者隔離並升級、其他議題繼續；阻擋性議題不得結轉，須修正或由"
              "授權的真人處理；非阻擋性警告可帶規則與理由結轉，且在後續每個 Gate 再次列出；各議題依風險類別路由；治理代理只路由")

# ---------------------------------------------------------------------------------------------------------------
# GOV-02 registry (a proposal; overridable by config)
# ---------------------------------------------------------------------------------------------------------------
BLOCKING_SEMANTIC = frozenset({"SEMANTIC_QC_CLASSIFICATION_DOUBT", "SEMANTIC_QC_SOLUTION_AS_NEED",
                               "SEMANTIC_QC_COMPOUND_NEED", "SEMANTIC_QC_RELATION_DOUBT"})
NON_BLOCKING = frozenset({"SEMANTIC_QC_VAGUE_REQUIREMENT", "SEMANTIC_QC_DUPLICATE_MEANING", "SEMANTIC_QC_OTHER",
                          "CANDIDATE_NOT_CARRIED", "AGENT_REPORTED_CONFLICT"})
MANDATORY_CODES = frozenset({"R3_TAGGED_ASSUMPTION_CONFIRM", "SEMANTIC_QC_SAFEGUARD_INADEQUATE",
                             "SEMANTIC_QC_SAFEGUARD_UNCLEAR", "R3_HARM_TAG_MISSING"})
SAFETY_WORDS = ("SAFETY", "PRIVACY", "ACCESS", "MANDATORY")
MANDATORY_CATEGORIES = ("safety", "privacy", "accessibility", "ethical", "regulatory")


def settings(config: dict | None) -> dict:
    v = (config or {}).get(CONFIG_KEY)
    return v if isinstance(v, dict) else {}


def is_mandatory(issue: dict) -> bool:
    """A mandatory-review item: only a named person can settle it; it is never carried, waived by routing or simulated."""
    code = str(issue.get("code") or "")
    if code in MANDATORY_CODES or any(w in code for w in SAFETY_WORDS):
        return True
    det = issue.get("detail")
    cats = (det.get("categories") if isinstance(det, dict) else None) or []
    return any(str(c).lower() in MANDATORY_CATEGORIES for c in cats)


def blocking_semantic_codes(config: dict | None) -> frozenset:
    """The blocking SEMANTIC (revisable) codes of this config: the proposal plus the config's additions, minus its removals
    (a removal is honoured only for a code that is not a mandatory-review code)."""
    s = settings(config)
    add = {c for c in s.get("blocking_codes") or [] if isinstance(c, str)}
    drop = {c for c in s.get("non_blocking_codes") or [] if isinstance(c, str)} - add - MANDATORY_CODES
    return frozenset((set(BLOCKING_SEMANTIC) | add) - drop)


def is_blocking(issue: dict, config: dict | None) -> bool:
    """BLOCKING unless the code is registered non-blocking. Everything not named in the registry is blocking (the existing
    behaviour of every non-waivable / safety / fidelity / schema code)."""
    from . import r3_b1_general as g
    code = issue.get("code")
    if is_mandatory(issue) or not issue.get("waivable", True) or issue.get("severity") in ("blocked", "abstain"):
        return True
    if code in blocking_semantic_codes(config) or code in g.REVISE_FIRST:
        return True
    s = settings(config)
    nb = set(NON_BLOCKING) | {c for c in s.get("non_blocking_codes") or [] if isinstance(c, str)}
    if code in nb or g.is_flag(code):
        return False
    return True


# ---------------------------------------------------------------------------------------------------------------
# GOV-04 route registry
# ---------------------------------------------------------------------------------------------------------------
ROUTES = {
    "reasonable_unverified_assumption": "retain with an explicit assumption label and limitation; the researcher approves",
    "ordinary_design_tradeoff": "domain-agent analysis and justification; a person only if it stays open",
    "classification_or_semantic_error": "localized domain-agent correction within the per-issue limit, then a person",
    "moderate_evidence_conflict": "multi-agent comparison (domain agent, re-inspected by the independent QC)",
    "high_or_unresolved_conflict": "conditional human intervention with both positions and their evidence",
    "unsupported_substantive_inference": "correction first, then exclusion or an authorized review; never carried",
    "mandatory_risk": "mandatory human review; never carried, waived by routing, simulated or approved automatically",
}
CATEGORY_OF_CODE = {
    "DR_TECHNICAL_ASSUMPTION_UNVERIFIED": "reasonable_unverified_assumption",
    "NEGATIVE_IMPACT_REVIEW": "ordinary_design_tradeoff",
    "ROOF_NEEDS_REVIEW": "ordinary_design_tradeoff",
    "RELATION_ZERO_REVIEW": "ordinary_design_tradeoff",
    "SEMANTIC_QC_CLASSIFICATION_DOUBT": "classification_or_semantic_error",
    "SEMANTIC_QC_SOLUTION_AS_NEED": "classification_or_semantic_error",
    "SEMANTIC_QC_COMPOUND_NEED": "classification_or_semantic_error",
    "SEMANTIC_QC_VAGUE_REQUIREMENT": "classification_or_semantic_error",
    "SEMANTIC_QC_DUPLICATE_MEANING": "classification_or_semantic_error",
    "SEMANTIC_QC_OTHER": "classification_or_semantic_error",
    "AGENT_REPORTED_CONFLICT": "moderate_evidence_conflict",
    "R3_CONFLICT_HIGH": "high_or_unresolved_conflict",
    "ROOF_HIGH_RISK": "high_or_unresolved_conflict",
    "SEMANTIC_QC_EVIDENCE_DOES_NOT_SUPPORT": "unsupported_substantive_inference",
    "SEMANTIC_QC_UNSUPPORTED_NEED": "unsupported_substantive_inference",
    "SEMANTIC_QC_RESEARCHER_INFERENCE_AS_USER_VOICE": "unsupported_substantive_inference",
    "SEMANTIC_QC_RELATION_DOUBT": "unsupported_substantive_inference",
}


def category_of(issue: dict, tier: str | None = None) -> str | None:
    """The risk category of one issue (None = not in the registry: it keeps its existing route). A reported conflict is
    moderate or high by its B1-GEN7 level when that is known."""
    if is_mandatory(issue):
        return "mandatory_risk"
    code = issue.get("code")
    if code == "AGENT_REPORTED_CONFLICT" and tier == "high":
        return "high_or_unresolved_conflict"
    return CATEGORY_OF_CODE.get(code)


def route_of(issue: dict, tier: str | None = None) -> dict:
    cat = category_of(issue, tier)
    return {"category": cat, "route": ROUTES.get(cat) if cat else "existing route (not in the risk registry)"}


# ---------------------------------------------------------------------------------------------------------------
# GOV-03 convergence record
# ---------------------------------------------------------------------------------------------------------------
PROPOSED_CONVERGENCE = {"max_new_over_resolved": 1.0, "consecutive_non_converging_rounds": 2, "max_new_ids_per_round": 0}


def convergence_settings(config: dict | None) -> dict:
    c = settings(config).get("convergence")
    c = c if isinstance(c, dict) else {}
    return {k: c.get(k) for k in PROPOSED_CONVERGENCE}


def _ids_of(env: dict | None) -> set:
    env = env or {}
    out = {n.get("need_id") for n in env.get("needs") or [] if isinstance(n, dict)}
    out |= {r.get("requirement_id") for r in env.get("requirements") or [] if isinstance(r, dict)}
    out.discard(None)
    return out


def issue_keys(issues: list) -> list:
    return sorted({qc_rounds.identity(i) for i in issues if i.get("resolution") == "open" and i.get("severity") != "info"})


def convergence_record(st: dict, gate: str, version, issues: list, env: dict | None, config: dict | None) -> dict:
    """New / repeated / resolved issue keys and new UR / DR ids of this checked version against the previous checked
    version of the gate; the consecutive non-converging rounds only where the researcher set a threshold. Idempotent per
    version (a re-check of the same version replaces its own entry)."""
    book = st.setdefault("gov_convergence", {}).setdefault(gate, {})
    keys, ids = issue_keys(issues), sorted(_ids_of(env))
    ver = int(version or 0)
    earlier = sorted(int(v) for v in book if v.isdigit() and int(v) < ver)
    prev = book.get(str(earlier[-1])) if earlier else None
    th = convergence_settings(config)
    rec = {"version": version, "previous_version": earlier[-1] if earlier else None, "open_keys": len(keys),
           "thresholds": th, "thresholds_active": any(v is not None for v in th.values()),
           "proposal_not_active": dict(PROPOSED_CONVERGENCE)}
    if prev is None:
        rec.update(new=len(keys), repeated=0, resolved=0, new_ids=[], new_keys=list(keys), non_converging=False,
                   consecutive_non_converging=0)
    else:
        pk = set(prev["keys"])
        new, rep, res = sorted(set(keys) - pk), sorted(set(keys) & pk), sorted(pk - set(keys))
        new_ids = sorted(set(ids) - set(prev["ids"]))
        bad = False
        if th["max_new_over_resolved"] is not None and len(new) > th["max_new_over_resolved"] * len(res):
            bad = True
        if th["max_new_ids_per_round"] is not None and len(new_ids) > th["max_new_ids_per_round"]:
            bad = True
        streak = (prev.get("consecutive_non_converging", 0) + 1) if bad else 0
        rec.update(new=len(new), repeated=len(rep), resolved=len(res), new_ids=new_ids, new_keys=new,
                   non_converging=bad, consecutive_non_converging=streak)
    book[str(version)] = {"keys": keys, "ids": ids, "consecutive_non_converging": rec["consecutive_non_converging"]}
    return rec


def convergence_stop(st: dict, gate: str, config: dict | None) -> str | None:
    """A reason to stop the automatic revision, only when the researcher set `consecutive_non_converging_rounds`."""
    n = convergence_settings(config)["consecutive_non_converging_rounds"]
    if n is None:
        return None
    book = (st.get("gov_convergence") or {}).get(gate) or {}
    if not book:
        return None
    last = book[str(max(int(v) for v in book if v.isdigit()))]
    if last.get("consecutive_non_converging", 0) >= int(n):
        return (f"convergence: {last['consecutive_non_converging']} consecutive non-converging rounds "
                f"(researcher-set limit {n})")
    return None


# ---------------------------------------------------------------------------------------------------------------
# GOV-02 gate release record
# ---------------------------------------------------------------------------------------------------------------
def upstream_carried(st: dict, gate: str) -> list:
    """Warnings carried at EARLIER gates, listed again (latest attempt per code / subject)."""
    order = ("G1", "G2", "G3", "G4")
    out = {}
    for g in order[:order.index(gate)] if gate in order else []:
        for _iid, c in sorted(((st.get("gov_carried") or {}).get(g) or {}).items()):
            k = (g, str(c.get("code")), str(c.get("subject")))
            if k not in out or (c.get("attempt") or 0) >= (out[k].get("attempt") or 0):
                out[k] = {"gate": g, "code": c.get("code"), "subject": c.get("subject"), "attempt": c.get("attempt"),
                          "rule": c.get("rule"), "reason": c.get("reason"), "accepted_by_person": False,
                          "status": "unresolved limitation carried at an earlier gate"}
    return [out[k] for k in sorted(out)]


def disposition(issue: dict, routing: dict) -> str:
    iid = issue["issue_id"]
    res, sev = issue.get("resolution"), issue.get("severity")
    if res == CARRIED:
        return "carried_warning"
    if res == "waived_by_human":
        return "waived_by_a_person"
    if res == "informational" or sev == "info":
        return "informational"
    if sev == "return":
        return "returned_to_domain_agent"
    if iid in set(routing.get("isolated_issue_ids") or []):
        return "isolated_and_escalated"
    if iid in set(routing.get("support_findings_held_for_a_person") or []):
        return "held_for_a_person_after_revision"
    if iid in set(routing.get("waiting_for_related_revision") or []):
        return "waiting_for_a_related_revision"
    return "open_for_a_person" if sev == "escalate" else "open_" + str(sev)


def check_invariants(report: dict, config: dict | None) -> list:
    """Violations of GOV-02 / GOV-04 in a routed report (empty = none): a blocking or mandatory issue carried forward."""
    return [f"{i.get('code')}|{i.get('subject')}: a blocking / mandatory issue was carried forward"
            for i in report.get("issues") or []
            if i.get("resolution") == CARRIED and (is_blocking(i, config) or is_mandatory(i))]


def release_record(st: dict, gate: str, report: dict, config: dict | None, convergence: dict | None) -> dict:
    routing = (report.get("summary") or {}).get("r3_b1_general_routing") or {}
    tiers = routing.get("conflict_levels") or {}
    rows = []
    for i in report.get("issues") or []:
        if i.get("resolution") == "informational" or i.get("severity") == "info":
            continue
        d = disposition(i, routing)
        blocking = is_blocking(i, config)
        rt = route_of(i, (tiers.get(i["issue_id"]) or {}).get("level"))
        if d == "carried_warning":
            why = ("non-blocking warning carried forward as an unresolved limitation (never accepted by a person); "
                   "listed again at every later gate")
        elif d == "isolated_and_escalated":
            why = "per-issue limit reached: isolated and escalated to a person; the other issues continue"
        elif d == "returned_to_domain_agent":
            why = "returned to the responsible domain agent within the per-issue limit; the independent QC re-checks"
        elif blocking:
            why = "blocking: must be corrected, excluded or resolved in an authorized review; not carried forward"
        else:
            why = "non-blocking and open: a person may accept it or it is revised"
        rows.append({"issue_id": i["issue_id"], "code": i["code"], "subject": i["subject"], "blocking": blocking,
                     "mandatory_review": is_mandatory(i), "disposition": d, "category": rt["category"],
                     "route": rt["route"], "justification": why})
    open_blocking = [r for r in rows if r["blocking"] and r["disposition"] != "waived_by_a_person"]
    decision = report.get("decision")
    n_carried = sum(1 for r in rows if r["disposition"] == "carried_warning")
    if decision == "pass":
        just = (f"pass: no blocking issue is open; {n_carried} non-blocking warning(s) carried with their rule and "
                "reason (listed here and again at every later gate)")
    elif decision == "return_to_domain_agent":
        just = "return: at least one issue is revised by its domain agent within its per-issue limit"
    else:
        just = (f"{decision}: {len(open_blocking)} blocking issue(s) need a person's correction, exclusion or authorized "
                "review; none is carried forward")
    return {"rule": RULE_ID, "criteria_version": CRITERIA_VERSION, "criteria_is_a_proposal": True, "gate": gate,
            "decision": decision, "justification": just, "blocking_open": open_blocking,
            "non_blocking": [r for r in rows if not r["blocking"]],
            "mandatory_review_items": [r for r in rows if r["mandatory_review"]],
            "isolated_concerns": routing.get("isolated_concerns") or {},
            "upstream_carried": upstream_carried(st, gate), "convergence": convergence,
            "accepted_by_person": False, "recorded_at": now_iso()}


def refresh_gate_items(report: dict) -> None:
    """Recompute the gate items from the routed issues (a carried or revised issue no longer keeps its item 'open');
    adds `carried_issues` so a carried warning stays visible."""
    summ = report.get("summary") or {}
    if "gate_items" not in summ:
        return
    from . import rules_v0107
    items = rules_v0107.gate_items_summary(report["gate_id"], report["issues"])
    if items is None:
        return
    for it in items:
        it["carried_issues"] = sum(1 for i in report["issues"] if i.get("resolution") == CARRIED
                                   and rules_v0107.gate_item(report["gate_id"], i["code"]) == it["item_id"])
    summ["gate_items"] = items
