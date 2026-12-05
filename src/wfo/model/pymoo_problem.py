"""pymoo view of :class:`wfo.model.problem.Problem` (random keys in [0, 1], one inequality constraint).

All evaluations go through ``Problem.evaluate`` and its counter, which is the
authoritative evaluation count. When the counter's budget cannot cover a whole
batch (counter mode 'stop'), the rows beyond the budget are *not* evaluated:
they get F = G = +inf (dominated and infeasible), so pymoo never selects them.
"""

from __future__ import annotations

import numpy as np
from pymoo.core.problem import Problem as _PymooProblem

from wfo.model.problem import Evaluation, Problem


class PymooProblem(_PymooProblem):
    def __init__(self, problem: Problem, objectives: tuple[str, ...] = ("f1", "f2")):
        self.problem = problem
        self.objectives = tuple(objectives)
        self.archive: list[tuple[np.ndarray, Evaluation]] = []  # every evaluated batch (keys, values)
        super().__init__(n_var=problem.n_var, n_obj=len(self.objectives), n_ieq_constr=1, xl=0.0, xu=1.0)

    def _evaluate(self, x, out, *args, **kwargs):
        x = np.clip(np.asarray(x, dtype=float), 0.0, 1.0)  # guard against float round-off at the bounds
        ev = self.problem.evaluate(x)
        n = len(ev)
        F = np.full((len(x), len(self.objectives)), np.inf)
        G = np.full((len(x), 1), np.inf)
        F[:n] = ev.F(self.objectives)
        G[:n, 0] = ev.g
        self.archive.append((x[:n].copy(), ev))
        out["F"] = F
        out["G"] = G
