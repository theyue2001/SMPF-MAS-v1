"""Round 6B fresh run (diagnostic sandbox): independent Fraction recompute + k/SOC scenarios. Exploratory copies; never approved values."""
import json, sys, itertools
from fractions import Fraction as F
sys.path.insert(0, "/Users/adat/SMPF-MAS-v1")
from smpf_mas import integrity as integ
from smpf_mas.views import current_approval
from smpf_mas.ur_sensitivity import kendall_tau_b
RUN, OUT = sys.argv[1], sys.argv[2]
v = integ.ReadOnlyView(RUN); ap2, ap3, ap4 = current_approval(v, "G2"), current_approval(v, "G3"), current_approval(v, "G4")
c2 = v.get(ap2["calc_ref"]["key"], ap2["calc_ref"]["version"]); c3 = v.get(ap3["calc_ref"]["key"], ap3["calc_ref"]["version"]); pri = v.get(ap4["prioritization_ref"]["key"], ap4["prioritization_ref"]["version"]); v.close()
ids = list(c2["active_requirement_ids"]); k = {r["need_id"]: r["score"] for r in c2["importance_used"]}
rel = {(x["need_id"], x["requirement_id"]): x["strength"] for x in c2["relations_used"]}
rat = c3["ratings"]; W = {d: F(w).limit_denominator(10**6) for d, w in c3["weights"].items()}
ab = pri["integration_weights"]; al, be = F(ab["alpha"]).limit_denominator(10**6), F(ab["beta"]).limit_denominator(10**6)
prov = c3["rating_provenance"]
SIM = [(r, d) for r in ids for d in rat[r] if (prov[r][d].get("source") != "candidate")]
def rank(vals):  # competition ranking, ties share best rank
    return {a: 1 + sum(1 for b in vals if vals[b] > vals[a]) for a in vals}
def calc(kk, rr, ratings):
    kk = {n: x for n, x in kk.items() if x is not None}
    h = {d: sum(F(kk[u]) * F(rr.get((u, d), 0)) for u in kk) for d in ids}
    lo, hi = min(h.values()), max(h.values()); q = {d: (h[d] - lo) / (hi - lo) if hi != lo else F(0) for d in ids}
    s = {d: sum(W[x] * F(ratings[d][x] - 1, 6) for x in W) for d in ids}
    m = {d: q[d] * s[d] for d in ids}; p = {d: al * q[d] + be * s[d] for d in ids}
    return h, q, s, m, p
h, q, s, m, p = calc(k, rel, rat)
eng = {r["requirement_id"]: r for r in pri["requirements"]}
mism = [d for d in ids if abs(float(m[d]) - eng[d]["step12_multiplicative_joint_strength"]) > 1e-12 or abs(float(p[d]) - eng[d]["step13_weighted_additive_score"]) > 1e-12 or abs(float(q[d]) - eng[d]["qfd_normalized"]) > 1e-12 or abs(float(s[d]) - eng[d]["soc_weighted"]) > 1e-12]
rkM, rkP, rkQ = rank(m), rank(p), rank(q)
rank_mism = [d for d in ids if rkM[d] != eng[d]["multiplicative_rank"] or rkP[d] != eng[d]["weighted_additive_rank"] or rkQ[d] != eng[d]["qfd_only_rank"]]
base = rkM
def stats(rk):
    order = sorted(ids, key=lambda d: (rk[d], d)); top = lambda r, n: {x for x in ids if r[x] <= n}
    rev = sum(1 for a, c in itertools.combinations(ids, 2) if (base[a] - base[c]) * (rk[a] - rk[c]) < 0)
    return {"top1": sorted(x for x in ids if rk[x] == 1), "top3": order[:3], "top5": order[:5], "tau_b": round(kendall_tau_b(base, rk), 4),
            "top1_same": sorted(x for x in ids if rk[x] == 1) == sorted(x for x in ids if base[x] == 1), "top3_overlap": len(top(rk, 3) & top(base, 3)),
            "top5_overlap": len(top(rk, 5) & top(base, 5)), "rank_reversals": rev, "max_shift": max(abs(rk[x] - base[x]) for x in ids)}
PHK = sorted(r["need_id"] for r in c2["importance_used"] if "PLACEHOLDER" in str(r.get("review_note") or "").upper())  # derived from the run (no ids of another run)
NK, NS = len(PHK), len(SIM)
def withk(**ch): d = dict(k); d.update(ch); return d
def withs(val=None, fn=None):
    r2 = {d: dict(rat[d]) for d in ids}
    for (d, x) in SIM: r2[d][x] = val if val is not None else fn(d, x)
    return r2
S = {}
S["N0 基線（模擬 k 與模擬 SOC；僅供診斷）"] = stats(rkM)
for lab, val in (("1", 1), ("2", 2), ("4", 4), ("5", 5)):
    S[f"K{lab} {NK} 個棄權 UR 的暫定 k 改為 {lab}"] = stats(rank(calc(withk(**{n: val for n in PHK}), rel, rat)[3]))
S[f"K∅ {NK} 個棄權 UR 不提供 k（自 h 移除；診斷，不是核准規則）"] = stats(rank(calc(withk(**{n: None for n in PHK}), rel, rat)[3]))
S[f"S1 {NS} 格模擬 SOC 全改為 1"] = stats(rank(calc(k, rel, withs(1))[3]))
S[f"S4 {NS} 格模擬 SOC 全改為 4（中點）"] = stats(rank(calc(k, rel, withs(4))[3]))
S[f"S7 {NS} 格模擬 SOC 全改為 7"] = stats(rank(calc(k, rel, withs(7))[3]))
S[f"S∅ {NS} 格模擬 SOC 所在的 DR 自排名移除（診斷）"] = None
simdr = sorted({d for d, _ in SIM}); keep = [d for d in ids if d not in simdr]
def calc_sub(sub):
    hh = {d: sum(F(k[u]) * F(rel.get((u, d), 0)) for u in k) for d in sub}; lo, hi = min(hh.values()), max(hh.values())
    qq = {d: (hh[d] - lo) / (hi - lo) for d in sub}; ss = {d: sum(W[x] * F(rat[d][x] - 1, 6) for x in W) for d in sub}
    return {d: qq[d] * ss[d] for d in sub}
mk = calc_sub(keep); rk_keep = rank(mk); bk = rank({d: m[d] for d in keep})
S[f"S∅ {NS} 格模擬 SOC 所在的 DR 自排名移除（診斷）"] = {"remaining_DRs": len(keep), "top1": sorted(x for x in keep if rk_keep[x] == 1), "top3": sorted(keep, key=lambda d: (rk_keep[d], d))[:3], "tau_b_vs_baseline_restricted": round(kendall_tau_b(bk, rk_keep), 4)}
both = stats(rank(calc(withk(**{n: 1 for n in PHK}), rel, withs(1))[3])); both5 = stats(rank(calc(withk(**{n: 5 for n in PHK}), rel, withs(7))[3]))
S["KS 同時：k=1 且 SOC=1"] = both; S["KS 同時：k=5 且 SOC=7"] = both5
# influential URs / relations
infl_u = {}
for u in k:
    r_ = rank(calc({n: x for n, x in k.items() if n != u}, rel, rat)[3]); st = stats(r_)
    infl_u[u] = {"top1_changes": not st["top1_same"], "tau_b": st["tau_b"], "top5_overlap": st["top5_overlap"], "max_shift": st["max_shift"]}
infl_r = []
for (u, d), val in rel.items():
    if val == 0: continue
    for nv in sorted({max(0, [0,1,3,5,7,9].index(val) - 1) and [0,1,3,5,7,9][[0,1,3,5,7,9].index(val) - 1], [0,1,3,5,7,9][min(5, [0,1,3,5,7,9].index(val) + 1)]} - {val}):
        r2 = dict(rel); r2[(u, d)] = nv; st = stats(rank(calc(k, r2, rat)[3]))
        infl_r.append({"cell": f"{d}×{u}", "from": val, "to": nv, "top1_changes": not st["top1_same"], "tau_b": st["tau_b"], "top5_overlap": st["top5_overlap"], "max_shift": st["max_shift"]})
infl_r.sort(key=lambda x: (not x["top1_changes"], x["tau_b"]))
out = {"verification": {"engine_vs_fraction_value_mismatches": mism, "engine_vs_fraction_rank_mismatches": rank_mism, "n_DR": len(ids), "n_UR": len(k)},
       "baseline": {"M_rank": {d: base[d] for d in ids}, "P_rank": rkP, "QFD_rank": rkQ, "order_M": sorted(ids, key=lambda d: (base[d], d)),
                    "ties_M": [d for d in ids if sum(1 for e in ids if base[e] == base[d]) > 1], "top1": S["N0 基線（模擬 k 與模擬 SOC；僅供診斷）"]["top1"]},
       "sim_cells": [list(c) for c in SIM], "k_placeholder_urs": PHK, "n_sim_cells": NS, "scenarios": S, "influential_ur": infl_u, "influential_r_top30": infl_r[:30],
       "n_r_neighbor_cases": len(infl_r), "r_neighbor_top1_changes": sum(1 for x in infl_r if x["top1_changes"]),
       "ur_removal_top1_changes": [u for u, x in infl_u.items() if x["top1_changes"]]}
json.dump(out, open(OUT, "w"), ensure_ascii=False, indent=1)
print("mismatch", mism, rank_mism); print("top1", out["baseline"]["top1"], "M top5", out["baseline"]["order_M"][:5])
for n, x in S.items(): print(n[:40], x.get("top1"), x.get("tau_b"), x.get("top5_overlap"))
print("UR removal changes top1:", out["ur_removal_top1_changes"]); print("r neighbour cases", len(infl_r), "top1 changes", out["r_neighbor_top1_changes"])
