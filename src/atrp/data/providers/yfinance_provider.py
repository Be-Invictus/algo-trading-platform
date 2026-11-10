"""Yahoo Finance daily prices via yfinance (D4, M1c).

Fixed request options (recorded in provenance or documented in docs/data_sources.md):
- ``auto_adjust=False``: keep raw ``Close`` plus ``Adj Close``. In yfinance 1.8.0, Close is
  split-adjusted and Adj Close is additionally dividend-adjusted; see the M1c investigation.
- ``actions=True``: dividends and stock splits are returned as columns.
- ``repair=False``: yfinance's price "repair" heuristics are off, so nothing is silently changed.
- ``keepna=True``: rows with missing values are kept so validation can flag them (never filled).
- ``end`` is exclusive in yfinance; this provider takes an inclusive end and adds one day.

Values are never modified: only column labels are normalised and the index becomes the IST
session date. Duplicates, NaNs and odd rows are left for validation (M1e).
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timedelta

import pandas as pd

from atrp.data.constituents import IST, ist_now
from atrp.data.providers.base import REQUIRED_COLUMNS, DownloadMeta

COLUMN_MAP = {
    "Open": "open", "High": "high", "Low": "low", "Close": "close", "Adj Close": "adj_close",
    "Volume": "volume", "Dividends": "dividends", "Stock Splits": "stock_splits",
}
AUTO_ADJUST = False
ACTIONS = True

HistoryFn = Callable[..., pd.DataFrame]


def _default_history(symbol: str, **kwargs) -> pd.DataFrame:
    import yfinance as yf
    return yf.Ticker(symbol).history(**kwargs)


def _library_version() -> str:
    import yfinance as yf
    return f"yfinance {yf.__version__}"


def normalise(raw: pd.DataFrame) -> tuple[pd.DataFrame, str]:
    """Relabel columns and convert the index to IST session dates. Values are untouched.

    Returns:
        (frame, source_index_tz). Raises ValueError for unknown or missing columns.
    """
    unknown = sorted(set(raw.columns) - set(COLUMN_MAP))
    if unknown:
        raise ValueError(f"unexpected columns from provider: {unknown}")
    df = raw.rename(columns=COLUMN_MAP)
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"missing required columns: {missing}")
    idx = pd.DatetimeIndex(raw.index)
    if idx.tz is None:
        tz_label = "naive"
        sessions = idx
    else:
        tz_label = str(idx.tz)
        sessions = idx.tz_convert(IST)
    df.index = pd.Index([ts.date() for ts in sessions], name="session_date")
    df.columns.name = None
    return df, tz_label


class YFinanceProvider:
    """``PriceProvider`` backed by yfinance. ``history_fn`` and ``now`` are injectable for tests."""

    def __init__(self, history_fn: HistoryFn = _default_history,
                 library_version: Callable[[], str] = _library_version,
                 now: Callable[[], datetime] = ist_now, timeout: float = 30.0):
        self._history = history_fn
        self._library_version = library_version
        self._now = now
        self._timeout = timeout

    def get_ohlcv(self, symbol: str, start: date, end: date) -> tuple[pd.DataFrame, DownloadMeta]:
        if end < start:
            raise ValueError(f"end {end} is before start {start}")
        base = dict(symbol=symbol, requested_start=start.isoformat(), requested_end=end.isoformat(),
                    auto_adjust=AUTO_ADJUST, actions=ACTIONS, library_version=self._library_version())
        try:
            raw = self._history(symbol, start=start.isoformat(), end=(end + timedelta(days=1)).isoformat(),
                                interval="1d", auto_adjust=AUTO_ADJUST, actions=ACTIONS, repair=False,
                                keepna=True, rounding=False, timeout=self._timeout, raise_errors=True)
            retrieved_at = self._now().isoformat(timespec="seconds")
            if raw is None or raw.empty:
                return pd.DataFrame(), DownloadMeta(**base, retrieved_at=retrieved_at, status="empty")
            df, tz_label = normalise(raw)
        except Exception as exc:  # noqa: BLE001 — provider failures are recorded, not raised
            return pd.DataFrame(), DownloadMeta(
                **base, retrieved_at=self._now().isoformat(timespec="seconds"), status="error",
                error_message=f"{type(exc).__name__}: {exc}"[:1000])
        return df, DownloadMeta(
            **base, retrieved_at=retrieved_at, status="ok",
            returned_start=min(df.index).isoformat(), returned_end=max(df.index).isoformat(),
            row_count=len(df), source_index_tz=tz_label)
