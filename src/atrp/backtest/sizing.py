"""M3 cost-aware order sizing (PLANNING §6.2.2 with D54; costs per D53).

``max_affordable_quantity`` uses cash only (never the dividend receivable). Initial candidate
q = floor(cash / fill_price) (D54), computed exactly in ``Decimal``; then q is reduced by one share while
``q x p + cost.total_inr > cash``. The affordability test is the ledger's own exact rule
(``atrp.backtest.ledger._is_affordable``, private; Decimal arithmetic, no epsilon), so sizing and ``Ledger.buy`` always agree.
"""
from __future__ import annotations

import math
from datetime import date
from decimal import ROUND_FLOOR

from atrp.backtest.costs import CostBreakdown, CostModel
from atrp.backtest.ledger import _exact, _is_affordable


class SizingError(ValueError):
    """Invalid sizing input."""


def _check(cash: float, fill_price: float) -> None:
    for name, v, positive in (("cash", cash, False), ("fill_price", fill_price, True)):
        bad = isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
        if bad or v < 0 or (positive and v == 0):
            raise SizingError(f"{name} must be a finite number {'> 0' if positive else '>= 0'}, got {v!r}")


def size_buy(cash: float, fill_price: float, cost_model: CostModel,
             trade_date: date) -> tuple[int, CostBreakdown | None]:
    """Largest affordable integer quantity and its cost breakdown; ``(0, None)`` means ``unaffordable``.

    The returned breakdown's ``total_inr`` is the exact cost the ledger must debit for this fill.
    """
    _check(cash, fill_price)
    ratio = _exact(cash) / _exact(fill_price)
    q = int(ratio.to_integral_value(rounding=ROUND_FLOOR))          # D54 initial candidate
    while q > 0:
        cost = cost_model.cost("buy", q, fill_price, trade_date)
        if _is_affordable(cash, q, fill_price, cost.total_inr):       # the same exact rule as Ledger.buy
            return q, cost
        q -= 1
    return 0, None


def max_affordable_quantity(cash: float, fill_price: float, cost_model: CostModel, trade_date: date) -> int:
    """PLANNING §3 M3 interface: largest integer q with q x p + rounded total cost (D53) <= cash; 0 if none."""
    return size_buy(cash, fill_price, cost_model, trade_date)[0]
