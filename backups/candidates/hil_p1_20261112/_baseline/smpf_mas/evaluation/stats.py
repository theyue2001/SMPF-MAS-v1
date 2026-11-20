"""Descriptive agreement / association statistics used by the 08/03 metrics.

Pure functions, no third-party dependencies. Each function either returns a
float or raises MetricUndefined with the reason (n too small, zero variance,
chance agreement of 1, ...). Nothing here decides which variant is primary:
that is a pre-registration choice (08/03).
"""
from __future__ import annotations

import math


class MetricUndefined(ValueError):
    """The statistic is mathematically undefined for these inputs."""


def _pairs(x, y) -> int:
    if len(x) != len(y):
        raise ValueError(f"paired inputs differ in length ({len(x)} != {len(y)})")
    for v in list(x) + list(y):
        if v is None or isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            raise ValueError(f"paired inputs must be finite numbers, got {v!r}")
    return len(x)


def average_ranks(values) -> list[float]:
    """1-based fractional ranks; tied values share the mean of their positions."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        mean_pos = (i + j) / 2 + 1
        for t in range(i, j + 1):
            ranks[order[t]] = mean_pos
        i = j + 1
    return ranks


def pearson(x, y) -> float:
    n = _pairs(x, y)
    if n < 2:
        raise MetricUndefined("fewer than 2 pairs")
    mx, my = sum(x) / n, sum(y) / n
    sxy = sum((a - mx) * (b - my) for a, b in zip(x, y))
    sxx = sum((a - mx) ** 2 for a in x)
    syy = sum((b - my) ** 2 for b in y)
    if sxx == 0 or syy == 0:
        raise MetricUndefined("zero variance in at least one variable (all values tied)")
    return sxy / math.sqrt(sxx * syy)


def spearman_rho(x, y) -> float:
    """Spearman rho = Pearson correlation of average (fractional) ranks, so ties
    are handled by mid-ranks rather than by the no-ties shortcut formula."""
    _pairs(x, y)
    return pearson(average_ranks(list(x)), average_ranks(list(y)))


def kendall_tau_b(x, y) -> float:
    """Kendall tau-b = (nc - nd) / sqrt((n0 - n1)(n0 - n2)); n1 / n2 = pairs tied
    in x / in y (a pair tied in both counts in both)."""
    n = _pairs(x, y)
    if n < 2:
        raise MetricUndefined("fewer than 2 pairs")
    nc = nd = tx = ty = 0
    for i in range(n):
        for j in range(i + 1, n):
            dx = (x[i] > x[j]) - (x[i] < x[j])
            dy = (y[i] > y[j]) - (y[i] < y[j])
            if dx == 0:
                tx += 1
            if dy == 0:
                ty += 1
            if dx and dy:
                if dx == dy:
                    nc += 1
                else:
                    nd += 1
    n0 = n * (n - 1) // 2
    denom = math.sqrt((n0 - tx) * (n0 - ty))
    if denom == 0:
        raise MetricUndefined("every pair is tied in at least one variable")
    return (nc - nd) / denom


def cohen_kappa(a, b) -> float:
    """Cohen's kappa for two raters on the same items (nominal labels)."""
    if len(a) != len(b):
        raise ValueError(f"label lists differ in length ({len(a)} != {len(b)})")
    n = len(a)
    if n == 0:
        raise MetricUndefined("no items")
    if any(v is None for v in list(a) + list(b)):
        raise ValueError("labels must not be None (drop unlabelled items first and report them)")
    po = sum(1 for p, q in zip(a, b) if p == q) / n
    cats = set(a) | set(b)
    pe = sum((list(a).count(c) / n) * (list(b).count(c) / n) for c in cats)
    if pe == 1:
        raise MetricUndefined("chance agreement is 1 (both raters used a single identical category); "
                              f"observed agreement {po}")
    return (po - pe) / (1 - pe)


def _anova(matrix):
    n = len(matrix)
    if n < 2:
        raise MetricUndefined("fewer than 2 targets")
    k = len(matrix[0])
    if k < 2:
        raise MetricUndefined("fewer than 2 raters")
    for row in matrix:
        if len(row) != k:
            raise ValueError("ragged rating matrix")
        for v in row:
            if v is None or isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
                raise ValueError(f"ratings must be finite numbers (drop unrated targets first), got {v!r}")
    gm = sum(sum(r) for r in matrix) / (n * k)
    row_means = [sum(r) / k for r in matrix]
    col_means = [sum(matrix[i][j] for i in range(n)) / n for j in range(k)]
    sst = sum((v - gm) ** 2 for r in matrix for v in r)
    ssr = k * sum((m - gm) ** 2 for m in row_means)
    ssc = n * sum((m - gm) ** 2 for m in col_means)
    sse = sst - ssr - ssc
    msr = ssr / (n - 1)
    msc = ssc / (k - 1)
    mse = sse / ((n - 1) * (k - 1))
    return n, k, msr, msc, mse


def icc_2_1(matrix) -> float:
    """Shrout & Fleiss ICC(2,1): two-way random effects, absolute agreement,
    single rater. matrix = targets x raters."""
    n, k, msr, msc, mse = _anova(matrix)
    denom = msr + (k - 1) * mse + k * (msc - mse) / n
    if denom == 0:
        raise MetricUndefined("zero denominator (no variance)")
    return (msr - mse) / denom


def icc_3_1(matrix) -> float:
    """Shrout & Fleiss ICC(3,1): two-way mixed effects, consistency, single
    rater. matrix = targets x raters."""
    n, k, msr, msc, mse = _anova(matrix)
    denom = msr + (k - 1) * mse
    if denom == 0:
        raise MetricUndefined("zero denominator (no variance)")
    return (msr - mse) / denom


def top_k_overlap(top_a, top_b, k: int) -> float:
    """|A_k ∩ B_k| / k for two top-k item sets of exactly k items each."""
    if not isinstance(k, int) or isinstance(k, bool) or k < 1:
        raise ValueError("k must be a positive integer (pre-registered; there is no default)")
    a, b = set(top_a), set(top_b)
    if len(a) != k or len(b) != k:
        raise MetricUndefined(f"top-k sets must hold exactly k={k} items (got {len(a)} and {len(b)})")
    return len(a & b) / k


def safe(fn, *args) -> dict:
    """Run a statistic and return {'value', 'status', 'reason'} instead of raising."""
    try:
        return {"value": fn(*args), "status": "ok", "reason": None}
    except MetricUndefined as exc:
        return {"value": None, "status": "undefined", "reason": str(exc)}
