"""SOC-PROTO v0.3.1-candidate checker (read-only, deterministic, no LLM, no engine import).

STATUS: CANDIDATE. Provisional interpretation for ONE isolated D3-B pilot (researcher round 42). Derived from
pilot/soc_proto_v0.3_candidate/check_v03.py (not modified). It audits stored or future SOC outputs against the
candidate ladder (ladder_v031.py). It never writes to a run and never produces a rating. For abstained cells it only
says whether the ladder would permit a candidate (eligible), never which level.

Two modes per cell:
- tagged cell (declared criteria in system_level_rationale): the rating must equal the ladder level of the
  criteria the rater declared (internal consistency, level fail); differences between the declared criteria
  and the analyst coding are reported as audit warnings, not failures.
- legacy cell (no tags): the analyst coding is used; every deviation is an audit finding, not a failure,
  because the output was produced before the rule existed.

Changes from v0.3 (each follows a round-42 provisional decision):
- R2-B: a manageability tag with e=1 must carry efunc=access|instruction|decision (rule R-EFUNC, a fail); efunc is
  none (or absent) when e=0. Audit warnings: R-R2B-CITE (an informational e without a quoted span or a UR id in the
  rationale) and R-R2B-DEMAND (an informational e on a cell whose linked UR only asks the user to know, see or
  understand; the table comes from protocol_v0.3.1_candidate.json and is the analyst's reading, not independent).
- R3.3: the list of checked items is an audit recommendation. Its absence or incompleteness is a warning
  (R-CHECKED-AUDIT), never a failure, and the ladder no longer needs it (ladder_v031.absence_documented).
- Evidence-ID lists accept "-" and "none" as empty (format tolerance only).

Data read: the v0.1 case config (evidence classes and DR evidence sets), the v0.3 analyst coding and the v0.3
adjudication records (both read from the v0.3 directory, never copied or changed). Only a record with status "ruled"
and decided_by "researcher" has any effect.
"""
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PILOT = os.path.dirname(HERE)
V01 = os.path.join(PILOT, "soc_proto_v0.1")
V03 = os.path.join(PILOT, "soc_proto_v0.3_candidate")   # analyst coding and adjudications stay in v0.3 (read only)
sys.path.insert(0, HERE)
import ladder_v031 as ladder  # noqa: E402

DIMS = ("comprehensibility", "manageability", "meaningfulness")
SHORT = {"comprehensibility": "C", "manageability": "M", "meaningfulness": "Me"}
TAG_RE = re.compile(r"\[SOC-(C|M|Me)\s+([^\]]*)\]")
REQUIRED_KEYS = {"C": {"basis", "ev", "main", "central", "verified", "open", "e", "hyp"},
                 "M": {"basis", "ev", "types", "narrow", "verified", "open", "e", "auto", "hyp"},
                 "Me": {"basis", "ev", "tier", "link", "verified", "open", "adj"}}
ABSTAIN_REASONS = {"hypothesis_only", "no_goal_value", "object_mismatch", "needs_adjudication", "needs_resolution",
                   "unresolved_conflict", "vague_text", "absence_not_documented", "other"}
UNRESOLVED_SUFFIXES = ("needs_adjudication", "needs_resolution")
QUOTE_RE = re.compile(r"\u300c[^\u300d]+\u300d|\u201c[^\u201d]+\u201d|\"[^\"]+\"")
UR_RE = re.compile(r"(?<![A-Za-z0-9])UR\d{2}(?!\d)")   # \b fails next to CJK text (found by the v0.3.1 tests)
EMPTY_IDS = ("-", "none", "None")


def _protocol():
    p = os.path.join(HERE, "protocol_v0.3.1_candidate.json")
    if not os.path.exists(p):
        return {}
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def know_see_table():
    """{(case, DR): linked UR} where the approved UR wording only asks the user to know, see or understand (analyst reading)."""
    return {(r["case"], r["dr"]): r["ur"] for r in _protocol().get("r2b_know_see_cells", [])}


def know_see_boundary():
    """{(case, DR)} of the table rows the analyst marks as a boundary reading (R41: Case D DR01)."""
    return {(r["case"], r["dr"]) for r in _protocol().get("r2b_know_see_cells", []) if r.get("boundary")}


def _jl(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_coding(case):
    return _jl(os.path.join(V03, f"coding_v03_{case}.json"))


def load_cfg(case):
    return _jl(os.path.join(V01, f"case_config_{case}.json"))


def load_adjudications(directory=None):
    """{(case, dr, 'Me'): record} for every JSON record in the adjudications folder."""
    out = {}
    for p in sorted(glob.glob(os.path.join(directory or os.path.join(V03, "adjudications"), "*.json"))):
        r = _jl(p)
        out[(r["case"], r["dr"], SHORT[r["dim"]] if r["dim"] in SHORT else r["dim"])] = r
    return out


def ruling(adjs, case, rid, dim_short="Me"):
    """The record that actually has effect: ruled by the researcher. Anything else is not a ruling."""
    r = (adjs or {}).get((case, rid, dim_short))
    if r and r.get("status") == "ruled" and r.get("decided_by") == "researcher" and r.get("decision") in ("rate", "abstain"):
        return r
    return None


def parse_tags(text):
    tags = {}
    for m in TAG_RE.finditer(text or ""):
        kv, abstain = {}, False
        for p in m.group(2).split():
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


def _ids(kv):
    """Evidence IDs of a tag; "-" and "none" mean no evidence (format tolerance)."""
    return [e for e in (kv.get("ev") or "").split(",") if e and e not in EMPTY_IDS]


def user_ids(cfg, ids):
    return [e for e in ids if e in cfg["evidence"] and cfg["evidence"][e]["class"] not in ("observation", "recollection_nonindependent")]


def attrs_from_coding(coding, cfg, rid, dim, adjs=None, case=None):
    c = coding["drs"][rid]
    if dim != "meaningfulness":
        return dict(c[SHORT[dim]])
    m = c["Me"]
    link, adjudicated = m["link"], False
    rec = ruling(adjs, case or coding["case"], rid)
    if rec:
        if rec["decision"] == "abstain":
            link = "M"
        else:
            adjudicated = True
            if link in ("P", "X") and rec.get("resolved_link") in ladder.RESOLVABLE:
                link = rec["resolved_link"]
    return {"tier": tier_for(cfg, rid), "link": link, "verified": m["verified"], "open_dep": m["open_dep"],
            "adjudicated": adjudicated, "boundary": m["boundary"], "depends_on": m.get("depends_on", [])}


def attrs_from_tag(cfg, rid, dim, tag, adjs=None, case=None):
    kv = tag["kv"]
    ids = _ids(kv)
    if dim == "comprehensibility":
        checked = set(_letters(kv.get("checked"), ladder.C_ITEMS))
        return {"main": _letters(kv.get("main"), ladder.C_MAIN), "e": _flag(kv, "e"), "central": _flag(kv, "central"),
                "verified": _flag(kv, "verified"), "open_dep": _flag(kv, "open"), "hyp_only": _flag(kv, "hyp"),
                "u_ids": user_ids(cfg, ids), "core_specific": kv.get("basis") == "N",
                "checked_all": checked >= ladder.FULL_CHECK[dim]}
    if dim == "manageability":
        checked = set(_letters(kv.get("checked"), ladder.M_ITEMS))
        return {"types": _letters(kv.get("types"), ladder.M_TYPES), "auto_d": _flag(kv, "auto"), "e": _flag(kv, "e"),
                "efunc": kv.get("efunc", "none"), "narrow": _flag(kv, "narrow"), "verified": _flag(kv, "verified"), "open_dep": _flag(kv, "open"),
                "hyp_only": _flag(kv, "hyp"), "u_ids": user_ids(cfg, ids), "core_specific": kv.get("basis") == "N",
                "checked_all": checked >= ladder.FULL_CHECK[dim]}
    rid_adj = kv.get("adj", "none")
    rec = ruling(adjs, case, rid)
    adjudicated = bool(rec) and rid_adj == rec.get("record_id") and rec.get("decision") == "rate"
    return {"tier": kv.get("tier") if kv.get("tier") in ("S", "L", "C") else None, "link": kv.get("link"),
            "verified": _flag(kv, "verified"), "open_dep": _flag(kv, "open"), "adjudicated": adjudicated}


def _f(level, rule, rid, dim, msg):
    return {"level": level, "rule": rule, "dr": rid, "dim": dim, "msg": msg}


def _rated_cell_basic(findings, rid, dim, v):
    if not isinstance(v, int) or isinstance(v, bool) or v < 1 or v > 7:
        findings.append(_f("fail", "R-RANGE", rid, dim, "rating %r is not an integer 1-7" % (v,)))
        return False
    if v in ladder.RESERVED:
        findings.append(_f("fail", "R-RANGE", rid, dim, "%d is reserved in the pilot (SOP: needs case evidence review)" % v))
    return True


def check_output(output, case, adjs=None, coding=None, cfg=None):
    coding = coding or load_coding(case)
    cfg = cfg or load_cfg(case)
    adjs = load_adjudications() if adjs is None else adjs
    findings = []
    asm = output.get("assessments", [])
    tagged_any = any(parse_tags(a.get("system_level_rationale")) for a in asm)
    for a in asm:
        rid = a.get("requirement_id")
        if rid not in coding["drs"]:
            findings.append(_f("fail", "R-UNKNOWN-DR", rid, None, "DR not in the coding"))
            continue
        ratings = a.get("ratings") or {}
        if any(ratings.get(x) is None for x in DIMS) and a.get("status") != "abstain":
            findings.append(_f("fail", "R-STATUS", rid, None, "a dimension is null but status is %r (must be abstain)" % a.get("status")))
        tags = parse_tags(a.get("system_level_rationale"))
        for dim in DIMS:
            _check_cell(findings, case, rid, dim, ratings.get(dim), tags.get(SHORT[dim]), coding, cfg, adjs, tagged_any, a)
    return findings


def _check_cell(findings, case, rid, dim, v, t, coding, cfg, adjs, tagged_any, a):
    coded = attrs_from_coding(coding, cfg, rid, dim, adjs, case)
    if v is not None and not _rated_cell_basic(findings, rid, dim, v):
        return
    if t and not t["abstain"]:
        _check_tagged(findings, case, rid, dim, v, t, coded, cfg, adjs, (a or {}).get("system_level_rationale") or "")
        return
    if v is None and t and t["abstain"]:
        reason = t["kv"].get("reason")
        if reason not in ABSTAIN_REASONS:
            findings.append(_f("warn", "R-TAG", rid, dim, "abstain tag has an unknown reason %r" % reason))
        return
    if tagged_any and v is not None:
        findings.append(_f("fail", "R-TAG", rid, dim, "rated cell carries no declared-criteria tag"))
        return
    lv, why = ladder.level(dim, coded)
    if v is None:
        findings.append(_f("info", "ABSTAIN-REQUIRED", rid, dim, why) if lv is None else
                        _f("change", "ELIGIBLE", rid, dim, "the candidate ladder permits a candidate (abstention also remains valid)"))
    elif lv is None:
        findings.append(_f("audit", "RATED-MUST-ABSTAIN", rid, dim, "legacy rating where the ladder requires abstention (%s)" % why))
    elif v != lv:
        findings.append(_f("audit", "LADDER-DELTA", rid, dim, "legacy rating differs from the ladder by %+d" % (v - lv)))
    else:
        findings.append(_f("info", "LADDER-OK", rid, dim, "legacy rating equals the ladder"))
    if coded.get("boundary"):
        findings.append(_f("info", "BOUNDARY", rid, dim, "coding depends on a reading the SOP does not settle; needs QC or a recorded adjudication"))


def _check_tagged(findings, case, rid, dim, v, t, coded, cfg, adjs, text=""):
    kv = t["kv"]
    missing = REQUIRED_KEYS[SHORT[dim]] - set(kv)
    if missing:
        findings.append(_f("fail", "R-TAG", rid, dim, "tag lacks fields %s" % sorted(missing)))
        return
    if v is None:
        findings.append(_f("fail", "R-TAG", rid, dim, "a rated tag sits on an abstained cell"))
        return
    if kv["basis"] not in ("U", "T", "N"):
        findings.append(_f("fail", "R-TAG", rid, dim, "basis %r is not U, T or N" % kv["basis"]))
        return
    declared = attrs_from_tag(cfg, rid, dim, t, adjs, case)
    if dim == "meaningfulness":
        _check_me_tag(findings, case, rid, kv, declared, cfg, adjs)
    if dim == "manageability":
        _check_efunc(findings, case, rid, dim, kv, text)
    if dim != "meaningfulness" and kv.get("basis") == "N":
        _check_checklist_audit(findings, rid, dim, kv)
    lv, why = ladder.level(dim, declared)
    if lv is None:
        findings.append(_f("fail", "R-LADDER-ABST", rid, dim, "rating present although the declared criteria require abstention (%s)" % why))
    else:
        if v != lv:
            findings.append(_f("fail", "R-LADDER", rid, dim, "rating differs from the ladder level of the declared criteria by %+d" % (v - lv)))
        if kv["basis"] != ladder.expected_basis(dim, lv):
            findings.append(_f("fail", "R-BASIS", rid, dim, "declared basis %s does not match the basis %s of level %d" % (kv["basis"], ladder.expected_basis(dim, lv), lv)))
    _audit_attrs(findings, rid, dim, declared, coded)


def _check_efunc(findings, case, rid, dim, kv, text):
    """R2-B: a resource (e=1) must name its function; the informational functions need a quoted record (audit)."""
    efunc = kv.get("efunc", "none")
    if _flag(kv, "e"):
        if efunc not in ladder.EFUNC:
            findings.append(_f("fail", "R-EFUNC", rid, dim, "e=1 requires efunc=%s (declared: %r)" % ("|".join(ladder.EFUNC), efunc)))
            return
        if efunc in ladder.EFUNC_INFORMATIONAL:
            if len(QUOTE_RE.findall(text)) < 2 or not UR_RE.search(text):
                findings.append(_f("warn", "R-R2B-CITE", rid, dim,
                                   "efunc=%s should quote the DR clause and the UR or evidence wording and name the UR in the rationale" % efunc))
            ur = know_see_table().get((case, rid))
            if ur:
                note = " (a boundary reading in the analyst table)" if (case, rid) in know_see_boundary() else ""
                findings.append(_f("warn", "R-R2B-DEMAND", rid, dim,
                                   "efunc=%s on a cell whose linked %s only asks the user to know, see or understand (SOP line 7: comprehensibility only)%s" % (efunc, ur, note)))
    elif efunc not in ("none", "", None):
        findings.append(_f("fail", "R-EFUNC", rid, dim, "efunc=%s declared but e=0" % efunc))


def _check_checklist_audit(findings, rid, dim, kv):
    """R3.3 (audit recommendation only): list the checked items of a documented absence."""
    want = ladder.FULL_CHECK[dim]
    got = set(_letters(kv.get("checked"), want))
    if got < want:
        findings.append(_f("warn", "R-CHECKED-AUDIT", rid, dim,
                           "level-2 basis N: checked items %s are missing from the recommended list" % sorted(want - got)))


def _check_me_tag(findings, case, rid, kv, declared, cfg, adjs):
    dim = "meaningfulness"
    d = cfg["drs"][rid]
    ids = _ids(kv)
    goal = [e for e in ids if cfg["evidence"].get(e, {}).get("me_eligible")]
    if not goal:
        findings.append(_f("fail", "R-ME-GOAL", rid, dim, "rated but cites no goal_value evidence (cited: %s)" % ids))
    bad = [e for e in goal if e not in d["allowed_goal_evidence"]]
    if bad:
        findings.append(_f("fail", "R-ME-LINK", rid, dim, "goal evidence %s is not in the DR's allowed set" % bad))
    if declared["tier"] != tier_for(cfg, rid):
        findings.append(_f("fail", "R-ME-TIER", rid, dim, "declared tier %s differs from the configured tier %s" % (declared["tier"], tier_for(cfg, rid))))
    if kv.get("link") in ("P", "X"):
        findings.append(_f("fail", "R-ME-RES", rid, dim, "a rated tag must carry a resolved link (R or E); P and X are resolved only by a researcher record"))
    if kv.get("adj", "none") not in ("", "none") and not declared["adjudicated"]:
        findings.append(_f("fail", "R-ME-RES", rid, dim, "declares record %r but no matching researcher ruling exists" % kv.get("adj")))
    rec = ruling(adjs, case, rid)
    if rec and rec.get("decision") == "rate" and rec.get("resolved_link") != kv.get("link") and kv.get("adj") == rec.get("record_id"):
        findings.append(_f("fail", "R-ME-RES", rid, dim, "declared link %s differs from the ruled link %s" % (kv.get("link"), rec.get("resolved_link"))))


def _audit_attrs(findings, rid, dim, declared, coded):
    keys = {"comprehensibility": ("main", "e", "central", "verified", "open_dep", "hyp_only"),
            "manageability": ("types", "auto_d", "e", "narrow", "verified", "open_dep", "hyp_only"),
            "meaningfulness": ("link", "verified", "open_dep")}[dim]
    diff = []
    for k in keys:
        x, y = declared.get(k), coded.get(k)
        if isinstance(x, list) or isinstance(y, list):
            x, y = sorted(x or []), sorted(y or [])
        if x != y:
            diff.append((k, x, y))
    if diff:
        findings.append(_f("warn", "R-AUDIT", rid, dim, "declared criteria differ from the analyst coding: %s" % diff))


def cell_table(output, case, adjs=None):
    """Per cell status for G3 assessability. Abstained cells expose only eligibility, never a level."""
    coding, cfg = load_coding(case), load_cfg(case)
    adjs = load_adjudications() if adjs is None else adjs
    rows = []
    for a in output["assessments"]:
        rid = a["requirement_id"]
        for dim in DIMS:
            v = a["ratings"][dim]
            coded = attrs_from_coding(coding, cfg, rid, dim, adjs, case)
            lv, why = ladder.level(dim, coded)
            if v is None:
                status = "eligible" if lv is not None else ("needs_adjudication" if why.endswith(UNRESOLVED_SUFFIXES) else "abstain_required")
                delta = None
            elif lv is None:
                status, delta = "rated_must_abstain", None
            else:
                delta = v - lv
                status = "conforms" if delta == 0 else ("calibrate" if abs(delta) == 1 else "off")
            rows.append({"case": case, "dr": rid, "dim": SHORT[dim], "current": "abstain" if v is None else "rated",
                         "status": status, "delta": delta, "boundary": bool(coded.get("boundary")),
                         "depends_on": list(coded.get("depends_on") or []),
                         "reason": why if (v is None or lv is None) else ""})
    return rows


def signature(dim, attrs):
    """Every ladder-relevant attribute, so equal signatures must give equal levels."""
    if dim == "comprehensibility":
        return (len(set(attrs["main"])), bool(attrs["e"]), bool(attrs["central"]), bool(attrs["verified"]), bool(attrs["open_dep"]),
                bool(attrs["hyp_only"]), bool(attrs["u_ids"]), ladder.absence_documented(attrs))
    if dim == "manageability":
        return (len(set(attrs["types"])), bool(attrs["auto_d"]), bool(attrs["e"]), bool(attrs["narrow"]), bool(attrs["verified"]),
                bool(attrs["open_dep"]), bool(attrs["hyp_only"]), bool(attrs["u_ids"]), ladder.absence_documented(attrs))
    return (attrs.get("tier"), attrs.get("link"), bool(attrs.get("verified")), bool(attrs.get("open_dep")), bool(attrs.get("adjudicated")))


def equivalence_groups(runs, adjs=None):
    """runs: list of (case, output). Group cells with identical ladder-relevant attributes across cases."""
    groups = {}
    adjs = load_adjudications() if adjs is None else adjs
    for case, out in runs:
        coding, cfg = load_coding(case), load_cfg(case)
        for a in out["assessments"]:
            rid = a["requirement_id"]
            for dim in DIMS:
                attrs = attrs_from_coding(coding, cfg, rid, dim, adjs, case)
                if dim == "meaningfulness" and attrs["link"] is None:
                    continue
                groups.setdefault((dim, signature(dim, attrs)), []).append((case, rid, a["ratings"][dim]))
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
    print(json.dumps(summarize(check_output(_jl(a.output), a.case)), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
