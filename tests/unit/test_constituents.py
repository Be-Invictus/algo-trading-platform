"""M1b tests: constituent file validation, fetch provenance and snapshot loading (no network)."""
from __future__ import annotations

import hashlib
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pytest

from atrp.data import db
from atrp.data.constituents import (CONSTITUENT_SOURCES, EXPECTED_HEADER, IST, Constituent,
                                    ConstituentFetchError, ConstituentFileError,
                                    InstrumentConflictError, fetch_constituent_csv,
                                    isin_is_valid, load_snapshot, parse_constituent_csv,
                                    to_yahoo_ticker)

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "ind_nifty50list_20261110.csv"
FIXTURE_SHA256 = "f5ba4027d935ae72879d5c24bbebf0e8439ec8ed504ffdf4175fde69206244b3"
NOW = datetime(2026, 11, 10, 14, 25, 23, tzinfo=IST)


@pytest.fixture(scope="module")
def raw() -> bytes:
    return FIXTURE.read_bytes()


@pytest.fixture(scope="module")
def rows(raw: bytes) -> list[Constituent]:
    return parse_constituent_csv(raw, expected_size=50)


@pytest.fixture()
def conn(tmp_path: Path):
    path = tmp_path / "t.sqlite"
    db.init_db(path)
    c = db.connect(path)
    yield c
    c.close()


def _lines(raw: bytes) -> list[str]:
    return raw.decode("utf-8").splitlines()


def _csv(lines: list[str]) -> bytes:
    return ("\n".join(lines) + "\n").encode("utf-8")


def _load(conn, rows, **over):
    kw = dict(source_name=CONSTITUENT_SOURCES[0][1], source_url=CONSTITUENT_SOURCES[0][0],
              index_name="NIFTY 50", benchmark="^NSEI", expected_size=50,
              as_of_date="2026-11-10", retrieved_at="2026-11-10T14:25:23+05:30",
              file_sha256=FIXTURE_SHA256)
    kw.update(over)
    return load_snapshot(conn, rows, **kw)


def _counts(conn) -> dict[str, int]:
    return {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]  # table names are literals here
            for t in ("data_source", "instrument", "constituent_snapshot", "snapshot_member")}


# ---------------------------------------------------------------- fixture integrity

def test_fixture_is_byte_exact(raw):
    """The frozen fixture must be the probed file (guards against git line-ending conversion)."""
    assert hashlib.sha256(raw).hexdigest() == FIXTURE_SHA256


# ---------------------------------------------------------------- ISIN and ticker mapping

@pytest.mark.parametrize("isin", ["INE002A01018", "INE009A01021", "US0378331005", "INE758T01015"])
def test_isin_valid_examples(isin):
    assert isin_is_valid(isin)


@pytest.mark.parametrize("isin", ["INE002A01019", "INE002A0101", "ine002a01018", "INE002A0101X", "", "1NE002A01018"])
def test_isin_invalid_examples(isin):
    assert not isin_is_valid(isin)


def test_isin_check_digit_detects_every_single_digit_change():
    base = "INE002A01018"
    for d in "0123456789":
        if d != base[-1]:
            assert not isin_is_valid(base[:-1] + d)


@pytest.mark.parametrize("symbol, ticker", [("RELIANCE", "RELIANCE.NS"), ("M&M", "M&M.NS"),
                                            ("BAJAJ-AUTO", "BAJAJ-AUTO.NS")])
def test_yahoo_ticker_mapping(symbol, ticker):
    assert to_yahoo_ticker(symbol) == ticker


@pytest.mark.parametrize("bad", ["reliance", "", "TCS.NS", "A B", "-X"])
def test_yahoo_ticker_rejects_invalid_symbols(bad):
    with pytest.raises(ValueError):
        to_yahoo_ticker(bad)


# ---------------------------------------------------------------- parsing the real fixture

def test_real_file_parses_to_50_valid_rows(rows):
    assert len(rows) == 50
    assert len({r.symbol for r in rows}) == 50
    assert len({r.isin for r in rows}) == 50
    assert all(r.series == "EQ" and isin_is_valid(r.isin) for r in rows)
    by_symbol = {r.symbol: r for r in rows}
    assert by_symbol["RELIANCE"].isin == "INE002A01018"
    assert by_symbol["M&M"].yahoo_ticker == "M&M.NS"
    assert by_symbol["BAJAJ-AUTO"].yahoo_ticker == "BAJAJ-AUTO.NS"


def test_bom_and_crlf_are_accepted(raw):
    variant = b"\xef\xbb\xbf" + raw.replace(b"\n", b"\r\n")
    assert parse_constituent_csv(variant, expected_size=50) == parse_constituent_csv(raw, expected_size=50)


@pytest.mark.parametrize("n", [49, 51])
def test_wrong_row_count_rejected(raw, n):
    lines = _lines(raw)
    if n == 49:
        lines = lines[:-1]
    else:
        lines.append("Extra Ltd.,Services,EXTRA,EQ,INE002A01018".replace("INE002A01018", "IN0000000006"))
    with pytest.raises(ConstituentFileError) as ei:
        parse_constituent_csv(_csv(lines), expected_size=50)
    assert any(f"{n} constituent rows, expected exactly 50" in p for p in ei.value.problems)


def test_expected_size_comes_from_caller(raw):
    with pytest.raises(ConstituentFileError):
        parse_constituent_csv(raw, expected_size=49)


def test_wrong_header_rejected(raw):
    lines = _lines(raw)
    lines[0] = "Company Name,Industry,Symbol,Series,ISIN"
    with pytest.raises(ConstituentFileError, match="unexpected header"):
        parse_constituent_csv(_csv(lines), expected_size=50)


@pytest.mark.parametrize("payload", [b"", b"\n\n", b"<html><body>Access Denied</body></html>"])
def test_empty_or_html_response_rejected(payload):
    with pytest.raises(ConstituentFileError):
        parse_constituent_csv(payload, expected_size=50)


def test_non_utf8_rejected():
    with pytest.raises(ConstituentFileError, match="UTF-8"):
        parse_constituent_csv(b"\xff\xfe" + ",".join(EXPECTED_HEADER).encode("utf-16-le"), expected_size=50)


def test_every_problem_is_reported_not_just_the_first(raw):
    lines = _lines(raw)
    lines[1] = lines[1].replace(",EQ,", ",BE,")                        # series
    lines[2] = lines[2].rsplit(",", 1)[0] + ",INE742F01043"           # bad check digit
    lines[3] = lines[3].replace("APOLLOHOSP", "apollohosp")            # lower-case symbol
    lines[4] = ",".join(lines[4].split(",")[:4])                      # 4 fields
    lines[6] = lines[5]                                                # duplicate symbol + ISIN
    with pytest.raises(ConstituentFileError) as ei:
        parse_constituent_csv(_csv(lines), expected_size=50)
    text = " | ".join(ei.value.problems)
    for needle in ("series 'BE'", "invalid ISIN 'INE742F01043'", "invalid symbol 'apollohosp'",
                   "4 fields", "duplicate symbol", "duplicate ISIN"):
        assert needle in text, needle


def test_non_indian_isin_rejected(raw):
    lines = _lines(raw)
    name, ind, sym, ser, _ = lines[1].split(",")
    lines[1] = ",".join([name, ind, sym, ser, "US0378331005"])  # valid check digit, wrong country
    with pytest.raises(ConstituentFileError, match="invalid ISIN 'US0378331005'"):
        parse_constituent_csv(_csv(lines), expected_size=50)


def test_whitespace_is_stripped_and_blank_lines_ignored(raw):
    lines = _lines(raw)
    lines[1] = " , ".join(lines[1].split(","))
    lines.insert(5, "")
    lines.append("   ")
    assert parse_constituent_csv(_csv(lines), expected_size=50) == parse_constituent_csv(raw, expected_size=50)


# ---------------------------------------------------------------- fetch (opener injected, no network)

def _opener(responses: dict[str, object]):
    calls: list[str] = []

    def opener(url: str, timeout: float) -> bytes:
        calls.append(url)
        r = responses[url]
        if isinstance(r, Exception):
            raise r
        return r  # type: ignore[return-value]
    opener.calls = calls  # type: ignore[attr-defined]
    return opener


def test_fetch_primary_records_provenance(tmp_path, raw):
    primary, fallback = CONSTITUENT_SOURCES[0][0], CONSTITUENT_SOURCES[1][0]
    op = _opener({primary: raw, fallback: OSError("unused")})
    res = fetch_constituent_csv(tmp_path / "raw", opener=op, now=lambda: NOW)
    assert op.calls == [primary]
    assert res.url == primary and res.source_name == CONSTITUENT_SOURCES[0][1]
    assert res.retrieved_at == "2026-11-10T14:25:23+05:30"
    assert res.as_of_date == "2026-11-10"
    assert res.sha256 == FIXTURE_SHA256
    assert res.path.name == "ind_nifty50list_20261110T142523IST.csv"
    assert res.path.read_bytes() == raw
    assert res.failed_attempts == ()


def test_fetch_falls_back_and_records_failure(tmp_path, raw):
    primary, fallback = CONSTITUENT_SOURCES[0][0], CONSTITUENT_SOURCES[1][0]
    op = _opener({primary: TimeoutError("timed out"), fallback: raw})
    res = fetch_constituent_csv(tmp_path, opener=op, now=lambda: NOW)
    assert res.url == fallback and res.source_name == CONSTITUENT_SOURCES[1][1]
    assert res.failed_attempts[0][0] == primary and "TimeoutError" in res.failed_attempts[0][1]


def test_fetch_all_fail_writes_nothing(tmp_path):
    op = _opener({u: OSError("down") for u, _ in CONSTITUENT_SOURCES})
    with pytest.raises(ConstituentFetchError) as ei:
        fetch_constituent_csv(tmp_path / "raw", opener=op, now=lambda: NOW)
    assert len(ei.value.attempts) == 2
    assert not (tmp_path / "raw").exists()


def test_fetch_empty_body_counts_as_failure(tmp_path, raw):
    primary, fallback = CONSTITUENT_SOURCES[0][0], CONSTITUENT_SOURCES[1][0]
    res = fetch_constituent_csv(tmp_path, opener=_opener({primary: b"", fallback: raw}), now=lambda: NOW)
    assert res.url == fallback and res.failed_attempts == ((primary, "empty response"),)


def test_fetch_never_overwrites(tmp_path, raw):
    op = _opener({u: raw for u, _ in CONSTITUENT_SOURCES})
    first = fetch_constituent_csv(tmp_path, opener=op, now=lambda: NOW)
    with pytest.raises(FileExistsError):
        fetch_constituent_csv(tmp_path, opener=_opener({u: b"other" for u, _ in CONSTITUENT_SOURCES}),
                              now=lambda: NOW)
    assert first.path.read_bytes() == raw


def test_fetch_requires_ist_timestamp(tmp_path, raw):
    op = _opener({u: raw for u, _ in CONSTITUENT_SOURCES})
    with pytest.raises(ValueError, match="IST"):
        fetch_constituent_csv(tmp_path, opener=op, now=lambda: datetime(2026, 11, 10, 9, 0, tzinfo=timezone.utc))


# ---------------------------------------------------------------- loading into SQLite

def test_load_creates_snapshot_instruments_and_source(conn, rows):
    res = _load(conn, rows)
    assert res.created and res.n_members == 50 and res.new_instruments == 51
    c = _counts(conn)
    assert c == {"data_source": 2, "instrument": 51, "constituent_snapshot": 1, "snapshot_member": 50}
    size = conn.execute("SELECT * FROM v_snapshot_size").fetchone()
    assert (size["index_name"], size["as_of_date"], size["n_members"]) == ("NIFTY 50", "2026-11-10", 50)
    src = db.find_data_source(conn, CONSTITUENT_SOURCES[0][1])
    assert src["kind"] == "constituents" and src["url"] == CONSTITUENT_SOURCES[0][0]
    snap = conn.execute("SELECT * FROM constituent_snapshot").fetchone()
    assert snap["source_id"] == src["source_id"] and snap["file_sha256"] == FIXTURE_SHA256
    assert snap["retrieved_at"] == "2026-11-10T14:25:23+05:30"


def test_benchmark_stored_as_index_but_not_a_member(conn, rows):
    res = _load(conn, rows)
    nsei = db.find_instrument(conn, "^NSEI")
    assert nsei["instrument_type"] == "index" and nsei["isin"] is None and nsei["name"] == "NIFTY 50"
    member = conn.execute("SELECT 1 FROM snapshot_member WHERE snapshot_id = ? AND instrument_id = ?",
                          (res.snapshot_id, nsei["instrument_id"])).fetchone()
    assert member is None


def test_members_match_file_exactly(conn, rows):
    _load(conn, rows)
    stored = {(r["yahoo_ticker"], r["isin"], r["name"]) for r in conn.execute(
        "SELECT i.yahoo_ticker, i.isin, i.name FROM snapshot_member m JOIN instrument i USING (instrument_id)")}
    assert stored == {(r.yahoo_ticker, r.isin, r.company_name) for r in rows}


def test_reload_of_identical_file_writes_nothing(conn, rows):
    first = _load(conn, rows)
    before = _counts(conn)
    second = _load(conn, rows, retrieved_at="2026-11-10T18:00:00+05:30")
    assert not second.created and second.snapshot_id == first.snapshot_id and second.n_members == 50
    assert _counts(conn) == before


def test_changed_file_same_day_is_a_new_snapshot_reusing_instruments(conn, rows):
    _load(conn, rows)
    res = _load(conn, rows, file_sha256="a" * 64)
    assert res.created and res.new_instruments == 0
    assert _counts(conn)["constituent_snapshot"] == 2 and _counts(conn)["instrument"] == 51


def test_next_day_snapshot_reuses_instruments_and_source(conn, rows):
    _load(conn, rows)
    res = _load(conn, rows, as_of_date="2026-11-11", retrieved_at="2026-11-11T09:00:00+05:30")
    assert res.created and res.new_instruments == 0 and _counts(conn)["data_source"] == 2


@pytest.mark.parametrize("n", [49, 51])
def test_load_wrong_size_rolls_back_everything(conn, rows, n):
    members = rows[:49] if n == 49 else rows + [Constituent("Extra Ltd.", "Services", "EXTRA", "EQ", "IN0000000006")]
    before = _counts(conn)
    with pytest.raises(db.SnapshotRejectedError):
        _load(conn, members)
    assert _counts(conn) == before  # no source, instruments or snapshot left behind
    assert conn.execute("SELECT COUNT(*) FROM v_snapshot_size").fetchone()[0] == 0


def test_conflicting_existing_instrument_is_not_updated(conn, rows):
    db.insert_instrument(conn, yahoo_ticker="RELIANCE.NS", instrument_type="equity",
                         name="Reliance Industries Ltd.", isin="INE000A00000")  # wrong ISIN on purpose
    before = _counts(conn)
    with pytest.raises(InstrumentConflictError, match="RELIANCE.NS"):
        _load(conn, rows)
    assert _counts(conn) == before
    assert db.find_instrument(conn, "RELIANCE.NS")["isin"] == "INE000A00000"


def test_same_isin_under_old_ticker_is_rejected_not_merged(conn, rows):
    """A renamed symbol (e.g. ZOMATO -> ETERNAL) keeps its ISIN; mapping it is a symbol-history
    decision (PLANNING section 8), so the loader refuses instead of guessing."""
    db.insert_instrument(conn, yahoo_ticker="ZOMATO.NS", instrument_type="equity",
                         name="Zomato Ltd.", isin="INE758T01015")
    before = _counts(conn)
    with pytest.raises(sqlite3.IntegrityError, match="instrument.isin"):
        _load(conn, rows)
    assert _counts(conn) == before


def test_conflicting_data_source_is_not_updated(conn, rows):
    db.insert_data_source(conn, name=CONSTITUENT_SOURCES[0][1], kind="constituents", url="https://example.invalid/")
    with pytest.raises(InstrumentConflictError, match="data source"):
        _load(conn, rows)
    assert _counts(conn)["constituent_snapshot"] == 0


def test_snapshot_rows_remain_append_only(conn, rows):
    res = _load(conn, rows)
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        conn.execute("DELETE FROM snapshot_member WHERE snapshot_id = ?", (res.snapshot_id,))
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        conn.execute("UPDATE constituent_snapshot SET as_of_date = '2020-01-01'")


def test_bad_retrieved_at_rejected_by_schema(conn, rows):
    with pytest.raises(sqlite3.IntegrityError):
        _load(conn, rows, retrieved_at="2026-11-10T08:55:23+00:00")
    assert _counts(conn)["instrument"] == 0


def test_db_find_helpers_return_none_when_absent(conn):
    assert db.find_instrument(conn, "NOPE.NS") is None
    assert db.find_data_source(conn, "nope") is None
    assert db.find_snapshot(conn, index_name="NIFTY 50", as_of_date="2026-11-10", file_sha256="0" * 64) is None
