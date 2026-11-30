"""SIMULATED k_i fill for condition A in a pilot SANDBOX (development pilot only; fix branch of engine 0.11.3).

Why: condition A has no human channel by design (OD-13), so a UR whose AI k candidate is `needs_review` stays without k
and A fails at stage 2 (`importance_missing`, OD-12). That failure is A's result and the formal run keeps it. To exercise
A's stage 2-4 on the same data in DEVELOPMENT, a forked copy (never the parent) may receive labelled SIMULATED k values.

Value rule (no randomness, nothing invented): for each UR that still has no k, the agent's own AI candidate score is
taken UNCHANGED - the same value condition B's `importance_review accept` takes. Only a candidate that carries a
valid integer 1-5 score, valid evidence and a rationale (state `flagged` in importance.assess) is eligible; an abstained,
invalid or absent candidate is never filled - the whole operation is refused and nothing is written.

What this is not: not a person's rating, not validated, not a G2 review, not a formal result; no human channel is added
to A. The records live in `sandbox_simulated_importance.json` (hash-signed) and are read only by A's own stage-2
calculation when the run is a sandbox; they are labelled in `stage2/qfd_calc.importance_used`
(provenance `ai_candidate_simulated_fill`) and raise a fairness flag. Formulas, weights, ranking policy, agent
authority and semantic QC are untouched.
"""
from __future__ import annotations

import random
from pathlib import Path

from . import ENGINE_VERSION, evaluation_mode, importance
from .execlog import ExecutionLog
from .sandbox import SandboxError, _sha256, core_hashes, read as read_sandbox, verify_log
from .util import now_iso, read_json, sha256_obj, write_json

FILE = "sandbox_simulated_importance.json"
SCHEMA = "smpf-sandbox-simulated-importance/1"
GENERATOR = "ai_candidate_unchanged_v1"
GENERATOR_RANDOM = "uniform_int_1_5_seeded_v1"  # only for a UR with NO usable AI candidate, only with an explicit seed
GENERATOR_COMBINED = GENERATOR + "+" + GENERATOR_RANDOM
GENERATOR_DECISION = "RD-SIMK-FALLBACK-20261130"  # docs/DECISION_REGISTER_SUPPLEMENT.md
# Scope limit of that decision: NOT for the handbook v0.11 R3 / Experiment 2 v0.5-R3 flow (k and SOC come only from real
# target-user consensus there; simulated values are labelled development fixtures only, refused in formal mode).
PROVENANCE = importance.PROV_SIM_FILL
PROVENANCE_RANDOM = importance.PROV_SIM_RANDOM
REVIEW_STATUS = importance.REVIEW_SIM_FILL
LABEL = ("SIMULATED k (DEVELOPMENT pilot sandbox, condition A): the agent's own AI candidate score, taken unchanged. "
         "Not a person's rating, not validated, not a G2 review, not a research or design result.")


LABEL_RANDOM = ("SIMULATED k (DEVELOPMENT pilot sandbox, condition A): a seeded random draw (uniform integer 1-5) for a UR "
                "that has no usable AI candidate score. No evidence, not an AI estimate, not a person's rating, not "
                "validated, not a G2 review, not a research or design result.")


def signature(records: list, generator: str = GENERATOR) -> str:
    return sha256_obj({"generator": generator, "records": records})[:16]


def _records_for(br, fallback_seed: int | None = None) -> tuple[list, list]:
    """(eligible records, blocked [(need_id, state, problems)]) for the URs that still lack k in A's stage-2 calculation."""
    from .agents.domain import QFDTranslator
    from .workflow import ai_importance_records
    from . import evidence as ev
    ctx, v = br.ctx, br.v
    needs = QFDTranslator(ctx, "single_llm")._needs()
    qualified = {r["need_id"] for r in ai_importance_records(ctx, v, needs)}
    user_rated = {r["need_id"] for r in v.get("input/importance_records") or []}
    human = {r["need_id"] for r in v.get("human/importance") or []}
    entry = v.get_entry("stage2/importance")
    if entry is None:
        raise SandboxError("refused: the run has no stage2/importance proposals")
    usable = {e["evidence_id"] for e in (v.get("input/evidence") or [])
              if ev.usable_for_analysis(e, ctx.authorization)[0]}
    by_id = {n["need_id"]: n for n in needs}
    offered = {e for n in needs for e in n.get("evidence_ids") or []}
    from . import rules_v0108
    res = importance.assess(entry["payload"], list(by_id), by_id, usable & offered, user_rated,
                            rules_v0108.is_v0108(ctx.config))
    ref = {"key": "stage2/importance", "version": entry["version"]}
    rv = importance.rubric_version_of(entry["payload"])
    recs, blocked = [], []
    for nid in by_id:
        if nid in qualified or nid in user_rated or nid in human:
            continue
        a = res["per_need"].get(nid) or {"state": "absent", "problems": [], "proposal": None}
        if a["state"] != "flagged":
            blocked.append((nid, a["state"], list(a["problems"])[:3], a.get("proposal"), ref, rv))
            continue
        r = importance.record_from_proposal(a["proposal"], PROVENANCE, ref, REVIEW_STATUS, rubric_version=rv)
        r["ai_candidate_score"] = a["proposal"]["candidate_score"]
        r["simulated"] = True
        r["review_note"] = LABEL
        recs.append(r)
    if blocked and fallback_seed is not None:
        # researcher chat authorisation 2026-11-30: "k可以用模擬值". Only a UR with no usable AI candidate is drawn; a valid
        # candidate is still taken unchanged. Fixed order (UR id), one draw per such UR, explicit seed, no default.
        rng = random.Random(int(fallback_seed))
        for nid, state, problems, proposal, pref, prv in sorted(blocked, key=lambda b: b[0]):
            cand = (proposal or {}).get("candidate_score")
            recs.append({"need_id": nid, "score": rng.randint(1, 5),
                         "source_or_protocol": f"SIMULATED seeded draw ({GENERATOR_RANDOM}, seed {int(fallback_seed)}); "
                                               "no AI candidate used",
                         "provenance": PROVENANCE_RANDOM, "score_source": importance.SCORE_SOURCE_SIM_RANDOM,
                         "review_status": REVIEW_STATUS, "rater_role": None, "rated_at": None, "evidence_ids": [],
                         "rationale": None, "proposal_ref": pref, "rubric_version": prv,
                         "ai_candidate_score": cand if importance.is_valid_score(cand) else None,
                         "candidate_state": state, "simulated": True, "simulated_seed": int(fallback_seed),
                         "review_note": LABEL_RANDOM})
        blocked = []
    return recs, [b[:3] for b in blocked]


def apply(sandbox_dir, *, decision_id: str, approved_by: str, purpose: str, approver_role: str = "researcher",
          fallback_seed: int | None = None) -> dict:
    """Fill the missing k of a FAILED condition-A sandbox with labelled simulated values and re-open its stage 2."""
    from .baseline import BaselineRun, is_baseline_run
    sandbox_dir = Path(sandbox_dir).resolve()
    rec = read_sandbox(sandbox_dir)
    if rec is None:
        raise SandboxError(f"refused: {sandbox_dir} is not a pilot sandbox; simulated k is never applied to a formal run")
    if approver_role != "researcher":
        raise SandboxError("refused: the fill is applied on a researcher's decision (approver_role must be 'researcher')")
    for name, val in (("decision_id", decision_id), ("approved_by", approved_by), ("purpose", purpose)):
        if not (val or "").strip():
            raise SandboxError(f"refused: {name} is required (traceable to a recorded decision)")
    if (sandbox_dir / ".lock").exists():
        raise SandboxError("refused: the sandbox is being advanced by another process (.lock present)")
    info = read_json(sandbox_dir / "run.json")
    cfg = info.get("config") or {}
    if info.get("condition_id") != "A" or not is_baseline_run(sandbox_dir):
        raise SandboxError("refused: only condition A needs (and receives) a simulated k fill; B has the G2 importance review")
    if cfg.get("evaluation_mode") != evaluation_mode.DEVELOPMENT or cfg.get("formal_evaluation"):
        raise SandboxError("refused: simulated values exist in DEVELOPMENT mode only (config evaluation_mode must be "
                           "DEVELOPMENT and not formal_evaluation)")
    if (sandbox_dir / FILE).exists():
        raise SandboxError("refused: a simulated k fill is already applied in this sandbox")
    st = read_json(sandbox_dir / "baseline_state.json")
    if st.get("status") != "failed" or "importance_missing" not in str(st.get("error")):
        raise SandboxError("refused: the sandbox's run is not a condition-A run that failed with importance_missing "
                           f"(status {st.get('status')!r}, error {str(st.get('error'))[:120]!r})")
    br = BaselineRun.open(sandbox_dir)
    recs, blocked = _records_for(br, fallback_seed)
    if blocked:
        raise SandboxError("refused: these URs have no usable AI candidate score (abstained, invalid or absent); nothing "
                           f"is invented and nothing was written (an explicit --fallback-seed, under the researcher's "
                           f"decision, would fill them with labelled seeded draws): {blocked}")
    generator = GENERATOR_COMBINED if any(r["provenance"] == PROVENANCE_RANDOM for r in recs) else GENERATOR
    if not recs:
        raise SandboxError("refused: no UR lacks k; nothing to fill")
    core_before = core_hashes(sandbox_dir)
    doc = {"schema": SCHEMA, "kind": "sandbox_simulated_importance", "sandbox_dir": str(sandbox_dir),
           "parent_run_id": rec["parent_run_id"], "decision_id": decision_id.strip(), "approved_by": approved_by.strip(),
           "approver_role": approver_role, "purpose": purpose.strip(), "applied_at": now_iso(),
           "engine_version": ENGINE_VERSION, "generator": generator, "label": LABEL, "records": recs,
           "fallback_seed": fallback_seed if generator == GENERATOR_COMBINED else None,
           "generator_decision": GENERATOR_DECISION if generator == GENERATOR_COMBINED else None,
           "random_need_ids": [r["need_id"] for r in recs if r["provenance"] == PROVENANCE_RANDOM],
           "need_ids": [r["need_id"] for r in recs], "signature": signature(recs, generator),
           "previous_failure": {"failed_stage": st.get("failed_stage"), "error": st.get("error")},
           "simulated": True, "not_a_person_rating": True, "not_validated": True, "not_formal_evaluation": True}
    write_json(sandbox_dir / FILE, doc)
    # re-open the failed step only: the failure stays in the log (run_failed) and in the state as previous_failure
    st2 = dict(st, status="running", previous_failure={"failed_stage": st.get("failed_stage"), "error": st.get("error")})
    st2.pop("failed_stage", None)
    st2.pop("error", None)
    write_json(sandbox_dir / "baseline_state.json", st2)
    log = ExecutionLog(sandbox_dir / "execution_log.jsonl", info["run_id"], info["condition_id"], info["case_id"])
    log.event("sandbox_simulated_importance_applied", reviewer_role=approver_role, status="pilot_only",
              details={"decision_id": doc["decision_id"], "approved_by": doc["approved_by"], "purpose": doc["purpose"],
                       "need_ids": doc["need_ids"], "scores": {r["need_id"]: r["score"] for r in recs},
                       "generator": generator, "signature": doc["signature"], "file_sha256": _sha256(sandbox_dir / FILE),
                       "random_need_ids": doc["random_need_ids"], "fallback_seed": doc["fallback_seed"],
                       "previous_failure": doc["previous_failure"], "simulated": True,
                       "not_a_person_rating": True, "not_formal_evaluation": True})
    ok, problems = verify_log(sandbox_dir)
    if not ok:
        raise SandboxError(f"aborted check: the sandbox log no longer verifies: {problems[:3]}")
    return {"sandbox_dir": str(sandbox_dir), "decision_id": doc["decision_id"], "filled": doc["need_ids"],
            "scores": {r["need_id"]: r["score"] for r in recs}, "signature": doc["signature"],
            "generator": generator, "random_need_ids": doc["random_need_ids"], "core_before": core_before, "label": LABEL}


def load_for_run(run_dir, condition_id: str) -> list:
    """The simulated k records of a SANDBOX condition-A run (what A's stage-2 calculation adds), else []. A record file
    whose signature does not match its records is an error, never silently ignored or trusted."""
    run_dir = Path(run_dir)
    p = run_dir / FILE
    if not p.exists():
        return []
    if condition_id != "A" or read_sandbox(run_dir) is None:
        raise SandboxError(f"{p}: simulated k records exist only in a condition-A pilot sandbox")
    doc = read_json(p)
    recs = doc.get("records") or []
    gen = doc.get("generator")
    if doc.get("schema") != SCHEMA or gen not in (GENERATOR, GENERATOR_COMBINED) or doc.get("signature") != signature(recs, gen):
        raise SandboxError(f"{p}: signature mismatch; the simulated k records were altered")
    for r in recs:
        if r.get("simulated") is not True:
            raise SandboxError(f"{p}: record {r.get('need_id')} is not labelled simulated")
        if r.get("provenance") == PROVENANCE:
            if r.get("score") != r.get("ai_candidate_score"):
                raise SandboxError(f"{p}: record {r.get('need_id')} is not an unchanged, labelled AI candidate")
        elif r.get("provenance") == PROVENANCE_RANDOM and gen == GENERATOR_COMBINED:
            if not importance.is_valid_score(r.get("score")) or r.get("simulated_seed") != doc.get("fallback_seed"):
                raise SandboxError(f"{p}: record {r.get('need_id')} is not a labelled seeded draw")
        else:
            raise SandboxError(f"{p}: record {r.get('need_id')} has provenance {r.get('provenance')!r}")
    return recs
