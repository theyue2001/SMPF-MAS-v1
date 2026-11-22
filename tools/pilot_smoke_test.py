#!/usr/bin/env python3
"""Technical smoke test of the pilot environment on the SYNTHETIC case synthetic_01 (engineering only).

    python tools/pilot_smoke_test.py [--pilot-id SMOKE-SYN01-SCRIPTED] [--root pilot_testing]

Creates a new pilot with A, B1, B2 and the exploratory variant X_semantic_qc_off (handbook v0.10.8 config, synthetic
pre-registered weights and method decision), drives every run through the real Claude Code task-packet path with the
engine's test doubles answering the packets and the scripted synthetic reviewer making the B decisions, then runs
`pilot collect` and `pilot verify`. Usage records are placeholders labelled NOT real usage. Nothing here touches a
real case, and the driver refuses one.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from smpf_mas.pilot import core  # noqa: E402
from tests import pilot_smoke_driver as drv  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pilot-id", default="SMOKE-SYN01-SCRIPTED")
    ap.add_argument("--root", default=str(core.DEFAULT_ROOT))
    ap.add_argument("--orchestrator-model", default=None)
    args = ap.parse_args(argv)
    work = Path(tempfile.mkdtemp(prefix="smpf_pilot_smoke_src_"))
    case = drv.make_case(work / "synthetic_01_unrated")
    cfg = drv.make_config(case, work / "pilot_smoke_config.json")
    init = core.init_pilot(args.pilot_id, case, cfg, ["A", "B1", "B2"], root=args.root,
                           exploratory={"semantic_qc": ""}, orchestrator_model=args.orchestrator_model,
                           purpose="technical smoke test of the pilot environment (synthetic, scripted answers)",
                           initiated_by="tools/pilot_smoke_test.py")
    pdir = Path(init["pilot_dir"])
    for v in ("A", "B1", "B2", "X_semantic_qc_off"):
        core.start_variant(pdir, v, "claude_code", orchestrator_model=args.orchestrator_model)
    driven = drv.drive(pdir, case)
    collected = core.collect(pdir, orchestrator_model=args.orchestrator_model)
    verified = core.verify(pdir)
    out = {"pilot_dir": str(pdir), "packets_answered": driven["packets_answered"],
           "runs": [(r["variant_id"], r["status"], r["phase"]) for r in driven["status"]["runs"]],
           "fairness": collected["fairness"], "ablation_B1_B2": collected["ablation_B1_B2"],
           "exploratory_variants": collected["exploratory_variants"], "verify": verified["status"],
           "verify_problems": verified["problems"], "expert_evaluation": verified["expert_evaluation"]["status"],
           "report": collected["report"]}
    sys.stdout.write(json.dumps(out, ensure_ascii=False, indent=2) + "\n")
    ok = (all(s == "completed" for _, s, _ in out["runs"]) and out["fairness"] != "refused"
          and out["ablation_B1_B2"] in ("pass", "pass_with_flags") and verified["status"] == "ok")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
