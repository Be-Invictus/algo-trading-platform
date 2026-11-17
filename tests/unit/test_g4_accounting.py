"""G4 (M4 integration) synthetic edge cases for the ledger-accounting checks (no network, no project data).

Reuses the accepted M3 synthetic-engine helpers from ``test_engine`` by import only (that file is unchanged).
The checks live in ``tests/g4_accounting_checks.py``; they use public ``BacktestResult`` fields only and compute no
G1 metric (T1 is not authorized).
"""
from __future__ import annotations

import dataclasses
import sys
from pathlib import Path

import numpy as np
import pytest

from atrp.backtest.engine import CorporateActions, DividendAction, SplitAction, WindowAction

from test_engine import CAL, S, _engine, _pos, _prices

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import g4_accounting_checks as g4  # noqa: E402


def _run(pos, prices=None, ca=None, scale=1.0):
    ca = ca if ca is not None else CorporateActions()
    prices = prices if prices is not None else _prices(len(pos))
    r = _engine(scale).run(prices, ca, _pos(pos))
    return r, g4.check_all(r, prices, ca, CAL)


def test_no_trades_single_flat_gap_constant_equity():
    r, out = _run([0] * 6)
    p = out["partition"]
    assert (p.cycles, p.open_buy, p.gaps) == ((), None, ((1, 5),))
    assert r.trades.empty and (r.equity == r.execution_config.initial_capital).all()
    assert (r.daily_returns.iloc[1:] == 0.0).all() and out["gap_changes"] == [0.0] and out["total_change"] == 0.0


def test_one_completed_cycle():
    r, out = _run([0, 1, 1, 1, 0, 0, 0])                 # buy fills S2, sell fills S5
    p = out["partition"]
    assert (p.cycles, p.open_buy, p.gaps) == (((2, 5),), None, ((1, 1), (6, 6)))
    assert out["cycle_pnl"] == [r.equity.iloc[5] - r.equity.iloc[1]]
    assert out["gap_changes"] == [0.0, 0.0]


def test_consecutive_cycles_with_empty_gap():
    r, out = _run([1, 1, 0, 1, 1, 0, 0])                 # buy S1, sell S3, buy S4, sell S6
    p = out["partition"]
    assert (p.cycles, p.open_buy, p.gaps) == (((1, 3), (4, 6)), None, ())
    assert len(out["cycle_pnl"]) == 2 and out["gap_changes"] == []


def test_final_open_position_excluded_from_completed_cycles():
    r, out = _run([0, 1, 1, 1, 1])                       # buy S2, never sold
    p = out["partition"]
    assert (p.cycles, p.open_buy, p.gaps) == ((), 2, ((1, 1),))
    assert out["open_pnl"] == r.equity.iloc[4] - r.equity.iloc[1] and r.share_series.iloc[-1] > 0


def test_buy_filled_on_final_session_is_an_open_cycle():
    r, out = _run([0, 0, 0, 1, 1])                       # decision at close S3 -> buy at open S4 = s_N
    p = out["partition"]
    assert p.open_buy == p.n == 4 and p.cycles == () and p.gaps == ((1, 3),)
    assert out["open_pnl"] == r.equity.iloc[4] - r.equity.iloc[3]


def test_sell_filled_on_final_session_completes_its_cycle():
    r, out = _run([1, 1, 1, 0, 0])                       # buy S1, sell at open S4 = s_N
    p = out["partition"]
    assert (p.cycles, p.open_buy, p.gaps) == (((1, 4),), None, ())


def test_outstanding_order_at_end_is_not_a_fill():
    r, out = _run([0, 0, 1])                             # buy decided at the last close
    p = out["partition"]
    assert r.trades.empty and (p.cycles, p.open_buy) == ((), None)
    assert r.provenance_summary["order_outstanding_at_end"]["side"] == "buy"


def test_forced_exit_closes_cycle_and_reentry_starts_new_cycle():
    win = WindowAction(ex_date=S[5], exit_fill=S[4], forced_decision=S[3], event_type="rights_issue")
    ca = CorporateActions(windows=(win,), windows_sha256="abc")
    r, out = _run([1] * 8, ca=ca)                        # buy S1, forced sell S4, re-entry buy S5 (open)
    p = out["partition"]
    assert (p.cycles, p.open_buy, p.gaps) == (((1, 4),), 5, ())
    assert list(r.trades["forced_exit"]) == [False, True, False]


def test_split_on_sell_fill_session_sells_post_split_quantity():
    opens = [100.0, 101.0, 102.0, 51.5, 52.0]
    ca = CorporateActions(splits=(SplitAction(S[3], 2.0),))
    r, out = _run([1, 1, 0, 0, 0], prices=_prices(5, opens), ca=ca)   # buy S1; split then sell at open S3
    p = out["partition"]
    assert p.cycles == ((1, 3),)
    buy, sell = r.trades.iloc[0], r.trades.iloc[1]
    assert sell["quantity"] == 2 * buy["quantity"]


def test_dividend_settlement_during_flat_gap_has_only_paise_residual():
    # held through ex-date S3 (Thu 4 Jan), sold at open S6; assumed payment Mon 5 Feb (S25) falls in the flat gap
    ca = CorporateActions(dividends=(DividendAction(S[3], 3.3333333, "unverified"),))
    r, out = _run([1] * 5 + [0] * 35, ca=ca)
    p = out["partition"]
    assert p.cycles == ((1, 6),) and p.gaps == ((7, 39),)
    assert S[25].isoformat() == "2024-02-05" and r.receivable_series.iloc[25] == 0.0 < r.receivable_series.iloc[24]
    assert out["gap_settlement_sessions"] == 1 and out["settlement_sessions"] == 1
    assert out["max_gap_settlement_residual"] <= g4.SETTLEMENT_RESIDUAL_LIMIT
    # the entitlement is in the completed cycle (booked at ex-date), never added again at payment
    assert r.receivable_series.iloc[3] == r.share_series.iloc[2] * 3.3333333


def test_stale_mark_while_holding_is_zero_return_and_not_flat():
    closes = [100.5, 101.5, 102.5, np.nan, 104.5]
    r, out = _run([1] * 5, prices=_prices(5, closes=closes))
    assert r.share_series.iloc[2] > 0 and r.share_series.iloc[3] > 0
    assert out["partition"].open_buy == 1 and out["stale_zero_return_checked"] == 1


def test_stale_mark_while_flat_including_before_any_close():
    closes = [np.nan, 101.5, np.nan, 103.5, 104.5]
    r, out = _run([0] * 5, prices=_prices(5, closes=closes))
    assert out["partition"].gaps == ((1, 4),) and out["stale_zero_return_checked"] == 1   # S0 has no return
    assert r.equity.iloc[0] == r.execution_config.initial_capital


# ---------------------------------------------------------------- the checks must detect corruption

def _corrupt(r, **series):
    return dataclasses.replace(r, **series)


def test_checks_reject_tampered_equity_in_flat_gap():
    pos, prices = [0, 1, 1, 0, 0, 0], _prices(6)
    r = _engine(1.0).run(prices, CorporateActions(), _pos(pos))
    eq = r.equity.copy()
    eq.iloc[5] += 0.01
    with pytest.raises(AssertionError):
        g4.check_all(_corrupt(r, equity=eq), prices, CorporateActions(), CAL)


def test_checks_reject_tampered_receivable():
    ca = CorporateActions(dividends=(DividendAction(S[3], 2.0, "unverified"),))
    prices = _prices(10)
    r = _engine(1.0).run(prices, ca, _pos([1] * 10))
    rec = r.receivable_series.copy()
    rec.iloc[4] += 1e-6
    with pytest.raises(AssertionError, match="receivable"):
        g4.check_receivables(_corrupt(r, receivable_series=rec), ca, CAL)


def test_checks_reject_non_alternating_fills():
    r = _engine(1.0).run(_prices(6), CorporateActions(), _pos([1, 1, 0, 0, 0, 0]))
    bad = r.trades.copy()
    bad.loc[1, "side"] = "buy"
    with pytest.raises(AssertionError, match="alternate"):
        g4.partition(_corrupt(r, trades=bad))
