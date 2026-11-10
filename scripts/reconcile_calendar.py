"""D35: cross-check the XBOM calendar against the downloaded data; register calendar provenance.

Usage (PowerShell, from the project root; no network access):
    .\\.venv\\Scripts\\python.exe scripts\\reconcile_calendar.py

1. Registers the calendar as a ``data_source`` row (kind 'calendar', library version in the name)
   if not already present.
2. Builds the data consensus from the current (SHA-256-verified) stock downloads.
3. Lists every disagreement with XBOM in the study range and checks that
   config/calendar_reconciliation.yaml covers exactly those dates. Also lists XBOM-closed dates
   with a minority of rows (for M1e anomalies, not calendar changes).
Exit code 0 only if every disagreement has an entry and no entry is stale.
"""
from __future__ import annotations

import sys
from datetime import date

from atrp.common.config import PROJECT_ROOT, load_settings
from atrp.data import db
from atrp.data.cache import read_download
from atrp.data.calendar import (TradingCalendar, data_consensus, disagreements, load_reconciliation,
                                xbom_sessions, xbom_source_name)

RECONCILIATION_FILE = PROJECT_ROOT / "config" / "calendar_reconciliation.yaml"


def main() -> int:
    s = load_settings()
    conn = db.connect(s.paths.metadata_db)
    try:
        rows = conn.execute(
            "SELECT v.*, i.yahoo_ticker, i.instrument_type FROM v_current_download v"
            " JOIN instrument i USING (instrument_id)").fetchall()
        if not rows:
            print("REFUSED: no current downloads")
            return 1
        end = max(r["requested_end"] for r in rows)
        start = s.study_period.warmup_start
        end_d = date.fromisoformat(end)
        sessions, version = xbom_sessions(start, end_d)

        name = xbom_source_name(version)
        src = db.find_data_source(conn, name)
        if src is None:
            sid = db.insert_data_source(
                conn, name=name, kind="calendar", url="https://pypi.org/project/exchange-calendars/4.13.2/",
                terms_note="D35 option d: XBOM (BSE) calendar as reference for NSE sessions; disagreements "
                           "reconciled in config/calendar_reconciliation.yaml (never silently overridden).")
            print(f"registered data_source id={sid}: {name}")
        else:
            print(f"data_source id={src['source_id']}: {name} (already registered)")

        stocks = {r["yahoo_ticker"]: read_download(r, PROJECT_ROOT) for r in rows if r["instrument_type"] == "equity"}
    finally:
        conn.close()

    cons = data_consensus(stocks)
    dis = disagreements(sessions, cons, start=start, end=end_d)
    print(f"range {start}..{end_d}; XBOM sessions {len(sessions)}; dates with any stock row {len(cons)}; "
          f"disagreements {len(dis)}")
    for d, xb, summary in dis:
        print(f"  {d} {d.strftime('%a')}  XBOM={xb:7s}  data: {summary}")

    xb_set = set(sessions)
    minority = [(d, r) for d, r in cons.iterrows() if d not in xb_set and 0 < r["share"] < 0.5]
    print(f"XBOM-closed dates with a minority of stock rows (anomalies for M1e, not calendar changes): {len(minority)}")
    for d, r in minority:
        print(f"  {d} {d.strftime('%a')}  {int(r['n_valid'])}/{int(r['n_listed'])}")

    if not RECONCILIATION_FILE.is_file():
        print(f"MISSING: {RECONCILIATION_FILE} (every disagreement needs an entry)")
        return 1
    rec = load_reconciliation(RECONCILIATION_FILE)
    have = {r.date for r in rec if r.origin == "data_disagreement"}
    nse_found = {r.date: r for r in rec if r.origin == "nse_check"}
    need = {d for d, _, _ in dis}
    ok = True
    for d in sorted(need - have):
        print(f"NOT RECONCILED: {d}")
        ok = False
    for d in sorted(have - need):
        print(f"STALE ENTRY (origin data_disagreement, but no disagreement on this date): {d}")
        ok = False
    for d in sorted(set(nse_found) & need):
        print(f"WRONG ORIGIN: {d} is a data disagreement, not an nse_check finding")
        ok = False
    cal = TradingCalendar(sessions, rec, start=start, end=end_d)
    print("nse_check findings (XBOM and data agree, NSE sources disagree):")
    for d, r in sorted(nse_found.items()):
        n = cons.loc[d] if d in cons.index else None
        data = f"{int(n['n_valid'])}/{int(n['n_listed'])} valid" if n is not None else "no stock rows"
        print(f"  {d} {d.strftime('%a')}  XBOM={r.xbom}  data: {data}  -> {r.resolution} ({r.evidence_grade})")
    counts = {k: sum(1 for r in rec if r.resolution == k) for k in
              ("special_session", "regular_session", "holiday", "xbom_confirmed", "unresolved")}
    print(f"reconciliation entries {len(rec)}: {counts}")
    print(f"calendar sessions {start}..{end_d}: {len(cal.sessions(start, end_d))} "
          f"(XBOM {len(sessions)} + {len(cal.special_sessions)} special); open items {[str(d) for d in cal.open_items]}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
