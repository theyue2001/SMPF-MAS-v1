"""Current integrity validation, kept apart from the historical gate record (engine 0.9.0, RD-QF-20261119 P0-01).

A gate report is history: it says what the checks found at that attempt and what a person decided. This module
re-validates the run's *current* state (the approved outputs a result would be built on, or the latest proposals
when a gate has not passed yet) with today's deterministic checks. It never edits the run and never rewrites a
gate decision; a historical PASS is shown next to a current BLOCKED, and the current status governs the result
label. Every check is a structural fact (reference, verbatim match, recomputation with the pinned calculator,
coverage from active DRs). No new threshold, no formula change.
"""
from __future__ import annotations

import math
import sqlite3
from pathlib import Path
from urllib.parse import quote

from . import calc, csi, scoring
from .util import now_iso
from .views import current_approval

GATES = ("G1", "G2", "G3", "G4")
RED, YELLOW = "red", "yellow"
STATUS_ZH = {"pass": "通過", "review_required": "需人工覆核", "blocked": "封鎖（有確認錯誤）"}
ANALYSIS_ZH = {"complete": "完整結果", "partial": "部分結果", "blocked_diagnostic": "封鎖／診斷結果（不可作為完整結果）"}
ANALYSIS_SHORT_ZH = {"complete": "完整結果", "partial": "部分結果", "blocked_diagnostic": "診斷結果"}

# integrity code -> (class, gate it belongs to, Chinese label)
CODES = {
    "IC_DR_REFERENCE_INVALID": (RED, "G2", "DR 引用已不在有效集合的項目"),
    "IC_QUOTE_NOT_IN_EVIDENCE": (RED, None, "引號內文字不在所引證據中"),
    "IC_QUOTE_SOURCE_MISATTRIBUTED": (RED, None, "引文出處標錯"),
    "IC_EVIDENCE_NOT_FOUND": (RED, None, "引用的證據編號不存在"),
    "IC_CALC_MISMATCH": (RED, "G4", "以釘選計算模組重算結果不一致"),
    "IC_CALC_MODULE_CHANGED": (RED, "G4", "計算模組雜湊與釘選值不符"),
    "IC_UNASSESSED_DR_RANKED": (RED, "G4", "SOC 未評估的 DR 出現在排序中"),
    "IC_QUOTE_UNATTRIBUTED": (YELLOW, None, "引號內文字未標出處且找不到原文"),
    "IC_UR_UNADDRESSED": (YELLOW, "G2", "UR 沒有任何有效 DR 回應"),
    "IC_COVERAGE_RECHECK": (YELLOW, "G2", "UR 覆蓋需重判（支撐 DR 已不在有效集合）"),
    "IC_UR_PARTIAL": (YELLOW, "G2", "UR 只被部分回應"),
    "IC_COVERAGE_UNCERTAIN": (YELLOW, "G2", "UR 覆蓋不確定或未判定"),
    "IC_SOC_UNASSESSED": (YELLOW, "G3", "DR 的 SOC 構面未評估"),
    "IC_G3_EXCLUSION_NO_BASIS": (YELLOW, "G3", "G3 排除未記錄設計範圍依據"),
    "IC_DESIGN_ASSUMPTION_UNCONFIRMED": (YELLOW, "G2", "設計假設未獲證據支持"),
    # engine 0.10.0 (handbook v0.10.8, RD-V0108-20261121)
    "IC_GATE_STALE": (RED, None, "Gate 核准所依內容已變更或上游無效（歷史核准不代表目前有效）"),
    "IC_SOC_SIMULATED": (RED, "G3", "SOC 含模擬值（SIMULATED，非研究結果）"),
}
CALC_TOL = 1e-9  # float comparison of a recomputation with the stored value (numerical noise only)


class ReadOnlyView:
    """Shared Memory opened read-only (sqlite mode=ro). Same get / get_entry / latest_version calls as MemoryView,
    so the export helpers work on it, but nothing can be written: historical runs stay byte-identical."""

    def __init__(self, run_dir):
        db = Path(run_dir).resolve() / "memory.sqlite"
        if not db.exists():
            raise FileNotFoundError(db)
        self.run_dir = Path(run_dir).resolve()  # engine 0.11.0: evaluation-mode / sandbox resolution
        self.con = sqlite3.connect(f"file:{quote(db.as_posix(), safe='/:')}?mode=ro", uri=True)

    def close(self):
        self.con.close()

    def latest_version(self, key):
        row = self.con.execute("select max(version) from entries where key=?", (key,)).fetchone()
        return row[0] if row and row[0] is not None else None

    def get_entry(self, key, version=None):
        import json
        if version is None:
            version = self.latest_version(key)
        if version is None:
            return None
        row = self.con.execute("select payload, version, created_at from entries where key=? and version=?",
                               (key, version)).fetchone()
        if not row:
            return None
        return {"payload": json.loads(row[0]), "version": row[1], "created_at": row[2]}

    def get(self, key, version=None):
        e = self.get_entry(key, version)
        return e["payload"] if e else None


def _finding(code, subject, message, *, gate=None, detail=None, evidence_ids=()):
    cls, g, zh = CODES[code]
    return {"code": code, "class": cls, "gate": gate or g, "subject": subject, "label_zh": zh, "message": message,
            "blocking": cls == RED, "detail": detail or {}, "evidence_ids": sorted(set(evidence_ids))}


def state_basis(view) -> dict:
    """The outputs a result would be built on: the current approval of each gate, else the latest proposal."""
    def payload(ref):
        return view.get(ref["key"], ref["version"]) if ref else None
    ap = {g: current_approval(view, g) for g in GATES}
    out = {"approvals": {g: bool(ap[g]) for g in GATES}}
    if ap["G1"]:
        out["env1"], out["env1_basis"] = payload(ap["G1"]["needs_ref"]), "approved"
        out["active_urs"] = set(ap["G1"]["approved_need_ids"])
    else:
        out["env1"], out["env1_basis"] = view.get("stage1/needs"), "proposal"
        out["active_urs"] = {n["need_id"] for n in (out["env1"] or {}).get("needs") or [] if n.get("status") != "abstain"}
    excl = view.get("workflow/exclusions") or {}
    excluded_drs = set(excl.get("G2") or []) | set(excl.get("G3") or [])
    out["excluded_urs"] = set(excl.get("G1") or [])
    if ap["G2"]:
        out["env2"], out["env2_basis"] = payload(ap["G2"]["requirements_ref"]), "approved"
        out["active_drs"] = set(ap["G2"]["active_requirement_ids"]) - excluded_drs
        out["calc2"] = payload(ap["G2"]["calc_ref"])
    elif out["approvals"]["G1"] and view.get("stage2/requirements") is not None:
        out["env2"], out["env2_basis"] = view.get("stage2/requirements"), "proposal"
        out["active_drs"] = {r["requirement_id"] for r in out["env2"].get("requirements") or []} - excluded_drs
        out["calc2"] = view.get("stage2/qfd_calc")
    else:
        out["env2"], out["env2_basis"], out["active_drs"], out["calc2"] = None, None, set(), None
    out["excluded_drs"] = excluded_drs
    if ap["G3"]:
        out["soc"], out["soc_basis"] = payload(ap["G3"]["soc_ref"]), "approved"
        out["calc3"] = payload(ap["G3"]["calc_ref"])
    elif out["approvals"]["G2"] and view.get("stage3/soc") is not None:
        out["soc"], out["soc_basis"], out["calc3"] = view.get("stage3/soc"), "proposal", view.get("stage3/soc_calc")
    else:
        out["soc"], out["soc_basis"], out["calc3"] = None, None, None
    out["pri"] = view.get("stage4/prioritization") if out["approvals"]["G3"] else None
    return out


def historical_gates(view) -> list:
    """What each gate decided, as recorded. Read-only; nothing is re-decided."""
    rows = []
    for g in GATES:
        n = view.latest_version(f"gate/{g}/report") or 0
        last = view.get(f"gate/{g}/report", n) if n else None
        ap_entry = view.get(f"approved/{g}")
        passed = bool(ap_entry) and not ap_entry.get("superseded")
        rows.append({"gate": g, "attempts": n, "last_decision": (last or {}).get("decision"),
                     "last_checked_at": (last or {}).get("checked_at"), "passed": passed,
                     "superseded": bool(ap_entry and ap_entry.get("superseded")),
                     "waived_at_pass": len((ap_entry or {}).get("waived_issue_ids") or []) if passed else 0})
    return rows


def _close(a, b) -> bool:
    if a is None or b is None:
        return a is b
    return math.isclose(float(a), float(b), rel_tol=0, abs_tol=CALC_TOL)


def calculation_findings(basis: dict) -> list:
    """Recompute h, Q, S, M and P from the stored inputs with the pinned functions and compare."""
    out = []
    if scoring.scoring_file_digest() != scoring.PINNED_SHA256:
        out.append(_finding("IC_CALC_MODULE_CHANGED", "calc:module", "scoring module digest differs from the pin"))
        return out
    c2, c3, pri = basis.get("calc2"), basis.get("calc3"), basis.get("pri")
    if c2 and c2.get("h") is not None:
        k = {r["need_id"]: r["score"] for r in c2.get("importance_used") or []}
        rel = {(x["need_id"], x["requirement_id"]): x["strength"] for x in c2.get("relations_used") or []}
        with scoring.decimal_inputs(c2.get("input_mode") == "decimal"):  # engine 0.31.0: independent-mean k
            h = scoring.qfd_importance(k, c2["active_requirement_ids"], rel)
        q = scoring.minmax_qfd(h)
        bad = sorted(d for d in h if not _close(h[d], c2["h"].get(d)) or not _close(q[d], c2["q"].get(d)))
        if bad:
            out.append(_finding("IC_CALC_MISMATCH", "calc:qfd", f"h/Q recomputation differs for {bad}",
                                gate="G2", detail={"requirement_ids": bad}))
    if c3 and c3.get("s") is not None and c3.get("weights"):
        with scoring.decimal_inputs(c3.get("input_mode") == "decimal"):
            s = scoring.soc_weighted(c3["ratings"], c3["weights"])
        bad = sorted(d for d in s if not _close(s[d], c3["s"].get(d)))
        if bad:
            out.append(_finding("IC_CALC_MISMATCH", "calc:soc", f"S recomputation differs for {bad}",
                                gate="G3", detail={"requirement_ids": bad}))
    if pri and c2 and c3 and c2.get("q") is not None and c3.get("s") is not None:
        ranked = [r["requirement_id"] for r in pri.get("requirements") or []]
        unassessed = sorted(rid for rid in ranked if (c3.get("s") or {}).get(rid) is None)
        if unassessed:
            out.append(_finding("IC_UNASSESSED_DR_RANKED", "calc:ranking",
                                f"{unassessed} appear in the ranking without a complete S_j", detail={"requirement_ids": unassessed}))
        try:
            rows = calc.compute_prioritization(c2["q"], c3["s"], pri["integration_weights"])
        except Exception as exc:  # noqa: BLE001 - reported as a finding, never raised into an export
            out.append(_finding("IC_CALC_MISMATCH", "calc:ranking", f"prioritization could not be recomputed: {exc}"))
            return out
        now = {r["requirement_id"]: r for r in rows}
        bad = []
        for r in pri.get("requirements") or []:
            x = now.get(r["requirement_id"])
            if x is None or any(not _close(r.get(f), x.get(f)) for f in ("multiplicative", "weighted_additive")
                                if f in r) or any(r.get(f) != x.get(f) for f in
                                                  ("multiplicative_rank", "weighted_additive_rank", "qfd_only_rank")
                                                  if f in r):
                bad.append(r["requirement_id"])
        if bad or set(now) != set(ranked):
            out.append(_finding("IC_CALC_MISMATCH", "calc:ranking", f"M/P recomputation differs for {sorted(bad)}",
                                detail={"requirement_ids": sorted(bad)}))
    return out


def current_integrity(view, info: dict | None = None) -> dict:
    info = info or {}
    b = state_basis(view)
    evidence = {e["evidence_id"]: e for e in view.get("input/evidence") or []}
    env1, env2, soc = b["env1"] or {}, b["env2"] or {}, b["soc"] or {}
    active_urs, active_drs = b["active_urs"], b["active_drs"]
    findings = []
    # P0-01 / P1-6: references to DRs / URs that are no longer active
    if b["env2"]:
        reqs_active = [r for r in env2.get("requirements") or [] if r.get("requirement_id") in active_drs]
        excluded = {r.get("requirement_id") for r in env2.get("requirements") or []} - active_drs
        for code, subj, msg, x in csi.reference_findings(reqs_active, env2.get("dr_details") or [], active_drs,
                                                          active_urs, excluded, b["excluded_urs"]):
            refs = x.get("invalid_refs") or {r: ["depends_on"] for r in x.get("invalid") or []}
            findings.append(_finding("IC_DR_REFERENCE_INVALID", subj, msg, detail={"source_code": code, "refs": refs}))
    # P1-3/4: verbatim quotations in the outputs the result is built on
    stage_of = [("G1", env1), ("G2", env2), ("G3", soc)]
    internal = csi.internal_texts(env1, env2, soc)
    unattributed = 0
    for gate, payload in stage_of:
        if not payload:
            continue
        # 0.10.0 (handbook v0.10.8): today's check uses the corrected evidence-aware attribution for every run; the
        # CSI-0.1 proximity window was verified to produce false positives (attribution_audit.py). The historical gate
        # reports of a run keep what its own rule found.
        for code, subj, msg, eids, content in csi.quote_findings(payload, evidence, internal=internal,
                                                                 attribution=csi.ATTR_EVIDENCE):
            if code == "QUOTE_UNATTRIBUTED_NOT_FOUND":  # quotation marks without an evidence ID: a note, as in CSI-0.1
                unattributed += 1
                continue
            ic = {"QUOTE_NOT_IN_EVIDENCE": "IC_QUOTE_NOT_IN_EVIDENCE",
                  "QUOTE_SOURCE_MISATTRIBUTED": "IC_QUOTE_SOURCE_MISATTRIBUTED"}[code]
            findings.append(_finding(ic, subj, msg, gate=gate, detail=content, evidence_ids=eids))
    # cited evidence IDs that do not exist
    cited = []
    for n in env1.get("needs") or []:
        if n.get("need_id") in active_urs:
            cited.append(("G1", n["need_id"], n.get("evidence_ids") or []))
    for r in env2.get("requirements") or []:
        if r.get("requirement_id") in active_drs:
            cited.append(("G2", r["requirement_id"], r.get("evidence_ids") or []))
    for a in soc.get("assessments") or []:
        if a.get("requirement_id") in active_drs:
            cited.append(("G3", a["requirement_id"], a.get("evidence_ids") or []))
    for dd in env2.get("dr_details") or []:  # 0.9.4: counter-evidence recorded by a post-run correction
        if isinstance(dd, dict) and dd.get("requirement_id") in active_drs:
            ce = [e for a in dd.get("design_assumptions") or [] if isinstance(a, dict)
                  for e in a.get("counter_evidence_ids") or []]
            if ce:
                cited.append(("G2", dd["requirement_id"], ce))
    for gate, subj, ids in cited:
        missing = sorted(e for e in ids if e not in evidence)
        if missing:
            findings.append(_finding("IC_EVIDENCE_NOT_FOUND", subj, f"{subj} cites evidence IDs that do not exist: {missing}",
                                     gate=gate, evidence_ids=missing))
    # P1-5 / P1-10: coverage recomputed from active DRs only (full / partial / unaddressed / uncertain kept apart)
    coverage = None
    if b["env2"] and active_drs:
        coverage = csi.effective_coverage(env2, active_urs, active_drs)
        code_of = {"unaddressed": "IC_UR_UNADDRESSED", "needs_recheck": "IC_COVERAGE_RECHECK", "partial": "IC_UR_PARTIAL",
                   "uncertain": "IC_COVERAGE_UNCERTAIN", "unresolved": "IC_COVERAGE_UNCERTAIN"}
        for nid, x in coverage.items():
            c = code_of.get(x["recomputed"])
            if c:
                findings.append(_finding(c, nid, f"{nid}: claimed {x['claimed']}, recomputed {x['recomputed']} from active "
                                                 f"DRs {x['active_supporting']}" +
                                         (f"; no longer active: {x['inactive_claimed']}" if x["inactive_claimed"] else "")
                                         + (f"; gap: {x['gap']}" if x.get("gap") else "")
                                         + ("; sub-aspects: " + ", ".join(f"{a} {y['recomputed']}"
                                                                          for a, y in x["aspects"].items())
                                            if x.get("aspects") else ""), detail=x))
    # P0-03: SOC abstention stays visible; an unassessed DR is never shown as scored
    if b["calc3"] is not None:
        for rid in sorted(set(b["calc3"].get("missing") or []) & active_drs):
            findings.append(_finding("IC_SOC_UNASSESSED", rid, f"{rid}: at least one SOC dimension has no rating; the DR "
                                                               "stays unassessed (no score, no zero)"))
    for d in view.get("human/decisions") or []:
        if d.get("decision") == "explicitly_not_evaluate" and str(d.get("request_id", "")).startswith("REQ-G3-") \
                and not (d.get("payload") or {}).get("exclusion_basis"):
            for s in d.get("subjects") or []:
                rid = s.split("|")[0]
                findings.append(_finding("IC_G3_EXCLUSION_NO_BASIS", rid,
                                         f"{rid} was excluded at G3 ({d.get('request_id')}) without a recorded design-scope "
                                         "basis; if the reason was missing SOC information, the DR should have stayed "
                                         "unassessed", detail={"request_id": d.get("request_id"),
                                                               "rationale": d.get("rationale")}))
    for dd in env2.get("dr_details") or []:
        if not isinstance(dd, dict) or dd.get("requirement_id") not in active_drs:
            continue
        for idx, a in enumerate(dd.get("design_assumptions") or [], 1):
            if isinstance(a, dict) and a.get("status") != "supported":
                # 0.9.3: the assumption's position in the DR's list keeps several assumptions of one DR apart
                extra = ""  # 0.9.4: counter-evidence and an unverified mitigation stay visible in the message
                if a.get("counter_evidence_ids"):
                    extra += f"; counter-evidence {', '.join(a['counter_evidence_ids'])}"
                if a.get("mitigation_effectiveness"):
                    extra += f"; mitigation effectiveness {a['mitigation_effectiveness']}"
                findings.append(_finding("IC_DESIGN_ASSUMPTION_UNCONFIRMED", dd["requirement_id"],
                                         f"{dd['requirement_id']}: design assumption #{idx} [{a.get('status')}] "
                                         f"{a.get('assumption')}{extra}", detail={**a, "assumption_index": idx},
                                         evidence_ids=a.get("evidence_ids") or []))
    findings += calculation_findings(b)
    # 0.10.0: cross-gate validity (a historical pass never covers changed content) and simulated SOC values
    from . import dependency, soc_provenance
    try:
        validity = dependency.gate_validity(view)
    except Exception as exc:  # noqa: BLE001 - an unreadable basis is reported, never treated as valid
        validity = [{"gate": "G1", "state": "invalid_dependency", "changed": [f"unreadable: {exc}"], "changed_zh": [],
                     "state_zh": dependency.STATE_ZH["invalid_dependency"], "recompute": []}]
    for r in validity:
        if r["state"] in ("stale", "invalid_dependency"):
            findings.append(_finding("IC_GATE_STALE", f"gate:{r['gate']}",
                                     f"{r['gate']} was approved, but {r['state']}: changed {r['changed'] or ['upstream']}"
                                     f"; recompute {r['recompute'] or ['downstream']}; the gate must be re-validated",
                                     gate=r["gate"], detail={"changed": r["changed"], "recompute": r["recompute"]}))
    try:
        prov = soc_provenance.for_view(view)
    except Exception:  # noqa: BLE001 - views without these keys (test doubles)
        prov = {"simulated": [], "counts": {}}
    from . import evaluation_mode as em
    mode = em.for_run(info, view)
    development_labels = {}
    if prov["simulated"] and mode["mode"] == em.DEVELOPMENT:
        # engine 0.11.0 (v0.10.9-dev): in DEVELOPMENT mode a labelled simulated value is permitted and is NOT a defect;
        # it is reported as a development label (every output says DEVELOPMENT / SIMULATED), never as an issue
        development_labels["simulated_soc_cells"] = [f"{r}:{d}" for r, d in prov["simulated"]]
    elif prov["simulated"]:
        findings.append(_finding("IC_SOC_SIMULATED", "soc:simulated",
                                 f"{len(prov['simulated'])} SOC value(s) are SIMULATED (no evidence): "
                                 + ", ".join(f"{r}.{d}" for r, d in prov["simulated"][:20])
                                 + "; a simulated value is never a research or design result",
                                 detail={"cells": [f"{r}:{d}" for r, d in prov["simulated"]]}))
    red = [f for f in findings if f["class"] == RED]
    yellow = [f for f in findings if f["class"] == YELLOW]
    status = "blocked" if red else "review_required" if yellow else "pass"
    return {"status": status, "status_zh": STATUS_ZH[status], "checked_at": now_iso(),
            "basis": {"stage1": b["env1_basis"], "stage2": b["env2_basis"], "stage3": b["soc_basis"],
                      "approvals": b["approvals"]},
            "counts": {"red": len(red), "yellow": len(yellow)},
            "evaluation_mode": mode, "development_labels": development_labels,
            "notes": {"unattributed_quotations_not_found": unattributed},
            "findings": findings, "coverage": coverage,
            "historical_gates": historical_gates(view), "gate_validity": validity,
            "soc_provenance_counts": prov.get("counts"),
            "note": "Current integrity is re-validated from the run's current state; historical gate decisions are "
                    "shown as recorded and are not rewritten. A historical pass never overrides a current blocking "
                    "finding."}


def analysis_status(view, integrity: dict, registry: dict | None = None, review: dict | None = None) -> dict:
    """complete / partial / blocked_diagnostic. Blocked: the run has not passed G4 with a recorded design-team
    decision, or the current integrity check finds a confirmed error. Partial: no confirmed error, but a UR has no
    active DR, a coverage status must be re-judged, a G3 exclusion has no recorded basis, or an issue is still
    unresolved. Complete otherwise. Development-test designation is kept separately."""
    st = view.get("workflow/state") or {}
    completed = st.get("status") == "completed"
    decided = view.get("stage4/final_selection") is not None and view.get("human/method_decision") is not None
    reasons = []
    if not completed:
        reasons.append(f"Run 尚未完成四道 Gate（目前 {st.get('phase')}／{st.get('status')}）")
    elif not decided:
        reasons.append("尚無設計團隊的方法決策")
    red = [f for f in integrity["findings"] if f["class"] == RED]
    if red:
        reasons.append(f"目前完整性檢核有 {len(red)} 項確認錯誤（紅字）")
    if registry is not None:  # 0.9.3: a confirmed error in the shared registry (e.g. found by a post-run review)
        extra = [i for i in registry["items"] if i["blocking"] and not (i.get("current_integrity") or {}).get("class") == RED]
        if extra:
            reasons.append(f"議題登錄另有 {len(extra)} 項確認錯誤（紅字）：{', '.join(i['issue_id'] for i in extra)}")
    blocked = bool(reasons)
    partial = []
    codes = {}
    for f in integrity["findings"]:
        codes.setdefault(f["code"], []).append(f["subject"])
    if codes.get("IC_UR_UNADDRESSED"):
        partial.append(f"{len(codes['IC_UR_UNADDRESSED'])} 項 UR 沒有任何有效 DR 回應：{', '.join(codes['IC_UR_UNADDRESSED'])}")
    rc = codes.get("IC_COVERAGE_RECHECK", []) + codes.get("IC_COVERAGE_UNCERTAIN", [])
    if rc:
        partial.append(f"{len(rc)} 項 UR 覆蓋需重判或不確定：{', '.join(rc)}")
    if codes.get("IC_G3_EXCLUSION_NO_BASIS"):
        partial.append(f"G3 排除 {', '.join(codes['IC_G3_EXCLUSION_NO_BASIS'])} 未記錄設計範圍依據")
    if codes.get("IC_SOC_UNASSESSED"):
        partial.append(f"SOC 未評估：{', '.join(codes['IC_SOC_UNASSESSED'])}")
    if registry is not None:
        unresolved = [i for i in registry["items"] if i["status"] == "unresolved" and i["class"] == YELLOW]
        if unresolved:
            from .issue_registry import CATEGORY_ZH, category_of
            kinds = {}
            for i in unresolved:  # 0.9.3: what the open review work is (post-run review classes when present)
                c = category_of(i)  # 0.9.5: the same categories as both deliverables
                k = "需覆核" if c in (None, "unclassified") else CATEGORY_ZH[c]
                kinds[k] = kinds.get(k, 0) + 1
            detail = "、".join(f"{k} {n}" for k, n in kinds.items()) if len(kinds) > 1 or "需覆核" not in kinds else ""
            partial.append(f"{len(unresolved)} 項需覆核議題仍未解決" + (f"（{detail}）" if detail else ""))
    kind = "blocked_diagnostic" if blocked else ("partial" if partial else "complete")
    out = {"analysis_status": kind, "label_zh": ANALYSIS_ZH[kind], "short_zh": ANALYSIS_SHORT_ZH[kind],
           "blocked_reasons": reasons, "partial_reasons": partial, "completed": completed, "decided": decided,
           "integrity_status": integrity["status"], "rule": "current", "rule_zh": "現行規則（任何未解決議題 → 部分結果）"}
    if registry is not None and not blocked:
        # 0.9.5: the release criteria become the rule only when the researcher's adoption (PRR-D14) is recorded
        # through the post-run decision submission; a confirmed error or an unfinished run stays blocked regardless
        from . import release_criteria
        try:
            ctx = release_criteria.context_from_view(view, review)
        except Exception:  # noqa: BLE001 - a view without these keys (test doubles, older runs): nothing adopted
            ctx = None
        if release_criteria.adoption(ctx):
            rc = release_criteria.evaluate(integrity, registry, review, out, ctx)
            k2 = rc["would_be_status"]
            out.update(
                analysis_status=k2, rule=release_criteria.VERSION, rule_zh=f"{release_criteria.VERSION}（{rc['adopted_by']}）",
                label_zh=("開發試行分析完成（非產品驗證、非正式研究評估）" if k2 == "complete" else ANALYSIS_ZH[k2]),
                short_zh=("開發試行分析完成" if k2 == "complete" else ANALYSIS_SHORT_ZH[k2]),
                partial_reasons=[f"{c['id']} 未通過：{c['text_zh']}（{c['open_count']} 項）" for c in rc["criteria"]
                                 if c["status"] == "fail"],
                layers=rc["layers"])
    return out
