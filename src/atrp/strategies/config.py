"""Strict loader for ``config/strategies.yaml`` (M2-A9; D45, D50).

Every accepted file maps to exactly one implemented behaviour:
- exact key sets at every level (unknown, missing and duplicate keys are errors; no defaults, no coercion);
- exactly the three approved strategy names, each bound to its implemented ``kind``;
- enumerated settings accept only the implemented semantics (D50 decisions);
- numbers are type-checked (int means int, not bool or float), finite and in range; related settings must agree
  (warm-up = slow window, period + 1, or window; fast < slow; entry < exit).

Parameter VALUES (50, 200, 14, 30, 70, 20, 2.0, ...) are not hard-coded here: they live only in the frozen config
file (CLAUDE.md), whose SHA-256 is recorded for run manifests. Changing them needs approval and a dated amendment.
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

import yaml

from atrp.common.config import PROJECT_ROOT, ConfigError, _UniqueKeySafeLoader, file_sha256
from atrp.strategies.base import Strategy
from atrp.strategies.rules import BollingerStrategy, MovingAverageLevel, WilderRsiStrategy

DEFAULT_STRATEGIES_PATH = PROJECT_ROOT / "config" / "strategies.yaml"
SCHEMA_VERSION = 1
PRICE_INPUT = "signal_close"                                   # D50 P5c

_TOP_KEYS = {"schema_version", "price_input", "strategies"}

# name -> (kind, implementing class, exact key set, fixed-semantics settings)
_SPECS: dict[str, tuple[str, type[Strategy], set[str], dict[str, object]]] = {
    "ma_50_200": ("moving_average_level", MovingAverageLevel,
                  {"kind", "fast_window", "slow_window", "long_when", "tie_target", "warmup_valid_closes",
                   "at_readiness"},
                  {"long_when": "fast_above_slow", "tie_target": 0, "at_readiness": "apply_level_rule"}),
    "rsi_14": ("rsi_wilder", WilderRsiStrategy,
               {"kind", "period", "seed", "entry_below", "exit_above", "flat_window_rsi", "zero_loss_rsi",
                "warmup_valid_closes", "at_readiness"},
               {"seed": "simple_mean_first_period", "at_readiness": "flat_until_trigger"}),
    "bollinger_20_2": ("bollinger", BollingerStrategy,
                       {"kind", "window", "num_std", "std_ddof", "entry", "exit", "zero_std", "warmup_valid_closes",
                        "at_readiness"},
                       {"std_ddof": 0, "entry": "close_below_lower", "exit": "close_at_or_above_middle",
                        "zero_std": "no_special_case", "at_readiness": "flat_until_trigger"}),
}


@dataclass(frozen=True)
class StrategiesConfig:
    path: Path
    sha256: str
    schema_version: int
    price_input: str
    strategies: Mapping[str, Mapping[str, Any]]          # name -> read-only params, in file order


def _keys(raw: Mapping[str, Any], expected: set[str], where: str) -> None:
    missing, unknown = sorted(expected - set(raw)), sorted(set(raw) - expected)
    if missing:
        raise ConfigError(f"{where}: missing required key(s) {missing}")
    if unknown:
        raise ConfigError(f"{where}: unknown key(s) {unknown}")


def _int(v: Any, where: str, minimum: int) -> int:
    if type(v) is not int:
        raise ConfigError(f"{where} must be an integer, got {v!r} ({type(v).__name__})")
    if v < minimum:
        raise ConfigError(f"{where} must be >= {minimum}, got {v}")
    return v


def _num(v: Any, where: str, lo: float, hi: float | None = None, *, lo_open: bool = False) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise ConfigError(f"{where} must be a finite number, got {v!r}")
    if (v <= lo if lo_open else v < lo) or (hi is not None and v > hi):
        rng = f"{'(' if lo_open else '['}{lo}, {hi if hi is not None else 'inf'}]"
        raise ConfigError(f"{where} must be in {rng}, got {v}")
    return v


def _fixed(v: Any, expected: object, where: str) -> None:
    if type(v) is not type(expected) or v != expected:
        raise ConfigError(f"{where} = {v!r} is not supported; the only implemented value is {expected!r}")


def _validate_strategy(name: str, raw: Any) -> dict[str, Any]:
    where = f"strategies.{name}"
    if name not in _SPECS:
        raise ConfigError(f"{where}: unsupported strategy name; supported: {sorted(_SPECS)}")
    if not isinstance(raw, Mapping):
        raise ConfigError(f"{where} must be a mapping, got {type(raw).__name__}")
    kind, _, keys, fixed = _SPECS[name]
    _keys(raw, keys, where)
    _fixed(raw["kind"], kind, f"{where}.kind")
    for k, v in fixed.items():
        _fixed(raw[k], v, f"{where}.{k}")
    p = dict(raw)
    if kind == "moving_average_level":
        fast = _int(p["fast_window"], f"{where}.fast_window", 1)
        slow = _int(p["slow_window"], f"{where}.slow_window", 2)
        warm = _int(p["warmup_valid_closes"], f"{where}.warmup_valid_closes", 1)
        if not fast < slow:
            raise ConfigError(f"{where}: fast_window ({fast}) must be < slow_window ({slow})")
        if warm != slow:
            raise ConfigError(f"{where}: warmup_valid_closes ({warm}) must equal slow_window ({slow})")
    elif kind == "rsi_wilder":
        period = _int(p["period"], f"{where}.period", 2)
        warm = _int(p["warmup_valid_closes"], f"{where}.warmup_valid_closes", 1)
        entry = _num(p["entry_below"], f"{where}.entry_below", 0, 100)
        exit_ = _num(p["exit_above"], f"{where}.exit_above", 0, 100)
        _num(p["flat_window_rsi"], f"{where}.flat_window_rsi", 0, 100)
        _num(p["zero_loss_rsi"], f"{where}.zero_loss_rsi", 0, 100)
        if warm != period + 1:
            raise ConfigError(f"{where}: warmup_valid_closes ({warm}) must equal period + 1 ({period + 1})")
        if not entry < exit_:
            raise ConfigError(f"{where}: entry_below ({entry}) must be < exit_above ({exit_})")
    else:
        window = _int(p["window"], f"{where}.window", 2)
        warm = _int(p["warmup_valid_closes"], f"{where}.warmup_valid_closes", 1)
        _num(p["num_std"], f"{where}.num_std", 0, None, lo_open=True)
        if warm != window:
            raise ConfigError(f"{where}: warmup_valid_closes ({warm}) must equal window ({window})")
    return p


def load_strategies_config(path: Path | str | None = None) -> StrategiesConfig:
    """Load and strictly validate the strategy configuration; raises :class:`ConfigError` with the offending key."""
    p = Path(path) if path is not None else DEFAULT_STRATEGIES_PATH
    if not p.is_file():
        raise ConfigError(f"strategy config not found: {p}")
    try:
        raw = yaml.load(p.read_text(encoding="utf-8"), Loader=_UniqueKeySafeLoader)
    except yaml.YAMLError as exc:
        raise ConfigError(f"{p.name}: invalid YAML: {exc}") from None
    if not isinstance(raw, Mapping):
        raise ConfigError(f"{p.name}: top level must be a mapping, got {type(raw).__name__}")
    _keys(raw, _TOP_KEYS, p.name)
    if type(raw["schema_version"]) is not int or raw["schema_version"] != SCHEMA_VERSION:
        raise ConfigError(f"schema_version must be {SCHEMA_VERSION}, got {raw['schema_version']!r}")
    _fixed(raw["price_input"], PRICE_INPUT, "price_input")
    strategies = raw["strategies"]
    if not isinstance(strategies, Mapping):
        raise ConfigError(f"strategies must be a mapping, got {type(strategies).__name__}")
    unknown = sorted(set(strategies) - set(_SPECS))
    if unknown:
        raise ConfigError(f"strategies: unsupported strategy name(s) {unknown}; supported: {sorted(_SPECS)}")
    missing = sorted(set(_SPECS) - set(strategies))
    if missing:
        raise ConfigError(f"strategies: missing required strategy(ies) {missing}")
    validated = {name: MappingProxyType(_validate_strategy(name, cfg)) for name, cfg in strategies.items()}
    return StrategiesConfig(p, file_sha256(p), raw["schema_version"], raw["price_input"],
                            MappingProxyType(validated))


def build_strategies(cfg: StrategiesConfig) -> dict[str, Strategy]:
    """Instantiate the implemented strategy for every configured name (file order)."""
    return {name: _SPECS[name][1](name, params) for name, params in cfg.strategies.items()}
