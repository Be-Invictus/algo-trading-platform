"""M3 cash-and-shares ledger for one stock-strategy (PLANNING §6.2, D14, D21, D44 M3-1, D51 restrictions).

State (§6.2.1): ``cash`` (Rs, rounded to paise on each event; the only spendable balance), ``shares`` (int >= 0) and
``dividend_receivable`` (Rs >= 0; dividends past their ex-date, not yet paid; part of equity, never spendable).

    Equity_t = Cash_t + Shares_t x UnadjustedClose_t + DividendReceivable_t

Invariants (§6.2.5) are checked after every event; a violation raises ``LedgerInvariantError`` and is never clamped.

The ledger does not price, size or cost trades: the caller passes the fill price (``execution.fill_price``) and the
exact cost total from the cost model. Sizing must read ``spendable_cash`` (= ``cash``), never the receivable.
Intended order of events within a session (the engine's job, documented here): corporate actions before the open
(splits, dividend ex-dates), dividend settlement for payments due that session, fills at the open, mark at the close.

D51 restrictions honoured here: a dividend amount carries an explicit ``amount_status``; the ledger never upgrades
``unverified`` to verified. ``assumed_payment_date`` tags any roll-forward that touches an unresolved D35 calendar date
instead of assuming it silently.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from fractions import Fraction
from numbers import Integral
from typing import Any, Literal

from atrp.data.calendar import TradingCalendar
from atrp.data.corporate_actions import ratio_fraction

AMOUNT_STATUSES = ("externally_verified", "unverified")   # D51: never represent an unverified amount as verified
PAYMENT_ASSUMPTION_DAYS = 30                               # §6.2.4 modelling assumption (not a legal rule)
PAYMENT_ASSUMPTION_LABEL = "modelling assumption: payment assumed 30 days after ex-date"


class LedgerInvariantError(ValueError):
    """A ledger event would violate an approved invariant (§6.2.5). Never clamped."""


def _paise(x: float) -> float:
    return round(x, 2) + 0.0          # + 0.0 turns -0.0 into 0.0


def _exact(x: float | int) -> Decimal:
    """Exact decimal of a number's shortest round-trip repr (0.1 -> Decimal('0.1'), not 0.1000000000000000055...).

    Ledger amounts are paisa-valued and prices are short decimals, so the shortest repr is the intended value; the
    binary expansion of the float would reintroduce the representation error this conversion avoids.
    """
    return Decimal(x) if isinstance(x, int) and not isinstance(x, bool) else Decimal(repr(float(x)))


def _buy_outlay(quantity: int, fill_price: float, cost: float) -> Decimal:
    """Exact cost-inclusive expenditure ``quantity x fill_price + cost`` (cost = D53-rounded total)."""
    return Decimal(int(quantity)) * _exact(fill_price) + _exact(cost)


def _is_affordable(cash: float, quantity: int, fill_price: float, cost: float) -> bool:
    """Exact affordability rule shared by ``Ledger.buy`` and sizing (D54): outlay <= cash, no epsilon."""
    return _buy_outlay(quantity, fill_price, cost) <= _exact(cash)


def _finite(v: Any, name: str, *, positive: bool = False) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise LedgerInvariantError(f"{name} must be a finite number, got {v!r}")
    if v < 0 or (positive and v == 0):
        raise LedgerInvariantError(f"{name} must be {'>' if positive else '>='} 0, got {v!r}")
    return float(v)


def _quantity(q: Any) -> int:
    if isinstance(q, bool) or not isinstance(q, Integral) or int(q) <= 0:
        raise LedgerInvariantError(f"quantity must be a positive integer (no fractional shares), got {q!r}")
    return int(q)


@dataclass(frozen=True)
class PaymentDate:
    """Dividend payment date with its provenance tags."""
    date: date
    tags: tuple[str, ...]     # 'payment_date_assumed'; 'calendar_date_unresolved' if an open D35 date was touched


def assumed_payment_date(ex_date: date, calendar: TradingCalendar) -> PaymentDate:
    """§6.2.4 fallback: ex-date + 30 calendar days, rolled forward to the next session.

    A **modelling assumption**, not the Companies Act rule (whose 30 days run from the declaration date). Tagged
    ``payment_date_assumed``; additionally tagged ``calendar_date_unresolved`` if any D35 ``unresolved`` date lies in
    [ex-date + 30, result] (D51: unresolved calendar dates are never assumed silently).
    """
    target = ex_date + timedelta(days=PAYMENT_ASSUMPTION_DAYS)
    pay = target if calendar.is_session(target) else calendar.next_session(target)
    tags = ["payment_date_assumed"]
    if any(target <= d <= pay for d in calendar.open_items):
        tags.append("calendar_date_unresolved")
    return PaymentDate(pay, tuple(tags))


@dataclass(frozen=True)
class PendingDividend:
    ex_date: date
    payment_date: date
    amount: float
    shares: int
    dps: float
    amount_status: str
    tags: tuple[str, ...]


@dataclass(frozen=True)
class LedgerEvent:
    session: date
    kind: Literal["buy", "sell", "split", "dividend_ex", "dividend_paid", "mark"]
    details: dict
    tags: tuple[str, ...] = ()


@dataclass
class Ledger:
    """One stock-strategy ledger (§6.2). Start: all cash, no shares, no receivable."""
    initial_cash: float
    _cash: float = field(init=False)
    _shares: int = field(init=False, default=0)
    _pending: list[PendingDividend] = field(init=False, default_factory=list)
    _booked: float = field(init=False, default=0.0)     # independent running totals for the receivable check
    _paid: float = field(init=False, default=0.0)
    events: list[LedgerEvent] = field(init=False, default_factory=list)

    def __post_init__(self) -> None:
        self._cash = _paise(_finite(self.initial_cash, "initial_cash", positive=True))
        self._check()

    # ------------------------------------------------------------------ state
    @property
    def cash(self) -> float:
        return self._cash

    @property
    def spendable_cash(self) -> float:
        """The only balance order sizing may use (§6.2.1/§6.2.4): cash, never the dividend receivable."""
        return self._cash

    @property
    def shares(self) -> int:
        return self._shares

    @property
    def dividend_receivable(self) -> float:
        return math.fsum(d.amount for d in self._pending)

    @property
    def pending_dividends(self) -> tuple[PendingDividend, ...]:
        return tuple(self._pending)

    def equity(self, unadj_close: float) -> float:
        """Equity = cash + shares x unadjusted close + dividend receivable (§6.2.1)."""
        close = _finite(unadj_close, "unadj_close", positive=True)
        return self._cash + self._shares * close + self.dividend_receivable

    # ------------------------------------------------------------------ events
    def buy(self, session: date, quantity: int, fill_price: float, cost: float) -> None:
        """Buy at ``fill_price`` (already slipped) paying ``cost``; raises if cash would go below 0 (no leverage)."""
        q = _quantity(quantity)
        p = _finite(fill_price, "fill_price", positive=True)
        c = _finite(cost, "cost")
        if not _is_affordable(self._cash, q, p, c):
            raise LedgerInvariantError(f"{session}: buy of {q} @ {p} + cost {c} = {_buy_outlay(q, p, c)} exceeds cash "
                                       f"{self._cash} (no leverage; receivable is never spendable)")
        self._cash = _paise(float(_exact(self._cash) - _buy_outlay(q, p, c)))
        self._shares += q
        self._log(session, "buy", {"quantity": q, "fill_price": p, "cost": c, "cash_after": self._cash})

    def sell(self, session: date, quantity: int, fill_price: float, cost: float) -> None:
        """Sell ``quantity`` (<= shares held; no short selling) at ``fill_price`` net of ``cost``."""
        q = _quantity(quantity)
        if q > self._shares:
            raise LedgerInvariantError(f"{session}: sell of {q} exceeds {self._shares} shares held (no short selling)")
        p = _finite(fill_price, "fill_price", positive=True)
        c = _finite(cost, "cost")
        new_cash = _exact(self._cash) + Decimal(q) * _exact(p) - _exact(c)
        if new_cash < 0:
            raise LedgerInvariantError(f"{session}: sell proceeds {q * p} minus cost {c} would make cash negative")
        self._cash = _paise(float(new_cash))
        self._shares -= q
        self._log(session, "sell", {"quantity": q, "fill_price": p, "cost": c, "cash_after": self._cash})

    def apply_split(self, ex_date: date, ratio: float, unadj_open: float) -> None:
        """Split/bonus before the open on ``ex_date`` (§6.2.4): shares = floor(shares x k); the fractional
        entitlement is credited as cash at ``fraction x unadj_open`` (tagged ``fractional_entitlement``)."""
        k: Fraction = ratio_fraction(_finite(ratio, "ratio", positive=True))
        price = _finite(unadj_open, "unadj_open", positive=True)
        before = self._shares
        exact = before * k
        new_shares = math.floor(exact)
        fraction = exact - new_shares
        credit = _paise(float(fraction) * price)
        self._shares = int(new_shares)
        self._cash = _paise(self._cash + credit)
        tags = ("fractional_entitlement",) if fraction else ()
        self._log(ex_date, "split", {"ratio": str(k), "shares_before": before, "shares_after": self._shares,
                                     "fraction": str(fraction), "cash_credit": credit, "unadj_open": price}, tags)

    def dividend_ex(self, ex_date: date, dps: float, payment: PaymentDate | date, *,
                    amount_status: str) -> float:
        """Ex-date: receivable += shares (held at the previous close) x DPS (unadjusted, gross; §6.2.4).

        ``payment`` is a real payment date (``date``) or an ``assumed_payment_date`` result (tags carried over).
        ``amount_status`` must be stated explicitly (D51). Returns the amount booked (0.0 if no shares held).
        """
        if amount_status not in AMOUNT_STATUSES:
            raise LedgerInvariantError(f"amount_status must be one of {AMOUNT_STATUSES}, got {amount_status!r}")
        d = _finite(dps, "dps")
        pay_date, tags = (payment.date, payment.tags) if isinstance(payment, PaymentDate) else (payment, ())
        if not isinstance(pay_date, date) or pay_date < ex_date:
            raise LedgerInvariantError(f"payment date {pay_date!r} must be a date on or after ex-date {ex_date}")
        amount = self._shares * d
        tags = tuple(tags) + (f"amount_{amount_status}",)
        if amount > 0:
            self._pending.append(PendingDividend(ex_date, pay_date, amount, self._shares, d, amount_status, tags))
            self._booked += amount
        self._log(ex_date, "dividend_ex", {"dps": d, "shares": self._shares, "amount": amount,
                                           "payment_date": pay_date, "amount_status": amount_status}, tags)
        return amount

    def settle_dividends(self, session: date) -> float:
        """Move every receivable whose payment date is on or before ``session`` to cash; returns the amount moved."""
        due = [p for p in self._pending if p.payment_date <= session]
        if not due:
            return 0.0
        self._pending = [p for p in self._pending if p.payment_date > session]
        moved = math.fsum(p.amount for p in due)
        self._paid += moved
        self._cash = _paise(self._cash + moved)
        for p in due:
            self._log(session, "dividend_paid", {"ex_date": p.ex_date, "amount": p.amount,
                                                 "amount_status": p.amount_status}, p.tags)
        return moved

    def mark(self, session: date, unadj_close: float, *, stale: bool = False) -> float:
        """Close-of-session valuation (equity identity, §6.2.1); invariants are re-checked. ``stale`` flags a
        last-valid-close mark (D44 M3-4 ``stale_mark``)."""
        eq = self.equity(unadj_close)
        self._log(session, "mark", {"unadj_close": float(unadj_close), "equity": eq},
                  ("stale_mark",) if stale else ())
        return eq

    # ------------------------------------------------------------------ internals
    def _log(self, session: date, kind: str, details: dict, tags: tuple[str, ...] = ()) -> None:
        self._check()
        self.events.append(LedgerEvent(session, kind, details, tags))  # type: ignore[arg-type]

    def _check(self) -> None:
        if not math.isfinite(self._cash) or self._cash < 0:
            raise LedgerInvariantError(f"cash invariant violated: {self._cash!r}")
        if type(self._shares) is not int or self._shares < 0:
            raise LedgerInvariantError(f"shares invariant violated: {self._shares!r}")
        if any(p.amount < 0 or not math.isfinite(p.amount) for p in self._pending):
            raise LedgerInvariantError("dividend receivable invariant violated")
        if abs(self.dividend_receivable - (self._booked - self._paid)) > 1e-6:
            raise LedgerInvariantError("dividend receivable does not equal booked minus paid")
