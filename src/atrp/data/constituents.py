"""Nifty 50 constituent list: fetch, validate, load into SQLite (M1b, D1, D2, D40).

Source (D40): the official NSE Indices file ``ind_nifty50list.csv``; the nsearchives copy is the
fallback URL. The file carries no effective date, so ``as_of_date`` is the retrieval date (IST).

Pipeline:
1. :func:`fetch_constituent_csv` saves the raw bytes under ``data/raw/constituents/`` (never
   overwriting) and records URL, IST retrieval time and SHA-256.
2. :func:`parse_constituent_csv` validates the file strictly and reports every problem at once.
   Nothing is repaired or guessed.
3. :func:`load_snapshot` writes the data source, instruments (50 equities + benchmark) and the
   snapshot in one transaction. Existing instruments are checked, never silently updated.

Current constituents only (D2): this introduces survivorship bias, a documented limitation.
"""
from __future__ import annotations

import csv
import hashlib
import io
import re
import sqlite3
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from atrp.data import db

IST = ZoneInfo("Asia/Kolkata")
_IST_OFFSET = timedelta(hours=5, minutes=30)  # schema requires '+05:30' timestamps

# D40: source URLs, in order of preference, with the data_source name recorded for each.
CONSTITUENT_SOURCES: tuple[tuple[str, str], ...] = (
    ("https://niftyindices.com/IndexConstituent/ind_nifty50list.csv",
     "NSE Indices - Nifty 50 constituent list (niftyindices.com)"),
    ("https://nsearchives.nseindia.com/content/indices/ind_nifty50list.csv",
     "NSE Indices - Nifty 50 constituent list (nsearchives.nseindia.com)"),
)
SOURCE_TERMS_NOTE = (
    "Official NSE Indices constituent file (D40). The file has no effective date; "
    "as_of_date = retrieval date in IST. Current constituents only (D2, survivorship limitation)."
)
EXPECTED_HEADER = ("Company Name", "Industry", "Symbol", "Series", "ISIN Code")
_SYMBOL_RE = re.compile(r"^[A-Z0-9][A-Z0-9&-]*$")
_ISIN_RE = re.compile(r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$")
_USER_AGENT = "Mozilla/5.0 (research client)"


class ConstituentFileError(ValueError):
    """The constituent file failed validation. ``problems`` lists every issue found."""

    def __init__(self, problems: Sequence[str]):
        self.problems = list(problems)
        super().__init__(f"{len(self.problems)} problem(s) in constituent file: " + "; ".join(self.problems))


class ConstituentFetchError(RuntimeError):
    """No source URL returned the file. ``attempts`` lists (url, error) per URL tried."""

    def __init__(self, attempts: Sequence[tuple[str, str]]):
        self.attempts = list(attempts)
        super().__init__("constituent file could not be fetched: "
                         + "; ".join(f"{u} -> {e}" for u, e in self.attempts))


class InstrumentConflictError(ValueError):
    """An instrument already in the database disagrees with the file (not updated silently)."""


@dataclass(frozen=True)
class Constituent:
    company_name: str
    industry: str
    symbol: str      # NSE symbol, e.g. "M&M"
    series: str
    isin: str

    @property
    def yahoo_ticker(self) -> str:
        return to_yahoo_ticker(self.symbol)


@dataclass(frozen=True)
class FetchResult:
    path: Path
    url: str
    source_name: str
    retrieved_at: str   # 'YYYY-MM-DDTHH:MM:SS+05:30'
    as_of_date: str     # retrieval date in IST (D40)
    sha256: str
    content: bytes
    failed_attempts: tuple[tuple[str, str], ...] = field(default=())


@dataclass(frozen=True)
class LoadResult:
    snapshot_id: int
    created: bool                 # False: identical snapshot already present, nothing written
    new_instruments: int
    n_members: int


# ---------------------------------------------------------------- validation helpers

def isin_is_valid(isin: str) -> bool:
    """Check ISIN format (ISO 6166) and its Luhn check digit (letters A=10 ... Z=35)."""
    if not _ISIN_RE.fullmatch(isin):
        return False
    digits = "".join(str(int(ch, 36)) for ch in isin[:-1])
    total = 0
    # Luhn over digits + check digit: double every second digit from the right, excluding the check digit.
    for i, ch in enumerate(reversed(digits)):
        d = int(ch)
        if i % 2 == 0:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return (10 - total % 10) % 10 == int(isin[-1])


def to_yahoo_ticker(symbol: str) -> str:
    """Map an NSE symbol to its Yahoo Finance ticker: ``RELIANCE`` -> ``RELIANCE.NS``."""
    if not _SYMBOL_RE.fullmatch(symbol):
        raise ValueError(f"invalid NSE symbol {symbol!r}")
    return f"{symbol}.NS"


def parse_constituent_csv(data: bytes, *, expected_size: int) -> list[Constituent]:
    """Parse and validate the NSE Indices constituent CSV.

    Checks: UTF-8, exact header, 5 fields per row, non-empty name, series ``EQ``, symbol format,
    Indian ISIN with a valid check digit, no duplicate symbols or ISINs, exactly ``expected_size``
    rows. Blank lines are ignored; values are stripped of surrounding whitespace.

    Raises:
        ConstituentFileError: listing every problem found (nothing is repaired).
    """
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ConstituentFileError([f"not valid UTF-8: {exc}"]) from exc

    rows = [[c.strip() for c in r] for r in csv.reader(io.StringIO(text)) if any(c.strip() for c in r)]
    if not rows:
        raise ConstituentFileError(["file is empty"])
    if tuple(rows[0]) != EXPECTED_HEADER:
        raise ConstituentFileError([f"unexpected header {rows[0]!r}; expected {list(EXPECTED_HEADER)!r}"])

    problems: list[str] = []
    out: list[Constituent] = []
    seen_symbols: dict[str, int] = {}
    seen_isins: dict[str, int] = {}
    for line_no, row in enumerate(rows[1:], start=2):
        if len(row) != len(EXPECTED_HEADER):
            problems.append(f"row {line_no}: {len(row)} fields, expected {len(EXPECTED_HEADER)}")
            continue
        name, industry, symbol, series, isin = row
        row_ok = True
        if not name:
            problems.append(f"row {line_no}: empty company name")
            row_ok = False
        if series != "EQ":
            problems.append(f"row {line_no}: {symbol}: series {series!r}, expected 'EQ'")
            row_ok = False
        if not _SYMBOL_RE.fullmatch(symbol):
            problems.append(f"row {line_no}: invalid symbol {symbol!r}")
            row_ok = False
        if not isin.startswith("IN") or not isin_is_valid(isin):
            problems.append(f"row {line_no}: {symbol}: invalid ISIN {isin!r}")
            row_ok = False
        if symbol in seen_symbols:
            problems.append(f"row {line_no}: duplicate symbol {symbol!r} (first on row {seen_symbols[symbol]})")
            row_ok = False
        if isin in seen_isins:
            problems.append(f"row {line_no}: duplicate ISIN {isin!r} (first on row {seen_isins[isin]})")
            row_ok = False
        seen_symbols.setdefault(symbol, line_no)
        seen_isins.setdefault(isin, line_no)
        if row_ok:
            out.append(Constituent(name, industry, symbol, series, isin))

    n_data = len(rows) - 1
    if n_data != expected_size:
        problems.append(f"{n_data} constituent rows, expected exactly {expected_size}")
    if problems:
        raise ConstituentFileError(problems)
    return out


# ---------------------------------------------------------------- fetch (network)

Opener = Callable[[str, float], bytes]


def _urllib_opener(url: str, timeout: float) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT, "Accept": "text/csv,*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 — fixed https URLs (D40)
        if resp.status != 200:
            raise RuntimeError(f"HTTP {resp.status}")
        return resp.read()


def ist_now() -> datetime:
    """Current time in IST, to the second."""
    return datetime.now(IST).replace(microsecond=0)


def fetch_constituent_csv(dest_dir: Path | str, *,
                          sources: Sequence[tuple[str, str]] = CONSTITUENT_SOURCES,
                          opener: Opener = _urllib_opener, now: Callable[[], datetime] = ist_now,
                          timeout: float = 30.0) -> FetchResult:
    """Download the constituent file, trying each source URL in order; save the raw bytes.

    The file is written to ``dest_dir/ind_nifty50list_<YYYYMMDDTHHMMSS>IST.csv`` with exclusive
    creation, so an existing file is never overwritten. The content is not validated here.

    Raises:
        ConstituentFetchError: every URL failed (nothing written).
        FileExistsError: a file with the same timestamp already exists (nothing overwritten).
    """
    failed: list[tuple[str, str]] = []
    for url, source_name in sources:
        try:
            content = opener(url, timeout)
        except Exception as exc:  # noqa: BLE001 — record any failure and try the next URL
            failed.append((url, f"{type(exc).__name__}: {exc}"))
            continue
        if not content:
            failed.append((url, "empty response"))
            continue
        ts = now()
        if ts.utcoffset() != _IST_OFFSET:
            raise ValueError(f"retrieval time must be IST, got {ts.isoformat()}")
        dest = Path(dest_dir)
        dest.mkdir(parents=True, exist_ok=True)
        path = dest / f"ind_nifty50list_{ts:%Y%m%dT%H%M%S}IST.csv"
        with open(path, "xb") as fh:
            fh.write(content)
        return FetchResult(
            path=path, url=url, source_name=source_name,
            retrieved_at=ts.isoformat(timespec="seconds"), as_of_date=ts.date().isoformat(),
            sha256=hashlib.sha256(content).hexdigest(), content=content,
            failed_attempts=tuple(failed),
        )
    raise ConstituentFetchError(failed)


# ---------------------------------------------------------------- load into SQLite

def _get_or_create_instrument(conn: sqlite3.Connection, *, ticker: str, instrument_type: str,
                              name: str, isin: str | None) -> tuple[int, bool]:
    row = db.find_instrument(conn, ticker)
    if row is None:
        return db.insert_instrument(conn, yahoo_ticker=ticker, instrument_type=instrument_type,
                                    name=name, isin=isin), True
    expected = {"instrument_type": instrument_type, "name": name, "isin": isin}
    diffs = {k: (row[k], v) for k, v in expected.items() if row[k] != v}
    if diffs:
        raise InstrumentConflictError(
            f"{ticker} already exists with different values (stored, file): {diffs}; not updated"
        )
    return int(row["instrument_id"]), False


def load_snapshot(conn: sqlite3.Connection, constituents: Sequence[Constituent], *,
                  source_name: str, source_url: str, index_name: str, benchmark: str,
                  expected_size: int, as_of_date: str, retrieved_at: str,
                  file_sha256: str) -> LoadResult:
    """Record the data source, instruments and snapshot atomically.

    - An identical snapshot (same index, ``as_of_date`` and file hash) is not inserted again;
      the existing one is returned with ``created=False``.
    - The benchmark (e.g. ``^NSEI``) is stored as an index instrument but is not a member.
    - Any failure (wrong size, conflicting instrument, constraint) rolls back everything.

    Raises:
        SnapshotRejectedError, InstrumentConflictError, sqlite3.IntegrityError.
    """
    with db.transaction(conn):
        existing = db.find_snapshot(conn, index_name=index_name, as_of_date=as_of_date,
                                    file_sha256=file_sha256)
        if existing is not None:
            return LoadResult(int(existing["snapshot_id"]), False, 0, int(existing["n_members"]))

        src = db.find_data_source(conn, source_name)
        if src is None:
            source_id = db.insert_data_source(conn, name=source_name, kind="constituents",
                                              url=source_url, terms_note=SOURCE_TERMS_NOTE)
        elif src["kind"] != "constituents" or src["url"] != source_url:
            raise InstrumentConflictError(
                f"data source {source_name!r} exists with kind={src['kind']!r}, url={src['url']!r}; not updated"
            )
        else:
            source_id = int(src["source_id"])

        new = 0
        member_ids: list[int] = []
        for c in constituents:
            iid, created = _get_or_create_instrument(conn, ticker=c.yahoo_ticker, instrument_type="equity",
                                                     name=c.company_name, isin=c.isin)
            member_ids.append(iid)
            new += created
        _, created = _get_or_create_instrument(conn, ticker=benchmark, instrument_type="index",
                                               name=index_name, isin=None)
        new += created

        snapshot_id = db.insert_constituent_snapshot(
            conn, source_id=source_id, index_name=index_name, as_of_date=as_of_date,
            retrieved_at=retrieved_at, file_sha256=file_sha256,
            instrument_ids=member_ids, expected_size=expected_size,
        )
    return LoadResult(snapshot_id, True, new, len(member_ids))
