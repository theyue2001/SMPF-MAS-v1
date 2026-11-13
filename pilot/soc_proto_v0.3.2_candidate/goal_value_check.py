"""SOC-PROTO v0.3.2-candidate: per-item goal_value record checker (read-only, deterministic, no LLM, no network).

STATUS: CANDIDATE. Local implementation of the researcher's round-45 decisions (D1 = option B, D2 = maintain). Not
validated, not frozen, not applied to any live case. It writes nothing; every function returns data and main() prints it.

What it does
- validates goal_value_records_<case>.json (rules GV-*, listed in protocol_v0.3.2_candidate.json);
- recomputes, under the v0.3.2 rule, which DRs of Case C can reach a goal_value item (meaningfulness accessibility) and
  compares the 39 D3-B cells with pilot/soc_method_review_r43/classification_r43.json (must be 0 cells changed);
- computes the what-if accessibility if the researcher adjudicated E01 and E04 (and E19) as goal_value. This is NOT
  adopted and is accessibility only, never a rating;
- reproduces the "other reading" levels of the D2 interpretation register with ladder_v031.level().

It assigns no rating. Ratings quoted here come from the D3-B record through classification_r43.json.
"""
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PILOT = os.path.dirname(HERE)
ROOT = os.path.dirname(PILOT)
V031 = os.path.join(PILOT, "soc_proto_v0.3.1_candidate")
R43 = os.path.join(PILOT, "soc_method_review_r43")
for _p in (V031, R43):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import check_v031  # noqa: E402  (read-only helpers: adjudication records, ruling())
import ladder_v031 as ladder  # noqa: E402
import review_r43  # noqa: E402  (read-only: reach of each DR from the D3-B packet)

FIXTURES = {"C": os.path.join(ROOT, "data", "cases", "SYN_C_SLEEP_COMPLETE_V2.json"),
            "D": os.path.join(ROOT, "data", "cases", "SYN_D_ACTIVITY_COMPLETE_V2.json")}
PROTOCOL = os.path.join(HERE, "protocol_v0.3.2_candidate.json")
CLASSIFICATION = os.path.join(R43, "classification_r43.json")
ANALYSIS = os.path.join(PILOT, "d3b", "ANALYSIS_R42.json")

STATES = ("goal", "value", "importance", "reflective_engagement", "none")
STATES_EXPLICIT = STATES[:4]
JUDGEMENTS = ("goal_value", "not_goal_value", "unadjudicated")
PROPOSERS = ("analyst", "rater")
STATEMENT_TYPES = ("goal", "value", "importance", "reflective_engagement", "wish_for_mechanism", "wish_with_implied_intent",
                   "recollection_with_implied_intent", "preference", "emotion", "difficulty", "observation", "recollection",
                   "researcher_inference", "context_field", "withdrawn_consent", "other")
NON_USER_STATEMENT_TYPES = ("researcher_inference", "context_field", "withdrawn_consent")
NON_USER_EVIDENCE_TYPES = ("researcher_inference",)
# classes the A2 wording lists as "not goal_value" (preference, emotion, difficulty, observation, recollection)
A2_CLASSES = ("mechanism_preference", "information_preference", "emotion", "difficulty_or_question", "observation",
              "recollection_nonindependent")
REQUIRED = ("case", "evidence_id", "quote", "source_class", "statement_type", "explicitly_states", "judgement", "reason",
            "proposed_by", "adjudication", "a2_listed_category")
ADJ_REQUIRED = ("record_id", "date", "decided_by", "verbatim_text", "judgement")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
RULES = ("GV-FIELDS", "GV-QUOTE", "GV-CLASS", "GV-REASON", "GV-GOAL-STATES", "GV-A2-ADJ", "GV-NONUSER", "GV-UNADJ",
         "GV-ADJ-FORM", "GV-DUP", "GV-COVERAGE", "GV-STATE-MISMATCH")
DIM_LONG = {"C": "comprehensibility", "M": "manageability", "Me": "meaningfulness"}


def _jl(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def sha256(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def load_records(case):
    return _jl(os.path.join(HERE, "goal_value_records_%s.json" % case))


def fixture_evidence(case):
    """{evidence_id: fixture item} from the case data (the original evidence text)."""
    return {e["evidence_id"]: e for e in _jl(FIXTURES[case])["original_evidence"]}


def _f(level, rule, ev, msg):
    return {"level": level, "rule": rule, "evidence_id": ev, "message": msg}


def validate_record(rec, case, fix=None, cfg=None):
    """Findings for one record. `fix` and `cfg` default to the case fixture and the v0.1 case config."""
    fix = fix if fix is not None else fixture_evidence(case)
    cfg = cfg if cfg is not None else check_v031.load_cfg(case)
    ev = rec.get("evidence_id") if isinstance(rec, dict) else None
    out = []
    if not isinstance(rec, dict):
        return [_f("fail", "GV-FIELDS", ev, "record is not an object")]
    missing = [k for k in REQUIRED if k not in rec]
    if missing:
        return [_f("fail", "GV-FIELDS", ev, "missing fields: " + ", ".join(missing))]
    bad = []
    if rec["case"] != case:
        bad.append("case")
    if rec["explicitly_states"] not in STATES:
        bad.append("explicitly_states")
    if rec["judgement"] not in JUDGEMENTS:
        bad.append("judgement")
    if rec["proposed_by"] not in PROPOSERS:
        bad.append("proposed_by")
    if rec["statement_type"] not in STATEMENT_TYPES:
        bad.append("statement_type")
    if not isinstance(rec["a2_listed_category"], bool):
        bad.append("a2_listed_category")
    for k in ("evidence_id", "quote", "source_class", "reason"):
        if not isinstance(rec[k], str):
            bad.append(k)
    if rec["adjudication"] is not None and not isinstance(rec["adjudication"], dict):
        bad.append("adjudication")
    if bad:
        return [_f("fail", "GV-FIELDS", ev, "invalid values: " + ", ".join(bad))]

    # GV-QUOTE: the evidence exists and the quote equals the original evidence text
    item = fix.get(ev)
    if item is None:
        out.append(_f("fail", "GV-QUOTE", ev, "evidence id is not in the case data"))
    elif rec["quote"] != item["text"]:
        out.append(_f("fail", "GV-QUOTE", ev, "quote is not verbatim equal to the case evidence text"))
    # GV-CLASS: the class equals the case config class; for items outside the config, the case data evidence type
    if ev in cfg["evidence"]:
        want = cfg["evidence"][ev]["class"]
    else:
        want = item["evidence_type"] if item else None
    if want is None or rec["source_class"] != want:
        out.append(_f("fail", "GV-CLASS", ev, "source_class %r != expected %r" % (rec["source_class"], want)))
    if rec["source_class"] in A2_CLASSES and not rec["a2_listed_category"]:
        out.append(_f("fail", "GV-CLASS", ev, "class %s is in the A2 list, so a2_listed_category must be true" % rec["source_class"]))
    # GV-REASON
    if not rec["reason"].strip():
        out.append(_f("fail", "GV-REASON", ev, "reason is empty"))
    gv = rec["judgement"] == "goal_value"
    # GV-GOAL-STATES
    if gv and rec["explicitly_states"] == "none":
        out.append(_f("fail", "GV-GOAL-STATES", ev, "goal_value needs explicitly_states other than none"))
    if rec["explicitly_states"] in STATES_EXPLICIT and not gv:
        out.append(_f("warn", "GV-STATE-MISMATCH", ev, "explicitly_states is %s but the judgement is not goal_value" % rec["explicitly_states"]))
    # GV-A2-ADJ: an item the A2 wording lists becomes goal_value only through a researcher ruling
    if gv and rec["a2_listed_category"] and rec["adjudication"] is None:
        out.append(_f("fail", "GV-A2-ADJ", ev, "an A2-listed item can be goal_value only with a researcher adjudication"))
    # GV-NONUSER: researcher inference, context fields and withdrawn consent are never user statements
    if gv:
        why = []
        if rec["statement_type"] in NON_USER_STATEMENT_TYPES:
            why.append("statement_type " + rec["statement_type"])
        if item is not None and item.get("evidence_type") in NON_USER_EVIDENCE_TYPES:
            why.append("case evidence_type " + item["evidence_type"])
        if item is not None and item.get("consent_status") != "approved_for_processing":
            why.append("consent_status " + str(item.get("consent_status")))
        if why:
            out.append(_f("fail", "GV-NONUSER", ev, "not a usable user statement: " + "; ".join(why)))
    # GV-UNADJ: unadjudicated has no ruling, states its candidate reading and is never an anchor
    if rec["judgement"] == "unadjudicated":
        if rec["adjudication"] is not None:
            out.append(_f("fail", "GV-UNADJ", ev, "an adjudicated record cannot stay unadjudicated"))
        if not str(rec.get("candidate_reading", "")).strip():
            out.append(_f("fail", "GV-UNADJ", ev, "unadjudicated needs a candidate_reading"))
    # GV-ADJ-FORM
    adj = rec["adjudication"]
    if adj is not None:
        miss = [k for k in ADJ_REQUIRED if not str(adj.get(k, "")).strip()]
        if miss:
            out.append(_f("fail", "GV-ADJ-FORM", ev, "adjudication lacks: " + ", ".join(miss)))
        else:
            if not DATE_RE.match(adj["date"]):
                out.append(_f("fail", "GV-ADJ-FORM", ev, "adjudication date is not YYYY-MM-DD"))
            if adj["decided_by"] != "researcher":
                out.append(_f("fail", "GV-ADJ-FORM", ev, "only a researcher can adjudicate"))
            if adj["judgement"] not in ("goal_value", "not_goal_value") or adj["judgement"] != rec["judgement"]:
                out.append(_f("fail", "GV-ADJ-FORM", ev, "adjudication judgement must be goal_value or not_goal_value and equal the record"))
    return out


def validate(doc, case, fix=None, cfg=None):
    """Findings for a records document, including duplicates and coverage of the config's goal_value items."""
    fix = fix if fix is not None else fixture_evidence(case)
    cfg = cfg if cfg is not None else check_v031.load_cfg(case)
    out, seen = [], {}
    for rec in doc.get("records", []):
        out += validate_record(rec, case, fix, cfg)
        k = rec.get("evidence_id") if isinstance(rec, dict) else None
        seen[k] = seen.get(k, 0) + 1
    for k, n in seen.items():
        if n > 1:
            out.append(_f("fail", "GV-DUP", k, "%d records for one evidence item" % n))
    gv = {r["evidence_id"] for r in doc.get("records", []) if isinstance(r, dict) and r.get("judgement") == "goal_value"}
    for k, v in cfg["evidence"].items():
        if v.get("me_eligible") and k not in gv:
            out.append(_f("fail", "GV-COVERAGE", k, "case config marks it goal_value but no goal_value record exists"))
    return out


def failures(findings):
    return [f for f in findings if f["level"] == "fail"]


def effective_goal_value(doc, case, extra=()):
    """Evidence ids usable as goal_value anchors: valid goal_value records plus `extra` (hypothetical rulings, what-if only).
    `unadjudicated` and `not_goal_value` records are never anchors."""
    bad = failures(validate(doc, case))
    if bad:
        raise ValueError("records do not validate: " + "; ".join("%s %s" % (f["rule"], f["evidence_id"]) for f in bad))
    ids = {r["evidence_id"] for r in doc["records"] if r["judgement"] == "goal_value"}
    return sorted(ids | set(extra))


def reach_rows():
    """Per DR of Case C: the evidence reachable by SOP procedure step 1 (own list plus linked UR sources), from the packet."""
    return review_r43.me_reach(review_r43.load())["rows"]


def accessible_drs(goal_ids):
    """DRs whose reach contains at least one anchor. Accessibility only, not a rating."""
    g = set(goal_ids)
    return [r["dr"] for r in reach_rows() if g & set(r["reach"])]


def me_status(goal_ids):
    """{DR: status} for Case C meaningfulness: assessable | no_goal_value | needs_resolution (an unresolved researcher record)."""
    adjs = check_v031.load_adjudications()
    acc = set(accessible_drs(goal_ids))
    out = {}
    for r in reach_rows():
        dr = r["dr"]
        rec = adjs.get(("C", dr, "Me"))
        if rec is not None and check_v031.ruling(adjs, "C", dr) is None and dr in acc:
            out[dr] = "needs_resolution"
        elif dr in acc:
            out[dr] = "assessable"
        else:
            out[dr] = "no_goal_value"
    return out


def old_status(cell):
    if cell["rating"] is not None:
        return "assessable"
    return cell["abstain_reason"]


def compare_with_r43(doc=None):
    """Under v0.3.2 the 39 D3-B cells of Case C: changed cells vs classification_r43.json (must be none)."""
    doc = doc or load_records("C")
    cls = _jl(CLASSIFICATION)
    status = me_status(effective_goal_value(doc, "C"))
    changed, rows = [], []
    for c in cls["cells"]:
        if c["dim"] == "Me":
            new = status[c["dr"]]
        else:
            new = old_status(c)   # comprehensibility and manageability do not depend on goal_value; v0.3.2 changes neither
        old = old_status(c)
        rows.append({"cell": c["cell"], "old": old, "new": new})
        if new != old:
            changed.append(c["cell"])
    me_rated = sorted(c["dr"] for c in cls["cells"] if c["dim"] == "Me" and c["rating"] is not None)
    return {"cells": len(rows), "cells_changed": len(changed), "changed": changed,
            "goal_value_ids": effective_goal_value(doc, "C"),
            "me_rated_drs_in_record": me_rated,
            "me_ratings_in_record": {c["dr"]: c["rating"] for c in cls["cells"] if c["dim"] == "Me" and c["rating"] is not None},
            "me_assessable_drs_v032": sorted(d for d, s in status.items() if s == "assessable"),
            "me_no_goal_value_v032": sorted(d for d, s in status.items() if s == "no_goal_value"),
            "me_needs_resolution_v032": sorted(d for d, s in status.items() if s == "needs_resolution"),
            "me_abstained_cells": sum(1 for d, s in status.items() if s != "assessable"),
            "all_dimensions_rated_drs": sorted(set(_all_three(cls))),
            "rows": rows}


def _all_three(cls):
    by = {}
    for c in cls["cells"]:
        if c["rating"] is not None:
            by.setdefault(c["dr"], set()).add(c["dim"])
    return [d for d, s in by.items() if s == {"C", "M", "Me"}]


WHAT_IF = {"E01+E04": ("E01", "E04"), "E01+E04+E19": ("E01", "E04", "E19")}


def what_if(doc=None):
    """NOT ADOPTED. DRs that would become accessible if the researcher adjudicated the named unadjudicated items as
    goal_value. Accessibility only: no rating, no approval. Needs a researcher record per item before it means anything."""
    doc = doc or load_records("C")
    base = effective_goal_value(doc, "C")
    now = set(accessible_drs(base))
    out = {}
    for name, ids in WHAT_IF.items():
        gain = sorted(set(accessible_drs(list(base) + list(ids))) - now)
        out[name] = {"what_if_not_adopted": True, "assumes_researcher_adjudication_of": list(ids),
                     "newly_accessible_drs": gain, "count": len(gain), "is_a_rating": False}
    return out


# ---- D2 interpretation register: other-reading levels reproduced by the ladder -------------------------------------
def rater_attrs(cell):
    """Attributes the D3-B rater declared in a cell's tag, mapped to the ladder inputs (as in the R43 tests)."""
    tag = cell["tag"]
    one = lambda k: str(tag.get(k, "0")) == "1"  # noqa: E731
    lst = lambda k: [] if tag.get(k, "-") in ("-", "", "none") else str(tag[k]).split(",")  # noqa: E731
    dim = cell["dim"]
    if dim == "C":
        return {"main": lst("main"), "e": one("e"), "central": one("central"), "verified": one("verified"),
                "open_dep": one("open"), "hyp_only": False, "core_specific": cell["basis"] == "N"}
    if dim == "M":
        return {"types": lst("types"), "e": one("e"), "auto_d": one("auto"), "narrow": one("narrow"),
                "verified": one("verified"), "open_dep": one("open"), "hyp_only": False, "core_specific": cell["basis"] == "N"}
    return {"tier": tag.get("tier"), "link": tag.get("link"), "verified": one("verified"), "open_dep": one("open")}


def register_impacts(protocol=None):
    """For each register item and each listed alternative: the level of the rater's declared attributes (must equal the
    D3-B rating) and the level after the single attribute change. Computed with ladder_v031.level(); nothing is typed in."""
    protocol = protocol or _jl(PROTOCOL)
    cells = {c["cell"]: c for c in _jl(ANALYSIS)["cells"]}
    out = {}
    for item in protocol["interpretation_register"]:
        rows = []
        for alt in item.get("alternatives", []):
            c = cells[alt["cell"]]
            attrs = rater_attrs(c)
            now = ladder.level(DIM_LONG[c["dim"]], attrs)[0]
            attrs.update(alt["change"])
            then = ladder.level(DIM_LONG[c["dim"]], attrs)[0]
            rows.append({"cell": alt["cell"], "rating_in_record": c["rating"], "ladder_now": now, "ladder_alt": then,
                         "change": alt["change"], "differs": then != now})
        out[item["id"]] = {"cells": rows, "cells_changed": sum(1 for r in rows if r["differs"]),
                           "max_abs_delta": max([abs((r["ladder_alt"] or 0) - (r["ladder_now"] or 0)) for r in rows] or [0])}
    return out


def informational_e_cells():
    """D3-B cells whose tag declared e=1 with an informational efunc (R2-B actually used). The record has none."""
    return [c["cell"] for c in _jl(ANALYSIS)["cells"]
            if c["dim"] == "M" and isinstance(c["tag"], dict) and str(c["tag"].get("e", "0")) == "1"
            and c["tag"].get("efunc") in ladder.EFUNC_INFORMATIONAL]


def main():
    doc = load_records("C")
    findings = validate(doc, "C")
    summary = {"records_C": len(doc["records"]), "findings": findings, "fails": len(failures(findings)),
               "record_D": os.path.exists(os.path.join(HERE, "goal_value_records_D.json"))}
    if not summary["fails"]:
        cmp = compare_with_r43(doc)
        cmp.pop("rows")
        summary["compare_with_r43"] = cmp
        summary["what_if"] = what_if(doc)
    summary["register_impacts"] = register_impacts()
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 1 if summary["fails"] else 0


if __name__ == "__main__":
    sys.exit(main())
