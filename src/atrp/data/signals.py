"""Signal-only loader for strategies (D50 C3/C4; D43 decision 4; D44 M3-4/M3-5). Public interface: ``load_signals``.

Strategies may see ONLY ``session_date`` (the index) and the five ``signal_*`` columns. Never ``exec_*``,
``stock_return``, ``factor_F``, ``level_g`` or ``verified`` itself.

Source: the D43 execution build named in ``config/d41_eligibility.yaml`` (``source.execution_manifest``, with the
manifest's SHA-256), one Parquet file per stock, each verified against the SHA-256 recorded in that manifest.

Rules, all applied without repairing anything (problems raise :class:`SignalDataError`):
- rows whose ``verified`` flag is false are blanked (all ``signal_*`` set to NaN): unverified prices are never used,
  not even for warm-up (D43, D45 M2-D4, D50 C3/C4);
- rows on dates that are not D35 calendar sessions are excluded from the strategy's view (D44 M3-5; the file on disk
  is never modified);
- calendar sessions between the file's first and last row that have no row appear as all-NaN rows: a session with
  no bar, on which a strategy makes no new decision and holds its previous target (D44 M3-4). Values are never
  forward-filled.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from atrp.common.config import PROJECT_ROOT, _UniqueKeySafeLoader, file_sha256
from atrp.data.calendar import TradingCalendar

SIGNAL_COLUMNS = ("signal_open", "signal_high", "signal_low", "signal_close", "signal_volume")
PRICE_COLUMNS = ("signal_open", "signal_high", "signal_low", "signal_close")
INDEX_NAME = "session_date"
ELIGIBILITY_FILE = Path("config") / "d41_eligibility.yaml"


class SignalDataError(ValueError):
    """Missing, inconsistent or malformed signal data (never silently repaired)."""


@dataclass(frozen=True)
class SignalLoad:
    ticker: str
    signals: pd.DataFrame                  # index session_date (datetime.date), columns SIGNAL_COLUMNS, float64
    manifest: str                          # project-relative path of the execution manifest used
    file: str                              # project-relative path of the Parquet file read
    file_sha256: str
    rows_read: int
    non_session_rows_excluded: int
    sessions_without_bar: int              # calendar sessions with no source row, inserted as all-NaN rows
    unverified_rows_blanked: int           # unverified SOURCE rows, including those on non-session dates (which are
                                           # also excluded); kept for backward compatibility — not a session count
    unverified_sessions: int = 0           # calendar sessions whose source row is unverified (blanked)
    verified_sessions_without_valid_close: int = 0   # calendar sessions with a verified row but no valid close
    # Identity (enforced by load_signals): calendar sessions = valid closes + unverified_sessions
    #   + verified_sessions_without_valid_close + sessions_without_bar


def execution_manifest(root: Path | None = None) -> Path:
    """The execution manifest named in config/d41_eligibility.yaml, after checking its recorded SHA-256."""
    root = root or PROJECT_ROOT
    elig = root / ELIGIBILITY_FILE
    if not elig.is_file():
        raise SignalDataError(f"{ELIGIBILITY_FILE.as_posix()} not found")
    raw = yaml.load(elig.read_text(encoding="utf-8"), Loader=_UniqueKeySafeLoader)
    src = raw.get("source") if isinstance(raw, dict) else None
    if not isinstance(src, dict) or not isinstance(src.get("execution_manifest"), str) \
            or not isinstance(src.get("sha256"), str):
        raise SignalDataError(f"{ELIGIBILITY_FILE.as_posix()}: source.execution_manifest / source.sha256 missing")
    path = root / src["execution_manifest"]
    if not path.is_file():
        raise SignalDataError(f"execution manifest not found: {src['execution_manifest']}")
    if file_sha256(path) != src["sha256"]:
        raise SignalDataError(f"execution manifest {path.name}: SHA-256 differs from {ELIGIBILITY_FILE.as_posix()}")
    return path


def _manifest_entry(manifest: Path, ticker: str, root: Path) -> tuple[Path, str]:
    try:
        man = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SignalDataError(f"execution manifest {manifest.name} unreadable: {exc}") from None
    outputs = man.get("outputs") if isinstance(man, dict) else None
    if not isinstance(outputs, list):
        raise SignalDataError(f"execution manifest {manifest.name}: 'outputs' list missing")
    hits = [o for o in outputs if isinstance(o, dict) and o.get("ticker") == ticker]
    if len(hits) != 1:
        raise SignalDataError(f"execution manifest {manifest.name}: {len(hits)} entries for {ticker!r} (need 1)")
    o = hits[0]
    if not isinstance(o.get("path"), str) or not isinstance(o.get("sha256"), str):
        raise SignalDataError(f"execution manifest {manifest.name}: entry for {ticker} lacks path/sha256")
    p = Path(o["path"])
    if p.is_absolute() or ".." in p.parts:
        raise SignalDataError(f"{ticker}: manifest path must be project-relative, got {o['path']!r}")
    return root / p, o["sha256"]


def _read(path: Path, ticker: str) -> pd.DataFrame:
    try:
        df = pd.read_parquet(path, engine="pyarrow")
    except Exception as exc:                                       # corrupt or non-Parquet file
        raise SignalDataError(f"{ticker}: cannot read {path.name}: {type(exc).__name__}: {exc}") from None
    missing = [c for c in (*SIGNAL_COLUMNS, "verified") if c not in df.columns]
    if missing:
        raise SignalDataError(f"{ticker}: required column(s) missing: {missing}")
    if df.index.name != INDEX_NAME:
        raise SignalDataError(f"{ticker}: index must be '{INDEX_NAME}', got {df.index.name!r}")
    if not all(type(d) is date for d in df.index):                 # datetime / Timestamp / str are refused
        raise SignalDataError(f"{ticker}: {INDEX_NAME} values must be dates (datetime.date)")
    if not df.index.is_unique:
        dup = df.index[df.index.duplicated()][:3].tolist()
        raise SignalDataError(f"{ticker}: duplicate {INDEX_NAME} values, e.g. {dup}")
    if not df.index.is_monotonic_increasing:
        raise SignalDataError(f"{ticker}: {INDEX_NAME} is not in increasing order (not re-sorted automatically)")
    v = df["verified"]
    if v.dtype != np.bool_ or v.isna().any():
        raise SignalDataError(f"{ticker}: 'verified' must be a boolean mask with no missing values, got {v.dtype}")
    for c in SIGNAL_COLUMNS:
        if not pd.api.types.is_float_dtype(df[c]):
            raise SignalDataError(f"{ticker}: {c} must be float, got {df[c].dtype}")
    ok = df["verified"].to_numpy()
    for c in SIGNAL_COLUMNS:
        x = df[c].to_numpy()[ok]
        present = ~np.isnan(x)
        bad = present & ~(np.isfinite(x) & ((x > 0) if c in PRICE_COLUMNS else (x >= 0)))
        if bad.any():
            raise SignalDataError(f"{ticker}: {c} has {int(bad.sum())} invalid value(s) on verified rows "
                                  f"(prices must be finite and > 0, volume finite and >= 0)")
    return df


def _blank_unverified(out: pd.DataFrame, unverified: np.ndarray) -> None:
    """Set every signal_* value of unverified rows to NaN (in place). The session-accounting identity in
    ``load_signals`` would detect any unverified price that survived as a valid close."""
    out.loc[unverified, :] = np.nan


def load_signals(ticker: str, calendar: TradingCalendar, *, manifest: Path | str | None = None,
                 root: Path | None = None) -> SignalLoad:
    """Signal-only, calendar-aligned, verified-masked data for one stock (see the module docstring)."""
    root = root or PROJECT_ROOT
    if not isinstance(ticker, str) or not ticker:
        raise SignalDataError("ticker must be a non-empty string")
    man_path = Path(manifest) if manifest is not None else execution_manifest(root)
    if not man_path.is_absolute():
        man_path = root / man_path
    if not man_path.is_file():
        raise SignalDataError(f"execution manifest not found: {man_path}")
    path, expected_sha = _manifest_entry(man_path, ticker, root)
    if not path.is_file():
        raise SignalDataError(f"{ticker}: data file not found: {path}")
    sha = file_sha256(path)
    if sha != expected_sha:
        raise SignalDataError(f"{ticker}: SHA-256 of {path.name} differs from the manifest (file changed)")
    df = _read(path, ticker)
    rows = len(df)
    out = df.loc[:, list(SIGNAL_COLUMNS)].astype("float64").copy()
    unverified = ~df["verified"].to_numpy()
    _blank_unverified(out, unverified)
    if rows:
        lo, hi = df.index[0], df.index[-1]
        sessions = calendar.sessions(lo, hi)
        session_set = set(sessions)
        on_session = np.fromiter((d in session_set for d in df.index), dtype=bool, count=rows)
        non_session = int((~on_session).sum())
        out = out.reindex(pd.Index(sessions, name=INDEX_NAME, dtype=object))     # no fill: inserted rows are NaN
        inserted = sum(1 for d in sessions if d not in set(df.index))
        verified = df["verified"].to_numpy()
        no_close = df["signal_close"].isna().to_numpy()
        unverified_sessions = int((on_session & ~verified).sum())
        verified_without_close = int((on_session & verified & no_close).sum())
    else:
        sessions, non_session, inserted, unverified_sessions, verified_without_close = [], 0, 0, 0, 0
        out.index = pd.Index([], name=INDEX_NAME, dtype=object)
    valid_closes = int(out["signal_close"].notna().sum())
    if len(sessions) != valid_closes + unverified_sessions + verified_without_close + inserted:
        raise SignalDataError(
            f"{ticker}: session accounting does not reconcile: {len(sessions)} calendar sessions != {valid_closes} "
            f"valid closes + {unverified_sessions} unverified + {verified_without_close} verified without a valid "
            f"close + {inserted} without a source bar")
    rel = lambda p: p.resolve().relative_to(root.resolve()).as_posix() if p.resolve().is_relative_to(root.resolve()) \
        else p.as_posix()
    return SignalLoad(ticker, out, rel(man_path), rel(path), sha, rows, non_session, inserted,
                      int(unverified.sum()), unverified_sessions, verified_without_close)
