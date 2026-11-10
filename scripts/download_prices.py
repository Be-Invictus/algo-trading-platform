"""M1c: download daily prices for the snapshot members + benchmark (resumable, unattended).

Usage (PowerShell, from the project root):
    .\\.venv\\Scripts\\python.exe scripts\\download_prices.py                      # all, end = yesterday (IST)
    .\\.venv\\Scripts\\python.exe scripts\\download_prices.py --end 2026-11-09     # resume with the same end
    .\\.venv\\Scripts\\python.exe scripts\\download_prices.py --only RELIANCE.NS   # one symbol

- Range: study_period.warmup_start .. --end (inclusive). One end date for every symbol; the
  default (yesterday in IST) never includes the current day's possibly incomplete bar.
- Every attempt becomes a ``download`` row (ok / empty / error). Re-running with the same --end
  skips symbols that already have an 'ok' row for exactly that range, so errors are retried.
- Exit code 0 only if every requested symbol has an 'ok' download for the range.
"""
from __future__ import annotations

import argparse
import sys
import time
from datetime import date, timedelta

from atrp.common.config import PROJECT_ROOT, load_settings
from atrp.data import db
from atrp.data.cache import download_and_record
from atrp.data.constituents import ist_now
from atrp.data.providers.yfinance_provider import YFinanceProvider

PRICE_SOURCE_NAME = "Yahoo Finance via yfinance"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--end", type=date.fromisoformat, default=None, help="inclusive end date (default: yesterday IST)")
    ap.add_argument("--snapshot-id", type=int, default=1)
    ap.add_argument("--only", action="append", default=[], help="Yahoo ticker(s) to download")
    ap.add_argument("--sleep", type=float, default=1.0, help="pause between symbols (seconds)")
    args = ap.parse_args()

    s = load_settings()
    start = s.study_period.warmup_start
    end = args.end or (ist_now().date() - timedelta(days=1))
    conn = db.connect(s.paths.metadata_db)
    try:
        src = db.find_data_source(conn, PRICE_SOURCE_NAME)
        if src is None:
            print(f"REFUSED: data source {PRICE_SOURCE_NAME!r} not found")
            return 1
        instruments = conn.execute(
            "SELECT i.instrument_id, i.yahoo_ticker FROM snapshot_member m JOIN instrument i USING (instrument_id)"
            " WHERE m.snapshot_id = ? UNION SELECT instrument_id, yahoo_ticker FROM instrument WHERE yahoo_ticker = ?"
            " ORDER BY 1", (args.snapshot_id, s.universe.benchmark)).fetchall()
        if args.only:
            wanted = set(args.only)
            instruments = [r for r in instruments if r["yahoo_ticker"] in wanted]
            missing = wanted - {r["yahoo_ticker"] for r in instruments}
            if missing:
                print(f"REFUSED: not in snapshot {args.snapshot_id} or benchmark: {sorted(missing)}")
                return 1
        print(f"range {start} .. {end} (inclusive); {len(instruments)} instrument(s); "
              f"resume with: --end {end.isoformat()}")

        provider = YFinanceProvider()
        counts = {"ok": 0, "empty": 0, "error": 0, "skipped": 0}
        for n, r in enumerate(instruments, start=1):
            iid, ticker = r["instrument_id"], r["yahoo_ticker"]
            prior = db.find_ok_download(conn, instrument_id=iid, requested_start=start.isoformat(),
                                        requested_end=end.isoformat())
            if prior is not None:
                counts["skipped"] += 1
                print(f"[{n:2d}/{len(instruments)}] {ticker:15s} skip (download {prior['download_id']} already ok)")
                continue
            rec = download_and_record(conn, provider, instrument_id=iid, yahoo_ticker=ticker,
                                      source_id=int(src["source_id"]), start=start, end=end,
                                      project_root=PROJECT_ROOT, prices_dir=s.paths.raw_dir / "prices")
            m = rec.meta
            counts[m.status] += 1
            detail = (f"{m.row_count} rows {m.returned_start}..{m.returned_end} tz={m.source_index_tz}"
                      if m.status == "ok" else (m.error_message or ""))
            print(f"[{n:2d}/{len(instruments)}] {ticker:15s} {m.status:5s} id={rec.download_id} {detail}")
            if n < len(instruments):
                time.sleep(args.sleep)
    finally:
        conn.close()
    print("summary: " + ", ".join(f"{k}={v}" for k, v in counts.items()))
    return 0 if counts["empty"] == counts["error"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
