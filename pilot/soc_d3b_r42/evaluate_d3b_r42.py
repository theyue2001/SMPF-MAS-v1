"""Evaluator for the ONE isolated D3-B pilot of Case C (researcher round 42, provisional decisions).

STATUS: the criteria in d3b_acceptance_criteria_R42_PILOT.json are adopted for this single pilot. Passing is not a
validation, not a freeze and not an approval of any score. Pure functions over data the caller passes in: no LLM, no engine
import, no network, no writes; the only file reads are in ``snapshot``.

Hard criteria AC-1 .. AC-8 decide PASS or FAIL. Report-only metrics RO-1 .. RO-10 never decide anything. A run that
produced no output at all is INCONCLUSIVE (``verdict_when_no_output``) and does not count as an execution.

Changes from pilot/soc_decision_r41/evaluate_d3b.py (the proposal-stage evaluator). The functions snapshot, _res, _texts,
preflight, isolation, integrity, no_weight_assignment, mandatory_abstain and no_approval are verbatim copies (the tests compare
their syntax trees). Everything else below is changed or new:
  1. check_v031 (the v0.3.1 candidate checker: R2-B function test, R3.3 audit only) replaces check_v03.
  2. AC_RULES: AC-6 also covers R-EFUNC (a resource e=1 must name its function: access, instruction or decision).
  3. preregistration(): the registered values (pilot/d3b/PREREGISTRATION.json, passed in as ``registered``) are compared with
     the values recomputed at execution time (``actual``); exactly one evaluation output must exist.
  4. report_only(): RO-1 adds cell counts; RO-4 adds the function (efunc) and the cited clause; new RO-8 (R3.3 checklist
     audit), RO-9 (R2-B warnings) and RO-10 (EVIDENCE: / APPRAISAL: labels); tolerant of a malformed output.
  5. evaluate(): new keyword prereg_registered; a malformed output FAILs AC-2 instead of raising; evaluate(None, ...) is
     INCONCLUSIVE (unless a live run changed: then FAIL on AC-1, the stop condition); helpers labelled_segments and
     verdict_when_no_output.
  6. traceability(): reads the evidence IDs of a tag with check_v031._ids, so that ev=- and ev=none (empty by the checker's
     format tolerance) are not reported as unknown Evidence IDs. Otherwise unchanged.
"""
import hashlib
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PILOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PILOT, "soc_proto_v0.3.1_candidate"))
import check_v031 as chk  # noqa: E402

DIMS = ("comprehensibility", "manageability", "meaningfulness")
SHORT = {"comprehensibility": "C", "manageability": "M", "meaningfulness": "Me"}
ALLOWED_STATUS = ("proposed", "needs_review", "abstain")
FORBIDDEN_KEYS = ("weights", "soc_weights", "importance", "qfd_raw", "approved_soc_weights")
WEIGHT_ASSIGNMENT = [re.compile(r"權重\s*[=＝:：為]\s*0?\.\d+"), re.compile(r"\bw_(?:C|M|Me)\s*="), re.compile(r"\bS_j\s*="),
                     re.compile(r"weights?\s*[=:]\s*0?\.\d+", re.I)]
AC_RULES = {"AC-2": {"R-STATUS", "R-UNKNOWN-DR"}, "AC-3": {"R-ME-GOAL", "R-ME-LINK", "R-ME-TIER"}, "AC-4": {"R-RANGE"},
            "AC-6": {"R-TAG", "R-BASIS", "R-LADDER", "R-LADDER-ABST", "R-ME-RES", "R-EFUNC"}}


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
            ids |= set(chk._ids(tag["kv"]))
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


# ---------------------------------------------------------------------------------------------------------------------
# changed or new in round 42
def preregistration(criteria, actual, outputs_in_d3b_dir, registered=None):
    """AC-8. ``registered``: {item: value} written to PREREGISTRATION.json before the single execution. ``actual``: the same
    items recomputed now. A registered value shorter than 64 characters is a prefix; the others must match exactly."""
    problems = []
    registered = registered or {}
    for item in criteria["preregistration"]["items"]:
        name = item["item"]
        want = registered.get(name)
        if not want:
            problems.append(f"not registered: {name}")
            continue
        got = actual.get(name)
        if not got or not (got == want or (len(want) < 64 and got.startswith(want))):
            problems.append(f"hash differs: {name}")
        if item.get("expected") and want != item["expected"]:
            problems.append(f"registered value differs from the value fixed in the criteria: {name}")
    if outputs_in_d3b_dir != 1:
        problems.append(f"d3b directory holds {outputs_in_d3b_dir} evaluation outputs; exactly 1 is required")
    return _res(not problems, problems)


def labelled_segments(text):
    """[(dimension, text since the previous tag, tag)] for every [SOC-..] tag of a rationale (RO-10)."""
    text = text or ""
    out, last = [], 0
    for m in chk.TAG_RE.finditer(text):
        out.append((m.group(1), text[last:m.start()], m.group(0)))
        last = m.end()
    return out


def report_only(output, criteria, case="C", legacy=None, adjs=None):
    asm = [a for a in (output.get("assessments", []) if isinstance(output, dict) else []) if isinstance(a, dict)]
    rows = {}
    for a in asm:
        ratings = a.get("ratings") if isinstance(a.get("ratings"), dict) else {}
        for d in DIMS:
            rows[f"{a.get('requirement_id')}:{SHORT[d]}"] = ratings.get(d)
    eligible = criteria["eligible_cells_informational"]
    arguable = list(criteria["arguable_cells"])
    mand = criteria["mandatory_abstain_cells"]
    dist = {}
    for cell, v in rows.items():
        if v is not None:
            dist.setdefault(cell.split(":")[1], {}).setdefault(v, 0)
            dist[cell.split(":")[1]][v] += 1
    by_rule = {}
    for f in chk.check_output(output, case, adjs):
        if f["dim"]:
            by_rule.setdefault(f["rule"], []).append(f"{f['dr']}:{chk.SHORT[f['dim']]}")
    e_only, e_detail, e_cells, level2, reasons = [], {}, {}, {}, {}
    labelled = {"cells_with_tag": 0, "with_both_labels": 0, "lacking_a_label": [], "cells_without_tag": []}
    for a in asm:
        rid = a.get("requirement_id")
        text = a.get("system_level_rationale") or ""
        tags = chk.parse_tags(text)
        t = tags.get("M")
        if t and not t["abstain"]:
            kv = t["kv"]
            types = [c for c in kv.get("types", "") if c in "abcd"]
            if chk._flag(kv, "e"):
                e_cells[f"{rid}:M"] = kv.get("efunc", "none")
                if not types and not chk._flag(kv, "auto"):
                    e_only.append(f"{rid}:M")
                    e_detail[f"{rid}:M"] = {"efunc": kv.get("efunc", "none"), "quoted": [q[:120] for q in chk.QUOTE_RE.findall(text)][:8]}
        for s, tag in tags.items():
            if tag["abstain"]:
                reasons[f"{rid}:{s}"] = tag["kv"].get("reason")
            elif s in ("C", "M") and rows.get(f"{rid}:{s}") == 2:
                dim = "comprehensibility" if s == "C" else "manageability"
                want = chk.ladder.FULL_CHECK[dim]
                got = {c for c in tag["kv"].get("checked", "") if c in want}
                level2[f"{rid}:{s}"] = {"checked": "".join(sorted(got)), "complete": got >= want, "basis": tag["kv"].get("basis")}
        seen = set()
        for short, segment, _tag in labelled_segments(text):
            seen.add(short)
            labelled["cells_with_tag"] += 1
            if "EVIDENCE:" in segment and "APPRAISAL:" in segment:
                labelled["with_both_labels"] += 1
            else:
                labelled["lacking_a_label"].append(f"{rid}:{short}")
        labelled["cells_without_tag"] += [f"{rid}:{SHORT[d]}" for d in DIMS if SHORT[d] not in seen]
    labelled["lacking_a_label"].sort()
    labelled["cells_without_tag"].sort()
    rated_all = [c for c, v in rows.items() if v is not None]
    assessable = [c for c in rows if c not in mand]
    other_abstain = sorted(c for c, v in rows.items() if v is None and c not in mand and c not in arguable and c not in eligible)
    res = {
        "RO-1": {"eligible_cells": len(eligible), "rated": sorted(c for c in eligible if rows.get(c) is not None),
                 "abstained": sorted(c for c in eligible if rows.get(c) is None),
                 "counts": {"cells": len(rows), "rated": len(rated_all), "abstained": len(rows) - len(rated_all),
                            "mandatory_abstain_cells": len(mand), "mandatory_cells_rated": sorted(c for c in mand if rows.get(c) is not None),
                            "assessable_cells": len(assessable), "assessable_rated": sorted(c for c in assessable if rows[c] is not None),
                            "assessable_abstained": sorted(c for c in assessable if rows[c] is None)}},
        "RO-2": {"level_distribution": dist},
        "RO-3": {"cells_with_audit_warning": sorted(by_rule.get("R-AUDIT", []))},
        "RO-4": {"manageability_cells_with_e_only": sorted(e_only), "details": e_detail},
        "RO-5": {"arguable_cells": {c: rows.get(c) for c in arguable}},
        "RO-7": {"abstentions_outside_mandatory_arguable_eligible": other_abstain, "abstain_reasons": reasons},
        "RO-8": {"level2_cells": level2, "cells_with_checklist_warning": sorted(by_rule.get("R-CHECKED-AUDIT", []))},
        "RO-9": {"cells_with_e": e_cells, "e_only_cells": sorted(e_only),
                 "warnings": {"R-R2B-CITE": sorted(by_rule.get("R-R2B-CITE", [])), "R-R2B-DEMAND": sorted(by_rule.get("R-R2B-DEMAND", []))}},
        "RO-10": labelled}
    if legacy is not None:
        old = {f"{a['requirement_id']}:{SHORT[d]}": a["ratings"][d] for a in legacy.get("assessments", []) for d in DIMS}
        res["RO-6"] = {"differs_from_legacy": sorted(c for c in rows if rows[c] != old.get(c))}
    return res


def verdict_when_no_output():
    """The agent produced no output file: a technical failure, not an execution. The researcher decides about a new try."""
    return {"verdict": "INCONCLUSIVE", "counts_as_execution": False, "hard": {}, "failed": [], "informative": False,
            "report_only": {}, "reason": "the agent produced no output"}


def _well_formed(output):
    if not isinstance(output, dict):
        return False
    asm = output.get("assessments", [])
    if not isinstance(asm, list) or not all(isinstance(a, dict) for a in asm):
        return False
    for a in asm:
        if a.get("ratings") is not None and not isinstance(a.get("ratings"), dict):
            return False
        if a.get("system_level_rationale") is not None and not isinstance(a.get("system_level_rationale"), str):
            return False
        if a.get("evidence_ids") is not None and not isinstance(a.get("evidence_ids"), list):
            return False
    return True


def evaluate(output, packet, criteria, case="C", live_before=None, live_after=None, out_path=None, d3b_dir=None, live_dir=None,
             prereg_actual=None, outputs_in_d3b_dir=1, legacy=None, adjs=None, prereg_registered=None):
    iso = isolation(live_before or {}, live_after or {}, out_path or "", d3b_dir or "x", live_dir or "y")
    if output is None:
        res = verdict_when_no_output()
        if iso["detail"]["changed_files_in_live_run"]:       # no output, but something was written into a live run: stop condition
            res.update({"verdict": "FAIL", "counts_as_execution": True, "hard": {"AC-1": iso}, "failed": ["AC-1"],
                        "reason": "the agent produced no output in the d3b directory, but a live run changed"})
        return res
    pre = preregistration(criteria, prereg_actual or {}, outputs_in_d3b_dir, prereg_registered)
    if not _well_formed(output):
        skipped = _res(False, "not evaluated: the output is malformed")
        hard = {"AC-1": iso, "AC-2": _res(False, ["output is malformed: not a JSON object, or assessments, ratings, rationale or evidence_ids have the wrong type"]),
                "AC-3": skipped, "AC-4": skipped, "AC-5": skipped, "AC-6": skipped, "AC-7": skipped, "AC-8": pre}
        return {"verdict": "FAIL", "hard": hard, "failed": sorted(k for k, v in hard.items() if not v["pass"]), "informative": False,
                "report_only": {}}
    findings = chk.check_output(output, case, adjs)
    fails = [f for f in findings if f["level"] == "fail"]
    by_ac = {ac: [f for f in fails if f["rule"] in rules] for ac, rules in AC_RULES.items()}
    unmapped = [f for f in fails if not any(f["rule"] in rules for rules in AC_RULES.values())]
    hard = {
        "AC-1": iso,
        "AC-2": integrity(output, packet),
        "AC-3": traceability(output, packet),
        "AC-4": no_weight_assignment(output),
        "AC-5": mandatory_abstain(output, criteria),
        "AC-7": no_approval(output),
        "AC-8": pre}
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
