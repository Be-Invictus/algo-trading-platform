"""M5 screener: rank the research universe by the frozen ``signal_consensus`` rule (``config/strategies.yaml``).

DISPLAY ONLY (D51, D52). The screener reads the M2 strategies and indicators and changes nothing: it feeds no
hypothesis test, no backtest, no eligibility decision and no universe selection. It is a research summary of the
platform's own strategies, never investment advice (the configured label is carried with every result).

Rules (approved by the student 2026-11-14; D52 makes them precise):

- **Common as-of session** (``latest_common_session``): D = the earliest requested data-end date across the research
  universe (each stock's current price download; ``requested_end`` is inclusive); ``as_of`` = the latest
  TradingCalendar session on or before D. Every stock is evaluated at that same session. A stock's own latest
  session is never substituted, and no data after ``as_of`` is used.
- **Ranked** only if every required input is valid at ``as_of``: a valid (verified, non-missing) ``signal_close`` at
  ``as_of`` and every strategy ready. Order: ``strategies_long`` (number of strategies whose M2 target is 1 at
  ``as_of``, 0..3) descending; ``ma_trend_strength`` = SMA(fast) / SMA(slow) - 1 at ``as_of`` descending; ticker
  ascending.
- **Strategy ready** (D52, the M2 rule unchanged — ``atrp.strategies.rules._readiness``, D45 M2-D4, D50 P4): at least
  the strategy's ``warmup_valid_closes`` valid closes up to and including ``as_of``. For RSI and Bollinger
  (``flat_until_trigger``) a target of 0 at a ready session is a genuine flat signal, NOT "not ready": the stock is
  ranked with 0 for that strategy.
- **Freshness:** the screener reads cached historical data only (there is no live feed). Every output row carries
  ``as_of_session``, ``data_end`` and ``data_status`` = :data:`DATA_STATUS`; :meth:`ScreenerResult.freshness_note`
  states the same for summaries (D52 correction, 2026-11-14).
- **D41 eligibility** is informational only: ineligible stocks keep their rank and carry ``d41_note`` =
  :data:`D41_INELIGIBLE_NOTE` (wording approved by the student for M9-facing output).
- **Unranked** stocks stay visible after the ranked ones (ticker order) with every applicable reason code
  (:data:`REASON_CODES`). Nothing is imputed, forward-filled, carried over or shifted; their targets and indicators
  are shown as missing.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from atrp.data.calendar import TradingCalendar
from atrp.strategies.base import Strategy
from atrp.strategies.config import StrategiesConfig, build_strategies
from atrp.strategies.indicators import bollinger, sma, wilder_rsi

PRICE_COLUMN = "signal_close"
RANKED, UNRANKED = "ranked", "unranked"

NO_ROW_AT_AS_OF = "no_row_at_as_of"                    # as_of lies outside the stock's calendar-aligned data
NO_VALID_CLOSE_AT_AS_OF = "no_valid_close_at_as_of"    # row exists, close missing or unverified (blanked by M2 loader)
WARMUP_INCOMPLETE = "warmup_incomplete"                # fewer valid closes up to as_of than a strategy's warm-up
REASON_CODES = (NO_ROW_AT_AS_OF, NO_VALID_CLOSE_AT_AS_OF, WARMUP_INCOMPLETE)

DATA_STATUS = "cached historical data, not live"
D41_INELIGIBLE_NOTE = "D41-ineligible — excluded from backtests and inference."


class ScreenerError(ValueError):
    """Inconsistent screener input (never silently repaired)."""


@dataclass(frozen=True)
class CommonAsOf:
    data_end: date                          # D: earliest requested data-end date across the universe
    as_of: date                             # latest calendar session <= D; the one session every stock is evaluated at
    data_end_by_ticker: Mapping[str, date]


def common_as_of(requested_ends: Mapping[str, date], calendar: TradingCalendar) -> CommonAsOf:
    """The ``latest_common_session`` rule. Raises if the universe is empty or no session is <= D."""
    if not requested_ends:
        raise ScreenerError("no requested data-end dates (empty universe)")
    bad = {t: d for t, d in requested_ends.items() if type(d) is not date}
    if bad:
        raise ScreenerError(f"requested data-end values must be datetime.date: {bad}")
    d = min(requested_ends.values())
    sessions = calendar.sessions(calendar.start, d)
    if not sessions:
        raise ScreenerError(f"no trading-calendar session on or before D = {d}")
    return CommonAsOf(d, sessions[-1], dict(requested_ends))


@dataclass(frozen=True)
class StockInput:
    ticker: str
    isin: str
    signals: pd.DataFrame                   # atrp.data.signals.load_signals(...).signals (signal_* only)
    d41_eligible: bool                      # displayed only; never used to drop or rank
    d41_reason: str


@dataclass(frozen=True)
class ScreenerResult:
    as_of: date
    data_end: date
    label: str
    strategies: tuple[str, ...]
    table: pd.DataFrame                     # ranked rows (rank 1..n) then unranked rows (rank missing)

    @property
    def ranked(self) -> pd.DataFrame:
        return self.table[self.table["status"] == RANKED]

    @property
    def unranked(self) -> pd.DataFrame:
        return self.table[self.table["status"] == UNRANKED]

    @property
    def freshness_note(self) -> str:
        return (f"Cached historical data as of session {self.as_of.isoformat()} (data end "
                f"{self.data_end.isoformat()}); not live market data.")


def write_csv(result: ScreenerResult, path: Path | str) -> Path:
    """Write the table to a NEW CSV file (exclusive create; never overwrites). Returns the path."""
    p = Path(path)
    with open(p, "x", encoding="utf-8", newline="") as fh:
        result.table.to_csv(fh, index=False, float_format="%.10g")
    return p


def _ma_strategy(cfg: StrategiesConfig) -> str:
    names = [n for n, p in cfg.strategies.items() if p["kind"] == "moving_average_level"]
    if len(names) != 1:
        raise ScreenerError(f"ma_trend_strength needs exactly one moving_average_level strategy, found {names}")
    return names[0]


def _indicator_columns(cfg: StrategiesConfig) -> dict[str, tuple[str, str]]:
    """Display column -> (strategy, indicator part), named from the frozen parameters."""
    cols: dict[str, tuple[str, str]] = {}
    for name, p in cfg.strategies.items():
        if p["kind"] == "moving_average_level":
            cols[f"sma_{p['fast_window']}"] = (name, "fast")
            cols[f"sma_{p['slow_window']}"] = (name, "slow")
        elif p["kind"] == "rsi_wilder":
            cols[f"wilder_rsi_{p['period']}"] = (name, "rsi")
        elif p["kind"] == "bollinger":
            for part in ("lower", "middle", "upper"):
                cols[f"bb_{p['window']}_{part}"] = (name, part)
    clash = sorted(set(cols) & set(cfg.strategies))
    if clash:
        raise ScreenerError(f"indicator column(s) {clash} clash with strategy names")
    return cols


def _indicators_at_end(close: pd.Series, cfg: StrategiesConfig) -> dict[tuple[str, str], float]:
    """Indicator values at the last session of ``close`` (the as-of session), via the M2 indicator functions."""
    out: dict[tuple[str, str], float] = {}
    for name, p in cfg.strategies.items():
        if p["kind"] == "moving_average_level":
            out[(name, "fast")] = float(sma(close, p["fast_window"]).iloc[-1])
            out[(name, "slow")] = float(sma(close, p["slow_window"]).iloc[-1])
        elif p["kind"] == "rsi_wilder":
            out[(name, "rsi")] = float(wilder_rsi(close, p["period"], flat_value=float(p["flat_window_rsi"]),
                                                  zero_loss_value=float(p["zero_loss_rsi"])).iloc[-1])
        elif p["kind"] == "bollinger":
            b = bollinger(close, p["window"], float(p["num_std"]), ddof=p["std_ddof"]).iloc[-1]
            for part in ("lower", "middle", "upper"):
                out[(name, part)] = float(b[part])
    return out


def _evaluate(stock: StockInput, as_of: date, cfg: StrategiesConfig, strategies: Mapping[str, Strategy],
              ma_name: str, ind_cols: Mapping[str, tuple[str, str]]) -> dict:
    sig = stock.signals
    if not isinstance(sig, pd.DataFrame) or PRICE_COLUMN not in sig.columns:
        raise ScreenerError(f"{stock.ticker}: signals must be a DataFrame with '{PRICE_COLUMN}'")
    upto = sig.loc[[d <= as_of for d in sig.index]]               # nothing after the common as-of session
    close = upto[PRICE_COLUMN]
    valid_n = int(close.notna().sum())
    row: dict = {"ticker": stock.ticker, "isin": stock.isin, "d41_eligible": bool(stock.d41_eligible),
                 "d41_reason": stock.d41_reason, "d41_note": "" if stock.d41_eligible else D41_INELIGIBLE_NOTE,
                 "valid_closes_to_as_of": valid_n}
    reasons: list[str] = []
    if len(upto) == 0 or upto.index[-1] != as_of:
        reasons.append(NO_ROW_AT_AS_OF)
    elif pd.isna(close.iloc[-1]):
        reasons.append(NO_VALID_CLOSE_AT_AS_OF)
    for name, st in strategies.items():
        need = st.params["warmup_valid_closes"]
        if valid_n < need:
            reasons.append(f"{WARMUP_INCOMPLETE}:{name}({valid_n}/{need})")
    if reasons:
        row.update({"status": UNRANKED, "unranked_reason": "; ".join(reasons), "strategies_long": pd.NA,
                    "ma_trend_strength": np.nan, PRICE_COLUMN: np.nan})
        row.update({name: pd.NA for name in strategies})
        row.update({c: np.nan for c in ind_cols})
        return row
    targets = {}
    for name, st in strategies.items():
        pos = st.generate_positions(upto)                          # the unchanged M2 rule on data up to as_of
        targets[name] = int(pos.iloc[-1])
    ind = _indicators_at_end(close, cfg)
    if not all(np.isfinite(v) for v in ind.values()):
        raise ScreenerError(f"{stock.ticker}: an indicator is undefined at a ready as-of session "
                            "(inconsistent with the M2 warm-up)")
    fast, slow = ind[(ma_name, "fast")], ind[(ma_name, "slow")]
    row.update({"status": RANKED, "unranked_reason": "", "strategies_long": sum(targets.values()),
                "ma_trend_strength": fast / slow - 1.0, PRICE_COLUMN: float(close.iloc[-1])})
    row.update(targets)
    row.update({c: ind[k] for c, k in ind_cols.items()})
    return row


def screen(stocks: Iterable[StockInput], as_of: CommonAsOf, cfg: StrategiesConfig) -> ScreenerResult:
    """Evaluate every stock at ``as_of.as_of`` and order the table by the frozen rule (see the module docstring)."""
    sc = cfg.screener
    if sc["rule"] != "signal_consensus" or sc["as_of"] != "latest_common_session" \
            or sc["unranked"] != "listed_last_with_reason":
        raise ScreenerError(f"unsupported screener rule {dict(sc)!r}")
    stocks = list(stocks)
    if not stocks:
        raise ScreenerError("no stocks to screen")
    tickers = [s.ticker for s in stocks]
    if len(set(tickers)) != len(tickers):
        raise ScreenerError("duplicate tickers in the screener input")
    missing_end = sorted(set(tickers) - set(as_of.data_end_by_ticker))
    if missing_end:
        raise ScreenerError(f"no requested data-end date for {missing_end} (D must cover the whole universe)")
    strategies = build_strategies(cfg)
    ma_name = _ma_strategy(cfg)
    ind_cols = _indicator_columns(cfg)
    rows = [_evaluate(s, as_of.as_of, cfg, strategies, ma_name, ind_cols) for s in stocks]
    ranked = sorted((r for r in rows if r["status"] == RANKED),
                    key=lambda r: (-r["strategies_long"], -r["ma_trend_strength"], r["ticker"]))
    unranked = sorted((r for r in rows if r["status"] == UNRANKED), key=lambda r: r["ticker"])
    for i, r in enumerate(ranked, start=1):
        r["rank"] = i
    for r in unranked:
        r["rank"] = pd.NA
    cols = ["rank", "status", "ticker", "isin", "d41_eligible", "d41_reason", "d41_note", "strategies_long",
            *strategies, "ma_trend_strength", PRICE_COLUMN, *ind_cols, "valid_closes_to_as_of", "unranked_reason",
            "as_of_session", "data_end", "data_status"]
    for r in rows:                                                  # identical on every row (one common session)
        r.update({"as_of_session": as_of.as_of.isoformat(), "data_end": as_of.data_end.isoformat(),
                  "data_status": DATA_STATUS})
    table = pd.DataFrame(ranked + unranked, columns=cols)
    for c in ("rank", "strategies_long", *strategies):
        table[c] = table[c].astype("Int64")
    return ScreenerResult(as_of.as_of, as_of.data_end, sc["label"], tuple(strategies), table.reset_index(drop=True))
