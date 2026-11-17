"""G4: INFY.NS + ma_50_200 one-stock end-to-end integration check (owner decisions G4-a/b/c = A, 2026-11-17).

One continuous M3 run, Schedule A at 1x, started at the PROVISIONAL evaluation start 2015-01-01 (P6 is pending for
S6; this choice is not a P6 decision). Signal history before it is used for the MA warm-up only. Outputs are test
assertions and a printed summary; nothing is persisted (G4-b). This is an integration check, not H1/H2 evidence.

G1 metrics and G2 flags come from ``atrp.analytics.metrics`` (T1) and ``atrp.analytics.regime_slicing`` (T2) and are
cross-checked here against the G4 accounting partition, independent recomputation and the test-local label loader.
They describe one stock and one strategy for integration purposes only; they are not research results.

Skipped when the local D43 execution build or the regime artifact is absent (fresh clone).
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from datetime import date
from decimal import Decimal
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from atrp.analytics import metrics as mt
from atrp.analytics import regime_slicing as rs
from atrp.analytics.regimes import load_regimes_config
from atrp.backtest.costs import CostModel, load_cost_schedule
from atrp.backtest.engine import BacktestEngine
from atrp.backtest.execution import execution_config_from
from atrp.backtest.inputs import load_engine_inputs
from atrp.common.config import PROJECT_ROOT, file_sha256, load_settings
from atrp.data.calendar import TradingCalendar, load_reconciliation, xbom_sessions
from atrp.data.price_corrections import load_price_corrections
from atrp.data.risk_free import load_risk_free_config
from atrp.data.signals import load_signals
from atrp.data.universe import exclusion_map, load_d41_eligibility, load_exclusions, load_order_file
from atrp.strategies.config import build_strategies, load_strategies_config

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import g4_accounting_checks as g4  # noqa: E402

TICKER, STRATEGY = "INFY.NS", "ma_50_200"
EVAL_START_PROVISIONAL = date(2015, 1, 1)        # PROVISIONAL: P6 pending (S6); later of 2015-01-01 and MA readiness
RUN_END = date(2026, 11, 9)
CAL_START, CAL_END = date(2014, 1, 1), date(2026, 12, 31)
REGIME_MANIFEST = PROJECT_ROOT / "data" / "manifests" / "regimes_primary_20261114T113310IST.json"
REGIME_LABELS_SHA = "ece22bc4c1a25e95998fbbc24e2fe65dbfe30d6384828fd78ac961876b9688f1"   # frozen S3 artifact
REGIME_CONFIG_SHA = "471c9b17464c59352feb12e3536758914484eb19b43bcef9ba0c1667d9ad8492"   # frozen config/regimes.yaml
LABELS = {"bull", "bear", "sideways"}

# Guarded expectations: fixed by the hash-checked inputs above (verified read-only 2026-11-17), not outcomes.
KNOWN_STALE = [date(2019, 2, 13), date(2019, 3, 29), date(2023, 11, 12), date(2024, 3, 2), date(2024, 5, 18)]
IN_RUN_SPLITS = [(date(2015, 6, 15), 2.0), (date(2018, 9, 4), 2.0)]
REGIME_RETURN_COUNTS = {"sideways": 1821, "bull": 928, "bear": 169, None: 12}

MANIFESTS = list((PROJECT_ROOT / "data" / "manifests").glob("d43_execution_*.json"))
pytestmark = pytest.mark.skipif(not MANIFESTS or not REGIME_MANIFEST.exists(),
                                reason="no local D43 execution build or regime artifact")


def _load_labels(cfg_sha: str) -> tuple[pd.Series, dict]:
    """Frozen primary labels, hash-checked against the manifest and the frozen config; dates converted explicitly."""
    man = json.loads(REGIME_MANIFEST.read_text(encoding="utf-8"))
    assert man["config"]["sha256"] == cfg_sha == REGIME_CONFIG_SHA, "regime config hash differs from the frozen one"
    assert man["config"]["rule"]["name"] == "primary", "label artifact is not the primary variant"
    out = [o for o in man["outputs"] if str(o.get("path", "")).endswith(".parquet")]
    assert len(out) == 1
    path = PROJECT_ROOT / out[0]["path"]
    assert file_sha256(path) == out[0]["sha256"] == REGIME_LABELS_SHA, "label file hash mismatch"
    df = pd.read_parquet(path)
    col = df["session_date"]
    assert str(col.dtype).startswith("datetime64") and col.dt.tz is None, "unexpected session_date type"
    assert (col.dt.normalize() == col).all(), "session_date carries a time component"
    dates = [ts.date() for ts in col]
    idx = pd.Index(dates, dtype=object, name="session_date")
    assert idx.is_unique and idx.is_monotonic_increasing, "label dates duplicate or unsorted"
    raw = df["regime"].tolist()
    assert all(isinstance(v, str) or pd.isna(v) for v in raw), "label is neither a string nor missing"
    lab = pd.Series([v if isinstance(v, str) else None for v in raw], index=idx, dtype=object)   # NaN -> unlabelled
    assert {v for v in lab if v is not None} <= LABELS, "unknown regime label value"
    return lab, man


@pytest.fixture(scope="module")
def g4_run():
    base, _ = xbom_sessions(CAL_START, CAL_END)
    cal = TradingCalendar(base, load_reconciliation(PROJECT_ROOT / "config" / "calendar_reconciliation.yaml"),
                          start=CAL_START, end=CAL_END)
    settings = load_settings()
    sig = load_signals(TICKER, cal)
    scfg = load_strategies_config()
    strat = build_strategies(scfg)[STRATEGY]
    targets = strat.generate_positions(sig.signals)
    inp = load_engine_inputs(TICKER, cal, EVAL_START_PROVISIONAL, RUN_END)
    schedule = load_cost_schedule()
    cfg = execution_config_from(settings, schedule, 1.0)
    engine = BacktestEngine(cfg, CostModel(schedule, cfg), cal, regime_variant="primary")
    run_targets = targets.loc[list(inp.prices.index)]
    result = engine.run(inp.prices, inp.corporate_actions, run_targets)
    rcfg = load_regimes_config()
    labels, man = _load_labels(rcfg.sha256)
    rf = load_risk_free_config()
    prod_labels = rs.load_labels(REGIME_MANIFEST, rcfg, expected_labels_sha256=REGIME_LABELS_SHA)
    return {"cal": cal, "settings": settings, "sig": sig, "scfg": scfg, "strat": strat, "targets": targets,
            "inp": inp, "cfg": cfg, "result": result, "rcfg": rcfg, "labels": labels, "regime_manifest": man,
            "checks": g4.check_all(result, inp.prices, inp.corporate_actions, cal), "rf": rf,
            "prod_labels": prod_labels,
            "metrics": mt.run_metrics(result, rf.rf_daily, rf.sessions_per_year),
            "slice": rs.regime_slice(result, prod_labels, rf.rf_daily, rf.sessions_per_year)}


def test_g4_inputs_and_guards(g4_run):
    inp, s = g4_run["inp"], g4_run["settings"]
    order = load_order_file(s.universe_reduction.order_file, expected_seed=s.seeds["global"],
                            expected_size=s.universe.expected_constituents)
    excl = exclusion_map(load_exclusions(PROJECT_ROOT / "config" / "universe_exclusions.yaml", order.isins))
    st = {x.ticker: x for x in load_d41_eligibility(PROJECT_ROOT / "config" / "d41_eligibility.yaml",
                                                    [i for i in order.isins if i not in excl])}
    assert st[TICKER].eligible                                              # D41: eligible (research universe)
    assert inp.provenance["d55_affected"] is False and inp.provenance["d55_clean_start"] is None   # D55 n/a
    assert load_price_corrections(PROJECT_ROOT / "config" / "price_corrections.yaml").for_ticker(TICKER) == ()  # D56
    ca = inp.corporate_actions
    assert ca.windows == ()                                                 # no D43 exclusion windows
    in_run = [(x.ex_date, x.ratio) for x in ca.splits if EVAL_START_PROVISIONAL <= x.ex_date <= RUN_END]
    assert in_run == IN_RUN_SPLITS
    assert {d.amount_status for d in ca.dividends} == {"unverified"}        # D51 limitation, unchanged
    assert list(inp.prices.index)[0] == EVAL_START_PROVISIONAL and list(inp.prices.index)[-1] == RUN_END
    assert not (~inp.prices["verified"].astype(bool)).any()
    r = g4_run["result"]
    assert r.provenance_summary["stale_mark_sessions"] == KNOWN_STALE
    assert (r.identifiers.cost_schedule_id, r.identifiers.cost_scale, r.identifiers.regime_variant) == \
        ("standardized", 1.0, "primary")
    assert r.execution_config.initial_capital == 1_000_000.0 and r.execution_config.fill == "next_open"
    assert not r.execution_config.allow_fractional and not r.execution_config.allow_leverage


def test_g4_strategy_warmup_targets_and_timing(g4_run):
    targets, strat, sig = g4_run["targets"], g4_run["strat"], g4_run["sig"]
    assert dict(strat.params) == dict(g4_run["scfg"].strategies[STRATEGY])          # frozen parameters, unchanged
    assert (strat.params["fast_window"], strat.params["slow_window"], strat.params["tie_target"],
            strat.params["warmup_valid_closes"]) == (50, 200, 0, 200)
    assert targets.dtype == np.int64 and set(np.unique(targets)) <= {0, 1}
    valid = list(sig.signals.index[sig.signals["signal_close"].notna()])
    ready = valid[199]                                                     # 200th valid close
    assert ready < EVAL_START_PROVISIONAL                                  # warm-up completes before the run
    assert (targets.loc[[d for d in targets.index if d < ready]] == 0).all()
    r = g4_run["result"]
    run_targets = targets.loc[list(r.equity.index)]
    assert r.own_target.tolist() == run_targets.tolist() == r.executed_target.tolist()   # no windows: unchanged
    sessions = list(r.equity.index)
    pos = {d: i for i, d in enumerate(sessions)}
    for row in r.trades.to_dict("records"):                                # signal at close t, fill at open t+1
        i, j = pos[row["session"]], pos[row["decision_session"]]
        assert i == j + 1 if not row["deferred"] else i > j + 1
        assert run_targets.iloc[j] == (1 if row["side"] == "buy" else 0)
        assert j == 0 or run_targets.iloc[j - 1] != run_targets.iloc[j]


def test_g4_ledger_accounting(g4_run):
    out, r = g4_run["checks"], g4_run["result"]
    p = out["partition"]
    assert p.n == len(r.equity) - 1
    # each completed cycle's P&L is exactly the reviewed ledger-equity difference
    e = r.equity.to_numpy()
    assert out["cycle_pnl"] == [float(e[e_k] - e[b_k - 1]) for b_k, e_k in p.cycles]
    assert len(p.cycles) == int((r.trades["side"] == "sell").sum())
    assert out["stale_zero_return_checked"] >= 1


def test_g4_regime_alignment_and_counts(g4_run):
    r, lab, rcfg = g4_run["result"], g4_run["labels"], g4_run["rcfg"]
    sessions = list(r.equity.index)
    assert rcfg.label_start == EVAL_START_PROVISIONAL                       # labels before 2015-01-01 are ignored
    assert sessions[-1] <= lab.index[-1], "run extends beyond label coverage"
    missing = [d for d in sessions if d not in lab.index]
    assert not missing, f"missing label rows: {missing[:5]}"
    assert r.identifiers.regime_variant == g4_run["regime_manifest"]["config"]["rule"]["name"] == "primary"
    ret_sessions = [d for d in sessions[1:] if d >= rcfg.label_start]        # first session (NaN return) excluded
    counts = Counter(lab.loc[d] for d in ret_sessions)
    assert dict(counts) == REGIME_RETURN_COUNTS
    assert sum(counts.values()) == len(sessions) - 1


def test_g4_metrics_from_ledger(g4_run):
    """T1 on the real run: cycles equal the G4 partition; metrics recomputed independently from public fields."""
    r, out, mm, rf = g4_run["result"], g4_run["checks"], g4_run["metrics"], g4_run["rf"]
    p = out["partition"]
    assert rf.sessions_per_year == 252
    assert [(c.buy_session, c.sell_session) for c in mm.cycles] == [(r.equity.index[b], r.equity.index[e])
                                                                   for b, e in p.cycles]
    assert [c.pnl for c in mm.cycles] == out["cycle_pnl"]
    assert (mm.open_position is None) == (p.open_buy is None)
    if mm.open_position is not None:
        assert mm.open_position.pnl == out["open_pnl"]
    assert mm.trade_count == len(p.cycles) and mm.win_rate.defined
    x = (r.daily_returns.iloc[1:] - rf.rf_daily).to_numpy()
    assert mm.whole.n_returns == len(x) and not mm.whole.flat
    assert mm.whole.sharpe.value == pytest.approx(x.mean() / x.std(ddof=1) * np.sqrt(252), rel=1e-12)
    dd = np.sqrt(np.mean(np.minimum(x, 0.0) ** 2))
    assert mm.whole.sortino.value == pytest.approx(x.mean() / dd * np.sqrt(252), rel=1e-12)
    assert mm.whole.exposure == float((r.share_series.iloc[1:] > 0).mean())
    e = r.equity.to_numpy()
    assert mm.max_drawdown == pytest.approx(float(np.max(1 - e / np.maximum.accumulate(e))), rel=0, abs=0)
    assert mm.cagr.value == pytest.approx((e[-1] / e[0]) ** (252 / (len(e) - 1)) - 1, rel=1e-12)
    sr_d = x.mean() / x.std(ddof=1)                         # daily Sharpe; SE via the daily route, scaled by sqrt(252)
    assert mm.sharpe_se.value == pytest.approx(np.sqrt((1 + sr_d ** 2 / 2) / len(x)) * np.sqrt(252), rel=1e-12)


def test_g4_regime_slice_matches_test_local_alignment(g4_run):
    """T2 on the real run: production labels equal the test-local loader; counts and switch days agree."""
    r, lab, prod, sl = g4_run["result"], g4_run["labels"], g4_run["prod_labels"], g4_run["slice"]
    assert prod.labels.equals(lab) and prod.labels_sha256 == REGIME_LABELS_SHA
    assert prod.config_sha256 == REGIME_CONFIG_SHA and prod.variant == "primary"
    expected = {k if k is not None else rs.UNLABELLED: v for k, v in REGIME_RETURN_COUNTS.items()}
    assert sl.counts == expected and sl.ignored_before_label_start == 0
    assert (sl.switch_days, sl.labelled_return_sessions) == _switch_days(r, lab)
    rf = g4_run["rf"]
    for regime in ("bull", "bear", "sideways"):
        sessions = [d for d in list(r.equity.index)[1:] if lab.loc[d] == regime]
        assert sl.cells[regime] == mt.cell_metrics(r, sessions, rf.rf_daily, rf.sessions_per_year)
        assert sl.cells[regime].n_returns == expected[regime]


def _fmt(v: mt.MetricValue, spec: str = ".4f") -> str:
    return format(v.value, spec) if v.defined else f"NaN ({v.reason})"


def _switch_days(r, lab) -> tuple[int, int]:
    s = list(r.equity.index)
    labelled = [i for i in range(1, len(s)) if lab.loc[s[i]] is not None]
    sw = sum(1 for i in labelled if lab.loc[s[i - 1]] is not None and lab.loc[s[i - 1]] != lab.loc[s[i]])
    return sw, len(labelled)


def test_g4_print_summary(g4_run):
    r, inp, sig, lab, out = g4_run["result"], g4_run["inp"], g4_run["sig"], g4_run["labels"], g4_run["checks"]
    p = out["partition"]
    sessions = list(r.equity.index)
    valid = list(sig.signals.index[sig.signals["signal_close"].notna()])
    warm = [d for d in valid if d < EVAL_START_PROVISIONAL]
    counts = Counter(lab.loc[d] for d in sessions[1:])
    sw, den = _switch_days(r, lab)
    comps = ["brokerage", "stt", "stamp_duty", "exchange_txn", "sebi_fee", "gst", "dp_charge"]
    comp_tot = {c: sum((getattr(b, c) for b in r.cost_breakdown), Decimal(0)) for c in comps}
    ps, rf = r.provenance_summary, load_risk_free_config()
    mm, sl = g4_run["metrics"], g4_run["slice"]
    cell_lines = [f"  {k}: n {c.n_returns} | Sharpe {_fmt(c.sharpe)} | Sortino {_fmt(c.sortino)} | exposure "
                  f"{c.exposure:.4f}{' | FLAT CELL' if c.flat else ''}" for k, c in sl.cells.items()]
    lines = [
        "", "=== G4 integration check (NOT H1/H2 evidence; nothing persisted) ===",
        f"stock {TICKER} | strategy {STRATEGY} | evaluation {sessions[0]} .. {sessions[-1]} "
        f"(start PROVISIONAL, P6 pending S6)",
        f"warm-up: signals from {valid[0]}; {len(warm)} valid closes before the start; MA ready at {valid[199]}",
        f"identifiers {r.identifiers} | capital {r.execution_config.initial_capital:,.2f} | "
        f"slippage {r.execution_config.slippage_bps} bps | {ps['reference_broker']}",
        f"hashes: execution {inp.provenance['execution_sha256'][:12]} | m1d {inp.provenance['m1d_sha256'][:12]} | "
        f"windows {inp.provenance['windows_sha256'][:12]} | costs {ps['cost_schedule_sha256'][:12]} | "
        f"strategies {g4_run['scfg'].sha256[:12]} | regimes cfg {g4_run['rcfg'].sha256[:12]} | "
        f"labels {REGIME_LABELS_SHA[:12]} | risk-free {rf.sha256[:12]} (rf_daily {rf.rf_daily:.10f}, "
        f"{rf.sessions_per_year} sessions/year)",
        f"sessions {len(sessions)} | valid returns {int(r.daily_returns.notna().sum())} (first session excluded)",
        f"regime return sessions: sideways {counts['sideways']}, bull {counts['bull']}, bear {counts['bear']}, "
        f"unlabelled {counts[None]} (excluded, never filled)",
        f"switch-day returns (label t != label t-1): {sw} of {den} labelled return sessions (attribution limitation)",
        f"completed cycles {len(p.cycles)} | open position at end: {'yes' if p.open_buy is not None else 'no'}"
        f" | order outstanding at end: {ps['order_outstanding_at_end']}",
        f"costs: total Rs {float(r.trades['cost'].sum()):,.2f} over {len(r.trades)} fills | slippage Rs "
        f"{r.slippage_cost:,.2f} | components " + ", ".join(f"{c} {float(v):,.2f}" for c, v in comp_tot.items()),
        f"deferred fills {ps['deferred_fills']} | stale marks {ps['stale_marks']} {ps['stale_mark_sessions']}",
        f"dividends: {ps['dividends_unverified']} booked, all 'unverified'; payment date assumed for "
        f"{ps['payment_date_assumed']} (D51 limitation)",
        f"accounting: E_N - E_0 = {out['total_change']:,.6f} = sum(C_k) {sum(out['cycle_pnl']):,.6f} + O "
        f"{out['open_pnl'] if out['open_pnl'] is not None else 0.0:,.6f} + sum(F_g) {sum(out['gap_changes']):,.6f} "
        f"(exact) | gaps {len(p.gaps)}, settlement sessions in gaps {out['gap_settlement_sessions']}, "
        f"max residual {out['max_gap_settlement_residual']:.3e}",
        f"whole run (Schedule A 1x, primary, ledger equity; single-stock integration check, NOT H1/H2 evidence): "
        f"Sharpe {_fmt(mm.whole.sharpe)} (SE {_fmt(mm.sharpe_se)}) | Sortino {_fmt(mm.whole.sortino)} | max drawdown "
        f"{mm.max_drawdown:.4f} | CAGR {_fmt(mm.cagr)} | win rate {_fmt(mm.win_rate)} over {mm.trade_count} completed "
        f"cycles | exposure {mm.whole.exposure:.4f} | open position P&L "
        f"{'none' if mm.open_position is None else format(mm.open_position.pnl, ',.2f')}",
        "per regime (descriptive attribution; return ending on t -> label t; unlabelled gets no metrics):",
        *cell_lines,
        f"G2 flags: flat cells {[k for k, c in sl.cells.items() if c.flat] or 'none'}; undefined metrics "
        f"{[(k, n) for k, c in sl.cells.items() for n, v in (('sharpe', c.sharpe), ('sortino', c.sortino)) if not v.defined] or 'none'}",
    ]
    print("\n".join(lines))
