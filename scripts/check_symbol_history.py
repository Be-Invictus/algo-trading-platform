"""M1f: symbol-history investigation (ETERNAL, SHRIRAMFIN, HDFCBANK) against official NSE bhavcopy files.

Usage (PowerShell, from the project root):
    .\\.venv\\Scripts\\python.exe scripts\\check_symbol_history.py fetch   # <= 20 new official files (network)
    .\\.venv\\Scripts\\python.exe scripts\\check_symbol_history.py check   # offline, read-only

fetch: downloads only the fixed TARGET_DATES that are not cached yet into data/raw/bhavcopy/<YYYYMMDD>/
       (existing files are reused, never overwritten); writes a JSON manifest.
check: for each instrument in config/symbol_history.yaml and every cached official file, matches the
       row by the (symbol, ISIN) pair valid on that date (both required), and reports
       g = official close / M1d reconstructed close (reconstruction with approved overrides, SHA-256
       verified), coverage per listing, the largest deviation from the median g, and what each
       boundary file shows. It writes only a JSON manifest; it never changes price-level
       reconciliation, eligibility, execution prices or any other existing output.
"""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import date

import numpy as np
import pandas as pd

from atrp.common.config import PROJECT_ROOT, file_sha256, load_settings
from atrp.data.bhavcopy import CLOSE_REL_TOL, fetch_bhavcopy, parse_bhavcopy
from atrp.data.calendar import TradingCalendar, load_reconciliation, xbom_sessions
from atrp.data.constituents import ist_now
from atrp.data.symbol_history import load_symbol_history, match_historical

SYMBOL_HISTORY = PROJECT_ROOT / "config" / "symbol_history.yaml"
RECON_MANIFEST = PROJECT_ROOT / "data/manifests/m1d_unadjusted_20261111T011733IST.json"  # with approved overrides
MAX_NEW_FILES = 20   # student approval 2026-11-11
TARGET_DATES = {     # date -> purpose
    "2022-11-28": "SHRIRAMFIN: last SHRIRAMCIT session before amalgamation suspension (secondary date); SRTRANSFIN level",
    "2022-11-29": "SHRIRAMFIN: first session after SHRIRAMCIT suspension; SRTRANSFIN level",
    "2022-12-19": "SHRIRAMFIN: last session under SRTRANSFIN (NSE/CML/54812)",
    "2022-12-20": "SHRIRAMFIN: first session under SHRIRAMFIN (NSE/CML/54812)",
    "2023-01-02": "SHRIRAMFIN: level after the merger (cache gap 2022-10-25..2023-07-19)",
    "2023-04-03": "SHRIRAMFIN: level after the merger (cache gap)",
    "2025-01-09": "SHRIRAMFIN: last session with ISIN INE721A01013 (NSE/CML/65934)",
    "2025-01-10": "SHRIRAMFIN: first session with ISIN INE721A01047 (NSE/CML/65934)",
    "2020-07-08": "SHRIRAMFIN: last cum-rights session (rights 3:26 @ Rs 570, ex-date 2020-07-09, NSE/FAOP/44945)",
    "2020-07-09": "SHRIRAMFIN: rights ex-date (NSE/FAOP/44945); level step bracketed 2020-06-19..2020-08-21",
    "2021-07-22": "ETERNAL: session before the first Yahoo row (listing)",
    "2021-07-23": "ETERNAL: first Yahoo row (listing day)",
    "2025-04-08": "ETERNAL: last session under ZOMATO (NSE/CML/67420)",
    "2025-04-09": "ETERNAL: first session under ETERNAL (NSE/CML/67420)",
    "2019-09-18": "HDFCBANK: last session before the sub-division ex-date (NSE/CML/42099)",
    "2019-09-19": "HDFCBANK: ex-date per NSE/CML/42099 trade clause",
    "2019-09-20": "HDFCBANK: 'w.e.f.' date in the NSE/CML/42099 header",
    "2023-07-12": "HDFCBANK: last HDFC Ltd session (NSE/CML/57423; date secondary)",
    "2023-07-13": "HDFCBANK: first session without HDFC Ltd",
    "2023-07-17": "HDFCBANK: further issue under the amalgamation listed (NSE/CML/57584)",
}


def _git() -> dict:
    run = lambda *a: subprocess.run(["git", *a], capture_output=True, text=True, cwd=PROJECT_ROOT).stdout.strip()
    return {"commit": run("rev-parse", "HEAD"), "dirty_worktree": bool(run("status", "--porcelain"))}


def _calendar(s) -> TradingCalendar:
    end = date(2026, 11, 9)
    base, _ = xbom_sessions(s.study_period.warmup_start, end)
    return TradingCalendar(base, load_reconciliation(PROJECT_ROOT / "config" / "calendar_reconciliation.yaml"),
                           start=s.study_period.warmup_start, end=end)


def fetch() -> int:
    s = load_settings()
    cal = _calendar(s)
    raw = s.paths.raw_dir / "bhavcopy"
    dates = [date.fromisoformat(d) for d in TARGET_DATES]
    bad = [d for d in dates if not cal.is_session(d)]
    if bad:
        print(f"REFUSED: not calendar sessions: {bad}")
        return 1
    missing = [d for d in dates if not any((raw / d.strftime("%Y%m%d")).glob("*.zip"))]
    if len(missing) > MAX_NEW_FILES:
        print(f"REFUSED: {len(missing)} new files needed, cap {MAX_NEW_FILES}")
        return 1
    print(f"{len(dates)} target dates; {len(dates) - len(missing)} cached; {len(missing)} to fetch (cap {MAX_NEW_FILES})")
    results = []
    for d in dates:
        r = fetch_bhavcopy(d, raw, PROJECT_ROOT, ist_now)
        r["purpose"] = TARGET_DATES[str(d)]
        results.append(r)
        print(f"  {d}  {'ERROR ' + r['error'][:120] if 'error' in r else ('reused' if r['reused'] else 'fetched')}")
    man = {"kind": "m1f_symbol_history_fetch", "created_at": ist_now().isoformat(), "git": _git(),
           "cap": MAX_NEW_FILES, "fetched": sum(1 for r in results if r.get("reused") is False), "results": results}
    p = s.paths.manifests_dir / f"m1f_bhavcopy_fetch_{ist_now():%Y%m%dT%H%M%S}IST.json"
    with open(p, "x", encoding="utf-8") as fh:
        json.dump(man, fh, indent=2)
    print(f"manifest -> {p}")
    return 0 if all("error" not in r for r in results) else 1


def check() -> int:
    s = load_settings()
    hist = load_symbol_history(SYMBOL_HISTORY)
    man = json.loads(RECON_MANIFEST.read_text(encoding="utf-8"))
    recon = {}
    for o in man["outputs"]:
        if o["ticker"] in hist:
            p = PROJECT_ROOT / o["path"]
            if file_sha256(p) != o["sha256"]:
                print(f"REFUSED: SHA-256 mismatch {p}")
                return 1
            recon[o["ticker"]] = pd.read_parquet(p)["unadj_close"]
    files = []
    for day in sorted((s.paths.raw_dir / "bhavcopy").iterdir()):
        z = sorted(day.glob("*.zip"))
        if z:
            files.append((date(int(day.name[:4]), int(day.name[4:6]), int(day.name[6:])), z[0]))
    parsed = {d: parse_bhavcopy(p.read_bytes()) for d, p in files}
    out = {"kind": "m1f_symbol_history_check", "created_at": ist_now().isoformat(), "git": _git(),
           "symbol_history_sha256": file_sha256(SYMBOL_HISTORY), "recon_manifest": RECON_MANIFEST.name,
           "n_official_files": len(files), "first_file": str(files[0][0]), "last_file": str(files[-1][0]),
           "close_rel_tol": CLOSE_REL_TOL, "instruments": {}}
    print(f"official files: {len(files)} ({files[0][0]} .. {files[-1][0]})")
    for t, h in hist.items():
        rc = recon[t]
        obs, reasons = [], {}
        for d, rows in parsed.items():
            if d not in rc.index:
                continue
            row, how = match_historical(rows, h, d)
            if row is None:
                reasons[how] = reasons.get(how, 0) + 1
                continue
            r = float(rc.loc[d])
            if not np.isfinite(r):
                reasons["recon_nan"] = reasons.get("recon_nan", 0) + 1
                continue
            obs.append({"date": str(d), "symbol": row.symbol, "isin": row.isin, "official_close": row.close,
                        "recon_close": r, "g": row.close / r})
        g = np.array([o["g"] for o in obs])
        med = float(np.median(g))
        dev = g / med - 1.0
        k = int(np.argmax(np.abs(dev)))
        per_listing = []
        for lst in h.listings:
            sel = [o for o in obs if lst.covers(date.fromisoformat(o["date"]))]
            gg = np.array([o["g"] for o in sel])
            per_listing.append({
                "from": str(lst.start), "to": str(lst.end) if lst.end else None, "status": lst.status,
                "nse_symbol": lst.nse_symbol, "isin": lst.isin, "n": len(sel),
                "first": sel[0]["date"] if sel else None, "last": sel[-1]["date"] if sel else None,
                "g_min": float(gg.min()) if len(gg) else None, "g_max": float(gg.max()) if len(gg) else None,
                "g_median": float(np.median(gg)) if len(gg) else None})
        # what each boundary file shows: every EQ row carrying any of the instrument's ISINs or symbols
        isins = {lst.isin for lst in h.listings if lst.isin}
        syms = {lst.nse_symbol for lst in h.listings if lst.nse_symbol}
        boundary = {}
        for d, rows in parsed.items():
            if str(d) in TARGET_DATES and t.split(".")[0] in TARGET_DATES[str(d)].split(":")[0]:
                boundary[str(d)] = sorted({(r.symbol, r.isin) for r in rows.values() if r.isin in isins or r.symbol in syms})
        res = {"n_matched": len(obs), "unmatched_by_reason": reasons,
               "first_match": obs[0]["date"] if obs else None, "last_match": obs[-1]["date"] if obs else None,
               "g_median": med, "g_min": float(g.min()), "g_max": float(g.max()),
               "max_abs_dev_from_median": float(abs(dev[k])), "max_dev_date": obs[k]["date"],
               "max_dev_signed": float(dev[k]),
               "all_within_tol": bool(np.all(np.abs(dev) <= CLOSE_REL_TOL)),
               "per_listing": per_listing, "boundary_files": {d: [list(x) for x in v] for d, v in sorted(boundary.items())},
               "observations": obs}
        out["instruments"][t] = res
        print(f"\n{t}: matched {len(obs)} official files ({res['first_match']} .. {res['last_match']}); "
              f"unmatched {reasons}")
        print(f"  g median {med:.8f}, min {g.min():.8f}, max {g.max():.8f}; largest deviation from median "
              f"{dev[k]:+.4%} on {obs[k]['date']}; all within {CLOSE_REL_TOL:.1%}: {res['all_within_tol']}")
        for pl in per_listing:
            print(f"  listing {pl['from']}..{pl['to'] or 'open'} {pl['nse_symbol']}/{pl['isin']} [{pl['status']}]: "
                  f"n={pl['n']} {pl['first']}..{pl['last']} g {pl['g_min']}..{pl['g_max']}")
        for d, v in sorted(boundary.items()):
            print(f"  boundary file {d}: {v}")
    p = s.paths.manifests_dir / f"m1f_symbol_history_check_{ist_now():%Y%m%dT%H%M%S}IST.json"
    with open(p, "x", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2)
    print(f"\nmanifest -> {p}")
    return 0


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd not in ("fetch", "check"):
        print("usage: check_symbol_history.py fetch|check")
        sys.exit(2)
    sys.exit(fetch() if cmd == "fetch" else check())
