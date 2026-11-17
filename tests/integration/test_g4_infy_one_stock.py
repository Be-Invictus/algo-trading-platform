"""G4: INFY.NS + ma_50_200 one-stock end-to-end integration check (owner decisions G4-a/b/c = A, 2026-11-17).

One continuous M3 run, Schedule A at 1x, started at the PROVISIONAL evaluation start 2015-01-01 (P6 is pending for
S6; this choice is not a P6 decision). Signal history before it is used for the MA warm-up only. Outputs are test
assertions and a printed summary; nothing is persisted (G4-b). This is an integration check, not H1/H2 evidence.

G1 metrics and G2 flags are NOT computed: no metric functions exist and T1 is not authorized. The summary reports
them as unavailable, never as zero. Regime labels are read from the frozen primary artifact for alignment and
counts only (test-local code; not the T2 slicing module).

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
    return {"cal": cal, "settings": settings, "sig": sig, "scfg": scfg, "strat": strat, "targets": targets,
            "inp": inp, "cfg": cfg, "result": result, "rcfg": rcfg, "labels": labels, "regime_manifest": man,
            "checks": g4.check_all(result, inp.prices, inp.corporate_actions, cal)}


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
    na = "not available (T1 not authorized; no G1 metric functions exist)"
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
        f"labels {REGIME_LABELS_SHA[:12]} | risk-free {rf.sha256[:12]} (loaded; unused while metrics are blocked)",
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
        f"whole-run Sharpe/Sortino/max drawdown/CAGR/win rate/exposure/Sharpe SE: {na}",
        f"per-regime Sharpe/Sortino/exposure: {na}",
        f"G2 flat/undefined flags: {na}",
    ]
    print("\n".join(lines))
