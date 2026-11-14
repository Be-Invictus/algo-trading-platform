"""S3-2: build config/risk_free.yaml from the saved official RBI Handbook XLSX files (PLANNING §6.3, D15).

Usage (PowerShell, from the project root):
    .\\.venv\\Scripts\\python.exe scripts\\build_risk_free.py

Inputs: the RBI download manifest data/manifests/rbi_tbill91_handbook_20261114T134131IST.json; every listed XLSX is
SHA-256-verified before it is read (originals are never modified). Decisions (student, 2026-11-14): use the 564
available official auctions; the uncovered periods 2015-01-01..2015-07-01 and 2026-06-25..2026-11-09 are documented
limitations; nothing is interpolated, filled or substituted.
Outputs (new files, exclusive create; never overwritten):
  data/processed/risk_free/rbi_tbill91_auctions_<stamp>IST.csv   (one row per auction, with source editions)
  data/manifests/risk_free_<stamp>IST.json
  config/risk_free.yaml                                           (refuses to run if it already exists)
No network.
"""
from __future__ import annotations

import csv
import hashlib
import json
import subprocess
import sys
from datetime import date

from atrp.common.config import PROJECT_ROOT, file_sha256, load_settings
from atrp.data.constituents import ist_now
from atrp.data.risk_free import (combine, compounds_back, daily_rate, gap_bounds, parse_handbook_xlsx,
                                 period_average, wednesdays, window_yields)

DOWNLOAD_MANIFEST = PROJECT_ROOT / "data" / "manifests" / "rbi_tbill91_handbook_20261114T134131IST.json"
GAP_MANIFEST = PROJECT_ROOT / "data" / "manifests" / "rbi_tbill91_gapsources_20261114T134755IST.json"
CONFIG = PROJECT_ROOT / "config" / "risk_free.yaml"
WINDOW = (date(2015, 1, 1), date(2026, 11, 9))          # approved (Q3, 2026-11-14)


def _git() -> dict:
    run = lambda *a: subprocess.run(["git", *a], capture_output=True, text=True, cwd=PROJECT_ROOT).stdout.strip()
    return {"commit": run("rev-parse", "HEAD"), "dirty_worktree": bool(run("status", "--porcelain"))}


def main() -> int:
    if CONFIG.exists():
        print(f"REFUSED: {CONFIG.relative_to(PROJECT_ROOT)} already exists (frozen config is never overwritten)",
              file=sys.stderr)
        return 1
    s = load_settings()
    spy = s.market.sessions_per_year
    if WINDOW[0] != s.study_period.start:
        print("REFUSED: approved window start differs from settings.study_period.start", file=sys.stderr)
        return 1
    dl = json.loads(DOWNLOAD_MANIFEST.read_text(encoding="utf-8"))
    tables, inputs = [], []
    for f in sorted(dl["files"], key=lambda f: f["edition_year"]):
        path = PROJECT_ROOT / f["original"]["path"]
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != f["original"]["sha256"]:
            print(f"REFUSED: SHA-256 mismatch for {path.name}", file=sys.stderr)
            return 1
        t = parse_handbook_xlsx(path)
        tables.append(t)
        inputs.append({"edition_year": f["edition_year"], "table": f["table"], "path": f["original"]["path"],
                       "sha256": actual, "source_url": f["source_url"], "auctions": len(t.auctions),
                       "no_yield_rows": [[d.isoformat(), v] for d, v in t.no_yield_rows]})
    series = combine(tables)
    win = window_yields(series, *WINDOW)
    obs = list(win.values())
    y_bar = period_average(obs)
    rf = daily_rate(y_bar, spy)
    if not compounds_back(rf, spy, y_bar):
        print("REFUSED: daily-rate reconciliation failed", file=sys.stderr)
        return 1
    first, last = min(win), max(win)
    gaps = [(WINDOW[0], date.fromordinal(first.toordinal() - 1)), (date.fromordinal(last.toordinal() + 1), WINDOW[1])]
    gaps = [(a, b) for a, b in gaps if a <= b]
    missing = sum(wednesdays(a, b) for a, b in gaps)
    lo, hi = gap_bounds(obs, missing)
    no_yield_in_window = [(d, v, f) for d, v, f in series.no_yield_rows if WINDOW[0] <= d <= WINDOW[1]]
    stamp = ist_now().strftime("%Y%m%dT%H%M%S")

    out_dir = s.paths.processed_dir / "risk_free"
    out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = out_dir / f"rbi_tbill91_auctions_{stamp}IST.csv"
    with open(csv_path, "x", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["auction_date", "implicit_yield_percent", "in_approved_window", "source_editions"])
        for d, y in series.yields.items():
            w.writerow([d.isoformat(), repr(y), WINDOW[0] <= d <= WINDOW[1], ";".join(series.sources[d])])
    csv_sha = file_sha256(csv_path)

    man = {"dataset_id": f"risk_free_{stamp}IST", "created_at": ist_now().isoformat(timespec="seconds"), "git": _git(),
           "method": "y_bar = mean of RBI 91-day T-bill implicit yields at cut-off (percent/100) for auction dates in "
                     "the approved window (inclusive); rf_daily = (1 + y_bar)^(1/252) - 1",
           "download_manifest": {"path": DOWNLOAD_MANIFEST.relative_to(PROJECT_ROOT).as_posix(),
                                 "sha256": file_sha256(DOWNLOAD_MANIFEST)},
           "gap_sources_manifest": {"path": GAP_MANIFEST.relative_to(PROJECT_ROOT).as_posix(),
                                    "sha256": file_sha256(GAP_MANIFEST)} if GAP_MANIFEST.exists() else None,
           "inputs": inputs,
           "combined": {"unique_auctions": len(series.yields), "first": min(series.yields).isoformat(),
                        "last": max(series.yields).isoformat(),
                        "dates_in_two_editions": sum(len(v) > 1 for v in series.sources.values()),
                        "conflicting_overlaps": 0},
           "window": {"start": WINDOW[0].isoformat(), "end": WINDOW[1].isoformat(), "n": len(obs),
                      "first": first.isoformat(), "last": last.isoformat()},
           "result": {"y_bar": y_bar, "rf_daily": rf, "sessions_per_year": spy},
           "outputs": [{"path": csv_path.relative_to(PROJECT_ROOT).as_posix(), "sha256": csv_sha}]}

    lines = [
        "# config/risk_free.yaml — risk-free rate (PLANNING §6.3, D15). FROZEN METHODOLOGY CONFIG (CLAUDE.md \"Ask before\").",
        "# GENERATED by scripts/build_risk_free.py from the saved official RBI files; do not edit by hand.",
        "# Decisions (student, 2026-11-14): use the available official auctions; the uncovered periods are documented",
        "# limitations; nothing interpolated, forward-filled or substituted (no other tenor or yield measure).",
        "",
        "schema_version: 1",
        "status: frozen",
        "mode: period_average",
        'instrument: "RBI 91-day Treasury Bill, implicit yield at cut-off price (auction-wise)"',
        'source: "RBI Handbook of Statistics on Indian Economy, table Auctions of 91-Day Government of India Treasury '
        'Bills, editions 2016-2026 (XLSX)"',
        "source_day_count: actual_365            # RBI note: implicit yield based on actual/365 day count convention",
        f"sessions_per_year: {spy}                  # settings.market.sessions_per_year (252 everywhere)",
        "daily_conversion: geometric             # rf_daily = (1 + y_bar)^(1/252) - 1; (1 + rf_daily)^252 - 1 == y_bar",
        "approved_window:                        # approved research window (Q3); NOT shortened",
        f"  start: {WINDOW[0].isoformat()}",
        f"  end: {WINDOW[1].isoformat()}",
        "observed_sample:                        # auctions actually available in machine-readable official form",
        f"  first_auction: {first.isoformat()}",
        f"  last_auction: {last.isoformat()}",
        f"  n_observations: {len(obs)}",
        "uncovered_periods:                      # no official machine-readable data obtained; NOT filled",
    ]
    for a, b in gaps:
        lines += [f"  - start: {a.isoformat()}", f"    end: {b.isoformat()}",
                  f"    estimated_missing_auctions: {wednesdays(a, b)}   # Wednesdays in the period (estimate only)"]
    lines.append("excluded_published_no_yield:            # published rows without a numeric yield; excluded, never filled")
    for d, v, f in no_yield_in_window:
        lines.append(f'  - {{auction_date: {d.isoformat()}, published: "{v}", file: "{f}"}}')
    lines += [
        f"y_bar: {y_bar!r}",
        f"y_bar_percent: {y_bar * 100!r}",
        f"rf_daily: {rf!r}",
        "sensitivity:                           # reported only: every missing auction at the observed min / max yield",
        f"  estimated_missing_auctions: {missing}",
        f"  y_bar_if_all_missing_at_min: {lo!r}",
        f"  y_bar_if_all_missing_at_max: {hi!r}",
        "provenance:",
        f'  download_manifest: "{DOWNLOAD_MANIFEST.relative_to(PROJECT_ROOT).as_posix()}"',
        f'  computation_manifest: "data/manifests/risk_free_{stamp}IST.json"',
        f'  observations_csv: "{csv_path.relative_to(PROJECT_ROOT).as_posix()}"',
        f'  observations_csv_sha256: "{csv_sha}"',
        "limitations: >-",
        "  The RBI series used is NOT complete for the approved window: no official machine-readable data was obtained for",
        f"  {gaps[0][0]}..{gaps[0][1]} (2015 Handbook edition published as PDF only) or {gaps[-1][0]}..{gaps[-1][1]} (after",
        "  the latest Handbook edition). y_bar is the mean of the available auctions only; the sensitivity bounds above",
        "  show the largest possible effect of the gaps. Like every period average, y_bar uses yields from the whole",
        "  window (after the fact); it is an evaluation benchmark, not a trading input (§6.3).",
        "",
    ]
    with open(CONFIG, "x", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines))
    man["outputs"].append({"path": "config/risk_free.yaml", "sha256": file_sha256(CONFIG)})
    mpath = s.paths.manifests_dir / f"risk_free_{stamp}IST.json"
    with open(mpath, "x", encoding="utf-8") as fh:
        json.dump(man, fh, indent=1)

    print(f"editions {len(tables)}; unique auctions {len(series.yields)} ({min(series.yields)}..{max(series.yields)}); "
          f"in window {len(obs)} ({first}..{last})")
    print(f"y_bar = {y_bar!r} ({y_bar * 100:.4f}%); rf_daily = {rf!r} ({rf * 100:.6f}%); "
          f"(1+rf_daily)^{spy}-1 = {(1 + rf) ** spy - 1!r}")
    print(f"uncovered: {gaps}; estimated missing auctions {missing}; bounds {lo * 100:.4f}%..{hi * 100:.4f}%")
    print(f"excluded published no-yield rows in window: {[(str(d), v) for d, v, _ in no_yield_in_window]}")
    print(f"config {CONFIG.relative_to(PROJECT_ROOT)} sha256 {file_sha256(CONFIG)}\ncsv {csv_path.relative_to(PROJECT_ROOT)}"
          f"\nmanifest {mpath.relative_to(PROJECT_ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
