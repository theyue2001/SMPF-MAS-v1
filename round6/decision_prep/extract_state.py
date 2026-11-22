"""Round 6 decision prep: usage `extract_state.py [RUN_DIR [OUT.json]]` (default: the Round-5 final sandbox). Reads the run READ-ONLY and dump the current state the decision table quotes.
Nothing is written to any run."""
import json, sys
sys.path.insert(0, "/Users/adat/SMPF-MAS-v1")
from smpf_mas import integrity as integ, g2_audit, scoring
from smpf_mas.views import current_approval
R5 = sys.argv[1] if len(sys.argv) > 1 else "/Users/adat/SMPF-MAS-v1/runs/DEV2_AC_INTERVIEW8/PILOT_SANDBOX/RUN-20261121T080323-802c96-SBX-V01010-R5__PRC-20261122-02"
OUT_JSON = sys.argv[2] if len(sys.argv) > 2 else "state.json"
v = integ.ReadOnlyView(R5)
ev = {e["evidence_id"]: e for e in v.get("input/evidence")}
ap1, ap2, ap3, ap4 = (current_approval(v, g) for g in ("G1", "G2", "G3", "G4"))
env1 = v.get(ap1["needs_ref"]["key"], ap1["needs_ref"]["version"]); env2 = v.get(ap2["requirements_ref"]["key"], ap2["requirements_ref"]["version"])
c2 = v.get(ap2["calc_ref"]["key"], ap2["calc_ref"]["version"]); c3 = v.get(ap3["soc_ref"]["key"], ap3["soc_ref"]["version"]) if False else None
c3 = v.get(ap3["calc_ref"]["key"], ap3["calc_ref"]["version"]); pri = v.get(ap4["prioritization_ref"]["key"], ap4["prioritization_ref"]["version"])
kinfo = g2_audit._k_sources(v, c2)
approved = set(ap1["approved_need_ids"]); active = list(ap2["active_requirement_ids"])
ud = {d["need_id"]: d for d in env1["ur_details"]}
urs = [{"need_id": n["need_id"], "text": n["text"], "evidence_ids": n["evidence_ids"], "experience_level": n["experience_level"], "design_category": n["design_category"],
        "sub_aspects": [{k: a.get(k) for k in ("aspect_id", "text", "evidence_ids")} for a in (ud.get(n["need_id"]) or {}).get("sub_aspects") or []],
        "k": kinfo[n["need_id"]]["k"], "k_source": kinfo[n["need_id"]]["source"], "k_note": kinfo[n["need_id"]]["note"]} for n in env1["needs"] if n["need_id"] in approved]
det = {d["requirement_id"]: d for d in env2["dr_details"]}; reqs = {r["requirement_id"]: r for r in env2["requirements"]}
drs = [{"requirement_id": r, "text": reqs[r]["requirement_text"], "core_name": det[r].get("core_name"), "user_evidence_ids": (det[r].get("evidence_basis") or {}).get("user_evidence_ids"),
        "design_inference": (det[r].get("evidence_basis") or {}).get("design_inference"), "design_assumptions": det[r].get("design_assumptions"),
        "technical_assumptions": (det[r].get("evidence_basis") or {}).get("technical_assumptions"), "open_points": det[r].get("open_points"),
        "primary_need_ids": det[r].get("primary_need_ids"), "secondary_need_ids": det[r].get("secondary_need_ids")} for r in active]
rel = {f"{x['requirement_id']}|{x['need_id']}": x["strength"] for x in c2["relations_used"]}
rel_notes = {f"{n['requirement_id']}|{n['need_id']}": n for n in env2.get("relation_notes") or []}
roof = [{k: r.get(k) for k in ("requirement_a", "requirement_b", "correlation", "rationale", "evidence_ids", "status")} for r in env2["roof"]]
mv = {r["requirement_id"]: r for r in pri["requirements"]}
out = {"run_dir_name": R5.rsplit("/", 1)[1], "evidence": {k: {"participant_id": e.get("participant_id"), "text": e["text"], "location": e.get("source_location") or e.get("location")} for k, e in ev.items()},
       "urs": urs, "drs": drs, "relations": rel, "relation_notes": rel_notes, "roof": roof, "active": active,
       "ranking": {r: {"Q": c2["q"][r] if "q" in c2 else None, "S": c3["s"][r], "M": mv[r]["step12_multiplicative_joint_strength"], "rank_M": mv[r]["multiplicative_rank"]} for r in active},
       "calc_keys": list(c2)[:20], "pri_req_keys": list(pri["requirements"][0])}
v.close()
json.dump(out, open(OUT_JSON, "w"), ensure_ascii=False, indent=1)
print(len(out["evidence"]), len(urs), len(drs), len(rel), out["calc_keys"], out["pri_req_keys"])
print(list(out["evidence"].values())[0])
