"""Price-level verification against official NSE prices (D43, Option B with Option C fallback).

Terminology:
- ``recon``: M1d reconstructed-unadjusted close (Yahoo split-adjusted x F).
- ``g`` = official bhavcopy close / recon close. It is constant between Yahoo's hidden (unrecorded)
  adjustments, to ~1e-5, so a boundary is located by binary search over calendar sessions.

This module only measures and locates. Whether a period is *verified* also needs NSE primary
evidence of the corporate action at the boundary; that is recorded in
``config/price_level_reconciliation.yaml`` and enforced by :func:`load_level_reconciliation`.
"""
from __future__ import annotations

import bisect
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

MATCH_REL_TOL = 5e-4      # a probe "equals" a side constant if within 0.05% (constants agree to ~1e-5)


class PriceLevelError(ValueError):
    """Invalid input or reconciliation entry."""


def matches(g: float, target: float, tol: float = MATCH_REL_TOL) -> bool:
    return math.isfinite(g) and math.isfinite(target) and abs(g / target - 1.0) <= tol


@dataclass
class BoundaryResult:
    last_before: date          # last session with g == g_before
    first_after: date          # first session with g == g_after
    status: str                # 'located' | 'intermediate_value' | 'probe_failed' | 'probe_limit'
    probes: list[tuple[date, float | None]] = field(default_factory=list)
    detail: str = ""


def locate_boundary(sessions: Sequence[date], lo: date, hi: date, g_before: float, g_after: float,
                    probe: Callable[[date], float | None], *, max_probes: int = 16) -> BoundaryResult:
    """Binary search for the first session where ``g`` changes from ``g_before`` to ``g_after``.

    ``lo`` must have g == g_before and ``hi`` g == g_after (already observed). Each probe must equal
    one of the two constants; anything else stops the search (more than one boundary inside, or a
    data problem) and is reported, never interpolated.
    """
    s = list(sessions)
    if s != sorted(s):
        raise PriceLevelError("sessions must be sorted")
    if matches(g_before, g_after):
        raise PriceLevelError("g_before and g_after are equal: nothing to locate")
    try:
        i, j = s.index(lo), s.index(hi)
    except ValueError as exc:
        raise PriceLevelError(f"bracket ends must be calendar sessions: {exc}") from exc
    if i >= j:
        raise PriceLevelError("lo must be before hi")
    res = BoundaryResult(lo, hi, "located")
    while j - i > 1:
        if len(res.probes) >= max_probes:
            res.status, res.detail = "probe_limit", f"stopped after {max_probes} probes"
            break
        m = (i + j) // 2
        g = probe(s[m])
        res.probes.append((s[m], g))
        if g is None:
            res.status, res.detail = "probe_failed", f"no official price on {s[m]}"
            break
        if matches(g, g_before):
            i = m
        elif matches(g, g_after):
            j = m
        else:
            res.status, res.detail = "intermediate_value", f"g={g:.6f} on {s[m]} matches neither side"
            break
    res.last_before, res.first_after = s[i], s[j]
    return res


# ---------------------------------------------------------------- exclusion windows (D43 decision 2)

@dataclass(frozen=True)
class ExclusionWindow:
    ex_date: date                    # E
    exit_fill: date | None           # E-1: forced sale fills at this open (None if E is the first session)
    forced_decision: date | None     # E-2: target forced to 0 at this close (None at the start of data)
    stock_return_nan: date           # E: stock-level close-to-close return excluded (NaN)


def exclusion_window(sessions: Sequence[date], ex_date: date) -> ExclusionWindow:
    """Window for an event with ex-date E, using calendar sessions (holidays skipped).

    Decision at close E-2 -> target forced to 0 -> fill at open E-1; the strategy's own target at
    close E-1 fills at open E (allowed: price already ex-entitlement). Stock-level return on E is NaN.
    """
    s = list(sessions)
    k = bisect.bisect_left(s, ex_date)
    if k == len(s) or s[k] != ex_date:
        raise PriceLevelError(f"ex-date {ex_date} is not a calendar session")
    return ExclusionWindow(ex_date, s[k - 1] if k >= 1 else None, s[k - 2] if k >= 2 else None, ex_date)


# ---------------------------------------------------------------- reconciliation file

PERIOD_STATUS = ("verified", "excluded_unverified", "excluded_pending_approval")
EVENT_TYPES = ("demerger", "rights_issue", "split_or_bonus_ratio", "yahoo_data_error", "none")


@dataclass(frozen=True)
class LevelPeriod:
    ticker: str
    start: date | None          # None = from the first row
    end: date | None            # None = to the last row
    g: float                    # official / recon, measured
    status: str
    sample_dates: tuple[date, ...]
    out_of_sample_dates: tuple[date, ...]
    boundary_event: str         # event type of the boundary that ENDS this period ('none' for the last period)
    evidence: str
    note: str = ""


def load_level_reconciliation(path: Path | str) -> list[LevelPeriod]:
    """Load ``config/price_level_reconciliation.yaml`` and enforce the D43 verification rule:
    a 'verified' period needs >=3 sample dates with >=1 out-of-sample date, and (unless it is the
    final period) an evidenced boundary event."""
    p = Path(path)
    raw = yaml.safe_load(p.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or "periods" not in raw:
        raise PriceLevelError(f"{p}: expected key 'periods'")
    out = []
    for e in raw["periods"]:
        try:
            lp = LevelPeriod(
                ticker=str(e["ticker"]),
                start=date.fromisoformat(str(e["start"])) if e.get("start") else None,
                end=date.fromisoformat(str(e["end"])) if e.get("end") else None,
                g=float(e["g"]), status=str(e["status"]),
                sample_dates=tuple(date.fromisoformat(str(x)) for x in e.get("sample_dates") or []),
                out_of_sample_dates=tuple(date.fromisoformat(str(x)) for x in e.get("out_of_sample_dates") or []),
                boundary_event=str(e["boundary_event"]), evidence=str(e.get("evidence") or ""),
                note=str(e.get("note") or ""))
        except (KeyError, TypeError, ValueError) as exc:
            raise PriceLevelError(f"{p}: malformed entry {e!r}: {exc}") from exc
        if lp.status not in PERIOD_STATUS:
            raise PriceLevelError(f"{p}: {lp.ticker}: status must be one of {PERIOD_STATUS}")
        if lp.boundary_event not in EVENT_TYPES:
            raise PriceLevelError(f"{p}: {lp.ticker}: boundary_event must be one of {EVENT_TYPES}")
        if not (lp.g > 0 and math.isfinite(lp.g)):
            raise PriceLevelError(f"{p}: {lp.ticker}: g must be finite and > 0")
        if lp.start and lp.end and lp.start > lp.end:
            raise PriceLevelError(f"{p}: {lp.ticker}: start after end")
        if lp.status == "verified":
            if len(lp.sample_dates) < 3 or not lp.out_of_sample_dates:
                raise PriceLevelError(f"{p}: {lp.ticker} {lp.start}..{lp.end}: verified needs >=3 sample dates "
                                      "and >=1 out-of-sample date")
            if not set(lp.out_of_sample_dates) <= set(lp.sample_dates):
                raise PriceLevelError(f"{p}: {lp.ticker}: out-of-sample dates must be among the sample dates")
            if lp.boundary_event != "none" and not lp.evidence.strip():
                raise PriceLevelError(f"{p}: {lp.ticker} {lp.start}..{lp.end}: verified period ending at an "
                                      "event needs evidence")
        out.append(lp)
    by_t: dict[str, list[LevelPeriod]] = {}
    for lp in out:
        by_t.setdefault(lp.ticker, []).append(lp)
    for t, ps in by_t.items():
        for a, b in zip(ps, ps[1:]):
            if a.end is None or b.start is None or a.end >= b.start:
                raise PriceLevelError(f"{p}: {t}: periods must be ordered and non-overlapping")
    return out


def build_series(recon: pd.DataFrame, periods: Sequence[LevelPeriod], *,
                 rebuild_signal_from_exec: bool = False) -> pd.DataFrame:
    """Return a NEW frame with separate ``signal_*`` and ``exec_*`` columns plus ``verified``.

    - exec_{open,high,low,close} = unadj_* x g in verified periods; NaN elsewhere (never inferred).
    - exec_volume = unadj_volume / g (traded value unchanged).
    - signal_* = Yahoo split-adjusted prices in verified periods (indicators only), NaN elsewhere.
      With ``rebuild_signal_from_exec`` (TRENT), signal = exec / F instead.
    - Instruments without any period entry are treated as one verified period with g = 1 only if
      the caller passes such a period explicitly; nothing is assumed here.
    """
    idx = recon.index
    g = np.full(len(idx), np.nan)
    ok = np.zeros(len(idx), dtype=bool)
    d = np.array(list(idx), dtype="datetime64[D]")
    for lp in periods:
        m = np.ones(len(idx), dtype=bool)
        if lp.start is not None:
            m &= d >= np.datetime64(lp.start, "D")
        if lp.end is not None:
            m &= d <= np.datetime64(lp.end, "D")
        if lp.status == "verified":
            g[m] = lp.g
            ok[m] = True
    out = pd.DataFrame(index=idx.copy())
    for c in ("open", "high", "low", "close"):
        out[f"exec_{c}"] = np.where(ok, recon[f"unadj_{c}"].to_numpy() * g, np.nan)
        if rebuild_signal_from_exec:
            out[f"signal_{c}"] = np.where(ok, out[f"exec_{c}"].to_numpy() / recon["factor_F"].to_numpy(), np.nan)
        else:
            out[f"signal_{c}"] = np.where(ok, recon[f"split_adj_{c}"].to_numpy(), np.nan)
    out["exec_volume"] = np.where(ok, recon["unadj_volume"].to_numpy() / g, np.nan)
    out["signal_volume"] = np.where(ok, recon["split_adj_volume"].to_numpy(), np.nan)
    out["factor_F"] = recon["factor_F"].to_numpy()
    out["level_g"] = g
    out["verified"] = ok
    return out
