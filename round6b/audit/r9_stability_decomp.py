"""Round 9 Task 4 — ranking-stability decomposition (READ-ONLY, diagnostic; no formula or weight change).

Reads the stored G2 calculation, G3 ratings and G4 prioritisation of three runs through ReadOnlyView
(sqlite mode=ro) and recomputes with the unchanged formulas (h=Σk·r, Min–Max Q, S=Σw(x−1)/6, M=Q·S).
Exact Fraction values are used for the baseline checks; float+tolerance (rounded to 12 dp) for Monte Carlo.
Usage: python r9_stability_decomp.py OUT.json
"""
import json, sys, itertools, random
from fractions import Fraction as F
import numpy as np
sys.path.insert(0, "/Users/adat/SMPF-MAS-v1")
from smpf_mas import integrity as integ
from smpf_mas.views import current_approval
from smpf_mas.ur_sensitivity import kendall_tau_b

ROOT = "/Users/adat/SMPF-MAS-v1/"
R8 = json.load(open(ROOT + "round6b/fresh/run_dirs_r8.json"))
RUNS = {"PREV": "pilot_testing/DEV2-FRESH-R6B2-20261123/variants/B1/rep01/runs/DEV2_AC_INTERVIEW8/B1/RUN-20261123T012130-9cbe2b",
        "B1p": R8["B1"], "B2": R8["B2"]}
LEVELS = [0, 1, 3, 5, 7, 9]
SEED = 20261123
N_MC = 1500


def load(rd):
    v = integ.ReadOnlyView(ROOT + rd)
    ap2, ap3, ap4 = current_approval(v, "G2"), current_approval(v, "G3"), current_approval(v, "G4")
    c2 = v.get(ap2["calc_ref"]["key"], ap2["calc_ref"]["version"]); c3 = v.get(ap3["calc_ref"]["key"], ap3["calc_ref"]["version"])
    pri = v.get(ap4["prioritization_ref"]["key"], ap4["prioritization_ref"]["version"]); v.close()
    ids = list(c2["active_requirement_ids"]); urs = [r["need_id"] for r in c2["importance_used"]]
    k = np.array([dict((r["need_id"], r["score"]) for r in c2["importance_used"])[u] for u in urs], float)
    rel_d = {(x["need_id"], x["requirement_id"]): x["strength"] for x in c2["relations_used"]}
    r = np.array([[rel_d.get((u, d), 0) for d in ids] for u in urs], float)  # UR x DR
    rat = c3["ratings"]; dims = list(c3["weights"].keys())
    W = np.array([float(F(c3["weights"][x]).limit_denominator(10**6)) for x in dims])
    soc = np.array([[rat[d][x] for x in dims] for d in ids], float)  # DR x dim
    prov = c3["rating_provenance"]
    sim = np.array([[prov[d][x].get("source") != "candidate" for x in dims] for d in ids], bool)
    ph = np.array(["PLACEHOLDER" in str(rr.get("review_note") or "").upper() for rr in c2["importance_used"]], bool)
    al, be = [float(F(pri["integration_weights"][a]).limit_denominator(10**6)) for a in ("alpha", "beta")]
    eng_m = np.array([next(x for x in pri["requirements"] if x["requirement_id"] == d)["step12_multiplicative_joint_strength"] for d in ids])
    return dict(ids=ids, urs=urs, k=k, r=r, soc=soc, W=W, sim=sim, ph=ph, al=al, be=be, eng_m=eng_m, dims=dims)


def calc(k, r, soc, W):
    h = k @ r
    lo, hi = h.min(), h.max()
    q = (h - lo) / (hi - lo) if hi > lo else np.zeros_like(h)
    s = ((soc - 1) / 6) @ W
    return h, q, s, q * s


def rank(m):
    m = np.round(m, 12)
    return 1 + (m[None, :] > m[:, None]).sum(1)  # competition ranking (best rank shared on ties)


def tau(a, b):
    return kendall_tau_b({i: int(x) for i, x in enumerate(a)}, {i: int(x) for i, x in enumerate(b)})


def describe(D):
    k, r, soc, W, sim, ph = D["k"], D["r"], D["soc"], D["W"], D["sim"], D["ph"]
    h, q, s, m = calc(k, r, soc, W)
    rk = rank(m); n_ur, n_dr = r.shape
    out = {"n_UR": n_ur, "n_DR": n_dr, "r_positive_share": round(float((r > 0).mean()), 4),
           "mean_r_positive_per_DR": round(float((r > 0).sum(0).mean()), 2),
           "engine_vs_numpy_max_abs_diff_M": float(np.abs(m - D["eng_m"]).max())}
    ms = np.sort(m)[::-1]
    out["M_top1_margin_pct_of_M1"] = round(float((ms[0] - ms[1]) / ms[0] * 100), 2)
    out["M_top1_to_top5_spread_pct"] = round(float((ms[0] - ms[4]) / ms[0] * 100), 2)
    out["n_ties_at_M_rank1"] = int((rk == 1).sum())
    out["n_DRs_in_tied_M_groups"] = int(sum(1 for x in rk if (rk == x).sum() > 1))
    out["n_distinct_M_values"] = int(len(set(np.round(m, 12))))
    out["n_DRs_with_Q_equal_1"] = int((np.round(q, 12) == 1).sum())
    out["n_DRs_with_Q_zero"] = int((np.round(q, 12) == 0).sum())
    out["h_range"] = [float(h.min()), float(h.max())]
    out["h_distinct_values"] = int(len(set(h)))
    out["min_nonzero_gap_between_distinct_M"] = float(np.diff(np.unique(np.round(m, 12))).min())
    # placeholder k
    out["n_placeholder_k"] = int(ph.sum()); out["placeholder_ids"] = [u for u, p in zip(D["urs"], ph) if p]
    out["placeholder_share_of_URs_pct"] = round(float(ph.mean() * 100), 1)
    hp = k[ph] @ r[ph]; hr = k[~ph] @ r[~ph]
    out["placeholder_share_of_total_h_mass_pct"] = round(float(hp.sum() / h.sum() * 100), 1)
    vh = np.var(h)
    out["placeholder_cov_share_of_h_variance_pct"] = round(float(np.cov(hp, h, bias=True)[0, 1] / vh * 100), 1) if vh else None
    top5 = np.argsort(-m)[:5]; top5_ids = [D["ids"][i] for i in top5]
    out["baseline_top5"] = top5_ids
    out["placeholder_share_of_h_in_top5_DRs_pct"] = round(float(hp[top5].sum() / h[top5].sum() * 100), 1)
    # simulated SOC
    out["n_sim_cells"] = int(sim.sum()); out["sim_share_of_cells_pct"] = round(float(sim.mean() * 100), 1)
    sw = ((soc - 1) / 6) * W[None, :]
    ssim = (sw * sim).sum(1); sreal = (sw * ~sim).sum(1)
    out["sim_share_of_S_mass_pct"] = round(float(ssim.sum() / s.sum() * 100), 1)
    vs = np.var(s)
    out["sim_cov_share_of_S_variance_pct"] = round(float(np.cov(ssim, s, bias=True)[0, 1] / vs * 100), 1) if vs else None
    out["n_DRs_with_any_sim_cell"] = int(sim.any(1).sum())
    out["n_baseline_top5_with_sim_cell"] = int(sim.any(1)[top5].sum()); out["baseline_top5_with_sim_cell"] = [D["ids"][i] for i in top5 if sim.any(1)[i]]
    top10 = np.argsort(-m)[:10]; out["n_baseline_top10_with_sim_cell"] = int(sim.any(1)[top10].sum())
    out["sim_share_of_S_in_top5_DRs_pct"] = round(float(ssim[top5].sum() / s[top5].sum() * 100), 1)
    out["S_range"] = [round(float(s.min()), 4), round(float(s.max()), 4)]
    out["S_relative_spread_cv"] = round(float(s.std() / s.mean()), 3)
    out["Q_cv"] = round(float(q.std() / q.mean()), 3)
    return out


def perturb_step(base, mask, lo, hi, rng, allow_zero=True):
    """each member of mask moves by -1/0/+1 (clipped) — the same perturbation kind for every population."""
    x = base.copy(); idx = np.argwhere(mask)
    for i in idx:
        x[tuple(i)] = min(hi, max(lo, x[tuple(i)] + rng.choice((-1, 0, 1))))
    return x


def perturb_full(base, mask, lo, hi, rng):
    x = base.copy()
    for i in np.argwhere(mask):
        x[tuple(i)] = rng.randint(lo, hi)
    return x


def perturb_r(base, mask, rng):
    x = base.copy()
    for i in np.argwhere(mask):
        j = LEVELS.index(int(x[tuple(i)])); j = min(5, max(0, j + rng.choice((-1, 0, 1)))); x[tuple(i)] = LEVELS[j]
    return x


def mc(D, label, build, n=N_MC, seed=SEED):
    rng = random.Random(seed)
    k0, r0, soc0, W = D["k"], D["r"], D["soc"], D["W"]
    h0, q0, s0, m0 = calc(k0, r0, soc0, W); rk0 = rank(m0)
    flips = taus = t5s = rng_changed = 0
    ts = []
    for _ in range(n):
        k, r, soc = build(rng)
        h, q, s, m = calc(k, r, soc, W); rk = rank(m)
        same = set(np.where(rk == 1)[0]) == set(np.where(rk0 == 1)[0])
        flips += (not same)
        ts.append(tau(rk0, rk))
        t5s += len(set(np.argsort(-m0)[:5]) & set(np.argsort(-m)[:5]))
        rng_changed += int(h.argmax() != h0.argmax() or h.argmin() != h0.argmin())
    return {"top1_change_rate": round(flips / n, 4), "mean_tau_b": round(float(np.mean(ts)), 4), "p05_tau_b": round(float(np.percentile(ts, 5)), 4),
            "mean_top5_overlap": round(t5s / n, 3), "minmax_endpoint_change_rate": round(rng_changed / n, 4)}


def sample_mask(mask, m, rng):
    idx = [tuple(i) for i in np.argwhere(mask)]
    pick = rng.sample(idx, min(m, len(idx))); out = np.zeros_like(mask)
    for i in pick: out[i] = True
    return out


def study(D):
    k0, r0, soc0 = D["k"], D["r"], D["soc"]; ph = D["ph"]; sim = D["sim"]
    kph = ph; kreal = ~ph; rnz = r0 > 0
    res = {}
    res["PH_k_full_range_1to5"] = mc(D, "ph_full", lambda g: (perturb_full(k0, kph, 1, 5, g), r0, soc0))
    res["PH_k_step_pm1"] = mc(D, "ph_step", lambda g: (perturb_step(k0, kph, 1, 5, g), r0, soc0))
    res["real_k_step_pm1"] = mc(D, "rk_step", lambda g: (perturb_step(k0, kreal, 1, 5, g), r0, soc0))
    res["SIM_SOC_full_range_1to7"] = mc(D, "sim_full", lambda g: (k0, r0, perturb_full(soc0, sim, 1, 7, g)))
    res["SIM_SOC_step_pm1"] = mc(D, "sim_step", lambda g: (k0, r0, perturb_step(soc0, sim, 1, 7, g)))
    res["real_SOC_step_pm1"] = mc(D, "rs_step", lambda g: (k0, r0, perturb_step(soc0, ~sim, 1, 7, g)))
    res["real_r_adjacent_pm1_level"] = mc(D, "r_step", lambda g: (k0, perturb_r(r0, rnz, g), soc0))
    res["PH_k_and_SIM_full_range"] = mc(D, "both_full", lambda g: (perturb_full(k0, kph, 1, 5, g), r0, perturb_full(soc0, sim, 1, 7, g)))
    # count-matched to the previous run (8 placeholder k, 11 simulated SOC cells), sampled from this run's own sets
    res["PH_k_full_range_count_matched_8"] = mc(D, "ph8", lambda g: (perturb_full(k0, sample_mask(kph, 8, g), 1, 5, g), r0, soc0))
    res["SIM_SOC_full_range_count_matched_11"] = mc(D, "sim11", lambda g: (k0, r0, perturb_full(soc0, sample_mask(sim, 11, g), 1, 7, g)))
    return res


def scen_table(path):
    d = json.load(open(ROOT + path)); sc = d["scenarios"]
    k_keys = [x for x in sc if x[:2] in ("K1", "K2", "K4", "K5", "K∅")]; s_keys = [x for x in sc if x[:2] in ("S1", "S4", "S7")]
    ks = [x for x in sc if x.startswith("KS")]
    allk = k_keys + s_keys + ks
    ch = lambda keys: sum(1 for x in keys if not sc[x]["top1_same"])
    return {"n_scenarios": len(allk), "top1_changes_K": ch(k_keys), "top1_changes_S": ch(s_keys), "top1_changes_KS": ch(ks),
            "top1_changes_total": ch(allk), "min_tau_b_K": min(sc[x]["tau_b"] for x in k_keys), "min_tau_b_S": min(sc[x]["tau_b"] for x in s_keys),
            "min_tau_b_all": min(sc[x]["tau_b"] for x in allk), "tau_b_K_only_mean": round(float(np.mean([sc[x]["tau_b"] for x in k_keys])), 4),
            "tau_b_S_only_mean": round(float(np.mean([sc[x]["tau_b"] for x in s_keys])), 4),
            "top1_with_ties_in_any_scenario": sum(1 for x in allk if len(sc[x]["top1"]) > 1),
            "n_placeholder_k": len(d["k_placeholder_urs"]), "n_sim_cells": d["n_sim_cells"],
            "ur_removal_top1_changes": d["ur_removal_top1_changes"], "r_neighbor_top1_changes": f'{d["r_neighbor_top1_changes"]}/{d["n_r_neighbor_cases"]}'}


if __name__ == "__main__":
    out = {"seed": SEED, "n_mc": N_MC, "runs": {}}
    sc_paths = {"PREV": "round6b/fresh/run2_scen.json", "B1p": "round6b/fresh/r8_b1_scen.json", "B2": "round6b/fresh/r8_b2_scen.json"}
    for name, rd in RUNS.items():
        D = load(rd)
        out["runs"][name] = {"descriptive": describe(D), "stored_scenarios": scen_table(sc_paths[name]), "monte_carlo": study(D)}
        print(name, "done", flush=True)
    # structure-only comparison: PREV-sized exposure (8 placeholder / 11 sim) vs current exposure
    json.dump(out, open(sys.argv[1], "w"), ensure_ascii=False, indent=1)
