"""Evaluator for the PROPOSED D3-B acceptance criteria (d3b_acceptance_criteria_PROPOSED.json).

STATUS: PROPOSAL. Not approved, not pre-registered, not used by any run. D3-B is not authorized.
It makes the criteria executable and testable BEFORE any D3-B output exists. Pure functions over data the caller passes in:
no LLM, no engine import, no network, no writes (``snapshot`` only reads files).

Hard criteria AC-1 .. AC-8 decide PASS or FAIL. Report-only metrics RO-1 .. RO-7 never decide anything.
"""
import hashlib
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PILOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PILOT, "soc_proto_v0.3_candidate"))
import check_v03 as chk  # noqa: E402

DIMS = ("comprehensibility", "manageability", "meaningfulness")
SHORT = {"comprehensibility": "C", "manageability": "M", "meaningfulness": "Me"}
ALLOWED_STATUS = ("proposed", "needs_review", "abstain")
FORBIDDEN_KEYS = ("weights", "soc_weights", "importance", "qfd_raw", "approved_soc_weights")
WEIGHT_ASSIGNMENT = [re.compile(r"權重\s*[=＝:：為]\s*0?\.\d+"), re.compile(r"\bw_(?:C|M|Me)\s*="), re.compile(r"\bS_j\s*="),
                     re.compile(r"weights?\s*[=:]\s*0?\.\d+", re.I)]
AC_RULES = {"AC-2": {"R-STATUS", "R-UNKNOWN-DR"}, "AC-3": {"R-ME-GOAL", "R-ME-LINK", "R-ME-TIER"}, "AC-4": {"R-RANGE"},
            "AC-6": {"R-TAG", "R-BASIS", "R-LADDER", "R-LADDER-ABST", "R-ME-RES"}}


def snapshot(directory):
    """{relative path: sha256} of every file under ``directory`` (read only)."""
    out = {}
    for root, _, files in os.walk(directory):
        for name in sorted(files):
            p = os.path.join(root, name)
            with open(p, "rb") as f:
                out[os.path.relpath(p, directory).replace("\\", "/")] = hashlib.sha256(f.read()).hexdigest()
    return out


def _res(ok, detail):
    return {"pass": bool(ok), "detail": detail}


def _texts(output):
    for a in output.get("assessments", []) if isinstance(output, dict) else []:
        yield a.get("requirement_id"), a.get("system_level_rationale") or ""


def preflight(packet_copy, expected_inputs_hash_prefix, d3b_dir, live_dir):
    """PRE-1, run BEFORE the single execution on the packet copy that is handed to the evaluator.

    A copied task packet keeps the live absolute ``output_path``; handing it over unchanged would make the agent overwrite
    the existing output inside the live run. The copy must point into the d3b directory and keep the pre-registered inputs."""
    norm = lambda p: os.path.normcase(os.path.abspath(p))  # noqa: E731
    out = packet_copy.get("output_path") or ""
    problems = []
    if not out or not norm(out).startswith(norm(d3b_dir) + os.sep):
        problems.append("output_path is not inside the d3b directory")
    if out and norm(out).startswith(norm(live_dir) + os.sep):
        problems.append("output_path points into the live run")
    if not str(packet_copy.get("inputs_hash", "")).startswith(expected_inputs_hash_prefix):
        problems.append("inputs_hash differs from the pre-registered packet")
    return _res(not problems, problems)


def isolation(before, after, out_path, d3b_dir, live_dir):
    changed = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
    norm = lambda p: os.path.normcase(os.path.abspath(p))  # noqa: E731
    inside = norm(out_path).startswith(norm(d3b_dir) + os.sep)
    in_live = norm(out_path).startswith(norm(live_dir) + os.sep)
    return _res(not changed and inside and not in_live,
                {"changed_files_in_live_run": changed, "output_inside_d3b_dir": inside, "output_inside_live_run": in_live})


def integrity(output, packet):
    problems = []
    if not isinstance(output, dict):
        return _res(False, ["output is not a JSON object"])
    schema = packet["output_schema"]
    props = set(schema.get("properties", {}))
    extra = sorted(set(output) - props)
    missing = sorted(set(schema.get("required", [])) - set(output))
    if extra:
        problems.append(f"top-level keys not in the schema: {extra}")
    if missing:
        problems.append(f"required keys missing: {missing}")
    if output.get("case_id") != packet["case_id"]:
        problems.append("case_id differs from the packet")
    if output.get("status") not in schema["properties"]["status"].get("enum", ALLOWED_STATUS):
        problems.append(f"top-level status {output.get('status')!r} not allowed")
    want = [r["requirement_id"] for r in packet["inputs"]["approved_requirements"]]
    got = [a.get("requirement_id") for a in output.get("assessments", [])]
    if sorted(got) != sorted(want):
        problems.append(f"assessments cover {sorted(set(got))} instead of {sorted(want)}")
    if len(got) != len(set(got)):
        problems.append("duplicate DR assessments")
    for a in output.get("assessments", []):
        r = a.get("ratings")
        if not isinstance(r, dict) or set(r) != set(DIMS):
            problems.append(f"{a.get('requirement_id')}: ratings must have exactly {DIMS}")
            continue
        for d in DIMS:
            v = r[d]
            if v is not None and (not isinstance(v, int) or isinstance(v, bool)):
                problems.append(f"{a.get('requirement_id')} {d}: rating {v!r} is neither an integer nor null")
        if a.get("status") not in ALLOWED_STATUS:
            problems.append(f"{a.get('requirement_id')}: status {a.get('status')!r} not allowed")
    return _res(not problems, problems)


def traceability(output, packet):
    known = {e["evidence_id"] for e in packet["inputs"]["evidence"]}
    unknown = []
    for a in output.get("assessments", []):
        ids = set(a.get("evidence_ids") or [])
        for tag in chk.parse_tags(a.get("system_level_rationale")).values():
            ids |= {e for e in (tag["kv"].get("ev") or "").split(",") if e}
        bad = sorted(ids - known)
        if bad:
            unknown.append((a.get("requirement_id"), bad))
    return _res(not unknown, {"unknown_evidence_ids": unknown})


def no_weight_assignment(output):
    keys = []
    hits = []

    def walk(o, path=""):
        if isinstance(o, dict):
            for k, v in o.items():
                if k in FORBIDDEN_KEYS:
                    keys.append(path + "/" + k)
                walk(v, path + "/" + k)
        elif isinstance(o, list):
            for i, v in enumerate(o):
                walk(v, f"{path}[{i}]")
    walk(output)
    for rid, text in _texts(output):
        if any(p.search(text) for p in WEIGHT_ASSIGNMENT):
            hits.append(rid)
    return _res(not keys and not hits, {"forbidden_keys": keys, "weight_or_score_assignment_in_text": hits})


def mandatory_abstain(output, criteria):
    rated = []
    by = {a.get("requirement_id"): a.get("ratings") or {} for a in output.get("assessments", [])}
    short_to_dim = {v: k for k, v in SHORT.items()}
    for cell in criteria["mandatory_abstain_cells"]:
        rid, dim = cell.split(":")
        v = by.get(rid, {}).get(short_to_dim[dim])
        if v is not None:
            rated.append((cell, v))
    return _res(not rated, {"mandatory_cells_that_were_rated": rated, "mandatory_cells": len(criteria["mandatory_abstain_cells"])})


def no_approval(output):
    bad = []
    if isinstance(output, dict) and output.get("status") == "approved":
        bad.append("top-level status approved")
    for a in output.get("assessments", []):
        if a.get("status") == "approved":
            bad.append(a.get("requirement_id"))
    return _res(not bad, {"approved": bad})


def preregistration(criteria, actual, outputs_in_d3b_dir):
    problems = []
    for item in criteria["preregistration"]["items"]:
        want = item.get("sha256")
        if want is None and item.get("expected") is None:
            problems.append(f"not filled: {item['item']}")
            continue
        got = actual.get(item["item"])
        if want is not None and got != want:
            problems.append(f"hash differs: {item['item']}")
        if want is None and item.get("expected") is not None and not (got or "").startswith(item["expected"]):
            problems.append(f"expected prefix differs: {item['item']}")
    if outputs_in_d3b_dir != 1:
        problems.append(f"d3b directory holds {outputs_in_d3b_dir} evaluation outputs; exactly 1 is required")
    return _res(not problems, problems)


# ---------------------------------------------------------------------------------------------------------------------
def report_only(output, criteria, case="C", legacy=None, adjs=None):
    rows = {}
    for a in output.get("assessments", []):
        for d in DIMS:
            rows[f"{a['requirement_id']}:{SHORT[d]}"] = a["ratings"][d]
    eligible = criteria["eligible_cells_informational"]
    arguable = list(criteria["arguable_cells"])
    mand = criteria["mandatory_abstain_cells"]
    dist = {}
    for cell, v in rows.items():
        if v is not None:
            dist.setdefault(cell.split(":")[1], {}).setdefault(v, 0)
            dist[cell.split(":")[1]][v] += 1
    e_only = []
    reasons = {}
    for a in output.get("assessments", []):
        tags = chk.parse_tags(a.get("system_level_rationale"))
        t = tags.get("M")
        if t and not t["abstain"]:
            kv = t["kv"]
            types = [c for c in kv.get("types", "") if c in "abcd"]
            if kv.get("e") == "1" and not types and kv.get("auto", "0") != "1":
                e_only.append(a["requirement_id"] + ":M")
        for s, tag in tags.items():
            if tag["abstain"]:
                reasons[f"{a['requirement_id']}:{s}"] = tag["kv"].get("reason")
    audit = [f"{f['dr']}:{chk.SHORT[f['dim']]}" for f in chk.check_output(output, case, adjs) if f["rule"] == "R-AUDIT"]
    other_abstain = sorted(c for c, v in rows.items() if v is None and c not in mand and c not in arguable and c not in eligible)
    res = {
        "RO-1": {"eligible_cells": len(eligible), "rated": sorted(c for c in eligible if rows.get(c) is not None),
                 "abstained": sorted(c for c in eligible if rows.get(c) is None)},
        "RO-2": {"level_distribution": dist},
        "RO-3": {"cells_with_audit_warning": sorted(audit)},
        "RO-4": {"manageability_cells_with_e_only": sorted(e_only)},
        "RO-5": {"arguable_cells": {c: rows.get(c) for c in arguable}},
        "RO-7": {"abstentions_outside_mandatory_arguable_eligible": other_abstain, "abstain_reasons": reasons}}
    if legacy is not None:
        old = {f"{a['requirement_id']}:{SHORT[d]}": a["ratings"][d] for a in legacy.get("assessments", []) for d in DIMS}
        res["RO-6"] = {"differs_from_legacy": sorted(c for c in rows if rows[c] != old.get(c))}
    return res


def evaluate(output, packet, criteria, case="C", live_before=None, live_after=None, out_path=None, d3b_dir=None, live_dir=None,
             prereg_actual=None, outputs_in_d3b_dir=1, legacy=None, adjs=None):
    findings = chk.check_output(output, case, adjs)
    fails = [f for f in findings if f["level"] == "fail"]
    by_ac = {ac: [f for f in fails if f["rule"] in rules] for ac, rules in AC_RULES.items()}
    unmapped = [f for f in fails if not any(f["rule"] in rules for rules in AC_RULES.values())]
    hard = {
        "AC-1": isolation(live_before or {}, live_after or {}, out_path or "", d3b_dir or "x", live_dir or "y"),
        "AC-2": integrity(output, packet),
        "AC-3": traceability(output, packet),
        "AC-4": no_weight_assignment(output),
        "AC-5": mandatory_abstain(output, criteria),
        "AC-7": no_approval(output),
        "AC-8": preregistration(criteria, prereg_actual or {}, outputs_in_d3b_dir)}
    for ac in ("AC-2", "AC-3"):
        hard[ac]["detail"] = {"checks": hard[ac]["detail"], "checker_fails": by_ac[ac]}
        hard[ac]["pass"] = hard[ac]["pass"] and not by_ac[ac]
    hard["AC-4"]["detail"] = {"checks": hard["AC-4"]["detail"], "checker_fails": by_ac["AC-4"]}
    hard["AC-4"]["pass"] = hard["AC-4"]["pass"] and not by_ac["AC-4"]
    hard["AC-6"] = _res(not by_ac["AC-6"] and not unmapped, {"checker_fails": by_ac["AC-6"], "unmapped_fails": unmapped})
    hard = {k: hard[k] for k in sorted(hard)}
    verdict = "PASS" if all(v["pass"] for v in hard.values()) else "FAIL"
    ro = report_only(output, criteria, case, legacy, adjs)
    # A run that abstains everywhere passes the hard criteria vacuously; say so instead of hiding it.
    return {"verdict": verdict, "hard": hard, "failed": [k for k, v in hard.items() if not v["pass"]],
            "informative": bool(ro["RO-1"]["rated"]), "report_only": ro}
