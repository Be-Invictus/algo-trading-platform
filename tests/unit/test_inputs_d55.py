"""D55 enforcement in ``load_engine_inputs`` on a synthetic, self-contained project root (no project data, no network).

The synthetic root mirrors the real hash chain: config/d41_eligibility.yaml -> execution manifest -> execution file,
M1d file and D43 window table, each bound by SHA-256.
"""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from atrp.backtest.costs import CostModel, load_cost_schedule
from atrp.backtest.engine import BacktestEngine
from atrp.backtest.execution import ExecutionConfig
from atrp.backtest.inputs import InputError, load_engine_inputs
from atrp.common.config import file_sha256
from atrp.data.calendar import TradingCalendar

START, END = date(2024, 1, 1), date(2024, 12, 31)


def _calendar() -> TradingCalendar:
    days, d = [], START
    while d <= END:
        if d.weekday() < 5:
            days.append(d)
        d += timedelta(days=1)
    return TradingCalendar(days, (), start=START, end=END)


CAL = _calendar()
S = CAL.sessions(START, END)
E = S[40]                                   # windowed stock: latest window ex-date
E_EARLY = S[15]                             # an earlier window for the same stock (the latest one must win)


def _exec_frame(n: int, g_pre: float, g_post: float, e: date, g_mid: float | None = None) -> pd.DataFrame:
    idx = pd.Index(S[:n], dtype=object, name="session_date")
    opens = np.array([100.0 + i for i in range(n)])
    days = np.array(S[:n], dtype=object)
    g = np.where(days < e, g_pre, g_post)
    if g_mid is not None:                       # a hidden level change AFTER e (inside the clean period)
        g = np.where((days >= e) & (days < S[60]), g_mid, g)
    return pd.DataFrame({"exec_open": opens, "exec_close": opens + 0.5, "verified": True, "factor_F": 1.0,
                         "level_g": g, "signal_close": opens + 0.5, "stock_return": np.nan}, index=idx)


def _m1d_frame(n: int, div_days: dict[int, float]) -> pd.DataFrame:
    idx = pd.Index(S[:n], dtype=object, name="session_date")
    div = np.zeros(n)
    for i, v in div_days.items():
        div[i] = v
    return pd.DataFrame({"dividends": div, "factor_F": 1.0, "dividend_unadj": div,
                         "adj_close": [100.0 + i for i in range(n)]}, index=idx)


def _write_root(tmp: Path, *, g_mid_windowed: float | None = None) -> Path:
    n = 80
    files = {}
    (tmp / "data" / "x").mkdir(parents=True)
    (tmp / "config").mkdir()
    (tmp / "data" / "manifests").mkdir()
    specs = {"WIN.NS": (_exec_frame(n, 1.05, 1.0, E, g_mid_windowed), _m1d_frame(n, {10: 2.0, 50: 3.0})),
             "FREE.NS": (_exec_frame(n, 1.00000001, 1.0, S[30]), _m1d_frame(n, {10: 1.0}))}
    outputs, inputs = [], []
    for t, (ex, rec) in specs.items():
        pe, pr = tmp / "data" / "x" / f"{t}_exec.parquet", tmp / "data" / "x" / f"{t}_m1d.parquet"
        ex.to_parquet(pe)
        rec.to_parquet(pr)
        outputs.append({"ticker": t, "path": pe.relative_to(tmp).as_posix(), "sha256": file_sha256(pe)})
        inputs.append({"ticker": t, "path": pr.relative_to(tmp).as_posix(), "sha256": file_sha256(pr)})
    win = pd.DataFrame({"ticker": ["WIN.NS", "WIN.NS"], "event_type": ["rights_issue", "demerger"],
                        "ex_date": [E_EARLY, E], "exit_fill": [S[14], S[39]], "forced_decision": [S[13], S[38]],
                        "stock_return_nan": [E_EARLY, E], "evidence": ["x", "y"]})
    pw = tmp / "data" / "x" / "windows.parquet"
    win.to_parquet(pw)
    files["windows"] = pw
    man = {"outputs": outputs, "inputs": inputs,
           "windows": {"path": pw.relative_to(tmp).as_posix(), "sha256": file_sha256(pw), "rows": 2}}
    pm = tmp / "data" / "manifests" / "exec.json"
    pm.write_text(json.dumps(man), encoding="utf-8")
    (tmp / "config" / "d41_eligibility.yaml").write_text(
        yaml.safe_dump({"source": {"execution_manifest": pm.relative_to(tmp).as_posix(),
                                   "sha256": file_sha256(pm)}}), encoding="utf-8")
    return tmp


@pytest.fixture()
def root(tmp_path: Path) -> Path:
    return _write_root(tmp_path)


def _engine() -> BacktestEngine:
    cfg = ExecutionConfig("next_open", 1_000_000.0, 10.0, "standardized", 1.0, False, False)  # type: ignore[arg-type]
    return BacktestEngine(cfg, CostModel(load_cost_schedule(), cfg), CAL, regime_variant="primary")


def test_start_before_clean_start_raises_naming_d55_and_e(root):
    with pytest.raises(InputError, match=rf"D55.*clean start {E}"):
        load_engine_inputs("WIN.NS", CAL, S[39], S[79], root=root)
    with pytest.raises(InputError, match="D55"):
        load_engine_inputs("WIN.NS", CAL, S[0], S[79], root=root)


def test_clean_start_is_latest_window_and_start_at_e_is_accepted(root):
    inp = load_engine_inputs("WIN.NS", CAL, E, S[79], root=root)
    p = inp.provenance
    assert p["d55_affected"] is True and p["d55_clean_start"] == E          # latest window, not E_EARLY
    assert p["d55_excluded_range"] == (S[0], S[39])
    assert p["d55_excluded_verified_sessions"] == 40
    assert p["d55_windows_sha256"] == file_sha256(root / "data" / "x" / "windows.parquet")
    assert p["d41_counts"].startswith("unchanged")
    assert inp.prices.index[0] == E and min(inp.prices.index) >= E            # no pre-E row is returned
    assert [d.ex_date for d in inp.corporate_actions.dividends] == [S[50]]    # pre-E dividend never booked


def test_stock_without_window_has_no_d55_floor(root):
    inp = load_engine_inputs("FREE.NS", CAL, S[0], S[79], root=root)
    assert inp.provenance["d55_affected"] is False
    assert inp.provenance["d55_clean_start"] is None
    assert inp.provenance["d55_excluded_verified_sessions"] == 0
    assert len(inp.corporate_actions.dividends) == 1                          # g differs pre-boundary: still kept


def test_tampered_window_table_fails_sha_check(root):
    pw = root / "data" / "x" / "windows.parquet"
    w = pd.read_parquet(pw)
    w.loc[1, "ex_date"] = S[45]
    w.to_parquet(pw)
    with pytest.raises(InputError, match="SHA-256"):
        load_engine_inputs("WIN.NS", CAL, E, S[79], root=root)


def test_level_g_change_after_clean_start_is_refused(tmp_path):
    r = _write_root(tmp_path, g_mid_windowed=1.02)         # hidden change after E: the boundary would not isolate it
    with pytest.raises(InputError, match="D55 . level_g"):
        load_engine_inputs("WIN.NS", CAL, E, S[79], root=r)


def test_run_from_e_starts_fresh_and_window_at_run_start_forces_nothing(root):
    inp = load_engine_inputs("WIN.NS", CAL, E, S[79], root=root)
    pos = pd.Series(1, index=inp.prices.index, dtype="int64")
    r = _engine().run(inp.prices, inp.corporate_actions, pos)
    assert r.equity.loc[E] == 1_000_000.0 and r.cash_series.loc[E] == 1_000_000.0
    assert r.share_series.loc[E] == 0 and r.receivable_series.loc[E] == 0.0
    assert r.trades["session"].iloc[0] == S[41]                               # first fill at E+1, from close E
    assert r.provenance_summary["forced_exits"] == 0
    assert not r.trades["forced_exit"].any()
    assert r.executed_target.equals(r.own_target.rename("executed_target"))   # nothing forced inside the run
