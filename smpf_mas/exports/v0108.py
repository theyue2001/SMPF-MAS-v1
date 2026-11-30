"""Export additions of handbook v0.10.8 (engine 0.10.0, RD-V0108-20261121). Read-only.

Both deliverables are built from the same model, so the version identifiers, URs, DRs, ratings and statuses are the
same in SMPF_Results.xlsx and SMPF_Quality_House.pdf. This module adds:

  governance (every run)    historical gate passes next to their CURRENT validity, FINAL eligibility, SOC provenance
                            (candidate / approved / abstention / human / SIMULATED), the independent exact verification
                            and the G4 robustness analyses (descriptive; nothing changes)
  v0108 (v0.10.8 runs)      evidence audit and coverage, the reasons of both classification layers and the UR
                            justification, the Evidence -> UR -> objective -> DR -> verification chain, structured
                            relation notes, the matrix profile (0 vs null) and the consequence basis of k
"""
from __future__ import annotations

from .. import dependency, robustness, rules_v0108, soc_provenance, verify_calc
from ..views import current_approval

STATE_ZH = dependency.STATE_ZH


def collect_governance(v, info: dict, model: dict, sandbox: bool) -> dict:
    from .. import rules_r3
    prov = soc_provenance.r3_relabel(v, soc_provenance.for_view(v), rules_r3.is_r3(info.get("config")))
    fin = dependency.final_status(v, model.get("integrity"), sandbox=sandbox, simulated=bool(prov["simulated"]))
    ap2, ap3 = current_approval(v, "G2"), current_approval(v, "G3")
    calc2 = v.get(ap2["calc_ref"]["key"], ap2["calc_ref"]["version"]) if ap2 else None
    calc3 = v.get(ap3["calc_ref"]["key"], ap3["calc_ref"]["version"]) if ap3 else None
    pri = v.get("stage4/prioritization")
    ver = verify_calc.verify(calc2, calc3, pri)
    rob = None
    stored = v.get("stage4/robustness") if rules_v0108.is_v0108(info.get("config")) else None
    if stored is not None:
        rob = stored
    elif calc2 and calc3 and pri and calc3.get("s") is not None:
        rob = robustness.analyse(calc2, calc3, pri, (info.get("config") or {}).get("sensitivity_alphas"),
                                 {r for r, _ in prov["simulated"]})
    return {"validity": fin["gates"], "final": {"final_eligible": fin["final_eligible"],
                                                "blocking_reasons": fin["blocking_reasons"]},
            "soc_provenance": prov, "simulated": bool(prov["simulated"]),
            "stale": any(r["state"] in ("stale", "invalid_dependency") for r in fin["gates"]),
            "verification": ver, "robustness": rob}


def collect_v0108(v, info: dict, model: dict, env1: dict, env2: dict) -> dict | None:
    if not rules_v0108.is_v0108(info.get("config")):
        return None
    active_urs = {n["need_id"] for n in model["needs"]}
    drs = set(model["dr_ids"])
    evidence = {e["evidence_id"]: e for e in v.get("input/evidence") or []}
    usable = {eid: e for eid, e in evidence.items()}
    excl = set(((v.get("workflow/exclusions") or {}).get("G1")) or [])
    cov = rules_v0108.evidence_coverage(env1 or {}, usable, active_urs, excl)
    details = {d.get("need_id"): d for d in (env1 or {}).get("ur_details") or [] if isinstance(d, dict)}
    imp = v.get("stage2/importance") or {}
    props = {p.get("need_id"): p for p in imp.get("proposals") or [] if isinstance(p, dict)}
    needs = {n["need_id"]: n for n in model["needs"]}
    reasons = []
    for nid in sorted(active_urs):
        d = details.get(nid) or {}
        cr = d.get("classification_rationale") or {}
        p = props.get(nid) or {}
        reasons.append({"need_id": nid, "evidence_ids": needs[nid]["evidence_ids"], "text": needs[nid]["text"],
                        "experience_level": needs[nid]["experience_level"], "design_category": needs[nid]["design_category"],
                        "experience_level_reason": cr.get("experience_level"),
                        "design_category_reason": cr.get("design_category"),
                        "justification": d.get("justification"), "support_type": d.get("support_type"),
                        "k": needs[nid].get("k"), "unmet_consequences": p.get("unmet_consequences"),
                        "frequency_note": p.get("frequency_note")})
    dd = {d.get("requirement_id"): d for d in (env2 or {}).get("dr_details") or [] if isinstance(d, dict)}
    chain = []
    for rid in model["dr_ids"]:
        d = dd.get(rid) or {}
        b = d.get("evidence_basis") or {}
        chain.append({"requirement_id": rid, "need_ids": sorted(set(d.get("primary_need_ids") or [])
                                                                | set(d.get("secondary_need_ids") or [])),
                      "functional_objective": d.get("functional_objective"),
                      "principal_requirement": d.get("principal_requirement"),
                      "verification_criteria": d.get("verification_criteria") or [],
                      "user_evidence_ids": b.get("user_evidence_ids") or [], "design_inference": b.get("design_inference"),
                      "technical_assumptions": b.get("technical_assumptions") or []})
    notes = [x for x in (env2 or {}).get("relation_notes") or []
             if isinstance(x, dict) and x.get("requirement_id") in drs and x.get("need_id") in active_urs]
    nd = {n["need_id"]: n for n in model["needs"]}
    reqs = {r["requirement_id"]: {"requirement_id": r["requirement_id"],
                                  "relations": [{"need_id": nid, "strength": model["relations"].get(f"{nid}|{r['requirement_id']}")}
                                                for nid in nd]} for r in model["requirements"]}
    profile = rules_v0108.matrix_profile({"requirements": list(reqs.values())}, nd, drs)
    uncovered = [c for c in (model.get("v0107") or {}).get("coverage") or [] if c.get("status") != "full"]
    return {"evidence_audit": [a for a in (env1 or {}).get("evidence_audit") or [] if isinstance(a, dict)],
            "evidence_coverage": cov, "ur_reasons": reasons, "dr_chain": chain, "relation_notes": notes,
            "matrix_profile": profile, "incomplete_coverage": uncovered,
            "importance_distribution": rules_v0108.importance_distribution([n.get("k") for n in model["needs"]])}


def summary_rows(m) -> list:
    """(label, value) rows for the description sheet / the governance page (same text in both files)."""
    gov = m.get("governance") or {}
    rows = []
    if gov:
        rows.append(("Gate 目前有效性", "；".join(f"{r['gate']} {'歷史通過' if r['historical_passed'] else '未通過'}→"
                                              f"{r['state_zh']}" for r in gov["validity"])))
        fin = gov["final"]
        if m.get("r3"):  # engine 0.19.0 (R3 B7, R10): the R3 formal eligibility, kept apart from completeness
            fe = m["r3"]["release"]["formal_eligibility"]
            rows.append(("正式最終結果資格", "符合" if fe["eligible"] else "不符合：" + "；".join(fe["reasons"])))
        else:
            rows.append(("正式最終結果資格", "符合" if fin["final_eligible"] else "不符合：" + "；".join(fin["blocking_reasons"])))
        c = gov["soc_provenance"]["counts"]
        rows.append(("SOC 來源", "、".join(f"{soc_provenance.STATE_ZH[k]} {n}" for k, n in c.items() if n) or "無 SOC 評分"))
        if gov["simulated"]:
            rows.append(("SOC 模擬值", f"含 {len(gov['soc_provenance']['simulated'])} 個 SIMULATED 值（無證據）："
                                       "S、M、P 與排序僅供流程測試，不是研究或設計結果"))
        ver = gov["verification"]
        rows.append(("獨立驗算", {"verified": "精確重算一致（h、Q、S、M、P、三種名次與並列）",
                                 "mismatch": "精確重算不一致（見「獨立驗算」）", "input_error": "無法驗算：" + "；".join(ver["notes"]),
                                 "not_computed": "尚無可驗算的計算"}[ver["status"]]))
    return rows
