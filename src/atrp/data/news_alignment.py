"""M1g: effective decision session of a news item (PLANNING §6.4). A headline may influence a decision only at the
close of its effective session, never earlier.

| Timestamp                                         | Effective session                    |
|---------------------------------------------------|--------------------------------------|
| datetime <= cut-off (15:30 IST) on a trading day  | that session                         |
| datetime > cut-off, or on a non-trading day       | next trading session                 |
| date only (no time)                               | next trading session (conservative)  |
| UTC / documented timezone                         | converted to IST first               |
| unknown timezone                                  | caller must pass it as date-only     |

Source-specific semantics (§6.4, D31): GDELT V2.1DATE is the UTC batch time (availability, not publication) and is
passed here as a tz-aware UTC datetime; using a later observation time can only delay information.
"""
from __future__ import annotations

from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from atrp.data.calendar import TradingCalendar

IST = ZoneInfo("Asia/Kolkata")


class AlignmentError(ValueError):
    """Invalid timestamp input (naive datetime, missing value, or wrong precision)."""


def effective_session(calendar: TradingCalendar, *, published_at: datetime | None = None,
                      published_date: date | None = None, precision: str, cutoff: time = time(15, 30)) -> date:
    """Session whose close is the first decision point that may use the item.

    Args:
        precision: 'datetime' (requires a tz-aware ``published_at``) or 'date' (requires ``published_date``).
        cutoff: session close in IST (``settings.market.session_close``); items at exactly the cut-off count.
    Raises:
        AlignmentError: naive datetime, missing input for the precision, or unknown precision.
        CalendarError: the result would fall outside the calendar range.
    """
    if precision == "datetime":
        if published_at is None:
            raise AlignmentError("precision 'datetime' needs published_at")
        if published_at.tzinfo is None or published_at.utcoffset() is None:
            raise AlignmentError("published_at must be timezone-aware (unknown timezone -> pass as date-only)")
        local = published_at.astimezone(IST)
        d = local.date()
        if calendar.is_session(d) and local.timetz().replace(tzinfo=None) <= cutoff:
            return d
        return calendar.next_session(d)
    if precision == "date":
        if published_date is None:
            raise AlignmentError("precision 'date' needs published_date")
        return calendar.next_session(published_date)
    raise AlignmentError(f"unknown precision {precision!r}")
