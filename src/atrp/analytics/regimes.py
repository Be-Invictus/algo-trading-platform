"""Primary market-regime classifier (PLANNING §6.5, D16) and its strict config loader (``config/regimes.yaml``).

Primary rule (trailing, unsmoothed; every label computable in real time at close t):
- ``R126`` = close_t / close_(t-126) - 1, where both are valid index closes and t-126 is the 126th valid close
  before t; ``MA200`` = simple mean of the last 200 valid closes up to and including t (``indicators.sma``).
- **bull**: R126 > +threshold and close > MA200; **bear**: R126 < -threshold and close < MA200;
  **sideways**: every other labelled session (comparisons strict; ties are sideways).

Input contract (same conventions as the M2 indicators, D44 M3-4 / M3-5, D50 C4):
- one ``pd.Series`` of index closes indexed by TradingCalendar sessions (unique, strictly increasing); a missing
  close is NaN; non-session rows must already be removed by the caller (D35);
- windows count **valid closes only**; nothing is forward-filled; a session with a missing close gets no label
  (``None``); before both windows are complete the label is ``None`` (warm-up counted in valid closes).

Labels come from one classifier run and are reused everywhere (CLAUDE.md). Robustness variants (R1 thresholds,
R2 ``smoothed_retro``) are Should-have and are not implemented here.
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml

from atrp.common.config import PROJECT_ROOT, ConfigError, _UniqueKeySafeLoader, file_sha256
from atrp.strategies.indicators import IndicatorInputError, _valid_prices, sma

DEFAULT_REGIMES_PATH = PROJECT_ROOT / "config" / "regimes.yaml"
SCHEMA_VERSION = 1
BULL, BEAR, SIDEWAYS = "bull", "bear", "sideways"
LABELS = (BULL, BEAR, SIDEWAYS)
CODES = {BULL: 1.0, SIDEWAYS: 0.0, BEAR: -1.0}           # numeric view for the integrity harness

_TOP_KEYS = {"schema_version", "index", "price_input", "label_start", "missing_close", "primary"}
_RULE_KEYS = {"name", "return_window_sessions", "ma_window_sessions", "bull_return_above", "bear_return_below",
              "comparison", "smoothing"}
_FIXED_TOP = {"price_input": "close", "missing_close": "unlabelled_valid_closes_only"}
_FIXED_RULE = {"name": "primary", "comparison": "strict", "smoothing": "none"}


class RegimeInputError(ValueError):
    """Invalid classifier input (never silently corrected)."""


@dataclass(frozen=True)
class RegimeRule:
    name: str
    return_window: int          # sessions (valid closes) for R126
    ma_window: int              # valid closes for MA200
    bull_return_above: float    # strict: R > this
    bear_return_below: float    # strict: R < this

    def __post_init__(self) -> None:
        for n in ("return_window", "ma_window"):
            v = getattr(self, n)
            if type(v) is not int or v < 1:
                raise RegimeInputError(f"{n} must be an integer >= 1, got {v!r}")
        for n in ("bull_return_above", "bear_return_below"):
            v = getattr(self, n)
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
                raise RegimeInputError(f"{n} must be a finite number, got {v!r}")
        if not self.bear_return_below < 0 < self.bull_return_above:
            raise RegimeInputError("thresholds must satisfy bear_return_below < 0 < bull_return_above")


@dataclass(frozen=True)
class RegimesConfig:
    path: Path
    sha256: str
    schema_version: int
    index: str
    price_input: str
    label_start: date
    missing_close: str
    primary: RegimeRule


def _keys(raw: Mapping[str, Any], expected: set[str], where: str) -> None:
    missing, unknown = sorted(expected - set(raw)), sorted(set(raw) - expected)
    if missing:
        raise ConfigError(f"{where}: missing required key(s) {missing}")
    if unknown:
        raise ConfigError(f"{where}: unknown key(s) {unknown}")


def load_regimes_config(path: Path | str | None = None) -> RegimesConfig:
    """Strictly load ``config/regimes.yaml``: exact keys, no defaults, no coercion, fixed semantics."""
    p = Path(path) if path is not None else DEFAULT_REGIMES_PATH
    if not p.is_file():
        raise ConfigError(f"regimes config not found: {p}")
    try:
        raw = yaml.load(p.read_text(encoding="utf-8"), Loader=_UniqueKeySafeLoader)
    except yaml.YAMLError as exc:
        raise ConfigError(f"{p.name}: invalid YAML: {exc}") from None
    if not isinstance(raw, dict):
        raise ConfigError(f"{p.name}: top level must be a mapping")
    _keys(raw, _TOP_KEYS, p.name)
    if type(raw["schema_version"]) is not int or raw["schema_version"] != SCHEMA_VERSION:
        raise ConfigError(f"{p.name}: schema_version must be {SCHEMA_VERSION}")
    if not isinstance(raw["index"], str) or not raw["index"].strip():
        raise ConfigError(f"{p.name}: index must be a non-empty string")
    for k, v in _FIXED_TOP.items():
        if raw[k] != v or type(raw[k]) is not str:
            raise ConfigError(f"{p.name}: {k} = {raw[k]!r} is not supported; the only implemented value is {v!r}")
    if type(raw["label_start"]) is not date:
        raise ConfigError(f"{p.name}: label_start must be a date (YYYY-MM-DD)")
    r = raw["primary"]
    if not isinstance(r, dict):
        raise ConfigError(f"{p.name}: primary must be a mapping")
    _keys(r, _RULE_KEYS, f"{p.name}: primary")
    for k, v in _FIXED_RULE.items():
        if r[k] != v or type(r[k]) is not str:
            raise ConfigError(f"{p.name}: primary.{k} = {r[k]!r} is not supported; the only implemented value is {v!r}")
    for k in ("return_window_sessions", "ma_window_sessions"):
        if type(r[k]) is not int or r[k] < 1:
            raise ConfigError(f"{p.name}: primary.{k} must be an integer >= 1, got {r[k]!r}")
    for k in ("bull_return_above", "bear_return_below"):
        if type(r[k]) is not float or not math.isfinite(r[k]):
            raise ConfigError(f"{p.name}: primary.{k} must be a finite float, got {r[k]!r}")
    try:
        rule = RegimeRule(r["name"], r["return_window_sessions"], r["ma_window_sessions"], r["bull_return_above"],
                          r["bear_return_below"])
    except RegimeInputError as exc:
        raise ConfigError(f"{p.name}: primary: {exc}") from None
    return RegimesConfig(p, file_sha256(p), raw["schema_version"], raw["index"], raw["price_input"],
                         raw["label_start"], raw["missing_close"], rule)


class RegimeClassifier:
    """Trailing, unsmoothed regime labels from index closes (PLANNING §6.5)."""

    def __init__(self, rule: RegimeRule):
        if not isinstance(rule, RegimeRule):
            raise RegimeInputError("rule must be a RegimeRule")
        self.rule = rule

    def features(self, close: pd.Series) -> pd.DataFrame:
        """Columns ``close``, ``trailing_return``, ``ma`` (NaN where missing or before the windows fill)."""
        try:
            close, pos, vals = _valid_prices(close)
        except IndicatorInputError as exc:
            raise RegimeInputError(str(exc)) from None
        n = self.rule.return_window
        ret = np.full(len(close), np.nan, dtype="float64")
        for j in range(n, len(vals)):
            ret[pos[j]] = vals[j] / vals[j - n] - 1.0
        ma = sma(close, self.rule.ma_window).to_numpy(dtype="float64")
        return pd.DataFrame({"close": close.to_numpy(dtype="float64", na_value=np.nan), "trailing_return": ret,
                             "ma": ma}, index=close.index)

    def classify(self, close: pd.Series) -> pd.Series:
        """Labels ``bull`` / ``bear`` / ``sideways``; ``None`` where the close is missing or warm-up is incomplete."""
        f = self.features(close)
        out: list[str | None] = []
        r = self.rule
        for c, ret, ma in zip(f["close"].to_numpy(), f["trailing_return"].to_numpy(), f["ma"].to_numpy()):
            if math.isnan(c) or math.isnan(ret) or math.isnan(ma):
                out.append(None)
            elif ret > r.bull_return_above and c > ma:
                out.append(BULL)
            elif ret < r.bear_return_below and c < ma:
                out.append(BEAR)
            else:
                out.append(SIDEWAYS)
        return pd.Series(out, index=f.index, dtype="object", name=f"regime_{r.name}")

    def codes(self, close: pd.Series) -> pd.Series:
        """Numeric view (bull 1, sideways 0, bear -1, NaN unlabelled) for the signal-integrity harness."""
        lab = self.classify(close)
        return pd.Series([CODES[x] if x is not None else np.nan for x in lab], index=lab.index, dtype="float64")


def episodes(labels: pd.Series) -> pd.DataFrame:
    """Maximal runs of the same label over consecutive **labelled** sessions.

    An unlabelled session (``None``) ends the current run; it is never bridged or filled. Columns: ``regime``,
    ``start``, ``end``, ``sessions``.
    """
    rows, cur, start, prev, count = [], None, None, None, 0
    for d, lab in labels.items():
        if lab is not None and lab not in LABELS:
            raise RegimeInputError(f"unknown label {lab!r} at {d}")
        if lab is not None and lab == cur:
            prev, count = d, count + 1
            continue
        if cur is not None:
            rows.append((cur, start, prev, count))
        cur, start, prev, count = (lab, d, d, 1) if lab is not None else (None, None, None, 0)
    if cur is not None:
        rows.append((cur, start, prev, count))
    return pd.DataFrame(rows, columns=["regime", "start", "end", "sessions"])


def distribution(labels: pd.Series) -> pd.DataFrame:
    """Per regime: labelled sessions, share of labelled sessions, episodes, median / min / max episode length,
    and episodes shorter than 20 sessions (reported as a fact; no smoothing is applied)."""
    ep = episodes(labels)
    lab = labels[labels.notna()]
    total = len(lab)
    rows = []
    for r in LABELS:
        e = ep[ep["regime"] == r]["sessions"]
        n = int((lab == r).sum())
        rows.append({"regime": r, "sessions": n, "share": (n / total) if total else float("nan"),
                     "episodes": int(len(e)), "median_episode_sessions": float(e.median()) if len(e) else float("nan"),
                     "min_episode_sessions": int(e.min()) if len(e) else 0,
                     "max_episode_sessions": int(e.max()) if len(e) else 0,
                     "episodes_under_20_sessions": int((e < 20).sum())})
    return pd.DataFrame(rows)
