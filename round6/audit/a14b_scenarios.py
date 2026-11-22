"""Round 6 AUDIT 10 / 14: scenario analysis of the agents' alternative scores (exploratory copies; the approved baseline is never changed)."""
import json, sys, itertools
sys.path.insert(0, "/Users/adat/SMPF-MAS-v1")
from smpf_mas import integrity as integ, robustness as rb, scoring
from smpf_mas.ur_sensitivity import kendall_tau_b
from smpf_mas.views import current_approval
RUN = "/Users/adat/SMPF-MAS-v1/runs/DEV2_AC_INTERVIEW8/PILOT_SANDBOX/RUN-20261121T080323-802c96-SBX-V01010-R5__PRC-20261122-02"
v = integ.ReadOnlyView(RUN); ap2, ap3, ap4 = current_approval(v, "G2"), current_approval(v, "G3"), current_approval(v, "G4")
c2 = v.get(ap2["calc_ref"]["key"], ap2["calc_ref"]["version"]); c3 = v.get(ap3["calc_ref"]["key"], ap3["calc_ref"]["version"]); pri = v.get(ap4["prioritization_ref"]["key"], ap4["prioritization_ref"]["version"])
ids = list(ap2["active_requirement_ids"]); k = {r["need_id"]: r["score"] for r in c2["importance_used"]}
rel = {(x["need_id"], x["requirement_id"]): x["strength"] for x in c2["relations_used"]}; s = c3["s"]; ab = pri["integration_weights"]
base = {r["requirement_id"]: r["multiplicative_rank"] for r in pri["requirements"]}
b = "/Users/adat/SMPF-MAS-v1/round6/agent_tasks/"
A = json.load(open(b + "r6_A_need_audit/output.json")); C = json.load(open(b + "r6_C_matrix_roof_audit/output.json"))
placeholders = [x["need_id"] for x in json.load(open(b + "r6_A_need_audit/task.json"))["inputs"]["k_cards"] if x["k_source"] == "researcher_rule_placeholder"]
def ranks(k_, rel_, ids_=ids, s_=s):
    sub = {r: s_[r] for r in ids_}
    m, err = rb._recompute_m(k_, rel_, ids_, sub, ab); return m
def st(m):
    return {"top1": sorted(rb.top_k(m, 1)), "top3": sorted(rb.top_k(m, 3)), "top5": sorted(rb.top_k(m, 5)), "tau_b": round(kendall_tau_b(base, m), 4),
            "spearman": round(rb.spearman_rho(base, m), 4), "top3_overlap": len(rb.top_k(base, 3) & rb.top_k(m, 3)), "top5_overlap": len(rb.top_k(base, 5) & rb.top_k(m, 5)),
            "max_shift": max(abs(base[r] - m[r]) for r in ids), "top1_changed": sorted(rb.top_k(m, 1)) != sorted(rb.top_k(base, 1))}
out = {"baseline_top5": sorted(base, key=lambda r: (base[r], r))[:5], "placeholders": placeholders}
sc = {}
# k scenarios
for lvl in (2, 3):
    sc[f"placeholders_k={lvl}"] = st(ranks({n: (lvl if n in placeholders else x) for n, x in k.items()}, rel))
keep = {n: x for n, x in k.items() if n not in placeholders}
rel_keep = {key: x for key, x in rel.items() if key[0] in keep}
sc["placeholders_dropped_(UR removed from h)"] = st(ranks(keep, rel_keep))
kp = {x["need_id"]: x["proposed_k"] for x in A["k_audit"]}
agent_k = {n: (kp[n] if kp[n] is not None else None) for n in k}
drop_null = {n: x for n, x in agent_k.items() if x is not None}
sc["agent_k_proposal_(null URs dropped)"] = st(ranks(drop_null, {key: x for key, x in rel.items() if key[0] in drop_null}))
sc["agent_k_proposal_(non-null changes only: UR08=2, UR26=2)"] = st(ranks({n: (kp[n] if (kp[n] is not None and kp[n] != x and n not in placeholders) else x) for n, x in k.items()}, rel))
# relation scenarios from the agents' alternatives
alts = {(x["requirement_id"], x["need_id"]): x["alternative_strength"] for x in C["nonzero_review"] if x["alternative_strength"] not in (None, x["current"])}
lowers = {key: a for key, a in alts.items() if a < rel[(key[1], key[0])]}; raises = {key: a for key, a in alts.items() if a > rel[(key[1], key[0])]}
addl = {(x["requirement_id"], x["need_id"]): x["proposed_strength"] for x in C["additional_candidates"]}
lowers_b = {(x["requirement_id"], x["need_id"]): x["proposed_strength"] for x in C["stage_b_verdicts"] if x["verdict"] == "lower"}
def with_rel(changes):
    r2 = dict(rel)
    for (dr, ur), val in changes.items(): r2[(ur, dr)] = val
    return r2
sc["all_agent_alternatives_(%d cells)" % len(alts)] = st(ranks(k, with_rel(alts)))
sc["agent_lowers_only_(%d)" % (len(lowers) + len(lowers_b))] = st(ranks(k, with_rel({**lowers, **lowers_b})))
sc["agent_raises_only_(%d)" % len(raises)] = st(ranks(k, with_rel(raises)))
sc["additional_zero_to_one_candidates_(3)"] = st(ranks(k, with_rel(addl)))
sc["lowers_+_additional_candidates"] = st(ranks(k, with_rel({**lowers, **lowers_b, **addl})))
single = {}
for key, a in sorted(alts.items()):
    m = ranks(k, with_rel({key: a})); single[f"{key[0]}|{key[1]} {rel[(key[1], key[0])]}->{a}"] = st(m)
top1_single = {n: x for n, x in single.items() if x["top1_changed"]}
# focused: the three high-impact cells together and in pairs
special = {("DR17", "UR26"): 3, ("DR17", "UR14"): 7, ("DR32", "UR13"): 0, ("DR01", "UR26"): 1}
sc["DR17xUR26=3"] = st(ranks(k, with_rel({("DR17", "UR26"): 3}))); sc["DR17xUR26=0"] = st(ranks(k, with_rel({("DR17", "UR26"): 0})))
sc["DR17xUR14=7"] = st(ranks(k, with_rel({("DR17", "UR14"): 7})))
sc["DR17xUR26=3 & DR17xUR14=7"] = st(ranks(k, with_rel({("DR17", "UR26"): 3, ("DR17", "UR14"): 7})))
sc["DR17xUR26=0 & DR17xUR14=7"] = st(ranks(k, with_rel({("DR17", "UR26"): 0, ("DR17", "UR14"): 7})))
sc["DR32xUR13=0"] = st(ranks(k, with_rel({("DR32", "UR13"): 0})))
# DR17's own margin: h and Q
h = scoring.qfd_importance(k, ids, rel); q = scoring.minmax_qfd(h)
mval = {r["requirement_id"]: r["step12_multiplicative_joint_strength"] for r in pri["requirements"]}
order = sorted(ids, key=lambda r: -mval[r])
out["top_margin"] = {"top1": order[0], "M_top1": mval[order[0]], "M_top2": mval[order[1]], "M_top3": mval[order[2]], "h_DR17": h["DR17"], "Q_DR17": q["DR17"], "S_DR17": s["DR17"]}
out["scenarios"] = sc; out["single_alternative_cells"] = single; out["single_cells_changing_top1"] = {n: x["top1"] for n, x in top1_single.items()}
out["note_zh"] = "替代 r 與 k 來自稽核代理的提案或擾動，只用於情境分析；不改核准基線。k 為 null（代理棄權）的 UR 在情境中以「從 h 移除」處理，這是一種情境，不是核准的規則。"
json.dump(out, open("/Users/adat/SMPF-MAS-v1/round6/audit/a14b_scenarios.json", "w"), ensure_ascii=False, indent=1)
print(json.dumps({"top_margin": out["top_margin"], "single_top1_changing": out["single_cells_changing_top1"], **{n: {k_: x[k_] for k_ in ("top1", "tau_b", "top3_overlap", "top5_overlap", "max_shift", "top1_changed")} for n, x in sc.items()}}, ensure_ascii=False)[:5000])
