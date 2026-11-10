"""D43 unit tests: boundary search, exclusion windows (T7), reconciliation rules, signal/execution
separation (T8). Synthetic data only (no network)."""
from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest
import yaml

from atrp.data.price_levels import (LevelPeriod, PriceLevelError, build_series, exclusion_window,
                                    load_level_reconciliation, locate_boundary, matches)

S = [date(2024, 1, 1) + timedelta(days=i) for i in range(0, 120) if (date(2024, 1, 1) + timedelta(days=i)).weekday() < 5]


def probe_from(boundary: date, g_before: float, g_after: float, calls: list):
    def probe(d):
        calls.append(d)
        return g_before if d < boundary else g_after
    return probe


# ---------------------------------------------------------------- boundary search

@pytest.mark.parametrize("k", [1, 5, 40, len(S) - 1])
def test_locates_exact_consecutive_pair(k):
    calls = []
    r = locate_boundary(S, S[0], S[-1], 1.09, 1.08, probe_from(S[k], 1.09, 1.08, calls))
    assert r.status == "located" and (r.last_before, r.first_after) == (S[k - 1], S[k])
    assert len(calls) <= int(np.ceil(np.log2(len(S)))) + 1


def test_intermediate_value_stops_and_reports():
    def probe(d):
        return 1.8 if d < S[30] else (1.5 if d < S[60] else 1.0)
    r = locate_boundary(S, S[0], S[-1], 1.8, 1.0, probe)
    assert r.status == "intermediate_value" and "matches neither" in r.detail


def test_missing_probe_is_reported_not_guessed():
    r = locate_boundary(S, S[0], S[-1], 2.0, 1.0, lambda d: None)
    assert r.status == "probe_failed"


def test_probe_limit():
    r = locate_boundary(S, S[0], S[-1], 2.0, 1.0, probe_from(S[50], 2.0, 1.0, []), max_probes=2)
    assert r.status == "probe_limit"


@pytest.mark.parametrize("args", [(S[5], S[2], 2.0, 1.0), (S[0], S[5], 1.0, 1.0),
                                  (date(2024, 1, 6), S[5], 2.0, 1.0)])   # Saturday not a session
def test_invalid_search_inputs(args):
    with pytest.raises(PriceLevelError):
        locate_boundary(S, *args, lambda d: 1.0)


def test_match_tolerance():
    assert matches(1.08342, 1.083421) and not matches(1.00398, 1.0)


# ---------------------------------------------------------------- T7 exclusion window

def test_t7_window_uses_calendar_sessions_and_skips_holidays():
    sessions = [date(2019, 4, 17), date(2019, 4, 18), date(2019, 4, 22), date(2019, 4, 23)]  # 19 Apr holiday
    w = exclusion_window(sessions, date(2019, 4, 23))
    assert (w.forced_decision, w.exit_fill, w.ex_date, w.stock_return_nan) == (
        date(2019, 4, 18), date(2019, 4, 22), date(2019, 4, 23), date(2019, 4, 23))


def test_t7_window_at_start_of_data():
    assert exclusion_window(S, S[0]).exit_fill is None and exclusion_window(S, S[0]).forced_decision is None
    w = exclusion_window(S, S[1])
    assert w.exit_fill == S[0] and w.forced_decision is None


def test_t7_ex_date_must_be_a_session():
    with pytest.raises(PriceLevelError):
        exclusion_window(S, date(2024, 1, 6))


# ---------------------------------------------------------------- reconciliation rules

def _write(tmp_path, periods):
    p = tmp_path / "r.yaml"
    p.write_text(yaml.safe_dump({"periods": periods}), encoding="utf-8")
    return p


def _period(**kw):
    e = dict(ticker="X.NS", start=None, end="2024-03-31", g=1.05, status="verified",
             sample_dates=["2024-01-02", "2024-02-01", "2024-03-01"], out_of_sample_dates=["2024-02-01"],
             boundary_event="rights_issue", evidence="NSE/FAOP/1")
    e.update(kw)
    return e


def test_valid_file_loads(tmp_path):
    ps = load_level_reconciliation(_write(tmp_path, [_period(), _period(start="2024-04-01", end=None, g=1.0,
                                                                        boundary_event="none", evidence="")]))
    assert len(ps) == 2 and ps[0].g == 1.05


@pytest.mark.parametrize("bad,msg", [
    (dict(sample_dates=["2024-01-02", "2024-02-01"]), ">=3 sample"),
    (dict(out_of_sample_dates=[]), ">=3 sample"),
    (dict(out_of_sample_dates=["2024-05-05"]), "among the sample"),
    (dict(evidence=""), "needs evidence"),
    (dict(status="guess"), "status must be"),
    (dict(boundary_event="merger"), "boundary_event must be"),
    (dict(g=0.0), "g must be"),
    (dict(start="2024-05-01"), "start after end"),
])
def test_invalid_periods_rejected(tmp_path, bad, msg):
    with pytest.raises(PriceLevelError, match=msg):
        load_level_reconciliation(_write(tmp_path, [_period(**bad)]))


def test_unverified_period_needs_no_evidence(tmp_path):
    ps = load_level_reconciliation(_write(tmp_path, [_period(status="excluded_unverified", evidence="",
                                                             sample_dates=[], out_of_sample_dates=[])]))
    assert ps[0].status == "excluded_unverified"


def test_overlapping_periods_rejected(tmp_path):
    with pytest.raises(PriceLevelError, match="non-overlapping"):
        load_level_reconciliation(_write(tmp_path, [_period(), _period(start="2024-03-15", end=None)]))


# ---------------------------------------------------------------- T8 separation and build_series

def recon_frame():
    idx = pd.Index(S[:6], name="session_date")
    sa = np.array([100.0, 101.0, 102.0, 50.0, 51.0, 52.0])       # split-adjusted (Yahoo)
    f = np.array([2.0, 2.0, 2.0, 1.0, 1.0, 1.0])
    df = pd.DataFrame(index=idx)
    for c in ("open", "high", "low", "close"):
        df[f"split_adj_{c}"] = sa
        df[f"unadj_{c}"] = sa * f
    df["split_adj_volume"] = np.full(6, 1000.0)
    df["unadj_volume"] = 1000.0 / f
    df["factor_F"] = f
    return df


def lp(start, end, g, status="verified"):
    return LevelPeriod("X.NS", start, end, g, status, (), (), "none", "")


def test_t8_exec_and_signal_are_separate_and_nan_outside_verified():
    r = recon_frame()
    out = build_series(r, [lp(None, S[1], 1.5, "excluded_unverified"), lp(S[2], None, 1.0)])
    assert out[[c for c in out if c.startswith("exec_")]].iloc[:2].isna().all().all()
    assert out[[c for c in out if c.startswith("signal_")]].iloc[:2].isna().all().all()   # no warm-up from unverified data
    assert list(out["verified"]) == [False, False, True, True, True, True]
    np.testing.assert_array_equal(out["exec_close"].iloc[2:], r["unadj_close"].iloc[2:])
    np.testing.assert_array_equal(out["signal_close"].iloc[2:], r["split_adj_close"].iloc[2:])


def test_t8_level_factor_applied_to_exec_only():
    r = recon_frame()
    out = build_series(r, [lp(None, S[2], 1.1), lp(S[3], None, 1.0)])
    np.testing.assert_allclose(out["exec_close"].iloc[:3], r["unadj_close"].iloc[:3] * 1.1)
    np.testing.assert_allclose(out["exec_volume"].iloc[:3], r["unadj_volume"].iloc[:3] / 1.1)
    np.testing.assert_array_equal(out["signal_close"], r["split_adj_close"])               # untouched
    # traded value preserved by the level factor
    np.testing.assert_allclose(out["exec_close"] * out["exec_volume"], r["unadj_close"] * r["unadj_volume"])


def test_t8_rebuilt_signal_for_yahoo_error_is_exec_over_F():
    r = recon_frame()
    out = build_series(r, [lp(None, S[2], 2 / 3), lp(S[3], None, 1.0)], rebuild_signal_from_exec=True)
    np.testing.assert_allclose(out["signal_close"], out["exec_close"] / r["factor_F"])


def test_input_frame_not_modified():
    r = recon_frame()
    before = r.copy(deep=True)
    build_series(r, [lp(None, None, 1.2)])
    pd.testing.assert_frame_equal(r, before)
