"""M4 T2: regime slicing of an M3 run with the frozen primary labels (PLANNING §6.5, §6.6.1; G3 owner definitions).

Descriptive attribution only (§6.6.6 (5)): the return over interval t (close t-1 -> close t) is assigned to the regime
label of session t. Rules (G3):

- labels come from one classifier run (the frozen S3 artifact); the manifest, its config SHA-256 (must equal the
  current frozen ``config/regimes.yaml``), the label file's SHA-256 and the variant are verified before use;
- the label file's dates are converted explicitly to ``datetime.date``; duplicates, unsorted dates, time components
  and unexpected value types are refused (fail closed);
- return sessions before ``label_start`` (2015-01-01) are ignored; the first session of a run has no return;
- a return session without a label row raises; a missing label (NaN) is ``unlabelled``: counted, never filled,
  interpolated or given metrics;
- stale-mark zero returns are ordinary returns and stay in their cell;
- switch days (attribution limitation): denominator = labelled return sessions; numerator = those whose previous
  session is labelled (on or after ``label_start``) with a different label.
"""
from __future__ import annotations

import json
import math
from collections import Counter
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Sequence

import pandas as pd

from atrp.analytics.metrics import CellMetrics, cell_metrics
from atrp.analytics.regimes import LABELS, RegimesConfig
from atrp.backtest.engine import BacktestResult
from atrp.common.config import PROJECT_ROOT, file_sha256

UNLABELLED = "unlabelled"


class RegimeSliceError(ValueError):
    """A label artifact or alignment problem. Never repaired silently."""


@dataclass(frozen=True)
class RegimeLabels:
    labels: pd.Series                # index datetime.date (unique, increasing); values 'bull'/'bear'/'sideways'/None
    variant: str
    label_start: date
    manifest: str                    # project-relative path
    manifest_sha256: str
    labels_file: str
    labels_sha256: str
    config_sha256: str


@dataclass(frozen=True)
class RegimeSlice:
    counts: dict[str, int]           # return sessions per regime, including 'unlabelled'
    cells: dict[str, CellMetrics]    # bull / bear / sideways only (unlabelled gets no metrics)
    switch_days: int
    labelled_return_sessions: int
    ignored_before_label_start: int


def _rel(p: Path, root: Path) -> str:
    try:
        return p.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return p.as_posix()


def load_labels(manifest_path: Path | str, config: RegimesConfig, *, variant: str = "primary",
                expected_labels_sha256: str | None = None, root: Path | None = None) -> RegimeLabels:
    """Load a regime label artifact after verifying manifest, config and file hashes and the variant."""
    root = root or PROJECT_ROOT
    mp = Path(manifest_path)
    mp = mp if mp.is_absolute() else root / mp
    if not mp.is_file():
        raise RegimeSliceError(f"regime manifest not found: {mp}")
    man = json.loads(mp.read_text(encoding="utf-8"))
    cfg = man.get("config") if isinstance(man, dict) else None
    if not isinstance(cfg, dict) or cfg.get("sha256") != config.sha256:
        raise RegimeSliceError("regime manifest config SHA-256 differs from the frozen config/regimes.yaml")
    rule = cfg.get("rule") if isinstance(cfg.get("rule"), dict) else {}
    if rule.get("name") != variant or config.primary.name != variant:
        raise RegimeSliceError(f"label artifact variant {rule.get('name')!r} is not the requested {variant!r}")
    if str(cfg.get("label_start")) != config.label_start.isoformat():
        raise RegimeSliceError("manifest label_start differs from the frozen config")
    outs = [o for o in man.get("outputs", []) if isinstance(o, dict) and str(o.get("path", "")).endswith(".parquet")]
    if len(outs) != 1 or not isinstance(outs[0].get("sha256"), str):
        raise RegimeSliceError("regime manifest must list exactly one hash-bound Parquet output")
    lp = root / outs[0]["path"]
    if not lp.is_file():
        raise RegimeSliceError(f"label file not found: {lp}")
    sha = file_sha256(lp)
    if sha != outs[0]["sha256"]:
        raise RegimeSliceError("label file SHA-256 differs from the manifest")
    if expected_labels_sha256 is not None and sha != expected_labels_sha256:
        raise RegimeSliceError("label file SHA-256 differs from the expected (pinned) value")
    return RegimeLabels(parse_label_frame(pd.read_parquet(lp)), variant, config.label_start, _rel(mp, root),
                        file_sha256(mp), _rel(lp, root), sha, config.sha256)


def _is_missing(v: object) -> bool:
    return v is None or v is pd.NA or (isinstance(v, float) and math.isnan(v))


def parse_label_frame(df: pd.DataFrame) -> pd.Series:
    """``session_date`` (tz-naive datetime64, midnight) + ``regime`` (str or missing) -> Series of str/None by date."""
    if not {"session_date", "regime"} <= set(df.columns):
        raise RegimeSliceError("label frame needs columns 'session_date' and 'regime'")
    col = df["session_date"]
    if not str(col.dtype).startswith("datetime64") or col.dt.tz is not None:
        raise RegimeSliceError(f"session_date must be tz-naive datetime64, got {col.dtype}")
    if col.isna().any() or not (col.dt.normalize() == col).all():
        raise RegimeSliceError("session_date has missing values or a time component")
    idx = pd.Index([ts.date() for ts in col], dtype=object, name="session_date")
    if not idx.is_unique:
        raise RegimeSliceError("duplicate label dates")
    if not idx.is_monotonic_increasing:
        raise RegimeSliceError("label dates are not sorted")
    raw = df["regime"].tolist()
    bad = [v for v in raw if not (isinstance(v, str) or _is_missing(v))]
    if bad:
        raise RegimeSliceError(f"unexpected label value types: {bad[:3]!r}")
    vals = [v if isinstance(v, str) else None for v in raw]
    unknown = {v for v in vals if v is not None} - set(LABELS)
    if unknown:
        raise RegimeSliceError(f"unknown regime labels: {sorted(unknown)}")
    return pd.Series(vals, index=idx, dtype=object, name="regime")


def _check_sessions(sessions: Sequence[date]) -> list[date]:
    s = list(sessions)
    if any(type(d) is not date for d in s):
        raise RegimeSliceError("run sessions must be datetime.date values")
    if any(a >= b for a, b in zip(s, s[1:])):
        raise RegimeSliceError("run sessions must be unique and strictly increasing")
    return s


def attribute(sessions: Sequence[date], labels: RegimeLabels) -> pd.Series:
    """Regime of each return session (sessions[1:], on or after label_start): label t, or 'unlabelled'."""
    s = _check_sessions(sessions)
    ret = [d for d in s[1:] if d >= labels.label_start]
    missing = [d for d in ret if d not in labels.labels.index]
    if missing:
        raise RegimeSliceError(f"no label row for return sessions {missing[:5]} (label coverage)")
    vals = [labels.labels.loc[d] for d in ret]
    return pd.Series([v if v is not None else UNLABELLED for v in vals], index=pd.Index(ret, dtype=object),
                     dtype=object, name="regime")


def switch_days(sessions: Sequence[date], labels: RegimeLabels) -> tuple[int, int]:
    """(numerator, denominator) of switch-day returns: label t != label t-1, both labelled."""
    s = _check_sessions(sessions)
    lab = labels.labels

    def label(d: date) -> str | None:
        if d < labels.label_start:
            return None                                   # labels before label_start are ignored
        if d not in lab.index:
            raise RegimeSliceError(f"no label row for {d}")
        return lab.loc[d]

    den = num = 0
    for i in range(1, len(s)):
        if s[i] < labels.label_start:
            continue
        cur = label(s[i])
        if cur is None:
            continue
        den += 1
        prev = label(s[i - 1])
        num += prev is not None and prev != cur
    return num, den


def regime_slice(result: BacktestResult, labels: RegimeLabels, rf_daily: float, sessions_per_year: int) -> RegimeSlice:
    """Return-session counts per regime, Sharpe/Sortino/exposure per labelled regime, and switch days."""
    if result.identifiers.regime_variant != labels.variant:
        raise RegimeSliceError(f"run regime_variant {result.identifiers.regime_variant!r} != labels {labels.variant!r}")
    sessions = list(result.equity.index)
    att = attribute(sessions, labels)
    counts = Counter(att.tolist())
    cells = {r: cell_metrics(result, list(att.index[att == r]), rf_daily, sessions_per_year) for r in LABELS}
    num, den = switch_days(sessions, labels)
    ignored = sum(1 for d in sessions[1:] if d < labels.label_start)
    return RegimeSlice({r: int(counts.get(r, 0)) for r in (*LABELS, UNLABELLED)}, cells, num, den, ignored)
