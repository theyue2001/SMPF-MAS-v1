"""Case C versus Case D under the SAME candidate criteria, and the effect of refinements R1 to R3 (read-only).

Nothing here copies a rating from one case to the other: levels come from the criteria applied to each cell's own
coded characteristics. Existing candidates are shown only as what they are (a rating or an abstention). For an
abstained cell the table exposes only eligibility. Writes comparison_v03.json and comparison_v03.md.
"""
import glob
import json
import os
from collections import Counter

import check_v03 as chk
import ladder

HERE = os.path.dirname(os.path.abspath(__file__))
PILOT = os.path.dirname(HERE)
LIVE = "C:/Users/YueLiao/AppData/Local/Temp/claude/9905ed52388a956f/1fa9be18-0037-4626-89cb-ee67cea3b9e4/scratchpad/live/"
SRC = {"C": "SYN_C_SLEEP_COMPLETE_V2/B1/*/agent_tasks/soc_evaluator__evaluate_soc__a1__*/output.json",
       "D": "SYN_D_ACTIVITY_COMPLETE_V2/B1/*/agent_tasks/soc_evaluator__evaluate_soc__a2__*/output.json"}
OK = ("conforms", "calibrate", "off", "eligible")
DIMNAME = {"C": "comprehensibility", "M": "manageability", "Me": "meaningfulness"}
SIGNAMES = {"comprehensibility": ("n_main", "bound", "central", "verified", "open_dep", "hyp_only", "user_ev", "absence_documented"),
            "manageability": ("n_types", "auto_recovery", "access", "narrow", "verified", "open_dep", "hyp_only", "user_ev", "absence_documented"),
            "meaningfulness": ("tier", "link", "verified", "open_dep", "ruled")}


def load(case):
    with open(glob.glob(LIVE + SRC[case])[0], encoding="utf-8") as f:
        return json.load(f)


def v02_statuses():
    with open(os.path.join(PILOT, "soc_proto_v0.2_proposal", "comparison_v02.json"), encoding="utf-8") as f:
        v = json.load(f)
    out = {}
    for case, c in v["cases"].items():
        for rid, d in c["per_dr"].items():
            for dim, st in d["cells"].items():
                out[(case, rid, dim)] = st
    return out


def main():
    outs = {c: load(c) for c in "CD"}
    adjs = chk.load_adjudications()
    old = v02_statuses()
    res = {"status": "CANDIDATE; analyst coding; no ratings generated; nothing copied between cases", "cases": {}, "groups": [], "r_effects": []}
    for case in "CD":
        rows = chk.cell_table(outs[case], case, adjs)
        coding, cfg = chk.load_coding(case), chk.load_cfg(case)
        basis = Counter()
        for r in rows:
            if r["status"] == "eligible":
                _, why = ladder.level(DIMNAME[r["dim"]], chk.attrs_from_coding(coding, cfg, r["dr"], DIMNAME[r["dim"]], adjs, case))
                basis["N" if why == "none" else "T"] += 1
            before = old.get((case, r["dr"], r["dim"]))
            if before and before != r["status"]:
                res["r_effects"].append({"case": case, "dr": r["dr"], "dim": r["dim"], "v0.2": before, "v0.3": r["status"], "depends_on": r["depends_on"]})
        by = {}
        for r in rows:
            by.setdefault(r["dr"], []).append(r)
        per_dr = {}
        for rid, cells in by.items():
            st = {c["dim"]: c["status"] for c in cells}
            kind = ("fully_assessable" if all(s in OK for s in st.values()) else
                    "must_remain_abstained" if any(s in ("abstain_required", "rated_must_abstain") for s in st.values()) else
                    "conditional_on_researcher")
            per_dr[rid] = {"cells": st, "assessability": kind,
                           "blocking": [d for d, s in st.items() if s in ("abstain_required", "rated_must_abstain", "needs_adjudication")]}
        hyp = sum(1 for d in coding["drs"].values() if d["hypothesis_elements"])
        res["cases"][case] = {
            "cell_status": dict(Counter(r["status"] for r in rows)), "eligible_basis": dict(basis),
            "boundary_cells": sorted(f"{r['dr']}:{r['dim']}" for r in rows if r["boundary"]),
            "deltas_of_existing_candidates": {f"{r['dr']}:{r['dim']}": r["delta"] for r in rows if r["status"] in ("calibrate", "off")},
            "rated_must_abstain": sorted(f"{r['dr']}:{r['dim']}" for r in rows if r["status"] == "rated_must_abstain"),
            "drs_with_hypothesis_labels": f"{hyp}/{len(coding['drs'])}",
            "per_dr": per_dr}
    g = chk.equivalence_groups(list(outs.items()), adjs)
    for (dim, sig), cells in sorted(g.items(), key=lambda x: str(x)):
        cases = {c for c, _, _ in cells}
        rated = [c for c in cells if c[2] is not None]
        mixed = 0 < len(rated) < len(cells)
        if len(cells) >= 2 and (len(cases) == 2 or chk.spread(cells) > 0 or mixed):
            named = dict(zip(SIGNAMES[dim], sig))
            res["groups"].append({"dim": dim, "characteristics": named, "cells": [[c, r, v] for c, r, v in cells],
                                  "cross_case": len(cases) == 2, "spread": chk.spread(cells), "rated_and_abstained_mix": mixed})
    with open(os.path.join(HERE, "comparison_v03.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    lines = ["# C 與 D 等價準則比較（候選；不複製評分）\n"]
    for case in "CD":
        c = res["cases"][case]
        lines.append(f"## {case}\n- 格狀態：{c['cell_status']}\n- 可提候選的格（依據）：{c['eligible_basis']}\n- 邊界格：{c['boundary_cells']}\n- 現有候選的偏差：{c['deltas_of_existing_candidates']}\n- 評分但規則要求棄權：{c['rated_must_abstain']}\n- 帶設計假設標示的 DR：{c['drs_with_hypothesis_labels']}\n")
        for rid, d in c["per_dr"].items():
            lines.append(f"- {rid}：{d['assessability']}；{d['cells']}；阻擋 {d['blocking']}")
    lines.append("\n## R1 至 R3 對格狀態的影響（相對 v0.2）")
    for e in res["r_effects"]:
        lines.append(f"- {e['case']} {e['dr']} {e['dim']}：{e['v0.2']} → {e['v0.3']}（依賴 {e['depends_on']}）")
    lines.append("\n## 等價特徵群（跨案例或有差距或評分與棄權並存）")
    for gr in res["groups"]:
        lines.append(f"- {gr['dim']} {gr['characteristics']}：{gr['cells']}；差距 {gr['spread']}；評分與棄權並存 {gr['rated_and_abstained_mix']}")
    with open(os.path.join(HERE, "comparison_v03.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    for case in "CD":
        c = res["cases"][case]
        print(case, c["cell_status"], c["eligible_basis"], c["drs_with_hypothesis_labels"])
        print("  ", {k: v["assessability"] for k, v in c["per_dr"].items()})
    print("R effects:", len(res["r_effects"]))
    for e in res["r_effects"]:
        print("  ", e)
    for gr in res["groups"]:
        print(gr["dim"], gr["characteristics"], gr["cells"], "spread", gr["spread"], "mix" if gr["rated_and_abstained_mix"] else "", "cross" if gr["cross_case"] else "")


if __name__ == "__main__":
    main()
