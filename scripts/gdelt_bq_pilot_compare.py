"""M1g / D47 pilot gate (offline): BigQuery July 2020 extract vs the 2020-07-15 raw-file reference (828 records).

Usage (PowerShell, from the project root; after `gdelt_bq_extract.py extract --month 2020-07 --execute`):
    .\\.venv\\Scripts\\python.exe scripts\\gdelt_bq_pilot_compare.py

Compares, for UTC day 2020-07-15, the English-stream records of the pilot extract that the local exact matcher
(atrp.data.news_entities.match_record, config/news.yaml) maps to a research stock with the matched records of the
raw-file feasibility analysis (English *.gkg.csv.zip files only; manifest gdelt_feasibility_20261111T123047IST.json).

Verdict (D47; atrp.data.gdelt_bq.pilot_verdict):
  EXACT_MATCH            the two record sets are equal (828 = 828);
  EXPLAINED_DIFFERENCES  every difference is explained by a rule of EXPLANATION_CATALOGUE, from the evidence recorded
                         for it (raw BigQuery columns vs raw-file columns; C1 only if, for every record matched on
                         both sides, the raw Organizations/Locations/Extras are byte-identical); nothing is
                         explained by guesswork;
Matching on the pilot side uses the raw Locations/Extras/Organizations columns through the same Python code as the
raw files (never the SQL-derived page_title_raw / india, which are compared only as diagnostics).
  FAILED                 any unexplained difference, or any duplicated record id that is in the reference, matched in
                         any of its English-stream pilot copies, or duplicated in the raw files among the compared ids
                         (strict rule, 2026-11-14; never explained by C1) (D47: stop and return to the student).
                         Duplicates matched only in translated copies (outside the English comparison) are diagnostic.
Every pilot row on the day is kept with its own evidence (report "duplicates"); evidence is never overwritten.
Every difference is listed (no truncation) with its evidence. The report also records SHA-256 hashes of every input
(pilot files and manifest, reference files and manifest, raw fetch manifest, comparison code, entity and extraction
configuration), which the gate recomputes. No verdict authorises anything: the student reviews the report
(`gdelt_bq_extract.py pilot-status`) and writes the approval record by hand (docs/data_sources.md §8.6).
Writes a NEW JSON report under data/manifests/. Exit code: 0 = EXACT_MATCH, 2 = EXPLAINED_DIFFERENCES,
3 = FAILED, 1 = refused.
"""
from __future__ import annotations

import hashlib
import io
import json
import sys
import zipfile
from collections import Counter
from pathlib import Path

import pyarrow.parquet as pq

from atrp.common.config import PROJECT_ROOT, file_sha256, load_settings
from atrp.data.constituents import ist_now
from atrp.data.gdelt import GKG_FIELDS, GkgFormatError, record_language_stream, split_line
from atrp.data.gdelt_bq import (ENTITY_CONFIG, FETCH_MANIFEST, PILOT_REFERENCE_RECORDS, RAW_FIELDS, REFERENCE_MANIFEST,
                                VERDICT_EXACT, VERDICT_EXPLAINED, GdeltBqError, PythonPrefilter, assemble_pilot_report,
                                build_prefilter, compare_record_sets, evidence_sha256, load_bq_settings,
                                matcher_inputs, month_state, pilot_duplicates, recorded_hash_matches,
                                write_pilot_report)
from atrp.data.news_entities import EntityMatcher, match_record

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gdelt_bq_extract import _news_cfg  # noqa: E402

PILOT_DAY_DIR = "20200715"
_IDX = {f: i for i, f in enumerate(GKG_FIELDS)}


def _load_reference(mdir: Path) -> tuple[set[str], Counter]:
    man = json.loads((mdir / REFERENCE_MANIFEST).read_text(encoding="utf-8"))
    if not recorded_hash_matches(PROJECT_ROOT / ENTITY_CONFIG, man["filters"]["entity_config_sha256"]):
        raise GdeltBqError("reference was built with a different config/news.yaml; the comparison would be invalid")
    out = next(o for o in man["outputs"] if o["path"].endswith(".parquet"))
    p = PROJECT_ROOT / out["path"]
    if file_sha256(p) != out["sha256"]:
        raise GdeltBqError(f"reference SHA-256 mismatch: {p}")
    t = pq.read_table(p, columns=["day", "record_id", "ticker"]).to_pylist()
    rows = [r for r in t if r["day"] == PILOT_DAY_DIR]
    ids = {r["record_id"] for r in rows}
    declared = next(d["matched_records"] for d in man["days"] if d["day_utc"] == PILOT_DAY_DIR)
    if not len(ids) == declared == PILOT_REFERENCE_RECORDS:
        raise GdeltBqError(f"reference inconsistent: {len(ids)} ids, manifest {declared}, "
                           f"expected {PILOT_REFERENCE_RECORDS}")
    return ids, Counter(r["ticker"] for r in rows)


def _raw_lookup(mdir: Path, wanted: set[str], matcher, india_code) -> tuple[dict, int, Counter]:
    """Raw-file view of the wanted record ids (SHA-256 verified files): the raw columns and the matcher inputs derived
    from them by the same code as for the BigQuery rows (gdelt_bq.matcher_inputs). Also returns the number of raw rows
    per wanted id; for a duplicated id the first row's view is kept and the duplicate makes the verdict FAILED."""
    fetch = json.loads((mdir / FETCH_MANIFEST).read_text(encoding="utf-8"))
    files = [f for f in fetch["files"] if Path(f["path"]).parent.name == PILOT_DAY_DIR]
    if len(files) != 96:
        raise GdeltBqError(f"expected 96 raw files for {PILOT_DAY_DIR}, found {len(files)}")
    found, english, counts = {}, 0, Counter()
    for f in files:
        data = (PROJECT_ROOT / f["path"]).read_bytes()
        if hashlib.sha256(data).hexdigest() != f["sha256"]:
            raise GdeltBqError(f"raw SHA-256 mismatch {f['path']}")
        with zipfile.ZipFile(io.BytesIO(data)) as zf, zf.open(zf.namelist()[0]) as fh:
            for line in io.TextIOWrapper(fh, encoding="utf-8", errors="replace"):
                try:
                    x = split_line(line)
                except GkgFormatError:
                    continue
                rid = x[_IDX["GKGRECORDID"]]
                english += record_language_stream(rid) == "english"
                if rid not in wanted:
                    continue
                counts[rid] += 1
                if rid in found:                            # never overwrite: the first row's view is kept
                    continue
                fields = {"Organizations": x[_IDX["V1Organizations"]], "Locations": x[_IDX["V1Locations"]],
                          "Extras": x[_IDX["V2ExtrasXML"]]}
                inp = matcher_inputs(fields, india_code)
                m = match_record(matcher, inp["title"], tuple(inp["organizations"]), india=inp["india"])
                found[rid] = {"in_raw": True, "raw_date": x[_IDX["DATE"]], "file_fields": fields,
                              **{f"raw_{k}": v for k, v in inp.items()}, "raw_local_match": sorted(m)}
    return found, english, counts


def main() -> int:
    s = load_settings()
    bq = load_bq_settings()
    cfg = _news_cfg(s)
    pf = build_prefilter(cfg)
    pyf = PythonPrefilter(pf)
    matcher = EntityMatcher(cfg)
    mdir = s.paths.manifests_dir
    try:
        man = month_state(bq, mdir, bq.pilot_month, pf.sha256())
        if man is None:
            raise GdeltBqError(f"pilot month {bq.pilot_month} not extracted yet")
        ref_ids, ref_stock = _load_reference(mdir)
        rows = pq.read_table(PROJECT_ROOT / man["files"][0]["path"]).to_pylist()
        day = [r for r in rows if str(r["DATE"]).startswith(PILOT_DAY_DIR)]
        streams = Counter(record_language_stream(r["GKGRECORDID"]) for r in day)
        pilot_ids, pilot_stock, matched_other_stream, pilot_view = set(), Counter(), Counter(), {}
        pilot_occurrences: dict[str, list[dict]] = {}     # every row's evidence per record id (duplicates kept)
        sql_mismatch = Counter()
        for r in day:
            fields = {k: r[k] for k in RAW_FIELDS}       # raw BigQuery columns, never the SQL-derived ones
            inp = matcher_inputs(fields, pf.india_code)
            # diagnostics only: does our SQL derive the same title / India flag as the Python code?
            sql_mismatch["title"] += r["page_title_raw"] != pyf.extract_title(r["Extras"])
            sql_mismatch["india"] += bool(r["india"]) != inp["india"]
            m = match_record(matcher, inp["title"], tuple(inp["organizations"]), india=inp["india"])
            rid = r["GKGRECORDID"]
            stream = record_language_stream(rid)
            view = {"stream": stream, "DATE": r["DATE"], "bq_fields": fields,
                    **{f"pilot_{k}": v for k, v in inp.items()}, "pilot_local_match": sorted(m)}
            pilot_occurrences.setdefault(rid, []).append(view)
            pilot_view.setdefault(rid, view)                # never overwritten; all copies are in pilot_occurrences
            if not m:
                continue
            if stream == "english":
                if rid not in pilot_ids:
                    pilot_stock.update(list(m))             # tickers (keys), one count per record
                pilot_ids.add(rid)
            else:
                matched_other_stream[stream] += 1           # A5: translated (and any unknown form) counted apart
        cmp = compare_record_sets(pilot_ids, ref_ids)
        diff_ids = set(cmp["only_pilot"]) | set(cmp["only_reference"])
        both_ids = pilot_ids & ref_ids
        raw_view, raw_english, raw_counts = _raw_lookup(mdir, diff_ids | both_ids, matcher, pf.india_code)
        duplicates = pilot_duplicates(pilot_occurrences, ref_ids, raw_counts)
        checked = [rid for rid in both_ids if rid in raw_view]
        raw_equivalence = {"checked": len(checked), "identical": {
            k: sum(pilot_view[rid]["bq_fields"][k] == raw_view[rid]["file_fields"][k] for rid in checked)
            for k in RAW_FIELDS}}
        differences = [{"record_id": rid, "side": "only_pilot" if rid in cmp["only_pilot"] else "only_reference",
                        "in_pilot_extract": rid in pilot_view, **pilot_view.get(rid, {}),
                        **raw_view.get(rid, {"in_raw": False}),
                        "pilot_occurrences": len(pilot_occurrences.get(rid, [])),
                        "raw_occurrences": raw_counts.get(rid, 0)} for rid in sorted(diff_ids)]
        stock_diff = {t: {"pilot": pilot_stock.get(t, 0), "reference": ref_stock.get(t, 0)}
                      for t in sorted(set(pilot_stock) | set(ref_stock)) if pilot_stock.get(t, 0) != ref_stock.get(t, 0)}
        details = {"pilot_rows_on_day": len(day), "pilot_language_streams_on_day": dict(streams),
                   "matched_non_english_on_day": dict(matched_other_stream), "raw_english_records_on_day": raw_english,
                   "sql_derivation_mismatches": dict(sql_mismatch), "per_stock_differences": stock_diff,
                   "pilot_month_stats": man["stats"], "pilot_job": man["retrieval"]["job"],
                   "pilot_bytes_billed": man["retrieval"]["job"]["bytes_billed"]}
        stamp = ist_now().strftime("%Y%m%dT%H%M%S")
        report = assemble_pilot_report(bq, mdir, man["dataset_id"], cmp, differences, raw_equivalence, pf.india_code,
                                       details, stamp, ist_now().isoformat(), duplicates=duplicates)
        out = write_pilot_report(report, mdir)
    except GdeltBqError as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 1
    verdict = report["verdict"]
    print(f"{verdict}: pilot {cmp['pilot']} vs reference {cmp['reference']} (both {cmp['both']}; "
          f"only pilot {len(cmp['only_pilot'])}; only reference {len(cmp['only_reference'])}; "
          f"unexplained {report['unexplained']})")
    print(f"day rows {len(day):,}; streams {dict(streams)}; matched non-English {dict(matched_other_stream)}; "
          f"per-stock differences {len(stock_diff)}")
    print(f"duplicate record ids on the day: pilot {len(duplicates['pilot'])}, raw (compared ids) "
          f"{len(duplicates['raw'])}; blocking {len(duplicates['blocking'])} {duplicates['blocking'][:10]}")
    print(f"month partition lag (days): {man['stats']['partition_lag_days']}")
    eq = report["raw_field_equivalence"]
    print(f"raw-column equivalence: checked {eq['checked']}, identical {eq['identical']}; SQL-derivation mismatches "
          f"(diagnostic) {dict(sql_mismatch)}")
    print(f"report -> {out}\nreport sha256 {evidence_sha256(out)}")
    print("Nothing is authorised. Review with `gdelt_bq_extract.py pilot-status` (docs/data_sources.md §8.6).")
    return 0 if verdict == VERDICT_EXACT else 2 if verdict == VERDICT_EXPLAINED else 3


if __name__ == "__main__":
    raise SystemExit(main())
