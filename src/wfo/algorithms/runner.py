"""Common interface for all algorithms and baselines (roadmap Phase 5).

    run(algorithm, instance, scenario, seed, budget, cfg) -> record (JSON-serialisable dict)

algorithm: ga | nsga2 | pso | random_search | greedy | existing_anchored.

* One EvaluationCounter(budget, 'raise') per run; every batch is cut to the remaining budget before it is
  evaluated, so the budget is used exactly and never exceeded.
* A Recorder observes every evaluated complete solution: it keeps the external archive (feasible
  non-dominated (f1, f2)) and writes a checkpoint every ``log_every_evaluations`` evaluations (archive HV
  with the scenario's fixed normalisation, archive size and spread, best scalarised value per weight vector).
* GA and PSO optimise the weighted sum of normalised (f1, f2) for M weight vectors, one sub-run each with
  budget split_budget(B, M); the sub-runs are interleaved one generation/iteration at a time, so at any
  total b every sub-run has used ~b/M (their dynamics do not depend on the budget). NSGA-II uses B in one run.
* Constraint handling: Deb's feasibility rules (pymoo's CV-based tournament/survival; PSO via deb_better).
"""

from __future__ import annotations

import time
from dataclasses import asdict

import numpy as np

from wfo.algorithms import baselines
from wfo.algorithms.archive import Archive
from wfo.algorithms.metrics import hv2d, normalise, scalarise, split_budget, spread, weight_vectors
from wfo.algorithms.pso import PSO
from wfo.model.instance import Instance
from wfo.model.problem import EvaluationCounter, Evaluation, Problem, Selection, problem_params

ALGORITHMS = ("ga", "nsga2", "pso", "random_search", "greedy", "existing_anchored")
RANDOM_BATCH = 500        # random-search batch size (speed only)
MAX_EMPTY_ASKS = 20       # stop a pymoo sub-run that keeps proposing only duplicates (never seen in practice)


DOMINANCE_RTOL = 1e-9  # relative tolerance: the same selection evaluated singly or in a batch differs by ~1e-13


def not_dominated_by(F: np.ndarray, point, rtol: float = DOMINANCE_RTOL) -> int:
    """Number of rows of F (f1, f2) better than ``point`` by more than ``rtol`` (relative) in at least one
    objective, i.e. neither dominated by nor equal to it."""
    F, p = np.asarray(F, dtype=float).reshape(-1, 2), np.asarray(point, dtype=float)
    return int(np.sum(np.any(F < p - rtol * np.abs(p), axis=1)))


def dominating(F: np.ndarray, point, rtol: float = DOMINANCE_RTOL) -> np.ndarray:
    """Boolean mask of the rows of F (f1, f2) that dominate ``point``: no worse in both objectives and better by
    more than ``rtol`` (relative) in at least one (both comparisons with the same tolerance)."""
    F, p = np.asarray(F, dtype=float).reshape(-1, 2), np.asarray(point, dtype=float)
    tol = rtol * np.abs(p)
    return np.all(F <= p + tol, axis=1) & np.any(F < p - tol, axis=1)


class Recorder:
    """Archive + convergence log (every ``every`` evaluations) + full archive copies at ``snapshot_at``
    (evaluation counts of this run). Batches are split at every such boundary, so both land exactly."""

    def __init__(self, ideal, nadir, ref, weights: np.ndarray, every: int, reference_points: dict | None = None,
                 snapshot_at=()):
        self.ideal, self.nadir, self.ref = np.asarray(ideal), np.asarray(nadir), tuple(ref)
        self.weights, self.every = weights, every
        self.reference_points = dict(reference_points or {})
        self.snapshot_at = sorted({int(s) for s in snapshot_at if s > 0})
        self.archive = Archive()
        self.n = 0
        self.log: list[dict] = []
        self.archives: dict[int, list[dict]] = {}

    def _next_boundary(self) -> int:
        b = (self.n // self.every + 1) * self.every
        return min([b] + [s for s in self.snapshot_at if s > self.n])

    def __call__(self, sel: Selection, ev: Evaluation) -> None:
        start, m = 0, len(ev)
        while start < m:
            take = min(m - start, self._next_boundary() - self.n)
            part = slice(start, start + take)
            self.archive.add(Selection(sel.heli[part], sel.engine[part], sel.tower[part]), ev.take(part))
            self.n += take
            start += take
            if self.n % self.every == 0:
                self.log.append(self.snapshot())
            if self.n in self.snapshot_at:
                self.archives[self.n] = self.archive.records()

    def snapshot(self) -> dict:
        Fn = normalise(self.archive.F, self.ideal, self.nadir)
        out = {"evaluations": self.n, "hv": hv2d(Fn, self.ref), "archive_size": len(self.archive)}
        sp = spread(Fn)
        out["spread_f1"], out["spread_f2"] = float(sp[0]), float(sp[1])
        out["best_per_weight"] = (scalarise(Fn, self.weights).min(axis=0).tolist() if len(Fn)
                                  else [None] * len(self.weights))
        F = self.archive.F
        out["f1_min"], out["f2_min"] = (float(F[:, 0].min()), float(F[:, 1].min())) if len(F) else (None, None)
        if self.reference_points:
            out["not_dominated_by"] = {k: not_dominated_by(F, p) for k, p in self.reference_points.items()}
        return out

    def best_per_weight(self) -> list[dict]:
        Fn = normalise(self.archive.F, self.ideal, self.nadir)
        if not len(Fn):
            return [{"weights": w.tolist(), "value": None} for w in self.weights]
        S = scalarise(Fn, self.weights)  # same computation as snapshot(), so values agree bit for bit
        out = []
        for m, w in enumerate(self.weights):
            k = int(np.argmin(S[:, m]))
            out.append({"weights": w.tolist(), "value": float(S[k, m]), "f1": float(self.archive.F[k, 0]),
                        "f2": float(self.archive.F[k, 1])})
        return out


# ---------------------------------------------------------------- pymoo drivers


def seed_keys(problem: Problem, selection: dict, base: np.ndarray) -> np.ndarray:
    """Random keys that decode to ``selection``: ``base`` (uniform in [0, 1)) with the selected candidates' keys
    set to 1.0, i.e. above every other key."""
    x = np.array(base, dtype=float)
    if np.any(x >= 1.0):
        raise ValueError("base keys must be < 1")
    for t, idx in selection.items():
        x[problem.offset[t] + np.asarray(idx, dtype=np.int64)] = 1.0
    return x


def _seeded_sampling(problem: Problem, selection: dict):
    """pymoo uniform random sampling whose first individual is replaced by the keys of ``selection``."""
    from pymoo.operators.sampling.rnd import FloatRandomSampling

    class _Seeded(FloatRandomSampling):
        def _do(self, pproblem, n_samples, *args, **kwargs):
            X = super()._do(pproblem, n_samples, *args, **kwargs)
            X[0] = seed_keys(problem, selection, X[0])
            return X

    return _Seeded()


def _genetic_operators(gc, n_var: int, sampling=None):
    from pymoo.operators.crossover.sbx import SBX
    from pymoo.operators.mutation.pm import PM
    from pymoo.operators.sampling.rnd import FloatRandomSampling

    from wfo.config import ALGORITHMS_FILE, require

    k = require(gc.mutation_prob_var_per_n, ALGORITHMS_FILE, "mutation_prob_var_per_n")
    return dict(
        pop_size=int(require(gc.pop_size, ALGORITHMS_FILE, "pop_size")),
        sampling=sampling if sampling is not None else FloatRandomSampling(),
        crossover=SBX(prob=gc.crossover_prob, eta=gc.crossover_eta, prob_var=gc.crossover_prob_var),
        mutation=PM(prob=gc.mutation_prob, eta=gc.mutation_eta, prob_var=min(1.0, k / n_var)),
        eliminate_duplicates=gc.eliminate_duplicates,
    )


def _pymoo_problem(problem: Problem, ideal, nadir, weights=None):
    """pymoo problem evaluating through ``problem`` (counted). weights None -> (f1, f2); else the weighted sum."""
    from pymoo.core.problem import Problem as _Base

    class _P(_Base):
        def __init__(self):
            super().__init__(n_var=problem.n_var, n_obj=2 if weights is None else 1, n_ieq_constr=1, xl=0.0, xu=1.0)

        def _evaluate(self, x, out, *args, **kwargs):
            ev = problem.evaluate(np.clip(np.asarray(x, dtype=float), 0.0, 1.0))
            Fn = normalise(ev.F(("f1", "f2")), ideal, nadir)
            out["F"] = Fn if weights is None else scalarise(Fn, weights)[:, None]
            out["G"] = ev.g[:, None]

    return _P()


class _PymooSubRun:
    def __init__(self, algorithm, pproblem, seed: int, cap: int):
        from pymoo.core.evaluator import Evaluator
        from pymoo.core.termination import NoTermination

        algorithm.setup(pproblem, termination=NoTermination(), seed=int(seed), verbose=False)
        self.alg, self.pproblem, self.cap = algorithm, pproblem, cap
        self.evaluator = Evaluator()
        self.used, self.empty, self.done = 0, 0, cap <= 0

    def step(self, counter: EvaluationCounter) -> None:
        room = min(self.cap - self.used, counter.remaining)
        if room <= 0:
            self.done = True
            return
        pop = self.alg.ask()
        if pop is None or len(pop) == 0:
            self.empty += 1
            self.done = self.empty >= MAX_EMPTY_ASKS
            return
        pop = pop[:room]
        self.evaluator.eval(self.pproblem, pop)
        self.alg.tell(infills=pop)
        self.used += len(pop)
        self.done = self.used >= self.cap


def _interleave(subruns, counter: EvaluationCounter) -> None:
    while not all(s.done for s in subruns) and counter.remaining > 0:
        for s in subruns:
            if not s.done:
                s.step(counter)


def _sub_seeds(seed: int, M: int) -> list[int]:
    return [int(s.generate_state(1)[0]) for s in np.random.SeedSequence(seed).spawn(M)]


def _sampling(problem, seed_selection):
    return None if seed_selection is None else _seeded_sampling(problem, seed_selection)


def _run_ga(problem, cfg, seed, budget, ideal, nadir, weights, seed_selection=None):
    from pymoo.algorithms.soo.nonconvex.ga import GA

    ops = _genetic_operators(cfg.algorithms.ga, problem.n_var, _sampling(problem, seed_selection))
    caps = split_budget(budget, len(weights))
    subs = [_PymooSubRun(GA(**ops), _pymoo_problem(problem, ideal, nadir, w), s, c)
            for w, s, c in zip(weights, _sub_seeds(seed, len(weights)), caps)]
    _interleave(subs, problem.counter)
    return {"pop_size": ops["pop_size"], "sub_budgets": caps, "sub_used": [s.used for s in subs]}


def _run_nsga2(problem, cfg, seed, budget, ideal, nadir, weights, seed_selection=None):
    from pymoo.algorithms.moo.nsga2 import NSGA2

    ops = _genetic_operators(cfg.algorithms.nsga2, problem.n_var, _sampling(problem, seed_selection))
    sub = _PymooSubRun(NSGA2(**ops), _pymoo_problem(problem, ideal, nadir), seed, budget)
    _interleave([sub], problem.counter)
    return {"pop_size": ops["pop_size"]}


def _run_pso(problem, cfg, seed, budget, ideal, nadir, weights):
    from wfo.config import ALGORITHMS_FILE, require

    pc = cfg.algorithms.pso
    size = int(require(pc.swarm_size, ALGORITHMS_FILE, "pso.swarm_size"))
    clamp = require(pc.velocity_clamp, ALGORITHMS_FILE, "pso.velocity_clamp")
    caps = split_budget(budget, len(weights))

    def evaluator(w):
        def f(X):
            ev = problem.evaluate(X)
            return scalarise(normalise(ev.F(("f1", "f2")), ideal, nadir), w), ev.violation
        return f

    swarms = [PSO(problem.n_var, size, pc.chi, pc.c1, pc.c2, clamp, s, evaluator(w))
              for w, s in zip(weights, _sub_seeds(seed, len(weights)))]
    used = [0] * len(swarms)
    while problem.counter.remaining > 0 and any(u < c for u, c in zip(used, caps)):
        for m, sw in enumerate(swarms):
            room = min(caps[m] - used[m], problem.counter.remaining)
            if room > 0:
                used[m] += sw.step(room)
    return {"swarm_size": size, "velocity_clamp": clamp, "sub_budgets": caps, "sub_used": used}


def _run_random(problem, cfg, seed, budget, ideal, nadir, weights):
    rng = np.random.default_rng(seed)
    while problem.counter.remaining > 0:
        problem.evaluate(rng.random((min(RANDOM_BATCH, problem.counter.remaining), problem.n_var)))
    return {}


# ---------------------------------------------------------------- interface


def scenario_normalisation(cfg, scenario: str) -> tuple[np.ndarray, np.ndarray]:
    from wfo.config import SCENARIOS_FILE, require

    nm = require(cfg.scenarios.scenarios[scenario].normalisation, SCENARIOS_FILE, f"scenarios.{scenario}.normalisation")
    return np.asarray(nm.ideal, dtype=float), np.asarray(nm.nadir, dtype=float)


def run(algorithm: str, instance: Instance, scenario: str, seed: int, budget: int | None, cfg,
        normalisation: tuple | None = None, overrides: dict | None = None, reference_points: dict | None = None,
        seed_selection: dict | None = None, snapshot_at=(), evaluation_offset: int = 0) -> dict:
    """Run one algorithm on ``instance`` with the scenario's K and normalisation (or ``normalisation`` =
    (ideal, nadir)). ``overrides``: replace fields of the algorithm's config (tuning). Budget is required for
    ga/nsga2/pso/random_search; greedy and existing-anchored ignore it and report their evaluation count.
    ``reference_points`` {name: (f1, f2)}: each checkpoint counts the archive points not dominated by (and not
    equal to) each point. ``seed_selection`` {type: indices} (ga, nsga2 only; diagnostic): the first individual
    of every initial population encodes this selection (seed_keys), the rest are uniform random.
    ``snapshot_at``: total evaluation counts at which the full archive is saved (record key archive_snapshots);
    ``evaluation_offset``: evaluations spent before this run and counted towards the total (the greedy-seeded arm
    counts greedy's), so a snapshot at total s is taken after s - offset evaluations of this run. Totals that this
    run does not reach (s - offset <= 0 or > budget) are listed under snapshots_not_reached. Deterministic methods
    take no snapshots (their archive is one solution)."""
    import dataclasses

    if algorithm not in ALGORITHMS:
        raise ValueError(f"unknown algorithm '{algorithm}'; choose from {ALGORITHMS}")
    if seed_selection is not None and algorithm not in ("ga", "nsga2"):
        raise ValueError(f"seed_selection is only implemented for ga and nsga2, not {algorithm}")
    if overrides:
        section = getattr(cfg.algorithms, algorithm)
        alg_cfg = dataclasses.replace(cfg.algorithms, **{algorithm: dataclasses.replace(section, **overrides)})
        cfg = dataclasses.replace(cfg, algorithms=alg_cfg)
    ideal, nadir = normalisation if normalisation is not None else scenario_normalisation(cfg, scenario)
    ac = cfg.algorithms.common
    weights = weight_vectors(cfg.scenarios.experiment.n_weight_vectors)
    deterministic = algorithm in ("greedy", "existing_anchored")
    if not deterministic and (budget is None or budget < 1):
        raise ValueError(f"{algorithm} needs a positive budget")
    counter = EvaluationCounter(budget=None if deterministic else budget, on_exhausted="raise")
    problem = Problem(instance, problem_params(cfg, scenario), counter=counter, name=scenario)
    if evaluation_offset < 0:
        raise ValueError("evaluation_offset must be >= 0")
    wanted = {} if deterministic else {int(s): int(s) - evaluation_offset for s in snapshot_at}
    reachable = {s: k for s, k in wanted.items() if 0 < k <= budget}
    rec = Recorder(ideal, nadir, ac.hv_reference, weights, ac.log_every_evaluations, reference_points,
                   snapshot_at=reachable.values())
    problem.observers.append(rec)

    t0 = time.perf_counter()
    extra = {}
    if algorithm == "greedy":
        extra = {"result": _strip(baselines.greedy(problem))}
    elif algorithm == "existing_anchored":
        extra = {"result": _strip(baselines.existing_anchored(problem))}
    else:
        driver = {"ga": _run_ga, "nsga2": _run_nsga2, "pso": _run_pso, "random_search": _run_random}[algorithm]
        kw = {} if seed_selection is None else {"seed_selection": seed_selection}
        extra = driver(problem, cfg, seed, budget, ideal, nadir, weights, **kw)
        if seed_selection is not None:
            extra["seed_selection"] = {t: [int(i) for i in v] for t, v in seed_selection.items()}
    wall = time.perf_counter() - t0
    if not rec.log or rec.log[-1]["evaluations"] != rec.n:
        rec.log.append(rec.snapshot())
    if not deterministic and counter.n_evaluations != budget:
        raise RuntimeError(f"{algorithm} used {counter.n_evaluations} of {budget} evaluations")
    final = rec.log[-1]
    return {
        "algorithm": algorithm, "scenario": scenario, "seed": seed, "budget": budget,
        "evaluations": counter.n_evaluations, "evaluations_observed": rec.n, "wall_time_s": wall,
        "config": _algorithm_config(cfg, algorithm), "run_info": extra,
        "normalisation": {"ideal": ideal.tolist(), "nadir": nadir.tolist(), "hv_reference": list(ac.hv_reference)},
        "reference_points": {k: [float(v) for v in p] for k, p in (reference_points or {}).items()},
        "hv": final["hv"], "archive_size": final["archive_size"],
        "spread": {"f1": final["spread_f1"], "f2": final["spread_f2"]},
        "best_per_weight": rec.best_per_weight(),
        "archive": rec.archive.records(),
        "convergence": rec.log,
        "evaluation_offset": evaluation_offset,
        "archive_snapshots": {str(s): rec.archives[k] for s, k in reachable.items()},
        "snapshots_not_reached": sorted(set(wanted) - set(reachable)),
    }


def _strip(result: dict) -> dict:
    return {k: v for k, v in result.items() if k != "steps"}


def _algorithm_config(cfg, algorithm: str) -> dict:
    if algorithm in ("ga", "nsga2", "pso"):
        return asdict(getattr(cfg.algorithms, algorithm))
    return {}
