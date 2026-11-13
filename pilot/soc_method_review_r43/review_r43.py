#!/usr/bin/env python
"""Round 43 review helper: classifies the 39 D3-B cells and tabulates meaningfulness evidence reach.

READ-ONLY with respect to everything except this directory. It reads pilot/d3b (the single D3-B record, never written),
the v0.1 case configs (analyst evidence classes), the case fixture and the SOP file. It assigns NO ratings: every number
it prints comes from pilot/d3b/run1/output.json or from the rater's own `uncertainties`; classes are labels of how a
cell was reached, not scores. Writes classification_r43.json and classification_r43.md next to this file.

Usage:  PYTHONDONTWRITEBYTECODE=1 python -B pilot/soc_method_review_r43/review_r43.py
"""
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PILOT = os.path.dirname(HERE)
ROOT = os.path.dirname(PILOT)
D3B = os.path.join(PILOT, "d3b")
OUTPUT = os.path.join(D3B, "run1", "output.json")
TASK = os.path.join(D3B, "run1", "task.json")
ANALYSIS = os.path.join(D3B, "ANALYSIS_R42.json")
CFG_C = os.path.join(PILOT, "soc_proto_v0.1", "case_config_C.json")
CFG_D = os.path.join(PILOT, "soc_proto_v0.1", "case_config_D.json")
FIXTURE_C = os.path.join(ROOT, "data", "cases", "SYN_C_SLEEP_COMPLETE_V2.json")
SOP = os.path.join(ROOT, "02_SMPF_Method_Rules", "03_SOC心理支持評估SOP.md")
OUT_JSON = os.path.join(HERE, "classification_r43.json")
OUT_MD = os.path.join(HERE, "classification_r43.md")

DIM_SHORT = {"comprehensibility": "C", "manageability": "M", "meaningfulness": "Me"}

# The five classes asked for in the round-43 review (task 1). 2 has two sub-types by the declared basis.
CLASS_LABEL = {
    1: "直接使用者證據",
    2: "證據為本、理論性設計評估",
    3: "僅設計假設（棄權）",
    4: "證據不足（棄權）",
    5: "未決方法學決定（棄權）",
}
SUBTYPE_LABEL = {"T": "T 對 DR 文字的預期支持評估", "N": "N 文件化缺席"}

# Evidence that the analyst/M-package coding treats as NOT goal_value but that could be re-read as an explicit goal,
# value or importance (docs/SOC_DECISION_PACKAGE_M1_M6_20261111.md section 4.2: E01 a preference for a control
# mechanism; E04 and E19 only imply a sleep intention). They are boundary evidence for decision R-7, never ratings.
BORDERLINE = ("E01", "E04", "E19")

# The nine reading choices the rater recorded (docs/SOC_PILOT_D3B_RESULTS_R42_20261112.md section 6.2). `cells` are the
# cells whose level or status the rater says would change under the other reading; `alt` is the rater's own stated
# outcome (uncertainties 2-8) and `alt_source` says where it comes from. `group` is the reviewer's assessment (round 43):
#   A existing or registered rules settle it (a check of the text, no new decision)
#   B clarification of an authorised rule to record (no rule change)
#   C researcher decision needed (a provisional interpretation, or a conflict between two authorisations)
READINGS = {
    "R-1": {"title": "設計假設標示的範圍", "group": "A", "cells": ["DR01:M"], "alt": {"DR01:M": "abstain"},
            "alt_source": "uncertainty 2"},
    "R-2": {"title": "DR04 暫停狀態與預計恢復時間的顯示", "group": "B", "cells": ["DR04:C"], "alt": {"DR04:C": 4},
            "alt_source": "uncertainty 3"},
    "R-3": {"title": "「系統不自行推測」是否為常設界限 e", "group": "C", "cells": ["DR05:C", "DR11:C", "DR10:C"],
            "alt": {"DR05:C": 2, "DR11:C": 2, "DR10:C": 3}, "alt_source": "uncertainty 4"},
    "R-4": {"title": "「窄」（單一開關或二選一）", "group": "A", "cells": ["DR03:M", "DR09:M"],
            "alt": {"DR03:M": 5}, "alt_source": "uncertainty 5 (DR09 alternative not stated by the rater)"},
    "R-5": {"title": "開放依賴是否阻擋 6", "group": "B", "cells": ["DR08:Me", "DR11:Me"],
            "alt": {"DR08:Me": 6, "DR11:Me": 6}, "alt_source": "uncertainty 7"},
    "R-6": {"title": "R2-B 資訊型資源（關聯 UR 只要求知道、看到）", "group": "C",
            "cells": ["DR06:M", "DR07:M", "DR08:M", "DR12:M"],
            "alt": {"DR06:M": 3, "DR07:M": 3, "DR08:M": 3, "DR12:M": 3},
            "alt_source": "R41 decision package section 3 table, v0.2 column (e alone = 3 at most); not stated by the rater"},
    "R-7": {"title": "意義感 goal_value 界線（偏好、願望是否算）", "group": "C", "cells": [], "alt": {},
            "alt_source": "uncertainty 8 (no level stated)"},
    "R-8": {"title": "未決設計決定不評分", "group": "A", "cells": [], "alt": {}, "alt_source": "uncertainty 10"},
    "R-9": {"title": "證據獨立性（E03/E19、E20/E18）", "group": "A", "cells": [], "alt": {}, "alt_source": "uncertainty 11"},
}
GROUP_LABEL = {"A": "既有或已登錄的規則可定（核對文字即可，不需新決定）",
               "B": "澄清既有授權規則（記錄即可，不改規則）",
               "C": "需要研究者決定（暫定解釋，或兩項授權互相衝突）"}


def sha256(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def jl(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def sop_line(n):
    with open(SOP, encoding="utf-8") as fh:
        return fh.read().splitlines()[n - 1]


def load():
    return {"output": jl(OUTPUT), "task": jl(TASK), "analysis": jl(ANALYSIS), "cfg_c": jl(CFG_C),
            "fixture": jl(FIXTURE_C)}


def me_reach(data):
    """Per DR: evidence reachable under SOP procedure step 1 (the DR's own list plus the source evidence of its linked
    URs), restricted to the evidence in the packet, with the analyst class of each item."""
    packet_ev = {e["evidence_id"]: e for e in data["task"]["inputs"]["evidence"]}
    needs = {n["need_id"]: n for n in data["task"]["inputs"]["linked_needs"]}
    cls = {k: v["class"] for k, v in data["cfg_c"]["evidence"].items()}
    eligible = {k for k, v in data["cfg_c"]["evidence"].items() if v.get("me_eligible")}
    ctx = {k: v["context_id"] for k, v in packet_ev.items()}
    goal_ctx = sorted({ctx[k] for k in eligible if k in ctx})
    rows = []
    for dr in data["task"]["inputs"]["approved_requirements"]:
        ids = set(dr["evidence_ids"])
        for ur in dr["linked_need_ids"]:
            ids |= set(needs[ur].get("evidence_ids") or [])
        ids = sorted(i for i in ids if i in packet_ev)
        rows.append({
            "dr": dr["requirement_id"],
            "reach": ids,
            "goal_value": [i for i in ids if i in eligible],
            "borderline": [i for i in ids if i in BORDERLINE],
            "classes": {i: cls.get(i) for i in ids},
            "contexts": sorted({ctx[i] for i in ids}),
            "shares_context_with_goal_value": bool({ctx[i] for i in ids} & set(goal_ctx)),
        })
    no_goal = [r for r in rows if not r["goal_value"]]
    by_item = {b: [r["dr"] for r in no_goal if b in r["borderline"]] for b in BORDERLINE}
    wish_only = sorted({d for b in ("E01", "E04") for d in by_item[b]})
    any_border = sorted({d for b in BORDERLINE for d in by_item[b]})
    return {"rows": rows, "goal_value_ids": sorted(eligible & set(packet_ev)), "goal_value_contexts": goal_ctx,
            "borderline_ids": list(BORDERLINE), "borderline_to_drs": by_item,
            "drs_without_goal_value_in_reach": [r["dr"] for r in no_goal],
            "drs_with_wish_evidence_E01_E04": wish_only, "drs_with_any_borderline": any_border,
            "drs_without_any_borderline": sorted(set(r["dr"] for r in no_goal) - set(any_border))}


def d_reach(data_cfg_d=None):
    """Case D (analyst coding, v0.1 case config): which DRs have goal_value evidence in their own list or linked URs
    (tier S or L), and which only in the same context (tier C). Used only to compare evidence composition."""
    cfg = data_cfg_d or jl(CFG_D)
    s, l, c, none = [], [], [], []
    for dr, v in cfg["drs"].items():
        own, linked, ctx_only = v["own_goal_evidence"], v["goal_evidence_own_or_linked"], v["goal_evidence_context_only"]
        if own:
            s.append(dr)
        elif linked:
            l.append(dr)
        elif ctx_only:
            c.append(dr)
        else:
            none.append(dr)
    goal_ids = sorted(k for k, v in cfg["evidence"].items() if v.get("me_eligible"))
    return {"tier_S": s, "tier_L": l, "tier_C_only": c, "none": none, "goal_value_ids": goal_ids,
            "evidence_items": len(cfg["evidence"]), "drs": len(cfg["drs"])}


def classify_cells(data):
    reach = {r["dr"]: r for r in me_reach(data)["rows"]}
    readings_by_cell = {}
    for rid, r in READINGS.items():
        for c in r["cells"]:
            readings_by_cell.setdefault(c, []).append(rid)
    cells = []
    for a in data["analysis"]["cells"]:
        rating, basis, reason = a["rating"], a["basis"], a["abstain_reason"]
        if rating is not None:
            primary = 1 if basis == "U" else 2
            sub = basis if basis in ("T", "N") else None
        else:
            sub = None
            primary = {"hypothesis_only": 3, "no_goal_value": 4, "needs_resolution": 5}[reason]
        flags = list(readings_by_cell.get(a["cell"], []))
        border = []
        if a["dim"] == "Me" and reason == "no_goal_value":
            border = reach[a["dr"]]["borderline"]
            if border:
                flags.append("R-7")
        cells.append({"cell": a["cell"], "dr": a["dr"], "dim": a["dim"], "rating": rating, "basis": basis,
                      "abstain_reason": reason, "primary": primary, "subtype": sub,
                      "decision_dependencies": sorted(set(flags)), "borderline_evidence": border,
                      "protocol_category": a["category"]})
    return cells


def counts(cells):
    out = {"cells": len(cells), "rated": sum(1 for c in cells if c["rating"] is not None),
           "abstained": sum(1 for c in cells if c["rating"] is None),
           "by_primary": {}, "theory_by_subtype": {}}
    for k in CLASS_LABEL:
        out["by_primary"][str(k)] = sum(1 for c in cells if c["primary"] == k)
    for s in ("T", "N"):
        out["theory_by_subtype"][s] = sum(1 for c in cells if c["primary"] == 2 and c["subtype"] == s)
    return out


H1_WORDS = ("labelled", "flagged")


def low_cells(data):
    """The 13 rated cells at level 3 or below, with how each level was reached and which decisions it leans on."""
    by_cell = {c["cell"]: c for c in classify_cells(data)}
    coded = {x["cell"]: x for x in data["analysis"]["low_levels"]}
    appraisal = {x["cell"]: x["appraisal_text"] for x in data["analysis"]["cells"]}
    rows = []
    for cell, low in coded.items():
        c = by_cell[cell]
        if c["subtype"] == "N":
            nature = "文件化缺席（N）"
        elif low["coded_reason"] == "bound_only":
            nature = "只有常設界限（T，階梯上限 3）"
        else:
            nature = "界限讀法有爭議（T，R-3／H1 殘餘）"
        rows.append({"cell": cell, "rating": c["rating"], "basis": c["subtype"], "analyst_coded_reason": low["coded_reason"],
                     "nature": nature, "decision_dependencies": c["decision_dependencies"],
                     "uses_user_evidence": bool(low["ev_ids"]),
                     "excludes_labelled_content": any(w in appraisal[cell] for w in H1_WORDS)})
    return rows


def build(data=None):
    data = data or load()
    cells = classify_cells(data)
    reach = me_reach(data)
    return {
        "source": {"output_sha256": sha256(OUTPUT), "analysis_sha256": sha256(ANALYSIS), "task_sha256": sha256(TASK),
                   "note": "labels only; no rating is assigned or changed by this script"},
        "class_labels": {str(k): v for k, v in CLASS_LABEL.items()},
        "counts": counts(cells),
        "cells": cells,
        "me_reach": reach,
        "d_reach": d_reach(),
        "low_cells": low_cells(data),
        "readings": {rid: {k: v for k, v in r.items()} for rid, r in READINGS.items()},
    }


def res(c):
    return str(c["rating"]) if c["rating"] is not None else "棄權（%s）" % c["abstain_reason"]


def md_cells(b):
    lines = ["| 格 | 結果 | 主分類 | 依據 | 決策依賴 |", "|---|---|---|---|---|"]
    for c in b["cells"]:
        basis = SUBTYPE_LABEL[c["subtype"]][0] if c["subtype"] else ("U" if c["primary"] == 1 else "—")
        deps = "、".join(c["decision_dependencies"]) or "—"
        lines.append("| %s | %s | %d %s | %s | %s |" % (c["cell"], res(c), c["primary"], CLASS_LABEL[c["primary"]], basis, deps))
    return "\n".join(lines)


def md_matrix(b):
    """13 DR x 3 dimension overview: rating or 棄 plus the class code ([1] user evidence, [2T]/[2N] theory appraisal,
    [3] hypothesis only, [4] insufficient evidence, [5] unresolved decision)."""
    by = {c["cell"]: c for c in b["cells"]}
    lines = ["| DR | 可理解性 | 可管理性 | 意義感 |", "|---|---|---|---|"]
    for n in range(1, 14):
        row = ["DR%02d" % n]
        for dim in ("C", "M", "Me"):
            c = by["DR%02d:%s" % (n, dim)]
            code = "%d%s" % (c["primary"], c["subtype"] or "")
            row.append("%s [%s]" % (c["rating"] if c["rating"] is not None else "棄", code))
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def md_reach(b):
    r = b["me_reach"]
    lines = ["| DR | 可及證據（自身＋關聯 UR） | goal_value | 邊界證據 | 與 goal_value 同情境 |", "|---|---|---|---|---|"]
    for x in r["rows"]:
        lines.append("| %s | %s | %s | %s | %s |" % (x["dr"], "、".join(x["reach"]), "、".join(x["goal_value"]) or "—",
                                                      "、".join(x["borderline"]) or "—",
                                                      "是" if x["shares_context_with_goal_value"] else "否"))
    return "\n".join(lines)


def md_low(b):
    lines = ["| 格 | 級 | 性質 | 決策依賴 |", "|---|---|---|---|"]
    for x in b["low_cells"]:
        lines.append("| %s | %s | %s | %s |" % (x["cell"], x["rating"], x["nature"], "、".join(x["decision_dependencies"]) or "—"))
    return "\n".join(lines)


def md_readings(b):
    lines = ["| # | 讀法 | 處理類別 | 另一讀法下會變動的格（評分者自述） |", "|---|---|---|---|"]
    for rid, r in b["readings"].items():
        alt = "；".join("%s→%s" % (c, v) for c, v in r["alt"].items()) or "—"
        lines.append("| %s | %s | %s %s | %s |" % (rid, r["title"], r["group"], GROUP_LABEL[r["group"]], alt))
    return "\n".join(lines)


def write(b):
    with open(OUT_JSON, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(b, fh, ensure_ascii=False, indent=1, sort_keys=True)
        fh.write("\n")
    parts = ["## matrix", "", md_matrix(b), "", "## cells", "", md_cells(b), "", "## me_reach", "", md_reach(b), "",
             "## low_cells", "", md_low(b), "", "## readings", "", md_readings(b), ""]
    with open(OUT_MD, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(parts))


DOC = os.path.join(ROOT, "docs", "SOC_D3B_METHOD_REVIEW_R43_20261112.md")
TEMPLATE = os.path.join(HERE, "REVIEW_TEMPLATE_r43.md")


def render_doc(b=None):
    """The review document = the hand-written template with its five generated tables substituted in."""
    b = b or build()
    with open(TEMPLATE, encoding="utf-8") as fh:
        text = fh.read()
    subs = {"{{MATRIX}}": md_matrix(b), "{{CELLS}}": md_cells(b), "{{ME_REACH}}": md_reach(b), "{{LOW}}": md_low(b),
            "{{READINGS}}": md_readings(b)}
    for key, value in subs.items():
        if key not in text:
            raise ValueError("template is missing marker " + key)
        text = text.replace(key, value)
    if "{{" in text:
        raise ValueError("template has an unfilled marker")
    return text


MANIFEST = os.path.join(HERE, "MANIFEST_r43.json")
STATUS_DOC = os.path.join(ROOT, "docs", "STATUS_AUDIT_R43_20261112.md")
REGISTERED = ("review_r43.py", "REVIEW_TEMPLATE_r43.md", "classification_r43.json", "classification_r43.md",
              "tests/__init__.py", "tests/test_review_r43.py")


def build_manifest():
    """Hashes of this directory's files (tested) and of the two documents (informational: they may be edited), plus the
    hashes of the read-only inputs the classification was computed from."""
    return {
        "note": "traceability only; not a pre-registration. The classification labels cells; it assigns no rating.",
        "registered": {f: sha256(os.path.join(HERE, f)) for f in REGISTERED},
        "documents_informational": {os.path.relpath(p, ROOT).replace("\\", "/"): sha256(p) for p in (DOC, STATUS_DOC)},
        "inputs_read_only": {os.path.relpath(p, ROOT).replace("\\", "/"): sha256(p)
                             for p in (OUTPUT, TASK, ANALYSIS, CFG_C, CFG_D, SOP)},
    }


def main():
    b = build()
    write(b)
    if "--doc" in sys.argv:
        with open(DOC, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(render_doc(b))
    if "--manifest" in sys.argv:
        with open(MANIFEST, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(build_manifest(), fh, ensure_ascii=False, indent=1, sort_keys=True)
            fh.write("\n")
    print(json.dumps(b["counts"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
