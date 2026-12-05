import itertools
import math

import numpy as np
import pytest

from wfo.config import load_all, load_synthetic
from wfo.data.synthetic import generate_instance
from wfo.model.instance import Instance, make_meta
from wfo.model.problem import (
    BudgetExhausted,
    EvaluationCounter,
    Problem,
    ProblemParams,
    growth_factor,
    load_problem,
    penalised,
    problem_params,
)

DT, DN, T = 2.0, 10.0, 15.0
COEFF, CAP = 0.069, 20.0


def params(K_h=1, K_a=1, K_t=1, cap=CAP, cmin=None):
    return ProblemParams(K_h=K_h, K_a=K_a, K_t=K_t, delta_tower=DT, delta_none=DN, threshold_min=T,
                         slope_coeff_per_deg=COEFF, slope_cap_deg=cap, tower_coverage_min=cmin)


def hand_instance(slope=(0.0, 10.0, 30.0), veg=(1.0, 0.5, 1.0), tower_existing=(True, False)):
    """3 cells, 2 heli, 1 engine, 2 towers with simple numbers."""
    w = np.array([0.5, 0.3, 0.2])
    return Instance(
        w=w, cell_xy=np.zeros((3, 2)),
        T_h=np.array([[3.0, 20.0], [8.0, 4.0], [30.0, 6.0]]),
        T_a=np.array([[5.0], [1.0], [2.0]]),
        V=np.array([[True, False, False], [False, True, True]]),
        heli_xy=np.zeros((2, 2)), engine_xy=np.zeros((1, 2)), tower_xy=np.zeros((2, 2)),
        cell_id=np.arange(3), heli_id=np.arange(2), engine_id=np.arange(1), tower_id=np.arange(2),
        tower_existing=np.array(tower_existing),
        cell_slope_deg=np.array(slope), cell_veg_score=np.array(veg),
        meta=make_meta("hand", "local-metres", "test", None),
    )


@pytest.fixture(scope="module")
def tiny():
    return generate_instance(load_synthetic(), "tiny")


# ---------------------------------------------------------------- reference implementation


def naive(inst, p, H, A, S):
    """Pure-Python loops, independent of the vectorised code."""
    n = inst.n_cells
    slope = [min(s, p.slope_cap_deg) if p.slope_cap_deg is not None else s for s in inst.cell_slope_deg]
    vmean = sum(inst.cell_veg_score) / n
    vs = [inst.cell_veg_score[i] / vmean * math.exp(p.slope_coeff_per_deg * slope[i]) for i in range(n)]
    g = [x / (sum(vs) / n) for x in vs]
    f1 = f2 = f2a = cov = 0.0
    for i in range(n):
        b = min([inst.T_h[i, j] for j in H] + [inst.T_a[i, j] for j in A])
        seen = any(inst.V[k, i] for k in S)
        t = (p.delta_tower if seen else p.delta_none) + b
        f1 += inst.w[i] * t
        f2 += inst.w[i] * (g[i] * t) ** 2
        f2a += inst.w[i] * (t > p.threshold_min)
        cov += inst.w[i] * seen
    return f1, f2, f2a, cov


def all_selections(inst, K_h, K_a, K_t):
    return list(itertools.product(itertools.combinations(range(inst.n_heli), K_h),
                                  itertools.combinations(range(inst.n_engine), K_a),
                                  itertools.combinations(range(inst.n_tower), K_t)))


@pytest.mark.parametrize("K", [(1, 1, 1), (2, 2, 1), (1, 0, 2), (0, 2, 1)])
def test_brute_force_matches_decoder_and_evaluation(tiny, K):
    p = params(*K)
    prob = Problem(tiny, p)
    sels = all_selections(tiny, *K)
    ref = np.array([naive(tiny, p, *s) for s in sels])
    X = np.array([prob.encode(*s) for s in sels])
    ev = prob.evaluate(X)
    assert prob.counter.n_evaluations == len(sels)
    for k, s in enumerate(sels):  # decode(one-hot) gives back the selection
        assert prob.decode(X[k]).row(0) == {"heli": list(s[0]), "engine": list(s[1]), "tower": list(s[2])}
    np.testing.assert_allclose(ev.f1, ref[:, 0], rtol=1e-12)
    np.testing.assert_allclose(ev.f2, ref[:, 1], rtol=1e-12)
    np.testing.assert_allclose(ev.f2_alt, ref[:, 2], atol=1e-12)
    np.testing.assert_allclose(ev.coverage, ref[:, 3], atol=1e-12)
    assert int(np.argmin(ev.f1)) == int(np.argmin(ref[:, 0]))  # brute-force optimum found identically
    # random keys: every decoded solution's value equals the brute-force value of that selection
    rng = np.random.default_rng(0)
    Xr = rng.random((200, prob.n_var))
    sel, evr = prob.decode(Xr), prob.evaluate(Xr)
    lookup = {s: r for s, r in zip(sels, ref)}
    for k in range(len(sel)):
        r = lookup[tuple(tuple(x) for x in sel.key(k))]
        assert evr.f1[k] == pytest.approx(r[0], rel=1e-12) and evr.f2[k] == pytest.approx(r[1], rel=1e-12)
    assert evr.f1.min() >= ref[:, 0].min() - 1e-12


# ---------------------------------------------------------------- model details


def test_delta_logic_and_f1():
    inst = hand_instance()
    prob = Problem(inst, params(K_h=1, K_a=1, K_t=1))
    # heli 0 + engine 0: b = [3, 1, 2]; tower 0 sees cell 0 only
    ev = prob.evaluate_selection([0], [0], [0])
    t = np.array([DT + 3, DN + 1, DN + 2])
    assert ev.f1[0] == pytest.approx(inst.w @ t)
    # tower 1 sees cells 1, 2
    ev = prob.evaluate_selection([0], [0], [1])
    assert ev.f1[0] == pytest.approx(inst.w @ np.array([DN + 3, DT + 1, DT + 2]))
    # no tower selected (partial selection): every cell gets delta_none
    ev = prob.evaluate_selection([0], [0], [])
    assert ev.f1[0] == pytest.approx(inst.w @ np.array([DN + 3, DN + 1, DN + 2]))
    assert ev.coverage[0] == 0.0
    # no vehicle: infinite times
    ev = prob.evaluate_selection([], [], [1])
    assert np.isinf(ev.f1[0]) and np.isinf(ev.f2[0]) and ev.f2_alt[0] == pytest.approx(1.0)


def test_f2_formula_on_hand_made_cells():
    inst = hand_instance()
    slope, veg = np.array([0.0, 10.0, 30.0]), np.array([1.0, 0.5, 1.0])
    for cap in (CAP, None):
        theta = np.minimum(slope, cap) if cap is not None else slope
        vs = veg / veg.mean() * np.exp(COEFF * theta)
        g = vs / vs.mean()
        np.testing.assert_allclose(growth_factor(slope, veg, COEFF, cap), g)
        assert g.mean() == pytest.approx(1.0)
        prob = Problem(inst, params(cap=cap))
        ev = prob.evaluate_selection([0], [0], [0])
        t = np.array([DT + 3, DN + 1, DN + 2])
        assert ev.f2[0] == pytest.approx(np.sum(inst.w * (g * t) ** 2))
    # cap active: 30 deg is treated as 20 deg
    g_cap = growth_factor(slope, veg, COEFF, CAP)
    g_20 = growth_factor(np.array([0.0, 10.0, 20.0]), veg, COEFF, None)
    np.testing.assert_allclose(g_cap, g_20)
    # McArthur: +10 degrees doubles the slope factor (exp(0.69) ~ 2)
    s = growth_factor(np.array([0.0, 10.0]), np.ones(2), COEFF, None)
    assert s[1] / s[0] == pytest.approx(math.exp(0.69))
    # uniform cells: g = 1 and f2 = sum w t^2
    flat = hand_instance(slope=(5.0, 5.0, 5.0), veg=(0.7, 0.7, 0.7))
    ev = Problem(flat, params()).evaluate_selection([0], [0], [0])
    assert ev.f2[0] == pytest.approx(np.sum(flat.w * np.array([DT + 3, DN + 1, DN + 2]) ** 2))


def test_f2_alt_boundary_t_equal_T_is_covered():
    inst = hand_instance()
    # heli 1: b = [20, 4, 6]; tower 1 sees cells 1, 2 -> t = [30, 6, 8]; no tower -> [30, 14, 16]
    prob = Problem(inst, params(K_a=0))
    assert prob.evaluate_selection([1], [], [1]).f2_alt[0] == pytest.approx(0.5)
    assert prob.evaluate_selection([1], [], []).f2_alt[0] == pytest.approx(0.5 + 0.2)
    # t exactly 15: heli 0 at cell 1 has b = 8 -> t = 10 + 8 = 18; make T_h = 5 so t = 15
    inst2 = Instance(**{**{k: getattr(inst, k) for k in ("w", "cell_xy", "T_a", "V", "heli_xy", "engine_xy",
                                                          "tower_xy", "cell_id", "heli_id", "engine_id", "tower_id",
                                                          "tower_existing", "cell_slope_deg", "cell_veg_score")},
                        "T_h": np.full((3, 2), 5.0), "meta": inst.meta})
    ev = Problem(inst2, params(K_a=0)).evaluate_selection([0], [], [])
    assert ev.f2_alt[0] == 0.0  # t = 15 everywhere: covered


def test_constraint_from_existing_towers_and_override():
    inst = hand_instance(tower_existing=(True, False))
    prob = Problem(inst, params())
    assert prob.existing_coverage == pytest.approx(0.5) and prob.coverage_min == pytest.approx(0.5)
    ev = prob.evaluate_selection([0], [0], [1])  # coverage 0.5 -> g = 0, feasible
    assert ev.coverage[0] == pytest.approx(0.5) and ev.g[0] == pytest.approx(0.0) and ev.feasible[0]
    prob2 = Problem(hand_instance(tower_existing=(False, True)), params())  # c = 0.5 (tower 1)
    ev = prob2.evaluate_selection([0], [0], [0])
    assert ev.feasible[0] and ev.violation[0] == 0.0
    prob3 = Problem(inst, params(cmin=0.9))
    ev = prob3.evaluate_selection([0], [0], [1])
    assert ev.g[0] == pytest.approx(0.4) and ev.violation[0] == pytest.approx(0.4) and not ev.feasible[0]
    assert penalised(ev, ev.f1, 100.0)[0] == pytest.approx(ev.f1[0] + 40.0)
    assert Problem(hand_instance(tower_existing=(False, False)), params()).coverage_min == 0.0
    with pytest.raises(ValueError):
        penalised(ev, ev.f1, -1.0)


def test_objective_matrix():
    prob = Problem(hand_instance(), params())
    ev = prob.evaluate(np.full((2, prob.n_var), 0.5))
    assert ev.F(("f1", "f2_alt")).shape == (2, 2)
    np.testing.assert_array_equal(ev.F()[:, 1], ev.f2)
    with pytest.raises(ValueError, match="unknown objectives"):
        ev.F(("f3",))


# ---------------------------------------------------------------- decoding


def test_decode_tie_break_and_validation():
    prob = Problem(hand_instance(), params(K_h=1, K_a=1, K_t=1))
    sel = prob.decode(np.array([0.5, 0.5, 0.3, 0.7, 0.7]))  # heli tie -> 0; tower tie -> 0
    assert sel.row(0) == {"heli": [0], "engine": [0], "tower": [0]}
    sel = prob.decode(np.array([0.4, 0.5, 0.0, 0.2, 0.9]))
    assert sel.row(0) == {"heli": [1], "engine": [0], "tower": [1]}
    for bad in (np.array([1.1, 0, 0, 0, 0]), np.array([-0.1, 0, 0, 0, 0]), np.array([np.nan, 0, 0, 0, 0]),
                np.zeros(4)):
        with pytest.raises(ValueError):
            prob.decode(bad)
    assert prob.counter.n_evaluations == 0


def test_batch_equals_loop_of_singles(tiny):
    prob = Problem(tiny, params(2, 2, 1))
    X = np.random.default_rng(1).random((50, prob.n_var))
    batch = prob.evaluate(X)
    singles = [prob.evaluate(x) for x in X]
    for name in ("f1", "f2", "f2_alt", "coverage", "g"):
        np.testing.assert_allclose(getattr(batch, name), [getattr(s, name)[0] for s in singles], rtol=1e-13)
    assert prob.counter.n_evaluations == 100


def test_chunking_does_not_change_results(tiny, monkeypatch):
    prob = Problem(tiny, params(2, 2, 1))
    X = np.random.default_rng(2).random((37, prob.n_var))
    a = prob.evaluate(X)
    prob._chunk = 4
    b = prob.evaluate(X)
    np.testing.assert_allclose(a.f1, b.f1, rtol=1e-13)  # BLAS may sum in a different order
    np.testing.assert_allclose(a.f2, b.f2, rtol=1e-13)


# ---------------------------------------------------------------- counter and budget


def test_counter_counts_every_call(tiny):
    c = EvaluationCounter()
    prob = Problem(tiny, params(1, 1, 1), counter=c)
    prob.evaluate(np.full(prob.n_var, 0.5))
    prob.evaluate(np.random.default_rng(0).random((7, prob.n_var)))
    prob.evaluate_selection([0], [1], [])
    scores = prob.addition_f1([], [], [])
    assert sum(s[1].size for s in scores) == tiny.n_heli + tiny.n_engine + tiny.n_tower
    assert c.n_evaluations == 1 + 7 + 1 + 8
    scores = prob.addition_f1([0], [], [])  # heli full -> only engines and towers
    assert {s[0] for s in scores} == {"engine", "tower"}
    assert c.n_evaluations == 17 + 3 + 2
    assert prob.addition_f1([0], [0], [0]) == [] and c.n_evaluations == 22


def test_budget_raise_evaluates_nothing(tiny):
    c = EvaluationCounter(budget=10, on_exhausted="raise")
    prob = Problem(tiny, params(), counter=c)
    prob.evaluate(np.random.default_rng(0).random((8, prob.n_var)))
    with pytest.raises(BudgetExhausted):
        prob.evaluate(np.random.default_rng(0).random((3, prob.n_var)))
    assert c.n_evaluations == 8 and not c.exhausted
    with pytest.raises(BudgetExhausted):
        prob.addition_f1([], [], [])  # needs 8
    assert c.n_evaluations == 8
    prob.evaluate(np.random.default_rng(0).random((2, prob.n_var)))
    assert c.exhausted and c.remaining == 0
    with pytest.raises(BudgetExhausted):
        prob.evaluate_selection([0], [0], [0])


def test_budget_stop_evaluates_exactly_the_remainder(tiny):
    c = EvaluationCounter(budget=10, on_exhausted="stop")
    prob = Problem(tiny, params(), counter=c)
    X = np.random.default_rng(0).random((8, prob.n_var))
    assert len(prob.evaluate(X)) == 8
    ev = prob.evaluate(X)
    assert len(ev) == 2 and c.n_evaluations == 10 and c.exhausted
    np.testing.assert_allclose(ev.f1, Problem(tiny, params()).evaluate(X[:2]).f1, rtol=1e-13)
    assert len(prob.evaluate(X)) == 0 and len(prob.evaluate_selection([0], [0], [0])) == 0
    assert prob.addition_f1([], [], []) == [] and c.n_evaluations == 10


def test_counter_validation():
    with pytest.raises(ValueError):
        EvaluationCounter(budget=-1)
    with pytest.raises(ValueError):
        EvaluationCounter(on_exhausted="ignore")
    with pytest.raises(ValueError):
        EvaluationCounter().request(-1)


# ---------------------------------------------------------------- greedy support


def test_addition_f1_matches_full_evaluation(tiny):
    prob = Problem(tiny, params(2, 2, 1))
    start = ([1], [], [])
    for t, cand, f1 in prob.addition_f1(*start):
        for c, v in zip(cand, f1):
            sel = [list(x) for x in start]
            sel[("heli", "engine", "tower").index(t)].append(int(c))
            ref = prob.evaluate_selection(*sel).f1[0]
            assert v == pytest.approx(ref, rel=1e-12)
    towers = [s for s in prob.addition_f1([], [], []) if s[0] == "tower"][0]
    assert np.isinf(towers[2]).all()  # no vehicle yet


# ---------------------------------------------------------------- construction and config


def test_problem_rejects_bad_counts_and_missing_attributes(tiny):
    with pytest.raises(ValueError, match="outside"):
        Problem(tiny, params(K_h=4))
    with pytest.raises(ValueError, match="at least 1"):
        Problem(tiny, params(K_h=0, K_a=0))
    plain = Instance(**{k: getattr(tiny, k) for k in ("w", "cell_xy", "T_h", "T_a", "V", "heli_xy", "engine_xy",
                                                        "tower_xy", "cell_id", "heli_id", "engine_id", "tower_id")},
                     meta=tiny.meta)
    with pytest.raises(ValueError, match="cell_slope_deg"):
        Problem(plain, params())


def test_load_problem_from_config(tiny):
    cfg = load_all()
    p = problem_params(cfg, "mugla_ref")
    assert (p.K_h, p.K_a, p.K_t, p.delta_tower, p.delta_none, p.threshold_min) == (12, 30, 28, 2.0, 10.0, 15.0)
    assert (p.slope_coeff_per_deg, p.slope_cap_deg, p.tower_coverage_min) == (0.069, 20.0, None)
    assert problem_params(cfg, "mugla_ref", slope_cap_deg=None).slope_cap_deg is None
    prob = load_problem(cfg, "synthetic_tiny", instance=tiny)
    assert prob.name == "synthetic_tiny" and prob.K == {"heli": 1, "engine": 1, "tower": 1}
    with pytest.raises(KeyError):
        problem_params(cfg, "nowhere")
