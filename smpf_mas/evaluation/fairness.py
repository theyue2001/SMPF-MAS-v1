"""Fair-comparison check (08/04, 06/02 '防止實驗洩漏').

Given run directories of ONE case declared as conditions A / B1 / B2, verify that
they share the same case input, the same frozen config, the same engine /
method / formula / schema / scoring versions, the same declared model and
prompt set, and that each run really has its declared condition semantics.

Result status:
  refused          - at least one check makes the comparison unfair; no metric
                     comparison should be reported
  fair_with_flags  - comparable, but with limitations that must be reported
  fair             - no refusal and no flag
Nothing here judges which condition performed better.
"""
from __future__ import annotations

import re
from pathlib import Path

from .. import CONDITIONS, ranking_policy
from ..util import sha256_obj
from .reader import RunReader

MAS_ONLY_EVENTS = ("gate_check", "gate_pass", "escalate_to_human", "human_decision", "gate_revalidation",
                   "return_to_domain_agent", "adjudication_requested")
# 0.10.1: the family may carry rule-set labels (v3+r0107+r0108, +csi01, +amd02); the last '+<hex>' is the text hash
PROMPT_RE = re.compile(r"^(?P<agent>[a-z_]+)/(?P<task>[a-z_]+)@(?P<family>v\d+(?:\+[0-9a-z]+)*)\+(?P<sha>[0-9a-f]{8,64})$")


def declared_model(model_version: str | None) -> str | None:
    """Model identity as declared by the backend, without per-agent / per-file parts.
    claude-code:<subagent>:<declared> -> claude-code:<declared>; file:<prov>:<digest> -> file:<prov>."""
    if not model_version or model_version.startswith("deterministic:") or model_version == "n/a":
        return None
    parts = model_version.split(":")
    if parts[0] == "claude-code" and len(parts) >= 3:
        return f"claude-code:{parts[2]}"
    if parts[0] == "file" and len(parts) >= 2:
        return f"file:{parts[1]}"
    return model_version


def prompt_family(prompt_version: str | None) -> str | None:
    if not prompt_version or prompt_version.startswith("n/a"):
        return None
    m = PROMPT_RE.match(prompt_version)
    return m.group("family") if m else prompt_version


def normalized_backend(r: RunReader) -> dict:
    spec = dict(r.info.get("backend") or {})
    if spec.get("type") == "claude_code":
        td = spec.get("tasks_dir")
        inside = bool(td) and str(td).replace("\\", "/").startswith(str(r.run_dir).replace("\\", "/"))
        if td and not inside:  # 0.10.1: a symlinked prefix (macOS /var -> /private/var) is the same folder
            try:
                Path(td).resolve().relative_to(Path(r.run_dir).resolve())
                inside = True
            except (ValueError, OSError):
                pass
        spec["tasks_dir"] = "<run_dir>/agent_tasks" if inside or not td else td
    return spec


def _engine_versions_seen(obj, found: set) -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == "engine_version" and isinstance(v, str):
                found.add(v)
            else:
                _engine_versions_seen(v, found)
    elif isinstance(obj, list):
        for v in obj:
            _engine_versions_seen(v, found)


def run_profile(r: RunReader) -> dict:
    """Everything the fairness and ablation checks compare, read once."""
    created = next((e for e in r.events("run_created")), None)
    calls = r.events("backend_call")
    models = sorted({m for m in (declared_model(e.get("model_version")) for e in calls) if m})
    prompts = sorted({(e.get("agent_id"), (e.get("details") or {}).get("task"), e.get("prompt_version"))
                      for e in calls if e.get("prompt_version")}, key=lambda t: tuple(str(x) for x in t))
    seen: set = set()
    for e in r.log():
        _engine_versions_seen(e.get("details"), seen)
    pri = r.get("stage4/prioritization")
    decision = r.get("human/method_decision")
    weights = {k: (r.get(f"human/weights/{k}") or {}) for k in ("soc", "integration")}
    log_ok, log_problems = r.log_verify()
    return {
        "run_id": r.run_id, "run_dir": str(r.run_dir), "case_id": r.case_id, "condition": r.condition,
        "status": r.status(), "phase": r.phase(), "case_type": r.case_type(),
        "input_hash": r.info.get("input_hash"),
        "meta_input_hash": (r.get("input/case_meta") or {}).get("input_hash"),
        "config": r.info.get("config") or {},
        "config_hash": sha256_obj(r.info.get("config") or {}),
        "logged_config_hash": ((created or {}).get("details") or {}).get("config_hash"),
        "logged_retrieval_enabled": ((created or {}).get("details") or {}).get("supplementary_retrieval_enabled"),
        "versions": {k: r.info.get(k) for k in ("engine_version", "method_version", "schema_version",
                                               "scoring_sha256")},
        "formula_version": (pri or {}).get("formula_version"),
        "engine_versions_in_log": sorted(seen),
        "backend": normalized_backend(r),
        "declared_models": models,
        "prompts": prompts,
        "prompt_families": sorted({f for f in (prompt_family(p[2]) for p in prompts) if f}),
        "baseline_state": r.is_baseline,
        "has_workflow_state": r.get("workflow/state") is not None,
        "agent_ids": sorted({e.get("agent_id") for e in r.events("agent_run", "backend_call") if e.get("agent_id")}),
        "mas_event_counts": {t: len(r.events(t)) for t in MAS_ONLY_EVENTS},
        "binding": r.binding(),
        "log_run_ids": sorted({(e.get("run_id"), e.get("condition_id"), e.get("case_id")) for e in r.log()}),
        "log_ok": log_ok, "log_problems": log_problems[:10],
        "method_decision": None if decision is None else
        {k: decision.get(k) for k in ("decision_id", "decision_version", "method", "soc_weights",
                                      "integration_weights", "preregistered")},
        "weights": {k: {"weights": w.get("weights"), "decision_id": w.get("decision_id"),
                        "provenance": w.get("provenance")} if w else None for k, w in weights.items()},
        "human_importance_entries": len(r.get("human/importance") or []),
        # 0.5.0 (RD-G2IMP-20261113): where each k_i that entered QFD came from (user rating / AI candidate / human)
        "importance_k_provenance": _k_provenance(r.get("stage2/qfd_calc")),
        # fix branch: SOC cells of condition A filled by the engine in a DEVELOPMENT pilot sandbox (labelled SIMULATED)
        "simulated_soc_fill_cells": len(((r.get("stage3/soc_calc") or {}).get("simulated_soc_fill") or {}).get("cells") or []),
        "reviewer_roles": sorted({e.get("reviewer_role") for e in r.events("human_decision", "preregistered_human_record")
                                  if e.get("reviewer_role")}),
    }


def _k_provenance(calc_out) -> dict:
    out: dict = {}
    for rec in (calc_out or {}).get("importance_used") or []:
        out[rec.get("provenance")] = out.get(rec.get("provenance"), 0) + 1
    return dict(sorted(out.items(), key=lambda kv: str(kv[0])))


class _Checks:
    def __init__(self):
        self.items = []

    def add(self, cid, status, detail, values=None):
        self.items.append({"id": cid, "status": status, "detail": detail, "values": values})

    def by(self, status):
        return [f"{c['id']}: {c['detail']}" for c in self.items if c["status"] == status]


def _same(profiles: dict, fn) -> tuple[bool, dict]:
    vals = {c: fn(p) for c, p in profiles.items()}
    return len({sha256_obj(v) for v in vals.values()}) == 1, vals


def _condition_semantics(cond: str, p: dict, checks: _Checks) -> None:
    cid = f"condition_semantics_{cond}"
    problems = []
    if p["condition"] != cond:
        problems.append(f"declared as {cond} but run.json says {p['condition']}")
    if cond == "A":
        if not p["baseline_state"]:
            problems.append("no baseline_state.json (not a single-LLM baseline run)")
        extra = [a for a in p["agent_ids"] if a != "single_llm"]
        if extra:
            problems.append(f"agents other than single_llm acted: {extra}")
        mas = {t: n for t, n in p["mas_event_counts"].items() if n}
        if mas:
            problems.append(f"MAS-only governance events present in A: {mas}")
    else:
        if p["baseline_state"] or not p["has_workflow_state"]:
            problems.append("not a full MAS run (baseline_state.json present or workflow/state missing)")
        want = cond != "B2"
        if p["logged_retrieval_enabled"] is not want:
            problems.append(f"supplementary_retrieval_enabled logged as {p['logged_retrieval_enabled']}, "
                            f"expected {want} for {cond}")
        if "single_llm" in p["agent_ids"]:
            problems.append("single_llm acted inside a MAS run")
    if problems:
        checks.add(cid, "refuse", "; ".join(problems), {"run_id": p["run_id"]})
    else:
        checks.add(cid, "pass", f"{cond} = {CONDITIONS.get(cond)}", {"run_id": p["run_id"]})


def _task_families(p: dict) -> dict:
    out = {}
    for _agent, task, pv in p["prompts"]:
        fam = prompt_family(pv)
        if fam:
            out.setdefault(task, set()).add(fam)
    return out


def _prompt_checks(profiles: dict, checks: _Checks) -> None:
    # 0.10.1: compared per task over the tasks every run performed. MAS-only tasks (semantic QC, targeted revisions)
    # exist in B by design (08/04) and are listed, not compared; before 0.10.1 they made A vs B a refusal.
    fams = {c: _task_families(p) for c, p in profiles.items()}
    common = set.intersection(*(set(f) for f in fams.values())) if fams else set()
    vals = {c: {t: sorted(f[t]) for t in sorted(common)} for c, f in fams.items()}
    ok = len({sha256_obj(v) for v in vals.values()}) == 1
    checks.add("prompt_set", "pass" if ok else "refuse",
               "same prompt set version for every task the runs share" if ok
               else "runs used different prompt set versions for the same task", vals)
    only = {c: sorted(set(f) - common) for c, f in fams.items() if set(f) - common}
    if only:
        checks.add("prompt_tasks_condition_specific", "info", "tasks performed only in some runs (MAS-only semantic QC "
                   "or targeted revisions, or a run that stopped earlier); their prompts are not compared", only)
    if "B1" in profiles and "B2" in profiles:
        def per_task(p):
            out = {}
            for agent, task, pv in p["prompts"]:
                out.setdefault(f"{agent}/{task}", set()).add(pv)
            return out
        a, b = per_task(profiles["B1"]), per_task(profiles["B2"])
        diff = {k: {"B1": sorted(a[k]), "B2": sorted(b[k])} for k in set(a) & set(b) if a[k] != b[k]}
        checks.add("prompt_identity_B1_B2", "refuse" if diff else "pass",
                   "B1 and B2 used different prompt texts for the same agent task" if diff
                   else "B1 and B2 used identical prompt versions for every shared agent task", diff or None)
    # A's prompts differ from the MAS role prompts by design (no role specification); detect drift
    # of the shared prompt files by recomposing the current prompt for every recorded version.
    try:
        from ..agents.backends import compose_prompt
    except Exception:  # pragma: no cover - defensive
        compose_prompt = None
    drift = {}
    for cond, p in profiles.items():
        for agent, task, pv in p["prompts"]:
            m = PROMPT_RE.match(pv or "")
            if not m or compose_prompt is None:
                continue
            try:  # 0.10.1: recomposed with the run's own rule set (v0.10.7 / v0.10.8 / CSI packets)
                from ..csi import packet_rules
                current = compose_prompt(agent, task, packet_rules(p["config"]))[1]
            except Exception as exc:  # unknown agent/task in this engine version
                current = f"unavailable: {exc}"
            if current != pv:
                drift.setdefault(cond, []).append({"agent_task": f"{agent}/{task}", "recorded": pv, "current": current})
    if drift:
        checks.add("prompt_drift", "flag", "recorded prompt versions differ from the prompt files now on disk; "
                   "it cannot be confirmed that every condition used the same shared prompt text", drift)
    elif any(PROMPT_RE.match(pv or "") for p in profiles.values() for _, _, pv in p["prompts"]):
        checks.add("prompt_drift", "pass", "every recorded prompt version matches the current prompt files; "
                   "A uses the single-LLM prompt (no role specification) by design (08/04)")


def check_fairness(run_dirs: dict, formal: bool = False) -> dict:
    """run_dirs: {declared_condition: run_dir}, conditions among A / B1 / B2, at
    least two. formal=True turns an unfrozen config into a refusal."""
    unknown = set(run_dirs) - set(CONDITIONS)
    if unknown or len(run_dirs) < 2:
        raise ValueError(f"need at least two runs declared as {sorted(CONDITIONS)}; got {sorted(run_dirs)}")
    profiles = {}
    for cond, d in run_dirs.items():
        with RunReader(d) as r:
            profiles[cond] = run_profile(r)
    return fairness_from_profiles(profiles, formal)


def fairness_from_profiles(profiles: dict, formal: bool = False) -> dict:
    checks = _Checks()
    ids = [p["run_id"] for p in profiles.values()]
    dirs = [p["run_dir"] for p in profiles.values()]
    if len(set(ids)) != len(ids) or len(set(dirs)) != len(dirs):
        checks.add("distinct_runs", "refuse", "the same run was given for more than one condition",
                   {c: p["run_id"] for c, p in profiles.items()})
    else:
        checks.add("distinct_runs", "pass", "one separate run per condition", {c: p["run_id"] for c, p in profiles.items()})
    for cond, p in profiles.items():
        _condition_semantics(cond, p, checks)
        iso = []
        if p["binding"] != [p["case_id"], p["condition"], p["run_id"]]:
            iso.append(f"memory bound to {p['binding']}")
        if p["log_run_ids"] != [(p["run_id"], p["condition"], p["case_id"])]:
            iso.append(f"log holds records of {p['log_run_ids']}")
        if not p["log_ok"]:
            iso.append(f"execution log hash chain broken: {p['log_problems']}")
        if p["logged_config_hash"] != p["config_hash"]:
            iso.append("run.json config does not match the config hash logged at run creation")
        if p["meta_input_hash"] not in (None, p["input_hash"]):
            iso.append("run.json input_hash differs from the input stored in memory")
        checks.add(f"integrity_{cond}", "refuse" if iso else "pass",
                   "; ".join(iso) if iso else "memory binding, log isolation, hash chain and config hash consistent",
                   {"run_id": p["run_id"]})
    for cid, fn, what in (
            ("same_case", lambda p: p["case_id"], "case_id"),
            ("same_input_hash", lambda p: p["input_hash"], "case input hash"),
            ("same_config", lambda p: p["config_hash"], "config hash"),
            ("same_frozen_flag", lambda p: bool(p["config"].get("frozen")), "frozen flag"),
            ("same_versions", lambda p: p["versions"], "engine / method / schema / scoring versions"),
            ("same_backend", lambda p: p["backend"], "backend specification"),
            ("same_declared_model", lambda p: p["declared_models"], "declared model")):
        ok, vals = _same(profiles, fn)
        checks.add(cid, "pass" if ok else "refuse", f"identical {what}" if ok else f"{what} differs between runs", vals)
    fv = {c: p["formula_version"] for c, p in profiles.items() if p["formula_version"]}
    if len(set(fv.values())) > 1:
        checks.add("same_formula_version", "refuse", "formula version differs between runs", fv)
    else:
        checks.add("same_formula_version", "pass" if fv else "info",
                   "identical formula version" if fv else "no run reached Stage 4 (formula version not recorded)", fv)
    multi = {c: p["engine_versions_in_log"] for c, p in profiles.items() if len(p["engine_versions_in_log"]) > 1}
    if multi:
        checks.add("engine_version_within_run", "flag", "a run was resumed under more than one engine version", multi)
    _prompt_checks(profiles, checks)
    # pre-registered human settings (08/04: weights and final-method decision identical in both conditions)
    ok, vals = _same(profiles, lambda p: {k: (w or {}).get("weights") for k, w in p["weights"].items()})
    checks.add("same_weights", "pass" if ok else "refuse",
               "identical SOC and alpha/beta weights" if ok else "SOC or alpha/beta weights differ between runs", vals)
    ok, vals = _same(profiles, lambda p: p["method_decision"])
    if not ok:
        checks.add("same_method_decision", "refuse", "the final-method decision differs between runs (or exists in "
                   "only some runs); it must be fixed before the experiment (08/04)", vals)
    elif all(v is None for v in vals.values()):
        checks.add("same_method_decision", "flag", "no run holds a final-method decision; final orders are not "
                   "comparable, only the three computed rankings", None)
    else:
        checks.add("same_method_decision", "pass", "identical final-method decision", vals)
    # engine 0.11.1 (RD-RANKING-STAGE-20261122): M is the primary and final ranking under handbook v0.10.7+ / formal
    # evaluation, the same approved method for every condition; P is supplementary and QFD-only a comparison
    pol = {c: (ranking_policy.applies(p.get("config")), (p["method_decision"] or {}).get("method"))
           for c, p in profiles.items()}
    bad = {c: m for c, (on, m) in pol.items() if on and m not in (None, ranking_policy.PRIMARY)}
    if bad:
        checks.add("primary_ranking_method", "refuse", "a run holds a final-method decision other than the primary "
                   "multiplicative M (RD-RANKING-STAGE-20261122)", bad)
    elif len({on for on, _ in pol.values()}) > 1:
        checks.add("primary_ranking_method", "refuse", "the ranking policy applies to some runs only (M primary under "
                   "handbook v0.10.7+/formal evaluation, not under an earlier rule set); the conditions are not "
                   "comparable", {c: on for c, (on, _) in pol.items()})
    elif any(on for on, _ in pol.values()):
        checks.add("primary_ranking_method", "pass", "multiplicative M is the primary and final ranking for every "
                   "condition; P is the supplementary sensitivity analysis and QFD-only the comparison "
                   "(RD-RANKING-STAGE-20261122)", {c: m for c, (_, m) in pol.items()})
    else:
        checks.add("primary_ranking_method", "flag", "an earlier rule set: the primary ranking is the design team's "
                   "recorded choice, not enforced as M (RD-RANKING-STAGE-20261122 applies from handbook v0.10.7)", None)
    prov = {c: {k: (w or {}).get("provenance") for k, w in p["weights"].items()} for c, p in profiles.items()}
    if len({sha256_obj(v) for v in prov.values()}) > 1:
        checks.add("weights_provenance", "flag", "weights carry different provenance (e.g. entered in-run at a "
                   "gate vs pre-registered)", prov)
    kin = {c: p["human_importance_entries"] for c, p in profiles.items()}
    if any(kin.values()):
        checks.add("in_run_importance", "flag", "importance ratings (k_i) were added by a human during a MAS run; "
                   "condition A has no such channel (OD-13)", kin)
    kprov = {c: p.get("importance_k_provenance") or {} for c, p in profiles.items()}
    if len({sha256_obj(v) for v in kprov.values()}) > 1:
        checks.add("importance_k_sources", "flag", "the k_i that entered QFD come from different sources across "
                   "conditions (e.g. AI candidates accepted by a person in B vs used unreviewed in A, or user "
                   "ratings in only some runs); the comparison is not like-for-like on importance", kprov)
    simsoc = {c: p.get("simulated_soc_fill_cells", 0) for c, p in profiles.items()}
    if any(simsoc.values()):
        checks.add("simulated_soc_in_A", "flag", "some SOC cells are SIMULATED fills (seeded generator, RD-V0109-20261122) "
                   "that the engine entered for the cells the condition-A evaluator abstained on, in a DEVELOPMENT pilot "
                   "sandbox; not evidence, not a person's rating and not what condition A produces on its own", simsoc)
    if any(k == "random_simulated_fill" for v in kprov.values() for k in v):
        checks.add("simulated_random_importance_in_A", "flag", "some k_i are SIMULATED seeded random draws (uniform integer "
                   "1-5, explicit seed) entered by the engine in a DEVELOPMENT pilot sandbox of condition A for URs that had "
                   "no usable AI candidate; carries no evidence, is not an AI estimate or a person's rating, and is not "
                   "what condition A produces on its own (OD-12)", kprov)
    if any(k == "ai_candidate_simulated_fill" for v in kprov.values() for k in v):
        checks.add("simulated_importance_in_A", "flag", "some k_i are SIMULATED fills (the agent's own AI candidate "
                   "score taken unchanged) entered by the engine in a DEVELOPMENT pilot sandbox of condition A; not a "
                   "person's rating and not what condition A produces on its own (OD-12)", kprov)
    if any(k and str(k).startswith("ai_candidate") for v in kprov.values() for k in v):
        checks.add("ai_importance_unvalidated", "flag", "some k_i are AI candidates from an unratified rubric; "
                   "their validity against real research data has not been tested (RD-G2IMP-20261113)", kprov)
    # limitations that do not make the comparison unfair but must be reported
    frozen = {c: bool(p["config"].get("frozen")) for c, p in profiles.items()}
    if not all(frozen.values()):
        checks.add("config_frozen", "refuse" if formal else "flag",
                   "config is not frozen: engineering / pilot comparison only, not a formal evaluation (08/03)", frozen)
    else:
        checks.add("config_frozen", "pass", "config frozen", frozen)
    models = sorted({m for p in profiles.values() for m in p["declared_models"]})
    if any(m.startswith("file:") for m in models):
        checks.add("model_identity", "flag", "outputs come from a file backend (fixtures or human-authored files), "
                   "not from an LLM", models)
    elif any(m.endswith(":inherit") for m in models):  # 0.14.0 (R3 B2, C05): refused in a formal evaluation
        checks.add("model_identity", "refuse" if formal else "flag", "only the declared subagent model ('inherit') "
                   "is recorded (C05: inherit is not a verified model); Claude Code "
                   "does not report the exact model version (OD-9)", models)
    elif not models:
        checks.add("model_identity", "refuse" if formal else "flag", "no backend call recorded; model identity "
                   "unknown", None)
    synth = {c: p["case_type"] for c, p in profiles.items() if p["case_type"] == "synthetic"}
    roles = sorted({x for p in profiles.values() for x in p["reviewer_roles"]})
    if synth or "synthetic_test_reviewer" in roles:
        checks.add("synthetic_data", "flag", "synthetic case and/or synthetic test reviewer decisions: engineering "
                   "test only, not research evidence", {"case_types": synth, "reviewer_roles": roles})
    declared = {c: (p.get("config") or {}).get("evidence_provenance") for c, p in profiles.items()}
    if any(v in ("simulated_interview_evidence", "synthetic_engineering_case") for v in declared.values()):
        checks.add("simulated_evidence", "flag", "the researcher declares the case evidence simulated / synthetic: a "
                   "development or engineering result, not authentic research data (engine 0.11.2)", declared)
    status = {c: (p["status"], p["phase"]) for c, p in profiles.items()}
    unfinished = {c: s for c, s in status.items() if s[0] != "completed"}
    if unfinished:
        checks.add("runs_completed", "flag", "not every run is completed; metrics describe partial runs and the "
                   "completion status itself is an outcome (08/03)", unfinished)
    else:
        checks.add("runs_completed", "pass", "every run completed", status)
    refusals, flags = checks.by("refuse"), checks.by("flag")
    return {"check": "fair_comparison", "status": "refused" if refusals else ("fair_with_flags" if flags else "fair"),
            "formal": formal,
            "case_id": next(iter(profiles.values()))["case_id"] if len({p["case_id"] for p in profiles.values()}) == 1
            else None,
            "runs": {c: {k: p[k] for k in ("run_id", "run_dir", "case_id", "status", "phase")} for c, p in profiles.items()},
            "checks": checks.items, "refusals": refusals, "flags": flags,
            "note": "Checks comparability only. It does not judge which condition is better."}
