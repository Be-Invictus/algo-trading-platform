"""M4 T1: performance metrics from an M3 ``BacktestResult`` (PLANNING §6.3, §6.6.1, §6.6.6; G1/G2 owner definitions).

Every metric is computed from the ledger equity of one continuous M3 run (D44 M3-1); nothing here re-prices, re-sizes
or re-costs a trade, so costs, slippage and dividends are counted exactly once (they are already in equity).

Definitions (G1, as reviewed by the project owner; items marked ``[I]`` were interpretations, confirmed by the owner
on 2026-11-18):

- daily return ``r_t = E_t / E_{t-1} - 1`` (``BacktestResult.daily_returns``); the first return is NaN and excluded.
  Return interval t (1..N) ends at close t.
- excess return ``x_t = r_t - rf_daily`` (``rf_daily`` from the frozen ``config/risk_free.yaml``).
- Sharpe ``= mean(x) / std(x, ddof=1) * sqrt(P)`` with ``P = sessions_per_year`` (252, from config). NaN if fewer than
  two valid observations, a flat cell (G2) or a zero standard deviation.
- Sortino ``= mean(x) / DD * sqrt(P)``, ``DD = sqrt(mean(min(x, 0)^2))`` over all valid sessions (non-negative excess
  returns contribute 0; ``[I]`` divisor = number of valid sessions). NaN with reason ``flat_cell`` for a flat cell and
  ``zero_downside_deviation`` when DD = 0 (G2).
- Sharpe standard error (§6.6.6 (4), owner-approved converted form): ``sqrt((1 + SR^2 / (2P)) / (N / P))`` with SR the
  annualized Sharpe and N the number of valid return observations.
- maximum drawdown: ``max_t (1 - E_t / max_{s<=t} E_s)`` from ledger equity, a positive loss magnitude.
- CAGR ``= (E_N / E_0) ** (P / N) - 1``, N = number of return intervals; NaN if E_0 or E_N <= 0 or N = 0.
- completed cycle k (buy fill b_k, sell fill e_k, forced exits included): P&L ``C_k = E[e_k] - E[b_k - 1]`` (the G4
  partition). Dividend entitlement is the ledger's: booked at ex-date for shares held at the previous close, so it is
  in the cycle iff ``b_k < ex_date <= e_k``; settlement is never added again. An open final position is reported
  separately (``O = E_N - E[b_open - 1]``) and excluded from the win rate. Win: ``C_k > 0``. Trade count = completed
  cycles (= sell fills).
- exposure = mean over return sessions of ``share_series_t > 0`` (shares held at close t). ``[I]`` The whole run uses
  return sessions 1..N, the same base as the regime cells.
- flat cell (G2) ``[I]``: no return interval in the cell had a position at either end (shares at close t-1 and at
  close t are both 0), so no return in it is attributable to a position.

No eligibility rule is applied here (the 60-session minimum belongs to the hypothesis tests and is unchanged).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from typing import Iterable

import numpy as np
import pandas as pd

from atrp.backtest.engine import BacktestResult

INSUFFICIENT = "insufficient_observations"
FLAT_CELL = "flat_cell"
ZERO_STD = "zero_std"
ZERO_DOWNSIDE = "zero_downside_deviation"
NO_CYCLES = "no_completed_cycles"
NON_POSITIVE_EQUITY = "non_positive_equity"
NO_INTERVALS = "no_return_intervals"


class MetricsError(ValueError):
    """A result or input that violates a metric precondition. Never repaired silently."""


@dataclass(frozen=True)
class MetricValue:
    """A metric value; ``value`` is NaN exactly when ``reason`` names why it is undefined."""
    value: float
    reason: str | None = None

    @property
    def defined(self) -> bool:
        return self.reason is None


@dataclass(frozen=True)
class Cycle:
    buy_session: date
    sell_session: date
    pnl: float
    forced_exit: bool


@dataclass(frozen=True)
class OpenPosition:
    buy_session: date
    pnl: float                       # E_N - E[b_open - 1], unrealized, never in the win rate


@dataclass(frozen=True)
class CellMetrics:
    """Sharpe, Sortino and exposure on a set of return sessions (a regime cell or the whole run)."""
    n_returns: int
    sharpe: MetricValue
    sortino: MetricValue
    exposure: float
    flat: bool


@dataclass(frozen=True)
class RunMetrics:
    whole: CellMetrics
    cagr: MetricValue
    max_drawdown: float
    win_rate: MetricValue
    trade_count: int
    cycles: tuple[Cycle, ...]
    open_position: OpenPosition | None
    sharpe_se: MetricValue
    rf_daily: float
    sessions_per_year: int


# ---------------------------------------------------------------- validation

def _check_params(rf_daily: float, sessions_per_year: int) -> None:
    if isinstance(rf_daily, bool) or not isinstance(rf_daily, (int, float)) or not math.isfinite(rf_daily):
        raise MetricsError(f"rf_daily must be a finite number, got {rf_daily!r}")
    if isinstance(sessions_per_year, bool) or not isinstance(sessions_per_year, int) or sessions_per_year <= 0:
        raise MetricsError(f"sessions_per_year must be a positive int, got {sessions_per_year!r}")


def validated_returns(result: BacktestResult) -> pd.Series:
    """The result's daily returns after checking they are the ledger-equity returns (first NaN, rest finite)."""
    eq, ret = result.equity, result.daily_returns
    if len(eq) == 0 or not ret.index.equals(eq.index):
        raise MetricsError("daily_returns must share the equity index and be non-empty")
    if not np.isnan(ret.iloc[0]):
        raise MetricsError("the first daily return must be NaN (no interval ends at the first session)")
    rest = ret.iloc[1:].to_numpy(dtype="float64")
    if not np.isfinite(rest).all():
        raise MetricsError("daily returns after the first session must be finite")
    e = eq.to_numpy(dtype="float64")
    if len(e) > 1 and not np.array_equal(rest, e[1:] / e[:-1] - 1.0):
        raise MetricsError("daily_returns differ from equity_t / equity_{t-1} - 1 (D44 M3-1)")
    return ret


# ---------------------------------------------------------------- ratio metrics

def sharpe(excess: Iterable[float], sessions_per_year: int, *, flat: bool = False) -> MetricValue:
    x = np.asarray(list(excess), dtype="float64")
    x = x[~np.isnan(x)]
    if x.size < 2:
        return MetricValue(math.nan, INSUFFICIENT)
    if flat:
        return MetricValue(math.nan, FLAT_CELL)
    sd = float(np.std(x, ddof=1))
    if sd == 0.0:
        return MetricValue(math.nan, ZERO_STD)
    return MetricValue(float(np.mean(x)) / sd * math.sqrt(sessions_per_year))


def sortino(excess: Iterable[float], sessions_per_year: int, *, flat: bool = False) -> MetricValue:
    x = np.asarray(list(excess), dtype="float64")
    x = x[~np.isnan(x)]
    if x.size == 0:
        return MetricValue(math.nan, INSUFFICIENT)
    if flat:
        return MetricValue(math.nan, FLAT_CELL)
    dd =math.sqrt(float(np.mean(np.minimum(x, 0.0) ** 2)))
    if dd == 0.0:
        return MetricValue(math.nan, ZERO_DOWNSIDE)
    return MetricValue(float(np.mean(x)) / dd * math.sqrt(sessions_per_year))


def sharpe_standard_error(sr: MetricValue, n_returns: int, sessions_per_year: int) -> MetricValue:
    """PLANNING §6.6.6 (4), owner-approved 2026-11-18: SE of the ANNUALIZED Sharpe estimated from daily returns,

        SE = sqrt((1 + SR_annual^2 / (2 * P)) / T_years),   T_years = N_returns / P,   P = sessions_per_year,

    i.e. the daily-frequency approximation sqrt((1 + SR_daily^2 / 2) / N_returns) scaled by sqrt(P)."""
    if not sr.defined:
        return MetricValue(math.nan, sr.reason)
    if n_returns <= 0:
        return MetricValue(math.nan, INSUFFICIENT)
    p = sessions_per_year
    return MetricValue(math.sqrt((1.0 + sr.value ** 2 / (2.0 * p)) / (n_returns / p)))


# ---------------------------------------------------------------- level metrics

def max_drawdown(equity: pd.Series) -> float:
    e = equity.to_numpy(dtype="float64")
    if e.size == 0 or not np.isfinite(e).all() or (e <= 0).any():
        raise MetricsError("equity must be non-empty, finite and positive for a drawdown")
    return float(np.max(1.0 - e / np.maximum.accumulate(e)))


def cagr(equity: pd.Series, sessions_per_year: int) -> MetricValue:
    n = len(equity) - 1
    if n <= 0:
        return MetricValue(math.nan, NO_INTERVALS)
    e0, en = float(equity.iloc[0]), float(equity.iloc[-1])
    if not (e0 > 0 and en > 0):
        return MetricValue(math.nan, NON_POSITIVE_EQUITY)
    return MetricValue((en / e0) ** (sessions_per_year / n) - 1.0)


# ---------------------------------------------------------------- trades

def cycles(result: BacktestResult) -> tuple[tuple[Cycle, ...], OpenPosition | None]:
    """Completed cycles and the final open position from the fill records (alternating, first fill a buy)."""
    eq = result.equity.to_numpy(dtype="float64")
    pos = {d: i for i, d in enumerate(result.equity.index)}
    rows = result.trades.to_dict("records")
    sides = [r["side"] for r in rows]
    if sides != [("buy", "sell")[j % 2] for j in range(len(sides))]:
        raise MetricsError(f"fills do not alternate buy/sell starting with a buy: {sides}")
    idx = [pos[r["session"]] for r in rows]
    if any(i < 1 for i in idx) or any(a >= b for a, b in zip(idx, idx[1:])):
        raise MetricsError("fills must fall on strictly increasing sessions after the first session")
    done = tuple(Cycle(rows[j]["session"], rows[j + 1]["session"], float(eq[idx[j + 1]] - eq[idx[j] - 1]),
                       bool(rows[j + 1]["forced_exit"])) for j in range(0, len(rows) - 1, 2))
    open_pos = None
    if len(rows) % 2:
        b = idx[-1]
        open_pos = OpenPosition(rows[-1]["session"], float(eq[-1] - eq[b - 1]))
    return done, open_pos


def win_rate(done: Iterable[Cycle]) -> MetricValue:
    c = list(done)
    if not c:
        return MetricValue(math.nan, NO_CYCLES)
    return MetricValue(sum(1 for x in c if x.pnl > 0) / len(c))


# ---------------------------------------------------------------- cells and the whole run

def cell_metrics(result: BacktestResult, return_sessions: Iterable[date], rf_daily: float,
                 sessions_per_year: int) -> CellMetrics:
    """Sharpe, Sortino and exposure on the given return sessions (each must be a session after the first)."""
    _check_params(rf_daily, sessions_per_year)
    ret = validated_returns(result)
    pos = {d: i for i, d in enumerate(ret.index)}
    sel = list(return_sessions)
    if len(set(sel)) != len(sel):
        raise MetricsError("return sessions contain duplicates")
    missing = [d for d in sel if d not in pos]
    if missing:
        raise MetricsError(f"return sessions not in the run: {missing[:5]}")
    ii = np.array(sorted(pos[d] for d in sel), dtype=np.int64)
    if ii.size and ii[0] < 1:
        raise MetricsError("the first session has no return interval")
    sh = result.share_series.to_numpy()
    x = ret.to_numpy(dtype="float64")[ii] - rf_daily
    flat = bool(ii.size) and bool(((sh[ii] == 0) & (sh[ii - 1] == 0)).all())
    exposure = float(np.mean(sh[ii] > 0)) if ii.size else math.nan
    return CellMetrics(int(ii.size), sharpe(x, sessions_per_year, flat=flat), sortino(x, sessions_per_year, flat=flat),
                       exposure, flat)


def run_metrics(result: BacktestResult, rf_daily: float, sessions_per_year: int) -> RunMetrics:
    """Whole-run metrics over return sessions 1..N."""
    _check_params(rf_daily, sessions_per_year)
    ret = validated_returns(result)
    whole = cell_metrics(result, list(ret.index[1:]), rf_daily, sessions_per_year)
    done, open_pos = cycles(result)
    return RunMetrics(whole, cagr(result.equity, sessions_per_year), max_drawdown(result.equity), win_rate(done),
                      len(done), done, open_pos, sharpe_standard_error(whole.sharpe, whole.n_returns, sessions_per_year),
                      float(rf_daily), sessions_per_year)
