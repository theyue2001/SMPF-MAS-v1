"""Round 6B (D): verify the actual decision source behind every issue that is shown as 'accepted limitation (actual human decision)'
or 'simulated resolution'. Read-only."""
import json, sys, collections
sys.path.insert(0, "/Users/adat/SMPF-MAS-v1")
from smpf_mas import integrity as integ, issue_registry as ir
from smpf_mas.util import read_json
R5 = sys.argv[1] if len(sys.argv) > 1 else "/Users/adat/SMPF-MAS-v1/runs/DEV2_AC_INTERVIEW8/PILOT_SANDBOX/RUN-20261121T080323-802c96-SBX-V01010-R5__PRC-20261122-02"
info = dict(read_json(R5 + "/run.json"), _run_dir=R5); v = integ.ReadOnlyView(R5); ic = integ.current_integrity(v, info); reg = ir.build_registry(v, ic); v.close()
out = collections.defaultdict(collections.Counter); mixed = []
for it in reg["items"]:
    roles = sorted({(h.get("reviewer_role") or "?") for h in it.get("human_decisions") or []})
    key = (it["status"], it["lifecycle_state"])
    out[key][",".join(roles) or "(none)"] += 1
    if any(r.startswith("simulated") for r in roles) and any(not r.startswith("simulated") for r in roles): mixed.append((it["issue_id"], roles))
res = {f"{a}/{b}": dict(c) for (a, b), c in sorted(out.items())}
print(json.dumps(res, ensure_ascii=False, indent=1)); print("mixed human+simulated:", mixed[:5], len(mixed))
json.dump({"by_status_and_role": res, "mixed": mixed}, open("labels_check.json", "w"), ensure_ascii=False, indent=1)
