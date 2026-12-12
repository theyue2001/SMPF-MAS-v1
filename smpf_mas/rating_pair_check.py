"""Read-only A / B1 comparison of the independent-participant rating input (engine 0.31.0, RD-R3-RATING-POLICY-20261212).

The same five raters must rate both conditions, under the same release policy and the same scales. This compares the
stored imports of two runs and reports every difference; it writes nothing and decides nothing. Items may differ between
the conditions (each condition produces its own URs and DRs), so item texts and hashes are NOT compared.

Policy applied by the researcher (registered 2026-12-12): if a participant rated only one condition, that participant's
ratings are excluded from BOTH conditions (nothing is filled); this module reports such a participant, it does not
remove anything.
"""
from __future__ import annotations

from . import consensus


def _imports(run_dir) -> list:
    from .workflow import open_context
    ctx = open_context(run_dir)
    try:
        return [i for i in consensus._imports(ctx.memory.view("human")) if i.get("rating_mode")]
    finally:
        ctx.memory.close()


def participants(imports: list, step: int) -> dict:
    """{rater_code: {'rated': n cells with a valid rating, 'cells': n cells}} over the approved and insufficient cells."""
    out: dict = {}
    for imp in imports:
        if imp["step"] != step:
            continue
        for r in imp["records"]:
            for e in r.get("individual_ratings") or []:
                c = out.setdefault(e["rater_code"], {"rated": 0, "cells": 0})
                c["cells"] += 1
                c["rated"] += e["state"] == "rated"
    return out


def compare(dir_a, dir_b1) -> dict:
    ia, ib = _imports(dir_a), _imports(dir_b1)
    rep = {"read_only": True, "steps": {}, "differences": [], "participant_excluded_from_both": {}}
    for step in (5, 10):
        sa = [i for i in ia if i["step"] == step]
        sb = [i for i in ib if i["step"] == step]
        row = {"imports_A": len(sa), "imports_B1": len(sb)}
        if not sa or not sb:
            row["status"] = "not_comparable_yet"
            rep["steps"][str(step)] = row
            continue
        for key in ("release_policy", "disagreement_policy"):
            for imp_a, imp_b in zip(sa, sb):
                if imp_a[key] != imp_b[key]:
                    rep["differences"].append(f"step {step}: {key} differs between A and B1")
                    break
        agg_a = {k: sa[0]["aggregation"][k] for k in ("method", "sd_method", "rounding", "scale_low", "scale_high",
                                                      "expected_raters")}
        agg_b = {k: sb[0]["aggregation"][k] for k in agg_a}
        if agg_a != agg_b:
            rep["differences"].append(f"step {step}: aggregation settings differ: {agg_a} vs {agg_b}")
        ca = sorted({c for i in sa for c in i["aggregation"]["rater_codes"]})
        cb = sorted({c for i in sb for c in i["aggregation"]["rater_codes"]})
        if ca != cb:
            rep["differences"].append(f"step {step}: rater codes differ: A {ca} vs B1 {cb}")
        pa_, pb_ = participants(sa, step), participants(sb, step)
        row.update(rater_codes_A=ca, rater_codes_B1=cb, same_raters=ca == cb)
        # a participant with no valid rating at all in one condition (but some in the other) is excluded from both
        for code in sorted(set(pa_) | set(pb_)):
            ra, rb = pa_.get(code, {}).get("rated", 0), pb_.get(code, {}).get("rated", 0)
            if (ra == 0) != (rb == 0):
                rep["participant_excluded_from_both"].setdefault(str(step), []).append(
                    {"rater_code": code, "valid_in_A": ra, "valid_in_B1": rb})
        row["status"] = "same_raters" if ca == cb else "raters_differ"
        rep["steps"][str(step)] = row
    rep["consistent"] = not rep["differences"] and not rep["participant_excluded_from_both"]
    return rep
