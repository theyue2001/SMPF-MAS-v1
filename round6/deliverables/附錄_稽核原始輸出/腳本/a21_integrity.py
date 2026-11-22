"""Round 6 AUDIT 21: data schema and state integrity of the R5 final run (foreign keys, unique ids, required fields, scores, nulls,
orphans, state transitions, serialisation round trip, JSON-schema validation of the stage outputs)."""
import json, sys, collections
sys.path.insert(0, "/Users/adat/SMPF-MAS-v1")
from smpf_mas import integrity as integ
from smpf_mas.schema import validate_named
from smpf_mas.util import canonical_json, sha256_text
from smpf_mas.views import current_approval
R5 = "/Users/adat/SMPF-MAS-v1/runs/DEV2_AC_INTERVIEW8/PILOT_SANDBOX/RUN-20261121T080323-802c96-SBX-V01010-R5__PRC-20261122-02"
v = integ.ReadOnlyView(R5)
ev = {e["evidence_id"] for e in v.get("input/evidence")}
ap1, ap2, ap3, ap4 = (current_approval(v, g) for g in ("G1", "G2", "G3", "G4"))
env1 = v.get(ap1["needs_ref"]["key"], ap1["needs_ref"]["version"]); env2 = v.get(ap2["requirements_ref"]["key"], ap2["requirements_ref"]["version"])
c2 = v.get(ap2["calc_ref"]["key"], ap2["calc_ref"]["version"]); soc = v.get(ap3["soc_ref"]["key"], ap3["soc_ref"]["version"])
c3 = v.get(ap3["calc_ref"]["key"], ap3["calc_ref"]["version"]); pri = v.get(ap4["prioritization_ref"]["key"], ap4["prioritization_ref"]["version"])
approved = list(ap1["approved_need_ids"]); active = list(ap2["active_requirement_ids"])
needs = {n["need_id"]: n for n in env1["needs"] if n["need_id"] in set(approved)}
reqs = {r["requirement_id"]: r for r in env2["requirements"] if r["requirement_id"] in set(active)}
det = {d["requirement_id"]: d for d in env2["dr_details"]}
res = {"checks": {}}
def chk(name, ok, detail=""):
    res["checks"][name] = {"pass": bool(ok), "detail": detail if not ok else ""}
chk("unique_UR_ids", len(approved) == len(set(approved))); chk("unique_DR_ids", len(active) == len(set(active)))
chk("unique_evidence_ids", len(ev) == len(v.get("input/evidence")))
bad = [(n["need_id"], e) for n in needs.values() for e in n["evidence_ids"] if e not in ev]
chk("UR_evidence_FK", not bad, bad[:5])
bad = [(rid, e) for rid, r in reqs.items() for e in r.get("evidence_ids") or [] if e not in ev]
chk("DR_evidence_FK", not bad, bad[:5])
bad = [(rid, e) for rid, d in det.items() if rid in reqs for e in (d.get("evidence_basis") or {}).get("user_evidence_ids") or [] if e not in ev]
chk("DR_user_evidence_FK", not bad, bad[:5])
bad = [(rid, n) for rid, d in det.items() if rid in reqs for n in (d.get("primary_need_ids") or []) + (d.get("secondary_need_ids") or []) if n not in needs]
chk("DR_primary_secondary_UR_FK", not bad, bad[:5])
bad = [(c["need_id"], r) for c in env2["coverage"] for r in c.get("supporting_requirement_ids") or [] if r not in reqs]
chk("coverage_supporting_DR_FK", not bad, bad[:5]); chk("coverage_every_UR_once", sorted(c["need_id"] for c in env2["coverage"]) == sorted(needs))
rel_pairs = collections.Counter((x["need_id"], r["requirement_id"]) for r in reqs.values() for x in r.get("relations") or [])
chk("relation_pairs_unique_complete", len(rel_pairs) == len(needs) * len(reqs) and max(rel_pairs.values()) == 1 and all(n in needs for n, _ in rel_pairs))
vals = [x.get("strength") for r in reqs.values() for x in r.get("relations") or []]
chk("relation_values_valid_no_null", all(x in (0, 1, 3, 5, 7, 9) for x in vals), collections.Counter(vals))
notes = collections.Counter((n["requirement_id"], n["need_id"]) for n in env2.get("relation_notes") or [])
rel_val = {(r["requirement_id"], x["need_id"]): x["strength"] for r in reqs.values() for x in r.get("relations") or []}
orph = [k for k in notes if rel_val.get(k) is None]; chk("relation_notes_orphans", not orph, orph[:5])
pos_no_note = [k for k, s in rel_val.items() if s and k not in notes]; chk("positive_relations_have_notes", not pos_no_note, pos_no_note[:5])
zero_note = [k for k in notes if rel_val.get(k) == 0]; res["note_for_zero_pairs"] = zero_note
chk("relation_notes_unique", max(notes.values() or [1]) == 1)
roof_pairs = {tuple(sorted((r["requirement_a"], r["requirement_b"]))) for r in env2["roof"]}
chk("roof_DR_FK", all(a in reqs and b in reqs for a, b in roof_pairs))
rs = [x["pair_id"] for x in env2["roof_screening"]]
chk("roof_screening_496_unique", len(rs) == 496 == len(set(rs)), len(rs))
chk("roof_pairs_in_screen", all(f"{a}~{b}" in set(rs) for a, b in roof_pairs))
none_corr = [(r["requirement_a"], r["requirement_b"], r.get("status")) for r in env2["roof"] if r.get("correlation") is None]
res["roof_rows_with_null_correlation"] = none_corr
chk("mandatory_tag_DR_FK", all(t["requirement_id"] in reqs for t in env2.get("mandatory_review_tags") or []))
chk("negative_impact_FK", all(n["requirement_id"] in reqs for n in env2["negative_impacts"]))
chk("SOC_assessment_DR_FK_complete", sorted(a["requirement_id"] for a in soc["assessments"]) == sorted(reqs))
bad = [(a["requirement_id"], d, x) for a in soc["assessments"] for d, x in a["ratings"].items() if x is not None and not (isinstance(x, int) and 1 <= x <= 7)]
chk("SOC_candidate_values_valid_or_null", not bad, bad[:5])
chk("k_records_complete_valid", sorted(r["need_id"] for r in c2["importance_used"]) == sorted(needs) and all(1 <= r["score"] <= 5 for r in c2["importance_used"]))
chk("k_evidence_FK", all(e in ev for r in v.get("human/importance") or [] for e in r.get("evidence_ids") or []))
chk("calc_scope_equal", set(c2["h"]) == set(c2["q"]) == set(c3["s"]) == {x["requirement_id"] for x in pri["requirements"]} == set(reqs))
# state transitions: approval versions monotone, every gate approval has fingerprints, history readable
hist = {}
for g in ("G1", "G2", "G3", "G4"):
    n = v.latest_version(f"approved/{g}") or 0
    ts = [v.get_entry(f"approved/{g}", i)["created_at"] for i in range(1, n + 1)]
    hist[g] = {"versions": n, "monotone_time": ts == sorted(ts), "all_fingerprinted": all(v.get(f"approved/{g}", i).get("dependency_fingerprints") for i in range(1, n + 1))}
res["approval_history_integrity"] = hist
chk("approval_history_monotone_fingerprinted", all(h["monotone_time"] and h["all_fingerprinted"] for h in hist.values()))
# every ref in every approval resolves
dangling = []
for g in ("G1", "G2", "G3", "G4"):
    for i in range(1, (v.latest_version(f"approved/{g}") or 0) + 1):
        for k, ref in v.get(f"approved/{g}", i).items():
            if isinstance(ref, dict) and "key" in ref and "version" in ref:
                try:
                    if v.get(ref["key"], ref["version"]) is None: dangling.append((g, i, k))
                except Exception: dangling.append((g, i, k))
chk("approval_refs_resolve", not dangling, dangling[:5])
# serialisation round trip + stable hash for the stage outputs
for label, obj in (("G1", env1), ("G2", env2), ("G3", soc), ("c2", c2), ("c3", c3), ("pri", pri)):
    rt = json.loads(json.dumps(obj, ensure_ascii=False))
    chk(f"roundtrip_{label}", canonical_json(rt) == canonical_json(obj) and sha256_text(canonical_json(rt)) == sha256_text(canonical_json(obj)))
# JSON-schema validation of the stage outputs
for label, name, obj in (("G1", "stage1_output", env1), ("G2", "stage2_output", env2), ("G3", "stage3_output", soc)):
    errs = validate_named(name, obj)
    res[f"schema_{label}"] = errs[:5]
    chk(f"jsonschema_{label}", not errs, errs[:3])
# input validation behaviour (abnormal inputs are refused by the pinned calculator, never coerced)
from smpf_mas import scoring
def refuses(f, *a):
    try: f(*a); return False
    except ValueError: return True
chk("calc_refuses_null_relation", refuses(scoring.calc.qfd_importance, {"UR1": 3}, ["DR1"], {("UR1", "DR1"): None}))
chk("calc_refuses_missing_relation", refuses(scoring.calc.qfd_importance, {"UR1": 3, "UR2": 3}, ["DR1"], {("UR1", "DR1"): 3}))
chk("calc_refuses_invalid_k", refuses(scoring.calc.qfd_importance, {"UR1": 0}, ["DR1"], {("UR1", "DR1"): 3}))
chk("calc_refuses_invalid_r", refuses(scoring.calc.qfd_importance, {"UR1": 3}, ["DR1"], {("UR1", "DR1"): 2}))
chk("calc_refuses_equal_minmax", refuses(scoring.minmax_qfd, {"DR1": 5, "DR2": 5}))
chk("calc_refuses_empty", refuses(scoring.minmax_qfd, {}))
chk("calc_refuses_soc_float", refuses(scoring.soc_weighted, {"DR1": {"comprehensibility": 3.5, "manageability": 3, "meaningfulness": 3}}, {"comprehensibility": 1/3, "manageability": 1/3, "meaningfulness": 1/3}))
chk("calc_refuses_weights_not_sum_1", refuses(scoring.soc_weighted, {"DR1": {"comprehensibility": 3, "manageability": 3, "meaningfulness": 3}}, {"comprehensibility": .5, "manageability": .5, "meaningfulness": .5}))
res["summary"] = {"pass": sum(1 for c in res["checks"].values() if c["pass"]), "fail": [k for k, c in res["checks"].items() if not c["pass"]]}
json.dump(res, open("/Users/adat/SMPF-MAS-v1/round6/audit/a21_integrity.json", "w"), ensure_ascii=False, indent=1, default=str)
print(json.dumps({"summary": res["summary"], "fails": {k: res["checks"][k] for k in res["summary"]["fail"]}, "roof_null": none_corr, "zero_notes": res["note_for_zero_pairs"][:5]}, ensure_ascii=False, default=str)[:2500])
