"""Adapter for the approved deterministic calculator.

The engine never re-implements a formula. It loads
`03_QFD_SOC_Scoring/smpf_scoring.py` byte-for-byte (CRLF-normalised) and refuses
to run if the file differs from the v0.10 package version. Changing a formula
therefore requires a recorded research decision and a deliberate update of
PINNED_SHA256 below.
"""
from __future__ import annotations

import importlib.util

from .util import SPEC_DIRS, sha256_file_normalized

SCORING_PATH = SPEC_DIRS["scoring"] / "smpf_scoring.py"
PINNED_SHA256 = "c2edfc6af90820133439669d6fd1cb08bdf124470cf919a78a4a74911a180212"

# Methods a design team may adopt as the final ordering. Mirrors
# smpf_scoring.select_final_order and prioritization_output.schema.json.
# QFD-only is always computed and retained as the comparison ranking
# (see docs/OPEN_DECISIONS.md OD-1).
SELECTABLE_METHODS = ("multiplicative_step12", "weighted_additive_step13")
METHOD_SCORE_FIELD = {
    "multiplicative_step12": "step12_multiplicative_joint_strength",
    "weighted_additive_step13": "step13_weighted_additive_score",
}
METHOD_RANK_FIELD = {
    "multiplicative_step12": "multiplicative_rank",
    "weighted_additive_step13": "weighted_additive_rank",
}


class ScoringIntegrityError(RuntimeError):
    pass


def scoring_file_digest() -> str:
    return sha256_file_normalized(SCORING_PATH)


def _load():
    digest = scoring_file_digest()
    if digest != PINNED_SHA256:
        raise ScoringIntegrityError(
            f"{SCORING_PATH} differs from the approved v0.10 calculator "
            f"(sha256 {digest} != {PINNED_SHA256}). Formula changes need a recorded "
            "research decision before the pinned hash is updated.")
    spec = importlib.util.spec_from_file_location("smpf_scoring_v07_pinned", SCORING_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


calc = _load()

# Re-exported approved functions (unchanged).
qfd_importance = calc.qfd_importance
minmax_qfd = calc.minmax_qfd
soc_weighted = calc.soc_weighted
integrate = calc.integrate
select_final_order = calc.select_final_order
validate_weights = calc.validate_weights
VALID_RELATIONSHIPS = calc.VALID_RELATIONSHIPS
SOC_DIMS = calc.SOC_DIMS


def qfd_only_ranks(qfd_norm: dict) -> dict:
    """Step 9 QFD-only competition ranks, using the module's own tie rule."""
    rows = [{"requirement_id": rid, "qfd_normalized": v} for rid, v in qfd_norm.items()]
    return calc._ranks(rows, "qfd_normalized")
