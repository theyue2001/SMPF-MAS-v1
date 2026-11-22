"""Round 6 AUDIT 22 / 23: controlled changes on COPIES of the R5 final run (dependency recalculation, stale approvals, repeatability,
abnormal inputs). The R5 run is never touched; copies live in a scratch directory and are deleted afterwards."""
import json, shutil, sys, tempfile, subprocess, hashlib, copy
from pathlib import Path
sys.path.insert(0, "/Users/adat/SMPF-MAS-v1")
from smpf_mas import integrity as integ, dependency, evaluation_mode as em, revalidation, post_run_correction as prc, scoring
from smpf_mas.util import read_json
from smpf_mas.views import current_approval
SRC = Path("/Users/adat/SMPF-MAS-v1/runs/DEV2_AC_INTERVIEW8/PILOT_SANDBOX/RUN-20261121T080323-802c96-SBX-V01010-R5__PRC-20261122-02")
tmp = Path(tempfile.mkdtemp(prefix="r6inj_"))
res = {}
def states(d):
    v = integ.ReadOnlyView(d)
    try: return {g["gate"]: g["state"] for g in dependency.gate_validity(v)}
    finally: v.close()
def base_info(d):
    v = integ.ReadOnlyView(d)
    try:
        ap2 = current_approval(v, "G2"); c2 = v.get(ap2["calc_ref"]["key"], ap2["calc_ref"]["version"]); env2 = v.get(ap2["requirements_ref"]["key"], ap2["requirements_ref"]["version"])
        ks = {r["need_id"]: r["score"] for r in c2["importance_used"]}
        rel = {(x["need_id"], r["requirement_id"]): x["strength"] for r in env2["requirements"] for x in r.get("relations") or []}
        return ks, rel, env2
    finally: v.close()
def clone(label):
    d = tmp / label
    shutil.copytree(SRC, d, ignore=shutil.ignore_patterns("exports", "export_checks"))
    return d
try:
    ks, rel, env2 = base_info(SRC)
    res["baseline_states"] = states(SRC)
    # --- 22a: k change -> G2 + G4 only (G3 preserved)
    d = clone("k_change"); nid = next(n for n, k in ks.items() if k == 3)
    ev = next(n for n in json.load(open("/Users/adat/SMPF-MAS-v1/round6/audit/a01_evidence.json"))["table"] if nid in n["urs"])["evidence_id"]
    doc = {"schema": prc.SCHEMA, "correction_id": "R6-K", "prepared_by": "round6 injection", "base": {"run_id": read_json(d / "run.json")["run_id"]}, "relation_candidates": [],
           "operations": [{"op_id": "K1", "type": "importance_k", "decision_id": "R6-INJ", "need_id": nid, "expect": {"score": 3}, "set": {"score": 4},
                           "rationale": "round 6 controlled injection (copy only)", "evidence_ids": [ev], "consequences": {"functional": "controlled test"}}]}
    (tmp / "k.json").write_text(json.dumps(doc), encoding="utf-8")
    out = prc.submit(d, tmp / "k.json", ["K1"], [], "SIM-R6", "simulated_development_reviewer", "PRC-20261122-91")
    dk = Path(out["corrected_run_dir"]); res["k_change"] = {"target": f"{nid} 3->4", "states": states(dk), "qfd_changed": out["qfd_changed"]}
    # --- 22b: r change -> G2 + G4 only; pick a nonzero cell
    nz = next((n, r) for (n, r), s in sorted(rel.items()) if s == 3)
    doc = {"schema": prc.SCHEMA, "correction_id": "R6-R", "prepared_by": "round6 injection", "base": {"run_id": read_json(d / "run.json")["run_id"]},
           "operations": [{"op_id": "D0", "type": "decision_record", "decision_id": "PRR-D99", "option": "A", "statement": "round 6 controlled injection (copy only)", "rationale": "carrier for a relation decision"}], "relation_candidates": [{"requirement_id": nz[1], "need_id": nz[0], "decision_id": "R6-INJ", "basis": "indirect_reasonable_design_relationship",
                                                       "evidence_ids": [ev], "reason_if_changed": {"1": "round 6 controlled injection (copy only)"}}]}
    (tmp / "r.json").write_text(json.dumps(doc), encoding="utf-8")
    d2 = clone("r_change")
    out = prc.submit(d2, tmp / "r.json", ["D0"], [f"{nz[1]}|{nz[0]}=1"], "SIM-R6", "simulated_development_reviewer", "PRC-20261122-92")
    dr = Path(out["corrected_run_dir"]); res["r_change"] = {"target": f"{nz[1]}|{nz[0]} 3->1", "states": states(dr), "qfd_changed": out["qfd_changed"]}
    # --- 22c: DR semantic change -> G2 + G3(affected DR) + G4 review
    rid = "DR01"; det0 = next(x for x in env2["dr_details"] if x["requirement_id"] == rid)
    d3 = clone("dr_change")
    doc = {"schema": prc.SCHEMA, "correction_id": "R6-DR", "prepared_by": "round6 injection", "base": {"run_id": read_json(d3 / "run.json")["run_id"]}, "relation_candidates": [],
           "operations": [{"op_id": "D1", "type": "dr_detail", "decision_id": "R6-INJ", "requirement_id": rid, "expect": {"system_behavior": det0.get("system_behavior")},
                           "set": {"system_behavior": (det0.get("system_behavior") or "") + "（round 6 controlled change）"}, "rationale": "controlled injection (copy only)"}]}
    (tmp / "dr.json").write_text(json.dumps(doc), encoding="utf-8")
    out = prc.submit(d3, tmp / "dr.json", ["D1"], [], "SIM-R6", "simulated_development_reviewer", "PRC-20261122-93")
    ddr = Path(out["corrected_run_dir"]); v = integ.ReadOnlyView(ddr)
    res["dr_change"] = {"target": f"{rid}.system_behavior", "states": states(ddr), "changed_items_G3": dependency.changed_items(v, "G3")["drs"]}; v.close()
    # --- 22d: stale approvals cannot be reused: revalidation order enforced, claude role refused, current gates refuse revalidation
    try:
        revalidation.submit(ddr, "G4", reviewer_id="x", reviewer_role="simulated_development_reviewer", rationale="r"); res["order_enforced"] = False
    except revalidation.RevalidationError as e: res["order_enforced"] = str(e)[:80]
    try:
        revalidation.submit(ddr, "G3", reviewer_id="x", reviewer_role="claude_code", rationale="r"); res["claude_refused"] = False
    except revalidation.RevalidationError as e: res["claude_refused"] = str(e)[:80]
    try:
        revalidation.submit(SRC.parent / "nonexistent", "G3", reviewer_id="x", reviewer_role="simulated_development_reviewer", rationale="r")
    except Exception as e: res["missing_run_refused"] = type(e).__name__
    # --- 22e: SOC change -> G3 + G4 only: edit the human SOC review copy by direct memory append is not an allowed path;
    #         use the dependency tracker's own detection on a view with one rating changed in the calc input (read-only simulation)
    from smpf_mas import calc, soc_review
    v = integ.ReadOnlyView(SRC); ap3 = current_approval(v, "G3"); soc = v.get(ap3["soc_ref"]["key"], ap3["soc_ref"]["version"])
    reviews = soc_review.reviews_for(v, ap3["soc_ref"]); w = v.get(ap3["calc_ref"]["key"], ap3["calc_ref"]["version"])["weights"]
    ap2 = current_approval(v, "G2")
    act = list(ap2["active_requirement_ids"])
    s0 = calc.compute_soc(soc["assessments"], act, w, reviews=reviews)["s"]
    (rid2, dim2), (rec2, ver2) = next(iter(sorted(reviews.items())))
    rv2 = dict(reviews); rv2[(rid2, dim2)] = (dict(rec2, rating=min(7, max(1, rec2["rating"] + (1 if rec2["rating"] < 7 else -1)))), ver2)
    s1 = calc.compute_soc(soc["assessments"], act, w, reviews=rv2)["s"]
    res["soc_change_readonly"] = {"cell": f"{rid2}:{dim2}", "S_changed_only_for": sorted(r for r in act if s0[r] != s1[r]),
                                  "expected_gates": ["G3", "G4"], "note": "recalculation scope check on a read-only copy of the inputs"}
    v.close()
    # --- 23: repeatability of deterministic calculation (three independent processes) + abnormal inputs
    hashes = []
    for i in range(3):
        p = subprocess.run(["/opt/miniconda3/bin/python", "-m", "smpf_mas", "verify-calc", str(SRC)], capture_output=True, text=True, cwd="/Users/adat/SMPF-MAS-v1")
        hashes.append(hashlib.sha256(p.stdout.encode()).hexdigest()[:12]); res.setdefault("verify_calc_status", []).append(p.returncode)
    res["verify_calc_output_hashes"] = hashes; res["verify_calc_identical"] = len(set(hashes)) == 1
    import random
    big_k = {f"UR{i}": random.Random(1).randint(1, 5) for i in range(300)}; ids = [f"DR{i}" for i in range(200)]
    rr = random.Random(7); big_rel = {(n, r): rr.choice((0, 0, 0, 0, 1, 3, 5, 7, 9)) for n in big_k for r in ids}
    import time; t = time.time(); h = scoring.qfd_importance(big_k, ids, big_rel); q = scoring.minmax_qfd(h)
    res["large_matrix"] = {"urs": 300, "drs": 200, "cells": 60000, "seconds": round(time.time() - t, 3), "q_range": [min(q.values()), max(q.values())]}
    ab = {}
    def refused(f, *a):
        try: f(*a); return False
        except ValueError: return True
    ab["null_relation"] = refused(scoring.qfd_importance, {"U": 3}, ["D"], {("U", "D"): None})
    ab["equal_minmax"] = refused(scoring.minmax_qfd, {"D1": 4, "D2": 4}); ab["empty_set"] = refused(scoring.minmax_qfd, {})
    ab["negative_h"] = refused(scoring.minmax_qfd, {"D1": -1, "D2": 2}); ab["nan"] = refused(scoring.minmax_qfd, {"D1": float("nan"), "D2": 1})
    ab["duplicate_dr"] = refused(scoring.qfd_importance, {"U": 3}, ["D", "D"], {("U", "D"): 1}); ab["bool_rating"] = refused(scoring.soc_weighted, {"D": {"comprehensibility": True, "manageability": 3, "meaningfulness": 3}}, {"comprehensibility": 1/3, "manageability": 1/3, "meaningfulness": 1/3})
    res["abnormal_inputs_refused"] = ab
    # missing evidence id / interrupted export / incomplete export
    from smpf_mas.exports.runner import export_run
    d4 = clone("missing_state"); (d4 / "run.json").write_text((d4 / "run.json").read_text()); 
    try:
        import sqlite3
        con = sqlite3.connect(str(d4 / "memory.sqlite")); con.execute("DELETE FROM entries WHERE key='approved/G4'"); con.commit(); con.close()
        r = export_run(d4, draft=True); res["export_with_G4_approval_removed"] = {"status": r.get("status"), "analysis": r.get("analysis_status")}
    except Exception as e: res["export_with_G4_approval_removed"] = {"refused": f"{type(e).__name__}: {str(e)[:100]}"}
    d5 = clone("log_tamper"); ln = (d5 / "execution_log.jsonl").read_text().splitlines(); ln[len(ln) // 2] = ln[len(ln) // 2].replace("\"status\"", "\"stat_us\"", 1)
    (d5 / "execution_log.jsonl").write_text("\n".join(ln) + "\n")
    p = subprocess.run(["/opt/miniconda3/bin/python", "-m", "smpf_mas", "verify-log", str(d5)], capture_output=True, text=True, cwd="/Users/adat/SMPF-MAS-v1")
    res["tampered_log_detected"] = '"ok": false' in p.stdout
finally:
    shutil.rmtree(tmp, ignore_errors=True)
json.dump(res, open("/Users/adat/SMPF-MAS-v1/round6/audit/a22_a23.json", "w"), ensure_ascii=False, indent=1, default=str)
print(json.dumps(res, ensure_ascii=False, default=str)[:4500])
