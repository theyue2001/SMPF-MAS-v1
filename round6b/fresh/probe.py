import json, sys
sys.path.insert(0, "/Users/adat/SMPF-MAS-v1")
from smpf_mas import integrity as integ
from smpf_mas.views import current_approval
RUN = sys.argv[1]
v = integ.ReadOnlyView(RUN); ap2, ap3, ap4 = current_approval(v, "G2"), current_approval(v, "G3"), current_approval(v, "G4")
c2 = v.get(ap2["calc_ref"]["key"], ap2["calc_ref"]["version"]); c3 = v.get(ap3["calc_ref"]["key"], ap3["calc_ref"]["version"]); pri = v.get(ap4["prioritization_ref"]["key"], ap4["prioritization_ref"]["version"])
print("c2", list(c2.keys())); print("c3", list(c3.keys())); print("pri", list(pri.keys()))
print({k: (type(x).__name__) for k, x in c3.items()})
for k in ("ratings","rating_provenance","soc_weights","weights"):
    if k in c3: print(k, json.dumps(c3[k], ensure_ascii=False)[:400])
print(json.dumps(pri["requirements"][0], ensure_ascii=False)[:500])
print(json.dumps(c2["importance_used"][:2], ensure_ascii=False)[:400]); print(json.dumps(c2["relations_used"][:2])[:300])
v.close()
