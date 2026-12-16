"""T2 (HIL reduction plan P1): one review package per gate check, and expansion of the researcher's reply.

Presentation only. Nothing here writes memory, edits a report, creates a waiver, records a decision or
calls an agent; inputs are never mutated. Grouping is for reading: every issue keeps its own issue_id,
evidence_ids and audit trail, and the reply is expanded into one *draft* decision per issue named on
screen (never submitted). No option is pre-selected, nothing is accepted because a similar issue was
accepted earlier, and L3 (researcher-only) issues are never offered in a tick-all area.
"""
from __future__ import annotations

import copy

from . import authority, dr_review, issue_groups, r3_b1_general

PACKAGE_VERSION = "decision_package.v1"
OPTION_IDS = ("keep_and_record", "revise", "researcher_only")
RESEARCHER_ENGINE_DECISIONS = ("provide_input", "explicitly_not_evaluate", "pause")
REVISION_PATH = {
    "G1": "G1 targeted adjudication (request_revision, revision_scope=targeted)",
    "G2": "G2 targeted revision E-1 (a roof correlation decision must stand alone: RD-E1R-20261110)",
    "G3": "request_revision to stage3 (SOC re-evaluation)",
    "G4": None,
}


class ReplyError(ValueError):
    """The reply does not match the package on screen; nothing is expanded."""


def _decision_summary(rec: dict, applies: bool, basis: str, source: str) -> dict:
    return {"source": source, "request_id": rec.get("request_id"), "decided_at": rec.get("decided_at"),
            "decision": rec.get("decision"), "channel": rec.get("channel"), "reviewer_role": rec.get("reviewer_role"),
            "applies": applies, "basis": basis}


def _priors(issue: dict, decisions: list[dict], waivers: dict) -> list[dict]:
    """Earlier decisions for this issue. 'applies' only when the issue_id is the same: the id embeds the
    content hash, so the same id = same content (existing content-bound rule)."""
    out = []
    iid = issue["issue_id"]
    for d in decisions or []:
        if iid in (d.get("issue_ids") or []):
            out.append(_decision_summary(d, True, "same issue_id (id embeds the content hash): same content", "decision"))
    w = (waivers or {}).get(iid)
    if w:
        out.append(_decision_summary(dict(w, decision="accept"), True,
                                     "waiver bound to this issue_id (same content)", "waiver"))
    for wid, w in sorted((waivers or {}).items()):
        if wid != iid and w.get("code") == issue.get("code") and w.get("subject") == issue.get("subject"):
            out.append(_decision_summary(dict(w, decision="accept"), False,
                                         "same code and subject but a different issue_id: the content changed after the "
                                         "earlier decision, so it does not carry over (shown for context only)", "waiver"))
    return out


def _available_options(issue: dict, level, allowed: list | None) -> dict:
    """option_id -> {"available": bool, "reason": str|None} for one issue (never a default)."""
    def ok(decision):
        return allowed is None or decision in allowed

    keep = bool(issue.get("waivable")) and ok("accept")
    revise = ok("request_revision")
    res = [d for d in RESEARCHER_ENGINE_DECISIONS if ok(d)]
    if issue.get("requires_input") is None and "provide_input" in res:
        res.remove("provide_input")
    return {
        "keep_and_record": {"available": keep, "reason": None if keep else
                            ("not waivable" if not issue.get("waivable") else "accept is not allowed for this request")},
        "revise": {"available": revise, "reason": None if revise else "request_revision is not allowed for this request"},
        "researcher_only": {"available": bool(res), "reason": None if res else "no researcher decision allowed",
                            "engine_decisions": res},
    }


def _group_options(gate: str, members: list[dict]) -> list[dict]:
    opts = []
    for oid, label, effect in (
            ("keep_and_record", "維持並記錄（接受）", "engine decision 'accept'; recorded per issue; bound to the content shown"),
            ("revise", "修訂（走既有路徑）", REVISION_PATH.get(gate) or "no revision path at this gate"),
            ("researcher_only", "研究者專屬決定", "provide_input / explicitly_not_evaluate / pause, chosen explicitly per issue")):
        avail = [m["options_available"][oid]["available"] for m in members]
        opts.append({"option_id": oid, "label": label, "effect": effect,
                     "available_for_all": all(avail), "available_for": [m["issue_id"] for m in members
                                                                          if m["options_available"][oid]["available"]],
                     "selected": False})
    return opts


def _l3_observations(l3_issues: list[dict]) -> list[dict]:
    """Report-only remarks on researcher-only items. Nothing is proposed or changed."""
    by_code: dict[str, list[dict]] = {}
    for i in l3_issues:
        by_code.setdefault(i["code"], []).append(i)
    obs = []
    for code in sorted(by_code):
        items = by_code[code]
        o = {"code": code, "count": len(items), "issue_ids": [i["issue_id"] for i in items],
             "not_waivable": sum(1 for i in items if not i.get("waivable")),
             "requires_input": sorted({i["requires_input"] for i in items if i.get("requires_input")}),
             "note": "researcher-only: decided issue by issue; the system only reports it"}
        if code == "SOC_ABSTAIN" and o["not_waivable"]:
            o["note"] += ("; SOC_ABSTAIN cannot be accepted (waivable=false). Insufficient SOC information keeps the DR "
                          "SOC-unassessed with its review open: request_revision target stage3 (re-evaluation), a human "
                          "SOC rating review where the run allows it, or supplementary authorised evidence. "
                          "explicitly_not_evaluate is a design-scope decision (RD-G3EXCL-20261113: the DR leaves the G2 "
                          "set and G2 is re-checked without it; SOC_EXCLUDED_REQUIRES_G2_REVISION remains only as a guard for a DR "
                          "still in the G2 set); under CSI-0.1 it needs an exclusion_basis (design_scope / "
                          "project_constraint / duplicate_or_invalid) and SOC insufficiency is not one")
        obs.append(o)
    return obs


def _flagged_by(code: str, subject: str | None) -> str:
    """Who raised an issue (for reading only: the raw issues stay as they are, each with its own id)."""
    if code.startswith("SEMANTIC_QC_"):
        return "quality_checker (independent semantic QC)"
    if code == r3_b1_general.CONFLICT_CODE:
        return f"{subject} (reported conflict)"
    if r3_b1_general.is_flag(code):
        return "domain agent (its own flag)"
    return "engine check (deterministic)"


def _suggest(level: str, members: list[dict]) -> dict:
    """A non-binding pointer to one of the existing options. Never pre-selected, never applied, never 'accept' for an
    issue that cannot be accepted; the researcher's own rationale is still required (expand_reply)."""
    def every(oid):
        return all(m["options_available"].get(oid, {}).get("available") for m in members)

    major = [m for m in members if not m["waivable"] or m["severity"] in ("return", "blocked")
             or not r3_b1_general.is_minor_code(m["code"])
             or (m["code"] == r3_b1_general.CONFLICT_CODE and r3_b1_general.conflict_kind(m) == "evidence_contradiction")]
    if level == "L3":
        oid, why = "researcher_only", "researcher-only issue (authority table): decided one by one by the researcher"
    elif major and every("revise"):
        oid, why = "revise", ("the group holds an evidence-support, evidence-fidelity, evidence-contradiction, core, safety "
                              "or non-waivable issue: it is not kept as a limitation; revise it through the existing "
                              "path (for a conflict: the targeted adjudication, where the researcher rules on it)")
    elif not major and every("keep_and_record"):
        oid, why = "keep_and_record", ("only general findings, agent flags or reported conflicts, with no major issue open "
                                       "on the same items: recording them as limitations is the same route B1-GEN2 takes "
                                       "without asking; a revision remains possible")
    elif every("revise"):
        oid, why = "revise", "accept is not available for every member; revise through the existing path"
    else:
        oid, why = "researcher_only", "no common option for every member; decide issue by issue"
    return {"option_id": oid, "reason": why, "binding": False, "preselected": False,
            "note": "a pointer for reading; the decision, its rationale and the issue ids are the researcher's own"}


def _brief(g: dict, members: list[dict], report: dict, qc_records: list[dict], level: str) -> dict:
    """Presentation-only handling summary of one group: the items, the evidence, why each issue is open, what the
    agents / QC already did, and a non-binding suggested path (T2 / 0.39.0)."""
    refs = set(g["urs"]) | set(g["drs"]) | set(g["evidence_ids"])
    carried = [i for i in report.get("issues") or [] if i.get("resolution") == "carried_forward"
               and refs & r3_b1_general.refs_of(i)]
    routing = (report.get("summary") or {}).get("r3_b1_general_routing") or {}
    done = [r for r in qc_records if r.get("gate_id") in (None, report.get("gate_id"))
            and r.get("status") == "completed"]
    return {
        "items": {"urs": list(g["urs"]), "drs": list(g["drs"])},
        "evidence_ids": list(g["evidence_ids"]),
        "reasons": [{"issue_id": m["issue_id"], "code": m["code"], "raised_by": _flagged_by(m["code"], m["subject"]),
                     "basis": m["basis"]} for m in members],
        "agent_handling": {
            "semantic_qc_reviews_completed": len(done),
            "gate_attempt": report.get("attempt"),
            "returned_to_domain_agent": routing.get("returned") or [],
            "related_carried_forward": [{"issue_id": i["issue_id"], "code": i["code"], "subject": i["subject"]}
                                        for i in carried],
            "budget_at_check": routing.get("budget"), "stop_reasons": routing.get("stop_reasons") or [],
            "note": "carried_forward = recorded as an unresolved limitation by the system; nobody accepted it"},
        "suggested_decision": _suggest(level, members),
        "raw_judgements_kept": "every issue above keeps its own id, code, message and evidence ids in `members`",
    }


def build_package(report: dict, qc_records: list[dict] | None, prior_decisions: list[dict] | None,
                  waivers: dict | None, *, allowed_decisions: list | None = None, table: dict | None = None) -> dict:
    """Review package for one gate report (pure; inputs are copied, never changed)."""
    report = copy.deepcopy(report)
    qc_records = copy.deepcopy(qc_records or [])
    decisions = copy.deepcopy(prior_decisions or [])
    waivers = copy.deepcopy(waivers or {})
    table = table if table is not None else authority.load_table()
    gate = report.get("gate_id")

    open_by_level: dict = {"L1": [], "L2": [], "L3": []}
    # engine 0.8.0 (CSI-0.1 P0-7): an accepted (waived) issue is an approved non-blocking exception, never "resolved";
    # "resolved" is kept for any other non-open state a later engine may add
    excluded = {"informational": [], "approved_exception": [], "resolved": [], "ungraded": []}
    for i in report.get("issues") or []:
        res = i.get("resolution")
        if res == "informational":
            excluded["informational"].append(i["issue_id"])
        elif res == "waived_by_human":
            excluded["approved_exception"].append(i["issue_id"])
        elif res == "carried_forward":  # 0.38.0 B1-GEN1: an unresolved limitation, never "resolved"
            excluded.setdefault("carried_forward", []).append(i["issue_id"])
        elif res != "open":
            excluded["resolved"].append(i["issue_id"])
        else:
            t = authority.triage(i, table)
            if t["level"] is None:
                excluded["ungraded"].append(i["issue_id"])
            else:
                i["_t"] = t
                open_by_level[t["level"]].append(i)

    groups = []
    for level in ("L2", "L3", "L1"):                      # L2 batchable first, then researcher-only, then mechanical
        for n, g in enumerate(issue_groups.group_issues(open_by_level[level]), 1):
            members = []
            for i in g["issues"]:
                t = i.pop("_t")
                priors = _priors(i, decisions, waivers)
                applying = [p for p in priors if p["applies"]]
                members.append({
                    "issue_id": i["issue_id"], "code": i["code"], "severity": i["severity"], "subject": i["subject"],
                    "message": i.get("message"), "waivable": i.get("waivable"), "requires_input": i.get("requires_input"),
                    "evidence_ids": list(i.get("evidence_ids") or []), "level": t["level"], "rule_id": t["rule_id"],
                    "basis": t["basis"], "prior_decisions": priors,
                    "folded": bool(applying), "requires_confirmation": bool(applying),
                    "options_available": _available_options(i, level, allowed_decisions) if level != "L1" else {},
                })
            human = level != "L1"
            groups.append({
                "group_id": f"P-{level}-{n}", "source_group_id": g["group_id"], "level": level,
                "batchable": level == "L2",             # tick-all only for L2; L3 is per issue; L1 has no human decision
                "needs_human_decision": human,
                "issue_ids": [m["issue_id"] for m in members], "drs": g["drs"], "urs": g["urs"],
                "evidence_ids": g["evidence_ids"], "shared": g["shared"],
                "members": members,
                "options": _group_options(gate, members) if human else [],
                "folded": bool(members) and all(m["folded"] for m in members),
                "requires_confirmation": any(m["requires_confirmation"] for m in members),
                "note": None if human else "mechanical: handled by the existing return / re-run / recompute path; no research decision",
            })
            if human:
                groups[-1]["brief"] = _brief(groups[-1], members, report, qc_records, level)

    l3 = [m for g in groups if g["level"] == "L3" for m in g["members"]]
    # engine 0.42.1: an index of the same members by owner DR (reading aid for the central DR review; adds no decision,
    # changes no group, and every issue still appears once, in its group, with its own options)
    dr_index: dict = {}
    for g in groups:
        for m in g["members"]:
            owner, _ = dr_review.owner_of(m)
            dr_index.setdefault(owner or "-", []).append({"issue_id": m["issue_id"], "group_id": g["group_id"],
                                                          "level": g["level"]})
    return {
        "package_version": PACKAGE_VERSION, "authority_table_version": table["version"],
        "gate": gate, "attempt": report.get("attempt"), "report_decision": report.get("decision"),
        "groups": groups,
        "dr_index": {k: dr_index[k] for k in sorted(dr_index)},
        "excluded": excluded,
        "l3_observations": _l3_observations(l3),
        "qc_context": [{"review_run": r.get("review_run"), "scope": r.get("scope"), "status": r.get("status"),
                        "trigger": r.get("trigger"), "subject_ref": r.get("subject_ref"),
                        "coverage_complete": (r.get("coverage") or {}).get("complete"),
                        "findings": len(r.get("findings") or [])}
                       for r in qc_records if r.get("gate_id") in (None, gate)],
        "rules": ["presentation only: no decision, waiver or memory write is produced",
                  "no option is pre-selected", "L3 issues are decided one by one", "unnamed issues are never expanded"],
    }


def package_issue_ids(package: dict) -> list[str]:
    """Every issue_id the package accounts for (groups + excluded), for completeness checks."""
    ids = [i for g in package["groups"] for i in g["issue_ids"]]
    for v in package["excluded"].values():
        ids += v
    return ids


def expand_reply(package: dict, reply: dict) -> list[dict]:
    """Per-issue draft decisions from a researcher reply. Applies a choice only to the issue_ids it names
    (which must be on screen in that group); drafts are never submitted. Raises ReplyError on any mismatch."""
    package = copy.deepcopy(package)
    reply = copy.deepcopy(reply)
    by_group = {g["group_id"]: g for g in package["groups"]}
    seen: dict[str, str] = {}
    drafts = []
    for n, ch in enumerate(reply.get("choices") or [], 1):
        where = f"choice {n}"
        g = by_group.get(ch.get("group_id"))
        if g is None:
            raise ReplyError(f"{where}: unknown group {ch.get('group_id')!r}")
        if not g["needs_human_decision"]:
            raise ReplyError(f"{where}: {g['group_id']} is mechanical (L1); it takes no research decision")
        ids = ch.get("issue_ids")
        if not isinstance(ids, list) or not ids:
            raise ReplyError(f"{where}: name the issue_ids this choice applies to")
        if len(set(ids)) != len(ids):
            raise ReplyError(f"{where}: an issue_id is listed twice")
        if g["level"] == "L3" and len(ids) != 1:
            raise ReplyError(f"{where}: L3 (researcher-only) issues are decided one at a time")
        oid = ch.get("option_id")
        if oid not in OPTION_IDS:
            raise ReplyError(f"{where}: unknown option {oid!r}")
        if not str(ch.get("rationale") or "").strip():
            raise ReplyError(f"{where}: a rationale in the researcher's own words is required")
        members = {m["issue_id"]: m for m in g["members"]}
        for iid in ids:
            if iid not in members:
                raise ReplyError(f"{where}: {iid} is not a member of {g['group_id']}")
            if iid in seen:
                raise ReplyError(f"{where}: {iid} already has a decision in {seen[iid]}")
            seen[iid] = where
            m = members[iid]
            if not m["options_available"][oid]["available"]:
                raise ReplyError(f"{where}: option {oid} is not available for {iid} "
                                 f"({m['options_available'][oid]['reason']})")
            engine = {"keep_and_record": "accept", "revise": "request_revision"}.get(oid)
            if oid == "researcher_only":
                engine = ch.get("engine_decision")
                if engine not in m["options_available"][oid]["engine_decisions"]:
                    raise ReplyError(f"{where}: researcher_only needs engine_decision in "
                                     f"{m['options_available'][oid]['engine_decisions']}")
            drafts.append({
                "issue_id": iid, "group_id": g["group_id"], "gate": package["gate"], "attempt": package["attempt"],
                "decision": engine, "option_id": oid, "rationale": ch["rationale"].strip(),
                "input": ch.get("input"), "status": "draft", "submitted": False, "auto_waiver": False,
                "issue_snapshot": {"code": m["code"], "subject": m["subject"], "evidence_ids": list(m["evidence_ids"]),
                                   "level": m["level"]},
                "confirms_prior_decision": [p for p in m["prior_decisions"] if p["applies"]],
            })
    return drafts
