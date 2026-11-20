"""Score the v5 / v6 sandbox runs and aggregate the four metrics the researcher asked for."""
import json, subprocess, sys
from pathlib import Path
SP = Path(sys.argv[1]); L = Path(sys.argv[2]); PRJ = sys.argv[3]
C = L / "live/SYN_C_SLEEP_COMPLETE_V2/B1/RUN-20261109T053145-8314ab"
D = L / "live/SYN_D_ACTIVITY_COMPLETE_V2/B1/RUN-20261109T053147-06b20b"
DEV = str(SP / "dev")
runs = {  # name: (run, version, out dir, engine root, payload, truth)
    "C1_v5_r1": (C, 1, SP / "ev/v5", PRJ, None, None), "C1_v5_r2": (C, 1, SP / "e6/C1_v5_r2", PRJ, None, None),
    "C1_v6_r1": (C, 1, SP / "e6/C1_v6_r1", DEV, None, None), "C1_v6_r2": (C, 1, SP / "e6/C1_v6_r2", DEV, None, None),
    "D3_v5_r1": (D, 3, SP / "e6/D3_v5_r1", PRJ, None, None), "D3_v5_r2": (D, 3, SP / "e6/D3_v5_r2", PRJ, None, None),
    "D3_v6_r1": (D, 3, SP / "e6/D3_v6_r1", DEV, None, None), "D3_v6_r2": (D, 3, SP / "e6/D3_v6_r2", DEV, None, None),
    "DS_v5_r1": (D, 3, SP / "e6/DS_v5_r1", PRJ, SP / "e6/D_v3_seeded.json", SP / "e6/D_v3_seeded_truth.json"),
    "DS_v6_r1": (D, 3, SP / "e6/DS_v6_r1", DEV, SP / "e6/D_v3_seeded.json", SP / "e6/D_v3_seeded_truth.json"),
}
res = {}
for name, (run, ver, out, eng, pl, tr) in runs.items():
    if not list(out.glob("agent_tasks/*/output.json")):
        res[name] = None; continue
    cmd = [sys.executable, "-B", str(SP / "dev/tools/qc_firstpass_eval.py"), "score", str(run), "--version", str(ver),
           "--out", str(out), "--engine-root", eng] + (["--payload-file", str(pl)] if pl else []) + (["--truth-file", str(tr)] if tr else [])
    subprocess.run(cmd, capture_output=True, check=True)
    res[name] = json.loads((out / "score.json").read_text(encoding="utf-8"))
def typ(item):
    return "C" if item.startswith("roof:") else ("A" if item in A_ITEMS else "B")
A_ITEMS = {"DR01", "DR02", "DR05", "DR09", "DR13"}  # C v1 known items classified A in the 0.4.8 evaluation
rows = []
for name, r in res.items():
    if r is None:
        rows.append({"run": name, "status": "pending"}); continue
    det = set(r["detected_known"]); known = set(r["detected_known"]) | set(r["missed_known"])
    f_items = {f["subject"] for f in r["finding_list"]}
    roof_f = sorted(i for i in f_items if i.startswith("roof:"))
    row = {"run": name, "prompt": r["prompt_version"].split("@")[1][:2], "complete": r["coverage_complete"],
           "findings": r["findings"], "finding_items": len(f_items), "roof_findings": roof_f,
           "known": len(known), "detected": len(det), "extra": r["extra_items"]}
    if name.startswith("C1"):
        row["by_type"] = {t: f"{sum(1 for k in known if typ(k) == t and k in det)}/{sum(1 for k in known if typ(k) == t)}" for t in "ABC"}
    if name.startswith("DS"):
        row["seeds_detected"] = sorted(det); row["control_roof_findings"] = [i for i in roof_f if i not in known]
    rows.append(row)
cons = {}
for s in ("C1", "D3"):
    for v in ("v5", "v6"):
        a, b = res.get(f"{s}_{v}_r1"), res.get(f"{s}_{v}_r2")
        if a and b:
            items = set(a["verdicts"]) & set(b["verdicts"])
            agree = sum(a["verdicts"][i] == b["verdicts"][i] for i in items)
            fa = {f["subject"] for f in a["finding_list"]}; fb = {f["subject"] for f in b["finding_list"]}
            cons[f"{s}_{v}"] = {"verdict_agreement": f"{agree}/{len(items)}", "finding_item_jaccard":
                               round(len(fa & fb) / len(fa | fb), 3) if (fa | fb) else 1.0, "both": sorted(fa & fb),
                               "only_r1": sorted(fa - fb), "only_r2": sorted(fb - fa)}
print(json.dumps({"rows": rows, "consistency": cons}, ensure_ascii=False, indent=1))
(SP / "e6/aggregate.json").write_text(json.dumps({"rows": rows, "consistency": cons, "scores": res}, ensure_ascii=False, indent=1), encoding="utf-8")
