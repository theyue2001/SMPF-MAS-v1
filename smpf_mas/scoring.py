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

# Re-exported approved functions. qfd_importance and soc_weighted dispatch on the decimal-input context (engine 0.31.0,
# independent-mean rating input; see decimal_inputs_calculator below): outside that context they ARE the pinned functions.
import contextlib as _contextlib
import contextvars as _contextvars

_DECIMAL_CTX = _contextvars.ContextVar("smpf_decimal_inputs", default=False)


@_contextlib.contextmanager
def decimal_inputs(active: bool = True):
    """Within this context the input-validating functions are the decimal-input derivation of the pinned calculator."""
    tok = _DECIMAL_CTX.set(bool(active))
    try:
        yield
    finally:
        _DECIMAL_CTX.reset(tok)


def qfd_importance(needs, requirement_ids, relations):
    return (decimal_inputs_calculator() if _DECIMAL_CTX.get() else calc).qfd_importance(needs, requirement_ids, relations)


def soc_weighted(ratings, weights):
    return (decimal_inputs_calculator() if _DECIMAL_CTX.get() else calc).soc_weighted(ratings, weights)


minmax_qfd = calc.minmax_qfd
integrate = calc.integrate
select_final_order = calc.select_final_order
validate_weights = calc.validate_weights
VALID_RELATIONSHIPS = calc.VALID_RELATIONSHIPS
SOC_DIMS = calc.SOC_DIMS


def qfd_only_ranks(qfd_norm: dict) -> dict:
    """Step 9 QFD-only competition ranks, using the module's own tie rule."""
    rows = [{"requirement_id": rid, "qfd_normalized": v} for rid, v in qfd_norm.items()]
    return calc._ranks(rows, "qfd_normalized")


# ---------------------------------------------------------------------------------------------------------------
# Decimal-input variant (engine 0.31.0; researcher revision 2026-12-12 of D03 / Step 5 / Step 10).
#
# The independent-participant design feeds the calculator the participants' ARITHMETIC MEANS, which are decimals
# (e.g. k = 3.6; a SOC dimension 5.4). The pinned calculator validates integer inputs only (importance 1-5 and SOC
# 1-7 integers). Nothing else about it may change, and the pinned file stays byte-identical (PINNED_SHA256 above).
# The variant is therefore DERIVED MECHANICALLY from the pinned source at load time: exactly two integer-only
# validation lines are replaced by range-only validation; every formula line is the pinned text. The derivation is
# refused if either line is not found exactly once, and the derived source's SHA-256 is recorded with every result.
# tests/test_rating_input.py proves that the derived calculator equals the pinned one on every integer input and
# that its decimal results equal the exact-rational mean of the per-participant results.
_DECIMAL_PATCHES = (
    ("        if int(k)!=k or not 1<=k<=5: raise ValueError('importance must be integer 1–5')",
     "        if not 1<=k<=5: raise ValueError('importance must be a number 1–5')"),
    ("            if int(v)!=v or not 1<=v<=7: raise ValueError('SOC ratings must be integers 1–7')",
     "            if not 1<=v<=7: raise ValueError('SOC ratings must be numbers 1–7')"),
)
DECIMAL_PATCH_LINES = len(_DECIMAL_PATCHES)


def decimal_inputs_source() -> str:
    src = SCORING_PATH.read_bytes().decode("utf-8").replace("\r\n", "\n")
    for old, new in _DECIMAL_PATCHES:
        if src.count(old) != 1:
            raise ScoringIntegrityError("the pinned calculator no longer has the exact integer-validation line the "
                                        "decimal-input derivation replaces; refusing to derive a calculator")
        src = src.replace(old, new)
    return src


def decimal_inputs_digest() -> str:
    import hashlib
    return hashlib.sha256(decimal_inputs_source().encode("utf-8")).hexdigest()


_DECIMAL_MODULE = None


def decimal_inputs_calculator():
    """The pinned calculator with integer-only input validation relaxed to range validation (see above)."""
    global _DECIMAL_MODULE
    if _DECIMAL_MODULE is None:
        _load()  # re-verifies the pinned hash first
        import types
        mod = types.ModuleType("smpf_scoring_v07_pinned_decimal_inputs")
        exec(compile(decimal_inputs_source(), "smpf_scoring.py[decimal-inputs]", "exec"), mod.__dict__)
        _DECIMAL_MODULE = mod
    return _DECIMAL_MODULE
