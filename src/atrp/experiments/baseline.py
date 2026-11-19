"""D59 baseline experiments under Path B (owner decision 2026-11-18): descriptive results only.

Scope (PLANNING §0 D59): the three frozen technical strategies (MA 50/200, RSI(14), Bollinger(20, 2σ)) and the
buy-and-hold benchmark ("buy-and-hold with mandatory corporate-action exclusion windows", D43) on the D41-eligible
research stocks, each from its D57 evaluation start, cost Schedule A at 1×, primary regime labels, T1 metrics per
regime. **No hypothesis test is run** (H1/H2/H3 "not evaluated (time)"); no random seed is used.

Rules implemented here (no new methodology):
- D57 evaluation start: start(s) = max(first TradingCalendar session >= study start, R(s)), R(s) = the session of the
  stock's 200th valid ``signal_close`` from the M2 signal loader; D55 stocks start at their clean start E, which must
  not be earlier than that value (fail closed otherwise). First target at the start close, first fill at the next
  open (the engine's next-open rule).
- D55 E is read from the hash-checked D43 window table named by the execution manifest (latest window ex-date); the
  engine-input loader enforces the same floor independently, and the two are cross-checked by the runner.
- Buy-and-hold = target 1 on every evaluated session through the same engine, so D43 windows apply to it exactly as
  to the strategies (D43 decision 8; PLANNING §6.2: identical treatment).
- Every output is labelled descriptive (or dry run) and never presented as hypothesis evidence.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from atrp.analytics import metrics as mt
from atrp.analytics import regime_slicing as rs
from atrp.backtest.engine import BacktestResult
from atrp.common.config import PROJECT_ROOT, file_sha256

BENCHMARK = "buy_and_hold"
BENCHMARK_LABEL = "buy-and-hold with mandatory corporate-action exclusion windows"
RESULT_LABEL = ("Descriptive baseline result (D59, Path B): not evidence for or against any hypothesis; "
                "H1, H2 and H3 not evaluated (time)")
DRY_RUN_LABEL = "DRY RUN - script check only (D59); these outputs are not results"
CELLS = ("whole", "bull", "bear", "sideways")


class BaselineError(ValueError):
    """Baseline inputs that cannot be resolved without guessing."""


@dataclass(frozen=True)
class StartRecord:
    """One research stock's D57 evaluation start (or why it has none)."""
    ticker: str
    isin: str
    d41_eligible: bool
    d41_reason: str
    readiness: date | None          # session of the n-th valid signal_close (M2 signal loader count)
    d55_clean_start: date | None
    start: date | None              # None only for D41-ineligible stocks (never backtested)
    basis: str                      # study_start | readiness | d55_clean_start | d41_ineligible


def readiness_session(signals: pd.DataFrame, n_valid: int) -> date | None:
    """Session of the ``n_valid``-th valid (non-NaN) ``signal_close``; None if the history is shorter."""
    if n_valid < 1:
        raise BaselineError("n_valid must be >= 1")
    valid = list(signals.index[signals["signal_close"].notna()])
    return valid[n_valid - 1] if len(valid) >= n_valid else None


def evaluation_start(study_start_session: date, readiness: date | None,
                     d55_clean_start: date | None) -> tuple[date, str]:
    """D57 start and its basis for one eligible stock (fails closed instead of guessing)."""
    if readiness is None:
        raise BaselineError("no readiness session (fewer valid closes than the warm-up): start undefined")
    base = max(study_start_session, readiness)
    if d55_clean_start is not None:
        if d55_clean_start < base:
            raise BaselineError(f"D55 clean start {d55_clean_start} precedes the D57 start {base}; D57 records "
                                f"E after R(s) for every D55 stock - refusing to guess")
        return d55_clean_start, "d55_clean_start"
    return base, ("readiness" if readiness > study_start_session else "study_start")


def d55_clean_starts(execution_manifest: Path, root: Path | None = None) -> dict[str, date]:
    """Latest D43 window ex-date per ticker from the hash-checked window table (D55 clean start E)."""
    root = root or PROJECT_ROOT
    man = json.loads(execution_manifest.read_text(encoding="utf-8"))
    rel, sha = Path(man["windows"]["path"]), man["windows"]["sha256"]
    path = root / rel
    if not path.is_file() or file_sha256(path) != sha:
        raise BaselineError(f"D43 window table missing or SHA-256 differs from the execution manifest: {rel}")
    win = pd.read_parquet(path)
    out: dict[str, date] = {}
    for t, d in zip(win["ticker"], win["ex_date"]):
        if type(d) is not date:
            raise BaselineError(f"{t}: D43 window ex_date must be a date")
        out[t] = max(out.get(t, d), d)
    return out


def research_starts(statuses: list, eligible: set[str], calendar, study_start_session: date, n_ready: int,
                    d55: dict[str, date], manifest: Path) -> tuple[list[StartRecord], dict[str, dict]]:
    """D57 start table for every research stock (``statuses``: D41 statuses in research order).

    Readiness uses the M2 signal loader (verified rows on calendar sessions; non-session/unverified rows excluded).
    Returns the records and the signal files read (path, SHA-256) for the run manifest.
    """
    from atrp.data.signals import load_signals          # local import keeps the pure helpers importable in isolation
    recs, files = [], {}
    for st in statuses:
        sig = load_signals(st.ticker, calendar, manifest=manifest)
        files[st.ticker] = {"path": sig.file, "sha256": sig.file_sha256}
        ready = readiness_session(sig.signals, n_ready)
        e = d55.get(st.ticker)
        if st.ticker not in eligible:
            recs.append(StartRecord(st.ticker, st.isin, False, st.reason, ready, e, None, "d41_ineligible"))
            continue
        start, basis = evaluation_start(study_start_session, ready, e)
        recs.append(StartRecord(st.ticker, st.isin, True, "", ready, e, start, basis))
    return recs, files


def buy_and_hold_targets(sessions: pd.Index) -> pd.Series:
    """Benchmark target series: 1 on every evaluated session (D43 windows are applied by the engine)."""
    if len(sessions) == 0:
        raise BaselineError("no sessions")
    return pd.Series(np.ones(len(sessions), dtype="int64"), index=pd.Index(list(sessions), dtype=object))


COST_LABELS = ("primary_verified", "secondary_only", "modelling_assumption")


def cost_label_columns(provenance: dict[str, str]) -> dict[str, str]:
    """PLANNING §6.1: every results table reports each cost component's provenance label.

    ``provenance`` is ``CostSchedule.provenance()`` (component -> label, plus ``slippage``). Returns two table columns:
    ``cost_provenance`` ("component=label;..." in schedule order) and ``secondary_only_components`` (the components
    reported as a limitation). Labels are copied, never changed; an empty mapping or unknown label is refused.
    """
    if not provenance:
        raise BaselineError("cost provenance labels are required in every results table (PLANNING §6.1)")
    bad = {k: v for k, v in provenance.items() if v not in COST_LABELS}
    if bad:
        raise BaselineError(f"unknown cost provenance label(s): {bad}")
    return {"cost_provenance": ";".join(f"{k}={v}" for k, v in provenance.items()),
            "secondary_only_components": ";".join(k for k, v in provenance.items() if v == "secondary_only")}


def _mv(v: mt.MetricValue) -> tuple[float, str]:
    return (v.value if v.defined else float("nan")), ("" if v.defined else str(v.reason))


def summary_rows(ticker: str, strategy: str, result: BacktestResult, run: mt.RunMetrics,
                 sl: rs.RegimeSlice, *, start: date, start_basis: str, d55_affected: bool,
                 cost_provenance: dict[str, str]) -> list[dict]:
    """Flatten one run into one row per cell (whole run + bull/bear/sideways); unlabelled gets a count only.

    ``cost_provenance``: ``CostSchedule.provenance()`` of the schedule the run used (labels in every row, §6.1).
    """
    ps = result.provenance_summary
    sessions = list(result.equity.index)
    common = {
        "ticker": ticker, "strategy": strategy,
        "label": BENCHMARK_LABEL if strategy == BENCHMARK else "technical strategy (frozen config/strategies.yaml)",
        "cost_schedule_id": result.identifiers.cost_schedule_id, "cost_scale": result.identifiers.cost_scale,
        "regime_variant": result.identifiers.regime_variant,
        "reference_broker": ps.get("reference_broker", ""),
        **cost_label_columns(cost_provenance),
        "eval_start": start.isoformat(), "start_basis": start_basis, "eval_end": sessions[-1].isoformat(),
        "sessions": len(sessions), "d55_affected": d55_affected,
    }
    whole_only = {
        "cagr": _mv(run.cagr)[0], "cagr_reason": _mv(run.cagr)[1], "max_drawdown": run.max_drawdown,
        "win_rate": _mv(run.win_rate)[0], "win_rate_reason": _mv(run.win_rate)[1],
        "completed_cycles": run.trade_count, "forced_exit_cycles": sum(c.forced_exit for c in run.cycles),
        "open_position_pnl": run.open_position.pnl if run.open_position is not None else float("nan"),
        "sharpe_se": _mv(run.sharpe_se)[0], "fills": len(result.trades),
        "total_cost_inr": float(result.trades["cost"].sum()) if len(result.trades) else 0.0,
        "slippage_cost_inr": float(result.slippage_cost),
        "deferred_fills": ps.get("deferred_fills"), "stale_marks": ps.get("stale_marks"),
        "final_equity_inr": float(result.equity.iloc[-1]),
        "unlabelled_return_sessions": sl.counts.get(rs.UNLABELLED, 0), "switch_days": sl.switch_days,
        "labelled_return_sessions": sl.labelled_return_sessions,
    }
    rows = []
    for cell in CELLS:
        c = run.whole if cell == "whole" else sl.cells[cell]
        sh, sh_r = _mv(c.sharpe)
        so, so_r = _mv(c.sortino)
        row = {**common, "cell": cell, "n_returns": c.n_returns, "sharpe": sh, "sharpe_reason": sh_r,
               "sortino": so, "sortino_reason": so_r, "exposure": c.exposure, "flat_cell": c.flat}
        row.update(whole_only if cell == "whole" else {k: float("nan") if isinstance(v, float) else None
                                                         for k, v in whole_only.items()})
        rows.append(row)
    return rows


def equity_frame(ticker: str, strategy: str, result: BacktestResult) -> pd.DataFrame:
    """Long-format daily ledger series for one run (for the dashboard; read from saved results only)."""
    idx = list(result.equity.index)
    return pd.DataFrame({
        "ticker": ticker, "strategy": strategy, "session_date": idx,
        "equity": result.equity.to_numpy(dtype="float64"),
        "daily_return": result.daily_returns.to_numpy(dtype="float64"),
        "shares": result.share_series.to_numpy(), "executed_target": result.executed_target.to_numpy(),
        "own_target": result.own_target.to_numpy(),
    })
