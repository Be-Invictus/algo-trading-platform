"""M1d: investigation-only price downloads (approved 2026-11-10), e.g. TATAMOTORS.NS, TMCV.NS.

Usage (PowerShell, from the project root):
    .\\.venv\\Scripts\\python.exe scripts\\download_investigation.py --ticker TMCV.NS --name "..." --end 2026-11-09

- The instrument is recorded (instrument_type 'equity', ISIN unknown -> NULL) so the download has
  provenance, but it is NOT added to any constituent snapshot and is never part of the research
  universe. Every attempt (ok / empty / error) becomes a download row.
"""
from __future__ import annotations

import argparse
import sys
from datetime import date

from atrp.common.config import PROJECT_ROOT, load_settings
from atrp.data import db
from atrp.data.cache import download_and_record
from atrp.data.providers.yfinance_provider import YFinanceProvider

PRICE_SOURCE_NAME = "Yahoo Finance via yfinance"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ticker", required=True)
    ap.add_argument("--name", required=True, help="descriptive name; marked as investigation-only")
    ap.add_argument("--end", type=date.fromisoformat, required=True)
    args = ap.parse_args()

    s = load_settings()
    conn = db.connect(s.paths.metadata_db)
    try:
        members = conn.execute(
            "SELECT 1 FROM snapshot_member m JOIN instrument i USING (instrument_id) WHERE i.yahoo_ticker = ?",
            (args.ticker,)).fetchone()
        if members:
            print(f"REFUSED: {args.ticker} is a snapshot member; use download_prices.py")
            return 1
        row = db.find_instrument(conn, args.ticker)
        iid = int(row["instrument_id"]) if row else db.insert_instrument(
            conn, yahoo_ticker=args.ticker, instrument_type="equity",
            name=f"{args.name} [investigation only, not in the research universe]")
        src = db.find_data_source(conn, PRICE_SOURCE_NAME)
        rec = download_and_record(conn, YFinanceProvider(), instrument_id=iid, yahoo_ticker=args.ticker,
                                  source_id=int(src["source_id"]), start=s.study_period.warmup_start,
                                  end=args.end, project_root=PROJECT_ROOT, prices_dir=s.paths.raw_dir / "prices")
    finally:
        conn.close()
    m = rec.meta
    print(f"{args.ticker}: instrument_id={iid} download_id={rec.download_id} status={m.status} rows={m.row_count} "
          f"range={m.returned_start}..{m.returned_end} tz={m.source_index_tz} err={m.error_message}")
    return 0 if m.status == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
