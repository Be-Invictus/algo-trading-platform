"""M1c: investigate the installed yfinance version's adjustment behaviour from cached downloads.

Usage (PowerShell, from the project root; no network access):
    .\\.venv\\Scripts\\python.exe scripts\\investigate_adjustment.py

For every current 'ok' download (SHA-256 verified):
1. Split/bonus events (stock_splits != 0): close-to-close ratio across the ex-date. If ``close``
   were unadjusted, the ratio would be about 1/k; if split-adjusted, about 1 (a normal daily move).
2. Dividends: change points of adj_close/close. If adj_close is dividend-adjusted and close is
   not, the ratio changes only at dividend ex-dates.
3. Basic facts: first/last session, rows, NaNs per column, duplicate dates.
Prints facts only; interpretation goes into docs/data_sources.md.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from atrp.common.config import PROJECT_ROOT, load_settings
from atrp.data import db
from atrp.data.cache import read_download


def main() -> int:
    s = load_settings()
    conn = db.connect(s.paths.metadata_db)
    try:
        rows = conn.execute(
            "SELECT v.*, i.yahoo_ticker FROM v_current_download v JOIN instrument i USING (instrument_id)"
            " ORDER BY i.instrument_id").fetchall()
        frames = {r["yahoo_ticker"]: (r, read_download(r, PROJECT_ROOT)) for r in rows}
    finally:
        conn.close()

    print(f"{len(frames)} verified downloads; library {sorted({r['library_version'] for r, _ in frames.values()})}")
    print("\n== 1. History and data facts ==")
    print(f"{'ticker':15s} {'first':10s} {'last':10s} {'rows':>5s} {'dup':>3s} {'nan(c)':>6s} {'nan(any)':>8s} "
          f"{'zeroVol':>7s} {'splits':>6s} {'divs':>4s}")
    for t, (r, df) in frames.items():
        print(f"{t:15s} {min(df.index)!s:10s} {max(df.index)!s:10s} {len(df):5d} {int(df.index.duplicated().sum()):3d} "
              f"{int(df['close'].isna().sum()):6d} {int(df.isna().any(axis=1).sum()):8d} "
              f"{int((df['volume'] == 0).sum()):7d} {int((df['stock_splits'] != 0).sum()):6d} "
              f"{int((df['dividends'] != 0).sum()):4d}")

    print("\n== 2. Split/bonus events: close(ex) / close(prev session) ==")
    print(f"{'ticker':15s} {'ex-date':10s} {'k':>6s} {'close_prev':>11s} {'close_ex':>10s} {'ratio':>7s} "
          f"{'1/k':>6s} {'adjc ratio':>10s} {'vol_prev':>10s} {'vol_ex':>10s}")
    n_events = n_adjusted = 0
    for t, (_, df) in frames.items():
        d = df[~df.index.duplicated(keep="first")]
        for ex in d.index[d["stock_splits"] != 0]:
            pos = d.index.get_loc(ex)
            if pos == 0:
                continue
            prev = d.iloc[pos - 1]
            cur = d.loc[ex]
            k = float(cur["stock_splits"])
            ratio = cur["close"] / prev["close"]
            adj_ratio = cur["adj_close"] / prev["adj_close"]
            n_events += 1
            # A ratio far from 1/k and near 1 means close is already split-adjusted.
            if abs(np.log(ratio)) < abs(np.log(ratio * k)):
                n_adjusted += 1
            print(f"{t:15s} {ex!s:10s} {k:6.3f} {prev['close']:11.2f} {cur['close']:10.2f} {ratio:7.3f} "
                  f"{1 / k:6.3f} {adj_ratio:10.3f} {int(prev['volume']):10d} {int(cur['volume']):10d}")
    print(f"events: {n_events}; closer to 1 than to 1/k (i.e. close already split-adjusted): {n_adjusted}")

    print("\n== 3. adj_close / close change points vs dividend ex-dates ==")
    tot_cp = tot_on_div = tot_div = tot_div_with_cp = 0
    for t, (_, df) in frames.items():
        d = df[~df.index.duplicated(keep="first")].dropna(subset=["close", "adj_close"])
        ratio = d["adj_close"] / d["close"]
        change = ratio.pct_change().abs() > 1e-6
        cps = set(d.index[change.to_numpy()])
        divs = set(d.index[d["dividends"] != 0])
        on_div = len(cps & divs)
        # A dividend adjustment shows up as a ratio change on the ex-date itself.
        tot_cp += len(cps)
        tot_on_div += on_div
        tot_div += len(divs)
        tot_div_with_cp += len(divs & cps)
        if cps - divs:
            print(f"{t:15s} change points not on a dividend ex-date: {len(cps - divs)} "
                  f"(e.g. {sorted(cps - divs)[:3]})")
        if t == s.universe.benchmark:
            print(f"{t:15s} index: dividends={len(divs)}, ratio min/max {ratio.min():.6f}/{ratio.max():.6f}")
    print(f"total change points: {tot_cp}; on a dividend ex-date: {tot_on_div}; "
          f"dividend ex-dates: {tot_div}; dividend ex-dates with a change point: {tot_div_with_cp}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
