"""Read-only snapshot of one run for the pilot record (nothing is written inside the run directory).

Preserves, per run: identity and versions; every stage output (latest version, verbatim, with hash); the delivered
items (B: current Gate approvals, A: final outputs; the latest unapproved proposal when B stopped earlier); QFD
relations, k_i with provenance, SOC ratings, h / Q / S / M / P and the three rankings, verification and robustness;
evidence references and traceability; Gate reports, approvals, human requests and decisions, abstentions, conflicts;
errors; task-packet timing; transcribed usage; the objective metrics of 08/03 (evaluation.metrics.run_metrics).
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from ..evaluation.metrics import run_metrics
from ..evaluation.reader import RunReader, run_items
from ..scoring import SOC_DIMS
from ..util import read_json, sha256_obj

STAGE_KEYS = ("stage1/context_analysis", "stage1/needs", "stage2/importance", "stage2/requirements",
              "stage2/qfd_calc", "stage3/soc", "stage3/soc_calc", "stage4/prioritization", "stage4/final_selection",
              "stage4/calc_verification", "stage4/robustness")
GOVERNANCE_EVENTS = ("gate_check", "gate_pass", "escalate_to_human", "human_decision", "gate_revalidation",
                     "return_to_domain_agent", "adjudication_requested", "preregistered_human_record",
                     "semantic_qc_retry")
COST_NOTE = ("cost not computed: the subagents run under a Claude Code subscription (no per-call API price); token "
             "counts are only those the harness reported and were transcribed (OD-17: never estimated)")


def _ts(s):
    return datetime.fromisoformat(s)


def _ms(a, b):
    return None if a is None or b is None else round((b - a).total_seconds() * 1000, 3)


def _ids(xs):
    return ";".join(x for x in (xs or []) if isinstance(x, str))


def _latest_outputs(r: RunReader) -> dict:
    out = {}
    for k in STAGE_KEYS:
        e = r.get_entry(k)
        if e is not None:
            out[k] = {"version": e["version"], "versions_total": e["version"], "writer": e["writer"],
                      "created_at": e["created_at"], "payload_sha256": e["payload_hash"],
                      "evidence_ids": e["evidence_ids"], "payload": e["payload"]}
    return out


def _delivered(r: RunReader, latest: dict) -> dict:
    """Items for the tables: the delivered set (run_items) per item type, else the latest proposal."""
    items = run_items(r)
    unapproved = "final_output" if r.condition == "A" else "latest_unapproved"

    def pick(delivered, key, field):
        if delivered:
            return delivered, "delivered"
        payload = (latest.get(key) or {}).get("payload") or {}
        return list(payload.get(field) or []), (unapproved if payload else None)

    needs, nb = pick(items["needs"], "stage1/needs", "needs")
    reqs, rb = pick(items["requirements"], "stage2/requirements", "requirements")
    soc, sb = pick(items["soc"], "stage3/soc", "assessments")
    pri = items["prioritization"] or ((latest.get("stage4/prioritization") or {}).get("payload"))
    pb = "delivered" if items["prioritization"] else (unapproved if pri else None)
    return {"scope": items["scope"], "needs": needs, "needs_basis": nb, "requirements": reqs, "requirements_basis": rb,
            "soc": soc, "soc_basis": sb, "prioritization": pri, "prioritization_basis": pb,
            "final_selection": items["final_selection"]}


def _governance(r: RunReader, latest: dict) -> dict:
    gates = []
    for g in ("G1", "G2", "G3", "G4"):
        n = r.latest_version(f"gate/{g}/report") or 0
        for v in range(1, n + 1):
            rep = r.get(f"gate/{g}/report", v) or {}
            codes = Counter(i.get("code") for i in rep.get("issues") or [])
            gates.append({"gate": g, "report_version": v, "attempt": rep.get("attempt"), "decision": rep.get("decision"),
                          "checked_at": rep.get("checked_at"), "issues": len(rep.get("issues") or []),
                          "open_issues": sum(1 for i in rep.get("issues") or [] if i.get("resolution") == "open"),
                          "issue_codes": dict(sorted(codes.items())),
                          "numeric_thresholds": rep.get("numeric_thresholds")})
    approvals = {}
    for g in ("G1", "G2", "G3", "G4"):
        n = r.latest_version(f"approved/{g}") or 0
        approvals[g] = [{"version": v, "superseded": bool((r.get(f"approved/{g}", v) or {}).get("superseded")),
                         "pilot_sandbox": bool((r.get(f"approved/{g}", v) or {}).get("pilot_sandbox"))}
                        for v in range(1, n + 1)]
    requests = r.get("human/requests") or {}
    decisions = r.get("human/decisions") or []
    conflicts = {k: (v.get("payload") or {}).get("conflicts") for k, v in latest.items()
                 if isinstance(v.get("payload"), dict) and (v["payload"].get("conflicts"))}
    abst = {"urs_abstain": 0, "drs_abstain": 0, "relation_cells_null": 0, "soc_assessments_abstain": 0,
            "soc_dimensions_null": 0, "importance_proposals_abstain": 0}
    p1 = (latest.get("stage1/needs") or {}).get("payload") or {}
    abst["urs_abstain"] = sum(1 for n in p1.get("needs") or [] if n.get("status") == "abstain")
    p2 = (latest.get("stage2/requirements") or {}).get("payload") or {}
    for d in p2.get("requirements") or []:
        abst["drs_abstain"] += d.get("status") == "abstain"
        abst["relation_cells_null"] += sum(1 for x in d.get("relations") or [] if x.get("strength") is None)
    p3 = (latest.get("stage3/soc") or {}).get("payload") or {}
    for a in p3.get("assessments") or []:
        abst["soc_assessments_abstain"] += a.get("status") == "abstain"
        abst["soc_dimensions_null"] += sum(1 for d in SOC_DIMS if (a.get("ratings") or {}).get(d) is None)
    pi = (latest.get("stage2/importance") or {}).get("payload") or {}
    abst["importance_proposals_abstain"] = sum(1 for p in pi.get("proposals") or []
                                               if p.get("status") == "abstain" or p.get("candidate_score") is None)
    return {"gate_reports": gates, "approvals": approvals,
            "human_requests": [{k: q.get(k) for k in ("request_id", "gate_id", "kind", "status", "gate_attempt",
                                                     "created_at", "allowed_decisions")}
                               | {"issue_codes": sorted({i.get("code") for i in q.get("issues") or []})}
                               for q in requests.values()],
            "human_decisions": [{k: d.get(k) for k in ("request_id", "decision", "reviewer_id", "reviewer_role",
                                                      "channel", "provenance", "rationale", "decided_at", "subjects",
                                                      "issue_ids", "target_stage")} for d in decisions],
            "events": dict(sorted(Counter(e["event_type"] for e in r.events(*GOVERNANCE_EVENTS)).items())),
            "item_abstentions": abst, "conflicts_in_outputs": conflicts}


def _errors(r: RunReader) -> list[dict]:
    out = []
    for e in r.log():
        bad = e.get("error") or e["event_type"] in ("run_failed", "execution_failed") \
            or (e["event_type"] == "handoff_validation" and e.get("status") == "invalid") \
            or (e["event_type"] == "backend_call" and e.get("status") == "no_output")
        if bad:
            out.append({"seq": e["seq"], "ts": e["ts"], "event_type": e["event_type"], "stage": e.get("stage"),
                        "gate_id": e.get("gate_id"), "agent_id": e.get("agent_id"), "status": e.get("status"),
                        "error": e.get("error")})
    return out


def _tasks(r: RunReader, usage: dict) -> list[dict]:
    spec = r.info.get("backend") or {}
    if spec.get("type") != "claude_code":
        return []
    d = Path(spec.get("tasks_dir") or (r.run_dir / "agent_tasks"))
    if not d.is_absolute():  # a run created with a relative runs dir stores a cwd-relative path
        d = r.run_dir / "agent_tasks" if (r.run_dir / "agent_tasks").is_dir() else Path.cwd() / d
    calls = {}
    for e in r.events("backend_call"):
        calls.setdefault((e.get("agent_id"), (e.get("details") or {}).get("task")), []).append(e)
    rows = []
    for tp in sorted(d.glob("*/task.json")):
        try:
            pk = read_json(tp)
        except ValueError:
            rows.append({"task_id": tp.parent.name, "unreadable": True})
            continue
        out = tp.parent / "output.json"
        created = _ts(pk["created_at"]) if pk.get("created_at") else None
        answered = datetime.fromtimestamp(out.stat().st_mtime, tz=timezone.utc) if out.exists() else None
        u = usage.get((r.run_id, pk.get("task_id"))) or {}
        rows.append({"task_id": pk.get("task_id"), "agent_id": pk.get("agent_id"), "subagent": pk.get("subagent"),
                     "task": pk.get("task"), "attempt": pk.get("attempt"), "replicate": pk.get("replicate"),
                     "handbook_rules": pk.get("handbook_rules"), "prompt_version": pk.get("prompt_version"),
                     "declared_model": pk.get("declared_model"), "inputs_hash": pk.get("inputs_hash"),
                     "created_at": pk.get("created_at"),
                     "answered_at": answered.isoformat(timespec="milliseconds") if answered else None,
                     "packet_to_output_ms": _ms(created, answered),
                     "output_sha256": sha256_obj(read_json(out)) if out.exists() else None,
                     "usage_total_tokens": u.get("total_tokens"), "usage_tool_uses": u.get("tool_uses"),
                     "usage_duration_ms": u.get("duration_ms"), "usage_model_declared": u.get("model_declared"),
                     "usage_source": u.get("source")})
    return rows


def _timing(r: RunReader) -> dict:
    log = r.log()
    if not log:
        return {"wall_clock_ms": None}
    ts = [_ts(e["ts"]) for e in log]
    spans = {}
    for e, t in zip(log, ts):
        key = e.get("stage") or e.get("gate_id")
        if not key:
            continue
        s = spans.setdefault(key, [t, t])
        s[0], s[1] = min(s[0], t), max(s[1], t)
    return {"first_event": log[0]["ts"], "last_event": log[-1]["ts"], "wall_clock_ms": _ms(min(ts), max(ts)),
            "span_by_stage_or_gate_ms": {k: _ms(a, b) for k, (a, b) in sorted(spans.items())},
            "note": "spans run from a stage's / gate's first to last log event and include waiting for subagents "
                    "and people"}


def _models_prompts(r: RunReader) -> list[dict]:
    seen = {}
    for e in r.events("backend_call"):
        key = (e.get("agent_id"), (e.get("details") or {}).get("task"), e.get("model_version"), e.get("prompt_version"))
        seen[key] = seen.get(key, 0) + 1
    return [{"agent_id": a, "task": t, "model_version": m, "prompt_version": p, "calls": n}
            for (a, t, m, p), n in sorted(seen.items(), key=lambda kv: tuple(str(x) for x in kv[0]))]


def _development_labels(r: RunReader) -> dict:
    """ENG-RC-LABEL-20261123: what in this run is SIMULATED, kept apart from the interview evidence. A simulated
    reviewer decision (reviewer_role simulated_*) is never a person's decision; a simulated SOC cell is never evidence.
    Counts only; the values and the decisions themselves stay in the run."""
    from .. import evaluation_mode as em, soc_provenance
    decisions = r.get("human/decisions") or []
    try:
        cells = [f"{rid}:{dim}" for rid, dim in soc_provenance.for_view(r)["simulated"]]
    except Exception:  # noqa: BLE001 - a run without SOC provenance (condition A before stage 3) has none
        cells = []
    return {"simulated_decisions": sum(1 for d in decisions if em.is_simulated_decision(d)),
            "human_decisions": len(decisions), "simulated_soc_cells": cells,
            "note": "simulated decisions and SOC cells only exercise the technical workflow; they are not interview "
                    "data, not a researcher approval and not an evidence-based rating"}


def snapshot(run_dir, usage_by_task: dict | None = None, binding: dict | None = None) -> dict:
    usage_by_task = usage_by_task or {}
    with RunReader(run_dir) as r:
        latest = _latest_outputs(r)
        st = r.state()
        tasks = _tasks(r, usage_by_task)
        covered = [t for t in tasks if t.get("usage_total_tokens") is not None]
        snap = {
            "snapshot_schema": "smpf-pilot-run-snapshot-0.1",
            "binding": binding,
            "run": {"run_id": r.run_id, "case_id": r.case_id, "condition": r.condition, "status": r.status(),
                    "phase": r.phase(), "created_at": r.info.get("created_at"),
                    "failed_stage": st.get("failed_stage"), "error": st.get("error"),
                    "execution_failure": st.get("execution_failure"),
                    "versions": {k: r.info.get(k) for k in ("engine_version", "method_version", "schema_version",
                                                           "scoring_sha256")},
                    "input_hash": r.info.get("input_hash"), "config_sha256": sha256_obj(r.info.get("config") or {}),
                    "handbook_rules": (r.info.get("config") or {}).get("handbook_rules") or "v0.10",
                    "backend": r.info.get("backend"), "log_hash_chain_ok": r.log_verify()[0]},
            "models_and_prompts": _models_prompts(r),
            "stage_outputs_latest": latest,
            "delivered": _delivered(r, latest),
            "governance": _governance(r, latest),
            "development_labels": _development_labels(r),
            "errors": _errors(r),
            "timing": _timing(r),
            "tasks": tasks,
            "usage": {"tasks": len(tasks), "tasks_with_usage": len(covered),
                      "total_tokens_reported": sum(t["usage_total_tokens"] for t in covered) if covered else None,
                      "complete": bool(tasks) and len(covered) == len(tasks),
                      "cost_usd": None, "cost_note": COST_NOTE},
        }
    snap["metrics"] = run_metrics(run_dir)
    return snap


# ------------------------------------------------------------------ tables
def table_rows(snap: dict, ctx: dict) -> dict[str, list[dict]]:
    """Flat rows for the CSV tables; ctx holds the variant / replicate columns."""
    d = snap["delivered"]
    rows = {k: [] for k in ("runs", "ur", "dr", "relations", "importance", "soc", "rankings", "gates",
                            "human_decisions", "tasks", "errors")}
    run = snap["run"]
    m = snap["metrics"]
    tr = (m.get("evidence_traceability") or {})
    rows["runs"].append({**ctx, "run_id": run["run_id"], "condition": run["condition"], "status": run["status"],
                         "phase": run["phase"], "handbook_rules": run["handbook_rules"],
                         "engine_version": run["versions"]["engine_version"], "input_hash": run["input_hash"],
                         "config_sha256": run["config_sha256"], "UR": m["counts"]["UR"], "DR": m["counts"]["DR"],
                         "SOC": m["counts"]["SOC"], "ranked": m["counts"]["ranked"],
                         "wall_clock_ms": snap["timing"].get("wall_clock_ms"),
                         "backend_calls": m["resources"].get("backend_calls"),
                         "human_decisions": len(snap["governance"]["human_decisions"]),
                         "errors": len(snap["errors"]),
                         "tokens_reported": snap["usage"]["total_tokens_reported"],
                         "usage_complete": snap["usage"]["complete"],
                         "traceability_strict": ((tr.get("overall") or {}).get("strict") or {}).get("value")
                         if isinstance(tr, dict) else None})
    for n in d["needs"]:
        rows["ur"].append({**ctx, "basis": d["needs_basis"], "need_id": n.get("need_id"), "text": n.get("text"),
                           "experience_level": n.get("experience_level"), "design_category": n.get("design_category"),
                           "secondary_levels": _ids(n.get("secondary_levels")),
                           "secondary_categories": _ids(n.get("secondary_categories")), "status": n.get("status"),
                           "evidence_ids": _ids(n.get("evidence_ids"))})
    for x in d["requirements"]:
        rows["dr"].append({**ctx, "basis": d["requirements_basis"], "requirement_id": x.get("requirement_id"),
                           "requirement_text": x.get("requirement_text"), "linked_need_ids": _ids(x.get("linked_need_ids")),
                           "status": x.get("status"), "evidence_ids": _ids(x.get("evidence_ids"))})
        for rel in x.get("relations") or []:
            rows["relations"].append({**ctx, "basis": d["requirements_basis"], "requirement_id": x.get("requirement_id"),
                                      "need_id": rel.get("need_id"),
                                      "strength": "" if rel.get("strength") is None else rel.get("strength"),
                                      "strength_is_null": rel.get("strength") is None, "direction": rel.get("direction")})
    calc2 = (snap["stage_outputs_latest"].get("stage2/qfd_calc") or {}).get("payload") or {}
    for k in calc2.get("importance_used") or []:
        rows["importance"].append({**ctx, "need_id": k.get("need_id"), "k": k.get("score"),
                                   "provenance": k.get("provenance"), "source_or_protocol": k.get("source_or_protocol"),
                                   "review": k.get("review")})
    for nid in calc2.get("importance_missing") or []:
        rows["importance"].append({**ctx, "need_id": nid, "k": "", "provenance": "missing (never filled)",
                                   "source_or_protocol": "", "review": ""})
    for a in d["soc"]:
        rt = a.get("ratings") or {}
        rows["soc"].append({**ctx, "basis": d["soc_basis"], "requirement_id": a.get("requirement_id"),
                            **{dim: "" if rt.get(dim) is None else rt.get(dim) for dim in SOC_DIMS},
                            "status": a.get("status"), "evidence_ids": _ids(a.get("evidence_ids"))})
    pri = d["prioritization"] or {}
    h = calc2.get("h") or {}
    final = d["final_selection"] or {}
    pos = {rid: i for i, rid in enumerate(final.get("ordered_requirement_ids") or [], 1)}
    for x in pri.get("requirements") or []:
        rid = x.get("requirement_id")
        rows["rankings"].append({**ctx, "basis": d["prioritization_basis"], "requirement_id": rid, "h": h.get(rid),
                                 "Q": x.get("qfd_normalized"), "S": x.get("soc_weighted"),
                                 "M": x.get("step12_multiplicative_joint_strength"),
                                 "P": x.get("step13_weighted_additive_score"), "qfd_only_rank": x.get("qfd_only_rank"),
                                 "multiplicative_rank": x.get("multiplicative_rank"),
                                 "weighted_additive_rank": x.get("weighted_additive_rank"),
                                 "final_method": pri.get("final_method"), "final_position": pos.get(rid, "")})
    for g in snap["governance"]["gate_reports"]:
        rows["gates"].append({**ctx, **{k: g[k] for k in ("gate", "report_version", "attempt", "decision",
                                                          "checked_at", "issues", "open_issues")},
                              "issue_codes": ";".join(f"{c}:{n}" for c, n in g["issue_codes"].items())})
    for h_ in snap["governance"]["human_decisions"]:
        rows["human_decisions"].append({**ctx, **{k: h_.get(k) for k in ("request_id", "decision", "reviewer_role",
                                                                        "channel", "provenance", "decided_at",
                                                                        "rationale")}})
    for t in snap["tasks"]:
        # ENG-R3-COLLECT: the packet's own `replicate` is the engine-level id (always 1 inside one run) and used to
        # overwrite the pilot replicate from `ctx`, which merged every replicate of a variant onto rep 1. The pilot
        # replicate now stays in `replicate`; the packet's value is kept as `packet_replicate`.
        rows["tasks"].append({**ctx, **{k: t.get(k) for k in ("task_id", "agent_id", "task", "attempt",
                                                             "created_at", "answered_at", "packet_to_output_ms",
                                                             "prompt_version", "declared_model", "usage_total_tokens",
                                                             "usage_tool_uses", "usage_duration_ms",
                                                             "usage_model_declared", "usage_source")},
                              "packet_replicate": t.get("replicate")})
    for e in snap["errors"]:
        rows["errors"].append({**ctx, **e})
    return rows
