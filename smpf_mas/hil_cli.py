"""Read-only human-intervention tooling (P1): triage and decision package of a run's latest Gate report.

  python -B -m smpf_mas.hil_cli triage RUN_DIR [--gate G2]
  python -B -m smpf_mas.hil_cli decision-package RUN_DIR [--gate G2] [--out FILE]

Opens memory.sqlite with mode=ro (no access rows, safe on a live run). Writes nothing to the run;
decides, waives and accepts nothing. Levels are workflow labels only (SMPF methodology untouched).
"""
from __future__ import annotations

import argparse
import collections
import json
import sys
from pathlib import Path

from . import authority, decision_package
from .qc_consistency import ReadOnlyView


def _latest_report(view, gate):
    gates = [gate] if gate else ["G4", "G3", "G2", "G1"]
    for g in gates:
        if view.latest_version(f"gate/{g}/report"):
            return g, view.get(f"gate/{g}/report")
    return None, None


def triage_report(run_dir, gate=None) -> dict:
    view = ReadOnlyView(run_dir)
    try:
        g, rep = _latest_report(view, gate)
        if rep is None:
            return {"gate": None, "issues": []}
        rows = authority.triage_all(rep["issues"])
        out = [{"issue_id": i["issue_id"], "code": i["code"], "subject": i["subject"],
                "resolution": i["resolution"], **t} for i, t in zip(rep["issues"], rows)]
        open_ = [o for o in out if o["resolution"] == "open"]
        return {"gate": g, "attempt": rep["attempt"], "decision": rep["decision"],
                "table_version": authority.table_version(),
                "open_by_level": dict(collections.Counter(str(o["level"]) for o in open_)), "issues": out}
    finally:
        view.close()


def build(run_dir, gate=None) -> dict:
    view = ReadOnlyView(run_dir)
    try:
        g, rep = _latest_report(view, gate)
        if rep is None:
            return {}
        qc = [view.get(f"gate/{g}/semantic_qc", v) for v in range(1, (view.latest_version(f"gate/{g}/semantic_qc") or 0) + 1)]
        decisions = view.get("human/decisions") or []
        waivers = view.get("workflow/waivers") or {}
        return decision_package.build_package(rep, [q for q in qc if q], decisions, waivers)
    finally:
        view.close()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="smpf_mas.hil_cli")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("triage", "decision-package"):
        p = sub.add_parser(name)
        p.add_argument("run_dir")
        p.add_argument("--gate", choices=["G1", "G2", "G3", "G4"])
        if name == "decision-package":
            p.add_argument("--out")
    a = ap.parse_args(argv)
    res = triage_report(a.run_dir, a.gate) if a.cmd == "triage" else build(a.run_dir, a.gate)
    text = json.dumps(res, ensure_ascii=False, indent=2)
    if getattr(a, "out", None):
        Path(a.out).write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
