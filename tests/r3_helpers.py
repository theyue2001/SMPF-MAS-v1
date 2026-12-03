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


def v2_assessments(pk) -> dict:
    """Engine 0.27.0 (R3-CANDIDATE-RULES-v2): the checker's default answers to `inputs.r3_v2.assessment_items` - every
    segment supported, connectives without a claim, no criterion-only wording, a redesign not judged substantive,
    a researcher's decline acceptable. Tests change them through `edit`."""
    out = {"segment_assessments": [], "criterion_wording": [], "redesign_assessments": [],
           "scope_decline_assessments": []}
    for it in ((pk.get("inputs") or {}).get("r3_v2") or {}).get("assessment_items") or []:
        t, iid = it["type"], it["item_id"]
        if t == "segment":
            out["segment_assessments"].append({"item_id": iid, "verdict": "supports", "reason": "synthetic"})
        elif t == "connective":
            out["segment_assessments"].append({"item_id": iid, "verdict": "no_claim", "reason": "synthetic"})
        elif t == "criterion_wording":
            out["criterion_wording"].append({"item_id": iid, "criterion_only_segments": [], "reason": "synthetic"})
        elif t == "redesign":
            out["redesign_assessments"].append({
                "item_id": iid, "verdict": "not_substantive", "addressed_reasons": [], "changed_elements": [],
                "old_vs_new": [], "need_effect": {"text": "synthetic", "evidence_ids": []},
                "residual_risk_comparison": "synthetic", "same_assumption": None, "removed_capability_confirmed": []})
        elif t == "scope_decline":
            out["scope_decline_assessments"].append({
                "item_id": iid, "verdict": "decline_acceptable", "reason": "synthetic",
                "conditions": {"core_requirement_unaffected": True, "gap_recorded_accurately": True,
                               "no_unacceptable_material_risk": True, "evidence_and_reviews_satisfied": True}})
        elif t in V3_DEFAULT:  # engine 0.29.0 (v3, D-17)
            key, verdict = V3_DEFAULT[t]
            out.setdefault(key, []).append({"item_id": iid, "verdict": verdict, "reason": "synthetic",
                                            **({"current_segment": ""} if t == "prior_claim" else {})})
    if "+GOV3" in (pk.get("handbook_rules") or ""):  # a v3 packet's contract lists the four v3 answers
        for key, _ in V3_DEFAULT.values():
            out.setdefault(key, [])
    return out


# engine 0.29.0: v3 defaults - an earlier claim removed, an inference reasonable, the coverage still full, a removed
# counterevidence justified. Tests change them through `edit`.
V3_DEFAULT = {"prior_claim": ("prior_claim_assessments", "removed"),
              "inference": ("inference_assessments", "reasonable"),
              "coverage_effect": ("coverage_effect_assessments", "full"),
              "counterevidence_removed": ("counterevidence_removal_assessments", "justified")}


def v2_text_maps(pk, out) -> None:
    """Engine 0.27.0: one supported segment per UR (and sub-aspect) quoting the start of its first cited evidence."""
    texts = {e["evidence_id"]: e.get("text") or "" for e in (pk.get("inputs") or {}).get("evidence") or []}
    needs = {n["need_id"]: n for n in out.get("needs") or []}

    def one(text, eids):
        eid = next((e for e in eids if texts.get(e)), None)
        return [{"segment": text, "kind": "supported", "evidence_id": eid, "quote": (texts.get(eid) or "")[:6],
                 "basis": None, "basis_evidence_ids": []}]
    for d in out.get("ur_details") or []:
        n = needs.get(d.get("need_id")) or {}
        d["r3_text_map"] = one(n.get("text") or "", n.get("evidence_ids") or [])
        for sa in d.get("sub_aspects") or []:
            sa["r3_text_map"] = one(sa.get("text") or "", sa.get("evidence_ids") or n.get("evidence_ids") or [])


def answer(folder, pk, n_urs=None, edit=None):
    """The v0.10.8 synthetic answer plus the R3 method audit fields (engine 0.17.0, R3 B5) when the packet is an R3
    packet: one direct-support link per cited evidence item, non-core URs, reasonable design derivations, no conflict.
    `edit(task, out)` may change the answer before it is returned (negative tests)."""
    from tests.test_v0108 import answer as answer_v0108
    task = pk["task"]
    v2 = "+GOV2" in (pk.get("handbook_rules") or "")
    if task == "self_check":  # engine 0.18.0 (R3 B6): A's own check; nothing wrong unless `edit` says so
        out = {"stage": pk["inputs"]["stage"], "findings": [], "status": "completed",
               "checklist_results": [{"item_id": i["item_id"], "verdict": "ok"} for i in pk["inputs"]["checklist"]]}
        if v2:
            out["r3_v2_assessments"] = v2_assessments(pk)
        if edit is not None:
            edit(task, out)
        return out
    if task == "semantic_qc":  # engine 0.20.1 (R3 C): every R3 B1 gate has an independent QC round (R3_03)
        out = {"gate_id": pk["inputs"]["gate_id"], "findings": [], "reviewed_subjects": [], "status": "completed",
               "checklist_results": [{"item_id": c["item_id"], "verdict": "ok"}
                                     for c in pk["inputs"].get("checklist") or []]}
        if v2:
            out["r3_v2_assessments"] = v2_assessments(pk)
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
        if v2 and task == "structure_needs":  # engine 0.27.0: R-8 text maps
            v2_text_maps(pk, out)
    if edit is not None:
        edit(task, out)
    return out
