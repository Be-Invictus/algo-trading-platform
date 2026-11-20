"""Presentation helpers (no numerical change)."""
from __future__ import annotations


def inr(value: float, decimals: int = 2) -> str:
    """₹ with Indian digit grouping, e.g. 1000000 -> '₹10,00,000.00'; 1234.5 -> '₹1,234.50'."""
    neg = value < 0
    whole, _, frac = f"{abs(value):.{decimals}f}".partition(".")
    head, tail = whole[:-3], whole[-3:]
    groups: list[str] = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    body = ",".join(groups + [tail])
    return f"{'-' if neg else ''}₹{body}" + (f".{frac}" if decimals else "")
