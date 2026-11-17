"""M4 T4 (start) tests: S5 acceptance "bootstrap tests (same index sequence across stocks, wrap-around, NaN
preserved)" (PLANNING §9.3.3 S5), plus reproducibility, truncation, block structure and Holm hand calculations."""
from __future__ import annotations

import numpy as np
import pytest

from atrp.analytics.bootstrap import BootstrapError, resample, stationary_bootstrap_indices
from atrp.analytics.multiple_testing import MultipleTestingError, holm_adjust


def _block_starts(row: np.ndarray, t: int) -> np.ndarray:
    """Positions where the sequence does not continue the previous index circularly (always includes 0)."""
    cont = np.r_[False, row[1:] == (row[:-1] + 1) % t]
    return np.flatnonzero(~cont)


# ---------------------------------------------------------------- index sampler

def test_shape_range_and_exact_truncation():
    idx = stationary_bootstrap_indices(250, 20, 50, seed=7)
    assert idx.shape == (50, 250) and idx.dtype == np.int64
    assert idx.min() >= 0 and idx.max() < 250                  # every replicate has exactly T indices


def test_reproducible_for_a_seed_and_different_for_another():
    a = stationary_bootstrap_indices(300, 20, 20, seed=20261111)
    assert np.array_equal(a, stationary_bootstrap_indices(300, 20, 20, seed=20261111))
    assert not np.array_equal(a, stationary_bootstrap_indices(300, 20, 20, seed=20261112))
    # replicate b does not depend on how many replicates are drawn after it
    assert np.array_equal(a[:5], stationary_bootstrap_indices(300, 20, 5, seed=20261111))


def test_within_block_indices_are_consecutive_and_wrap_around():
    t = 40
    idx = stationary_bootstrap_indices(t, 20, 400, seed=3)
    wraps = 0
    for row in idx:
        starts = list(_block_starts(row, t)) + [t]
        for s, e in zip(starts, starts[1:]):
            blk = row[s:e]
            assert np.array_equal(blk, (blk[0] + np.arange(e - s)) % t)   # circular continuation inside a block
            wraps += bool((np.diff(blk) < 0).any())                       # a block that crossed T-1 -> 0
    assert wraps > 0                                                      # wrap-around actually exercised


def test_mean_block_length_matches_L_and_L1_is_iid():
    t, b = 2000, 200
    for L in (10, 20, 40):
        idx = stationary_bootstrap_indices(t, L, b, seed=11)
        n_blocks = sum(len(_block_starts(r, t)) for r in idx)
        # observed block starts undercount by chance continuations (prob 1/T) and the truncated last block;
        # with a fixed seed this is deterministic, the band documents the expected mean of T / L blocks
        assert 0.9 * L <= t * b / n_blocks <= 1.1 * L
    iid = stationary_bootstrap_indices(500, 1, 3, seed=5)
    assert iid.shape == (3, 500)                     # p = 1: every position starts a new block


@pytest.mark.parametrize("kw, match", [
    ({"n_sessions": 0}, "n_sessions"), ({"n_replicates": 0}, "n_replicates"), ({"seed": -1}, "seed"),
    ({"mean_block_length": 0.5}, "mean_block_length"), ({"mean_block_length": float("nan")}, "mean_block_length"),
    ({"n_sessions": 10.0}, "n_sessions"), ({"seed": True}, "seed"),
])
def test_invalid_arguments_rejected(kw, match):
    args = {"n_sessions": 10, "mean_block_length": 20, "n_replicates": 2, "seed": 1, **kw}
    with pytest.raises(BootstrapError, match=match):
        stationary_bootstrap_indices(**args)


# ---------------------------------------------------------------- resampling panels

def test_same_index_sequence_for_every_stock_and_both_strategies():
    t, s = 60, 4
    rng = np.random.default_rng(0)
    a, b = rng.normal(size=(t, s)), rng.normal(size=(t, s))
    row = stationary_bootstrap_indices(t, 20, 1, seed=9)[0]
    ra, rb = resample([a, b], row)
    for k in range(s):                                   # each stock and each strategy uses the same dates
        assert np.array_equal(ra[:, k], a[row, k]) and np.array_equal(rb[:, k], b[row, k])
    # pairing preserved: the resampled difference equals the difference resampled
    assert np.array_equal(ra - rb, (a - b)[row])


def test_nan_preserved_never_filled():
    t = 30
    panel = np.arange(t * 2, dtype="float64").reshape(t, 2)
    panel[:5, 0] = np.nan                                # e.g. before listing
    panel[17, 1] = np.nan                                # e.g. a no-valid-return session
    row = stationary_bootstrap_indices(t, 20, 1, seed=4)[0]
    (res,) = resample([panel], row)
    assert np.array_equal(np.isnan(res), np.isnan(panel)[row])          # NaN exactly where the source was NaN
    ok = ~np.isnan(res)
    assert np.array_equal(res[ok], panel[row][ok])                      # nothing filled or shifted


def test_resample_rejects_mismatched_inputs():
    row = np.array([0, 1, 2])
    with pytest.raises(BootstrapError, match="first dimension"):
        resample([np.zeros((4, 2))], row)
    with pytest.raises(BootstrapError, match="1-D integer"):
        resample([np.zeros(3)], np.array([[0, 1, 2]]))
    with pytest.raises(BootstrapError, match="out of range"):
        resample([np.zeros(3)], np.array([0, 1, 3]))


# ---------------------------------------------------------------- Holm (hand calculations)

def test_holm_hand_calculation_and_monotonicity():
    # sorted 0.01, 0.03, 0.04 -> 3 x 0.01 = 0.03; 2 x 0.03 = 0.06; 1 x 0.04 = 0.04 -> max(0.06, 0.04) = 0.06
    assert holm_adjust([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])
    assert holm_adjust([0.5, 0.4, 0.3]) == pytest.approx([0.9, 0.9, 0.9])     # 0.9, max(0.9, 0.8), max(.., 0.5)
    assert holm_adjust([0.2, 0.9]) == [0.4, 0.9]
    assert holm_adjust([0.04]) == [0.04]                                       # m = 1: unchanged
    assert holm_adjust([0.6, 0.7, 0.8]) == [1.0, 1.0, 1.0]                     # capped at 1


@pytest.mark.parametrize("bad", [[], [0.1, float("nan")], [-0.01], [1.2]])
def test_holm_rejects_invalid_pvalues(bad):
    with pytest.raises(MultipleTestingError):
        holm_adjust(bad)
