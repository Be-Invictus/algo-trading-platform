"""M3 execution configuration and execution-price rules (PLANNING §3 M3, §6.1, §6.2.2-6.2.3, D13, D14, D44 M3-3).

Implemented here (S4, 2026-11-16):
- ``ExecutionConfig`` — the approved frozen dataclass (fields exactly as PLANNING §3 M3); one instance is shared by
  every strategy in a comparison. Values come from ``config/`` only (``execution_config_from``), never constants.
- ``paisa_price`` — D44 M3-3 option B: the reference execution open/close is rounded to the nearest paisa at the point
  of use; stored files are unchanged; an error is raised if ``abs(stored - rounded) >= 0.005``.
- ``fill_price`` — next-open fill with slippage: buy ``open x (1 + s)``, sell ``open x (1 - s)``, where
  ``s = slippage_bps / 10_000 x cost_scale`` (§6.1: the scale multiplies slippage too, so 0x is frictionless).

Not implemented here: ``CostModel`` (blocked — cost rounding rule not decided; D44 M3-3 assigns it to the Schedule A
freeze, which did not define one), cost-aware sizing and the engine.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from atrp.backtest.costs import CostSchedule
from atrp.common.config import ConfigError, Settings

FILL_MODES = ("next_open",)
COST_SCHEDULE_IDS = ("standardized", "historical")
COST_SCALES = (0.0, 1.0, 2.0)            # §6.1 sensitivity: Schedule A at 0x / 1x / 2x
PAISA_TOLERANCE = Decimal("0.005")       # D44 M3-3: error if abs(stored - rounded) >= Rs 0.005
_PAISA = Decimal("0.01")


class ExecutionError(ValueError):
    """An execution price or fill request that violates an approved rule."""


@dataclass(frozen=True)
class ExecutionConfig:
    """PLANNING §3 M3 (D13, D14). Validated on construction; violations raise ``ConfigError``."""
    fill: Literal["next_open"]
    initial_capital: float              # 1_000_000.0 INR (config/settings.yaml portfolio.initial_capital_inr)
    slippage_bps: float                 # per side, from config/costs/standardized.yaml slippage.bps_per_side
    cost_schedule_id: Literal["standardized", "historical"]
    cost_scale: float                   # 0.0 | 1.0 | 2.0
    allow_fractional: Literal[False]    # enforced
    allow_leverage: Literal[False]      # enforced

    def __post_init__(self) -> None:
        if self.fill not in FILL_MODES:
            raise ConfigError(f"fill must be one of {FILL_MODES}, got {self.fill!r}")
        cap = self.initial_capital
        if isinstance(cap, bool) or not isinstance(cap, (int, float)) or not math.isfinite(cap) or cap <= 0:
            raise ConfigError(f"initial_capital must be a finite number > 0, got {cap!r}")
        bps = self.slippage_bps
        if isinstance(bps, bool) or not isinstance(bps, (int, float)) or not math.isfinite(bps) or bps < 0:
            raise ConfigError(f"slippage_bps must be a finite number >= 0, got {bps!r}")
        if self.cost_schedule_id not in COST_SCHEDULE_IDS:
            raise ConfigError(f"cost_schedule_id must be one of {COST_SCHEDULE_IDS}, got {self.cost_schedule_id!r}")
        if isinstance(self.cost_scale, bool) or self.cost_scale not in COST_SCALES:
            raise ConfigError(f"cost_scale must be one of {COST_SCALES}, got {self.cost_scale!r}")
        if self.cost_schedule_id == "historical" and self.cost_scale != 1.0:
            raise ConfigError("Schedule B (historical) runs at 1x only (PLANNING §6.1)")
        if self.allow_fractional is not False:
            raise ConfigError("allow_fractional must be False (D14: integer shares only)")
        if self.allow_leverage is not False:
            raise ConfigError("allow_leverage must be False (D14: no leverage)")

    @property
    def slippage_fraction(self) -> float:
        """Effective slippage per side after scaling: ``slippage_bps / 10_000 x cost_scale``."""
        return self.slippage_bps / 10_000.0 * self.cost_scale


def execution_config_from(settings: Settings, schedule: CostSchedule, cost_scale: float) -> ExecutionConfig:
    """Build the run's ``ExecutionConfig`` from validated config objects only (no constants in code).

    Refuses a cost schedule that is not frozen: results are produced only under frozen methodology.
    """
    if schedule.status != "frozen":
        raise ConfigError(f"cost schedule {schedule.schedule_id!r} is not frozen (status {schedule.status!r})")
    pf = settings.portfolio
    return ExecutionConfig(
        fill="next_open",
        initial_capital=pf.initial_capital_inr,
        slippage_bps=schedule.slippage_bps_per_side,
        cost_schedule_id=schedule.schedule_id,  # type: ignore[arg-type]
        cost_scale=float(cost_scale) if not isinstance(cost_scale, bool) else cost_scale,
        allow_fractional=pf.allow_fractional,   # type: ignore[arg-type]
        allow_leverage=pf.allow_leverage,       # type: ignore[arg-type]
    )


def paisa_price(stored: float) -> float:
    """D44 M3-3 (option B): nearest-paisa reference price used at the point of use.

    Raises ``ExecutionError`` for a non-finite or non-positive price, or if the stored price is ``>= Rs 0.005`` away
    from the rounded value (absolute residual, so negative residuals are caught too). Stored data are not modified.
    """
    if isinstance(stored, bool) or not isinstance(stored, (int, float)) or not math.isfinite(stored) or stored <= 0:
        raise ExecutionError(f"execution price must be a finite number > 0, got {stored!r}")
    # Exact decimal arithmetic on the float's shortest repr: in binary floats an exact half paisa (e.g. 100.125)
    # gives a residual of 0.00499999..., so the guard would silently round ties. Here a tie gives exactly 0.005 and
    # raises; no tie-breaking rule is needed (or assumed) because ties never pass.
    exact = Decimal(repr(float(stored)))
    rounded = exact.quantize(_PAISA)
    residual = abs(exact - rounded)
    if residual >= PAISA_TOLERANCE:
        raise ExecutionError(f"stored price {stored!r} is {residual} from its paisa rounding {rounded} "
                             f"(D44 M3-3 limit < {PAISA_TOLERANCE})")
    return float(rounded)


def fill_price(side: Literal["buy", "sell"], stored_open: float, config: ExecutionConfig) -> float:
    """Next-open fill price (§6.2.2/§6.2.3) on the paisa-rounded open (D44 M3-3); slippage scaled by cost_scale.

    The result itself is not rounded (no rule approved for it); costs are applied to it by the cost model.
    """
    p = paisa_price(stored_open)
    s = config.slippage_fraction
    if side == "buy":
        return p * (1.0 + s)
    if side == "sell":
        return p * (1.0 - s)
    raise ExecutionError(f"side must be 'buy' or 'sell', got {side!r}")
