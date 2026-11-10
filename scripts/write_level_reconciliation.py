"""D43: write config/price_level_reconciliation.yaml (run once; refuses to overwrite).

Usage:
    .\\.venv\\Scripts\\python.exe scripts\\write_level_reconciliation.py

Observations: every official/recon ratio g measured so far (M1d bhavcopy CSV + D43 boundary probes).
Periods per research stock are split at the located boundaries; each period's g is the median of its
observations, which must all agree within 0.05%. Status follows the D43 verification rule and the
curated evidence below (NSE primary only). Unverified boundaries exclude every earlier period
(Option C); ratio corrections pending the student's approval also exclude earlier periods.
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from atrp.common.config import PROJECT_ROOT
from atrp.data.price_levels import MATCH_REL_TOL

OUT = PROJECT_ROOT / "config" / "price_level_reconciliation.yaml"
M1D_CSV = PROJECT_ROOT / "data/manifests/m1d_bhavcopy_20261111T000536IST.csv"
BOUNDARY_MANIFESTS = ["data/manifests/d43_boundaries_20261111T005826IST.json",
                      "data/manifests/d43_boundaries_20261111T005902IST.json"]

# boundary (ticker, first session after) -> (event_type, status, evidence, note)
V, X, P = "verified", "excluded_unverified", "excluded_pending_approval"
BOUNDARIES = {
    ("RELIANCE.NS", "2020-05-13"): ("rights_issue", X, "", "Rights issue 1:15 at Rs 1,257 (NSE/CML/44409 confirms the issue; RE trading from 2020-05-20). Ex-date 2020-05-13 only from an MSEI circular and press, not an NSE primary source; measured factor 1/1.009479 = 0.99061 matches the MSEI-derived value. Not verified within the time box -> Option C."),
    ("RELIANCE.NS", "2023-07-20"): ("demerger", V, "NSE/FAOP/57525 (2023-07-12): record date 2023-07-20, 1 share of Reliance Strategic Investments Ltd (later Jio Financial Services) per RIL share; Ex-date: July 20, 2023.", ""),
    ("ITC.NS", "2025-01-06"): ("demerger", V, "NSE/FAOP/65846 (2024-12-27): scheme of arrangement, 1 ITC Hotels share per 10 ITC shares; Ex-date: January 06, 2025.", ""),
    ("BHARTIARTL.NS", "2019-04-23"): ("rights_issue", V, "NSE/FAOP/40799 (2019-04-22): rights 19:67 at Rs 220, record date 2019-04-24, Ex-date: April 23, 2019; NSE adjustment factor 0.918179.", "Measured Yahoo step 1.10956/1.01877 = 1.08912 = 1/0.918179 (1.08911): theoretical factor consistent."),
    ("BHARTIARTL.NS", "2021-09-27"): ("rights_issue", V, "NSE/FAOP/49720 (2021-09-24): rights 1:14 at Rs 535, record date 2021-09-28, Ex-date: September 27, 2021; NSE adjustment factor 0.981571.", "Measured step 1.01877 = 1/0.981571 (1.018775): consistent."),
    ("ADANIENT.NS", "2015-06-03"): ("demerger", X, "", "Press: record date 2015-06-04 for the AEL/Adani Ports/Adani Power/Adani Transmission scheme; no NSE primary source found in the time box."),
    ("ADANIENT.NS", "2018-04-05"): ("demerger", X, "", "NSE/FAOP/37426 (2018-04-04) confirms ADANIENT F&O contracts re-introduced w.e.f. 2018-04-05 with pre-open price discovery (a corporate-action ex-date), but does not state the action type; type (Adani Green Energy demerger) from secondary sources only. Earlier periods are excluded anyway by the unverified 2018-09-06 boundary."),
    ("ADANIENT.NS", "2018-09-06"): ("demerger", X, "", "Adani Gas demerger (company filing / MSEI circular); no NSE primary circular found in the time box."),
    ("GRASIM.NS", "2017-07-19"): ("demerger", X, "", "Press: ex-date 2017-07-19 for the demerger of the financial services business to Aditya Birla Capital (after the Aditya Birla Nuvo amalgamation); no NSE primary circular found in the time box."),
    ("GRASIM.NS", "2024-01-10"): ("rights_issue", V, "NSE/FAOP/60154 (2024-01-08): rights 6:179 (partly paid, issue price Rs 1,812), Ex date & effective date January 10, 2024; indicative adjustment factor 0.995989 (revised circular NSE/FAOP/60188 not readable here).", "Measured step 1/1.00398 = 0.996036: consistent with the NSE factor."),
    ("TATASTEEL.NS", "2018-01-31"): ("rights_issue", V, "NSE/FAOP/36811 (2018-01-23): rights 4:25 fully paid + 2:25 partly paid, record date 2018-02-01, Ex-date: January 31, 2018.", "NSE's example factor 0.941731 uses an indicative price (Rs 779.75); measured Yahoo step 1/1.04961 = 0.95273 - not directly comparable; reported, not used."),
    ("TECHM.NS", "2015-03-19"): ("split_or_bonus_ratio", X, "", "Yahoo records k=2 on 2015-03-19; official prices imply k=4. Press: 1:1 bonus + 2:1 split, ex-date 2015-03-19. No NSE primary circular found -> Option C; a ratio change would also need the student's approval."),
    ("BAJFINANCE.NS", "2016-09-08"): ("split_or_bonus_ratio", X, "", "Yahoo records k=5 on 2016-09-08; official prices imply k=10. No NSE primary source found in the time box."),
    ("BAJFINANCE.NS", "2025-06-16"): ("split_or_bonus_ratio", P, "NSE/FAOP/68462 (2025-06-10): split 2:1 + bonus 4:1, ex date 16-Jun-2025, final adjustment factor 10.", "Yahoo records k=2. Correcting to 10 changes a corporate-action ratio -> requires the student's individual approval (D42 rule 5 / D43 decision 6). Until approved, earlier periods are excluded."),
    ("BAJAJFINSV.NS", "2022-09-13"): ("split_or_bonus_ratio", P, "NSE/FAOP/53548 (2022-09-05): split 5:1 + bonus 1:1, Ex-Date September 13, 2022, final adjustment factor 10.", "Yahoo records k=5. Correction to 10 requires the student's individual approval; until then earlier periods are excluded."),
    ("TRENT.NS", "2026-01-01"): ("yahoo_data_error", V, "No corporate action at 2026-01-01: official closes 4,279.00 (2025-12-31) -> 4,297.40 (2026-01-01) are continuous. The real bonus is NSE/FAOP/74527 (2026-06-03): bonus 1:2, adjustment factor 1.5, ex-date 04-June-2026 - matching Yahoo's recorded k=1.5 on 2026-06-04 and the official step 4,257.60 -> 2,837.60.", "Yahoo applied the 1.5 adjustment only back to 2026-01-01; pre-2026 split-adjusted prices are unadjusted. Execution prices = official (g=2/3 before 2026-01-01). Signal series rebuilt from execution prices / F. 2026-01-01 session invalid (D43 decision 3)."),
}
AFFECTED = sorted({t for t, _ in BOUNDARIES})


def observations() -> pd.DataFrame:
    rows = []
    m1d = pd.read_csv(M1D_CSV)
    for _, r in m1d.iterrows():
        rows.append((r["ticker"], r["date"], r["bhav_close"] / r["recon_close"], "m1d_sample"))
    for mp in BOUNDARY_MANIFESTS:
        man = json.loads((PROJECT_ROOT / mp).read_text(encoding="utf-8"))
        for res in man["results"]:
            if "extra_date" in res:          # TRENT event check (2026-06-03/04)
                if res.get("g") is not None:
                    rows.append((res["ticker"], res["extra_date"], float(res["g"]), "event_check"))
                continue
            if "probes" not in res:
                continue
            for d, g in res["probes"]:
                if g is not None:
                    rows.append((res["ticker"], d, float(g), "boundary_probe"))
            for key, d in (("g_last_before", res["last_before"]), ("g_first_after", res["first_after"])):
                if res.get(key) is not None:
                    rows.append((res["ticker"], d, float(res[key]), "boundary_probe"))
    df = pd.DataFrame(rows, columns=["ticker", "date", "g", "source"])
    # one row per (ticker, date): an m1d sample date keeps its 'm1d_sample' label if also probed
    df = df.sort_values("source", ascending=False).drop_duplicates(["ticker", "date"]).sort_values(["ticker", "date"])
    return df


def main() -> int:
    if OUT.exists():
        print(f"REFUSED: {OUT} exists; not overwritten")
        return 1
    obs = observations()
    research = sorted(obs["ticker"].unique())
    research = [t for t in research if t != "TMPV.NS"]          # excluded (option C, D42)
    periods, problems = [], []
    for t in research:
        o = obs[obs["ticker"] == t]
        bounds = sorted(d for (tt, d) in BOUNDARIES if tt == t)
        edges = [None] + bounds + [None]
        statuses = []
        for k in range(len(edges) - 1):
            start, nxt = edges[k], edges[k + 1]
            end = None if nxt is None else str((pd.Timestamp(nxt) - pd.tseries.offsets.BDay(0)).date())
            m = np.ones(len(o), dtype=bool)
            if start:
                m &= o["date"].to_numpy() >= start
            if nxt:
                m &= o["date"].to_numpy() < nxt
            po = o[m]
            g = float(np.median(po["g"])) if len(po) else float("nan")
            if len(po) and (np.abs(po["g"] / g - 1) > MATCH_REL_TOL).any():
                problems.append(f"{t} {start}..{nxt}: g not constant {sorted(set(po['g'].round(6)))}")
            ev = BOUNDARIES.get((t, nxt)) if nxt else None
            boundary_event = ev[0] if ev else "none"
            statuses.append([start, nxt, g, po, boundary_event, ev])
        # status: a period is verified only if every LATER boundary is verified (Option C otherwise)
        later_ok = True
        out_rev = []
        for start, nxt, g, po, bev, ev in reversed(statuses):
            if ev is not None:
                if ev[1] != V:
                    later_ok = False
                    worst = ev[1]
            status = V if later_ok else (worst if ev is not None else worst)
            samples = sorted(po["date"])
            oos = sorted(po[po["source"] == "m1d_sample"]["date"])
            # out-of-sample: m1d sample dates that are not bracket ends used for the search
            used = {d for (tt, d) in BOUNDARIES if tt == t}
            oos = [d for d in oos if d not in used]
            if status == V and (len(samples) < 3 or not oos):
                problems.append(f"{t} {start}..{nxt}: too few samples for 'verified' ({len(samples)}, oos {len(oos)})")
                status = X
            note = ev[3] if ev else ""
            out_rev.append({"ticker": t, "start": start, "end": None if nxt is None else
                            str(pd.Timestamp(nxt).date() - pd.Timedelta(days=1)),
                            "g": round(g, 8), "status": status, "sample_dates": samples,
                            "out_of_sample_dates": oos, "boundary_event": bev,
                            "evidence": ev[2] if ev else "", "note": note})
        periods.extend(reversed(out_rev))
    if problems:
        print("PROBLEMS (file not written):")
        for p in problems:
            print("  " + p)
        return 1
    doc = {"about": "D43 price-level reconciliation. g = official NSE close / M1d reconstructed close, measured on "
                    "bhavcopy dates. Periods end the day before a located boundary (end dates are calendar days; only "
                    "sessions matter). 'verified' needs NSE primary evidence for every later boundary, >=3 sample dates "
                    "and >=1 out-of-sample date. Never edit by hand without approval.",
           "periods": periods}
    with open(OUT, "x", encoding="utf-8", newline="\n") as fh:
        fh.write("# D43 price-level reconciliation (generated by scripts/write_level_reconciliation.py).\n")
        yaml.safe_dump(doc, fh, sort_keys=False, allow_unicode=True, width=130)
    n = {s: sum(1 for p in periods if p["status"] == s) for s in (V, X, P)}
    print(f"wrote {OUT.relative_to(PROJECT_ROOT).as_posix()}: {len(periods)} periods for {len(research)} stocks; {n}")
    for p in periods:
        if p["ticker"] in AFFECTED:
            print(f"  {p['ticker']:14s} {str(p['start']):10s}..{str(p['end']):10s} g={p['g']:<10} {p['status']:26s} "
                  f"samples={len(p['sample_dates'])} oos={len(p['out_of_sample_dates'])} ends_at={p['boundary_event']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
