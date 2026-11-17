"""G4 test support: ledger-accounting checks on an M3 ``BacktestResult`` using public fields only.

Not collected by pytest (no ``test_`` prefix) and not a metrics module: it computes no Sharpe, Sortino, drawdown,
CAGR, win rate or exposure (T1 is not authorized). It reproduces the M3 marking and dividend rules from the public
result fields and the engine inputs, and checks the reviewed G4 interval partition:

    E[N] - E[0] = sum_k C_k + O + sum_g F_g,   C_k = E[e_k] - E[b_k - 1],  O = E[N] - E[b_open - 1],
                                              F_g = E[end_g] - E[start_g - 1]

over a disjoint, complete partition of the return intervals {1..N}. The telescoping assertion validates the
partition and indexing only; the ledger-substantive checks are the exact equity-component and dividend-receivable
reconstructions and the flat-gap rules (exactly 0.0 without settlement; paise residual with settlement).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from fractions import Fraction

import numpy as np
import pandas as pd

from atrp.backtest.engine import BacktestResult, CorporateActions
from atrp.backtest.execution import paisa_price
from atrp.backtest.ledger import assumed_payment_date
from atrp.data.calendar import TradingCalendar
from atrp.data.corporate_actions import ratio_fraction

# One paise rounding per settlement session (Ledger.settle_dividends rounds the fsum of all due amounts once),
# plus a float allowance far below one paisa (float64 ulp near Rs 1e6-1e7 is about 1e-10-2e-9).
SETTLEMENT_RESIDUAL_LIMIT = 0.005 + 1e-6


@dataclass(frozen=True)
class Partition:
    n: int                                        # index of the last session (N); return intervals are 1..N
    cycles: tuple[tuple[int, int], ...]           # completed cycles (buy-fill index b, sell-fill index e)
    open_buy: int | None                          # buy-fill index of a final open cycle
    gaps: tuple[tuple[int, int], ...]             # flat gaps (start_g, end_g), maximal runs

    def blocks(self) -> list[tuple[str, int, int]]:
        out = [("cycle", b, e) for b, e in self.cycles] + [("gap", g0, g1) for g0, g1 in self.gaps]
        if self.open_buy is not None:
            out.append(("open", self.open_buy, self.n))
        return sorted(out, key=lambda x: x[1])


def _sessions(r: BacktestResult) -> tuple[list[date], dict[date, int]]:
    s = list(r.equity.index)
    return s, {d: i for i, d in enumerate(s)}


def _split_shares(before: int, ratio: float) -> int:
    """Ledger.apply_split rule: floor(shares x k), k as the exact fraction of the ratio."""
    return int(math.floor(before * ratio_fraction(float(ratio))))


def partition(r: BacktestResult) -> Partition:
    """Cycles from the fill records (alternating, first fill a buy) and flat gaps as the complement."""
    s, pos = _sessions(r)
    n = len(s) - 1
    rows = r.trades.to_dict("records")
    idx = [pos[x["session"]] for x in rows]
    assert all(a < b for a, b in zip(idx, idx[1:])), "fills are not in strictly increasing session order"
    assert all(i >= 1 for i in idx), "a fill on the first evaluation session (no order can exist before it)"
    sides = [x["side"] for x in rows]
    assert sides == [("buy", "sell")[j % 2] for j in range(len(sides))], f"fills do not alternate buy/sell: {sides}"
    cycles = tuple((idx[j], idx[j + 1]) for j in range(0, len(idx) - 1, 2))
    open_buy = idx[-1] if len(idx) % 2 else None
    covered: set[int] = set()
    for b, e in cycles:
        covered.update(range(b, e + 1))
    if open_buy is not None:
        covered.update(range(open_buy, n + 1))
    gaps, t = [], 1
    while t <= n:
        if t in covered:
            t += 1
            continue
        g0 = t
        while t <= n and t not in covered:
            t += 1
        gaps.append((g0, t - 1))
    return Partition(n, cycles, open_buy, tuple(gaps))


def check_partition_and_identity(r: BacktestResult, part: Partition) -> dict:
    """Disjoint, complete partition of {1..N}; exact telescoping on the stored float equity values."""
    intervals = [t for _, a, b in part.blocks() for t in range(a, b + 1)]
    assert sorted(intervals) == list(range(1, part.n + 1)), "blocks do not partition the return intervals exactly"
    e = r.equity.to_numpy()
    fr = [Fraction(float(v)) for v in e]
    c = [fr[e_k] - fr[b_k - 1] for b_k, e_k in part.cycles]
    o = fr[part.n] - fr[part.open_buy - 1] if part.open_buy is not None else Fraction(0)
    f = [fr[g1] - fr[g0 - 1] for g0, g1 in part.gaps]
    assert sum(c, Fraction(0)) + o + sum(f, Fraction(0)) == fr[part.n] - fr[0], "telescoping identity failed"
    return {"cycle_pnl": [float(x) for x in c], "open_pnl": float(o) if part.open_buy is not None else None,
            "gap_changes": [float(x) for x in f], "total_change": float(fr[part.n] - fr[0])}


def check_trades(r: BacktestResult, part: Partition, ca: CorporateActions) -> None:
    """Buy from flat; every sell closes the full position (split on the sell-fill session applied first)."""
    s, pos = _sessions(r)
    sh = r.share_series.to_numpy()
    splits = {x.ex_date: x.ratio for x in ca.splits}
    rows = r.trades.to_dict("records")
    by_index = {pos[x["session"]]: x for x in rows}
    for b, e in list(part.cycles) + ([(part.open_buy, None)] if part.open_buy is not None else []):
        buy = by_index[b]
        assert sh[b - 1] == 0 and sh[b] == buy["quantity"] > 0, f"buy at {s[b]} not from flat / quantity mismatch"
        assert not buy["forced_exit"]
        end = part.n + 1 if e is None else e
        assert (sh[b:end] > 0).all(), f"position not held throughout the cycle starting {s[b]}"
        if e is None:
            continue
        sell = by_index[e]
        expected = int(sh[e - 1])
        if s[e] in splits:
            expected = _split_shares(expected, splits[s[e]])
        assert sell["quantity"] == expected and sh[e] == 0, f"sell at {s[e]} did not close the full position"
    if part.open_buy is None:
        assert sh[-1] == 0
    else:
        assert sh[-1] > 0
    out = r.provenance_summary["order_outstanding_at_end"]
    if out is not None:                                       # reported, never a fill
        assert out["decision"] not in set(r.trades["decision_session"])
        assert not rows or out["decision"] >= rows[-1]["session"]
    assert [float(x) for x in r.trades["cost"]] == [b.total_inr for b in r.cost_breakdown]


def check_equity_components(r: BacktestResult, prices: pd.DataFrame, ca: CorporateActions) -> None:
    """Exact: E_t = cash_t + shares_t x close_used_t + receivable_t (Ledger.equity order); flat with no close yet:
    E_t = cash_t + receivable_t. close_used = paisa close, or the last valid one (reset by a split while held)."""
    s, _ = _sessions(r)
    assert list(prices.index) == s, "price index differs from the result's sessions"
    e, cash = r.equity.to_numpy(), r.cash_series.to_numpy()
    sh, rec = r.share_series.to_numpy(), r.receivable_series.to_numpy()
    closes = prices["exec_close"].to_numpy()
    splits = {x.ex_date for x in ca.splits}
    assert e[0] == r.execution_config.initial_capital, "first session is not cash-only initial capital"
    assert np.isnan(r.daily_returns.iloc[0]) and r.daily_returns.iloc[1:].notna().all()
    last: float | None = None
    for i, t in enumerate(s):
        if t in splits and i > 0 and sh[i - 1] > 0:
            last = None
        c = closes[i]
        if c is not None and np.isfinite(c):
            last = paisa_price(float(c))
        if last is None:
            assert sh[i] == 0, f"{t}: shares held without any valid close"
            expected = cash[i] + rec[i]
        else:
            expected = cash[i] + sh[i] * last + rec[i]
        assert e[i] == expected, f"{t}: equity {e[i]!r} != reconstructed {expected!r}"


def expected_receivables(r: BacktestResult, ca: CorporateActions, calendar: TradingCalendar) -> tuple[np.ndarray, set[int]]:
    """Receivable at each close from ex-dates (shares at the previous close, after a same-day split), unadjusted
    DPS and actual or assumed payment dates; settled on the first session on or after payment. Also returns the
    settlement-session indices."""
    s, pos = _sessions(r)
    sh = r.share_series.to_numpy()
    splits = {x.ex_date: x.ratio for x in ca.splits}
    booked: list[tuple[int, date, float]] = []
    for dv in ca.dividends:
        i = pos.get(dv.ex_date)
        if i is None or i == 0:
            continue
        held = int(sh[i - 1])
        if dv.ex_date in splits and held > 0:
            held = _split_shares(held, splits[dv.ex_date])
        amount = held * float(dv.dps_unadj)
        if amount <= 0:
            continue
        pay = dv.payment_date if dv.payment_date is not None else assumed_payment_date(dv.ex_date, calendar).date
        booked.append((i, pay, amount))
    exp = np.array([math.fsum(a for i0, pay, a in booked if i0 <= i and pay > s[i]) for i in range(len(s))])
    settle = {i for i0, pay, _ in booked for i in range(len(s)) if i0 <= i and pay <= s[i] and (i == i0 or pay > s[i - 1])}
    return exp, settle


def check_receivables(r: BacktestResult, ca: CorporateActions, calendar: TradingCalendar) -> set[int]:
    exp, settle = expected_receivables(r, ca, calendar)
    assert np.array_equal(r.receivable_series.to_numpy(), exp), "receivable series differs from reconstruction"
    return settle


def check_flat_gaps(r: BacktestResult, part: Partition, settle: set[int]) -> dict:
    """Shares 0 throughout each gap and at its preceding close; no booking while flat; per session, dE == 0.0
    exactly unless the receivable falls (a settlement), then |dE| <= 0.005 + 1e-6."""
    e, sh, rec = r.equity.to_numpy(), r.share_series.to_numpy(), r.receivable_series.to_numpy()
    n_settle, max_residual = 0, 0.0
    for g0, g1 in part.gaps:
        assert (sh[g0 - 1:g1 + 1] == 0).all(), f"shares held inside the flat gap {g0}..{g1}"
        for t in range(g0, g1 + 1):
            d_rec, d_e = rec[t] - rec[t - 1], e[t] - e[t - 1]
            assert d_rec <= 0, f"receivable booked while flat at index {t}"
            if d_rec < 0:
                assert t in settle, f"receivable fell at index {t} without a reconstructed settlement"
                assert abs(d_e) <= SETTLEMENT_RESIDUAL_LIMIT, f"settlement residual {d_e!r} at index {t}"
                n_settle += 1
                max_residual = max(max_residual, abs(float(d_e)))
            else:
                assert d_e == 0.0, f"flat session {t} changed equity by {d_e!r} without a settlement"
    return {"gap_settlement_sessions": n_settle, "max_gap_settlement_residual": max_residual}


def check_stale_marks(r: BacktestResult, ca: CorporateActions, settle: set[int]) -> int:
    """A stale-mark session with no fill, split, dividend ex-date or settlement has an exact 0.0 return."""
    s, pos = _sessions(r)
    fills = {pos[d] for d in r.trades["session"]}
    events = {pos[x.ex_date] for x in (*ca.splits, *ca.dividends) if x.ex_date in pos}
    checked = 0
    for d in r.provenance_summary["stale_mark_sessions"]:
        i = pos[d]
        if i == 0 or i in fills or i in events or i in settle:
            continue
        assert r.daily_returns.iloc[i] == 0.0, f"stale-mark session {d} has a non-zero return"
        checked += 1
    return checked


def check_all(r: BacktestResult, prices: pd.DataFrame, ca: CorporateActions, calendar: TradingCalendar) -> dict:
    part = partition(r)
    ident = check_partition_and_identity(r, part)
    check_trades(r, part, ca)
    check_equity_components(r, prices, ca)
    settle = check_receivables(r, ca, calendar)
    gaps = check_flat_gaps(r, part, settle)
    stale_checked = check_stale_marks(r, ca, settle)
    return {"partition": part, **ident, **gaps, "settlement_sessions": len(settle),
            "stale_zero_return_checked": stale_checked}
