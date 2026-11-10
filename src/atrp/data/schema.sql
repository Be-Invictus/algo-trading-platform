-- schema version 1 — src/atrp/data/schema.sql
-- Source of truth: docs/database_design.md §4 (D32), plus the D33 append-only triggers (§9.1, approved 2026-11-10).
-- Date checks use `date(x) IS x`, not `= x` (approved 2026-11-10): for an invalid string date(x) is NULL,
-- `NULL = x` is NULL, and SQLite treats a NULL CHECK result as passing; `IS` makes it false.
-- Executed by atrp.data.db.init_db() inside one transaction, together with seed_v1.sql.
-- Changes need student approval and become a new numbered migration that raises user_version.

CREATE TABLE data_source (
    source_id   INTEGER PRIMARY KEY,
    name        TEXT NOT NULL UNIQUE,
    kind        TEXT NOT NULL CHECK (kind IN ('price', 'constituents', 'calendar', 'news')),
    url         TEXT,
    terms_note  TEXT
);

CREATE TABLE instrument (
    instrument_id   INTEGER PRIMARY KEY,
    yahoo_ticker    TEXT NOT NULL UNIQUE CHECK (yahoo_ticker = upper(yahoo_ticker)),
    instrument_type TEXT NOT NULL CHECK (instrument_type IN ('equity', 'index')),
    name            TEXT NOT NULL,
    isin            TEXT UNIQUE CHECK (isin IS NULL OR length(isin) = 12),
    CHECK ((instrument_type = 'equity' AND yahoo_ticker LIKE '%.NS')
        OR (instrument_type = 'index'  AND yahoo_ticker LIKE '^%'))
);

CREATE TABLE constituent_snapshot (
    snapshot_id   INTEGER PRIMARY KEY,
    source_id     INTEGER NOT NULL REFERENCES data_source(source_id) ON DELETE RESTRICT,
    index_name    TEXT NOT NULL,
    as_of_date    TEXT NOT NULL CHECK (date(as_of_date) IS as_of_date),
    retrieved_at  TEXT NOT NULL CHECK (retrieved_at LIKE '____-__-__T__:__:__+05:30'),
    file_sha256   TEXT NOT NULL CHECK (length(file_sha256) = 64),
    UNIQUE (index_name, as_of_date, file_sha256)
);

CREATE TABLE snapshot_member (
    snapshot_id    INTEGER NOT NULL REFERENCES constituent_snapshot(snapshot_id) ON DELETE RESTRICT,
    instrument_id  INTEGER NOT NULL REFERENCES instrument(instrument_id) ON DELETE RESTRICT,
    PRIMARY KEY (snapshot_id, instrument_id)
) WITHOUT ROWID;

CREATE TABLE download (
    download_id      INTEGER PRIMARY KEY,
    instrument_id    INTEGER NOT NULL REFERENCES instrument(instrument_id) ON DELETE RESTRICT,
    source_id        INTEGER NOT NULL REFERENCES data_source(source_id) ON DELETE RESTRICT,
    bar_interval     TEXT NOT NULL CHECK (bar_interval = '1d'),
    requested_start  TEXT NOT NULL CHECK (date(requested_start) IS requested_start),
    requested_end    TEXT NOT NULL CHECK (date(requested_end) IS requested_end),
    auto_adjust      INTEGER NOT NULL CHECK (auto_adjust IN (0, 1)),
    actions          INTEGER NOT NULL CHECK (actions IN (0, 1)),
    library_version  TEXT NOT NULL,
    retrieved_at     TEXT NOT NULL CHECK (retrieved_at LIKE '____-__-__T__:__:__+05:30'),
    status           TEXT NOT NULL CHECK (status IN ('ok', 'empty', 'error')),
    returned_start   TEXT CHECK (returned_start IS NULL OR date(returned_start) IS returned_start),
    returned_end     TEXT CHECK (returned_end IS NULL OR date(returned_end) IS returned_end),
    row_count        INTEGER NOT NULL DEFAULT 0 CHECK (row_count >= 0),
    parquet_path     TEXT UNIQUE,
    content_sha256   TEXT CHECK (content_sha256 IS NULL OR length(content_sha256) = 64),
    error_message    TEXT,
    CHECK (requested_start <= requested_end),
    CHECK (returned_start IS NULL OR returned_end IS NULL OR returned_start <= returned_end),
    CHECK (
        (status = 'ok'    AND row_count > 0 AND parquet_path IS NOT NULL AND content_sha256 IS NOT NULL
                          AND returned_start IS NOT NULL AND returned_end IS NOT NULL)
     OR (status = 'empty' AND row_count = 0 AND parquet_path IS NULL)
     OR (status = 'error' AND row_count = 0 AND parquet_path IS NULL AND error_message IS NOT NULL)
    )
);

CREATE TABLE validation_run (
    run_id              INTEGER PRIMARY KEY,
    download_id         INTEGER NOT NULL REFERENCES download(download_id) ON DELETE RESTRICT,
    calendar_source_id  INTEGER NOT NULL REFERENCES data_source(source_id) ON DELETE RESTRICT,
    run_at              TEXT NOT NULL CHECK (run_at LIKE '____-__-__T__:__:__+05:30'),
    validator_version   TEXT NOT NULL
);

CREATE TABLE anomaly_type (
    code         TEXT PRIMARY KEY,
    description  TEXT NOT NULL,
    severity     TEXT NOT NULL CHECK (severity IN ('info', 'warning', 'error'))
) WITHOUT ROWID;

CREATE TABLE anomaly (
    anomaly_id      INTEGER PRIMARY KEY,
    run_id          INTEGER NOT NULL REFERENCES validation_run(run_id) ON DELETE RESTRICT,
    code            TEXT NOT NULL REFERENCES anomaly_type(code) ON DELETE RESTRICT,
    session_date    TEXT CHECK (session_date IS NULL OR date(session_date) IS session_date),
    field           TEXT CHECK (field IS NULL OR field IN
                        ('open', 'high', 'low', 'close', 'adj_close', 'volume', 'date', 'ticker', 'timezone')),
    observed_value  TEXT,
    action          TEXT NOT NULL DEFAULT 'flagged' CHECK (action IN ('flagged', 'excluded')),
    detail          TEXT
);

-- Used only if calendar option (a) — committed NSE holiday list — is chosen (D35).
CREATE TABLE market_holiday (
    segment       TEXT NOT NULL DEFAULT 'CM' CHECK (segment = 'CM'),
    holiday_date  TEXT NOT NULL CHECK (date(holiday_date) IS holiday_date),
    description   TEXT NOT NULL,
    source_id     INTEGER NOT NULL REFERENCES data_source(source_id) ON DELETE RESTRICT,
    PRIMARY KEY (segment, holiday_date)
) WITHOUT ROWID;

-- Indexes (UNIQUE and PRIMARY KEY constraints already create their own)
CREATE INDEX ix_snapshot_member_instrument ON snapshot_member(instrument_id);
CREATE INDEX ix_download_lookup ON download(instrument_id, bar_interval, status, retrieved_at);
CREATE INDEX ix_validation_run_download ON validation_run(download_id);
CREATE INDEX ix_anomaly_run ON anomaly(run_id);
CREATE INDEX ix_anomaly_code ON anomaly(code);

-- Derived information is computed by views, never stored (database_design.md §5)
CREATE VIEW v_current_download AS
SELECT d.*
FROM download AS d
WHERE d.status = 'ok'
  AND d.download_id = (
      SELECT d2.download_id FROM download AS d2
      WHERE d2.instrument_id = d.instrument_id
        AND d2.bar_interval = d.bar_interval
        AND d2.status = 'ok'
      ORDER BY d2.retrieved_at DESC, d2.download_id DESC
      LIMIT 1);

CREATE VIEW v_snapshot_size AS
SELECT s.snapshot_id, s.index_name, s.as_of_date, COUNT(m.instrument_id) AS n_members
FROM constituent_snapshot AS s
LEFT JOIN snapshot_member AS m ON m.snapshot_id = s.snapshot_id
GROUP BY s.snapshot_id, s.index_name, s.as_of_date;

-- D33 (approved 2026-11-10): append-only provenance, enforced by the database.
-- Reference tables (data_source, instrument, anomaly_type, market_holiday) stay editable.
CREATE TRIGGER trg_download_no_update BEFORE UPDATE ON download
BEGIN SELECT RAISE(ABORT, 'download is append-only'); END;
CREATE TRIGGER trg_download_no_delete BEFORE DELETE ON download
BEGIN SELECT RAISE(ABORT, 'download is append-only'); END;

CREATE TRIGGER trg_constituent_snapshot_no_update BEFORE UPDATE ON constituent_snapshot
BEGIN SELECT RAISE(ABORT, 'constituent_snapshot is append-only'); END;
CREATE TRIGGER trg_constituent_snapshot_no_delete BEFORE DELETE ON constituent_snapshot
BEGIN SELECT RAISE(ABORT, 'constituent_snapshot is append-only'); END;

CREATE TRIGGER trg_snapshot_member_no_update BEFORE UPDATE ON snapshot_member
BEGIN SELECT RAISE(ABORT, 'snapshot_member is append-only'); END;
CREATE TRIGGER trg_snapshot_member_no_delete BEFORE DELETE ON snapshot_member
BEGIN SELECT RAISE(ABORT, 'snapshot_member is append-only'); END;

CREATE TRIGGER trg_validation_run_no_update BEFORE UPDATE ON validation_run
BEGIN SELECT RAISE(ABORT, 'validation_run is append-only'); END;
CREATE TRIGGER trg_validation_run_no_delete BEFORE DELETE ON validation_run
BEGIN SELECT RAISE(ABORT, 'validation_run is append-only'); END;

CREATE TRIGGER trg_anomaly_no_update BEFORE UPDATE ON anomaly
BEGIN SELECT RAISE(ABORT, 'anomaly is append-only'); END;
CREATE TRIGGER trg_anomaly_no_delete BEFORE DELETE ON anomaly
BEGIN SELECT RAISE(ABORT, 'anomaly is append-only'); END;

PRAGMA user_version = 1;
