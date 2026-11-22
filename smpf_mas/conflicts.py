"""DR-DR conflict states (engine 0.11.0, handbook v0.10.9-dev, RD-V0109-20261122). Read-only.

Sources of a conflict (each kept with its own evidence, never merged into a score):
  roof            a negative roof correlation (weak_negative / strong_negative) between two DRs
  negative_impact a DR's recorded negative effect on a UR that another DR serves (recorded separately from the positive
                  QFD matrix; e.g. dehumidification drying the skin)
  agent_conflict  a conflict the QFD translator recorded in stage2 `conflicts`

State (one per DR pair), derived from records - a person CONFIRMING that a conflict exists is not RESOLVING it:
  identified            found in the G2 output; nothing decided
  confirmed             a person accepted the flag at a gate (waiver of the roof / conflict issue): the conflict is known
                        and kept - it is NOT resolved
  resolution_proposed   a domain agent proposed alternatives / a priority rule (g2_audit); not a decision
  resolved_simulated    a SIMULATED development decision recorded a resolution (DEVELOPMENT mode only)
  resolved              a person's recorded resolution decision (post_run_correction conflict_state, state resolved)
"""
from __future__ import annotations

from .views import current_approval

STATES = ("identified", "confirmed", "resolution_proposed", "resolved_simulated", "resolved")
STATE_ZH = {"identified": "已識別（未決）", "confirmed": "已確認存在（未解決）", "resolution_proposed": "已有解決方案提案（未決）",
            "resolved_simulated": "模擬決定已解決（開發測試，非實際決定）", "resolved": "已由人工決定解決"}
NEGATIVE = ("weak_negative", "strong_negative")


def _get(view, key, version=None):
    try:
        return view.get(key, version)
    except Exception:  # noqa: BLE001
        return None


def pair_id(a: str, b: str) -> str:
    x, y = sorted((a, b))
    return f"{x}~{y}"


def _env2(view) -> dict:
    ap2 = current_approval(view, "G2")
    if ap2:
        return _get(view, ap2["requirements_ref"]["key"], ap2["requirements_ref"]["version"]) or {}
    return _get(view, "stage2/requirements") or {}


def identified(env2: dict) -> dict:
    out = {}
    for r in env2.get("roof") or []:
        if r.get("correlation") in NEGATIVE:
            pid = pair_id(r["requirement_a"], r["requirement_b"])
            x = out.setdefault(pid, {"pair": pid, "requirement_ids": sorted((r["requirement_a"], r["requirement_b"])),
                                     "sources": [], "evidence_ids": set()})
            x["sources"].append({"kind": "roof", "correlation": r["correlation"], "status": r.get("status"),
                                 "rationale": r.get("rationale")})
            x["evidence_ids"] |= set(r.get("evidence_ids") or [])
    serves = {}
    for d in env2.get("requirements") or []:
        for rel in d.get("relations") or []:
            if (rel.get("strength") or 0) >= 5:
                serves.setdefault(rel["need_id"], set()).add(d["requirement_id"])
    for n in env2.get("negative_impacts") or []:
        for nid in str(n.get("affected") or "").replace("、", ",").split(","):
            nid = nid.strip().split(" ")[0]
            for other in sorted(serves.get(nid, set()) - {n["requirement_id"]}):
                pid = pair_id(n["requirement_id"], other)
                x = out.get(pid)
                if x is None:
                    continue  # a negative effect without a roof conflict stays a negative-impact record only
                x["sources"].append({"kind": "negative_impact", "affected": nid, "risk": n.get("risk"),
                                     "handling_proposal": n.get("handling_proposal")})
                x["evidence_ids"] |= set(n.get("evidence_ids") or [])
    for c in env2.get("conflicts") or []:
        text = str(c)
        for pid, x in out.items():
            a, b = x["requirement_ids"]
            if a in text and b in text:
                x["sources"].append({"kind": "agent_conflict", "text": text[:400]})
    for x in out.values():
        x["evidence_ids"] = sorted(x["evidence_ids"])
    return out


def states(view) -> list:
    from . import evaluation_mode as em
    from . import post_run_correction as prc
    env2 = _env2(view)
    found = identified(env2)
    confirmed = {}
    reqs = _get(view, "human/requests") or {}
    waivers = _get(view, "workflow/waivers") or {}
    for w in waivers.values():
        subj = str(w.get("subject") or "")
        if subj.startswith("roof:"):
            subj = subj[5:]
        if "~" in subj and (str(w.get("code") or "").startswith("ROOF") or "CONFLICT" in str(w.get("code") or "")):
            parts = subj.split("~")
            if len(parts) == 2:
                confirmed.setdefault(pair_id(parts[0].strip(), parts[1].strip()), w)
    for r in reqs.values():
        for i in r.get("issues") or []:
            if i.get("resolution") == "waived_by_human" and "CONFLICT" in str(i.get("code")):
                for pid, x in found.items():
                    a, b = x["requirement_ids"]
                    if a in str(i.get("subject")) + str(i.get("message")) and b in str(i.get("subject")) + str(i.get("message")):
                        confirmed.setdefault(pid, {"code": i.get("code"), "request_id": r.get("request_id")})
    proposals = {}
    for p in (_get(view, "audit/g2/proposals") or {}).get("conflicts") or []:
        if isinstance(p, dict) and p.get("pair"):
            a, b = (p["pair"].split("~") + ["", ""])[:2]
            proposals[pair_id(a, b)] = p
    try:
        ops = prc.applied_ops(view)
    except Exception:  # noqa: BLE001
        ops = []
    decided = {}
    for op in ops:
        if op.get("type") == "conflict_state" and op.get("verified"):
            decided[op.get("pair")] = op
    out = []
    for pid, x in sorted(found.items()):
        op, prop = decided.get(pid), proposals.get(pid)
        if op is not None and (op.get("set") or {}).get("state") == "resolved":
            sim = em.is_simulated_decision({"reviewer_role": op.get("reviewer_role")})
            st = "resolved_simulated" if sim else "resolved"
        elif prop is not None:
            st = "resolution_proposed"
        elif pid in confirmed or (op is not None and (op.get("set") or {}).get("state") == "confirmed"):
            st = "confirmed"
        else:
            st = "identified"
        high = any(s.get("correlation") == "strong_negative" for s in x["sources"] if s["kind"] == "roof")
        w = confirmed.get(pid) or {}
        out.append({**x, "state": st, "state_zh": STATE_ZH[st], "confirmed": pid in confirmed or st != "identified",
                    "confirmed_by": ({"code": w.get("code"), "reviewer_role": w.get("reviewer_role"),
                                      "decided_at": w.get("decided_at")} if w else None),
                    "resolved": st in ("resolved", "resolved_simulated"), "high_impact": high,
                    "escalate_to_human": high and st not in ("resolved",),
                    "basis": (prop or {}).get("basis"), "evidence_vs_inference": (prop or {}).get("evidence_vs_inference"),
                    "scenarios": (prop or {}).get("scenarios") or [], "alternatives": (prop or {}).get("alternatives") or [],
                    "priority_rule": (op or {}).get("set", {}).get("priority_rule") or (prop or {}).get("priority_rule"),
                    "coexistence": (prop or {}).get("coexistence"), "resolution": (op or {}).get("set", {}).get("resolution"),
                    "decision_ref": (op or {}).get("decision_ref"), "open_decision": (prop or {}).get("open_decision"),
                    # R08 (v0.10.10-dev): cause, competing user objectives, triggers, observable acceptance criteria,
                    # decision authority, and the gate that re-validates after a permitted resolution
                    "cause": (prop or {}).get("cause"),
                    "competing_user_objectives": (prop or {}).get("competing_user_objectives") or [],
                    "trigger_conditions": ((op or {}).get("set") or {}).get("trigger_conditions")
                    or (prop or {}).get("trigger_conditions") or [],
                    "acceptance_criteria": ((op or {}).get("set") or {}).get("acceptance_criteria")
                    or (prop or {}).get("acceptance_criteria") or [],
                    "decision_authority": (prop or {}).get("decision_authority"),
                    "revalidation_gate": (prop or {}).get("revalidation_gate") or "G2",
                    "r08_proposal_complete": bool(prop and all(prop.get(k) for k in (
                        "cause", "competing_user_objectives", "trigger_conditions", "acceptance_criteria",
                        "decision_authority", "priority_rule", "alternatives", "scenarios")))})
    return out
