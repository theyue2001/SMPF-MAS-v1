import json,sys
sys.path.insert(0,"/Users/adat/SMPF-MAS-v1")
from smpf_mas import integrity as integ
v=integ.ReadOnlyView(sys.argv[1]); p=v.get("audit/g2/proposals"); v.close()
rv=p["recheck_verdicts"]; print(type(rv).__name__, len(rv)); 
it=list(rv.items())[:3] if isinstance(rv,dict) else rv[:3]; print(json.dumps(it,ensure_ascii=False)[:700])
print(json.dumps(p["recheck_summary"],ensure_ascii=False)[:600]); print(p.get("verification_summary"))
print(json.dumps(p["issues"][0],ensure_ascii=False)[:900]); print(list(p["issues"][0].keys()))
print(list(p["coverage"][0].keys())); print(list(p["conflicts"][0].keys())); print(list(p["importance"][0].keys())); print(list(p["split_review"][0].keys()))
