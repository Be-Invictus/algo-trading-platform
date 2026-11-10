"""Unit tests for atrp.common.config (Phase 0). No network access."""
from __future__ import annotations

import copy
import dataclasses
import hashlib
from datetime import date, time
from pathlib import Path

import pytest
import yaml

from atrp.common.config import (
    DEFAULT_SETTINGS_PATH,
    PROJECT_ROOT,
    ConfigError,
    load_settings,
)

# ---------------------------------------------------------------- helpers

BASE_TEXT = DEFAULT_SETTINGS_PATH.read_text(encoding="utf-8")
BASE = yaml.safe_load(BASE_TEXT)


def write_cfg(tmp_path: Path, data: dict) -> Path:
    p = tmp_path / "settings.yaml"
    p.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return p


def variant(tmp_path: Path, section: str | None, key: str, value) -> Path:
    data = copy.deepcopy(BASE)
    target = data if section is None else data[section]
    if value is _DELETE:
        del target[key]
    else:
        target[key] = value
    return write_cfg(tmp_path, data)


_DELETE = object()


def load(p: Path, tmp_path: Path):
    return load_settings(p, root=tmp_path)


# ---------------------------------------------------------------- the real settings file

def test_project_settings_load_with_approved_values():
    s = load_settings()
    assert s.study_period.start == date(2015, 1, 1)          # D1
    assert s.study_period.end is None                        # D1: latest available
    assert s.study_period.warmup_start == date(2014, 1, 1)   # §6.5 warm-up
    assert s.universe.benchmark == "^NSEI"
    assert s.universe.expected_constituents == 50
    assert s.market.timezone == "Asia/Kolkata"
    assert s.market.session_close == time(15, 30)
    assert s.market.sessions_per_year == 252
    assert s.portfolio.initial_capital_inr == 1_000_000.0    # D14
    assert s.portfolio.allow_fractional is False
    assert s.portfolio.allow_leverage is False
    assert s.portfolio.cash_interest_rate == 0.0             # D20
    assert s.paths.metadata_db == (PROJECT_ROOT / "data" / "atrp.sqlite").resolve()  # D32


def test_paths_resolve_absolute_and_inside_root(tmp_path):
    s = load(write_cfg(tmp_path, BASE), tmp_path)
    for field in dataclasses.fields(s.paths):
        p = getattr(s.paths, field.name)
        assert p.is_absolute()
        assert p.is_relative_to(tmp_path.resolve())
    assert s.paths.raw_dir == (tmp_path / "data" / "raw").resolve()


def test_sha256_matches_file_bytes_and_changes_with_content(tmp_path):
    p = write_cfg(tmp_path, BASE)
    s1 = load(p, tmp_path)
    assert s1.source_sha256 == hashlib.sha256(p.read_bytes()).hexdigest()
    p2 = variant(tmp_path, "seeds", "global", 7)
    assert load(p2, tmp_path).source_sha256 != s1.source_sha256


def test_settings_are_immutable(tmp_path):
    s = load(write_cfg(tmp_path, BASE), tmp_path)
    with pytest.raises(dataclasses.FrozenInstanceError):
        s.portfolio.initial_capital_inr = 5.0  # type: ignore[misc]
    with pytest.raises(TypeError):
        s.seeds["global"] = 1  # type: ignore[index]


def test_iso_string_dates_accepted(tmp_path):
    data = copy.deepcopy(BASE)
    data["study_period"]["start"] = "2015-01-01"
    data["study_period"]["warmup_start"] = "2014-01-01"
    s = load(write_cfg(tmp_path, data), tmp_path)
    assert s.study_period.start == date(2015, 1, 1)


# ---------------------------------------------------------------- structural errors

def test_missing_file_raises(tmp_path):
    with pytest.raises(ConfigError, match="not found"):
        load_settings(tmp_path / "nope.yaml", root=tmp_path)


def test_top_level_must_be_mapping(tmp_path):
    p = tmp_path / "settings.yaml"
    p.write_text("- just\n- a list\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="mapping"):
        load(p, tmp_path)


def test_invalid_yaml_raises_config_error(tmp_path):
    p = tmp_path / "settings.yaml"
    p.write_text("study_period: [unclosed\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="invalid YAML"):
        load(p, tmp_path)


@pytest.mark.parametrize("section,key", [
    (None, "portfolio"),
    ("portfolio", "initial_capital_inr"),
    ("study_period", "warmup_start"),
    ("paths", "metadata_db"),
])
def test_missing_key_is_named(tmp_path, section, key):
    with pytest.raises(ConfigError, match=key):
        load(variant(tmp_path, section, key, _DELETE), tmp_path)


@pytest.mark.parametrize("section,key", [(None, "capitl"), ("portfolio", "allow_shorting")])
def test_unknown_key_rejected(tmp_path, section, key):
    with pytest.raises(ConfigError, match="unknown key"):
        load(variant(tmp_path, section, key, 1), tmp_path)


def test_duplicate_key_rejected(tmp_path):
    p = tmp_path / "settings.yaml"
    p.write_text(BASE_TEXT.replace("seeds:\n", "seeds:\n  global: 1\n", 1), encoding="utf-8")
    with pytest.raises(ConfigError, match="duplicate key 'global'"):
        load(p, tmp_path)


# ---------------------------------------------------------------- value errors

def test_unquoted_session_close_is_rejected(tmp_path):
    # YAML 1.1 parses unquoted 15:30 as the sexagesimal integer 930.
    p = tmp_path / "settings.yaml"
    p.write_text(BASE_TEXT.replace('session_close: "15:30"', "session_close: 15:30"), encoding="utf-8")
    assert yaml.safe_load(p.read_text(encoding="utf-8"))["market"]["session_close"] == 930
    with pytest.raises(ConfigError, match="quoted"):
        load(p, tmp_path)


@pytest.mark.parametrize("value", ["25:00", "3:30pm", "15-30"])
def test_bad_session_close_format(tmp_path, value):
    with pytest.raises(ConfigError, match="session_close"):
        load(variant(tmp_path, "market", "session_close", value), tmp_path)


def test_end_before_start_rejected(tmp_path):
    with pytest.raises(ConfigError, match="end must be after"):
        load(variant(tmp_path, "study_period", "end", date(2014, 12, 31)), tmp_path)


def test_warmup_after_start_rejected(tmp_path):
    with pytest.raises(ConfigError, match="warmup_start"):
        load(variant(tmp_path, "study_period", "warmup_start", date(2015, 6, 1)), tmp_path)


@pytest.mark.parametrize("value", ["2015/01/01", "yesterday", 20150101])
def test_malformed_date_rejected(tmp_path, value):
    with pytest.raises(ConfigError, match="study_period.start"):
        load(variant(tmp_path, "study_period", "start", value), tmp_path)


def test_datetime_instead_of_date_rejected(tmp_path):
    p = tmp_path / "settings.yaml"
    p.write_text(BASE_TEXT.replace("start: 2015-01-01 ", "start: 2015-01-01T09:15:00 "), encoding="utf-8")
    with pytest.raises(ConfigError, match="not a datetime"):
        load(p, tmp_path)


@pytest.mark.parametrize("key,msg", [
    ("allow_fractional", "integer shares"),
    ("allow_leverage", "no leverage"),
])
def test_fractional_and_leverage_forbidden(tmp_path, key, msg):
    with pytest.raises(ConfigError, match=msg):
        load(variant(tmp_path, "portfolio", key, True), tmp_path)


@pytest.mark.parametrize("value", ["false", 0, None])
def test_flags_must_be_real_booleans(tmp_path, value):
    with pytest.raises(ConfigError, match="true or false"):
        load(variant(tmp_path, "portfolio", "allow_leverage", value), tmp_path)


@pytest.mark.parametrize("value", [0, -1000.0, True, "10 lakh", float("nan")])
def test_initial_capital_must_be_positive_number(tmp_path, value):
    with pytest.raises(ConfigError, match="initial_capital_inr"):
        load(variant(tmp_path, "portfolio", "initial_capital_inr", value), tmp_path)


def test_sessions_per_year_must_be_252(tmp_path):
    with pytest.raises(ConfigError, match="252"):
        load(variant(tmp_path, "market", "sessions_per_year", 365), tmp_path)


def test_timezone_must_be_ist(tmp_path):
    with pytest.raises(ConfigError, match="Asia/Kolkata"):
        load(variant(tmp_path, "market", "timezone", "UTC"), tmp_path)


def test_benchmark_must_be_index_ticker(tmp_path):
    with pytest.raises(ConfigError, match="benchmark"):
        load(variant(tmp_path, "universe", "benchmark", "NIFTYBEES.NS"), tmp_path)


@pytest.mark.parametrize("value", [r"C:\data", "/tmp/data", "../outside", "data/../../escape"])
def test_paths_must_be_relative_and_inside_root(tmp_path, value):
    with pytest.raises(ConfigError, match="paths.data_dir"):
        load(variant(tmp_path, "paths", "data_dir", value), tmp_path)


@pytest.mark.parametrize("seeds", [{"other": 1}, {"global": -1}, {"global": 1.5}, [1, 2]])
def test_seeds_validated(tmp_path, seeds):
    with pytest.raises(ConfigError, match="seeds"):
        load(variant(tmp_path, None, "seeds", seeds), tmp_path)
