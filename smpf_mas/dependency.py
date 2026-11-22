"""Version-aware cross-gate dependency tracking (engine 0.10.0, handbook v0.10.8, RD-V0108-20261121).

Every gate approval stands on specific content. This module fingerprints that content (from the versions the
approval references, or from the versions that existed when it was written) and compares it with the run's CURRENT
content (the latest stage outputs, human importance records, SOC reviews, weights and method decision):

    G1  evidence, URs (text + evidence), two-layer classification
    G2  G1 content it was built on, k_i, DRs (text + detail record), relation matrix r_ij
    G3  G2 content it was built on, SOC ratings (candidates with the human reviews laid over them), SOC weights
    G4  G3 content it was built on, alpha / beta, the design team's method decision

A gate whose own content changed is STALE; a gate whose upstream gate is stale, superseded or missing has an INVALID
DEPENDENCY. Either way the historical approval stays readable as history only: it never authorises the changed current
version. The numbers affected are listed so the engine recomputes them, and the gate must be re-validated (the same
gate re-checks; a human decision returns to the same gate). FINAL status (`final_status`) additionally needs no
confirmed error, no missing required evidence, no pending human decision, no simulated value and no sandbox.
Read-only: nothing here writes to the run.
"""
from __future__ import annotations

from . import scoring
from .util import sha256_obj

GATES = ("G1", "G2", "G3", "G4")
UPSTREAM = {"G2": "G1", "G3": "G2", "G4": "G3"}
LAYOUT = "v0.10.10"  # R13 selective layout: G3 rests on the DRs' content, not on Q (k / r changes do not touch SOC)
ARTIFACTS = {"G1": ("evidence", "urs", "classification"),
             "G2": ("upstream_urs", "k", "drs", "relations"),
             "G3": ("upstream_drs", "dr_basis", "soc_ratings", "soc_weights"),
             "G4": ("upstream_scores", "alpha_beta", "method_decision")}
ARTIFACT_ZH = {"evidence": "證據", "urs": "使用者需求 UR", "classification": "雙層分類", "upstream_urs": "G1 核准的 UR",
               "k": "UR 重要度 k", "drs": "設計要求 DR", "relations": "QFD 關係值 r", "upstream_drs": "G2 核准的 DR／Q",
               "dr_basis": "G2 核准的 DR 內容（SOC 評估的依據）", "soc_ratings": "SOC 評分", "soc_weights": "SOC 權重", "upstream_scores": "G3 核准的 S",
               "alpha_beta": "α／β", "method_decision": "設計團隊方法決策"}
# the numerical outputs that must be recomputed when an artifact changes
RECOMPUTE = {"evidence": ["h", "Q", "S", "M", "P", "ranks"], "urs": ["h", "Q", "M", "P", "ranks"],
             "classification": [], "upstream_urs": ["h", "Q", "M", "P", "ranks"], "k": ["h", "Q", "M", "P", "ranks"],
             "drs": ["h", "Q", "S", "M", "P", "ranks"], "relations": ["h", "Q", "M", "P", "ranks"],
             "upstream_drs": ["S", "M", "P", "ranks"], "dr_basis": ["S", "M", "P", "ranks"], "soc_ratings": ["S", "M", "P", "ranks"],
             "soc_weights": ["S", "M", "P", "ranks"], "upstream_scores": ["M", "P", "ranks"],
             "alpha_beta": ["P", "ranks"], "method_decision": ["final order"]}
STATE_ZH = {"current": "目前有效", "stale": "過期（內容已變更，需重新驗證）",
            "invalid_dependency": "上游無效（需重新驗證）", "not_approved": "尚未核准", "superseded": "已被取代（歷史紀錄）"}


def _get(view, key, version=None):
    try:
        return view.get(key, version)
    except Exception:  # noqa: BLE001 - a view without read access to a key is treated as absent
        return None


def _entry(view, key, version=None):
    try:
        return view.get_entry(key, version)
    except Exception:  # noqa: BLE001
        return None


def _latest(view, key):
    try:
        return view.latest_version(key)
    except Exception:  # noqa: BLE001
        return None


def entry_at(view, key, ts: str | None):
    """The latest version of `key` written at or before timestamp `ts` (None when there was none)."""
    n = _latest(view, key) or 0
    for v in range(n, 0, -1):
        e = _entry(view, key, v)
        if e and (ts is None or str(e.get("created_at") or "") <= str(ts)):
            return e
    return None


def _fp(x) -> str:
    return sha256_obj(x)[:16]


# ----------------------------------------------------------------- content fingerprints
def _evidence_fp(evidence) -> str:
    return _fp(sorted((e.get("evidence_id"), e.get("text")) for e in evidence or []))


def _ur_fps(env: dict | None, ids) -> dict:
    ids = set(ids or [])
    needs = [n for n in (env or {}).get("needs") or [] if n.get("need_id") in ids]
    return {"urs": _fp(sorted((n["need_id"], n.get("text"), sorted(n.get("evidence_ids") or [])) for n in needs)),
            "classification": _fp(sorted((n["need_id"], n.get("experience_level"), n.get("design_category"),
                                          sorted(n.get("secondary_levels") or []),
                                          sorted(n.get("secondary_categories") or [])) for n in needs))}


def _dr_fp(env: dict | None, ids) -> str:
    ids = set(ids or [])
    det = {d.get("requirement_id"): d for d in (env or {}).get("dr_details") or [] if isinstance(d, dict)}
    return _fp(sorted((r["requirement_id"], r.get("requirement_text"), det.get(r["requirement_id"]))
                      for r in (env or {}).get("requirements") or [] if r.get("requirement_id") in ids))


def _rel_fp(env: dict | None, dr_ids, need_ids) -> str:
    dr_ids, need_ids = set(dr_ids or []), set(need_ids or [])
    cells = []
    for r in (env or {}).get("requirements") or []:
        if r.get("requirement_id") not in dr_ids:
            continue
        for rel in r.get("relations") or []:
            if rel.get("need_id") in need_ids:
                cells.append((r["requirement_id"], rel["need_id"], rel.get("strength")))
    return _fp(sorted(cells, key=str))


def _k_fp(k: dict) -> str:
    return _fp(sorted(k.items()))


def _ratings_from(view, soc_env: dict | None, soc_version, active) -> dict:
    """The ratings the deterministic SOC step would use now (same function as the run: calc.compute_soc)."""
    from . import calc, soc_review
    reviews = soc_review.reviews_for(view, {"key": "stage3/soc", "version": soc_version}) if soc_version else {}
    res = calc.compute_soc((soc_env or {}).get("assessments") or [], list(active or []), None, reviews=reviews)
    return dict(res["ratings"], **{f"missing:{rid}": None for rid in res["missing"]})


# ----------------------------------------------------------------- approved vs current
def _approved_basis(view, gate: str, ap: dict, ap_entry: dict) -> dict:
    ts = ap_entry.get("created_at")
    out = {}
    if gate == "G1":
        env = _get(view, ap["needs_ref"]["key"], ap["needs_ref"]["version"])
        ev = entry_at(view, "input/evidence", ts)
        out["evidence"] = _evidence_fp((ev or {}).get("payload"))
        out.update(_ur_fps(env, ap.get("approved_need_ids")))
    elif gate == "G2":
        env = _get(view, ap["requirements_ref"]["key"], ap["requirements_ref"]["version"])
        calc = _get(view, ap["calc_ref"]["key"], ap["calc_ref"]["version"]) or {}
        need_ids = calc.get("need_ids") or []
        g1 = entry_at(view, "approved/G1", ts)
        g1p = (g1 or {}).get("payload") or {}
        g1env = _get(view, g1p["needs_ref"]["key"], g1p["needs_ref"]["version"]) if g1p.get("needs_ref") else None
        out["upstream_urs"] = _ur_fps(g1env, need_ids)["urs"]
        out["k"] = _k_fp({r["need_id"]: r["score"] for r in calc.get("importance_used") or []})
        out["drs"] = _dr_fp(env, ap.get("active_requirement_ids"))
        out["relations"] = _rel_fp(env, ap.get("active_requirement_ids"), need_ids)
    elif gate == "G3":
        calc = _get(view, ap["calc_ref"]["key"], ap["calc_ref"]["version"]) or {}
        g2 = entry_at(view, "approved/G2", ts)
        g2p = (g2 or {}).get("payload") or {}
        q = (_get(view, g2p["calc_ref"]["key"], g2p["calc_ref"]["version"]) or {}).get("q") if g2p.get("calc_ref") else None
        out["upstream_drs"] = _fp(sorted((q or {}).items()))
        out["soc_ratings"] = _fp(sorted(dict(calc.get("ratings") or {}, **{f"missing:{rid}": None for rid in
                                                                           calc.get("missing") or []}).items(), key=str))
        out["soc_weights"] = _fp(calc.get("weights"))
    else:
        pri = _get(view, ap["prioritization_ref"]["key"], ap["prioritization_ref"]["version"]) or {}
        out["upstream_scores"] = _fp(sorted((r["requirement_id"], r.get("qfd_normalized"), r.get("soc_weighted"))
                                            for r in pri.get("requirements") or []))
        out["alpha_beta"] = _fp(pri.get("integration_weights"))
        md = _get(view, "human/method_decision", ap.get("method_decision_version")) \
            if ap.get("method_decision_version") else None
        out["method_decision"] = _fp(md)
    return out


def _current_basis(view, gate: str, ap: dict) -> dict:
    out = {}
    excl = _get(view, "workflow/exclusions") or {}
    if gate == "G1":
        env = _get(view, "stage1/needs")
        ids = [n.get("need_id") for n in (env or {}).get("needs") or [] if n.get("need_id") not in set(excl.get("G1") or [])]
        out["evidence"] = _evidence_fp(_get(view, "input/evidence"))
        out.update(_ur_fps(env, ids))
    elif gate == "G2":
        from .calc import resolve_importance
        env = _get(view, "stage2/requirements")
        calc = _get(view, ap["calc_ref"]["key"], ap["calc_ref"]["version"]) or {}
        need_ids = calc.get("need_ids") or []
        g1 = _get(view, "approved/G1")
        g1env = _get(view, g1["needs_ref"]["key"], g1["needs_ref"]["version"]) \
            if g1 and not g1.get("superseded") and g1.get("needs_ref") else None
        out["upstream_urs"] = _ur_fps(g1env, need_ids)["urs"] if g1env else "no-current-G1"
        approved_k = {r["need_id"]: r for r in calc.get("importance_used") or []}
        k, _, missing = resolve_importance(need_ids, _get(view, "input/importance_records"),
                                           _get(view, "human/importance") or [])
        for nid in missing:  # an AI candidate that qualified by policy stays as approved unless a person changed it
            if nid in approved_k:
                k[nid] = approved_k[nid]["score"]
        out["k"] = _k_fp(k)
        active = [r.get("requirement_id") for r in (env or {}).get("requirements") or []
                  if r.get("requirement_id") not in set(excl.get("G2") or []) | set(excl.get("G3") or [])]
        out["drs"] = _dr_fp(env, active)
        out["relations"] = _rel_fp(env, active, need_ids)
    elif gate == "G3":
        g2 = _get(view, "approved/G2")
        q = None
        if g2 and not g2.get("superseded"):
            q = (_get(view, g2["calc_ref"]["key"], g2["calc_ref"]["version"]) or {}).get("q")
        layout = (ap.get("dependency_fingerprints") or {}).get("_layout")
        if layout == LAYOUT:  # R13: SOC depends on the DR content it assessed, not on Q
            envg2 = None
            if g2 and not g2.get("superseded") and g2.get("requirements_ref"):
                envg2 = _get(view, g2["requirements_ref"]["key"], g2["requirements_ref"]["version"])
            c3 = _get(view, ap["calc_ref"]["key"], ap["calc_ref"]["version"]) or {}
            out["dr_basis"] = _dr_fp(envg2, c3.get("active_requirement_ids")) if envg2 is not None else "no-current-G2"
            out["_layout"] = LAYOUT
        else:
            out["upstream_drs"] = _fp(sorted((q or {}).items())) if q is not None else "no-current-G2"
        soc_v = _latest(view, "stage3/soc")
        calc = _get(view, ap["calc_ref"]["key"], ap["calc_ref"]["version"]) or {}
        ratings = _ratings_from(view, _get(view, "stage3/soc"), soc_v, calc.get("active_requirement_ids"))
        out["soc_ratings"] = _fp(sorted(ratings.items(), key=str))
        from .views import latest_weight_approval
        w = latest_weight_approval(view, "soc_weights")
        out["soc_weights"] = _fp((w or {}).get("weights"))
    else:
        g3 = _get(view, "approved/G3")
        g2 = _get(view, "approved/G2")
        rows = []
        if g3 and not g3.get("superseded") and g2 and not g2.get("superseded"):
            q = (_get(view, g2["calc_ref"]["key"], g2["calc_ref"]["version"]) or {}).get("q") or {}
            s = (_get(view, g3["calc_ref"]["key"], g3["calc_ref"]["version"]) or {}).get("s") or {}
            rows = sorted((rid, q.get(rid), s.get(rid)) for rid in q)
        out["upstream_scores"] = _fp(rows) if rows else "no-current-G3"
        from .views import latest_weight_approval
        ab = latest_weight_approval(view, "integration_weights")
        out["alpha_beta"] = _fp((ab or {}).get("weights"))
        out["method_decision"] = _fp(_get(view, "human/method_decision"))
    return out


def gate_validity(view) -> list:
    """One row per gate: historical approval (as recorded) next to its CURRENT validity."""
    rows, prev_ok = [], True
    for g in GATES:
        e = _entry(view, f"approved/{g}")
        ap = (e or {}).get("payload")
        row = {"gate": g, "historical_passed": False, "approved_ref": None, "approved_at": None, "state": "not_approved",
               "changed": [], "recompute": [], "upstream_ok": prev_ok, "fingerprints": {}}
        if ap and ap.get("superseded"):
            row.update(state="superseded", approved_ref=f"approved/{g}@v{e['version']}",
                       superseded_reason=ap.get("reason"))
            # the last real approval stays visible as history
            for v in range(e["version"] - 1, 0, -1):
                old = _entry(view, f"approved/{g}", v)
                if old and not old["payload"].get("superseded"):
                    row.update(historical_passed=True, approved_at=old.get("created_at"))
                    break
            prev_ok = False
        elif ap:
            row.update(historical_passed=True, approved_ref=f"approved/{g}@v{e['version']}",
                       approved_at=e.get("created_at"), pilot_sandbox=bool(ap.get("pilot_sandbox")))
            try:
                then = ap.get("dependency_fingerprints") or _approved_basis(view, g, ap, e)
                now = _current_basis(view, g, ap)
            except Exception as exc:  # noqa: BLE001 - an unreadable basis is an invalid dependency, never "current"
                then, now = {}, {"unreadable": str(exc)}
            changed = sorted(k for k in set(then) | set(now) if then.get(k) != now.get(k))
            row["fingerprints"] = {"approved": then, "current": now}
            row["changed"] = changed
            row["recompute"] = sorted({x for k in changed for x in RECOMPUTE.get(k, [])})
            if changed:
                row["state"] = "stale"
            elif not prev_ok:
                row["state"] = "invalid_dependency"
            else:
                row["state"] = "current"
            prev_ok = prev_ok and row["state"] == "current"
        else:
            prev_ok = False
        row["state_zh"] = STATE_ZH[row["state"]]
        row["changed_zh"] = [ARTIFACT_ZH.get(c, c) for c in row["changed"]]
        rows.append(row)
    return rows


def earliest_invalid(rows: list) -> str | None:
    """The first gate whose historical approval no longer covers the current content (stale / invalid dependency)."""
    for r in rows:
        if r["state"] in ("stale", "invalid_dependency"):
            return r["gate"]
    return None


def approval_fingerprints(view, gate: str, ap: dict, layout: str | None = None) -> dict:
    """Fingerprints to store with a new approval (same function the current side uses, so a fresh approval is
    'current' by construction). layout LAYOUT (v0.10.10, R13) makes a G3 approval rest on the DR content instead of Q."""
    if layout == LAYOUT and gate == "G3":
        ap = dict(ap, dependency_fingerprints={"_layout": LAYOUT})
    return _current_basis(view, gate, ap)


def changed_items(view, gate: str) -> dict:
    """R13: which URs / DRs an approval's stale content concerns (read-only; empty when nothing is attributable)."""
    rows = {r["gate"]: r for r in gate_validity(view)}
    row = rows.get(gate) or {}
    out = {"gate": gate, "changed": row.get("changed") or [], "drs": [], "urs": []}
    e = _entry(view, f"approved/{gate}")
    ap = (e or {}).get("payload") or {}
    try:
        if gate == "G3" and ap:
            g2_then = entry_at(view, "approved/G2", e.get("created_at"))
            g2_now = _get(view, "approved/G2")
            if g2_then and g2_now:
                pt, pn = g2_then["payload"], g2_now
                et = _get(view, pt["requirements_ref"]["key"], pt["requirements_ref"]["version"])
                en = _get(view, pn["requirements_ref"]["key"], pn["requirements_ref"]["version"])
                ids = (_get(view, ap["calc_ref"]["key"], ap["calc_ref"]["version"]) or {}).get("active_requirement_ids") or []
                out["drs"] = sorted(i for i in ids if _dr_fp(et, [i]) != _dr_fp(en, [i]))
    except Exception:  # noqa: BLE001 - attribution is advisory
        pass
    return out


def final_status(view, integrity: dict | None = None, sandbox: bool = False, simulated: bool = False) -> dict:
    """FINAL only when every gate is current, the run completed with a design-team decision, there is no confirmed
    error, no missing required evidence, no pending human decision, no simulated value and no sandbox."""
    rows = gate_validity(view)
    reasons = []
    for r in rows:
        if r["state"] != "current":
            why = f"{r['gate']}：{r['state_zh']}"
            if r["changed"]:
                why += "（變更：" + "、".join(r["changed_zh"]) + "）"
            reasons.append(why)
    st = _get(view, "workflow/state") or {}
    if st.get("status") != "completed":
        reasons.append(f"Run 未完成（{st.get('phase')}／{st.get('status')}）")
    open_req = [r for r in (_get(view, "human/requests") or {}).values() if r.get("status") in ("open", "paused")]
    if open_req:
        reasons.append(f"尚有 {len(open_req)} 項待決的人工請求")
    if _get(view, "human/method_decision") is None:
        reasons.append("尚無設計團隊方法決策")
    if integrity:
        red = [f for f in integrity.get("findings") or [] if f.get("class") == "red"]
        if red:
            reasons.append(f"目前完整性檢核有 {len(red)} 項確認錯誤")
        if any(f.get("code") == "IC_EVIDENCE_NOT_FOUND" for f in integrity.get("findings") or []):
            reasons.append("有引用但不存在的必要證據")
    if simulated:
        reasons.append("SOC 含模擬值（SIMULATED），不是研究結果")
    if sandbox:
        reasons.append("試行沙盒（PILOT SANDBOX）結果永遠不是正式結果")
    return {"final_eligible": not reasons, "blocking_reasons": reasons, "gates": rows}
