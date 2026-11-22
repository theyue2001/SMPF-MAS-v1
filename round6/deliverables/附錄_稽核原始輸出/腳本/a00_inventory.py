"""Round 6, Phase 0: inventory of the runs, sandboxes and exports (read-only)."""
import json, sys, glob, os
sys.path.insert(0, "/Users/adat/SMPF-MAS-v1")
from smpf_mas import integrity as integ, dependency
from smpf_mas.util import read_json

root = "/Users/adat/SMPF-MAS-v1/runs/DEV2_AC_INTERVIEW8"
runs = sorted(glob.glob(root + "/B1/*") + glob.glob(root + "/PILOT_SANDBOX/*"))
out = []
for d in runs:
    if not os.path.exists(d + "/run.json"):
        continue
    info = read_json(d + "/run.json")
    sb = read_json(d + "/sandbox.json") if os.path.exists(d + "/sandbox.json") else None
    v = integ.ReadOnlyView(d)
    try:
        gates = [(g["gate"], g["state"]) for g in dependency.gate_validity(v)]
        st = v.get("workflow/state") or {}
        n_entries = None
        e = {k: v.latest_version(k) for k in ("approved/G1", "approved/G2", "approved/G3", "approved/G4")}
    finally:
        v.close()
    ex = sorted(glob.glob(d + "/exports/*"))
    out.append({"dir": os.path.relpath(d, root), "run_id": info.get("run_id"), "engine_at_creation": info.get("engine_version"),
                "config": {k: (info.get("config") or {}).get(k) for k in ("handbook_rules", "rules_overlay", "evaluation_mode", "config_id")},
                "sandbox": None if not sb else {k: sb.get(k) for k in ("label", "forked_at", "decision_id", "engine_version", "parent_log_seq")},
                "phase": st.get("phase"), "status": st.get("status"), "gates": gates, "approval_versions": e,
                "exports": [os.path.basename(x) for x in ex]})
json.dump(out, open("/Users/adat/SMPF-MAS-v1/round6/inventory/runs_inventory.json", "w"), ensure_ascii=False, indent=1)
for o in out:
    print(o["dir"][-60:], o["run_id"][-12:], (o["sandbox"] or {}).get("label"), (o["sandbox"] or {}).get("engine_version"), o["phase"], o["status"], [g[1][:3] for g in o["gates"]], o["config"]["rules_overlay"])
