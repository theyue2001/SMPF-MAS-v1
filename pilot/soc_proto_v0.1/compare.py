"""Before/after comparison (read-only): current outputs vs SOC-PROTO 0.1-pilot expectations.

"Before" = the current stored SOC output of each case (C v1, D v2).
"After"  = what the pilot protocol would permit, require or flag. No new LLM
output exists; nothing here is a rating. Writes comparison.json and
comparison.md next to this file.
"""
import glob
import json
import os

import soc_pilot_check as chk

HERE = os.path.dirname(os.path.abspath(__file__))
LIVE = "C:/Users/YueLiao/AppData/Local/Temp/claude/9905ed52388a956f/1fa9be18-0037-4626-89cb-ee67cea3b9e4/scratchpad/live/"
SRC = {"C": "SYN_C_SLEEP_COMPLETE_V2/B1/*/agent_tasks/soc_evaluator__evaluate_soc__a1__*/output.json",
       "D": "SYN_D_ACTIVITY_COMPLETE_V2/B1/*/agent_tasks/soc_evaluator__evaluate_soc__a2__*/output.json"}
DIMS = ("comprehensibility", "manageability", "meaningfulness")
SHORT = {"comprehensibility": "C", "manageability": "M", "meaningfulness": "Me"}


def load(case):
    with open(glob.glob(LIVE + SRC[case])[0], encoding="utf-8") as f:
        return json.load(f)


def main():
    proto = chk.load_protocol()
    rows, summary = [], {}
    for case in "CD":
        out, cfg = load(case), chk.load_config(case)
        fs = chk.check_output(out, cfg, proto)
        idx = {}
        for f in fs:
            idx.setdefault((f["dr"], f["dim"]), []).append(f)
        for a in out["assessments"]:
            rid = a["requirement_id"]
            for dim in DIMS:
                v = a["ratings"][dim]
                code = cfg["drs"][rid]["coding"].get(dim) if dim != "meaningfulness" else None
                cls = code["class"] if code else "-"
                cell = idx.get((rid, dim), [])
                rules = [f["rule"] for f in cell]
                if v is None:
                    cur = "abstain"
                    if dim == "meaningfulness":
                        after = "abstain stays" if any(r in ("D2-ABSTAIN", "R-ME-ADJ") for r in rules) else "assess link (D2); abstain stays valid"
                    else:
                        after = "abstain required (H1)" if cls == "hypothesis_only" else "candidate permitted (D1); abstain stays valid"
                else:
                    cur = "rated"
                    bad = [f["rule"] for f in cell if f["level"] in ("fail", "warn")]
                    after = "conforms" if not bad else "flag: " + ",".join(sorted(set(bad)))
                src = "D1" if dim != "meaningfulness" else "D2"
                changed = after not in ("conforms", "abstain stays", "abstain required (H1)") or (v is None and cls == "hypothesis_only" and False)
                rows.append({"case": case, "dr": rid, "dim": SHORT[dim], "current": cur, "class": cls, "boundary": bool(code and code.get("boundary")),
                             "after": after, "from": src, "behavior_change": changed or after.startswith("flag")})
        status_bad = sorted({f["dr"] for f in fs if f["rule"] == "R-STATUS"})
        summary[case] = {"findings": chk.summarize(fs), "status_label_flags": status_bad,
                         "d1_cells": [f"{r['dr']}:{r['dim']}" for r in rows if r["case"] == case and r["from"] == "D1" and r["after"].startswith("candidate permitted")],
                         "d1_none_class": [f"{r['dr']}:{r['dim']}" for r in rows if r["case"] == case and r["class"] == "none" and r["current"] == "abstain"],
                         "d1_hypothesis": [f"{r['dr']}:{r['dim']}" for r in rows if r["case"] == case and r["class"] == "hypothesis_only" and r["current"] == "abstain"],
                         "d2_check": [f"{f['dr']}" for f in fs if f["rule"] == "D2-CHECK"],
                         "d2_abstain": [f"{f['dr']}" for f in fs if f["rule"] == "D2-ABSTAIN"],
                         "d2_warn": [f"{f['dr']}" for f in fs if f["rule"] in ("R-ME-ADJ", "R-ME-CTX") and f["level"] == "warn"],
                         "fails": [f"{f['dr']}:{f['rule']}" for f in fs if f["level"] == "fail"]}
    with open(os.path.join(HERE, "comparison.json"), "w", encoding="utf-8") as f:
        json.dump({"summary": summary, "rows": rows}, f, ensure_ascii=False, indent=1)
    lines = ["| case | DR | dim | current | coded class | after the pilot protocol | from |", "|---|---|---|---|---|---|---|"]
    for r in rows:
        if r["behavior_change"] or r["current"] == "abstain":
            lines.append("| %s | %s | %s | %s | %s%s | %s | %s |" % (r["case"], r["dr"], r["dim"], r["current"], r["class"], " (boundary)" if r["boundary"] else "", r["after"], r["from"]))
    with open(os.path.join(HERE, "comparison.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(json.dumps(summary, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
