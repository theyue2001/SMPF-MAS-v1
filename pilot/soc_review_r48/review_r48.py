#!/usr/bin/env python
"""Round 48 review helper: root cause of the T4 hard-check failure H6, the three meaningfulness differences, cross-case
operational criteria, and the decision classification. READ ONLY: no LLM, no network, no engine import, no live-run access.

Reads the single T4 output (pilot/t4_r47/run1), the C D3-B record (pilot/d3b), the verified R44 backup of the Case D run (the
registered human review is read from an in-memory copy of its memory.sqlite; nothing is extracted to disk) and the candidate
records. Hypothetical outputs are built in memory only; nothing is written next to the T4 record.

Writes (only with --write) review_r48.json next to this file; MANIFEST_r48.json only with --manifest.
Every value here is an analysis of existing candidates. No SOC score is changed, approved or promoted.

Usage:  PYTHONDONTWRITEBYTECODE=1 PYTHONIOENCODING=utf-8 python -B pilot/soc_review_r48/review_r48.py [--write] [--manifest]
"""
import copy
import glob
import hashlib
import json
import os
import re
import sqlite3
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
PILOT = os.path.dirname(HERE)
ROOT = os.path.dirname(PILOT)
for _p in (os.path.join(PILOT, "soc_t4_r47"),):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import t4_r47 as T  # noqa: E402  (T4 library: read-only helpers; also imports the v0.3.1/v0.3.2/R46 helpers)

chk = T.chk
ladder = chk.ladder
R46 = T.R46
OUT = os.path.join(HERE, "review_r48.json")
MANIFEST = os.path.join(HERE, "MANIFEST_r48.json")
T4_OUTPUT = os.path.join(PILOT, "t4_r47", "run1", "output.json")
T4_PACKET = os.path.join(PILOT, "t4_r47", "run1", "task.json")
REGISTERED = ("review_r48.py", "review_r48.json", "tests/__init__.py", "tests/test_review_r48.py")
SHORT = {"comprehensibility": "C", "manageability": "M", "meaningfulness": "Me"}


def jl(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def sha256(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def load():
    return {"out": jl(T4_OUTPUT), "packet": jl(T4_PACKET), "c_out": jl(T.C_OUTPUT), "d_old": R46.d_outputs()}


def assessment(out, rid):
    return next(a for a in out["assessments"] if a["requirement_id"] == rid)


def tag_of(out, rid, short):
    return chk.parse_tags(assessment(out, rid)["system_level_rationale"]).get(short)


# ---- registered human review of D (read from the backup, in memory) ------------------------------------------------------
def human_review():
    zf = R46._zip()
    if zf is None:
        return None
    name = [n for n in zf.namelist() if n.endswith("memory.sqlite")][0]
    con = sqlite3.connect(":memory:")
    con.deserialize(zf.read(name))
    row = con.execute("select payload from entries where key='human/G3/soc_review' order by version desc limit 1").fetchone()
    con.close()
    pl = json.loads(row[0])
    return {"reviewer_role": pl["reviewer_role"], "soc_ref": pl["soc_ref"],
            "values": {"%s:%s" % (r["requirement_id"], SHORT[r["dimension"]]): r["rating"] for r in pl["records"]},
            "evidence": {"%s:%s" % (r["requirement_id"], SHORT[r["dimension"]]): r["evidence_ids"] for r in pl["records"]},
            "rationale": {"%s:%s" % (r["requirement_id"], SHORT[r["dimension"]]): r["rationale"] for r in pl["records"]}}


# ---- 1. H6 ---------------------------------------------------------------------------------------------------------------------
def h6_investigation(d=None):
    d = d or load()
    out, pk = d["out"], d["packet"]
    cfg = T.candidate_cfg(pk)
    tag = tag_of(out, "DR12", "C")
    adjs = chk.load_adjudications()
    declared = chk.attrs_from_tag(cfg, "DR12", "comprehensibility", tag, adjs, "D")
    lv, why = ladder.level("comprehensibility", declared)
    rated = assessment(out, "DR12")["ratings"]["comprehensibility"]
    coding = chk.load_coding("D")
    coded = chk.attrs_from_coding(coding, chk.load_cfg("D"), "DR12", "comprehensibility", adjs, "D")
    coded_lv = ladder.level("comprehensibility", coded)
    hr = human_review()
    prior = {"D_a1": T.cells_of(d["d_old"]["D_a1"])["DR12:C"], "D_a2": T.cells_of(d["d_old"]["D_a2"])["DR12:C"],
             "human_registered_review": (hr or {}).get("values", {}).get("DR12:C"), "analyst_coding_ladder": coded_lv[0]}
    # the other level-6 cells of comprehensibility in the same output: how many distinct item letters each declared
    sixes = {}
    for a in out["assessments"]:
        if a["ratings"]["comprehensibility"] == 6:
            t = chk.parse_tags(a["system_level_rationale"]).get("C")
            sixes[a["requirement_id"]] = {"declared_main": t["kv"].get("main"), "distinct_letters": len(set(t["kv"]["main"].replace(",", "")))}
    # hypothetical (in memory only): rating 5 with basis T, and the duplicate-letter case
    fixed = copy.deepcopy(out)
    a = assessment(fixed, "DR12")
    a["ratings"]["comprehensibility"] = 5
    a["system_level_rationale"] = a["system_level_rationale"].replace("[SOC-C basis=U ev=E11 main=f", "[SOC-C basis=T ev=E11 main=f")
    fails_fixed = [f for f in chk.check_output(fixed, "D", adjs=adjs, coding=coding, cfg=cfg) if f["level"] == "fail"]
    dup = chk.attrs_from_tag(cfg, "DR12", "comprehensibility", {"kv": dict(tag["kv"], main="f,f"), "abstain": False}, adjs, "D")
    # wording of level 6: comprehensibility says "requirements", manageability says "mechanism types"
    notes = T.PD.notes_from_file(T.INSTRUCTION)
    line_c = next(n for n in notes if n.startswith("- 6: as 5, with at least two distinct"))
    line_m = next(n for n in notes if n.startswith("- 6: two or more user-operable mechanism types"))
    fails_now = [f for f in chk.check_output(out, "D", adjs=adjs, coding=coding, cfg=cfg) if f["level"] == "fail"]
    dr = next(r for r in pk["inputs"]["approved_requirements"] if r["requirement_id"] == "DR12")
    return {
        "cell": "DR12:C", "recorded_rating": rated, "declared_tag": tag["kv"], "ladder_level_of_declared_attributes": lv, "ladder_reason": why,
        "expected_basis_at_declared_level": ladder.expected_basis("comprehensibility", lv), "declared_basis": tag["kv"]["basis"],
        "checker_fail_findings": [(f["rule"], f["dr"], f["dim"]) for f in fails_now],
        "prior_values": prior, "all_prior_values_equal_5": all(v == 5 for v in prior.values() if v is not None),
        "other_level6_cells_in_t4": sixes,
        "ladder_counts_item_types_not_requirements": {"main_ff": ladder.comprehensibility_level({"main": ["f", "f"], "central": True, "verified": True,
                                                       "u_ids": ["E11"], "open_dep": False}),
                                                      "main_f": ladder.comprehensibility_level({"main": ["f"], "central": True, "verified": True,
                                                       "u_ids": ["E11"], "open_dep": False}),
                                                      "main_af": ladder.comprehensibility_level({"main": ["a", "f"], "central": True, "verified": True,
                                                       "u_ids": ["E11"], "open_dep": False}),
                                                      "tag_main_ff_parsed_as": dup["main"]},
        "instruction_wording": {"comprehensibility_level_6": line_c, "manageability_level_6": line_m,
                                "asymmetry": "comprehensibility says distinct explicit requirements; manageability says mechanism types"},
        "dr12_text": dr["requirement_text"],
        "hypothetical_rating5_basisT_checker_fails": [(f["rule"], f["dr"], f["dim"]) for f in fails_fixed],
        "classification": {
            "proximate_cause": "evaluator deviation: the rating (6) follows the prose count of requirements while the declared tag (main=f) gives 5; instruction item 5 requires the rating to equal the ladder level of the declared criteria",
            "contributing_cause": "documentation ambiguity: level 6 of comprehensibility says distinct explicit requirements, the ladder counts distinct item types (letters); manageability already says mechanism types",
            "schema_defect": "no: the tag cannot express multiplicity within one item by design, and the ladder collapses repeated letters; 'main=f,f' still gives 5",
            "genuine_methodological_problem": "not evidenced: 1 of 23 rated cells; all other level-6 cells declared at least two letters; all four prior values of this cell are 5. A latent design choice remains (item types versus requirements) for the researcher to confirm",
            "correction_to_r47": "R47 called this a gap in the tag syntax; the data show an ambiguous sentence and one deviating cell, not a syntax defect"},
    }


# ---- 2. the three meaningfulness differences -------------------------------------------------------------------------------
def me_differences(d=None):
    d = d or load()
    pk = d["packet"]
    hr = human_review()
    a1, a2, t4 = T.cells_of(d["d_old"]["D_a1"]), T.cells_of(d["d_old"]["D_a2"]), T.cells_of(d["out"])
    cfg_old = chk.load_cfg("D")
    old_gv = sorted(k for k, v in cfg_old["evidence"].items() if v["me_eligible"])
    cand = sorted(r["evidence_id"] for r in T.candidate_records()["records"] if r["judgement"] == "goal_value")
    reach, _ = R46.reach_from_packet(pk)
    cells = {}
    for dr in ("DR01", "DR02", "DR03"):
        c = dr + ":Me"
        cells[dr] = {"D_a1": a1[c], "D_a2": a2[c], "human_registered": (hr or {}).get("values", {}).get(c), "T4": t4[c],
                     "human_evidence": (hr or {}).get("evidence", {}).get(c), "own_evidence": sorted(reach[dr]["own"]),
                     "reach_has_E02": "E02" in reach[dr]["reach"], "reach_has_E04": "E04" in reach[dr]["reach"],
                     "tier_with_E02_as_anchor": R46.tiers(pk, old_gv)[dr], "tier_candidate": R46.tiers(pk, cand)[dr],
                     "abstain_reason": (tag_of(d["out"], dr, "Me") or {}).get("kv", {}).get("reason")}
    base = set(R46.accessible(pk, cand))
    restore = {k: sorted(set(R46.accessible(pk, cand + ids)) - base) for k, ids in (("E02_ruled", ["E02"]), ("E04_ruled", ["E04"]), ("both_ruled", ["E02", "E04"]))}
    return {"cells": cells, "existing_d_goal_value": old_gv, "candidate_goal_value": cand,
            "restored_if_ruled_goal_value": restore,
            "registered_review_provenance": (hr or {}).get("reviewer_role"),
            "registered_review_me_cells": sorted(c for c in (hr or {}).get("values", {}) if c.endswith(":Me")),
            "registered_review_rationales": {c: (hr or {}).get("rationale", {}).get(c) for c in ("DR02:Me", "DR03:Me")},
            "attribution": {
                "directly_by_v032": ["DR01:Me", "DR02:Me", "DR03:Me"],
                "mechanism": "the v0.3.2 record table treats E02 and E04 as unadjudicated (not anchors); the D1-B rule itself is a clarification, the E02 reading is the analyst's coding (R-D1 not decided)",
                "legacy_v031_and_coding": "the existing D coding (coding_v03_D, case_config_D) and both D outputs count E02 as goal_value while the same coding does not count C's E01 and E02 (same type); the inconsistency pre-dates v0.3.2",
                "prior_human_decisions": "registered review of D (synthetic test, bound to stage3/soc v2): DR02 Me 6 and DR03 Me 4 cite E02; DR01 Me was never recorded; these are not research approvals and are not an adjudication of E02 as goal_value; none of them is changed",
                "depends_on": "Q1 and R-D1: if the researcher rules E02 (or E04) goal_value, DR01, DR02 and DR03 return as accessible; a rating would still need the link judgement and human approval"}}


# ---- 3. cross-case operational criteria --------------------------------------------------------------------------------------
def case_metrics(out, cfg):
    tags, rows = T.tag_info(out), T.cells_of(out)
    m = {"cells": len(rows), "rated": 0, "abstained": 0, "abstain_reasons": {}, "basis": {"C": {}, "M": {}, "Me": {}},
         "level6": {"C": 0, "M": 0, "Me": 0}, "open_flag_among_rated_C_M": [0, 0], "bound_only_e_in_C": 0, "N_cells": 0}
    for cell, v in rows.items():
        s, t = cell.split(":")[1], tags[cell]
        if v is None:
            m["abstained"] += 1
            r = t["kv"].get("reason") if t else None
            m["abstain_reasons"][r] = m["abstain_reasons"].get(r, 0) + 1
            continue
        m["rated"] += 1
        b = t["kv"].get("basis")
        m["basis"][s][b] = m["basis"][s].get(b, 0) + 1
        m["N_cells"] += b == "N"
        m["level6"][s] += v == 6
        if s in ("C", "M"):
            m["open_flag_among_rated_C_M"][1] += 1
            m["open_flag_among_rated_C_M"][0] += t["kv"].get("open") == "1"
        if s == "C" and t["kv"].get("e") == "1":
            m["bound_only_e_in_C"] += 1
    return m


def cross_case(d=None):
    d = d or load()
    pk = d["packet"]
    cfg_c, cfg_d = chk.load_cfg("C"), T.candidate_cfg(pk)
    mc, md = case_metrics(d["c_out"], cfg_c), case_metrics(d["out"], cfg_d)
    adjs = chk.load_adjudications()
    groups = {}
    for case, out, cfg in (("C", d["c_out"], cfg_c), ("D", d["out"], cfg_d)):
        for cell, (dim, attrs, _t) in T.declared_attrs(out, case, cfg).items():
            if dim == "meaningfulness" and attrs.get("link") is None:
                continue
            groups.setdefault((dim, chk.signature(dim, attrs)), []).append((case, cell))
    shared = [g for g in groups.values() if {c for c, _ in g} == {"C", "D"}]
    in_shared = sum(len(g) for g in shared)
    total = sum(len(g) for g in groups.values())
    # R-5 and R-6 in D: other-reading levels from the ladder on the T4 declared attributes
    t4_decl = T.declared_attrs(d["out"], "D", cfg_d)
    impacts = {}
    for name, cells, change, dim in (("R-6", ["DR01:M", "DR05:M", "DR06:M", "DR09:M"], {"e": True}, "manageability"),
                                     ("R-5", ["DR09:Me", "DR10:Me", "DR11:Me"], {"open_dep": False}, "meaningfulness")):
        rows = []
        for cell in cells:
            _dim, attrs, _t = t4_decl[cell]
            attrs = dict(attrs)
            now = ladder.level(dim, attrs)[0]
            attrs.update(change)
            rows.append({"cell": cell, "now": now, "other_reading": ladder.level(dim, attrs)[0]})
        impacts[name] = rows
    return {
        "operational_differences": {
            "goal_value_decided_by": {"C_D3B": "the evaluator, from the A2 sentence in the v0.3.1 instruction (categories not goal_value)", "D_T4": "a fixed record table in the v0.3.2 instruction; the evaluator may not change it"},
            "instruction_version": {"C_D3B": "v0.3.1", "D_T4": "v0.3.2 (differs from v0.3.1 only in the meaningfulness block, header lines and the DR09 line)"},
            "pre_registered_mandatory_abstain_cells": {"C_D3B": 11, "D_T4": 7},
            "meaningfulness_tiers_exercised": {"C_D3B": "S only (DR08, DR09, DR11)", "D_T4": "S (DR09, DR10, DR11); L exercised for DR06 and DR07 and abstained as object mismatch; C untested (none exists)"},
            "prompted_construct_disclosure": {"C_D3B": "none required", "D_T4": "required for E14 (added to the instruction)"},
            "abstain_labels_used": {"C_D3B": sorted(k for k in mc["abstain_reasons"]), "D_T4": sorted(k for k in md["abstain_reasons"])},
            "h1_label_density": {"C": "12 of 13 DRs carry a provisional-design-assumption label", "D": "1 of 12"}},
        "metrics": {"C_D3B": mc, "D_T4": md},
        "signature_coverage": {"signature_groups": len(groups), "groups_with_both_cases": len(shared),
                               "rated_cells_in_a_shared_group": in_shared, "rated_cells_in_any_group": total,
                               "share_with_a_cross_case_comparator": round(in_shared / total, 3),
                               "levels_in_shared_groups": [sorted({_level(d, c, cell) for c, cell in g}) for g in shared]},
        "d_alternative_reading_levels": impacts,
        "reading": ("similar distributions are not evidence of consistency: the cases differ in goal_value procedure, instruction version, open-dependency density and label density; only the shared signature groups compare like with like"),
    }


def _level(d, case, cell):
    out = d["c_out"] if case == "C" else d["out"]
    rid, s = cell.split(":")
    dim = {"C": "comprehensibility", "M": "manageability", "Me": "meaningfulness"}[s]
    return assessment(out, rid)["ratings"][dim]


# ---- 4. decisions --------------------------------------------------------------------------------------------------------------
DECISIONS = [
    {"id": "E-1", "topic": "H6: reading of 'two distinct explicit requirements' in comprehensibility level 6", "class": "essential",
     "needed_for": "retest and adoption", "options": "(a) distinct item types, as the ladder implements it and as manageability already says (smallest); (b) count requirements (ladder and tag change)",
     "default": "(a) is the implemented behaviour; nothing changes until approved"},
    {"id": "E-2", "topic": "R-D1: goal_value set of Case D (E02 and E04 unadjudicated, as T4 assumed)", "class": "essential",
     "needed_for": "retest and any D result", "options": "(a) C-consistent records (T4 assumption); (b) existing D coding (E02 goal_value)", "default": "(a), as in T4; the registered D review is untouched"},
    {"id": "E-3", "topic": "operational definition of boundary evidence, and whether C's E02 and E12 are added as unadjudicated", "class": "essential",
     "needed_for": "adoption (cross-case consistency)", "options": "adopt the R46 rubric or give another definition", "default": "v0.3.2 as written (E01, E04, E19 only; inconsistent with D)"},
    {"id": "E-4", "topic": "Q1: does a user's explicit wish about a system mechanism count as a goal", "class": "essential",
     "needed_for": "adoption", "options": "no (default) or yes", "default": "no: boundary items stay unadjudicated"},
    {"id": "E-5", "topic": "fixed record table inside the evaluator instruction as a procedure (B1)", "class": "essential",
     "needed_for": "any v0.3.2 run", "options": "confirm or replace", "default": "T4 only"},
    {"id": "O-1", "topic": "Q2: implied activity intent as explicit statement", "class": "optional", "needed_for": "-", "options": "-", "default": "no"},
    {"id": "O-2", "topic": "Q3: operational meaning of reflective engagement", "class": "optional", "needed_for": "-", "options": "-", "default": "no item relies on it"},
    {"id": "O-3", "topic": "R-5: open dependency blocking level 6 (legacy v0.3.1 reading)", "class": "optional", "needed_for": "-",
     "options": "keep provisional; D DR09 and DR10 Me would be 6", "default": "keep provisional (affects C and D equally)"},
    {"id": "O-4", "topic": "R-6: R2-B know/see condition (legacy v0.3.1 reading)", "class": "optional", "needed_for": "-",
     "options": "keep provisional; D DR01, DR05, DR06, DR09 M would be 3", "default": "keep provisional (affects C and D equally)"},
    {"id": "O-5", "topic": "GV-A2-ADJ (A2-class item needs a researcher ruling to become goal_value)", "class": "optional", "needed_for": "-",
     "options": "keep (conservative)", "default": "keep; not exercised in either case"},
    {"id": "O-6", "topic": "edge anchors E09 (mention of own goal) and E14 (prompted)", "class": "optional", "needed_for": "-", "options": "keep as goal_value with disclosure", "default": "keep"},
    {"id": "O-7", "topic": "T1 blind coding, T5 repeat, C rerun under the v0.3.2 instruction", "class": "optional", "needed_for": "reliability claims", "options": "-", "default": "not run"},
]

PROPOSAL = {
    "name": "v0.3.2 minimal revision proposal (still a candidate; nothing implemented)",
    "implementation_and_documentation_defects": [
        {"id": "I-1", "what": "instruction level 6 of comprehensibility: state 'at least two distinct item types among a, b, c, f (count the letters in main=; a repeated letter counts once)', mirroring manageability's 'mechanism types'", "ladder_change": False, "note": "matches the ladder, the analyst coding and all four prior DR12:C values; DR12:C would be 5 under it"},
        {"id": "I-2", "what": "checker: a warning when main= repeats a letter, and a clearer R-LADDER message when the rating is 6 but fewer than two distinct item letters are declared", "ladder_change": False, "note": "message only; no new fail condition"},
        {"id": "I-3", "what": "T4 plan wording: 'identical candidate criteria' must say that C's D3-B used the A2 sentence and D's T4 used the fixed record table", "ladder_change": False, "note": "documentation"},
        {"id": "I-4", "what": "R47 report: replace 'tag syntax gap' by 'ambiguous sentence plus one deviating cell'", "ladder_change": False, "note": "documentation correction"}],
    "methodology_changes_needing_approval": [
        {"id": "M-1", "what": "alternative to I-1: count requirements (tag field for the number of requirements and a ladder change)", "ladder_change": True, "note": "only if the researcher chooses E-1(b); not the smallest correction"},
        {"id": "M-2", "what": "adopt the boundary rubric and record C's E02 and E12 as unadjudicated (0 cells change in C)", "ladder_change": False, "note": "E-3"},
        {"id": "M-3", "what": "adopt the D candidate records (E02, E04 unadjudicated) as D's v0.3.2 records", "ladder_change": False, "note": "E-2"}],
    "unchanged": ["ladder_v031 levels and anchors", "SOP", "scoring formulas", "SOC weights", "QFD", "Gate thresholds", "approved records", "H1 to H8 hard checks", "mandatory abstain list (7 cells)", "the record table"],
    "no_score_change": "the recorded T4 value of DR12:C (6) is preserved; 5 is only the ladder-consistent value of the declared tag and needs researcher approval before any record uses it",
}

RETEST = {
    "id": "T4-R2-PLAN",
    "status": "PLAN ONLY. Not registered, not authorized, not run.",
    "scope": "exactly one isolated evaluation of Case D under v0.3.2 with only the I-1 wording changed; no C rerun",
    "preconditions": ["researcher decisions E-1, E-2 and E-5", "execution authorization for exactly one LLM evaluation", "T0: hashes of the new instruction, criteria and checker registered before execution",
                      "offline dry run (no LLM): the checker on synthetic outputs, including a DR12-like tag with a repeated letter"],
    "hard_checks_unchanged": ["H1 isolation", "H2 integrity", "H3 traceability", "H4 no weights and no levels 1 or 7", "H5 mandatory abstentions (the same 7 cells)", "H6 declared criteria equal the ladder", "H7 no approved status", "H8 pre-registration"],
    "must_not_change": ["record table", "ladder", "anchors", "mandatory abstain list", "packet inputs", "any live run"],
    "pass_criterion": "all of H1 to H8 pass; the ratings themselves are not required to equal T4",
    "report_only": ["cell differences from T4 with Evidence ID and rule (wording effect and run-to-run variation cannot be separated)", "I1 to I6 as in T4"],
    "stop_conditions": ["output missing or invalid: INCONCLUSIVE, no re-dispatch", "H6 fails again: stop and revise, do not retry", "any live digest changes: stop"],
    "does_not_show": "validity, reliability, or that the wording is correct; a pass shows only that H6 is not triggered in one more run",
    "before_adoption_also_needed": ["E-3 and E-4 decided", "the researcher's reading of the remaining optional items", "no further hard-check failure"],
}


def build():
    d = load()
    return {"h6": h6_investigation(d), "me_differences": me_differences(d), "cross_case": cross_case(d),
            "decisions": DECISIONS, "proposal": PROPOSAL, "retest_plan": RETEST}


def write_json(path, obj):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1)
        fh.write("\n")


def build_manifest():
    return {"note": "traceability only; analysis of existing candidates; no score changed or approved",
            "validated": False, "frozen": False, "applied_to_live_cases": False, "executions_authorized": 0,
            "registered": {f: sha256(os.path.join(HERE, f)) for f in REGISTERED},
            "inputs_read_only": {"pilot/t4_r47/run1/output.json": sha256(T4_OUTPUT), "pilot/t4_r47/EVALUATION.json": sha256(os.path.join(PILOT, "t4_r47", "EVALUATION.json")),
                                 "pilot/soc_t4_r47/t4_r47.py": sha256(os.path.join(PILOT, "soc_t4_r47", "t4_r47.py"))}}


def main():
    b = build()
    if "--write" in sys.argv:
        write_json(OUT, b)
    if "--manifest" in sys.argv:
        write_json(MANIFEST, build_manifest())
    print(json.dumps({"h6": {k: b["h6"][k] for k in ("recorded_rating", "ladder_level_of_declared_attributes", "prior_values")},
                      "me": {k: v for k, v in b["me_differences"]["restored_if_ruled_goal_value"].items()},
                      "shared": b["cross_case"]["signature_coverage"]}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
