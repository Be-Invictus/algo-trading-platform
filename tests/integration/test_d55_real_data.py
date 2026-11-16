"""D55 (Option C) on the real local D43 build: clean starts, refusal before E, fresh ledger at E, warm-up separation,
provenance, BAJFINANCE retained, D41 unchanged. Skipped when the local D43 execution build is absent.

Expected clean starts are taken from the hash-checked window table at test time (not typed into code); the test also
pins the approved scope (the seven D55 stocks) so a change in the bound window table cannot widen it silently.
"""
from __future__ import annotations

import json
from datetime import date

import numpy as np
import pandas as pd
import pytest

from atrp.backtest.costs import CostModel, load_cost_schedule
from atrp.backtest.engine import BacktestEngine
from atrp.backtest.execution import ExecutionConfig
from atrp.backtest.inputs import InputError, load_engine_inputs
from atrp.common.config import PROJECT_ROOT, file_sha256, load_settings
from atrp.data.calendar import TradingCalendar, load_reconciliation, xbom_sessions
from atrp.data.signals import execution_manifest, load_signals
from atrp.data.universe import exclusion_map, load_d41_eligibility, load_exclusions, load_order_file

MANIFESTS = list((PROJECT_ROOT / "data" / "manifests").glob("d43_execution_*.json"))
pytestmark = pytest.mark.skipif(not MANIFESTS, reason="no local D43 execution manifest")

D55_STOCKS = {"BHARTIARTL.NS", "GRASIM.NS", "ITC.NS", "RELIANCE.NS", "SHRIRAMFIN.NS", "TATASTEEL.NS", "TRENT.NS"}
DATA_END = date(2026, 11, 9)
D41_SHA = "78a12801b68fea924c0f5393151e6a867150dc14fc9e6b6a4310105337411298"   # D41 eligibility file hash after
# the D56 rebuild (2026-11-16): only source.execution_manifest/sha256 changed; was 82cf1258…b4adc5 (D43 build 20261111T105517)


@pytest.fixture(scope="module")
def cal() -> TradingCalendar:
    base, _ = xbom_sessions(date(2014, 1, 1), date(2026, 12, 31))
    return TradingCalendar(base, load_reconciliation(PROJECT_ROOT / "config" / "calendar_reconciliation.yaml"),
                           start=date(2014, 1, 1), end=date(2026, 12, 31))


@pytest.fixture(scope="module")
def table() -> tuple[pd.DataFrame, str, dict]:
    man = json.loads(execution_manifest().read_text(encoding="utf-8"))
    p = PROJECT_ROOT / man["windows"]["path"]
    assert file_sha256(p) == man["windows"]["sha256"]
    return pd.read_parquet(p), man["windows"]["sha256"], man


def test_affected_set_and_clean_starts_match_window_table(cal, table):
    win, sha, _ = table
    assert set(win["ticker"]) == D55_STOCKS
    latest = win.groupby("ticker")["ex_date"].max()
    for t in sorted(D55_STOCKS):
        e = latest[t]
        inp = load_engine_inputs(t, cal, e, DATA_END)                      # start exactly at E: accepted
        assert inp.provenance["d55_affected"] is True
        assert inp.provenance["d55_clean_start"] == e
        assert inp.provenance["d55_windows_sha256"] == sha
        assert inp.prices.index[0] == e


@pytest.mark.parametrize("ticker", sorted(D55_STOCKS))
def test_start_before_clean_start_is_refused(cal, table, ticker):
    e = table[0].groupby("ticker")["ex_date"].max()[ticker]
    one_before = cal.sessions(date(2014, 1, 1), e)[-2]
    with pytest.raises(InputError, match=rf"D55.*{e}"):
        load_engine_inputs(ticker, cal, one_before, DATA_END)


def test_provenance_ranges_and_counts(cal, table):
    win, _, man = table
    latest = win.groupby("ticker")["ex_date"].max()
    total = 0
    for t in sorted(D55_STOCKS):
        e = latest[t]
        p = load_engine_inputs(t, cal, e, DATA_END).provenance
        out = [o for o in man["outputs"] if o["ticker"] == t][0]
        ex = pd.read_parquet(PROJECT_ROOT / out["path"])
        sess = set(cal.sessions(ex.index[0], ex.index[-1]))
        pre = [d for d in ex.index if ex.loc[d, "verified"] and d in sess and d < e]       # independent count
        assert p["d55_excluded_verified_sessions"] == len(pre) > 0
        assert p["d55_excluded_range"] == (pre[0], pre[-1])
        assert p["d41_counts"].startswith("unchanged")
        total += len(pre)
    assert total == 12_570                                                   # 2026-11-16 read-only assessment


def test_trent_has_210_evaluated_verified_sessions(cal, table):
    e = table[0].groupby("ticker")["ex_date"].max()["TRENT.NS"]
    inp = load_engine_inputs("TRENT.NS", cal, e, DATA_END)
    assert int((inp.prices["verified"] == True).sum()) == 210              # noqa: E712


def test_bajfinance_not_affected_full_history_and_ten_dividends(cal):
    inp = load_engine_inputs("BAJFINANCE.NS", cal, date(2016, 9, 8), DATA_END)
    assert inp.provenance["d55_affected"] is False and inp.provenance["d55_clean_start"] is None
    divs = [d for d in inp.corporate_actions.dividends if d.ex_date <= date(2025, 6, 15)]
    assert len(divs) == 10
    assert all(d.amount_status == "unverified" for d in inp.corporate_actions.dividends)
    rec = pd.read_parquet(sorted((PROJECT_ROOT / "data" / "processed" / "prices").glob("*_BAJFINANCE.NS/*.parquet"))[-1])
    for d in divs:                                                          # D42: served x factor_F, unchanged
        assert d.dps_unadj == pytest.approx(float(rec.loc[d.ex_date, "dividends"]) *
                                            float(rec.loc[d.ex_date, "factor_F"]), abs=1e-12)


def test_run_at_e_fresh_ledger_and_pre_e_prices_cannot_affect_it(cal, table):
    e = table[0].groupby("ticker")["ex_date"].max()["ITC.NS"]
    inp = load_engine_inputs("ITC.NS", cal, e, DATA_END)
    pos = pd.Series(1, index=inp.prices.index, dtype="int64")
    cfg = ExecutionConfig("next_open", 1_000_000.0, 10.0, "standardized", 1.0, False, False)  # type: ignore[arg-type]
    eng = BacktestEngine(cfg, CostModel(load_cost_schedule(), cfg), cal, regime_variant="primary")
    r = eng.run(inp.prices, inp.corporate_actions, pos)
    assert r.equity.loc[e] == 1_000_000.0 and r.share_series.loc[e] == 0 and r.receivable_series.loc[e] == 0.0
    assert (r.trades["session"] > e).all() and r.provenance_summary["forced_exits"] == 0
    # pre-E rows with arbitrary prices handed to the engine are outside the run and change nothing
    pre_idx = pd.Index(cal.sessions(date(2024, 12, 2), e)[:-1], dtype=object)
    junk = pd.DataFrame({"exec_open": 1.0, "exec_close": 9e9, "verified": True}, index=pre_idx)
    r2 = eng.run(pd.concat([junk, inp.prices]), inp.corporate_actions, pos)
    pd.testing.assert_series_equal(r.equity, r2.equity)
    pd.testing.assert_frame_equal(r.trades, r2.trades)


def test_pre_e_verified_closes_remain_available_for_warm_up(cal, table):
    latest = table[0].groupby("ticker")["ex_date"].max()
    for t in sorted(D55_STOCKS):
        sig = load_signals(t, cal).signals["signal_close"]
        assert int(sig[sig.index < latest[t]].notna().sum()) > 0            # warm-up data (signals path only)


def test_d41_configuration_and_counts_unchanged():
    assert file_sha256(PROJECT_ROOT / "config" / "d41_eligibility.yaml") == D41_SHA
    s = load_settings()
    order = load_order_file(s.universe_reduction.order_file, expected_seed=s.seeds["global"],
                            expected_size=s.universe.expected_constituents)
    excl = exclusion_map(load_exclusions(PROJECT_ROOT / "config" / "universe_exclusions.yaml", order.isins))
    research = [i for i in order.isins if i not in excl]
    st = load_d41_eligibility(PROJECT_ROOT / "config" / "d41_eligibility.yaml", research)
    assert len(st) == 49 and sum(s.eligible for s in st) == 48
    assert {s.ticker for s in st if not s.eligible} == {"ADANIENT.NS"}
    assert all(s.eligible for s in st if s.ticker in D55_STOCKS)            # D55 does not alter D41 outcomes
