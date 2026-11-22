"""Round 6 AUDIT 13 (independent recalculation, Fractions) and AUDIT 14 (comprehensive sensitivity on exploratory copies).
Nothing is written to any run. Uses the pinned calculator for the perturbation runs (never re-implements the formulas there)."""
import json, math, random, sys, itertools, collections
from fractions import Fraction
sys.path.insert(0, "/Users/adat/SMPF-MAS-v1")
from smpf_mas import integrity as integ, robustness as rb, scoring
from smpf_mas.ur_sensitivity import kendall_tau_b
from smpf_mas.views import current_approval

RUN = sys.argv[1] if len(sys.argv) > 1 else "/Users/adat/SMPF-MAS-v1/runs/DEV2_AC_INTERVIEW8/PILOT_SANDBOX/RUN-20261121T080323-802c96-SBX-V01010-R5__PRC-20261122-02"
OUT = sys.argv[2] if len(sys.argv) > 2 else "/Users/adat/SMPF-MAS-v1/round6/audit/a13_a14.json"
v = integ.ReadOnlyView(RUN)
ap2, ap3, ap4 = current_approval(v, "G2"), current_approval(v, "G3"), current_approval(v, "G4")
c2 = v.get(ap2["calc_ref"]["key"], ap2["calc_ref"]["version"]); c3 = v.get(ap3["calc_ref"]["key"], ap3["calc_ref"]["version"])
pri = v.get(ap4["prioritization_ref"]["key"], ap4["prioritization_ref"]["version"])
ids = list(c2["active_requirement_ids"]) if "active_requirement_ids" in c2 else list(ap2["active_requirement_ids"])
k = {r["need_id"]: r["score"] for r in c2["importance_used"]}
rel = {(x["need_id"], x["requirement_id"]): x["strength"] for x in c2["relations_used"]}
ratings = c3["ratings"]; sw = c3["weights"]; ab = pri["integration_weights"]
res = {"run": RUN.split("/")[-1], "n_ur": len(k), "n_dr": len(ids), "pairs": len(rel)}

# ---------------- AUDIT 13: independent exact recomputation
F = Fraction
h = {rid: sum(F(k[n]) * F(rel[(n, rid)]) for n in k) for rid in ids}
lo, hi = min(h.values()), max(h.values())
q = {rid: (h[rid] - lo) / (hi - lo) for rid in ids}
wf = {d: F(sw[d]).limit_denominator(10**9) for d in sw}
s = {rid: sum(wf[d] * F(ratings[rid][d] - 1, 6) for d in sw) for rid in ids}
m = {rid: q[rid] * s[rid] for rid in ids}
alpha, beta = F(ab["alpha"]).limit_denominator(10**6), F(ab["beta"]).limit_denominator(10**6)
p = {rid: alpha * q[rid] + beta * s[rid] for rid in ids}
rows = {r["requirement_id"]: r for r in pri["requirements"]}
def close(a, b): return abs(float(a) - float(b)) < 1e-9
def comp_rank(vals):
    order = sorted(vals, key=lambda r: (-float(vals[r]), r)); out = {}; last = None; lr = 0
    for pos, r in enumerate(order, 1):
        if last is None or not math.isclose(float(vals[r]), last, rel_tol=1e-12, abs_tol=1e-12): lr = pos
        out[r] = lr; last = float(vals[r])
    return out
rM, rP, rQ = comp_rank(m), comp_rank(p), comp_rank(q)
checks = {"h_vs_stored": all(close(h[r], c2["h"][r]) for r in ids), "Q_vs_stored": all(close(q[r], c2["q"][r]) for r in ids),
          "S_vs_stored": all(close(s[r], c3["s"][r]) for r in ids), "M_vs_stored": all(close(m[r], rows[r]["step12_multiplicative_joint_strength"]) for r in ids),
          "P_vs_stored": all(close(p[r], rows[r]["step13_weighted_additive_score"]) for r in ids),
          "rankM_vs_stored": all(rM[r] == rows[r]["multiplicative_rank"] for r in ids), "rankP_vs_stored": all(rP[r] == rows[r]["weighted_additive_rank"] for r in ids),
          "rankQ_vs_stored": all(rQ[r] == rows[r]["qfd_only_rank"] for r in ids),
          "weights_sum_1": abs(sum(wf.values()) - 1) < F(1, 10**9), "alpha_beta_sum_1": alpha + beta == 1,
          "relations_complete_no_null": len(rel) == len(k) * len(ids) and all(x in (0, 1, 3, 5, 7, 9) for x in rel.values()),
          "k_valid": all(isinstance(x, int) and 1 <= x <= 5 for x in k.values()),
          "ratings_valid_1_7_int": all(isinstance(ratings[r][d], int) and 1 <= ratings[r][d] <= 7 for r in ids for d in sw),
          "ids_scope_equal": set(ids) == set(c3["s"]) == set(c2["q"]) == set(rows), "min_max_distinct": hi != lo}
res["audit13"] = {"checks": checks, "h_min_max": [float(lo), float(hi)], "zero_Q": sorted(r for r in ids if q[r] == 0),
                  "zero_S": sorted(r for r in ids if s[r] == 0), "ties_M": {str(rank): sorted(r for r in ids if rM[r] == rank) for rank, n in collections.Counter(rM.values()).items() if n > 1},
                  "ties_P": {str(rank): sorted(r for r in ids if rP[r] == rank) for rank, n in collections.Counter(rP.values()).items() if n > 1},
                  "max_abs_diff": {"h": max(abs(float(h[r]) - c2["h"][r]) for r in ids), "Q": max(abs(float(q[r]) - c2["q"][r]) for r in ids),
                                   "S": max(abs(float(s[r]) - c3["s"][r]) for r in ids),
                                   "M": max(abs(float(m[r]) - rows[r]["step12_multiplicative_joint_strength"]) for r in ids)},
                  "top5_M": [r for r, _ in sorted(rM.items(), key=lambda x: (x[1], x[0]))[:5]]}
# ---------------- AUDIT 14: sensitivity
base_m = {r: rows[r]["multiplicative_rank"] for r in ids}; base_p = {r: rows[r]["weighted_additive_rank"] for r in ids}
ks = [3, 5, 10]
sc = c3["s"]
def stats(rank_new, rank_base=base_m):
    d = {"tau_b": kendall_tau_b(rank_base, rank_new), "spearman": rb.spearman_rho(rank_base, rank_new),
         "top3_overlap": len(rb.top_k(rank_base, 3) & rb.top_k(rank_new, 3)), "top5_overlap": len(rb.top_k(rank_base, 5) & rb.top_k(rank_new, 5)),
         "reversals": sum(1 for a, b in itertools.combinations(ids, 2) if (rank_base[a] - rank_base[b]) * (rank_new[a] - rank_new[b]) < 0),
         "top1_changed": sorted(rb.top_k(rank_base, 1)) != sorted(rb.top_k(rank_new, 1)), "top1": sorted(rb.top_k(rank_new, 1)), "max_shift": max(abs(rank_base[r] - rank_new[r]) for r in ids)}
    return d
def run_m(k_, rel_, s_=sc, w=ab):
    mm, err = rb._recompute_m(k_, rel_, ids, s_, w)
    return mm
scen = []
# k: every UR to every other valid level
for n in sorted(k):
    for t in range(1, 6):
        if t == k[n]: continue
        mm = run_m(dict(k, **{n: t}), rel)
        scen.append({"kind": "k", "target": n, "from": k[n], "to": t, **stats(mm)})
# r: every cell to its neighbouring levels (nonzero cells both ways; zero cells to 1 only: an assessed zero is a judgement, shown as 'raise 0->1')
LV = (0, 1, 3, 5, 7, 9)
for (n, rid), val in sorted(rel.items()):
    i = LV.index(val)
    for j in (i - 1, i + 1):
        if 0 <= j < len(LV):
            if val == 0 and LV[j] != 1: continue
            r2 = dict(rel); r2[(n, rid)] = LV[j]
            mm = run_m(k, r2)
            scen.append({"kind": "r", "target": f"{rid}|{n}", "from": val, "to": LV[j], **stats(mm)})
# SOC: every cell +-1
for rid in ids:
    for d in scoring.SOC_DIMS:
        for st in (-1, 1):
            x = ratings[rid][d] + st
            if not 1 <= x <= 7: continue
            r2 = {a: dict(b) for a, b in ratings.items()}; r2[rid][d] = x
            s2 = scoring.soc_weighted(r2, sw)
            scen.append({"kind": "soc", "target": f"{rid}:{d}", "from": ratings[rid][d], "to": x, **stats(run_m(k, rel, s2))})
# SOC weights (exploratory; only equal weights are the recorded development parameter)
wcombos = {"equal(1/3,1/3,1/3)[recorded]": (1/3, 1/3, 1/3), "C-heavy(.5,.25,.25)": (.5, .25, .25), "M-heavy(.25,.5,.25)": (.25, .5, .25),
           "Me-heavy(.25,.25,.5)": (.25, .25, .5), "C+M(.5,.5,0)": (.5, .5, 0.0), "Me-only(0,0,1)": (0.0, 0.0, 1.0)}
wres = {}
for name, w in wcombos.items():
    wd = dict(zip(scoring.SOC_DIMS, w))
    s2 = scoring.soc_weighted(ratings, wd)
    mm = run_m(k, rel, s2); wres[name] = stats(mm)
res["audit14_soc_weights"] = wres
# alpha / beta for the supplementary P
abres = {}
qd = c2["q"]
for a_ in [i / 10 for i in range(0, 11)]:
    rows_ = scoring.integrate(qd, sc, {"alpha": a_, "beta": round(1 - a_, 10)})
    pr = {r["requirement_id"]: r["weighted_additive_rank"] for r in rows_}
    abres[str(a_)] = {**stats(pr, base_p), "vs_M_tau_b": kendall_tau_b(base_m, pr), "vs_M_spearman": rb.spearman_rho(base_m, pr)}
res["audit14_alpha_beta_P"] = abres
res["audit14_M_vs_P_vs_QFD"] = {"M_vs_P": rb.agreement(base_m, base_p, ks), "M_vs_QFD": rb.agreement(base_m, rQ, ks)}
# summary of perturbation families
def fam(kind):
    xs = [x for x in scen if x["kind"] == kind]
    return {"n": len(xs), "min_tau_b": min(x["tau_b"] for x in xs), "min_spearman": min(x["spearman"] for x in xs), "max_shift": max(x["max_shift"] for x in xs),
            "top1_changed": sum(1 for x in xs if x["top1_changed"]), "top3_min_overlap": min(x["top3_overlap"] for x in xs),
            "top5_min_overlap": min(x["top5_overlap"] for x in xs), "max_reversals": max(x["reversals"] for x in xs)}
res["audit14_families"] = {kind: fam(kind) for kind in ("k", "r", "soc")}
infl = lambda kind, key: sorted([x for x in scen if x["kind"] == kind], key=key)[:12]
res["audit14_top1_changing"] = [{"kind": x["kind"], "target": x["target"], "from": x["from"], "to": x["to"], "new_top1": x["top1"]} for x in scen if x["top1_changed"]]
res["audit14_most_influential_k"] = [{"target": x["target"], "from": x["from"], "to": x["to"], "tau_b": x["tau_b"], "max_shift": x["max_shift"], "top1": x["top1"]} for x in infl("k", lambda x: x["tau_b"])]
res["audit14_most_influential_r"] = [{"target": x["target"], "from": x["from"], "to": x["to"], "tau_b": x["tau_b"], "max_shift": x["max_shift"], "top1": x["top1"]} for x in infl("r", lambda x: x["tau_b"])]
res["audit14_most_influential_soc"] = [{"target": x["target"], "from": x["from"], "to": x["to"], "tau_b": x["tau_b"], "max_shift": x["max_shift"]} for x in infl("soc", lambda x: x["tau_b"])]
# Monte Carlo rank uncertainty (seeded; simultaneous independent +-1 level perturbations, p=0.2 each element)
rng = random.Random(20261122)
N = 1500
rk = {r: [] for r in ids}; top1 = collections.Counter(); taus = []
for _ in range(N):
    k2 = {n: (min(5, max(1, x + rng.choice((-1, 1)))) if rng.random() < .2 else x) for n, x in k.items()}
    rel2 = dict(rel)
    for key, val in rel.items():
        if val and rng.random() < .2:
            j = LV.index(val) + rng.choice((-1, 1)); j = min(len(LV) - 1, max(1, j)); rel2[key] = LV[j]
    r2 = {a: {d: (min(7, max(1, x + rng.choice((-1, 1)))) if rng.random() < .2 else x) for d, x in b.items()} for a, b in ratings.items()}
    s2 = scoring.soc_weighted(r2, sw)
    mm = run_m(k2, rel2, s2)
    if mm is None: continue
    for r in ids: rk[r].append(mm[r])
    top1.update(rb.top_k(mm, 1)); taus.append(kendall_tau_b(base_m, mm))
def pct(xs, p_): xs = sorted(xs); return xs[min(len(xs) - 1, int(p_ * len(xs)))]
res["audit14_monte_carlo"] = {"draws": N, "seed": 20261122, "design": "each nonzero r, each k, each SOC cell perturbed by one valid neighbouring level with probability 0.2 (exploratory copies)",
                              "top1_frequency": {r: round(c / N, 4) for r, c in top1.most_common(6)}, "median_tau_b": sorted(taus)[len(taus) // 2], "min_tau_b": min(taus),
                              "rank_interval_5_50_95": {r: [pct(rk[r], .05), pct(rk[r], .5), pct(rk[r], .95)] for r in sorted(ids, key=lambda x: base_m[x])}}
res["note_zh"] = "數值敏感度只說明在合理的鄰近評估下排序會怎麼變，不是經驗上的不確定性；SOC 有 67 格是模擬值，所以 SOC 與權重的敏感度只能說明計算行為，不能代表心理支持結果。"
json.dump(res, open(OUT, "w"), ensure_ascii=False, indent=1, default=str)
print(json.dumps({"audit13": res["audit13"], "families": res["audit14_families"], "top1_changing_n": len(res["audit14_top1_changing"]),
                  "mc": {k_: v_ for k_, v_ in res["audit14_monte_carlo"].items() if k_ != "rank_interval_5_50_95"}}, ensure_ascii=False, default=str)[:4500])
