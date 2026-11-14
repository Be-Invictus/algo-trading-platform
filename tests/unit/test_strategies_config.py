"""M2 U5 (M2-A9): strict loader for config/strategies.yaml — exact schema, no defaults, no coercion, clear errors."""
from __future__ import annotations

import copy
from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest
import yaml

from atrp.common.config import PROJECT_ROOT, ConfigError, file_sha256
from atrp.strategies import BollingerStrategy, MovingAverageLevel, WilderRsiStrategy
from atrp.strategies.config import DEFAULT_STRATEGIES_PATH, build_strategies, load_strategies_config

APPROVED = yaml.safe_load(DEFAULT_STRATEGIES_PATH.read_text(encoding="utf-8"))
NAMES = ("ma_50_200", "rsi_14", "bollinger_20_2")


def write(tmp_path, data=None, text=None):
    p = tmp_path / "strategies.yaml"
    p.write_text(text if text is not None else yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return p


def variant(**changes):
    """Deep copy of the approved config with 'a.b.c' paths set (value DELETE removes the key)."""
    d = copy.deepcopy(APPROVED)
    for path, value in changes.items():
        *parents, last = path.split(".")
        node = d
        for k in parents:
            node = node[k]
        if value is DELETE:
            del node[last]
        else:
            node[last] = value
    return d


DELETE = object()


def refused(tmp_path, data=None, text=None, match=None):
    with pytest.raises(ConfigError, match=match):
        load_strategies_config(write(tmp_path, data, text))


# ------------------------------------------------------------------------------------------------ valid

def test_approved_file_loads_exactly():
    cfg = load_strategies_config()
    assert cfg.path == DEFAULT_STRATEGIES_PATH and cfg.sha256 == file_sha256(DEFAULT_STRATEGIES_PATH)
    assert (cfg.schema_version, cfg.price_input) == (1, "signal_close")
    assert tuple(cfg.strategies) == NAMES                                # file order
    assert {k: dict(v) for k, v in cfg.strategies.items()} == APPROVED["strategies"]   # nothing added or altered
    with pytest.raises(TypeError):
        cfg.strategies["rsi_14"]["period"] = 2                           # read-only
    with pytest.raises(TypeError):
        cfg.strategies["new"] = {}


def test_loading_is_deterministic():
    a, b = load_strategies_config(), load_strategies_config()
    assert a == b and a.sha256 == b.sha256


def test_build_maps_each_name_to_its_implemented_strategy():
    built = build_strategies(load_strategies_config())
    assert [type(s) for s in built.values()] == [MovingAverageLevel, WilderRsiStrategy, BollingerStrategy]
    assert [s.name for s in built.values()] == list(NAMES)


def test_built_strategies_behave_exactly_like_the_u3_strategies():
    closes = [300.0 - (i % 37) + 0.25 * i for i in range(260)]
    for i in (10, 11, 120):
        closes[i] = np.nan
    idx = pd.Index([date(2020, 1, 1) + timedelta(days=i) for i in range(260)], name="session_date")
    sig = pd.DataFrame({"signal_close": closes}, index=idx)
    built = build_strategies(load_strategies_config())
    direct = [MovingAverageLevel("ma_50_200", APPROVED["strategies"]["ma_50_200"]),
              WilderRsiStrategy("rsi_14", APPROVED["strategies"]["rsi_14"]),
              BollingerStrategy("bollinger_20_2", APPROVED["strategies"]["bollinger_20_2"])]
    for b, d in zip(built.values(), direct):
        pd.testing.assert_series_equal(b.generate_positions(sig), d.generate_positions(sig))


def test_parameter_values_come_from_the_file_not_from_code(tmp_path):
    d = variant(**{"strategies.ma_50_200.fast_window": 20, "strategies.ma_50_200.slow_window": 100,
                   "strategies.ma_50_200.warmup_valid_closes": 100, "strategies.rsi_14.entry_below": 25,
                   "strategies.bollinger_20_2.num_std": 2})                  # int num_std accepted, not coerced
    cfg = load_strategies_config(write(tmp_path, d))
    assert cfg.strategies["ma_50_200"]["slow_window"] == 100 and cfg.strategies["bollinger_20_2"]["num_std"] == 2
    assert type(cfg.strategies["bollinger_20_2"]["num_std"]) is int
    build_strategies(cfg)                                                # accepted by the strategy classes too


# ------------------------------------------------------------------------------------------------ file / top level

def test_file_level_errors(tmp_path):
    with pytest.raises(ConfigError, match="not found"):
        load_strategies_config(tmp_path / "nope.yaml")
    refused(tmp_path, text="strategies: [unclosed", match="invalid YAML")
    refused(tmp_path, text="", match="top level must be a mapping")
    refused(tmp_path, text="- a\n- b\n", match="top level must be a mapping")


@pytest.mark.parametrize("changes,match", [
    ({"screener": {}}, r"screener: missing required key\(s\)"),         # S3 freeze: section required and strict
    ({"screener": DELETE}, r"missing required key\(s\) \['screener'\]"),
    ({"hybrid": {}}, r"unknown key\(s\) \['hybrid'\]"),                  # M6 rule not added yet
    ({"schema_version": DELETE}, r"missing required key\(s\) \['schema_version'\]"),
    ({"price_input": DELETE}, "missing"),
    ({"strategies": DELETE}, "missing"),
    ({"schema_version": 2}, "schema_version must be 1"),
    ({"schema_version": "1"}, "schema_version must be 1"),
    ({"schema_version": 1.0}, "schema_version must be 1"),
    ({"schema_version": True}, "schema_version must be 1"),
    ({"price_input": "signal_open"}, "price_input = 'signal_open' is not supported"),
    ({"price_input": "close"}, "not supported"),
    ({"strategies": ["ma_50_200"]}, "strategies must be a mapping"),
    ({"strategies.macd_12_26": {"kind": "macd"}}, r"unsupported strategy name\(s\) \['macd_12_26'\]"),
    ({"strategies.rsi_14": DELETE}, r"missing required strategy\(ies\) \['rsi_14'\]"),
    ({"strategies.ma_50_200": [1, 2]}, "strategies.ma_50_200 must be a mapping"),
])
def test_top_level_and_strategy_set_errors(tmp_path, changes, match):
    refused(tmp_path, variant(**changes), match=match)


# ------------------------------------------------------------------------------------------------ duplicate keys

@pytest.mark.parametrize("old,new,match", [
    ("schema_version: 1\n", "schema_version: 1\nschema_version: 1\n", "duplicate key 'schema_version'"),
    ("  rsi_14:\n", "  rsi_14:\n    period: 14\n  rsi_14:\n", "duplicate key 'rsi_14'"),
    ("    period: 14", "    period: 14\n    period: 14", "duplicate key 'period'"),
    ("    long_when: fast_above_slow", "    long_when: fast_above_slow\n    long_when: fast_above_slow",
     "duplicate key 'long_when'"),
])
def test_duplicate_keys_are_refused(tmp_path, old, new, match):
    text = DEFAULT_STRATEGIES_PATH.read_text(encoding="utf-8")
    assert text.count(old) == 1
    refused(tmp_path, text=text.replace(old, new), match=match)


# ------------------------------------------------------------------------------------------------ keys per strategy

@pytest.mark.parametrize("name,key", [(n, k) for n in NAMES for k in APPROVED["strategies"][n]])
def test_every_key_is_required(tmp_path, name, key):
    refused(tmp_path, variant(**{f"strategies.{name}.{key}": DELETE}),
            match=rf"strategies\.{name}: missing required key\(s\) \['{key}'\]")


@pytest.mark.parametrize("name", NAMES)
def test_unknown_key_is_refused(tmp_path, name):
    refused(tmp_path, variant(**{f"strategies.{name}.lookback": 5}),
            match=rf"strategies\.{name}: unknown key\(s\) \['lookback'\]")


@pytest.mark.parametrize("name,kind", [("ma_50_200", "rsi_wilder"), ("rsi_14", "bollinger"),
                                       ("bollinger_20_2", "moving_average_level"), ("rsi_14", "RSI_WILDER")])
def test_name_must_use_its_implemented_kind(tmp_path, name, kind):
    refused(tmp_path, variant(**{f"strategies.{name}.kind": kind}), match=rf"strategies\.{name}\.kind")


# ------------------------------------------------------------------------------------------------ fixed semantics

@pytest.mark.parametrize("path,value", [
    ("ma_50_200.long_when", "fast_below_slow"),                     # the redundant D45 setting is still enforced
    ("ma_50_200.long_when", "FAST_ABOVE_SLOW"),
    ("ma_50_200.long_when", True),
    ("ma_50_200.long_when", None),
    ("ma_50_200.tie_target", 1),                                    # D50 P1
    ("ma_50_200.tie_target", "0"),
    ("ma_50_200.tie_target", 0.0),
    ("ma_50_200.tie_target", False),
    ("ma_50_200.at_readiness", "flat_until_trigger"),               # D50 P4 (MA)
    ("rsi_14.at_readiness", "apply_level_rule"),                    # D50 P4 (RSI)
    ("rsi_14.seed", "ema"),                                         # D50 P5a
    ("bollinger_20_2.std_ddof", 1),                                 # D50 P2
    ("bollinger_20_2.std_ddof", 0.0),
    ("bollinger_20_2.entry", "close_at_or_below_lower"),            # D50 P3
    ("bollinger_20_2.exit", "close_above_middle"),
    ("bollinger_20_2.zero_std", "special_case"),                    # D50 P5e
    ("bollinger_20_2.at_readiness", "apply_level_rule"),
])
def test_only_implemented_semantics_are_accepted(tmp_path, path, value):
    refused(tmp_path, variant(**{f"strategies.{path}": value}), match=rf"strategies\.{path} = .* is not supported")


# ------------------------------------------------------------------------------------------------ numbers

@pytest.mark.parametrize("path,value,match", [
    ("ma_50_200.fast_window", 50.0, "must be an integer"),
    ("ma_50_200.fast_window", "50", "must be an integer"),
    ("ma_50_200.fast_window", True, "must be an integer"),
    ("ma_50_200.fast_window", 0, ">= 1"),
    ("ma_50_200.slow_window", 1, ">= 2"),
    ("ma_50_200.fast_window", 200, r"fast_window \(200\) must be < slow_window \(200\)"),
    ("ma_50_200.fast_window", 250, "must be < slow_window"),
    ("ma_50_200.warmup_valid_closes", 50, r"must equal slow_window \(200\)"),
    ("rsi_14.period", 1, ">= 2"),
    ("rsi_14.period", 14.0, "must be an integer"),
    ("rsi_14.warmup_valid_closes", 14, r"must equal period \+ 1 \(15\)"),
    ("rsi_14.entry_below", -1, r"in \[0, 100\]"),
    ("rsi_14.exit_above", 101, r"in \[0, 100\]"),
    ("rsi_14.entry_below", "30", "finite number"),
    ("rsi_14.entry_below", float("nan"), "finite number"),
    ("rsi_14.exit_above", float("inf"), "finite number"),
    ("rsi_14.entry_below", True, "finite number"),
    ("rsi_14.entry_below", 70, r"entry_below \(70\) must be < exit_above \(70\)"),
    ("rsi_14.entry_below", 80, "must be < exit_above"),
    ("rsi_14.flat_window_rsi", 150, r"flat_window_rsi must be in \[0, 100\]"),
    ("rsi_14.zero_loss_rsi", -1, r"zero_loss_rsi must be in \[0, 100\]"),
    ("bollinger_20_2.window", 1, ">= 2"),
    ("bollinger_20_2.window", 20.5, "must be an integer"),
    ("bollinger_20_2.warmup_valid_closes", 19, r"must equal window \(20\)"),
    ("bollinger_20_2.num_std", 0, r"num_std must be in \(0, inf\]"),
    ("bollinger_20_2.num_std", -2.0, r"\(0, inf\]"),
    ("bollinger_20_2.num_std", float("inf"), "finite number"),
    ("bollinger_20_2.num_std", True, "finite number"),
    ("bollinger_20_2.num_std", "2", "finite number"),
])
def test_invalid_numbers_are_refused_with_the_key_path(tmp_path, path, value, match):
    refused(tmp_path, variant(**{f"strategies.{path}": value}), match=match)


def test_yaml_spellings_are_not_coerced(tmp_path):
    text = DEFAULT_STRATEGIES_PATH.read_text(encoding="utf-8")
    refused(tmp_path, text=text.replace("period: 14", "period: '14'"), match="period must be an integer")
    refused(tmp_path, text=text.replace("num_std: 2.0", "num_std: .nan"), match="num_std must be a finite number")
    refused(tmp_path, text=text.replace("tie_target: 0 ", "tie_target: no "), match="tie_target = False")
