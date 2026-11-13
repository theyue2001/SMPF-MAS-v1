#!/usr/bin/env python
"""T4 pilot of Case D under SOC protocol v0.3.2-candidate (round 47): preparation, verification and evaluation.

STATUS: library plus CLI. No LLM, no engine import, no network, no subprocess. EXACTLY ONE isolated evaluation of Case D is
authorized (researcher round 47); this authorization is not formal approval of v0.3.2.

  python -B pilot/soc_t4_r47/t4_r47.py criteria    # write t4_criteria_r47.json (deterministic; before prepare)
  python -B pilot/soc_t4_r47/t4_r47.py prepare     # verify prerequisites; write pilot/t4_r47/ (packet copy, pre-registration)
  python -B pilot/soc_t4_r47/t4_r47.py evaluate    # AFTER the single execution: checks + comparison tables

``prepare`` refuses (exit 2, writes nothing) when pilot/t4_r47 already exists and is not empty, or when any prerequisite fails.
The packet copy is taken from the verified R44 backup of the Case D run (never from the live run) and gets an output_path
inside pilot/t4_r47/run1/. The live C, D and E run directories are only hashed (read only) before and after.
All new SOC values are EXPERIMENTAL candidates, not approved research results; nothing is promoted or written to a run.
"""
import copy
import datetime
import glob
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PILOT = os.path.dirname(HERE)
ROOT = os.path.dirname(PILOT)
T4_DIR = os.path.join(PILOT, "t4_r47")
INSTRUCTION = os.path.join(HERE, "T4_instruction_v0.3.2.txt")
CRITERIA = os.path.join(HERE, "t4_criteria_r47.json")
for _p in (os.path.join(PILOT, "soc_review_r46"), os.path.join(PILOT, "soc_d3b_r42"), os.path.join(PILOT, "soc_proto_v0.3.2_candidate"),
           os.path.join(PILOT, "soc_proto_v0.3.1_candidate")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import check_v031 as chk  # noqa: E402
import evaluate_d3b_r42 as ev  # noqa: E402
import goal_value_check as G  # noqa: E402
import prepare_d3b as PD  # noqa: E402  (pure helpers only: notes_from_file, packet_bytes, inputs_hash, hashing)
import review_r46 as R46  # noqa: E402

DIMS = ("comprehensibility", "manageability", "meaningfulness")
SHORT = {"comprehensibility": "C", "manageability": "M", "meaningfulness": "Me"}
D_CASE = "D"
C_OUTPUT = os.path.join(PILOT, "d3b", "run1", "output.json")
C_PACKET = os.path.join(PILOT, "d3b", "run1", "task.json")
LIVE_PATTERNS = {"C": "SYN_C_SLEEP_COMPLETE_V2/B1/RUN-*", "D": "SYN_D_ACTIVITY_COMPLETE_V2/B1/RUN-*",
                 "E": "SYN_E_SPEAKING_COMPLETE_V3/B1/RUN-*"}
REGISTERED_CODE = {"t4_r47_py": "pilot/soc_t4_r47/t4_r47.py", "instruction": "pilot/soc_t4_r47/T4_instruction_v0.3.2.txt",
                   "criteria": "pilot/soc_t4_r47/t4_criteria_r47.json",
                   "records_D_candidate": "pilot/soc_review_r46/goal_value_records_D_candidate.json",
                   "review_r46_py": "pilot/soc_review_r46/review_r46.py",
                   "protocol_v032": "pilot/soc_proto_v0.3.2_candidate/protocol_v0.3.2_candidate.json",
                   "goal_value_check_py": "pilot/soc_proto_v0.3.2_candidate/goal_value_check.py",
                   "manifest_v032": "pilot/soc_proto_v0.3.2_candidate/MANIFEST_v032.json",
                   "ladder_v031_py": "pilot/soc_proto_v0.3.1_candidate/ladder_v031.py",
                   "check_v031_py": "pilot/soc_proto_v0.3.1_candidate/check_v031.py"}


def jl(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def now_iso():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def _norm(p):
    return os.path.normcase(os.path.abspath(p))


def _inside(child, parent):
    c, p = _norm(child), _norm(parent)
    return c == p or c.startswith(p + os.sep)


# ---- inputs ----------------------------------------------------------------------------------------------------------------
def base_packet():
    """The Case D attempt-1 SOC packet (no revision notes) from the verified R44 backup; inputs are identical to attempt 2."""
    zf = R46._zip()
    if zf is None:
        raise RuntimeError("the verified R44 backup of the Case D run is not on this disk")
    return json.loads(R46._member(zf, "soc_evaluator__evaluate_soc__a1__ad247650/task.json"))


def locate_live():
    roots = [os.environ.get("TEMP", ""), os.environ.get("TMP", "")]
    out = {}
    for name, pat in LIVE_PATTERNS.items():
        found = []
        for r in roots:
            if r:
                found += glob.glob(os.path.join(r, "claude", "*", "*", "scratchpad", "live", pat))
        found = sorted(set(os.path.abspath(f) for f in found))
        if len(found) != 1:
            raise RuntimeError("expected exactly one live run directory for Case %s, found %d" % (name, len(found)))
        out[name] = found[0]
    return out


def live_snapshots(dirs):
    return {k: ev.snapshot(v) for k, v in dirs.items()}


def candidate_records():
    return R46.build_d_records()


def record_sets():
    doc = candidate_records()
    out = {"goal_value": [], "unadjudicated": [], "not_goal_value": []}
    for r in doc["records"]:
        out[r["judgement"]].append(r["evidence_id"])
    return {k: sorted(v) for k, v in out.items()}


def candidate_cfg(packet=None):
    """The Case D case config with the v0.3.2 candidate records: only goal_value records are anchors (E02 and E04 are not).
    Tier fields are recomputed from the packet; the case config on disk is not touched."""
    pk = packet or base_packet()
    cfg = copy.deepcopy(chk.load_cfg(D_CASE))
    gv = set(record_sets()["goal_value"])
    for k, v in cfg["evidence"].items():
        v["me_eligible"] = k in gv
    reach, ctx = R46.reach_from_packet(pk)
    gctx = {ctx[i] for i in gv if i in ctx}
    for dr, d in cfg["drs"].items():
        own, rch = gv & reach[dr]["own"], gv & reach[dr]["reach"]
        rctx = {ctx[i] for i in reach[dr]["reach"]}
        d["own_goal_evidence"] = sorted(own)
        d["goal_evidence_own_or_linked"] = sorted(rch)
        d["allowed_goal_evidence"] = sorted(rch)
        d["goal_evidence_context_only"] = sorted(i for i in gv if ctx.get(i) in rctx and i not in rch)
        d["adjudication"] = None
    return cfg


def criteria_doc(packet=None):
    cfg = candidate_cfg(packet)
    ids = list(cfg["drs"])
    mandatory = sorted(["%s:Me" % r for r in ids if chk.tier_for(cfg, r) in (None, "C")])
    eligible = sorted(["%s:Me" % r for r in ids if chk.tier_for(cfg, r) in ("S", "L")])
    return {
        "id": "T4-R47-D-v0.3.2",
        "status": {"candidate": True, "validated": False, "frozen": False, "applied_to_live_cases": False,
                   "executions_authorized": 1, "note": "researcher round 47: ONE isolated T4 evaluation of Case D under v0.3.2 as a provisional candidate; not a formal methodological approval"},
        "primary_goal_value_set_for_D": "C-consistent candidate records (E02 and E04 unadjudicated); decision R-D1 is not made, this is the plan's stated assumption",
        "goal_value_records": record_sets(),
        "mandatory_abstain_cells": mandatory,
        "mandatory_abstain_reason": "meaningfulness: no goal_value anchor in tier S or L (tier none, or tier C without a researcher ruling)",
        "assessable_meaningfulness_cells": eligible,
        "tiers_candidate": {r: chk.tier_for(cfg, r) for r in ids},
        "hard_checks": ["H1 isolation (live C, D, E digests unchanged; exactly one output, inside pilot/t4_r47)",
                        "H2 integrity (schema keys, all DRs, status values)", "H3 traceability (evidence IDs exist; meaningfulness cites only goal_value records and only allowed DR evidence)",
                        "H4 no weights, no forbidden keys, no levels 1 or 7", "H5 mandatory abstentions respected",
                        "H6 declared criteria consistent with the ladder (no checker failure of R-TAG, R-BASIS, R-LADDER, R-LADDER-ABST, R-ME-RES, R-EFUNC)",
                        "H7 no approved status", "H8 pre-registration hashes recompute equal; exactly one output file"],
        "report_only": ["I1 evidence support", "I2 abstention rate and reasons", "I3 rating distribution", "I4 cross-case rule consistency",
                        "I5 differences from existing outputs (D attempts 1 and 2; C D3-B as reference)", "I6 low levels and unsupported-assumption screens"],
    }


# ---- synthetic self-test output (everything abstained; never written) --------------------------------------------------------
def abstain_output(packet):
    asm = []
    for dr in packet["inputs"]["approved_requirements"]:
        segs = ["%s: EVIDENCE: none. APPRAISAL: self-test. [SOC-%s abstain reason=other]" % (s, s) for s in ("C", "M", "Me")]
        asm.append({"case_id": packet["case_id"], "requirement_id": dr["requirement_id"], "evidence_ids": list(dr["evidence_ids"]),
                    "ratings": {d: None for d in DIMS}, "status": "abstain", "system_level_rationale": " ".join(segs)})
    return {"case_id": packet["case_id"], "uncertainties": [], "conflicts": [], "status": "needs_review", "assessments": asm}


def _res(ok, detail):
    return {"pass": bool(ok), "detail": detail}


def _has_key(line, key):
    return bool(re.search(r"(?<![A-Za-z])" + re.escape(key) + "=", line or ""))


def parse_record_table(notes):
    """The record table written in the instruction: {judgement: [ids]}."""
    line = next((n for n in notes if n.startswith("- Record table")), "")
    out = {}
    for j in ("goal_value", "unadjudicated", "not_goal_value"):
        m = re.search(r"\b" + j + r": ((?:E\d{2}(?:, )?)+)", line)
        out[j] = sorted(re.findall(r"E\d{2}", m.group(1))) if m else []
    return out


def verify_prerequisites(packet_copy, base, notes, criteria, snaps, t4_dir):
    cfg = candidate_cfg(base)
    ids = [r["requirement_id"] for r in base["inputs"]["approved_requirements"]]
    text = "\n".join(notes)
    res = {}
    out = packet_copy.get("output_path") or ""
    forbidden = [os.path.join(PILOT, d) for d in os.listdir(PILOT) if os.path.isdir(os.path.join(PILOT, d)) and d != "t4_r47"]
    res["P1"] = _res(bool(snaps) and all(snaps.values()) and not any(_inside(t4_dir, p) for p in forbidden)
                     and _inside(out, os.path.join(t4_dir, "run1")) and os.path.basename(out) == "output.json",
                     {"output_path_is_run1_output": _inside(out, os.path.join(t4_dir, "run1")), "snapshots": {k: len(v) for k, v in snaps.items()}})
    ideal = abstain_output(base)
    mutated = copy.deepcopy(ideal)
    mutated["assessments"].pop()
    res["P2"] = _res(len(ids) == 12 and ev.integrity(ideal, base)["pass"] and not ev.integrity(mutated, base)["pass"],
                     {"dr_count": len(ids), "accepts_abstain_output": ev.integrity(ideal, base)["pass"],
                      "rejects_a_missing_dr": not ev.integrity(mutated, base)["pass"]})
    pk_ids = {e["evidence_id"] for e in base["inputs"]["evidence"]}
    res["P3"] = _res(pk_ids == set(cfg["evidence"]) and all("allowed_goal_evidence" in d for d in cfg["drs"].values()),
                     {"packet_only": sorted(pk_ids - set(cfg["evidence"])), "config_only": sorted(set(cfg["evidence"]) - pk_ids)})
    d = {"approved_soc_weights_readonly": base["inputs"].get("approved_soc_weights_readonly"),
         "drs_with_qfd_raw": [r["requirement_id"] for r in base["inputs"]["approved_requirements"] if r.get("qfd_raw") is not None],
         "weight_assignment_patterns_in_notes": [p.pattern for p in ev.WEIGHT_ASSIGNMENT if p.search(text)],
         "reserved_statement": "Levels 1 and 7 are reserved" in text}
    res["P4"] = _res(d["approved_soc_weights_readonly"] is None and not d["drs_with_qfd_raw"] and not d["weight_assignment_patterns_in_notes"]
                     and d["reserved_statement"], d)
    expected = sorted("%s:Me" % r for r in ids if chk.tier_for(cfg, r) in (None, "C"))
    res["P5"] = _res(expected == criteria["mandatory_abstain_cells"] and len(expected) == 7,
                     {"recomputed": expected, "criteria": criteria["mandatory_abstain_cells"]})
    lines = {s: next((n for n in notes if n.startswith("[SOC-%s " % s)), None) for s in ("C", "M", "Me")}
    missing = {s: sorted(k for k in chk.REQUIRED_KEYS[s] if not _has_key(lines[s], k)) if lines[s] else "no syntax line" for s in lines}
    fails = [f for f in chk.check_output(ideal, D_CASE, adjs=chk.load_adjudications(), coding=chk.load_coding(D_CASE), cfg=cfg) if f["level"] == "fail"]
    res["P6"] = _res(all(v == [] for v in missing.values()) and _has_key(lines["M"], "efunc") and not fails,
                     {"missing_tag_fields": missing, "checker_fails_on_abstain_output": fails})
    instructs = re.search(r"(?i)\b(?:set|mark|use|assign|give)\b[^.\n]{0,60}\bapproved\b", text)
    status_enum = (base.get("output_schema", {}).get("properties", {}).get("status", {}) or {}).get("enum", [])
    res["P7"] = _res("Item statuses: proposed, needs_review or abstain only." in text and not instructs
                     and "Never set any item status to `approved`" in (base.get("instructions") or "") and "approved" not in status_enum,
                     {"notes_instruct_approved": instructs.group(0) if instructs else None, "status_enum": status_enum})
    table = parse_record_table(notes)
    res["P8"] = _res(table == record_sets() and table["unadjudicated"] == ["E02", "E04"],
                     {"instruction_table": table, "records_file": record_sets()})
    proto = jl(G.PROTOCOL)
    flags = {k: proto[k] for k in ("validated", "frozen", "applied_to_live_cases", "g3_declared_passed", "dr09_resolved")}
    res["P9"] = _res(not any(flags.values()) and criteria["status"]["executions_authorized"] == 1 and criteria["status"]["candidate"] is True,
                     {"protocol_flags": flags, "executions_authorized": criteria["status"]["executions_authorized"]})
    pre = (not os.path.exists(t4_dir)) or not os.listdir(t4_dir)
    res["PRE-1"] = _res(pre and packet_copy["inputs_hash"] == base["inputs_hash"] and PD.inputs_hash(packet_copy["inputs"]) == base["inputs_hash"]
                        and packet_copy["inputs"] == base["inputs"] and out != base["output_path"],
                        {"t4_dir_empty": pre, "inputs_unchanged": packet_copy["inputs"] == base["inputs"],
                         "output_path_differs_from_live": out != base["output_path"], "revision_notes": len(packet_copy["revision_notes"])})
    return res


def all_pass(rep):
    return all(v["pass"] for v in rep.values())


def sha_file(path):
    return PD.sha256_file(path)


def registered_values(packet_bytes, packet_copy, snaps):
    vals = {k: sha_file(os.path.join(ROOT, p)) for k, p in REGISTERED_CODE.items()}
    vals["packet_copy"] = PD.sha256_bytes(packet_bytes)
    vals["inputs_hash"] = packet_copy["inputs_hash"]
    for k, s in snaps.items():
        vals["live_snapshot_" + k] = PD.canonical_sha256(s)
    return vals


def _write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def _write_json(path, obj):
    _write(path, (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def run_prepare(out=print):
    if os.path.exists(T4_DIR) and os.listdir(T4_DIR):
        out(json.dumps({"prepare": "REFUSED", "reason": "pilot/t4_r47 already exists and is not empty (the single execution is guarded)"}))
        return 2
    base = base_packet()
    notes = PD.notes_from_file(INSTRUCTION)
    outp = os.path.abspath(os.path.join(T4_DIR, "run1", "output.json"))
    packet_copy = PD.build_packet(base, notes, outp)
    pdata = PD.packet_bytes(packet_copy)
    criteria = jl(CRITERIA)
    if criteria != criteria_doc(base):
        out(json.dumps({"prepare": "REFUSED", "reason": "t4_criteria_r47.json differs from the deterministic criteria: run the criteria command"}))
        return 2
    snaps = live_snapshots(locate_live())
    report = verify_prerequisites(packet_copy, base, notes, criteria, snaps, T4_DIR)
    if not all_pass(report):
        out(json.dumps({"prepare": "REFUSED", "reason": "a prerequisite failed", "checks": report}, ensure_ascii=False, indent=2))
        return 2
    at = now_iso()
    vals = registered_values(pdata, packet_copy, snaps)
    _write(os.path.join(T4_DIR, "run1", "task.json"), pdata)
    _write_json(os.path.join(T4_DIR, "live_snapshot_pre.json"), {"taken_at": at, "runs": snaps})
    _write_json(os.path.join(T4_DIR, "PREFLIGHT_REPORT.json"), {"generated_at": at, "all_pass": True, "checks": report})
    _write_json(os.path.join(T4_DIR, "PREREGISTRATION.json"), {
        "schema": "smpf-t4-preregistration/1", "registered_at": at, "protocol": "SOC-PROTO v0.3.2-candidate (provisional; pilot only)",
        "executions_authorized": 1, "authorization": "researcher round 47: ONE isolated T4 pilot of Case D; not formal approval of v0.3.2",
        "output_path_relative": "pilot/t4_r47/run1/output.json", "items": vals,
        "note": "Written before the single execution. PREFLIGHT_REPORT.json is not among the hashed items."})
    out(json.dumps({"prepare": "OK", "registered_at": at, "packet_copy": "pilot/t4_r47/run1/task.json",
                    "checks": {k: v["pass"] for k, v in report.items()}, "mandatory_abstain_cells": criteria["mandatory_abstain_cells"]},
                   ensure_ascii=False, indent=2))
    return 0


# ---- evaluation --------------------------------------------------------------------------------------------------------------
def count_outputs(d):
    return sum(1 for _, _, fs in os.walk(d) for f in fs if f == "output.json")


QUOTE = re.compile(r"「([^」]+)」")


def haystack(packet):
    parts = []

    def walk(o):
        if isinstance(o, dict):
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
        elif isinstance(o, str):
            parts.append(o)
    walk(packet["inputs"])
    return re.sub(r"\s+", "", "\n".join(parts))


def quote_screen(output, packet):
    hay = haystack(packet)
    unmatched = []
    total = 0
    for a in output.get("assessments", []):
        for q in QUOTE.findall(a.get("system_level_rationale") or ""):
            for part in re.split(r"[…]|\.{2,}", q):
                s = re.sub(r"\s+", "", part)
                if len(s) < 4:
                    continue
                total += 1
                if s not in hay:
                    unmatched.append((a["requirement_id"], part[:60]))
    return {"quotes_checked": total, "not_found_in_packet": unmatched}


def cells_of(output):
    rows = {}
    for a in output["assessments"]:
        for d in DIMS:
            rows["%s:%s" % (a["requirement_id"], SHORT[d])] = a["ratings"][d]
    return rows


def dist(vals):
    c = {}
    for v in vals:
        if v is not None:
            c[str(v)] = c.get(str(v), 0) + 1
    return dict(sorted(c.items()))


def hard_checks(output, packet, criteria, live_before, live_after, out_path, t4_dir, prereg_actual, prereg_registered):
    cfg = candidate_cfg(packet)
    res = {}
    changed = sorted(k for k in set(live_before) | set(live_after) if live_before.get(k) != live_after.get(k))
    n_out = count_outputs(t4_dir)
    res["H1"] = _res(not changed and _inside(out_path, os.path.join(t4_dir, "run1")) and n_out == 1,
                     {"changed_files_in_live_runs": changed, "outputs_in_t4_dir": n_out})
    res["H2"] = ev.integrity(output, packet)
    fails = [f for f in chk.check_output(output, D_CASE, adjs=chk.load_adjudications(), coding=chk.load_coding(D_CASE), cfg=cfg) if f["level"] == "fail"]
    trace = ev.traceability(output, packet)
    me_fail = [f for f in fails if f["rule"] in ("R-ME-GOAL", "R-ME-LINK", "R-ME-TIER")]
    res["H3"] = _res(trace["pass"] and not me_fail, {"unknown_evidence": trace["detail"], "meaningfulness_findings": me_fail})
    nw = ev.no_weight_assignment(output)
    rng = [f for f in fails if f["rule"] == "R-RANGE"]
    res["H4"] = _res(nw["pass"] and not rng, {"weights": nw["detail"], "range": rng})
    rows = cells_of(output)
    rated = [(c, rows.get(c)) for c in criteria["mandatory_abstain_cells"] if rows.get(c) is not None]
    res["H5"] = _res(not rated, {"mandatory_cells_that_were_rated": rated, "mandatory_cells": len(criteria["mandatory_abstain_cells"])})
    ac6 = [f for f in fails if f["rule"] in ev.AC_RULES["AC-6"]]
    res["H6"] = _res(not ac6, {"findings": ac6, "all_fail_findings": fails})
    res["H7"] = ev.no_approval(output)
    bad = [k for k, want in prereg_registered.items() if prereg_actual.get(k) != want and not (k.startswith("live_snapshot_"))]
    res["H8"] = _res(not bad and n_out == 1, {"hash_differs": bad, "outputs_in_t4_dir": n_out})
    return res, fails


def declared_attrs(output, case, cfg):
    adjs = chk.load_adjudications()
    out = {}
    for a in output["assessments"]:
        tags = chk.parse_tags(a.get("system_level_rationale"))
        for dim in DIMS:
            t = tags.get(SHORT[dim])
            if t and not t["abstain"]:
                out["%s:%s" % (a["requirement_id"], SHORT[dim])] = (dim, chk.attrs_from_tag(cfg, a["requirement_id"], dim, t, adjs, case), t)
    return out


def tag_info(output):
    info = {}
    for a in output["assessments"]:
        tags = chk.parse_tags(a.get("system_level_rationale"))
        for s in ("C", "M", "Me"):
            t = tags.get(s)
            info["%s:%s" % (a["requirement_id"], s)] = None if not t else {"abstain": t["abstain"], "kv": t["kv"]}
    return info


def report_only(output, packet, criteria, c_output, d_a1, d_a2):
    rows = cells_of(output)
    tags = tag_info(output)
    mand = set(criteria["mandatory_abstain_cells"])
    # I1 evidence support
    basis = {"C": {}, "M": {}, "Me": {}}
    me_cites = {}
    for cell, v in rows.items():
        s = cell.split(":")[1]
        t = tags.get(cell)
        if v is not None and t and not t["abstain"]:
            b = t["kv"].get("basis", "?")
            basis[s][b] = basis[s].get(b, 0) + 1
            if s == "Me":
                me_cites[cell] = [e for e in (t["kv"].get("ev") or "").split(",") if e and e not in ("-", "none")]
    # I2 abstentions
    reasons, by_dim, untagged = {}, {"C": 0, "M": 0, "Me": 0}, []
    for cell, v in rows.items():
        if v is None:
            by_dim[cell.split(":")[1]] += 1
            t = tags.get(cell)
            if t and t["abstain"]:
                reasons[cell] = t["kv"].get("reason")
            else:
                untagged.append(cell)
    reason_counts = {}
    for r in reasons.values():
        reason_counts[r] = reason_counts.get(r, 0) + 1
    # I3 distribution
    by_dim_dist = {s: dist([v for c, v in rows.items() if c.endswith(":" + s)]) for s in ("C", "M", "Me")}
    # I4 cross-case consistency: groups by the rater's declared attributes, C D3-B vs D T4
    cfg_c, cfg_d = chk.load_cfg("C"), candidate_cfg(packet)
    groups = {}
    for case, out, cfg in (("C", c_output, cfg_c), ("D", output, cfg_d)):
        for cell, (dim, attrs, _t) in declared_attrs(out, case, cfg).items():
            rid, short = cell.split(":")
            if dim == "meaningfulness" and attrs.get("link") is None:
                continue
            groups.setdefault((dim, chk.signature(dim, attrs)), []).append((case, rid, out["assessments"][[a["requirement_id"] for a in out["assessments"]].index(rid)]["ratings"][dim]))
    spread_groups = []
    cross = 0
    for (dim, sig), cells in groups.items():
        cases = {c[0] for c in cells}
        sp = chk.spread(cells)
        if len(cases) == 2:
            cross += 1
        if sp > 0:
            spread_groups.append({"dim": SHORT[dim], "cells": [list(c) for c in cells], "spread": sp})
    # I5 differences from existing outputs
    diffs = {}
    for name, old in (("D_a1", d_a1), ("D_a2", d_a2)):
        o = cells_of(old)
        diffs[name] = sorted(c for c in rows if rows[c] != o.get(c))
    detail = []
    for cell in sorted(set(diffs["D_a1"]) | set(diffs["D_a2"]), key=lambda x: (int(x.split(":")[0][2:]), x.split(":")[1])):
        rid, s = cell.split(":")
        t = tags.get(cell)
        ev_ids = [e for e in (t["kv"].get("ev") or "").split(",") if e and e not in ("-", "none")] if t and not t["abstain"] else []
        if s == "Me":
            rule = "v0.3.2 D1-B record table (anchors: E08, E09, E14); tier none or C: no anchor" if cell in mand else "ladder_v031 meaningfulness with a goal_value anchor"
        else:
            rule = "ladder_v031 level of the declared attributes (basis %s)" % (t["kv"].get("basis") if t and not t["abstain"] else "abstain")
        detail.append({"cell": cell, "t4": rows[cell], "d_a1": cells_of(d_a1).get(cell), "d_a2": cells_of(d_a2).get(cell),
                       "evidence_ids": ev_ids, "applicable_rule": rule, "mandatory_abstain": cell in mand})
    # I6 low levels and unsupported assumptions
    low = []
    for cell, v in rows.items():
        if v is not None and v <= 3:
            t = tags.get(cell)
            low.append({"cell": cell, "level": v, "basis": t["kv"].get("basis") if t else None,
                        "evidence_ids": [e for e in (t["kv"].get("ev") or "").split(",") if e and e not in ("-", "none")] if t else [],
                        "from_missing_evidence": cell.endswith(":Me")})
    me_low = [c for c in low if c["cell"].endswith(":Me")]
    anchors = set(criteria["goal_value_records"]["goal_value"])
    nonanchor = {c: [e for e in ids if e not in anchors] for c, ids in me_cites.items() if [e for e in ids if e not in anchors]}
    info_e = [c for c, t in tags.items() if t and not t["abstain"] and c.endswith(":M") and t["kv"].get("e") == "1"
              and t["kv"].get("efunc") in ("instruction", "decision")]
    return {"I1_evidence_support": {"rated_by_basis": basis, "meaningfulness_cited_evidence": me_cites,
                                    "rated": sum(v is not None for v in rows.values()), "cells": len(rows)},
            "I2_abstention": {"abstained": sum(v is None for v in rows.values()), "by_dimension": by_dim, "reason_counts": reason_counts,
                              "reasons": reasons, "abstained_without_abstain_tag": untagged,
                              "mandatory_abstain_cells": len(mand), "abstained_outside_mandatory": sorted(c for c, v in rows.items() if v is None and c not in mand)},
            "I3_distribution": {"T4_D": {"all": dist(rows.values()), "by_dimension": by_dim_dist},
                                "D_a1": dist(cells_of(d_a1).values()), "D_a2": dist(cells_of(d_a2).values()),
                                "C_D3B": dist(cells_of(c_output).values())},
            "I4_cross_case": {"signature_groups": len(groups), "groups_with_both_cases": cross, "groups_with_spread_above_zero": spread_groups},
            "I5_differences": {"vs_D_a1": len(diffs["D_a1"]), "vs_D_a2": len(diffs["D_a2"]), "cells": detail},
            "I6_screens": {"low_levels": low, "meaningfulness_rated_at_or_below_3": me_low,
                           "meaningfulness_cites_non_anchor_evidence": nonanchor, "informational_e_cells": info_e,
                           "quote_screen": quote_screen(output, packet)}}


def run_evaluate(out=print):
    reg_path = os.path.join(T4_DIR, "PREREGISTRATION.json")
    pre_path = os.path.join(T4_DIR, "live_snapshot_pre.json")
    pk_path = os.path.join(T4_DIR, "run1", "task.json")
    if not all(os.path.isfile(p) for p in (reg_path, pre_path, pk_path, CRITERIA)):
        out(json.dumps({"evaluate": "REFUSED", "reason": "registration files are missing"}))
        return 2
    reg, pre, packet, criteria = jl(reg_path), jl(pre_path), jl(pk_path), jl(CRITERIA)
    out_path = packet["output_path"]
    if not os.path.isfile(out_path):
        _write_json(os.path.join(T4_DIR, "EVALUATION.json"), {"verdict": "INCONCLUSIVE", "reason": "the agent produced no output", "counts_as_execution": False})
        out(json.dumps({"evaluate": "INCONCLUSIVE"}))
        return 3
    with open(out_path, "rb") as f:
        raw = f.read()
    try:
        output = json.loads(raw.decode("utf-8"))
    except ValueError:
        _write_json(os.path.join(T4_DIR, "EVALUATION.json"), {"verdict": "FAIL", "reason": "output is not valid JSON", "output_sha256": PD.sha256_bytes(raw)})
        out(json.dumps({"evaluate": "FAIL", "reason": "not valid JSON"}))
        return 1
    snaps_post = live_snapshots(locate_live())
    before = {"%s/%s" % (n, k): h for n, m in pre["runs"].items() for k, h in m.items()}
    after = {"%s/%s" % (n, k): h for n, m in snaps_post.items() for k, h in m.items()}
    actual = registered_values(open(pk_path, "rb").read(), packet, snaps_post)
    checks, fails = hard_checks(output, packet, criteria, before, after, out_path, T4_DIR, actual, reg["items"])
    failed = sorted(k for k, v in checks.items() if not v["pass"])
    c_out = jl(C_OUTPUT)
    zf = R46.d_outputs()
    rep = report_only(output, packet, criteria, c_out, zf["D_a1"], zf["D_a2"])
    verdict = "PASS" if not failed else "FAIL"
    doc = {"evaluated_at": now_iso(), "verdict": verdict, "failed": failed, "hard_checks": checks, "checker_fail_findings": fails,
           "report_only": rep, "context": {"output_sha256": PD.sha256_bytes(raw), "registered_at": reg["registered_at"],
                                           "post_snapshot_sha256": {k: PD.canonical_sha256(v) for k, v in snaps_post.items()},
                                           "pre_snapshot_sha256": {k: PD.canonical_sha256(v) for k, v in pre["runs"].items()}},
           "note": "All SOC values here are experimental candidates, not approved research results."}
    _write_json(os.path.join(T4_DIR, "EVALUATION.json"), doc)
    out(json.dumps({"evaluate": verdict, "failed": failed}, ensure_ascii=False))
    return 0 if verdict == "PASS" else 1


def main(argv=None):
    cmd = (argv or sys.argv[1:] or [""])[0]
    if cmd == "criteria":
        _write_json(CRITERIA, criteria_doc())
        print("criteria written")
        return 0
    if cmd == "prepare":
        return run_prepare()
    if cmd == "evaluate":
        return run_evaluate()
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
