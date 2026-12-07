"""Constriction-coefficient PSO on random keys (Clerc & Kennedy 2002; decisions.md 2026-12-07).

    v <- chi * (v + c1 r1 (pbest - x) + c2 r2 (gbest - x)),  |v_d| <= v_max
    x <- clip(x + v, 0, 1)                                     (velocity kept when clipped)

gbest topology, synchronous updates, x0 ~ U(0, 1), v0 = 0. pbest and gbest are updated with Deb's
feasibility rules on (scalar objective, violation). The swarm is driven step by step (``step``), so
several sub-runs can be interleaved; each step evaluates at most ``limit`` particles (the first ones),
and only evaluated particles update their pbest.
"""

from __future__ import annotations

from typing import Callable

import numpy as np

from wfo.algorithms.deb import deb_better


class PSO:
    def __init__(self, n_var: int, swarm_size: int, chi: float, c1: float, c2: float, velocity_clamp: float,
                 seed, evaluate: Callable[[np.ndarray], tuple[np.ndarray, np.ndarray]]):
        """``evaluate(X) -> (scalar objective, violation)`` for the rows of X."""
        self.rng = np.random.default_rng(seed)
        self.n_var, self.size = n_var, swarm_size
        self.chi, self.c1, self.c2, self.vmax = chi, c1, c2, velocity_clamp
        self.evaluate = evaluate
        self.x = self.rng.random((swarm_size, n_var))
        self.v = np.zeros((swarm_size, n_var))
        self.pbest_x = self.x.copy()
        self.pbest_f = np.full(swarm_size, np.inf)
        self.pbest_v = np.full(swarm_size, np.inf)  # violation of pbest (inf = not evaluated yet)
        self.g = None  # index of the gbest particle
        self.initialised = False

    def _update_bests(self, idx: np.ndarray, f: np.ndarray, v: np.ndarray) -> None:
        better = deb_better(f, v, self.pbest_f[idx], self.pbest_v[idx]) | ~np.isfinite(self.pbest_v[idx])
        sel = idx[better]
        self.pbest_x[sel] = self.x[sel]
        self.pbest_f[sel] = f[better]
        self.pbest_v[sel] = v[better]
        evaluated = np.flatnonzero(np.isfinite(self.pbest_v))
        best = evaluated[0]
        for i in evaluated[1:]:  # Deb's rules; ties keep the lower index
            if deb_better(self.pbest_f[i], self.pbest_v[i], self.pbest_f[best], self.pbest_v[best]):
                best = i
        self.g = int(best)

    def step(self, limit: int) -> int:
        """One iteration on at most ``limit`` particles; returns the number evaluated."""
        n = min(limit, self.size)
        if n <= 0:
            return 0
        idx = np.arange(n)
        if self.initialised:
            r1 = self.rng.random((self.size, self.n_var))
            r2 = self.rng.random((self.size, self.n_var))
            v = self.chi * (self.v + self.c1 * r1 * (self.pbest_x - self.x)
                            + self.c2 * r2 * (self.pbest_x[self.g] - self.x))
            v = np.clip(v, -self.vmax, self.vmax)
            self.v[idx] = v[idx]
            self.x[idx] = np.clip(self.x[idx] + self.v[idx], 0.0, 1.0)
        f, viol = self.evaluate(self.x[idx])
        self._update_bests(idx, np.asarray(f, dtype=float), np.asarray(viol, dtype=float))
        self.initialised = True
        return n
