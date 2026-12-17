"""GOV-05 (engine 0.45.0): controlled cross-stage localized rollback with dependency-aware revalidation.

Opt-in and additive: nothing here runs for a run that never invokes `rollback-plan` / `rollback-branch` /
`rollback-apply`. It changes no formula, scale, weight, gate budget (6 / 6 / 2 / 0), per-issue limit or agent role.

What it does
  1. PLAN (read-only, `plan`): from the stored outputs only (ids, hashes, numbers; never free text) it
       * places the ORIGIN stage of each unresolved issue (`origin_of`): a stage-2 issue on `DRx|URy` whose UR carries an
         upstream concern (a carried / open G1 report issue, a carried item of the run state, a finding of the last G1
         semantic QC) originates in stage 1; a G1 issue on a UR or an evidence item originates in stage 1; an issue on the
         context analysis (or a conflict reported by the context analyst) originates in the context analysis;
       * returns ONLY the affected items: the named URs, the DRs that serve them (linked / primary need or a positive
         relation), their relation cells and UR columns, the roof / conflict pairs of those DRs, the URs' coverage
         entries, the mandatory tags and recorded assumptions bound to those DRs;
       * fixes the hashes of everything else (`preserved`), per item and per stage, with the SAME item hashes the R04
         revision scope uses (`r3_lifecycle.item_records`), so a later revision can be checked against them;
       * lists the downstream outputs that need revalidation (approvals G1..G4 that stand, importance records bound to a
         changed UR's item hash, SOC / prioritisation outputs) and the QFD rows that can move, recomputed with the
         pinned formulas (`recompute_qfd`; the unchanged case reproduces the engine's stored h / Q / ranks).
  2. BRANCH (`create_branch`): a verified copy of the run (the same fork discipline as the pilot sandbox: parent log
     verified, parent core files hashed before and after, parent lock held, control plane re-keyed) with a lineage record
     `recovery_branch.json` and a `recovery_branch_created` event appended to the COPY's hash chain. The original run is
     never written.
  3. APPLY (`apply_rollback`, on the branch only, researcher only): records the decision (`human/rollback`, append-only),
     appends 'superseded' markers to the approvals from the origin gate on (the existing `supersede_approvals`), withdraws
     the stale open request, and sets the run state so the normal workflow re-runs only the affected items:
       stage-1 origin: phase stage1, R04 scope = the affected URs (the other URs are locked by hash), only the need
       structurer (or the context analyst for a context origin);
       when G1 passes again `on_gate_passed` (called from the workflow) derives the stage-2 scope from the URs whose
       item hash actually changed (their DRs, pairs and coverage entries) - or sends the run straight back to a G2
       re-check when no UR changed; when G2 passes again the rollback is closed.
     Step 5 importance: ratings are bound to the item hash of the UR text (`consensus.state`), so an unchanged UR keeps
     its confirmed rating and only a UR whose text changed has no rating for its current text (a new pending item).
  4. BUDGET: a rollback round is not free and never resets a gate budget. It is counted against a separate recovery
     allowance (`recovery_rounds`) that is 0 until a named researcher records one in the rollback decision; apply is
     refused when the allowance is 0 or used up. Gate budgets, the per-issue limit and the run total are untouched (the
     G1 re-check after a rollback is a normal history entry and therefore also counts in the gate's own total).
"""
from __future__ import annotations

import json
import re
import shutil
import types
from pathlib import Path

from . import ENGINE_VERSION, dependency, itemhash, r3_lifecycle, scoring
from .execlog import ExecutionLog
from .util import now_iso, read_json, sha256_obj, write_json

ROLLBACK_KEY = "human/rollback"
BRANCH_FILE = "recovery_branch.json"
BRANCH_SCHEMA = "smpf-recovery-branch/1"
SCHEMA = "smpf-rollback-plan/1"
STAGES = ("context", "stage1", "stage2")
GATE_OF_STAGE = {"context": "G1", "stage1": "G1", "stage2": "G2"}
CONTEXT_SUBJECT = "stage1/context_analysis"
CONTEXT_CONFLICT = ("AGENT_REPORTED_CONFLICT", "context_analyst")
UPSTREAM_CODES_PREFIX = "SEMANTIC_QC_"
SKIP_ON_COPY = (".lock", ".run.lock", "exports", "export_checks", "__pycache__")
_UR = re.compile(r"\bUR\d+\b")
_DR = re.compile(r"\bDR\d+\b")
_EV = re.compile(r"\bE\d{3,}\b")


class RollbackError(ValueError):
    """A refusal (plan cannot be made, apply not allowed). The message names ids and counts, never run text."""


# ------------------------------------------------------------------------------------------------ reading
def _get(view, key, version=None):
    try:
        return view.get(key, version)
    except Exception:  # noqa: BLE001 - a key the view cannot read is absent
        return None


def _latest(view, key):
    try:
        return view.latest_version(key)
    except Exception:  # noqa: BLE001
        return None


def _ids(x) -> list:
    return [str(i) for i in (x or []) if i]


def _stage_envs(view) -> dict:
    """The outputs a rollback reasons about: the G1-approved needs (else the latest), the latest stage-2 output and the
    QFD calculation, each with its version."""
    g1 = _get(view, "approved/G1")
    if g1 and not g1.get("superseded") and g1.get("needs_ref"):
        n1v = g1["needs_ref"]["version"]
        approved = True
    else:
        n1v, approved = _latest(view, "stage1/needs"), False
    env1 = _get(view, "stage1/needs", n1v) or {}
    n2v = _latest(view, "stage2/requirements")
    env2 = _get(view, "stage2/requirements", n2v) or {}
    cv = _latest(view, "stage2/qfd_calc")
    calc2 = _get(view, "stage2/qfd_calc", cv) or {}
    return {"env1": env1, "n1v": n1v, "g1_approved": approved, "env2": env2, "n2v": n2v, "calc2": calc2, "cv": cv}


def issue_index(view) -> dict:
    """{issue_id: {issue_id, gate, code, subject, evidence_ids, resolution}} from the latest G1 / G2 reports and the
    human requests (ids and codes only)."""
    out = {}
    for gate in ("G1", "G2"):
        rep = _get(view, f"gate/{gate}/report") or {}
        for i in rep.get("issues") or []:
            out[i["issue_id"]] = {"issue_id": i["issue_id"], "gate": gate, "code": i.get("code"),
                                  "subject": i.get("subject"), "evidence_ids": _ids(i.get("evidence_ids")),
                                  "resolution": i.get("resolution")}
    for req in (_get(view, "human/requests") or {}).values():
        for i in req.get("issues") or []:
            out.setdefault(i["issue_id"], {"issue_id": i["issue_id"], "gate": req.get("gate_id"),
                                           "code": i.get("code"), "subject": i.get("subject"),
                                           "evidence_ids": _ids(i.get("evidence_ids")),
                                           "resolution": i.get("resolution", "open")})
    return out


def upstream_concerns(view) -> dict:
    """{UR: [{source, code, evidence_ids}]}: the concerns recorded against a UR at G1 that are not closed - an open or
    carried issue of the latest G1 report, a carried item of the run state, a finding of the latest G1 semantic QC."""
    out: dict = {}

    def add(ur, source, code, ev):
        if ur and _UR.fullmatch(str(ur)):
            out.setdefault(ur, []).append({"source": source, "code": code, "evidence_ids": sorted(set(_ids(ev)))})

    rep = _get(view, "gate/G1/report") or {}
    for i in rep.get("issues") or []:
        if i.get("resolution") in ("open", "carried_forward") and i.get("severity") != "info" \
                and str(i.get("code") or "").startswith((UPSTREAM_CODES_PREFIX, "NEED_")):
            add(str(i.get("subject")).split("|")[0], "g1_report_issue", i.get("code"), i.get("evidence_ids"))
    st = _get(view, "workflow/state") or {}
    for v in ((st.get("gov_carried") or {}).get("G1") or {}).values():
        add(str(v.get("subject")), "g1_carried_item", v.get("code"), [])
    qc = _get(view, "gate/G1/semantic_qc") or {}
    for f in qc.get("findings") or []:
        add(str(f.get("subject")).split("|")[0], "g1_semantic_qc_finding", f.get("code"), f.get("evidence_ids"))
    return out


# ------------------------------------------------------------------------------------------------ origin
def origin_of(issue: dict, concerns: dict, env1: dict | None = None) -> dict:
    """The stage an unresolved issue originates in (see the module docstring). Deterministic, from codes, subjects and
    evidence ids only. {'stage', 'urs', 'basis': [codes], 'shared_evidence': [ids]}."""
    subj, code = str(issue.get("subject") or ""), issue.get("code")
    ev = set(_ids(issue.get("evidence_ids")))
    if subj == CONTEXT_SUBJECT or (code, subj) == CONTEXT_CONFLICT:
        return {"stage": "context", "urs": [], "basis": ["context_analysis_issue"], "shared_evidence": []}
    gate = issue.get("gate")
    if "|" in subj and _UR.search(subj.split("|", 1)[1] or ""):
        ur = _UR.search(subj.split("|", 1)[1]).group(0)
        conc = concerns.get(ur) or []
        if conc:
            shared = sorted(ev & {e for c in conc for e in c["evidence_ids"]})
            return {"stage": "stage1", "urs": [ur], "basis": sorted({c["source"] for c in conc}),
                    "shared_evidence": shared}
        return {"stage": "stage2", "urs": [], "basis": ["no_upstream_concern_recorded"], "shared_evidence": []}
    if gate == "G1" or _UR.fullmatch(subj):
        urs = [subj] if _UR.fullmatch(subj) else []
        if not urs and _EV.fullmatch(subj) and env1:
            urs = sorted(n["need_id"] for n in env1.get("needs") or [] if subj in _ids(n.get("evidence_ids")))
        return {"stage": "stage1", "urs": urs, "basis": ["g1_issue"], "shared_evidence": sorted(ev)}
    return {"stage": "stage2", "urs": [], "basis": ["stage2_item"], "shared_evidence": []}


# ------------------------------------------------------------------------------------------------ dependency closure
def serving_drs(env2: dict, urs) -> dict:
    """{DR: {'linked', 'primary', 'positive', 'cells'}} for the DRs that serve any of `urs` (linked / primary need or a
    relation with strength > 0); `cells` = the (DR, UR) relation cells that exist for those URs."""
    urs = set(urs)
    det = {d.get("requirement_id"): d for d in env2.get("dr_details") or [] if isinstance(d, dict)}
    out = {}
    for r in env2.get("requirements") or []:
        rid = r.get("requirement_id")
        linked = sorted(urs & set(_ids(r.get("linked_need_ids"))))
        primary = sorted(urs & set(_ids((det.get(rid) or {}).get("primary_need_ids"))))
        rel = {x.get("need_id"): x.get("strength") for x in r.get("relations") or [] if isinstance(x, dict)}
        positive = sorted(u for u in urs if isinstance(rel.get(u), (int, float)) and not isinstance(rel.get(u), bool)
                          and rel[u] > 0)
        if linked or primary or positive:
            out[rid] = {"linked": linked, "primary": primary, "positive": positive,
                        "cells": sorted(u for u in urs if u in rel)}
    return out


def _tag_and_assumption_ids(env2: dict, drs) -> dict:
    drs = set(drs)
    tags = sorted({(t.get("requirement_id"), t.get("category")) for t in env2.get("mandatory_review_tags") or []
                   if t.get("requirement_id") in drs})
    asm = {}
    for d in env2.get("dr_details") or []:
        if isinstance(d, dict) and d.get("requirement_id") in drs:
            ids = [a.get("assumption_id") for a in (d.get("r3_assumptions") or []) if isinstance(a, dict)]
            asm[d["requirement_id"]] = sorted(i for i in ids if i)
    return {"mandatory_tags": [list(t) for t in tags], "assumption_ids": asm}


def recompute_qfd(calc2: dict, k_over: dict | None = None, rel_over: dict | None = None) -> dict:
    """h / Q / QFD-only ranks with the PINNED formulas (decimal-input variant, as the run uses). `calc2` = the stored
    stage2/qfd_calc; k_over {UR: k} and rel_over {(UR, DR): r} replace single inputs (an override of None removes a cell).
    Nothing is written."""
    active = list(calc2["active_requirement_ids"])
    k = {r["need_id"]: r["score"] for r in calc2["importance_used"]}
    k.update(k_over or {})
    rel = {(x["need_id"], x["requirement_id"]): x["strength"] for x in calc2["relations_used"]}
    for key, v in (rel_over or {}).items():
        if v is None:
            rel.pop(key, None)
        else:
            rel[key] = v
    h = scoring.decimal_inputs_calculator().qfd_importance(k, active, rel)
    q = scoring.minmax_qfd(h)
    return {"h": h, "q": q, "rank": scoring.qfd_only_ranks(q)}


def _close(a, b) -> bool:
    return abs(float(a) - float(b)) <= 1e-9 * max(1.0, abs(float(a)), abs(float(b)))


def qfd_diff(before: dict, after: dict) -> dict:
    """Rows whose h / Q / rank differ between two `recompute_qfd` results."""
    rows = sorted(set(before["h"]) | set(after["h"]))
    return {"h": [r for r in rows if not _close(before["h"][r], after["h"][r])],
            "q": [r for r in rows if not _close(before["q"][r], after["q"][r])],
            "rank": [r for r in rows if before["rank"][r] != after["rank"][r]]}


def qfd_reach(calc2: dict, affected_drs) -> dict:
    """Which QFD rows a change confined to `affected_drs` can reach: their own h; every Q when an anchor of the Min-Max
    normalisation (a DR at h_min or h_max) is among them."""
    h = calc2.get("h") or {}
    if not h:
        return {"h_rows": sorted(affected_drs), "anchor_drs": [], "q_reaches_all_rows": False}
    hmin, hmax = min(h.values()), max(h.values())
    anchors = sorted(d for d in h if _close(h[d], hmin) or _close(h[d], hmax))
    hit = sorted(set(anchors) & set(affected_drs))
    return {"h_rows": sorted(affected_drs), "anchor_drs": anchors, "anchors_affected": hit,
            "q_reaches_all_rows": bool(hit)}


def rating_status(view, env1: dict, urs) -> dict:
    """Step 5 rating state per UR: bound to the item hash of its CURRENT text (consensus.state). `kept` = a confirmed
    rating exists for the current text (it stays valid); `missing` = none (a new rating is asked)."""
    from . import consensus
    needs = [n for n in env1.get("needs") or [] if isinstance(n, dict)]
    st = consensus.state(view, 5, consensus.step_items(5, needs))
    miss = set(st["missing"])
    return {"item_hash": {n["need_id"]: itemhash.item_hash(n.get("text") or "") for n in needs
                          if n["need_id"] in set(urs)},
            "rating_kept_for_current_text": sorted(n["need_id"] for n in needs
                                                    if n["need_id"] in set(urs) and n["need_id"] not in miss),
            "no_rating_for_current_text": sorted(u for u in urs if u in miss)}


def plan(view, urs=None, issue_ids=None, origin=None) -> dict:
    """The rollback plan (read-only). `urs` / `issue_ids` name what is rolled back; `origin` overrides the stage
    ('stage1' / 'context') when a person decides it. Raises RollbackError when nothing localisable is named."""
    e = _stage_envs(view)
    env1, env2, calc2 = e["env1"], e["env2"], e["calc2"]
    if not env1.get("needs"):
        raise RollbackError("no stage-1 output to roll back")
    index = issue_index(view)
    concerns = upstream_concerns(view)
    unknown = sorted(set(issue_ids or []) - set(index))
    if unknown:
        raise RollbackError(f"issue ids not found in the G1 / G2 reports or requests: {unknown}")
    origins = {i: origin_of(index[i], concerns, env1) for i in sorted(issue_ids or [])}
    named_urs = set(urs or [])
    stage_set = set()
    for o in origins.values():
        stage_set.add(o["stage"])
        named_urs |= set(o["urs"]) if o["stage"] in ("stage1", "context") else set()
    if origin:
        if origin not in STAGES:
            raise RollbackError(f"origin must be one of {STAGES}")
        stage_set = {origin}
    elif urs:
        stage_set.add("stage1")
    if stage_set - {"stage2"}:
        stage_set.discard("stage2")  # stage-2 issues next to a stage-1 origin stay stage-2 decisions
    if not stage_set:
        raise RollbackError("name --urs or --issues")
    if stage_set == {"stage2"}:
        raise RollbackError("every named issue originates in stage 2: no rollback is needed, it is a stage-2 decision")
    known = {n["need_id"] for n in env1["needs"]}
    bad = sorted(named_urs - known)
    if bad:
        raise RollbackError(f"URs not in the stage-1 output: {bad}")
    origin_stage = "context" if "context" in stage_set else "stage1"
    affected_urs = sorted(named_urs)
    serving = serving_drs(env2, affected_urs)
    affected_drs = sorted(serving)
    rec1, rec2 = r3_lifecycle.item_records("stage1", env1), r3_lifecycle.item_records("stage2", env2)
    pairs = sorted(k for k in rec2 if k.startswith(r3_lifecycle.PAIR) and r3_lifecycle.pair_sides(k) & set(affected_drs))
    cov = sorted(f"COV:{u}" for u in affected_urs if f"COV:{u}" in rec2)
    affected2 = set(affected_drs) | set(pairs) | set(cov)
    preserved1 = {k: v for k, v in rec1.items() if k not in set(affected_urs)}
    preserved2 = {k: v for k, v in rec2.items() if k not in affected2}
    sole = sorted(d for d, s in serving.items()
                  if set(s["positive"]) >= {x for x in _positive_needs(env2, d)} and s["positive"])
    drs_all = sorted(r["requirement_id"] for r in env2.get("requirements") or [])
    gates = dependency.gate_validity(view)
    live = [g["gate"] for g in gates if g["approved_ref"] and g["state"] != "superseded"]
    from_gate = GATE_OF_STAGE[origin_stage]
    order = dependency.GATES
    to_supersede = [g for g in live if order.index(g) >= order.index(from_gate)]
    keys_present = {k: _latest(view, k) for k in ("stage3/soc", "stage3/soc_calc", "stage4/prioritization")
                    if _latest(view, k)}
    importance = {u: {"score": r.get("score"), "item_hash": r.get("item_hash")}
                  for r in calc2.get("importance_used") or [] for u in [r.get("need_id")] if u in set(affected_urs)}
    qfd_before = recompute_qfd(calc2) if calc2.get("importance_used") else None
    consistent = bool(qfd_before) and all(_close(qfd_before["h"][d], calc2["h"][d]) and _close(qfd_before["q"][d], calc2["q"][d])
                                          for d in calc2.get("h") or {})
    st = _get(view, "workflow/state") or {}
    doc = {
        "schema": SCHEMA, "engine_version": ENGINE_VERSION,
        "request": {"urs": sorted(urs or []), "issue_ids": sorted(issue_ids or []), "origin": origin},
        "inputs": {"stage1_needs": {"version": e["n1v"], "g1_approved": e["g1_approved"]},
                   "stage2_requirements": {"version": e["n2v"]},
                   "stage2_qfd_calc": {"version": e["cv"], "requirements_ref": calc2.get("requirements_ref")}},
        "issues": {i: {"gate": index[i]["gate"], "code": index[i]["code"], "subject": index[i]["subject"],
                       "evidence_ids": index[i]["evidence_ids"], "origin": origins[i]} for i in sorted(origins)},
        "origin_stage": origin_stage,
        "affected": {"urs": affected_urs, "drs": affected_drs, "sole_upstream_drs": sole, "pairs": pairs,
                     "coverage_items": cov, "relation_columns": affected_urs,
                     "relation_cells": {d: serving[d]["cells"] for d in affected_drs},
                     **_tag_and_assumption_ids(env2, affected_drs)},
        "preserved": {"urs": sorted(preserved1), "drs": sorted(d for d in drs_all if d not in set(affected_drs)),
                      "item_hashes": {"stage1": preserved1, "stage2": preserved2},
                      "content_sha": {"stage1": r3_lifecycle.content_sha(env1), "stage2": r3_lifecycle.content_sha(env2)}},
        "affected_base_hashes": {"stage1": {u: rec1[u] for u in affected_urs if u in rec1},
                                 "stage2": {k: rec2[k] for k in sorted(affected2) if k in rec2}},
        "downstream": {"approvals_to_supersede": to_supersede,
                       "approval_states": {g["gate"]: g["state"] for g in gates},
                       "outputs_present": keys_present,
                       "importance_bound_to_item_hash": importance,
                       "ratings": rating_status(view, env1, affected_urs),
                       "soc_note": "SOC ratings are bound to the item hash of each DR's text: a DR whose text is unchanged "
                                   "keeps its rating; a revised DR is asked again (consensus Step 10)"},
        "qfd": {"recompute_matches_engine_calc": consistent, "reach": qfd_reach(calc2, affected_drs),
                "before": {"h": calc2.get("h"), "q": calc2.get("q"), "rank": calc2.get("qfd_only_rank")}},
        "budget": {"gate_attempts": st.get("gate_attempts"), "domain_retries": st.get("domain_retries"),
                   "gov_recovery": st.get("gov_recovery")},
        "parent": _log_head(view),
    }
    doc["plan_sha256"] = sha256_obj({k: v for k, v in doc.items() if k != "parent"})
    return doc


def _positive_needs(env2: dict, rid: str) -> set:
    for r in env2.get("requirements") or []:
        if r.get("requirement_id") == rid:
            return {x["need_id"] for x in r.get("relations") or [] if isinstance(x, dict)
                    and isinstance(x.get("strength"), (int, float)) and not isinstance(x.get("strength"), bool)
                    and x["strength"] > 0}
    return set()


def _log_head(view) -> dict:
    d = getattr(view, "run_dir", None)
    if d is None:
        return {}
    p = Path(d) / "execution_log.jsonl"
    if not p.exists():
        return {}
    last = None
    n = 0
    for line in p.read_text(encoding="utf-8").splitlines():
        if line.strip():
            last, n = line, n + 1
    rec = json.loads(last) if last else {}
    return {"log_seq": rec.get("seq"), "log_head_hash": rec.get("hash")}


# ------------------------------------------------------------------------------------------------ verification
def verify_preserved(plan_doc: dict, view) -> dict:
    """After a revision: are the preserved items still byte-identical (same item hashes) in the CURRENT outputs?
    Returns {'ok', 'changed': {stage: [ids]}, 'missing': {stage: [ids]}}."""
    e = _stage_envs(view)
    now = {"stage1": r3_lifecycle.item_records("stage1", e["env1"]),
           "stage2": r3_lifecycle.item_records("stage2", e["env2"])}
    changed, missing = {}, {}
    for stage, hashes in plan_doc["preserved"]["item_hashes"].items():
        missing[stage] = sorted(k for k in hashes if k not in now[stage])
        changed[stage] = sorted(k for k, v in hashes.items() if k in now[stage] and now[stage][k] != v)
    return {"ok": not any(changed.values()) and not any(missing.values()), "changed": changed, "missing": missing}


# ------------------------------------------------------------------------------------------------ branch
def _check_reviewer(reviewer_id: str, reviewer_role: str, rationale: str) -> None:
    from . import evaluation_mode
    if not (reviewer_id or "").strip() or not (reviewer_role or "").strip() or not (rationale or "").strip():
        raise RollbackError("--reviewer-id, --reviewer-role and --rationale are required (a rollback is a person's decision)")
    if reviewer_id.lower().startswith("claude") or reviewer_role.lower().startswith("claude"):
        raise RollbackError("the drafting assistant cannot decide a rollback")
    if evaluation_mode.is_simulated_decision({"reviewer_role": reviewer_role}):
        raise RollbackError("a simulated reviewer cannot authorise a rollback or a recovery budget; a named researcher does")
    if reviewer_role != "researcher":
        raise RollbackError("only the role 'researcher' authorises a rollback and its recovery budget")


def branch_dir_for(parent: Path, suffix: str) -> Path:
    if not re.fullmatch(r"RCV-\d{8}-\d{2}", suffix or ""):
        raise RollbackError("--suffix must look like RCV-20261217-01")
    return parent.parent / f"{parent.name}__{suffix}"


def is_branch(run_dir) -> dict | None:
    p = Path(run_dir) / BRANCH_FILE
    return read_json(p) if p.exists() else None


ADOPTABLE_KEYS = {"config_id", "description", "r3_b1_general_routing"}


def adopt_config_check(old: dict, new: dict) -> dict:
    """The only config change a recovery branch may adopt: the governance routing rule moves to B1-GEN8 (a higher level),
    and the label / description change. Every other key (budgets, caps, rules, formulas, ratings) must be identical."""
    from . import r3_b1_general
    keys = sorted(k for k in set(old) | set(new) if old.get(k) != new.get(k))
    extra = [k for k in keys if k not in ADOPTABLE_KEYS]
    if extra:
        raise RollbackError(f"the new config differs from the run's config in {extra}; only {sorted(ADOPTABLE_KEYS)} may change")
    if new.get("r3_b1_general_routing") != r3_b1_general.RULE_ID_8:
        raise RollbackError("the adopted config must set r3_b1_general_routing to B1-GEN8")
    if r3_b1_general.level(new) < r3_b1_general.level(old):
        raise RollbackError("the adopted routing level may not be lower than the run's")
    return {"changed_keys": keys, "old_routing": old.get("r3_b1_general_routing"), "new_routing": new.get("r3_b1_general_routing"),
            "old_config_hash": sha256_obj(old), "new_config_hash": sha256_obj(new),
            "old_config_id": old.get("config_id"), "new_config_id": new.get("config_id")}


def branch_dest(parent: Path, suffix: str, into_runs_dir=None) -> Path:
    """<runs dir>/<run>__RCV-...; the runs dir is the parent's own unless `into_runs_dir` names another package's."""
    if into_runs_dir is None:
        return branch_dir_for(parent, suffix)
    if not re.fullmatch(r"RCV-\d{8}-\d{2}", suffix or ""):
        raise RollbackError("--suffix must look like RCV-20261217-01")
    into = Path(into_runs_dir).resolve()
    if into == parent.parent:
        return branch_dir_for(parent, suffix)
    return into / f"{parent.name}__{suffix}"


def create_branch(parent_dir, suffix: str, reviewer_id: str, reviewer_role: str, rationale: str,
                  plan_sha256: str | None = None, into_runs_dir=None, adopt_config: dict | None = None) -> dict:
    """Copy the run into <run>__RCV-... with a lineage record. The parent is only read: its log is verified, its core
    files are hashed before and after, its OS write lock is held while copying; any change aborts and removes the copy."""
    from . import control, sandbox
    _check_reviewer(reviewer_id, reviewer_role, rationale)
    parent = Path(parent_dir).resolve()
    if not (parent / "run.json").exists():
        raise RollbackError(f"{parent} is not a run dir")
    if is_branch(parent) or sandbox.read(parent) is not None:
        raise RollbackError("a recovery branch or sandbox is not branched again; branch from the original run")
    dest = branch_dest(parent, suffix, into_runs_dir)
    if dest.exists():
        raise RollbackError(f"{dest} exists; nothing is overwritten")
    info = read_json(parent / "run.json")
    adoption = adopt_config_check(info.get("config") or {}, adopt_config) if adopt_config is not None else None
    ok, problems = sandbox.verify_log(parent)
    if not ok:
        raise RollbackError(f"the parent's execution log does not verify: {problems[:3]}")
    if control.enabled(parent):
        with control.RunControl(parent, read_only=True) as rc:
            live = [p["task_id"] for p in rc.packets() if p["state"] in control.LIVE_STATES]
        if live:
            raise RollbackError(f"the parent has open task packets {live[:5]}; branch at a checkpoint without any")
    lock = control.file_lock(parent / control.LOCK_NAME, timeout=1.0, describe={"cmd": "rollback-branch (read)"})
    try:
        lock.__enter__()
    except control.LockTimeout as exc:
        raise RollbackError(f"the parent is being written by another process ({exc})") from exc
    try:
        return _branch_locked(parent, dest, info, reviewer_id, reviewer_role, rationale, plan_sha256, adoption, adopt_config)
    finally:
        lock.__exit__(None, None, None)


def _branch_locked(parent: Path, dest: Path, info: dict, reviewer_id, reviewer_role, rationale, plan_sha256,
                   adoption: dict | None = None, adopt_config: dict | None = None) -> dict:
    from . import control, sandbox
    before = sandbox.core_hashes(parent)
    tree_before = sandbox.tree_hashes(parent)
    records = ExecutionLog(parent / "execution_log.jsonl", info["run_id"], info["condition_id"], info["case_id"]).read()
    head = records[-1] if records else {}
    created = False
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(parent, dest, ignore=shutil.ignore_patterns(*SKIP_ON_COPY))
        created = True
        if sandbox.core_hashes(parent) != before:
            raise RollbackError("aborted: the parent changed while it was being copied; nothing was kept")
        if control.enabled(dest):
            control.rekey_copy(dest, reason=f"recovery branch of {info['run_id']}")
        if sandbox.core_hashes(dest) != before:
            raise RollbackError("aborted: the copy differs from the parent")
        rj = read_json(dest / "run.json")
        if (rj.get("backend") or {}).get("tasks_dir"):
            rj["backend"]["tasks_dir"] = str(dest / "agent_tasks")
        if adoption is not None:
            rj["config"] = adopt_config
        write_json(dest / "run.json", rj)
        rec = {"schema": BRANCH_SCHEMA, "kind": "recovery_branch", "branch_dir": str(dest), "parent_run_dir": str(parent),
               "parent_run_id": info["run_id"], "case_id": info["case_id"], "condition_id": info["condition_id"],
               "parent_core_sha256": before, "parent_log_seq": head.get("seq", 0),
               "parent_log_head_hash": head.get("hash"), "forked_at": now_iso(), "engine_version": ENGINE_VERSION,
               "reviewer_id": reviewer_id, "reviewer_role": reviewer_role, "plan_sha256": plan_sha256,
               "config_adopted": adoption,
               "banner": "RECOVERY BRANCH (DEVELOPMENT) - the original run is preserved unchanged"}
        write_json(dest / BRANCH_FILE, rec)
        log = ExecutionLog(dest / "execution_log.jsonl", info["run_id"], info["condition_id"], info["case_id"])
        log.event("recovery_branch_created", status="forked", reviewer_role=reviewer_role, decision="rollback_branch",
                  details={"parent_run_dir": parent.name, "parent_core_sha256": before,
                           "parent_log_seq": rec["parent_log_seq"], "parent_log_head_hash": rec["parent_log_head_hash"],
                           "reviewer_id": reviewer_id, "plan_sha256": plan_sha256, "engine_version": ENGINE_VERSION,
                           "branch_dir": dest.name, "original_run_preserved": True})
        if adoption is not None:
            log.event("recovery_config_adopted", status="recorded", reviewer_role=reviewer_role, decision="adopt_gen8_routing",
                      details={**adoption, "reviewer_id": reviewer_id,
                               "note": "only the governance routing rule and the config label changed; budgets, caps, rules, "
                                       "formulas and ratings are identical; the parent run's config is unchanged"})
        if sandbox.core_hashes(parent) != before or sandbox.tree_hashes(parent) != tree_before:
            raise RollbackError("aborted: the parent changed during the branch; nothing was kept")
        ok1, p1 = sandbox.verify_log(parent)
        ok2, p2 = sandbox.verify_log(dest)
        if not (ok1 and ok2):
            raise RollbackError(f"aborted: log verification failed (parent {p1[:2]}, branch {p2[:2]})")
        return rec
    except BaseException:
        if created and dest.exists():
            shutil.rmtree(dest, ignore_errors=True)
        raise


# ------------------------------------------------------------------------------------------------ recovery allowance
def records_of(view) -> list:
    return list((_get(view, ROLLBACK_KEY) or {}).get("records") or [])


def allowance(records: list) -> dict:
    """The recovery allowance: rounds granted by named researchers (non-simulated) minus rounds applied."""
    granted = sum(int(r.get("recovery_rounds") or 0) for r in records if not r.get("simulated"))
    used = sum(1 for r in records if r.get("applied"))
    return {"granted": granted, "used": used, "remaining": granted - used}


# ------------------------------------------------------------------------------------------------ apply
def _shim(mem, log):
    s = types.SimpleNamespace(AGENT_ID="coordinator", mem=mem.view("coordinator"), ctx=types.SimpleNamespace(log=log))
    return s


def _codes_note(rollback_id: str, urs, codes) -> list:
    return [f"[rollback {rollback_id}] re-examine {', '.join(urs)} against the cited evidence; issue codes: "
            f"{', '.join(sorted(set(codes))) or 'none'}; every other need, evidence link and identifier stays as it is "
            "(they are locked by hash); keep the identifiers of the needs you keep"]


def apply_rollback(branch_dir, plan_doc: dict, reviewer_id: str, reviewer_role: str, rationale: str,
                   recovery_rounds: int) -> dict:
    """Researcher's decision on a recovery BRANCH. See the module docstring (3). Raises RollbackError before writing
    anything when a precondition fails."""
    from . import control, sandbox
    from .execlog import ExecutionLog
    from .integrity import ReadOnlyView
    from .memory import SharedMemory
    from .schema import validate_named
    from .workflow import Coordinator
    _check_reviewer(reviewer_id, reviewer_role, rationale)
    branch = Path(branch_dir).resolve()
    lineage = is_branch(branch)
    if lineage is None:
        raise RollbackError("apply works on a recovery branch only (rollback-branch first); the original run is never written")
    if not isinstance(recovery_rounds, int) or isinstance(recovery_rounds, bool) or recovery_rounds < 0:
        raise RollbackError("--recovery-rounds must be a whole number >= 0")
    info = read_json(branch / "run.json")
    ok, problems = sandbox.verify_log(branch)
    if not ok:
        raise RollbackError(f"the branch's execution log does not verify: {problems[:3]}")
    if control.enabled(branch):
        with control.RunControl(branch, read_only=True) as rc:
            live = [p["task_id"] for p in rc.packets() if p["state"] in control.LIVE_STATES]
        if live:
            raise RollbackError(f"open task packets {live[:5]}: answer or release them first")
    rv = ReadOnlyView(branch)
    try:
        rq = plan_doc.get("request") or {}
        fresh = plan(rv, urs=rq.get("urs") or None, issue_ids=rq.get("issue_ids") or None, origin=rq.get("origin"))
        recs = records_of(rv)
        st0 = _get(rv, "workflow/state") or {}
        info_cfg = dict(info.get("config") or {})
    finally:
        rv.close()
    if fresh["plan_sha256"] != plan_doc.get("plan_sha256"):
        raise RollbackError("the plan no longer matches the branch's stored outputs (plan_sha256 differs); make a new plan")
    if st0.get("status") in r3_lifecycle.TERMINAL:
        raise RollbackError(f"the run is {st0.get('status')}")
    if not plan_doc["affected"]["urs"]:
        raise RollbackError("the origin could not be localised to URs: name them with --urs (nothing is rolled back whole)")
    if (st0.get("rollback") or {}).get("active"):
        raise RollbackError("a rollback is already active on this branch; finish it (G1 and G2 pass again) first")
    allow_before = allowance(recs)
    grant_after = allow_before["granted"] + recovery_rounds
    if grant_after - allow_before["used"] < 1:
        raise RollbackError(
            f"recovery allowance is {allow_before['remaining'] + recovery_rounds} round(s): a rollback round is counted in a "
            "separate recovery allowance that a named researcher grants with --recovery-rounds N (>= 1). Gate budgets "
            "6/6/2/0 and the per-issue limit 3 are not reset or used for it.")
    rid = "RBK-" + sha256_obj([plan_doc["plan_sha256"], len(recs), reviewer_id])[:10]
    log = ExecutionLog(branch / "execution_log.jsonl", info["run_id"], info["condition_id"], info["case_id"])
    mem = SharedMemory(branch / "memory.sqlite", info["case_id"], info["condition_id"], info["run_id"], log=log)
    case = info["case_id"]
    try:
        stage = plan_doc["origin_stage"]
        gate = GATE_OF_STAGE[stage]
        urs = plan_doc["affected"]["urs"]
        codes = [i["code"] for i in plan_doc.get("issues", {}).values()]
        e_view = mem.view("quality_checker")
        env1 = e_view.get("stage1/needs", plan_doc["inputs"]["stage1_needs"]["version"]) or {}
        cfg = dict(info_cfg)
        cfg.pop("r3_b1_general_routing", None)  # a GEN whole-output authority must not widen a rollback's scope
        scope = r3_lifecycle.scope_of("stage1", env1, plan_doc["inputs"]["stage1_needs"]["version"],
                                      [{"code": "R3_ROLLBACK", "subject": u} for u in urs], cfg)
        if scope.get("allowed_items") == "ALL" or scope.get("unresolved_subjects"):
            raise RollbackError("the scope could not be limited to the named URs")
        record = {"rollback_id": rid, "applied": True, "applied_at": now_iso(), "reviewer_id": reviewer_id,
                  "reviewer_role": reviewer_role, "rationale": rationale, "simulated": False,
                  "recovery_rounds": recovery_rounds, "allowance_after": {"granted": grant_after,
                                                                         "used": allow_before["used"] + 1,
                                                                         "remaining": grant_after - allow_before["used"] - 1},
                  "plan_sha256": plan_doc["plan_sha256"], "origin_stage": stage, "affected_urs": urs,
                  "affected_drs": plan_doc["affected"]["drs"], "issue_ids": sorted(plan_doc.get("issues") or []),
                  "parent_run_id": lineage["parent_run_id"], "parent_log_head_hash": lineage["parent_log_head_hash"]}
        ver = mem.put("human", case, ROLLBACK_KEY, None, {"records": recs + [record]})
        shim = _shim(mem, log)
        superseded = Coordinator.supersede_approvals(shim, gate, f"GOV-05 rollback {rid}: {stage} origin", rid)
        st = dict(mem.get("coordinator", case, "workflow/state"))
        reqs = dict(mem.get("coordinator", case, "human/requests") or {})
        withdrawn = []
        for qid, req in sorted(reqs.items()):
            if req.get("status") in ("open", "paused"):
                reqs[qid] = dict(req, status="withdrawn", withdrawn_by_rollback=rid)
                errs = validate_named("human_request", reqs[qid])
                if errs:
                    reqs[qid] = dict(req, status="withdrawn")
                withdrawn.append(qid)
        if withdrawn:
            mem.put("coordinator", case, "human/requests", None, reqs)
        st["open_requests"] = [q for q in st.get("open_requests") or [] if q not in withdrawn]
        st.update(status="running", phase="stage1")
        st.setdefault("r3_scope", {})["stage1"] = scope
        st.setdefault("revision_notes", {})["stage1"] = _codes_note(rid, urs, codes)
        from .agents.domain import ContextAnalyst, NeedStructurer
        st.setdefault("retry_agents", {})["stage1"] = ([ContextAnalyst.AGENT_ID, NeedStructurer.AGENT_ID]
                                                       if stage == "context" else [NeedStructurer.AGENT_ID])
        st.setdefault("stage_progress", {})["stage1"] = []
        st.pop("waiting_user_rating", None)
        st.pop("targeted_revision", None)
        st.setdefault("gov_pending", {})[gate] = {"origin": "rollback", "ref": rid, "scope_concerns": []}
        st["gov_recovery"] = dict(record["allowance_after"], last_rollback=rid)
        st["rollback"] = {"active": True, "rollback_id": rid, "origin_stage": stage, "gate": gate, "affected_urs": urs,
                          "affected_drs": plan_doc["affected"]["drs"], "plan_sha256": plan_doc["plan_sha256"],
                          "affected_base_hashes": plan_doc["affected_base_hashes"],
                          "preserved_item_hashes": plan_doc["preserved"]["item_hashes"],
                          "decision_ref": f"{ROLLBACK_KEY}@v{ver}", "stage2": "pending", "g1_repassed": False}
        st.setdefault("history", []).append({"at": now_iso(), "event": f"rollback {rid} applied -> {stage}",
                                             "decision_ref": f"{ROLLBACK_KEY}@v{ver}"})
        mem.put("coordinator", case, "workflow/state", None, st)
        log.event("human_input_recorded", gate_id=gate, reviewer_role=reviewer_role, decision="rollback_apply",
                  corrected_output_ref=f"{ROLLBACK_KEY}@v{ver}",
                  details={"rollback_id": rid, "reviewer_id": reviewer_id, "plan_sha256": plan_doc["plan_sha256"]})
        log.event("rollback_applied", gate_id=gate, agent_id="coordinator", status="running",
                  details={"rollback_id": rid, "origin_stage": stage, "affected_urs": urs,
                           "affected_drs": plan_doc["affected"]["drs"], "superseded_approvals": superseded,
                           "withdrawn_requests": withdrawn, "recovery_allowance": record["allowance_after"],
                           "scope": {k: scope.get(k) for k in ("allowed_items", "dependent_items", "issue_keys")},
                           "preserved_urs": plan_doc["preserved"]["urs"], "preserved_drs": plan_doc["preserved"]["drs"],
                           "gate_budgets_reset": False})
    finally:
        mem.close()
    ok1, p1 = sandbox.verify_log(branch)
    if not ok1:
        raise RollbackError(f"log verification failed after apply: {p1[:2]}")
    return {"rollback_id": rid, "branch": str(branch), "superseded_approvals": superseded, "withdrawn_requests": withdrawn,
            "allowance": record["allowance_after"], "next": "claim the run in a package session and advance"}


# ------------------------------------------------------------------------------------------------ workflow hook
def on_gate_passed(run, st: dict, gate: str) -> None:
    """Called by the workflow right after a gate passes while `st['rollback']['active']` (engine 0.45.0). G1: derive the
    stage-2 scope from the URs whose item hash really changed; G2: close the rollback. Never reads or writes domain text."""
    rb = st.get("rollback") or {}
    if not rb.get("active"):
        return
    from .agents.quality import QualityChecker
    mem = QualityChecker(run.ctx).mem
    if gate == "G1" and rb.get("gate") == "G1" and not rb.get("g1_repassed"):
        ap = _get(mem, "approved/G1") or {}
        env1 = mem.get(ap["needs_ref"]["key"], ap["needs_ref"]["version"]) or {}
        now1 = r3_lifecycle.item_records("stage1", env1)
        base = (rb.get("affected_base_hashes") or {}).get("stage1") or {}
        changed = sorted(u for u in rb["affected_urs"] if now1.get(u) != base.get(u))
        new_ids = sorted(set(now1) - set(base) - set((rb.get("preserved_item_hashes") or {}).get("stage1") or {}))
        drifted = sorted(u for u, h in ((rb.get("preserved_item_hashes") or {}).get("stage1") or {}).items()
                         if now1.get(u) != h)
        rb.update(g1_repassed=True, changed_urs=changed, new_urs=new_ids, preserved_drift={"stage1": drifted})
        env2 = mem.get("stage2/requirements") or {}
        ver2 = mem.latest_version("stage2/requirements")
        cfg = dict(run.ctx.config or {})
        cfg.pop("r3_b1_general_routing", None)
        if not changed and not new_ids:
            rb["stage2"] = "not_needed"
            st["phase"] = "G2"  # the stage-2 output stands: only the gate re-checks it on the re-approved needs
            run.ctx.log.event("rollback_stage2_not_needed", gate_id="G2", agent_id="coordinator", status="running",
                              details={"rollback_id": rb["rollback_id"], "urs_unchanged": rb["affected_urs"]})
            return
        issues = [{"code": "R3_ROLLBACK", "subject": d} for d in serving_drs(env2, changed)] + \
                 [{"code": "R3_ROLLBACK", "subject": u} for u in changed]
        scope = r3_lifecycle.scope_of("stage2", env2, ver2, issues, cfg)
        st.setdefault("r3_scope", {})["stage2"] = scope
        st.setdefault("revision_notes", {})["stage2"] = [
            f"[rollback {rb['rollback_id']}] the needs {', '.join(changed)} were revised at G1; re-assess only their design "
            "requirements, relation cells, coverage entries and pairs; every other item is locked by hash"
            + (f"; new needs {', '.join(new_ids)} need a scope-expansion request" if new_ids else "")]
        rb["stage2"] = "scoped"
        run.ctx.log.event("rollback_stage2_scope", gate_id="G2", agent_id="coordinator", status="running",
                          details={"rollback_id": rb["rollback_id"], "changed_urs": changed, "new_urs": new_ids,
                                   "preserved_drift": drifted,
                                   "allowed_items": scope.get("allowed_items"),
                                   "dependent_items": scope.get("dependent_items")})
    elif gate == "G2":
        rb.update(active=False, completed_at=now_iso())
        run.ctx.log.event("rollback_completed", gate_id="G2", agent_id="coordinator", status="completed",
                          details={"rollback_id": rb["rollback_id"], "affected_urs": rb["affected_urs"]})


# ------------------------------------------------------------------------------------------------ rendering
def render_plan_md(doc: dict) -> str:
    a, p, d = doc["affected"], doc["preserved"], doc["downstream"]
    L = [f"# Rollback plan {doc['plan_sha256'][:12]} (engine {doc['engine_version']})", "",
         "Ids, codes and hashes only; no run text.", "",
         f"- origin stage: **{doc['origin_stage']}**",
         f"- affected URs ({len(a['urs'])}): {', '.join(a['urs'])}",
         f"- affected DRs ({len(a['drs'])}): {', '.join(a['drs'])}",
         f"- sole-upstream DRs: {', '.join(a['sole_upstream_drs']) or '-'}",
         f"- pairs: {', '.join(a['pairs']) or '-'}; coverage: {', '.join(a['coverage_items']) or '-'}",
         f"- preserved URs ({len(p['urs'])}): {', '.join(p['urs'])}",
         f"- preserved DRs ({len(p['drs'])}): {', '.join(p['drs'])}",
         f"- approvals to supersede: {', '.join(d['approvals_to_supersede']) or '-'}",
         f"- ratings kept for current text: {', '.join(d['ratings']['rating_kept_for_current_text']) or '-'}",
         f"- QFD recompute matches the engine's stored values: {doc['qfd']['recompute_matches_engine_calc']}",
         f"- Q reaches all rows (an anchor DR is affected): {doc['qfd']['reach']['q_reaches_all_rows']}", "",
         "## Issues", ""]
    for i, x in sorted(doc["issues"].items()):
        L.append(f"- `{i}` {x['gate']} {x['code']} {x['subject']} -> origin {x['origin']['stage']} "
                 f"({', '.join(x['origin']['basis'])}; shared evidence {', '.join(x['origin']['shared_evidence']) or '-'})")
    return "\n".join(L) + "\n"
