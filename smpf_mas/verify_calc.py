"""Independent verification of every number of Steps 8-13 (engine 0.10.0, handbook v0.10.8, RD-V0108-20261121).

A second, deliberately separate implementation of the APPROVED formulas in exact rational arithmetic
(fractions.Fraction). It does not import or call the pinned calculator, so an error in one implementation cannot
hide in the other. It recomputes from the stored inputs and compares with the stored values:

    h_j = Σ_i k_i · r_ij                      (k_i integer 1-5, r_ij in {0,1,3,5,7,9}; null is never 0)
    Q_j = (h_j − h_min) / (h_max − h_min)     (Min–Max over the active, evaluated DR set; undefined when max = min)
    S_j = Σ_d w_d · (x_jd − 1) / 6           (x_jd integer 1-7, Σ w_d = 1)
    M_j = Q_j · S_j                           (Step 12, primary joint ranking)
    P_j = α·Q_j + β·S_j                       (Step 13, sensitivity; α + β = 1)

and the competition ranks (1, 1, 3 for ties) of QFD-only, M and P, with exact tie detection. The stored values were
produced with floats; a difference within FLOAT_TOL is float noise, a larger one is a mismatch. A tie that the exact
computation shows but the float ranks split (or the other way round) is reported. Nothing is written to the run and no
approved value, weight, formula or ranking changes.
"""
from __future__ import annotations

from fractions import Fraction

SOC_DIMS = ("comprehensibility", "manageability", "meaningfulness")
RELATIONS = (0, 1, 3, 5, 7, 9)
FLOAT_TOL = 1e-9
WEIGHT_TOL = Fraction(1, 10**9)
NOISE = Fraction(1, 10**15)      # float representation noise of a 16-17 digit decimal  # same as the pinned validate_weights (math.isclose(sum, 1, abs_tol=1e-9))


class VerificationInputError(ValueError):
    pass


def _frac(x, name) -> Fraction:
    """A weight as the rational value a person meant: a float is read through its shortest round-trip decimal
    (0.3 -> 3/10) and, when a simple fraction lies within float noise of it, as that fraction (0.3333333333333333 ->
    1/3). Weights such as 0.3 / 0.3 / 0.4 or three thirds then sum to exactly 1, and scores that are mathematically
    equal tie exactly (as the calculator's 1e-12 tie rule intends)."""
    if isinstance(x, bool) or not isinstance(x, (int, float, Fraction)):
        raise VerificationInputError(f"{name}: {x!r} is not a number (missing is never 0)")
    if not isinstance(x, float):
        return Fraction(x)
    dec = Fraction(repr(x))
    simple = dec.limit_denominator(10**6)
    return simple if abs(simple - dec) <= NOISE else dec


def _exact_text(text) -> Fraction:
    a, _, b = str(text).partition("/")
    return Fraction(int(a), int(b or 1))


def h_values(k: dict, relations: dict, dr_ids: list, decimal: bool = False) -> dict:
    """relations: (need_id, requirement_id) -> strength for EVERY pair; a missing or null cell is an error.
    decimal (engine 0.31.0, independent-mean input): k_i is an exact rational in [1, 5] (a participants' mean)."""
    out = {}
    for nid, kv in k.items():
        if decimal:
            if isinstance(kv, bool) or not isinstance(kv, (int, Fraction)) or not 1 <= kv <= 5:
                raise VerificationInputError(f"k[{nid}] = {kv!r} is not a number 1-5")
        elif isinstance(kv, bool) or not isinstance(kv, int) or not 1 <= kv <= 5:
            raise VerificationInputError(f"k[{nid}] = {kv!r} is not an integer 1-5")
    for rid in dr_ids:
        total = Fraction(0)
        for nid, kv in k.items():
            r = relations.get((nid, rid))
            if r is None:
                raise VerificationInputError(f"{rid}x{nid} not assessed: null is never read as 0")
            if isinstance(r, bool) or r not in RELATIONS:
                raise VerificationInputError(f"{rid}x{nid} = {r!r} is not one of {RELATIONS}")
            total += kv * r
        out[rid] = total
    return out


def minmax(h: dict) -> dict:
    lo, hi = min(h.values()), max(h.values())
    if hi == lo:
        raise VerificationInputError("max(h) = min(h): Min–Max undefined (a stop for review, never 0 or 1)")
    return {rid: (v - lo) / (hi - lo) for rid, v in h.items()}


def soc_values(ratings: dict, weights: dict, decimal: bool = False) -> dict:
    w = {d: _frac(weights.get(d), f"w_{d}") for d in SOC_DIMS}
    if set(weights) != set(SOC_DIMS) or any(x < 0 or x > 1 for x in w.values()) \
            or abs(sum(w.values()) - 1) > WEIGHT_TOL:  # the calculator's own tolerance (validate_weights, 1e-9)
        raise VerificationInputError(f"SOC weights {weights} are not three values in [0, 1] summing to 1")
    out = {}
    for rid, dims in ratings.items():
        s = Fraction(0)
        for d in SOC_DIMS:
            x = dims.get(d)
            if decimal:  # independent-mean input: an exact rational in [1, 7]
                if isinstance(x, bool) or not isinstance(x, (int, Fraction)) or not 1 <= x <= 7:
                    raise VerificationInputError(f"{rid}.{d} = {x!r} is not a number 1-7 (an abstention is never filled)")
            elif isinstance(x, bool) or not isinstance(x, int) or not 1 <= x <= 7:
                raise VerificationInputError(f"{rid}.{d} = {x!r} is not an integer 1-7 (an abstention is never filled)")
            s += w[d] * (Fraction(x) - 1) / 6
        out[rid] = s
    return out


def competition_ranks(values: dict) -> dict:
    """1, 1, 3 for exact ties (higher value first)."""
    ordered = sorted(values.items(), key=lambda kv: (-kv[1], kv[0]))
    ranks, last, last_rank = {}, None, 0
    for pos, (rid, v) in enumerate(ordered, 1):
        if last is None or v != last:
            last_rank = pos
        ranks[rid] = last_rank
        last = v
    return ranks


def tie_groups(values: dict) -> list:
    by: dict = {}
    for rid, v in values.items():
        by.setdefault(v, []).append(rid)
    return [sorted(ids) for v, ids in sorted(by.items(), key=lambda kv: -kv[0]) if len(ids) > 1]


def _cmp(name, exact: dict, stored: dict | None, out: list) -> None:
    if stored is None:
        return
    for rid, v in exact.items():
        s = stored.get(rid)
        if s is None or abs(float(v) - float(s)) > FLOAT_TOL:
            out.append({"quantity": name, "requirement_id": rid, "exact": float(v), "stored": s})
    for rid in set(stored) - set(exact):
        out.append({"quantity": name, "requirement_id": rid, "exact": None, "stored": stored[rid]})


def verify(calc2: dict | None, calc3: dict | None = None, pri: dict | None = None) -> dict:
    """Recompute and compare. calc2 = stage2/qfd_calc, calc3 = stage3/soc_calc, pri = stage4/prioritization."""
    out = {"verifier": "verify_calc exact-fraction reimplementation (independent of the pinned module)",
           "status": "not_computed", "mismatches": [], "rank_mismatches": [], "ties": {}, "checked": [],
           "notes": [], "changes_nothing": True}
    if not calc2 or calc2.get("h") is None:
        out["notes"].append("no computed QFD step (h) to verify")
        return out
    try:
        dec2 = calc2.get("input_mode") == "decimal"
        k = {r["need_id"]: (_exact_text(r["score_exact"]) if dec2 and r.get("score_exact") is not None else r["score"])
             for r in calc2.get("importance_used") or []}
        rel = {(x["need_id"], x["requirement_id"]): x["strength"] for x in calc2.get("relations_used") or []}
        dr = list(calc2.get("active_requirement_ids") or [])
        h = h_values(k, rel, dr, decimal=dec2)
        _cmp("h", h, calc2.get("h"), out["mismatches"])
        q = minmax(h)
        _cmp("Q", q, calc2.get("q"), out["mismatches"])
        out["checked"] += ["h", "Q"]
        qr = competition_ranks(q)
        if calc2.get("qfd_only_rank"):
            out["rank_mismatches"] += [{"ranking": "qfd_only", "requirement_id": r, "exact": qr[r],
                                        "stored": calc2["qfd_only_rank"].get(r)}
                                       for r in qr if calc2["qfd_only_rank"].get(r) != qr[r]]
        out["ties"]["qfd_only"] = tie_groups(q)
        s = None
        if calc3 and calc3.get("s") is not None and calc3.get("weights"):
            dec3 = calc3.get("input_mode") == "decimal"
            ratings3 = calc3["ratings"]
            if dec3 and calc3.get("ratings_exact"):  # the exact (unrounded) means, not their float renderings
                ratings3 = {rid: {d: (_exact_text(calc3["ratings_exact"][rid][d]) if rid in calc3["ratings_exact"]
                                      and d in calc3["ratings_exact"][rid] else x) for d, x in dims.items()}
                            for rid, dims in ratings3.items()}
            s = soc_values(ratings3, calc3["weights"], decimal=dec3)
            _cmp("S", s, calc3.get("s"), out["mismatches"])
            out["checked"].append("S")
            out["ties"]["soc"] = tie_groups(s)
        if pri and s is not None:
            ab = pri.get("integration_weights") or {}
            a, b = _frac(ab.get("alpha"), "alpha"), _frac(ab.get("beta"), "beta")
            if abs(a + b - 1) > WEIGHT_TOL or a < 0 or b < 0:
                raise VerificationInputError(f"alpha/beta {ab} do not sum to 1")
            ids = [x for x in q if x in s]
            m = {x: q[x] * s[x] for x in ids}
            p = {x: a * q[x] + b * s[x] for x in ids}
            rows = {r["requirement_id"]: r for r in pri.get("requirements") or []}
            _cmp("M", m, {x: r.get("step12_multiplicative_joint_strength") for x, r in rows.items()}, out["mismatches"])
            _cmp("P", p, {x: r.get("step13_weighted_additive_score") for x, r in rows.items()}, out["mismatches"])
            out["checked"] += ["M", "P", "ranks"]
            for name, vals, field in (("multiplicative", m, "multiplicative_rank"),
                                      ("weighted_additive", p, "weighted_additive_rank"),
                                      ("qfd_only", {x: q[x] for x in ids}, "qfd_only_rank")):
                rk = competition_ranks(vals)
                out["rank_mismatches"] += [{"ranking": name, "requirement_id": x, "exact": rk[x],
                                            "stored": rows.get(x, {}).get(field)}
                                           for x in rk if rows.get(x, {}).get(field) != rk[x]]
                out["ties"][name] = tie_groups(vals)
            out["relative_zero"] = {"q_zero": sorted(x for x in q if q[x] == 0), "s_zero": sorted(x for x in s if s[x] == 0),
                                    "m_zero": sorted(x for x in m if m[x] == 0)}
        out["status"] = "verified" if not out["mismatches"] and not out["rank_mismatches"] else "mismatch"
    except VerificationInputError as exc:
        out["status"] = "input_error"
        out["notes"].append(str(exc))
    return out
