"""M1d: NSE bhavcopy sample check of reconstructed-unadjusted prices (D42: 0.5% close tolerance).

Usage (PowerShell, from the project root):
    .\\.venv\\Scripts\\python.exe scripts\\bhavcopy_check.py --manifest data\\manifests\\m1d_unadjusted_<stamp>IST.json

For each focus event, fetches the bhavcopy of the previous calendar session and the event date
(raw zips kept under data/raw/bhavcopy/, never overwritten; reused if already present), then
compares every instrument present in both (matched by ISIN, series EQ). Close-price and volume
differences are reported separately. Retrieval failures are reported as 'unverified'.
Outputs: data/manifests/m1d_bhavcopy_<stamp>IST.json (+ .csv with every comparison row).
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from atrp.common.config import PROJECT_ROOT, load_settings
from atrp.data.bhavcopy import (CLOSE_REL_TOL, BhavcopyError, candidate_urls, compare, match_row,
                                parse_bhavcopy)
from atrp.data.cache import sha256_file
from atrp.data.calendar import TradingCalendar, load_reconciliation, xbom_sessions
from atrp.data.constituents import ist_now

FOCUS = [  # (ticker, event date, why)
    ("RELIANCE.NS", "2017-09-07", "bonus 1:1, k=2"),
    ("BEL.NS", "2015-09-14", "split k=3; F=99 before this date"),
    ("BEL.NS", "2017-09-28", "bonus k=1.1"),
    ("POWERGRID.NS", "2023-09-12", "bonus k=4/3"),
    ("EICHERMOT.NS", "2020-08-24", "split k=10"),
    ("BAJFINANCE.NS", "2025-06-16", "k=2 (UDiFF format)"),
    ("HDFCBANK.NS", "2025-08-26", "bonus k=2 (UDiFF format)"),
    ("TMPV.NS", "2025-10-14", "Tata Motors demerger ex-date"),
    ("TMPV.NS", "2025-10-24", "symbol change TATAMOTORS -> TMPV"),
    ("RELIANCE.NS", "2023-07-20", "candidate: Jio Financial demerger"),
    ("ITC.NS", "2025-01-06", "candidate: ITC Hotels demerger"),
    ("ADANIENT.NS", "2015-06-03", "candidate: -38.7% day"),
    ("TRENT.NS", "2026-01-01", "candidate: -33% day"),
]
# Coverage dates: a hidden (unrecorded) Yahoo adjustment changes ALL earlier history, so the first
# and last sessions test almost the whole series of every stock listed by then.
COVERAGE = ["2014-01-02", "2026-11-09"]
UA = {"User-Agent": "Mozilla/5.0 (research client)", "Accept": "*/*"}


def fetch(d: date, raw_dir: Path) -> dict:
    """Return {'date', 'path', 'url', 'sha256', 'retrieved_at' | 'error'}; never overwrites."""
    day_dir = raw_dir / d.strftime("%Y%m%d")
    existing = sorted(day_dir.glob("*.zip")) if day_dir.exists() else []
    if existing:
        p = existing[0]
        return {"date": str(d), "path": p.relative_to(PROJECT_ROOT).as_posix(), "url": None,
                "sha256": sha256_file(p), "retrieved_at": None, "reused": True}
    errors = []
    for url in candidate_urls(d):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:  # noqa: S310
                body = r.read()
        except Exception as exc:  # noqa: BLE001 — recorded
            errors.append(f"{url}: {type(exc).__name__}: {exc}")
            continue
        day_dir.mkdir(parents=True, exist_ok=True)
        p = day_dir / url.rsplit("/", 1)[1]
        with open(p, "xb") as fh:
            fh.write(body)
        return {"date": str(d), "path": p.relative_to(PROJECT_ROOT).as_posix(), "url": url,
                "sha256": sha256_file(p), "retrieved_at": ist_now().isoformat(timespec="seconds"), "reused": False}
    return {"date": str(d), "error": " | ".join(errors)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True, type=Path)
    args = ap.parse_args()
    s = load_settings()
    man = json.loads(args.manifest.read_text(encoding="utf-8"))
    processed: dict[str, pd.DataFrame] = {}
    isin_of: dict[str, str] = {}
    for o, i in zip(man["outputs"], man["inputs"]):
        p = PROJECT_ROOT / o["path"]
        if sha256_file(p) != o["sha256"]:
            print(f"REFUSED: SHA-256 mismatch for {p}")
            return 1
        processed[o["ticker"]] = pd.read_parquet(p)
    from atrp.data import db
    conn = db.connect(s.paths.metadata_db)
    try:
        for t in processed:
            isin_of[t] = db.find_instrument(conn, t)["isin"]
    finally:
        conn.close()

    end = date(2026, 11, 9)
    base, _ = xbom_sessions(s.study_period.warmup_start, end)
    cal = TradingCalendar(base, load_reconciliation(PROJECT_ROOT / "config" / "calendar_reconciliation.yaml"),
                          start=s.study_period.warmup_start, end=end)
    dates: dict[date, list[str]] = {}
    for t, ds, why in FOCUS:
        d = date.fromisoformat(ds)
        prev = max(x for x in cal.sessions(d - timedelta(days=10), d - timedelta(days=1)))
        for x in (prev, d):
            dates.setdefault(x, []).append(f"{t} {ds} ({why})")
    for ds in COVERAGE:
        dates.setdefault(date.fromisoformat(ds), []).append("coverage date (all instruments)")

    raw_dir = s.paths.raw_dir / "bhavcopy"
    files, rows = [], []
    for d in sorted(dates):
        f = fetch(d, raw_dir)
        f["focus"] = dates[d]
        files.append(f)
        if "error" in f:
            print(f"{d} UNVERIFIED (retrieval failed): {f['error'][:200]}")
            continue
        try:
            bhav = parse_bhavcopy((PROJECT_ROOT / f["path"]).read_bytes())
        except BhavcopyError as exc:
            f["error"] = f"parse: {exc}"
            print(f"{d} UNVERIFIED (parse failed): {exc}")
            continue
        for t, df in processed.items():
            if t.startswith("^") or d not in df.index:
                continue
            isin = isin_of.get(t)
            row, method = match_row(bhav, isin, t.removesuffix(".NS"))
            if row is None:
                continue
            x = df.loc[d]
            c = compare(row, float(x["unadj_close"]), float(x["unadj_volume"]))
            rows.append({"date": d, "ticker": t, "isin": isin, "bhav_isin": row.isin, "match": method,
                         "factor_F": float(x["factor_F"]), **c})
    res = pd.DataFrame(rows)
    stamp = ist_now().strftime("%Y%m%dT%H%M%S")
    out_json = s.paths.manifests_dir / f"m1d_bhavcopy_{stamp}IST.json"
    out_csv = out_json.with_suffix(".csv")
    res.to_csv(out_csv, index=False)
    summary = {
        "created_at": ist_now().isoformat(timespec="seconds"), "processed_manifest": str(args.manifest),
        "close_rel_tol": CLOSE_REL_TOL, "files": files, "comparisons": len(res),
        "close_within_tol": int(res["close_within_tol"].sum()) if len(res) else 0,
        "comparisons_csv": out_csv.relative_to(PROJECT_ROOT).as_posix(), "comparisons_csv_sha256": sha256_file(out_csv),
    }
    with open(out_json, "x", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2, default=str)

    ok_files = sum(1 for f in files if "error" not in f)
    print(f"bhavcopy files: {ok_files}/{len(files)} retrieved/parsed; comparisons {len(res)}; "
          f"close within {CLOSE_REL_TOL:.1%}: {summary['close_within_tol']}/{len(res)}")
    if len(res):
        a = res["close_rel_diff"].abs()
        v = res["volume_rel_diff"].abs()
        print(f"close |rel diff|: median {a.median():.2e}, p99 {a.quantile(.99):.2e}, max {a.max():.2e}")
        print(f"volume |rel diff| (reported separately): median {v.median():.2e}, p90 {v.quantile(.9):.2e}, "
              f"max {v.max():.2e}; within 1%: {int((v <= 0.01).sum())}/{len(v)}")
        print("--- focus rows")
        for t, ds, why in FOCUS:
            d = date.fromisoformat(ds)
            prev = max(x for x in cal.sessions(d - timedelta(days=10), d - timedelta(days=1)))
            for x in (prev, d):
                m = res[(res["ticker"] == t) & (res["date"] == x)]
                if m.empty:
                    print(f"  {t:14s} {x} ({why}): no comparison (file missing or ISIN absent)")
                    continue
                r = m.iloc[0]
                print(f"  {t:14s} {x} F={r['factor_F']:<8.4g} bhav {r['bhav_symbol']:10s} close {r['bhav_close']:>10.2f} "
                      f"recon {r['recon_close']:>12.4f} diff {r['close_rel_diff']:+.3%} "
                      f"{'OK' if r['close_within_tol'] else 'FAIL'} | vol diff {r['volume_rel_diff']:+.3%}")
        bad = res[~res["close_within_tol"]]
        print(f"--- close failures by instrument ({len(bad)} rows; every row is in the CSV)")
        for t, g in res.groupby("ticker"):
            if g["close_within_tol"].all():
                continue
            g = g.sort_values("date")
            fails = g[~g["close_within_tol"]]
            oks = g[g["close_within_tol"]]
            last_fail = fails["date"].max()
            first_ok_after = oks[oks["date"] > last_fail]["date"].min() if len(oks) else None
            diffs = sorted({round(x, 5) for x in fails["close_rel_diff"]})
            print(f"  {t:14s} fails {len(fails)}/{len(g)} (dates {fails['date'].min()}..{last_fail}); "
                  f"first match after: {first_ok_after}; distinct close diffs {[f'{x:+.3%}' for x in diffs]}; "
                  f"match methods {sorted(set(g['match']))}")
    print(f"summary: {out_json.relative_to(PROJECT_ROOT).as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
