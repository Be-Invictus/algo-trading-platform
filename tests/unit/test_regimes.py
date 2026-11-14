"""S3: primary regime classifier (PLANNING §6.5, D16) and strict config loader. Offline, no network."""
from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from atrp.analytics.regimes import (BEAR, BULL, SIDEWAYS, RegimeClassifier, RegimeInputError, RegimeRule,
                                    distribution, episodes, load_regimes_config)
from atrp.common.config import PROJECT_ROOT, ConfigError, load_settings
from atrp.data.signal_integrity import depends_only_on_past, is_scale_invariant

D0 = date(2024, 1, 1)


def _days(n: int) -> list[date]:
    return [D0 + timedelta(days=i) for i in range(n)]


def _s(values) -> pd.Series:
    return pd.Series(values, index=_days(len(values)), dtype="float64")


# --------------------------------------------------------------------------------------------- hand-calculated

def test_hand_calculated_fixture():
    # rule: R over 3 valid closes, MA over 4 valid closes, +-10%.
    # R:  j3 100/100-1=0 | j4 112/100-1=.12 | j5 .15 | j6 .20 | j7 100/112-1=-.1071 | j8 90/115-1=-.2174 | j9 80/120-1=-.3333
    # MA: j3 100 | j4 103 | j5 106.75 | j6 111.75 | j7 111.75 | j8 106.25 | j9 97.5
    clf = RegimeClassifier(RegimeRule("t", 3, 4, 0.10, -0.10))
    close = _s([100, 100, 100, 100, 112, 115, 120, 100, 90, 80])
    f = clf.features(close)
    assert f["trailing_return"].iloc[4] == pytest.approx(0.12, abs=1e-12)
    assert f["trailing_return"].iloc[7] == pytest.approx(100 / 112 - 1, abs=1e-12)
    assert f["ma"].tolist()[3:] == [100.0, 103.0, 106.75, 111.75, 111.75, 106.25, 97.5]
    assert clf.classify(close).tolist() == [None, None, None, SIDEWAYS, BULL, BULL, BULL, BEAR, BEAR, BEAR]


def test_threshold_ties_are_sideways():
    # 150/100 - 1 = 0.5 exactly and 50/100 - 1 = -0.5 exactly (binary-exact), so the strict rule must not fire.
    r = RegimeRule("t", 1, 2, 0.5, -0.5)
    assert RegimeClassifier(r).classify(_s([100, 150])).tolist() == [None, SIDEWAYS]   # MA 125 < 150, but R == 0.5
    assert RegimeClassifier(r).classify(_s([100, 50])).tolist() == [None, SIDEWAYS]    # MA 75 > 50, but R == -0.5
    assert RegimeClassifier(r).classify(_s([100, 151])).tolist() == [None, BULL]
    assert RegimeClassifier(r).classify(_s([100, 49])).tolist() == [None, BEAR]


def test_close_equal_to_ma_is_sideways():
    # ma_window 1 -> MA == close, so "close > MA" / "close < MA" can never hold.
    r = RegimeRule("t", 1, 1, 0.1, -0.1)
    assert RegimeClassifier(r).classify(_s([100, 200, 50])).tolist() == [None, SIDEWAYS, SIDEWAYS]


def test_bull_needs_both_conditions():
    # R > 10% but close below MA (after a spike) -> sideways, not bull.
    r = RegimeRule("t", 2, 3, 0.10, -0.10)
    # closes [100, 100, 300, 115]: j3 R = c3/c1 - 1 = 115/100 - 1 = .15 > .10 ; MA_j3 = (100+300+115)/3 = 171.67 > 115
    f = RegimeClassifier(r).features(_s([100, 100, 300, 115]))
    assert f["trailing_return"].iloc[3] == pytest.approx(0.15, abs=1e-12) and f["ma"].iloc[3] > 115
    assert RegimeClassifier(r).classify(_s([100, 100, 300, 115])).tolist()[-1] == SIDEWAYS


# --------------------------------------------------------------------------------------------- missing data

def test_missing_close_is_unlabelled_and_windows_skip_it():
    # valid closes at positions 0,2,3,4 = [100, 100, 100, 120]; rule (2, 2, +-.1)
    # pos3: R = 100/100-1 = 0, MA = 100 -> sideways; pos4: R = 120/100-1 = .2, MA = 110 -> bull
    clf = RegimeClassifier(RegimeRule("t", 2, 2, 0.10, -0.10))
    lab = clf.classify(_s([100, np.nan, 100, 100, 120]))
    assert lab.tolist() == [None, None, None, SIDEWAYS, BULL]
    assert lab.iloc[1] is None                                   # never forward-filled


def test_warmup_counted_in_valid_closes():
    clf = RegimeClassifier(RegimeRule("t", 3, 5, 0.1, -0.1))
    lab = clf.classify(_s([100, 101, np.nan, 102, 103, 104, 105]))
    # 5 valid closes are reached at position 5 (values 100,101,102,103,104)
    assert lab.tolist()[:5] == [None] * 5 and lab.iloc[5] is not None


# --------------------------------------------------------------------------------------------- integrity

def _random_walk(n: int, seed: int) -> pd.Series:
    rng = np.random.default_rng(seed)
    return _s(100 * np.exp(np.cumsum(rng.normal(0.0004, 0.012, n))))


def test_no_look_ahead_real_rule_size():
    clf = RegimeClassifier(RegimeRule("primary", 126, 200, 0.10, -0.10))
    s = _random_walk(420, 1)
    rng = np.random.default_rng(7)
    for t in [s.index[i] for i in (199, 200, 260, 330, 419)]:
        assert depends_only_on_past(clf.codes, s, t, rng)


def test_truncation_every_session():
    clf = RegimeClassifier(RegimeRule("t", 5, 10, 0.03, -0.03))
    s = _random_walk(80, 3)
    s.iloc[[20, 41]] = np.nan
    full = clf.classify(s).tolist()
    for i in range(len(s)):
        assert clf.classify(s.iloc[: i + 1]).tolist()[-1] == full[i]


def test_scale_invariant():
    clf = RegimeClassifier(RegimeRule("t", 20, 40, 0.05, -0.05))
    assert is_scale_invariant(clf.codes, _random_walk(300, 5))


def test_matches_independent_naive_implementation_unsmoothed():
    # Independent check with pandas shift/rolling on the valid closes; also proves no smoothing is applied.
    rule = RegimeRule("t", 20, 50, 0.04, -0.04)
    s = _random_walk(600, 11)
    s.iloc[[60, 61, 300]] = np.nan
    v = s.dropna()
    ret = v / v.shift(rule.return_window) - 1
    ma = v.rolling(rule.ma_window).mean()
    naive = pd.Series(None, index=s.index, dtype="object")
    for d in v.index:
        if np.isnan(ret[d]) or np.isnan(ma[d]):
            continue
        naive[d] = BULL if (ret[d] > 0.04 and v[d] > ma[d]) else BEAR if (ret[d] < -0.04 and v[d] < ma[d]) else SIDEWAYS
    got = RegimeClassifier(rule).classify(s)
    assert [x if isinstance(x, str) else None for x in naive] == got.tolist()
    assert len(episodes(got)) > 3                              # many transitions survive: nothing smoothed away


# --------------------------------------------------------------------------------------------- input refusal

@pytest.mark.parametrize("bad", [
    [100.0, 0.0, 101.0], [100.0, -5.0], [100.0, np.inf],
])
def test_invalid_prices_refused(bad):
    with pytest.raises(RegimeInputError):
        RegimeClassifier(RegimeRule("t", 1, 1, 0.1, -0.1)).classify(_s(bad))


def test_unsorted_or_non_series_refused():
    clf = RegimeClassifier(RegimeRule("t", 1, 1, 0.1, -0.1))
    with pytest.raises(RegimeInputError):
        clf.classify([100.0, 101.0])
    with pytest.raises(RegimeInputError):
        clf.classify(pd.Series([1.0, 2.0], index=[date(2024, 1, 2), date(2024, 1, 1)]))


@pytest.mark.parametrize("args", [
    ("t", 0, 2, 0.1, -0.1), ("t", 2, 1.0, 0.1, -0.1), ("t", 2, 2, -0.1, -0.2), ("t", 2, 2, 0.1, 0.05),
    ("t", 2, 2, float("nan"), -0.1), ("t", True, 2, 0.1, -0.1),
])
def test_invalid_rule_refused(args):
    with pytest.raises(RegimeInputError):
        RegimeRule(*args)


# --------------------------------------------------------------------------------------------- episodes

def test_episodes_and_distribution():
    lab = pd.Series([None, BULL, BULL, SIDEWAYS, None, SIDEWAYS, BEAR], index=_days(7), dtype="object")
    ep = episodes(lab)
    assert ep[["regime", "sessions"]].values.tolist() == [[BULL, 2], [SIDEWAYS, 1], [SIDEWAYS, 1], [BEAR, 1]]
    assert ep["start"].iloc[0] == _days(7)[1] and ep["end"].iloc[0] == _days(7)[2]
    d = distribution(lab).set_index("regime")
    assert d.loc[BULL, "sessions"] == 2 and d.loc[SIDEWAYS, "episodes"] == 2 and d.loc[BEAR, "episodes"] == 1
    assert d["sessions"].sum() == 5 and d["share"].sum() == pytest.approx(1.0)
    with pytest.raises(RegimeInputError):
        episodes(pd.Series(["boom"], index=_days(1), dtype="object"))


# --------------------------------------------------------------------------------------------- config

def test_frozen_config_has_the_approved_d16_values():
    cfg = load_regimes_config()
    r = cfg.primary
    assert (r.return_window, r.ma_window, r.bull_return_above, r.bear_return_below) == (126, 200, 0.10, -0.10)
    assert cfg.index == load_settings().universe.benchmark == "^NSEI"
    assert cfg.label_start == date(2015, 1, 1) == load_settings().study_period.start
    assert cfg.path == PROJECT_ROOT / "config" / "regimes.yaml" and len(cfg.sha256) == 64


_GOOD = """schema_version: 1
index: "^NSEI"
price_input: close
label_start: 2015-01-01
missing_close: unlabelled_valid_closes_only
primary:
  name: primary
  return_window_sessions: 126
  ma_window_sessions: 200
  bull_return_above: 0.10
  bear_return_below: -0.10
  comparison: strict
  smoothing: none
"""


def _cfg(tmp_path, text):
    p = tmp_path / "regimes.yaml"
    p.write_text(text, encoding="utf-8")
    return p


def test_good_config_loads(tmp_path):
    assert load_regimes_config(_cfg(tmp_path, _GOOD)).primary.ma_window == 200


@pytest.mark.parametrize("old,new", [
    ("schema_version: 1", "schema_version: 2"),
    ("price_input: close", "price_input: adj_close"),
    ("missing_close: unlabelled_valid_closes_only", "missing_close: forward_fill"),
    ("label_start: 2015-01-01", 'label_start: "2015-01-01"'),
    ("name: primary", "name: r1"),
    ("return_window_sessions: 126", "return_window_sessions: 126.0"),
    ("ma_window_sessions: 200", "ma_window_sessions: true"),
    ("bull_return_above: 0.10", "bull_return_above: 1"),
    ("bear_return_below: -0.10", "bear_return_below: 0.10"),
    ("comparison: strict", "comparison: inclusive"),
    ("smoothing: none", "smoothing: smoothed_retro"),
    ('index: "^NSEI"', 'index: ""'),
    ("  smoothing: none\n", "  smoothing: none\n  extra: 1\n"),
    ("missing_close: unlabelled_valid_closes_only\n", ""),
    ("schema_version: 1\n", "schema_version: 1\nschema_version: 1\n"),
])
def test_bad_config_refused(tmp_path, old, new):
    assert old in _GOOD
    with pytest.raises(ConfigError):
        load_regimes_config(_cfg(tmp_path, _GOOD.replace(old, new, 1)))


def test_missing_config_refused(tmp_path):
    with pytest.raises(ConfigError):
        load_regimes_config(tmp_path / "nope.yaml")
