"""Tests for the verification of the review (2026-12-19): the f1 MILP with some types fixed, the engine-count rule."""

import itertools

import numpy as np
import pytest

from wfo.config import load_all, load_synthetic
from wfo.data.synthetic import generate_instance
from wfo.experiments import verify_review as V
from wfo.model.problem import ENGINE, HELI, TOWER, Problem, ProblemParams


def params(K_h=1, K_a=2, K_t=1):
    return ProblemParams(K_h=K_h, K_a=K_a, K_t=K_t, delta_tower=2.0, delta_none=10.0, threshold_min=15.0,
                         slope_coeff_per_deg=0.069, slope_cap_deg=20.0, tower_coverage_min=None)


@pytest.fixture(scope="module")
def tiny():
    return generate_instance(load_synthetic(), "tiny")


@pytest.mark.parametrize("K", [(1, 2, 1), (2, 2, 1)])
def test_fixed_milp_optimises_only_the_free_type(tiny, K):
    p = params(*K)
    heli, tower = list(range(K[0])), [tiny.n_tower - 1]
    prob = Problem(tiny, p)
    r = V._solve_fixed(prob, {HELI: heli, TOWER: tower}, time_limit_s=60, rel_gap=1e-9)
    assert r["optimal"] and r["selection"][HELI] == heli and r["selection"][TOWER] == tower
    best = min(float(Problem(tiny, p).evaluate_selection(heli, a, tower).f1[0])
               for a in itertools.combinations(range(tiny.n_engine), K[1]))
    assert r["f1"] == pytest.approx(best, rel=1e-9)
    assert r["f1_milp"] == pytest.approx(r["f1"], rel=1e-9)


def test_fixed_milp_rejects_wrong_counts(tiny):
    with pytest.raises(ValueError):
        V._solve_fixed(Problem(tiny, params()), {HELI: [0, 1]}, time_limit_s=10, rel_gap=1e-9)


def test_engine_counts_reproduce_main_K_a():
    cfg = load_all()
    rc = V.load_review(cfg)
    rows = V.engine_counts(cfg, rc)  # raises if the main total does not give the instances' K_a
    by_total = {}
    for r in rows:
        by_total.setdefault(r["engine_total"], []).append(r["K_a"])
    assert sum(by_total[cfg.scenarios.scenarios["mugla_ref"].K_a]) == cfg.scenarios.scenarios["mugla_ref"].K_a
    assert np.all(np.asarray(by_total[rc.engines93.engine_total]) >= 1)
