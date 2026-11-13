"""D47 pilot comparison end to end, offline, on the REAL 2020-07-15 raw GDELT files (git-ignored, SHA-verified).

A stand-in "BigQuery" pilot extract is built from the raw records that pass the Python emulation of the SQL
pre-filter, with the raw Organizations/Locations/Extras columns, and stored through the real extract_month (fake
runner, temporary output and manifests). The real scripts/gdelt_bq_pilot_compare.py then runs against it.
Expected: EXACT_MATCH with 828 = 828 and identical raw columns; with one record's raw title altered so that it no longer
matches, EXPLAINED_DIFFERENCES via C1. Skipped if the raw files are not present. Nothing touches the network and nothing
is written to the live project folders.
"""
from __future__ import annotations

import io
import json
import shutil
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pyarrow as pa
import pytest
import yaml

from atrp.common.config import PROJECT_ROOT
from atrp.data.gdelt import GKG_FIELDS, GkgFormatError, clean_title, location_countries, parse_organizations, split_line
from atrp.data.gdelt_bq import (FETCH_MANIFEST, OUTPUT_COLUMNS, REFERENCE_MANIFEST, VERDICT_EXACT, VERDICT_EXPLAINED,
                                EnforcingRunner, JobInfo, PythonPrefilter, authorise_execution, build_prefilter,
                                extract_month, find_month, load_bq_settings)
from atrp.data.news_entities import EntityMatcher, load_news_config, match_record

MDIR = PROJECT_ROOT / "data" / "manifests"
IDX = {f: i for i, f in enumerate(GKG_FIELDS)}
CFG = load_news_config(PROJECT_ROOT / "config" / "news.yaml")


class TableRunner(EnforcingRunner):
    def __init__(self, permit, result):
        super().__init__(permit)
        self.result = result

    def _raw_dry_run(self, sql):
        return 4_000_000_000

    def _raw_execute(self, sql, cap):
        return JobInfo("job_offline", "US", "DONE", 4_000_000_000, 4_000_000_000, False, None, None, None)

    def _raw_fetch(self, job):
        return self.result


@pytest.fixture(scope="module")
def raw_rows():
    fetch = MDIR / FETCH_MANIFEST
    if not fetch.exists() or not (MDIR / REFERENCE_MANIFEST).exists():
        pytest.skip("raw GDELT feasibility files not present")
    files = [f for f in json.loads(fetch.read_text(encoding="utf-8"))["files"] if Path(f["path"]).parent.name == "20200715"]
    if len(files) != 96 or not all((PROJECT_ROOT / f["path"]).exists() for f in files):
        pytest.skip("raw files for 2020-07-15 incomplete")
    pyf, matcher = PythonPrefilter(build_prefilter(CFG)), EntityMatcher(CFG)
    rows, title_only = [], []
    for f in files:
        with zipfile.ZipFile(PROJECT_ROOT / f["path"]) as zf, zf.open(zf.namelist()[0]) as fh:
            for line in io.TextIOWrapper(fh, encoding="utf-8", errors="replace"):
                try:
                    x = split_line(line)
                except GkgFormatError:
                    continue
                india = CFG.india_code in location_countries(x[IDX["V1Locations"]])
                raw_title = pyf.extract_title(x[IDX["V2ExtrasXML"]])
                if not pyf.passes(raw_title, x[IDX["V1Organizations"]], india):
                    continue                                    # what the SQL pre-filter would not return
                rid = x[IDX["GKGRECORDID"]]
                rows.append([rid, int(x[IDX["DATE"]]), x[IDX["SourceCommonName"]], x[IDX["DocumentIdentifier"]],
                             x[IDX["V1Organizations"]], raw_title, india, datetime(2020, 7, 15, tzinfo=timezone.utc),
                             x[IDX["V1Locations"]], x[IDX["V2ExtrasXML"]]])
                orgs = parse_organizations(x[IDX["V1Organizations"]])
                if (rid.split("-")[1].isdigit() and match_record(matcher, clean_title(raw_title), (), india=india)
                        and not match_record(matcher, None, orgs, india=india)):
                    title_only.append(rid)
    return rows, title_only


def to_table(rows):
    types = [pa.string(), pa.int64(), pa.string(), pa.string(), pa.string(), pa.string(), pa.bool_(),
             pa.timestamp("us", tz="UTC"), pa.string(), pa.string()]
    return pa.table([pa.array([r[i] for r in rows], type=t) for i, t in enumerate(types)], names=list(OUTPUT_COLUMNS))


def run_compare(tmp_path, monkeypatch, rows):
    mdir, out = tmp_path / "manifests", tmp_path / "out"
    mdir.mkdir()
    for name in (REFERENCE_MANIFEST, FETCH_MANIFEST):
        shutil.copy(MDIR / name, mdir / name)
    raw = yaml.safe_load((PROJECT_ROOT / "config" / "gdelt_bigquery.yaml").read_text(encoding="utf-8"))
    raw.update(output_dir="out", job_log="manifests/jobs.jsonl")
    (tmp_path / "gdelt_bigquery.yaml").write_text(yaml.safe_dump(raw), encoding="utf-8")
    s = load_bq_settings(tmp_path / "gdelt_bigquery.yaml", root=tmp_path)
    permit = authorise_execution(s, [find_month(s, "2020-07")], CFG, mdir)
    extract_month(s, find_month(s, "2020-07"), runner=TableRunner(permit, to_table(rows)), news_cfg=CFG,
                  news_config_path=PROJECT_ROOT / "config" / "news.yaml", manifests_dir=mdir, execute=True,
                  stamp="20261113T000000", created_at="2026-11-13T00:00:00+05:30")
    sys.path.insert(0, str(PROJECT_ROOT / "scripts"))
    import gdelt_bq_pilot_compare as cmp_script
    monkeypatch.setattr(cmp_script, "load_settings", lambda: SimpleNamespace(paths=SimpleNamespace(manifests_dir=mdir)))
    monkeypatch.setattr(cmp_script, "load_bq_settings", lambda: s)
    monkeypatch.setattr(cmp_script, "_news_cfg", lambda _s: CFG)
    code = cmp_script.main()
    reports = sorted(mdir.glob("gdelt_bq_pilot_compare_*IST.json"))
    assert len(reports) == 1 and out.exists()
    return code, json.loads(reports[0].read_text(encoding="utf-8"))


def test_pilot_compare_exact_match_on_real_raw_records(tmp_path, monkeypatch, raw_rows):
    rows, _ = raw_rows
    code, rep = run_compare(tmp_path, monkeypatch, rows)
    assert code == 0 and rep["verdict"] == VERDICT_EXACT
    c = rep["comparison"]
    assert c["pilot"] == c["reference"] == c["both"] == 828 and rep["differences"] == []
    eq = rep["raw_field_equivalence"]
    assert eq["checked"] == 828 and all(v == 828 for v in eq["identical"].values())
    assert rep["details"]["sql_derivation_mismatches"] == {"title": 0, "india": 0}
    assert set(rep["evidence"]) >= {"pilot_files", "reference_files", "comparison_code", "entity_config"}
    # The stand-in holds only the rows that pass the pre-filter emulation (828, one per id). The 84 duplicated ids of
    # the raw day do not pass it, so they never reach this extract: this test does NOT exercise them. It checks that
    # a clean extract reports no duplicate at all, and that none of the 828 compared ids is duplicated in the raw files.
    assert rep["details"]["pilot_rows_on_day"] == 828
    assert rep["duplicates"] == {"pilot": {}, "raw": {}, "blocking": []}


def test_pilot_compare_reports_unmatched_duplicate_as_diagnostic(tmp_path, monkeypatch, raw_rows):
    """A SYNTHETIC record (not from GDELT) that matches no stock and is not in the reference, present twice: listed
    under duplicates with both copies, not blocking; the verdict stays EXACT_MATCH."""
    rows, _ = raw_rows
    rid, extras = "20200715120000-999999999", "<PAGE_TITLE>zzqx unrelated</PAGE_TITLE>"
    fake = [rid, 20200715120000, "example.invalid", "https://example.invalid/a", "", "zzqx unrelated", False,
            datetime(2020, 7, 15, tzinfo=timezone.utc), "", extras]
    code, rep = run_compare(tmp_path, monkeypatch, list(rows) + [list(fake), list(fake)])
    assert code == 0 and rep["verdict"] == VERDICT_EXACT and rep["comparison"]["pilot"] == 828
    dup = rep["duplicates"]
    assert list(dup["pilot"]) == [rid] and dup["blocking"] == [] and dup["raw"] == {}
    e = dup["pilot"][rid]
    assert e["count"] == 2 and e["in_reference"] is False and len(e["occurrences"]) == 2
    assert [o["pilot_local_match"] for o in e["occurrences"]] == [[], []]


def test_pilot_compare_fails_on_a_duplicated_reference_record(tmp_path, monkeypatch, raw_rows):
    """A second, identical copy of one matched reference record: the id sets are still equal (828 = 828), but the
    strict duplicate rule makes the comparison FAILED (exit code 3), with both copies kept as evidence."""
    rows, title_only = raw_rows
    target = title_only[0]
    rows = list(rows) + [list(next(r for r in rows if r[0] == target))]
    code, rep = run_compare(tmp_path, monkeypatch, rows)
    c = rep["comparison"]
    assert c["pilot"] == c["reference"] == c["both"] == 828 and c["equal"] is True
    assert code == 3 and rep["verdict"] == "FAILED" and rep["duplicates"]["blocking"] == [target]
    e = rep["duplicates"]["pilot"][target]
    assert e["count"] == 2 and e["in_reference"] is True and len(e["occurrences"]) == 2


def test_pilot_compare_explains_a_raw_content_difference(tmp_path, monkeypatch, raw_rows):
    rows, title_only = raw_rows
    target = title_only[0]
    rows = [list(r) for r in rows]
    for r in rows:
        if r[0] == target:                                      # raw BigQuery title differs from the raw file's
            r[9] = r[9].replace("<PAGE_TITLE>", "<PAGE_TITLE>zzqx ", 1).split("<PAGE_TITLE>")[0] + \
                "<PAGE_TITLE>zzqx unrelated</PAGE_TITLE>" + r[9].split("</PAGE_TITLE>", 1)[1]
    code, rep = run_compare(tmp_path, monkeypatch, rows)
    assert code == 2 and rep["verdict"] == VERDICT_EXPLAINED and rep["unexplained"] == 0
    [d] = rep["differences"]
    assert d["record_id"] == target and d["side"] == "only_reference"
    assert d["explanation"]["code"] == "C1_CONTENT_DIFFERS" and d["explanation"]["raw_fields"] == ["Extras"]
    assert rep["raw_field_equivalence"]["checked"] == 827                 # equivalence over the records both matched
    assert rep["details"]["sql_derivation_mismatches"]["title"] == 1     # SQL-derived title shown as diagnostic only
