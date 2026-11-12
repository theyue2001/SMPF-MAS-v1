"""G3 assessability and cross-case comparison under the v0.2 PROPOSAL (read-only; existing outputs only).

Exposes statuses and deltas of EXISTING candidates. For abstained cells it exposes only eligibility and the
basis class (N or T), never a level. Writes comparison_v02.json and comparison_v02.md. Not a rating.
"""
import glob
import json
import os
from collections import Counter

import check_v02 as chk
import ladder

HERE = os.path.dirname(os.path.abspath(__file__))
LIVE = "C:/Users/YueLiao/AppData/Local/Temp/claude/9905ed52388a956f/1fa9be18-0037-4626-89cb-ee67cea3b9e4/scratchpad/live/"
SRC = {"C": "SYN_C_SLEEP_COMPLETE_V2/B1/*/agent_tasks/soc_evaluator__evaluate_soc__a1__*/output.json",
       "D": "SYN_D_ACTIVITY_COMPLETE_V2/B1/*/agent_tasks/soc_evaluator__evaluate_soc__a2__*/output.json"}
OK = ("conforms", "calibrate", "off", "eligible")


def load(case):
    with open(glob.glob(LIVE + SRC[case])[0], encoding="utf-8") as f:
        return json.load(f)


def main():
    outs = {c: load(c) for c in "CD"}
    res = {"status": "PROPOSAL; analyst coding; no ratings generated", "cases": {}, "groups": []}
    lines = []
    for case in "CD":
        rows = chk.cell_table(outs[case], case)
        coding, cfg = chk.load_coding(case), chk.load_cfg(case)
        basis = Counter()
        for r in rows:
            if r["status"] == "eligible":
                dim = {"C": "comprehensibility", "M": "manageability", "Me": "meaningfulness"}[r["dim"]]
                _, why = ladder.level(dim, chk.attrs_from_coding(coding, cfg, r["dr"], dim))
                basis["N" if why == "none" else "T"] += 1
        by = {}
        for r in rows:
            by.setdefault(r["dr"], []).append(r)
        per_dr = {}
        for rid, cells in by.items():
            st = {c["dim"]: c["status"] for c in cells}
            if all(s in OK for s in st.values()):
                kind = "fully_assessable"
            elif any(s in ("abstain_required", "rated_must_abstain") for s in st.values()):
                kind = "must_remain_abstained"
            else:
                kind = "conditional_on_adjudication"
            per_dr[rid] = {"cells": st, "assessability": kind,
                           "blocking": [d for d, s in st.items() if s in ("abstain_required", "rated_must_abstain", "needs_adjudication")]}
        res["cases"][case] = {
            "cell_status": dict(Counter(r["status"] for r in rows)),
            "eligible_basis": dict(basis),
            "boundary_cells": sorted(f"{r['dr']}:{r['dim']}" for r in rows if r["boundary"]),
            "deltas_of_existing_candidates": {f"{r['dr']}:{r['dim']}": r["delta"] for r in rows if r["status"] in ("calibrate", "off")},
            "rated_must_abstain": sorted(f"{r['dr']}:{r['dim']}" for r in rows if r["status"] == "rated_must_abstain"),
            "per_dr": per_dr,
        }
    g = chk.equivalence_groups(list(outs.items()))
    for (dim, sig), cells in sorted(g.items(), key=lambda x: str(x)):
        cases = {c for c, _, _ in cells}
        if len(cells) >= 2 and (len(cases) == 2 or chk.spread(cells) > 0):
            res["groups"].append({"dim": dim, "signature": list(sig), "cells": [list(c) for c in cells], "spread": chk.spread(cells),
                                  "cross_case": len(cases) == 2})
    with open(os.path.join(HERE, "comparison_v02.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    for case in "CD":
        c = res["cases"][case]
        lines.append(f"## {case}\n- 格狀態：{c['cell_status']}\n- 可提候選的格（依據）：{c['eligible_basis']}\n- 邊界格：{c['boundary_cells']}\n- 現有候選的偏差：{c['deltas_of_existing_candidates']}\n- 評分但規則要求棄權：{c['rated_must_abstain']}\n")
        for rid, d in c["per_dr"].items():
            lines.append(f"- {rid}：{d['assessability']}；{d['cells']}；阻擋 {d['blocking']}")
    lines.append("\n## 等價特徵群（跨案例）")
    for gr in res["groups"]:
        lines.append(f"- {gr['dim']} {gr['signature']}：{gr['cells']}，差距 {gr['spread']}")
    with open(os.path.join(HERE, "comparison_v02.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(json.dumps({k: {x: v[x] for x in ("cell_status", "eligible_basis", "rated_must_abstain")} for k, v in res["cases"].items()}, ensure_ascii=False, indent=1))
    for case in "CD":
        print(case, {k: v["assessability"] for k, v in res["cases"][case]["per_dr"].items()})
    for gr in res["groups"]:
        print(gr["dim"], gr["signature"], gr["cells"], gr["spread"], "cross" if gr["cross_case"] else "")


if __name__ == "__main__":
    main()
