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

_TOP_KEYS = {"schema_version", "price_input", "strategies", "screener"}

# M5 screener rule (approved by the student at the S3 freeze, 2026-11-14). DISPLAY ONLY: it feeds no hypothesis test
# and no backtest. Every value is fixed to the one implemented semantics:
# - rule signal_consensus: rank by the number of the three frozen strategies whose target is 1 at as_of (0..3),
#   descending; ties by ma_trend_strength = sma_50 / sma_200 - 1 at as_of (signal_close; the frozen ma_50_200
#   windows), descending; then ticker, ascending (fully deterministic).
# - as_of latest_common_session: let D be the earliest data-end date (the requested end of each stock's current price
#   download) across the research universe; as_of is the latest TradingCalendar session <= D. Every stock is evaluated
#   at this same session.
# - universe research_universe: the 49 research stocks (TMPV excluded, D42); D41 eligibility is a displayed column
#   and never removes a row.
# - unranked listed_last_with_reason: a stock with no valid (verified, non-missing) signal_close at as_of, or with any
#   strategy or the 200-session SMA not yet ready, is listed after the ranked stocks with its reason; nothing is
#   imputed, forward-filled or carried over.
_SCREENER_KEYS = {"rule", "as_of", "universe", "primary_key", "tie_breakers", "unranked", "label"}
_SCREENER_FIXED = {"rule": "signal_consensus", "as_of": "latest_common_session", "universe": "research_universe",
                   "unranked": "listed_last_with_reason"}
_SCREENER_PRIMARY = {"name": "strategies_long", "order": "descending"}
_SCREENER_TIES = ({"name": "ma_trend_strength", "order": "descending"}, {"name": "ticker", "order": "ascending"})
_SCREENER_LABEL_MUST_CONTAIN = "not investment advice"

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
    screener: Mapping[str, Any]                          # M5 rule (display only), read-only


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


def _validate_screener(raw: Any) -> Mapping[str, Any]:
    where = "screener"
    if not isinstance(raw, Mapping):
        raise ConfigError(f"{where} must be a mapping, got {type(raw).__name__}")
    _keys(raw, _SCREENER_KEYS, where)
    for k, v in _SCREENER_FIXED.items():
        _fixed(raw[k], v, f"{where}.{k}")
    pk = raw["primary_key"]
    if not isinstance(pk, Mapping) or dict(pk) != _SCREENER_PRIMARY or any(type(x) is not str for x in pk.values()):
        raise ConfigError(f"{where}.primary_key = {pk!r} is not supported; the only implemented value is "
                          f"{_SCREENER_PRIMARY!r}")
    ties = raw["tie_breakers"]
    if (not isinstance(ties, list) or len(ties) != len(_SCREENER_TIES)
            or any(not isinstance(t, Mapping) or dict(t) != e for t, e in zip(ties, _SCREENER_TIES))):
        raise ConfigError(f"{where}.tie_breakers = {ties!r} is not supported; the only implemented value is "
                          f"{list(_SCREENER_TIES)!r} (in this order)")
    label = raw["label"]
    if not isinstance(label, str) or _SCREENER_LABEL_MUST_CONTAIN not in label.lower():
        raise ConfigError(f"{where}.label must be a string stating '{_SCREENER_LABEL_MUST_CONTAIN}'")
    return MappingProxyType({"rule": raw["rule"], "as_of": raw["as_of"], "universe": raw["universe"],
                             "primary_key": MappingProxyType(dict(pk)),
                             "tie_breakers": tuple(MappingProxyType(dict(t)) for t in ties),
                             "unranked": raw["unranked"], "label": label})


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
    screener = _validate_screener(raw["screener"])
    return StrategiesConfig(p, file_sha256(p), raw["schema_version"], raw["price_input"],
                            MappingProxyType(validated), screener)


def build_strategies(cfg: StrategiesConfig) -> dict[str, Strategy]:
    """Instantiate the implemented strategy for every configured name (file order)."""
    return {name: _SPECS[name][1](name, params) for name, params in cfg.strategies.items()}
