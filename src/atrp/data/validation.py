"""M1e: validate downloaded daily prices against the D35 calendar and record anomalies (PLANNING §8).

Principles (CLAUDE.md, PLANNING §8, docs/database_design.md):
- Validation only **flags**. Nothing is deleted, filled or changed; every flag becomes one ``anomaly``
  row with ``action = 'flagged'`` (how the engine treats flagged data is an M3 decision).
- Three situations are kept apart:
  * **holiday / non-session row**: a row on a date that is not a calendar session ->
    ``UNEXPECTED_SESSION`` (one per row; the detail says weekend, XBOM holiday, confirmed holiday
    or calendar open item, and whether the row is empty, a placeholder or has values). Field checks
    are not run on these rows, because they are not sessions.
  * **missing session**: a calendar session (from the instrument's first row onwards) with no row ->
    ``MISSING_EXPECTED_SESSION``.
  * **missing value**: a row on a calendar session with a NaN field -> ``MISSING_VALUE`` per field.
- Special sessions (D35 reconciliation, e.g. Muhurat) that have a row are recorded as
  ``SPECIAL_SESSION`` (info) and are then checked like any other session.
- Large jumps are measured on Yahoo's split-adjusted ``close`` between consecutive session rows with
  a valid close; a jump on a date with a recorded corporate action (split/bonus in the download,
  or a D43 level boundary) is *explained* and reported, not flagged.

The checks are a pure function (:func:`validate_prices`). Recording goes through ``db.py`` in one
transaction per validation run (:func:`record_validation`).
"""
from __future__ import annotations

import math
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from atrp.data import db
from atrp.data.calendar import Reconciliation, TradingCalendar

VALIDATOR_CODE_VERSION = "1.0"
PRICE_FIELDS = ("open", "high", "low", "close", "adj_close")
REQUIRED_COLUMNS = (*PRICE_FIELDS, "volume")
_EQUITY_TICKER = re.compile(r"^[A-Z0-9&-]+\.NS$")
_INDEX_TICKER = re.compile(r"^\^[A-Z0-9]+$")


class ValidationError(ValueError):
    """Invalid validator input or configuration (not a data anomaly)."""


# ---------------------------------------------------------------- configuration

@dataclass(frozen=True)
class ValidationConfig:
    jump_threshold: float

    @property
    def validator_version(self) -> str:
        """Recorded in ``validation_run.validator_version``: code version plus the settings used."""
        return f"atrp.data.validation {VALIDATOR_CODE_VERSION} (jump_threshold={self.jump_threshold:g})"


def load_validation_config(path: Path | str) -> ValidationConfig:
    """Load ``config/validation.yaml`` (exactly one key, ``jump_threshold`` in (0, 1])."""
    p = Path(path)
    raw = yaml.safe_load(p.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or set(raw) != {"jump_threshold"}:
        raise ValidationError(f"{p}: expected exactly the key 'jump_threshold'")
    thr = raw["jump_threshold"]
    if isinstance(thr, bool) or not isinstance(thr, (int, float)) or not (0 < float(thr) <= 1):
        raise ValidationError(f"{p}: jump_threshold must be a number in (0, 1]")
    return ValidationConfig(float(thr))


# ---------------------------------------------------------------- results

@dataclass(frozen=True)
class Finding:
    """One anomaly, ready for the ``anomaly`` table (``action`` is always 'flagged')."""
    code: str
    session_date: date | None = None
    field: str | None = None
    observed_value: str | None = None
    detail: str | None = None


@dataclass(frozen=True)
class ExplainedJump:
    session_date: date
    ret: float
    explanation: str


@dataclass
class ValidationResult:
    ticker: str
    findings: list[Finding] = field(default_factory=list)
    explained_jumps: list[ExplainedJump] = field(default_factory=list)
    n_rows: int = 0
    first_row: date | None = None
    last_row: date | None = None
    n_expected_sessions: int = 0       # calendar sessions from first_row to the calendar end

    def counts(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for f in self.findings:
            out[f.code] = out.get(f.code, 0) + 1
        return out


# ---------------------------------------------------------------- helpers

def _fmt(x: float) -> str:
    return "nan" if not math.isfinite(x) else repr(float(x))


def _non_session_reason(d: date, cal: TradingCalendar) -> str:
    if d < cal.start or d > cal.end:
        return f"outside the calendar range {cal.start}..{cal.end}"
    rec: Reconciliation | None = cal.reconciliation.get(d)
    if rec is not None:
        if rec.resolution == "unresolved":
            return f"calendar open item (D35 unresolved; XBOM {rec.xbom} kept)"
        return f"holiday per D35 reconciliation ({rec.resolution}, evidence grade {rec.evidence_grade})"
    if d.weekday() >= 5:
        return f"weekend ({d.strftime('%a')}), not a calendar session"
    return "XBOM holiday, not a calendar session"


def _row_content(row: pd.Series, prev_close: float | None) -> str:
    prices = np.array([row[c] for c in PRICE_FIELDS[:4]], dtype=float)
    if not np.isfinite(prices).any():
        return "all OHLC NaN"
    vol = float(row["volume"])
    if (prev_close is not None and np.isfinite(prices).all() and np.all(prices == prev_close)
            and vol == 0):
        return f"placeholder: OHLC = previous close {prev_close!r}, volume 0"
    return f"has values (close {_fmt(float(row['close']))}, volume {_fmt(vol)})"


# ---------------------------------------------------------------- the checks

def validate_prices(df: pd.DataFrame, *, ticker: str, instrument_type: str, bar_interval: str,
                    calendar: TradingCalendar, jump_threshold: float,
                    explanations: Mapping[date, str] | None = None,
                    market_wide_gaps: Iterable[date] = ()) -> ValidationResult:
    """Run every PLANNING §8 price check on one download; never modifies ``df``.

    Args:
        df: the download as served (index = session dates, columns incl. OHLC, adj_close, volume).
        instrument_type: 'equity' or 'index'.
        explanations: {date: text} of recorded corporate actions that explain a large jump.
        market_wide_gaps: calendar sessions on which no stock has a row (noted in the detail).

    Raises:
        ValidationError: missing columns (input error, not a data anomaly).
    """
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValidationError(f"{ticker}: missing columns {missing}")
    if instrument_type not in ("equity", "index"):
        raise ValidationError(f"{ticker}: instrument_type must be 'equity' or 'index'")
    explanations = dict(explanations or {})
    gaps = set(market_wide_gaps)
    res = ValidationResult(ticker=ticker, n_rows=len(df))
    add = res.findings.append

    # instrument-level checks
    pattern = _EQUITY_TICKER if instrument_type == "equity" else _INDEX_TICKER
    if not pattern.match(ticker):
        add(Finding("TICKER_FORMAT", field="ticker", observed_value=ticker,
                    detail=f"does not match the expected Yahoo {instrument_type} format"))
    if bar_interval != "1d":
        add(Finding("FREQUENCY_MISMATCH", observed_value=bar_interval, detail="expected daily bars ('1d')"))

    # index checks: session dates must be plain dates (IST session dates, D35/M1c), unique
    dates: list[date] = []
    for x in df.index:
        if type(x) is date:
            dates.append(x)
        else:
            add(Finding("TIMEZONE_INCONSISTENT", field="date", observed_value=str(x),
                        detail=f"index entry of type {type(x).__name__}, expected an IST session date"))
    seen: set[date] = set()
    for d in dates:
        if d in seen:
            add(Finding("DUPLICATE_SESSION", session_date=d, field="date", observed_value=d.isoformat()))
        seen.add(d)
    if not dates:
        return res
    res.first_row, res.last_row = min(dates), max(dates)

    # rows (first occurrence of each date only; duplicates already flagged)
    frame = df[[type(x) is date for x in df.index]]
    frame = frame[~pd.Index(frame.index).duplicated(keep="first")]
    frame = frame.iloc[np.argsort(np.array(frame.index, dtype=object), kind="stable")]
    prev_close_any: float | None = None
    prev_valid: tuple[date, float] | None = None
    for d, row in frame.iterrows():
        close = float(row["close"])
        in_range = calendar.start <= d <= calendar.end
        if not in_range or not calendar.is_session(d):
            add(Finding("UNEXPECTED_SESSION", session_date=d, field="date", observed_value=d.isoformat(),
                        detail=f"{_non_session_reason(d, calendar)}; row {_row_content(row, prev_close_any)}"))
            if math.isfinite(close):
                prev_close_any = close
            continue
        if calendar.is_special_session(d):
            rec = calendar.reconciliation[d]
            add(Finding("SPECIAL_SESSION", session_date=d,
                        detail=f"D35 special session ({rec.evidence_grade}): {rec.note or rec.evidence}"[:500]))
        # field checks on a calendar session
        for c in PRICE_FIELDS:
            v = float(row[c])
            if not math.isfinite(v):
                add(Finding("MISSING_VALUE", session_date=d, field=c, observed_value=_fmt(v)))
            elif v <= 0:
                add(Finding("NONPOSITIVE_PRICE", session_date=d, field=c, observed_value=_fmt(v)))
        vol = float(row["volume"])
        if not math.isfinite(vol):
            add(Finding("MISSING_VALUE", session_date=d, field="volume", observed_value=_fmt(vol)))
        elif vol < 0 or vol != math.floor(vol):
            add(Finding("INVALID_VOLUME", session_date=d, field="volume", observed_value=_fmt(vol),
                        detail="negative or non-integer volume"))
        elif vol == 0:
            add(Finding("ZERO_VOLUME", session_date=d, field="volume", observed_value="0",
                        detail=("index volume; may not be meaningful" if instrument_type == "index" else None)))
        o, h, lo = float(row["open"]), float(row["high"]), float(row["low"])
        ohlc = np.array([o, h, lo, close])
        if np.isfinite(ohlc).all() and (ohlc > 0).all():
            viol = max(lo - min(o, close), max(o, close) - h, lo - h)
            if viol > 0:
                add(Finding("INVALID_OHLC", session_date=d, field="close",
                            observed_value=f"o={o!r} h={h!r} l={lo!r} c={close!r}",
                            detail=f"largest violation {viol:.6g} ({viol / close:.3e} of close)"))
        # jump check on consecutive session rows with a valid close
        if math.isfinite(close) and close > 0:
            if prev_valid is not None:
                pd_, pc = prev_valid
                ret = close / pc - 1.0
                if abs(ret) > jump_threshold:
                    if d in explanations:
                        res.explained_jumps.append(ExplainedJump(d, ret, explanations[d]))
                    else:
                        skipped = len(calendar.sessions(pd_, d)) - 2
                        add(Finding("LARGE_UNEXPLAINED_JUMP", session_date=d, field="close",
                                    observed_value=f"{ret:.6f}",
                                    detail=f"close {close!r} vs {pc!r} on {pd_}"
                                           + (f" ({skipped} session(s) without a valid close in between)"
                                              if skipped > 0 else "")
                                           + "; no recorded corporate action on this date"))
            prev_valid = (d, close)
            prev_close_any = close

    # missing sessions: calendar sessions from the first row to the calendar end with no row
    have = set(frame.index)
    start = max(res.first_row, calendar.start)
    expected = calendar.sessions(start, calendar.end) if start <= calendar.end else []
    res.n_expected_sessions = len(expected)
    for d in expected:
        if d not in have:
            notes = []
            if calendar.is_special_session(d):
                notes.append("D35 special session")
            if d in gaps:
                notes.append("no stock has a row on this session")
            add(Finding("MISSING_EXPECTED_SESSION", session_date=d, field="date",
                        detail="; ".join(notes) or None))
    return res


def explained_dates(df: pd.DataFrame, level_boundaries: Mapping[date, str]) -> dict[date, str]:
    """Dates whose large jump is explained by a recorded corporate action: split/bonus events in the
    download (``stock_splits`` != 0) and D43 level boundaries ({date: event text})."""
    out: dict[date, str] = {}
    if "stock_splits" in df.columns:
        s = df["stock_splits"]
        for d, k in s[(s.fillna(0) != 0)].items():
            out[d] = f"split/bonus in the download (ratio {float(k):g})"
    for d, text in level_boundaries.items():
        out[d] = f"{out[d]}; {text}" if d in out else text
    return out


# ---------------------------------------------------------------- recording (through db.py only)

def record_validation(conn, *, download_id: int, calendar_source_id: int, run_at: str,
                      validator_version: str, findings: Iterable[Finding]) -> int:
    """Insert one ``validation_run`` and all its anomalies in ONE transaction; returns ``run_id``.
    On any error nothing is written (append-only tables; a failed run leaves no partial record)."""
    with db.transaction(conn):
        run_id = db.insert_validation_run(conn, download_id=download_id, calendar_source_id=calendar_source_id,
                                          run_at=run_at, validator_version=validator_version)
        for f in findings:
            db.insert_anomaly(conn, run_id=run_id, code=f.code,
                              session_date=f.session_date.isoformat() if f.session_date else None,
                              field=f.field, observed_value=f.observed_value, action="flagged",
                              detail=f.detail)
    return run_id
