"""Round 6B: ranking-stability scenarios for the independent k / r reassessments. EXPLORATORY COPIES - never approved values.
Uses the pinned calculator through robustness._recompute_m; the approved baseline is not changed."""
import json, sys, os, itertools
os.chdir(os.path.dirname(os.path.abspath(__file__)))
RUN = sys.argv[1] if len(sys.argv) > 1 else "/Users/adat/SMPF-MAS-v1/runs/DEV2_AC_INTERVIEW8/PILOT_SANDBOX/RUN-20261121T080323-802c96-SBX-V01010-R5__PRC-20261122-02"
OUT = sys.argv[2] if len(sys.argv) > 2 else "scen6b.json"
sys.argv = [sys.argv[0], RUN, "state.json", "/dev/null"]
sys.path.insert(0, "/Users/adat/SMPF-MAS-v1")
ns = {"__name__": "scen"}
src = open("/Users/adat/SMPF-MAS-v1/round6/decision_prep/scenarios.py").read()
exec(compile(src[:src.index("sc = {")], "pre", "exec"), ns)
run_m, ids, k, rel, base, ranks_of, withr, kk, PH = (ns[x] for x in ("run_m", "ids", "k", "rel", "base", "ranks_of", "withr", "kk", "PH"))
from smpf_mas.ur_sensitivity import kendall_tau_b
relS = json.load(open("state.json"))["relations"]
K6 = json.load(open("../agent_tasks/r6b_K_k_reassessment/output.json")); R6 = json.load(open("../agent_tasks/r6b_R_r_reassessment/output.json"))
kprop = {x["need_id"]: x["proposed_k"] for x in K6["items"]}
rprop = {(c["requirement_id"], c["need_id"]): c["recommended_r"] for c in R6["cells"]}
def stats(m):
    rk = ranks_of(m); order = sorted(ids, key=lambda r: (rk[r], r)); b = ranks_of(run_m(k, rel))
    top = lambda r, n: {x for x in ids if r[x] <= n}
    rev = sum(1 for a, c in itertools.combinations(ids, 2) if (base[a] - base[c]) * (rk[a] - rk[c]) < 0)
    return {"rank": rk, "top1": sorted(x for x in ids if rk[x] == 1), "top5": order[:5], "tau_b": round(kendall_tau_b(base, rk), 4),
            "top3_overlap": len(top(rk, 3) & top(base, 3)), "top5_overlap": len(top(rk, 5) & top(base, 5)), "rank_reversals": rev,
            "max_shift": max(abs(rk[x] - base[x]) for x in ids)}
nullk = {n: None for n, v in kprop.items() if v is None and n in PH}
k6b = dict(nullk); k6b.update({n: v for n, v in kprop.items() if v is not None})  # UR30=1, UR26=3 from the blind reassessment
r6b = {(d, u): v for (d, u), v in rprop.items() if v != relS[f"{d}|{u}"]}
A = json.load(open("../../round6/agent_tasks/r6_A_need_audit/output.json")); C = json.load(open("../../round6/agent_tasks/r6_C_matrix_roof_audit/output.json"))
k6 = {x["need_id"]: x["proposed_k"] for x in A["k_audit"] if x["proposed_k"] != (k[x["need_id"]])}
r6 = {(x["requirement_id"], x["need_id"]): x["proposed_strength"] for x in C["stage_b_verdicts"] if x["verdict"] != "keep"}
r6.update({("DR17", "UR26"): 3, ("DR17", "UR14"): 7, ("DR32", "UR13"): 0})
S = {
 "B0 現行基線（15 項佔位 k=1；僅對照，不是建議）": stats(run_m(k, rel)),
 "B1 第六輪B獨立 k 重評（14 項不提供；UR30=1；UR26=3）": stats(run_m(kk(**k6b), rel)),
 "B2 B1＋第六輪B獨立 r 重評（DR02×UR12 3→1）": stats(run_m(kk(**k6b), withr(r6b))),
 "B3 第六輪原提案 k 與 r（15 項不提供；UR13 不提供；UR08=2；UR26=2；DR17×UR26=3；DR17×UR14=7；DR32×UR13=0；DR14×UR17=1）": stats(run_m(kk(**{n: v for n, v in k6.items()}), withr(r6))),
 "B4 15 項佔位全不提供（診斷）": stats(run_m(kk(**{n: None for n in PH}), rel)),
 "B5 15 項佔位全為 2（診斷上下界）": stats(run_m(kk(**{n: 2 for n in PH}), rel)),
 "B6 15 項佔位全為 3（診斷上下界）": stats(run_m(kk(**{n: 3 for n in PH}), rel)),
}
# every low-confidence cell, both neighbours (honest handling of 'both neighbouring levels are defensible')
LV = [0, 1, 3, 5, 7, 9]; nb = {}
for c in R6["cells"]:
    key = (c["requirement_id"], c["need_id"]); cur = relS[f"{key[0]}|{key[1]}"]; i = LV.index(cur)
    for v in sorted({LV[max(0, i - 1)], LV[min(5, i + 1)]} - {cur}):
        nb[f"{key[0]}×{key[1]} {cur}→{v}（信心 {c['confidence']}）"] = stats(run_m(k, withr({key: v})))
out = {"baseline_rank": base, "scenarios": S, "neighbors": nb, "k6b": {n: v for n, v in k6b.items()}, "r6b": {f"{a}|{b}": v for (a, b), v in r6b.items()}}
sc = json.load(open("sens_cells.json")); out["influential_r"] = sc["r_influential"]; out["influential_k"] = sc["k_influential"]
json.dump(out, open(OUT, "w"), ensure_ascii=False, indent=1)
for n, x in S.items(): print(n[:46], x["top1"], x["top5"], x["tau_b"], x["top3_overlap"], x["top5_overlap"], x["rank_reversals"])
print(sum(1 for x in nb.values() if x["top1"] != S["B0 現行基線（15 項佔位 k=1；僅對照，不是建議）"]["top1"]), "of", len(nb), "neighbour scenarios change top1")
