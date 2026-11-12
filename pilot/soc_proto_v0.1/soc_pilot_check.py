"""SOC-PROTO 0.1-pilot conformity checker.

Deterministic, read-only: it never imports the engine, never writes to a run,
never calls an LLM and never produces a rating. It reads a SOC output JSON
(``{"assessments": [...]}``), the protocol and a per-case config, and reports
findings. Levels: fail (rule broken), warn (needs adjudication or review),
info (legacy or informational), change (a behaviour that D1 or D2 would change).

    python soc_pilot_check.py --case C --output <output.json> [--json findings.json]
"""
import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DIMS = ("comprehensibility", "manageability", "meaningfulness")
TAG = {"comprehensibility": "C", "manageability": "M", "meaningfulness": "Me"}
RATED_RE = re.compile(r"\[SOC-(C|M|Me) basis=([UTNH]) ev=([A-Z0-9,]*)\]")
ABST_RE = re.compile(r"\[SOC-(C|M|Me) abstain reason=(\w+)\]")


def _jl(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_protocol():
    return _jl(os.path.join(HERE, "protocol.json"))


def load_config(case):
    return _jl(os.path.join(HERE, f"case_config_{case}.json"))


def parse_tags(text):
    tags = {}
    for m in RATED_RE.finditer(text or ""):
        tags[m.group(1)] = {"basis": m.group(2), "ev": [e for e in m.group(3).split(",") if e], "abstain": False}
    for m in ABST_RE.finditer(text or ""):
        tags[m.group(1)] = {"basis": None, "ev": [], "abstain": True, "reason": m.group(2)}
    return tags


def _f(level, rule, rid, dim, msg):
    return {"level": level, "rule": rule, "dr": rid, "dim": dim, "msg": msg}


def check_output(output, cfg, protocol=None):
    protocol = protocol or load_protocol()
    findings = []
    asm = output.get("assessments", [])
    tagged_any = any(parse_tags(a.get("system_level_rationale")) for a in asm)
    legacy = not tagged_any
    for a in asm:
        rid = a.get("requirement_id")
        d = cfg["drs"].get(rid)
        if d is None:
            findings.append(_f("fail", "R-UNKNOWN-DR", rid, None, "DR not in config"))
            continue
        ratings = a.get("ratings") or {}
        tags = parse_tags(a.get("system_level_rationale"))
        if any(ratings.get(x) is None for x in DIMS) and a.get("status") != "abstain":
            findings.append(_f("fail", "R-STATUS", rid, None, "a dimension is null but status is %r (must be abstain)" % a.get("status")))
        for dim in DIMS:
            v = ratings.get(dim)
            t = tags.get(TAG[dim])
            code = d["coding"].get(dim) if dim != "meaningfulness" else None
            cls = code["class"] if code else None
            if v is None:
                _abstained(findings, protocol, cfg, rid, dim, d, code, cls, t, legacy)
                continue
            _rated(findings, protocol, cfg, rid, dim, d, code, cls, t, v, a, legacy)
    return findings


def _abstained(findings, protocol, cfg, rid, dim, d, code, cls, t, legacy):
    if not legacy and not t:
        findings.append(_f("fail", "R-BASIS", rid, dim, "abstained cell carries no tag"))
    if dim == "meaningfulness":
        strong = d["goal_evidence_own_or_linked"]
        if d.get("adjudication", "") and "abstain retained" in d["adjudication"]:
            findings.append(_f("info", "R-ME-ADJ", rid, dim, "abstention retained by documented pilot adjudication"))
        elif strong:
            findings.append(_f("change", "D2-CHECK", rid, dim, "goal_value evidence %s is own or linked; D2 requires an assessment of whether the DR text connects (abstain stays valid if not)" % strong))
        else:
            findings.append(_f("info", "D2-ABSTAIN", rid, dim, "no goal_value evidence in own or linked set: abstention required"))
        return
    if cls == "hypothesis_only":
        findings.append(_f("info", "R-H1", rid, dim, "abstention required: only candidate mechanism is a provisional design hypothesis"))
        return
    band = protocol["dimensions"][dim]["proposed_bands"][cls]
    note = " (boundary coding)" if code.get("boundary") else ""
    findings.append(_f("change", "D1-ELIGIBLE", rid, dim, "coded %s%s: a candidate inside band %s is permitted; abstention would also remain valid" % (cls, note, band)))


def _rated(findings, protocol, cfg, rid, dim, d, code, cls, t, v, a, legacy):
    if not isinstance(v, int) or isinstance(v, bool) or v < 1 or v > 7:
        findings.append(_f("fail", "R-RANGE", rid, dim, "rating %r is not an integer 1-7" % (v,)))
        return
    if v in (1, 7):
        findings.append(_f("fail", "R-RANGE", rid, dim, "%d is reserved in the pilot (SOP: needs case evidence review)" % v))
    if legacy:
        findings.append(_f("info", "R-BASIS", rid, dim, "legacy untagged output"))
    elif not t or t.get("abstain"):
        findings.append(_f("fail", "R-BASIS", rid, dim, "rated cell has no basis tag"))
    cited = (t or {}).get("ev") or []
    if legacy:
        cited = a.get("evidence_ids") or []
    if dim != "meaningfulness":
        cls_band = protocol["dimensions"][dim]["proposed_bands"][cls]
        if cls == "hypothesis_only":
            findings.append(_f("fail", "R-H1", rid, dim, "rated although the only candidate mechanism is a provisional design hypothesis"))
        elif v not in cls_band:
            lvl = "warn" if code.get("boundary") else "fail"
            findings.append(_f(lvl, "R-BAND", rid, dim, "rating %d outside proposed band %s for class %s%s" % (v, cls_band, cls, " (boundary coding)" if code.get("boundary") else "")))
        if cls == "none" and t and t.get("basis") not in (None, "N"):
            findings.append(_f("fail", "R-N", rid, dim, "coded none must carry basis N, found %s" % t.get("basis")))
        if v <= 3 and t and t.get("basis") not in ("N", "T", "U"):
            findings.append(_f("fail", "R-LOW", rid, dim, "rating %d without basis N, T or U" % v))
        if v == 6 and not cited:
            findings.append(_f("fail", "R-U6", rid, dim, "6 cites no evidence ID"))
        if t and t.get("basis") == "H":
            findings.append(_f("fail", "R-H1", rid, dim, "basis H is not allowed under H1"))
        return
    # meaningfulness
    goal = [e for e in cited if cfg["evidence"].get(e, {}).get("me_eligible")]
    if not goal:
        findings.append(_f("fail", "R-ME-GOAL", rid, dim, "rated but cites no goal_value evidence (cited: %s)" % cited))
        return
    bad = [e for e in goal if e not in d["allowed_goal_evidence"]]
    if bad:
        findings.append(_f("fail", "R-ME-LINK", rid, dim, "goal evidence %s not in the DR's allowed set" % bad))
    adj = d.get("adjudication") or ""
    if "abstain retained" in adj:
        findings.append(_f("fail", "R-ME-ADJ", rid, dim, "rated although the pilot adjudication retains abstention"))
    elif adj:
        findings.append(_f("warn", "R-ME-ADJ", rid, dim, adj))
    strong = [e for e in goal if e in d["goal_evidence_own_or_linked"]]
    if goal and not strong:
        findings.append(_f("warn", "R-ME-CTX", rid, dim, "goal evidence is same-context only %s; adjudication needed" % goal))
    others = [e for e in cited if e in cfg["evidence"] and not cfg["evidence"][e]["me_eligible"]]
    if others and not legacy:
        findings.append(_f("info", "R-ME-NOTE", rid, dim, "non-goal evidence also cited %s; must not support the rating" % others))


def consistency(runs, protocol=None):
    """runs: list of (case, output, cfg). Equal dimension and coded class => same band."""
    protocol = protocol or load_protocol()
    table = {}
    for case, out, cfg in runs:
        for a in out.get("assessments", []):
            d = cfg["drs"].get(a["requirement_id"])
            if not d:
                continue
            for dim in ("comprehensibility", "manageability"):
                v = (a.get("ratings") or {}).get(dim)
                if v is None:
                    continue
                cls = d["coding"][dim]["class"]
                table.setdefault((dim, cls), []).append((case, a["requirement_id"], v))
    result = []
    for (dim, cls), cells in sorted(table.items()):
        band = protocol["dimensions"][dim]["proposed_bands"][cls]
        outside = [c for c in cells if c[2] not in band]
        result.append({"dim": dim, "class": cls, "band": band, "cells": cells, "outside_band": outside,
                       "consistent": not outside})
    return result


def summarize(findings):
    s = {}
    for f in findings:
        s.setdefault(f["level"], {}).setdefault(f["rule"], 0)
        s[f["level"]][f["rule"]] += 1
    return s


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--json")
    a = ap.parse_args(argv)
    out = _jl(a.output)
    fs = check_output(out, load_config(a.case))
    res = {"case": a.case, "summary": summarize(fs), "findings": fs}
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=1)
    print(json.dumps(res["summary"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
