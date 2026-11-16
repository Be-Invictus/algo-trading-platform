"""Real-data inputs for ``BacktestEngine`` from the D43 execution build (hash-checked; nothing is modified).

Sources, all named by the execution manifest that ``config/d41_eligibility.yaml`` binds (``signals.execution_manifest``):
- execution prices: ``outputs`` entry (exec_open, exec_close, verified, factor_F, level_g), SHA-256 checked;
- dividends: the M1d reconstruction file in ``inputs`` (served ``dividends``), SHA-256 checked;
- D43 exclusion windows: ``windows`` table, SHA-256 checked and carried into the run (D43 decision 8).

Rules (no inference, no repair; problems raise ``InputError``):
- splits/bonuses: a change of ``factor_F`` between consecutive verified calendar sessions; k = F_prev / F_t;
- dividends: DPS on the unadjusted basis = served dividend x factor_F (D42 assumption: served dividends are on the
  split-adjusted share basis); every amount is ``unverified`` (D51: not externally verified); payment date = the
  §6.2.4 modelling assumption (``payment_date=None``);
- **D55 (Option C, approved 2026-11-16):** for every stock in the D43 window table (the seven stocks whose verified
  history before a hidden Yahoo adjustment has an unestablished dividend basis), the clean start E is the ex-date of
  its latest D43 window, derived from the hash-checked table (no dates or tickers in code). A request with
  ``start < E`` raises ``InputError``: sessions before E never enter ledger runs, trading, returns or evaluation.
  Verified prices before E remain available to strategies for indicator warm-up only, through ``load_signals`` (a
  separate path; this loader never returns them). Stocks without a window (e.g. BAJFINANCE) have no D55 floor.
  D55 exclusions are recorded in ``provenance`` under ``d55_*`` keys and are not D41 exclusions (D41 is unchanged).
- verified rows only inside the range; an unverified row there raises (D43 decision 5).
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pandas as pd

from atrp.backtest.engine import CorporateActions, DividendAction, SplitAction, WindowAction
from atrp.common.config import PROJECT_ROOT, file_sha256
from atrp.data.calendar import TradingCalendar
from atrp.data.signals import execution_manifest


class InputError(ValueError):
    """Engine inputs that cannot be built without guessing."""


@dataclass(frozen=True)
class EngineInputs:
    ticker: str
    prices: pd.DataFrame                 # exec_open, exec_close, verified on calendar sessions in [start, end]
    corporate_actions: CorporateActions
    signal_close: pd.Series              # split-adjusted close (validation/diagnostics only; never fed to the engine)
    adj_close: pd.Series                 # Yahoo Adj Close (diagnostic only, never P&L; §6.2.4)
    provenance: dict


def _entry(items: list, ticker: str, what: str) -> tuple[Path, str]:
    hits = [o for o in items if isinstance(o, dict) and o.get("ticker") == ticker]
    if len(hits) != 1:
        raise InputError(f"execution manifest: {len(hits)} {what} entries for {ticker!r} (need 1)")
    return Path(hits[0]["path"]), hits[0]["sha256"]


def _checked(root: Path, rel: Path, sha: str) -> Path:
    p = root / rel
    if not p.is_file():
        raise InputError(f"file not found: {rel.as_posix()}")
    if file_sha256(p) != sha:
        raise InputError(f"SHA-256 of {rel.as_posix()} differs from the execution manifest")
    return p


def _d55_clean_start(windows: pd.DataFrame, ticker: str) -> date | None:
    """D55: ex-date of the stock's latest D43 window in the hash-checked table; None if the stock has no window."""
    ex_dates = list(windows.loc[windows["ticker"] == ticker, "ex_date"])
    if not ex_dates:
        return None
    if any(type(d) is not date for d in ex_dates):
        raise InputError(f"{ticker}: D43 window ex_date values must be dates")
    return max(ex_dates)


def load_engine_inputs(ticker: str, calendar: TradingCalendar, start: date, end: date, *,
                       root: Path | None = None) -> EngineInputs:
    """Build engine inputs for ``ticker`` on the calendar sessions in [start, end]."""
    root = root or PROJECT_ROOT
    man_path = execution_manifest(root)
    man = json.loads(man_path.read_text(encoding="utf-8"))
    exec_rel, exec_sha = _entry(man["outputs"], ticker, "outputs")
    inp_rel, inp_sha = _entry(man["inputs"], ticker, "inputs")
    ex = pd.read_parquet(_checked(root, exec_rel, exec_sha))
    rec = pd.read_parquet(_checked(root, inp_rel, inp_sha))
    win_rel, win_sha = Path(man["windows"]["path"]), man["windows"]["sha256"]
    win = pd.read_parquet(_checked(root, win_rel, win_sha))

    clean_start = _d55_clean_start(win, ticker)
    if clean_start is not None and start < clean_start:
        raise InputError(f"{ticker}: D55 — sessions before the clean start {clean_start} (latest D43 window ex-date) "
                         f"are excluded from ledger runs and evaluation; requested start {start} < {clean_start}")

    sessions = calendar.sessions(start, end)
    view = ex.reindex(pd.Index(sessions, dtype=object, name="session_date"))
    present = view["verified"].notna()
    if (present & (view["verified"] != True)).any():                         # noqa: E712
        bad = list(view.index[present & (view["verified"] != True)][:5])      # noqa: E712
        raise InputError(f"{ticker}: unverified execution rows in {start}..{end}: {bad}")

    # splits / bonuses from factor_F steps between consecutive verified calendar sessions (whole verified history,
    # so a step on the first session of the range is still seen)
    vs = ex[(ex["verified"] == True) & ex.index.isin(calendar.sessions(ex.index[0], ex.index[-1]))]  # noqa: E712
    f = vs["factor_F"].to_numpy(dtype="float64")
    splits = tuple(SplitAction(d, float(f[i - 1] / f[i])) for i, d in enumerate(vs.index)
                   if i > 0 and f[i] != f[i - 1] and start <= d <= end)

    # D55 defensive check: from E on, a windowed stock must be on its final price-level basis (no hidden adjustment
    # after E); otherwise the D55 boundary would not isolate the unestablished dividend basis.
    final_g = float(vs["level_g"].iloc[-1])
    if clean_start is not None:
        g_in_range = set(view.loc[present, "level_g"].astype("float64"))
        if g_in_range - {final_g}:
            raise InputError(f"{ticker}: D55 — level_g {sorted(g_in_range)} in {start}..{end} differs from the final "
                             f"verified level_g {final_g} after the clean start {clean_start}")

    # dividends: served x factor_F (D42 assumption), always 'unverified' (D51); payment date assumed (§6.2.4)
    divs = []
    for d, row in rec[rec["dividends"] > 0].iterrows():
        if not (start <= d <= end):
            continue
        if d not in view.index or not present.loc[d]:
            raise InputError(f"{ticker}: dividend ex-date {d} is not a verified calendar session in the range")
        e = ex.loc[d]
        if float(e["factor_F"]) != float(row["factor_F"]):
            raise InputError(f"{ticker}: factor_F differs between execution and M1d files on {d}")
        divs.append(DividendAction(d, float(row["dividends"]) * float(e["factor_F"]), "unverified"))

    w = win[win["ticker"] == ticker]
    windows = tuple(WindowAction(r.ex_date, r.exit_fill, r.forced_decision, r.event_type)
                    for r in w.itertuples(index=False))
    prices = view.loc[:, ["exec_open", "exec_close", "verified"]]
    adj = rec["adj_close"].reindex(view.index)
    prov = {"execution_manifest": man_path.relative_to(root).as_posix(), "execution_file": exec_rel.as_posix(),
            "execution_sha256": exec_sha, "m1d_file": inp_rel.as_posix(), "m1d_sha256": inp_sha,
            "windows_file": win_rel.as_posix(), "windows_sha256": win_sha, "dividend_amount_status": "unverified",
            "dividend_basis": "served dividend x factor_F (D42 assumption)",
            "payment_dates": "modelling assumption: payment assumed 30 days after ex-date"}
    # D55 provenance (reported separately from D41; D41 counts and config/d41_eligibility.yaml are not touched)
    pre = vs.index[vs.index < clean_start] if clean_start is not None else vs.index[:0]
    prov.update({
        "d55_affected": clean_start is not None,
        "d55_clean_start": clean_start,
        "d55_excluded_range": (pre[0], pre[-1]) if len(pre) else None,
        "d55_excluded_verified_sessions": int(len(pre)),
        "d55_windows_sha256": win_sha,
        "d55_rule": "D55 Option C: sessions before the latest D43 window ex-date excluded; warm-up only via signals",
        "d41_counts": "unchanged; D55 exclusions are not D41 exclusions",
    })
    return EngineInputs(ticker, prices, CorporateActions(splits, tuple(divs), windows, win_sha),
                        view["signal_close"].astype("float64"), adj.astype("float64"), prov)
