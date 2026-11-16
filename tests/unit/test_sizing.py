"""M3 cost-aware sizing (PLANNING §6.2.2 with D54; costs per D53). No network."""
from __future__ import annotations

import dataclasses
import random
from datetime import date
from decimal import Decimal
from types import MappingProxyType

import pytest

from atrp.backtest.costs import CostModel, load_cost_schedule
from atrp.backtest.execution import ExecutionConfig
from atrp.backtest.ledger import Ledger, LedgerInvariantError
from atrp.backtest.sizing import SizingError, max_affordable_quantity, size_buy

T = date(2024, 1, 2)


def _cfg(scale: float = 1.0) -> ExecutionConfig:
    return ExecutionConfig("next_open", 1_000_000.0, 10.0, "standardized", scale, False, False)  # type: ignore[arg-type]


def _model(scale: float = 1.0) -> CostModel:
    return CostModel(load_cost_schedule(), _cfg(scale))


def _synthetic(scale: float = 1.0, **values: float) -> CostModel:
    sched = load_cost_schedule()
    comps = {n: dataclasses.replace(c, value=values.get(n, 0.0)) for n, c in sched.components.items()}
    return CostModel(dataclasses.replace(sched, components=MappingProxyType(comps)), _cfg(scale))


def _ledger_refuses(cash: float, quantity: int, price: float, cost: float) -> bool:
    """Public-behaviour check: does ``Ledger.buy`` refuse this order? (Zero cash cannot open a ledger: refused.)"""
    if cash == 0:
        return True
    try:
        Ledger(cash).buy(T, quantity, price, cost)
    except LedgerInvariantError:
        return True
    return False


def test_exact_divisibility_frictionless():
    assert max_affordable_quantity(10_000.0, 100.0, _model(0.0), T) == 100


def test_exact_divisibility_float_exact_values():
    assert max_affordable_quantity(0.5, 0.25, _model(0.0), T) == 2
    assert max_affordable_quantity(2_502_500.0, 2502.5, _model(0.0), T) == 1000


def test_exact_equality_regression_0_30_cash_0_10_price():
    """Regression (fixed 2026-11-16): 3 x 0.10 = 0.30 exactly -> 3 shares, cash exactly 0.00 after the debit.
    The old float check saw 0.30000000000000004 > 0.3 and returned 2."""
    q, cost = size_buy(0.30, 0.10, _model(0.0), T)
    assert q == 3 and cost.total == Decimal("0.00")
    lg = Ledger(0.30)
    lg.buy(T, q, 0.10, cost.total_inr)
    assert lg.cash == 0.0 and Decimal(repr(lg.cash)) == Decimal("0.0")


@pytest.mark.parametrize("cash,expected_q,cash_after", [
    (0.29, 2, Decimal("0.09")),     # just below 3 x 0.10 -> reduced to 2
    (0.30, 3, Decimal("0.00")),     # exact equality -> accepted
    (0.31, 3, Decimal("0.01")),     # just above -> accepted, 0.01 left
])
def test_adjacent_boundaries_frictionless(cash, expected_q, cash_after):
    q, cost = size_buy(cash, 0.10, _model(0.0), T)
    assert q == expected_q
    lg = Ledger(cash)
    lg.buy(T, q, 0.10, cost.total_inr)
    assert Decimal(repr(lg.cash)) == cash_after
    with pytest.raises(LedgerInvariantError):          # one more share is refused by the ledger
        Ledger(cash).buy(T, q + 1, 0.10, 0.0)


def test_cost_inclusive_exact_equality_one_share():
    # 1 share at 1,000.00: cost 1.187406 -> D53 1.19; expenditure exactly 1,001.19
    m = _model()
    assert size_buy(1001.19, 1000.0, m, T)[0] == 1
    assert size_buy(1001.18, 1000.0, m, T) == (0, None)
    lg = Ledger(1001.19)
    lg.buy(T, 1, 1000.0, m.cost("buy", 1, 1000.0, T).total_inr)
    assert lg.cash == 0.0


def test_cost_inclusive_exact_equality_399_shares():
    # 399 x 2,502.50 = 998,497.50; D53 cost 1,185.62 -> expenditure exactly 999,683.12
    m = _model()
    q, cost = size_buy(999_683.12, 2502.50, m, T)
    assert (q, cost.total) == (399, Decimal("1185.62"))
    lg = Ledger(999_683.12)
    lg.buy(T, q, 2502.50, cost.total_inr)
    assert lg.cash == 0.0 and lg.shares == 399
    # one paisa less -> costs reduce the quantity to 398, and sizing and ledger agree
    q2, cost2 = size_buy(999_683.11, 2502.50, m, T)
    assert q2 == 398
    Ledger(999_683.11).buy(T, q2, 2502.50, cost2.total_inr)
    with pytest.raises(LedgerInvariantError):
        Ledger(999_683.11).buy(T, 399, 2502.50, m.cost("buy", 399, 2502.50, T).total_inr)


def test_non_divisible_cash():
    assert max_affordable_quantity(10_050.0, 100.0, _model(0.0), T) == 100


def test_costs_reduce_quantity_by_one():
    # candidate floor(1,000,000 / 2,500) = 400: 1,000,000 + cost > cash -> 399:
    # 997,500 + 997,500 x 0.001187406 (= 1,184.437485 -> 1,184.44) = 998,684.44 <= 1,000,000
    q, cost = size_buy(1_000_000.0, 2_500.0, _model(), T)
    assert q == 399
    assert str(cost.total) == "1184.44"


def test_reduction_by_more_than_one_share():
    # test-only rate STT 0.01 at 2x -> 2% cost: candidate 100; 99 -> 9,900 + 198 = 10,098 > 10,000;
    # 98 -> 9,800 + 196 = 9,996 <= 10,000
    assert max_affordable_quantity(10_000.0, 100.0, _synthetic(2.0, stt=0.01), T) == 98


def test_one_share_boundary_and_zero_affordable():
    # 1 share at 1,000: cost 1.187406 -> 1.19; needs 1,001.19
    m = _model()
    assert max_affordable_quantity(1000.0 + 1.19, 1000.0, m, T) == 1
    assert max_affordable_quantity(1001.18, 1000.0, m, T) == 0
    assert size_buy(999.99, 1000.0, m, T) == (0, None)
    assert size_buy(0.0, 1000.0, m, T) == (0, None)


def test_integer_result():
    q = max_affordable_quantity(1_000_000.0, 1234.56, _model(), T)
    assert type(q) is int and q > 0


@pytest.mark.parametrize("cash,price", [(-1.0, 10.0), (float("nan"), 10.0), (100.0, 0.0), (100.0, -1.0),
                                        (True, 10.0), (100.0, float("inf"))])
def test_invalid_inputs(cash, price):
    with pytest.raises(SizingError):
        size_buy(cash, price, _model(), T)


def test_sizing_and_ledger_use_the_same_cost_randomized():
    """The quantity chosen is accepted by the ledger with the same rounded cost, cash stays >= 0,
    and one more share is unaffordable (largest affordable quantity)."""
    rng = random.Random(20261116)
    for scale in (0.0, 1.0, 2.0):
        m = _model(scale)
        for _ in range(300):
            cash = round(rng.uniform(0.0, 1_000_000.0), 2)
            price = round(rng.uniform(1.0, 50_000.0), 2) * (1 + 0.001 * scale)   # slipped fill price
            q, cost = size_buy(cash, price, m, T)
            if q == 0:
                assert cost is None
                assert _ledger_refuses(cash, 1, price, m.cost("buy", 1, price, T).total_inr)
                continue
            lg = Ledger(cash) if cash > 0 else None
            assert lg is not None
            lg.buy(T, q, price, cost.total_inr)
            assert lg.cash >= 0 and lg.shares == q
            assert _ledger_refuses(cash, q + 1, price, m.cost("buy", q + 1, price, T).total_inr)
            with pytest.raises(LedgerInvariantError):
                Ledger(cash).buy(T, q + 1, price, m.cost("buy", q + 1, price, T).total_inr)
