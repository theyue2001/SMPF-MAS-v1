"""Authorized post-run correction of G2 fields (engine 0.9.4, development; not ratified).

After a run is complete, a post-run review can find an error in a G2 field (PRR-D01: a design assumption that cites
contrary evidence as its support) or a label that contradicts the run's own records (PRR-D13: coverage marked full
although the accepted G2 rationale records a gap). Re-running Stage 2 would be a new analysis. This module applies a
small, closed set of field corrections that the researcher has decided, deterministically (no model, no prompt), to a
COPY of the run. The source run directory is never written.

  1. A proposal file (Claude may draft it; drafting decides nothing) lists operations. Each names one field, the exact
     value it expects to find and the value to set.
  2. The researcher submits it under their own reviewer id and role (`python -m smpf_mas post-run-correction submit`).
     Only the operations they list in --approve are applied. A relation value is applied only when the researcher
     gives it on the command line (--relation DRxx|URyy=<value>) for a cell the proposal lists as a candidate.
  3. On a new copy of the source run the engine records the decision (human/G2/post_run_correction), writes the
     corrected G2 proposal as a new version of stage2/requirements (provenance engine_applied_human_decision), checks
     that nothing else changed, recomputes h / Q with the pinned formulas and - only when a relation value changed -
     the three rankings with the recorded method decision, re-runs the current integrity check, records the G2
     post-run re-check (gate/G2/post_run_recheck) and a new approved/G2 version that names the decision. G4 gets a new
     approval version only when its inputs changed. Earlier versions of every key stay readable.

`preview` does the same on an in-memory overlay of the source run and writes nothing.

Allowed operations (closed list):
  assumption_evidence  one design assumption of one DR: wording, supporting evidence, counter-evidence, status, the
                       recorded risk it refers to, and mitigation_effectiveness ('unverified')
  coverage_status      the status and gap text of one UR or one sub-aspect (optionally the researcher's disposition
                       'accepted_limitation', which names an existing accepted G2 rationale)
  relation_strength    one UR x DR strength on 0/1/3/5/7/9 and its relation-note reason; the same value as now records
                       that the researcher keeps it
  spec_item_source     the source label and basis of one specification item (e.g. a design derivation labelled as a
                       user statement); never its value

0.9.5 adds two RECORD operations that change no G2 field; they only put a person's decision on record through the same
submission (own reviewer id and role, recorded in Shared Memory, hash-chained log, new copy):
  decision_record          the researcher's chosen option on a post-run review decision (PRR-Dxx), optionally adopting
                           the release criteria (PRR-D14) with the register of every design-team specification item
                           (decision-maker, timing, or the mandatory review that must settle it)
  mandatory_review_result  a named reviewer's outcome of one mandatory design-risk review; the outcome is given only
                           on the command line (--review-outcome MR-DRxx=<outcome>), never pre-filled in a file, and a
                           submission that records a review contains nothing else

Never: adding or removing a UR, DR, relation cell, evidence item or roof pair; changing importance, SOC ratings,
weights, formulas or the design team's method decision; approving a mandatory review on anyone's behalf; changing a
gate rule.

Engine 0.11.0 (handbook v0.10.9-dev, RD-V0109-20261122) adds, for the G2 audit corrections (each still a decided,
closed operation applied deterministically, with the before-value checked):
  importance_k         one UR's k on 1-5 with the consequence basis and evidence (written as a new human importance
                       record; h / Q and the three rankings are recomputed with the pinned formulas)
  dr_detail            one translation-chain field of one DR (functional_objective, observable_result,
                       verification_criteria, open_points) - never its relations, links, evidence or status
  conflict_state       RECORD: the state of one negative roof pair (confirmed / resolved) with the resolution, priority
                       rule and coexistence decision; confirming that a conflict exists never marks it resolved
  relation_strength    may now also give a zero cell a positive value (a new link needs its full relation note: UR
                       objective, DR mechanism, strength rationale, evidence) or set a positive cell to 0 (with reason)
A SIMULATED development decision (reviewer_role simulated_*) may submit any of these on a DEVELOPMENT run only; it is
recorded as simulated everywhere and never counts as a person's decision. Every new approved/G2 stores fresh
dependency fingerprints of the corrected content; downstream gates become stale and are re-validated in order
(revalidation.py) - a historical approval never validates the modified result.
"""
from __future__ import annotations

import copy
import json
import re
import shutil
from pathlib import Path

from . import handoff, scoring
from . import integrity as integ
from . import rules_v01010
from .util import canonical_json, now_iso, read_json, sha256_obj
from .views import current_approval

SCHEMA = "smpf-post-run-correction-0.1"
DECISION_KEY = "human/G2/post_run_correction"
RECHECK_KEY = "gate/G2/post_run_recheck"
OP_TYPES = ("assumption_evidence", "coverage_status", "relation_strength", "spec_item_source", "decision_record",
            "mandatory_review_result",
            # engine 0.11.0 (v0.10.9-dev)
            "importance_k", "dr_detail", "conflict_state",
            # engine 0.12.0 (v0.10.10-dev, R01 / R02 / R08 / R12 / R13): records that change no G2 value
            "split_candidate", "risk_record", "coverage_track", "need_tension")
RECORD_TYPES = ("decision_record", "mandatory_review_result", "conflict_state",
                "split_candidate", "risk_record", "coverage_track", "need_tension")  # recorded decisions; no G2 field
NEW_RECORD_TYPES = ("split_candidate", "risk_record", "coverage_track", "need_tension")
DR_DETAIL_FIELDS = ("functional_objective", "observable_result", "verification_criteria", "open_points",
                    "trigger_context", "system_behavior", "design_objective")
CONFLICT_STATES = ("confirmed", "resolved")
NOTE_FIELDS = ("ur_objective", "dr_mechanism", "strength_rationale", "evidence_ids")
DECISION_ID = re.compile(r"^PRR-D\d{2}$")
REVIEW_ID = re.compile(r"^MR-(DR\d+)$")
REVIEW_ARG = re.compile(r"^(MR-DR\d+)=([a-z_]+)$")
SPEC_TIMING = ("before_prototype_build", "before_participant_testing", "during_prototype", "before_formal_evaluation")
CONDITION_DUE = SPEC_TIMING
TIMING_ZH = {"before_prototype_build": "原型建置前", "before_participant_testing": "受測者參與的原型測試前",
             "during_prototype": "原型階段", "before_formal_evaluation": "正式評估前"}
SPEC_RESOLUTION = ("decided", "condition")
SPEC_SOURCES = ("user_statement", "design_derivation", "design_team_decision", "external_standard")
REL_SCALE = (0, 1, 3, 5, 7, 9)
ASSUMPTION_FIELDS = ("assumption", "evidence_ids", "counter_evidence_ids", "status", "risk_ref",
                     "mitigation_effectiveness", "correction_ref")
ASSUMPTION_STATUS = ("supported", "partly_supported", "needs_evidence")
MITIGATION = ("unverified",)
COVERAGE_STATUS = ("full", "partial", "unaddressed", "uncertain")
DISPOSITIONS = ("accepted_limitation",)
RISK_REF = re.compile(r"^negative_impacts:(DR\d+):(\d+)$")
CELL = re.compile(r"^(DR\d+)\|(UR\d+)=(\d+)$")
ENGINE_NOTE = ("[engine] 研究者事後更正（{ref}，{rid}）由引擎依決定直接套用（未執行模型或提示）："
               "{what}。其餘欄位逐字未變。")


class CorrectionError(ValueError):
    pass


# ------------------------------------------------------------------------------------------------ proposal file
def load_proposal(path) -> dict:
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    errs = validate_proposal(doc)
    if errs:
        raise CorrectionError("proposal refused:\n- " + "\n- ".join(errs))
    doc["_sha256"] = sha256_obj({k: v for k, v in doc.items() if not k.startswith("_")})
    return doc


def validate_proposal(doc: dict) -> list[str]:
    errs = []
    if doc.get("schema") != SCHEMA:
        errs.append(f"schema must be {SCHEMA}")
    for k in ("correction_id", "prepared_by", "base", "operations"):
        if not doc.get(k):
            errs.append(f"missing {k}")
    seen = set()
    for i, op in enumerate(doc.get("operations") or []):
        where = f"operations[{i}]"
        if op.get("type") not in OP_TYPES:
            errs.append(f"{where}.type must be one of {OP_TYPES}")
        if not op.get("op_id") or op["op_id"] in seen:
            errs.append(f"{where}.op_id missing or repeated")
        seen.add(op.get("op_id"))
        need = ("decision_id", "rationale", "set") if op.get("type") in ("conflict_state",) + NEW_RECORD_TYPES else \
            ("decision_id", "rationale") if op.get("type") in RECORD_TYPES else ("decision_id", "rationale", "expect", "set")
        for k in need:
            if op.get(k) in (None, "", {}):
                errs.append(f"{where}.{k} missing")
        if op.get("type") == "decision_record":
            for k in ("option", "statement"):
                if not op.get(k):
                    errs.append(f"{where}.{k} missing")
        if op.get("type") == "mandatory_review_result":
            for k in ("review_id", "requirement_id"):
                if not op.get(k):
                    errs.append(f"{where}.{k} missing")
            if "outcome" in op or "outcome" in (op.get("set") or {}):
                errs.append(f"{where}: a review outcome is never pre-filled; the named reviewer gives it on the command "
                            "line (--review-outcome MR-DRxx=<outcome>)")
        if op.get("type") == "relation_strength":
            errs.append(f"{where}: a relation value is never pre-filled; list the cell under relation_candidates and "
                        "let the researcher give the value on the command line")
        if op.get("type") == "importance_k":
            for k in ("need_id", "evidence_ids", "consequences"):
                if not op.get(k):
                    errs.append(f"{where}.{k} missing (k is argued from the consequences of the unmet need, with evidence)")
        if op.get("type") in ("dr_detail",) and not op.get("requirement_id"):
            errs.append(f"{where}.requirement_id missing")
        if op.get("type") == "conflict_state" and not op.get("pair"):
            errs.append(f"{where}.pair missing")
    for i, c in enumerate(doc.get("relation_candidates") or []):
        for k in ("requirement_id", "need_id", "decision_id", "basis"):
            if not c.get(k):
                errs.append(f"relation_candidates[{i}].{k} missing")
    return errs


def select_ops(doc: dict, approve, relations, env2: dict, review_outcomes=None) -> list[dict]:
    """The operations the researcher approved, plus relation values the researcher gave (for listed candidates).
    0.9.5: a mandatory review's outcome comes only from --review-outcome, given by the reviewer who submits it."""
    approve = [a for a in (approve or []) if a]
    by_id = {op["op_id"]: op for op in doc["operations"]}
    unknown = [a for a in approve if a not in by_id]
    if unknown:
        raise CorrectionError(f"--approve names operations the proposal does not have: {unknown}")
    ops = [copy.deepcopy(by_id[a]) for a in approve]
    outcomes = {}
    for arg in review_outcomes or []:
        m = REVIEW_ARG.match(arg.strip())
        if not m:
            raise CorrectionError(f"--review-outcome must look like MR-DR09=approved, got {arg!r}")
        outcomes[m[1]] = m[2]
    mr_ops = {op["review_id"]: op for op in ops if op["type"] == "mandatory_review_result"}
    stray = sorted(set(outcomes) - set(mr_ops))
    if stray:
        raise CorrectionError(f"--review-outcome for reviews not approved in this submission: {stray}")
    for rid, op in mr_ops.items():
        if rid not in outcomes:
            raise CorrectionError(f"{op['op_id']}: the reviewer's outcome for {rid} is missing (--review-outcome)")
        op["outcome"] = outcomes[rid]
    if mr_ops and (len(mr_ops) != len(ops) or relations):
        raise CorrectionError("a mandatory review result is submitted by its reviewer on its own: no other operation "
                              "or relation value may be in the same submission")
    if len(mr_ops) > 1 and not doc.get("simulated_review_batch"):
        raise CorrectionError("each named reviewer submits one mandatory review (a batch is allowed only for SIMULATED "
                              "development reviews: simulated_review_batch true)")
    cands = {(c["requirement_id"], c["need_id"]): c for c in doc.get("relation_candidates") or []}
    for arg in relations or []:
        m = CELL.match(arg.strip())
        if not m:
            raise CorrectionError(f"--relation must look like DR25|UR25=5, got {arg!r}")
        rid, nid, val = m[1], m[2], int(m[3])
        c = cands.get((rid, nid))
        if c is None:
            raise CorrectionError(f"{rid}|{nid} is not a relation candidate of this proposal")
        cur = _strength(env2, rid, nid)
        op = {"op_id": f"R-{rid}-{nid}", "type": "relation_strength", "decision_id": c["decision_id"],
              "requirement_id": rid, "need_id": nid, "expect": {"strength": cur}, "set": {"strength": val},
              "rationale": c["basis"], "evidence_ids": c.get("evidence_ids") or []}
        if val != cur:
            reason = (c.get("reason_if_changed") or {}).get(str(val))
            if not reason:
                raise CorrectionError(f"{rid}|{nid}={val}: the proposal gives no relation-note reason for this value "
                                      f"(relation_candidates.reason_if_changed['{val}'])")
            op["set"]["reason"] = reason
            if not cur and val and _note(env2, rid, nid) is None:  # 0.11.0: a new link carries its full relation note
                note = c.get("note_if_new") or {}
                missing = [k for k in NOTE_FIELDS if not note.get(k)]
                if missing:
                    raise CorrectionError(f"{rid}|{nid}={val}: a new positive link needs note_if_new with {missing}")
                op["set"]["note"] = {k: note[k] for k in NOTE_FIELDS}
        ops.append(op)
    if not ops:
        raise CorrectionError("nothing to apply: name operations with --approve and/or values with --relation")
    return ops


# ------------------------------------------------------------------------------------------------ field access
def _dd(env2, rid):
    return next((d for d in env2.get("dr_details") or [] if isinstance(d, dict) and d.get("requirement_id") == rid), None)


def _assumption(env2, rid, idx):
    d = _dd(env2, rid)
    lst = (d or {}).get("design_assumptions") or []
    return lst[idx - 1] if d and 1 <= idx <= len(lst) else None


def _coverage(env2, nid, aspect=None):
    c = next((x for x in env2.get("coverage") or [] if isinstance(x, dict) and x.get("need_id") == nid), None)
    if c is None or aspect is None:
        return c
    return next((a for a in c.get("aspect_coverage") or [] if a.get("aspect_id") == aspect), None)


def _spec(env2, rid, item):
    d = _dd(env2, rid)
    return next((x for x in (d or {}).get("specification_items") or [] if x.get("item") == item), None)


def _relation(env2, rid, nid):
    r = next((x for x in env2.get("requirements") or [] if x.get("requirement_id") == rid), None)
    return next((x for x in (r or {}).get("relations") or [] if x.get("need_id") == nid), None)


def _strength(env2, rid, nid):
    rel = _relation(env2, rid, nid)
    return None if rel is None else rel.get("strength")


def _note(env2, rid, nid):
    return next((x for x in env2.get("relation_notes") or [] if x.get("requirement_id") == rid
                 and x.get("need_id") == nid), None)


def current_value(env2: dict, op: dict) -> dict | None:
    """The fields an operation addresses, as they are now (None when the field does not exist)."""
    t = op["type"]
    if t in RECORD_TYPES:  # 0.9.5: a recorded decision addresses no G2 field
        return {}
    if t == "assumption_evidence":
        a = _assumption(env2, op["requirement_id"], op["assumption_index"])
        return None if a is None else {k: a.get(k) for k in set(op["expect"]) | set(op["set"])}
    if t == "coverage_status":
        c = _coverage(env2, op["need_id"], op.get("aspect_id"))
        return None if c is None else {k: c.get(k) for k in set(op["expect"]) | set(op["set"])}
    if t == "spec_item_source":
        x = _spec(env2, op["requirement_id"], op["item"])
        return None if x is None else {k: x.get(k) for k in set(op["expect"]) | set(op["set"])}
    if t == "relation_strength":
        rel = _relation(env2, op["requirement_id"], op["need_id"])
        if rel is None:
            return None
        out = {"strength": rel.get("strength")}
        if "reason" in op["set"]:
            out["reason"] = (_note(env2, op["requirement_id"], op["need_id"]) or {}).get("reason")
        if "note" in op["set"]:
            n = _note(env2, op["requirement_id"], op["need_id"])
            out["note"] = None if n is None else {k: n.get(k) for k in NOTE_FIELDS}
        return out
    if t == "dr_detail":  # 0.11.0
        d = _dd(env2, op.get("requirement_id"))
        return None if d is None else {k: d.get(k) for k in set(op["expect"]) | set(op["set"])}
    if t == "importance_k":  # 0.11.0: the k the approved calculation used (injected by the caller as _k_now)
        k = (env2.get("_k_now") or {}).get(op.get("need_id"))
        return None if k is None else {"score": k}
    return None


def is_applied(env2: dict, op: dict) -> bool:
    """True when the current state holds the values the operation set (verification of a recorded correction)."""
    if op["type"] in RECORD_TYPES:  # holds by being recorded (and re-checked); it sets no field
        return True
    cur = current_value(env2, op)
    if cur is None:
        return False
    want = dict(op["set"])
    if op["type"] == "assumption_evidence":
        want.pop("correction_ref", None)
        return all(_same(cur.get(k), v) for k, v in want.items())
    return all(_same(cur.get(k), v) for k, v in want.items())


def _same(a, b) -> bool:
    if isinstance(a, list) and isinstance(b, list):
        return sorted(a) == sorted(b)
    return a == b


# ------------------------------------------------------------------------------------------------ checks
def design_team_specs(env2: dict) -> list[dict]:
    """0.9.5: every specification item whose value the design team owns (source design_team_decision), in DR order."""
    out = []
    for d in env2.get("dr_details") or []:
        for s in d.get("specification_items") or []:
            if s.get("source") == "design_team_decision":
                out.append({"requirement_id": d["requirement_id"], "item": s.get("item"), "value": s.get("value"),
                            "status": s.get("status")})
    return out


def _check_decision_record(env2: dict, op: dict) -> list[str]:
    from . import release_criteria
    oid, errs = op["op_id"], []
    if not DECISION_ID.match(op.get("decision_id") or ""):
        errs.append(f"{oid}: decision_id must look like PRR-D14")
    if op.get("adopt") is not None:
        if op["adopt"] != release_criteria.VERSION or op.get("decision_id") != "PRR-D14":
            errs.append(f"{oid}: only PRR-D14 can adopt release criteria, and only the implemented version "
                        f"{release_criteria.VERSION}")
        if op.get("spec_register") is None:
            errs.append(f"{oid}: adopting {release_criteria.VERSION} needs the register of every design-team "
                        "specification item (decision-maker and timing)")
    reg = op.get("spec_register")
    if reg is not None:
        specs = {(s["requirement_id"], s["item"]) for s in design_team_specs(env2)}
        seen = set()
        for i, r in enumerate(reg):
            k = (r.get("requirement_id"), r.get("item"))
            if k not in specs:
                errs.append(f"{oid}.spec_register[{i}]: {k} is not a design-team specification item of the approved G2")
            if k in seen:
                errs.append(f"{oid}.spec_register[{i}]: {k} listed twice")
            seen.add(k)
            if not (r.get("decision_maker") or "").strip():
                errs.append(f"{oid}.spec_register[{i}]: decision_maker missing")
            if r.get("timing") not in SPEC_TIMING:
                errs.append(f"{oid}.spec_register[{i}]: timing must be one of {SPEC_TIMING}")
            if r.get("resolve_in"):
                m = REVIEW_ID.match(r["resolve_in"])
                if not m or m[1] != r.get("requirement_id"):
                    errs.append(f"{oid}.spec_register[{i}]: resolve_in must name the mandatory review of "
                                f"{r.get('requirement_id')}")
        missing = sorted(specs - seen)
        if missing:
            errs.append(f"{oid}: the register leaves out design-team specification items: {missing}")
    return errs


def _check_review_result(env2: dict, op: dict) -> list[str]:
    from . import post_run_review as prr
    oid, errs = op["op_id"], []
    m = REVIEW_ID.match(op.get("review_id") or "")
    if not m or m[1] != op.get("requirement_id"):
        errs.append(f"{oid}: review_id must be MR-<requirement_id>")
    outcome = op.get("outcome")
    if outcome not in prr.MR_OUTCOMES:
        errs.append(f"{oid}: outcome must be one of {prr.MR_OUTCOMES}")
    s = op.get("set") or {}
    conds = s.get("conditions") or []
    if outcome in ("approved_with_conditions", "revise_dr") and not conds:
        errs.append(f"{oid}: outcome {outcome} needs the conditions / requested changes")
    if outcome == "approved" and conds:
        errs.append(f"{oid}: conditions were written; the outcome is then approved_with_conditions")
    ids = set()
    for i, c in enumerate(conds):
        for k in ("id", "text", "owner"):
            if not (c.get(k) or "").strip():
                errs.append(f"{oid}.conditions[{i}].{k} missing")
        if c.get("due") not in CONDITION_DUE:
            errs.append(f"{oid}.conditions[{i}].due must be one of {CONDITION_DUE}")
        if "safety" in (op.get("categories") or []) and c.get("due") not in ("before_prototype_build",
                                                                              "before_participant_testing"):
            errs.append(f"{oid}.conditions[{i}]: a safety review's condition is due before the prototype is built or "
                        "before any participant tests it")
        if c.get("id") in ids:
            errs.append(f"{oid}.conditions[{i}].id repeated")
        ids.add(c.get("id"))
    own = {x["item"] for x in design_team_specs(env2) if x["requirement_id"] == op.get("requirement_id")}
    bound = op.get("bound_spec_items") or []
    for b in bound:
        if b not in own:
            errs.append(f"{oid}: bound specification item {b!r} is not a design-team item of {op.get('requirement_id')}")
    if outcome in prr.MR_CLOSING_OUTCOMES:
        res = {r.get("item"): r for r in s.get("spec_resolutions") or []}
        for b in bound:
            r = res.get(b)
            if not r or r.get("resolution") not in SPEC_RESOLUTION or not (r.get("text") or "").strip():
                errs.append(f"{oid}: the review must settle the risk-bound specification item {b!r} "
                            f"(resolution one of {SPEC_RESOLUTION}, with its text)")
            elif r["resolution"] == "condition" and r.get("condition_id") not in ids:
                errs.append(f"{oid}: specification item {b!r} refers to a condition that is not listed")
    return errs


def check_ops(env2: dict, ops: list, evidence_ids: set) -> list[str]:
    errs = []
    keys = set()
    for op in ops:
        t, oid = op["type"], op["op_id"]
        key = ((t, op.get("decision_id"), op.get("option")) if t == "decision_record" else
               (t, op.get("review_id")) if t == "mandatory_review_result" else
               (t, op.get("pair")) if t == "conflict_state" else
               (t, op.get("requirement_id") or op.get("need_id") or op.get("pair")) if t in NEW_RECORD_TYPES else
               (t, op.get("requirement_id"), op.get("need_id"), op.get("assumption_index"), op.get("aspect_id"),
                op.get("item")))
        if key in keys:
            errs.append(f"{oid}: two operations address the same field")
        keys.add(key)
        if t == "decision_record":
            errs += _check_decision_record(env2, op)
            continue
        if t == "mandatory_review_result":
            errs += _check_review_result(env2, op)
            continue
        if t == "conflict_state":  # 0.11.0
            errs += _check_conflict_state(env2, op)
            continue
        if t in NEW_RECORD_TYPES:  # 0.12.0
            errs += _check_new_record(env2, op)
            continue
        cur = current_value(env2, op)
        if cur is None:
            errs.append(f"{oid}: the field does not exist in the approved G2 output")
            continue
        for k, v in op["expect"].items():
            if not _same(cur.get(k), v):
                errs.append(f"{oid}: {k} is {cur.get(k)!r}, the proposal expected {v!r} (the run changed or the "
                            "proposal is for another state)")
        s = op["set"]
        if t == "assumption_evidence":
            bad = set(s) - set(ASSUMPTION_FIELDS)
            if bad:
                errs.append(f"{oid}: cannot set {sorted(bad)}")
            if "status" in s and s["status"] not in ASSUMPTION_STATUS:
                errs.append(f"{oid}: status must be one of {ASSUMPTION_STATUS}")
            if "mitigation_effectiveness" in s and s["mitigation_effectiveness"] not in MITIGATION:
                errs.append(f"{oid}: mitigation_effectiveness can only be recorded as {MITIGATION} here")
            if s.get("status") == "supported" and not s.get("evidence_ids", cur.get("evidence_ids")):
                errs.append(f"{oid}: 'supported' needs supporting evidence")
            old_ev = set(op["expect"].get("evidence_ids") or cur.get("evidence_ids") or [])
            new_ev = set(s.get("evidence_ids", old_ev))
            if new_ev - old_ev:
                errs.append(f"{oid}: a correction may remove supporting evidence, never add it: {sorted(new_ev - old_ev)}")
            counter = set(s.get("counter_evidence_ids") or [])
            if counter & new_ev:
                errs.append(f"{oid}: an evidence item cannot be both support and counter-evidence: {sorted(counter & new_ev)}")
            missing = sorted((counter | new_ev) - evidence_ids)
            if missing:
                errs.append(f"{oid}: evidence IDs not in the run: {missing}")
            ref = s.get("risk_ref")
            if ref:
                m = RISK_REF.match(ref)
                risks = [x for x in env2.get("negative_impacts") or [] if m and x.get("requirement_id") == m[1]]
                if not m or m[1] != op["requirement_id"] or not (1 <= int(m[2]) <= len(risks)):
                    errs.append(f"{oid}: risk_ref {ref!r} does not name a recorded negative impact of "
                                f"{op['requirement_id']}")
        elif t == "coverage_status":
            bad = set(s) - {"status", "gap"}
            if bad:
                errs.append(f"{oid}: cannot set {sorted(bad)}")
            if s.get("status") not in COVERAGE_STATUS:
                errs.append(f"{oid}: status must be one of {COVERAGE_STATUS}")
            if s.get("status") in ("partial", "unaddressed", "uncertain") and not (s.get("gap") or "").strip():
                errs.append(f"{oid}: a status below full needs the documented gap")
            if s.get("status") == "full" and cur.get("status") != "full":
                errs.append(f"{oid}: this path never upgrades coverage to full")
            if op.get("disposition") not in (None, *DISPOSITIONS):
                errs.append(f"{oid}: disposition must be one of {DISPOSITIONS} or absent")
            if op.get("disposition") and not op.get("disposition_basis"):
                errs.append(f"{oid}: disposition needs disposition_basis (the recorded human decision it rests on)")
        elif t == "spec_item_source":
            bad = set(s) - {"source", "basis"}
            if bad:
                errs.append(f"{oid}: cannot set {sorted(bad)} (the value of a specification item is the design team's)")
            if s.get("source") not in SPEC_SOURCES:
                errs.append(f"{oid}: source must be one of {SPEC_SOURCES}")
            if s.get("source") == "design_derivation" and not (s.get("basis") or cur.get("basis") or "").strip():
                errs.append(f"{oid}: a design derivation needs its basis")
        elif t == "relation_strength":
            if s.get("strength") not in REL_SCALE:
                errs.append(f"{oid}: strength must be one of {REL_SCALE}")
            if s.get("strength") and s.get("strength") != cur.get("strength") and _note(env2, op["requirement_id"],
                                                                                        op["need_id"]) is None \
                    and not s.get("note"):
                errs.append(f"{oid}: no relation note to carry the new reason (a new link needs note_if_new)")
            if s.get("strength") == 0 and cur.get("strength") and not (s.get("reason") or "").strip():
                errs.append(f"{oid}: setting a positive cell to 0 (assessed: no positive relation) needs its reason")
            if s.get("note"):
                missing = sorted(set(s["note"].get("evidence_ids") or []) - evidence_ids)
                if missing:
                    errs.append(f"{oid}: note evidence IDs not in the run: {missing}")
        elif t == "dr_detail":  # 0.11.0
            bad = set(s) - set(DR_DETAIL_FIELDS)
            if bad:
                errs.append(f"{oid}: cannot set {sorted(bad)} (only {DR_DETAIL_FIELDS}; never relations, links, evidence)")
            vc = s.get("verification_criteria")
            if vc is not None and (not isinstance(vc, list) or not vc or not all(str(x).strip() for x in vc)):
                errs.append(f"{oid}: verification_criteria must be a non-empty list of observable criteria")
        elif t == "importance_k":  # 0.11.0
            if set(s) != {"score"}:
                errs.append(f"{oid}: importance_k sets only score")
            if isinstance(s.get("score"), bool) or s.get("score") not in (1, 2, 3, 4, 5):
                errs.append(f"{oid}: k must be an integer 1-5 (an unrated UR is never 0)")
            cons = op.get("consequences") or {}
            if not any(str(cons.get(d) or "").strip() for d in ("functional", "operational", "psychological_support")):
                errs.append(f"{oid}: k is argued from at least one consequence of the unmet need")
            missing = sorted(set(op.get("evidence_ids") or []) - evidence_ids)
            if missing or not op.get("evidence_ids"):
                errs.append(f"{oid}: evidence IDs missing or not in the run: {missing}")
    return errs


def _check_new_record(env2: dict, op: dict) -> list[str]:
    """v0.10.10 records. They change no G2 value; they must name existing URs / DRs and carry their content."""
    oid, t, errs, st = op["op_id"], op["type"], [], op.get("set") or {}
    drs = {r.get("requirement_id") for r in env2.get("requirements") or []}
    needs = {c.get("need_id") for c in env2.get("coverage") or []}
    for rid in [op.get("requirement_id")] if op.get("requirement_id") else []:
        if rid not in drs:
            errs.append(f"{oid}: {rid} is not a DR of the approved G2 output")
    for nid in [op.get("need_id")] if op.get("need_id") else []:
        if nid not in needs:
            errs.append(f"{oid}: {nid} is not a UR of the approved G2 output")
    if t == "split_candidate":
        if not op.get("need_id"):
            errs.append(f"{oid}: split_candidate needs need_id (the parent UR)")
        if st.get("status") != "candidate_pending_review":
            errs.append(f"{oid}: a split is only recorded as a reviewable candidate (status candidate_pending_review); "
                        "it changes no UR, k or r")
        if not st.get("independent_objectives"):
            errs.append(f"{oid}: independent_objectives missing")
    elif t == "risk_record":
        if not op.get("requirement_id"):
            errs.append(f"{oid}: risk_record needs requirement_id")
        if st.get("level") not in ("none", "low", "material", "serious"):
            errs.append(f"{oid}: level must be none / low / material / serious")
    elif t == "coverage_track":
        if not op.get("need_id"):
            errs.append(f"{oid}: coverage_track needs need_id")
        for k in ("requirement_coverage", "technical_feasibility", "specification_completeness", "product_effectiveness"):
            if not st.get(k):
                errs.append(f"{oid}: {k} missing (the four tracks are kept apart)")
    elif t == "need_tension":
        if len(st.get("need_ids") or []) < 2:
            errs.append(f"{oid}: need_tension names at least two URs")
    return errs


def _check_conflict_state(env2: dict, op: dict) -> list[str]:
    oid, errs, s = op["op_id"], [], op.get("set") or {}
    a, _, b = str(op.get("pair") or "").partition("~")
    pairs = {tuple(sorted((r.get("requirement_a"), r.get("requirement_b")))) for r in env2.get("roof") or []
             if r.get("correlation") in ("weak_negative", "strong_negative")}
    if tuple(sorted((a, b))) not in pairs:
        errs.append(f"{oid}: {op.get('pair')} is not a negative roof pair of the approved G2 output")
    if s.get("state") not in CONFLICT_STATES:
        errs.append(f"{oid}: state must be one of {CONFLICT_STATES}")
    if s.get("state") == "resolved":
        for k in ("resolution", "priority_rule"):
            if not str(s.get(k) or "").strip():
                errs.append(f"{oid}: a resolved conflict needs {k} (confirming it exists is not resolving it)")
        for k in ("trigger_conditions", "acceptance_criteria"):  # R08: triggers and observable acceptance criteria
            if not s.get(k):
                errs.append(f"{oid}: a resolved conflict states {k} (R08)")
    return errs


# ------------------------------------------------------------------------------------------------ apply
def _describe(op) -> str:
    s = op.get("set") or {}
    if op["type"] == "decision_record":
        return f"{op['decision_id']} 選 {op['option']}：{op['statement']}" + (
            f"（採用 {op['adopt']}）" if op.get("adopt") else "")
    if op["type"] == "mandatory_review_result":
        from .post_run_review import MR_OUTCOME_ZH
        return f"{op['review_id']} 覆核結果：{MR_OUTCOME_ZH.get(op.get('outcome'), op.get('outcome'))}" + (
            f"（條件 {len(s.get('conditions') or [])} 項）" if s.get("conditions") else "")
    if op["type"] == "assumption_evidence":
        parts = []
        if "counter_evidence_ids" in s:
            parts.append(f"反證 {', '.join(s['counter_evidence_ids'])}")
        if "evidence_ids" in s:
            parts.append(f"支持證據 {', '.join(s['evidence_ids']) or '無'}")
        if "status" in s:
            parts.append(f"狀態 {s['status']}")
        if "mitigation_effectiveness" in s:
            parts.append(f"緩解成效 {s['mitigation_effectiveness']}")
        if "assumption" in s:
            parts.append("假設文字改寫")
        return f"{op['requirement_id']} 設計假設 #{op['assumption_index']}：" + "、".join(parts)
    if op["type"] == "spec_item_source":
        return f"{op['requirement_id']} 規格「{op['item']}」來源 {op['expect'].get('source')} → {s.get('source')}"
    if op["type"] == "coverage_status":
        return f"{op['need_id']}{('（' + op['aspect_id'] + '）') if op.get('aspect_id') else ''} 覆蓋 → {s['status']}，記錄缺口"
    if op["type"] == "dr_detail":
        return f"{op['requirement_id']} 轉譯鏈欄位 {'、'.join(sorted(s))} 修訂"
    if op["type"] == "importance_k":
        return f"{op['need_id']} 重要度 k {op['expect'].get('score')} → {s.get('score')}"
    if op["type"] in NEW_RECORD_TYPES:
        who = op.get("requirement_id") or op.get("need_id") or "、".join(s.get("need_ids") or [])
        zh = {"split_candidate": "拆分候選（待審，不改 UR／k／r）", "risk_record": "風險篩查紀錄",
              "coverage_track": "覆蓋四軌紀錄", "need_tension": "需求矛盾紀錄"}[op["type"]]
        return f"{who} {zh}"
    if op["type"] == "conflict_state":
        return f"衝突 {op['pair']} 狀態 → {s.get('state')}" + (f"（{s.get('priority_rule')}）" if s.get("priority_rule") else "")
    return f"{op['requirement_id']}×{op['need_id']} 強度 {op['expect'].get('strength')} → {s['strength']}"


def apply_ops(env2: dict, ops: list, decision_ref: str, correction_id: str) -> tuple[dict, list]:
    env = copy.deepcopy(env2)
    env["uncertainties"] = list(env.get("uncertainties") or [])
    log = []
    for op in ops:
        s = op.get("set") or {}
        changed = not is_applied(env2, op)
        if op["type"] in RECORD_TYPES:
            log.append({"op_id": op["op_id"], "type": op["type"], "decision_id": op["decision_id"], "changed": False,
                        "what": _describe(op) + "（只記錄決定，不改 G2 欄位）"})
            continue
        if op["type"] == "assumption_evidence":
            a = _assumption(env, op["requirement_id"], op["assumption_index"])
            for k, v in s.items():
                a[k] = v
            a["correction_ref"] = decision_ref
        elif op["type"] == "coverage_status":
            c = _coverage(env, op["need_id"], op.get("aspect_id"))
            c.update({k: v for k, v in s.items()})
        elif op["type"] == "spec_item_source":
            _spec(env, op["requirement_id"], op["item"]).update({k: v for k, v in s.items()})
        elif op["type"] == "dr_detail":
            _dd(env, op["requirement_id"]).update({k: v for k, v in s.items()})
        elif op["type"] == "importance_k":
            pass  # k is not a G2 output field: plan() writes the new human importance record and recomputes
        else:
            rel = _relation(env, op["requirement_id"], op["need_id"])
            if s["strength"] != rel.get("strength"):
                rel["strength"] = s["strength"]
                if "direction" in rel:
                    rel["direction"] = "positive" if s["strength"] else "none"
                note = _note(env, op["requirement_id"], op["need_id"])
                if note is None and s.get("note"):
                    env.setdefault("relation_notes", []).append(
                        {"requirement_id": op["requirement_id"], "need_id": op["need_id"],
                         "reason": s.get("reason"), **s["note"], "correction_ref": decision_ref})
                elif note is not None and s.get("reason"):
                    note["reason"] = s["reason"]
        if changed:
            env["uncertainties"].append(ENGINE_NOTE.format(ref=decision_ref, rid=correction_id, what=_describe(op)))
        log.append({"op_id": op["op_id"], "type": op["type"], "decision_id": op["decision_id"], "changed": changed,
                    "what": _describe(op) if changed else _describe(op) + "（研究者維持原值）"})
    env["post_run_correction"] = {"correction_id": correction_id, "decision_ref": decision_ref, "log": log}
    return env, log


def fidelity(base: dict, new: dict, ops: list) -> list[str]:
    """Undo exactly the decided fields on the corrected output: the result must equal the base byte for byte (the
    engine note and the correction block aside)."""
    probe = copy.deepcopy(new)
    probe.pop("post_run_correction", None)
    n0 = len(base.get("uncertainties") or [])
    added = (probe.get("uncertainties") or [])[n0:]
    if any(not str(u).startswith("[engine] 研究者事後更正") for u in added):
        return ["uncertainties gained a line that is not the engine's correction note"]
    probe["uncertainties"] = (probe.get("uncertainties") or [])[:n0]
    if "uncertainties" not in base:
        probe.pop("uncertainties", None)
    ref = copy.deepcopy(base)
    ref.pop("post_run_correction", None)
    for op in ops:
        if op["type"] in RECORD_TYPES:
            continue
        if op["type"] == "assumption_evidence":
            a, b = _assumption(probe, op["requirement_id"], op["assumption_index"]), \
                _assumption(ref, op["requirement_id"], op["assumption_index"])
            for k in ASSUMPTION_FIELDS:
                if k in b:
                    a[k] = b[k]
                else:
                    a.pop(k, None)
        elif op["type"] == "coverage_status":
            a, b = _coverage(probe, op["need_id"], op.get("aspect_id")), _coverage(ref, op["need_id"], op.get("aspect_id"))
            for k in op["set"]:
                a[k] = b.get(k)
        elif op["type"] == "spec_item_source":
            a, b = _spec(probe, op["requirement_id"], op["item"]), _spec(ref, op["requirement_id"], op["item"])
            for k in op["set"]:
                a[k] = b.get(k)
        elif op["type"] == "dr_detail":
            a, b = _dd(probe, op["requirement_id"]), _dd(ref, op["requirement_id"])
            for k in op["set"]:
                if k in b:
                    a[k] = b[k]
                else:
                    a.pop(k, None)
        elif op["type"] == "importance_k":
            continue
        else:
            r1, r0 = _relation(probe, op["requirement_id"], op["need_id"]), _relation(ref, op["requirement_id"], op["need_id"])
            r1["strength"] = r0.get("strength")
            if "direction" in r0:
                r1["direction"] = r0["direction"]
            n1, n0 = _note(probe, op["requirement_id"], op["need_id"]), _note(ref, op["requirement_id"], op["need_id"])
            if n1 is not None and n0 is not None:
                n1["reason"] = n0.get("reason")
            elif n1 is not None and n0 is None:
                probe["relation_notes"] = [x for x in probe["relation_notes"] if x is not n1]
                if not probe["relation_notes"] and "relation_notes" not in ref:
                    probe.pop("relation_notes")
    if canonical_json(probe) != canonical_json(ref):
        return ["the corrected G2 output differs from the approved one outside the decided fields"]
    return []


# ------------------------------------------------------------------------------------------------ recalculation
def recalc(case_id: str, basis: dict, new_env: dict, decision: dict | None, k_over: dict | None = None,
           new_importance: list | None = None) -> dict:
    """h / Q from the corrected relations (and, 0.11.0, corrected k) with the pinned formulas; S is unchanged (no
    SOC input is touched); the three rankings are recomputed only when a relation value or a k changed."""
    from .agents.domain import build_prioritization
    c2, c3, pri = basis["calc2"], basis["calc3"], basis["pri"]
    k0 = {r["need_id"]: r["score"] for r in c2["importance_used"]}
    k = dict(k0, **(k_over or {}))
    k_changed = sorted(n for n in k if k[n] != k0.get(n))
    by = {r["requirement_id"]: r for r in new_env["requirements"]}
    rel = {}
    for rid in c2["active_requirement_ids"]:
        given = {x["need_id"]: x.get("strength") for x in by[rid].get("relations") or []}
        for nid in c2["need_ids"]:
            if given.get(nid) is not None:
                rel[(nid, rid)] = given[nid]
    old = {(x["need_id"], x["requirement_id"]): x["strength"] for x in c2["relations_used"]}
    changed_cells = sorted(f"{r}|{n}" for (n, r) in set(old) | set(rel) if old.get((n, r)) != rel.get((n, r)))
    out = {"relations_changed": changed_cells, "k_changed": k_changed, "qfd_changed": bool(changed_cells or k_changed),
           "soc_changed": False, "formula_module_sha256": scoring.PINNED_SHA256}
    h = scoring.decimal_inputs_calculator().qfd_importance(k, c2["active_requirement_ids"], rel)  # 0.31.0
    q = scoring.minmax_qfd(h)
    out["h_identical"] = all(integ._close(h[d], c2["h"].get(d)) for d in h)
    out["q_identical"] = all(integ._close(q[d], c2["q"].get(d)) for d in q)
    if not changed_cells and not k_changed:
        return out
    used = [{"need_id": a, "requirement_id": b, "strength": v} for (a, b), v in sorted(rel.items())]
    imp_used = list(c2["importance_used"])
    if k_changed:
        newer = {r["need_id"]: r for r in new_importance or []}
        imp_used = [newer.get(r["need_id"], r) for r in imp_used]
    calc2 = dict(c2, relations_used=used, h=h, q=q, qfd_only_rank=scoring.qfd_only_ranks(q), importance_used=imp_used,
                 input_hash=sha256_obj({"needs": c2["need_ids"], "k": k, "relations": used}))
    built = build_prioritization(case_id, q, c3["s"], pri["integration_weights"], decision)
    new_rows = {r["requirement_id"]: r for r in built["prioritization"]["requirements"]}
    diffs = []
    for r in pri["requirements"]:
        n = new_rows[r["requirement_id"]]
        if any(r[f] != n[f] for f in ("qfd_only_rank", "multiplicative_rank", "weighted_additive_rank")) or \
                not integ._close(r["qfd_normalized"], n["qfd_normalized"]):
            diffs.append({"requirement_id": r["requirement_id"],
                          "h": [c2["h"][r["requirement_id"]], h[r["requirement_id"]]],
                          "q": [r["qfd_normalized"], n["qfd_normalized"]],
                          "m": [r["step12_multiplicative_joint_strength"], n["step12_multiplicative_joint_strength"]],
                          "p": [r["step13_weighted_additive_score"], n["step13_weighted_additive_score"]],
                          "m_rank": [r["multiplicative_rank"], n["multiplicative_rank"]],
                          "p_rank": [r["weighted_additive_rank"], n["weighted_additive_rank"]],
                          "qfd_rank": [r["qfd_only_rank"], n["qfd_only_rank"]]})
    hmin, hmax = min(h.values()), max(h.values())
    out.update(calc2=calc2, prioritization=built["prioritization"], final_selection=built["final_selection"],
               ranking_changes=diffs,
               anchors={"h_min": hmin, "h_max": hmax, "min": sorted(d for d in h if h[d] == hmin),
                        "max": sorted(d for d in h if h[d] == hmax)})
    return out


# ------------------------------------------------------------------------------------------------ judgments
def judgments_citing(env2: dict, soc: dict | None, ops: list) -> list[dict]:
    """Every stored judgment (relation note, roof item, negative impact, conflict, SOC rating rationale) that cites the
    evidence an operation moves, or that sits on a changed relation cell. Deterministic list; the reading of each is
    the proposal's (and the researcher's) - the engine only proves the list is complete."""
    moved, cells = set(), set()
    for op in ops:
        if op["type"] == "assumption_evidence":
            moved |= set(op["set"].get("counter_evidence_ids") or [])
        if op["type"] == "relation_strength":
            cells.add((op["requirement_id"], op["need_id"]))
    out = []
    for x in env2.get("relation_notes") or []:
        if moved & set(x.get("evidence_ids") or []) or (x["requirement_id"], x["need_id"]) in cells:
            out.append({"ref": f"relation_notes {x['requirement_id']}|{x['need_id']}", "kind": "QFD",
                        "cites": sorted(moved & set(x.get("evidence_ids") or []))})
    for x in env2.get("roof") or []:
        if moved & set(x.get("evidence_ids") or []):
            out.append({"ref": f"roof {x['requirement_a']}~{x['requirement_b']}", "kind": "QFD roof",
                        "cites": sorted(moved & set(x["evidence_ids"]))})
    for i, x in enumerate(env2.get("negative_impacts") or []):
        if moved & set(x.get("evidence_ids") or []):
            out.append({"ref": f"negative_impacts {x['requirement_id']}", "kind": "risk",
                        "cites": sorted(moved & set(x["evidence_ids"]))})
    for x in env2.get("conflicts") or []:
        hit = sorted(e for e in moved if e in str(x))
        if hit:
            out.append({"ref": "conflicts " + str(x)[:40], "kind": "G2 conflict", "cites": hit})
    for x in (soc or {}).get("dimension_rationales") or []:
        if moved & set(x.get("evidence_ids") or []):
            out.append({"ref": f"stage3/soc {x['requirement_id']} {x['dimension']}", "kind": "SOC",
                        "cites": sorted(moved & set(x["evidence_ids"]))})
    for x in (soc or {}).get("assessments") or []:
        if moved & set(x.get("evidence_ids") or []):
            out.append({"ref": f"stage3/soc {x['requirement_id']} assessment", "kind": "SOC",
                        "cites": sorted(moved & set(x["evidence_ids"]))})
    for x in (soc or {}).get("conflicts") or []:
        hit = sorted(e for e in moved if e in str(x))
        if hit:
            out.append({"ref": "stage3/soc conflicts " + str(x)[:40], "kind": "SOC conflict", "cites": hit})
    return out


# ------------------------------------------------------------------------------------------------ plan / preview
class OverlayView:
    """Read-only view of a run with some keys answered by in-memory versions appended after the stored ones."""

    def __init__(self, base, extra: dict | None = None):
        self.base, self.extra = base, {k: list(v) for k, v in (extra or {}).items()}
        self.run_dir = getattr(base, "run_dir", None)  # engine 0.11.0: evaluation-mode resolution

    def add(self, key, payload):
        self.extra.setdefault(key, []).append(payload)
        return self.latest_version(key)

    def latest_version(self, key):
        n = self.base.latest_version(key) or 0
        tot = n + len(self.extra.get(key, []))
        return tot or None

    def get_entry(self, key, version=None):
        n = self.base.latest_version(key) or 0
        ex = self.extra.get(key, [])
        if version is None:
            version = n + len(ex) if (n or ex) else None
        if version is None:
            return None
        if version > n:
            return {"payload": ex[version - n - 1], "version": version, "created_at": None}
        return self.base.get_entry(key, version)

    def get(self, key, version=None):
        e = self.get_entry(key, version)
        return e["payload"] if e else None


def plan(view, run_info: dict, doc: dict, approve, relations, reviewer: dict | None = None,
         review_outcomes=None) -> dict:
    """Every write of the correction, computed on an overlay of `view` (nothing is written here). Raises
    CorrectionError when an operation does not fit the run or the re-check does not pass."""
    ap2, ap4 = current_approval(view, "G2"), current_approval(view, "G4")
    st = view.get("workflow/state") or {}
    if not ap2 or st.get("status") != "completed":
        raise CorrectionError("a post-run correction needs a completed run with a current G2 approval")
    if (doc.get("base") or {}).get("run_id") not in (None, run_info["run_id"]):
        raise CorrectionError(f"the proposal is for run {doc['base']['run_id']}, not {run_info['run_id']}")
    req_ref = ap2["requirements_ref"]
    env2 = view.get(req_ref["key"], req_ref["version"])
    basis0 = integ.state_basis(view)
    k_now = {r["need_id"]: r["score"] for r in (basis0.get("calc2") or {}).get("importance_used") or []}
    env2k = dict(env2, _k_now=k_now)  # 0.11.0: importance_k reads the approved k; never written
    ops = select_ops(doc, approve, relations, env2k, review_outcomes)
    evidence = {e["evidence_id"] for e in view.get("input/evidence") or []}
    errs = check_ops(env2k, ops, evidence)
    if errs:
        raise CorrectionError("correction refused:\n- " + "\n- ".join(errs))
    for op in ops:
        op["changes_value"] = not is_applied(env2k, op)  # False: the researcher keeps the recorded value
    from . import evaluation_mode as em
    simulated = em.is_simulated_decision(reviewer or {})
    if simulated and not em.for_run(run_info, view)["mode"] == em.DEVELOPMENT:
        raise CorrectionError("a SIMULATED development decision is accepted only on a DEVELOPMENT run (a development "
                              "run or a pilot sandbox); a FORMAL run needs the actual person's decision")
    before = integ.current_integrity(view, run_info)
    basis = integ.state_basis(view)
    ov = OverlayView(view)
    dv = (view.latest_version(DECISION_KEY) or 0) + 1
    decision_ref = f"{DECISION_KEY}@v{dv}"
    record = {"correction_id": doc["correction_id"], "proposal_sha256": doc.get("_sha256"),
              "decision": "post_run_correction", "decided_at": (reviewer or {}).get("decided_at") or "(preview)",
              "reviewer_id": (reviewer or {}).get("reviewer_id"), "reviewer_role": (reviewer or {}).get("reviewer_role"),
              "channel": "cli", "approved_op_ids": [op["op_id"] for op in ops],
              "not_approved_op_ids": [op["op_id"] for op in doc["operations"] if op["op_id"] not in {o["op_id"] for o in ops}],
              "operations": ops, "base_refs": {"requirements": req_ref, "approved_G2_version": view.latest_version("approved/G2"),
                                                "approved_G4_version": view.latest_version("approved/G4")},
              "base_revision_id": (doc.get("base") or {}).get("revision_id"),
              "prepared_by": doc.get("prepared_by"), "judgment_review": doc.get("judgment_review") or [],
              **({"simulated_decision": True,
                  "simulated_note": "SIMULATED development decision (DEVELOPMENT mode): tests the correction workflow; "
                                    "never a person's decision or approval"} if simulated else {}),
              "note": ("具名覆核者的強制覆核結果；只記錄，不改 G2 欄位。" if ops and all(
                  o["type"] == "mandatory_review_result" for o in ops) else
                  "研究者的事後更正決定；只套用列出的欄位，由引擎直接套用，不執行模型或提示。")}
    ov.add(DECISION_KEY, record)
    new_env, log = apply_ops(env2, ops, decision_ref, doc["correction_id"])
    problems = fidelity(env2, new_env, ops) + [f"schema: {e}" for e in handoff.validate("stage2/requirements", new_env)]
    if problems:
        raise CorrectionError("correction refused:\n- " + "\n- ".join(problems))
    req_v = ov.add("stage2/requirements", new_env)
    decision = view.get("human/method_decision")
    k_ops = [op for op in ops if op["type"] == "importance_k" and op["changes_value"]]
    new_imp = []
    for op in k_ops:  # 0.11.0: a decided k is a new human importance record (earlier records stay)
        new_imp.append({"need_id": op["need_id"], "score": op["set"]["score"], "provenance": "human_entry",
                        "score_source": "human_reviewed", "review_status": "human_override",
                        "rater_role": (reviewer or {}).get("reviewer_role"), "rated_at": (reviewer or {}).get("decided_at"),
                        "evidence_ids": list(op.get("evidence_ids") or []), "rationale": op.get("rationale"),
                        "ai_candidate_score": op.get("ai_candidate_score"),
                        "review_note": ("SIMULATED development decision (not a person's rating); " if simulated else "")
                        + "consequences: " + "; ".join(f"{d}: {v}" for d, v in (op.get("consequences") or {}).items() if v),
                        "source_or_protocol": f"post_run_correction {decision_ref} ({doc['correction_id']}/{op['op_id']})"})
    if new_imp:
        from .schema import validate_named
        for r in new_imp:
            e = validate_named("importance_record", r)
            if e:
                raise CorrectionError(f"importance record invalid: {e}")
        ov.add("human/importance", list(view.get("human/importance") or []) + new_imp)
    rc = recalc(run_info["case_id"], basis, new_env, decision, {op["need_id"]: op["set"]["score"] for op in k_ops},
                new_imp)
    calc_ref = ap2["calc_ref"]
    writes = [("human", DECISION_KEY, record), ("qfd_translator", "stage2/requirements", new_env)]
    if new_imp:
        writes.append(("human", "human/importance", ov.get("human/importance")))
    ap4_new = None
    if rc["qfd_changed"]:
        calc_v = ov.add("stage2/qfd_calc", dict(rc["calc2"], requirements_ref={"key": "stage2/requirements",
                                                                               "version": req_v}))
        calc_ref = {"key": "stage2/qfd_calc", "version": calc_v}
        pri_v = ov.add("stage4/prioritization", rc["prioritization"])
        writes += [("deterministic_calculator", "stage2/qfd_calc", ov.get("stage2/qfd_calc")),
                   ("prioritizer", "stage4/prioritization", rc["prioritization"])]
        fin_ref = None
        if rc["final_selection"] is not None:
            fin_v = ov.add("stage4/final_selection", rc["final_selection"])
            writes.append(("prioritizer", "stage4/final_selection", rc["final_selection"]))
            fin_ref = {"key": "stage4/final_selection", "version": fin_v}
        if ap4:
            ap4_new = dict(ap4, prioritization_ref={"key": "stage4/prioritization", "version": pri_v},
                           **({"final_selection_ref": fin_ref} if fin_ref else {}),
                           post_run_correction={"decision_ref": decision_ref,
                                                "prior_approval_version": view.latest_version("approved/G4"),
                                                "note": "排序依既有公式與已記錄的方法決策重算；方法決策本身未變。"})
    recheck_v = (view.latest_version(RECHECK_KEY) or 0) + 1
    ap2_new = dict(ap2, requirements_ref={"key": "stage2/requirements", "version": req_v}, calc_ref=calc_ref,
                   post_run_correction={"decision_ref": decision_ref, "recheck_ref": f"{RECHECK_KEY}@v{recheck_v}",
                                        "prior_approval_version": view.latest_version("approved/G2"),
                                        "note": "G2 核准沿用原 Gate 決定與豁免；此版本只換成研究者更正後的 G2 輸出。"})
    # 0.11.0: the corrected approval stores the fingerprints of the corrected content (computed on the overlay), so a
    # later change is detected; G3 / G4, approved on the earlier content, become stale and are re-validated in order
    from . import dependency
    ap2_new["dependency_fingerprints"] = dependency.approval_fingerprints(ov, "G2", ap2_new)
    if simulated:
        ap2_new["simulated_decision"] = True
    ov.add("approved/G2", ap2_new)
    if ap4_new:
        ov.add("approved/G4", ap4_new)
    after = integ.current_integrity(ov, run_info)
    red_before = {(f["code"], f["subject"]) for f in before["findings"] if f["class"] == integ.RED}
    red_after = {(f["code"], f["subject"]) for f in after["findings"] if f["class"] == integ.RED}
    calc_bad = [f for f in after["findings"] if f["code"].startswith("IC_CALC") or f["code"] == "IC_UNASSESSED_DR_RANKED"]
    # 0.11.0: G3 / G4 approved on the earlier content are stale by design after a decided G2 change; they are
    # re-validated in dependency order (revalidation.py), never carried over. A stale G1 / G2 still fails the re-check.
    downstream = sorted(x for x in red_after - red_before if x[0] == "IC_GATE_STALE" and x[1] in ("gate:G3", "gate:G4"))
    new_red = sorted(red_after - red_before - set(downstream))
    cited = judgments_citing(env2, basis.get("soc"), ops)
    recheck = {"gate_id": "G2", "kind": "post_run_recheck", "checked_at": now_iso(), "decision_ref": decision_ref,
               "correction_id": doc["correction_id"], "base_requirements_ref": req_ref,
               "corrected_requirements_ref": {"key": "stage2/requirements", "version": req_v},
               "fidelity": "only the decided fields changed", "schema": "valid",
               "operations": log,
               "calculation": {k: v for k, v in rc.items() if k not in ("calc2", "prioritization", "final_selection")},
               "judgments_citing_moved_evidence": cited,
               "judgment_review": doc.get("judgment_review") or [],
               "integrity_before": before["counts"], "integrity_after": after["counts"],
               "new_red_findings": [list(x) for x in new_red], "calc_findings_after": [f["code"] for f in calc_bad],
               "downstream_stale_to_revalidate": [x[1].split(":")[1] for x in downstream],
               # R13 (v0.10.10-dev): only what the changed items affect is invalidated; the rest is preserved
               "r13_expected_invalidation": rules_v01010.invalidation(rules_v01010.op_change_kinds(ops)),
               "r13_gates_after": {g["gate"]: g["state"] for g in dependency.gate_validity(ov)},
               "decision": "pass" if not new_red and not calc_bad else "blocked",
               "note": "Historical gate reports are not rewritten; this re-check covers the corrected G2 output."}
    if recheck["decision"] != "pass":
        raise CorrectionError(f"post-run re-check did not pass: new red findings {new_red}, calc {recheck['calc_findings_after']}")
    writes += [("quality_checker", RECHECK_KEY, recheck), ("coordinator", "approved/G2", ap2_new)]
    if ap4_new:
        writes.append(("coordinator", "approved/G4", ap4_new))
    ov.add(RECHECK_KEY, recheck)
    return {"writes": writes, "recheck": recheck, "calc": rc, "ops": ops, "record": record, "overlay": ov,
            "integrity_after": after}


def preview(run_dir, proposal_path, approve=None, relations=None, review_file=None, review_outcomes=None) -> dict:
    """Read-only: what the correction would change, recompute and re-check, and how the shared registry, the analysis
    status (current rule) and the proposed release criteria would read afterwards. review_file: a draft review to
    read the state with (default: the run's own post_run_review.json). Nothing is written anywhere."""
    from . import issue_registry, post_run_review, release_criteria
    run_dir = Path(run_dir)
    info = read_json(run_dir / "run.json")
    doc = load_proposal(proposal_path)
    review = post_run_review.load_path(review_file) if review_file else post_run_review.load(run_dir)
    v = integ.ReadOnlyView(run_dir)
    try:
        ic0 = integ.current_integrity(v, info)
        reg0 = issue_registry.build_registry(v, ic0, review)
        an0 = integ.analysis_status(v, ic0, reg0, review)
        p = plan(v, info, doc, approve, relations,
                 {"reviewer_id": "(預覽，未提交)", "reviewer_role": "(預覽)", "decided_at": "(preview)"},
                 review_outcomes)
        reg = issue_registry.build_registry(p["overlay"], p["integrity_after"], review)
        an = integ.analysis_status(p["overlay"], p["integrity_after"], reg, review)

        def state(r, a, ic, view_):
            rc = release_criteria.evaluate(ic, r, review, a, release_criteria.context_from_view(view_, review))
            return {"registry_counts": r["counts"], "open_red": r["open_red"], "open_yellow": r["open_yellow"],
                    "triage_counts": r.get("triage_counts"), "categories": {k: len(x) for k, x in r["categories"].items() if x},
                    "analysis_status": a["analysis_status"], "analysis_rule": a["rule"], "analysis_label": a["label_zh"],
                    "blocked_reasons": a["blocked_reasons"], "partial_reasons": a["partial_reasons"],
                    "release_criteria_preview": {"would_be_status": rc["would_be_status"], "failed": rc["failed"],
                                                 "criteria": [{k: c[k] for k in ("id", "status", "open_count",
                                                                                 "open_items")}
                                                              for c in rc["criteria"]]}}
        return {"run_id": info["run_id"], "correction_id": doc["correction_id"], "proposal_sha256": doc["_sha256"],
                "review_id": (review or {}).get("review_id"), "applied_op_ids": [op["op_id"] for op in p["ops"]],
                "recheck": p["recheck"], "keys_written_on_submit": [f"{k} ({a})" for a, k, _ in p["writes"]],
                "before": state(reg0, an0, ic0, v), "after": state(reg, an, p["integrity_after"], p["overlay"]),
                "note": "preview only: nothing was written; the source run is unchanged"}
    finally:
        v.close()


# ------------------------------------------------------------------------------------------------ submit
def target_dir(source: Path, suffix: str) -> Path:
    if not re.fullmatch(r"PRC-\d{8}-\d{2}", suffix or ""):
        raise CorrectionError("--suffix must look like PRC-20261119-01")
    return source.parent / f"{source.name.split('__')[0]}__{suffix}"


def submit(source_run_dir, proposal_path, approve, relations, reviewer_id: str, reviewer_role: str, suffix: str,
           review_file=None, review_outcomes=None) -> dict:
    """The researcher's decision: copy the source run to <run>__<suffix>, record the decision and apply it there.
    The source run is opened read-only and never written."""
    from .execlog import ExecutionLog
    from .memory import SharedMemory
    source = Path(source_run_dir).resolve()
    if not (reviewer_id or "").strip() or not (reviewer_role or "").strip():
        raise CorrectionError("a correction is a person's decision: --reviewer-id and --reviewer-role are required")
    if reviewer_role.lower().startswith("claude") or reviewer_id.lower().startswith("claude"):
        raise CorrectionError("the drafting assistant cannot submit the researcher's decision")
    # 0.11.0: reviewer_role simulated_* = a SIMULATED development decision; plan() refuses it outside DEVELOPMENT mode
    info = read_json(source / "run.json")
    doc = load_proposal(proposal_path)
    reviewer = {"reviewer_id": reviewer_id, "reviewer_role": reviewer_role, "decided_at": now_iso()}
    v = integ.ReadOnlyView(source)
    try:
        p = plan(v, info, doc, approve, relations, reviewer, review_outcomes)  # all checked before any copy
    finally:
        v.close()
    dest = target_dir(source, suffix)
    if dest.exists():
        raise CorrectionError(f"{dest} exists; choose another --suffix")
    review_src = Path(review_file) if review_file else None
    if review_src is not None:
        from . import post_run_review
        post_run_review.validate(json.loads(review_src.read_text(encoding="utf-8")))
    shutil.copytree(source, dest, ignore=shutil.ignore_patterns("exports", "export_checks", "__pycache__"))
    try:
        rj = read_json(dest / "run.json")
        if (rj.get("backend") or {}).get("tasks_dir"):
            rj["backend"]["tasks_dir"] = str(dest / "agent_tasks")
        (dest / "run.json").write_text(json.dumps(rj, ensure_ascii=False, indent=1), encoding="utf-8")
        if review_src is not None:
            shutil.copyfile(review_src, dest / "post_run_review.json")
        log = ExecutionLog(dest / "execution_log.jsonl", info["run_id"], info["condition_id"], info["case_id"])
        mem = SharedMemory(dest / "memory.sqlite", info["case_id"], info["condition_id"], info["run_id"], log=log)
        try:
            refs = {}
            for actor, key, payload in p["writes"]:
                ver = mem.put(actor, info["case_id"], key, None, payload,
                              evidence_ids=sorted({e for r in payload.get("requirements") or [] if isinstance(r, dict)
                                                   for e in r.get("evidence_ids") or []})
                              if key == "stage2/requirements" else ())
                refs[key] = ver
            dref = f"{DECISION_KEY}@v{refs[DECISION_KEY]}"
            log.event("human_input_recorded", gate_id="G2", reviewer_role=reviewer_role, decision="post_run_correction",
                      original_output_ref=f"stage2/requirements@v{p['record']['base_refs']['requirements']['version']}",
                      corrected_output_ref=f"stage2/requirements@v{refs['stage2/requirements']}",
                      details={"decision_ref": dref, "correction_id": doc["correction_id"],
                               "approved_op_ids": p["record"]["approved_op_ids"], "reviewer_id": reviewer_id,
                               "source_run_dir": source.name})
            log.event("post_run_correction_applied", gate_id="G2", agent_id="qfd_translator", status="applied",
                      details={"provenance": "engine_applied_human_decision (no model or prompt ran)",
                               "decision_ref": dref, "refs": refs, "operations": p["recheck"]["operations"]})
            log.event("post_run_recheck", gate_id="G2", agent_id="quality_checker", status=p["recheck"]["decision"],
                      details={"ref": f"{RECHECK_KEY}@v{refs[RECHECK_KEY]}",
                               "calculation": p["recheck"]["calculation"],
                               "integrity_before": p["recheck"]["integrity_before"],
                               "integrity_after": p["recheck"]["integrity_after"]})
        finally:
            mem.close()
    except Exception:
        shutil.rmtree(dest, ignore_errors=True)  # a half-written copy is never left behind
        raise
    return {"source_run_dir": str(source), "corrected_run_dir": str(dest), "run_id": info["run_id"],
            "decision_ref": f"{DECISION_KEY}@v{refs[DECISION_KEY]}", "refs": refs,
            "applied_op_ids": p["record"]["approved_op_ids"], "recheck": p["recheck"]["decision"],
            "qfd_changed": p["calc"]["qfd_changed"], "ranking_changes": p["calc"].get("ranking_changes") or []}


# ------------------------------------------------------------------------------------------------ registry support
def applied_ops(view) -> list[dict]:
    """Every operation of every recorded correction decision, with whether the current approved G2 output holds it."""
    n = view.latest_version(DECISION_KEY) or 0
    if not n:
        return []
    ap2 = current_approval(view, "G2")
    env2 = view.get(ap2["requirements_ref"]["key"], ap2["requirements_ref"]["version"]) if ap2 else {}
    if ap2:  # 0.11.0: importance_k is verified against the k of the current approved calculation
        c2 = view.get(ap2["calc_ref"]["key"], ap2["calc_ref"]["version"]) or {}
        env2 = dict(env2, _k_now={r["need_id"]: r["score"] for r in c2.get("importance_used") or []})
    rechecks = {}
    for rv in range(1, (view.latest_version(RECHECK_KEY) or 0) + 1):
        rc = view.get(RECHECK_KEY, rv) or {}
        rechecks[rc.get("decision_ref")] = (f"{RECHECK_KEY}@v{rv}", rc.get("decision"))
    out = []
    for dv in range(1, n + 1):
        rec = view.get(DECISION_KEY, dv) or {}
        ref = f"{DECISION_KEY}@v{dv}"
        for op in rec.get("operations") or []:
            rk = rechecks.get(ref) or (None, None)
            out.append({**op, "correction_id": rec.get("correction_id"), "decision_ref": ref,
                        "simulated_decision": bool(rec.get("simulated_decision")),
                        "reviewer_id": rec.get("reviewer_id"), "reviewer_role": rec.get("reviewer_role"),
                        "decided_at": rec.get("decided_at"), "recheck_ref": rk[0], "recheck": rk[1],
                        "verified": bool(env2) and rk[1] == "pass" and is_applied(env2, op),
                        "changed_value": bool(op.get("changes_value", True)), "superseded_by": None})
    # 0.9.5: an earlier operation on a field that a later recorded and verified operation changed again is superseded
    # (kept in the record, never shown as a failed correction, never used as the current decision)
    for i, op in enumerate(out):
        if op["type"] in RECORD_TYPES or op["verified"]:
            continue
        later = [x for x in out[i + 1:] if x["verified"] and x["type"] == op["type"] and _field_key(x) == _field_key(op)]
        if later:
            op["superseded_by"] = f"{later[-1]['correction_id']}/{later[-1]['op_id']}"
    return out


def _field_key(op: dict) -> tuple:
    return (op.get("requirement_id"), op.get("need_id"), op.get("assumption_index"), op.get("aspect_id"), op.get("item"))


def recorded_decisions(ops: list) -> dict:
    """0.9.5: decision_id -> the latest verified decision_record (the researcher's current choice)."""
    out = {}
    for op in ops:
        if op.get("type") == "decision_record" and op.get("verified"):
            out[op["decision_id"]] = op
    return out


def recorded_reviews(ops: list) -> dict:
    """0.9.5: review_id -> the latest verified mandatory_review_result (submitted by its named reviewer)."""
    out = {}
    for op in ops:
        if op.get("type") == "mandatory_review_result" and op.get("verified"):
            out[op["review_id"]] = op
    return out


def human_decision(op: dict) -> dict:
    return {"request_id": op["correction_id"], "decision": f"post_run_correction:{op['op_id']}",
            "reviewer_role": op.get("reviewer_role"), "reviewer_id": op.get("reviewer_id"),
            "decided_at": op.get("decided_at"), "rationale": op.get("rationale"), "instruction": op["decision_ref"]}


def excerpt(d: dict) -> str:
    return "；".join(f"{k}={v}" for k, v in d.items() if k != "correction_ref")[:300]
