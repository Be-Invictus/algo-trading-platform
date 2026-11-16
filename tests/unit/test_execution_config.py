"""M3 ExecutionConfig, paisa rounding (D44 M3-3) and next-open fill prices (§6.2.2/§6.2.3). No network."""
from __future__ import annotations

import dataclasses

import pytest

from atrp.backtest.costs import load_cost_schedule
from atrp.backtest.execution import (ExecutionConfig, ExecutionError, execution_config_from, fill_price,
                                     paisa_price)
from atrp.common.config import ConfigError, load_settings


def _cfg(**kw) -> ExecutionConfig:
    base = dict(fill="next_open", initial_capital=1_000_000.0, slippage_bps=10.0, cost_schedule_id="standardized",
                cost_scale=1.0, allow_fractional=False, allow_leverage=False)
    base.update(kw)
    return ExecutionConfig(**base)


def test_fields_match_planning_interface():
    names = [f.name for f in dataclasses.fields(ExecutionConfig)]
    assert names == ["fill", "initial_capital", "slippage_bps", "cost_schedule_id", "cost_scale",
                     "allow_fractional", "allow_leverage"]


def test_frozen():
    with pytest.raises(dataclasses.FrozenInstanceError):
        _cfg().cost_scale = 2.0  # type: ignore[misc]


def test_from_real_config_values():
    cfg = execution_config_from(load_settings(), load_cost_schedule(), 1.0)
    assert cfg.initial_capital == 1_000_000.0
    assert cfg.slippage_bps == 10.0
    assert cfg.cost_schedule_id == "standardized"
    assert cfg.fill == "next_open"
    assert cfg.allow_fractional is False and cfg.allow_leverage is False


def test_from_refuses_unfrozen_schedule():
    sched = dataclasses.replace(load_cost_schedule(), status="draft_pending_student_verification")
    with pytest.raises(ConfigError, match="not frozen"):
        execution_config_from(load_settings(), sched, 1.0)


@pytest.mark.parametrize("kw", [
    {"fill": "same_close"}, {"initial_capital": 0.0}, {"initial_capital": float("nan")}, {"initial_capital": True},
    {"slippage_bps": -1.0}, {"slippage_bps": float("inf")}, {"cost_schedule_id": "zerodha"},
    {"cost_scale": 1.5}, {"cost_scale": True}, {"allow_fractional": True}, {"allow_leverage": True},
    {"cost_schedule_id": "historical", "cost_scale": 2.0}, {"cost_schedule_id": "historical", "cost_scale": 0.0},
])
def test_invalid_rejected(kw):
    with pytest.raises(ConfigError):
        _cfg(**kw)


def test_historical_at_1x_allowed():
    assert _cfg(cost_schedule_id="historical").cost_scale == 1.0


@pytest.mark.parametrize("scale,expected", [(0.0, 0.0), (1.0, 0.001), (2.0, 0.002)])
def test_slippage_scales_with_cost_scale(scale, expected):
    assert _cfg(cost_scale=scale).slippage_fraction == pytest.approx(expected, abs=1e-15)


# ---------------------------------------------------------------- D44 M3-3 paisa rounding

@pytest.mark.parametrize("stored,rounded", [(1234.5, 1234.5), (100.0048, 100.0), (99.9952, 100.0),
                                            (2510.123, 2510.12), (0.01, 0.01)])
def test_paisa_rounding(stored, rounded):
    assert paisa_price(stored) == rounded


@pytest.mark.parametrize("stored", [0.0, -5.0, float("nan"), float("inf"), True])
def test_paisa_rejects_invalid(stored):
    with pytest.raises(ExecutionError):
        paisa_price(stored)


def test_paisa_residual_at_limit_raises():
    # Nearest-paisa rounding leaves a residual <= 0.005, so the D44 guard fires only on an exact half paisa
    # (computed exactly on the decimal repr): residual 0.005 -> error, never silently rounded.
    for stored in (100.125, 7.375, 2.675, 1234.565):
        with pytest.raises(ExecutionError, match="D44 M3-3"):
            paisa_price(stored)
    assert paisa_price(100.0051) == 100.01     # residual 0.0049 < limit


# ---------------------------------------------------------------- fill prices

def test_fill_price_buy_sell_1x():
    cfg = _cfg()
    assert fill_price("buy", 1000.0, cfg) == pytest.approx(1001.0, abs=1e-9)
    assert fill_price("sell", 1000.0, cfg) == pytest.approx(999.0, abs=1e-9)


def test_fill_price_uses_rounded_open():
    cfg = _cfg(cost_scale=2.0)
    assert fill_price("buy", 500.0049, cfg) == pytest.approx(500.0 * 1.002, abs=1e-9)


def test_fill_price_zero_scale_is_frictionless():
    cfg = _cfg(cost_scale=0.0)
    assert fill_price("buy", 432.1, cfg) == 432.1
    assert fill_price("sell", 432.1, cfg) == 432.1


def test_fill_price_bad_side():
    with pytest.raises(ExecutionError):
        fill_price("short", 100.0, _cfg())  # type: ignore[arg-type]
