"""Phase 7 statistics: A12 with ties, Holm, the stratified bootstrap (fixed seed), Friedman / Nemenyi, Wilcoxon."""

import math

import numpy as np
import pytest

from wfo.experiments import phase7 as P
from wfo.experiments.phase6c import a12, holm


def test_a12_counts_ties_as_half():
    assert a12([1, 2, 3], [1, 2, 3]) == pytest.approx(0.5)
    assert a12([5, 5], [5, 5]) == pytest.approx(0.5)
    assert a12([2, 3], [1, 1]) == 1.0
    assert a12([1, 1], [2, 3]) == 0.0
    # x = [1, 2], y = [2]: P(X > Y) = 0, P(X = Y) = 1/2 -> 0.25
    assert a12([1, 2], [2]) == pytest.approx(0.25)
    x, y = np.array([3.0, 1.0, 2.0]), np.array([2.0, 2.0])
    assert a12(x, y) + a12(y, x) == pytest.approx(1.0)


def test_holm_known_example():
    # sorted p 0.01, 0.02, 0.03, 0.04 with m = 4: 0.04, 0.06, 0.06 (monotone), 0.06
    assert holm([0.04, 0.01, 0.03, 0.02]) == pytest.approx([0.06, 0.04, 0.06, 0.06])
    assert holm([0.5, 0.9]) == pytest.approx([1.0, 1.0])            # capped at 1
    out = holm([None, 0.01, 0.2])                                   # None stays out of the family
    assert out[0] is None and out[1:] == pytest.approx([0.02, 0.2])


def test_bootstrap_fixed_seed_is_reproducible_and_order_free():
    rng = np.random.default_rng(1)
    a = [rng.normal(20, 3, 12), rng.normal(18, 3, 10)]
    b = [x + rng.normal(1, 1, x.size) for x in a]
    r1 = P.bootstrap_pair(a, b, 2000, 0.95, np.random.SeedSequence([0, 1, 12]))
    r2 = P.bootstrap_pair(a, b, 2000, 0.95, np.random.SeedSequence([0, 1, 12]))
    assert r1 == r2
    r3 = P.bootstrap_pair(a, b, 2000, 0.95, np.random.SeedSequence([0, 2, 12]))
    assert r3["diff_mean_t_ci_low"] != r1["diff_mean_t_ci_low"]     # another stream gives another resample
    d = np.concatenate([x - y for x, y in zip(a, b)])
    assert r1["diff_mean_t"] == pytest.approx(d.mean())             # pooled point estimate: each event once
    assert r1["diff_mean_t_ci_low"] < r1["diff_mean_t"] < r1["diff_mean_t_ci_high"]
    assert r1["a_mean_t"] - r1["b_mean_t"] == pytest.approx(r1["diff_mean_t"])


def test_bootstrap_resamples_within_strata():
    # stratum values are constant, so a within-stratum resample cannot change the pooled mean
    a, b = [np.full(5, 10.0), np.full(3, 20.0)], [np.zeros(5), np.zeros(3)]
    r = P.bootstrap_pair(a, b, 500, 0.95, np.random.SeedSequence([0]))
    expected = (5 * 10 + 3 * 20) / 8
    assert r["diff_mean_t"] == r["diff_mean_t_ci_low"] == r["diff_mean_t_ci_high"] == pytest.approx(expected)
    idx = P.bootstrap_indices([5, 3], 100, np.random.default_rng(0))
    assert idx[0].shape == (100, 5) and idx[1].shape == (100, 3) and idx[1].max() < 3


def test_bootstrap_shares_use_thresholds():
    a, b = [np.array([10.0, 16.0, 21.0, 14.0])], [np.array([16.0, 16.0, 16.0, 16.0])]
    r = P.bootstrap_pair(a, b, 200, 0.95, np.random.SeedSequence([3]))
    assert r["a_share_within_15"] == pytest.approx(0.5) and r["b_share_within_15"] == 0.0
    assert r["diff_share_within_20"] == pytest.approx(0.75 - 1.0)


def test_nemenyi_cd_matches_demsar_table():
    # Demsar (2006) Table 5(a): q_0.05 = 2.343 for k = 3, 2.569 for k = 4
    assert P.nemenyi_cd(3, 12, 0.05) == pytest.approx(2.343 * math.sqrt(3 * 4 / (6 * 12)), rel=1e-3)
    assert P.nemenyi_cd(4, 10, 0.05) == pytest.approx(2.569 * math.sqrt(4 * 5 / (6 * 10)), rel=1e-3)


def test_friedman_nemenyi_ranks_and_pairs():
    table = np.array([[3.0, 2.0, 1.0]] * 12)          # method 0 always best
    r = P.friedman_nemenyi(table, ["a", "b", "c"], 0.05)
    assert r["mean_rank"] == {"a": 1.0, "b": 2.0, "c": 3.0}
    assert r["chi2"] == pytest.approx(24.0) and r["significant"]
    assert all(p["significant"] for p in r["pairs"])  # rank differences 1, 1, 2 > CD 0.957
    tied = P.friedman_nemenyi(np.array([[1.0, 1.0, 0.0]] * 6), ["a", "b", "c"], 0.05)
    assert tied["mean_rank"]["a"] == tied["mean_rank"]["b"] == 1.5


def test_wilcoxon_and_mann_whitney_edge_cases():
    w = P.wilcoxon_paired(np.zeros(5))
    assert w["p"] is None and w["n_nonzero"] == 0
    w = P.wilcoxon_paired(np.array([-1.0, -2.0, -3.0, 0.0, -0.5, -1.5]))
    assert w["n_nonzero"] == 5 and w["n_a_faster"] == 5 and w["p"] < 0.1
    m = P.mann_whitney([1.0, 1.0], [1.0, 1.0])
    assert m["p"] is None and m["A12"] == 0.5


def test_markdown_formatting():
    assert P._fmt(None) == "–" and P._fmt(True) == "yes"
    assert P._fmt(0.000012, "p_holm") == "1.20e-05" and P._fmt(0.0123, "p") == "0.0123"
    assert P._fmt(20.0) == "20" and P._fmt(1.23456) == "1.235"
    assert P._fmt(1e-6, "seed-level MWU p Holm") == "1.00e-06"
