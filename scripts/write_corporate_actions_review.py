"""M1d: write config/corporate_actions_review.yaml from the M1d outputs (run once; no network).

Usage:
    .\\.venv\\Scripts\\python.exe scripts\\write_corporate_actions_review.py ^
        --unadjusted data\\manifests\\m1d_unadjusted_<stamp>IST.json ^
        --bhavcopy  data\\manifests\\m1d_bhavcopy_<stamp>IST.json

Combines: automatic event checks (corporate-action table), bhavcopy per-event ratio checks and
per-instrument level checks, and the curated evidence below. Refuses to overwrite an existing file.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd
import yaml

from atrp.common.config import PROJECT_ROOT
from atrp.data.bhavcopy import CLOSE_REL_TOL

OUT = PROJECT_ROOT / "config" / "corporate_actions_review.yaml"

DEMERGERS = [
    {"ticker": "TMPV.NS", "isin": "INE155A01022", "event": "Tata Motors demerger (commercial vehicles)",
     "ex_date": "2025-10-14", "status": "confirmed (NSE primary)", "treatment": "excluded from the research universe (student decision, option C; config/universe_exclusions.yaml)",
     "evidence": ["NSE/FAOP/70615 (2025-10-03): scheme of arrangement (demerger), ex-date and effective date 2025-10-14",
                  "NSE/FAOP/70882 (2025-10-17): symbol TATAMOTORS -> TMPV; Tata Motors Ltd -> Tata Motors Passenger Vehicles Ltd; w.e.f. 2025-10-24",
                  "NSE/CML/71208 (2025-11-10): 'Tata Motors Passenger Vehicles Limited (Formerly known as Tata Motors Limited)'; resulting company 'Tata Motors Limited (Formerly known as TML Commercial Vehicles Limited)'",
                  "Yahoo TMPV.NS (download 45): history from 2014 under the old ISIN; -40.2% on 2025-10-14, no adjustment recorded",
                  "Bhavcopy: TMPV.NS reconstructed closes equal the official TATAMOTORS closes on 2025-10-13/14/23 and TMPV on 2025-10-24 (pre-demerger combined-company prices)",
                  "Yahoo TATAMOTORS.NS: not served (download 52, status error: 'possibly delisted')",
                  "Yahoo TMCV.NS (download 53, investigation only): 246 rows from 2025-11-12",
                  "Resulting company's equity ISIN INE1TAE01010: secondary sources only (unverified)"]},
]
CANDIDATES = [  # hidden (unrecorded) Yahoo adjustments found by the bhavcopy check: decision needed
    {"ticker": "RELIANCE.NS", "note": "Reconstructed closes are constantly -8.567% (to 2017-09-28) and -7.700% (2020-08-21..2023-07-19) below official; exact from 2023-07-20. Consistent with unrecorded Yahoo adjustments for a rights issue (between 2017-09-28 and 2020-08-21) and the Jio Financial demerger (2023-07-20). Not verified with NSE sources."},
    {"ticker": "ITC.NS", "note": "Constantly -3.708% below official to 2025-01-03; exact from 2025-01-06. Consistent with an unrecorded adjustment for the ITC Hotels demerger. Not verified with NSE sources."},
    {"ticker": "BHARTIARTL.NS", "note": "-9.874% to 2017-09-28, -1.843% at 2020-08-21/24; exact from 2023-07-19. Consistent with unrecorded adjustments (e.g. rights issues). Not verified."},
    {"ticker": "ADANIENT.NS", "note": "-84.672% at 2015-06-02 and earlier, -45.510% 2015-06-03..2017-09-28; exact from 2020-08-21. Consistent with unrecorded demerger adjustments; real -82.8% price change 2015-06-02 -> 06-03 (637.00 -> 109.75). Not verified."},
    {"ticker": "GRASIM.NS", "note": "-22.848% to 2015-09-14; exact from 2017-09-06. Unrecorded adjustment in between. Not verified."},
    {"ticker": "TATASTEEL.NS", "note": "-4.726% to 2017-09-28; exact from 2020-08-21. Unrecorded adjustment in between. Not verified."},
    {"ticker": "TECHM.NS", "note": "-50.000% at 2014-01-02 only; exact from 2015-06-02. Unrecorded k=2-like adjustment in between. Not verified."},
    {"ticker": "TMPV.NS", "note": "-1.061% at 2014-01-02 only; exact from 2015-06-02 (already excluded, option C)."},
    {"ticker": "BAJFINANCE.NS", "note": "Recorded k=2 on 2025-06-16; official prev/ex ratio 9.948 vs reconstructed 1.990 -> implied k = 10 (recorded x 5.0000). Reconstructed closes before 2025-06-16 are -80%/-90% below official. Yahoo stock_splits value appears wrong. Needs NSE primary evidence + student approval before any change."},
    {"ticker": "BAJAJFINSV.NS", "note": "-50.000% below official to 2020-08-24; exact from 2023-07-19; the recorded event 2022-09-13 (k=5) lies in between -> suspected true k = 10. Needs NSE primary evidence + student approval."},
    {"ticker": "TRENT.NS", "note": "+50.000% above official on every sampled date to 2025-12-31; exact from 2026-01-01. Yahoo records k=1.5 on 2026-06-04 but applied the adjustment only back to 2026-01-01, creating an artificial -33% split-adjusted return on 2026-01-01 (flagged by the missing-event detector). Yahoo data error. Needs NSE evidence + student decision."},
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--unadjusted", type=Path, required=True)
    ap.add_argument("--bhavcopy", type=Path, required=True)
    a = ap.parse_args()
    if OUT.exists():
        print(f"REFUSED: {OUT} exists (committed review); not overwritten")
        return 1
    um = json.loads(a.unadjusted.read_text(encoding="utf-8"))
    bm = json.loads(a.bhavcopy.read_text(encoding="utf-8"))
    ca = pd.read_parquet(PROJECT_ROOT / um["corporate_actions"]["path"])
    res = pd.read_csv(PROJECT_ROOT / bm["comparisons_csv"], parse_dates=["date"])
    res["date"] = res["date"].dt.date.astype(str)

    events = []
    for _, e in ca[ca["action"] == "split_or_bonus"].iterrows():
        g = res[res["ticker"] == e["ticker"]].set_index("date")
        ex = str(e["ex_date"])
        prev = [d for d in g.index if d < ex]
        status = "not sampled by bhavcopy"
        if ex in g.index and prev:
            p = max(prev)
            bh = g.loc[p, "bhav_close"] / g.loc[ex, "bhav_close"]
            rc = g.loc[p, "recon_close"] / g.loc[ex, "recon_close"]
            if p >= str(pd.Timestamp(ex) - pd.Timedelta(days=10))[:10]:
                ok = abs(rc / bh - 1) <= CLOSE_REL_TOL
                status = (f"bhavcopy {'CONFIRMED' if ok else 'MISMATCH'}: official prev/ex ratio {bh:.4f}, "
                          f"reconstructed {rc:.4f} ({p} -> {ex})")
        events.append({"ticker": e["ticker"], "isin": e["isin"], "ex_date": ex, "ratio_served": float(e["value"]),
                       "fraction": e["fraction"], "automatic_checks": e["issues"] or "pass", "verification": status,
                       "download_id": int(e["download_id"])})
    div = ca[ca["action"] == "dividend"]
    doc = {
        "about": "M1d corporate-action review (D42). Generated by scripts/write_corporate_actions_review.py; "
                 "evidence curated. Nothing here changes data: events are added or changed only with an NSE "
                 "primary source and explicit student approval.",
        "sources": {"unadjusted_manifest": a.unadjusted.as_posix(), "bhavcopy_manifest": a.bhavcopy.as_posix(),
                    "bhavcopy_close_rel_tol": CLOSE_REL_TOL},
        "split_and_bonus_events": events,
        "dividends": {"count": int(len(div)),
                      "internal_consistency": f"{int((div['issues'] == '').sum())}/{len(div)} within 1% of the dividend implied by adj_close/close",
                      "assumption": "served dividends are on the split-adjusted share basis; dividend_unadj = dividend x F_t (D42)",
                      "external_amount_verification": "not performed in M1d (sample-only by decision; open item)"},
        "demergers_and_symbol_changes": DEMERGERS,
        "bhavcopy_level_mismatches_decision_needed": CANDIDATES,
        "not_examined": ["ZOMATO -> ETERNAL rename", "Shriram Transport Finance -> SHRIRAMFIN rename/merger",
                         "HDFC Ltd -> HDFC Bank merger (2023)", "periods before 2014-01-02 / between sampled dates"],
    }
    with open(OUT, "x", encoding="utf-8", newline="\n") as fh:
        fh.write("# M1d corporate-action review (D42). Do not edit data based on this file without approval.\n")
        yaml.safe_dump(doc, fh, sort_keys=False, allow_unicode=True, width=120)
    n_conf = sum("CONFIRMED" in e["verification"] for e in events)
    n_mis = sum("MISMATCH" in e["verification"] for e in events)
    print(f"wrote {OUT.relative_to(PROJECT_ROOT).as_posix()}: {len(events)} events "
          f"({n_conf} bhavcopy-confirmed, {n_mis} mismatch, {len(events) - n_conf - n_mis} not sampled); "
          f"{len(div)} dividends; {len(CANDIDATES)} decision items")
    return 0


if __name__ == "__main__":
    sys.exit(main())
