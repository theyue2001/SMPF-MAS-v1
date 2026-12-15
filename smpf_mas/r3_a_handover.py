"""Condition A's pre-registered handover R-A1 (engine 0.28.0; researcher's choice in the build14 review, recorded as
RD-R3-CC05 on 2026-12-03 together with the CC05 registration sheet).

Within the unchanged D-19 budget A still revises every open issue. When the C-8 budget is used up (D04 decision
BUDGET) and every open issue falls in tier T5 (non-blocking classification uncertainty) or T6 (advisory), A hands
over to the next step instead of stopping; each of those issues stays an unresolved limitation, judged by A's own
self-check, never independently checked and never accepted by a person. Any T1-T4 issue, or any code outside this
table, keeps the current stop. S1 / S3 / cycle stops are not touched (R-A1 names budget exhaustion only).

Opt-in per run: `r3_a_handover: "R-A1"` in an `r3_ruleset` v1 / v2 config. A config without the key behaves exactly as
engine 0.27.1, so the earlier builds stay reproducible. B1, D-19 and every budget are unchanged.

The tier of an issue is fixed by its code (A never chooses it). The table is the consolidated report's section 2.4
as approved. `OTHER`: the researcher chose (a) (RD-R3-D17-20261203): T6 together with the agent rule that OTHER is
never used for evidence-fidelity, core, safety or privacy problems. That rule is in the v3 agent rules, so OTHER is T6
in an `r3_ruleset: v3` run and still blocks in a v1 / v2 run, whose agents never saw the rule. Engine 0.29.0 adds
P-4's R3_COUNTEREVIDENCE_REMOVED to T2 (evidence fidelity).
"""
from __future__ import annotations

RULE_ID = "R-A1"
RULE_ID_2 = "R-A2"  # engine 0.33.0 (candidate, DEVELOPMENT; researcher's instruction of 2026-12-15): see the module notes
CONFIG_KEY = "r3_a_handover"

T2_EVIDENCE = frozenset({"R3_UR_CLAIM_UNSUPPORTED", "R3_UR_CLAIM_PARTIALLY_SUPPORTED", "R3_UR_MAPPING_INCOMPLETE",
                         "R3_UR_QUOTE_INVALID", "R3_CRITERION_WORDING_UNSUPPORTED", "R3_DESIGN_INFERENCE_UNAUTHORIZED",
                         "EVIDENCE_DOES_NOT_SUPPORT", "UNSUPPORTED_NEED", "RESEARCHER_INFERENCE_AS_USER_VOICE",
                         "R3_COUNTEREVIDENCE_UNHANDLED", "R3_COUNTEREVIDENCE_REMOVED"})
T3_CORE = frozenset({"R3_CORE_UNDETERMINED", "R3_CORE_NEED_MISSING", "R3_COVERAGE_CORE_GAP",
                     "R3_COVERAGE_CORE_PARTIAL"})
T4_SAFETY = frozenset({"R3_ASSUMPTION_MATERIAL_UNRESOLVED", "R3_HARM_TAG_MISSING", "R3_CONFLICT_HIGH",
                       "R3_CONFLICT_SEVERITY_FLOOR", "ROOF_HIGH_RISK", "SAFEGUARD_INADEQUATE", "SAFEGUARD_UNCLEAR"})
T4_PREFIX = "R3_SAFETY_REVIEW_"
T5_CLASSIFICATION = frozenset({"CLASSIFICATION_DOUBT"})
T6_ADVISORY = frozenset({"COMPOUND_NEED", "DUPLICATE_MEANING", "SOLUTION_AS_NEED", "VAGUE_REQUIREMENT",
                         "RELATION_DOUBT", "SOC_RATIONALE_WEAK", "SOC_DERIVED_FROM_CATEGORY", "R3_COVERAGE_GAP"})
OTHER_A = frozenset({"OTHER"})  # report section 2.4 (a): T6 where the agent rule restricts it (v3), else it blocks
HANDOVER_TIERS = ("T5", "T6")
STOP_DECISIONS_RA2 = ("BUDGET", "S1", "T02", "T03")
ISOLATABLE_TIERS = ("T1", "T4")  # engine 0.34.0 (R-A2): handed over only as isolated items, see decide()
HANDOVER_TIERS_RA2 = ("T2", "T3", "T5", "T6")  # R-A2: evidence-fidelity (T2) and core (T3) issues are handed over too

BASIS = ("pre-registered handover rule R-A1 (tier T5 / T6 after the C-8 budget): A's own self-check judgement, "
         "not independently checked, not accepted by a person")
BASIS_ZH = "事前登記的交棒規則 R-A1（預算用完時只剩 T5／T6）：A 自判，未經獨立檢核，未經人接受"
BASIS_RA2 = ("candidate handover rule R-A2 (self-revision stopped by budget, stagnation or cycle; a T1 / T4 issue is isolated with its items): "
             "A's own self-check judgement, not independently checked, not accepted by a person")
BASIS_RA2_ZH = "候選交棒規則 R-A2（自我修訂因上限、停滯或循環而停止；T1／T4 議題連同其項目隔離）：A 自判，未經獨立檢核，未經人接受"


def enabled(config: dict | None) -> bool:
    from . import r3_gov
    return (config or {}).get(CONFIG_KEY) in (RULE_ID, RULE_ID_2) and r3_gov.is_v1(config)


def is_ra2(config: dict | None) -> bool:
    """R-A2 (engine 0.33.0): stopping the self-revision never ends the analysis by itself."""
    from . import r3_gov
    return (config or {}).get(CONFIG_KEY) == RULE_ID_2 and r3_gov.is_v1(config)


def version_rule(config: dict | None) -> bool:
    """Engine 0.35.0: at a stop of the self-revision A uses the latest version that meets the cap and the existing
    execution conditions (config `r3_a_last_valid_version: true`, with R-A2)."""
    return is_ra2(config) and (config or {}).get("r3_a_last_valid_version") is True


def handover_decisions(config: dict | None) -> tuple:
    """The D04 decisions at which A may hand over instead of stopping: R-A1 the budget only; R-A2 every stop of the
    self-revision (budget, S1 semantic cycle, T02 stagnation, T03 content cycle)."""
    return STOP_DECISIONS_RA2 if is_ra2(config) else ("BUDGET",)


def rule_id(config: dict | None) -> str:
    return RULE_ID_2 if is_ra2(config) else RULE_ID


def tier(code: str | None, config: dict | None = None) -> str:
    """T1-T6 of report section 2.4; OTHER_UNRESTRICTED (OTHER outside a v3 run) and UNLISTED block like T1-T4."""
    from . import r3_audit, r3_v3
    c = str(code or "")
    if c in T2_EVIDENCE:
        return "T2"
    if c in T3_CORE:
        return "T3"
    if c in T4_SAFETY or c.startswith(T4_PREFIX):
        return "T4"
    if c == "SCHEMA_INVALID" or c in r3_audit.NON_WAIVABLE:
        return "T1"
    if c in T5_CLASSIFICATION:
        return "T5"
    if c in T6_ADVISORY:
        return "T6"
    if c in OTHER_A:
        return "T6" if r3_v3.is_v3(config) else "OTHER_UNRESTRICTED"
    return "UNLISTED"


def subject_items(subject, valid: set) -> list:
    """The UR / DR ids an issue subject names ("DR07", "DR13|UR13", "roof:DR12~DR13"); [] when it names none."""
    sub = str(subject or "")
    if sub.startswith("roof:"):
        parts = sub[5:].split("~")
    else:
        parts = [sub.split("|")[0]]
    return [x for x in parts if x in valid]


def decide(issues: list, config: dict | None = None, valid_ids: set | None = None) -> dict:
    """{allowed, tiers {issue_key: tier}, blocking [issue_key]} for the open issues at a stop decision. R-A1: tiers
    T5 / T6 only. R-A2: T2 / T3 / T5 / T6 are handed over; engine 0.34.0: a T1 (non-waivable schema / audit) or T4
    (safety, privacy, accessibility, material assumptions) issue that names identifiable UR / DR items is handed over
    too, to be ISOLATED with those items (`safety_isolation`) - the dependency check decides afterwards whether the
    remaining steps can run. A T1 / T4 issue that names no item, an unlisted code and OTHER outside a v3 run still stop:
    nothing can be isolated, so nothing downstream is valid."""
    ra2 = is_ra2(config)
    ok = HANDOVER_TIERS_RA2 if ra2 else HANDOVER_TIERS
    tiers = {i["issue_key"]: tier(i.get("code"), config) for i in issues}
    blocking = []
    for i in issues:
        t = tiers[i["issue_key"]]
        if t in ok:
            continue
        if ra2 and t in ISOLATABLE_TIERS and valid_ids is not None and subject_items(i.get("subject"), valid_ids):
            continue
        blocking.append(i["issue_key"])
    return {"allowed": bool(tiers) and not blocking, "tiers": tiers, "blocking": sorted(blocking)}


def valid_ids_of(stage: str, env: dict | None) -> set:
    if stage == "stage1":
        return {n.get("need_id") for n in (env or {}).get("needs") or [] if isinstance(n, dict)}
    return {r.get("requirement_id") for r in (env or {}).get("requirements") or [] if isinstance(r, dict)}


def isolated_ids(stage: str, issues: list, tiers: dict, env: dict | None) -> dict:
    """Engine 0.34.0 (R-A2): {item id: [issue codes]} of the URs (stage 1) / DRs (stage 2) that an open T1 / T4 issue
    names. They stay in the record as UNRESOLVED mandatory limits (never accepted, never simulated) and are isolated
    from the calculations while the dependency check below allows the rest to run."""
    valid = valid_ids_of(stage, env)
    out: dict = {}
    for i in issues:
        if tiers.get(i["issue_key"]) not in ISOLATABLE_TIERS:
            continue
        for x in subject_items(i.get("subject"), valid):
            out.setdefault(x, []).append(str(i.get("code")))
    return {k: sorted(set(v)) for k, v in sorted(out.items())}


def impact_of(stage: str, ids, env: dict | None, needs: list | None = None) -> list:
    """What each isolated item touches (program-computed from the stored output): the URs it responds to, the roof /
    conflict pairs it sits in, and the calculations that read it."""
    env = env or {}
    rows = []
    for x in sorted(ids):
        if stage == "stage1":
            rows.append({"id": x, "touches_urs": [x], "touches_pairs": [],
                         "touches_calculations": ["Step 5 rating item", "QFD importance k", "every DR relation to it"]})
            continue
        req = next((r for r in env.get("requirements") or [] if r.get("requirement_id") == x), {})
        urs = sorted({rel.get("need_id") for rel in req.get("relations") or [] if (rel.get("strength") or 0) > 0}
                     | set(req.get("linked_need_ids") or []))
        pairs = sorted({"~".join(sorted((p["requirement_a"], p["requirement_b"])))
                        for k in ("roof", "dr_conflicts") for p in env.get(k) or []
                        if isinstance(p, dict) and x in (p.get("requirement_a"), p.get("requirement_b"))})
        rows.append({"id": x, "touches_urs": urs, "touches_pairs": pairs,
                     "touches_calculations": ["QFD column (h, Min-Max q)", "Step 10 rating item",
                                              "SOC cells", "multiplicative / additive rankings"]})
    return rows


def dependency_check(stage: str, env: dict | None, needs: list, gone: set, core: dict) -> dict:
    """Engine 0.34.0 (R-A2): with `gone` (T2 exclusions + isolated items) removed, can the remaining steps run on valid
    data? Stage 1: no core UR may be isolated. Stage 2: every remaining DR has a complete relation row over the active
    URs, every core UR keeps at least one remaining DR with a positive relation, and at least two DRs remain.
    Returns {ok, problems [{step, item, fix}]} - the blocking record when not ok."""
    problems = []
    if stage == "stage1":
        for u in sorted(gone):
            if core.get(u) is not False:
                problems.append({"step": "stage1_selfcheck", "item": u,
                                 "fix": f"{u} is a core (or core-undetermined) need with an open mandatory issue; it "
                                        "cannot be isolated without losing a core need"})
        return {"ok": not problems, "problems": problems}
    reqs = [r for r in (env or {}).get("requirements") or [] if isinstance(r, dict)
            and r.get("requirement_id") not in gone]
    need_ids = [n["need_id"] for n in needs]
    for r in reqs:
        given = {rel.get("need_id"): rel.get("strength") for rel in r.get("relations") or [] if isinstance(rel, dict)}
        miss = [u for u in need_ids if given.get(u) is None]
        if miss:
            problems.append({"step": "stage2_calc", "item": r.get("requirement_id"),
                             "fix": f"relation row incomplete after isolation (missing {', '.join(miss[:6])}); "
                                    "the QFD matrix must be complete over the active URs"})
    for u in need_ids:
        if core.get(u) is False:
            continue
        sup = [r.get("requirement_id") for r in reqs
               if any(rel.get("need_id") == u and (rel.get("strength") or 0) > 0
                      for rel in r.get("relations") or [] if isinstance(rel, dict))]
        if not sup:
            problems.append({"step": "stage2_calc", "item": u,
                             "fix": f"core need {u} has no remaining valid DR after isolating {sorted(gone)}; a DR "
                                    "that responds to it needs a resolved safeguard first"})
    if len(reqs) < 2:
        problems.append({"step": "stage2_calc", "item": "requirements",
                         "fix": f"{len(reqs)} valid DR(s) remain; the Min-Max normalisation needs at least two"})
    return {"ok": not problems, "problems": problems}


def excluded_ids(stage: str, issues: list, tiers: dict, env: dict | None) -> list:
    """R-A2: the URs (stage 1) or DRs (stage 2) that an open T2 (evidence-fidelity) issue names as its subject. Their
    claim or design is not supported by the evidence, so they are invalid inputs: they stay in the record, are listed
    as excluded and leave the calculations. Issues about other subjects (T3, T5, T6, a coverage gap) exclude nothing."""
    if stage == "stage1":
        valid = {n.get("need_id") for n in (env or {}).get("needs") or [] if isinstance(n, dict)}
    else:
        valid = {r.get("requirement_id") for r in (env or {}).get("requirements") or [] if isinstance(r, dict)}
    out = set()
    for i in issues:
        if tiers.get(i["issue_key"]) != "T2":
            continue
        subject = str(i.get("subject") or "").split("|")[0]
        if subject in valid:
            out.add(subject)
    return sorted(out)


def limitations(issues: list, tiers: dict, config: dict | None = None) -> list:
    basis = BASIS_RA2 if is_ra2(config) else BASIS
    return [{"issue_key": i["issue_key"], "code": i.get("code"), "subject": i.get("subject"),
             "tier": tiers[i["issue_key"]], "source": i.get("source"), "message": str(i.get("message") or "")[:500],
             "evidence_ids": list(i.get("evidence_ids") or []), "basis": basis}
            for i in sorted(issues, key=lambda x: x["issue_key"])]


def run_limitations(self_check: dict | None) -> list:
    """Every R-A1 limitation of one A run, in stage order (for the release record, X05 note and workbook)."""
    out = []
    for stage, led in sorted((self_check or {}).items()):
        h = (led or {}).get("handover") or {}
        out += [dict(x, stage=stage) for x in h.get("limitations") or []]
    return out


def run_exclusions(self_check: dict | None) -> list:
    """Every item A excluded as invalid input (R-A2), in stage order, for the release record and the exports."""
    out = []
    for stage, led in sorted((self_check or {}).items()):
        h = (led or {}).get("handover") or {}
        out += [{"stage": stage, "id": x, "rule": h.get("rule"), "trigger": h.get("trigger")}
                for x in h.get("excluded") or []]
    return out


def is_ra2_limitations(lim: list) -> bool:
    return any(str(x.get("basis") or "") == BASIS_RA2 for x in lim or [])


def run_isolations(self_check: dict | None) -> list:
    """Engine 0.34.0: every item A isolated with an open T1 / T4 (mandatory) issue, in stage order, with what it touches
    and the dependency result of its stage (for the release record, the diagnostic Quality House and the workbook)."""
    out = []
    for stage, led in sorted((self_check or {}).items()):
        h = (led or {}).get("handover") or {}
        dep = h.get("dependency") or {}
        out += [dict(x, stage=stage, dependency_ok=dep.get("ok")) for x in h.get("isolated") or []]
    return out
