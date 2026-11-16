"""M3 engine on real local data: D44 M3-7 buy-and-hold reconstruction (audit C5) and a D43 windowed exact test.

Skipped when the local D43 execution build is absent (fresh clone). Expected values are recomputed independently
from the data files (Yahoo ``stock_splits`` column, execution closes/opens, served dividends), not from engine code.
"""
from __future__ import annotations

import json
from datetime import date, timedelta
from decimal import ROUND_FLOOR, Decimal
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from atrp.backtest.costs import CostModel, load_cost_schedule
from atrp.backtest.engine import BacktestEngine, CorporateActions, WindowAction
from atrp.backtest.execution import ExecutionConfig, paisa_price
from atrp.backtest.inputs import EngineInputs, InputError, load_engine_inputs
from atrp.common.config import PROJECT_ROOT, file_sha256
from atrp.data.calendar import TradingCalendar, load_reconciliation, xbom_sessions
from atrp.data.signals import execution_manifest

MANIFESTS = list((PROJECT_ROOT / "data" / "manifests").glob("d43_execution_*.json"))
pytestmark = pytest.mark.skipif(not MANIFESTS, reason="no local D43 execution manifest")

CAL_START, CAL_END = date(2014, 1, 1), date(2026, 12, 31)


@pytest.fixture(scope="module")
def cal() -> TradingCalendar:
    base, _ = xbom_sessions(CAL_START, CAL_END)
    return TradingCalendar(base, load_reconciliation(PROJECT_ROOT / "config" / "calendar_reconciliation.yaml"),
                           start=CAL_START, end=CAL_END)


def _engine(cal, capital: float) -> BacktestEngine:
    cfg = ExecutionConfig("next_open", capital, 10.0, "standardized", 0.0, False, False)  # type: ignore[arg-type]
    return BacktestEngine(cfg, CostModel(load_cost_schedule(), cfg), cal, regime_variant="primary")


def _first_valid_session(inputs: EngineInputs) -> date:
    """Test helper (moved from ``atrp.backtest.inputs`` 2026-11-16, interface decision B; logic unchanged)."""
    ok = inputs.prices["exec_open"].notna() & inputs.prices["exec_close"].notna()
    if not ok.any():
        raise InputError(f"{inputs.ticker}: no session with an open and a close")
    return ok.index[np.argmax(ok.to_numpy())]


def _one_share_run(cal, inp, ca):
    s0 = _first_valid_session(inp)
    sessions = list(inp.prices.loc[s0:].index)
    s1 = sessions[1]
    capital = paisa_price(float(inp.prices.loc[s1, "exec_open"]))      # 0x: exactly one share at open s1
    pos = pd.Series(1, index=pd.Index(sessions, dtype=object), dtype="int64")
    return _engine(cal, capital).run(inp.prices.loc[s0:], ca, pos), sessions


def _yahoo_split_shares(ticker: str, sessions: list[date]) -> pd.Series:
    """Independent share count: 1 share x every Yahoo-served split ratio with ex-date after s1 (M1d file column)."""
    rec = pd.read_parquet(sorted((PROJECT_ROOT / "data" / "processed" / "prices").glob(f"*_{ticker}/*.parquet"))[-1])
    k = rec["stock_splits"].reindex(pd.Index(sessions, dtype=object)).fillna(0.0)
    shares, out = 1, []
    for i, d in enumerate(sessions):
        if i >= 2 and k.loc[d] > 0:
            assert float(k.loc[d]).is_integer(), "M3-7 (i) needs integer ratios"
            shares *= int(k.loc[d])
        out.append(shares if i >= 1 else 0)
    return pd.Series(out, index=pd.Index(sessions, dtype=object))


# ---------------------------------------------------------------- M3-7 (i) price component — INFY

def test_m37_price_component_one_share_infy(cal):
    inp = load_engine_inputs("INFY.NS", cal, CAL_START, date(2026, 11, 9))
    assert inp.corporate_actions.windows == ()                 # a stock with split/bonus events and no window
    assert len(inp.corporate_actions.splits) >= 1
    r, sessions = _one_share_run(cal, inp, CorporateActions(splits=inp.corporate_actions.splits))
    assert r.trades.shape[0] == 1 and r.trades["quantity"].iloc[0] == 1 and r.cash_series.iloc[1] == 0.0
    shares = _yahoo_split_shares("INFY.NS", sessions)
    pd.testing.assert_series_equal(r.share_series.iloc[1:], shares.iloc[1:].astype("int64"), check_names=False)
    closes = inp.prices["exec_close"].loc[sessions]
    sig = inp.signal_close.loc[sessions]
    s1 = sessions[1]
    checked = 0
    for d in sessions[1:]:
        if not np.isfinite(closes.loc[d]):
            continue
        expected = shares.loc[d] * paisa_price(float(closes.loc[d]))
        assert r.equity.loc[d] == pytest.approx(expected, abs=1e-9)          # to the paisa (exact)
        # ratio to the split-adjusted close: differs only by the paisa rounding of execution closes
        ratio_value = r.equity.loc[s1] * sig.loc[d] / sig.loc[s1]
        assert abs(r.equity.loc[d] - ratio_value) <= 0.005 * shares.loc[d] + 0.005 * (sig.loc[d] / sig.loc[s1]) + 1e-6
        checked += 1
    assert checked > 2500


# ---------------------------------------------------------------- M3-7 (ii) dividend component — INFY

def test_m37_dividend_component_infy(cal):
    inp = load_engine_inputs("INFY.NS", cal, CAL_START, date(2026, 11, 9))
    price_only, sessions = _one_share_run(cal, inp, CorporateActions(splits=inp.corporate_actions.splits))
    full, _ = _one_share_run(cal, inp, inp.corporate_actions)
    shares = _yahoo_split_shares("INFY.NS", sessions)
    # independent recomputation: receivable on the ex-date, cash on ex-date + 30 days (rolled to the next session)
    rec = pd.read_parquet(sorted((PROJECT_ROOT / "data" / "processed" / "prices").glob("*_INFY.NS/*.parquet"))[-1])
    events = []
    for d, row in rec[rec["dividends"] > 0].iterrows():
        if sessions[2] <= d <= sessions[-1]:
            amount = shares.loc[d] * float(row["dividends"]) * float(row["factor_F"])
            t = d + timedelta(days=30)
            pay = t if cal.is_session(t) else cal.next_session(t)
            events.append((d, pay, amount))
    assert len(events) >= 20
    assert all(dv.amount_status == "unverified" for dv in inp.corporate_actions.dividends)
    cash, paid = 0.0, set()
    for d in sessions:
        due = [e for e in events if e[1] <= d and e not in paid]
        if due:
            cash = round(cash + sum(e[2] for e in due), 2)
            paid.update(due)
        pending = sum(e[2] for e in events if e[0] <= d and e not in paid)
        diff = full.equity.loc[d] - price_only.equity.loc[d]
        assert diff == pytest.approx(cash + pending, abs=1e-6), d
    assert full.provenance_summary["payment_date_assumed"] == len(events)
    assert full.provenance_summary["dividends_unverified"] == len(events)


# ---------------------------------------------------------------- M3-7 (iii) Adj Close — diagnostic only

def test_m37_adj_close_diagnostic_only(cal, record_property):
    inp = load_engine_inputs("INFY.NS", cal, CAL_START, date(2026, 11, 9))
    full, sessions = _one_share_run(cal, inp, inp.corporate_actions)
    s1, T = sessions[1], sessions[-1]
    ledger_tr = full.equity.loc[T] / full.equity.loc[s1] - 1
    adj_tr = inp.adj_close.loc[T] / inp.adj_close.loc[s1] - 1
    gap = adj_tr - ledger_tr
    record_property("m37_infy_ledger_total_return", float(ledger_tr))
    record_property("m37_infy_adj_close_total_return", float(adj_tr))
    record_property("m37_infy_gap", float(gap))
    print(f"\nM3-7 (iii) INFY {s1}..{T}: ledger {ledger_tr:.6f}, Adj Close {adj_tr:.6f}, gap {gap:.6f}")
    assert np.isfinite(gap)                                     # diagnostic, never the pass criterion
    assert gap >= 0                                             # no reinvestment -> ledger cannot exceed Adj Close


# ---------------------------------------------------------------- M3-7 (iv) windowed stock — SHRIRAMFIN

def _engine_accounting_validation_inputs(ticker: str, cal, start: date, end: date) -> SimpleNamespace:
    """ENGINE-ACCOUNTING VALIDATION ONLY — not a D55 research/backtest run and produces no research result.

    Approved 2026-11-16 (D44 M3-7 (iv) vs D55, option A): D55's clean-start exclusion applies to research/backtest
    runs and inference, not to isolated tests of corporate-action execution mechanics. Inputs come directly from the
    hash-checked D43 execution file and window table (bound via config/d41_eligibility.yaml), bypassing
    ``load_engine_inputs``. Prices and D43 windows only: no dividend amounts, no dividend claims, no splits.
    """
    man = json.loads(execution_manifest().read_text(encoding="utf-8"))
    (out,) = [o for o in man["outputs"] if o["ticker"] == ticker]
    exec_path, win_path = PROJECT_ROOT / out["path"], PROJECT_ROOT / man["windows"]["path"]
    assert file_sha256(exec_path) == out["sha256"], "execution file differs from the D43 manifest"
    assert file_sha256(win_path) == man["windows"]["sha256"], "window table differs from the D43 manifest"
    ex = pd.read_parquet(exec_path)
    prices = ex.reindex(pd.Index(cal.sessions(start, end), dtype=object, name="session_date"))[
        ["exec_open", "exec_close", "verified"]]
    assert (prices["verified"] == True).all()                                   # noqa: E712 (verified rows only)
    win = pd.read_parquet(win_path)
    windows = tuple(WindowAction(r.ex_date, r.exit_fill, r.forced_decision, r.event_type)
                    for r in win[win["ticker"] == ticker].itertuples(index=False))
    return SimpleNamespace(prices=prices, corporate_actions=CorporateActions(
        windows=windows, windows_sha256=man["windows"]["sha256"]))


def test_m37_windowed_exact_shriramfin(cal):
    """D44 M3-7 (iv) — ENGINE-ACCOUNTING VALIDATION (forced exit and re-entry across a real D43 window); not a D55
    research/backtest run, no research metrics or inference."""
    start, end = date(2020, 1, 1), date(2020, 12, 31)
    inp = _engine_accounting_validation_inputs("SHRIRAMFIN.NS", cal, start, end)
    (w,) = inp.corporate_actions.windows
    assert w.ex_date == date(2020, 7, 9)
    sessions = list(inp.prices.index)
    pos = pd.Series(1, index=pd.Index(sessions, dtype=object), dtype="int64")
    ca = CorporateActions(windows=inp.corporate_actions.windows, windows_sha256=inp.corporate_actions.windows_sha256)
    r = _engine(cal, 1_000_000.0).run(inp.prices, ca, pos)
    assert r.provenance_summary["deferred_fills"] == 0 and r.provenance_summary["forced_exits"] == 1
    o = {d: Decimal(repr(paisa_price(float(inp.prices.loc[d, "exec_open"])))) for d in
         (sessions[1], w.exit_fill, w.ex_date)}
    q0 = int((Decimal(1_000_000) / o[sessions[1]]).to_integral_value(ROUND_FLOOR))
    cash = Decimal(1_000_000) - q0 * o[sessions[1]]
    cash += q0 * o[w.exit_fill]                                 # forced sale at open E-1
    q1 = int((cash / o[w.ex_date]).to_integral_value(ROUND_FLOOR))
    cash -= q1 * o[w.ex_date]                                   # own target 1 at close E-1 -> buy at open E
    T = sessions[-1]
    close_T = Decimal(repr(paisa_price(float(inp.prices.loc[T, "exec_close"]))))
    assert list(r.trades["quantity"]) == [q0, q0, q1]
    assert Decimal(repr(float(r.cash_series.loc[T]))) == cash
    assert Decimal(repr(float(r.equity.loc[T]))).quantize(Decimal("0.01")) == (cash + q1 * close_T)
    assert r.share_series.loc[w.exit_fill] == 0                 # flat at close E-1 (T12)


# ---------------------------------------------------------------- dividend-basis ambiguity is refused, not guessed (D55)

def test_dividends_in_hidden_adjustment_periods_are_refused(cal):
    with pytest.raises(InputError, match="D55"):          # superseded exact-g guard -> D55 clean-start rule
        load_engine_inputs("ITC.NS", cal, CAL_START, date(2026, 11, 9))
    # the same stock from its D55 clean start loads (dividends on the final verified basis)
    inp = load_engine_inputs("ITC.NS", cal, date(2025, 1, 6), date(2026, 11, 9))
    assert all(d.amount_status == "unverified" for d in inp.corporate_actions.dividends)
