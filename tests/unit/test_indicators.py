"""M2 U2 (M2-A1): SMA, Wilder RSI and Bollinger against INDEPENDENT references.

Two independent sources of expected values, neither computed with the code under test:
1. ``tests/fixtures/m2/indicator_reference.csv``, produced by ``generate_indicator_reference.py`` (exact Fraction
   arithmetic, 60-digit Decimal square roots, plain loops; imports nothing from atrp, numpy or pandas). Its SHA-256 is
   pinned and the test re-runs the generator in memory to confirm the CSV is exactly what it produces.
2. Small examples calculated by hand, written out in the comments below.
Tolerance 1e-9 (M2-A1); flat windows, RSI 50/100/0 and warm-up boundaries are checked exactly.
"""
from __future__ import annotations

import csv
import hashlib
import importlib.util
import math
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from atrp.common.config import PROJECT_ROOT
from atrp.strategies.indicators import IndicatorInputError, bollinger, sma, wilder_rsi

FIX = PROJECT_ROOT / "tests" / "fixtures" / "m2"
REF_CSV = FIX / "indicator_reference.csv"
REF_SHA256 = "295b8ff5f47ca3ecc4f36aa0d692ca8257f3fab8509d3c8527670b517be14022"
TOL = 1e-9


def series(values) -> pd.Series:
    idx = pd.Index([date(2020, 1, 1) + timedelta(days=i) for i in range(len(values))], name="session_date")
    return pd.Series([np.nan if v is None else v for v in values], index=idx, dtype="float64")


def load_reference() -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    with open(REF_CSV, encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            out.setdefault(r["series"], []).append(r)
    return out


def num(s: str) -> float:
    return float("nan") if s == "" else float(s)


def assert_matches(actual: pd.Series, expected: list[str], what: str) -> None:
    exp = np.array([num(s) for s in expected])
    act = actual.to_numpy()
    assert np.array_equal(np.isnan(act), np.isnan(exp)), f"{what}: defined/undefined sessions differ"
    m = ~np.isnan(exp)
    worst = float(np.max(np.abs(act[m] - exp[m]))) if m.any() else 0.0
    assert worst <= TOL, f"{what}: max abs error {worst}"


# ------------------------------------------------------------------------------------------------ fixture integrity

def test_reference_fixture_is_pinned_and_reproducible():
    assert hashlib.sha256(REF_CSV.read_bytes()).hexdigest() == REF_SHA256
    spec = importlib.util.spec_from_file_location("m2_ref_gen", FIX / "generate_indicator_reference.py")
    gen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gen)
    rows = gen.build_rows()
    committed = [r for rs in load_reference().values() for r in rs]
    assert [{k: str(v) for k, v in r.items()} for r in rows] == committed


# ------------------------------------------------------------------------------------------------ reference matches

@pytest.mark.parametrize("sid", ["trend_noise", "flat_up_down", "short"])
def test_indicators_match_the_independent_reference(sid):
    rows = load_reference()[sid]
    s = series([None if r["close"] == "" else float(r["close"]) for r in rows])
    col = lambda k: [r[k] for r in rows]
    assert_matches(sma(s, 3), col("sma3"), "sma3")
    assert_matches(sma(s, 50), col("sma50"), "sma50")
    assert_matches(sma(s, 200), col("sma200"), "sma200")
    assert_matches(wilder_rsi(s, 2), col("rsi2"), "rsi2")
    assert_matches(wilder_rsi(s, 14), col("rsi14"), "rsi14")
    bb = bollinger(s, 20, 2.0, ddof=0)
    assert_matches(bb["middle"], col("bb20_mid"), "bb20 middle")
    assert_matches(bb["upper"], col("bb20_up"), "bb20 upper")
    assert_matches(bb["lower"], col("bb20_low"), "bb20 lower")


def test_flat_window_and_one_sided_values_are_exact():
    rows = load_reference()["flat_up_down"]
    s = series([None if r["close"] == "" else float(r["close"]) for r in rows])
    rsi, bb = wilder_rsi(s, 14), bollinger(s, 20, 2.0)
    # sessions 19..29: 20-session windows of 250.00 only -> sigma exactly 0, lower == middle == upper == close
    for i in range(19, 30):
        assert bb["middle"].iloc[i] == bb["lower"].iloc[i] == bb["upper"].iloc[i] == s.iloc[i] == 250.0
    # RSI: 14..29 every change 0 -> exactly 50 (D45 M2-D3); 30..54 only rises since the seed -> exactly 100 (P5b)
    assert all(rsi.iloc[i] == 50.0 for i in range(14, 30))
    assert all(rsi.iloc[i] == 100.0 for i in range(30, 55))
    assert rsi.iloc[56] < 100.0                                         # first loss after the gap at 55


# ------------------------------------------------------------------------------------------------ hand-calculated

def test_sma_hand_calculated():
    # window 3 on 1,2,3,4,5 -> -, -, (1+2+3)/3=2, 3, 4
    assert sma(series([1, 2, 3, 4, 5]), 3).tolist()[2:] == [2.0, 3.0, 4.0]
    # window 2 with a missing session: valid rows 1,2,3,4 -> -, (missing), 1.5, 2.5, 3.5 (no forward-fill)
    out = sma(series([1, None, 2, 3, 4]), 2)
    assert math.isnan(out.iloc[0]) and math.isnan(out.iloc[1]) and out.iloc[2:].tolist() == [1.5, 2.5, 3.5]


def test_bollinger_hand_calculated():
    # window 4 on 1,2,3,4: mean 2.5; population var = (2.25+0.25+0.25+2.25)/4 = 1.25; sigma = sqrt(1.25)
    b = bollinger(series([1, 2, 3, 4]), 4, 2.0, ddof=0).iloc[3]
    sd = math.sqrt(1.25)
    assert b["middle"] == 2.5 and abs(b["upper"] - (2.5 + 2 * sd)) <= TOL and abs(b["lower"] - (2.5 - 2 * sd)) <= TOL
    # sample variance (ddof = 1) for comparison: 5/3 -> differs, proving ddof is honoured
    b1 = bollinger(series([1, 2, 3, 4]), 4, 2.0, ddof=1).iloc[3]
    assert abs(b1["upper"] - (2.5 + 2 * math.sqrt(5 / 3))) <= TOL and b1["upper"] != b["upper"]
    # flat window: sigma exactly 0 (P5e: no special case needed)
    f = bollinger(series([7.3] * 5), 5, 2.0).iloc[4]
    assert f["middle"] == f["upper"] == f["lower"] == 7.3


def test_wilder_rsi_hand_calculated():
    # period 2 on 1,2,1,2: changes +1,-1,+1; seed G=(1+0)/2=0.5, L=(0+1)/2=0.5 -> 50;
    # next G=(0.5*1+1)/2=0.75, L=(0.5*1+0)/2=0.25 -> 75; a zero change: G=0.375, L=0.125 -> 75
    assert wilder_rsi(series([1, 2, 1, 2, 2]), 2).tolist()[2:] == [50.0, 75.0, 75.0]
    # P5a seed on period 3: 10,11,13,12 -> changes +1,+2,-1 -> G=1, L=1/3 -> 75;
    # then 15 (+3): G=(1*2+3)/3=5/3, L=(1/3*2)/3=2/9 -> 100*(5/3)/(17/9)=1500/17
    out = wilder_rsi(series([10, 11, 13, 12, 15]), 3)
    assert abs(out.iloc[3] - 75.0) <= TOL and abs(out.iloc[4] - 1500 / 17) <= TOL
    assert wilder_rsi(series([5, 5, 5, 5]), 2).tolist()[2:] == [50.0, 50.0]     # flat: D45 M2-D3
    assert wilder_rsi(series([1, 2, 3, 4]), 2).tolist()[2:] == [100.0, 100.0]   # zero loss: P5b
    assert wilder_rsi(series([4, 3, 2]), 2).tolist()[2:] == [0.0]               # zero gain
    # missing session: valid rows 1,2,1,2 -> the same values, NaN at the missing session
    g = wilder_rsi(series([1, 2, None, 1, 2]), 2)
    assert math.isnan(g.iloc[2]) and g.iloc[3:].tolist() == [50.0, 75.0]


def test_configured_flat_and_zero_loss_values_are_used():
    assert wilder_rsi(series([5, 5, 5]), 2, flat_value=42.0).iloc[2] == 42.0
    assert wilder_rsi(series([1, 2, 3]), 2, zero_loss_value=99.0).iloc[2] == 99.0


# ------------------------------------------------------------------------------------------------ warm-up boundaries

def test_warm_up_counts_valid_closes_not_sessions():
    # 230 sessions with 7 missing: the k-th valid close is at a later session than k
    raw = [100.0 + (i % 7) for i in range(230)]
    for i in (3, 4, 50, 120, 121, 122, 199):
        raw[i] = None
    s = series(raw)
    valid_positions = [i for i, v in enumerate(raw) if v is not None]
    for fn, k in ((lambda x: sma(x, 200), 200), (lambda x: sma(x, 50), 50), (lambda x: wilder_rsi(x, 14), 15),
                  (lambda x: bollinger(x, 20, 2.0)["middle"], 20)):
        out = fn(s)
        first = int(np.flatnonzero(~np.isnan(out.to_numpy()))[0])
        assert first == valid_positions[k - 1], (k, first)              # first value at the k-th valid close
        assert out.iloc[:first].isna().all()
        assert out.iloc[[i for i, v in enumerate(raw) if v is None]].isna().all()   # never filled


def test_fewer_valid_closes_than_warm_up_gives_all_nan():
    s = series([10.0] * 14)
    assert sma(s, 200).isna().all() and wilder_rsi(s, 14).isna().all() and bollinger(s, 20, 2.0).isna().all().all()
    assert not np.isnan(wilder_rsi(series([10.0] * 15), 14).iloc[-1])  # exactly 15 valid closes -> defined


def test_empty_and_all_missing_inputs():
    for s in (series([]), series([None, None, None])):
        assert len(sma(s, 3)) == len(s) and sma(s, 3).isna().all() and wilder_rsi(s, 2).isna().all()


# ------------------------------------------------------------------------------------------------ properties

def test_outputs_keep_the_input_index_and_ignore_the_future():
    rows = load_reference()["trend_noise"]
    s = series([None if r["close"] == "" else float(r["close"]) for r in rows])
    full = {"sma": sma(s, 50), "rsi": wilder_rsi(s, 14), "bb": bollinger(s, 20, 2.0)["lower"]}
    for v in full.values():
        assert v.index.equals(s.index)
    for t in (30, 120, 210, 259):                                       # bit-identical on a truncated history
        part = s.iloc[: t + 1]
        assert sma(part, 50).iloc[-1] == full["sma"].iloc[t] or (np.isnan(full["sma"].iloc[t]))
        assert wilder_rsi(part, 14).iloc[-1] == full["rsi"].iloc[t] or np.isnan(full["rsi"].iloc[t])
        assert bollinger(part, 20, 2.0)["lower"].iloc[-1] == full["bb"].iloc[t] or np.isnan(full["bb"].iloc[t])


def test_rsi_is_scale_invariant_and_sma_scales():
    rows = load_reference()["trend_noise"]
    s = series([None if r["close"] == "" else float(r["close"]) for r in rows])
    base_rsi, base_sma = wilder_rsi(s, 14), sma(s, 50)
    for c in (0.1, 3.0, 99.0):
        assert np.allclose(wilder_rsi(s * c, 14), base_rsi, atol=1e-9, equal_nan=True)
        assert np.allclose(sma(s * c, 50), base_sma * c, rtol=1e-12, equal_nan=True)


def test_inputs_are_not_modified():
    s = series([1.0, None, 2.0, 3.0, 4.0])
    before = s.copy()
    sma(s, 2), wilder_rsi(s, 2), bollinger(s, 2, 2.0)
    pd.testing.assert_series_equal(s, before)


# ------------------------------------------------------------------------------------------------ invalid input

@pytest.mark.parametrize("bad,msg", [
    (pd.DataFrame({"signal_close": [1.0, 2.0]}), "pandas Series"),
    ([1.0, 2.0, 3.0], "pandas Series"),
    (pd.Series([1.0, -2.0, 3.0]), "finite and > 0"),
    (pd.Series([1.0, 0.0, 3.0]), "finite and > 0"),
    (pd.Series([1.0, np.inf, 3.0]), "finite and > 0"),
    (pd.Series(["a", "b"]), "numeric"),
    (pd.Series([1.0, 2.0], index=[2, 1]), "strictly increasing"),
    (pd.Series([1.0, 2.0], index=[1, 1]), "unique"),
])
def test_invalid_price_input_is_refused(bad, msg):
    for fn in (lambda x: sma(x, 2), lambda x: wilder_rsi(x, 2), lambda x: bollinger(x, 2, 2.0)):
        with pytest.raises(IndicatorInputError, match=msg):
            fn(bad)


@pytest.mark.parametrize("call,msg", [
    (lambda s: sma(s, 0), "window"), (lambda s: sma(s, 2.0), "window"), (lambda s: sma(s, True), "window"),
    (lambda s: wilder_rsi(s, 0), "period"), (lambda s: wilder_rsi(s, 14.0), "period"),
    (lambda s: wilder_rsi(s, 2, flat_value=150), "flat_value"),
    (lambda s: wilder_rsi(s, 2, zero_loss_value=-1), "zero_loss_value"),
    (lambda s: bollinger(s, 20, -1.0), "num_std"), (lambda s: bollinger(s, 20, float("nan")), "num_std"),
    (lambda s: bollinger(s, 20, True), "num_std"), (lambda s: bollinger(s, 20, 2.0, ddof=2), "ddof"),
    (lambda s: bollinger(s, 1, 2.0, ddof=1), "ddof"), (lambda s: bollinger(s, 0, 2.0), "window"),
])
def test_invalid_parameters_are_refused(call, msg):
    with pytest.raises(IndicatorInputError, match=msg):
        call(series([1.0, 2.0, 3.0]))
