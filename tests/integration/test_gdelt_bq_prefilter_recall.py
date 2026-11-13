"""D47 (A4): the SQL pre-filter is recall-safe on REAL GDELT records (offline).

For every record of the raw-file feasibility days 2020-07-15 and 2025-07-15 (SHA-256-verified, git-ignored files
under data/raw/gdelt_feasibility/), every record the local exact matcher maps to a research stock must also pass
the Python emulation of the SQL pre-filter (built from the same RE2 pattern strings). Skipped if the raw files are
not present. This is the offline counterpart of the pilot gate: it cannot test BigQuery's RE2 engine itself.
"""
from __future__ import annotations

import hashlib
import io
import json
import zipfile
from pathlib import Path

import pytest

from atrp.common.config import PROJECT_ROOT
from atrp.data.gdelt import GKG_FIELDS, GkgFormatError, clean_title, location_countries, parse_organizations, split_line
from atrp.data.gdelt_bq import PythonPrefilter, build_prefilter
from atrp.data.news_entities import EntityMatcher, load_news_config, match_record

FETCH = PROJECT_ROOT / "data" / "manifests" / "gdelt_feasibility_fetch_20261111T123038IST.json"
IDX = {f: i for i, f in enumerate(GKG_FIELDS)}
EXPECTED_MATCHED = {"20200715": 828, "20250715": 316}      # raw-file analysis (docs/data_sources.md §8.1)


@pytest.mark.parametrize("day", sorted(EXPECTED_MATCHED))
def test_every_locally_matched_record_passes_the_prefilter(day):
    if not FETCH.exists():
        pytest.skip("raw GDELT feasibility files not present")
    files = [f for f in json.loads(FETCH.read_text(encoding="utf-8"))["files"] if Path(f["path"]).parent.name == day]
    if len(files) != 96 or not all((PROJECT_ROOT / f["path"]).exists() for f in files):
        pytest.skip(f"raw files for {day} incomplete")
    cfg = load_news_config(PROJECT_ROOT / "config" / "news.yaml")
    matcher, pyf = EntityMatcher(cfg), PythonPrefilter(build_prefilter(cfg))
    matched = passed_matched = passed_total = records = 0
    misses = []
    for f in files:
        data = (PROJECT_ROOT / f["path"]).read_bytes()
        assert hashlib.sha256(data).hexdigest() == f["sha256"]
        with zipfile.ZipFile(io.BytesIO(data)) as zf, zf.open(zf.namelist()[0]) as fh:
            for line in io.TextIOWrapper(fh, encoding="utf-8", errors="replace"):
                try:
                    x = split_line(line)
                except GkgFormatError:
                    continue
                records += 1
                india = cfg.india_code in location_countries(x[IDX["V1Locations"]])
                raw_title, orgs = pyf.extract_title(x[IDX["V2ExtrasXML"]]), x[IDX["V1Organizations"]]
                p = pyf.passes(raw_title, orgs, india)
                passed_total += p
                if match_record(matcher, clean_title(raw_title), parse_organizations(orgs), india=india):
                    matched += 1
                    passed_matched += p
                    if not p:
                        misses.append((x[IDX["GKGRECORDID"]], clean_title(raw_title)))
    print(f"\n{day}: records {records:,}; locally matched {matched}; pass pre-filter {passed_total:,} "
          f"({passed_total / max(records, 1):.2%} of records would be returned)")
    assert matched == EXPECTED_MATCHED[day]           # same matcher result as the recorded analysis
    assert not misses, misses[:10]                    # recall-safe on every real matched record
    assert passed_matched == matched
