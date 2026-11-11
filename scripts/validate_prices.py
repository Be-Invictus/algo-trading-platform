"""M1e: validate the current price downloads against the D35 calendar; record anomalies in SQLite.

Usage (PowerShell, from the project root; no network):
    # dry run (default): nothing is written to the database
    .\\.venv\\Scripts\\python.exe scripts\\validate_prices.py --report <path.md>
    # record: one validation_run per download + all anomalies, in ONE transaction, plus a JSON manifest
    .\\.venv\\Scripts\\python.exe scripts\\validate_prices.py --report docs\\validation_report.md --write

Inputs (read-only): current downloads of the snapshot-1 members and ^NSEI (SHA-256 verified),
config/calendar_reconciliation.yaml (D35), config/price_level_reconciliation.yaml (D43 boundaries
that explain jumps), config/validation.yaml, universe files (for labels only).
The validation tables are append-only (D33), so --write refuses if this validator version has
already recorded a run for any of the downloads.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

import yaml

from atrp.common.config import PROJECT_ROOT, file_sha256, load_settings
from atrp.data import db
from atrp.data.cache import read_download
from atrp.data.calendar import TradingCalendar, load_reconciliation, xbom_sessions, xbom_source_name
from atrp.data.constituents import ist_now
from atrp.data.price_levels import load_level_reconciliation
from atrp.data.universe import (d41_exclusion_map, exclusion_map, load_d41_eligibility, load_exclusions,
                                load_order_file)
from atrp.data.validation import (ValidationResult, explained_dates, load_validation_config, record_validation,
                                  validate_prices)

CONFIG = PROJECT_ROOT / "config"
SEVERITY_ORDER = ("error", "warning", "info")


def _git() -> dict:
    run = lambda *a: subprocess.run(["git", *a], capture_output=True, text=True, cwd=PROJECT_ROOT).stdout.strip()
    return {"commit": run("rev-parse", "HEAD"), "dirty_worktree": bool(run("status", "--porcelain"))}


def _display_path(p: Path) -> str:
    """Project-relative POSIX path if inside the project, else the absolute path (never raises)."""
    r = p.resolve()
    return r.relative_to(PROJECT_ROOT).as_posix() if r.is_relative_to(PROJECT_ROOT) else str(r)


def level_boundaries(cal: TradingCalendar) -> dict[str, dict[date, str]]:
    """{ticker: {session: text}} of recorded non-split corporate actions that explain a jump: every
    located D43 boundary, and D42 demergers confirmed by an NSE primary source."""
    out: dict[str, dict[date, str]] = defaultdict(dict)
    by_t = defaultdict(list)
    for p in load_level_reconciliation(CONFIG / "price_level_reconciliation.yaml"):
        by_t[p.ticker].append(p)
    for t, ps in by_t.items():
        for a, b in zip(ps, ps[1:]):
            d = b.start if cal.is_session(b.start) else cal.next_session(b.start)
            out[t][d] = f"D43 level boundary ({a.boundary_event}; earlier period {a.status})"
    # D42 demergers confirmed by an NSE primary source (config/corporate_actions_review.yaml)
    review = yaml.safe_load((CONFIG / "corporate_actions_review.yaml").read_text(encoding="utf-8"))
    for e in review.get("demergers_and_symbol_changes") or []:
        if str(e.get("status", "")).startswith("confirmed (NSE primary)") and e.get("ex_date"):
            d = date.fromisoformat(str(e["ex_date"]))
            text = f"D42 {e['event']} (confirmed, NSE primary)"
            out[e["ticker"]][d] = f"{out[e['ticker']][d]}; {text}" if d in out[e["ticker"]] else text
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", required=True, type=Path, help="Markdown report to write")
    ap.add_argument("--write", action="store_true", help="record runs and anomalies in data/atrp.sqlite")
    args = ap.parse_args()
    if args.report.exists() and args.report.is_dir():
        print(f"REFUSED: --report {args.report} is a directory")
        return 1
    s = load_settings()
    vcfg = load_validation_config(CONFIG / "validation.yaml")
    version = vcfg.validator_version

    order = load_order_file(s.universe_reduction.order_file, expected_seed=s.seeds["global"],
                            expected_size=s.universe.expected_constituents)
    excl = load_exclusions(CONFIG / "universe_exclusions.yaml", order.isins)
    excluded = exclusion_map(excl)
    research = [e for e in order.entries if e.isin not in excluded]
    d41 = load_d41_eligibility(CONFIG / "d41_eligibility.yaml", [e.isin for e in research])
    d41_out = d41_exclusion_map(d41)
    status: dict[str, str] = {}
    for e in order.entries:
        if e.isin in excluded:
            status[e.yahoo_ticker] = f"excluded by decision ({excluded[e.isin]})"
        elif e.isin in d41_out:
            status[e.yahoo_ticker] = "research; D41-ineligible"
        else:
            status[e.yahoo_ticker] = "research; D41-eligible"
    status[s.universe.benchmark] = "benchmark"

    conn = db.connect(s.paths.metadata_db)
    try:
        rows = conn.execute(
            "SELECT v.*, i.yahoo_ticker, i.instrument_type FROM v_current_download v JOIN instrument i USING (instrument_id)"
            " WHERE i.instrument_id IN (SELECT instrument_id FROM snapshot_member WHERE snapshot_id = 1)"
            " OR i.yahoo_ticker = ? ORDER BY i.yahoo_ticker", (s.universe.benchmark,)).fetchall()
        if len(rows) != s.universe.expected_constituents + 1:
            print(f"REFUSED: expected {s.universe.expected_constituents + 1} current downloads, found {len(rows)}")
            return 1
        ends = {r["requested_end"] for r in rows}
        if len(ends) != 1:
            print(f"REFUSED: downloads have different end dates {sorted(ends)}")
            return 1
        start, end = s.study_period.warmup_start, date.fromisoformat(ends.pop())
        base, xver = xbom_sessions(start, end)
        src = db.find_data_source(conn, xbom_source_name(xver))
        if src is None:
            print("REFUSED: calendar data_source not registered (run scripts/reconcile_calendar.py)")
            return 1
        cal = TradingCalendar(base, load_reconciliation(CONFIG / "calendar_reconciliation.yaml"), start=start, end=end)
        frames = {r["yahoo_ticker"]: read_download(r, PROJECT_ROOT) for r in rows}
        bounds = level_boundaries(cal)

        equity_dates = set()
        for r in rows:
            if r["instrument_type"] == "equity":
                equity_dates |= set(frames[r["yahoo_ticker"]].index)
        gaps = [d for d in cal.sessions(start, end) if d not in equity_dates]

        results: dict[str, ValidationResult] = {}
        for r in rows:
            t = r["yahoo_ticker"]
            df = frames[t]
            results[t] = validate_prices(
                df, ticker=t, instrument_type=r["instrument_type"], bar_interval=r["bar_interval"], calendar=cal,
                jump_threshold=vcfg.jump_threshold, explanations=explained_dates(df, bounds.get(t, {})),
                market_wide_gaps=gaps)

        severity = {x["code"]: x["severity"] for x in conn.execute("SELECT code, severity FROM anomaly_type")}
        run_ids: dict[str, int] = {}
        run_at = ist_now().isoformat()
        if args.write:
            clash = [r["yahoo_ticker"] for r in rows
                     if db.find_validation_runs(conn, download_id=r["download_id"], validator_version=version)]
            if clash:
                print(f"REFUSED: '{version}' already has runs for {len(clash)} download(s), e.g. {clash[:3]}. "
                      "Validation records are append-only; a new run needs a new validator version.")
                return 1
            with db.transaction(conn):
                for r in rows:
                    run_ids[r["yahoo_ticker"]] = record_validation(
                        conn, download_id=r["download_id"], calendar_source_id=src["source_id"], run_at=run_at,
                        validator_version=version, findings=results[r["yahoo_ticker"]].findings)
            for t, rid in run_ids.items():
                if db.anomaly_counts(conn, rid) != dict(sorted(results[t].counts().items())):
                    print(f"ERROR: recorded counts for {t} (run {rid}) differ from the computed findings")
                    return 1
        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
    finally:
        conn.close()

    report = render_report(results=results, rows=rows, status=status, severity=severity, cal=cal, gaps=gaps,
                           version=version, run_at=run_at, run_ids=run_ids, start=start, end=end,
                           calendar_source=src["name"], excl=excl, d41=d41)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(report, encoding="utf-8")

    total = defaultdict(int)
    for res in results.values():
        for c, n in res.counts().items():
            total[c] += n
    print(f"validator: {version}; calendar {start}..{end} ({len(cal.sessions(start, end))} sessions); "
          f"instruments {len(results)}; market-wide gaps {[str(d) for d in gaps]}")
    for c in sorted(total, key=lambda c: (SEVERITY_ORDER.index(severity[c]), c)):
        print(f"  {c:26s} {severity[c]:8s} {total[c]:6d}")
    print(f"total anomalies {sum(total.values())}; explained jumps {sum(len(r.explained_jumps) for r in results.values())}")
    print(f"report -> {args.report}; integrity_check {integrity}")
    if args.write:
        stamp = ist_now().strftime("%Y%m%dT%H%M%S")
        man = {
            "kind": "m1e_validation", "created_at": run_at, "validator_version": version, "git": _git(),
            "calendar": {"source_id": src["source_id"], "name": src["name"], "start": str(start), "end": str(end),
                         "reconciliation_sha256": file_sha256(CONFIG / "calendar_reconciliation.yaml")},
            "config_sha256": {"validation.yaml": file_sha256(CONFIG / "validation.yaml"),
                              "price_level_reconciliation.yaml": file_sha256(CONFIG / "price_level_reconciliation.yaml"),
                              "corporate_actions_review.yaml": file_sha256(CONFIG / "corporate_actions_review.yaml")},
            "report": {"path": _display_path(args.report),
                       "sha256": file_sha256(args.report)},
            "runs": [{"ticker": r["yahoo_ticker"], "download_id": r["download_id"], "run_id": run_ids[r["yahoo_ticker"]],
                      "anomalies": results[r["yahoo_ticker"]].counts()} for r in rows],
            "totals": dict(total),
        }
        mpath = s.paths.manifests_dir / f"m1e_validation_{stamp}IST.json"
        with open(mpath, "x", encoding="utf-8") as fh:
            json.dump(man, fh, indent=2)
        print(f"recorded {len(run_ids)} validation runs (ids {min(run_ids.values())}..{max(run_ids.values())}); "
              f"manifest -> {mpath}")
    else:
        print("DRY RUN: nothing written to the database")
    return 0


# ---------------------------------------------------------------- report

def render_report(*, results, rows, status, severity, cal, gaps, version, run_at, run_ids, start, end,
                  calendar_source, excl, d41) -> str:
    L: list[str] = []
    w = L.append
    rec = "recorded in `data/atrp.sqlite`" if run_ids else "**DRY RUN — not recorded in the database**"
    w("# Price validation report (M1e)\n")
    w(f"_Generated by `scripts/validate_prices.py` at {run_at} — {rec}. Do not edit by hand._\n")
    w(f"- **Validator:** `{version}` (`src/atrp/data/validation.py`, `config/validation.yaml`)")
    w(f"- **Calendar (D35):** {calendar_source} + `config/calendar_reconciliation.yaml`; range {start}..{end}, "
      f"{len(cal.sessions(start, end))} sessions, {len(cal.special_sessions)} special sessions, "
      f"open items {', '.join(str(d) for d in cal.open_items)}")
    w(f"- **Instruments validated:** {len(results)} current downloads (50 snapshot-1 constituents + `^NSEI`)")
    if run_ids:
        w(f"- **Validation runs:** ids {min(run_ids.values())}..{max(run_ids.values())}, one per download")
    n_res = sum(1 for v in status.values() if v.startswith("research"))
    n_elig = sum(1 for v in status.values() if v == "research; D41-eligible")
    w(f"- **Universe:** research {n_res}, D41-eligible {n_elig}. Excluded by decision: "
      + "; ".join(f"{e.ticker} ({e.reason})" for e in excl)
      + ". D41-ineligible: " + ("; ".join(f"{x.ticker} ({x.reason}, {x.after_warmup} sessions after warm-up)"
                                         for x in d41 if not x.eligible) or "none") + ".")
    w("- **Rule:** validation only flags (`action = 'flagged'`). Nothing was deleted, filled or changed.\n")

    w("## 1. Anomalies by code\n")
    total = defaultdict(int)
    research_total = defaultdict(int)
    for t, res in results.items():
        for c, n in res.counts().items():
            total[c] += n
            if status.get(t, "").startswith("research"):
                research_total[c] += n
    w("| Code | Severity | All 51 | 49 research stocks |")
    w("|---|---|---:|---:|")
    for c in sorted(severity, key=lambda c: (SEVERITY_ORDER.index(severity[c]), c)):
        w(f"| `{c}` | {severity[c]} | {total.get(c, 0)} | {research_total.get(c, 0)} |")
    w(f"| **Total** | | **{sum(total.values())}** | **{sum(research_total.values())}** |\n")

    def by_date(code):
        g = defaultdict(list)
        for t, res in results.items():
            for f in res.findings:
                if f.code == code:
                    g[f.session_date].append((t, f))
        return g

    w("## 2. Holiday vs missing session vs missing value\n")
    w("### 2.1 Rows on dates that are not calendar sessions (`UNEXPECTED_SESSION`)\n")
    w("Field checks are not run on these rows (they are not sessions). One anomaly per row.\n")
    w("| Date | Day | Instruments | Calendar reason | Row content (examples) |")
    w("|---|---|---:|---|---|")
    for d, items in sorted(by_date("UNEXPECTED_SESSION").items()):
        reason, _, content = items[0][1].detail.partition("; row ")
        kinds = sorted({f.detail.partition("; row ")[2].split(" (")[0].split(":")[0] for _, f in items})
        w(f"| {d} | {d.strftime('%a')} | {len(items)} | {reason} | {', '.join(kinds)} |")
    w("")
    w("### 2.2 Calendar sessions with no row (`MISSING_EXPECTED_SESSION`)\n")
    w(f"Counted from each instrument's first row. Sessions with no row for **any** stock: "
      f"{', '.join(str(d) for d in gaps) or 'none'}.\n")
    w("| Date | Day | Instruments missing | Note |")
    w("|---|---|---:|---|")
    for d, items in sorted(by_date("MISSING_EXPECTED_SESSION").items()):
        tick = ", ".join(t for t, _ in items) if len(items) <= 5 else f"{len(items)} instruments"
        w(f"| {d} | {d.strftime('%a')} | {len(items)} ({tick}) | {items[0][1].detail or ''} |")
    w("")
    w("### 2.3 Calendar sessions with missing values (`MISSING_VALUE`)\n")
    w("| Date | Day | Instruments | Fields |")
    w("|---|---|---|---|")
    for d, items in sorted(by_date("MISSING_VALUE").items()):
        names = sorted({t for t, _ in items})
        fields = sorted({f.field for _, f in items})
        w(f"| {d} | {d.strftime('%a')} | {', '.join(names) if len(names) <= 6 else f'{len(names)} instruments'} "
          f"| {', '.join(fields)} |")
    w("")
    w("### 2.4 Special sessions with rows (`SPECIAL_SESSION`, info)\n")
    w("| Date | Day | Instruments with a row |")
    w("|---|---|---:|")
    for d, items in sorted(by_date("SPECIAL_SESSION").items()):
        w(f"| {d} | {d.strftime('%a')} | {len(items)} |")
    w("")

    w("## 3. Large jumps (|return| > threshold on Yahoo's split-adjusted close)\n")
    w("### 3.1 Not explained by a recorded corporate action (`LARGE_UNEXPLAINED_JUMP`, warning: may be a real move)\n")
    w("| Instrument | Date | Return | Detail |")
    w("|---|---|---:|---|")
    for t, res in sorted(results.items()):
        for f in res.findings:
            if f.code == "LARGE_UNEXPLAINED_JUMP":
                w(f"| {t} | {f.session_date} | {float(f.observed_value):+.2%} | {f.detail} |")
    w("")
    w("### 3.2 Explained (reported only, not anomalies)\n")
    w("| Instrument | Date | Return | Explanation |")
    w("|---|---|---:|---|")
    for t, res in sorted(results.items()):
        for j in res.explained_jumps:
            w(f"| {t} | {j.session_date} | {j.ret:+.2%} | {j.explanation} |")
    w("")

    w("## 4. Per instrument\n")
    cols = ("MISSING_EXPECTED_SESSION", "UNEXPECTED_SESSION", "MISSING_VALUE", "ZERO_VOLUME", "INVALID_OHLC",
            "NONPOSITIVE_PRICE", "LARGE_UNEXPLAINED_JUMP", "SPECIAL_SESSION")
    short = ("missing sess.", "non-session rows", "missing values", "zero vol.", "bad OHLC", "price ≤ 0",
             "unexpl. jumps", "special")
    w("| Instrument | Status | First row | History starts after 2015-01-01 | Rows | Expected sessions | "
      + " | ".join(short) + " | Other codes |")
    w("|---|---|---|---|---:|---:|" + "---:|" * len(cols) + "---|")
    for r in rows:
        t = r["yahoo_ticker"]
        res = results[t]
        c = res.counts()
        other = {k: v for k, v in c.items() if k not in cols}
        late = "yes" if res.first_row and res.first_row > date(2015, 1, 1) else "no"
        w(f"| {t} | {status.get(t, '?')} | {res.first_row} | {late} | {res.n_rows} | {res.n_expected_sessions} | "
          + " | ".join(str(c.get(k, 0)) for k in cols) + f" | {', '.join(f'{k} {v}' for k, v in other.items()) or '—'} |")
    w("")
    w("## 5. Checks from PLANNING §8 covered elsewhere or still open\n")
    w("- **Adjustments** (reconstructed-unadjusted vs split-adjusted ratio): checked in M1d/D43 against official NSE "
      "closes, not repeated here — `docs/data_sources.md` §4–§5, `config/price_level_reconciliation.yaml`.")
    w("- **Execution-price precision:** JSWSTEEL 2022-09-12 differs from the official close by −0.058% (within the "
      "approved 0.5% rule; tracked by the D43 precision monitor, `docs/data_sources.md` §5.6). It is a property of "
      "the D43 execution series, not of this raw download, so none of the 13 anomaly codes applies to it.")
    w("- **Symbol history** (ETERNAL, SHRIRAMFIN, HDFCBANK): not examined (open M1d item).")
    w("- **Engine treatment** of missing sessions, non-session rows and Muhurat sessions: M3 decision (open).")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    sys.exit(main())
