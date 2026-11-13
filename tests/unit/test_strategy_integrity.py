"""M2 U6 (M2-A3..A7): the three strategies through the EXISTING signal-integrity harness (atrp.data.signal_integrity).

The harness is used unchanged; each strategy is wrapped as an "indicator" (price Series -> positions) that sees only a
one-column ``signal_close`` frame — never execution prices or stock returns. Approved config parameters only.
- A3: integer {0, 1}, identical index, no NaN (the contract validator runs inside every call) and no internal shift
  (a jump at t changes target[t], never target[t+1]).
- A4/A5: ``depends_only_on_past`` at EVERY session (truncation + the harness's future perturbation), plus extra
  perturbation seeds.
- A6: ``is_scale_invariant`` at 0.1, 3 and 99.
- A7: ``positions_match_point_in_time`` with synthetic splits/bonuses (k = 2, 5, 10, 1.5) at every session.
Negative controls show the wrapper does not neutralise the harness.
"""
from __future__ import annotations

import csv
import math
from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from atrp.common.config import PROJECT_ROOT
from atrp.data.signal_integrity import depends_only_on_past, is_scale_invariant, positions_match_point_in_time
from atrp.strategies import Strategy
from atrp.strategies.config import build_strategies, load_strategies_config
from atrp.strategies.indicators import bollinger, sma, wilder_rsi

STRATEGIES = build_strategies(load_strategies_config())
NAMES = list(STRATEGIES)
D0 = date(2019, 1, 1)
REF = PROJECT_ROOT / "tests" / "fixtures" / "m2" / "indicator_reference.csv"
GAPS = (12, 13, 77, 150, 151, 152, 260)
FLAT = range(290, 315)


def fixture_series(n: int = 340) -> pd.Series:
    """Deterministic: 60-session sine cycle (8 %) + LCG noise (+/- 3) around 1000; 7 missing sessions; 25 flat.
    (60 sessions so the MA strategy, ready only after 200 valid closes, still crosses several times.)"""
    x, vals = 20261113, []
    for i in range(n):
        x = (1103515245 * x + 12345) % 2 ** 31
        noise = (x % 601 - 300) / 100.0
        vals.append(round(1000.0 * (1 + 0.08 * math.sin(2 * math.pi * i / 60)) + noise, 2))
    for i in FLAT:
        vals[i] = vals[FLAT.start]
    for i in GAPS:
        vals[i] = float("nan")
    return pd.Series(vals, index=[D0 + timedelta(days=i) for i in range(n)])


def reference_series() -> pd.Series:
    with open(REF, encoding="utf-8", newline="") as fh:
        rows = [r for r in csv.DictReader(fh) if r["series"] == "trend_noise"]
    vals = [float("nan") if r["close"] == "" else float(r["close"]) for r in rows]
    return pd.Series(vals, index=[D0 + timedelta(days=i) for i in range(len(vals))])


def as_indicator(st: Strategy):
    """Harness adapter: price Series -> validated positions (signal_close only)."""
    return lambda p: st.generate_positions(p.to_frame("signal_close"))


def transitions(pos: pd.Series) -> tuple[int, int]:
    d = pos.diff().dropna()
    return int((d == 1).sum()), int((d == -1).sum())


# ------------------------------------------------------------------------------------------------ fixture is meaningful

@pytest.mark.parametrize("name", NAMES)
def test_fixture_exercises_both_states_of_every_strategy(name):
    pos = as_indicator(STRATEGIES[name])(fixture_series())
    entries, exits = transitions(pos)
    assert entries >= 2 and exits >= 2, f"{name}: entries {entries}, exits {exits} — fixture too weak"


def test_no_decision_sits_within_rounding_distance_of_a_threshold():
    """Floating-point positions are only scale/split-invariant away from exact threshold equalities (D50 P5d:
    exact comparisons). The fixtures keep every non-flat decision > 1e-9 (relative) from its threshold; exact
    equalities occur only on flat windows (identical prices), which stay exact under any scaling."""
    rsi_cfg = load_strategies_config().strategies["rsi_14"]
    for s in (fixture_series(), reference_series()):
        c = s.to_numpy()
        fast, slow = sma(s, 50).to_numpy(), sma(s, 200).to_numpy()
        r = wilder_rsi(s, 14).to_numpy()
        bb = bollinger(s, 20, 2.0)
        lo, mid = bb["lower"].to_numpy(), bb["middle"].to_numpy()
        checks = {"ma fast-slow": (fast - slow) / slow, "rsi-entry": (r - rsi_cfg["entry_below"]) / 100,
                  "rsi-exit": (r - rsi_cfg["exit_above"]) / 100, "close-lower": (c - lo) / c,
                  "close-middle": (c - mid) / c}
        flat_window = np.array([np.nanmax(c[max(0, i - 19): i + 1]) == np.nanmin(c[max(0, i - 19): i + 1])
                                if not np.isnan(c[i]) else False for i in range(len(c))])
        for what, rel in checks.items():
            m = ~np.isnan(rel)
            tiny = m & (np.abs(np.where(m, rel, 1.0)) <= 1e-9)
            exact = tiny & (np.where(m, rel, 1.0) == 0)
            assert not (tiny & ~exact).any(), f"{what}: near-threshold values at {np.flatnonzero(tiny & ~exact)}"
            if what.startswith("close"):
                assert not (exact & ~flat_window).any(), f"{what}: exact equality outside a flat window"


# ------------------------------------------------------------------------------------------------ A3: no internal shift

@pytest.mark.parametrize("name,values,t", [
    ("ma_50_200", [100.0] * 205 + [200.0] + [200.0] * 4, 205),       # tie (0) until the jump, then fast > slow
    ("rsi_14", [100.0 + i for i in range(30)] + [50.0] + [50.0] * 4, 30),   # RSI 100 then a crash -> RSI < 30
    ("bollinger_20_2", [100.0] * 25 + [80.0] + [80.0] * 4, 25),       # sigma 0 then a drop -> close < lower
])
def test_a_jump_at_t_changes_the_target_at_t_not_t_plus_1(name, values, t):
    s = pd.Series(values, index=[D0 + timedelta(days=i) for i in range(len(values))])
    pos = as_indicator(STRATEGIES[name])(s)
    assert pos.dtype == np.int64 and pos.index.equals(s.index) and not pos.isna().any()
    assert pos.iloc[t - 1] == 0 and pos.iloc[t] == 1, f"{name}: {pos.iloc[t - 2:t + 2].tolist()}"


# ------------------------------------------------------------------------------------------------ A4 / A5

@pytest.mark.parametrize("name", NAMES)
def test_depends_only_on_past_at_every_session(name):
    ind, s = as_indicator(STRATEGIES[name]), fixture_series()
    bad = [t for i, t in enumerate(s.index) if not depends_only_on_past(ind, s, t, np.random.default_rng(1000 + i))]
    assert bad == [], f"{name}: position at t changed by truncation or future perturbation at {bad[:5]} " \
                      f"({len(bad)} sessions)"


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("seed", [7, 42, 20261113])
def test_extra_future_perturbations_never_change_earlier_positions(name, seed):
    ind, s = as_indicator(STRATEGIES[name]), fixture_series()
    rng = np.random.default_rng(seed)
    bad = [t for t in s.index[::5] if not depends_only_on_past(ind, s, t, rng)]
    assert bad == [], f"{name} (seed {seed}): future data changed the position at {bad[:5]}"


@pytest.mark.parametrize("name", NAMES)
def test_depends_only_on_past_on_the_reference_series(name):
    ind, s = as_indicator(STRATEGIES[name]), reference_series()
    bad = [t for i, t in enumerate(s.index) if not depends_only_on_past(ind, s, t, np.random.default_rng(i))]
    assert bad == [], f"{name}: {bad[:5]}"


# ------------------------------------------------------------------------------------------------ A6

@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("which", ["fixture", "reference"])
def test_scale_invariant_at_the_approved_factors(name, which):
    ind = as_indicator(STRATEGIES[name])
    s = fixture_series() if which == "fixture" else reference_series()
    if not is_scale_invariant(ind, s, factors=(0.1, 3.0, 99.0)):
        base = ind(s)
        diffs = {c: list(s.index[(ind(s * c) != base).to_numpy()][:5]) for c in (0.1, 3.0, 99.0)}
        pytest.fail(f"{name}: positions change under scaling: {diffs}")


# ------------------------------------------------------------------------------------------------ A7

def raw_with_splits(s: pd.Series):
    """Actual traded prices: a 2:1 split, a 1:5 and a 1:10 face-value split and a 3:2 bonus inside the sample."""
    events = [(s.index[60], 2.0), (s.index[180], 5.0), (s.index[230], 10.0), (s.index[275], 1.5)]
    raw = s.copy()
    for ex, k in events:
        raw[[d >= ex for d in raw.index]] /= k                     # raw price falls by k on the ex-date
    return raw, events


@pytest.mark.parametrize("name", NAMES)
def test_back_adjusted_positions_match_point_in_time_at_every_session(name):
    raw, events = raw_with_splits(fixture_series())
    bad = positions_match_point_in_time(as_indicator(STRATEGIES[name]), raw, events)
    assert bad == [], f"{name}: back-adjusted and point-in-time positions differ at {bad[:5]} ({len(bad)})"


# ------------------------------------------------------------------------------------------------ negative controls

class _Peek(Strategy):
    """Look-ahead: long when TOMORROW's close is higher."""

    def _generate_positions(self, sig):
        c = sig["signal_close"]
        return (c.shift(-1) > c).astype("int64")


class _Absolute(Strategy):
    """Not scale-invariant: long above an absolute price level."""

    def _generate_positions(self, sig):
        return (sig["signal_close"] > 1000.0).astype("int64")


class _Shifted(Strategy):
    """Internal shift: yesterday's level rule (a jump at t moves target[t+1])."""

    def _generate_positions(self, sig):
        c = sig["signal_close"]
        return (c.shift(1) > 150.0).astype("int64")


def test_harness_still_detects_broken_strategies_through_the_wrapper():
    s = fixture_series()
    peek, absolute = as_indicator(_Peek("peek", {})), as_indicator(_Absolute("abs", {}))
    assert not all(depends_only_on_past(peek, s, t, np.random.default_rng(1)) for t in s.index[20:60])
    assert not is_scale_invariant(absolute, s)
    raw, events = raw_with_splits(s)
    assert positions_match_point_in_time(absolute, raw, events) != []
    jump = pd.Series([100.0] * 10 + [200.0] * 3, index=[D0 + timedelta(days=i) for i in range(13)])
    shifted = as_indicator(_Shifted("shift", {}))(jump)
    assert shifted.iloc[10] == 0 and shifted.iloc[11] == 1             # the A3 check above would reject this
