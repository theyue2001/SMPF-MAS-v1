"""Development-test weights (researcher instruction 2026-11-13, RD-DEVW-20261113).

The system is still in development and no design team takes part, so the researcher fixed two parameter
sets for engineering tests ONLY:
  G3  SOC weights  C : M : Me = 1 : 1 : 1   (normalised to full precision, never truncated to 0.33)
  G4  alpha / beta = 0.50 / 0.50            (weighted-additive comparison only)

They are records like any other weight approval (decision id, role, version, provenance) with
`parameter_status = "development_test"`. They are not formal case weights; a real case needs its own
design-team approval (DECISION_REGISTER item 5). No formula changes: the approved calculator still
validates (non-negative, within 0-1, sum 1 within math.isclose abs_tol 1e-9).
"""
from __future__ import annotations

import math

from .scoring import SOC_DIMS

DECISION_ID = "DEV-TEST-WEIGHTS-20261113"
VERSION = "dev-test-v1"
SOC_RATIO = {"comprehensibility": 1, "manageability": 1, "meaningfulness": 1}
ALPHA_BETA = {"alpha": 0.5, "beta": 0.5}
NOTE = ("DEVELOPMENT TEST PARAMETER set by the researcher on 2026-11-13 (no design team yet). Not a formal case "
        "weight; the design team sets and confirms weights when a real case is introduced.")


def normalize_ratio(ratio: dict) -> dict:
    """Weights from a ratio, full precision: w_k = r_k / sum(r). 1:1:1 gives 1/3 each (0.3333333333333333),
    which sums to 1.0 within floating-point tolerance; nothing is rounded to two decimals."""
    vals = {k: float(v) for k, v in ratio.items()}
    if not vals or any(v < 0 for v in vals.values()) or sum(vals.values()) <= 0:
        raise ValueError("ratio must be non-negative with a positive sum")
    total = math.fsum(vals.values())
    return {k: v / total for k, v in vals.items()}


def approvals(approved_by: str, approved_by_role: str = "researcher", approved_at: str = "2026-11-13",
              provenance: str = "human_entry") -> dict:
    """{'soc_weights_approval': ..., 'integration_weights_approval': ...} ready for `decide --payload`
    (provenance human_entry) or an experiment config (provenance preregistered)."""
    common = dict(decision_id=DECISION_ID, approved_by_role=approved_by_role, approved_by=approved_by,
                  approved_at=approved_at, provenance=provenance, note=NOTE,
                  parameter_status="development_test", weights_version=VERSION)
    return {
        "soc_weights_approval": dict(common, weights=normalize_ratio({k: SOC_RATIO[k] for k in SOC_DIMS}),
                                     source_ratio=dict(SOC_RATIO)),
        "integration_weights_approval": dict(common, weights=dict(ALPHA_BETA)),
    }
