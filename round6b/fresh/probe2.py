import json,sys
sys.path.insert(0,"/Users/adat/SMPF-MAS-v1")
from smpf_mas import integrity as integ
v=integ.ReadOnlyView(sys.argv[1])
for k in ("audit/g2/proposals","audit/g2/qfd_translator","audit/g2/need_structurer","audit/g2/quality_checker","audit/g2/quality_checker/verification"):
    try: o=v.get(k)
    except Exception as e: o=None
    print(k, type(o).__name__, list(o.keys())[:20] if isinstance(o,dict) else None)
p=v.get("audit/g2/proposals")
for k,x in p.items():
    if isinstance(x,list) and x: print(k,len(x),json.dumps(x[0],ensure_ascii=False)[:420])
    elif isinstance(x,dict): print(k,{a:(len(b) if isinstance(b,(list,dict)) else b) for a,b in x.items()})
v.close()
