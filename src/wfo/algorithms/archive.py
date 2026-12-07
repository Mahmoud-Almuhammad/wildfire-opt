"""External archive: every evaluated feasible non-dominated (f1, f2) point with its selection."""

from __future__ import annotations

import numpy as np

from wfo.algorithms.baselines import nondominated_2d
from wfo.model.problem import TYPES, Evaluation, Selection


class Archive:
    """Feasible non-dominated points in evaluation order. A point equal to an archived one (same (f1, f2))
    is not added (the first one found stays). Infeasible points never enter."""

    def __init__(self):
        self.F = np.zeros((0, 2))
        self.coverage = np.zeros(0)
        self.f2_alt = np.zeros(0)  # secondary metric (share of w not reached within T)
        self.selections: list[dict] = []

    def __len__(self) -> int:
        return len(self.F)

    def add(self, sel: Selection, ev: Evaluation) -> None:
        feas = np.flatnonzero(ev.feasible)
        if feas.size == 0:
            return
        F_new = np.column_stack([ev.f1[feas], ev.f2[feas]])
        F_all = np.vstack([self.F, F_new])
        keep = np.sort(nondominated_2d(F_all))  # ties: the lower index (older point) is kept
        n_old = len(self.F)
        old = keep[keep < n_old]
        new = keep[keep >= n_old] - n_old
        if new.size == 0 and old.size == n_old:
            return
        self.F = F_all[keep]
        self.coverage = np.concatenate([self.coverage[old], ev.coverage[feas][new]])
        self.f2_alt = np.concatenate([self.f2_alt[old], ev.f2_alt[feas][new]])
        self.selections = [self.selections[i] for i in old] + [sel.row(int(feas[j])) for j in new]

    def records(self) -> list[dict]:
        order = np.argsort(self.F[:, 0], kind="stable")
        return [{"f1": float(self.F[i, 0]), "f2": float(self.F[i, 1]), "coverage": float(self.coverage[i]),
                 "f2_alt": float(self.f2_alt[i]), "selection": {t: list(self.selections[i][t]) for t in TYPES}} for i in order]
