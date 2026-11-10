"""M1d: build reconstructed-unadjusted series and the corporate-action table (no network).

Usage (PowerShell, from the project root):
    .\\.venv\\Scripts\\python.exe scripts\\build_unadjusted.py

Inputs: current SHA-256-verified downloads of the snapshot-1 members + benchmark (raw Parquet is
only read, never modified). Calendar: D35 TradingCalendar (for ex-date checks).
Outputs (new files, exclusive create; never overwritten):
  data/processed/prices/<id>_<ticker>/<stamp>IST.parquet
  data/processed/corporate_actions/<stamp>IST.parquet
  data/manifests/m1d_unadjusted_<stamp>IST.json   (inputs + SHA-256, outputs + SHA-256, git commit)
Prints validation results; flags are recorded, never acted on.
"""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import date

import numpy as np
import pandas as pd

from atrp.common.config import PROJECT_ROOT, load_settings
from atrp.data import db
from atrp.data.cache import read_download, safe_name, sha256_file, write_parquet_exclusive
from atrp.data.calendar import TradingCalendar, load_reconciliation, xbom_sessions
from atrp.data.constituents import ist_now
from atrp.data.corporate_actions import (apply_overrides, dividend_consistency, load_ratio_overrides,
                                         missing_split_candidates, reconstruct_unadjusted, split_events,
                                         validate_split_events)


def _git() -> dict:
    head = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=PROJECT_ROOT).stdout.strip()
    dirty = bool(subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True,
                                cwd=PROJECT_ROOT).stdout.strip())
    return {"commit": head, "dirty_worktree": dirty}


def main() -> int:
    s = load_settings()
    stamp = ist_now().strftime("%Y%m%dT%H%M%S")
    conn = db.connect(s.paths.metadata_db)
    try:
        rows = conn.execute(
            "SELECT v.*, i.yahoo_ticker, i.isin FROM v_current_download v JOIN instrument i USING (instrument_id)"
            " WHERE i.instrument_id IN (SELECT instrument_id FROM snapshot_member WHERE snapshot_id = 1)"
            "    OR i.yahoo_ticker = ? ORDER BY i.instrument_id", (s.universe.benchmark,)).fetchall()
        frames = {r["instrument_id"]: (r, read_download(r, PROJECT_ROOT)) for r in rows}
    finally:
        conn.close()
    end = max(date.fromisoformat(r["requested_end"]) for r, _ in frames.values())
    base, _ = xbom_sessions(s.study_period.warmup_start, end)
    cal = TradingCalendar(base, load_reconciliation(PROJECT_ROOT / "config" / "calendar_reconciliation.yaml"),
                          start=s.study_period.warmup_start, end=end)
    sessions = set(cal.sessions(s.study_period.warmup_start, end))

    out_dir = s.paths.processed_dir / "prices"
    ov_path = PROJECT_ROOT / "config" / "corporate_action_overrides.yaml"
    overrides = load_ratio_overrides(ov_path) if ov_path.is_file() else []
    manifest = {"created_at": ist_now().isoformat(timespec="seconds"), "git": _git(),
                "ratio_overrides": {"path": "config/corporate_action_overrides.yaml",
                                    "sha256": sha256_file(ov_path) if ov_path.is_file() else None,
                                    "applied": [f"{o.ticker} {o.ex_date}: {o.served_ratio} -> {o.approved_ratio}"
                                                for o in overrides]},
                "method": "unadj = split_adj * F_t; F_t = product of served stock_splits ratios with ex-date > t; "
                          "volume / F_t; dividend_unadj = dividends * F_t (D42 assumption); float64, no rounding",
                "inputs": [], "outputs": [], "corporate_actions": None}
    ca_rows, n_events, issues, flags, div_stats = [], 0, [], [], []
    for iid, (r, df) in frames.items():
        t = r["yahoo_ticker"]
        served = split_events(df)
        ev = apply_overrides(served, overrides, t)
        served_by_date = {e.ex_date: e.ratio for e in served}
        n_events += len(ev)
        for v in validate_split_events(df, ev, sessions=sessions):
            ca_rows.append({"instrument_id": iid, "ticker": t, "isin": r["isin"], "action": "split_or_bonus",
                            "ex_date": v["ex_date"], "value": v["ratio"], "served_value": served_by_date[v["ex_date"]],
                            "fraction": v["fraction"], "download_id": r["download_id"],
                            "issues": "; ".join(v["issues"])})
            if v["issues"]:
                issues.append((t, v["ex_date"], v["issues"]))
        for f in missing_split_candidates(df, ev):
            flags.append((t, f["date"], f["close_ratio"], f["candidate_k"]))
        rec = reconstruct_unadjusted(df, ev)
        dc = dividend_consistency(df)
        for d, x in dc.iterrows():
            ca_rows.append({"instrument_id": iid, "ticker": t, "isin": r["isin"], "action": "dividend",
                            "ex_date": d, "value": x["dividend"], "served_value": x["dividend"], "fraction": None,
                            "download_id": r["download_id"],
                            "issues": "" if (np.isfinite(x["rel_diff"]) and abs(x["rel_diff"]) <= 0.01)
                            else f"implied dividend differs: rel_diff={x['rel_diff']:.4g}"})
            div_stats.append(x["rel_diff"])
        path = out_dir / f"{iid:03d}_{safe_name(t)}" / f"{stamp}IST.parquet"
        sha = write_parquet_exclusive(rec, path)
        manifest["inputs"].append({"instrument_id": iid, "ticker": t, "download_id": r["download_id"],
                                   "parquet_path": r["parquet_path"], "content_sha256": r["content_sha256"]})
        manifest["outputs"].append({"instrument_id": iid, "ticker": t,
                                    "path": path.resolve().relative_to(PROJECT_ROOT).as_posix(), "sha256": sha,
                                    "rows": len(rec), "split_events": len(ev),
                                    "max_factor_F": float(rec["factor_F"].max())})
    ca = pd.DataFrame(ca_rows).sort_values(["instrument_id", "ex_date", "action"]).reset_index(drop=True)
    ca_path = s.paths.processed_dir / "corporate_actions" / f"{stamp}IST.parquet"
    manifest["corporate_actions"] = {"path": ca_path.resolve().relative_to(PROJECT_ROOT).as_posix(),
                                     "sha256": write_parquet_exclusive(ca, ca_path), "rows": len(ca)}
    man_path = s.paths.manifests_dir / f"m1d_unadjusted_{stamp}IST.json"
    man_path.parent.mkdir(parents=True, exist_ok=True)
    with open(man_path, "x", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=2, default=str)

    d = pd.Series(div_stats, dtype=float)
    print(f"manifest {man_path.relative_to(PROJECT_ROOT).as_posix()} (git {manifest['git']})")
    print(f"ratio overrides applied: {manifest['ratio_overrides']['applied']}")
    print(f"instruments {len(frames)}; split/bonus events {n_events}; dividends {len(d)}; "
          f"corporate-action rows {len(ca)} -> {manifest['corporate_actions']['path']}")
    print(f"split events with issues: {len(issues)}")
    for t, dt, i in issues:
        print(f"  {t} {dt}: {i}")
    print(f"possible unrecorded split/bonus (flag only, not applied): {len(flags)}")
    for t, dt, r_, k in flags:
        print(f"  {t} {dt} close_ratio={r_:.4f} ~ 1/{k}")
    print(f"dividend consistency vs adj_close: computable {int(d.notna().sum())}/{len(d)}; "
          f"|rel_diff|<=1%: {int((d.abs() <= 0.01).sum())}; max |rel_diff| {d.abs().max():.4g}; "
          f"median |rel_diff| {d.abs().median():.3g}")
    worst = ca[(ca['action'] == 'dividend') & (ca['issues'] != '')]
    for _, w in worst.head(10).iterrows():
        print(f"  {w['ticker']} {w['ex_date']} dividend {w['value']}: {w['issues']}")
    big_f = sorted(manifest["outputs"], key=lambda o: -o["max_factor_F"])[:3]
    print("largest F: " + ", ".join(f"{o['ticker']}={o['max_factor_F']!r}" for o in big_f))
    return 0


if __name__ == "__main__":
    sys.exit(main())
