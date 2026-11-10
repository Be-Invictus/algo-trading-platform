# Database Design — Metadata Store (D32)

Status: **DESIGN v0.5.2 — architecture approved 2026-11-10 (D32); schema version 1 as specified in §4; not yet implemented.** Implementation and tests happen in Module 1 on the student's Windows 11 machine. Nothing in this document is a test result. Two schema changes are described in §9: **D33 (append-only triggers) was approved on 2026-11-10** and is folded into schema version 1 at implementation (M1a), with tests DB-15/DB-16. It is not yet implemented, and the §4 DDL is not yet updated. **D34 (dataset-file provenance) is deferred** and is not part of schema version 1.

## 1. Purpose and scope

The platform uses a **hybrid storage design**:

| Store | Holds | Why |
|---|---|---|
| **SQLite** (Python built-in `sqlite3`, file `data/atrp.sqlite`) | Normalized metadata: instruments, data sources, constituent snapshots and memberships, download records and provenance, validation runs and anomalies, (optionally) exchange holidays | Relational integrity (keys, constraints), queryable provenance, auditability; no extra dependency |
| **Parquet** (`data/processed/…`) | Historical OHLCV and derived price series (split-adjusted, reconstructed unadjusted, `Adj Close`) | Columnar, fast for time series, already approved (D18) |

Rules:
- **Price time series are never stored in SQLite.** SQLite stores *where* each Parquet file is, its SHA-256 hash and how it was obtained.
- **No ORM.** Plain `sqlite3` with parameterized SQL (no string-formatted SQL, which prevents SQL injection).
- **Provenance is intended to be append-only.** Downloads, constituent snapshots and their members, validation runs and anomalies should never be updated in place or deleted; a refresh creates a new download record. **Enforcement status:** the schema v1 DDL in §4 does **not** enforce this. `ON DELETE RESTRICT` only stops deleting a *referenced* parent row; it doesn't stop UPDATEs, or DELETEs of unreferenced rows. D33 (§9.1) was **approved on 2026-11-10**: the triggers will enforce append-only at database level once implemented in M1a. Until then, nothing is enforced; `db.py` will also expose no UPDATE or DELETE functions for these tables.
- Foreign keys use `ON DELETE RESTRICT`.
- `PRAGMA foreign_keys = ON` is set on **every** connection (SQLite leaves foreign-key enforcement off by default).

## 2. Entity–relationship diagram

```mermaid
erDiagram
    DATA_SOURCE ||--o{ CONSTITUENT_SNAPSHOT : "provides"
    DATA_SOURCE ||--o{ DOWNLOAD : "serves"
    DATA_SOURCE ||--o{ VALIDATION_RUN : "calendar used"
    DATA_SOURCE ||--o{ MARKET_HOLIDAY : "documents"
    CONSTITUENT_SNAPSHOT ||--|{ SNAPSHOT_MEMBER : "contains"
    INSTRUMENT ||--o{ SNAPSHOT_MEMBER : "is member in"
    INSTRUMENT ||--o{ DOWNLOAD : "is downloaded in"
    DOWNLOAD ||--o{ VALIDATION_RUN : "is validated by"
    VALIDATION_RUN ||--o{ ANOMALY : "records"
    ANOMALY_TYPE ||--o{ ANOMALY : "classifies"

    DATA_SOURCE {
        int source_id PK
        text name UK
        text kind
        text url
        text terms_note
    }
    INSTRUMENT {
        int instrument_id PK
        text yahoo_ticker UK
        text instrument_type
        text name
        text isin UK
    }
    CONSTITUENT_SNAPSHOT {
        int snapshot_id PK
        int source_id FK
        text index_name
        text as_of_date
        text retrieved_at
        text file_sha256
    }
    SNAPSHOT_MEMBER {
        int snapshot_id PK,FK
        int instrument_id PK,FK
    }
    DOWNLOAD {
        int download_id PK
        int instrument_id FK
        int source_id FK
        text bar_interval
        text requested_start
        text requested_end
        int auto_adjust
        int actions
        text library_version
        text retrieved_at
        text status
        text returned_start
        text returned_end
        int row_count
        text parquet_path UK
        text content_sha256
        text error_message
    }
    VALIDATION_RUN {
        int run_id PK
        int download_id FK
        int calendar_source_id FK
        text run_at
        text validator_version
    }
    ANOMALY_TYPE {
        text code PK
        text description
        text severity
    }
    ANOMALY {
        int anomaly_id PK
        int run_id FK
        text code FK
        text session_date
        text field
        text observed_value
        text action
        text detail
    }
    MARKET_HOLIDAY {
        text segment PK
        text holiday_date PK
        text description
        int source_id FK
    }
```

A rendered copy is saved as `docs/report_evidence/er_diagram.png` for Presentation 3.

## 3. Relationships

| Relationship | Cardinality | Implemented by |
|---|---|---|
| Data source → constituent snapshots / downloads / validation runs (calendar) / holidays | 1 : many | FK `source_id` / `calendar_source_id` |
| Constituent snapshot ↔ instrument | **many : many** (a snapshot has ~50 instruments; an instrument appears in many snapshots) | Associative table `snapshot_member` with composite PK |
| Instrument → downloads | 1 : many (every refresh is a new row) | FK `download.instrument_id` |
| Download → validation runs | 1 : many (re-validation after a validator change) | FK `validation_run.download_id` |
| Validation run → anomalies | 1 : many | FK `anomaly.run_id` |
| Anomaly type → anomalies | 1 : many (lookup) | FK `anomaly.code` |

## 4. Table definitions (DDL specification)

Conventions: dates are ISO text `YYYY-MM-DD` (checked with `date(x) IS x`); timestamps are ISO-8601 IST with seconds precision and explicit offset, e.g. `2026-11-12T19:05:31+05:30` (checked with a `LIKE` pattern, so they sort correctly as text).

```sql
-- schema version 1 — src/atrp/data/schema.sql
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

-- Only if calendar option (a) — committed NSE holiday list — is chosen.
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

-- Derived information is computed by views, never stored (see §5)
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

PRAGMA user_version = 1;
```

**Seed data** (inserted by the initializer in the same transaction):
- `anomaly_type`: `DUPLICATE_SESSION`, `MISSING_VALUE`, `INVALID_OHLC`, `NONPOSITIVE_PRICE`, `INVALID_VOLUME`, `ZERO_VOLUME`, `MISSING_EXPECTED_SESSION`, `UNEXPECTED_SESSION` (data on a non-trading day), `SPECIAL_SESSION` (e.g. Muhurat trading), `FREQUENCY_MISMATCH`, `TICKER_FORMAT`, `TIMEZONE_INCONSISTENT`, `LARGE_UNEXPLAINED_JUMP`, each with a description and severity.
- `data_source`: Yahoo Finance via yfinance (`price`), the constituent-list source (`constituents`), the chosen calendar source (`calendar`).

**Correction approved 2026-11-10 (found by DB-09 on Windows, before any database existed):** the date checks originally read `date(x) = x`. For an invalid string, `date(x)` returns NULL, `NULL = x` evaluates to NULL, and SQLite treats a NULL CHECK result as **passing**, so `'2015-13-01'`, `'2015/01/01'` and `'not a date'` were accepted. All seven date checks now use `date(x) IS x`, which is false in that case. Valid dates and NULLs (where allowed) behave as before. Applied directly to schema v1, because no database existed. The `LIKE` timestamp checks were reviewed and left unchanged by decision: they check the shape, not that every character is a digit.

**Seed data, as implemented (approved 2026-11-10):** only the price source (Yahoo Finance via yfinance) is seeded. The constituent-list source and the calendar source (D35) are inserted when they're chosen, so no provenance is invented. Descriptions and severities for the 13 anomaly codes are in `src/atrp/data/seed_v1.sql`.

**Notes on choices**
- `requested_end`: yfinance treats `end` as **exclusive**; the column stores exactly what was requested, and the provenance note in `docs/data_sources.md` explains this.
- `action = 'excluded'` means "excluded from analysis, recorded here"; data is **never deleted** from the Parquet file.
- The "exactly 50 members" rule for a Nifty 50 snapshot is an aggregate condition that a column constraint can't express. It is enforced by the loader (reject the snapshot inside the transaction) and checked with `v_snapshot_size`, both covered by tests. A trigger was considered and rejected as unnecessary complexity.
- `STRICT` tables are not used, so the schema doesn't depend on the SQLite version bundled with Python on Windows. Type safety comes from the CHECK constraints. The local session records `sqlite3.sqlite_version` in `docs/environment.md`.

## 5. Normalization and redundancy management

| Normal form | How the schema satisfies it | Concrete example (useful for Presentation 3) |
|---|---|---|
| **1NF** — atomic values, no repeating groups | Every column holds one value. Membership is one row per (snapshot, instrument), not a comma-separated ticker list. Download options are two explicit columns (`auto_adjust`, `actions`), not a JSON blob | A snapshot stored as `members = "RELIANCE.NS,TCS.NS,…"` would violate 1NF; `snapshot_member` replaces it |
| **2NF** — no partial dependency on part of a composite key | The only composite keys are `snapshot_member (snapshot_id, instrument_id)`, which has **no** non-key attributes, and `market_holiday (segment, holiday_date)`, whose `description` and `source_id` depend on the whole key | **Partial dependency avoided:** putting `as_of_date` in `snapshot_member` would make it depend on `snapshot_id` alone (part of the key), so it lives in `constituent_snapshot`. Likewise, an instrument's `name` depends only on `instrument_id`, so it lives in `instrument` |
| **3NF** — no transitive dependency of non-key attributes on the key | `anomaly` stores `run_id` only, not the instrument: instrument is reachable via `validation_run → download → instrument`. `anomaly_type.description`/`severity` live in a lookup table instead of being repeated per anomaly. Separately, the NSE symbol is not stored next to the Yahoo ticker, because `RELIANCE` is computable from `RELIANCE.NS`. Strictly, that would be a *derived attribute* (redundancy), not a 3NF violation, since its determinant `yahoo_ticker` is a candidate key. It is omitted to avoid storing the same fact twice, and code derives it | **Transitive dependency avoided:** if `anomaly` held `code`, `description` and `severity`, then `anomaly_id → code → description`; the lookup table removes it |
| **BCNF** | For each table, every non-trivial functional dependency the design relies on has a **candidate key** (unique **and** NOT NULL) as its determinant. Candidate keys: `data_source`: `source_id`, `name`; `instrument`: `instrument_id`, `yahoo_ticker`; `constituent_snapshot`: `snapshot_id`, `(index_name, as_of_date, file_sha256)`; `snapshot_member`: `(snapshot_id, instrument_id)`; `download`: `download_id`; `validation_run`: `run_id`; `anomaly_type`: `code`; `anomaly`: `anomaly_id`; `market_holiday`: `(segment, holiday_date)` | See the note on nullable unique columns below |

**Nullable unique columns are not candidate keys.** `instrument.isin` and `download.parquet_path` are declared `UNIQUE` but **may be NULL**. In SQLite, as in standard SQL, several rows may hold NULL in a UNIQUE column, so neither column identifies every row, and **neither is a candidate key**. They are *nullable unique identifiers*: when a value is present, it identifies at most one row. For example, an index such as `^NSEI` has no ISIN, and a failed download has no Parquet file.
- Classical normalization theory assumes no NULLs. The BCNF statement above is therefore made with respect to the NOT NULL candidate keys listed.
- The formal question is whether `isin → name` counts as a dependency whose determinant isn't a key. It holds only on the subset of rows where `isin` is present, and on that subset `isin` is unique, so it introduces **no update anomaly**: no fact is stored twice. This is a known gap between relational theory and SQL's handling of NULL, and it is documented here rather than hidden.
- `download.content_sha256` is deliberately **not** unique: re-downloading identical data produces a new download record with the same hash, which is correct provenance.

**Full dependency** (for the rubric's "partial vs full dependency"): in every table, each non-key attribute depends on the *whole* primary key, e.g. `download.row_count` depends on the full key `download_id`, and `market_holiday.description` depends on the full `(segment, holiday_date)`.

**Redundancy management beyond normalization**
1. **Derived values are views, not columns:** "current download" (`v_current_download`) and snapshot size (`v_snapshot_size`) are computed, so they can never disagree with the underlying rows. No `is_current` flag exists to go stale.
2. **Bulk data isn't duplicated:** prices live once, in Parquet; SQLite references them by path plus SHA-256 hash, which also detects silent file changes.
3. **Duplicate snapshots are rejected** by `UNIQUE (index_name, as_of_date, file_sha256)`.
4. **Lookup tables** (`anomaly_type`, `data_source`) hold each description once.
5. **Deliberate non-normalization, documented:** `download.library_version` repeats the same yfinance version across many rows. It is kept on purpose as a point-in-time provenance fact: a separate "library" table would add a join for no integrity gain, and the value must not change retroactively if the library is upgraded.

## 6. Initialization and schema management

- `src/atrp/data/schema.sql` holds the DDL above (version 1); `src/atrp/data/db.py` provides `connect(path) -> sqlite3.Connection` and `init_db(path) -> int`.
- `connect` always runs `PRAGMA foreign_keys = ON` and sets `row_factory` for named columns.
- `init_db`:
  - reads `PRAGMA user_version`;
  - if it is 0 (new database), runs the schema plus seed data in **one transaction**;
  - if it is 1, does nothing (idempotent);
  - if it is anything else, raises a clear error. It never guesses.
- **Schema changes** need student approval (CLAUDE.md, "Ask before"). They are added as a new numbered migration script that raises `user_version`. No silent `ALTER`s.
- The database file lives under `data/` (git-ignored) and its path comes from `config/settings.yaml`. Tests use temporary databases, never the real file.

## 7. Planned unit tests (Module 1, run locally on Windows)

| ID | Test | Expected |
|---|---|---|
| DB-01 | `init_db` on a new file | All tables/views exist; `user_version = 1`; seed rows present |
| DB-02 | `init_db` run twice | Second run changes nothing (idempotent) |
| DB-03 | Unknown `user_version` (e.g. 99) | Clear error, no changes |
| DB-04 | Foreign keys enforced on every connection | `PRAGMA foreign_keys` returns 1 |
| DB-05 | `snapshot_member` row with unknown `instrument_id` | `sqlite3.IntegrityError` |
| DB-06 | Same instrument twice in one snapshot | `IntegrityError` (composite PK) |
| DB-07 | Lower-case or wrongly suffixed ticker (`reliance.ns`, `RELIANCE`) | `IntegrityError` (CHECK) |
| DB-08 | `download` with `status='ok'` but no `parquet_path` | `IntegrityError` |
| DB-09 | `download` with `bar_interval='1h'` or invalid date text | `IntegrityError` |
| DB-10 | Deleting an instrument referenced by a download | `IntegrityError` (`ON DELETE RESTRICT`) |
| DB-11 | `v_current_download` after two `ok` downloads and one `error` | Returns the latest `ok` row only |
| DB-12 | Snapshot loader given 49 or 51 symbols | Rejected; nothing written (transaction rolled back); `v_snapshot_size` unchanged |
| DB-13 | Anomaly with an unknown `code` | `IntegrityError` |
| DB-14 | Parameterized queries | A ticker containing `'` is stored literally (no SQL injection) |

Every test uses a temporary database file under pytest's `tmp_path` fixture, which works on Windows.

## 8. Requirements traceability (evidence for Presentations 2–4)

| Requirement (Module 1 brief) | Schema element |
|---|---|
| Store constituent snapshots so an experiment's universe can be reproduced | `constituent_snapshot`, `snapshot_member`, file hash |
| Record source, retrieval time, requested vs returned range | `download` |
| Preserve a record of anomalies and cleaning actions; never delete silently | `validation_run`, `anomaly`, `action` |
| Distinguish holidays from missing sessions | `market_holiday` (option a) or calendar source in `validation_run`; anomaly codes `MISSING_EXPECTED_SESSION` vs `UNEXPECTED_SESSION` |
| Cache refresh without losing history; identify stale data | `download` (append-only; enforced by the D33 triggers, approved, implemented in M1a) + `v_current_download` + `retrieved_at` |
| Provenance for news datasets and RBI T-bill data | **Not covered by schema v1** — see D34 (§9.2) |

## 9. Proposed schema changes — awaiting student approval (not part of schema v1)

Neither proposal below has been applied to §4. If approved before Module 1 starts, it is folded into schema version 1, because no database exists yet. If approved later, it becomes migration 2 (`user_version = 2`).

### 9.1 D33 — enforce append-only provenance (option A, triggers) — **APPROVED 2026-11-10**

**Decision:** option A approved. Triggers block UPDATE and DELETE on `download`, `constituent_snapshot`, `snapshot_member`, `validation_run` and `anomaly`. Because no database exists yet, they are folded into schema version 1 (`user_version = 1`), with tests DB-15 and DB-16. **Not yet implemented:** done in M1a when implementation is authorised. The proposal text below is kept unchanged as the design record.

**Issue.** §1 says provenance is append-only, but the v1 DDL doesn't enforce it. Any code path (a future helper, an ad-hoc fix, a notebook) could silently UPDATE or DELETE provenance rows.

| Option | How | Strengths | Weaknesses |
|---|---|---|---|
| **A. SQLite triggers** | `BEFORE UPDATE` and `BEFORE DELETE` triggers that raise an error on the five provenance tables | Enforced by the database for **every** code path; about 10 short statements; standard SQLite, so it works on Windows; directly demonstrable in Presentation 3 | A genuine correction then needs an approved migration (intended: provenance must not be rewritten) |
| B. Application layer only | `db.py` exposes insert and select functions only; tests check that no update/delete helpers exist | No schema change | Not enforced: any other SQL bypasses it, and a test of "no function exists" is weak evidence |

**Recommendation: A.** It's the simplest option that actually enforces the guarantee.

**Proposed DDL** (added to `schema.sql`):

```sql
CREATE TRIGGER trg_download_no_update BEFORE UPDATE ON download
BEGIN SELECT RAISE(ABORT, 'download is append-only'); END;
CREATE TRIGGER trg_download_no_delete BEFORE DELETE ON download
BEGIN SELECT RAISE(ABORT, 'download is append-only'); END;
-- identical pairs for: constituent_snapshot, snapshot_member, validation_run, anomaly
```

**Consequences**
- **Tables not covered:** `instrument`, `data_source`, `anomaly_type` and `market_holiday` are reference data and stay editable. For example, a company-name correction is allowed; foreign keys still protect referenced rows.
- **Snapshot loading:** the loader inserts a snapshot and its members in one transaction. A rejected snapshot (e.g. 49 symbols) is **rolled back**, not deleted, so the triggers don't interfere.
- **Tests:** each test uses a fresh temporary database, so the triggers don't affect them either.
- **New tests:**
  - **DB-15:** UPDATE on a download row is rejected.
  - **DB-16:** DELETE on an unreferenced anomaly row is rejected.

  The exact Python exception class raised by `RAISE(ABORT, …)` is to be **confirmed in the local Windows tests** (expected `sqlite3.IntegrityError`); the tests assert on the actual class observed.
- **Time:** about 15 minutes in Module 1.

### 9.2 D34 — provenance for news datasets and RBI T-bill data (recommended: one `dataset_file` table)

**Issue.** Schema v1 records provenance for price downloads only. The `download` table can't describe a news dataset or an RBI series: it requires an `instrument_id` and a daily bar interval. Also, `data_source.kind` doesn't allow `'risk_free'`. Without a fix, two of the three external data sources would have no recorded source, retrieval date, licence, hash or coverage.

| Option | How | Strengths | Weaknesses |
|---|---|---|---|
| **A. One SQLite table `dataset_file`** + `'risk_free'` added to the `data_source.kind` CHECK | One row per ingested file | All provenance in one place, queryable, with foreign keys to `data_source`; consistent with D32's purpose; one small table | A schema change |
| B. JSON manifests in `data/manifests/` (already in the approved folder structure) | One JSON file per dataset | No schema change | Provenance split across two mechanisms; no referential integrity; weaker database-design evidence |

**Recommendation: A.**

**Proposed DDL:**

```sql
-- data_source.kind CHECK becomes:
--   kind IN ('price', 'constituents', 'calendar', 'news', 'risk_free')

CREATE TABLE dataset_file (
    file_id         INTEGER PRIMARY KEY,
    source_id       INTEGER NOT NULL REFERENCES data_source(source_id) ON DELETE RESTRICT,
    dataset_kind    TEXT NOT NULL CHECK (dataset_kind IN ('news', 'risk_free')),
    retrieved_at    TEXT NOT NULL CHECK (retrieved_at LIKE '____-__-__T__:__:__+05:30'),
    retrieval_url   TEXT,
    licence_terms   TEXT NOT NULL,
    local_path      TEXT NOT NULL UNIQUE,
    file_sha256     TEXT NOT NULL CHECK (length(file_sha256) = 64),
    coverage_start  TEXT CHECK (coverage_start IS NULL OR date(coverage_start) = coverage_start),
    coverage_end    TEXT CHECK (coverage_end IS NULL OR date(coverage_end) = coverage_end),
    row_count       INTEGER NOT NULL CHECK (row_count >= 0),
    notes           TEXT,
    CHECK (coverage_start IS NULL OR coverage_end IS NULL OR coverage_start <= coverage_end)
);
CREATE INDEX ix_dataset_file_source ON dataset_file(source_id, dataset_kind);
-- If D33 is approved: dataset_file also gets no-update/no-delete triggers.
```

**Consequences**
- **Licence storage:** the licence or terms are stored per file. The same source can publish files under different terms, and the licence of a downloaded copy is a fact about that copy. The source-level `data_source.terms_note` remains for general notes. This is a deliberate choice, documented.
- **Bulk data stays out of SQLite:** headlines and the T-bill series stay in Parquet/CSV files. SQLite holds only file provenance, consistent with D32.
- **Entity mapping:** the rules that map news to stocks live in `config/news.yaml`, which is version-controlled. Its hash is recorded in each processed news Parquet file's metadata. No extra table.
- **New tests:**
  - **DB-17:** a `dataset_file` row with an unknown `source_id` is rejected.
  - **DB-18:** a reversed coverage range is rejected.
- **Time:** about 20 minutes, spread across the news and risk-free tasks.
