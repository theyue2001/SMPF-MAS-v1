"""Historical-vs-current reconciliation of issue / review / gate statuses (read-only; every identity is asserted)."""
import json, sys, collections
sys.path.insert(0, "/Users/adat/SMPF-MAS-v1")
from smpf_mas import integrity as integ, issue_registry as ir
from smpf_mas.util import read_json
R5 = "/Users/adat/SMPF-MAS-v1/runs/DEV2_AC_INTERVIEW8/PILOT_SANDBOX/RUN-20261121T080323-802c96-SBX-V01010-R5__PRC-20261122-02"
info = dict(read_json(R5 + "/run.json"), _run_dir=R5)
v = integ.ReadOnlyView(R5); ic = integ.current_integrity(v, info); reg = ir.build_registry(v, ic); v.close()
items = reg["items"]
cross = collections.Counter((i["status"], i["lifecycle_state"]) for i in items)
legacy = collections.Counter(i["status"] for i in items); life = collections.Counter(i["lifecycle_state"] for i in items)
A = "/Users/adat/SMPF-MAS-v1/round6/audit/"
g2 = json.load(open(A + "a19_g2_release.json")); a18 = json.load(open(A + "a18_lifecycle.json"))
assert sum(legacy.values()) == sum(life.values()) == len(items) == 568
assert dict(legacy) == a18["status_counts"] and dict(life) == {k: n for k, n in a18["counts"].items() if n}, (dict(legacy), dict(life))
assert g2["n_blocking"] + g2["n_nonblocking"] == 19 and g2["n_blocking"] == 7
out = {"total": len(items), "legacy_governance_class": dict(legacy), "nine_state_lifecycle": dict(life),
       "crosstab": {f"{a} -> {b}": n for (a, b), n in sorted(cross.items())},
       "g2_release": {"blocking": g2["n_blocking"], "nonblocking": g2["n_nonblocking"], "state": g2["state"]},
       "g2_blocking_ids": [x["issue_id"] for x in g2["blocking"]]}
json.dump(out, open("recon.json", "w"), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False, indent=1))
