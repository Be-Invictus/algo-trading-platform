"""Load and validate ``config/settings.yaml`` into frozen, typed settings.

Design rules (CLAUDE.md, PLANNING §2):
- Parameters live in ``config/``, never as constants in code; this module only validates them.
- Unknown, missing or duplicate keys are errors, so a typo can't silently fall back to a default.
- Approved decisions are enforced at load time: integer shares and no leverage (D14),
  252 sessions/year (§6.3) and the Asia/Kolkata timezone.
- Paths are resolved relative to the project root and may not leave it.
- The SHA-256 of the file's bytes is recorded for run manifests.
"""
from __future__ import annotations

import hashlib
import math
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime, time
from pathlib import Path, PurePosixPath, PureWindowsPath
from types import MappingProxyType
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_SETTINGS_PATH = PROJECT_ROOT / "config" / "settings.yaml"

REQUIRED_TIMEZONE = "Asia/Kolkata"
REQUIRED_SESSIONS_PER_YEAR = 252


class ConfigError(ValueError):
    """Raised when a configuration file is missing, malformed or violates an approved rule."""


# ---------------------------------------------------------------- typed settings

@dataclass(frozen=True)
class StudyPeriod:
    start: date
    end: date | None  # None = latest available data (D1)
    warmup_start: date


@dataclass(frozen=True)
class Universe:
    index_name: str
    benchmark: str
    expected_constituents: int


@dataclass(frozen=True)
class UniverseReduction:
    """D41: pre-declared rule for studying fewer stocks (values are frozen by the decision)."""
    indicator_warmup_sessions: int
    min_valid_sessions: int
    steps: tuple[int, ...]
    order_file: Path


@dataclass(frozen=True)
class Market:
    timezone: str
    session_close: time
    sessions_per_year: int


@dataclass(frozen=True)
class Portfolio:
    initial_capital_inr: float
    allow_fractional: bool
    allow_leverage: bool
    cash_interest_rate: float


@dataclass(frozen=True)
class Paths:
    data_dir: Path
    raw_dir: Path
    processed_dir: Path
    manifests_dir: Path
    metadata_db: Path
    results_dir: Path


@dataclass(frozen=True)
class Settings:
    project_name: str
    study_period: StudyPeriod
    universe: Universe
    universe_reduction: UniverseReduction
    market: Market
    portfolio: Portfolio
    paths: Paths
    seeds: Mapping[str, int]
    source_path: Path
    source_sha256: str


# ---------------------------------------------------------------- YAML parsing

class _UniqueKeySafeLoader(yaml.SafeLoader):
    """SafeLoader that rejects duplicate mapping keys (PyYAML silently keeps the last one)."""


def _construct_unique_mapping(loader: yaml.SafeLoader, node: yaml.MappingNode, deep: bool = False) -> dict:
    loader.flatten_mapping(node)
    seen: set[Any] = set()
    for key_node, _ in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in seen:
            raise ConfigError(f"duplicate key {key!r} at line {key_node.start_mark.line + 1}")
        seen.add(key)
    return loader.construct_mapping(node, deep=deep)


_UniqueKeySafeLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_unique_mapping
)


def file_sha256(path: Path) -> str:
    """Return the hex SHA-256 of a file's bytes (used for config hashes in run manifests)."""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# ---------------------------------------------------------------- field validators

def _section(raw: Mapping[str, Any], key: str, fields: set[str], where: str = "") -> Mapping[str, Any]:
    name = f"{where}{key}"
    if key not in raw:
        raise ConfigError(f"missing required key '{name}'")
    value = raw[key]
    if not isinstance(value, Mapping):
        raise ConfigError(f"'{name}' must be a mapping, got {type(value).__name__}")
    _check_keys(value, fields, name)
    return value


def _check_keys(raw: Mapping[str, Any], expected: set[str], where: str) -> None:
    missing = sorted(expected - set(raw))
    unknown = sorted(set(raw) - expected)
    if missing:
        raise ConfigError(f"missing required key(s) in '{where}': {missing}")
    if unknown:
        raise ConfigError(f"unknown key(s) in '{where}': {unknown}")


def _str(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"'{name}' must be a non-empty string")
    return value


def _date(value: Any, name: str, allow_none: bool = False) -> date | None:
    if value is None and allow_none:
        return None
    if isinstance(value, datetime):  # datetime is a subclass of date: reject explicitly
        raise ConfigError(f"'{name}' must be a date (YYYY-MM-DD), not a datetime")
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    raise ConfigError(f"'{name}' must be a date in YYYY-MM-DD format, got {value!r}")


def _int(value: Any, name: str, minimum: int | None = None) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ConfigError(f"'{name}' must be an integer, got {value!r}")
    if minimum is not None and value < minimum:
        raise ConfigError(f"'{name}' must be >= {minimum}, got {value}")
    return value


def _float(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ConfigError(f"'{name}' must be a finite number, got {value!r}")
    return float(value)


def _bool(value: Any, name: str) -> bool:
    if not isinstance(value, bool):
        raise ConfigError(f"'{name}' must be true or false, got {value!r}")
    return value


_HHMM = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


def _hhmm(value: Any, name: str) -> time:
    if not isinstance(value, str):
        raise ConfigError(
            f"'{name}' must be a quoted \"HH:MM\" string, got {value!r} "
            "(unquoted 15:30 is parsed by YAML 1.1 as the integer 930)"
        )
    m = _HHMM.match(value)
    if not m:
        raise ConfigError(f"'{name}' must be HH:MM (24 h), got {value!r}")
    return time(int(m.group(1)), int(m.group(2)))


def _rel_path(value: Any, name: str, root: Path) -> Path:
    text = _str(value, name)
    if PureWindowsPath(text).is_absolute() or PureWindowsPath(text).drive or PurePosixPath(text).is_absolute():
        raise ConfigError(f"'{name}' must be relative to the project root, got {text!r}")
    resolved = (root / text).resolve()
    if not resolved.is_relative_to(root.resolve()):
        raise ConfigError(f"'{name}' must stay inside the project root, got {text!r}")
    return resolved


# ---------------------------------------------------------------- public API

_TOP_KEYS = {"project_name", "study_period", "universe", "universe_reduction", "market", "portfolio",
             "paths", "seeds"}

# D41 (approved 2026-11-10): frozen values; changing them requires a dated amendment.
D41_WARMUP_SESSIONS = 200
D41_MIN_VALID_SESSIONS = 252
D41_STEPS = (50, 40, 30, 20)


def load_settings(path: Path | str | None = None, root: Path | str | None = None) -> Settings:
    """Load, validate and freeze the global settings.

    Args:
        path: settings file; defaults to ``<project root>/config/settings.yaml``.
        root: directory that relative paths are resolved against; defaults to the project root.

    Raises:
        ConfigError: the file is missing, malformed, or violates an approved rule.
    """
    settings_path = Path(path) if path is not None else DEFAULT_SETTINGS_PATH
    root_path = Path(root) if root is not None else PROJECT_ROOT
    if not settings_path.is_file():
        raise ConfigError(f"settings file not found: {settings_path}")

    text = settings_path.read_text(encoding="utf-8")
    try:
        raw = yaml.load(text, Loader=_UniqueKeySafeLoader)  # noqa: S506 — SafeLoader subclass
    except yaml.YAMLError as exc:
        raise ConfigError(f"invalid YAML in {settings_path}: {exc}") from exc
    if not isinstance(raw, Mapping):
        raise ConfigError(f"{settings_path} must contain a mapping at the top level")
    _check_keys(raw, _TOP_KEYS, "<root>")

    sp = _section(raw, "study_period", {"start", "end", "warmup_start"})
    study = StudyPeriod(
        start=_date(sp["start"], "study_period.start"),
        end=_date(sp["end"], "study_period.end", allow_none=True),
        warmup_start=_date(sp["warmup_start"], "study_period.warmup_start"),
    )
    if study.end is not None and study.end <= study.start:
        raise ConfigError("study_period.end must be after study_period.start")
    if study.warmup_start > study.start:
        raise ConfigError("study_period.warmup_start must be on or before study_period.start")

    un = _section(raw, "universe", {"index_name", "benchmark", "expected_constituents"})
    universe = Universe(
        index_name=_str(un["index_name"], "universe.index_name"),
        benchmark=_str(un["benchmark"], "universe.benchmark"),
        expected_constituents=_int(un["expected_constituents"], "universe.expected_constituents", minimum=1),
    )
    if not universe.benchmark.startswith("^"):
        raise ConfigError("universe.benchmark must be a Yahoo index ticker starting with '^'")

    ur = _section(raw, "universe_reduction",
                  {"indicator_warmup_sessions", "min_valid_sessions", "steps", "order_file"})
    steps_raw = ur["steps"]
    if not isinstance(steps_raw, list) or not steps_raw:
        raise ConfigError("'universe_reduction.steps' must be a non-empty list of integers")
    reduction = UniverseReduction(
        indicator_warmup_sessions=_int(ur["indicator_warmup_sessions"],
                                       "universe_reduction.indicator_warmup_sessions", minimum=0),
        min_valid_sessions=_int(ur["min_valid_sessions"], "universe_reduction.min_valid_sessions", minimum=1),
        steps=tuple(_int(s, "universe_reduction.steps[]", minimum=1) for s in steps_raw),
        order_file=_rel_path(ur["order_file"], "universe_reduction.order_file", root_path),
    )
    if reduction.indicator_warmup_sessions != D41_WARMUP_SESSIONS:
        raise ConfigError(f"universe_reduction.indicator_warmup_sessions must be {D41_WARMUP_SESSIONS} (D41)")
    if reduction.min_valid_sessions != D41_MIN_VALID_SESSIONS:
        raise ConfigError(f"universe_reduction.min_valid_sessions must be {D41_MIN_VALID_SESSIONS} (D41)")
    if reduction.steps != D41_STEPS:
        raise ConfigError(f"universe_reduction.steps must be {list(D41_STEPS)} (D41: fixed steps, never below 20)")
    if reduction.steps[0] != universe.expected_constituents:
        raise ConfigError("universe_reduction.steps must start at universe.expected_constituents")

    mk = _section(raw, "market", {"timezone", "session_close", "sessions_per_year"})
    market = Market(
        timezone=_str(mk["timezone"], "market.timezone"),
        session_close=_hhmm(mk["session_close"], "market.session_close"),
        sessions_per_year=_int(mk["sessions_per_year"], "market.sessions_per_year"),
    )
    if market.timezone != REQUIRED_TIMEZONE:
        raise ConfigError(f"market.timezone must be {REQUIRED_TIMEZONE!r} (project convention)")
    if market.sessions_per_year != REQUIRED_SESSIONS_PER_YEAR:
        raise ConfigError(f"market.sessions_per_year must be {REQUIRED_SESSIONS_PER_YEAR} (PLANNING §6.3)")

    pf = _section(raw, "portfolio", {"initial_capital_inr", "allow_fractional", "allow_leverage", "cash_interest_rate"})
    portfolio = Portfolio(
        initial_capital_inr=_float(pf["initial_capital_inr"], "portfolio.initial_capital_inr"),
        allow_fractional=_bool(pf["allow_fractional"], "portfolio.allow_fractional"),
        allow_leverage=_bool(pf["allow_leverage"], "portfolio.allow_leverage"),
        cash_interest_rate=_float(pf["cash_interest_rate"], "portfolio.cash_interest_rate"),
    )
    if portfolio.initial_capital_inr <= 0:
        raise ConfigError("portfolio.initial_capital_inr must be positive")
    if portfolio.allow_fractional:
        raise ConfigError("portfolio.allow_fractional must be false (D14: integer shares only)")
    if portfolio.allow_leverage:
        raise ConfigError("portfolio.allow_leverage must be false (D14: no leverage)")
    if portfolio.cash_interest_rate < 0:
        raise ConfigError("portfolio.cash_interest_rate must be >= 0")

    path_keys = {"data_dir", "raw_dir", "processed_dir", "manifests_dir", "metadata_db", "results_dir"}
    pa = _section(raw, "paths", path_keys)
    paths = Paths(**{k: _rel_path(pa[k], f"paths.{k}", root_path) for k in sorted(path_keys)})

    seeds_raw = raw["seeds"]
    if not isinstance(seeds_raw, Mapping) or "global" not in seeds_raw:
        raise ConfigError("'seeds' must be a mapping containing at least 'global'")
    seeds = MappingProxyType(
        {_str(k, "seeds key"): _int(v, f"seeds.{k}", minimum=0) for k, v in seeds_raw.items()}
    )

    return Settings(
        project_name=_str(raw["project_name"], "project_name"),
        study_period=study,
        universe=universe,
        universe_reduction=reduction,
        market=market,
        portfolio=portfolio,
        paths=paths,
        seeds=seeds,
        source_path=settings_path.resolve(),
        source_sha256=file_sha256(settings_path),
    )
