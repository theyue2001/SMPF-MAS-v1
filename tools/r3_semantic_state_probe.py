#!/usr/bin/env python
"""Read-only PROTOTYPE for the C-8 proposal (2026-12-02, DEVELOPMENT): semantic issue states over a revision chain.

Not engine code and not a rule. It reads the JSON written by tools/r3_dr_diff.py (every stage-2 version of named DRs /
DR pairs) and computes, per subject and version, the semantic state the C-8 proposal describes:
  DR    (assumption class bucket, effective materiality as the engine derives it, mandatory tags, evidence fingerprint)
  pair  (conflict severity, roof correlation)
and the two proposed triggers, so the regression expectation of the proposal can be checked against the live build9 /
build10 histories:
  S1  an AUTOMATIC revision returns a subject to an earlier, non-adjacent semantic state in which that subject was
      blocked (approximation: the subject was named by the issue keys of the next version's revision scope), with the
      evidence fingerprint unchanged (it is part of the state);
  S2  an AUTOMATIC revision recreates the semantic state that a PERSON's return named (the subjects of the issue keys of
      a person-origin version's scope, read with the R04 subject rule: roof:A~B names A, B and the pair).
Origins are given on the command line from the run's execution log (which decision produced each version).

    python tools/r3_semantic_state_probe.py --diff <r3_dr_diff json> --origins 1:initial 2:auto 3:person ... --out <json>
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

UNRESOLVED = ("assumption_to_validate", "no_need_basis_or_material_risk")
TAG_CATS = {"safety", "privacy", "accessibility"}


def dr_state(x: dict) -> dict:
    a = x.get("r3_assumption") or {}
    tags = sorted({t.get("category") for t in x.get("mandatory_review_tags") or []} & TAG_CATS)
    cls = a.get("assumption_class")
    return {"class": "unresolved" if cls in UNRESOLVED else ("resolved" if cls else "missing"),
            "material_effective": bool(a.get("material") is True or (tags and cls in UNRESOLVED)),
            "tags": tags,
            "evidence": {"dr": sorted(x.get("evidence_ids") or []),
                         "support": sorted(a.get("supporting_evidence_ids") or []),
                         "counter": sorted(a.get("counterevidence_ids") or [])}}


def pair_state(p: dict) -> dict:
    c = [x for x in p.get("dr_conflicts") or [] if x.get("relation_type") == "conflict"]
    return {"severity": c[0].get("severity") if c else None,
            "roof": sorted(r.get("correlation") for r in p.get("roof") or [])}


def named_subjects(scope: dict | None) -> set:
    out = set()
    for k in (scope or {}).get("issue_keys") or []:
        subj = (k.split(":", 2) + ["", ""])[2]
        if subj.startswith("roof:") and "~" in subj:
            a, _, b = subj[5:].partition("~")
            out |= {a, b, f"{a}~{b}"}
        else:
            out.add(subj)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--diff", required=True)
    ap.add_argument("--origins", nargs="+", required=True, help="version:origin, origin in initial / auto / person")
    ap.add_argument("--last-blocked", nargs="*", default=[], help="subjects blocked at the latest version (open request)")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    d = json.loads(Path(a.diff).read_text(encoding="utf-8"))
    origin = {int(v): o for v, o in (x.split(":", 1) for x in a.origins)}
    vers = d["versions"]
    states = {v["version"]: {**{k: dr_state(x) for k, x in v["drs"].items()},
                             **{k: pair_state(p) for k, p in v["pairs"].items()}} for v in vers}
    order = [v["version"] for v in vers]
    blocked = {}  # version -> subjects blocked at that version (named by the next version's scope)
    for i, v in enumerate(vers):
        blocked[v["version"]] = named_subjects(vers[i + 1].get("r3_revision_scope")) if i + 1 < len(vers) \
            else set(a.last_blocked)
    rejected = {}  # subject -> [(version of the rejected state, state)]
    rows, first = [], {}
    for i, ver in enumerate(order):
        sc = vers[i].get("r3_revision_scope")
        if origin.get(ver) == "person" and i > 0:
            for s in named_subjects(sc):
                if s in states[order[i - 1]]:
                    rejected.setdefault(s, []).append((order[i - 1], states[order[i - 1]][s]))
        for s, st in states[ver].items():
            prev = states[order[i - 1]][s] if i else None
            changed = i > 0 and st != prev
            earlier = [u for u in order[:max(i - 1, 0)] if states[u][s] == st and s in blocked[u]]
            s1 = origin.get(ver) == "auto" and changed and bool(earlier)
            rej = [u for u, x in rejected.get(s, []) if x == st]
            s2 = origin.get(ver) == "auto" and changed and bool(rej)
            rows.append({"version": ver, "origin": origin.get(ver), "subject": s, "state": st, "changed": changed,
                         "S1_semantic_cycle": s1, "S1_equals_versions": earlier if s1 else [],
                         "S2_rejected_state_recurrence": s2, "S2_rejected_at_versions": rej if s2 else []})
            for trig, hit in (("S1", s1), ("S2", s2)):
                if hit:
                    first.setdefault(trig, {}).setdefault(s, ver)
    out = {"tool": "r3_semantic_state_probe", "status": "proposal prototype (C-8), not engine code, not a rule",
           "source": a.diff, "origins": origin, "first_detection": first, "rows": rows}
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    for r in rows:
        st = r["state"]
        brief = (f"{st['class']}/material={st['material_effective']}/tags={','.join(st['tags'])}" if "class" in st
                 else f"severity={st['severity']}/roof={','.join(st['roof'])}")
        flags = " ".join(f for f, k in (("S1", "S1_semantic_cycle"), ("S2", "S2_rejected_state_recurrence")) if r[k])
        print(f"v{r['version']} {r['origin']:7s} {r['subject']:10s} {brief:48s} {flags}")
    print("first detection:", json.dumps(first))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
