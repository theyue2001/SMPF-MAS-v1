"""Reporting facts for the CSI-0.1 deliverables (engine 0.8.0, RD-CSI-20261118; P0-7, P1-4, P2-4, P2-5, P2-8).

Collected at export time from the run's approved snapshots and gate reports; read-only, nothing is stored in the
run. Used by the decision-oriented PDF pages and the extra workbook sheets. Every item is a structural fact
(an issue state, a set comparison, an ID reference); nothing is scored or decided here.
"""
from __future__ import annotations

from itertools import combinations

from . import csi

ROOF_STATES = ("unassessed", "screened", "reviewed", "approved")
ROOF_STATE_ZH = {"unassessed": "未評估", "screened": "已初篩", "reviewed": "已深審（AI）", "approved": "已由人確認"}
ROOF_FLAG_ZH = {"no_flag": "無旗標", "synergy": "協同", "conflict": "衝突", "dependency": "相依", "uncertain": "不確定",
                "high_risk": "高風險", None: "—"}
RESOLUTION_ZH = {"unresolved": "未解決", "approved_exception": "核准的非阻擋例外", "informational": "資訊",
                 "resolved": "重檢不再出現（未必已修正；見議題登錄）"}


# ----------------------------------------------------------------- P0-7 issue ledger
def issue_ledger(view) -> dict:
    """Per gate: the latest report's issue states, the issues resolved during the gate (raised in an earlier attempt,
    absent from the final one), the approved exceptions (accepted by a person; never counted as resolved) and any
    approved exception of a code that CSI-0.1 treats as not waivable (possible only in runs before 0.8.0)."""
    out = {}
    for gate in ("G1", "G2", "G3", "G4"):
        n = view.latest_version(f"gate/{gate}/report") or 0
        if not n:
            continue
        reps = [view.get(f"gate/{gate}/report", v) for v in range(1, n + 1)]
        last = reps[-1]
        final_keys = {(i["code"], i["subject"]) for i in last["issues"]}
        seen = {}
        for r in reps[:-1]:
            for i in r["issues"]:
                if i["resolution"] != "informational":
                    seen[(i["code"], i["subject"])] = i
        resolved = [{"code": c, "subject": s} for (c, s) in sorted(seen) if (c, s) not in final_keys]
        counts = {"unresolved": 0, "approved_exception": 0, "informational": 0}
        state = {"open": "unresolved", "waived_by_human": "approved_exception", "informational": "informational",
                 "carried_forward": "unresolved"}  # 0.38.0 B1-GEN1: a carried limitation is still unresolved
        for i in last["issues"]:
            counts[state[i["resolution"]]] += 1
        exc = [{"code": i["code"], "subject": i["subject"], "message": i["message"][:300]}
               for i in last["issues"] if i["resolution"] == "waived_by_human"]
        out[gate] = {"attempts": len(reps), "final_decision": last["decision"], "counts": dict(counts, resolved=len(resolved)),
                     "resolved": resolved, "approved_exceptions": exc,
                     "non_waivable_accepted": [e for e in exc if e["code"] in csi.NON_WAIVABLE_CODES],
                     "unresolved": [{"code": i["code"], "subject": i["subject"]} for i in last["issues"]
                                    if i["resolution"] == "open"]}
    return out


# ----------------------------------------------------------------- P2-4 roof states
def roof_states(env2: dict, active: list, waivers: dict) -> dict:
    """Every unordered pair of active DRs: unassessed / screened / reviewed / approved, with the screening flag."""
    act = sorted(active)
    screen = {}
    for s in (env2 or {}).get("roof_screening") or []:
        if isinstance(s, dict):
            a, _, b = str(s.get("pair_id") or s.get("pair") or "").partition("~")
            screen[tuple(sorted((a.strip(), b.strip())))] = s
    deep = {}
    for r in (env2 or {}).get("roof") or []:
        if isinstance(r, dict):
            deep[tuple(sorted((str(r.get("requirement_a")), str(r.get("requirement_b")))))] = r
    accepted = set()
    for w in (waivers or {}).values():
        if w.get("code") in ("ROOF_NEEDS_REVIEW", "ROOF_HIGH_RISK", "ROOF_DEEP_REVIEW_MISSING"):
            a, _, b = str(w.get("subject") or "").replace("roof:", "").partition("~")
            accepted.add(tuple(sorted((a.strip(), b.strip()))))
    rows = []
    for a, b in combinations(act, 2):
        k = (a, b)
        s, d = screen.get(k), deep.get(k)
        if d is not None and (k in accepted or d.get("status") == "approved"):
            st = "approved"
        elif d is not None:
            st = "reviewed"
        elif s is not None:
            st = "screened"
        else:
            st = "unassessed"
        rows.append({"pair": f"{a}~{b}", "state": st, "screen": (s or {}).get("screen"),
                     "correlation": (d or {}).get("correlation"), "deep_status": (d or {}).get("status"),
                     "note": (d or {}).get("rationale") or (s or {}).get("note")})
    counts = {k: sum(1 for r in rows if r["state"] == k) for k in ROOF_STATES}
    return {"pairs": len(rows), "counts": counts, "rows": rows,
            "note": "初篩無旗標不代表證明無關；未評估的配對留空，不計入 h_j"}


# ----------------------------------------------------------------- P2-5 cross-functional / dependencies
def dependencies(env2: dict, active: list) -> dict:
    reqs = [r for r in (env2 or {}).get("requirements") or [] if r.get("requirement_id") in set(active)]
    dets = {d.get("requirement_id"): d for d in (env2 or {}).get("dr_details") or [] if isinstance(d, dict)}
    graph = csi.dependency_graph(reqs, list(dets.values()), set(active))
    dependents = {}
    for rid, g in graph.items():
        for x in g["depends_on"]:
            dependents.setdefault(x, []).append(rid)
    rows = []
    for rid in active:
        t = dets.get(rid, {}).get("dr_type")
        inferred = t is None and bool(dependents.get(rid))
        rows.append({"requirement_id": rid, "dr_type": t,
                     "role": ("cross_functional_requirement" if t == "cross_functional_requirement" or inferred else t),
                     "role_source": "dr_type" if t else ("inferred_from_text_references" if inferred else None),
                     "depends_on": graph.get(rid, {}).get("depends_on", []),
                     "dependency_source": graph.get(rid, {}).get("source"),
                     "dependents": sorted(dependents.get(rid, [])),
                     "design_assumptions": dets.get(rid, {}).get("design_assumptions") or []})
    return {"rows": rows, "cross_functional": [r["requirement_id"] for r in rows
                                               if r["role"] == "cross_functional_requirement"]}


# ----------------------------------------------------------------- P1-4 coverage
def coverage(env2: dict, need_ids: list, active: list) -> dict:
    eff = csi.effective_coverage(env2 or {}, set(need_ids), set(active))
    groups = {g: [] for g in csi.COVERAGE_GROUP_ZH}
    for nid, x in eff.items():
        groups[csi.COVERAGE_GROUP[x["recomputed"]]].append(nid)
    return {"per_ur": eff, "groups": groups}


# ----------------------------------------------------------------- P0-3 quotations in the approved outputs
def quote_summary(evidence: dict, *payloads, attribution: str = csi.ATTR_PROXIMITY) -> dict:
    internal = csi.internal_texts(*payloads)
    rows = []
    for p in payloads:
        for code, subj, msg, eids, content in csi.quote_findings(p or {}, evidence, internal=internal,
                                                                 attribution=attribution):
            if code != "QUOTE_UNATTRIBUTED_NOT_FOUND":
                rows.append({"code": code, "subject": subj, "field": content["field"], "quote": content["quote"],
                             "cited": content["cited"]})
    return {"count": len(rows), "rows": rows}


# ----------------------------------------------------------------- P2-8 result status
def result_status(model: dict, ledger: dict, cov: dict, g3_no_basis: list, info: dict) -> dict:
    reasons = []
    if cov["groups"]["unaddressed"]:
        reasons.append(f"{len(cov['groups']['unaddressed'])} 項 UR 沒有任何有效 DR 回應：{', '.join(cov['groups']['unaddressed'])}")
    if cov["groups"]["unresolved"]:
        reasons.append(f"{len(cov['groups']['unresolved'])} 項 UR 覆蓋狀態待重判或證據不足：{', '.join(cov['groups']['unresolved'])}")
    nw = [f"{g}:{e['code']}:{e['subject']}" for g, x in ledger.items() for e in x["non_waivable_accepted"]]
    if nw:
        reasons.append(f"{len(nw)} 項相依或證據錯誤以豁免處理（CSI-0.1 不允許）：{', '.join(nw[:6])}")
    if g3_no_basis:
        reasons.append(f"G3 排除 {', '.join(g3_no_basis)} 時未記錄設計範圍依據（可能因 SOC 資訊不足而排除）")
    open_ = [f"{g}:{u['code']}" for g, x in ledger.items() for u in x["unresolved"]]
    if open_:
        reasons.append(f"{len(open_)} 項議題未解決")
    complete = not reasons
    final = model["status"] == "FINAL"
    cfg = info.get("config") or {}
    data = ("formal_evaluation" if cfg.get("formal_evaluation") and cfg.get("frozen") else
            "synthetic_test" if model["case"]["case_type"] == "synthetic" else "development_test")
    zh = {"formal_evaluation": "正式評估", "synthetic_test": "合成工程測試", "development_test": "開發測試（非正式評估）"}
    label = "｜".join([zh[data], "最終排序：研究者預登錄排序政策（乘法式 M）" if model.get("r3") else
                      ("設計團隊已決策" if final else "暫定（尚無設計團隊決策）"),
                      "完整結果" if complete else "部分結果"])
    return {"completeness": "complete" if complete else "partial", "decision": "final_decision" if final else "provisional",
            "data": data, "label_zh": label, "partial_reasons": reasons,
            "not_empirical_validation": True}


def g3_exclusions_without_basis(view) -> list:
    out = []
    for d in view.get("human/decisions") or []:
        if d.get("decision") == "explicitly_not_evaluate" and str(d.get("request_id", "")).startswith("REQ-G3-") \
                and not (d.get("payload") or {}).get("exclusion_basis"):
            out += [s.split("|")[0] for s in d.get("subjects") or []]
    return sorted(set(out))


def build(view, info: dict, model: dict, env1: dict, env2: dict, soc_env: dict | None, evidence: dict) -> dict:
    """The CSI reporting section of an export model."""
    active = model["dr_ids"]
    need_ids = [n["need_id"] for n in model["needs"]]
    ledger = issue_ledger(view)
    cov = coverage(env2, need_ids, active)
    no_basis = g3_exclusions_without_basis(view)
    deps = dependencies(env2, active)
    reqs_active = [r for r in (env2 or {}).get("requirements") or [] if r.get("requirement_id") in set(active)]
    excluded = {r.get("requirement_id") for r in (env2 or {}).get("requirements") or []} - set(active)
    refs = csi.reference_findings(reqs_active, (env2 or {}).get("dr_details") or [], set(active), set(need_ids),
                                  excluded, set())
    prov = {}
    for e in model["evidence"]:
        c = csi.provenance_class(evidence.get(e["evidence_id"]))
        prov[c] = prov.get(c, 0) + 1
    return {
        "rules": info.get("config", {}).get("csi_rules"),
        "engine_rules_applied_in_run": csi.is_csi(info.get("config")),
        "result_status": result_status(model, ledger, cov, no_basis, info),
        "issue_ledger": ledger,
        "coverage": cov,
        "roof_states": roof_states(env2, active, view.get("workflow/waivers") or {}),
        "dependencies": deps,
        "invalid_references": [{"code": c, "subject": s, "message": m, "refs": x.get("invalid_refs") or x.get("invalid")}
                               for c, s, m, x in refs],
        "quotes": quote_summary(evidence, env1, env2, soc_env,
                                attribution=csi.attribution_mode(info.get("config"))),
        "evidence_by_provenance": prov,
        "g3_exclusions_without_basis": no_basis,
        "relation_notes": {f"{x.get('requirement_id')}|{x.get('need_id')}": x
                           for x in (env2 or {}).get("relation_notes") or [] if isinstance(x, dict)},
        "soc_dimension_rationales": [x for x in (soc_env or {}).get("dimension_rationales") or [] if isinstance(x, dict)],
        "dr_types": {r["requirement_id"]: r["dr_type"] for r in deps["rows"]},
    }
