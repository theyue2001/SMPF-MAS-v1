import json, sys, collections
sys.path.insert(0, "/Users/adat/SMPF-MAS-v1")
from smpf_mas import integrity as integ
R = open("/Users/adat/SMPF-MAS-v1/round6b/fresh/run2_dir.txt").read().strip()
if not R.startswith("/"): R = "/Users/adat/SMPF-MAS-v1/" + R
v = integ.ReadOnlyView(R); P = v.get("audit/g2/proposals"); v.close()
out = {"keys": sorted(P.keys())}
iss = P["issues"]
out["issues"] = len(iss)
out["concept"] = collections.Counter(x["assumption_concept"] for x in iss)
out["issue_fields"] = sorted(iss[0].keys())
out["conflicts"] = [(c["pair"], c["high_impact"]) for c in P["conflicts"]]
out["risk_levels"] = collections.Counter(r["level"] for r in P["risk_screen"])
out["verdict_counts"] = {f"{k[0]}:{k[1]}": n for k, n in collections.Counter((x["kind"], x["verdict"]) for xs in P["recheck_verdicts"].values() for x in xs).items()}
out["importance"] = collections.Counter(x.get("action") or x.get("proposal") for x in P["importance"]) if isinstance(P["importance"], list) else str(type(P["importance"]))
out["imp0"] = P["importance"][0]
print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
