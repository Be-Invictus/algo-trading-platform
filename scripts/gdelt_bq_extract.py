"""M1g / D47 (A4): GDELT GKG monthly extraction through the BigQuery sandbox.

Usage (PowerShell, from the project root):
    .\\.venv\\Scripts\\python.exe scripts\\gdelt_bq_extract.py sql --month 2020-07         # offline: print the SQL + SHA-256
    .\\.venv\\Scripts\\python.exe scripts\\gdelt_bq_extract.py status                      # offline: done months, bytes billed
    .\\.venv\\Scripts\\python.exe scripts\\gdelt_bq_extract.py pilot-status                # offline: D47 gate state, report
                                                                                         #   hash, approval template
    .\\.venv\\Scripts\\python.exe scripts\\gdelt_bq_extract.py auth                        # one-time browser login
    .\\.venv\\Scripts\\python.exe scripts\\gdelt_bq_extract.py dry-run --month 2020-07     # free estimate, nothing executed
    .\\.venv\\Scripts\\python.exe scripts\\gdelt_bq_extract.py extract --month 2020-07 --execute   # the D47 pilot
    .\\.venv\\Scripts\\python.exe scripts\\gdelt_bq_extract.py extract --all --execute      # REFUSED unless authorised

Environment (.env, git-ignored; names in .env.example):
    GDELT_BQ_PROJECT          Google Cloud project ID of the BigQuery sandbox (no billing)
    GDELT_BQ_CLIENT_SECRETS   path to the OAuth "Desktop app" client JSON, OUTSIDE the project folder
The login token is cached outside the project (%LOCALAPPDATA%\\atrp\\gdelt_bq_token.json).

Safety: without --execute nothing is run; every executed month is dry-run first and checked against the per-query
and cumulative byte caps (config/gdelt_bigquery.yaml). D47 gate (atrp.data.gdelt_bq.authorise_execution), checked
for every target month before any login or BigQuery call: only the pilot month may be dry-run or extracted until the
gate state is 'authorised' (pilot extracted; comparison report with matching evidence hashes and verdict
EXACT_MATCH or EXPLAINED_DIFFERENCES; the student's hand-written approval record bound to that report's SHA-256,
accepting any explained differences and authorising full extraction; full_extraction_authorised true). This applies
to --month and --all alike. Done months are skipped (resumable). See docs/data_sources.md §8.6.
"""
from __future__ import annotations

import argparse
import importlib.metadata as md
import json
import os
import sys
from pathlib import Path

from atrp.common.config import PROJECT_ROOT, load_settings
from atrp.data.constituents import ist_now
from atrp.data.gdelt_bq import (APPROVAL_FILE_NAME, GdeltBqError, GoogleBigQueryRunner, approval_path,
                                authorise_execution, build_prefilter, build_sql, cumulative_billed,
                                extract_month, find_month, pilot_gate_status, load_bq_settings, load_user_credentials, month_chunks,
                                month_state, read_job_log, sha256_text)
from atrp.data.news_entities import load_news_config
from atrp.data.universe import exclusion_map, load_exclusions, load_order_file

NEWS_CONFIG = PROJECT_ROOT / "config" / "news.yaml"
ROOT = PROJECT_ROOT          # evidence root for the D47 gate (tests point this at a temporary project)


def _news_cfg(s):
    order = load_order_file(s.universe_reduction.order_file, expected_seed=s.seeds["global"],
                            expected_size=s.universe.expected_constituents)
    excluded = exclusion_map(load_exclusions(PROJECT_ROOT / "config" / "universe_exclusions.yaml", order.isins))
    research = {e.yahoo_ticker for e in order.entries if e.isin not in excluded}
    return load_news_config(NEWS_CONFIG, research_tickers=research)


def _env(name: str) -> str:
    try:
        from dotenv import load_dotenv
        load_dotenv(PROJECT_ROOT / ".env")
    except ImportError:
        pass
    v = os.environ.get(name, "").strip()
    if not v:
        raise GdeltBqError(f"{name} is not set (add it to .env; see .env.example)")
    return v


def _runner(permit) -> GoogleBigQueryRunner:
    creds = load_user_credentials(Path(_env("GDELT_BQ_CLIENT_SECRETS")), permit)
    return GoogleBigQueryRunner(_env("GDELT_BQ_PROJECT"), creds, permit)


APPROVAL_TEMPLATE = """\
# D47 pilot approval record — WRITTEN BY THE STUDENT BY HAND after reviewing the report below. Nothing writes it
# automatically. Save as config/{name}. Both decisions start as false; set them deliberately.
report_dataset_id: {report}
report_sha256: {sha}
report_verdict: {verdict}
accept_explained_differences: false   # true only for EXPLAINED_DIFFERENCES, after checking every explanation
authorise_full_extraction: false      # true only to authorise extraction of the full window
approved_by: ""                       # your name
approved_on: YYYY-MM-DD
note: ""
"""


def _pilot_status(bq, mdir, pf) -> int:
    st = pilot_gate_status(bq, mdir, pf.sha256(), ROOT)
    print(f"D47 gate state: {st['state']} — {st['detail']}")
    print(f"full_extraction_authorised (config): {bq.full_extraction_authorised}; approval record: "
          f"{approval_path(bq)} ({'present' if approval_path(bq).exists() else 'absent'})")
    if st["report"]:
        rep = json.loads((mdir / f"{st['report']}.json").read_text(encoding="utf-8"))
        c = rep.get("comparison", {})
        print(f"report {st['report']}  sha256 {st['report_sha256']}  verdict {st['verdict']}")
        print(f"pilot {c.get('pilot')} / reference {c.get('reference')} / both {c.get('both')}; differences "
              f"{len(rep.get('differences', []))}, unexplained {rep.get('unexplained')}")
        eq = rep.get("raw_field_equivalence") or {}
        print(f"raw-column equivalence on records matched by both: checked {eq.get('checked')}, identical "
              f"{eq.get('identical')} (C1 usable only if all equal 'checked')")
        print(f"SQL-derived vs Python-derived mismatches (diagnostic): "
              f"{(rep.get('details') or {}).get('sql_derivation_mismatches')}")
        for d in rep.get("differences", [])[:50]:
            e = d.get("explanation")
            print(f"  {d.get('record_id')} {d.get('side')}: " + (f"{e['code']} — {e['text']}" if e else "UNEXPLAINED"))
        if st["state"] in ("exact_match_pending_review", "explained_differences_pending_review"):
            print("\nTemplate (printed only; review the report file in full before writing it by hand):\n")
            print(APPROVAL_TEMPLATE.format(name=APPROVAL_FILE_NAME, report=st["report"], sha=st["report_sha256"],
                                           verdict=st["verdict"]))
    return 0


def _versions() -> dict:
    out = {}
    for p in ("google-cloud-bigquery", "google-auth", "google-auth-oauthlib", "pyarrow"):
        try:
            out[p] = md.version(p)
        except md.PackageNotFoundError:
            out[p] = None
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["sql", "status", "pilot-status", "auth", "dry-run", "extract"])
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--month", help="YYYY-MM inside the window")
    g.add_argument("--all", action="store_true", help="every month of the window, in order")
    ap.add_argument("--execute", action="store_true", help="actually run the query (extract only)")
    a = ap.parse_args(argv)

    s = load_settings()
    bq = load_bq_settings()
    cfg = _news_cfg(s)
    pf = build_prefilter(cfg)
    months = month_chunks(bq.window_start, bq.window_end)
    try:
        if a.command == "sql":
            m = find_month(bq, a.month or bq.pilot_month)
            sql = build_sql(bq, m, pf)
            print(sql)
            print(f"-- sql_sha256 {sha256_text(sql)}  prefilter_sha256 {pf.sha256()}")
            return 0
        if a.command == "status":
            log = read_job_log(bq.job_log)
            done = [m.label for m in months if month_state(bq, s.paths.manifests_dir, m.label, pf.sha256())]
            print(f"window {bq.window_start}..{bq.window_end}: {len(months)} months; done {len(done)}: {done}")
            completed = sum(e.get("event") in (None, "completed") for e in log)
            pending = sum(e.get("event") == "submitted" for e in log) - sum(e.get("event") == "completed" for e in log)
            print(f"completed jobs {completed}; submitted without completion {pending}; cumulative billed "
                  f"(conservative) {cumulative_billed(log):,} bytes "
                  f"(cap {bq.cumulative_max_bytes:,}); full_extraction_authorised={bq.full_extraction_authorised}")
            return 0
        if a.command == "pilot-status":
            return _pilot_status(bq, s.paths.manifests_dir, pf)
        if a.command == "auth":
            permit = authorise_execution(bq, [find_month(bq, bq.pilot_month)], cfg, s.paths.manifests_dir, ROOT)
            load_user_credentials(Path(_env("GDELT_BQ_CLIENT_SECRETS")), permit)
            print("login ok; token cached outside the project")
            return 0

        if a.all:
            if a.command == "extract" and not bq.full_extraction_authorised:
                raise GdeltBqError("REFUSED: full extraction is not authorised (D47 gate: pilot comparison must be "
                                   "reviewed by the student and full_extraction_authorised set to true)")
            if a.command == "extract" and not month_state(bq, s.paths.manifests_dir, bq.pilot_month, pf.sha256()):
                raise GdeltBqError(f"REFUSED: the pilot month {bq.pilot_month} has not been extracted")
            targets = months
        else:
            targets = [find_month(bq, a.month or bq.pilot_month)]
        # D47 gate before any login or BigQuery call (dry run included); the permit binds the exact SQL of `targets`.
        permit = authorise_execution(bq, targets, cfg, s.paths.manifests_dir, ROOT)
        if a.command == "extract" and not a.execute:
            print("NOTE: no --execute given: dry run only, nothing will be executed")
        runner = _runner(permit)
        execute = a.command == "extract" and a.execute
        for m in targets:
            stamp = ist_now().strftime("%Y%m%dT%H%M%S")
            r = extract_month(bq, m, runner=runner, news_cfg=cfg, news_config_path=NEWS_CONFIG,
                              manifests_dir=s.paths.manifests_dir, execute=execute, stamp=stamp,
                              created_at=ist_now().isoformat(), package_versions=_versions(), root=ROOT)
            est = f"{r.dry_run_bytes/1e9:.2f} GB" if r.dry_run_bytes is not None else "-"
            print(f"{m.label}: {r.status}; dry run {est}; billed before {r.cumulative_billed_before/1e9:.2f} GB"
                  + (f"; rows {r.stats['rows']:,}; manifest {r.manifest.name}" if r.stats else ""))
        return 0
    except GdeltBqError as exc:
        print(f"REFUSED/FAILED: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
