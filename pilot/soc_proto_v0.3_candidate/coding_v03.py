"""Analyst coding of design characteristics for the v0.3-candidate protocol (read-only on case data).

Starting point: the v0.2 analyst coding (imported, not modified). Every difference is an explicit, auditable
patch listed in ``changes_from_v02`` inside the generated JSON. Added per cell: ``core_specific`` and
``checked_all`` (the N-gate inputs of refinement R3) and ``depends_on`` (the pending refinements the cell's
level depends on, so the researcher can see which cells change if a refinement is declined).

LIMITS: analyst coding made AFTER the candidate outputs had been seen. It is not independent, not approved
and not a rating. Writes coding_v03_C.json and coding_v03_D.json.
"""
import copy
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PILOT = os.path.dirname(HERE)
V01 = os.path.join(PILOT, "soc_proto_v0.1")
V02 = os.path.join(PILOT, "soc_proto_v0.2_proposal")
sys.path.insert(0, V02)
import coding_v02 as v02  # noqa: E402  (import has no side effects; build() runs only from __main__)

# (case, dr, dim, {field: new value}, ref, why)
PATCHES = [
    ("C", "DR06", "M", {"e": False, "depends_on": ["R2"],
                        "note": "the reason shown is explanation content (a comprehensibility example in the SOP); no choice, adjustment, refusal, recovery or access path"},
     "R2", "resource means access, not explanation"),
    ("C", "DR07", "M", {"e": False, "depends_on": ["R2"],
                        "note": "the data-source block is explanation content; no access path to the data itself"},
     "R2", "resource means access, not explanation"),
    ("C", "DR08", "M", {"e": False, "depends_on": ["R2"],
                        "note": "the weekly page displays a gap (state content, C-a); no adjustment mechanism or access path stated"},
     "R2", "resource means access, not state display"),
    ("C", "DR12", "M", {"e": False, "depends_on": ["R2"],
                        "note": "the announcement of tonight's reminder time is advance notice (C-c); no choice or control"},
     "R2", "resource means access, not announcement"),
    ("C", "DR13", "C", {"core_specific": False,
                        "note": "the whole core (single settings page and entry points) is labelled a provisional design assumption; only the verification outcome remains; the absence of items cannot be documented (R3)"},
     "R3", "N-gate: no established, specific core text"),
    ("C", "DR09", "Me", {"depends_on": ["R1"],
                         "note": "partial link: only the weekly cadence of E09/E10 is realized; progress against the target is DR08's; unresolved by the researcher; the ladder assigns no level to a partial link"},
     "R1", "no mechanical level for a partial link"),
    ("D", "DR01", "M", {"e": False, "boundary": True, "depends_on": ["R2"],
                        "note": "the preview is advance notice (C-c); 'cannot complete sharing before the list is shown' is a process condition; refusal is implied, not written"},
     "R2", "resource means access, not preview content"),
    ("D", "DR05", "M", {"e": False, "depends_on": ["R2"], "note": "explanation content, not an access resource"}, "R2", "resource means access"),
    ("D", "DR06", "M", {"e": False, "depends_on": ["R2"], "note": "chart-reading aids are explanation content, not an access resource"}, "R2", "resource means access"),
    ("D", "DR07", "M", {"e": False, "depends_on": ["R2"], "note": "one-sentence conclusion is additional content, not an access resource"}, "R2", "resource means access"),
    ("D", "DR09", "M", {"e": False, "depends_on": ["R2"], "note": "a computed comparison is content, not an access resource"}, "R2", "resource means access"),
    ("D", "DR08", "M", {"depends_on": ["R2"],
                        "note": "explicit access requirement: the detailed data stay reachable from the summary page or through a single entry"},
     "R2", "access resource kept"),
]


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def build_code():
    code = copy.deepcopy(v02.CODE)
    changes = []
    for case in code:
        for rid, cells in code[case].items():
            for key in ("C", "M", "Me"):
                cells[key].setdefault("depends_on", [])
                if key != "Me":
                    cells[key].setdefault("core_specific", True)
                    cells[key].setdefault("checked_all", True)
    for case, rid, key, fields, ref, why in PATCHES:
        cell = code[case][rid][key]
        for k, new in fields.items():
            old = cell.get(k)
            if old != new:
                changes.append({"case": case, "dr": rid, "dim": key, "field": k, "from": old, "to": new, "ref": ref, "why": why})
            cell[k] = new
    return code, changes


def build(case):
    cfg_path = os.path.join(V01, f"case_config_{case}.json")
    with open(cfg_path, encoding="utf-8") as f:
        cfg = json.load(f)
    code, changes = build_code()
    out = {"case": case, "protocol": "SOC-PROTO v0.3-candidate (conditionally approved for pilot use only; not frozen)",
           "coding_note": "analyst coding made after candidate outputs were seen; not independent; not a rating",
           "v0.1_config_sha256": sha(cfg_path),
           "v0.2_coding_sha256": sha(os.path.join(V02, f"coding_v02_{case}.json")),
           "evidence_notes": v02.EVIDENCE_NOTES[case], "open_decisions": v02.OPEN_DECISIONS[case],
           "changes_from_v02": [c for c in changes if c["case"] == case], "drs": {}}
    for rid, d in code[case].items():
        assert rid in cfg["drs"], rid
        out["drs"][rid] = {"C": d["C"], "M": d["M"], "Me": d["Me"], "hypothesis_elements": d["hyp"]}
        for key in ("C", "M"):
            for e in d[key]["u_ids"]:
                assert cfg["evidence"][e]["class"] not in ("observation", "recollection_nonindependent"), (case, rid, key, e)
    assert not (set(cfg["drs"]) - set(out["drs"]))
    with open(os.path.join(HERE, f"coding_v03_{case}.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    return out


if __name__ == "__main__":
    for c in "CD":
        o = build(c)
        print(c, "coded", len(o["drs"]), "DRs;", len(o["changes_from_v02"]), "field changes from v0.2")
