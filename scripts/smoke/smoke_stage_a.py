"""Phase 0 Stage A smoke test (PLANNING §5): imports, Parquet round trip, sqlite version,
small real yfinance download of RELIANCE.NS and ^NSEI. Prints facts only; writes nothing
under data/ (Parquet round trip uses a temporary directory).

Run:  python scripts\\smoke\\smoke_stage_a.py
"""
from __future__ import annotations

import importlib
import platform
import sqlite3
import sys
import tempfile
from pathlib import Path

PACKAGES = ["pandas", "numpy", "pyarrow", "yaml", "dotenv", "pytest", "sklearn", "scipy",
            "yfinance", "matplotlib", "plotly"]


def main() -> int:
    print(f"python          {sys.version.split()[0]} ({platform.architecture()[0]}) {sys.executable}")
    print(f"platform        {platform.platform()}")
    print(f"sqlite3 library {sqlite3.sqlite_version}")
    for name in PACKAGES:
        mod = importlib.import_module(name)
        print(f"import {name:<10} {getattr(mod, '__version__', '?')}")

    import pandas as pd
    import yfinance as yf
    from scipy.stats import wilcoxon

    # Parquet round trip (tz-aware IST index)
    df = pd.DataFrame({"close": [1.5, 2.5, 3.5]},
                      index=pd.date_range("2026-11-02", periods=3, tz="Asia/Kolkata", name="ts"))
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "roundtrip.parquet"
        df.to_parquet(p)
        back = pd.read_parquet(p)
    pd.testing.assert_frame_equal(df, back, check_freq=False)
    print(f"parquet         round trip OK (index tz preserved: {back.index.tz})")

    # scipy Wilcoxon availability (used later for H1-H3)
    res = wilcoxon([0.1, 0.2, -0.05, 0.3, 0.15], alternative="greater")
    print(f"scipy wilcoxon  OK (p={res.pvalue:.4f} on fixed toy data)")

    # Small real download
    start, end = "2026-10-01", "2026-11-10"  # yfinance treats end as exclusive
    for sym in ["RELIANCE.NS", "^NSEI"]:
        d = yf.download(sym, start=start, end=end, interval="1d", auto_adjust=False,
                        actions=True, progress=False, multi_level_index=False)
        print(f"\n--- {sym}  requested [{start}, {end})")
        if d is None or d.empty:
            print("EMPTY RESULT")
            continue
        print(f"rows            {len(d)}")
        print(f"returned range  {d.index.min().date()} -> {d.index.max().date()}")
        print(f"index dtype/tz  {d.index.dtype} / tz={d.index.tz}")
        print(f"columns         {list(d.columns)}")
        print(f"missing values  {d.isna().sum().to_dict()}")
        print(d.tail(3).round(2).to_string())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
