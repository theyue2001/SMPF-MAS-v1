"""SIMULATED SOC ratings for DEVELOPMENT mode (engine 0.11.0, handbook v0.10.9-dev, RD-V0109-20261122).

Development / pilot testing may fill the SOC cells the evaluator abstained on with labelled simulated values, so that
normalisation, S, M = Q x S, P, the sensitivity analyses, G3-G4 and the exports can be tested end to end. A simulated
value is never evidence, never a participant's rating and never a research or design result.

  generator   uniform integer 1-7 from a seeded pseudo-random generator over the abstained cells in a fixed order
              (DR id, then comprehensibility / manageability / meaningfulness); no default value (never "4 for
              missing") and nothing derived from another dimension
  carry_over  the simulated values of an earlier development iteration (another run), cell by cell, so that two
              iterations can be compared on the same simulated inputs; a cell the earlier run did not simulate is
              generated with the seed
Every record carries basis 'simulated', a rationale starting with SIMULATED and its generator, seed and signature; the
payload is entered with a SIMULATED development decision (reviewer_role simulated_*). A FORMAL run refuses it.
"""
from __future__ import annotations

import random

from . import evaluation_mode, scoring, soc_provenance
from .util import sha256_obj

GENERATOR = "uniform_int_1_7_seeded"
RATIONALE = ("SIMULATED（開發測試模擬值，DEVELOPMENT 模式）：以固定種子的偽隨機整數 1 到 7 產生（產生器 {gen}），"
             "只為測試 SOC 正規化、S、M、P、敏感度分析、G3–G4 與匯出流程；不設預設值，也不由其他構面推導。"
             "SOC 代理在這一格棄權（證據不足以評分），這不是證據評分、不是受測者評分，不得作為研究或設計依據。")


class SimulationError(ValueError):
    pass


def abstained_cells(view) -> list:
    prov = soc_provenance.for_view(view)
    return sorted((rid, d) for rid, row in prov["cells"].items() for d, x in row.items() if x["state"] == "abstain")


def generate(view, info: dict, seed: int, carry_from=None) -> dict:
    """{'soc_rating_review': [...], 'simulation': {...}}. carry_from: a read-only view of an earlier development run."""
    mode = evaluation_mode.for_run(info, view)
    if mode["mode"] != evaluation_mode.DEVELOPMENT:
        raise SimulationError("SIMULATED SOC values are generated for DEVELOPMENT mode only; a FORMAL run uses "
                              "participant ratings")
    cells = abstained_cells(view)
    if not cells:
        raise SimulationError("no abstained SOC cell to simulate")
    carried = {}
    if carry_from is not None:
        prev = soc_provenance.for_view(carry_from)
        carried = {(rid, d): x["value"] for rid, row in prev["cells"].items() for d, x in row.items()
                   if x["state"] == "simulated"}
    recs, sources = records_for_cells(cells, seed, carried)
    sim = {"generator": GENERATOR, "seed": int(seed), "cells": len(recs), "sources": sources,
           "carried_from_run": getattr(carry_from, "run_dir", None) and str(carry_from.run_dir),
           "signature": signature_of(recs),
           "label": "SIMULATED - development testing only"}
    return {"soc_rating_review": recs, "simulation": sim}


def signature_of(recs: list) -> str:
    return sha256_obj([(r["requirement_id"], r["dimension"], r["rating"]) for r in recs])[:16]


def records_for_cells(cells, seed: int, carried: dict | None = None) -> tuple[list, dict]:
    """The generator itself (uniform_int_1_7_seeded) over a list of (DR id, dimension) cells, in the fixed order
    DR id, then comprehensibility / manageability / meaningfulness. Shared with the condition-A sandbox fill."""
    carried = carried or {}
    rng = random.Random(int(seed))
    order = {d: i for i, d in enumerate(scoring.SOC_DIMS)}
    recs, sources = [], {"carried_over": 0, "generated": 0}
    for rid, d in sorted(cells, key=lambda c: (c[0], order[c[1]])):
        draw = rng.randint(1, 7)  # drawn for every cell so the sequence does not depend on what was carried over
        if (rid, d) in carried:
            val, src = carried[(rid, d)], "carried_over"
        else:
            val, src = draw, "generated"
        sources[src] += 1
        recs.append({"requirement_id": rid, "dimension": d, "rating": int(val), "basis": "simulated",
                     "rationale": RATIONALE.format(gen=GENERATOR), "evidence_ids": []})
    return recs, sources


def compare(view_a, view_b) -> dict:
    """Cell-by-cell comparison of the simulated values of two development iterations."""
    a = soc_provenance.for_view(view_a)["cells"]
    b = soc_provenance.for_view(view_b)["cells"]
    rows = []
    for rid in sorted(set(a) | set(b)):
        for d in scoring.SOC_DIMS:
            x, y = (a.get(rid) or {}).get(d) or {}, (b.get(rid) or {}).get(d) or {}
            if x.get("state") == "simulated" or y.get("state") == "simulated":
                rows.append({"requirement_id": rid, "dimension": d, "a": (x.get("state"), x.get("value")),
                             "b": (y.get("state"), y.get("value")), "same": x.get("value") == y.get("value")})
    return {"cells": len(rows), "same": sum(1 for r in rows if r["same"]), "rows": rows}
