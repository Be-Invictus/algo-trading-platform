"""D43 T1-T3: back-adjustment introduces no look-ahead; indicators are scale-invariant; positions
depend only on data up to t. Reference indicators mirror the planned M2 rules (MA 50/200 is shrunk
to 5/20 so short synthetic series exercise it); M2 strategies must pass the same harness."""
from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from atrp.data.signal_integrity import (back_adjusted, depends_only_on_past, is_scale_invariant,
                                        point_in_time, positions_match_point_in_time)

D0 = date(2020, 1, 1)


def series(n=160, seed=7) -> pd.Series:
    rng = np.random.default_rng(seed)
    p = 500 * np.exp(np.cumsum(rng.normal(0, 0.02, n)))
    return pd.Series(p, index=[D0 + timedelta(days=i) for i in range(n)])


def raw_with_events(seed=7):
    """Actual traded prices with a 2:1 split, a 10% demerger drop and a 1.1 bonus inside the sample."""
    s = series(seed=seed)
    events = [(s.index[40], 2.0), (s.index[90], 1.0 / 0.9), (s.index[130], 1.1)]
    raw = s.copy()
    for ex, k in events:
        raw[[d >= ex for d in raw.index]] /= k       # raw price falls by k on the ex-date
    return raw, events


def ma_cross(p: pd.Series, fast=5, slow=20) -> pd.Series:
    f, s = p.rolling(fast).mean(), p.rolling(slow).mean()
    return (f > s).astype(float).where(s.notna())


def rsi_state(p: pd.Series, n=14, lo=30, hi=70) -> pd.Series:
    d = p.diff()
    up = d.clip(lower=0).rolling(n).mean()
    dn = (-d.clip(upper=0)).rolling(n).mean()
    rsi = 100 - 100 / (1 + up / dn)
    pos, out = 0.0, []
    for r in rsi:
        if np.isnan(r):
            out.append(np.nan)
            continue
        if r < lo:
            pos = 1.0
        elif r > hi:
            pos = 0.0
        out.append(pos)
    return pd.Series(out, index=p.index)


def bollinger_state(p: pd.Series, n=20, k=2.0) -> pd.Series:
    m, sd = p.rolling(n).mean(), p.rolling(n).std()
    pos, out = 0.0, []
    for x, mid, s in zip(p, m, sd):
        if np.isnan(mid):
            out.append(np.nan)
            continue
        if x < mid - k * s:
            pos = 1.0
        elif x > mid:
            pos = 0.0
        out.append(pos)
    return pd.Series(out, index=p.index)


INDICATORS = [ma_cross, rsi_state, bollinger_state]


# ---------------------------------------------------------------- T1 point-in-time equivalence

@pytest.mark.parametrize("ind", INDICATORS, ids=lambda f: f.__name__)
@pytest.mark.parametrize("seed", [1, 7, 42])
def test_t1_back_adjusted_equals_point_in_time(ind, seed):
    raw, events = raw_with_events(seed)
    assert positions_match_point_in_time(ind, raw, events) == []


def test_t1_back_adjustment_removes_event_jumps_but_point_in_time_uses_only_past_events():
    raw, events = raw_with_events()
    full = back_adjusted(raw, events)
    ex = events[0][0]
    i = list(raw.index).index(ex)
    assert abs(raw.iloc[i] / raw.iloc[i - 1] - 1) > 0.4          # raw split drop
    assert abs(full.iloc[i] / full.iloc[i - 1] - 1) < 0.1         # removed in the signal series
    pit = point_in_time(raw, events, raw.index[i - 1])            # before the split is known
    assert pit.iloc[-1] == raw.iloc[i - 1]                         # nothing adjusted yet


def test_t1_detects_a_non_scale_invariant_indicator():
    raw, events = raw_with_events()
    absolute_threshold = lambda p: (p > 300.0).astype(float)      # uses an absolute price level
    assert positions_match_point_in_time(absolute_threshold, raw, events) != []


# ---------------------------------------------------------------- T2 scale invariance (gate for M2)

@pytest.mark.parametrize("ind", INDICATORS, ids=lambda f: f.__name__)
def test_t2_reference_indicators_are_scale_invariant(ind):
    assert is_scale_invariant(ind, series())


def test_t2_gate_rejects_absolute_level_rules():
    assert not is_scale_invariant(lambda p: (p > 300.0).astype(float), series())


# ---------------------------------------------------------------- T3 no dependence on future data

@pytest.mark.parametrize("ind", INDICATORS, ids=lambda f: f.__name__)
def test_t3_position_at_t_ignores_data_after_t(ind):
    s = series()
    rng = np.random.default_rng(0)
    for t in s.index[25::15]:
        assert depends_only_on_past(ind, s, t, rng)


def test_t3_future_corporate_action_factor_does_not_change_past_positions():
    raw, events = raw_with_events()
    t = raw.index[60]
    base = ma_cross(back_adjusted(raw, events)[[d <= t for d in raw.index]]).iloc[-1]
    more = events + [(raw.index[150], 5.0)]                       # an extra FUTURE event
    alt = ma_cross(back_adjusted(raw, more)[[d <= t for d in raw.index]]).iloc[-1]
    assert base == alt


def test_t3_detects_a_lookahead_indicator():
    s = series()
    peek = lambda p: (p.shift(-1) > p).astype(float)              # uses tomorrow's price
    assert not depends_only_on_past(peek, s, s.index[50], np.random.default_rng(1))
