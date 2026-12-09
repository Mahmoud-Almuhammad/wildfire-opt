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


def reference_bounds(cfg, scenario: str, instance: Instance, params: ProblemParams | None = None) -> dict:
    """``params`` overrides the scenario's ProblemParams (instances not yet in scenarios.yaml)."""
    ac = cfg.algorithms.common
    params = params if params is not None else problem_params(cfg, scenario)
    problem = Problem(instance, params, counter=EvaluationCounter(), name=scenario)
    X = np.random.default_rng(ac.normalisation_seed).random((ac.normalisation_n_random, problem.n_var))
    ev = problem.evaluate(X)
    F = [ev.F(("f1", "f2"))[ev.feasible]]
    sources = {"random_feasible": int(ev.feasible.sum()), "random_total": len(ev)}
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
