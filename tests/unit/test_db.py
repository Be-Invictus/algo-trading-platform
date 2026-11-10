"""Database tests DB-01 – DB-16 (docs/database_design.md §7, §9.1) plus supporting checks.

Every test uses a fresh temporary database under pytest's tmp_path; the real data/atrp.sqlite
is never touched. No network access. All rows are synthetic test fixtures, not research data.
"""
from __future__ import annotations

import inspect
import sqlite3

import pytest

from atrp.data import db

TS = "2026-11-12T19:05:31+05:30"
SHA_A = "a" * 64
SHA_B = "b" * 64

EXPECTED_TABLES = {
    "data_source": ["source_id", "name", "kind", "url", "terms_note"],
    "instrument": ["instrument_id", "yahoo_ticker", "instrument_type", "name", "isin"],
    "constituent_snapshot": ["snapshot_id", "source_id", "index_name", "as_of_date", "retrieved_at", "file_sha256"],
    "snapshot_member": ["snapshot_id", "instrument_id"],
    "download": ["download_id", "instrument_id", "source_id", "bar_interval", "requested_start",
                 "requested_end", "auto_adjust", "actions", "library_version", "retrieved_at", "status",
                 "returned_start", "returned_end", "row_count", "parquet_path", "content_sha256",
                 "error_message"],
    "validation_run": ["run_id", "download_id", "calendar_source_id", "run_at", "validator_version"],
    "anomaly_type": ["code", "description", "severity"],
    "anomaly": ["anomaly_id", "run_id", "code", "session_date", "field", "observed_value", "action", "detail"],
    "market_holiday": ["segment", "holiday_date", "description", "source_id"],
}
EXPECTED_VIEWS = {"v_current_download", "v_snapshot_size"}
EXPECTED_INDEXES = {"ix_snapshot_member_instrument", "ix_download_lookup", "ix_validation_run_download",
                    "ix_anomaly_run", "ix_anomaly_code"}
PROVENANCE_TABLES = ["download", "constituent_snapshot", "snapshot_member", "validation_run", "anomaly"]
EXPECTED_TRIGGERS = {f"trg_{t}_no_{op}" for t in PROVENANCE_TABLES for op in ("update", "delete")}
EXPECTED_ANOMALY_CODES = {
    "DUPLICATE_SESSION", "MISSING_VALUE", "INVALID_OHLC", "NONPOSITIVE_PRICE", "INVALID_VOLUME",
    "ZERO_VOLUME", "MISSING_EXPECTED_SESSION", "UNEXPECTED_SESSION", "SPECIAL_SESSION",
    "FREQUENCY_MISMATCH", "TICKER_FORMAT", "TIMEZONE_INCONSISTENT", "LARGE_UNEXPLAINED_JUMP",
}


# ---------------------------------------------------------------- fixtures and helpers

@pytest.fixture
def db_path(tmp_path):
    p = tmp_path / "test_atrp.sqlite"
    assert db.init_db(p) == 1
    return p


@pytest.fixture
def conn(db_path):
    c = db.connect(db_path)
    yield c
    c.close()


def names(conn, kind):
    return {r["name"] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type = ? AND name NOT LIKE 'sqlite_%'", (kind,))}


def count(conn, table):
    return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]  # table names are test constants


def yf_source(conn):
    return conn.execute("SELECT source_id FROM data_source WHERE kind = 'price'").fetchone()[0]


def add_equity(conn, ticker="RELIANCE.NS", name="Test equity"):
    return db.insert_instrument(conn, yahoo_ticker=ticker, instrument_type="equity", name=name)


def ok_download_kwargs(instrument_id, source_id, retrieved_at=TS, path="data/processed/x.parquet"):
    return dict(instrument_id=instrument_id, source_id=source_id, bar_interval="1d",
                requested_start="2014-01-01", requested_end="2026-11-12", auto_adjust=False, actions=True,
                library_version="1.8.0", retrieved_at=retrieved_at, status="ok",
                returned_start="2014-01-01", returned_end="2026-11-11", row_count=3000,
                parquet_path=path, content_sha256=SHA_A)


@pytest.fixture
def provenance_chain(conn):
    """One row in each provenance table, built only through the insert helpers."""
    src = yf_source(conn)
    cal = db.insert_data_source(conn, name="Test calendar", kind="calendar")
    inst = add_equity(conn)
    snap = db.insert_constituent_snapshot(
        conn, source_id=src, index_name="TEST", as_of_date="2026-11-12", retrieved_at=TS,
        file_sha256=SHA_A, instrument_ids=[inst], expected_size=1)
    dl = db.insert_download(conn, **ok_download_kwargs(inst, src))
    run = db.insert_validation_run(conn, download_id=dl, calendar_source_id=cal, run_at=TS,
                                   validator_version="0.0-test")
    an = db.insert_anomaly(conn, run_id=run, code="ZERO_VOLUME", session_date="2026-11-11",
                           field="volume", observed_value="0")
    return {"source": src, "calendar": cal, "instrument": inst, "snapshot": snap,
            "download": dl, "run": run, "anomaly": an}


# ---------------------------------------------------------------- DB-01 .. DB-04: initialization

def test_db01_init_creates_schema_and_seeds(conn):
    assert db.user_version(conn) == 1
    assert names(conn, "table") == set(EXPECTED_TABLES)
    assert names(conn, "view") == EXPECTED_VIEWS
    assert EXPECTED_INDEXES <= names(conn, "index")
    assert names(conn, "trigger") == EXPECTED_TRIGGERS
    for table, cols in EXPECTED_TABLES.items():
        assert [r["name"] for r in conn.execute(f"PRAGMA table_info({table})")] == cols, table
    # seed rows
    codes = {r["code"]: r["severity"] for r in conn.execute("SELECT code, severity FROM anomaly_type")}
    assert set(codes) == EXPECTED_ANOMALY_CODES
    assert set(codes.values()) <= {"info", "warning", "error"}
    sources = conn.execute("SELECT name, kind FROM data_source").fetchall()
    assert [(r["name"], r["kind"]) for r in sources] == [("Yahoo Finance via yfinance", "price")]


def test_db01_primary_keys_and_without_rowid(conn):
    def pk(table):
        return [r["name"] for r in sorted(conn.execute(f"PRAGMA table_info({table})"), key=lambda r: r["pk"])
                if r["pk"] > 0]
    assert pk("snapshot_member") == ["snapshot_id", "instrument_id"]
    assert pk("market_holiday") == ["segment", "holiday_date"]
    assert pk("anomaly_type") == ["code"]
    for table in ("snapshot_member", "anomaly_type", "market_holiday"):
        sql = conn.execute("SELECT sql FROM sqlite_master WHERE name = ?", (table,)).fetchone()[0]
        assert "WITHOUT ROWID" in sql


def test_db02_init_is_idempotent(db_path):
    c = db.connect(db_path)
    add_equity(c)
    before = [tuple(r) for r in c.execute("SELECT type, name, sql FROM sqlite_master ORDER BY name")]
    rows_before = {t: count(c, t) for t in EXPECTED_TABLES}
    c.close()
    assert db.init_db(db_path) == 1
    c = db.connect(db_path)
    after = [tuple(r) for r in c.execute("SELECT type, name, sql FROM sqlite_master ORDER BY name")]
    rows_after = {t: count(c, t) for t in EXPECTED_TABLES}
    c.close()
    assert after == before
    assert rows_after == rows_before
    assert rows_after["instrument"] == 1  # existing data preserved


def test_db03_unknown_version_raises_and_changes_nothing(tmp_path):
    p = tmp_path / "future.sqlite"
    raw = sqlite3.connect(p)
    raw.execute("PRAGMA user_version = 99")
    raw.close()
    with pytest.raises(db.SchemaVersionError, match="user_version=99"):
        db.init_db(p)
    raw = sqlite3.connect(p)
    assert raw.execute("PRAGMA user_version").fetchone()[0] == 99
    assert raw.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()[0] == 0
    raw.close()


def test_init_refuses_unversioned_nonempty_database(tmp_path):
    p = tmp_path / "foreign.sqlite"
    raw = sqlite3.connect(p)
    raw.execute("CREATE TABLE something_else (x INTEGER)")
    raw.close()
    with pytest.raises(db.SchemaVersionError, match="refusing to guess"):
        db.init_db(p)
    raw = sqlite3.connect(p)
    assert raw.execute("SELECT name FROM sqlite_master").fetchall() == [("something_else",)]
    assert raw.execute("PRAGMA user_version").fetchone()[0] == 0
    raw.close()


def test_init_is_atomic_when_seeding_fails(tmp_path, monkeypatch):
    real = db._read_packaged_sql

    def broken(name):
        if name == "seed_v1.sql":
            return "INSERT INTO anomaly_type (code, description, severity) VALUES ('X', 'bad', 'fatal');"
        return real(name)

    p = tmp_path / "atomic.sqlite"
    monkeypatch.setattr(db, "_read_packaged_sql", broken)
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        db.init_db(p)
    raw = sqlite3.connect(p)
    assert raw.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()[0] == 0  # schema rolled back too
    assert raw.execute("PRAGMA user_version").fetchone()[0] == 0
    raw.close()
    monkeypatch.setattr(db, "_read_packaged_sql", real)
    assert db.init_db(p) == 1  # a clean retry works


def test_init_creates_missing_parent_directory(tmp_path):
    p = tmp_path / "nested" / "dir" / "atrp.sqlite"
    assert db.init_db(p) == 1
    assert p.is_file()


def test_db04_foreign_keys_on_for_every_connection(db_path):
    conns = [db.connect(db_path) for _ in range(3)]
    try:
        assert [c.execute("PRAGMA foreign_keys").fetchone()[0] for c in conns] == [1, 1, 1]
    finally:
        for c in conns:
            c.close()
    # Evidence for why connect() matters: SQLite's default is OFF.
    raw = sqlite3.connect(db_path)
    assert raw.execute("PRAGMA foreign_keys").fetchone()[0] == 0
    raw.close()


# ---------------------------------------------------------------- DB-05 .. DB-10: constraints

def test_db05_member_with_unknown_instrument_rejected(conn):
    src = yf_source(conn)
    with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
        db.insert_constituent_snapshot(conn, source_id=src, index_name="TEST", as_of_date="2026-11-12",
                                       retrieved_at=TS, file_sha256=SHA_A, instrument_ids=[999],
                                       expected_size=1)
    assert count(conn, "constituent_snapshot") == 0  # snapshot rolled back with the member
    assert count(conn, "snapshot_member") == 0


def test_db06_same_instrument_twice_in_snapshot_rejected(conn):
    src, inst = yf_source(conn), add_equity(conn)
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        db.insert_constituent_snapshot(conn, source_id=src, index_name="TEST", as_of_date="2026-11-12",
                                       retrieved_at=TS, file_sha256=SHA_A, instrument_ids=[inst, inst],
                                       expected_size=2)
    assert count(conn, "constituent_snapshot") == 0


@pytest.mark.parametrize("ticker,itype", [
    ("reliance.ns", "equity"), ("RELIANCE", "equity"), ("RELIANCE.BO", "equity"),
    ("^NSEI", "equity"), ("RELIANCE.NS", "index"), ("NSEI", "index"),
])
def test_db07_bad_ticker_rejected(conn, ticker, itype):
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        db.insert_instrument(conn, yahoo_ticker=ticker, instrument_type=itype, name="x")
    assert count(conn, "instrument") == 0


def test_db07_valid_tickers_accepted(conn):
    add_equity(conn, "RELIANCE.NS")
    db.insert_instrument(conn, yahoo_ticker="^NSEI", instrument_type="index", name="NIFTY 50")
    assert count(conn, "instrument") == 2


@pytest.mark.parametrize("override", [
    {"parquet_path": None},
    {"content_sha256": None},
    {"row_count": 0},
    {"returned_start": None},
])
def test_db08_ok_download_missing_required_fields_rejected(conn, override):
    kwargs = ok_download_kwargs(add_equity(conn), yf_source(conn)) | override
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        db.insert_download(conn, **kwargs)
    assert count(conn, "download") == 0


def test_db08_error_download_requires_message(conn):
    base = dict(instrument_id=add_equity(conn), source_id=yf_source(conn), bar_interval="1d",
                requested_start="2014-01-01", requested_end="2026-11-12", auto_adjust=False,
                actions=True, library_version="1.8.0", retrieved_at=TS, status="error")
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        db.insert_download(conn, **base)
    db.insert_download(conn, **base, error_message="HTTP 404")
    assert count(conn, "download") == 1


@pytest.mark.parametrize("override", [
    {"bar_interval": "1h"},
    {"requested_start": "2015-13-01"},
    {"requested_start": "2015/01/01"},
    {"requested_end": "not a date"},
    {"retrieved_at": "2026-11-12T19:05:31Z"},          # not IST offset
    {"retrieved_at": "2026-11-12 19:05:31+05:30"},     # missing 'T'
    {"requested_start": "2026-11-13"},                 # start after end
])
def test_db09_invalid_interval_or_dates_rejected(conn, override):
    kwargs = ok_download_kwargs(add_equity(conn), yf_source(conn)) | override
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        db.insert_download(conn, **kwargs)


BAD_DATES = ["2015-13-01", "2015/01/01", "not a date", "2015-02-30", "2015-1-1"]


@pytest.mark.parametrize("bad", BAD_DATES)
def test_db09_invalid_dates_rejected_in_every_date_column(conn, provenance_chain, bad):
    """Regression for the approved `date(x) IS x` fix: a NULL CHECK result must not pass."""
    src, inst, run = provenance_chain["source"], provenance_chain["instrument"], provenance_chain["run"]
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        db.insert_constituent_snapshot(conn, source_id=src, index_name="TEST2", as_of_date=bad, retrieved_at=TS,
                                       file_sha256=SHA_B, instrument_ids=[inst], expected_size=1)
    for col in ("returned_start", "returned_end"):
        with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
            db.insert_download(conn, **ok_download_kwargs(inst, src, path=f"data/{col}.parquet") | {col: bad})
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        db.insert_anomaly(conn, run_id=run, code="ZERO_VOLUME", session_date=bad)
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        conn.execute("INSERT INTO market_holiday (holiday_date, description, source_id) VALUES (?, ?, ?)",
                     (bad, "test", src))
    assert count(conn, "constituent_snapshot") == 1 and count(conn, "download") == 1
    assert count(conn, "anomaly") == 1 and count(conn, "market_holiday") == 0


def test_db09_valid_and_null_dates_still_accepted(conn, provenance_chain):
    db.insert_anomaly(conn, run_id=provenance_chain["run"], code="SPECIAL_SESSION", session_date=None)
    db.insert_anomaly(conn, run_id=provenance_chain["run"], code="SPECIAL_SESSION", session_date="2024-02-29")
    conn.execute("INSERT INTO market_holiday (holiday_date, description, source_id) VALUES (?, ?, ?)",
                 ("2026-01-26", "test row", provenance_chain["calendar"]))
    assert count(conn, "anomaly") == 3 and count(conn, "market_holiday") == 1


def test_db10_delete_referenced_instrument_rejected(conn):
    inst = add_equity(conn)
    db.insert_download(conn, **ok_download_kwargs(inst, yf_source(conn)))
    with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
        conn.execute("DELETE FROM instrument WHERE instrument_id = ?", (inst,))
    assert count(conn, "instrument") == 1


# ---------------------------------------------------------------- DB-11 .. DB-14: views, loader, lookups, injection

def test_db11_current_download_is_latest_ok(conn):
    inst, src = add_equity(conn), yf_source(conn)
    db.insert_download(conn, **ok_download_kwargs(inst, src, "2026-11-10T10:00:00+05:30", "data/p1.parquet"))
    second = db.insert_download(conn, **ok_download_kwargs(inst, src, "2026-11-11T10:00:00+05:30",
                                                          "data/p2.parquet"))
    db.insert_download(conn, instrument_id=inst, source_id=src, bar_interval="1d",
                       requested_start="2014-01-01", requested_end="2026-11-12", auto_adjust=False,
                       actions=True, library_version="1.8.0", retrieved_at="2026-11-12T10:00:00+05:30",
                       status="error", error_message="timeout")
    rows = conn.execute("SELECT download_id FROM v_current_download").fetchall()
    assert [r[0] for r in rows] == [second]
    assert db.current_download(conn, inst)["parquet_path"] == "data/p2.parquet"
    assert db.current_download(conn, inst + 1) is None


@pytest.mark.parametrize("n_members", [49, 51])
def test_db12_snapshot_with_wrong_size_rejected_and_rolled_back(conn, n_members):
    src = yf_source(conn)
    ids = [add_equity(conn, f"STOCK{i:02d}.NS") for i in range(n_members)]
    sizes_before = conn.execute("SELECT * FROM v_snapshot_size").fetchall()
    with pytest.raises(db.SnapshotRejectedError, match=f"{n_members} members, expected 50"):
        db.insert_constituent_snapshot(conn, source_id=src, index_name="NIFTY 50", as_of_date="2026-11-12",
                                       retrieved_at=TS, file_sha256=SHA_A, instrument_ids=ids,
                                       expected_size=50)
    assert count(conn, "constituent_snapshot") == 0
    assert count(conn, "snapshot_member") == 0
    assert conn.execute("SELECT * FROM v_snapshot_size").fetchall() == sizes_before


def test_db12_snapshot_with_correct_size_accepted(conn):
    src = yf_source(conn)
    ids = [add_equity(conn, f"STOCK{i:02d}.NS") for i in range(50)]
    sid = db.insert_constituent_snapshot(conn, source_id=src, index_name="NIFTY 50", as_of_date="2026-11-12",
                                         retrieved_at=TS, file_sha256=SHA_A, instrument_ids=ids,
                                         expected_size=50)
    row = conn.execute("SELECT n_members FROM v_snapshot_size WHERE snapshot_id = ?", (sid,)).fetchone()
    assert row["n_members"] == 50


def test_duplicate_snapshot_rejected(conn):
    src, inst = yf_source(conn), add_equity(conn)
    args = dict(source_id=src, index_name="TEST", as_of_date="2026-11-12", retrieved_at=TS,
                file_sha256=SHA_A, instrument_ids=[inst], expected_size=1)
    db.insert_constituent_snapshot(conn, **args)
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        db.insert_constituent_snapshot(conn, **args)
    assert count(conn, "constituent_snapshot") == 1


def test_db13_anomaly_with_unknown_code_rejected(conn, provenance_chain):
    with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
        db.insert_anomaly(conn, run_id=provenance_chain["run"], code="NOT_A_CODE")
    assert count(conn, "anomaly") == 1  # only the fixture's anomaly


def test_db14_parameterized_queries_store_text_literally(conn):
    tricky = "O'REILLY.NS"
    evil_name = "x'); DROP TABLE instrument; --"
    iid = db.insert_instrument(conn, yahoo_ticker=tricky, instrument_type="equity", name=evil_name)
    row = conn.execute("SELECT yahoo_ticker, name FROM instrument WHERE instrument_id = ?", (iid,)).fetchone()
    assert (row["yahoo_ticker"], row["name"]) == (tricky, evil_name)
    assert "instrument" in names(conn, "table")


# ---------------------------------------------------------------- DB-15, DB-16: D33 append-only

UPDATES = {
    "download": ("UPDATE download SET library_version = 'tampered' WHERE download_id = ?", "download"),
    "constituent_snapshot": ("UPDATE constituent_snapshot SET index_name = 'tampered' WHERE snapshot_id = ?",
                             "snapshot"),
    "snapshot_member": ("UPDATE snapshot_member SET instrument_id = instrument_id WHERE snapshot_id = ?",
                        "snapshot"),
    "validation_run": ("UPDATE validation_run SET validator_version = 'tampered' WHERE run_id = ?", "run"),
    "anomaly": ("UPDATE anomaly SET action = 'excluded' WHERE anomaly_id = ?", "anomaly"),
}
DELETES = {
    "download": ("DELETE FROM download WHERE download_id = ?", "download"),
    "constituent_snapshot": ("DELETE FROM constituent_snapshot WHERE snapshot_id = ?", "snapshot"),
    "snapshot_member": ("DELETE FROM snapshot_member WHERE snapshot_id = ?", "snapshot"),
    "validation_run": ("DELETE FROM validation_run WHERE run_id = ?", "run"),
    "anomaly": ("DELETE FROM anomaly WHERE anomaly_id = ?", "anomaly"),
}


def _table_rows(conn, table):
    return [tuple(r) for r in conn.execute(f"SELECT * FROM {table}")]


def test_db15_update_on_download_rejected(conn, provenance_chain):
    before = _table_rows(conn, "download")
    with pytest.raises(sqlite3.IntegrityError, match="download is append-only"):
        conn.execute("UPDATE download SET status = 'error', error_message = 'x', row_count = 0,"
                     " parquet_path = NULL WHERE download_id = ?", (provenance_chain["download"],))
    assert _table_rows(conn, "download") == before


@pytest.mark.parametrize("table", PROVENANCE_TABLES)
def test_db15_update_rejected_on_every_provenance_table(conn, provenance_chain, table):
    sql, key = UPDATES[table]
    before = _table_rows(conn, table)
    with pytest.raises(sqlite3.IntegrityError, match=f"{table} is append-only"):
        conn.execute(sql, (provenance_chain[key],))
    assert _table_rows(conn, table) == before


def test_db16_delete_unreferenced_anomaly_rejected(conn, provenance_chain):
    # The anomaly row is not referenced by anything, so ON DELETE RESTRICT would NOT stop this;
    # only the D33 trigger does.
    with pytest.raises(sqlite3.IntegrityError, match="anomaly is append-only"):
        conn.execute("DELETE FROM anomaly WHERE anomaly_id = ?", (provenance_chain["anomaly"],))
    assert count(conn, "anomaly") == 1


@pytest.mark.parametrize("table", PROVENANCE_TABLES)
def test_db16_delete_rejected_on_every_provenance_table(conn, provenance_chain, table):
    sql, key = DELETES[table]
    before = _table_rows(conn, table)
    with pytest.raises(sqlite3.IntegrityError, match=f"{table} is append-only"):
        conn.execute(sql, (provenance_chain[key],))
    assert _table_rows(conn, table) == before


def test_d33_inserts_still_allowed_after_rows_exist(conn, provenance_chain):
    db.insert_anomaly(conn, run_id=provenance_chain["run"], code="MISSING_EXPECTED_SESSION",
                      session_date="2026-11-10", field="date")
    db.insert_download(conn, **ok_download_kwargs(provenance_chain["instrument"], provenance_chain["source"],
                                                  "2026-11-13T10:00:00+05:30", "data/p_new.parquet"))
    assert count(conn, "anomaly") == 2
    assert count(conn, "download") == 2


def test_d33_reference_tables_remain_editable(conn, provenance_chain):
    conn.execute("UPDATE instrument SET name = 'Corrected name' WHERE instrument_id = ?",
                 (provenance_chain["instrument"],))
    conn.execute("UPDATE anomaly_type SET description = 'edited' WHERE code = 'ZERO_VOLUME'")
    spare = add_equity(conn, "SPARE.NS")
    conn.execute("DELETE FROM instrument WHERE instrument_id = ?", (spare,))  # unreferenced: allowed
    assert conn.execute("SELECT name FROM instrument WHERE instrument_id = ?",
                        (provenance_chain["instrument"],)).fetchone()[0] == "Corrected name"


# ---------------------------------------------------------------- transactions and module surface

def test_failed_statement_rolls_back_whole_transaction(conn, provenance_chain):
    with pytest.raises(sqlite3.IntegrityError):
        with db.transaction(conn):
            conn.execute("INSERT INTO anomaly (run_id, code) VALUES (?, 'ZERO_VOLUME')", (provenance_chain["run"],))
            conn.execute("DELETE FROM anomaly WHERE anomaly_id = ?", (provenance_chain["anomaly"],))
    assert count(conn, "anomaly") == 1  # the insert in the same transaction is gone too
    assert not conn.in_transaction


def test_nested_transaction_rolls_back_only_inner_block(conn):
    with db.transaction(conn):
        add_equity(conn, "OUTER.NS")
        with pytest.raises(sqlite3.IntegrityError):
            add_equity(conn, "bad-ticker")  # helper's own transaction becomes a savepoint
        add_equity(conn, "OUTER2.NS")
    assert [r[0] for r in conn.execute("SELECT yahoo_ticker FROM instrument ORDER BY yahoo_ticker")] == \
        ["OUTER.NS", "OUTER2.NS"]


def test_db_module_exposes_no_update_or_delete_helpers():
    public = [n for n, obj in inspect.getmembers(db, inspect.isfunction)
              if obj.__module__ == db.__name__ and not n.startswith("_")]
    assert not [n for n in public if any(w in n.lower() for w in ("update", "delete", "remove", "drop"))]


def test_integrity_and_foreign_key_check_clean(conn, provenance_chain):
    assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
