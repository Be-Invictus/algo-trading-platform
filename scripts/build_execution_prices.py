"""D43: build verified execution prices, separate signal prices, and the exclusion-window table.

Usage (PowerShell, from the project root; no network):
    .\\.venv\\Scripts\\python.exe scripts\\build_execution_prices.py --manifest data\\manifests\\m1d_unadjusted_<stamp>IST.json

Inputs: M1d reconstruction (SHA-256 verified; never modified), config/price_level_reconciliation.yaml,
config/universe_order.yaml + config/universe_exclusions.yaml (research universe), D35 calendar.
Outputs (new files, exclusive create):
  data/processed/execution/<id>_<ticker>/<stamp>IST.parquet   signal_*, exec_*, factor_F, level_g, verified,
                                                               stock_return (NaN outside verified data and on window ex-dates)
  data/processed/execution/windows_<stamp>IST.parquet          exclusion windows (D43 decision 2/3)
  data/manifests/d43_execution_<stamp>IST.json                 inputs/outputs SHA-256, windows SHA-256, git commit
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from atrp.common.config import PROJECT_ROOT, load_settings
from atrp.data.cache import safe_name, sha256_file, write_parquet_exclusive
from atrp.data.calendar import TradingCalendar, load_reconciliation, xbom_sessions
from atrp.data.constituents import ist_now
from atrp.data.price_levels import build_series, exclusion_window, load_level_reconciliation
from atrp.data.universe import exclusion_map, load_exclusions, load_order_file

WINDOW_EVENTS = ("demerger", "rights_issue", "yahoo_data_error")
WARMUP = 200          # D41: indicator warm-up sessions
MIN_VALID = 252       # D41: valid sessions required after warm-up


def _git() -> dict:
    run = lambda *a: subprocess.run(["git", *a], capture_output=True, text=True, cwd=PROJECT_ROOT).stdout.strip()
    return {"commit": run("rev-parse", "HEAD"), "dirty_worktree": bool(run("status", "--porcelain"))}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True, type=Path)
    args = ap.parse_args()
    s = load_settings()
    stamp = ist_now().strftime("%Y%m%dT%H%M%S")
    man = json.loads(args.manifest.read_text(encoding="utf-8"))
    order = load_order_file(s.universe_reduction.order_file, expected_seed=s.seeds["global"],
                            expected_size=s.universe.expected_constituents)
    excluded = exclusion_map(load_exclusions(PROJECT_ROOT / "config" / "universe_exclusions.yaml", order.isins))
    research = {e.yahoo_ticker for e in order.entries if e.isin not in excluded}
    rec_path = PROJECT_ROOT / "config" / "price_level_reconciliation.yaml"
    periods = load_level_reconciliation(rec_path)
    end = date(2026, 11, 9)
    base, _ = xbom_sessions(s.study_period.warmup_start, end)
    cal = TradingCalendar(base, load_reconciliation(PROJECT_ROOT / "config" / "calendar_reconciliation.yaml"),
                          start=s.study_period.warmup_start, end=end)
    sessions = cal.sessions(s.study_period.warmup_start, end)

    out = {"created_at": ist_now().isoformat(timespec="seconds"), "git": _git(),
           "unadjusted_manifest": args.manifest.as_posix(),
           "price_level_reconciliation": {"path": "config/price_level_reconciliation.yaml", "sha256": sha256_file(rec_path)},
           "inputs": [], "outputs": [], "windows": None, "d41_preview": []}
    windows = []
    for o in man["outputs"]:
        t = o["ticker"]
        if t not in research:
            continue
        p = PROJECT_ROOT / o["path"]
        if sha256_file(p) != o["sha256"]:
            print(f"REFUSED: SHA-256 mismatch for {p}")
            return 1
        recon = pd.read_parquet(p)
        tp = [lp for lp in periods if lp.ticker == t]
        if not tp:
            print(f"REFUSED: no reconciliation periods for {t}")
            return 1
        ser = build_series(recon, tp, rebuild_signal_from_exec=(t == "TRENT.NS"))
        # windows: boundary between two VERIFIED periods with an event that gets the window
        for a, b in zip(tp, tp[1:]):
            if a.status == b.status == "verified" and a.boundary_event in WINDOW_EVENTS:
                w = exclusion_window(sessions, b.start)
                windows.append({"ticker": t, "event_type": a.boundary_event, "ex_date": w.ex_date,
                                "exit_fill": w.exit_fill, "forced_decision": w.forced_decision,
                                "stock_return_nan": w.stock_return_nan, "evidence": a.evidence})
        # stock-level close-to-close return: only between two verified rows; NaN on window ex-dates
        close = ser["exec_close"]
        prev_ok = ser["verified"].shift(1, fill_value=False) & ser["verified"]
        ret = (close / close.shift(1) - 1.0).where(prev_ok)
        for w in windows:
            if w["ticker"] == t and w["stock_return_nan"] in ret.index:
                ret.loc[w["stock_return_nan"]] = np.nan
        ser["stock_return"] = ret
        path = s.paths.processed_dir / "execution" / f"{o['instrument_id']:03d}_{safe_name(t)}" / f"{stamp}IST.parquet"
        sha = write_parquet_exclusive(ser, path)
        out["inputs"].append({"ticker": t, "path": o["path"], "sha256": o["sha256"]})
        out["outputs"].append({"ticker": t, "path": path.resolve().relative_to(PROJECT_ROOT).as_posix(), "sha256": sha})
        valid = ser.index[ser["verified"] & ser["exec_close"].notna()]
        n = len(valid)
        out["d41_preview"].append({"ticker": t, "verified_start": str(min(valid)) if n else None,
                                   "verified_sessions": n, "after_warmup": max(0, n - WARMUP),
                                   "passes_252": n - WARMUP >= MIN_VALID})
    wdf = pd.DataFrame(windows).sort_values(["ticker", "ex_date"]).reset_index(drop=True)
    wpath = s.paths.processed_dir / "execution" / f"windows_{stamp}IST.parquet"
    out["windows"] = {"path": wpath.resolve().relative_to(PROJECT_ROOT).as_posix(),
                      "sha256": write_parquet_exclusive(wdf, wpath), "rows": len(wdf), "version": f"d43-{stamp}"}
    mpath = s.paths.manifests_dir / f"d43_execution_{stamp}IST.json"
    with open(mpath, "x", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2, default=str)

    print(f"manifest {mpath.relative_to(PROJECT_ROOT).as_posix()} (git {out['git']})")
    print(f"research stocks built: {len(out['outputs'])}; windows: {len(wdf)} -> {out['windows']['path']} "
          f"(sha256 {out['windows']['sha256'][:12]}...)")
    for _, w in wdf.iterrows():
        print(f"  window {w['ticker']:14s} {w['event_type']:16s} E={w['ex_date']} exit_fill(E-1)={w['exit_fill']} "
              f"forced_decision(E-2)={w['forced_decision']}")
    print("D41 preview (verified sessions; warm-up restarts at the verified start):")
    for d in out["d41_preview"]:
        if d["verified_start"] != "2014-01-01" or not d["passes_252"]:
            print(f"  {d['ticker']:14s} verified from {d['verified_start']}: {d['verified_sessions']} sessions, "
                  f"{d['after_warmup']} after warm-up -> {'PASS' if d['passes_252'] else 'FAIL (<252)'}")
    full = sum(1 for d in out["d41_preview"] if d["verified_start"] == "2014-01-01" and d["passes_252"])
    print(f"  ({full} other stocks verified from 2014-01-01 and passing)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
