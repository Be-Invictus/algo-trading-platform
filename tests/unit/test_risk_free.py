"""S3-2: RBI 91-day T-bill risk-free rate (PLANNING §6.3, D15). Offline; small hand-made inputs."""
from __future__ import annotations

import math
import zipfile
from datetime import date

import pytest

from atrp.common.config import ConfigError, load_settings
from atrp.data.risk_free import (Auction, ParsedTable, RiskFreeError, combine, compounds_back, daily_rate, gap_bounds,
                                 load_risk_free_config, parse_auction_rows, parse_date, period_average,
                                 read_first_sheet, wednesdays, window_yields)

HDR = [{2: "TABLE 999 : AUCTIONS OF 91-DAY GOVERNMENT OF INDIA TREASURY BILLS"},
       {2: "Date of Auction", 3: "Date of Issue", 12: "Cut-off Price (₹)", 13: "Implicit Yield at Cut-off Price (percent)"}]
NOTE = [{2: "Note : The presentation of implicit yield at cut-off price is based on actual/ 365 day count convention."}]


def _row(d, y):
    return {2: d, 3: "x", 12: "98.5", 13: y}


# ---------------------------------------------------------------------------------------------- hand-checked mean

def test_hand_checked_mean_and_daily_rate():
    # (5.0 + 6.0 + 7.5) / 3 = 18.5 / 3 = 6.1666...% -> y_bar = 0.0616666...
    y = period_average([5.0, 6.0, 7.5])
    assert y == pytest.approx(18.5 / 3 / 100, abs=1e-15)
    rf = daily_rate(y, 252)
    assert rf == pytest.approx(math.exp(math.log(1 + 18.5 / 300) / 252) - 1, abs=1e-15)
    assert compounds_back(rf, 252, y)


def test_daily_rate_exact_small_cases():
    assert daily_rate(0.10, 1) == pytest.approx(0.10, abs=1e-15)                 # one period: identity
    assert daily_rate(0.21, 2) == pytest.approx(0.10, abs=1e-15)                 # sqrt(1.21) - 1 = 0.1
    assert daily_rate(0.0, 252) == 0.0
    with pytest.raises(RiskFreeError):
        daily_rate(0.05, 0)
    with pytest.raises(RiskFreeError):
        daily_rate(1.5, 252)


def test_period_average_refuses_empty():
    with pytest.raises(RiskFreeError):
        period_average([])


# ---------------------------------------------------------------------------------------------- parsing

def test_parse_serial_text_and_published_dash_rows():
    rows = HDR + [_row("45840", "5.3699"), _row("01-Jul-2020", "3.1426"), _row("45847", "-"), {}] + NOTE
    t = parse_auction_rows(rows, "f.xlsx")
    assert [(a.auction_date, a.yield_percent) for a in t.auctions] == [(date(2025, 7, 2), 5.3699), (date(2020, 7, 1), 3.1426)]
    assert t.no_yield_rows == ((date(2025, 7, 9), "-"),)                        # recorded, excluded, never filled


def test_note_below_table_is_never_read_as_header():
    # the note contains 'implicit yield'; detection must stop at the first data row
    t = parse_auction_rows(HDR + [_row("45840", "5.3699")] + NOTE, "f.xlsx")
    assert len(t.auctions) == 1 and t.auctions[0].yield_percent == 5.3699


@pytest.mark.parametrize("unit", ["(percent)", "(per cent)", "(per-cent)"])
def test_percent_unit_spellings(unit):
    hdr = [{2: "Date of Auction", 13: f"Implicit Yield at Cut-off Price {unit}"}]
    assert parse_auction_rows(hdr + [_row("45840", "5.0")], "f.xlsx").auctions[0].yield_percent == 5.0


def test_header_without_percent_unit_refused():
    with pytest.raises(RiskFreeError, match="percent"):
        parse_auction_rows([{2: "Date of Auction", 13: "Implicit Yield at Cut-off Price (bps)"}, _row("45840", "5.0")], "f")


@pytest.mark.parametrize("rows,match", [
    ([{2: "Date of Issue"}, _row("45840", "5.0")], "header not found"),
    (HDR, "no data rows"),
    (HDR + [_row("45840", "5.0"), _row("45840", "5.0")], "appears twice"),
    (HDR + [_row("45840", "0")], "implausible"),
    (HDR + [_row("45840", "75.0")], "implausible"),
])
def test_bad_tables_refused(rows, match):
    with pytest.raises(RiskFreeError, match=match):
        parse_auction_rows(rows, "f.xlsx")


def test_parse_date_rules():
    assert parse_date("45840") == date(2025, 7, 2)
    assert parse_date("45840", date1904=True) == date(2029, 7, 3)
    assert parse_date("02-Jul-2025") == date(2025, 7, 2)
    assert parse_date("98.5") is None and parse_date("2025-26") is None and parse_date("") is None


# ---------------------------------------------------------------------------------------------- combining

def _table(f, auctions, dash=()):
    return ParsedTable(f, tuple(Auction(d, y, f) for d, y in auctions), tuple(dash))


def test_identical_overlap_merged_and_sources_kept():
    s = combine([_table("a", [(date(2025, 7, 2), 5.37)]), _table("b", [(date(2025, 7, 2), 5.37), (date(2025, 7, 9), 5.38)])])
    assert list(s.yields) == [date(2025, 7, 2), date(2025, 7, 9)]
    assert s.sources[date(2025, 7, 2)] == ("a", "b")


def test_conflicting_overlap_refused():
    with pytest.raises(RiskFreeError, match="conflicting"):
        combine([_table("a", [(date(2025, 7, 2), 5.37)]), _table("b", [(date(2025, 7, 2), 5.38)])])


def test_date_with_and_without_yield_refused():
    with pytest.raises(RiskFreeError, match="with and without"):
        combine([_table("a", [(date(2025, 7, 2), 5.37)]), _table("b", [], [(date(2025, 7, 2), "-")])])


# ---------------------------------------------------------------------------------------------- window and gaps

def test_window_boundaries_inclusive():
    s = combine([_table("a", [(date(2014, 12, 31), 8.0), (date(2015, 1, 1), 7.0), (date(2026, 11, 9), 5.0),
                              (date(2026, 11, 10), 4.0)])])
    w = window_yields(s, date(2015, 1, 1), date(2026, 11, 9))
    assert list(w) == [date(2015, 1, 1), date(2026, 11, 9)]
    assert period_average(w.values()) == pytest.approx(0.06, abs=1e-15)          # (7 + 5) / 2 = 6%
    with pytest.raises(RiskFreeError):
        window_yields(s, date(2026, 1, 1), date(2025, 1, 1))


def test_missing_observations_are_not_filled():
    s = combine([_table("a", [(date(2025, 1, 1), 6.0), (date(2025, 3, 5), 8.0)], [(date(2025, 2, 5), "-")])])
    w = window_yields(s, date(2025, 1, 1), date(2025, 12, 31))
    assert len(w) == 2 and period_average(w.values()) == pytest.approx(0.07, abs=1e-15)   # not 3 values


def test_gap_bounds_and_wednesdays():
    lo, hi = gap_bounds([4.0, 6.0], 2)                                            # (10 + 2*4)/4 = 4.5; (10 + 2*6)/4 = 5.5
    assert (lo, hi) == (pytest.approx(0.045), pytest.approx(0.055))
    assert wednesdays(date(2015, 1, 1), date(2015, 7, 1)) == 26                   # 2015-01-07 .. 2015-07-01
    assert wednesdays(date(2026, 6, 25), date(2026, 11, 9)) == 19                 # 2026-07-01 .. 2026-11-04
    assert wednesdays(date(2025, 7, 3), date(2025, 7, 8)) == 0


# ---------------------------------------------------------------------------------------------- XLSX reader

def test_read_first_sheet_minimal_xlsx(tmp_path):
    p = tmp_path / "t.xlsx"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("xl/workbook.xml", '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"/>')
        z.writestr("xl/sharedStrings.xml", '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                   "<si><t>Date of Auction</t></si><si><t>Implicit Yield at Cut-off Price (percent)</t></si></sst>")
        z.writestr("xl/worksheets/sheet1.xml",
                   '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
                   '<row r="1"><c r="B1" t="s"><v>0</v></c><c r="M1" t="s"><v>1</v></c></row>'
                   '<row r="2"><c r="B2"><v>45840</v></c><c r="M2"><v>5.3699</v></c></row>'
                   "</sheetData></worksheet>")
    rows, d1904 = read_first_sheet(p)
    assert d1904 is False and rows[0] == {2: "Date of Auction", 13: "Implicit Yield at Cut-off Price (percent)"}
    t = parse_auction_rows(rows, "t.xlsx")
    assert [(a.auction_date, a.yield_percent) for a in t.auctions] == [(date(2025, 7, 2), 5.3699)]


# ---------------------------------------------------------------------------------------------- config

def test_frozen_config_loads_and_reconciles():
    cfg = load_risk_free_config(sessions_per_year=load_settings().market.sessions_per_year)
    assert cfg.status == "frozen" and cfg.sessions_per_year == 252
    assert (cfg.window_start, cfg.window_end) == (date(2015, 1, 1), date(2026, 11, 9))
    assert (cfg.observed_first, cfg.observed_last, cfg.n_observations) == (date(2015, 7, 2), date(2026, 6, 24), 564)
    assert compounds_back(cfg.rf_daily, 252, cfg.y_bar)
    assert len(cfg.raw["uncovered_periods"]) == 2 and len(cfg.raw["excluded_published_no_yield"]) == 5
    s = cfg.raw["sensitivity"]
    assert s["y_bar_if_all_missing_at_min"] < cfg.y_bar < s["y_bar_if_all_missing_at_max"]
    assert "NOT complete" in cfg.raw["limitations"]


def _cfg_text():
    from atrp.data.risk_free import DEFAULT_RISK_FREE_PATH
    return DEFAULT_RISK_FREE_PATH.read_text(encoding="utf-8")


@pytest.mark.parametrize("mutate", [
    lambda t: t.replace("mode: period_average", "mode: time_varying"),
    lambda t: t.replace("source_day_count: actual_365", "source_day_count: actual_360"),
    lambda t: t.replace("daily_conversion: geometric", "daily_conversion: simple"),
    lambda t: t.replace("sessions_per_year: 252", "sessions_per_year: 250"),
    lambda t: t.replace("rf_daily: 0.000221", "rf_daily: 0.000231"),
    lambda t: t.replace("y_bar_percent: 5.7", "y_bar_percent: 5.8"),
    lambda t: t.replace("  first_auction: 2015-07-02", "  first_auction: 2014-12-01"),
    lambda t: t.replace("status: frozen", "status: final"),
    lambda t: t + "extra: 1\n",
])
def test_tampered_config_refused(tmp_path, mutate):
    text = _cfg_text()
    bad = mutate(text)
    assert bad != text
    p = tmp_path / "risk_free.yaml"
    p.write_text(bad, encoding="utf-8")
    with pytest.raises(ConfigError):
        load_risk_free_config(p, sessions_per_year=252)
