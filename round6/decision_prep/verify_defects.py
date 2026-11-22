"""Independent verification of the two packaging repairs: compares the corrected packets with the RUN itself (read-only),
not with the builder that produced them."""
import json, sys
sys.path.insert(0, "/Users/adat/SMPF-MAS-v1"); sys.path.insert(0, "/Users/adat/SMPF-MAS-v1/round6/audit")
from smpf_mas import integrity as integ
from smpf_mas.views import current_approval
import packet_builders as pb
R5 = "/Users/adat/SMPF-MAS-v1/runs/DEV2_AC_INTERVIEW8/PILOT_SANDBOX/RUN-20261121T080323-802c96-SBX-V01010-R5__PRC-20261122-02"
T = "/Users/adat/SMPF-MAS-v1/round6/agent_tasks/"
v = integ.ReadOnlyView(R5)
ap2, ap3 = current_approval(v, "G2"), current_approval(v, "G3")
env2 = v.get(ap2["requirements_ref"]["key"], ap2["requirements_ref"]["version"]); soc = v.get(ap3["soc_ref"]["key"], ap3["soc_ref"]["version"])
v.close()
out = {}
# (2) roof: every item's current value vs the run's own roof rows
run_roof = {tuple(sorted((r["requirement_a"], r["requirement_b"]))): r.get("correlation") for r in env2["roof"]}
items = json.load(open(T + "r6_E2_roof_recheck/task.json"))["inputs"]["items"]
bad = []
for it in items:
    a, b = it["ref"][5:].split("~"); k = tuple(sorted((a, b)))
    if it["current_correlation"] != run_roof[k]: bad.append(it["ref"])
old = [i for i in json.load(open(T + "r6_E_independent_recheck/task.json"))["inputs"]["items"] if i["kind"] == "roof"]
old_bad = []
for it in old:
    a, b = it["ref"][5:].split("~"); k = tuple(sorted((a, b)))
    if it["current_correlation"] != run_roof[k]: old_bad.append((it["ref"], it["current_correlation"], run_roof[k]))
out["roof"] = {"run_roof_rows": len(run_roof), "new_items": len(items), "new_items_mismatching_run": bad,
               "old_items": len(old), "old_items_mismatching_run": old_bad}
# (1) SOC: packet cells vs the run's assessments
cells = json.load(open(T + "r6_D2_soc_audit/task.json"))["inputs"]["soc_ai_candidates"]
by = {a["requirement_id"]: a for a in soc["assessments"]}
mism = [c["requirement_id"] for c in cells if c["system_level_rationale"] != by[c["requirement_id"]].get("system_level_rationale") or c["ai_candidate_ratings"] != by[c["requirement_id"]].get("ratings")]
rated = sum(1 for a in soc["assessments"] for x in (a.get("ratings") or {}).values() if isinstance(x, int))
rated_without = [a["requirement_id"] for a in soc["assessments"] if any(isinstance(x, int) for x in (a.get("ratings") or {}).values()) and not (a.get("system_level_rationale") or "").strip()]
oldc = json.load(open(T + "r6_D_soc_risk_audit/task.json"))["inputs"]["soc_ai_candidates"]
out["soc"] = {"run_assessments": len(by), "packet_cells": len(cells), "cells_differing_from_run": mism, "run_rated_cells": rated,
              "run_rated_dr_without_rationale": rated_without, "old_packet_cells_with_dimension_rationales_null": sum(1 for c in oldc if c.get("dimension_rationales") is None),
              "old_packet_cells": len(oldc), "builder_problems_on_run_cells": pb.check_soc_cells([pb.soc_cell(a) for a in soc["assessments"]])}
# E vs E2 verdicts
o1 = {x["ref"]: x["verdict"] for x in json.load(open(T + "r6_E_independent_recheck/output.json"))["verdicts"] if x["ref"].startswith("ROOF-")}
o2 = {x["ref"]: x["verdict"] for x in json.load(open(T + "r6_E2_roof_recheck/output.json"))["verdicts"]}
out["verdicts"] = {r: {"R6-E": o1.get(r), "R6-E2": o2[r], "changed": o1.get(r) != o2[r]} for r in o2}
json.dump(out, open("defect_verification.json", "w"), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False, indent=1)[:2600])
