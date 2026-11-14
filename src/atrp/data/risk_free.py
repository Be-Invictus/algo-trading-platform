"""Risk-free rate (PLANNING §6.3, D15; S3-2 decisions 2026-11-14).

Source: RBI Handbook of Statistics on Indian Economy, table "Auctions of 91-Day Government of India Treasury Bills",
column "Implicit Yield at Cut-off Price (percent)" — auction-wise, actual/365 day count (RBI note in every table).

Primary method (``mode: period_average``):
- ``y_bar`` = arithmetic mean of every available auction yield whose auction date lies in the approved window
  (both ends inclusive), as a decimal (5.7313% -> 0.057313);
- ``rf_daily = (1 + y_bar) ** (1 / 252) - 1`` (geometric; compounding 252 daily rates reproduces ``y_bar``).

Rules (never relaxed): published rows without a numeric yield (e.g. '-') are recorded and excluded, never filled;
an auction date appearing in two editions must carry the identical yield (identical duplicates are merged, conflicts
raise); no interpolation, forward-fill or other tenor. Coverage gaps are reported, not hidden.

XLSX files are read with the Python standard library (zipfile + xml): no new dependency.
"""
from __future__ import annotations

import math
import zipfile
import xml.etree.ElementTree as ET
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from statistics import fmean
from typing import Any

import yaml

from atrp.common.config import PROJECT_ROOT, ConfigError, _UniqueKeySafeLoader, file_sha256

DEFAULT_RISK_FREE_PATH = PROJECT_ROOT / "config" / "risk_free.yaml"
_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_TEXT_DATE_FORMATS = ("%d-%b-%Y", "%d-%b-%y")


class RiskFreeError(ValueError):
    """Invalid risk-free source data or computation (never silently corrected)."""


@dataclass(frozen=True)
class Auction:
    auction_date: date
    yield_percent: float
    source_file: str


@dataclass(frozen=True)
class ParsedTable:
    source_file: str
    auctions: tuple[Auction, ...]
    no_yield_rows: tuple[tuple[date, str], ...]     # (auction date, value as published) — excluded, never filled


# ----------------------------------------------------------------------------------------------------- XLSX reading

def _col_index(ref: str) -> int:
    n = 0
    for ch in ref:
        if ch.isalpha():
            n = n * 26 + (ord(ch.upper()) - 64)
    return n


def read_first_sheet(path: Path | str) -> tuple[list[dict[int, str]], bool]:
    """Rows of the first worksheet as {column index: cell value as stored}; plus the workbook's date1904 flag."""
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        wb = z.read("xl/workbook.xml").decode("utf-8")
        date1904 = 'date1904="1"' in wb or 'date1904="true"' in wb
        shared: list[str] = []
        if "xl/sharedStrings.xml" in names:
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall(_NS + "si"):
                shared.append("".join(t.text or "" for t in si.iter(_NS + "t")))
        sheets = sorted(n for n in names if n.startswith("xl/worksheets/sheet"))
        if not sheets:
            raise RiskFreeError(f"{Path(path).name}: no worksheet")
        rows = []
        for r in ET.fromstring(z.read(sheets[0])).iter(_NS + "row"):
            cells: dict[int, str] = {}
            for c in r.findall(_NS + "c"):
                v = c.find(_NS + "v")
                if v is not None:
                    cells[_col_index(c.get("r"))] = shared[int(v.text)] if c.get("t") == "s" else (v.text or "")
                else:
                    inline = c.find(_NS + "is")
                    if inline is not None:
                        cells[_col_index(c.get("r"))] = "".join(t.text or "" for t in inline.iter(_NS + "t"))
            rows.append(cells)
    return rows, date1904


# ----------------------------------------------------------------------------------------------------- parsing

def _number(s: Any) -> float | None:
    try:
        x = float(str(s).strip())
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def parse_date(value: Any, date1904: bool = False) -> date | None:
    """Excel date serial (1900 or 1904 system) or text 'dd-Mon-yyyy'; None if the cell is not a date."""
    n = _number(value)
    if n is not None:
        if 30000 < n < 60000 and n == int(n):
            return (date(1904, 1, 1) if date1904 else date(1899, 12, 30)) + timedelta(days=int(n))
        return None
    for fmt in _TEXT_DATE_FORMATS:
        try:
            return datetime.strptime(str(value).strip(), fmt).date()
        except ValueError:
            continue
    return None


def _norm(s: Any) -> str:
    return " ".join(str(s).lower().split())


def parse_auction_rows(rows: Sequence[Mapping[int, str]], source_file: str, date1904: bool = False) -> ParsedTable:
    """Locate the 'Date of Auction' and 'Implicit Yield at Cut-off Price' columns in the header rows (above the first
    data row only, so notes below the table are never read as headers) and return every data row."""
    date_col = yield_col = None
    first = None
    for i, r in enumerate(rows):
        if date_col is not None and yield_col is not None and parse_date(r.get(date_col), date1904) is not None:
            first = i
            break
        for col, v in r.items():
            t = _norm(v)
            if t.startswith("date of auction"):
                date_col = col
            elif t.startswith("implicit yield"):
                yield_col = col
    if date_col is None or yield_col is None:
        raise RiskFreeError(f"{source_file}: 'Date of Auction' / 'Implicit Yield' header not found")
    if first is None:
        raise RiskFreeError(f"{source_file}: no data rows found")
    yld_header = _norm(next(v for r in rows[:first] for c, v in r.items() if c == yield_col and _norm(v).startswith("implicit yield")))
    if "percent" not in yld_header.replace(" ", "").replace("-", ""):      # 'percent', 'per cent', 'per-cent'
        raise RiskFreeError(f"{source_file}: yield column header {yld_header!r} does not state 'percent'")
    auctions, no_yield, seen = [], [], set()
    for r in rows[first:]:
        d = parse_date(r.get(date_col), date1904)
        if d is None:
            continue
        if d in seen:
            raise RiskFreeError(f"{source_file}: auction date {d} appears twice in one table")
        seen.add(d)
        y = _number(r.get(yield_col))
        if y is None:
            no_yield.append((d, str(r.get(yield_col, "")).strip()))
        elif not 0 < y < 50:
            raise RiskFreeError(f"{source_file}: implausible yield {y} on {d}")
        else:
            auctions.append(Auction(d, y, source_file))
    return ParsedTable(source_file, tuple(auctions), tuple(no_yield))


def parse_handbook_xlsx(path: Path | str) -> ParsedTable:
    rows, d1904 = read_first_sheet(path)
    return parse_auction_rows(rows, Path(path).name, d1904)


# ----------------------------------------------------------------------------------------------------- combining

@dataclass(frozen=True)
class CombinedSeries:
    yields: Mapping[date, float]                  # auction date -> yield percent
    sources: Mapping[date, tuple[str, ...]]       # editions that published the date
    no_yield_rows: tuple[tuple[date, str, str], ...]   # (date, published value, file)


def combine(tables: Iterable[ParsedTable]) -> CombinedSeries:
    """Union of editions. A date in several editions must have the identical yield; otherwise RiskFreeError."""
    yields: dict[date, float] = {}
    sources: dict[date, list[str]] = {}
    no_yield = []
    for t in tables:
        for a in t.auctions:
            if a.auction_date in yields and yields[a.auction_date] != a.yield_percent:
                raise RiskFreeError(f"conflicting yields for {a.auction_date}: {yields[a.auction_date]} "
                                    f"({sources[a.auction_date]}) vs {a.yield_percent} ({a.source_file})")
            yields[a.auction_date] = a.yield_percent
            sources.setdefault(a.auction_date, []).append(a.source_file)
        no_yield += [(d, v, t.source_file) for d, v in t.no_yield_rows]
    numeric_dates = set(yields)
    clash = [(d, v, f) for d, v, f in no_yield if d in numeric_dates]
    if clash:
        raise RiskFreeError(f"dates published both with and without a yield: {clash}")
    return CombinedSeries(dict(sorted(yields.items())), {d: tuple(s) for d, s in sorted(sources.items())},
                          tuple(sorted(set(no_yield))))


# ----------------------------------------------------------------------------------------------------- computation

def window_yields(series: CombinedSeries, start: date, end: date) -> dict[date, float]:
    """Auction yields with start <= auction date <= end (both inclusive)."""
    if end < start:
        raise RiskFreeError("window end before start")
    return {d: y for d, y in series.yields.items() if start <= d <= end}


def period_average(yields_percent: Iterable[float]) -> float:
    """y_bar as a decimal: arithmetic mean of percent yields / 100."""
    v = list(yields_percent)
    if not v:
        raise RiskFreeError("no observations in the window")
    return fmean(v) / 100.0


def daily_rate(y_bar: float, sessions_per_year: int) -> float:
    """rf_daily = (1 + y_bar) ** (1 / sessions_per_year) - 1 (geometric, §6.3)."""
    if type(sessions_per_year) is not int or sessions_per_year < 1:
        raise RiskFreeError("sessions_per_year must be a positive integer")
    if not -1 < y_bar < 1:
        raise RiskFreeError(f"y_bar out of range: {y_bar}")
    return (1.0 + y_bar) ** (1.0 / sessions_per_year) - 1.0


def compounds_back(rf_daily: float, sessions_per_year: int, y_bar: float, tol: float = 1e-12) -> bool:
    """Reconciliation: (1 + rf_daily) ** sessions_per_year - 1 == y_bar (within tol)."""
    return abs((1.0 + rf_daily) ** sessions_per_year - 1.0 - y_bar) <= tol


def gap_bounds(observed: Sequence[float], missing: int) -> tuple[float, float]:
    """Sensitivity of y_bar (decimal) if every one of ``missing`` unobserved auctions took the lowest / highest
    observed yield. Reported only; never used as data."""
    if missing < 0 or not observed:
        raise RiskFreeError("invalid gap-bound input")
    n, s = len(observed), sum(observed)
    return (s + missing * min(observed)) / (n + missing) / 100.0, (s + missing * max(observed)) / (n + missing) / 100.0


def wednesdays(start: date, end: date) -> int:
    """Number of Wednesdays in [start, end] — the usual 91-day auction weekday; used only to estimate gap size."""
    if end < start:
        return 0
    first = start + timedelta(days=(2 - start.weekday()) % 7)
    return 0 if first > end else (end - first).days // 7 + 1


# ----------------------------------------------------------------------------------------------------- config

_TOP = {"schema_version", "status", "mode", "instrument", "source", "source_day_count", "sessions_per_year",
        "daily_conversion", "approved_window", "observed_sample", "uncovered_periods", "excluded_published_no_yield",
        "y_bar", "y_bar_percent", "rf_daily", "sensitivity", "provenance", "limitations"}


@dataclass(frozen=True)
class RiskFreeConfig:
    path: Path
    sha256: str
    status: str
    y_bar: float
    rf_daily: float
    sessions_per_year: int
    window_start: date
    window_end: date
    observed_first: date
    observed_last: date
    n_observations: int
    raw: Mapping[str, Any]


def _keys(raw: Mapping[str, Any], expected: set[str], where: str) -> None:
    missing, unknown = sorted(expected - set(raw)), sorted(set(raw) - expected)
    if missing:
        raise ConfigError(f"{where}: missing required key(s) {missing}")
    if unknown:
        raise ConfigError(f"{where}: unknown key(s) {unknown}")


def load_risk_free_config(path: Path | str | None = None, sessions_per_year: int | None = None) -> RiskFreeConfig:
    """Strictly load ``config/risk_free.yaml`` and re-verify its internal arithmetic."""
    p = Path(path) if path is not None else DEFAULT_RISK_FREE_PATH
    if not p.is_file():
        raise ConfigError(f"risk-free config not found: {p}")
    try:
        raw = yaml.load(p.read_text(encoding="utf-8"), Loader=_UniqueKeySafeLoader)
    except yaml.YAMLError as exc:
        raise ConfigError(f"{p.name}: invalid YAML: {exc}") from None
    if not isinstance(raw, dict):
        raise ConfigError(f"{p.name}: top level must be a mapping")
    _keys(raw, _TOP, p.name)
    fixed = {"schema_version": 1, "mode": "period_average", "source_day_count": "actual_365",
             "daily_conversion": "geometric",
             "instrument": "RBI 91-day Treasury Bill, implicit yield at cut-off price (auction-wise)"}
    for k, v in fixed.items():
        if raw[k] != v or type(raw[k]) is not type(v):
            raise ConfigError(f"{p.name}: {k} must be {v!r}, got {raw[k]!r}")
    if raw["status"] not in ("frozen", "draft"):
        raise ConfigError(f"{p.name}: status must be 'frozen' or 'draft'")
    spy = raw["sessions_per_year"]
    if type(spy) is not int or (sessions_per_year is not None and spy != sessions_per_year):
        raise ConfigError(f"{p.name}: sessions_per_year {spy!r} must equal settings ({sessions_per_year})")
    for k in ("y_bar", "y_bar_percent", "rf_daily"):
        if type(raw[k]) is not float or not math.isfinite(raw[k]):
            raise ConfigError(f"{p.name}: {k} must be a finite float")
    if abs(raw["y_bar"] * 100 - raw["y_bar_percent"]) > 1e-9:
        raise ConfigError(f"{p.name}: y_bar and y_bar_percent disagree")
    if abs(daily_rate(raw["y_bar"], spy) - raw["rf_daily"]) > 1e-15 or not compounds_back(raw["rf_daily"], spy, raw["y_bar"]):
        raise ConfigError(f"{p.name}: rf_daily is not (1 + y_bar)^(1/{spy}) - 1")
    w, o = raw["approved_window"], raw["observed_sample"]
    _keys(w, {"start", "end"}, f"{p.name}: approved_window")
    _keys(o, {"first_auction", "last_auction", "n_observations"}, f"{p.name}: observed_sample")
    for k, v in list(w.items()) + [("first_auction", o["first_auction"]), ("last_auction", o["last_auction"])]:
        if type(v) is not date:
            raise ConfigError(f"{p.name}: {k} must be a date")
    if not (w["start"] <= o["first_auction"] <= o["last_auction"] <= w["end"]):
        raise ConfigError(f"{p.name}: observed sample must lie inside the approved window")
    if type(o["n_observations"]) is not int or o["n_observations"] < 1:
        raise ConfigError(f"{p.name}: n_observations must be a positive integer")
    return RiskFreeConfig(p, file_sha256(p), raw["status"], raw["y_bar"], raw["rf_daily"], spy, w["start"], w["end"],
                          o["first_auction"], o["last_auction"], o["n_observations"], raw)
