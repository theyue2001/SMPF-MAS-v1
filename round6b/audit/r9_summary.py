import sys, json
sys.path.insert(0, "/Users/adat/SMPF-MAS-v1")
from smpf_mas.workflow import open_context
from smpf_mas.exports import model as M
from smpf_mas import rank_stability
out = {}
for tag, f in (("R9", "run_dirs_r9.json"), ("R8", "run_dirs_r8.json")):
    d = json.load(open(f"/Users/adat/SMPF-MAS-v1/round6b/fresh/{f}"))
    for var in ("B1", "B2"):
        key = var if tag == "R9" else {"B1": "B1", "B2": "B2"}[var]
        R = "/Users/adat/SMPF-MAS-v1/" + d[key]
        import shutil, tempfile
        tmp = tempfile.mkdtemp(); dst = tmp + "/run"; shutil.copytree(R, dst)
        ctx = open_context(dst)
        m = M.collect(ctx, dst, draft=True)
        st = rank_stability.analyse(m)
        rk = m.get("rankings") or []
        def top(field, n=5):
            rows = sorted(rk, key=lambda r: -r[field]); return [r["requirement_id"] for r in rows[:n]]
        fields = [k for k in (rk[0] if rk else {}) if "step12" in k or "step13" in k or "qfd" in k.lower()]
        needs = m.get("needs") or []
        out[f"{tag}-{var}"] = {"n_ur": len(needs), "n_dr": len(rk), "final": m.get("final"), "fields": fields,
            "top5": {f_: top(f_) for f_ in fields if isinstance(rk[0][f_], (int, float))},
            "stability": st, "n_placeholder_k": st and st["n_placeholder_k"]}
        shutil.rmtree(tmp, ignore_errors=True)
json.dump(out, open("/Users/adat/SMPF-MAS-v1/round6b/deliverables/ROUND9_RERUN/summary_numbers.json", "w"), ensure_ascii=False, indent=1, default=str)
for k, v in out.items():
    s = v["stability"] or {}
    print(k, v["n_ur"], v["n_dr"], (v["final"] or {}).get("method"), "lead", (s.get("lead_rank1_over_rank2") or {}).get("share_of_rank1"), "nearTie", s.get("near_tie_groups_in_top"), "phk", v["n_placeholder_k"])
    for f_, t in v["top5"].items(): print("   ", f_, t)
    for mk in s.get("top", []): print("    mark", mk["requirement_id"], mk["rank"], mk["simulated_soc_dimensions"], None if mk["placeholder_k_share_of_h"] is None else round(mk["placeholder_k_share_of_h"],2))
