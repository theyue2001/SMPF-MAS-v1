"""Round 6 AUDIT 18 (issue lifecycle, deterministic): trace every REVISION_APPLIED / OPEN / NEEDS_EVIDENCE / ESCALATED /
SIMULATED_RESOLUTION item to its recorded correction and re-check it against the CURRENT content."""
import json, sys, collections
sys.path.insert(0, "/Users/adat/SMPF-MAS-v1")
from smpf_mas import integrity as integ, issue_registry as ir
from smpf_mas.util import read_json
R5 = "/Users/adat/SMPF-MAS-v1/runs/DEV2_AC_INTERVIEW8/PILOT_SANDBOX/RUN-20261121T080323-802c96-SBX-V01010-R5__PRC-20261122-02"
info = dict(read_json(R5 + "/run.json"), _run_dir=R5)
v = integ.ReadOnlyView(R5)
ic = integ.current_integrity(v, info)
reg = ir.build_registry(v, ic)
items = reg["items"]
res = {"counts": reg["lifecycle_counts"], "status_counts": reg["counts"], "total": len(items)}
cur_codes = {(f["code"], f["subject"]) for f in ic["findings"]}
def exists(ref):
    if not isinstance(ref, dict): return None
    if "key" in ref:
        try: return v.get(ref["key"], ref["version"]) is not None
        except Exception: return False
    return all(exists(x) for x in ref.values() if isinstance(x, dict))
rev = [i for i in items if i["lifecycle_state"] == "REVISION_APPLIED"]
rows = []
for it in rev:
    ch = it.get("change_record") or {}
    hum = it.get("human_decisions") or []
    rows.append({"issue_id": it["issue_id"], "gate": it["gate"], "code": it["code"], "subject": it["subject"], "status": it["status"],
                 "has_change_record": bool(ch), "changed": ch.get("changed"), "before_hash": ch.get("before_hash"), "after_hash": ch.get("after_hash"),
                 "before_ref_exists": exists(ch.get("before_ref")), "after_ref_exists": exists(ch.get("after_ref")),
                 "decision_types": sorted({h.get("decision") for h in hum}), "revalidation": (it.get("revalidation") or {}).get("result"),
                 "still_detected_now": any((c, s) == (it["code"], it["subject"]) for c, s in cur_codes),
                 "reason": it["lifecycle"]["reason"][:140]})
res["revision_applied"] = {"n": len(rows), "by_gate": dict(collections.Counter(r["gate"] for r in rows)),
                           "with_change_record": sum(1 for r in rows if r["has_change_record"]),
                           "content_actually_changed": sum(1 for r in rows if r["changed"]),
                           "before_after_refs_exist": sum(1 for r in rows if r["before_ref_exists"] and r["after_ref_exists"]),
                           "hash_differs": sum(1 for r in rows if r["before_hash"] and r["after_hash"] and r["before_hash"] != r["after_hash"]),
                           "no_change_record": [r["issue_id"] for r in rows if not r["has_change_record"]][:40],
                           "revalidation_results": dict(collections.Counter(r["revalidation"] for r in rows)),
                           "still_detected_now": [r["issue_id"] for r in rows if r["still_detected_now"]],
                           "decision_types": dict(collections.Counter(d for r in rows for d in r["decision_types"]))}
opn = [i for i in items if i["lifecycle_state"] == "OPEN"]
res["open"] = {"n": len(opn), "by_status": dict(collections.Counter(i["status"] for i in opn)), "by_gate": dict(collections.Counter(i["gate"] for i in opn)),
               "by_code_top": collections.Counter(i["code"] for i in opn).most_common(8),
               "reasons": dict(collections.Counter((i.get("status_reason") or "")[:70] for i in opn)),
               "still_detected_now": sum(1 for i in opn if any((c, s) == (i["code"], i["subject"]) for c, s in cur_codes))}
for st in ("NEEDS_EVIDENCE", "ESCALATED", "SIMULATED_RESOLUTION", "RESOLUTION_PROPOSED", "ACCEPTED_LIMITATION"):
    xs = [i for i in items if i["lifecycle_state"] == st]
    res[st.lower()] = {"n": len(xs), "items": [(i["issue_id"], i["gate"], i["code"], i["subject"], i["governance_class"]) for i in xs][:40]}
sim = [i for i in items if i["lifecycle_state"] == "SIMULATED_RESOLUTION"]
res["simulated_resolution_deciders"] = collections.Counter(
    ((i.get("waiver") or {}).get("reviewer_role") or ",".join(sorted({str(h.get("reviewer_role")) for h in i.get("human_decisions") or []}))) for i in sim)
res["rows_sample"] = rows[:8]
res["rows_all"] = rows
res["verified_resolved"] = {"n": sum(1 for i in items if i["lifecycle_state"] == "VERIFIED_RESOLVED"),
                            "candidates_with_affirmative_qc": [i["issue_id"] for i in items if i["status"] == "resolved_verified" and
                                                               (i["lifecycle"]["verified_conditions"]["independent_qc_verified"])]}
json.dump(res, open("/Users/adat/SMPF-MAS-v1/round6/audit/a18_lifecycle.json", "w"), ensure_ascii=False, indent=1, default=str)
print(json.dumps({k: res[k] for k in ("counts", "revision_applied", "open", "simulated_resolution_deciders", "verified_resolved")}, ensure_ascii=False, default=str)[:3800])
