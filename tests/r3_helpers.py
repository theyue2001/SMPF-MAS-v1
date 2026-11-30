"""Shared helpers for the R3 tests: drive a run through its user-consensus pauses with the registered DEVELOPMENT
generator (A7), through exactly the import path a person uses (consensus.import_file)."""
from smpf_mas import consensus
from smpf_mas.util import now_iso


def waiting(run) -> dict | None:
    st = run.state() if hasattr(run, "state") and not hasattr(run, "steps") else run.result()
    return st.get("waiting_user_rating") if st.get("status") == "waiting_user_rating" else None


def fill_consensus(run, seed: int = 808) -> dict:
    """Answer the run's open pending list with SIMULATED_USER_CONSENSUS and import it as the person would."""
    w = waiting(run)
    assert w, "the run is not waiting for user ratings"
    sim = consensus.simulate_file(run.ctx, run.run_dir, w["step"], seed, now_iso())
    return consensus.import_file(run.ctx, run.run_dir, sim["file"], "test-researcher", now_iso())


def answer(folder, pk, n_urs=None, edit=None):
    """The v0.10.8 synthetic answer plus the R3 method audit fields (engine 0.17.0, R3 B5) when the packet is an R3
    packet: one direct-support link per cited evidence item, non-core URs, reasonable design derivations, no conflict.
    `edit(task, out)` may change the answer before it is returned (negative tests)."""
    from tests.test_v0108 import answer as answer_v0108
    task = pk["task"]
    if task == "self_check":  # engine 0.18.0 (R3 B6): A's own check; nothing wrong unless `edit` says so
        out = {"stage": pk["inputs"]["stage"], "findings": [], "status": "completed",
               "checklist_results": [{"item_id": i["item_id"], "verdict": "ok"} for i in pk["inputs"]["checklist"]]}
        if edit is not None:
            edit(task, out)
        return out
    if task == "semantic_qc":  # engine 0.20.1 (R3 C): every R3 B1 gate has an independent QC round (R3_03)
        out = {"gate_id": pk["inputs"]["gate_id"], "findings": [], "reviewed_subjects": [], "status": "completed",
               "checklist_results": [{"item_id": c["item_id"], "verdict": "ok"}
                                     for c in pk["inputs"].get("checklist") or []]}
        if edit is not None:
            edit(task, out)
        return out
    if task in ("self_revise_needs", "self_revise_requirements"):  # a copy unless `edit` fixes something
        import copy as _copy
        out = _copy.deepcopy(pk["inputs"]["previous_output"])
        out.pop("revision_log", None)
        out.setdefault("scope_expansion_requests", [])
        out["revision_log"] = [{"issue_key": i["issue_key"], "applied": False, "note": "copy"}
                               for i in pk["inputs"]["issues"]]
        if edit is not None:
            edit(task, out)
        return out
    out = answer_v0108(folder, pk, n_urs=n_urs)
    if "+R3" in (pk.get("handbook_rules") or ""):
        if task == "structure_needs":
            out["evidence_links"] = [{"target_id": n["need_id"], "evidence_id": e, "role": "direct_support",
                                      "rationale": "the excerpt states the need"}
                                     for n in out["needs"] for e in n["evidence_ids"]]
            for d in out["ur_details"]:
                d["core_need"] = {"is_core": False, "basis": "not_core", "rationale": "synthetic: not a core need"}
            out["scope_expansion_requests"] = []
        elif task == "translate_qfd":
            out["evidence_links"] = [{"target_id": r["requirement_id"], "evidence_id": e, "role": "direct_support",
                                      "rationale": "the excerpt supports the behaviour"}
                                     for r in out["requirements"] for e in r["evidence_ids"]]
            for d in out["dr_details"]:
                r = next(x for x in out["requirements"] if x["requirement_id"] == d["requirement_id"])
                d["r3_assumption"] = {"assumption_class": "reasonable_design_derivation", "material": False,
                                      "material_basis": [], "rationale": "a reasoned response to an evidenced need",
                                      "supporting_evidence_ids": list(r["evidence_ids"]), "counterevidence_ids": [],
                                      "limitations": None, "risk": None, "validation_direction": None,
                                      "responsible_role": None, "timing": None}
            for c in out["coverage"]:
                c["improvement"] = None
            for x in out.get("negative_impacts") or []:
                x.setdefault("need_id", out["coverage"][0]["need_id"])
            out["dr_conflicts"] = []
            out["scope_expansion_requests"] = []
    if edit is not None:
        edit(task, out)
    return out
