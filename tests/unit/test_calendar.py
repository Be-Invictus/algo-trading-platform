"""D35 tests: XBOM reference calendar, NSE reconciliation, consensus cross-check (no network).

Known dates come from NSE circulars read on 2026-11-10 (cited in config/calendar_reconciliation.yaml):
NSE/CMTR/39612 (2019 holidays), NSE/CMTR/36475 (2018), NSE/CMTR/54757 (2023), muhurat/special-session
circulars, and NCL/CMPT/72278 (2026-01-15 holiday).
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from atrp.data.calendar import (CalendarError, TradingCalendar, data_consensus, disagreements,
                                load_reconciliation, xbom_sessions, xbom_source_name)

ROOT = Path(__file__).resolve().parents[2]
RECON = ROOT / "config" / "calendar_reconciliation.yaml"
START, END = date(2014, 1, 1), date(2026, 11, 9)


@pytest.fixture(scope="module")
def xbom():
    sessions, version = xbom_sessions(START, END)
    return set(sessions), version, sessions


@pytest.fixture(scope="module")
def cal(xbom):
    return TradingCalendar(xbom[2], load_reconciliation(RECON), start=START, end=END)


# ---------------------------------------------------------------- library compatibility (smoke)

def test_xbom_loads_on_installed_pandas_and_is_pinned_version(xbom):
    sessions, version, ordered = xbom
    assert version == "4.13.2"
    assert ordered == sorted(ordered) and len(ordered) == len(sessions) == 3161
    assert xbom_source_name(version) == "exchange_calendars 4.13.2 XBOM (BSE) calendar"


@pytest.mark.parametrize("d", ["2015-01-03", "2015-01-04", "2019-10-26", "2026-11-08"])
def test_ordinary_weekends_closed(xbom, cal, d):
    d = date.fromisoformat(d)
    if d <= END:
        assert d not in xbom[0] and not cal.is_session(d)


@pytest.mark.parametrize("d", [
    "2019-03-04", "2019-08-15", "2019-10-02", "2019-10-28", "2019-12-25",   # NSE/CMTR/39612
    "2018-01-26", "2018-11-08", "2018-12-25",                               # NSE/CMTR/36475
    "2023-01-26", "2023-11-14", "2023-12-25",                               # NSE/CMTR/54757
])
def test_regular_nse_holidays_closed(xbom, cal, d):
    d = date.fromisoformat(d)
    assert d not in xbom[0] and not cal.is_session(d)


@pytest.mark.parametrize("d", ["2019-02-13", "2019-03-29", "2014-01-01", "2026-11-09"])
def test_regular_sessions_open(cal, d):
    assert cal.is_session(date.fromisoformat(d)) and not cal.is_special_session(date.fromisoformat(d))


MUHURAT = ["2017-10-19", "2018-11-07", "2019-10-27", "2020-11-14", "2021-11-04", "2022-10-24",
           "2023-11-12", "2024-11-01", "2025-10-21"]
OTHER_SPECIAL = ["2025-02-01", "2024-03-02", "2024-05-18"]


@pytest.mark.parametrize("d", MUHURAT + OTHER_SPECIAL)
def test_xbom_lacks_special_sessions_but_calendar_has_them_with_evidence(xbom, cal, d):
    d = date.fromisoformat(d)
    assert d not in xbom[0]                         # documented library limitation
    assert cal.is_session(d) and cal.is_special_session(d)
    r = cal.reconciliation[d]
    assert r.resolution == "special_session" and r.evidence_grade == "nse_primary" and r.evidence


@pytest.mark.parametrize("d", ["2026-01-15", "2014-04-24"])
def test_confirmed_closures_stay_closed(cal, d):
    d = date.fromisoformat(d)
    assert not cal.is_session(d) and cal.reconciliation[d].resolution == "xbom_confirmed"


def test_open_items_keep_xbom_and_are_reported(xbom, cal):
    assert [str(d) for d in cal.open_items] == ["2014-10-15", "2014-10-23", "2015-02-28", "2015-11-11",
                                                "2016-10-30", "2020-02-01"]
    for d in cal.open_items:
        assert cal.is_session(d) == (d in xbom[0])  # unchanged


def test_calendar_size_is_xbom_plus_evidenced_specials(cal):
    assert len(cal.special_sessions) == 12
    assert len(cal.sessions(START, END)) == 3161 + 12


def test_next_session_skips_holiday_and_includes_special(cal):
    assert cal.next_session(date(2026, 1, 14)) == date(2026, 1, 16)      # 15 Jan holiday
    assert cal.next_session(date(2024, 10, 31)) == date(2024, 11, 1)     # Muhurat Friday
    assert cal.next_session(date(2024, 3, 1)) == date(2024, 3, 2)        # special Saturday
    assert cal.next_session(date(2024, 3, 2)) == date(2024, 3, 4)


def test_range_is_enforced(cal):
    with pytest.raises(CalendarError):
        cal.is_session(date(2013, 12, 31))
    with pytest.raises(CalendarError):
        cal.next_session(END)


# ---------------------------------------------------------------- reconciliation rules (no silent overrides)

def _write(tmp_path, entries, calendar="XBOM"):
    p = tmp_path / "r.yaml"
    p.write_text(yaml.safe_dump({"calendar": calendar, "entries": entries}), encoding="utf-8")
    return p


def _entry(**kw):
    e = dict(date="2024-03-02", xbom="closed", data_consensus="none", resolution="special_session",
             origin="nse_check", evidence_grade="nse_primary", evidence="NSE/MSD/60677")
    e.update(kw)
    return e


def test_committed_file_is_valid():
    rec = load_reconciliation(RECON)
    assert len(rec) == 22 and len({r.date for r in rec}) == 22


@pytest.mark.parametrize("bad,msg", [
    (dict(evidence=""), "needs evidence"),
    (dict(evidence_grade="none"), "needs evidence"),
    (dict(evidence_grade="secondary"), "NSE primary"),
    (dict(evidence_grade="data_pattern"), "NSE primary"),
    (dict(xbom="session"), "only applies to dates XBOM marks closed"),
    (dict(resolution="holiday"), "only applies to dates XBOM marks as a session"),
    (dict(resolution="guess"), "resolution must be one of"),
    (dict(origin="memory"), "origin must be one of"),
    (dict(evidence_grade="blog"), "evidence_grade must be one of"),
    (dict(xbom="open"), "xbom must be"),
])
def test_invalid_entries_rejected(tmp_path, bad, msg):
    with pytest.raises(CalendarError, match=msg):
        load_reconciliation(_write(tmp_path, [_entry(**bad)]))


def test_xbom_confirmed_needs_some_evidence_but_not_primary(tmp_path):
    ok = _entry(resolution="xbom_confirmed", evidence_grade="secondary", evidence="press")
    assert load_reconciliation(_write(tmp_path, [ok]))[0].resolution == "xbom_confirmed"
    with pytest.raises(CalendarError, match="needs evidence"):
        load_reconciliation(_write(tmp_path, [_entry(resolution="xbom_confirmed", evidence="")]))


def test_unresolved_needs_no_evidence(tmp_path):
    r = load_reconciliation(_write(tmp_path, [_entry(resolution="unresolved", evidence="", evidence_grade="none")]))
    assert r[0].resolution == "unresolved"


def test_duplicate_dates_and_wrong_calendar_rejected(tmp_path):
    with pytest.raises(CalendarError, match="duplicate"):
        load_reconciliation(_write(tmp_path, [_entry(), _entry()]))
    with pytest.raises(CalendarError, match="calendar must be"):
        load_reconciliation(_write(tmp_path, [_entry()], calendar="XNSE"))


def test_entry_must_match_actual_xbom_status(tmp_path):
    base = [date(2024, 3, 1), date(2024, 3, 4)]
    wrong = load_reconciliation(_write(tmp_path, [_entry(date="2024-03-04", xbom="closed")]))
    with pytest.raises(CalendarError, match="XBOM has a session"):
        TradingCalendar(base, wrong, start=date(2024, 3, 1), end=date(2024, 3, 4))


def test_holiday_resolution_removes_a_session(tmp_path):
    base = [date(2024, 3, 1), date(2024, 3, 4)]
    rec = load_reconciliation(_write(tmp_path, [_entry(date="2024-03-04", xbom="session", resolution="holiday")]))
    c = TradingCalendar(base, rec, start=date(2024, 3, 1), end=date(2024, 3, 5))
    assert c.sessions(date(2024, 3, 1), date(2024, 3, 5)) == [date(2024, 3, 1)]


# ---------------------------------------------------------------- consensus cross-check

def _frame(dates, closes=None):
    idx = pd.Index([date.fromisoformat(d) for d in dates], name="session_date")
    c = closes if closes is not None else [100.0] * len(dates)
    return pd.DataFrame({"close": c}, index=idx)


def test_consensus_counts_only_listed_stocks_and_valid_closes():
    frames = {
        "A": _frame(["2024-03-01", "2024-03-02", "2024-03-04"]),
        "B": _frame(["2024-03-01", "2024-03-02", "2024-03-04"], [1.0, np.nan, 1.0]),
        "C": _frame(["2024-03-04"]),                                   # listed later
    }
    cons = data_consensus(frames)
    assert tuple(cons.loc[date(2024, 3, 2)]) == (1, 2, 0.5)          # C not listed yet
    assert tuple(cons.loc[date(2024, 3, 4)]) == (3, 3, 1.0)


def test_disagreements_both_directions():
    frames = {"A": _frame(["2024-03-01", "2024-03-02"]), "B": _frame(["2024-03-01", "2024-03-02"])}
    cons = data_consensus(frames)
    xb = [date(2024, 3, 1), date(2024, 3, 4)]
    dis = disagreements(xb, cons, start=date(2024, 3, 1), end=date(2024, 3, 4))
    assert dis == [(date(2024, 3, 2), "closed", "2/2 stocks with a valid close"),
                   (date(2024, 3, 4), "session", "no rows for any stock")]


def test_nan_rows_on_closed_day_are_not_a_disagreement():
    frames = {"A": _frame(["2024-03-01", "2024-03-02"], [1.0, np.nan])}
    dis = disagreements([date(2024, 3, 1)], data_consensus(frames), start=date(2024, 3, 1), end=date(2024, 3, 2))
    assert dis == []
