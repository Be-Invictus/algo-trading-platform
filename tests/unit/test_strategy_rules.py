"""M2 U3 (M2-A2): rule tables for MA level, Wilder RSI and Bollinger — D45, D50, config/strategies.yaml.

Small windows are used where an equality edge must be produced exactly (values worked out by hand in the comments);
the approved config parameters are used for readiness, contract conformance and a cross-check against the
INDEPENDENT reference indicator values of tests/fixtures/m2/indicator_reference.csv.
"""
from __future__ import annotations

import csv
from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest
import yaml

from atrp.common.config import PROJECT_ROOT
from atrp.strategies import (BollingerStrategy, MovingAverageLevel, StrategyContractError, WilderRsiStrategy,
                             validate_positions)

CONFIG = yaml.safe_load((PROJECT_ROOT / "config" / "strategies.yaml").read_text(encoding="utf-8"))["strategies"]
REF = PROJECT_ROOT / "tests" / "fixtures" / "m2" / "indicator_reference.csv"


def sig(values, **extra) -> pd.DataFrame:
    idx = pd.Index([date(2020, 1, 1) + timedelta(days=i) for i in range(len(values))], name="session_date")
    df = pd.DataFrame({"signal_close": [np.nan if v is None else float(v) for v in values]}, index=idx)
    for k, v in extra.items():
        df[k] = v
    return df


def ma(fast=2, slow=3, **over) -> MovingAverageLevel:
    p = {**CONFIG["ma_50_200"], "fast_window": fast, "slow_window": slow, "warmup_valid_closes": slow, **over}
    return MovingAverageLevel("ma_test", p)


def rsi(period=2, **over) -> WilderRsiStrategy:
    p = {**CONFIG["rsi_14"], "period": period, "warmup_valid_closes": period + 1, **over}
    return WilderRsiStrategy("rsi_test", p)


def bb(window=2, num_std=0.5, **over) -> BollingerStrategy:
    p = {**CONFIG["bollinger_20_2"], "window": window, "num_std": num_std, "warmup_valid_closes": window, **over}
    return BollingerStrategy("bb_test", p)


def run(strategy, values) -> list[int]:
    out = strategy.generate_positions(sig(values))
    assert out.dtype == np.int64
    return out.tolist()


# ------------------------------------------------------------------------------------------------ MA level (P1, P4)

@pytest.mark.parametrize("values,expected,why", [
    # fast=SMA2, slow=SMA3, ready at the 3rd valid close
    ([1, 2, 3], [0, 0, 1], "t2: fast 2.5 > slow 2 -> 1 at the readiness session (level rule applies immediately)"),
    ([3, 2, 1], [0, 0, 0], "t2: fast 1.5 < slow 2 -> 0"),
    ([2, 2, 2], [0, 0, 0], "t2: fast 2 == slow 2 -> tie_target 0 (P1)"),
    ([1, 2, 3, 1], [0, 0, 1, 0], "t3: fast (3+1)/2=2 == slow (2+3+1)/3=2 -> 0, not 'hold' (P1 stateless)"),
    ([1, 2, 3, 2], [0, 0, 1, 1], "t3: fast 2.5 > slow 7/3"),
    ([1, 2, 3, 0.5, 4], [0, 0, 1, 0, 0], "t3: fast 1.75 < slow 1.8333 -> 0; t4: fast 2.25 < slow (3+0.5+4)/3 = 2.5 -> 0"),
    ([3, 2, 1, 4], [0, 0, 0, 1], "t3: fast 2.5 > slow 7/3 -> 1 (no trigger needed: level rule)"),
])
def test_ma_rule_table(values, expected, why):
    assert run(ma(), values) == expected, why


def test_ma_missing_closes_hold_and_count_valid_rows_only():
    # missing at t1 (before readiness) -> 0; ready at the 3rd VALID close (t3)
    assert run(ma(), [1, None, 2, 3]) == [0, 0, 0, 1]
    # long at t2, missing t3 -> hold 1; t4 valid rows 1,2,3,1 -> fast 2 == slow 2 -> 0
    assert run(ma(), [1, 2, 3, None, 1]) == [0, 0, 1, 1, 0]
    # flat, missing -> hold 0
    assert run(ma(), [3, 2, 1, None]) == [0, 0, 0, 0]


# ------------------------------------------------------------------------------------------------ RSI (strict; P4)

@pytest.mark.parametrize("values,expected,why", [
    # period 2, ready at the 3rd valid close
    ([3, 2, 1], [0, 0, 1], "seed G=0, L=1 -> RSI 0 < 30: entry ON the readiness session (P4 'on or after')"),
    ([10, 13, 6], [0, 0, 0], "G=1.5, L=3.5 -> RSI exactly 30: strict, no entry"),
    ([10, 13, 6.1], [0, 0, 0], "G=1.5, L=3.45 -> RSI 30.30 > 30: no entry"),
    ([10, 13, 5.9], [0, 0, 1], "G=1.5, L=3.55 -> RSI 29.70 < 30: entry"),
    ([5, 5, 5, 5], [0, 0, 0, 0], "flat: RSI 50 (D45 M2-D3) -> no trigger"),
    ([1, 2, 3, 4], [0, 0, 0, 0], "zero loss: RSI 100 (P5b) while flat -> exit trigger has no effect"),
    ([10, 9, 7, 10.5], [0, 0, 1, 1], "t2 RSI 0 -> 1; t3 G=1.75, L=0.75 -> RSI exactly 70: strict, no exit"),
    ([10, 9, 7, 10.5, 11], [0, 0, 1, 1, 0], "t4 RSI > 70 -> exit"),
    ([3, 2, 1, 2, 3, 4], [0, 0, 1, 1, 0, 0], "t3 RSI 50 hold; t4 75 -> exit; t5 87.5 while flat -> stays 0"),
    ([3, 2, 1, 0.5, 0.25], [0, 0, 1, 1, 1], "repeated entry triggers while long -> stays 1"),
    ([3, 2, 1, 2, 3, 2, 1, 0.5], [0, 0, 1, 1, 0, 0, 1, 1],
     "exit at t4 (75); t5 RSI 37.5 -> stays 0; t6 G=0.1875, L=0.8125 -> 18.75 < 30: fresh re-entry; t7 hold"),
])
def test_rsi_rule_table(values, expected, why):
    assert run(rsi(), values) == expected, why


def test_rsi_missing_closes_hold_and_readiness_counts_valid_rows():
    assert run(rsi(), [3, None, 2, 1]) == [0, 0, 0, 1]                 # ready at the 3rd valid close (t3)
    assert run(rsi(), [3, 2, 1, None, 2, 3]) == [0, 0, 1, 1, 1, 0]     # held through the gap; t5 RSI 75 -> exit


# ------------------------------------------------------------------------------------------------ Bollinger (P3, P5e)

@pytest.mark.parametrize("strategy,values,expected,why", [
    # window 2: middle = (a+b)/2, sigma (ddof 0) = |a-b|/2
    (bb(num_std=1.0), [10, 8], [0, 0], "k=1: lower = 9 - 1 = 8 == close: strict entry, no trigger (P3)"),
    (bb(num_std=0.5), [10, 8], [0, 1], "k=0.5: lower 8.5 > close 8 -> entry on the readiness session (P4)"),
    (bb(num_std=0.5), [10, 8, 8], [0, 1, 0], "t2: middle (8+8)/2 = 8 == close 8 -> exit (>=, P3)"),
    (bb(num_std=0.5), [10, 8, 7.9], [0, 1, 1], "t2: middle 7.95 > close 7.9 -> hold"),
    (bb(num_std=0.5), [10, 8, 9], [0, 1, 0], "t2: close 9 > middle 8.5 -> exit"),
    (bb(num_std=0.5), [10, 10, 10], [0, 0, 0], "sigma 0: lower = middle = close -> strict entry cannot trigger (P5e)"),
    (bb(num_std=0.5), [10, 8, 8, 8], [0, 1, 0, 0], "sigma 0 while long -> exit (close == middle); stays flat"),
    (bb(num_std=0.5), [10, 8, 6, 4], [0, 1, 1, 1], "repeated entry triggers while long -> stays 1"),
    (bb(num_std=0.5), [10, 8, 9, 7], [0, 1, 0, 1], "re-entry after an exit needs a fresh close < lower"),
])
def test_bollinger_rule_table(strategy, values, expected, why):
    assert run(strategy, values) == expected, why


def test_bollinger_missing_closes_hold_and_readiness_counts_valid_rows():
    assert run(bb(num_std=0.5), [10, None, 8]) == [0, 0, 1]            # ready at the 2nd VALID close
    assert run(bb(num_std=0.5), [10, 8, None, 8]) == [0, 1, 1, 0]      # held through the gap, then middle 8 -> exit


# ------------------------------------------------------------------------------------------------ approved config

def approved():
    return [MovingAverageLevel("ma_50_200", CONFIG["ma_50_200"]), WilderRsiStrategy("rsi_14", CONFIG["rsi_14"]),
            BollingerStrategy("bollinger_20_2", CONFIG["bollinger_20_2"])]


def reference_rows(sid="trend_noise"):
    with open(REF, encoding="utf-8", newline="") as fh:
        return [r for r in csv.DictReader(fh) if r["series"] == sid]


def test_readiness_with_approved_parameters_counts_valid_closes():
    # 230 sessions, 7 missing; strictly falling then rising so each strategy CAN be long right at readiness
    raw = [300.0 - i for i in range(120)] + [180.0 + 3 * i for i in range(110)]
    for i in (3, 4, 50, 120, 121, 122, 199):
        raw[i] = None
    valid = [i for i, v in enumerate(raw) if v is not None]
    for st, k in zip(approved(), (200, 15, 20)):
        out = st.generate_positions(sig(raw))
        assert (out.iloc[: valid[k - 1]] == 0).all(), st.name           # 0 before the k-th valid close
    # RSI and Bollinger can trigger at readiness on a falling series: falling from the start -> entry at readiness
    falling = sig([300.0 - i for i in range(30)])
    assert approved()[1].generate_positions(falling).iloc[14] == 1      # RSI 0 at the 15th valid close
    # Bollinger on 300..281: middle 290.5, sigma = sqrt(399/12) = 5.766, lower = 278.97 < close 281 -> no entry
    assert approved()[2].generate_positions(falling).iloc[19] == 0


def test_rules_match_independent_reference_with_approved_parameters():
    """Positions recomputed in the test from the INDEPENDENT reference indicators (no implementation code)."""
    for sid in ("trend_noise", "flat_up_down"):
        rows = reference_rows(sid)
        closes = [None if r["close"] == "" else float(r["close"]) for r in rows]
        f = lambda k: [float("nan") if r[k] == "" else float(r[k]) for r in rows]
        sma50, sma200, r14, lo, mid = f("sma50"), f("sma200"), f("rsi14"), f("bb20_low"), f("bb20_mid")
        # no reference value sits within 1e-9 of a decision boundary (otherwise ulp-level differences could matter)
        safe = lambda a, b: np.isnan(a) or np.isnan(b) or abs(a - b) > 1e-9 or a == b
        for i, c in enumerate(closes):
            assert safe(sma50[i], sma200[i]) and safe(r14[i], 30.0) and safe(r14[i], 70.0)
            if c is not None:
                assert safe(c, lo[i]) and safe(c, mid[i])
        exp_ma, exp_rsi, exp_bb, cur_r, cur_b, cur_m = [], [], [], 0, 0, 0
        for i, c in enumerate(closes):
            if c is not None and not np.isnan(sma200[i]):
                cur_m = 1 if sma50[i] > sma200[i] else 0
            if c is not None and not np.isnan(r14[i]):
                cur_r = 1 if (cur_r == 0 and r14[i] < 30) else 0 if (cur_r == 1 and r14[i] > 70) else cur_r
            if c is not None and not np.isnan(lo[i]):
                cur_b = 1 if (cur_b == 0 and c < lo[i]) else 0 if (cur_b == 1 and c >= mid[i]) else cur_b
            exp_ma.append(cur_m), exp_rsi.append(cur_r), exp_bb.append(cur_b)
        got = [st.generate_positions(sig(closes)).tolist() for st in approved()]
        assert got == [exp_ma, exp_rsi, exp_bb], sid
        if sid == "trend_noise":
            assert 0 < sum(exp_rsi) < len(exp_rsi) and 0 < sum(exp_bb) < len(exp_bb)   # both states exercised


# ------------------------------------------------------------------------------------------------ contract

def test_all_three_conform_to_the_contract_and_read_signal_close_only():
    rows = reference_rows()
    closes = [None if r["close"] == "" else float(r["close"]) for r in rows]
    base = sig(closes)
    extra = sig(closes, signal_open=999.0, signal_high=1e6, signal_low=1e-3, signal_volume=1.0)
    for st in approved():
        out = st.generate_positions(base)
        assert validate_positions(out, base.index) is out
        assert out.tolist() == st.generate_positions(extra).tolist()     # other signal_* columns are ignored
        assert out.tolist() == st.generate_positions(base).tolist()      # deterministic
        with pytest.raises(StrategyContractError):
            st.generate_positions(sig(closes, exec_close=1.0))           # execution prices refused
        with pytest.raises(StrategyContractError):
            st.generate_positions(sig(closes, stock_return=0.0))


def test_no_internal_shift_a_jump_at_t_changes_target_at_t():
    # MA: flat 100s make SMA50 == SMA200 (tie -> 0); a jump at t makes fast > slow AT t, not at t+1
    vals = [100.0] * 210
    vals[205] = 200.0
    out = approved()[0].generate_positions(sig(vals))
    assert out.iloc[204] == 0 and out.iloc[205] == 1


# ------------------------------------------------------------------------------------------------ parameter guard

@pytest.mark.parametrize("cls,key,over,msg", [
    (MovingAverageLevel, "ma_50_200", {"tie_target": 1}, "not supported"),
    (MovingAverageLevel, "ma_50_200", {"at_readiness": "flat_until_trigger"}, "not supported"),
    (MovingAverageLevel, "ma_50_200", {"warmup_valid_closes": 50}, "warmup"),
    (MovingAverageLevel, "ma_50_200", {"fast_window": 200}, "fast_window"),
    (WilderRsiStrategy, "rsi_14", {"seed": "ema"}, "not supported"),
    (WilderRsiStrategy, "rsi_14", {"warmup_valid_closes": 14}, "period \\+ 1"),
    (WilderRsiStrategy, "rsi_14", {"entry_below": 80}, "entry_below"),
    (WilderRsiStrategy, "rsi_14", {"period": 14.0}, "period"),
    (BollingerStrategy, "bollinger_20_2", {"std_ddof": 1}, "not supported"),
    (BollingerStrategy, "bollinger_20_2", {"entry": "close_at_or_below_lower"}, "not supported"),
    (BollingerStrategy, "bollinger_20_2", {"exit": "close_above_middle"}, "not supported"),
    (BollingerStrategy, "bollinger_20_2", {"zero_std": "special_case"}, "not supported"),
    (BollingerStrategy, "bollinger_20_2", {"num_std": True}, "num_std"),
])
def test_unsupported_or_inconsistent_parameters_are_refused(cls, key, over, msg):
    with pytest.raises(StrategyContractError, match=msg):
        cls("x", {**CONFIG[key], **over})


@pytest.mark.parametrize("cls,key", [(MovingAverageLevel, "ma_50_200"), (WilderRsiStrategy, "rsi_14"),
                                     (BollingerStrategy, "bollinger_20_2")])
def test_missing_parameter_is_refused(cls, key):
    p = dict(CONFIG[key])
    p.pop("warmup_valid_closes")
    with pytest.raises(StrategyContractError, match="missing parameters"):
        cls("x", p)
