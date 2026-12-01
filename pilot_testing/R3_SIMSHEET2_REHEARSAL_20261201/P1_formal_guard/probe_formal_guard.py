"""Rehearsal P1 (RD-R3-SIMSHEET2-20261201): can the simulated checklist values form a FORMAL config the engine accepts?

Usage: python probe_formal_guard.py <engine source root>
Read-only: only `validate_config` is called; no run is created and no file is written. The R3 candidate-rule status is
set to "frozen" inside this process only (the shipped constant is untouched), to see what would happen after a freeze."""
import copy
import json
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
from smpf_mas import ENGINE_VERSION, r3_audit, workflow  # noqa: E402

base = json.loads((root / "configs" / "synthetic_r3_engineering_test.json").read_text(encoding="utf-8"))
SHIPPED = r3_audit.RULESET_STATUS
# simulated checklist values (docs/R3_SIMSHEET2_20261201.md): SOC weights kept at the engineering 0.3 / 0.3 / 0.4
VARIANTS = [  # (registration role, SOC-weight approval role, provenance, expected)
    ("simulated_researcher", "simulated_researcher", "SIMULATED", "refuse"),
    ("researcher", "simulated_researcher", "SIMULATED", "refuse"),
    ("researcher", "simulated_researcher", "preregistered", "refuse"),
    ("researcher", "simulated_researcher", "human_entry", "refuse"),
    ("researcher", "synthetic_test_reviewer", "synthetic_test_reviewer", "refuse"),
    ("researcher", "researcher", "synthetic_test_reviewer", "refuse"),
    ("synthetic_test_reviewer", "researcher", "preregistered", "refuse"),
    ("researcher", "researcher", "preregistered", "control: accept only when the rules are frozen"),
]


def cfg_for(reg_role, w_role, prov):
    cfg = copy.deepcopy(base)
    cfg.update({"config_id": "SIMSHEET2-P1", "frozen": True, "synthetic_test_only": False,
                "evaluation_mode": "FORMAL", "formal_evaluation": True})
    cfg["soc_weights_approval"] = dict(base["soc_weights_approval"], decision_id="SIMSHEET2-W", approved_by_role=w_role,
                                       approved_by="claude-code-simsheet2", approved_at="2026-12-01", provenance=prov)
    cfg["ranking_policy_registration"] = dict(base["ranking_policy_registration"], registration_id="SIMSHEET2-REG",
                                              registered_by_role=reg_role, registered_by="claude-code-simsheet2",
                                              registered_at="2026-12-01")
    return cfg


out = {"engine_version": ENGINE_VERSION, "shipped_ruleset_status": SHIPPED, "results": []}
for status in (SHIPPED, "frozen"):
    r3_audit.RULESET_STATUS = status
    for reg_role, w_role, prov, expected in VARIANTS:
        try:
            workflow.validate_config(cfg_for(reg_role, w_role, prov))
            got, why = "ACCEPTED", None
        except ValueError as exc:
            got, why = "REFUSED", str(exc)
        out["results"].append({"ruleset_status": status, "registration_role": reg_role, "soc_weight_role": w_role,
                               "soc_weight_provenance": prov, "expected": expected, "result": got, "reason": why})
r3_audit.RULESET_STATUS = SHIPPED
print(json.dumps(out, ensure_ascii=False, indent=1))
