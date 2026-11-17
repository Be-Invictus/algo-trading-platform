"""M4 statistics: one-sided Wilcoxon signed-rank test across eligible stocks (PLANNING §6.6.1 condition 1, §6.6.3,
§6.6.4; owner-approved implementation decisions of 2026-11-18).

Approved configuration (implemented exactly; nothing is chosen by SciPy automatically):

1. ``scipy.stats.wilcoxon`` (SciPy 1.17.1, a direct dependency).
2. ``zero_method="pratt"``: zero differences take part in ranking, their ranks are dropped from the statistic. A
   difference is zero only if it is exactly ``0.0`` (no tolerance). Zero-difference stocks are eligible stocks and
   count toward the 10-stock minimum; the counts of zero and non-zero differences are reported separately.
3. Tied absolute differences get average ranks (SciPy's ranking).
4. p-value by sign-flip permutation: ``method=PermutationMethod(n_resamples, rng=numpy Generator(seed))``. The seed
   is a required input and is recorded in the result; never ``method="auto"``, never ``method="exact"``, never an
   asymptotic fallback. When ``2^n`` sign patterns are no more than ``n_resamples``, SciPy enumerates them all (an
   exact conditional p-value); otherwise the p-value is a seeded Monte Carlo estimate.
5. No continuity correction (not applicable to the permutation method).
6. Directions (§6.6.3/§6.6.4): H1 supported ``greater`` / contradicted ``less`` on Δ = Sharpe(hybrid_k) − Sharpe(k)
   (trending sessions); H2 supported ``less`` / contradicted ``greater`` on D = Δ(sideways) − Δ(trending). H3 is
   not evaluated (D51) and has no direction here.

Eligibility (≥ 60 sessions per cell, coverage ≥ X %) is decided by the caller; this module receives the eligible
stocks' differences only and applies the ``fewer than min_eligible_stocks → inconclusive (sample)`` rule.

Edge-case rules (owner-approved 2026-11-18): every difference exactly 0.0 → status ``all_differences_zero`` with
p = 1.0 (absence of directional evidence; not support, contradiction or equivalence). A Holm family keeps all its
planned comparisons; one without a p-value enters the adjustment with the placeholder 1.0 only (``holm_inputs``).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal, Mapping, Sequence

import numpy as np
import scipy
from scipy import stats

from atrp.analytics.multiple_testing import holm_adjust

APPROVED_N_RESAMPLES = 99_999          # owner decision 2026-11-18 (Decision 4)
MIN_ELIGIBLE_STOCKS = 10               # PLANNING §6.6.1 minimum sample
ZERO_METHOD = "pratt"                  # owner decision 2026-11-18 (Decision 2)

Alternative = Literal["greater", "less"]
OK, INCONCLUSIVE_SAMPLE, ALL_ZERO = "ok", "inconclusive_sample", "all_differences_zero"

DIRECTIONS: dict[tuple[str, str], Alternative] = {
    ("H1", "supported"): "greater",
    ("H1", "contradicted"): "less",
    ("H2", "supported"): "less",
    ("H2", "contradicted"): "greater",
}


class WilcoxonError(ValueError):
    """Invalid input to the Wilcoxon component. Never repaired silently."""


@dataclass(frozen=True)
class WilcoxonResult:
    status: str                       # 'ok' | 'inconclusive_sample' | 'all_differences_zero'
    alternative: Alternative
    statistic: float                  # SciPy's Pratt statistic (sum of ranks of positive differences); NaN if not run
    pvalue: float                     # 'ok': permutation p; 'all_differences_zero': 1.0; 'inconclusive_sample': NaN
    n_eligible: int                   # eligible stocks, zero differences included
    n_zero: int                       # differences exactly 0.0
    n_nonzero: int
    n_tied_abs_nonzero: int           # non-zero differences whose |d| is shared with another non-zero difference
    min_eligible_stocks: int
    zero_method: str
    n_resamples: int
    seed: int
    exhaustive: bool                  # all 2^n sign patterns enumerated (exact conditional p-value)
    scipy_version: str
    stocks: tuple[str, ...]           # eligible stock identifiers, in input order


def alternative_for(hypothesis: str, outcome: str) -> Alternative:
    """The approved one-sided alternative for a hypothesis outcome; H3 is not evaluated (D51)."""
    if hypothesis == "H3":
        raise WilcoxonError("H3 is not evaluated (D51); no Wilcoxon direction is defined for it")
    try:
        return DIRECTIONS[(hypothesis, outcome)]
    except KeyError:
        raise WilcoxonError(f"no approved direction for {hypothesis!r} / {outcome!r}") from None


def _check_int(v: object, name: str, minimum: int) -> int:
    if isinstance(v, bool) or not isinstance(v, (int, np.integer)) or int(v) < minimum:
        raise WilcoxonError(f"{name} must be an integer >= {minimum}, got {v!r}")
    return int(v)


def signed_rank_test(differences: Mapping[str, float], *, alternative: Alternative, seed: int,
                     n_resamples: int, min_eligible_stocks: int) -> WilcoxonResult:
    """One-sided Wilcoxon signed-rank test on the eligible stocks' paired differences (stock -> difference)."""
    if alternative not in ("greater", "less"):
        raise WilcoxonError(f"alternative must be 'greater' or 'less' (one-sided), got {alternative!r}")
    seed = _check_int(seed, "seed", 0)
    n_resamples = _check_int(n_resamples, "n_resamples", 1)
    min_eligible_stocks = _check_int(min_eligible_stocks, "min_eligible_stocks", 1)
    if not isinstance(differences, Mapping) or not differences:
        raise WilcoxonError("differences must be a non-empty mapping of stock -> difference")
    names = tuple(differences)
    if any(not isinstance(k, str) or not k for k in names):
        raise WilcoxonError("stock identifiers must be non-empty strings")
    vals = []
    for k in names:
        v = differences[k]
        if isinstance(v, bool) or not isinstance(v, (int, float, np.floating, np.integer)) or not math.isfinite(v):
            raise WilcoxonError(f"{k}: difference must be a finite number, got {v!r}")
        vals.append(float(v))
    d = np.asarray(vals, dtype="float64")
    zero = d == 0.0                                                # exact zero, no tolerance
    nz = np.abs(d[~zero])
    _, counts = np.unique(nz, return_counts=True)
    tied = int(counts[counts > 1].sum())
    base = dict(alternative=alternative, n_eligible=int(d.size), n_zero=int(zero.sum()), n_nonzero=int((~zero).sum()),
                n_tied_abs_nonzero=tied, min_eligible_stocks=min_eligible_stocks, zero_method=ZERO_METHOD,
                n_resamples=n_resamples, seed=seed, scipy_version=scipy.__version__, stocks=names)
    exhaustive = 2 ** int(d.size) <= n_resamples
    if d.size < min_eligible_stocks:
        return WilcoxonResult(INCONCLUSIVE_SAMPLE, statistic=math.nan, pvalue=math.nan, exhaustive=False, **base)
    if zero.all():
        # owner rule 2026-11-18: p = 1.0 (no directional evidence), status kept; not support, contradiction or
        # equivalence. The Pratt statistic (sum of positive ranks) is 0.
        return WilcoxonResult(ALL_ZERO, statistic=0.0, pvalue=1.0, exhaustive=False, **base)
    res = stats.wilcoxon(d, zero_method=ZERO_METHOD, correction=False, alternative=alternative,
                         method=stats.PermutationMethod(n_resamples=n_resamples, rng=np.random.default_rng(seed)))
    p = float(res.pvalue)
    if not (0.0 <= p <= 1.0):
        raise WilcoxonError(f"SciPy returned an invalid p-value {p!r}")
    return WilcoxonResult(OK, statistic=float(res.statistic), pvalue=p, exhaustive=exhaustive, **base)


HOLM_PLACEHOLDER_P = 1.0               # owner rule 2026-11-18: adjustment input for a comparison without a p-value


def holm_inputs(results: Sequence[WilcoxonResult]) -> list[float]:
    """The p-values entered into the Holm adjustment, in input order: the raw p-value where one exists (including
    1.0 for an all-zero result), else the placeholder 1.0. The results themselves are never modified."""
    return [r.pvalue if math.isfinite(r.pvalue) else HOLM_PLACEHOLDER_P for r in results]


def holm_family(results: Sequence[WilcoxonResult]) -> list[float]:
    """Holm-adjusted p-values (existing ``holm_adjust``) for one planned family of one-sided tests in one direction,
    in input order.

    The planned family is kept whole (owner rule 2026-11-18): a comparison without a usable p-value (e.g.
    ``inconclusive_sample``) is NOT dropped; it enters the adjustment with the placeholder 1.0 only. Its
    ``WilcoxonResult`` keeps its status and missing (NaN) raw p-value; the placeholder is not a computed p-value.
    An ``all_differences_zero`` result enters with its p-value 1.0 and keeps its status.
    """
    if not results:
        raise WilcoxonError("empty Holm family")
    if len({r.alternative for r in results}) != 1:
        raise WilcoxonError("a Holm family must contain tests in one direction only")
    return holm_adjust(holm_inputs(results))
