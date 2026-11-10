"""M1c tests: yfinance provider (mocked, no network), Parquet cache, download provenance."""
from __future__ import annotations

import sqlite3
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from atrp.data import db
from atrp.data.cache import (CacheIntegrityError, download_and_record, read_download, safe_name,
                             sha256_file)
from atrp.data.constituents import IST
from atrp.data.providers.yfinance_provider import YFinanceProvider, normalise

NOW = datetime(2026, 11, 10, 22, 40, 5, tzinfo=IST)


def yf_frame(dates=("2026-11-05", "2026-11-06", "2026-11-09"), tz="Asia/Kolkata", **extra) -> pd.DataFrame:
    """A frame shaped like yfinance 1.8.0 Ticker.history(auto_adjust=False, actions=True)."""
    idx = pd.DatetimeIndex(pd.to_datetime(list(dates)))
    if tz:
        idx = idx.tz_localize(tz)
    n = len(idx)
    data = {"Open": np.linspace(100, 102, n), "High": np.linspace(101, 103, n), "Low": np.linspace(99, 101, n),
            "Close": np.linspace(100.5, 102.5, n), "Adj Close": np.linspace(99.5, 101.5, n),
            "Volume": np.arange(1000, 1000 + n), "Dividends": np.zeros(n), "Stock Splits": np.zeros(n)}
    data.update(extra)
    return pd.DataFrame(data, index=idx)


class FakeHistory:
    def __init__(self, result):
        self.result = result
        self.calls: list[tuple[str, dict]] = []

    def __call__(self, symbol, **kwargs):
        self.calls.append((symbol, kwargs))
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def provider(result) -> tuple[YFinanceProvider, FakeHistory]:
    fake = FakeHistory(result)
    return YFinanceProvider(history_fn=fake, library_version=lambda: "yfinance 1.8.0", now=lambda: NOW), fake


@pytest.fixture()
def conn(tmp_path):
    db.init_db(tmp_path / "t.sqlite")
    c = db.connect(tmp_path / "t.sqlite")
    yield c
    c.close()


@pytest.fixture()
def reliance(conn) -> int:
    return db.insert_instrument(conn, yahoo_ticker="RELIANCE.NS", instrument_type="equity",
                                name="Reliance Industries Ltd.", isin="INE002A01018")


def _record(conn, prov, iid, tmp_path, ticker="RELIANCE.NS", start=date(2014, 1, 1), end=date(2026, 11, 9)):
    return download_and_record(conn, prov, instrument_id=iid, yahoo_ticker=ticker, source_id=1,
                               start=start, end=end, project_root=tmp_path,
                               prices_dir=tmp_path / "data" / "raw" / "prices")


# ---------------------------------------------------------------- normalisation

def test_normalise_relabels_without_changing_values():
    raw = yf_frame()
    df, tz = normalise(raw)
    assert list(df.columns) == ["open", "high", "low", "close", "adj_close", "volume", "dividends", "stock_splits"]
    assert tz == "Asia/Kolkata"
    assert df.index.name == "session_date"
    assert list(df.index) == [date(2026, 11, 5), date(2026, 11, 6), date(2026, 11, 9)]
    np.testing.assert_array_equal(df.to_numpy(), raw.to_numpy())


def test_session_date_is_taken_in_ist_not_utc():
    # 2026-11-09 18:45 UTC is 2026-11-10 00:15 IST: the session date must be 10 Nov.
    raw = yf_frame(dates=("2026-11-09 18:45",), tz="UTC")
    df, tz = normalise(raw)
    assert tz == "UTC" and list(df.index) == [date(2026, 11, 10)]


def test_naive_index_is_taken_as_session_dates():
    df, tz = normalise(yf_frame(tz=None))
    assert tz == "naive" and df.index[0] == date(2026, 11, 5)


def test_unknown_column_rejected():
    with pytest.raises(ValueError, match="unexpected columns"):
        normalise(yf_frame(**{"Capital Gains": [0.0, 0.0, 0.0]}))


def test_missing_required_column_rejected():
    with pytest.raises(ValueError, match="missing required"):
        normalise(yf_frame().drop(columns=["Volume"]))


def test_nan_and_duplicate_rows_are_kept_for_validation():
    raw = yf_frame(dates=("2026-11-05", "2026-11-05", "2026-11-09"))
    raw.iloc[2, raw.columns.get_loc("Close")] = np.nan
    df, _ = normalise(raw)
    assert len(df) == 3 and df.index.duplicated().sum() == 1 and df["close"].isna().sum() == 1


# ---------------------------------------------------------------- provider

def test_provider_uses_fixed_options_and_inclusive_end():
    prov, fake = provider(yf_frame())
    prov.get_ohlcv("RELIANCE.NS", date(2014, 1, 1), date(2026, 11, 9))
    symbol, kw = fake.calls[0]
    assert symbol == "RELIANCE.NS"
    assert kw["start"] == "2014-01-01" and kw["end"] == "2026-11-10"  # yfinance end is exclusive
    assert (kw["interval"], kw["auto_adjust"], kw["actions"], kw["repair"], kw["keepna"]) == ("1d", False, True, False, True)
    assert kw["raise_errors"] is True


def test_provider_meta_ok():
    prov, _ = provider(yf_frame())
    df, meta = prov.get_ohlcv("RELIANCE.NS", date(2026, 11, 1), date(2026, 11, 9))
    assert meta.status == "ok" and meta.row_count == 3 == len(df)
    assert (meta.returned_start, meta.returned_end) == ("2026-11-05", "2026-11-09")
    assert (meta.requested_start, meta.requested_end) == ("2026-11-01", "2026-11-09")
    assert meta.retrieved_at == "2026-11-10T22:40:05+05:30"
    assert meta.library_version == "yfinance 1.8.0" and meta.auto_adjust is False and meta.actions is True
    assert meta.source_index_tz == "Asia/Kolkata"


@pytest.mark.parametrize("result", [pd.DataFrame(), None])
def test_provider_empty(result):
    prov, _ = provider(result)
    df, meta = prov.get_ohlcv("X.NS", date(2026, 1, 1), date(2026, 1, 2))
    assert meta.status == "empty" and df.empty and meta.row_count == 0


def test_provider_error_is_returned_not_raised():
    prov, _ = provider(ConnectionError("rate limited"))
    df, meta = prov.get_ohlcv("X.NS", date(2026, 1, 1), date(2026, 1, 2))
    assert meta.status == "error" and df.empty and "ConnectionError: rate limited" in meta.error_message


def test_provider_bad_frame_is_an_error():
    prov, _ = provider(yf_frame(**{"Weird": [1, 2, 3]}))
    _, meta = prov.get_ohlcv("X.NS", date(2026, 1, 1), date(2026, 11, 9))
    assert meta.status == "error" and "unexpected columns" in meta.error_message


def test_provider_rejects_reversed_range():
    prov, _ = provider(yf_frame())
    with pytest.raises(ValueError):
        prov.get_ohlcv("X.NS", date(2026, 2, 1), date(2026, 1, 1))


# ---------------------------------------------------------------- cache + provenance

def test_ok_download_writes_parquet_and_row(conn, reliance, tmp_path):
    prov, _ = provider(yf_frame())
    rec = _record(conn, prov, reliance, tmp_path)
    assert rec.parquet_path == "data/raw/prices/001_RELIANCE.NS/20261110T224005IST.parquet"
    path = tmp_path / rec.parquet_path
    assert sha256_file(path) == rec.content_sha256
    row = conn.execute("SELECT * FROM download WHERE download_id = ?", (rec.download_id,)).fetchone()
    assert (row["status"], row["row_count"], row["auto_adjust"], row["actions"]) == ("ok", 3, 0, 1)
    assert (row["requested_start"], row["requested_end"]) == ("2014-01-01", "2026-11-09")
    assert (row["returned_start"], row["returned_end"]) == ("2026-11-05", "2026-11-09")
    assert row["retrieved_at"] == "2026-11-10T22:40:05+05:30" and row["library_version"] == "yfinance 1.8.0"
    assert db.current_download(conn, reliance)["download_id"] == rec.download_id


def test_parquet_round_trip_is_exact(conn, reliance, tmp_path):
    raw = yf_frame()
    prov, _ = provider(raw)
    rec = _record(conn, prov, reliance, tmp_path)
    row = conn.execute("SELECT * FROM download WHERE download_id = ?", (rec.download_id,)).fetchone()
    back = read_download(row, tmp_path)
    expected, _ = normalise(raw)
    pd.testing.assert_frame_equal(back, expected)


@pytest.mark.parametrize("result,status", [(pd.DataFrame(), "empty"), (OSError("down"), "error")])
def test_failed_downloads_are_recorded_without_file(conn, reliance, tmp_path, result, status):
    prov, _ = provider(result)
    rec = _record(conn, prov, reliance, tmp_path)
    row = conn.execute("SELECT * FROM download WHERE download_id = ?", (rec.download_id,)).fetchone()
    assert row["status"] == status and row["parquet_path"] is None and row["row_count"] == 0
    assert not (tmp_path / "data").exists()
    assert db.current_download(conn, reliance) is None
    with pytest.raises(CacheIntegrityError):
        read_download(row, tmp_path)


def test_cache_never_overwrites(conn, reliance, tmp_path):
    prov, _ = provider(yf_frame())
    first = _record(conn, prov, reliance, tmp_path)
    before = sha256_file(tmp_path / first.parquet_path)
    with pytest.raises(FileExistsError):
        _record(conn, prov, reliance, tmp_path)  # same retrieval second -> same file name
    assert sha256_file(tmp_path / first.parquet_path) == before
    assert conn.execute("SELECT COUNT(*) FROM download").fetchone()[0] == 1


def test_tampered_or_missing_file_detected(conn, reliance, tmp_path):
    prov, _ = provider(yf_frame())
    rec = _record(conn, prov, reliance, tmp_path)
    row = conn.execute("SELECT * FROM download WHERE download_id = ?", (rec.download_id,)).fetchone()
    path = tmp_path / rec.parquet_path
    path.write_bytes(path.read_bytes() + b"x")
    with pytest.raises(CacheIntegrityError, match="SHA-256 mismatch"):
        read_download(row, tmp_path)
    path.unlink()
    with pytest.raises(CacheIntegrityError, match="missing"):
        read_download(row, tmp_path)


def test_resume_helper_finds_only_matching_ok_range(conn, reliance, tmp_path):
    prov, _ = provider(yf_frame())
    rec = _record(conn, prov, reliance, tmp_path)
    hit = db.find_ok_download(conn, instrument_id=reliance, requested_start="2014-01-01", requested_end="2026-11-09")
    assert hit["download_id"] == rec.download_id
    assert db.find_ok_download(conn, instrument_id=reliance, requested_start="2014-01-01",
                               requested_end="2026-11-10") is None


def test_error_row_does_not_count_for_resume(conn, reliance, tmp_path):
    prov, _ = provider(OSError("down"))
    _record(conn, prov, reliance, tmp_path)
    assert db.find_ok_download(conn, instrument_id=reliance, requested_start="2014-01-01",
                               requested_end="2026-11-09") is None


def test_download_rows_are_append_only(conn, reliance, tmp_path):
    prov, _ = provider(yf_frame())
    rec = _record(conn, prov, reliance, tmp_path)
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        conn.execute("UPDATE download SET row_count = 0 WHERE download_id = ?", (rec.download_id,))


def test_index_ticker_path_is_safe(conn, tmp_path):
    iid = db.insert_instrument(conn, yahoo_ticker="^NSEI", instrument_type="index", name="NIFTY 50")
    prov, _ = provider(yf_frame())
    rec = _record(conn, prov, iid, tmp_path, ticker="^NSEI")
    assert rec.parquet_path.startswith("data/raw/prices/001__NSEI/")
    assert safe_name("M&M.NS") == "M_M.NS" and safe_name("BAJAJ-AUTO.NS") == "BAJAJ-AUTO.NS"
