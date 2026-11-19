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
STATUS_ZH = {"resolved_verified": "已修正並驗證", "approved_exception": "核准的非阻擋例外", "unresolved": "未解決",
             "closure_unverified": "不再出現但修正未證實"}
CLASS_ZH = {RED: "紅字：確認錯誤", YELLOW: "黃底：需要覆核", None: "無"}

# confirmed errors (red) among the gate codes; everything else that a gate escalates is "requires review" (yellow)
RED_CODES = frozenset({
    "DR_REFERENCE_INVALID", "DR_DEPENDS_ON_INVALID", "TRACE_TEXT_REFERENCES_INACTIVE_ID", "QUOTE_NOT_IN_EVIDENCE",
    "QUOTE_SOURCE_MISATTRIBUTED", "EVIDENCE_NOT_FOUND", "EVIDENCE_NOT_AUTHORIZED", "UR_DIRECT_WITHOUT_PRIMARY_EVIDENCE",
    "NEGATIVE_IN_MAIN_MATRIX", "UR_LIMIT_EXCEEDED", "DR_LIMIT_EXCEEDED", "CALC_ERROR",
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


def build_registry(view, integrity: dict | None = None) -> dict:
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
                     == _discriminator(f["code"], f["subject"], f))]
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
    for it in items.values():
        it["blocking"] = it["class"] == RED and it["status"] == "unresolved"
        it["status_zh"] = STATUS_ZH[it["status"]]
        it["class_zh"] = CLASS_ZH[it["class"]]
        # a cell is marked while the condition exists now: unresolved, or an approved exception whose condition the
        # current integrity check still finds (a partial UR stays yellow after it was accepted; an accepted roof flag
        # does not)
        live = it["status"] == "unresolved" or (it["status"] == "approved_exception" and it["current_integrity"])
        it["marker"] = it["class"] if live else None
        if it["marker"] == RED and it["status"] == "approved_exception":  # cannot happen by construction; guard
            it["status"] = "unresolved"
    ordered = sorted(items.values(), key=lambda x: (x["status"] != "unresolved", x["class"] != RED, x["gate"], x["subject"], x["code"]))
    counts = {s: sum(1 for x in ordered if x["status"] == s) for s in STATUSES}
    return {"items": ordered, "counts": counts,
            "open_red": sum(1 for x in ordered if x["blocking"]),
            "open_yellow": sum(1 for x in ordered if x["status"] == "unresolved" and x["class"] == YELLOW),
            "definitions": {"statuses": STATUS_ZH, "classes": {"red": CLASS_ZH[RED], "yellow": CLASS_ZH[YELLOW],
                                                               "none": CLASS_ZH[None]}},
            "note": "closure_unverified is never counted as repaired; informational notes are not issues."}


def markers_by_subject(registry: dict) -> dict:
    """subject -> {"class": red|yellow, "issues": [ids], "text": [...]}; the strongest class wins. Keys are the exact
    subject (a UR / DR / candidate ID, a relation 'DRxx|URyy', a SOC dimension 'DRxx:dim', a roof pair) and, for a
    confirmed error on a composite subject, also the UR / DR IDs it involves. Resolved and closure-unverified items
    mark nothing."""
    out: dict = {}
    for it in registry["items"]:
        if not it["marker"]:
            continue
        targets = {it["subject"]}
        if it["marker"] == RED:
            targets |= set(it["affected"])
        for t in targets:
            cur = out.setdefault(t, {"class": None, "issues": [], "text": []})
            cur["class"] = RED if RED in (cur["class"], it["marker"]) else it["marker"]
            cur["issues"].append(it["issue_id"])
            cur["text"].append(f"{it['issue_id']} {it['class_zh']}｜{it['status_zh']}｜{it['code']}")
    return out
