"""Phase 5: metrics, archive, Deb's rules, PSO, and the common runner interface."""

import itertools

import numpy as np
import pytest

from wfo.algorithms.archive import Archive
from wfo.algorithms.deb import deb_better
from wfo.algorithms.metrics import hv2d, normalise, scalarise, split_budget, spread, weight_vectors
from wfo.algorithms.pso import PSO
from wfo.config import load_all, load_synthetic
from wfo.data.synthetic import generate_instance
from wfo.model.problem import EvaluationCounter, Evaluation, Problem, Selection, problem_params

SCENARIO = "synthetic_medium"
SMALL = {"ga": {"pop_size": 20, "mutation_prob_var_per_n": 1.0},
         "nsga2": {"pop_size": 20, "mutation_prob_var_per_n": 1.0},
         "pso": {"swarm_size": 20, "velocity_clamp": 0.2}}
STOCHASTIC = ("ga", "nsga2", "pso", "random_search")


@pytest.fixture(scope="module")
def cfg():
    return load_all()


@pytest.fixture(scope="module")
def medium():
    return generate_instance(load_synthetic(), "medium")


def run(alg, inst, cfg, seed, budget):
    from wfo.algorithms.runner import run as _run

    return _run(alg, inst, SCENARIO, seed, budget, cfg, overrides=SMALL.get(alg))


def strip_time(rec):
    return {k: v for k, v in rec.items() if k != "wall_time_s"}


# ---------------------------------------------------------------- metrics


@pytest.mark.parametrize("B,M", [(0, 5), (1, 5), (4, 5), (5, 5), (20000, 5), (20003, 5), (99999, 7)])
def test_split_budget_sums_to_B(B, M):
    parts = split_budget(B, M)
    assert len(parts) == M and sum(parts) == B and max(parts) - min(parts) <= 1


def test_weight_vectors_include_extremes():
    W = weight_vectors(5)
    assert np.allclose(W[:, 0], [0, 0.25, 0.5, 0.75, 1]) and np.allclose(W.sum(axis=1), 1)
    assert np.allclose(scalarise(np.array([[1.0, 3.0]]), W), [[3.0, 2.5, 2.0, 1.5, 1.0]])


def test_normalise_maps_bounds_to_unit_box():
    assert np.allclose(normalise([[2.0, 10.0], [4.0, 30.0]], [2.0, 10.0], [4.0, 30.0]), [[0, 0], [1, 1]])


def test_hv2d_hand_computed():
    ref = (1.1, 1.1)
    assert hv2d(np.zeros((0, 2)), ref) == 0.0
    assert hv2d([[0.0, 0.0]], ref) == pytest.approx(1.21)
    # two points: 0.1x1.1 strip... (0.1,0.5): (1.0)(0.6); (0.5,0.1): (0.6)(0.4) -> 0.6 + 0.24
    assert hv2d([[0.1, 0.5], [0.5, 0.1]], ref) == pytest.approx(0.84)
    # dominated and duplicate points add nothing; points at or beyond ref add nothing
    assert hv2d([[0.1, 0.5], [0.5, 0.1], [0.6, 0.6], [0.1, 0.5]], ref) == pytest.approx(0.84)
    assert hv2d([[1.1, 0.0], [0.0, 1.2]], ref) == 0.0


def test_hv2d_equals_pymoo():
    from pymoo.indicators.hv import HV

    rng = np.random.default_rng(3)
    for n in (1, 5, 40):
        P = rng.random((n, 2)) * 1.2
        assert hv2d(P) == pytest.approx(HV(ref_point=np.array([1.1, 1.1]))(P[np.all(P < 1.1, axis=1)])
                                        if np.any(np.all(P < 1.1, axis=1)) else 0.0, rel=1e-12)


def test_spread():
    assert np.allclose(spread([[0.2, 0.9]]), [0, 0])
    assert np.allclose(spread([[0.2, 0.9], [0.5, 0.1], [0.3, 0.4]]), [0.3, 0.8])


# ---------------------------------------------------------------- Deb's rules

# (f_a, v_a, f_b, v_b, a better than b?)
DEB_PAIRS = [
    (1.0, 0.0, 2.0, 0.0, True),    # both feasible: lower objective
    (3.0, 0.0, 2.0, 0.0, False),
    (9.0, 0.0, 0.1, 0.5, True),    # feasible beats infeasible, whatever the objective
    (0.1, 0.2, 9.0, 0.0, False),
    (0.1, 0.3, 9.0, 0.1, False),   # both infeasible: lower violation, whatever the objective
    (9.0, 0.1, 0.1, 0.3, True),
]


def test_deb_better_on_hand_made_pairs():
    fa, va, fb, vb, expect = map(np.array, zip(*DEB_PAIRS))
    assert deb_better(fa, va, fb, vb).tolist() == expect.tolist()
    for f_a, v_a, f_b, v_b, e in DEB_PAIRS:
        assert bool(deb_better(f_a, v_a, f_b, v_b)) is e


def test_pymoo_ga_tournament_and_survival_follow_deb():
    from pymoo.algorithms.soo.nonconvex.ga import FitnessSurvival, comp_by_cv_and_fitness
    from pymoo.core.population import Population
    from pymoo.core.problem import Problem as PymooBase

    for f_a, v_a, f_b, v_b, e in DEB_PAIRS:
        pop = Population.new("X", np.zeros((2, 1)), "F", np.array([[f_a], [f_b]]), "G", np.array([[v_a], [v_b]]))
        winner = comp_by_cv_and_fitness(pop, np.array([[0, 1]]), random_state=np.random.default_rng(0))
        assert int(winner.ravel()[0]) == (0 if e else 1)
        prob = PymooBase(n_var=1, n_obj=1, n_ieq_constr=1, xl=0, xu=1)
        best = FitnessSurvival().do(prob, pop, n_survive=1)
        assert best.get("F")[0, 0] == (f_a if e else f_b)


def test_pymoo_nsga2_survival_is_feasible_first():
    from pymoo.core.population import Population
    from pymoo.core.problem import Problem as PymooBase
    from pymoo.operators.survival.rank_and_crowding import RankAndCrowding

    F = np.array([[1, 2], [2, 1], [0, 0], [0.5, 0.5], [0.1, 0.1]], float)
    G = np.array([[0.0], [0.0], [0.5], [0.2], [0.9]])
    pop = Population.new("X", np.zeros((5, 1)), "F", F, "G", G)
    prob = PymooBase(n_var=1, n_obj=2, n_ieq_constr=1, xl=0, xu=1)
    out = RankAndCrowding().do(prob, pop, n_survive=3).get("F")
    assert sorted(map(tuple, out)) == [(0.5, 0.5), (1, 2), (2, 1)]  # 2 feasible + the least-violating


# ---------------------------------------------------------------- archive


def fake_eval(F, g):
    n = len(F)
    return Evaluation(F[:, 0], F[:, 1], np.zeros(n), np.ones(n), g)


def fake_sel(start, n):
    ids = np.arange(start, start + n)[:, None]
    return Selection(ids, ids, ids)


def brute_nd(F):
    keep = []
    for i, a in enumerate(F):
        dominated = any(np.all(b <= a) and np.any(b < a) for j, b in enumerate(F) if j != i)
        if not dominated and not any(np.array_equal(a, F[k]) for k in keep):
            keep.append(i)
    return F[keep]


def test_archive_keeps_only_feasible_nondominated_points():
    rng = np.random.default_rng(7)
    arch, seen = Archive(), []
    for b in range(30):
        F = np.round(rng.random((8, 2)), 1)  # coarse grid -> ties and duplicates
        g = np.where(rng.random(8) < 0.3, 0.2, -0.1)
        arch.add(fake_sel(8 * b, 8), fake_eval(F, g))
        seen.append(F[g <= 0])
        expect = brute_nd(np.vstack(seen))
        assert sorted(map(tuple, arch.F)) == sorted(map(tuple, expect))
        assert len({tuple(f) for f in arch.F}) == len(arch)
    recs = arch.records()
    assert [r["f1"] for r in recs] == sorted(r["f1"] for r in recs)
    # infeasible points never enter, even if they dominate everything
    n = len(arch)
    arch.add(fake_sel(9999, 1), fake_eval(np.array([[-1.0, -1.0]]), np.array([0.01])))
    assert len(arch) == n and not np.any(np.all(arch.F < 0, axis=1))


def test_archive_keeps_first_of_equal_points():
    arch = Archive()
    arch.add(fake_sel(0, 1), fake_eval(np.array([[1.0, 1.0]]), np.array([0.0])))
    arch.add(fake_sel(5, 1), fake_eval(np.array([[1.0, 1.0]]), np.array([-0.5])))
    assert len(arch) == 1 and arch.selections[0]["heli"] == [0]


# ---------------------------------------------------------------- PSO


def test_pso_velocity_clamp_clipping_and_zero_start():
    rng = np.random.default_rng(1)
    target = rng.random(6) * 3 - 1  # partly outside [0, 1] -> pulls particles to the bounds

    def evaluate(X):
        return np.sum((X - target) ** 2, axis=1), np.zeros(len(X))

    sw = PSO(6, 10, 0.7298, 1.49618, 1.49618, 0.1, 5, evaluate)
    x0 = sw.x.copy()
    assert np.all(sw.v == 0) and np.all((0 <= x0) & (x0 <= 1))
    assert sw.step(10) == 10 and np.array_equal(sw.x, x0)  # first step only evaluates
    for _ in range(50):
        prev = sw.x.copy()
        sw.step(10)
        assert np.all(np.abs(sw.v) <= 0.1 + 1e-15)
        assert np.all((0 <= sw.x) & (sw.x <= 1))
        assert np.all(np.abs(sw.x - prev) <= 0.1 + 1e-15)
    assert np.any(sw.x == 0.0) or np.any(sw.x == 1.0)


def test_pso_partial_step_updates_only_evaluated_particles():
    def evaluate(X):
        return X.sum(axis=1), np.zeros(len(X))

    sw = PSO(4, 6, 0.7298, 1.49618, 1.49618, 0.2, 2, evaluate)
    sw.step(6)
    sw.step(6)
    x, v, pb = sw.x.copy(), sw.v.copy(), sw.pbest_x.copy()
    assert sw.step(2) == 2
    assert np.array_equal(sw.x[2:], x[2:]) and np.array_equal(sw.v[2:], v[2:]) and np.array_equal(sw.pbest_x[2:], pb[2:])


def test_pso_gbest_uses_deb_rules():
    vals = iter([(np.array([0.1, 5.0, 3.0]), np.array([0.4, 0.0, 0.0]))])
    sw = PSO(2, 3, 0.7298, 1.49618, 1.49618, 0.2, 0, lambda X: next(vals))
    sw.step(3)
    assert sw.g == 2  # feasible with the lower objective; the infeasible 0.1 loses


# ---------------------------------------------------------------- observer hook


def test_problem_observers_see_complete_counted_solutions(cfg, medium):
    seen = []
    p = Problem(medium, problem_params(cfg, SCENARIO), counter=EvaluationCounter(budget=7, on_exhausted="stop"))
    p.observers.append(lambda sel, ev: seen.append(len(ev)))
    X = np.random.default_rng(0).random((5, p.n_var))
    p.evaluate(X)
    p.evaluate(X)  # only 2 rows within the budget
    assert seen == [5, 2]
    p2 = Problem(medium, problem_params(cfg, SCENARIO))
    p2.observers.append(lambda sel, ev: seen.append(("sel", len(ev))))
    p2.evaluate_selection([0], [], [])  # partial: counted, not observed
    p2.evaluate_selection([0, 1, 2, 3], list(range(8)), list(range(8)))
    assert seen[2:] == [("sel", 1)] and p2.counter.n_evaluations == 2


# ---------------------------------------------------------------- runner


@pytest.mark.parametrize("alg", STOCHASTIC)
@pytest.mark.parametrize("budget", [7, 1203])
def test_runner_uses_exactly_the_budget(alg, budget, cfg, medium):
    rec = run(alg, medium, cfg, 0, budget)
    assert rec["evaluations"] == rec["evaluations_observed"] == budget
    assert [c["evaluations"] for c in rec["convergence"]] == ([500, 1000, 1203] if budget == 1203 else [7])
    if alg in ("ga", "pso"):
        assert sum(rec["run_info"]["sub_used"]) == budget == sum(rec["run_info"]["sub_budgets"])
        assert rec["run_info"]["sub_budgets"] == split_budget(budget, 5)


def test_counter_raises_instead_of_overrunning(cfg, medium):
    from wfo.model.problem import BudgetExhausted

    p = Problem(medium, problem_params(cfg, SCENARIO), counter=EvaluationCounter(budget=3, on_exhausted="raise"))
    X = np.random.default_rng(0).random((4, p.n_var))
    with pytest.raises(BudgetExhausted):
        p.evaluate(X)
    assert p.counter.n_evaluations <= 3


@pytest.mark.parametrize("alg", STOCHASTIC)
def test_runner_same_seed_same_record(alg, cfg, medium):
    a, b = run(alg, medium, cfg, 4, 640), run(alg, medium, cfg, 4, 640)
    assert strip_time(a) == strip_time(b)
    assert strip_time(run(alg, medium, cfg, 5, 640))["archive"] != a["archive"]


def test_runner_record_contents(cfg, medium):
    rec = run("nsga2", medium, cfg, 0, 600)
    assert rec["archive_size"] == len(rec["archive"]) > 0
    F = np.array([[a["f1"], a["f2"]] for a in rec["archive"]])
    assert len(brute_nd(F)) == len(F)
    ideal, nadir = rec["normalisation"]["ideal"], rec["normalisation"]["nadir"]
    assert rec["hv"] == pytest.approx(hv2d(normalise(F, ideal, nadir)))
    for bw in rec["best_per_weight"]:
        assert bw["value"] == pytest.approx(scalarise(normalise(F, ideal, nadir), bw["weights"]).min())


@pytest.mark.parametrize("alg", ["ga", "pso", "nsga2"])
def test_state_at_b_equals_a_run_with_budget_b(alg, cfg, medium):
    """Interleaving: the checkpoint at 500 of a longer run equals a run with budget 500 (pop 20 divides 100)."""
    long, short = run(alg, medium, cfg, 2, 1500), run(alg, medium, cfg, 2, 500)
    c = long["convergence"][0]
    assert c["evaluations"] == 500
    assert c["hv"] == short["hv"] and c["archive_size"] == short["archive_size"]
    assert c["best_per_weight"] == [b["value"] for b in short["best_per_weight"]]


def test_interleaved_subruns_equal_sequential(cfg, medium):
    from pymoo.algorithms.soo.nonconvex.ga import GA

    from wfo.algorithms import runner

    ideal, nadir = runner.scenario_normalisation(cfg, SCENARIO)
    gc = cfg.algorithms.ga.__class__(**{**cfg.algorithms.ga.__dict__, **SMALL["ga"]})
    W = weight_vectors(3)

    def archive(interleaved):
        p = Problem(medium, problem_params(cfg, SCENARIO), counter=EvaluationCounter(budget=330, on_exhausted="raise"))
        arch = Archive()
        p.observers.append(arch.add)
        ops = runner._genetic_operators(gc, p.n_var)
        subs = [runner._PymooSubRun(GA(**ops), runner._pymoo_problem(p, ideal, nadir, w), s, 110)
                for w, s in zip(W, (11, 12, 13))]
        if interleaved:
            runner._interleave(subs, p.counter)
        else:
            for s in subs:
                runner._interleave([s], p.counter)
        return sorted(map(tuple, arch.F)), [s.used for s in subs]

    assert archive(True) == archive(False)


def test_deterministic_baselines_report_their_evaluations(cfg, medium):
    from wfo.algorithms.runner import run as _run

    for alg in ("greedy", "existing_anchored"):
        rec = _run(alg, medium, SCENARIO, 0, None, cfg)
        assert rec["evaluations"] > 0 and rec["budget"] is None
        res = rec["run_info"]["result"]
        assert rec["archive_size"] == (1 if res["feasible"] else 0)
        if res["feasible"]:
            assert (rec["archive"][0]["f1"], rec["archive"][0]["f2"]) == (res["f1"], res["f2"])


def test_runner_rejects_missing_budget_and_unknown_algorithm(cfg, medium):
    from wfo.algorithms.runner import run as _run

    with pytest.raises(ValueError):
        _run("ga", medium, SCENARIO, 0, None, cfg, overrides=SMALL["ga"])
    with pytest.raises(ValueError):
        _run("sa", medium, SCENARIO, 0, 100, cfg)


# ---------------------------------------------------------------- normalisation and CLI


def test_stored_normalisation_recomputes(cfg, medium):
    from wfo.algorithms.normalisation import reference_bounds

    b = reference_bounds(cfg, SCENARIO, medium)
    nm = cfg.scenarios.scenarios[SCENARIO].normalisation
    assert np.allclose(b["ideal"], nm.ideal, rtol=1e-12) and np.allclose(b["nadir"], nm.nadir, rtol=1e-12)
    assert b["evaluations"] >= cfg.algorithms.common.normalisation_n_random


def test_propose_budget_rule():
    from wfo.experiments.phase5 import propose_budget

    cp = np.arange(500, 5001, 500)
    curves = {"a": np.tile(np.linspace(0.5, 1.0, 10), (3, 1)), "b": np.tile(np.r_[np.full(3, 0.9), np.ones(7)], (3, 1))}
    p = propose_budget(curves, cp, 0.01, 1000)
    # a: 0.99 first reached at the last checkpoint (5000); b: at 2000
    assert p["per_algorithm"] == {"a": 5000, "b": 2000} and p["proposed_B"] == 5000
    p = propose_budget({"b": curves["b"]}, cp, 0.01, 1500)
    assert p["raw"] == 2000 and p["proposed_B"] == 3000


def test_jobs_do_not_change_results(cfg, tmp_path):
    from wfo.experiments.phase5 import run_jobs

    if not cfg.path(cfg.scenarios.scenarios[SCENARIO].instance).exists():
        pytest.skip("synthetic_medium.npz not generated (python -m wfo.data.synthetic)")

    specs = [{"algorithm": alg, "scenario": SCENARIO, "seed": s, "budget": 300, "overrides": SMALL.get(alg),
              "config_dir": str(cfg.config_dir), "out": str(tmp_path / f"{alg}_{s}_{{}}.json")}
             for alg, s in itertools.product(("ga", "pso"), (0, 1))]
    one = run_jobs([{**s, "out": s["out"].format(1)} for s in specs], 1)
    two = run_jobs([{**s, "out": s["out"].format(2)} for s in specs], 2)
    drop = ("wall_time_s", "file")
    assert [{k: v for k, v in r.items() if k not in drop} for r in one] == \
        [{k: v for k, v in r.items() if k not in drop} for r in two]


# ---------------------------------------------------------------- Phase 5b additions


def test_dominance_helpers():
    from wfo.algorithms.runner import dominating, not_dominated_by

    F = np.array([[1.0, 5.0], [2.0, 2.0], [3.0, 1.0], [2.0, 3.0], [2.5, 2.5]])
    assert dominating(F, (2.0, 3.0)).tolist() == [False, True, False, False, False]
    # (2, 3) dominates (2.5, 2.5)? no (2.5 < 3); equals itself -> counted as dominated
    assert not_dominated_by(F, (2.0, 3.0)) == 4
    assert not_dominated_by(np.zeros((0, 2)), (1, 1)) == 0
    # float noise (same selection evaluated singly vs in a batch) is neither an improvement nor a new point
    noisy = np.array([[18.2856, 410.38 - 3.4e-13]])
    assert not dominating(noisy, (18.2856, 410.38))[0] and not_dominated_by(noisy, (18.2856, 410.38)) == 0
    assert dominating(np.array([[18.2856, 410.0]]), (18.2856, 410.38))[0]


def test_seed_keys_decode_to_the_selection(cfg, medium):
    from wfo.algorithms import baselines
    from wfo.algorithms.runner import seed_keys

    p = Problem(medium, problem_params(cfg, SCENARIO))
    g = baselines.greedy(p)
    x = seed_keys(p, g["selection"], np.random.default_rng(0).random(p.n_var))
    sel = p.decode(x[None, :])
    assert sel.row(0) == {t: sorted(v) for t, v in g["selection"].items()}
    ev = p.evaluate(x[None, :])
    assert (ev.f1[0], ev.f2[0]) == pytest.approx((g["f1"], g["f2"]), rel=1e-12)
    with pytest.raises(ValueError):
        seed_keys(p, g["selection"], np.ones(p.n_var))


@pytest.mark.parametrize("alg", ["ga", "nsga2"])
def test_seeded_run_evaluates_the_seed_and_tracks_reference_points(alg, cfg, medium):
    from wfo.algorithms import baselines
    from wfo.algorithms.runner import run as _run

    g = baselines.greedy(Problem(medium, problem_params(cfg, SCENARIO)))
    ref = {"greedy": [g["f1"], g["f2"]]}
    rec = _run(alg, medium, SCENARIO, 0, 1000, cfg, overrides=SMALL[alg], reference_points=ref,
               seed_selection=g["selection"])
    assert rec["evaluations"] == 1000 and rec["run_info"]["seed_selection"] == g["selection"]
    F = np.array([[a["f1"], a["f2"]] for a in rec["archive"]])
    # the greedy point was evaluated: it is in the archive or dominated by an archive point
    assert np.any(np.all(F <= np.array([g["f1"], g["f2"]]) * (1 + 1e-12), axis=1))
    for c in rec["convergence"]:
        assert c["not_dominated_by"]["greedy"] <= c["archive_size"]
    last = rec["convergence"][-1]
    assert (last["f1_min"], last["f2_min"]) == (F[:, 0].min(), F[:, 1].min())
    plain = _run(alg, medium, SCENARIO, 0, 1000, cfg, overrides=SMALL[alg])
    assert "not_dominated_by" not in plain["convergence"][-1]
    with pytest.raises(ValueError):
        _run("pso", medium, SCENARIO, 0, 100, cfg, overrides=SMALL["pso"], seed_selection=g["selection"])


def test_district_table_totals(cfg):
    from wfo.experiments.phase5b import district_table

    out = cfg.paths.outputs
    if not all(cfg.path(p).exists() for p in (out.admin, out.grid, out.candidates, out.firms_events, out.instance)):
        pytest.skip("processed real data not built")
    from wfo.model.instance import load_instance

    table, info = district_table(cfg)
    total = table[-1]
    inst = load_instance(cfg.path(out.instance))
    assert total["district"] == "total" and len(table) == 13 + 2
    assert total["demand_cells"] == len(inst.w) and total["w_share"] == pytest.approx(1.0)
    assert (total["heli_candidates"], total["engine_candidates"], total["tower_candidates"]) == \
        (inst.n_heli, inst.n_engine, inst.n_tower)
    assert (total["existing_heli"], total["existing_tower"]) == (int(inst.heli_existing.sum()), int(inst.tower_existing.sum()))
    assert info["outside_events"]["n"] == table[-2]["events_train"] + table[-2]["events_val"]
