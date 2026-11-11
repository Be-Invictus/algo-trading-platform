"""M1e price validation (atrp.data.validation). Synthetic fixtures only; no network; the production
database is never touched (each DB test uses a fresh file under tmp_path)."""
from __future__ import annotations

import sqlite3
from datetime import date, datetime

import numpy as np
import pandas as pd
import pytest

from atrp.data import db
from atrp.data.calendar import Reconciliation, TradingCalendar
from atrp.data.validation import (Finding, ValidationConfig, ValidationError, explained_dates,
                                  load_validation_config, record_validation, validate_prices)

# Calendar: Mon 2024-01-01 .. Fri 2024-01-12; Wed 01-03 is a holiday (xbom_confirmed); Sat 01-06 a special session.
START, END = date(2024, 1, 1), date(2024, 1, 12)
BASE = [date(2024, 1, d) for d in (1, 2, 4, 5, 8, 9, 10, 11, 12)]
RECON = [
    Reconciliation(date(2024, 1, 3), "closed", "0/2", "xbom_confirmed", "NSE circular X", evidence_grade="nse_primary"),
    Reconciliation(date(2024, 1, 6), "closed", "2/2", "special_session", "NSE circular Y", evidence_grade="nse_primary",
                   note="Special live session"),
]
CAL = TradingCalendar(BASE, RECON, start=START, end=END)
SESSIONS = CAL.sessions(START, END)        # 10 sessions incl. the special Saturday


def frame(dates, close=100.0, volume=1000, over=None):
    """Clean OHLC frame on the given dates; ``over`` = {(date, column): value}."""
    n = len(dates)
    df = pd.DataFrame({"open": [close] * n, "high": [close * 1.01] * n, "low": [close * 0.99] * n,
                       "close": [close] * n, "adj_close": [close] * n, "volume": [volume] * n,
                       "dividends": [0.0] * n, "stock_splits": [0.0] * n},
                      index=pd.Index(list(dates), dtype=object, name="session_date"))
    for (d, c), v in (over or {}).items():
        df.loc[d, c] = v
    return df


def run(df, ticker="TEST.NS", kind="equity", **kw):
    kw.setdefault("jump_threshold", 0.20)
    return validate_prices(df, ticker=ticker, instrument_type=kind, bar_interval=kw.pop("bar_interval", "1d"),
                           calendar=CAL, **kw)


def codes(res):
    return sorted(f.code for f in res.findings)


def only(res, code):
    return [f for f in res.findings if f.code == code]


# ---------------------------------------------------------------- clean data

def test_clean_frame_has_only_the_special_session_info():
    res = run(frame(SESSIONS))
    assert codes(res) == ["SPECIAL_SESSION"]
    assert only(res, "SPECIAL_SESSION")[0].session_date == date(2024, 1, 6)
    assert res.n_rows == 10 and res.n_expected_sessions == 10
    assert res.first_row == START and res.last_row == END


def test_input_frame_is_never_modified():
    df = frame(SESSIONS, over={(date(2024, 1, 2), "close"): np.nan})
    before = df.copy(deep=True)
    run(df)
    pd.testing.assert_frame_equal(df, before)


# ---------------------------------------------------------------- holiday vs missing session vs missing value

def test_row_on_confirmed_holiday_is_unexpected_session_not_missing_value():
    dates = sorted(SESSIONS + [date(2024, 1, 3)])
    df = frame(dates, over={(date(2024, 1, 3), c): np.nan for c in ("open", "high", "low", "close", "adj_close")})
    res = run(df)
    u = only(res, "UNEXPECTED_SESSION")
    assert len(u) == 1 and u[0].session_date == date(2024, 1, 3)
    assert "xbom_confirmed" in u[0].detail and "all OHLC NaN" in u[0].detail
    assert not only(res, "MISSING_VALUE")          # field checks are not run on non-session rows


def test_placeholder_row_is_described():
    dates = sorted(SESSIONS + [date(2024, 1, 3)])
    df = frame(dates, over={(date(2024, 1, 3), "volume"): 0, (date(2024, 1, 3), "high"): 100.0,
                         (date(2024, 1, 3), "low"): 100.0})
    u = only(run(df), "UNEXPECTED_SESSION")[0]
    assert "placeholder" in u.detail
    assert not only(run(df), "ZERO_VOLUME")


def test_weekend_row_reason():
    dates = sorted(SESSIONS + [date(2024, 1, 7)])      # Sunday
    u = only(run(frame(dates)), "UNEXPECTED_SESSION")[0]
    assert u.session_date == date(2024, 1, 7) and "weekend (Sun)" in u.detail


def test_unresolved_open_item_reason():
    rec = RECON + [Reconciliation(date(2024, 1, 13), "closed", "1/2", "unresolved", "")]
    cal = TradingCalendar(BASE, rec, start=START, end=date(2024, 1, 13))
    df = frame(sorted(SESSIONS + [date(2024, 1, 13)]))
    res = validate_prices(df, ticker="TEST.NS", instrument_type="equity", bar_interval="1d", calendar=cal,
                          jump_threshold=0.2)
    assert "calendar open item" in only(res, "UNEXPECTED_SESSION")[0].detail


def test_row_outside_calendar_range_is_unexpected():
    df = frame(SESSIONS + [date(2024, 1, 15)])
    u = only(run(df), "UNEXPECTED_SESSION")
    assert [f.session_date for f in u] == [date(2024, 1, 15)] and "outside the calendar range" in u[0].detail


def test_missing_session_is_flagged_once_and_notes_market_wide_gap():
    gap = date(2024, 1, 9)
    df = frame([d for d in SESSIONS if d != gap])
    res = run(df, market_wide_gaps=[gap])
    m = only(res, "MISSING_EXPECTED_SESSION")
    assert [f.session_date for f in m] == [gap]
    assert "no stock has a row" in m[0].detail
    assert not only(res, "MISSING_VALUE")


def test_missing_special_session_is_noted():
    df = frame([d for d in SESSIONS if d != date(2024, 1, 6)])
    m = only(run(df), "MISSING_EXPECTED_SESSION")
    assert [f.session_date for f in m] == [date(2024, 1, 6)] and "special session" in m[0].detail


def test_late_listing_sessions_before_first_row_are_not_missing():
    df = frame(SESSIONS[4:])
    res = run(df)
    assert not only(res, "MISSING_EXPECTED_SESSION")
    assert res.first_row == SESSIONS[4] and res.n_expected_sessions == 6


def test_missing_value_on_session_flagged_per_field_and_not_filled():
    d = date(2024, 1, 4)
    df = frame(SESSIONS, over={(d, "close"): np.nan, (d, "adj_close"): np.nan})
    res = run(df)
    mv = only(res, "MISSING_VALUE")
    assert sorted((f.session_date, f.field) for f in mv) == [(d, "adj_close"), (d, "close")]
    assert all(f.observed_value == "nan" for f in mv)
    assert not only(res, "MISSING_EXPECTED_SESSION") and not only(res, "UNEXPECTED_SESSION")


def test_special_session_with_missing_values_gets_both():
    d = date(2024, 1, 6)
    df = frame(SESSIONS, over={(d, c): np.nan for c in ("open", "high", "low", "close", "adj_close")})
    res = run(df)
    assert [f.session_date for f in only(res, "SPECIAL_SESSION")] == [d]
    assert len(only(res, "MISSING_VALUE")) == 5


# ---------------------------------------------------------------- field checks

def test_nonpositive_price():
    d = date(2024, 1, 5)
    res = run(frame(SESSIONS, over={(d, "low"): 0.0}))
    assert [(f.session_date, f.field) for f in only(res, "NONPOSITIVE_PRICE")] == [(d, "low")]


@pytest.mark.parametrize("col,val", [("low", 100.5), ("high", 99.5)])
def test_invalid_ohlc(col, val):
    d = date(2024, 1, 5)
    res = run(frame(SESSIONS, over={(d, col): val}))
    f = only(res, "INVALID_OHLC")
    assert len(f) == 1 and f[0].session_date == d and "largest violation" in f[0].detail


def test_ohlc_equal_values_are_valid():
    d = date(2024, 1, 5)
    res = run(frame(SESSIONS, over={(d, "high"): 100.0, (d, "low"): 100.0}))
    assert not only(res, "INVALID_OHLC")


def test_volume_checks():
    df = frame(SESSIONS).astype({"volume": float})
    df.loc[date(2024, 1, 2), "volume"] = 0.0
    df.loc[date(2024, 1, 4), "volume"] = -5.0
    df.loc[date(2024, 1, 5), "volume"] = 10.5
    df.loc[date(2024, 1, 8), "volume"] = np.nan
    res = run(df)
    assert [f.session_date for f in only(res, "ZERO_VOLUME")] == [date(2024, 1, 2)]
    assert [f.session_date for f in only(res, "INVALID_VOLUME")] == [date(2024, 1, 4), date(2024, 1, 5)]
    assert [(f.session_date, f.field) for f in only(res, "MISSING_VALUE")] == [(date(2024, 1, 8), "volume")]


def test_index_zero_volume_detail():
    df = frame(SESSIONS, over={(date(2024, 1, 2), "volume"): 0})
    z = only(run(df, ticker="^NSEI", kind="index"), "ZERO_VOLUME")
    assert len(z) == 1 and "index volume" in z[0].detail


# ---------------------------------------------------------------- structure checks

def test_duplicate_session_flagged_and_first_row_kept():
    dates = SESSIONS + [date(2024, 1, 4)]
    df = frame(dates)
    res = run(df)
    assert [f.session_date for f in only(res, "DUPLICATE_SESSION")] == [date(2024, 1, 4)]
    assert not only(res, "MISSING_EXPECTED_SESSION")


def test_timezone_inconsistent_for_timestamp_index():
    df = frame(SESSIONS)
    df.index = pd.Index([datetime(2024, 1, 1, 9, 15)] + list(df.index[1:]), dtype=object)
    res = run(df)
    tz = only(res, "TIMEZONE_INCONSISTENT")
    assert len(tz) == 1 and tz[0].observed_value.startswith("2024-01-01 09:15")
    assert res.first_row == date(2024, 1, 2)      # the malformed row is not treated as a session row


@pytest.mark.parametrize("ticker,kind,bad", [("RELIANCE.NS", "equity", False), ("M&M.NS", "equity", False),
                                             ("BAJAJ-AUTO.NS", "equity", False), ("^NSEI", "index", False),
                                             ("RELIANCE", "equity", True), ("reliance.ns", "equity", True),
                                             ("NSEI", "index", True)])
def test_ticker_format(ticker, kind, bad):
    assert bool(only(run(frame(SESSIONS), ticker=ticker, kind=kind), "TICKER_FORMAT")) == bad


def test_frequency_mismatch():
    assert only(run(frame(SESSIONS), bar_interval="1wk"), "FREQUENCY_MISMATCH")


def test_missing_columns_is_an_input_error():
    with pytest.raises(ValidationError):
        run(frame(SESSIONS).drop(columns=["adj_close"]))


# ---------------------------------------------------------------- jumps

def test_unexplained_jump_flagged_and_explained_jump_reported():
    d1, d2 = date(2024, 1, 5), date(2024, 1, 10)
    df = frame(SESSIONS)
    df.loc[[x for x in SESSIONS if x >= d1], ["open", "high", "low", "close", "adj_close"]] *= 1.25
    df.loc[[x for x in SESSIONS if x >= d2], ["open", "high", "low", "close", "adj_close"]] *= 0.5
    res = run(df, explanations={d2: "split"})
    j = only(res, "LARGE_UNEXPLAINED_JUMP")
    assert [f.session_date for f in j] == [d1] and float(j[0].observed_value) == pytest.approx(0.25)
    assert [(e.session_date, e.explanation) for e in res.explained_jumps] == [(d2, "split")]


def test_jump_at_threshold_is_not_flagged():
    d = date(2024, 1, 5)
    df = frame(SESSIONS)
    df.loc[[x for x in SESSIONS if x >= d], ["open", "high", "low", "close", "adj_close"]] *= 1.1
    assert not only(run(df, jump_threshold=0.10 + 1e-9), "LARGE_UNEXPLAINED_JUMP")


def test_jump_measured_across_nan_close_without_filling():
    d_nan, d_jump = date(2024, 1, 4), date(2024, 1, 5)
    df = frame(SESSIONS, over={(d_nan, "close"): np.nan})
    df.loc[[x for x in SESSIONS if x >= d_jump], ["open", "high", "low", "close", "adj_close"]] *= 1.3
    j = only(run(df), "LARGE_UNEXPLAINED_JUMP")
    assert [f.session_date for f in j] == [d_jump]
    assert "2024-01-02" in j[0].detail and "1 session(s) without a valid close" in j[0].detail


def test_non_session_rows_do_not_enter_jump_check():
    dates = sorted(SESSIONS + [date(2024, 1, 3)])
    df = frame(dates, over={(date(2024, 1, 3), "close"): 300.0, (date(2024, 1, 3), "high"): 300.0})
    assert not only(run(df), "LARGE_UNEXPLAINED_JUMP")


def test_explained_dates_from_splits_and_boundaries():
    df = frame(SESSIONS, over={(date(2024, 1, 8), "stock_splits"): 2.0})
    out = explained_dates(df, {date(2024, 1, 8): "D43 boundary", date(2024, 1, 10): "D42 demerger"})
    assert set(out) == {date(2024, 1, 8), date(2024, 1, 10)}
    assert "ratio 2" in out[date(2024, 1, 8)] and "D43 boundary" in out[date(2024, 1, 8)]


# ---------------------------------------------------------------- config

def test_config_loader(tmp_path):
    p = tmp_path / "v.yaml"
    p.write_text("jump_threshold: 0.2\n", encoding="utf-8")
    cfg = load_validation_config(p)
    assert cfg.jump_threshold == 0.2 and "jump_threshold=0.2" in cfg.validator_version


@pytest.mark.parametrize("text", ["jump_threshold: 0\n", "jump_threshold: 1.5\n", "jump_threshold: true\n",
                                  "jump_threshold: 0.2\nextra: 1\n", "{}\n"])
def test_config_loader_rejects(tmp_path, text):
    p = tmp_path / "v.yaml"
    p.write_text(text, encoding="utf-8")
    with pytest.raises(ValidationError):
        load_validation_config(p)


def test_committed_config_matches_planning():
    from atrp.common.config import PROJECT_ROOT
    assert load_validation_config(PROJECT_ROOT / "config" / "validation.yaml") == ValidationConfig(0.20)


# ---------------------------------------------------------------- recording

@pytest.fixture
def conn(tmp_path):
    p = tmp_path / "t.sqlite"
    db.init_db(p)
    c = db.connect(p)
    src = db.find_data_source(c, "Yahoo Finance via yfinance")["source_id"]
    cal = db.insert_data_source(c, name="test calendar", kind="calendar", url=None, terms_note=None)
    iid = db.insert_instrument(c, yahoo_ticker="TEST.NS", instrument_type="equity", name="Test", isin=None)
    dl = db.insert_download(c, instrument_id=iid, source_id=src, bar_interval="1d", requested_start="2024-01-01",
                            requested_end="2024-01-12", auto_adjust=False, actions=True, library_version="t",
                            retrieved_at="2024-01-13T10:00:00+05:30", status="ok", row_count=10,
                            returned_start="2024-01-01", returned_end="2024-01-12",
                            parquet_path="data/x.parquet", content_sha256="0" * 64)
    yield c, dl, cal
    c.close()


RUN_AT = "2024-01-13T10:05:00+05:30"


def test_record_writes_run_and_all_findings(conn):
    c, dl, cal = conn
    d = date(2024, 1, 4)
    res = run(frame(SESSIONS, over={(d, "close"): np.nan}))
    rid = record_validation(c, download_id=dl, calendar_source_id=cal, run_at=RUN_AT, validator_version="v",
                            findings=res.findings)
    assert db.anomaly_counts(c, rid) == {"MISSING_VALUE": 1, "SPECIAL_SESSION": 1}
    row = c.execute("SELECT * FROM anomaly WHERE code = 'MISSING_VALUE'").fetchone()
    assert (row["session_date"], row["field"], row["action"]) == ("2024-01-04", "close", "flagged")
    assert [r["run_id"] for r in db.find_validation_runs(c, download_id=dl, validator_version="v")] == [rid]
    assert db.find_validation_runs(c, download_id=dl, validator_version="other") == []


def test_record_is_atomic(conn):
    c, dl, cal = conn
    bad = [Finding("MISSING_VALUE", date(2024, 1, 4), "close", "nan"), Finding("NOT_A_CODE")]
    with pytest.raises(sqlite3.IntegrityError):
        record_validation(c, download_id=dl, calendar_source_id=cal, run_at=RUN_AT, validator_version="v",
                          findings=bad)
    assert c.execute("SELECT COUNT(*) FROM validation_run").fetchone()[0] == 0
    assert c.execute("SELECT COUNT(*) FROM anomaly").fetchone()[0] == 0


def test_recorded_anomalies_are_append_only(conn):
    c, dl, cal = conn
    rid = record_validation(c, download_id=dl, calendar_source_id=cal, run_at=RUN_AT, validator_version="v",
                            findings=[Finding("ZERO_VOLUME", date(2024, 1, 2), "volume", "0")])
    with pytest.raises(sqlite3.IntegrityError):
        c.execute("UPDATE anomaly SET action = 'excluded' WHERE run_id = ?", (rid,))
    with pytest.raises(sqlite3.IntegrityError):
        c.execute("DELETE FROM anomaly WHERE run_id = ?", (rid,))
