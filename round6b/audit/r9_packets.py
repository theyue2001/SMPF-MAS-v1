import json,subprocess
P="/Users/adat/SMPF-MAS-v1/pilot_testing/DEV2-R9-20261123"
d=json.loads(subprocess.run(["/opt/miniconda3/bin/python","-m","smpf_mas","pilot","next",P],capture_output=True,text=True,cwd="/Users/adat/SMPF-MAS-v1").stdout)
for run in d["runs"]:
    for a in run.get("actions") or []:
        if a.get("type")=="dispatch_subagent": print(run["variant_id"],a["subagent"],a["task"],a["packet_path"])
