"""M2 U4 (M2-A8): missing / unverified closes and warm-up — D44 M3-4, D45 M2-D4, D50 C4.

Rules verified: a missing (or unverified, blanked by the loader) close makes no new decision and holds the previous
target; indicators use valid closes only and are never forward-filled; warm-up counts valid closes (MA 200, RSI 15,
Bollinger 20). Hand cases are chosen so that a forward-filled price would give a DIFFERENT answer.
"""
from __future__ import annotations

import csv
from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest
import yaml

from atrp.common.config import PROJECT_ROOT
from atrp.strategies import BollingerStrategy, MovingAverageLevel, WilderRsiStrategy, validate_positions
from atrp.strategies.indicators import bollinger, sma, wilder_rsi

CONFIG = yaml.safe_load((PROJECT_ROOT / "config" / "strategies.yaml").read_text(encoding="utf-8"))["strategies"]
REF = PROJECT_ROOT / "tests" / "fixtures" / "m2" / "indicator_reference.csv"


def sig(values) -> pd.DataFrame:
    idx = pd.Index([date(2020, 1, 1) + timedelta(days=i) for i in range(len(values))], name="session_date")
    return pd.DataFrame({"signal_close": [np.nan if v is None else float(v) for v in values]}, index=idx)


def ma_small():
    return MovingAverageLevel("ma", {**CONFIG["ma_50_200"], "fast_window": 2, "slow_window": 3,
                                     "warmup_valid_closes": 3})


def rsi_small():
    return WilderRsiStrategy("rsi", {**CONFIG["rsi_14"], "period": 2, "warmup_valid_closes": 3})


def bb_small():
    return BollingerStrategy("bb", {**CONFIG["bollinger_20_2"], "window": 2, "num_std": 0.5, "warmup_valid_closes": 2})


def approved():
    return [MovingAverageLevel("ma_50_200", CONFIG["ma_50_200"]), WilderRsiStrategy("rsi_14", CONFIG["rsi_14"]),
            BollingerStrategy("bollinger_20_2", CONFIG["bollinger_20_2"])]


def run(st, values) -> list[int]:
    return st.generate_positions(sig(values)).tolist()


# ------------------------------------------------------------------------------------------------ hand cases

@pytest.mark.parametrize("values,expected,why", [
    ([None, None, 1, 2, 3], [0, 0, 0, 0, 1], "leading gaps: ready at the 3rd VALID close (idx 4)"),
    ([1, 2, None, 3], [0, 0, 0, 1], "gap exactly where the 3rd session would be: 0 there; ready at idx 3"),
    ([1, 2, 3, None, 1.6], [0, 0, 1, 1, 1],
     "after entry: held through the gap; idx4 valid rows 1,2,3,1.6 -> fast 2.3 > slow 2.2 -> 1 "
     "(a forward-filled 3 would give slow 2.533 > fast -> 0)"),
    ([1, 2, 3, None, None, None, 1], [0, 0, 1, 1, 1, 1, 0],
     "three consecutive gaps held; first valid after the gap: rows 1,2,3,1 -> tie -> 0"),
    ([1, 2, 3, None, None], [0, 0, 1, 1, 1], "trailing gaps hold the last target"),
    ([3, 2, 1, None, None], [0, 0, 0, 0, 0], "flat target held through gaps"),
])
def test_ma_missing_data(values, expected, why):
    assert run(ma_small(), values) == expected, why


@pytest.mark.parametrize("values,expected,why", [
    ([3, 2, None, 1], [0, 0, 0, 1], "gap at the would-be readiness session; RSI 0 at the 3rd valid close -> entry"),
    ([3, 2, 1, None, None, 2, 3], [0, 0, 1, 1, 1, 1, 0],
     "entered at idx2; two gaps held; idx5 RSI 50 hold; idx6 RSI 75 -> exit"),
    ([3, 2, 1, 2, None, 3.5], [0, 0, 1, 1, 1, 0],
     "a gap after entry: held; next valid change +1.5 -> G 1.0, L 0.25 -> RSI 80 -> exit"),
    ([3, 2, 1, 2, None, 2.5], [0, 0, 1, 1, 1, 1],
     "next valid change +0.5 after the gap: G=(0.5+0.5)/2=0.5, L=0.25 -> RSI 66.7 -> hold "
     "(a forward-filled 2 adds a zero change: G 0.375, L 0.125 -> RSI 75 -> exit)"),
    ([5, 5, 5, None, None, None, None, None, 5], [0] * 9, "flat RSI 50 with five consecutive gaps: stays 0"),
    ([None, 3, 2, 1, None, 0.5], [0, 0, 0, 1, 1, 1], "leading gap; entry at the 3rd valid close; held"),
])
def test_rsi_missing_data(values, expected, why):
    assert run(rsi_small(), values) == expected, why


@pytest.mark.parametrize("values,expected,why", [
    ([None, 10, 8], [0, 0, 1], "leading gap; ready at the 2nd valid close; close 8 < lower 8.5 -> entry"),
    ([10, 8, None, None, 8], [0, 1, 1, 1, 0],
     "entered; two gaps held; idx4 window (8, 8): middle 8 == close -> exit "
     "(a forward-filled 8 would exit two sessions EARLIER)"),
    ([10, None, None, None, 8], [0, 0, 0, 0, 1], "first valid after three gaps uses the previous VALID close (10)"),
    ([10, 8, None, None], [0, 1, 1, 1], "trailing gaps hold"),
    ([10, 9, None, 8.6], [0, 1, 1, 1],
     "idx1 entry (9 < 9.25); gap held; idx3 window (9, 8.6): middle 8.8 > 8.6 -> hold"),
])
def test_bollinger_missing_data(values, expected, why):
    assert run(bb_small(), values) == expected, why


@pytest.mark.parametrize("make,values", [
    (ma_small, [1, 2, 3, None, 1.6]),
    (rsi_small, [3, 2, 1, 2, None, 2.5]),
    (bb_small, [10, 8, None, None, 8]),
])
def test_hand_cases_discriminate_against_forward_filling(make, values):
    """Sanity check of the test design: the forward-filled series gives a different target sequence (with the gap
    sessions treated as decisions), so the hand cases above would catch a forward-fill bug."""
    filled = pd.Series([np.nan if v is None else float(v) for v in values]).ffill().tolist()
    assert run(make(), values) != run(make(), filled)


def test_all_missing_gives_all_zero():
    for st in (ma_small(), rsi_small(), bb_small(), *approved()):
        assert run(st, [None] * 5) == [0] * 5


# ------------------------------------------------------------------------------------------------ readiness, approved

def readiness_series(kind: str) -> list[float]:
    """A series on which the strategy is long AT readiness: MA rising; RSI strictly falling (RSI 0);
    Bollinger flat 19 then a sharp drop (close 50 < lower 75.7)."""
    if kind == "ma":
        return [100.0 + i for i in range(260)]
    if kind == "rsi":
        return [500.0 - i for i in range(60)]
    return [100.0] * 19 + [50.0] + [50.0] * 20


@pytest.mark.parametrize("idx,kind,k", [(0, "ma", 200), (1, "rsi", 15), (2, "bb", 20)])
@pytest.mark.parametrize("gaps", ["none", "before", "at_readiness", "consecutive_before"])
def test_first_long_exactly_at_the_kth_valid_close(idx, kind, k, gaps):
    base = readiness_series(kind)
    vals: list[float | None] = list(base)
    if gaps == "before":
        vals = vals[:3] + [None] + vals[3:5] + [None] + vals[5:]
    elif gaps == "at_readiness":
        vals = vals[: k - 1] + [None] + vals[k - 1:]                    # the k-th SESSION is missing
    elif gaps == "consecutive_before":
        vals = vals[:5] + [None] * 4 + vals[5:]
    out = approved()[idx].generate_positions(sig(vals)).tolist()
    valid_pos = [i for i, v in enumerate(vals) if v is not None]
    ready_at = valid_pos[k - 1]
    assert out[:ready_at] == [0] * ready_at                             # never earlier, missing sessions included
    assert out[ready_at] == 1                                           # long exactly at the k-th valid close


# ------------------------------------------------------------------------------------------------ compaction property

def reference_closes() -> list[float]:
    with open(REF, encoding="utf-8", newline="") as fh:
        return [float(r["close"]) for r in csv.DictReader(fh) if r["series"] == "trend_noise" and r["close"]]


def expand(compact_positions: list[int], mask: list[bool]) -> list[int]:
    """Valid sessions take the compacted series' target; a missing session holds the previous target (0 at start)."""
    out, j, cur = [], 0, 0
    for valid in mask:
        if valid:
            cur = compact_positions[j]
            j += 1
        out.append(cur)
    return out


def gap_masks(n: int, base_positions: list[list[int]]) -> list[list[bool]]:
    """Seeded random gaps plus targeted ones: a 6-session run; each strategy's readiness session; the two sessions
    after every entry and exit of each strategy on the gap-free series."""
    masks = []
    for seed in range(6):
        rng = np.random.default_rng(seed)
        m = (rng.random(n) > 0.1).tolist()
        start = int(rng.integers(20, n - 10))
        for i in range(start, start + 6):
            m[i] = False
        masks.append(m)
    for k in (15, 20, 200):
        m = [True] * n
        m[k - 1] = False
        masks.append(m)
    for pos in base_positions:
        m = [True] * n
        for i in range(1, n):
            if pos[i] != pos[i - 1]:
                for d in (0, 1):
                    if i + d < n:
                        m[i + d] = False
        masks.append(m)
    return masks


def test_gapped_positions_equal_compacted_positions_mapped_back():
    closes = reference_closes()
    n = len(closes)
    strategies = approved()
    base = [st.generate_positions(sig(closes)).tolist() for st in strategies]
    assert all(0 < sum(p) < n for p in base[1:])                        # RSI and Bollinger change state on this series
    for mask in gap_masks(n, base):
        gapped = [c if keep else None for c, keep in zip(closes, mask)]
        compact = [c for c, keep in zip(closes, mask) if keep]
        for st in strategies:
            got = st.generate_positions(sig(gapped))
            assert validate_positions(got, sig(gapped).index) is got and got.dtype == np.int64
            assert got.tolist() == expand(st.generate_positions(sig(compact)).tolist(), mask), st.name


def test_indicators_resume_bit_identically_after_gaps():
    closes = reference_closes()
    n = len(closes)
    mask = [True] * n
    for i in (5, 6, 7, 40, 41, 120, 121, 122, 123, 124, 230):
        mask[i] = False
    gapped = pd.Series([c if keep else np.nan for c, keep in zip(closes, mask)])
    compact = pd.Series([c for c, keep in zip(closes, mask) if keep])
    valid = np.array(mask)
    for name, fn in (("sma50", lambda s: sma(s, 50)), ("sma200", lambda s: sma(s, 200)),
                     ("rsi14", lambda s: wilder_rsi(s, 14)), ("bb_lower", lambda s: bollinger(s, 20, 2.0)["lower"]),
                     ("bb_middle", lambda s: bollinger(s, 20, 2.0)["middle"])):
        g, c = fn(gapped).to_numpy(), fn(compact).to_numpy()
        assert np.isnan(g[~valid]).all(), name                          # nothing at missing sessions (no fill)
        assert np.array_equal(g[valid], c, equal_nan=True), name        # identical to the gap-free computation
