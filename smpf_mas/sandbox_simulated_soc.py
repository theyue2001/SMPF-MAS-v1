"""SIMULATED SOC cells for condition A in a pilot SANDBOX (development pilot only; fix branch of engine 0.11.3).

Why: condition A has no human channel (OD-13), so a SOC cell its evaluator abstained on stays empty and A fails at
`stage3_calc` (`ratings_incomplete`). B1/B2 get labelled simulated values through the G3 rating review
(`simulate-soc`, RD-V0109-20261122). To exercise A's stage 3-4 in DEVELOPMENT, a forked copy (never the parent) may
receive the SAME generator's values for ONLY the abstained cells.

Rule: the generator is `simulate_soc.records_for_cells` (uniform_int_1_7_seeded, fixed cell order, explicit seed, no
default value). Only a cell whose dimension the agent left null is filled. If a DR is blocked for any other reason (no
assessment for an active DR, an `abstain` status with every dimension numeric, no approved SOC weights, the failure
not being `ratings_incomplete`, or the blocked DR set not being exactly the DRs with abstained cells) the operation
is refused and nothing is written.

What this is not: not evidence, not a participant's or person's rating, not a G3 review, not a formal result; no human
channel is added to A. Records live in `sandbox_simulated_soc.json` (signed), are read only by A's own stage-3
calculation in a sandbox, are labelled in `stage3/soc_calc` (`rating_provenance` source `simulated_sandbox_fill`,
`simulated_soc_fill`), pass `simulated_drs` to the robustness analysis and raise a fairness flag. Formulas, SOC weights,
ranking policy, agent authority and semantic QC are untouched.
"""
from __future__ import annotations

from pathlib import Path

from . import ENGINE_VERSION, calc, evaluation_mode, scoring, simulate_soc
from .execlog import ExecutionLog
from .sandbox import SandboxError, _sha256, core_hashes, read as read_sandbox, verify_log
from .util import now_iso, read_json, write_json

FILE = "sandbox_simulated_soc.json"
SCHEMA = "smpf-sandbox-simulated-soc/1"
GENERATOR_DECISION = "RD-V0109-20261122"
SOURCE = "simulated_sandbox_fill"
LABEL = ("SIMULATED SOC cells (DEVELOPMENT pilot sandbox, condition A): values of the seeded generator "
         f"{simulate_soc.GENERATOR} ({GENERATOR_DECISION}) for the cells the evaluator abstained on. Not evidence, not a "
         "person's or participant's rating, not a G3 review, not a research or design result.")


def _plan(br) -> tuple[list, dict, list]:
    """(abstained cells, details, active DR ids) of a failed condition-A run; SandboxError if any blocked DR is not
    explained by an abstained cell."""
    from .views import latest_weight_approval
    v = br.v
    env3, c2 = v.get("stage3/soc"), v.get("stage2/qfd_calc")
    if not env3 or not c2 or c2.get("status") != "ok":
        raise SandboxError("refused: the run has no stage3/soc output or no successful stage-2 calculation")
    active = list(c2["active_requirement_ids"])
    w = latest_weight_approval(v, "soc_weights")
    if w is None:
        raise SandboxError("refused: no approved SOC weights; the failure is not an abstention problem")
    probe = calc.compute_soc(env3["assessments"], active, w["weights"])
    if probe["status"] != "ratings_incomplete":
        raise SandboxError(f"refused: the SOC calculation is {probe['status']!r}, not ratings_incomplete")
    by_id = {a.get("requirement_id"): a for a in env3["assessments"] if isinstance(a, dict)}
    cells, why_blocked = [], []
    for rid in active:
        a = by_id.get(rid)
        if a is None:
            why_blocked.append((rid, "no assessment for this active DR"))
            continue
        nulls = [d for d in scoring.SOC_DIMS if (a.get("ratings") or {}).get(d) is None]
        if not nulls and a.get("status") == "abstain":
            why_blocked.append((rid, "status abstain with every dimension rated: nothing to fill"))
        cells += [(rid, d) for d in nulls]
    if why_blocked:
        raise SandboxError(f"refused: DR blocked for a reason other than an abstained cell; nothing is invented and "
                           f"nothing was written: {why_blocked[:10]}")
    if {r for r, _ in cells} != set(probe["missing"]):
        raise SandboxError("refused: the blocked DRs are not exactly the DRs with abstained cells "
                           f"(blocked {sorted(probe['missing'])[:10]})")
    if not cells:
        raise SandboxError("refused: no abstained SOC cell to fill")
    return cells, {"missing_drs": sorted(probe["missing"])}, active


def apply(sandbox_dir, *, decision_id: str, approved_by: str, purpose: str, seed: int,
          approver_role: str = "researcher") -> dict:
    """Fill the abstained SOC cells of a FAILED condition-A sandbox with labelled simulated values and re-open stage 3."""
    from .baseline import BaselineRun, is_baseline_run
    sandbox_dir = Path(sandbox_dir).resolve()
    rec = read_sandbox(sandbox_dir)
    if rec is None:
        raise SandboxError(f"refused: {sandbox_dir} is not a pilot sandbox; simulated SOC is never applied to a formal run")
    if approver_role != "researcher":
        raise SandboxError("refused: the fill is applied on a researcher's decision (approver_role must be 'researcher')")
    for name, val in (("decision_id", decision_id), ("approved_by", approved_by), ("purpose", purpose)):
        if not (val or "").strip():
            raise SandboxError(f"refused: {name} is required (traceable to a recorded decision)")
    if type(seed) is not int:
        raise SandboxError("refused: seed must be an explicit integer (no default value)")
    if (sandbox_dir / ".lock").exists():
        raise SandboxError("refused: the sandbox is being advanced by another process (.lock present)")
    info = read_json(sandbox_dir / "run.json")
    cfg = info.get("config") or {}
    if info.get("condition_id") != "A" or not is_baseline_run(sandbox_dir):
        raise SandboxError("refused: only condition A needs (and receives) this fill; B has the G3 rating review")
    if cfg.get("evaluation_mode") != evaluation_mode.DEVELOPMENT or cfg.get("formal_evaluation"):
        raise SandboxError("refused: simulated values exist in DEVELOPMENT mode only (config evaluation_mode must be "
                           "DEVELOPMENT and not formal_evaluation)")
    if (sandbox_dir / FILE).exists():
        raise SandboxError("refused: a simulated SOC fill is already applied in this sandbox")
    st = read_json(sandbox_dir / "baseline_state.json")
    if st.get("status") != "failed" or st.get("failed_stage") != "stage3" or "ratings_incomplete" not in str(st.get("error")):
        raise SandboxError("refused: the sandbox's run is not a condition-A run that failed at stage 3 with "
                           f"ratings_incomplete (status {st.get('status')!r}, stage {st.get('failed_stage')!r}, "
                           f"error {str(st.get('error'))[:120]!r})")
    br = BaselineRun.open(sandbox_dir)
    cells, _details, _active = _plan(br)
    recs, sources = simulate_soc.records_for_cells(cells, seed)
    core_before = core_hashes(sandbox_dir)
    doc = {"schema": SCHEMA, "kind": "sandbox_simulated_soc", "sandbox_dir": str(sandbox_dir),
           "parent_run_id": rec["parent_run_id"], "decision_id": decision_id.strip(), "approved_by": approved_by.strip(),
           "approver_role": approver_role, "purpose": purpose.strip(), "applied_at": now_iso(),
           "engine_version": ENGINE_VERSION, "generator": simulate_soc.GENERATOR, "generator_decision": GENERATOR_DECISION,
           "seed": seed, "sources": sources, "label": LABEL, "records": recs, "cells": len(recs),
           "requirement_ids": sorted({r["requirement_id"] for r in recs}),
           "signature": simulate_soc.signature_of(recs),
           "previous_failure": {"failed_stage": st.get("failed_stage"), "error": st.get("error")},
           "simulated": True, "not_a_person_rating": True, "not_validated": True, "not_formal_evaluation": True}
    write_json(sandbox_dir / FILE, doc)
    st2 = dict(st, status="running", previous_failure=doc["previous_failure"])
    st2.pop("failed_stage", None)
    st2.pop("error", None)
    write_json(sandbox_dir / "baseline_state.json", st2)
    log = ExecutionLog(sandbox_dir / "execution_log.jsonl", info["run_id"], info["condition_id"], info["case_id"])
    log.event("sandbox_simulated_soc_applied", reviewer_role=approver_role, status="pilot_only",
              details={"decision_id": doc["decision_id"], "approved_by": doc["approved_by"], "purpose": doc["purpose"],
                       "generator": doc["generator"], "generator_decision": GENERATOR_DECISION, "seed": seed,
                       "cells": doc["cells"], "requirement_ids": doc["requirement_ids"], "signature": doc["signature"],
                       "file_sha256": _sha256(sandbox_dir / FILE), "previous_failure": doc["previous_failure"],
                       "simulated": True, "not_a_person_rating": True, "not_formal_evaluation": True})
    ok, problems = verify_log(sandbox_dir)
    if not ok:
        raise SandboxError(f"aborted check: the sandbox log no longer verifies: {problems[:3]}")
    return {"sandbox_dir": str(sandbox_dir), "decision_id": doc["decision_id"], "cells": doc["cells"],
            "requirement_ids": doc["requirement_ids"], "seed": seed, "generator": doc["generator"],
            "signature": doc["signature"], "core_before": core_before, "label": LABEL}


def load_for_run(run_dir, condition_id: str) -> dict | None:
    """The signed simulated SOC document of a SANDBOX condition-A run, else None. A file whose signature or content does
    not match is an error, never silently ignored or trusted."""
    run_dir = Path(run_dir)
    p = run_dir / FILE
    if not p.exists():
        return None
    if condition_id != "A" or read_sandbox(run_dir) is None:
        raise SandboxError(f"{p}: simulated SOC records exist only in a condition-A pilot sandbox")
    doc = read_json(p)
    recs = doc.get("records") or []
    if (doc.get("schema") != SCHEMA or doc.get("generator") != simulate_soc.GENERATOR
            or doc.get("signature") != simulate_soc.signature_of(recs)):
        raise SandboxError(f"{p}: signature mismatch; the simulated SOC records were altered")
    for r in recs:
        if (r.get("basis") != "simulated" or r.get("dimension") not in scoring.SOC_DIMS
                or type(r.get("rating")) is not int or not 1 <= r["rating"] <= 7
                or not str(r.get("rationale") or "").lstrip().upper().startswith("SIMULATED")):
            raise SandboxError(f"{p}: record {r.get('requirement_id')}.{r.get('dimension')} is not a labelled "
                               "simulated 1-7 value")
    return doc


def reviews_of(doc: dict) -> dict:
    """{(rid, dimension): (record, 0)} in the shape soc_review.overlay / calc.compute_soc take."""
    return {(r["requirement_id"], r["dimension"]): (r, 0) for r in doc["records"]}


def label_result(c3: dict, doc: dict) -> dict:
    """Label A's stage-3 calculation output: which cells are simulated (the numbers are untouched)."""
    cells = sorted((r["requirement_id"], r["dimension"]) for r in doc["records"])
    prov = c3.get("rating_provenance")
    if prov:
        for rid, d in cells:
            if rid in prov and d in prov[rid]:
                prov[rid][d] = {"source": SOURCE, "review_ref": None, "simulated": True}
    c3["simulated_soc_fill"] = {"generator": doc["generator"], "generator_decision": doc["generator_decision"],
                                "seed": doc["seed"], "signature": doc["signature"], "decision_id": doc["decision_id"],
                                "cells": [f"{r}.{d}" for r, d in cells], "label": LABEL}
    return c3
