"""Usage: scenarios.py [RUN_DIR [STATE.json [OUT.json]]]. Diagnostic sensitivity scenarios for the pending researcher decisions (exploratory copies; the approved baseline is never changed).
A k that is null is handled as 'UR removed from h' only as ONE diagnostic scenario; that is NOT an approved rule (not evaluated != 0)."""
import json, sys
sys.path.insert(0, "/Users/adat/SMPF-MAS-v1")
from smpf_mas import integrity as integ, robustness as rb
from smpf_mas.ur_sensitivity import kendall_tau_b
from smpf_mas.views import current_approval
RUN = sys.argv[1] if len(sys.argv) > 1 else "/Users/adat/SMPF-MAS-v1/runs/DEV2_AC_INTERVIEW8/PILOT_SANDBOX/RUN-20261121T080323-802c96-SBX-V01010-R5__PRC-20261122-02"
STATE = sys.argv[2] if len(sys.argv) > 2 else "state.json"
OUT_JSON = sys.argv[3] if len(sys.argv) > 3 else "scenarios.json"
v = integ.ReadOnlyView(RUN); ap2, ap3, ap4 = current_approval(v, "G2"), current_approval(v, "G3"), current_approval(v, "G4")
c2 = v.get(ap2["calc_ref"]["key"], ap2["calc_ref"]["version"]); c3 = v.get(ap3["calc_ref"]["key"], ap3["calc_ref"]["version"]); pri = v.get(ap4["prioritization_ref"]["key"], ap4["prioritization_ref"]["version"])
ids = list(ap2["active_requirement_ids"]); k = {r["need_id"]: r["score"] for r in c2["importance_used"]}
rel = {(x["need_id"], x["requirement_id"]): x["strength"] for x in c2["relations_used"]}; s = c3["s"]; ab = pri["integration_weights"]
base = {r["requirement_id"]: r["multiplicative_rank"] for r in pri["requirements"]}
v.close()
S = json.load(open(STATE)); PH = [u["need_id"] for u in S["urs"] if u["k_source"] == "researcher_rule_placeholder"]
assert len(PH) == 15
def run_m(k_, rel_):
    k_ = {n: x for n, x in k_.items() if x is not None}
    r_ = {key: x for key, x in rel_.items() if key[0] in k_}
    m, err = rb._recompute_m(k_, r_, ids, {r: s[r] for r in ids}, ab); assert not err, err
    return m
def ranks_of(m):  # rb._recompute_m already returns the engine's ranks (ties share the best rank)
    return dict(m)
def withr(ch):
    r2 = dict(rel)
    for (dr, ur), val in ch.items(): r2[(ur, dr)] = val
    return r2
def kk(**ch):
    k2 = dict(k)
    for n, x in ch.items(): k2[n] = x
    return k2
nullPH = {n: None for n in PH}
R17 = {("DR17", "UR26"): 3, ("DR17", "UR14"): 7}
sc = {
 "S0 現行（15 項佔位 k=1，未經證據支持；僅供對照，不是建議排名）": run_m(k, rel),
 "S1 15 項佔位 k 皆為 null（以『自 h 移除』診斷處理）": run_m(kk(**nullPH), rel),
 "S2 佔位 k=2（診斷上界之一）": run_m(kk(**{n: 2 for n in PH}), rel),
 "S3 佔位 k=3（診斷上界之二）": run_m(kk(**{n: 3 for n in PH}), rel),
 "S4 S1＋UR13 為 null": run_m(kk(**nullPH, UR13=None), rel),
 "S5 S4＋UR08=2、UR26=2（稽核 k 提案全套）": run_m(kk(**nullPH, UR13=None, UR08=2, UR26=2), rel),
 "S6 S4＋UR26 為 null": run_m(kk(**nullPH, UR13=None, UR26=None), rel),
 "S7 S4＋DR17×UR26=3、DR17×UR14=7": run_m(kk(**nullPH, UR13=None), withr(R17)),
 "S8 S5＋DR17×UR26=3、DR17×UR14=7": run_m(kk(**nullPH, UR13=None, UR08=2, UR26=2), withr(R17)),
 "S9 現行 k＋DR17×UR26=3、DR17×UR14=7": run_m(k, withr(R17)),
}
out = {"baseline_rank": base, "scenarios": {}}
for name, m in sc.items():
    rk = ranks_of(m)
    out["scenarios"][name] = {"rank": rk, "top5": sorted(ids, key=lambda r: (rk[r], r))[:5], "top1": sorted(r for r in ids if rk[r] == 1),
                              "tau_b_vs_current": round(kendall_tau_b(base, m), 4)}
rng = {r: [min(x["rank"][r] for x in out["scenarios"].values()), max(x["rank"][r] for x in out["scenarios"].values())] for r in ids}
out["rank_interval"] = rng
out["note"] = "診斷情境：k 為 null 的 UR 以自 h 移除處理只是一種診斷，不是核准的規則（未評估≠0）；佔位 k=2／3 只是上下界探索，不是估計值。"
json.dump(out, open(OUT_JSON, "w"), ensure_ascii=False, indent=1)
for n, x in out["scenarios"].items(): print(n[:50], x["top1"], x["top5"], x["tau_b_vs_current"])
print({r: rng[r] for r in sorted(ids, key=lambda r: base[r])[:8]})

# ---- single-decision grids (everything else = current approved values) ----
def top1_rank(m):
    rk = ranks_of(m); return sorted(r for r in ids if rk[r] == 1), rk["DR17"], rk["DR18"]
grid = {"r_DR17xUR26": {}, "r_DR17xUR14": {}, "k_UR26": {}, "k_UR13": {}, "r_both": {}}
for val in (5, 3, 1, 0): grid["r_DR17xUR26"][str(val)] = top1_rank(run_m(k, withr({("DR17", "UR26"): val})))
for val in (9, 7, 5, 3): grid["r_DR17xUR14"][str(val)] = top1_rank(run_m(k, withr({("DR17", "UR14"): val})))
for val in (3, 2, 1, None): grid["k_UR26"][str(val)] = top1_rank(run_m(kk(UR26=val), rel))
for val in (2, 1, None): grid["k_UR13"][str(val)] = top1_rank(run_m(kk(UR13=val), rel))
for a in (5, 3):
    for b in (9, 7): grid["r_both"][f"UR26={a},UR14={b}"] = top1_rank(run_m(k, withr({("DR17", "UR26"): a, ("DR17", "UR14"): b})))
# one-at-a-time: each placeholder UR set to null (others unchanged) -> does top-1 move?
ph_single = {n: top1_rank(run_m(kk(**{n: None}), rel)) for n in PH}
out["grid"] = grid; out["placeholder_single_null"] = ph_single
json.dump(out, open(OUT_JSON, "w"), ensure_ascii=False, indent=1)
print(json.dumps(grid, ensure_ascii=False)); print({n: x[0] for n, x in ph_single.items()})
