"""Parquet price cache and download provenance (D32, M1c).

- Every download is a new, immutable Parquet file under ``data/raw/prices/`` (exclusive create;
  never overwritten). SQLite stores its project-relative path and SHA-256 in a ``download`` row.
- Failed and empty downloads are recorded too (status 'error' / 'empty', no file).
- Reads verify the file's SHA-256 against the provenance row before returning data.
- Price time series never go into SQLite.
"""
from __future__ import annotations

import hashlib
import re
import sqlite3
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pandas as pd

from atrp.data import db
from atrp.data.providers.base import DownloadMeta, PriceProvider

_SAFE = re.compile(r"[^A-Za-z0-9.-]")


class CacheIntegrityError(RuntimeError):
    """A cached Parquet file is missing or its SHA-256 differs from the provenance record."""


@dataclass(frozen=True)
class RecordedDownload:
    download_id: int
    meta: DownloadMeta
    parquet_path: str | None
    content_sha256: str | None


def safe_name(ticker: str) -> str:
    """File-system-safe label for a ticker (``^NSEI`` -> ``_NSEI``, ``M&M.NS`` -> ``M_M.NS``).
    Not unique on its own, so paths also carry the instrument id."""
    return _SAFE.sub("_", ticker)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_parquet_exclusive(df: pd.DataFrame, path: Path) -> str:
    """Write ``df`` to a new Parquet file (fails if it exists); return the file's SHA-256."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "xb") as fh:
        df.to_parquet(fh, engine="pyarrow", index=True)
    return sha256_file(path)


def download_and_record(conn: sqlite3.Connection, provider: PriceProvider, *, instrument_id: int,
                        yahoo_ticker: str, source_id: int, start: date, end: date,
                        project_root: Path, prices_dir: Path) -> RecordedDownload:
    """Download one instrument, cache it as Parquet (if any rows) and insert a ``download`` row.

    The Parquet file is written before the row; if the insert fails, the exception propagates and
    the unreferenced file is reported by the caller (never deleted silently).
    """
    df, meta = provider.get_ohlcv(yahoo_ticker, start, end)
    rel_path = sha = None
    if meta.status == "ok":
        stamp = meta.retrieved_at[:19].replace("-", "").replace(":", "")
        path = prices_dir / f"{instrument_id:03d}_{safe_name(yahoo_ticker)}" / f"{stamp}IST.parquet"
        sha = write_parquet_exclusive(df, path)
        rel_path = path.resolve().relative_to(project_root.resolve()).as_posix()
    download_id = db.insert_download(
        conn, instrument_id=instrument_id, source_id=source_id, bar_interval="1d",
        requested_start=meta.requested_start, requested_end=meta.requested_end,
        auto_adjust=meta.auto_adjust, actions=meta.actions, library_version=meta.library_version,
        retrieved_at=meta.retrieved_at, status=meta.status, returned_start=meta.returned_start,
        returned_end=meta.returned_end, row_count=meta.row_count, parquet_path=rel_path,
        content_sha256=sha, error_message=meta.error_message,
    )
    return RecordedDownload(download_id, meta, rel_path, sha)


def read_download(row: sqlite3.Row, project_root: Path) -> pd.DataFrame:
    """Load the Parquet file of an 'ok' download row after verifying its SHA-256."""
    if row["status"] != "ok" or row["parquet_path"] is None:
        raise CacheIntegrityError(f"download {row['download_id']} has no data (status {row['status']})")
    path = project_root / Path(row["parquet_path"])
    if not path.is_file():
        raise CacheIntegrityError(f"cached file missing: {path}")
    actual = sha256_file(path)
    if actual != row["content_sha256"]:
        raise CacheIntegrityError(f"SHA-256 mismatch for {path}: {actual} != {row['content_sha256']}")
    return pd.read_parquet(path, engine="pyarrow")
