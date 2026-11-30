"""One issue registry for both deliverables (engine 0.9.0, RD-QF-20261119 P0-02 / P2).

Built read-only from the run's own history (every gate report, human request, decision, waiver and G1 adjudication)
plus the current integrity validation. Each issue has a stable ID that does not change when the subject's content
changes, its gate and affected UR/DR, the original problem and source, severity and blocking status, the proposed
correction where one was recorded, the before/after change record taken from the stored output versions, the human
decision, the revalidation result and a final status:

  resolved_verified    the subject's content changed after a recorded correction request (human decision or agent
                       return) and the next check of the same gate no longer found the issue, and today's integrity
                       check does not find it either
  approved_exception   a person explicitly accepted it and the rule allows that (waivable, not a confirmed error)
  unresolved           still open, accepted although not waivable, or still detected by the current integrity check
  closure_unverified   no longer detected, but no documented correction (content unchanged, the subject was removed,
                       or the finding simply did not recur); never counted as repaired

Nothing is invented: a historical issue without a stored before/after change stays closure_unverified.
Colour classes (same in Excel and PDF): red = confirmed error, yellow = requires review, none = no identified issue.
"""
from __future__ import annotations

import re

from . import csi
from .integrity import CODES as IC_CODES, RED, YELLOW
from .util import sha256_obj

STATUSES = ("resolved_verified", "approved_exception", "unresolved", "closure_unverified")
# engine 0.11.0 (v0.10.9-dev): five governance classes; an issue is never closed because it is no longer detected, and
# an exception granted by a SIMULATED development decision (or inside a pilot sandbox after its fork) is not an
# accepted limitation of the research
GOVERNANCE = ("verified_resolved", "accepted_limitation", "simulated_development_decision", "pending_decision",
              "unverified_disappearance")
GOVERNANCE_ZH = {"verified_resolved": "已驗證解決", "accepted_limitation": "已接受的限制（實際人工決定）",
                 "simulated_development_decision": "模擬開發決定（非實際人工決定）", "pending_decision": "待決定（未解決）",
                 "unverified_disappearance": "不再出現但未驗證（不算解決）"}
LEGACY_VERIFIED_ZH = "已修訂且不再被偵測（舊稱「已驗證解決」；依 R09 尚未達 VERIFIED_RESOLVED）"
STATUS_ZH = {"resolved_verified": "已修正並驗證", "approved_exception": "核准的非阻擋例外", "unresolved": "未解決",
             "closure_unverified": "不再出現但修正未證實"}
CLASS_ZH = {RED: "紅字：確認錯誤", YELLOW: "黃底：需要覆核", None: "無"}

# confirmed errors (red) among the gate codes; everything else that a gate escalates is "requires review" (yellow)
RED_CODES = frozenset({
    "DR_REFERENCE_INVALID", "DR_DEPENDS_ON_INVALID", "TRACE_TEXT_REFERENCES_INACTIVE_ID", "QUOTE_NOT_IN_EVIDENCE",
    "QUOTE_SOURCE_MISATTRIBUTED", "EVIDENCE_NOT_FOUND", "EVIDENCE_NOT_AUTHORIZED", "UR_DIRECT_WITHOUT_PRIMARY_EVIDENCE",
    "NEGATIVE_IN_MAIN_MATRIX", "UR_LIMIT_EXCEEDED", "DR_LIMIT_EXCEEDED", "CALC_ERROR",
    # engine 0.10.0 (handbook v0.10.8): confirmed structural errors
    "RELATION_VALUE_INVALID", "SOC_SIMULATED_VALUE", "SOC_SCORE_WITHOUT_EVIDENCE", "CALC_VERIFICATION_MISMATCH",
})
# integrity code -> gate codes that describe the same problem (merged into one registry item)
RELATED = {
    "IC_DR_REFERENCE_INVALID": {"DR_REFERENCE_INVALID", "DR_DEPENDS_ON_INVALID", "TRACE_TEXT_REFERENCES_INACTIVE_ID"},
    "IC_QUOTE_NOT_IN_EVIDENCE": {"QUOTE_NOT_IN_EVIDENCE"},
    "IC_QUOTE_SOURCE_MISATTRIBUTED": {"QUOTE_SOURCE_MISATTRIBUTED"},
    "IC_QUOTE_UNATTRIBUTED": {"QUOTE_UNATTRIBUTED_NOT_FOUND"},
    "IC_EVIDENCE_NOT_FOUND": {"EVIDENCE_NOT_FOUND"},
    "IC_UR_UNADDRESSED": {"UR_UNADDRESSED_AFTER_DR_CHANGE", "TRACE_UR_NOT_ADDRESSED", "COVERAGE_GAP_AFTER_EXCLUSION"},
    "IC_COVERAGE_RECHECK": {"COVERAGE_RECHECK_REQUIRED", "COVERAGE_GAP_AFTER_EXCLUSION", "COVERAGE_ASPECT_GAP"},
    "IC_UR_PARTIAL": {"COVERAGE_GAP", "COVERAGE_ASPECT_GAP"},
    "IC_COVERAGE_UNCERTAIN": {"COVERAGE_GAP"},
    "IC_SOC_UNASSESSED": {"SOC_ABSTAIN"},
    "IC_G3_EXCLUSION_NO_BASIS": {"SOC_ABSTAIN"},
    "IC_DESIGN_ASSUMPTION_UNCONFIRMED": {"SPEC_VALUE_WITHOUT_BASIS"},
}
CORRECTION_DECISIONS = ("request_revision", "provide_input")
ID_RE = re.compile(r"(?<![A-Za-z0-9])((?:UR|DR|C)\d{1,3})(?![0-9])")
AGENT_SUBJECTS = ("context_analyst", "need_structurer", "qfd_translator", "soc_evaluator", "quality_checker")


def code_class(code: str, severity: str | None = None):
    if code in IC_CODES:
        return IC_CODES[code][0]
    if severity == "info":
        return None
    if code in RED_CODES or severity in ("return", "blocked"):
        return RED
    return YELLOW


def affected_ids(subject: str) -> list:
    return sorted(set(ID_RE.findall(subject or "")))


def _discriminator(code: str, subject: str, issue: dict) -> str:
    """Several distinct findings can share a code and a subject (an agent's list of conflicts, quotations in one
    UR). Those get a discriminator from the finding itself; an ordinary UR/DR finding does not, so a correction of
    the subject keeps the same ID."""
    if code.startswith("QUOTE_") or code.startswith("IC_QUOTE"):
        d = issue.get("detail") or {}
        return f"{d.get('field', '')}|{d.get('quote', '')}" if d else _msg_key(issue.get("message"))
    if code == "IC_DESIGN_ASSUMPTION_UNCONFIRMED":
        # 0.9.3: one item per assumption. Before, several assumptions of one DR shared one ID and all but the last
        # disappeared from the registry. The first assumption keeps the earlier ID (no discriminator); later ones
        # are told apart by their position in the DR's list, so rewording an assumption keeps its ID.
        idx = (issue.get("detail") or {}).get("assumption_index") or 1
        return "" if idx == 1 else f"#{idx}"
    if not affected_ids(subject) or subject in AGENT_SUBJECTS:
        return _msg_key(issue.get("message"))
    return ""


def _msg_key(msg) -> str:
    return re.sub(r"\s+", " ", str(msg or ""))[:160]


def stable_id(gate: str, code: str, subject: str, disc: str = "") -> str:
    return f"QI-{gate}-{sha256_obj([gate, code, subject, disc])[:8].upper()}"


# ----------------------------------------------------------------- subject content (before / after records)
def _payload(view, ref):
    return view.get(ref["key"], ref["version"]) if isinstance(ref, dict) and ref.get("key") else None


def _find(items, key, value):
    return next((x for x in items or [] if isinstance(x, dict) and x.get(key) == value), None)


def subject_content(view, gate: str, refs: dict, subject: str):
    """The stored content an issue was about, at the output version a gate report checked. None = not present."""
    refs = refs or {}
    if gate == "G1":
        env = _payload(view, refs.get("needs")) or {}
        if subject.startswith("UR"):
            n = _find(env.get("needs"), "need_id", subject)
            return None if n is None else {"need": n, "detail": _find(env.get("ur_details"), "need_id", subject)}
        if re.fullmatch(r"C\d+", subject):
            return _find(env.get("candidate_needs"), "candidate_id", subject)
        if subject in ("stage1/context_analysis", "context_analyst"):
            return _payload(view, refs.get("context_analysis"))
        return env
    if gate == "G2":
        env = _payload(view, refs.get("requirements")) or {}
        m = re.fullmatch(r"(DR\d+)\|(UR\d+)", subject)
        if m:
            r = _find(env.get("requirements"), "requirement_id", m[1]) or {}
            rel = _find(r.get("relations"), "need_id", m[2])
            note = next((x for x in env.get("relation_notes") or [] if isinstance(x, dict) and
                         x.get("requirement_id") == m[1] and x.get("need_id") == m[2]), None)
            return None if not r else {"relation": rel, "note": note}
        m = re.fullmatch(r"roof:(DR\d+)~(DR\d+)", subject)
        if m:
            roof = next((x for x in env.get("roof") or [] if {x.get("requirement_a"), x.get("requirement_b")} == {m[1], m[2]}), None)
            scr = next((x for x in env.get("roof_screening") or [] if set(str(x.get("pair_id") or x.get("pair") or "")
                                                                            .split("~")) == {m[1], m[2]}), None)
            return {"roof": roof, "screening": scr}
        if re.fullmatch(r"DR\d+", subject):
            r = _find(env.get("requirements"), "requirement_id", subject)
            return None if r is None else {"requirement": r, "detail": _find(env.get("dr_details"), "requirement_id", subject)}
        if re.fullmatch(r"UR\d+", subject):
            rels = {r.get("requirement_id"): (_find(r.get("relations"), "need_id", subject) or {}).get("strength")
                    for r in env.get("requirements") or []}
            imp = _payload(view, refs.get("importance")) or {}
            return {"coverage": _find(env.get("coverage"), "need_id", subject), "relations": rels,
                    "importance": _find(imp.get("proposals") or imp.get("importance") or [], "need_id", subject)}
        return env
    if gate == "G3":
        env = _payload(view, refs.get("soc")) or {}
        m = re.match(r"(DR\d+)", subject)
        if m:
            a = _find(env.get("assessments"), "requirement_id", m[1])
            rats = [x for x in env.get("dimension_rationales") or [] if isinstance(x, dict) and x.get("requirement_id") == m[1]]
            return None if a is None else {"assessment": a, "rationales": rats}
        return env
    if gate == "G4":
        return {"prioritization": _payload(view, refs.get("prioritization")),
                "final_selection": _payload(view, refs.get("final_selection"))}
    return None


def _excerpt(content) -> str | None:
    if content is None:
        return None
    if isinstance(content, dict):
        for path in (("need", "text"), ("requirement", "requirement_text"), ("assessment", "system_level_rationale"),
                     ("text",), ("relation", "strength")):
            cur = content
            for k in path:
                cur = cur.get(k) if isinstance(cur, dict) else None
            if cur is not None:
                return str(cur)[:200]
    return f"sha256 {sha256_obj(content)[:12]}"


# ----------------------------------------------------------------- history
def _reports(view, gate):
    n = view.latest_version(f"gate/{gate}/report") or 0
    return [(v, view.get(f"gate/{gate}/report", v)) for v in range(1, n + 1)]


def _removed_subjects(view) -> dict:
    """Subjects people removed from the active set (exclusion or merge): id -> how."""
    out = {}
    for g, ids in (view.get("workflow/exclusions") or {}).items():
        for i in ids:
            out.setdefault(i, f"excluded at {g}")
    n = view.latest_version("human/G1/adjudication") or 0
    for ver in range(1, n + 1):
        entry = view.get("human/G1/adjudication", ver) or {}
        for e in (entry.get("adjudication") or {}).get("needs") or []:
            if e.get("action") == "exclude":
                out.setdefault(e.get("need_id"), "excluded by G1 adjudication")
            elif e.get("action") == "merge":
                out.setdefault(e.get("need_id"), f"merged into {e.get('merge_into')}")
    return out


def _adjudications(view) -> list:
    out = []
    n = view.latest_version("human/G1/adjudication") or 0
    for ver in range(1, n + 1):
        entry = view.get("human/G1/adjudication", ver) or {}
        for e in (entry.get("adjudication") or {}).get("needs") or []:
            out.append({"subject": e.get("need_id"), "action": e.get("action"), "request_id": entry.get("request_id"),
                        "decided_at": entry.get("decided_at"), "reviewer_role": entry.get("reviewer_role"),
                        "reviewer_id": entry.get("reviewer_id"), "rationale": e.get("rationale") or e.get("instruction")})
    return out


def _apply_attribution(items: dict, attribution: dict | None) -> None:
    """0.10.0 (handbook v0.10.8): a historical QUOTE_SOURCE_MISATTRIBUTED item whose quotation the attribution audit
    verified against the original evidence (verbatim in an item the author cited in the same sentence) AND that the
    quality checker's quote rule with the corrected attribution no longer reports is resolved_verified as an engine
    false positive. Its history (every report, the earlier acceptance) stays in the item; nothing is hidden. A confirmed
    misattribution or an unverified item keeps its status."""
    recs = {r["issue_id"]: r for r in (attribution or {}).get("items") or []}
    for it in items.values():
        if it["code"] != "QUOTE_SOURCE_MISATTRIBUTED":
            continue
        rec = next((recs[e] for e in it.get("engine_issue_ids") or [] if e in recs), None)
        if rec is None:
            continue
        it["attribution_verification"] = {k: rec.get(k) for k in ("status", "quote", "engine_cited", "verification",
                                                                   "independent_recheck", "correction", "history")}
        still = (it.get("current_integrity") or {}).get("class") == RED
        if rec["status"] == "verified_engine_false_positive" and not still:
            src = ", ".join((rec.get("correction") or {}).get("corrected_source_evidence_ids") or [])
            it["status"] = "resolved_verified"
            it["status_reason"] = (f"verified engine false positive (attribution audit): the quotation is verbatim in {src}, "
                                   "which the author cited in the same sentence; the quality checker's quote rule with the "
                                   "corrected evidence-aware attribution no longer reports it; the output text was right and "
                                   "is unchanged; the historical reports and the earlier acceptance stay in this record")
            it["revalidation"] = {"result": "not_detected_after_rule_correction",
                                  "rule": (rec.get("independent_recheck") or {}).get("rule"), "attempt": None,
                                  "report_version": None}


def build_registry(view, integrity: dict | None = None, review: dict | None = None,
                   attribution: dict | None = None) -> dict:
    requests = view.get("human/requests") or {}
    decisions = view.get("human/decisions") or []
    dec_by_req = {}
    for d in decisions:
        dec_by_req.setdefault(d.get("request_id"), []).append(d)
    waivers = view.get("workflow/waivers") or {}
    removed = _removed_subjects(view)
    adjud = _adjudications(view)
    items: dict = {}
    for gate in ("G1", "G2", "G3", "G4"):
        reps = _reports(view, gate)
        if not reps:
            continue
        last_v = reps[-1][0]
        groups: dict = {}
        for v, rep in reps:
            for i in rep["issues"]:
                if i["severity"] == "info":
                    continue
                key = (gate, i["code"], i["subject"], _discriminator(i["code"], i["subject"], i))
                g = groups.setdefault(key, {"occ": [], "engine_ids": set()})
                g["occ"].append({"report_version": v, "attempt": rep["attempt"], "checked_at": rep["checked_at"],
                                 "report_decision": rep["decision"], "resolution": i["resolution"],
                                 "engine_issue_id": i["issue_id"], "severity": i["severity"], "waivable": i["waivable"],
                                 "message": i["message"], "refs": rep["input_refs"]})
                g["engine_ids"].add(i["issue_id"])
        for key, g in groups.items():
            _, code, subject, disc = key
            first, last = g["occ"][0], g["occ"][-1]
            hum = []
            for r in requests.values():
                if r.get("gate_id") != gate:
                    continue
                hit = [x for x in r.get("issues") or [] if x.get("issue_id") in g["engine_ids"]
                       or (x.get("code") == code and x.get("subject") == subject)]
                if not hit:
                    continue
                for d in dec_by_req.get(r["request_id"], []):
                    hum.append({"request_id": r["request_id"], "decision": d.get("decision"),
                                "reviewer_role": d.get("reviewer_role"), "reviewer_id": d.get("reviewer_id"),
                                "decided_at": d.get("decided_at"), "rationale": d.get("rationale"),
                                "instruction": (d.get("payload") or {}).get("instruction")})
            for a in adjud:
                if gate == "G1" and a["subject"] and a["subject"] == subject:
                    hum.append({"request_id": a["request_id"], "decision": f"adjudication:{a['action']}",
                                "reviewer_role": a["reviewer_role"], "reviewer_id": a["reviewer_id"],
                                "decided_at": a["decided_at"], "rationale": a["rationale"], "instruction": None})
            hum.sort(key=lambda h: str(h.get("decided_at") or ""))
            cls = code_class(code, last["severity"])
            nonwaivable = code in csi.NON_WAIVABLE_CODES or not last["waivable"]
            present_now = last["report_version"] == last_v
            change, reval, status, why = None, None, None, ""
            if present_now:
                if last["resolution"] == "waived_by_human":
                    if cls == RED or nonwaivable:
                        status, why = "unresolved", "accepted by a person although the rule does not allow a waiver"
                    else:
                        status, why = "approved_exception", "explicitly accepted by a person (non-blocking)"
                else:
                    status, why = "unresolved", "open in the latest check of this gate"
                reval = {"result": "still_detected", "attempt": last["attempt"], "report_version": last["report_version"]}
            else:
                nxt = next(((v, rep) for v, rep in reps if v > last["report_version"]), None)
                before = subject_content(view, gate, last["refs"], subject)
                after = subject_content(view, gate, nxt[1]["input_refs"], subject) if nxt else None
                changed = before is not None and after is not None and sha256_obj(before) != sha256_obj(after)
                change = {"before_ref": last["refs"], "after_ref": nxt[1]["input_refs"] if nxt else None,
                          "before_hash": sha256_obj(before)[:16] if before is not None else None,
                          "after_hash": sha256_obj(after)[:16] if after is not None else None,
                          "changed": changed, "before_excerpt": _excerpt(before), "after_excerpt": _excerpt(after)}
                reval = {"result": "not_detected", "attempt": nxt[1]["attempt"] if nxt else None,
                         "report_version": nxt[0] if nxt else None}
                t0, t1 = last["checked_at"], nxt[1]["checked_at"] if nxt else "9999"
                trig = [h for h in hum if h["decision"] in CORRECTION_DECISIONS or str(h["decision"]).startswith("adjudication:")
                        if t0 <= str(h.get("decided_at") or "") <= t1]
                agent_return = last["report_decision"] == "return_to_domain_agent"
                gone = [s for s in affected_ids(subject) if s in removed]
                if gone and after is None:
                    status, why = "closure_unverified", f"subject removed ({'; '.join(f'{s} {removed[s]}' for s in gone)}); no correction of the problem"
                elif changed and (trig or agent_return):
                    status = "resolved_verified"
                    why = ("content changed after " + ("a human decision" if trig else "an agent return") +
                           " and the next check no longer found it")
                elif not changed:
                    status, why = "closure_unverified", "no longer reported, but the subject's stored content did not change"
                else:
                    status, why = "closure_unverified", "content changed, but no recorded correction request for this issue"
            proposed = next((h.get("instruction") or h.get("rationale") for h in reversed(hum)
                             if h["decision"] in CORRECTION_DECISIONS or str(h["decision"]).startswith("adjudication:")), None)
            sid = stable_id(gate, code, subject, disc)
            items[sid] = {
                "issue_id": sid, "gate": gate, "code": code, "subject": subject, "affected": affected_ids(subject),
                "origin": "semantic_qc" if code.startswith("SEMANTIC_QC_") else "gate_check",
                "source": f"gate/{gate}/report v{first['report_version']} (attempt {first['attempt']})",
                "problem": first["message"], "latest_message": last["message"], "severity": last["severity"],
                "class": cls, "gate_blocking": last["severity"] in ("return", "blocked") or nonwaivable,
                "occurrences": len(g["occ"]), "first_seen": {"attempt": first["attempt"], "at": first["checked_at"]},
                "last_seen": {"attempt": last["attempt"], "at": last["checked_at"]},
                "engine_issue_ids": sorted(g["engine_ids"]), "human_decisions": hum,
                "waiver": next((waivers[e] for e in g["engine_ids"] if e in waivers), None),
                "proposed_correction": proposed, "change_record": change, "revalidation": reval,
                "status": status, "status_reason": why, "current_integrity": None}
    # merge the current integrity findings: same subject + related code -> same item (the problem is still there)
    for f in (integrity or {}).get("findings") or []:
        rel = RELATED.get(f["code"], set())
        hits = [it for it in items.values() if it["code"] in rel and f["subject"] in (it["subject"], *it["affected"])
                and (not f["code"].startswith("IC_QUOTE") or _discriminator(it["code"], it["subject"], {"detail": f["detail"]})
                     == _discriminator(f["code"], f["subject"], f))
                and not (f["code"] == "IC_DESIGN_ASSUMPTION_UNCONFIRMED" and it.get("current_integrity"))]
        cur = {"code": f["code"], "class": f["class"], "message": f["message"], "detail": f["detail"]}
        if hits:
            for it in hits:
                it["current_integrity"] = cur
                it["class"] = RED if RED in (it["class"], f["class"]) else (it["class"] or f["class"])
                if f["class"] == RED:
                    it["status"], it["status_reason"] = "unresolved", "still detected by the current integrity check"
                elif it["status"] != "approved_exception":
                    it["status"], it["status_reason"] = "unresolved", "still detected by the current integrity check"
            continue
        gate = f["gate"] or "G2"
        sid = stable_id(gate, f["code"], f["subject"], _discriminator(f["code"], f["subject"], f))
        items[sid] = {
            "issue_id": sid, "gate": gate, "code": f["code"], "subject": f["subject"], "affected": affected_ids(f["subject"]),
            "origin": "current_integrity", "source": "current integrity validation (re-run on the current state)",
            "problem": f["message"], "latest_message": f["message"], "severity": "blocked" if f["class"] == RED else "escalate",
            "class": f["class"], "gate_blocking": f["class"] == RED, "occurrences": 1, "first_seen": None, "last_seen": None,
            "engine_issue_ids": [], "human_decisions": [], "waiver": None, "proposed_correction": None,
            "change_record": None, "revalidation": {"result": "still_detected", "attempt": None, "report_version": None},
            "status": "unresolved", "status_reason": "detected by the current integrity check; no gate has recorded it",
            "current_integrity": {"code": f["code"], "class": f["class"], "message": f["message"], "detail": f["detail"]}}
    from . import post_run_correction as prc
    try:
        applied = prc.applied_ops(view)
    except Exception:  # noqa: BLE001 - a view without these keys (test doubles, older runs): no correction recorded
        applied = []
    _apply_dispositions(items, applied)
    if review:
        _apply_review(items, review, applied)
    _apply_attribution(items, attribution)  # 0.10.0: verified quote-attribution corrections (history kept)
    for it in items.values():
        it.setdefault("triage", None)
        it["field_key"] = (it.get("triage") or {}).get("field_key") or default_field(it)
        it["blocking"] = it["class"] == RED and it["status"] == "unresolved"
        it["status_zh"] = STATUS_ZH[it["status"]]
        # a cell is marked while the condition exists now: unresolved, an approved exception whose condition the
        # current integrity check still finds (a partial UR stays yellow after it was accepted; an accepted roof flag
        # does not), or (0.9.3) an approved exception a post-run review links to an open researcher decision
        live = it["status"] == "unresolved" or (it["status"] == "approved_exception"
                                                and (it["current_integrity"] or it.get("triage")))
        it["marker"] = it["class"] if live else None
        if it["marker"] == RED and it["status"] == "approved_exception":  # cannot happen by construction; guard
            it["status"] = "unresolved"
            it["status_zh"] = STATUS_ZH["unresolved"]
            it["blocking"] = True
        # 0.9.3: the class column says whether the class describes the present or only the history (a closure that
        # was never verified is no current error, and is not a repair either)
        it["class_zh"] = CLASS_ZH[it["class"]] if it["marker"] or it["class"] is None else f"歷史分類（目前未標記）：{CLASS_ZH[it['class']]}"
    from . import evaluation_mode as em
    fork_at = em.sandbox_fork_time(view)
    for it in items.values():
        it["governance_class"] = _governance_class(it, fork_at)
        it["governance_zh"] = GOVERNANCE_ZH[it["governance_class"]]
    _attach_lifecycle(view, items)
    governance_zh = relabel_unverified(items)
    ordered = sorted(items.values(), key=lambda x: (x["status"] != "unresolved", x["class"] != RED, x["gate"], x["subject"], x["code"]))
    counts = {s: sum(1 for x in ordered if x["status"] == s) for s in STATUSES}
    governance_counts = {g: sum(1 for x in ordered if x["governance_class"] == g) for g in GOVERNANCE}
    from . import rules_v01010 as _r10
    lifecycle_counts = {st: sum(1 for x in ordered if x["lifecycle_state"] == st) for st in _r10.LIFECYCLE}
    triage_counts = {}
    for x in ordered:
        if x.get("triage") and (x["status"] == "unresolved" or x["marker"]):
            k = x["triage"]["triage"]
            triage_counts[k] = triage_counts.get(k, 0) + 1
    return {"items": ordered, "counts": counts, "governance_counts": governance_counts,
            "lifecycle_counts": lifecycle_counts, "lifecycle_zh": _r10.LIFECYCLE_ZH,
            "governance_zh": governance_zh,
            "open_red": sum(1 for x in ordered if x["blocking"]),
            "open_yellow": sum(1 for x in ordered if x["status"] == "unresolved" and x["class"] == YELLOW),
            "triage_counts": triage_counts, "categories": open_categories(ordered),
            "review_id": (review or {}).get("review_id"),
            "definitions": {"statuses": STATUS_ZH, "classes": {"red": CLASS_ZH[RED], "yellow": CLASS_ZH[YELLOW],
                                                               "none": CLASS_ZH[None]}},
            "note": "closure_unverified is never counted as repaired; informational notes are not issues."}


def relabel_unverified(items: dict) -> dict:
    """R09 (Round 6 audit): the legacy class "verified_resolved" means "revised and no longer detected"; under the strict
    lifecycle that is REVISION_APPLIED unless an affirmative QC verification exists. The label must not claim more.
    Returns the governance label map (the class keys never change)."""
    governance_zh = dict(GOVERNANCE_ZH)
    overclaimed = [x for x in items.values() if x.get("governance_class") == "verified_resolved"
                   and x.get("lifecycle_state") != "VERIFIED_RESOLVED"]
    any_class = any(x.get("governance_class") == "verified_resolved" for x in items.values())
    if overclaimed or not any_class:  # engine 0.19.0: an empty class is shown with the strict wording too
        governance_zh["verified_resolved"] = LEGACY_VERIFIED_ZH
        for x in overclaimed:
            x["governance_zh"] = LEGACY_VERIFIED_ZH
    return governance_zh


def _attach_lifecycle(view, items: dict) -> None:
    """R09 (handbook v0.10.10-dev): the nine-state issue lifecycle next to the governance class. A proposal is not a
    fix, an accepted limitation is not a verified fix, a disappeared warning is not proof of correction."""
    from . import dependency, post_run_correction as prc, rules_v01010
    try:
        audit = view.get("audit/g2/proposals")
    except Exception:  # noqa: BLE001
        audit = None
    try:
        ops = prc.applied_ops(view)
    except Exception:  # noqa: BLE001
        ops = []
    try:
        gates_current = all(g["state"] == "current" for g in dependency.gate_validity(view))
    except Exception:  # noqa: BLE001
        gates_current = False
    ctx = {"audit": audit, "ops": ops, "gates_current": gates_current}
    for it in items.values():
        lc = rules_v01010.lifecycle(it, ctx)
        it["lifecycle"] = lc
        it["lifecycle_state"] = lc["state"]
        it["lifecycle_zh"] = lc["state_zh"]


def _simulated_decision(h: dict | None, fork_at: str | None) -> bool:
    from . import evaluation_mode as em
    if not h:
        return False
    if h.get("simulated") or em.is_simulated_decision(h):
        return True
    return bool(fork_at) and str(h.get("decided_at") or "") > str(fork_at)


def _governance_class(it: dict, fork_at: str | None) -> str:
    st = it["status"]
    if st == "resolved_verified":
        return "verified_resolved"
    if st == "closure_unverified":
        return "unverified_disappearance"
    if st == "unresolved":
        return "pending_decision"
    deciders = [it.get("waiver")] if it.get("waiver") else []
    deciders += [h for h in it.get("human_decisions") or [] if h.get("decision") in ("accept",)
                 or str(h.get("decision") or "").startswith(("post_run_correction", "mandatory_review"))]
    if deciders and all(_simulated_decision(h, fork_at) for h in deciders):
        return "simulated_development_decision"
    if it.get("waiver") and _simulated_decision(it["waiver"], fork_at):
        return "simulated_development_decision"
    return "accepted_limitation"


CATEGORY_ZH = {"confirmed_error": "確認錯誤", "researcher_decision": "待研究者決定", "mandatory_review": "強制覆核待完成",
               "design_assumption": "待原型驗證（未證實設計假設）", "unclassified": "需覆核（未分類）",
               "pending_specification": "待定規格（設計團隊）",
               "accepted_limitation": "已核准限制", "accepted_linked": "已核准例外，連到待決事項"}


def category_of(it: dict) -> str | None:
    """0.9.5: the one category of a marked item, used by both deliverables, the analysis status reasons and the
    release-criteria trial: open work (confirmed error / researcher decision / mandatory review / prototype
    validation) is kept apart from accepted limitations whose condition is still present."""
    tri = (it.get("triage") or {}).get("triage")
    if it.get("blocking"):
        return "confirmed_error"
    if it["status"] == "unresolved":
        if it["code"] == "MANDATORY_REVIEW_PENDING":
            return "mandatory_review"
        if tri in ("researcher_decision", "design_assumption", "pending_specification"):
            return tri
        return "unclassified" if it.get("marker") else None
    if it["status"] == "approved_exception" and it.get("marker"):
        if tri == "pending_specification":
            return tri
        return "accepted_linked" if tri else "accepted_limitation"
    return None


def open_categories(items: list) -> dict:
    out = {k: [] for k in CATEGORY_ZH}
    for it in items:
        k = category_of(it)
        if k:
            out[k].append(it["issue_id"])
    return out


# ----------------------------------------------------------------- 0.9.3 field-level marking and post-run review
COVERAGE_CODES =frozenset({"IC_UR_PARTIAL", "IC_UR_UNADDRESSED", "IC_COVERAGE_RECHECK", "IC_COVERAGE_UNCERTAIN",
                            "COVERAGE_GAP", "COVERAGE_ASPECT_GAP", "COVERAGE_GAP_AFTER_EXCLUSION",
                            "COVERAGE_RECHECK_REQUIRED", "TRACE_UR_NOT_ADDRESSED", "UR_UNADDRESSED_AFTER_DR_CHANGE"})


def default_field(it: dict) -> str:
    """Which field an issue is about. 'entity' marks the ID and its description cell wherever the ID appears (the
    pre-0.9.3 behaviour, kept for structural errors and gate findings on a whole UR / DR); every other key marks only
    the cells of that field."""
    s = it["subject"]
    if re.fullmatch(r"DR\d+\|UR\d+", s):
        return "relation"
    if re.fullmatch(r"DR\d+:\w+", s):
        return "soc"
    if s.startswith("roof:"):
        return "roof"
    if it["code"] == "IC_DESIGN_ASSUMPTION_UNCONFIRMED":
        idx = ((it.get("current_integrity") or {}).get("detail") or {}).get("assumption_index") or 1
        return f"assumption:{idx}"
    if it["code"] in COVERAGE_CODES:
        return "coverage"
    if it["code"] == "MANDATORY_REVIEW_PENDING":
        return "mandatory_review"
    return "entity"


def _matches(it: dict, m: dict) -> bool:
    if m.get("issue_id"):
        return it["issue_id"] == m["issue_id"]
    if m.get("code") and it["code"] != m["code"]:
        return False
    if m.get("subject") and it["subject"] != m["subject"]:
        return False
    if m.get("assumption_index") is not None:
        idx = ((it.get("current_integrity") or {}).get("detail") or {}).get("assumption_index") or 1
        return idx == m["assumption_index"]
    return True


def _apply_dispositions(items: dict, applied: list) -> None:
    """0.9.4: a coverage gap the researcher accepted as a known limitation in a recorded post-run correction decision
    (verified in the current approved G2 output) is an approved exception of that decision - never a repair."""
    from . import post_run_correction as prc
    for op in applied:
        if op["type"] != "coverage_status" or op.get("disposition") != "accepted_limitation" or not op["verified"]:
            continue
        for it in items.values():
            if it["code"] in COVERAGE_CODES and it["subject"] == op["need_id"] and it["status"] == "unresolved" \
                    and it["class"] != RED and it.get("current_integrity"):
                it["status"] = "approved_exception"
                it["status_reason"] = (f"documented gap accepted as a known limitation by {op['reviewer_role']} "
                                       f"{op['reviewer_id']} ({op['decision_ref']}; basis: {op['disposition_basis']})")
                it["human_decisions"] = list(it["human_decisions"]) + [prc.human_decision(op)]


def _correction_for(t: dict, applied: list):
    c = t.get("correction") or {}
    if not c.get("op_id"):
        return None
    hits = [op for op in applied if op["op_id"] == c["op_id"]
            and (not c.get("correction_id") or op["correction_id"] == c["correction_id"])]
    return hits[-1] if hits else None


def _resolve_by_correction(items: dict, it: dict, t: dict, op: dict, review: dict) -> None:
    """0.9.4: a recorded and verified researcher correction of the field this triage entry is about."""
    from . import post_run_correction as prc
    from . import post_run_review as prr
    after = (t.get("correction") or {}).get("after")
    ch = {"before_ref": op["decision_ref"], "after_ref": op.get("recheck_ref"), "before_hash": None, "after_hash": None,
          "changed": op["changed_value"], "before_excerpt": prc.excerpt(op["expect"]),
          "after_excerpt": prc.excerpt(op["set"])}
    reval = {"result": "verified", "attempt": None, "report_version": op.get("recheck_ref")}
    who = f"{op['reviewer_role']} {op['reviewer_id']} ({op['decision_ref']})"
    if t["triage"] == "confirmed_error":
        # the error gets its own item, resolved and verified; the field keeps whatever the current check still finds
        sid = stable_id(it["gate"], "POST_RUN_CONFIRMED_ERROR", it["subject"], f"{op['correction_id']}:{op['op_id']}")
        items[sid] = {
            "issue_id": sid, "gate": it["gate"], "code": "POST_RUN_CONFIRMED_ERROR", "subject": it["subject"],
            "affected": list(it["affected"]), "origin": "post_run_review",
            "source": f"post-run review {review['review_id']}（原標於 {it['issue_id']}）", "problem": t.get("finding"),
            "latest_message": f"已由研究者授權的事後更正修正（{op['decision_ref']}）", "severity": "blocked",
            "class": RED, "gate_blocking": False, "occurrences": 1, "first_seen": None, "last_seen": None,
            "engine_issue_ids": [], "human_decisions": [prc.human_decision(op)],
            "waiver": None, "proposed_correction": t.get("proposed_action"), "change_record": ch, "revalidation": reval,
            "status": "resolved_verified",
            "status_reason": f"confirmed error corrected by {who}; the current approved G2 output holds the corrected "
                             "values and the post-run G2 re-check passed",
            "current_integrity": None, "triage": {**prr.triage_view(t, review), "field_key": t.get("field_key")
                                                  or it.get("field_key") or default_field(it)},
            "corrects_issue_id": it["issue_id"]}
        it["triage"] = ({**prr.triage_view(after, review), "field_key": after.get("field_key") or t.get("field_key")}
                        if after else None)
        it["status_reason"] += f"；確認錯誤已更正並驗證（{sid}），此欄位其餘狀態照目前檢核"
        it["corrected_by"] = sid
        return
    it["human_decisions"] = list(it["human_decisions"]) + [prc.human_decision(op)]
    it["change_record"], it["revalidation"] = ch, reval
    gap_kept = (op["type"] == "coverage_status" and op.get("disposition") == "accepted_limitation"
                and op["expect"].get("status", op["set"].get("status")) == op["set"].get("status") != "full")
    if op["changed_value"] and gap_kept:
        # 0.9.5: only the documented gap text was corrected; the gap itself stays an accepted limitation (not a repair)
        it["status"] = "approved_exception"
        it["status_reason"] = (f"gap text corrected by {who} and verified; the gap stays a known limitation accepted by "
                               f"the researcher ({op.get('disposition_basis')})")
    elif op["changed_value"]:
        it["status"] = "resolved_verified"
        it["status_reason"] = f"corrected by {who}; the current approved G2 output holds the corrected values and the " \
                              "post-run G2 re-check passed"
    else:
        it["status"] = "approved_exception"
        it["status_reason"] = f"the researcher kept the recorded value ({who})"
    it["triage"] = ({**prr.triage_view(after, review), "field_key": after.get("field_key") or t.get("field_key")}
                    if after else None)


def _apply_review(items: dict, review: dict, applied: list | None = None) -> None:
    from . import post_run_correction as prc
    from . import post_run_review as prr
    unmatched = []
    # 0.9.5: a mandatory review counts only as SUBMITTED by its named reviewer (recorded mandatory_review_result), and
    # only a closing outcome (approved / approved_with_conditions) decides the items handed to it; a recorded
    # 'revise_dr' or 'not_acceptable' leaves them open
    review = prr.merge_mr_results(review, applied or [])
    done = {r["review_id"]: r for r in review.get("mandatory_reviews") or [] if prr.mr_closed(r)}
    decisions = prc.recorded_decisions(applied or [])
    for t0 in review.get("issue_triage") or []:
        hits = [it for it in items.values() if _matches(it, t0["match"])]
        if len(hits) != 1:
            unmatched.append((t0["match"], len(hits)))
            continue
        it = hits[0]
        t, cond = prr.effective_entry(t0, decisions, set(done))
        if cond is not None:  # 0.9.5: the classification follows a recorded decision / passed review, nothing else
            it["status_reason"] += "；分類依已記錄的決定改為「" + prr.TRIAGE_ZH[t["triage"]] + "」（" + "、".join(
                r.get("review_passed") or f"{r['decision_id']} 選 {r['option']}" for r in cond["requires"]) + "）"
        op = _correction_for(t, applied or [])
        if op is not None and op["verified"]:
            _resolve_by_correction(items, it, t, op, review)
            continue
        mr = done.get(t.get("resolved_by_review"))
        if mr is not None and t["triage"] != "confirmed_error" and it["class"] != RED:
            # 0.9.4: an item handed to a mandatory review is decided by that review's named reviewer
            it["status"] = "approved_exception" if it["status"] == "unresolved" else it["status"]
            it["status_reason"] += (f"；由強制覆核 {mr['review_id']} 決定（{mr['reviewer_role']} {mr['reviewer_id']}，"
                                    f"{mr['outcome']}）")
            it["human_decisions"] = list(it["human_decisions"]) + [{
                "request_id": mr["review_id"], "decision": f"mandatory_review:{mr['outcome']}",
                "reviewer_role": mr["reviewer_role"], "reviewer_id": mr["reviewer_id"], "decided_at": mr["reviewed_at"],
                "rationale": prr.conditions_text(mr.get("conditions")), "instruction": None}]
            it["triage"] = None
            continue
        it["triage"] = {**prr.triage_view(t, review), "field_key": t.get("field_key")}
        wait = prr.waiting_reviews(t0, decisions, set(done)) if cond is None else []
        if wait:  # 0.9.6: decided by the researcher; moves only once these reviews have passed (shown, not applied)
            it["triage"]["waiting_on_review"] = wait
        if op is not None:  # recorded, but the current state does not hold it: never shown as corrected
            it["status_reason"] += f"；事後更正 {op['decision_ref']} 已記錄，但目前核准的 G2 輸出未見更正後的值"
        if t["triage"] == "confirmed_error":
            it["class"] = RED
            if it["status"] in ("approved_exception", "closure_unverified"):
                it["status"], it["status_reason"] = "unresolved", "post-run review: confirmed error"
        elif it["class"] is None:
            it["class"] = YELLOW
    if unmatched:
        raise prr.ReviewFileError(f"post-run review entries match no single registry item: {unmatched}")
    for t0 in review.get("added_items") or []:
        t, _ = prr.effective_entry(t0, decisions, set(done))
        cls = RED if t["triage"] == "confirmed_error" else YELLOW
        sid = stable_id(t["gate"], t["code"], t["subject"], t["key"])
        mr = done.get(t.get("resolved_by_review")) if cls != RED else None
        items[sid] = {
            "issue_id": sid, "gate": t["gate"], "code": t["code"], "subject": t["subject"],
            "affected": affected_ids(t["subject"]), "origin": "post_run_review",
            "source": f"post-run review {review['review_id']}", "problem": t["finding"], "latest_message": t["finding"],
            "severity": "escalate", "class": cls, "gate_blocking": False, "occurrences": 1, "first_seen": None,
            "last_seen": None, "engine_issue_ids": [], "human_decisions": [], "waiver": None,
            "proposed_correction": None, "change_record": None, "revalidation": None, "status": "unresolved",
            "status_reason": "found by the post-run review; open until a person decides",
            "current_integrity": None, "triage": {**prr.triage_view(t, review), "field_key": t.get("field_key")},
            "review_key": t["key"]}
        if mr is not None:  # 0.9.4: decided by the named reviewer of the mandatory review it was handed to
            items[sid].update(
                status="approved_exception", triage=None,
                status_reason=f"由強制覆核 {mr['review_id']} 決定（{mr['reviewer_role']} {mr['reviewer_id']}，{mr['outcome']}）",
                human_decisions=[{"request_id": mr["review_id"], "decision": f"mandatory_review:{mr['outcome']}",
                                  "reviewer_role": mr["reviewer_role"], "reviewer_id": mr["reviewer_id"],
                                  "decided_at": mr["reviewed_at"], "rationale": prr.conditions_text(mr.get("conditions")),
                                  "instruction": None}])
        op = _correction_for(t, applied or []) if cls != RED else None
        if op is not None and op["verified"] and mr is None:
            # 0.9.5: a review-found inconsistency that a recorded, verified researcher correction removed
            items[sid].update(
                status="resolved_verified", triage=None, human_decisions=[prc.human_decision(op)],
                status_reason=f"corrected by {op['reviewer_role']} {op['reviewer_id']} ({op['decision_ref']} "
                              f"{op['op_id']}); the current approved G2 output holds the corrected value and the "
                              "post-run G2 re-check passed",
                revalidation={"result": "verified", "attempt": None, "report_version": op.get("recheck_ref")})
    for r in review.get("mandatory_reviews") or []:
        sid = stable_id("G4", "MANDATORY_REVIEW_PENDING", r["requirement_id"], r["review_id"])
        completed = r["status"] == "completed"
        done = prr.mr_closed(r)
        cats = "、".join(prr.MANDATORY_ZH.get(c, c) for c in r.get("categories") or [])
        outcome_zh = prr.MR_OUTCOME_ZH.get(r.get("outcome"), r.get("outcome"))
        items[sid] = {
            "issue_id": sid, "gate": "G4", "code": "MANDATORY_REVIEW_PENDING", "subject": r["requirement_id"],
            "affected": [r["requirement_id"]], "origin": "post_run_review",
            "source": f"post-run review {review['review_id']} / {r['review_id']}",
            "problem": f"{r['requirement_id']} 的{cats}強制覆核（{r['review_id']}）"
                       + (f"已完成（{outcome_zh}）" if done else
                          f"已覆核但結果為「{outcome_zh}」，未結案" if completed else "尚未完成；紀錄已備妥，未核准"),
            "latest_message": prr.MR_STATUS_ZH[r["status"]], "severity": "escalate", "class": YELLOW,
            "gate_blocking": False, "occurrences": 1, "first_seen": None, "last_seen": None, "engine_issue_ids": [],
            "human_decisions": ([{"request_id": r["review_id"], "decision": f"mandatory_review:{r.get('outcome')}",
                                  "reviewer_role": r.get("reviewer_role"), "reviewer_id": r.get("reviewer_id"),
                                  "decided_at": r.get("reviewed_at"), "rationale": prr.conditions_text(r.get("conditions")),
                                  "instruction": None}] if completed else []),
            "waiver": None, "proposed_correction": None, "change_record": None, "revalidation": None,
            "status": "approved_exception" if done else "unresolved",
            "status_reason": (f"mandatory review completed by {r.get('reviewer_role')} {r.get('reviewer_id')} "
                              f"({r.get('outcome')})" if done else
                              f"mandatory review recorded '{r.get('outcome')}' by {r.get('reviewer_role')} "
                              f"{r.get('reviewer_id')}: not a pass; the DR must be revised through an authorised "
                              "correction or reviewed again" if completed else
                              "mandatory review not yet done (the G4 acknowledgement only confirmed that it "
                              "must be done separately)"
                              + ("; the review file marks it completed, but no named reviewer SUBMITTED a result, so "
                                 "it is not a review" if r.get("unsubmitted_completion") else "")),
            "current_integrity": None, "review_key": r["review_id"],
            "triage": {"triage": "researcher_decision", "triage_zh": prr.TRIAGE_ZH["researcher_decision"],
                       "field": f"{r['review_id']} 覆核結果", "finding": (f"覆核結果：{outcome_zh}；{prr.conditions_text(r.get('conditions'))}"
                                                                      if completed else None), "evidence": [],
                       "proposed_action": ("依覆核要求修改 DR（須另行授權更正）或重新覆核" if completed else
                                           "完成覆核並記錄覆核者、時間與結果"), "decision_id": r.get("decision_id"),
                       "coverage_impact": "低名次不得刪除強制要求", "field_key": "mandatory_review",
                       "source": f"post-run review {review['review_id']}"} if not done else None}


def _marker_line(it) -> str:
    tri = it.get("triage") or {}
    return (f"{it['issue_id']} {it['class_zh']}｜{it['status_zh']}｜{it['code']}"
            + (f"｜{tri.get('triage_zh')}" if tri else "") + (f"｜{tri['decision_id']}" if tri.get("decision_id") else ""))


def markers_by_subject(registry: dict, include_fields: bool = False) -> dict:
    """subject -> {"class": red|yellow, "issues": [ids], "text": [...]}; the strongest class wins. Keys are the exact
    subject (a UR / DR / candidate ID, a relation 'DRxx|URyy', a SOC dimension 'DRxx:dim', a roof pair) and, for a
    confirmed error on a composite subject, also the UR / DR IDs it involves. Resolved and closure-unverified items
    mark nothing. 0.9.3: only issues about the whole UR / DR ('entity') or about their own cell (relation, SOC
    dimension, roof pair) are here; an issue about one field (an assumption, a coverage judgement, a specification
    item, a mandatory review) marks only that field (field_markers) and never the whole UR / DR. include_fields=True
    folds them in again, for the diagnostic export whose sheets have no per-field cells."""
    out: dict = {}
    for it in registry["items"]:
        if not it["marker"] or (not include_fields
                                and it.get("field_key", "entity") not in ("entity", "relation", "soc", "roof")):
            continue
        targets = {it["subject"]}
        if it["marker"] == RED:
            targets |= set(it["affected"])
        for t in targets:
            cur = out.setdefault(t, {"class": None, "issues": [], "text": []})
            cur["class"] = RED if RED in (cur["class"], it["marker"]) else it["marker"]
            cur["issues"].append(it["issue_id"])
            cur["text"].append(_marker_line(it))
    return out


def field_markers(registry: dict) -> dict:
    """subject -> field key -> {"class", "issues", "text"} for issues about one field of a UR / DR. Field keys:
    'text' (the UR / DR wording), 'assumption:<n>', 'spec:<item>', 'coverage', 'mandatory_review'."""
    out: dict = {}
    for it in registry["items"]:
        fk = it.get("field_key", "entity")
        if not it["marker"] or fk in ("entity", "relation", "soc", "roof"):
            continue
        cur = out.setdefault(it["subject"], {}).setdefault(fk, {"class": None, "issues": [], "text": []})
        cur["class"] = RED if RED in (cur["class"], it["marker"]) else it["marker"]
        cur["issues"].append(it["issue_id"])
        cur["text"].append(_marker_line(it))
    return out
