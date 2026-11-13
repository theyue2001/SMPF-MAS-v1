#!/usr/bin/env python
"""Controlled scoring-stability protocol for the SOC Level 6 operational clarification (round 53): preparation only.

STATUS: library plus CLI. No LLM, no engine import, no network, no subprocess. NOTHING is executed here: no run directory is
created, no packet is built, no assessment is requested. The stability test itself needs a separate researcher authorization.

  python -B pilot/soc_stability_r53/stability_r53.py build      # write armA instruction candidate + stability_protocol_r53.json
  python -B pilot/soc_stability_r53/stability_r53.py selftest   # run the analysis on SYNTHETIC data only (never real results)

Design in one paragraph: the same Case D task packet (identical inputs) is given to N fresh, isolated evaluator executions per arm.
Arm O = the existing T4 instruction unchanged (Level 6 wording as originally written). Arm A = the same instruction plus ONE added line
that defines how Level 6 counts (the operational clarification candidate). Everything else is identical. Within-arm variability
(O against O, A against A) measures LLM execution variability; between-arm differences beyond it, on the cells the added line can
govern, measure the rubric effect; manageability and meaningfulness serve as negative controls because the instruction is identical
for them in both arms. Historical single-run results (T4, T4-R2, D attempts 1 and 2) are NOT used as evidence of any effect.
"""
import itertools
import json
import os
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PILOT = os.path.dirname(HERE)
ROOT = os.path.dirname(PILOT)
for _p in (os.path.join(PILOT, "soc_t4_r47"), os.path.join(PILOT, "soc_t4_r2")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import t4_r47 as T4  # noqa: E402
import check_r2 as CR2  # noqa: E402
import ladder_v031 as ladder  # noqa: E402

INSTR_O = T4.INSTRUCTION                       # arm O: the T4 instruction, byte for byte
INSTR_A = os.path.join(HERE, "T4_instruction_armA_candidate.txt")
PROTOCOL = os.path.join(HERE, "stability_protocol_r53.json")
LINE_L6 = ("- 6: as 5, with at least two distinct explicit requirements, at least one non-duplicated user-evidence ID, "
           "and no open design decision that determines the content (basis U).")
DEFINITION_LINE = ("- Level 6 count (pilot operational definition, comprehensibility only): a requirement is counted as one item type; "
                   "count the different letters in main=, so several requirements of the same letter count once.")
DIMS = ("C", "M", "Me")
SEED = 20261112
N_PER_ARM = 5
ARMS = ("O", "A")


def _lines(path):
    with open(path, "rb") as f:
        return f.read().decode("utf-8").split("\n")


def build_arm_a_text():
    """The T4 instruction with exactly one line added directly after the Level 6 line; no existing line changes."""
    lines = _lines(INSTR_O)
    i = lines.index(LINE_L6)
    return "\n".join(lines[:i + 1] + [DEFINITION_LINE] + lines[i + 1:])


def arm_diff():
    a, b = _lines(INSTR_O), _lines(INSTR_A)
    return {"lines_O": len(a), "lines_A": len(b), "added_lines": len(b) - len(a),
            "all_O_lines_present_in_order_in_A": [l for l in b if l != DEFINITION_LINE] == a,
            "added_line_is_definition": b.count(DEFINITION_LINE) == 1 and b.index(DEFINITION_LINE) == a.index(LINE_L6) + 1,
            "level6_line_unchanged": LINE_L6 in b}


def schedule(seed=SEED, n=N_PER_ARM):
    """Seeded random order of 2n runs (n per arm). The evaluator is never told the arm; the arm is not named in the instruction."""
    arms = [a for a in ARMS for _ in range(n)]
    rng = random.Random(seed)
    rng.shuffle(arms)
    return [{"run_id": "S%02d" % (i + 1), "arm": a} for i, a in enumerate(arms)]


# ---- metrics ---------------------------------------------------------------------------------------------------------------
def rows_from_output(output):
    return T4.cells_of(output)


def pair_stats(a, b, cells):
    """Agreement of two runs on a set of cells (rows are {cell: rating or None}); abstention is a category, never a score."""
    n = len(cells)
    exact = sum(a[c] == b[c] for c in cells)
    both = [c for c in cells if a[c] is not None and b[c] is not None]
    exact_both = sum(a[c] == b[c] for c in both)
    within1 = sum(abs(a[c] - b[c]) <= 1 for c in both)
    diffs = [b[c] - a[c] for c in both]
    abst = sum((a[c] is None) == (b[c] is None) for c in cells)
    return {"cells": n, "both_rated": len(both),
            "exact": exact / n if n else None,
            "exact_both_rated": exact_both / len(both) if both else None,
            "within1_both_rated": within1 / len(both) if both else None,
            "abstention_match": abst / n if n else None,
            "mean_abs_diff": sum(abs(d) for d in diffs) / len(diffs) if diffs else None,
            "mean_signed_diff_second_minus_first": sum(diffs) / len(diffs) if diffs else None}


def cells_in(rows, dim=None):
    return sorted(c for c in rows if dim is None or c.endswith(":" + dim))


def mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def pairwise(runs, labels, cells, metric="exact"):
    """Mean of the chosen pair metric for within-arm pairs and between-arm pairs."""
    ids = sorted(runs)
    within, between = [], []
    for x, y in itertools.combinations(ids, 2):
        v = pair_stats(runs[x], runs[y], cells)[metric]
        (within if labels[x] == labels[y] else between).append(v)
    return {"within": mean(within), "between": mean(between), "n_within_pairs": len(within), "n_between_pairs": len(between)}


def deficit(runs, labels, cells, metric="exact"):
    """Within-arm agreement minus between-arm agreement. Positive: the arms differ more than runs of one arm differ among themselves."""
    p = pairwise(runs, labels, cells, metric)
    if p["within"] is None or p["between"] is None:
        return None
    return p["within"] - p["between"]


def permutation_test(runs, labels, cells, metric="exact"):
    """Exact permutation test over all relabelings of the runs that keep the arm sizes (unit = run). One-sided: deficit >= observed.
    With 5 + 5 runs there are 252 relabelings, so the smallest attainable p is 1/252."""
    ids = sorted(runs)
    arms = sorted(set(labels.values()))
    if len(arms) != 2:
        raise ValueError("two arms required")
    k = sum(1 for i in ids if labels[i] == arms[0])
    obs = deficit(runs, labels, cells, metric)
    if obs is None:
        return {"observed": None, "p": None, "permutations": 0}
    ge = tot = 0
    for combo in itertools.combinations(ids, k):
        lab = {i: (arms[0] if i in combo else arms[1]) for i in ids}
        d = deficit(runs, lab, cells, metric)
        tot += 1
        if d is not None and d >= obs - 1e-12:
            ge += 1
    return {"observed": obs, "p": ge / tot, "permutations": tot}


def linear_weighted_kappa(pairs, lo=2, hi=6):
    """Pooled linear weighted kappa over (x, y) rating pairs; None when undefined. Secondary, descriptive."""
    if not pairs:
        return None
    cats = list(range(lo, hi + 1))
    k = len(cats)
    n = len(pairs)
    po = sum(abs(x - y) / (k - 1) for x, y in pairs) / n
    mx = {c: sum(1 for x, _ in pairs if x == c) / n for c in cats}
    my = {c: sum(1 for _, y in pairs if y == c) / n for c in cats}
    pe = sum(abs(i - j) / (k - 1) * mx[i] * my[j] for i in cats for j in cats)
    if pe == 0:
        return None
    return 1 - po / pe


def pooled_pairs(runs, labels, cells, same_arm):
    out = []
    for x, y in itertools.combinations(sorted(runs), 2):
        if (labels[x] == labels[y]) == same_arm:
            out += [(runs[x][c], runs[y][c]) for c in cells if runs[x][c] is not None and runs[y][c] is not None]
    return out


def cell_table(runs, labels):
    """Per cell and arm: ratings (None shown as 'abstain'), mode, range; and whether the arm modes differ."""
    table = {}
    for c in cells_in(next(iter(runs.values()))):
        row = {}
        for arm in sorted(set(labels.values())):
            vals = [runs[i][c] for i in sorted(runs) if labels[i] == arm]
            cnt = {}
            for v in vals:
                cnt["abstain" if v is None else str(v)] = cnt.get("abstain" if v is None else str(v), 0) + 1
            top = max(cnt.values())
            rated = [v for v in vals if v is not None]
            row[arm] = {"values": cnt, "modes": sorted(k for k, v in cnt.items() if v == top), "range": (max(rated) - min(rated)) if rated else None}
        arms = sorted(row)
        row["arm_modes_differ"] = row[arms[0]]["modes"] != row[arms[1]]["modes"]
        table[c] = row
    return table


def analyse(runs, labels):
    """Full pre-specified analysis on {run_id: rows}. Nothing here changes a rating or approves anything."""
    out = {"runs": len(runs), "arms": {a: sorted(i for i in labels if labels[i] == a) for a in sorted(set(labels.values()))}, "by_dimension": {}}
    for dim in DIMS + (None,):
        cells = cells_in(next(iter(runs.values())), dim)
        key = dim or "ALL"
        entry = {"cells": len(cells)}
        for metric in ("exact", "exact_both_rated", "within1_both_rated", "abstention_match", "mean_abs_diff"):
            entry[metric] = pairwise(runs, labels, cells, metric)
        entry["permutation_exact"] = permutation_test(runs, labels, cells, "exact")
        entry["weighted_kappa_pooled"] = {"within": linear_weighted_kappa(pooled_pairs(runs, labels, cells, True)),
                                          "between": linear_weighted_kappa(pooled_pairs(runs, labels, cells, False))}
        arms = sorted(set(labels.values()))
        per_arm = {}
        for arm in arms:
            ids = [i for i in sorted(runs) if labels[i] == arm]
            per_arm[arm] = {"mean_rating_of_rated_cells": mean([runs[i][c] for i in ids for c in cells if runs[i][c] is not None]),
                            "abstained_cells_mean": mean([sum(runs[i][c] is None for c in cells) for i in ids])}
        entry["per_arm"] = per_arm
        a0, a1 = arms
        entry["mean_rating_difference_second_arm_minus_first"] = (None if per_arm[a0]["mean_rating_of_rated_cells"] is None or per_arm[a1]["mean_rating_of_rated_cells"] is None
                                                                   else per_arm[a1]["mean_rating_of_rated_cells"] - per_arm[a0]["mean_rating_of_rated_cells"])
        out["by_dimension"][key] = entry
    out["cell_table"] = cell_table(runs, labels)
    return out


def ladder_inconsistent_cells(output, cfg=None):
    """Cells whose rating differs from the ladder level of the criteria the evaluator declared in its own tag (all three dimensions)."""
    cfg = cfg or T4.candidate_cfg(T4.base_packet())
    bad = []
    for cell, (dim, attrs, _t) in T4.declared_attrs(output, T4.D_CASE, cfg).items():
        rid = cell.split(":")[0]
        v = next(a["ratings"][dim] for a in output["assessments"] if a["requirement_id"] == rid)
        lv, _ = ladder.level(dim, attrs)
        if v is not None and v != lv:
            bad.append(cell)
    return sorted(bad)


def level6_outcomes(output):
    """Targeted outcome of the added line: comprehensibility cells rated 6, and those rated 6 with fewer than two distinct declared letters."""
    six, single = [], []
    for a in output["assessments"]:
        v = a["ratings"]["comprehensibility"]
        t = T4.chk.parse_tags(a.get("system_level_rationale")).get("C")
        if v == 6:
            six.append(a["requirement_id"])
            letters = CR2.declared_main_letters(t["kv"]) if t and not t["abstain"] else []
            if len(set(letters)) < 2:
                single.append(a["requirement_id"])
    return {"C_rated_6": sorted(six), "C_rated_6_with_fewer_than_two_distinct_letters": sorted(single)}


# ---- protocol document -----------------------------------------------------------------------------------------------------
def protocol_doc():
    sha = T4.sha_file
    return {
        "id": "SOC-L6-STABILITY-R53",
        "status": {"prepared_only": True, "executions_authorized": 0, "executed": False, "candidate_adopted": False,
                   "note": "preparation only; running the test needs a separate researcher authorization; nothing is adopted or integrated"},
        "question": "Separate the effect of adding the Level 6 operational definition from ordinary run-to-run variability of the LLM evaluator, on all three SOC dimensions.",
        "classification_of_clarification": "methodological change at the pilot layer (not demonstrably equivalent to the original wording; see the candidate document); needs separate authorization before any adoption",
        "design": {
            "case": "D (SYN_D_ACTIVITY_COMPLETE_V2), the same task packet from the verified R44 backup; identical inputs in every run",
            "arms": {"O": {"instruction": "pilot/soc_t4_r47/T4_instruction_v0.3.2.txt", "sha256": sha(INSTR_O), "meaning": "Level 6 wording as originally written (control)"},
                     "A": {"instruction": "pilot/soc_stability_r53/T4_instruction_armA_candidate.txt", "sha256": sha(INSTR_A),
                           "meaning": "the same instruction plus one added definition line directly after the Level 6 line; no existing line changed"}},
            "runs_per_arm": N_PER_ARM, "total_runs": 2 * N_PER_ARM,
            "assignment": {"method": "seeded shuffle of the arm labels over run ids", "seed": SEED, "schedule": schedule()},
            "isolation": ["one fresh evaluator execution per run, no shared context, instructed to read only its own task packet",
                          "separate run directory and output path per run, under a new isolated directory; no run is written into any live case",
                          "live C, D, E digests recorded before and after (read only); any change stops the study",
                          "the arm is never named in the instruction or the packet; the instruction header is identical in both arms",
                          "executions are dispatched in schedule order or in parallel in one batch, recorded in the audit log"],
            "invalid_run_rule": "a run that fails H1, H2 or H8 (isolation, integrity, registration) is excluded and NOT replaced unless the researcher authorizes; a run that fails H3 to H7 stays in the analysis as data (a rubric-relevant failure is an outcome, not an exclusion)",
            "excluded_evidence": "T4, T4-R2, D attempts 1 and 2 and all other historical runs are not pooled and are not used as evidence of any effect",
        },
        "per_run_quality_gates": {"definition": "H1 to H8 exactly as in pilot/soc_t4_r47/t4_r47.py (hard_checks), computed per run; not relaxed", "reported": "pass or fail per run and per check"},
        "metrics": {
            "cells": "12 DRs x 3 dimensions = 36 cells per run; comprehensibility (C), manageability (M) and meaningfulness (Me) are analysed separately and together",
            "abstention": "a category of its own, never converted to a score",
            "exact_agreement": "share of cells with identical outcome (identical rating, or both abstain)",
            "exact_agreement_both_rated": "share of identical ratings among cells rated in both runs",
            "ordinal_agreement": "share of both-rated cells whose ratings differ by at most 1; and pooled linear weighted kappa (secondary, descriptive)",
            "score_differences": "mean absolute difference and mean signed difference of both-rated cells; per-arm mean ratings and the difference between arms",
            "abstention_agreement": "share of cells where both runs agree on rated versus abstained",
            "within_vs_between": "all pairs of runs: within O, within A (execution variability) and between O and A (variability plus any rubric effect)",
            "cell_level": "per cell and arm: value counts, modes, range; flag when the arm modes differ",
            "targeted_outcomes": {"C_rated_6": "per run: comprehensibility cells rated 6", "C_rated_6_with_fewer_than_two_distinct_letters": "per run: the DR12-type inconsistency; the added line can govern this",
                                  "ladder_inconsistent_cells": "per run and per dimension: cells whose rating differs from the ladder level of the evaluator's own declared tag"},
        },
        "inference": {
            "unit": "the run (n = 5 per arm)",
            "test": "exact one-sided permutation test (252 relabelings) of the deficit = within-arm minus between-arm exact agreement, per dimension",
            "negative_controls": "M and Me: the instruction is identical in both arms, so any between-arm deficit there estimates non-specific effects (execution variability and any spillover of an added line)",
            "pre_specified_reading": ["a rubric effect on C is supported only if the C deficit has p <= 0.05 AND the deficits of M and Me are clearly smaller (assumed threshold: each below half of the C deficit) AND the targeted outcome moves in the direction of the definition",
                                      "otherwise the result is: no rubric effect distinguishable from execution variability at this sample size",
                                      "the thresholds are assumptions, not validated; results are descriptive; no automatic approval or adoption follows from any result"],
            "power": "not computed; with 5 + 5 runs only large effects are detectable (the smallest attainable p is 1/252)",
        },
        "assumptions": ["runs are independent samples of the same model and configuration; model version and server behavior are not controlled and are recorded with timestamps",
                        "run-to-run variability is estimated from within-arm pairs",
                        "the added line affects comprehensibility Level 6 only; any effect on M or Me is non-specific by assumption",
                        "the record table, the packet inputs, the ladder and the checker are fixed and identical in both arms",
                        "case D is synthetic; the result does not generalize to real data or to other cases without further runs"],
        "later_steps_not_done": ["build the per-run prepare and evaluate wrappers (new files only) after the design is approved and dry-run them without a model",
                                 "register hashes of both instructions, the schedule, the metrics code and the packet before any execution",
                                 "execute the schedule only after a separate authorization", "write the stability report"],
    }


def build():
    with open(INSTR_A, "wb") as f:
        f.write(build_arm_a_text().encode("utf-8"))
    with open(PROTOCOL, "wb") as f:
        f.write((json.dumps(protocol_doc(), ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


# ---- synthetic self-test ---------------------------------------------------------------------------------------------------
def synthetic_runs():
    """SYNTHETIC rows only, for exercising the code: arm A shifts the three C cells by one level. Never real data."""
    sched = schedule()
    runs, labels = {}, {}
    for k, s in enumerate(sched):
        rows = {}
        for dr in range(1, 13):
            for d in DIMS:
                base = 3 + (dr % 3)
                if d == "Me" and dr <= 5:
                    rows["DR%02d:%s" % (dr, d)] = None
                else:
                    rows["DR%02d:%s" % (dr, d)] = base + (1 if (d == "C" and s["arm"] == "A") else 0)
        runs[s["run_id"]] = rows
        labels[s["run_id"]] = s["arm"]
    return runs, labels


def main(argv=None):
    cmd = (argv or sys.argv[1:] or [""])[0]
    if cmd == "build":
        build()
        print("written: armA instruction candidate and protocol (nothing executed)")
        return 0
    if cmd == "selftest":
        runs, labels = synthetic_runs()
        r = analyse(runs, labels)
        print(json.dumps({"SYNTHETIC_ONLY": True, "C": r["by_dimension"]["C"]["permutation_exact"], "M": r["by_dimension"]["M"]["permutation_exact"],
                          "Me": r["by_dimension"]["Me"]["permutation_exact"]}, indent=2))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
