#!/usr/bin/env python
"""Read-only shadow G2 check with THIS repository's engine on a throwaway copy of a run (DEVELOPMENT).

Why (2026-12-02): build9 / build10 B1 runs live in sealed execution packages that carry the engine copy they were built
with (0.22.0 / 0.23.0); their in-package sessions advance with that copy. The deterministic G2 check of the current
engine is computed here on a copy, never on the run: `QualityChecker.probe("G2")` writes no memory version and no log
event, and the copy is deleted afterwards. The output lists the issues the current engine would raise next to the open
request's issues (if any), so a check the package engine lacks (0.22.1 C-5b, 0.23.0 C-6b) is visible. Nothing here
decides, waives or writes anything into the run.

    python tools/r3_shadow_g2.py --run <run_dir> --out <json> [--work <scratch dir>]
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from smpf_mas import ENGINE_VERSION  # noqa: E402
from smpf_mas.agents.quality import QualityChecker  # noqa: E402
from smpf_mas.runs import open_run  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--run", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--work", default=None, help="parent folder for the throwaway copy (default: system temp)")
    a = ap.parse_args(argv)
    src = Path(a.run).resolve()
    work = Path(tempfile.mkdtemp(prefix="r3shadow_", dir=a.work))
    copy = work / src.name
    try:
        shutil.copytree(src, copy, symlinks=True)
        run = open_run(copy)
        try:
            summ = run.summary()
            rep = QualityChecker(run.ctx).probe("G2")
            reqs = [r for r in run.requests() if r.get("gate_id") == "G2"]
        finally:
            run.ctx.memory.close()
    finally:
        shutil.rmtree(work, ignore_errors=True)
    issues = [{"code": i["code"], "subject": i["subject"], "severity": i["severity"],
               "waivable": i.get("waivable"), "message": (i.get("message") or "")[:400]} for i in rep["issues"]]
    nonw = [i for i in issues if not i["waivable"] and i["severity"] != "info"]  # info never reaches a request
    open_req = reqs[-1] if reqs else None
    req_keys = {(i["code"], i["subject"]) for i in (open_req or {}).get("issues", [])}
    shadow_keys = {(i["code"], i["subject"]) for i in issues if i["severity"] != "info"}
    out = {"tool": "r3_shadow_g2", "engine_version": ENGINE_VERSION, "run_dir": str(src),
           "note": "deterministic G2 probe on a deleted copy; semantic QC is not part of the probe; nothing written "
                   "into the run",
           "run_phase": summ.get("phase"), "run_status": summ.get("status"),
           "probe_decision": rep.get("decision"),
           "issue_count": len(issues), "non_waivable": nonw, "issues": issues,
           "codes": dict(Counter(i["code"] for i in issues)),
           "open_request": None if not open_req else {
               "request_id": open_req["request_id"], "status": open_req["status"],
               "engine_codes": dict(Counter(i["code"] for i in open_req["issues"])),
               "non_waivable": [{"issue_id": i["issue_id"], "code": i["code"], "subject": i["subject"]}
                                for i in open_req["issues"] if not i.get("waivable")]},
           "only_in_shadow": sorted(f"{c} {s}" for c, s in shadow_keys - req_keys
                                    if not c.startswith("SEMANTIC_QC")),
           "only_in_request": sorted(f"{c} {s}" for c, s in req_keys - shadow_keys
                                     if not c.startswith("SEMANTIC_QC"))}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("engine_version", "run_phase", "run_status", "probe_decision",
                                          "issue_count", "only_in_shadow", "only_in_request")}
                     | {"non_waivable": [f"{i['code']} {i['subject']}" for i in nonw]}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
