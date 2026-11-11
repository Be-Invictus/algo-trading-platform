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
from atrp.data.corporate_actions import load_ratio_overrides
from atrp.data.bhavcopy import CLOSE_REL_TOL  # D43 decision 1: constant within 0.5% (approved)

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
    ("BAJFINANCE.NS", "2025-06-16"): ("split_or_bonus_ratio", V, "NSE/FAOP/68462 (2025-06-10): split 2:1 + bonus 4:1, ex date 16-Jun-2025, final adjustment factor 10.", "Yahoo served k=2; corrected to 10 in config/corporate_action_overrides.yaml (approved individually by the student 2026-11-11). Share-count event (existing model); no exclusion window."),
    ("BAJAJFINSV.NS", "2022-09-13"): ("split_or_bonus_ratio", V, "NSE/FAOP/53548 (2022-09-05): split 5:1 + bonus 1:1, Ex-Date September 13, 2022, final adjustment factor 10.", "Yahoo served k=5; corrected to 10 in config/corporate_action_overrides.yaml (approved individually by the student 2026-11-11). Share-count event; no exclusion window."),
    ("ADANIENT.NS", "2025-11-17"): ("rights_issue", V, "NSE/FAOP/71284 (2025-11-13): RIGHTS, ratio 3:25, issue price Rs 1800, Ex date & effective date 17-Nov-2025; indicative adjustment factor 0.970366 (read in full).", "Added with the student's individual approval (2026-11-11). Yahoo did NOT adjust this event (g = 1 on both sides), so it is not a level boundary: it only creates the D43 exclusion window. The F&O adjustment factor is not used as a share-count factor and no signal adjustment is applied. Note: the circular's Annexure shows C = 73.34, inconsistent with (2488.20 - 1800) x 3 = 2064.60; its E = 73.7357 matches 2064.60 / 28, so C appears to be a typo (not used)."),
    ("SHRIRAMFIN.NS", "2020-07-09"): ("rights_issue", V, "NSE/FAOP/44945 (2020-07-07, Ref 64/2020): Shriram Transport Finance (SRTRANSFIN) rights 3:26 at Rs 570, record date 2020-07-10, Ex-date: July 09, 2020; NCL/CMPT/44947 (2020-07-08) F&O adjustment for the rights issue.", "M1f (2026-11-11; approved individually by the student): found by strict symbol-history matching (SRTRANSFIN / INE721A01013, config/symbol_history.yaml). Boundary between consecutive sessions 2020-07-08 (g 1.02632197) and 2020-07-09 (g 1.00000001). Theoretical factor from the official cum-rights close 757.90: (26 x 757.90 + 3 x 570) / (29 x 757.90) = 0.974353 -> 1/0.974353 = 1.026322 = measured step. Rights-issue exclusion window (D43 decision 3); the factor only restates the historical price level, never a share count."),
    ("TRENT.NS", "2026-01-01"): ("yahoo_data_error", V, "No corporate action at 2026-01-01: official closes 4,279.00 (2025-12-31) -> 4,297.40 (2026-01-01) are continuous. The real bonus is NSE/FAOP/74527 (2026-06-03): bonus 1:2, adjustment factor 1.5, ex-date 04-June-2026 - matching Yahoo's recorded k=1.5 on 2026-06-04 and the official step 4,257.60 -> 2,837.60.", "Yahoo applied the 1.5 adjustment only back to 2026-01-01; pre-2026 split-adjusted prices are unadjusted. Execution prices = official (g=2/3 before 2026-01-01). Signal series rebuilt from execution prices / F. 2026-01-01 session invalid (D43 decision 3)."),
}
AFFECTED = sorted({t for t, _ in BOUNDARIES})


RECON_MANIFEST = "data/manifests/m1d_unadjusted_20261111T011733IST.json"   # reconstruction WITH approved overrides
SYMBOL_HISTORY = PROJECT_ROOT / "config" / "symbol_history.yaml"            # M1f: strict (symbol, ISIN) matching
M1F_FETCH_MANIFESTS = ["data/manifests/m1f_bhavcopy_fetch_20261111T095707IST.json",
                       "data/manifests/m1f_bhavcopy_fetch_20261111T095930IST.json"]


def observations() -> pd.DataFrame:
    """g = official close / reconstructed close on EVERY cached bhavcopy date, for every research stock,
    computed directly against the corrected reconstruction. Labels: m1d_sample (original 28 dates),
    boundary_probe (dates used to locate boundaries), extra (other official files)."""
    from atrp.data import db
    from atrp.data.bhavcopy import match_row, parse_bhavcopy
    from atrp.data.cache import sha256_file
    from atrp.common.config import load_settings
    s = load_settings()
    man = json.loads((PROJECT_ROOT / RECON_MANIFEST).read_text(encoding="utf-8"))
    recon = {}
    for o in man["outputs"]:
        p = PROJECT_ROOT / o["path"]
        if sha256_file(p) != o["sha256"]:
            raise SystemExit(f"SHA-256 mismatch for {p}")
        recon[o["ticker"]] = pd.read_parquet(p)["unadj_close"]
    conn = db.connect(s.paths.metadata_db)
    try:
        isin = {t: db.find_instrument(conn, t)["isin"] for t in recon}
    finally:
        conn.close()
    m1d_dates = set(pd.read_csv(M1D_CSV)["date"])
    probe_dates: dict[str, set] = {}
    for mp in BOUNDARY_MANIFESTS:
        for res in json.loads((PROJECT_ROOT / mp).read_text(encoding="utf-8"))["results"]:
            ds = {d for d, _ in res.get("probes", [])} | {res.get("last_before"), res.get("first_after")}
            probe_dates.setdefault(res["ticker"], set()).update(d for d in ds if d)
    # M1f targeted files count as probes for the instrument they were fetched for (not out-of-sample)
    for mp in M1F_FETCH_MANIFESTS:
        for res in json.loads((PROJECT_ROOT / mp).read_text(encoding="utf-8"))["results"]:
            probe_dates.setdefault(res["purpose"].split(":")[0] + ".NS", set()).add(res["date"])
    from atrp.data.symbol_history import load_symbol_history, match_historical
    hist = load_symbol_history(SYMBOL_HISTORY)
    rows = []
    for day in sorted((s.paths.raw_dir / "bhavcopy").iterdir()):
        files = sorted(day.glob("*.zip"))
        if not files:
            continue
        d = f"{day.name[:4]}-{day.name[4:6]}-{day.name[6:]}"
        bhav = parse_bhavcopy(files[0].read_bytes())
        dd = date.fromisoformat(d)
        for t, rc in recon.items():
            if t.startswith("^") or dd not in rc.index or not np.isfinite(rc.loc[dd]):
                continue
            if t in hist:       # M1f: the (symbol, ISIN) pair valid on this date, both required
                row, _ = match_historical(bhav, hist[t], dd)
            else:               # unchanged D43 matching for every other stock
                row, _ = match_row(bhav, isin[t], t.removesuffix(".NS"))
            if row is None:
                continue
            src = "boundary_probe" if d in probe_dates.get(t, set()) else ("m1d_sample" if d in m1d_dates else "extra")
            rows.append((t, d, row.close / float(rc.loc[dd]), src))
    return pd.DataFrame(rows, columns=["ticker", "date", "g", "source"]).sort_values(["ticker", "date"])


def observations_legacy() -> pd.DataFrame:      # superseded: kept for reference, not used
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
    # Restate g on the corrected reconstruction: an approved ratio change multiplies F (and the
    # reconstructed price) by approved/served for every date before its ex-date, so g scales inversely.
    for o in load_ratio_overrides(PROJECT_ROOT / "config" / "corporate_action_overrides.yaml"):
        m = (df["ticker"] == o.ticker) & (df["date"] < o.ex_date.isoformat())
        df.loc[m, "g"] = df.loc[m, "g"] * (o.served_ratio / o.approved_ratio)
    # one row per (ticker, date): an m1d sample date keeps its 'm1d_sample' label if also probed
    df = df.sort_values("source", ascending=False).drop_duplicates(["ticker", "date"]).sort_values(["ticker", "date"])
    return df


APPROVED_CHANGE = {"SHRIRAMFIN.NS"}   # student approval 2026-11-11 (M1f finding)


def compare_with_existing(periods: list[dict]) -> bool:
    """Print every difference from the current file. Returns True (stop) if any period is added, removed or
    changes status for an instrument outside APPROVED_CHANGE."""
    old = yaml.safe_load(OUT.read_text(encoding="utf-8"))["periods"]
    key = lambda p: (p["ticker"], str(p["start"]) if p["start"] else None, str(p["end"]) if p["end"] else None)
    o, n = {key(p): p for p in old}, {key(p): p for p in periods}
    stop = False
    print(f"COMPARE with current {OUT.name}: old {len(o)} periods, new {len(n)} periods")
    for k in sorted(set(o) | set(n), key=lambda k: (k[0], k[1] or "", k[2] or "")):
        a, b = o.get(k), n.get(k)
        flag = "" if k[0] in APPROVED_CHANGE else "   <-- OUTSIDE APPROVED CHANGE"
        if a is None or b is None:
            print(f"  {'ADDED  ' if a is None else 'REMOVED'} {k} status={(b or a)['status']}{flag}")
            stop |= k[0] not in APPROVED_CHANGE
            continue
        diffs = []
        if a["status"] != b["status"]:
            diffs.append(f"STATUS {a['status']} -> {b['status']}")
            stop |= k[0] not in APPROVED_CHANGE
        if abs(float(a["g"]) - float(b["g"])) > 0:
            diffs.append(f"g {a['g']} -> {b['g']}")
        if len(a["sample_dates"]) != len(b["sample_dates"]) or len(a["out_of_sample_dates"]) != len(b["out_of_sample_dates"]):
            diffs.append(f"samples {len(a['sample_dates'])} -> {len(b['sample_dates'])}, "
                         f"oos {len(a['out_of_sample_dates'])} -> {len(b['out_of_sample_dates'])}")
        for f in ("boundary_event", "evidence", "note"):
            if (a.get(f) or "") != (b.get(f) or ""):
                diffs.append(f"{f} changed")
        if diffs:
            print(f"  CHANGED {k}: " + "; ".join(diffs) + (flag if any(d.startswith('STATUS') for d in diffs) else ""))
    n_old = {s: sum(1 for p in old if p["status"] == s) for s in (V, X, P)}
    n_new = {s: sum(1 for p in periods if p["status"] == s) for s in (V, X, P)}
    print(f"  status counts old {n_old} -> new {n_new}")
    return stop


def main() -> int:
    replace = "--replace" in sys.argv[1:]
    compare_only = "--compare" in sys.argv[1:]
    if OUT.exists() and not (replace or compare_only):
        print(f"REFUSED: {OUT} exists; pass --compare to see the differences, and --replace only after an approved "
              "change (previous version stays in git)")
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
            nonconst = ""
            if len(po) and (np.abs(po["g"] / g - 1) > CLOSE_REL_TOL).any():
                bad = po[np.abs(po["g"] / g - 1) > CLOSE_REL_TOL]
                nonconst = (f"g NOT constant (D43 rule: not verified -> Option C): median {g:.6f}; deviating dates "
                            + ", ".join(f"{d}={x:.6f}" for d, x in zip(bad["date"], bad["g"])))
            ev = BOUNDARIES.get((t, nxt)) if nxt else None
            boundary_event = ev[0] if ev else "none"
            statuses.append([start, nxt, g, po, boundary_event, ev, nonconst])
        # status: a period is verified only if every LATER boundary is verified (Option C otherwise)
        later_ok = True
        out_rev = []
        for start, nxt, g, po, bev, ev, nonconst in reversed(statuses):
            if ev is not None:
                if ev[1] != V:
                    later_ok = False
                    worst = ev[1]
            if nonconst:                      # this period and every earlier one fall back to Option C
                later_ok = False
                worst = X
                problems_note = nonconst
                print(f"  NOTE {t} {start}..{nxt}: {nonconst}")
            status = V if later_ok else (worst if ev is not None else worst)
            samples = sorted(po["date"])
            oos = sorted(po[po["source"].isin(["m1d_sample", "extra"])]["date"])
            # out-of-sample: m1d sample dates that are not bracket ends used for the search
            used = {d for (tt, d) in BOUNDARIES if tt == t}
            oos = [d for d in oos if d not in used]
            if status == V and (len(samples) < 3 or not oos):
                problems.append(f"{t} {start}..{nxt}: too few samples for 'verified' ({len(samples)}, oos {len(oos)})")
                status = X
            note = "; ".join(x for x in ((ev[3] if ev else ""), nonconst) if x)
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
    if OUT.exists():
        stop = compare_with_existing(periods)
        if compare_only:
            print("COMPARE ONLY: nothing written")
            return 0
        if stop:
            print("STOPPED: a period status changed outside the approved instrument; nothing written")
            return 2
    doc = {"about": "D43 price-level reconciliation. g = official NSE close / M1d reconstructed close, measured on "
                    "bhavcopy dates. Periods end the day before a located boundary (end dates are calendar days; only "
                    "sessions matter). 'verified' needs NSE primary evidence for every later boundary, >=3 sample dates "
                    "and >=1 out-of-sample date. Never edit by hand without approval.",
           "periods": periods}
    with open(OUT, "w" if replace else "x", encoding="utf-8", newline="\n") as fh:
        fh.write("# D43 price-level reconciliation (generated by scripts/write_level_reconciliation.py).\n"
                 "# g is stated relative to the reconstruction WITH approved ratio overrides "
                 "(config/corporate_action_overrides.yaml).\n")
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
