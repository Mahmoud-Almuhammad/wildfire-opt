import itertools

import numpy as np
import pytest

from wfo.algorithms import baselines
from wfo.config import load_synthetic
from wfo.data.synthetic import generate_instance
from wfo.model.problem import EvaluationCounter, Problem, ProblemParams


def params(K_h=1, K_a=2, K_t=1, cmin=None):
    return ProblemParams(K_h=K_h, K_a=K_a, K_t=K_t, delta_tower=2.0, delta_none=10.0, threshold_min=15.0,
                         slope_coeff_per_deg=0.069, slope_cap_deg=20.0, tower_coverage_min=cmin)


@pytest.fixture(scope="module")
def small():
    return generate_instance(load_synthetic(), "small")


@pytest.fixture(scope="module")
def tiny():
    return generate_instance(load_synthetic(), "tiny")


def test_nondominated_2d():
    F = np.array([[1, 5], [2, 3], [2, 4], [3, 3], [4, 1], [1, 5], [5, 0.5]])
    assert baselines.nondominated_2d(F).tolist() == [0, 1, 4, 6]
    assert baselines.nondominated_2d(np.zeros((0, 2))).size == 0
    rng = np.random.default_rng(0)
    F = rng.random((300, 2))
    nd = set(baselines.nondominated_2d(F).tolist())
    for i in range(len(F)):  # brute force definition
        dominated = np.any(np.all(F <= F[i], axis=1) & np.any(F < F[i], axis=1))
        assert (i in nd) == (not dominated)


def test_random_search_uses_exact_budget_and_is_reproducible(small):
    a = baselines.random_search(Problem(small, params()), budget=1234, seed=7)
    b = baselines.random_search(Problem(small, params()), budget=1234, seed=7)
    c = baselines.random_search(Problem(small, params()), budget=1234, seed=8)
    assert a["evaluations"] == 1234
    for k in ("best_feasible_f1", "front_f1_f2", "front_f1_f2_alt", "n_feasible"):
        assert a[k] == b[k]
    assert a["best_feasible_f1"] != c["best_feasible_f1"]
    # the front is non-dominated and feasible
    front = a["front_f1_f2"]
    assert all(f["feasible"] for f in front)
    f1 = [f["f1"] for f in front]
    assert f1 == sorted(f1) and [f["f2"] for f in front] == sorted([f["f2"] for f in front], reverse=True)


def test_random_search_reports_no_feasible(small):
    r = baselines.random_search(Problem(small, params(cmin=1.0)), budget=50, seed=0)  # coverage 1 is unreachable
    assert r["n_feasible"] == 0 and r["best_feasible_f1"] is None and r["front_f1_f2"] == []
    assert r["best_any_f1"]["violation"] > 0


def test_greedy_matches_step_by_step_brute_force(tiny):
    prob = Problem(tiny, params(K_h=1, K_a=2, K_t=1))
    r = baselines.greedy(prob)
    # replay: at each step the chosen addition has the lowest f1 among all feasible additions
    # (ties as in baselines.greedy: f1 within the np.isclose tolerance of the lowest -> lowest global index)
    sel = {"heli": [], "engine": [], "tower": []}
    for step in r["steps"]:
        trials = []
        for t in ("heli", "engine", "tower"):
            if len(sel[t]) == prob.K[t]:
                continue
            for c in range(prob.n[t]):
                if c in sel[t]:
                    continue
                trial = {k: list(v) for k, v in sel.items()}
                trial[t].append(c)
                f1 = Problem(tiny, params(K_h=1, K_a=2, K_t=1)).evaluate_selection(
                    trial["heli"], trial["engine"], trial["tower"]).f1[0]
                trials.append((f1, prob.offset[t] + c, t, c))
        low = min(f for f, *_ in trials)
        best = min((x for x in trials if np.isclose(x[0], low, rtol=baselines.GREEDY_TIE_RTOL,
                                                     atol=baselines.GREEDY_TIE_ATOL)), key=lambda x: x[1])
        assert (step["type"], step["index"]) == (best[2], best[3])
        sel[best[2]].append(best[3])
    assert r["complete"] and r["selection"] == {k: sorted(v) for k, v in sel.items()}
    assert r["evaluations"] == prob.counter.n_evaluations
    assert r["steps"][0]["type"] in ("heli", "engine")  # a vehicle first (f1 = inf without one)
    # deterministic
    assert baselines.greedy(Problem(tiny, params(K_h=1, K_a=2, K_t=1)))["selection"] == r["selection"]


def test_greedy_near_ties_go_to_the_lowest_index(tiny):
    # f1 values within the tie tolerance count as equal (lowest global index wins); a real difference still wins
    def run(eps_rel):
        prob = Problem(tiny, params(K_h=1, K_a=1, K_t=1))
        orig = prob.addition_f1

        def scores(*args):
            out = orig(*args)
            low = min(float(f.min()) for _, _, f in out)
            flat = [(t, c, np.full(c.size, low)) for t, c, _ in out]
            t, c, f = flat[-1]
            f[-1] = low * (1 - eps_rel)  # the highest global index is "better" by eps_rel
            return flat

        prob.addition_f1 = scores
        step = baselines.greedy(prob)["steps"][0]
        return step["type"], step["index"]

    last = ("tower", tiny.n_tower - 1)
    assert run(1e-15) == ("heli", 0)  # float noise: a tie
    assert run(1e-9) == last          # a real (if small) difference


def test_greedy_is_optimal_or_close_on_tiny(tiny):
    # sanity: the greedy f1 is >= the brute-force optimum
    prob = Problem(tiny, params(K_h=1, K_a=1, K_t=1))
    g = baselines.greedy(prob)
    best = min(prob.evaluate_selection([h], [a], [t]).f1[0] for h, a, t in
               itertools.product(range(tiny.n_heli), range(tiny.n_engine), range(tiny.n_tower)))
    assert g["f1"] >= best - 1e-12


def test_existing_anchored_keeps_existing_sites():
    inst = generate_instance(load_synthetic(), "medium")
    prob = Problem(inst, params(K_h=4, K_a=3, K_t=8))
    r = baselines.existing_anchored(prob)
    assert r["selection"]["heli"] == [0, 1, 2, 3] and r["selection"]["tower"] == list(range(8))
    assert len(r["selection"]["engine"]) == 3 and all(s["type"] == "engine" for s in r["steps"])
    assert r["coverage"] == pytest.approx(prob.existing_coverage) and r["feasible"]
    with pytest.raises(ValueError, match="existing heli"):
        baselines.existing_anchored(Problem(inst, params(K_h=2, K_a=3, K_t=8)))


def test_greedy_stops_cleanly_when_budget_runs_out(small):
    prob = Problem(small, params(), counter=EvaluationCounter(budget=40, on_exhausted="stop"))
    r = baselines.greedy(prob)
    assert not r["complete"] and prob.counter.n_evaluations <= 40


def test_pymoo_adapter_counts_and_pilot_is_reproducible(small):
    from wfo.experiments.phase4 import pilot_nsga2

    prob = Problem(small, params())
    ranges = {"f1": [0.0, 100.0], "f2": [0.0, 1e4], "f2_alt": [0.0, 1.0]}
    a = pilot_nsga2(prob, ("f1", "f2"), budget=300, seed=1, ranges=ranges)
    assert a["evaluations"] <= 300 and prob.counter.n_evaluations == a["evaluations"]
    b = pilot_nsga2(Problem(small, params()), ("f1", "f2"), budget=300, seed=1, ranges=ranges)
    assert a["front"] == b["front"] and a["n_distinct_nd"] == b["n_distinct_nd"] >= 1


def test_pymoo_adapter_marks_rows_beyond_budget(small):
    from wfo.model.pymoo_problem import PymooProblem

    prob = Problem(small, params(), counter=EvaluationCounter(budget=5, on_exhausted="stop"))
    pp = PymooProblem(prob, ("f1", "f2_alt"))
    out = {}
    pp._evaluate(np.random.default_rng(0).random((8, prob.n_var)), out)
    assert np.isfinite(out["F"][:5]).all() and np.isinf(out["F"][5:]).all() and np.isinf(out["G"][5:]).all()
    assert prob.counter.n_evaluations == 5 and len(pp.archive[0][1]) == 5
