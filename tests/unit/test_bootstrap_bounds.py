"""S6 statistics finish tests: replicate-level regime-sliced Sharpe-difference statistic and percentile bounds
(PLANNING §6.6.7; owner decisions S6-B1–S6-B12, 2026-11-18).

ALL DATA HERE IS SYNTHETIC TEST DATA (Path B: no real-data run is authorised). Nothing in this file is an ATRP research
result. Seeds below are TEST-ONLY seeds; they are not, and must not be read as, the experiment seed.

Oracles are independent of the implementation: Sharpe by hand with the ``statistics`` module (sample stdev), the
percentile by an explicit type-7 formula on a sorted list.
"""
from __future__ import annotations

import hashlib
import math
import statistics as st

import numpy as np
import pytest

from atrp.analytics.bootstrap import BootstrapError, stationary_bootstrap_indices
from atrp.analytics.bootstrap_bounds import (
    AFFECTED_LIMIT, ALPHA, FAMILY_SIZE, INSUFFICIENT_VALID, MIN_VALID_SESSIONS, NO_USABLE_STOCKS, P_LOWER, P_UPPER,
    QUANTILE_METHOD, Comparison, StrategyPanel, bootstrap_comparisons, distribution_from_indices, percentile_bounds,
    replicate_statistic,
)

TEST_ONLY_SEED = 9_001                 # test-only seed (synthetic fixtures); NOT an experiment seed
TEST_ONLY_SEED_2 = 9_002               # test-only seed; NOT an experiment seed
RF = 0.0002                            # synthetic rf_daily for tests (the frozen value lives in config/risk_free.yaml)
P = 252
TRENDING = ("bull", "bear")

# synthetic calendar of 60 return sessions: 0-29 bull, 30-49 sideways, 50-54 bear, 55-59 unlabelled
LABELS = ["bull"] * 30 + ["sideways"] * 20 + ["bear"] * 5 + ["unlabelled"] * 5
T = len(LABELS)
TREND_POS = [i for i, l in enumerate(LABELS) if l in TRENDING]          # 35 positions


def _returns(n_stocks: int, seed: int) -> np.ndarray:
    return np.random.default_rng(seed).normal(0.0005, 0.01, size=(T, n_stocks))   # synthetic test data


def _panel(r: np.ndarray, shares_prev: np.ndarray | None = None, shares: np.ndarray | None = None) -> StrategyPanel:
    ones = np.ones_like(r)
    return StrategyPanel(r, ones if shares_prev is None else shares_prev, ones if shares is None else shares)


def _cmp(ra: np.ndarray, rb: np.ndarray, stocks=("S1", "S2"), eligible=None, a=None, b=None) -> Comparison:
    return Comparison(tuple(stocks), a or _panel(ra), b or _panel(rb), tuple(eligible or stocks))


def _hand_sharpe(x: list[float]) -> float:
    xs = [v - RF for v in x]
    return st.mean(xs) / st.stdev(xs) * math.sqrt(P)


def _hand_stat(ra, rb, positions, relevant, stocks_cols) -> float:
    """Independent oracle: mean over stocks of Sharpe_A − Sharpe_B on the common valid relevant positions."""
    diffs = []
    for j in stocks_cols:
        sel = [p for p in positions if LABELS[p] in relevant and not math.isnan(ra[p, j]) and not math.isnan(rb[p, j])]
        diffs.append(_hand_sharpe([ra[p, j] for p in sel]) - _hand_sharpe([rb[p, j] for p in sel]))
    return st.mean(diffs)


def _hand_type7(values, p: float) -> float:
    x = sorted(values)
    h = (len(x) - 1) * p
    lo, hi = math.floor(h), math.ceil(h)
    return x[lo] + (h - lo) * (x[hi] - x[lo])


def _dist(c, indices, relevant=TRENDING, labels=LABELS):
    return distribution_from_indices(c, labels, relevant, np.asarray(indices, dtype=np.int64), rf_daily=RF,
                                     sessions_per_year=P)


IDENTITY = np.arange(T, dtype=np.int64)


# ---------------------------------------------------------------- statistic definition (tests 1-8, 25)

def test_identity_point_estimate_matches_hand_calculation():
    ra, rb = _returns(2, 1), _returns(2, 2)
    d = _dist(_cmp(ra, rb), IDENTITY[None, :])
    expected = _hand_stat(ra, rb, range(T), TRENDING, [0, 1])
    assert d.point_estimate.statistic == pytest.approx(expected, rel=1e-12)
    assert d.statistics[0] == pytest.approx(expected, rel=1e-12)         # identity row = original sample
    assert d.point_estimate.n_used == 2 and d.point_estimate.dropped == ()
    rv = replicate_statistic(_cmp(ra, rb), LABELS, TRENDING, range(T), rf_daily=RF, sessions_per_year=P)
    assert rv == d.point_estimate


def test_statistic_is_mean_of_per_stock_differences():
    ra, rb = _returns(3, 3), _returns(3, 4)
    d = _dist(_cmp(ra, rb, stocks=("S1", "S2", "S3")), IDENTITY[None, :])
    per = [_hand_stat(ra, rb, range(T), TRENDING, [j]) for j in range(3)]
    assert d.point_estimate.statistic == pytest.approx(sum(per) / 3, rel=1e-12)


def test_labels_travel_with_sampled_dates():
    ra, rb = _returns(1, 5), _returns(1, 6)
    row = np.resize(np.arange(30, 50), T)                     # only sideways dates, cycled to length T
    c = _cmp(ra, rb, stocks=("S1",))
    side = _dist(c, row[None, :], relevant=("sideways",))
    assert side.statistics[0] == pytest.approx(_hand_stat(ra, rb, row.tolist(), ("sideways",), [0]), rel=1e-12)
    trend = _dist(c, row[None, :])                            # resampled labels are all sideways -> no trending obs
    assert math.isnan(trend.statistics[0])
    assert trend.dropped == ((0, "S1", INSUFFICIENT_VALID),)


def test_only_relevant_regime_and_never_unlabelled_enters():
    ra, rb = _returns(2, 7), _returns(2, 8)
    base = _dist(_cmp(ra, rb), IDENTITY[None, :]).point_estimate.statistic
    ra2 = ra.copy()
    ra2[30:50] += 0.5                                          # change sideways sessions
    ra2[55:60] -= 0.7                                          # change unlabelled sessions
    assert _dist(_cmp(ra2, rb), IDENTITY[None, :]).point_estimate.statistic == base
    with pytest.raises(BootstrapError, match="relevant"):
        _dist(_cmp(ra, rb), IDENTITY[None, :], relevant=("unlabelled",))


def test_nan_preserved_and_common_mask_for_both_strategies():
    ra, rb = _returns(2, 9), _returns(2, 10)
    ra[[0, 5, 52], 0] = np.nan                                 # A invalid at three trending sessions of S1
    rb[[7], 1] = np.nan                                        # B invalid at one trending session of S2
    before_a, before_b = ra.copy(), rb.copy()
    d = _dist(_cmp(ra, rb), IDENTITY[None, :])
    assert d.point_estimate.statistic == pytest.approx(_hand_stat(ra, rb, range(T), TRENDING, [0, 1]), rel=1e-12)
    # the common mask removes position 0/5/52 from B as well (S1) and position 7 from A as well (S2):
    own_mask = st.mean([
        _hand_sharpe([ra[p, 0] for p in TREND_POS if not math.isnan(ra[p, 0])]) - _hand_sharpe([rb[p, 0] for p in TREND_POS]),
        _hand_sharpe([ra[p, 1] for p in TREND_POS]) - _hand_sharpe([rb[p, 1] for p in TREND_POS if not math.isnan(rb[p, 1])]),
    ])
    assert d.point_estimate.statistic != pytest.approx(own_mask, rel=1e-9)
    np.testing.assert_array_equal(ra, before_a)                # inputs untouched, NaN never filled
    np.testing.assert_array_equal(rb, before_b)


def test_repeated_sampled_positions_count_separately():
    ra, rb = _returns(1, 11), _returns(1, 12)
    row = np.array([p for p in range(10) for _ in range(3)] + [55] * (T - 30), dtype=np.int64)  # 10 dates x 3
    d = _dist(_cmp(ra, rb, stocks=("S1",)), row[None, :])
    assert d.statistics[0] == pytest.approx(_hand_stat(ra, rb, row.tolist(), TRENDING, [0]), rel=1e-12)
    assert d.n_dropped[0] == 0                                 # 30 occurrences >= 20 (10 distinct dates would drop)


# ---------------------------------------------------------------- minimum valid sessions and eligibility (9-11)

@pytest.mark.parametrize("n_bull, dropped", [(MIN_VALID_SESSIONS - 1, True), (MIN_VALID_SESSIONS, False)])
def test_min_valid_sessions_boundary(n_bull, dropped):
    labels = ["bull"] * n_bull + ["sideways"] * (T - n_bull)
    ra, rb = _returns(1, 13), _returns(1, 14)
    d = _dist(_cmp(ra, rb, stocks=("S1",)), IDENTITY[None, :], relevant=("bull",), labels=labels)
    assert MIN_VALID_SESSIONS == 20
    if dropped:
        assert d.point_estimate.dropped == (("S1", INSUFFICIENT_VALID),) and math.isnan(d.point_estimate.statistic)
    else:
        assert d.point_estimate.n_used == 1 and math.isfinite(d.point_estimate.statistic)


def test_eligibility_is_fixed_and_ineligible_stock_never_enters():
    ra, rb = _returns(3, 15), _returns(3, 16)
    c = _cmp(ra, rb, stocks=("S1", "S2", "S3"), eligible=("S1", "S3"))
    idx = stationary_bootstrap_indices(T, 5, 30, seed=TEST_ONLY_SEED)
    d = _dist(c, idx)
    ra2 = ra.copy()
    ra2[:, 1] = np.nan                                         # S2 (ineligible) made unusable: changes nothing
    d2 = _dist(_cmp(ra2, rb, stocks=("S1", "S2", "S3"), eligible=("S1", "S3")), idx)
    np.testing.assert_array_equal(d.statistics, d2.statistics)
    assert all(s != "S2" for _, s, _ in d.dropped) and d.eligible == ("S1", "S3")
    assert d.point_estimate.statistic == pytest.approx(_hand_stat(ra, rb, range(T), TRENDING, [0, 2]), rel=1e-12)


# ---------------------------------------------------------------- pairing and undefined Sharpe (12-14)

def test_both_strategies_use_the_same_index_row():
    ra = _returns(2, 17)
    run = bootstrap_comparisons({"k": _cmp(ra, ra.copy())}, LABELS, TRENDING, mean_block_length=5, n_replicates=40,
                                seed=TEST_ONLY_SEED, rf_daily=RF, sessions_per_year=P)
    d = run.distributions["k"]
    finite = d.statistics[~np.isnan(d.statistics)]
    assert finite.size > 0 and (finite == 0.0).all()           # identical series -> exactly 0 only if paired


def test_undefined_sharpe_zero_std_is_dropped_with_reason():
    ra = _returns(2, 18)
    rb = _returns(2, 19)
    rb[:, 1] = RF                                              # excess exactly 0.0 -> zero std (T1 zero_std); held
    d = _dist(_cmp(ra, rb), IDENTITY[None, :])
    assert d.point_estimate.dropped == (("S2", "strategy_b:zero_std"),)
    assert d.point_estimate.statistic == pytest.approx(_hand_stat(ra, rb, range(T), TRENDING, [0]), rel=1e-12)


def test_flat_cell_uses_carried_share_positions_like_t1():
    ra, rb = _returns(1, 20), _returns(1, 21)                  # B returns vary: flatness cannot come from returns
    zeros = np.zeros_like(rb)
    flat_b = StrategyPanel(rb, zeros, zeros)
    d = _dist(_cmp(ra, rb, stocks=("S1",), b=flat_b), IDENTITY[None, :])
    assert d.point_estimate.dropped == (("S1", "strategy_b:flat_cell"),)
    # one trending interval with a position at close t (not flat under T1) -> defined Sharpe
    shares = zeros.copy()
    shares[3, 0] = 10.0
    d2 = _dist(_cmp(ra, rb, stocks=("S1",), b=StrategyPanel(rb, zeros, shares)), IDENTITY[None, :])
    assert d2.point_estimate.n_used == 1
    # positions outside the selected (trending) sessions do not count: shares only on a sideways session -> flat
    shares3 = zeros.copy()
    shares3[40, 0] = 10.0
    d3 = _dist(_cmp(ra, rb, stocks=("S1",), b=StrategyPanel(rb, zeros, shares3)), IDENTITY[None, :])
    assert d3.point_estimate.dropped == (("S1", "strategy_b:flat_cell"),)
    # both strategies undefined -> both reasons recorded
    d4 = _dist(_cmp(ra, rb, stocks=("S1",), a=StrategyPanel(ra, zeros, zeros), b=flat_b), IDENTITY[None, :])
    assert d4.point_estimate.dropped == (("S1", "strategy_a:flat_cell|strategy_b:flat_cell"),)


# ---------------------------------------------------------------- affected replicates and empty replicates (15-21)

def _affected_fixture():
    ra, rb = _returns(2, 22), _returns(2, 23)
    ra[0:15, 1] = np.nan                                       # S2 has no valid A return on bull dates 0..14
    drop_s2 = np.resize(np.arange(15), T)                      # row of bull dates 0..14 only: S1 kept, S2 dropped
    empty = np.resize(np.arange(30, 50), T)                    # row of sideways dates only: nobody usable (trending)
    return _cmp(ra, rb), drop_s2, empty


@pytest.mark.parametrize("n_affected, flagged", [(1, False), (2, True)])
def test_affected_fraction_denominator_and_strict_one_percent(n_affected, flagged):
    c, drop_s2, _ = _affected_fixture()
    rows = [IDENTITY] * (100 - n_affected) + [drop_s2] * n_affected
    d = _dist(c, np.vstack(rows))
    assert d.n_replicates == 100 and d.statistics.shape == (100,)
    assert d.affected_count == n_affected
    assert d.affected_fraction == n_affected / 100
    assert d.limitation_flag is flagged and AFFECTED_LIMIT == 0.01   # exactly 1 % is not flagged
    assert d.invalid_replicates == 0 and d.bounds.valid              # a flag is a limitation, never a verdict
    assert [r for r, s, why in d.dropped] == list(range(100 - n_affected, 100))
    assert all(s == "S2" and why == INSUFFICIENT_VALID for _, s, why in d.dropped)
    assert list(d.n_dropped).count(1) == n_affected


def test_empty_replicate_is_nan_kept_in_b_and_invalidates_bounds():
    c, _, empty = _affected_fixture()
    d = _dist(c, np.vstack([IDENTITY] * 9 + [empty]))
    assert d.n_replicates == 10 and d.statistics.shape == (10,)      # not removed from B
    assert math.isnan(d.statistics[9]) and np.isfinite(d.statistics[:9]).all()  # NaN, never 0
    assert d.invalid_replicates == 1 and d.affected_count == 1 and d.n_dropped[9] == 2
    b = d.bounds
    assert not b.valid and b.reason == NO_USABLE_STOCKS and b.n_invalid_replicates == 1
    assert math.isnan(b.lower) and math.isnan(b.upper) and b.n_replicates == 10


# ---------------------------------------------------------------- percentile bounds (22-24)

def test_percentile_bounds_type7_against_hand_calculation():
    vals = np.random.default_rng(TEST_ONLY_SEED).normal(size=257)    # synthetic test values
    b = percentile_bounds(vals)
    assert P_LOWER == ALPHA / FAMILY_SIZE == 0.05 / 3 and P_UPPER == 1 - 0.05 / 3
    assert QUANTILE_METHOD == "linear" and b.method == "linear"
    assert b.valid and b.reason is None and b.n_invalid_replicates == 0
    assert b.lower == pytest.approx(_hand_type7(vals.tolist(), 0.05 / 3), rel=1e-12)
    assert b.upper == pytest.approx(_hand_type7(vals.tolist(), 1 - 0.05 / 3), rel=1e-12)
    assert b.lower < b.upper


def test_percentile_bounds_simple_grid():
    b = percentile_bounds(np.arange(1.0, 101.0)[::-1])             # order of input irrelevant
    # h = 99 * (0.05/3) = 1.65 -> 2 + 0.65 * (3 - 2); h = 99 * (1 - 0.05/3) = 97.35 -> 98 + 0.35
    assert b.lower == pytest.approx(2.65, abs=1e-12) and b.upper == pytest.approx(98.35, abs=1e-12)


def test_percentile_bounds_reject_bad_input():
    for bad in ([], [[1.0, 2.0]], [1.0, math.inf]):
        with pytest.raises(BootstrapError):
            percentile_bounds(bad)


# ---------------------------------------------------------------- index draws: seed, L, sharing (26-29)

def _two_comparisons():
    ra, rb, rc = _returns(2, 24), _returns(2, 25), _returns(2, 26)
    return {"ma_vs_x": _cmp(ra, rb), "rsi_vs_x": _cmp(rc, rb), "bb_vs_x": _cmp(rb, rc)}


def _run(L, seed, B=25):
    return bootstrap_comparisons(_two_comparisons(), LABELS, TRENDING, mean_block_length=L, n_replicates=B, seed=seed,
                                 rf_daily=RF, sessions_per_year=P)


def test_same_explicit_seed_reproduces_and_another_differs():
    a, b, c = _run(20, TEST_ONLY_SEED), _run(20, TEST_ONLY_SEED), _run(20, TEST_ONLY_SEED_2)
    for k in a.distributions:
        np.testing.assert_array_equal(a.distributions[k].statistics, b.distributions[k].statistics)
    assert a.indices_sha256 == b.indices_sha256 != c.indices_sha256
    assert (a.seed, a.n_replicates, a.mean_block_length, a.n_sessions) == (TEST_ONLY_SEED, 25, 20.0, T)


def test_one_index_matrix_shared_by_all_comparisons():
    run = _run(20, TEST_ONLY_SEED)
    idx = stationary_bootstrap_indices(T, 20, 25, TEST_ONLY_SEED)
    assert run.indices_sha256 == hashlib.sha256(idx.astype("<i8").tobytes()).hexdigest()
    for name, c in _two_comparisons().items():
        np.testing.assert_array_equal(run.distributions[name].statistics, _dist(c, idx).statistics)


def test_sensitivity_block_lengths_supported_with_separate_draws():
    runs = {L: _run(L, TEST_ONLY_SEED) for L in (10, 20, 40)}
    assert {r.mean_block_length for r in runs.values()} == {10.0, 20.0, 40.0}
    assert len({r.indices_sha256 for r in runs.values()}) == 3


def test_l_b_seed_have_no_defaults():
    with pytest.raises(TypeError):
        bootstrap_comparisons(_two_comparisons(), LABELS, TRENDING, rf_daily=RF, sessions_per_year=P)  # type: ignore


# ---------------------------------------------------------------- invalid inputs (30-31)

def _ok():
    return _cmp(_returns(2, 27), _returns(2, 28))


@pytest.mark.parametrize("kw, match", [
    ({"n_replicates": 0}, "n_replicates"), ({"seed": -1}, "seed"), ({"mean_block_length": 0.5}, "mean_block_length"),
    ({"rf_daily": math.nan}, "rf_daily"), ({"sessions_per_year": 0}, "sessions_per_year"),
])
def test_invalid_run_arguments_rejected(kw, match):
    args = dict(mean_block_length=20, n_replicates=5, seed=TEST_ONLY_SEED, rf_daily=RF, sessions_per_year=P)
    args.update(kw)
    with pytest.raises(BootstrapError, match=match):
        bootstrap_comparisons({"k": _ok()}, LABELS, TRENDING, **args)


def test_invalid_shapes_labels_and_eligibility_rejected():
    ra, rb = _returns(2, 29), _returns(2, 30)
    cases = [
        (_cmp(ra, rb[:-1]), LABELS, TRENDING, "shape"),
        (_cmp(ra, rb), LABELS[:-1], TRENDING, "sessions"),
        (_cmp(ra, rb), ["bull"] * (T - 1) + ["storm"], TRENDING, "unknown regime"),
        (_cmp(ra, rb), LABELS, (), "relevant"),
        (_cmp(ra, rb, eligible=("S9",)), LABELS, TRENDING, "subset"),
        (Comparison(("S1", "S2"), _panel(ra), _panel(rb), ()), LABELS, TRENDING, "no eligible"),
        (_cmp(ra, rb, stocks=("S1", "S1")), LABELS, TRENDING, "unique"),
    ]
    for c, labels, rel, match in cases:
        with pytest.raises(BootstrapError, match=match):
            distribution_from_indices(c, labels, rel, IDENTITY[None, :], rf_daily=RF, sessions_per_year=P)


def test_invalid_values_and_indices_rejected():
    ra, rb = _returns(2, 31), _returns(2, 32)
    inf = ra.copy()
    inf[0, 0] = math.inf
    neg = -np.ones_like(rb)
    for c, match in [(_cmp(inf, rb), "infinite"), (_cmp(ra, rb, b=StrategyPanel(rb, neg, neg)), "shares")]:
        with pytest.raises(BootstrapError, match=match):
            _dist(c, IDENTITY[None, :])
    for bad in (np.full((1, T), T), IDENTITY[None, :-1], IDENTITY.astype(float)[None, :], np.empty((0, T), int)):
        with pytest.raises(BootstrapError, match="indices"):       # direct call: the _dist helper casts to int64
            distribution_from_indices(_cmp(ra, rb), LABELS, TRENDING, bad, rf_daily=RF, sessions_per_year=P)


def test_shares_may_be_nan_where_the_return_is_invalid():
    ra, rb = _returns(1, 33), _returns(1, 34)
    ra[40, 0] = np.nan
    sp = np.ones_like(ra)
    sp[40, 0] = np.nan
    d = _dist(_cmp(ra, rb, stocks=("S1",), a=StrategyPanel(ra, sp, sp)), IDENTITY[None, :])
    assert d.point_estimate.n_used == 1
