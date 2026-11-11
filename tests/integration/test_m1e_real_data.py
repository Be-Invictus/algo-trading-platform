"""M1e integration test on the real local cache (skipped when data/ is absent, e.g. a fresh clone).

Read-only: validates the 51 current downloads in memory and checks the result against the observations
documented in docs/data_sources.md §2.4 and §3 (M1c, D35). If the validation has been recorded in
data/atrp.sqlite, the recorded anomalies must equal a fresh recomputation.
"""
from __future__ import annotations

import importlib.util
from datetime import date

import pytest

from atrp.common.config import PROJECT_ROOT, load_settings
from atrp.data import db
from atrp.data.cache import read_download
from atrp.data.calendar import TradingCalendar, load_reconciliation, xbom_sessions
from atrp.data.validation import explained_dates, load_validation_config, validate_prices

S = load_settings()
pytestmark = pytest.mark.skipif(not S.paths.metadata_db.is_file(), reason="local data/atrp.sqlite not present")

D = date.fromisoformat
NON_SESSION_ROW_DATES = {D("2014-03-22"), D("2014-04-24"), D("2014-10-15"), D("2015-02-28"), D("2026-01-15")}
MARKET_WIDE_GAPS = {D("2019-02-13"), D("2019-03-29"), D("2023-11-12"), D("2024-03-02"), D("2024-05-18")}
# ^NSEI rows with missing values (§2.4): 14 in total = 4 weekend + 10 weekday dates. 5 of them are not
# calendar sessions (UNEXPECTED_SESSION); the other 9 are sessions -> MISSING_VALUE.
NSEI_NAN_ROWS = {D(x) for x in ("2014-03-22", "2015-02-28", "2019-10-27", "2020-11-14", "2014-02-17", "2014-04-24",
                                "2014-10-15", "2015-01-01", "2015-04-15", "2016-01-01", "2016-08-12", "2018-01-01",
                                "2019-01-01", "2026-01-15")}


def _script():
    spec = importlib.util.spec_from_file_location("validate_prices", PROJECT_ROOT / "scripts" / "validate_prices.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def setup():
    conn = db.connect(S.paths.metadata_db)
    try:
        rows = conn.execute(
            "SELECT v.*, i.yahoo_ticker, i.instrument_type FROM v_current_download v JOIN instrument i USING (instrument_id)"
            " WHERE i.instrument_id IN (SELECT instrument_id FROM snapshot_member WHERE snapshot_id = 1)"
            " OR i.yahoo_ticker = '^NSEI'").fetchall()
        frames = {r["yahoo_ticker"]: read_download(r, PROJECT_ROOT) for r in rows}
    finally:
        conn.close()
    end = D(rows[0]["requested_end"])
    base, _ = xbom_sessions(S.study_period.warmup_start, end)
    cal = TradingCalendar(base, load_reconciliation(PROJECT_ROOT / "config" / "calendar_reconciliation.yaml"),
                          start=S.study_period.warmup_start, end=end)
    bounds = _script().level_boundaries(cal)
    thr = load_validation_config(PROJECT_ROOT / "config" / "validation.yaml").jump_threshold
    results = {}
    for r in rows:
        t = r["yahoo_ticker"]
        before = frames[t].copy(deep=True)
        results[t] = validate_prices(frames[t], ticker=t, instrument_type=r["instrument_type"],
                                     bar_interval=r["bar_interval"], calendar=cal, jump_threshold=thr,
                                     explanations=explained_dates(frames[t], bounds.get(t, {})),
                                     market_wide_gaps=MARKET_WIDE_GAPS)
        assert frames[t].equals(before), f"{t}: validation modified the data"
    return rows, frames, results


def _dates(res, code):
    return {f.session_date for f in res.findings if f.code == code}


def test_51_instruments_and_no_structural_errors(setup):
    _, _, results = setup
    assert len(results) == 51
    for t, res in results.items():
        bad = {c for c in res.counts() if c in ("DUPLICATE_SESSION", "INVALID_OHLC", "NONPOSITIVE_PRICE",
                                                "INVALID_VOLUME", "FREQUENCY_MISMATCH", "TICKER_FORMAT",
                                                "TIMEZONE_INCONSISTENT")}
        assert not bad, f"{t}: {bad}"


def test_non_session_rows_are_exactly_the_documented_dates(setup):
    _, _, results = setup
    found = set().union(*(_dates(r, "UNEXPECTED_SESSION") for r in results.values()))
    assert found == NON_SESSION_ROW_DATES


def test_missing_sessions_are_exactly_the_market_wide_gaps(setup):
    _, _, results = setup
    for t, res in results.items():
        expected = {d for d in MARKET_WIDE_GAPS if res.first_row and d >= res.first_row}
        assert _dates(res, "MISSING_EXPECTED_SESSION") == expected, t


def test_nsei_missing_values_split_into_holiday_rows_and_session_values(setup):
    _, frames, results = setup
    nsei = frames["^NSEI"]
    nan_rows = {d for d, v in nsei["close"].items() if v != v}
    assert nan_rows == NSEI_NAN_ROWS                      # the data still has all 14 (nothing filled)
    res = results["^NSEI"]
    assert _dates(res, "MISSING_VALUE") == NSEI_NAN_ROWS - NON_SESSION_ROW_DATES
    assert len(_dates(res, "MISSING_VALUE")) == 9
    assert _dates(res, "UNEXPECTED_SESSION") == NSEI_NAN_ROWS & NON_SESSION_ROW_DATES


def test_stocks_have_no_missing_values_on_sessions(setup):
    _, _, results = setup
    assert all(not _dates(r, "MISSING_VALUE") for t, r in results.items() if t != "^NSEI")


def test_nsei_zero_volume_matches_m1c_count(setup):
    _, frames, results = setup
    # M1c counted 42 zero-volume rows in ^NSEI; 5 are non-session rows (not field-checked), 37 are sessions.
    assert int((frames["^NSEI"]["volume"] == 0).sum()) == 42
    assert len(_dates(results["^NSEI"], "ZERO_VOLUME")) == 37


def test_special_sessions_with_rows(setup):
    _, _, results = setup
    found = set().union(*(_dates(r, "SPECIAL_SESSION") for r in results.values()))
    assert found == {D(x) for x in ("2017-10-19", "2018-11-07", "2019-10-27", "2020-11-14", "2021-11-04",
                                    "2022-10-24", "2024-11-01", "2025-02-01", "2025-10-21")}


def test_recorded_anomalies_equal_recomputation(setup):
    rows, _, results = setup
    version = load_validation_config(PROJECT_ROOT / "config" / "validation.yaml").validator_version
    conn = db.connect(S.paths.metadata_db)
    try:
        recorded = {r["yahoo_ticker"]: db.find_validation_runs(conn, download_id=r["download_id"],
                                                               validator_version=version) for r in rows}
        if not any(recorded.values()):
            pytest.skip("M1e validation not recorded yet")
        for t, runs in recorded.items():
            assert len(runs) == 1, f"{t}: expected exactly one run for {version}"
            assert db.anomaly_counts(conn, runs[0]["run_id"]) == dict(sorted(results[t].counts().items())), t
            assert conn.execute("SELECT COUNT(*) FROM anomaly WHERE run_id = ? AND action <> 'flagged'",
                                (runs[0]["run_id"],)).fetchone()[0] == 0
    finally:
        conn.close()
