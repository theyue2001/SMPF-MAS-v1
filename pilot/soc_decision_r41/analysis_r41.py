"""Round-41 decision-package analysis (read-only: no LLM, no engine import, no run write).

Every number cited in docs/SOC_PILOT_DECISION_PACKAGE_R41_20261112.md is produced here and written to
analysis_r41.json. The v0.3-candidate package is IMPORTED, never modified.

Reads: v0.3 ladder, checker, analyst coding and adjudications; the stored candidate outputs of Case C (attempt 1)
and Case D (attempts 1 and 2) with their task packets (under the live scratch directory, read only).
Writes: analysis_r41.json and d3b_acceptance_criteria_PROPOSED.json in this directory.

LIMITS: the coding is the analyst's (not independent); the R2 variant table is a reading of the DR text and the
linked UR wording, not a rating; nothing here approves a score, a rule, or D3-B.
"""
import glob
import itertools
import json
import os
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
PILOT = os.path.dirname(HERE)
V03 = os.path.join(PILOT, "soc_proto_v0.3_candidate")
sys.path.insert(0, V03)
import check_v03 as chk  # noqa: E402
import ladder  # noqa: E402

LIVE = "C:/Users/YueLiao/AppData/Local/Temp/claude/9905ed52388a956f/1fa9be18-0037-4626-89cb-ee67cea3b9e4/scratchpad/live/"
RUN_SRC = {
    "C_a1": ("C", "SYN_C_SLEEP_COMPLETE_V2/B1/*/agent_tasks/soc_evaluator__evaluate_soc__a1__*/"),
    "D_a1": ("D", "SYN_D_ACTIVITY_COMPLETE_V2/B1/*/agent_tasks/soc_evaluator__evaluate_soc__a1__*/"),
    "D_a2": ("D", "SYN_D_ACTIVITY_COMPLETE_V2/B1/*/agent_tasks/soc_evaluator__evaluate_soc__a2__*/"),
}
DIMS = ("comprehensibility", "manageability", "meaningfulness")
SHORT = {"comprehensibility": "C", "manageability": "M", "meaningfulness": "Me"}
TF = (False, True)

# ---- R2: information-type features on the manageability "e" branch (no a-d mechanism, no automatic recovery) -------
# (case, DR, feature in the DR text, linked UR, wording that must occur in that UR, demand class, function beyond
#  understanding). Demand class is read from the approved UR wording (SOP procedure 1), not from the rater.
R2_CELLS = [
    ("C", "DR06", "每則建議附具體理由，建議卡片或詳情頁直接可見", "UR06", "知道", "know_see", "no"),
    ("C", "DR07", "詳情頁「資料來源」區塊列出所用資料類別", "UR13", "知道", "know_see", "no"),
    ("C", "DR08", "每週回顧頁顯示每晚實際入睡、與目標差值與一週差距", "UR07", "看到", "know_see", "no"),
    ("C", "DR12", "首頁與設定頁預告當晚預定提醒時間", "UR11", "知道", "know_see", "no"),
    ("D", "DR01", "分享前逐項預覽清單；未顯示前不能完成分享", "UR01", "知道", "know_see", "boundary"),
    ("D", "DR05", "每個數值與縮寫旁的中文白話說明", "UR05", "看懂", "know_see", "no"),
    ("D", "DR06", "圖表軸標、單位、圖例與點選說明", "UR05", "看懂", "know_see", "no"),
    ("D", "DR07", "今日活動量相較平常的一句話結論與比較基準", "UR06", "知道", "know_see", "no"),
    ("D", "DR09", "兩週數值、差值與方向文字", "UR08", "看見", "know_see", "no"),
]
R2_CONTROLS = [  # same e branch, shown for completeness
    ("C", "DR10", "提醒語氣（無資訊內容）", None, None, "none", "none"),
    ("D", "DR08", "詳細圖表與數值保留在摘要頁或由單一入口可達", "UR07", "取得", "access", "access"),
]

# ---- DR text clauses whose position relative to the labelled provisional-assumption passages matters ---------------
CLAUSES = {
    ("C", "DR05"): "系統不依任何資料自行判定或標記使用者「壓力大」",
    ("C", "DR11"): "未填寫時不顯示任何理由，系統不自行推測或代填個人理由",
    ("C", "DR13"): "可用性測試中受測者能在不關閉整個 App 的通知的情況下完成暫停或調整睡前提醒",
}


def jl(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def live_file(pattern):
    files = glob.glob(LIVE + pattern)
    if not files:
        raise FileNotFoundError(pattern)
    return files[0]


def load_runs():
    runs = {}
    for name, (case, pat) in RUN_SRC.items():
        runs[name] = {"case": case, "output": jl(live_file(pat + "output.json")), "packet": jl(live_file(pat + "task.json"))}
    return runs


def labelled_spans(text):
    """Spans [i, j) of full-width parenthesised segments (nesting respected) that contain the word 假設."""
    spans, i, n = [], 0, len(text)
    while i < n:
        if text[i] == "（":
            depth, j = 1, i + 1
            while j < n and depth:
                depth += (text[j] == "（") - (text[j] == "）")
                j += 1
            if "假設" in text[i:j]:
                spans.append((i, j))
            i = j
        else:
            i += 1
    return spans


def clause_outside_labels(text, clause):
    k = text.find(clause)
    if k < 0:
        return None
    return not any(a < k + len(clause) and k < b for a, b in labelled_spans(text))


# ---------------------------------------------------------------------------------------------------------------------
def r2_variants(runs, codings, cfgs, adjs):
    packets = {"C": runs["C_a1"]["packet"], "D": runs["D_a2"]["packet"]}
    rows = []
    for case, rid, feature, ur, verb, demand, beyond in R2_CELLS + R2_CONTROLS:
        coded = chk.attrs_from_coding(codings[case], cfgs[case], rid, "manageability", adjs, case)
        linked = {u["need_id"]: u["text"] for u in packets[case]["inputs"]["linked_needs"]}
        dr = next(r for r in packets[case]["inputs"]["approved_requirements"] if r["requirement_id"] == rid)
        grounded = None if ur is None else (ur in dr["linked_need_ids"] and verb in linked.get(ur, ""))
        has_info_or_access = demand != "none"

        def lv(e, coded=coded):
            a = dict(coded)
            a["e"] = e
            level, why = ladder.manageability_level(a)
            return [level, why]
        rows.append({
            "case": case, "dr": rid, "feature": feature, "ur": ur, "ur_text": linked.get(ur) if ur else None,
            "ur_verb": verb, "ur_wording_grounded": grounded, "demand_class": demand, "beyond_understanding": beyond,
            "levels": {
                "A_access_only_v0.3": lv(coded["e"]),
                "B_conditional_strict": lv(beyond == "access"),
                "B_conditional_liberal": lv(beyond in ("access", "boundary")),
                "C_any_information_v0.2": lv(has_info_or_access),
            }})
    summary = {}
    for v in rows[0]["levels"]:
        summary[v] = {"level2": sorted(f"{r['case']} {r['dr']}" for r in rows if r["levels"][v][0] == 2),
                      "level3": sorted(f"{r['case']} {r['dr']}" for r in rows if r["levels"][v][0] == 3)}
    base = {f"{r['case']} {r['dr']}": r["levels"]["A_access_only_v0.3"][0] for r in rows}
    diffs = {}
    for v in ("B_conditional_strict", "B_conditional_liberal", "C_any_information_v0.2"):
        diffs[v] = sorted(f"{r['case']} {r['dr']}" for r in rows if r["levels"][v][0] != base[f"{r['case']} {r['dr']}"])
    return {"cells": rows, "summary": summary, "cells_differing_from_A": diffs,
            "demand_classes": dict(Counter(r["demand_class"] for r in rows if r["ur"]))}


# ---------------------------------------------------------------------------------------------------------------------
def group_id(dim, named):
    if dim == "comprehensibility":
        if named["hyp_only"] and named["n_main"] == 0:
            return "G4"
        if named["bound"] and named["n_main"] == 0 and named["verified"]:
            return "G2"
        if named["n_main"] == 1 and named["central"] and named["verified"] and named["user_ev"] and not named["open_dep"]:
            return "G6"
    elif dim == "manageability":
        if named["hyp_only"] and named["n_types"] == 0:
            return "G4"
        if named["n_types"] == 0 and not (named["auto_recovery"] or named["access"] or named["hyp_only"]):
            return "G1"
        if named["n_types"] == 1 and named["narrow"]:
            return "G3"
        if named["n_types"] == 1 and not named["narrow"] and named["verified"] and named["user_ev"] and not named["open_dep"]:
            return "G5"
    else:
        if named["tier"] == "S" and named["link"] == "R" and named["verified"] and not named["open_dep"] and not named["ruled"]:
            return "G7"
    return None


SIGNAMES = {"comprehensibility": ("n_main", "bound", "central", "verified", "open_dep", "hyp_only", "user_ev", "absence_documented"),
            "manageability": ("n_types", "auto_recovery", "access", "narrow", "verified", "open_dep", "hyp_only", "user_ev", "absence_documented"),
            "meaningfulness": ("tier", "link", "verified", "open_dep", "ruled")}
GROUP_LABEL = {"G1": "可管理性：無任何項目（文件化缺席）", "G2": "可理解性：只有界限", "G3": "可管理性：單一窄機制",
               "G4": "唯一候選特徵在設計假設內（可理解性與可管理性）", "G5": "可管理性：單一機制，已驗證，不窄",
               "G6": "可理解性：一項核心且驗證", "G7": "意義感：R，tier S，已驗證，無開放依賴"}


def seven_groups(runs, adjs):
    per_run = {}
    for name, r in runs.items():
        g = chk.equivalence_groups([(r["case"], r["output"])], adjs)
        cells = {}
        for (dim, sig), items in g.items():
            gid = group_id(dim, dict(zip(SIGNAMES[dim], sig)))
            if gid:
                cells.setdefault(gid, []).extend([[SHORT[dim], rid, v] for _, rid, v in items])
        per_run[name] = cells
    out = []
    for gid in sorted(GROUP_LABEL):
        row = {"id": gid, "label": GROUP_LABEL[gid], "cells": {}, "within_run_spread": {}, "rated_in": [], "abstained_all_in": [],
               "rated_and_abstained_mixed_in_a_run": []}
        by_dim_all = {}
        for name in runs:
            cells = sorted(per_run[name].get(gid, []))
            row["cells"][name] = cells
            spreads, mixed = [0], False
            for dim in sorted({c[0] for c in cells}):      # cells of different dimensions are never compared with each other
                vals = [c[2] for c in cells if c[0] == dim]
                rated = [v for v in vals if v is not None]
                by_dim_all.setdefault(dim, []).extend(rated)
                if len(rated) >= 2:
                    spreads.append(max(rated) - min(rated))
                if 0 < len(rated) < len(vals):
                    mixed = True
            row["within_run_spread"][name] = max(spreads)
            if any(c[2] is not None for c in cells):
                row["rated_in"].append(name)
            if cells and all(c[2] is None for c in cells):
                row["abstained_all_in"].append(name)
            if mixed:
                row["rated_and_abstained_mixed_in_a_run"].append(name)
        row["cross_run_range"] = max([max(v) - min(v) for v in by_dim_all.values() if len(v) >= 2] or [0])
        row["also_differs_within_one_run"] = any(s > 0 for s in row["within_run_spread"].values()) or bool(row["rated_and_abstained_mixed_in_a_run"])
        out.append(row)
    return out


def instruction_sensitivity(runs):
    a1 = {a["requirement_id"]: a["ratings"] for a in runs["D_a1"]["output"]["assessments"]}
    a2 = {a["requirement_id"]: a["ratings"] for a in runs["D_a2"]["output"]["assessments"]}
    res = {"cells": 0, "unchanged": 0, "changed_both_rated": 0, "abstain_to_rated": 0, "rated_to_abstain": 0, "by_dim": {}}
    for d in DIMS:
        res["by_dim"][SHORT[d]] = {"changed_both_rated": 0, "abstain_to_rated": 0}
    for rid in a1:
        for d in DIMS:
            x, y = a1[rid][d], a2[rid][d]
            res["cells"] += 1
            if x == y:
                res["unchanged"] += 1
            elif x is not None and y is not None:
                res["changed_both_rated"] += 1
                res["by_dim"][SHORT[d]]["changed_both_rated"] += 1
            elif x is None:
                res["abstain_to_rated"] += 1
                res["by_dim"][SHORT[d]]["abstain_to_rated"] += 1
            else:
                res["rated_to_abstain"] += 1
    res["drs_with_any_change"] = sum(1 for rid in a1 if any(a1[rid][d] != a2[rid][d] for d in DIMS))
    res["d_a2_revision_notes"] = len(runs["D_a2"]["packet"]["revision_notes"])
    res["c_a1_revision_notes"] = len(runs["C_a1"]["packet"]["revision_notes"])
    res["d_a1_revision_notes"] = len(runs["D_a1"]["packet"]["revision_notes"])
    res["base_instruction_identical"] = (runs["C_a1"]["packet"]["instructions"] == runs["D_a1"]["packet"]["instructions"] == runs["D_a2"]["packet"]["instructions"])
    res["c_a1_abstained_cm_cells"] = sum(1 for a in runs["C_a1"]["output"]["assessments"] for d in DIMS[:2] if a["ratings"][d] is None)
    res["d_a1_abstained_cm_cells"] = sum(1 for a in runs["D_a1"]["output"]["assessments"] for d in DIMS[:2] if a["ratings"][d] is None)
    res["d_a2_abstained_cm_cells"] = sum(1 for a in runs["D_a2"]["output"]["assessments"] for d in DIMS[:2] if a["ratings"][d] is None)
    return res


# ---------------------------------------------------------------------------------------------------------------------
def _grid(dim):
    """The same attribute grid style as the v0.3 tests; sizes are reported, not assumed."""
    if dim == "comprehensibility":
        for main in ([], ["b"], ["a", "b"]):
            for e, c, v, o, h, u, cs, ca in itertools.product(TF, TF, TF, TF, TF, ([], ["E01"]), TF, TF):
                yield {"main": main, "e": e, "central": c, "verified": v, "open_dep": o, "hyp_only": h, "u_ids": u, "core_specific": cs, "checked_all": ca}
    elif dim == "manageability":
        for types in ([], ["a"], ["a", "b"]):
            for auto, e, nar, v, o, h, u, cs, ca in itertools.product(TF, TF, TF, TF, TF, TF, ([], ["E01"]), TF, TF):
                yield {"types": types, "auto_d": auto, "e": e, "narrow": nar, "verified": v, "open_dep": o, "hyp_only": h, "u_ids": u, "core_specific": cs, "checked_all": ca}
    else:
        for tier, link, v, o, adj in itertools.product((None, "S", "L", "C"), (None, "R", "E", "P", "M", "X"), TF, TF, TF):
            yield {"tier": tier, "link": link, "verified": v, "open_dep": o, "adjudicated": adj}


def anchor_paths():
    res = {}
    for dim in DIMS:
        outcomes, size = Counter(), 0
        flips = Counter()          # a change of level caused only by toggling the evidence structure
        low_with_no_user_evidence = 0
        low_levels_flipped = 0
        me_mismatch_levels = set()
        for a in _grid(dim):
            size += 1
            lv, why = ladder.level(dim, a)
            outcomes[(lv, why)] += 1
            if dim != "meaningfulness":
                b = dict(a)
                b["u_ids"] = [] if a["u_ids"] else ["E01"]
                lv2, _ = ladder.level(dim, b)
                if lv2 != lv:
                    flips[f"{lv}->{lv2}"] += 1
                    if (lv is not None and lv <= 4) or (lv2 is not None and lv2 <= 4):
                        low_levels_flipped += 1
                if lv is not None and lv <= 4 and not a["u_ids"]:
                    low_with_no_user_evidence += 1
            else:
                if a["link"] == "M":
                    me_mismatch_levels.add(lv)
                if a["tier"] == "S":
                    b = dict(a)
                    b["tier"] = "L"
                    lv2, _ = ladder.level(dim, b)
                    if lv2 != lv:
                        flips[f"{lv}->{lv2}"] += 1
        levels = sorted({k[0] for k in outcomes if k[0] is not None})
        res[SHORT[dim]] = {
            "grid_size": size, "levels_reachable": levels,
            "abstain_reasons": sorted({k[1] for k in outcomes if k[0] is None}),
            "evidence_toggle_changes_level": dict(flips),
            "levels_2_to_4_depend_on_user_evidence": bool(low_levels_flipped) if dim != "meaningfulness" else None,
            "rated_cells_at_level_le4_without_user_evidence": low_with_no_user_evidence if dim != "meaningfulness" else None,
            "documented_mismatch_always_abstains": (me_mismatch_levels == {None}) if dim == "meaningfulness" else None}
    return res


# ---------------------------------------------------------------------------------------------------------------------
def c_cell_lists(runs, adjs):
    out_c = runs["C_a1"]["output"]
    cfg = chk.load_cfg("C")
    rows = chk.cell_table(out_c, "C", adjs)
    packet = runs["C_a1"]["packet"]
    texts = {r["requirement_id"]: r["requirement_text"] for r in packet["inputs"]["approved_requirements"]}
    needs_ev = {u["need_id"]: u["evidence_ids"] for u in packet["inputs"]["linked_needs"]}
    reach = {}
    for r in packet["inputs"]["approved_requirements"]:
        ids = set(r["evidence_ids"])
        for n in r["linked_need_ids"]:
            ids |= set(needs_ev[n])
        reach[r["requirement_id"]] = sorted(e for e in ids if cfg["evidence"][e]["class"] == "goal_value")
    objective, arguable, eligible = [], [], []
    for r in rows:
        cell = f"{r['dr']}:{r['dim']}"
        if r["status"] == "eligible":
            eligible.append(cell)
        elif r["status"] in ("abstain_required", "rated_must_abstain", "needs_adjudication"):
            if r["dim"] == "Me" and r["status"] == "needs_adjudication":
                objective.append(cell)
            elif r["dim"] == "Me" and not reach[r["dr"]]:
                objective.append(cell)
            else:
                arguable.append(cell)
    boundary_v03 = sorted(f"{r['dr']}:{r['dim']}" for r in rows if r["boundary"])
    clause_checks = {f"{k[1]}": {"clause": v, "outside_labelled_passages": clause_outside_labels(texts[k[1]], v)} for k, v in CLAUSES.items()}
    return {"cell_status": dict(Counter(r["status"] for r in rows)), "objective_mandatory_abstain": sorted(objective),
            "arguable_hypothesis_based": sorted(arguable), "eligible": sorted(eligible),
            "boundary_in_v03_coding": boundary_v03,
            "arguable_not_flagged_boundary_in_v03": sorted(set(arguable) - set(boundary_v03)),
            "goal_value_evidence_in_reach": {k: v for k, v in sorted(reach.items())},
            "drs_with_objective_me_abstention": sorted({c.split(":")[0] for c in objective}),
            "clause_position": clause_checks}


def labelling_stats():
    out = {}
    for case in "CD":
        coding = chk.load_coding(case)
        out[case] = {"drs": len(coding["drs"]), "with_hypothesis_labels": sum(1 for d in coding["drs"].values() if d["hypothesis_elements"])}
    return out


def compute(runs=None):
    runs = runs or load_runs()
    codings = {c: chk.load_coding(c) for c in "CD"}
    cfgs = {c: chk.load_cfg(c) for c in "CD"}
    adjs = chk.load_adjudications()
    return {
        "status": "ANALYSIS ONLY. Read-only. Analyst coding (not independent). No ratings generated; nothing approved.",
        "runs": {n: {"case": r["case"], "packet_inputs_hash": r["packet"]["inputs_hash"], "attempt": r["packet"]["attempt"],
                     "revision_notes": len(r["packet"]["revision_notes"])} for n, r in runs.items()},
        "r2": r2_variants(runs, codings, cfgs, adjs),
        "seven_groups": seven_groups(runs, adjs),
        "instruction_sensitivity": instruction_sensitivity(runs),
        "anchor_paths": anchor_paths(),
        "case_c": c_cell_lists(runs, adjs),
        "labelling": labelling_stats(),
    }


def main():
    res = compute()
    with open(os.path.join(HERE, "analysis_r41.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    import build_criteria_r41 as bc
    bc.write(res)
    r2 = res["r2"]
    print("R2 level-3 cells:", {k: v["level3"] for k, v in r2["summary"].items()})
    print("R2 differing from A:", r2["cells_differing_from_A"])
    for g in res["seven_groups"]:
        print(g["id"], g["label"], {n: g["cells"][n] for n in g["cells"] if g["cells"][n]}, "within", g["within_run_spread"], "mixed", g["rated_and_abstained_mixed_in_a_run"])
    print("instruction:", res["instruction_sensitivity"])
    print("anchors:", {k: (v["levels_reachable"], v["evidence_toggle_changes_level"]) for k, v in res["anchor_paths"].items()})
    c = res["case_c"]
    print("C objective:", len(c["objective_mandatory_abstain"]), c["objective_mandatory_abstain"])
    print("C arguable:", len(c["arguable_hypothesis_based"]), c["arguable_hypothesis_based"], "not flagged:", c["arguable_not_flagged_boundary_in_v03"])
    print("C eligible:", len(c["eligible"]))
    print("clauses:", c["clause_position"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
