"""Trading calendar (D35, option d): exchange_calendars XBOM + documented NSE cross-check.

- **Reference:** the XBOM (BSE) calendar from ``exchange_calendars`` (version recorded in the
  ``data_source`` name). BSE and NSE equity holidays normally coincide, but this is checked.
- **Cross-check:** every date where XBOM and the downloaded data disagree is listed in
  ``config/calendar_reconciliation.yaml`` with its resolution and evidence. XBOM in 4.13.2 has
  no special sessions (Budget Saturdays, Muhurat trading), so such sessions appear here.
- **Never silent:** a reconciliation entry changes the calendar only if it is resolved with
  evidence. ``unresolved`` entries leave XBOM unchanged and are reported as open.
- The data-derived consensus is a *check*, never a replacement calendar.
"""
from __future__ import annotations

import bisect
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pandas as pd
import yaml

CALENDAR_CODE = "XBOM"
# A date counts as "traded" in the data if at least this share of the stocks listed at the time
# have a row with a valid close. Used only to find disagreements for review (D35).
CONSENSUS_THRESHOLD = 0.5

RESOLUTIONS = {
    "special_session": "NSE traded on a date XBOM marks closed (e.g. Muhurat, Budget Saturday)",
    "regular_session": "NSE traded normally on a date XBOM marks closed (BSE/NSE difference or XBOM error)",
    "holiday": "NSE was closed on a date XBOM marks as a session",
    "xbom_confirmed": "XBOM is right; the data disagrees (placeholder or missing rows); no calendar change",
    "unresolved": "not confirmed within the time box; XBOM kept, date reported as open",
}
_ADDS = {"special_session", "regular_session"}
_CHANGES = _ADDS | {"holiday"}
ORIGINS = ("data_disagreement", "nse_check")
EVIDENCE_GRADES = ("nse_primary", "secondary", "data_pattern", "none")


class CalendarError(ValueError):
    """Calendar construction or reconciliation file is invalid."""


def xbom_source_name(library_version: str) -> str:
    """``data_source.name`` for the calendar, including the library version (provenance)."""
    return f"exchange_calendars {library_version} XBOM (BSE) calendar"


def xbom_sessions(start: date, end: date) -> tuple[list[date], str]:
    """XBOM sessions in ``start..end`` (inclusive) as dates, and the library version."""
    import warnings

    import exchange_calendars as xcals
    with warnings.catch_warnings():
        # exchange_calendars 4.13.2 triggers a pandas 3.1 deprecation warning internally (recorded
        # in docs/environment.md); it does not affect the returned sessions.
        warnings.simplefilter("ignore", category=FutureWarning)
        warnings.simplefilter("ignore", category=DeprecationWarning)
        try:
            from pandas.errors import Pandas4Warning  # pandas >= 3.1
            warnings.simplefilter("ignore", category=Pandas4Warning)
        except ImportError:  # pragma: no cover
            pass
        cal = xcals.get_calendar(CALENDAR_CODE, start=start.isoformat(), end=end.isoformat())
        sessions = cal.sessions_in_range(start.isoformat(), end.isoformat())
    return [ts.date() for ts in sessions], xcals.__version__


@dataclass(frozen=True)
class Reconciliation:
    date: date
    xbom: str                 # 'session' | 'closed'
    data_consensus: str       # human-readable summary, e.g. '43/43 stocks traded'
    resolution: str           # one of RESOLUTIONS
    evidence: str             # NSE circular / source; required unless unresolved
    origin: str = "data_disagreement"   # or 'nse_check': found in NSE sources, not a data disagreement
    evidence_grade: str = "none"        # one of EVIDENCE_GRADES
    note: str = ""


def load_reconciliation(path: Path | str) -> list[Reconciliation]:
    """Load and validate ``config/calendar_reconciliation.yaml``."""
    p = Path(path)
    if not p.is_file():
        raise CalendarError(f"reconciliation file not found: {p}")
    raw = yaml.safe_load(p.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or set(raw) != {"calendar", "entries"}:
        raise CalendarError(f"{p}: expected keys ['calendar', 'entries']")
    if raw["calendar"] != CALENDAR_CODE:
        raise CalendarError(f"{p}: calendar must be {CALENDAR_CODE!r}")
    out: list[Reconciliation] = []
    seen: set[date] = set()
    for e in raw["entries"] or []:
        try:
            r = Reconciliation(date=date.fromisoformat(str(e["date"])), xbom=e["xbom"],
                               data_consensus=str(e["data_consensus"]), resolution=e["resolution"],
                               evidence=str(e.get("evidence") or ""), origin=e["origin"],
                               evidence_grade=e["evidence_grade"], note=str(e.get("note") or ""))
        except (KeyError, TypeError, ValueError) as exc:
            raise CalendarError(f"{p}: malformed entry {e!r}: {exc}") from exc
        if r.date in seen:
            raise CalendarError(f"{p}: duplicate entry for {r.date}")
        seen.add(r.date)
        if r.xbom not in ("session", "closed"):
            raise CalendarError(f"{p}: {r.date}: xbom must be 'session' or 'closed'")
        if r.resolution not in RESOLUTIONS:
            raise CalendarError(f"{p}: {r.date}: resolution must be one of {sorted(RESOLUTIONS)}")
        if r.resolution in _ADDS and r.xbom != "closed":
            raise CalendarError(f"{p}: {r.date}: '{r.resolution}' only applies to dates XBOM marks closed")
        if r.resolution == "holiday" and r.xbom != "session":
            raise CalendarError(f"{p}: {r.date}: 'holiday' only applies to dates XBOM marks as a session")
        if r.origin not in ORIGINS:
            raise CalendarError(f"{p}: {r.date}: origin must be one of {list(ORIGINS)}")
        if r.evidence_grade not in EVIDENCE_GRADES:
            raise CalendarError(f"{p}: {r.date}: evidence_grade must be one of {list(EVIDENCE_GRADES)}")
        if r.resolution != "unresolved" and (not r.evidence.strip() or r.evidence_grade == "none"):
            raise CalendarError(f"{p}: {r.date}: resolution '{r.resolution}' needs evidence")
        if r.resolution in _CHANGES and r.evidence_grade != "nse_primary":
            raise CalendarError(f"{p}: {r.date}: '{r.resolution}' changes the calendar and needs an NSE "
                                f"primary source (evidence_grade 'nse_primary'), got {r.evidence_grade!r}")
        out.append(r)
    return out


class TradingCalendar:
    """Expected NSE sessions = XBOM sessions, changed only by evidenced reconciliation entries."""

    def __init__(self, base_sessions: Iterable[date], reconciliation: Iterable[Reconciliation],
                 *, start: date, end: date):
        base = set(base_sessions)
        if any(d < start or d > end for d in base):
            raise CalendarError("base sessions outside the calendar range")
        self.start, self.end = start, end
        self.reconciliation = {r.date: r for r in reconciliation}
        for r in self.reconciliation.values():
            in_base = r.date in base
            if (r.xbom == "session") != in_base:
                raise CalendarError(f"{r.date}: entry says XBOM {r.xbom!r} but XBOM has "
                                    f"{'a session' if in_base else 'no session'}")
        self.special_sessions = {d for d, r in self.reconciliation.items() if r.resolution == "special_session"}
        added = {d for d, r in self.reconciliation.items() if r.resolution in _ADDS}
        removed = {d for d, r in self.reconciliation.items() if r.resolution == "holiday"}
        self._sessions = sorted((base | added) - removed)
        self.open_items = sorted(d for d, r in self.reconciliation.items() if r.resolution == "unresolved")

    def sessions(self, start: date, end: date) -> list[date]:
        self._check(start)
        self._check(end)
        lo = bisect.bisect_left(self._sessions, start)
        hi = bisect.bisect_right(self._sessions, end)
        return self._sessions[lo:hi]

    def is_session(self, d: date) -> bool:
        self._check(d)
        i = bisect.bisect_left(self._sessions, d)
        return i < len(self._sessions) and self._sessions[i] == d

    def next_session(self, d: date) -> date:
        """First session strictly after ``d``."""
        self._check(d)
        i = bisect.bisect_right(self._sessions, d)
        if i == len(self._sessions):
            raise CalendarError(f"no session after {d} within the calendar range (ends {self.end})")
        return self._sessions[i]

    def is_special_session(self, d: date) -> bool:
        return d in self.special_sessions

    def _check(self, d: date) -> None:
        if d < self.start or d > self.end:
            raise CalendarError(f"{d} is outside the calendar range {self.start}..{self.end}")


def data_consensus(frames: Mapping[str, pd.DataFrame]) -> pd.DataFrame:
    """Per date: how many stocks have a valid close, out of those listed then (first..last row).

    Frames are indexed by session date with a ``close`` column. Returns columns
    ``n_valid``, ``n_listed``, ``share`` indexed by date (sorted).
    """
    spans, valid = [], []
    for df in frames.values():
        if df.empty:
            continue
        idx = list(df.index)
        spans.append((min(idx), max(idx)))
        valid.append(set(df.index[df["close"].notna()]))
    dates = sorted(set().union(*[set(f.index) for f in frames.values() if not f.empty]))
    rows = []
    for d in dates:
        n_listed = sum(1 for a, b in spans if a <= d <= b)
        n_valid = sum(1 for v in valid if d in v)
        rows.append((d, n_valid, n_listed, n_valid / n_listed if n_listed else 0.0))
    return pd.DataFrame(rows, columns=["date", "n_valid", "n_listed", "share"]).set_index("date")


def disagreements(xbom: Iterable[date], consensus: pd.DataFrame, *, start: date, end: date,
                  threshold: float = CONSENSUS_THRESHOLD) -> list[tuple[date, str, str]]:
    """Dates where XBOM and the data consensus disagree: (date, xbom, consensus summary).

    - XBOM session but < threshold of listed stocks traded (or no rows at all);
    - XBOM closed but >= threshold of listed stocks traded.
    """
    xb = {d for d in xbom if start <= d <= end}
    out = []
    for d in sorted(xb | {d for d in consensus.index if start <= d <= end}):
        if d in consensus.index:
            r = consensus.loc[d]
            traded = r["share"] >= threshold
            summary = f"{int(r['n_valid'])}/{int(r['n_listed'])} stocks with a valid close"
        else:
            traded, summary = False, "no rows for any stock"
        if (d in xb) != traded:
            out.append((d, "session" if d in xb else "closed", summary))
    return out
