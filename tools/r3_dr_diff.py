#!/usr/bin/env python
"""Read-only: the named DRs / DR pairs of a run's stage-2 output, every version from a base version to the latest,
taken on a throwaway copy (DEVELOPMENT, 2026-12-02 researcher G2 revisions of build9 / build10).

For each version: the DR text and verification, its r3_assumption (class, material, support, counterevidence,
validation direction), its mandatory review tags, its UR relations, the dr_conflicts / roof records of the named
pairs, the revision scope and revision_log the agent returned, and which items changed against the base. A
description for the report; it judges nothing and writes nothing into the run.

    python tools/r3_dr_diff.py --run <run_dir> --base 4 --drs DR09 DR10 --pairs DR09~DR10 --out <json> [--work <dir>]
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from smpf_mas import ENGINE_VERSION, r3_lifecycle  # noqa: E402
from smpf_mas.agents.quality import QualityChecker  # noqa: E402
from smpf_mas.runs import open_run  # noqa: E402

KEY = "stage2/requirements"


def _dr(env: dict, rid: str) -> dict:
    req = next((r for r in env.get("requirements") or [] if r.get("requirement_id") == rid), None)
    det = next((d for d in env.get("dr_details") or [] if isinstance(d, dict) and d.get("requirement_id") == rid), {})
    if req is None:
        return {"present": False}
    return {"present": True,
            "requirement_text": req.get("requirement_text"), "status": req.get("status"),
            "evidence_ids": req.get("evidence_ids"), "linked_need_ids": req.get("linked_need_ids"),
            "relations": {x.get("need_id"): x.get("strength") for x in req.get("relations") or []
                          if x.get("strength") not in (0, None)},
            "r3_assumption": det.get("r3_assumption"),
            "details_other": {k: v for k, v in det.items() if k not in ("r3_assumption", "requirement_id")},
            "mandatory_review_tags": [t for t in env.get("mandatory_review_tags") or []
                                      if isinstance(t, dict) and t.get("requirement_id") == rid]}


def _pair(env: dict, pair: str) -> dict:
    a, _, b = pair.partition("~")
    s = {a, b}
    return {"dr_conflicts": [c for c in env.get("dr_conflicts") or []
                             if isinstance(c, dict) and {c.get("requirement_a"), c.get("requirement_b")} == s],
            "roof": [r for r in env.get("roof") or []
                     if isinstance(r, dict) and {r.get("requirement_a"), r.get("requirement_b")} == s],
            "roof_screening": [r for r in env.get("roof_screening") or [] if isinstance(r, dict)
                               and set(str(r.get("pair") or "").replace(" ", "").split("~")) == s]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--run", required=True)
    ap.add_argument("--base", type=int, required=True, help="stage2/requirements version the revision started from")
    ap.add_argument("--drs", nargs="*", default=[])
    ap.add_argument("--pairs", nargs="*", default=[])
    ap.add_argument("--out", required=True)
    ap.add_argument("--work", default=None)
    a = ap.parse_args(argv)
    src = Path(a.run).resolve()
    work = Path(tempfile.mkdtemp(prefix="r3drdiff_", dir=a.work))
    try:
        shutil.copytree(src, work / src.name, symlinks=True)
        run = open_run(work / src.name)
        try:
            mem = QualityChecker(run.ctx).mem
            latest = (mem.get_entry(KEY) or {}).get("version") or a.base
            base_env = mem.get(KEY, a.base) or {}
            versions = []
            for v in range(a.base, latest + 1):
                env = mem.get(KEY, v) or {}
                versions.append({
                    "version": v, "content_sha": r3_lifecycle.content_sha(env),
                    "changed_items_vs_base": r3_lifecycle.changed_items("stage2", base_env, env) if v != a.base else [],
                    "r3_revision_scope": env.get("r3_revision_scope"),
                    "revision_log": env.get("revision_log"),
                    "scope_expansion_requests": env.get("scope_expansion_requests"),
                    "drs": {d: _dr(env, d) for d in a.drs},
                    "pairs": {p: _pair(env, p) for p in a.pairs}})
        finally:
            run.ctx.memory.close()
    finally:
        shutil.rmtree(work, ignore_errors=True)
    out = {"tool": "r3_dr_diff", "engine_version": ENGINE_VERSION, "run_dir": str(src), "key": KEY, "base": a.base,
           "latest": latest, "versions": versions}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"base": a.base, "latest": latest,
                      "changed": {x["version"]: x["changed_items_vs_base"] for x in versions}}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
