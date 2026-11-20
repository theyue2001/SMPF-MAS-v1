"""Mechanism-ablation integrity (08/03, 08/04): show that B2 differs from B1
ONLY in supplementary cross-stage memory retrieval.

Evidence used (all read-only): run.json config / versions / backend, the
run_created log event, the memory access table, memory_retrieval[_ablated]
log events, Claude Code task packets (when the run used them), and the
governance events (QC gate checks, gate passes, escalations, human decisions).
"""
from __future__ import annotations

import json
from pathlib import Path

from ..util import sha256_obj
from .fairness import run_profile
from .reader import RunReader

# Memory keys that make up basic persistence / necessary stage hand-offs, by the
# stage that writes them. Only stages a run actually reached are required.
BASIC_KEYS = {
    "intake": ["input/case_meta", "input/evidence", "input/contexts", "input/need_clues",
               "input/importance_records", "rules/method_rules"],
    "stage1": ["stage1/context_analysis", "stage1/needs"],
    "G1": ["approved/G1"], "stage2": ["stage2/requirements"], "G2": ["stage2/qfd_calc", "approved/G2"],
    "stage3": ["stage3/soc"], "G3": ["stage3/soc_calc", "approved/G3"], "G4": ["stage4/prioritization", "approved/G4"],
}
SUPPLEMENTARY_TASKS = ("translate_qfd", "evaluate_soc")


def _packets(r: RunReader) -> list[dict] | None:
    spec = r.info.get("backend") or {}
    if spec.get("type") != "claude_code":
        return None
    d = Path(spec.get("tasks_dir") or (r.run_dir / "agent_tasks"))
    out = []
    for p in sorted(d.glob("*/task.json")):
        try:
            pk = json.loads(p.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            out.append({"path": str(p), "task": None, "has_supplementary_context": None, "unreadable": True})
            continue
        out.append({"path": str(p), "task": pk.get("task"), "agent_id": pk.get("agent_id"),
                    "has_supplementary_context": "supplementary_context" in (pk.get("inputs") or {})})
    return out


def _reached(r: RunReader) -> list[str]:
    keys = set(r.keys())
    reached = ["intake"]
    for stage, gate in (("stage1", "G1"), ("stage2", "G2"), ("stage3", "G3")):
        if any(k in keys for k in BASIC_KEYS[stage]):
            reached.append(stage)
        if f"approved/{gate}" in keys:
            reached.append(gate)
    if "approved/G4" in keys:
        reached.append("G4")
    return reached


def _memory_profile(r: RunReader) -> dict:
    acc = r.access_log()
    retrieve_ok = [a for a in acc if a["op"] == "retrieve" and a["allowed"]]
    retrieve_ablated = [a for a in acc if a["op"] == "retrieve" and not a["allowed"] and a["note"] == "ablated (B2)"]
    essential = sorted({(a["actor"], a["key"]) for a in acc if a["op"] == "read" and a["allowed"]
                        and a["actor"] not in ("human",)})
    denied_reads = [a for a in acc if a["op"] == "read" and not a["allowed"]]
    keys = set(r.keys())
    reached = _reached(r)
    missing = [k for s in reached for k in BASIC_KEYS.get(s, []) if k not in keys]
    return {"retrieve_allowed_rows": len(retrieve_ok), "retrieve_ablated_rows": len(retrieve_ablated),
            "memory_retrieval_events": len(r.events("memory_retrieval")),
            "memory_retrieval_ablated_events": len(r.events("memory_retrieval_ablated")),
            "essential_reads": essential, "denied_reads": len(denied_reads),
            "stages_reached": reached, "basic_keys_missing": missing,
            "gate_checks": sorted({(e.get("gate_id"), e.get("agent_id")) for e in r.events("gate_check")},
                                  key=lambda t: tuple(str(x) for x in t)),
            "gate_passes": [e.get("gate_id") for e in r.events("gate_pass")],
            "gate_pass_agents": sorted({e.get("agent_id") for e in r.events("gate_pass")} - {None}),
            "escalations": len(r.events("escalate_to_human", "adjudication_requested")),
            "human_decisions": len(r.events("human_decision")),
            "has_workflow_state": "workflow/state" in keys, "has_human_requests": "human/requests" in keys,
            "packets": _packets(r)}


def check_ablation(b1_dir, b2_dir) -> dict:
    with RunReader(b1_dir) as r1, RunReader(b2_dir) as r2:
        p1, p2 = run_profile(r1), run_profile(r2)
        m1, m2 = _memory_profile(r1), _memory_profile(r2)
    checks = []

    def add(cid, status, detail, evidence=None):
        checks.append({"id": cid, "status": status, "detail": detail, "evidence": evidence})

    add("conditions", "pass" if (p1["condition"], p2["condition"]) == ("B1", "B2") else "fail",
        f"run conditions are {p1['condition']} / {p2['condition']} (expected B1 / B2)")
    add("same_case_input", "pass" if (p1["case_id"], p1["input_hash"]) == (p2["case_id"], p2["input_hash"]) else "fail",
        "same case and input hash" if p1["input_hash"] == p2["input_hash"] else "case input differs",
        {"B1": p1["input_hash"], "B2": p2["input_hash"]})
    diff_keys = sorted(k for k in set(p1["config"]) | set(p2["config"])
                       if sha256_obj(p1["config"].get(k)) != sha256_obj(p2["config"].get(k)))
    integ = [c for c, p in (("B1", p1), ("B2", p2)) if p["logged_config_hash"] != p["config_hash"]]
    if diff_keys or integ:
        add("config_identical_except_condition", "fail",
            (f"config keys differ: {diff_keys}" if diff_keys else "") +
            (("; " if diff_keys else "") + f"run.json config of {integ} does not match the hash logged at creation"
             if integ else ""), {"differing_keys": diff_keys, "config_hash_mismatch": integ})
    else:
        add("config_identical_except_condition", "pass", "configs identical; the condition id is the only setting "
            "that differs (it is not part of the config)", {"config_hash": p1["config_hash"]})
    add("versions_and_backend",
        "pass" if (p1["versions"], p1["backend"], p1["declared_models"]) == (p2["versions"], p2["backend"],
                                                                           p2["declared_models"]) else "fail",
        "same engine / method / schema / scoring versions, backend and declared model",
        {"B1": [p1["versions"], p1["backend"], p1["declared_models"]],
         "B2": [p2["versions"], p2["backend"], p2["declared_models"]]})
    add("retrieval_switch",
        "pass" if (p1["logged_retrieval_enabled"], p2["logged_retrieval_enabled"]) == (True, False) else "fail",
        f"supplementary_retrieval_enabled logged as B1={p1['logged_retrieval_enabled']}, "
        f"B2={p2['logged_retrieval_enabled']}")
    if m1["memory_retrieval_events"] and m1["retrieve_allowed_rows"] and not m1["retrieve_ablated_rows"]:
        add("retrieval_used_in_B1", "pass", "B1 performed supplementary cross-stage retrieval",
            {k: m1[k] for k in ("memory_retrieval_events", "retrieve_allowed_rows")})
    elif m1["retrieve_ablated_rows"] or m1["memory_retrieval_ablated_events"]:
        add("retrieval_used_in_B1", "fail", "retrieval was ablated in B1",
            {k: m1[k] for k in ("retrieve_ablated_rows", "memory_retrieval_ablated_events")})
    else:
        add("retrieval_used_in_B1", "flag", "B1 never reached a step that uses supplementary retrieval "
            "(the switch was not exercised)", {"stages_reached": m1["stages_reached"]})
    if m2["retrieve_allowed_rows"] or m2["memory_retrieval_events"]:
        add("retrieval_absent_in_B2", "fail", "B2 performed supplementary retrieval",
            {k: m2[k] for k in ("memory_retrieval_events", "retrieve_allowed_rows")})
    elif m2["retrieve_ablated_rows"] and m2["memory_retrieval_ablated_events"]:
        add("retrieval_absent_in_B2", "pass", "every supplementary retrieval attempt in B2 was denied as ablated",
            {k: m2[k] for k in ("retrieve_ablated_rows", "memory_retrieval_ablated_events")})
    else:
        add("retrieval_absent_in_B2", "flag", "B2 made no retrieval attempt (the switch was not exercised)",
            {"stages_reached": m2["stages_reached"]})
    missing = {c: m["basic_keys_missing"] for c, m in (("B1", m1), ("B2", m2)) if m["basic_keys_missing"]}
    add("basic_memory_present", "fail" if missing else "pass",
        f"basic memory / hand-off keys missing: {missing}" if missing else
        "basic persistence and every necessary hand-off key present for the stages each run reached",
        {"B1": m1["stages_reached"], "B2": m2["stages_reached"]})
    e1, e2 = set(map(tuple, m1["essential_reads"])), set(map(tuple, m2["essential_reads"]))
    if e1 == e2:
        add("essential_handoffs_identical", "pass", f"the same {len(e1)} essential (actor, key) hand-off reads "
            "occurred in B1 and B2")
    else:
        add("essential_handoffs_identical", "flag", "essential hand-off reads differ (this can follow from a "
            "different gate path; inspect)", {"only_B1": sorted(e1 - e2), "only_B2": sorted(e2 - e1)})
    denied = {c: m["denied_reads"] for c, m in (("B1", m1), ("B2", m2)) if m["denied_reads"]}
    if denied:
        add("no_denied_handoffs", "flag", "permission-denied reads recorded", denied)
    k1, k2 = m1["packets"], m2["packets"]
    if k1 is None and k2 is None:
        add("packets_no_supplementary_context", "not_applicable", "no task packets (file backend); the memory "
            "access log is the evidence for the switch")
    else:
        leaked = [p["path"] for p in (k2 or []) if p.get("has_supplementary_context") or p.get("unreadable")]
        supp1 = [p for p in (k1 or []) if p.get("task") in SUPPLEMENTARY_TASKS]
        if leaked:
            add("packets_no_supplementary_context", "fail", "B2 task packets carry supplementary_context "
                "(or are unreadable)", leaked)
        elif supp1 and not all(p["has_supplementary_context"] for p in supp1):
            add("packets_no_supplementary_context", "flag", "B2 packets carry none, but some B1 QFD/SOC packets "
                "also lack supplementary_context", [p["path"] for p in supp1 if not p["has_supplementary_context"]])
        else:
            add("packets_no_supplementary_context", "pass", "no B2 packet carries supplementary_context; B1 QFD/SOC "
                "packets do", {"B1_packets": len(k1 or []), "B2_packets": len(k2 or [])})
    gov = []
    g1 = {g for g, _ in m1["gate_checks"]}
    g2 = {g for g, _ in m2["gate_checks"]}
    for c, m in (("B1", m1), ("B2", m2)):
        if not m["has_workflow_state"] or not m["has_human_requests"]:
            gov.append(f"{c}: coordinator state or human-request channel missing")
        if any(a != "quality_checker" for _, a in m["gate_checks"]):
            gov.append(f"{c}: gate checks not by quality_checker")
        if m["gate_passes"] and m["gate_pass_agents"] != ["coordinator"]:
            gov.append(f"{c}: gate passes not recorded by coordinator")
    common = set(m1["stages_reached"]) & set(m2["stages_reached"])
    for gate in ("G1", "G2", "G3", "G4"):
        stage = {"G1": "stage1", "G2": "stage2", "G3": "stage3", "G4": "G3"}[gate]
        if stage in common and ((gate in g1) != (gate in g2)):
            gov.append(f"QC gate check {gate} present in only one run")
    add("governance_mechanisms_present", "fail" if gov else "pass",
        "; ".join(gov) if gov else "QC gate checks, coordinator gate passes and the human-escalation channel are "
        "present in both runs",
        {"B1": {k: m1[k] for k in ("gate_passes", "escalations", "human_decisions")},
         "B2": {k: m2[k] for k in ("gate_passes", "escalations", "human_decisions")}})
    logs = {c: p["log_problems"] for c, p in (("B1", p1), ("B2", p2)) if not p["log_ok"]}
    add("log_integrity", "fail" if logs else "pass", "execution log hash chain broken" if logs else
        "both execution logs verify", logs or None)
    statuses = {c["status"] for c in checks}
    return {"check": "mechanism_ablation_integrity",
            "status": "fail" if "fail" in statuses else ("pass_with_flags" if "flag" in statuses else "pass"),
            "runs": {"B1": p1["run_id"], "B2": p2["run_id"]}, "checks": checks,
            "note": "B2 must differ from B1 only in supplementary cross-stage retrieval (08/03, 08/04). This check "
                    "does not evaluate the effect of that retrieval."}
