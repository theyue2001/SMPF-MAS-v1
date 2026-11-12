"""SOC-PROTO v0.2 PROPOSAL checker (read-only, deterministic, no LLM, no engine import).

STATUS: PROPOSAL, NOT APPROVED. It audits stored or future SOC outputs against the proposed ladder.
It never writes to a run and never produces a rating. For abstained cells it only says whether the
ladder would permit a candidate (eligible), not which level.

Two modes per cell:
- tagged cell (declared criteria in system_level_rationale): the rating must equal the ladder level of
  the criteria the rater declared (internal consistency, level fail); differences between the declared
  criteria and the analyst coding are reported as audit warnings.
- legacy cell (no tags): the analyst coding is used; every deviation is an audit finding, not a failure,
  because the output was produced before the rule existed.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
V01 = os.path.join(os.path.dirname(HERE), "soc_proto_v0.1")
sys.path.insert(0, V01)
sys.path.insert(0, HERE)
import ladder  # noqa: E402
import soc_pilot_check as v01  # noqa: E402

DIMS = ("comprehensibility", "manageability", "meaningfulness")
SHORT = {"comprehensibility": "C", "manageability": "M", "meaningfulness": "Me"}
REUSED_V01_RULES = {"R-STATUS", "R-RANGE", "R-ME-GOAL", "R-ME-LINK", "R-ME-ADJ", "R-ME-CTX", "R-UNKNOWN-DR"}
TAG_RE = re.compile(r"\[SOC-(C|M|Me)\s+([^\]]*)\]")
REQUIRED_KEYS = {"C": {"basis", "ev", "main", "central", "verified", "open", "e", "hyp"},
                 "M": {"basis", "ev", "types", "narrow", "verified", "open", "e", "auto", "hyp"},
                 "Me": {"basis", "ev", "tier", "link", "verified", "open", "adj"}}


def _jl(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_coding(case):
    return _jl(os.path.join(HERE, f"coding_v02_{case}.json"))


def load_cfg(case):
    return v01.load_config(case)


def parse_tags(text):
    tags = {}
    for m in TAG_RE.finditer(text or ""):
        parts = m.group(2).split()
        kv = {}
        abstain = False
        for p in parts:
            if p == "abstain":
                abstain = True
            elif "=" in p:
                k, v = p.split("=", 1)
                kv[k] = v
        tags[m.group(1)] = {"abstain": abstain, "kv": kv}
    return tags


def _flag(kv, k):
    return kv.get(k, "0") in ("1", "true", "yes")


def _letters(v, allowed):
    return [c for c in (v or "") if c in allowed]


def tier_for(cfg, rid):
    d = cfg["drs"][rid]
    if d["own_goal_evidence"]:
        return "S"
    if d["goal_evidence_own_or_linked"]:
        return "L"
    if d["goal_evidence_context_only"]:
        return "C"
    return None


def user_ids(cfg, ids):
    return [e for e in ids if e in cfg["evidence"] and cfg["evidence"][e]["class"] not in ("observation", "recollection_nonindependent")]


def attrs_from_coding(coding, cfg, rid, dim, adjudicated=False):
    c = coding["drs"][rid]
    if dim == "meaningfulness":
        m = c["Me"]
        return {"tier": tier_for(cfg, rid), "link": m["link"], "verified": m["verified"], "open_dep": m["open_dep"],
                "adjudicated": adjudicated or m["adjudicated"], "boundary": m["boundary"]}
    return dict(c[SHORT[dim]])


def attrs_from_tag(cfg, rid, dim, tag):
    kv = tag["kv"]
    ids = [e for e in (kv.get("ev") or "").split(",") if e]
    if dim == "comprehensibility":
        return {"main": _letters(kv.get("main"), ladder.C_MAIN), "e": _flag(kv, "e"), "central": _flag(kv, "central"),
                "verified": _flag(kv, "verified"), "open_dep": _flag(kv, "open"), "hyp_only": _flag(kv, "hyp"),
                "u_ids": user_ids(cfg, ids)}
    if dim == "manageability":
        return {"types": _letters(kv.get("types"), ladder.M_TYPES), "auto_d": _flag(kv, "auto"), "e": _flag(kv, "e"),
                "narrow": _flag(kv, "narrow"), "verified": _flag(kv, "verified"), "open_dep": _flag(kv, "open"),
                "hyp_only": _flag(kv, "hyp"), "u_ids": user_ids(cfg, ids)}
    return {"tier": kv.get("tier") if kv.get("tier") in ("S", "L", "C") else None, "link": kv.get("link"),
            "verified": _flag(kv, "verified"), "open_dep": _flag(kv, "open"),
            "adjudicated": kv.get("adj", "none") not in ("", "none")}


def _f(level, rule, rid, dim, msg):
    return {"level": level, "rule": rule, "dr": rid, "dim": dim, "msg": msg}


def check_output(output, case, adjudications=None, coding=None, cfg=None):
    """adjudications: set of (rid, dim) with a documented ruling that allows rating the cell."""
    coding = coding or load_coding(case)
    cfg = cfg or load_cfg(case)
    adjudications = adjudications or set()
    findings = [f for f in v01.check_output(output, cfg) if f["rule"] in REUSED_V01_RULES]
    for a in output.get("assessments", []):
        rid = a.get("requirement_id")
        if rid not in coding["drs"]:
            continue
        tags = parse_tags(a.get("system_level_rationale"))
        for dim in DIMS:
            v = (a.get("ratings") or {}).get(dim)
            t = tags.get(SHORT[dim])
            adj = (rid, dim) in adjudications
            coded = attrs_from_coding(coding, cfg, rid, dim, adj)
            if t and not t["abstain"]:
                missing = REQUIRED_KEYS[SHORT[dim]] - set(t["kv"])
                if missing:
                    findings.append(_f("fail", "R-TAG2", rid, dim, "tag lacks fields %s" % sorted(missing)))
                    continue
                declared = attrs_from_tag(cfg, rid, dim, t)
                if dim == "meaningfulness" and declared["tier"] != tier_for(cfg, rid):
                    findings.append(_f("fail", "R-ME-TIER", rid, dim, "declared tier %s differs from the configured tier %s" % (declared["tier"], tier_for(cfg, rid))))
                if dim == "meaningfulness" and declared["adjudicated"] and not adj:
                    findings.append(_f("fail", "R-ME-ADJ", rid, dim, "declares an adjudication but no record exists"))
                lv, why = ladder.level(dim, declared)
                if v is None:
                    findings.append(_f("fail", "R-TAG2", rid, dim, "rated tag on an abstained cell"))
                elif lv is None:
                    findings.append(_f("fail", "R-LADDER-ABST", rid, dim, "rating present although the declared criteria require abstention (%s)" % why))
                elif v != lv:
                    findings.append(_f("fail", "R-LADDER", rid, dim, "rating differs from the ladder level of the declared criteria by %+d" % (v - lv)))
                _audit_attrs(findings, rid, dim, declared, coded)
                continue
            lv, why = ladder.level(dim, coded)
            if v is None:
                if t and t["abstain"]:
                    pass
                if lv is None:
                    findings.append(_f("info", "ABSTAIN-REQUIRED", rid, dim, why))
                else:
                    findings.append(_f("change", "ELIGIBLE", rid, dim, "the proposed ladder permits a candidate (abstention also remains valid)"))
            else:
                if lv is None:
                    findings.append(_f("audit", "RATED-MUST-ABSTAIN", rid, dim, "legacy rating where the ladder requires abstention (%s)" % why))
                elif v != lv:
                    findings.append(_f("audit", "LADDER-DELTA", rid, dim, "legacy rating differs from the ladder by %+d" % (v - lv)))
                else:
                    findings.append(_f("info", "LADDER-OK", rid, dim, "legacy rating equals the ladder"))
            if coded.get("boundary"):
                findings.append(_f("info", "BOUNDARY", rid, dim, "coding depends on a reading the SOP does not settle; needs a recorded adjudication"))
    return findings


def _audit_attrs(findings, rid, dim, declared, coded):
    keys = {"comprehensibility": ("main", "e", "central", "verified", "open_dep", "hyp_only"),
            "manageability": ("types", "auto_d", "e", "narrow", "verified", "open_dep", "hyp_only"),
            "meaningfulness": ("link", "verified", "open_dep")}[dim]
    diff = []
    for k in keys:
        a, b = declared.get(k), coded.get(k)
        if isinstance(a, list) or isinstance(b, list):
            a, b = sorted(a or []), sorted(b or [])
        if a != b:
            diff.append((k, a, b))
    if diff:
        findings.append(_f("warn", "R-AUDIT", rid, dim, "declared criteria differ from the analyst coding: %s" % diff))


def cell_table(output, case, adjudications=None):
    """Per cell status for G3 assessability. Abstained cells expose only eligibility, never a level."""
    coding, cfg = load_coding(case), load_cfg(case)
    adjudications = adjudications or set()
    rows = []
    for a in output["assessments"]:
        rid = a["requirement_id"]
        for dim in DIMS:
            v = a["ratings"][dim]
            coded = attrs_from_coding(coding, cfg, rid, dim, (rid, dim) in adjudications)
            lv, why = ladder.level(dim, coded)
            boundary = bool(coded.get("boundary"))
            if v is None:
                if lv is None:
                    status = "needs_adjudication" if why.endswith("needs_adjudication") else "abstain_required"
                else:
                    status = "eligible"
                delta = None
            else:
                if lv is None:
                    status, delta = "rated_must_abstain", None
                else:
                    delta = v - lv
                    status = "conforms" if delta == 0 else ("calibrate" if abs(delta) == 1 else "off")
            rows.append({"case": case, "dr": rid, "dim": SHORT[dim], "current": "abstain" if v is None else "rated",
                         "status": status, "delta": delta, "boundary": boundary, "reason": why if v is None or lv is None else ""})
    return rows


def signature(dim, attrs):
    if dim == "comprehensibility":
        return (len(set(attrs["main"])), bool(attrs["e"]), bool(attrs["central"]), bool(attrs["verified"]),
                bool(attrs["open_dep"]), bool(attrs["hyp_only"]), bool(attrs["u_ids"]))
    if dim == "manageability":
        return (len(set(attrs["types"])), bool(attrs["auto_d"]), bool(attrs["e"]), bool(attrs["narrow"]),
                bool(attrs["verified"]), bool(attrs["open_dep"]), bool(attrs["hyp_only"]), bool(attrs["u_ids"]))
    return (attrs.get("tier"), attrs.get("link"), bool(attrs.get("verified")), bool(attrs.get("open_dep")))


def equivalence_groups(runs):
    """runs: list of (case, output). Group cells with identical ladder-relevant attributes across cases."""
    groups = {}
    for case, out in runs:
        coding, cfg = load_coding(case), load_cfg(case)
        for a in out["assessments"]:
            rid = a["requirement_id"]
            for dim in DIMS:
                attrs = attrs_from_coding(coding, cfg, rid, dim)
                if dim == "meaningfulness" and attrs["link"] is None:
                    continue
                sig = signature(dim, attrs)
                groups.setdefault((dim, sig), []).append((case, rid, a["ratings"][dim]))
    return groups


def spread(cells):
    vals = [c[2] for c in cells if c[2] is not None]
    return (max(vals) - min(vals)) if len(vals) >= 2 else 0


def cohen_kappa(a, b):
    assert len(a) == len(b) and a
    n = len(a)
    cats = sorted(set(a) | set(b), key=str)
    po = sum(1 for x, y in zip(a, b) if x == y) / n
    pe = sum((a.count(c) / n) * (b.count(c) / n) for c in cats)
    return 1.0 if pe == 1 else (po - pe) / (1 - pe)


def summarize(findings):
    s = {}
    for f in findings:
        s.setdefault(f["level"], {}).setdefault(f["rule"], 0)
        s[f["level"]][f["rule"]] += 1
    return s


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--output", required=True)
    a = ap.parse_args(argv)
    out = _jl(a.output)
    print(json.dumps(summarize(check_output(out, a.case)), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
