"""M1f: historical NSE symbol / ISIN of each instrument, from primary evidence (config/symbol_history.yaml).

Rules (student decisions, 2026-11-11):
- Each instrument has an ordered list of **listings**, each valid on an explicit, inclusive calendar-date
  range ``[from, to]`` (``to`` = None only for the last, open-ended listing). Ranges are contiguous:
  the next ``from`` is exactly the day after the previous ``to`` — no overlaps and no silent gaps.
  A stretch that cannot be established is an explicit ``unresolved`` listing (never matched).
- A ``verified`` listing names BOTH the NSE symbol and the ISIN valid in its range and cites NSE
  primary evidence (circulars and/or official NSE bhavcopy files).
- Secondary evidence (press, broker notes, other exchanges) is recorded in a separate
  ``secondary_evidence`` list per instrument and can never establish a listing or a match.
- Matching an official bhavcopy row on date ``d`` requires the row's symbol AND ISIN to equal the
  verified listing valid on ``d`` (no ISIN-only or symbol-only fallback).
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import yaml

from atrp.data.bhavcopy import BhavRow, match_row

LISTING_STATUS = ("verified", "unresolved")


class SymbolHistoryError(ValueError):
    """Invalid symbol-history file or lookup outside the recorded ranges."""


@dataclass(frozen=True)
class Listing:
    start: date
    end: date | None             # inclusive; None = open-ended (last listing only)
    status: str
    nse_symbol: str | None
    isin: str | None
    evidence: tuple[str, ...]
    note: str = ""

    def covers(self, d: date) -> bool:
        return self.start <= d and (self.end is None or d <= self.end)


@dataclass(frozen=True)
class InstrumentHistory:
    ticker: str
    listings: tuple[Listing, ...]
    events: tuple[dict, ...]
    secondary_evidence: tuple[str, ...]

    def listing_on(self, d: date) -> Listing:
        for lst in self.listings:
            if lst.covers(d):
                return lst
        raise SymbolHistoryError(f"{self.ticker}: {d} is outside the recorded listing ranges")


def _d(v, what: str) -> date | None:
    if v is None:
        return None
    try:
        return date.fromisoformat(str(v))
    except ValueError as exc:
        raise SymbolHistoryError(f"{what}: invalid date {v!r}") from exc


def load_symbol_history(path: Path | str) -> dict[str, InstrumentHistory]:
    """Load and validate ``config/symbol_history.yaml``; returns {ticker: history}."""
    p = Path(path)
    raw = yaml.safe_load(p.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or "instruments" not in raw:
        raise SymbolHistoryError(f"{p}: expected key 'instruments'")
    out: dict[str, InstrumentHistory] = {}
    for inst in raw["instruments"] or []:
        t = str(inst.get("ticker", ""))
        if not t or t in out:
            raise SymbolHistoryError(f"{p}: missing or duplicate ticker {t!r}")
        allowed = {"ticker", "listings", "events", "secondary_evidence"}
        if set(inst) - allowed:
            raise SymbolHistoryError(f"{p}: {t}: unknown keys {sorted(set(inst) - allowed)}")
        listings = []
        for e in inst.get("listings") or []:
            unknown = set(e) - {"from", "to", "status", "nse_symbol", "isin", "evidence", "note"}
            if unknown:
                raise SymbolHistoryError(f"{p}: {t}: unknown listing keys {sorted(unknown)}")
            if "from" not in e or "to" not in e:
                raise SymbolHistoryError(f"{p}: {t}: every listing needs explicit 'from' and 'to' (to may be null)")
            lst = Listing(start=_d(e["from"], f"{t} from"), end=_d(e["to"], f"{t} to"), status=str(e.get("status")),
                          nse_symbol=e.get("nse_symbol"), isin=e.get("isin"),
                          evidence=tuple(str(x) for x in (e.get("evidence") or [])), note=str(e.get("note") or ""))
            if lst.start is None:
                raise SymbolHistoryError(f"{p}: {t}: 'from' must be a date")
            if lst.end is not None and lst.end < lst.start:
                raise SymbolHistoryError(f"{p}: {t}: listing ends before it starts")
            if lst.status not in LISTING_STATUS:
                raise SymbolHistoryError(f"{p}: {t}: status must be one of {LISTING_STATUS}")
            if lst.status == "verified":
                if not lst.nse_symbol or not lst.isin:
                    raise SymbolHistoryError(f"{p}: {t} {lst.start}: a verified listing needs both nse_symbol and isin")
                if not lst.evidence or not all(x.startswith(("NSE/", "NCL/", "NSE bhavcopy")) for x in lst.evidence):
                    raise SymbolHistoryError(f"{p}: {t} {lst.start}: a verified listing needs NSE primary evidence "
                                             "only (NSE/..., NCL/... circulars or 'NSE bhavcopy ...' files)")
            elif lst.nse_symbol or lst.isin:
                raise SymbolHistoryError(f"{p}: {t} {lst.start}: an unresolved listing must not name a symbol or ISIN")
            listings.append(lst)
        if not listings:
            raise SymbolHistoryError(f"{p}: {t}: no listings")
        for a, b in zip(listings, listings[1:]):
            if a.end is None:
                raise SymbolHistoryError(f"{p}: {t}: only the last listing may be open-ended")
            if b.start != a.end + timedelta(days=1):
                raise SymbolHistoryError(f"{p}: {t}: listings must be contiguous ({a.end} -> {b.start}: gap or overlap)")
            if (a.nse_symbol, a.isin, a.status) == (b.nse_symbol, b.isin, b.status):
                raise SymbolHistoryError(f"{p}: {t}: consecutive listings {a.start} and {b.start} are identical")
        if listings[-1].end is not None:
            raise SymbolHistoryError(f"{p}: {t}: the last listing must be open-ended (to: null)")
        out[t] = InstrumentHistory(t, tuple(listings), tuple(inst.get("events") or []),
                                   tuple(str(x) for x in (inst.get("secondary_evidence") or [])))
    return out


def match_historical(rows: Mapping[str, BhavRow], history: InstrumentHistory, d: date) -> tuple[BhavRow | None, str]:
    """The official EQ row for ``history.ticker`` on ``d``: it must carry BOTH the symbol and the ISIN of
    the verified listing valid on ``d``. Returns (row, method) with method 'symbol+isin', or
    (None, reason) — 'unresolved', 'no_row' or 'isin_symbol_mismatch' (ISIN present under another symbol)."""
    lst = history.listing_on(d)
    if lst.status != "verified":
        return None, "unresolved"
    row, method = match_row(dict(rows), lst.isin, lst.nse_symbol, require_symbol_and_isin=True)
    if row is not None:
        return row, method
    return None, ("isin_symbol_mismatch" if lst.isin in rows else "no_row")
