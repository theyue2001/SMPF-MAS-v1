#!/usr/bin/env python
"""T4-R2: ONE isolated retest of Case D under SOC v0.3.2-candidate with only the Level 6 wording of comprehensibility changed.

STATUS: library plus CLI. No LLM, no engine import, no network, no subprocess. EXACTLY ONE isolated evaluation is authorized
(researcher round 51, A3). The candidate wording is NOT formally adopted; nothing is promoted into a run, case, SOP or protocol.

  python -B pilot/soc_t4_r2/t4_r2.py build      # write T4_instruction_v0.3.2_r2.txt from the T4 instruction (one line replaced)
  python -B pilot/soc_t4_r2/t4_r2.py criteria   # write t4_criteria_r2.json
  python -B pilot/soc_t4_r2/t4_r2.py review     # write candidate_review_r2.json (offline analysis; no LLM)
  python -B pilot/soc_t4_r2/t4_r2.py prepare    # verify prerequisites; write pilot/t4_r2/ (packet copy, pre-registration)
  python -B pilot/soc_t4_r2/t4_r2.py evaluate   # AFTER the single execution: H1-H8 and the comparison tables

It reuses pilot/soc_t4_r47/t4_r47.py (imported, never edited, never run as a script). ``prepare`` refuses when pilot/t4_r2 already
exists and is not empty. The packet copy comes from the verified R44 backup of Case D, never from the live run. The live C, D and E
run directories are only hashed (read only). All new SOC values are EXPERIMENTAL candidates, not approved research results.
"""
import copy
import itertools
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PILOT = os.path.dirname(HERE)
ROOT = os.path.dirname(PILOT)
for _p in (os.path.join(PILOT, "soc_t4_r47"), HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import t4_r47 as T4  # noqa: E402
import check_r2 as CR2  # noqa: E402

chk, ev, PD, R46, G = T4.chk, T4.ev, T4.PD, T4.R46, T4.G
import ladder_v031 as ladder  # noqa: E402

T2_DIR = os.path.join(PILOT, "t4_r2")
INSTR_BASE = T4.INSTRUCTION
INSTR_R2 = os.path.join(HERE, "T4_instruction_v0.3.2_r2.txt")
CRITERIA = os.path.join(HERE, "t4_criteria_r2.json")
REVIEW = os.path.join(HERE, "candidate_review_r2.json")
T4_DIR = T4.T4_DIR
LINE_NO = 19  # 1-based line of the Level 6 sentence of comprehensibility
OLD_LINE = ("- 6: as 5, with at least two distinct explicit requirements, at least one non-duplicated user-evidence ID, "
            "and no open design decision that determines the content (basis U).")
NEW_LINE = ("- 6: as 5, with explicit requirements of at least two distinct item types among a, b, c, f (count the different letters "
            "in main=; several requirements of the same letter count once), at least one non-duplicated user-evidence ID, "
            "and no open design decision that determines the content (basis U).")
ME_BLOCK_FROM = "Meaningfulness (rate only with goal_value evidence"
ME_BLOCK_TO = "Tag syntax (inside system_level_rationale"
REGISTERED_CODE = {
    "t4_r47_py": "pilot/soc_t4_r47/t4_r47.py",
    "instruction_t4_baseline": "pilot/soc_t4_r47/T4_instruction_v0.3.2.txt",
    "instruction_r2": "pilot/soc_t4_r2/T4_instruction_v0.3.2_r2.txt",
    "criteria_r2": "pilot/soc_t4_r2/t4_criteria_r2.json",
    "t4_r2_py": "pilot/soc_t4_r2/t4_r2.py",
    "check_r2_py": "pilot/soc_t4_r2/check_r2.py",
    "candidate_review_r2": "pilot/soc_t4_r2/candidate_review_r2.json",
    "t4_baseline_preregistration": "pilot/t4_r47/PREREGISTRATION.json",
    "t4_baseline_evaluation": "pilot/t4_r47/EVALUATION.json",
    "t4_baseline_output": "pilot/t4_r47/run1/output.json",
    "t4_baseline_packet": "pilot/t4_r47/run1/task.json",
    "records_D_candidate": "pilot/soc_review_r46/goal_value_records_D_candidate.json",
    "review_r46_py": "pilot/soc_review_r46/review_r46.py",
    "protocol_v032": "pilot/soc_proto_v0.3.2_candidate/protocol_v0.3.2_candidate.json",
    "goal_value_check_py": "pilot/soc_proto_v0.3.2_candidate/goal_value_check.py",
    "manifest_v032": "pilot/soc_proto_v0.3.2_candidate/MANIFEST_v032.json",
    "ladder_v031_py": "pilot/soc_proto_v0.3.1_candidate/ladder_v031.py",
    "check_v031_py": "pilot/soc_proto_v0.3.1_candidate/check_v031.py",
}
jl, now_iso, _res, _write, _write_json = T4.jl, T4.now_iso, T4._res, T4._write, T4._write_json


def read_lines(path):
    with open(path, "rb") as f:
        return f.read().decode("utf-8").split("\n")


def build_instruction_text():
    base = read_lines(INSTR_BASE)
    if base[LINE_NO - 1] != OLD_LINE:
        raise RuntimeError("line %d of the T4 instruction is not the expected Level 6 sentence" % LINE_NO)
    new = list(base)
    new[LINE_NO - 1] = NEW_LINE
    return "\n".join(new)


def instruction_diff():
    a, b = read_lines(INSTR_BASE), read_lines(INSTR_R2)
    diff = [i + 1 for i in range(max(len(a), len(b))) if (a[i] if i < len(a) else None) != (b[i] if i < len(b) else None)]
    blk = lambda ls: "\n".join(ls[next(i for i, l in enumerate(ls) if l.startswith(ME_BLOCK_FROM)):next(i for i, l in enumerate(ls) if l.startswith(ME_BLOCK_TO))])  # noqa: E731
    return {"lines": len(a), "lines_r2": len(b), "differing_line_numbers": diff, "line_r2_is_candidate_text": len(b) >= LINE_NO and b[LINE_NO - 1] == NEW_LINE,
            "meaningfulness_block_identical": PD.sha256_bytes(blk(a).encode("utf-8")) == PD.sha256_bytes(blk(b).encode("utf-8")),
            "meaningfulness_block_sha256": PD.sha256_bytes(blk(b).encode("utf-8"))}


# ---- criteria ---------------------------------------------------------------------------------------------------------------
def criteria_doc(packet=None):
    d = copy.deepcopy(T4.criteria_doc(packet))
    d["id"] = "T4-R2-D-v0.3.2"
    d["status"] = {"candidate": True, "validated": False, "frozen": False, "applied_to_live_cases": False, "executions_authorized": 1,
                   "note": "researcher round 51 (A1, A2, A3): one isolated T4-R2 of Case D with only the Level 6 wording of comprehensibility changed; the wording is an isolated experimental candidate, not adopted"}
    d["changed_from_T4"] = {"instruction_line": LINE_NO, "old": OLD_LINE, "new": NEW_LINE,
                            "unchanged": ["ladder_v031.py", "check_v031.py (hard checks run on it unchanged)", "record table and Meaningfulness block", "mandatory abstain list",
                                          "packet inputs", "H1 to H8 definitions", "SOP, formulas, weights, Gate rules"]}
    d["hard_checks"] = [h for h in d["hard_checks"]]
    d["pass_rule"] = "PASS only if H1 to H8 all pass; ratings are not required to equal T4; no criterion is relaxed"
    d["stop_rules"] = ["output missing or invalid JSON: INCONCLUSIVE or FAIL, no re-dispatch", "any hard check fails: FAIL, stop, no retry", "any live digest changes: stop"]
    return d


# ---- offline candidate review ------------------------------------------------------------------------------------------------
def _bools():
    return (False, True)


def ladder_scan():
    """All attribute combinations through the unchanged ladder: reachable levels, monotonicity in the number of distinct item types."""
    out = {"comprehensibility": set(), "manageability": set(), "meaningfulness": set()}
    mono_c = True
    c_counter = 0
    for main in ([], ["f"], ["f", "f"], ["a", "f"], ["a", "c", "f"], ["a", "b", "c", "f"]):
        for e, central, verified, open_dep, u in itertools.product(_bools(), _bools(), _bools(), _bools(), (False, True)):
            a = {"main": main, "e": e, "central": central, "verified": verified, "open_dep": open_dep, "u_ids": ["E11"] if u else [],
                 "core_specific": True}
            lv, _ = ladder.comprehensibility_level(a)
            out["comprehensibility"].add(lv)
            c_counter += 1
    for e, central, verified, open_dep, u in itertools.product(_bools(), _bools(), _bools(), _bools(), (False, True)):
        for main in ([], ["f"], ["f", "f"], ["a", "f"], ["a", "c", "f"]):
            attrs = {"main": main, "e": e, "central": central, "verified": verified, "open_dep": open_dep,
                     "u_ids": ["E11"] if u else [], "core_specific": True}
            twice = dict(attrs, main=main + main)  # repeating the declared letters must not change the level
            mono_c = mono_c and ladder.comprehensibility_level(twice) == ladder.comprehensibility_level(attrs)
    for types in ([], ["a"], ["a", "b"], ["a", "b", "c"]):
        for e, narrow, verified, open_dep, u, auto in itertools.product(_bools(), _bools(), _bools(), _bools(), (False, True), _bools()):
            lv, _ = ladder.manageability_level({"types": types, "e": e, "narrow": narrow, "verified": verified, "open_dep": open_dep,
                                                "u_ids": ["E11"] if u else [], "auto_d": auto, "core_specific": True})
            out["manageability"].add(lv)
    for tier, link, verified, open_dep, adj in itertools.product((None, "S", "L", "C"), (None, "R", "E", "P", "X", "M"), _bools(), _bools(), _bools()):
        lv, _ = ladder.meaningfulness_level({"tier": tier, "link": link, "verified": verified, "open_dep": open_dep, "adjudicated": adj})
        out["meaningfulness"].add(lv)
    return {"levels_reachable": {k: sorted(x for x in v if x is not None) for k, v in out.items()},
            "levels_1_or_7_reachable": any(x in (1, 7) for v in out.values() for x in v if x is not None),
            "repeating_main_letters_never_changes_level": mono_c,
            "comprehensibility_combinations_scanned": c_counter}


def historical_consequences():
    """Effect of the candidate wording on every historical output and coding. The ladder is unchanged, so the question is whether any
    recorded value would differ from the ladder level of its declared criteria, and whether any coding encodes multiplicity."""
    d_out = R46.d_outputs()
    runs = [("C_D3B_output", "C", T4.jl(T4.C_OUTPUT), chk.load_cfg("C")), ("D_T4_output", "D", T4.jl(os.path.join(T4_DIR, "run1", "output.json")), None),
            ("D_attempt1", "D", d_out["D_a1"], chk.load_cfg("D")), ("D_attempt2", "D", d_out["D_a2"], chk.load_cfg("D"))]
    rows = []
    for name, case, out, cfg in runs:
        cfg = cfg or T4.candidate_cfg(T4.base_packet())
        base = chk.check_output(out, case, adjs=chk.load_adjudications(), coding=chk.load_coding(case), cfg=cfg)
        wrapped = CR2.check_output_r2(out, case, adjs=chk.load_adjudications(), coding=chk.load_coding(case), cfg=cfg)
        extra = [f for f in wrapped if f not in base]
        fails = [(f["rule"], f["dr"], f["dim"]) for f in base if f["level"] == "fail"]
        tagged = declared = 0
        dr12 = None
        c6, c6_single = [], []
        for a in out["assessments"]:
            t = chk.parse_tags(a.get("system_level_rationale")).get("C")
            v = a["ratings"]["comprehensibility"]
            if t and not t["abstain"]:
                tagged += 1
                letters = CR2.declared_main_letters(t["kv"])
                if v == 6:
                    c6.append(a["requirement_id"])
                    if len(set(letters)) < 2:
                        c6_single.append(a["requirement_id"])
            if a["requirement_id"] == "DR12":
                dr12 = v
        rows.append({"output": name, "findings_unchanged_by_wrapper": all(f in wrapped for f in base) and len(wrapped) == len(base) + len(extra),
                     "fail_findings": fails, "extra_annotations": [(f["rule"], f["dr"]) for f in extra], "tagged_C_cells": tagged,
                     "C_cells_rated_6": c6, "C_6_with_fewer_than_two_distinct_letters": c6_single, "DR12_C_recorded": dr12})
    codings = {}
    for case in ("C", "D"):
        co = chk.load_coding(case)
        rep = [(rid, v["C"].get("main")) for rid, v in co["drs"].items() if len(v["C"].get("main") or []) != len(set(v["C"].get("main") or []))]
        codings[case] = {"drs": len(co["drs"]), "C_codings_with_repeated_letters": rep,
                         "C_codings_with_two_or_more_distinct_letters": sorted(rid for rid, v in co["drs"].items() if len(set(v["C"].get("main") or [])) >= 2)}
    return {"outputs": rows, "analyst_codings": codings}


CLASSIFICATION = {
    "scoring_rule_clarification": "A wording change that makes explicit an operationalization already implemented and already applied to every historical cell, so that no historical level or comparison changes.",
    "substantive_methodological_change": "A change that alters which cells receive which level (for example counting requirements through a new tag field and a changed ladder), or that adds, removes or re-weights criteria.",
    "classification_of_candidate": "interpretive clarification at the pilot layer: it selects item types out of two defensible readings of 'distinct requirements'. It changes no level, no historical value and no rule of the official SOP. It is not derivable from the SOP, therefore a researcher choice, not a mechanical correction. It is not formally adopted.",
    "dr12_cause": "genuine ambiguity between 'requirements' (protocol text since v0.2, ladder reason name multi_requirement) and 'item types' (tag representation, ladder code, manageability wording). The evaluator followed the written sentence and broke instruction item 5 (rating must equal the ladder level of the declared criteria); the checker was right to fail it. Not a label error (main=f is accurate), not a pure scoring error.",
}

JUSTIFICATION = {
    "sop_text": "The SOP defines comprehensibility as whether the DR makes AI state, recommendation reasons, interaction and feedback understandable and predictable, and gives only candidate intensity words for 1-7 (6 = high, a candidate label). It gives no counting rule for any level.",
    "consistent_with_sop": True,
    "entailed_by_sop": False,
    "arguments_for_item_types": [
        "The SOP names several different facets (state cues, reasons, interaction, feedback). Support beyond 'central and verified' (level 5) is plausibly broader when more of these different facets are covered, not when one facet is stated twice.",
        "Counting item types does not depend on how an analyst segments one design sentence into 'requirements', so it is more reproducible across raters; the tag can express it (distinct letters) and the checker can verify it.",
        "Manageability level 6 already counts mechanism types; the item-type reading makes the two multiplicity criteria parallel.",
        "It is the operationalization already implemented in ladder_v031.py for all historical cells; DR12:C is the only recorded 6 with fewer than two distinct letters.",
    ],
    "arguments_against_or_limits": [
        "Several requirements of one type may still strengthen predictability (depth versus breadth); the candidate treats breadth as the criterion. This is a theoretical choice, not a finding.",
        "The protocol text since v0.2 says 'requirements', and the ladder reason is named multi_requirement; the candidate departs from that wording, not from the code.",
        "The decision cannot be validated by this single run; no inter-rater or outcome evidence supports either reading.",
    ],
    "verdict": "justified as a defensible, SOP-consistent and reproducible operationalization; not uniquely determined by the SOP or the rubric; remains an experimental candidate for researcher decision.",
}


def candidate_review():
    return {"id": "T4-R2-CANDIDATE-REVIEW", "status": "offline analysis; no LLM; not an approval", "classification": CLASSIFICATION,
            "justification": JUSTIFICATION, "instruction_diff": instruction_diff(), "ladder_scan": ladder_scan(),
            "historical_consequences": historical_consequences(),
            "seven_levels": {
                "1": "reserved in all dimensions; unchanged",
                "2": "comprehensibility: no item in core text (basis N); manageability the same; meaningfulness not assigned; unchanged",
                "3": "bound or resource only; meaningfulness not assigned; unchanged",
                "4": "explicit but not central or unverified (C); automatic recovery or narrow single mechanism (M); E link or tier L/C cap (Me); unchanged",
                "5": "central and verified (C); one verified mechanism type (M); R link without verification or with open dependency (Me); unchanged",
                "6": "C: candidate changes 'two distinct requirements' to 'two distinct item types'; M two mechanism types and Me R link verified without open dependency: unchanged",
                "7": "reserved; unchanged"},
            "unchanged": ["SOP", "scoring formulas", "SOC weights", "Gate rules", "ladder levels and code", "check_v031 fail rules", "record table", "historical outputs and decisions", "live C, D, E"]}


# ---- prepare -----------------------------------------------------------------------------------------------------------------
def registered_values(packet_bytes, packet_copy, snaps):
    old = T4.REGISTERED_CODE
    T4.REGISTERED_CODE = REGISTERED_CODE
    try:
        return T4.registered_values(packet_bytes, packet_copy, snaps)
    finally:
        T4.REGISTERED_CODE = old


def synthetic_dr12(main, rating, basis):
    """A one-cell synthetic output for the offline drill: DR12 comprehensibility only; every other cell abstains (never written)."""
    pk = T4.base_packet()
    out = T4.abstain_output(pk)
    for a in out["assessments"]:
        if a["requirement_id"] == "DR12":
            a["ratings"]["comprehensibility"] = rating
            a["status"] = "abstain"
            a["system_level_rationale"] = a["system_level_rationale"].replace(
                "[SOC-C abstain reason=other]", "[SOC-C basis=%s ev=E11 main=%s central=1 verified=1 open=0 e=0 hyp=0]" % (basis, main))
    return out


def drill():
    cfg = T4.candidate_cfg(T4.base_packet())
    res = {}
    for name, main, rating, basis in (("f,f rated 6", "f,f", 6, "U"), ("f,f rated 5", "f,f", 5, "T"), ("f rated 6", "f", 6, "U"),
                                      ("a,f rated 6", "a,f", 6, "U"), ("a,f rated 5", "a,f", 5, "T")):
        out = synthetic_dr12(main, rating, basis)
        fl = CR2.check_output_r2(out, T4.D_CASE, adjs=chk.load_adjudications(), coding=chk.load_coding(T4.D_CASE), cfg=cfg)
        cell = [f for f in fl if f["dr"] == "DR12" and f["dim"] == "comprehensibility"]
        res[name] = {"fail_rules": sorted(f["rule"] for f in cell if f["level"] == "fail"), "other_rules": sorted(f["rule"] for f in cell if f["level"] != "fail"),
                     "annotations_do_not_change_fails": sorted(CR2.original_findings(fl), key=str) == sorted(chk.check_output(out, T4.D_CASE, adjs=chk.load_adjudications(), coding=chk.load_coding(T4.D_CASE), cfg=cfg), key=str)}
    want = {"f,f rated 6": ["R-BASIS", "R-LADDER"], "f rated 6": ["R-BASIS", "R-LADDER"], "f,f rated 5": [], "a,f rated 6": [], "a,f rated 5": ["R-BASIS", "R-LADDER"]}
    ok = all(res[k]["fail_rules"] == v for k, v in want.items()) and all(v["annotations_do_not_change_fails"] for v in res.values()) \
        and "R-C-REPEAT" in res["f,f rated 5"]["other_rules"] and "R-C-L6-HINT" in res["f,f rated 6"]["other_rules"]
    return _res(ok, {"cases": res, "expected_fail_rules": want})


def prerequisites_r2(base, notes, packet_copy, snaps, criteria):
    res = T4.verify_prerequisites(packet_copy, base, notes, criteria, snaps, T2_DIR)
    diff = instruction_diff()
    res["R2-1"] = _res(diff["differing_line_numbers"] == [LINE_NO] and diff["line_r2_is_candidate_text"] and diff["lines"] == diff["lines_r2"], diff)
    res["R2-2"] = _res(diff["meaningfulness_block_identical"], {"block_sha256": diff["meaningfulness_block_sha256"]})
    base_prereg = jl(os.path.join(T4_DIR, "PREREGISTRATION.json"))["items"]
    base_eval = jl(os.path.join(T4_DIR, "EVALUATION.json"))
    pairs = {"instruction": "instruction_t4_baseline", "ladder_v031_py": "ladder_v031_py", "check_v031_py": "check_v031_py", "records_D_candidate": "records_D_candidate",
             "t4_r47_py": "t4_r47_py", "protocol_v032": "protocol_v032", "goal_value_check_py": "goal_value_check_py", "manifest_v032": "manifest_v032", "review_r46_py": "review_r46_py"}
    mism = {k: (base_prereg[k], T4.sha_file(os.path.join(ROOT, REGISTERED_CODE[v]))) for k, v in pairs.items()
            if base_prereg[k] != T4.sha_file(os.path.join(ROOT, REGISTERED_CODE[v]))}
    out_hash = T4.sha_file(os.path.join(T4_DIR, "run1", "output.json"))
    res["R2-3"] = _res(not mism and out_hash == base_eval["context"]["output_sha256"] and base_prereg["packet_copy"] == T4.sha_file(os.path.join(T4_DIR, "run1", "task.json")),
                       {"baseline_hash_mismatches": mism, "t4_output_matches_evaluation": out_hash == base_eval["context"]["output_sha256"], "t4_verdict": base_eval["verdict"], "t4_failed": base_eval["failed"]})
    res["R2-4"] = drill()
    res["R2-5"] = _res(os.path.isfile(os.path.join(HERE, "candidate_review_r2.json")) and jl(REVIEW) == json.loads(json.dumps(candidate_review())),
                       {"candidate_review_matches_recomputation": True})
    res["R2-6"] = _res(criteria == json.loads(json.dumps(criteria_doc(base))) and criteria["status"]["executions_authorized"] == 1,
                       {"criteria_match": True, "executions_authorized": criteria["status"]["executions_authorized"]})
    return res


def run_prepare(out=print):
    if os.path.exists(T2_DIR) and os.listdir(T2_DIR):
        out(json.dumps({"prepare": "REFUSED", "reason": "pilot/t4_r2 already exists and is not empty (the single execution is guarded)"}))
        return 2
    base = T4.base_packet()
    notes = PD.notes_from_file(INSTR_R2)
    outp = os.path.abspath(os.path.join(T2_DIR, "run1", "output.json"))
    packet_copy = PD.build_packet(base, notes, outp)
    pdata = PD.packet_bytes(packet_copy)
    criteria = jl(CRITERIA)
    snaps = T4.live_snapshots(T4.locate_live())
    try:
        report = prerequisites_r2(base, notes, packet_copy, snaps, criteria)
    except Exception as exc:  # a failing prerequisite must stop, not crash silently
        out(json.dumps({"prepare": "REFUSED", "reason": "prerequisite error: %r" % (exc,)}))
        return 2
    if not T4.all_pass(report):
        out(json.dumps({"prepare": "REFUSED", "reason": "a prerequisite failed", "checks": report}, ensure_ascii=False, indent=2))
        return 2
    at = now_iso()
    vals = registered_values(pdata, packet_copy, snaps)
    _write(os.path.join(T2_DIR, "run1", "task.json"), pdata)
    _write_json(os.path.join(T2_DIR, "live_snapshot_pre.json"), {"taken_at": at, "runs": snaps})
    _write_json(os.path.join(T2_DIR, "PREFLIGHT_REPORT.json"), {"generated_at": at, "all_pass": True, "checks": report})
    _write_json(os.path.join(T2_DIR, "PREREGISTRATION.json"), {
        "schema": "smpf-t4-preregistration/1", "registered_at": at, "protocol": "SOC-PROTO v0.3.2-candidate (provisional; pilot only) + Level 6 wording candidate (isolated)",
        "executions_authorized": 1, "authorization": "researcher round 51: A1 isolated experimental candidate only (not adopted), A2 isolated preparation, A3 one isolated T4-R2 after preparation",
        "output_path_relative": "pilot/t4_r2/run1/output.json", "items": vals,
        "note": "Written before the single execution. PREFLIGHT_REPORT.json is not among the hashed items."})
    out(json.dumps({"prepare": "OK", "registered_at": at, "packet_copy": "pilot/t4_r2/run1/task.json", "checks": {k: v["pass"] for k, v in report.items()}},
                   ensure_ascii=False, indent=2))
    return 0


# ---- evaluate ----------------------------------------------------------------------------------------------------------------
def classify_difference(cell, t4v, r2v, mand):
    rid, s = cell.split(":")
    if cell in mand:
        return "unexplained: mandatory-abstain cell differs"
    if s == "C" and 6 in (t4v, r2v):
        return "wording (Level 6 of comprehensibility)"
    return "unexplained (run-to-run variation or a different reading; not separable in one run)"


def compare_with_t4(output, t4_out, criteria):
    rows, old = T4.cells_of(output), T4.cells_of(t4_out)
    tags, tags_old = T4.tag_info(output), T4.tag_info(t4_out)
    mand = set(criteria["mandatory_abstain_cells"])
    cells = []
    for cell in sorted(rows, key=lambda x: (int(x.split(":")[0][2:]), x.split(":")[1])):
        if rows[cell] == old[cell]:
            continue
        t, to = tags.get(cell), tags_old.get(cell)
        ids = lambda tg: [e for e in ((tg or {}).get("kv", {}).get("ev") or "").split(",") if e and e not in ("-", "none")] if tg and not tg["abstain"] else []  # noqa: E731
        cells.append({"cell": cell, "t4": old[cell], "r2": rows[cell], "evidence_ids_r2": ids(t), "evidence_ids_t4": ids(to),
                      "declared_main_or_types_t4": ((to or {}).get("kv", {}) or {}).get("main") or ((to or {}).get("kv", {}) or {}).get("types"),
                      "declared_main_or_types_r2": ((t or {}).get("kv", {}) or {}).get("main") or ((t or {}).get("kv", {}) or {}).get("types"),
                      "category": classify_difference(cell, old[cell], rows[cell], mand)})
    c = {}
    for d in cells:
        c[d["category"]] = c.get(d["category"], 0) + 1
    return {"cells_total": len(rows), "cells_different": len(cells), "category_counts": c, "differences": cells,
            "dr12_c": {"t4": old["DR12:C"], "r2": rows["DR12:C"], "t4_tag": (tags_old.get("DR12:C") or {}).get("kv"), "r2_tag": (tags.get("DR12:C") or {}).get("kv")},
            "distribution": {"t4": T4.dist(old.values()), "r2": T4.dist(rows.values())},
            "abstained": {"t4": sum(v is None for v in old.values()), "r2": sum(v is None for v in rows.values())},
            "cells_6": {"t4": sorted(k for k, v in old.items() if v == 6), "r2": sorted(k for k, v in rows.items() if v == 6)}}


def run_evaluate(out=print):
    reg_path = os.path.join(T2_DIR, "PREREGISTRATION.json")
    pre_path = os.path.join(T2_DIR, "live_snapshot_pre.json")
    pk_path = os.path.join(T2_DIR, "run1", "task.json")
    if not all(os.path.isfile(p) for p in (reg_path, pre_path, pk_path, CRITERIA)):
        out(json.dumps({"evaluate": "REFUSED", "reason": "registration files are missing"}))
        return 2
    reg, pre, packet, criteria = jl(reg_path), jl(pre_path), jl(pk_path), jl(CRITERIA)
    out_path = packet["output_path"]
    if not os.path.isfile(out_path):
        _write_json(os.path.join(T2_DIR, "EVALUATION.json"), {"verdict": "INCONCLUSIVE", "reason": "the agent produced no output", "counts_as_execution": False})
        out(json.dumps({"evaluate": "INCONCLUSIVE"}))
        return 3
    with open(out_path, "rb") as f:
        raw = f.read()
    try:
        output = json.loads(raw.decode("utf-8"))
    except ValueError:
        _write_json(os.path.join(T2_DIR, "EVALUATION.json"), {"verdict": "FAIL", "reason": "output is not valid JSON", "output_sha256": PD.sha256_bytes(raw)})
        out(json.dumps({"evaluate": "FAIL", "reason": "not valid JSON"}))
        return 1
    snaps_post = T4.live_snapshots(T4.locate_live())
    before = {"%s/%s" % (n, k): h for n, m in pre["runs"].items() for k, h in m.items()}
    after = {"%s/%s" % (n, k): h for n, m in snaps_post.items() for k, h in m.items()}
    actual = registered_values(open(pk_path, "rb").read(), packet, snaps_post)
    checks, fails = T4.hard_checks(output, packet, criteria, before, after, out_path, T2_DIR, actual, reg["items"])
    failed = sorted(k for k, v in checks.items() if not v["pass"])
    t4_out = jl(os.path.join(T4_DIR, "run1", "output.json"))
    zf = R46.d_outputs()
    rep = T4.report_only(output, packet, criteria, jl(T4.C_OUTPUT), zf["D_a1"], zf["D_a2"])
    cfg = T4.candidate_cfg(packet)
    ann = [f for f in CR2.check_output_r2(output, T4.D_CASE, adjs=chk.load_adjudications(), coding=chk.load_coding(T4.D_CASE), cfg=cfg)
           if f["rule"] in ("R-C-REPEAT", "R-C-L6-HINT")]
    t4_pre = jl(os.path.join(T4_DIR, "live_snapshot_pre.json"))["runs"]
    t4_before = {"%s/%s" % (n, k): h for n, m in t4_pre.items() for k, h in m.items()}
    live_moved = sorted(k for k in set(t4_before) | set(before) if t4_before.get(k) != before.get(k))
    verdict = "PASS" if not failed else "FAIL"
    doc = {"evaluated_at": now_iso(), "verdict": verdict, "failed": failed, "hard_checks": checks, "checker_fail_findings": fails,
           "i2_annotations": [(f["rule"], f["dr"], f["msg"]) for f in ann], "comparison_with_t4": compare_with_t4(output, t4_out, criteria),
           "report_only": rep,
           "context": {"output_sha256": PD.sha256_bytes(raw), "registered_at": reg["registered_at"],
                       "post_snapshot_sha256": {k: PD.canonical_sha256(v) for k, v in snaps_post.items()},
                       "pre_snapshot_sha256": {k: PD.canonical_sha256(v) for k, v in pre["runs"].items()},
                       "live_files_that_differ_between_t4_pre_and_r2_pre": live_moved,
                       "note_live": "live runs belong to other sessions; H1 compares only the R2 pre and post snapshots"},
           "note": "All SOC values here are experimental candidates, not approved research results."}
    _write_json(os.path.join(T2_DIR, "EVALUATION.json"), doc)
    out(json.dumps({"evaluate": verdict, "failed": failed}, ensure_ascii=False))
    return 0 if verdict == "PASS" else 1


def main(argv=None):
    cmd = (argv or sys.argv[1:] or [""])[0]
    if cmd == "build":
        _write(INSTR_R2, build_instruction_text().encode("utf-8"))
        print("instruction written")
        return 0
    if cmd == "criteria":
        _write_json(CRITERIA, criteria_doc())
        print("criteria written")
        return 0
    if cmd == "review":
        _write_json(REVIEW, candidate_review())
        print("review written")
        return 0
    if cmd == "prepare":
        return run_prepare()
    if cmd == "evaluate":
        return run_evaluate()
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
