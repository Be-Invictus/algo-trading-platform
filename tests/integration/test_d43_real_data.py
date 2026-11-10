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

from atrp.common.config import PROJECT_ROOT, load_settings
from atrp.data import db
from atrp.data.bhavcopy import CLOSE_REL_TOL, match_row, parse_bhavcopy
from atrp.data.cache import sha256_file
from atrp.data.price_levels import load_level_reconciliation

S = load_settings()
MANIFESTS = sorted((S.paths.manifests_dir).glob("d43_execution_*IST.json")) if S.paths.manifests_dir.exists() else []
pytestmark = pytest.mark.skipif(not MANIFESTS, reason="no local D43 execution manifest")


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
                   ("TRENT.NS", "2026-01-01", "yahoo_data_error")}
    for r in w.itertuples():
        assert r.forced_decision < r.exit_fill < r.ex_date == r.stock_return_nan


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


def test_t6_exec_matches_official_on_out_of_sample_dates(built, periods):
    _, frames, _ = built
    conn = db.connect(S.paths.metadata_db)
    try:
        isin = {t: db.find_instrument(conn, t)["isin"] for t in frames}
    finally:
        conn.close()
    cache: dict[date, dict] = {}
    checked = 0
    for lp in periods:
        if lp.status != "verified" or lp.ticker not in frames:
            continue
        for d in lp.out_of_sample_dates:
            day = S.paths.raw_dir / "bhavcopy" / d.strftime("%Y%m%d")
            files = sorted(day.glob("*.zip")) if day.exists() else []
            assert files, f"missing bhavcopy for {d}"
            if d not in cache:
                cache[d] = parse_bhavcopy(files[0].read_bytes())
            row, _ = match_row(cache[d], isin[lp.ticker], lp.ticker.removesuffix(".NS"))
            assert row is not None, (lp.ticker, d)
            ex = frames[lp.ticker].loc[d, "exec_close"]
            assert abs(ex / row.close - 1) <= CLOSE_REL_TOL, (lp.ticker, d, ex, row.close)
            assert abs(ex / row.close - 1) < 1e-4, (lp.ticker, d)   # in practice exact
            checked += 1
    assert checked >= 100
