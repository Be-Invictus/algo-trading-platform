"""M5 screener (display only; D51, D52): common as-of session, ranked/unranked groups, readiness, provenance.

Synthetic, offline fixtures on a weekday calendar; the approved config/strategies.yaml (unchanged M2 strategies).
"""
from __future__ import annotations

import copy
import json
from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest
import yaml

from atrp.common.config import file_sha256
from atrp.data.calendar import TradingCalendar
from atrp.data.signals import SIGNAL_COLUMNS, load_signals
from atrp.screener.core import (D41_INELIGIBLE_NOTE, DATA_STATUS, NO_ROW_AT_AS_OF, NO_VALID_CLOSE_AT_AS_OF, RANKED,
                                UNRANKED, WARMUP_INCOMPLETE, CommonAsOf, ScreenerError, StockInput, common_as_of,
                                screen, write_csv)
from atrp.screener.provenance import requested_ends_from_chain
from atrp.strategies.config import build_strategies, load_strategies_config
from atrp.strategies.indicators import bollinger, sma, wilder_rsi

CFG = load_strategies_config()
START = date(2024, 1, 1)                                         # a Monday
END = START + timedelta(days=499)
DAYS = [START + timedelta(days=i) for i in range(500) if (START + timedelta(days=i)).weekday() < 5]
CAL = TradingCalendar(DAYS, [], start=START, end=END)
N = 300
AS_OF = DAYS[N - 1]


def signals(close) -> pd.DataFrame:
    close = np.asarray(close, dtype="float64")
    idx = pd.Index(DAYS[:len(close)], name="session_date", dtype=object)
    df = pd.DataFrame({c: close for c in SIGNAL_COLUMNS}, index=idx)
    df["signal_volume"] = np.where(np.isnan(close), np.nan, 1e6)
    return df


def rising(n=N, scale=1.0):
    return scale * (100.0 + np.arange(n) * 0.5)


def drop_at_end(n=N):
    c = rising(n)
    c[-6:] = c[-7] * np.array([0.97, 0.94, 0.91, 0.88, 0.85, 0.82])
    return c


def stock(t, close, *, eligible=True, reason=""):
    return StockInput(t, f"ISIN{t}", signals(close), eligible, reason)


def asof_for(stocks, as_of=AS_OF):
    return CommonAsOf(as_of, as_of, {s.ticker: as_of for s in stocks})


def row(res, t):
    return res.table.set_index("ticker").loc[t]


# --- common as-of session -------------------------------------------------------------------------------------------

def test_as_of_is_latest_session_on_or_before_earliest_data_end():
    sat = date(2024, 3, 9)                                       # Saturday -> Friday 8 Mar
    a = common_as_of({"A": date(2024, 6, 3), "B": sat, "C": date(2024, 5, 1)}, CAL)
    assert (a.data_end, a.as_of) == (sat, date(2024, 3, 8))


def test_as_of_errors():
    with pytest.raises(ScreenerError, match="empty"):
        common_as_of({}, CAL)
    with pytest.raises(ScreenerError, match="datetime.date"):
        common_as_of({"A": "2024-03-08"}, CAL)
    cal = TradingCalendar(DAYS, [], start=date(2023, 12, 25), end=END)
    with pytest.raises(ScreenerError, match="no trading-calendar session"):
        common_as_of({"A": date(2023, 12, 31)}, cal)


def test_data_after_as_of_is_never_used():
    longer = stock("A", drop_at_end(N + 40))
    truncated = stock("A", drop_at_end(N + 40)[:N])
    r1, r2 = screen([longer], asof_for([longer]), CFG), screen([truncated], asof_for([truncated]), CFG)
    pd.testing.assert_frame_equal(r1.table, r2.table)


def test_stock_ending_before_as_of_is_unranked_not_shifted():
    short = stock("SHORT", rising(N - 3))                        # its own latest session is 3 sessions earlier
    full = stock("FULL", rising())
    res = screen([short, full], asof_for([short, full]), CFG)
    r = row(res, "SHORT")
    assert r["status"] == UNRANKED and NO_ROW_AT_AS_OF in r["unranked_reason"]
    assert pd.isna(r["signal_close"]) and pd.isna(r["strategies_long"]) and pd.isna(r["rank"])
    assert row(res, "FULL")["status"] == RANKED


def test_stock_starting_after_as_of_is_unranked():
    s = StockInput("LATE", "ISINLATE", signals(rising(N + 10)).iloc[N:], True, "")
    r = row(screen([s], asof_for([s]), CFG), "LATE")
    assert r["status"] == UNRANKED and NO_ROW_AT_AS_OF in r["unranked_reason"]


# --- unranked: missing / unverified close, warm-up ------------------------------------------------------------------

def test_missing_close_at_as_of_is_unranked_without_filling():
    c = rising()
    c[-1] = np.nan                                               # missing or unverified (blanked by the M2 loader)
    s = stock("GAP", c)
    r = row(screen([s], asof_for([s]), CFG), "GAP")
    assert r["status"] == UNRANKED and r["unranked_reason"] == NO_VALID_CLOSE_AT_AS_OF
    for col in ("signal_close", "ma_trend_strength", "sma_50", "sma_200", "wilder_rsi_14"):
        assert pd.isna(r[col])
    for name in CFG.strategies:
        assert pd.isna(r[name])                                  # the M2 held target is NOT shown as current


def test_warmup_incomplete_lists_only_unready_strategies():
    s = stock("NEW", rising(150))
    a = CommonAsOf(DAYS[149], DAYS[149], {"NEW": DAYS[149]})
    r = row(screen([s], a, CFG), "NEW")
    assert r["status"] == UNRANKED
    assert r["unranked_reason"] == f"{WARMUP_INCOMPLETE}:ma_50_200(150/200)"
    assert r["valid_closes_to_as_of"] == 150


def test_warmup_counts_valid_closes_only():
    c = rising(N)
    c[:120] = np.nan                                              # 180 valid closes up to as_of
    s = stock("HOLES", c)
    r = row(screen([s], asof_for([s]), CFG), "HOLES")
    assert r["unranked_reason"] == f"{WARMUP_INCOMPLETE}:ma_50_200(180/200)"


def test_several_reasons_are_all_reported():
    c = rising(150)
    c[-1] = np.nan
    s = stock("BOTH", c)
    r = row(screen([s], CommonAsOf(DAYS[149], DAYS[149], {"BOTH": DAYS[149]}), CFG), "BOTH")
    assert r["unranked_reason"] == f"{NO_VALID_CLOSE_AT_AS_OF}; {WARMUP_INCOMPLETE}:ma_50_200(149/200)"


def test_exactly_warmup_valid_closes_is_ready():
    s = stock("EDGE", rising(200))
    r = row(screen([s], CommonAsOf(DAYS[199], DAYS[199], {"EDGE": DAYS[199]}), CFG), "EDGE")
    assert r["status"] == RANKED


# --- readiness: a zero target is not "not ready" --------------------------------------------------------------------

def test_flat_rsi_and_bollinger_at_ready_session_are_ranked_zero():
    s = stock("UP", rising())                                    # RSI high, close above the lower band: both flat
    r = row(screen([s], asof_for([s]), CFG), "UP")
    assert r["status"] == RANKED and r["unranked_reason"] == ""
    assert (r["ma_50_200"], r["rsi_14"], r["bollinger_20_2"], r["strategies_long"]) == (1, 0, 0, 1)


# --- values are the unchanged M2 outputs ----------------------------------------------------------------------------

@pytest.mark.parametrize("close", [rising(), drop_at_end(), rising()[::-1].copy()])
def test_targets_and_indicators_equal_m2(close):
    s = stock("X", close)
    r = row(screen([s], asof_for([s]), CFG), "X")
    sig = signals(close)
    strategies = build_strategies(CFG)
    for name, st in strategies.items():
        assert r[name] == int(st.generate_positions(sig).iloc[-1])
    cl = sig["signal_close"]
    s50, s200 = sma(cl, 50).iloc[-1], sma(cl, 200).iloc[-1]
    assert r["sma_50"] == s50 and r["sma_200"] == s200 and r["ma_trend_strength"] == s50 / s200 - 1.0
    assert r["wilder_rsi_14"] == wilder_rsi(cl, 14, flat_value=50.0, zero_loss_value=100.0).iloc[-1]
    b = bollinger(cl, 20, 2.0, ddof=0).iloc[-1]
    assert (r["bb_20_lower"], r["bb_20_middle"], r["bb_20_upper"]) == (b["lower"], b["middle"], b["upper"])
    assert r["strategies_long"] == sum(int(r[n]) for n in strategies)


def test_input_signals_not_mutated():
    s = stock("X", drop_at_end())
    before = s.signals.copy(deep=True)
    screen([s], asof_for([s]), CFG)
    pd.testing.assert_frame_equal(s.signals, before)


# --- ordering and table -----------------------------------------------------------------------------------------------

def test_order_primary_then_trend_then_ticker_then_unranked():
    stocks = [stock("ZDROP", drop_at_end()), stock("BBB", rising(scale=2.0)), stock("AAA", rising()),
              stock("CDOWN", rising()[::-1].copy()), stock("QGAP", np.r_[rising()[:-1], np.nan]),
              stock("BNEW", rising(150))]
    res = screen(stocks, asof_for(stocks), CFG)
    t = res.table
    ranked = t[t["status"] == RANKED]
    keys = list(zip(-ranked["strategies_long"], -ranked["ma_trend_strength"], ranked["ticker"]))
    assert keys == sorted(keys)
    assert list(ranked["rank"]) == list(range(1, len(ranked) + 1))
    # AAA and BBB (exact 2x scale) tie on both keys -> ticker order
    assert list(ranked["ticker"]).index("AAA") + 1 == list(ranked["ticker"]).index("BBB")
    assert list(t["status"]) == [RANKED] * len(ranked) + [UNRANKED] * 2
    assert list(t["ticker"].iloc[-2:]) == ["BNEW", "QGAP"] and t["rank"].iloc[-2:].isna().all()
    assert len(t) == len(stocks)                                  # every stock stays visible


def test_d41_ineligible_stock_is_listed_and_ranked_normally():
    s = [stock("INEL", rising(), eligible=False, reason="insufficient_valid_sessions"), stock("ELIG", rising())]
    r = row(screen(s, asof_for(s), CFG), "INEL")
    assert r["status"] == RANKED and not r["d41_eligible"] and r["d41_reason"] == "insufficient_valid_sessions"


def test_label_and_dates_carried():
    s = [stock("A", rising())]
    res = screen(s, CommonAsOf(date(2025, 2, 23), AS_OF, {"A": date(2025, 2, 23)}), CFG)
    assert "not investment advice" in res.label.lower()
    assert (res.as_of, res.data_end) == (AS_OF, date(2025, 2, 23))


def test_input_errors():
    a = stock("A", rising())
    with pytest.raises(ScreenerError, match="duplicate"):
        screen([a, a], asof_for([a]), CFG)
    with pytest.raises(ScreenerError, match="no requested data-end"):
        screen([a], CommonAsOf(AS_OF, AS_OF, {}), CFG)
    with pytest.raises(ScreenerError, match="no stocks"):
        screen([], asof_for([]), CFG)


def test_screening_leaves_config_and_strategies_unchanged():
    before = copy.deepcopy({k: dict(v) for k, v in CFG.strategies.items()})
    s = [stock("A", drop_at_end())]
    screen(s, asof_for(s), CFG)
    assert {k: dict(v) for k, v in CFG.strategies.items()} == before
    assert load_strategies_config().sha256 == CFG.sha256


# --- data-end provenance ----------------------------------------------------------------------------------------------

BUILD = [{"ticker": "A", "download_id": 1, "content_sha256": "aa"}, {"ticker": "B", "download_id": 2,
                                                                     "content_sha256": "bb"}]
CURRENT = {"A": {"download_id": 1, "content_sha256": "aa", "requested_end": "2026-11-09"},
           "B": {"download_id": 2, "content_sha256": "bb", "requested_end": "2026-11-06"}}


def test_provenance_chain_ok():
    assert requested_ends_from_chain(["A", "B"], BUILD, CURRENT) == {"A": date(2026, 11, 9), "B": date(2026, 11, 6)}


@pytest.mark.parametrize("build,current,match", [
    (BUILD, {**CURRENT, "B": {**CURRENT["B"], "download_id": 9}}, "current download is 9"),
    (BUILD, {**CURRENT, "B": {**CURRENT["B"], "content_sha256": "zz"}}, "content differs"),
    (BUILD[:1], CURRENT, r"B: 0 build input"),
    (BUILD + BUILD[1:], CURRENT, r"B: 2 build input"),
    (BUILD, {"A": CURRENT["A"]}, "B: no current download"),
    (BUILD, {**CURRENT, "B": {**CURRENT["B"], "requested_end": "06/11/2026"}}, "not an ISO date"),
])
def test_provenance_chain_refusals(build, current, match):
    with pytest.raises(ScreenerError, match=match):
        requested_ends_from_chain(["A", "B"], build, current)


# --- review corrections (2026-11-14): RSI / Bollinger readiness ------------------------------------------------------

def test_rsi_not_ready_is_unranked_with_rsi_reason():
    s = stock("TINY", rising(10))                                 # RSI needs 15 valid closes (period + 1)
    a = CommonAsOf(DAYS[9], DAYS[9], {"TINY": DAYS[9]})
    r = row(screen([s], a, CFG), "TINY")
    assert r["status"] == UNRANKED
    assert f"{WARMUP_INCOMPLETE}:rsi_14(10/15)" in r["unranked_reason"].split("; ")
    assert pd.isna(r["rsi_14"]) and pd.isna(r["wilder_rsi_14"])


def test_bollinger_not_ready_while_rsi_ready():
    s = stock("MID", rising(17))                                  # RSI ready (>= 15), Bollinger needs 20
    a = CommonAsOf(DAYS[16], DAYS[16], {"MID": DAYS[16]})
    reasons = row(screen([s], a, CFG), "MID")["unranked_reason"].split("; ")
    assert f"{WARMUP_INCOMPLETE}:bollinger_20_2(17/20)" in reasons
    assert f"{WARMUP_INCOMPLETE}:ma_50_200(17/200)" in reasons
    assert not any(x.startswith(f"{WARMUP_INCOMPLETE}:rsi_14") for x in reasons)


def test_readiness_thresholds_come_from_the_m2_config():
    need = {n: p["warmup_valid_closes"] for n, p in CFG.strategies.items()}
    assert need == {"ma_50_200": 200, "rsi_14": 15, "bollinger_20_2": 20}


# --- unverified price through the real M2 loader --------------------------------------------------------------------

def _execution_project(tmp_path, ticker, close, unverified_positions):
    """Temporary project root in the D43 execution layout read by atrp.data.signals.load_signals."""
    idx = pd.Index(DAYS[:len(close)], name="session_date")
    df = pd.DataFrame({"exec_open": close, "signal_open": close, "exec_high": close, "signal_high": close,
                       "exec_low": close, "signal_low": close, "exec_close": close, "signal_close": close,
                       "exec_volume": 1e6, "signal_volume": 1e6, "factor_F": 1.0, "level_g": 1.0,
                       "verified": True, "stock_return": 0.0}, index=idx)
    df.iloc[list(unverified_positions), df.columns.get_loc("verified")] = False   # prices present but unverified
    data = tmp_path / "data" / "processed" / "execution" / f"001_{ticker}" / "x.parquet"
    data.parent.mkdir(parents=True)
    df.to_parquet(data, engine="pyarrow")
    man = tmp_path / "data" / "manifests" / "d43_execution_x.json"
    man.parent.mkdir(parents=True)
    man.write_text(json.dumps({"outputs": [{"ticker": ticker, "path": data.relative_to(tmp_path).as_posix(),
                                            "sha256": file_sha256(data)}]}), encoding="utf-8")
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "d41_eligibility.yaml").write_text(yaml.safe_dump({"source": {
        "execution_manifest": man.relative_to(tmp_path).as_posix(), "sha256": file_sha256(man)}}),
        encoding="utf-8")
    return tmp_path


def test_unverified_price_at_as_of_via_real_loader_is_never_used(tmp_path):
    close = rising()
    root = _execution_project(tmp_path, "UNV", close, [N - 1])    # the as-of row has a price but verified=False
    sig = load_signals("UNV", CAL, root=root).signals
    assert np.isnan(sig["signal_close"].iloc[-1])                 # blanked by the M2 loader
    r = row(screen([StockInput("UNV", "I", sig, True, "")], asof_for([stock("UNV", close)]), CFG), "UNV")
    assert r["status"] == UNRANKED and r["unranked_reason"] == NO_VALID_CLOSE_AT_AS_OF
    assert pd.isna(r["signal_close"]) and r["valid_closes_to_as_of"] == N - 1


def test_unverified_history_does_not_count_toward_warmup_via_real_loader(tmp_path):
    root = _execution_project(tmp_path, "UNH", rising(), range(0, 110))   # 190 verified closes up to as-of
    sig = load_signals("UNH", CAL, root=root).signals
    r = row(screen([StockInput("UNH", "I", sig, True, "")], asof_for([stock("UNH", rising())]), CFG), "UNH")
    assert r["status"] == UNRANKED and r["unranked_reason"] == f"{WARMUP_INCOMPLETE}:ma_50_200(190/200)"


# --- freshness fields, CSV, wording ---------------------------------------------------------------------------------

def _mixed():
    st = [stock("AAA", rising()), stock("INEL", drop_at_end(), eligible=False, reason="insufficient_valid_sessions"),
          stock("GAP", np.r_[rising()[:-1], np.nan]), stock("NEW", rising(150))]
    return screen(st, CommonAsOf(date(2025, 2, 23), AS_OF, {s.ticker: date(2025, 2, 23) for s in st}), CFG)


def test_csv_carries_as_of_data_end_and_status_on_every_row(tmp_path):
    res = _mixed()
    p = write_csv(res, tmp_path / "s.csv")
    df = pd.read_csv(p, dtype=str, keep_default_na=False)
    assert len(df) == 4 and set(df["status"]) == {RANKED, UNRANKED}
    assert set(df["as_of_session"]) == {AS_OF.isoformat()}
    assert set(df["data_end"]) == {"2025-02-23"}
    assert set(df["data_status"]) == {DATA_STATUS}
    with pytest.raises(FileExistsError):                          # never overwrites an earlier output
        write_csv(res, p)


def test_cached_not_live_wording():
    res = _mixed()
    assert "cached" in DATA_STATUS and "not live" in DATA_STATUS
    note = res.freshness_note
    assert note.startswith("Cached historical data") and "not live market data" in note
    assert AS_OF.isoformat() in note and "2025-02-23" in note


def test_d41_note_wording_and_column_only_behaviour():
    t = _mixed().table.set_index("ticker")
    assert D41_INELIGIBLE_NOTE == "D41-ineligible — excluded from backtests and inference."
    assert t.at["INEL", "d41_note"] == D41_INELIGIBLE_NOTE and t.at["INEL", "status"] == RANKED
    assert t.at["AAA", "d41_note"] == "" and t.at["GAP", "d41_note"] == ""


def test_freshness_fields_do_not_change_the_ranking():
    res = _mixed()
    cols = ["rank", "ticker", "strategies_long", "ma_50_200", "rsi_14", "bollinger_20_2", "ma_trend_strength"]
    st = [stock("AAA", rising()), stock("INEL", drop_at_end(), eligible=False, reason="insufficient_valid_sessions"),
          stock("GAP", np.r_[rising()[:-1], np.nan]), stock("NEW", rising(150))]
    other = screen(st, CommonAsOf(AS_OF, AS_OF, {s.ticker: AS_OF for s in st}), CFG)
    pd.testing.assert_frame_equal(res.table[cols], other.table[cols])
