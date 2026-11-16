"""M3 ledger invariants (PLANNING §6.2.1-§6.2.5, D14, D21, D51). No network; synthetic numbers only."""
from __future__ import annotations

import random
from datetime import date

import pytest

from atrp.backtest.ledger import (Ledger, LedgerInvariantError, PaymentDate, assumed_payment_date,
                                  PAYMENT_ASSUMPTION_DAYS)
from atrp.data.calendar import Reconciliation, TradingCalendar

D = date


def _weekday_calendar(start: date, end: date, recon=()) -> TradingCalendar:
    from datetime import timedelta
    days, d = [], start
    while d <= end:
        if d.weekday() < 5:
            days.append(d)
        d += timedelta(days=1)
    return TradingCalendar(days, recon, start=start, end=end)


# ---------------------------------------------------------------- state and basic invariants

def test_initial_state():
    lg = Ledger(1_000_000.0)
    assert (lg.cash, lg.shares, lg.dividend_receivable) == (1_000_000.0, 0, 0.0)
    assert lg.equity(123.45) == 1_000_000.0


@pytest.mark.parametrize("cap", [0.0, -1.0, float("nan"), True])
def test_initial_capital_invalid(cap):
    with pytest.raises(LedgerInvariantError):
        Ledger(cap)


def test_two_trade_hand_calculation_to_the_paisa():
    """§6.2.8 hand calculation; costs are illustrative inputs (the real CostModel is not implemented yet)."""
    lg = Ledger(1_000_000.0)
    lg.buy(D(2024, 1, 2), 399, 2_502.50, 1_010.12)        # outlay 998,497.50 + 1,010.12 = 999,507.62
    assert lg.cash == 492.38
    assert lg.shares == 399
    assert lg.equity(2_510.00) == pytest.approx(492.38 + 399 * 2_510.00, abs=1e-9)
    lg.sell(D(2024, 2, 1), 399, 2_597.40, 1_053.81)       # proceeds 1,036,362.60 - 1,053.81 = 1,035,308.79
    assert lg.cash == 1_035_801.17
    assert lg.shares == 0
    assert [e.kind for e in lg.events] == ["buy", "sell"]


def test_buy_exceeding_cash_raises_and_state_unchanged():
    lg = Ledger(10_000.0)
    with pytest.raises(LedgerInvariantError, match="exceeds cash"):
        lg.buy(D(2024, 1, 2), 10, 1_000.0, 0.01)
    assert (lg.cash, lg.shares) == (10_000.0, 0)


def test_buy_exactly_all_cash_allowed():
    lg = Ledger(10_000.0)
    lg.buy(D(2024, 1, 2), 9, 1_000.0, 1_000.0)
    assert lg.cash == 0.0 and lg.shares == 9


def test_buy_exact_equality_decimal_regression():
    """Regression (2026-11-16): affordability is exact (Decimal), so 3 x 0.10 + 0 == 0.30 is accepted."""
    lg = Ledger(0.30)
    lg.buy(D(2024, 1, 2), 3, 0.10, 0.0)
    assert lg.cash == 0.0 and lg.shares == 3
    with pytest.raises(LedgerInvariantError, match="exceeds cash"):
        Ledger(0.30).buy(D(2024, 1, 2), 4, 0.10, 0.0)
    with pytest.raises(LedgerInvariantError, match="exceeds cash"):
        Ledger(0.29).buy(D(2024, 1, 2), 3, 0.10, 0.0)


def test_buy_exact_equality_with_cost():
    lg = Ledger(1_001.19)
    lg.buy(D(2024, 1, 2), 1, 1_000.0, 1.19)
    assert lg.cash == 0.0
    with pytest.raises(LedgerInvariantError):
        Ledger(1_001.18).buy(D(2024, 1, 2), 1, 1_000.0, 1.19)


def test_sell_exact_arithmetic():
    lg = Ledger(0.30)
    lg.buy(D(2024, 1, 2), 3, 0.10, 0.0)
    lg.sell(D(2024, 1, 3), 3, 0.10, 0.30)          # proceeds 0.30 - cost 0.30 = exactly 0, not negative
    assert lg.cash == 0.0 and lg.shares == 0


@pytest.mark.parametrize("q", [0, -3, 2.5, 3.0, True, "4"])
def test_integer_positive_quantity_only(q):
    with pytest.raises(LedgerInvariantError, match="positive integer"):
        Ledger(1e6).buy(D(2024, 1, 2), q, 10.0, 0.0)


def test_numpy_integer_quantity_accepted_as_int():
    np = pytest.importorskip("numpy")
    lg = Ledger(1e6)
    lg.buy(D(2024, 1, 2), np.int64(5), 10.0, 0.0)
    assert type(lg.shares) is int and lg.shares == 5


def test_no_short_selling():
    lg = Ledger(1e6)
    lg.buy(D(2024, 1, 2), 5, 10.0, 0.0)
    with pytest.raises(LedgerInvariantError, match="no short selling"):
        lg.sell(D(2024, 1, 3), 6, 10.0, 0.0)
    with pytest.raises(LedgerInvariantError, match="no short selling"):
        Ledger(1e6).sell(D(2024, 1, 3), 1, 10.0, 0.0)


def test_sell_cost_making_cash_negative_raises():
    lg = Ledger(100.0)
    lg.buy(D(2024, 1, 2), 1, 100.0, 0.0)
    with pytest.raises(LedgerInvariantError, match="negative"):
        lg.sell(D(2024, 1, 3), 1, 1.0, 15.34)


@pytest.mark.parametrize("price,cost", [(0.0, 0.0), (-1.0, 0.0), (float("nan"), 0.0), (10.0, -0.01),
                                        (10.0, float("inf"))])
def test_invalid_price_or_cost(price, cost):
    with pytest.raises(LedgerInvariantError):
        Ledger(1e6).buy(D(2024, 1, 2), 1, price, cost)


def test_cash_rounded_to_paise_each_event():
    lg = Ledger(1_000.0)
    lg.buy(D(2024, 1, 2), 3, 33.3333333, 0.0)       # 1000 - 99.9999999 = 900.0000001
    assert lg.cash == 900.0


def test_randomized_invariants_cash_never_negative():
    """Property test (§6.2.8): random target series, max-affordable sizing at random costs."""
    rng = random.Random(20261111)
    for _ in range(200):
        lg = Ledger(1_000_000.0)
        price = 1_000.0
        for i in range(60):
            price = max(1.0, round(price * (1 + rng.uniform(-0.05, 0.05)), 2))
            rate = rng.uniform(0.0, 0.003)
            s = D(2024, 1, 1)
            if lg.shares == 0 and rng.random() < 0.5:
                q = int(lg.spendable_cash // (price * (1 + rate)))
                while q > 0 and q * price + q * price * rate > lg.spendable_cash:
                    q -= 1
                if q > 0:
                    lg.buy(s, q, price, q * price * rate)
            elif lg.shares > 0 and rng.random() < 0.3:
                lg.sell(s, lg.shares, price, min(lg.shares * price * rate, lg.shares * price))
            assert lg.cash >= 0 and type(lg.shares) is int and lg.shares >= 0
            lg.mark(s, price)


# ---------------------------------------------------------------- splits / bonus (§6.2.4)

def test_split_mid_position_leaves_equity_unchanged():
    lg = Ledger(1_000_000.0)
    lg.buy(D(2024, 1, 2), 401, 2_000.0, 0.0)
    pre = lg.equity(2_000.0)                       # value before ex-date at pre-split price
    lg.apply_split(D(2024, 3, 1), 2.0, 1_000.0)    # 1:2 split, post-split open = half
    assert lg.shares == 802
    assert lg.equity(1_000.0) == pytest.approx(pre, abs=1e-9)
    assert lg.events[-1].tags == ()


def test_bonus_with_fractional_entitlement_credited_as_cash():
    lg = Ledger(1_000_000.0)
    lg.buy(D(2024, 1, 2), 101, 3_000.0, 0.0)      # cash 697,000.00
    lg.apply_split(D(2024, 3, 1), 1.5, 2_000.0)   # 2:3 bonus -> 151.5 -> 151 shares + 0.5 x 2,000 cash
    assert lg.shares == 151
    assert lg.cash == 698_000.0
    assert "fractional_entitlement" in lg.events[-1].tags
    # equity unchanged apart from the fractional rounding (here exact: fraction valued at the same open)
    assert lg.equity(2_000.0) == pytest.approx(697_000.0 + 101 * 3_000.0, abs=1e-6)


def test_split_with_no_shares_is_noop():
    lg = Ledger(5_000.0)
    lg.apply_split(D(2024, 3, 1), 10.0, 50.0)
    assert (lg.cash, lg.shares) == (5_000.0, 0)


def test_split_float_ratio_exact():
    lg = Ledger(1e6)
    lg.buy(D(2024, 1, 2), 3, 10.0, 0.0)
    lg.apply_split(D(2024, 3, 1), 10 / 3, 3.0)    # 3 x 10/3 = exactly 10 (no float floor error)
    assert lg.shares == 10 and "fractional_entitlement" not in lg.events[-1].tags


@pytest.mark.parametrize("k", [0.0, -2.0, float("nan"), 1.2345678])
def test_split_invalid_ratio(k):
    lg = Ledger(1e6)
    with pytest.raises(Exception):
        lg.apply_split(D(2024, 3, 1), k, 10.0)


# ---------------------------------------------------------------- dividends (§6.2.4, D51)

def test_dividend_receivable_counts_in_equity_but_not_spendable():
    lg = Ledger(100_000.0)
    lg.buy(D(2024, 1, 2), 100, 1_000.0, 0.0)      # cash 0
    amt = lg.dividend_ex(D(2024, 2, 1), 12.5, D(2024, 3, 1), amount_status="unverified")
    assert amt == 1_250.0
    assert lg.dividend_receivable == 1_250.0
    assert lg.spendable_cash == 0.0 == lg.cash
    assert lg.equity(990.0) == pytest.approx(100 * 990.0 + 1_250.0)
    with pytest.raises(LedgerInvariantError, match="receivable is never spendable"):
        lg.buy(D(2024, 2, 5), 1, 990.0, 0.0)      # an order between ex and payment can't use the receivable


def test_dividend_settles_on_payment_date_and_survives_sale():
    lg = Ledger(100_000.0)
    lg.buy(D(2024, 1, 2), 100, 1_000.0, 0.0)
    lg.dividend_ex(D(2024, 2, 1), 12.5, D(2024, 3, 1), amount_status="unverified")
    lg.sell(D(2024, 2, 2), 100, 990.0, 0.0)       # sold after ex-date: entitlement stays
    assert lg.dividend_receivable == 1_250.0
    assert lg.settle_dividends(D(2024, 2, 29)) == 0.0
    assert lg.settle_dividends(D(2024, 3, 1)) == 1_250.0
    assert lg.dividend_receivable == 0.0
    assert lg.cash == 99_000.0 + 1_250.0
    assert lg.events[-1].kind == "dividend_paid"


def test_dividend_with_no_shares_books_nothing():
    lg = Ledger(1e5)
    assert lg.dividend_ex(D(2024, 2, 1), 5.0, D(2024, 3, 1), amount_status="unverified") == 0.0
    assert lg.pending_dividends == ()


def test_dividend_amount_status_required_and_never_upgraded():
    lg = Ledger(1e5)
    lg.buy(D(2024, 1, 2), 10, 100.0, 0.0)
    with pytest.raises(TypeError):
        lg.dividend_ex(D(2024, 2, 1), 5.0, D(2024, 3, 1))  # type: ignore[call-arg]
    with pytest.raises(LedgerInvariantError):
        lg.dividend_ex(D(2024, 2, 1), 5.0, D(2024, 3, 1), amount_status="verified")
    lg.dividend_ex(D(2024, 2, 1), 5.0, D(2024, 3, 1), amount_status="unverified")
    assert lg.pending_dividends[0].amount_status == "unverified"
    lg.settle_dividends(D(2024, 3, 1))
    assert lg.events[-1].details["amount_status"] == "unverified"
    assert "amount_unverified" in lg.events[-1].tags


def test_payment_before_ex_date_rejected():
    lg = Ledger(1e5)
    with pytest.raises(LedgerInvariantError):
        lg.dividend_ex(D(2024, 2, 1), 5.0, D(2024, 1, 31), amount_status="unverified")


def test_receivable_reconciliation_after_many_events():
    lg = Ledger(1e6)
    lg.buy(D(2024, 1, 2), 10, 100.0, 0.0)
    for m in range(1, 10):
        lg.dividend_ex(D(2024, m, 3), 0.1, D(2024, m + 1, 3), amount_status="unverified")
        lg.settle_dividends(D(2024, m, 28))
    assert lg.dividend_receivable == pytest.approx(1.0)  # last one still pending
    lg.mark(D(2024, 9, 30), 100.0)


# ---------------------------------------------------------------- payment-date assumption

def test_assumed_payment_date_on_session():
    cal = _weekday_calendar(D(2024, 1, 1), D(2024, 12, 31))
    pd_ = assumed_payment_date(D(2024, 2, 1), cal)  # +30 = Sat 2 Mar -> Mon 4 Mar
    assert PAYMENT_ASSUMPTION_DAYS == 30
    assert pd_.date == D(2024, 3, 4)
    assert pd_.tags == ("payment_date_assumed",)
    pd2 = assumed_payment_date(D(2024, 2, 5), cal)  # +30 = Thu 6 Mar (session)
    assert pd2.date == D(2024, 3, 6)


def test_assumed_payment_date_flags_unresolved_calendar_date():
    unresolved = Reconciliation(D(2024, 3, 2), "closed", "x", "unresolved", "")
    cal = _weekday_calendar(D(2024, 1, 1), D(2024, 12, 31), [unresolved])
    pd_ = assumed_payment_date(D(2024, 2, 1), cal)
    assert pd_.date == D(2024, 3, 4)               # XBOM kept: nothing assumed about the open date
    assert pd_.tags == ("payment_date_assumed", "calendar_date_unresolved")


def test_assumed_payment_tags_carried_into_ledger():
    cal = _weekday_calendar(D(2024, 1, 1), D(2024, 12, 31))
    lg = Ledger(1e5)
    lg.buy(D(2024, 1, 2), 10, 100.0, 0.0)
    lg.dividend_ex(D(2024, 2, 1), 2.0, assumed_payment_date(D(2024, 2, 1), cal), amount_status="unverified")
    p = lg.pending_dividends[0]
    assert p.payment_date == D(2024, 3, 4)
    assert "payment_date_assumed" in p.tags and "amount_unverified" in p.tags


def test_mark_stale_flag():
    lg = Ledger(1e5)
    assert lg.mark(D(2024, 1, 2), 100.0, stale=True) == 1e5
    assert lg.events[-1].tags == ("stale_mark",)
    assert isinstance(PaymentDate(D(2024, 1, 2), ()), PaymentDate)
