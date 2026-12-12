"""Export additions of handbook v0.10.9-dev (engine 0.11.0, RD-V0109-20261122). Read-only; the workbook and the PDF are
built from the same model, so every number and label below is identical in both files.

  evaluation mode       DEVELOPMENT / FORMAL, the four governance concepts side by side (historical approval, current
                        validity, development completion, formal eligibility - the last computed from data provenance)
  SOC sources           SIMULATED vs participant vs AI candidate vs researcher-reviewed vs abstained, per cell and counted
  G2 audit              open G2 issues with UR / DR / Evidence IDs and category, the agents' proposals, the independent
                        re-check verdicts and whether a recorded decision (real or SIMULATED) applied them
  coverage, k, r        the coverage gaps, the k re-assessment, the relation matrix profile and re-checks (cells derived from the active case)
  conflicts             one state per DR pair (identified / confirmed / proposed / resolved / resolved_simulated)
  mandatory reviews     one state per tagged DR (pending / acknowledged_only / analysis_proposed / reviewed_*)
  issue governance      the five classes (verified / accepted limitation / simulated development decision / pending /
                        unverified disappearance)
  robustness additions  normalisation-anchor removal and the relative-zero notes (Q_j = 0 is not "no value")
  matrix continuation   the full UR x DR matrix split into readable column blocks (0 = assessed none, — = not assessed)
"""
from __future__ import annotations

from .. import conflicts, evaluation_mode, g2_audit, mandatory_review, robustness, soc_provenance
from ..views import current_approval

MATRIX_BLOCK = 11  # DR columns per readable continuation block


def _method_decision_simulated(v) -> bool:
    fork = evaluation_mode.sandbox_fork_time(v)
    for d in v.get("human/decisions") or []:
        if "method_decision" in (d.get("payload") or {}):
            if evaluation_mode.is_simulated_decision(d) or (fork and str(d.get("decided_at") or "") > str(fork)):
                return True
    md = v.get("human/method_decision") or {}
    return str(md.get("approved_by_role") or "").lower().startswith("simulated")


def collect(v, info: dict, model: dict) -> dict:
    el = evaluation_mode.eligibility(v, info, model.get("integrity"))
    mode = el["mode"]
    prov = soc_provenance.for_view(v, participant=evaluation_mode.participant_ratings_required(
        info.get("config"), mode["source"] == "pilot_sandbox"))
    from .. import rules_r3
    prov = soc_provenance.r3_relabel(v, prov, rules_r3.is_r3(info.get("config")))  # engine 0.19.0 (R3 B7)
    by_source = {}
    for rid, row in prov["cells"].items():
        for d, c in row.items():
            by_source[c["state"]] = by_source.get(c["state"], 0) + 1
    source_counts = {"simulated": by_source.get("simulated", 0), "participant": by_source.get("participant", 0),
                     "participant_missing": by_source.get("participant_missing", 0),
                     "ai_candidate": by_source.get("approved_candidate", 0) + by_source.get("candidate", 0),
                     "human_reviewed": by_source.get("human_reviewed", 0), "abstain": by_source.get("abstain", 0),
                     "user_consensus": by_source.get("user_consensus", 0),
                     "independent_mean": by_source.get("independent_mean", 0)}
    audit = None
    try:
        audit = g2_audit.report(v, info)
    except Exception:  # noqa: BLE001 - a run without G1 / G2 approvals has no G2 audit
        audit = None
    applied = {}
    for op in model.get("corrections") or []:
        ref = op.get("audit_ref") or (f"{op.get('requirement_id')}|{op.get('need_id')}" if op.get("type") == "relation_strength"
                                      else op.get("need_id") if op.get("type") == "importance_k" else op.get("pair"))
        if ref:
            applied[str(ref)] = {"decision_ref": op.get("decision_ref"), "verified": op.get("verified"),
                                 "simulated": bool(op.get("simulated_decision")), "type": op.get("type"),
                                 "changed": op.get("changed_value")}
    gov = model.get("governance") or {}
    rob = gov.get("robustness")
    extra = {}
    ap2, ap3 = current_approval(v, "G2"), current_approval(v, "G3")
    if ap2 and ap3:
        c2 = v.get(ap2["calc_ref"]["key"], ap2["calc_ref"]["version"]) or {}
        c3 = v.get(ap3["calc_ref"]["key"], ap3["calc_ref"]["version"]) or {}
        pri = v.get("stage4/prioritization") or {}
        if c2.get("h") and c3.get("s") and pri.get("requirements"):
            base_m = {r["requirement_id"]: r["multiplicative_rank"] for r in pri["requirements"]}
            ks = robustness._ks(len(base_m))
            extra = {"anchor_removal": (rob or {}).get("anchor_removal") or robustness.anchor_removal(
                c2["h"], c3["s"], pri["integration_weights"], base_m, ks),
                     "zero_q_notes": (rob or {}).get("zero_q_notes") or robustness.zero_q_notes(c2["h"], c2["q"], c3["s"])}
    reg = model.get("registry") or {}
    decision_states = []
    for d in v.get("human/decisions") or []:
        fork = evaluation_mode.sandbox_fork_time(v)
        sim = evaluation_mode.is_simulated_decision(d) or bool(fork and str(d.get("decided_at") or "") > str(fork))
        decision_states.append({"request_id": d.get("request_id"), "decision": d.get("decision"),
                                "reviewer_role": d.get("reviewer_role"), "decided_at": d.get("decided_at"),
                                "kind": "simulated" if sim else "approved_human"})
    pending = [r for r in (v.get("human/requests") or {}).values() if r.get("status") in ("open", "paused")]
    return {"eligibility": el, "mode": mode, "label": el["label"], "soc_cells": prov["cells"],
            "soc_source_counts": source_counts, "audit": audit, "applied": applied,
            "independent_mean": any(i.get("rating_mode") for i in __import__("smpf_mas.consensus", fromlist=["x"])._imports(v)),
            "conflicts": conflicts.states(v), "mandatory_reviews": _r3_review_overlay(mandatory_review.states(v), model),
            "governance_counts": reg.get("governance_counts") or {}, "governance_zh": reg.get("governance_zh") or {},
            "robustness_extra": extra, "method_decision_simulated": _method_decision_simulated(v),
            "decision_states": decision_states, "pending_requests": len(pending),
            "r3": bool(model.get("r3")),  # engine 0.19.0 (R3 B7): pre-registered ranking policy, no method decision
            "simulated_records": len(evaluation_mode.simulated_decisions(v)),  # Round 6B (D): gate decisions + simulated corrections / re-validations
            "matrix_blocks": [model["dr_ids"][i:i + MATRIX_BLOCK] for i in range(0, len(model["dr_ids"]), MATRIX_BLOCK)]}


def _r3_review_overlay(rows: list, model: dict) -> list:
    """Engine 0.30.0 (O-S3-03): in an R3 run the legacy design-risk list (v0.10.9 flow) knows nothing of the shared
    mandatory safety review (R3 B6), so its sheet said 'pending' next to an X05 that said 'passed'. Only the PRESENTED
    state, outcome and reviewer of a row are taken from the R3 release record (the same source as X05); the legacy
    `state` and every other field are untouched."""
    r3 = model.get("r3")
    if not r3:
        return rows
    from .xlsx_r3 import REVIEW_ZH, review_suffix
    by_dr: dict = {}
    for r in r3["release"]["mandatory_reviews"]:
        by_dr.setdefault(r["requirement_id"], []).append(r)
    for m in rows:
        cand = by_dr.get(m["requirement_id"])
        if not cand:
            continue
        r = next((x for x in cand if x["category"] == m.get("category")), cand[0])
        m["state_zh"] = f"R3 強制覆核：{REVIEW_ZH.get(r['status'], r['status'])}{review_suffix(r)}"
        m["outcome"] = r["status"]
        m["reviewer_id"], m["reviewer_role"] = r.get("reviewer_id"), r.get("reviewer_role")
        m["r3_review_id"] = r.get("review_id")
    return rows


def status_label(x: dict, an_label: str) -> str:
    """The one result-status line used by both files for a DEVELOPMENT run (never 'design team decided' for a simulated
    method decision, never 'final' or 'formal' for a development completion)."""
    el = x["eligibility"]
    if x["mode"]["mode"] == evaluation_mode.DEVELOPMENT:
        tech = "開發技術流程完成（非實證結果）" if el["development_completion"]["complete"] else "開發技術流程未完成"
        dec = ("最終排序：研究者預登錄排序政策（乘法式 M）" if x.get("r3") else
               "方法決策：模擬（非設計團隊決策）" if x["method_decision_simulated"] else "方法決策：見決策紀錄")
        prov = ["PROVISIONAL（G2 有阻擋議題，僅診斷用）"] if el.get("provisional") else []
        return "｜".join([x["label"], tech, dec, an_label, *prov, "非正式結果"])
    return "｜".join([x["label"], "正式資格：" + ("符合" if el["formal_eligibility"]["eligible"] else "不符合"), an_label])


def cell(model: dict, need_id: str, rid: str):
    v = (model.get("relations") or {}).get(f"{need_id}|{rid}")
    return "—" if v is None else v
