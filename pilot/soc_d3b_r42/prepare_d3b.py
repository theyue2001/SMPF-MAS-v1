"""Preparation, prerequisite verification and evaluation of the ONE isolated D3-B pilot of Case C (round 42, provisional).

STATUS: library plus CLI. No side effects at import; no LLM, no engine import, no network, no subprocess.

  python -B pilot/soc_d3b_r42/prepare_d3b.py verify     # BEFORE the single execution
  python -B pilot/soc_d3b_r42/prepare_d3b.py evaluate   # AFTER the single execution

``verify`` checks the prerequisites P1..P8 (the pre-execution side of AC-1..AC-8) and PRE-1. Only if every one passes does it
write pilot/d3b/ : run1/task.json (the packet copy for the evaluator), live_snapshot_pre.json (C, D and E run snapshots),
PREFLIGHT_REPORT.json and, last, PREREGISTRATION.json. It REFUSES (exit code 2, writes nothing, report on stdout only) when
pilot/d3b already exists and is not empty (the single execution is guarded) or when any check fails.

``evaluate`` reads pilot/d3b/run1/output.json, recomputes the post-run snapshots and hashes, counts the output files, runs the
evaluator and writes pilot/d3b/EVALUATION.json. Exit codes: 0 PASS, 1 FAIL, 3 INCONCLUSIVE (no output), 2 refused.

The only writers are ``_write_json``, ``_write_bytes``, ``write_registration`` and ``write_evaluation``.
"""
import argparse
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
V01 = os.path.join(PILOT, "soc_proto_v0.1")
V02 = os.path.join(PILOT, "soc_proto_v0.2_proposal")
V03 = os.path.join(PILOT, "soc_proto_v0.3_candidate")
V031 = os.path.join(PILOT, "soc_proto_v0.3.1_candidate")
R41 = os.path.join(PILOT, "soc_decision_r41")
FORBIDDEN_PARENTS = (V01, V02, V03, V031, R41, HERE)       # the d3b directory may not live inside any of these
DEFAULT_D3B = os.path.join(PILOT, "d3b")
CRITERIA_PATH = os.path.join(HERE, "d3b_acceptance_criteria_R42_PILOT.json")
NOTES_PATH = os.path.join(V031, "D3B_revision_notes_v0.3.1.txt")
PROTOCOL_PATH = os.path.join(V031, "protocol_v0.3.1_candidate.json")
LIVE = "C:/Users/YueLiao/AppData/Local/Temp/claude/9905ed52388a956f/1fa9be18-0037-4626-89cb-ee67cea3b9e4/scratchpad/live/"
LIVE_PATTERNS = {
    "packet_C": "SYN_C_SLEEP_COMPLETE_V2/B1/*/agent_tasks/soc_evaluator__evaluate_soc__a1__*/task.json",
    "output_C": "SYN_C_SLEEP_COMPLETE_V2/B1/*/agent_tasks/soc_evaluator__evaluate_soc__a1__*/output.json",
    "run_D": "SYN_D_ACTIVITY_COMPLETE_V2/B1/RUN-*",
    "run_E": "SYN_E_SPEAKING_COMPLETE_V3/B1/RUN-*"}
DIMS = ("comprehensibility", "manageability", "meaningfulness")
sys.path.insert(0, HERE)
sys.path.insert(0, V031)
import check_v031 as chk  # noqa: E402
import evaluate_d3b_r42 as ev  # noqa: E402


# ---------------------------------------------------------------------------------------------------------------------
# small helpers (reads only)
def jl(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    with open(path, "rb") as f:
        return sha256_bytes(f.read())


def canonical_sha256(obj):
    """Same canonical form as the engine's sha256_obj (sorted keys, compact separators, UTF-8)."""
    return sha256_bytes(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8"))


def inputs_hash(inputs):
    """The engine's inputs_hash of a task packet (smpf_mas.util.sha256_obj), recomputed here without importing the engine."""
    return canonical_sha256(inputs)


def now_iso():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def _norm(p):
    return os.path.normcase(os.path.abspath(p))


def _inside(child, parent):
    c, p = _norm(child), _norm(parent)
    return c == p or c.startswith(p + os.sep)


def count_outputs(d3b_dir):
    return sum(1 for _, _, files in os.walk(d3b_dir) for f in files if f == "output.json")


def notes_from_file(path):
    """The instruction as revision notes: every non-empty line of the UTF-8 file, in order, without its line end.
    (Lines are split on LF after CRLF is normalised; a line holding only white space is empty.)"""
    with open(path, "rb") as f:
        text = f.read().decode("utf-8")
    return [line for line in text.replace("\r\n", "\n").split("\n") if line.strip()]


def build_packet(live_packet, notes, out_path):
    """A copy of the live task packet for the isolated run: only revision_notes and output_path change."""
    p = copy.deepcopy(live_packet)
    p["revision_notes"] = list(notes)
    p["output_path"] = out_path
    assert p["inputs"] == live_packet["inputs"] and p["inputs_hash"] == live_packet["inputs_hash"]
    return p


def packet_bytes(packet):
    return (json.dumps(packet, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def locate_live(live_root=LIVE):
    packets = sorted(glob.glob(live_root + LIVE_PATTERNS["packet_C"]))
    if len(packets) != 1:
        raise RuntimeError(f"expected exactly one Case C attempt-1 SOC packet, found {len(packets)}")
    packet = os.path.abspath(packets[0])
    runs = {"C": os.path.dirname(os.path.dirname(os.path.dirname(packet)))}
    for name in ("D", "E"):
        found = sorted(glob.glob(live_root + LIVE_PATTERNS[f"run_{name}"]))
        if len(found) != 1:
            raise RuntimeError(f"expected exactly one live run directory for Case {name}, found {len(found)}")
        runs[name] = os.path.abspath(found[0])
    outputs = sorted(glob.glob(live_root + LIVE_PATTERNS["output_C"]))
    return {"packet": packet, "legacy_output": os.path.abspath(outputs[0]) if outputs else None, "runs": runs}


def live_snapshot(run_dirs):
    return {name: ev.snapshot(path) for name, path in run_dirs.items()}


def combined(snaps):
    return {f"{name}/{rel}": h for name, m in snaps.items() for rel, h in m.items()}


def file_hashes(paths):
    return {name: (sha256_file(p) if os.path.isfile(p) else None) for name, p in paths.items()}


def item_values(items, ctx):
    """{item name: value} for the pre-registration items. ctx: root, d3b_dir, criteria_path, inputs_hash, snapshots,
    packet_bytes (registration time: the bytes about to be written), overrides {item name: file path} (tests only)."""
    out = {}
    for it in items:
        name, kind = it["item"], it["kind"]
        if kind == "inputs_hash":
            out[name] = ctx.get("inputs_hash")
        elif kind == "file":
            p = (ctx.get("overrides") or {}).get(name) or os.path.join(ctx.get("root", ROOT), it["path"])
            out[name] = sha256_file(p) if os.path.isfile(p) else None
        elif kind == "d3b_file":
            if ctx.get("packet_bytes") is not None and it["path"] == "run1/task.json":
                out[name] = sha256_bytes(ctx["packet_bytes"])
            else:
                p = os.path.join(ctx["d3b_dir"], it["path"])
                out[name] = sha256_file(p) if os.path.isfile(p) else None
        elif kind == "criteria_file":
            p = ctx["criteria_path"]
            out[name] = sha256_file(p) if os.path.isfile(p) else None
        elif kind == "snapshot":
            snap = (ctx.get("snapshots") or {}).get(it["run"])
            out[name] = canonical_sha256(snap) if snap else None
        else:
            out[name] = None
    return out


# ---------------------------------------------------------------------------------------------------------------------
# synthetic self-test output (what a rater following the v0.3.1 ladder exactly on the analyst coding would return)
ABSTAIN_REASON = {"hypothesis_only": "hypothesis_only", "absence_not_documented": "absence_not_documented",
                  "no_goal_evidence_or_object_mismatch": "no_goal_value", "partial_link_needs_resolution": "needs_resolution",
                  "conflict_needs_resolution": "unresolved_conflict", "context_only_needs_adjudication": "needs_adjudication"}


def _tag_c(a, lv, ids):
    basis = "N" if lv == 2 else ("U" if lv == 6 else "T")
    t = (f"[SOC-C basis={basis} ev={','.join(ids)} main={''.join(a['main']) or '-'} central={int(bool(a['central']))} "
         f"verified={int(bool(a['verified']))} open={int(bool(a['open_dep']))} e={int(bool(a['e']))} hyp={int(bool(a['hyp_only']))}")
    return t + (" checked=abcfe]" if basis == "N" else "]")


def _tag_m(a, lv, ids):
    basis = "N" if lv == 2 else ("U" if lv == 6 else "T")
    t = (f"[SOC-M basis={basis} ev={','.join(ids)} types={''.join(a['types']) or '-'} narrow={int(bool(a['narrow']))} "
         f"verified={int(bool(a['verified']))} open={int(bool(a['open_dep']))} e={int(bool(a['e']))} "
         f"efunc={'access' if a['e'] else 'none'} auto={int(bool(a['auto_d']))} hyp={int(bool(a['hyp_only']))}")
    return t + (" checked=abcdeA]" if basis == "N" else "]")


def ideal_output(packet, case="C"):
    """Synthetic: the output of a rater who follows the v0.3.1 ladder exactly on the analyst coding. Used only for the in-memory
    self-tests of P2 and P6 and by the tests. It is not a rating and is never written anywhere."""
    coding, cfg, adjs = chk.load_coding(case), chk.load_cfg(case), chk.load_adjudications()
    asm = []
    for dr in packet["inputs"]["approved_requirements"]:
        rid = dr["requirement_id"]
        ratings, segs = {}, []
        for dim in DIMS:
            a = chk.attrs_from_coding(coding, cfg, rid, dim, adjs, case)
            lv, why = chk.ladder.level(dim, a)
            s = chk.SHORT[dim]
            if lv is None:
                ratings[dim] = None
                segs.append(f"{s}: EVIDENCE: none. APPRAISAL: synthetic self-test, the ladder requires abstention ({why}). "
                            f"[SOC-{s} abstain reason={ABSTAIN_REASON.get(why, 'other')}]")
                continue
            ratings[dim] = lv
            ids = a.get("u_ids") or dr["evidence_ids"][:1]
            if dim == "comprehensibility":
                tag = _tag_c(a, lv, ids)
            elif dim == "manageability":
                tag = _tag_m(a, lv, ids)
            else:
                goal = cfg["drs"][rid]["own_goal_evidence"] or cfg["drs"][rid]["goal_evidence_own_or_linked"]
                ids = goal
                tag = (f"[SOC-Me basis=U ev={','.join(goal)} tier={a['tier']} link={a['link']} verified={int(bool(a['verified']))} "
                       f"open={int(bool(a['open_dep']))} adj=none]")
            segs.append(f"{s}: EVIDENCE: {','.join(ids) or 'none'}. APPRAISAL: synthetic self-test at the ladder level. {tag}")
        asm.append({"case_id": packet["case_id"], "requirement_id": rid, "evidence_ids": list(dr["evidence_ids"]), "ratings": ratings,
                    "status": "abstain" if any(v is None for v in ratings.values()) else "proposed",
                    "system_level_rationale": " ".join(segs)})
    return {"case_id": packet["case_id"], "uncertainties": [], "conflicts": [], "status": "needs_review", "assessments": asm}


# ---------------------------------------------------------------------------------------------------------------------
def _syntax_lines(notes):
    return {s: next((n for n in notes if n.startswith(f"[SOC-{s} ")), None) for s in ("C", "M", "Me")}


def _has_key(line, key):
    return bool(re.search(r"(?<![A-Za-z])" + re.escape(key) + "=", line or ""))


def verify_prerequisites(criteria, live_packet, packet_copy, notes, d3b_dir, run_dirs, snapshots, registered, cfg=None, adjs=None):
    """{'P1'..'P8', 'PRE-1': {pass, detail}}: the pre-execution side of AC-1..AC-8 and the packet-copy preflight. Reads
    configuration files through check_v031 and the C run_owner.json; writes nothing."""
    cfg = cfg or chk.load_cfg("C")
    adjs = chk.load_adjudications() if adjs is None else adjs
    reqs = live_packet["inputs"]["approved_requirements"]
    ids = [r["requirement_id"] for r in reqs]
    text = "\n".join(notes)
    res = {}

    # P1 isolation set-up (AC-1)
    out = packet_copy.get("output_path") or ""
    owner = {}
    try:
        o = jl(os.path.join(run_dirs["C"], "run_owner.json"))
        owner = {"owner_label": o.get("owner_label"), "owner_session_id": o.get("owner_session_id")}
    except (OSError, ValueError, KeyError):
        owner = None
    d = {"d3b_dir_inside_run_dirs": sorted(n for n, p in run_dirs.items() if _inside(d3b_dir, p)),
         "d3b_dir_inside_forbidden_dirs": sorted(os.path.basename(p) for p in FORBIDDEN_PARENTS if _inside(d3b_dir, p)),
         "empty_snapshots": sorted(n for n, s in snapshots.items() if not s),
         "run_owner_C": owner,
         "output_path": out, "output_path_is_run1_output": bool(out) and _inside(out, os.path.join(d3b_dir, "run1")) and os.path.basename(out) == "output.json"}
    res["P1"] = ev._res(not d["d3b_dir_inside_run_dirs"] and not d["d3b_dir_inside_forbidden_dirs"] and not d["empty_snapshots"]
                        and owner is not None and bool(owner.get("owner_session_id")) and d["output_path_is_run1_output"], d)

    # P2 output schema and integrity machinery (AC-2)
    schema = live_packet.get("output_schema") or {}
    ideal = ideal_output(live_packet)
    mutated = copy.deepcopy(ideal)
    mutated["assessments"].pop()
    d = {"schema_has_properties_and_required": bool(schema.get("properties")) and bool(schema.get("required")),
         "dr_ids": ids, "dr_count_is_13": len(ids) == 13,
         "integrity_accepts_ideal": ev.integrity(ideal, live_packet)["pass"],
         "integrity_rejects_a_missing_dr": not ev.integrity(mutated, live_packet)["pass"]}
    res["P2"] = ev._res(d["schema_has_properties_and_required"] and d["dr_count_is_13"] and d["integrity_accepts_ideal"]
                        and d["integrity_rejects_a_missing_dr"], d)

    # P3 evidence traceability machinery (AC-3)
    packet_ev = {e["evidence_id"] for e in live_packet["inputs"]["evidence"]}
    d = {"packet_only": sorted(packet_ev - set(cfg["evidence"])), "config_only": sorted(set(cfg["evidence"]) - packet_ev),
         "drs_without_allowed_goal_evidence_entry": [r for r in ids if "allowed_goal_evidence" not in cfg["drs"].get(r, {})]}
    res["P3"] = ev._res(not d["packet_only"] and not d["config_only"] and not d["drs_without_allowed_goal_evidence_entry"], d)

    # P4 forbidden inputs absent (AC-4)
    d = {"approved_soc_weights_readonly": live_packet["inputs"].get("approved_soc_weights_readonly"),
         "drs_with_qfd_raw": [r["requirement_id"] for r in reqs if r.get("qfd_raw") is not None],
         "weight_assignment_patterns_in_notes": [p.pattern for p in ev.WEIGHT_ASSIGNMENT if p.search(text)],
         "notes_state_levels_1_and_7_reserved": "Levels 1 and 7 are reserved" in text}
    res["P4"] = ev._res(d["approved_soc_weights_readonly"] is None and not d["drs_with_qfd_raw"]
                        and not d["weight_assignment_patterns_in_notes"] and d["notes_state_levels_1_and_7_reserved"], d)

    # P5 mandatory-abstain list (AC-5)
    no_goal = {f"{r}:Me" for r in ids if not cfg["drs"][r].get("allowed_goal_evidence")}
    rec = adjs.get(("C", "DR09", "Me"))
    unresolved = bool(rec) and rec.get("status") == "unresolved" and chk.ruling(adjs, "C", "DR09") is None
    expected = sorted(no_goal | ({"DR09:Me"} if unresolved else set()))
    d = {"recomputed": expected, "criteria": sorted(criteria["mandatory_abstain_cells"]), "dr09_unresolved": unresolved,
         "cells_without_goal_value_evidence": sorted(no_goal)}
    res["P5"] = ev._res(unresolved and expected == d["criteria"], d)

    # P6 declared-criteria machinery (AC-6)
    syntax = _syntax_lines(notes)
    missing = {s: sorted(k for k in chk.REQUIRED_KEYS[s] if not _has_key(syntax[s], k)) if syntax[s] else "no syntax line"
               for s in ("C", "M", "Me")}
    ideal_fails = [f for f in chk.check_output(ideal, "C") if f["level"] == "fail"]
    d = {"missing_tag_fields_in_the_instruction": missing, "instruction_names_efunc": _has_key(syntax["M"], "efunc"),
         "ideal_output_checker_fails": ideal_fails}
    res["P6"] = ev._res(all(v == [] for v in missing.values()) and d["instruction_names_efunc"] and not ideal_fails, d)

    # P7 no automatic approval (AC-7)
    instructs = re.search(r"(?i)\b(?:set|mark|use|assign|give)\b[^.\n]{0,60}\bapproved\b", text)
    status_enum = (schema.get("properties") or {}).get("status", {}).get("enum", [])
    d = {"notes_limit_statuses_to_proposed_needs_review_abstain": "Item statuses: proposed, needs_review or abstain only." in text,
         "notes_instruct_approved": instructs.group(0) if instructs else None,
         "packet_instructions_forbid_approved": "Never set any item status to `approved`" in (live_packet.get("instructions") or ""),
         "top_level_status_enum": status_enum}
    res["P7"] = ev._res(d["notes_limit_statuses_to_proposed_needs_review_abstain"] and not instructs
                        and d["packet_instructions_forbid_approved"] and "approved" not in status_enum, d)

    # P8 single execution and pre-registration (AC-8)
    names = [i["item"] for i in criteria["preregistration"]["items"]]
    d = {"output_files_in_d3b_dir": count_outputs(d3b_dir) if os.path.isdir(d3b_dir) else 0,
         "executions_authorized": criteria["status"].get("executions_authorized"),
         "d3b_authorized": criteria["status"].get("d3b_authorized"),
         "registered_items_without_a_value": [n for n in names if not (registered or {}).get(n)]}
    res["P8"] = ev._res(d["output_files_in_d3b_dir"] == 0 and d["executions_authorized"] == 1 and d["d3b_authorized"] is True
                        and not d["registered_items_without_a_value"], d)

    # PRE-1 packet-copy output path and inputs
    prefix = next(i for i in criteria["preregistration"]["items"] if i["kind"] == "inputs_hash")["expected"][:8]
    pf = ev.preflight(packet_copy, prefix, d3b_dir, run_dirs["C"])
    recomputed = inputs_hash(packet_copy["inputs"]) == packet_copy.get("inputs_hash")
    res["PRE-1"] = ev._res(pf["pass"] and recomputed, {"preflight": pf["detail"], "inputs_hash_recomputed_matches": recomputed})
    return res


def all_pass(report):
    return all(v["pass"] for v in report.values())


# ---------------------------------------------------------------------------------------------------------------------
# writers
def _write_bytes(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def _write_json(path, obj):
    _write_bytes(path, (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def write_registration(d3b_dir, packet_data, snapshots, run_dirs, registered, report, decisions, out_path, registered_at):
    """PREREGISTRATION.json is written last: its presence means the registration is complete."""
    _write_bytes(os.path.join(d3b_dir, "run1", "task.json"), packet_data)
    _write_json(os.path.join(d3b_dir, "live_snapshot_pre.json"), {"taken_at": registered_at, "run_dirs": run_dirs, "runs": snapshots})
    _write_json(os.path.join(d3b_dir, "PREFLIGHT_REPORT.json"), {"generated_at": registered_at, "all_pass": all_pass(report), "checks": report})
    _write_json(os.path.join(d3b_dir, "PREREGISTRATION.json"), {
        "schema": "smpf-d3b-preregistration/1", "registered_at": registered_at,
        "protocol": "SOC-PROTO v0.3.1-candidate (provisional; pilot calibration only)",
        "executions_authorized": 1, "decisions_round42": decisions, "packet_copy": os.path.join(d3b_dir, "run1", "task.json"),
        "output_path": out_path, "items": registered,
        "note": "Written before the single execution. PREFLIGHT_REPORT.json is not among the hashed items."})


def write_evaluation(d3b_dir, doc):
    _write_json(os.path.join(d3b_dir, "EVALUATION.json"), doc)


# ---------------------------------------------------------------------------------------------------------------------
def run_verify(d3b_dir=None, criteria_path=None, notes_path=None, live=None, overrides=None, out=print):
    """Exit code 0: registered and ready for the single execution. 2: refused (nothing written)."""
    d3b_dir = os.path.abspath(d3b_dir or DEFAULT_D3B)
    criteria_path = criteria_path or CRITERIA_PATH

    def refuse(reason, **extra):
        out(json.dumps({"verify": "REFUSED", "reason": reason, "d3b_dir": d3b_dir, **extra}, ensure_ascii=False, indent=2))
        return 2
    if os.path.exists(d3b_dir) and os.listdir(d3b_dir):
        return refuse("the d3b directory already exists and is not empty (the single execution is guarded)")
    if not os.path.isfile(criteria_path):
        return refuse("criteria file missing: run build_criteria_r42.py", criteria=criteria_path)
    criteria = jl(criteria_path)
    notes = notes_from_file(notes_path or NOTES_PATH)
    live = live or locate_live()
    live_packet = jl(live["packet"])
    out_path = os.path.abspath(os.path.join(d3b_dir, "run1", "output.json"))
    packet_copy = build_packet(live_packet, notes, out_path)
    pdata = packet_bytes(packet_copy)
    snaps = live_snapshot(live["runs"])
    ctx = {"root": ROOT, "d3b_dir": d3b_dir, "criteria_path": criteria_path, "inputs_hash": inputs_hash(packet_copy["inputs"]),
           "snapshots": snaps, "packet_bytes": pdata, "overrides": overrides}
    registered = item_values(criteria["preregistration"]["items"], ctx)
    report = verify_prerequisites(criteria, live_packet, packet_copy, notes, d3b_dir, live["runs"], snaps, registered)
    if not all_pass(report):
        return refuse("a prerequisite failed", checks=report)
    at = now_iso()
    decisions = jl(PROTOCOL_PATH)["researcher_decisions_round42"]
    write_registration(d3b_dir, pdata, snaps, live["runs"], registered, report, decisions, out_path, at)
    on_disk = sha256_file(os.path.join(d3b_dir, "run1", "task.json"))
    out(json.dumps({"verify": "OK", "registered_at": at, "d3b_dir": d3b_dir, "packet_copy": os.path.join(d3b_dir, "run1", "task.json"),
                    "output_path": out_path, "packet_copy_hash_matches_registration": on_disk == registered[
                        next(i["item"] for i in criteria["preregistration"]["items"] if i["kind"] == "d3b_file")],
                    "checks": {k: v["pass"] for k, v in report.items()}}, ensure_ascii=False, indent=2))
    return 0


def run_evaluate(d3b_dir=None, criteria_path=None, live=None, overrides=None, out=print):
    """Exit code 0 PASS, 1 FAIL, 3 INCONCLUSIVE (no output), 2 refused (registration files missing)."""
    d3b_dir = os.path.abspath(d3b_dir or DEFAULT_D3B)
    criteria_path = criteria_path or CRITERIA_PATH
    reg_path = os.path.join(d3b_dir, "PREREGISTRATION.json")
    pre_path = os.path.join(d3b_dir, "live_snapshot_pre.json")
    pk_path = os.path.join(d3b_dir, "run1", "task.json")
    if not all(os.path.isfile(p) for p in (reg_path, pre_path, pk_path, criteria_path)):
        out(json.dumps({"evaluate": "REFUSED", "reason": "PREREGISTRATION.json, live_snapshot_pre.json, run1/task.json or the criteria file is missing"},
                       ensure_ascii=False))
        return 2
    reg, pre, packet, criteria = jl(reg_path), jl(pre_path), jl(pk_path), jl(criteria_path)
    live = live or locate_live()
    out_path = packet["output_path"]
    at = now_iso()
    snaps_post = live_snapshot(live["runs"])
    ctx = {"root": ROOT, "d3b_dir": d3b_dir, "criteria_path": criteria_path, "inputs_hash": inputs_hash(packet["inputs"]),
           "snapshots": snaps_post, "packet_bytes": None, "overrides": overrides}
    actual = item_values(criteria["preregistration"]["items"], ctx)
    n_out = count_outputs(d3b_dir)
    output, raw = None, None
    if os.path.isfile(out_path):
        with open(out_path, "rb") as f:
            raw = f.read()
        try:
            output = json.loads(raw.decode("utf-8"))
        except ValueError:
            output = "<not valid JSON>"
    legacy = jl(live["legacy_output"]) if live.get("legacy_output") and os.path.isfile(live["legacy_output"]) else None
    result = ev.evaluate(output, packet, criteria, case="C", live_before=combined(pre["runs"]), live_after=combined(snaps_post),
                         out_path=out_path, d3b_dir=d3b_dir, live_dir=live["runs"]["C"], prereg_actual=actual,
                         outputs_in_d3b_dir=n_out, legacy=legacy, prereg_registered=reg["items"])
    doc = {"evaluated_at": at, "verdict": result["verdict"], "failed": result["failed"], "informative": result["informative"],
           "result": result,
           "context": {"output_path": out_path, "output_sha256": sha256_bytes(raw) if raw is not None else None, "output_files_found": n_out,
                       "registered_at": reg["registered_at"], "criteria_path": criteria_path,
                       "pre_snapshot_sha256": {k: canonical_sha256(v) for k, v in pre["runs"].items()},
                       "post_snapshot_sha256": {k: canonical_sha256(v) for k, v in snaps_post.items()}}}
    write_evaluation(d3b_dir, doc)
    out(json.dumps({"evaluate": result["verdict"], "failed": result["failed"], "informative": result["informative"],
                    "evaluation": os.path.join(d3b_dir, "EVALUATION.json")}, ensure_ascii=False, indent=2))
    return {"PASS": 0, "FAIL": 1}.get(result["verdict"], 3)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("command", choices=["verify", "evaluate"])
    args = ap.parse_args(argv)
    return run_verify() if args.command == "verify" else run_evaluate()


if __name__ == "__main__":
    sys.exit(main())
