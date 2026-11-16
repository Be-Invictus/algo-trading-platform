"""M3 backtest engine: one engine for every strategy and the benchmark (PLANNING §3 M3, §6.2, D14, D21, D43, D44, D51).

Timing (strategy contract): the strategy's target in {0, 1} for session t is decided with data up to close t; the engine
executes it at the open of the next calendar session t+1 (never at close t). Strategies never shift data.

Per session t, in this order (§6.2.4; ledger module docstring):
1. corporate actions before the open: split/bonus (shares = floor(shares x k), fraction credited at the unadjusted
   open), dividend ex-date (receivable += shares held at the previous close x DPS), dividend payments due (cash);
2. the pending order fills at the paisa-rounded execution open (D44 M3-3) with slippage; buys are sized from cash only
   (D54) with D53 costs; if the open is missing the order is deferred (D44 M3-4 (1)): kept, never cancelled, never
   filled at an invented price, executed exactly once at the first subsequent valid open;
3. mark at the paisa-rounded execution close; if the close is missing: cash + shares x last valid close, flagged
   ``stale_mark`` (D44 M3-4 (2)), never used as a fill price;
4. the executed target at close t becomes an order for t+1 if it differs from the current intended position. A
   conflicting target while a deferred order is outstanding raises (D44 M3-4 (1)).

Inputs (D44 M3-5, D43 decision 4): the session axis is ``positions.index``, which must be exactly the D35 calendar
sessions between its first and last date. Price rows on other dates are excluded from the engine's view (counted, not
deleted). Only ``exec_open``, ``exec_close`` and ``verified`` are read; ``stock_return`` and ``signal_*`` never are
(D44 M3-1). An unverified row inside the run raises (D43 decision 5).

D43 exclusion windows (decision 2): for ex-date E the executed target at close E-2 is forced to 0 (the sale fills at
open E-1); the strategy's own target at close E-1 is used unchanged (may fill at open E). The strategy's own series is
never modified (T11). No position may be held from close E-1 to open E (T12; checked, raises). Window dates come from
the D43 window table and are checked against the calendar, never re-derived or moved.

Portfolio returns come only from ledger equity (D44 M3-1): daily return = equity_t / equity_{t-1} - 1.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Literal

import numpy as np
import pandas as pd

from atrp.backtest.costs import CostBreakdown, CostModel
from atrp.backtest.execution import ExecutionConfig, fill_price, paisa_price
from atrp.backtest.ledger import Ledger, assumed_payment_date
from atrp.backtest.sizing import size_buy
from atrp.data.calendar import TradingCalendar

_PRICE_COLUMNS = ("exec_open", "exec_close", "verified")


class EngineError(ValueError):
    """Input or state that violates an approved engine rule. Never repaired silently."""


class RunMismatchError(EngineError):
    """Two runs with different identifiers were offered for comparison."""


# ---------------------------------------------------------------- inputs

@dataclass(frozen=True)
class SplitAction:
    ex_date: date
    ratio: float                     # k = new shares per old share


@dataclass(frozen=True)
class DividendAction:
    ex_date: date
    dps_unadj: float                 # Rs per share on the unadjusted (execution) share basis, gross
    amount_status: Literal["externally_verified", "unverified"]
    payment_date: date | None = None  # None -> §6.2.4 modelling assumption (ex-date + 30 days, next session)


@dataclass(frozen=True)
class WindowAction:
    """One D43 window row (decision 2) as consumed by the engine, exactly as recorded in the window table.

    Distinct from ``atrp.data.price_levels.ExclusionWindow`` (the M1/D43 build type, which also carries the date of
    the excluded stock-level return and optional E-1/E-2 dates); the engine never consumes stock-level return data.
    """
    ex_date: date
    exit_fill: date                  # E-1: the forced sale fills at this open
    forced_decision: date            # E-2: executed target forced to 0 at this close
    event_type: str


@dataclass(frozen=True)
class CorporateActions:
    splits: tuple[SplitAction, ...] = ()
    dividends: tuple[DividendAction, ...] = ()
    windows: tuple[WindowAction, ...] = ()
    windows_sha256: str | None = None   # D43 decision 8: recorded in the run; comparisons refuse mismatches


@dataclass(frozen=True)
class RunIdentifiers:
    """PLANNING §2 principle 2: a run is identified by (cost_schedule_id, cost_scale, regime_variant)."""
    cost_schedule_id: str
    cost_scale: float
    regime_variant: str


@dataclass
class BacktestResult:
    identifiers: RunIdentifiers
    execution_config: ExecutionConfig
    equity: pd.Series
    daily_returns: pd.Series
    trades: pd.DataFrame
    cash_series: pd.Series
    share_series: pd.Series
    receivable_series: pd.Series
    own_target: pd.Series            # the strategy's series, unchanged (T11)
    executed_target: pd.Series       # after D43 forced exits
    cost_breakdown: list[CostBreakdown]
    slippage_cost: float
    provenance_summary: dict = field(default_factory=dict)


# ---------------------------------------------------------------- engine

class BacktestEngine:
    """One engine, one ``ExecutionConfig`` and one ``CostModel`` per run (PLANNING §2 principle 2)."""

    def __init__(self, config: ExecutionConfig, cost_model: CostModel, calendar: TradingCalendar, *,
                 regime_variant: str):
        if cost_model.cost_scale != config.cost_scale:
            raise EngineError(f"cost model scale {cost_model.cost_scale} != ExecutionConfig scale {config.cost_scale}")
        if cost_model.schedule.schedule_id != config.cost_schedule_id:
            raise EngineError("cost model schedule differs from ExecutionConfig cost_schedule_id")
        if not isinstance(regime_variant, str) or not regime_variant.strip():
            raise EngineError("regime_variant must be a non-empty string")
        self.config, self.cost_model, self.calendar = config, cost_model, calendar
        self.identifiers = RunIdentifiers(config.cost_schedule_id, config.cost_scale, regime_variant)

    # ------------------------------------------------------------ validation
    def _sessions(self, positions: pd.Series) -> list[date]:
        if not isinstance(positions, pd.Series) or positions.empty:
            raise EngineError("positions must be a non-empty pandas Series")
        idx = list(positions.index)
        if any(type(d) is not date for d in idx):
            raise EngineError("positions index must hold datetime.date session dates")
        expected = self.calendar.sessions(idx[0], idx[-1])
        if idx != expected:
            extra = sorted(set(idx) - set(expected))[:5]
            missing = sorted(set(expected) - set(idx))[:5]
            raise EngineError(f"positions index must be exactly the D35 calendar sessions {idx[0]}..{idx[-1]} "
                              f"(non-sessions/duplicates/order: {extra}; missing: {missing}) (D44 M3-5)")
        vals = positions.to_numpy()
        if positions.isna().any() or not np.isin(vals, (0, 1)).all():
            raise EngineError("positions must be 0 or 1 on every session (no NaN, long/flat only)")
        return idx

    def _view(self, prices: pd.DataFrame, sessions: list[date]) -> tuple[pd.DataFrame, int]:
        missing_cols = [c for c in _PRICE_COLUMNS if c not in prices.columns]
        if missing_cols:
            raise EngineError(f"prices lack columns {missing_cols}")
        if prices.index.has_duplicates:
            raise EngineError("prices index has duplicate dates")
        lo, hi = sessions[0], sessions[-1]
        in_range = [d for d in prices.index if lo <= d <= hi]
        session_set = set(sessions)
        non_session = sum(1 for d in in_range if d not in session_set)       # excluded from view, not deleted
        view = prices.loc[:, list(_PRICE_COLUMNS)].reindex(pd.Index(sessions, dtype=object))
        present = view["verified"].notna()
        if (present & (view["verified"] != True)).any():                     # noqa: E712 (object column)
            bad = list(view.index[present & (view["verified"] != True)][:5])  # noqa: E712
            raise EngineError(f"unverified execution rows inside the run (never used, D43): {bad}")
        return view, non_session

    def _windows(self, ca: CorporateActions, sessions: list[date]) -> list[WindowAction]:
        lo, hi = sessions[0], sessions[-1]
        used = []
        for w in ca.windows:
            if not (w.forced_decision < w.exit_fill < w.ex_date):
                raise EngineError(f"window {w}: dates must satisfy E-2 < E-1 < E")
            touches = lo <= w.ex_date and w.forced_decision <= hi
            if not touches:
                continue
            # D43 dates are taken as recorded; they must be consecutive calendar sessions (never re-derived here)
            if self.calendar.next_session(w.forced_decision) != w.exit_fill or \
                    self.calendar.next_session(w.exit_fill) != w.ex_date:
                raise EngineError(f"window {w}: E-2, E-1, E are not consecutive D35 sessions")
            used.append(w)
        return used

    # ------------------------------------------------------------ run
    def run(self, prices_unadj: pd.DataFrame, corporate_actions: CorporateActions,
            positions: pd.Series) -> BacktestResult:
        cfg, cal = self.config, self.calendar
        sessions = self._sessions(positions)
        view, non_session = self._view(prices_unadj, sessions)
        windows = self._windows(corporate_actions, sessions)
        own = positions.astype("int64")
        executed = own.copy()
        session_set = set(sessions)
        for w in windows:
            if w.forced_decision in session_set:
                executed.loc[w.forced_decision] = 0
        window_ex = {w.ex_date: w for w in windows}
        forced_exit_days = {w.exit_fill for w in windows}

        splits: dict[date, float] = {}
        for s in corporate_actions.splits:
            if s.ex_date in splits:
                raise EngineError(f"two splits on {s.ex_date}")
            splits[s.ex_date] = s.ratio
        dividends: dict[date, DividendAction] = {}
        for d in corporate_actions.dividends:
            if d.ex_date in dividends:
                raise EngineError(f"two dividends on {d.ex_date}")
            dividends[d.ex_date] = d
        for d in list(splits) + list(dividends):
            if sessions[0] <= d <= sessions[-1] and d not in session_set:
                raise EngineError(f"corporate action on {d}, which is not a D35 session in the run")

        ledger = Ledger(cfg.initial_capital)
        opens, closes = view["exec_open"].to_numpy(), view["exec_close"].to_numpy()
        pos = 0                                   # intended position after the last order
        pending: dict | None = None               # at most one outstanding order (D44 M3-4 (1))
        last_close: float | None = None
        eq, cash_s, sh_s, rec_s, stale_flags = [], [], [], [], []
        trades, breakdowns = [], []
        slippage = 0.0
        counts = {"deferred_fills": 0, "stale_marks": 0, "unaffordable": 0, "special_session_fills": 0,
                  "forced_exits": 0, "fractional_entitlements": 0, "payment_date_assumed": 0,
                  "calendar_date_unresolved_tags": 0, "dividends_unverified": 0, "dividends_externally_verified": 0}

        for i, t in enumerate(sessions):
            o = opens[i]
            o_ok = bool(np.isfinite(o)) if o is not None else False
            # T12: nothing may be held from close E-1 into open E of a D43 window
            if t in window_ex and ledger.shares > 0:
                raise EngineError(f"{t}: position held from close E-1 to open E of a D43 window (T12)")
            # 1. corporate actions before the open
            if t in splits and ledger.shares > 0:
                if not o_ok:
                    raise EngineError(f"{t}: split/bonus ex-date without an execution open (fraction can't be valued)")
                ledger.apply_split(t, splits[t], paisa_price(float(o)))
                last_close = None                 # a pre-split close can never value post-split shares
                if "fractional_entitlement" in ledger.events[-1].tags:
                    counts["fractional_entitlements"] += 1
            if t in dividends and ledger.shares > 0:
                dv = dividends[t]
                pay = dv.payment_date if dv.payment_date is not None else assumed_payment_date(t, cal)
                ledger.dividend_ex(t, dv.dps_unadj, pay, amount_status=dv.amount_status)
                tags = ledger.events[-1].tags
                counts["payment_date_assumed"] += "payment_date_assumed" in tags
                counts["calendar_date_unresolved_tags"] += "calendar_date_unresolved" in tags
                counts[f"dividends_{dv.amount_status}"] += 1
            ledger.settle_dividends(t)
            # 2. the pending order at this open
            if pending is not None:
                if not o_ok:
                    if not pending["deferred"]:
                        counts["deferred_fills"] += 1
                    pending["deferred"] = True
                else:
                    slippage += self._fill(t, float(o), pending, ledger, trades, breakdowns, counts)
                    pending = None
            # 3. mark
            c = closes[i]
            if c is not None and np.isfinite(c):
                last_close = paisa_price(float(c))
                e = ledger.mark(t, last_close)
                stale_flags.append(False)
            else:
                counts["stale_marks"] += 1
                stale_flags.append(True)
                if last_close is not None:
                    e = ledger.mark(t, last_close, stale=True)
                elif ledger.shares == 0:
                    e = ledger.cash + ledger.dividend_receivable
                else:
                    raise EngineError(f"{t}: shares held but no valid close yet to mark them")
            eq.append(e); cash_s.append(ledger.cash); sh_s.append(ledger.shares)
            rec_s.append(ledger.dividend_receivable)
            # 4. decision at close t -> order for t+1
            target = int(executed.iloc[i])
            if target != pos:
                if pending is not None and pending["forced"]:
                    raise EngineError(f"{t}: forced D43 exit decided at {pending['decision']} could not fill at open "
                                      f"E-1 (no execution open); the position would be held into the ex-date (T12)")
                if pending is not None:
                    raise EngineError(f"{t}: new target {target} while a deferred {pending['side']} order from "
                                      f"{pending['decision']} is outstanding (D44 M3-4)")
                nxt = sessions[i + 1] if i + 1 < len(sessions) else None
                forced = target == 0 and nxt in forced_exit_days and int(own.iloc[i]) == 1
                pending = {"side": "buy" if target == 1 else "sell", "decision": t, "deferred": False,
                           "forced": forced}
                pos = target
        # an exit order whose fill would fall after the run, or a still-deferred order, is reported, never dropped
        idx = pd.Index(sessions, dtype=object, name="session_date")
        equity = pd.Series(eq, index=idx, name="equity", dtype="float64")
        trades_df = pd.DataFrame(trades, columns=["session", "side", "quantity", "fill_price", "reference_open",
                                                  "cost", "decision_session", "deferred", "forced_exit",
                                                  "special_session"])
        summary = {
            "identifiers": self.identifiers, "cost_provenance": dict(self.cost_model.schedule.provenance()),
            "reference_broker": f"{self.cost_model.schedule.reference_broker} (delivery), brokerage Rs 0",
            "cost_schedule_sha256": self.cost_model.schedule.sha256,
            "windows_sha256": corporate_actions.windows_sha256,
            "windows_applied": [w.ex_date for w in windows],
            "non_session_rows_excluded": non_session,
            "stale_mark_sessions": [d for d, f in zip(sessions, stale_flags) if f],
            "unresolved_calendar_sessions_in_run": [d for d in cal.open_items if sessions[0] <= d <= sessions[-1]],
            "order_outstanding_at_end": None if pending is None else {k: pending[k] for k in ("side", "decision",
                                                                                              "deferred")},
            **counts,
        }
        return BacktestResult(
            self.identifiers, cfg, equity, equity / equity.shift(1) - 1.0, trades_df,
            pd.Series(cash_s, index=idx, name="cash", dtype="float64"),
            pd.Series(sh_s, index=idx, name="shares", dtype="int64"),
            pd.Series(rec_s, index=idx, name="dividend_receivable", dtype="float64"),
            own.rename("own_target"), executed.rename("executed_target"), breakdowns, slippage, summary)

    def _fill(self, t: date, stored_open: float, order: dict, ledger: Ledger, trades: list,
              breakdowns: list, counts: dict) -> float:
        """Execute ``order`` at this open; returns the slippage cost (quantity x |fill - reference open|)."""
        side = order["side"]
        p = fill_price(side, stored_open, self.config)
        special = self.calendar.is_special_session(t)
        if side == "buy":
            q, cost = size_buy(ledger.spendable_cash, p, self.cost_model, t)
            if q == 0:
                counts["unaffordable"] += 1
                return 0.0
            ledger.buy(t, q, p, cost.total_inr)
        else:
            q = ledger.shares
            if q == 0:
                return 0.0
            cost = self.cost_model.cost("sell", q, p, t)
            ledger.sell(t, q, p, cost.total_inr)
            counts["forced_exits"] += bool(order["forced"])
        counts["special_session_fills"] += special
        breakdowns.append(cost)
        trades.append({"session": t, "side": side, "quantity": q, "fill_price": p,
                       "reference_open": paisa_price(stored_open), "cost": cost.total_inr,
                       "decision_session": order["decision"], "deferred": order["deferred"],
                       "forced_exit": bool(order["forced"]), "special_session": special})
        return q * abs(p - paisa_price(stored_open))


def check_comparable(*results: BacktestResult) -> RunIdentifiers:
    """Refuse to compare runs whose execution, cost, regime or D43 window identifiers differ (PLANNING §2; D43 (8))."""
    if len(results) < 2:
        raise EngineError("need at least two results to compare")
    first = results[0]
    for r in results[1:]:
        if r.identifiers != first.identifiers:
            raise RunMismatchError(f"run identifiers differ: {first.identifiers} vs {r.identifiers}")
        if r.execution_config != first.execution_config:
            raise RunMismatchError("ExecutionConfig differs between runs")
        if r.provenance_summary.get("windows_sha256") != first.provenance_summary.get("windows_sha256"):
            raise RunMismatchError("D43 window-table SHA-256 differs between runs")
        if r.provenance_summary.get("cost_schedule_sha256") != first.provenance_summary.get("cost_schedule_sha256"):
            raise RunMismatchError("cost schedule SHA-256 differs between runs")
    return first.identifiers
