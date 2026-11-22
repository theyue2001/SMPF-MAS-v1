"""Round 6B: which single r cells / single k values move the top of the ranking when moved to a neighbouring valid level.
Exploratory copies only; the approved baseline is never changed."""
import json, sys, os
os.chdir(os.path.dirname(os.path.abspath(__file__)))
sys.argv = [sys.argv[0], "/Users/adat/SMPF-MAS-v1/runs/DEV2_AC_INTERVIEW8/PILOT_SANDBOX/RUN-20261121T080323-802c96-SBX-V01010-R5__PRC-20261122-02", "state.json", "/dev/null"]
sys.path.insert(0, "/Users/adat/SMPF-MAS-v1")
ns = {"__name__": "scen"}
src = open("/Users/adat/SMPF-MAS-v1/round6/decision_prep/scenarios.py").read()
exec(compile(src[:src.index("sc = {")], "pre", "exec"), ns)
run_m, ids, k, rel, base, ranks_of, withr, kk = (ns[x] for x in ("run_m", "ids", "k", "rel", "base", "ranks_of", "withr", "kk"))
from smpf_mas.ur_sensitivity import kendall_tau_b
LV = [0, 1, 3, 5, 7, 9]
top = lambda rk, n: {r for r in ids if rk[r] <= n}
b = ranks_of(run_m(k, rel))
res = []
for (ur, dr), v in sorted(rel.items()):
    if not v: continue
    i = LV.index(v)
    for nv in {LV[max(0, i - 1)], LV[min(5, i + 1)]} - {v}:
        rk = ranks_of(run_m(k, withr({(dr, ur): nv})))
        res.append({"cell": f"{dr}×{ur}", "from": v, "to": nv, "top1": sorted(r for r in ids if rk[r] == 1), "top1_changed": sorted(r for r in ids if rk[r] == 1) != sorted(r for r in ids if b[r] == 1),
                    "top3_changed": top(rk, 3) != top(b, 3), "top5_changed": top(rk, 5) != top(b, 5), "tau": round(kendall_tau_b(base, rk), 4), "max_shift": max(abs(rk[r] - b[r]) for r in ids)})
infl = [x for x in res if x["top1_changed"] or x["top3_changed"]]
kres = []
for ur, kv in k.items():
    for nv in {max(1, kv - 1), min(5, kv + 1)} - {kv}:
        rk = ranks_of(run_m(kk(**{ur: nv}), rel))
        kres.append({"ur": ur, "from": kv, "to": nv, "top1": sorted(r for r in ids if rk[r] == 1), "top1_changed": sorted(r for r in ids if rk[r] == 1) != sorted(r for r in ids if b[r] == 1),
                     "top3_changed": top(rk, 3) != top(b, 3), "tau": round(kendall_tau_b(base, rk), 4), "max_shift": max(abs(rk[r] - b[r]) for r in ids)})
kinfl = [x for x in kres if x["top1_changed"] or x["top3_changed"]]
json.dump({"r_all": res, "r_influential": infl, "k_all": kres, "k_influential": kinfl}, open("sens_cells.json", "w"), ensure_ascii=False, indent=1)
print(len(res), "r scenarios;", len(infl), "move top1/top3:"); [print(x["cell"], x["from"], "->", x["to"], x["top1"], "top1chg" if x["top1_changed"] else "", "top3chg" if x["top3_changed"] else "", x["tau"]) for x in infl]
print(len(kres), "k scenarios;", len(kinfl), "influential:"); [print(x["ur"], x["from"], "->", x["to"], x["top1"], "top1chg" if x["top1_changed"] else "", "top3chg" if x["top3_changed"] else "", x["tau"]) for x in kinfl]
