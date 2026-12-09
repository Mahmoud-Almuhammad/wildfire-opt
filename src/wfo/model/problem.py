"""The optimisation problem shared by every algorithm and baseline (roadmap Phase 4).

Solution encoding (roadmap §2 item 6): a random-key vector x in [0, 1]^D with
D = n_heli + n_engine + n_tower; per type the K largest keys are selected
(ties: lower candidate index first), so the count constraints hold by
construction.

For a selection (H, A, S) of helibases, engine points and towers:

* b_i  = min(min_{j in H} T_h[i, j], min_{j in A} T_a[i, j])        vehicle arrival
* d_i  = delta_tower if a tower in S sees cell i, else delta_none     detection delay
* t_i  = d_i + b_i
* f1   = sum_i w_i t_i                                                 [min]
* f2   = sum_i w_i (g_i t_i)^2                                         [min^2]
         g_i = v_i s_i / mean(v s), s_i = exp(c * min(slope_i, cap)), v_i = veg_i / mean(veg)
* f2_alt = sum_i w_i [t_i > T]                                         share of w not reached in T
* coverage = sum_i w_i [some tower in S sees i];  g = c_min - coverage <= 0 (feasible)

Every evaluation goes through a :class:`Problem` method and is counted by its
:class:`EvaluationCounter` (budgets are in evaluations).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from wfo.model.instance import Instance, load_instance

HELI, ENGINE, TOWER = "heli", "engine", "tower"
TYPES = (HELI, ENGINE, TOWER)
OBJECTIVES = ("f1", "f2", "f2_alt")
ON_EXHAUSTED = ("raise", "stop")

# Batch evaluation works on (rows x n_cells) float64 arrays of about this size, so they stay in the CPU cache
# (on the real instance 4-8 rows were ~2.5x faster than 400 rows); speed only, not a model parameter.
CHUNK_BYTES = 512 * 2**10
# Float tolerance of the tower constraint: a selection that sees exactly the cells of the existing network has
# coverage == c, but the two sums can differ by ~1e-16 (summation order), which made it "infeasible". A shortfall of
# at most this much counts as g = 0 (decisions.md 2026-12-09, Phase 6b). Not a model parameter (w sums to 1).
COVERAGE_ATOL = 1e-12


class BudgetExhausted(RuntimeError):
    """Raised when an evaluation request does not fit into the remaining budget (mode 'raise')."""


class EvaluationCounter:
    """Counts objective evaluations and enforces an optional budget.

    ``request(n)`` is called before n evaluations are computed. Mode ``raise``:
    if n does not fit, BudgetExhausted is raised and nothing is counted. Mode
    ``stop``: as many as fit are granted (possibly 0) and ``exhausted`` becomes
    True once the budget is used up."""

    def __init__(self, budget: int | None = None, on_exhausted: str = "raise"):
        if budget is not None and budget < 0:
            raise ValueError(f"budget must be >= 0, got {budget}")
        if on_exhausted not in ON_EXHAUSTED:
            raise ValueError(f"on_exhausted must be one of {ON_EXHAUSTED}, got {on_exhausted!r}")
        self.budget = budget
        self.on_exhausted = on_exhausted
        self.n_evaluations = 0

    @property
    def remaining(self) -> int | None:
        return None if self.budget is None else self.budget - self.n_evaluations

    @property
    def exhausted(self) -> bool:
        return self.budget is not None and self.n_evaluations >= self.budget

    def request(self, n: int) -> int:
        if n < 0:
            raise ValueError(f"cannot request {n} evaluations")
        if self.budget is not None and n > self.remaining:
            if self.on_exhausted == "raise":
                raise BudgetExhausted(
                    f"{n} evaluations requested, {self.remaining} of {self.budget} left")
            n = self.remaining
        self.n_evaluations += n
        return n


@dataclass(frozen=True)
class Selection:
    """Selected candidate indices per type, one row per solution (rows sorted ascending)."""

    heli: np.ndarray    # (b, K_h) int64
    engine: np.ndarray  # (b, K_a)
    tower: np.ndarray   # (b, K_t)

    def __len__(self) -> int:
        return self.heli.shape[0]

    def row(self, k: int) -> dict[str, list[int]]:
        return {t: getattr(self, t)[k].tolist() for t in TYPES}

    def key(self, k: int) -> tuple:
        """Hashable identity of solution k (for counting distinct selections)."""
        return tuple(tuple(getattr(self, t)[k].tolist()) for t in TYPES)


@dataclass(frozen=True)
class Evaluation:
    """Objective and constraint values, one entry per evaluated solution."""

    f1: np.ndarray
    f2: np.ndarray
    f2_alt: np.ndarray
    coverage: np.ndarray
    g: np.ndarray  # c_min - coverage; <= 0 is feasible (pymoo convention)

    def __len__(self) -> int:
        return self.f1.shape[0]

    @property
    def violation(self) -> np.ndarray:
        return np.maximum(self.g, 0.0)

    @property
    def feasible(self) -> np.ndarray:
        return self.g <= 0.0

    def F(self, objectives: tuple[str, ...] = ("f1", "f2")) -> np.ndarray:
        """(n, len(objectives)) objective matrix, e.g. ("f1", "f2") or ("f1", "f2_alt")."""
        bad = [o for o in objectives if o not in OBJECTIVES]
        if bad:
            raise ValueError(f"unknown objectives {bad}; choose from {OBJECTIVES}")
        return np.column_stack([getattr(self, o) for o in objectives])

    def take(self, idx) -> "Evaluation":
        return Evaluation(*(getattr(self, f)[idx] for f in ("f1", "f2", "f2_alt", "coverage", "g")))

    def as_dict(self, k: int) -> dict:
        return {"f1": float(self.f1[k]), "f2": float(self.f2[k]), "f2_alt": float(self.f2_alt[k]),
                "coverage": float(self.coverage[k]), "g": float(self.g[k]),
                "violation": float(self.violation[k]), "feasible": bool(self.feasible[k])}

    @staticmethod
    def concat(parts: list["Evaluation"]) -> "Evaluation":
        names = ("f1", "f2", "f2_alt", "coverage", "g")
        if not parts:
            return Evaluation(*(np.zeros(0) for _ in names))
        return Evaluation(*(np.concatenate([getattr(p, n) for p in parts]) for n in names))


def growth_factor(slope_deg: np.ndarray, veg_score: np.ndarray, slope_coeff_per_deg: float,
                  slope_cap_deg: float | None) -> np.ndarray:
    """g_i = v_i s_i / mean(v s), s_i = exp(coeff * min(slope_i, cap)), v_i = veg_i / mean(veg)."""
    slope = np.asarray(slope_deg, dtype=float)
    veg = np.asarray(veg_score, dtype=float)
    if veg.mean() <= 0:
        raise ValueError("veg_score is zero in every cell; the fuel factor is undefined")
    theta = slope if slope_cap_deg is None else np.minimum(slope, slope_cap_deg)
    s = np.exp(slope_coeff_per_deg * theta)
    v = veg / veg.mean()
    vs = v * s
    return vs / vs.mean()


@dataclass(frozen=True)
class ProblemParams:
    K_h: int
    K_a: int
    K_t: int
    delta_tower: float
    delta_none: float
    threshold_min: float
    slope_coeff_per_deg: float
    slope_cap_deg: float | None
    tower_coverage_min: float | None = None  # None = coverage of the instance's existing towers


class Problem:
    """Random-key decoder + vectorised evaluation of f1, f2, f2_alt and the tower constraint."""

    def __init__(self, instance: Instance, params: ProblemParams, counter: EvaluationCounter | None = None,
                 name: str | None = None):
        inst, p = instance, params
        for t, k, n in ((HELI, p.K_h, inst.n_heli), (ENGINE, p.K_a, inst.n_engine), (TOWER, p.K_t, inst.n_tower)):
            if not 0 <= k <= n:
                raise ValueError(f"K for {t} = {k} is outside [0, {n}] (candidates in the instance)")
        if p.K_h + p.K_a < 1:
            raise ValueError("K_h + K_a must be at least 1")
        if not inst.has_cell_attributes:
            raise ValueError(f"instance '{inst.meta['name']}' has no cell_slope_deg / cell_veg_score "
                             "(format v3); f2 needs them - rebuild the instance")
        self.instance = inst
        self.params = p
        self.name = name or inst.meta["name"]
        self.counter = counter if counter is not None else EvaluationCounter()
        # Called as observer(selection, evaluation) after every counted evaluation of complete solutions
        # (evaluate, evaluate_selection); greedy's partial addition_f1 scores are not observed.
        self.observers: list = []
        self.K = {HELI: p.K_h, ENGINE: p.K_a, TOWER: p.K_t}
        self.n = {HELI: inst.n_heli, ENGINE: inst.n_engine, TOWER: inst.n_tower}
        self.offset = {HELI: 0, ENGINE: inst.n_heli, TOWER: inst.n_heli + inst.n_engine}
        self.n_var = inst.n_heli + inst.n_engine + inst.n_tower
        self.w = np.ascontiguousarray(inst.w)
        # Rows = candidates, contiguous over cells: gathering a candidate's times is one contiguous read.
        self._time = {HELI: np.ascontiguousarray(inst.T_h.T), ENGINE: np.ascontiguousarray(inst.T_a.T)}
        self._V = np.ascontiguousarray(inst.V)
        self.growth = growth_factor(inst.cell_slope_deg, inst.cell_veg_score, p.slope_coeff_per_deg, p.slope_cap_deg)
        self._wg2 = self.w * self.growth**2
        existing = inst.tower_existing
        self.existing_coverage = float(self.w[self._V[existing].any(axis=0)].sum()) if existing.any() else 0.0
        self.coverage_min = self.existing_coverage if p.tower_coverage_min is None else float(p.tower_coverage_min)
        self._chunk = max(1, CHUNK_BYTES // (8 * inst.n_cells))

    # ------------------------------------------------------------------ decoding
    def decode(self, X) -> Selection:
        """Random keys (D,) or (b, D) in [0, 1] -> Selection. Ties -> lower index."""
        X = np.atleast_2d(np.asarray(X, dtype=float))
        if X.ndim != 2 or X.shape[1] != self.n_var:
            raise ValueError(f"expected keys of length {self.n_var}, got shape {X.shape}")
        if not np.all(np.isfinite(X)) or X.min(initial=0.0) < 0.0 or X.max(initial=0.0) > 1.0:
            raise ValueError("random keys must be finite and in [0, 1]")
        out = {}
        for t in TYPES:
            block = X[:, self.offset[t]:self.offset[t] + self.n[t]]
            top = np.argsort(-block, axis=1, kind="stable")[:, :self.K[t]]  # stable: equal keys keep index order
            out[t] = np.sort(top, axis=1).astype(np.int64)
        return Selection(out[HELI], out[ENGINE], out[TOWER])

    def encode(self, heli, engine, tower) -> np.ndarray:
        """A key vector that decodes to the given full selection (1 for selected, 0 otherwise)."""
        x = np.zeros(self.n_var)
        for t, idx in zip(TYPES, (heli, engine, tower)):
            idx = np.asarray(idx, dtype=np.int64)
            if idx.size != self.K[t] or np.unique(idx).size != idx.size:
                raise ValueError(f"{t}: need {self.K[t]} distinct indices, got {idx.tolist()}")
            x[self.offset[t] + idx] = 1.0
        return x

    # ---------------------------------------------------------------- evaluation
    def evaluate(self, X) -> Evaluation:
        """Decode and evaluate random keys; counted. In 'stop' mode only the rows within the budget are
        evaluated and returned (len(result) may be < len(X))."""
        X = np.atleast_2d(np.asarray(X, dtype=float))
        sel = self.decode(X)  # validates before counting
        granted = self.counter.request(len(sel))
        sel = Selection(sel.heli[:granted], sel.engine[:granted], sel.tower[:granted])
        return self._notify(sel, self._evaluate(sel))

    def evaluate_selection(self, heli, engine, tower) -> Evaluation:
        """Evaluate one explicit selection (index lists; may be partial, i.e. fewer than K); counted."""
        idx = {t: np.asarray(v, dtype=np.int64).reshape(-1) for t, v in zip(TYPES, (heli, engine, tower))}
        for t, v in idx.items():
            if v.size > self.K[t] or np.unique(v).size != v.size or (v.size and not 0 <= v.min() <= v.max() < self.n[t]):
                raise ValueError(f"{t}: invalid selection {v.tolist()} (K = {self.K[t]}, n = {self.n[t]})")
        if self.counter.request(1) == 0:
            return Evaluation.concat([])
        sel = Selection(idx[HELI][None, :], idx[ENGINE][None, :], idx[TOWER][None, :])
        ev = self._evaluate(sel)
        complete = all(idx[t].size == self.K[t] for t in TYPES)
        return self._notify(sel, ev) if complete else ev

    def cell_response(self, heli, engine, tower) -> tuple[np.ndarray, np.ndarray]:
        """Per-cell response time t_i and burned-area indicator A_i(t_i) = (g_i t_i)^2 of one complete selection
        (out-of-sample validation, Phase 6c); counted as one evaluation, not passed to the observers."""
        idx = {t: np.asarray(v, dtype=np.int64).reshape(-1) for t, v in zip(TYPES, (heli, engine, tower))}
        for t, v in idx.items():
            if v.size != self.K[t] or np.unique(v).size != v.size or (v.size and not 0 <= v.min() <= v.max() < self.n[t]):
                raise ValueError(f"{t}: need {self.K[t]} distinct indices in [0, {self.n[t]}), got {v.tolist()}")
        self.counter.request(1)
        best = self._best_vehicle(idx[HELI][None, :], idx[ENGINE][None, :])[0]
        seen = self._seen(idx[TOWER][None, :])[0]
        t = np.where(seen, self.params.delta_tower, self.params.delta_none) + best
        return t, (self.growth * t) ** 2

    def _notify(self, sel: Selection, ev: Evaluation) -> Evaluation:
        if len(ev):
            for observer in self.observers:
                observer(sel, ev)
        return ev

    def _evaluate(self, sel: Selection) -> Evaluation:
        parts = []
        for start in range(0, len(sel), self._chunk):
            rows = slice(start, start + self._chunk)
            best = self._best_vehicle(sel.heli[rows], sel.engine[rows])
            seen = self._seen(sel.tower[rows])
            parts.append(self._objectives(best, seen))
        return Evaluation.concat(parts)

    def _best_vehicle(self, H: np.ndarray, A: np.ndarray) -> np.ndarray:
        b = H.shape[0]
        best = np.full((b, self.instance.n_cells), np.inf)
        for t, idx in ((HELI, H), (ENGINE, A)):
            for k in range(idx.shape[1]):
                np.minimum(best, self._time[t][idx[:, k]], out=best)
        return best

    def _seen(self, S: np.ndarray) -> np.ndarray:
        seen = np.zeros((S.shape[0], self.instance.n_cells), dtype=bool)
        for k in range(S.shape[1]):
            seen |= self._V[S[:, k]]
        return seen

    def _objectives(self, best: np.ndarray, seen: np.ndarray) -> Evaluation:
        p = self.params
        t = np.where(seen, p.delta_tower, p.delta_none) + best
        no_vehicle = ~np.isfinite(best).any(axis=1)  # empty partial selection: t = inf everywhere
        with np.errstate(invalid="ignore"):
            f1 = t @ self.w
            f2 = (t * t) @ self._wg2
        f1[no_vehicle] = np.inf
        f2[no_vehicle] = np.inf
        f2_alt = (t > p.threshold_min) @ self.w
        coverage = seen @ self.w
        g = self.coverage_min - coverage
        g[(g > 0.0) & (g <= COVERAGE_ATOL)] = 0.0
        return Evaluation(f1, f2, f2_alt, coverage, g)

    # ---------------------------------------------------------------- greedy support
    def addition_f1(self, heli, engine, tower) -> list[tuple[str, np.ndarray, np.ndarray]]:
        """f1 after adding one more candidate to a (partial) selection, for every candidate of every type
        that still has capacity. Returns [(type, candidate indices, f1 values)]; counted as one evaluation
        per candidate scored. If the request does not fit into the budget: 'raise' mode raises, 'stop' mode
        scores nothing, counts nothing and returns []."""
        sel = {t: np.asarray(v, dtype=np.int64).reshape(-1) for t, v in zip(TYPES, (heli, engine, tower))}
        options = {}
        for t in TYPES:
            if sel[t].size < self.K[t]:
                free = np.ones(self.n[t], dtype=bool)
                free[sel[t]] = False
                options[t] = np.flatnonzero(free)
        n_req = sum(v.size for v in options.values())
        if n_req == 0:
            return []
        if self.counter.remaining is not None and n_req > self.counter.remaining:
            if self.counter.on_exhausted == "raise":
                self.counter.request(n_req)  # raises BudgetExhausted
            return []
        self.counter.request(n_req)
        p = self.params
        best = self._best_vehicle(sel[HELI][None, :], sel[ENGINE][None, :])[0]
        seen = self._seen(sel[TOWER][None, :])[0]
        delta = np.where(seen, p.delta_tower, p.delta_none)
        out = []
        for t, cand in options.items():
            f1 = np.empty(cand.size)
            for start in range(0, cand.size, self._chunk):
                c = cand[start:start + self._chunk]
                if t == TOWER:
                    if not np.isfinite(best).any():
                        f1[start:start + c.size] = np.inf
                        continue
                    d = np.where(seen | self._V[c], p.delta_tower, p.delta_none)
                    f1[start:start + c.size] = (d + best) @ self.w
                else:
                    f1[start:start + c.size] = (delta + np.minimum(best, self._time[t][c])) @ self.w
            out.append((t, cand, f1))
        return out


def problem_params(cfg, scenario: str, slope_cap_deg: float | None | str = "config") -> ProblemParams:
    """ProblemParams for a scenario in scenarios.yaml (``slope_cap_deg`` overrides the config value)."""
    from wfo.config import SCENARIOS_FILE, require

    m = cfg.scenarios.model
    if scenario not in cfg.scenarios.scenarios:
        raise KeyError(f"unknown scenario '{scenario}'; available: {sorted(cfg.scenarios.scenarios)}")
    sc = cfg.scenarios.scenarios[scenario]
    dd = m.detection_delay_min
    return ProblemParams(
        K_h=sc.K_h, K_a=sc.K_a, K_t=sc.K_t,
        delta_tower=require(dd.with_tower, SCENARIOS_FILE, "model.detection_delay_min.with_tower"),
        delta_none=require(dd.without_tower, SCENARIOS_FILE, "model.detection_delay_min.without_tower"),
        threshold_min=require(m.coverage_threshold_min, SCENARIOS_FILE, "model.coverage_threshold_min"),
        slope_coeff_per_deg=m.burned_area.slope_coeff_per_deg,
        slope_cap_deg=m.burned_area.slope_cap_deg if slope_cap_deg == "config" else slope_cap_deg,
        tower_coverage_min=sc.tower_coverage_min,
    )


def load_problem(cfg, scenario: str, counter: EvaluationCounter | None = None, instance: Instance | None = None,
                 **overrides) -> Problem:
    """Problem for a scenario in scenarios.yaml (instance file resolved against the repo root)."""
    params = problem_params(cfg, scenario, **overrides)
    if instance is None:
        instance = load_instance(cfg.path(cfg.scenarios.scenarios[scenario].instance))
    return Problem(instance, params, counter=counter, name=scenario)


def instance_path(cfg, scenario: str) -> Path:
    return cfg.path(cfg.scenarios.scenarios[scenario].instance)
