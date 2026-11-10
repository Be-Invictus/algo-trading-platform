"""D43: locate Yahoo hidden-adjustment boundaries exactly with targeted NSE bhavcopy files.

Usage (PowerShell, from the project root):
    .\\.venv\\Scripts\\python.exe scripts\\locate_boundaries.py --manifest data\\manifests\\m1d_unadjusted_<stamp>IST.json

Brackets and side constants (g = official / recon) come from the M1d bhavcopy check
(m1d_bhavcopy_20261111T000536IST.csv). At most MAX_NEW_FILES new NSE files are fetched (D43: <=120);
existing files are reused. Every probe must equal one of the two side constants; anything else is
reported. Output: data/manifests/d43_boundaries_<stamp>IST.json (files with SHA-256, probes, results).
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

import pandas as pd

from atrp.common.config import PROJECT_ROOT, load_settings
from atrp.data import db
from atrp.data.bhavcopy import BhavcopyError, fetch_bhavcopy, match_row, parse_bhavcopy
from atrp.data.cache import sha256_file
from atrp.data.calendar import TradingCalendar, load_reconciliation, xbom_sessions
from atrp.data.constituents import ist_now
from atrp.data.price_levels import locate_boundary

MAX_NEW_FILES = 120
D = date.fromisoformat
# (ticker, label, last date with g_before, first date with g_after, g_before, g_after) — from the M1d CSV
BRACKETS = [
    ("RELIANCE.NS", "A", "2017-09-28", "2020-08-21", 1.09369, 1.08342),
    ("RELIANCE.NS", "B", "2023-07-19", "2023-07-20", 1.08342, 1.0),
    ("ITC.NS", "A", "2025-01-03", "2025-01-06", 1.03851, 1.0),
    ("BHARTIARTL.NS", "A", "2017-09-28", "2020-08-21", 1.10956, 1.01877),
    ("BHARTIARTL.NS", "B", "2020-08-24", "2023-07-19", 1.01878, 1.0),
    ("ADANIENT.NS", "A", "2015-06-02", "2015-06-03", 6.52422, 1.83519),
    ("ADANIENT.NS", "B", "2017-09-28", "2020-08-21", 1.83520, 1.0),
    ("GRASIM.NS", "A", "2015-09-14", "2017-09-06", 1.29615, 1.00398),
    ("GRASIM.NS", "B", "2023-09-12", "2025-01-03", 1.00398, 1.0),
    ("TATASTEEL.NS", "A", "2017-09-28", "2020-08-21", 1.04961, 1.0),
    ("TECHM.NS", "A", "2014-01-02", "2015-06-02", 2.0, 1.0),
    ("BAJFINANCE.NS", "A", "2015-09-14", "2017-09-06", 10.0, 5.0),
    ("BAJFINANCE.NS", "B", "2025-06-13", "2025-06-16", 5.0, 1.0),
    ("BAJAJFINSV.NS", "A", "2020-08-24", "2023-07-19", 2.0, 1.0),
    ("TRENT.NS", "A", "2025-12-31", "2026-01-01", 0.66667, 1.0),
    # follow-up: ADANIENT B returned an intermediate value g=1.558552 on 2018-06-18 (two boundaries)
    ("ADANIENT.NS", "B1", "2017-09-28", "2018-06-18", 1.83520, 1.558552),
    ("ADANIENT.NS", "B2", "2018-06-18", "2019-03-08", 1.558552, 1.0),
]
EXTRA_DATES = ["2026-06-03", "2026-06-04"]   # TRENT recorded k=1.5 event: does the official price step?


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True, type=Path)
    ap.add_argument("--only", nargs="*", default=None, help="ticker:label pairs to run, e.g. ADANIENT.NS:B1")
    ap.add_argument("--max-new", type=int, default=MAX_NEW_FILES, help="new-file cap for this run (D43 total <=120)")
    args = ap.parse_args()
    s = load_settings()
    man = json.loads(args.manifest.read_text(encoding="utf-8"))
    recon: dict[str, pd.DataFrame] = {}
    for o in man["outputs"]:
        p = PROJECT_ROOT / o["path"]
        if sha256_file(p) != o["sha256"]:
            print(f"REFUSED: SHA-256 mismatch for {p}")
            return 1
        recon[o["ticker"]] = pd.read_parquet(p)
    conn = db.connect(s.paths.metadata_db)
    try:
        isin = {t: db.find_instrument(conn, t)["isin"] for t in recon}
    finally:
        conn.close()
    end = D("2026-11-09")
    base, _ = xbom_sessions(s.study_period.warmup_start, end)
    cal = TradingCalendar(base, load_reconciliation(PROJECT_ROOT / "config" / "calendar_reconciliation.yaml"),
                          start=s.study_period.warmup_start, end=end)
    sessions = cal.sessions(s.study_period.warmup_start, end)

    raw_dir = s.paths.raw_dir / "bhavcopy"
    files: dict[date, dict] = {}
    parsed: dict[date, dict] = {}
    new_count = 0

    def official_rows(d: date):
        nonlocal new_count
        if d not in files:
            if new_count >= args.max_new and not (raw_dir / d.strftime("%Y%m%d")).exists():
                files[d] = {"date": str(d), "error": "file cap reached (D43: <=120 new files)"}
            else:
                f = fetch_bhavcopy(d, raw_dir, PROJECT_ROOT, ist_now)
                files[d] = f
                new_count += 0 if f.get("reused", True) or "error" in f else 1
                if "error" not in f:
                    try:
                        parsed[d] = parse_bhavcopy((PROJECT_ROOT / f["path"]).read_bytes())
                    except BhavcopyError as exc:
                        f["error"] = f"parse: {exc}"
        return parsed.get(d)

    def g_of(t: str, d: date) -> float | None:
        rows = official_rows(d)
        df = recon[t]
        if rows is None or d not in df.index:
            return None
        row, _ = match_row(rows, isin[t], t.removesuffix(".NS"))
        if row is None:
            return None
        return row.close / float(df.loc[d, "unadj_close"])

    results = []
    for t, label, lo, hi, gb, ga in BRACKETS:
        if args.only and f"{t}:{label}" not in args.only:
            continue
        r = locate_boundary(sessions, D(lo), D(hi), gb, ga, lambda d, t=t: g_of(t, d))
        # confirm both ends on the located pair (reuses files where possible)
        g_last, g_first = g_of(t, r.last_before), g_of(t, r.first_after)
        results.append({"ticker": t, "boundary": label, "bracket": [lo, hi], "g_before": gb, "g_after": ga,
                        "status": r.status, "last_before": str(r.last_before), "first_after": str(r.first_after),
                        "g_last_before": g_last, "g_first_after": g_first, "detail": r.detail,
                        "probes": [(str(d), g) for d, g in r.probes]})
        print(f"{t:14s} {label}: {r.status:18s} boundary {r.last_before} -> {r.first_after} "
              f"(g {g_last if g_last is None else round(g_last, 5)} -> {g_first if g_first is None else round(g_first, 5)}; "
              f"{len(r.probes)} probes) {r.detail}")
    for ds in ([] if args.only else EXTRA_DATES):
        g = g_of("TRENT.NS", D(ds))
        rows = parsed.get(D(ds))
        row = match_row(rows, isin["TRENT.NS"], "TRENT")[0] if rows else None
        print(f"TRENT {ds}: official close {row.close if row else None}, g={g}")
        results.append({"ticker": "TRENT.NS", "extra_date": ds, "official_close": row.close if row else None, "g": g})

    stamp = ist_now().strftime("%Y%m%dT%H%M%S")
    out = s.paths.manifests_dir / f"d43_boundaries_{stamp}IST.json"
    with open(out, "x", encoding="utf-8") as fh:
        json.dump({"created_at": ist_now().isoformat(timespec="seconds"), "unadjusted_manifest": str(args.manifest),
                   "new_files": new_count, "files": [files[d] for d in sorted(files)], "results": results},
                  fh, indent=2, default=str)
    print(f"new NSE files fetched: {new_count} (cap {MAX_NEW_FILES}); files touched {len(files)}; "
          f"errors {sum(1 for f in files.values() if 'error' in f)}; manifest {out.relative_to(PROJECT_ROOT).as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
