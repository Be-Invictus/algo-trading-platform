"""D43 integration tests on the real local outputs (skipped when data/ is absent).

T4 continuity identity at verified events; T5 TRENT; T6 execution vs official closes on out-of-sample
bhavcopy dates; T8 separation on real outputs; window table + manifest SHA-256 (D43 decision 8)."""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from atrp.common.config import PROJECT_ROOT, load_settings
from atrp.data import db
from atrp.data.bhavcopy import CLOSE_REL_TOL, match_row, parse_bhavcopy
from atrp.data.cache import sha256_file
from atrp.data.corporate_actions import load_ratio_overrides
from atrp.data.price_corrections import load_price_corrections
from atrp.data.price_levels import load_level_reconciliation
from atrp.data.symbol_history import load_symbol_history, match_historical

S = load_settings()
MANIFESTS = sorted((S.paths.manifests_dir).glob("d43_execution_*IST.json")) if S.paths.manifests_dir.exists() else []
pytestmark = pytest.mark.skipif(not MANIFESTS, reason="no local D43 execution manifest")


# Precision MONITOR (not the verification rule): observations in verified periods whose exec close
# differs from the official close by > 0.01% (all within the approved 0.5%). The monitor requires the
# observed set to equal this documented set exactly (docs/data_sources.md section 5.6).
KNOWN_SMALL_DEVIATIONS = {("JSWSTEEL.NS", date(2022, 9, 12))}   # Yahoo 686.95 vs NSE 686.55 (-0.058%)


@pytest.fixture(scope="module")
def built():
    man = json.loads(MANIFESTS[-1].read_text(encoding="utf-8"))
    frames = {}
    for o in man["outputs"]:
        p = PROJECT_ROOT / o["path"]
        assert sha256_file(p) == o["sha256"], o["path"]
        frames[o["ticker"]] = pd.read_parquet(p)
    wpath = PROJECT_ROOT / man["windows"]["path"]
    assert sha256_file(wpath) == man["windows"]["sha256"]
    return man, frames, pd.read_parquet(wpath)


@pytest.fixture(scope="module")
def periods():
    return load_level_reconciliation(PROJECT_ROOT / "config" / "price_level_reconciliation.yaml")


def test_49_research_stocks_tmpv_absent_and_recon_sha_recorded(built):
    man, frames, _ = built
    assert len(frames) == 49 and "TMPV.NS" not in frames
    rec = PROJECT_ROOT / man["price_level_reconciliation"]["path"]
    assert sha256_file(rec) == man["price_level_reconciliation"]["sha256"]


def test_window_table_contents(built):
    _, _, w = built
    got = {(r.ticker, str(r.ex_date), r.event_type) for r in w.itertuples()}
    assert got == {("BHARTIARTL.NS", "2019-04-23", "rights_issue"), ("BHARTIARTL.NS", "2021-09-27", "rights_issue"),
                   ("GRASIM.NS", "2024-01-10", "rights_issue"), ("ITC.NS", "2025-01-06", "demerger"),
                   ("RELIANCE.NS", "2023-07-20", "demerger"), ("TATASTEEL.NS", "2018-01-31", "rights_issue"),
                   ("TRENT.NS", "2026-01-01", "yahoo_data_error"),
                   ("SHRIRAMFIN.NS", "2020-07-09", "rights_issue")}     # M1f finding, approved 2026-11-11
    for r in w.itertuples():
        assert r.forced_decision < r.exit_fill < r.ex_date == r.stock_return_nan


def test_shriramfin_2020_rights_correction(built, periods):
    """Approved 2026-11-11 (M1f): two verified periods split at the rights ex-date 2020-07-09; execution prices
    at the official level on both sides; window E-2/E-1/E = 07-07/07-08/07-09; only E's stock return is NaN;
    signals are Yahoo split-adjusted and untouched by g."""
    _, frames, w = built
    sp = [lp for lp in periods if lp.ticker == "SHRIRAMFIN.NS"]
    assert [(lp.start, lp.end, lp.status, lp.boundary_event) for lp in sp] == [
        (None, date(2020, 7, 8), "verified", "rights_issue"), (date(2020, 7, 9), None, "verified", "none")]
    assert abs(sp[0].g - 1.026322) < 1e-6 and abs(sp[1].g - 1.0) < 1e-6 and "NSE/FAOP/44945" in sp[0].evidence
    df = frames["SHRIRAMFIN.NS"]
    for d, o, c in ((date(2020, 7, 8), 730.00, 757.90), (date(2020, 7, 9), 748.00, 721.40)):   # official files
        assert abs(df.loc[d, "exec_open"] - o) < 1e-4 and abs(df.loc[d, "exec_close"] - c) < 1e-4
    row = w[w["ticker"] == "SHRIRAMFIN.NS"].iloc[0]
    assert (str(row.forced_decision), str(row.exit_fill), str(row.ex_date)) == ("2020-07-07", "2020-07-08", "2020-07-09")
    # E's stock return is NaN; neighbours are finite (the full NaN rule is test_stock_return_nan_only_where_required)
    assert np.isnan(df.loc[date(2020, 7, 9), "stock_return"])
    assert np.isfinite(df.loc[date(2020, 7, 8), "stock_return"]) and np.isfinite(df.loc[date(2020, 7, 10), "stock_return"])
    assert (df["signal_close"] * df["factor_F"]).loc[date(2020, 7, 8)] == pytest.approx(738.4622, abs=1e-3)


def test_t8_real_separation_and_unverified_prefix_is_nan(built, periods):
    _, frames, _ = built
    for t, df in frames.items():
        exec_cols = [c for c in df if c.startswith("exec_")]
        sig_cols = [c for c in df if c.startswith("signal_")]
        assert exec_cols and sig_cols
        unver = ~df["verified"]
        assert df.loc[unver, exec_cols + sig_cols].isna().all().all(), t
        assert df.loc[unver, "stock_return"].isna().all(), t
    rel = frames["RELIANCE.NS"]
    assert not rel.loc[[d < date(2020, 5, 13) for d in rel.index], "verified"].any()
    assert rel.loc[date(2020, 5, 13), "verified"]


def test_stock_return_nan_only_where_required(built):
    _, frames, w = built
    for r in w.itertuples():
        df = frames[r.ticker]
        e = r.ex_date
        assert np.isnan(df.loc[e, "stock_return"])
        nxt = df.index[list(df.index).index(e) + 1]
        assert np.isfinite(df.loc[nxt, "stock_return"])           # valid returns after E are kept
        assert np.isfinite(df.loc[r.exit_fill, "stock_return"])   # E-1 itself is a normal return


def test_t4_continuity_identity_at_verified_events(built, periods):
    _, frames, w = built
    for r in w.itertuples():
        df = frames[r.ticker]
        e, p = r.ex_date, r.exit_fill
        sig = df.loc[e, "signal_close"] / df.loc[p, "signal_close"]
        exe = df.loc[e, "exec_close"] / df.loc[p, "exec_close"]
        if r.ticker == "TRENT.NS":
            expected = exe * df.loc[p, "factor_F"] / df.loc[e, "factor_F"]
        else:
            expected = exe * (df.loc[p, "level_g"] * df.loc[p, "factor_F"]) / (df.loc[e, "level_g"] * df.loc[e, "factor_F"])
        assert sig == pytest.approx(expected, rel=1e-12), r.ticker
    # demergers: the execution series keeps the real drop, the signal series does not
    for t, e in (("RELIANCE.NS", date(2023, 7, 20)), ("ITC.NS", date(2025, 1, 6))):
        df = frames[t]
        i = list(df.index).index(e)
        exe = df["exec_close"].iloc[i] / df["exec_close"].iloc[i - 1] - 1
        sig = df["signal_close"].iloc[i] / df["signal_close"].iloc[i - 1] - 1
        assert exe < sig - 0.03, (t, exe, sig)


def test_t5_trent_false_return_removed_and_session_invalid(built):
    _, frames, w = built
    df = frames["TRENT.NS"]
    e = date(2026, 1, 1)
    i = list(df.index).index(e)
    sig_ret = df["signal_close"].iloc[i] / df["signal_close"].iloc[i - 1] - 1
    assert abs(sig_ret) < 0.05                                     # was -33% in Yahoo's series
    assert np.isnan(df.loc[e, "stock_return"])
    assert ((w["ticker"] == "TRENT.NS") & (w["ex_date"] == e)).any()
    # the real bonus on 2026-06-04 is a share-count event: signal continuous, exec drops by ~1/1.5
    j = list(df.index).index(date(2026, 6, 4))
    assert df["exec_close"].iloc[j] / df["exec_close"].iloc[j - 1] == pytest.approx(1 / 1.5, rel=0.02)
    assert abs(df["signal_close"].iloc[j] / df["signal_close"].iloc[j - 1] - 1) < 0.05


@pytest.fixture(scope="module")
def official(built):
    """{date: {ISIN: BhavRow}} for every cached bhavcopy file, plus the ISIN of each built stock."""
    _, frames, _ = built
    conn = db.connect(S.paths.metadata_db)
    try:
        isin = {t: db.find_instrument(conn, t)["isin"] for t in frames}
    finally:
        conn.close()
    files = {}
    for day in sorted((S.paths.raw_dir / "bhavcopy").iterdir()):
        z = sorted(day.glob("*.zip"))
        if z:
            files[date(int(day.name[:4]), int(day.name[4:6]), int(day.name[6:]))] = parse_bhavcopy(z[0].read_bytes())
    return isin, files


SYMBOL_HISTORY = load_symbol_history(PROJECT_ROOT / "config" / "symbol_history.yaml")


def _official_close(official, t, d):
    """Instruments in config/symbol_history.yaml (M1f): the (symbol, ISIN) pair valid on d, both required.
    Every other stock: the original D43 matching (ISIN first, then current symbol)."""
    isin, files = official
    if d not in files:
        return None
    if t in SYMBOL_HISTORY:
        row, _ = match_historical(files[d], SYMBOL_HISTORY[t], d)
    else:
        row, _ = match_row(files[d], isin[t], t.removesuffix(".NS"))
    return None if row is None else row.close


def test_t6_exec_matches_official_on_out_of_sample_dates(built, periods, official):
    """Approved rule: |exec/official - 1| <= 0.5% on every out-of-sample date of every verified period."""
    _, frames, _ = built
    checked = 0
    for lp in periods:
        if lp.status != "verified" or lp.ticker not in frames:
            continue
        for d in lp.out_of_sample_dates:
            oc = _official_close(official, lp.ticker, d)
            assert oc is not None, (lp.ticker, d)
            ex = frames[lp.ticker].loc[d, "exec_close"]
            assert abs(ex / oc - 1) <= CLOSE_REL_TOL, (lp.ticker, d, ex, oc)
            checked += 1
    assert checked >= 100


def test_precision_monitor_is_not_an_exception_list(built, periods, official):
    """Separate MONITOR (not part of the verification rule): collects every observation in a verified
    period whose exec close differs from the official close by more than 0.01%, applied identically
    to all verified stock-periods, and requires the collected set to equal the documented set exactly.
    It cannot exempt anything from the 0.5% rule (checked above); it only makes precision drift visible."""
    _, frames, _ = built
    found = set()
    for lp in periods:
        if lp.status != "verified":
            continue
        for d in lp.sample_dates:
            oc = _official_close(official, lp.ticker, d)
            if oc is None:
                continue
            if abs(frames[lp.ticker].loc[d, "exec_close"] / oc - 1) > 1e-4:
                found.add((lp.ticker, d))
    assert found == KNOWN_SMALL_DEVIATIONS


def test_verification_rule_applied_identically_to_every_period(built, periods, official):
    """Independent re-check of the D43 rule from the raw NSE files for ALL stock-periods:
    verified  <=> constant within 0.5% on >=3 dates incl. >=1 out-of-sample, every later period verified,
                  boundary at consecutive sessions, evidence for any ending event;
    excluded  =>  at least one of those conditions fails (never excluded for another reason)."""
    man, frames, _ = built
    recon_man = json.loads((PROJECT_ROOT / man["unadjusted_manifest"]).read_text(encoding="utf-8"))
    recon = {o["ticker"]: pd.read_parquet(PROJECT_ROOT / o["path"])["unadj_close"] for o in recon_man["outputs"]}
    # D56 exception (student decision 2026-11-16, option a): sessions officially corrected under D56 are a documented
    # source error (Yahoo values = official / 1.0124297), not a price-level change, so they are left out of the
    # ratio-constancy check against the uncorrected M1d reconstruction. Exceptions come ONLY from the approved
    # correction config, which must be the exact config bound to this build; nothing else is ever skipped.
    pc = load_price_corrections(PROJECT_ROOT / "config" / "price_corrections.yaml")
    assert pc.decision == "D56"
    assert man["price_corrections"]["config"]["sha256"] == pc.sha256          # config bound to the tested build
    d56_exempt = {(e.ticker, e.session) for e in pc.entries}
    assert len(d56_exempt) == len(pc.entries)
    assert {(c["ticker"], date.fromisoformat(c["session"])) for c in man["price_corrections"]["cells"]} == d56_exempt
    # D56-A4 scope guard: one security, six sessions; any expansion of the config fails here until re-approved
    assert len(d56_exempt) == 6 and {t for t, _ in d56_exempt} == {"TATACONSUM.NS"}
    exempted: set = set()
    by_t: dict[str, list] = {}
    for lp in periods:
        by_t.setdefault(lp.ticker, []).append(lp)
    assert set(by_t) == set(frames)                                          # every research stock has periods
    for t, ps in by_t.items():
        idx = list(recon[t].index)
        for k, lp in enumerate(ps):
            obs = []
            for d in official[1]:
                if (lp.start is None or d >= lp.start) and (lp.end is None or d <= lp.end) and d in recon[t].index:
                    if (t, d) in d56_exempt:
                        exempted.add((t, d))
                        continue
                    oc = _official_close(official, t, d)
                    if oc is not None:
                        obs.append(oc / float(recon[t].loc[d]))
            constant = bool(obs) and all(abs(x / lp.g - 1) <= CLOSE_REL_TOL for x in obs)
            enough = len(lp.sample_dates) >= 3 and len(lp.out_of_sample_dates) >= 1
            later_ok = all(q.status == "verified" for q in ps[k + 1:])
            evidence_ok = lp.boundary_event == "none" or bool(lp.evidence.strip())
            if k + 1 < len(ps):                                              # boundary at consecutive sessions
                last = max(d for d in idx if lp.end is None or d <= lp.end)
                assert idx[idx.index(last) + 1] == min(d for d in idx if d >= ps[k + 1].start), (t, lp.end)
            rule = constant and enough and later_ok and evidence_ok
            if lp.status == "verified":
                assert rule, (t, lp.start, lp.end, constant, enough, later_ok, evidence_ok)
            else:
                assert not rule, (t, lp.start, lp.end, "excluded although every rule condition holds")
    # every configured exception was used for exactly its (ticker, session) — none unused, none extra
    assert exempted == d56_exempt


def test_approved_overrides_and_option_c_outcomes(built, periods):
    _, frames, w = built
    start = {t: min(df.index[df["verified"]]) for t, df in frames.items()}
    assert start["BAJAJFINSV.NS"] == date(2014, 1, 1)               # ratio 10 approved -> whole history verified
    assert start["BAJFINANCE.NS"] == date(2016, 9, 8)               # 2016 boundary still unverified (Option C)
    assert start["ADANIENT.NS"] == date(2025, 11, 17)               # partial Yahoo rights adjustment -> Option C
    assert not ((w["ticker"] == "ADANIENT.NS")).any()                # no verified data before E -> no window needed
    ade = [p for p in periods if p.ticker == "ADANIENT.NS" and p.boundary_event == "rights_issue"]
    assert ade and "NSE/FAOP/71284" in ade[0].evidence and ade[0].status == "excluded_unverified"
    ov = load_ratio_overrides(PROJECT_ROOT / "config" / "corporate_action_overrides.yaml")
    assert {(o.ticker, o.ex_date, o.served_ratio, o.approved_ratio) for o in ov} == {
        ("BAJFINANCE.NS", date(2025, 6, 16), 2.0, 10.0), ("BAJAJFINSV.NS", date(2022, 9, 13), 5.0, 10.0)}
    # the corrected share-count events: exec drops by ~1/10 on the ex-date, signal is continuous
    for t, e in (("BAJFINANCE.NS", date(2025, 6, 16)), ("BAJAJFINSV.NS", date(2022, 9, 13))):
        df = frames[t]
        i = list(df.index).index(e)
        assert df["exec_close"].iloc[i] / df["exec_close"].iloc[i - 1] == pytest.approx(0.1, rel=0.1)
        assert abs(df["signal_close"].iloc[i] / df["signal_close"].iloc[i - 1] - 1) < 0.1


def test_d41_eligibility_file_matches_build_and_keeps_denominators(built):
    from atrp.data.universe import (d41_exclusion_map, exclusion_map, load_d41_eligibility, load_exclusions,
                                    load_order_file, select_universe)
    man, frames, w = built
    order = load_order_file(S.universe_reduction.order_file, expected_seed=S.seeds["global"],
                            expected_size=S.universe.expected_constituents)
    excl = exclusion_map(load_exclusions(PROJECT_ROOT / "config" / "universe_exclusions.yaml", order.isins))
    research = [i for i in order.isins if i not in excl]
    st = load_d41_eligibility(PROJECT_ROOT / "config" / "d41_eligibility.yaml", research)
    assert (len(order.isins), len(excl), len(research), len(st)) == (50, 1, 49, 49)     # declared counts unchanged
    by = {s.ticker: s for s in st}
    assert [s.ticker for s in st if not s.eligible] == ["ADANIENT.NS"]
    assert by["ADANIENT.NS"].valid_sessions == 243 and by["ADANIENT.NS"].after_warmup == 43
    for t, df in frames.items():                                                       # recount from the build
        ex = set(w.loc[w["ticker"] == t, "ex_date"])
        n = int((df["verified"] & df["exec_close"].notna() & ~df.index.isin(list(ex))).sum())
        assert by[t].valid_sessions == n, t
    sel = select_universe(order.isins, 50, excluded={**excl, **d41_exclusion_map(st)})
    assert len(sel.selected) == 48
    assert {r for _, _, r in sel.excluded} == {"corporate_action_excluded", "insufficient_valid_sessions"}
    rec = yaml.safe_load((PROJECT_ROOT / "config" / "d41_eligibility.yaml").read_text(encoding="utf-8"))
    assert rec["counts"] == {"source_universe": 50, "excluded_by_decision": 1, "research_universe": 49,
                             "d41_eligible": 48, "d41_ineligible": 1}
