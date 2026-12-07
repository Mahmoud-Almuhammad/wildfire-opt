"""Per-scenario normalisation bounds from a reference set, fixed before any algorithm runs
(decisions.md 2026-12-07): n uniform random keys (seeded) + greedy + existing-anchored; ideal / nadir =
component-wise min / max of (f1, f2) over the feasible reference solutions."""

from __future__ import annotations

import numpy as np

from wfo.algorithms import baselines
from wfo.model.instance import Instance
from wfo.model.problem import EvaluationCounter, Problem, problem_params


def reference_bounds(cfg, scenario: str, instance: Instance) -> dict:
    ac = cfg.algorithms.common
    problem = Problem(instance, problem_params(cfg, scenario), counter=EvaluationCounter(), name=scenario)
    X = np.random.default_rng(ac.normalisation_seed).random((ac.normalisation_n_random, problem.n_var))
    ev = problem.evaluate(X)
    F = [ev.F(("f1", "f2"))[ev.feasible]]
    sources = {"random_feasible": int(ev.feasible.sum()), "random_total": len(ev)}
    for name, fn in (("greedy", baselines.greedy), ("existing_anchored", baselines.existing_anchored)):
        r = fn(problem)
        sources[name] = {"f1": r["f1"], "f2": r["f2"], "feasible": r["feasible"]}
        if r["feasible"]:
            F.append(np.array([[r["f1"], r["f2"]]]))
    F = np.vstack(F)
    if len(F) < 2:
        raise RuntimeError(f"{scenario}: fewer than 2 feasible reference solutions; cannot normalise")
    return {"ideal": F.min(axis=0).tolist(), "nadir": F.max(axis=0).tolist(), "n_feasible": len(F),
            "sources": sources, "evaluations": problem.counter.n_evaluations}
