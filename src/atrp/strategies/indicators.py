"""M2 indicators: SMA, Wilder RSI and Bollinger bands (D45, D50; parameters from ``config/strategies.yaml``).

Common rules:
- Input: one price Series (``signal_close``, D50 P5c) indexed by session; missing values are missing or unverified
  sessions (D50 C4). Indicators use **valid rows only**: a missing close is skipped (the window spans the valid
  observations around it), never forward-filled, never treated as 0. The output has the input index, with NaN at
  missing sessions and before the warm-up is complete (D45 M2-D4: warm-up is counted in valid closes).
- Non-missing prices must be finite and > 0; anything else is refused (never repaired).
- SMA and Bollinger use exact rational running sums over the exact binary values of the inputs, so each mean and
  variance is the correctly rounded exact value: deterministic, independent of how much earlier history is supplied,
  and exact on flat windows (mean == price, sigma == 0, D50 P5e).
- Wilder RSI (D45 M2-D2, D50 P5a/P5b): changes between consecutive valid closes; the first average gain and loss are
  the simple means of the first ``period`` changes (available at the ``period + 1``-th valid close); then
  ``avg = (avg_prev * (period - 1) + current) / period`` (alpha = 1/period). RSI = 100 * G / (G + L), with
  G = L = 0 -> 50 (D45 M2-D3; only when every change since the start of the series is zero) and L = 0 < G -> 100.

These functions compute values only; trading rules, readiness and positions are in the strategy rules (U3).
"""
from __future__ import annotations

import math
from fractions import Fraction

import numpy as np
import pandas as pd


class IndicatorInputError(ValueError):
    """Invalid indicator input or parameter (never silently corrected)."""


def _check_int(value: object, name: str, minimum: int) -> int:
    if type(value) is not int or value < minimum:
        raise IndicatorInputError(f"{name} must be an integer >= {minimum}, got {value!r}")
    return value


def _valid_prices(close: object) -> tuple[pd.Series, np.ndarray, np.ndarray]:
    """(series, positions of valid rows, valid values as float64). Refuses invalid input."""
    if not isinstance(close, pd.Series):
        raise IndicatorInputError(f"close must be a pandas Series, got {type(close).__name__}")
    if not close.index.is_unique or (len(close) > 1 and not close.index.is_monotonic_increasing):
        raise IndicatorInputError("close index (sessions) must be unique and strictly increasing")
    try:
        values = close.to_numpy(dtype="float64", na_value=np.nan)
    except (TypeError, ValueError) as exc:
        raise IndicatorInputError(f"close must be numeric: {exc}") from None
    valid = ~np.isnan(values)
    bad = valid & ~(np.isfinite(values) & (values > 0))
    if bad.any():
        raise IndicatorInputError(f"close must be finite and > 0 where present; invalid at positions "
                                  f"{np.flatnonzero(bad)[:5].tolist()}")
    pos = np.flatnonzero(valid)
    return close, pos, values[pos]


def _empty(close: pd.Series) -> np.ndarray:
    return np.full(len(close), np.nan, dtype="float64")


def sma(close: pd.Series, window: int) -> pd.Series:
    """Simple moving average of the last ``window`` valid closes (NaN until ``window`` valid closes exist)."""
    _check_int(window, "window", 1)
    close, pos, vals = _valid_prices(close)
    out = _empty(close)
    exact = [Fraction(float(v)) for v in vals]
    total = Fraction(0)
    for j, x in enumerate(exact):
        total += x
        if j >= window:
            total -= exact[j - window]
        if j >= window - 1:
            out[pos[j]] = float(total / window)
    return pd.Series(out, index=close.index, name=f"sma_{window}")


def bollinger(close: pd.Series, window: int, num_std: float, ddof: int = 0) -> pd.DataFrame:
    """Bollinger bands over the last ``window`` valid closes: columns ``middle`` (SMA), ``upper``, ``lower``.

    sigma = sqrt(sum((x - mean)^2) / (window - ddof)); D50 P2 fixes ddof = 0 (population).
    """
    _check_int(window, "window", 1)
    if type(ddof) is not int or ddof not in (0, 1) or window - ddof < 1:
        raise IndicatorInputError(f"ddof must be 0 or 1 and smaller than window, got {ddof!r}")
    if isinstance(num_std, bool) or not isinstance(num_std, (int, float)) or not math.isfinite(num_std) \
            or num_std < 0:
        raise IndicatorInputError(f"num_std must be a finite number >= 0, got {num_std!r}")
    close, pos, vals = _valid_prices(close)
    mid, up, low = _empty(close), _empty(close), _empty(close)
    exact = [Fraction(float(v)) for v in vals]
    s, q = Fraction(0), Fraction(0)
    for j, x in enumerate(exact):
        s += x
        q += x * x
        if j >= window:
            old = exact[j - window]
            s -= old
            q -= old * old
        if j >= window - 1:
            mean = s / window
            var = (q - s * s / window) / (window - ddof)      # exact; >= 0
            sd = math.sqrt(float(var))
            m = float(mean)
            mid[pos[j]], up[pos[j]], low[pos[j]] = m, m + num_std * sd, m - num_std * sd
    return pd.DataFrame({"middle": mid, "upper": up, "lower": low}, index=close.index)


def wilder_rsi(close: pd.Series, period: int, *, flat_value: float = 50.0, zero_loss_value: float = 100.0) -> pd.Series:
    """Wilder RSI on valid closes (NaN until ``period + 1`` valid closes exist). ``flat_value`` and
    ``zero_loss_value`` come from config (D45 M2-D3: 50; D50 P5b: 100)."""
    _check_int(period, "period", 1)
    for name, v in (("flat_value", flat_value), ("zero_loss_value", zero_loss_value)):
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= 100:
            raise IndicatorInputError(f"{name} must be a number in [0, 100], got {v!r}")
    close, pos, vals = _valid_prices(close)
    out = _empty(close)
    gains: list[float] = []
    losses: list[float] = []
    g = l = None
    for j in range(1, len(vals)):
        d = float(vals[j] - vals[j - 1])
        gain, loss = (d if d > 0 else 0.0), (-d if d < 0 else 0.0)
        if g is None:
            gains.append(gain)
            losses.append(loss)
            if len(gains) < period:
                continue
            g = float(sum((Fraction(x) for x in gains), Fraction(0)) / period)     # P5a: simple-mean seed
            l = float(sum((Fraction(x) for x in losses), Fraction(0)) / period)
        else:
            g = (g * (period - 1) + gain) / period                                  # alpha = 1/period
            l = (l * (period - 1) + loss) / period
        if g == 0.0 and l == 0.0:
            out[pos[j]] = flat_value
        elif l == 0.0:
            out[pos[j]] = zero_loss_value
        else:
            out[pos[j]] = 100.0 * g / (g + l)
    return pd.Series(out, index=close.index, name=f"rsi_{period}")
