"""D47 (A4): GDELT BigQuery extractor — offline only. Fake raw calls behind the real EnforcingRunner (and a fake Google
client) stand in for BigQuery; no network."""
from __future__ import annotations

import copy
import dataclasses
import json
import re
import sys
from dataclasses import replace
from types import MappingProxyType, SimpleNamespace
from datetime import date, datetime, timezone
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
import yaml

from atrp.common.config import PROJECT_ROOT, file_sha256
from atrp.data.gdelt import clean_title, parse_organizations, record_language_stream
from atrp.data.gdelt_bq import (APPROVAL_FILE_NAME, COMPARISON_CODE, ENTITY_CONFIG, EXPLANATION_CATALOGUE,
                                FETCH_MANIFEST, OUTPUT_COLUMNS, PILOT_REFERENCE_RECORDS, RAW_FIELDS, REFERENCE_MANIFEST,
                                SCANNED_COLUMNS, TITLE_NORMALIZATION_STEPS, VERDICT_EXACT, VERDICT_EXPLAINED,
                                VERDICT_FAILED, WS_CLASS, EnforcingRunner, ExecutionPermit, GdeltBqError,
                                GoogleBigQueryRunner, JobInfo, evidence_sha256, matcher_inputs, raw_fields_equivalent,
                                recorded_hash_matches,
                                MonthResult, NewsConfig, PythonPrefilter, approval_path, assemble_pilot_report,
                                authorise_execution, explain_difference, load_user_credentials, pilot_gate_status,
                                blocking_duplicates, pilot_duplicates, pilot_verdict,
                                write_pilot_report, append_job_log, build_prefilter, build_sql,
                                compare_record_sets, cumulative_billed, extract_month, find_month, load_bq_settings,
                                month_chunks, month_state, re2_to_python, read_job_log, sha256_text, _exclusive_write)
from atrp.data.news_entities import EntityMatcher, load_news_config, match_record

NEWS = PROJECT_ROOT / "config" / "news.yaml"
CFG = load_news_config(NEWS)
PF = build_prefilter(CFG)
PYF = PythonPrefilter(PF)
MATCHER = EntityMatcher(CFG)
GB = 1_000_000_000

# Every column of gdelt-bq.gdeltv2.gkg(_partitioned) (GKG 2.1 in BigQuery naming).
ALL_BQ_COLUMNS = ("GKGRECORDID", "DATE", "SourceCollectionIdentifier", "SourceCommonName", "DocumentIdentifier",
                  "Counts", "V2Counts", "Themes", "V2Themes", "Locations", "V2Locations", "Persons", "V2Persons",
                  "Organizations", "V2Organizations", "V2Tone", "Dates", "GCAM", "SharingImage", "RelatedImages",
                  "SocialImageEmbeds", "SocialVideoEmbeds", "Quotations", "AllNames", "Amounts", "TranslationInfo",
                  "Extras")


# ------------------------------------------------------------------------------------------------ helpers

def write_settings(root: Path, **over) -> Path:
    raw = yaml.safe_load((PROJECT_ROOT / "config" / "gdelt_bigquery.yaml").read_text(encoding="utf-8"))
    raw.update(over)
    p = root / "gdelt_bigquery.yaml"
    p.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")
    return p


@pytest.fixture
def env(tmp_path):
    p = write_settings(tmp_path)
    s = load_bq_settings(p, root=tmp_path)
    return s, tmp_path / "manifests"


def table(rows: list[tuple], *, drop: str | None = None, date_type=pa.int64()) -> pa.Table:
    cols = list(zip(*rows)) if rows else [[] for _ in OUTPUT_COLUMNS]
    types = [pa.string(), date_type, pa.string(), pa.string(), pa.string(), pa.string(), pa.bool_(),
             pa.timestamp("us", tz="UTC"), pa.string(), pa.string()]
    arrays = [pa.array(list(c), type=t) for c, t in zip(cols, types)]
    names = list(OUTPUT_COLUMNS)
    if drop:
        i = names.index(drop)
        del names[i], arrays[i]
    return pa.table(arrays, names=names)


def row(rid="20200715000000-1", d=20200715000000, title="Infosys shares rise", orgs="infosys", india=True,
        part=datetime(2020, 7, 15, tzinfo=timezone.utc)):
    locs = "1#India#IN#IN##20#77#IN" if india else "1#United States#US#US##38#-97#US"
    extras = f"<PAGE_TITLE>{title}</PAGE_TITLE>" if title is not None else ""
    return (rid, d, "example.com", "https://example.com/a", orgs, title, india, part, locs, extras)


class FakeRunner(EnforcingRunner):
    """Fake BigQuery: only the raw calls are faked; all policy (permit, SQL binding, caps, job log) is the real
    EnforcingRunner code. The permit is bound by the run helpers (or passed explicitly)."""

    def __init__(self, est=4 * GB, result=None, billed=None, error=None, permit=None, raise_on_execute=None):
        self.est, self.result, self.billed, self.error, self.raise_on_execute = est, result, billed, error, \
            raise_on_execute
        self.calls = []
        if permit is not None:
            super().__init__(permit)

    def _raw_dry_run(self, sql):
        self.calls.append(("dry_run", sql))
        return self.est

    def _raw_execute(self, sql, maximum_bytes_billed):
        self.calls.append(("execute", maximum_bytes_billed))
        if self.raise_on_execute:
            raise self.raise_on_execute
        b = self.est if self.billed is None else self.billed
        return JobInfo("job_1", "US", "DONE", b, b, False, "2026-11-12T00:00:00+00:00", "2026-11-12T00:01:00+00:00",
                       self.error)

    def _raw_fetch(self, job):
        self.calls.append(("fetch", job.job_id))
        return self.result if self.result is not None else table([row()])


def bind(runner, s, label, mdir, root=None):
    """Give a FakeRunner an issued permit for one month (the gate runs exactly as for the real runner)."""
    if not hasattr(runner, "_permit"):
        EnforcingRunner.__init__(runner, authorise_execution(s, [find_month(s, label)], CFG, mdir, root))
    return runner


def completed(log):
    return [e for e in log if e.get("event") == "completed"]


def run(s, mdir, runner, *, execute=True, cfg=CFG, stamp="20261112T000000"):
    bind(runner, s, "2020-07", mdir)
    return extract_month(s, find_month(s, "2020-07"), runner=runner, news_cfg=cfg, news_config_path=NEWS,
                         manifests_dir=mdir, execute=execute, stamp=stamp, created_at="2026-11-12T05:30:00+05:30")


# ------------------------------------------------------------------------------------------------ settings

def test_committed_settings():
    s = load_bq_settings()
    assert s.table == "gdelt-bq.gdeltv2.gkg_partitioned"
    assert (s.window_start, s.window_end) == (date(2019, 9, 22), date(2026, 11, 9))
    assert s.partition_padding_days == 1 and s.pilot_month == "2020-07"
    assert s.per_query_max_bytes == 10 * GB and s.cumulative_max_bytes == 400 * GB
    assert type(s.full_extraction_authorised) is bool                 # its value legitimately changes after review
    assert s.output_dir == PROJECT_ROOT / "data" / "raw" / "gdelt_bq"


@pytest.mark.parametrize("over,msg", [
    ({"extra_key": 1}, "unknown"),
    ({"window_start": date(2019, 9, 21)}, "before page titles"),
    ({"window_end": date(2019, 9, 1)}, "window_end before"),
    ({"partition_padding_days": 0}, "padding"),
    ({"per_query_max_bytes": 500 * GB}, "per_query_max_bytes <="),
    ({"per_query_max_bytes": -1}, "non-negative"),
    ({"pilot_month": "2018-01"}, "pilot_month"),
    ({"full_extraction_authorised": "yes"}, "true or false"),
    ({"output_dir": "C:/elsewhere"}, "relative path"),
    ({"job_log": "../outside.jsonl"}, "relative path"),
    ({"table": "drop table x"}, "project.dataset.table"),
    ({"window_start": "2019-09-22x"}, "must be a date"),
])
def test_settings_rejected(tmp_path, over, msg):
    with pytest.raises(GdeltBqError, match=msg):
        load_bq_settings(write_settings(tmp_path, **over), root=tmp_path)


def test_settings_missing_key(tmp_path):
    p = write_settings(tmp_path)
    raw = yaml.safe_load(p.read_text(encoding="utf-8"))
    del raw["job_log"]
    p.write_text(yaml.safe_dump(raw), encoding="utf-8")
    with pytest.raises(GdeltBqError, match="missing"):
        load_bq_settings(p, root=tmp_path)


# ------------------------------------------------------------------------------------------------ months

def test_month_chunks_cover_window_exactly():
    ms = month_chunks(date(2019, 9, 22), date(2026, 11, 9))
    assert len(ms) == 87
    assert (ms[0].label, ms[0].start, ms[0].end) == ("2019-09", date(2019, 9, 22), date(2019, 10, 1))
    assert (ms[-1].label, ms[-1].start, ms[-1].end) == ("2026-11", date(2026, 11, 1), date(2026, 11, 10))
    for a, b in zip(ms, ms[1:]):
        assert a.end == b.start                                        # contiguous, no overlap, no gap
    assert sum((m.end - m.start).days for m in ms) == (date(2026, 11, 10) - date(2019, 9, 22)).days
    dec = [m for m in ms if m.label == "2019-12"][0]
    assert dec.end == date(2020, 1, 1)


def test_find_month_rejects_bad_labels(env):
    s, _ = env
    for bad in ("2020-7", "2019-08", "2026-12", "x"):
        with pytest.raises(GdeltBqError):
            find_month(s, bad)


# ------------------------------------------------------------------------------------------------ SQL

def test_sql_bounds_padding_and_determinism(env):
    s, _ = env
    sql = build_sql(s, find_month(s, "2020-07"), PF)
    assert "FROM `gdelt-bq.gdeltv2.gkg_partitioned`" in sql
    assert "_PARTITIONTIME >= TIMESTAMP('2020-06-30 00:00:00+00')" in sql      # -1 day
    assert "_PARTITIONTIME <  TIMESTAMP('2020-08-02 00:00:00+00')" in sql      # +1 day
    assert "DATE >= 20200701000000 AND DATE < 20200801000000" in sql           # exact month, no overlap
    assert sha256_text(sql) == sha256_text(build_sql(s, find_month(s, "2020-07"), PF))
    first = build_sql(s, find_month(s, "2019-09"), PF)
    assert "DATE >= 20190922000000 AND DATE < 20191001000000" in first
    assert "TIMESTAMP('2019-09-21 00:00:00+00')" in first


def test_sql_reads_only_the_seven_scanned_columns(env):
    s, _ = env
    sql = build_sql(s, find_month(s, "2020-07"), PF)
    used = {c for c in ALL_BQ_COLUMNS if re.search(rf"(?<![\w]){c}(?![\w])", sql)}
    assert used == set(SCANNED_COLUMNS)    # same columns as the SQL prepared for the console check (no verified dry run, D48)


def test_sql_changes_with_aliases_and_rejects_unsafe_alias():
    other = NewsConfig({**CFG.aliases, "INFY.NS": (("infosys", "infosys ltd"), ())}, CFG.india_code, CFG.source)
    assert build_prefilter(other).sha256() != PF.sha256()
    bad = NewsConfig({"X.NS": (('evil"name',), ())}, "IN", {})
    with pytest.raises(GdeltBqError, match="characters"):
        build_prefilter(bad)


# ------------------------------------------------------------------------------------------------ pre-filter parity

def test_ws_class_equals_python_whitespace():
    rx = re.compile(re2_to_python(WS_CLASS))
    for c in range(0x110000):
        ch = chr(c)
        if 0xD800 <= c <= 0xDFFF:
            continue
        assert bool(rx.fullmatch(ch)) == ch.isspace(), hex(c)


def test_re2_to_python():
    assert re2_to_python(r"[\x{a0}\x{2000}-\x{200a}]") == r"[\U000000a0\U00002000-\U0000200a]"


def _variants(alias: str) -> list[str]:
    enc_amp = alias.replace("&", "&amp;")
    enc_apos = alias.replace("'", "&#39;")
    nbsp = alias.replace(" ", "&nbsp;")
    return [f"{alias} shares rise", f"Shares of {alias.upper()} fall", f"{alias.title()}: results",
            f"Why {enc_amp} matters", f"Q2: {enc_apos} profit", f"{nbsp} gains", alias.replace(" ", "  \n "),
            f"&quot;{alias}&quot; says CEO", f"({alias})", f"{alias}'s new plan", f"{alias}, peers", f"{alias}-led rally",
            f"{alias}\u00a0news", f"{alias}\u2009update"]


@pytest.mark.parametrize("ticker", sorted(CFG.aliases))
def test_prefilter_recall_on_title_variants(ticker):
    strong, weak = CFG.aliases[ticker]
    for alias in strong + weak:
        for raw in _variants(alias):
            for india in (True, False):
                found = match_record(MATCHER, clean_title(raw), (), india=india)
                if found:
                    assert PYF.passes(raw, "", india), (alias, raw, india, found)


@pytest.mark.parametrize("ticker", sorted(CFG.aliases))
def test_prefilter_recall_on_organization_variants(ticker):
    strong, weak = CFG.aliases[ticker]
    for alias in strong + weak:
        for raw in (alias, f"foo;{alias}", f"{alias};bar", f"a; {alias.upper()} ;b", f"x;\u00a0{alias}\t;y"):
            for india in (True, False):
                found = match_record(MATCHER, None, parse_organizations(raw), india=india)
                if found:
                    assert PYF.passes(None, raw, india), (alias, raw, india)


def test_prefilter_weak_alias_needs_india_and_boundaries():
    assert PYF.passes("Titan launches watch", "", True)
    assert not PYF.passes("Titan launches watch", "", False)          # weak alias, no India location: not fetched
    assert not PYF.passes("Infosysx unrelated", "", True)             # no whole-word match
    assert not PYF.passes("winfosys", "", True)
    assert PYF.passes(None, "state bank of india;rbi", False)          # strong organization name
    assert not PYF.passes(None, "state bank of india branch", False)   # organization must match exactly


def test_title_normalization_mirrors_clean_title_on_entities():
    raw = "M&amp;M &amp; Dr. Reddy&#39;s&nbsp;gain\n\t now"
    assert PYF.normalize_title(raw) == "m&m & dr. reddy's gain now" == clean_title(raw).lower()
    assert [s for _, s in TITLE_NORMALIZATION_STEPS] == ["&", "'", " ", " "]


# ------------------------------------------------------------------------------------------------ extraction

def test_dry_run_only_writes_nothing(env):
    s, mdir = env
    r = run(s, mdir, FakeRunner(), execute=False)
    assert r.status == "dry_run_only" and r.dry_run_bytes == 4 * GB
    assert not s.job_log.exists() and not s.output_dir.exists()


def test_per_query_cap_refused_before_execution(env):
    s, mdir = env
    fr = FakeRunner(est=11 * GB)
    with pytest.raises(GdeltBqError, match="per-query cap"):
        run(s, mdir, fr)
    assert [c[0] for c in fr.calls] == ["dry_run"] and not s.job_log.exists()


def test_cumulative_cap_refused(env):
    s, mdir = env
    append_job_log(s.job_log, {"month": "2019-09", "bytes_billed": 397 * GB, "dry_run_bytes": 397 * GB})
    fr = FakeRunner(est=4 * GB)
    with pytest.raises(GdeltBqError, match="cumulative"):
        run(s, mdir, fr)
    assert [c[0] for c in fr.calls] == ["dry_run"]


def test_execute_sends_maximum_bytes_billed(env):
    s, mdir = env
    append_job_log(s.job_log, {"month": "2019-09", "bytes_billed": 395 * GB})
    fr = FakeRunner(est=4 * GB)
    run(s, mdir, fr)
    assert ("execute", 5 * GB) in fr.calls                              # min(per-query 10 GB, 400 - 395 GB)


def test_successful_extraction_files_manifest_log(env):
    s, mdir = env
    rows = [row(), row(rid="20200715000000-T5", india=False),
            row(rid="20200731234500-2", d=20200731234500, title=None, part=datetime(2020, 8, 1, tzinfo=timezone.utc)),
            row(rid="20200731234500-2", d=20200731234500, part=datetime(2020, 8, 1, tzinfo=timezone.utc)),
            row(rid="weird", d=20200701000000, part=datetime(2020, 6, 30, tzinfo=timezone.utc))]
    r = run(s, mdir, FakeRunner(result=table(rows)))
    assert r.status == "extracted"
    man = json.loads(r.manifest.read_text(encoding="utf-8"))
    f = PROJECT_ROOT / man["files"][0]["path"] if not Path(man["files"][0]["path"]).is_absolute() \
        else Path(man["files"][0]["path"])
    assert file_sha256(f) == man["files"][0]["sha256"]
    assert pq.read_table(f).equals(table(rows))                        # stored exactly as returned
    st = man["stats"]
    assert st["rows"] == 5 and st["duplicate_record_id_rows"] == 1     # counted, not dropped
    assert st["language_stream"] == {"english": 3, "translated": 1, "unknown": 1}
    assert st["rows_with_title"] == 4 and st["rows_india"] == 4
    assert st["partition_lag_days"] == {"-1": 1, "0": 2, "1": 2}
    assert man["filters"]["sql"] == build_sql(s, find_month(s, "2020-07"), PF)
    assert man["filters"]["sql_sha256"] == sha256_text(man["filters"]["sql"])
    assert man["filters"]["prefilter_sha256"] == PF.sha256()
    assert man["filters"]["entity_config_sha256"] == file_sha256(NEWS)
    assert man["retrieval"]["job"]["job_id"] == "job_1" and man["retrieval"]["cumulative_billed_after"] == 4 * GB
    log = read_job_log(s.job_log)
    assert [e["event"] for e in log] == ["submitted", "completed"] and log[0]["submit_id"] == log[1]["submit_id"]
    assert log[1]["job_id"] == "job_1" and log[1]["bytes_billed"] == 4 * GB and log[1]["maximum_bytes_billed"] == 10 * GB
    assert man["retrieval"]["maximum_bytes_billed"] == 10 * GB
    assert not list(s.output_dir.glob("*.partial")) and not list(mdir.glob("*.partial"))


def test_resume_skips_done_month_without_bigquery(env):
    s, mdir = env
    run(s, mdir, FakeRunner())
    fr = FakeRunner()
    r = run(s, mdir, fr, stamp="20261112T010000")
    assert r.status == "done_before" and fr.calls == []
    assert len(completed(read_job_log(s.job_log))) == 1


def test_failed_job_is_logged_and_nothing_written(env):
    s, mdir = env
    with pytest.raises(GdeltBqError, match="failed"):
        run(s, mdir, FakeRunner(error="BadRequest: bytes billed limit exceeded", billed=0))
    log = completed(read_job_log(s.job_log))
    assert len(log) == 1 and log[0]["error"].startswith("BadRequest")
    assert not s.output_dir.exists() or not list(s.output_dir.iterdir())


@pytest.mark.parametrize("bad,msg", [
    (table([row()], drop="india"), "result columns"),
    (None, "type"),                                                    # built in the test (string DATE)
    (table([row(d=20200801000000)]), "outside"),
    (table([row(d=20200630235959)]), "outside"),
    (table([row(rid=None)]), "NULL"),
])
def test_invalid_results_refused_after_logging(env, bad, msg):
    s, mdir = env
    if msg == "type":
        bad = table([("20200715000000-1", "20200715000000", "s", "u", "o", "t", True,
                      datetime(2020, 7, 15, tzinfo=timezone.utc), "", "")], date_type=pa.string())
    with pytest.raises(GdeltBqError, match=msg):
        run(s, mdir, FakeRunner(result=bad))
    assert len(completed(read_job_log(s.job_log))) == 1                 # billed bytes still counted
    assert not mdir.exists() or not list(mdir.glob("gdelt_bq_2020-07_*"))


def test_tampered_file_refused(env):
    s, mdir = env
    run(s, mdir, FakeRunner())
    f = next(s.output_dir.glob("*.parquet"))
    f.write_bytes(f.read_bytes() + b"x")
    with pytest.raises(GdeltBqError, match="SHA-256"):
        run(s, mdir, FakeRunner())


def test_orphan_and_partial_files_refused(env):
    s, mdir = env
    s.output_dir.mkdir(parents=True)
    orphan = s.output_dir / "gdelt_bq_2020-07_20261112T000000IST.parquet"
    orphan.write_bytes(b"x")
    with pytest.raises(GdeltBqError, match="without manifest"):
        run(s, mdir, FakeRunner())
    orphan.unlink()
    (s.output_dir / "gdelt_bq_2020-07_20261112T000000IST.parquet.partial").write_bytes(b"x")
    with pytest.raises(GdeltBqError, match="interrupted"):
        run(s, mdir, FakeRunner())


def test_changed_prefilter_cannot_mix_months(env):
    s, mdir = env
    run(s, mdir, FakeRunner())
    other = NewsConfig({**CFG.aliases, "INFY.NS": (("infosys", "infosys ltd"), ())}, CFG.india_code, CFG.source)
    with pytest.raises(GdeltBqError, match="different pre-filter"):
        run(s, mdir, FakeRunner(), cfg=other)


def test_exclusive_write_never_overwrites(tmp_path):
    (tmp_path / "c.json.partial").write_text("x")                      # leftover partial is never reused
    with pytest.raises(FileExistsError):
        _exclusive_write(tmp_path / "c.json", lambda fh: fh.write(b"1"))
    _exclusive_write(tmp_path / "d.json", lambda fh: fh.write(b"1"))
    with pytest.raises((GdeltBqError, FileExistsError)):
        _exclusive_write(tmp_path / "d.json", lambda fh: fh.write(b"2"))
    assert (tmp_path / "d.json").read_bytes() == b"1"


def test_job_log_append_only_and_corruption_refused(tmp_path):
    p = tmp_path / "log.jsonl"
    append_job_log(p, {"bytes_billed": 5})
    append_job_log(p, {"bytes_billed": None, "dry_run_bytes": 7})
    assert cumulative_billed(read_job_log(p)) == 12                    # missing billed -> dry-run estimate
    append_job_log(p, {"event": "submitted", "submit_id": "a", "maximum_bytes_billed": 10, "dry_run_bytes": 4})
    append_job_log(p, {"event": "completed", "submit_id": "a", "bytes_billed": 3, "dry_run_bytes": 4})
    append_job_log(p, {"event": "submitted", "submit_id": "b", "maximum_bytes_billed": 9, "dry_run_bytes": 2})
    assert cumulative_billed(read_job_log(p)) == 12 + 3 + 9            # 'b' never completed: counted at its full cap
    p.write_text(p.read_text() + "{broken\n")
    with pytest.raises(GdeltBqError, match="not valid JSON"):
        read_job_log(p)


# ------------------------------------------------------------------------------------------------ A5, comparison, CLI

@pytest.mark.parametrize("rid,stream", [("20200715000000-12", "english"), ("20200715000000-T3", "translated"),
                                        ("20200715000000-X3", "unknown"), ("", "unknown"), ("2020071500000-1", "unknown")])
def test_record_language_stream(rid, stream):
    assert record_language_stream(rid) == stream


def test_compare_record_sets():
    assert compare_record_sets({"a", "b"}, {"a", "b"})["equal"]
    c = compare_record_sets({"a", "c"}, {"a", "b"})
    assert not c["equal"] and c["only_pilot"] == ["c"] and c["only_reference"] == ["b"] and c["both"] == 1


def _cli():
    sys.path.insert(0, str(PROJECT_ROOT / "scripts"))
    import gdelt_bq_extract
    return gdelt_bq_extract


def test_cli_sql_is_offline(monkeypatch, capsys):
    cli = _cli()
    monkeypatch.setattr(cli, "_runner", lambda *a: pytest.fail("sql must not touch BigQuery"))
    assert cli.main(["sql", "--month", "2020-07"]) == 0
    out = capsys.readouterr().out
    assert "DATE >= 20200701000000 AND DATE < 20200801000000" in out and "sql_sha256" in out


def test_month_state_none_when_nothing_done(env):
    s, mdir = env
    assert month_state(s, mdir, "2020-07", PF.sha256()) is None


# ------------------------------------------------------------------------------------------------ D47 pilot gate

NON_PILOT = "2023-05"


REF_IDS = {f"20200715000000-{i}" for i in range(PILOT_REFERENCE_RECORDS)}
DROPPED, EXTRA = "20200715000000-0", "20200715000000-99999"


def gate_env(tmp_path, authorised: bool):
    """A self-contained project root: settings, manifests, reference + fetch manifests, fake code files, news.yaml."""
    root = tmp_path
    s = load_bq_settings(write_settings(root, full_extraction_authorised=authorised), root=root)
    mdir = root / "manifests"
    mdir.mkdir(parents=True, exist_ok=True)
    for rel in COMPARISON_CODE:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(f"# stand-in for {rel}\n", encoding="utf-8")
    (root / ENTITY_CONFIG).parent.mkdir(parents=True, exist_ok=True)
    (root / ENTITY_CONFIG).write_bytes(NEWS.read_bytes())
    ref_rel = "data/processed/news/gdelt_feasibility/matches_test.parquet"
    (root / ref_rel).parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.table({"day": ["20200715"] * len(REF_IDS), "record_id": sorted(REF_IDS)}), root / ref_rel)
    (mdir / REFERENCE_MANIFEST).write_text(json.dumps({"outputs": [
        {"path": ref_rel, "sha256": file_sha256(root / ref_rel)}]}), encoding="utf-8")
    (mdir / FETCH_MANIFEST).write_text(json.dumps({"files": []}), encoding="utf-8")
    return s, mdir, root


def run_month(s, mdir, runner, label, *, execute=True, stamp="20261112T020000", root=None):
    bind(runner, s, label, mdir, root)
    return extract_month(s, find_month(s, label), runner=runner, news_cfg=CFG, news_config_path=NEWS,
                         manifests_dir=mdir, execute=execute, stamp=stamp, created_at="2026-11-12T05:30:00+05:30",
                         root=root)


def pilot_dataset_id(s, mdir) -> str:
    return month_state(s, mdir, s.pilot_month, PF.sha256())["dataset_id"]


INDIA_LOC = "1#India#IN#IN##20#77#IN"
EQUIV_OK = {"checked": 827, "identical": {k: 827 for k in RAW_FIELDS}}
EQUIV_BAD = {"checked": 827, "identical": {"Organizations": 827, "Locations": 827, "Extras": 826}}


def raw_fields(title, orgs="", locs=INDIA_LOC):
    return {"Organizations": orgs, "Locations": locs, "Extras": f"<PAGE_TITLE>{title}</PAGE_TITLE>"}


def side(prefix, fields, match):
    return {**{f"{prefix}_{k}": v for k, v in matcher_inputs(fields, "IN").items()}, f"{prefix}_local_match": match}


def content_diff(rid, which):
    """A difference C1 explains: the raw Extras (title) differ between the BigQuery row and the raw-file row, so the
    matcher input and result differ. Every derived value comes from the raw fields through the production code."""
    hit, miss = raw_fields("Infosys shares"), raw_fields("Infosis shares")
    bq, f = (hit, miss) if which == "only_pilot" else (miss, hit)
    return {"record_id": rid, "side": which, "in_pilot_extract": True, "in_raw": True, "bq_fields": bq,
            "file_fields": f, **side("pilot", bq, ["INFY.NS"] if bq is hit else []),
            **side("raw", f, ["INFY.NS"] if f is hit else [])}


def occurrence(fields, match, stream="english"):
    """One pilot row's evidence, as the comparison script stores it per occurrence."""
    return {"stream": stream, "DATE": 20200715000000, "bq_fields": fields, **side("pilot", fields, match)}


HIT, MISS = raw_fields("Infosys shares"), raw_fields("Infosis shares")
DUP_REF = "20200715000000-7"                                           # a reference id


def make_report(s, mdir, root, kind="exact", stamp="20261113T010000", equivalence=EQUIV_OK, duplicates=None):
    pid = pilot_dataset_id(s, mdir)
    if duplicates is None:
        duplicates = pilot_duplicates({}, set(REF_IDS))                # no duplicated record id
    if kind == "exact":
        cmp, diffs = compare_record_sets(set(REF_IDS), set(REF_IDS)), []
    else:
        cmp = compare_record_sets((REF_IDS - {DROPPED}) | {EXTRA}, set(REF_IDS))
        diffs = [content_diff(EXTRA, "only_pilot"), content_diff(DROPPED, "only_reference")]
        if kind == "unexplained":                                      # absent from BigQuery: cause not established
            f = raw_fields("Infosys shares")
            diffs[1] = {"record_id": DROPPED, "side": "only_reference", "in_pilot_extract": False, "in_raw": True,
                        "file_fields": f, **side("raw", f, ["INFY.NS"])}
        if kind == "missing":
            diffs = diffs[:1]                                          # one difference not listed at all
    rep = assemble_pilot_report(s, mdir, pid, cmp, diffs, equivalence, "IN", {}, stamp, "2026-11-13T05:30:00+05:30",
                                root, duplicates=duplicates)
    return rep, write_pilot_report(rep, mdir)


def approve(s, report_path, **over):
    """The student's hand-written approval record (tests only; the code never writes one)."""
    rep = json.loads(report_path.read_text(encoding="utf-8"))
    rec = {"report_dataset_id": rep["dataset_id"], "report_sha256": evidence_sha256(report_path),
           "report_verdict": rep["verdict"], "accept_explained_differences": rep["verdict"] == VERDICT_EXPLAINED,
           "authorise_full_extraction": True, "approved_by": "student", "approved_on": date(2026, 11, 13), "note": ""}
    rec.update(over)
    approval_path(s).write_text(yaml.safe_dump(rec, sort_keys=False), encoding="utf-8")


def state(s, mdir, root) -> str:
    return pilot_gate_status(s, mdir, PF.sha256(), root)["state"]


def assert_refused_without_bigquery(s, mdir, root, msg, *, execute=True):
    """Both supported routes refuse a non-pilot month before any BigQuery call: extract_month with a runner holding a
    valid pilot permit, and authorise_execution (which the CLI and any direct runner need)."""
    fr = bind(FakeRunner(), s, s.pilot_month, mdir, root)
    with pytest.raises(GdeltBqError, match=msg):
        run_month(s, mdir, fr, NON_PILOT, execute=execute, root=root)
    assert fr.calls == []                                              # no dry run, no query, no fetch
    with pytest.raises(GdeltBqError, match=msg):
        authorise_execution(s, [find_month(s, NON_PILOT)], CFG, mdir, root)
    assert not list(mdir.glob(f"gdelt_bq_{NON_PILOT}_*"))


def authorised_env(tmp_path, kind="exact"):
    s, mdir, root = gate_env(tmp_path, authorised=True)
    run_month(s, mdir, FakeRunner(), s.pilot_month, root=root)
    rep, path = make_report(s, mdir, root, kind)
    approve(s, path)
    assert state(s, mdir, root) == "authorised"
    return s, mdir, root, path


# --- pilot month and acceptance states

def test_gate_pilot_month_executes_without_authorisation(tmp_path):
    s, mdir, root = gate_env(tmp_path, authorised=False)
    fr = FakeRunner()
    r = run_month(s, mdir, fr, s.pilot_month, root=root)
    assert s.pilot_month == "2020-07" and r.status == "extracted"
    assert [c[0] for c in fr.calls] == ["dry_run", "execute", "fetch"]


@pytest.mark.parametrize("authorised", [False, True])
@pytest.mark.parametrize("execute", [True, False])                     # dry runs of non-pilot months are refused too
def test_gate_non_pilot_refused_before_pilot_extracted(tmp_path, authorised, execute):
    s, mdir, root = gate_env(tmp_path, authorised)
    assert_refused_without_bigquery(s, mdir, root, "pilot_not_extracted", execute=execute)


def test_gate_refused_after_pilot_without_report(tmp_path):
    s, mdir, root = gate_env(tmp_path, authorised=True)
    run_month(s, mdir, FakeRunner(), s.pilot_month, root=root)
    assert_refused_without_bigquery(s, mdir, root, "no_report")


def test_exact_match_needs_review_and_both_authorisations(tmp_path):
    s, mdir, root = gate_env(tmp_path, authorised=True)
    run_month(s, mdir, FakeRunner(), s.pilot_month, root=root)
    rep, path = make_report(s, mdir, root, "exact")
    assert rep["verdict"] == VERDICT_EXACT and rep["unexplained"] == 0 and rep["differences"] == []
    assert state(s, mdir, root) == "exact_match_pending_review"        # a match authorises nothing
    assert_refused_without_bigquery(s, mdir, root, "exact_match_pending_review")
    approve(s, path, authorise_full_extraction=False)
    assert state(s, mdir, root) == "exact_match_reviewed_not_authorised"
    approve(s, path, accept_explained_differences=True)                # nothing to accept for an exact match
    assert state(s, mdir, root) == "approval_invalid"
    approve(s, path)
    assert state(s, mdir, root) == "authorised"


def test_exact_match_approval_alone_not_enough_without_config_flag(tmp_path):
    s, mdir, root = gate_env(tmp_path, authorised=False)
    run_month(s, mdir, FakeRunner(), s.pilot_month, root=root)
    _, path = make_report(s, mdir, root, "exact")
    approve(s, path)
    assert state(s, mdir, root) == "authorisation_incomplete"
    assert_refused_without_bigquery(s, mdir, root, "authorisation_incomplete")


def test_config_flag_alone_not_enough_without_approval(tmp_path):
    s, mdir, root = gate_env(tmp_path, authorised=True)
    run_month(s, mdir, FakeRunner(), s.pilot_month, root=root)
    make_report(s, mdir, root, "exact")
    assert_refused_without_bigquery(s, mdir, root, "pending_review")   # full_extraction_authorised: true is not enough


def test_explained_differences_need_acceptance_then_separate_authorisation(tmp_path):
    s, mdir, root = gate_env(tmp_path, authorised=True)
    run_month(s, mdir, FakeRunner(), s.pilot_month, root=root)
    rep, path = make_report(s, mdir, root, "explained")
    assert rep["verdict"] == VERDICT_EXPLAINED and rep["unexplained"] == 0
    assert {d["explanation"]["code"] for d in rep["differences"]} == {"C1_CONTENT_DIFFERS"}
    assert rep["differences"][0]["explanation"]["fields"] == ["title"]
    assert rep["differences"][0]["explanation"]["raw_fields"] == ["Extras"]
    assert state(s, mdir, root) == "explained_differences_pending_review"
    approve(s, path, accept_explained_differences=False, authorise_full_extraction=True)
    assert state(s, mdir, root) == "explained_differences_pending_review"   # authorising without accepting: refused
    assert_refused_without_bigquery(s, mdir, root, "explained_differences_pending_review")
    approve(s, path, accept_explained_differences=True, authorise_full_extraction=False)
    assert state(s, mdir, root) == "explained_differences_accepted_not_authorised"
    assert_refused_without_bigquery(s, mdir, root, "accepted_not_authorised")
    approve(s, path)
    assert state(s, mdir, root) == "authorised"


@pytest.mark.parametrize("kind", ["unexplained", "missing"])
def test_unexplained_or_missing_differences_fail(tmp_path, kind):
    s, mdir, root = gate_env(tmp_path, authorised=True)
    run_month(s, mdir, FakeRunner(), s.pilot_month, root=root)
    rep, path = make_report(s, mdir, root, kind)
    assert rep["verdict"] == VERDICT_FAILED
    assert state(s, mdir, root) == "failed"
    approve(s, path, report_verdict=VERDICT_FAILED)                    # a FAILED pilot cannot be approved
    assert state(s, mdir, root) == "approval_invalid"
    assert_refused_without_bigquery(s, mdir, root, "approval_invalid")


def test_hand_edited_explanation_or_verdict_is_rejected(tmp_path):
    s, mdir, root = gate_env(tmp_path, authorised=True)
    run_month(s, mdir, FakeRunner(), s.pilot_month, root=root)
    rep, path = make_report(s, mdir, root, "unexplained")
    rep["differences"][1]["explanation"] = {"code": "C1_CONTENT_DIFFERS", "fields": [], "text": "made up"}
    rep["verdict"], rep["unexplained"], rep["dataset_id"] = VERDICT_EXPLAINED, 0, "gdelt_bq_pilot_compare_20261113T020000IST"
    write_pilot_report(rep, mdir)
    assert state(s, mdir, root) == "report_invalid"                    # verdict recomputed from the evidence


# --- duplicate record ids (strict rule, 2026-11-14): never a false EXACT_MATCH or EXPLAINED_DIFFERENCES

def test_duplicate_with_identical_content_fails_instead_of_exact_match(tmp_path):
    """Test 1: the reference holds the id once, the pilot twice (identical copies, both matched). The id sets are
    still equal (828 = 828), which used to give EXACT_MATCH."""
    s, mdir, root = gate_env(tmp_path, authorised=True)
    run_month(s, mdir, FakeRunner(), s.pilot_month, root=root)
    dups = pilot_duplicates({DUP_REF: [occurrence(HIT, ["INFY.NS"]), occurrence(HIT, ["INFY.NS"])]}, set(REF_IDS))
    rep, path = make_report(s, mdir, root, "exact", duplicates=dups)
    assert rep["comparison"]["equal"] and rep["comparison"]["pilot"] == 828    # the set view alone looks perfect
    assert rep["verdict"] == VERDICT_FAILED and rep["duplicates"]["blocking"] == [DUP_REF]
    assert rep["duplicates"]["pilot"][DUP_REF]["count"] == 2
    st = pilot_gate_status(s, mdir, PF.sha256(), root)
    assert st["state"] == "failed" and "1 blocking duplicate" in st["detail"]
    approve(s, path, report_verdict=VERDICT_EXACT)                      # cannot be approved as a match
    assert state(s, mdir, root) == "failed"
    assert_refused_without_bigquery(s, mdir, root, "failed")


def test_duplicate_with_different_content_keeps_both_copies_and_fails(tmp_path):
    """Test 2: same id, different raw content (one copy matches, one does not); both copies' evidence is kept."""
    s, mdir, root = gate_env(tmp_path, authorised=True)
    run_month(s, mdir, FakeRunner(), s.pilot_month, root=root)
    dups = pilot_duplicates({DUP_REF: [occurrence(HIT, ["INFY.NS"]), occurrence(MISS, [])]}, set(REF_IDS))
    rep, _ = make_report(s, mdir, root, "exact", duplicates=dups)
    occ = rep["duplicates"]["pilot"][DUP_REF]["occurrences"]
    assert [o["bq_fields"]["Extras"] for o in occ] == [HIT["Extras"], MISS["Extras"]]   # nothing overwritten
    assert [o["pilot_local_match"] for o in occ] == [["INFY.NS"], []]
    assert rep["verdict"] == VERDICT_FAILED and state(s, mdir, root) == "failed"


def test_duplicate_matched_only_in_pilot_fails_even_if_not_in_reference():
    rid = "20200715000000-55555"
    dups = pilot_duplicates({rid: [occurrence(MISS, []), occurrence(HIT, ["INFY.NS"])]}, set(REF_IDS))
    assert dups["pilot"][rid]["in_reference"] is False and blocking_duplicates(dups) == [rid]


def test_unmatched_duplicate_outside_reference_is_diagnostic_only(tmp_path):
    s, mdir, root = gate_env(tmp_path, authorised=True)
    run_month(s, mdir, FakeRunner(), s.pilot_month, root=root)
    rid = "20200715000000-55555"
    dups = pilot_duplicates({rid: [occurrence(MISS, []), occurrence(MISS, []), occurrence(MISS, [])],
                             "20200715000000-1": [occurrence(HIT, ["INFY.NS"])]}, set(REF_IDS))
    assert list(dups["pilot"]) == [rid] and dups["pilot"][rid]["count"] == 3 and dups["blocking"] == []
    rep, _ = make_report(s, mdir, root, "exact", duplicates=dups)
    assert rep["verdict"] == VERDICT_EXACT and rep["duplicates"]["pilot"][rid]["count"] == 3   # reported, not blocking
    assert state(s, mdir, root) == "exact_match_pending_review"


def test_matched_translated_duplicate_outside_english_comparison_is_diagnostic(tmp_path):
    """Approved scope (2026-11-14): a duplicate matched only in translated copies is outside the English comparison
    and does not block an otherwise valid pilot; its copies and matches are still reported."""
    from atrp.data.gdelt import record_language_stream
    rid = "20200715000000-T5"
    assert record_language_stream(rid) == "translated"
    s, mdir, root = gate_env(tmp_path, authorised=True)
    run_month(s, mdir, FakeRunner(), s.pilot_month, root=root)
    dups = pilot_duplicates({rid: [occurrence(HIT, ["INFY.NS"], "translated"),
                                   occurrence(HIT, ["INFY.NS"], "translated")]}, set(REF_IDS))
    rep, _ = make_report(s, mdir, root, "exact", duplicates=dups)
    assert rep["verdict"] == VERDICT_EXACT and rep["duplicates"]["blocking"] == []
    e = rep["duplicates"]["pilot"][rid]
    assert e["count"] == 2 and e["in_reference"] is False
    assert [(o["stream"], o["pilot_local_match"]) for o in e["occurrences"]] == [("translated", ["INFY.NS"])] * 2
    assert state(s, mdir, root) == "exact_match_pending_review"


def test_matched_english_duplicate_outside_reference_fails(tmp_path):
    """The same duplicate in the English stream takes part in the comparison and blocks: FAILED."""
    rid = "20200715000000-55555"
    s, mdir, root = gate_env(tmp_path, authorised=True)
    run_month(s, mdir, FakeRunner(), s.pilot_month, root=root)
    dups = pilot_duplicates({rid: [occurrence(HIT, ["INFY.NS"]), occurrence(HIT, ["INFY.NS"])]}, set(REF_IDS))
    rep, _ = make_report(s, mdir, root, "exact", duplicates=dups)
    assert rep["verdict"] == VERDICT_FAILED and rep["duplicates"]["blocking"] == [rid]
    e = rep["duplicates"]["pilot"][rid]
    assert e["count"] == 2 and e["in_reference"] is False
    assert [(o["stream"], o["pilot_local_match"]) for o in e["occurrences"]] == [("english", ["INFY.NS"])] * 2
    st = pilot_gate_status(s, mdir, PF.sha256(), root)
    assert st["state"] == "failed" and "1 blocking duplicate" in st["detail"]


def test_raw_side_duplicate_fails():
    dups = pilot_duplicates({}, set(REF_IDS), {DUP_REF: 2, "20200715000000-1": 1})
    assert list(dups["raw"]) == [DUP_REF] and dups["raw"][DUP_REF] == {"count": 2, "in_reference": True}
    assert dups["blocking"] == [DUP_REF]
    cmp = compare_record_sets(set(REF_IDS), set(REF_IDS))
    assert pilot_verdict(cmp, [], EQUIV_OK, "IN", dups) == VERDICT_FAILED
    assert pilot_verdict(cmp, [], EQUIV_OK, "IN", pilot_duplicates({}, set(REF_IDS))) == VERDICT_EXACT


def test_duplicated_difference_is_never_explained_by_c1(tmp_path):
    """A difference C1 would explain stops being explained once its id is duplicated, and the report fails."""
    d = content_diff(EXTRA, "only_pilot")
    assert explain_difference(d, EQUIV_OK, "IN") is not None
    assert explain_difference({**d, "pilot_occurrences": 1, "raw_occurrences": 1}, EQUIV_OK, "IN") is not None
    assert explain_difference({**d, "pilot_occurrences": 2}, EQUIV_OK, "IN") is None
    assert explain_difference({**d, "raw_occurrences": 2}, EQUIV_OK, "IN") is None
    s, mdir, root = gate_env(tmp_path, authorised=True)
    run_month(s, mdir, FakeRunner(), s.pilot_month, root=root)
    dups = pilot_duplicates({EXTRA: [occurrence(HIT, ["INFY.NS"]), occurrence(HIT, ["INFY.NS"])]}, set(REF_IDS))
    rep, _ = make_report(s, mdir, root, "explained", duplicates=dups)
    assert rep["verdict"] == VERDICT_FAILED and rep["duplicates"]["blocking"] == [EXTRA]


def test_existing_verdicts_unchanged_without_duplicates(tmp_path):
    s, mdir, root = gate_env(tmp_path, authorised=True)
    run_month(s, mdir, FakeRunner(), s.pilot_month, root=root)
    for kind, verdict in (("exact", VERDICT_EXACT), ("explained", VERDICT_EXPLAINED),
                          ("unexplained", VERDICT_FAILED), ("missing", VERDICT_FAILED)):
        rep, _ = make_report(s, mdir, root, kind, stamp=f"2026111{len(kind)}T0{len(kind)}0000")
        assert rep["verdict"] == verdict and rep["duplicates"] == {"pilot": {}, "raw": {}, "blocking": []}, kind


@pytest.mark.parametrize("edit", ["drop_section", "drop_occurrence", "clear_blocking", "drop_stream"])
def test_hand_edited_duplicates_section_is_rejected(tmp_path, edit):
    s, mdir, root = gate_env(tmp_path, authorised=True)
    run_month(s, mdir, FakeRunner(), s.pilot_month, root=root)
    dups = pilot_duplicates({DUP_REF: [occurrence(HIT, ["INFY.NS"]), occurrence(HIT, ["INFY.NS"])]}, set(REF_IDS))
    rep, _ = make_report(s, mdir, root, "exact", duplicates=dups)
    if edit == "drop_section":
        del rep["duplicates"]
    elif edit == "drop_occurrence":
        rep["duplicates"]["pilot"][DUP_REF]["occurrences"].pop()
    elif edit == "drop_stream":                                        # stream unknown -> malformed, never "outside"
        del rep["duplicates"]["pilot"][DUP_REF]["occurrences"][0]["stream"]
    else:
        rep["duplicates"]["blocking"] = []
    rep["verdict"], rep["dataset_id"] = VERDICT_EXACT, "gdelt_bq_pilot_compare_20261113T020000IST"
    write_pilot_report(rep, mdir)
    assert state(s, mdir, root) == "report_invalid"                    # verdict recomputed from the occurrences


# --- C1 on raw content only

def test_c1_explains_only_raw_content_differences():
    assert set(EXPLANATION_CATALOGUE) == {"C1_CONTENT_DIFFERS"}
    d = content_diff("x", "only_pilot")
    assert explain_difference(d, EQUIV_OK, "IN")["raw_fields"] == ["Extras"]
    assert explain_difference({"in_pilot_extract": False, "in_raw": True}, EQUIV_OK, "IN") is None
    # raw columns identical, only a (SQL-like) derived value differs: not explained
    same_raw = {**d, "file_fields": dict(d["bq_fields"]), **side("raw", d["bq_fields"], [])}
    same_raw["raw_title"] = "infosis shares"
    assert explain_difference(same_raw, EQUIV_OK, "IN") is None
    # stored matcher input not derivable from the stored raw fields: not explained
    assert explain_difference({**d, "pilot_title": "something else"}, EQUIV_OK, "IN") is None
    # raw fields differ but the matcher result is the same: nothing to explain
    assert explain_difference({**d, "raw_local_match": d["pilot_local_match"]}, EQUIV_OK, "IN") is None
    # raw fields missing
    assert explain_difference({k: v for k, v in d.items() if k != "bq_fields"}, EQUIV_OK, "IN") is None


@pytest.mark.parametrize("eq", [EQUIV_BAD, {"checked": 0, "identical": {k: 0 for k in RAW_FIELDS}}, None,
                                {"checked": 5, "identical": {"Organizations": 5}}])
def test_c1_requires_raw_column_equivalence(eq):
    assert not raw_fields_equivalent(eq)
    assert explain_difference(content_diff("x", "only_pilot"), eq, "IN") is None


def test_report_fails_when_raw_columns_not_equivalent(tmp_path):
    s, mdir, root = gate_env(tmp_path, authorised=True)
    run_month(s, mdir, FakeRunner(), s.pilot_month, root=root)
    rep, _ = make_report(s, mdir, root, "explained", equivalence=EQUIV_BAD)
    assert rep["verdict"] == VERDICT_FAILED and rep["unexplained"] == 2
    assert state(s, mdir, root) == "failed"


def test_matcher_inputs_use_raw_columns():
    inp = matcher_inputs({"Organizations": "Infosys; TCS", "Locations": INDIA_LOC,
                          "Extras": "<PAGE_TITLE>Infosys &amp; TCS  rise</PAGE_TITLE>"}, "IN")
    assert inp == {"title": "Infosys & TCS rise", "organizations": ["infosys", "tcs"], "india": True}
    assert matcher_inputs({"Organizations": None, "Locations": None, "Extras": None}, "IN") == \
        {"title": None, "organizations": [], "india": False}


# --- evidence binding

@pytest.mark.parametrize("target,expect", [
    ("pilot_manifest", "report_invalid"), ("reference_file", "report_invalid"),
    ("reference_manifest", "report_invalid"), ("fetch_manifest", "report_invalid"),
    ("comparison_script", "report_invalid"), ("library_code", "report_invalid"),
    ("entity_config", "report_invalid"), ("bq_config", "report_invalid")])
def test_modified_inputs_invalidate_the_report(tmp_path, target, expect):
    s, mdir, root, _ = authorised_env(tmp_path)
    pid = pilot_dataset_id(s, mdir)
    paths = {"pilot_manifest": mdir / f"{pid}.json",
             "reference_file": root / "data/processed/news/gdelt_feasibility/matches_test.parquet",
             "reference_manifest": mdir / REFERENCE_MANIFEST, "fetch_manifest": mdir / FETCH_MANIFEST,
             "comparison_script": root / "scripts/gdelt_bq_pilot_compare.py",
             "library_code": root / "src/atrp/data/gdelt_bq.py", "entity_config": root / ENTITY_CONFIG}
    if target == "bq_config":
        p = s.source_path
        p.write_text(p.read_text(encoding="utf-8").replace("cumulative_max_bytes: 400000000000",
                                                           "cumulative_max_bytes: 300000000000"), encoding="utf-8")
    else:
        p = paths[target]
        p.write_bytes(p.read_bytes() + b" ")
    st = pilot_gate_status(s, mdir, PF.sha256(), root)
    assert st["state"] == expect and "evidence" in st["detail"]
    assert_refused_without_bigquery(s, mdir, root, expect)


def test_flipping_only_the_authorisation_flag_keeps_evidence_valid(tmp_path):
    s, mdir, root = gate_env(tmp_path, authorised=False)
    run_month(s, mdir, FakeRunner(), s.pilot_month, root=root)
    _, path = make_report(s, mdir, root, "exact")
    approve(s, path)
    assert state(s, mdir, root) == "authorisation_incomplete"
    s2 = load_bq_settings(write_settings(root, full_extraction_authorised=True), root=root)
    assert state(s2, mdir, root) == "authorised"


def test_modified_pilot_parquet_is_refused(tmp_path):
    s, mdir, root, _ = authorised_env(tmp_path)
    f = next(s.output_dir.glob("*.parquet"))
    f.write_bytes(f.read_bytes() + b"x")
    assert_refused_without_bigquery(s, mdir, root, "SHA-256")


def test_report_modified_after_approval_is_refused(tmp_path):
    s, mdir, root, path = authorised_env(tmp_path)
    path.write_bytes(path.read_bytes() + b"\n")                        # still valid JSON, different hash
    assert state(s, mdir, root) == "approval_invalid"
    assert_refused_without_bigquery(s, mdir, root, "report_sha256")


def test_report_missing_evidence_is_refused(tmp_path):
    s, mdir, root = gate_env(tmp_path, authorised=True)
    run_month(s, mdir, FakeRunner(), s.pilot_month, root=root)
    rep, _ = make_report(s, mdir, root, "exact")
    del rep["evidence"]["comparison_code"]
    rep["dataset_id"] = "gdelt_bq_pilot_compare_20261113T020000IST"
    write_pilot_report(rep, mdir)
    assert state(s, mdir, root) == "report_invalid"


def test_stale_report_for_another_dataset(tmp_path):
    s, mdir, root = gate_env(tmp_path, authorised=True)
    run_month(s, mdir, FakeRunner(), s.pilot_month, root=root)
    rep, _ = make_report(s, mdir, root, "exact")
    rep["pilot_manifest"], rep["dataset_id"] = "gdelt_bq_2020-07_20991231T000000IST", \
        "gdelt_bq_pilot_compare_20261113T020000IST"
    other = write_pilot_report(rep, mdir)
    (mdir / "gdelt_bq_pilot_compare_20261113T010000IST.json").unlink()  # only the stale report remains
    assert state(s, mdir, root) == "no_report"                         # reports of other extracts are ignored
    approve(s, other)                                                  # approving it does not help
    st = pilot_gate_status(s, mdir, PF.sha256(), root)
    assert st["state"] == "approval_invalid" and "stale" in st["detail"]


def test_missing_and_malformed_approval_records(tmp_path):
    s, mdir, root = gate_env(tmp_path, authorised=True)
    run_month(s, mdir, FakeRunner(), s.pilot_month, root=root)
    _, path = make_report(s, mdir, root, "exact")
    assert not approval_path(s).exists() and state(s, mdir, root) == "exact_match_pending_review"
    for over in ({"approved_by": ""}, {"report_sha256": "abc"}, {"authorise_full_extraction": "yes"},
                 {"approved_on": "13 Nov"}, {"report_dataset_id": "gdelt_bq_pilot_compare_x"}):
        approve(s, path, **over)
        assert state(s, mdir, root) == "approval_invalid", over


def test_approval_bound_to_another_report(tmp_path):
    s, mdir, root = gate_env(tmp_path, authorised=True)
    run_month(s, mdir, FakeRunner(), s.pilot_month, root=root)
    _, first = make_report(s, mdir, root, "exact", stamp="20261113T010000")
    _, second = make_report(s, mdir, root, "exact", stamp="20261113T020000")
    approve(s, first, report_sha256=evidence_sha256(second))           # names one report, hash of the other
    st = pilot_gate_status(s, mdir, PF.sha256(), root)
    assert st["state"] == "approval_invalid" and "report_sha256" in st["detail"]


def test_authorised_extracts_non_pilot_and_caps_still_apply(tmp_path):
    s, mdir, root, _ = authorised_env(tmp_path, "explained")
    fr = FakeRunner(result=table([row(rid="20230510000000-1", d=20230510000000,
                                      part=datetime(2023, 5, 10, tzinfo=timezone.utc))]))
    r = run_month(s, mdir, fr, NON_PILOT, stamp="20261113T030000", root=root)
    assert r.status == "extracted" and [c[0] for c in fr.calls] == ["dry_run", "execute", "fetch"]
    fr2 = FakeRunner(est=11 * GB)
    with pytest.raises(GdeltBqError, match="per-query cap"):
        run_month(s, mdir, fr2, "2023-06", root=root)
    assert [c[0] for c in fr2.calls] == ["dry_run"]


# --- stable hashes and partial reports

def test_evidence_hash_normalises_text_line_endings_only(tmp_path):
    for suffix in (".py", ".yaml", ".json"):
        lf, crlf = tmp_path / f"lf{suffix}", tmp_path / f"crlf{suffix}"
        lf.write_bytes(b"a: 1\nb: 2\n")
        crlf.write_bytes(b"a: 1\r\nb: 2\r\n")
        assert evidence_sha256(lf) == evidence_sha256(crlf)
    lf.write_bytes(b"a: 1\nb: 3\n")
    assert evidence_sha256(lf) != evidence_sha256(crlf)               # content changes still detected
    pa_lf, pa_crlf = tmp_path / "a.parquet", tmp_path / "b.parquet"
    pa_lf.write_bytes(b"PAR1\nxx")
    pa_crlf.write_bytes(b"PAR1\r\nxx")
    assert evidence_sha256(pa_lf) == file_sha256(pa_lf)                # binary: byte-exact
    assert evidence_sha256(pa_lf) != evidence_sha256(pa_crlf)


def test_crlf_conversion_of_text_evidence_keeps_authorisation(tmp_path):
    s, mdir, root, _ = authorised_env(tmp_path)
    for p in [root / r for r in COMPARISON_CODE] + [root / ENTITY_CONFIG, mdir / REFERENCE_MANIFEST,
                                                    mdir / FETCH_MANIFEST, s.source_path]:
        p.write_bytes(p.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))   # as a Git checkout would
    assert state(s, mdir, root) == "authorised"


def test_leftover_partial_report_is_a_controlled_refusal(tmp_path):
    s, mdir, root = gate_env(tmp_path, authorised=True)
    run_month(s, mdir, FakeRunner(), s.pilot_month, root=root)
    partial = mdir / "gdelt_bq_pilot_compare_20261113T000000IST.json.partial"
    partial.write_bytes(b"{")
    with pytest.raises(GdeltBqError, match="interrupted pilot report write"):
        make_report(s, mdir, root, "exact")
    assert partial.read_bytes() == b"{"                                # never deleted or overwritten
    partial.unlink()
    rep, path = make_report(s, mdir, root, "exact")
    with pytest.raises(GdeltBqError, match="refusing to overwrite"):
        write_pilot_report(rep, mdir)


# --- runner-level cost enforcement (the real EnforcingRunner code; only the raw calls are fake)

def pilot_runner(tmp_path, **kw):
    tmp_path.mkdir(parents=True, exist_ok=True)
    s, mdir, root = gate_env(tmp_path, authorised=False)
    fr = bind(FakeRunner(**kw), s, s.pilot_month, mdir, root)
    return s, mdir, root, fr, build_sql(s, find_month(s, s.pilot_month), PF)


def test_runner_execute_requires_prior_dry_run(tmp_path):
    s, _, _, fr, sql = pilot_runner(tmp_path)
    with pytest.raises(GdeltBqError, match="dry run of the same SQL"):
        fr.execute(sql)
    assert fr.calls == [] and not s.job_log.exists()
    fr.dry_run(sql)
    fr.execute(sql)
    with pytest.raises(GdeltBqError, match="dry run of the same SQL"):  # one execution per dry run
        fr.execute(sql)


def test_runner_ignores_unlimited_caller_cap(tmp_path):
    s, _, _, fr, sql = pilot_runner(tmp_path)
    fr.dry_run(sql)
    fr.execute(sql, 10 ** 15)
    assert ("execute", 10 * GB) in fr.calls
    fr.dry_run(sql)
    fr.execute(sql, 2 * GB)                                            # a caller value can only lower the cap
    assert ("execute", 2 * GB) in fr.calls
    with pytest.raises(GdeltBqError, match="positive"):
        fr.dry_run(sql)
        fr.execute(sql, 0)


def test_runner_enforces_caps_directly(tmp_path):
    s, _, _, fr, sql = pilot_runner(tmp_path, est=11 * GB)
    fr.dry_run(sql)
    with pytest.raises(GdeltBqError, match="per-query cap"):
        fr.execute(sql)
    assert [c[0] for c in fr.calls] == ["dry_run"] and not s.job_log.exists()
    s2, _, _, fr2, sql2 = pilot_runner(tmp_path / "b")
    append_job_log(s2.job_log, {"month": "2019-09", "bytes_billed": 397 * GB})
    fr2.dry_run(sql2)
    with pytest.raises(GdeltBqError, match="cumulative"):
        fr2.execute(sql2)
    assert [c[0] for c in fr2.calls] == ["dry_run"]
    s3, _, _, fr3, sql3 = pilot_runner(tmp_path / "c")
    append_job_log(s3.job_log, {"month": "2019-09", "bytes_billed": 396 * GB})   # valid entry: 396 GB billed
    fr3.dry_run(sql3)
    fr3.execute(sql3)
    assert ("execute", 4 * GB) in fr3.calls                             # min(10 GB, 400 - 396 GB)


@pytest.mark.parametrize("bad,msg", [
    ({"bytes_billed": -1}, "non-negative integer"),
    ({"bytes_billed": 1.5}, "non-negative integer"),
    ({"bytes_billed": "5"}, "non-negative integer"),
    ({"bytes_billed": True}, "non-negative integer"),
    ({"bytes_billed": None}, "'dry_run_bytes' missing"),
    ({"month": "2019-09"}, "'dry_run_bytes' missing"),
    ({"event": "refund", "submit_id": "a"}, "unknown event"),
    ({"event": "submitted", "submit_id": "a", "dry_run_bytes": 1}, "'maximum_bytes_billed' missing"),
    ({"event": "submitted", "submit_id": "a", "maximum_bytes_billed": -5, "dry_run_bytes": 1}, "non-negative"),
    ({"event": "submitted", "maximum_bytes_billed": 5, "dry_run_bytes": 1}, "submit_id missing"),
    ({"event": "completed", "submit_id": "zz", "dry_run_bytes": 1, "bytes_billed": 1}, "without a single earlier"),
])
def test_job_log_rejects_malformed_entries(tmp_path, bad, msg):
    p = tmp_path / "log.jsonl"
    append_job_log(p, {"month": "2019-09", "bytes_billed": 300 * GB})
    append_job_log(p, bad)
    with pytest.raises(GdeltBqError, match=msg):
        cumulative_billed(read_job_log(p))


def test_job_log_rejects_duplicate_and_double_completion(tmp_path):
    base = {"event": "submitted", "submit_id": "a", "maximum_bytes_billed": 10, "dry_run_bytes": 4}
    with pytest.raises(GdeltBqError, match="duplicate"):
        cumulative_billed([base, dict(base)])
    done = {"event": "completed", "submit_id": "a", "dry_run_bytes": 4, "bytes_billed": 3}
    with pytest.raises(GdeltBqError, match="without a single earlier"):
        cumulative_billed([base, done, dict(done)])
    assert cumulative_billed([base, done]) == 3
    assert cumulative_billed([base, {**done, "bytes_billed": None}]) == 4    # no billed figure: the estimate


def test_malformed_log_blocks_execution_before_submission(tmp_path):
    s, _, _, fr, sql = pilot_runner(tmp_path)
    append_job_log(s.job_log, {"month": "2019-09", "bytes_billed": -390 * GB})   # would hide 390 GB if trusted
    fr.dry_run(sql)
    with pytest.raises(GdeltBqError, match="non-negative integer"):
        fr.execute(sql)
    assert [c[0] for c in fr.calls] == ["dry_run"]
    assert len(read_job_log(s.job_log)) == 1                            # nothing reserved, log untouched


# --- cross-process budget lock

LOCK_HOLDER = r"""
import sys, time
from pathlib import Path
from atrp.data.gdelt_bq import _BudgetLock
log, ready, hold = Path(sys.argv[1]), Path(sys.argv[2]), float(sys.argv[3])
with _BudgetLock(log, 5):
    ready.write_text("held")
    time.sleep(hold)
"""


def start_holder(tmp_path, job_log, hold):
    import subprocess
    script, ready = tmp_path / "hold.py", tmp_path / "ready.txt"
    script.write_text(LOCK_HOLDER, encoding="utf-8")
    proc = subprocess.Popen([sys.executable, str(script), str(job_log), str(ready), str(hold)])
    import time
    deadline = time.monotonic() + 60
    while not ready.exists():
        assert proc.poll() is None, "lock holder exited early"
        assert time.monotonic() < deadline, "lock holder did not start"
        time.sleep(0.05)
    return proc


def test_budget_lock_blocks_a_concurrent_process_before_submission(tmp_path):
    s, _, _, fr, sql = pilot_runner(tmp_path / "w")
    proc = start_holder(tmp_path, s.job_log, hold=30)
    try:
        fr.budget_lock_timeout_s = 0.5
        fr.dry_run(sql)
        with pytest.raises(GdeltBqError, match="budget lock .* held by another"):
            fr.execute(sql)
        assert [c[0] for c in fr.calls] == ["dry_run"] and not s.job_log.exists()   # nothing reserved or submitted
    finally:
        proc.kill()
        proc.wait(timeout=30)
    fr.dry_run(sql)                                                    # a killed holder releases the lock (OS)
    fr.execute(sql)
    assert [e["event"] for e in read_job_log(s.job_log)] == ["submitted", "completed"]
    assert s.job_log.with_name(s.job_log.name + ".lock").exists()      # lock file kept, never deleted


def test_concurrent_reservation_is_seen_by_the_next_runner(tmp_path):
    """The reservation written under the lock counts at its full cap, so a second runner (e.g. in another process)
    that checks the budget afterwards cannot spend the same remaining bytes."""
    s, mdir, root = gate_env(tmp_path, authorised=False)
    append_job_log(s.job_log, {"month": "2019-09", "bytes_billed": 391 * GB})
    sql = build_sql(s, find_month(s, s.pilot_month), PF)

    class Hangs(FakeRunner):                                           # first process: submitted, never completes
        def _raw_execute(self, sql, cap):
            raise KeyboardInterrupt

    first = bind(Hangs(est=5 * GB), s, s.pilot_month, mdir, root)
    first.dry_run(sql)
    with pytest.raises(KeyboardInterrupt):
        first.execute(sql)
    assert cumulative_billed(read_job_log(s.job_log)) == 391 * GB + 9 * GB    # reserved at its full cap
    second = bind(FakeRunner(est=5 * GB), s, s.pilot_month, mdir, root)
    second.dry_run(sql)
    with pytest.raises(GdeltBqError, match="cumulative"):
        second.execute(sql)
    assert [c[0] for c in second.calls] == ["dry_run"]


# --- stable news.yaml check (pilot comparison) and evidence binding

def test_recorded_hash_matches_is_line_ending_stable_but_content_strict(tmp_path):
    p = tmp_path / "news.yaml"
    p.write_bytes(b"aliases:\n  INFY.NS: [infosys]\n")
    recorded = file_sha256(p)                                          # as the reference manifest recorded it (LF)
    p.write_bytes(b"aliases:\r\n  INFY.NS: [infosys]\r\n")              # after a CRLF checkout
    assert recorded_hash_matches(p, recorded)
    p.write_bytes(b"aliases:\r\n  INFY.NS: [infosys, infy]\r\n")        # genuine content change
    assert not recorded_hash_matches(p, recorded)
    q = tmp_path / "x.parquet"
    q.write_bytes(b"PAR1\nxx")
    rq = file_sha256(q)
    q.write_bytes(b"PAR1\r\nxx")
    assert not recorded_hash_matches(q, rq)                            # binary: byte-exact only


def _reference_root(tmp_path, news_bytes):
    root = tmp_path / "proj"
    (root / "config").mkdir(parents=True)
    (root / ENTITY_CONFIG).write_bytes(news_bytes)
    mdir = root / "manifests"
    mdir.mkdir()
    rel = "data/processed/news/ref.parquet"
    (root / rel).parent.mkdir(parents=True)
    pq.write_table(pa.table({"day": ["20200715"] * len(REF_IDS), "record_id": sorted(REF_IDS),
                             "ticker": ["INFY.NS"] * len(REF_IDS)}), root / rel)
    (mdir / REFERENCE_MANIFEST).write_text(json.dumps({
        "filters": {"entity_config_sha256": file_sha256(root / ENTITY_CONFIG)},
        "outputs": [{"path": rel, "sha256": file_sha256(root / rel)}],
        "days": [{"day_utc": "20200715", "matched_records": 828}]}), encoding="utf-8")
    return root, mdir


def test_pilot_compare_reference_check_is_line_ending_stable(tmp_path, monkeypatch):
    sys.path.insert(0, str(PROJECT_ROOT / "scripts"))
    import gdelt_bq_pilot_compare as cmp_script
    root, mdir = _reference_root(tmp_path, b"aliases:\n  INFY.NS: [infosys]\n")
    monkeypatch.setattr(cmp_script, "PROJECT_ROOT", root)
    ids, _ = cmp_script._load_reference(mdir)
    assert len(ids) == 828
    (root / ENTITY_CONFIG).write_bytes(b"aliases:\r\n  INFY.NS: [infosys]\r\n")     # CRLF checkout: same result
    assert cmp_script._load_reference(mdir)[0] == ids
    (root / ENTITY_CONFIG).write_bytes(b"aliases:\n  INFY.NS: [infosys, infy]\n")    # content change: refused
    with pytest.raises(GdeltBqError, match="different config/news.yaml"):
        cmp_script._load_reference(mdir)


def test_report_entity_evidence_is_the_canonical_hash(tmp_path):
    s, mdir, root = gate_env(tmp_path, authorised=True)
    run_month(s, mdir, FakeRunner(), s.pilot_month, root=root)
    rep, _ = make_report(s, mdir, root, "exact")
    news = root / ENTITY_CONFIG
    assert rep["evidence"]["entity_config"]["sha256"] == evidence_sha256(news)
    assert b"\r" not in news.read_bytes() and evidence_sha256(news) == file_sha256(news)   # LF file: same value
    news.write_bytes(news.read_bytes().replace(b"\n", b"\r\n"))
    assert state(s, mdir, root) == "exact_match_pending_review"       # still bound after a CRLF conversion
    news.write_bytes(news.read_bytes() + b"# changed\r\n")
    assert state(s, mdir, root) == "report_invalid"                    # content change breaks the binding


def test_runner_logs_submission_before_executing(tmp_path):
    seen = []

    class Spy(FakeRunner):
        def _raw_execute(self, sql, cap):
            seen.extend(read_job_log(self.permit.settings.job_log))
            return super()._raw_execute(sql, cap)

    s, mdir, root = gate_env(tmp_path, authorised=False)
    fr = bind(Spy(), s, s.pilot_month, mdir, root)
    sql = build_sql(s, find_month(s, s.pilot_month), PF)
    fr.dry_run(sql)
    fr.execute(sql)
    assert [e["event"] for e in seen] == ["submitted"]
    assert [e["event"] for e in read_job_log(s.job_log)] == ["submitted", "completed"]


def test_runner_crash_is_counted_at_full_cap(tmp_path):
    s, _, _, fr, sql = pilot_runner(tmp_path, raise_on_execute=ConnectionError("network down"))
    fr.dry_run(sql)
    with pytest.raises(GdeltBqError, match="submission failed"):
        fr.execute(sql)
    log = read_job_log(s.job_log)
    assert [e["event"] for e in log] == ["submitted"]
    assert cumulative_billed(log) == 10 * GB                            # conservative: the full maximum_bytes_billed


def test_extract_month_requires_an_enforcing_runner_for_the_same_settings(tmp_path):
    s, mdir, root = gate_env(tmp_path, authorised=False)

    class Plain:
        def dry_run(self, sql):
            pytest.fail("must not be called")

    with pytest.raises(GdeltBqError, match="EnforcingRunner"):
        extract_month(s, find_month(s, "2020-07"), runner=Plain(), news_cfg=CFG, news_config_path=NEWS,
                      manifests_dir=mdir, execute=True, stamp="x", created_at="y", root=root)
    (tmp_path / "b").mkdir()
    s2 = load_bq_settings(write_settings(tmp_path / "b", cumulative_max_bytes=300 * GB), root=tmp_path / "b")
    fr = bind(FakeRunner(), s2, "2020-07", mdir, root)
    with pytest.raises(GdeltBqError, match="different extraction settings"):
        run_month(s, mdir, fr, "2020-07", root=root)
    assert fr.calls == []


# --- permit integrity

def test_permit_copies_reconstructions_and_alterations_rejected(tmp_path):
    s, mdir, root = gate_env(tmp_path, authorised=False)
    p = authorise_execution(s, [find_month(s, s.pilot_month)], CFG, mdir, root)
    FakeRunner(permit=p)                                               # the issued object itself is accepted
    non_pilot_sha = sha256_text(build_sql(s, find_month(s, NON_PILOT), PF))
    with pytest.raises((TypeError, GdeltBqError)):                    # deep copy impossible, or rejected
        FakeRunner(permit=copy.deepcopy(p))
    forged = [dataclasses.replace(p), copy.copy(p),
              ExecutionPermit(p.months, p.sql_months, p.settings),
              dataclasses.replace(p, sql_months=MappingProxyType({**p.sql_months, non_pilot_sha: NON_PILOT}))]
    for f in forged:
        with pytest.raises(GdeltBqError, match="ExecutionPermit"):
            FakeRunner(permit=f)
    runner = FakeRunner(permit=p)
    object.__setattr__(p, "sql_months", MappingProxyType({**p.sql_months, non_pilot_sha: NON_PILOT}))
    with pytest.raises(GdeltBqError, match="altered"):
        runner.dry_run(build_sql(s, find_month(s, NON_PILOT), PF))
    assert runner.calls == []


def test_modified_sql_is_rejected(tmp_path):
    s, _, _, fr, sql = pilot_runner(tmp_path)
    for bad in (sql + " ", sql.replace("2020-06-30", "2020-06-29"), "SELECT 1",
                build_sql(s, find_month(s, NON_PILOT), PF)):
        with pytest.raises(GdeltBqError, match="not covered"):
            fr.dry_run(bad)
    assert fr.calls == []


class FakeClient:
    instances = []

    def __init__(self, project=None, credentials=None):
        self.calls = []
        FakeClient.instances.append(self)

    def query(self, sql, job_config=None):
        self.calls.append((sql, getattr(job_config, "maximum_bytes_billed", None),
                           getattr(job_config, "dry_run", None)))

        class J:
            job_id, location, state = "job_g", "US", "DONE"
            total_bytes_processed = total_bytes_billed = 4 * GB
            cache_hit, created, ended = False, None, None

            def result(self):
                return self
        return J()


@pytest.fixture
def fake_google(monkeypatch):
    from google.cloud import bigquery
    import google_auth_oauthlib.flow as flow
    FakeClient.instances = []
    monkeypatch.setattr(bigquery, "Client", FakeClient)
    monkeypatch.setattr(flow, "InstalledAppFlow", None)                # any login attempt would crash the test
    return FakeClient


def test_direct_runner_and_login_refused_without_issued_permit(fake_google, tmp_path):
    s, mdir, root = gate_env(tmp_path, authorised=False)
    p = authorise_execution(s, [find_month(s, s.pilot_month)], CFG, mdir, root)
    for bad in (None, "permit", object(), dataclasses.replace(p), ExecutionPermit(p.months, p.sql_months, p.settings)):
        with pytest.raises(GdeltBqError, match="ExecutionPermit"):
            GoogleBigQueryRunner("p", None, bad)
        with pytest.raises(GdeltBqError, match="ExecutionPermit"):
            load_user_credentials(tmp_path / "client.json", bad, token_path=tmp_path / "t.json")
    assert fake_google.instances == []                                 # no client created, no login


@pytest.mark.parametrize("authorised", [False, True])
def test_authorise_execution_refuses_non_pilot_before_anything(fake_google, tmp_path, authorised):
    s, mdir, root = gate_env(tmp_path, authorised)
    with pytest.raises(GdeltBqError, match="REFUSED"):
        authorise_execution(s, [find_month(s, NON_PILOT)], CFG, mdir, root)
    with pytest.raises(GdeltBqError, match="REFUSED"):
        authorise_execution(s, month_chunks(s.window_start, s.window_end), CFG, mdir, root)   # --all equivalent
    assert fake_google.instances == []


def test_google_runner_enforces_sql_caps_and_log(fake_google, tmp_path):
    s, mdir, root = gate_env(tmp_path, authorised=False)
    permit = authorise_execution(s, [find_month(s, s.pilot_month)], CFG, mdir, root)
    runner = GoogleBigQueryRunner("p", None, permit)
    client = fake_google.instances[0]
    for sql in (build_sql(s, find_month(s, NON_PILOT), PF), "SELECT 1"):
        with pytest.raises(GdeltBqError, match="not covered"):
            runner.dry_run(sql)
        with pytest.raises(GdeltBqError, match="not covered"):
            runner.execute(sql, GB)
    assert client.calls == []                                          # nothing submitted
    pilot_sql = build_sql(s, find_month(s, s.pilot_month), PF)
    with pytest.raises(GdeltBqError, match="dry run of the same SQL"):
        runner.execute(pilot_sql, 10 ** 15)
    assert runner.dry_run(pilot_sql) == 4 * GB
    job = runner.execute(pilot_sql, 10 ** 15)                           # caller asks for "unlimited"
    assert job.job_id == "job_g" and client.calls[-1][1] == 10 * GB    # BigQuery receives the 10 GB cap
    assert [e["event"] for e in read_job_log(s.job_log)] == ["submitted", "completed"]


def test_authorised_permit_covers_non_pilot_months(fake_google, tmp_path):
    s, mdir, root, _ = authorised_env(tmp_path)
    permit = authorise_execution(s, [find_month(s, NON_PILOT)], CFG, mdir, root)
    runner = GoogleBigQueryRunner("p", None, permit)
    assert runner.dry_run(build_sql(s, find_month(s, NON_PILOT), PF)) == 4 * GB


# --- CLI (isolated: temporary settings, manifests and project root; never the live repository state)

@pytest.fixture
def cli_env(tmp_path, monkeypatch):
    def make(authorised=False):
        s, mdir, root = gate_env(tmp_path, authorised)
        cli = _cli()
        monkeypatch.setattr(cli, "load_settings", lambda: SimpleNamespace(paths=SimpleNamespace(manifests_dir=mdir)))
        monkeypatch.setattr(cli, "load_bq_settings", lambda: s)
        monkeypatch.setattr(cli, "_news_cfg", lambda _s: CFG)
        monkeypatch.setattr(cli, "ROOT", root)
        return cli, s, mdir, root
    return make


NON_PILOT_ARGVS = [["extract", "--month", NON_PILOT, "--execute"], ["dry-run", "--month", NON_PILOT],
                   ["dry-run", "--all"], ["extract", "--all", "--execute"]]


@pytest.mark.parametrize("stage", ["pre_pilot", "pilot_no_report", "exact_pending_review", "approved_flag_false"])
@pytest.mark.parametrize("argv", NON_PILOT_ARGVS)
def test_cli_refuses_non_pilot_before_login(cli_env, monkeypatch, capsys, stage, argv):
    cli, s, mdir, root = cli_env(authorised=False)
    if stage != "pre_pilot":
        run_month(s, mdir, FakeRunner(), s.pilot_month, root=root)
    if stage in ("exact_pending_review", "approved_flag_false"):
        _, path = make_report(s, mdir, root, "exact")
        if stage == "approved_flag_false":
            approve(s, path)
    monkeypatch.setattr(cli, "_runner", lambda *a: pytest.fail("must refuse before any login or BigQuery client"))
    monkeypatch.setattr(cli, "extract_month", lambda *a, **k: pytest.fail("must refuse before extract_month"))
    assert cli.main(argv) == 1
    assert "REFUSED" in capsys.readouterr().err


_LIVE_DIRS = ("data/raw/gdelt_bq", "data/manifests", "config")   # live-project folders the CLI could write to


def _live_fingerprint() -> dict[str, tuple[int, str]]:
    """Read-only content fingerprint (size, SHA-256) of every file in the live folders; nothing is written."""
    import hashlib
    out = {}
    for d in _LIVE_DIRS:
        base = PROJECT_ROOT / d
        if base.is_dir():
            for p in sorted(base.rglob("*")):
                if p.is_file():
                    out[p.relative_to(PROJECT_ROOT).as_posix()] = (p.stat().st_size,
                                                                   hashlib.sha256(p.read_bytes()).hexdigest())
    return out


def test_cli_pilot_extraction_then_authorised_month(cli_env, monkeypatch, capsys):
    live_before = _live_fingerprint()
    cli, s, mdir, root = cli_env(authorised=True)
    made = []

    def runner(permit):                                                # no login: a fake behind the real policy
        fr = FakeRunner(permit=permit, result=None if permit.months == ("2020-07",) else table(
            [row(rid="20230510000000-1", d=20230510000000, part=datetime(2023, 5, 10, tzinfo=timezone.utc))]))
        made.append(fr)
        return fr

    monkeypatch.setattr(cli, "_runner", runner)
    assert cli.main(["extract", "--month", "2020-07", "--execute"]) == 0
    assert month_state(s, mdir, "2020-07", PF.sha256()) is not None
    assert cli.main(["extract", "--month", NON_PILOT, "--execute"]) == 1          # not reviewed yet
    _, path = make_report(s, mdir, root, "exact")
    approve(s, path)
    assert cli.main(["pilot-status"]) == 0 and "D47 gate state: authorised" in capsys.readouterr().out
    assert cli.main(["extract", "--month", NON_PILOT, "--execute"]) == 0
    assert month_state(s, mdir, NON_PILOT, PF.sha256()) is not None
    assert [e["month"] for e in completed(read_job_log(s.job_log))] == ["2020-07", NON_PILOT]
    # Nothing written to, modified in or deleted from the live project. (Since the real July 2020 pilot of
    # 2026-11-14, data/raw/gdelt_bq legitimately exists, so absence is no longer the right check.)
    assert _live_fingerprint() == live_before


def test_cli_pilot_status_isolated(cli_env, monkeypatch, capsys):
    cli, s, mdir, root = cli_env(authorised=False)
    monkeypatch.setattr(cli, "_runner", lambda *a: pytest.fail("pilot-status must not touch Google"))
    assert cli.main(["pilot-status"]) == 0
    assert "D47 gate state: pilot_not_extracted" in capsys.readouterr().out
    run_month(s, mdir, FakeRunner(), s.pilot_month, root=root)
    _, path = make_report(s, mdir, root, "explained")
    assert cli.main(["pilot-status"]) == 0
    out = capsys.readouterr().out
    assert "explained_differences_pending_review" in out and evidence_sha256(path) in out
    assert "raw-column equivalence" in out and "accept_explained_differences: false" in out
    assert not approval_path(s).exists()                               # printing the template writes nothing


def test_cli_template_is_printed_with_both_decisions_false():
    cli = _cli()
    t = cli.APPROVAL_TEMPLATE.format(name=APPROVAL_FILE_NAME, report="r", sha="0" * 64, verdict=VERDICT_EXACT)
    rec = yaml.safe_load(t)
    assert rec["accept_explained_differences"] is False and rec["authorise_full_extraction"] is False
    assert set(rec) == {"report_dataset_id", "report_sha256", "report_verdict", "accept_explained_differences",
                        "authorise_full_extraction", "approved_by", "approved_on", "note"}
