"""Evaluation mode: DEVELOPMENT or FORMAL (engine 0.11.0, handbook v0.10.9-dev, RD-V0109-20261122). Read-only.

The scale (1-7) and every formula (Min-Max Q, (x-1)/6, S = sum w_d n_d, M = Q x S, P = aQ + bS) are identical in both
modes. Only the permitted rating SOURCES, the approval procedures and the eligibility of the result differ.

  DEVELOPMENT  development / pilot testing. SIMULATED SOC ratings (labelled, with provenance) are permitted so that the
               whole G1-G4 workflow, the calculations and the exports can be tested; decisions may be SIMULATED
               development decisions (labelled; never presented as a person's decision). A technically completed run is
               a DEVELOPMENT result: "technical completion does not imply empirical validity".
  FORMAL       formal case evaluation. SIMULATED values are refused at entry, at the gates AND in the calculation;
               simulated decisions are refused. Under an explicitly declared FORMAL run the SOC ratings that enter S come
               from actual study participants (participant_ratings.py), aggregated only by a recorded, approved
               procedure; missing ratings block (nothing is imputed).

How the mode is resolved (never from an output label):
  1. a pilot sandbox is always DEVELOPMENT (sandbox.json is present; it can never become formal);
  2. the run config's `evaluation_mode` (fixed in run.json when the run is created);
  3. `formal_evaluation: true` (RD-OD21 config) -> FORMAL;
  4. otherwise (runs created before engine 0.11.0, nothing declared) -> FORMAL rules, undeclared: simulated values stay
     refused exactly as before, and the run is never formally eligible because FORMAL was not declared at creation.

Four concepts are reported separately (they are never folded into one flag):
  historical gate approval   what a gate recorded at the time (history only)
  current version validity   whether that approval still covers the current content (dependency.py)
  development completion     DEVELOPMENT: every gate current, run completed, no confirmed (red) error, nothing pending;
                             simulated values / simulated decisions are allowed and labelled
  formal eligibility         FORMAL declared at creation, not a sandbox, every gate current, no red error, nothing
                             pending, no simulated SOC value and no simulated decision anywhere in the data, (declared
                             FORMAL) participant ratings for every active DR x dimension, every mandatory review settled
                             by a real reviewer.
Formal eligibility is computed from the DATA (provenance of every SOC cell and of every decision), so changing a label or
a file name can never turn a development result into a formal one.
"""
from __future__ import annotations

DEVELOPMENT, FORMAL = "DEVELOPMENT", "FORMAL"
MODES = (DEVELOPMENT, FORMAL)
MODE_ZH = {DEVELOPMENT: "開發／試行測試（DEVELOPMENT）", FORMAL: "正式個案評估（FORMAL）"}
RULES_VERSION = "v0.10.9-dev"
SIMULATED_DECISION_ROLE_PREFIX = "simulated"


class ModeError(ValueError):
    pass


def check_config(cfg: dict) -> None:
    """Consistency of the declared mode with the older flags (called by validate_config before a run is created)."""
    mode = (cfg or {}).get("evaluation_mode")
    if mode is None:
        return
    if mode not in MODES:
        raise ModeError(f"evaluation_mode must be one of {list(MODES)}")
    if mode == DEVELOPMENT and cfg.get("formal_evaluation"):
        raise ModeError("evaluation_mode DEVELOPMENT cannot carry formal_evaluation: true (a development run is never "
                        "a formal evaluation)")
    if mode == FORMAL and not cfg.get("formal_evaluation"):
        raise ModeError("evaluation_mode FORMAL needs formal_evaluation: true (RD-OD21: frozen, pre-registered SOC "
                        "weights, alpha/beta and method decision)")


def resolve(config: dict | None, sandbox: bool = False) -> dict:
    """{'mode', 'declared', 'source', 'label_zh'} for one run."""
    cfg = config or {}
    if sandbox:
        return {"mode": DEVELOPMENT, "declared": True, "source": "pilot_sandbox",
                "label_zh": MODE_ZH[DEVELOPMENT] + "｜試行沙盒"}
    if cfg.get("evaluation_mode") in MODES:
        m = cfg["evaluation_mode"]
        return {"mode": m, "declared": True, "source": "config", "label_zh": MODE_ZH[m]}
    if cfg.get("formal_evaluation"):
        return {"mode": FORMAL, "declared": True, "source": "formal_evaluation", "label_zh": MODE_ZH[FORMAL]}
    return {"mode": FORMAL, "declared": False, "source": "legacy_undeclared",
            "label_zh": "未宣告（engine 0.11.0 前建立；依正式模式最嚴格規則：拒絕模擬值，且不具正式資格）"}


def for_run(info: dict | None, view=None, sandbox: bool | None = None) -> dict:
    """Mode of a run from run.json (+ sandbox.json when the run dir is known)."""
    if sandbox is None:
        sandbox = False
        run_dir = (info or {}).get("_run_dir") or getattr(view, "run_dir", None)
        if run_dir is not None:
            from . import sandbox as sbx
            try:
                sandbox = sbx.read(run_dir) is not None
            except Exception:  # noqa: BLE001 - a malformed sandbox record is still a sandbox, never formal
                sandbox = True
    return resolve((info or {}).get("config"), sandbox)


def is_development(config: dict | None, sandbox: bool = False) -> bool:
    return resolve(config, sandbox)["mode"] == DEVELOPMENT


def participant_ratings_required(config: dict | None, sandbox: bool = False) -> bool:
    """Only an explicitly declared FORMAL run (not a legacy undeclared run, whose config was frozen before the
    participant protocol existed) requires participant SOC ratings at G3."""
    if (config or {}).get("rule_revision") == "R3" and (config or {}).get("rating_input_mode") == "independent_mean_v1":
        # engine 0.31.0: a run with independent participant ratings has its own legal rating path (the aggregate
        # import, rating_input.py); the legacy v0.10.9 participant-SOC overlay must not replace it. The consensus path
        # of a FORMAL R3 run is unchanged (P4b finding, pinned by tests/test_formal_r3_entry_audit.py, still open).
        return False
    r = resolve(config, sandbox)
    return r["mode"] == FORMAL and r["source"] in ("config", "formal_evaluation") and \
        (config or {}).get("evaluation_mode") == FORMAL


def is_simulated_decision(dec: dict | None) -> bool:
    """A decision recorded as a SIMULATED development decision (never a person's decision)."""
    if not isinstance(dec, dict):
        return False
    prov = dec.get("provenance") or {}
    return bool(dec.get("simulated_decision") or prov.get("simulated_decision")
                or str(dec.get("reviewer_role") or "").lower().startswith(SIMULATED_DECISION_ROLE_PREFIX))


def label(mode: dict, simulated_cells: int, simulated_decisions: int) -> str:
    if mode["mode"] == DEVELOPMENT:
        parts = ["DEVELOPMENT"]
        if simulated_cells or simulated_decisions:
            parts.append("SIMULATED")
        return " / ".join(parts)
    return "FORMAL" if mode["declared"] else "UNDECLARED (legacy)"


def simulated_decisions(view) -> list:
    """Every recorded decision that is a simulated development decision, plus (for a pilot sandbox) every decision taken
    in the sandbox after its fork. Returns [{'request_id', 'decision', 'gate', 'decided_at', 'why'}]."""
    out = []
    try:
        decisions = view.get("human/decisions") or []
        reqs = view.get("human/requests") or {}
    except Exception:  # noqa: BLE001
        return out
    fork_at = None
    run_dir = getattr(view, "run_dir", None)
    if run_dir is not None:
        from . import sandbox as sbx
        try:
            rec = sbx.read(run_dir)
            fork_at = (rec or {}).get("forked_at")
        except Exception:  # noqa: BLE001
            fork_at = None
    for d in decisions:
        why = None
        if is_simulated_decision(d):
            why = "simulated_decision"
        elif fork_at and str(d.get("decided_at") or "") > str(fork_at):
            why = "pilot_sandbox_decision"
        if why:
            r = reqs.get(d.get("request_id")) or {}
            out.append({"request_id": d.get("request_id"), "decision": d.get("decision"), "gate": r.get("gate_id"),
                        "decided_at": d.get("decided_at"), "reviewer_role": d.get("reviewer_role"), "why": why})
    # post-run corrections and gate re-validations decided by a SIMULATED development decision
    for key, gate in (("human/G2/post_run_correction", "G2"), ("human/revalidation", None)):
        try:
            n = view.latest_version(key) or 0
        except Exception:  # noqa: BLE001
            n = 0
        for v in range(1, n + 1):
            d = view.get(key, v) or {}
            if d.get("simulated_decision") or is_simulated_decision(d):
                out.append({"request_id": f"{key}@v{v}", "decision": d.get("decision") or "post_run_correction",
                            "gate": d.get("gate") or gate, "decided_at": d.get("decided_at"),
                            "reviewer_role": d.get("reviewer_role"), "why": "simulated_decision"})
    return out


def sandbox_fork_time(view) -> str | None:
    run_dir = getattr(view, "run_dir", None)
    if run_dir is None:
        return None
    from . import sandbox as sbx
    try:
        return (sbx.read(run_dir) or {}).get("forked_at")
    except Exception:  # noqa: BLE001
        return None


def technical_freeze(config: dict | None) -> dict:
    """R14: freezing the technical SMPF-MAS version before the four formal cases is a researcher decision, kept apart
    from establishing the SMPF methodological rules. Frozen only when the config records the decision (id + approver)."""
    f = (config or {}).get("technical_freeze")
    ok = isinstance(f, dict) and bool(str(f.get("decision_id") or "").strip()) and bool(str(f.get("approved_by") or "").strip())
    return {"frozen": ok, "record": f if ok else None,
            "note_zh": "技術版本凍結與 SMPF 方法規則核定是兩件事：凍結須在兩個試行案例校準後，由研究者核准，並在四個正式案例前完成。"}


def eligibility(view, info: dict | None, integrity: dict | None = None) -> dict:
    """The four concepts, side by side, computed from the data."""
    from . import dependency, mandatory_review, participant_ratings, soc_provenance
    mode = for_run(info, view)
    gates = dependency.gate_validity(view)
    prov = soc_provenance.for_view(view, participant=participant_ratings_required(
        (info or {}).get("config"), mode["source"] == "pilot_sandbox"))
    sim_cells = prov["simulated"]
    sim_dec = simulated_decisions(view)
    st = view.get("workflow/state") or {}
    open_req = [r for r in (view.get("human/requests") or {}).values() if r.get("status") in ("open", "paused")]
    red = [f for f in (integrity or {}).get("findings") or [] if f.get("class") == "red"
           and not (mode["mode"] == DEVELOPMENT and f.get("code") == "IC_SOC_SIMULATED")]
    historical = [{"gate": g["gate"], "historical_passed": g["historical_passed"], "approved_ref": g.get("approved_ref"),
                   "approved_at": g.get("approved_at")} for g in gates]
    current = [{"gate": g["gate"], "state": g["state"], "state_zh": g["state_zh"], "changed": g.get("changed") or [],
                "recompute": g.get("recompute") or []} for g in gates]
    tech = []
    for g in gates:
        if g["state"] != "current":
            tech.append(f"{g['gate']}：{g['state_zh']}")
    if st.get("status") != "completed":
        tech.append(f"Run 未完成（{st.get('phase')}／{st.get('status')}）")
    if open_req:
        tech.append(f"尚有 {len(open_req)} 項待決的人工請求")
    if red:
        tech.append(f"目前完整性檢核有 {len(red)} 項確認錯誤（不含開發模式的模擬值標示）")
    dev = {"applicable": mode["mode"] == DEVELOPMENT, "complete": mode["mode"] == DEVELOPMENT and not tech,
           "reasons": tech if mode["mode"] == DEVELOPMENT else ["不是開發模式 Run"],
           "simulated_soc_cells": len(sim_cells), "simulated_decisions": len(sim_dec),
           "note_zh": "技術流程完成不代表實證有效；開發結果不得作為實證研究發現。"}
    formal = list(tech)
    if mode["mode"] != FORMAL:
        formal.insert(0, "評估模式為 DEVELOPMENT：開發結果永遠不是正式結果")
    elif not mode["declared"]:
        formal.insert(0, "建立 Run 時未宣告 FORMAL（舊版設定）：不具正式資格")
    if mode["source"] == "pilot_sandbox":
        formal.append("試行沙盒（PILOT SANDBOX）結果永遠不是正式結果")
    if sim_cells:
        formal.append(f"資料含 {len(sim_cells)} 格 SIMULATED SOC 值")
    if sim_dec:
        formal.append(f"資料含 {len(sim_dec)} 筆模擬或沙盒決定（不是實際人工決定）")
    if mode["mode"] == FORMAL:
        missing = participant_ratings.formal_gaps(view, info)
        if missing:
            formal.append(missing)
    mr = mandatory_review.states(view)
    unsettled = [x for x in mr if x["state"] not in ("reviewed_formal",)]
    if unsettled:
        formal.append(f"{len(unsettled)} 項強制設計審查尚未由實際具名覆核者完成")
    # v0.10.10-dev (R06, R09, R11, R14): derived from the run's data; nothing here is decided by the assistant
    r1010 = None
    try:
        from . import g2_audit
        r1010 = g2_audit.deterministic(view, info or {}).get("rules_v01010")
    except Exception:  # noqa: BLE001 - a run without approved G1 / G2 has no such facts
        r1010 = None
    freeze = technical_freeze((info or {}).get("config"))
    provisional = False
    if r1010:
        rel = r1010["release"]
        provisional = rel["provisional"]
        if rel["state"] == "BLOCKED":
            formal.append(f"G2 條件放行為 BLOCKED（{rel['n_blocking']} 項阻擋議題）：下游結果為 PROVISIONAL，不得標為正式核准")
        kr = r1010["k_review"]
        if kr["researcher_review"] < kr["n"]:
            formal.append(f"k 值：{kr['researcher_review']}/{kr['n']} 項是研究者審查的證據導出值（試行與校準案例須逐項由研究者審查；"
                          f"研究者佔位規則 {kr.get('rule_placeholder', 0)} 項、模擬審查 {kr['simulated_review']} 項、無人審查 {kr['no_person_review']} 項）")
        if kr.get("rule_placeholder"):
            formal.append(f"{kr['rule_placeholder']} 項 k=1 是研究者的佔位規則（代理棄權後的最低錨點處理），不是依證據推出的重要度")
        lc = r1010.get("lifecycle_counts") or {}
        openn = sum(lc.get(k, 0) for k in ("OPEN", "RESOLUTION_PROPOSED", "REVISION_APPLIED", "REVALIDATION_PENDING",
                                           "NEEDS_EVIDENCE", "ESCALATED", "SIMULATED_RESOLUTION"))
        if openn:
            formal.append(f"{openn} 項議題尚未達 VERIFIED_RESOLVED 或 ACCEPTED_LIMITATION（提案不是修正；模擬解決不是人工決定）")
    if not freeze["frozen"]:
        formal.append("SMPF–MAS 技術版本尚未凍結（須由研究者在兩個試行案例校準後核准；與 SMPF 方法規則的核定分開）")
    if mode["mode"] == DEVELOPMENT and red == [] and any(
            f.get("code") == "IC_SOC_SIMULATED" for f in (integrity or {}).get("findings") or []):
        pass  # the simulated label is not a development defect
    return {"rules_v01010": r1010, "technical_freeze": freeze, "provisional": provisional,
            "mode": mode, "label": label(mode, len(sim_cells), len(sim_dec)),
            "historical_approval": historical, "current_validity": current,
            "development_completion": dev,
            "formal_eligibility": {"eligible": not formal, "reasons": formal},
            "simulated_soc_cells": [f"{r}:{d}" for r, d in sim_cells], "simulated_decisions": sim_dec,
            "soc_source_counts": prov["counts"]}
