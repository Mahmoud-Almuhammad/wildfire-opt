"""Per-scenario normalisation bounds from a reference set, fixed before any algorithm runs
(decisions.md 2026-12-07): n uniform random keys (seeded) + greedy + existing-anchored; ideal / nadir =
component-wise min / max of (f1, f2) over the feasible reference solutions. Existing-anchored is left out where
it is not defined (more existing sites of a type than K)."""

from __future__ import annotations

import numpy as np

from wfo.algorithms import baselines
from wfo.model.instance import Instance
from wfo.model.problem import EvaluationCounter, Problem, ProblemParams, problem_params


def existing_defined(problem: Problem) -> bool:
    """Existing-anchored is defined when no type has more existing sites than K."""
    inst = problem.instance
    return all(int(getattr(inst, f"{t}_existing").sum()) <= problem.K[t] for t in problem.K)


def tower_anchored_keys(problem: Problem, n: int, seed: int) -> np.ndarray:
    """n random-key vectors whose tower part selects the existing towers (their keys 1.0, every other key uniform
    in [0, 1)): random extra towers when K_t > existing; helibase and engine parts uniform random."""
    X = np.random.default_rng(seed).random((n, problem.n_var))
    idx = np.flatnonzero(problem.instance.tower_existing)
    X[:, problem.offset["tower"] + idx] = 1.0
    return X


def reference_bounds(cfg, scenario: str, instance: Instance, params: ProblemParams | None = None,
                     n_tower_anchored: int = 0, tower_anchored_seed: int | None = None) -> dict:
    """``params`` overrides the scenario's ProblemParams (instances not yet in scenarios.yaml).
    ``n_tower_anchored`` > 0 adds that many tower-anchored random solutions (:func:`tower_anchored_keys`, own seed)
    to the reference set (Phase 6 instances; decisions.md 2026-12-09, Phase 6b)."""
    ac = cfg.algorithms.common
    params = params if params is not None else problem_params(cfg, scenario)
    problem = Problem(instance, params, counter=EvaluationCounter(), name=scenario)
    X = np.random.default_rng(ac.normalisation_seed).random((ac.normalisation_n_random, problem.n_var))
    ev = problem.evaluate(X)
    F = [ev.F(("f1", "f2"))[ev.feasible]]
    sources = {"random_feasible": int(ev.feasible.sum()), "random_total": len(ev)}
    if n_tower_anchored:
        if tower_anchored_seed is None:
            raise ValueError("tower-anchored reference solutions need their own seed")
        ev_t = problem.evaluate(tower_anchored_keys(problem, n_tower_anchored, tower_anchored_seed))
        F.append(ev_t.F(("f1", "f2"))[ev_t.feasible])
        sources |= {"tower_anchored_feasible": int(ev_t.feasible.sum()), "tower_anchored_total": len(ev_t)}
    for name, fn in (("greedy", baselines.greedy), ("existing_anchored", baselines.existing_anchored)):
        if name == "existing_anchored" and not existing_defined(problem):
            sources[name] = None
            continue
        r = fn(problem)
        sources[name] = {"f1": r["f1"], "f2": r["f2"], "feasible": r["feasible"]}
        if r["feasible"]:
            F.append(np.array([[r["f1"], r["f2"]]]))
    F = np.vstack(F)
    if len(F) < 2:
        raise RuntimeError(f"{scenario}: fewer than 2 feasible reference solutions; cannot normalise")
    return {"ideal": F.min(axis=0).tolist(), "nadir": F.max(axis=0).tolist(), "n_feasible": len(F),
            "sources": sources, "evaluations": problem.counter.n_evaluations}
