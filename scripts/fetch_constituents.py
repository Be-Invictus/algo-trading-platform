"""M1b: fetch the official Nifty 50 constituent list (D40), validate it, load it into SQLite.

Usage (PowerShell, from the project root):
    .\\.venv\\Scripts\\python.exe scripts\\fetch_constituents.py

Steps: fetch -> save raw file under data/raw/constituents/ -> validate (exactly
universe.expected_constituents) -> init_db (creates data/atrp.sqlite on first run) -> load the
snapshot in one transaction. Exit code 0 on success, 1 on any failure (nothing loaded).
"""
from __future__ import annotations

import sys

from atrp.common.config import load_settings
from atrp.data import db
from atrp.data.constituents import (ConstituentFetchError, ConstituentFileError,
                                    InstrumentConflictError, fetch_constituent_csv, load_snapshot,
                                    parse_constituent_csv)


def main() -> int:
    settings = load_settings()
    uni = settings.universe
    raw_dir = settings.paths.raw_dir / "constituents"

    try:
        fetched = fetch_constituent_csv(raw_dir)
    except ConstituentFetchError as exc:
        print(f"FETCH FAILED: {exc}")
        return 1
    for url, err in fetched.failed_attempts:
        print(f"note: {url} failed ({err}); fallback used")
    print(f"fetched   {fetched.url}")
    print(f"saved     {fetched.path}")
    print(f"retrieved {fetched.retrieved_at}  sha256 {fetched.sha256}")

    try:
        constituents = parse_constituent_csv(fetched.content, expected_size=uni.expected_constituents)
    except ConstituentFileError as exc:
        print("VALIDATION FAILED (raw file kept as evidence, nothing loaded):")
        for p in exc.problems:
            print(f"  - {p}")
        return 1
    print(f"validated {len(constituents)} constituents (series EQ, ISIN check digits, no duplicates)")

    version = db.init_db(settings.paths.metadata_db)
    conn = db.connect(settings.paths.metadata_db)
    try:
        result = load_snapshot(
            conn, constituents, source_name=fetched.source_name, source_url=fetched.url,
            index_name=uni.index_name, benchmark=uni.benchmark,
            expected_size=uni.expected_constituents, as_of_date=fetched.as_of_date,
            retrieved_at=fetched.retrieved_at, file_sha256=fetched.sha256,
        )
    except (db.SnapshotRejectedError, InstrumentConflictError) as exc:
        print(f"LOAD REJECTED (rolled back, nothing written): {exc}")
        return 1
    try:
        sizes = conn.execute("SELECT * FROM v_snapshot_size ORDER BY snapshot_id").fetchall()
        n_instr = conn.execute("SELECT instrument_type, COUNT(*) FROM instrument GROUP BY 1 ORDER BY 1").fetchall()
        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
    finally:
        conn.close()

    state = "created" if result.created else "already present (identical file); nothing written"
    print(f"database  {settings.paths.metadata_db} (schema v{version}, integrity_check={integrity})")
    print(f"snapshot  id={result.snapshot_id} {state}; members={result.n_members}; "
          f"new instruments={result.new_instruments}")
    print("instruments: " + ", ".join(f"{t}={n}" for t, n in n_instr))
    for s in sizes:
        print(f"v_snapshot_size: id={s['snapshot_id']} {s['index_name']} {s['as_of_date']} n={s['n_members']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
