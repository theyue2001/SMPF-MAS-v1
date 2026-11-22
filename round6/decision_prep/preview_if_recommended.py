"""PREVIEW ONLY: what the decision package would look like if the researcher adopted the *single-valued* recommendations.
Nothing here is an approval: every status stays pending, no approver is recorded, no run is touched.
Writes preview_if_recommended.json (+ prints the report)."""
import json, sys, copy
sys.argv = [sys.argv[0]]  # scenarios.py reads argv; use its defaults
ns = {"__name__": "scen"}
src = open("scenarios.py").read()
exec(compile(src[:src.index("sc = {")], "scenarios_prefix", "exec"), ns)  # loads the run read-only + helpers
run_m, kk, withr, ranks_of, ids, PH, k, rel, base = (ns[x] for x in ("run_m", "kk", "withr", "ranks_of", "ids", "PH", "k", "rel", "base"))
from smpf_mas.ur_sensitivity import kendall_tau_b
import apply_check as ac
S = json.load(open("state.json"))
nullPH = {n: None for n in PH}
def summ(m):
    rk = ranks_of(m)
    return {"top1": sorted(r for r in ids if rk[r] == 1), "top5": sorted(ids, key=lambda r: (rk[r], r))[:5], "tau_b_vs_current": round(kendall_tau_b(base, m), 4)}
pv = {"P1 只採 D-01（15 項佔位 k 不提供）": summ(run_m(kk(**nullPH), rel)),
      "P2 D-01＋D-03(a) DR17×UR26=3": summ(run_m(kk(**nullPH), withr({("DR17", "UR26"): 3}))),
      "P3 P2＋D-02 取 UR26 k=2": summ(run_m(kk(**nullPH, UR26=2), withr({("DR17", "UR26"): 3}))),
      "P4 P2＋D-02 取 UR26 不提供 k": summ(run_m(kk(**nullPH, UR26=None), withr({("DR17", "UR26"): 3})))}
man = json.load(open("approved_decisions_TEMPLATE.json"))
prev = copy.deepcopy(man)
for d in prev["decisions"]:
    d["preview_only"] = True
    if d["id"] == "D-01":
        d["if_recommended"] = {"ops": [{"op": "set_k", "need_id": n, "value": None} for n in PH], "meaning": "15 項 UR 在新 run 的 G2 不提供 k（維持未評分）"}
    if d["id"] == "D-03":
        d["if_recommended"] = {"ops": [{"op": "set_r", "need_id": "UR26", "requirement_id": "DR17", "value": 3}], "meaning": "只含 (a) DR17×UR26 5→3；(b) DR17×UR14 須等 D-07（拆分）"}
    if d["id"] == "D-02":
        d["if_recommended"] = {"ops": [], "meaning": "建議為 null 或 2，二選一屬研究判斷——不預填"}
    if d["id"] == "D-21":
        d["if_recommended"] = {"ops": [], "meaning": "Claude 不選；設計團隊預登記"}
# in-memory only: flip to approved with the historical researcher id to see which ops the checker would accept against the SAME run (identity check)
tmp = copy.deepcopy(prev)
for d in tmp["decisions"]:
    if d.get("if_recommended", {}).get("ops"):
        d.update(status="approved", approved_by="PREVIEW-NOT-A-DECISION", decision_record_id="PREVIEW", ops=d["if_recommended"]["ops"])
rep = ac.evaluate(tmp, S, S)
out = {"warning": "PREVIEW ONLY - nothing approved, no run touched", "scenarios": pv, "apply_check_on_same_run": rep["summary"],
       "ops_checked": [{k: r.get(k) for k in ("decision", "op", "target", "value", "result")} for r in rep["rows"] if r.get("op")]}
prev["warning"] = out["warning"]
json.dump(prev, open("approved_decisions_PREVIEW_if_recommended.json", "w"), ensure_ascii=False, indent=1)
json.dump(out, open("preview_if_recommended.json", "w"), ensure_ascii=False, indent=1)
for n, x in pv.items(): print(n, x)
print(rep["summary"], [r["result"] for r in rep["rows"] if r.get("op")][:3])
