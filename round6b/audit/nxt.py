"""Compact view of the fresh run: phase/status, pending packets, open human requests (issue codes summarised)."""
import json, subprocess, sys, collections
P = "/Users/adat/SMPF-MAS-v1/pilot_testing/DEV2-FRESH-R6B2-20261123"
PY = "/opt/miniconda3/bin/python"
r = subprocess.run([PY, "-m", "smpf_mas", "pilot", "next", P], capture_output=True, text=True, cwd="/Users/adat/SMPF-MAS-v1")
d = json.loads(r.stdout)
run = d["runs"][0]; print(run["status"], run["phase"])
for a in run.get("actions") or []:
    print(" ACTION", a.get("type"), a.get("subagent"), a.get("task"), "answered=" + str(a.get("answered")))
    print("   ", a.get("packet_path", "")[-95:])
rd = run["run_dir"]
rv = subprocess.run([PY, "-m", "smpf_mas", "review", rd], capture_output=True, text=True, cwd="/Users/adat/SMPF-MAS-v1")
try:
    j = json.loads(rv.stdout)
except Exception:
    print(rv.stdout[:800]); sys.exit()
reqs = j if isinstance(j, list) else j.get("open_requests") or j.get("requests") or []
for q in reqs:
    iss = q.get("issues") or []
    c = collections.Counter(i.get("code") for i in iss)
    print(" REQUEST", q.get("request_id"), q.get("gate_id") or q.get("gate"), q.get("status"), "allowed=", q.get("allowed_decisions"))
    print("   issues:", dict(c))
