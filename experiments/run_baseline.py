"""D59 baseline experiment runner (Path B): descriptive results only; no hypothesis test, no random seed.

Usage (PowerShell, from the project root):
    # 2-stock dry run (script check; outputs labelled DRY RUN, not results; allowed before the preregistration):
    .\\.venv\\Scripts\\python.exe experiments\\run_baseline.py --dry-run --tickers INFY.NS RELIANCE.NS
    # full pipeline (48 D41-eligible stocks x 4) - refused unless docs/preregistration.md is FROZEN by the approved
    # two-commit sequence (draft commit, then freeze commit whose date is in the header), committed, unmodified, and
    # the working tree is clean (see _prereg_gate). Needs the owner's separate approval to launch.
    .\\.venv\\Scripts\\python.exe experiments\\run_baseline.py

Inputs (read only, hash-checked by the existing loaders): config/settings.yaml, config/strategies.yaml (frozen),
config/costs/standardized.yaml (Schedule A, frozen), config/regimes.yaml + the single primary label artifact,
config/risk_free.yaml (frozen), the universe files, config/d41_eligibility.yaml and the D43 execution build it
names, data/atrp.sqlite (read-only, for the common data end, D52 rule).
Outputs (new directory, exclusive create, never overwritten): results/<run_id>/{manifest.json, starts.csv,
summary.csv, equity.parquet}.
"""
from __future__ import annotations

import argparse
import importlib.metadata as im
import json
import platform
import re
import sqlite3
import subprocess
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import exchange_calendars as xcals
import pandas as pd

from atrp.analytics import metrics as mt
from atrp.analytics import regime_slicing as rs
from atrp.analytics.regimes import load_regimes_config
from atrp.backtest.costs import CostModel, load_cost_schedule
from atrp.backtest.engine import BacktestEngine, check_comparable
from atrp.backtest.execution import execution_config_from
from atrp.backtest.inputs import load_engine_inputs
from atrp.backtest.ledger import PAYMENT_ASSUMPTION_DAYS
from atrp.common.config import PROJECT_ROOT, file_sha256, load_settings
from atrp.data.calendar import CALENDAR_CODE, TradingCalendar, load_reconciliation, xbom_sessions
from atrp.data.constituents import ist_now
from atrp.data.risk_free import load_risk_free_config
from atrp.data.signals import execution_manifest, load_signals
from atrp.data.universe import (d41_exclusion_map, exclusion_map, load_d41_eligibility, load_exclusions,
                                load_order_file, select_universe)
from atrp.experiments import baseline as bl
from atrp.screener.core import common_as_of
from atrp.screener.provenance import requested_ends_from_chain
from atrp.strategies.config import build_strategies, load_strategies_config

CFG = PROJECT_ROOT / "config"
RECON, ELIG, EXCL = CFG / "calendar_reconciliation.yaml", CFG / "d41_eligibility.yaml", CFG / "universe_exclusions.yaml"
PREREG = "docs/preregistration.md"
PACKAGES = ("numpy", "pandas", "pyarrow", "scipy", "exchange_calendars", "PyYAML")


# Owner decision 2 (2026-11-19, option (b)): a full run needs the FROZEN preregistration produced by the approved
# two-commit sequence (commit 1 = draft, commit 2 = freeze). The status line must be exactly this (one line):
FROZEN_STATUS = re.compile(r"^> \*\*STATUS: FROZEN — committed on (\d{4}-\d{2}-\d{2})\. Any subsequent change must "
                           r"follow the dated amendment procedure in §16\.\*\*$")
DRAFT_STATUS = "STATUS: DRAFT"


def _git(*a: str, repo: Path | None = None) -> str:
    return subprocess.run(["git", *a], capture_output=True, text=True, encoding="utf-8",
                          cwd=repo or PROJECT_ROOT).stdout.strip()


def _rel(p) -> str:
    """Project-relative path; an absolute path for a location outside the project (e.g. a test's temp folder)."""
    try:
        return p.resolve().relative_to(PROJECT_ROOT.resolve()).as_posix()
    except ValueError:
        return p.resolve().as_posix()


def _status_block_removed(text: str, marker_ok) -> list[str]:
    """Lines of ``text`` without its status block: the first line passing ``marker_ok`` up to (not including) the
    next line that is exactly ">" (the blockquote separator before the owner-decision paragraph)."""
    lines = text.split("\n")
    start = next((i for i, l in enumerate(lines) if marker_ok(l)), None)
    if start is None:
        return lines
    end = next((j for j in range(start + 1, len(lines)) if lines[j] == ">"), len(lines))
    return lines[:start] + lines[end:]


def _prereg_gate(repo: Path | None = None) -> dict:
    """D59 + owner decision 2 (option (b)): a full run only from a FROZEN, committed, unmodified preregistration.

    Fails closed (SystemExit) unless every condition holds:
    1. (existing) ``docs/preregistration.md`` is tracked and has no staged or unstaged change;
    2. (existing dirty-tree definition, now enforced) ``git status --porcelain`` is empty, untracked files included;
    3. the file has exactly one ``STATUS:`` line, it matches FROZEN_STATUS exactly, and no draft marker remains;
    4. the freeze commit = the latest commit touching the file; its committer date (Git metadata, ``%cs``) equals the
       header date, so the file was not changed in any later commit;
    5. two-commit sequence: the file exists in the freeze commit's parent with a draft status line, and the two
       versions differ only in the status block (owner-decision paragraph, §16 and all content unchanged).
    """
    repo = Path(repo or PROJECT_ROOT)
    g = lambda *a: _git(*a, repo=repo)                                  # noqa: E731

    def refuse(why: str) -> None:
        raise SystemExit(f"refused: {why}; a full run needs the frozen preregistration (two-commit sequence, "
                         f"{PREREG} §16); use --dry-run for the script check")

    tracked = bool(g("ls-files", "--", PREREG))
    modified = bool(g("status", "--porcelain", "--", PREREG))
    if not tracked or modified:
        refuse(f"{PREREG} must be committed and unmodified before a full run (tracked={tracked}, modified={modified})")
    dirty = g("status", "--porcelain")
    if dirty:
        refuse(f"working tree not clean (git status --porcelain, untracked files included): {dirty.splitlines()[:3]}")

    text = (repo / PREREG).read_bytes().decode("utf-8").replace("\r\n", "\n")
    lines = text.split("\n")
    if any(DRAFT_STATUS in l for l in lines):
        refuse("the preregistration still carries the draft status (commit 1 state; not frozen)")
    status_lines = [l for l in lines if "STATUS:" in l]
    match = FROZEN_STATUS.match(status_lines[0]) if len(status_lines) == 1 else None
    if match is None:
        refuse(f"no single valid frozen status line ({len(status_lines)} 'STATUS:' line(s); exact approved wording "
               f"required)")
    header_date = match.group(1)
    try:
        date.fromisoformat(header_date)
    except ValueError:
        refuse(f"frozen header date {header_date!r} is not a valid date")

    history = g("log", "--format=%H %cs", "--", PREREG).splitlines()
    if len(history) < 2:
        refuse(f"two-commit sequence not found ({len(history)} commit(s) touch {PREREG}; need draft then freeze)")
    freeze_commit, commit_date = history[0].split()
    if commit_date != header_date:
        refuse(f"frozen header date {header_date} != committer date {commit_date} of the freeze commit "
               f"{freeze_commit[:12]} (latest commit touching {PREREG})")
    parent = g("rev-parse", "--verify", "--quiet", f"{freeze_commit}^")
    draft_text = g("show", f"{freeze_commit}^:{PREREG}") if parent else ""
    if not parent or not any(DRAFT_STATUS in l for l in draft_text.split("\n")):
        refuse(f"the freeze commit's parent does not hold the draft preregistration (commit 1 missing)")
    frozen_text = g("show", f"{freeze_commit}:{PREREG}").replace("\r\n", "\n")
    if frozen_text.strip() != text.strip():
        refuse("working-tree preregistration differs from the freeze commit")
    if (_status_block_removed(draft_text.replace("\r\n", "\n"), lambda l: DRAFT_STATUS in l)
            != _status_block_removed(frozen_text, lambda l: FROZEN_STATUS.match(l) is not None)):
        refuse("the freeze commit changed content other than the status block")
    return {"path": PREREG, "blob": g("rev-parse", f"HEAD:{PREREG}"), "freeze_commit": freeze_commit,
            "freeze_commit_date": commit_date, "header_date": header_date, "draft_commit_parent": parent,
            "status_line": status_lines[0]}


def _versions() -> dict:
    out = {"python": sys.version.split()[0], "platform": platform.platform()}
    for p in PACKAGES:
        try:
            out[p] = im.version(p)
        except im.PackageNotFoundError:
            out[p] = None
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="script check on --tickers; outputs labelled DRY RUN")
    ap.add_argument("--tickers", nargs="+", help="dry run only: D41-eligible tickers to run")
    args = ap.parse_args(argv)
    if args.dry_run and not args.tickers:
        ap.error("--dry-run needs --tickers")
    if args.tickers and not args.dry_run:
        ap.error("--tickers is only allowed with --dry-run (the full run uses all D41-eligible stocks)")
    prereg = None if args.dry_run else _prereg_gate()
    t0 = time.perf_counter()

    # ---- universe (D41 + D42 exclusions; no runtime reduction: step 50, D41)
    s = load_settings()
    order = load_order_file(s.universe_reduction.order_file, expected_seed=s.seeds["global"],
                            expected_size=s.universe.expected_constituents)
    excl = exclusion_map(load_exclusions(EXCL, order.isins))
    research = [i for i in order.isins if i not in excl]
    statuses = {st.isin: st for st in load_d41_eligibility(ELIG, research)}
    sel = select_universe(order.isins, 50, excluded={**excl, **d41_exclusion_map(statuses.values())})
    eligible = [statuses[i].ticker for i in sel.selected]
    if args.tickers:
        bad = [t for t in args.tickers if t not in eligible]
        if bad:
            raise SystemExit(f"not D41-eligible research tickers: {bad}")

    # ---- common data end (D52 rule, as the screener) and calendar
    exec_man = execution_manifest()
    em = json.loads(exec_man.read_text(encoding="utf-8"))
    um = json.loads((PROJECT_ROOT / em["unadjusted_manifest"]).read_text(encoding="utf-8"))
    conn = sqlite3.connect(f"file:{s.paths.metadata_db.as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        current = {r["yahoo_ticker"]: dict(r) for r in conn.execute(
            "SELECT i.yahoo_ticker, v.download_id, v.content_sha256, v.requested_end FROM v_current_download v "
            "JOIN instrument i USING (instrument_id)")}
    finally:
        conn.close()
    tickers_research = [statuses[i].ticker for i in research]
    ends = requested_ends_from_chain(tickers_research, um["inputs"], current)
    # The calendar extends past the data end so a late dividend's assumed payment session (ex-date + 30 days, rolled
    # forward, §6.2.4) is resolvable; the run itself still ends at the common data end (D52 rule) below.
    # Clamped to the last date XBOM records holidays for; a payment session beyond it raises (fail closed).
    xbom_max = type(xcals.get_calendar(CALENDAR_CODE)).bound_max().date()
    cal_end = min(min(ends.values()) + timedelta(days=PAYMENT_ASSUMPTION_DAYS + 31), xbom_max)
    base, xver = xbom_sessions(s.study_period.warmup_start, cal_end)
    cal = TradingCalendar(base, load_reconciliation(RECON), start=s.study_period.warmup_start, end=cal_end)
    run_end = common_as_of(ends, cal).as_of
    study_start = cal.sessions(s.study_period.start, run_end)[0]

    # ---- frozen configuration
    scfg = load_strategies_config()
    strategies = build_strategies(scfg)
    n_ready = int(scfg.strategies["ma_50_200"]["warmup_valid_closes"])       # D57: 200th valid close
    schedule = load_cost_schedule()
    xcfg = execution_config_from(s, schedule, 1.0)                           # Schedule A at 1x (D59)
    engine = BacktestEngine(xcfg, CostModel(schedule, xcfg), cal, regime_variant="primary")
    rcfg = load_regimes_config()
    rman = sorted((s.paths.manifests_dir).glob("regimes_primary_*.json"))
    if len(rman) != 1:
        raise SystemExit(f"need exactly one primary regime manifest, found {[p.name for p in rman]}")
    labels = rs.load_labels(rman[0], rcfg)
    rf = load_risk_free_config()
    e55 = bl.d55_clean_starts(exec_man)

    # ---- D57 starts for all 49 research stocks
    starts, sig_files = bl.research_starts([statuses[i] for i in research], set(eligible), cal, study_start,
                                           n_ready, e55, exec_man)

    # ---- runs
    stamp = ist_now().strftime("%Y%m%dT%H%M%S")
    run_id = f"{'dryrun_' if args.dry_run else ''}baseline_{stamp}IST"
    out = s.paths.results_dir / run_id                                 # created only after every run succeeded
    todo = [r for r in starts if r.d41_eligible and (not args.tickers or r.ticker in args.tickers)]
    rows, frames, inputs_prov, first = [], [], {}, None
    for rec in todo:
        inp = load_engine_inputs(rec.ticker, cal, rec.start, run_end)
        if inp.provenance["d55_clean_start"] != rec.d55_clean_start:
            raise SystemExit(f"{rec.ticker}: D55 clean start differs between loader and window table")
        inputs_prov[rec.ticker] = {k: inp.provenance[k] for k in ("execution_file", "execution_sha256", "m1d_file",
                                                                   "m1d_sha256", "d55_excluded_verified_sessions")}
        sig = load_signals(rec.ticker, cal, manifest=exec_man)
        sessions = inp.prices.index
        runs = {name: strat.generate_positions(sig.signals).loc[list(sessions)] for name, strat in strategies.items()}
        runs[bl.BENCHMARK] = bl.buy_and_hold_targets(sessions)
        for name, targets in runs.items():
            res = engine.run(inp.prices, inp.corporate_actions, targets)
            first = first or res
            if res is not first:
                check_comparable(first, res)                                 # one engine, one config (PLANNING §2)
            run = mt.run_metrics(res, rf.rf_daily, rf.sessions_per_year)
            sl = rs.regime_slice(res, labels, rf.rf_daily, rf.sessions_per_year)
            rows += bl.summary_rows(rec.ticker, name, res, run, sl, start=rec.start, start_basis=rec.basis,
                                    d55_affected=rec.d55_clean_start is not None,
                                    cost_provenance=schedule.provenance())
            frames.append(bl.equity_frame(rec.ticker, name, res))
        print(f"  {rec.ticker}: {len(runs)} runs, {rec.start}..{run_end} ({rec.basis})", flush=True)

    label = bl.DRY_RUN_LABEL if args.dry_run else bl.RESULT_LABEL
    sdf = pd.DataFrame([{"ticker": r.ticker, "isin": r.isin, "d41_eligible": r.d41_eligible,
                         "d41_reason": r.d41_reason, "readiness_session": r.readiness, "d55_clean_start":
                         r.d55_clean_start, "eval_start": r.start, "start_basis": r.basis} for r in starts])
    summ = pd.DataFrame(rows)
    summ.insert(0, "run_label", label)
    files = {"starts.csv": sdf, "summary.csv": summ}
    out.mkdir(parents=True, exist_ok=False)
    for name, df in files.items():
        df.to_csv(out / name, index=False, lineterminator="\n")
    pd.concat(frames, ignore_index=True).to_parquet(out / "equity.parquet", index=False)
    elapsed = time.perf_counter() - t0
    manifest = {
        "run_id": run_id, "created_at": ist_now().isoformat(timespec="seconds"), "dry_run": args.dry_run,
        "label": label, "experiment": "D59 baseline (Path B); descriptive only",
        "hypotheses": {"H1": "not evaluated (time)", "H2": "not evaluated (time)", "H3": "not evaluated (time)"},
        "git": {"commit": _git("rev-parse", "HEAD"), "dirty_worktree": bool(_git("status", "--porcelain"))},
        "preregistration": prereg or "not required for a dry run (D59: dry run -> preregistration commit -> pipeline)",
        "seeds": {"used": None, "reason": "deterministic backtests; no hypothesis test is run (D59)"},
        "identifiers": {"cost_schedule_id": xcfg.cost_schedule_id, "cost_scale": xcfg.cost_scale,
                        "regime_variant": "primary"},
        "reference_broker": first.provenance_summary.get("reference_broker") if first else None,
        "cost_provenance": schedule.provenance(),                        # PLANNING §6.1: labels with every result
        "secondary_only_components": schedule.unverified(),
        "config_sha256": {"settings": file_sha256(CFG / "settings.yaml"), "strategies": scfg.sha256,
                          "cost_schedule": first.provenance_summary.get("cost_schedule_sha256") if first else None,
                          "regimes": rcfg.sha256, "risk_free": rf.sha256, "calendar_reconciliation": file_sha256(RECON),
                          "d41_eligibility": file_sha256(ELIG), "universe_exclusions": file_sha256(EXCL),
                          "universe_order": file_sha256(PROJECT_ROOT / s.universe_reduction.order_file)},
        "data_sha256": {"execution_manifest": {"path": _rel(exec_man), "sha256": file_sha256(exec_man)},
                        "windows": {"path": em["windows"]["path"], "sha256": em["windows"]["sha256"]},
                        "regime_labels": {"manifest": labels.manifest, "file": labels.labels_file,
                                          "sha256": labels.labels_sha256},
                        "signals": sig_files, "engine_inputs": inputs_prov},
        "calendar": {"source": f"exchange_calendars XBOM {xver} + config/calendar_reconciliation.yaml",
                     "study_start_session": study_start.isoformat(), "run_end": run_end.isoformat(),
                     "run_end_rule": "D52 latest_common_session (earliest requested data end of the research universe)"},
        "universe": {"research": len(research), "d41_eligible": len(eligible), "selection_step": sel.step,
                     "excluded": [{"rank": r, "isin": i, "reason": why} for r, i, why in sel.excluded],
                     "run_tickers": [r.ticker for r in todo]},
        "d57": {"readiness_valid_closes": n_ready, "counts": sdf["start_basis"].value_counts().to_dict()},
        "runs": len(todo) * (len(strategies) + 1), "elapsed_seconds": round(elapsed, 2), "versions": _versions(),
        "outputs": {n: {"sha256": file_sha256(out / n)} for n in (*files, "equity.parquet")},
    }
    with open(out / "manifest.json", "x", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=2, default=str)
        fh.write("\n")
    print(label)
    print(f"wrote {_rel(out)} ({manifest['runs']} runs, {elapsed:.1f} s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
