"""M3 BacktestEngine on deterministic synthetic data (PLANNING §6.2, D43 T9-T12, D44 M3-1/M3-3/M3-4/M3-5, D53, D54).

Synthetic weekday calendar (no network, no project data). Hand calculations are written out in the comments.
"""
from __future__ import annotations

import ast
import inspect
import random
from datetime import date, timedelta
from decimal import ROUND_FLOOR, ROUND_HALF_UP, Decimal

import numpy as np
import pandas as pd
import pytest

from atrp.backtest import engine as engine_mod
from atrp.backtest.costs import CostModel, load_cost_schedule
from atrp.backtest.engine import (BacktestEngine, CorporateActions, DividendAction, EngineError, RunMismatchError,
                                  SplitAction, WindowAction, check_comparable)
from atrp.backtest.execution import ExecutionConfig
from atrp.data.calendar import Reconciliation, TradingCalendar

START, END = date(2024, 1, 1), date(2024, 12, 31)


def _calendar(recon=()) -> TradingCalendar:
    days, d = [], START
    while d <= END:
        if d.weekday() < 5:
            days.append(d)
        d += timedelta(days=1)
    return TradingCalendar(days, recon, start=START, end=END)


CAL = _calendar()
S = CAL.sessions(START, END)          # S[0] = Mon 2024-01-01


def _cfg(scale: float = 0.0, capital: float = 1_000_000.0) -> ExecutionConfig:
    return ExecutionConfig("next_open", capital, 10.0, "standardized", scale, False, False)  # type: ignore[arg-type]


def _engine(scale: float = 0.0, capital: float = 1_000_000.0, cal: TradingCalendar = CAL,
            regime: str = "primary") -> BacktestEngine:
    cfg = _cfg(scale, capital)
    return BacktestEngine(cfg, CostModel(load_cost_schedule(), cfg), cal, regime_variant=regime)


def _prices(n: int, opens=None, closes=None) -> pd.DataFrame:
    opens = opens if opens is not None else [100.0 + i for i in range(n)]
    closes = closes if closes is not None else [o + 0.5 if o == o else np.nan for o in opens]
    return pd.DataFrame({"exec_open": opens, "exec_close": closes, "verified": [True] * n},
                        index=pd.Index(S[:n], dtype=object, name="session_date"))


def _pos(values) -> pd.Series:
    return pd.Series(values, index=pd.Index(S[:len(values)], dtype=object), dtype="int64")


# ---------------------------------------------------------------- next-open execution (hand calculation)

def test_next_open_execution_frictionless_hand_calc():
    # target 1 decided at close S1 -> buy at open S2 = 102.00: q = floor(1,000,000 / 102) = 9,803, cash 94.00
    # target 0 decided at close S4 -> sell at open S5 = 105.00: cash 94 + 9,803 x 105 = 1,029,409.00
    r = _engine(0.0).run(_prices(6), CorporateActions(), _pos([0, 1, 1, 1, 0, 0]))
    t = r.trades
    assert list(t["session"]) == [S[2], S[5]]
    assert list(t["decision_session"]) == [S[1], S[4]]
    assert list(t["fill_price"]) == [102.0, 105.0]          # opens of t+1, never closes of t
    assert list(t["quantity"]) == [9803, 9803]
    assert r.cash_series.iloc[2] == 94.0
    assert r.equity.iloc[2] == 94.0 + 9803 * 102.5          # 1,004,901.50
    assert r.cash_series.iloc[5] == 1_029_409.0
    assert r.equity.iloc[0] == r.equity.iloc[1] == 1_000_000.0
    assert np.isnan(r.daily_returns.iloc[0])
    assert r.daily_returns.iloc[2] == pytest.approx(1_004_901.5 / 1_000_000.0 - 1)


def test_next_open_execution_with_costs_independent_calc():
    # 1x: s = 10 bps -> buy fill 102 x 1.001 = 102.102; combined buy cost rate 0.001187406 (D53 total rounding)
    r = _engine(1.0).run(_prices(6), CorporateActions(), _pos([0, 1, 1, 1, 0, 0]))
    p = Decimal("102.102")
    rate_buy = Decimal("0.001187406")
    q = int((Decimal(1_000_000) / p).to_integral_value(ROUND_FLOOR))
    while q * p + (q * p * rate_buy).quantize(Decimal("0.01"), ROUND_HALF_UP) > 1_000_000:
        q -= 1
    cost = (q * p * rate_buy).quantize(Decimal("0.01"), ROUND_HALF_UP)
    assert r.trades["quantity"].iloc[0] == q
    assert Decimal(repr(float(r.trades["cost"].iloc[0]))) == cost
    assert Decimal(repr(float(r.cash_series.iloc[2]))) == (Decimal(1_000_000) - q * p - cost).quantize(Decimal("0.01"))
    # sell at 105 x 0.999 = 104.895: combined sell rate 0.001037406 + DP 15.34
    ps = Decimal("104.895")
    sell_cost = (q * ps * Decimal("0.001037406") + Decimal("15.34")).quantize(Decimal("0.01"), ROUND_HALF_UP)
    assert Decimal(repr(float(r.trades["cost"].iloc[1]))) == sell_cost
    expected_cash = (Decimal(repr(float(r.cash_series.iloc[2]))) + q * ps - sell_cost).quantize(Decimal("0.01"))
    assert Decimal(repr(float(r.cash_series.iloc[5]))) == expected_cash
    assert r.slippage_cost == pytest.approx(q * 0.102 + q * 0.105, abs=1e-6)


def test_sizing_and_cost_integration_matches_cost_model():
    r = _engine(1.0).run(_prices(6), CorporateActions(), _pos([0, 1, 1, 1, 0, 0]))
    for b, (_, tr) in zip(r.cost_breakdown, r.trades.iterrows()):
        assert b.total_inr == tr["cost"] and b.quantity == tr["quantity"]
    assert r.provenance_summary["reference_broker"].startswith("zerodha")


# ---------------------------------------------------------------- lookahead

def test_changing_prices_after_t_does_not_change_anything_up_to_t():
    rng = random.Random(7)
    pos = _pos([rng.randint(0, 1) for _ in range(40)])
    base = _prices(40, opens=[100 + rng.uniform(-5, 5) for _ in range(40)])
    r1 = _engine(1.0).run(base, CorporateActions(), pos)
    k = 25
    alt = base.copy()
    alt.iloc[k + 1:, alt.columns.get_loc("exec_open")] *= 1.7
    alt.iloc[k + 1:, alt.columns.get_loc("exec_close")] *= 0.6
    r2 = _engine(1.0).run(alt, CorporateActions(), pos)
    pd.testing.assert_series_equal(r1.equity.iloc[:k + 1], r2.equity.iloc[:k + 1])
    t1, t2 = r1.trades[r1.trades.session <= S[k]], r2.trades[r2.trades.session <= S[k]]
    pd.testing.assert_frame_equal(t1.reset_index(drop=True), t2.reset_index(drop=True))
    pd.testing.assert_series_equal(r1.executed_target, r2.executed_target)


def test_stock_return_and_signal_columns_never_read():
    pos = _pos([0, 1, 1, 0, 1, 1, 0, 0])
    base = _prices(8)
    noisy = base.assign(stock_return=np.linspace(-9, 9, 8), signal_close=1e9, signal_open=-1.0)
    a = _engine(1.0).run(base, CorporateActions(), pos)
    b = _engine(1.0).run(noisy, CorporateActions(), pos)
    pd.testing.assert_series_equal(a.equity, b.equity)
    # static check (D44 M3-2): no code in the engine module mentions stock_return (docstrings excluded)
    tree = ast.parse(inspect.getsource(engine_mod))
    names = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)
             and "stock_return" in n.value and "``stock_return``" not in n.value]
    assert names == []
    assert not any(isinstance(n, (ast.Name, ast.Attribute)) and getattr(n, "id", getattr(n, "attr", "")) ==
                   "stock_return" for n in ast.walk(tree))


# ---------------------------------------------------------------- deferred fills and stale marks (D44 M3-4)

def test_deferred_fill_executes_once_at_next_valid_open():
    opens = [100.0, 101.0, np.nan, np.nan, 104.0, 105.0]
    closes = [100.5, 101.5, 102.5, np.nan, 104.5, 105.5]
    r = _engine(0.0).run(_prices(6, opens, closes), CorporateActions(), _pos([0, 1, 1, 1, 1, 1]))
    assert len(r.trades) == 1
    tr = r.trades.iloc[0]
    assert tr["session"] == S[4] and tr["fill_price"] == 104.0 and bool(tr["deferred"])
    assert tr["decision_session"] == S[1]
    assert r.provenance_summary["deferred_fills"] == 1
    assert r.share_series.iloc[2] == 0 and r.share_series.iloc[3] == 0   # never filled at an invented price
    assert r.provenance_summary["stale_mark_sessions"] == [S[3]]


def test_conflicting_target_while_deferred_raises():
    opens = [100.0, 101.0, np.nan, 103.0]
    with pytest.raises(EngineError, match="deferred buy order"):
        _engine(0.0).run(_prices(4, opens, [100.5, 101.5, 102.5, 103.5]), CorporateActions(), _pos([0, 1, 0, 0]))


def test_stale_mark_uses_last_valid_close_zero_return():
    closes = [100.5, 101.5, 102.5, np.nan, 104.5]
    r = _engine(0.0).run(_prices(5, closes=closes), CorporateActions(), _pos([1, 1, 1, 1, 1]))
    assert r.share_series.iloc[3] > 0
    assert r.equity.iloc[3] == r.equity.iloc[2]                 # cash + shares x last valid close (102.5)
    assert r.daily_returns.iloc[3] == 0.0
    assert r.provenance_summary["stale_marks"] == 1
    assert r.provenance_summary["stale_mark_sessions"] == [S[3]]


def test_order_after_last_session_is_reported_not_dropped():
    r = _engine(0.0).run(_prices(3), CorporateActions(), _pos([0, 0, 1]))
    assert r.trades.empty
    assert r.provenance_summary["order_outstanding_at_end"] == {"side": "buy", "decision": S[2], "deferred": False}


# ---------------------------------------------------------------- calendar sessions only (D44 M3-5, D51)

def test_positions_must_be_exact_calendar_sessions():
    pos = _pos([0, 1, 1])
    weekend = pd.Series([0, 1], index=pd.Index([S[0], date(2024, 1, 6)], dtype=object))
    with pytest.raises(EngineError, match="calendar sessions"):
        _engine().run(_prices(3), CorporateActions(), weekend)
    gap = pd.Series([0, 1], index=pd.Index([S[0], S[2]], dtype=object))
    with pytest.raises(EngineError, match="calendar sessions"):
        _engine().run(_prices(3), CorporateActions(), gap)
    with pytest.raises(EngineError, match="0 or 1"):
        _engine().run(_prices(3), CorporateActions(), pos.replace(1, 2))
    with pytest.raises(EngineError, match="0 or 1"):
        _engine().run(_prices(3), CorporateActions(), pos.astype(float).where(pos == 0))


def test_non_session_rows_are_excluded_not_used():
    base = _prices(6)
    extra = pd.DataFrame({"exec_open": [1.0], "exec_close": [1.0], "verified": [True]},
                         index=pd.Index([date(2024, 1, 6)], dtype=object))     # a Saturday placeholder row
    with_extra = pd.concat([base, extra]).sort_index()
    pos = _pos([0, 1, 1, 1, 0, 0])
    a = _engine().run(base, CorporateActions(), pos)
    b = _engine().run(with_extra, CorporateActions(), pos)
    pd.testing.assert_series_equal(a.equity, b.equity)
    assert b.provenance_summary["non_session_rows_excluded"] == 1


def test_unresolved_calendar_dates_are_reported():
    cal = _calendar([Reconciliation(S[2], "session", "x", "unresolved", "")])
    r = _engine(cal=cal).run(_prices(5), CorporateActions(), _pos([0, 1, 1, 1, 1]))
    assert r.provenance_summary["unresolved_calendar_sessions_in_run"] == [S[2]]


def test_unverified_row_inside_run_raises():
    p = _prices(5)
    p["verified"] = [True, True, False, True, True]
    with pytest.raises(EngineError, match="unverified"):
        _engine().run(p, CorporateActions(), _pos([0, 1, 1, 1, 1]))


# ---------------------------------------------------------------- D43 exclusion windows (T9-T12)

# window with E-2 = S[3], E-1 = S[4], E = S[5]
WIN = WindowAction(ex_date=S[5], exit_fill=S[4], forced_decision=S[3], event_type="rights_issue")
CA_W = CorporateActions(windows=(WIN,), windows_sha256="abc")


def test_t9_own_target_one_at_e_minus_1_buys_at_open_e():
    r = _engine(1.0).run(_prices(8), CA_W, _pos([1] * 8))
    t = r.trades
    assert list(zip(t["session"], t["side"])) == [(S[1], "buy"), (S[4], "sell"), (S[5], "buy")]
    assert bool(t["forced_exit"].iloc[1])
    buy_e = t.iloc[2]
    ret_e = r.daily_returns.loc[S[5]]
    assert np.isfinite(ret_e)
    eq_prev = r.equity.loc[S[4]]
    cash_e = r.cash_series.loc[S[5]]
    close_e = 105.5
    assert r.equity.loc[S[5]] == pytest.approx(cash_e + buy_e["quantity"] * close_e, abs=1e-9)
    assert ret_e == pytest.approx((cash_e + buy_e["quantity"] * close_e) / eq_prev - 1, abs=1e-15)
    assert buy_e["cost"] > 0                                   # buy costs included in the return on E
    assert r.provenance_summary["forced_exits"] == 1


def test_t10_own_target_zero_at_e_minus_1_stays_flat():
    r = _engine(1.0).run(_prices(8), CA_W, _pos([1, 1, 1, 1, 0, 0, 0, 0]))
    assert S[5] not in set(r.trades["session"])
    assert r.share_series.loc[S[5]] == 0
    assert r.daily_returns.loc[S[5]] == 0.0


def test_t11_own_target_unchanged_only_executed_target_at_e_minus_2_differs():
    pos = _pos([1] * 8)
    with_w = _engine(1.0).run(_prices(8), CA_W, pos)
    without = _engine(1.0).run(_prices(8), CorporateActions(), pos)
    pd.testing.assert_series_equal(with_w.own_target, pos.rename("own_target"))
    pd.testing.assert_series_equal(without.own_target, pos.rename("own_target"))
    diff = with_w.executed_target != without.executed_target
    assert list(diff[diff].index) == [S[3]]
    assert with_w.executed_target.loc[S[3]] == 0


def test_t12_same_windows_for_every_strategy_and_no_holding_across_e():
    strategies = {"benchmark": [1] * 8, "a": [0, 1, 1, 1, 1, 1, 1, 0], "b": [1, 0, 1, 1, 0, 1, 1, 1]}
    results = {k: _engine(1.0).run(_prices(8), CA_W, _pos(v)) for k, v in strategies.items()}
    for r in results.values():
        assert r.provenance_summary["windows_applied"] == [S[5]]
        assert r.share_series.loc[S[4]] == 0                   # flat at close E-1
    check_comparable(*results.values())


def test_t12_forced_exit_that_cannot_fill_at_e_minus_1_raises():
    opens = [100.0, 101.0, 102.0, 103.0, np.nan, 105.0, 106.0, 107.0]
    with pytest.raises(EngineError, match="T12"):
        _engine(1.0).run(_prices(8, opens), CA_W, _pos([1] * 8))


def test_window_dates_must_be_consecutive_sessions():
    bad = WindowAction(ex_date=S[6], exit_fill=S[4], forced_decision=S[3], event_type="demerger")
    with pytest.raises(EngineError, match="consecutive"):
        _engine().run(_prices(8), CorporateActions(windows=(bad,)), _pos([1] * 8))


# ---------------------------------------------------------------- run identifiers

def test_run_identifiers_and_comparison_refusal():
    pos, px = _pos([0, 1, 1, 0]), _prices(4)
    a = _engine(1.0).run(px, CorporateActions(), pos)
    assert a.identifiers.cost_schedule_id == "standardized" and a.identifiers.cost_scale == 1.0
    assert check_comparable(a, _engine(1.0).run(px, CorporateActions(), pos)) == a.identifiers
    with pytest.raises(RunMismatchError, match="identifiers"):
        check_comparable(a, _engine(2.0).run(px, CorporateActions(), pos))
    with pytest.raises(RunMismatchError, match="identifiers"):
        check_comparable(a, _engine(1.0, regime="smoothed_retro").run(px, CorporateActions(), pos))
    with pytest.raises(RunMismatchError, match="window"):
        check_comparable(a, _engine(1.0).run(px, CorporateActions(windows_sha256="other"), pos))
    with pytest.raises(RunMismatchError, match="ExecutionConfig"):
        check_comparable(a, _engine(1.0, capital=500_000.0).run(px, CorporateActions(), pos))


def test_engine_refuses_mismatched_cost_model():
    with pytest.raises(EngineError):
        BacktestEngine(_cfg(1.0), CostModel(load_cost_schedule(), _cfg(2.0)), CAL, regime_variant="primary")
    with pytest.raises(EngineError):
        BacktestEngine(_cfg(1.0), CostModel(load_cost_schedule(), _cfg(1.0)), CAL, regime_variant="")


# ---------------------------------------------------------------- dividends and splits

def test_dividend_receivable_then_cash_and_not_used_for_sizing():
    # hold 9,900 shares (0x, open 101 at S1 -> q = floor(1e6/101) = 9,900, cash 100.00); ex-date S3, DPS 10.
    # receivable 99,000 on S3; sold at open S5, rebought at open S7 from CASH ONLY (payment assumed S3 + 30 days)
    pos = _pos([1, 1, 1, 1, 0, 0, 1, 1, 1, 1])
    ca = CorporateActions(dividends=(DividendAction(S[3], 10.0, "unverified"),))
    r = _engine(0.0).run(_prices(10), ca, pos)
    assert r.receivable_series.loc[S[3]] == 99_000.0
    assert r.equity.loc[S[3]] == 100.0 + 9_900 * 103.5 + 99_000.0
    sell_cash = 100.0 + 9_900 * 105.0
    assert r.cash_series.loc[S[5]] == sell_cash
    rebuy = r.trades.iloc[-1]
    assert rebuy["session"] == S[7] and rebuy["quantity"] == int(sell_cash // 107.0)   # receivable not spendable
    assert r.provenance_summary["dividends_unverified"] == 1
    assert r.provenance_summary["payment_date_assumed"] == 1


def test_dividend_paid_on_assumed_payment_date():
    pos = _pos([1] * 40)
    ca = CorporateActions(dividends=(DividendAction(S[3], 2.0, "unverified"),))
    r = _engine(0.0).run(_prices(40), ca, pos)
    pay = date(2024, 2, 5)                            # Thu 4 Jan + 30 = Sat 3 Feb -> Mon 5 Feb
    before, on = r.receivable_series.loc[S[S.index(pay) - 1]], r.receivable_series.loc[pay]
    assert before == 9_900 * 2.0 and on == 0.0
    assert r.cash_series.loc[pay] == r.cash_series.loc[S[S.index(pay) - 1]] + 19_800.0


def test_split_mid_position_keeps_equity_continuous():
    # 1:2 split on S3: unadjusted prices halve from S3; shares double
    opens = [100.0, 101.0, 102.0, 51.5, 52.0]
    closes = [100.5, 101.5, 103.0, 51.5, 52.5]
    r = _engine(0.0).run(_prices(5, opens, closes), CorporateActions(splits=(SplitAction(S[3], 2.0),)),
                         _pos([1] * 5))
    assert r.share_series.loc[S[3]] == 2 * r.share_series.loc[S[2]]
    assert r.equity.loc[S[3]] == r.cash_series.loc[S[3]] + r.share_series.loc[S[3]] * 51.5
    assert r.cash_series.loc[S[3]] == r.cash_series.loc[S[2]]


def test_split_bonus_fractional_entitlement_counted():
    opens = [100.0, 101.0, 102.0, 68.0, 69.0]
    r = _engine(0.0, capital=10_000.0).run(_prices(5, opens), CorporateActions(splits=(SplitAction(S[3], 1.5),)),
                                           _pos([1] * 5))
    # q = floor(10,000 / 101) = 99 -> 148.5 -> 148 shares + 0.5 x 68.00 = 34.00 cash
    assert r.share_series.loc[S[3]] == 148
    assert r.cash_series.loc[S[3]] == r.cash_series.loc[S[2]] + 34.0
    assert r.provenance_summary["fractional_entitlements"] == 1


# ---------------------------------------------------------------- invariants under random positions

def test_randomized_invariants():
    rng = random.Random(20261116)
    for _ in range(25):
        n = 60
        opens = [round(100 * (1 + 0.3 * rng.random()), 2) for _ in range(n)]
        closes = [round(o * (1 + rng.uniform(-0.02, 0.02)), 2) for o in opens]
        for k in rng.sample(range(2, n), 4):
            opens[k] = np.nan                         # sessions with no open -> deferred fills
        pos_vals, cur = [], 0
        for i in range(n):
            if not np.isfinite(opens[i]) and i > 0:
                pos_vals.append(cur)                  # no new target while an order may be deferred
                continue
            if rng.random() < 0.2:
                cur = 1 - cur
            pos_vals.append(cur)
        # avoid a target change on the close right after a deferred decision (raises by design)
        for i in range(1, n):
            if not np.isfinite(opens[i]) and i + 1 < n:
                pos_vals[i] = pos_vals[i - 1]
                if i + 1 < n and not np.isfinite(opens[i + 1]):
                    continue
        try:
            r = _engine(rng.choice([0.0, 1.0, 2.0])).run(_prices(n, opens, closes), CorporateActions(),
                                                         _pos(pos_vals))
        except EngineError as exc:
            assert "deferred" in str(exc)
            continue
        assert (r.cash_series >= 0).all()
        assert (r.share_series >= 0).all() and r.share_series.dtype == np.int64
        for i, d in enumerate(S[:n]):
            if d not in r.provenance_summary["stale_mark_sessions"]:
                assert r.equity.loc[d] == pytest.approx(r.cash_series.loc[d] + r.share_series.loc[d] *
                                                        round(closes[i], 2) + r.receivable_series.loc[d], abs=1e-6)
