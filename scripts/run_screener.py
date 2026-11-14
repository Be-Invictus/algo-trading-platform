"""M5 screener run (display only; D51, D52): the research universe ranked by the frozen signal_consensus rule.

Usage (PowerShell, from the project root):
    .\\.venv\\Scripts\\python.exe scripts\\run_screener.py

Inputs (read only, all SHA-256 checked): config/strategies.yaml (strategies + screener), the research universe
(config/universe_order.yaml minus config/universe_exclusions.yaml), config/d41_eligibility.yaml (displayed column),
the D43 execution build it names (via atrp.data.signals.load_signals), the M1d unadjusted manifest named by that
build, and the current downloads in data/atrp.sqlite (opened read-only). D is the earliest requested_end of the
research universe's current downloads; the build must have been made from exactly those downloads.
Outputs (new files, exclusive-create, never overwritten):
    data/processed/screener/screener_<stamp>IST.csv
    data/manifests/screener_<stamp>IST.json
No network. Feeds no hypothesis test, backtest, eligibility or universe decision.
"""
from __future__ import annotations

import json
import sqlite3
import subprocess
import sys

import pandas as pd

from atrp.common.config import PROJECT_ROOT, file_sha256, load_settings
from atrp.data.calendar import TradingCalendar, load_reconciliation, xbom_sessions
from atrp.data.constituents import ist_now
from atrp.data.signals import execution_manifest, load_signals
from atrp.data.universe import exclusion_map, load_d41_eligibility, load_exclusions, load_order_file
from atrp.screener.core import DATA_STATUS, StockInput, common_as_of, screen, write_csv
from atrp.screener.provenance import requested_ends_from_chain
from atrp.strategies.config import load_strategies_config

RECON = PROJECT_ROOT / "config" / "calendar_reconciliation.yaml"
ELIG = PROJECT_ROOT / "config" / "d41_eligibility.yaml"
EXCL = PROJECT_ROOT / "config" / "universe_exclusions.yaml"


def _git() -> dict:
    run = lambda *a: subprocess.run(["git", *a], capture_output=True, text=True, cwd=PROJECT_ROOT).stdout.strip()
    return {"commit": run("rev-parse", "HEAD"), "dirty_worktree": bool(run("status", "--porcelain"))}


def _plain(v):
    """Read-only config views -> plain JSON-serialisable values."""
    if hasattr(v, "keys"):
        return {k: _plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    return v


def _rel(p) -> str:
    return p.resolve().relative_to(PROJECT_ROOT.resolve()).as_posix()


def main() -> int:
    s = load_settings()
    cfg = load_strategies_config()
    ur = s.universe_reduction
    order = load_order_file(ur.order_file, expected_seed=s.seeds["global"],
                            expected_size=s.universe.expected_constituents)
    excl = exclusion_map(load_exclusions(EXCL, order.isins))
    research = [i for i in order.isins if i not in excl]
    d41 = {st.isin: st for st in load_d41_eligibility(ELIG, research)}
    tickers = [d41[i].ticker for i in research]

    exec_man = execution_manifest()                                  # SHA-256 checked against d41_eligibility.yaml
    em = json.loads(exec_man.read_text(encoding="utf-8"))
    unadj = PROJECT_ROOT / em["unadjusted_manifest"]
    um = json.loads(unadj.read_text(encoding="utf-8"))
    conn = sqlite3.connect(f"file:{s.paths.metadata_db.as_posix()}?mode=ro", uri=True)   # read-only
    conn.row_factory = sqlite3.Row
    try:
        current = {r["yahoo_ticker"]: dict(r) for r in conn.execute(
            "SELECT i.yahoo_ticker, v.download_id, v.content_sha256, v.requested_start, v.requested_end, "
            "v.returned_end, v.parquet_path, v.retrieved_at FROM v_current_download v "
            "JOIN instrument i USING (instrument_id)")}
    finally:
        conn.close()
    ends = requested_ends_from_chain(tickers, um["inputs"], current)

    start = s.study_period.warmup_start
    cal_end = min(ends.values())
    base, xver = xbom_sessions(start, cal_end)
    cal = TradingCalendar(base, load_reconciliation(RECON), start=start, end=cal_end)
    asof = common_as_of(ends, cal)

    loads, stocks = {}, []
    for isin in research:
        st = d41[isin]
        ld = load_signals(st.ticker, cal, manifest=exec_man)
        loads[st.ticker] = ld
        stocks.append(StockInput(st.ticker, isin, ld.signals, st.eligible, st.reason))
    res = screen(stocks, asof, cfg)

    stamp = ist_now().strftime("%Y%m%dT%H%M%S")
    odir = s.paths.processed_dir / "screener"
    odir.mkdir(parents=True, exist_ok=True)
    out = odir / f"screener_{stamp}IST.csv"
    write_csv(res, out)
    manifest = {
        "dataset_id": f"screener_{stamp}IST", "created_at": ist_now().isoformat(timespec="seconds"), "git": _git(),
        "purpose": "M5 screener (display only; feeds no hypothesis, backtest, eligibility or universe decision)",
        "label": res.label, "data_status": DATA_STATUS, "freshness_note": res.freshness_note,
        "config": {"path": _rel(cfg.path), "sha256": cfg.sha256, "screener": _plain(cfg.screener)},
        "as_of": {"rule": "latest_common_session", "data_end_D": asof.data_end.isoformat(),
                  "as_of_session": asof.as_of.isoformat(),
                  "requested_end_semantics": "inclusive (atrp.data.providers.base.DownloadMeta; the yfinance "
                                             "provider requests end + 1 day because yfinance's end is exclusive)",
                  "distinct_requested_ends": sorted({d.isoformat() for d in ends.values()})},
        "data_end_source": [{"ticker": t, "download_id": current[t]["download_id"],
                             "requested_start": current[t]["requested_start"],
                             "requested_end": current[t]["requested_end"], "returned_end": current[t]["returned_end"],
                             "retrieved_at": current[t]["retrieved_at"], "raw_path": current[t]["parquet_path"],
                             "content_sha256": current[t]["content_sha256"]} for t in tickers],
        "provenance_chain": {"execution_manifest": {"path": _rel(exec_man), "sha256": file_sha256(exec_man)},
                             "unadjusted_manifest": {"path": _rel(unadj), "sha256": file_sha256(unadj)},
                             "check": "every research stock's execution-build input download == its current download"},
        "calendar": {"source": f"exchange_calendars XBOM {xver} + config/calendar_reconciliation.yaml",
                     "reconciliation_sha256": file_sha256(RECON), "start": start.isoformat(),
                     "end": cal_end.isoformat()},
        "universe": {"research": len(research), "excluded_by_decision": sorted(excl),
                     "d41_eligibility": {"path": _rel(ELIG), "sha256": file_sha256(ELIG)}},
        "signal_files": [{"ticker": t, "path": ld.file, "sha256": ld.file_sha256} for t, ld in loads.items()],
        "counts": {"ranked": len(res.ranked), "unranked": len(res.unranked)},
        "output": {"path": _rel(out), "sha256": file_sha256(out), "rows": len(res.table)},
    }
    mpath = s.paths.manifests_dir / f"screener_{stamp}IST.json"
    with open(mpath, "x", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=2)
        fh.write("\n")

    print(res.label)
    print(res.freshness_note)
    print(f"D (earliest requested data end) = {asof.data_end}; common as-of session = {asof.as_of}; "
          f"ranked {len(res.ranked)}, unranked {len(res.unranked)} of {len(res.table)} research stocks")
    show = ["rank", "ticker", "strategies_long", *res.strategies, "ma_trend_strength", "d41_note",
            "unranked_reason"]
    with pd.option_context("display.max_rows", 200, "display.width", 200):
        print(res.table[show].to_string(index=False))
    print(f"wrote {_rel(out)}\nwrote {_rel(mpath)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
