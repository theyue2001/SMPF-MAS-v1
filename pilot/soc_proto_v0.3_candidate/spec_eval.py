"""Evaluates the machine-readable ladder written in protocol_v0.3_candidate.json ("ladder_spec").

The protocol JSON is the documented source of the anchors. ladder.py is an independent implementation.
The tests compare the two on an exhaustive grid of attribute combinations, so a typo or a drift in either
shows up as a mismatch (rating-anchor consistency).

Rule syntax: the first rule whose "if" conditions all hold gives the result. A condition value is a bool, an
int, a string, a list (any of) or ">=k" / "<=k" for integer features.
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))


def load_protocol():
    with open(os.path.join(HERE, "protocol_v0.3_candidate.json"), encoding="utf-8") as f:
        return json.load(f)


def features(dim, a):
    if dim == "comprehensibility":
        n = len(set(a.get("main") or []))
        return {"hyp_only": bool(a.get("hyp_only")), "abstain_declared": bool(a.get("abstain_reason")), "n_main": n,
                "e": bool(a.get("e")), "central_and_verified": bool(a.get("central") and a.get("verified")),
                "open_dep": bool(a.get("open_dep")), "has_u": bool(a.get("u_ids")),
                "documented": bool(a.get("core_specific") and a.get("checked_all"))}
    if dim == "manageability":
        return {"hyp_only": bool(a.get("hyp_only")), "abstain_declared": bool(a.get("abstain_reason")),
                "n_types": len(set(a.get("types") or [])), "auto_d": bool(a.get("auto_d")), "e": bool(a.get("e")),
                "narrow_or_unverified": bool(a.get("narrow") or not a.get("verified")), "open_dep": bool(a.get("open_dep")),
                "has_u": bool(a.get("u_ids")), "documented": bool(a.get("core_specific") and a.get("checked_all"))}
    tier = a.get("tier")
    link = a.get("link")
    return {"tier": "none" if tier in (None, "none") else tier, "link": "none" if link is None else link,
            "verified": bool(a.get("verified")), "open_dep": bool(a.get("open_dep")), "adjudicated": bool(a.get("adjudicated"))}


def _holds(want, have):
    if isinstance(want, list):
        return have in want
    if isinstance(want, str) and want[:2] in (">=", "<="):
        k = int(want[2:])
        return have >= k if want.startswith(">=") else have <= k
    return have == want


def evaluate(rules, feats):
    for r in rules:
        if all(_holds(want, feats[k]) for k, want in r["if"].items()):
            return r["then"]["level"], r["then"]["reason"]
    raise AssertionError("no rule matched %r" % (feats,))


def level_from_spec(spec, dim, attrs):
    return evaluate(spec[dim]["rules"], features(dim, attrs))
