"""M2-A10: real-signal CONTRACT check on three real stocks (local processed data only; no download, no network).

Contract only: loader output and strategy positions are checked for shape, type, masking, readiness and holding.
No returns, equity, metrics or rankings are computed (M2-A10). Skipped, with the reason, if the local data is absent.
Stocks: ADANIPORTS.NS (fully verified), RELIANCE.NS (about half unverified), BAJFINANCE.NS (approved k = 10 correction
and D43 exclusion windows).
"""
from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
import pytest

from atrp.common.config import PROJECT_ROOT
from atrp.data.calendar import TradingCalendar, load_reconciliation, xbom_sessions
from atrp.data.signals import SIGNAL_COLUMNS, SignalDataError, execution_manifest, load_signals
from atrp.strategies import validate_positions, validate_signals
from atrp.strategies.config import build_strategies, load_strategies_config

TICKERS = ("ADANIPORTS.NS", "RELIANCE.NS", "BAJFINANCE.NS")
WARMUP = {"ma_50_200": 200, "rsi_14": 15, "bollinger_20_2": 20}


@pytest.fixture(scope="module")
def calendar():
    start, end = date(2014, 1, 1), date(2026, 11, 9)
    base, _ = xbom_sessions(start, end)
    return TradingCalendar(base, load_reconciliation(PROJECT_ROOT / "config" / "calendar_reconciliation.yaml"),
                           start=start, end=end)


@pytest.fixture(scope="module")
def loads(calendar):
    try:
        execution_manifest()
        return {t: load_signals(t, calendar) for t in TICKERS}
    except SignalDataError as exc:
        pytest.skip(f"real processed data unavailable: {exc}")


@pytest.mark.parametrize("ticker", TICKERS)
def test_loader_output_on_real_data(loads, calendar, ticker):
    r = loads[ticker]
    s = r.signals
    raw = pd.read_parquet(PROJECT_ROOT / r.file)
    assert list(s.columns) == list(SIGNAL_COLUMNS)
    validate_signals(s)
    assert list(s.index) == calendar.sessions(raw.index[0], raw.index[-1])         # calendar sessions only
    kept = [d for d in raw.index if d in set(s.index)]
    ver = raw.loc[kept, "verified"].to_numpy()
    sig = s.loc[kept, list(SIGNAL_COLUMNS)].to_numpy()
    src = raw.loc[kept, list(SIGNAL_COLUMNS)].to_numpy()
    assert np.array_equal(sig[ver], src[ver], equal_nan=True)                      # verified rows untouched
    assert np.isnan(sig[~ver]).all()                                               # unverified rows blanked
    assert r.unverified_rows_blanked == int((~raw["verified"]).sum())             # all SOURCE rows
    # session accounting, recomputed here from the raw file
    sess = set(s.index)
    on = np.array([d in sess for d in raw.index])
    v, nc = raw["verified"].to_numpy(), raw["signal_close"].isna().to_numpy()
    assert r.unverified_sessions == int((on & ~v).sum())
    assert r.verified_sessions_without_valid_close == int((on & v & nc).sum())
    assert r.unverified_rows_blanked - r.unverified_sessions == int((~on & ~v).sum())   # unverified non-session rows
    assert r.sessions_without_bar == len(sess - set(raw.index))
    valid = int(s["signal_close"].notna().sum())
    assert len(s) == valid + r.unverified_sessions + r.verified_sessions_without_valid_close + r.sessions_without_bar


@pytest.mark.parametrize("ticker", TICKERS)
def test_strategy_contract_on_real_data(loads, ticker):
    s = loads[ticker].signals
    close = s["signal_close"].to_numpy()
    valid_pos = np.flatnonzero(~np.isnan(close))
    for name, st in build_strategies(load_strategies_config()).items():
        pos = st.generate_positions(s)
        assert validate_positions(pos, s.index) is pos and pos.dtype == np.int64
        p = pos.to_numpy()
        k = WARMUP[name]
        if len(valid_pos) >= k:
            assert (p[: valid_pos[k - 1]] == 0).all(), f"{ticker}/{name}: long before readiness"
        else:
            assert (p == 0).all()
        held = np.isnan(close)
        prev = np.concatenate([[0], p[:-1]])
        assert (p[held] == prev[held]).all(), f"{ticker}/{name}: target changed on a session without a close"
