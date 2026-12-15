"""Engine 0.19.0, R3 B7 (RD-R3-SHEET-20261130 D1-1, A1 / DEC-01): the R3 records of one run, gathered once and shared by
the results workbook, the quality-house PDF and the X05 sealed-results exchange file (R3-ext-0.2-draft).

Read-only. Every value is a stored output, a stored consensus record or a number of the pinned calculator; nothing is
filled in. Only LEGAL results are described (R10): a stage that did not finish (A: its calculation step; B1: its gate
approval) contributes nothing, and ranks are shown only when the analysis is complete (V-12).

    gather(run_dir)        -> the R3 data of the run (release, R3 audit with all ten X05 sections, ratings, scores)
    sealed_results(data)   -> the X05 document
    x05_problems(doc)      -> schema errors plus the engine-side program rules V-06, V-08, V-09, V-10, V-12, V-13
    seal(run_dir, data)    -> write exchange/sealed/<exchange_id>.json and log it
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from . import ENGINE_VERSION, itemhash, r3_audit, r3_lifecycle, rating_input, rules_r3, scoring
from . import x05_integrity as x05i
from .util import ROOT, now_iso, read_json

DIMS = ("comprehensibility", "manageability", "meaningfulness")
STAGES = ("stage1", "stage2", "stage3", "stage4")
SEALED_DIR = "exchange/sealed"
ANALYSIS_ZH = {"complete": "complete（分析完整）", "partial": "partial（部分成果）", "blocked": "blocked（阻擋）",
               "in_progress": "in_progress（執行中）"}
REVIEW_STATUS_X05 = {"pass": "passed", "conditional": "conditional", "block": "blocked", "pending": "pending",
                     "stale": "pending"}
REVIEW_TAG_X05 = {"safety": "safety", "privacy": "privacy", "accessibility": "accessibility",
                  "regulatory": "compliance"}
POLICY_X05 = {"primary": "step12_multiplicative", "supplementary": "step13_weighted_additive",
              "comparison": "qfd_only", "baseline_alpha_qfd": 0.5,
              "sensitivity_alpha_qfd": list(rules_r3.SENSITIVITY_ALPHAS), "tie_rule": "competition_1_1_3"}
POLICY_ZH = ("研究者預登錄排序政策（D01、D02）：Step 12 乘法式 M 為主要且最終排序；Step 13 加權加法式 P 為補充"
             "（基準 α/β＝0.5/0.5，敏感度固定 α＝0.1、0.3、0.5、0.7、0.9）；QFD-only 為比較排序。最終方法在建立 run "
             "時由登錄紀錄決定，不是設計團隊在執行中選擇")
NO_RANK_ZH = "名次不公開：發布狀態不是 complete（R10、V-12）；不顯示未完成的排序"


class SealRefused(RuntimeError):
    pass


def is_r3_run(run_dir) -> bool:
    return rules_r3.is_r3(read_json(Path(run_dir) / "run.json").get("config"))


# ---------------------------------------------------------------- run state
def _state(run, base: bool) -> dict:
    return run._load() if base else run.coord.load()


def legal_of(run, base: bool, st: dict, v) -> list:
    """The stages with a legal result: A its calculation steps; B1 its gate approvals."""
    from .baseline import legal_stages
    from .views import current_approval
    if st["status"] == "completed":
        return list(STAGES)
    if st.get("legal_stages") is not None and st["status"] == "stopped":
        return list(st["legal_stages"])
    if base:
        return legal_stages(st.get("done"))
    return [f"stage{i}" for i, g in enumerate(("G1", "G2", "G3", "G4"), 1) if current_approval(v, g)]


def release_for(run, base: bool) -> dict:
    """The R10 release record (read-only); the same function `r3-release` prints."""
    from . import safety_review
    st = _state(run, base)
    v = run.ctx.memory.view("human")  # read-only use
    try:
        reviews = safety_review.states(v, run.ctx.condition_id)
    except Exception:  # noqa: BLE001 - no stage-2 output yet
        reviews = []
    ver = v.get("stage4/calc_verification")
    cons = (v.get("human/consensus") or {}).get("imports") or []
    state = {"status": st["status"], "stop": st.get("stop"), "legal_stages": st.get("legal_stages"),
             "error": st.get("error"), "failed_stage": st.get("failed_stage")}
    if base:  # engine 0.28.0 (R-A1): the limitations A handed over with
        from .r3_a_handover import run_exclusions, run_isolations, run_limitations
        state["a_handover"] = run_limitations(st.get("self_check"))
        state["a_excluded"] = run_exclusions(st.get("self_check"))  # engine 0.33.0 (R-A2)
        state["a_isolated"] = run_isolations(st.get("self_check"))  # engine 0.34.0 (R-A2): unresolved mandatory items
    if st["status"] == "completed":
        state["legal_stages"] = list(STAGES)
    elif st["status"] not in r3_lifecycle.TERMINAL and state["legal_stages"] is None:
        # engine 0.29.1 (ENG-B15-01): a run still in progress has the legal results of its approved stages (B1) or
        # finished calculation steps (A), the same stages the export describes; before, its release said 「無」
        state["legal_stages"] = legal_of(run, base, st, v)
    return r3_lifecycle.release(run.ctx.condition_id, state, reviews, run.ctx.config,
                                any(i.get("contains_simulated") for i in cons),
                                None if ver is None else ver.get("status") == "verified")


def audit_for(run, base: bool, legal: list | None = None) -> dict:
    """The R3 method audit (X05 `r3_audit`): the B5 sections, issue_records (B6) and rating_records (B4 consensus).
    `legal` (B7 export): only the legal stage outputs are described; None (the `r3-audit` draft) uses the approved
    versions where they exist and otherwise the latest outputs."""
    from . import mandatory_review
    from .agents.quality import QualityChecker
    from .views import current_approval
    v = run.ctx.memory.view("human")
    approved = active = None
    env1, env2 = v.get("stage1/needs"), v.get("stage2/requirements")
    if not base:
        ap1, ap2 = current_approval(v, "G1"), current_approval(v, "G2")
        if ap1:
            env1 = v.get(ap1["needs_ref"]["key"], ap1["needs_ref"]["version"])
            approved = set(ap1.get("approved_need_ids") or [])
        if ap2:
            env2 = v.get(ap2["requirements_ref"]["key"], ap2["requirements_ref"]["version"])
            active = set(ap2.get("active_requirement_ids") or [])
    if base and env2 is not None:  # A: the DRs its own calculation used
        calc2 = v.get("stage2/qfd_calc")
        if calc2 and calc2.get("active_requirement_ids") is not None:
            active = set(calc2["active_requirement_ids"])
        if env1 is not None:
            approved = {n["need_id"] for n in env1.get("needs") or [] if n.get("status") != "abstain"}
    if legal is not None:
        env1 = env1 if "stage1" in legal else None
        env2 = env2 if "stage2" in legal else None
    evidence = {e["evidence_id"]: e for e in v.get("input/evidence") or []}
    rec = v.get("gate/G2/semantic_qc")
    reviewed = set(((rec or {}).get("coverage") or {}).get("verdict_by_item") or {}) \
        if rec and QualityChecker.qualifies_for_approval(rec) else set()
    if base:  # engine 0.18.0: A's own complete self-check of its final stage-2 version
        own = v.get("selfcheck/stage2") or {}
        if (own.get("checklist_coverage") or {}).get("complete") and \
                (own.get("output_ref") or {}).get("version") == v.latest_version("stage2/requirements"):
            reviewed = set(own["checklist_coverage"].get("verdict_by_item") or {})
    try:
        states = mandatory_review.states(v) if env2 is not None else []
    except Exception:  # noqa: BLE001 - no stage-2 output yet
        states = []
    exits = None
    from . import r3_v2
    if r3_v2.is_v2(run.ctx.config):  # engine 0.27.0: the redesign exits the checks granted (labels in X05)
        if base:
            exits = list(((run._load().get("self_check") or {}).get("stage2") or {}).get("redesign_exits") or [])
        else:
            exits = list((((v.get("gate/G2/report") or {}).get("summary") or {}).get("r3_governance_v1") or {})
                         .get("redesign_exits") or [])
    audit = r3_audit.build(env1, env2, evidence, run.ctx.config, approved, active, reviewed, states, exits)
    if base:
        st = run._load()
        audit["issue_records"] = r3_lifecycle.ledger_records(st.get("self_check") or {}, st["status"])
    else:
        from .issue_registry import build_registry
        audit["issue_records"] = r3_lifecycle.registry_records(build_registry(v))
    audit["rating_records"] = rating_records(v, env1, env2, approved, active)
    return audit


# ---------------------------------------------------------------- consensus ratings (R09)
def _items(v, env1, env2, approved, active):
    from . import consensus
    needs = [n for n in (env1 or {}).get("needs") or [] if approved is None or n["need_id"] in approved]
    reqs = [r for r in (env2 or {}).get("requirements") or [] if active is None or r["requirement_id"] in active]
    return consensus.step_items(5, needs), consensus.step_items(10, needs, reqs)


def item_version(v, step: int, iid: str, text: str) -> str:
    """The item version label of the consensus exchange (v1, v2, ...: one per substantive text of this item ID)."""
    from . import consensus
    return consensus._version(consensus._exports(v), step, iid, itemhash.item_hash(text))


def rating_records(v, env1, env2, approved, active) -> list[dict]:
    """X05 `rating_records`: every imported consensus record of this run's Step 5 / Step 10 items, as recorded; a
    confirmed record of a text that is no longer current is `invalidated`; an item with no record is not invented."""
    from . import consensus
    exp = consensus._exports(v)
    av = exp.get("anonymous_version_id")
    s5, s10 = _items(v, env1, env2, approved, active)
    current = {(5, it["id"]): itemhash.item_hash(it["text"]) for it in s5}
    current.update({(10, it["id"]): itemhash.item_hash(it["text"]) for it in s10})
    out = []
    for imp in consensus._imports(v):
        step = imp["step"]
        for r in imp["records"]:
            iid = r.get("need_id") if step == 5 else r.get("requirement_id")
            if (step, iid) not in current:
                continue  # an item outside the legal result set
            status = {"confirmed": "confirmed", "WAITING_USER_RATING": "waiting_user_rating",
                      "waiting_user_rating": "waiting_user_rating", "approved": "approved",
                      "insufficient_responses": "insufficient_responses"}.get(r.get("rating_status"), "invalidated")
            if status in ("confirmed", "approved") and r["item_hash"] != current[(step, iid)]:
                status = "invalidated"
            if "approved_score" in r or imp.get("rating_mode"):  # independent participant mean (0.31.0)
                ap = imp.get("approval") or {}
                out.append({"step": step, "item_id": iid, "item_version": r.get("item_version") or "v1",
                            "item_hash": r["item_hash"], "dimension": r.get("dimension") if step == 10 else None,
                            "consensus_score": None, "approved_score": r.get("approved_score"), "rating_status": status,
                            "score_source": rating_input.PROVENANCE, "confirmed_by": ap.get("approved_by"),
                            "confirmed_at": ap.get("approved_at"),
                            "anonymous_version_id": av or "AV-UNASSIGNED", "neutral_confirmation": None,
                            "rebound_from_item_hash": r.get("rebound_from_item_hash"),
                            "source_exchange_id": imp["exchange_id"],
                            "aggregation": ({"rating_mode": rating_input.MODE_ID,
                                             **{k: x for k, x in rating_input.approved_record_view(r).items()
                                                if k != "score"}, "source_exchange_id": imp["exchange_id"]}
                                            if r.get("approved_score") is not None and r.get("sum_valid") is not None
                                            else None)})
                continue
            out.append({"step": step, "item_id": iid, "item_version": r.get("item_version") or "v1",
                        "item_hash": r["item_hash"], "dimension": r.get("dimension") if step == 10 else None,
                        "consensus_score": r.get("consensus_score"), "rating_status": status,
                        "confirmed_by": r.get("confirmed_by"), "confirmed_at": r.get("confirmed_at"),
                        "anonymous_version_id": av or "AV-UNASSIGNED",
                        "neutral_confirmation": r.get("neutral_confirmation"),
                        "rebound_from_item_hash": r.get("rebound_from_item_hash"),
                        "source_exchange_id": imp["exchange_id"]})
    return out


def rating_summary(v, s5: list, s10: list) -> dict:
    from . import consensus
    st5, st10 = consensus.state(v, 5, s5), consensus.state(v, 10, s10)
    imps = consensus._imports(v)
    indep = any(i.get("rating_mode") for i in imps)
    extra = {}
    if indep:
        def agg(rec):
            if "approved_score" not in rec:
                return None
            return {"rating_mode": rating_input.MODE_ID, **{k: x for k, x in rating_input.approved_record_view(rec).items()
                                                            if k not in ("score",)},
                    "source_exchange_id": rec["exchange_id"]}
        extra = {"independent_mean": True,
                 "step5_aggregation": {k: agg(r) for k, r in st5["records"].items()},
                 "step10_aggregation": {f"{k[0]}|{k[1]}": agg(r) for k, r in st10["records"].items()}}
    return {**extra, "step5": {"complete": st5["complete"], "missing": st5["missing"], "values": st5["values"],
                      "simulated": st5["simulated"]},
            "step10": {"complete": st10["complete"], "missing": st10["missing"],
                       "values": {f"{k[0]}|{k[1]}": x for k, x in st10["values"].items()},
                       "simulated": st10["simulated"]},
            "imports": [{k: i.get(k) for k in ("exchange_id", "step", "imported_at", "imported_by",
                                               "contains_simulated", "rater_group_id", "file_sha256")}
                        for i in imps],
            "simulated": any(i.get("contains_simulated") for i in imps),
            "anonymous_version_id": consensus._exports(v).get("anonymous_version_id"),
            "generator": consensus.GENERATOR_ID, "neutral_template": consensus.NEUTRAL_TEMPLATE_ID,
            # RD-R3-M2-IMPL-20261204 (additive): what every reader of a simulated run must be told
            "simulation": ({"generators": sorted({(i.get("simulation") or {}).get("generator_id") for i in imps
                                                  if i.get("contains_simulated")} - {None}),
                            "purpose": consensus.SIMULATION_PURPOSE, "comparative_use_prohibited": True,
                            "notice": rating_input.SIM_NOTICE_ZH if indep else consensus.SIMULATION_NOTICE_ZH}
                           if any(i.get("contains_simulated") for i in imps) else None)}


# ---------------------------------------------------------------- gather
def governance_for(v, info: dict) -> dict | None:
    """Engine 0.26.0 (D-12, r3_ruleset v1, B1): the researcher's decision records for display, kept apart from the
    evidence: constraints (C-9) and adjudications (C-11) with the state the latest G2 check gave them. None elsewhere."""
    from . import r3_gov
    if not r3_gov.is_v1(info.get("config")) or info.get("condition_id") != "B1":
        return None
    rep = v.get("gate/G2/report") or {}
    states = {a["adjudication_id"]: a for a in ((rep.get("summary") or {}).get("r3_governance_v1") or {})
              .get("adjudications") or []}
    cons = [{"constraint_id": c["constraint_id"], "kind": c["kind"], "selector": c["selector"],
             "status": c.get("status"), "text": c["text"], "role": (c.get("authority") or {}).get("reviewer_role"),
             "simulated": bool((c.get("authority") or {}).get("simulated")), "source": c.get("source")}
            for c in (v.get(r3_gov.KEY) or {}).values()]
    adjs = [{"adjudication_id": a["adjudication_id"], "pair": a["pair"],
             "selected_alternative": a["selected_alternative"], "rationale": a["rationale"],
             "need_fulfillment": a["need_fulfillment"], "residual_risks": a["residual_risks"],
             "mandatory_reviews": a["mandatory_reviews"], "status": a.get("status"),
             "state": (states.get(a["adjudication_id"]) or {}).get("state") or a.get("status"),
             "role": a["decided_by"]["reviewer_role"], "simulated": bool(a["decided_by"].get("simulated")),
             "original_severity": a["prefill"]["original_severity"]}
            for a in (v.get(r3_gov.ADJ_KEY) or {}).values()]
    out = {"ruleset_id": r3_gov.ruleset_label(info.get("config")),
           "constraints": sorted(cons, key=lambda c: c["constraint_id"]),
           "adjudications": sorted(adjs, key=lambda a: a["adjudication_id"]),
           "note": "研究者決定（非實證證據）：限制與裁決是決定紀錄，不是 Evidence；原衝突保留、不降級"}
    from . import r3_v2
    if r3_v2.is_v2(info.get("config")):  # engine 0.27.0: C4 records, scope declines, redesign exits (display only)
        summ = (rep.get("summary") or {}).get("r3_governance_v1") or {}
        out["v2"] = {"criterion_clarifications": sorted((v.get("human/criterion_clarifications") or {}).values(),
                                                        key=lambda x: x["clarification_id"]),
                     "design_inference_authorizations": sorted(
                         (v.get("human/design_inference_authorizations") or {}).values(),
                         key=lambda x: x["authorization_id"]),
                     "scope_declines": sorted((v.get(r3_v2.DECLINE_KEY) or {}).values(), key=lambda x: x["decline_id"]),
                     "redesign_exits": list(summ.get("redesign_exits") or []),
                     "lineage": summ.get("lineage") or {}}
    return out


def adjudicated_pairs(gov: dict | None) -> dict:
    """{'DRa~DRb': adjudication} of the adjudications in force (display)."""
    return {a["pair"]: a for a in (gov or {}).get("adjudications") or []
            if a.get("state") == "adjudicated" and a.get("status") not in ("revoked", "superseded")}


def gather(run_dir) -> dict:
    """Everything the R3 export layer shows, from one read of the run."""
    from .baseline import is_baseline_run
    from .runs import open_run
    from .views import approved_needs, approved_requirements, approved_soc, approved_stage2_aux
    run_dir = Path(run_dir)
    info = read_json(run_dir / "run.json")
    base = is_baseline_run(run_dir)
    run = open_run(run_dir)
    try:
        v = run.ctx.memory.view("human")  # read-only use
        st = _state(run, base)
        legal = legal_of(run, base, st, v)
        rel = release_for(run, base)
        audit = audit_for(run, base, legal)
        # the legal stage outputs and calculations
        if base:
            env1 = v.get("stage1/needs") if "stage1" in legal else None
            needs = [n for n in (env1 or {}).get("needs") or [] if n.get("status") != "abstain"]
            env2 = v.get("stage2/requirements") if "stage2" in legal else None
            calc2 = v.get("stage2/qfd_calc") if "stage2" in legal else None
            act = set((calc2 or {}).get("active_requirement_ids") or [])
            reqs = [r for r in (env2 or {}).get("requirements") or [] if r["requirement_id"] in act]
            roof = [r for r in (env2 or {}).get("roof") or [] if {r["requirement_a"], r["requirement_b"]} <= act]
            calc3 = v.get("stage3/soc_calc") if "stage3" in legal else None
        else:
            needs = approved_needs(v) if "stage1" in legal else []
            reqs, calc2 = approved_requirements(v) if "stage2" in legal else ([], None)
            roof = approved_stage2_aux(v)["roof"] if "stage2" in legal else []
            calc3 = approved_soc(v)[1] if "stage3" in legal else None
            from .views import current_approval
            ap1, ap2 = current_approval(v, "G1"), current_approval(v, "G2")
            env1 = v.get(ap1["needs_ref"]["key"], ap1["needs_ref"]["version"]) if ap1 and "stage1" in legal else None
            env2 = v.get(ap2["requirements_ref"]["key"], ap2["requirements_ref"]["version"]) \
                if ap2 and "stage2" in legal else None
        pri = v.get("stage4/prioritization") if "stage4" in legal else None
        approved = {n["need_id"] for n in needs}
        active = {r["requirement_id"] for r in reqs}
        s5, s10 = _items(v, env1 if env1 is not None else None, env2, approved if env1 is not None else set(),
                         active)
        ratings = rating_summary(v, s5, s10)
        evidence = {e["evidence_id"]: e for e in v.get("input/evidence") or []}
        versions = {("UR", n["need_id"]): item_version(v, 5, n["need_id"], n["text"]) for n in needs}
        versions.update({("DR", r["requirement_id"]): item_version(v, 10, r["requirement_id"], r["requirement_text"])
                         for r in reqs})
        stage_env = {"stage1": env1, "stage2": env2,
                     "stage3": v.get("stage3/soc") if "stage3" in legal else None, "stage4": pri}
        out = {"condition": info["condition_id"], "case_id": info["case_id"], "run_id": info["run_id"],
               "config": info.get("config") or {}, "run_status": st["status"], "stop": st.get("stop"),
               "legal_stages": legal, "release": rel, "audit": audit, "ratings": ratings,
               "ruleset": r3_audit.ruleset_record(info.get("config")),
               "evaluation_mode": (info.get("config") or {}).get("evaluation_mode") or "DEVELOPMENT",
               "needs": needs, "requirements": reqs, "roof": roof, "evidence": evidence, "versions": versions,
               "relations": _relations(needs, reqs, calc2, env2),
               "scores": _scores(reqs, calc2, calc3, pri, rel["ranks_publishable"]),
               "weights": ((info.get("config") or {}).get("soc_weights_approval") or {}),
               "stage_status": _stage_status(legal, rel, st, stage_env),
               "contains_simulated": ratings["simulated"] or _simulated_decisions(v)
               or bool(rel.get("simulated_mandatory_reviews")),
               "log_files": _log_files(run_dir), "governance_v1": governance_for(v, info)}
        return out
    finally:
        run.ctx.memory.close()


def _simulated_decisions(v) -> bool:
    from . import evaluation_mode
    try:
        return bool(evaluation_mode.simulated_decisions(v))
    except Exception:  # noqa: BLE001 - condition A has no gate decisions
        return False


def _relations(needs, reqs, calc2, env2) -> list[dict]:
    """Every legal UR x DR cell: the strength the calculation used, or null (not assessable, never 0)."""
    used = {(x["need_id"], x["requirement_id"]): x["strength"] for x in (calc2 or {}).get("relations_used") or []}
    stored = {(x.get("need_id"), x.get("requirement_id")): x.get("strength")
              for x in (env2 or {}).get("relations") or [] if isinstance(x, dict)}
    out = []
    for n in needs:
        for r in reqs:
            key = (n["need_id"], r["requirement_id"])
            s = used.get(key, stored.get(key))
            out.append({"need_id": key[0], "requirement_id": key[1], "strength": s,
                        "direction": "undetermined" if s is None else ("positive" if s > 0 else "none")})
    return out


def _scores(reqs, calc2, calc3, pri, publishable: bool) -> list[dict]:
    """h, Q, the three normalised SOC dimensions, S, M, P (baseline and the five fixed sets) and the three ranks, as
    the pinned calculator produced them. Ranks and the sensitivity sets only for a complete analysis (V-12)."""
    rows = {r["requirement_id"]: r for r in (pri or {}).get("requirements") or []}
    h, q = (calc2 or {}).get("h") or {}, (calc2 or {}).get("q") or {}
    norm, s = (calc3 or {}).get("normalized") or {}, (calc3 or {}).get("s") or {}
    sens = {}
    if publishable and q and s and rows:
        for a in rules_r3.SENSITIVITY_ALPHAS:
            w = {"alpha": a, "beta": round(1 - a, 10)}
            sens[a] = {x["requirement_id"]: x for x in scoring.integrate(q, s, w)}
    out = []
    for r in reqs:
        rid = r["requirement_id"]
        row = rows.get(rid) or {}
        nrm = {d: (norm.get(d) or {}).get(rid) for d in DIMS}  # stored per dimension: {dim: {DR: n}}
        out.append({
            "requirement_id": rid, "h_raw": h.get(rid), "q_normalized": q.get(rid),
            "soc_normalized": nrm if any(x is not None for x in nrm.values()) else None,
            "s_weighted": s.get(rid), "m_step12": row.get("step12_multiplicative_joint_strength"),
            "p_step13_baseline": row.get("step13_weighted_additive_score"),
            "p_step13_sensitivity": [{"alpha_qfd": a, "beta_soc": round(1 - a, 10),
                                      "p": sens[a][rid]["step13_weighted_additive_score"],
                                      "rank": sens[a][rid]["weighted_additive_rank"]} for a in sens],
            "rank_qfd_only": row.get("qfd_only_rank") if publishable else None,
            "rank_step12_m": row.get("multiplicative_rank") if publishable else None,
            "rank_step13_baseline": row.get("weighted_additive_rank") if publishable else None})
    return out


def _stage_no(stop: dict | None) -> int | None:
    s = str((stop or {}).get("stage") or "")
    if s == "r3_safety_review":
        return 4
    for i in (4, 3, 2, 1):
        if f"stage{i}" in s or s == f"G{i}":
            return i
    if "r3_k_export" in s:
        return 2
    return None


def _stage_status(legal, rel, st, env) -> list[dict]:
    a = rel["analysis_status"]
    halt = _stage_no(st.get("stop"))
    if halt is None and a != "complete":
        halt = len(legal) + 1 if len(legal) < 4 else 4
    out = []
    for i, name in enumerate(STAGES, 1):
        if name in legal and not (a == "blocked" and i == halt):
            status = "passed"
        elif i == halt:
            # engine 0.29.1 (ENG-B15-01): a run in progress is AT this stage (waiting at its gate, not approved);
            # 'in_progress' says so without calling it passed, and it never reaches X05 (no seal while in progress)
            status = {"partial": "partial", "blocked": "blocked", "in_progress": "in_progress"}.get(a, "not_reached")
        else:
            status = "not_reached"
        out.append({"stage": i, "status": status,
                    "final_version_hash": r3_lifecycle.content_sha(env[name]) if status == "passed" and env.get(name)
                    is not None else None})
    return out


def _log_files(run_dir: Path) -> list[dict]:
    out = []
    for i, name in enumerate(("execution_log.jsonl", "memory.sqlite", "memory_access.sqlite"), 1):
        p = run_dir / name
        if p.exists():
            out.append({"ref_id": f"LOG-{i:02d}", "kind": name.split(".")[0], "locator": f"restricted://run/{name}",
                        "sha256": hashlib.sha256(p.read_bytes()).hexdigest()})
    return out


# ---------------------------------------------------------------- X05
def _sha_file(p: Path) -> str | None:
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None


def _commit() -> str | None:
    try:
        import subprocess
        out = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True, timeout=5)
        return out.stdout.strip() or None
    except Exception:  # noqa: BLE001 - no git: the commit is unknown, not invented
        return None


def _schema_bundle_sha() -> str:
    h = hashlib.sha256()
    for p in sorted((ROOT / "smpf_mas" / "schemas").glob("r3x0*.schema.json")):
        h.update(p.name.encode())
        h.update(p.read_bytes())
    return h.hexdigest()


def _canon_sha(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def _versioned(audit: dict, versions: dict) -> dict:
    """The X05 item-version labels (v1, v2 ... as in the consensus exchange) instead of the B5 item hashes."""
    ur = {k[1]: x for k, x in versions.items() if k[0] == "UR"}
    dr = {k[1]: x for k, x in versions.items() if k[0] == "DR"}
    out = json.loads(json.dumps(audit))
    for x in out.get("ur_evidence_counts") or []:
        x["ur_version"] = ur.get(x["ur_id"], x.get("ur_version"))
    for x in out.get("evidence_links") or []:
        x["target_version"] = ur.get(x["target_id"]) or dr.get(x["target_id"]) or x.get("target_version")
    for x in out.get("relation_rationales") or []:
        x["ur_version"], x["dr_version"] = ur.get(x["ur_id"], x.get("ur_version")), dr.get(x["dr_id"], x.get("dr_version"))
    for x in out.get("design_assumptions") or []:
        x["dr_version"] = dr.get(x["requirement_id"], x["dr_version"])
    for x in out.get("candidate_ur_mapping") or []:
        x["after_versions"] = [ur.get(i, "v1") for i in x["after_ids"]]
        x["before_versions"] = ["v1" for _ in x["before_ids"]]
    return {k: out.get(k, []) for k in ("ur_evidence_counts", "evidence_links", "coverage", "relation_rationales",
                                        "issue_records", "candidate_ur_mapping", "design_assumptions", "conflicts",
                                        "negative_ur_dr_impacts", "rating_records")}


def exchange_id_for(data: dict, export_id: str | None) -> str:
    """Unique per sealing; carries no condition label (the expert projection of the website must not reveal it).
    Engine 0.23.3: a hex digest carried 'B1' or 'B2' by chance in about one export of 25; such a tag is re-hashed with
    a counter until it carries neither. The first hash is unchanged, so an id that never had one stays the same."""
    base = f"{data['run_id']}|{export_id or ''}"
    for n in range(1000):
        tag = hashlib.sha256((base if n == 0 else f"{base}|{n}").encode()).hexdigest()[:12].upper()
        if "B1" not in tag and "B2" not in tag:
            return f"X05-{tag}"
    raise RuntimeError("no X05 exchange id without a condition label after 1000 attempts")


def _review_chain_fields(r: dict) -> dict:
    """Engine 0.30.0 (O-P3-02, spec 3.8): the additive, optional chain fields of one mandatory review. The existing
    fields stay as they were (the `current` view); `history` carries EVERY record of the (DR, category) in order -
    superseded and ineffective ones included - so a block that was lifted, confirmed or ignored stays visible."""
    if "history" not in r:  # a row from a source that does not carry the chain (not produced by states())
        return {}
    out = {"record_type": r.get("record_type"), "record_kind": r.get("record_kind"), "basis": r.get("basis"),
           "block_confirmed": bool(r.get("block_confirmed")),
           "cleared_block_review_id": (r.get("cleared_block") or {}).get("review_id"),
           "rereview_count": r.get("rereview_count") or 0,
           "history": [{"review_id": h["review_id"], "record_type": h["record_type"], "record_kind": h["record_kind"],
                        "outcome": h["outcome"], "supersedes_id": h.get("supersedes_id"),
                        "reviewer_id": h["reviewer_id"], "reviewer_role": h["reviewer_role"],
                        "dr_item_hash": h["dr_item_hash"], "change_basis": list(h.get("change_basis") or []),
                        "recorded_at": h["recorded_at"]} for h in r["history"] if not h.get("invalidated")]}
    if r.get("prior_block_uncleared"):
        out["prior_block_review_id"] = r["prior_block_uncleared"]["review_id"]
    return out


def _release_review_fields(rel: dict) -> dict:
    if "mandatory_review_summary" not in rel:
        return {}
    return {"mandatory_review_summary": dict(rel["mandatory_review_summary"]),
            "contains_review_test_fixture": bool(rel.get("contains_review_test_fixture"))}


def sealed_results(data: dict, deliverables: list | None = None, export_id: str | None = None,
                   now: str | None = None) -> dict:
    from . import consensus
    rel = data["release"]
    ra2_ = any(str(x.get("basis") or "").startswith("candidate handover rule R-A2")
               for x in rel.get("a_handover_limitations") or [])  # engine 0.33.0
    if rel["analysis_status"] not in ("complete", "partial", "blocked"):
        raise SealRefused(f"the run is {data['run_status']}: X05 seals a finished analysis only "
                          "(complete, partial or blocked; R10)")
    now = now or now_iso()
    w = data["weights"]
    sw = w.get("weights")
    cfg = data["config"]
    dev = data["evaluation_mode"] != "FORMAL"
    reviews = []
    for r in rel["mandatory_reviews"]:
        reviews.append({"review_id": r.get("review_id") or f"MR-{r['requirement_id']}-{r['category']}",
                        "tag": REVIEW_TAG_X05.get(r["category"], "compliance"), "target_ids": [r["requirement_id"]],
                        "status": REVIEW_STATUS_X05.get(r["status"], "pending"),
                        "reviewer_role": r.get("reviewer_role"), "reviewed_at": r.get("reviewed_at"),
                        "conditions": _conditions_text(r.get("conditions")),
                        "responsible_role": _cond_field(r.get("conditions"), "responsible_role"),
                        "timing": _cond_field(r.get("conditions"), "due")}
                       | _review_chain_fields(r))
    ev_ids = set()
    for n in data["needs"]:
        ev_ids |= set(n.get("evidence_ids") or [])
    for r in data["requirements"]:
        ev_ids |= set(r.get("evidence_ids") or [])
    audit = _versioned(data["audit"], data["versions"])
    for x in audit["evidence_links"]:
        ev_ids.add(x["evidence_id"])
    ev = data["evidence"]
    k = data["ratings"]["step5"]["values"]
    socv = data["ratings"]["step10"]["values"]
    indep = bool(data["ratings"].get("independent_mean"))
    kagg = data["ratings"].get("step5_aggregation") or {}
    sagg = data["ratings"].get("step10_aggregation") or {}
    doc = {
        "schema_id": "smpf-r3-exchange", "schema_version": x05i.EXT04 if indep else x05i.EXT03,
        "exchange_type": "sealed_results",
        "exchange_id": exchange_id_for(data, export_id), "case_id": data["case_id"], "run_id": data["run_id"],
        "condition": data["condition"],
        "anonymous_version_id": data["ratings"]["anonymous_version_id"] or "AV-UNASSIGNED",
        "evaluation_mode": data["evaluation_mode"], "contains_simulated": bool(data["contains_simulated"]),
        "source_versions": {"system": "smpf_mas_engine", "system_version": ENGINE_VERSION, "commit": _commit(),
                            "config_sha256": _canon_sha(cfg),
                            "rules_sha256": _sha_file(ROOT / "smpf_mas" / "prompts" / "rules_r3.md"),
                            "calc_module_sha256": scoring.PINNED_SHA256,
                            "schema_bundle_sha256": _schema_bundle_sha()},
        "hash_conventions": {"file_hash": "sha256-file-bytes", "item_hash_method": itemhash.METHOD_ID},
        "created_at": now,
        "note": ("DEVELOPMENT：開發結果，非正式評估成果" + (f"；含 {rating_input.SIM_LABEL_ZH} 模擬值，不是使用者評分"
                                                         if data["contains_simulated"] and indep else
                                                         "；含 SIMULATED_USER_CONSENSUS 模擬共識值，不是使用者評分"
                                                         if data["contains_simulated"] else "")
                 + (f"；{rating_input.SIM_NOTICE_ZH if indep else consensus.SIMULATION_NOTICE_ZH}"
                    if data["ratings"]["simulated"] else "")
                 + (f"；{rel['simulated_mandatory_reviews']} 項強制覆核是 SIMULATED_SAFETY_REVIEW 模擬值，不是具名覆核者的覆核"
                    if rel.get("simulated_mandatory_reviews") else "")
                 + ("；ENGINEERING TEST ONLY：強制覆核含工程測試紀錄（TEST_FIXTURE），不是任何人的覆核"
                    if rel.get("contains_review_test_fixture") else "")
                 + (f"；A 依{'候選' if ra2_ else '事前登記的'}交棒規則 {'R-A2' if ra2_ else 'R-A1'} 帶著 "
                    f"{len(rel['a_handover_limitations'])} 項未解限制交棒（A 自判，未經獨立檢核，未經人接受；見 issue_records）"
                    + (f"；已排除 {len(rel['a_handover_excluded'])} 項無效輸入（{', '.join(x['id'] for x in rel['a_handover_excluded'])}；"
                       "仍留在紀錄中，不進計算）" if rel.get("a_handover_excluded") else "")
                    if rel.get("a_handover_limitations") else "")
                 + ("；研究用輸出：未解決的安全項目已逐項標記，不代表已通過安全審查或具備部署資格"
                    if (rel.get('safety_open') or {}).get('any') else "")
                 + (f"；{len(rel['a_handover_isolated'])} 項強制（安全／隱私／無障礙）項目未解而被隔離（"
                    f"{', '.join(x['id'] for x in rel['a_handover_isolated'])}），計算與排序不含這些項目，原始分析紀錄保留"
                    if rel.get("a_handover_isolated") else "")
                 + (f"；{len((rel.get('safety_open') or {}).get('reviews_pending') or [])} 項強制覆核未完成（不是通過）"
                    if (rel.get('safety_open') or {}).get('reviews_pending') else "")
                 + (f"；{len((rel.get('safety_open') or {}).get('reviews_blocked') or [])} 項強制覆核結果為 block（未解決，不是通過）"
                    if (rel.get('safety_open') or {}).get('reviews_blocked') else "")
                 + (f"；{len((rel.get('safety_open') or {}).get('invalidated_records') or [])} 筆先前登錄的強制覆核已由追加更正紀錄標為無效、"
                    "不算覆核（原紀錄保留：" + ", ".join(x['review_id'] for x in rel['safety_open']['invalidated_records']) + "）"
                    if (rel.get('safety_open') or {}).get('invalidated_records') else "")
                 + f"；候選規則 {data['ruleset']['ruleset_id']} 未凍結") if dev else None,
        "sealed_at": now,
        "release": {"analysis_status": rel["analysis_status"], "product_validation_status": "not_validated",
                    "formal_eligibility": "development_only" if dev else
                    ("eligible" if rel["formal_eligibility"]["eligible"] else "not_eligible"),
                    "formal_eligibility_reason": "；".join(rel["formal_eligibility"]["reasons"]) or None,
                    "blocking_reasons": list(rel["reasons"]), "mandatory_reviews": reviews}
                   | _release_review_fields(rel),
        "stage_status": data["stage_status"],
        "evidence": [{"evidence_id": e, "participant_id": ev[e].get("participant_id"),
                      "source_locator": ev[e].get("source_locator"), "text": ev[e]["text"],
                      "evidence_type": ev[e].get("evidence_type") or "unspecified"}
                     for e in sorted(ev_ids) if e in ev and ev[e].get("text")],
        "needs": [{"need_id": n["need_id"], "item_version": data["versions"][("UR", n["need_id"])],
                   "item_hash": itemhash.item_hash(n["text"]), "text": n["text"],
                   "experience_level": n["experience_level"], "design_category": n["design_category"],
                   "secondary_levels": list(n.get("secondary_levels") or []),
                   "secondary_categories": list(n.get("secondary_categories") or []),
                   "evidence_ids": list(dict.fromkeys(n.get("evidence_ids") or [])),
                   "importance": k.get(n["need_id"]),
                   "importance_status": "confirmed" if n["need_id"] in k else "waiting_user_rating",
                   **({"importance_aggregation": kagg.get(n["need_id"])} if indep else {})}
                  for n in data["needs"]],
        "requirements": [{"requirement_id": r["requirement_id"],
                          "item_version": data["versions"][("DR", r["requirement_id"])],
                          "item_hash": itemhash.item_hash(r["requirement_text"]),
                          "requirement_text": r["requirement_text"],
                          "linked_need_ids": list(dict.fromkeys(r.get("linked_need_ids") or [])),
                          "evidence_ids": list(dict.fromkeys(r.get("evidence_ids") or [])),
                          "soc_ratings": {d: socv.get(f"{r['requirement_id']}|{d}") for d in DIMS},
                          "soc_status": "confirmed" if all(f"{r['requirement_id']}|{d}" in socv for d in DIMS)
                          else "waiting_user_rating",
                          **({"soc_aggregation": {d: sagg.get(f"{r['requirement_id']}|{d}") for d in DIMS}}
                             if indep else {})} for r in data["requirements"]],
        "relations": data["relations"],
        "roof": [{"requirement_a": r["requirement_a"], "requirement_b": r["requirement_b"],
                  "correlation": r.get("correlation")} for r in data["roof"]],
        "weights": {"soc_weights": {d: sw[d] for d in DIMS} if sw else None,
                    "soc_weights_decision_id": w.get("decision_id"),
                    "soc_weights_status": soc_weights_status(w, sw)},
        "ranking_policy": dict(POLICY_X05),
        "scores": data["scores"],
        "integrity": x05i.integrity_block(data["scores"]),
        "deliverables": list(deliverables or []),
        "log_index_restricted": data["log_files"],
        "r3_audit": audit}
    return doc


def soc_weights_status(w: dict, sw) -> str:
    """X05 `weights.soc_weights_status`. Engine 0.30.0 (RD-R3-RANKING-20261204, direction 3): a researcher's approval
    that the record itself marks `parameter_status: development_only` is `approved_development_only`, never
    `approved`: it is the researcher's approval of equal weights for DEVELOPMENT runs, not a formal approval of the
    weights, and a FORMAL file refuses it (V-10). Everything else is as before."""
    if not sw:
        return "missing"
    if w.get("parameter_status") == x05i.WEIGHT_PARAMETER_DEV_ONLY:
        return x05i.SOC_STATUS_DEV_ONLY if w.get("approved_by_role") == "researcher" else "development_test"
    return "approved" if w.get("approved_by_role") == "researcher" else "development_test"


STATUS_ZH = {"approved": "已核准（研究者，正式用途）",
             x05i.SOC_STATUS_DEV_ONLY: "僅開發用核准（研究者核准開發模式使用；不是正式核准，不代表三構面同等重要的實證主張）",
             "development_test": "開發／合成測試登錄（非研究者核准）", "missing": "尚無權重核准"}


def soc_weights_status_zh(w: dict) -> str:
    """The status line of the workbook and the PDF; the same rule as the X05 field."""
    return STATUS_ZH[soc_weights_status(w, (w or {}).get("weights"))]


def _conditions_text(conds) -> str | None:
    if not conds:
        return None
    return "；".join(str(c.get("condition") or c) if isinstance(c, dict) else str(c) for c in conds)


def _cond_field(conds, key) -> str | None:
    vals = [c.get(key) for c in conds or [] if isinstance(c, dict) and c.get(key)]
    return "；".join(vals) if vals else None


def x05_problems(doc: dict) -> list[str]:
    """Schema errors and the program-level rules the engine can check on its own output (R3-ext-0.2-draft §8)."""
    from .schema import get_schema, validate
    errs = [f"schema: {e}" for e in validate(doc, get_schema("r3x05_sealed_results"))]
    errs += x05i.digest_problems(doc)  # V-11b (R3-ext-0.3-draft; an ext-0.2 file has none)
    rel = doc.get("release") or {}
    # V-06
    if doc.get("evaluation_mode") == "FORMAL" and (doc.get("contains_simulated") or
                                                  str((doc.get("hash_conventions") or {}).get("item_hash_method", ""))
                                                  .endswith("-draft")):
        errs.append("V-06: FORMAL with simulated values or a draft item-hash method")
    # V-08: every ID reference exists in the file
    urs = {n["need_id"] for n in doc.get("needs") or []}
    drs = {r["requirement_id"] for r in doc.get("requirements") or []}
    evs = {e["evidence_id"] for e in doc.get("evidence") or []}
    for n in doc.get("needs") or []:
        errs += [f"V-08: {n['need_id']} cites unknown evidence {e}" for e in n["evidence_ids"] if e not in evs]
    for r in doc.get("requirements") or []:
        errs += [f"V-08: {r['requirement_id']} links unknown UR {u}" for u in r["linked_need_ids"] if u not in urs]
        errs += [f"V-08: {r['requirement_id']} cites unknown evidence {e}" for e in r["evidence_ids"] if e not in evs]
    for x in doc.get("relations") or []:
        if x["need_id"] not in urs or x["requirement_id"] not in drs:
            errs.append(f"V-08: relation {x['need_id']}x{x['requirement_id']} outside the file's items")
    for x in doc.get("roof") or []:
        if x["requirement_a"] not in drs or x["requirement_b"] not in drs:
            errs.append(f"V-08: roof pair {x['requirement_a']}~{x['requirement_b']} outside the file's DRs")
    for x in doc.get("scores") or []:
        if x["requirement_id"] not in drs:
            errs.append(f"V-08: score row {x['requirement_id']} is not a DR of the file")
    for x in (doc.get("r3_audit") or {}).get("evidence_links") or []:
        if x["evidence_id"] not in evs:
            errs.append(f"V-08: evidence link to unknown evidence {x['evidence_id']}")
    # V-09
    for x in doc.get("scores") or []:
        sens = x.get("p_step13_sensitivity") or []
        if x.get("m_step12") is not None and rel.get("analysis_status") == "complete":
            alphas = sorted(s["alpha_qfd"] for s in sens)
            if alphas != list(rules_r3.SENSITIVITY_ALPHAS) or any(abs(s["alpha_qfd"] + s["beta_soc"] - 1) > 1e-9
                                                                   for s in sens):
                errs.append(f"V-09: {x['requirement_id']} needs exactly the five sensitivity rows with beta = 1 - alpha")
    # V-10
    w = (doc.get("weights") or {}).get("soc_weights")
    if w is not None and (min(w.values()) < 0 or abs(sum(w.values()) - 1) > 1e-9):
        errs.append("V-10: SOC weights must be non-negative and sum to 1")
    if doc.get("evaluation_mode") == "FORMAL" and ((doc.get("weights") or {}).get("soc_weights_status") != "approved"
                                                   or not (doc.get("weights") or {}).get("soc_weights_decision_id")):
        errs.append("V-10: FORMAL needs approved SOC weights with a decision_id (development-only weights are "
                    "not a formal approval)")
    # V-12
    if rel.get("analysis_status") != "complete":
        for x in doc.get("scores") or []:
            if any(x.get(f) is not None for f in ("rank_qfd_only", "rank_step12_m", "rank_step13_baseline")) or \
                    x.get("p_step13_sensitivity"):
                errs.append(f"V-12: {x['requirement_id']} shows a rank or sensitivity rows although the analysis is "
                            f"{rel.get('analysis_status')}")
    # V-13
    for x in (doc.get("r3_audit") or {}).get("rating_records") or []:
        sc = x.get("consensus_score")
        hi = 5 if x["step"] == 5 else 7
        if sc is not None and not (1 <= sc <= hi and isinstance(sc, int) and not isinstance(sc, bool)):
            errs.append(f"V-13: step {x['step']} {x['item_id']} score {sc!r} outside 1-{hi}")
        ap = x.get("approved_score")  # R3-ext-0.4: an independent mean may be a decimal in range
        if ap is not None and (isinstance(ap, bool) or not (1 <= ap <= hi)):
            errs.append(f"V-13: step {x['step']} {x['item_id']} approved_score {ap!r} outside 1-{hi}")
    # V-07 (integers written as 3.0)
    for n in doc.get("needs") or []:
        if isinstance(n.get("importance"), float) and doc.get("schema_version") != x05i.EXT04:
            errs.append(f"V-07: {n['need_id']} importance written as a float")
    return errs


def recompute_problems(doc: dict) -> list[str]:
    """V-11 on the engine side: the scores and ranks of a complete X05 recomputed with the pinned module. A complete
    file whose numbers cannot be recomputed is an error (engine 0.30.0, S4 Q-3), not a silently skipped check."""
    if (doc.get("release") or {}).get("analysis_status") != "complete":
        return []
    skipped = x05i.skipped_recompute_problems(doc)
    if skipped:
        return skipped
    rows = {x["requirement_id"]: x for x in doc["scores"]}
    h = {k: x["h_raw"] for k, x in rows.items()}
    s = {k: x["s_weighted"] for k, x in rows.items()}
    q = scoring.minmax_qfd(h)
    out = []
    base = {x["requirement_id"]: x for x in scoring.integrate(q, s, {"alpha": 0.5, "beta": 0.5})}
    qo = scoring.qfd_only_ranks(q)
    for k, x in rows.items():
        if abs(q[k] - x["q_normalized"]) > 1e-12:
            out.append(f"V-11: {k} Q {x['q_normalized']} != {q[k]}")
        b = base[k]
        if abs(b["step12_multiplicative_joint_strength"] - x["m_step12"]) > 1e-12 or \
                abs(b["step13_weighted_additive_score"] - x["p_step13_baseline"]) > 1e-12:
            out.append(f"V-11: {k} M / P differ from the pinned recomputation")
        if (b["multiplicative_rank"], b["weighted_additive_rank"], qo[k]) != \
                (x["rank_step12_m"], x["rank_step13_baseline"], x["rank_qfd_only"]):
            out.append(f"V-11: {k} ranks differ from the pinned recomputation")
    return out


def seal(ctx, run_dir, doc: dict) -> dict:
    """Write the X05 file (read-only once written; a new export writes a new exchange ID) and log it."""
    problems = x05_problems(doc) + recompute_problems(doc)
    if problems:
        raise SealRefused("X05 not sealed:\n- " + "\n- ".join(problems[:20]))
    run_dir = Path(run_dir)
    d = run_dir / SEALED_DIR
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"{doc['exchange_id']}.json"
    if path.exists():
        raise SealRefused(f"{path.name} already exists (a sealed file is never overwritten)")
    raw = (json.dumps(doc, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    path.write_bytes(raw)
    path.chmod(0o444)
    sha = hashlib.sha256(raw).hexdigest()
    ctx.log.event("r3_x05_sealed", agent_id=None, status=doc["release"]["analysis_status"], output_hash=sha,
                  details={"exchange_id": doc["exchange_id"], "file": str(path.relative_to(run_dir)),
                           "analysis_status": doc["release"]["analysis_status"],
                           "contains_simulated": doc["contains_simulated"],
                           "deliverables": [x["file_name"] for x in doc["deliverables"]],
                           "schema": f"{doc['schema_version']} (DEC-01; not frozen)"})
    return {"path": str(path), "sha256": sha, "exchange_id": doc["exchange_id"]}
