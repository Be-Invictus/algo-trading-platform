"""M4 T1 metric tests: hand-calculated values, G2 degenerate cases, and cycles from synthetic M3 runs.

Synthetic engine runs reuse the accepted M3 helpers from ``test_engine`` by import only (that file is unchanged).
"""
from __future__ import annotations

import dataclasses
import math
import statistics

import numpy as np
import pandas as pd
import pytest

from atrp.analytics import metrics as m
from atrp.backtest.engine import CorporateActions, DividendAction, WindowAction

from test_engine import S, _engine, _pos, _prices

P = 252


def _run(pos, prices=None, ca=None, scale=1.0):
    ca = ca if ca is not None else CorporateActions()
    prices = prices if prices is not None else _prices(len(pos))
    return _engine(scale).run(prices, ca, _pos(pos))


# ---------------------------------------------------------------- Sharpe / Sortino (hand calculations)

def test_sharpe_hand_calculation():
    x = [0.01, -0.005, 0.02]
    expected = statistics.mean(x) / statistics.stdev(x) * math.sqrt(P)      # ddof = 1
    got = m.sharpe(x, P)
    assert got.defined and got.value == pytest.approx(expected, rel=1e-12)


def test_sharpe_degenerate_cases():
    assert m.sharpe([0.01], P).reason == m.INSUFFICIENT
    assert m.sharpe([], P).reason == m.INSUFFICIENT
    assert m.sharpe([0.001, 0.001, 0.001], P).reason == m.ZERO_STD
    flat = m.sharpe([0.0, 1e-9, -1e-9], P, flat=True)
    assert flat.reason == m.FLAT_CELL and math.isnan(flat.value)
    assert m.sharpe([np.nan, 0.01, 0.02], P).value == pytest.approx(
        statistics.mean([0.01, 0.02]) / statistics.stdev([0.01, 0.02]) * math.sqrt(P))   # NaN excluded


def test_sortino_hand_calculation():
    x = [0.01, -0.02, 0.03, -0.01]
    dd = math.sqrt((0.02 ** 2 + 0.01 ** 2) / 4)                  # all valid sessions; non-negative contribute 0
    assert dd == pytest.approx(math.sqrt(0.000125))
    got = m.sortino(x, P)
    assert got.value == pytest.approx(0.0025 / dd * math.sqrt(P), rel=1e-12)


def test_sortino_degenerate_cases():
    zero = m.sortino([0.0, 0.01, 0.02], P)
    assert zero.reason == m.ZERO_DOWNSIDE and math.isnan(zero.value)
    assert m.sortino([-0.01, 0.0], P, flat=True).reason == m.FLAT_CELL      # flat takes precedence
    assert m.sortino([], P).reason == m.INSUFFICIENT
    assert m.sortino([-0.01], P).value == pytest.approx(-1.0 * math.sqrt(P))


def test_sharpe_standard_error_converted_annualized_formula():
    # owner-approved §6.6.6 (4): SE = sqrt((1 + SR_ann^2 / (2P)) / (N / P))
    # hand value: SR_ann = 1.0, N = 504, P = 252 -> T_years = 2; 1 + 1/504 = 505/504; SE = sqrt(505/1008)
    assert m.sharpe_standard_error(m.MetricValue(1.0), 504, P).value == pytest.approx(math.sqrt(505 / 1008), rel=1e-15)
    # independent route: daily-frequency SE sqrt((1 + SR_d^2/2)/N) scaled by sqrt(P), with SR_d = SR_ann / sqrt(P)
    sr_ann, n = -0.75, 1260
    sr_d = sr_ann / math.sqrt(P)
    daily_route = math.sqrt((1 + sr_d ** 2 / 2) / n) * math.sqrt(P)
    assert m.sharpe_standard_error(m.MetricValue(sr_ann), n, P).value == pytest.approx(daily_route, rel=1e-12)
    # zero Sharpe: SE = sqrt(P / N) = 1 / sqrt(T_years); N = 1008 -> T_years = 4 -> 0.5
    assert m.sharpe_standard_error(m.MetricValue(0.0), 1008, P).value == pytest.approx(0.5, rel=1e-15)
    # sessions_per_year comes from the caller (config), not a constant: P = 250, N = 250, SR 0 -> 1.0
    assert m.sharpe_standard_error(m.MetricValue(0.0), 250, 250).value == pytest.approx(1.0, rel=1e-15)


def test_sharpe_standard_error_undefined_cases():
    assert m.sharpe_standard_error(m.MetricValue(math.nan, m.ZERO_STD), 504, P).reason == m.ZERO_STD
    assert m.sharpe_standard_error(m.MetricValue(math.nan, m.INSUFFICIENT), 1, P).reason == m.INSUFFICIENT
    assert m.sharpe_standard_error(m.MetricValue(math.nan, m.FLAT_CELL), 504, P).reason == m.FLAT_CELL
    zero_n = m.sharpe_standard_error(m.MetricValue(0.5), 0, P)
    assert zero_n.reason == m.INSUFFICIENT and math.isnan(zero_n.value)


# ---------------------------------------------------------------- drawdown / CAGR

def test_max_drawdown_hand_calculation():
    eq = pd.Series([100.0, 120.0, 90.0, 130.0, 65.0])
    assert m.max_drawdown(eq) == 0.5                                    # 65 / 130
    assert m.max_drawdown(pd.Series([100.0, 101.0, 102.0])) == 0.0
    with pytest.raises(m.MetricsError):
        m.max_drawdown(pd.Series([100.0, 0.0]))


def test_cagr_hand_calculation_and_degenerate():
    assert m.cagr(pd.Series([100.0, 121.0, 133.1]), 2).value == pytest.approx(0.331)   # (1.331)^(2/2) - 1
    assert m.cagr(pd.Series([100.0, 110.0]), 252).value == pytest.approx(1.1 ** 252 - 1)
    assert m.cagr(pd.Series([100.0]), 252).reason == m.NO_INTERVALS
    assert m.cagr(pd.Series([100.0, -1.0]), 252).reason == m.NON_POSITIVE_EQUITY
    assert m.cagr(pd.Series([0.0, 1.0]), 252).reason == m.NON_POSITIVE_EQUITY


# ---------------------------------------------------------------- cycles, win rate, trade count

def test_cycles_pnl_is_ledger_equity_difference_and_open_position_separate():
    r = _run([0, 1, 1, 0, 0, 1, 1])                 # buy S2, sell S4; buy S6 (open)
    done, op = m.cycles(r)
    e = r.equity
    assert [(c.buy_session, c.sell_session) for c in done] == [(S[2], S[4])]
    assert done[0].pnl == float(e.iloc[4] - e.iloc[1]) and not done[0].forced_exit
    assert op is not None and op.buy_session == S[6] and op.pnl == float(e.iloc[6] - e.iloc[5])
    rm = m.run_metrics(r, 0.0002, P)
    assert rm.trade_count == 1 == int((r.trades["side"] == "sell").sum())
    assert rm.win_rate.value == (1.0 if done[0].pnl > 0 else 0.0)        # open position never in the win rate


def test_win_rate_counts_only_strictly_positive_cycles():
    c = [m.Cycle(S[1], S[2], 5.0, False), m.Cycle(S[3], S[4], 0.0, False), m.Cycle(S[5], S[6], -1.0, True)]
    assert m.win_rate(c).value == pytest.approx(1 / 3)
    assert m.win_rate([]).reason == m.NO_CYCLES


def test_forced_exit_counts_as_completed_cycle():
    win = WindowAction(ex_date=S[5], exit_fill=S[4], forced_decision=S[3], event_type="rights_issue")
    r = _run([1] * 8, ca=CorporateActions(windows=(win,), windows_sha256="abc"))
    done, op = m.cycles(r)
    assert [(c.buy_session, c.sell_session, c.forced_exit) for c in done] == [(S[1], S[4], True)]
    assert op is not None and op.buy_session == S[5]


@pytest.mark.parametrize("ex_index, in_cycle", [(4, True), (1, False), (2, True)])
def test_dividend_entitlement_window_buy_lt_ex_le_sell(ex_index, in_cycle):
    # buy fills S1, sell fills S4; assumed payment ~30 days later, so the amount is still a receivable at S4
    pos = [1, 1, 1, 0, 0, 0]
    base = m.cycles(_run(pos))[0][0]
    ca = CorporateActions(dividends=(DividendAction(S[ex_index], 2.0, "unverified"),))
    r = _run(pos, ca=ca)
    cyc = m.cycles(r)[0][0]
    shares = int(r.trades.iloc[0]["quantity"])
    assert cyc.pnl - base.pnl == pytest.approx(shares * 2.0 if in_cycle else 0.0, abs=1e-6)


def test_cycles_reject_non_alternating_fills():
    r = _run([1, 1, 0, 0, 0, 0])
    bad = r.trades.copy()
    bad.loc[1, "side"] = "buy"
    with pytest.raises(m.MetricsError, match="alternate"):
        m.cycles(dataclasses.replace(r, trades=bad))


# ---------------------------------------------------------------- cells, exposure, G2 flat cells

def test_whole_run_metrics_match_hand_formulas():
    r = _run([0, 1, 1, 1, 0, 0, 1, 1, 1, 1])
    rf = 0.0002
    rm = m.run_metrics(r, rf, P)
    x = (r.daily_returns.iloc[1:] - rf).tolist()
    assert rm.whole.n_returns == len(r.equity) - 1
    assert rm.whole.sharpe.value == pytest.approx(statistics.mean(x) / statistics.stdev(x) * math.sqrt(P), rel=1e-12)
    assert rm.whole.exposure == float((r.share_series.iloc[1:] > 0).mean())
    assert rm.cagr.value == pytest.approx((r.equity.iloc[-1] / r.equity.iloc[0]) ** (P / (len(r.equity) - 1)) - 1)
    assert rm.max_drawdown == m.max_drawdown(r.equity) and rm.rf_daily == rf and rm.sessions_per_year == P
    n = len(r.equity) - 1
    assert rm.sharpe_se.value == pytest.approx(math.sqrt((1 + rm.whole.sharpe.value ** 2 / (2 * P)) / (n / P)))


def test_flat_run_is_a_flat_cell_sharpe_and_sortino_nan():
    r = _run([0] * 6)
    rm = m.run_metrics(r, 0.0002, P)
    assert rm.whole.flat and rm.whole.exposure == 0.0
    assert rm.whole.sharpe.reason == m.FLAT_CELL and rm.whole.sortino.reason == m.FLAT_CELL
    assert rm.win_rate.reason == m.NO_CYCLES and rm.trade_count == 0 and rm.open_position is None
    assert rm.cagr.value == 0.0 and rm.max_drawdown == 0.0


def test_sell_day_only_cell_is_not_flat_although_exposure_is_zero():
    r = _run([1, 1, 0, 0, 0, 0])                    # buy S1, sell at open S3
    cell = m.cell_metrics(r, [S[3], S[4]], 0.0002, P)
    assert cell.exposure == 0.0 and not cell.flat          # S3's return carries the position's P&L
    flat = m.cell_metrics(r, [S[4], S[5]], 0.0002, P)
    assert flat.flat and flat.sharpe.reason == m.FLAT_CELL


def test_cell_sessions_validated():
    r = _run([0, 1, 1, 0])
    with pytest.raises(m.MetricsError, match="first session"):
        m.cell_metrics(r, [S[0], S[1]], 0.0, P)
    with pytest.raises(m.MetricsError, match="duplicates"):
        m.cell_metrics(r, [S[1], S[1]], 0.0, P)
    with pytest.raises(m.MetricsError, match="not in the run"):
        m.cell_metrics(r, [S[10]], 0.0, P)
    with pytest.raises(m.MetricsError, match="rf_daily"):
        m.cell_metrics(r, [S[1]], math.nan, P)
    with pytest.raises(m.MetricsError, match="sessions_per_year"):
        m.cell_metrics(r, [S[1]], 0.0, 0)


def test_tampered_daily_returns_rejected():
    r = _run([0, 1, 1, 0])
    ret = r.daily_returns.copy()
    ret.iloc[2] += 1e-12
    with pytest.raises(m.MetricsError, match="D44 M3-1"):
        m.run_metrics(dataclasses.replace(r, daily_returns=ret), 0.0, P)
