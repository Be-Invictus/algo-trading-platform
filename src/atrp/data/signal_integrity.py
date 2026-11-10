"""Signal-integrity harness (D43 decision 4): back-adjusted signal prices must give the same
positions as point-in-time adjusted prices, indicators must be scale-invariant, and a position at
t must not depend on any data after t. Used by the D43 tests now and as a gate for M2 strategies.

Definitions (raw = actual traded prices; events = (ex_date, factor k) with k = old/new price ratio):
- back-adjusted series: raw_s / prod{k_e : ex_e > s}           (all events, including future ones)
- point-in-time at t:   raw_s / prod{k_e : s < ex_e <= t}       (only events known at t)
The two differ on [.., t] by the constant prod{k_e : ex_e > t}, which a scale-invariant indicator
cannot see. Hence identical signals and no look-ahead from historical adjustment.
"""
from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import date

import numpy as np
import pandas as pd

Indicator = Callable[[pd.Series], pd.Series]   # price series -> position series in {0, 1} (or values)


def back_adjusted(raw: pd.Series, events: Sequence[tuple[date, float]]) -> pd.Series:
    out = raw.astype("float64").copy()
    idx = np.array(list(raw.index), dtype="datetime64[D]")
    for ex, k in events:
        out[idx < np.datetime64(ex, "D")] /= k
    return out


def point_in_time(raw: pd.Series, events: Sequence[tuple[date, float]], t: date) -> pd.Series:
    """Series up to and including t, adjusted only for events with ex-date <= t."""
    known = [(ex, k) for ex, k in events if ex <= t]
    upto = raw[[d <= t for d in raw.index]]
    return back_adjusted(upto, known)


def positions_match_point_in_time(indicator: Indicator, raw: pd.Series,
                                  events: Sequence[tuple[date, float]], dates: Sequence[date] | None = None,
                                  atol: float = 1e-9) -> list[date]:
    """Dates where the indicator's value at t differs between (a) the full back-adjusted series sliced
    to <= t and (b) the point-in-time series at t. Empty list = no look-ahead from adjustment."""
    full = back_adjusted(raw, events)
    bad = []
    for t in (dates or list(raw.index)):
        a = indicator(full[[d <= t for d in full.index]]).iloc[-1]
        b = indicator(point_in_time(raw, events, t)).iloc[-1]
        if not ((np.isnan(a) and np.isnan(b)) or abs(a - b) <= atol):
            bad.append(t)
    return bad


def is_scale_invariant(indicator: Indicator, series: pd.Series, factors: Sequence[float] = (0.1, 3.0, 99.0),
                       atol: float = 1e-9) -> bool:
    base = indicator(series)
    for c in factors:
        other = indicator(series * c)
        if not np.allclose(base.to_numpy(dtype=float), other.to_numpy(dtype=float), atol=atol, equal_nan=True):
            return False
    return True


def depends_only_on_past(indicator: Indicator, series: pd.Series, t: date, rng: np.random.Generator,
                         atol: float = 1e-12) -> bool:
    """True if the value at t is unchanged when every observation after t is replaced or removed."""
    a = indicator(series).loc[t]
    truncated = indicator(series[[d <= t for d in series.index]]).loc[t]
    perturbed = series.copy()
    after = np.array([d > t for d in series.index])
    perturbed[after] = perturbed[after] * rng.uniform(0.2, 5.0, after.sum())
    b = indicator(perturbed).loc[t]
    same = lambda x, y: (np.isnan(x) and np.isnan(y)) or abs(x - y) <= atol
    return same(a, truncated) and same(a, b)
