"""SQLite metadata and provenance store (D32, D33). Plain ``sqlite3``, no ORM.

Rules (docs/database_design.md, CLAUDE.md):
- Every connection runs ``PRAGMA foreign_keys = ON`` and verifies that it took effect.
- All SQL is parameterized; values are never formatted into SQL text.
- ``init_db`` creates schema v1 and seed rows in ONE transaction, is idempotent, and refuses
  any database whose version it doesn't recognise.
- Provenance tables are append-only. This module exposes insert and read helpers only; the D33
  triggers in ``schema.sql`` enforce append-only for every code path.
- Price time series never go into SQLite (Parquet only); SQLite stores path + SHA-256.

Connections use ``isolation_level=None`` (no implicit transactions); writes go through
:func:`transaction`, which commits on success and rolls back on any exception.
"""
from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from importlib import resources
from itertools import count
from pathlib import Path

SCHEMA_VERSION = 1
_SCHEMA_FILES = ("schema.sql", "seed_v1.sql")
_savepoint_ids = count(1)


class SchemaVersionError(RuntimeError):
    """The database has a ``user_version`` (or content) that this code does not recognise."""


class SnapshotRejectedError(ValueError):
    """A constituent snapshot failed validation; nothing was written."""


# ---------------------------------------------------------------- connections and transactions

def connect(path: Path | str) -> sqlite3.Connection:
    """Open a connection with foreign keys enforced and named-column rows.

    Raises:
        RuntimeError: if foreign-key enforcement could not be enabled.
    """
    conn = sqlite3.connect(str(path), isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    if conn.execute("PRAGMA foreign_keys").fetchone()[0] != 1:
        conn.close()
        raise RuntimeError("SQLite foreign-key enforcement could not be enabled")
    return conn


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Run a block atomically: commit on success, roll back on any exception.

    Nested use creates a SAVEPOINT, so an inner failure rolls back only the inner block
    (and still propagates the exception).
    """
    if conn.in_transaction:
        name = f"sp_{next(_savepoint_ids)}"
        conn.execute(f"SAVEPOINT {name}")  # name is generated here, never user input
        try:
            yield conn
        except BaseException:
            conn.execute(f"ROLLBACK TO {name}")
            conn.execute(f"RELEASE {name}")
            raise
        conn.execute(f"RELEASE {name}")
        return

    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    conn.execute("COMMIT")


def user_version(conn: sqlite3.Connection) -> int:
    """Return ``PRAGMA user_version``."""
    return int(conn.execute("PRAGMA user_version").fetchone()[0])


# ---------------------------------------------------------------- initialization

def _sql_statements(script: str) -> Iterator[str]:
    """Split a SQL script into complete statements (trigger bodies with inner ';' stay whole)."""
    buffer = ""
    for line in script.splitlines(keepends=True):
        buffer += line
        if sqlite3.complete_statement(buffer):
            stmt = buffer.strip()
            buffer = ""
            if stmt:
                yield stmt
    if buffer.strip() and not all(
        ln.strip().startswith("--") or not ln.strip() for ln in buffer.splitlines()
    ):
        raise ValueError(f"incomplete SQL statement at end of script: {buffer.strip()[:80]!r}")


def _read_packaged_sql(name: str) -> str:
    return resources.files("atrp.data").joinpath(name).read_text(encoding="utf-8")


def init_db(path: Path | str) -> int:
    """Create schema v1 + seed data if the database is new; otherwise check its version.

    - ``user_version == 0`` and no schema objects: apply ``schema.sql`` and ``seed_v1.sql`` in one
      transaction (all or nothing).
    - ``user_version == 1``: do nothing (idempotent).
    - anything else, or ``user_version == 0`` with existing objects: raise ``SchemaVersionError``
      without changing anything.

    Returns:
        The schema version after the call (always ``SCHEMA_VERSION`` on success).
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = connect(path)
    try:
        version = user_version(conn)
        if version == SCHEMA_VERSION:
            return version
        if version != 0:
            raise SchemaVersionError(
                f"{path} has user_version={version}; this code supports {SCHEMA_VERSION}. Not modified."
            )
        n_objects = conn.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'"
        ).fetchone()[0]
        if n_objects:
            raise SchemaVersionError(
                f"{path} has user_version=0 but already contains {n_objects} schema object(s); "
                "refusing to guess. Not modified."
            )
        with transaction(conn):
            for name in _SCHEMA_FILES:
                for stmt in _sql_statements(_read_packaged_sql(name)):
                    conn.execute(stmt)
        return user_version(conn)
    finally:
        conn.close()


# ---------------------------------------------------------------- insert helpers (no UPDATE/DELETE)

def insert_data_source(conn: sqlite3.Connection, *, name: str, kind: str,
                       url: str | None = None, terms_note: str | None = None) -> int:
    """Insert a data source; returns ``source_id``."""
    with transaction(conn):
        cur = conn.execute(
            "INSERT INTO data_source (name, kind, url, terms_note) VALUES (?, ?, ?, ?)",
            (name, kind, url, terms_note),
        )
    return int(cur.lastrowid)


def insert_instrument(conn: sqlite3.Connection, *, yahoo_ticker: str, instrument_type: str,
                      name: str, isin: str | None = None) -> int:
    """Insert an instrument; returns ``instrument_id``. The ticker is stored exactly as given."""
    with transaction(conn):
        cur = conn.execute(
            "INSERT INTO instrument (yahoo_ticker, instrument_type, name, isin) VALUES (?, ?, ?, ?)",
            (yahoo_ticker, instrument_type, name, isin),
        )
    return int(cur.lastrowid)


def insert_constituent_snapshot(conn: sqlite3.Connection, *, source_id: int, index_name: str,
                                as_of_date: str, retrieved_at: str, file_sha256: str,
                                instrument_ids: Iterable[int], expected_size: int) -> int:
    """Insert a snapshot and its members atomically; returns ``snapshot_id``.

    ``expected_size`` comes from configuration (``universe.expected_constituents``). If the
    number of members differs, the whole snapshot is rolled back (never deleted afterwards).

    Raises:
        SnapshotRejectedError: wrong member count (nothing written).
        sqlite3.IntegrityError: constraint violation, e.g. duplicate or unknown instrument (nothing written).
    """
    ids = list(instrument_ids)
    with transaction(conn):
        cur = conn.execute(
            "INSERT INTO constituent_snapshot (source_id, index_name, as_of_date, retrieved_at, file_sha256)"
            " VALUES (?, ?, ?, ?, ?)",
            (source_id, index_name, as_of_date, retrieved_at, file_sha256),
        )
        snapshot_id = int(cur.lastrowid)
        conn.executemany(
            "INSERT INTO snapshot_member (snapshot_id, instrument_id) VALUES (?, ?)",
            [(snapshot_id, i) for i in ids],
        )
        n = conn.execute(
            "SELECT n_members FROM v_snapshot_size WHERE snapshot_id = ?", (snapshot_id,)
        ).fetchone()[0]
        if n != expected_size:
            raise SnapshotRejectedError(
                f"snapshot for {index_name} {as_of_date} has {n} members, expected {expected_size}; rolled back"
            )
    return snapshot_id


def insert_download(conn: sqlite3.Connection, *, instrument_id: int, source_id: int, bar_interval: str,
                    requested_start: str, requested_end: str, auto_adjust: bool, actions: bool,
                    library_version: str, retrieved_at: str, status: str,
                    returned_start: str | None = None, returned_end: str | None = None,
                    row_count: int = 0, parquet_path: str | None = None,
                    content_sha256: str | None = None, error_message: str | None = None) -> int:
    """Insert a download provenance record; returns ``download_id``."""
    with transaction(conn):
        cur = conn.execute(
            "INSERT INTO download (instrument_id, source_id, bar_interval, requested_start, requested_end,"
            " auto_adjust, actions, library_version, retrieved_at, status, returned_start, returned_end,"
            " row_count, parquet_path, content_sha256, error_message)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (instrument_id, source_id, bar_interval, requested_start, requested_end,
             int(auto_adjust), int(actions), library_version, retrieved_at, status,
             returned_start, returned_end, row_count, parquet_path, content_sha256, error_message),
        )
    return int(cur.lastrowid)


def insert_validation_run(conn: sqlite3.Connection, *, download_id: int, calendar_source_id: int,
                          run_at: str, validator_version: str) -> int:
    """Insert a validation run; returns ``run_id``."""
    with transaction(conn):
        cur = conn.execute(
            "INSERT INTO validation_run (download_id, calendar_source_id, run_at, validator_version)"
            " VALUES (?, ?, ?, ?)",
            (download_id, calendar_source_id, run_at, validator_version),
        )
    return int(cur.lastrowid)


def insert_anomaly(conn: sqlite3.Connection, *, run_id: int, code: str, session_date: str | None = None,
                   field: str | None = None, observed_value: str | None = None,
                   action: str = "flagged", detail: str | None = None) -> int:
    """Insert an anomaly record; returns ``anomaly_id``. Data itself is never deleted."""
    with transaction(conn):
        cur = conn.execute(
            "INSERT INTO anomaly (run_id, code, session_date, field, observed_value, action, detail)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (run_id, code, session_date, field, observed_value, action, detail),
        )
    return int(cur.lastrowid)


# ---------------------------------------------------------------- read helpers

def find_data_source(conn: sqlite3.Connection, name: str) -> sqlite3.Row | None:
    """Return the ``data_source`` row with this exact name, or None."""
    return conn.execute("SELECT * FROM data_source WHERE name = ?", (name,)).fetchone()


def find_instrument(conn: sqlite3.Connection, yahoo_ticker: str) -> sqlite3.Row | None:
    """Return the ``instrument`` row with this exact Yahoo ticker, or None."""
    return conn.execute("SELECT * FROM instrument WHERE yahoo_ticker = ?", (yahoo_ticker,)).fetchone()


def find_snapshot(conn: sqlite3.Connection, *, index_name: str, as_of_date: str,
                  file_sha256: str) -> sqlite3.Row | None:
    """Return the snapshot with this natural key (index, date, file hash) and its size, or None."""
    return conn.execute(
        "SELECT s.*, v.n_members FROM constituent_snapshot AS s"
        " JOIN v_snapshot_size AS v USING (snapshot_id)"
        " WHERE s.index_name = ? AND s.as_of_date = ? AND s.file_sha256 = ?",
        (index_name, as_of_date, file_sha256),
    ).fetchone()


def find_ok_download(conn: sqlite3.Connection, *, instrument_id: int, requested_start: str,
                     requested_end: str, bar_interval: str = "1d") -> sqlite3.Row | None:
    """Return the latest 'ok' download for exactly this requested range, or None (resume helper)."""
    return conn.execute(
        "SELECT * FROM download WHERE instrument_id = ? AND bar_interval = ? AND status = 'ok'"
        " AND requested_start = ? AND requested_end = ? ORDER BY retrieved_at DESC, download_id DESC LIMIT 1",
        (instrument_id, bar_interval, requested_start, requested_end),
    ).fetchone()


def find_validation_runs(conn: sqlite3.Connection, *, download_id: int,
                         validator_version: str) -> list[sqlite3.Row]:
    """Validation runs already recorded for this download by this validator version (re-run guard)."""
    return conn.execute(
        "SELECT * FROM validation_run WHERE download_id = ? AND validator_version = ? ORDER BY run_id",
        (download_id, validator_version),
    ).fetchall()


def anomaly_counts(conn: sqlite3.Connection, run_id: int) -> dict[str, int]:
    """{anomaly code: count} for one validation run (read-only)."""
    rows = conn.execute("SELECT code, COUNT(*) AS n FROM anomaly WHERE run_id = ? GROUP BY code ORDER BY code",
                        (run_id,)).fetchall()
    return {r["code"]: int(r["n"]) for r in rows}


def current_download(conn: sqlite3.Connection, instrument_id: int,
                     bar_interval: str = "1d") -> sqlite3.Row | None:
    """Return the latest successful download for an instrument (``v_current_download``), or None."""
    return conn.execute(
        "SELECT * FROM v_current_download WHERE instrument_id = ? AND bar_interval = ?",
        (instrument_id, bar_interval),
    ).fetchone()
