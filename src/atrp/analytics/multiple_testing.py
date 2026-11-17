"""M4 T4 (start): Holm step-down adjustment (PLANNING §6.6.1 inference condition 1; §6.6.7 multiplicity).

Holm controls the family-wise error rate within one hypothesis's family of comparisons (the 3 technical-strategy
comparisons); it is not applied across H1–H3 (§6.6.6 (6)). This module adjusts given p-values only: it does not
compute them (the Wilcoxon test and its zero/tie handling are not yet decided) and applies no decision threshold.

Adjusted p-value of the i-th smallest of m p-values: ``max_{j<=i} min(1, (m - j + 1) * p_(j))`` (step-down, monotone).
"""
from __future__ import annotations

import math
from typing import Sequence

import numpy as np


class MultipleTestingError(ValueError):
    """Invalid p-values. Never repaired silently."""


def holm_adjust(pvalues: Sequence[float]) -> list[float]:
    """Holm-adjusted p-values in the input order."""
    p = [float(x) for x in pvalues]
    if not p:
        raise MultipleTestingError("need at least one p-value")
    if any(not math.isfinite(x) or x < 0 or x > 1 for x in p):
        raise MultipleTestingError(f"p-values must be finite and in [0, 1], got {p}")
    m = len(p)
    order = np.argsort(p, kind="stable")
    adjusted = [0.0] * m
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (m - rank) * p[i]))
        adjusted[i] = running
    return adjusted
