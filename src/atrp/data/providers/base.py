"""Provider interfaces shared by all price sources (PLANNING section 3)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Protocol

import pandas as pd

# Canonical column names. Values are never changed, only the labels.
REQUIRED_COLUMNS = ("open", "high", "low", "close", "volume")


@dataclass(frozen=True)
class DownloadMeta:
    """What was asked for and what came back. Dates are ISO strings (session dates, IST)."""
    symbol: str
    requested_start: str          # inclusive
    requested_end: str            # inclusive
    auto_adjust: bool
    actions: bool
    library_version: str
    retrieved_at: str             # 'YYYY-MM-DDTHH:MM:SS+05:30'
    status: str                   # 'ok' | 'empty' | 'error'
    returned_start: str | None = None
    returned_end: str | None = None
    row_count: int = 0
    source_index_tz: str | None = None   # tz of the served index ('naive' if none)
    error_message: str | None = None


class PriceProvider(Protocol):
    def get_ohlcv(self, symbol: str, start: date, end: date) -> tuple[pd.DataFrame, DownloadMeta]:
        """Daily bars for ``start``..``end`` (both inclusive). Index: session date (``session_date``).
        Columns: open, high, low, close, volume (+ adj_close, dividends, stock_splits if served),
        values exactly as served. Never raises for provider failures: returns status 'error'."""
        ...
