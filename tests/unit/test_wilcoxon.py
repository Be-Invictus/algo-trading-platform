"""Wilcoxon component tests (owner-approved decisions 2026-11-18). Reference p-values come from an independent
brute-force enumeration of all 2^n sign flips with average ranks (plain Python, no SciPy).

TEST_SEED values below are test-only; they are NOT the experiment permutation seed (not selected or frozen).
"""
from __future__ import annotations

import itertools
import math

import numpy as np
import pytest

from atrp.analytics import wilcoxon as w
from atrp.analytics.multiple_testing import holm_adjust

TEST_SEED = 12345            # test-only
N = w.APPROVED_N_RESAMPLES
MIN = w.MIN_ELIGIBLE_STOCKS


def _avg_ranks(a):
    order = sorted(range(len(a)), key=lambda i: a[i])
    r, i = [0.0] * len(a), 0
    while i < len(a):
        j = i
        while j + 1 < len(a) and a[order[j + 1]] == a[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return r


def _pratt_wplus(d):
    r = _avg_ranks([abs(x) for x in d])                     # zeros ranked (lowest), their ranks then dropped
    return sum(ri for x, ri in zip(d, r) if x > 0)


def _brute_p(d, alternative):
    obs = _pratt_wplus(d)
    hits = 0
    for s in itertools.product((1, -1), repeat=len(d)):
        t = _pratt_wplus([si * x for si, x in zip(s, d)])
        hits += (t >= obs - 1e-12) if alternative == "greater" else (t <= obs + 1e-12)
    return hits / 2 ** len(d)


def _named(vals):
    return {f"S{i:02d}": v for i, v in enumerate(vals)}


def _test(vals, alternative="greater", seed=TEST_SEED, n=N, m=MIN):
    return w.signed_rank_test(_named(vals), alternative=alternative, seed=seed, n_resamples=n, min_eligible_stocks=m)


POS = [0.30, -0.10, 0.25, 0.40, -0.05, 0.20, 0.15, 0.35, -0.20, 0.12]     # n = 10, mostly positive
ZEROS = [0.30, -0.10, 0.25, 0.40, 0.0, 0.0, 0.0, 0.0, -0.20, 0.12]       # four exact zeros
TIES = [0.20, -0.20, 0.20, 0.40, -0.05, 0.20, 0.15, 0.35, -0.10, 0.10]   # tied |d| 0.20 (x4) and 0.10 (x2)


# ---------------------------------------------------------------- directions, Pratt, ties (vs brute force)

def test_greater_on_positive_differences_matches_brute_force():
    r = _test(POS, "greater")
    assert r.status == w.OK and r.exhaustive                          # 2^10 <= 99,999: all sign flips enumerated
    assert r.statistic == _pratt_wplus(POS) and r.pvalue == pytest.approx(_brute_p(POS, "greater"), abs=1e-12)
    assert r.pvalue < 0.05


def test_less_on_negative_differences_and_opposite_direction():
    neg = [-x for x in POS]
    less = _test(neg, "less")
    assert less.pvalue == pytest.approx(_brute_p(neg, "less"), abs=1e-12) and less.pvalue < 0.05
    wrong_way = _test(neg, "greater")
    assert wrong_way.pvalue > 0.9                                      # the opposite one-sided test does not reject
    assert less.pvalue == pytest.approx(_test(POS, "greater").pvalue, abs=1e-12)   # mirror symmetry


def test_pratt_zero_handling_and_zero_stocks_count_as_eligible():
    r = _test(ZEROS)
    assert (r.n_eligible, r.n_zero, r.n_nonzero) == (10, 4, 6)
    # hand ranks of |d|: four zeros 1-4 (dropped), 0.10 -> 5, 0.12 -> 6, 0.20 -> 7, 0.25 -> 8, 0.30 -> 9, 0.40 -> 10;
    # positive differences 0.30, 0.25, 0.40, 0.12 -> W+ = 9 + 8 + 10 + 6 = 33 (Wilcox would re-rank 1..6 -> 17)
    assert r.zero_method == "pratt" and r.statistic == _pratt_wplus(ZEROS) == 33.0
    assert r.pvalue == pytest.approx(_brute_p(ZEROS, "greater"), abs=1e-12)


def test_zero_is_exactly_zero_no_tolerance():
    tiny = list(ZEROS)
    tiny[4] = 1e-300                                                   # not zero: no epsilon classification
    r = _test(tiny)
    assert (r.n_zero, r.n_nonzero) == (3, 7)


def test_tied_absolute_differences_use_average_ranks():
    r = _test(TIES)
    assert r.n_tied_abs_nonzero == 6                                   # four 0.20 and two 0.10
    assert r.statistic == _pratt_wplus(TIES) == 45.0                   # average ranks (0.20 -> 6.5, 0.10 -> 2.5)
    assert r.pvalue == pytest.approx(_brute_p(TIES, "greater"), abs=1e-12)


# ---------------------------------------------------------------- seed, resamples, method configuration

def test_seeded_reproducible_and_seed_is_an_explicit_recorded_input():
    big = list(np.round(np.random.default_rng(0).normal(0.05, 0.3, 30), 6))   # 2^30 > 99,999: Monte Carlo
    a, b = _test(big, seed=TEST_SEED), _test(big, seed=TEST_SEED)
    c = _test(big, seed=TEST_SEED + 1)
    assert not a.exhaustive and a.pvalue == b.pvalue and (a.seed, c.seed) == (TEST_SEED, TEST_SEED + 1)
    assert abs(a.pvalue - c.pvalue) < 0.01                              # Monte Carlo error only


def test_explicit_permutation_config_no_auto_exact_or_correction(monkeypatch):
    seen = {}
    real = w.stats.wilcoxon

    def spy(*args, **kwargs):
        seen.update(kwargs)
        return real(*args, **kwargs)

    monkeypatch.setattr(w.stats, "wilcoxon", spy)
    r = _test(POS)
    assert isinstance(seen["method"], w.stats.PermutationMethod)       # never "auto" / "exact" / "asymptotic"
    assert seen["method"].n_resamples == 99_999 == N == r.n_resamples
    assert seen["zero_method"] == "pratt" and seen["correction"] is False and seen["alternative"] == "greater"
    assert r.scipy_version == "1.17.1"


@pytest.mark.parametrize("kw, match", [
    ({"seed": None}, "seed"), ({"seed": -1}, "seed"), ({"seed": 1.5}, "seed"), ({"seed": True}, "seed"),
    ({"n": 0}, "n_resamples"), ({"n": 99_999.0}, "n_resamples"),
    ({"alternative": "two-sided"}, "one-sided"), ({"alternative": "Greater"}, "one-sided"),
])
def test_invalid_configuration_rejected(kw, match):
    args = {"alternative": "greater", "seed": TEST_SEED, "n": N, **kw}
    with pytest.raises(w.WilcoxonError, match=match):
        _test(POS, args["alternative"], args["seed"], args["n"])


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf, None, "0.1", True])
def test_non_finite_or_non_numeric_differences_rejected(bad):
    vals = list(POS)
    vals[3] = bad
    with pytest.raises(w.WilcoxonError, match="finite number"):
        _test(vals)


def test_empty_input_rejected():
    with pytest.raises(w.WilcoxonError, match="non-empty"):
        w.signed_rank_test({}, alternative="greater", seed=TEST_SEED, n_resamples=N, min_eligible_stocks=MIN)


# ---------------------------------------------------------------- minimum sample, all-zero

def test_nine_stocks_inconclusive_ten_stocks_tested():
    nine = _test(POS[:9])
    assert nine.status == w.INCONCLUSIVE_SAMPLE and math.isnan(nine.pvalue) and nine.n_eligible == 9
    assert _test(POS).status == w.OK


def test_zero_difference_stocks_reach_the_minimum():
    vals = [0.3, 0.2, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]          # 10 eligible, 8 zero, 2 non-zero
    r = _test(vals)
    assert r.status == w.OK and (r.n_eligible, r.n_nonzero) == (10, 2)


def test_all_zero_differences_p_one_with_special_status():
    r = _test([0.0] * 12)
    assert r.status == w.ALL_ZERO and r.status != w.OK                 # never an ordinary (classifiable) test
    assert r.pvalue == 1.0 and r.statistic == 0.0
    assert (r.n_eligible, r.n_zero, r.n_nonzero) == (12, 12, 0) and len(r.stocks) == 12
    assert (r.alternative, r.zero_method, r.seed, r.n_resamples) == ("greater", "pratt", TEST_SEED, N)


def test_near_zero_difference_is_not_all_zero():
    vals = [0.0] * 11 + [1e-300]
    r = _test(vals)
    assert r.status == w.OK and (r.n_zero, r.n_nonzero) == (11, 1)
    # only the one non-zero stock's sign varies: W+ is 12 or 0, so P(W+ >= 12) = 0.5
    assert r.pvalue == pytest.approx(_brute_p(vals, "greater"), abs=1e-12) == 0.5


# ---------------------------------------------------------------- H1/H2 directions and Holm

def test_approved_direction_mapping():
    assert w.alternative_for("H1", "supported") == "greater"
    assert w.alternative_for("H1", "contradicted") == "less"
    assert w.alternative_for("H2", "supported") == "less"
    assert w.alternative_for("H2", "contradicted") == "greater"
    with pytest.raises(w.WilcoxonError, match="D51"):
        w.alternative_for("H3", "supported")
    with pytest.raises(w.WilcoxonError):
        w.alternative_for("H1", "qualified")


def test_holm_family_reuses_existing_adjustment():
    fam = [_test(POS), _test(TIES), _test(ZEROS)]
    assert w.holm_family(fam) == holm_adjust([r.pvalue for r in fam])
    assert w.holm_family(fam) == pytest.approx(holm_adjust([_brute_p(POS, "greater"), _brute_p(TIES, "greater"),
                                                            _brute_p(ZEROS, "greater")]))


def test_holm_family_with_one_inconclusive_comparison_keeps_three_members():
    pos, inc, ties = _test(POS), _test(POS[:9]), _test(TIES)
    assert inc.status == w.INCONCLUSIVE_SAMPLE and math.isnan(inc.pvalue)
    adj = w.holm_family([pos, inc, ties])
    assert len(adj) == 3                                               # family not shrunk
    assert w.holm_inputs([pos, inc, ties]) == [pos.pvalue, 1.0, ties.pvalue]     # placeholder for adjustment only
    assert adj == holm_adjust([pos.pvalue, 1.0, ties.pvalue])
    assert adj != holm_adjust([pos.pvalue, ties.pvalue]) + [1.0]       # not "adjust only the available ones"
    # the original result is untouched: missing raw p, status, eligibility
    assert inc.status == w.INCONCLUSIVE_SAMPLE and math.isnan(inc.pvalue) and inc.n_eligible == 9


def test_holm_family_with_all_zero_and_two_unavailable_comparisons():
    pos, zero, inc = _test(POS), _test([0.0] * 10), _test(POS[:5])
    assert zero.status == w.ALL_ZERO and zero.pvalue == 1.0
    adj = w.holm_family([pos, zero, inc])
    assert len(adj) == 3 and w.holm_inputs([pos, zero, inc]) == [pos.pvalue, 1.0, 1.0]
    assert adj == holm_adjust([pos.pvalue, 1.0, 1.0]) and adj[0] == min(1.0, 3 * pos.pvalue)
    assert zero.status == w.ALL_ZERO and inc.status == w.INCONCLUSIVE_SAMPLE and math.isnan(inc.pvalue)
    two_missing = w.holm_family([inc, _test(POS[:3]), pos])
    assert len(two_missing) == 3 and two_missing == holm_adjust([1.0, 1.0, pos.pvalue])


def test_holm_family_complete_unchanged_and_direction_check():
    fam = [_test(POS), _test(TIES), _test(ZEROS)]
    assert w.holm_inputs(fam) == [r.pvalue for r in fam]
    assert w.holm_family(fam) == holm_adjust([r.pvalue for r in fam])
    with pytest.raises(w.WilcoxonError, match="one direction"):
        w.holm_family([_test(POS, "greater"), _test(POS, "less")])
    with pytest.raises(w.WilcoxonError, match="empty"):
        w.holm_family([])
