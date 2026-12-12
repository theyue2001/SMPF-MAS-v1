"""Collect one export data model from a run's memory.

Condition B exports read only gate-approved snapshots (approved/G1–G4).
Nothing is computed here except display helpers; every number is the value the
pinned calculator produced during the run.
"""
from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

from .. import (ENGINE_VERSION, METHOD_VERSION, csi, csi_reporting, importance, ranking_policy, rules_v0107, scoring,
                trace_checks)
from .. import evidence as ev_rules
from ..util import now_iso, read_json
from ..views import (approved_needs, approved_requirements, approved_soc, approved_stage2_aux, current_approval,
                     latest_weight_approval)

LEVEL_ZH = {"visceral": "本能", "behavioral": "行為", "reflective": "反思"}
CATEGORY_ZH = {"form": "造形", "function": "功能", "use": "使用", "emotion": "情感"}
EVIDENCE_PROVENANCE_ZH = {
    "simulated_interview_evidence": "資料來源標示：模擬訪談證據（TEST ONLY），不是真實研究資料",
    "synthetic_engineering_case": "資料來源標示：合成工程案例，不是研究證據",
    "research_data_per_intake": "資料來源標示：依已確認的匯入紀錄（未獨立驗證）"}
METHOD_ZH = {"multiplicative_step12": "乘法式 M（Step 12）", "weighted_additive_step13": "加權加法式 P（Step 13）"}
ROOF_SYMBOL = {"strong_positive": "◎", "weak_positive": "○", "strong_negative": "#", "weak_negative": "×",
               "none": "", None: ""}


R3_FINAL_ZH = "最終排序：研究者預登錄排序政策（乘法式 M）"  # engine 0.19.0 (R3 B7, D01): no design-team method choice under R3


class ExportNotReady(RuntimeError):
    pass


SOC_ABBR = (("comprehensibility", "C"), ("manageability", "M"), ("meaningfulness", "Me"))


def human_reviewed_dims(prov: dict | None, rid: str) -> list[str]:
    """Abbreviations of the dimensions of this DR whose rating came from P1 human review."""
    p = (prov or {}).get(rid) or {}
    return [ab for d, ab in SOC_ABBR if (p.get(d) or {}).get("source") == "human_review"]


def manual_label(config: dict | None) -> str:
    """Round 6: which manual the output follows. A run created under handbook_rules v0.10.8 that carries the v0.10.10
    overlay is governed by manual v0.10.10-dev (a superset of v0.10.8); the creation rule set is named, not hidden."""
    from .. import rules_v01010
    cfg = config or {}
    base = cfg.get("handbook_rules") or "v0.10"
    if rules_v01010.is_v01010(cfg):
        return f"{rules_v01010.HANDBOOK_VERSION}（規則集 {base} ＋ R01–R14 覆蓋層）"
    return base


def mark_simulated_provenance(prov: dict | None, reviews: dict | None) -> dict | None:
    """Round 6 (AUDIT 12 / 25): the P1 provenance says `human_review` for every cell that came through the human SOC review
    record, including cells a SIMULATED development decision filled. Re-label those cells `simulated` (copy; the stored
    calculation output is not touched) so no export shows a simulated value as a researcher's rating."""
    if prov is None:
        return None
    from .. import rules_v0108
    out = {rid: {d: dict(x) if isinstance(x, dict) else x for d, x in (cells or {}).items()} for rid, cells in prov.items()}
    for (rid, dim), (rec, _v) in (reviews or {}).items():
        x = (out.get(rid) or {}).get(dim)
        if isinstance(x, dict) and x.get("source") == "human_review" and rules_v0108.is_simulated_record(rec):
            x["source"] = "simulated"
    return out


def consensus_dims(prov: dict | None, rid: str) -> list[str]:
    """R3 (engine 0.19.0): abbreviations of the dimensions whose value is the users' consensus (R09)."""
    p = (prov or {}).get(rid) or {}
    return [ab for d, ab in SOC_ABBR if (p.get(d) or {}).get("source") in ("user_consensus", "independent_mean")]


def r3_rating_provenance(r3: dict, dr_ids: list) -> dict:
    """R3 (engine 0.19.0, R09): per DR x dimension, the consensus import that supplied the value; SIMULATED when the
    import was a SIMULATED_USER_CONSENSUS file. Replaces the legacy candidate / human-review provenance in exports."""
    sim = {i["exchange_id"]: i["contains_simulated"] for i in r3["ratings"]["imports"]}
    out = {rid: {} for rid in dr_ids}
    for x in r3["audit"].get("rating_records") or []:
        if x["step"] == 10 and x["rating_status"] in ("confirmed", "approved") and x["item_id"] in out:
            mean = x.get("score_source") == "independent_participant_mean"  # engine 0.31.0
            out[x["item_id"]][x["dimension"]] = {"source": "simulated" if sim.get(x["source_exchange_id"])
                                                 else ("independent_mean" if mean else "user_consensus"),
                                                 "exchange_id": x["source_exchange_id"]}
    return out


def simulated_dims(prov: dict | None, rid: str) -> list[str]:
    """Abbreviations of the dimensions of this DR whose value is SIMULATED (never a person's rating)."""
    p = (prov or {}).get(rid) or {}
    return [ab for d, ab in SOC_ABBR if (p.get(d) or {}).get("source") == "simulated"]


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
        elif x.get("source") == "simulated":  # Round 6: a SIMULATED value is never labelled a researcher review
            parts.append(f"{ab} 模擬 SIMULATED（非研究結果）" + (f"｜{x['exchange_id']}" if x.get("exchange_id") else ""))
        elif x.get("source") == "user_consensus":  # R3 (engine 0.19.0, R09)
            parts.append(f"{ab} 使用者共識（{x.get('exchange_id')}）")
        elif x.get("source") == "independent_mean":  # engine 0.31.0: independent participant mean, not a consensus
            parts.append(f"{ab} 獨立評分平均（非共識；{x.get('exchange_id')}）")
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


def collect(ctx, run_dir, draft: bool = False, include_excerpts: bool = False, r3: dict | None = None) -> dict:
    """r3 (engine 0.19.0, R3 B7): the R3 records of an R3 run (r3_export.gather); None for every other run."""
    run_dir = Path(run_dir)
    info = read_json(run_dir / "run.json")
    info["_run_dir"] = str(run_dir.resolve())  # 0.11.0: evaluation mode / sandbox resolution
    v = ctx.memory.view("human")  # read-only use
    v.run_dir = run_dir.resolve()
    meta = v.get("input/case_meta")
    cond = info["condition_id"]
    _soc_reviews = {}  # Round 6: set below for runs with an approved G3 (condition A has none)
    ap1 = None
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
        env1_used, env2_used = env1, env2
    else:
        st = v.get("workflow/state")
        completed = st["status"] == "completed"
        needs = approved_needs(v)
        reqs, calc2 = approved_requirements(v)
        aux = approved_stage2_aux(v)
        soc_items, calc3 = approved_soc(v)
        from .. import soc_review as _soc_review_mod
        _ap3 = current_approval(v, "G3")
        _soc_reviews = _soc_review_mod.reviews_for(v, _ap3["soc_ref"]) if _ap3 and _ap3.get("soc_ref") else {}
        gate_history = _gate_history(v)
        state_status = st["status"]
        ap1 = current_approval(v, "G1")
        env1_used = v.get(ap1["needs_ref"]["key"], ap1["needs_ref"]["version"]) if ap1 else {}
        dedup = env1_used.get("dedup_review") if ap1 else None
        ap2 = current_approval(v, "G2")
        env2_used = v.get(ap2["requirements_ref"]["key"], ap2["requirements_ref"]["version"]) if ap2 else {}
    pri = v.get("stage4/prioritization")
    if pri is None or calc2 is None or calc3 is None or calc3.get("s") is None:
        raise ExportNotReady("no gate-approved prioritization yet; run through G4 first")
    final = v.get("stage4/final_selection")
    decision = v.get("human/method_decision") if final else None
    official = completed and final is not None and decision is not None
    sandbox_rec = getattr(ctx, "sandbox", None)
    if sandbox_rec is not None:  # 0.6.2 (RD-ULC-20261118): a pilot sandbox never exports as an official result
        official, draft = False, True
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
    # 0.6.0 handbook v0.10.7: the detail records of the approved outputs (core names -> Excel column B / PDF axis)
    rules = rules_v0107.rules_of(info.get("config"))
    dr_details = {d.get("requirement_id"): d for d in (env2_used or {}).get("dr_details") or [] if isinstance(d, dict)}
    core_names = {rid: (dr_details.get(rid) or {}).get("core_name") for rid in dr_ids}
    core_names = {rid: nm.strip() for rid, nm in core_names.items() if isinstance(nm, str) and nm.strip()}
    v0107 = None
    if rules_v0107.is_v0107(info.get("config")):  # 0.10.0: also for v0.10.8 (a superset; no UR limit there)
        active_urs = {n["need_id"] for n in needs}
        drs_set = set(dr_ids)
        v0107 = {"candidate_needs": (env1_used or {}).get("candidate_needs") or [],
                 "ur_details": [d for d in (env1_used or {}).get("ur_details") or [] if d.get("need_id") in active_urs],
                 "limit_note": (env1_used or {}).get("limit_note"),
                 "coverage": [c for c in (env2_used or {}).get("coverage") or [] if c.get("need_id") in active_urs],
                 "relation_notes": [x for x in (env2_used or {}).get("relation_notes") or []
                                    if x.get("requirement_id") in drs_set and x.get("need_id") in active_urs],
                 "negative_impacts": [x for x in (env2_used or {}).get("negative_impacts") or []
                                      if x.get("requirement_id") in drs_set],
                 "roof_screening": [s for s in (env2_used or {}).get("roof_screening") or []
                                    if set((s.get("pair_id") or s.get("pair") or "").split("~")) <= drs_set],
                 "ur_limit": None if rules == "v0.10.8" else rules_v0107.UR_LIMIT, "dr_limit": None if rules == "v0.10.8" else rules_v0107.DR_LIMIT}
    soc_w = latest_weight_approval(v, "soc_weights")
    ab_w = latest_weight_approval(v, "integration_weights")
    model = {
        "r3": r3,  # engine 0.19.0 (R3 B7): R3 sheets / pages and the pre-registered ranking-policy wording
        "sandbox": ({"banner": sandbox_rec["banner"], "parent_run_id": sandbox_rec["parent_run_id"],
                     "decision_id": sandbox_rec["decision_id"], "approved_by": sandbox_rec["approved_by"],
                     "forked_at": sandbox_rec["forked_at"]} if sandbox_rec is not None else None),
        # 0.7.0 (RD-ULC-TIER-20261118): G1 passed on a development-trial UR-count exception (21-25 URs)
        "ur_limit_trial": (ap1 or {}).get("ur_limit_review"),
        "status": "FINAL" if official else "DRAFT",
        # 0.5.1: both weight approvals are development-test parameters (RD-DEVW-20261113) -> the deliverables say so
        "dev_test": bool(soc_w and ab_w and soc_w.get("parameter_status") == "development_test"
                         and ab_w.get("parameter_status") == "development_test"),
        "ids": {"case_id": info["case_id"], "run_id": info["run_id"], "condition": cond,
                "method_version": METHOD_VERSION, "formula_version": pri["formula_version"],
                "scoring_sha256": scoring.PINNED_SHA256, "engine_version": ENGINE_VERSION,
                "input_hash": info["input_hash"], "decision_id": decision["decision_id"] if decision else None,
                "decision_version": decision["decision_version"] if decision else None,
                "generated_at": now_iso(), "run_status": state_status,
                # Round 6 (AUDIT 25): the manual that governs THIS output (not only the rule set the run was created with)
                # and an execution label, because sandbox copies of one run share its run_id
                "manual_label": manual_label(info.get("config")), "execution_label": Path(run_dir).resolve().name},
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
                   "k_review_note": k_by_need.get(n["need_id"], {}).get("review_note"),  # Round 9 (D5): placeholder marks
                   "k_evidence_ids": k_by_need.get(n["need_id"], {}).get("evidence_ids") or [],
                   "k_rationale": k_by_need.get(n["need_id"], {}).get("rationale")} for n in needs],
        "classification_counts": Counter((n["experience_level"], n["design_category"]) for n in needs),
        "dedup": dedup,
        "requirements": [{"requirement_id": r["requirement_id"], "text": r["requirement_text"],
                          "linked_need_ids": r["linked_need_ids"], "evidence_ids": r["evidence_ids"],
                          "mandatory": [t["category"] for t in aux["mandatory_review_tags"]
                                        if t["requirement_id"] == r["requirement_id"]],
                          "core_name": core_names.get(r["requirement_id"]),
                          "details": dr_details.get(r["requirement_id"])} for r in reqs],
        "handbook_rules": rules,
        "core_names": core_names,
        "v0107": v0107,
        "ranking_policy": ranking_policy.describe(info.get("config")),  # 0.11.1 RD-RANKING-STAGE-20261122 (labels only)
        "evidence_provenance": EVIDENCE_PROVENANCE_ZH.get((info.get("config") or {}).get("evidence_provenance")),  # 0.11.2
        "relations": {f"{a}|{b}": s for (a, b), s in rel.items()},
        "roof": aux["roof"],
        "h": calc2["h"], "q": calc2["q"], "qfd_only_rank": calc2["qfd_only_rank"],
        "soc": {"weights": calc3["weights"], "ratings": calc3["ratings"], "normalized": calc3["normalized"],
                "s": calc3["s"], "assessments": {a["requirement_id"]: a for a in soc_items},
                # 0.4.4 P1: per DR × dimension {"source": "human_review"|"candidate", "review_ref"}; None in
                # condition A and in runs computed before 0.4.4 (source not recorded)
                "rating_provenance": mark_simulated_provenance(calc3.get("rating_provenance"), _soc_reviews)},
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
        "trace": _trace(v, needs, reqs, rel, aux, soc_items, evidence, env2_used),
        "sensitivity": None,  # filled by export_run only when an explicit α list is passed (OD-21)
    }
    # engine 0.8.0 (CSI-0.1, RD-CSI-20261118): reporting facts for the decision-oriented PDF pages and the extra
    # workbook sheets (read-only; recomputed from the approved snapshots, nothing stored in the run)
    if cond == "A":
        soc_env = v.get("stage3/soc")
    else:
        ap3 = current_approval(v, "G3")
        soc_env = v.get(ap3["soc_ref"]["key"], ap3["soc_ref"]["version"]) if ap3 else None
    model["_stage2_requirements_all"] = (env2_used or {}).get("requirements") or []
    model["csi_report"] = csi_reporting.build(v, info, model, env1_used or {}, env2_used or {}, soc_env, evidence)
    model["layout"] = "decision" if csi.is_csi(info.get("config")) else "legacy"
    model["supp_sensitivity"] = None  # filled by export_run (supp_sensitivity.analyse)
    add_quality(model, v, info, run_dir=run_dir)
    if r3 is not None:  # engine 0.19.0 (R3 B7, R10): the R3 release decides completeness, for A and B1 alike
        r3_analysis(model, r3)
        model["soc"]["rating_provenance"] = r3_rating_provenance(r3, dr_ids)  # R09: consensus, never a candidate
    # engine 0.10.0 (handbook v0.10.8): historical gate passes vs current validity, SOC provenance (simulations),
    # independent verification, robustness; v0.10.8 records. A result is labelled FINAL only when it qualifies.
    from . import v0108 as x0108
    gov = x0108.collect_governance(v, info, model, sandbox=sandbox_rec is not None)
    model["governance"] = gov
    model["v0108"] = x0108.collect_v0108(v, info, model, env1_used or {}, env2_used or {})
    not_final = gov["stale"] or gov["simulated"] or (model["v0108"] is not None and not gov["final"]["final_eligible"])
    if model["status"] == "FINAL" and not_final:
        model["status"] = "DRAFT"  # never a formally approved final label for an incomplete / invalid / simulated result
        model["not_final_reasons"] = gov["final"]["blocking_reasons"]
    # engine 0.11.0 (v0.10.9-dev): evaluation mode, the four governance concepts and the G2 audit; a DEVELOPMENT result
    # is labelled DEVELOPMENT (/ SIMULATED) everywhere and never "final", "formal" or "design team decided" when the
    # method decision was simulated
    from . import v0109 as x0109
    from .. import evaluation_mode as _em
    from .. import rules_v0108 as _r8
    _mode = _em.for_run(info, v)
    model["v0109"] = None
    # legacy (v0.10 / v0.10.7) runs that declare no mode keep their deliverables byte-for-byte as before
    if _r8.is_v0108(info.get("config")) or _mode["declared"] or gov["simulated"] or gov["stale"]:
        try:
            model["v0109"] = x0109.collect(v, info, model)
        except Exception as exc:  # noqa: BLE001 - an export never fails on the reporting layer; the gap is shown
            model["v0109_error"] = str(exc)
    x9 = model.get("v0109")
    # engine 0.12.0 (v0.10.10-dev): R01-R14 additions, only for runs that declare the overlay
    model["v01010"] = None
    from .. import rules_v01010 as _r1010
    if x9 and _r1010.is_v01010(info.get("config")):
        try:
            from . import v01010 as x01010
            model["v01010"] = x01010.collect(v, info, model, x9)
        except Exception as exc:  # noqa: BLE001
            model["v01010_error"] = str(exc)
    rs = (model.get("csi_report") or {}).get("result_status")
    if x9 and rs is not None and (x9["mode"]["mode"] == "DEVELOPMENT" or x9["mode"]["declared"]):
        rs["label_zh"] = x0109.status_label(x9, model["analysis"]["label_zh"])
        rs["evaluation_mode"] = x9["mode"]["mode"]
        if x9["mode"]["mode"] == "DEVELOPMENT":
            model["status"] = "DRAFT"
            model.setdefault("not_final_reasons", x9["eligibility"]["formal_eligibility"]["reasons"])
    return model


def add_quality(model: dict, v, info: dict, run_dir=None) -> None:
    """engine 0.9.0 (RD-QF-20261119): current integrity, the shared issue registry, the analysis status and the
    revision identity. Read-only. The result-status label of both files is the analysis status (complete / partial /
    blocked-diagnostic), never a bare FINAL. 0.9.3: a post-run review next to the run (post_run_review.json) is
    applied to the registry and becomes part of the revision identity; field-level markers."""
    from .. import integrity as integ
    from .. import issue_registry, post_run_review, reporting_text, versioning
    review = post_run_review.load(run_dir) if run_dir is not None and model.get("layout") == "decision" else None
    ic = integ.current_integrity(v, info)
    from .. import attribution_audit  # 0.10.0: verified quote-attribution corrections enter the shared registry
    attr = attribution_audit.audit(v, info)
    model["attribution_audit"] = attr if attr["items"] else None
    reg = issue_registry.build_registry(v, ic, review, attribution=attr)
    an = integ.analysis_status(v, ic, reg, review)
    model["integrity"], model["registry"], model["analysis"] = ic, reg, an
    model["markers"] = issue_registry.markers_by_subject(reg)
    model["field_markers"] = issue_registry.field_markers(reg)
    model["review"] = review
    model["audit"] = post_run_review.historical_audit(reg)
    model["drafts_submitted"] = reporting_text.drafts_submitted(v)
    # 0.9.4: recorded post-run corrections, the design-assumption register and the proposed release criteria
    from .. import post_run_correction, release_criteria
    from ..views import current_approval
    model["corrections"] = post_run_correction.applied_ops(v)
    ap2 = current_approval(v, "G2")
    details = {r["requirement_id"]: r.get("details") or {} for r in model.get("requirements") or []}
    rs0 = (model.get("csi_report") or {}).get("result_status") or {}
    model["release_criteria"] = release_criteria.evaluate(ic, reg, review, an, release_criteria.context_from_view(v, review),
                                                          rs0.get("data") or "development_test") if review else None
    # 0.9.6: the "blocks" field of the assumption register follows the adopted criteria (if any)
    model["hypotheses"] = post_run_review.hypothesis_rows(reg, details, (ap2 or {}).get("requirements_ref"),
                                                          model["release_criteria"])
    if review:  # 0.9.5: the mandatory review records with the results their named reviewers submitted
        model["review"] = post_run_review.merge_mr_results(review, model["corrections"])
    model["ids"].update({k: x for k, x in versioning.revision_info(v, info["run_id"], review).items() if k != "run_id"})
    model["ids"].setdefault("export_id", None)
    # Round 6B (E): execution kind (fresh vs sandbox branch), export sequence and mode in ONE identifier set
    from . import identifiers as _identifiers
    _identifiers.enrich(model["ids"], info, run_dir)
    rs = (model.get("csi_report") or {}).get("result_status")
    if rs is not None:
        data_zh = {"formal_evaluation": "正式評估", "synthetic_test": "合成工程測試",
                   "development_test": "開發測試（非正式評估）"}[rs["data"]]
        rs.update(analysis_status=an["analysis_status"],
                  completeness={"complete": "complete", "partial": "partial", "blocked_diagnostic": "blocked"}[
                      an["analysis_status"]],
                  label_zh="｜".join([data_zh, R3_FINAL_ZH if model.get("r3") else
                                     ("設計團隊已決策" if an["decided"] else "尚無設計團隊決策"), an["label_zh"]]),
                  partial_reasons=an["blocked_reasons"] + an["partial_reasons"])


def r3_analysis(model: dict, r3: dict) -> None:
    """R3 (R10): the analysis status of the deliverables is the R3 release status. The legacy status (gate-based,
    written for condition B; it calls every condition-A run "blocked / diagnostic") is kept under `legacy`."""
    from .. import r3_export as rx
    rel = r3["release"]
    a = rel["analysis_status"]
    an = model["analysis"]
    model["analysis"] = dict(an, analysis_status={"complete": "complete", "partial": "partial"}.get(a, "blocked_diagnostic"),
                             label_zh="R3 發布狀態：" + rx.ANALYSIS_ZH[a], short_zh=rx.ANALYSIS_ZH[a],
                             blocked_reasons=list(rel["reasons"]), partial_reasons=[], completed=a == "complete",
                             rule="r3_release", rule_zh="R3 R10 發布狀態（分析完整度、產品驗證、正式資格分開記錄）",
                             legacy={k: an.get(k) for k in ("analysis_status", "label_zh", "blocked_reasons",
                                                            "partial_reasons")})
    rs = (model.get("csi_report") or {}).get("result_status")
    if rs is not None:
        data_zh = {"formal_evaluation": "正式評估", "synthetic_test": "合成工程測試",
                   "development_test": "開發測試（非正式評估）"}[rs["data"]]
        rs.update(analysis_status=model["analysis"]["analysis_status"],
                  completeness={"complete": "complete", "partial": "partial"}.get(a, "blocked"),
                  label_zh="｜".join([data_zh, R3_FINAL_ZH, model["analysis"]["label_zh"]]),
                  partial_reasons=list(rel["reasons"]))


def _g1_adjudication_removals(v) -> list[dict]:
    """0.6.1 (RD-G1C-20261118): URs that left the active set through a G1 adjudication (exclude with its
    kind, or merge into another UR), so the exclusion table shows them with the person's rationale."""
    from ..adjudication import EXCLUSION_KIND_ZH
    try:
        latest = v.latest_version("human/G1/adjudication")
    except Exception:  # noqa: BLE001 - no adjudication in this run
        latest = None
    from ..reporting_text import show
    by_subject: dict = {}
    for ver in range(1, (latest or 0) + 1):
        entry = v.get("human/G1/adjudication", ver) or {}
        for e in (entry.get("adjudication") or {}).get("needs") or []:
            if e.get("action") == "exclude":
                kind = e.get("exclusion_kind") or "scope"
                label, impact = EXCLUSION_KIND_ZH.get(kind, kind), None
            elif e.get("action") == "merge":
                label = f"合併入 {e.get('merge_into')}"
                impact = f"已併入 {e.get('merge_into')}（證據併入，不單獨計算）"
            else:
                continue
            rationale = show(e.get("rationale") or "", entry.get("reviewer_role") == "researcher",
                             entry.get("reviewer_id"), entry.get("decided_at"))
            rec = {"gate": "G1", "subjects": [e["need_id"]], "rationale": f"【{label}】{rationale}",
                   "reviewer_role": entry.get("reviewer_role"), "decided_at": entry.get("decided_at"),
                   "request_id": entry.get("request_id"), "kind": e.get("exclusion_kind") or e.get("action"),
                   **({"impact": impact} if impact else {})}
            # 0.9.3: one row per removed UR. A re-submitted adjudication (e.g. after the 0.9.2 recovery) repeats the
            # same exclusion; the latest record is the one in effect, earlier ones are listed as superseded.
            prev = by_subject.get(e["need_id"])
            rec["superseded"] = (prev.get("superseded") or []) + [prev["request_id"]] if prev else []
            by_subject[e["need_id"]] = rec
    return list(by_subject.values())


EXCLUDED_IMPACT_ZH = "不在 h_j Min–Max 參考集合、SOC 與三種排序中；未評估不等於 0"
HISTORICAL_LINKS_ZH = "已排除 DR 的歷史連結"


def _historical_links(env2, subjects) -> list:
    """Engine 0.29.2 (ENG-P3-01): the evidence links of the approved stage-2 output that point at a DR a person
    excluded. They stay in the record (the stored output is never edited) and are listed here as history; they are
    not in X05's active evidence links and never enter any calculation."""
    want = set(subjects)
    return [{"target_id": x.get("target_id"), "evidence_id": x.get("evidence_id"), "role": x.get("role")}
            for x in (env2 or {}).get("evidence_links") or []
            if isinstance(x, dict) and x.get("target_id") in want]


def _trace(v, needs, reqs, rel, aux, soc_items, evidence, env2=None) -> dict:
    excl_ids = set()
    for ids in (v.get("workflow/exclusions") or {}).values():
        excl_ids |= set(ids)
    from ..reporting_text import show
    exclusions = [{"gate": (re.match(r"REQ-(G\d)-", h.get("request_id") or "") or [None, None])[1],
                   "subjects": h.get("subjects") or [],
                   "rationale": show(h.get("rationale"), h.get("reviewer_role") == "researcher", h.get("reviewer_id"),
                                     h.get("decided_at")),
                   "reviewer_role": h.get("reviewer_role"), "decided_at": h.get("decided_at"),
                   "request_id": h.get("request_id")}
                  for h in (v.get("human/decisions") or []) if h.get("decision") == "explicitly_not_evaluate"]
    exclusions += _g1_adjudication_removals(v)
    for e in exclusions:  # engine 0.29.2 (ENG-P3-01): history of an excluded DR's evidence links, shown as such
        hist = _historical_links(env2, e.get("subjects") or [])
        if hist and e.get("kind") is None:
            e["historical_links"] = hist
            e["impact"] = (e.get("impact") or EXCLUDED_IMPACT_ZH) + f"｜{HISTORICAL_LINKS_ZH}（保留為紀錄，不進入任何計算）：" \
                + "；".join(f"{x['target_id']}←{x['evidence_id']}（{x['role']}）" for x in hist)
    findings =trace_checks.requirement_findings(needs, reqs, rel, aux.get("roof", []), excl_ids) + \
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
