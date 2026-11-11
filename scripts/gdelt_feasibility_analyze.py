"""M1g feasibility analysis (offline; imported by scripts/gdelt_feasibility.py analyze).

For each sample day: verify every fetched file against the fetch manifest (SHA-256), parse all GKG 2.1 records,
and measure: records, malformed lines, India-located records, records with a usable <PAGE_TITLE>, whether
V2.1DATE equals the file's batch time, constituent matches (strong anywhere; weak only with an India location)
in the page title and in exact GKG organization names, per-stock counts, bytes and processing time.
Writes NEW files only: matches Parquet, a 50-match precision sample CSV for the student to label (seeded), and
a JSON manifest (PLANNING §8.2). Precision is NOT computed here: it needs the student's manual labels.
"""
from __future__ import annotations

import csv
import hashlib
import json
import random
import time
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd

from atrp.common.config import PROJECT_ROOT, file_sha256, load_settings
from atrp.data.constituents import ist_now
from atrp.data.gdelt import GkgFormatError, iter_zip
from atrp.data.news_entities import EntityMatcher, load_news_config
from atrp.data.universe import exclusion_map, load_exclusions, load_order_file

NEWS_CONFIG = PROJECT_ROOT / "config" / "news.yaml"
PERIOD_START, PERIOD_END = date(2015, 2, 19), date(2026, 11, 9)     # GKG 2.1 start (codebook date) .. study data end
PRECISION_SAMPLE = 50


def _latest_fetch_manifest(s) -> dict:
    ms = sorted(s.paths.manifests_dir.glob("gdelt_feasibility_fetch_*IST.json"))
    if not ms:
        raise SystemExit("REFUSED: no fetch manifest; run 'fetch' first")
    return json.loads(ms[-1].read_text(encoding="utf-8"))


def analyze() -> int:
    s = load_settings()
    order = load_order_file(s.universe_reduction.order_file, expected_seed=s.seeds["global"],
                            expected_size=s.universe.expected_constituents)
    excluded = exclusion_map(load_exclusions(PROJECT_ROOT / "config" / "universe_exclusions.yaml", order.isins))
    research = {e.yahoo_ticker for e in order.entries if e.isin not in excluded}
    cfg = load_news_config(NEWS_CONFIG, research_tickers=research)
    matcher = EntityMatcher(cfg)
    fetch = _latest_fetch_manifest(s)
    if fetch["files_ok"] != fetch["files_expected"]:
        raise SystemExit(f"REFUSED: fetch incomplete ({fetch['files_ok']}/{fetch['files_expected']})")
    by_day = defaultdict(list)
    for f in fetch["files"]:
        by_day[Path(f["path"]).parent.name].append(f)

    stamp = ist_now().strftime("%Y%m%dT%H%M%S")
    out_dir = s.paths.processed_dir / "news" / "gdelt_feasibility"
    out_dir.mkdir(parents=True, exist_ok=True)
    rows, days = [], []
    for day in sorted(by_day):
        t0 = time.perf_counter()
        c = Counter()
        per_stock = Counter()
        for f in sorted(by_day[day], key=lambda x: x["path"]):
            p = PROJECT_ROOT / f["path"]
            data = p.read_bytes()
            if hashlib.sha256(data).hexdigest() != f["sha256"]:
                raise SystemExit(f"REFUSED: SHA-256 mismatch {p}")
            batch = datetime.strptime(p.name[:14], "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
            c["bytes"] += len(data)
            for rec in iter_zip(data):
                if isinstance(rec, GkgFormatError):
                    c["malformed"] += 1
                    continue
                c["records"] += 1
                india = cfg.india_code in rec.location_countries
                c["india"] += india
                c["title"] += rec.title is not None
                c["title_india"] += india and rec.title is not None
                c["date_eq_batch"] += rec.date_utc == batch
                found = {}
                for m in matcher.find(rec.title or "", india=india):
                    found.setdefault(m.ticker, (m.alias, m.strength, "title"))
                for org in rec.organizations:
                    m = matcher.match_org(org, india=india)
                    if m:
                        found.setdefault(m.ticker, (m.alias, m.strength, "organization"))
                if found:
                    c["matched_records"] += 1
                    c["matched_with_title"] += rec.title is not None
                for t, (alias, strength, field) in found.items():
                    per_stock[t] += 1
                    c[f"pairs_{strength}"] += 1
                    rows.append({"day": day, "record_id": rec.record_id, "date_utc": rec.date_utc.isoformat(),
                                 "source": rec.source, "url": rec.url, "title": rec.title, "ticker": t,
                                 "alias": alias, "strength": strength, "field": field, "india": india})
        secs = time.perf_counter() - t0
        days.append({"day_utc": day, "files": len(by_day[day]), "bytes": c["bytes"], "records": c["records"],
                     "malformed_lines": c["malformed"], "india_records": c["india"], "records_with_title": c["title"],
                     "india_records_with_title": c["title_india"], "date_equals_batch_time": c["date_eq_batch"],
                     "matched_records": c["matched_records"], "matched_records_with_title": c["matched_with_title"],
                     "match_pairs_strong": c["pairs_strong"], "match_pairs_weak": c["pairs_weak"],
                     "stocks_with_matches": len(per_stock), "per_stock": dict(sorted(per_stock.items())),
                     "processing_seconds": round(secs, 1)})
        d = days[-1]
        print(f"{day}: {d['files']} files {d['bytes']/1e6:.0f} MB, records {d['records']:,} (malformed {d['malformed_lines']}), "
              f"India {d['india_records']:,}, with title {d['records_with_title']:,} "
              f"({d['records_with_title']/max(d['records'],1):.1%}); DATE==batch {d['date_equals_batch_time']:,}; "
              f"matched records {d['matched_records']:,} ({d['matched_records_with_title']:,} with title); "
              f"pairs strong {d['match_pairs_strong']}, weak {d['match_pairs_weak']}; stocks {d['stocks_with_matches']}/49; "
              f"{d['processing_seconds']} s")

    mdf = pd.DataFrame(rows)
    mpath = out_dir / f"matches_{stamp}IST.parquet"
    with open(mpath, "xb") as fh:
        mdf.to_parquet(fh, index=False)
    # precision sample for the student's manual labelling (seeded; one row per record-ticker pair)
    rng = random.Random(s.seeds["global"])
    sample = rng.sample(rows, min(PRECISION_SAMPLE, len(rows)))
    spath = out_dir / f"precision_sample_{stamp}IST.csv"
    with open(spath, "x", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["n", "day", "ticker", "alias", "strength", "field", "india", "title", "url",
                    "correct_y_n (student)", "note (student)"])
        for i, r in enumerate(sample, 1):
            w.writerow([i, r["day"], r["ticker"], r["alias"], r["strength"], r["field"], r["india"],
                        r["title"] or "", r["url"], "", ""])

    n_days = (PERIOD_END - PERIOD_START).days + 1
    mean_bytes = sum(d["bytes"] for d in days) / len(days)
    mean_secs = sum(d["processing_seconds"] for d in days) / len(days)
    fetch_secs = fetch.get("wall_seconds")
    extrap = {"period": f"{PERIOD_START}..{PERIOD_END}", "days": n_days,
              "zipped_bytes_full_period_estimate": round(mean_bytes * n_days),
              "processing_hours_full_period_estimate": round(mean_secs * n_days / 3600, 1),
              "download_hours_full_period_estimate": (round(fetch_secs / len(days) * n_days / 3600, 1)
                                                      if fetch_secs else None),
              "basis": "mean of the 3 sample days; a 3-day sample, not a measurement of the period"}
    man = {"dataset_id": f"gdelt_feasibility_{stamp}IST", "source_name": "GDELT 2.0 GKG 2.1", "kind": "news",
           "retrieval_urls": [f["url"] for f in fetch["files"]], "retrieved_at": fetch["finished_at"],
           "licence_terms": cfg.source["terms"], "licence_verified": True,
           "timestamp_semantics": cfg.source["timestamp_semantics"],
           "filters": {"sample_days_utc": sorted(by_day), "india_location_country_code": cfg.india_code,
                       "entity_config": "config/news.yaml", "entity_config_sha256": file_sha256(NEWS_CONFIG)},
           "files": [{"path": f["path"], "sha256": f["sha256"]} for f in fetch["files"]],
           "outputs": [{"path": mpath.relative_to(PROJECT_ROOT).as_posix(), "sha256": file_sha256(mpath), "rows": len(mdf)},
                       {"path": spath.relative_to(PROJECT_ROOT).as_posix(), "sha256": file_sha256(spath),
                        "rows": len(sample)}],
           "coverage_start": min(by_day), "coverage_end": max(by_day), "days": days, "extrapolation": extrap,
           "limitations": "3 sample days only; GKG is not exclusively financial; entity precision not yet measured "
                          "(student labels the precision sample); weak aliases counted only with an India location",
           "created_at": ist_now().isoformat()}
    p = s.paths.manifests_dir / f"{man['dataset_id']}.json"
    with open(p, "x", encoding="utf-8") as fh:
        json.dump(man, fh, indent=1)
    print(f"extrapolation ({n_days} days): {extrap['zipped_bytes_full_period_estimate']/1e12:.2f} TB zipped, "
          f"processing {extrap['processing_hours_full_period_estimate']} h, download {extrap['download_hours_full_period_estimate']} h")
    print(f"matches {len(mdf)} -> {mpath}\nprecision sample {len(sample)} -> {spath}\nmanifest -> {p}")
    return 0
