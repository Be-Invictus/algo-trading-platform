"""S3: M5 screener rule in config/strategies.yaml (approved 2026-11-14; display only). Offline, config only."""
from __future__ import annotations

import copy

import pytest
import yaml

from atrp.common.config import ConfigError
from atrp.strategies.config import DEFAULT_STRATEGIES_PATH, load_strategies_config

APPROVED = yaml.safe_load(DEFAULT_STRATEGIES_PATH.read_text(encoding="utf-8"))


def _load(tmp_path, data):
    p = tmp_path / "strategies.yaml"
    p.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return load_strategies_config(p)


def _with(**screener_changes):
    d = copy.deepcopy(APPROVED)
    for k, v in screener_changes.items():
        if v is _DEL:
            del d["screener"][k]
        else:
            d["screener"][k] = v
    return d


_DEL = object()


def test_approved_screener_rule_loads_exactly():
    s = load_strategies_config().screener
    assert s["rule"] == "signal_consensus" and s["as_of"] == "latest_common_session"
    assert s["universe"] == "research_universe" and s["unranked"] == "listed_last_with_reason"
    assert dict(s["primary_key"]) == {"name": "strategies_long", "order": "descending"}
    assert [dict(t) for t in s["tie_breakers"]] == [{"name": "ma_trend_strength", "order": "descending"},
                                                    {"name": "ticker", "order": "ascending"}]
    assert "not investment advice" in s["label"]


def test_screener_is_read_only():
    s = load_strategies_config().screener
    with pytest.raises(TypeError):
        s["rule"] = "x"
    with pytest.raises(TypeError):
        s["primary_key"]["order"] = "ascending"
    assert isinstance(s["tie_breakers"], tuple)


def test_screener_does_not_change_strategies():
    cfg = load_strategies_config()
    assert {k: dict(v) for k, v in cfg.strategies.items()} == APPROVED["strategies"]
    assert tuple(cfg.strategies) == ("ma_50_200", "rsi_14", "bollinger_20_2")


@pytest.mark.parametrize("key,value", [
    ("rule", "rsi_oversold"), ("rule", "Signal_Consensus"),
    ("as_of", "latest_session_per_stock"), ("as_of", "2026-11-09"),
    ("universe", "d41_eligible"), ("universe", "all_50"),
    ("unranked", "impute"), ("unranked", "drop"),
    ("primary_key", {"name": "strategies_long", "order": "ascending"}),
    ("primary_key", {"name": "rsi", "order": "descending"}),
    ("primary_key", {"name": "strategies_long", "order": "descending", "extra": 1}),
    ("primary_key", ["strategies_long", "descending"]),
    ("tie_breakers", [{"name": "ticker", "order": "ascending"},
                      {"name": "ma_trend_strength", "order": "descending"}]),            # order matters
    ("tie_breakers", [{"name": "ma_trend_strength", "order": "descending"}]),
    ("tie_breakers", [{"name": "ma_trend_strength", "order": "ascending"}, {"name": "ticker", "order": "ascending"}]),
    ("tie_breakers", "ticker"),
    ("label", "Top picks"), ("label", ""), ("label", 1),
])
def test_unsupported_screener_values_refused(tmp_path, key, value):
    with pytest.raises(ConfigError, match="screener"):
        _load(tmp_path, _with(**{key: value}))


@pytest.mark.parametrize("key", ["rule", "as_of", "universe", "primary_key", "tie_breakers", "unranked", "label"])
def test_every_screener_key_required(tmp_path, key):
    with pytest.raises(ConfigError, match=r"screener: missing required key"):
        _load(tmp_path, _with(**{key: _DEL}))


def test_unknown_screener_key_refused(tmp_path):
    with pytest.raises(ConfigError, match=r"screener: unknown key"):
        _load(tmp_path, _with(top_n=10))


def test_screener_must_be_mapping(tmp_path):
    d = copy.deepcopy(APPROVED)
    d["screener"] = ["signal_consensus"]
    with pytest.raises(ConfigError, match="screener must be a mapping"):
        _load(tmp_path, d)
