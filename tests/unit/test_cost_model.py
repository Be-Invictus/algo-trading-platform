"""M3 CostModel (PLANNING §6.1, §3 M3) with the D53 rounding convention. No network.

Hand calculations below use the frozen Schedule A rates (config/costs/standardized.yaml, unchanged):
buy:  STT 0.001, stamp 0.00015, NSE txn 0.0000307, SEBI Rs 10/crore (= 0.000001), GST 0.18 x (txn + SEBI)
      -> combined buy rate 0.001187406 of turnover
sell: STT 0.001, NSE txn, SEBI, GST -> 0.001037406 of turnover, plus DP Rs 15.34 (GST-inclusive)
"""
from __future__ import annotations

import dataclasses
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from types import MappingProxyType

import pytest

from atrp.backtest.costs import CostError, CostModel, load_cost_schedule, round_total
from atrp.backtest.execution import ExecutionConfig

T = date(2024, 1, 2)


def _cfg(scale: float = 1.0, schedule_id: str = "standardized") -> ExecutionConfig:
    return ExecutionConfig("next_open", 1_000_000.0, 10.0, schedule_id, scale, False, False)  # type: ignore[arg-type]


def _model(scale: float = 1.0) -> CostModel:
    return CostModel(load_cost_schedule(), _cfg(scale))


def _synthetic(**values: float) -> CostModel:
    """Schedule A structure with test-only rates (every component not named is 0). Test fixture only."""
    sched = load_cost_schedule()
    comps = {n: dataclasses.replace(c, value=values.get(n, 0.0)) for n, c in sched.components.items()}
    return CostModel(dataclasses.replace(sched, components=MappingProxyType(comps)), _cfg())


# ---------------------------------------------------------------- hand calculations (Rs-exact)

def test_hand_buy_399_at_2502_50():
    # T = 399 x 2,502.50 = 998,497.50
    # STT 998.4975; stamp 149.774625; txn 30.65387325; SEBI 0.9984975; GST 0.18 x 31.65237075 = 5.697426735
    # total 1,185.621922485 -> Rs 1,185.62
    b = _model().cost("buy", 399, 2502.50, T)
    assert b.stt == Decimal("998.4975")
    assert b.stamp_duty == Decimal("149.774625")
    assert b.exchange_txn == Decimal("30.65387325")
    assert b.sebi_fee == Decimal("0.9984975")
    assert b.gst == Decimal("5.697426735")
    assert b.brokerage == 0 and b.dp_charge == 0
    assert b.unrounded_total == Decimal("1185.621922485")
    assert b.total == Decimal("1185.62")
    assert b.total_inr == 1185.62


def test_hand_sell_399_at_2597_40():
    # T = 1,036,362.60; STT 1,036.3626; txn 31.81633182; SEBI 1.0363626; GST 0.18 x 32.85269442 = 5.9134849956;
    # DP 15.34 -> total 1,090.4687794156 -> Rs 1,090.47
    s = _model().cost("sell", 399, 2597.40, T)
    assert s.stamp_duty == 0
    assert s.dp_charge == Decimal("15.34")
    assert s.unrounded_total == Decimal("1090.4687794156")
    assert s.total == Decimal("1090.47")


def test_hand_buy_at_2x_scale():
    # every component doubled: 2 x 1,185.621922485 = 2,371.24384497 -> Rs 2,371.24
    b = _model(2.0).cost("buy", 399, 2502.50, T)
    assert b.unrounded_total == Decimal("2371.243844970")
    assert b.total == Decimal("2371.24")


def test_two_trade_ledger_hand_calculation_to_the_paisa():
    from atrp.backtest.ledger import Ledger
    m, lg = _model(), Ledger(1_000_000.0)
    buy = m.cost("buy", 399, 2502.50, T)
    lg.buy(T, 399, 2502.50, buy.total_inr)            # 1,000,000 - 998,497.50 - 1,185.62 = 316.88
    assert lg.cash == 316.88
    sell = m.cost("sell", 399, 2597.40, date(2024, 2, 1))
    lg.sell(date(2024, 2, 1), 399, 2597.40, sell.total_inr)   # 316.88 + 1,036,362.60 - 1,090.47 = 1,035,589.01
    assert lg.cash == 1_035_589.01


# ---------------------------------------------------------------- D53 rounding

def test_round_total_is_half_up():
    assert round_total(Decimal("0.005")) == Decimal("0.01")
    assert round_total(Decimal("1.125")) == Decimal("1.13")      # half-even would give 1.12
    assert round_total(Decimal("2.675")) == Decimal("2.68")
    assert round_total(Decimal("1.124999999")) == Decimal("1.12")
    assert round_total(Decimal("1.125000001")) == Decimal("1.13")


@pytest.mark.parametrize("price,expected", [
    (5.0, "0.01"),          # 0.005 exact tie -> up
    (4.99, "0.00"),         # 0.00499 just below
    (5.01, "0.01"),         # 0.00501 just above
    (1125.0, "1.13"),       # 1.125 exact tie -> up (not banker's 1.12)
    (1124.99, "1.12"),      # 1.12499
    (1125.01, "1.13"),      # 1.12501
])
def test_half_paisa_boundaries_through_cost_model(price, expected):
    b = _synthetic(stt=0.001).cost("buy", 1, price, T)
    assert b.total == Decimal(expected)


def test_aggregate_rounding_differs_from_per_component_rounding():
    # q = 1 at Rs 4.40 (real rates): STT 0.0044, stamp 0.00066, txn 0.00013508, SEBI 0.0000044, GST 0.0000251064
    # aggregate 0.0052245864 -> Rs 0.01 ; each component rounded separately -> 0.00 + ... = Rs 0.00
    b = _model().cost("buy", 1, 4.40, T)
    assert b.unrounded_total == Decimal("0.0052245864")
    assert b.total == Decimal("0.01")
    parts = [b.brokerage, b.stt, b.stamp_duty, b.exchange_txn, b.sebi_fee, b.gst, b.dp_charge]
    per_component = sum(p.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) for p in parts)
    assert per_component == Decimal("0.00") != b.total


def test_components_are_not_rounded():
    b = _model().cost("buy", 3, 333.33, T)
    assert b.stt == Decimal("0.99999")        # 999.99 x 0.001, full precision
    assert b.unrounded_total == sum([b.brokerage, b.stt, b.stamp_duty, b.exchange_txn, b.sebi_fee, b.gst,
                                     b.dp_charge])


# ---------------------------------------------------------------- zero, small, large

def test_zero_scale_is_frictionless():
    for side in ("buy", "sell"):
        b = _model(0.0).cost(side, 399, 2502.50, T)
        assert b.total == Decimal("0.00") and b.unrounded_total == 0 and b.dp_charge == 0


def test_large_trades():
    # T = 100,000 x 10,000 = 1e9 -> buy 1e9 x 0.001187406 = 1,187,406.00
    assert _model().cost("buy", 100_000, 10_000.0, T).total == Decimal("1187406.00")
    # sell 1e9 x 0.001037406 + 15.34 = 1,037,421.34
    assert _model().cost("sell", 100_000, 10_000.0, T).total == Decimal("1037421.34")


def test_small_sell_dominated_by_dp_charge():
    # T = 1 x 10.00: STT 0.01, txn 0.000307, SEBI 0.00001, GST 0.00005706, DP 15.34 -> 15.35037406 -> 15.35
    assert _model().cost("sell", 1, 10.0, T).total == Decimal("15.35")


# ---------------------------------------------------------------- provenance and validation

def test_provenance_and_broker_label():
    b = _model().cost("buy", 1, 100.0, T)
    assert b.reference_broker == "zerodha"
    assert b.provenance["exchange_txn"] == "primary_verified"
    assert b.provenance["stt"] == "secondary_only"
    assert set(b.provenance) == {"brokerage", "stt", "stamp_duty", "exchange_txn", "sebi_fee", "gst", "dp_charge"}


def test_schedule_mismatch_refused():
    with pytest.raises(CostError, match="does not match"):
        CostModel(load_cost_schedule(), _cfg(schedule_id="historical"))


@pytest.mark.parametrize("args", [("short", 1, 10.0, T), ("buy", 0, 10.0, T), ("buy", 1.5, 10.0, T),
                                  ("buy", True, 10.0, T), ("buy", 1, 0.0, T), ("buy", 1, float("nan"), T),
                                  ("buy", 1, 10.0, "2024-01-02")])
def test_invalid_requests(args):
    with pytest.raises(CostError):
        _model().cost(*args)


def test_frozen_schedule_file_unchanged():
    assert load_cost_schedule().sha256.startswith("4dcc7dc3745acd2d")
