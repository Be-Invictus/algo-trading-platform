"""Corporate actions and reconstructed unadjusted prices (M1d; PLANNING section 6.2.4, D21).

Facts established in M1c (docs/data_sources.md section 2.3): with ``auto_adjust=False`` yfinance
1.8.0 serves OHLC that is split-adjusted (bonus issues appear as splits) and not
dividend-adjusted; ``adj_close`` is additionally dividend-adjusted only.

- ``split_adj``: served OHLC/volume, used for signals.
- ``unadj``: ``split_adj * F_t`` where ``F_t`` is the product of the split/bonus ratios ``k`` with an
  ex-date strictly after ``t``. Volume uses the inverse factor. Used for fills and the ledger.
- ``adj_close``: carried for validation only, never for P&L.

Precision: ratios are used exactly as served (float64); fractions are computed only to validate
and report them. Nothing is rounded, filled, repaired or written back to source data.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from fractions import Fraction

import numpy as np
import pandas as pd

# Real split/bonus ratios have small denominators (11/10, 4/3, 6/5, 3/2). A limit of 100 was too
# permissive (1.234567 matched 100/81), so 20 is used: tight enough to flag implausible ratios.
MAX_DENOMINATOR = 20
FRACTION_REL_TOL = 1e-4
# Split-like ratios used only to *flag* possible unrecorded events (never to change data).
CANDIDATE_RATIOS = tuple(Fraction(x) for x in ("6/5", "5/4", "4/3", "3/2", "2", "5/2", "3", "4", "5", "10"))
CANDIDATE_TOL = 0.02

PRICE_COLS = ("open", "high", "low", "close")


class CorporateActionError(ValueError):
    """Input that cannot be reconstructed safely (e.g. invalid ratio, unsorted index)."""


@dataclass(frozen=True)
class SplitEvent:
    ex_date: date
    ratio: float            # k = new shares per old share, exactly as served


def ratio_fraction(k: float) -> Fraction:
    """Closest simple fraction to ``k`` (denominator <= 20); raises if not within 1e-4 relative."""
    if not math.isfinite(k) or k <= 0:
        raise CorporateActionError(f"ratio must be finite and > 0, got {k!r}")
    fr = Fraction(k).limit_denominator(MAX_DENOMINATOR)
    if abs(float(fr) - k) / k > FRACTION_REL_TOL:
        raise CorporateActionError(f"ratio {k!r} is not close to a simple fraction (nearest {fr})")
    return fr


def _check_index(df: pd.DataFrame) -> None:
    idx = list(df.index)
    if any(not isinstance(d, date) for d in idx):
        raise CorporateActionError("index must be session dates")
    if idx != sorted(idx) or len(set(idx)) != len(idx):
        raise CorporateActionError("index must be sorted and free of duplicate dates")


def split_events(df: pd.DataFrame) -> list[SplitEvent]:
    """Split/bonus events from the served ``stock_splits`` column (non-zero, non-NaN values)."""
    _check_index(df)
    s = df["stock_splits"]
    out = []
    for d, k in s[(s != 0) & s.notna()].items():
        k = float(k)
        if not math.isfinite(k) or k <= 0 or k == 1.0:
            raise CorporateActionError(f"invalid split ratio {k!r} on {d}")
        out.append(SplitEvent(d, k))
    return out


@dataclass(frozen=True)
class RatioOverride:
    """A student-approved correction of a served split/bonus ratio (D42 rule 5, D43 decision 6)."""
    ticker: str
    ex_date: date
    served_ratio: float
    approved_ratio: float
    evidence: str
    approval: str


def load_ratio_overrides(path) -> list[RatioOverride]:
    """Load ``config/corporate_action_overrides.yaml``. Every entry needs NSE evidence and a recorded
    approval; the approved ratio must be a simple split/bonus fraction."""
    import yaml
    from pathlib import Path
    p = Path(path)
    raw = yaml.safe_load(p.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or set(raw) != {"ratio_overrides"}:
        raise CorporateActionError(f"{p}: expected a single key 'ratio_overrides'")
    out: list[RatioOverride] = []
    for e in raw["ratio_overrides"] or []:
        try:
            o = RatioOverride(str(e["ticker"]), date.fromisoformat(str(e["ex_date"])), float(e["served_ratio"]),
                              float(e["approved_ratio"]), str(e["evidence"]), str(e["approval"]))
        except (KeyError, TypeError, ValueError) as exc:
            raise CorporateActionError(f"{p}: malformed entry {e!r}: {exc}") from exc
        if not o.evidence.strip() or not o.approval.strip():
            raise CorporateActionError(f"{p}: {o.ticker} {o.ex_date}: evidence and approval are required")
        ratio_fraction(o.approved_ratio)
        if any(x.ticker == o.ticker and x.ex_date == o.ex_date for x in out):
            raise CorporateActionError(f"{p}: duplicate override {o.ticker} {o.ex_date}")
        out.append(o)
    return out


def apply_overrides(events: list[SplitEvent], overrides: list[RatioOverride], ticker: str) -> list[SplitEvent]:
    """Replace served ratios by approved ones. An override must match a served event exactly (same
    ex-date and served ratio); it can never create a new event."""
    mine = {o.ex_date: o for o in overrides if o.ticker == ticker}
    out = []
    for e in events:
        o = mine.pop(e.ex_date, None)
        if o is None:
            out.append(e)
            continue
        if e.ratio != o.served_ratio:
            raise CorporateActionError(f"{ticker} {e.ex_date}: served ratio {e.ratio!r} != override's served_ratio "
                                       f"{o.served_ratio!r}; not applied")
        out.append(SplitEvent(e.ex_date, o.approved_ratio))
    if mine:
        raise CorporateActionError(f"{ticker}: overrides without a served event: {sorted(mine)}")
    return out


def adjustment_factor(index: list[date] | pd.Index, events: list[SplitEvent]) -> np.ndarray:
    """``F_t``: product of ratios of events with ex-date strictly after ``t`` (exact float64 product)."""
    dates = np.array(list(index), dtype="datetime64[D]")
    f = np.ones(len(dates), dtype=np.float64)
    seen = set()
    for e in events:
        if e.ex_date in seen:
            raise CorporateActionError(f"duplicate event on {e.ex_date}")
        seen.add(e.ex_date)
        if not math.isfinite(e.ratio) or e.ratio <= 0:
            raise CorporateActionError(f"invalid ratio {e.ratio!r} on {e.ex_date}")
        f[dates < np.datetime64(e.ex_date, "D")] *= e.ratio
    return f


def reconstruct_unadjusted(df: pd.DataFrame, events: list[SplitEvent] | None = None) -> pd.DataFrame:
    """Return a NEW frame with ``split_adj_*``, ``factor_F``, ``unadj_*``, ``dividend_unadj`` columns.

    The input frame is not modified. NaNs stay NaN. ``dividend_unadj = dividends * F_t``
    (assumption D42: served dividends are on the split-adjusted share basis).
    """
    _check_index(df)
    ev = split_events(df) if events is None else events
    f = adjustment_factor(df.index, ev)
    out = pd.DataFrame(index=df.index.copy())
    for c in PRICE_COLS + ("volume",):
        out[f"split_adj_{c}"] = df[c].astype("float64")
    out["adj_close"] = df["adj_close"].astype("float64") if "adj_close" in df else np.nan
    out["dividends"] = df["dividends"].astype("float64")
    out["stock_splits"] = df["stock_splits"].astype("float64")
    out["factor_F"] = f
    for c in PRICE_COLS:
        out[f"unadj_{c}"] = out[f"split_adj_{c}"] * f
    out["unadj_volume"] = out["split_adj_volume"] / f
    out["dividend_unadj"] = out["dividends"] * f
    return out


def validate_split_events(df: pd.DataFrame, events: list[SplitEvent], *,
                          sessions: set[date] | None = None) -> list[dict]:
    """Per-event checks; returns one dict per event with check results (never raises for data issues).

    Checks: simple-fraction ratio; ex-date is a calendar session (if ``sessions`` given); there is a
    previous row; the split-adjusted close shows no ~1/k jump (i.e. history is adjusted).
    """
    out = []
    for e in events:
        rec = {"ex_date": e.ex_date, "ratio": e.ratio, "fraction": None, "issues": []}
        try:
            rec["fraction"] = str(ratio_fraction(e.ratio))
        except CorporateActionError as exc:
            rec["issues"].append(str(exc))
        if e.ratio < 1:
            rec["issues"].append("ratio < 1 (consolidation): not expected in this universe; review")
        if sessions is not None and e.ex_date not in sessions:
            rec["issues"].append("ex-date is not a calendar session")
        pos = df.index.get_loc(e.ex_date) if e.ex_date in df.index else None
        if pos is None:
            rec["issues"].append("ex-date not in the data")
        elif pos == 0:
            rec["issues"].append("ex-date is the first row: no pre-event data")
        else:
            prev, cur = df["close"].iloc[pos - 1], df["close"].iloc[pos]
            r = cur / prev
            rec["close_ratio"] = float(r)
            if not (abs(math.log(r)) < abs(math.log(r * e.ratio))):
                rec["issues"].append(f"close ratio {r:.4f} is nearer 1/k than 1: history may be unadjusted")
        out.append(rec)
    return out


def missing_split_candidates(df: pd.DataFrame, events: list[SplitEvent]) -> list[dict]:
    """Flag days whose close-to-close ratio is within 2% of 1/k for a split-like k, with no event.

    Flags only; reconstruction is never changed by this (D42 rule 5)."""
    _check_index(df)
    ev_dates = {e.ex_date for e in events}
    r = (df["close"] / df["close"].shift(1)).to_numpy()
    out = []
    for i, d in enumerate(df.index):
        if i == 0 or d in ev_dates or not np.isfinite(r[i]):
            continue
        for k in CANDIDATE_RATIOS:
            if abs(r[i] * float(k) - 1.0) < CANDIDATE_TOL:
                out.append({"date": d, "close_ratio": float(r[i]), "candidate_k": str(k)})
                break
    return out


def dividend_consistency(df: pd.DataFrame) -> pd.DataFrame:
    """For each served dividend, compare it with the dividend implied by the ``adj_close/close``
    step on the ex-date: ``D_implied = close_{t-1} * (1 - ratio_{t-1}/ratio_t)``.

    Returns columns: dividend, implied, rel_diff (NaN where not computable)."""
    _check_index(df)
    ratio = df["adj_close"] / df["close"]
    rows = []
    for i, (d, dv) in enumerate(df["dividends"].items()):
        if not (dv and np.isfinite(dv)):
            continue
        implied = np.nan
        if i > 0 and np.isfinite(ratio.iloc[i - 1]) and np.isfinite(ratio.iloc[i]) and ratio.iloc[i] != 0:
            implied = df["close"].iloc[i - 1] * (1.0 - ratio.iloc[i - 1] / ratio.iloc[i])
        rows.append((d, float(dv), float(implied),
                     float(implied / dv - 1.0) if np.isfinite(implied) and dv else np.nan))
    return pd.DataFrame(rows, columns=["ex_date", "dividend", "implied", "rel_diff"]).set_index("ex_date")
