"""Engine 0.42.0: rule BUD1 - independent revision budget per gate, and a final quality check that never spends revision
budget (researcher's confirmed B1 governance rules of 2026-12-16, DEVELOPMENT, B1 only, opt-in; config key
`r3_stage_budget: "BUD1"`).

What it changes (and nothing else):

  1. STAGE BUDGETS. Content-revision rounds by gate: G1 at most 6, G2 at most 6, G3 at most 2, G4 0 (no LLM content
     revision); the whole run at most 14. Each gate uses its own allowance: an unused round of one gate is never moved to
     another, and the old run-wide 10 round limit and the 12 round hard ceiling no longer block this configuration
     (run limit = run hard ceiling = 14 = 6 + 6 + 2). The one-per-gate researcher extension of the older rule is not
     offered: the gate limit is the gate's hard ceiling. The window, per-concern, state-entry, S1 / S2 / S3 / T02 and T03
     (cycle) safe stops are the existing C-8 / D04 rules, unchanged.
  2. QUALITY CHECK AND REVISION BUDGET ARE SEPARATE. A semantic quality check never counts as a revision round (the gate
     history only counts versions that came from a return). The LAST version of a stage always gets its required quality
     check: when the revision stops (budget, hard ceiling or a safe stop) and the current version has no completed review
     yet, the gate runs that review once first and then decides again - without a further revision. What the review finds
     is recorded under the existing rules; a general open finding is carried forward as before, a mandatory block (safety,
     privacy, accessibility, evidence support, non-waivable) is never released by an exhausted budget; it goes to a person.
  3. G3 / G4. G3 keeps the existing return path with its 2 rounds (counted in the run total); a G3 revision never writes a
     user's rating (the consensus store is not an agent output). G4 is deterministic program work: it has 0 content
     revision rounds, and its program-error handling and numeric checks are unchanged.

It adds no agent, role, gate, check item, score, formula or threshold. A config without the key behaves exactly as
engine 0.41.0.
"""
from __future__ import annotations

CONFIG_KEY = "r3_stage_budget"
RULE_ID = "BUD1"
STAGE_CAPS = {"G1": 6, "G2": 6, "G3": 2, "G4": 0}
RUN_CAP = 14  # = sum of the gate allowances; also the hard ceiling of the run
FINAL_QC_KEY = "final_qc"  # run state: {"<gate>@v<version>": {"requested_at": ..., "reason": ...}}


def enabled(config: dict | None) -> bool:
    return (config or {}).get(CONFIG_KEY) == RULE_ID


def applies(run, gate: str | None = None) -> bool:
    """B1 only (condition A has its own revision budget and never reads this key)."""
    return enabled(run.ctx.config) and run.ctx.condition_id == "B1" and (gate is None or gate in STAGE_CAPS)


def enabled_tag(config: dict | None) -> bool:
    return enabled(config)


def param_override(config: dict | None) -> dict:
    """Overrides of r3_audit.params(): per-gate caps; run limit and run ceiling 14; the gate ceiling equals its cap."""
    if not enabled(config):
        return {}
    return {"stage_caps": dict(STAGE_CAPS), "budget_gate": max(STAGE_CAPS.values()),
            "budget_gate_max": max(STAGE_CAPS.values()), "budget_run": RUN_CAP, "budget_run_max": RUN_CAP,
            "budget_extension_rounds": 0}


def cap_of(config: dict | None, gate: str) -> int | None:
    return STAGE_CAPS.get(gate) if enabled(config) else None


def used(st: dict, gate: str) -> int:
    """Content-revision rounds a gate has used (G1 / G2: the C-8 history; G3 / G4: the generic return counter)."""
    if gate in ("G1", "G2"):
        hist = ((st.get("gov") or {}).get(gate) or {}).get("history") or []
        return len([h for h in hist if h.get("origin") != "initial"])
    return int((st.get("stage_budget_used") or {}).get(gate, 0))


def note_return(st: dict, gate: str) -> None:
    """A G3 / G4 content revision round was started (the generic return path)."""
    if gate in ("G3", "G4"):
        su = st.setdefault("stage_budget_used", {})
        su[gate] = int(su.get(gate, 0)) + 1


def extra_run_rounds(st: dict) -> int:
    """Rounds outside the G1 / G2 histories that count towards the run total (G3 + G4)."""
    su = st.get("stage_budget_used") or {}
    return int(su.get("G3", 0)) + int(su.get("G4", 0))


def snapshot(config: dict | None, st: dict) -> dict:
    """Descriptive: allowance and use of every gate (for requests, reports and the replay)."""
    return {"rule": RULE_ID, "gate_caps": dict(STAGE_CAPS), "run_cap": RUN_CAP,
            "used": {g: used(st, g) for g in STAGE_CAPS},
            "unused_not_transferable": {g: max(0, STAGE_CAPS[g] - used(st, g)) for g in STAGE_CAPS}}


def final_qc_key(gate: str, version) -> str:
    return f"{gate}@v{version}"


def final_qc_needed(run, st: dict, gate: str, qc) -> dict | None:
    """When the revision of `gate` stops and the CURRENT output has no completed semantic review: the record to store so that
    the gate runs the review once before it decides again. None = nothing to do (not BUD1 / no QC configured / the review is
    done / already requested for this version / nothing to review)."""
    if not applies(run, gate) or not run.ctx.config.get("semantic_qc"):
        return None
    keys = getattr(qc, "SEMANTIC_KEYS", {})
    if gate not in keys:
        return None
    entry = qc.mem.get_entry(keys[gate])
    if entry is None:
        return None
    from .agents.quality import empty_stage_output
    if empty_stage_output(entry["payload"]):
        return None
    ver = entry.get("version")
    k = final_qc_key(gate, ver)
    if k in (st.get(FINAL_QC_KEY) or {}):
        return None  # the one final review of this version was already requested: never a loop
    rec = qc.mem.get(f"gate/{gate}/semantic_qc")
    ref = qc._review_subject(gate, entry)[0]
    if rec and rec.get("subject_ref") == ref and rec.get("status") == "completed":
        return None
    return {"key": k, "gate": gate, "version": ver}
