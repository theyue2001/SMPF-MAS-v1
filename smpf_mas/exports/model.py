"""Collect one export data model from a run's memory.

Condition B exports read only gate-approved snapshots (approved/G1–G4).
Nothing is computed here except display helpers; every number is the value the
pinned calculator produced during the run.
"""
from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

from .. import ENGINE_VERSION, METHOD_VERSION, importance, scoring, trace_checks
from .. import evidence as ev_rules
from ..util import now_iso, read_json
from ..views import (approved_needs, approved_requirements, approved_soc, approved_stage2_aux, current_approval,
                     latest_weight_approval)

LEVEL_ZH = {"visceral": "本能", "behavioral": "行為", "reflective": "反思"}
CATEGORY_ZH = {"form": "造形", "function": "功能", "use": "使用", "emotion": "情感"}
METHOD_ZH = {"multiplicative_step12": "乘法式 M（Step 12）", "weighted_additive_step13": "加權加法式 P（Step 13）"}
ROOF_SYMBOL = {"strong_positive": "◎", "weak_positive": "○", "strong_negative": "#", "weak_negative": "×",
               "none": "", None: ""}


class ExportNotReady(RuntimeError):
    pass


SOC_ABBR = (("comprehensibility", "C"), ("manageability", "M"), ("meaningfulness", "Me"))


def human_reviewed_dims(prov: dict | None, rid: str) -> list[str]:
    """Abbreviations of the dimensions of this DR whose rating came from P1 human review."""
    p = (prov or {}).get(rid) or {}
    return [ab for d, ab in SOC_ABBR if (p.get(d) or {}).get("source") == "human_review"]


def rating_source_text(prov: dict | None, rid: str) -> str:
    """Per-dimension rating source of one DR (P1, RD-P1-20261109), for the results workbook."""
    if prov is None:
        return "未記錄"
    p = prov.get(rid) or {}
    parts = []
    for d, ab in SOC_ABBR:
        x = p.get(d) or {}
        if x.get("source") == "human_review":
            ref = x.get("review_ref") or {}
            parts.append(f"{ab} 人工審查（{ref.get('key')} v{ref.get('version')}）")
        elif x.get("source") == "candidate":
            parts.append(f"{ab} 代理候選")
        else:
            parts.append(f"{ab} 未記錄")
    return "；".join(parts)


def display_order(ordered: list, rank: dict) -> list:
    """Display order of the selected method (RD-OD20): competition rank, then DR ID within a
    tie. Equals the calculator's order except for scores tied within 1e-12 but not exactly
    equal, which the calculator orders by score although their rank is shared."""
    return sorted(ordered, key=lambda rid: (rank[rid], rid))


def collect(ctx, run_dir, draft: bool = False, include_excerpts: bool = False) -> dict:
    run_dir = Path(run_dir)
    info = read_json(run_dir / "run.json")
    v = ctx.memory.view("human")  # read-only use
    meta = v.get("input/case_meta")
    cond = info["condition_id"]
    if cond == "A":
        st = read_json(run_dir / "baseline_state.json")
        completed = st["status"] == "completed"
        env1 = v.get("stage1/needs") or {"needs": []}
        needs = [n for n in env1["needs"] if n.get("status") != "abstain"]
        calc2, calc3 = v.get("stage2/qfd_calc"), v.get("stage3/soc_calc")
        env2 = v.get("stage2/requirements") or {"requirements": [], "roof": [], "mandatory_review_tags": []}
        active = set((calc2 or {}).get("active_requirement_ids") or [])
        reqs = [r for r in env2["requirements"] if r["requirement_id"] in active]
        aux = {"roof": [r for r in env2.get("roof", []) if {r["requirement_a"], r["requirement_b"]} <= active],
               "mandatory_review_tags": [t for t in env2.get("mandatory_review_tags", []) if t["requirement_id"] in active]}
        soc_items = [a for a in (v.get("stage3/soc") or {"assessments": []})["assessments"]
                     if a["requirement_id"] in active]
        gate_history, state_status = [], st["status"]
        dedup = env1.get("dedup_review")
    else:
        st = v.get("workflow/state")
        completed = st["status"] == "completed"
        needs = approved_needs(v)
        reqs, calc2 = approved_requirements(v)
        aux = approved_stage2_aux(v)
        soc_items, calc3 = approved_soc(v)
        gate_history = _gate_history(v)
        state_status = st["status"]
        ap1 = current_approval(v, "G1")
        dedup = v.get(ap1["needs_ref"]["key"], ap1["needs_ref"]["version"]).get("dedup_review") if ap1 else None
    pri = v.get("stage4/prioritization")
    if pri is None or calc2 is None or calc3 is None or calc3.get("s") is None:
        raise ExportNotReady("no gate-approved prioritization yet; run through G4 first")
    final = v.get("stage4/final_selection")
    decision = v.get("human/method_decision") if final else None
    official = completed and final is not None and decision is not None
    if not official and not draft:
        raise ExportNotReady("official export needs a completed run with a recorded design-team decision; "
                             "use draft=True for a watermarked review copy")
    evidence = {e["evidence_id"]: e for e in v.get("input/evidence") or []}
    k_by_need = {r["need_id"]: r for r in calc2["importance_used"]}
    rel = {(x["need_id"], x["requirement_id"]): x["strength"] for x in calc2["relations_used"]}
    rows = {r["requirement_id"]: r for r in pri["requirements"]}
    dr_ids = [r["requirement_id"] for r in reqs]
    # 03/01: ties must be marked; the listed position only breaks a tie for display.
    # RD-OD20 (+ appendix, 2026-11-09): within a tie the display order is by DR ID, also for
    # scores that differ by < 1e-12 (the stored stage4/final_selection is left as computed).
    final_rank, final_tied, final_order = {}, {}, []
    if final:
        rank_field = scoring.METHOD_RANK_FIELD[final["method"]]
        final_rank = {rid: rows[rid][rank_field] for rid in final["ordered_requirement_ids"]}
        final_order = display_order(final["ordered_requirement_ids"], final_rank)
        counts = Counter(final_rank.values())
        final_tied = {rid: counts[final_rank[rid]] > 1 for rid in final_order}
    final_pos = {rid: i + 1 for i, rid in enumerate(final_order)}
    cited = sorted({e for n in needs for e in n["evidence_ids"]} | {e for r in reqs for e in r["evidence_ids"]})
    soc_w = latest_weight_approval(v, "soc_weights")
    ab_w = latest_weight_approval(v, "integration_weights")
    model = {
        "status": "FINAL" if official else "DRAFT",
        # 0.5.1: both weight approvals are development-test parameters (RD-DEVW-20261113) -> the deliverables say so
        "dev_test": bool(soc_w and ab_w and soc_w.get("parameter_status") == "development_test"
                         and ab_w.get("parameter_status") == "development_test"),
        "ids": {"case_id": info["case_id"], "run_id": info["run_id"], "condition": cond,
                "method_version": METHOD_VERSION, "formula_version": pri["formula_version"],
                "scoring_sha256": scoring.PINNED_SHA256, "engine_version": ENGINE_VERSION,
                "input_hash": info["input_hash"], "decision_id": decision["decision_id"] if decision else None,
                "decision_version": decision["decision_version"] if decision else None,
                "generated_at": now_iso(), "run_status": state_status},
        "case": {"title": meta["title"], "case_type": meta["case_type"]},
        "evidence_summary": {
            "by_evidence_type": dict(Counter(evidence[e]["evidence_type"] for e in cited if e in evidence)),
            "by_source_type": dict(Counter(evidence[e]["source_type"] for e in cited if e in evidence)),
            "participants": len({evidence[e]["participant_id"] for e in cited if e in evidence and evidence[e]["participant_id"]}),
            "contexts": len({evidence[e]["context_id"] for e in cited if e in evidence and evidence[e]["context_id"]}),
            "cited_evidence": len(cited)},
        "evidence": [{**{k: evidence[e].get(k) for k in ("evidence_id", "evidence_type", "source_type", "source_id",
                                                           "source_locator", "consent_status", "status")},
                      "participant_id": evidence[e].get("participant_id"),
                      # 0.5.2: original user evidence vs researcher inference / summary (evidence.is_primary_user_evidence)
                      "primary_user_evidence": ev_rules.is_primary_user_evidence(evidence[e]),
                      "excerpt": evidence[e]["text"] if include_excerpts else None,
                      "cited_by": sorted([n["need_id"] for n in needs if e in n["evidence_ids"]] +
                                         [r["requirement_id"] for r in reqs if e in r["evidence_ids"]])}
                     for e in cited if e in evidence],
        "needs": [{"need_id": n["need_id"], "text": n["text"], "experience_level": n["experience_level"],
                   "design_category": n["design_category"], "secondary_levels": n.get("secondary_levels") or [],
                   "secondary_categories": n.get("secondary_categories") or [], "evidence_ids": n["evidence_ids"],
                   "k": k_by_need.get(n["need_id"], {}).get("score"),
                   "k_source": k_by_need.get(n["need_id"], {}).get("source_or_protocol"),
                   "k_provenance": k_by_need.get(n["need_id"], {}).get("provenance"),
                   # 0.5.0 (RD-G2IMP-20261113): where the number came from and whether a person reviewed it
                   "k_score_source": importance.score_source_of(k_by_need[n["need_id"]]) if n["need_id"] in k_by_need else None,
                   "k_review_status": k_by_need.get(n["need_id"], {}).get("review_status"),
                   "k_evidence_ids": k_by_need.get(n["need_id"], {}).get("evidence_ids") or [],
                   "k_rationale": k_by_need.get(n["need_id"], {}).get("rationale")} for n in needs],
        "classification_counts": Counter((n["experience_level"], n["design_category"]) for n in needs),
        "dedup": dedup,
        "requirements": [{"requirement_id": r["requirement_id"], "text": r["requirement_text"],
                          "linked_need_ids": r["linked_need_ids"], "evidence_ids": r["evidence_ids"],
                          "mandatory": [t["category"] for t in aux["mandatory_review_tags"]
                                        if t["requirement_id"] == r["requirement_id"]]} for r in reqs],
        "relations": {f"{a}|{b}": s for (a, b), s in rel.items()},
        "roof": aux["roof"],
        "h": calc2["h"], "q": calc2["q"], "qfd_only_rank": calc2["qfd_only_rank"],
        "soc": {"weights": calc3["weights"], "ratings": calc3["ratings"], "normalized": calc3["normalized"],
                "s": calc3["s"], "assessments": {a["requirement_id"]: a for a in soc_items},
                # 0.4.4 P1: per DR × dimension {"source": "human_review"|"candidate", "review_ref"}; None in
                # condition A and in runs computed before 0.4.4 (source not recorded)
                "rating_provenance": calc3.get("rating_provenance")},
        "integration_weights": pri["integration_weights"],
        "rankings": [rows[r] for r in dr_ids],
        "final": {"method": final["method"], "ordered": final_order, "position": final_pos,
                  "rank": final_rank, "tied": final_tied}
        if final else None,
        "decision": decision,
        "weight_approvals": {"soc": soc_w, "integration": ab_w},
        "gate_history": gate_history,
        "human_decisions": v.get("human/decisions") or [],
        "method_decision_record": next((d for d in reversed(v.get("human/decisions") or [])
                                        if d.get("decision") == "provide_input"
                                        and "method_decision" in (d.get("payload") or {})), None),
        "dr_ids": dr_ids,
        # 0.5.2 (round-1 review): evidence-traceability facts and the people's exclusions, for the
        # traceability sheet / page. Read-only: recomputed from the approved snapshots, nothing stored.
        "trace": _trace(v, needs, reqs, rel, aux, soc_items, evidence),
        "sensitivity": None,  # filled by export_run only when an explicit α list is passed (OD-21)
    }
    return model


def _trace(v, needs, reqs, rel, aux, soc_items, evidence) -> dict:
    excl_ids = set()
    for ids in (v.get("workflow/exclusions") or {}).values():
        excl_ids |= set(ids)
    exclusions = [{"gate": (re.match(r"REQ-(G\d)-", h.get("request_id") or "") or [None, None])[1],
                   "subjects": h.get("subjects") or [], "rationale": h.get("rationale"),
                   "reviewer_role": h.get("reviewer_role"), "decided_at": h.get("decided_at"),
                   "request_id": h.get("request_id")}
                  for h in (v.get("human/decisions") or []) if h.get("decision") == "explicitly_not_evaluate"]
    findings = trace_checks.requirement_findings(needs, reqs, rel, aux.get("roof", []), excl_ids) + \
        trace_checks.soc_findings(needs, reqs, soc_items)

    def people(ids):
        return sorted({evidence[e].get("participant_id") or evidence[e].get("source_id")
                       for e in ids if e in evidence} - {None})
    return {"findings": findings, "exclusions": exclusions, "excluded_ids": sorted(excl_ids),
            "need_participants": {n["need_id"]: people(n["evidence_ids"]) for n in needs},
            "requirement_participants": {r["requirement_id"]: people(r["evidence_ids"]) for r in reqs}}


def _gate_history(v) -> list:
    out = []
    for gate in ("G1", "G2", "G3", "G4"):
        n = v.latest_version(f"gate/{gate}/report") or 0
        for ver in range(1, n + 1):
            rep = v.get(f"gate/{gate}/report", ver)
            out.append({"gate": gate, "attempt": rep["attempt"], "decision": rep["decision"],
                        "checked_at": rep["checked_at"],
                        "open": sorted({i["code"] for i in rep["issues"] if i["resolution"] == "open"}),
                        "waived": sorted({i["code"] for i in rep["issues"] if i["resolution"] == "waived_by_human"})})
    return out
