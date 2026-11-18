"""S6 statistics finish: replicate-level regime-sliced Sharpe-difference statistic and one-sided percentile bounds
(PLANNING §6.6.7, D24 — still Conditional; owner decisions S6-B1–S6-B12 of 2026-11-18).

Synthetic-test scope only under Path B (E3): H1/H2/H3 are "not evaluated (time)"; no real-data run is authorised and
nothing produced by this module is an ATRP research finding unless a later, approved experiment produces it.

Statistic (single regime set, e.g. trending = bull ∪ bear; the H2 combined statistic D = Δ(sideways) − Δ(trending)
is deliberately NOT implemented, owner decision S6-B9):

- inputs are aligned to the common session calendar of the evaluation window (T return sessions): per strategy a
  daily-return panel (T × stocks; ledger-equity returns, NaN = no valid return) and the share positions at close t−1
  and close t (needed for the T1 flat-cell rule), plus one regime label per session (``regime_slicing.attribute``);
- one replicate = one row of ``stationary_bootstrap_indices``; the row is applied unchanged (``bootstrap.resample``)
  to both strategies' return and share panels and to the labels, so labels travel with the sampled dates (S6-B10);
- per eligible stock, the selected observations are the sampled positions whose label is in the relevant regime set
  and where BOTH strategies have a valid return (common mask, S6-B4). Repeated positions count separately (S6-B3). NaN is
  never filled;
- the stock is dropped from that replicate if it has fewer than ``MIN_VALID_SESSIONS`` (20) selected observations,
  or if either strategy's Sharpe is undefined under the unchanged T1 rules (``metrics.sharpe``: ``flat_cell`` from
  the carried share positions, ``zero_std``) (S6-B5). Each drop is recorded with stock and reason;
- difference = Sharpe_A − Sharpe_B (T1 Sharpe: excess r − rf_daily, ddof = 1, × √sessions_per_year; S6-B8);
  replicate statistic T_b = mean of the differences of the usable eligible stocks; NaN if none is usable (S6-B6);
- the original-sample point estimate applies the same rules to the identity sequence 0..T−1.

Monitoring (S6-B1, S6-B2): a replicate is affected if at least one eligible stock was dropped (a replicate with no usable
stock is affected). ``affected_fraction = affected / B`` per comparison, B = requested replicates; strictly
greater than 1 % → ``limitation_flag`` (a reported limitation; it does NOT by itself make a bound inconclusive).

Bounds (S6-B6, S6-B7): percentile method, one-sided, p = α / m = 0.05 / 3. Lower bound ``quantile(T, p)``, upper bound
``quantile(T, 1 − p)``, NumPy ``method="linear"`` (type 7: h = (B − 1)·p, interpolate between order statistics
⌊h⌋ and ⌈h⌉). They bound the cross-stock MEAN difference (not the Wilcoxon pseudo-median). If any replicate has no
usable stock the bounds are invalid (reason ``replicate_without_usable_stocks``) — no NaN is dropped or imputed.

L (mean block length), B and the seed are required arguments with no defaults (S6-B12); one index matrix is drawn per
call and shared by every comparison passed to that call (S6-B10). Sensitivity runs (L = 10 / 40) are separate calls,
hence separate draws; their seeds are an owner decision. No experiment seed is chosen here.

Memory: the sampler returns the full (B, T) int64 matrix (≈ 0.24 GB at B = 10,000, T ≈ 2,950); it is used as is,
without batching, so the draw order is the sampler's own.
"""
from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from typing import Mapping, Sequence

import numpy as np

from atrp.analytics.bootstrap import BootstrapError, resample, stationary_bootstrap_indices
from atrp.analytics.metrics import sharpe
from atrp.analytics.regime_slicing import UNLABELLED
from atrp.analytics.regimes import LABELS

MIN_VALID_SESSIONS = 20                # PLANNING §6.6.7: fewer than 20 valid sessions → dropped from that replicate
AFFECTED_LIMIT = 0.01                  # PLANNING §6.6.7: > 1 % affected replicates → flagged as a limitation (S6-B1)
ALPHA = 0.05                           # owner decision 2026-11-18
FAMILY_SIZE = 3                        # Bonferroni over the 3 technical-strategy comparisons (§6.6.7)
QUANTILE_METHOD = "linear"             # owner decision 2026-11-18 (S6-B7): NumPy type-7 interpolation
P_LOWER = ALPHA / FAMILY_SIZE          # lower one-sided bound at level 1 − α/m
P_UPPER = 1.0 - P_LOWER                # upper one-sided bound at level 1 − α/m

INSUFFICIENT_VALID = "fewer_than_min_valid_sessions"
NO_USABLE_STOCKS = "replicate_without_usable_stocks"


@dataclass(frozen=True)
class StrategyPanel:
    """One strategy's aligned panels (T return sessions × stocks).

    ``returns[t, s]``: daily ledger-equity return of interval t (NaN = no valid return). ``shares_prev[t, s]`` and
    ``shares[t, s]``: shares held at close t−1 and at close t (T1 flat-cell rule); finite and ≥ 0 wherever the
    return is valid."""
    returns: np.ndarray
    shares_prev: np.ndarray
    shares: np.ndarray


@dataclass(frozen=True)
class Comparison:
    """Strategy A vs strategy B on the same stocks; ``eligible`` is fixed once on the original sample (caller)."""
    stocks: tuple[str, ...]
    a: StrategyPanel
    b: StrategyPanel
    eligible: tuple[str, ...]


@dataclass(frozen=True)
class ReplicateValue:
    statistic: float                           # mean Sharpe_A − Sharpe_B over usable stocks; NaN if none usable
    n_used: int
    dropped: tuple[tuple[str, str], ...]       # (stock, reason), in eligible order


@dataclass(frozen=True)
class PercentileBounds:
    valid: bool
    reason: str | None                         # None when valid; NO_USABLE_STOCKS otherwise
    lower: float                               # NaN when invalid
    upper: float
    p_lower: float
    p_upper: float
    method: str
    n_replicates: int
    n_invalid_replicates: int


@dataclass(frozen=True)
class BootstrapDistribution:
    """Bootstrap distribution of one comparison on one index matrix."""
    point_estimate: ReplicateValue             # original (non-resampled) sample, same rules
    statistics: np.ndarray                     # (B,) replicate statistics T_b (NaN = no usable stock)
    n_dropped: np.ndarray                      # (B,) dropped eligible stocks per replicate
    dropped: tuple[tuple[int, str, str], ...]  # (replicate, stock, reason) for every drop
    n_replicates: int                          # B = denominator of affected_fraction
    affected_count: int
    affected_fraction: float
    limitation_flag: bool                      # affected_fraction > AFFECTED_LIMIT (reported; not a verdict)
    invalid_replicates: int                    # replicates with no usable stock
    bounds: PercentileBounds
    relevant_regimes: tuple[str, ...]
    eligible: tuple[str, ...]


@dataclass(frozen=True)
class BootstrapRun:
    """One index draw (one L, B, seed) shared by every comparison in ``distributions`` (S6-B10)."""
    mean_block_length: float
    n_replicates: int
    seed: int
    n_sessions: int
    indices_sha256: str
    distributions: dict[str, BootstrapDistribution]


# ---------------------------------------------------------------- validation

def _panel(a: object, name: str, shape: tuple[int, int] | None) -> np.ndarray:
    arr = np.asarray(a, dtype="float64")
    if arr.ndim != 2:
        raise BootstrapError(f"{name} must be a 2-D (sessions x stocks) array")
    if shape is not None and arr.shape != shape:
        raise BootstrapError(f"{name} has shape {arr.shape}, expected {shape}")
    return arr


def _check_comparison(c: Comparison, n_sessions: int | None) -> tuple[np.ndarray, ...]:
    stocks = tuple(c.stocks)
    if not stocks or len(set(stocks)) != len(stocks):
        raise BootstrapError("stocks must be non-empty and unique")
    elig = tuple(c.eligible)
    if not elig:
        raise BootstrapError("no eligible stocks")
    if len(set(elig)) != len(elig) or not set(elig) <= set(stocks):
        raise BootstrapError("eligible stocks must be unique and a subset of stocks")
    ra = _panel(c.a.returns, "a.returns", None)
    if n_sessions is not None and ra.shape[0] != n_sessions:
        raise BootstrapError(f"panels have {ra.shape[0]} sessions, labels have {n_sessions}")
    if ra.shape[1] != len(stocks):
        raise BootstrapError("panel columns must equal the number of stocks")
    shape = ra.shape
    arrays = [ra, _panel(c.a.shares_prev, "a.shares_prev", shape), _panel(c.a.shares, "a.shares", shape),
              _panel(c.b.returns, "b.returns", shape), _panel(c.b.shares_prev, "b.shares_prev", shape),
              _panel(c.b.shares, "b.shares", shape)]
    for ret, sp, sh, side in ((arrays[0], arrays[1], arrays[2], "a"), (arrays[3], arrays[4], arrays[5], "b")):
        if np.isinf(ret).any():
            raise BootstrapError(f"{side}.returns contains infinite values")
        ok = ~np.isnan(ret)
        for s, nm in ((sp, "shares_prev"), (sh, "shares")):
            v = s[ok]
            if not np.isfinite(v).all() or (v < 0).any():
                raise BootstrapError(f"{side}.{nm} must be finite and >= 0 wherever the return is valid")
    cols = np.array([stocks.index(s) for s in elig], dtype=np.int64)
    return tuple(x[:, cols] for x in arrays)


def _check_labels(labels: Sequence[str]) -> np.ndarray:
    lab = np.asarray(list(labels), dtype=object)
    if lab.ndim != 1 or lab.size == 0:
        raise BootstrapError("labels must be a non-empty 1-D sequence (one per return session)")
    bad = {v for v in lab.tolist() if v not in (*LABELS, UNLABELLED)}
    if bad:
        raise BootstrapError(f"unknown regime labels: {sorted(map(str, bad))}")
    return lab


def _check_relevant(relevant: Sequence[str]) -> tuple[str, ...]:
    rel = tuple(dict.fromkeys(relevant))
    if not rel or not set(rel) <= set(LABELS):
        raise BootstrapError(f"relevant regimes must be a non-empty subset of {LABELS} (never 'unlabelled')")
    return rel


def _check_params(rf_daily: float, sessions_per_year: int) -> None:
    if isinstance(rf_daily, bool) or not isinstance(rf_daily, (int, float)) or not math.isfinite(rf_daily):
        raise BootstrapError(f"rf_daily must be a finite number, got {rf_daily!r}")
    if isinstance(sessions_per_year, bool) or not isinstance(sessions_per_year, int) or sessions_per_year <= 0:
        raise BootstrapError(f"sessions_per_year must be a positive int, got {sessions_per_year!r}")


def _check_indices(indices: object, n_sessions: int) -> np.ndarray:
    idx = np.asarray(indices)
    if idx.ndim != 2 or idx.shape[0] < 1 or idx.shape[1] != n_sessions or not np.issubdtype(idx.dtype, np.integer):
        raise BootstrapError(f"indices must be a (B >= 1, {n_sessions}) integer array")
    if idx.min() < 0 or idx.max() >= n_sessions:
        raise BootstrapError("indices out of range")
    return idx


# ---------------------------------------------------------------- one replicate

def _replicate(arrays: tuple[np.ndarray, ...], in_regime: np.ndarray, eligible: tuple[str, ...], rf_daily: float,
               sessions_per_year: int) -> ReplicateValue:
    ra, sa_prev, sa, rb, sb_prev, sb = arrays
    valid = ~np.isnan(ra) & ~np.isnan(rb) & in_regime[:, None]          # common A/B mask in the regime set (S6-B4)
    counts = valid.sum(axis=0)                                          # repeated positions count separately (S6-B3)
    diffs: list[float] = []
    dropped: list[tuple[str, str]] = []
    for j, stock in enumerate(eligible):
        if counts[j] < MIN_VALID_SESSIONS:
            dropped.append((stock, INSUFFICIENT_VALID))
            continue
        sel = valid[:, j]
        values = []
        reasons = []
        for side, r, sp, sh in (("strategy_a", ra, sa_prev, sa), ("strategy_b", rb, sb_prev, sb)):
            flat = bool(((sp[sel, j] == 0) & (sh[sel, j] == 0)).all())  # T1 flat-cell rule on carried positions
            m = sharpe(r[sel, j] - rf_daily, sessions_per_year, flat=flat)
            values.append(m.value)
            if not m.defined:
                reasons.append(f"{side}:{m.reason}")
        if reasons:
            dropped.append((stock, "|".join(reasons)))
            continue
        diffs.append(values[0] - values[1])
    stat = float(np.mean(diffs)) if diffs else math.nan
    return ReplicateValue(stat, len(diffs), tuple(dropped))


def replicate_statistic(comparison: Comparison, labels: Sequence[str], relevant: Sequence[str],
                        positions: Sequence[int], *, rf_daily: float, sessions_per_year: int) -> ReplicateValue:
    """Statistic for one sequence of sampled session positions (``range(T)`` = the original sample)."""
    _check_params(rf_daily, sessions_per_year)
    lab = _check_labels(labels)
    rel = _check_relevant(relevant)
    arrays = _check_comparison(comparison, lab.size)
    idx = _check_indices(np.asarray(positions)[None, :], lab.size)[0]
    return _replicate(tuple(resample(arrays, idx)), np.isin(lab[idx], rel), tuple(comparison.eligible),
                      rf_daily, sessions_per_year)


# ---------------------------------------------------------------- bounds and distributions

def percentile_bounds(statistics: Sequence[float] | np.ndarray) -> PercentileBounds:
    """One-sided percentile bounds at p = α/m and 1 − α/m (NumPy ``method="linear"``); invalid if any NaN (S6-B6)."""
    s = np.asarray(statistics, dtype="float64")
    if s.ndim != 1 or s.size == 0:
        raise BootstrapError("statistics must be a non-empty 1-D array")
    if np.isinf(s).any():
        raise BootstrapError("statistics contain infinite values")
    n_invalid = int(np.isnan(s).sum())
    if n_invalid:
        return PercentileBounds(False, NO_USABLE_STOCKS, math.nan, math.nan, P_LOWER, P_UPPER, QUANTILE_METHOD,
                                int(s.size), n_invalid)
    lower = float(np.quantile(s, P_LOWER, method=QUANTILE_METHOD))
    upper = float(np.quantile(s, P_UPPER, method=QUANTILE_METHOD))
    return PercentileBounds(True, None, lower, upper, P_LOWER, P_UPPER, QUANTILE_METHOD, int(s.size), 0)


def distribution_from_indices(comparison: Comparison, labels: Sequence[str], relevant: Sequence[str],
                              indices: np.ndarray, *, rf_daily: float, sessions_per_year: int) -> BootstrapDistribution:
    """Bootstrap distribution of one comparison on a given (B, T) index matrix (each row applied to every panel)."""
    _check_params(rf_daily, sessions_per_year)
    lab = _check_labels(labels)
    rel = _check_relevant(relevant)
    arrays = _check_comparison(comparison, lab.size)
    idx = _check_indices(indices, lab.size)
    elig = tuple(comparison.eligible)
    in_rel = np.isin(lab, rel)
    point = _replicate(arrays, in_rel, elig, rf_daily, sessions_per_year)
    b = idx.shape[0]
    stats = np.empty(b, dtype="float64")
    n_dropped = np.zeros(b, dtype=np.int64)
    dropped: list[tuple[int, str, str]] = []
    for i in range(b):
        row = idx[i]
        rv = _replicate(tuple(resample(arrays, row)), in_rel[row], elig, rf_daily, sessions_per_year)
        stats[i] = rv.statistic
        n_dropped[i] = len(rv.dropped)
        dropped.extend((i, s, r) for s, r in rv.dropped)
    affected = int((n_dropped > 0).sum())
    fraction = affected / b
    return BootstrapDistribution(point, stats, n_dropped, tuple(dropped), b, affected, fraction,
                                 fraction > AFFECTED_LIMIT, int(np.isnan(stats).sum()), percentile_bounds(stats),
                                 rel, elig)


def bootstrap_comparisons(comparisons: Mapping[str, Comparison], labels: Sequence[str], relevant: Sequence[str], *,
                          mean_block_length: float, n_replicates: int, seed: int, rf_daily: float,
                          sessions_per_year: int) -> BootstrapRun:
    """Draw ONE stationary-bootstrap index matrix (L, B, seed) and apply it to every comparison (S6-B10)."""
    if not comparisons:
        raise BootstrapError("need at least one comparison")
    lab = _check_labels(labels)
    idx = stationary_bootstrap_indices(lab.size, mean_block_length, n_replicates, seed)
    sha = hashlib.sha256(np.ascontiguousarray(idx, dtype="<i8").tobytes()).hexdigest()
    dists = {name: distribution_from_indices(c, lab.tolist(), relevant, idx, rf_daily=rf_daily,
                                             sessions_per_year=sessions_per_year)
             for name, c in comparisons.items()}
    return BootstrapRun(float(mean_block_length), int(n_replicates), int(seed), int(lab.size), sha, dists)
