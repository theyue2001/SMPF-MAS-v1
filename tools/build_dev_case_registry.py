#!/usr/bin/env python
"""Build configs/development_case_registry.v1.json: the development-case exclusion registry (D09, item 12).

Fingerprints only (smpf_mas/dev_cases.py): no evidence text is written. Sources:
  - every case definition in this repository that development used (synthetic fixtures, data/cases, pilot cases,
    intake examples) and every interview-derived intake bundle found in the SMPF worktrees (all versions, superseded
    ones included);
  - the input hashes and locations of every run (run.json) in the SMPF worktrees and the R3 isolation packages, so a
    case seen only in runs is listed too.
Read-only on every source; local only (nothing is sent anywhere). SMPF_secure is never read.

    python tools/build_dev_case_registry.py [--out configs/development_case_registry.v1.json]
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from smpf_mas import dev_cases  # noqa: E402

HOME = Path.home()
RUN_ROOTS = sorted(glob.glob(str(HOME / "SMPF-MAS-v1*"))) + [str(HOME / "SMPF_R3_ISOLATION_DEV")]
SYNTHETIC = ["07_Pilot_Cases/synthetic_01", "07_Pilot_Cases/synthetic_02", "tests/fixtures/g34/g34_garden",
             "tests/fixtures/g34/g34_library", "00_Data_Intake/examples/synthetic_complete.json",
             "00_Data_Intake/examples/synthetic_intake_incomplete.json"] + \
            sorted(str(p.relative_to(REPO)) for p in (REPO / "data" / "cases").glob("*.json")) + \
            sorted(str(p.relative_to(REPO)) for p in (REPO / "tests" / "fixtures" / "r3_semantic").glob("SYN_*.json"))
INTERVIEW = {  # provenance as registered by the researcher; never relabelled here
    "TEST_G_INTERVIEW15": {"kind": "authentic_course_interview_derived",
                           "provenance": "Authentic course-based interview-derived data, organized and synthesized by "
                                         "the researcher (RD-PROVENANCE-TESTG15-20261123); older files that call it "
                                         "simulated or fictional are superseded"},
    "DEV2_AC_INTERVIEW8": {"kind": "interview_derived_intake",
                           "provenance": "Imported through the intake form and confirmed by the researcher on "
                                         "2026-11-20 (DEV2_AC_INTERVIEW8.intake_confirmation.json); development case"},
}
HISTORICAL = {"case_id": "COURSE_SIX_GROUPS_HISTORICAL", "kind": "historical_course_source",
              "note": "The six course groups listed in 07_Pilot_Cases/六組真實課程案例來源清冊.md are historical sources, "
                      "not converted to case JSON; no fingerprint exists. A candidate derived from them must be checked "
                      "by the researcher by hand.", "input_hashes": [], "evidence_text_sha256": []}
SLEEP_NOTE = ("D09: the sleep case has been tested and is excluded. The development sleep cases in this registry are "
              "SYN_A_SLEEP, SYN_C_SLEEP_COMPLETE and SYN_C_SLEEP_COMPLETE_V2.")


def _sha_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def runs_index() -> dict:
    out = {}
    for root in RUN_ROOTS:
        for dp, dn, fn in os.walk(root):
            dn[:] = [d for d in dn if d not in (".git", "node_modules", "__pycache__")]
            if "run.json" not in fn:
                continue
            try:
                d = json.loads(Path(dp, "run.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            cid = d.get("case_id")
            if not cid:
                continue
            e = out.setdefault(cid, {"input_hashes": set(), "runs": 0, "locations": set()})
            e["runs"] += 1
            if d.get("input_hash"):
                e["input_hashes"].add(d["input_hash"])
            rel = os.path.relpath(dp, HOME).split(os.sep)
            e["locations"].add("~/" + "/".join(rel[:3]))
    return out


def merge(entry: dict, fp: dict, src: str) -> None:
    entry["input_hashes"] = sorted(set(entry.get("input_hashes") or []) | {fp["input_hash"]})
    entry["evidence_text_sha256"] = sorted(set(entry.get("evidence_text_sha256") or []) | set(fp["evidence_text_sha256"]))
    entry["source_sha256"] = sorted(set(entry.get("source_sha256") or []) | set(fp.get("source_sha256") or []))
    if fp.get("form_export_sha256"):
        entry["form_export_sha256s"] = sorted(set(entry.get("form_export_sha256s") or []) | {fp["form_export_sha256"]})
    entry.setdefault("definitions", []).append(src)
    entry["evidence_count_max"] = max(entry.get("evidence_count_max") or 0, fp["evidence_count"])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default=str(REPO / dev_cases.REGISTRY))
    a = ap.parse_args(argv)
    cases: dict[str, dict] = {}
    for rel in SYNTHETIC:
        fp = dev_cases.fingerprint(REPO / rel)
        e = cases.setdefault(fp["case_id"], {"case_id": fp["case_id"], "kind": "synthetic_engineering"})
        merge(e, fp, rel)
    seen_bundles = set()
    for root in RUN_ROOTS:
        for b in sorted(glob.glob(root + "/data/intake/*/*.bundle.json") + glob.glob(root + "/data/intake/*/superseded/*.bundle.json")
                        + glob.glob(root + "/pilot_testing/*/inputs/case/*.bundle.json")):
            p = Path(b)
            h = _sha_file(p)
            if h in seen_bundles:
                continue
            seen_bundles.add(h)
            fp = dev_cases.fingerprint(p)
            info = INTERVIEW.get(fp["case_id"], {"kind": "interview_derived_intake", "provenance": "see its intake record"})
            e = cases.setdefault(fp["case_id"], {"case_id": fp["case_id"], **info})
            merge(e, fp, "~/" + os.path.relpath(b, HOME))
    idx = runs_index()
    for cid, r in idx.items():
        e = cases.setdefault(cid, {"case_id": cid, "kind": "seen_in_runs_only", "evidence_text_sha256": []})
        e["input_hashes"] = sorted(set(e.get("input_hashes") or []) | r["input_hashes"])
        e["runs"] = r["runs"]
        e["run_locations"] = sorted(r["locations"])
    for e in cases.values():
        if e.get("form_export_sha256s") and len(e["form_export_sha256s"]) == 1:
            e["form_export_sha256"] = e["form_export_sha256s"][0]
    reg = {"schema": dev_cases.SCHEMA, "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "generator": "tools/build_dev_case_registry.py", "decision": "D09; prerequisite item 12",
           "privacy": "fingerprints only (SHA-256 of normalized evidence texts, input and source hashes); no evidence "
                      "text, participant data or file content is stored",
           "sleep_case": SLEEP_NOTE, "cases": sorted(cases.values(), key=lambda x: x["case_id"]) + [HISTORICAL]}
    Path(a.out).write_text(json.dumps(reg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"out": a.out, "cases": [(c["case_id"], c["kind"], len(c.get("evidence_text_sha256") or []),
                                                c.get("runs", 0)) for c in reg["cases"]]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
