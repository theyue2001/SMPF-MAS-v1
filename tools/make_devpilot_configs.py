#!/usr/bin/env python3
"""Generate the per-case development-pilot configs from the researcher-approved record (RD-DEVPILOT-SOCW-20261122).

    python tools/make_devpilot_configs.py [--check]

Reads configs/pilot_v0108_TEMPLATE.json (never modified) and configs/approved/devpilot_soc_weights_v1.APPROVED.json and
writes configs/pilot_v0108_<CASE>.json for each case in the approved scope. Nothing is invented: the weights, alpha/beta
and the method decision come from the approved record; SOC weights are the exact 1:1:1 ratio normalised to full
precision; the evaluation mode is DEVELOPMENT; frozen stays false; formal_evaluation stays false. --check regenerates in
memory and fails if the files on disk differ (reproducibility)."""
from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from smpf_mas import FORMULA_VERSION, METHOD_VERSION, dev_weights  # noqa: E402
from smpf_mas.scoring import SOC_DIMS  # noqa: E402

TEMPLATE = ROOT / "configs" / "pilot_v0108_TEMPLATE.json"
APPROVED = ROOT / "configs" / "approved" / "devpilot_soc_weights_v1.APPROVED.json"


def build(case_id: str, rec: dict, template: dict) -> dict:
    cfg = copy.deepcopy(template)
    weights = dev_weights.normalize_ratio({d: rec["primary_soc_weights"]["ratio"][d] for d in SOC_DIMS})
    ab = dict(rec["integration_weights"])
    common = dict(decision_id=rec["decision_id"], approved_by_role=rec["approved_by_role"],
                  approved_by=rec["approved_by"], approved_at=rec["approved_at"], provenance="preregistered",
                  parameter_status="development_test", weights_version=rec["version"],
                  note=("Development-pilot parameter approved by the researcher on " + rec["approved_at"] +
                        f" ({rec['decision_id']}); transcribed by Claude Code from the researcher's conversation "
                        "instruction. Not validated; not a formal-evaluation parameter; applies to the development pilot "
                        "cases only."))
    cfg["config_id"] = f"pilot-v0108-{case_id}-devpilot-v1"
    cfg["evaluation_mode"] = "DEVELOPMENT"
    cfg["intended_case_id"] = case_id
    cfg["evidence_provenance"] = rec["evidence_provenance"][case_id]
    cfg["soc_weights_approval"] = dict(common, kind="soc_weights", weights=weights,
                                       source_ratio=dict(rec["primary_soc_weights"]["ratio"]))
    cfg["integration_weights_approval"] = dict(common, kind="integration_weights", weights=ab)
    txt = rec["method_decision_text"]
    cfg["method_decision"] = {
        "decision_id": rec["decision_id"], "decision_version": "1",
        "method": rec["ranking_policy"]["primary_and_final"], "approved_by_role": rec["approved_by_role"],
        "approved_by": rec["approved_by"], "design_goal": txt["design_goal"], "reason": txt["reason"],
        "method_version": METHOD_VERSION, "soc_weights": dict(weights), "integration_weights": dict(ab),
        "decided_at": rec["approved_at"], "preregistered": True}
    assert cfg["method_decision"]["method_version"] in (METHOD_VERSION, FORMULA_VERSION)
    cfg["frozen"] = False
    cfg["formal_evaluation"] = False
    cfg["synthetic_test_only"] = False
    cfg["description"] = (
        f"DEVELOPMENT PILOT CONFIG for {case_id} (engine 0.11.x, handbook v0.10.8, CSI-0.1; evaluation mode DEVELOPMENT). "
        f"Same methodological settings as configs/pilot_v0108_TEMPLATE.json plus the parameters approved by the researcher "
        f"in {rec['decision_id']} ({rec['approved_at']}): SOC weights exact 1:1:1 (1/3 each, full precision), alpha = beta = "
        "0.50, M (multiplicative Step 12) primary and final ranking, P (Step 13) supplementary, QFD-only comparison "
        "(RD-RANKING-STAGE-20261122). Conditions A, B1 and B2 read this one file. Development-test parameters: not validated, "
        "not formal-evaluation parameters, not optimal or universal. The alternative SOC scenario 0.30/0.30/0.40 is NOT "
        "implemented. Not frozen; no formal evaluation. Claude supplies no human decision, score or approval."
        + (" The case evidence is declared SIMULATED interviews (TEST ONLY): not authentic research data."
           if cfg["evidence_provenance"] == "simulated_interview_evidence" else ""))
    return cfg


def render(cfg: dict) -> str:
    return json.dumps(cfg, ensure_ascii=False, indent=2) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    rec = json.loads(APPROVED.read_text(encoding="utf-8"))
    template = json.loads(TEMPLATE.read_text(encoding="utf-8"))
    bad = 0
    for case_id in rec["scope"]["cases"]:
        path = ROOT / "configs" / f"pilot_v0108_{case_id}.json"
        text = render(build(case_id, rec, template))
        if args.check:
            same = path.exists() and path.read_text(encoding="utf-8") == text
            print(f"{'OK  ' if same else 'DIFF'} {path.relative_to(ROOT)}")
            bad += 0 if same else 1
        else:
            if path.exists():
                print(f"exists, not overwritten: {path.relative_to(ROOT)}")
                continue
            path.write_text(text, encoding="utf-8")
            print(f"wrote {path.relative_to(ROOT)}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
