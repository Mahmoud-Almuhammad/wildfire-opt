"""Tests for the review additions (2026-12-14): swap local search, exact f1 MILP, Friedman with sub-region blocks."""

import itertools

import numpy as np
import pytest

from wfo.algorithms import baselines, local_search, milp
from wfo.config import load_all, load_synthetic
from wfo.data.synthetic import generate_instance
from wfo.experiments import review
from wfo.model.problem import TYPES, EvaluationCounter, Problem, ProblemParams


def params(K_h=1, K_a=2, K_t=1, cmin=None):
    return ProblemParams(K_h=K_h, K_a=K_a, K_t=K_t, delta_tower=2.0, delta_none=10.0, threshold_min=15.0,
                         slope_coeff_per_deg=0.069, slope_cap_deg=20.0, tower_coverage_min=cmin)


@pytest.fixture(scope="module")
def tiny():
    return generate_instance(load_synthetic(), "tiny")


@pytest.fixture(scope="module")
def small():
    return generate_instance(load_synthetic(), "small")


def brute_force_f1(inst, p):
    best = None
    for h in itertools.combinations(range(inst.n_heli), p.K_h):
        for a in itertools.combinations(range(inst.n_engine), p.K_a):
            for t in itertools.combinations(range(inst.n_tower), p.K_t):
                ev = Problem(inst, p).evaluate_selection(h, a, t)
                if ev.feasible[0] and (best is None or ev.f1[0] < best):
                    best = float(ev.f1[0])
    return best


def coverages(inst, p):
    prob = Problem(inst, p)
    return sorted({float(prob.evaluate_selection([0] * p.K_h, list(range(p.K_a)), [k]).coverage[0])
                   for k in range(inst.n_tower)})


@pytest.mark.parametrize("K", [(1, 2, 1), (2, 1, 1), (1, 1, 2), (0, 2, 1)])
def test_milp_matches_brute_force(tiny, K):
    p = params(*K)
    r = milp.solve_f1(Problem(tiny, p))
    assert r["optimal"]
    assert r["f1_milp"] == pytest.approx(brute_force_f1(tiny, p), rel=1e-9)
    assert r["f1"] == pytest.approx(r["f1_milp"], rel=1e-9) and r["feasible"]
    assert {t: len(r["selection"][t]) for t in TYPES} == dict(zip(TYPES, K))


def test_milp_respects_binding_tower_constraint(tiny):
    covs = coverages(tiny, params(1, 2, 1))
    cmin = covs[-1]  # only the best-covering tower(s) are feasible
    p = params(1, 2, 1, cmin=cmin)
    r = milp.solve_f1(Problem(tiny, p))
    assert r["feasible"] and r["coverage"] >= cmin - 1e-12
    assert r["f1_milp"] == pytest.approx(brute_force_f1(tiny, p), rel=1e-9)
    infeasible = milp.solve_f1(Problem(tiny, params(1, 2, 1, cmin=1.0 + 1e-6)))
    assert infeasible["selection"] is None and not infeasible.get("optimal", False)


@pytest.mark.parametrize("K", [(2, 4, 2), (1, 3, 3)])
def test_milp_lower_than_heuristics_on_small(small, K):
    p = params(*K)
    r = milp.solve_f1(Problem(small, p))
    g = baselines.greedy(Problem(small, p))
    gs = local_search.greedy_swap(Problem(small, p))
    assert r["optimal"]
    assert r["f1"] <= gs["f1"] * (1 + 1e-9) <= g["f1"] * (1 + 1e-9)
    assert milp.gap_to_optimum(gs["f1"], r) >= -1e-9
    assert milp.gap_to_optimum(r["f1"], r) == pytest.approx(0.0, abs=1e-9)


def test_swap_result_is_a_local_optimum(small):
    p = params(2, 4, 2)
    r = local_search.greedy_swap(Problem(small, p))
    assert r["local_optimum"] and r["feasible"]
    sel = r["selection"]
    # no single same-type swap improves f1 (brute-force check)
    for t in TYPES:
        for out in sel[t]:
            for inn in range(Problem(small, p).n[t]):
                if inn in sel[t]:
                    continue
                trial = {k: list(v) for k, v in sel.items()}
                trial[t] = [c for c in trial[t] if c != out] + [inn]
                ev = Problem(small, p).evaluate_selection(*(trial[k] for k in TYPES))
                assert not (ev.feasible[0] and ev.f1[0] < r["f1"] * (1 - 1e-9))
    assert r["f1"] <= r["greedy"]["f1"] + 1e-12
    assert {t: len(sel[t]) for t in TYPES} == {"heli": 2, "engine": 4, "tower": 2}


def test_swap_moves_infeasible_start_to_feasibility(small):
    p = params(2, 4, 2)
    prob = Problem(small, p)
    covs = sorted(float(prob.evaluate_selection([0, 1], [0, 1, 2, 3], [a, b]).coverage[0])
                  for a, b in itertools.combinations(range(small.n_tower), 2))
    cmin = covs[len(covs) // 2]
    prob = Problem(small, params(2, 4, 2, cmin=cmin))
    worst = min(itertools.combinations(range(small.n_tower), 2),
                key=lambda s: prob.evaluate_selection([0, 1], [0, 1, 2, 3], list(s)).coverage[0])
    start = {"heli": [0, 1], "engine": [0, 1, 2, 3], "tower": list(worst)}
    assert prob.evaluate_selection(*(start[t] for t in TYPES)).violation[0] > 0
    r = local_search.swap_local_search(prob, start)
    assert r["feasible"] and r["local_optimum"]


def test_multistart_uses_exact_budget_and_is_reproducible(small):
    p = params(2, 4, 2)
    a = local_search.multistart_swap(Problem(small, p), budget=3000, seed=5)
    b = local_search.multistart_swap(Problem(small, p), budget=3000, seed=5)
    assert a["evaluations"] == 3000 and a["n_starts"] >= 2
    assert a["best"]["f1"] == b["best"]["f1"] and a["n_starts"] == b["n_starts"]
    gs = local_search.greedy_swap(Problem(small, p))
    assert a["best"]["f1"] <= gs["f1"] + 1e-12  # the first start is greedy + swaps


def test_swap_counts_every_evaluation(small):
    p = params(2, 4, 2)
    prob = Problem(small, p, counter=EvaluationCounter())
    r = local_search.greedy_swap(prob)
    assert r["evaluations"] == prob.counter.n_evaluations > 0


def test_exact_friedman_p():
    # k = 3, N = 4, identical rankings: 6 of the 6^4 configurations reach the maximum statistic
    ranks = np.tile([1.0, 2.0, 3.0], (4, 1))
    assert review.exact_friedman_p(ranks) == pytest.approx(6 / 6 ** 4)
    # a statistic of 0 is reached or exceeded by every configuration
    assert review.exact_friedman_p(np.array([[1, 2, 3], [3, 2, 1], [2, 1, 3], [2, 3, 1.0]]))\
        == pytest.approx(1.0)


def test_friedman_subregion_rows_from_repo_tables():
    cfg = load_all()
    rows, summary = review.friedman_subregion_rows(cfg)
    assert summary["reference_12_blocks"]["chi2"] == pytest.approx(24.0)
    for name in ("level_low", "level_base", "level_high", "subregion_mean_rank"):
        a = summary["analyses"][name]
        assert a["n_blocks"] == 4 and a["chi2"] == pytest.approx(8.0)
        assert a["exact_p"] == pytest.approx(6 / 1296)
    nem = {(r["analysis"], r["a"], r["b"]): r["significant"] for r in rows if r["test"] == "Nemenyi"}
    assert nem[("level_base", "nsga2", "pso")] and not nem[("level_base", "nsga2", "ga")]


def test_gap_rows():
    res = [{"instance": "X", "milp": {"optimal": True, "f1": 10.0, "f1_milp": 10.0, "f1_lower_bound": 10.0,
                                       "message": "ok", "time_solve_s": 1.0},
            "greedy_swap": {"f1": 10.0},
            "multistart_swap": [{"best_f1": 10.0}, {"best_f1": 10.2}],
            "phase6_f1_min_median": {"nsga2": 10.1, "ga": 10.5, "pso": 11.0, "greedy": 10.3}}]
    row = review.gap_rows(res)[0]
    assert row["gap_pct_nsga2_median"] == pytest.approx(1.0)
    assert row["gap_pct_greedy_swap"] == pytest.approx(0.0)
    assert row["gap_pct_multistart_swap_median"] == pytest.approx(1.0)


def test_sanity_reads_main_arm_not_greedy_seeded_arm():
    """phase6b_sanity.csv has two nsga2 rows per instance (main and nsga2_greedy_seeded); the review must use main."""
    import csv

    from wfo.config import load_all
    from wfo.experiments.review import _phase6_medians, _sanity

    cfg = load_all()
    rows = list(csv.DictReader(cfg.path("results/summary/phase6b_sanity.csv").open(encoding="utf-8")))
    sanity = _sanity(cfg)
    for name in {r["instance"] for r in rows}:
        want = {r["arm"]: float(r["f1_min_median"]) for r in rows if r["instance"] == name and r["algorithm"] == "nsga2"}
        got = _phase6_medians(sanity, name)
        assert got["nsga2"] == want["main"]
        assert got["greedy"] == next(float(r["f1_min_median"]) for r in rows
                                     if r["instance"] == name and r["arm"] == "greedy")
