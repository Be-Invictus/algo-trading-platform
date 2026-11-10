"""M1d tests: split/bonus events, adjustment factor, unadjusted reconstruction, flags (no network)."""
from __future__ import annotations

from datetime import date, timedelta
from fractions import Fraction

import numpy as np
import pandas as pd
import pytest

from atrp.data.corporate_actions import (CorporateActionError, SplitEvent, adjustment_factor,
                                         dividend_consistency, missing_split_candidates, ratio_fraction,
                                         reconstruct_unadjusted, split_events, validate_split_events)

D = [date(2024, 1, 1) + timedelta(days=i) for i in range(8)]


def frame(close, splits=None, dividends=None, volume=None, adj_close=None):
    n = len(close)
    close = np.asarray(close, dtype=float)
    return pd.DataFrame({
        "open": close * 0.99, "high": close * 1.01, "low": close * 0.98, "close": close,
        "adj_close": close if adj_close is None else np.asarray(adj_close, dtype=float),
        "volume": np.full(n, 1000.0) if volume is None else np.asarray(volume, dtype=float),
        "dividends": np.zeros(n) if dividends is None else np.asarray(dividends, dtype=float),
        "stock_splits": np.zeros(n) if splits is None else np.asarray(splits, dtype=float),
    }, index=pd.Index(D[:n], name="session_date"))


# ---------------------------------------------------------------- ratios

@pytest.mark.parametrize("k,fr", [(2.0, "2"), (1.1, "11/10"), (1.333333, "4/3"), (1.3333333333333333, "4/3"),
                                  (1.2, "6/5"), (10.0, "10"), (1.5, "3/2")])
def test_ratio_fraction(k, fr):
    assert ratio_fraction(k) == Fraction(fr)


@pytest.mark.parametrize("k", [0.0, -2.0, float("nan"), float("inf"), 1.234567])
def test_ratio_fraction_rejects(k):
    with pytest.raises(CorporateActionError):
        ratio_fraction(k)


# ---------------------------------------------------------------- events and factor

def test_split_events_from_served_column():
    df = frame([100, 101, 50, 51], splits=[0, 0, 2, 0])
    assert split_events(df) == [SplitEvent(D[2], 2.0)]


@pytest.mark.parametrize("bad", [1.0, -2.0, float("inf")])
def test_split_events_reject_invalid_ratio(bad):
    with pytest.raises(CorporateActionError):
        split_events(frame([100, 101, 102], splits=[0, bad, 0]))


def test_nan_split_value_is_not_an_event():
    assert split_events(frame([100, 101, 102], splits=[0, np.nan, 0])) == []


def test_unsorted_or_duplicate_index_rejected():
    df = frame([1, 2, 3])
    with pytest.raises(CorporateActionError):
        split_events(df.iloc[::-1])
    dup = df.copy()
    dup.index = pd.Index([D[0], D[0], D[1]], name="session_date")
    with pytest.raises(CorporateActionError):
        split_events(dup)


def test_factor_changes_only_at_ex_dates_and_compounds():
    ev = [SplitEvent(D[2], 2.0), SplitEvent(D[5], 1.1)]
    f = adjustment_factor(D, ev)
    np.testing.assert_array_equal(f, [2.0 * 1.1, 2.0 * 1.1, 1.1, 1.1, 1.1, 1.0, 1.0, 1.0])
    # F_{t-1}/F_t == k exactly at each ex-date; F == 1 after the last event
    assert f[1] / f[2] == 2.0 and f[4] / f[5] == 1.1 and f[-1] == 1.0


def test_bel_style_compounding_is_exact_product_without_rounding():
    ks = [3.0, 10.0, 1.1, 3.0]
    ev = [SplitEvent(D[i + 1], k) for i, k in enumerate(ks)]
    f = adjustment_factor(D, ev)
    assert f[0] == 3.0 * 10.0 * 1.1 * 3.0          # 99.00000000000001 in float64: not rounded
    assert f[0] != 99.0 or 3.0 * 10.0 * 1.1 * 3.0 == 99.0


def test_events_outside_data_range():
    assert list(adjustment_factor(D[:3], [SplitEvent(D[0], 2.0)])) == [1.0, 1.0, 1.0]   # first row: nothing before
    assert list(adjustment_factor(D[:3], [SplitEvent(D[7], 2.0)])) == [2.0, 2.0, 2.0]  # after the end


def test_duplicate_event_rejected():
    with pytest.raises(CorporateActionError, match="duplicate"):
        adjustment_factor(D, [SplitEvent(D[2], 2.0), SplitEvent(D[2], 2.0)])


# ---------------------------------------------------------------- reconstruction invariants

def test_reconstruction_invariants():
    close = [100.0, 102.0, 51.5, 52.0, 52.5]           # split-adjusted series around a 2:1 split on D[2]
    df = frame(close, splits=[0, 0, 2, 0, 0], volume=[500, 600, 1400, 1300, 1200])
    df.loc[D[0], "close"] = 50.0                        # split-adjusted history: no jump
    out = reconstruct_unadjusted(df)
    f = out["factor_F"].to_numpy()
    for c in ("open", "high", "low", "close"):
        np.testing.assert_array_equal(out[f"unadj_{c}"].to_numpy(), out[f"split_adj_{c}"].to_numpy() * f)
    np.testing.assert_array_equal(out["unadj_volume"].to_numpy(), out["split_adj_volume"].to_numpy() / f)
    # traded value invariant: price x volume unchanged by reconstruction
    np.testing.assert_allclose(out["unadj_close"] * out["unadj_volume"],
                               out["split_adj_close"] * out["split_adj_volume"], rtol=1e-15)
    assert list(f) == [2.0, 2.0, 1.0, 1.0, 1.0]


def test_input_not_modified_and_nan_preserved():
    df = frame([100.0, np.nan, 50.0], splits=[0, 0, 2])
    before = df.copy(deep=True)
    out = reconstruct_unadjusted(df)
    pd.testing.assert_frame_equal(df, before)
    assert np.isnan(out.loc[D[1], "unadj_close"]) and np.isnan(out.loc[D[1], "split_adj_close"])


def test_no_rounding_of_intermediate_values():
    df = frame([33.77, 33.17], splits=[0, 3.0])
    out = reconstruct_unadjusted(df)
    assert out.loc[D[0], "unadj_close"] == 33.77 * 3.0  # exact float product, not round(…, 2)


def test_dividend_unadj_uses_factor():
    df = frame([100.0, 100.0, 50.0], splits=[0, 0, 2], dividends=[0, 1.5, 0])
    out = reconstruct_unadjusted(df)
    assert out.loc[D[1], "dividend_unadj"] == 1.5 * 2.0


# ---------------------------------------------------------------- validation and flags

def test_validate_detects_unadjusted_history_and_non_session():
    adjusted = frame([50.0, 51.0, 51.5], splits=[0, 0, 2])
    assert validate_split_events(adjusted, split_events(adjusted), sessions=set(D))[0]["issues"] == []
    unadjusted = frame([100.0, 102.0, 51.5], splits=[0, 0, 2])
    issues = validate_split_events(unadjusted, split_events(unadjusted), sessions={D[0], D[1]})[0]["issues"]
    assert any("nearer 1/k" in i for i in issues) and any("not a calendar session" in i for i in issues)


def test_validate_first_row_and_odd_ratio():
    df = frame([50.0, 51.0], splits=[1.234567, 0])
    issues = validate_split_events(df, split_events(df))[0]["issues"]
    assert any("first row" in i for i in issues) and any("simple fraction" in i for i in issues)


def test_missing_split_detector_flags_unrecorded_drop_only():
    df = frame([100.0, 101.0, 50.6, 51.0])
    flags = missing_split_candidates(df, [])
    assert [(f["date"], f["candidate_k"]) for f in flags] == [(D[2], "2")]
    df2 = frame([100.0, 101.0, 50.6, 51.0], splits=[0, 0, 2, 0])
    assert missing_split_candidates(df2, split_events(df2)) == []
    assert missing_split_candidates(frame([100, 97, 99, 92]), []) == []   # ordinary moves not flagged


def test_dividend_consistency_matches_yahoo_convention():
    close = [100.0, 102.0, 101.0]
    d = 2.0
    factor = 1 - d / close[1]                       # Yahoo: history before ex-date scaled by (1 - D/close_{t-1})
    adj = [close[0] * factor, close[1] * factor, close[2]]
    res = dividend_consistency(frame(close, dividends=[0, 0, d], adj_close=adj))
    assert res.loc[D[2], "implied"] == pytest.approx(2.0, rel=1e-12)
    assert abs(res.loc[D[2], "rel_diff"]) < 1e-12


# ---------------------------------------------------------------- approved ratio overrides (D42 rule 5)

import yaml as _yaml

from atrp.data.corporate_actions import RatioOverride, apply_overrides, load_ratio_overrides


def _ov(ticker="X.NS", ex=D[2], served=2.0, approved=10.0):
    return RatioOverride(ticker, ex, served, approved, "NSE/FAOP/1", "approved")


def test_override_replaces_matching_served_event_only():
    ev = [SplitEvent(D[2], 2.0), SplitEvent(D[5], 1.1)]
    out = apply_overrides(ev, [_ov()], "X.NS")
    assert out == [SplitEvent(D[2], 10.0), SplitEvent(D[5], 1.1)]
    assert apply_overrides(ev, [_ov()], "Y.NS") == ev                     # other ticker untouched


def test_override_must_match_served_ratio_and_cannot_create_events():
    with pytest.raises(CorporateActionError, match="served ratio"):
        apply_overrides([SplitEvent(D[2], 5.0)], [_ov()], "X.NS")
    with pytest.raises(CorporateActionError, match="without a served event"):
        apply_overrides([SplitEvent(D[3], 2.0)], [_ov()], "X.NS")


def test_override_changes_factor_before_ex_date_only():
    df = frame([100.0, 101.0, 10.1, 10.2], splits=[0, 0, 2, 0])
    out = reconstruct_unadjusted(df, apply_overrides(split_events(df), [_ov()], "X.NS"))
    assert list(out["factor_F"]) == [10.0, 10.0, 1.0, 1.0]


def _write_ov(tmp_path, entries):
    p = tmp_path / "o.yaml"
    p.write_text(_yaml.safe_dump({"ratio_overrides": entries}), encoding="utf-8")
    return p


def test_override_file_requires_evidence_approval_and_simple_ratio(tmp_path):
    ok = dict(ticker="X.NS", ex_date="2024-01-03", served_ratio=2.0, approved_ratio=10.0, evidence="e", approval="a")
    assert load_ratio_overrides(_write_ov(tmp_path, [ok]))[0].approved_ratio == 10.0
    with pytest.raises(CorporateActionError, match="required"):
        load_ratio_overrides(_write_ov(tmp_path, [{**ok, "approval": ""}]))
    with pytest.raises(CorporateActionError):
        load_ratio_overrides(_write_ov(tmp_path, [{**ok, "approved_ratio": 1.234567}]))
    with pytest.raises(CorporateActionError, match="duplicate"):
        load_ratio_overrides(_write_ov(tmp_path, [ok, ok]))
